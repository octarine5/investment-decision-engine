"""Tests for tracking agents."""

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
from agents.tracking.stock_tracker import StockTracker, Holding, DCASchedule
from agents.tracking.real_estate_tracker import RealEstateTracker, Property
from agents.tracking.preipo_tracker import PreIPOTracker, PreIPOCandidate
from agents.tracking.readiness_tracker import ReadinessTracker, SkillAssessment, CareerStatus
from agents.tracking.market_tracker import MarketTracker, SectorData, MacroIndicator


class TestStockTracker:
    def test_init(self):
        tracker = StockTracker(FirePhase.LEAN, Stage.INVESTMENT)
        assert tracker.name == "stock_tracker"
        assert tracker.phase == FirePhase.LEAN

    def test_add_holding(self):
        tracker = StockTracker(FirePhase.LEAN, Stage.INVESTMENT)
        tracker.add_holding("SPY", 100, 450.0, 520.0)
        assert "SPY" in tracker.holdings
        assert tracker.holdings["SPY"].gain_loss_pct == pytest.approx(15.56, abs=0.1)

    def test_analyze(self):
        tracker = StockTracker(FirePhase.LEAN, Stage.INVESTMENT)
        tracker.add_holding("NVDA", 50, 800.0, 880.0)
        config = Config()
        context = {
            "market_prices": {"NVDA": 880.0, "SPY": 520.0},
            "config": config,
        }
        result = asyncio.run(tracker.analyze(context))
        assert result.status == AgentStatus.COMPLETED
        assert result.data["total_value"] == 50 * 880.0
        assert len(result.recommendations) > 0

    def test_cut_loss_alert(self):
        tracker = StockTracker(FirePhase.LEAN, Stage.INVESTMENT)
        tracker.add_holding("BAD", 100, 100.0, 80.0)  # -20%
        config = Config()
        context = {"market_prices": {"BAD": 80.0}, "config": config}
        result = asyncio.run(tracker.analyze(context))
        assert any("CUT-LOSS" in a for a in result.alerts)

    def test_portfolio_summary(self):
        tracker = StockTracker(FirePhase.LEAN, Stage.INVESTMENT)
        tracker.add_holding("SPY", 100, 450.0, 520.0)
        tracker.add_holding("QQQ", 50, 380.0, 440.0)
        summary = tracker.portfolio_summary()
        assert summary["total_value"] == 100 * 520.0 + 50 * 440.0

    def test_dca_schedule(self):
        tracker = StockTracker(FirePhase.LEAN, Stage.INVESTMENT)
        tracker.add_dca_schedule("SPY", 5000.0)
        assert len(tracker.dca_schedules) == 1


class TestRealEstateTracker:
    def test_init(self):
        tracker = RealEstateTracker(FirePhase.FAT, Stage.INVESTMENT)
        assert tracker.name == "real_estate_tracker"

    def test_property_metrics(self):
        prop = Property(
            address="123 Main St",
            market="Austin",
            price=400_000,
            estimated_rent=2500,
            mortgage_rate=0.065,
            mortgage_balance=320_000,
        )
        assert prop.cap_rate > 0
        assert prop.monthly_mortgage > 0

    def test_analyze_lean(self):
        tracker = RealEstateTracker(FirePhase.LEAN, Stage.INVESTMENT)
        result = asyncio.run(tracker.analyze({"config": Config()}))
        assert result.status == AgentStatus.COMPLETED
        assert any("primary home" in r.lower() for r in result.recommendations)

    def test_analyze_fat_with_properties(self):
        tracker = RealEstateTracker(FirePhase.FAT, Stage.INVESTMENT)
        for i in range(3):
            tracker.add_property(Property(
                address=f"{i} St", market="Austin", price=300_000,
                estimated_rent=2000, owned=True, llc_owned=False,
            ))
        result = asyncio.run(tracker.analyze({"config": Config()}))
        assert result.status == AgentStatus.COMPLETED
        assert result.data["owned_properties"] == 3


class TestPreIPOTracker:
    def test_init(self):
        tracker = PreIPOTracker(FirePhase.FAT, Stage.STRATEGY)
        assert tracker.name == "preipo_tracker"

    def test_add_candidate(self):
        tracker = PreIPOTracker(FirePhase.FAT, Stage.STRATEGY)
        candidate = PreIPOCandidate(
            company_name="TechCo",
            sector="AI",
            estimated_valuation=5_000_000_000,
            funding_round="Series D",
            growth_score=8.0,
            risk_score=5.0,
            domain_relevance=0.8,
        )
        tracker.add_candidate(candidate)
        assert len(tracker.candidates) == 1
        assert candidate.risk_adjusted_score > 0

    def test_analyze(self):
        tracker = PreIPOTracker(FirePhase.FAT, Stage.STRATEGY)
        tracker.add_candidate(PreIPOCandidate(
            company_name="AIStartup",
            sector="AI",
            estimated_valuation=1_000_000_000,
            funding_round="Series C",
            growth_score=9.0,
            risk_score=4.0,
            domain_relevance=0.9,
        ))
        result = asyncio.run(tracker.analyze({
            "config": Config(),
            "portfolio_value": 500_000,
        }))
        assert result.status == AgentStatus.COMPLETED
        assert any("AIStartup" in r for r in result.recommendations)


class TestReadinessTracker:
    def test_init(self):
        tracker = ReadinessTracker(FirePhase.LEAN, Stage.PREP)
        assert tracker.name == "readiness_tracker"

    def test_skill_assessment(self):
        skill = SkillAssessment(
            skill_name="System Design",
            category="technical",
            current_level=7,
            target_level=9,
            relevance_to_goals=0.8,
        )
        assert skill.gap == 2
        assert not skill.is_met

    def test_analyze(self):
        tracker = ReadinessTracker(FirePhase.LEAN, Stage.PREP)
        tracker.add_skill(SkillAssessment(
            skill_name="Investing",
            category="investing",
            current_level=4,
            target_level=8,
            relevance_to_goals=0.9,
        ))
        result = asyncio.run(tracker.analyze({"config": Config()}))
        assert result.status == AgentStatus.COMPLETED
        assert any("Investing" in r for r in result.recommendations)


class TestMarketTracker:
    def test_init(self):
        tracker = MarketTracker(FirePhase.LEAN, Stage.STRATEGY)
        assert tracker.name == "market_tracker"

    def test_sector_signal(self):
        sector = SectorData(name="tech", momentum_score=7.0)
        assert sector.signal == "strong_buy"
        sector2 = SectorData(name="energy", momentum_score=-6.0)
        assert sector2.signal == "strong_sell"

    def test_analyze(self):
        tracker = MarketTracker(FirePhase.LEAN, Stage.STRATEGY)
        tracker.add_sector(SectorData(
            name="technology",
            momentum_score=6.0,
            ytd_performance_pct=15.0,
            relevance=0.9,
        ))
        result = asyncio.run(tracker.analyze({}))
        assert result.status == AgentStatus.COMPLETED
