"""Core VPC resources: regions, VPCs, subnets, instances, gateways, floating IPs, summary and graph."""

from typing import Any, Dict

from mcp.types import EmbeddedResource, TextResourceContents, Tool

from vpc_ui import REGIONAL_GRAPH_URI, create_regional_graph_resource
from .registry import RawContent, ToolContext, register


@register(
    Tool(
        name="list_regions",
        description="List all available IBM Cloud VPC regions",
        input_schema={
            "type": "object",
            "properties": {}
        }
    )
)
async def list_regions(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_regions()


@register(
    Tool(
        name="list_vpcs",
        description="List VPCs in account or specific region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name (optional, defaults to all regions)"
                }
            }
        }
    )
)
async def list_vpcs(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpcs(arguments.get('region'))


@register(
    Tool(
        name="get_vpc",
        description="Get details of a specific VPC",
        input_schema={
            "type": "object",
            "properties": {
                "vpc_id": {
                    "type": "string",
                    "description": "VPC ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region where VPC is located"
                }
            },
            "required": ["vpc_id", "region"]
        }
    )
)
async def get_vpc(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpc(arguments['vpc_id'], arguments['region'])


@register(
    Tool(
        name="list_subnets",
        description="List subnets in a VPC or region",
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
async def list_subnets(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_subnets(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="list_instances",
        description="List compute instances",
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
async def list_instances(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_instances(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="list_instance_profiles",
        description="List available instance profiles",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_instance_profiles(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_instance_profiles(arguments['region'])


@register(
    Tool(
        name="list_public_gateways",
        description="List public gateways",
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
async def list_public_gateways(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_public_gateways(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="list_floating_ips",
        description="List all floating IPs in a region",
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
            "required": ["region"]
        }
    )
)
async def list_floating_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_floating_ips(
        arguments['region'],
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_vpc_resources_summary",
        description="Get a summary of all resources in a VPC including security analysis",
        input_schema={
            "type": "object",
            "properties": {
                "vpc_id": {
                    "type": "string",
                    "description": "VPC ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region where VPC is located"
                }
            },
            "required": ["vpc_id", "region"]
        }
    )
)
async def get_vpc_resources_summary(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpc_resources_summary(arguments['vpc_id'], arguments['region'])


@register(
    Tool(
        name="show_regional_vpc_graph",
        description=(
            "Display an interactive world-map graph of all IBM Cloud regions "
            "showing VPC counts. Returns a clickable HTML visualisation "
            "rendered inline by MCP-UI compatible hosts."
        ),
        input_schema={
            "type": "object",
            "properties": {}
        }
    ),
    structured=False,
)
async def show_regional_vpc_graph(ctx: ToolContext, arguments: Dict[str, Any]):
    regions_data = await ctx.vpc_manager.get_regional_vpc_counts()
    ui_resource = create_regional_graph_resource(regions_data)
    return RawContent([
        EmbeddedResource(
            type="resource",
            resource=TextResourceContents(
                uri=REGIONAL_GRAPH_URI,
                mime_type="text/html",
                text=ui_resource.resource.text,
            ),
        )
    ])


@register(
    Tool(
        name="get_instance",
        description="Get detailed information about a specific compute instance",
        input_schema={
            "type": "object",
            "properties": {
                "instance_id": {
                    "type": "string",
                    "description": "Instance ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "instance_id",
                "region"
            ]
        }
    )
)
async def get_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_instance(arguments['instance_id'], arguments['region'])


@register(
    Tool(
        name="list_instance_network_interfaces",
        description="List network interfaces attached to an instance",
        input_schema={
            "type": "object",
            "properties": {
                "instance_id": {
                    "type": "string",
                    "description": "Instance ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "instance_id",
                "region"
            ]
        }
    )
)
async def list_instance_network_interfaces(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_instance_network_interfaces(arguments['instance_id'], arguments['region'])


@register(
    Tool(
        name="list_instance_volume_attachments",
        description="List volume attachments of an instance",
        input_schema={
            "type": "object",
            "properties": {
                "instance_id": {
                    "type": "string",
                    "description": "Instance ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "instance_id",
                "region"
            ]
        }
    )
)
async def list_instance_volume_attachments(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_instance_volume_attachments(arguments['instance_id'], arguments['region'])


@register(
    Tool(
        name="analyze_unused_resources",
        description=(
            "Find unused or orphaned resources in a region that add cost or clutter: unattached "
            "volumes, unbound floating IPs, stopped instances, empty subnets, public gateways, "
            "network ACLs and security groups that nothing uses. Default ACLs and security groups "
            "are ignored."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "Limit subnet, instance, gateway, ACL and security group checks to this VPC (optional; volumes and floating IPs are always region-wide)"
                }
            },
            "required": ["region"]
        }
    )
)
async def analyze_unused_resources(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_unused_resources(arguments['region'], arguments.get('vpc_id'))


@register(
    Tool(
        name="list_tags",
        description=(
            "List tag names in the account, or only the tags attached to one resource (give its CRN "
            "as attached_to). Returns every tag unless limit or offset is given; then next_offset "
            "points at the following page."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "tag_type": {
                    "type": "string",
                    "enum": ["user", "service", "access"],
                    "description": "Type of tag to list (default user). Service tags use the account that owns the API key"
                },
                "attached_to": {
                    "type": "string",
                    "description": "Resource CRN: only list tags attached to this resource (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of tags to return (optional)"
                },
                "offset": {
                    "type": "integer",
                    "description": "Number of tags to skip (optional; use next_offset from a previous page)"
                }
            }
        }
    )
)
async def list_tags(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_tags(
        arguments.get('tag_type', 'user'),
        arguments.get('attached_to'),
        arguments.get('limit'),
        arguments.get('offset')
    )
