"""Team-level spawning and upgrade decisions."""

from config import SPAWN_CYCLE


def handle_team(bot, commands):
    """
    Apply the original starter bot's team-level economy logic.

    Returns the remaining bank value used by later decisions in this turn.
    """
    bank = bot.players[bot.me]["bank"]

    wanted_rover = SPAWN_CYCLE[bot.spawned % len(SPAWN_CYCLE)]

    turns_left = bot.max_turns - bot.turn
    if (
        turns_left > 60                      # CHANGE: late rovers never pay back
        and bank >= bot.cost(wanted_rover)
        and len(bot.my_rovers) < bot.cfg["max_rovers"]
    ):
        commands.append(f"S {wanted_rover}")
        bank -= bot.cost(wanted_rover)
        bot.spawned += 1

    drill_level = bot.level("DRILL")
    if (
        drill_level < bot.cfg["max_level"]
        and turns_left > 80                  # CHANGE: late upgrades never pay back
        and bank >= 2 * bot.cfg.get(f"up_cost_{drill_level + 1}", 10**9)
    ):
        commands.append("U DRILL")

    return bank
