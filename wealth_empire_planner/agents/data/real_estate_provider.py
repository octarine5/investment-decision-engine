"""Real estate data provider using FRED API and local JSON storage."""

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _get_fredapi():
    """Lazily import fredapi to avoid import errors when not installed."""
    try:
        from fredapi import Fred
        return Fred
    except ImportError:
        logger.warning(
            "fredapi is not installed. Install with: pip install fredapi>=0.5.0"
        )
        return None


def _get_fred_client():
    """Create a FRED API client if API key is available."""
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        logger.info(
            "FRED_API_KEY not set. Set it to access mortgage and housing data. "
            "Get a free key at https://fred.stlouisfed.org/docs/api/api_key.html"
        )
        return None

    Fred = _get_fredapi()
    if Fred is None:
        return None

    try:
        return Fred(api_key=api_key)
    except Exception as e:
        logger.error("Failed to initialize FRED client: %s", e)
        return None


class RealEstateProvider:
    """Provides real estate market data from FRED and local property tracking."""

    @staticmethod
    def get_mortgage_rates() -> dict:
        """Get current mortgage rates from FRED.

        Returns:
            Dict with '30yr_fixed' and '15yr_fixed' rates as percentages,
            plus 'source' indicating data origin.
        """
        fred = _get_fred_client()

        if fred is not None:
            try:
                rate_30 = fred.get_series("MORTGAGE30US", observation_start="2024-01-01")
                rate_15 = fred.get_series("MORTGAGE15US", observation_start="2024-01-01")

                result = {
                    "30yr_fixed": round(float(rate_30.iloc[-1]), 2) if not rate_30.empty else None,
                    "15yr_fixed": round(float(rate_15.iloc[-1]), 2) if not rate_15.empty else None,
                    "source": "FRED",
                    "as_of": str(rate_30.index[-1].date()) if not rate_30.empty else None,
                }
                return result
            except Exception as e:
                logger.error("Failed to fetch mortgage rates from FRED: %s", e)

        # Fallback: try yfinance for mortgage rate ETF proxy
        try:
            from agents.data.market_data_provider import MarketDataProvider
            indicators = MarketDataProvider.get_market_indicators()
            treasury_10y = indicators.get("10Y_Treasury", {}).get("value")
            if treasury_10y is not None:
                # Rough estimate: 30yr mortgage ~= 10Y Treasury + 1.7% spread
                estimated_30yr = round(treasury_10y + 1.7, 2)
                estimated_15yr = round(treasury_10y + 1.2, 2)
                return {
                    "30yr_fixed": estimated_30yr,
                    "15yr_fixed": estimated_15yr,
                    "source": "estimated_from_treasury",
                    "note": "Estimated from 10Y Treasury yield + typical spread",
                }
        except Exception as e:
            logger.debug("Fallback mortgage rate estimation failed: %s", e)

        return {
            "30yr_fixed": None,
            "15yr_fixed": None,
            "source": "unavailable",
            "note": "Set FRED_API_KEY env var for real mortgage rate data",
        }

    @staticmethod
    def get_housing_indicators() -> dict:
        """Get housing market indicators from FRED.

        Returns:
            Dict with Case-Shiller index, housing starts, existing home sales.
        """
        fred = _get_fred_client()
        if fred is None:
            return {
                "case_shiller_index": None,
                "housing_starts": None,
                "existing_home_sales": None,
                "source": "unavailable",
                "note": "Set FRED_API_KEY env var for housing indicator data",
            }

        result: dict[str, Any] = {"source": "FRED"}
        series_map = {
            "case_shiller_index": "CSUSHPINSA",
            "housing_starts": "HOUST",
            "existing_home_sales": "EXHOSLUSM495S",
        }

        for key, series_id in series_map.items():
            try:
                data = fred.get_series(series_id, observation_start="2023-01-01")
                if not data.empty:
                    result[key] = {
                        "value": round(float(data.iloc[-1]), 2),
                        "as_of": str(data.index[-1].date()),
                    }
                    # Calculate YoY change if enough data
                    if len(data) >= 12:
                        current = float(data.iloc[-1])
                        year_ago = float(data.iloc[-12])
                        if year_ago > 0:
                            result[key]["yoy_change_pct"] = round(
                                (current - year_ago) / year_ago * 100, 2
                            )
                else:
                    result[key] = None
            except Exception as e:
                logger.debug("Failed to fetch %s: %s", series_id, e)
                result[key] = None

        return result

    @staticmethod
    def get_inflation_rate() -> float:
        """Get the latest CPI-based inflation rate from FRED.

        Returns:
            Year-over-year inflation rate as a percentage, or 0.0 if unavailable.
        """
        fred = _get_fred_client()
        if fred is None:
            return 0.0

        try:
            cpi = fred.get_series("CPIAUCSL", observation_start="2023-01-01")
            if len(cpi) >= 12:
                current = float(cpi.iloc[-1])
                year_ago = float(cpi.iloc[-12])
                if year_ago > 0:
                    return round((current - year_ago) / year_ago * 100, 2)
        except Exception as e:
            logger.error("Failed to fetch CPI data: %s", e)

        return 0.0

    @staticmethod
    def load_properties(path: str) -> list[dict]:
        """Load user's property portfolio from a JSON file.

        Args:
            path: Path to the properties JSON file.

        Returns:
            List of property dicts, or empty list if file doesn't exist.
        """
        filepath = Path(path)
        if not filepath.exists():
            logger.info("No properties file found at %s", path)
            return []

        try:
            with open(filepath) as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict) and "properties" in data:
                return data["properties"]
            else:
                logger.warning("Unexpected properties file format at %s", path)
                return []
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to load properties from %s: %s", path, e)
            return []

    @staticmethod
    def save_property(path: str, property_data: dict) -> None:
        """Add a property to the properties JSON file.

        Args:
            path: Path to the properties JSON file.
            property_data: Dict with property details.
        """
        filepath = Path(path)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        properties: list[dict] = []
        if filepath.exists():
            try:
                with open(filepath) as f:
                    data = json.load(f)
                if isinstance(data, list):
                    properties = data
                elif isinstance(data, dict) and "properties" in data:
                    properties = data["properties"]
            except (json.JSONDecodeError, OSError):
                pass

        properties.append(property_data)

        try:
            with open(filepath, "w") as f:
                json.dump({"properties": properties}, f, indent=2, default=str)
            logger.info("Saved property to %s (total: %d)", path, len(properties))
        except OSError as e:
            logger.error("Failed to save property to %s: %s", path, e)

    @staticmethod
    def get_current_mortgage_rate_threshold() -> float:
        """Get the current 30yr mortgage rate for comparison thresholds.

        Returns:
            Current 30yr fixed rate, or 6.5 as a reasonable default.
        """
        rates = RealEstateProvider.get_mortgage_rates()
        rate = rates.get("30yr_fixed")
        if rate is not None:
            return float(rate)
        return 6.5
