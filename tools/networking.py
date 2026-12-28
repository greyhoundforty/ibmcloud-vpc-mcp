"""Routing tables, virtual network interfaces, network ACLs and endpoint gateways."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_routing_tables",
        description="List routing tables in a VPC (vpc_id is required)",
        input_schema={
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
                    "description": "Pagination start token from a previous next_start (optional)"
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
        input_schema={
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
        input_schema={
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
        input_schema={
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
        input_schema={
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
        input_schema={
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


@register(
    Tool(
        name="list_network_acls",
        description="List network ACLs in a region with optional VPC filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "Filter by VPC ID (optional)"
                },
                "resource_group_id": {
                    "type": "string",
                    "description": "Filter by resource group ID (optional)"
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
async def list_network_acls(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_network_acls(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_network_acl",
        description="Get detailed information about a network ACL including its rules",
        input_schema={
            "type": "object",
            "properties": {
                "network_acl_id": {
                    "type": "string",
                    "description": "Network ACL ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "network_acl_id",
                "region"
            ]
        }
    )
)
async def get_network_acl(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_network_acl(arguments['network_acl_id'], arguments['region'])


@register(
    Tool(
        name="list_network_acl_rules",
        description="List rules of a network ACL, optionally filtered by direction",
        input_schema={
            "type": "object",
            "properties": {
                "network_acl_id": {
                    "type": "string",
                    "description": "Network ACL ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "direction": {
                    "type": "string",
                    "description": "Filter by direction: inbound or outbound (optional)"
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
                "network_acl_id",
                "region"
            ]
        }
    )
)
async def list_network_acl_rules(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_network_acl_rules(
        arguments['network_acl_id'],
        arguments['region'],
        arguments.get('direction'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="list_endpoint_gateways",
        description="List endpoint gateways (virtual private endpoints) in a region with optional filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "Filter by VPC ID (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by endpoint gateway name (optional)"
                },
                "resource_group_id": {
                    "type": "string",
                    "description": "Filter by resource group ID (optional)"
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
async def list_endpoint_gateways(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_endpoint_gateways(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('name'),
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_endpoint_gateway",
        description="Get detailed information about an endpoint gateway (virtual private endpoint)",
        input_schema={
            "type": "object",
            "properties": {
                "endpoint_gateway_id": {
                    "type": "string",
                    "description": "Endpoint gateway ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "endpoint_gateway_id",
                "region"
            ]
        }
    )
)
async def get_endpoint_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_endpoint_gateway(arguments['endpoint_gateway_id'], arguments['region'])


def _route_schema(properties: Dict[str, Any], required: list, paged: bool = False) -> Dict[str, Any]:
    properties = {
        "vpc_id": {"type": "string", "description": "VPC ID"},
        "routing_table_id": {"type": "string", "description": "Routing table ID"},
        **properties,
        "region": {"type": "string", "description": "Region name"},
    }
    if paged:
        properties["limit"] = {
            "type": "integer",
            "description": "Maximum number of results per page (optional; omit to return all results)"
        }
        properties["start"] = {
            "type": "string",
            "description": "Pagination start token from a previous next_start (optional)"
        }
    return {"type": "object", "properties": properties, "required": ["vpc_id", "routing_table_id", *required, "region"]}


@register(
    Tool(
        name="list_routing_table_routes",
        description=(
            "List the routes of a routing table (destination, action, next hop, zone). "
            "The default routing table of a VPC is found with list_routing_tables."
        ),
        input_schema=_route_schema({}, [], paged=True),
    )
)
async def list_routing_table_routes(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_routing_table_routes(
        arguments['vpc_id'], arguments['routing_table_id'], arguments['region'],
        arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_routing_table_route",
        description="Get one route of a routing table",
        input_schema=_route_schema({"route_id": {"type": "string", "description": "Route ID"}}, ["route_id"]),
    )
)
async def get_routing_table_route(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_routing_table_route(
        arguments['vpc_id'], arguments['routing_table_id'], arguments['route_id'], arguments['region'])


def _ip_schema(properties: Dict[str, Any], required: list) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            **properties,
            "region": {"type": "string", "description": "Region name"},
            "limit": {
                "type": "integer",
                "description": "Maximum number of results per page (optional; omit to return all results)"
            },
            "start": {
                "type": "string",
                "description": "Pagination start token from a previous next_start (optional)"
            }
        },
        "required": [*required, "region"]
    }


@register(
    Tool(
        name="list_endpoint_gateway_ips",
        description="List the reserved IPs bound to an endpoint gateway (virtual private endpoint)",
        input_schema=_ip_schema(
            {"endpoint_gateway_id": {"type": "string", "description": "Endpoint gateway ID"}}, ["endpoint_gateway_id"]),
    )
)
async def list_endpoint_gateway_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_endpoint_gateway_ips(
        arguments['endpoint_gateway_id'], arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="list_virtual_network_interface_floating_ips",
        description="List the floating IPs bound to a virtual network interface",
        input_schema=_ip_schema(
            {"vni_id": {"type": "string", "description": "Virtual network interface ID"}}, ["vni_id"]),
    )
)
async def list_virtual_network_interface_floating_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_virtual_network_interface_floating_ips(
        arguments['vni_id'], arguments['region'], arguments.get('limit'), arguments.get('start'))
