"""Main orchestrator that coordinates all agents across phases and stages."""

import asyncio
import datetime
import logging
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.core.config import Config
from agents.plans.lean_fire import LeanFirePlan
from agents.plans.fat_fire import FatFirePlan
from agents.plans.ultimate_fire import UltimateFirePlan

logger = logging.getLogger(__name__)


class Orchestrator:
    """Main orchestrator that coordinates all investment agents."""

    def __init__(self, config: Config):
        self.config = config
        self.current_phase = self._resolve_phase(config.user_profile.current_phase)
        self.current_stage = Stage.PREP
        self.plan: BaseAgent | None = None
        self._results_history: list[AgentResult] = []
        self._initialize_plan()

    def _resolve_phase(self, phase_str: str) -> FirePhase:
        mapping = {
            "lean_fire": FirePhase.LEAN,
            "fat_fire": FirePhase.FAT,
            "ultimate_fire": FirePhase.ULTIMATE,
        }
        return mapping.get(phase_str, FirePhase.LEAN)

    def _initialize_plan(self) -> None:
        if self.current_phase == FirePhase.LEAN:
            self.plan = LeanFirePlan(self.current_stage)
        elif self.current_phase == FirePhase.FAT:
            self.plan = FatFirePlan(self.current_stage)
        else:
            self.plan = UltimateFirePlan(self.current_stage)
        logger.info(
            f"Initialized {self.current_phase.value} plan at stage {self.current_stage.value}"
        )

    async def run_analysis(self, context: dict | None = None) -> AgentResult:
        """Run a full analysis cycle across all active agents."""
        if context is None:
            context = {}
        context["config"] = self.config
        context.setdefault("phase", self.current_phase)
        context.setdefault("stage", self.current_stage)

        logger.info(
            f"Running analysis: phase={self.current_phase.value}, "
            f"stage={self.current_stage.value}"
        )

        result = await self.plan.safe_analyze(context)
        self._results_history.append(result)
        return result

    def transition_phase(self, new_phase: FirePhase) -> None:
        """Transition to a new FIRE phase."""
        old_phase = self.current_phase
        self.current_phase = new_phase
        self.config.user_profile.current_phase = new_phase.value
        self._initialize_plan()
        logger.info(f"Phase transition: {old_phase.value} -> {new_phase.value}")

    def advance_stage(self) -> Stage | None:
        """Advance to the next pipeline stage."""
        next_stage = self.current_stage.next_stage()
        if next_stage:
            self.current_stage = next_stage
            self._initialize_plan()
            logger.info(f"Stage advanced to {next_stage.value}")
        return next_stage

    def set_stage(self, stage: Stage) -> None:
        """Set a specific pipeline stage."""
        self.current_stage = stage
        self._initialize_plan()

    def get_dashboard(self) -> dict[str, Any]:
        """Get a dashboard-style overview of the current state."""
        dashboard: dict[str, Any] = {
            "timestamp": datetime.datetime.now().isoformat(),
            "current_phase": self.current_phase.value,
            "current_stage": self.current_stage.value,
            "phase_description": self.current_phase.config.description,
            "phase_risk_level": self.current_phase.config.risk_level,
            "wealth_target": self.current_phase.config.wealth_target,
            "income_target": self.config.user_profile.income_target,
            "cost_target": self.config.user_profile.cost_target,
            "investable_income": self.config.investable_income,
            "savings_rate": self.config.savings_rate,
            "analyses_run": len(self._results_history),
        }

        if self._results_history:
            last = self._results_history[-1]
            dashboard["last_analysis"] = {
                "timestamp": last.timestamp.isoformat(),
                "status": last.status.value,
                "recommendations_count": len(last.recommendations),
                "alerts_count": len(last.alerts),
            }

        return dashboard

    def get_report(self) -> str:
        """Generate a text report from the last analysis."""
        lines = [
            "=" * 60,
            "WEALTH EMPIRE PLANNER - ANALYSIS REPORT",
            "=" * 60,
            f"Phase: {self.current_phase.value.upper().replace('_', ' ')}",
            f"Stage: {self.current_stage.value.upper()}",
            f"Date:  {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "-" * 60,
            f"Income Target:    ${self.config.user_profile.income_target:>12,.0f}",
            f"Cost Target:      ${self.config.user_profile.cost_target:>12,.0f}",
            f"Investable:       ${self.config.investable_income:>12,.0f}",
            f"Savings Rate:     {self.config.savings_rate:>12.1f}%",
            f"Wealth Target:    ${self.current_phase.config.wealth_target:>12,.0f}",
            "-" * 60,
        ]

        if self._results_history:
            last = self._results_history[-1]
            if last.alerts:
                lines.append("")
                lines.append("ALERTS:")
                for alert in last.alerts:
                    lines.append(f"  ! {alert}")

            if last.recommendations:
                lines.append("")
                lines.append("RECOMMENDATIONS:")
                for rec in last.recommendations:
                    lines.append(f"  > {rec}")
        else:
            lines.append("")
            lines.append("No analysis has been run yet. Use 'analyze' command.")

        lines.append("")
        lines.append("=" * 60)
        return "\n".join(lines)

    @property
    def last_result(self) -> AgentResult | None:
        return self._results_history[-1] if self._results_history else None

    @property
    def all_alerts(self) -> list[str]:
        if self.last_result:
            return self.last_result.alerts
        return []

    @property
    def all_recommendations(self) -> list[str]:
        if self.last_result:
            return self.last_result.recommendations
        return []
