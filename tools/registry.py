"""Tool registry: tool definitions and handlers are registered with @register."""

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from mcp.types import Tool, ToolAnnotations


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


# Every tool only reads IBM Cloud state: safe to retry, never destructive.
_READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)

# Tool results are JSON objects (also returned as structuredContent).
_OBJECT_OUTPUT = {"type": "object"}


def register(tool: Tool, structured: bool = True) -> Callable[[Handler], Handler]:
    """Register `handler` as the implementation of `tool`.

    Tools default to read-only annotations and an object output schema. Pass
    `structured=False` for a tool whose handler returns RawContent instead of a dict.
    """
    if tool.annotations is None:
        tool.annotations = _READ_ONLY
    if structured and tool.outputSchema is None:
        tool.outputSchema = _OBJECT_OUTPUT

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
