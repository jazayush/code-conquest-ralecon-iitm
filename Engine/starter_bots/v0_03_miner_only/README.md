# Code Conquest modular bot

## Structure

- `bot.py`: protocol handling, game state and main decision loop.
- `config.py`: shared constants.
- `strategies/economy.py`: spawning and upgrades.
- `strategies/combat.py`: attacks.
- `strategies/exploration.py`: scout scanning and exploration.
- `strategies/mining.py`: mining, carriers and cargo transfers.
- `utils/pathfinding.py`: shared distance and BFS movement helpers.

## Run locally

From this directory:

```bash
python3 bot.py
```

The competition runner should launch `bot.cmd` according to the competition's required layout.

## Important

All strategy modules are imported by `bot.py`. Keep them in the same `mybot` directory structure when testing or packaging the bot.

The first modular version is intended to preserve the original starter strategy. Benchmark it against the original before making strategic changes.
