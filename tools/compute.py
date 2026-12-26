"""SSH keys, images, placement groups, dedicated hosts and bare metal servers."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_ssh_keys",
        description="List SSH keys in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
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
async def list_ssh_keys(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_ssh_keys(
        arguments['region'],
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_ssh_key",
        description="Get detailed information about an SSH key",
        input_schema={
            "type": "object",
            "properties": {
                "key_id": {
                    "type": "string",
                    "description": "SSH key ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "key_id",
                "region"
            ]
        }
    )
)
async def get_ssh_key(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_ssh_key(arguments['key_id'], arguments['region'])


@register(
    Tool(
        name="list_images",
        description="List images in a region. Defaults to private (custom) images; set visibility to public for IBM stock images",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "visibility": {
                    "type": "string",
                    "description": "Image visibility: private (default) or public"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by image name (optional)"
                },
                "status": {
                    "type": "string",
                    "description": "Filter by status, e.g. available (optional)"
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
async def list_images(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_images(
        arguments['region'],
        arguments.get('visibility', 'private'),
        arguments.get('name'),
        arguments.get('status'),
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_image",
        description="Get detailed information about an image",
        input_schema={
            "type": "object",
            "properties": {
                "image_id": {
                    "type": "string",
                    "description": "Image ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "image_id",
                "region"
            ]
        }
    )
)
async def get_image(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_image(arguments['image_id'], arguments['region'])


@register(
    Tool(
        name="list_placement_groups",
        description="List placement groups in a region",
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
async def list_placement_groups(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_placement_groups(
        arguments['region'],
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_placement_group",
        description="Get detailed information about a placement group",
        input_schema={
            "type": "object",
            "properties": {
                "placement_group_id": {
                    "type": "string",
                    "description": "Placement group ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "placement_group_id",
                "region"
            ]
        }
    )
)
async def get_placement_group(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_placement_group(arguments['placement_group_id'], arguments['region'])


@register(
    Tool(
        name="list_dedicated_host_groups",
        description="List dedicated host groups in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "zone_name": {
                    "type": "string",
                    "description": "Filter by zone name (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by group name (optional)"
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
async def list_dedicated_host_groups(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_dedicated_host_groups(
        arguments['region'],
        arguments.get('zone_name'),
        arguments.get('name'),
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="list_dedicated_hosts",
        description="List dedicated hosts in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "dedicated_host_group_id": {
                    "type": "string",
                    "description": "Filter by dedicated host group ID (optional)"
                },
                "zone_name": {
                    "type": "string",
                    "description": "Filter by zone name (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by host name (optional)"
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
async def list_dedicated_hosts(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_dedicated_hosts(
        arguments['region'],
        arguments.get('dedicated_host_group_id'),
        arguments.get('zone_name'),
        arguments.get('name'),
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_dedicated_host",
        description="Get detailed information about a dedicated host",
        input_schema={
            "type": "object",
            "properties": {
                "dedicated_host_id": {
                    "type": "string",
                    "description": "Dedicated host ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "dedicated_host_id",
                "region"
            ]
        }
    )
)
async def get_dedicated_host(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_dedicated_host(arguments['dedicated_host_id'], arguments['region'])


@register(
    Tool(
        name="list_bare_metal_servers",
        description="List bare metal servers in a region",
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
                    "description": "Filter by server name (optional)"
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
async def list_bare_metal_servers(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_bare_metal_servers(
        arguments['region'],
        arguments.get('vpc_id'),
        arguments.get('name'),
        arguments.get('resource_group_id'),
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_bare_metal_server",
        description="Get detailed information about a bare metal server",
        input_schema={
            "type": "object",
            "properties": {
                "bare_metal_server_id": {
                    "type": "string",
                    "description": "Bare metal server ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "bare_metal_server_id",
                "region"
            ]
        }
    )
)
async def get_bare_metal_server(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_bare_metal_server(arguments['bare_metal_server_id'], arguments['region'])
