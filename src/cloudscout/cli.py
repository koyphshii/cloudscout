from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .analytics import (
    analyze_operator,
    analyze_utility,
    build_anti_strat_report,
    format_dossier_markdown,
)
from .demo_data import build_synthetic_demo_dataset
from .grid_loader import load_grid_valorant_dataset, resolve_data_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="cloudscout",
        description="CloudScout VALORANT & Game Changers Tactical Scouting CLI",
    )
    parser.add_argument("--data-dir", type=str, default=None, help="Path to stl-hackathon-2026-grid-starter")
    parser.add_argument("--team", type=str, default="Cloud9", help="Team name to scout")
    parser.add_argument("--opponent", type=str, default=None, help="Optional opponent for anti-strat / self-scout")
    parser.add_argument("--map", dest="map_name", type=str, default=None, help="Map name (e.g. haven, lotus, ascent)")
    parser.add_argument("--side", type=str, default="all", choices=["all", "attacker", "defender"])
    parser.add_argument("--category", type=str, default="all", choices=["all", "placeable", "smoke", "recon", "flash", "damage"])
    parser.add_argument("--max-series", type=int, default=28, help="Max GRID series to stream")
    parser.add_argument("--demo", action="store_true", help="Force synthetic demo dataset")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument("--export-dossier", type=str, default=None, help="Write Markdown coach dossier to path")
    args = parser.parse_args()

    data_dir = None if args.demo else resolve_data_dir(args.data_dir)
    if data_dir:
        ds = load_grid_valorant_dataset(data_dir, max_series=args.max_series)
    else:
        ds = build_synthetic_demo_dataset()
        if args.team == "Cloud9":
            args.team = "Demo Squad Alpha"

    target_team = args.opponent or args.team
    available_maps = sorted({r.map_name for r in ds.rounds if r.team_name.lower() == target_team.lower()})
    map_name = args.map_name or (available_maps[0] if available_maps else "ascent")

    util = analyze_utility(ds, team=target_team, map_name=map_name, side=args.side, category=args.category)
    op = analyze_operator(ds, team=target_team, map_name=map_name, side=args.side)
    anti = build_anti_strat_report(ds, team=args.team, opponent=args.opponent, map_name=map_name)
    dossier = format_dossier_markdown(args.team, args.opponent, map_name, util, op, anti)

    if args.export_dossier:
        Path(args.export_dossier).write_text(dossier, encoding="utf-8")
        print(f"Exported coach dossier to {args.export_dossier}", file=sys.stderr)

    if args.json:
        print(json.dumps({"utility": util, "operator": op, "antistrat": anti}, indent=2))
    else:
        print(dossier)


if __name__ == "__main__":
    main()
