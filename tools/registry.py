"""Tool registry: tool definitions and handlers are registered with @register."""

import os
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import jsonschema
from mcp.types import Tool, ToolAnnotations

from . import prompts, redact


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
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)

# Tool results are JSON objects (also returned as structuredContent).
_OBJECT_OUTPUT = {"type": "object"}

# Tools that change IBM Cloud state (annotated read_only_hint=False) are only
# listed and callable when this environment variable is set to a true value.
WRITE_ENV_VAR = "VPC_MCP_ALLOW_WRITE"


def write_enabled() -> bool:
    return os.environ.get(WRITE_ENV_VAR, "").strip().lower() in ("1", "true", "yes", "on")


def is_write_tool(tool: Tool) -> bool:
    return tool.annotations.read_only_hint is False


def register(tool: Tool, structured: bool = True) -> Callable[[Handler], Handler]:
    """Register `handler` as the implementation of `tool`.

    Tools default to read-only annotations and an object output schema. Pass
    `structured=False` for a tool whose handler returns RawContent instead of a dict.
    """
    if tool.annotations is None:
        tool.annotations = _READ_ONLY
    if structured and tool.output_schema is None:
        tool.output_schema = _OBJECT_OUTPUT

    def decorator(handler: Handler) -> Handler:
        if tool.name in _TOOLS:
            raise ValueError(f"Duplicate tool registration: {tool.name}")
        _TOOLS[tool.name] = (tool, handler)
        return handler
    return decorator


def list_tools() -> List[Tool]:
    allow_write = write_enabled()
    return [tool for tool, _ in _TOOLS.values() if allow_write or not is_write_tool(tool)]


def validate_arguments(name: str, arguments: Optional[Dict[str, Any]]) -> None:
    """Check `arguments` against the tool's input schema; raise ValueError if they do not match."""
    entry = _TOOLS.get(name)
    if entry is None:
        return
    try:
        jsonschema.validate(arguments or {}, entry[0].input_schema)
    except jsonschema.ValidationError as e:
        raise ValueError(f"Invalid arguments for {name}: {redact.scrub(e.message, arguments)}") from e


async def call_tool(ctx: ToolContext, name: str, arguments: Optional[Dict[str, Any]]) -> Any:
    entry = _TOOLS.get(name)
    if entry is None:
        raise ValueError(f"Unknown tool: {name}")
    if is_write_tool(entry[0]) and not write_enabled():
        raise ValueError(
            f"Tool '{name}' changes IBM Cloud resources and is disabled. "
            f"Set {WRITE_ENV_VAR}=true on the server to enable write operations.")
    with prompts.tool(entry[0], arguments or {}):
        return redact.mask(await entry[1](ctx, arguments or {}))
