from cloudscout.analytics import (
    analyze_operator,
    analyze_utility,
    build_anti_strat_report,
    format_dossier_markdown,
)
from cloudscout.demo_data import build_synthetic_demo_dataset
from cloudscout.grid_loader import _extract_supplement_pose, classify_ability, classify_economy


def test_ability_and_economy_classification():
    assert classify_ability("trapwire") == "placeable"
    assert classify_ability("stars") == "placeable"
    assert classify_ability("turret") == "placeable"
    assert classify_ability("dark-cover") == "smoke"
    assert classify_ability("nebula-dissipate") == "smoke"
    assert classify_ability("recon-bolt") == "recon"
    assert classify_ability("flashpoint") == "flash"

    assert classify_economy(1, 3500) == "pistol"
    assert classify_economy(13, 3500) == "pistol"
    assert classify_economy(4, 22000) == "full-buy"
    assert classify_economy(5, 13000) == "half-buy"
    assert classify_economy(2, 6000) == "eco"


def test_gap_exceeded_uses_closest_frame_not_interpolated():
    rec = {
        "quality": "gap_exceeded",
        "interpolated": {"position": {"x": 9999, "y": 9999, "z": 0}, "view": {"x": 0, "y": 0}},
        "frame_before": {
            "offset_ms": -60,
            "position": {"x": 100.0, "y": 200.0, "z": 10.0},
            "view": {"x": 1.0, "y": 0.0, "z": 0.0},
        },
        "frame_after": {
            "offset_ms": 14000,
            "position": {"x": 5000.0, "y": 5000.0, "z": 0.0},
            "view": {"x": 0.0, "y": 1.0, "z": 0.0},
        },
    }
    pose = _extract_supplement_pose(rec)
    assert pose is not None
    assert pose[0] == 100.0
    assert pose[1] == 200.0


def test_utility_operator_and_antistrat_pipeline():
    ds = build_synthetic_demo_dataset()
    util = analyze_utility(ds, team="Demo Squad Alpha", map_name="ascent", category="placeable")
    assert util["sample_size"]["casts"] > 0
    assert util["sample_size"]["rounds"] > 0
    assert len(util["clusters"]) > 0
    assert "sector" in util["clusters"][0]
    assert len(util["map_zones"]) >= 5
    assert len(util["timing_histogram"]) == 5
    assert sum(b["count"] for b in util["timing_histogram"]) == util["sample_size"]["casts"]

    op = analyze_operator(ds, team="Demo Squad Alpha", map_name="ascent")
    assert op["sample_size"]["total_rounds"] == 20
    assert op["sample_size"]["op_rounds"] > 0
    assert len(op["players"]) >= 1

    anti = build_anti_strat_report(
        ds,
        team="Demo Squad Alpha",
        opponent="Demo Squad Beta",
        map_name="ascent",
    )
    assert anti["scouted_team"] == "Demo Squad Beta"
    assert len(anti["callouts"]) >= 1
    assert anti["comparison"] is not None
    assert anti["comparison"]["self_team"] == "Demo Squad Alpha"

    md = format_dossier_markdown("Demo Squad Alpha", "Demo Squad Beta", "ascent", util, op, anti)
    assert "# CloudScout Match Prep Dossier" in md
    assert "Evidence-Backed Anti-Strat Counter-Calls" in md
