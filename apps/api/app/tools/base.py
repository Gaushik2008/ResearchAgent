"""Base classes and types for research tools."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar
from uuid import uuid4

from pydantic import BaseModel


class ToolError(Exception):
    """Base exception for tool errors."""

    def __init__(self, message: str, tool_name: str, retryable: bool = False, original_error: Exception | None = None):
        super().__init__(message)
        self.tool_name = tool_name
        self.retryable = retryable
        self.original_error = original_error


class ToolTimeoutError(ToolError):
    """Raised when a tool operation times out."""

    def __init__(self, message: str, tool_name: str, original_error: Exception | None = None):
        super().__init__(message, tool_name, retryable=True, original_error=original_error)


class ToolRateLimitError(ToolError):
    """Raised when a tool hits rate limits."""

    def __init__(self, message: str, tool_name: str, retry_after: float | None = None, original_error: Exception | None = None):
        super().__init__(message, tool_name, retryable=True, original_error=original_error)
        self.retry_after = retry_after


class ToolAuthError(ToolError):
    """Raised when authentication fails."""

    def __init__(self, message: str, tool_name: str, original_error: Exception | None = None):
        super().__init__(message, tool_name, retryable=False, original_error=original_error)


class ToolConfigError(ToolError):
    """Raised when tool configuration is invalid."""

    def __init__(self, message: str, tool_name: str, original_error: Exception | None = None):
        super().__init__(message, tool_name, retryable=False, original_error=original_error)


@dataclass
class ToolResult:
    """Result of a tool execution."""
    success: bool
    data: Any = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    tool_name: str = ""
    execution_time_ms: int = 0
    request_id: str = field(default_factory=lambda: str(uuid4()))

    @classmethod
    def success_result(cls, data: Any, tool_name: str, execution_time_ms: int = 0, metadata: dict[str, Any] | None = None) -> "ToolResult":
        return cls(success=True, data=data, tool_name=tool_name, execution_time_ms=execution_time_ms, metadata=metadata or {})

    @classmethod
    def error_result(cls, error: str, tool_name: str, execution_time_ms: int = 0, metadata: dict[str, Any] | None = None) -> "ToolResult":
        return cls(success=False, error=error, tool_name=tool_name, execution_time_ms=execution_time_ms, metadata=metadata or {})


InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


class BaseTool(ABC, Generic[InputT, OutputT]):
    """Base class for all research tools."""

    def __init__(
        self,
        name: str,
        timeout: float = 30.0,
        max_retries: int = 3,
        retry_backoff_base: float = 1.0,
        retry_backoff_max: float = 30.0,
    ):
        self.name = name
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff_base = retry_backoff_base
        self.retry_backoff_max = retry_backoff_max

    @abstractmethod
    async def execute(self, input_data: InputT) -> ToolResult:
        """Execute the tool with the given input."""
        pass

    def get_retry_delay(self, attempt: int) -> float:
        """Calculate retry delay with exponential backoff and jitter."""
        import random
        delay = min(self.retry_backoff_base * (2 ** attempt), self.retry_backoff_max)
        # Add jitter (±25%)
        jitter = delay * 0.25 * (2 * random.random() - 1)
        result: float = max(0.1, delay + jitter)
        return result
