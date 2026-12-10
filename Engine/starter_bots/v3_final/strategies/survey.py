"""V3, Phase 3 (C9, C10): survey the map early, and watch the opponent.

Coverage = cells where a mine would be known to us: sensed at some point by one of our rovers with a
sense radius of 1 or more (a SCOUT senses 2 tiles; SENSOR levels add 1 to every rover) or inside one of
our scans. A covered cell holding a
mine shows as 'H' and is never walked on.

C9  - SURVEY "scout"/"both": one SCOUT, built right after the first MINER, visits first the uncovered ore
      in our share of the map (where our MINERs will work), then the unknown cells there.
    - SURVEY "scan"/"both": a MINER about to mine a cell that is not covered scans (R <id>) once.
    - MIRROR: the map is symmetric, mines included, so a mine, rock, oil or portal seen anywhere is
      copied to the mirror images we have not seen ourselves.
C10 - WATCH: after the survey, the SCOUT watches from a post on the way from the opponent's vault to ours,
      out of reach of their fighters (C4 flees for it).
"""
from config import (DIRS, SURVEY, SURVEY_SHARE, SCAN_KEEP, SCAN_FROM, WATCH, WATCH_SHARE, SURVEY_AFTER)
from utils.pathfinding import distance_map


def setup(bot):
    """Called once the walkable grid exists: the share of each cell (0 = at our vault, 1 = at theirs)."""
    others = [v for p, v in bot.vaults.items() if p != bot.me]
    own = distance_map(bot, [bot.home], bot.nbr_all)
    their = distance_map(bot, others, bot.nbr_all)
    far = 1 << 20
    bot.share = {c: own[c] / max(1, own[c] + their.get(c, far)) for c in own}


def update(bot):
    """Every turn: add the cells our rovers sense this turn to the coverage. Only real detection counts
    (a SCOUT, or SENSOR levels); every rover "senses" its own cell, which says nothing about the area."""
    up = bot.cfg.get("up_sense", 1) * bot.level("SENSOR")
    base = bot.cfg.get("base_sense", 0)
    for r in bot.my_rovers:
        extra = 0 if r["cls"] == "STANDARD" else bot.cfg.get(f"{r['cls'].lower()}_sense", 0)
        rad = base + up + extra
        if rad < 1:
            continue
        x0, y0 = r["x"], r["y"]
        for dx in range(-rad, rad + 1):
            for dy in range(-rad, rad + 1):
                if dx * dx + dy * dy <= rad * rad + rad:
                    bot.covered.add((x0 + dx, y0 + dy))


def mark_scan(bot, pos):
    s = bot.cfg.get("scan_radius", 6)
    x0, y0 = pos
    for dx in range(-s, s + 1):
        for dy in range(-s, s + 1):
            if dx * dx + dy * dy <= s * s + s:
                bot.covered.add((x0 + dx, y0 + dy))


def want_scout(bot):
    """C9: build the survey SCOUT now? Once, when we own SURVEY_AFTER MINERs."""
    return (SURVEY in ("scout", "both") and not bot.scout_built
            and sum(r["cls"] == "MINER" for r in bot.my_rovers) >= SURVEY_AFTER)


def maybe_scan(bot, rover, commands, bank_state):
    """C9 scans: a MINER about to mine an uncovered cell scans once. Returns True if it scanned."""
    if SURVEY not in ("scan", "both") or rover["cls"] != "MINER" or bot.turn < SCAN_FROM:
        return False
    pos = (rover["x"], rover["y"])
    if pos in bot.covered or bot.ore.get(pos, 0) <= 0 or rover["cargo"] >= bot.cargo_cap(rover):
        return False
    cost = bot.cfg.get("scan_cost", 25)
    if bank_state[0] < cost + SCAN_KEEP:
        return False
    commands.append(f"R {rover['id']}")
    bank_state[0] -= cost
    mark_scan(bot, pos)
    return True


def handle_scout(bot, rover, commands, move, bank_state):
    """C9/C10: the survey SCOUT. Returns True when it is handled here."""
    if SURVEY not in ("scout", "both") or rover["cls"] != "SCOUT":
        return False
    share, covered, ore, tile = bot.share, bot.covered, bot.ore, bot.tile
    W, H = bot.W, bot.H
    region = lambda c: share.get(c, 2) <= SURVEY_SHARE
    if not bot.survey_done:
        # 1. uncovered ore in our share of the map; 2. unknown cells there
        if move(rover, lambda c: ore.get(c, 0) > 0 and c not in covered and region(c)):
            return True
        if move(rover, lambda c: c not in tile and 0 <= c[0] < W and 0 <= c[1] < H and region(c)):
            return True
        bot.survey_done = bot.turn
        bot.log_once("survey", f"[turn {bot.turn}] survey done: {len(covered)} cells covered")
    if WATCH:
        post = watch_post(bot)
        if post is not None:
            pos = (rover["x"], rover["y"])
            if pos != post:
                move(rover, lambda c: c == post)
            return True
    # nothing left to survey: explore the rest of the map (no scans)
    move(rover, lambda c: c not in tile and 0 <= c[0] < W and 0 <= c[1] < H)
    return True


def watch_post(bot):
    """C10: a cell about WATCH_SHARE of the way from our vault to theirs, as close to the straight route as
    possible (the smallest walking distance from home among cells at that share)."""
    post = getattr(bot, "post", None)
    if post is not None and bot.tile.get(post, ".") not in "#HP":
        return post
    best = None
    for c, s in bot.share.items():
        if abs(s - WATCH_SHARE) <= 0.03 and bot.tile.get(c, ".") not in "#HP~":
            d = bot.home_dist.get(c)
            if d is not None and (best is None or d < best[0]):
                best = (d, c)
    bot.post = best[1] if best else None
    return bot.post


def mirror_cells(bot, seen):
    """MIRROR: copy what was seen this turn (cells in seen) to unseen mirror images."""
    orbit_of = bot.orbit_of
    changed = False
    for c in seen:
        t = bot.tile.get(c)
        is_mine = c in bot.mines
        if t not in "#~P" and not is_mine:
            continue
        for m in orbit_of.get(c, ()):
            if m == c:
                continue
            if is_mine:
                # a seen cell shows a mine only if it is also sensed: trust only our coverage
                if m not in bot.mines and m not in bot.covered:
                    bot.mines.add(m)
                    bot.tile[m] = "H"
                    changed = True
            elif m not in bot.ore_turn and bot.tile.get(m) != t:      # not seen ourselves
                bot.tile[m] = t
                changed = True
    if changed:
        bot.grid_key = None
