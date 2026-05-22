"""Tax optimization agent - tax efficiency, harvesting, LLC benefits."""

import datetime
import logging
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.data.tax_data_provider import TaxDataProvider

logger = logging.getLogger(__name__)


@dataclass
class TaxPosition:
    """A position's tax implications."""
    symbol: str
    cost_basis: float
    current_value: float
    holding_period_days: int
    account_type: str = "taxable"  # taxable, ira, roth, 401k

    @property
    def gain_loss(self) -> float:
        return self.current_value - self.cost_basis

    @property
    def is_long_term(self) -> bool:
        return self.holding_period_days >= 365

    @property
    def tax_rate_estimate(self) -> float:
        if self.account_type in ("roth", "401k", "ira"):
            return 0.0
        # Use real tax rates from tax tables
        rates = TaxDataProvider.get_capital_gains_rates(income=500_000)
        if self.is_long_term:
            return rates["effective_long_term"]
        return rates["effective_short_term"]

    @property
    def estimated_tax(self) -> float:
        if self.gain_loss <= 0:
            return 0.0
        return self.gain_loss * self.tax_rate_estimate


@dataclass
class TaxHarvestCandidate:
    """A candidate for tax-loss harvesting."""
    symbol: str
    unrealized_loss: float
    estimated_tax_savings: float
    replacement_symbol: str | None = None
    wash_sale_risk: bool = False


class TaxOptimizer(BaseAgent):
    """Monitors tax efficiency and recommends optimization strategies."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("tax_optimizer", phase, stage)
        self.tax_positions: list[TaxPosition] = []
        self.harvest_candidates: list[TaxHarvestCandidate] = []
        self.llc_properties: int = 0
        self.estimated_marginal_rate: float = 0.37

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")
        current_month = datetime.date.today().month

        # Load real tax data from context or provider
        tax_context = context.get("tax_data", {})
        tax_info = context.get("tax_info", {})
        filing_status = tax_info.get("filing_status", "married_filing_jointly")
        annual_income = tax_info.get("estimated_annual_income", config.user_profile.income_target if config else 500_000)

        cg_rates = tax_context.get("capital_gains_rates") or TaxDataProvider.get_capital_gains_rates(
            income=annual_income, filing_status=filing_status
        )
        contrib_limits = tax_context.get("contribution_limits") or TaxDataProvider.get_contribution_limits()
        loss_deduction_cap = tax_context.get("loss_deduction_cap", TaxDataProvider.get_loss_deduction_cap())
        section_121 = tax_context.get("section_121_exclusion", TaxDataProvider.get_section_121_exclusion(filing_status))

        self.estimated_marginal_rate = cg_rates.get("effective_short_term", 0.408)

        # Tax position analysis
        total_gains = sum(p.gain_loss for p in self.tax_positions if p.gain_loss > 0)
        total_losses = sum(p.gain_loss for p in self.tax_positions if p.gain_loss < 0)
        net_gain = total_gains + total_losses
        estimated_tax = sum(p.estimated_tax for p in self.tax_positions)

        # Short-term vs long-term
        short_term_gains = sum(
            p.gain_loss for p in self.tax_positions
            if p.gain_loss > 0 and not p.is_long_term and p.account_type == "taxable"
        )
        long_term_gains = sum(
            p.gain_loss for p in self.tax_positions
            if p.gain_loss > 0 and p.is_long_term and p.account_type == "taxable"
        )

        data["total_unrealized_gains"] = total_gains
        data["total_unrealized_losses"] = total_losses
        data["net_gain"] = net_gain
        data["estimated_tax_liability"] = estimated_tax
        data["short_term_gains"] = short_term_gains
        data["long_term_gains"] = long_term_gains

        # Positions approaching long-term threshold
        approaching_lt = [
            p for p in self.tax_positions
            if not p.is_long_term and p.holding_period_days >= 300 and p.gain_loss > 0
        ]
        for pos in approaching_lt:
            days_remaining = 365 - pos.holding_period_days
            st_rate = cg_rates.get("effective_short_term", 0.408)
            lt_rate = cg_rates.get("effective_long_term", 0.238)
            tax_savings = pos.gain_loss * (st_rate - lt_rate)
            recommendations.append(
                f"Hold {pos.symbol} {days_remaining} more days for long-term treatment. "
                f"Estimated tax savings: ${tax_savings:,.0f}"
            )

        # Tax-loss harvesting
        if current_month >= 10:
            alerts.append(
                "Q4 tax-loss harvesting window. Review all positions with unrealized losses."
            )

        harvestable = [
            p for p in self.tax_positions
            if p.gain_loss < -1000 and p.account_type == "taxable"
        ]
        total_harvestable = sum(abs(p.gain_loss) for p in harvestable)
        if total_harvestable > 0:
            tax_savings = min(total_harvestable, total_gains) * self.estimated_marginal_rate
            # Capital loss deduction against ordinary income (from tax tables)
            if total_harvestable > total_gains:
                excess = total_harvestable - total_gains
                tax_savings += min(excess, loss_deduction_cap) * self.estimated_marginal_rate

            data["harvestable_losses"] = total_harvestable
            data["potential_tax_savings"] = tax_savings
            recommendations.append(
                f"Tax-loss harvesting opportunity: ${total_harvestable:,.0f} in harvestable "
                f"losses. Potential tax savings: ${tax_savings:,.0f}"
            )

        # Account type optimization (flag large taxable gains)
        large_gain_threshold = 50_000
        tax_inefficient_in_taxable = [
            p for p in self.tax_positions
            if p.account_type == "taxable" and p.gain_loss > large_gain_threshold
        ]
        if tax_inefficient_in_taxable:
            recommendations.append(
                "Consider holding high-growth positions in tax-advantaged accounts "
                "(Roth IRA, backdoor Roth) for future gains."
            )

        # 401k/IRA maximization — use real contribution limits from tax tables
        limit_401k = contrib_limits.get("401k", 23500)
        limit_ira = contrib_limits.get("roth_ira", 7000)
        limit_hsa = contrib_limits.get("hsa_family", 8550)
        recommendations.append(
            f"Maximize tax-advantaged contributions: 401k (${limit_401k:,}), "
            f"Backdoor Roth IRA (${limit_ira:,}), HSA (${limit_hsa:,} family)"
        )

        # LLC tax benefits
        if self.phase in (FirePhase.FAT, FirePhase.ULTIMATE):
            if self.llc_properties > 0:
                recommendations.append(
                    f"LLC properties ({self.llc_properties}): Ensure cost segregation "
                    f"studies completed for accelerated depreciation."
                )
                recommendations.append(
                    "Review LLC election (S-corp vs partnership) for optimal tax treatment"
                )
            elif self.phase == FirePhase.FAT:
                alerts.append(
                    "No LLC structure detected. Set up LLC for real estate holdings "
                    "to access pass-through deductions and liability protection."
                )

        # Property switch timing — use real Section 121 exclusion from tax tables
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                f"Primary home: Ensure 2-year occupancy for Section 121 exclusion "
                f"(${section_121:,.0f} {filing_status.replace('_', ' ')}) before any house switch."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_tax_position(self, position: TaxPosition) -> None:
        self.tax_positions.append(position)
