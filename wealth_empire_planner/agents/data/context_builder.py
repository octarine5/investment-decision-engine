"""Context builder that aggregates all real data providers.

Replaces _build_sample_context() in main.py with live data from:
- yfinance for market/stock data
- FRED for real estate/macro data
- Local JSON for portfolio and financial data
- YAML tax tables for tax data
"""

import logging
from typing import Any

from agents.core.config import Config
from agents.data.market_data_provider import MarketDataProvider
from agents.data.portfolio_provider import PortfolioProvider
from agents.data.real_estate_provider import RealEstateProvider
from agents.data.user_financial_provider import UserFinancialProvider
from agents.data.tax_data_provider import TaxDataProvider

logger = logging.getLogger(__name__)


async def build_real_context(config: Config) -> dict[str, Any]:
    """Build context from real data sources.

    Fetches live market data, loads user portfolio and financials,
    and assembles the context dict consumed by all agents.

    Args:
        config: Application configuration.

    Returns:
        Context dict with all data needed by agents.
    """
    context: dict[str, Any] = {"config": config}
    warnings: list[str] = []

    # --- Market Data (yfinance) ---
    tickers = list(config.stock_config.index_funds) + list(config.stock_config.growth_targets)
    try:
        market_prices = MarketDataProvider.get_stock_prices(tickers)
        if not market_prices:
            warnings.append("Could not fetch stock prices. Install yfinance: pip install yfinance")
        context["market_prices"] = market_prices
    except Exception as e:
        logger.error("Failed to fetch market prices: %s", e)
        context["market_prices"] = {}
        warnings.append(f"Market data error: {e}")

    # Market indicators (VIX, 10Y Treasury, Gold, DXY)
    try:
        context["market_indicators"] = MarketDataProvider.get_market_indicators()
    except Exception as e:
        logger.debug("Market indicators unavailable: %s", e)
        context["market_indicators"] = {}

    # Sector performance
    try:
        context["sector_performance"] = MarketDataProvider.get_sector_performance()
    except Exception as e:
        logger.debug("Sector performance unavailable: %s", e)
        context["sector_performance"] = {}

    # Moving averages for growth targets
    moving_averages: dict[str, dict] = {}
    for ticker in config.stock_config.growth_targets:
        try:
            moving_averages[ticker] = MarketDataProvider.get_moving_averages(ticker)
        except Exception as e:
            logger.debug("Moving averages unavailable for %s: %s", ticker, e)
    context["moving_averages"] = moving_averages

    # --- User Portfolio (local JSON) ---
    try:
        portfolio_summary = PortfolioProvider.get_portfolio_summary()
        holdings = PortfolioProvider.get_holdings()
        context["holdings"] = holdings
        context["portfolio_summary"] = portfolio_summary
        context["total_portfolio_value"] = portfolio_summary.get("total_value", 0)
        context["portfolio"] = portfolio_summary.get("allocations", {})
        context["positions"] = portfolio_summary.get("holdings", {})
    except Exception as e:
        logger.error("Failed to load portfolio: %s", e)
        context["holdings"] = {}
        context["portfolio_summary"] = {}
        context["total_portfolio_value"] = 0
        context["portfolio"] = {}
        context["positions"] = {}
        warnings.append(f"Portfolio data error: {e}")

    # --- User Financials (local JSON) ---
    try:
        income_data = UserFinancialProvider.get_income_data()
        debt_data = UserFinancialProvider.get_debt_data()
        net_worth_data = UserFinancialProvider.get_net_worth()
        tax_info = UserFinancialProvider.get_tax_info()

        context["income_data"] = income_data
        context["debt_data"] = debt_data
        context["net_worth"] = net_worth_data.get("net_worth", 0)

        # Portfolio data for scaling agent
        monthly_savings = income_data.get("monthly_income", 0) - income_data.get("monthly_expenses", 0)
        context["portfolio_data"] = {
            "net_worth": net_worth_data.get("net_worth", 0),
            "monthly_investment": max(0, monthly_savings),
        }
        context["tax_info"] = tax_info
    except Exception as e:
        logger.error("Failed to load financials: %s", e)
        context["income_data"] = {"monthly_income": 0, "monthly_expenses": 0, "passive_income": 0}
        context["debt_data"] = []
        context["net_worth"] = 0
        context["portfolio_data"] = {"net_worth": 0, "monthly_investment": 0}
        context["tax_info"] = {"filing_status": "married_filing_jointly", "state": "CA"}
        warnings.append(f"Financial data error: {e}")

    # --- Real Estate (FRED + local) ---
    try:
        mortgage_rates = RealEstateProvider.get_mortgage_rates()
        context["real_estate_market"] = {
            "current_mortgage_rate": mortgage_rates.get("30yr_fixed"),
            "mortgage_rates": mortgage_rates,
        }
    except Exception as e:
        logger.debug("Real estate data unavailable: %s", e)
        context["real_estate_market"] = {}

    try:
        housing = RealEstateProvider.get_housing_indicators()
        context["real_estate_market"]["housing_indicators"] = housing
    except Exception as e:
        logger.debug("Housing indicators unavailable: %s", e)

    try:
        inflation = RealEstateProvider.get_inflation_rate()
        context["real_estate_market"]["inflation_rate"] = inflation
    except Exception as e:
        logger.debug("Inflation data unavailable: %s", e)

    # --- Tax Data (YAML tables) ---
    try:
        filing_status = context.get("tax_info", {}).get("filing_status", "married_filing_jointly")
        annual_income = context.get("tax_info", {}).get(
            "estimated_annual_income",
            config.user_profile.income_target,
        )
        context["tax_data"] = {
            "contribution_limits": TaxDataProvider.get_contribution_limits(),
            "capital_gains_rates": TaxDataProvider.get_capital_gains_rates(
                income=annual_income, filing_status=filing_status,
            ),
            "loss_deduction_cap": TaxDataProvider.get_loss_deduction_cap(),
            "section_121_exclusion": TaxDataProvider.get_section_121_exclusion(filing_status),
            "recent_sells": [],
        }
    except Exception as e:
        logger.debug("Tax data unavailable: %s", e)
        context["tax_data"] = {}

    # --- Sector/Market data for market_vision ---
    context["market_data"] = {
        "indicators": context.get("market_indicators", {}),
        "sector_performance": context.get("sector_performance", {}),
    }
    context["sector_data"] = context.get("sector_performance", {})

    # --- Warnings ---
    context["_warnings"] = warnings
    if warnings:
        for w in warnings:
            logger.warning(w)

    return context
