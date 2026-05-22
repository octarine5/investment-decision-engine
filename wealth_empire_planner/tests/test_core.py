"""Tests for core agent infrastructure."""

import asyncio
import datetime
import pytest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase, PhaseConfig
from agents.core.stage import Stage, StageConfig
from agents.core.config import Config


# --- Concrete agent for testing ---

class MockAgent(BaseAgent):
    async def analyze(self, context: dict) -> AgentResult:
        return self._make_result(
            AgentStatus.COMPLETED,
            data={"test": True},
            recommendations=["test recommendation"],
            alerts=["test alert"] if context.get("trigger_alert") else [],
        )

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []


# --- Tests ---

class TestAgentStatus:
    def test_enum_values(self):
        assert AgentStatus.IDLE.value == "idle"
        assert AgentStatus.RUNNING.value == "running"
        assert AgentStatus.COMPLETED.value == "completed"
        assert AgentStatus.ERROR.value == "error"


class TestAgentResult:
    def test_creation(self):
        result = AgentResult(
            agent_name="test",
            status=AgentStatus.COMPLETED,
            timestamp=datetime.datetime.now(),
        )
        assert result.agent_name == "test"
        assert result.status == AgentStatus.COMPLETED
        assert not result.has_alerts
        assert not result.has_recommendations

    def test_with_data(self):
        result = AgentResult(
            agent_name="test",
            status=AgentStatus.COMPLETED,
            timestamp=datetime.datetime.now(),
            recommendations=["buy SPY"],
            alerts=["market crash"],
        )
        assert result.has_alerts
        assert result.has_recommendations

    def test_summary(self):
        result = AgentResult(
            agent_name="test",
            status=AgentStatus.COMPLETED,
            timestamp=datetime.datetime.now(),
            recommendations=["do something"],
            alerts=["watch out"],
        )
        summary = result.summary()
        assert "test" in summary
        assert "do something" in summary
        assert "watch out" in summary


class TestBaseAgent:
    def test_init(self):
        agent = MockAgent("test_agent", FirePhase.LEAN, Stage.PREP)
        assert agent.name == "test_agent"
        assert agent.phase == FirePhase.LEAN
        assert agent.stage == Stage.PREP
        assert agent.status == AgentStatus.IDLE
        assert agent.last_result is None

    def test_analyze(self):
        agent = MockAgent("test_agent", FirePhase.LEAN, Stage.PREP)
        result = asyncio.run(agent.analyze({}))
        assert result.status == AgentStatus.COMPLETED
        assert result.data["test"] is True
        assert len(result.recommendations) == 1

    def test_analyze_with_alert(self):
        agent = MockAgent("test_agent", FirePhase.FAT, Stage.STRATEGY)
        result = asyncio.run(agent.analyze({"trigger_alert": True}))
        assert len(result.alerts) == 1

    def test_history(self):
        agent = MockAgent("test_agent", FirePhase.LEAN, Stage.PREP)
        asyncio.run(agent.analyze({}))
        asyncio.run(agent.analyze({}))
        assert len(agent.history) == 2

    def test_safe_analyze_error(self):
        class ErrorAgent(BaseAgent):
            async def analyze(self, context: dict) -> AgentResult:
                raise ValueError("test error")
            def get_recommendations(self): return []
            def get_alerts(self): return []

        agent = ErrorAgent("error_agent", FirePhase.LEAN, Stage.PREP)
        result = asyncio.run(agent.safe_analyze({}))
        assert result.status == AgentStatus.ERROR
        assert "test error" in result.data["error"]


class TestFirePhase:
    def test_enum_values(self):
        assert FirePhase.LEAN.value == "lean_fire"
        assert FirePhase.FAT.value == "fat_fire"
        assert FirePhase.ULTIMATE.value == "ultimate_fire"

    def test_config(self):
        config = FirePhase.LEAN.config
        assert isinstance(config, PhaseConfig)
        assert config.risk_level == "moderate"
        assert config.wealth_target == 2_000_000

    def test_next_phase(self):
        assert FirePhase.LEAN.next_phase() == FirePhase.FAT
        assert FirePhase.FAT.next_phase() == FirePhase.ULTIMATE
        assert FirePhase.ULTIMATE.next_phase() is None

    def test_previous_phase(self):
        assert FirePhase.LEAN.previous_phase() is None
        assert FirePhase.FAT.previous_phase() == FirePhase.LEAN
        assert FirePhase.ULTIMATE.previous_phase() == FirePhase.FAT

    def test_descriptions(self):
        for phase in FirePhase:
            assert phase.description
            assert phase.risk_level


class TestStage:
    def test_enum_values(self):
        assert Stage.PREP.value == "prep"
        assert Stage.FUNDING.value == "funding"
        assert Stage.STRATEGY.value == "strategy"
        assert Stage.INVESTMENT.value == "investment"
        assert Stage.REBALANCING.value == "rebalancing"

    def test_config(self):
        config = Stage.PREP.config
        assert isinstance(config, StageConfig)
        assert len(config.key_activities) > 0

    def test_stage_progression(self):
        assert Stage.PREP.next_stage() == Stage.FUNDING
        assert Stage.FUNDING.next_stage() == Stage.STRATEGY
        assert Stage.REBALANCING.next_stage() is None

    def test_previous_stage(self):
        assert Stage.PREP.previous_stage() is None
        assert Stage.FUNDING.previous_stage() == Stage.PREP


class TestConfig:
    def test_default_config(self):
        config = Config()
        assert config.user_profile.income_target == 500_000
        assert config.user_profile.cost_target == 200_000
        assert config.investable_income == 300_000
        assert config.savings_rate == 60.0
        assert config.monthly_investment_capacity == 25_000

    def test_from_yaml(self):
        yaml_path = Path(__file__).parent.parent / "config" / "default_config.yaml"
        config = Config.from_yaml(yaml_path)
        assert config.user_profile.income_target == 500_000
        assert config.stock_config.cut_loss_threshold == -0.15
        assert "SPY" in config.stock_config.index_funds

    def test_from_yaml_missing(self):
        config = Config.from_yaml("/nonexistent/path.yaml")
        assert config.user_profile.income_target == 500_000  # defaults

    def test_stock_config(self):
        config = Config()
        assert "NVDA" in config.stock_config.growth_targets
        assert config.stock_config.rebalance_frequency_days == 90

    def test_real_estate_config(self):
        config = Config()
        assert config.real_estate_config.target_properties_fat == 10
        assert config.real_estate_config.use_llc is True
