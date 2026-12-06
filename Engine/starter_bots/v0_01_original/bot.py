#!/usr/bin/env python3
"""Code Conquest bot entry point.

The protocol, parsing, persistent game state and command output stay here.
Specialized decisions are delegated to strategies/ and movement to utils/.
"""

import sys

from config import DIRS, UPGRADES
from strategies import combat, economy, exploration, mining
from utils.pathfinding import bfs_step, distance, passable


def log(*args):
    """Write diagnostics to stderr; stdout is reserved for game commands."""
    print(*args, file=sys.stderr, flush=True)


def read_block():
    """Read lines until END. Return the lines before END."""
    lines = []
    for raw in sys.stdin:
        line = raw.strip()
        if line == "END":
            return lines
        lines.append(line)
    sys.exit(0)  # Engine closed stdin: game over.


class Bot:
    def __init__(self):
        iterator = iter(read_block())
        _, me, n_players, width, height, max_turns = next(iterator).split()

        self.me = int(me)
        self.P = int(n_players)
        self.W = int(width)
        self.H = int(height)
        self.max_turns = int(max_turns)

        self.cfg = {}
        for _ in range(int(next(iterator).split()[1])):
            key, value = next(iterator).split()
            self.cfg[key] = int(value)

        self.vaults = {}
        for _ in range(int(next(iterator).split()[1])):
            player, x, y = map(int, next(iterator).split())
            self.vaults[player] = (x, y)

        self.home = self.vaults[self.me]

        # Information remembered between turns.
        self.tile = {}
        self.ore = {}
        self.coins = {}
        self.portals = {}
        self.spawned = 0
        self.last_scan = -99

    def read_turn(self):
        """Parse the current TURN block and update the bot's world state."""
        iterator = iter(read_block())
        self.turn = int(next(iterator).split()[1])

        self.players = {}
        for _ in range(int(next(iterator).split()[1])):
            player, bank, alive, *levels = map(int, next(iterator).split())
            self.players[player] = {
                "bank": bank,
                "alive": alive,
                "levels": dict(zip(UPGRADES, levels)),
            }

        self.my_rovers, self.enemies = [], []
        for _ in range(int(next(iterator).split()[1])):
            rid, owner, x, y, hp, cargo, rover_class, stuck = next(iterator).split()
            rover = {
                "id": int(rid),
                "owner": int(owner),
                "x": int(x),
                "y": int(y),
                "hp": int(hp),
                "cargo": int(cargo),
                "cls": rover_class,
                "stuck": stuck == "1",
            }
            (self.my_rovers if rover["owner"] == self.me else self.enemies).append(rover)

        for _ in range(int(next(iterator).split()[1])):
            x, y, tile_type, ore_amount, coin_amount = next(iterator).split()
            position = (int(x), int(y))
            self.tile[position] = tile_type
            self.ore[position] = int(ore_amount)
            self.coins[position] = int(coin_amount)

        for _ in range(int(next(iterator).split()[1])):
            ax, ay, bx, by = map(int, next(iterator).split())
            self.portals[(ax, ay)] = (bx, by)
            self.portals[(bx, by)] = (ax, ay)

        for _ in range(int(next(iterator).split()[1])):
            log(f"[turn {self.turn}] engine warning: {next(iterator)}")

    # Shared game-state helpers used by all strategy modules.
    def level(self, name):
        return self.players[self.me]["levels"][name]

    def stat(self, rover_class, key):
        """Class multiplier in percent, or vision/sense bonus."""
        if rover_class == "STANDARD":
            return 100 if key in ("hp", "cargo", "mine", "attack") else 0
        return self.cfg[f"{rover_class.lower()}_{key}"]

    def cost(self, rover_class):
        if rover_class == "STANDARD":
            return self.cfg["spawn_cost"]
        return self.cfg[f"{rover_class.lower()}_cost"]

    def cargo_cap(self, rover):
        return (
            self.cfg["base_cargo"] + self.cfg["up_cargo"] * self.level("CARGO")
        ) * self.stat(rover["cls"], "cargo") // 100

    def passable(self, position, blocked):
        return passable(self, position, blocked)

    def bfs_step(self, start, is_goal, blocked):
        return bfs_step(self, start, is_goal, blocked)

    def distance(self, a, b):
        return distance(a, b)

    def decide(self):
        commands = []

        # Team-level production and upgrade decisions.
        bank_state = [economy.handle_team(self, commands)]

        claimed = {
            (rover["x"], rover["y"])
            for rover in self.my_rovers + self.enemies
        }
        self._claimed = claimed

        near_home = lambda cell: (
            distance(cell, self.home) <= self.cfg["deposit_range"]
        )

        # Only consider carriers that are not already two-thirds full.
        carriers = [
            rover for rover in self.my_rovers
            if rover["cls"] == "CARRIER"
            and rover["cargo"] < self.cargo_cap(rover) * 2 // 3
        ]

        def move(rover, goal):
            """Plan and reserve one movement action for this rover."""
            position = (rover["x"], rover["y"])

            if rover["stuck"]:
                return False

            direction = self.bfs_step(position, goal, claimed - {position})
            if direction is None:
                return False

            dx, dy = DIRS[direction]
            claimed.discard(position)
            claimed.add((position[0] + dx, position[1] + dy))
            commands.append(f"M {rover['id']} {direction}")
            return True

        for rover in self.my_rovers:
            position = (rover["x"], rover["y"])
            room = self.cargo_cap(rover) - rover["cargo"]

            # First priority: attack an in-range enemy with a STANDARD rover.
            if combat.handle(self, rover, commands):
                continue

            # Second priority: collect nearby dropped coins.
            coin_goal = lambda cell: (
                self.coins.get(cell, 0) > 0
                and (cell not in claimed or cell == position)
            )
            if (
                room > 0
                and any(
                    amount > 0 and distance(cell, position) <= 6
                    for cell, amount in self.coins.items()
                )
                and move(rover, coin_goal)
            ):
                continue

            # Specialized decisions.

            if exploration.handle(
                self, rover, commands, move, bank_state
            ):
                continue

            mining.handle(
                self, rover, commands, move, near_home, carriers
            )

        return commands


def main():
    bot = Bot()
    print("READY", flush=True)
    log(
        f"I am player {bot.me} of {bot.P}, "
        f"vault at {bot.home}, map {bot.W}x{bot.H}"
    )

    while True:
        bot.read_turn()
        try:
            commands = bot.decide()
        except Exception as error:
            # An empty turn is safer than crashing the bot process.
            log(f"[turn {bot.turn}] error: {error!r}")
            commands = []

        print(f"{bot.turn};" + ";".join(commands), flush=True)


if __name__ == "__main__":
    main()
