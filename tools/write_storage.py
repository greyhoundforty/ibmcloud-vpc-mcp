"""Write operations on block volumes, volume attachments and file shares (disabled unless VPC_MCP_ALLOW_WRITE is set).

Every tool previews the change and makes none unless `confirm` is true; `dry_run` forces a preview.
Guards use the volume and share state returned by the API, so a change the API would reject
(for example expanding a volume in a state that cannot be resized) fails before any request is made.
"""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register
from .write_ops import _USER_TAGS, _annotations, _gate, _schema

_REGION = {"type": "string", "description": "Region name"}


def _zone(resource: Dict[str, Any]) -> Any:
    return (resource.get('zone') or {}).get('name')


# ---------------------------------------------------------------------------
# Block volumes
# ---------------------------------------------------------------------------

@register(
    Tool(
        name="expand_volume",
        description=(
            "Increase the capacity of a block volume. Capacity can never be reduced afterwards, and an "
            "attached volume's file system must be grown from inside the instance. Requires confirm=true, "
            "otherwise only previews."
        ),
        input_schema=_schema({
            "volume_id": {"type": "string", "description": "Volume ID"},
            "region": _REGION,
            "capacity": {"type": "integer", "minimum": 1, "description": "New capacity in GB (must exceed the current capacity)"},
        }, ["volume_id", "region", "capacity"]),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def expand_volume(ctx: ToolContext, arguments: Dict[str, Any]):
    volume = await ctx.vpc_manager.get_volume(arguments['volume_id'], arguments['region'])
    current, new = volume.get('capacity'), arguments['capacity']
    if current is not None and new <= current:
        raise ValueError(f"capacity must be greater than the current capacity ({current} GB); volumes cannot shrink")
    state = volume.get('attachment_state')
    allowed = volume.get('adjustable_capacity_states', [])
    if state not in allowed:
        raise ValueError(
            f"The capacity of this volume cannot be changed while it is '{state}' "
            f"(adjustable_capacity_states: {allowed})")

    plan = {
        'action': 'expand_volume',
        'volume_id': arguments['volume_id'],
        'volume_name': volume.get('name'),
        'attachment_state': state,
        'current_capacity_gb': current,
        'new_capacity_gb': new,
        'region': arguments['region'],
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.update_volume(
        arguments['volume_id'], arguments['region'], {'capacity': new}))


@register(
    Tool(
        name="update_volume_performance",
        description=(
            "Change a block volume's IOPS and/or profile. IOPS can only be changed in the volume's "
            "adjustable_iops_states. Requires confirm=true, otherwise only previews the before and after."
        ),
        input_schema=_schema({
            "volume_id": {"type": "string", "description": "Volume ID"},
            "region": _REGION,
            "iops": {"type": "integer", "minimum": 1, "description": "New maximum IOPS (optional)"},
            "profile": {
                "type": "string",
                "description": "New volume profile name (optional; must be in the same family as the current profile)"
            },
        }, ["volume_id", "region"]),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def update_volume_performance(ctx: ToolContext, arguments: Dict[str, Any]):
    if arguments.get('iops') is None and not arguments.get('profile'):
        raise ValueError("Provide iops and/or profile to change")
    volume = await ctx.vpc_manager.get_volume(arguments['volume_id'], arguments['region'])
    state = volume.get('attachment_state')
    allowed = volume.get('adjustable_iops_states', [])
    if arguments.get('iops') is not None and state not in allowed:
        raise ValueError(
            f"The IOPS of this volume cannot be changed while it is '{state}' (adjustable_iops_states: {allowed})")

    patch: Dict[str, Any] = {}
    current: Dict[str, Any] = {}
    if arguments.get('iops') is not None:
        patch['iops'], current['iops'] = arguments['iops'], volume.get('iops')
    if arguments.get('profile'):
        patch['profile'] = {'name': arguments['profile']}
        current['profile'] = (volume.get('profile') or {}).get('name')

    plan = {
        'action': 'update_volume_performance',
        'volume_id': arguments['volume_id'],
        'volume_name': volume.get('name'),
        'attachment_state': state,
        'current': current,
        'new': {k: (v['name'] if k == 'profile' else v) for k, v in patch.items()},
        'region': arguments['region'],
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.update_volume(
        arguments['volume_id'], arguments['region'], patch))


# ---------------------------------------------------------------------------
# Volume attachments
# ---------------------------------------------------------------------------

@register(
    Tool(
        name="attach_volume",
        description=(
            "Attach an existing block volume to an instance. The volume must be in the instance's zone. "
            "Requires confirm=true, otherwise only previews."
        ),
        input_schema=_schema({
            "instance_id": {"type": "string", "description": "Instance ID"},
            "volume_id": {"type": "string", "description": "Volume ID"},
            "region": _REGION,
            "name": {"type": "string", "description": "Name for the attachment (optional)"},
            "delete_volume_on_instance_delete": {
                "type": "boolean",
                "description": "Delete the volume when the instance is deleted (default false)"
            },
        }, ["instance_id", "volume_id", "region"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def attach_volume(ctx: ToolContext, arguments: Dict[str, Any]):
    instance = await ctx.vpc_manager.get_instance(arguments['instance_id'], arguments['region'])
    volume = await ctx.vpc_manager.get_volume(arguments['volume_id'], arguments['region'])
    if _zone(instance) != _zone(volume):
        raise ValueError(
            f"The volume is in zone {_zone(volume)} but the instance is in zone {_zone(instance)}; "
            "a volume can only be attached to an instance in the same zone")

    plan: Dict[str, Any] = {
        'action': 'attach_volume',
        'instance_name': instance.get('name'),
        'instance_status': instance.get('status'),
        'volume_id': arguments['volume_id'],
        'volume_name': volume.get('name'),
        'volume_capacity_gb': volume.get('capacity'),
        'volume_attachment_state': volume.get('attachment_state'),
        'delete_volume_on_instance_delete': bool(arguments.get('delete_volume_on_instance_delete')),
        'region': arguments['region'],
    }
    if volume.get('attachment_state') == 'attached':
        plan['warning'] = 'This volume is already attached to an instance.'
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_instance_volume_attachment(
        arguments['instance_id'], arguments['region'], arguments['volume_id'],
        arguments.get('name'), arguments.get('delete_volume_on_instance_delete')))


@register(
    Tool(
        name="detach_volume",
        description=(
            "Detach a data volume from an instance (the volume and its data are kept). Boot volumes cannot "
            "be detached. Unmount the volume inside the instance first. Requires confirm=true, otherwise "
            "only previews."
        ),
        input_schema=_schema({
            "instance_id": {"type": "string", "description": "Instance ID"},
            "volume_attachment_id": {
                "type": "string",
                "description": "Volume attachment ID (from list_instance_volume_attachments)"
            },
            "region": _REGION,
        }, ["instance_id", "volume_attachment_id", "region"]),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def detach_volume(ctx: ToolContext, arguments: Dict[str, Any]):
    attachment = await ctx.vpc_manager.get_instance_volume_attachment(
        arguments['instance_id'], arguments['volume_attachment_id'], arguments['region'])
    if attachment.get('type') == 'boot':
        raise ValueError("This is the instance's boot volume attachment; boot volumes cannot be detached")
    instance = await ctx.vpc_manager.get_instance(arguments['instance_id'], arguments['region'])

    plan: Dict[str, Any] = {
        'action': 'detach_volume',
        'instance_name': instance.get('name'),
        'instance_status': instance.get('status'),
        'volume_attachment_id': arguments['volume_attachment_id'],
        'volume': (attachment.get('volume') or {}).get('name'),
        'device': (attachment.get('device') or {}).get('id'),
        'region': arguments['region'],
    }
    if instance.get('status') == 'running':
        plan['warning'] = 'The instance is running: unmount the volume inside it first to avoid data loss.'

    async def execute():
        await ctx.vpc_manager.delete_instance_volume_attachment(
            arguments['instance_id'], arguments['volume_attachment_id'], arguments['region'])
        return {'detached': True}
    return await _gate(arguments, plan, execute)


# ---------------------------------------------------------------------------
# File shares
# ---------------------------------------------------------------------------

@register(
    Tool(
        name="create_share_mount_target",
        description=(
            "Create a mount target so clients can mount a file share. The share's access control mode "
            "decides what is needed: 'vpc' shares take vpc_id, 'security_group' shares take subnet_id "
            "(and optionally security_group_ids). Requires confirm=true, otherwise only previews."
        ),
        input_schema=_schema({
            "share_id": {"type": "string", "description": "File share ID"},
            "region": _REGION,
            "name": {"type": "string", "description": "Mount target name (optional)"},
            "vpc_id": {"type": "string", "description": "VPC whose clients get access (vpc access mode)"},
            "subnet_id": {
                "type": "string",
                "description": "Subnet for the mount target's virtual network interface (security_group access mode)"
            },
            "security_group_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Security groups controlling access (security_group access mode; optional)"
            },
            "transit_encryption": {
                "type": "string",
                "enum": ["none", "user_managed"],
                "description": "Transit encryption mode (optional; must be allowed by the share)"
            },
        }, ["share_id", "region"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def create_share_mount_target(ctx: ToolContext, arguments: Dict[str, Any]):
    share = await ctx.vpc_manager.get_share(arguments['share_id'], arguments['region'])
    mode = share.get('access_control_mode')
    prototype: Dict[str, Any] = {}
    if mode == 'vpc':
        if not arguments.get('vpc_id'):
            raise ValueError("This share uses the 'vpc' access control mode: provide vpc_id")
        if arguments.get('subnet_id') or arguments.get('security_group_ids'):
            raise ValueError("subnet_id and security_group_ids only apply to shares in 'security_group' access mode")
        prototype['vpc'] = {'id': arguments['vpc_id']}
    else:
        if not arguments.get('subnet_id'):
            raise ValueError(f"This share uses the '{mode}' access control mode: provide subnet_id")
        if arguments.get('vpc_id'):
            raise ValueError("vpc_id only applies to shares in 'vpc' access mode")
        vni: Dict[str, Any] = {'subnet': {'id': arguments['subnet_id']}}
        if arguments.get('security_group_ids'):
            vni['security_groups'] = [{'id': sg} for sg in arguments['security_group_ids']]
        prototype['virtual_network_interface'] = vni
    if arguments.get('name'):
        prototype['name'] = arguments['name']
    encryption = arguments.get('transit_encryption')
    if encryption:
        allowed = share.get('allowed_transit_encryption_modes')
        if allowed is not None and encryption not in allowed:
            raise ValueError(f"transit_encryption '{encryption}' is not allowed for this share (allowed: {allowed})")
        prototype['transit_encryption'] = encryption

    plan = {
        'action': 'create_share_mount_target',
        'share_name': share.get('name'),
        'access_control_mode': mode,
        'region': arguments['region'],
        'mount_target': prototype,
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_share_mount_target(
        arguments['share_id'], arguments['region'], prototype))


@register(
    Tool(
        name="delete_share_mount_target",
        description=(
            "Delete a mount target of a file share. Clients that mounted the share through it lose access; "
            "the share and its data are kept. Requires confirm=true, otherwise only previews."
        ),
        input_schema=_schema({
            "share_id": {"type": "string", "description": "File share ID"},
            "mount_target_id": {"type": "string", "description": "Mount target ID"},
            "region": _REGION,
        }, ["share_id", "mount_target_id", "region"]),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_share_mount_target(ctx: ToolContext, arguments: Dict[str, Any]):
    target = await ctx.vpc_manager.get_share_mount_target(
        arguments['share_id'], arguments['mount_target_id'], arguments['region'])
    plan = {
        'action': 'delete_share_mount_target',
        'share_id': arguments['share_id'],
        'mount_target_id': arguments['mount_target_id'],
        'name': target.get('name'),
        'mount_path': target.get('mount_path'),
        'access_control_mode': target.get('access_control_mode'),
        'region': arguments['region'],
    }

    async def execute():
        await ctx.vpc_manager.delete_share_mount_target(
            arguments['share_id'], arguments['mount_target_id'], arguments['region'])
        return {'deleted': True}
    return await _gate(arguments, plan, execute)


@register(
    Tool(
        name="create_share_snapshot",
        description=(
            "Create a point-in-time snapshot of a file share. Billable: requires confirm=true, "
            "otherwise only previews."
        ),
        input_schema=_schema({
            "share_id": {"type": "string", "description": "File share ID"},
            "region": _REGION,
            "name": {"type": "string", "description": "Snapshot name (optional)"},
            "user_tags": _USER_TAGS,
        }, ["share_id", "region"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def create_share_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    share = await ctx.vpc_manager.get_share(arguments['share_id'], arguments['region'])
    plan = {
        'action': 'create_share_snapshot',
        'share_id': arguments['share_id'],
        'share_name': share.get('name'),
        'share_size_gb': share.get('size'),
        'existing_snapshot_count': share.get('snapshot_count'),
        'snapshot': {k: arguments[k] for k in ('name', 'user_tags') if arguments.get(k)},
        'region': arguments['region'],
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_share_snapshot(
        arguments['share_id'], arguments['region'], arguments.get('name'), arguments.get('user_tags')))


@register(
    Tool(
        name="delete_share_snapshot",
        description="Permanently delete a file share snapshot. Irreversible: requires confirm=true, otherwise only previews.",
        input_schema=_schema({
            "share_id": {"type": "string", "description": "File share ID"},
            "snapshot_id": {"type": "string", "description": "Share snapshot ID"},
            "region": _REGION,
        }, ["share_id", "snapshot_id", "region"]),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_share_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    snapshot = await ctx.vpc_manager.get_share_snapshot(
        arguments['share_id'], arguments['snapshot_id'], arguments['region'])
    plan = {
        'action': 'delete_share_snapshot',
        'share_id': arguments['share_id'],
        'snapshot_id': arguments['snapshot_id'],
        'name': snapshot.get('name'),
        'size_gb': snapshot.get('size'),
        'created_at': snapshot.get('created_at'),
        'region': arguments['region'],
    }

    async def execute():
        await ctx.vpc_manager.delete_share_snapshot(
            arguments['share_id'], arguments['snapshot_id'], arguments['region'])
        return {'deleted': True}
    return await _gate(arguments, plan, execute)
