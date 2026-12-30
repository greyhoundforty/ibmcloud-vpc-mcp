"""MCP tool definitions, grouped by domain. Importing this package registers all tools."""

from . import (  # noqa: F401  (imported for registration side effects)
    core,
    account,
    security,
    networking,
    storage,
    backup,
    vpn,
    transit_gateway,
    load_balancers,
    compute,
    dns,
    storage_detail,
    write_ops,
    write_storage,
    write_create,
    write_vpn,
)
from .registry import RawContent, ToolContext, call_tool, list_tools, validate_arguments

__all__ = ["RawContent", "ToolContext", "call_tool", "list_tools", "validate_arguments"]
