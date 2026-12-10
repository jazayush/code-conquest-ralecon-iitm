#!/usr/bin/env python3
"""Average per-game timeline from bench replays: rovers, bank and cumulative deposits for us / them.

    python3 tools/timeline.py results/v3/RUN [--opp NAME] [--bot NAME] [--every 50]
"""
import argparse
import os
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from replay_report import find_games, load  # noqa: E402


def one(args):
    path, me = args
    g = load(path)
    op = 1 - me
    owner = {}
    cum = [0, 0]
    out = {}
    for tt in g["turns"]:
        for r in tt["rovers"]:
            owner[r[0]] = r[1]
        for e in tt["events"]:
            if e[0] == "dep":
                cum[0 if owner.get(e[1]) == me else 1] += e[2]
        n = [sum(1 for r in tt["rovers"] if r[1] == p) for p in (me, op)]
        out[tt["t"]] = (n[0], n[1], tt["banks"][me], tt["banks"][op], cum[0], cum[1],
                        sum(r[5] for r in tt["rovers"] if r[1] == me), sum(r[5] for r in tt["rovers"] if r[1] == op))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--opp")
    ap.add_argument("--bot")
    ap.add_argument("--every", type=int, default=50)
    a = ap.parse_args()
    games = find_games([a.run], None, a.bot, a.opp)
    with Pool(14) as p:
        res = p.map(one, [(g[0], g[1]) for g in games])
    print("turn | rovers us/them | bank us/them | deposited us/them | cargo us/them")
    for t in range(0, 301, a.every):
        rows = [r[t] for r in res if t in r]
        if not rows:
            continue
        av = [sum(x[i] for x in rows) / len(rows) for i in range(8)]
        print(f"t{t:<4}| {av[0]:5.1f} / {av[1]:5.1f} | {av[2]:7,.0f} / {av[3]:7,.0f} | {av[4]:7,.0f} / {av[5]:7,.0f} | {av[6]:6,.0f} / {av[7]:6,.0f}")


if __name__ == "__main__":
    main()
