"""Shared configuration constants for the Code Conquest bot."""

DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
UPGRADES = ["CARGO", "DRILL", "ARMOR", "WEAPON", "SENSOR"]

# Change this list to experiment with rover production order.
SPAWN_CYCLE = ["MINER", "MINER", "MINER", "STANDARD"]

# Upgrades in order: (upgrade, target level, buy once we own at least this many rovers).
UPGRADE_PLAN = [("CARGO", 1, 6), ("CARGO", 2, 12), ("CARGO", 3, 20),
                ("DRILL", 1, 30), ("DRILL", 2, 35), ("DRILL", 3, 38)]

# Danger avoidance (see details.md).
THREAT_RADIUS = 2    # ore within this distance of an enemy fighter (attack >= 20) is not chosen
FLEE_RADIUS = 2      # non-fighters move away when an enemy fighter is this close
DEATH_MEMORY = 20    # turns during which cells near a lost rover are avoided as ore targets
DEATH_RADIUS = 2

# Home defence.
HOME_ALERT = 2       # enemies within turret_range + HOME_ALERT of our vault call the STANDARDs home
RESPONDER_RANGE = 12 # STANDARDs within this walking distance of home respond

# Switches for experiments (see details.md).
HOME_FIGHT = True     # every class attacks enemies inside our turret range
HOME_NO_FLEE = True   # ... and does not flee from them
RESPONDERS = False    # STANDARDs near home converge on enemies at our vault
RESERVE_ALWAYS = False  # keep min_cost in the bank after turn 20 (False: only with <= 3 rovers)

# Portal guards: park a rover on each portal tile on our side so enemies cannot warp in.
PORTAL_GUARDS = False
MAX_GUARDS = 2
GUARD_MIN_ROVERS = 8   # start guarding once we own this many rovers
GUARD_CLASS = "STANDARD"

# Adapting to an aggressive opponent: after LOSS_ALERT rovers lost within LOSS_WINDOW turns.
ADAPT = True
LOSS_ALERT = 3
LOSS_WINDOW = 40
DEFENCE_CYCLE = ["STANDARD", "MINER"]
DEFENCE_UPGRADES = [("ARMOR", 1, 4), ("WEAPON", 1, 6)]

# Buy SENSOR 1 (every rover then senses the 8 cells around it) after this many mine hits (0 = never).
SENSOR_AFTER_HITS = 0
