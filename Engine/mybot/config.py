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

# ---- V3, Phase 1. Each change sits behind a flag, with its tested result in the comments.
# C8: the spawn cycle advances only when a new rover of ours appears (a spawn can fail, e.g. on an
# occupied vault tile), not when the spawn command is sent.
REAL_SPAWNS = False
# C2: payback spawn gate, in place of "no spawns in the last 60 turns". A rover of class c is built only if
#   rate x T x PAYBACK_MARGINAL > cost_c x (1 + p_kill x bounty_pct / 100)
# rate: ore our MINERs and STANDARDs brought in per rover-turn over the last RATE_WINDOW turns (bank change
# plus confirmed spending); T: turns left after the first trip; p_kill: our combat losses per rover-turn
# over the last HAZARD_WINDOW turns, times T, capped at 1.
PAYBACK_SPAWN = True        # kept in Phase 1
PAYBACK_MARGINAL = 1.5      # tuned on the dev set: 0.5 -8, 0.7 +5, 0.9 +5, 1.2 +8, 1.5 +12, 2.0 +7
RATE_WINDOW = 30
HAZARD_WINDOW = 50
PAYBACK_FROM = 50       # the gate applies from this turn on (earlier, every rover pays for itself)
# C3: composition by threat. "economy": under the ECONOMY label build MINERs only. "army": under ARMY,
# STANDARDs only while ours needs no more hits to kill theirs than theirs needs to kill ours (at the
# current levels). "both": the two together (the plan as written). "army_home": like "army", but STANDARDs
# are still built while enemies are near our vault (bot.intruders), where the turret helps. False: off.
# Dropped twice: Phase 1 -35 / -19 / -12; retried on top of C4 in Phase 2: "both" -50, "army" -6, "army_home" -2.
DUEL_COMPOSITION = False
# C6: a reserve that survives raids. With 1-3 rovers (after turn 30), or after RAID_FAST_LOSSES combat
# losses within RAID_LOSS_WINDOW turns, keep min_cost + raid_rate x max(2, enemies near our vault).
# With no rovers left this reserve does not apply. RAID_FAST_LOSSES = 999: no loss trigger.
RAID_RESERVE = False
RAID_FAST_LOSSES = 3
RAID_LOSS_WINDOW = 20
# C6, part 2: with no rovers left keep no reserve at all (V2 kept 70, which blocked the rebuild while a
# raider drained the bank), and if the planned class is too dear build a STANDARD, else a SCOUT.
REBUILD = False

# ---- V3, Phase 2.
# C4: keep non-fighters (every class but STANDARD) out of reach of enemy fighters. Uses fdist, the walking
# distance from the nearest visible enemy fighter outside our turret zone (attacks use start-of-turn
# positions, so a rover that ends its move within 2 of a fighter can be hit next turn).
#  - every move of a non-fighter pays NEAR_COST extra to enter a cell with fdist <= 2, and OIL_COST to
#    enter oil with fdist <= OIL_NEAR (entering oil costs the next turn's move);
#  - the flee is one step chosen among the neighbours: safe next turn first (fdist >= 3, an oil cell
#    counting one less), then (FLEE_HOME) closer to home, then further from the fighters;
#  - dropped coins within 2 of a fighter are not collected;
#  - FLEE_WOUNDED: also flee at fdist 3 when the fighters within 3 could kill the rover within 2 turns.
FLEE_THREAT = True     # kept in Phase 2
FLEE_HOME = "fighters"  # True, False, or "fighters" (only when a fighter, not a weak enemy, is the threat)
FLEE_WEAK = True       # also flee enemies that are not fighters (MINERs etc.) when adjacent, as V2 did
FLEE_WOUNDED = True
NEAR_COST = 6
OIL_COST = 0           # tested: 3 adds nothing (-5 / 0 / -5 against 0 in three pairings)
OIL_NEAR = 4
# C5: late-game guard. Active while the profile says ARMY and the spawn gate (C2) has closed:
#  - heat (cells where enemy fighters were seen lately) is marked LATE_HEAT_RADIUS around them, not HEAT_RADIUS;
#  - a rover carrying at least LATE_HOME_CARGO of its capacity goes home when heat is within 1 of it or a
#    fighter within LATE_FDIST of it, instead of finishing the load;
#  - LATE_ESCORT: STANDARDs only take ore within ESCORT_DIST of one of our MINERs, or within ESCORT_HOME
#    steps of home (falling back to any ore when there is none).
LATE_GUARD = False      # dropped in Phase 2: -11 sparring (army -10, v1 -9); heat alone -4, recall alone -7
LATE_HEAT_RADIUS = 2
LATE_HOME_CARGO = 0.3
LATE_FDIST = 4
LATE_ESCORT = False     # with LATE_GUARD: same -11
ESCORT_DIST = 4
ESCORT_HOME = 8
# C3 retry, alternative: STANDARDs that would lose a one-on-one duel (C3's test, at the visible levels) use
# C4's avoidance outside our turret zone: costly paths near fighters and the one-step flee at fdist <= 2.
# In contact they still fight (combat runs first). Needs FLEE_THREAT.
STD_AVOID = False       # dropped in Phase 2: -6 sparring (army -5)

# ---- V3, Phase 3 (strategies/survey.py).
# C9: survey. "none" (V2), "scout" (one SCOUT right after the first MINER: it visits the uncovered ore,
# then the unknown cells, in the part of the map with share <= SURVEY_SHARE, where share = d_own / (d_own +
# d_their) in walking distance), "scan" (a MINER about to mine an uncovered cell scans once, keeping
# SCAN_KEEP in the bank, from turn SCAN_FROM), or "both".
SURVEY = "none"
SURVEY_AFTER = 1        # the survey SCOUT comes once we own this many MINERs
SURVEY_SHARE = 0.6
SCAN_KEEP = 100
SCAN_FROM = 20
# C9: mirror mines, rock, oil and portals seen anywhere onto the unseen mirror images (the map is symmetric).
MIRROR = False
# C10: after the survey the SCOUT watches from a post at share WATCH_SHARE (out of reach: C4 flees for it).
WATCH = False
WATCH_SHARE = 0.6
# C10: an extra ARMY trigger from what we see at once: EARLY_STD or more enemy STANDARDs that are at least
# EARLY_STD_SHARE of the enemy rovers in sight (no WEAPON needed).
EARLY_PROFILE = False
EARLY_STD = 4
EARLY_STD_SHARE = 0.4

# ---- V3, Phase 4.
# C11: mining plan (strategies/zones.py). After the opening (OPENING_MINERS MINERs and CARGO 1) the ore of our
# third nearest our vault, up to RESERVE_SHARE of our third's ore, is held back while it is safe, and opens
# on danger (the ARMY label, an enemy fighter in sight outside their third, or a combat loss within
# DANGER_WINDOW turns) or in the end game (turns left <= 2 round trips). WOUNDED_HP: MINERs and STANDARDs at
# or below this share of full HP mine only in our third (0 = off).
ZONE_PLAN = False
RESERVE_SHARE = 0.4
OPENING_MINERS = 6
DANGER_WINDOW = 30
WOUNDED_HP = 0.5
RESERVE_SOFT = False    # the reserve is only a preference: with no other ore known, mine it rather than explore
# C7: CARGO/DRILL are bought when the extra ore they bring before the end, per ore spent, is at least what
# one more MINER returns per ore (C2's estimate), instead of waiting for a rover count.
UPGRADE_BY_PAYBACK = False
# C7: DRILL levels between the CARGO levels (CARGO 1, DRILL 1, CARGO 2, DRILL 2, CARGO 3, DRILL 3).
DRILL_INTERLEAVE = False

# ---- V3, Phase 5 (experiments).
# E1: carriers. While our miners' average trip home is at least PIPE_DIST steps, a planned MINER becomes a
# CARRIER as long as we own fewer than PIPE_RATIO CARRIERs per MINER. V2's carrier code does the rest
# (MINERs hand their load to an adjacent CARRIER with room; CARRIERs fetch loads and go home 2/3 full).
PIPELINE = True         # kept in Phase 5
PIPE_DIST = 8           # tuned on the dev set (6 and 8 tie with ratio 0.5)
PIPE_RATIO = 0.5        # tuned: 0.25 / 0.35 / 0.5 / 0.7
# E2: portals as shortcuts. Known portal pairs become edges in the walking graph (stepping onto one end
# comes out at the other), so paths, home distances and trips can use them.
USE_PORTALS = True      # kept in Phase 5
PORTAL_FROM = 20        # E2: from this turn one empty STANDARD tries each unknown portal end in our half
