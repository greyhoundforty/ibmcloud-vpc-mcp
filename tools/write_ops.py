"""Write operations: instances, tags, floating IPs, security group rules and snapshots (disabled unless VPC_MCP_ALLOW_WRITE is set).

Every tool previews the change and makes none unless `confirm` is true; `dry_run`
forces a preview even when `confirm` is true.
"""

from typing import Any, Awaitable, Callable, Dict, List, Optional

from mcp.types import Tool, ToolAnnotations

from . import prompts
from .registry import ToolContext, register


def _annotations(destructive: bool, idempotent: bool) -> ToolAnnotations:
    return ToolAnnotations(
        read_only_hint=False, destructive_hint=destructive, idempotent_hint=idempotent, open_world_hint=True)


def _schema(properties: Dict[str, Any], required: List[str]) -> Dict[str, Any]:
    """Input schema with the confirm/dry_run safety parameters appended."""
    return {
        "type": "object",
        "properties": {
            **properties,
            "confirm": {
                "type": "boolean",
                "description": "Must be true to make the change; otherwise only a preview is returned (default false)"
            },
            "dry_run": {
                "type": "boolean",
                "description": "If true, only preview the change even when confirm is true (default false)"
            },
        },
        "required": required,
    }


def _instance_schema(**extra_properties: Dict[str, Any]) -> Dict[str, Any]:
    return _schema({
        "instance_id": {"type": "string", "description": "Instance ID"},
        "region": {"type": "string", "description": "Region name"},
        **extra_properties,
    }, ["instance_id", "region"])


async def _gate(arguments: Dict[str, Any], plan: Dict[str, Any],
                execute: Callable[[], Awaitable[Any]], prompt: Optional[bool] = None) -> Dict[str, Any]:
    """Return the plan as a preview unless confirm is true and dry_run is not; otherwise execute it.

    Destructive tools (or `prompt=True`) first need the user's approval, see `prompts.approve`.
    """
    if arguments.get('dry_run') or not arguments.get('confirm'):
        return {**plan, 'executed': False,
                'message': 'No changes made. Call again with confirm=true to execute.'}
    try:
        note = await prompts.approve(plan, prompt)
    except prompts.Declined:
        return {**plan, 'executed': False, 'message': 'The user did not approve. No changes made.'}
    result = await execute()
    return {**plan, 'executed': True, 'result': result, **({'approval': note} if note else {})}


async def _preview_or_run(ctx: ToolContext, arguments: Dict[str, Any], action: str,
                          execute: Callable[[], Awaitable[Any]]) -> Dict[str, Any]:
    instance = await ctx.vpc_manager.get_instance(arguments['instance_id'], arguments['region'])
    plan = {
        'action': action,
        'instance_id': arguments['instance_id'],
        'instance_name': instance.get('name'),
        'instance_status': instance.get('status'),
        'region': arguments['region'],
    }
    return await _gate(arguments, plan, execute)


@register(
    Tool(
        name="start_instance",
        description="Start a stopped instance. Changes resources: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def start_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _preview_or_run(ctx, arguments, 'start', lambda: ctx.vpc_manager.instance_action(
        arguments['instance_id'], arguments['region'], 'start'))


@register(
    Tool(
        name="stop_instance",
        description="Stop a running instance. Interrupts its workload: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(force={
            "type": "boolean",
            "description": "Stop immediately without a graceful shutdown (default false)"
        }),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def stop_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _preview_or_run(ctx, arguments, 'stop', lambda: ctx.vpc_manager.instance_action(
        arguments['instance_id'], arguments['region'], 'stop', bool(arguments.get('force'))))


@register(
    Tool(
        name="reboot_instance",
        description="Reboot an instance. Interrupts its workload: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(force={
            "type": "boolean",
            "description": "Reboot immediately without a graceful shutdown (default false)"
        }),
        annotations=_annotations(destructive=True, idempotent=False),
    )
)
async def reboot_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _preview_or_run(ctx, arguments, 'reboot', lambda: ctx.vpc_manager.instance_action(
        arguments['instance_id'], arguments['region'], 'reboot', bool(arguments.get('force'))))


@register(
    Tool(
        name="delete_instance",
        description="Permanently delete an instance. Irreversible: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    async def execute():
        await ctx.vpc_manager.delete_instance(arguments['instance_id'], arguments['region'])
        return {'deleted': True}
    return await _preview_or_run(ctx, arguments, 'delete', execute)


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------

def _tags_schema() -> Dict[str, Any]:
    return _schema({
        "resource_crn": {
            "type": "string",
            "pattern": "^crn:",
            "description": "CRN of the resource to tag (the 'crn' field returned by get_* tools)"
        },
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
            "description": "User tag names, e.g. 'env:dev'"
        },
    }, ["resource_crn", "tags"])


async def _change_tags(ctx: ToolContext, arguments: Dict[str, Any], action: str, method: str):
    plan = {'action': action, 'resource_crn': arguments['resource_crn'], 'tags': arguments['tags']}
    return await _gate(arguments, plan, lambda: getattr(ctx.vpc_manager, method)(
        arguments['resource_crn'], arguments['tags']))


@register(
    Tool(
        name="attach_tags",
        description="Attach user tags to a resource by CRN. Changes resources: requires confirm=true, otherwise only previews.",
        input_schema=_tags_schema(),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def attach_tags(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _change_tags(ctx, arguments, 'attach_tags', 'attach_tags')


@register(
    Tool(
        name="detach_tags",
        description="Detach user tags from a resource by CRN. Changes resources: requires confirm=true, otherwise only previews.",
        input_schema=_tags_schema(),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def detach_tags(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _change_tags(ctx, arguments, 'detach_tags', 'detach_tags')


# ---------------------------------------------------------------------------
# Floating IPs
# ---------------------------------------------------------------------------

@register(
    Tool(
        name="create_floating_ip",
        description=(
            "Reserve a floating IP, either in a zone or bound to an instance network interface "
            "(give exactly one of zone or target_network_interface_id). Billable: "
            "requires confirm=true, otherwise only previews."
        ),
        input_schema=_schema({
            "region": {"type": "string", "description": "Region name"},
            "zone": {"type": "string", "description": "Zone name, e.g. us-south-1 (unbound floating IP)"},
            "target_network_interface_id": {
                "type": "string",
                "description": "Network interface ID to bind the floating IP to"
            },
            "name": {"type": "string", "description": "Name for the floating IP (optional)"},
            "resource_group_id": {"type": "string", "description": "Resource group ID (optional)"},
        }, ["region"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def create_floating_ip(ctx: ToolContext, arguments: Dict[str, Any]):
    zone = arguments.get('zone')
    nic = arguments.get('target_network_interface_id')
    if bool(zone) == bool(nic):
        raise ValueError("Provide exactly one of zone or target_network_interface_id")
    prototype: Dict[str, Any] = {'zone': {'name': zone}} if zone else {'target': {'id': nic}}
    if arguments.get('name'):
        prototype['name'] = arguments['name']
    if arguments.get('resource_group_id'):
        prototype['resource_group'] = {'id': arguments['resource_group_id']}

    plan = {'action': 'create_floating_ip', 'region': arguments['region'], 'floating_ip': prototype}
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_floating_ip(
        arguments['region'], prototype))


@register(
    Tool(
        name="delete_floating_ip",
        description="Release a floating IP. Irreversible: requires confirm=true, otherwise only previews.",
        input_schema=_schema({
            "floating_ip_id": {"type": "string", "description": "Floating IP ID"},
            "region": {"type": "string", "description": "Region name"},
        }, ["floating_ip_id", "region"]),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_floating_ip(ctx: ToolContext, arguments: Dict[str, Any]):
    fip = await ctx.vpc_manager.get_floating_ip(arguments['floating_ip_id'], arguments['region'])
    plan = {
        'action': 'delete_floating_ip',
        'floating_ip_id': arguments['floating_ip_id'],
        'name': fip.get('name'),
        'address': fip.get('address'),
        'target': (fip.get('target') or {}).get('name'),
        'region': arguments['region'],
    }

    async def execute():
        await ctx.vpc_manager.delete_floating_ip(arguments['floating_ip_id'], arguments['region'])
        return {'deleted': True}
    return await _gate(arguments, plan, execute)


# ---------------------------------------------------------------------------
# Security group rules
# ---------------------------------------------------------------------------

def _rule_prototype(arguments: Dict[str, Any]) -> Dict[str, Any]:
    protocol = arguments['protocol']
    rule: Dict[str, Any] = {'direction': arguments['direction'], 'protocol': protocol}

    ports = [arguments.get('port_min'), arguments.get('port_max')]
    icmp = [arguments.get('icmp_type'), arguments.get('icmp_code')]
    if protocol in ('tcp', 'udp'):
        if any(v is not None for v in icmp):
            raise ValueError("icmp_type and icmp_code only apply to protocol icmp")
        if (ports[0] is None) != (ports[1] is None):
            raise ValueError("port_min and port_max must be given together")
        if ports[0] is not None:
            if ports[0] > ports[1]:
                raise ValueError("port_min must not be greater than port_max")
            rule['port_min'], rule['port_max'] = ports
    elif protocol == 'icmp':
        if any(v is not None for v in ports):
            raise ValueError("port_min and port_max only apply to protocols tcp and udp")
        if icmp[0] is None and icmp[1] is not None:
            raise ValueError("icmp_code requires icmp_type")
        if icmp[0] is not None:
            rule['type'] = icmp[0]
        if icmp[1] is not None:
            rule['code'] = icmp[1]
    elif any(v is not None for v in ports + icmp):
        raise ValueError("Ports and ICMP type/code do not apply to protocol all")

    cidr = arguments.get('remote_cidr')
    remote_sg = arguments.get('remote_security_group_id')
    if cidr and remote_sg:
        raise ValueError("Provide at most one of remote_cidr or remote_security_group_id")
    if cidr:
        rule['remote'] = {'cidr_block': cidr}
    elif remote_sg:
        rule['remote'] = {'id': remote_sg}
    return rule


@register(
    Tool(
        name="create_security_group_rule",
        description=(
            "Add a rule to a security group. Can expose resources: requires confirm=true, "
            "otherwise only previews (the preview warns about rules open to the whole internet)."
        ),
        input_schema=_schema({
            "security_group_id": {"type": "string", "description": "Security group ID"},
            "region": {"type": "string", "description": "Region name"},
            "direction": {"type": "string", "enum": ["inbound", "outbound"], "description": "Traffic direction"},
            "protocol": {"type": "string", "enum": ["all", "icmp", "tcp", "udp"], "description": "Protocol"},
            "port_min": {"type": "integer", "minimum": 1, "maximum": 65535,
                         "description": "First port (tcp/udp; give with port_max, omit for all ports)"},
            "port_max": {"type": "integer", "minimum": 1, "maximum": 65535,
                         "description": "Last port (tcp/udp; give with port_min)"},
            "icmp_type": {"type": "integer", "minimum": 0, "maximum": 254, "description": "ICMP type (icmp only)"},
            "icmp_code": {"type": "integer", "minimum": 0, "maximum": 255,
                          "description": "ICMP code (icmp only; requires icmp_type)"},
            "remote_cidr": {"type": "string", "description": "Source/destination CIDR block, e.g. 10.0.0.0/8 (optional)"},
            "remote_security_group_id": {
                "type": "string",
                "description": "Source/destination security group ID (optional; not with remote_cidr)"
            },
        }, ["security_group_id", "region", "direction", "protocol"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def create_security_group_rule(ctx: ToolContext, arguments: Dict[str, Any]):
    rule = _rule_prototype(arguments)
    plan: Dict[str, Any] = {
        'action': 'create_security_group_rule',
        'security_group_id': arguments['security_group_id'],
        'region': arguments['region'],
        'rule': rule,
    }
    if rule['direction'] == 'inbound' and rule.get('remote', {}).get('cidr_block') in ('0.0.0.0/0', '::/0'):
        plan['warning'] = 'This inbound rule is open to the entire internet.'
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_security_group_rule(
        arguments['security_group_id'], arguments['region'], rule))


@register(
    Tool(
        name="delete_security_group_rule",
        description="Delete a security group rule. Can break connectivity: requires confirm=true, otherwise only previews.",
        input_schema=_schema({
            "security_group_id": {"type": "string", "description": "Security group ID"},
            "rule_id": {"type": "string", "description": "Rule ID"},
            "region": {"type": "string", "description": "Region name"},
        }, ["security_group_id", "rule_id", "region"]),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_security_group_rule(ctx: ToolContext, arguments: Dict[str, Any]):
    rule = await ctx.vpc_manager.get_security_group_rule(
        arguments['security_group_id'], arguments['rule_id'], arguments['region'])
    plan = {
        'action': 'delete_security_group_rule',
        'security_group_id': arguments['security_group_id'],
        'rule_id': arguments['rule_id'],
        'rule': {k: rule[k] for k in ('direction', 'protocol', 'port_min', 'port_max', 'type', 'code',
                                      'remote', 'local') if k in rule},
        'region': arguments['region'],
    }

    async def execute():
        await ctx.vpc_manager.delete_security_group_rule(
            arguments['security_group_id'], arguments['rule_id'], arguments['region'])
        return {'deleted': True}
    return await _gate(arguments, plan, execute)


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------

_USER_TAGS = {
    "type": "array",
    "items": {"type": "string"},
    "description": "User tags, e.g. 'backup:daily' (optional)"
}


@register(
    Tool(
        name="create_snapshot",
        description=(
            "Create a snapshot of a block volume, optionally cloning it into other zones. Billable: "
            "requires confirm=true, otherwise only previews."
        ),
        input_schema=_schema({
            "volume_id": {"type": "string", "description": "Source volume ID"},
            "region": {"type": "string", "description": "Region name"},
            "name": {"type": "string", "description": "Snapshot name (optional)"},
            "user_tags": _USER_TAGS,
            "clone_zones": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Zones to clone the snapshot into, e.g. ['us-south-2'] (optional)"
            },
            "resource_group_id": {"type": "string", "description": "Resource group ID (optional)"},
        }, ["volume_id", "region"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def create_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    volume = await ctx.vpc_manager.get_volume(arguments['volume_id'], arguments['region'])
    prototype: Dict[str, Any] = {'source_volume': {'id': arguments['volume_id']}}
    if arguments.get('name'):
        prototype['name'] = arguments['name']
    if arguments.get('user_tags'):
        prototype['user_tags'] = arguments['user_tags']
    if arguments.get('clone_zones'):
        prototype['clones'] = [{'zone': {'name': zone}} for zone in arguments['clone_zones']]
    if arguments.get('resource_group_id'):
        prototype['resource_group'] = {'id': arguments['resource_group_id']}

    plan = {
        'action': 'create_snapshot',
        'volume_name': volume.get('name'),
        'volume_capacity_gb': volume.get('capacity'),
        'volume_attachment_state': volume.get('attachment_state'),
        'region': arguments['region'],
        'snapshot': prototype,
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_snapshot(arguments['region'], prototype))


@register(
    Tool(
        name="update_snapshot",
        description=(
            "Rename a snapshot and/or replace its user tags (the given tags replace all existing user tags). "
            "Requires confirm=true, otherwise only previews the before and after."
        ),
        input_schema=_schema({
            "snapshot_id": {"type": "string", "description": "Snapshot ID"},
            "region": {"type": "string", "description": "Region name"},
            "name": {"type": "string", "description": "New snapshot name (optional)"},
            "user_tags": {**_USER_TAGS, "description": "New complete list of user tags (optional; [] removes all)"},
        }, ["snapshot_id", "region"]),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def update_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    patch = {k: arguments[k] for k in ('name', 'user_tags') if arguments.get(k) is not None}
    if not patch:
        raise ValueError("Provide name and/or user_tags to change")
    snapshot = await ctx.vpc_manager.get_snapshot(arguments['snapshot_id'], arguments['region'])
    plan = {
        'action': 'update_snapshot',
        'snapshot_id': arguments['snapshot_id'],
        'region': arguments['region'],
        'current': {k: snapshot.get(k, []) if k == 'user_tags' else snapshot.get(k) for k in patch},
        'new': patch,
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.update_snapshot(
        arguments['snapshot_id'], arguments['region'], patch))


@register(
    Tool(
        name="delete_snapshot",
        description=(
            "Permanently delete a snapshot. Irreversible: requires confirm=true, otherwise only previews "
            "(the preview warns when the source volume no longer exists)."
        ),
        input_schema=_schema({
            "snapshot_id": {"type": "string", "description": "Snapshot ID"},
            "region": {"type": "string", "description": "Region name"},
        }, ["snapshot_id", "region"]),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    snapshot = await ctx.vpc_manager.get_snapshot(arguments['snapshot_id'], arguments['region'])
    source = snapshot.get('source_volume') or {}
    plan: Dict[str, Any] = {
        'action': 'delete_snapshot',
        'snapshot_id': arguments['snapshot_id'],
        'name': snapshot.get('name'),
        'size_gb': snapshot.get('size'),
        'created_at': snapshot.get('created_at'),
        'source_volume': source.get('name'),
        'clone_zones': [c.get('zone', {}).get('name') for c in snapshot.get('clones') or []],
        'region': arguments['region'],
    }
    if source.get('deleted'):
        plan['warning'] = 'The source volume has been deleted: this may be the only remaining copy of its data.'

    async def execute():
        await ctx.vpc_manager.delete_snapshot(arguments['snapshot_id'], arguments['region'])
        return {'deleted': True}
    return await _gate(arguments, plan, execute)


def _clone_schema() -> Dict[str, Any]:
    return _schema({
        "snapshot_id": {"type": "string", "description": "Snapshot ID"},
        "zone_name": {"type": "string", "description": "Zone name, e.g. us-south-2"},
        "region": {"type": "string", "description": "Region name"},
    }, ["snapshot_id", "zone_name", "region"])


async def _clone_plan(ctx: ToolContext, arguments: Dict[str, Any], action: str) -> Dict[str, Any]:
    snapshot = await ctx.vpc_manager.get_snapshot(arguments['snapshot_id'], arguments['region'])
    return {
        'action': action,
        'snapshot_id': arguments['snapshot_id'],
        'snapshot_name': snapshot.get('name'),
        'zone': arguments['zone_name'],
        'existing_clone_zones': [c.get('zone', {}).get('name') for c in snapshot.get('clones') or []],
        'region': arguments['region'],
    }


@register(
    Tool(
        name="create_snapshot_clone",
        description=(
            "Clone a snapshot into a zone so volumes can be restored there quickly. Billable: "
            "requires confirm=true, otherwise only previews."
        ),
        input_schema=_clone_schema(),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def create_snapshot_clone(ctx: ToolContext, arguments: Dict[str, Any]):
    plan = await _clone_plan(ctx, arguments, 'create_snapshot_clone')
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_snapshot_clone(
        arguments['snapshot_id'], arguments['zone_name'], arguments['region']))


@register(
    Tool(
        name="delete_snapshot_clone",
        description=(
            "Delete the clone of a snapshot in a zone (the snapshot itself is kept). "
            "Requires confirm=true, otherwise only previews."
        ),
        input_schema=_clone_schema(),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_snapshot_clone(ctx: ToolContext, arguments: Dict[str, Any]):
    plan = await _clone_plan(ctx, arguments, 'delete_snapshot_clone')

    async def execute():
        await ctx.vpc_manager.delete_snapshot_clone(
            arguments['snapshot_id'], arguments['zone_name'], arguments['region'])
        return {'deleted': True}
    return await _gate(arguments, plan, execute)


@register(
    Tool(
        name="create_volume_from_snapshot",
        description=(
            "Restore a snapshot into a new block volume. The original volume is not touched. Billable: "
            "requires confirm=true, otherwise only previews."
        ),
        input_schema=_schema({
            "snapshot_id": {"type": "string", "description": "Snapshot ID to restore from"},
            "region": {"type": "string", "description": "Region name"},
            "zone": {"type": "string", "description": "Zone for the new volume, e.g. us-south-1"},
            "name": {"type": "string", "description": "Name for the new volume (optional)"},
            "profile": {"type": "string", "description": "Volume profile (default general-purpose)"},
            "capacity": {
                "type": "integer",
                "minimum": 1,
                "description": "Capacity in GB (optional; must be at least the snapshot's minimum capacity)"
            },
            "user_tags": _USER_TAGS,
            "resource_group_id": {"type": "string", "description": "Resource group ID (optional)"},
            "encryption_key_crn": {
                "type": "string",
                "description": "CRN of a root key to encrypt the new volume with (optional)"
            },
        }, ["snapshot_id", "region", "zone"]),
        annotations=_annotations(destructive=False, idempotent=False),
    )
)
async def create_volume_from_snapshot(ctx: ToolContext, arguments: Dict[str, Any]):
    snapshot = await ctx.vpc_manager.get_snapshot(arguments['snapshot_id'], arguments['region'])
    prototype: Dict[str, Any] = {
        'profile': {'name': arguments.get('profile') or 'general-purpose'},
        'zone': {'name': arguments['zone']},
        'source_snapshot': {'id': arguments['snapshot_id']},
    }
    minimum = snapshot.get('minimum_capacity')
    if arguments.get('capacity') is not None:
        if minimum is not None and arguments['capacity'] < minimum:
            raise ValueError(f"capacity must be at least the snapshot's minimum capacity ({minimum} GB)")
        prototype['capacity'] = arguments['capacity']
    if arguments.get('name'):
        prototype['name'] = arguments['name']
    if arguments.get('user_tags'):
        prototype['user_tags'] = arguments['user_tags']
    if arguments.get('resource_group_id'):
        prototype['resource_group'] = {'id': arguments['resource_group_id']}
    if arguments.get('encryption_key_crn'):
        prototype['encryption_key'] = {'crn': arguments['encryption_key_crn']}

    plan = {
        'action': 'create_volume_from_snapshot',
        'snapshot_name': snapshot.get('name'),
        'snapshot_minimum_capacity_gb': minimum,
        'snapshot_encryption': snapshot.get('encryption'),
        'region': arguments['region'],
        'volume': prototype,
    }
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_volume(arguments['region'], prototype))
