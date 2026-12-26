"""Backup policies, plans and jobs."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_backup_policies",
        description="List backup policies in a region with optional filtering",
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
                "name": {
                    "type": "string",
                    "description": "Filter by policy name (optional)"
                },
                "tag": {
                    "type": "string",
                    "description": "Filter by tag (optional)"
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
async def list_backup_policies(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_backup_policies(
        arguments['region'],
        arguments.get('resource_group_id'),
        arguments.get('name'),
        arguments.get('tag'),
        arguments.get('start'),
        arguments.get('limit')
    )


@register(
    Tool(
        name="list_backup_policy_jobs",
        description="List jobs for a specific backup policy",
        input_schema={
            "type": "object",
            "properties": {
                "backup_policy_id": {
                    "type": "string",
                    "description": "Backup policy ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "status": {
                    "type": "string",
                    "description": "Filter by job status (optional)"
                },
                "backup_policy_plan_id": {
                    "type": "string",
                    "description": "Filter by plan ID (optional)"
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
                    "description": "Sort order (optional, e.g., '-created_at')"
                },
                "source_id": {
                    "type": "string",
                    "description": "Filter by source ID (optional)"
                },
                "target_snapshots_id": {
                    "type": "string",
                    "description": "Filter by target snapshot ID (optional)"
                },
                "target_snapshots_crn": {
                    "type": "string",
                    "description": "Filter by target snapshot CRN (optional)"
                }
            },
            "required": ["backup_policy_id", "region"]
        }
    )
)
async def list_backup_policy_jobs(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_backup_policy_jobs(
        arguments['backup_policy_id'],
        arguments['region'],
        arguments.get('status'),
        arguments.get('backup_policy_plan_id'),
        arguments.get('start'),
        arguments.get('limit'),
        arguments.get('sort'),
        arguments.get('source_id'),
        arguments.get('target_snapshots_id'),
        arguments.get('target_snapshots_crn')
    )


@register(
    Tool(
        name="list_backup_policy_plans",
        description="List plans for a specific backup policy",
        input_schema={
            "type": "object",
            "properties": {
                "backup_policy_id": {
                    "type": "string",
                    "description": "Backup policy ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by plan name (optional)"
                }
            },
            "required": ["backup_policy_id", "region"]
        }
    )
)
async def list_backup_policy_plans(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_backup_policy_plans(
        arguments['backup_policy_id'],
        arguments['region'],
        arguments.get('name')
    )


@register(
    Tool(
        name="get_backup_policy_summary",
        description="Get comprehensive information about a backup policy including plans and recent jobs",
        input_schema={
            "type": "object",
            "properties": {
                "backup_policy_id": {
                    "type": "string",
                    "description": "Backup policy ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": ["backup_policy_id", "region"]
        }
    )
)
async def get_backup_policy_summary(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_backup_policy_summary(
        arguments['backup_policy_id'],
        arguments['region']
    )


@register(
    Tool(
        name="analyze_backup_policies",
        description="Analyze backup policies in a region for health and compliance",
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
                }
            },
            "required": ["region"]
        }
    )
)
async def analyze_backup_policies(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_backup_policies(
        arguments['region'],
        arguments.get('resource_group_id')
    )
