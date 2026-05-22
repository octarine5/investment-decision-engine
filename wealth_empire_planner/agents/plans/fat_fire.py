"""Fat FIRE action plan - aggressive scaling phase."""

import datetime
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.core.config import Config
from agents.tracking.stock_tracker import StockTracker
from agents.tracking.real_estate_tracker import RealEstateTracker
from agents.tracking.preipo_tracker import PreIPOTracker
from agents.tracking.readiness_tracker import ReadinessTracker
from agents.tracking.market_tracker import MarketTracker
from agents.operations.cost_manager import CostManager
from agents.operations.funding_manager import FundingManager
from agents.operations.network_manager import NetworkManager
from agents.operations.tax_optimizer import TaxOptimizer
from agents.strategy.scaling import ScalingAgent
from agents.strategy.rebalance import RebalanceAgent
from agents.strategy.risk_management import RiskManager
from agents.strategy.entry_exit import EntryExitAgent


class FatFirePlan(BaseAgent):
    """Orchestrates agents for Fat FIRE: career domination, real estate empire, pre-IPO."""

    def __init__(self, stage: Stage = Stage.STRATEGY):
        super().__init__("fat_fire_plan", FirePhase.FAT, stage)
        self.stock_tracker = StockTracker(FirePhase.FAT, stage)
        self.real_estate_tracker = RealEstateTracker(FirePhase.FAT, stage)
        self.preipo_tracker = PreIPOTracker(FirePhase.FAT, stage)
        self.readiness_tracker = ReadinessTracker(FirePhase.FAT, stage)
        self.market_tracker = MarketTracker(FirePhase.FAT, stage)
        self.cost_manager = CostManager(FirePhase.FAT, stage)
        self.funding_manager = FundingManager(FirePhase.FAT, stage)
        self.network_manager = NetworkManager(FirePhase.FAT, stage)
        self.tax_optimizer = TaxOptimizer(FirePhase.FAT, stage)
        self.scaling_agent = ScalingAgent(FirePhase.FAT, stage)
        self.rebalance_agent = RebalanceAgent(FirePhase.FAT, stage)
        self.risk_manager = RiskManager(FirePhase.FAT, stage)
        self.entry_exit_agent = EntryExitAgent(FirePhase.FAT, stage)
        self._agents: list[BaseAgent] = [
            self.stock_tracker,
            self.real_estate_tracker,
            self.preipo_tracker,
            self.readiness_tracker,
            self.market_tracker,
            self.cost_manager,
            self.funding_manager,
            self.network_manager,
            self.tax_optimizer,
            self.scaling_agent,
            self.rebalance_agent,
            self.risk_manager,
            self.entry_exit_agent,
        ]

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        all_recommendations: list[str] = []
        all_alerts: list[str] = []
        agent_results: dict[str, Any] = {}

        for agent in self._agents:
            result = await agent.safe_analyze(context)
            agent_results[agent.name] = {
                "status": result.status.value,
                "recommendations": result.recommendations,
                "alerts": result.alerts,
                "data": result.data,
            }
            all_recommendations.extend(result.recommendations)
            all_alerts.extend(result.alerts)

        plan_recommendations: list[str] = [
            "=== FAT FIRE ACTION PLAN ===",
            "1. CAREER: Dominate role. Target senior staff / principal. "
            "Build internal visibility and impact.",
            "2. REAL ESTATE: Acquire properties through LLC. Target 10 "
            "house-hacking properties. Focus on cash flow markets.",
            "3. PRE-IPO: Actively evaluate pre-IPO candidates. "
            "Use network for deal flow. Limit to 10% portfolio allocation.",
            "4. STOCKS: Increase growth stock allocation (40-50%). "
            "Active sector rotation based on market vision.",
            "5. NETWORK: Build investor and founder relationships. "
            "Target 300+ quality connections.",
            "6. SCALING: Monitor snowball effect. Reinvest all passive income. "
            "Diversify income streams.",
        ]

        # Cross-agent coordination
        # Funding affects real estate capacity
        funding_data = agent_results.get("funding_manager", {}).get("data", {})
        re_data = agent_results.get("real_estate_tracker", {}).get("data", {})
        if funding_data.get("monthly_free_cash", 0) < 5000 and re_data.get("properties_to_target", 0) > 0:
            all_alerts.append(
                "Funding constraint: Low free cash flow limits real estate acquisition pace. "
                "Focus on refinancing or increasing income before next property."
            )

        config = context.get("config")
        if config:
            net_worth = context.get("net_worth", 0)
            target = config.wealth_targets.fat_fire
            progress = (net_worth / target * 100) if target > 0 else 0
            if net_worth >= target:
                all_alerts.append(
                    f"PHASE TRANSITION: Net worth ${net_worth:,.0f} >= "
                    f"Fat FIRE target ${target:,.0f}. Ready for Ultimate FIRE!"
                )

        data = {
            "phase": "fat_fire",
            "agent_results": agent_results,
            "agents_run": len(self._agents),
            "total_recommendations": len(all_recommendations),
            "total_alerts": len(all_alerts),
        }

        combined_recs = plan_recommendations + all_recommendations
        return self._make_result(AgentStatus.COMPLETED, data, combined_recs, all_alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []
