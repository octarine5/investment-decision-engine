"""Lean FIRE action plan - foundation building phase."""

import datetime
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.core.config import Config
from agents.tracking.stock_tracker import StockTracker
from agents.tracking.readiness_tracker import ReadinessTracker
from agents.tracking.market_tracker import MarketTracker
from agents.operations.cost_manager import CostManager
from agents.operations.tax_optimizer import TaxOptimizer
from agents.operations.time_manager import TimeManager
from agents.strategy.rebalance import RebalanceAgent
from agents.strategy.entry_exit import EntryExitAgent


class LeanFirePlan(BaseAgent):
    """Orchestrates agents for Lean FIRE: job security, basic investments, primary home."""

    def __init__(self, stage: Stage = Stage.PREP):
        super().__init__("lean_fire_plan", FirePhase.LEAN, stage)
        self.stock_tracker = StockTracker(FirePhase.LEAN, stage)
        self.readiness_tracker = ReadinessTracker(FirePhase.LEAN, stage)
        self.market_tracker = MarketTracker(FirePhase.LEAN, stage)
        self.cost_manager = CostManager(FirePhase.LEAN, stage)
        self.tax_optimizer = TaxOptimizer(FirePhase.LEAN, stage)
        self.time_manager = TimeManager(FirePhase.LEAN, stage)
        self.rebalance_agent = RebalanceAgent(FirePhase.LEAN, stage)
        self.entry_exit_agent = EntryExitAgent(FirePhase.LEAN, stage)
        self._agents: list[BaseAgent] = [
            self.stock_tracker,
            self.readiness_tracker,
            self.market_tracker,
            self.cost_manager,
            self.tax_optimizer,
            self.time_manager,
            self.rebalance_agent,
            self.entry_exit_agent,
        ]

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        all_recommendations: list[str] = []
        all_alerts: list[str] = []
        agent_results: dict[str, Any] = {}

        # Run all sub-agents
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

        # Lean FIRE specific coordination
        plan_recommendations: list[str] = []

        # Job + Market coordination
        plan_recommendations.append(
            "=== LEAN FIRE ACTION PLAN ==="
        )
        plan_recommendations.append(
            "1. JOB: Maintain strong performance. Hunt market every 6 months "
            "for compensation benchmarking."
        )
        plan_recommendations.append(
            "2. STOCKS: DCA into SPY/QQQ monthly. Rebalance quarterly. "
            "Keep growth stocks under 30%."
        )
        plan_recommendations.append(
            "3. TAX: Maximize 401k, backdoor Roth, HSA. "
            "Harvest losses in Q4."
        )
        plan_recommendations.append(
            "4. HOME: Search for primary home with appreciation potential. "
            "Plan for house-hacking potential."
        )
        plan_recommendations.append(
            "5. SAVINGS: Target 60%+ savings rate. "
            "Track all expenses for optimization."
        )

        # Check phase transition readiness
        config = context.get("config")
        if config:
            net_worth = context.get("net_worth", 0)
            target = config.wealth_targets.lean_fire
            if net_worth >= target:
                all_alerts.append(
                    f"PHASE TRANSITION: Net worth ${net_worth:,.0f} >= "
                    f"Lean FIRE target ${target:,.0f}. Ready for Fat FIRE phase!"
                )

        data = {
            "phase": "lean_fire",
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
