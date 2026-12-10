#!/usr/bin/env python3
"""V3 benchmark: play a bot against a set of opponents on random maps of every tournament size, both seats.

Run from the repo root.

    python3 tools/bench.py run NAME --bot v1_final [--opps army,rush,...] [--set dev|hold] [--n 40] [--jobs 7]
    python3 tools/bench.py show NAME                 # summary of a finished run
    python3 tools/bench.py cmp NAME_A NAME_B         # per opponent, then game by game
    python3 tools/bench.py maps --set dev            # list the maps of a seed set

Bots and opponents are aliases or paths:
    army, rush, pipeline, miner      -> Engine/sparring/<name>
    v1_final, v2_final, v3_dev, cpp, python, ...  -> Engine/starter_bots/<name>
    anything else                    -> a bot directory (with bot.cmd)

Seed sets: a fixed RNG draws one seed per map; "dev" uses base 1001 and "hold"
(the hold-out set) base 2002. Map sizes cycle through SIZES below (the tournament mix plus 20x20 and 64x40),
so every bot sees exactly the same maps. Each map is played from both seats.

Output: results/v3/NAME/ with games.jsonl (one line per game), summary.txt, gzipped replays (unless
--no-replays) and the bots' stderr logs of games with errors. Pass --set-cfg key=value to override engine
config. replay_report.py reads the run directory directly.

Crash check: a game counts as a crash when our bot's stderr has a Python traceback or an "error" line.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "Engine", "conquest")
RESULTS = os.path.join(ROOT, "results", "v3")
SPARRING = ["army", "rush", "pipeline", "miner"]
DEFAULT_OPPS = SPARRING + ["v1_final", "v2_final", "cpp", "python"]
SEED_BASE = {"dev": 1001, "hold": 2002}
# 40 maps: the tournament sizes (32x32 most often, as in Ralecon), plus 20x20 and 64x40 as edge cases.
SIZES = ([(32, 32)] * 12 + [(24, 40)] * 4 + [(40, 24)] * 4 + [(36, 24)] * 4 + [(28, 40)] * 4 +
         [(44, 28)] * 4 + [(48, 32)] * 4 + [(20, 20)] * 2 + [(64, 40)] * 2)


def shape(w, h):
    if (w, h) == (20, 20):
        return "small"
    if w * h >= 2500:
        return "large"
    if w == h:
        return "square"
    return "wide" if w > h else "tall"


def resolve(name):
    if os.path.isdir(name) and os.path.exists(os.path.join(name, "bot.cmd")):
        return os.path.abspath(name)
    for base in (os.path.join(ROOT, "Engine", "sparring"), os.path.join(ROOT, "Engine", "starter_bots")):
        p = os.path.join(base, name)
        if os.path.exists(os.path.join(p, "bot.cmd")):
            return p
    sys.exit(f"bot not found: {name}")


def maps_for(seed_set, n):
    rng = random.Random(SEED_BASE[seed_set])
    order = list(SIZES)
    random.Random(SEED_BASE[seed_set] + 7).shuffle(order)
    out = []
    for i in range(n):
        w, h = order[i % len(order)]
        while True:  # redraw seeds whose map cannot be generated (deterministic)
            seed = rng.randrange(1, 2 ** 31 - 1)
            ok = subprocess.run([ENGINE, "-s", str(seed), "--width", str(w), "--height", str(h), "--map-only"],
                                capture_output=True).returncode == 0
            if ok:
                break
        out.append((seed, w, h))
    return out


def play(job):
    run_dir, gid, bot, opp, seed, w, h, me, replays, extra = job
    gdir = os.path.join(run_dir, "tmp", gid)
    os.makedirs(gdir, exist_ok=True)
    res_f = os.path.join(gdir, "res.json")
    rep_f = os.path.join(gdir, "replay.json") if replays else ""
    bots = [bot, opp] if me == 0 else [opp, bot]
    cmd = [ENGINE, "-s", str(seed), "--width", str(w), "--height", str(h), "--results", res_f,
           "--replay", rep_f, "--logs", os.path.join(gdir, "logs"), "-q"] + extra + bots
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    rec = {"id": gid, "bot": os.path.basename(bot), "opp": os.path.basename(opp), "seed": seed, "W": w, "H": h,
           "me": me, "secs": round(time.time() - t0, 1)}
    try:
        res = json.load(open(res_f))
    except Exception:  # noqa: BLE001
        rec["error"] = f"no result (engine rc {p.returncode}): {p.stderr[-300:]}"
        return rec
    P = {q["index"]: q for q in res["players"]}
    R, O = P[me], P[1 - me]
    rec.update(win=R["rank"] == 1, score=R["score"], opp_score=O["score"], elim=R["eliminated"],
               opp_elim=O["eliminated"], reason=R["reason"], lost=R["lost"], kills=R["kills"],
               opp_lost=O["lost"], timeouts=R["timeouts"], max_ms=R["max_ms"], opp_timeouts=O["timeouts"],
               turns=res["turns_played"], deposited=R["deposited"], opp_deposited=O["deposited"])
    # crash check on our bot's stderr
    errs = 0
    logdir = os.path.join(gdir, "logs")
    mylog = os.path.join(logdir, f"p{me}_{os.path.basename(bot)}.stderr.log")
    marks = {}   # first turn of each marker line our bot logs ("[turn N] profile: ARMY ...", etc.)
    if os.path.exists(mylog):
        with open(mylog, errors="replace") as f:
            for line in f:
                ll = line.lower()
                if "traceback" in ll or "error" in ll:
                    errs += 1
                if line.startswith("[turn "):
                    head, _, text = line.partition("] ")
                    for key, tag in (("profile: ARMY", "label_army"), ("profile: ECONOMY", "label_econ"),
                                     ("first combat loss", "first_loss"), ("survey done", "survey_done"),
                                     ("payback gate closed", "gate_closed")):
                        if text.startswith(key) and tag not in marks:
                            try:
                                marks[tag] = int(head[6:])
                            except ValueError:
                                pass
    rec.update(marks)
    rec["err_lines"] = errs
    if errs or rec.get("timeouts"):
        keep = os.path.join(run_dir, "logs", gid)
        os.makedirs(keep, exist_ok=True)
        for fn in os.listdir(logdir):
            shutil.copy(os.path.join(logdir, fn), keep)
    if replays and os.path.exists(rep_f):
        dst = os.path.join(run_dir, "replays", gid + ".json.gz")
        with open(rep_f, "rb") as fi, gzip.open(dst, "wb", compresslevel=5) as fo:
            shutil.copyfileobj(fi, fo)
        rec["replay"] = os.path.relpath(dst, run_dir)
    shutil.rmtree(gdir, ignore_errors=True)
    return rec


def load_run(name):
    d = name if os.path.isdir(name) else os.path.join(RESULTS, name)
    with open(os.path.join(d, "games.jsonl")) as f:
        return d, [json.loads(l) for l in f]


def summarize(games, out=print):
    bots = sorted({g["bot"] for g in games})
    for b in bots:
        gs = [g for g in games if g["bot"] == b and "error" not in g]
        out(f"\n== {b}: {sum(g['win'] for g in gs)}/{len(gs)} wins")
        by = defaultdict(list)
        for g in gs:
            by[g["opp"]].append(g)
        rows = []
        for o in sorted(by, key=lambda o: (o not in SPARRING, SPARRING.index(o) if o in SPARRING else 0, o)):
            x = by[o]
            n = len(x)
            rows.append([o, f"{sum(g['win'] for g in x)}/{n}", sum(g["elim"] for g in x), sum(g["opp_elim"] for g in x),
                         f"{sum(g['score'] for g in x) / n:,.0f}", f"{sum(g['opp_score'] for g in x) / n:,.0f}",
                         f"{sum(g['lost'] for g in x) / n:.1f}", f"{sum(g['kills'] for g in x) / n:.1f}",
                         sum(g["timeouts"] for g in x), sum(1 for g in x if g["err_lines"]), max(g["max_ms"] for g in x)])
        real = [g for g in gs if g["opp"] in SPARRING]
        if real:
            rows.append(["SPARRING (4)", f"{sum(g['win'] for g in real)}/{len(real)}", "", "", "", "", "", "", "", "", ""])
        out(table(["Opponent", "Wins", "Us elim.", "Opp elim.", "Our score", "Their score", "Lost", "Kills",
                   "Timeouts", "Crash games", "Max ms"], rows))
        sh = defaultdict(lambda: defaultdict(list))
        for g in gs:
            sh[g["opp"]][shape(g["W"], g["H"])].append(g["win"])
        shapes = ["small", "square", "wide", "tall", "large"]
        rows = [[o] + [f"{sum(sh[o][s])}/{len(sh[o][s])}" if sh[o][s] else "–" for s in shapes] for o in by]
        out("  by map shape:")
        out(table(["Opponent"] + shapes, rows))
    errs = [g for g in games if "error" in g]
    if errs:
        out(f"\n!! {len(errs)} games without a result, e.g. {errs[0]['id']}: {errs[0]['error']}")


def table(headers, rows):
    w = [max(len(str(h)), *(len(str(r[i])) for r in rows)) if rows else len(str(h)) for i, h in enumerate(headers)]
    lines = ["  " + " | ".join(str(h).ljust(w[i]) for i, h in enumerate(headers)),
             "  " + "-+-".join("-" * x for x in w)]
    lines += ["  " + " | ".join(str(c).ljust(w[i]) for i, c in enumerate(r)) for r in rows]
    return "\n".join(lines)


def cmd_run(a):
    run_dir = os.path.join(RESULTS, a.name)
    if os.path.exists(os.path.join(run_dir, "games.jsonl")) and not a.force:
        sys.exit(f"{run_dir} exists (use --force to overwrite)")
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(os.path.join(run_dir, "replays"), exist_ok=True)
    if not os.path.exists(ENGINE):
        sys.exit("build the engine first: make -C Engine")
    bots = [resolve(b) for b in a.bot]
    opps = [resolve(o) for o in a.opps.split(",")]
    maps = maps_for(a.set, a.n)
    if a.sizes:
        want = {tuple(int(v) for v in s.split("x")) for s in a.sizes.split(",")}
        maps = [m for m in maps if (m[1], m[2]) in want]
    extra = []
    for kv in a.set_cfg or []:
        extra += ["--set", kv]
    jobs = []
    for bot in bots:
        for opp in opps:
            for i, (seed, w, h) in enumerate(maps):
                for me in (0, 1):
                    gid = f"{os.path.basename(bot)}__{os.path.basename(opp)}__{a.set}{i:02d}_{w}x{h}_s{me}"
                    jobs.append((run_dir, gid, bot, opp, seed, w, h, me, not a.no_replays, extra))
    meta = {"name": a.name, "bots": bots, "opps": opps, "set": a.set, "n": a.n, "maps": maps, "extra": extra,
            "started": time.strftime("%Y-%m-%d %H:%M:%S"), "jobs": a.jobs}
    json.dump(meta, open(os.path.join(run_dir, "meta.json"), "w"), indent=1)
    t0 = time.time()
    done = 0
    with open(os.path.join(run_dir, "games.jsonl"), "w") as f, ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(play, j) for j in jobs]
        for fu in as_completed(futs):
            rec = fu.result()
            f.write(json.dumps(rec) + "\n")
            f.flush()
            done += 1
            if done % 50 == 0 or done == len(jobs):
                el = time.time() - t0
                print(f"  {done}/{len(jobs)} games, {el / 60:.1f} min", file=sys.stderr, flush=True)
    shutil.rmtree(os.path.join(run_dir, "tmp"), ignore_errors=True)
    _, games = load_run(run_dir)
    lines = []
    summarize(games, out=lines.append)
    txt = "\n".join(lines)
    open(os.path.join(run_dir, "summary.txt"), "w").write(f"run {a.name}  set {a.set}  n {a.n}\n" + txt + "\n")
    print(txt)


def cmd_show(a):
    d, games = load_run(a.name)
    if a.bot:
        games = [g for g in games if g["bot"] == a.bot]
    summarize(games)


def cmd_cmp(a):
    _, A = load_run(a.a)
    _, B = load_run(a.b)
    key = lambda g: (g["opp"], g["seed"], g["W"], g["H"], g["me"])  # noqa: E731
    ia = {key(g): g for g in A if "error" not in g and (not a.bot_a or g["bot"] == a.bot_a)}
    ib = {key(g): g for g in B if "error" not in g and (not a.bot_b or g["bot"] == a.bot_b)}
    common = sorted(set(ia) & set(ib))
    by = defaultdict(lambda: Counter())
    flips = defaultdict(list)
    for k in common:
        x, y = ia[k], ib[k]
        c = by[k[0]]
        c["n"] += 1
        c["a"] += x["win"]
        c["b"] += y["win"]
        c["a_lost"] += x["lost"]
        c["b_lost"] += y["lost"]
        c["a_score"] += x["score"] - x["opp_score"]
        c["b_score"] += y["score"] - y["opp_score"]
        if x["win"] != y["win"]:
            flips[k[0]].append(("+" if y["win"] else "-") + f" {k[2]}x{k[3]} s{k[4]} seed {k[1]}")
    rows = []
    for o in sorted(by, key=lambda o: (o not in SPARRING, o)):
        c = by[o]
        n = c["n"]
        rows.append([o, n, c["a"], c["b"], f"{c['b'] - c['a']:+d}", f"{c['a_lost'] / n:.1f} -> {c['b_lost'] / n:.1f}",
                     f"{c['a_score'] / n:+,.0f} -> {c['b_score'] / n:+,.0f}"])
    sa = sum(by[o]["a"] for o in by if o in SPARRING)
    sb = sum(by[o]["b"] for o in by if o in SPARRING)
    rows.append(["SPARRING", sum(by[o]["n"] for o in by if o in SPARRING), sa, sb, f"{sb - sa:+d}", "", ""])
    print(f"A = {a.a}   B = {a.b}   ({len(common)} common games)")
    print(table(["Opponent", "Games", "A wins", "B wins", "B-A", "Lost/game", "Avg margin"], rows))
    if a.flips:
        for o, fl in flips.items():
            print(f"\n{o}: " + "; ".join(fl))


def cmd_maps(a):
    for i, (s, w, h) in enumerate(maps_for(a.set, a.n)):
        print(f"{a.set}{i:02d}  {w}x{h}  seed {s}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("name")
    r.add_argument("--bot", action="append", required=True, help="bot under test (repeatable)")
    r.add_argument("--opps", default=",".join(DEFAULT_OPPS))
    r.add_argument("--set", default="dev", choices=list(SEED_BASE))
    r.add_argument("--n", type=int, default=40, help="maps (each played from both seats)")
    r.add_argument("--sizes", help="only these sizes, e.g. 32x32,48x32")
    r.add_argument("--jobs", type=int, default=7)
    r.add_argument("--no-replays", action="store_true")
    r.add_argument("--set-cfg", action="append", help="engine config override key=value (repeatable)")
    r.add_argument("--force", action="store_true")
    s = sub.add_parser("show")
    s.add_argument("name")
    s.add_argument("--bot")
    c = sub.add_parser("cmp")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--bot-a")
    c.add_argument("--bot-b")
    c.add_argument("--flips", action="store_true", help="list the games whose result changed")
    m = sub.add_parser("maps")
    m.add_argument("--set", default="dev", choices=list(SEED_BASE))
    m.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    {"run": cmd_run, "show": cmd_show, "cmp": cmd_cmp, "maps": cmd_maps}[a.cmd](a)


if __name__ == "__main__":
    main()
