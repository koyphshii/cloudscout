"""
100% synthetic fallback dataset for offline demos when STL_DATA_DIR is not mounted.
Contains ZERO proprietary GRID match data.
"""

from __future__ import annotations

import random

from .grid_loader import classify_ability, classify_economy
from .models import KillRecord, LoadedDataset, MapBounds, RoundSnapshot, UtilityCast


def build_synthetic_demo_dataset() -> LoadedDataset:
    rng = random.Random(2026)
    bounds = {
        "ascent": MapBounds("ascent", -4800.0, -5600.0, 7400.0, 5200.0),
        "lotus": MapBounds("lotus", -1200.0, -5200.0, 9800.0, 5600.0),
        "haven": MapBounds("haven", -4400.0, -5400.0, 7600.0, 5400.0),
    }

    teams = [
        {"team_id": "demo-1", "name": "Demo Squad Alpha"},
        {"team_id": "demo-2", "name": "Demo Squad Beta"},
    ]
    rosters = {
        "Demo Squad Alpha": [
            ("p1", "SniperA", "jett", ["cloudburst", "updraft"]),
            ("p2", "AnchorA", "killjoy", ["turret", "alarmbot", "nanoswarm"]),
            ("p3", "SmokeA", "omen", ["dark-cover", "paranoia"]),
            ("p4", "InfoA", "sova", ["recon-bolt", "owl-drone", "shock-bolt"]),
        ],
        "Demo Squad Beta": [
            ("p5", "SniperB", "chamber", ["trademark", "rendezvous"]),
            ("p6", "AnchorB", "cypher", ["trapwire", "cyber-cage", "spycam"]),
            ("p7", "SmokeB", "viper", ["toxic-screen", "poison-cloud", "snake-bite"]),
            ("p8", "InfoB", "fade", ["haunt", "prowler", "seize"]),
        ],
    }

    ds = LoadedDataset(
        source="synthetic_demo",
        data_dir="synthetic-demo",
        series_loaded=2,
        games_loaded=3,
        map_bounds=bounds,
        teams=teams,
    )

    for m_idx, (mname, mb) in enumerate(bounds.items()):
        gid = f"demo-game-{m_idx + 1}"
        # Synthetic hotspots
        hotspots = [
            (mb.min_x + (mb.max_x - mb.min_x) * 0.24, mb.min_y + (mb.max_y - mb.min_y) * 0.72),
            (mb.min_x + (mb.max_x - mb.min_x) * 0.76, mb.min_y + (mb.max_y - mb.min_y) * 0.68),
            (mb.min_x + (mb.max_x - mb.min_x) * 0.50, mb.min_y + (mb.max_y - mb.min_y) * 0.48),
        ]
        for rnum in range(1, 21):
            for t_idx, t in enumerate(teams):
                tname = t["name"]
                tid = t["team_id"]
                side = "defender" if (rnum <= 12) == (t_idx == 0) else "attacker"
                loadout = 3800 if rnum in (1, 13) else rng.choice([7500, 14000, 21500, 23000, 24500])
                econ = classify_economy(rnum, loadout)
                has_op = econ == "full-buy" and (
                    (side == "defender" and rng.random() < 0.55) or (side == "attacker" and rng.random() < 0.25)
                )
                sniper_name = rosters[tname][0][1]
                won = rng.random() < (0.64 if has_op else 0.48)
                ds.rounds.append(
                    RoundSnapshot(
                        series_id="demo-series",
                        game_id=gid,
                        map_name=mname,
                        round_num=rnum,
                        team_id=tid,
                        team_name=tname,
                        side=side,
                        won=won,
                        win_type="opponentEliminated" if won else "",
                        team_loadout_value=loadout,
                        econ_tier=econ,
                        operator_players=[sniper_name] if has_op else [],
                        sniper_players=[sniper_name] if has_op else [],
                    )
                )

                for pid, pname, agent, abils in rosters[tname]:
                    ab = rng.choice(abils)
                    hx, hy = rng.choice(hotspots)
                    ds.casts.append(
                        UtilityCast(
                            series_id="demo-series",
                            game_id=gid,
                            map_name=mname,
                            round_num=rnum,
                            round_elapsed_s=round(rng.uniform(3.0, 62.0), 1),
                            team_id=tid,
                            team_name=tname,
                            side=side,
                            player_id=pid,
                            player_name=pname,
                            agent=agent,
                            ability=ab,
                            category=classify_ability(ab),
                            slot="ABILITY_1",
                            x=hx + rng.gauss(0, 420),
                            y=hy + rng.gauss(0, 420),
                            z=120.0,
                            view_x=rng.uniform(-1, 1),
                            view_y=rng.uniform(-1, 1),
                            quality="ok",
                        )
                    )

                if has_op and rng.random() < 0.72:
                    hx, hy = hotspots[0 if t_idx == 0 else 1]
                    ds.kills.append(
                        KillRecord(
                            series_id="demo-series",
                            game_id=gid,
                            map_name=mname,
                            round_num=rnum,
                            round_elapsed_s=round(rng.uniform(8.0, 38.0), 1),
                            killer_id=rosters[tname][0][0],
                            killer_name=sniper_name,
                            killer_team_id=tid,
                            killer_team_name=tname,
                            killer_side=side,
                            killer_x=hx + rng.gauss(0, 220),
                            killer_y=hy + rng.gauss(0, 220),
                            victim_id="v1",
                            victim_name="EntryPlayer",
                            victim_team_id="demo-2" if t_idx == 0 else "demo-1",
                            victim_x=hotspots[2][0] + rng.gauss(0, 400),
                            victim_y=hotspots[2][1] + rng.gauss(0, 400),
                            weapon="operator",
                            first_kill=rng.random() < 0.62,
                        )
                    )
    return ds
