"""Backup policy, file share and snapshot details, plus backup coverage and orphaned snapshot analysis."""

from typing import Any, Dict, List

from mcp.types import Tool

from .registry import ToolContext, register

_REGION = {"type": "string", "description": "Region name"}
_LIMIT = {"type": "integer", "description": "Maximum number of results per page (optional; omit to return all results)"}
_START = {"type": "string", "description": "Pagination start token from a previous next_start (optional)"}


def _tool(name: str, description: str, properties: Dict[str, Any], required: List[str]) -> Tool:
    return Tool(
        name=name,
        description=description,
        input_schema={
            "type": "object",
            "properties": {**properties, "region": _REGION},
            "required": [*required, "region"],
        },
    )


def _str(description: str) -> Dict[str, Any]:
    return {"type": "string", "description": description}


# ---------------------------------------------------------------------------
# Backup policies
# ---------------------------------------------------------------------------

@register(_tool(
    "get_backup_policy", "Get a backup policy (match type, match tags, plans, scope, health)",
    {"backup_policy_id": _str("Backup policy ID")}, ["backup_policy_id"]))
async def get_backup_policy(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_backup_policy(arguments['backup_policy_id'], arguments['region'])


@register(_tool(
    "get_backup_policy_plan", "Get a backup policy plan (schedule, retention, copies to other regions)",
    {"backup_policy_id": _str("Backup policy ID"), "plan_id": _str("Plan ID")}, ["backup_policy_id", "plan_id"]))
async def get_backup_policy_plan(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_backup_policy_plan(
        arguments['backup_policy_id'], arguments['plan_id'], arguments['region'])


@register(_tool(
    "get_backup_policy_job", "Get a backup policy job (status, sources, snapshots created)",
    {"backup_policy_id": _str("Backup policy ID"), "job_id": _str("Job ID")}, ["backup_policy_id", "job_id"]))
async def get_backup_policy_job(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_backup_policy_job(
        arguments['backup_policy_id'], arguments['job_id'], arguments['region'])


@register(_tool(
    "analyze_backup_coverage",
    "Find volumes and file shares that no backup policy applies to. A policy applies to resources of its "
    "match type that carry one of its match tags. Instance-type policies are listed but cannot be evaluated "
    "(the VPC API does not expose user tags on instances). Coverage is tag-based: it does not show whether "
    "backups succeeded (see list_backup_policy_jobs).",
    {}, []))
async def analyze_backup_coverage(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_backup_coverage(arguments['region'])


# ---------------------------------------------------------------------------
# File shares
# ---------------------------------------------------------------------------

@register(_tool(
    "list_share_mount_targets", "List the mount targets of a file share (the VPC subnets or virtual network "
    "interfaces it is reachable from)",
    {"share_id": _str("File share ID"), "name": _str("Filter by mount target name (optional)"),
     "limit": _LIMIT, "start": _START}, ["share_id"]))
async def list_share_mount_targets(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_share_mount_targets(
        arguments['share_id'], arguments['region'], arguments.get('name'),
        arguments.get('limit'), arguments.get('start'))


@register(_tool(
    "get_share_mount_target", "Get a mount target of a file share (access mode, mount path, transit encryption)",
    {"share_id": _str("File share ID"), "mount_target_id": _str("Mount target ID")},
    ["share_id", "mount_target_id"]))
async def get_share_mount_target(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_share_mount_target(
        arguments['share_id'], arguments['mount_target_id'], arguments['region'])


@register(_tool(
    "list_share_snapshots", "List the snapshots of a file share",
    {"share_id": _str("File share ID"),
     "backup_policy_plan_id": _str("Only snapshots created by this backup policy plan (optional)"),
     "name": _str("Filter by snapshot name (optional)"), "limit": _LIMIT, "start": _START}, ["share_id"]))
async def list_share_snapshots(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_share_snapshots(
        arguments['share_id'], arguments['region'], arguments.get('backup_policy_plan_id'),
        arguments.get('name'), arguments.get('limit'), arguments.get('start'))


@register(_tool(
    "get_share_snapshot", "Get a snapshot of a file share",
    {"share_id": _str("File share ID"), "snapshot_id": _str("Share snapshot ID")}, ["share_id", "snapshot_id"]))
async def get_share_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_share_snapshot(
        arguments['share_id'], arguments['snapshot_id'], arguments['region'])


@register(_tool(
    "get_share_source", "Get the source share of a replica file share (replication source)",
    {"share_id": _str("Replica file share ID")}, ["share_id"]))
async def get_share_source(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_share_source(arguments['share_id'], arguments['region'])


@register(_tool(
    "list_share_accessor_bindings", "List the accessor bindings of a file share (shares in other accounts "
    "that access it)",
    {"share_id": _str("File share ID"), "limit": _LIMIT, "start": _START}, ["share_id"]))
async def list_share_accessor_bindings(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_share_accessor_bindings(
        arguments['share_id'], arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(_tool(
    "get_share_profile", "Get a file share profile (capacity and IOPS ranges)",
    {"name": _str("Profile name, e.g. dp2")}, ["name"]))
async def get_share_profile(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_share_profile(arguments['name'], arguments['region'])


# ---------------------------------------------------------------------------
# Block volumes and snapshots
# ---------------------------------------------------------------------------

@register(_tool(
    "get_volume_profile", "Get a block volume profile (capacity, IOPS and bandwidth ranges)",
    {"name": _str("Profile name, e.g. general-purpose")}, ["name"]))
async def get_volume_profile(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_volume_profile(arguments['name'], arguments['region'])


@register(_tool(
    "list_snapshot_clones", "List the zones a snapshot has been cloned to (clones speed up restoring there)",
    {"snapshot_id": _str("Snapshot ID")}, ["snapshot_id"]))
async def list_snapshot_clones(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_snapshot_clones(arguments['snapshot_id'], arguments['region'])


@register(_tool(
    "get_snapshot_clone", "Get the clone of a snapshot in a zone",
    {"snapshot_id": _str("Snapshot ID"), "zone_name": _str("Zone name, e.g. us-south-2")},
    ["snapshot_id", "zone_name"]))
async def get_snapshot_clone(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_snapshot_clone(
        arguments['snapshot_id'], arguments['zone_name'], arguments['region'])


@register(_tool(
    "list_snapshot_consistency_groups", "List snapshot consistency groups (snapshots of several volumes "
    "taken at the same moment)",
    {"resource_group_id": _str("Filter by resource group ID (optional)"),
     "name": _str("Filter by name (optional)"),
     "backup_policy_plan_id": _str("Only groups created by this backup policy plan (optional)"),
     "limit": _LIMIT, "start": _START}, []))
async def list_snapshot_consistency_groups(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_snapshot_consistency_groups(
        arguments['region'], arguments.get('resource_group_id'), arguments.get('name'),
        arguments.get('backup_policy_plan_id'), arguments.get('limit'), arguments.get('start'))


@register(_tool(
    "get_snapshot_consistency_group", "Get a snapshot consistency group and its member snapshots",
    {"consistency_group_id": _str("Snapshot consistency group ID")}, ["consistency_group_id"]))
async def get_snapshot_consistency_group(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_snapshot_consistency_group(
        arguments['consistency_group_id'], arguments['region'])


@register(_tool(
    "analyze_orphaned_snapshots",
    "Find manual snapshots that are probably leftovers: orphaned (source volume deleted) and old (older "
    "than min_age_days). Snapshots created by backup policy plans are excluded because the plan manages "
    "their retention. Sizes are logical; billing is incremental. For unattached volumes use "
    "analyze_unused_resources.",
    {"min_age_days": {"type": "integer", "minimum": 0,
                      "description": "Report manual snapshots at least this many days old (default 90)"}}, []))
async def analyze_orphaned_snapshots(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.analyze_orphaned_snapshots(
        arguments['region'], arguments.get('min_age_days', 90))
