"""Combat decisions."""


def handle(bot, rover, commands):
    """
    Attack an enemy in range with a STANDARD rover.

    Returns True if this rover's action has been handled.
    """
    position = (rover["x"], rover["y"])
    target = next(
        (
            enemy for enemy in bot.enemies
            if bot.distance((enemy["x"], enemy["y"]), position)
            <= bot.cfg["attack_range"]
        ),
        None,
    )

    if target and rover["cls"] == "STANDARD":
        commands.append(f"A {rover['id']} {target['id']}")
        return True

    return False
