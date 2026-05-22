"""Base agent class with common functionality for all wealth management agents."""

from abc import ABC, abstractmethod
from enum import Enum
from dataclasses import dataclass, field
from typing import Any
import datetime
import logging

logger = logging.getLogger(__name__)


class AgentStatus(Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class AgentResult:
    """Result from an agent analysis run."""
    agent_name: str
    status: AgentStatus
    timestamp: datetime.datetime
    data: dict = field(default_factory=dict)
    recommendations: list = field(default_factory=list)
    alerts: list = field(default_factory=list)

    @property
    def has_alerts(self) -> bool:
        return len(self.alerts) > 0

    @property
    def has_recommendations(self) -> bool:
        return len(self.recommendations) > 0

    def summary(self) -> str:
        lines = [f"[{self.agent_name}] Status: {self.status.value} at {self.timestamp.isoformat()}"]
        if self.recommendations:
            lines.append(f"  Recommendations ({len(self.recommendations)}):")
            for r in self.recommendations:
                lines.append(f"    - {r}")
        if self.alerts:
            lines.append(f"  Alerts ({len(self.alerts)}):")
            for a in self.alerts:
                lines.append(f"    ! {a}")
        return "\n".join(lines)


class BaseAgent(ABC):
    """Base class for all wealth management agents."""

    def __init__(self, name: str, phase: 'FirePhase', stage: 'Stage'):
        from .phase import FirePhase
        from .stage import Stage
        self.name = name
        self.phase = phase
        self.stage = stage
        self.status = AgentStatus.IDLE
        self._history: list[AgentResult] = []
        self.logger = logging.getLogger(f"agent.{name}")

    @abstractmethod
    async def analyze(self, context: dict) -> AgentResult:
        """Run analysis and return results."""
        pass

    @abstractmethod
    def get_recommendations(self) -> list[str]:
        """Get current recommendations."""
        pass

    @abstractmethod
    def get_alerts(self) -> list[str]:
        """Get current alerts that need attention."""
        pass

    def record_result(self, result: AgentResult):
        """Record an analysis result to history."""
        self._history.append(result)
        self.status = result.status
        self.logger.info(f"Recorded result: {result.status.value}")

    @property
    def last_result(self) -> AgentResult | None:
        return self._history[-1] if self._history else None

    @property
    def history(self) -> list[AgentResult]:
        return list(self._history)

    def _make_result(
        self,
        status: AgentStatus,
        data: dict | None = None,
        recommendations: list[str] | None = None,
        alerts: list[str] | None = None,
    ) -> AgentResult:
        """Helper to create a result with common fields filled in."""
        result = AgentResult(
            agent_name=self.name,
            status=status,
            timestamp=datetime.datetime.now(),
            data=data or {},
            recommendations=recommendations or [],
            alerts=alerts or [],
        )
        self.record_result(result)
        return result

    async def safe_analyze(self, context: dict) -> AgentResult:
        """Run analyze with error handling."""
        self.status = AgentStatus.RUNNING
        try:
            result = await self.analyze(context)
            return result
        except Exception as e:
            self.logger.error(f"Agent {self.name} failed: {e}")
            return self._make_result(
                AgentStatus.ERROR,
                data={"error": str(e)},
                alerts=[f"Agent {self.name} encountered an error: {e}"],
            )
