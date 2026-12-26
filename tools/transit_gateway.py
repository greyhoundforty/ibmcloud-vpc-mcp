"""Transit Gateway tools."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_transit_gateways",
        description="List all Transit Gateways (global service, not region-scoped)",
        input_schema={
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of gateways per page (optional; omit to return all)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            }
        }
    )
)
async def list_transit_gateways(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_transit_gateways(
        limit=arguments.get('limit'),
        start=arguments.get('start')
    )


@register(
    Tool(
        name="get_transit_gateway",
        description="Get details for a specific Transit Gateway including routing type",
        input_schema={
            "type": "object",
            "properties": {
                "transit_gateway_id": {
                    "type": "string",
                    "description": "Transit Gateway ID"
                }
            },
            "required": ["transit_gateway_id"]
        }
    )
)
async def get_transit_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_transit_gateway(
        arguments['transit_gateway_id']
    )


@register(
    Tool(
        name="list_transit_gateway_connections",
        description="List VPC connections for a Transit Gateway",
        input_schema={
            "type": "object",
            "properties": {
                "transit_gateway_id": {
                    "type": "string",
                    "description": "Transit Gateway ID"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by connection name (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of connections per page (optional; omit to return all)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            },
            "required": ["transit_gateway_id"]
        }
    )
)
async def list_transit_gateway_connections(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_transit_gateway_connections(
        arguments['transit_gateway_id'],
        name=arguments.get('name'),
        limit=arguments.get('limit'),
        start=arguments.get('start')
    )


@register(
    Tool(
        name="get_transit_gateway_connection",
        description="Get details for a specific Transit Gateway connection",
        input_schema={
            "type": "object",
            "properties": {
                "transit_gateway_id": {
                    "type": "string",
                    "description": "Transit Gateway ID"
                },
                "connection_id": {
                    "type": "string",
                    "description": "Connection ID"
                }
            },
            "required": ["transit_gateway_id", "connection_id"]
        }
    )
)
async def get_transit_gateway_connection(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_transit_gateway_connection(
        arguments['transit_gateway_id'],
        arguments['connection_id']
    )
