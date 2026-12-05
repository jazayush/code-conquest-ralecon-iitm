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
│   │   └── python/              # Python reference bot
│   ├── mybot/                   # Our team bot
│   │   ├── bot.py               # Entry point, protocol and coordination
│   │   ├── bot.cmd              # Engine launcher (python3 bot.py)
│   │   ├── config.py            # Shared constants
│   │   ├── strategies/
│   │   │   ├── mining.py
│   │   │   ├── exploration.py
│   │   │   ├── combat.py
│   │   │   └── economy.py
│   │   └── utils/
│   │       └── pathfinding.py
│   ├── Makefile                 # Builds the game engine
│   └── play_map.py              # Map helper
├── tools/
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

## Our bot architecture

The bot entry point remains `Engine/mybot/bot.py`. It reads the game protocol, maintains shared game state, coordinates decisions, and prints commands. Strategy modules are imported by that entry point:

| File | Responsibility |
|---|---|
| `strategies/mining.py` | Mining, cargo handling, and carrier behaviour |
| `strategies/exploration.py` | Scout exploration and scanning |
| `strategies/combat.py` | Enemy targeting and attacks |
| `strategies/economy.py` | Rover spawning and team upgrades |
| `utils/pathfinding.py` | Shared distance and BFS movement helpers |
| `config.py` | Directions, upgrades, and strategy constants |
| `bot.py` | Protocol parsing, shared state, strategy coordination, output |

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

Run `cq check` and benchmark against both reference bots. Compare results over the same opponent settings; a single match is not enough to judge a strategy change.
