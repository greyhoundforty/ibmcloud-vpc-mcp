"""Load balancers, listeners, pools and pool members."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_load_balancers",
        description="List load balancers in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            },
            "required": [
                "region"
            ]
        }
    )
)
async def list_load_balancers(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancers(
        arguments['region'],
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_load_balancer",
        description="Get detailed information about a load balancer",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "region"
            ]
        }
    )
)
async def get_load_balancer(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_load_balancer(arguments['load_balancer_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_listeners",
        description="List listeners of a load balancer",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "region"
            ]
        }
    )
)
async def list_load_balancer_listeners(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_listeners(arguments['load_balancer_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_pools",
        description="List backend pools of a load balancer",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "region"
            ]
        }
    )
)
async def list_load_balancer_pools(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_pools(arguments['load_balancer_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_pool_members",
        description="List members of a load balancer pool",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "pool_id": {
                    "type": "string",
                    "description": "Pool ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "pool_id",
                "region"
            ]
        }
    )
)
async def list_load_balancer_pool_members(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_pool_members(
        arguments['load_balancer_id'],
        arguments['pool_id'],
        arguments['region']
    )
