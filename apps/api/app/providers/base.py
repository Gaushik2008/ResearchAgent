from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field


class ModelMessage(BaseModel):
    """A message in a conversation."""
    role: str = Field(..., description="Role: system, user, assistant, tool")
    content: str | None = None
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None
    name: str | None = None


class ModelResponse(BaseModel):
    """Response from a model provider."""
    content: str | None = None
    tool_calls: list[dict[str, Any]] | None = None
    usage: "TokenUsage | None" = None
    model: str | None = None
    finish_reason: str | None = None


@dataclass
class TokenUsage:
    """Token usage statistics."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
        )


class ModelProvider(ABC):
    """Abstract base class for model providers."""

    def __init__(self, model_name: str, api_key: str | None = None, base_url: str | None = None):
        self.model_name = model_name
        self.api_key = api_key
        self.base_url = base_url

    @abstractmethod
    async def complete(
        self,
        messages: list[ModelMessage],
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ModelResponse:
        """Generate a completion from the model."""
        pass

    @abstractmethod
    async def complete_structured(
        self,
        messages: list[ModelMessage],
        response_model: type[BaseModel],
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> tuple[BaseModel, TokenUsage]:
        """Generate a structured completion validated against a Pydantic model."""
        pass

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """Count tokens in text (approximate)."""
        pass

    @abstractmethod
    def count_message_tokens(self, messages: list[ModelMessage]) -> int:
        """Count tokens in a list of messages."""
        pass

    @property
    @abstractmethod
    def max_context_tokens(self) -> int:
        """Maximum context window size for this model."""
        pass

    @property
    @abstractmethod
    def max_output_tokens(self) -> int:
        """Maximum output tokens for this model."""
        pass
