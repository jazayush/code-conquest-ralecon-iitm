"""Shared configuration constants for the Code Conquest bot."""

DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
UPGRADES = ["CARGO", "DRILL", "ARMOR", "WEAPON", "SENSOR"]

# Change this list to experiment with rover production order.
SPAWN_CYCLE = ["MINER", "CARRIER", "STANDARD", "MINER", "SCOUT", "STANDARD"]
