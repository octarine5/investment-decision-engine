"""FastAPI backend for the Wealth Empire Planner web UI."""

import asyncio
import logging
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.core.config import Config
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.orchestrator import Orchestrator
from agents.data.context_builder import build_real_context
from agents.data.market_data_provider import MarketDataProvider
from agents.data.portfolio_provider import PortfolioProvider
from agents.data.user_financial_provider import UserFinancialProvider
from agents.data.real_estate_provider import RealEstateProvider
from agents.data.tax_data_provider import TaxDataProvider
from agents.scheduler import scheduler, ScheduleJob
from agents.notifications import notification_manager, NotificationConfig, Notification
from agents.action_items import action_manager, ActionItem

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


# ---- Scheduler callbacks ----

async def _scheduler_run_callback(job_type: str, phase: str, stage: str) -> dict:
    """Run an analysis job for the scheduler."""
    config = _load_config()
    orch = Orchestrator(config)
    phase_map = {"lean": FirePhase.LEAN, "fat": FirePhase.FAT, "ultimate": FirePhase.ULTIMATE}
    if phase in phase_map:
        orch.transition_phase(phase_map[phase])

    stage_map = {
        "prep": Stage.PREP, "funding": Stage.FUNDING, "strategy": Stage.STRATEGY,
        "investment": Stage.INVESTMENT, "rebalancing": Stage.REBALANCING,
    }
    if stage in stage_map:
        orch.set_stage(stage_map[stage])

    if job_type == "market_sync":
        tickers = list(config.stock_config.index_funds) + list(config.stock_config.growth_targets)
        prices = MarketDataProvider.get_stock_prices(tickers)
        indicators = MarketDataProvider.get_market_indicators()
        alerts = []
        recs = []
        vix = indicators.get("VIX", {}).get("value", 0)
        if vix > 25:
            alerts.append(f"VIX elevated at {vix:.1f} — market uncertainty high")
        for ticker, price in prices.items():
            ma = MarketDataProvider.get_moving_averages(ticker)
            if ma.get("death_cross"):
                alerts.append(f"DEATH CROSS: {ticker} — bearish signal")
            elif ma.get("golden_cross"):
                recs.append(f"GOLDEN CROSS: {ticker} — bullish signal")
        return {"alerts": alerts, "recommendations": recs}

    if job_type == "portfolio_check":
        summary = PortfolioProvider.get_portfolio_summary()
        alerts = []
        for ticker, h in summary.get("holdings", {}).items():
            if h.get("gain_pct", 0) <= -15:
                alerts.append(f"CUT-LOSS: {ticker} down {h['gain_pct']:.1f}%")
        return {"alerts": alerts, "recommendations": []}

    # Default: full_analysis or rebalance_check
    context = await build_real_context(config)
    result = await orch.run_analysis(context)
    return {"alerts": result.alerts, "recommendations": result.recommendations}


async def _scheduler_notify_callback(notif_type, job_name, items, job):
    return await notification_manager.send(notif_type, job_name, items, job)


async def _scheduler_action_callback(job, alerts, recs):
    return await action_manager.generate_from_analysis(job, alerts, recs)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start scheduler on app startup, stop on shutdown."""
    scheduler.set_callbacks(
        run_callback=_scheduler_run_callback,
        notify_callback=_scheduler_notify_callback,
        action_callback=_scheduler_action_callback,
    )
    scheduler.start()
    logger.info("Scheduler started with %d jobs", len(scheduler.list_jobs()))
    yield
    scheduler.stop()
    logger.info("Scheduler stopped")


STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_CONFIG = Path(__file__).parent.parent / "config" / "default_config.yaml"

app = FastAPI(title="Wealth Empire Planner", version="2.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _load_config() -> Config:
    if DEFAULT_CONFIG.exists():
        return Config.from_yaml(DEFAULT_CONFIG)
    return Config()


def _create_orchestrator(phase: str | None = None) -> Orchestrator:
    config = _load_config()
    orch = Orchestrator(config)
    if phase:
        phase_map = {"lean": FirePhase.LEAN, "fat": FirePhase.FAT, "ultimate": FirePhase.ULTIMATE}
        if phase in phase_map:
            orch.transition_phase(phase_map[phase])
    return orch


# ---- Pydantic models ----

class HoldingRequest(BaseModel):
    ticker: str
    shares: float
    cost: float
    account_type: str = "taxable"

class RemoveHoldingRequest(BaseModel):
    ticker: str
    shares: float

class FinancialsUpdate(BaseModel):
    monthly_gross: float | None = None
    monthly_net: float | None = None
    monthly_expenses: float | None = None
    monthly_passive_income: float | None = None
    filing_status: str | None = None
    state: str | None = None


# ---- Root ----

@app.get("/", response_class=HTMLResponse)
async def root():
    index_file = STATIC_DIR / "index.html"
    return FileResponse(str(index_file))


# ---- Dashboard ----

@app.get("/api/dashboard")
async def get_dashboard():
    """Get dashboard overview with live data."""
    orch = _create_orchestrator()
    dashboard = orch.get_dashboard()

    # Add portfolio data
    summary = PortfolioProvider.get_portfolio_summary()
    dashboard["portfolio"] = summary

    # Add financials
    net_worth = UserFinancialProvider.get_net_worth()
    dashboard["net_worth"] = net_worth

    income = UserFinancialProvider.get_income_data()
    dashboard["income_data"] = income

    return dashboard


# ---- Market Data ----

@app.get("/api/market/prices")
async def get_prices():
    """Get current stock prices."""
    config = _load_config()
    tickers = list(config.stock_config.index_funds) + list(config.stock_config.growth_targets)
    prices = MarketDataProvider.get_stock_prices(tickers)
    return {"prices": prices, "tickers": tickers}


@app.get("/api/market/indicators")
async def get_indicators():
    """Get market indicators (VIX, 10Y, Gold, DXY)."""
    return {"indicators": MarketDataProvider.get_market_indicators()}


@app.get("/api/market/sectors")
async def get_sectors():
    """Get sector performance."""
    return {"sectors": MarketDataProvider.get_sector_performance()}


@app.get("/api/market/sync")
async def sync_market():
    """Fetch all market data at once."""
    config = _load_config()
    tickers = list(config.stock_config.index_funds) + list(config.stock_config.growth_targets)

    prices = MarketDataProvider.get_stock_prices(tickers)
    indicators = MarketDataProvider.get_market_indicators()
    sectors = MarketDataProvider.get_sector_performance()
    mortgage = RealEstateProvider.get_mortgage_rates()

    return {
        "prices": prices,
        "indicators": indicators,
        "sectors": sectors,
        "mortgage_rates": mortgage,
    }


@app.get("/api/market/moving-averages/{ticker}")
async def get_moving_averages(ticker: str):
    """Get moving averages for a ticker."""
    ma = MarketDataProvider.get_moving_averages(ticker.upper())
    return {"ticker": ticker.upper(), "moving_averages": ma}


# ---- Portfolio ----

@app.get("/api/portfolio")
async def get_portfolio():
    """Get portfolio summary with live prices."""
    return PortfolioProvider.get_portfolio_summary()


@app.post("/api/portfolio/add")
async def add_holding(req: HoldingRequest):
    """Add a holding to portfolio."""
    PortfolioProvider.add_holding(req.ticker.upper(), req.shares, req.cost, req.account_type)
    return {"status": "ok", "message": f"Added {req.shares} shares of {req.ticker.upper()}"}


@app.post("/api/portfolio/remove")
async def remove_holding(req: RemoveHoldingRequest):
    """Remove shares from a holding."""
    PortfolioProvider.remove_holding(req.ticker.upper(), req.shares)
    return {"status": "ok", "message": f"Removed {req.shares} shares of {req.ticker.upper()}"}


# ---- Financials ----

@app.get("/api/financials")
async def get_financials():
    """Get user financial data."""
    data = UserFinancialProvider.load_financials()
    net_worth = UserFinancialProvider.get_net_worth()
    return {"financials": data, "net_worth": net_worth}


@app.post("/api/financials/update")
async def update_financials(req: FinancialsUpdate):
    """Update user financial data."""
    data = UserFinancialProvider.load_financials()
    income = data.get("income", {})
    if req.monthly_gross is not None:
        income["monthly_gross"] = req.monthly_gross
    if req.monthly_net is not None:
        income["monthly_net"] = req.monthly_net
    if req.monthly_expenses is not None:
        income["monthly_expenses"] = req.monthly_expenses
    if req.monthly_passive_income is not None:
        income["monthly_passive_income"] = req.monthly_passive_income
    data["income"] = income

    tax_info = data.get("tax_info", {})
    if req.filing_status is not None:
        tax_info["filing_status"] = req.filing_status
    if req.state is not None:
        tax_info["state"] = req.state
    data["tax_info"] = tax_info

    UserFinancialProvider.save_financials(data)
    return {"status": "ok"}


@app.post("/api/financials/snapshot")
async def take_snapshot():
    """Take a monthly financial snapshot."""
    UserFinancialProvider.update_monthly_snapshot()
    return {"status": "ok", "message": "Snapshot recorded"}


# ---- Analysis ----

@app.get("/api/analyze/{phase}")
async def run_analysis(phase: str):
    """Run full analysis for a phase (lean, fat, ultimate)."""
    if phase not in ("lean", "fat", "ultimate"):
        raise HTTPException(400, "Phase must be lean, fat, or ultimate")
    orch = _create_orchestrator(phase)
    context = await build_real_context(orch.config)
    result = await orch.run_analysis(context)
    return {
        "phase": phase,
        "status": result.status.value,
        "alerts": result.alerts,
        "recommendations": result.recommendations,
        "data": result.data,
        "warnings": context.get("_warnings", []),
    }


@app.get("/api/analyze/{phase}/{stage}")
async def run_analysis_stage(phase: str, stage: str):
    """Run analysis for a specific phase and stage."""
    if phase not in ("lean", "fat", "ultimate"):
        raise HTTPException(400, "Phase must be lean, fat, or ultimate")

    stage_map = {
        "prep": Stage.PREP, "funding": Stage.FUNDING, "strategy": Stage.STRATEGY,
        "investment": Stage.INVESTMENT, "rebalancing": Stage.REBALANCING,
    }
    if stage not in stage_map:
        raise HTTPException(400, f"Stage must be one of {list(stage_map.keys())}")

    orch = _create_orchestrator(phase)
    orch.set_stage(stage_map[stage])
    context = await build_real_context(orch.config)
    result = await orch.run_analysis(context)
    return {
        "phase": phase,
        "stage": stage,
        "status": result.status.value,
        "alerts": result.alerts,
        "recommendations": result.recommendations,
        "data": result.data,
    }


@app.get("/api/report/{phase}")
async def get_report(phase: str):
    """Generate text report for a phase."""
    if phase not in ("lean", "fat", "ultimate"):
        raise HTTPException(400, "Phase must be lean, fat, or ultimate")
    orch = _create_orchestrator(phase)
    context = await build_real_context(orch.config)
    await orch.run_analysis(context)
    return {"report": orch.get_report()}


# ---- Tracking ----

@app.get("/api/track/stocks")
async def track_stocks():
    """Run stock tracking analysis."""
    orch = _create_orchestrator()
    context = await build_real_context(orch.config)
    result = await orch.run_analysis(context)
    keywords = ["stock", "SPY", "QQQ", "growth", "DCA", "index", "NVDA", "GOOGL", "MSFT", "AMZN",
                "golden cross", "death cross", "moving average", "cut-loss", "CUT-LOSS"]
    return _filter_results(result, keywords, "stocks")


@app.get("/api/track/real-estate")
async def track_real_estate():
    """Run real estate tracking analysis."""
    orch = _create_orchestrator()
    context = await build_real_context(orch.config)
    result = await orch.run_analysis(context)
    keywords = ["property", "home", "house", "mortgage", "LLC", "real estate", "refinance", "cap rate", "rent"]
    return _filter_results(result, keywords, "real_estate")


@app.get("/api/track/preipo")
async def track_preipo():
    """Run pre-IPO tracking analysis."""
    orch = _create_orchestrator()
    context = await build_real_context(orch.config)
    result = await orch.run_analysis(context)
    keywords = ["pre-IPO", "IPO", "pre-ipo", "startup", "venture"]
    return _filter_results(result, keywords, "preipo")


def _filter_results(result, keywords, asset_type):
    filtered_recs = [r for r in result.recommendations if any(k.lower() in r.lower() for k in keywords)]
    filtered_alerts = [a for a in result.alerts if any(k.lower() in a.lower() for k in keywords)]
    return {
        "asset_type": asset_type,
        "alerts": filtered_alerts,
        "recommendations": filtered_recs,
        "all_alerts": result.alerts,
        "all_recommendations": result.recommendations,
    }


# ---- Tax ----

@app.get("/api/tax/info")
async def get_tax_info():
    """Get tax data including brackets and limits."""
    config = _load_config()
    tax_info = UserFinancialProvider.get_tax_info()
    filing = tax_info.get("filing_status", "married_filing_jointly")
    income = tax_info.get("estimated_annual_income", config.user_profile.income_target)

    return {
        "brackets": TaxDataProvider.get_federal_brackets(filing_status=filing),
        "contribution_limits": TaxDataProvider.get_contribution_limits(),
        "capital_gains_rates": TaxDataProvider.get_capital_gains_rates(income=income, filing_status=filing),
        "loss_deduction_cap": TaxDataProvider.get_loss_deduction_cap(),
        "section_121_exclusion": TaxDataProvider.get_section_121_exclusion(filing),
        "filing_status": filing,
        "state": tax_info.get("state", "CA"),
        "state_rate": TaxDataProvider.get_state_tax_rate(tax_info.get("state", "CA")),
    }


# ---- Config ----

@app.get("/api/config")
async def get_config():
    """Get current configuration."""
    config = _load_config()
    return {
        "user_profile": {
            "income_target": config.user_profile.income_target,
            "cost_target": config.user_profile.cost_target,
            "current_phase": config.user_profile.current_phase,
            "risk_tolerance": config.user_profile.risk_tolerance,
            "family_size": config.user_profile.family_size,
        },
        "wealth_targets": {
            "lean_fire": config.wealth_targets.lean_fire,
            "fat_fire": config.wealth_targets.fat_fire,
            "ultimate_fire": config.wealth_targets.ultimate_fire,
        },
        "stock_config": {
            "index_funds": config.stock_config.index_funds,
            "growth_targets": config.stock_config.growth_targets,
            "rebalance_frequency_days": config.stock_config.rebalance_frequency_days,
            "dca_frequency": config.stock_config.dca_frequency,
            "cut_loss_threshold": config.stock_config.cut_loss_threshold,
        },
        "real_estate_config": {
            "target_properties_lean": config.real_estate_config.target_properties_lean,
            "target_properties_fat": config.real_estate_config.target_properties_fat,
            "use_llc": config.real_estate_config.use_llc,
        },
    }


# ---- Phases & Stages Info ----

@app.get("/api/phases")
async def get_phases():
    """Get all FIRE phase definitions."""
    return {
        p.value: {
            "description": p.config.description,
            "risk_level": p.config.risk_level,
            "wealth_target": p.config.wealth_target,
            "focus_areas": p.config.focus_areas,
            "active_agents": p.config.active_agents,
        }
        for p in FirePhase
    }


@app.get("/api/stages")
async def get_stages():
    """Get all pipeline stage definitions."""
    return {
        s.value: {
            "description": s.config.description,
            "key_activities": s.config.key_activities,
            "required_inputs": s.config.required_inputs,
            "outputs": s.config.outputs,
        }
        for s in Stage
    }


# ---- Schedule ----

class ScheduleRequest(BaseModel):
    name: str
    job_type: str = "full_analysis"  # full_analysis, market_sync, portfolio_check, rebalance_check
    phase: str = "lean"
    stage: str = "prep"
    frequency: str = "daily"  # 15min, 30min, hourly, 4h, daily, weekly
    notify_on_alerts: bool = True
    notify_on_recommendations: bool = False
    generate_action_items: bool = True


@app.get("/api/schedules")
async def list_schedules():
    """List all scheduled jobs."""
    jobs = scheduler.list_jobs()
    return {
        "jobs": [j.to_dict() for j in jobs],
        "scheduler_running": scheduler.is_running,
    }


@app.post("/api/schedules")
async def create_schedule(req: ScheduleRequest):
    """Create a new scheduled job."""
    job = ScheduleJob(
        id=str(uuid.uuid4())[:8],
        name=req.name,
        job_type=req.job_type,
        phase=req.phase,
        stage=req.stage,
        frequency=req.frequency,
        notify_on_alerts=req.notify_on_alerts,
        notify_on_recommendations=req.notify_on_recommendations,
        generate_action_items=req.generate_action_items,
    )
    scheduler.add_job(job)
    return {"status": "ok", "job": job.to_dict()}


@app.delete("/api/schedules/{job_id}")
async def delete_schedule(job_id: str):
    """Delete a scheduled job."""
    if scheduler.remove_job(job_id):
        return {"status": "ok"}
    raise HTTPException(404, "Job not found")


@app.post("/api/schedules/{job_id}/toggle")
async def toggle_schedule(job_id: str):
    """Toggle a job enabled/disabled."""
    if scheduler.toggle_job(job_id):
        job = scheduler.get_job(job_id)
        return {"status": "ok", "enabled": job.enabled if job else False}
    raise HTTPException(404, "Job not found")


@app.post("/api/schedules/{job_id}/run")
async def run_schedule_now(job_id: str):
    """Manually trigger a scheduled job immediately."""
    result = await scheduler.run_job_now(job_id)
    if result:
        return result.to_dict()
    raise HTTPException(404, "Job not found")


@app.get("/api/schedules/history")
async def get_schedule_history():
    """Get recent schedule run history."""
    return {"history": scheduler.get_history(limit=50)}


# ---- Notifications ----

class NotifConfigUpdate(BaseModel):
    desktop_enabled: bool | None = None
    email_enabled: bool | None = None
    email_smtp_host: str | None = None
    email_smtp_port: int | None = None
    email_smtp_user: str | None = None
    email_to: str | None = None
    email_from: str | None = None
    webhook_enabled: bool | None = None
    webhook_url: str | None = None
    in_app_enabled: bool | None = None
    quiet_hours_start: int | None = None
    quiet_hours_end: int | None = None
    min_priority_for_push: str | None = None


@app.get("/api/notifications")
async def get_notifications(unread_only: bool = False, category: str | None = None):
    """Get notifications."""
    notifs = notification_manager.get_notifications(
        unread_only=unread_only, category=category, limit=100,
    )
    return {
        "notifications": [n.to_dict() for n in notifs],
        "unread_count": notification_manager.unread_count,
    }


@app.post("/api/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: str):
    """Mark a notification as read."""
    notification_manager.mark_read(notif_id)
    return {"status": "ok"}


@app.post("/api/notifications/read-all")
async def mark_all_notifications_read():
    """Mark all notifications as read."""
    count = notification_manager.mark_all_read()
    return {"status": "ok", "marked": count}


@app.post("/api/notifications/{notif_id}/dismiss")
async def dismiss_notification(notif_id: str):
    """Dismiss a notification."""
    notification_manager.dismiss(notif_id)
    return {"status": "ok"}


@app.delete("/api/notifications")
async def clear_notifications():
    """Clear all notifications."""
    count = notification_manager.clear_all()
    return {"status": "ok", "cleared": count}


@app.get("/api/notifications/config")
async def get_notification_config():
    """Get notification channel configuration."""
    return notification_manager.config.to_dict()


@app.post("/api/notifications/config")
async def update_notification_config(req: NotifConfigUpdate):
    """Update notification configuration."""
    cfg = notification_manager.config
    for field_name, value in req.model_dump(exclude_none=True).items():
        if hasattr(cfg, field_name):
            setattr(cfg, field_name, value)
    notification_manager.save_config(cfg)
    return {"status": "ok"}


@app.post("/api/notifications/test")
async def test_notification():
    """Send a test notification through all enabled channels."""
    count = await notification_manager.send(
        "alerts",
        "Test Notification",
        ["This is a test alert from Wealth Empire Planner"],
        None,
    )
    return {"status": "ok", "channels_notified": count}


# ---- Action Items ----

class ActionItemRequest(BaseModel):
    title: str
    description: str = ""
    category: str = "general"
    priority: str = "medium"
    due_date: str | None = None


class ActionStatusUpdate(BaseModel):
    status: str  # pending, in_progress, completed, dismissed, deferred
    notes: str = ""


@app.get("/api/actions")
async def get_actions(status: str | None = None, category: str | None = None, priority: str | None = None):
    """Get action items with optional filters."""
    items = action_manager.get_items(status=status, category=category, priority=priority)
    return {
        "items": [i.to_dict() for i in items],
        "summary": action_manager.get_summary(),
    }


@app.get("/api/actions/next")
async def get_next_actions():
    """Get the top suggested next actions."""
    items = action_manager.get_next_actions(limit=10)
    overdue = action_manager.get_overdue()
    return {
        "next_actions": [i.to_dict() for i in items],
        "overdue": [i.to_dict() for i in overdue],
        "summary": action_manager.get_summary(),
    }


@app.post("/api/actions")
async def create_action(req: ActionItemRequest):
    """Create a manual action item."""
    item = ActionItem(
        id=str(uuid.uuid4())[:8],
        title=req.title,
        description=req.description or req.title,
        category=req.category,
        priority=req.priority,
        due_date=req.due_date,
        source="manual",
        source_type="manual",
    )
    action_manager.add_item(item)
    return {"status": "ok", "item": item.to_dict()}


@app.put("/api/actions/{item_id}")
async def update_action_status(item_id: str, req: ActionStatusUpdate):
    """Update an action item's status."""
    if action_manager.update_status(item_id, req.status, req.notes):
        return {"status": "ok"}
    raise HTTPException(404, "Action item not found")


@app.delete("/api/actions/{item_id}")
async def delete_action(item_id: str):
    """Delete an action item."""
    if action_manager.delete_item(item_id):
        return {"status": "ok"}
    raise HTTPException(404, "Action item not found")


@app.post("/api/actions/clear-completed")
async def clear_completed_actions():
    """Clear all completed/dismissed action items."""
    count = action_manager.clear_completed()
    return {"status": "ok", "cleared": count}


@app.post("/api/actions/generate")
async def generate_actions_now():
    """Run analysis and generate action items from results."""
    config = _load_config()
    orch = Orchestrator(config)
    context = await build_real_context(config)
    result = await orch.run_analysis(context)

    class FakeJob:
        name = "Manual Generation"

    count = await action_manager.generate_from_analysis(
        FakeJob(), result.alerts, result.recommendations
    )
    return {
        "status": "ok",
        "generated": count,
        "alerts_count": len(result.alerts),
        "recommendations_count": len(result.recommendations),
    }
