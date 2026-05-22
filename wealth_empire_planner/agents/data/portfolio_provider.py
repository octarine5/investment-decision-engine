"""Portfolio provider for local JSON-based portfolio tracking."""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_PORTFOLIO_PATH = Path.home() / ".wealth_planner" / "portfolio.json"

_EMPTY_PORTFOLIO: dict = {
    "holdings": {},
    "metadata": {
        "created": None,
        "last_updated": None,
    },
}


class PortfolioProvider:
    """Manages local JSON-based investment portfolio tracking."""

    @staticmethod
    def load_portfolio(path: str | None = None) -> dict:
        """Load user's investment portfolio from JSON file.

        Args:
            path: Path to portfolio file. Defaults to ~/.wealth_planner/portfolio.json.

        Returns:
            Portfolio dict with 'holdings' and 'metadata' keys.
        """
        filepath = Path(path) if path else DEFAULT_PORTFOLIO_PATH
        if not filepath.exists():
            logger.info(
                "No portfolio file found at %s. "
                "Run 'init' command to create one, or add holdings.",
                filepath,
            )
            return _empty_copy()

        try:
            with open(filepath) as f:
                data = json.load(f)
            if "holdings" not in data:
                data["holdings"] = {}
            if "metadata" not in data:
                data["metadata"] = {}
            return data
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to load portfolio from %s: %s", filepath, e)
            return _empty_copy()

    @staticmethod
    def save_portfolio(portfolio: dict, path: str | None = None) -> None:
        """Save portfolio to JSON file.

        Args:
            portfolio: Portfolio dict to save.
            path: Path to portfolio file. Defaults to ~/.wealth_planner/portfolio.json.
        """
        filepath = Path(path) if path else DEFAULT_PORTFOLIO_PATH
        filepath.parent.mkdir(parents=True, exist_ok=True)

        portfolio.setdefault("metadata", {})
        portfolio["metadata"]["last_updated"] = str(date.today())

        try:
            with open(filepath, "w") as f:
                json.dump(portfolio, f, indent=2, default=str)
            logger.info("Portfolio saved to %s", filepath)
        except OSError as e:
            logger.error("Failed to save portfolio to %s: %s", filepath, e)

    @staticmethod
    def get_holdings(path: str | None = None) -> dict[str, dict]:
        """Get all holdings from portfolio.

        Returns:
            Dict mapping ticker to holding info:
            {shares, avg_cost, date_acquired, account_type}
        """
        portfolio = PortfolioProvider.load_portfolio(path)
        return portfolio.get("holdings", {})

    @staticmethod
    def add_holding(
        ticker: str,
        shares: float,
        cost: float,
        account_type: str = "taxable",
        path: str | None = None,
    ) -> None:
        """Add or update a holding in the portfolio.

        Args:
            ticker: Stock ticker symbol.
            shares: Number of shares to add.
            cost: Cost per share for this lot.
            account_type: Account type (taxable, ira, roth, 401k).
            path: Path to portfolio file.
        """
        portfolio = PortfolioProvider.load_portfolio(path)
        holdings = portfolio.get("holdings", {})

        ticker = ticker.upper()
        if ticker in holdings:
            existing = holdings[ticker]
            old_shares = existing.get("shares", 0)
            old_cost = existing.get("avg_cost", 0)
            total_shares = old_shares + shares
            if total_shares > 0:
                new_avg_cost = (old_shares * old_cost + shares * cost) / total_shares
            else:
                new_avg_cost = cost
            existing["shares"] = total_shares
            existing["avg_cost"] = round(new_avg_cost, 4)
            existing["last_updated"] = str(date.today())
        else:
            holdings[ticker] = {
                "shares": shares,
                "avg_cost": round(cost, 4),
                "date_acquired": str(date.today()),
                "account_type": account_type,
                "last_updated": str(date.today()),
            }

        portfolio["holdings"] = holdings
        PortfolioProvider.save_portfolio(portfolio, path)
        logger.info("Added %s shares of %s at $%.2f", shares, ticker, cost)

    @staticmethod
    def remove_holding(
        ticker: str,
        shares: float,
        path: str | None = None,
    ) -> None:
        """Remove shares from a holding.

        Args:
            ticker: Stock ticker symbol.
            shares: Number of shares to remove.
            path: Path to portfolio file.
        """
        portfolio = PortfolioProvider.load_portfolio(path)
        holdings = portfolio.get("holdings", {})

        ticker = ticker.upper()
        if ticker not in holdings:
            logger.warning("Ticker %s not found in portfolio", ticker)
            return

        existing = holdings[ticker]
        remaining = existing.get("shares", 0) - shares
        if remaining <= 0:
            del holdings[ticker]
            logger.info("Removed all shares of %s", ticker)
        else:
            existing["shares"] = remaining
            existing["last_updated"] = str(date.today())
            logger.info("Removed %s shares of %s, %s remaining", shares, ticker, remaining)

        portfolio["holdings"] = holdings
        PortfolioProvider.save_portfolio(portfolio, path)

    @staticmethod
    def get_portfolio_summary(path: str | None = None) -> dict:
        """Get portfolio summary with current market values.

        Uses MarketDataProvider for current prices.

        Returns:
            Dict with total_value, total_cost, total_gain, total_gain_pct,
            allocations, and per-holding details.
        """
        from agents.data.market_data_provider import MarketDataProvider

        holdings = PortfolioProvider.get_holdings(path)
        if not holdings:
            return {
                "total_value": 0.0,
                "total_cost": 0.0,
                "total_gain": 0.0,
                "total_gain_pct": 0.0,
                "holdings_count": 0,
                "holdings": {},
                "allocations": {},
            }

        tickers = list(holdings.keys())
        prices = MarketDataProvider.get_stock_prices(tickers)

        total_value = 0.0
        total_cost = 0.0
        holding_details: dict[str, dict] = {}

        for ticker, info in holdings.items():
            shares = info.get("shares", 0)
            avg_cost = info.get("avg_cost", 0)
            current_price = prices.get(ticker, 0.0)
            value = shares * current_price
            cost = shares * avg_cost

            total_value += value
            total_cost += cost

            holding_details[ticker] = {
                "shares": shares,
                "avg_cost": avg_cost,
                "current_price": current_price,
                "value": round(value, 2),
                "cost": round(cost, 2),
                "gain": round(value - cost, 2),
                "gain_pct": round((value - cost) / cost * 100, 2) if cost > 0 else 0.0,
                "account_type": info.get("account_type", "taxable"),
            }

        allocations: dict[str, float] = {}
        if total_value > 0:
            for ticker, details in holding_details.items():
                allocations[ticker] = round(details["value"] / total_value * 100, 2)

        total_gain = total_value - total_cost
        total_gain_pct = (total_gain / total_cost * 100) if total_cost > 0 else 0.0

        return {
            "total_value": round(total_value, 2),
            "total_cost": round(total_cost, 2),
            "total_gain": round(total_gain, 2),
            "total_gain_pct": round(total_gain_pct, 2),
            "holdings_count": len(holdings),
            "holdings": holding_details,
            "allocations": allocations,
        }


def _empty_copy() -> dict:
    """Return a deep copy of the empty portfolio template."""
    return json.loads(json.dumps(_EMPTY_PORTFOLIO))
