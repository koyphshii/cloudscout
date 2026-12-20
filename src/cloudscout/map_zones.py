"""
Real VALORANT competitive map tactical callout zones mapped onto normalized [0..1] map bounds.
Replaces generic compass sectors with coach-readable callouts (A Site, B Site, Mid, A Main, etc.).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MapZone:
    name: str
    nx: float  # normalized x center [0..1]
    ny: float  # normalized y center [0..1]
    kind: str  # "site" | "lane" | "mid" | "spawn"


# Approximate tactical callout anchors in normalized map space for VCT 2025/2026 map pool
MAP_ZONES: dict[str, list[MapZone]] = {
    "ascent": [
        MapZone("A Site", 0.27, 0.74, "site"),
        MapZone("A Main", 0.16, 0.50, "lane"),
        MapZone("A Tree / Garden", 0.36, 0.68, "lane"),
        MapZone("Mid Courtyard", 0.50, 0.52, "mid"),
        MapZone("Market", 0.64, 0.64, "mid"),
        MapZone("B Site", 0.78, 0.74, "site"),
        MapZone("B Main", 0.84, 0.45, "lane"),
        MapZone("DEF Spawn", 0.50, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
    "haven": [
        MapZone("A Site", 0.22, 0.72, "site"),
        MapZone("A Long / Short", 0.18, 0.44, "lane"),
        MapZone("B Site", 0.50, 0.66, "site"),
        MapZone("Mid Window", 0.48, 0.46, "mid"),
        MapZone("Garage", 0.64, 0.54, "mid"),
        MapZone("C Site", 0.80, 0.72, "site"),
        MapZone("C Long", 0.85, 0.42, "lane"),
        MapZone("DEF Spawn", 0.50, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
    "lotus": [
        MapZone("A Site", 0.22, 0.72, "site"),
        MapZone("A Rubble / Main", 0.18, 0.46, "lane"),
        MapZone("B Site", 0.52, 0.62, "site"),
        MapZone("B Pillars", 0.48, 0.44, "mid"),
        MapZone("C Site", 0.80, 0.72, "site"),
        MapZone("C Mound / Main", 0.82, 0.44, "lane"),
        MapZone("DEF Spawn", 0.52, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
    "abyss": [
        MapZone("A Site", 0.24, 0.72, "site"),
        MapZone("A Main", 0.18, 0.46, "lane"),
        MapZone("Mid Library", 0.50, 0.56, "mid"),
        MapZone("B Site", 0.78, 0.72, "site"),
        MapZone("B Main", 0.84, 0.44, "lane"),
        MapZone("DEF Spawn", 0.50, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
    "fracture": [
        MapZone("A Site", 0.26, 0.64, "site"),
        MapZone("A Dish / Drop", 0.14, 0.78, "lane"),
        MapZone("A Main", 0.22, 0.34, "lane"),
        MapZone("DEF Spawn", 0.50, 0.52, "spawn"),
        MapZone("B Site", 0.76, 0.62, "site"),
        MapZone("B Arcade / Tower", 0.82, 0.80, "lane"),
        MapZone("B Main", 0.78, 0.32, "lane"),
        MapZone("ATK Bridge", 0.50, 0.16, "spawn"),
    ],
    "pearl": [
        MapZone("A Site", 0.24, 0.72, "site"),
        MapZone("A Main / Art", 0.30, 0.48, "lane"),
        MapZone("Mid Plaza", 0.50, 0.52, "mid"),
        MapZone("B Site", 0.78, 0.72, "site"),
        MapZone("B Ramp / Long", 0.84, 0.40, "lane"),
        MapZone("DEF Spawn", 0.50, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
    "split": [
        MapZone("A Site", 0.24, 0.74, "site"),
        MapZone("A Main / Ramps", 0.22, 0.48, "lane"),
        MapZone("Mid Vents / Mail", 0.50, 0.54, "mid"),
        MapZone("B Site", 0.78, 0.74, "site"),
        MapZone("B Garage / Main", 0.82, 0.46, "lane"),
        MapZone("DEF Spawn", 0.50, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
    "icebox": [
        MapZone("A Site", 0.24, 0.72, "site"),
        MapZone("A Belt / Pipes", 0.20, 0.44, "lane"),
        MapZone("Mid Tube / Kitchen", 0.52, 0.58, "mid"),
        MapZone("B Site", 0.78, 0.74, "site"),
        MapZone("B Green / Yellow", 0.82, 0.44, "lane"),
        MapZone("DEF Spawn", 0.50, 0.88, "spawn"),
        MapZone("ATK Spawn", 0.50, 0.14, "spawn"),
    ],
}


def get_map_zones(map_name: str) -> list[dict[str, object]]:
    zones = MAP_ZONES.get(map_name.lower(), [])
    return [{"name": z.name, "nx": z.nx, "ny": z.ny, "kind": z.kind} for z in zones]


def resolve_callout(map_name: str, nx: float, ny: float, fallback_sector: str) -> str:
    zones = MAP_ZONES.get(map_name.lower())
    if not zones:
        return fallback_sector
    best = min(zones, key=lambda z: (z.nx - nx) ** 2 + (z.ny - ny) ** 2)
    dist_sq = (best.nx - nx) ** 2 + (best.ny - ny) ** 2
    if dist_sq <= 0.065:
        return best.name
    return f"{best.name} ({fallback_sector})"
