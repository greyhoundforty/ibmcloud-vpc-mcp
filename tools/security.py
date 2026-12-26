"""Security groups, security analysis and flow log collectors."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_security_groups",
        description="List security groups",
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
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_security_groups(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_security_groups(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_security_group",
        description="Get detailed information about a specific security group including rules",
        input_schema={
            "type": "object",
            "properties": {
                "security_group_id": {
                    "type": "string",
                    "description": "Security group ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["security_group_id", "region"]
        }
    )
)
async def get_security_group(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_security_group(arguments['security_group_id'], arguments['region'])


@register(
    Tool(
        name="list_security_group_rules",
        description="List all rules for a specific security group",
        input_schema={
            "type": "object",
            "properties": {
                "security_group_id": {
                    "type": "string",
                    "description": "Security group ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["security_group_id", "region"]
        }
    )
)
async def list_security_group_rules(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_security_group_rules(arguments['security_group_id'], arguments['region'])


@register(
    Tool(
        name="analyze_ssh_security_groups",
        description="Find security groups with SSH access open to 0.0.0.0/0",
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
                }
            },
            "required": ["region"]
        }
    )
)
async def analyze_ssh_security_groups(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_ssh_security_groups(arguments['region'], arguments.get('vpc_id'))


@register(
    Tool(
        name="analyze_security_groups_by_protocol",
        description="Analyze security groups for specific protocol/port combinations from a source CIDR",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "protocol": {
                    "type": "string",
                    "description": "Protocol (tcp, udp, icmp)"
                },
                "port": {
                    "type": "integer",
                    "description": "Port number (optional)"
                },
                "source_cidr": {
                    "type": "string",
                    "description": "Source CIDR block (default: 0.0.0.0/0)",
                    "default": "0.0.0.0/0"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "Filter by VPC ID (optional)"
                }
            },
            "required": ["region", "protocol"]
        }
    )
)
async def analyze_security_groups_by_protocol(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_security_groups_by_protocol(
        arguments['region'], 
        arguments['protocol'],
        arguments.get('port'),
        arguments.get('source_cidr', '0.0.0.0/0'),
        arguments.get('vpc_id')
    )


@register(
    Tool(
        name="list_flow_log_collectors",
        description="List flow log collectors in a region with optional filtering",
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
                "name": {
                    "type": "string",
                    "description": "Filter by collector name (optional)"
                },
                "target_id": {
                    "type": "string",
                    "description": "Filter by target resource ID (optional)"
                },
                "target_resource_type": {
                    "type": "string",
                    "description": "Filter by target resource type: instance, network_interface, subnet, vpc (optional)"
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of collectors to return (default 50)"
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
async def list_flow_log_collectors(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_flow_log_collectors(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('resource_group_id'),
        arguments.get('name'),
        arguments.get('target_id'),
        arguments.get('target_resource_type'),
        arguments.get('limit', 50),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_flow_log_collector",
        description="Get detailed information about a specific flow log collector",
        input_schema={
            "type": "object",
            "properties": {
                "flow_log_collector_id": {
                    "type": "string",
                    "description": "Flow log collector ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["flow_log_collector_id", "region"]
        }
    )
)
async def get_flow_log_collector(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_flow_log_collector(
        arguments['flow_log_collector_id'],
        arguments['region']
    )


@register(
    Tool(
        name="analyze_flow_log_collectors",
        description="Analyze flow log collectors in a region, showing active/inactive status grouped by target resource type",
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
                }
            },
            "required": ["region"]
        }
    )
)
async def analyze_flow_log_collectors(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_flow_log_collectors(
        arguments['region'],
        arguments.get('vpc_id')
    )
