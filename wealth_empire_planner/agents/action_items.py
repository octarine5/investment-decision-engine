"""Action items manager — auto-generated from analysis, persisted, trackable.

Action items are created from alerts and recommendations during scheduled runs.
Each item has a priority, status, due date suggestion, and category.
"""

import json
import logging
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DATA_DIR = Path.home() / ".wealth_planner"
ACTIONS_FILE = DATA_DIR / "action_items.json"


@dataclass
class ActionItem:
    """A trackable action item generated from analysis."""
    id: str
    title: str
    description: str
    category: str  # "stock", "real_estate", "career", "tax", "rebalance", "risk", "funding", "general"
    priority: str  # "critical", "high", "medium", "low"
    status: str = "pending"  # "pending", "in_progress", "completed", "dismissed", "deferred"
    source: str = ""  # which job/analysis generated it
    source_type: str = ""  # "alert" or "recommendation"
    created_at: str = ""
    due_date: str | None = None
    completed_at: str | None = None
    notes: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> 'ActionItem':
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


# Keywords to category mapping
_CATEGORY_KEYWORDS = {
    "stock": ["stock", "SPY", "QQQ", "NVDA", "GOOGL", "MSFT", "AMZN", "DCA", "index", "growth",
              "golden cross", "death cross", "cut-loss", "CUT-LOSS", "portfolio", "position"],
    "real_estate": ["property", "home", "house", "mortgage", "LLC", "real estate", "refinance",
                    "cap rate", "rent", "hacking"],
    "career": ["job", "career", "role", "staff", "hunt", "skill", "promotion", "networking"],
    "tax": ["tax", "401k", "IRA", "HSA", "Roth", "Section 121", "harvesting", "deduction",
            "contribution"],
    "rebalance": ["rebalance", "allocation", "deviation", "BUY:", "SELL:", "rotate"],
    "risk": ["risk", "stop loss", "STOP LOSS", "cut loss", "volatility", "VIX", "bearish",
             "emergency fund"],
    "funding": ["funding", "debt", "cash flow", "savings rate", "income gap", "expense"],
}

# Keywords that indicate high priority
_HIGH_PRIORITY_KEYWORDS = [
    "CUT-LOSS", "STOP LOSS", "IMMEDIATELY", "ALERT", "MILESTONE", "PARADIGM",
    "GOLDEN CROSS", "DEATH CROSS", "overdue", "ENTRY TRIGGERED", "EXIT TRIGGERED",
]

_MEDIUM_PRIORITY_KEYWORDS = [
    "Consider", "Evaluate", "Review", "opportunity", "potential", "approaching",
]


def _classify_category(text: str) -> str:
    """Determine the category of an action item from its text."""
    text_lower = text.lower()
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        if any(kw.lower() in text_lower for kw in keywords):
            return cat
    return "general"


def _classify_priority(text: str, source_type: str) -> str:
    """Determine priority from text content."""
    if any(kw in text for kw in _HIGH_PRIORITY_KEYWORDS):
        return "critical" if source_type == "alert" else "high"
    if any(kw in text for kw in _MEDIUM_PRIORITY_KEYWORDS):
        return "medium"
    if source_type == "alert":
        return "high"
    return "medium"


def _suggest_due_date(priority: str, category: str) -> str:
    """Suggest a due date based on priority and category."""
    now = datetime.now()
    if priority == "critical":
        return (now + timedelta(days=1)).strftime("%Y-%m-%d")
    if priority == "high":
        return (now + timedelta(days=3)).strftime("%Y-%m-%d")
    if category in ("tax", "rebalance"):
        return (now + timedelta(days=7)).strftime("%Y-%m-%d")
    return (now + timedelta(days=14)).strftime("%Y-%m-%d")


def _generate_title(text: str) -> str:
    """Generate a short title from the action text."""
    # Take first 80 chars, cut at last word boundary
    if len(text) <= 80:
        return text
    truncated = text[:80]
    last_space = truncated.rfind(" ")
    if last_space > 40:
        return truncated[:last_space] + "..."
    return truncated + "..."


def _is_duplicate(existing: list[ActionItem], text: str) -> bool:
    """Check if a similar action item already exists and is pending."""
    text_lower = text.lower()[:60]
    for item in existing:
        if item.status in ("pending", "in_progress"):
            if item.description.lower()[:60] == text_lower:
                return True
    return False


class ActionItemManager:
    """Manages action items lifecycle."""

    def __init__(self):
        self._items: list[ActionItem] = self._load()

    def _load(self) -> list[ActionItem]:
        if not ACTIONS_FILE.exists():
            return []
        try:
            with open(ACTIONS_FILE) as f:
                data = json.load(f)
            return [ActionItem.from_dict(d) for d in data]
        except Exception as e:
            logger.error("Failed to load action items: %s", e)
            return []

    def _save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            with open(ACTIONS_FILE, "w") as f:
                json.dump([i.to_dict() for i in self._items], f, indent=2)
        except Exception as e:
            logger.error("Failed to save action items: %s", e)

    async def generate_from_analysis(
        self,
        job: Any,
        alerts: list[str],
        recommendations: list[str],
    ) -> int:
        """Generate action items from analysis results.

        Returns number of new items created.
        """
        count = 0
        source = getattr(job, "name", str(job))

        # Process alerts (higher priority)
        for alert_text in alerts:
            if _is_duplicate(self._items, alert_text):
                continue
            # Skip generic/system errors
            if "encountered an error" in alert_text:
                continue

            cat = _classify_category(alert_text)
            pri = _classify_priority(alert_text, "alert")
            item = ActionItem(
                id=str(uuid.uuid4())[:8],
                title=_generate_title(alert_text),
                description=alert_text,
                category=cat,
                priority=pri,
                source=source,
                source_type="alert",
                created_at=datetime.now().isoformat(),
                due_date=_suggest_due_date(pri, cat),
                tags=[cat, "alert", pri],
            )
            self._items.append(item)
            count += 1

        # Process recommendations (create action items for actionable ones)
        actionable_prefixes = [
            "BUY:", "SELL:", "Consider", "Focus", "Maximize", "Hold ",
            "Average down", "Refinance", "Set up", "Increase", "Reduce",
            "Priority:", "Target", "Evaluate",
        ]
        for rec_text in recommendations:
            # Skip section headers and general advice
            if rec_text.startswith("==="):
                continue
            if not any(rec_text.startswith(p) for p in actionable_prefixes):
                # Still include numbered action plan items
                if not (len(rec_text) > 2 and rec_text[0].isdigit() and rec_text[1] == "."):
                    continue

            if _is_duplicate(self._items, rec_text):
                continue

            cat = _classify_category(rec_text)
            pri = _classify_priority(rec_text, "recommendation")
            item = ActionItem(
                id=str(uuid.uuid4())[:8],
                title=_generate_title(rec_text),
                description=rec_text,
                category=cat,
                priority=pri,
                source=source,
                source_type="recommendation",
                created_at=datetime.now().isoformat(),
                due_date=_suggest_due_date(pri, cat),
                tags=[cat, "recommendation"],
            )
            self._items.append(item)
            count += 1

        if count:
            self._save()
            logger.info("Generated %d action items from '%s'", count, source)
        return count

    def get_items(
        self,
        status: str | None = None,
        category: str | None = None,
        priority: str | None = None,
        limit: int = 100,
    ) -> list[ActionItem]:
        """Get action items with optional filters."""
        result = self._items
        if status:
            result = [i for i in result if i.status == status]
        if category:
            result = [i for i in result if i.category == category]
        if priority:
            result = [i for i in result if i.priority == priority]
        # Sort: critical first, then high, then by due date
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        result.sort(key=lambda i: (priority_order.get(i.priority, 9), i.due_date or "9999"))
        return result[:limit]

    def get_next_actions(self, limit: int = 10) -> list[ActionItem]:
        """Get the top suggested next actions — pending items sorted by priority and due date."""
        pending = [i for i in self._items if i.status in ("pending", "in_progress")]
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        pending.sort(key=lambda i: (priority_order.get(i.priority, 9), i.due_date or "9999"))
        return pending[:limit]

    def get_overdue(self) -> list[ActionItem]:
        """Get overdue action items."""
        today = datetime.now().strftime("%Y-%m-%d")
        return [
            i for i in self._items
            if i.status in ("pending", "in_progress") and i.due_date and i.due_date < today
        ]

    def get_summary(self) -> dict:
        """Get action items summary counts."""
        pending = [i for i in self._items if i.status == "pending"]
        in_progress = [i for i in self._items if i.status == "in_progress"]
        completed = [i for i in self._items if i.status == "completed"]
        overdue = self.get_overdue()

        by_category: dict[str, int] = {}
        for i in pending + in_progress:
            by_category[i.category] = by_category.get(i.category, 0) + 1

        by_priority: dict[str, int] = {}
        for i in pending + in_progress:
            by_priority[i.priority] = by_priority.get(i.priority, 0) + 1

        return {
            "total": len(self._items),
            "pending": len(pending),
            "in_progress": len(in_progress),
            "completed": len(completed),
            "overdue": len(overdue),
            "by_category": by_category,
            "by_priority": by_priority,
        }

    def update_status(self, item_id: str, status: str, notes: str = "") -> bool:
        """Update an action item's status."""
        for item in self._items:
            if item.id == item_id:
                item.status = status
                if notes:
                    item.notes = notes
                if status == "completed":
                    item.completed_at = datetime.now().isoformat()
                self._save()
                return True
        return False

    def add_item(self, item: ActionItem) -> ActionItem:
        """Add a manually created action item."""
        if not item.id:
            item.id = str(uuid.uuid4())[:8]
        if not item.created_at:
            item.created_at = datetime.now().isoformat()
        if not item.due_date:
            item.due_date = _suggest_due_date(item.priority, item.category)
        self._items.append(item)
        self._save()
        return item

    def delete_item(self, item_id: str) -> bool:
        """Delete an action item."""
        for i, item in enumerate(self._items):
            if item.id == item_id:
                self._items.pop(i)
                self._save()
                return True
        return False

    def clear_completed(self) -> int:
        """Remove all completed/dismissed items."""
        before = len(self._items)
        self._items = [i for i in self._items if i.status not in ("completed", "dismissed")]
        after = len(self._items)
        if before != after:
            self._save()
        return before - after


# Global singleton
action_manager = ActionItemManager()
