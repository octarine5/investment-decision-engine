"""Configuration management for the wealth empire planner."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import yaml


@dataclass
class UserProfile:
    income_target: float = 500_000
    cost_target: float = 200_000
    current_phase: str = "lean_fire"
    risk_tolerance: str = "moderate"
    family_size: int = 2


@dataclass
class WealthTargets:
    lean_fire: float = 2_000_000
    fat_fire: float = 20_000_000
    ultimate_fire: float = 100_000_000


@dataclass
class StockConfig:
    index_funds: list[str] = field(default_factory=lambda: ["SPY", "QQQ"])
    growth_targets: list[str] = field(default_factory=lambda: ["NVDA", "GOOGL", "MSFT", "AMZN"])
    rebalance_frequency_days: int = 90
    dca_frequency: str = "monthly"
    cut_loss_threshold: float = -0.15


@dataclass
class RealEstateConfig:
    target_properties_lean: int = 1
    target_properties_fat: int = 10
    markets: list[str] = field(default_factory=list)
    use_llc: bool = True


@dataclass
class PreIPOConfig:
    max_positions: int = 5
    target_hold_years: int = 5
    risk_allocation_pct: float = 10.0


@dataclass
class CareerConfig:
    target_role: str = "senior_staff"
    job_hunt_frequency_months: int = 6
    skill_review_frequency_months: int = 3


@dataclass
class Config:
    """Central configuration for the wealth empire planner."""
    user_profile: UserProfile = field(default_factory=UserProfile)
    wealth_targets: WealthTargets = field(default_factory=WealthTargets)
    stock_config: StockConfig = field(default_factory=StockConfig)
    real_estate_config: RealEstateConfig = field(default_factory=RealEstateConfig)
    preipo_config: PreIPOConfig = field(default_factory=PreIPOConfig)
    career_config: CareerConfig = field(default_factory=CareerConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> 'Config':
        """Load configuration from a YAML file."""
        path = Path(path)
        if not path.exists():
            return cls()
        with open(path) as f:
            raw = yaml.safe_load(f) or {}
        return cls._from_dict(raw)

    @classmethod
    def _from_dict(cls, raw: dict) -> 'Config':
        config = cls()
        if "user_profile" in raw:
            for k, v in raw["user_profile"].items():
                if hasattr(config.user_profile, k):
                    setattr(config.user_profile, k, v)
        if "wealth_targets" in raw:
            for k, v in raw["wealth_targets"].items():
                if hasattr(config.wealth_targets, k):
                    setattr(config.wealth_targets, k, v)
        if "stock_config" in raw:
            for k, v in raw["stock_config"].items():
                if hasattr(config.stock_config, k):
                    setattr(config.stock_config, k, v)
        if "real_estate_config" in raw:
            for k, v in raw["real_estate_config"].items():
                if hasattr(config.real_estate_config, k):
                    setattr(config.real_estate_config, k, v)
        if "preipo_config" in raw:
            for k, v in raw["preipo_config"].items():
                if hasattr(config.preipo_config, k):
                    setattr(config.preipo_config, k, v)
        if "career_config" in raw:
            for k, v in raw["career_config"].items():
                if hasattr(config.career_config, k):
                    setattr(config.career_config, k, v)
        return config

    @property
    def investable_income(self) -> float:
        """Annual income minus costs."""
        return self.user_profile.income_target - self.user_profile.cost_target

    @property
    def savings_rate(self) -> float:
        """Savings rate as a percentage."""
        if self.user_profile.income_target == 0:
            return 0.0
        return (self.investable_income / self.user_profile.income_target) * 100

    @property
    def monthly_investment_capacity(self) -> float:
        """Monthly amount available for investment."""
        return self.investable_income / 12
