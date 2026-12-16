import json
import logging
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.providers.base import ModelMessage, ModelProvider, ModelResponse, TokenUsage

logger = logging.getLogger(__name__)


class NIMProvider(ModelProvider):
    """NVIDIA NIM API provider implementation."""

    # Model context windows (approximate)
    MODEL_CONTEXTS: dict[str, int] = {
        "nvidia/nemotron-3-nano-30b-a3b": 8192,
        "nvidia/nemotron-3-ultra-550b-a55b": 4096,
        "meta/llama-3.1-405b-instruct": 128000,
        "meta/llama-3.1-70b-instruct": 128000,
        "meta/llama-3.1-8b-instruct": 128000,
        "microsoft/phi-3.5-mini-instruct": 128000,
        "google/gemma-2-27b-it": 8192,
        "google/gemma-2-9b-it": 8192,
    }

    MODEL_MAX_OUTPUT: dict[str, int] = {
        "nvidia/nemotron-3-nano-30b-a3b": 2048,
        "nvidia/nemotron-3-ultra-550b-a55b": 4096,
        "meta/llama-3.1-405b-instruct": 4096,
        "meta/llama-3.1-70b-instruct": 4096,
        "meta/llama-3.1-8b-instruct": 4096,
        "microsoft/phi-3.5-mini-instruct": 4096,
        "google/gemma-2-27b-it": 4096,
        "google/gemma-2-9b-it": 4096,
    }

    def __init__(
        self,
        model_name: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 120.0,
    ):
        super().__init__(
            model_name=model_name or settings.FAST_MODEL,
            api_key=api_key or settings.MODEL_PROVIDER_API_KEY,
            base_url=base_url or settings.MODEL_PROVIDER_BASE_URL,
        )
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            base_url = self.base_url or settings.MODEL_PROVIDER_BASE_URL
            self._client = httpx.AsyncClient(
                base_url=base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def complete(
        self,
        messages: list[ModelMessage],
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ModelResponse:
        """Generate a completion from NIM API."""
        client = await self._get_client()

        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [m.model_dump(exclude_none=True) for m in messages],
            "temperature": temperature,
            "stream": False,
        }

        if max_tokens is not None:
            payload["max_tokens"] = min(max_tokens, self.max_output_tokens)

        if tools:
            payload["tools"] = tools
            if tool_choice:
                payload["tool_choice"] = tool_choice

        if response_format:
            payload["response_format"] = response_format

        try:
            response = await client.post("/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()

            choice = data["choices"][0]
            message = choice["message"]

            usage = None
            if "usage" in data:
                usage = TokenUsage(
                    prompt_tokens=data["usage"].get("prompt_tokens", 0),
                    completion_tokens=data["usage"].get("completion_tokens", 0),
                    total_tokens=data["usage"].get("total_tokens", 0),
                )

            return ModelResponse(
                content=message.get("content"),
                tool_calls=message.get("tool_calls"),
                usage=usage,
                model=data.get("model"),
                finish_reason=choice.get("finish_reason"),
            )

        except httpx.HTTPStatusError as e:
            logger.error(f"NIM API error: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.exception(f"NIM completion failed: {e}")
            raise

    async def complete_structured(
        self,
        messages: list[ModelMessage],
        response_model: type[BaseModel],
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> tuple[BaseModel, TokenUsage]:
        """Generate a structured completion with JSON schema validation."""
        # Build JSON schema from Pydantic model
        schema = response_model.model_json_schema()

        # Add system message for structured output
        structured_messages = [
            ModelMessage(
                role="system",
                content=(
                    "You are a precise data extraction assistant. "
                    "Output ONLY valid JSON that matches the provided schema. "
                    "Do not include any explanatory text, markdown formatting, or comments."
                ),
            ),
            *messages,
        ]

        response = await self.complete(
            messages=structured_messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_schema", "json_schema": {"name": response_model.__name__, "schema": schema, "strict": True}},
        )

        if response.content is None:
            raise ValueError("Model returned empty content")

        try:
            parsed = json.loads(response.content)
            validated = response_model.model_validate(parsed)
            usage = response.usage or TokenUsage()
            return validated, usage
        except (json.JSONDecodeError, ValidationError) as e:
            logger.error(f"Structured output validation failed: {e}")
            logger.error(f"Raw response: {response.content}")
            raise ValueError(f"Failed to parse structured output: {e}") from e

    def count_tokens(self, text: str) -> int:
        """Approximate token count using character-based estimation."""
        # Rough approximation: 1 token ≈ 4 characters for English
        return max(1, len(text) // 4)

    def count_message_tokens(self, messages: list[ModelMessage]) -> int:
        """Count tokens in a list of messages."""
        total = 0
        for msg in messages:
            total += self.count_tokens(msg.role)
            if msg.content:
                total += self.count_tokens(msg.content)
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    total += self.count_tokens(json.dumps(tc))
        return total

    @property
    def max_context_tokens(self) -> int:
        return self.MODEL_CONTEXTS.get(self.model_name, 8192)

    @property
    def max_output_tokens(self) -> int:
        return self.MODEL_MAX_OUTPUT.get(self.model_name, 4096)


def get_provider(model_type: str = "fast") -> NIMProvider:
    """Factory function to get a provider instance."""
    if model_type == "fast":
        return NIMProvider(model_name=settings.FAST_MODEL)
    elif model_type == "strong":
        return NIMProvider(model_name=settings.STRONG_MODEL)
    else:
        return NIMProvider(model_name=model_type)
