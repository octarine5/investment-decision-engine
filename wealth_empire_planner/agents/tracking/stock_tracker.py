"""Stock tracking agent - monitors portfolio, growth stocks, index baselines."""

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
class Holding:
    """Represents a stock holding."""
    symbol: str
    shares: float
    avg_cost: float
    current_price: float = 0.0
    sector: str = ""

    @property
    def market_value(self) -> float:
        return self.shares * self.current_price

    @property
    def total_cost(self) -> float:
        return self.shares * self.avg_cost

    @property
    def gain_loss(self) -> float:
        return self.market_value - self.total_cost

    @property
    def gain_loss_pct(self) -> float:
        if self.total_cost == 0:
            return 0.0
        return (self.gain_loss / self.total_cost) * 100


@dataclass
class DCASchedule:
    """Dollar-cost averaging schedule entry."""
    symbol: str
    amount_per_period: float
    frequency: str = "monthly"
    next_date: datetime.date | None = None


class StockTracker(BaseAgent):
    """Tracks portfolio holdings, growth stocks, and index performance."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("stock_tracker", phase, stage)
        self.holdings: dict[str, Holding] = {}
        self.dca_schedules: list[DCASchedule] = []
        self.index_benchmarks: dict[str, float] = {}
        self._entry_thresholds: dict[str, float] = {}
        self._exit_thresholds: dict[str, float] = {}

    async def analyze(self, context: dict) -> AgentResult:
        """Analyze portfolio and generate recommendations."""
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        holdings_data = context.get("holdings", {})
        config = context.get("config")

        # Fetch real stock prices from yfinance if not in context
        market_prices = context.get("market_prices", {})
        if not market_prices and self.holdings:
            tickers = list(self.holdings.keys())
            if config and hasattr(config, "stock_config"):
                tickers.extend(config.stock_config.index_funds)
                tickers.extend(config.stock_config.growth_targets)
            market_prices = MarketDataProvider.get_stock_prices(list(set(tickers)))

        # Update holdings with current prices
        for symbol, price in market_prices.items():
            if symbol in self.holdings:
                self.holdings[symbol].current_price = price
            if symbol in ("SPY", "QQQ"):
                self.index_benchmarks[symbol] = price

        # Auto-load holdings from portfolio provider if none set
        if not self.holdings and holdings_data:
            from agents.data.portfolio_provider import PortfolioProvider
            for ticker, info in holdings_data.items():
                if isinstance(info, dict):
                    shares = info.get("shares", 0)
                    avg_cost = info.get("avg_cost", 0)
                    current_price = market_prices.get(ticker, 0)
                    self.holdings[ticker] = Holding(
                        symbol=ticker, shares=shares, avg_cost=avg_cost,
                        current_price=current_price,
                    )

        # Calculate portfolio metrics
        total_value = sum(h.market_value for h in self.holdings.values())
        total_cost = sum(h.total_cost for h in self.holdings.values())
        total_gain = total_value - total_cost
        total_gain_pct = (total_gain / total_cost * 100) if total_cost > 0 else 0.0

        data["total_value"] = total_value
        data["total_cost"] = total_cost
        data["total_gain"] = total_gain
        data["total_gain_pct"] = total_gain_pct
        data["num_holdings"] = len(self.holdings)

        # Check cut-loss thresholds
        cut_loss_threshold = -15.0
        if config and hasattr(config, "stock_config"):
            cut_loss_threshold = config.stock_config.cut_loss_threshold * 100

        for symbol, holding in self.holdings.items():
            if holding.gain_loss_pct <= cut_loss_threshold:
                alerts.append(
                    f"CUT-LOSS ALERT: {symbol} is down {holding.gain_loss_pct:.1f}% "
                    f"(threshold: {cut_loss_threshold:.1f}%). Consider selling."
                )

        # Phase-specific analysis
        if self.phase == FirePhase.LEAN:
            recommendations.extend(self._lean_recommendations(data, config))
        elif self.phase == FirePhase.FAT:
            recommendations.extend(self._fat_recommendations(data, config))
        else:
            recommendations.extend(self._ultimate_recommendations(data, config))

        # DCA reminders
        today = datetime.date.today()
        for schedule in self.dca_schedules:
            if schedule.next_date and schedule.next_date <= today:
                alerts.append(
                    f"DCA due: Buy ${schedule.amount_per_period:.0f} of {schedule.symbol}"
                )

        # Check rebalance timing
        rebalance_days = 90
        if config and hasattr(config, "stock_config"):
            rebalance_days = config.stock_config.rebalance_frequency_days
        if self._history:
            last_run = self._history[-1].timestamp
            days_since = (datetime.datetime.now() - last_run).days
            if days_since >= rebalance_days:
                recommendations.append(
                    f"Portfolio rebalance due ({days_since} days since last analysis, "
                    f"threshold: {rebalance_days} days)"
                )

        # Entry point analysis
        if config and hasattr(config, "stock_config"):
            for symbol in config.stock_config.growth_targets:
                if symbol in market_prices and symbol not in self.holdings:
                    recommendations.append(
                        f"Consider initiating position in {symbol} "
                        f"(current: ${market_prices[symbol]:.2f})"
                    )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def _lean_recommendations(self, data: dict, config: Any) -> list[str]:
        recs = []
        total_value = data.get("total_value", 0)
        if total_value < 50_000:
            recs.append(
                "Focus on index fund accumulation (SPY/QQQ) - "
                "portfolio below $50K threshold for diversification"
            )
        recs.append("Maintain steady DCA into index funds, avoid timing the market")
        recs.append("Keep growth stock allocation under 30% of portfolio")
        return recs

    def _fat_recommendations(self, data: dict, config: Any) -> list[str]:
        recs = []
        recs.append("Increase allocation to high-growth tech stocks (target 40-50%)")
        recs.append("Consider adding leveraged positions on high-conviction plays")
        recs.append("Evaluate sector concentration risk across portfolio")
        return recs

    def _ultimate_recommendations(self, data: dict, config: Any) -> list[str]:
        recs = []
        recs.append("Portfolio large enough for direct company investments")
        recs.append("Consider concentrated bets on sector-defining companies")
        recs.append("Evaluate private equity and venture capital allocations")
        return recs

    def get_recommendations(self) -> list[str]:
        if self.last_result:
            return self.last_result.recommendations
        return []

    def get_alerts(self) -> list[str]:
        if self.last_result:
            return self.last_result.alerts
        return []

    def add_holding(self, symbol: str, shares: float, avg_cost: float,
                    current_price: float = 0.0, sector: str = "") -> None:
        self.holdings[symbol] = Holding(
            symbol=symbol, shares=shares, avg_cost=avg_cost,
            current_price=current_price, sector=sector,
        )

    def add_dca_schedule(self, symbol: str, amount: float,
                         frequency: str = "monthly") -> None:
        self.dca_schedules.append(DCASchedule(
            symbol=symbol, amount_per_period=amount, frequency=frequency,
            next_date=datetime.date.today(),
        ))

    def portfolio_summary(self) -> dict:
        total_value = sum(h.market_value for h in self.holdings.values())
        return {
            "total_value": total_value,
            "holdings": {
                sym: {
                    "shares": h.shares,
                    "avg_cost": h.avg_cost,
                    "current_price": h.current_price,
                    "gain_loss_pct": h.gain_loss_pct,
                    "allocation_pct": (h.market_value / total_value * 100) if total_value > 0 else 0,
                }
                for sym, h in self.holdings.items()
            },
        }
