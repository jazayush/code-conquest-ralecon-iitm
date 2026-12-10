"""Team-level spawning and upgrades: CARGO-first plan, switching to defence while losing rovers."""

from config import (SPAWN_CYCLE, RESERVE_ALWAYS, UPGRADE_PLAN, DEFENCE_CYCLE, SENSOR_AFTER_HITS,
                    MAX_KILL_HITS, WEAPON_MIN_STANDARDS, ARMOR_MIN_ROVERS, ORE_GATES, ORE_KNOWN_MIN,
                    SPAWN_MARGIN, UPGRADE_PAYBACK)


def kill_hits(bot, enemy_armor, our_weapon):
    """Hits our STANDARD needs to kill an enemy STANDARD at these levels."""
    hp = bot.cfg["base_hp"] + bot.cfg["up_hp"] * enemy_armor
    att = bot.cfg["base_attack"] + bot.cfg["up_attack"] * our_weapon
    return -(-hp // att)


def upgrade_plan(bot):
    """V2 (M2): the plan follows the opponent profile instead of our recent losses."""
    plan = list(UPGRADE_PLAN)
    if SENSOR_AFTER_HITS and bot.mine_hits >= SENSOR_AFTER_HITS:   # a mined map: sense mines
        plan = [("SENSOR", 1, 0)] + plan
    plan = [(u, lv, n, False) for u, lv, n in plan]
    if bot.profile.label != "ARMY":
        return plan                       # ECONOMY: no ARMOR/WEAPON
    top = bot.cfg.get("max_level", 3)
    armor = min(top, max(1, bot.profile.enemy_level(bot, "WEAPON") - 1))
    defence = [("ARMOR", lv, ARMOR_MIN_ROVERS, True) for lv in range(1, armor + 1)]
    defence.append(("CARGO", 1, 0, True))
    w = bot.level("WEAPON")
    standards = sum(r["cls"] == "STANDARD" for r in bot.my_rovers)
    if (w < top and standards >= WEAPON_MIN_STANDARDS
            and kill_hits(bot, bot.profile.enemy_level(bot, "ARMOR"), w) > MAX_KILL_HITS):
        defence.append(("WEAPON", w + 1, 0, True))
    return defence + plan


def ore_left(bot):
    """V2 (M5): estimated ore still on the map, or None while too little of the map is known."""
    if not ORE_GATES:
        return None
    left = bot.ore_left()
    return left if bot.ore_known >= ORE_KNOWN_MIN else None


def trip_distance(bot):
    """Average walking distance from the ore we mine to home."""
    ds = [bot.home_dist[(r["x"], r["y"])] for r in bot.my_rovers
          if bot.ore.get((r["x"], r["y"]), 0) > 0 and (r["x"], r["y"]) in bot.home_dist]
    return sum(ds) / len(ds) if ds else 10


def income_rate(bot, cargo_lv, drill_lv, d):
    """Ore per turn our MINERs and STANDARDs bring home at these levels (mine a load, walk both ways)."""
    total = 0.0
    for r in bot.my_rovers:
        if r["cls"] not in ("MINER", "STANDARD"):
            continue
        cap = (bot.cfg["base_cargo"] + bot.cfg["up_cargo"] * cargo_lv) * bot.stat(r["cls"], "cargo") // 100
        rate = (bot.cfg["base_mine"] + bot.cfg["up_mine"] * drill_lv) * bot.stat(r["cls"], "mine") // 100
        if cap > 0 and rate > 0:
            total += cap / (cap / rate + 2 * d + 2)
    return total


def upgrade_gain(bot, name, left):
    """V2 (M5): extra ore a CARGO or DRILL level brings in before the game ends. The ore left is a shared
    pool: we get at most rate x turns, and at most our share of it, in proportion to our mining rate
    (each opponent assumed to mine as fast as we do now). A faster rate takes share from them."""
    d = trip_distance(bot)
    turns = max(0, bot.max_turns - bot.turn - d)
    cargo, drill = bot.level("CARGO"), bot.level("DRILL")
    r0 = income_rate(bot, cargo, drill, d)
    r1 = income_rate(bot, cargo + (name == "CARGO"), drill + (name == "DRILL"), d)
    others = sum(1 for p, info in bot.players.items() if p != bot.me and info["alive"])
    take = lambda r: min(r * turns, left * r / (r + others * r0)) if r > 0 else 0.0
    return take(r1) - take(r0)


def handle_team(bot, commands):
    bank = bot.players[bot.me]["bank"]
    turns_left = bot.max_turns - bot.turn
    saving = False
    # CHANGE: no rovers and a bank below the cheapest class eliminates us, so
    # never spend the last min_cost ore (after the opening).
    min_cost = min(bot.cost(c) for c in ("STANDARD", "MINER", "CARRIER", "SCOUT"))
    if RESERVE_ALWAYS:
        reserve = min_cost if bot.turn > 20 and bot.my_rovers else 0   # with no rovers left, rebuild
    else:
        reserve = min_cost if len(bot.my_rovers) <= 3 and bot.turn > 30 else 0
    bank -= reserve

    plan = upgrade_plan(bot)
    left = ore_left(bot)
    alive = sum(1 for p in bot.players.values() if p["alive"])
    avail = None if left is None else left / max(1, alive)     # our expected share
    nxt = None
    for u, lv, n, forced in plan:
        if bot.level(u) >= lv:
            continue
        # V2 (M5): skip an economy upgrade that cannot pay for itself with the ore and turns left
        if (not forced and left is not None and u in ("CARGO", "DRILL")
                and upgrade_gain(bot, u, left) < UPGRADE_PAYBACK * bot.cfg.get(f"up_cost_{lv}", 10**9)):
            continue
        nxt = (u, lv, n)
        break
    if nxt and turns_left > 80 and len(bot.my_rovers) >= nxt[2]:
        cost = bot.cfg.get(f"up_cost_{nxt[1]}", 10**9)
        if bank >= cost:
            commands.append(f"U {nxt[0]}")
            bank -= cost
        else:
            saving = True   # stop spawning until the upgrade is affordable

    cycle = DEFENCE_CYCLE if bot.under_attack else SPAWN_CYCLE
    wanted_rover = cycle[bot.spawned % len(cycle)]
    # V2 (M5): a new rover must still find enough ore to pay for itself
    worth = (avail is None or not bot.my_rovers
             or avail / (len(bot.my_rovers) + 1) > bot.cost(wanted_rover) * (1 + SPAWN_MARGIN))
    if (
        not saving
        and worth
        and turns_left > 60
        and bank >= bot.cost(wanted_rover)
        and len(bot.my_rovers) < bot.cfg["max_rovers"]
    ):
        commands.append(f"S {wanted_rover}")
        bank -= bot.cost(wanted_rover)
        bot.spawned += 1
    return bank + reserve
