"""Mining, carrier collection, cargo transfer and deposit decisions."""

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
            move(rover, near_home)
        else:
            miners = {
                (miner["x"], miner["y"])
                for miner in bot.my_rovers
                if miner["cls"] == "MINER" and miner["cargo"] > 0
            }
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

    # CHANGE: trip feasibility - only mine where we can still get home before the game ends.
    feasible = lambda cell: (
        bot.home_dist.get(cell, 10**6) + distance(position, cell) + 2 <= bot.turns_left
    )
    if room <= 0:
        move(rover, near_home)
    elif bot.ore.get(position, 0) > 0 and feasible(position):
        commands.append(f"X {rover['id']}")
    else:
        if not move(
            rover,
            lambda cell: (
                feasible(cell)
                and bot.ore.get(cell, 0) > 0
                and cell not in bot._claimed
                and bot.tile.get(cell) != "~"
                and cell not in bot.enemy_zone      # CHANGE: don't mine next to enemies
            ),
        ) and rover["cargo"] > 0:
            move(rover, near_home)                  # nothing worth doing: bank what we carry

    return True
