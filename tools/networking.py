"""Routing tables and virtual network interfaces."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_routing_tables",
        description="List routing tables in a VPC (vpc_id is required)",
        inputSchema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "VPC ID (required)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (optional)"
                },
                "is_default": {
                    "type": "boolean",
                    "description": "Filter by default routing table (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by routing table name (optional)"
                }
            },
            "required": ["region", "vpc_id"]
        }
    )
)
async def list_routing_tables(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_routing_tables(
        arguments['region'],
        arguments['vpc_id'],
        start=arguments.get('start'),
        limit=arguments.get('limit'),
        is_default=arguments.get('is_default'),
        name=arguments.get('name')
    )


@register(
    Tool(
        name="get_routing_table",
        description="Get detailed information about a specific routing table",
        inputSchema={
            "type": "object",
            "properties": {
                "vpc_id": {
                    "type": "string",
                    "description": "VPC ID"
                },
                "routing_table_id": {
                    "type": "string",
                    "description": "Routing table ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["vpc_id", "routing_table_id", "region"]
        }
    )
)
async def get_routing_table(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_routing_table(
        arguments['vpc_id'],
        arguments['routing_table_id'],
        arguments['region']
    )


@register(
    Tool(
        name="find_routing_table_by_name",
        description="Find a routing table by name and return its UUID and details",
        inputSchema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "VPC ID"
                },
                "name": {
                    "type": "string",
                    "description": "Routing table name to search for"
                }
            },
            "required": ["region", "vpc_id", "name"]
        }
    )
)
async def find_routing_table_by_name(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.find_routing_table_by_name(
        arguments['region'],
        arguments['vpc_id'],
        arguments['name']
    )


@register(
    Tool(
        name="list_virtual_network_interfaces",
        description="List virtual network interfaces (VNIs) in a region",
        inputSchema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "resource_group_id": {
                    "type": "string",
                    "description": "Filter by resource group ID"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of VNIs to return (default 50)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_virtual_network_interfaces(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_virtual_network_interfaces(
        arguments['region'],
        arguments.get('resource_group_id'),
        arguments.get('limit', 50),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_virtual_network_interface",
        description="Get detailed information about a specific virtual network interface (VNI)",
        inputSchema={
            "type": "object",
            "properties": {
                "vni_id": {
                    "type": "string",
                    "description": "Virtual network interface ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["vni_id", "region"]
        }
    )
)
async def get_virtual_network_interface(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_virtual_network_interface(
        arguments['vni_id'],
        arguments['region']
    )


@register(
    Tool(
        name="list_virtual_network_interface_ips",
        description="List reserved IPs bound to a virtual network interface (VNI)",
        inputSchema={
            "type": "object",
            "properties": {
                "vni_id": {
                    "type": "string",
                    "description": "Virtual network interface ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of IPs to return (default 50)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token"
                },
                "sort": {
                    "type": "string",
                    "description": "Sort field (e.g., 'address', 'name')"
                }
            },
            "required": ["vni_id", "region"]
        }
    )
)
async def list_virtual_network_interface_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_virtual_network_interface_ips(
        arguments['vni_id'],
        arguments['region'],
        arguments.get('limit', 50),
        arguments.get('start'),
        arguments.get('sort')
    )
