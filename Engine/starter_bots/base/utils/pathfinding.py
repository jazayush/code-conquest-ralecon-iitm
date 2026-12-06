"""Movement and pathfinding helpers shared by all strategies."""

from config import DIRS


def distance(a, b):
    """Manhattan distance between two (x, y) positions."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def passable(bot, pos, blocked):
    """Return whether a position is inside the map and can be traversed."""
    x, y = pos
    return (
        0 <= x < bot.W
        and 0 <= y < bot.H
        and bot.tile.get(pos, ".") not in "#H"
        and pos not in blocked
    )


def bfs_step(bot, start, is_goal, blocked):
    """
    Return the first direction on a shortest path to a goal.
    Return None if the start is already a goal or no path exists.
    """
    if is_goal(start):
        return None

    seen = {start: None}
    queue = [start]
    head = 0

    while head < len(queue):
        cur = queue[head]
        head += 1

        for direction, (dx, dy) in DIRS.items():
            nxt = (cur[0] + dx, cur[1] + dy)

            if nxt in seen or not passable(bot, nxt, blocked):
                continue

            seen[nxt] = direction if cur == start else seen[cur]

            if is_goal(nxt):
                return seen[nxt]

            queue.append(nxt)

    return None
