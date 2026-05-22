"""Network management agent - networking, visibility, and personal brand."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class Contact:
    """A professional contact."""
    name: str
    category: str  # investor, founder, mentor, peer, recruiter
    strength: int  # 1-5 (5 = strong relationship)
    last_contact: datetime.date | None = None
    industry: str = ""
    value_tags: list[str] = field(default_factory=list)


@dataclass
class NetworkActivity:
    """A networking activity or event."""
    activity_type: str  # conference, meetup, online, 1on1
    description: str
    date: datetime.date
    contacts_made: int = 0
    follow_ups_needed: int = 0


class NetworkManager(BaseAgent):
    """Tracks network building, visibility, and personal brand development."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("network_manager", phase, stage)
        self.contacts: list[Contact] = []
        self.activities: list[NetworkActivity] = []
        self.brand_metrics: dict[str, Any] = {}

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        # Network size and quality
        total = len(self.contacts)
        strong = sum(1 for c in self.contacts if c.strength >= 4)
        by_category: dict[str, int] = {}
        for c in self.contacts:
            by_category[c.category] = by_category.get(c.category, 0) + 1

        data["total_contacts"] = total
        data["strong_contacts"] = strong
        data["by_category"] = by_category

        # Stale relationship check
        stale_threshold = datetime.date.today() - datetime.timedelta(days=90)
        stale_strong = [
            c for c in self.contacts
            if c.strength >= 4 and c.last_contact and c.last_contact < stale_threshold
        ]
        if stale_strong:
            alerts.append(
                f"{len(stale_strong)} strong contacts need reconnection "
                f"(no contact in 90+ days)"
            )
            for c in stale_strong[:3]:
                recommendations.append(
                    f"Reconnect with {c.name} ({c.category}) - "
                    f"last contact: {c.last_contact}"
                )

        # Phase-specific networking
        if self.phase == FirePhase.LEAN:
            target_size = 100
            recommendations.append(
                "Build foundational network: recruiters, industry peers, mentors. "
                "Focus on career advancement connections."
            )
            if by_category.get("recruiter", 0) < 5:
                recommendations.append(
                    "Build recruiter relationships for job market monitoring"
                )

        elif self.phase == FirePhase.FAT:
            target_size = 300
            if by_category.get("investor", 0) < 10:
                recommendations.append(
                    "Expand investor network for pre-IPO deal flow access"
                )
            if by_category.get("founder", 0) < 10:
                recommendations.append(
                    "Connect with founders in target sectors for pre-IPO opportunities"
                )
            recommendations.append(
                "Build visibility through speaking, writing, open-source contributions"
            )

        else:  # ULTIMATE
            target_size = 500
            recommendations.append(
                "Network is your deal flow. Invest heavily in relationship maintenance."
            )
            recommendations.append(
                "Seek board advisory positions for equity + network expansion"
            )
            if by_category.get("investor", 0) < 30:
                recommendations.append(
                    "Insufficient investor contacts for Ultimate tier. "
                    "Target VC partners, angels, and family offices."
                )

        data["target_network_size"] = target_size
        data["growth_needed"] = max(0, target_size - total)

        if total < target_size * 0.5:
            alerts.append(
                f"Network critically undersized: {total} of {target_size} target. "
                f"Prioritize networking activities."
            )

        # Activity tracking
        recent_activities = [
            a for a in self.activities
            if a.date >= datetime.date.today() - datetime.timedelta(days=30)
        ]
        data["monthly_activities"] = len(recent_activities)
        data["monthly_contacts_made"] = sum(a.contacts_made for a in recent_activities)

        pending_followups = sum(a.follow_ups_needed for a in self.activities)
        if pending_followups > 0:
            alerts.append(f"{pending_followups} follow-ups pending from networking activities")

        # Brand metrics
        data["brand_metrics"] = self.brand_metrics

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_contact(self, contact: Contact) -> None:
        self.contacts.append(contact)

    def add_activity(self, activity: NetworkActivity) -> None:
        self.activities.append(activity)

    def update_brand_metric(self, metric: str, value: Any) -> None:
        self.brand_metrics[metric] = value
