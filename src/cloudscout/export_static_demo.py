"""
Export a 100% synthetic standalone demo bundle for static GitHub Pages hosting.
Contains ZERO proprietary GRID match data (built strictly from demo_data.py).
"""

from __future__ import annotations

import json
from pathlib import Path

from .analytics import (
    analyze_operator,
    analyze_utility,
    build_anti_strat_report,
    format_dossier_markdown,
)
from .demo_data import build_synthetic_demo_dataset
from .server import build_meta_payload

ROOT_DIR = Path(__file__).resolve().parents[2]
OUT_FILE = ROOT_DIR / "web" / "demo_bundle.json"


def export_bundle(out_path: Path = OUT_FILE) -> Path:
    ds = build_synthetic_demo_dataset()
    meta = build_meta_payload(ds)

    teams = [t["name"] for t in meta["teams"]]
    maps = meta["maps"]
    sides = ["all", "defender", "attacker"]
    categories = ["all", "placeable", "smoke", "recon", "flash", "damage"]
    phases = ["all", "early", "mid", "late"]

    reports: dict[str, dict] = {}

    def make_key(team: str, opponent: str, map_name: str, side: str, category: str, phase: str) -> str:
        return f"{team}|{opponent}|{map_name}|{side}|{category}|{phase}"

    # Export full matrix for default all-category/all-phase across all team/opponent/map/side combos
    for team in teams:
        for opponent in ["none"] + [t for t in teams if t != team]:
            scout_target = opponent if opponent != "none" else team
            for m in maps:
                for side in sides:
                    for cat in categories:
                        for ph in phases:
                            # Keep bundle lean: store category/phase variations on side="all", plus all sides on cat="all"/ph="all"
                            if side != "all" and (cat != "all" or ph != "all"):
                                continue
                            if cat != "all" and ph != "all":
                                continue
                            util = analyze_utility(
                                ds,
                                team=scout_target,
                                map_name=m,
                                side=side,
                                category=cat,
                                phase=ph,
                            )
                            op = analyze_operator(ds, team=scout_target, map_name=m, side=side)
                            anti = build_anti_strat_report(
                                ds,
                                team=team,
                                opponent=opponent if opponent != "none" else None,
                                map_name=m,
                            )
                            dossier = format_dossier_markdown(
                                team,
                                opponent if opponent != "none" else None,
                                m,
                                util,
                                op,
                                anti,
                            )
                            reports[make_key(team, opponent, m, side, cat, ph)] = {
                                "filters": {
                                    "team": team,
                                    "opponent": opponent,
                                    "scouted_team": scout_target,
                                    "map": m,
                                    "side": side,
                                    "player": "all",
                                    "agent": "all",
                                    "category": cat,
                                    "phase": ph,
                                },
                                "utility": util,
                                "operator": op,
                                "antistrat": anti,
                                "dossier_markdown": dossier,
                            }

    bundle = {
        "mode": "synthetic_static_bundle",
        "meta": meta,
        "reports": reports,
    }
    out_path.write_text(json.dumps(bundle, separators=(",", ":")), encoding="utf-8")
    print(f"Exported {len(reports)} synthetic reports to {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")
    return out_path


if __name__ == "__main__":
    export_bundle()
