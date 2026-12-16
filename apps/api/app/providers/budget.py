from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import Any


@dataclass
class BudgetConfig:
    """Configuration for budget limits."""
    max_model_calls: int = 100
    max_input_tokens: int = 500000
    max_output_tokens: int = 100000
    max_tool_calls: int = 50
    max_sources: int = 30
    max_execution_time_seconds: int = 1800
    max_report_revisions: int = 2
    max_estimated_cost_usd: float = 5.00

    # Cost per 1K tokens (approximate for NIM models)
    input_cost_per_1k: float = 0.0001
    output_cost_per_1k: float = 0.0003


@dataclass
class BudgetUsage:
    """Current budget usage tracking."""
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    sources_found: int = 0
    execution_time_seconds: float = 0.0
    report_revisions: int = 0
    estimated_cost_usd: float = 0.0

    def add_usage(
        self,
        input_tokens: int = 0,
        output_tokens: int = 0,
        tool_calls: int = 0,
        model_calls: int = 1,
        sources: int = 0,
        time_seconds: float = 0.0,
        config: BudgetConfig | None = None,
    ) -> None:
        """Add usage and update cost estimate."""
        self.model_calls += model_calls
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.tool_calls += tool_calls
        self.sources_found += sources
        self.execution_time_seconds += time_seconds

        if config:
            self.estimated_cost_usd = (
                (self.input_tokens / 1000) * config.input_cost_per_1k +
                (self.output_tokens / 1000) * config.output_cost_per_1k
            )

    def increment_revision(self) -> None:
        self.report_revisions += 1


class BudgetExceededError(Exception):
    """Raised when a budget limit is exceeded."""
    def __init__(self, limit_name: str, current: float, limit: float, message: str = ""):
        self.limit_name = limit_name
        self.current = current
        self.limit = limit
        super().__init__(message or f"Budget exceeded: {limit_name} ({current}/{limit})")


class BudgetTracker:
    """Thread-safe budget tracker with enforcement."""

    def __init__(self, config: BudgetConfig | None = None):
        self.config = config or BudgetConfig()
        self.usage = BudgetUsage()
        self._lock = Lock()
        self._callbacks: list[Callable[[dict[str, Any]], None]] = []

    def check_limits(self, raise_on_exceed: bool = True) -> dict[str, Any]:
        """Check all budget limits, optionally raising on exceed."""
        limits = {
            "model_calls": (self.usage.model_calls, self.config.max_model_calls),
            "input_tokens": (self.usage.input_tokens, self.config.max_input_tokens),
            "output_tokens": (self.usage.output_tokens, self.config.max_output_tokens),
            "tool_calls": (self.usage.tool_calls, self.config.max_tool_calls),
            "sources_found": (self.usage.sources_found, self.config.max_sources),
            "execution_time_seconds": (self.usage.execution_time_seconds, self.config.max_execution_time_seconds),
            "report_revisions": (self.usage.report_revisions, self.config.max_report_revisions),
            "estimated_cost_usd": (self.usage.estimated_cost_usd, self.config.max_estimated_cost_usd),
        }

        results = {}
        for name, (current, limit) in limits.items():
            pct = (current / limit * 100) if limit > 0 else 0
            exceeded = current >= limit
            results[name] = {
                "current": current,
                "limit": limit,
                "percentage": pct,
                "exceeded": exceeded,
                "remaining": max(0, limit - current),
            }
            if exceeded and raise_on_exceed:
                raise BudgetExceededError(name, current, limit)

        return results

    def can_proceed(self, estimated_input_tokens: int = 0, estimated_output_tokens: int = 0) -> tuple[bool, str | None]:
        """Check if an operation can proceed within budget."""
        with self._lock:
            # Project usage
            projected_input = self.usage.input_tokens + estimated_input_tokens
            projected_output = self.usage.output_tokens + estimated_output_tokens
            projected_cost = (
                (projected_input / 1000) * self.config.input_cost_per_1k +
                (projected_output / 1000) * self.config.output_cost_per_1k
            )

            if self.usage.model_calls >= self.config.max_model_calls:
                return False, f"Model call limit reached ({self.usage.model_calls}/{self.config.max_model_calls})"
            if projected_input > self.config.max_input_tokens:
                return False, f"Input token limit would be exceeded ({projected_input}/{self.config.max_input_tokens})"
            if projected_output > self.config.max_output_tokens:
                return False, f"Output token limit would be exceeded ({projected_output}/{self.config.max_output_tokens})"
            if self.usage.tool_calls >= self.config.max_tool_calls:
                return False, f"Tool call limit reached ({self.usage.tool_calls}/{self.config.max_tool_calls})"
            if self.usage.sources_found >= self.config.max_sources:
                return False, f"Source limit reached ({self.usage.sources_found}/{self.config.max_sources})"
            if self.usage.execution_time_seconds >= self.config.max_execution_time_seconds:
                return False, f"Time limit reached ({self.usage.execution_time_seconds:.0f}/{self.config.max_execution_time_seconds}s)"
            if projected_cost > self.config.max_estimated_cost_usd:
                return False, f"Cost limit would be exceeded (${projected_cost:.2f}/${self.config.max_estimated_cost_usd:.2f})"

            return True, None

    def record_model_call(
        self,
        input_tokens: int,
        output_tokens: int,
        tool_calls: int = 0,
    ) -> None:
        """Record a model call usage."""
        with self._lock:
            self.usage.add_usage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                tool_calls=tool_calls,
                model_calls=1,
                config=self.config,
            )
            self._notify()

    def record_tool_call(self, count: int = 1) -> None:
        """Record tool call usage."""
        with self._lock:
            self.usage.tool_calls += count
            self._notify()

    def record_sources(self, count: int) -> None:
        """Record sources found."""
        with self._lock:
            self.usage.sources_found += count
            self._notify()

    def record_time(self, seconds: float) -> None:
        """Record execution time."""
        with self._lock:
            self.usage.execution_time_seconds += seconds
            self._notify()

    def record_revision(self) -> None:
        """Record a report revision."""
        with self._lock:
            self.usage.increment_revision()
            self._notify()

    def get_status(self) -> dict[str, Any]:
        """Get current budget status."""
        with self._lock:
            return {
                "usage": {
                    "model_calls": self.usage.model_calls,
                    "input_tokens": self.usage.input_tokens,
                    "output_tokens": self.usage.output_tokens,
                    "tool_calls": self.usage.tool_calls,
                    "sources_found": self.usage.sources_found,
                    "execution_time_seconds": self.usage.execution_time_seconds,
                    "report_revisions": self.usage.report_revisions,
                    "estimated_cost_usd": round(self.usage.estimated_cost_usd, 4),
                },
                "limits": {
                    "max_model_calls": self.config.max_model_calls,
                    "max_input_tokens": self.config.max_input_tokens,
                    "max_output_tokens": self.config.max_output_tokens,
                    "max_tool_calls": self.config.max_tool_calls,
                    "max_sources": self.config.max_sources,
                    "max_execution_time_seconds": self.config.max_execution_time_seconds,
                    "max_report_revisions": self.config.max_report_revisions,
                    "max_estimated_cost_usd": self.config.max_estimated_cost_usd,
                },
                "percentages": {
                    "model_calls": self._pct(self.usage.model_calls, self.config.max_model_calls),
                    "input_tokens": self._pct(self.usage.input_tokens, self.config.max_input_tokens),
                    "output_tokens": self._pct(self.usage.output_tokens, self.config.max_output_tokens),
                    "tool_calls": self._pct(self.usage.tool_calls, self.config.max_tool_calls),
                    "sources_found": self._pct(self.usage.sources_found, self.config.max_sources),
                    "execution_time": self._pct(self.usage.execution_time_seconds, self.config.max_execution_time_seconds),
                    "report_revisions": self._pct(self.usage.report_revisions, self.config.max_report_revisions),
                    "estimated_cost": self._pct(self.usage.estimated_cost_usd, self.config.max_estimated_cost_usd),
                },
            }

    def _pct(self, current: float, limit: float) -> float:
        return round((current / limit * 100) if limit > 0 else 0, 1)

    def add_callback(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """Add a callback for budget updates."""
        self._callbacks.append(callback)

    def _notify(self) -> None:
        for cb in self._callbacks:
            try:
                cb(self.get_status())
            except Exception:
                pass  # Don't let callbacks break tracking

    def reset(self) -> None:
        """Reset budget usage."""
        with self._lock:
            self.usage = BudgetUsage()
            self._notify()


def create_budget_tracker_from_settings() -> BudgetTracker:
    """Create a BudgetTracker from application settings."""
    from app.core.config import settings
    config = BudgetConfig(
        max_model_calls=settings.MAX_MODEL_CALLS,
        max_input_tokens=settings.MAX_INPUT_TOKENS,
        max_output_tokens=settings.MAX_OUTPUT_TOKENS,
        max_tool_calls=settings.MAX_TOOL_CALLS,
        max_sources=settings.MAX_SOURCES,
        max_execution_time_seconds=settings.MAX_EXECUTION_TIME_SECONDS,
        max_report_revisions=settings.MAX_REPORT_REVISIONS,
        max_estimated_cost_usd=settings.MAX_ESTIMATED_COST_USD,
    )
    return BudgetTracker(config)
