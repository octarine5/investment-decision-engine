"""Entry/exit point analysis agent."""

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
class PriceLevel:
    """A price level for entry or exit."""
    symbol: str
    price: float
    level_type: str  # "entry", "exit", "stop_loss", "take_profit"
    reason: str = ""
    active: bool = True
    triggered: bool = False
    triggered_date: datetime.date | None = None


@dataclass
class PositionPlan:
    """Plan for building or exiting a position."""
    symbol: str
    direction: str  # "long", "short"
    total_target_shares: float
    current_shares: float = 0.0
    avg_cost: float = 0.0
    entry_levels: list[PriceLevel] = field(default_factory=list)
    exit_levels: list[PriceLevel] = field(default_factory=list)
    stop_loss: float | None = None
    take_profit: float | None = None

    @property
    def fill_pct(self) -> float:
        if self.total_target_shares <= 0:
            return 0.0
        return (self.current_shares / self.total_target_shares) * 100

    @property
    def is_complete(self) -> bool:
        return self.current_shares >= self.total_target_shares


class EntryExitAgent(BaseAgent):
    """Determines optimal entry/exit points and manages position building."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("entry_exit_agent", phase, stage)
        self.position_plans: dict[str, PositionPlan] = {}
        self.price_levels: list[PriceLevel] = []

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")

        # Fetch real market prices if not provided
        market_prices = context.get("market_prices", {})
        if not market_prices:
            all_symbols = list(self.position_plans.keys()) + [l.symbol for l in self.price_levels]
            if all_symbols:
                market_prices = MarketDataProvider.get_stock_prices(list(set(all_symbols)))

        # Load real moving averages for technical signals
        ma_data = context.get("moving_averages", {})

        data["active_plans"] = len(self.position_plans)
        data["active_levels"] = len([l for l in self.price_levels if l.active])

        # Analyze moving average signals for tracked symbols
        tracked_symbols = set(self.position_plans.keys()) | {l.symbol for l in self.price_levels if l.active}
        for symbol in tracked_symbols:
            ma = ma_data.get(symbol)
            if ma is None:
                ma = MarketDataProvider.get_moving_averages(symbol)
            if ma and ma.get("current_price", 0) > 0:
                if ma.get("golden_cross"):
                    recommendations.append(
                        f"GOLDEN CROSS: {symbol} 50-day MA crossed above 200-day MA. "
                        f"Bullish signal — consider entry."
                    )
                elif ma.get("death_cross"):
                    alerts.append(
                        f"DEATH CROSS: {symbol} 50-day MA crossed below 200-day MA. "
                        f"Bearish signal — review positions."
                    )
                if ma.get("above_ma_200") and not ma.get("above_ma_50"):
                    recommendations.append(
                        f"{symbol} below 50-day MA (${ma['ma_50']:.2f}) but above 200-day "
                        f"(${ma['ma_200']:.2f}). Potential pullback entry."
                    )

        # Check price levels against current market prices
        for level in self.price_levels:
            if not level.active or level.triggered:
                continue
            current_price = market_prices.get(level.symbol)
            if current_price is None:
                continue

            if level.level_type == "entry" and current_price <= level.price:
                alerts.append(
                    f"ENTRY TRIGGERED: {level.symbol} at ${current_price:.2f} "
                    f"(target: ${level.price:.2f}). {level.reason}"
                )
                level.triggered = True
                level.triggered_date = datetime.date.today()

            elif level.level_type == "exit" and current_price >= level.price:
                alerts.append(
                    f"EXIT TRIGGERED: {level.symbol} at ${current_price:.2f} "
                    f"(target: ${level.price:.2f}). {level.reason}"
                )
                level.triggered = True
                level.triggered_date = datetime.date.today()

            elif level.level_type == "stop_loss" and current_price <= level.price:
                alerts.append(
                    f"STOP LOSS TRIGGERED: {level.symbol} at ${current_price:.2f} "
                    f"(stop: ${level.price:.2f}). SELL IMMEDIATELY."
                )
                level.triggered = True
                level.triggered_date = datetime.date.today()

            elif level.level_type == "take_profit" and current_price >= level.price:
                recommendations.append(
                    f"Take profit target hit: {level.symbol} at ${current_price:.2f} "
                    f"(target: ${level.price:.2f}). Consider taking profits."
                )

        # Position plan analysis
        for symbol, plan in self.position_plans.items():
            current_price = market_prices.get(symbol)
            if current_price is None:
                continue

            if not plan.is_complete:
                # Average-cost-down strategy
                if plan.avg_cost > 0 and current_price < plan.avg_cost * 0.9:
                    recommendations.append(
                        f"Average down opportunity: {symbol} at ${current_price:.2f} "
                        f"is {((current_price / plan.avg_cost) - 1) * 100:.1f}% below "
                        f"avg cost ${plan.avg_cost:.2f}. "
                        f"Position fill: {plan.fill_pct:.0f}%"
                    )

                # Check if near entry levels
                active_entries = [
                    l for l in plan.entry_levels
                    if l.active and not l.triggered
                ]
                for entry in active_entries:
                    proximity = abs(current_price - entry.price) / entry.price * 100
                    if proximity <= 3:
                        recommendations.append(
                            f"Near entry: {symbol} at ${current_price:.2f} is "
                            f"{proximity:.1f}% from entry level ${entry.price:.2f}"
                        )

            # Stop loss check
            if plan.stop_loss and current_price <= plan.stop_loss:
                alerts.append(
                    f"STOP LOSS: {symbol} at ${current_price:.2f} "
                    f"(stop: ${plan.stop_loss:.2f}). Exit position."
                )

            # Take profit check
            if plan.take_profit and current_price >= plan.take_profit:
                recommendations.append(
                    f"Take profit: {symbol} at ${current_price:.2f} "
                    f"reached target ${plan.take_profit:.2f}. "
                    f"Gain: {((current_price / plan.avg_cost) - 1) * 100:.1f}%"
                )

        # Phase-specific entry/exit strategy
        if self.phase == FirePhase.LEAN:
            recommendations.append(
                "Entry strategy: Use DCA for index funds. Set limit orders for "
                "growth stocks at 5-10% below current levels."
            )
        elif self.phase == FirePhase.FAT:
            recommendations.append(
                "Entry strategy: Scale into positions with 3-4 tranches. "
                "Use market dips for larger entries."
            )
        else:
            recommendations.append(
                "Entry strategy: Concentrated positions in high-conviction plays. "
                "Use options for leverage on entries."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_position_plan(self, plan: PositionPlan) -> None:
        self.position_plans[plan.symbol] = plan

    def add_price_level(self, level: PriceLevel) -> None:
        self.price_levels.append(level)

    def set_stop_loss(self, symbol: str, price: float) -> None:
        if symbol in self.position_plans:
            self.position_plans[symbol].stop_loss = price
        self.add_price_level(PriceLevel(
            symbol=symbol, price=price, level_type="stop_loss",
            reason="Stop loss protection",
        ))
