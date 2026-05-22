"""Scaling strategy agent - wealth snowball effect and growth management."""

import datetime
import logging
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.data.market_data_provider import MarketDataProvider

logger = logging.getLogger(__name__)


@dataclass
class SnowballMetrics:
    """Tracks the wealth snowball effect."""
    total_net_worth: float = 0.0
    monthly_income: float = 0.0
    monthly_passive_income: float = 0.0
    monthly_active_investment: float = 0.0
    monthly_expenses: float = 0.0
    growth_rate_monthly: float = 0.0  # compound growth
    months_tracked: int = 0

    @property
    def passive_income_ratio(self) -> float:
        """What % of expenses are covered by passive income."""
        if self.monthly_expenses <= 0:
            return 0.0
        return (self.monthly_passive_income / self.monthly_expenses) * 100

    @property
    def fire_ratio(self) -> float:
        """Passive income / expenses. >= 1.0 means FIRE achieved."""
        if self.monthly_expenses <= 0:
            return 0.0
        return self.monthly_passive_income / self.monthly_expenses

    @property
    def monthly_savings(self) -> float:
        return self.monthly_income - self.monthly_expenses

    @property
    def savings_rate(self) -> float:
        if self.monthly_income <= 0:
            return 0.0
        return (self.monthly_savings / self.monthly_income) * 100


@dataclass
class ScalingBottleneck:
    """An identified bottleneck in scaling."""
    area: str
    description: str
    severity: int  # 1-10
    suggested_action: str


class ScalingAgent(BaseAgent):
    """Manages skill-to-enterprise transition and wealth compounding strategy."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("scaling_agent", phase, stage)
        self.metrics = SnowballMetrics()
        self.bottlenecks: list[ScalingBottleneck] = []
        self.milestones_hit: list[str] = []
        self.loss_recovery_tracking: dict[str, float] = {}

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")
        portfolio_data = context.get("portfolio_data", {})
        income_data = context.get("income_data", {})

        # Update metrics
        if income_data:
            self.metrics.monthly_income = income_data.get("monthly_income", 0)
            self.metrics.monthly_expenses = income_data.get("monthly_expenses", 0)
            self.metrics.monthly_passive_income = income_data.get("passive_income", 0)
        if portfolio_data:
            self.metrics.total_net_worth = portfolio_data.get("net_worth", 0)
            self.metrics.monthly_active_investment = portfolio_data.get(
                "monthly_investment", 0
            )

        data["net_worth"] = self.metrics.total_net_worth
        data["savings_rate"] = self.metrics.savings_rate
        data["passive_income_ratio"] = self.metrics.passive_income_ratio
        data["fire_ratio"] = self.metrics.fire_ratio
        data["monthly_savings"] = self.metrics.monthly_savings

        # Phase targets
        if config:
            targets = config.wealth_targets
            if self.phase == FirePhase.LEAN:
                target = targets.lean_fire
            elif self.phase == FirePhase.FAT:
                target = targets.fat_fire
            else:
                target = targets.ultimate_fire

            progress = (self.metrics.total_net_worth / target * 100) if target > 0 else 0
            data["phase_target"] = target
            data["phase_progress_pct"] = progress

            if progress >= 100:
                alerts.append(
                    f"MILESTONE: {self.phase.value} target (${target:,.0f}) reached! "
                    f"Consider advancing to next phase."
                )
            elif progress >= 75:
                recommendations.append(
                    f"75% of {self.phase.value} target reached "
                    f"(${self.metrics.total_net_worth:,.0f} of ${target:,.0f}). "
                    f"Begin preparing for phase transition."
                )

            # Time to target estimate
            if self.metrics.monthly_savings > 0:
                remaining = target - self.metrics.total_net_worth
                if remaining > 0:
                    # Simple estimate without compounding
                    months_simple = remaining / self.metrics.monthly_savings
                    # Use historical return from SPY instead of hardcoded 8%
                    annual_return = MarketDataProvider.get_historical_annual_return("SPY", years=10)
                    monthly_return = annual_return / 12
                    if monthly_return > 0:
                        import math
                        try:
                            months_compound = math.log(
                                1 + remaining * monthly_return / self.metrics.monthly_savings
                            ) / math.log(1 + monthly_return)
                        except (ValueError, ZeroDivisionError):
                            months_compound = months_simple
                    else:
                        months_compound = months_simple

                    data["months_to_target_simple"] = months_simple
                    data["months_to_target_compound"] = months_compound
                    data["years_to_target"] = months_compound / 12

                    recommendations.append(
                        f"Estimated {months_compound / 12:.1f} years to "
                        f"{self.phase.value} target (with {annual_return:.1%} annual returns based on SPY 10yr history)"
                    )

        # Snowball analysis
        if self.metrics.passive_income_ratio >= 100:
            recommendations.append(
                "FIRE achieved! Passive income covers all expenses. "
                "Focus on scaling and compounding."
            )
        elif self.metrics.passive_income_ratio >= 50:
            recommendations.append(
                f"Strong snowball: passive income covers "
                f"{self.metrics.passive_income_ratio:.0f}% of expenses. "
                f"Accelerate by reinvesting passive income."
            )
        else:
            recommendations.append(
                f"Build snowball: passive income only {self.metrics.passive_income_ratio:.0f}% "
                f"of expenses. Focus on income-producing assets."
            )

        # Bottleneck analysis
        severe_bottlenecks = [b for b in self.bottlenecks if b.severity >= 7]
        for bn in severe_bottlenecks:
            alerts.append(
                f"Scaling bottleneck ({bn.area}): {bn.description}. "
                f"Action: {bn.suggested_action}"
            )

        # Loss recovery tracking
        for position, loss_pct in self.loss_recovery_tracking.items():
            if loss_pct < -20:
                alerts.append(
                    f"Loss recovery needed: {position} down {loss_pct:.1f}%. "
                    f"Evaluate cut-loss vs average-down strategy."
                )

        # Phase-specific scaling advice
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                "Scaling priority: Maximize W2 income and savings rate. "
                "Build foundation before scaling."
            )
        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Scaling priority: Diversify income streams. "
                "Real estate cash flow + stock growth + career advancement."
            )
        else:
            recommendations.append(
                "Scaling priority: Build enterprise value. "
                "Transition from earned income to equity and enterprise ownership."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_bottleneck(self, bottleneck: ScalingBottleneck) -> None:
        self.bottlenecks.append(bottleneck)

    def track_loss(self, position: str, loss_pct: float) -> None:
        self.loss_recovery_tracking[position] = loss_pct
