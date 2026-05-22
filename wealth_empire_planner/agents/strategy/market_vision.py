"""Market vision agent - sector movement visionary analysis and trend identification."""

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
class TrendSignal:
    """An identified market trend."""
    name: str
    sector: str
    strength: float  # 0-10
    timeframe: str  # short, medium, long
    description: str
    actionable: bool = True
    identified_date: datetime.date = field(default_factory=datetime.date.today)

    @property
    def is_strong(self) -> bool:
        return self.strength >= 7.0


@dataclass
class SectorForecast:
    """Forecast for a specific sector."""
    sector: str
    outlook: str  # bullish, bearish, neutral
    confidence: float  # 0-1
    key_drivers: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    time_horizon_months: int = 12


class MarketVision(BaseAgent):
    """Provides sector movement visionary analysis and identifies emerging trends."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("market_vision", phase, stage)
        self.trends: list[TrendSignal] = []
        self.forecasts: dict[str, SectorForecast] = {}
        self.tracked_sectors: list[str] = [
            "technology", "real_estate", "healthcare", "energy",
            "financials", "consumer", "industrials",
        ]

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        market_data = context.get("market_data", {})
        macro_trends = context.get("macro_trends", {})

        # Fetch real sector performance from yfinance if not in context
        sector_performance = context.get("sector_performance", {})
        if not sector_performance:
            sector_performance = MarketDataProvider.get_sector_performance()

        # Auto-generate sector insights from real data
        if sector_performance:
            top_sectors = sorted(
                sector_performance.items(),
                key=lambda x: x[1].get("change_pct_1mo", 0),
                reverse=True,
            )
            if top_sectors:
                best = top_sectors[0]
                worst = top_sectors[-1]
                recommendations.append(
                    f"Sector leader (1mo): {best[0]} ({best[1].get('change_pct_1mo', 0):+.1f}%). "
                    f"Laggard: {worst[0]} ({worst[1].get('change_pct_1mo', 0):+.1f}%)"
                )
            data["sector_performance"] = {
                name: info.get("change_pct_1mo", 0)
                for name, info in sector_performance.items()
            }

        # Fetch market indicators for macro context
        indicators = context.get("market_indicators", {})
        if not indicators:
            indicators = MarketDataProvider.get_market_indicators()
        if indicators:
            vix = indicators.get("VIX", {}).get("value")
            if vix is not None:
                data["vix"] = vix
                if vix > 25:
                    alerts.append(
                        f"Elevated volatility: VIX at {vix:.1f}. "
                        f"Market uncertainty high — defensive positioning."
                    )
                elif vix < 15:
                    recommendations.append(
                        f"Low volatility: VIX at {vix:.1f}. Favorable for entries."
                    )

        # Analyze sector forecasts
        bullish_sectors = [
            name for name, fc in self.forecasts.items()
            if fc.outlook == "bullish" and fc.confidence >= 0.6
        ]
        bearish_sectors = [
            name for name, fc in self.forecasts.items()
            if fc.outlook == "bearish" and fc.confidence >= 0.6
        ]

        data["bullish_sectors"] = bullish_sectors
        data["bearish_sectors"] = bearish_sectors
        data["active_trends"] = len(self.trends)

        # Strong trend recommendations
        strong_trends = [t for t in self.trends if t.is_strong and t.actionable]
        for trend in strong_trends[:5]:
            recommendations.append(
                f"Strong trend: {trend.name} in {trend.sector} "
                f"(strength: {trend.strength:.1f}/10, timeframe: {trend.timeframe}) - "
                f"{trend.description}"
            )

        # Sector convergence opportunities
        tech_bullish = "technology" in bullish_sectors
        re_bullish = "real_estate" in bullish_sectors

        if tech_bullish:
            recommendations.append(
                "Technology sector bullish - aligns with growth stock strategy. "
                "Increase tech exposure."
            )

        if re_bullish and self.phase in (FirePhase.FAT, FirePhase.ULTIMATE):
            recommendations.append(
                "Real estate sector bullish - favorable for house hacking expansion."
            )

        # Contrarian signals
        for sector in bearish_sectors:
            forecast = self.forecasts[sector]
            if forecast.confidence < 0.7:
                recommendations.append(
                    f"Potential contrarian play: {sector} bearish sentiment "
                    f"with moderate confidence ({forecast.confidence:.0%}). "
                    f"Watch for reversal signals."
                )

        # Phase-specific vision
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                "Focus vision on broad market direction for index fund timing "
                "and primary home market conditions."
            )
        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Scan for sector disruptions that create pre-IPO opportunities. "
                "Monitor real estate market cycles by region."
            )
        else:
            recommendations.append(
                "Identify sector needs and gaps for enterprise building. "
                "Look for spaces where your domain expertise creates an unfair advantage."
            )
            # Check for paradigm shifts
            paradigm_trends = [
                t for t in self.trends
                if t.timeframe == "long" and t.strength >= 8
            ]
            if paradigm_trends:
                for t in paradigm_trends:
                    alerts.append(
                        f"PARADIGM SHIFT: {t.name} - {t.description}. "
                        f"Major opportunity for enterprise positioning."
                    )

        # Risk alerts from forecasts
        for name, forecast in self.forecasts.items():
            if forecast.risks:
                for risk in forecast.risks[:1]:
                    if forecast.outlook == "bearish" and forecast.confidence >= 0.8:
                        alerts.append(f"High-confidence risk in {name}: {risk}")

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_trend(self, trend: TrendSignal) -> None:
        self.trends.append(trend)

    def set_forecast(self, forecast: SectorForecast) -> None:
        self.forecasts[forecast.sector] = forecast
