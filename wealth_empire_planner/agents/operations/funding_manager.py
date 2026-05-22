"""Funding management agent - cash flow, debt strategy, LLC funding, mortgage analysis."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class DebtItem:
    """A debt obligation."""
    name: str
    balance: float
    interest_rate: float
    monthly_payment: float
    debt_type: str = "other"  # mortgage, student, auto, credit, heloc, other
    tax_deductible: bool = False

    @property
    def annual_interest(self) -> float:
        return self.balance * self.interest_rate

    @property
    def payoff_months(self) -> float:
        if self.monthly_payment <= 0:
            return float("inf")
        if self.interest_rate <= 0:
            return self.balance / self.monthly_payment
        monthly_rate = self.interest_rate / 12
        import math
        try:
            return -math.log(1 - self.balance * monthly_rate / self.monthly_payment) / math.log(1 + monthly_rate)
        except (ValueError, ZeroDivisionError):
            return float("inf")


@dataclass
class FundingSource:
    """A potential funding source."""
    name: str
    available_amount: float
    interest_rate: float = 0.0  # cost of capital
    source_type: str = "savings"  # savings, heloc, margin, loc, partner
    accessible: bool = True


class FundingManager(BaseAgent):
    """Manages cash flow analysis, debt strategy, and funding capacity."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("funding_manager", phase, stage)
        self.debts: list[DebtItem] = []
        self.funding_sources: list[FundingSource] = []
        self.cash_reserves: float = 0.0
        self.monthly_income: float = 0.0
        self.monthly_expenses: float = 0.0

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")

        # Debt analysis
        total_debt = sum(d.balance for d in self.debts)
        total_monthly_debt = sum(d.monthly_payment for d in self.debts)
        total_annual_interest = sum(d.annual_interest for d in self.debts)
        high_interest = [d for d in self.debts if d.interest_rate > 0.07]

        data["total_debt"] = total_debt
        data["monthly_debt_service"] = total_monthly_debt
        data["annual_interest_cost"] = total_annual_interest

        # Debt-to-income
        if self.monthly_income > 0:
            dti = total_monthly_debt / self.monthly_income
            data["debt_to_income"] = dti
            if dti > 0.43:
                alerts.append(
                    f"DTI ratio {dti:.0%} exceeds conventional lending limit (43%). "
                    f"Reduce debt before seeking new financing."
                )
            elif dti > 0.36:
                alerts.append(
                    f"DTI ratio {dti:.0%} approaching limit. "
                    f"May impact ability to secure new mortgages."
                )

        # High interest debt alert
        if high_interest:
            total_hi = sum(d.balance for d in high_interest)
            alerts.append(
                f"High-interest debt: ${total_hi:,.0f} at >7%. "
                f"Paying this off likely beats market returns."
            )
            # Debt avalanche recommendation
            high_interest.sort(key=lambda d: d.interest_rate, reverse=True)
            for d in high_interest[:2]:
                recommendations.append(
                    f"Priority payoff: {d.name} (${d.balance:,.0f} at "
                    f"{d.interest_rate:.1%}). Payoff in ~{d.payoff_months:.0f} months."
                )

        # Cash flow analysis
        monthly_free_cash = self.monthly_income - self.monthly_expenses - total_monthly_debt
        data["monthly_free_cash"] = monthly_free_cash
        data["annual_free_cash"] = monthly_free_cash * 12
        data["cash_reserves"] = self.cash_reserves

        if monthly_free_cash < 0:
            alerts.append(
                f"NEGATIVE CASH FLOW: -${abs(monthly_free_cash):,.0f}/month. "
                f"Immediate cost reduction needed."
            )
        elif monthly_free_cash < 2000:
            alerts.append(
                f"Low free cash flow: ${monthly_free_cash:,.0f}/month. "
                f"Limited investment capacity."
            )

        # Funding capacity
        total_available = sum(
            f.available_amount for f in self.funding_sources if f.accessible
        )
        data["total_available_funding"] = total_available
        data["funding_sources"] = len(self.funding_sources)

        cheapest_funding = sorted(
            [f for f in self.funding_sources if f.accessible and f.available_amount > 0],
            key=lambda f: f.interest_rate,
        )
        if cheapest_funding:
            cheapest = cheapest_funding[0]
            data["cheapest_funding"] = {
                "name": cheapest.name,
                "amount": cheapest.available_amount,
                "rate": cheapest.interest_rate,
            }

        # Phase-specific funding strategy
        if self.phase == FirePhase.LEAN:
            # Emergency fund check
            monthly_needs = self.monthly_expenses + total_monthly_debt
            emergency_months = self.cash_reserves / monthly_needs if monthly_needs > 0 else 0
            data["emergency_fund_months"] = emergency_months

            if emergency_months < 6:
                alerts.append(
                    f"Emergency fund: {emergency_months:.1f} months "
                    f"(target: 6 months = ${monthly_needs * 6:,.0f})"
                )

            recommendations.append(
                "Funding priority: Emergency fund -> High-interest debt -> "
                "Index fund DCA -> Primary home down payment"
            )

        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Leverage strategy: Use low-interest debt (mortgages) for real estate. "
                "Maintain cash reserves for 3-6 months of all property expenses."
            )
            mortgage_count = sum(1 for d in self.debts if d.debt_type == "mortgage")
            if mortgage_count > 0:
                recommendations.append(
                    f"Current mortgages: {mortgage_count}. "
                    f"Evaluate refinance opportunities and HELOC for next property."
                )
            if config and config.real_estate_config.use_llc:
                recommendations.append(
                    "Fund LLC properly: Separate business accounts, "
                    "maintain capital reserves per property."
                )

        else:  # ULTIMATE
            recommendations.append(
                "Funding strategy: Leverage portfolio for margin lending, "
                "use LP structures for larger deals."
            )
            recommendations.append(
                "Consider securities-backed lines of credit for tax-efficient liquidity"
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_debt(self, debt: DebtItem) -> None:
        self.debts.append(debt)

    def add_funding_source(self, source: FundingSource) -> None:
        self.funding_sources.append(source)
