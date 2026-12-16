"""Tool registry for managing and discovering research tools."""

from collections.abc import Callable
from typing import Any

from app.tools.base import BaseTool, ToolResult

# Global tool registry instance
_tool_registry: "ToolRegistry | None" = None


class ToolRegistry:
    """Registry for research tools with lazy initialization."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}
        self._initialized = False

    def register(self, tool: BaseTool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def get_or_create(self, name: str, factory: Callable[[], BaseTool]) -> BaseTool:
        """Get a tool or create it using the factory."""
        if name not in self._tools:
            self._tools[name] = factory()
        return self._tools[name]

    def list_tools(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    def clear(self) -> None:
        """Clear all registered tools."""
        self._tools.clear()

    async def execute(self, tool_name: str, input_data: Any) -> ToolResult:
        """Execute a tool by name."""
        tool = self._tools.get(tool_name)
        if tool is None:
            return ToolResult.error_result(f"Tool '{tool_name}' not found", tool_name)
        return await tool.execute(input_data)


def get_tool_registry() -> ToolRegistry:
    """Get the global tool registry instance."""
    global _tool_registry
    if _tool_registry is None:
        _tool_registry = ToolRegistry()
    return _tool_registry
