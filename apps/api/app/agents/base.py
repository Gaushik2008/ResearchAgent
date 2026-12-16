from abc import ABC, abstractmethod
from typing import Generic, TypeVar

import structlog
from pydantic import BaseModel

logger = structlog.get_logger(__name__)

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


class AgentConfig(BaseModel):
    """Configuration for an agent."""
    model: str = "fast"
    temperature: float = 0.1
    max_tokens: int = 4000
    timeout: int = 120
    max_retries: int = 3


class AgentResult(BaseModel, Generic[OutputT]):
    """Result of an agent execution."""
    success: bool
    output: OutputT | None = None
    error: str | None = None
    token_usage: dict[str, int] | None = None
    duration_ms: int = 0


class BaseAgent(ABC, Generic[InputT, OutputT]):
    """Base class for all research agents."""

    def __init__(self, config: AgentConfig | None = None):
        self.config = config or AgentConfig()
        self.logger = logger.bind(agent=self.__class__.__name__)

    @abstractmethod
    async def execute(self, input_data: InputT) -> AgentResult[OutputT]:
        """Execute the agent with the given input."""
        pass

    async def _call_llm(
        self,
        prompt: str,
        system_prompt: str | None = None,
        response_model: type[OutputT] | None = None,
    ) -> AgentResult[OutputT]:
        """Call the LLM with the given prompt."""
        # This is a placeholder - real implementation would call the model provider
        # For now, return a mock result for testing
        self.logger.info("LLM call placeholder", prompt_length=len(prompt))
        return AgentResult(success=True, output=None)

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count for text."""
        # Rough estimation: ~4 characters per token
        return len(text) // 4
