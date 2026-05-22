"""Readiness tracking agent - career, skills, and transition readiness."""

import datetime
from dataclasses import dataclass, field
from typing import Any

from agents.core.base_agent import BaseAgent, AgentResult, AgentStatus
from agents.core.phase import FirePhase
from agents.core.stage import Stage


@dataclass
class SkillAssessment:
    """Assessment of a specific skill."""
    skill_name: str
    category: str  # technical, business, investing, networking
    current_level: int  # 1-10
    target_level: int  # 1-10
    relevance_to_goals: float  # 0-1
    last_reviewed: datetime.date | None = None

    @property
    def gap(self) -> int:
        return max(0, self.target_level - self.current_level)

    @property
    def is_met(self) -> bool:
        return self.current_level >= self.target_level


@dataclass
class CareerStatus:
    """Current career status tracking."""
    current_role: str = ""
    current_level: str = ""
    target_role: str = "senior_staff"
    years_in_role: float = 0.0
    job_satisfaction: int = 5  # 1-10
    market_demand: int = 5  # 1-10
    last_job_hunt: datetime.date | None = None
    last_promotion: datetime.date | None = None


class ReadinessTracker(BaseAgent):
    """Tracks career readiness, skill development, and transition preparedness."""

    def __init__(self, phase: FirePhase, stage: Stage):
        super().__init__("readiness_tracker", phase, stage)
        self.skills: list[SkillAssessment] = []
        self.career: CareerStatus = CareerStatus()
        self.network_size: int = 0
        self.mentors: int = 0

    async def analyze(self, context: dict) -> AgentResult:
        self.status = AgentStatus.RUNNING
        recommendations: list[str] = []
        alerts: list[str] = []
        data: dict[str, Any] = {}

        config = context.get("config")

        # Skill gap analysis
        total_skills = len(self.skills)
        met_skills = sum(1 for s in self.skills if s.is_met)
        high_priority_gaps = [
            s for s in self.skills
            if not s.is_met and s.relevance_to_goals >= 0.7
        ]
        high_priority_gaps.sort(key=lambda s: s.relevance_to_goals * s.gap, reverse=True)

        data["total_skills_tracked"] = total_skills
        data["skills_met"] = met_skills
        data["readiness_pct"] = (met_skills / total_skills * 100) if total_skills > 0 else 0
        data["high_priority_gaps"] = len(high_priority_gaps)

        for skill in high_priority_gaps[:3]:
            recommendations.append(
                f"Skill gap: {skill.skill_name} ({skill.category}) - "
                f"Current: {skill.current_level}/10, Target: {skill.target_level}/10. "
                f"High relevance ({skill.relevance_to_goals:.0%})."
            )

        # Skill review freshness
        review_months = 3
        if config and hasattr(config, "career_config"):
            review_months = config.career_config.skill_review_frequency_months
        stale_threshold = datetime.date.today() - datetime.timedelta(days=review_months * 30)
        stale_skills = [
            s for s in self.skills
            if s.last_reviewed and s.last_reviewed < stale_threshold
        ]
        if stale_skills:
            alerts.append(
                f"{len(stale_skills)} skills need review "
                f"(not reviewed in {review_months}+ months)"
            )

        # Career analysis
        data["current_role"] = self.career.current_role
        data["target_role"] = self.career.target_role

        if self.phase == FirePhase.LEAN:
            if self.career.job_satisfaction < 5:
                recommendations.append(
                    "Job satisfaction low. Begin passive job hunt while maintaining performance."
                )
            hunt_months = 6
            if config and hasattr(config, "career_config"):
                hunt_months = config.career_config.job_hunt_frequency_months
            if self.career.last_job_hunt:
                months_since = (
                    datetime.date.today() - self.career.last_job_hunt
                ).days // 30
                if months_since >= hunt_months:
                    recommendations.append(
                        f"Job market check due ({months_since} months since last hunt). "
                        f"Assess current market rate and opportunities."
                    )
            else:
                recommendations.append("No job hunt recorded. Begin market assessment.")

        elif self.phase == FirePhase.FAT:
            if self.career.current_level != self.career.target_role:
                recommendations.append(
                    f"Career domination focus: Path from {self.career.current_level} "
                    f"to {self.career.target_role}. Build visibility and impact."
                )
            recommendations.append(
                "Develop management and leadership skills for senior staff trajectory"
            )

        else:  # ULTIMATE
            recommendations.append(
                "Assess readiness for IC-to-founder transition. "
                "Evaluate domain expertise for enterprise building."
            )
            if self.network_size < 500:
                recommendations.append(
                    f"Network too small for Ultimate tier ({self.network_size}). "
                    f"Target 500+ quality connections."
                )
            if self.mentors < 3:
                alerts.append(
                    f"Need more mentors/advisors ({self.mentors} of 3+ target) "
                    f"for enterprise-building guidance."
                )

        # Transition readiness score
        readiness_factors = {
            "skills": data["readiness_pct"] / 100,
            "career": min(1.0, self.career.years_in_role / 5),
            "network": min(1.0, self.network_size / 200),
            "satisfaction": self.career.job_satisfaction / 10,
        }
        transition_score = sum(readiness_factors.values()) / len(readiness_factors) * 100
        data["transition_readiness_score"] = transition_score

        if transition_score >= 80:
            recommendations.append(
                f"Transition readiness high ({transition_score:.0f}%). "
                f"Consider advancing to next FIRE phase."
            )

        return self._make_result(AgentStatus.COMPLETED, data, recommendations, alerts)

    def get_recommendations(self) -> list[str]:
        return self.last_result.recommendations if self.last_result else []

    def get_alerts(self) -> list[str]:
        return self.last_result.alerts if self.last_result else []

    def add_skill(self, skill: SkillAssessment) -> None:
        self.skills.append(skill)

    def update_career(self, **kwargs) -> None:
        for k, v in kwargs.items():
            if hasattr(self.career, k):
                setattr(self.career, k, v)
