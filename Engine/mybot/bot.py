#!/usr/bin/env python3
"""Code Conquest bot entry point.

The protocol, parsing, persistent game state and command output stay here.
Specialized decisions are delegated to strategies/ and movement to utils/.
"""

import sys
import time

from config import HEAT_MEMORY, HEAT_RADIUS, HEAT_COST, HEAT_ARMY_ONLY, ARMY_OWN_HALF
from config import FLEE_THREAT, FLEE_HOME, FLEE_WOUNDED, NEAR_COST, OIL_COST, OIL_NEAR
from config import LATE_GUARD, LATE_HEAT_RADIUS, LATE_HOME_CARGO, LATE_FDIST, STD_AVOID, FLEE_WEAK
from config import SURVEY, MIRROR, WATCH, ZONE_PLAN, USE_PORTALS, PORTAL_FROM
from config import DIRS, UPGRADES, THREAT_RADIUS, FLEE_RADIUS, DEATH_MEMORY, DEATH_RADIUS, HOME_ALERT, RESPONDER_RANGE, HOME_NO_FLEE, RESPONDERS, PORTAL_GUARDS, MAX_GUARDS, GUARD_MIN_ROVERS, GUARD_CLASS, LOSS_ALERT, LOSS_WINDOW, ADAPT
from strategies import combat, economy, exploration, mining, survey, zones
from strategies.profile import Profile
from utils.pathfinding import bfs_plan, bfs_step, build_grid, distance, passable, distance_map, cost_plan, weighted_plan


def log(*args):
    """Write diagnostics to stderr; stdout is reserved for game commands."""
    print(*args, file=sys.stderr, flush=True)


def read_block():
    """Read lines until END. Return the lines before END."""
    lines = []
    for raw in sys.stdin:
        line = raw.strip()
        if line == "END":
            return lines
        lines.append(line)
    sys.exit(0)  # Engine closed stdin: game over.


class Bot:
    def __init__(self):
        iterator = iter(read_block())
        _, me, n_players, width, height, max_turns = next(iterator).split()

        self.me = int(me)
        self.P = int(n_players)
        self.W = int(width)
        self.H = int(height)
        self.max_turns = int(max_turns)

        self.cfg = {}
        for _ in range(int(next(iterator).split()[1])):
            key, value = next(iterator).split()
            self.cfg[key] = int(value)

        self.vaults = {}
        for _ in range(int(next(iterator).split()[1])):
            player, x, y = map(int, next(iterator).split())
            self.vaults[player] = (x, y)

        self.home = self.vaults[self.me]

        # Information remembered between turns.
        self.tile = {}
        self.mines = set()    # every mine we have seen and not seen cleared
        self.ore = {}
        self.coins = {}
        self.portals = {}
        self.spawned = 0
        self.last_scan = -99
        self.turn_start = time.perf_counter()
        self.time_budget = 0.15   # seconds: stop planning new paths after this (limit is 0.25)
        self.last_move = {}   # rover id -> (position, cell it tried to enter) last turn
        self.bounces = {}     # rover id -> consecutive turns its move bounced
        self.waits = {}       # rover id -> consecutive turns it wanted to move but was held back
        self.prev_pos = {}    # rover id -> position last turn (to notice losses)
        self.deaths = []      # (turn, position) of our recently lost rovers
        self.guards = {}      # our-side portal cell -> id of the rover guarding it
        self.guard_return = set()   # guards that came out at the far end and are stepping back in
        self.losses = []      # our losses, kept LOSS_WINDOW turns (adapts spawns and upgrades)
        self.under_attack = False
        self.prev_hp = {}     # rover id -> hp last turn
        self.prev_enemy_cells = []   # enemy positions last turn (attacks use start-of-turn positions)
        self.mine_hits = 0    # our rovers hit by a concealed mine so far (estimated)
        self.prev_enemies = []   # (position, owner) of enemies last turn
        self.profile = Profile()  # V2 (M2): what the opponents are doing
        self.ore_turn = {}        # V2 (M5): cell -> turn its ore was last seen
        self.orbits = self._symmetry_orbits()
        self._ore_est = (-99, 0)
        self.ore_known = 0.0
        self.heat_seen = {}       # V2 (M3): cell -> last turn an enemy fighter was seen on or next to it
        self.gate_closed = False  # V3 (C5): the spawn gate (C2) has closed once
        self.late_guard = False
        self.covered = set()      # V3 (C9): cells where a mine would be known to us (sensed or scanned)
        self.scout_built = False  # V3 (C9): the survey SCOUT has appeared
        self.survey_done = 0
        self.share = {}
        self.reserve = None       # V3 (C11): the ore cells held back, once fixed
        self.portal_tried = set() # V3 (E2): portal ends a rover has tried
        self.portal_runner = None
        self.reserve_open = True
        self.orbit_of = {c: orb for orb in self.orbits for c in orb}
        self._logged = set()

    def read_turn(self):
        """Parse the current TURN block and update the bot's world state."""
        iterator = iter(read_block())
        self.turn_start = time.perf_counter()
        self.turn = int(next(iterator).split()[1])

        self.players = {}
        for _ in range(int(next(iterator).split()[1])):
            player, bank, alive, *levels = map(int, next(iterator).split())
            self.players[player] = {
                "bank": bank,
                "alive": alive,
                "levels": dict(zip(UPGRADES, levels)),
            }

        self.my_rovers, self.enemies = [], []
        for _ in range(int(next(iterator).split()[1])):
            rid, owner, x, y, hp, cargo, rover_class, stuck = next(iterator).split()
            rover = {
                "id": int(rid),
                "owner": int(owner),
                "x": int(x),
                "y": int(y),
                "hp": int(hp),
                "cargo": int(cargo),
                "cls": rover_class,
                "stuck": stuck == "1",
            }
            (self.my_rovers if rover["owner"] == self.me else self.enemies).append(rover)

        # CHANGE: remember mines. A mine seen by detection is reported as '.' again once it is out of
        # detection range, so only forget it when a cell we sense now shows clear or a rover stands on it.
        sensed = self._sensed_cells()
        occupied = {(r["x"], r["y"]) for r in self.my_rovers + self.enemies}
        seen_now = []
        for _ in range(int(next(iterator).split()[1])):
            x, y, tile_type, ore_amount, coin_amount = next(iterator).split()
            position = (int(x), int(y))
            seen_now.append(position)
            if tile_type == "H":
                self.mines.add(position)
            elif position in self.mines and (position in sensed or position in occupied):
                self.mines.discard(position)
            tile_type = "H" if position in self.mines else tile_type
            if self.tile.get(position) != tile_type:
                self.tile[position] = tile_type
                self.grid_key = None          # walkable grid must be rebuilt
            self.ore[position] = int(ore_amount)
            self.ore_turn[position] = self.turn
            self.coins[position] = int(coin_amount)
        survey.update(self)
        if any(r["cls"] == "SCOUT" for r in self.my_rovers):
            self.scout_built = True
        if MIRROR:
            survey.mirror_cells(self, seen_now)

        for _ in range(int(next(iterator).split()[1])):
            ax, ay, bx, by = map(int, next(iterator).split())
            if USE_PORTALS and (ax, ay) not in self.portals:
                self.grid_key = None      # V3 (E2): a new pair is a new shortcut
            self.portals[(ax, ay)] = (bx, by)
            self.portals[(bx, by)] = (ax, ay)

        for _ in range(int(next(iterator).split()[1])):
            log(f"[turn {self.turn}] engine warning: {next(iterator)}")

    def log_once(self, key, msg):
        if key not in self._logged:
            self._logged.add(key)
            log(msg)

    def _sensed_cells(self):
        """Cells inside our mine-detection range this turn (engine: dx*dx + dy*dy <= r*r + r)."""
        cells = set()
        up = self.cfg.get("up_sense", 1) * self.level("SENSOR")
        sources = [(self.home, self.cfg.get("base_sense", 0) + up)]
        for r in self.my_rovers:
            extra = 0 if r["cls"] == "STANDARD" else self.cfg.get(f"{r['cls'].lower()}_sense", 0)
            sources.append(((r["x"], r["y"]), self.cfg.get("base_sense", 0) + up + extra))
        for (x0, y0), rad in sources:
            for dx in range(-rad, rad + 1):
                for dy in range(-rad, rad + 1):
                    if dx * dx + dy * dy <= rad * rad + rad:
                        cells.add((x0 + dx, y0 + dy))
        return cells

    def _symmetry_orbits(self):
        """V2 (M5): the map is symmetric (2 players: 180° rotation; 4: mirrored on both axes). Keep the
        transforms that map the set of vaults onto itself and group every cell with its images."""
        W, H = self.W, self.H
        moves = [lambda x, y: (W - 1 - x, H - 1 - y), lambda x, y: (W - 1 - x, y), lambda x, y: (x, H - 1 - y)]
        vaults = set(self.vaults.values())
        group = [g for g in moves if {g(*v) for v in vaults} == vaults]
        seen, orbits = set(), []
        for y in range(H):
            for x in range(W):
                if (x, y) in seen:
                    continue
                orb = {(x, y)} | {g(x, y) for g in group}
                seen |= orb
                orbits.append(tuple(orb))
        return orbits

    def ore_left(self):
        """V2 (M5): estimated ore still on the map. Each cell takes its own last-seen value, unless a mirror
        image of it was seen more recently: then the opponents are assumed to deplete their side as we do
        ours. Cells never seen (nor any image) get the average of the cells we know."""
        if 0 <= self.turn - self._ore_est[0] < 3:      # refreshed every 3 turns (speed)
            return self._ore_est[1]
        seen_at, ore = self.ore_turn, self.ore
        total, known, unknown = 0, 0, 0
        for orb in self.orbits:
            fresh = max(orb, key=lambda c: seen_at.get(c, -1))
            tf = seen_at.get(fresh, -1)
            if tf < 0:
                unknown += len(orb)
                continue
            for c in orb:
                t = seen_at.get(c, -1)
                total += ore[c] if t >= 0 and tf - t <= 20 else ore[fresh]
            known += len(orb)
        if known:
            total += total * unknown // known
        self.ore_known = known / max(1, known + unknown)
        self._ore_est = (self.turn, total)
        return total

    # Shared game-state helpers used by all strategy modules.
    def level(self, name):
        return self.players[self.me]["levels"][name]

    def stat(self, rover_class, key):
        """Class multiplier in percent, or vision/sense bonus."""
        if rover_class == "STANDARD":
            return 100 if key in ("hp", "cargo", "mine", "attack") else 0
        return self.cfg[f"{rover_class.lower()}_{key}"]

    def cost(self, rover_class):
        if rover_class == "STANDARD":
            return self.cfg["spawn_cost"]
        return self.cfg[f"{rover_class.lower()}_cost"]

    def cargo_cap(self, rover):
        return (
            self.cfg["base_cargo"] + self.cfg["up_cargo"] * self.level("CARGO")
        ) * self.stat(rover["cls"], "cargo") // 100

    def passable(self, position, blocked):
        return passable(self, position, blocked)

    def bfs_step(self, start, is_goal, blocked):
        return bfs_step(self, start, is_goal, blocked)

    def distance(self, a, b):
        return distance(a, b)

    def _prepare(self):
        self.turns_left = self.max_turns - self.turn
        self.danger = set()
        r = self.cfg["turret_range"]
        for p, (vx, vy) in self.vaults.items():
            if p == self.me or not self.players[p]["alive"]:
                continue
            for dx in range(-r, r + 1):
                for dy in range(-(r - abs(dx)), r - abs(dx) + 1):
                    self.danger.add((vx + dx, vy + dy))
        key = frozenset(self.danger)
        if getattr(self, "grid_key", None) != key:
            build_grid(self)
            self.grid_key = key
            # V2 (M3): walking distance to the nearest enemy vault (decides which half an ore cell is on)
            if ARMY_OWN_HALF:
                others = [v for p, v in self.vaults.items() if p != self.me]
                self.enemy_dist = distance_map(self, others, self.nbr_all)
        # V3 (C9/C10): each cell's share of the way to the enemy vault (refreshed every 10 turns)
        if (SURVEY in ("scout", "both") or WATCH or ZONE_PLAN) and (not self.share or self.turn % 10 == 0):
            survey.setup(self)
        dr = self.cfg["deposit_range"]
        hx, hy = self.home
        sources = [(hx + dx, hy + dy) for dx in range(-dr, dr + 1) for dy in range(-dr, dr + 1)
                   if abs(dx) + abs(dy) <= dr and 0 <= hx + dx < self.W and 0 <= hy + dy < self.H
                   and self.tile.get((hx + dx, hy + dy), ".") not in "#"]
        self.home_dist = distance_map(self, sources)
        self.planned_dmg = {}
        # CHANGE: a rover that tried to move but is still in the same cell bounced (usually against an
        # enemy that wants the same cell every turn). Count consecutive bounces to break such livelocks.
        bounces = {}
        for r in self.my_rovers:
            last = self.last_move.get(r["id"])
            if last and last[0] == (r["x"], r["y"]):
                bounces[r["id"]] = self.bounces.get(r["id"], 0) + 1
        self.bounces = bounces
        self.avoid = {rid: self.last_move[rid][1] for rid, n in bounces.items() if n >= 2}
        self.last_move = {}
        rng = self.cfg["attack_range"]
        # CHANGE: danger map. Fighters (attack >= 20) can step once and hit, so their reach is
        # THREAT_RADIUS; weaker rovers only threaten adjacent cells.
        self.fighters = [e for e in self.enemies if self.enemy_attack(e) >= 20]
        self.enemy_zone = set()
        for e in self.enemies:
            reach = THREAT_RADIUS if self.enemy_attack(e) >= 20 else rng
            for dx in range(-reach, reach + 1):
                for dy in range(-(reach - abs(dx)), reach - abs(dx) + 1):
                    self.enemy_zone.add((e["x"] + dx, e["y"] + dy))
        # cells next to where our rovers were lost recently
        alive = {r["id"] for r in self.my_rovers}
        combat_losses = []   # V2: owners of the enemies in range of each rover we lost in combat
        for rid, p in self.prev_pos.items():
            if rid not in alive:
                self.deaths.append((self.turn, p))
                owners = {o for c, o in self.prev_enemies if distance(c, p) <= rng}
                if owners:
                    combat_losses.append(owners)
                    self.log_once("loss", f"[turn {self.turn}] first combat loss")
        # CHANGE: count mine hits. With no enemy in attack range at the start of last turn, a rover that
        # moved and lost >= hazard_damage HP, or vanished, was hit by a concealed mine.
        hz = self.cfg.get("hazard_damage", 60)
        cur = {r["id"]: r for r in self.my_rovers}
        for rid, p in self.prev_pos.items():
            if any(distance(e, p) <= rng for e in self.prev_enemy_cells) or p in self.danger:
                continue
            r = cur.get(rid)
            if r is None or ((r["x"], r["y"]) != p and self.prev_hp.get(rid, 0) - r["hp"] >= hz):
                self.mine_hits += 1
        self.prev_hp = {r["id"]: r["hp"] for r in self.my_rovers}
        self.prev_enemy_cells = [(e["x"], e["y"]) for e in self.enemies]
        self.prev_enemies = [((e["x"], e["y"]), e["owner"]) for e in self.enemies]
        self.prev_pos = {r["id"]: (r["x"], r["y"]) for r in self.my_rovers}
        # V2 (M2): only combat losses (an enemy was in attack range) count as being attacked.
        self.losses = [(t, o) for t, o in self.losses + [(self.turn, o) for o in combat_losses]
                       if self.turn - t <= LOSS_WINDOW]
        self.under_attack = ADAPT and len(self.losses) >= LOSS_ALERT
        self.profile.update(self, combat_losses)
        economy.track(self, combat_losses)   # V3: real spawns (C8), income and losses (C2, C6)
        self.deaths = [(t, p) for t, p in self.deaths if self.turn - t <= DEATH_MEMORY]
        # V2 (M3): heat = cells where an enemy fighter was seen within HEAT_MEMORY turns (our turret
        # zone excluded: we fight there).
        tr = self.cfg["turret_range"]
        # V3 (C5): the late guard (ARMY, and no more spawns) widens heat
        self.late_guard = LATE_GUARD and self.profile.label == "ARMY" and self.gate_closed
        hr = LATE_HEAT_RADIUS if self.late_guard else HEAT_RADIUS
        for e in self.fighters:
            for dx in range(-hr, hr + 1):
                for dy in range(-(hr - abs(dx)), hr - abs(dx) + 1):
                    self.heat_seen[(e["x"] + dx, e["y"] + dy)] = self.turn
        self.heat_seen = {c: t for c, t in self.heat_seen.items() if self.turn - t <= HEAT_MEMORY}
        self.heat = {c for c in self.heat_seen if distance(c, self.home) > tr} \
            if not HEAT_ARMY_ONLY or self.profile.label == "ARMY" else set()
        far = 1 << 30
        self.own_half = (lambda c: self.home_dist.get(c, far) <= self.enemy_dist.get(c, far)) \
            if ARMY_OWN_HALF and self.profile.label == "ARMY" else None
        zones.update(self)    # V3 (C11)
        self.death_zone = set()
        for _, (x, y) in self.deaths:
            for dx in range(-DEATH_RADIUS, DEATH_RADIUS + 1):
                for dy in range(-(DEATH_RADIUS - abs(dx)), DEATH_RADIUS - abs(dx) + 1):
                    self.death_zone.add((x + dx, y + dy))

        # CHANGE: home defence. Enemies inside our turret range are fought by everyone nearby.
        tr = self.cfg["turret_range"]
        hx, hy = self.home
        self.home_zone = {(hx + dx, hy + dy) for dx in range(-tr, tr + 1)
                          for dy in range(-(tr - abs(dx)), tr - abs(dx) + 1)}
        self.intruders = [e for e in self.enemies
                          if distance((e["x"], e["y"]), self.home) <= tr + HOME_ALERT]
        self._threat_map()

    def _threat_map(self):
        """V3 (C4): fdist = walking distance (up to 6) from the nearest visible enemy fighter that is not
        inside our turret zone (those are fought, HOME_NO_FLEE); near_cost = extra path cost per cell for
        non-fighters (cells a fighter can reach next turn, and oil near fighters)."""
        self.fdist, self.near_cost = {}, {}
        # STD_AVOID: our STANDARDs avoid fighters too while they would lose a one-on-one duel (C3's test)
        self.std_weak = STD_AVOID and FLEE_THREAT and not economy.duel_ok(self)
        if not FLEE_THREAT:
            return
        srcs = [(e["x"], e["y"]) for e in self.fighters
                if not (HOME_NO_FLEE and (e["x"], e["y"]) in self.home_zone)]
        if not srcs:
            return
        nbr = self.nbr_all
        dist = {s: 0 for s in srcs}
        queue = list(dist)
        head = 0
        while head < len(queue):
            cur = queue[head]
            head += 1
            d = dist[cur] + 1
            if d > 6:
                continue
            nxt_cells = nbr.get(cur)
            if nxt_cells is None:     # a fighter on a cell we do not treat as walkable (e.g. a portal)
                nxt_cells = [(cur[0] + dx, cur[1] + dy) for dx, dy in DIRS.values()
                             if (cur[0] + dx, cur[1] + dy) in nbr]
            for nxt in nxt_cells:
                if nxt not in dist:
                    dist[nxt] = d
                    queue.append(nxt)
        self.fdist = dist
        home_zone, tile = self.home_zone, self.tile
        cost = {}
        for c, d in dist.items():
            if c in home_zone:
                continue
            extra = NEAR_COST if d <= 2 else 0
            if d <= OIL_NEAR and tile.get(c) == "~":
                extra += OIL_COST
            if extra:
                cost[c] = extra
        self.near_cost = cost

    def avoids(self, rover):
        """V3 (C4): does this rover keep out of reach of enemy fighters? Non-fighters always; STANDARDs
        (STD_AVOID) while they would lose a duel, outside our turret zone."""
        if rover["cls"] != "STANDARD":
            return True
        return self.std_weak and (rover["x"], rover["y"]) not in self.home_zone

    def _flee(self, rover, intents, claimed, fixed, enemy_cells):
        """V3 (C4): one step away from enemy fighters. Candidates are staying and the free neighbours.
        Key: safe next turn (fdist >= 3; entering oil counts one less, since the rover is then stuck for a
        turn), then (FLEE_HOME) nearer home, then further from fighters. Weak enemies (MINERs etc.) only
        threaten adjacent cells. Returns True when the rover's turn is decided (a move, or staying put)."""
        pos = (rover["x"], rover["y"])
        rng = self.cfg["attack_range"]
        weak = [(e["x"], e["y"]) for e in self.enemies if e not in self.fighters
                and not (HOME_NO_FLEE and (e["x"], e["y"]) in self.home_zone)] if rover["cls"] != "STANDARD" else []

        def eff(c):
            v = self.fdist.get(c, 7)
            if c != pos and self.tile.get(c) == "~":
                v -= 1
            if any(distance(c, w) <= rng + (0 if c == pos else 1) for w in weak):
                v = min(v, 2)
            return v

        cands = [pos]
        if not rover["stuck"]:
            for dx, dy in DIRS.values():
                c = (pos[0] + dx, pos[1] + dy)
                if c in enemy_cells or c in fixed:
                    continue
                if not passable(self, c, (), () if pos in self.danger else self.danger):
                    continue
                cands.append(c)
        hd = self.home_dist
        # FLEE_HOME "fighters": home only counts when a fighter is the threat (not a weak enemy)
        home = FLEE_HOME is True or (FLEE_HOME == "fighters" and self.fdist.get(pos, 99) <= FLEE_RADIUS + 1)
        key = lambda c: (min(eff(c), 3), -hd.get(c, 999) if home else 0, eff(c), c == pos)
        ranked = sorted(cands, key=key, reverse=True)
        best = ranked[0]
        if best == pos:
            return False      # nothing better than staying put
        better = [c for c in ranked if key(c) > key(pos)]
        intents[rover["id"]] = (best, best, "flee")
        self.flee_opts[rover["id"]] = better
        claimed.add(best)
        return True

    def enemy_attack(self, e):
        lv = self.players.get(e["owner"], {}).get("levels", {}).get("WEAPON", 0)
        return (self.cfg["base_attack"] + self.cfg["up_attack"] * lv) * self.stat(e["cls"], "attack") // 100

    def decide(self):
        commands = []
        self._prepare()

        # Team-level production and upgrade decisions.
        bank_state = [economy.handle_team(self, commands)]

        # Cells other rovers stand on or are heading to: ore/coin goals skip them.
        claimed = {
            (rover["x"], rover["y"])
            for rover in self.my_rovers + self.enemies
        }
        self._claimed = claimed

        near_home = lambda cell: (
            distance(cell, self.home) <= self.cfg["deposit_range"]
        )

        # Only consider carriers that are not already two-thirds full.
        carriers = [
            rover for rover in self.my_rovers
            if rover["cls"] == "CARRIER"
            and rover["cargo"] < self.cargo_cap(rover) * 2 // 3
        ]

        # CHANGE (traffic): moves are planned first and resolved together afterwards (priority
        # inheritance with backtracking), so our own rovers never wall each other in.
        enemy_cells = {(e["x"], e["y"]) for e in self.enemies}
        fixed = {(r["x"], r["y"]) for r in self.my_rovers if r["stuck"]}   # friends that will not move
        # friends standing on ore with room will most likely mine this turn: plan around them
        busy = {(r["x"], r["y"]) for r in self.my_rovers
                if r["cls"] in ("MINER", "STANDARD") and self.ore.get((r["x"], r["y"]), 0) > 0
                and r["cargo"] < self.cargo_cap(r)}
        intents = {}          # rover id -> (first cell, goal cell, kind)
        self.flee_opts = {}   # V3 (C4): rover id -> fallback flee cells, best first
        self.hold = set()     # V3 (E1): cells of rovers that must not be pushed this turn

        def move(rover, goal, kind="go"):
            """Plan one move for this rover towards the nearest cell where goal(cell) holds.
            Returns False when the rover cannot move or no such cell is reachable."""
            position = (rover["x"], rover["y"])
            if rover["stuck"]:
                return False
            walls = (enemy_cells | fixed | busy) - {position}
            avoid = self.avoid.get(rover["id"])
            if avoid:
                walls = walls | {avoid}
            search = bfs_plan
            if self.near_cost and self.avoids(rover):   # V3 (C4): so is reach of fighters, and oil
                extra = self.near_cost
                if self.heat:
                    extra = dict(extra)
                    for c in self.heat:
                        extra[c] = extra.get(c, 0) + HEAT_COST
                search = lambda b, s, g, w: weighted_plan(b, s, g, w, extra)
            elif self.heat and rover["cls"] != "STANDARD":      # V2 (M3): heat is expensive for non-fighters
                search = lambda b, s, g, w: cost_plan(b, s, g, w, self.heat, HEAT_COST)
            plan = search(self, position, goal, walls)
            if plan is None and busy:
                plan = search(self, position, goal, (walls - busy) | fixed)
            if plan is None:
                return False
            intents[rover["id"]] = (plan[0], plan[1], kind)
            claimed.add(plan[1])
            return True

        def act(rover):
            position = (rover["x"], rover["y"])
            room = self.cargo_cap(rover) - rover["cargo"]

            # First priority: attack an in-range enemy with a STANDARD rover.
            if combat.handle(self, rover, commands):
                return

            # V2 (M4): a STANDARD about to meet a stronger group walks back into our turret zone.
            if combat.should_retreat(self, rover) and move(rover, lambda c: c in self.home_zone, "flee"):
                return

            # CHANGE: STANDARDs near home converge on enemies at our vault.
            if RESPONDERS and rover["cls"] == "STANDARD" and self.intruders:
                d = self.home_dist.get(position)
                if d is not None and d <= RESPONDER_RANGE:
                    spots = {(e["x"], e["y"]) for e in self.intruders}
                    if move(rover, lambda c: any(distance(c, t) <= 1 for t in spots), "flee"):
                        return

            # V3 (C4): non-fighters keep out of reach of enemy fighters (one step, safest first).
            if FLEE_THREAT and self.avoids(rover):
                fd = self.fdist.get(position, 99)
                rng = self.cfg["attack_range"]
                trigger = fd <= FLEE_RADIUS or FLEE_WEAK and rover["cls"] != "STANDARD" and any(
                    e not in self.fighters and distance((e["x"], e["y"]), position) <= rng
                    and not (HOME_NO_FLEE and (e["x"], e["y"]) in self.home_zone) for e in self.enemies)
                if not trigger and FLEE_WOUNDED and fd == FLEE_RADIUS + 1:
                    near = sum(self.enemy_attack(e) for e in self.fighters
                               if distance((e["x"], e["y"]), position) <= FLEE_RADIUS + 1)
                    trigger = 2 * near >= rover["hp"]
                if trigger:
                    if self._flee(rover, intents, claimed, fixed, enemy_cells):
                        return
                    # staying is safest: mine if we can, otherwise wait
                    if room > 0 and rover["cls"] in ("MINER", "STANDARD") and self.ore.get(position, 0) > 0:
                        commands.append(f"X {rover['id']}")
                    return

            # CHANGE: non-fighters step away from adjacent enemies instead of dying in place.
            elif rover["cls"] != "STANDARD":
                rng = self.cfg["attack_range"]
                threats = [((e["x"], e["y"]), FLEE_RADIUS if e in self.fighters else rng + 1)
                           for e in self.enemies
                           if not (HOME_NO_FLEE and (e["x"], e["y"]) in self.home_zone)   # CHANGE: fight those
                           and distance((e["x"], e["y"]), position) <= (FLEE_RADIUS if e in self.fighters else rng)]
                if threats and move(rover, lambda c: all(distance(c, t) > r for t, r in threats), "flee"):
                    return

            # V3 (C5): late against an army, a loaded rover near enemy fighters banks what it carries
            if self.late_guard and rover["cargo"] >= LATE_HOME_CARGO * self.cargo_cap(rover) and (
                    self.fdist.get(position, 99) <= LATE_FDIST
                    or any((position[0] + dx, position[1] + dy) in self.heat
                           for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))):
                if move(rover, near_home, "home"):
                    return

            # CHANGE: end-game recall - bring cargo home before the game ends.
            if rover["cargo"] > 0:
                d = self.home_dist.get(position)
                if d is not None and self.turns_left <= d + 3:
                    move(rover, near_home, "home")
                    return

            # Second priority: collect nearby dropped coins.
            coin_goal = lambda cell: (
                self.coins.get(cell, 0) > 0
                and (cell not in claimed or cell == position)
                and (not self.avoids(rover)           # V3 (C4): non-fighters skip coins next to the
                     or self.fdist.get(cell, 99) > 2)  # fighters that dropped them
            )
            if (
                room > 0
                and any(
                    amount > 0 and distance(cell, position) <= 6
                    for cell, amount in self.coins.items()
                )
                and move(rover, coin_goal)
            ):
                return

            # Specialized decisions.

            if survey.handle_scout(self, rover, commands, move, bank_state):     # V3 (C9, C10)
                return
            if survey.maybe_scan(self, rover, commands, bank_state):
                return

            if exploration.handle(
                self, rover, commands, move, bank_state
            ):
                return

            mining.handle(
                self, rover, commands, move, near_home, carriers
            )

        # Attacks first, STANDARDs before the others, so focus fire knows the damage already planned.
        attacked = set()
        for rover in sorted(self.my_rovers, key=lambda r: r["cls"] != "STANDARD"):
            if combat.handle(self, rover, commands):
                attacked.add(rover["id"])
                fixed.add((rover["x"], rover["y"]))
                busy.discard((rover["x"], rover["y"]))

        guarding = self._portal_guards(commands, fixed, busy, claimed, move, attacked)
        if USE_PORTALS:
            guarding = guarding | self._portal_try(commands, fixed, busy, claimed, move, attacked)

        order = self.my_rovers
        if FLEE_THREAT and self.fdist:
            # V3 (C4): threatened rovers plan first (before the time budget runs out, and before others
            # claim the cells they need)
            order = sorted(order, key=lambda r: self.fdist.get((r["x"], r["y"]), 99))
        for rover in order:
            if rover["id"] in attacked or rover["id"] in guarding:
                continue
            before = len(commands)
            act(rover)
            busy.discard((rover["x"], rover["y"]))
            if len(commands) > before or (rover["x"], rover["y"]) in self.hold:   # mine / attack / transfer / scan / wait
                fixed.add((rover["x"], rover["y"]))

        self._resolve_moves(intents, fixed, enemy_cells, commands)
        return commands

    def _portal_try(self, commands, fixed, busy, claimed, move, attacked):
        """V3 (E2): a portal pair becomes known only by travelling through it. One empty STANDARD at a time
        walks to the nearest unknown portal end in our half (from turn PORTAL_FROM) and steps onto it.
        Returns the id of the rover handled here, if any."""
        if self.turn < PORTAL_FROM:
            return set()
        hd = self.home_dist
        unknown = [c for c, t in self.tile.items() if t == "P" and c not in self.portals
                   and c not in self.portal_tried and any((c[0] + dx, c[1] + dy) in hd for dx, dy in DIRS.values())]
        others = [v for q, v in self.vaults.items() if q != self.me]
        unknown = [c for c in unknown if distance(c, self.home) < min(distance(c, v) for v in others)]
        if not unknown:
            return set()
        cands = [r for r in self.my_rovers if r["cls"] == "STANDARD" and r["cargo"] == 0
                 and r["id"] not in attacked and not r["stuck"]]
        if not cands:
            return set()
        r = self.portal_runner if self.portal_runner in {c["id"] for c in cands} else None
        rover = next((c for c in cands if c["id"] == r), None) or min(
            cands, key=lambda c: min(distance((c["x"], c["y"]), p) for p in unknown))
        self.portal_runner = rover["id"]
        pos = (rover["x"], rover["y"])
        target = min(unknown, key=lambda p: distance(pos, p))
        if distance(pos, target) == 1:
            if target not in claimed:
                d = next(k for k, (dx, dy) in DIRS.items() if (pos[0] + dx, pos[1] + dy) == target)
                commands.append(f"M {rover['id']} {d}")
                fixed.add(pos)
                claimed.add(target)
                self.portal_tried.add(target)       # learnt if the exit was free; otherwise not retried
            return {rover["id"]}
        if move(rover, lambda c: distance(c, target) == 1):
            return {rover["id"]}
        self.portal_tried.add(target)             # unreachable for now
        return set()

    def _portal_guards(self, commands, fixed, busy, claimed, move, attacked):
        """CHANGE: a rover standing on a portal tile blocks it both ways (nobody can step onto it, and
        a rover entering the partner cannot come out). Stepping onto a portal teleports a rover unless
        the exit is occupied, so a guard walks in, comes out at the partner, steps off it and back on,
        and so lands on our tile. Returns the ids of rovers handled here."""
        if not PORTAL_GUARDS:
            return set()
        alive = {r["id"]: r for r in self.my_rovers}
        self.guards = {p: rid for p, rid in self.guards.items() if rid in alive}
        others = [v for q, v in self.vaults.items() if q != self.me]
        our_half = lambda c: distance(c, self.home) < min(distance(c, v) for v in others)
        # only pairs that lead out of our half are invasion routes; a known pair inside our half is not
        ours = sorted((c for c, t in self.tile.items() if t == "P" and our_half(c)
                       and not (c in self.portals and our_half(self.portals[c]))),
                      key=lambda c: distance(c, self.home))[:MAX_GUARDS]
        self.guards = {p: rid for p, rid in self.guards.items() if p in ours}
        if len(self.my_rovers) >= GUARD_MIN_ROVERS:
            taken = set(self.guards.values())
            for p in ours:
                if p in self.guards:
                    continue
                cands = [r for r in self.my_rovers if r["cls"] == GUARD_CLASS and r["id"] not in taken
                         and r["id"] not in attacked and r["cargo"] == 0]
                if cands:
                    g = min(cands, key=lambda r: distance((r["x"], r["y"]), p))
                    self.guards[p] = g["id"]
                    taken.add(g["id"])
        handled = set()

        def step(rover, cell):
            pos = (rover["x"], rover["y"])
            d = next(k for k, (dx, dy) in DIRS.items() if (pos[0] + dx, pos[1] + dy) == cell)
            commands.append(f"M {rover['id']} {d}")
            fixed.add(pos)
            fixed.add(cell)
            claimed.add(cell)

        for p, rid in self.guards.items():
            r = alive[rid]
            pos = (r["x"], r["y"])
            if rid in attacked:
                handled.add(rid)
                continue
            if r["stuck"] or pos == p:            # holding the portal (or stuck in oil)
                fixed.add(pos)
                busy.discard(pos)
                handled.add(rid)
                self.guard_return.discard(rid)
                continue
            partner = self.portals.get(p)
            if partner is not None and pos == partner:
                # came out at the far end: step off it, then step back on to come out on our tile
                for dx, dy in DIRS.values():
                    c = (pos[0] + dx, pos[1] + dy)
                    if passable(self, c, claimed):
                        step(r, c)
                        self.guard_return.add(rid)
                        break
                handled.add(rid)
                continue
            if rid in self.guard_return and partner is not None and distance(pos, partner) == 1:
                if partner not in claimed:
                    step(r, partner)
                handled.add(rid)
                continue
            if distance(pos, p) == 1:
                if p not in claimed:
                    step(r, p)
                handled.add(rid)
                continue
            self.guard_return.discard(rid)
            if move(r, lambda c, p=p: distance(c, p) == 1):
                handled.add(rid)
        return handled

    def _resolve_moves(self, intents, fixed, enemy_cells, commands):
        """Turn planned moves into commands without collisions, swaps or gridlock.
        Fleeing and loaded rovers go first; a friend in the way is pushed aside (recursively),
        unless it is busy (mining, fighting) or stuck in oil."""
        mine = {r["id"]: r for r in self.my_rovers}
        pos = {rid: (r["x"], r["y"]) for rid, r in mine.items()}
        occupant = {p: rid for rid, p in pos.items()}
        nxt = {}                      # rover id -> cell it will be in after this turn
        reserved = set(fixed)         # cells taken for next turn
        for rid, r in mine.items():
            if pos[rid] in fixed:
                nxt[rid] = pos[rid]
        wanted = {it[0] for it in intents.values()}
        home_dist = self.home_dist

        def metric(rid, cell):
            first, goal, kind = intents[rid]
            if kind == "home":
                return home_dist.get(cell, 999)
            return distance(cell, goal)

        def options(rid, pusher):
            here = pos[rid]
            cells = []
            for dx, dy in DIRS.values():
                c = (here[0] + dx, here[1] + dy)
                if c == pusher or c == self.avoid.get(rid):
                    continue
                if not passable(self, c, (), () if here in self.danger else self.danger):
                    # V3 (E2): a portal end only as the planned step
                    if not (USE_PORTALS and rid in intents and intents[rid][0] == c and c in self.portals):
                        continue
                cells.append(c)
            if rid in intents:
                first = intents[rid][0]
                if rid in self.flee_opts:      # V3 (C4): the flee's own ranking (every one beats staying)
                    return [c for c in self.flee_opts[rid] if c in cells]
                rest = sorted((c for c in cells if c != first), key=lambda c: (metric(rid, c), c in wanted))
                if pusher is None:     # not pushed: only moves that get closer
                    here_m = metric(rid, here)
                    rest = [c for c in rest if metric(rid, c) < here_m]
                return ([first] if first in cells else []) + rest
            # idle rover being pushed: anywhere free, preferably away from the vault and from others' paths
            if pusher is None:
                return []
            return sorted((c for c in cells if c != self.home),
                          key=lambda c: (c in wanted, -distance(c, self.home)))

        def plan(rid, pusher):
            here = pos[rid]
            for c in options(rid, pusher):
                if c in reserved or c in enemy_cells:
                    continue
                other = occupant.get(c)
                if other is not None and other != rid:
                    if nxt.get(other) == here:      # head-on swap: the engine bounces both
                        continue
                    if other not in nxt:
                        reserved.add(c)
                        nxt[rid] = c
                        if plan(other, here):
                            return True
                        # other could not make room and stays where it is (its cell is reserved now)
                        del nxt[rid]
                        continue
                reserved.add(c)
                nxt[rid] = c
                return True
            nxt[rid] = here
            reserved.add(here)
            return False

        def rank(rid):
            kind = intents[rid][2]
            r = mine[rid]
            return (0 if kind == "flee" else 1 if r["cargo"] > 0 and kind == "home" else 2,
                    -self.waits.get(rid, 0), -r["cargo"], rid)

        movers = sorted((rid for rid in intents if rid not in nxt), key=rank)
        for rid in movers:
            if rid not in nxt:
                plan(rid, None)
        # an idle rover on the vault tile blocks spawning: make it step off
        for rid, here in pos.items():
            if here == self.home and rid not in nxt and not mine[rid]["stuck"]:
                plan(rid, here)

        waits = {}
        for rid, cell in nxt.items():
            here = pos[rid]
            if cell != here:
                d = next(k for k, (dx, dy) in DIRS.items() if (here[0] + dx, here[1] + dy) == cell)
                commands.append(f"M {rid} {d}")
                self.last_move[rid] = (here, cell)
            elif rid in intents:
                waits[rid] = self.waits.get(rid, 0) + 1
        self.waits = waits


def main():
    bot = Bot()
    print("READY", flush=True)
    log(
        f"I am player {bot.me} of {bot.P}, "
        f"vault at {bot.home}, map {bot.W}x{bot.H}"
    )

    while True:
        bot.read_turn()
        try:
            commands = bot.decide()
        except Exception as error:
            # An empty turn is safer than crashing the bot process.
            log(f"[turn {bot.turn}] error: {error!r}")
            commands = []

        print(f"{bot.turn};" + ";".join(commands), flush=True)


if __name__ == "__main__":
    main()
