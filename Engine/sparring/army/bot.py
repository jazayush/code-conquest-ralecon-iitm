#!/usr/bin/env python3
"""Sparring bot "army": a mixed army (Bananasplash / modIITM / ExplorerX style in the real games).

About a third STANDARDs, 40% MINERs and 25% CARRIERs, plus one SCOUT. The economy is a MINER -> CARRIER
pipeline. Its STANDARDs mine until turn 150; then a little under half of them hunt: they escort its
miners (two in three) or patrol (one in three), and fight enemies that come within a few tiles, in the
middle and the near part of the opponent's third, never entering the opponent's turret range or the
part of its third nearest its vault. WEAPON 1 and ARMOR 1 come around turn 130, then level 2 around
turn 170 (the real armies averaged about level 2 at the end). Calibrated against V1.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from sparlib import Base, run  # noqa: E402

MIX = {"STANDARD": 0.32, "MINER": 0.43, "CARRIER": 0.25}
OPENING = ["MINER", "MINER", "CARRIER", "SCOUT", "MINER", "CARRIER"]
STOP_TURNS_LEFT = 60
HUNT_START = 150         # STANDARDs mine until this turn
HUNT_MIN = 3             # ... and until we own this many STANDARDs
HUNT_SHARE = 0.45        # share of the STANDARDs that hunt; the others mine
HUNT_RADIUS = 4
DEEPEST = 0.3            # hunters do not enter cells closer than this share of the way to the opponent's vault
RETREAT_HP = 0.3
# (upgrade, earliest turn, keep this much in the bank after buying)
UPGRADES = [("CARGO", 40, 0), ("DRILL", 70, 0), ("ARMOR", 125, 0), ("WEAPON", 130, 0),
            ("CARGO", 140, 100), ("WEAPON", 165, 100), ("ARMOR", 175, 100), ("DRILL", 190, 200)]


class Army(Base):
    def next_upgrade(self):
        need = {}
        for u, t, keep in UPGRADES:
            need[u] = need.get(u, 0) + 1
            if self.lv(u) < need[u]:
                return u, t, keep
        return None

    def decide(self):
        nu = self.next_upgrade()
        saving = False
        if nu and self.turn >= nu[1]:
            if not self.upgrade(nu[0], reserve=nu[2]):
                saving = self.bank < 1.5 * (self.up_cost(nu[0]) or 0) + nu[2]
        if not saving and self.turns_left > STOP_TURNS_LEFT:
            self.spawn_mix(MIX, OPENING)
        for r in self.mine_list:
            if r.c == self.home_c:
                self.leave_vault(r)
        danger = self.danger_cells(2)
        turret = self.turret_cells(1)
        if not hasattr(self, "deep"):
            # cells deep in the opponent's third (Manhattan share of the way from its vault < DEEPEST)
            self.deep = set()
            for c in range(self.N):
                dh = self.man(c, self.home_c)
                df = min(self.man(c, f) for f in self.foe_vault_cells)
                if dh + df and df / (dh + df) < DEEPEST:
                    self.deep.add(c)
        no_go = turret | self.deep
        stds = sorted((r for r in self.mine_list if r.cls == "STANDARD"), key=lambda r: r.id)
        hunting = self.turn >= HUNT_START and len(stds) >= HUNT_MIN
        n_hunt = max(HUNT_MIN, int(len(stds) * HUNT_SHARE + 0.5))
        workers = stds[n_hunt:] if hunting else stds     # the other STANDARDs keep mining
        stds = stds[:n_hunt] if hunting else []
        foe = min(self.foe_vault_cells, key=lambda c: self.man(c, self.home_c))
        fx, fy = self.xy(foe)
        cx, cy = self.centre
        # patrol points: the centre and two points from the centre toward the opponent's vault
        hx, hy = self.home
        patrols = [self.idx(int(cx + (fx - cx) * f), int(cy + (fy - cy) * f)) for f in (0.0, 0.25)]
        patrols.append(self.idx(int(cx + (hx - cx) * 0.25), int(cy + (hy - cy) * 0.25)))
        if hunting:
            # escorts: each STANDARD stays with one of our miners (or a patrol point) and fights what comes near
            guarded = sorted((r for r in self.mine_list if r.cls == "MINER"), key=lambda r: r.id)
            def post(r):
                if guarded and r.id % 3:
                    return guarded[(r.id // 3) % len(guarded)].c
                return patrols[r.id % len(patrols)]
            self.process(stds, lambda r: self.hunt(r, allowed=no_go, radius=HUNT_RADIUS,
                                                   patrol=post(r), retreat_hp=RETREAT_HP))
        scouts = [r for r in self.mine_list if r.cls == "SCOUT"]
        self.process(scouts, lambda r: self.scout(r, scans_max=3, scan_every=30, reserve=150))
        miners = [r for r in self.mine_list if r.cls == "MINER"] + workers
        carriers = [r for r in self.mine_list if r.cls == "CARRIER"]
        self.pipeline(miners, carriers, danger, flee_r=2, avoid=turret)


if __name__ == "__main__":
    run(Army)
