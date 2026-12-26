"""Block volumes, file shares and snapshots."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_volumes",
        description="List block storage volumes in a region with optional filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (optional)"
                },
                "attachment_state": {
                    "type": "string",
                    "description": "Filter by attachment state (optional: attached, unattached)"
                },
                "encryption": {
                    "type": "string",
                    "description": "Filter by encryption type (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by volume name (optional)"
                },
                "operating_system_family": {
                    "type": "string",
                    "description": "Filter by operating system family (optional)"
                },
                "operating_system_architecture": {
                    "type": "string",
                    "description": "Filter by operating system architecture (optional)"
                },
                "tag": {
                    "type": "string",
                    "description": "Filter by tag (optional)"
                },
                "zone_name": {
                    "type": "string",
                    "description": "Filter by zone name (optional)"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_volumes(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.list_volumes(
        arguments['region'],
        start=arguments.get('start'),
        limit=arguments.get('limit'),
        attachment_state=arguments.get('attachment_state'),
        encryption=arguments.get('encryption'),
        name=arguments.get('name'),
        operating_system_family=arguments.get('operating_system_family'),
        operating_system_architecture=arguments.get('operating_system_architecture'),
        tag=arguments.get('tag'),
        zone_name=arguments.get('zone_name')
    )


@register(
    Tool(
        name="list_volume_profiles",
        description="List available volume profiles in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (optional)"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_volume_profiles(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.list_volume_profiles(
        arguments['region'],
        start=arguments.get('start'),
        limit=arguments.get('limit')
    )


@register(
    Tool(
        name="get_volume",
        description="Get detailed information about a specific volume",
        input_schema={
            "type": "object",
            "properties": {
                "volume_id": {
                    "type": "string",
                    "description": "Volume ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["volume_id", "region"]
        }
    )
)
async def get_volume(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.get_volume(
        arguments['volume_id'],
        arguments['region']
    )


@register(
    Tool(
        name="analyze_storage_usage",
        description="Analyze block storage usage in a region",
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
async def analyze_storage_usage(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.analyze_storage_usage(
        arguments['region']
    )


@register(
    Tool(
        name="list_shares",
        description="List file shares in a region with optional filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (optional)"
                },
                "resource_group_id": {
                    "type": "string",
                    "description": "Filter by resource group ID (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by share name (optional)"
                },
                "sort": {
                    "type": "string",
                    "description": "Sort order (optional)"
                },
                "replication_role": {
                    "type": "string",
                    "description": "Filter by replication role (optional)"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_shares(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.list_shares(
        arguments['region'],
        start=arguments.get('start'),
        limit=arguments.get('limit'),
        resource_group_id=arguments.get('resource_group_id'),
        name=arguments.get('name'),
        sort=arguments.get('sort'),
        replication_role=arguments.get('replication_role')
    )


@register(
    Tool(
        name="get_share",
        description="Get detailed information about a specific file share",
        input_schema={
            "type": "object",
            "properties": {
                "share_id": {
                    "type": "string",
                    "description": "Share ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["share_id", "region"]
        }
    )
)
async def get_share(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.get_share(
        arguments['share_id'],
        arguments['region']
    )


@register(
    Tool(
        name="list_share_profiles",
        description="List available file share profiles in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (optional)"
                },
                "sort": {
                    "type": "string",
                    "description": "Sort order (optional)"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_share_profiles(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.list_share_profiles(
        arguments['region'],
        start=arguments.get('start'),
        limit=arguments.get('limit'),
        sort=arguments.get('sort')
    )


@register(
    Tool(
        name="list_snapshots",
        description="List block storage snapshots in a region with optional filtering",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by snapshot name (optional)"
                },
                "source_volume_id": {
                    "type": "string",
                    "description": "Filter by source volume ID (optional)"
                },
                "resource_group_id": {
                    "type": "string",
                    "description": "Filter by resource group ID (optional)"
                },
                "sort": {
                    "type": "string",
                    "description": "Sort order (optional)"
                }
            },
            "required": ["region"]
        }
    )
)
async def list_snapshots(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.list_snapshots(
        arguments['region'],
        start=arguments.get('start'),
        limit=arguments.get('limit'),
        name=arguments.get('name'),
        source_volume_id=arguments.get('source_volume_id'),
        resource_group_id=arguments.get('resource_group_id'),
        sort=arguments.get('sort')
    )


@register(
    Tool(
        name="get_snapshot",
        description="Get detailed information about a specific snapshot",
        input_schema={
            "type": "object",
            "properties": {
                "snapshot_id": {
                    "type": "string",
                    "description": "Snapshot ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["snapshot_id", "region"]
        }
    )
)
async def get_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.get_snapshot(
        arguments['snapshot_id'],
        arguments['region']
    )


@register(
    Tool(
        name="analyze_snapshot_usage",
        description="Analyze snapshot usage in a region",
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
async def analyze_snapshot_usage(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.storage_manager.analyze_snapshot_usage(
        arguments['region']
    )
