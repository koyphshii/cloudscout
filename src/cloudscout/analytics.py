from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

from .map_zones import get_map_zones, resolve_callout
from .models import KillRecord, LoadedDataset, MapBounds, RoundSnapshot, UtilityCast


def _timing_bucket(elapsed_s: float) -> str:
    if elapsed_s <= 10.0:
        return "0-10s"
    if elapsed_s <= 20.0:
        return "10-20s"
    if elapsed_s <= 35.0:
        return "20-35s"
    if elapsed_s <= 55.0:
        return "35-55s"
    return "55s+"


def _timing_phase(elapsed_s: float) -> str:
    if elapsed_s <= 20.0:
        return "early"
    if elapsed_s <= 55.0:
        return "mid"
    return "late"


def _bounds_for_map(ds: LoadedDataset, map_name: str, xs: list[float], ys: list[float]) -> MapBounds:
    if map_name in ds.map_bounds:
        return ds.map_bounds[map_name]
    if xs and ys:
        pad_x = max(500.0, (max(xs) - min(xs)) * 0.08)
        pad_y = max(500.0, (max(ys) - min(ys)) * 0.08)
        return MapBounds(
            name=map_name,
            min_x=min(xs) - pad_x,
            min_y=min(ys) - pad_y,
            max_x=max(xs) + pad_x,
            max_y=max(ys) + pad_y,
        )
    return MapBounds(name=map_name, min_x=-8000.0, min_y=-8000.0, max_x=8000.0, max_y=8000.0)


def filter_casts(
    ds: LoadedDataset,
    *,
    team: str | None = None,
    map_name: str | None = None,
    side: str | None = None,
    player: str | None = None,
    agent: str | None = None,
    category: str | None = None,
    phase: str | None = None,
) -> list[UtilityCast]:
    out: list[UtilityCast] = []
    for c in ds.casts:
        if team and c.team_name.lower() != team.lower():
            continue
        if map_name and c.map_name.lower() != map_name.lower():
            continue
        if side and side != "all" and c.side.lower() != side.lower():
            continue
        if player and player != "all" and c.player_name.lower() != player.lower():
            continue
        if agent and agent != "all" and c.agent.lower() != agent.lower():
            continue
        if category and category != "all" and c.category.lower() != category.lower():
            continue
        if phase and phase != "all" and _timing_phase(c.round_elapsed_s) != phase.lower():
            continue
        out.append(c)
    return out


def analyze_utility(
    ds: LoadedDataset,
    *,
    team: str | None = None,
    map_name: str | None = None,
    side: str | None = None,
    player: str | None = None,
    agent: str | None = None,
    category: str | None = None,
    phase: str | None = None,
    grid_size: int = 12,
) -> dict[str, Any]:
    casts = filter_casts(
        ds,
        team=team,
        map_name=map_name,
        side=side,
        player=player,
        agent=agent,
        category=category,
        phase=phase,
    )

    xs = [c.x for c in casts]
    ys = [c.y for c in casts]
    effective_map = (map_name or (casts[0].map_name if casts else "ascent")).lower()
    bounds = _bounds_for_map(ds, effective_map, xs, ys)

    unique_rounds = {(c.game_id, c.round_num) for c in casts}
    unique_games = {c.game_id for c in casts}

    # Spatial binning for 2D tactical heatmap + aim-vector clusters
    bins: dict[tuple[int, int], list[UtilityCast]] = defaultdict(list)
    points: list[dict[str, Any]] = []
    ability_counts: Counter[str] = Counter()
    agent_counts: Counter[str] = Counter()
    phase_counts: Counter[str] = Counter()
    bucket_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    round_early_fingerprints: dict[tuple[str, int], set[str]] = defaultdict(set)

    for c in casts:
        nx, ny = bounds.normalize(c.x, c.y)
        bx = min(grid_size - 1, int(nx * grid_size))
        by = min(grid_size - 1, int(ny * grid_size))
        bins[(bx, by)].append(c)
        ability_counts[c.ability] += 1
        agent_counts[c.agent] += 1
        phase_counts[_timing_phase(c.round_elapsed_s)] += 1
        bucket_counts[_timing_bucket(c.round_elapsed_s)] += 1
        category_counts[c.category] += 1

        callout = resolve_callout(effective_map, nx, ny, bounds.sector_label(c.x, c.y))
        if c.round_elapsed_s <= 25.0 and c.category in ("placeable", "smoke", "recon"):
            round_early_fingerprints[(c.game_id, c.round_num)].add(f"{c.agent}:{c.ability}@{callout}")

        if len(points) < 600:
            points.append(
                {
                    "nx": round(nx, 4),
                    "ny": round(ny, 4),
                    "vx": round(c.view_x, 3),
                    "vy": round(c.view_y, 3),
                    "ability": c.ability,
                    "category": c.category,
                    "agent": c.agent,
                    "player": c.player_name,
                    "side": c.side,
                    "elapsed_s": c.round_elapsed_s,
                    "round": c.round_num,
                    "callout": callout,
                }
            )

    clusters: list[dict[str, Any]] = []
    for (bx, by), items in bins.items():
        avg_x = sum(i.x for i in items) / len(items)
        avg_y = sum(i.y for i in items) / len(items)
        avg_vx = sum(i.view_x for i in items) / len(items)
        avg_vy = sum(i.view_y for i in items) / len(items)
        norm_v = math.hypot(avg_vx, avg_vy) or 1.0
        nx, ny = bounds.normalize(avg_x, avg_y)
        top_ab, top_ab_cnt = Counter(i.ability for i in items).most_common(1)[0]
        top_pl, _ = Counter(i.player_name for i in items).most_common(1)[0]
        top_ag, _ = Counter(i.agent for i in items).most_common(1)[0]
        avg_t = sum(i.round_elapsed_s for i in items) / len(items)
        round_cov = len({(i.game_id, i.round_num) for i in items})
        sector = resolve_callout(effective_map, nx, ny, bounds.sector_label(avg_x, avg_y))
        clusters.append(
            {
                "cell": [bx, by],
                "nx": round(nx, 4),
                "ny": round(ny, 4),
                "x": round(avg_x, 1),
                "y": round(avg_y, 1),
                "aim_x": round(avg_vx / norm_v, 3),
                "aim_y": round(avg_vy / norm_v, 3),
                "sector": sector,
                "count": len(items),
                "rounds_seen": round_cov,
                "top_ability": top_ab,
                "top_ability_count": top_ab_cnt,
                "top_player": top_pl,
                "top_agent": top_ag,
                "avg_elapsed_s": round(avg_t, 1),
            }
        )

    clusters.sort(key=lambda c: -c["count"])

    # Detect recurring early-round setups (pairs of early utility casts seen together across rounds)
    setup_counter: Counter[str] = Counter()
    for items_set in round_early_fingerprints.values():
        for token in items_set:
            setup_counter[token] += 1
    default_setups = [
        {
            "signature": sig,
            "rounds": cnt,
            "rate_pct": round((cnt / max(1, len(unique_rounds))) * 100.0, 1),
        }
        for sig, cnt in setup_counter.most_common(6)
        if cnt >= 2
    ]

    return {
        "map": effective_map,
        "map_zones": get_map_zones(effective_map),
        "bounds": {
            "min_x": bounds.min_x,
            "min_y": bounds.min_y,
            "max_x": bounds.max_x,
            "max_y": bounds.max_y,
        },
        "sample_size": {
            "casts": len(casts),
            "rounds": len(unique_rounds),
            "games": len(unique_games),
        },
        "top_abilities": [{"ability": a, "count": n} for a, n in ability_counts.most_common(12)],
        "top_agents": [{"agent": a, "count": n} for a, n in agent_counts.most_common(8)],
        "timing_phases": {
            "early_0_20s": phase_counts["early"],
            "mid_20_55s": phase_counts["mid"],
            "late_55s_plus": phase_counts["late"],
        },
        "timing_histogram": [
            {"bucket": b, "count": bucket_counts[b]}
            for b in ("0-10s", "10-20s", "20-35s", "35-55s", "55s+")
        ],
        "default_setups": default_setups,
        "categories": dict(category_counts),
        "clusters": clusters[:24],
        "points": points,
    }


def analyze_operator(
    ds: LoadedDataset,
    *,
    team: str | None = None,
    map_name: str | None = None,
    side: str | None = None,
    player: str | None = None,
) -> dict[str, Any]:
    """Operator & sniper economy, round win-rate impact, opening duels, and kill sightlines."""
    rounds: list[RoundSnapshot] = []
    for r in ds.rounds:
        if team and r.team_name.lower() != team.lower():
            continue
        if map_name and r.map_name.lower() != map_name.lower():
            continue
        if side and side != "all" and r.side.lower() != side.lower():
            continue
        rounds.append(r)

    op_rounds = [
        r
        for r in rounds
        if r.operator_players
        and (not player or player == "all" or any(p.lower() == player.lower() for p in r.operator_players))
    ]
    no_op_full_buy = [
        r for r in rounds if r.econ_tier == "full-buy" and not r.operator_players
    ]
    full_buy_rounds = [r for r in rounds if r.econ_tier == "full-buy"]

    def _wr(rs: list[RoundSnapshot]) -> float:
        return round((sum(1 for x in rs if x.won) / len(rs)) * 100.0, 1) if rs else 0.0

    # Operator kills & sightlines
    op_kills: list[KillRecord] = []
    op_deaths: list[KillRecord] = []
    all_team_kills: list[KillRecord] = []

    op_round_set = {(r.game_id, r.round_num, p.lower()) for r in op_rounds for p in r.operator_players}

    for k in ds.kills:
        if map_name and k.map_name.lower() != map_name.lower():
            continue
        killer_matches = not team or k.killer_team_name.lower() == team.lower()
        side_matches = not side or side == "all" or k.killer_side.lower() == side.lower()
        player_matches = not player or player == "all" or k.killer_name.lower() == player.lower()

        if killer_matches and side_matches and player_matches:
            all_team_kills.append(k)
            if k.weapon == "operator":
                op_kills.append(k)

        # Track deaths of players holding an Operator in that round
        if (k.game_id, k.round_num, k.victim_name.lower()) in op_round_set:
            if not player or player == "all" or k.victim_name.lower() == player.lower():
                op_deaths.append(k)

    xs = [k.killer_x for k in op_kills] + [k.victim_x for k in op_kills]
    ys = [k.killer_y for k in op_kills] + [k.victim_y for k in op_kills]
    effective_map = (map_name or (rounds[0].map_name if rounds else "ascent")).lower()
    bounds = _bounds_for_map(ds, effective_map, xs, ys)

    # Breakdown by player
    player_op_rounds: Counter[str] = Counter()
    for r in op_rounds:
        for p in r.operator_players:
            player_op_rounds[p] += 1
    player_op_kills: Counter[str] = Counter(k.killer_name for k in op_kills)
    player_op_fk: Counter[str] = Counter(k.killer_name for k in op_kills if k.first_kill)
    player_op_deaths: Counter[str] = Counter(k.victim_name for k in op_deaths)

    players_table = []
    for p, r_cnt in player_op_rounds.most_common(10):
        k_cnt = player_op_kills[p]
        d_cnt = player_op_deaths[p]
        fk_cnt = player_op_fk[p]
        players_table.append(
            {
                "player": p,
                "op_rounds": r_cnt,
                "op_kills": k_cnt,
                "op_deaths": d_cnt,
                "op_first_kills": fk_cnt,
                "kills_per_op_round": round(k_cnt / max(1, r_cnt), 2),
            }
        )

    # Sightline vectors normalized to map bounds
    sightlines = []
    sector_counter: Counter[str] = Counter()
    for k in op_kills[:150]:
        knx, kny = bounds.normalize(k.killer_x, k.killer_y)
        vnx, vny = bounds.normalize(k.victim_x, k.victim_y)
        sec = resolve_callout(effective_map, knx, kny, bounds.sector_label(k.killer_x, k.killer_y))
        sector_counter[sec] += 1
        sightlines.append(
            {
                "killer": k.killer_name,
                "victim": k.victim_name,
                "side": k.killer_side,
                "round": k.round_num,
                "elapsed_s": k.round_elapsed_s,
                "first_kill": k.first_kill,
                "sector": sec,
                "kx": round(knx, 4),
                "ky": round(kny, 4),
                "vx": round(vnx, 4),
                "vy": round(vny, 4),
            }
        )

    by_side = {}
    for s in ("attacker", "defender"):
        sr = [r for r in rounds if r.side == s]
        s_op = [r for r in op_rounds if r.side == s]
        by_side[s] = {
            "total_rounds": len(sr),
            "op_rounds": len(s_op),
            "op_buy_rate_pct": round((len(s_op) / len(sr)) * 100.0, 1) if sr else 0.0,
            "op_win_rate_pct": _wr(s_op),
        }

    op_first_kills = sum(1 for k in op_kills if k.first_kill)
    op_first_deaths = sum(1 for k in op_deaths if k.first_kill)
    fk_total = op_first_kills + op_first_deaths

    return {
        "map": effective_map,
        "sample_size": {
            "total_rounds": len(rounds),
            "full_buy_rounds": len(full_buy_rounds),
            "op_rounds": len(op_rounds),
            "op_kills": len(op_kills),
        },
        "op_buy_rate_full_buy_pct": round(
            (len(op_rounds) / len(full_buy_rounds)) * 100.0, 1
        )
        if full_buy_rounds
        else 0.0,
        "op_round_win_rate_pct": _wr(op_rounds),
        "no_op_full_buy_win_rate_pct": _wr(no_op_full_buy),
        "op_opening_duel": {
            "first_kills": op_first_kills,
            "first_deaths": op_first_deaths,
            "win_rate_pct": round((op_first_kills / fk_total) * 100.0, 1) if fk_total else 0.0,
        },
        "by_side": by_side,
        "top_hold_sectors": [{"sector": s, "kills": c} for s, c in sector_counter.most_common(5)],
        "players": players_table,
        "sightlines": sightlines,
    }


def build_anti_strat_report(
    ds: LoadedDataset,
    *,
    team: str,
    opponent: str | None = None,
    map_name: str | None = None,
) -> dict[str, Any]:
    """
    Generate evidence-backed anti-strat counter-calls and self-scouting comparison.
    Every single insight cites real sample counts (n/N) from the loaded dataset.
    """
    target_team = opponent if opponent and opponent != "none" else team
    util_def = analyze_utility(ds, team=target_team, map_name=map_name, side="defender")
    util_atk = analyze_utility(ds, team=target_team, map_name=map_name, side="attacker")
    placeable_def = analyze_utility(
        ds, team=target_team, map_name=map_name, side="defender", category="placeable"
    )
    op_stats = analyze_operator(ds, team=target_team, map_name=map_name)

    callouts: list[dict[str, Any]] = []

    # 1. Placeable sentinel setup counter-call
    if placeable_def["clusters"]:
        top = placeable_def["clusters"][0]
        total_p = placeable_def["sample_size"]["casts"]
        total_r = placeable_def["sample_size"]["rounds"]
        share = round((top["count"] / max(1, total_p)) * 100.0, 1)
        callouts.append(
            {
                "priority": "HIGH",
                "category": "Sentinel Setup Counter",
                "title": f"Recurring {top['top_ability']} anchor in {top['sector']}",
                "evidence": f"{top['top_player']} deploys {top['top_ability']} in {top['sector']} at avg {top['avg_elapsed_s']}s ({top['count']}/{total_p} placeable casts, {share}%, seen in {top['rounds_seen']}/{total_r} DEF rounds).",
                "counter_call": f"Pre-assign shock/nade/drone utility to clear {top['sector']} before committing past {max(5, int(top['avg_elapsed_s']) + 4)}s, or fake presence to force recall.",
            }
        )

    # 2. Operator economy & hold-angle counter-call
    op_r = op_stats["sample_size"]["op_rounds"]
    fb_r = op_stats["sample_size"]["full_buy_rounds"]
    if op_r >= 2:
        top_p = op_stats["players"][0] if op_stats["players"] else None
        top_sec = op_stats["top_hold_sectors"][0] if op_stats["top_hold_sectors"] else None
        def_rate = op_stats["by_side"]["defender"]["op_buy_rate_pct"]
        wr_delta = round(
            op_stats["op_round_win_rate_pct"] - op_stats["no_op_full_buy_win_rate_pct"], 1
        )
        callouts.append(
            {
                "priority": "HIGH" if op_stats["op_buy_rate_full_buy_pct"] >= 30 else "MEDIUM",
                "category": "Operator Economy & Angle Denial",
                "title": f"High-impact Operator threat ({top_p['player'] if top_p else target_team})",
                "evidence": f"Operator fielded in {op_r}/{fb_r} full-buy rounds ({op_stats['op_buy_rate_full_buy_pct']}%, DEF buy rate {def_rate}%). Round win rate {op_stats['op_round_win_rate_pct']}% with Op ({'+' if wr_delta >= 0 else ''}{wr_delta}% vs rifle full buys); opening duel WR {op_stats['op_opening_duel']['win_rate_pct']}% ({op_stats['op_opening_duel']['first_kills']} FK / {op_stats['op_opening_duel']['first_deaths']} FD).",
                "counter_call": (
                    f"Deny {top_sec['sector']} sightlines ({top_sec['kills']} Op kills) with early smoke/flash jumps and double-swing trades; prioritize saving exit kills to break their 4,700-credit Op cycle."
                    if top_sec
                    else "Track 4,700+ credit rounds and force Operator repositions with early recon + flash util instead of dry-peeking long lines."
                ),
            }
        )

    # 3. Early-round utility tempo (0-20s) on Attack
    atk_total = util_atk["sample_size"]["casts"]
    if atk_total >= 5:
        early = util_atk["timing_phases"]["early_0_20s"]
        early_pct = round((early / atk_total) * 100.0, 1)
        top_atk = util_atk["clusters"][0] if util_atk["clusters"] else None
        callouts.append(
            {
                "priority": "MEDIUM",
                "category": "Attack Tempo & Early Util",
                "title": f"{'Fast early-round' if early_pct >= 42 else 'Measured mid-round'} attack utility pacing ({early_pct}% < 20s)",
                "evidence": f"{early}/{atk_total} attack casts fire in the first 20 seconds ({util_atk['sample_size']['rounds']} ATK rounds)."
                + (
                    f" Primary early cluster: {top_atk['top_ability']} in {top_atk['sector']} (n={top_atk['count']})."
                    if top_atk
                    else ""
                ),
                "counter_call": (
                    "Expect fast early map-control fights; hold counter-flash/molly timings for 0:08-0:18 and delay deep flank pushes until first wave clears."
                    if early_pct >= 42
                    else "Expect patient default conditioning and late hits; conserve defensive stall util past 0:45 and fight for info on the weak side."
                ),
            }
        )

    # 4. Self-scout comparison when both team and opponent are provided
    comparison = None
    if opponent and opponent != "none" and opponent.lower() != team.lower():
        self_op = analyze_operator(ds, team=team, map_name=map_name)
        self_util = analyze_utility(ds, team=team, map_name=map_name, category="placeable")
        comparison = {
            "self_team": team,
            "opponent_team": opponent,
            "self": {
                "op_buy_rate_full_buy_pct": self_op["op_buy_rate_full_buy_pct"],
                "op_round_win_rate_pct": self_op["op_round_win_rate_pct"],
                "placeable_casts": self_util["sample_size"]["casts"],
                "placeable_rounds": self_util["sample_size"]["rounds"],
            },
            "opponent": {
                "op_buy_rate_full_buy_pct": op_stats["op_buy_rate_full_buy_pct"],
                "op_round_win_rate_pct": op_stats["op_round_win_rate_pct"],
                "placeable_casts": placeable_def["sample_size"]["casts"],
                "placeable_rounds": placeable_def["sample_size"]["rounds"],
            },
        }

    if not callouts:
        callouts.append(
            {
                "priority": "LOW",
                "category": "Sample Size Notice",
                "title": "Limited sample for current filter combination",
                "evidence": f"Found {util_def['sample_size']['casts'] + util_atk['sample_size']['casts']} casts and {op_stats['sample_size']['total_rounds']} rounds for {target_team} on {map_name or 'all maps'}.",
                "counter_call": "Widen the map or side filter, or load additional GRID series in STL_DATA_DIR for stronger statistical confidence.",
            }
        )

    return {
        "scouted_team": target_team,
        "map": map_name or "all",
        "callouts": callouts,
        "comparison": comparison,
    }


def format_dossier_markdown(
    team: str,
    opponent: str | None,
    map_name: str,
    utility: dict[str, Any],
    operator: dict[str, Any],
    antistrat: dict[str, Any],
) -> str:
    lines = [
        f"# CloudScout Match Prep Dossier: {opponent or team} on {map_name.title()}",
        "",
        f"- **Scouted Team:** {opponent or team}",
        f"- **Map:** {map_name.title()}",
        f"- **Utility Sample:** {utility['sample_size']['casts']} casts across {utility['sample_size']['rounds']} rounds ({utility['sample_size']['games']} maps)",
        f"- **Operator Sample:** {operator['sample_size']['op_rounds']}/{operator['sample_size']['full_buy_rounds']} full-buy rounds ({operator['op_buy_rate_full_buy_pct']}%), {operator['sample_size']['op_kills']} Op kills",
        "",
        "## Evidence-Backed Anti-Strat Counter-Calls",
    ]
    for c in antistrat["callouts"]:
        lines.append(f"- **[{c['priority']}] {c['title']}**")
        lines.append(f"  - *Evidence:* {c['evidence']}")
        lines.append(f"  - *Counter-call:* {c['counter_call']}")

    lines.extend(["", "## Top Utility Placement Clusters"])
    for cl in utility["clusters"][:6]:
        lines.append(
            f"- **{cl['sector']}** ({cl['top_ability']} by {cl['top_player']}): "
            f"{cl['count']} casts in {cl['rounds_seen']} rounds (avg {cl['avg_elapsed_s']}s)"
        )

    lines.extend(["", "## Operator Economy & Players"])
    lines.append(
        f"- Round Win Rate: **{operator['op_round_win_rate_pct']}%** with Op vs **{operator['no_op_full_buy_win_rate_pct']}%** rifle full buys"
    )
    lines.append(
        f"- Opening Duel Rate: **{operator['op_opening_duel']['win_rate_pct']}%** "
        f"({operator['op_opening_duel']['first_kills']} FK / {operator['op_opening_duel']['first_deaths']} FD)"
    )
    for p in operator["players"][:5]:
        lines.append(
            f"- `{p['player']}`: {p['op_rounds']} Op rounds, {p['op_kills']} kills, {p['op_first_kills']} FK ({p['kills_per_op_round']} K/Op-rd)"
        )

    return "\n".join(lines)
