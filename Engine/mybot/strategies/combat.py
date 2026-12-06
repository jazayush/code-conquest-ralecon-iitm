"""Combat decisions: focus fire, guaranteed kills, and fighting intruders at home."""
from config import HOME_FIGHT
from utils.pathfinding import distance


def attack_power(bot, cls):
    base = bot.cfg["base_attack"] + bot.cfg["up_attack"] * bot.level("WEAPON")
    return base * bot.stat(cls, "attack") // 100


def handle(bot, rover, commands):
    pos = (rover["x"], rover["y"])
    rng = bot.cfg["attack_range"]
    planned = bot.planned_dmg
    left = lambda e: e["hp"] - planned.get(e["id"], 0)
    targets = [e for e in bot.enemies if distance((e["x"], e["y"]), pos) <= rng and left(e) > 0]
    if not targets:
        return False
    dmg = attack_power(bot, rover["cls"])
    killable = [e for e in targets if left(e) <= dmg]
    # CHANGE: intruders inside our turret range are hit by every class (the turret adds 10 per turn).
    intruders = [e for e in targets if (e["x"], e["y"]) in bot.home_zone] if HOME_FIGHT else []
    # STANDARDs always fight; other classes only take a guaranteed kill (bounty + enemy cargo drop).
    if rover["cls"] != "STANDARD" and not killable and not intruders:
        return False
    target = min(killable or intruders or targets, key=lambda e: (left(e), -bot.cost(e["cls"])))
    commands.append(f"A {rover['id']} {target['id']}")
    planned[target["id"]] = planned.get(target["id"], 0) + dmg
    return True
