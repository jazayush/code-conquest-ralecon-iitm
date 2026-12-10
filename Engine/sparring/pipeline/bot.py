#!/usr/bin/env python3
"""Sparring bot "pipeline": a carrier economy (Ganga_Canal_Trading / Rodix style in the real games).

MINERs first, then CARRIERs: about 17 of each built per game (the real carrier bots built about 13 MINERs
and 18 CARRIERs). MINERs stay on the ore and hand their cargo to CARRIERs, which haul it home. A few
MINERs work the centre cluster from early on. A SCOUT explores and scans for mines. CARGO first, then
DRILL, ARMOR late. It does not hunt: its rovers flee enemy fighters. Calibrated against V1.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from sparlib import Base, run  # noqa: E402

MINERS = 20                  # MINERs to own in the end
OPENING_MINERS = 16          # MINERs first: while the ore is near, carriers add little
CARRIERS_PER_MINER = 1.2     # then carriers up to this many per miner
SCOUT_AFTER_MINERS = 6       # the SCOUT follows the first MINERs
STOP_TURNS_LEFT = 90
MAX_ROVERS = 40
# (upgrade, buy once we own at least this many rovers): CARGO first, then DRILL
UPGRADES = [("CARGO", 5), ("CARGO", 10), ("DRILL", 14), ("CARGO", 18), ("DRILL", 24), ("DRILL", 30)]
LATE_ARMOR_TURN = 170        # ARMOR late, when there is money to spare
FORWARD_AFTER_MINERS = 2     # MINERs built after this many go forward to the centre cluster...
FORWARD_MINERS = 3           # ...until this many are there (carriers haul for them)


class Pipeline(Base):
    def counts(self):
        c = {"STANDARD": 0, "MINER": 0, "CARRIER": 0, "SCOUT": 0}
        for r in self.mine_list:
            c[r.cls] += 1
        return c

    def next_upgrade(self):
        need = {}
        for u, at in UPGRADES:
            need[u] = need.get(u, 0) + 1
            if self.lv(u) < need[u]:
                return u, at
        return None

    def decide(self):
        n = len(self.mine_list)
        c = self.counts()
        self.spawned_scout = getattr(self, "spawned_scout", False)
        nu = self.next_upgrade()
        saving = False
        if nu and n >= nu[1]:
            if not self.upgrade(nu[0]):
                saving = True
        elif self.turn >= LATE_ARMOR_TURN and self.lv("ARMOR") < 2 and self.bank >= 900:
            self.upgrade("ARMOR")
        if not saving and n < MAX_ROVERS and self.turns_left > STOP_TURNS_LEFT:
            if not self.spawned_scout and c["MINER"] >= SCOUT_AFTER_MINERS:
                if self.spawn("SCOUT"):
                    self.spawned_scout = True
            elif c["MINER"] < OPENING_MINERS:
                self.spawn("MINER")
            elif c["CARRIER"] < CARRIERS_PER_MINER * c["MINER"]:
                self.spawn("CARRIER")
            elif c["MINER"] < MINERS:
                self.spawn("MINER")
        for r in self.mine_list:
            if r.c == self.home_c:
                self.leave_vault(r)
        danger = self.danger_cells(2)
        avoid = self.turret_cells()
        scouts = [r for r in self.mine_list if r.cls == "SCOUT"]
        self.process(scouts, lambda r: self.scout(r, scans_max=8, scan_every=15, reserve=60))
        miners = [r for r in self.mine_list if r.cls in ("MINER", "STANDARD")]
        carriers = [r for r in self.mine_list if r.cls == "CARRIER"]
        self.update_forward(miners)
        self.pipeline(miners, carriers, danger, flee_r=2, avoid=avoid, forward=self.forward)

    def update_forward(self, miners):
        """New MINERs past the first FORWARD_AFTER_MINERS go forward until FORWARD_MINERS are alive there."""
        if not hasattr(self, "forward"):
            self.forward, self.seen_miners = set(), set()
        alive = {r.id for r in miners}
        self.forward &= alive
        for r in sorted(miners, key=lambda r: r.id):
            if r.cls != "MINER" or r.id in self.seen_miners:
                continue
            self.seen_miners.add(r.id)
            if len(self.seen_miners) > FORWARD_AFTER_MINERS and len(self.forward) < FORWARD_MINERS:
                self.forward.add(r.id)


if __name__ == "__main__":
    run(Pipeline)
