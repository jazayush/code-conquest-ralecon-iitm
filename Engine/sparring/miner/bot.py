#!/usr/bin/env python3
"""Sparring bot "miner": a pure-miner economy (MatchaDas / Pot8oes style in the real games).

MINERs only, buying DRILL and CARGO alternately, it stops building at about 27-38 rovers and never
fights: its rovers flee enemy fighters and stay out of enemy turret range.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from sparlib import Base, run  # noqa: E402

MAX_ROVERS = 32          # stops building here (real pure-miner bots: about 27-38)
STOP_TURNS_LEFT = 110    # no spawns in the last turns (real pure-miner bots stop building about t127-166)
# (upgrade, buy once we own at least this many rovers): DRILL and CARGO alternately
UPGRADES = [("CARGO", 5), ("DRILL", 8), ("CARGO", 12), ("DRILL", 16), ("CARGO", 20), ("DRILL", 24)]


class Miner(Base):
    def decide(self):
        n = len(self.mine_list)
        for u, at in UPGRADES:
            if self.up_cost(u) is not None and self.lv(u) < sum(1 for uu, _ in UPGRADES[:UPGRADES.index((u, at)) + 1] if uu == u):
                if n >= at:
                    self.upgrade(u)
                    break   # save up for it before spawning more
                break
        else:
            pass
        if not self.cmds and n < MAX_ROVERS and self.turns_left > STOP_TURNS_LEFT:
            self.spawn("MINER")
        for r in self.mine_list:
            if r.c == self.home_c:
                self.leave_vault(r)
        danger = self.danger_cells(2)
        avoid = self.turret_cells()
        self.process(sorted(self.mine_list, key=lambda r: self.home_dist[r.c]),
                     lambda r: self.mine_walk(r, danger, 2, avoid))


if __name__ == "__main__":
    run(Miner)
