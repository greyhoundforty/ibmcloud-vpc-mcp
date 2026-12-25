"""Tool registry: tool definitions and handlers are registered with @register."""

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from mcp.types import Tool


@dataclass
class ToolContext:
    """Shared state handed to every tool handler."""
    vpc_manager: Any = None
    storage_manager: Any = None


class RawContent:
    """Wrap MCP content blocks a handler wants returned as-is (not JSON-encoded)."""

    def __init__(self, content: List[Any]):
        self.content = content


Handler = Callable[[ToolContext, Dict[str, Any]], Awaitable[Any]]

_TOOLS: Dict[str, Tuple[Tool, Handler]] = {}


def register(tool: Tool) -> Callable[[Handler], Handler]:
    """Register `handler` as the implementation of `tool`."""
    def decorator(handler: Handler) -> Handler:
        if tool.name in _TOOLS:
            raise ValueError(f"Duplicate tool registration: {tool.name}")
        _TOOLS[tool.name] = (tool, handler)
        return handler
    return decorator


def list_tools() -> List[Tool]:
    return [tool for tool, _ in _TOOLS.values()]


async def call_tool(ctx: ToolContext, name: str, arguments: Optional[Dict[str, Any]]) -> Any:
    entry = _TOOLS.get(name)
    if entry is None:
        raise ValueError(f"Unknown tool: {name}")
    return await entry[1](ctx, arguments or {})
