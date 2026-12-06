"""SCOUT scanning and exploration decisions."""

from config import DIRS


def handle(bot, rover, commands, move, bank_state):
    """
    Handle a SCOUT rover.

    bank_state is a one-item list so scan spending is reflected in the
    remaining team bank for the rest of this turn.
    Returns True when the rover is a SCOUT (whether or not it moved).
    """
    if rover["cls"] != "SCOUT":
        return False

    if (
        bot.turn - bot.last_scan >= 20
        and bank_state[0] >= bot.cfg["scan_cost"] + 100
    ):
        commands.append(f"R {rover['id']}")
        bank_state[0] -= bot.cfg["scan_cost"]
        bot.last_scan = bot.turn
        return True

    move(
        rover,
        lambda cell: any(
            (cell[0] + dx, cell[1] + dy) not in bot.tile
            for dx, dy in DIRS.values()
        ),
    )
    return True
