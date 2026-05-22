"""Time management agent - labor allocation and efficiency tracking."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class TimeAllocation:
    """Weekly time allocation for an activity."""
    activity: str
    hours_per_week: float
    category: str  # job, investing, side_project, networking, learning, personal
    roi_score: float = 5.0  # 1-10 return on time invested
    is_mandatory: bool = False

    @property
    def monthly_hours(self) -> float:
        return self.hours_per_week * 4.33


class TimeManager(BaseAgent):
    """Allocates time between job, investments, and wealth-building activities."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("time_manager", phase, stage)
        self.allocations: list[TimeAllocation] = []
        self.total_available_hours: float = 112  # 16 waking hours * 7 days

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        total_allocated = sum(a.hours_per_week for a in self.allocations)
        by_category: dict[str, float] = {}
        for a in self.allocations:
            by_category[a.category] = by_category.get(a.category, 0) + a.hours_per_week

        data["total_allocated_hours"] = total_allocated
        data["unallocated_hours"] = self.total_available_hours - total_allocated
        data["by_category"] = by_category

        # Category analysis
        job_hours = by_category.get("job", 0)
        investing_hours = by_category.get("investing", 0)
        personal_hours = by_category.get("personal", 0)
        learning_hours = by_category.get("learning", 0)
        networking_hours = by_category.get("networking", 0)

        # Work-life balance
        if job_hours > 55:
            alerts.append(
                f"Working {job_hours:.0f} hrs/week. Risk of burnout affects "
                f"career performance and investment decisions."
            )
        elif job_hours < 35 and self.phase == FirePhase.LEAN:
            alerts.append(
                f"Only {job_hours:.0f} hrs/week on job. Lean FIRE requires strong "
                f"job performance for income security."
            )

        if personal_hours < 20:
            recommendations.append(
                f"Personal time ({personal_hours:.0f} hrs/week) below healthy minimum. "
                f"Sustainable wealth building requires balance."
            )

        # ROI analysis
        low_roi = [
            a for a in self.allocations
            if a.roi_score < 4 and not a.is_mandatory and a.hours_per_week > 3
        ]
        low_roi.sort(key=lambda a: a.roi_score)
        if low_roi:
            total_low_roi_hours = sum(a.hours_per_week for a in low_roi)
            recommendations.append(
                f"Low-ROI activities consuming {total_low_roi_hours:.0f} hrs/week:"
            )
            for a in low_roi[:3]:
                recommendations.append(
                    f"  - {a.activity}: {a.hours_per_week:.0f} hrs/week "
                    f"(ROI: {a.roi_score:.0f}/10)"
                )

        # Phase-specific time allocation targets
        if self.phase == FirePhase.LEAN:
            target = {"job": 45, "investing": 5, "learning": 5, "networking": 3}
            recommendations.append(
                "Lean FIRE time priority: Job performance (70%), "
                "learning (15%), investing research (10%), networking (5%)"
            )
        elif self.phase == FirePhase.FAT:
            target = {"job": 45, "investing": 10, "learning": 5, "networking": 5}
            recommendations.append(
                "Fat FIRE time priority: Job domination (50%), "
                "real estate/investing (25%), networking (15%), learning (10%)"
            )
            if investing_hours < 8:
                recommendations.append(
                    f"Increase investing time from {investing_hours:.0f} to 10+ hrs/week "
                    f"for real estate and pre-IPO research"
                )
        else:
            target = {"job": 30, "investing": 15, "networking": 10, "side_project": 10}
            recommendations.append(
                "Ultimate FIRE time priority: Enterprise building (35%), "
                "networking (25%), investing (25%), job maintenance (15%)"
            )
            if networking_hours < 8:
                recommendations.append(
                    "Increase networking to 10+ hrs/week for deal flow and connections"
                )

        data["target_allocation"] = target

        # Efficiency recommendations
        if total_allocated > self.total_available_hours * 0.9:
            alerts.append(
                "Over-allocated schedule. Delegate or eliminate low-priority activities."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_allocation(self, allocation: TimeAllocation) -> None:
        self.allocations.append(allocation)

    def update_allocation(self, activity: str, hours: float) -> None:
        for a in self.allocations:
            if a.activity == activity:
                a.hours_per_week = hours
                return
