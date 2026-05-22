"""Cost management agent - income, expenses, savings rate tracking."""

import datetime
import logging
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.data.user_financial_provider import UserFinancialProvider

logger = logging.getLogger(__name__)


@dataclass
class IncomeSource:
    """An income source."""
    name: str
    amount_annual: float
    income_type: str = "w2"  # w2, 1099, passive, capital_gains
    is_recurring: bool = True

    @property
    def monthly(self) -> float:
        return self.amount_annual / 12


@dataclass
class ExpenseCategory:
    """An expense category."""
    name: str
    amount_monthly: float
    is_fixed: bool = True
    is_essential: bool = True
    reduction_potential: float = 0.0  # 0-1, how much could be reduced

    @property
    def annual(self) -> float:
        return self.amount_monthly * 12


class CostManager(BaseAgent):
    """Tracks income vs costs and identifies optimization opportunities."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("cost_manager", phase, stage)
        self.income_sources: list[IncomeSource] = []
        self.expenses: list[ExpenseCategory] = []

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")

        # Pull targets from config (which can be set via config file or user financials)
        if config:
            target_income = config.user_profile.income_target
            target_costs = config.user_profile.cost_target
        else:
            # Fallback: try to load from user financial data
            financials = UserFinancialProvider.load_financials()
            income_info = financials.get("income", {})
            target_income = income_info.get("monthly_gross", 0) * 12 or 0
            target_costs = income_info.get("monthly_expenses", 0) * 12 or 0

        # Auto-populate income/expenses from user financial data if agent has none
        if not self.income_sources and not self.expenses:
            income_data = context.get("income_data", {})
            monthly_income = income_data.get("monthly_income", 0)
            monthly_expenses = income_data.get("monthly_expenses", 0)
            passive_income = income_data.get("passive_income", 0)
            if monthly_income > 0:
                self.income_sources.append(IncomeSource(
                    name="primary_w2", amount_annual=monthly_income * 12, income_type="w2"
                ))
            if passive_income > 0:
                self.income_sources.append(IncomeSource(
                    name="passive", amount_annual=passive_income * 12, income_type="passive"
                ))
            if monthly_expenses > 0:
                self.expenses.append(ExpenseCategory(
                    name="total_expenses", amount_monthly=monthly_expenses,
                    is_fixed=False, is_essential=True
                ))

        # Income analysis
        total_income = sum(s.amount_annual for s in self.income_sources)
        w2_income = sum(
            s.amount_annual for s in self.income_sources if s.income_type == "w2"
        )
        passive_income = sum(
            s.amount_annual for s in self.income_sources if s.income_type == "passive"
        )

        data["total_annual_income"] = total_income
        data["w2_income"] = w2_income
        data["passive_income"] = passive_income
        data["income_target"] = target_income
        data["income_gap"] = target_income - total_income

        if total_income < target_income:
            gap = target_income - total_income
            recommendations.append(
                f"Income gap: ${gap:,.0f}/year below ${target_income:,.0f} target. "
                f"Strategies: negotiate raise, job hop, add income streams."
            )

        # Expense analysis
        total_expenses = sum(e.amount_monthly for e in self.expenses) * 12
        essential_expenses = sum(
            e.amount_monthly for e in self.expenses if e.is_essential
        ) * 12
        discretionary = total_expenses - essential_expenses

        data["total_annual_expenses"] = total_expenses
        data["essential_expenses"] = essential_expenses
        data["discretionary_expenses"] = discretionary
        data["expense_target"] = target_costs

        if total_expenses > target_costs:
            excess = total_expenses - target_costs
            alerts.append(
                f"Expenses exceed target by ${excess:,.0f}/year "
                f"(${total_expenses:,.0f} vs ${target_costs:,.0f} target)"
            )

        # Savings analysis
        savings = total_income - total_expenses
        savings_rate = (savings / total_income * 100) if total_income > 0 else 0

        data["annual_savings"] = savings
        data["monthly_savings"] = savings / 12
        data["savings_rate"] = savings_rate
        data["monthly_investment_capacity"] = savings / 12

        if savings_rate < 40:
            recommendations.append(
                f"Savings rate {savings_rate:.0f}% is below 40% target for tech IC "
                f"at this income level. Focus on expense reduction."
            )
        elif savings_rate >= 60:
            recommendations.append(
                f"Excellent savings rate ({savings_rate:.0f}%). "
                f"Maximize investment deployment."
            )

        # Cost reduction opportunities
        reducible = [
            e for e in self.expenses
            if e.reduction_potential > 0.1 and not e.is_essential
        ]
        reducible.sort(key=lambda e: e.amount_monthly * e.reduction_potential, reverse=True)

        total_saveable = sum(
            e.amount_monthly * e.reduction_potential for e in reducible
        ) * 12
        if total_saveable > 5000:
            data["potential_annual_savings"] = total_saveable
            recommendations.append(
                f"Potential annual savings identified: ${total_saveable:,.0f}"
            )
            for e in reducible[:3]:
                potential = e.amount_monthly * e.reduction_potential
                recommendations.append(
                    f"  - {e.name}: save ~${potential:,.0f}/month "
                    f"({e.reduction_potential:.0%} reduction potential)"
                )

        # Phase-specific advice
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                "Cost priority: Minimize lifestyle inflation. "
                "Every dollar saved accelerates Lean FIRE timeline."
            )
        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Cost management: Strategic spending on real estate, networking, "
                "and skill development is investment, not expense."
            )
        else:
            recommendations.append(
                "At Ultimate tier, focus on ROI per dollar spent rather than "
                "absolute cost minimization."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_income(self, source: IncomeSource) -> None:
        self.income_sources.append(source)

    def add_expense(self, expense: ExpenseCategory) -> None:
        self.expenses.append(expense)
