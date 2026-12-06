"""Movement and pathfinding helpers shared by all strategies. (EXPERIMENT COPY)"""

from config import DIRS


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


def bfs_step(bot, start, is_goal, blocked):
    if is_goal(start):
        return None
    # If we are already inside a turret zone, allow walking through it to get out.
    danger = () if start in bot.danger else bot.danger
    seen = {start: None}
    queue = [start]
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        for direction, (dx, dy) in DIRS.items():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in seen or not passable(bot, nxt, blocked, danger):
                continue
            seen[nxt] = direction if cur == start else seen[cur]
            if is_goal(nxt):
                return seen[nxt]
            queue.append(nxt)
    return None


def distance_map(bot, sources):
    """BFS distance from a set of source cells to every reachable cell (ignores rovers)."""
    dist = {s: 0 for s in sources}
    queue = list(sources)
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        for dx, dy in DIRS.values():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in dist or not passable(bot, nxt, (), bot.danger):
                continue
            dist[nxt] = dist[cur] + 1
            queue.append(nxt)
    return dist


def bfs_plan(bot, start, is_goal, blocked):
    """Like bfs_step, but returns (first cell, goal cell) of a shortest path, or None.
    The start cell itself never counts as the goal here (callers check that first)."""
    danger = () if start in bot.danger else bot.danger
    seen = {start: None}
    queue = [start]
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        first = seen[cur]
        for dx, dy in DIRS.values():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in seen or not passable(bot, nxt, blocked, danger):
                continue
            seen[nxt] = nxt if first is None else first
            if is_goal(nxt):
                return seen[nxt], nxt
            queue.append(nxt)
    return None
