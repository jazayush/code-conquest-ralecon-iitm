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
# While under attack: spawn from DEFENCE_CYCLE. V2 counts combat losses only, and the upgrades now follow
# the opponent profile (M2, below) instead of DEFENCE_UPGRADES.
ADAPT = True
LOSS_ALERT = 2
LOSS_WINDOW = 80
DEFENCE_CYCLE = ["STANDARD", "STANDARD", "MINER"]
DEFENCE_UPGRADES = [("ARMOR", 1, 4), ("WEAPON", 1, 6)]   # V1 only; not used by V2

# V2 / M2: opponent profile (strategies/profile.py) and the upgrade policy that follows it.
# While the label is ECONOMY no ARMOR/WEAPON is bought; under ARMY, ARMOR first, kept at least the
# enemy's WEAPON - 1, CARGO at least 1, and WEAPON only while killing an enemy STANDARD takes more than
# MAX_KILL_HITS hits and we own WEAPON_MIN_STANDARDS STANDARDs or more.
PROFILE_WINDOW = 60     # turns that fighter sightings and combat losses are remembered
ARMY_GROUP = 3          # fighters of one opponent seen at once
ARMY_LOSSES = 2         # our combat losses to one opponent within PROFILE_WINDOW
ARMY_LOSSES_ANY = 2     # ... that make it an ARMY even without WEAPON
LABEL_SWITCH_IN = 15    # a new label must hold this many turns in a row
LABEL_MIN_STAY = 40     # and then stays at least this long
MAX_KILL_HITS = 4
WEAPON_MIN_STANDARDS = 4
ARMOR_MIN_ROVERS = 4    # buy ARMY upgrades once we own this many rovers

# V2 / M5: spend only while ore is left (estimated from the ore seen, mirrored by the map's symmetry).
ORE_GATES = True
ORE_KNOWN_MIN = 0.6     # apply the gates once this share of the map's cells is known (directly or mirrored)
SPAWN_MARGIN = 0.25     # spawn while (ore left x our share) / (rovers + 1) > cost x (1 + margin)
UPGRADE_PAYBACK = 1.0   # buy CARGO/DRILL only if the extra ore before the end is at least cost x this

# V2 / M3: memory of enemy fighters ("heat") and safer mining.
HEAT_MEMORY = 30        # turns a cell stays hot after an enemy fighter was seen there
HEAT_RADIUS = 1         # ... on it or within this distance
HEAT_COST = 4           # extra path cost of a hot cell for non-fighters (expensive, never a wall)
HEAT_ARMY_ONLY = True   # heat is used only while the profile says ARMY
ARMY_OWN_HALF = False   # under ARMY, mine ore closer to our vault than to theirs first (tested: -2 realistic, -10 vs v1 with heat)

# V2 / M4: only take fights we can win. Outside our turret zone a STANDARD attacks only with a sure kill
# or when our side is FIGHT_RATIO times stronger (HP x attack within STRENGTH_RADIUS); otherwise it retreats.
PICK_FIGHTS = False   # tested: retreat in contact -31 realistic; before contact -4 (4p better); target order only +1
FIGHT_RATIO = 1.2
STRENGTH_RADIUS = 3

# V2 / X1: MINERs and STANDARDs with room and no reachable known ore explore the nearest unknown cells.
EXPLORE_FOR_ORE = True

# Buy SENSOR 1 (every rover then senses the 8 cells around it) after this many mine hits; 0 = never.
# (tested: fewer rovers lost, but lower scores and fewer wins, worst against economy bots)
SENSOR_AFTER_HITS = 0
