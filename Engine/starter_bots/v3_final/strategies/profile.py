"""Opponent profile (V2, M2): is any opponent building an army, or only an economy?

Uses only what the game sends every turn: each opponent's upgrade levels, the enemy rovers we can
see, and our own rovers lost in combat (an enemy was in attack range at the start of the turn).

Label, with hysteresis:
  ARMY     enemy WEAPON >= 1 and (ARMY_GROUP+ fighters seen together, or ARMY_LOSSES+ combat losses
           within PROFILE_WINDOW turns); or enemy WEAPON >= 2; or ARMY_LOSSES_ANY+ combat losses
           within PROFILE_WINDOW turns, whatever its WEAPON (it kills our rovers anyway).
  ECONOMY  otherwise.
A new label must hold for LABEL_SWITCH_IN turns in a row to switch in, and the current label is kept
for at least LABEL_MIN_STAY turns. With several opponents, the most dangerous one sets the label.
"""
import sys

from config import PROFILE_WINDOW, ARMY_GROUP, ARMY_LOSSES, ARMY_LOSSES_ANY, LABEL_SWITCH_IN, LABEL_MIN_STAY
from config import EARLY_PROFILE, EARLY_STD, EARLY_STD_SHARE
from utils.pathfinding import distance


class Profile:
    def __init__(self):
        self.label = "ECONOMY"
        self.since = -10**6         # turn the current label switched in
        self.pending_since = None   # first turn of the current run where the raw label differs
        self.groups = {}            # owner -> turns when >= ARMY_GROUP of its fighters were seen at once
        self.losses = {}            # owner -> turns of our combat losses to it
        self.forward = {}           # owner -> turns one of its fighters was closer to our vault than to its own
        self.max_seen = {}          # owner -> {class: most seen at once}
        self.danger = None          # the opponent that sets the label (None: none is dangerous)
        self.std_groups = {}        # V3 (C10): owner -> turns a STANDARD-heavy group was in sight

    def update(self, bot, combat_losses):
        """combat_losses: owners of the enemies in range of each of our rovers lost this turn."""
        t = bot.turn
        keep = lambda turns: [x for x in turns if t - x <= PROFILE_WINDOW]
        fighters, count = {}, {}
        for e in bot.enemies:
            if e in bot.fighters:
                fighters.setdefault(e["owner"], []).append(e)
            c = count.setdefault(e["owner"], {})
            c[e["cls"]] = c.get(e["cls"], 0) + 1
        for owner, cnt in count.items():
            seen = self.max_seen.setdefault(owner, {})
            for c, n in cnt.items():
                seen[c] = max(seen.get(c, 0), n)
        if EARLY_PROFILE:
            for owner, cnt in count.items():
                std = cnt.get("STANDARD", 0)
                if std >= EARLY_STD and std >= EARLY_STD_SHARE * sum(cnt.values()):
                    self.std_groups.setdefault(owner, []).append(t)
        for owner, fs in fighters.items():
            if len(fs) >= ARMY_GROUP:
                self.groups.setdefault(owner, []).append(t)
            their = bot.vaults.get(owner)
            if their and any(distance((e["x"], e["y"]), bot.home) < distance((e["x"], e["y"]), their) for e in fs):
                self.forward.setdefault(owner, []).append(t)
        for owners in combat_losses:
            for owner in owners:
                self.losses.setdefault(owner, []).append(t)
        for d in (self.groups, self.losses, self.forward, self.std_groups):
            for k in list(d):
                d[k] = keep(d[k])

        # raw label from the most dangerous opponent
        best, best_key = None, None
        for p, info in bot.players.items():
            if p == bot.me or not info["alive"]:
                continue
            w = info["levels"]["WEAPON"]
            lost = len(self.losses.get(p, ()))
            army = (w >= 2 or (w >= 1 and (len(self.groups.get(p, ())) > 0 or lost >= ARMY_LOSSES))
                    or lost >= ARMY_LOSSES_ANY or len(self.std_groups.get(p, ())) > 0)
            key = (army, w, len(self.losses.get(p, ())), len(self.forward.get(p, ())))
            if army and (best_key is None or key > best_key):
                best, best_key = p, key
        raw = "ARMY" if best is not None else "ECONOMY"
        if best is not None:
            self.danger = best

        if raw == self.label:
            self.pending_since = None
        else:
            if self.pending_since is None:
                self.pending_since = t
            if t - self.pending_since + 1 >= LABEL_SWITCH_IN and t - self.since >= LABEL_MIN_STAY:
                self.label, self.since, self.pending_since = raw, t, None
                print(f"[turn {t}] profile: {raw} (opponent {self.danger})", file=sys.stderr, flush=True)
        if self.label == "ECONOMY":
            self.danger = None

    def enemy_level(self, bot, name):
        """Upgrade level of the dangerous opponent (or the highest among the living ones)."""
        if self.danger is not None and self.danger in bot.players:
            return bot.players[self.danger]["levels"][name]
        return max((info["levels"][name] for p, info in bot.players.items()
                    if p != bot.me and info["alive"]), default=0)
