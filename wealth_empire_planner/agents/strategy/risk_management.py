"""Risk management agent - age-adjusted risk assessment and fallback strategies."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class RiskProfile:
    """User's risk profile."""
    age: int = 30
    dependents: int = 1
    emergency_fund_months: float = 0.0
    insurance_coverage: bool = False
    debt_to_income: float = 0.0
    risk_tolerance_override: str | None = None

    @property
    def age_risk_factor(self) -> float:
        """Lower is more conservative. Young = higher risk tolerance."""
        if self.age < 30:
            return 0.9
        elif self.age < 40:
            return 0.75
        elif self.age < 50:
            return 0.6
        elif self.age < 60:
            return 0.4
        return 0.25

    @property
    def recommended_equity_pct(self) -> float:
        """Classic age-based equity allocation."""
        return max(20, min(90, 110 - self.age))


@dataclass
class LossScenario:
    """Models a potential loss scenario."""
    name: str
    probability: float  # 0-1
    max_loss_pct: float
    affected_assets: list[str] = field(default_factory=list)
    mitigation: str = ""

    @property
    def expected_loss_pct(self) -> float:
        return self.probability * self.max_loss_pct


class RiskManager(BaseAgent):
    """Manages risk assessment, loss scenarios, and fallback strategies."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("risk_manager", phase, stage)
        self.risk_profile = RiskProfile()
        self.loss_scenarios: list[LossScenario] = []
        self.cut_loss_thresholds: dict[str, float] = {}

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")
        portfolio = context.get("portfolio", {})
        positions = context.get("positions", {})

        # Risk profile assessment
        data["age_risk_factor"] = self.risk_profile.age_risk_factor
        data["recommended_equity_pct"] = self.risk_profile.recommended_equity_pct

        # Phase risk tolerance
        phase_risk = {
            FirePhase.LEAN: {"level": "moderate", "max_single_position_pct": 15},
            FirePhase.FAT: {"level": "high", "max_single_position_pct": 25},
            FirePhase.ULTIMATE: {"level": "ultra_high", "max_single_position_pct": 40},
        }
        risk_config = phase_risk[self.phase]
        data["phase_risk_level"] = risk_config["level"]
        data["max_single_position_pct"] = risk_config["max_single_position_pct"]

        # Emergency fund check
        if self.risk_profile.emergency_fund_months < 6:
            alerts.append(
                f"Emergency fund insufficient: {self.risk_profile.emergency_fund_months:.1f} "
                f"months (target: 6 months minimum). Build this before aggressive investing."
            )
        elif self.risk_profile.emergency_fund_months < 3:
            alerts.append(
                "CRITICAL: Emergency fund below 3 months. Halt new investments "
                "until emergency fund is built."
            )

        # Concentration risk
        total_value = sum(positions.values()) if positions else 0
        if total_value > 0:
            for symbol, value in positions.items():
                pct = (value / total_value) * 100
                if pct > risk_config["max_single_position_pct"]:
                    alerts.append(
                        f"Concentration risk: {symbol} is {pct:.1f}% of portfolio "
                        f"(max: {risk_config['max_single_position_pct']}%). Reduce position."
                    )

        # Debt-to-income check
        if self.risk_profile.debt_to_income > 0.4:
            alerts.append(
                f"Debt-to-income ratio high ({self.risk_profile.debt_to_income:.0%}). "
                f"Reduce debt before increasing leveraged positions."
            )

        # Loss scenario analysis
        total_expected_loss = sum(s.expected_loss_pct for s in self.loss_scenarios)
        data["total_expected_loss_pct"] = total_expected_loss
        data["scenario_count"] = len(self.loss_scenarios)

        high_risk_scenarios = [
            s for s in self.loss_scenarios
            if s.expected_loss_pct > 5
        ]
        for scenario in high_risk_scenarios:
            alerts.append(
                f"Risk scenario: {scenario.name} - "
                f"Expected loss: {scenario.expected_loss_pct:.1f}% "
                f"(prob: {scenario.probability:.0%}, max: {scenario.max_loss_pct:.1f}%). "
                f"Mitigation: {scenario.mitigation or 'None defined'}"
            )

        # Cut-loss threshold enforcement
        for symbol, threshold in self.cut_loss_thresholds.items():
            current_loss = context.get("position_gains", {}).get(symbol, 0)
            if current_loss <= threshold:
                alerts.append(
                    f"CUT-LOSS TRIGGERED: {symbol} at {current_loss:.1f}% "
                    f"(threshold: {threshold:.1f}%). Execute sell order."
                )

        # Fallback strategy
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                "Fallback strategy: Maintain job security as primary safety net. "
                "Keep 6-month emergency fund in high-yield savings."
            )
        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Fallback strategy: Real estate cash flow provides income floor. "
                "Maintain refinance-ready credit profile."
            )
            if not self.risk_profile.insurance_coverage:
                alerts.append(
                    "No umbrella insurance detected. Required for real estate portfolio "
                    "liability protection."
                )
        else:
            recommendations.append(
                "Fallback strategy: Diversified income streams. "
                "Enterprise value + real estate + portfolio provide triple safety net."
            )

        # Age-adjusted recommendations
        if self.risk_profile.age > 45 and self.phase == FirePhase.ULTIMATE:
            recommendations.append(
                "Age consideration: Begin shifting 5% annually from ultra-high risk "
                "to income-producing assets."
            )

        recommendations.append(
            f"Recommended equity allocation for age {self.risk_profile.age}: "
            f"{self.risk_profile.recommended_equity_pct:.0f}%"
        )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_scenario(self, scenario: LossScenario) -> None:
        self.loss_scenarios.append(scenario)

    def set_cut_loss(self, symbol: str, threshold: float) -> None:
        self.cut_loss_thresholds[symbol] = threshold
