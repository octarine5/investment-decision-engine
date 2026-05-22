"""Pre-IPO tracking agent - monitors pre-IPO candidates and evaluates opportunities."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class PreIPOCandidate:
    """Represents a pre-IPO company being tracked."""
    company_name: str
    sector: str
    estimated_valuation: float
    funding_round: str
    estimated_ipo_date: datetime.date | None = None
    domain_relevance: float = 0.0  # 0-1 how relevant to user's expertise
    growth_score: float = 0.0  # 0-10
    risk_score: float = 0.0  # 0-10 (higher = riskier)
    investment_amount: float = 0.0
    notes: str = ""

    @property
    def risk_adjusted_score(self) -> float:
        if self.risk_score == 0:
            return self.growth_score
        return self.growth_score * (1 - self.risk_score / 20)

    @property
    def months_to_ipo(self) -> int | None:
        if not self.estimated_ipo_date:
            return None
        delta = self.estimated_ipo_date - datetime.date.today()
        return max(0, delta.days // 30)


class PreIPOTracker(BaseAgent):
    """Tracks pre-IPO company candidates and evaluates investment opportunities."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("preipo_tracker", phase, stage)
        self.candidates: list[PreIPOCandidate] = []
        self.invested: list[PreIPOCandidate] = []
        self.max_positions: int = 5
        self.risk_allocation_pct: float = 10.0

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")
        user_skills = context.get("user_skills", [])
        portfolio_value = context.get("portfolio_value", 0)

        if config and hasattr(config, "preipo_config"):
            self.max_positions = config.preipo_config.max_positions
            self.risk_allocation_pct = config.preipo_config.risk_allocation_pct

        # Current allocation
        total_invested = sum(c.investment_amount for c in self.invested)
        max_allocation = portfolio_value * (self.risk_allocation_pct / 100)
        remaining_allocation = max(0, max_allocation - total_invested)

        data["total_invested"] = total_invested
        data["max_allocation"] = max_allocation
        data["remaining_allocation"] = remaining_allocation
        data["active_positions"] = len(self.invested)
        data["candidates_tracked"] = len(self.candidates)

        # Phase-specific risk tolerance
        if self.phase == FirePhase.LEAN:
            risk_threshold = 5.0
            recommendations.append(
                "Lean FIRE: Focus on learning about pre-IPO space. "
                "Limit actual investments to paper tracking."
            )
        elif self.phase == FirePhase.FAT:
            risk_threshold = 7.0
            if len(self.invested) < self.max_positions:
                recommendations.append(
                    f"Fat FIRE: Actively seek pre-IPO opportunities. "
                    f"{self.max_positions - len(self.invested)} position slots available."
                )
        else:  # ULTIMATE
            risk_threshold = 9.0
            recommendations.append(
                "Ultimate FIRE: Maximize pre-IPO exposure. "
                "Leverage network for deal flow access."
            )
            recommendations.append(
                "Consider joining company advisory boards for equity compensation."
            )

        data["risk_threshold"] = risk_threshold

        # Evaluate candidates
        top_candidates = sorted(
            self.candidates,
            key=lambda c: c.risk_adjusted_score,
            reverse=True,
        )

        for candidate in top_candidates[:5]:
            if candidate.risk_score > risk_threshold:
                alerts.append(
                    f"{candidate.company_name}: Risk score ({candidate.risk_score:.1f}) "
                    f"exceeds threshold ({risk_threshold:.1f}) for current phase"
                )
                continue

            if candidate.domain_relevance >= 0.7:
                recommendations.append(
                    f"Strong domain match: {candidate.company_name} ({candidate.sector}) - "
                    f"Growth: {candidate.growth_score:.1f}/10, "
                    f"Risk: {candidate.risk_score:.1f}/10"
                )

            if candidate.months_to_ipo is not None and candidate.months_to_ipo <= 6:
                alerts.append(
                    f"{candidate.company_name} approaching IPO "
                    f"(~{candidate.months_to_ipo} months). Evaluate final position."
                )

        # Check invested positions
        for position in self.invested:
            if position.months_to_ipo is not None and position.months_to_ipo <= 3:
                alerts.append(
                    f"INVESTED: {position.company_name} IPO imminent "
                    f"(~{position.months_to_ipo} months). Prepare exit strategy."
                )

        if remaining_allocation <= 0 and len(self.candidates) > 0:
            alerts.append(
                f"Pre-IPO allocation fully used (${total_invested:,.0f} of "
                f"${max_allocation:,.0f}). No room for new positions."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_candidate(self, candidate: PreIPOCandidate) -> None:
        self.candidates.append(candidate)

    def invest(self, candidate: PreIPOCandidate, amount: float) -> None:
        candidate.investment_amount = amount
        self.invested.append(candidate)
        if candidate in self.candidates:
            self.candidates.remove(candidate)
