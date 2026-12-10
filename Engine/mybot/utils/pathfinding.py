"""Movement and pathfinding helpers shared by all strategies."""

import time

from config import DIRS, USE_PORTALS

STEPS = list(DIRS.values())          # N, E, S, W: the search order (keeps tie-breaks stable)


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def passable(bot, pos, blocked, danger=()):
    x, y = pos
    return (
        0 <= x < bot.W
        and 0 <= y < bot.H
        and bot.tile.get(pos, ".") not in "#HP"      # CHANGE: never step on portals by accident
        and pos not in blocked
        and pos not in danger                        # CHANGE: avoid enemy turret zones
    )


def build_grid(bot):
    """CHANGE (speed): precompute each walkable cell's walkable neighbours once per turn.
    nbr_safe leaves out enemy turret zones; nbr_all keeps them (used when we start inside one)."""
    tile, danger = bot.tile, bot.danger
    ok = {(x, y) for x in range(bot.W) for y in range(bot.H) if tile.get((x, y), ".") not in "#HP"}
    nbr_all, nbr_safe = {}, {}
    # V3 (E2): a known portal end is a node whose neighbours are those of its partner (a rover stepping
    # onto it comes out at the partner), reachable from the walkable cells next to it.
    warp = {p: q for p, q in bot.portals.items() if tile.get(p) == "P"} if USE_PORTALS else {}
    for (x, y) in ok:
        lst = [(x + dx, y + dy) for dx, dy in STEPS if (x + dx, y + dy) in ok or (x + dx, y + dy) in warp]
        nbr_all[(x, y)] = lst
        nbr_safe[(x, y)] = [c for c in lst if c not in danger]
    for p, (qx, qy) in warp.items():
        lst = [(qx + dx, qy + dy) for dx, dy in STEPS if (qx + dx, qy + dy) in ok]
        nbr_all[p] = lst
        nbr_safe[p] = [c for c in lst if c not in danger]
    bot.nbr_all, bot.nbr_safe = nbr_all, nbr_safe


def _neighbours(bot, start):
    """Neighbour table for a search from start (ignores turret zones if we are already inside one)."""
    inside = start in bot.danger
    table = bot.nbr_all if inside else bot.nbr_safe
    # e.g. standing on a cell we remember as a mine, or (E2) on a portal end: its warp edges are for rovers
    # stepping onto it, not for one already standing there
    if start not in table or (USE_PORTALS and start in bot.portals):
        table = dict(table)
        table[start] = [(start[0] + dx, start[1] + dy) for dx, dy in STEPS
                        if (start[0] + dx, start[1] + dy) in bot.nbr_all
                        and (inside or (start[0] + dx, start[1] + dy) not in bot.danger)]
    return table


def out_of_time(bot):
    """CHANGE (safety): stop planning new paths late in a slow turn (the limit is 250 ms)."""
    return time.perf_counter() - bot.turn_start > bot.time_budget


def bfs_step(bot, start, is_goal, blocked):
    """First direction of a shortest path to a cell where is_goal holds, or None."""
    if is_goal(start):
        return None
    plan = bfs_plan(bot, start, is_goal, blocked)
    if plan is None:
        return None
    first = plan[0]
    d = (first[0] - start[0], first[1] - start[1])
    return next(k for k, v in DIRS.items() if v == d)


def bfs_plan(bot, start, is_goal, blocked):
    """Returns (first cell, goal cell) of a shortest path, or None.
    The start cell itself never counts as the goal here (callers check that first)."""
    if out_of_time(bot):
        return None
    nbr = _neighbours(bot, start)
    seen = {start: None}
    queue = [start]
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        first = seen[cur]
        for nxt in nbr[cur]:
            if nxt in seen or nxt in blocked:
                continue
            seen[nxt] = nxt if first is None else first
            if is_goal(nxt):
                return seen[nxt], nxt
            queue.append(nxt)
    return None


def cost_plan(bot, start, is_goal, blocked, heat, extra):
    """V2 (M3): like bfs_plan, but a step into a cell in heat costs 1 + extra (bucket queue). Heated cells
    are expensive, not walls, so a rover is never trapped. Returns (first cell, goal cell) or None."""
    if out_of_time(bot):
        return None
    nbr = _neighbours(bot, start)
    best = {start: 0}
    first = {start: None}
    buckets = [[start]]
    d = 0
    while d < len(buckets):
        for cur in buckets[d]:
            if best[cur] != d:
                continue
            if cur != start and is_goal(cur):
                return first[cur], cur
            f = first[cur]
            for nxt in nbr[cur]:
                if nxt in blocked:
                    continue
                nd = d + 1 + (extra if nxt in heat else 0)
                if nd < best.get(nxt, 1 << 30):
                    best[nxt] = nd
                    first[nxt] = nxt if f is None else f
                    while len(buckets) <= nd:
                        buckets.append([])
                    buckets[nd].append(nxt)
        d += 1
    return None


def weighted_plan(bot, start, is_goal, blocked, extra):
    """V3 (C4): like cost_plan, but extra is a dict cell -> extra cost of stepping into it."""
    if out_of_time(bot):
        return None
    nbr = _neighbours(bot, start)
    best = {start: 0}
    first = {start: None}
    buckets = [[start]]
    d = 0
    get = extra.get
    while d < len(buckets):
        for cur in buckets[d]:
            if best[cur] != d:
                continue
            if cur != start and is_goal(cur):
                return first[cur], cur
            f = first[cur]
            for nxt in nbr[cur]:
                if nxt in blocked:
                    continue
                nd = d + 1 + get(nxt, 0)
                if nd < best.get(nxt, 1 << 30):
                    best[nxt] = nd
                    first[nxt] = nxt if f is None else f
                    while len(buckets) <= nd:
                        buckets.append([])
                    buckets[nd].append(nxt)
        d += 1
    return None


def distance_map(bot, sources, table=None):
    """BFS distance from a set of source cells to every reachable cell (ignores rovers)."""
    dist = {s: 0 for s in sources}
    queue = list(sources)
    head = 0
    nbr = bot.nbr_safe if table is None else table
    while head < len(queue):
        cur = queue[head]
        head += 1
        d = dist[cur] + 1
        for nxt in nbr.get(cur, ()):
            if nxt not in dist:
                dist[nxt] = d
                queue.append(nxt)
    return dist
