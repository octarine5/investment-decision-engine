"""Stage definitions for the investment pipeline."""

from enum import Enum
from dataclasses import dataclass, field


@dataclass
class StageConfig:
    """Configuration for a pipeline stage."""
    description: str
    key_activities: list[str] = field(default_factory=list)
    required_inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)


class Stage(Enum):
    """Stages of the investment decision pipeline."""

    PREP = "prep"
    FUNDING = "funding"
    STRATEGY = "strategy"
    INVESTMENT = "investment"
    REBALANCING = "rebalancing"

    @property
    def config(self) -> StageConfig:
        return _STAGE_CONFIGS[self]

    @property
    def description(self) -> str:
        return self.config.description

    def next_stage(self) -> 'Stage | None':
        stages = list(Stage)
        idx = stages.index(self)
        if idx < len(stages) - 1:
            return stages[idx + 1]
        return None

    def previous_stage(self) -> 'Stage | None':
        stages = list(Stage)
        idx = stages.index(self)
        if idx > 0:
            return stages[idx - 1]
        return None


_STAGE_CONFIGS: dict[Stage, StageConfig] = {
    Stage.PREP: StageConfig(
        description="Readiness assessment, skill tracking, market research",
        key_activities=[
            "readiness_assessment",
            "skill_tracking",
            "market_research",
            "career_positioning",
        ],
        required_inputs=["user_profile", "current_skills", "market_data"],
        outputs=["readiness_score", "skill_gaps", "market_opportunities"],
    ),
    Stage.FUNDING: StageConfig(
        description="Cash flow analysis, debt strategy, LLC setup, funding sources",
        key_activities=[
            "cash_flow_analysis",
            "debt_strategy",
            "llc_setup",
            "funding_sources_identification",
            "mortgage_evaluation",
        ],
        required_inputs=["income_data", "expense_data", "debt_data", "credit_data"],
        outputs=["available_capital", "funding_plan", "debt_strategy"],
    ),
    Stage.STRATEGY: StageConfig(
        description="Market vision, entry/exit analysis, risk assessment",
        key_activities=[
            "market_vision_analysis",
            "entry_exit_analysis",
            "risk_assessment",
            "sector_rotation_analysis",
        ],
        required_inputs=["market_data", "portfolio_data", "risk_profile"],
        outputs=["investment_strategy", "entry_points", "exit_points", "risk_plan"],
    ),
    Stage.INVESTMENT: StageConfig(
        description="Execute investment plans, track positions",
        key_activities=[
            "execute_trades",
            "track_positions",
            "monitor_performance",
            "property_acquisition",
        ],
        required_inputs=["investment_strategy", "available_capital", "market_data"],
        outputs=["executed_positions", "performance_metrics"],
    ),
    Stage.REBALANCING: StageConfig(
        description="Portfolio rebalance, risk adjustment, timing optimization",
        key_activities=[
            "portfolio_rebalance",
            "risk_adjustment",
            "tax_loss_harvesting",
            "timing_optimization",
        ],
        required_inputs=["portfolio_data", "target_allocation", "tax_data"],
        outputs=["rebalance_actions", "tax_savings", "updated_allocation"],
    ),
}
