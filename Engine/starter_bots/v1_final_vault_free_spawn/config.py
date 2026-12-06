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
HOME_ALERT = 2       # RESPONDERS only: enemies within turret_range + HOME_ALERT of our vault
RESPONDER_RANGE = 12 # RESPONDERS only: STANDARDs within this walking distance of home respond

# Switches. The "tested" notes give the result of turning each one on; details.md section 10 has the numbers.
HOME_FIGHT = True     # every class attacks enemies inside our turret range (kept: +8 wins in 80 vs raider)
HOME_NO_FLEE = True   # ... and does not flee from them
RESPONDERS = False    # STANDARDs near home converge on enemies at our vault (tested: -8 vs raider)
RESERVE_ALWAYS = False  # keep min_cost in the bank after turn 20 (tested: -13 vs sparring bots);
                        # False keeps it only with <= 3 rovers after turn 30

# Portal guards: park a rover on each portal tile on our side so enemies cannot warp in (tested: -5).
PORTAL_GUARDS = False
MAX_GUARDS = 2
GUARD_MIN_ROVERS = 8   # start guarding once we own this many rovers
GUARD_CLASS = "STANDARD"

# Adapting to an aggressive opponent (kept: the largest gain of version 1).
# "Under attack" = at least LOSS_ALERT of our rovers lost within the last LOSS_WINDOW turns.
# While under attack: spawn from DEFENCE_CYCLE and buy DEFENCE_UPGRADES before UPGRADE_PLAN.
ADAPT = True
LOSS_ALERT = 2
LOSS_WINDOW = 80
DEFENCE_CYCLE = ["STANDARD", "STANDARD", "MINER"]
DEFENCE_UPGRADES = [("ARMOR", 1, 4), ("WEAPON", 1, 6)]

# Buy SENSOR 1 (every rover then senses the 8 cells around it) after this many mine hits; 0 = never.
# (tested: fewer rovers lost, but lower scores and fewer wins, worst against economy bots)
SENSOR_AFTER_HITS = 0
