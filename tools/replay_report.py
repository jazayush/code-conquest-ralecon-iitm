#!/usr/bin/env python3
"""Replay report: the V3 metrics, per opponent archetype.

Usage (from the repo root):
    python3 tools/replay_report.py Ralecon                     # the real games; we are "Ralecon"
    python3 tools/replay_report.py results/v3/<run>            # a bench run (reads its games.jsonl)
    python3 tools/replay_report.py results/v3/<run> --bot v2_final --opp army
    python3 tools/replay_report.py Ralecon --selftest          # check the totals of the real-game dataset
    python3 tools/replay_report.py RUN --json out.json         # also dump the aggregates

Directories are searched recursively for *.json and *.json.gz replays. "Ralecon-5" is skipped (an exact
copy of Ralecon-1) and duplicate games are dropped by (seed, size, players, scores).
For bench runs, games.jsonl says which seat is ours; elsewhere --me NAME picks the player by name.
Only 2-player games are analysed.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import statistics
import sys
from collections import Counter, defaultdict, deque
from multiprocessing import Pool

CLS = ["STANDARD", "MINER", "CARRIER", "SCOUT"]
UPGRADES = ["CARGO", "DRILL", "ARMOR", "WEAPON", "SENSOR"]
ARCHETYPES = ["ARMY", "MINER_ECON", "CARRIER_ECON", "RUSH"]
ZONES = ["own", "mid", "theirs"]
INF = 10 ** 9


# ----------------------------------------------------------------------------- loading
def load(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt") as f:
        return json.load(f)


def find_games(paths, me_name, bot_filter=None, opp_filter=None):
    """Return a list of (path, my_seat, meta) for every 2-player game found."""
    out = []
    for root in paths:
        if os.path.isfile(root):
            out.append((root, None, {}))
            continue
        manifest = os.path.join(root, "games.jsonl")
        if os.path.exists(manifest):
            with open(manifest) as f:
                for line in f:
                    m = json.loads(line)
                    if not m.get("replay"):
                        continue
                    if bot_filter and m.get("bot") != bot_filter:
                        continue
                    if opp_filter and m.get("opp") not in opp_filter.split(","):
                        continue
                    out.append((os.path.join(root, m["replay"]), m["me"], m))
            continue
        for d, subdirs, files in os.walk(root):
            subdirs.sort()
            if os.path.basename(d) == "Ralecon-5":
                subdirs[:] = []
                continue
            for fn in sorted(files):
                if fn.endswith(".json") or fn.endswith(".json.gz"):
                    if fn in ("games.json", "summary.json"):
                        continue
                    out.append((os.path.join(d, fn), None, {}))
    return out


# ----------------------------------------------------------------------------- per game
def bfs(W, H, rock, start):
    dist = [INF] * (W * H)
    s = start[1] * W + start[0]
    dist[s] = 0
    q = deque([s])
    while q:
        c = q.popleft()
        x, y = c % W, c // W
        nd = dist[c] + 1
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < W and 0 <= ny < H:
                n = ny * W + nx
                if rock[n] == "0" and dist[n] > nd:
                    dist[n] = nd
                    q.append(n)
    return dist


def archetype(o):
    if o["kills"] >= 10 and o["score"] < 2500:
        return "RUSH"
    if o["kills"] >= 10:
        return "ARMY"
    if o["spawned_by_class"][2] >= 8:
        return "CARRIER_ECON"
    return "MINER_ECON"


_DISKS = {}


def disk(r):
    if r not in _DISKS:
        _DISKS[r] = [(dx, dy) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if dx * dx + dy * dy <= r * r + r]
    return _DISKS[r]


def analyze(args):
    path, me, me_name = args
    try:
        g = load(path)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{path}: {e}"}
    if g.get("num_players") != 2 or "result" not in g:
        return None
    players = g["players"]
    if me is None:
        if me_name not in players:
            return None
        me = players.index(me_name)
    op = 1 - me
    W, H = g["width"], g["height"]
    cfg = g["config"]
    rock = g["rock"]
    res = {p["index"]: p for p in g["result"]["players"]}
    R, O = res[me], res[op]
    costs = [cfg["spawn_cost"], cfg["miner_cost"], cfg["carrier_cost"], cfg["scout_cost"]]
    hp_pct = [100, cfg["miner_hp"], cfg["carrier_hp"], cfg["scout_hp"]]
    up_cum = [0, cfg["up_cost_1"], cfg["up_cost_1"] + cfg["up_cost_2"],
              cfg["up_cost_1"] + cfg["up_cost_2"] + cfg["up_cost_3"]]
    bpct = cfg["bounty_pct"]
    vaults = [tuple(v) for v in g["vaults"]]
    mv, tv = vaults[me], vaults[op]
    N = W * H
    d_own = bfs(W, H, rock, mv)
    d_their = bfs(W, H, rock, tv)

    def mir(c):
        return (H - 1 - c // W) * W + (W - 1 - c % W)

    third = [None] * N
    for c in range(N):
        a, b = d_own[c], d_their[c]
        if a >= INF or b >= INF:
            continue
        f = a / (a + b) if a + b else 0.5
        third[c] = 0 if f < 1 / 3 else (2 if f > 2 / 3 else 1)
    cx, cy = (W - 1) / 2, (H - 1) / 2
    centre = [((c % W) - cx) ** 2 + ((c // W) - cy) ** 2 <= 4.5 ** 2 for c in range(N)]

    def man(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def man_zone(pos):
        a, b = man(pos, mv), man(pos, tv)
        f = a / (a + b) if a + b else 0.5
        return 0 if f < 1 / 3 else (2 if f > 2 / 3 else 1)

    def kd_zone(pos):
        a = man(pos, mv)
        if a <= cfg["turret_range"]:
            return "turret"
        if a <= 6:
            return "near_home"
        return ["own", "mid", "theirs"][man_zone(pos)]

    init_ore = list(g["ore"])
    ore = list(init_ore)
    turns = g["turns"]
    snaps = {}
    for tt in turns:
        snaps[tt["t"]] = {r[0]: r for r in tt["rovers"]}
    T = turns[-1]["t"]

    S = Counter()          # additive scalars
    L = defaultdict(list)  # lists (medians etc.)
    rec = {"path": path, "me": me, "opp_name": players[op], "me_name": players[me], "W": W, "H": H,
           "size": f"{W}x{H}", "seat": me, "seed": g["seed"],
           "win": R["rank"] == 1, "arch": archetype(O), "elim": bool(R["eliminated"]),
           "opp_elim": bool(O["eliminated"]), "score": R["score"], "opp_score": O["score"],
           "turns": T, "S": S, "L": L, "deaths": [], "returns": []}

    # ---- money flows from result entries
    for tag, P, idx in (("us", R, me), ("them", O, op)):
        spawn = sum(n * c for n, c in zip(P["spawned_by_class"], costs))
        ups = sum(up_cum[min(3, lv)] for lv in P["levels"])
        S[f"{tag}_mined"] += P["mined"]
        S[f"{tag}_spawn_spend"] += spawn
        S[f"{tag}_upgrade_spend"] += ups
        S[f"{tag}_armor_spend"] += up_cum[min(3, P["levels"][2])]
        S[f"{tag}_weapon_spend"] += up_cum[min(3, P["levels"][3])]
        S[f"{tag}_bounty"] += P["score"] - cfg["start_bank"] - P["deposited"] + spawn + ups + cfg["scan_cost"] * P["scans"] + P["raided_from"]
        S[f"{tag}_final_bank"] += P["score"]
        S[f"{tag}_deposited"] += P["deposited"]
        S[f"{tag}_raided"] += P["raided"]
        S[f"{tag}_kills"] += P["kills"]
        S[f"{tag}_lost"] += P["lost"]
        S[f"{tag}_scans"] += P["scans"]
        S[f"{tag}_timeouts"] += P["timeouts"]
        for c in range(4):
            S[f"{tag}_built_{CLS[c]}"] += P["spawned_by_class"][c]
        L[f"{tag}_max_ms"].append(P.get("max_ms", 0))
    S["them_raided_from_us"] = O["raided"]

    # ---- turn loop
    cls_of = {}
    spawn_t = {}
    dep_by = Counter()
    died = {}  # id -> (t, cause)
    atk_turns = defaultdict(list)  # target id -> turns hit
    haz_turns = defaultdict(list)
    first_spawn = None
    first_scout = None
    sensor_t = None
    our_up = {}
    first_centre = [None, None]
    first_centre_mine = [None, None]
    # knowledge
    seen = bytearray(N)
    seen_m = bytearray(N)
    marked = set()
    open_total = sum(1 for c in range(N) if rock[c] == "0")
    ore_total = sum(init_ore)
    kn = {"open": 0, "ore": 0, "open_m": 0, "ore_m": 0}
    cross = {}
    third_init = [0, 0, 0]
    for c in range(N):
        if third[c] is not None:
            third_init[third[c]] += init_ore[c]
    for z in range(3):
        S[f"ore_init_{ZONES[z]}"] += third_init[z]
    S["ore_init_total"] += ore_total
    S["ore_init_centre"] += sum(init_ore[c] for c in range(N) if centre[c])
    S["ore_home7"] += sum(init_ore[c] for c in range(N) if d_own[c] <= 7)
    # ore-weighted distances
    for name, pred in (("own", lambda c: third[c] == 0), ("centre", lambda c: centre[c]),
                       ("mid_rest", lambda c: third[c] == 1 and not centre[c]), ("theirs", lambda c: third[c] == 2)):
        cells = sorted((d_own[c], init_ore[c]) for c in range(N) if pred(c) and init_ore[c] > 0 and d_own[c] < INF)
        tot = sum(o for _, o in cells)
        acc = 0
        for d, o in cells:
            acc += o
            if acc * 2 >= tot:
                L[f"orewd_{name}"].append(d)
                break
    # mines on the map
    S["mines_total"] += len(g.get("hazards", []))

    def mark_knowledge(t, rovers_now, sensor):
        rv = 4 + sensor
        items = [(mv[0], mv[1], rv)]
        for r in rovers_now:
            if r[1] == me:
                items.append((r[2], r[3], rv + (3 if r[6] == 3 else 0)))
        for x0, y0, rr in items:
            k = (x0, y0, rr)
            if k in marked:
                continue
            marked.add(k)
            for dx, dy in disk(rr):
                x, y = x0 + dx, y0 + dy
                if 0 <= x < W and 0 <= y < H:
                    c = y * W + x
                    if not seen[c]:
                        seen[c] = 1
                        if rock[c] == "0":
                            kn["open"] += 1
                            kn["ore"] += init_ore[c]
                        for cc in (c, mir(c)):
                            if not seen_m[cc]:
                                seen_m[cc] = 1
                                if rock[cc] == "0":
                                    kn["open_m"] += 1
                                    kn["ore_m"] += init_ore[cc]

    def our_level(t, u):
        tt = snaps_full.get(t)
        return tt["levels"][me][u] if tt else 0

    snaps_full = {tt["t"]: tt for tt in turns}
    for r in turns[0]["rovers"]:
        cls_of[r[0]] = r[6]
    mark_knowledge(0, turns[0]["rovers"], 0)
    for t_chk in (0,):
        S[f"kn_open_t{t_chk}"] += kn["open"] / open_total
        S[f"kn_ore_t{t_chk}"] += kn["ore"] / max(1, ore_total)
        S[f"kn_open_m_t{t_chk}"] += kn["open_m"] / open_total
        S[f"kn_ore_m_t{t_chk}"] += kn["ore_m"] / max(1, ore_total)

    prev_tt = turns[0]
    for tt in turns[1:]:
        t = tt["t"]
        prev = snaps[prev_tt["t"]]
        cur = snaps[t]
        b50 = t // 50
        b25 = t // 25
        ev = tt["events"]
        hitters = defaultdict(list)
        haz_dead = {e[1] for e in ev if e[0] == "die" and e[2] == "hazard"}
        for e in ev:
            if e[0] == "atk":
                hitters[e[2]].append(e[1])
                atk_turns[e[2]].append(t)
        for e in ev:
            k = e[0]
            if k == "spawn":
                rid, owner, cname = e[1], e[2], e[3]
                c = CLS.index(cname)
                cls_of[rid] = c
                spawn_t[rid] = t
                tag = "us" if owner == me else "them"
                if owner == me and first_spawn is None:
                    first_spawn = t
                if owner == op and c == 3 and first_scout is None:
                    first_scout = t
                if 200 < t < 300:
                    S[f"late_{tag}_spawn_spend"] += costs[c]
            elif k == "up":
                p, name, lv = e[1], e[2], e[3]
                tag = "us" if p == me else "them"
                cost = up_cum[lv] - up_cum[lv - 1]
                if 200 < t < 300:
                    S[f"late_{tag}_upgrade_spend"] += cost
                if p == op and name == "SENSOR" and sensor_t is None:
                    sensor_t = t
                if p == me:
                    our_up.setdefault((name, lv), t)
                if p == op:
                    L[f"them_up_{name}{lv}"].append(t)
            elif k == "dep":
                rid, amt = e[1], e[2]
                r = cur.get(rid) or prev.get(rid)
                if r is None:
                    continue
                owner = r[1]
                if owner == me:
                    dep_by[rid] += amt
                    S[f"dep_us_w{b25}"] += amt
                    S[f"dep_us_cls{r[6]}"] += amt
                else:
                    S[f"dep_them_cls{r[6]}"] += amt
                tag = "us" if owner == me else "them"
                if 200 < t < 300:
                    S[f"late_{tag}_deposited"] += amt
                if t <= 200:
                    S[f"cum_dep_{tag}_t200"] += amt
            elif k == "pick":
                r = cur.get(e[1]) or prev.get(e[1])
                if r is not None and t > 200:
                    S[f"late_{'us' if r[1] == me else 'them'}_picked"] += e[2]
            elif k == "xfer":
                r = prev.get(e[1]) or cur.get(e[1])
                if r is not None:
                    S[f"xfer_{'us' if r[1] == me else 'them'}"] += e[3]
            elif k == "warp":
                r = cur.get(e[1]) or prev.get(e[1])
                if r is not None:
                    S[f"warps_{'us' if r[1] == me else 'them'}"] += 1
            elif k == "haz":
                rid, x, y = e[1], e[2], e[3]
                r = prev.get(rid) or cur.get(rid)
                if r is None:
                    continue
                c = y * W + x
                haz_turns[rid].append(t)
                own_side = d_own[c] < d_their[c]
                fatal = rid in haz_dead
                if r[1] == me:
                    S["mines_us_ourside" if own_side else "mines_us_theirside"] += 1
                    if not fatal:
                        S[f"mines_us_b{b50}"] += 1
                        if third[c] is not None:
                            S[f"mines_us_third_{ZONES[third[c]]}"] += 1
                else:
                    S["mines_them_theirside" if not own_side else "mines_them_ourside"] += 1
                    if man((x, y), tv) < man((x, y), mv):
                        S["mines_them_theirside_man"] += 1
                        if not fatal:
                            S["mines_them_theirside_man_nf"] += 1
            elif k == "die":
                rid, cause = e[1], e[2]
                r = prev.get(rid)
                if r is None:
                    continue
                died[rid] = (t, cause)
                owner, x, y, hp, cargo, c = r[1], r[2], r[3], r[4], r[5], r[6]
                tag = "us" if owner == me else "them"
                S[f"{tag}_cargo_lost"] += cargo
                if 200 < t < 300:
                    S[f"late_{tag}_died"] += 1
                    S[f"late_{tag}_cargo_lost"] += cargo
                    if cause == "combat":
                        S[f"late_{tag}_died_combat"] += 1
                if cause == "combat":
                    killer_tag = "them" if owner == me else "us"
                    n_hit_players = len({(prev.get(a) or [0, owner])[1] for a in hitters.get(rid, [])}) or 1
                    bounty = costs[c] * bpct // 100 // n_hit_players
                    S[f"evbounty_{killer_tag}"] += bounty
                    if 200 < t < 300:
                        S[f"late_{killer_tag}_bounty"] += bounty
                    zone = kd_zone((x, y))
                    if owner == me:
                        S[f"kd_deaths_{zone}"] += 1
                    else:
                        S[f"kd_kills_{zone}"] += 1
                if cause == "hazard" and owner == me:
                    S["us_mine_deaths"] += 1
                if cause == "hazard" and owner == op:
                    S["them_mine_deaths"] += 1
                if owner == me:
                    if cause == "combat":
                        S[f"danger_death_{walk_zone(d_own, third, x, y, W, cfg)}_b{b50}"] += 1
                        if third[y * W + x] is not None:
                            S[f"death_third_{ZONES[third[y * W + x]]}_b{b50}"] += 1
                        S[f"rate_death_w{b25}"] += 1
                    # detailed record for death patterns
                    r2 = snaps.get(t - 2, {}).get(rid)
                    r1 = r
                    d = {"t": t, "cls": c, "cause": cause, "cargo": cargo, "zone": man_zone((x, y)),
                         "hp1": r1[4]}
                    if r2 is not None:
                        lv_armor = snaps_full[t - 2]["levels"][me][2] if (t - 2) in snaps_full else 0
                        d["hp2"] = r2[4]
                        d["maxhp2"] = max(1, (cfg["base_hp"] + cfg["up_hp"] * lv_armor) * hp_pct[c] // 100)
                        d["moved"] = (r2[2], r2[3]) != (r1[2], r1[3])
                        ens = [e2 for e2 in snaps[t - 2].values() if e2[1] == op and e2[6] == 0]
                        d["adj2"] = any(abs(e2[2] - r2[2]) + abs(e2[3] - r2[3]) <= cfg["attack_range"]
                                        for e2 in snaps[t - 2].values() if e2[1] == op)
                        d["near_std2"] = min((abs(e2[2] - r2[2]) + abs(e2[3] - r2[3]) for e2 in ens), default=99)
                    ens1 = [e2 for e2 in prev.values() if e2[1] == op]
                    d["adj1"] = any(abs(e2[2] - x) + abs(e2[3] - y) <= cfg["attack_range"] for e2 in ens1)
                    d["hit_std"] = sum(1 for a in hitters.get(rid, []) if (prev.get(a) or [0, 0, 0, 0, 0, 0, -1])[6] == 0)
                    d["hits"] = len(hitters.get(rid, []))
                    d["prior_atk"] = any(tu <= t - 2 for tu in atk_turns.get(rid, []))
                    d["prior_haz"] = any(tu <= t - 2 for tu in haz_turns.get(rid, []))
                    rec["deaths"].append(d)
            elif k == "raid":
                pass

        # ore diffs: credit decreases to the owner of the rover on that cell in this snapshot
        occ = {}
        for r in cur.values():
            occ[r[3] * W + r[2]] = r[1]
        for c, new in tt["ore"]:
            dec = ore[c] - new
            ore[c] = new
            if dec <= 0:
                continue
            who = occ.get(c)
            if who is None:
                continue
            tag = "us" if who == me else "them"
            z = third[c]
            if z is not None:
                S[f"mined_{tag}_{ZONES[z]}"] += dec
                S[f"mined_{tag}_{ZONES[z]}_b{b50}"] += dec
            S[f"mined_{tag}_b{b50}"] += dec
            if centre[c]:
                S[f"mined_{tag}_centre"] += dec
                i = 0 if who == me else 1
                if first_centre_mine[i] is None:
                    first_centre_mine[i] = t
        if t in (100, 150, 200, 250):
            left = [0, 0, 0]
            for c in range(N):
                if third[c] is not None:
                    left[third[c]] += ore[c]
            for z in range(3):
                S[f"ore_left_{ZONES[z]}_t{t}"] += left[z]
                S[f"ore_left_has_t{t}"] += 0  # placeholder for counting games
            S[f"games_reaching_t{t}"] += 1

        # rover-turns per zone and class
        for r in cur.values():
            c = r[3] * W + r[2]
            if r[1] == me:
                S[f"rt_us_w{b25}"] += 1
                S[f"rt_us_cls{r[6]}"] += 1
                S[f"danger_rt_{walk_zone(d_own, third, r[2], r[3], W, cfg)}_b{b50}"] += 1
                if centre[c] and first_centre[0] is None:
                    first_centre[0] = t
            else:
                S[f"rt_them_cls{r[6]}"] += 1
                if centre[c] and first_centre[1] is None:
                    first_centre[1] = t
        # ahead at t200
        if t == 200:
            mine_v = tt["banks"][me] + sum(r[5] for r in cur.values() if r[1] == me)
            their_v = tt["banks"][op] + sum(r[5] for r in cur.values() if r[1] == op)
            rec["t200"] = (mine_v, their_v)
            rec["own_left_t200"] = sum(ore[c] for c in range(N) if third[c] == 0) / max(1, third_init[0])
        if t <= 30:
            L["bank_t30"].append(tt["banks"][me]) if t == 30 else None
        # knowledge
        mark_knowledge(t, tt["rovers"], tt["levels"][me][4])
        share = kn["open"] / open_total
        for thr in (0.25, 0.5, 0.8):
            if share >= thr and thr not in cross:
                cross[thr] = t
        if t in (25, 50, 100):
            S[f"kn_open_t{t}"] += kn["open"] / open_total
            S[f"kn_ore_t{t}"] += kn["ore"] / max(1, ore_total)
            S[f"kn_open_m_t{t}"] += kn["open_m"] / open_total
            S[f"kn_ore_m_t{t}"] += kn["ore_m"] / max(1, ore_total)
        prev_tt = tt

    for thr in (0.25, 0.5, 0.8):
        rec[f"kn_cross_{thr}"] = cross.get(thr)
    for z in range(3):
        S[f"ore_end_{ZONES[z]}"] += sum(ore[c] for c in range(N) if third[c] == z)
    S["ore_end_total"] += sum(ore)
    rec["first_centre"] = first_centre
    rec["first_centre_mine"] = first_centre_mine
    rec["first_spawn"] = first_spawn
    rec["first_scout"] = first_scout
    rec["sensor_t"] = sensor_t
    rec["our_up"] = {f"{k[0]}{k[1]}": v for k, v in our_up.items()}

    # per-rover returns (spawned rovers only)
    for rid, st in spawn_t.items():
        r_owner = None
        for snap_t in (st, st + 1):
            r = snaps.get(snap_t, {}).get(rid)
            if r:
                r_owner = r[1]
                break
        if r_owner is None:
            # spawned and died the same turn: find owner from the spawn event (not kept); skip
            continue
        if r_owner != me:
            continue
        c = cls_of[rid]
        dt = died.get(rid)
        ret = dep_by[rid] - costs[c] - (costs[c] * bpct / 100 if dt and dt[1] == "combat" else 0)
        rec["returns"].append((st, c, ret, dep_by[rid], costs[c] + (costs[c] * bpct / 100 if dt and dt[1] == "combat" else 0)))
    return rec


def walk_zone(d_own, third, x, y, W, cfg):
    c = y * W + x
    if d_own[c] <= cfg["turret_range"]:
        return "turret"
    z = third[c]
    return ZONES[z] if z is not None else "mid"


# ----------------------------------------------------------------------------- aggregation
def dedup(recs):
    seen, out = set(), []
    for r in recs:
        key = (r["seed"], r["W"], r["H"], r["me_name"], r["opp_name"], r["seat"], r["score"], r["opp_score"])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(v, nd=0):
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:,.{nd}f}"
    return f"{v:,}"


def table(headers, rows):
    w = [max(len(str(h)), *(len(str(r[i])) for r in rows)) if rows else len(str(h)) for i, h in enumerate(headers)]
    lines = ["  " + " | ".join(str(h).ljust(w[i]) for i, h in enumerate(headers)),
             "  " + "-+-".join("-" * x for x in w)]
    for r in rows:
        lines.append("  " + " | ".join(str(c).ljust(w[i]) for i, c in enumerate(r)))
    return "\n".join(lines)


def report(recs, out=print, archs=None):
    archs = archs or ARCHETYPES
    by = defaultdict(list)
    for r in recs:
        by[r["arch"]].append(r)
    present = [a for a in archs if by.get(a)]
    agg = {}

    def avg(group, key):
        return sum(r["S"][key] for r in group) / len(group) if group else 0

    def wl(group):
        w = sum(r["win"] for r in group)
        return f"{w}–{len(group) - w}"

    # ---- overview
    out(f"\n== Games: {len(recs)}   W–L {wl(recs)}   ({100 * sum(r['win'] for r in recs) / max(1, len(recs)):.0f}% wins)")
    rows = []
    for a in present:
        gs = by[a]
        rows.append([a, len(gs), wl(gs), sum(r["elim"] for r in gs), sum(r["opp_elim"] for r in gs),
                     fmt(avg(gs, "us_lost"), 1), fmt(avg(gs, "us_kills"), 1)])
        agg.setdefault(a, {})["wl"] = wl(gs)
        agg[a]["games"] = len(gs)
        agg[a]["wins"] = sum(r["win"] for r in gs)
        agg[a]["elim"] = sum(r["elim"] for r in gs)
        agg[a]["lost"] = avg(gs, "us_lost")
    out(table(["Archetype", "Games", "W–L", "Us elim.", "Opp elim.", "Lost/game", "Kills/game"], rows))

    # by opponent
    byopp = defaultdict(list)
    for r in recs:
        byopp[r["opp_name"]].append(r)
    rows = [[o, len(g), wl(g), sum(r["elim"] for r in g), fmt(sum(r["S"]["us_lost"] for r in g) / len(g), 1),
             fmt(sum(r["score"] - r["opp_score"] for r in g) / len(g), 0)]
            for o, g in sorted(byopp.items(), key=lambda kv: -len(kv[1]))]
    out("\n-- By opponent")
    out(table(["Opponent", "Games", "W–L", "Us elim.", "Lost/game", "Avg margin"], rows))
    bysize = defaultdict(list)
    for r in recs:
        bysize[r["size"]].append(r)
    rows = [[s, len(g), wl(g)] for s, g in sorted(bysize.items(), key=lambda kv: -len(kv[1]))]
    rows += [[f"seat {s}", len(g), wl(g)] for s, g in sorted(((s, [r for r in recs if r["seat"] == s]) for s in (0, 1)))]
    out("\n-- By size and seat")
    out(table(["Group", "Games", "W–L"], rows))

    # ---- money flows
    out("\n== Money flows per game (us / them)")
    keys = [("Mined", "mined"), ("Cargo lost", "cargo_lost"), ("Spawn spend", "spawn_spend"),
            ("Upgrade spend", "upgrade_spend"), ("  ARMOR spend", "armor_spend"), ("  WEAPON spend", "weapon_spend"),
            ("Bounty", "bounty"), ("Final bank", "final_bank"), ("Deposited", "deposited")]
    rows = []
    for label, k in keys:
        row = [label]
        for a in present:
            gs = by[a]
            u, t = avg(gs, f"us_{k}"), avg(gs, f"them_{k}")
            row.append(f"{u:,.0f} / {t:,.0f}")
            agg[a][f"money_{k}"] = (u, t)
        rows.append(row)
    rows.append(["Raided by them"] + [f"{avg(by[a], 'them_raided_from_us'):,.0f}" for a in present])
    rows.append(["Bounty (events)"] + [f"{avg(by[a], 'evbounty_us'):,.0f} / {avg(by[a], 'evbounty_them'):,.0f}" for a in present])
    out(table(["Per game"] + present, rows))
    rows = []
    for a in present:
        gs = by[a]
        rows.append([a] + [f"{avg(gs, f'us_built_{c}'):.1f} / {avg(gs, f'them_built_{c}'):.1f}" for c in CLS])
    out("\n-- Rovers built per game (us / them)")
    out(table(["Archetype"] + CLS, rows))

    # ---- per-rover returns
    out("\n== Per-rover return (MINER / STANDARD) by spawn turn")
    rows = []
    for b in range(5):
        lo, hi = 50 * b, 50 * b + 49
        row = [f"{lo}–{hi}"]
        for a in present:
            vals = {0: [], 1: []}
            for r in by[a]:
                for st, c, ret, _, _ in r["returns"]:
                    if st // 50 == b and c in (0, 1):
                        vals[c].append(ret)
            m = sum(vals[1]) / len(vals[1]) if vals[1] else None
            s = sum(vals[0]) / len(vals[0]) if vals[0] else None
            row.append(f"{fmt(m, 0)} / {fmt(s, 0)}  (n {len(vals[1])}/{len(vals[0])})")
            agg[a][f"ret_b{b}"] = (m, s)
        rows.append(row)
    out(table(["Spawn turn"] + present, rows))
    for a in present:
        gs = by[a]
        late_std = [ret for r in gs for st, c, ret, _, _ in r["returns"] if c == 0 and st >= 150]
        flips200 = flipsstd = 0
        for r in gs:
            if r["win"]:
                continue
            margin = r["opp_score"] - r["score"]
            save200 = sum(cost - dep for st, c, ret, dep, cost in r["returns"] if st >= 200)
            savestd = sum(cost - dep for st, c, ret, dep, cost in r["returns"] if st >= 150 and c == 0)
            flips200 += save200 > margin
            flipsstd += savestd > margin
        out(f"  {a}: STANDARDs built from t150: {len(late_std)} ({sum(late_std) / len(gs):+,.0f} per game). "
            f"Counterfactual flips: no spawns from t200 {flips200}, no STANDARDs from t150 {flipsstd}")
        agg[a]["cf_flips200"] = flips200
        agg[a]["cf_flipsstd"] = flipsstd

    # ---- rates per 25-turn window
    out("\n== Rates per 25-turn window (deposits per rover-turn / combat deaths per 100 rover-turns)")
    rows = []
    for w in range(4, 12):
        row = [f"t{25 * w}"]
        for a in present:
            gs = by[a]
            rt = sum(r["S"][f"rt_us_w{w}"] for r in gs)
            dp = sum(r["S"][f"dep_us_w{w}"] for r in gs)
            dd = sum(r["S"][f"rate_death_w{w}"] for r in gs)
            row.append(f"{dp / rt:.2f} / {100 * dd / rt:.2f}" if rt else "–")
        rows.append(row)
    out(table(["Window"] + present, rows))

    # ---- late collapse
    out("\n== Late collapse (losses where we were ahead at t200)")
    for a in present:
        gs = [r for r in by[a] if not r["win"] and r.get("t200")]
        ahead = [r for r in gs if r["t200"][0] > r["t200"][1]]
        if not ahead:
            out(f"  {a}: 0 of {len(gs)} losses that reached t200")
            agg[a]["ahead_losses"] = (0, len(gs))
            continue
        lead = sum(r["t200"][0] - r["t200"][1] for r in ahead) / len(ahead)
        margin = sum(r["score"] - r["opp_score"] for r in ahead) / len(ahead)
        agg[a]["ahead_losses"] = (len(ahead), len(gs))
        out(f"  {a}: {len(ahead)} of {len(gs)} losses that reached t200; lead {lead:,.0f}, final margin {margin:,.0f}")
        rows = []
        for label, k in (("Rovers died", "died"), ("  in combat", "died_combat"), ("Bounty", "bounty"),
                         ("Cargo lost", "cargo_lost"), ("Picked", "picked"), ("Spawn spend", "spawn_spend"),
                         ("Deposited", "deposited"), ("Upgrade spend", "upgrade_spend")):
            rows.append([label, fmt(avg(ahead, f"late_us_{k}"), 0), fmt(avg(ahead, f"late_them_{k}"), 0)])
        out(table(["Turns 201–299", "Us", "Them"], rows))

    # ---- deaths
    out("\n== Deaths")
    for a in present:
        ds = [d for r in by[a] for d in r["deaths"] if d["cause"] == "combat"]
        if not ds:
            continue
        z = Counter(d["zone"] for d in ds)
        carrying = [d["cargo"] for d in ds if d["cargo"] > 0]
        hits = sum(d["hits"] for d in ds)
        hs = sum(d["hit_std"] for d in ds)
        out(f"  {a}: {len(ds)} combat deaths ({sum(d['cls'] == 0 for d in ds)} STD, {sum(d['cls'] == 1 for d in ds)} MINER); "
            f"zone own/mid/theirs {z[0]}/{z[1]}/{z[2]}; carrying {100 * len(carrying) / len(ds):.0f}% "
            f"(avg {sum(carrying) / len(ds):.0f} over all); hits by STANDARDs {100 * hs / max(1, hits):.0f}%; "
            f"mine deaths/game {avg(by[a], 'us_mine_deaths'):.2f}")
    fight = [r for r in recs if r["arch"] in ("ARMY", "RUSH")]
    if fight:
        zs = ["mid", "own", "near_home", "turret", "theirs"]
        out("  Kills : deaths by zone (ARMY + RUSH): " + ", ".join(
            f"{z} {sum(r['S'][f'kd_kills_{z}'] for r in fight)}:{sum(r['S'][f'kd_deaths_{z}'] for r in fight)}" for z in zs))
        md = [d for r in fight for d in r["deaths"] if d["cause"] == "combat" and d["cls"] == 1 and "hp2" in d]
        nodmg = sum(1 for d in md if d["hp2"] == d["hp1"])
        pat = Counter()
        for d in md:
            n = d["near_std2"]
            nb = "<=1" if n <= 1 else ("2" if n == 2 else ("3" if n == 3 else ">3"))
            pat[("moved" if d["moved"] else "still", nb)] += 1
        out(f"  MINER combat deaths (ARMY + RUSH): {len(md)}; no damage the turn before: {nodmg}")
        rows = [[k[0], k[1], v] for k, v in pat.most_common()]
        out(table(["Last move", "Nearest enemy STD at t-2", "Deaths"], rows))
        still2 = pat[("still", "2")] + pat[("still", "<=1")]
        out(f"  Still with an enemy STANDARD within 2: {still2}; moved at distance 3: {pat[('moved', '3')]}")
        sd = [d for r in fight for d in r["deaths"] if d["cause"] == "combat" and d["cls"] == 0 and "hp2" in d]
        duel = sum(1 for d in sd if not d["moved"] and d["adj1"] and d.get("adj2"))
        out(f"  STANDARD combat deaths (ARMY + RUSH): {len(sd)}; stood still next to an enemy: {duel} "
            f"({100 * duel / max(1, len(sd)):.0f}%)")
        agg["fight"] = {"miner_deaths": len(md), "still2": still2, "moved3": pat[("moved", "3")],
                        "std_deaths": len(sd), "std_duel": duel}
    md = [d for r in recs for d in r["deaths"] if d["cause"] == "combat" and d["cls"] == 1 and "hp2" in d]
    if md:
        hb = Counter()
        hist = Counter()
        for d in md:
            f = d["hp2"] / d["maxhp2"]
            hb["<=25%" if f <= .25 else ("26-50%" if f <= .5 else ("51-99%" if f < 1 else "full"))] += 1
            hist[("mine and combat" if d["prior_atk"] and d["prior_haz"] else "combat only" if d["prior_atk"]
                  else "mine only" if d["prior_haz"] else "neither")] += 1
        out(f"  Wounded MINERs (all games, {len(md)} combat deaths): HP at t-2 " +
            ", ".join(f"{k} {hb[k]}" for k in ("<=25%", "26-50%", "51-99%", "full")) +
            "; earlier damage " + ", ".join(f"{k} {v}" for k, v in hist.most_common()))

    # ---- eliminations
    el = [r for r in recs if r["elim"]]
    out(f"\n== We were eliminated: {len(el)}  " + ", ".join(f"{a} {sum(r['arch'] == a for r in el)}" for a in present) +
        "   opponent final banks: " + ", ".join(str(r["opp_score"]) for r in sorted(el, key=lambda r: r["opp_score"])))

    # ---- map, ore, mines
    out("\n== Map, ore and mines")
    rows = []
    tot = lambda k: sum(r["S"][k] for r in recs)  # noqa: E731
    init = [tot(f"ore_init_{z}") for z in ZONES]
    allinit = sum(init) or 1
    rows.append(["Initial ore / game"] + [f"{i / len(recs):,.0f} ({100 * i / allinit:.0f}%)" for i in init])
    rows.append(["Mined by us"] + [f"{100 * tot(f'mined_us_{z}') / max(1, i):.0f}%" for z, i in zip(ZONES, init)])
    rows.append(["Mined by them"] + [f"{100 * tot(f'mined_them_{z}') / max(1, i):.0f}%" for z, i in zip(ZONES, init)])
    rows.append(["Left at the end"] + [f"{100 * tot(f'ore_end_{z}') / max(1, i):.0f}%" for z, i in zip(ZONES, init)])
    for t in (100, 150, 200, 250):
        gs = [r for r in recs if r["S"][f"games_reaching_t{t}"]]
        ini = [sum(r["S"][f"ore_init_{z}"] for r in gs) for z in ZONES]
        rows.append([f"Left at t{t}"] + [f"{100 * sum(r['S'][f'ore_left_{z}_t{t}'] for r in gs) / max(1, i):.0f}%"
                                         for z, i in zip(ZONES, ini)])
    out(table(["", "Our third", "Middle", "Their third"], rows))
    out(f"  Left at the end overall: {100 * tot('ore_end_total') / max(1, tot('ore_init_total')):.0f}%  (" +
        ", ".join(f"{a} {100 * sum(r['S']['ore_end_total'] for r in by[a]) / max(1, sum(r['S']['ore_init_total'] for r in by[a])):.0f}%" for a in present) + ")")
    rows = []
    for b in range(6):
        row = [f"t{50 * b}–{50 * b + 49}"]
        for a in present:
            m = sum(r["S"][f"mined_us_mid_b{b}"] for r in by[a])
            t_ = sum(r["S"][f"mined_us_b{b}"] for r in by[a])
            row.append(f"{100 * m / t_:.0f}%" if t_ else "–")
        rows.append(row)
    out("  Share of our mining done in the middle:")
    out(table(["Window"] + present, rows))
    out(f"  Middle ore mined per game before t100: us {sum(r['S']['mined_us_mid_b0'] + r['S']['mined_us_mid_b1'] for r in recs) / len(recs):,.0f}, "
        f"them {sum(r['S']['mined_them_mid_b0'] + r['S']['mined_them_mid_b1'] for r in recs) / len(recs):,.0f}; "
        f"t100–149: us {sum(r['S']['mined_us_mid_b2'] for r in recs) / len(recs):,.0f}, them {sum(r['S']['mined_them_mid_b2'] for r in recs) / len(recs):,.0f}")
    al = [r["own_left_t200"] for r in by.get("ARMY", []) if not r["win"] and "own_left_t200" in r]
    out(f"  Own third left at t200: median {100 * (med([r.get('own_left_t200') for r in recs]) or 0):.0f}% (all), "
        f"{100 * (med(al) or 0):.0f}% (ARMY losses)")
    cen = tot("ore_init_centre")
    cu, ct = tot("mined_us_centre"), tot("mined_them_centre")
    out(f"  Centre: {cen / len(recs):,.0f} ore/game ({100 * cen / max(1, tot('ore_init_total')):.0f}%); our share of what was mined "
        f"{100 * cu / max(1, cu + ct):.0f}% (" + ", ".join(
            f"{a} {100 * sum(r['S']['mined_us_centre'] for r in by[a]) / max(1, sum(r['S']['mined_us_centre'] + r['S']['mined_them_centre'] for r in by[a])):.0f}%" for a in present) + ")")
    fu = med([r["first_centre"][0] for r in recs])
    ft = med([r["first_centre"][1] for r in recs])
    out(f"  First arrival in the centre (median): us t{fmt(fu)}, them t{fmt(ft)} (" +
        ", ".join(f"{a} us {fmt(med([r['first_centre'][0] for r in by[a]]))} / them {fmt(med([r['first_centre'][1] for r in by[a]]))}" for a in present) + ")")
    fmu = med([r["first_centre_mine"][0] for r in recs])
    fmt_ = med([r["first_centre_mine"][1] for r in recs])
    out(f"  First mining in the centre (median): us t{fmt(fmu)}, them t{fmt(fmt_)}")
    first = Counter()
    for r in recs:
        a_, b_ = r["first_centre"]
        a_ = a_ if a_ is not None else INF
        b_ = b_ if b_ is not None else INF
        k = "us" if a_ < b_ else ("them" if b_ < a_ else "tie")
        first[(k, r["win"])] += 1
    out("  W–L when we arrived first: {}–{}; when they did: {}–{}; ties {}–{}".format(
        first[("us", True)], first[("us", False)], first[("them", True)], first[("them", False)],
        first[("tie", True)], first[("tie", False)]))
    out(f"  Home area (walking <= 7) ore/game: {tot('ore_home7') / len(recs):,.0f}")
    out("  Ore-weighted median walking distance from our vault: " + ", ".join(
        f"{k} {fmt(med([x for r in recs for x in r['L'][f'orewd_{k}']]))}" for k in ("own", "centre", "mid_rest", "theirs")))
    rows = []
    for t in (0, 25, 50, 100):
        rows.append([f"t{t}", f"{100 * tot(f'kn_open_t{t}') / len(recs):.0f}% ({100 * tot(f'kn_open_m_t{t}') / len(recs):.0f}%)",
                     f"{100 * tot(f'kn_ore_t{t}') / len(recs):.0f}% ({100 * tot(f'kn_ore_m_t{t}') / len(recs):.0f}%)"])
    out("  Map knowledge (with mirror):")
    out(table(["Turn", "Open cells", "Ore"], rows))
    out("  Median turn by which we saw 25% / 50% / 80% of open cells: " +
        " / ".join(f"t{fmt(med([r['kn_cross_' + str(th)] for r in recs]))}" for th in (0.25, 0.5, 0.8)) +
        f"; never 80% in {sum(1 for r in recs if r['kn_cross_0.8'] is None)} games")

    out("\n-- Danger (our combat deaths per 100 rover-turns), by zone (walking thirds; turret = walking <= 2)")
    for a in present:
        rows = []
        for b in range(6):
            row = [f"{50 * b}–{50 * b + 49}"]
            for z in ("turret", "own", "mid", "theirs"):
                rt = sum(r["S"][f"danger_rt_{z}_b{b}"] for r in by[a])
                dd = sum(r["S"][f"danger_death_{z}_b{b}"] for r in by[a])
                row.append(f"{100 * dd / rt:.2f} ({rt})" if rt else "–")
            rows.append(row)
        out(f"  {a}:")
        out(table(["Turns", "Turret", "Own", "Middle", "Theirs"], rows))
        agg[a]["danger"] = {b: {z: (sum(r["S"][f"danger_death_{z}_b{b}"] for r in by[a]),
                                    sum(r["S"][f"danger_rt_{z}_b{b}"] for r in by[a])) for z in ("turret", "own", "mid", "theirs")}
                            for b in range(6)}
        late_mid_rt = sum(r["S"][f"danger_rt_mid_b{b}"] for r in by[a] for b in (4, 5)) / len(by[a])
        out(f"    late (t200–299) middle rover-turns per game: {late_mid_rt:,.0f}")

    out("\n-- Mines")
    out(f"  Mines on the map per game: {tot('mines_total') / len(recs):.1f}")
    out(f"  Set off per game: us {(tot('mines_us_ourside') + tot('mines_us_theirside')) / len(recs):.2f} "
        f"({tot('mines_us_ourside') / len(recs):.2f} on our side, {tot('mines_us_theirside') / len(recs):.2f} on theirs); "
        f"them {(tot('mines_them_theirside') + tot('mines_them_ourside')) / len(recs):.2f} "
        f"({tot('mines_them_theirside') / len(recs):.2f} on their side)")
    out(f"  Deaths on mines per game: us {tot('us_mine_deaths') / len(recs):.2f}, them {tot('them_mine_deaths') / len(recs):.2f}")
    out("  Our non-fatal hits by 50-turn bucket: " + ", ".join(str(tot(f"mines_us_b{b}")) for b in range(6)) +
        "; by third own/mid/theirs: " + "/".join(str(tot(f"mines_us_third_{z}")) for z in ZONES))
    appr = defaultdict(list)
    for r in recs:
        if r["sensor_t"] is not None and r["sensor_t"] <= 150:
            k = "SENSOR by t150"
        elif r["first_scout"] is not None and r["first_scout"] <= 30:
            k = "scout by t30"
        elif r["first_scout"] is not None:
            k = "scout after t30"
        else:
            k = "no scout, no SENSOR"
        appr[k].append(r)
    rows = [[k, len(v), f"{sum(r['S']['mines_them_theirside_man'] for r in v) / len(v):.1f} "
             f"({sum(r['S']['mines_them_theirside_man_nf'] for r in v) / len(v):.1f})",
             f"{sum(r['S']['them_scans'] for r in v) / len(v):.1f}", f"{sum(r['S']['them_built_SCOUT'] for r in v) / len(v):.1f}",
             f"{sum(r['win'] for r in v)}–{len(v) - sum(r['win'] for r in v)}"]
            for k, v in sorted(appr.items())]
    out(table(["Opponent approach", "Games", "Their hits on their side (non-fatal)", "Their scans", "Their scouts", "Our W–L"], rows))
    out(f"  Our first spawn: median t{fmt(med([r['first_spawn'] for r in recs]))}; our bank at t30: median "
        f"{fmt(med([x for r in recs for x in r['L']['bank_t30']]))}; first enemy SCOUT median t{fmt(med([r['first_scout'] for r in recs]))}")
    out(f"  Warps per game: us {tot('warps_us') / len(recs):.1f}, them {tot('warps_them') / len(recs):.1f}")
    out("  Our upgrade timing (median turn): " + ", ".join(
        f"{k} t{fmt(med([r['our_up'].get(k) for r in recs]))}" for k in ("CARGO1", "CARGO2", "CARGO3", "DRILL1", "ARMOR1", "WEAPON1")))
    out("  Their upgrade timing (median turn): " + ", ".join(
        f"{k} t{fmt(med([x for r in recs for x in r['L'].get('them_up_' + k, [])]))}" for k in ("CARGO1", "DRILL1", "ARMOR1", "WEAPON1", "ARMOR2", "WEAPON2")))
    rows = []
    for a in present:
        gs = by[a]
        def per(tag, c):
            rt = sum(r["S"][f"rt_{tag}_cls{c}"] for r in gs)
            dp = sum(r["S"][f"dep_{tag}_cls{c}"] for r in gs)
            return f"{dp / rt:.2f}" if rt else "–"
        rows.append([a, per("us", 1), per("us", 0), per("them", 1), per("them", 2),
                     f"{sum(r['S']['xfer_them'] for r in gs) / len(gs):,.0f}"])
    out("\n-- Deposits per rover-turn by class")
    out(table(["Archetype", "Our MINER", "Our STD", "Their MINER", "Their CARRIER", "Their transfers/game"], rows))
    ms = [x for r in recs for x in r["L"]["us_max_ms"]]
    out(f"\n-- Timing: our slowest turn {max(ms) if ms else 0} ms; timeouts us {tot('us_timeouts')}, them {tot('them_timeouts')}")

    # summary for json
    agg["_all"] = {
        "games": len(recs), "wins": sum(r["win"] for r in recs), "elim": len(el),
        "mines_ourside": tot("mines_us_ourside") / len(recs),
        "mine_deaths": tot("us_mine_deaths") / len(recs),
        "centre_first_us": fu, "centre_first_them": ft,
        "own_left_t200_median": med([r.get("own_left_t200") for r in recs]),
        "kn_ore_t50": tot("kn_ore_t50") / len(recs),
        "max_ms": max(ms) if ms else 0, "timeouts": tot("us_timeouts"),
    }
    return agg


# ----------------------------------------------------------------------------- self-test
SELFTEST = {
    "games": 214, "wins": 70, "ARMY": "32–73", "MINER_ECON": "22–31", "CARRIER_ECON": "11–29", "RUSH": "5–11",
    "elim": 15,
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--me", default="Ralecon", help="our player name when there is no games.jsonl (default Ralecon)")
    ap.add_argument("--bot", help="bench runs: only games of this bot")
    ap.add_argument("--opp", help="bench runs: only games against these opponents (comma-separated)")
    ap.add_argument("--arch", help="only games of this archetype")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--json", help="write the aggregates here")
    ap.add_argument("--selftest", action="store_true", help="check the Ralecon dataset numbers")
    a = ap.parse_args()

    games = find_games(a.paths, a.me, a.bot, a.opp)
    if not games:
        sys.exit("no games found")
    with Pool(a.jobs) as pool:
        recs = [r for r in pool.map(analyze, [(p, me, a.me) for p, me, _ in games], chunksize=2) if r]
    errs = [r for r in recs if "error" in r]
    for e in errs:
        print("error:", e["error"], file=sys.stderr)
    recs = dedup([r for r in recs if "error" not in r])
    if a.arch:
        recs = [r for r in recs if r["arch"] == a.arch]
    if not recs:
        sys.exit("no 2-player games for that player")
    agg = report(recs)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(agg, f, indent=1, default=str)
    if a.selftest:
        bad = []
        if agg["_all"]["games"] != SELFTEST["games"]:
            bad.append(f"games {agg['_all']['games']} != {SELFTEST['games']}")
        if agg["_all"]["wins"] != SELFTEST["wins"]:
            bad.append(f"wins {agg['_all']['wins']} != {SELFTEST['wins']}")
        for k in ARCHETYPES:
            if agg.get(k, {}).get("wl") != SELFTEST[k]:
                bad.append(f"{k} {agg.get(k, {}).get('wl')} != {SELFTEST[k]}")
        if agg["_all"]["elim"] != SELFTEST["elim"]:
            bad.append(f"eliminations {agg['_all']['elim']} != {SELFTEST['elim']}")
        print("\nSELFTEST", "PASS" if not bad else "FAIL: " + "; ".join(bad))
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
