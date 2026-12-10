# Code Conquest bot (V3)

This is V3, installed on 9 December 2026. The same code is frozen in `Engine/starter_bots/v3_final`,
and development continues in `Engine/starter_bots/v3_dev`. The root `README.md` has the results and
explains how to benchmark a change.

## What it is

V3 is V2 plus four kept changes. Each sits behind a flag in `config.py`, and the flags of the changes
tested and dropped are off.

- **C2: build a rover only while it can pay for itself.** `PAYBACK_SPAWN` decides from the measured
  income per rover and the risk of being killed.
- **C4: keep workers out of enemy fighters' reach.** Under `FLEE_THREAT`:
  - paths avoid cells a fighter can reach next turn;
  - the flee is one safe step, heading home only from fighters.
- **E1: carriers on long trips.** With `PIPELINE`, CARRIERs are built while the average trip home is 8 or
  more steps, up to one CARRIER for every 2 MINERs. MINERs hand their loads over.
- **E2: portals as shortcuts.** With `USE_PORTALS`, one empty STANDARD learns each portal pair on our
  side by travelling through it. Paths then use the pairs.

## Structure

- `bot.py`: the protocol, game state, threat map (C4), the turn's decisions, move resolution and portal
  learning (E2).
- `config.py`: every constant and flag, with test results in the comments.
- `strategies/economy.py`: spawning (C2's payback gate, E1's carriers) and upgrades.
- `strategies/combat.py`: attacks.
- `strategies/mining.py`: mining, carriers and cargo transfers.
- `strategies/profile.py`: the opponent label (ECONOMY or ARMY).
- `strategies/exploration.py`: SCOUT exploration (not built by default).
- `strategies/survey.py`, `strategies/zones.py`: the survey (C9, C10) and the mining plan (C11). Both are
  dropped, so their flags are off.
- `utils/pathfinding.py`: walking graph (with portal edges), BFS and weighted path search.

## Run locally

From this directory:

```bash
python3 bot.py
```

The competition runner launches `bot.cmd`. Keep the whole directory together: `bot.py` imports every
module.
