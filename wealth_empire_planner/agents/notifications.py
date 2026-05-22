"""Notification system — desktop push, email (SMTP), webhook (Slack/Discord), in-app.

Notifications are dispatched when scheduled jobs produce alerts or recommendations.
All notifications are persisted to disk for the in-app notification center.
"""

import json
import logging
import os
import smtplib
import subprocess
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DATA_DIR = Path.home() / ".wealth_planner"
NOTIFICATIONS_FILE = DATA_DIR / "notifications.json"
NOTIF_CONFIG_FILE = DATA_DIR / "notification_config.json"


@dataclass
class Notification:
    """A single notification."""
    id: str
    title: str
    body: str
    category: str  # "alert", "recommendation", "action_item", "system"
    priority: str = "normal"  # "low", "normal", "high", "critical"
    source_job: str = ""
    read: bool = False
    dismissed: bool = False
    created_at: str = ""
    items: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> 'Notification':
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class NotificationConfig:
    """Notification channel configuration."""
    desktop_enabled: bool = True
    email_enabled: bool = False
    email_smtp_host: str = ""
    email_smtp_port: int = 587
    email_smtp_user: str = ""
    email_smtp_password: str = ""  # use env var WEALTH_PLANNER_SMTP_PASS preferred
    email_to: str = ""
    email_from: str = ""
    webhook_enabled: bool = False
    webhook_url: str = ""  # Slack/Discord webhook URL
    in_app_enabled: bool = True
    quiet_hours_start: int = 22  # 10pm
    quiet_hours_end: int = 7  # 7am
    min_priority_for_push: str = "normal"  # only push >= this priority

    def to_dict(self) -> dict:
        d = asdict(self)
        # Never persist SMTP password — use env var
        d["email_smtp_password"] = ""
        return d

    @classmethod
    def from_dict(cls, d: dict) -> 'NotificationConfig':
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


class NotificationManager:
    """Manages notification dispatch and persistence."""

    def __init__(self):
        self._config = self._load_config()
        self._notifications: list[Notification] = self._load_notifications()

    def _load_config(self) -> NotificationConfig:
        if NOTIF_CONFIG_FILE.exists():
            try:
                with open(NOTIF_CONFIG_FILE) as f:
                    return NotificationConfig.from_dict(json.load(f))
            except Exception as e:
                logger.debug("Failed to load notification config: %s", e)
        return NotificationConfig()

    def save_config(self, config: NotificationConfig) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._config = config
        with open(NOTIF_CONFIG_FILE, "w") as f:
            json.dump(config.to_dict(), f, indent=2)

    @property
    def config(self) -> NotificationConfig:
        return self._config

    def _load_notifications(self) -> list[Notification]:
        if not NOTIFICATIONS_FILE.exists():
            return []
        try:
            with open(NOTIFICATIONS_FILE) as f:
                data = json.load(f)
            return [Notification.from_dict(n) for n in data[-200:]]
        except Exception:
            return []

    def _save_notifications(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Keep last 200
        recent = self._notifications[-200:]
        with open(NOTIFICATIONS_FILE, "w") as f:
            json.dump([n.to_dict() for n in recent], f, indent=2)

    def get_notifications(
        self,
        unread_only: bool = False,
        category: str | None = None,
        limit: int = 50,
    ) -> list[Notification]:
        """Get notifications with optional filters."""
        result = self._notifications
        if unread_only:
            result = [n for n in result if not n.read and not n.dismissed]
        if category:
            result = [n for n in result if n.category == category]
        return list(reversed(result[-limit:]))

    @property
    def unread_count(self) -> int:
        return sum(1 for n in self._notifications if not n.read and not n.dismissed)

    def mark_read(self, notif_id: str) -> bool:
        for n in self._notifications:
            if n.id == notif_id:
                n.read = True
                self._save_notifications()
                return True
        return False

    def mark_all_read(self) -> int:
        count = 0
        for n in self._notifications:
            if not n.read:
                n.read = True
                count += 1
        if count:
            self._save_notifications()
        return count

    def dismiss(self, notif_id: str) -> bool:
        for n in self._notifications:
            if n.id == notif_id:
                n.dismissed = True
                self._save_notifications()
                return True
        return False

    def clear_all(self) -> int:
        count = len(self._notifications)
        self._notifications.clear()
        self._save_notifications()
        return count

    async def send(
        self,
        notification_type: str,
        job_name: str,
        items: list[str],
        job: Any = None,
    ) -> int:
        """Send notifications through all enabled channels.

        Returns number of channels notified.
        """
        if not items:
            return 0

        is_alert = notification_type == "alerts"
        priority = "high" if is_alert else "normal"
        category = "alert" if is_alert else "recommendation"
        title = f"{'ALERT' if is_alert else 'Update'}: {job_name}"

        # Build body
        body_lines = [f"{len(items)} {'alert' if is_alert else 'recommendation'}{'s' if len(items) != 1 else ''}:"]
        for item in items[:10]:  # Cap at 10 for readability
            body_lines.append(f"  - {item}")
        if len(items) > 10:
            body_lines.append(f"  ... and {len(items) - 10} more")
        body = "\n".join(body_lines)

        # Create in-app notification
        notif = Notification(
            id=str(uuid.uuid4())[:8],
            title=title,
            body=body,
            category=category,
            priority=priority,
            source_job=job_name,
            created_at=datetime.now().isoformat(),
            items=items[:20],
        )
        self._notifications.append(notif)
        self._save_notifications()

        channels_notified = 1 if self._config.in_app_enabled else 0

        # Check quiet hours
        hour = datetime.now().hour
        in_quiet = False
        if self._config.quiet_hours_start > self._config.quiet_hours_end:
            in_quiet = hour >= self._config.quiet_hours_start or hour < self._config.quiet_hours_end
        else:
            in_quiet = self._config.quiet_hours_start <= hour < self._config.quiet_hours_end

        priority_levels = {"low": 0, "normal": 1, "high": 2, "critical": 3}
        min_priority = priority_levels.get(self._config.min_priority_for_push, 1)
        this_priority = priority_levels.get(priority, 1)

        should_push = this_priority >= min_priority and (not in_quiet or priority == "critical")

        # Desktop notification (macOS)
        if self._config.desktop_enabled and should_push:
            try:
                self._send_desktop(title, body[:200])
                channels_notified += 1
            except Exception as e:
                logger.debug("Desktop notification failed: %s", e)

        # Email
        if self._config.email_enabled and should_push:
            try:
                self._send_email(title, body)
                channels_notified += 1
            except Exception as e:
                logger.error("Email notification failed: %s", e)

        # Webhook (Slack/Discord)
        if self._config.webhook_enabled and self._config.webhook_url and should_push:
            try:
                await self._send_webhook(title, body, is_alert)
                channels_notified += 1
            except Exception as e:
                logger.error("Webhook notification failed: %s", e)

        return channels_notified

    def _send_desktop(self, title: str, body: str) -> None:
        """Send macOS desktop notification via osascript."""
        safe_title = title.replace('"', '\\"')
        safe_body = body.replace('"', '\\"').replace("\n", "\\n")
        script = f'display notification "{safe_body}" with title "{safe_title}" sound name "Ping"'
        subprocess.run(
            ["osascript", "-e", script],
            timeout=5,
            capture_output=True,
        )
        logger.info("Desktop notification sent: %s", title)

    def _send_email(self, title: str, body: str) -> None:
        """Send email notification via SMTP."""
        cfg = self._config
        password = os.environ.get("WEALTH_PLANNER_SMTP_PASS", cfg.email_smtp_password)
        if not all([cfg.email_smtp_host, cfg.email_to, password]):
            logger.debug("Email not configured, skipping")
            return

        msg = MIMEMultipart()
        msg["Subject"] = f"[Wealth Planner] {title}"
        msg["From"] = cfg.email_from or cfg.email_smtp_user
        msg["To"] = cfg.email_to
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(cfg.email_smtp_host, cfg.email_smtp_port) as server:
            server.starttls()
            server.login(cfg.email_smtp_user, password)
            server.send_message(msg)
        logger.info("Email notification sent to %s", cfg.email_to)

    async def _send_webhook(self, title: str, body: str, is_alert: bool) -> None:
        """Send webhook notification (Slack/Discord compatible)."""
        import aiohttp

        url = self._config.webhook_url
        color = "#ef4444" if is_alert else "#22c55e"

        # Detect Slack vs Discord
        if "discord" in url:
            payload = {
                "embeds": [{
                    "title": title,
                    "description": body[:2000],
                    "color": int(color.lstrip("#"), 16),
                }]
            }
        else:
            # Slack format
            payload = {
                "text": title,
                "attachments": [{
                    "color": color,
                    "text": body[:3000],
                }]
            }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as resp:
                if resp.status not in (200, 204):
                    logger.warning("Webhook returned %d", resp.status)
        logger.info("Webhook notification sent")


# Global singleton
notification_manager = NotificationManager()
