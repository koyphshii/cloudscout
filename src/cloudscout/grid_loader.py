from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import zstandard as zstd

from .models import KillRecord, LoadedDataset, MapBounds, RoundSnapshot, UtilityCast

# Categorize VALORANT abilities for coach filtering (especially Placeable Sentinel Utility!)
PLACEABLE_ABILITIES = {
    "stars",
    "trapwire",
    "cyber-cage",
    "spycam",
    "turret",
    "alarmbot",
    "nanoswarm",
    "trademark",
    "rendezvous",
    "barrier-orb",
    "gravnet",
    "sonic-sensor",
    "barrier-mesh",
    "shear",
    "arc-rose",
    "razorvine",
    "stealth-drone",
    "wingman",
    "boom-bot",
    "gatecrash",
    "fakeout",
    "stim-beacon",
}

SMOKE_ABILITIES = {
    "dark-cover",
    "sky-smoke",
    "toxic-screen",
    "poison-cloud",
    "nebula",
    "nebula-dissipate",
    "high-tide",
    "cove",
    "ruse",
    "cloudburst",
    "fast-lane",
    "blaze",
}

RECON_ABILITIES = {
    "recon-bolt",
    "owl-drone",
    "haunt",
    "prowler",
    "zero-point",
    "seek",
    "trailblazer",
    "guided-salvo",
    "neural-theft",
    "stealth-drone",
    "guided-light",
}

FLASH_ABILITIES = {
    "flash-drive",
    "flashpoint",
    "curveball",
    "blindside",
    "paranoia",
    "guiding-light",
    "leer",
    "dizzy",
    "nova-pulse",
    "arc-rose",
    "q-ball",
}

DAMAGE_ABILITIES = {
    "shock-bolt",
    "paint-shells",
    "snake-bite",
    "incendiary",
    "hot-hands",
    "aftershock",
    "frag-ment",
    "mosh-pit",
    "seize",
    "blast-pack",
    "guided-salvo",
}


def classify_ability(ability_id: str) -> str:
    a = (ability_id or "").strip().lower()
    if a in PLACEABLE_ABILITIES:
        return "placeable"
    if a in SMOKE_ABILITIES:
        return "smoke"
    if a in RECON_ABILITIES:
        return "recon"
    if a in FLASH_ABILITIES:
        return "flash"
    if a in DAMAGE_ABILITIES:
        return "damage"
    return "other"


def classify_economy(round_num: int, team_loadout_value: int) -> str:
    if round_num in (1, 13):
        return "pistol"
    if team_loadout_value >= 19_000:
        return "full-buy"
    if team_loadout_value >= 10_000:
        return "half-buy"
    return "eco"


def _parse_iso(ts: str) -> float:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def _extract_supplement_pose(rec: dict[str, Any]) -> tuple[float, float, float, float, float] | None:
    """
    Follow AGENTS.md / val-ability-supplements/README.md quality guidance:
    - If quality == 'gap_exceeded', do NOT use interpolated; pick frame with smaller |offset_ms|.
    - Otherwise prefer interpolated, falling back to closest available frame.
    """
    quality = str(rec.get("quality") or "")
    interp = rec.get("interpolated")
    fb = rec.get("frame_before")
    fa = rec.get("frame_after")

    chosen = None
    if quality != "gap_exceeded" and isinstance(interp, dict) and interp.get("position"):
        chosen = interp
    else:
        candidates = []
        if isinstance(fb, dict) and fb.get("position"):
            candidates.append((abs(float(fb.get("offset_ms", 99999))), fb))
        if isinstance(fa, dict) and fa.get("position"):
            candidates.append((abs(float(fa.get("offset_ms", 99999))), fa))
        if candidates:
            candidates.sort(key=lambda x: x[0])
            chosen = candidates[0][1]

    if not chosen:
        return None
    pos = chosen.get("position") or {}
    view = chosen.get("view") or {}
    if pos.get("x") is None or pos.get("y") is None:
        return None
    return (
        float(pos["x"]),
        float(pos["y"]),
        float(pos.get("z", 0.0)),
        float(view.get("x", 0.0)),
        float(view.get("y", 0.0)),
    )


def load_valid_games_index(data_dir: Path) -> dict[str, dict[str, Any]]:
    """Read meta/games.csv for VALORANT and return only session_valid == True games."""
    games_csv = data_dir / "meta" / "games.csv"
    valid: dict[str, dict[str, Any]] = {}
    if not games_csv.exists():
        return valid
    with games_csv.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("title") != "val":
                continue
            if str(row.get("session_valid", "")).lower() != "true":
                continue
            gid = row.get("game_id", "")
            if gid:
                valid[gid] = row
    return valid


def load_roster_lookup(data_dir: Path) -> dict[tuple[str, str], dict[str, str]]:
    """Map (game_id, player_id) -> {player_name, team_id, team_name, agent} from meta/rosters.csv."""
    rosters_csv = data_dir / "meta" / "rosters.csv"
    lookup: dict[tuple[str, str], dict[str, str]] = {}
    if not rosters_csv.exists():
        return lookup
    with rosters_csv.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("title") != "val":
                continue
            gid = row.get("game_id", "")
            pid = row.get("player_id", "")
            if gid and pid:
                lookup[(gid, pid)] = {
                    "player_name": row.get("player_name", pid),
                    "team_id": row.get("team_id", ""),
                    "team_name": row.get("team_name", ""),
                    "agent": (row.get("character_name") or "").lower(),
                }
    return lookup


def load_grid_valorant_dataset(
    data_dir: str | Path,
    team_filter: str | None = None,
    max_series: int = 30,
) -> LoadedDataset:
    """
    Stream available VALORANT GRID series and ability supplements from a local clone of
    stl-hackathon-2026-grid-starter without decompressing any files to disk.
    """
    root = Path(data_dir)
    series_csv = root / "val" / "series.csv"
    if not series_csv.exists():
        raise FileNotFoundError(f"GRID val/series.csv not found under {root}")

    valid_games = load_valid_games_index(root)
    roster_lookup = load_roster_lookup(root)

    selected_series: list[dict[str, str]] = []
    with series_csv.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            feed_path = root / row["file"]
            if not feed_path.exists():
                continue
            if team_filter and team_filter.lower() not in row.get("teams", "").lower():
                continue
            selected_series.append(row)
            if len(selected_series) >= max_series:
                break

    ds = LoadedDataset(
        source="grid",
        data_dir=str(root),
        series_loaded=0,
        games_loaded=0,
        series_meta=selected_series,
    )

    seen_games: set[str] = set()
    teams_seen: dict[str, dict[str, Any]] = {}

    for srow in selected_series:
        sid = srow["series_id"]
        feed_path = root / srow["file"]
        supp_rel = srow.get("ability_supplement", "")
        supp_path = (root / supp_rel) if supp_rel else None

        # 1. Load spatial ability supplement indexed by grid_event_id for O(1) join
        supp_by_event: dict[str, dict[str, Any]] = {}
        if supp_path and supp_path.exists():
            with zstd.open(supp_path, "rt", encoding="utf-8") as sf:
                for line in sf:
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    geid = rec.get("grid_event_id")
                    if geid:
                        supp_by_event[geid] = rec

        # 2. Stream GRID series feed line by line
        cur_game_id = ""
        cur_map = ""
        cur_round = 0
        cur_freezetime_end_ts = 0.0
        team_names: dict[str, str] = {}
        player_agents: dict[str, str] = {}
        round_team_state: dict[tuple[str, int, str], dict[str, Any]] = {}

        with zstd.open(feed_path, "rt", encoding="utf-8") as gf:
            for line in gf:
                try:
                    env = json.loads(line)
                except Exception:
                    continue
                occ_ts = _parse_iso(env.get("occurredAt", ""))

                for ev in env.get("events", []):
                    etype = ev.get("type", "")

                    # Extract full game metadata, map bounds, and player loadouts on full-state events
                    if ev.get("includesFullState") and ev.get("seriesState"):
                        ss = ev["seriesState"]
                        for t in ss.get("teams", []):
                            tid = str(t.get("id", ""))
                            tname = str(t.get("name", ""))
                            if tid and tname:
                                team_names[tid] = tname
                                teams_seen[tid] = {"team_id": tid, "name": tname}

                        games = ss.get("games", [])
                        active_game = None
                        for g in reversed(games):
                            if g.get("started") and not g.get("finished"):
                                active_game = g
                                break
                        if active_game is None and games:
                            active_game = games[-1]

                        if active_game:
                            gid = str(active_game.get("id", ""))
                            cur_game_id = gid
                            m = active_game.get("map") or {}
                            mname = str(m.get("name", "")).lower()
                            if mname:
                                cur_map = mname
                                bounds = m.get("bounds") or {}
                                bmin = bounds.get("min") or {}
                                bmax = bounds.get("max") or {}
                                if bmin.get("x") is not None and bmax.get("x") is not None:
                                    ds.map_bounds[mname] = MapBounds(
                                        name=mname,
                                        min_x=float(bmin["x"]),
                                        min_y=float(bmin["y"]),
                                        max_x=float(bmax["x"]),
                                        max_y=float(bmax["y"]),
                                    )

                            # Capture round-start loadout & Operator holders right at freezetime end!
                            if etype == "round-ended-freezetime":
                                cur_freezetime_end_ts = occ_ts
                                segs = active_game.get("segments") or []
                                for seg in reversed(segs):
                                    if seg.get("type") == "round":
                                        cur_round = int(seg.get("sequenceNumber") or cur_round)
                                        break
                                if not valid_games or gid in valid_games:
                                    seen_games.add(gid)
                                    for t in active_game.get("teams", []):
                                        tid = str(t.get("id", ""))
                                        tname = str(t.get("name") or team_names.get(tid, tid))
                                        side = str(t.get("side", ""))
                                        loadout_sum = 0
                                        op_players: list[str] = []
                                        sniper_players: list[str] = []
                                        for p in t.get("players", []):
                                            pid = str(p.get("id", ""))
                                            pname = str(p.get("name", pid))
                                            ch = (p.get("character") or {}).get("name")
                                            if ch:
                                                player_agents[pid] = str(ch).lower()
                                            loadout_sum += int(p.get("loadoutValue") or 0)
                                            inv = (p.get("inventory") or {}).get("items") or []
                                            item_ids = {str(it.get("id", "")).lower() for it in inv}
                                            if "operator" in item_ids:
                                                op_players.append(pname)
                                            if item_ids & {"operator", "outlaw", "marshal"}:
                                                sniper_players.append(pname)
                                        round_team_state[(gid, cur_round, tid)] = {
                                            "team_id": tid,
                                            "team_name": tname,
                                            "side": side,
                                            "map_name": cur_map,
                                            "loadout_value": loadout_sum,
                                            "operator_players": op_players,
                                            "sniper_players": sniper_players,
                                        }

                    if etype == "game-started-round":
                        sd = (ev.get("actor") or {}).get("stateDelta") or {}
                        for seg in sd.get("segments") or []:
                            if seg.get("type") == "round" and seg.get("sequenceNumber"):
                                cur_round = int(seg["sequenceNumber"])
                        cur_freezetime_end_ts = occ_ts

                    # Skip events belonging to invalid sessions if meta/games.csv is loaded
                    if valid_games and cur_game_id and cur_game_id not in valid_games:
                        continue

                    if etype == "team-won-round" and cur_game_id and cur_round > 0:
                        actor = ev.get("actor") or {}
                        win_tid = str(actor.get("id", ""))
                        win_type = str(((actor.get("stateDelta") or {}).get("round") or {}).get("winType", ""))
                        for (g, r, tid), st in list(round_team_state.items()):
                            if g == cur_game_id and r == cur_round:
                                ds.rounds.append(
                                    RoundSnapshot(
                                        series_id=sid,
                                        game_id=g,
                                        map_name=st["map_name"],
                                        round_num=r,
                                        team_id=tid,
                                        team_name=st["team_name"],
                                        side=st["side"],
                                        won=(tid == win_tid),
                                        win_type=win_type if tid == win_tid else "",
                                        team_loadout_value=st["loadout_value"],
                                        econ_tier=classify_economy(r, st["loadout_value"]),
                                        operator_players=st["operator_players"],
                                        sniper_players=st["sniper_players"],
                                    )
                                )
                                del round_team_state[(g, r, tid)]

                    elif etype == "player-used-ability" and cur_game_id and cur_map:
                        ev_id = str(ev.get("id", ""))
                        supp = supp_by_event.get(ev_id)
                        if not supp:
                            continue
                        pose = _extract_supplement_pose(supp)
                        if not pose:
                            continue
                        x, y, z, vx, vy = pose
                        actor_st = (ev.get("actor") or {}).get("state") or {}
                        pid = str(actor_st.get("id") or supp.get("player_id") or "")
                        tid = str(actor_st.get("teamId") or "")
                        side = str(actor_st.get("side") or "")
                        roster_info = roster_lookup.get((cur_game_id, pid), {})
                        pname = str(actor_st.get("name") or roster_info.get("player_name") or pid)
                        if not tid:
                            tid = roster_info.get("team_id", "")
                        tname = team_names.get(tid) or roster_info.get("team_name") or tid
                        agent = player_agents.get(pid) or roster_info.get("agent") or "unknown"
                        ability = str(supp.get("ability") or "unknown").lower()
                        elapsed = max(0.0, occ_ts - cur_freezetime_end_ts) if cur_freezetime_end_ts else 0.0

                        ds.casts.append(
                            UtilityCast(
                                series_id=sid,
                                game_id=cur_game_id,
                                map_name=cur_map,
                                round_num=cur_round,
                                round_elapsed_s=round(elapsed, 2),
                                team_id=tid,
                                team_name=tname,
                                side=side,
                                player_id=pid,
                                player_name=pname,
                                agent=agent,
                                ability=ability,
                                category=classify_ability(ability),
                                slot=str(supp.get("slot") or ""),
                                x=x,
                                y=y,
                                z=z,
                                view_x=vx,
                                view_y=vy,
                                quality=str(supp.get("quality") or ""),
                            )
                        )

                    elif etype == "player-killed-player" and cur_game_id and cur_map:
                        actor = ev.get("actor") or {}
                        target = ev.get("target") or {}
                        ast = actor.get("state") or {}
                        tst = target.get("state") or {}
                        ag = ast.get("game") or {}
                        tg = tst.get("game") or {}
                        apos = ag.get("position") or {}
                        tpos = tg.get("position") or {}
                        if apos.get("x") is None or tpos.get("x") is None:
                            continue
                        wk = ((actor.get("stateDelta") or {}).get("round") or {}).get("weaponKills") or {}
                        weapon = next(iter(wk.keys()), "unknown").lower() if isinstance(wk, dict) and wk else "unknown"
                        first_kill = bool(((actor.get("stateDelta") or {}).get("round") or {}).get("firstKill"))
                        ktid = str(ast.get("teamId") or "")
                        vtid = str(tst.get("teamId") or "")
                        ktname = team_names.get(ktid, ktid)
                        elapsed = max(0.0, occ_ts - cur_freezetime_end_ts) if cur_freezetime_end_ts else 0.0

                        ds.kills.append(
                            KillRecord(
                                series_id=sid,
                                game_id=cur_game_id,
                                map_name=cur_map,
                                round_num=cur_round,
                                round_elapsed_s=round(elapsed, 2),
                                killer_id=str(ast.get("id", "")),
                                killer_name=str(ast.get("name", "")),
                                killer_team_id=ktid,
                                killer_team_name=ktname,
                                killer_side=str(ast.get("side", "")),
                                killer_x=float(apos["x"]),
                                killer_y=float(apos["y"]),
                                victim_id=str(tst.get("id", "")),
                                victim_name=str(tst.get("name", "")),
                                victim_team_id=vtid,
                                victim_x=float(tpos["x"]),
                                victim_y=float(tpos["y"]),
                                weapon=weapon,
                                first_kill=first_kill,
                            )
                        )

        ds.series_loaded += 1

    ds.games_loaded = len(seen_games)
    ds.teams = sorted(teams_seen.values(), key=lambda t: t["name"].lower())
    return ds


def resolve_data_dir(explicit: str | None = None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    env_dir = os.environ.get("STL_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.extend(
        [
            Path("../stl-hackathon-2026-grid-starter"),
            Path("/media/koyphshi/koyphshi/grid-data/stl-hackathon-2026-grid-starter"),
        ]
    )
    for p in candidates:
        if (p / "val" / "series.csv").exists():
            return p
    return None
