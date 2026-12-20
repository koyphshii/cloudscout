import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from cloudscout.analytics import (
    analyze_operator,
    analyze_utility,
    build_anti_strat_report,
    format_dossier_markdown,
)
from cloudscout.demo_data import build_synthetic_demo_dataset
from cloudscout.grid_loader import _extract_supplement_pose, classify_ability, classify_economy
from cloudscout.map_zones import MAP_ZONES, get_map_zones, resolve_callout
from cloudscout.server import make_handler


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


def test_map_zones_normalization_and_callout_resolution():
    assert len(MAP_ZONES) >= 8
    for map_name, zones in MAP_ZONES.items():
        sites = [z for z in zones if z.kind == "site"]
        assert len(sites) >= 2, f"{map_name} missing sites"
        for z in zones:
            assert 0.0 <= z.nx <= 1.0
            assert 0.0 <= z.ny <= 1.0
    assert len(get_map_zones("haven")) == len(MAP_ZONES["haven"])
    assert resolve_callout("ascent", 0.27, 0.74, "North-West") == "A Site"
    assert resolve_callout("unknown_map", 0.5, 0.5, "Center-Mid") == "Center-Mid"


def test_spatial_bounds_and_histogram_conservation_across_all_maps():
    ds = build_synthetic_demo_dataset()
    for map_name in ("ascent", "haven", "lotus"):
        for team in ("Demo Squad Alpha", "Demo Squad Beta"):
            util = analyze_utility(ds, team=team, map_name=map_name)
            total = util["sample_size"]["casts"]
            assert total > 0
            assert sum(b["count"] for b in util["timing_histogram"]) == total
            tp = util["timing_phases"]
            assert tp["early_0_20s"] + tp["mid_20_55s"] + tp["late_55s_plus"] == total
            for cl in util["clusters"]:
                assert 0.0 <= cl["nx"] <= 1.0
                assert 0.0 <= cl["ny"] <= 1.0
                assert cl["count"] >= cl["rounds_seen"] >= 1


def test_operator_metrics_domain_invariants():
    ds = build_synthetic_demo_dataset()
    for map_name in ("ascent", "haven", "lotus"):
        for side in ("all", "defender", "attacker"):
            op = analyze_operator(ds, team="Demo Squad Beta", map_name=map_name, side=side)
            assert 0.0 <= op["op_buy_rate_full_buy_pct"] <= 100.0
            assert 0.0 <= op["op_round_win_rate_pct"] <= 100.0
            assert 0.0 <= op["no_op_full_buy_win_rate_pct"] <= 100.0
            assert 0.0 <= op["op_opening_duel"]["win_rate_pct"] <= 100.0
            assert op["sample_size"]["op_rounds"] <= op["sample_size"]["full_buy_rounds"]
            for sl in op["sightlines"]:
                assert 0.0 <= sl["kx"] <= 1.0 and 0.0 <= sl["ky"] <= 1.0
                assert 0.0 <= sl["vx"] <= 1.0 and 0.0 <= sl["vy"] <= 1.0


def test_antistrat_callouts_structure_and_self_scout_symmetry():
    ds = build_synthetic_demo_dataset()
    anti = build_anti_strat_report(ds, team="Demo Squad Alpha", opponent="Demo Squad Beta", map_name="haven")
    assert len(anti["callouts"]) >= 2
    for c in anti["callouts"]:
        assert c["priority"] in ("HIGH", "MEDIUM", "LOW")
        assert len(c["title"]) > 5
        assert len(c["evidence"]) > 10
        assert len(c["counter_call"]) > 10
    self_only = build_anti_strat_report(ds, team="Demo Squad Alpha", opponent=None, map_name="haven")
    assert self_only["comparison"] is None
    assert self_only["scouted_team"] == "Demo Squad Alpha"


def test_http_server_endpoints_end_to_end():
    ds = build_synthetic_demo_dataset()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(ds))
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
            health = json.loads(r.read())
            assert health["ok"] is True
            assert health["service"] == "cloudscout"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=5) as r:
            meta = json.loads(r.read())
            assert len(meta["teams"]) == 2
            assert set(meta["maps"]) == {"ascent", "haven", "lotus"}

        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/scout?team=Demo+Squad+Alpha&opponent=Demo+Squad+Beta&map=ascent",
            timeout=5,
        ) as r:
            scout = json.loads(r.read())
            assert scout["filters"]["scouted_team"] == "Demo Squad Beta"
            assert len(scout["antistrat"]["callouts"]) >= 1
            assert "# CloudScout Match Prep Dossier" in scout["dossier_markdown"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_static_demo_bundle_exists_and_contains_no_grid_data():
    bundle_path = Path(__file__).resolve().parents[1] / "web" / "demo_bundle.json"
    assert bundle_path.is_file()
    data = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert data["mode"] == "synthetic_static_bundle"
    assert data["meta"]["source"] == "synthetic_demo"
    assert len(data["reports"]) >= 30
