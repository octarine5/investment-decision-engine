"""Tests for FIRE plans and orchestrator."""

import asyncio
import datetime
import pytest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.core.base_agent import AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.core.config import Config
from agents.plans.lean_fire import LeanFirePlan
from agents.plans.fat_fire import FatFirePlan
from agents.plans.ultimate_fire import UltimateFirePlan
from agents.orchestrator import Orchestrator


def _sample_context() -> dict:
    return {
        "config": Config(),
        "market_prices": {
            "SPY": 520.0, "QQQ": 440.0, "NVDA": 880.0,
            "GOOGL": 155.0, "MSFT": 420.0, "AMZN": 185.0,
        },
        "holdings": {},
        "portfolio": {},
        "total_portfolio_value": 0,
        "net_worth": 0,
        "positions": {},
        "user_skills": ["software_engineering"],
        "portfolio_value": 0,
        "income_data": {
            "monthly_income": 41667,
            "monthly_expenses": 16667,
            "passive_income": 0,
        },
        "portfolio_data": {"net_worth": 0, "monthly_investment": 25000},
        "sector_data": {},
        "market_data": {},
        "tax_data": {},
        "real_estate_market": {},
    }


class TestLeanFirePlan:
    def test_init(self):
        plan = LeanFirePlan()
        assert plan.name == "lean_fire_plan"
        assert plan.phase == FirePhase.LEAN

    def test_analyze(self):
        plan = LeanFirePlan()
        context = _sample_context()
        result = asyncio.run(plan.analyze(context))
        assert result.status == AgentStatus.COMPLETED
        assert result.data["phase"] == "lean_fire"
        assert result.data["agents_run"] == 8
        assert len(result.recommendations) > 0

    def test_has_lean_plan_actions(self):
        plan = LeanFirePlan()
        result = asyncio.run(plan.analyze(_sample_context()))
        recs_text = " ".join(result.recommendations)
        assert "LEAN FIRE ACTION PLAN" in recs_text

    def test_phase_transition_alert(self):
        plan = LeanFirePlan()
        context = _sample_context()
        context["net_worth"] = 3_000_000  # above lean target
        result = asyncio.run(plan.analyze(context))
        assert any("PHASE TRANSITION" in a for a in result.alerts)


class TestFatFirePlan:
    def test_init(self):
        plan = FatFirePlan()
        assert plan.name == "fat_fire_plan"
        assert plan.phase == FirePhase.FAT

    def test_analyze(self):
        plan = FatFirePlan()
        result = asyncio.run(plan.analyze(_sample_context()))
        assert result.status == AgentStatus.COMPLETED
        assert result.data["phase"] == "fat_fire"
        assert result.data["agents_run"] == 13

    def test_has_fat_plan_actions(self):
        plan = FatFirePlan()
        result = asyncio.run(plan.analyze(_sample_context()))
        recs_text = " ".join(result.recommendations)
        assert "FAT FIRE ACTION PLAN" in recs_text


class TestUltimateFirePlan:
    def test_init(self):
        plan = UltimateFirePlan()
        assert plan.name == "ultimate_fire_plan"
        assert plan.phase == FirePhase.ULTIMATE

    def test_analyze(self):
        plan = UltimateFirePlan()
        result = asyncio.run(plan.analyze(_sample_context()))
        assert result.status == AgentStatus.COMPLETED
        assert result.data["phase"] == "ultimate_fire"
        assert result.data["agents_run"] == 15

    def test_has_ultimate_plan_actions(self):
        plan = UltimateFirePlan()
        result = asyncio.run(plan.analyze(_sample_context()))
        recs_text = " ".join(result.recommendations)
        assert "ULTIMATE FIRE ACTION PLAN" in recs_text


class TestOrchestrator:
    def test_init(self):
        config = Config()
        orch = Orchestrator(config)
        assert orch.current_phase == FirePhase.LEAN
        assert orch.current_stage == Stage.PREP

    def test_run_analysis(self):
        config = Config()
        orch = Orchestrator(config)
        context = _sample_context()
        result = asyncio.run(orch.run_analysis(context))
        assert result.status == AgentStatus.COMPLETED
        assert orch.last_result is not None

    def test_phase_transition(self):
        config = Config()
        orch = Orchestrator(config)
        orch.transition_phase(FirePhase.FAT)
        assert orch.current_phase == FirePhase.FAT
        assert isinstance(orch.plan, FatFirePlan)

    def test_stage_advancement(self):
        config = Config()
        orch = Orchestrator(config)
        assert orch.current_stage == Stage.PREP
        next_stage = orch.advance_stage()
        assert next_stage == Stage.FUNDING
        assert orch.current_stage == Stage.FUNDING

    def test_dashboard(self):
        config = Config()
        orch = Orchestrator(config)
        dash = orch.get_dashboard()
        assert dash["current_phase"] == "lean_fire"
        assert dash["income_target"] == 500_000
        assert dash["savings_rate"] == 60.0

    def test_report(self):
        config = Config()
        orch = Orchestrator(config)
        report = orch.get_report()
        assert "WEALTH EMPIRE PLANNER" in report
        assert "LEAN FIRE" in report

    def test_report_after_analysis(self):
        config = Config()
        orch = Orchestrator(config)
        asyncio.run(orch.run_analysis(_sample_context()))
        report = orch.get_report()
        assert "RECOMMENDATIONS" in report

    def test_all_phases(self):
        """Test that analysis runs successfully for all phases."""
        config = Config()
        for phase in FirePhase:
            config.user_profile.current_phase = phase.value
            orch = Orchestrator(config)
            result = asyncio.run(orch.run_analysis(_sample_context()))
            assert result.status == AgentStatus.COMPLETED, f"Failed for phase {phase}"
