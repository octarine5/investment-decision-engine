"""Real estate tracking agent - property opportunities, house hacking, LLC management."""

import datetime
import logging
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.data.real_estate_provider import RealEstateProvider

logger = logging.getLogger(__name__)


@dataclass
class Property:
    """Represents a real estate property or opportunity."""
    address: str
    market: str
    price: float
    estimated_rent: float
    property_type: str = "single_family"
    is_remote_market: bool = False
    owned: bool = False
    llc_owned: bool = False
    mortgage_rate: float = 0.0
    mortgage_balance: float = 0.0
    down_payment_pct: float = 20.0

    @property
    def monthly_mortgage(self) -> float:
        if self.mortgage_balance <= 0 or self.mortgage_rate <= 0:
            return 0.0
        monthly_rate = self.mortgage_rate / 12
        n_payments = 360  # 30-year
        if monthly_rate == 0:
            return self.mortgage_balance / n_payments
        return self.mortgage_balance * (
            monthly_rate * (1 + monthly_rate) ** n_payments
        ) / ((1 + monthly_rate) ** n_payments - 1)

    @property
    def cap_rate(self) -> float:
        if self.price <= 0:
            return 0.0
        annual_rent = self.estimated_rent * 12
        annual_expenses = annual_rent * 0.35  # rough 35% expense ratio
        noi = annual_rent - annual_expenses
        return (noi / self.price) * 100

    @property
    def cash_on_cash_return(self) -> float:
        down_payment = self.price * (self.down_payment_pct / 100)
        if down_payment <= 0:
            return 0.0
        annual_rent = self.estimated_rent * 12
        annual_expenses = annual_rent * 0.35
        annual_mortgage = self.monthly_mortgage * 12
        cash_flow = annual_rent - annual_expenses - annual_mortgage
        return (cash_flow / down_payment) * 100


class RealEstateTracker(BaseAgent):
    """Tracks real estate opportunities and house hacking portfolio."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("real_estate_tracker", phase, stage)
        self.properties: list[Property] = []
        self.opportunities: list[Property] = []
        self.target_markets: list[str] = []

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")
        market_data = context.get("real_estate_market", {})

        owned = [p for p in self.properties if p.owned]
        data["owned_properties"] = len(owned)
        data["total_portfolio_value"] = sum(p.price for p in owned)
        data["total_monthly_rent"] = sum(p.estimated_rent for p in owned)
        data["total_monthly_mortgage"] = sum(p.monthly_mortgage for p in owned)
        data["net_monthly_cashflow"] = (
            data["total_monthly_rent"] * 0.65 - data["total_monthly_mortgage"]
        )

        # Avg cap rate
        cap_rates = [p.cap_rate for p in owned if p.cap_rate > 0]
        data["avg_cap_rate"] = sum(cap_rates) / len(cap_rates) if cap_rates else 0.0

        # Phase-specific targets
        if self.phase == FirePhase.LEAN:
            target_count = 1
            if len(owned) == 0:
                recommendations.append(
                    "Priority: Find primary home. Focus on areas with appreciation "
                    "potential and reasonable commute."
                )
            elif len(owned) >= 1:
                recommendations.append(
                    "Primary home secured. Evaluate for house-hacking potential "
                    "(ADU, room rental)."
                )
        elif self.phase == FirePhase.FAT:
            target_count = config.real_estate_config.target_properties_fat if config else 10
            remaining = target_count - len(owned)
            if remaining > 0:
                recommendations.append(
                    f"House hacking target: {target_count} properties. "
                    f"Need {remaining} more. Acquire through LLC."
                )
                recommendations.append(
                    "Prioritize markets with strong rent-to-price ratios (>0.8% monthly)"
                )
            if not any(p.llc_owned for p in owned) and len(owned) > 1:
                alerts.append("Multiple properties without LLC protection. Set up LLC immediately.")
        else:  # ULTIMATE
            target_count = 20
            recommendations.append(
                "Consider commercial real estate and multi-family developments"
            )
            recommendations.append(
                "Evaluate real estate syndication opportunities for passive income"
            )

        data["target_properties"] = target_count
        data["properties_to_target"] = max(0, target_count - len(owned))

        # Evaluate opportunities
        for opp in self.opportunities:
            if opp.cap_rate >= 6.0:
                recommendations.append(
                    f"Strong opportunity: {opp.address} in {opp.market} "
                    f"(cap rate: {opp.cap_rate:.1f}%, CoC: {opp.cash_on_cash_return:.1f}%)"
                )
            if opp.is_remote_market:
                alerts.append(
                    f"Remote market property {opp.address} - ensure local property "
                    f"management is in place"
                )

        # Refinance check — use real mortgage rates
        current_rates = RealEstateProvider.get_current_mortgage_rate_threshold()
        for prop in owned:
            if prop.mortgage_rate > 0 and prop.mortgage_rate > current_rates:
                if prop.mortgage_rate - current_rates >= 0.75:
                    recommendations.append(
                        f"Refinance opportunity: {prop.address} "
                        f"(current: {prop.mortgage_rate:.2f}%, market: {current_rates:.2f}%)"
                    )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_property(self, prop: Property) -> None:
        self.properties.append(prop)

    def add_opportunity(self, prop: Property) -> None:
        self.opportunities.append(prop)

    def portfolio_summary(self) -> dict:
        owned = [p for p in self.properties if p.owned]
        return {
            "total_properties": len(owned),
            "total_value": sum(p.price for p in owned),
            "total_equity": sum(p.price - p.mortgage_balance for p in owned),
            "monthly_cashflow": sum(
                p.estimated_rent * 0.65 - p.monthly_mortgage for p in owned
            ),
            "llc_properties": sum(1 for p in owned if p.llc_owned),
        }
