# CloudScout

Tactical utility placement, Operator economy/angle profiler, and evidence-backed anti-strat scouting platform for **VALORANT** and **VALORANT Game Changers** coaches (built for **Cloud9 x JetBrains: Sky's The Limit Hackathon 2026**, Category 1).

- **Live Tactical War-Room (standalone synthetic demo):** https://koyphshii.github.io/cloudscout/
- **Narrated HD Demo Video (spotlighted with subtitles):** https://koyphshii.github.io/cloudscout/demo.mp4

## Screenshots

![Streaming GRID engine and zero-leak CI verification](docs/screenshots/cs_slide_01_engine.png)
![2D VALORANT tactical map callouts, utility timing histogram, and placement clusters](docs/screenshots/cs_slide_02_map_clusters.png)
![Operator economy KPIs and gold first-kill sightlines](docs/screenshots/cs_slide_03_operator.png)
![Evidence-backed anti-strat counter-calls and 1-click coach dossier](docs/screenshots/cs_slide_04_antistrat.png)

## What it solves

Coaches prepping for VCT Americas or Game Changers matches need fast, visual, evidence-backed scouting answers without watching 10 hours of VODs or guessing from ungrounded chat responses:
- Where does an opponent's Sentinel/Controller anchor place recurring utility (`stars`, `trapwire`, `turret`, `alarmbot`, `cyber-cage`, `spycam`, `razorvine`, `shear`), what direction do they aim when casting, and in what timing window (`0-20s` / `20-55s` / `55s+`)?
- How often does the opponent buy an **Operator** on full buys by map and side, how much does it swing their round win rate vs rifle full buys, what is their opening duel FK/FD rate, and which exact sightlines produce their kills?
- How do our own tendencies (`Cloud9` / `Cloud9 GC`) compare side-by-side against an opponent, and what concrete counter-calls are backed by real sample counts (`n/N`)?

## Features

1. **Streaming GRID `.jsonl.zst` + Spatial Ability Supplement Engine (`src/cloudscout/grid_loader.py`)**
   - Streams official GRID VALORANT event feeds and `val-ability-supplements/*.jsonl.zst` directly from disk via `zstandard` (never decompressing the 160 GB corpus).
   - Joins `grid_event_id` accurately to `player-used-ability`, respects `session_valid` in `meta/games.csv`, and obeys the supplement `quality == "gap_exceeded"` rule (falling back to the closest movement frame instead of corrupted cross-round interpolation).
2. **2D Tactical Map Canvas (`web/app.js`)**
   - Toggleable layers for **Utility Placement Clusters** (proportional density bubbles), **Mean Cast Aim Vectors**, **Operator Kill Sightlines** (First Bloods highlighted in gold), and **Raw Cast Scatter** across a normalized 3x3 tactical sector grid with real map bounds.
   - Live filters for Team, Opponent (Self-Scout vs Anti-Strat), Map, Side, Utility Category (`Placeable / Sentinel`, `Smokes`, `Recon`, `Flash`, `Damage`), Timing Phase, Player, and Agent.
   - Explicit sample size badges (`n` casts / rounds / maps) on every single view.
3. **Evidence-Backed Anti-Strat Generator & 1-Click Coach Dossier Export (`src/cloudscout/analytics.py`)**
   - Produces prioritized counter-calls citing exact map sector, player, ability/weapon, timing window, and sample ratio (`n/N`), plus a 1-click Markdown Match Prep Dossier copy button and CLI exporter.

## How to run

Requires Python 3.10+ and `zstandard` (`pip install zstandard`).

### With official GRID hackathon data (recommended)

Clone `stl-hackathon-2026-grid-starter` **outside** this repository (never commit proprietary GRID files):

```bash
# Point CloudScout at your local clone of the GRID starter repo
export STL_DATA_DIR=/path/to/stl-hackathon-2026-grid-starter

# Start the Tactical War-Room web server on http://127.0.0.1:8080
PYTHONPATH=src python3 -m cloudscout.server
```

### Offline synthetic demo mode (zero GRID data needed)

```bash
PYTHONPATH=src python3 -m cloudscout.server --demo
```

### CLI & Tests

```bash
# Generate a Markdown scouting dossier for Cloud9 directly from the CLI
PYTHONPATH=src python3 -m cloudscout.cli --team "Cloud9" --map haven --data-dir "$STL_DATA_DIR"

# Run unit tests
PYTHONPATH=src pytest -v
```

## Data license compliance

No GRID `.zst`, `.jsonl`, `meta/*.csv`, or derived cache/database files are committed to this repository. `.gitignore` blocks all licensed data formats, `.cache/` is ignored, and `.github/workflows/ci.yml` enforces an automated leak check on every push.
