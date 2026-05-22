"""Ultimate FIRE action plan - empire building phase."""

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
from agents.operations.time_manager import TimeManager
from agents.strategy.scaling import ScalingAgent
from agents.strategy.rebalance import RebalanceAgent
from agents.strategy.risk_management import RiskManager
from agents.strategy.market_vision import MarketVision
from agents.strategy.entry_exit import EntryExitAgent


class UltimateFirePlan(BaseAgent):
    """Orchestrates all agents for Ultimate FIRE: empire building and generational wealth."""

    def __init__(self, stage: Stage = Stage.STRATEGY):
        super().__init__("ultimate_fire_plan", FirePhase.ULTIMATE, stage)
        self.stock_tracker = StockTracker(FirePhase.ULTIMATE, stage)
        self.real_estate_tracker = RealEstateTracker(FirePhase.ULTIMATE, stage)
        self.preipo_tracker = PreIPOTracker(FirePhase.ULTIMATE, stage)
        self.readiness_tracker = ReadinessTracker(FirePhase.ULTIMATE, stage)
        self.market_tracker = MarketTracker(FirePhase.ULTIMATE, stage)
        self.cost_manager = CostManager(FirePhase.ULTIMATE, stage)
        self.funding_manager = FundingManager(FirePhase.ULTIMATE, stage)
        self.network_manager = NetworkManager(FirePhase.ULTIMATE, stage)
        self.tax_optimizer = TaxOptimizer(FirePhase.ULTIMATE, stage)
        self.time_manager = TimeManager(FirePhase.ULTIMATE, stage)
        self.scaling_agent = ScalingAgent(FirePhase.ULTIMATE, stage)
        self.rebalance_agent = RebalanceAgent(FirePhase.ULTIMATE, stage)
        self.risk_manager = RiskManager(FirePhase.ULTIMATE, stage)
        self.market_vision = MarketVision(FirePhase.ULTIMATE, stage)
        self.entry_exit_agent = EntryExitAgent(FirePhase.ULTIMATE, stage)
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
            self.time_manager,
            self.scaling_agent,
            self.rebalance_agent,
            self.risk_manager,
            self.market_vision,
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
            "=== ULTIMATE FIRE ACTION PLAN ===",
            "1. PRE-IPO: Maximize exposure through network. "
            "Join advisory boards for equity. Position for luck.",
            "2. ENTERPRISE: Identify sector needs aligned with passion and expertise. "
            "Build for enterprise value, not just income.",
            "3. NETWORK: This is your #1 asset. Invest 10+ hrs/week. "
            "Target 500+ quality connections. Seek board positions.",
            "4. RISK: Ultra-high risk tolerance enabled. "
            "Concentrated bets on high-conviction plays. "
            "Triple safety net (enterprise + real estate + portfolio).",
            "5. VISION: Scan for paradigm shifts and sector disruptions. "
            "Position early in transformative trends.",
            "6. LEGACY: Begin estate planning and generational wealth structures. "
            "Consider family office structure.",
        ]

        # Cross-agent strategic coordination
        vision_data = agent_results.get("market_vision", {}).get("data", {})
        preipo_data = agent_results.get("preipo_tracker", {}).get("data", {})
        network_data = agent_results.get("network_manager", {}).get("data", {})

        # Vision + Pre-IPO synergy
        bullish_sectors = vision_data.get("bullish_sectors", [])
        if bullish_sectors and preipo_data.get("remaining_allocation", 0) > 0:
            all_recommendations.append(
                f"Strategic alignment: Bullish sectors ({', '.join(bullish_sectors)}) "
                f"have pre-IPO allocation available. Seek candidates in these sectors."
            )

        # Network affects deal flow
        if network_data.get("total_contacts", 0) < 300:
            all_alerts.append(
                "Network undersized for Ultimate tier deal flow. "
                "Pre-IPO and enterprise opportunities are network-dependent."
            )

        data = {
            "phase": "ultimate_fire",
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
