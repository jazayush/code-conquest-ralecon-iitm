#!/usr/bin/env python3
"""Make a variant of a bot with some config.py values changed, for benchmarking a flag.

    python3 tools/variant.py v3_dev c2 PAYBACK_SPAWN=True PAYBACK_MARGINAL=0.6
    python3 tools/bench.py run p1_c2 --bot results/v3/bots/c2 --set dev

The copy goes to results/v3/bots/NAME (gitignored); its directory name is the bot's name in the games.
Each KEY=VALUE replaces the line `KEY = ...` in config.py; the key must already exist there. Bots run
with a minimal environment, so a copy is the simplest way to pass settings.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    src, name, sets = sys.argv[1], sys.argv[2], sys.argv[3:]
    if not os.path.isdir(src):
        src = os.path.join(ROOT, "Engine", "starter_bots", src)
    dst = os.path.join(ROOT, "results", "v3", "bots", name)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    path = os.path.join(dst, "config.py")
    text = open(path).read()
    for kv in sets:
        key, val = kv.split("=", 1)
        pat = re.compile(rf"^{re.escape(key)} = [^#\n]*", re.M)
        if len(pat.findall(text)) != 1:
            sys.exit(f"{key}: not found exactly once in config.py")
        text = pat.sub(f"{key} = {val}  ", text)
    open(path, "w").write(text)
    print(dst)


if __name__ == "__main__":
    main()
