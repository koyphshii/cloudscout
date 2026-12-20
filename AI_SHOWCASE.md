# AI-Powered Workflow Story (CloudScout)

How JetBrains tooling and AI-assisted development accelerated building **CloudScout** for the Cloud9 x JetBrains Sky's The Limit 2026 Hackathon.

## 1. Schema-First Exploration Without Decompressing 160 GB
Instead of decompressing multi-gigabyte VALORANT match feeds or guessing field names, we started by reading the repository's `AGENTS.md` and `val-ability-supplements/README.md`, then streaming one Cloud9 series (`2748746`) in Python to verify exact runtime keys:
- `game.map.bounds` (`min.x/y`, `max.x/y`) for exact coordinate normalization
- `round-ended-freezetime` full-state `inventory.items` for true Operator/sniper buy tracking
- `player-killed-player` `stateDelta.round.weaponKills` + `firstKill` + killer/victim `(x, y)` coordinates for sightline vectors
- Real 2025/2026 pro meta ability IDs (`stars`, `nebula-dissipate`, `trapwire`, `spycam`, `arc-rose`, `razorvine`, `shear`, `sonic-sensor`)

Inspecting real feeds upfront caught two subtle bugs immediately: `nebula-dissipate` uses a single hyphen in GRID feeds, and Astra's `stars` is the #1 most frequent placeable ability in VCT Americas 2025 (`1,983` casts in 10 series).

## 2. Clean Architecture in PyCharm / JetBrains Workspace
We structured the repo as a typed Python package (`pyproject.toml`, `.idea/cloudscout.iml`, strict separation between `grid_loader.py`, `analytics.py`, `server.py`, and `web/`) with automated `pytest` tests verifying:
- `quality == "gap_exceeded"` handling (selecting the closest valid frame instead of cross-round interpolation)
- Economy tier classification (`pistol`, `eco`, `half-buy`, `full-buy`)
- End-to-end utility clustering, Operator profiling, self-scout deltas, and Markdown dossier generation

## 3. Automated Data-License Guardrails
To ensure zero accidental redistribution of proprietary GRID files, we kept `stl-hackathon-2026-grid-starter` strictly outside the repo via `STL_DATA_DIR`, built a synthetic offline `--demo` generator for standalone tests, and added an automated CI check in `.github/workflows/ci.yml` that fails if any `.zst`, `.jsonl`, `meta/`, or cache file is ever tracked by git.
