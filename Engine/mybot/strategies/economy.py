"""Team-level spawning and upgrades: CARGO-first plan, switching to defence while losing rovers."""

from config import SPAWN_CYCLE, RESERVE_ALWAYS, UPGRADE_PLAN, DEFENCE_CYCLE, DEFENCE_UPGRADES, SENSOR_AFTER_HITS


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

    # CHANGE: losing rovers to fights -> armour (also heals living rovers) and weapons first.
    plan = UPGRADE_PLAN
    if SENSOR_AFTER_HITS and bot.mine_hits >= SENSOR_AFTER_HITS:   # CHANGE: a mined map: sense mines
        plan = [("SENSOR", 1, 0)] + plan
    if bot.under_attack:
        plan = DEFENCE_UPGRADES + plan
    nxt = next(((u, lv, n) for u, lv, n in plan if bot.level(u) < lv), None)
    if nxt and turns_left > 80 and len(bot.my_rovers) >= nxt[2]:
        cost = bot.cfg.get(f"up_cost_{nxt[1]}", 10**9)
        if bank >= cost:
            commands.append(f"U {nxt[0]}")
            bank -= cost
        else:
            saving = True   # stop spawning until the upgrade is affordable

    cycle = DEFENCE_CYCLE if bot.under_attack else SPAWN_CYCLE
    wanted_rover = cycle[bot.spawned % len(cycle)]
    if (
        not saving
        and turns_left > 60
        and bank >= bot.cost(wanted_rover)
        and len(bot.my_rovers) < bot.cfg["max_rovers"]
    ):
        commands.append(f"S {wanted_rover}")
        bank -= bot.cost(wanted_rover)
        bot.spawned += 1
    return bank + reserve
