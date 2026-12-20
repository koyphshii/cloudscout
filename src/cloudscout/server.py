from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import pickle
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .analytics import (
    analyze_operator,
    analyze_utility,
    build_anti_strat_report,
    format_dossier_markdown,
)
from .demo_data import build_synthetic_demo_dataset
from .grid_loader import load_grid_valorant_dataset, resolve_data_dir
from .models import LoadedDataset

ROOT_DIR = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT_DIR / "web"
CACHE_DIR = ROOT_DIR / ".cache"


def load_or_cache_dataset(
    data_dir: str | None = None,
    max_series: int = 28,
    force_demo: bool = False,
) -> LoadedDataset:
    if force_demo:
        return build_synthetic_demo_dataset()

    resolved = resolve_data_dir(data_dir)
    if not resolved:
        print("[CloudScout] No local STL_DATA_DIR found; starting with synthetic demo dataset.", flush=True)
        return build_synthetic_demo_dataset()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{resolved.resolve()}:{max_series}:v1".encode()).hexdigest()[:12]
    cache_file = CACHE_DIR / f"grid_val_{key}.pkl"

    if cache_file.exists():
        try:
            with cache_file.open("rb") as f:
                ds = pickle.load(f)
            print(
                f"[CloudScout] Loaded cached GRID index ({ds.series_loaded} series, {ds.games_loaded} maps, {len(ds.casts):,} casts) from .cache/",
                flush=True,
            )
            return ds
        except Exception:
            pass

    t0 = time.time()
    print(f"[CloudScout] Streaming up to {max_series} GRID VALORANT series from {resolved}...", flush=True)
    ds = load_grid_valorant_dataset(resolved, max_series=max_series)
    print(
        f"[CloudScout] Indexed {ds.series_loaded} series ({ds.games_loaded} maps, {len(ds.casts):,} utility casts, {len(ds.kills):,} kills) in {time.time() - t0:.2f}s",
        flush=True,
    )
    try:
        with cache_file.open("wb") as f:
            pickle.dump(ds, f)
    except Exception:
        pass
    return ds


def build_meta_payload(ds: LoadedDataset) -> dict[str, Any]:
    teams_by_rounds: dict[str, int] = {}
    maps_by_team: dict[str, set[str]] = {}
    players_by_team: dict[str, set[str]] = {}
    agents_by_team: dict[str, set[str]] = {}

    for r in ds.rounds:
        teams_by_rounds[r.team_name] = teams_by_rounds.get(r.team_name, 0) + 1
        maps_by_team.setdefault(r.team_name, set()).add(r.map_name)
    for c in ds.casts:
        players_by_team.setdefault(c.team_name, set()).add(c.player_name)
        if c.agent and c.agent != "unknown":
            agents_by_team.setdefault(c.team_name, set()).add(c.agent)

    teams_sorted = sorted(teams_by_rounds.keys(), key=lambda t: (-teams_by_rounds[t], t.lower()))
    all_maps = sorted({r.map_name for r in ds.rounds})

    return {
        "source": ds.source,
        "series_loaded": ds.series_loaded,
        "games_loaded": ds.games_loaded,
        "total_casts": len(ds.casts),
        "total_kills": len(ds.kills),
        "total_rounds": len(ds.rounds),
        "teams": [
            {
                "name": t,
                "rounds": teams_by_rounds[t],
                "maps": sorted(maps_by_team.get(t, set())),
                "players": sorted(players_by_team.get(t, set())),
                "agents": sorted(agents_by_team.get(t, set())),
            }
            for t in teams_sorted
        ],
        "maps": all_maps,
    }


def make_handler(ds: LoadedDataset) -> type[BaseHTTPRequestHandler]:
    meta_cache = build_meta_payload(ds)

    class CloudScoutHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, status: int, data: Any) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            def q1(name: str, default: str | None = None) -> str | None:
                vals = qs.get(name)
                return vals[0] if vals and vals[0] else default

            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "service": "cloudscout",
                        "source": ds.source,
                        "series_loaded": ds.series_loaded,
                        "games_loaded": ds.games_loaded,
                    },
                )
                return

            if path == "/api/meta":
                self._send_json(200, meta_cache)
                return

            if path == "/api/scout":
                default_team = meta_cache["teams"][0]["name"] if meta_cache["teams"] else "Cloud9"
                team = q1("team", default_team) or default_team
                opponent = q1("opponent", "none")
                map_name = q1("map")
                side = q1("side", "all")
                player = q1("player", "all")
                agent = q1("agent", "all")
                category = q1("category", "all")
                phase = q1("phase", "all")

                scout_target = opponent if opponent and opponent != "none" else team
                if not map_name or map_name == "all":
                    team_entry = next((t for t in meta_cache["teams"] if t["name"] == scout_target), None)
                    if team_entry and team_entry["maps"]:
                        map_name = team_entry["maps"][0]
                    elif meta_cache["maps"]:
                        map_name = meta_cache["maps"][0]
                    else:
                        map_name = "ascent"

                util = analyze_utility(
                    ds,
                    team=scout_target,
                    map_name=map_name,
                    side=side,
                    player=player,
                    agent=agent,
                    category=category,
                    phase=phase,
                )
                op = analyze_operator(
                    ds,
                    team=scout_target,
                    map_name=map_name,
                    side=side,
                    player=player,
                )
                anti = build_anti_strat_report(
                    ds,
                    team=team,
                    opponent=opponent if opponent and opponent != "none" else None,
                    map_name=map_name,
                )
                dossier = format_dossier_markdown(
                    team,
                    opponent if opponent and opponent != "none" else None,
                    map_name,
                    util,
                    op,
                    anti,
                )
                self._send_json(
                    200,
                    {
                        "filters": {
                            "team": team,
                            "opponent": opponent,
                            "scouted_team": scout_target,
                            "map": map_name,
                            "side": side,
                            "player": player,
                            "agent": agent,
                            "category": category,
                            "phase": phase,
                        },
                        "utility": util,
                        "operator": op,
                        "antistrat": anti,
                        "dossier_markdown": dossier,
                    },
                )
                return

            # Static web UI files
            rel = "index.html" if path == "/" else path.lstrip("/")
            candidate = (WEB_DIR / rel).resolve()
            if str(candidate).startswith(str(WEB_DIR.resolve())) and candidate.is_file():
                mime, _ = mimetypes.guess_type(str(candidate))
                data = candidate.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self._send_json(404, {"error": "Not found"})

    return CloudScoutHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="CloudScout Tactical Scouting Web Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--max-series", type=int, default=28)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()

    ds = load_or_cache_dataset(args.data_dir, max_series=args.max_series, force_demo=args.demo)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(ds))
    print(f"[CloudScout] Tactical War-Room live at http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[CloudScout] Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
