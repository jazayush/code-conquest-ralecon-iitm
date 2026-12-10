#!/usr/bin/env python3
"""Sparring bot "rush": an all-in army (Aatakavala / aegis / victor_best_boy style in the real games).

Mostly STANDARDs, with early ARMOR and WEAPON up to level 3. It spends almost everything, hunts
everywhere (including next to the opponent's vault) and sends a STANDARD to stand on the opponent's
vault, which drains its bank and blocks its spawns.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from sparlib import Base, run  # noqa: E402

MIX = {"STANDARD": 0.60, "MINER": 0.25, "CARRIER": 0.15}
OPENING = ["MINER", "MINER", "CARRIER"]
STOP_TURNS_LEFT = 25
HUNT_START = 45
HUNT_MIN = 3
HUNT_RADIUS = 14
RAIDERS = 1              # STANDARDs that go and stand on the opponent's vault
RAID_MIN_HUNTERS = 5
# (upgrade, earliest turn): early ARMOR and WEAPON, up to 3
UPGRADES = [("ARMOR", 40), ("WEAPON", 50), ("CARGO", 60), ("WEAPON", 90), ("ARMOR", 100),
            ("WEAPON", 140), ("ARMOR", 150)]


class Rush(Base):
    def next_upgrade(self):
        need = {}
        for u, t in UPGRADES:
            need[u] = need.get(u, 0) + 1
            if self.lv(u) < need[u]:
                return u, t
        return None

    def decide(self):
        nu = self.next_upgrade()
        saving = False
        if nu and self.turn >= nu[1]:
            if not self.upgrade(nu[0]):
                saving = self.bank < 1.3 * (self.up_cost(nu[0]) or 0)
        if not saving and self.turns_left > STOP_TURNS_LEFT:
            self.spawn_mix(MIX, OPENING)
        for r in self.mine_list:
            if r.c == self.home_c:
                self.leave_vault(r)
        stds = sorted((r for r in self.mine_list if r.cls == "STANDARD"), key=lambda r: r.id)
        hunting = self.turn >= HUNT_START and len(stds) >= HUNT_MIN
        foe = min(self.foe_vault_cells, key=lambda c: self.man(c, self.home_c))
        if hunting:
            raiders = stds[:RAIDERS] if len(stds) >= RAID_MIN_HUNTERS else []
            for r in raiders:
                # fight if something is next to it, else go and stand on the opponent's vault
                if any(self.man(e.c, r.c) <= self.cfg["attack_range"] for e in self.enemies):
                    self.hunt(r)
                elif not self.raid(r):
                    self.hunt(r, patrol=foe)
            self.process([r for r in stds if r.id not in self.acted],
                         lambda r: self.hunt(r, radius=HUNT_RADIUS, patrol=foe, prefer_soft=True))
        danger = self.danger_cells(1)
        miners = [r for r in self.mine_list if r.cls == "MINER" or (r.cls == "STANDARD" and not hunting)]
        carriers = [r for r in self.mine_list if r.cls == "CARRIER"]
        self.pipeline(miners, carriers, danger, flee_r=1, avoid=self.turret_cells())


if __name__ == "__main__":
    run(Rush)
