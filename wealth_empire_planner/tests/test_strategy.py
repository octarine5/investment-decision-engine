"""Tests for strategy agents."""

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
from agents.strategy.market_vision import MarketVision, TrendSignal, SectorForecast
from agents.strategy.rebalance import RebalanceAgent, AllocationTarget, PHASE_ALLOCATIONS
from agents.strategy.scaling import ScalingAgent, SnowballMetrics, ScalingBottleneck
from agents.strategy.risk_management import RiskManager, RiskProfile, LossScenario
from agents.strategy.entry_exit import EntryExitAgent, PriceLevel, PositionPlan


class TestMarketVision:
    def test_init(self):
        agent = MarketVision(FirePhase.FAT, Stage.STRATEGY)
        assert agent.name == "market_vision"

    def test_analyze(self):
        agent = MarketVision(FirePhase.FAT, Stage.STRATEGY)
        agent.add_trend(TrendSignal(
            name="AI Revolution",
            sector="technology",
            strength=9.0,
            timeframe="long",
            description="AI transforming all sectors",
        ))
        agent.set_forecast(SectorForecast(
            sector="technology",
            outlook="bullish",
            confidence=0.85,
            key_drivers=["AI adoption"],
        ))
        result = asyncio.run(agent.analyze({}))
        assert result.status == AgentStatus.COMPLETED
        assert any("AI Revolution" in r for r in result.recommendations)

    def test_trend_signal_strong(self):
        trend = TrendSignal(name="Test", sector="tech", strength=8.0,
                           timeframe="medium", description="test")
        assert trend.is_strong


class TestRebalanceAgent:
    def test_init(self):
        agent = RebalanceAgent(FirePhase.LEAN, Stage.REBALANCING)
        assert agent.name == "rebalance_agent"
        assert len(agent.allocations) > 0

    def test_phase_allocations(self):
        for phase in FirePhase:
            assert phase in PHASE_ALLOCATIONS
            allocs = PHASE_ALLOCATIONS[phase]
            total = sum(allocs.values())
            assert total == pytest.approx(100.0, abs=0.1)

    def test_allocation_target(self):
        target = AllocationTarget(
            asset_class="stocks", target_pct=50.0, current_pct=60.0
        )
        assert target.deviation == 10.0
        assert target.needs_rebalance
        assert target.action == "sell"

    def test_analyze(self):
        agent = RebalanceAgent(FirePhase.LEAN, Stage.REBALANCING)
        result = asyncio.run(agent.analyze({
            "portfolio": {"index_funds": 30000, "growth_stocks": 20000},
            "total_portfolio_value": 50000,
        }))
        assert result.status == AgentStatus.COMPLETED

    def test_update_phase(self):
        agent = RebalanceAgent(FirePhase.LEAN, Stage.REBALANCING)
        lean_classes = {a.asset_class for a in agent.allocations}
        agent.update_phase(FirePhase.FAT)
        fat_classes = {a.asset_class for a in agent.allocations}
        assert lean_classes != fat_classes


class TestScalingAgent:
    def test_init(self):
        agent = ScalingAgent(FirePhase.LEAN, Stage.STRATEGY)
        assert agent.name == "scaling_agent"

    def test_snowball_metrics(self):
        metrics = SnowballMetrics(
            total_net_worth=500_000,
            monthly_income=41_667,
            monthly_passive_income=2000,
            monthly_expenses=16_667,
        )
        assert metrics.savings_rate > 0
        assert metrics.fire_ratio > 0
        assert metrics.passive_income_ratio > 0

    def test_analyze(self):
        agent = ScalingAgent(FirePhase.LEAN, Stage.STRATEGY)
        config = Config()
        result = asyncio.run(agent.analyze({
            "config": config,
            "income_data": {
                "monthly_income": 41_667,
                "monthly_expenses": 16_667,
                "passive_income": 1000,
            },
            "portfolio_data": {"net_worth": 500_000, "monthly_investment": 25_000},
        }))
        assert result.status == AgentStatus.COMPLETED
        assert "phase_progress_pct" in result.data


class TestRiskManager:
    def test_init(self):
        agent = RiskManager(FirePhase.LEAN, Stage.STRATEGY)
        assert agent.name == "risk_manager"

    def test_risk_profile(self):
        profile = RiskProfile(age=35)
        assert profile.age_risk_factor == 0.75
        assert profile.recommended_equity_pct == 75.0

    def test_loss_scenario(self):
        scenario = LossScenario(
            name="Market Crash",
            probability=0.1,
            max_loss_pct=40.0,
        )
        assert scenario.expected_loss_pct == 4.0

    def test_analyze(self):
        agent = RiskManager(FirePhase.LEAN, Stage.STRATEGY)
        agent.risk_profile = RiskProfile(age=30, emergency_fund_months=2)
        result = asyncio.run(agent.analyze({}))
        assert result.status == AgentStatus.COMPLETED
        assert any("emergency" in a.lower() for a in result.alerts)


class TestEntryExitAgent:
    def test_init(self):
        agent = EntryExitAgent(FirePhase.LEAN, Stage.INVESTMENT)
        assert agent.name == "entry_exit_agent"

    def test_price_level_trigger(self):
        agent = EntryExitAgent(FirePhase.LEAN, Stage.INVESTMENT)
        agent.add_price_level(PriceLevel(
            symbol="NVDA", price=850.0, level_type="entry",
            reason="Support level",
        ))
        result = asyncio.run(agent.analyze({
            "market_prices": {"NVDA": 840.0},  # below entry
        }))
        assert any("ENTRY TRIGGERED" in a for a in result.alerts)

    def test_position_plan(self):
        plan = PositionPlan(
            symbol="NVDA",
            direction="long",
            total_target_shares=100,
            current_shares=40,
            avg_cost=800.0,
        )
        assert plan.fill_pct == 40.0
        assert not plan.is_complete

    def test_stop_loss(self):
        agent = EntryExitAgent(FirePhase.LEAN, Stage.INVESTMENT)
        agent.add_position_plan(PositionPlan(
            symbol="TEST", direction="long",
            total_target_shares=100, current_shares=100,
            avg_cost=100.0, stop_loss=85.0,
        ))
        result = asyncio.run(agent.analyze({
            "market_prices": {"TEST": 80.0},
        }))
        assert any("STOP LOSS" in a for a in result.alerts)
