# Code Conquest — Ralecon IITM

A team repository for developing, testing, and benchmarking a Code Conquest bot. The game engine, maps, starter bots, CLI package, and our modular Python bot are kept together so teammates can clone the repository and get started from one place.

## Repository layout

```text
code-conquest-ralecon-iitm/
├── Engine/
│   ├── engine/                  # C++ game-engine source
│   ├── maps/                    # Tournament map definitions
│   ├── starter_bots/
│   │   ├── cpp/                 # C++ reference bot
│   │   ├── python/              # Python reference bot
│   │   ├── v0_*/, v1_*/         # Saved steps of versions 0 and 1 (benchmark opponents)
│   │   ├── v1_final/            # Version 1
│   │   ├── v2_final/            # Version 2
│   │   ├── v3_final/            # Version 3, frozen (same code as mybot)
│   │   └── v3_dev/              # Version 3, copy for further development
│   ├── sparring/                # Test opponents: army, rush, pipeline, miner
│   ├── mybot/                   # Our team bot (version 3)
│   │   ├── bot.py               # Entry point, protocol and coordination
│   │   ├── bot.cmd              # Engine launcher (python3 bot.py)
│   │   ├── config.py            # Constants and feature flags
│   │   ├── README.md            # What version 3 does
│   │   ├── strategies/
│   │   │   ├── mining.py
│   │   │   ├── exploration.py
│   │   │   ├── combat.py
│   │   │   ├── economy.py
│   │   │   ├── profile.py
│   │   │   ├── survey.py
│   │   │   └── zones.py
│   │   └── utils/
│   │       └── pathfinding.py
│   ├── Makefile                 # Builds the game engine
│   └── play_map.py              # Map helper
├── tools/
│   ├── bench.py                 # Benchmark: a bot against many opponents on fixed random maps
│   ├── variant.py               # Copy of a bot with config.py values changed
│   ├── replay_report.py         # Replay metrics by opponent type
│   ├── timeline.py              # Average game timeline from bench replays
│   ├── code_conquest_cli-*.whl  # CLI installer
│   └── code-conquest-*.vsix     # Optional VS Code extension
├── .gitignore
└── README.md
```

## Requirements

The commands below are for Ubuntu/Debian Linux. On Windows, use WSL. You need:

- Python 3 and `venv`
- `pip`
- A C++17 compiler and Make (for building the engine)
- Git

Install system packages:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip build-essential
```

## 1. Clone and set up the project

```bash
git clone https://github.com/jazayush/code-conquest-ralecon-iitm.git
cd code-conquest-ralecon-iitm

python3 -m venv .venv
source .venv/bin/activate
```

Install the Code Conquest CLI wheel included in the repository:

```bash
pip install tools/code_conquest_cli-0.1.0-py3-none-any.whl
```

If the wheel filename changes, list the available package with:

```bash
ls tools/*.whl
```

Then use the exact filename shown.

## 2. Build the game engine

Build the engine from its directory:

```bash
cd Engine
make
cd ..
```

This creates `Engine/conquest`. The executable is generated locally and is intentionally ignored by Git; every teammate should build it on their own machine.

To rebuild from scratch:

```bash
cd Engine
make clean
make
cd ..
```

## 3. Check and benchmark our bot

Run these commands from the repository root with the virtual environment activated:

```bash
cq check Engine/mybot
cq bench Engine/mybot --vs cpp
cq bench Engine/mybot --vs python
```

- `cq check` runs validation games and reports bot errors, timeouts, and other engine warnings.
- `cq bench` runs multiple games with different seeds and seats and reports wins, losses, draws, win rate, and average score.

You can also see the CLI's available commands with:

```bash
cq --help
```

## 4. Run a match directly

The game engine can also be run directly. From the repository root:

```bash
cd Engine
./conquest starter_bots/python starter_bots/cpp
```

The engine writes replay data and logs under `Engine/`. Generated match files are local artifacts and are not intended to be committed.

For map-specific help:

```bash
python3 play_map.py --help
```

## 5. Benchmark against the sparring bots

`tools/bench.py` plays a bot against a set of opponents on 40 random maps of every tournament size,
each map from both seats (80 games per opponent). Every bot sees exactly the same maps, so two runs
can be compared game by game. Build the engine first, then run from the repository root:

```bash
python3 tools/bench.py run my_run --bot v3_dev --set dev     # 640 games, about 4 minutes
python3 tools/bench.py show my_run                           # summary by opponent and map shape
python3 tools/bench.py cmp run_a run_b                       # compare two runs
```

- **Opponents.** The default set is the 4 sparring bots in `Engine/sparring/` (army, rush, pipeline,
  miner), `v1_final`, `v2_final`, `cpp` and `python`. Pick others with `--opps a,b`.
- **Maps.** Use the `dev` set to choose between changes. Run the `hold` set only to confirm a change
  you have already kept.
- **Testing a setting.** `python3 tools/variant.py v3_dev NAME KEY=VALUE ...` writes a copy of the bot
  with `config.py` values changed to `results/v3/bots/NAME`. Bench it with `--bot results/v3/bots/NAME`.
- **Replays.** `python3 tools/replay_report.py results/v3/my_run` reports where points and rovers were
  lost, by opponent type. `tools/timeline.py` averages the game over time.
- **One run at a time.** Versions 1 to 3 stop planning paths after 150 ms in a turn, so heavy machine
  load moves the results by a game or two.
- Output goes to `results/v3/`, which is not committed.

## Bot versions

`Engine/mybot` runs **version 3** (December 2026). Each version is built on the one before, and each is
kept in `Engine/starter_bots/` as a benchmark opponent.

| Version | Folder | What it added |
|---|---|---|
| 1 | `v1_final` | Traffic resolution, mine memory, danger map, defence after losses (ADAPT) |
| 2 | `v2_final` | Opponent label (army or economy), spending only while ore is left, avoiding ore near enemy fighters, exploring for ore |
| 3 | `v3_final` | Builds a rover only while it can pay for itself, keeps workers out of enemy reach, carriers on long trips, portals as shortcuts (see `Engine/mybot/README.md`) |

Wins against the 4 sparring bots on the hold-out maps (of 320): version 1 145, version 2 195,
**version 3 244**. Head to head, version 3 wins 65 of 80 games against version 1 and 54 of 80 against
version 2, with 0 crashes and 0 timeouts.

The main weaknesses left are the late game against armies and one-to-one fights between STANDARDs.

## Our bot architecture

The bot entry point remains `Engine/mybot/bot.py`. It reads the game protocol, maintains shared game state, coordinates decisions, and prints commands. Strategy modules are imported by that entry point:

| File | Responsibility |
|---|---|
| `strategies/mining.py` | Mining, cargo handling, carriers and cargo hand-offs |
| `strategies/exploration.py` | Scout exploration and scanning |
| `strategies/combat.py` | Enemy targeting and attacks |
| `strategies/economy.py` | Rover spawning (payback check, carriers) and team upgrades |
| `strategies/profile.py` | Labels the opponent as army or economy |
| `strategies/survey.py`, `strategies/zones.py` | Early map survey and mining plan; tested and switched off |
| `utils/pathfinding.py` | Walking graph with portal shortcuts, BFS and weighted path search |
| `config.py` | Constants and feature flags, each commented with its tested result |
| `bot.py` | Protocol parsing, shared state, enemy threat map, strategy coordination, move resolution, output |

Keep these files in their existing relative locations. The bot imports the modules by package path, so moving individual files can break startup.

## Team contribution workflow

Work on a separate branch. Do not commit directly to `master`.

Create a branch for your task:

```bash
git switch master
git pull
git switch -c feature/mining-improvements
```

After making changes, test the bot:

```bash
cq check Engine/mybot
cq bench Engine/mybot --vs cpp
cq bench Engine/mybot --vs python
```

Commit and push your branch:

```bash
git add Engine/mybot/
git commit -m "Improve mining strategy"
git push -u origin feature/mining-improvements
```

Then open a Pull Request on GitHub targeting `master`. Explain what changed and include relevant checker/benchmark results. Merge after review and successful testing.

### Suggested areas of ownership

- Mining: `Engine/mybot/strategies/mining.py`
- Exploration: `Engine/mybot/strategies/exploration.py`
- Combat: `Engine/mybot/strategies/combat.py`
- Economy: `Engine/mybot/strategies/economy.py`
- Integration and final benchmarking: `Engine/mybot/bot.py`

Coordinate changes to shared files such as `bot.py`, `config.py`, and `utils/pathfinding.py` before editing them.

## Important bot protocol rule

The engine communicates with the bot through standard input and output. **Keep standard output reserved for game commands only.** Print debugging information to standard error, and flush command output as required by the protocol. Do not add interactive prompts or extra text to standard output.

## Files that should not be committed

The repository's `.gitignore` excludes local/generated files such as:

- Python bytecode and `__pycache__/`
- Virtual environments such as `.venv/`
- The locally compiled `Engine/conquest` binary
- Match logs, replay data, and generated engine state
- Benchmark output in `results/`, and the real competition replays in `Ralecon/`
- IDE-specific local settings

The engine source, Makefile, maps, starter bots, our bot source, and CLI installer are the shared project files.

## Troubleshooting

**`cq: command not found`**

Activate the virtual environment and install the wheel:

```bash
source .venv/bin/activate
pip install tools/code_conquest_cli-0.1.0-py3-none-any.whl
```

**`Engine/conquest: No such file or directory`**

Build the engine:

```bash
cd Engine && make
```

**Bot import errors**

Run the checks from the repository root and preserve the folder structure under `Engine/mybot/`. Make sure `strategies/__init__.py` and `utils/__init__.py` exist.

**Before submitting strategy changes**

Run `cq check` and benchmark against both reference bots. Compare results over the same opponent settings; a single match is not enough to judge a strategy change. For a strategy change, also run `tools/bench.py` on the dev maps against the current bot (section 5), and keep the change only if the gain holds on the hold-out maps.
