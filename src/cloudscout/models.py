from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class MapBounds:
    name: str
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def normalize(self, x: float, y: float) -> tuple[float, float]:
        dx = max(1.0, self.max_x - self.min_x)
        dy = max(1.0, self.max_y - self.min_y)
        nx = max(0.0, min(1.0, (x - self.min_x) / dx))
        ny = max(0.0, min(1.0, (y - self.min_y) / dy))
        return nx, ny

    def sector_label(self, x: float, y: float) -> str:
        nx, ny = self.normalize(x, y)
        col = "West" if nx < 0.33 else ("Mid" if nx < 0.67 else "East")
        row = "South" if ny < 0.33 else ("Center" if ny < 0.67 else "North")
        return f"{row}-{col}"


@dataclass
class UtilityCast:
    series_id: str
    game_id: str
    map_name: str
    round_num: int
    round_elapsed_s: float
    team_id: str
    team_name: str
    side: str  # "attacker" | "defender"
    player_id: str
    player_name: str
    agent: str
    ability: str
    category: str  # "placeable" | "smoke" | "recon" | "flash" | "damage" | "other"
    slot: str
    x: float
    y: float
    z: float
    view_x: float
    view_y: float
    quality: str


@dataclass
class KillRecord:
    series_id: str
    game_id: str
    map_name: str
    round_num: int
    round_elapsed_s: float
    killer_id: str
    killer_name: str
    killer_team_id: str
    killer_team_name: str
    killer_side: str
    killer_x: float
    killer_y: float
    victim_id: str
    victim_name: str
    victim_team_id: str
    victim_x: float
    victim_y: float
    weapon: str
    first_kill: bool


@dataclass
class RoundSnapshot:
    series_id: str
    game_id: str
    map_name: str
    round_num: int
    team_id: str
    team_name: str
    side: str
    won: bool
    win_type: str
    team_loadout_value: int
    econ_tier: str  # "pistol" | "eco" | "half-buy" | "full-buy"
    operator_players: list[str] = field(default_factory=list)
    sniper_players: list[str] = field(default_factory=list)


@dataclass
class LoadedDataset:
    source: str  # "grid" | "synthetic_demo"
    data_dir: str
    series_loaded: int
    games_loaded: int
    map_bounds: dict[str, MapBounds] = field(default_factory=dict)
    casts: list[UtilityCast] = field(default_factory=list)
    kills: list[KillRecord] = field(default_factory=list)
    rounds: list[RoundSnapshot] = field(default_factory=list)
    teams: list[dict[str, Any]] = field(default_factory=list)
    series_meta: list[dict[str, Any]] = field(default_factory=list)
