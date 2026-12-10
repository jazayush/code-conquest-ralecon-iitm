"""Mining, carrier collection, cargo transfer and deposit decisions."""

from config import DIRS, EXPLORE_FOR_ORE, LATE_ESCORT, ESCORT_DIST, ESCORT_HOME, RESERVE_SOFT, PIPELINE
from strategies import zones
from utils.pathfinding import distance


def handle(bot, rover, commands, move, near_home, carriers):
    """
    Handle CARRIER, MINER and STANDARD resource behaviour.

    Returns True if the rover belongs to one of these classes and its
    resource action has been considered.
    """
    position = (rover["x"], rover["y"])
    rover_class = rover["cls"]
    room = bot.cargo_cap(rover) - rover["cargo"]

    if rover_class == "CARRIER":
        # Fill from nearby miners, then return home once two-thirds full.
        if rover["cargo"] >= bot.cargo_cap(rover) * 2 // 3:
            move(rover, near_home, "home")
        else:
            miners = {
                (miner["x"], miner["y"])
                for miner in bot.my_rovers
                if miner["cls"] == "MINER" and miner["cargo"] > 0
            }
            # V3 (E1): already in reach of a loaded MINER: wait for its load (transfers come after moves,
            # and a search never counts the start cell as its goal, so V2's carrier walked away)
            if PIPELINE and any(distance(position, m) <= bot.cfg["transfer_range"] for m in miners):
                bot.hold.add(position)          # and is not pushed aside
                return True
            move(
                rover,
                lambda cell: any(
                    distance(cell, miner_pos) <= bot.cfg["transfer_range"]
                    for miner_pos in miners
                ),
            )
        return True

    if rover_class not in ("MINER", "STANDARD"):
        return False

    # Miners hand cargo to a nearby carrier with available capacity.
    if rover["cargo"] > 0:
        buddy = next(
            (
                carrier for carrier in carriers
                if distance(
                    (carrier["x"], carrier["y"]), position
                ) <= bot.cfg["transfer_range"]
                and bot.cargo_cap(carrier) > carrier["cargo"]
            ),
            None,
        )

        if buddy and rover_class == "MINER":
            commands.append(f"T {rover['id']} {buddy['id']}")
            return True

    rule = zones.allowed(bot, rover)       # V3 (C11): the reserve, and wounded miners near home
    if room <= 0:
        move(rover, near_home, "home")
    elif bot.ore.get(position, 0) > 0 and (rule is None or not rule[1] or RESERVE_SOFT or rule[0](position)):
        commands.append(f"X {rover['id']}")      # (not on a held reserve cell it is only crossing)
    else:
        ore_goal = lambda cell: (
            bot.ore.get(cell, 0) > 0
            and cell not in bot._claimed
            and bot.tile.get(cell) != "~"
            and cell not in bot.enemy_zone      # CHANGE: don't mine within reach of enemies
            and cell not in bot.death_zone      # CHANGE: nor where we just lost a rover
            and cell not in bot.heat            # V2 (M3): nor where enemy fighters were seen lately
        )
        # V2 (M3): against an army, prefer ore on our half of the map, unless there is none
        half = bot.own_half
        if rule is not None:
            flt, hold = rule
            if move(rover, lambda cell: ore_goal(cell) and flt(cell)):
                return True
            if hold and EXPLORE_FOR_ORE and not RESERVE_SOFT:
                W, H, tile = bot.W, bot.H, bot.tile
                if move(rover, lambda cell: cell not in bot.enemy_zone and any(
                        0 <= cell[0] + dx < W and 0 <= cell[1] + dy < H and (cell[0] + dx, cell[1] + dy) not in tile
                        for dx, dy in DIRS.values())):
                    return True
        if LATE_ESCORT and bot.late_guard and rover_class == "STANDARD":
            # V3 (C5): late against an army, STANDARDs mine next to our MINERs or near home
            if getattr(bot, "escort_turn", None) != bot.turn:
                k = ESCORT_DIST
                bot.escort_turn = bot.turn
                bot.escort_cells = {(r["x"] + dx, r["y"] + dy) for r in bot.my_rovers if r["cls"] == "MINER"
                                    for dx in range(-k, k + 1) for dy in range(-(k - abs(dx)), k - abs(dx) + 1)}
            hd, cells = bot.home_dist, bot.escort_cells
            if move(rover, lambda cell: ore_goal(cell) and (cell in cells or hd.get(cell, 999) <= ESCORT_HOME)):
                return True
        if half is None or not move(rover, lambda cell: ore_goal(cell) and half(cell)):
            if not move(rover, ore_goal) and EXPLORE_FOR_ORE:
                # V2 (X1): no known ore left within reach: walk to the nearest unexplored cell. On large maps
                # the ore near home runs out long before the game ends and nothing else finds more.
                # Only cells inside the map count as unexplored: off-map cells are never in bot.tile, so
                # without the bounds check every edge cell looked like a frontier forever.
                W, H, tile = bot.W, bot.H, bot.tile
                move(rover, lambda cell: cell not in bot.enemy_zone and any(
                    0 <= cell[0] + dx < W and 0 <= cell[1] + dy < H and (cell[0] + dx, cell[1] + dy) not in tile
                    for dx, dy in DIRS.values()))

    return True
