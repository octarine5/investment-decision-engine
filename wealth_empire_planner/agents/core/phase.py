"""FIRE phase definitions: Lean, Fat, Ultimate."""

from enum import Enum
from dataclasses import dataclass, field


@dataclass
class PhaseConfig:
    """Configuration for a specific FIRE phase."""
    description: str
    risk_level: str
    wealth_target: float
    focus_areas: list[str] = field(default_factory=list)
    active_agents: list[str] = field(default_factory=list)


class FirePhase(Enum):
    """FIRE tiers representing progressive wealth-building stages."""

    LEAN = "lean_fire"
    FAT = "fat_fire"
    ULTIMATE = "ultimate_fire"

    @property
    def config(self) -> PhaseConfig:
        return _PHASE_CONFIGS[self]

    @property
    def description(self) -> str:
        return self.config.description

    @property
    def risk_level(self) -> str:
        return self.config.risk_level

    @property
    def wealth_target(self) -> float:
        return self.config.wealth_target

    def next_phase(self) -> 'FirePhase | None':
        """Get the next FIRE phase, or None if at Ultimate."""
        phases = list(FirePhase)
        idx = phases.index(self)
        if idx < len(phases) - 1:
            return phases[idx + 1]
        return None

    def previous_phase(self) -> 'FirePhase | None':
        """Get the previous FIRE phase, or None if at Lean."""
        phases = list(FirePhase)
        idx = phases.index(self)
        if idx > 0:
            return phases[idx - 1]
        return None


_PHASE_CONFIGS: dict[FirePhase, PhaseConfig] = {
    FirePhase.LEAN: PhaseConfig(
        description="Foundation building - job security, basic investments, primary home",
        risk_level="moderate",
        wealth_target=2_000_000,
        focus_areas=[
            "job_performance",
            "job_market_hunting",
            "stock_rebalancing",
            "tax_optimization",
            "primary_home_search",
        ],
        active_agents=[
            "stock_tracker",
            "readiness_tracker",
            "cost_manager",
            "tax_optimizer",
            "time_manager",
            "market_tracker",
        ],
    ),
    FirePhase.FAT: PhaseConfig(
        description="Aggressive scaling - career domination, real estate empire, pre-IPO",
        risk_level="high",
        wealth_target=20_000_000,
        focus_areas=[
            "career_domination",
            "house_hacking_10x",
            "preipo_search",
            "portfolio_growth",
        ],
        active_agents=[
            "stock_tracker",
            "real_estate_tracker",
            "preipo_tracker",
            "readiness_tracker",
            "scaling_agent",
            "cost_manager",
            "funding_manager",
            "network_manager",
            "market_tracker",
        ],
    ),
    FirePhase.ULTIMATE: PhaseConfig(
        description="Empire building - enterprise creation, sector dominance, generational wealth",
        risk_level="ultra_high",
        wealth_target=100_000_000,
        focus_areas=[
            "preipo_positioning",
            "enterprise_building",
            "sector_dominance",
            "network_expansion",
            "ultra_high_risk_plays",
            "find_passion_sector_needs",
        ],
        active_agents=["all"],
    ),
}
