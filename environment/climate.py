"""Macro climate coordinator: seasonal cycles influencing BMR and food drops. # [ALIFE-T016]"""

from __future__ import annotations

from dataclasses import dataclass

from core.config import Settings


@dataclass(frozen=True)
class ClimateModifiers:
    season: str
    bmr_multiplier: int
    food_spawn_num: int
    food_spawn_den: int


SEASON_PROFILES = {
    "SPRING": ClimateModifiers("SPRING", bmr_multiplier=1, food_spawn_num=3, food_spawn_den=2),
    "SUMMER": ClimateModifiers("SUMMER", bmr_multiplier=1, food_spawn_num=1, food_spawn_den=1),
    "WINTER": ClimateModifiers("WINTER", bmr_multiplier=2, food_spawn_num=2, food_spawn_den=3),
    "DROUGHT": ClimateModifiers("DROUGHT", bmr_multiplier=1, food_spawn_num=1, food_spawn_den=2),
}
SEASON_ORDER = ("SPRING", "SUMMER", "WINTER", "DROUGHT")


class ClimateManager:
    """Drives periodic macro-climate transitions and God override weather. # [ALIFE-T016]"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.current_season: str = "SPRING"
        self.forced_season: str | None = None
        self.forced_until_tick: int = 0
        self.cycle_override: int | None = None

    def update(self, tick: int) -> ClimateModifiers:
        if self.forced_season and tick <= self.forced_until_tick:
            self.current_season = self.forced_season
        else:
            self.forced_season = None
            raw_cycle = self.cycle_override if self.cycle_override is not None else self.settings.ecology.climate_cycle_ticks
            cycle = max(1, int(raw_cycle))
            idx = (tick // cycle) % len(SEASON_ORDER)
            self.current_season = SEASON_ORDER[idx]
        return SEASON_PROFILES[self.current_season]

    def set_forced_season(self, season: str, current_tick: int, duration_ticks: int = 200) -> ClimateModifiers:
        upper = season.upper()
        if upper not in SEASON_PROFILES:
            raise ValueError(f"Unknown season: {season}")
        self.forced_season = upper
        self.forced_until_tick = current_tick + max(1, int(duration_ticks))
        self.current_season = upper
        return SEASON_PROFILES[upper]

    def current_modifiers(self) -> ClimateModifiers:
        return SEASON_PROFILES[self.current_season]
