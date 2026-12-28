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


def _reference_schema(properties: Dict[str, Any], required: list, paged: bool = False) -> Dict[str, Any]:
    properties = {"region": {"type": "string", "description": "Region name"}, **properties}
    if paged:
        properties["limit"] = {
            "type": "integer",
            "description": "Maximum number of results per page (optional; omit to return all results)"
        }
        properties["start"] = {
            "type": "string",
            "description": "Pagination start token from a previous next_start (optional)"
        }
    return {"type": "object", "properties": properties, "required": ["region", *required]}


@register(
    Tool(
        name="list_region_zones",
        description="List the zones of a region (for example us-south-1, us-south-2, us-south-3)",
        input_schema=_reference_schema({}, []),
    )
)
async def list_region_zones(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_region_zones(arguments['region'])


@register(
    Tool(
        name="get_region_zone",
        description="Get one zone of a region by name",
        input_schema=_reference_schema(
            {"zone_name": {"type": "string", "description": "Zone name, e.g. us-south-1"}}, ["zone_name"]),
    )
)
async def get_region_zone(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_region_zone(arguments['region'], arguments['zone_name'])


@register(
    Tool(
        name="list_operating_systems",
        description="List the operating systems available for images and instances in a region",
        input_schema=_reference_schema({}, [], paged=True),
    )
)
async def list_operating_systems(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_operating_systems(
        arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_operating_system",
        description="Get one operating system by name",
        input_schema=_reference_schema(
            {"name": {"type": "string", "description": "Operating system name, e.g. ubuntu-24-04-amd64"}}, ["name"]),
    )
)
async def get_operating_system(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_operating_system(arguments['region'], arguments['name'])


@register(
    Tool(
        name="list_vpc_address_prefixes",
        description="List the address prefixes (CIDR blocks per zone) of a VPC",
        input_schema=_reference_schema(
            {"vpc_id": {"type": "string", "description": "VPC ID"}}, ["vpc_id"], paged=True),
    )
)
async def list_vpc_address_prefixes(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_vpc_address_prefixes(
        arguments['vpc_id'], arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_vpc_address_prefix",
        description="Get one address prefix of a VPC",
        input_schema=_reference_schema(
            {"vpc_id": {"type": "string", "description": "VPC ID"},
             "address_prefix_id": {"type": "string", "description": "Address prefix ID"}},
            ["vpc_id", "address_prefix_id"]),
    )
)
async def get_vpc_address_prefix(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_vpc_address_prefix(
        arguments['vpc_id'], arguments['address_prefix_id'], arguments['region'])


_SUBNET_ID = {"subnet_id": {"type": "string", "description": "Subnet ID"}}
_INSTANCE_NIC = {
    "instance_id": {"type": "string", "description": "Instance ID"},
    "network_interface_id": {"type": "string", "description": "Instance network interface ID"},
}


@register(
    Tool(
        name="list_subnet_reserved_ips",
        description=(
            "List the reserved IPs of a subnet: addresses held for instances, endpoint gateways, load "
            "balancers and so on. Filter by target to see which addresses a resource holds."
        ),
        input_schema=_reference_schema(
            {**_SUBNET_ID,
             "target_id": {"type": "string", "description": "Only IPs bound to this target ID (optional)"},
             "target_name": {"type": "string", "description": "Only IPs bound to a target with this name (optional)"},
             "target_resource_type": {
                 "type": "string", "description": "Only IPs bound to this kind of target, e.g. endpoint_gateway (optional)"}},
            ["subnet_id"], paged=True),
    )
)
async def list_subnet_reserved_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_subnet_reserved_ips(
        arguments['subnet_id'], arguments['region'], arguments.get('target_id'), arguments.get('target_name'),
        arguments.get('target_resource_type'), arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_subnet_reserved_ip",
        description="Get one reserved IP of a subnet",
        input_schema=_reference_schema(
            {**_SUBNET_ID, "reserved_ip_id": {"type": "string", "description": "Reserved IP ID"}},
            ["subnet_id", "reserved_ip_id"]),
    )
)
async def get_subnet_reserved_ip(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_subnet_reserved_ip(
        arguments['subnet_id'], arguments['reserved_ip_id'], arguments['region'])


@register(
    Tool(
        name="list_instance_network_interface_ips",
        description="List the reserved IPs of an instance network interface",
        input_schema=_reference_schema(_INSTANCE_NIC, ["instance_id", "network_interface_id"], paged=True),
    )
)
async def list_instance_network_interface_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_instance_network_interface_ips(
        arguments['instance_id'], arguments['network_interface_id'], arguments['region'],
        arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_instance_network_interface_ip",
        description="Get one reserved IP of an instance network interface",
        input_schema=_reference_schema(
            {**_INSTANCE_NIC, "ip_id": {"type": "string", "description": "Reserved IP ID"}},
            ["instance_id", "network_interface_id", "ip_id"]),
    )
)
async def get_instance_network_interface_ip(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_instance_network_interface_ip(
        arguments['instance_id'], arguments['network_interface_id'], arguments['ip_id'], arguments['region'])


@register(
    Tool(
        name="list_instance_network_interface_floating_ips",
        description="List the floating IPs bound to an instance network interface",
        input_schema=_reference_schema(_INSTANCE_NIC, ["instance_id", "network_interface_id"]),
    )
)
async def list_instance_network_interface_floating_ips(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_instance_network_interface_floating_ips(
        arguments['instance_id'], arguments['network_interface_id'], arguments['region'])


@register(
    Tool(
        name="get_subnet",
        description="Get detailed information about a subnet",
        input_schema=_reference_schema(_SUBNET_ID, ["subnet_id"]),
    )
)
async def get_subnet(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_subnet(arguments['subnet_id'], arguments['region'])


@register(
    Tool(
        name="get_floating_ip",
        description="Get detailed information about a floating IP",
        input_schema=_reference_schema(
            {"floating_ip_id": {"type": "string", "description": "Floating IP ID"}}, ["floating_ip_id"]),
    )
)
async def get_floating_ip(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_floating_ip(arguments['floating_ip_id'], arguments['region'])


@register(
    Tool(
        name="get_public_gateway",
        description="Get detailed information about a public gateway",
        input_schema=_reference_schema(
            {"public_gateway_id": {"type": "string", "description": "Public gateway ID"}}, ["public_gateway_id"]),
    )
)
async def get_public_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_public_gateway(arguments['public_gateway_id'], arguments['region'])


@register(
    Tool(
        name="get_instance_network_interface",
        description="Get one network interface of an instance",
        input_schema=_reference_schema(_INSTANCE_NIC, ["instance_id", "network_interface_id"]),
    )
)
async def get_instance_network_interface(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_instance_network_interface(
        arguments['instance_id'], arguments['network_interface_id'], arguments['region'])


@register(
    Tool(
        name="get_instance_volume_attachment",
        description="Get one volume attachment of an instance",
        input_schema=_reference_schema(
            {"instance_id": {"type": "string", "description": "Instance ID"},
             "attachment_id": {"type": "string", "description": "Volume attachment ID"}},
            ["instance_id", "attachment_id"]),
    )
)
async def get_instance_volume_attachment(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_instance_volume_attachment(
        arguments['instance_id'], arguments['attachment_id'], arguments['region'])


@register(
    Tool(
        name="get_instance_network_interface_floating_ip",
        description="Get one floating IP bound to an instance network interface",
        input_schema=_reference_schema(
            {**_INSTANCE_NIC, "floating_ip_id": {"type": "string", "description": "Floating IP ID"}},
            ["instance_id", "network_interface_id", "floating_ip_id"]),
    )
)
async def get_instance_network_interface_floating_ip(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_instance_network_interface_floating_ip(
        arguments['instance_id'], arguments['network_interface_id'], arguments['floating_ip_id'],
        arguments['region'])


@register(
    Tool(
        name="get_instance_profile",
        description="Get one instance profile (a vCPU, memory and bandwidth size) by name",
        input_schema=_reference_schema(
            {"name": {"type": "string", "description": "Instance profile name, e.g. bx2-2x8"}}, ["name"]),
    )
)
async def get_instance_profile(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_instance_profile(arguments['name'], arguments['region'])


@register(
    Tool(
        name="get_region",
        description="Get one region by name, including its endpoint and status",
        input_schema={
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Region name, e.g. us-south"}},
            "required": ["name"]
        },
    )
)
async def get_region(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_region(arguments['name'])
