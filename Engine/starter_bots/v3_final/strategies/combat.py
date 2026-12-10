"""Combat decisions: focus fire, guaranteed kills, fighting intruders at home, and (V2, M4) taking only
the fights we can win."""
from config import HOME_FIGHT, PICK_FIGHTS, FIGHT_RATIO, STRENGTH_RADIUS
from utils.pathfinding import distance


def attack_power(bot, cls):
    base = bot.cfg["base_attack"] + bot.cfg["up_attack"] * bot.level("WEAPON")
    return base * bot.stat(cls, "attack") // 100


def local_strength(bot, pos):
    """V2 (M4): (ours, theirs) = sum of HP x attack of each side's rovers within STRENGTH_RADIUS of pos,
    using the known upgrade levels."""
    ours = sum(r["hp"] * attack_power(bot, r["cls"]) for r in bot.my_rovers
               if distance((r["x"], r["y"]), pos) <= STRENGTH_RADIUS)
    theirs = sum(e["hp"] * bot.enemy_attack(e) for e in bot.enemies
                 if distance((e["x"], e["y"]), pos) <= STRENGTH_RADIUS)
    return ours, theirs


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
    if PICK_FIGHTS and rover["cls"] == "STANDARD":
        # In contact we always fight back: attacks use start-of-turn positions, so turning away only
        # takes the hits without giving any (tested: -16 vs army, -15 vs mixed, -10 vs hunter).
        # target order: sure kills, intruders at home, fighters next to our miners/carriers,
        # loaded enemy carriers (a kill drops the cargo and pays the bounty), the rest
        workers = [(r["x"], r["y"]) for r in bot.my_rovers if r["cls"] in ("MINER", "CARRIER")]
        key = lambda e: (
            0 if left(e) <= dmg else
            1 if e in intruders else
            2 if e in bot.fighters and any(distance((e["x"], e["y"]), w) <= 1 for w in workers) else
            3 if e["cls"] == "CARRIER" and e["cargo"] > 0 else 4,
            left(e), -bot.cost(e["cls"]))
        target = min(targets, key=key)
    else:
        target = min(killable or intruders or targets, key=lambda e: (left(e), -bot.cost(e["cls"])))
    commands.append(f"A {rover['id']} {target['id']}")
    planned[target["id"]] = planned.get(target["id"], 0) + dmg
    return True


def should_retreat(bot, rover):
    """V2 (M4): before contact, a STANDARD outside our turret zone backs off from enemy fighters within
    STRENGTH_RADIUS when our side there is not FIGHT_RATIO times stronger."""
    if not PICK_FIGHTS or rover["cls"] != "STANDARD":
        return False
    pos = (rover["x"], rover["y"])
    if pos in bot.home_zone:
        return False
    if not any(distance((e["x"], e["y"]), pos) <= STRENGTH_RADIUS for e in bot.fighters):
        return False
    ours, theirs = local_strength(bot, pos)
    return ours < FIGHT_RATIO * theirs
