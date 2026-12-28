"""VPN gateways, VPN servers and IKE/IPsec policies."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_vpn_gateways",
        description="List VPN gateways in a region with optional VPC filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "Optional VPC ID to filter gateways"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of gateways to return (default 50)"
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
async def list_vpn_gateways(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_gateways(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('limit', 50),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_vpn_gateway",
        description="Get detailed information about a specific VPN gateway",
        input_schema={
            "type": "object",
            "properties": {
                "vpn_gateway_id": {
                    "type": "string",
                    "description": "VPN gateway ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["vpn_gateway_id", "region"]
        }
    )
)
async def get_vpn_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpn_gateway(
        arguments['vpn_gateway_id'],
        arguments['region']
    )


@register(
    Tool(
        name="list_vpn_servers",
        description="List VPN servers in a region with optional name filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of servers to return (default 50)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token"
                },
                "name": {
                    "type": "string",
                    "description": "Optional name filter for servers"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_vpn_servers(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_servers(
        arguments['region'],
        arguments.get('limit', 50),
        arguments.get('start'),
        arguments.get('name')
    )


@register(
    Tool(
        name="get_vpn_server", 
        description="Get detailed information about a specific VPN server",
        input_schema={
            "type": "object",
            "properties": {
                "vpn_server_id": {
                    "type": "string",
                    "description": "VPN server ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["vpn_server_id", "region"]
        }
    )
)
async def get_vpn_server(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpn_server(
        arguments['vpn_server_id'],
        arguments['region']
    )


def _policy_list_schema(kind: str) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "region": {"type": "string", "description": "Region name"},
            "limit": {
                "type": "integer",
                "description": f"Maximum number of {kind} policies to return (optional; all are returned when omitted)"
            },
            "start": {"type": "string", "description": "Pagination start token (optional)"}
        },
        "required": ["region"]
    }


@register(
    Tool(
        name="list_ike_policies",
        description="List IKE policies in a region",
        input_schema=_policy_list_schema("IKE"),
    )
)
async def list_ike_policies(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_ike_policies(
        arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="list_ipsec_policies",
        description="List IPsec policies in a region",
        input_schema=_policy_list_schema("IPsec"),
    )
)
async def list_ipsec_policies(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_ipsec_policies(
        arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_ike_policy",
        description="Get detailed information about a specific IKE policy",
        input_schema={
            "type": "object",
            "properties": {
                "ike_policy_id": {
                    "type": "string",
                    "description": "IKE policy ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["ike_policy_id", "region"]
        }
    )
)
async def get_ike_policy(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_ike_policy(
        arguments['ike_policy_id'],
        arguments['region']
    )


@register(
    Tool(
        name="get_ipsec_policy",
        description="Get detailed information about a specific IPsec policy",
        input_schema={
            "type": "object",
            "properties": {
                "ipsec_policy_id": {
                    "type": "string",
                    "description": "IPsec policy ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["ipsec_policy_id", "region"]
        }
    )
)
async def get_ipsec_policy(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_ipsec_policy(
        arguments['ipsec_policy_id'],
        arguments['region']
    )


@register(
    Tool(
        name="get_vpn_server_client_configuration",
        description="Get client configuration for a VPN server",
        input_schema={
            "type": "object",
            "properties": {
                "vpn_server_id": {
                    "type": "string",
                    "description": "VPN server ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["vpn_server_id", "region"]
        }
    )
)
async def get_vpn_server_client_configuration(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpn_server_client_configuration(
        arguments['vpn_server_id'],
        arguments['region']
    )


@register(
    Tool(
        name="list_vpn_server_routes",
        description="List routes for a VPN server",
        input_schema={
            "type": "object",
            "properties": {
                "vpn_server_id": {
                    "type": "string",
                    "description": "VPN server ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of routes to return (default 50)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token"
                }
            },
            "required": ["vpn_server_id", "region"]
        }
    )
)
async def list_vpn_server_routes(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_server_routes(
        arguments['vpn_server_id'],
        arguments['region'],
        arguments.get('limit', 50),
        arguments.get('start')
    )


@register(
    Tool(
        name="list_vpn_server_clients",
        description="List clients connected to a VPN server",
        input_schema={
            "type": "object",
            "properties": {
                "vpn_server_id": {
                    "type": "string",
                    "description": "VPN server ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of clients to return (default 50)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token"
                },
                "sort": {
                    "type": "string",
                    "description": "Sort field (e.g., 'created_at', 'common_name')"
                }
            },
            "required": ["vpn_server_id", "region"]
        }
    )
)
async def list_vpn_server_clients(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_server_clients(
        arguments['vpn_server_id'],
        arguments['region'],
        arguments.get('limit', 50),
        arguments.get('start'),
        arguments.get('sort')
    )


def _connection_schema(properties: Dict[str, Any], required: list, paged: bool = False) -> Dict[str, Any]:
    properties = {**properties, "region": {"type": "string", "description": "Region name"}}
    if paged:
        properties["limit"] = {
            "type": "integer",
            "description": "Maximum number of results per page (optional; omit to return all results)"
        }
        properties["start"] = {
            "type": "string",
            "description": "Pagination start token from a previous next_start (optional)"
        }
    return {"type": "object", "properties": properties, "required": [*required, "region"]}


_GATEWAY_ID = {"vpn_gateway_id": {"type": "string", "description": "VPN gateway ID"}}
_CONNECTION_ID = {"connection_id": {"type": "string", "description": "VPN gateway connection ID"}}


@register(
    Tool(
        name="list_vpn_gateway_connections",
        description=(
            "List the connections of a VPN gateway (peer address, status, IKE/IPsec policies). "
            "Use status to find only the connections that are down."
        ),
        input_schema=_connection_schema(
            {**_GATEWAY_ID,
             "status": {"type": "string", "enum": ["up", "down"],
                        "description": "Only return connections with this status (optional)"}},
            ["vpn_gateway_id"], paged=True),
    )
)
async def list_vpn_gateway_connections(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_gateway_connections(
        arguments['vpn_gateway_id'], arguments['region'], arguments.get('status'),
        arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_vpn_gateway_connection",
        description="Get one connection of a VPN gateway",
        input_schema=_connection_schema({**_GATEWAY_ID, **_CONNECTION_ID}, ["vpn_gateway_id", "connection_id"]),
    )
)
async def get_vpn_gateway_connection(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpn_gateway_connection(
        arguments['vpn_gateway_id'], arguments['connection_id'], arguments['region'])


@register(
    Tool(
        name="list_vpn_gateway_connection_local_cidrs",
        description="List the local CIDRs of a VPN gateway connection. Only supported for policy-mode VPN gateways.",
        input_schema=_connection_schema({**_GATEWAY_ID, **_CONNECTION_ID}, ["vpn_gateway_id", "connection_id"]),
    )
)
async def list_vpn_gateway_connection_local_cidrs(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_gateway_connection_local_cidrs(
        arguments['vpn_gateway_id'], arguments['connection_id'], arguments['region'])


@register(
    Tool(
        name="list_vpn_gateway_connection_peer_cidrs",
        description="List the peer CIDRs of a VPN gateway connection. Only supported for policy-mode VPN gateways.",
        input_schema=_connection_schema({**_GATEWAY_ID, **_CONNECTION_ID}, ["vpn_gateway_id", "connection_id"]),
    )
)
async def list_vpn_gateway_connection_peer_cidrs(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpn_gateway_connection_peer_cidrs(
        arguments['vpn_gateway_id'], arguments['connection_id'], arguments['region'])


@register(
    Tool(
        name="list_ike_policy_connections",
        description="List the VPN gateway connections that use an IKE policy",
        input_schema=_connection_schema(
            {"ike_policy_id": {"type": "string", "description": "IKE policy ID"}}, ["ike_policy_id"], paged=True),
    )
)
async def list_ike_policy_connections(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_ike_policy_connections(
        arguments['ike_policy_id'], arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="list_ipsec_policy_connections",
        description="List the VPN gateway connections that use an IPsec policy",
        input_schema=_connection_schema(
            {"ipsec_policy_id": {"type": "string", "description": "IPsec policy ID"}},
            ["ipsec_policy_id"], paged=True),
    )
)
async def list_ipsec_policy_connections(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_ipsec_policy_connections(
        arguments['ipsec_policy_id'], arguments['region'], arguments.get('limit'), arguments.get('start'))
