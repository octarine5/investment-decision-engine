"""Market tracking agent - sector movements, macro indicators, opportunities."""

import datetime
import logging
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.data.market_data_provider import MarketDataProvider

logger = logging.getLogger(__name__)


@dataclass
class SectorData:
    """Data for a market sector."""
    name: str
    current_performance_pct: float = 0.0
    ytd_performance_pct: float = 0.0
    momentum_score: float = 0.0  # -10 to 10
    volatility: float = 0.0
    relevance: float = 0.0  # 0-1 relevance to user's strategy

    @property
    def signal(self) -> str:
        if self.momentum_score > 5:
            return "strong_buy"
        elif self.momentum_score > 2:
            return "buy"
        elif self.momentum_score > -2:
            return "hold"
        elif self.momentum_score > -5:
            return "sell"
        return "strong_sell"


@dataclass
class MacroIndicator:
    """A macroeconomic indicator."""
    name: str
    current_value: float
    previous_value: float
    trend: str = "stable"  # rising, falling, stable
    impact: str = "neutral"  # positive, negative, neutral

    @property
    def change_pct(self) -> float:
        if self.previous_value == 0:
            return 0.0
        return ((self.current_value - self.previous_value) / abs(self.previous_value)) * 100


class MarketTracker(BaseAgent):
    """Monitors sector movements, macro indicators, and market opportunities."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("market_tracker", phase, stage)
        self.sectors: dict[str, SectorData] = {}
        self.macro_indicators: dict[str, MacroIndicator] = {}
        self.watchlist: list[str] = []

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        market_data = context.get("market_data", {})
        sector_data = context.get("sector_data", {})

        # Fetch real sector performance if not populated
        if not sector_data:
            sector_data = MarketDataProvider.get_sector_performance()

        # Update sectors from context — handle both raw API data and SectorData format
        for name, sdata in sector_data.items():
            if isinstance(sdata, dict):
                # Map real API data (change_pct_1mo, change_pct_ytd) to SectorData fields
                sector = SectorData(
                    name=name,
                    current_performance_pct=sdata.get("change_pct_1mo", sdata.get("current_performance_pct", 0)),
                    ytd_performance_pct=sdata.get("change_pct_ytd", sdata.get("ytd_performance_pct", 0)),
                    momentum_score=sdata.get("momentum_score", 0),
                    volatility=sdata.get("volatility", 0),
                    relevance=sdata.get("relevance", 0.5),
                )
                # Auto-derive momentum from performance if not set
                if sector.momentum_score == 0 and sector.current_performance_pct != 0:
                    # Map 1mo performance to momentum: +10% = score +5, -10% = score -5
                    sector.momentum_score = max(-10, min(10, sector.current_performance_pct / 2))
                self.sectors[name] = sector

        # Auto-load market indicators from real data
        indicators = context.get("market_indicators", {})
        if not indicators:
            indicators = MarketDataProvider.get_market_indicators()
        for ind_name, ind_data in indicators.items():
            if isinstance(ind_data, dict) and ind_name not in self.macro_indicators:
                value = ind_data.get("value", 0)
                change = ind_data.get("change_pct", 0)
                trend = "rising" if change > 0.5 else ("falling" if change < -0.5 else "stable")
                # VIX rising = negative for stocks, Treasury rising = mixed
                impact = "neutral"
                if ind_name == "VIX":
                    impact = "negative" if change > 0 else "positive"
                elif ind_name == "10Y_Treasury":
                    impact = "negative" if change > 0 else "neutral"
                self.macro_indicators[ind_name] = MacroIndicator(
                    name=ind_name, current_value=value,
                    previous_value=value / (1 + change / 100) if change != 0 else value,
                    trend=trend, impact=impact,
                )

        # Sector analysis
        buy_sectors = [s for s in self.sectors.values() if s.signal in ("buy", "strong_buy")]
        sell_sectors = [s for s in self.sectors.values() if s.signal in ("sell", "strong_sell")]

        data["sectors_tracked"] = len(self.sectors)
        data["buy_signals"] = len(buy_sectors)
        data["sell_signals"] = len(sell_sectors)

        # Top sector opportunities
        relevant_sectors = sorted(
            self.sectors.values(),
            key=lambda s: s.momentum_score * s.relevance,
            reverse=True,
        )
        for sector in relevant_sectors[:3]:
            if sector.signal in ("buy", "strong_buy") and sector.relevance >= 0.5:
                recommendations.append(
                    f"Sector opportunity: {sector.name} "
                    f"(Momentum: {sector.momentum_score:+.1f}, "
                    f"YTD: {sector.ytd_performance_pct:+.1f}%)"
                )

        # Sector rotation signals
        if buy_sectors and sell_sectors:
            recommendations.append(
                f"Sector rotation signal: Rotate from "
                f"{', '.join(s.name for s in sell_sectors[:2])} into "
                f"{', '.join(s.name for s in buy_sectors[:2])}"
            )

        # Macro indicator analysis
        negative_macro = [
            ind for ind in self.macro_indicators.values()
            if ind.impact == "negative" and ind.trend == "rising"
        ]
        positive_macro = [
            ind for ind in self.macro_indicators.values()
            if ind.impact == "positive" and ind.trend == "rising"
        ]

        data["macro_indicators"] = len(self.macro_indicators)
        data["negative_signals"] = len(negative_macro)
        data["positive_signals"] = len(positive_macro)

        for ind in negative_macro:
            alerts.append(
                f"Macro headwind: {ind.name} rising "
                f"({ind.previous_value:.2f} -> {ind.current_value:.2f}, "
                f"{ind.change_pct:+.1f}%)"
            )

        # Overall market sentiment
        if len(negative_macro) > len(positive_macro) + 2:
            data["market_sentiment"] = "bearish"
            alerts.append("Overall market sentiment bearish. Consider defensive positioning.")
        elif len(positive_macro) > len(negative_macro) + 2:
            data["market_sentiment"] = "bullish"
            recommendations.append("Market sentiment bullish. Consider increasing exposure.")
        else:
            data["market_sentiment"] = "neutral"

        # Phase-specific guidance
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                "Focus on broad market trends affecting index funds and primary home market."
            )
        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Monitor sectors relevant to house hacking markets and pre-IPO pipeline."
            )
        else:
            recommendations.append(
                "Scan for sector disruption opportunities suitable for enterprise building."
            )

        # High volatility warning
        high_vol = [s for s in self.sectors.values() if s.volatility > 30]
        if high_vol:
            alerts.append(
                f"High volatility in: {', '.join(s.name for s in high_vol)}. "
                f"Adjust position sizes accordingly."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_sector(self, sector: SectorData) -> None:
        self.sectors[sector.name] = sector

    def add_macro_indicator(self, indicator: MacroIndicator) -> None:
        self.macro_indicators[indicator.name] = indicator
