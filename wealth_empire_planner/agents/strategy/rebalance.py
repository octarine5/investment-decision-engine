"""Rebalancing agent - portfolio allocation analysis and rebalancing recommendations."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class AllocationTarget:
    """Target allocation for an asset class."""
    asset_class: str
    target_pct: float
    current_pct: float = 0.0
    tolerance_pct: float = 5.0  # acceptable deviation

    @property
    def deviation(self) -> float:
        return self.current_pct - self.target_pct

    @property
    def needs_rebalance(self) -> bool:
        return abs(self.deviation) > self.tolerance_pct

    @property
    def action(self) -> str:
        if self.deviation > self.tolerance_pct:
            return "sell"
        elif self.deviation < -self.tolerance_pct:
            return "buy"
        return "hold"


# Phase-specific target allocations
PHASE_ALLOCATIONS: dict[FirePhase, dict[str, float]] = {
    FirePhase.LEAN: {
        "index_funds": 50.0,
        "growth_stocks": 20.0,
        "bonds": 15.0,
        "cash": 10.0,
        "alternatives": 5.0,
    },
    FirePhase.FAT: {
        "index_funds": 25.0,
        "growth_stocks": 30.0,
        "real_estate": 25.0,
        "preipo": 10.0,
        "cash": 5.0,
        "alternatives": 5.0,
    },
    FirePhase.ULTIMATE: {
        "index_funds": 15.0,
        "growth_stocks": 20.0,
        "real_estate": 20.0,
        "preipo": 15.0,
        "private_equity": 15.0,
        "enterprise": 10.0,
        "cash": 5.0,
    },
}


class RebalanceAgent(BaseAgent):
    """Analyzes portfolio allocation and recommends rebalancing actions."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("rebalance_agent", phase, stage)
        self.allocations: list[AllocationTarget] = []
        self.last_rebalance: datetime.date | None = None
        self._init_targets()

    def _init_targets(self) -> None:
        targets = PHASE_ALLOCATIONS.get(self.phase, PHASE_ALLOCATIONS[FirePhase.LEAN])
        self.allocations = [
            AllocationTarget(asset_class=ac, target_pct=pct)
            for ac, pct in targets.items()
        ]

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        portfolio = context.get("portfolio", {})
        total_value = context.get("total_portfolio_value", 0)
        tax_data = context.get("tax_data", {})

        # Update current allocations from portfolio data
        if total_value > 0:
            for alloc in self.allocations:
                class_value = portfolio.get(alloc.asset_class, 0)
                alloc.current_pct = (class_value / total_value) * 100

        # Determine what needs rebalancing
        needs_rebalance = [a for a in self.allocations if a.needs_rebalance]
        data["total_value"] = total_value
        data["allocations"] = {
            a.asset_class: {
                "target": a.target_pct,
                "current": a.current_pct,
                "deviation": a.deviation,
                "action": a.action,
            }
            for a in self.allocations
        }
        data["needs_rebalance"] = len(needs_rebalance) > 0

        if not needs_rebalance:
            recommendations.append(
                "Portfolio within tolerance bands. No rebalancing needed."
            )
        else:
            for alloc in needs_rebalance:
                dollar_amount = abs(alloc.deviation) / 100 * total_value
                if alloc.action == "sell":
                    recommendations.append(
                        f"SELL: Reduce {alloc.asset_class} by {abs(alloc.deviation):.1f}% "
                        f"(~${dollar_amount:,.0f}). "
                        f"Current: {alloc.current_pct:.1f}%, Target: {alloc.target_pct:.1f}%"
                    )
                elif alloc.action == "buy":
                    recommendations.append(
                        f"BUY: Increase {alloc.asset_class} by {abs(alloc.deviation):.1f}% "
                        f"(~${dollar_amount:,.0f}). "
                        f"Current: {alloc.current_pct:.1f}%, Target: {alloc.target_pct:.1f}%"
                    )

        # Tax-loss harvesting check
        current_month = datetime.date.today().month
        if current_month >= 10:
            recommendations.append(
                "Q4 tax-loss harvesting window open. Review positions with losses "
                "for tax optimization before year-end."
            )

        # Check positions that could trigger wash sale
        if tax_data.get("recent_sells"):
            for sell in tax_data["recent_sells"]:
                sell_date = sell.get("date")
                if sell_date:
                    days_since = (datetime.date.today() - sell_date).days
                    if days_since < 30:
                        alerts.append(
                            f"Wash sale risk: {sell.get('symbol', '?')} sold "
                            f"{days_since} days ago. Wait {30 - days_since} more days "
                            f"before repurchasing."
                        )

        # Rebalance timing
        rebalance_freq = 90
        if context.get("config") and hasattr(context["config"], "stock_config"):
            rebalance_freq = context["config"].stock_config.rebalance_frequency_days

        if self.last_rebalance:
            days_since = (datetime.date.today() - self.last_rebalance).days
            data["days_since_rebalance"] = days_since
            if days_since >= rebalance_freq and needs_rebalance:
                alerts.append(
                    f"Rebalance overdue: {days_since} days since last rebalance "
                    f"(target: every {rebalance_freq} days)"
                )
        else:
            data["days_since_rebalance"] = None
            if needs_rebalance:
                alerts.append("No rebalance history. Initial rebalancing recommended.")

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def mark_rebalanced(self) -> None:
        self.last_rebalance = datetime.date.today()

    def update_phase(self, new_phase: FirePhase) -> None:
        self.phase = new_phase
        self._init_targets()
