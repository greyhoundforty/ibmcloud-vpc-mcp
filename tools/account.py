"""Account-level discovery: resource groups."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_resource_groups",
        description=(
            "List the resource groups of the account that owns the API key. Use the returned id as "
            "resource_group_id in other tools."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Only return the resource group with this name (optional)"
                },
                "default": {
                    "type": "boolean",
                    "description": "Only return the account's default resource group (optional)"
                }
            }
        }
    )
)
async def list_resource_groups(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_resource_groups(arguments.get('name'), arguments.get('default'))


@register(
    Tool(
        name="get_resource_group",
        description="Get one resource group by ID",
        input_schema={
            "type": "object",
            "properties": {
                "resource_group_id": {"type": "string", "description": "Resource group ID"}
            },
            "required": ["resource_group_id"]
        }
    )
)
async def get_resource_group(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_resource_group(arguments['resource_group_id'])
