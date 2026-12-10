"""Shared code for the V3 sparring bots (Engine/sparring/<name>/bot.py).

The sparring bots copy the kinds of opponent found in the real games:
army, rush, pipeline and miner. They share this library: the protocol, map memory, path finding,
move reservation, and the behaviours (walk-home mining, pipeline mining, carriers, scouts, hunters).
Each bot is a small policy on top: what to spawn, what to upgrade, and which role each rover plays.

Every rule here is general: it reads only what the bot sees during the game. Nothing names a seed,
a map or an opponent.
"""
import heapq
import sys
from collections import deque

DIRS = (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0))
CLASSES = ("STANDARD", "MINER", "CARRIER", "SCOUT")
UPG = ("CARGO", "DRILL", "ARMOR", "WEAPON", "SENSOR")
UNKNOWN, OPEN, ROCK, MINE, OIL, PORTAL = 0, 1, 2, 3, 4, 5
TILE = {".": OPEN, "#": ROCK, "H": MINE, "~": OIL, "P": PORTAL}
INF = 10 ** 9
# Debugging: the engine gives bots a minimal environment, so a file switches it on. Put "FROM,TO" (turns)
# in common/debug.cfg to log the decisions of every sparring bot in those turns to its stderr log.
_DBG = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "debug.cfg")
DEBUG = __import__("os").path.exists(_DBG)
DEBUG_T = [int(v) for v in open(_DBG).read().split(",")] if DEBUG else [0, 0]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def read_block():
    lines = []
    for raw in sys.stdin:
        line = raw.strip()
        if line == "END":
            return lines
        lines.append(line)
    sys.exit(0)


class Rover:
    __slots__ = ("id", "owner", "x", "y", "hp", "cargo", "cls", "stuck", "c")

    def __init__(self, parts, W):
        self.id, self.owner, self.x, self.y, self.hp, self.cargo = (int(v) for v in parts[:6])
        self.cls = parts[6]
        self.stuck = parts[7] == "1"
        self.c = self.y * W + self.x


class Base:
    """Protocol, memory, stats and movement. Subclasses implement decide()."""

    def __init__(self):
        it = iter(read_block())
        _, me, P, W, H, T = next(it).split()
        self.me, self.P, self.W, self.H, self.max_turns = int(me), int(P), int(W), int(H), int(T)
        self.cfg = {}
        for _ in range(int(next(it).split()[1])):
            k, v = next(it).split()
            self.cfg[k] = int(v)
        self.vaults = {}
        for _ in range(int(next(it).split()[1])):
            p, x, y = map(int, next(it).split())
            self.vaults[p] = (x, y)
        self.N = self.W * self.H
        self.home = self.vaults[self.me]
        self.home_c = self.idx(*self.home)
        self.foe_vaults = [v for p, v in self.vaults.items() if p != self.me]
        self.foe_vault_cells = {self.idx(*v) for v in self.foe_vaults}
        self.tile = bytearray(self.N)
        self.ore = [0] * self.N
        self.coins = {}
        self.mem = {}          # rover id -> dict (role, target, ...)
        self.sight = {}        # enemy rover id -> (turn, cell, cls, owner)
        self.last_scan_cells = []
        self.turn = 0
        dr = self.cfg["deposit_range"]
        hx, hy = self.home
        self.deposit_cells = [self.idx(hx + dx, hy + dy) for dx in range(-dr, dr + 1) for dy in range(-dr, dr + 1)
                              if 0 < abs(dx) + abs(dy) <= dr and self.inb(hx + dx, hy + dy)]
        cx, cy = self.W // 2, self.H // 2
        self.centre = (cx, cy)
        # the contested centre cluster: cells within 4.5 of the map's middle (and its mirror stacks there)
        mx, my = (self.W - 1) / 2, (self.H - 1) / 2
        self.centre_zone = {self.idx(x, y) for y in range(self.H) for x in range(self.W)
                            if (x - mx) ** 2 + (y - my) ** 2 <= 4.5 ** 2}

    # ------------------------------------------------------------------ basics
    def idx(self, x, y):
        return y * self.W + x

    def xy(self, c):
        return c % self.W, c // self.W

    def inb(self, x, y):
        return 0 <= x < self.W and 0 <= y < self.H

    def man(self, a, b):
        return abs(a % self.W - b % self.W) + abs(a // self.W - b // self.W)

    def nbrs(self, c):
        x, y = c % self.W, c // self.W
        for d, dx, dy in DIRS:
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.W and 0 <= ny < self.H:
                yield d, ny * self.W + nx

    # ------------------------------------------------------------------ protocol
    def read_turn(self):
        it = iter(read_block())
        self.turn = int(next(it).split()[1])
        self.players = {}
        for _ in range(int(next(it).split()[1])):
            v = list(map(int, next(it).split()))
            self.players[v[0]] = {"bank": v[1], "alive": v[2], "lv": v[3:8]}
        self.mine_list, self.enemies = [], []
        for _ in range(int(next(it).split()[1])):
            r = Rover(next(it).split(), self.W)
            (self.mine_list if r.owner == self.me else self.enemies).append(r)
        for _ in range(int(next(it).split()[1])):
            x, y, t, o, cn = next(it).split()
            c = int(y) * self.W + int(x)
            self.tile[c] = TILE.get(t, OPEN)
            self.ore[c] = int(o)
            if int(cn) > 0:
                self.coins[c] = int(cn)
            else:
                self.coins.pop(c, None)
        for _ in range(int(next(it).split()[1])):
            next(it)
        self.warnings = [next(it) for _ in range(int(next(it).split()[1]))]
        if DEBUG and self.warnings:
            log(f"[turn {self.turn}] warnings: {self.warnings}")
        for e in self.enemies:
            self.sight[e.id] = (self.turn, e.c, e.cls, e.owner)
        for k in [k for k, v in self.sight.items() if self.turn - v[0] > 40]:
            del self.sight[k]
        alive = {r.id for r in self.mine_list}
        for k in [k for k in self.mem if k not in alive]:
            del self.mem[k]
        self.bank = self.players[self.me]["bank"]
        self.turns_left = self.max_turns - self.turn

    # ------------------------------------------------------------------ stats
    def lv(self, u, p=None):
        return self.players[self.me if p is None else p]["lv"][UPG.index(u)]

    def pct(self, cls, key):
        return 100 if cls == "STANDARD" else self.cfg[f"{cls.lower()}_{key}"]

    def cost(self, cls):
        return self.cfg["spawn_cost"] if cls == "STANDARD" else self.cfg[f"{cls.lower()}_cost"]

    def cap(self, cls, p=None):
        return (self.cfg["base_cargo"] + self.cfg["up_cargo"] * self.lv("CARGO", p)) * self.pct(cls, "cargo") // 100

    def rate(self, cls, p=None):
        return (self.cfg["base_mine"] + self.cfg["up_mine"] * self.lv("DRILL", p)) * self.pct(cls, "mine") // 100

    def att(self, cls, p=None):
        return (self.cfg["base_attack"] + self.cfg["up_attack"] * self.lv("WEAPON", p)) * self.pct(cls, "attack") // 100

    def maxhp(self, cls, p=None):
        return max(1, (self.cfg["base_hp"] + self.cfg["up_hp"] * self.lv("ARMOR", p)) * self.pct(cls, "hp") // 100)

    def up_cost(self, u):
        lv = self.lv(u)
        if lv >= self.cfg["max_level"]:
            return None
        return self.cfg[f"up_cost_{lv + 1}"]

    # ------------------------------------------------------------------ per-turn setup
    def begin(self):
        self.cmds = []
        self.spent = 0
        self.next_occ = set()
        self.moved = {}                     # rover id -> destination cell
        self.cur_occ = {r.c: r.id for r in self.mine_list}
        # rovers that did not move last turn: paths route around them (moving rovers are not obstacles)
        self.parked = set()
        for r in self.mine_list:
            m = self.mem.setdefault(r.id, {})
            if m.get("pc") == r.c:
                self.parked.add(r.c)
            m["pc"] = r.c
        self.enemy_cells = {e.c for e in self.enemies}
        self.home_dist = self.home_map()
        self.claimed = set()
        self.ore_cells = [c for c in range(self.N) if self.ore[c] > 0 and self.tile[c] not in (ROCK, MINE, PORTAL)]
        self.fighters = [e for e in self.enemies if self.att(e.cls, e.owner) >= self.cfg["base_attack"]]
        self.planned_dmg = {}
        self.block_flag = False
        self.final_pass = True

    def passable(self, c):
        return self.tile[c] not in (ROCK, MINE, PORTAL) and c != self.home_c

    OCC_COST = 3   # extra path cost of a cell one of our rovers stands on (route around queues)

    def home_map(self):
        """Cost to reach a deposit cell from every cell; our own rovers' cells cost extra."""
        dist = [INF] * self.N
        pq = []
        occ = self.parked
        for s in self.deposit_cells:
            if self.passable(s):
                dist[s] = self.OCC_COST if s in occ else 0
                pq.append((dist[s], s))
        heapq.heapify(pq)
        W, H, tile, hc = self.W, self.H, self.tile, self.home_c
        while pq:
            d, n = heapq.heappop(pq)
            if d > dist[n]:
                continue
            step = d + 1 + (self.OCC_COST if n in occ else 0) + (1 if tile[n] == OIL else 0)
            x, y = n % W, n // W
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < W and 0 <= ny < H:
                    c = ny * W + nx
                    if step < dist[c] and tile[c] not in (ROCK, MINE, PORTAL) and c != hc:
                        dist[c] = step
                        heapq.heappush(pq, (step, c))
        return dist

    def bfs(self, sources, avoid=None):
        dist = [INF] * self.N
        q = deque()
        for s in sources:
            if self.passable(s):
                dist[s] = 0
                q.append(s)
        W, H = self.W, self.H
        tile = self.tile
        while q:
            c = q.popleft()
            nd = dist[c] + 1
            x, y = c % W, c // W
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < W and 0 <= ny < H:
                    n = ny * W + nx
                    if dist[n] > nd and tile[n] not in (ROCK, MINE, PORTAL) and n != self.home_c and (avoid is None or n not in avoid):
                        dist[n] = nd
                        q.append(n)
        return dist

    # ------------------------------------------------------------------ movement
    def can_enter(self, r, n):
        if not self.passable(n) or n in self.next_occ or n in self.enemy_cells:
            return False
        occ = self.cur_occ.get(n)
        if occ is not None and occ != r.id:
            dest = self.moved.get(occ)
            if dest is None:                  # our rover is there and has not moved (yet)
                if occ not in self.acted:
                    self.block_flag = True    # it may still move: retry this rover later
                return False
            if dest == r.c:                   # a head-on swap bounces
                return False
        return True

    def do_move(self, r, d, n):
        m = self.mem.get(r.id)
        if m:
            m["blk"] = 0
        self.cmds.append(f"M {r.id} {d}")
        self.next_occ.add(n)
        self.moved[r.id] = n
        self.acted.add(r.id)

    def blocked(self, r):
        """A move failed. If an unprocessed rover of ours was in the way, retry later; else stay.
        A rover blocked for 3 turns in a row steps to any free neighbour, to break deadlocks."""
        if self.block_flag and not self.final_pass:
            return
        m = self.mem.setdefault(r.id, {})
        m["blk"] = m.get("blk", 0) + 1
        if m["blk"] >= 3 and not r.stuck:
            opts = [(d, n) for d, n in self.nbrs(r.c) if self.can_enter(r, n)]
            if opts:
                d, n = opts[(self.turn + r.id) % len(opts)]
                self.do_move(r, d, n)
                m["blk"] = 0
                return
        self.stay(r)

    def process(self, rovers, fn, passes=4):
        """Run behaviour fn on each rover; rovers blocked by one of ours that has not moved yet are
        retried after the others (so a queue can move up), up to `passes` times."""
        todo = [r for r in rovers if r.id not in self.acted]
        for k in range(passes):
            self.final_pass = k == passes - 1
            left = []
            for r in todo:
                if r.id in self.acted:
                    continue
                self.block_flag = False
                fn(r)
                if r.id not in self.acted:
                    left.append(r)
            if not left:
                return
            if len(left) == len(todo) and not self.final_pass:
                # no progress: one last pass in which blocked rovers stay
                self.final_pass = True
                for r in left:
                    if r.id not in self.acted:
                        self.block_flag = False
                        fn(r)
                left = [r for r in left if r.id not in self.acted]
            todo = left
        for r in todo:
            if r.id not in self.acted:
                self.stay(r)

    def stay(self, r, cmd=None):
        if cmd:
            self.cmds.append(cmd)
        self.next_occ.add(r.c)
        self.acted.add(r.id)

    def step_by_map(self, r, dist, avoid=None):
        """Move one step down a distance map. Returns True if a move was issued."""
        if r.stuck:
            return False
        cur = dist[r.c]
        best = None
        for d, n in self.nbrs(r.c):
            if avoid and n in avoid and r.c not in avoid:
                continue
            dn = dist[n]
            if dn < cur and self.can_enter(r, n):
                key = (dn, self.tile[n] == OIL)
                if best is None or key < best[0]:
                    best = (key, d, n)
        if best:
            self.do_move(r, best[1], best[2])
            return True
        return False

    def astar(self, start, goal_fn, h_fn, avoid=None, limit=2500):
        """First (dir, cell) on a shortest path to a cell where goal_fn holds, or None."""
        if goal_fn(start):
            return None
        W, H = self.W, self.H
        g = {start: 0}
        first = {start: None}
        pq = [(h_fn(start), 0, start)]
        n_exp = 0
        tile = self.tile
        while pq and n_exp < limit:
            f, gc, c = heapq.heappop(pq)
            if gc > g.get(c, INF):
                continue
            n_exp += 1
            if goal_fn(c):
                return first[c]
            x, y = c % W, c // W
            for d, dx, dy in DIRS:
                nx, ny = x + dx, y + dy
                if not (0 <= nx < W and 0 <= ny < H):
                    continue
                n = ny * W + nx
                t = tile[n]
                if t in (ROCK, MINE, PORTAL) or n == self.home_c:
                    continue
                if avoid is not None and n in avoid and not goal_fn(n):
                    continue
                ng = gc + (2 if t == OIL else 1) + (self.OCC_COST if n in self.parked and n != start else 0)
                if ng < g.get(n, INF):
                    g[n] = ng
                    first[n] = (d, n) if c == start else first[c]
                    heapq.heappush(pq, (ng + h_fn(n), ng, n))
        return None

    def go_to(self, r, target, adjacent=False, avoid=None):
        """Step toward target cell (or a cell next to it). True if a move was issued."""
        if r.stuck:
            return False
        tx, ty = target % self.W, target // self.W
        if adjacent:
            goal = lambda c: abs(c % self.W - tx) + abs(c // self.W - ty) == 1  # noqa: E731
            h = lambda c: max(0, abs(c % self.W - tx) + abs(c // self.W - ty) - 1)  # noqa: E731
        else:
            goal = lambda c: c == target  # noqa: E731
            h = lambda c: abs(c % self.W - tx) + abs(c // self.W - ty)  # noqa: E731
        step = self.astar(r.c, goal, h, avoid)
        if step is None:
            return False
        d, n = step
        if self.can_enter(r, n):
            self.do_move(r, d, n)
            return True
        # first step blocked: try another neighbour that does not move away from the target
        here = h(r.c)
        for d2, n2 in self.nbrs(r.c):
            if n2 != n and h(n2) < here and (avoid is None or n2 not in avoid) and self.can_enter(r, n2):
                self.do_move(r, d2, n2)
                return True
        return False

    def go_home(self, r):
        return self.step_by_map(r, self.home_dist)

    def flee(self, r, threats):
        """Move to the neighbour farthest from the threats (ties: closer to home)."""
        if r.stuck:
            return False
        def score(c):
            return (min(self.man(c, t) for t in threats), -self.home_dist[c])
        best = (score(r.c), None, None)
        for d, n in self.nbrs(r.c):
            if self.can_enter(r, n):
                s = score(n)
                if s > best[0]:
                    best = (s, d, n)
        if best[1]:
            self.do_move(r, best[1], best[2])
            return True
        return False

    def leave_vault(self, r):
        """A rover on our vault tile (just spawned) must step off so the next spawn can happen."""
        for d, n in sorted(self.nbrs(r.c), key=lambda dn: -self.home_dist[dn[1]] if self.home_dist[dn[1]] < INF else 0):
            if self.can_enter(r, n):
                self.do_move(r, d, n)
                return True
        return False

    # ------------------------------------------------------------------ spending
    def can_spawn(self):
        if any(r.c == self.home_c for r in self.mine_list) or any(e.c == self.home_c for e in self.enemies):
            return False
        return len(self.mine_list) < self.cfg["max_rovers"]

    def spawn(self, cls):
        cost = self.cost(cls)
        if self.bank - self.spent >= cost and self.can_spawn():
            self.cmds.append(f"S {cls}")
            self.spent += cost
            return True
        return False

    def upgrade(self, u, reserve=0):
        cost = self.up_cost(u)
        if cost is not None and self.bank - self.spent >= cost + reserve:
            self.cmds.append(f"U {u}")
            self.spent += cost
            return True
        return False

    # ------------------------------------------------------------------ composition
    def counts(self):
        c = {k: 0 for k in ("STANDARD", "MINER", "CARRIER", "SCOUT")}
        for r in self.mine_list:
            c[r.cls] += 1
        return c

    def spawn_mix(self, mix, opening=()):
        """Spawn the class furthest below its target share (mix: class -> share). `opening` is a fixed
        list of classes for the first spawns."""
        made = getattr(self, "n_spawned", 0)
        if made < len(opening):
            cls = opening[made]
        else:
            c = self.counts()
            tot = sum(c.values()) + 1
            cls = max(mix, key=lambda k: mix[k] * tot - c[k])
        if self.spawn(cls):
            self.n_spawned = made + 1
            return True
        return False

    # ------------------------------------------------------------------ danger
    def danger_cells(self, radius):
        out = set()
        for e in self.fighters:
            ex, ey = e.x, e.y
            for dy in range(-radius, radius + 1):
                for dx in range(-(radius - abs(dy)), radius - abs(dy) + 1):
                    if self.inb(ex + dx, ey + dy):
                        out.add((ey + dy) * self.W + ex + dx)
        return out

    def turret_cells(self, extra=0):
        rad = self.cfg["turret_range"] + extra
        out = set()
        for vx, vy in self.foe_vaults:
            for dy in range(-rad, rad + 1):
                for dx in range(-(rad - abs(dy)), rad - abs(dy) + 1):
                    if self.inb(vx + dx, vy + dy):
                        out.add((vy + dy) * self.W + vx + dx)
        return out

    # ------------------------------------------------------------------ behaviours
    def mine_walk(self, r, danger=None, flee_r=2, avoid=None, carriers=None, hd_factor=1.0, zone=None):
        """Mine the best ore by gain per trip turn and walk it home. Flee enemy fighters within flee_r.
        With `carriers` (miner id -> carriers serving it): hand the load to a carrier standing next to the
        miner at the end of the turn, and wait (briefly) for a carrier that is close when full.
        With `zone` (a set of cells): mine only there while the zone has known ore, and walk to it to look."""
        if r.id in self.acted:
            return
        m = self.mem.setdefault(r.id, {})
        cap, rate = self.cap(r.cls), self.rate(r.cls)
        if flee_r and self.fighters:
            th = [e.c for e in self.fighters if self.man(e.c, r.c) <= flee_r]
            if th and self.man(r.c, self.home_c) > self.cfg["turret_range"]:
                m.pop("target", None)
                if self.flee(r, th):
                    return
        hd = self.home_dist[r.c]
        full = cap - r.cargo < max(1, rate // 3)
        if r.cargo > 0 and self.turns_left <= hd * 1.3 + 6:
            if not self.go_home(r):
                self.blocked(r)
            return
        crs = carriers.get(r.id, []) if carriers else []
        if crs and r.cargo > 0 and (full or r.cargo >= cap // 3 or self.ore[r.c] <= 0):
            for cr in crs:
                ce = self.moved.get(cr.id, cr.c) if cr.id in self.acted else None
                if ce is not None and self.man(ce, r.c) == 1 and self.cap(cr.cls) > cr.cargo:
                    m["wait"] = 0
                    self.stay(r, f"T {r.id} {cr.id}")
                    return
        if full:
            m["wait"] = m.get("wait", 0) + 1
            if crs and min(self.man(cr.c, r.c) for cr in crs) <= hd and m["wait"] <= min(12, hd):
                self.stay(r)              # its carrier arrives sooner than the walk home
                return
            if not self.go_home(r):
                self.blocked(r)
            return
        m["wait"] = 0
        if self.ore[r.c] > 0 and r.cargo < cap and self.tile[r.c] != MINE:
            self.claimed.add(r.c)
            self.stay(r, f"X {r.id}")
            m["target"] = r.c
            return
        t = self.keep_target(r, m, danger)
        if t is not None and zone and t not in zone:
            t = None
        if t is None and zone:
            t = self.pick_ore(r, "walk", danger, avoid, hd_factor=hd_factor, only=zone)
            if t is None and r.cargo == 0 and r.c not in zone:
                # no ore known in the zone yet: walk to its middle to see it
                tz = min(zone, key=lambda c: self.man(c, self.idx(*self.centre)))
                if self.go_to(r, tz, avoid=avoid):
                    return
        if t is None:
            t = self.pick_ore(r, "walk", danger, avoid, hd_factor=hd_factor)
        m["target"] = t
        if t is not None:
            self.claimed.add(t)
            if self.go_to(r, t, avoid=avoid):
                return
            self.blocked(r)
            return
        if r.cargo > 0:
            if not self.go_home(r):
                self.blocked(r)
            return
        if not self.explore(r, avoid):
            self.blocked(r)

    def keep_target(self, r, m, danger):
        """The rover's current ore target if it is still good. A target the rover has been blocked on for
        2 turns is dropped and avoided for 15 turns (a queue or a narrow corridor is in the way)."""
        t = m.get("target")
        bad = m.setdefault("bad", {})
        for c in [c for c, until in bad.items() if until <= self.turn]:
            del bad[c]
        if t is not None and m.get("blk", 0) >= 2:
            bad[t] = self.turn + 15
            t = None
        if t is None or self.ore[t] <= 0 or t in self.claimed or (danger and t in danger) or self.tile[t] == MINE:
            return None
        return t

    def pick_ore(self, r, mode, danger=None, avoid=None, k=6, home_bias=0.0, hd_factor=1.0, only=None):
        cap, rate = self.cap(r.cls), self.rate(r.cls)
        room = cap - r.cargo
        if rate <= 0 or room <= 0:
            return None
        rx, ry = r.x, r.y
        W = self.W
        best, bs = None, -1.0
        hd0 = self.home_dist[r.c] if self.home_dist[r.c] < INF else 0
        occ = self.cur_occ
        bad = self.mem.get(r.id, {}).get("bad", {})
        for c in (self.ore_cells if only is None else [c for c in self.ore_cells if c in only]):
            if c in self.claimed or (danger and c in danger) or (avoid and c in avoid) or c in bad:
                continue
            o = occ.get(c)
            if o is not None and o != r.id:
                continue
            hd = self.home_dist[c]
            if hd >= INF:
                continue
            d = abs(c % W - rx) + abs(c // W - ry)
            if mode == "pipe":
                # a pipeline miner never walks home: value a cell by its whole ore over walk + mining time
                gain = min(self.ore[c], 3 * cap)
                t = d + gain / rate + k + home_bias * hd + (2 if self.tile[c] == OIL else 0)
                s = gain / t
                if s > bs:
                    bs, best = s, c
                continue
            gain = min(self.ore[c], room)
            mt = -(-gain // rate)
            if mode == "walk":
                # a part-loaded rover owes the walk home anyway: charge only the detour
                t = d + mt + hd_factor * (hd - (hd0 if r.cargo > 0 else 0)) + (2 if self.tile[c] == OIL else 0)
                t = max(t, mt + 1)
            else:
                t = d + mt + k + home_bias * hd + (2 if self.tile[c] == OIL else 0)
            s = gain / t
            if s > bs:
                bs, best = s, c
        return best

    def explore(self, r, avoid=None, prefer=None):
        """Walk to the nearest unknown cell (or the unknown cell nearest to `prefer`)."""
        if r.stuck:
            return False
        W = self.W
        if prefer is not None:
            px, py = prefer % W, prefer // W
        start = r.c
        seen = {start: None}
        q = deque([start])
        found = None
        n_exp = 0
        cands = []
        while q and n_exp < 4000:
            c = q.popleft()
            n_exp += 1
            for d, n in self.nbrs(c):
                if n in seen:
                    continue
                seen[n] = (d, n) if c == start else seen[c]
                if self.tile[n] == UNKNOWN:
                    if prefer is None:
                        found = n
                        break
                    cands.append(n)
                    if len(cands) > 60:
                        break
                    continue
                if self.passable(n) and (avoid is None or n not in avoid):
                    q.append(n)
            if found is not None or len(cands) > 60:
                break
        if prefer is not None and cands:
            found = min(cands, key=lambda c: abs(c % W - px) + abs(c // W - py) + 0.3 * self.man(c, start))
        if found is None:
            return False
        d, n = seen[found]
        if self.can_enter(r, n) and self.passable(n):
            self.do_move(r, d, n)
            return True
        return self.go_to(r, found, avoid=avoid)

    def hunt(self, r, allowed=None, radius=10, patrol=None, retreat_hp=0.0, prefer_soft=True):
        """STANDARD fighter: attack an adjacent enemy (focus fire), else chase the best enemy in reach.
        `allowed` is a set of cells the hunter must not enter (for example the enemy turret zone)."""
        if r.id in self.acted:
            return
        att = self.att(r.cls)
        adj = [e for e in self.enemies if self.man(e.c, r.c) <= self.cfg["attack_range"]]
        if adj:
            def key(e):
                left = e.hp - self.planned_dmg.get(e.id, 0)
                return (left > att, left, e.cls == "STANDARD")
            e = min(adj, key=key)
            self.planned_dmg[e.id] = self.planned_dmg.get(e.id, 0) + att
            self.stay(r, f"A {r.id} {e.id}")
            return
        if retreat_hp and r.hp <= retreat_hp * self.maxhp(r.cls):
            if self.go_home(r):
                return
        targets = [e for e in self.enemies if self.man(e.c, r.c) <= radius and (allowed is None or e.c not in allowed)]
        if targets:
            def tkey(e):
                soft = 0 if (e.cls != "STANDARD" or not prefer_soft) else 4
                return self.man(e.c, r.c) + soft - (2 if e.cargo > 0 else 0)
            e = min(targets, key=tkey)
            if self.go_to(r, e.c, adjacent=True, avoid=allowed):
                return
        else:
            recent = [(t, c) for t, c, cls, o in self.sight.values()
                      if self.turn - t <= 12 and (allowed is None or c not in allowed)]
            if recent:
                t, c = min(recent, key=lambda tc: self.man(tc[1], r.c) - tc[0] * 0.01)
                if self.man(c, r.c) > 1 and self.go_to(r, c, adjacent=True, avoid=allowed):
                    return
            elif patrol is not None and self.man(r.c, patrol) > 2:
                if self.go_to(r, patrol, avoid=allowed):
                    return
        self.blocked(r)

    def raid(self, r):
        """Stand on an enemy vault (drains its bank, blocks its spawns). Go home when full.
        Returns False if the raid is not possible this turn (the caller then does something else)."""
        if r.cargo >= self.cap(r.cls):
            if not self.go_home(r):
                self.blocked(r)
            return True
        if r.c in self.foe_vault_cells:
            self.stay(r)
            return True
        vc = min(self.foe_vault_cells, key=lambda c: self.man(c, r.c))
        tx, ty = vc % self.W, vc // self.W
        step = self.astar(r.c, lambda c: c == vc, lambda c: abs(c % self.W - tx) + abs(c // self.W - ty))
        if step and self.can_enter(r, step[1]):
            self.do_move(r, *step)
            return True
        return False

    # ------------------------------------------------------------------ pipeline (MINER -> CARRIER)
    def pipeline(self, miners, carriers, danger=None, flee_r=2, avoid=None, hd_factor=0.5, per_miner=1,
                 forward=None):
        """MINERs mine as walk-home miners, but hand their load to a CARRIER that comes to them and keep
        mining. CARRIERs go to the miners where a pickup saves the most walking (cargo x distance home),
        and haul to the vault once they cannot take another big load. With no carrier near, a miner
        walks home itself, so the pipeline is never worse than plain mining. Miners whose id is in
        `forward` mine the centre cluster (see mine_walk's zone)."""
        if not carriers:
            self.process(miners, lambda r: self.mine_walk(
                r, danger, flee_r, avoid, zone=self.centre_zone if forward and r.id in forward else None))
            return
        mcap = max((self.cap(m.cls) for m in miners), default=0)
        served = {}      # miner id -> [carriers]
        serving = {}     # carrier id -> miner
        free = []
        for cr in carriers:
            mem = self.mem.setdefault(cr.id, {})
            hd = self.home_dist[cr.c]
            if cr.cargo > 0 and (self.cap(cr.cls) - cr.cargo < mcap // 2 or self.turns_left <= hd * 1.5 + 10):
                mem.pop("serve", None)
                continue                                  # full enough: going home
            free.append(cr)
        mmap = {m.id: m for m in miners}
        # keep assignments that are still useful, then hand out the rest by value
        for cr in list(free):
            mid = self.mem[cr.id].get("serve")
            if mid in mmap and len(served.get(mid, [])) < per_miner and self.mem[cr.id].get("blk", 0) < 3:
                served.setdefault(mid, []).append(cr)
                serving[cr.id] = mmap[mid]
                free.remove(cr)
            else:
                self.mem[cr.id].pop("serve", None)
        def value(m):
            hd = self.home_dist[m.c] if self.home_dist[m.c] < INF else 0
            return (m.cargo + 0.3 * self.cap(m.cls)) * hd
        for m in sorted((m for m in miners if m.id not in served), key=value, reverse=True):
            if not free:
                break
            if self.home_dist[m.c] < 4:
                continue                                  # close to home: it walks
            cr = min(free, key=lambda c: self.man(c.c, m.c))
            free.remove(cr)
            served[m.id] = [cr]
            serving[cr.id] = m
            self.mem[cr.id]["serve"] = m.id

        def carrier(cr):
            if flee_r and self.fighters:
                th = [e.c for e in self.fighters if self.man(e.c, cr.c) <= flee_r]
                if th and self.man(cr.c, self.home_c) > self.cfg["turret_range"] and self.flee(cr, th):
                    return
            m = serving.get(cr.id)
            if m is not None:
                if self.man(m.c, cr.c) == 1:
                    self.stay(cr)            # wait next to the miner for the hand-off
                    return
                if not self.go_to(cr, m.c, adjacent=True, avoid=avoid):
                    self.blocked(cr)
                return
            if cr.cargo > 0:
                if not self.go_home(cr):
                    self.blocked(cr)
                return
            if self.home_dist[cr.c] < 2 and self.go_to_ring(cr, 3):
                return
            self.stay(cr)

        self.process(sorted(carriers, key=lambda r: self.home_dist[r.c]), carrier)
        self.process(miners, lambda m: self.mine_walk(
            m, danger, flee_r, avoid, carriers=served, hd_factor=hd_factor,
            zone=self.centre_zone if forward and m.id in forward else None))

    def go_to_ring(self, r, ring):
        """Step to a neighbour farther from home (used to clear the deposit cells)."""
        for d, n in self.nbrs(r.c):
            if self.home_dist[n] > self.home_dist[r.c] and self.home_dist[n] <= ring and self.can_enter(r, n):
                self.do_move(r, d, n)
                return True
        return False

    def scout(self, r, scans_max=8, scan_every=20, reserve=100, prefer=None, flee_r=3):
        """Explore unknown ground (nearest to `prefer` if given), scanning for mines now and then."""
        if r.id in self.acted:
            return
        th = [e.c for e in self.fighters if self.man(e.c, r.c) <= flee_r]
        if th and self.flee(r, th):
            return
        m = self.mem.setdefault(r.id, {})
        sc = m.get("scans", 0)
        if (sc < scans_max and self.turn - m.get("last_scan", -99) >= scan_every
                and self.bank - self.spent >= self.cfg["scan_cost"] + reserve
                and all(self.man(r.c, c) > self.cfg["scan_radius"] for c in self.last_scan_cells)):
            self.spent += self.cfg["scan_cost"]
            m["scans"] = sc + 1
            m["last_scan"] = self.turn
            self.last_scan_cells.append(r.c)
            self.stay(r, f"R {r.id}")
            return
        if not self.explore(r, prefer=prefer):
            if prefer is None or not self.go_to(r, prefer):
                self.blocked(r)


def run(bot_cls):
    bot = bot_cls()
    print("READY", flush=True)
    while True:
        bot.read_turn()
        try:
            bot.begin()
            bot.acted = set()
            bot.decide()
        except Exception as e:  # noqa: BLE001
            import traceback
            log(f"[turn {bot.turn}] sparring error: {e!r}")
            traceback.print_exc(file=sys.stderr)
        if DEBUG and DEBUG_T[0] <= bot.turn <= DEBUG_T[1]:
            log(f"[turn {bot.turn}] mine {[(r.id, r.x, r.y, r.cargo, bot.ore[r.c], bot.mem.get(r.id)) for r in bot.mine_list]}")
            log(f"[turn {bot.turn}] cmds {bot.cmds}")
        print(f"{bot.turn};" + ";".join(bot.cmds), flush=True)
