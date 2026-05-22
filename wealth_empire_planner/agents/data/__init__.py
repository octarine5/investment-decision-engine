"""Data providers for the wealth empire planner.

This module provides real data from actual APIs, replacing all hardcoded
test data in the system. Providers use caching, graceful degradation, and
offline fallbacks.
"""

from agents.data.market_data_provider import MarketDataProvider
from agents.data.real_estate_provider import RealEstateProvider
from agents.data.portfolio_provider import PortfolioProvider
from agents.data.user_financial_provider import UserFinancialProvider
from agents.data.tax_data_provider import TaxDataProvider
from agents.data.context_builder import build_real_context

__all__ = [
    "MarketDataProvider",
    "RealEstateProvider",
    "PortfolioProvider",
    "UserFinancialProvider",
    "TaxDataProvider",
    "build_real_context",
]
