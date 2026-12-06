"""Team-level spawning and upgrades (EXPERIMENT COPY: CARGO-first upgrade plan)."""

from config import SPAWN_CYCLE, DEFENCE_CYCLE, DEFENCE_UPGRADES

# (upgrade, target level, buy once we own at least this many rovers)
UPGRADE_PLAN = [("CARGO", 1, 6), ("CARGO", 2, 12), ("CARGO", 3, 20),
                ("DRILL", 1, 30), ("DRILL", 2, 35), ("DRILL", 3, 38)]


def handle_team(bot, commands):
    bank = bot.players[bot.me]["bank"]
    turns_left = bot.max_turns - bot.turn
    saving = False
    # CHANGE: no rovers and a bank below the cheapest class eliminates us, so
    # never spend the last min_cost ore (after the opening).
    min_cost = min(bot.cost(c) for c in ("STANDARD", "MINER", "CARRIER", "SCOUT"))
    reserve = min_cost if bot.turn > 20 and bot.my_rovers else 0   # with no rovers left, rebuild
    bank -= reserve

    # CHANGE: losing rovers to fights -> armour (also heals living rovers) and weapons first.
    plan = (DEFENCE_UPGRADES + UPGRADE_PLAN) if bot.under_attack else UPGRADE_PLAN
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
