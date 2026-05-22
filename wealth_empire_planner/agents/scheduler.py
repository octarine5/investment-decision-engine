"""Background scheduler for periodic analysis, report refresh, and action item generation.

Runs analysis jobs on configurable intervals (e.g. every 30min, hourly, daily).
Generates action items from alerts/recommendations and dispatches notifications.
"""

import asyncio
import json
import logging
import threading
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

DATA_DIR = Path.home() / ".wealth_planner"
SCHEDULES_FILE = DATA_DIR / "schedules.json"
HISTORY_FILE = DATA_DIR / "schedule_history.json"


class ScheduleFrequency(Enum):
    EVERY_15MIN = "15min"
    EVERY_30MIN = "30min"
    HOURLY = "hourly"
    EVERY_4H = "4h"
    DAILY = "daily"
    WEEKLY = "weekly"

    @property
    def seconds(self) -> int:
        return {
            "15min": 900,
            "30min": 1800,
            "hourly": 3600,
            "4h": 14400,
            "daily": 86400,
            "weekly": 604800,
        }[self.value]


@dataclass
class ScheduleJob:
    """A scheduled analysis job."""
    id: str
    name: str
    job_type: str  # "full_analysis", "market_sync", "portfolio_check", "rebalance_check"
    phase: str = "lean"
    stage: str = "prep"
    frequency: str = "daily"
    enabled: bool = True
    notify_on_alerts: bool = True
    notify_on_recommendations: bool = False
    generate_action_items: bool = True
    created_at: str = ""
    last_run: str | None = None
    next_run: str | None = None
    run_count: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> 'ScheduleJob':
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class ScheduleRunResult:
    """Result of a scheduled run."""
    job_id: str
    job_name: str
    timestamp: str
    status: str  # "success", "error"
    alerts_count: int = 0
    recommendations_count: int = 0
    action_items_generated: int = 0
    notifications_sent: int = 0
    error: str | None = None
    alerts: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Scheduler:
    """Background scheduler that runs analysis jobs on intervals."""

    def __init__(self):
        self._jobs: dict[str, ScheduleJob] = {}
        self._running = False
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._run_callback: Callable | None = None  # set by API to run analysis
        self._notify_callback: Callable | None = None  # set by API to send notifications
        self._action_callback: Callable | None = None  # set by API to create action items
        self._load_jobs()

    def _load_jobs(self) -> None:
        """Load scheduled jobs from disk."""
        if SCHEDULES_FILE.exists():
            try:
                with open(SCHEDULES_FILE) as f:
                    data = json.load(f)
                for jd in data.get("jobs", []):
                    job = ScheduleJob.from_dict(jd)
                    self._jobs[job.id] = job
                logger.info("Loaded %d scheduled jobs", len(self._jobs))
            except Exception as e:
                logger.error("Failed to load schedules: %s", e)

    def _save_jobs(self) -> None:
        """Persist scheduled jobs to disk."""
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            data = {"jobs": [j.to_dict() for j in self._jobs.values()]}
            with open(SCHEDULES_FILE, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error("Failed to save schedules: %s", e)

    def _save_run_result(self, result: ScheduleRunResult) -> None:
        """Append a run result to history."""
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        history: list[dict] = []
        if HISTORY_FILE.exists():
            try:
                with open(HISTORY_FILE) as f:
                    history = json.load(f)
            except Exception:
                history = []
        history.append(result.to_dict())
        # Keep last 500 entries
        history = history[-500:]
        try:
            with open(HISTORY_FILE, "w") as f:
                json.dump(history, f, indent=2)
        except Exception as e:
            logger.error("Failed to save run history: %s", e)

    def add_job(self, job: ScheduleJob) -> ScheduleJob:
        """Add or update a scheduled job."""
        if not job.created_at:
            job.created_at = datetime.now().isoformat()
        if not job.next_run:
            job.next_run = datetime.now().isoformat()
        self._jobs[job.id] = job
        self._save_jobs()
        logger.info("Scheduled job '%s' (%s, every %s)", job.name, job.job_type, job.frequency)
        return job

    def remove_job(self, job_id: str) -> bool:
        """Remove a scheduled job."""
        if job_id in self._jobs:
            del self._jobs[job_id]
            self._save_jobs()
            return True
        return False

    def get_job(self, job_id: str) -> ScheduleJob | None:
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[ScheduleJob]:
        return list(self._jobs.values())

    def toggle_job(self, job_id: str) -> bool:
        """Toggle a job's enabled state."""
        job = self._jobs.get(job_id)
        if job:
            job.enabled = not job.enabled
            self._save_jobs()
            return True
        return False

    def get_history(self, limit: int = 50) -> list[dict]:
        """Get recent schedule run history."""
        if not HISTORY_FILE.exists():
            return []
        try:
            with open(HISTORY_FILE) as f:
                history = json.load(f)
            return list(reversed(history[-limit:]))
        except Exception:
            return []

    def set_callbacks(
        self,
        run_callback: Callable,
        notify_callback: Callable | None = None,
        action_callback: Callable | None = None,
    ) -> None:
        """Set callbacks for running analysis, sending notifications, creating actions."""
        self._run_callback = run_callback
        self._notify_callback = notify_callback
        self._action_callback = action_callback

    async def run_job_now(self, job_id: str) -> ScheduleRunResult | None:
        """Manually trigger a job immediately."""
        job = self._jobs.get(job_id)
        if not job:
            return None
        return await self._execute_job(job)

    async def _execute_job(self, job: ScheduleJob) -> ScheduleRunResult:
        """Execute a single scheduled job."""
        logger.info("Executing scheduled job: %s (%s)", job.name, job.job_type)
        now = datetime.now()
        result = ScheduleRunResult(
            job_id=job.id,
            job_name=job.name,
            timestamp=now.isoformat(),
            status="success",
        )

        try:
            if self._run_callback:
                analysis = await self._run_callback(job.job_type, job.phase, job.stage)
                alerts = analysis.get("alerts", [])
                recs = analysis.get("recommendations", [])
                result.alerts_count = len(alerts)
                result.recommendations_count = len(recs)
                result.alerts = alerts
                result.recommendations = recs

                # Generate action items from high-priority alerts/recs
                if job.generate_action_items and self._action_callback:
                    items_count = await self._action_callback(job, alerts, recs)
                    result.action_items_generated = items_count

                # Send notifications
                notif_count = 0
                if job.notify_on_alerts and alerts and self._notify_callback:
                    notif_count += await self._notify_callback(
                        "alerts", job.name, alerts, job
                    )
                if job.notify_on_recommendations and recs and self._notify_callback:
                    notif_count += await self._notify_callback(
                        "recommendations", job.name, recs, job
                    )
                result.notifications_sent = notif_count

            job.last_run = now.isoformat()
            job.run_count += 1

            # Calculate next run
            freq = ScheduleFrequency(job.frequency)
            job.next_run = (now + timedelta(seconds=freq.seconds)).isoformat()
            self._save_jobs()

        except Exception as e:
            logger.error("Job '%s' failed: %s", job.name, e)
            result.status = "error"
            result.error = str(e)

        self._save_run_result(result)
        return result

    def start(self) -> None:
        """Start the background scheduler thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("Scheduler started")

    def stop(self) -> None:
        """Stop the background scheduler."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Scheduler stopped")

    def _run_loop(self) -> None:
        """Main scheduler loop running in a background thread."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        while self._running:
            try:
                now = datetime.now()
                for job in list(self._jobs.values()):
                    if not job.enabled:
                        continue
                    if job.next_run is None:
                        job.next_run = now.isoformat()

                    next_run = datetime.fromisoformat(job.next_run)
                    if now >= next_run:
                        self._loop.run_until_complete(self._execute_job(job))

            except Exception as e:
                logger.error("Scheduler loop error: %s", e)

            # Check every 30 seconds
            time.sleep(30)

        self._loop.close()

    @property
    def is_running(self) -> bool:
        return self._running


# Global singleton
scheduler = Scheduler()
