"""Market data provider using yfinance for real stock/market data."""

import logging
import time
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

# TTL cache: 15 minutes
_CACHE_TTL_SECONDS = 900
_cache: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str) -> Any | None:
    """Get a value from cache if it exists and hasn't expired."""
    if key in _cache:
        ts, value = _cache[key]
        if time.time() - ts < _CACHE_TTL_SECONDS:
            return value
        del _cache[key]
    return None


def _cache_set(key: str, value: Any) -> None:
    """Store a value in cache with current timestamp."""
    _cache[key] = (time.time(), value)


def _get_yfinance():
    """Lazily import yfinance to avoid import errors when not installed."""
    try:
        import yfinance as yf
        return yf
    except ImportError:
        logger.warning(
            "yfinance is not installed. Install with: pip install yfinance>=0.2.30"
        )
        return None


# Sector ETF tickers mapped to sector names
SECTOR_ETFS: dict[str, str] = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLE": "Energy",
    "XLV": "Healthcare",
    "XLY": "Consumer Discretionary",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLRE": "Real Estate",
    "XLC": "Communication Services",
    "XLU": "Utilities",
    "XLP": "Consumer Staples",
}


class MarketDataProvider:
    """Provides real market data via yfinance with TTL caching."""

    @staticmethod
    def get_stock_prices(tickers: list[str]) -> dict[str, float]:
        """Get current prices for a list of tickers.

        Args:
            tickers: List of stock ticker symbols.

        Returns:
            Dict mapping ticker to current price. Missing tickers are omitted.
        """
        if not tickers:
            return {}

        cache_key = f"stock_prices:{'|'.join(sorted(tickers))}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        yf = _get_yfinance()
        if yf is None:
            logger.warning("yfinance unavailable, returning empty prices")
            return {}

        prices: dict[str, float] = {}
        try:
            data = yf.download(
                tickers=tickers,
                period="1d",
                progress=False,
                threads=True,
            )
            if data.empty:
                logger.warning("yfinance returned no data for %s", tickers)
                return prices

            # yfinance returns different structures for single vs multiple tickers
            if len(tickers) == 1:
                ticker = tickers[0]
                close_col = "Close"
                if close_col in data.columns and not data[close_col].empty:
                    val = data[close_col].iloc[-1]
                    if pd.notna(val):
                        prices[ticker] = float(val)
            else:
                close_data = data.get("Close")
                if close_data is not None:
                    if isinstance(close_data, pd.Series):
                        # Single column returned
                        val = close_data.iloc[-1]
                        if pd.notna(val):
                            prices[tickers[0]] = float(val)
                    else:
                        for ticker in tickers:
                            if ticker in close_data.columns:
                                val = close_data[ticker].iloc[-1]
                                if pd.notna(val):
                                    prices[ticker] = float(val)
        except Exception as e:
            logger.error("Failed to fetch stock prices: %s", e)

        if prices:
            _cache_set(cache_key, prices)
        return prices

    @staticmethod
    def get_stock_history(ticker: str, period: str = "1y") -> pd.DataFrame:
        """Get historical OHLCV data for a ticker.

        Args:
            ticker: Stock ticker symbol.
            period: Time period (e.g. '1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y').

        Returns:
            DataFrame with OHLCV data, or empty DataFrame on failure.
        """
        cache_key = f"history:{ticker}:{period}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        yf = _get_yfinance()
        if yf is None:
            return pd.DataFrame()

        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(period=period)
            if not hist.empty:
                _cache_set(cache_key, hist)
            return hist
        except Exception as e:
            logger.error("Failed to fetch history for %s: %s", ticker, e)
            return pd.DataFrame()

    @staticmethod
    def get_sector_performance() -> dict[str, dict]:
        """Get performance data for sector ETFs.

        Returns:
            Dict mapping sector name to performance dict with keys:
            'ticker', 'current_price', 'change_pct_1d', 'change_pct_1mo',
            'change_pct_ytd'.
        """
        cache_key = "sector_performance"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        yf = _get_yfinance()
        if yf is None:
            return {}

        result: dict[str, dict] = {}
        etf_tickers = list(SECTOR_ETFS.keys())

        try:
            # Get 1-month history for calculations
            data = yf.download(
                tickers=etf_tickers,
                period="1mo",
                progress=False,
                threads=True,
            )
            if data.empty:
                return result

            # Get YTD data separately
            ytd_data = yf.download(
                tickers=etf_tickers,
                period="ytd",
                progress=False,
                threads=True,
            )

            close = data.get("Close")
            ytd_close = ytd_data.get("Close") if not ytd_data.empty else None

            if close is None:
                return result

            for ticker, sector_name in SECTOR_ETFS.items():
                try:
                    if isinstance(close, pd.Series):
                        if len(etf_tickers) == 1 and ticker == etf_tickers[0]:
                            current = float(close.iloc[-1])
                            prev_day = float(close.iloc[-2]) if len(close) > 1 else current
                            first_month = float(close.iloc[0])
                        else:
                            continue
                    else:
                        if ticker not in close.columns:
                            continue
                        col = close[ticker].dropna()
                        if col.empty:
                            continue
                        current = float(col.iloc[-1])
                        prev_day = float(col.iloc[-2]) if len(col) > 1 else current
                        first_month = float(col.iloc[0])

                    change_1d = ((current - prev_day) / prev_day * 100) if prev_day else 0.0
                    change_1mo = ((current - first_month) / first_month * 100) if first_month else 0.0

                    change_ytd = 0.0
                    if ytd_close is not None:
                        try:
                            if isinstance(ytd_close, pd.Series):
                                ytd_start = float(ytd_close.iloc[0])
                            else:
                                ytd_col = ytd_close[ticker].dropna()
                                ytd_start = float(ytd_col.iloc[0]) if not ytd_col.empty else current
                            change_ytd = ((current - ytd_start) / ytd_start * 100) if ytd_start else 0.0
                        except (KeyError, IndexError):
                            pass

                    result[sector_name] = {
                        "ticker": ticker,
                        "current_price": current,
                        "change_pct_1d": round(change_1d, 2),
                        "change_pct_1mo": round(change_1mo, 2),
                        "change_pct_ytd": round(change_ytd, 2),
                    }
                except (KeyError, IndexError) as e:
                    logger.debug("Skipping sector %s: %s", ticker, e)
                    continue

        except Exception as e:
            logger.error("Failed to fetch sector performance: %s", e)

        if result:
            _cache_set(cache_key, result)
        return result

    @staticmethod
    def get_market_indicators() -> dict:
        """Get key market indicators: VIX, 10Y Treasury, DXY, Gold.

        Returns:
            Dict with indicator names as keys and dicts containing
            'value' and 'change_pct' as values.
        """
        cache_key = "market_indicators"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        yf = _get_yfinance()
        if yf is None:
            return {}

        indicators = {
            "VIX": "^VIX",
            "10Y_Treasury": "^TNX",
            "DXY": "DX-Y.NYB",
            "Gold": "GC=F",
        }

        result: dict[str, dict] = {}
        for name, ticker in indicators.items():
            try:
                stock = yf.Ticker(ticker)
                hist = stock.history(period="5d")
                if hist.empty:
                    continue
                current = float(hist["Close"].iloc[-1])
                previous = float(hist["Close"].iloc[-2]) if len(hist) > 1 else current
                change_pct = ((current - previous) / previous * 100) if previous else 0.0
                result[name] = {
                    "value": round(current, 4),
                    "change_pct": round(change_pct, 2),
                }
            except Exception as e:
                logger.debug("Failed to fetch indicator %s: %s", name, e)

        if result:
            _cache_set(cache_key, result)
        return result

    @staticmethod
    def get_portfolio_value(holdings: dict[str, float]) -> dict:
        """Calculate real portfolio value from holdings.

        Args:
            holdings: Dict mapping ticker to number of shares held.

        Returns:
            Dict with 'total_value', 'positions' (ticker -> value), and 'prices'.
        """
        if not holdings:
            return {"total_value": 0.0, "positions": {}, "prices": {}}

        tickers = list(holdings.keys())
        prices = MarketDataProvider.get_stock_prices(tickers)

        positions: dict[str, float] = {}
        total_value = 0.0
        for ticker, shares in holdings.items():
            price = prices.get(ticker, 0.0)
            value = shares * price
            positions[ticker] = value
            total_value += value

        return {
            "total_value": total_value,
            "positions": positions,
            "prices": prices,
        }

    @staticmethod
    def get_moving_averages(ticker: str) -> dict:
        """Get 50-day and 200-day moving averages for entry/exit signals.

        Args:
            ticker: Stock ticker symbol.

        Returns:
            Dict with 'ma_50', 'ma_200', 'current_price', 'above_ma_50',
            'above_ma_200', 'golden_cross', 'death_cross'.
        """
        cache_key = f"ma:{ticker}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        hist = MarketDataProvider.get_stock_history(ticker, period="1y")
        if hist.empty or len(hist) < 50:
            return {
                "ma_50": 0.0,
                "ma_200": 0.0,
                "current_price": 0.0,
                "above_ma_50": False,
                "above_ma_200": False,
                "golden_cross": False,
                "death_cross": False,
            }

        close = hist["Close"]
        current_price = float(close.iloc[-1])
        ma_50 = float(close.rolling(window=50).mean().iloc[-1])
        ma_200 = float(close.rolling(window=200).mean().iloc[-1]) if len(close) >= 200 else 0.0

        golden_cross = False
        death_cross = False
        if len(close) >= 200:
            ma_50_series = close.rolling(window=50).mean()
            ma_200_series = close.rolling(window=200).mean()
            if len(ma_50_series.dropna()) >= 2 and len(ma_200_series.dropna()) >= 2:
                prev_diff = float(ma_50_series.iloc[-2]) - float(ma_200_series.iloc[-2])
                curr_diff = float(ma_50_series.iloc[-1]) - float(ma_200_series.iloc[-1])
                if prev_diff < 0 and curr_diff > 0:
                    golden_cross = True
                elif prev_diff > 0 and curr_diff < 0:
                    death_cross = True

        result = {
            "ma_50": round(ma_50, 2),
            "ma_200": round(ma_200, 2) if ma_200 else 0.0,
            "current_price": round(current_price, 2),
            "above_ma_50": current_price > ma_50,
            "above_ma_200": current_price > ma_200 if ma_200 else False,
            "golden_cross": golden_cross,
            "death_cross": death_cross,
        }
        _cache_set(cache_key, result)
        return result

    @staticmethod
    def get_dividend_yield(ticker: str) -> float:
        """Get trailing dividend yield for a ticker.

        Args:
            ticker: Stock ticker symbol.

        Returns:
            Dividend yield as a percentage (e.g. 2.5 for 2.5%), or 0.0 if unavailable.
        """
        cache_key = f"div_yield:{ticker}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        yf = _get_yfinance()
        if yf is None:
            return 0.0

        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            div_yield = info.get("dividendYield") or info.get("trailingAnnualDividendYield")
            if div_yield is not None:
                result = round(float(div_yield) * 100, 2)
                _cache_set(cache_key, result)
                return result
        except Exception as e:
            logger.debug("Failed to fetch dividend yield for %s: %s", ticker, e)

        return 0.0

    @staticmethod
    def get_historical_annual_return(ticker: str, years: int = 10) -> float:
        """Calculate historical annualized return for a ticker.

        Args:
            ticker: Stock ticker symbol.
            years: Number of years to look back.

        Returns:
            Annualized return as a decimal (e.g. 0.10 for 10%), or 0.08 as default.
        """
        cache_key = f"hist_return:{ticker}:{years}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        period = f"{years}y"
        hist = MarketDataProvider.get_stock_history(ticker, period=period)
        if hist.empty or len(hist) < 252:
            return 0.08  # default 8%

        try:
            start_price = float(hist["Close"].iloc[0])
            end_price = float(hist["Close"].iloc[-1])
            if start_price <= 0:
                return 0.08
            total_return = end_price / start_price
            actual_years = len(hist) / 252.0
            annualized = total_return ** (1 / actual_years) - 1
            result = round(annualized, 4)
            _cache_set(cache_key, result)
            return result
        except Exception as e:
            logger.debug("Failed to calculate historical return for %s: %s", ticker, e)
            return 0.08

    @staticmethod
    def clear_cache() -> None:
        """Clear all cached data."""
        _cache.clear()
