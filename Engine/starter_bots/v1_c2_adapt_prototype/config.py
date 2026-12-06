"""Shared configuration constants for the Code Conquest bot."""

DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
UPGRADES = ["CARGO", "DRILL", "ARMOR", "WEAPON", "SENSOR"]

# Change this list to experiment with rover production order.
SPAWN_CYCLE = ["MINER", "MINER", "MINER", "STANDARD"]

# Danger avoidance (see details.md).
THREAT_RADIUS = 2    # ore within this distance of an enemy fighter (attack >= 20) is not chosen
FLEE_RADIUS = 2      # non-fighters move away when an enemy fighter is this close
DEATH_MEMORY = 20    # turns during which cells near a lost rover are avoided as ore targets
DEATH_RADIUS = 2

# Home defence.
HOME_ALERT = 2       # enemies within turret_range + HOME_ALERT of our vault call the STANDARDs home
RESPONDER_RANGE = 12 # STANDARDs within this walking distance of home respond

# Adapting to an aggressive opponent: after LOSS_ALERT rovers lost within LOSS_WINDOW turns.
LOSS_ALERT = 3
LOSS_WINDOW = 40
DEFENCE_CYCLE = ["STANDARD", "MINER"]
DEFENCE_UPGRADES = [("ARMOR", 1, 4), ("WEAPON", 1, 6)]
