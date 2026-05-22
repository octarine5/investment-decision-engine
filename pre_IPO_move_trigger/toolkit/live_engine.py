#!/usr/bin/env python3
"""
Live Pre-IPO Decision Engine
Pulls real market data to auto-score market scenario signals,
then combines with local scorecards for a hybrid assessment.
"""

import argparse
import csv
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yfinance as yf
import pandas as pd
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# 1. Market Data Fetchers
# ---------------------------------------------------------------------------

class MarketData:
    """Fetch and cache market data for a single session."""

    def __init__(self):
        self._cache = {}

    def _get(self, ticker, period="3mo"):
        key = f"{ticker}_{period}"
        if key not in self._cache:
            t = yf.Ticker(ticker)
            self._cache[key] = t.history(period=period)
        return self._cache[key]

    def _safe_get(self, ticker, period="3mo"):
        try:
            df = self._get(ticker, period)
            if df.empty:
                return None
            return df
        except Exception:
            return None

    # --- Indices & Broad Market ---

    def sp500(self):
        return self._safe_get("^GSPC")

    def nasdaq(self):
        return self._safe_get("^IXIC")

    def vix(self):
        return self._safe_get("^VIX")

    def ten_year_yield(self):
        return self._safe_get("^TNX")

    # --- Sector / Theme ETFs ---

    def ai_etf(self):
        """Global X AI & Technology ETF"""
        return self._safe_get("AIQ")

    def software_etf(self):
        """iShares Expanded Tech-Software ETF"""
        return self._safe_get("IGV")

    def ipo_etf(self):
        """Renaissance IPO ETF"""
        return self._safe_get("IPO")

    def cloud_etf(self):
        """WisdomTree Cloud Computing ETF"""
        return self._safe_get("WCLD")

    # --- VC / Private Markets Proxies ---

    def vc_proxy(self):
        """Use ARK Innovation as a VC sentiment proxy"""
        return self._safe_get("ARKK")

    # --- Single Stock Comps (public AI companies) ---

    def ai_comps(self):
        tickers = ["NVDA", "MSFT", "GOOGL", "META", "PLTR", "SNOW", "DDOG", "MDB"]
        results = {}
        for t in tickers:
            df = self._safe_get(t, "3mo")
            if df is not None and not df.empty:
                results[t] = df
        return results


# ---------------------------------------------------------------------------
# 2. Signal Scorers
# ---------------------------------------------------------------------------

def pct_change(df, days=30):
    """Return percentage change over last N trading days."""
    if df is None or len(df) < 2:
        return None
    n = min(days, len(df) - 1)
    old = df["Close"].iloc[-n - 1]
    new = df["Close"].iloc[-1]
    if old == 0:
        return None
    return round(((new - old) / old) * 100, 2)


def trend_direction(df, short=5, long=20):
    """Return 'up', 'down', or 'flat' based on moving average crossover."""
    if df is None or len(df) < long:
        return "unknown"
    ma_short = df["Close"].rolling(short).mean().iloc[-1]
    ma_long = df["Close"].rolling(long).mean().iloc[-1]
    diff = (ma_short - ma_long) / ma_long * 100
    if diff > 1.5:
        return "up"
    elif diff < -1.5:
        return "down"
    return "flat"


def volatility_level(df, window=20):
    """Annualized volatility as percentage."""
    if df is None or len(df) < window:
        return None
    returns = df["Close"].pct_change().dropna()
    vol = returns.tail(window).std() * (252 ** 0.5) * 100
    return round(vol, 1)


def current_price(df):
    if df is None or df.empty:
        return None
    return round(df["Close"].iloc[-1], 2)


# ---------------------------------------------------------------------------
# 3. Market Scenario Auto-Scorer
# ---------------------------------------------------------------------------

def score_market_scenarios(md: MarketData):
    """
    Auto-generate market scenario signals from live data.
    Returns a list of dicts matching market_scenarios.csv schema.
    """
    signals = []

    # --- BULL signals ---

    # 1. Category acceleration: AI ETF + software ETF trending up
    ai = md.ai_etf()
    sw = md.software_etf()
    ai_chg = pct_change(ai, 30)
    sw_chg = pct_change(sw, 30)
    ai_trend = trend_direction(ai)
    if ai_chg is not None and sw_chg is not None:
        avg = (ai_chg + sw_chg) / 2
        if avg > 5:
            status = "green"
        elif avg > 0:
            status = "yellow"
        else:
            status = "red"
        note = f"AI ETF {ai_chg:+.1f}% / Software ETF {sw_chg:+.1f}% (30d). AI trend: {ai_trend}"
    else:
        status, note = "unknown", "Could not fetch AI/Software ETF data"
    signals.append({"scenario": "bull", "signal": "category_acceleration", "weight": 8,
                     "status": status, "notes": note, "source": "live"})

    # 2. Customer pull: use NASDAQ momentum as demand proxy
    nq = md.nasdaq()
    nq_chg = pct_change(nq, 30)
    nq_trend = trend_direction(nq)
    if nq_chg is not None:
        if nq_chg > 5:
            status = "green"
        elif nq_chg > -2:
            status = "yellow"
        else:
            status = "red"
        note = f"NASDAQ {nq_chg:+.1f}% (30d), trend: {nq_trend}"
    else:
        status, note = "unknown", "Could not fetch NASDAQ data"
    signals.append({"scenario": "bull", "signal": "customer_pull", "weight": 9,
                     "status": status, "notes": note, "source": "live"})

    # 3. Leadership stability: use VIX as stability proxy (low VIX = stable environment)
    vix = md.vix()
    vix_price = current_price(vix)
    if vix_price is not None:
        if vix_price < 16:
            status = "green"
        elif vix_price < 25:
            status = "yellow"
        else:
            status = "red"
        note = f"VIX at {vix_price} (market fear gauge: <16 calm, 16-25 elevated, >25 fearful)"
    else:
        status, note = "unknown", "Could not fetch VIX data"
    signals.append({"scenario": "bull", "signal": "leadership_stability", "weight": 7,
                     "status": status, "notes": note, "source": "live"})

    # 4. Efficient growth: AI comps average performance
    comps = md.ai_comps()
    if comps:
        comp_changes = {}
        for ticker, df in comps.items():
            c = pct_change(df, 30)
            if c is not None:
                comp_changes[ticker] = c
        if comp_changes:
            avg_comp = sum(comp_changes.values()) / len(comp_changes)
            top = max(comp_changes, key=comp_changes.get)
            bot = min(comp_changes, key=comp_changes.get)
            if avg_comp > 5:
                status = "green"
            elif avg_comp > -2:
                status = "yellow"
            else:
                status = "red"
            note = (f"AI comps avg {avg_comp:+.1f}% (30d). "
                    f"Best: {top} {comp_changes[top]:+.1f}%, "
                    f"Worst: {bot} {comp_changes[bot]:+.1f}%")
        else:
            status, note = "unknown", "Could not calculate comp changes"
    else:
        status, note = "unknown", "Could not fetch AI comp data"
    signals.append({"scenario": "bull", "signal": "efficient_growth", "weight": 8,
                     "status": status, "notes": note, "source": "live"})

    # --- BASE signals ---

    # 5. Execution rhythm: S&P 500 stability (low vol = stable execution environment)
    sp = md.sp500()
    sp_vol = volatility_level(sp)
    sp_chg = pct_change(sp, 30)
    if sp_vol is not None:
        if sp_vol < 15:
            status = "green"
        elif sp_vol < 25:
            status = "yellow"
        else:
            status = "red"
        note = f"S&P 500 annualized vol {sp_vol}%, 30d change {sp_chg:+.1f}%"
    else:
        status, note = "unknown", "Could not compute S&P volatility"
    signals.append({"scenario": "base", "signal": "execution_rhythm", "weight": 9,
                     "status": status, "notes": note, "source": "live"})

    # 6. Resource access: VC sentiment proxy (ARKK)
    arkk = md.vc_proxy()
    arkk_chg = pct_change(arkk, 30)
    arkk_trend = trend_direction(arkk)
    if arkk_chg is not None:
        if arkk_chg > 5:
            status = "green"
        elif arkk_chg > -5:
            status = "yellow"
        else:
            status = "red"
        note = f"ARKK (VC proxy) {arkk_chg:+.1f}% (30d), trend: {arkk_trend}"
    else:
        status, note = "unknown", "Could not fetch ARKK data"
    signals.append({"scenario": "base", "signal": "resource_access", "weight": 8,
                     "status": status, "notes": note, "source": "live"})

    # 7. Promotion visibility: cloud/SaaS sector health
    cloud = md.cloud_etf()
    cloud_chg = pct_change(cloud, 30)
    if cloud_chg is not None:
        if cloud_chg > 3:
            status = "green"
        elif cloud_chg > -3:
            status = "yellow"
        else:
            status = "red"
        note = f"Cloud ETF (WCLD) {cloud_chg:+.1f}% (30d)"
    else:
        status, note = "unknown", "Could not fetch Cloud ETF data"
    signals.append({"scenario": "base", "signal": "promotion_visibility", "weight": 7,
                     "status": status, "notes": note, "source": "live"})

    # 8. Scope expansion: software multiples trend
    igv = md.software_etf()
    igv_chg_60 = pct_change(igv, 60)
    if igv_chg_60 is not None:
        if igv_chg_60 > 5:
            status = "green"
        elif igv_chg_60 > -5:
            status = "yellow"
        else:
            status = "red"
        note = f"Software ETF (IGV) {igv_chg_60:+.1f}% (60d) — expanding multiples favor scope growth"
    else:
        status, note = "unknown", "Could not fetch software ETF 60d data"
    signals.append({"scenario": "base", "signal": "scope_expansion", "weight": 8,
                     "status": status, "notes": note, "source": "live"})

    # --- BEAR signals ---

    # 9. Hiring freeze: use tech layoffs signal — rising yields + falling ARKK
    tnx = md.ten_year_yield()
    tnx_price = current_price(tnx)
    arkk_chg_60 = pct_change(arkk, 60)
    if tnx_price is not None and arkk_chg_60 is not None:
        if tnx_price > 4.5 and arkk_chg_60 < -10:
            status = "red"
        elif tnx_price > 4.0 or arkk_chg_60 < -5:
            status = "yellow"
        else:
            status = "green"
        note = f"10Y yield {tnx_price}%, ARKK 60d {arkk_chg_60:+.1f}%. High rates + falling growth = freeze risk"
    else:
        status, note = "unknown", "Could not fetch yield/ARKK data"
    signals.append({"scenario": "bear", "signal": "hiring_freeze", "weight": 9,
                     "status": status, "notes": note, "source": "live"})

    # 10. Layering risk: cannot be auto-scored (internal company signal)
    signals.append({"scenario": "bear", "signal": "layering_risk", "weight": 8,
                     "status": "unknown", "notes": "Manual signal — requires internal company intel. Update via observer.py --market -i",
                     "source": "manual"})

    # 11. Equity timeline slip: IPO ETF performance as proxy
    ipo = md.ipo_etf()
    ipo_chg = pct_change(ipo, 30)
    ipo_chg_90 = pct_change(ipo, 60)
    if ipo_chg is not None:
        if ipo_chg > 5 and (ipo_chg_90 or 0) > 5:
            status = "green"
        elif ipo_chg > -5:
            status = "yellow"
        else:
            status = "red"
        note = f"IPO ETF 30d {ipo_chg:+.1f}%, 60d {ipo_chg_90:+.1f}%. Weak IPO market = timeline slip risk"
    else:
        status, note = "unknown", "Could not fetch IPO ETF data"
    signals.append({"scenario": "bear", "signal": "equity_timeline_slip", "weight": 9,
                     "status": status, "notes": note, "source": "live"})

    # 12. Strategy instability: broad market drawdown as proxy
    sp_chg_60 = pct_change(sp, 60)
    sp_trend = trend_direction(sp)
    if sp_chg_60 is not None:
        if sp_chg_60 < -10:
            status = "red"
        elif sp_chg_60 < -3:
            status = "yellow"
        else:
            status = "green"
        note = f"S&P 500 60d {sp_chg_60:+.1f}%, trend: {sp_trend}. Sharp drawdowns cause strategy pivots"
    else:
        status, note = "unknown", "Could not compute S&P 60d change"
    signals.append({"scenario": "bear", "signal": "strategy_instability", "weight": 10,
                     "status": status, "notes": note, "source": "live"})

    return signals


# ---------------------------------------------------------------------------
# 4. IPO Market Scanner
# ---------------------------------------------------------------------------

def scan_ipo_market():
    """Fetch recent IPO pipeline and performance data."""
    results = {
        "ipo_etf_price": None,
        "ipo_etf_30d": None,
        "recent_ipos": [],
        "ipo_window_assessment": "unknown",
    }

    try:
        ipo = yf.Ticker("IPO")
        hist = ipo.history(period="3mo")
        if not hist.empty:
            results["ipo_etf_price"] = round(hist["Close"].iloc[-1], 2)
            results["ipo_etf_30d"] = pct_change(hist, 30)
    except Exception:
        pass

    # Check a few notable recent/upcoming IPOs
    recent_tickers = ["ARM", "BIRK", "VIK", "CART", "RDDT"]
    for t in recent_tickers:
        try:
            tk = yf.Ticker(t)
            info = tk.info
            if info and info.get("shortName"):
                hist = tk.history(period="1mo")
                chg = pct_change(hist, 20) if not hist.empty else None
                results["recent_ipos"].append({
                    "ticker": t,
                    "name": info.get("shortName", t),
                    "price": current_price(hist),
                    "30d_change": chg,
                })
        except Exception:
            continue

    # Assess IPO window
    etf_chg = results["ipo_etf_30d"]
    if etf_chg is not None:
        if etf_chg > 5:
            results["ipo_window_assessment"] = "open"
        elif etf_chg > -5:
            results["ipo_window_assessment"] = "selective"
        else:
            results["ipo_window_assessment"] = "closing"

    return results


# ---------------------------------------------------------------------------
# 5. AI Sector Deep Dive
# ---------------------------------------------------------------------------

def ai_sector_report(md: MarketData):
    """Build an AI sector health report from live data."""
    report = {"comps": [], "sector_health": "unknown", "narrative": ""}

    comps = md.ai_comps()
    comp_list = []
    for ticker, df in comps.items():
        chg = pct_change(df, 30)
        tr = trend_direction(df)
        vol = volatility_level(df)
        price = current_price(df)
        comp_list.append({
            "ticker": ticker,
            "price": price,
            "change_30d": chg,
            "trend": tr,
            "volatility": vol,
        })
    report["comps"] = sorted(comp_list, key=lambda x: x.get("change_30d") or -999, reverse=True)

    # Overall sector health
    changes = [c["change_30d"] for c in comp_list if c["change_30d"] is not None]
    if changes:
        avg = sum(changes) / len(changes)
        up_count = sum(1 for c in changes if c > 0)
        if avg > 5 and up_count >= len(changes) * 0.7:
            report["sector_health"] = "strong"
        elif avg > -2:
            report["sector_health"] = "mixed"
        else:
            report["sector_health"] = "weak"
        report["narrative"] = (
            f"AI sector avg 30d return: {avg:+.1f}%. "
            f"{up_count}/{len(changes)} stocks positive. "
            f"Sector health: {report['sector_health'].upper()}"
        )

    return report


# ---------------------------------------------------------------------------
# 6. Combined Live + Local Scoring
# ---------------------------------------------------------------------------

def read_csv_rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def weighted_percent(rows, score_field="score", weight_field="weight", max_score=5):
    wt, mx = 0.0, 0.0
    for row in rows:
        try:
            w = float(row[weight_field])
            s = float(row[score_field])
        except (KeyError, TypeError, ValueError):
            continue
        wt += w * s
        mx += w * max_score
    return 0.0 if mx == 0 else round((wt / mx) * 100, 1)


STATUS_SCORE = {"green": 5, "yellow": 3, "red": 1, "unknown": 0}


def market_health_score(signals):
    """Convert market signals to a weighted percentage score."""
    rows = []
    for s in signals:
        score = STATUS_SCORE.get(s["status"], 0)
        rows.append({"score": score, "weight": s["weight"]})
    return weighted_percent(rows)


def scenario_summary(signals, scenario):
    subset = [s for s in signals if s["scenario"] == scenario]
    g = sum(1 for s in subset if s["status"] == "green")
    y = sum(1 for s in subset if s["status"] == "yellow")
    r = sum(1 for s in subset if s["status"] == "red")
    u = sum(1 for s in subset if s["status"] == "unknown")
    if r >= 2:
        health = "WEAK"
    elif g >= len(subset) * 0.6:
        health = "HEALTHY"
    else:
        health = "MIXED"
    return {"green": g, "yellow": y, "red": r, "unknown": u, "health": health}


def load_local_scores():
    """Load decision and progress scores from local CSVs."""
    result = {}
    dec_path = ROOT / "decision_scorecard.csv"
    prog_path = ROOT / "progress_scorecard.csv"
    int_path = ROOT / "interview_kit_tracker.csv"

    if dec_path.exists():
        rows = read_csv_rows(dec_path)
        result["decision_score"] = weighted_percent(rows)
        # Category breakdown
        cats = {}
        for row in rows:
            cat = row.get("category", "other")
            cats.setdefault(cat, []).append(row)
        result["decision_categories"] = {c: weighted_percent(rs) for c, rs in cats.items()}
    else:
        result["decision_score"] = 0

    if prog_path.exists():
        result["progress_score"] = weighted_percent(read_csv_rows(prog_path))
    else:
        result["progress_score"] = 0

    if int_path.exists():
        rows = read_csv_rows(int_path)
        prepared = sum(1 for r in rows if float(r.get("score", 0) or 0) > 0)
        result["interviews_prepared"] = prepared
        result["interviews_total"] = len(rows)
    else:
        result["interviews_prepared"] = 0
        result["interviews_total"] = 0

    return result


# ---------------------------------------------------------------------------
# 7. Alert Engine
# ---------------------------------------------------------------------------

def evaluate_live_alerts(signals, local_scores):
    """Fire alerts based on live + local data."""
    alerts = []

    # Market alerts
    bull = scenario_summary(signals, "bull")
    bear = scenario_summary(signals, "bear")

    if bear["red"] >= 2:
        alerts.append({
            "severity": "critical",
            "message": f"BEAR SCENARIO ACTIVE: {bear['red']} red signals. Activate exit planning.",
        })
    if bear["red"] >= 1:
        alerts.append({
            "severity": "warning",
            "message": f"Bear risk elevated: {bear['red']} red signal(s). Monitor closely.",
        })
    if bull["green"] >= 3:
        alerts.append({
            "severity": "positive",
            "message": f"Bull signals strong: {bull['green']} green. Market conditions favor aggressive positioning.",
        })

    # Equity timeline
    for s in signals:
        if s["signal"] == "equity_timeline_slip" and s["status"] == "red":
            alerts.append({
                "severity": "critical",
                "message": "IPO market deteriorating. Equity timeline slip risk is HIGH.",
            })

    # Decision score alerts
    dec = local_scores.get("decision_score", 0)
    if dec > 0 and dec < 55:
        alerts.append({
            "severity": "warning",
            "message": f"Decision score {dec}% — below pass threshold (55%). Recommend PASS on this opportunity.",
        })

    # VIX spike
    for s in signals:
        if s["signal"] == "leadership_stability" and s["status"] == "red":
            alerts.append({
                "severity": "warning",
                "message": "VIX elevated (>25). Market fear is high — expect hiring slowdowns and budget cuts.",
            })

    return alerts


# ---------------------------------------------------------------------------
# 8. Display
# ---------------------------------------------------------------------------

def bar(value, max_val=100, width=30):
    filled = int(width * min(value, max_val) / max_val) if max_val > 0 else 0
    return "[" + "=" * filled + ">" + " " * (width - filled - 1) + "]"


STATUS_ICON = {"green": "[+]", "yellow": "[~]", "red": "[!]", "unknown": "[?]"}
SEVERITY_ICON = {"critical": "!!!", "warning": " ! ", "positive": " + "}


def print_header(title):
    print()
    print("=" * 70)
    print(f"  {title}")
    print("=" * 70)


def display_live_dashboard(signals, local_scores, ipo_data, ai_report, alerts):
    """Full live dashboard output."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    print_header(f"LIVE Pre-IPO Decision Dashboard  |  {now}")

    # --- Market Scenarios (Live) ---
    print(f"\n  MARKET SIGNALS (live data)")
    print(f"  {'─' * 66}")
    for scenario in ["bull", "base", "bear"]:
        summ = scenario_summary(signals, scenario)
        print(f"\n    {scenario.upper()}  G={summ['green']} Y={summ['yellow']} "
              f"R={summ['red']} U={summ['unknown']}  -> {summ['health']}")
        for s in signals:
            if s["scenario"] == scenario:
                icon = STATUS_ICON.get(s["status"], "[?]")
                note = s["notes"][:65] if s["notes"] else ""
                src = "LIVE" if s.get("source") == "live" else "MANUAL"
                print(f"      {icon} {s['signal']:<25} wt={s['weight']:<2}  {note}")

    mkt_score = market_health_score(signals)
    print(f"\n  Market Health Score: {mkt_score}%")
    print(f"    {bar(mkt_score)} {mkt_score}/100")

    # --- AI Sector ---
    print(f"\n  AI SECTOR REPORT")
    print(f"  {'─' * 66}")
    if ai_report["comps"]:
        print(f"    {'Ticker':<8} {'Price':>8} {'30d':>8} {'Trend':>8} {'Vol':>6}")
        for c in ai_report["comps"]:
            chg = f"{c['change_30d']:+.1f}%" if c["change_30d"] is not None else "N/A"
            vol = f"{c['volatility']}%" if c["volatility"] is not None else "N/A"
            price = f"${c['price']}" if c["price"] else "N/A"
            print(f"    {c['ticker']:<8} {price:>8} {chg:>8} {c['trend']:>8} {vol:>6}")
    print(f"\n    {ai_report.get('narrative', 'No data')}")

    # --- IPO Window ---
    print(f"\n  IPO MARKET WINDOW")
    print(f"  {'─' * 66}")
    window = ipo_data.get("ipo_window_assessment", "unknown").upper()
    etf_price = ipo_data.get("ipo_etf_price", "N/A")
    etf_chg = ipo_data.get("ipo_etf_30d")
    etf_chg_str = f"{etf_chg:+.1f}%" if etf_chg is not None else "N/A"
    print(f"    IPO ETF: ${etf_price}  30d: {etf_chg_str}  Window: {window}")
    if ipo_data.get("recent_ipos"):
        print(f"\n    Recent IPOs:")
        for ipo in ipo_data["recent_ipos"]:
            chg = f"{ipo['30d_change']:+.1f}%" if ipo.get("30d_change") is not None else "N/A"
            print(f"      {ipo['ticker']:<6} {ipo.get('name', ''):<25} ${ipo.get('price', 'N/A'):>8}  30d: {chg}")

    # --- Local Scores ---
    dec = local_scores.get("decision_score", 0)
    prog = local_scores.get("progress_score", 0)
    int_p = local_scores.get("interviews_prepared", 0)
    int_t = local_scores.get("interviews_total", 0)

    print(f"\n  LOCAL SCORES")
    print(f"  {'─' * 66}")

    if dec >= 82:
        rec = "JOIN AGGRESSIVELY"
    elif dec >= 68:
        rec = "JOIN CAREFULLY"
    elif dec >= 55:
        rec = "WAIT AND WATCH"
    else:
        rec = "PASS"
    print(f"    Decision:   {dec}% -> {rec}")
    print(f"      {bar(dec)} {dec}/100")

    cats = local_scores.get("decision_categories", {})
    for cat, score in sorted(cats.items()):
        print(f"        {cat:<15} {bar(score, width=20)} {score}/100")

    if prog >= 75:
        pstate = "ON TRACK"
    elif prog >= 55:
        pstate = "MIXED"
    else:
        pstate = "AT RISK"
    print(f"    Progress:   {prog}% -> {pstate}")
    print(f"      {bar(prog)} {prog}/100")

    int_pct = round(int_p / int_t * 100) if int_t > 0 else 0
    print(f"    Interviews: {int_p}/{int_t} ({int_pct}%)")

    # --- Combined Assessment ---
    print(f"\n  COMBINED ASSESSMENT")
    print(f"  {'─' * 66}")
    combined = round((dec * 0.4 + mkt_score * 0.35 + prog * 0.25), 1)
    if combined >= 75:
        overall = "STRONG POSITION"
    elif combined >= 55:
        overall = "MODERATE — PROCEED WITH CAUTION"
    else:
        overall = "WEAK — RECONSIDER OR WAIT"
    print(f"    Combined Score: {combined}% (decision 40%, market 35%, progress 25%)")
    print(f"    {bar(combined)} -> {overall}")

    # --- Alerts ---
    if alerts:
        print(f"\n  ALERTS ({len(alerts)})")
        print(f"  {'─' * 66}")
        for a in alerts:
            icon = SEVERITY_ICON.get(a["severity"], " ? ")
            print(f"    [{icon}] {a['message']}")
    else:
        print(f"\n  No alerts.")

    print()


# ---------------------------------------------------------------------------
# 9. Export / Logging
# ---------------------------------------------------------------------------

def save_live_snapshot(signals, local_scores, ipo_data, ai_report, alerts):
    """Save a timestamped JSON snapshot to logs/."""
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    snapshot = {
        "timestamp": ts,
        "market_signals": signals,
        "local_scores": local_scores,
        "ipo_data": ipo_data,
        "ai_sector": ai_report,
        "alerts": [a for a in alerts],
        "market_health_score": market_health_score(signals),
    }
    path = LOGS / f"live_snapshot_{ts}.json"
    path.write_text(json.dumps(snapshot, indent=2, default=str), encoding="utf-8")
    return path


def update_market_csv(signals):
    """Write live signals back to market_scenarios.csv so local tools stay in sync."""
    path = ROOT / "market_scenarios.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["scenario", "signal", "weight", "status", "notes"])
        writer.writeheader()
        for s in signals:
            writer.writerow({
                "scenario": s["scenario"],
                "signal": s["signal"],
                "weight": s["weight"],
                "status": s["status"],
                "notes": s["notes"],
            })


# ---------------------------------------------------------------------------
# 10. CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Live Pre-IPO Decision Engine")
    parser.add_argument("--dashboard", action="store_true",
                        help="Full live dashboard with market data")
    parser.add_argument("--market-only", action="store_true",
                        help="Show live market signals only")
    parser.add_argument("--ai-sector", action="store_true",
                        help="AI sector deep dive")
    parser.add_argument("--ipo-scan", action="store_true",
                        help="IPO market window scan")
    parser.add_argument("--sync", action="store_true",
                        help="Update market_scenarios.csv with live data")
    parser.add_argument("--snapshot", action="store_true",
                        help="Save full snapshot to logs/")
    parser.add_argument("--json", action="store_true",
                        help="Output as JSON instead of formatted text")

    args = parser.parse_args()

    if not any([args.dashboard, args.market_only, args.ai_sector,
                args.ipo_scan, args.sync, args.snapshot]):
        args.dashboard = True

    print("Fetching live market data...", flush=True)
    md = MarketData()

    # Fetch all data
    signals = score_market_scenarios(md)
    local_scores = load_local_scores()
    ipo_data = scan_ipo_market()
    ai_report = ai_sector_report(md)
    alerts = evaluate_live_alerts(signals, local_scores)

    if args.json:
        output = {
            "market_signals": signals,
            "local_scores": local_scores,
            "ipo_data": ipo_data,
            "ai_sector": ai_report,
            "alerts": alerts,
            "market_health_score": market_health_score(signals),
        }
        print(json.dumps(output, indent=2, default=str))
        return

    if args.market_only:
        print_header("Live Market Signals")
        for s in signals:
            icon = STATUS_ICON.get(s["status"], "[?]")
            print(f"  {s['scenario']:<6} {icon} {s['signal']:<25} wt={s['weight']:<2}  {s['notes']}")
        mkt_score = market_health_score(signals)
        print(f"\n  Market Health Score: {mkt_score}%")
        print()

    elif args.ai_sector:
        print_header("AI Sector Report")
        if ai_report["comps"]:
            print(f"  {'Ticker':<8} {'Price':>8} {'30d':>8} {'Trend':>8} {'Vol':>6}")
            for c in ai_report["comps"]:
                chg = f"{c['change_30d']:+.1f}%" if c["change_30d"] is not None else "N/A"
                vol = f"{c['volatility']}%" if c["volatility"] is not None else "N/A"
                price = f"${c['price']}" if c["price"] else "N/A"
                print(f"  {c['ticker']:<8} {price:>8} {chg:>8} {c['trend']:>8} {vol:>6}")
        print(f"\n  {ai_report.get('narrative', 'No data')}")
        print()

    elif args.ipo_scan:
        print_header("IPO Market Window")
        window = ipo_data.get("ipo_window_assessment", "unknown").upper()
        print(f"  IPO ETF: ${ipo_data.get('ipo_etf_price', 'N/A')}  "
              f"30d: {ipo_data.get('ipo_etf_30d', 'N/A')}%  Window: {window}")
        if ipo_data.get("recent_ipos"):
            print(f"\n  Recent IPOs:")
            for ipo in ipo_data["recent_ipos"]:
                chg = f"{ipo['30d_change']:+.1f}%" if ipo.get("30d_change") is not None else "N/A"
                print(f"    {ipo['ticker']:<6} {ipo.get('name', ''):<25} "
                      f"${ipo.get('price', 'N/A'):>8}  30d: {chg}")
        print()

    elif args.dashboard:
        display_live_dashboard(signals, local_scores, ipo_data, ai_report, alerts)

    if args.sync:
        update_market_csv(signals)
        print(f"  >> market_scenarios.csv updated with live data")

    if args.snapshot:
        path = save_live_snapshot(signals, local_scores, ipo_data, ai_report, alerts)
        print(f"  >> Snapshot saved to {path}")
    else:
        # Always auto-save snapshot
        save_live_snapshot(signals, local_scores, ipo_data, ai_report, alerts)


if __name__ == "__main__":
    main()
