"""Team-level spawning and upgrades (EXPERIMENT COPY: CARGO-first upgrade plan)."""

from config import SPAWN_CYCLE

# (upgrade, target level, buy once we own at least this many rovers)
UPGRADE_PLAN = [("CARGO", 1, 6), ("CARGO", 2, 12), ("CARGO", 3, 20),
                ("DRILL", 1, 30), ("DRILL", 2, 35), ("DRILL", 3, 38)]


def handle_team(bot, commands):
    bank = bot.players[bot.me]["bank"]
    turns_left = bot.max_turns - bot.turn
    saving = False
    # CHANGE: no rovers and a bank below the cheapest class eliminates us. With few rovers left,
    # never spend the last min_cost ore.
    min_cost = min(bot.cost(c) for c in ("STANDARD", "MINER", "CARRIER", "SCOUT"))
    reserve = min_cost if len(bot.my_rovers) <= 3 and bot.turn > 30 else 0
    bank -= reserve

    nxt = next(((u, lv, n) for u, lv, n in UPGRADE_PLAN if bot.level(u) < lv), None)
    if nxt and turns_left > 80 and len(bot.my_rovers) >= nxt[2]:
        cost = bot.cfg.get(f"up_cost_{nxt[1]}", 10**9)
        if bank >= cost:
            commands.append(f"U {nxt[0]}")
            bank -= cost
        else:
            saving = True   # stop spawning until the upgrade is affordable

    wanted_rover = SPAWN_CYCLE[bot.spawned % len(SPAWN_CYCLE)]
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
