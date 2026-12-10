"""V3, Phase 4 (C11): mining plan - keep a reserve of ore near home for when the middle is dangerous or the
game is ending, and keep wounded miners near home.

Thirds come from each cell's share of the way between the vaults (walking distance, survey.setup): our
third below 1/3, the middle up to 2/3, theirs above.

- Opening: nothing changes until we own OPENING_MINERS MINERs and CARGO 1 (fast growth near home).
- Then the reserve is fixed once: the ore cells of our third nearest our vault, up to RESERVE_SHARE of the
  ore our third holds at that moment (as far as we know it).
- While it is safe the reserve is skipped, so the miners go further out (into the middle once our third
  outside the reserve is used up).
- The reserve opens while it is dangerous (the ARMY label, an enemy fighter in sight in the middle or our
  third, or a combat loss in the last DANGER_WINDOW turns) and in the end game (turns left <= 2 x the
  round trip to the reserve).
- WOUNDED_HP: a MINER or STANDARD at or below this share of its full HP mines only in our third (outside
  the reserve while it is held).
"""
from config import ZONE_PLAN, RESERVE_SHARE, OPENING_MINERS, DANGER_WINDOW, WOUNDED_HP
from strategies import survey


def update(bot):
    """Every turn, from _prepare (after the heat and the profile are updated)."""
    bot.reserve_open = True
    if not ZONE_PLAN:
        return
    if not bot.share:
        survey.setup(bot)
    share = bot.share
    if bot.reserve is None:
        miners = sum(r["cls"] == "MINER" for r in bot.my_rovers)
        if miners >= OPENING_MINERS and bot.level("CARGO") >= 1:
            own = sorted((c for c, o in bot.ore.items() if o > 0 and share.get(c, 1) < 1 / 3
                          and c in bot.home_dist), key=lambda c: bot.home_dist[c])
            total = sum(bot.ore[c] for c in own)
            res, acc = set(), 0
            for c in own:
                if acc >= RESERVE_SHARE * total:
                    break
                res.add(c)
                acc += bot.ore[c]
            bot.reserve = res
            bot.log_once("reserve", f"[turn {bot.turn}] reserve: {len(res)} cells, {acc} ore of {total} in our third")
        return                 # no reserve yet: nothing is held back
    # danger signs
    danger = bot.profile.label == "ARMY"
    if not danger:
        danger = any(share.get((e["x"], e["y"]), 1) <= 2 / 3 for e in bot.fighters)
    if not danger:
        danger = any(h[4] for h in bot.econ_hist if bot.turn - h[0] < DANGER_WINDOW)
    # end game: the round trip to the reserve, twice
    left = [c for c in bot.reserve if bot.ore.get(c, 0) > 0]
    if not left:
        return
    d = sum(bot.home_dist.get(c, 0) for c in left) / len(left)
    cap = (bot.cfg["base_cargo"] + bot.cfg["up_cargo"] * bot.level("CARGO")) * bot.stat("MINER", "cargo") // 100
    rate = (bot.cfg["base_mine"] + bot.cfg["up_mine"] * bot.level("DRILL")) * bot.stat("MINER", "mine") // 100
    cycle = cap / max(1, rate) + 2 * d + 2
    end = bot.turns_left <= 2 * cycle
    bot.reserve_open = danger or end
    if bot.reserve_open:
        bot.log_once("reserve_open", f"[turn {bot.turn}] reserve opens ({'danger' if danger else 'end game'})")


def allowed(bot, rover):
    """(filter on ore cells, reserve hold) for this rover, or None for no restriction. With the reserve held
    the rover explores before it falls back to any ore; a wounded rover falls back at once."""
    if not ZONE_PLAN or not bot.share:
        return None
    if WOUNDED_HP and rover["cls"] in ("MINER", "STANDARD"):
        full = (bot.cfg["base_hp"] + bot.cfg["up_hp"] * bot.level("ARMOR")) * bot.stat(rover["cls"], "hp") // 100
        if rover["hp"] <= WOUNDED_HP * full:
            share = bot.share
            if bot.reserve and not bot.reserve_open:      # the reserve is not theirs to empty early
                res = bot.reserve
                return (lambda c: share.get(c, 1) < 1 / 3 and c not in res), True
            return (lambda c: share.get(c, 1) < 1 / 3), False
    if bot.reserve and not bot.reserve_open:
        res = bot.reserve
        return (lambda c: c not in res), True
    return None
