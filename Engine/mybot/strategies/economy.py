"""Team-level spawning and upgrades: CARGO-first plan, switching to defence while losing rovers."""
import sys

from config import (SPAWN_CYCLE, RESERVE_ALWAYS, UPGRADE_PLAN, DEFENCE_CYCLE, SENSOR_AFTER_HITS,
                    MAX_KILL_HITS, WEAPON_MIN_STANDARDS, ARMOR_MIN_ROVERS, ORE_GATES, ORE_KNOWN_MIN,
                    SPAWN_MARGIN, UPGRADE_PAYBACK, UPGRADES, REAL_SPAWNS, PAYBACK_SPAWN, PAYBACK_MARGINAL,
                    RATE_WINDOW, HAZARD_WINDOW, PAYBACK_FROM, DUEL_COMPOSITION, RAID_RESERVE,
                    RAID_FAST_LOSSES, RAID_LOSS_WINDOW, REBUILD, UPGRADE_BY_PAYBACK, DRILL_INTERLEAVE,
                    PIPELINE, PIPE_DIST, PIPE_RATIO)
from strategies import survey


def kill_hits(bot, enemy_armor, our_weapon):
    """Hits our STANDARD needs to kill an enemy STANDARD at these levels."""
    hp = bot.cfg["base_hp"] + bot.cfg["up_hp"] * enemy_armor
    att = bot.cfg["base_attack"] + bot.cfg["up_attack"] * our_weapon
    return -(-hp // att)


def track(bot, combat_losses):
    """V3: called every turn from _prepare. Notices our new rovers (C8) and records, per turn, the income
    (bank change plus the spending confirmed this turn), our MINERs + STANDARDs, our rovers and our combat
    losses (C2, C6)."""
    mine = {r["id"]: r for r in bot.my_rovers}
    known = getattr(bot, "known_ids", None)
    new = [] if known is None else [r for i, r in mine.items() if i not in known]
    bot.known_ids = (known or set()) | set(mine)
    if REAL_SPAWNS:
        bot.spawned += len(new)
    bank = bot.players[bot.me]["bank"]
    levels = bot.players[bot.me]["levels"]
    prev = getattr(bot, "prev_econ", None)
    income = 0
    if prev is not None:
        spend = sum(bot.cost(r["cls"]) for r in new)
        for u in UPGRADES:
            for lv in range(prev[1].get(u, 0) + 1, levels.get(u, 0) + 1):
                spend += bot.cfg.get(f"up_cost_{lv}", 0)
        income = bank - prev[0] + spend
    bot.prev_econ = (bank, dict(levels))
    workers = sum(r["cls"] in ("MINER", "STANDARD") for r in bot.my_rovers)
    hist = getattr(bot, "econ_hist", [])
    hist.append((bot.turn, income, workers, len(bot.my_rovers), len(combat_losses)))
    keep = max(RATE_WINDOW, HAZARD_WINDOW, RAID_LOSS_WINDOW)
    bot.econ_hist = [h for h in hist if bot.turn - h[0] < keep]


def payback(bot, rover_class):
    """C2: (expected ore the new rover brings home, its cost plus the expected bounty given away)."""
    hist = bot.econ_hist
    win = [h for h in hist if bot.turn - h[0] < RATE_WINDOW]
    rover_turns = sum(h[2] for h in win)
    rate = sum(h[1] for h in win) / rover_turns if rover_turns else 0.0
    d = trip_distance(bot)
    cap = (bot.cfg["base_cargo"] + bot.cfg["up_cargo"] * bot.level("CARGO")) * bot.stat(rover_class, "cargo") // 100
    mine = (bot.cfg["base_mine"] + bot.cfg["up_mine"] * bot.level("DRILL")) * bot.stat(rover_class, "mine") // 100
    cycle = (cap / mine if mine > 0 else 0) + 2 * d + 2
    t = max(0.0, bot.max_turns - bot.turn - cycle)
    hz = [h for h in hist if bot.turn - h[0] < HAZARD_WINDOW]
    exposure = sum(h[3] for h in hz)
    hazard = sum(h[4] for h in hz) / exposure if exposure else 0.0
    p_kill = min(1.0, hazard * t)
    cost = bot.cost(rover_class)
    return rate * t * PAYBACK_MARGINAL, cost * (1 + p_kill * bot.cfg.get("bounty_pct", 60) / 100)


def duel_ok(bot):
    """C3: our STANDARD needs no more hits to kill theirs than theirs needs to kill ours."""
    c = bot.cfg
    our_hp = c["base_hp"] + c["up_hp"] * bot.level("ARMOR")
    our_att = c["base_attack"] + c["up_attack"] * bot.level("WEAPON")
    their_hp = c["base_hp"] + c["up_hp"] * bot.profile.enemy_level(bot, "ARMOR")
    their_att = c["base_attack"] + c["up_attack"] * bot.profile.enemy_level(bot, "WEAPON")
    return -(-their_hp // our_att) <= -(-our_hp // their_att)


def upgrade_plan(bot):
    """V2 (M2): the plan follows the opponent profile instead of our recent losses."""
    plan = list(UPGRADE_PLAN)
    if DRILL_INTERLEAVE:     # V3 (C7): DRILL levels between the CARGO levels
        plan = [("CARGO", 1, 6), ("DRILL", 1, 9), ("CARGO", 2, 12), ("DRILL", 2, 16), ("CARGO", 3, 20), ("DRILL", 3, 26)]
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


def upgrade_pays(bot, name, lv, left):
    """C7: extra ore per ore spent on this level, against what one more MINER returns per ore."""
    if sum(r["cls"] == "MINER" for r in bot.my_rovers) < 2:
        return False
    cost = bot.cfg.get(f"up_cost_{lv}", 10 ** 9)
    gain = upgrade_gain(bot, name, left if left is not None else 10 ** 9)
    if bot.turn < PAYBACK_FROM or not bot.econ_hist:
        miner = UPGRADE_PAYBACK            # early: the rate is not measured yet; plain payback
    else:
        g, price = payback(bot, "MINER")
        miner = max(UPGRADE_PAYBACK, g / price)
    return gain >= miner * cost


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
    if RAID_RESERVE:
        recent = sum(h[4] for h in bot.econ_hist if bot.turn - h[0] < RAID_LOSS_WINDOW)
        # with no rovers left the reserve cannot defend anything (see REBUILD)
        if bot.my_rovers and ((len(bot.my_rovers) <= 3 and bot.turn > 30) or recent >= RAID_FAST_LOSSES):
            reach = bot.cfg["turret_range"] + 2
            near = sum(abs(e["x"] - bot.home[0]) + abs(e["y"] - bot.home[1]) <= reach for e in bot.enemies)
            reserve = min_cost + bot.cfg.get("raid_rate", 25) * max(2, near)
    if REBUILD and not bot.my_rovers:
        reserve = 0     # no rovers: a held bank only waits to be raided; rebuild with all of it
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
        if UPGRADE_BY_PAYBACK and not forced and u in ("CARGO", "DRILL"):
            # V3 (C7): buy when the level returns per ore at least what one more MINER does (no rover count)
            n = 0 if upgrade_pays(bot, u, lv, left) else 10 ** 6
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
    if REBUILD and not bot.my_rovers and bank < bot.cost(wanted_rover):
        # the cheapest class that still mines: STANDARD (also fights), else SCOUT
        wanted_rover = next((c for c in ("STANDARD", "SCOUT") if bank >= bot.cost(c)), wanted_rover)
    if DUEL_COMPOSITION and wanted_rover == "STANDARD":
        if bot.profile.label != "ARMY":
            if DUEL_COMPOSITION in ("economy", "both"):
                wanted_rover = "MINER"
        elif DUEL_COMPOSITION in ("army", "both") and not duel_ok(bot):
            wanted_rover = "MINER"
        elif DUEL_COMPOSITION == "army_home" and not duel_ok(bot) and not bot.intruders:
            wanted_rover = "MINER"        # defenders still come while enemies are at our vault
    if PIPELINE and wanted_rover == "MINER":       # V3 (E1): carriers for long trips
        miners = sum(r["cls"] == "MINER" for r in bot.my_rovers)
        carriers = sum(r["cls"] == "CARRIER" for r in bot.my_rovers)
        if miners and carriers < PIPE_RATIO * miners and trip_distance(bot) >= PIPE_DIST:
            wanted_rover = "CARRIER"
    scout = survey.want_scout(bot)      # V3 (C9): the survey SCOUT, once, outside the cycle
    if scout:
        wanted_rover = "SCOUT"
    # V2 (M5): a new rover must still find enough ore to pay for itself
    worth = (avail is None or not bot.my_rovers
             or avail / (len(bot.my_rovers) + 1) > bot.cost(wanted_rover) * (1 + SPAWN_MARGIN))
    if PAYBACK_SPAWN:
        timely = bot.turn < PAYBACK_FROM or not bot.my_rovers
        if not timely:
            gain, price = payback(bot, wanted_rover)
            timely = gain > price
            bot.gate_closed = not timely          # C5: the late guard follows the gate
            if not timely and not getattr(bot, "gate_logged", False):
                bot.gate_logged = True
                print(f"[turn {bot.turn}] payback gate closed for {wanted_rover}: expected {gain:.0f} < {price:.0f}",
                      file=sys.stderr, flush=True)
    else:
        timely = turns_left > 60
        bot.gate_closed = not timely
    if (
        not saving
        and worth
        and timely
        and bank >= bot.cost(wanted_rover)
        and len(bot.my_rovers) < bot.cfg["max_rovers"]
    ):
        commands.append(f"S {wanted_rover}")
        bank -= bot.cost(wanted_rover)
        if not REAL_SPAWNS and not scout:
            bot.spawned += 1
    return bank + reserve
