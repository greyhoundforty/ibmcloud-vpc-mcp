"""Create, update and delete site-to-site VPN resources (disabled unless VPC_MCP_ALLOW_WRITE is set).

Every tool previews the request and makes none unless `confirm` is true; `dry_run` forces a
preview. Deletes, and updates that can drop a live tunnel, also prompt the user. Pre-shared
keys are masked on the way out by the registry, see `redact`.
"""

from typing import Any, Dict, List, Optional

from mcp.types import Tool

from .registry import ToolContext, register
from .write_ops import _annotations, _gate, _schema

_REGION = {"type": "string", "description": "Region name"}
_GATEWAY = {"type": "string", "description": "VPN gateway ID"}
_CONNECTION = {"type": "string", "description": "VPN gateway connection ID"}
_NAME = {"type": "string", "description": "Name (optional)"}
_RESOURCE_GROUP = {"type": "string", "description": "Resource group ID (optional)"}

_DH_GROUPS = [14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 31]
_HASHES = ["sha256", "sha384", "sha512"]
_CIPHERS = ["aes128", "aes192", "aes256"]
_IPSEC_CIPHERS = _CIPHERS + [f"{c}gcm16" for c in _CIPHERS]

_CREATE = _annotations(destructive=False, idempotent=False)
_UPDATE = _annotations(destructive=False, idempotent=True)
_DESTRUCTIVE = _annotations(destructive=True, idempotent=True)

_CONFIRM = "Requires confirm=true, otherwise only previews."


def _given(arguments: Dict[str, Any], *names: str) -> Dict[str, Any]:
    return {n: arguments[n] for n in names if arguments.get(n) is not None}


def _require_change(patch: Dict[str, Any]) -> None:
    if not patch:
        raise ValueError("Provide something to change")


async def _delete(arguments: Dict[str, Any], plan: Dict[str, Any], call) -> Dict[str, Any]:
    async def execute():
        await call()
        return {'deleted': True}
    return await _gate(arguments, plan, execute)


# ---------------------------------------------------------------------------
# Gateways
# ---------------------------------------------------------------------------

@register(Tool(
    name="create_vpn_gateway",
    description=f"Create a site-to-site VPN gateway in a subnet. Billable. {_CONFIRM}",
    input_schema=_schema({
        "region": _REGION,
        "subnet_id": {"type": "string", "description": "Subnet ID for the gateway"},
        "mode": {"type": "string", "enum": ["route", "policy"], "description": "Gateway mode (cannot be changed later)"},
        "name": _NAME,
        "resource_group_id": _RESOURCE_GROUP,
    }, ["region", "subnet_id", "mode"]),
    annotations=_CREATE,
))
async def create_vpn_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    prototype: Dict[str, Any] = {
        'subnet': {'id': arguments['subnet_id']}, 'mode': arguments['mode'], **_given(arguments, 'name')}
    if arguments.get('resource_group_id'):
        prototype['resource_group'] = {'id': arguments['resource_group_id']}
    plan = {'action': 'create_vpn_gateway', 'region': arguments['region'], 'vpn_gateway': prototype}
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_vpn_gateway(arguments['region'], prototype))


@register(Tool(
    name="update_vpn_gateway",
    description=f"Rename a VPN gateway (the only property that can change). {_CONFIRM}",
    input_schema=_schema(
        {"region": _REGION, "vpn_gateway_id": _GATEWAY, "name": {"type": "string", "description": "New name"}},
        ["region", "vpn_gateway_id", "name"]),
    annotations=_UPDATE,
))
async def update_vpn_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    gateway = await ctx.vpc_manager.get_vpn_gateway(arguments['vpn_gateway_id'], arguments['region'])
    plan = {'action': 'update_vpn_gateway', 'vpn_gateway_id': arguments['vpn_gateway_id'],
            'region': arguments['region'], 'current': {'name': gateway.get('name')},
            'new': {'name': arguments['name']}}
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.update_vpn_gateway(
        arguments['vpn_gateway_id'], arguments['region'], {'name': arguments['name']}))


@register(Tool(
    name="delete_vpn_gateway",
    description=f"Permanently delete a VPN gateway. Its tunnels stop carrying traffic. {_CONFIRM}",
    input_schema=_schema({"region": _REGION, "vpn_gateway_id": _GATEWAY}, ["region", "vpn_gateway_id"]),
    annotations=_DESTRUCTIVE,
))
async def delete_vpn_gateway(ctx: ToolContext, arguments: Dict[str, Any]):
    gateway_id, region = arguments['vpn_gateway_id'], arguments['region']
    gateway = await ctx.vpc_manager.get_vpn_gateway(gateway_id, region)
    listing = await ctx.vpc_manager.list_vpn_gateway_connections(gateway_id, region)
    plan = {
        'action': 'delete_vpn_gateway', 'vpn_gateway_id': gateway_id, 'name': gateway.get('name'), 'region': region,
        'connections': [{'id': c.get('id'), 'name': c.get('name')} for c in listing.get('connections', [])],
    }
    return await _delete(arguments, plan, lambda: ctx.vpc_manager.delete_vpn_gateway(gateway_id, region))


# ---------------------------------------------------------------------------
# Connections
# ---------------------------------------------------------------------------

_CIDRS = {"type": "array", "items": {"type": "string"}, "minItems": 1}

_CONNECTION_SETTINGS: Dict[str, Any] = {
    "peer_address": {"type": "string", "description": "Peer gateway IP address (not with peer_fqdn)"},
    "peer_fqdn": {"type": "string", "description": "Peer gateway FQDN (not with peer_address)"},
    "psk": {"type": "string", "description": "Pre-shared key (masked in all output)"},
    "name": _NAME,
    "admin_state_up": {"type": "boolean", "description": "false shuts the connection down"},
    "establish_mode": {"type": "string", "enum": ["bidirectional", "peer_only"], "description": "Who may start IKE"},
    "ike_policy_id": {"type": "string", "description": "IKE policy ID (optional; negotiated when omitted)"},
    "ipsec_policy_id": {"type": "string", "description": "IPsec policy ID (optional; negotiated when omitted)"},
    "dpd_action": {"type": "string", "enum": ["clear", "hold", "none", "restart"],
                   "description": "Dead peer detection action"},
    "dpd_interval": {"type": "integer", "minimum": 1, "description": "Dead peer detection interval (seconds)"},
    "dpd_timeout": {"type": "integer", "minimum": 2, "description": "Dead peer detection timeout (seconds)"},
    "distribute_traffic": {"type": "boolean", "description": "Spread traffic over both tunnels (route mode only)"},
}


def _peer(arguments: Dict[str, Any]) -> Dict[str, Any]:
    peer = {key: arguments[f'peer_{key}'] for key in ('address', 'fqdn') if arguments.get(f'peer_{key}')}
    if len(peer) > 1:
        raise ValueError("Provide exactly one of peer_address or peer_fqdn")
    return peer


def _connection_body(arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Fields shared by the connection prototype and patch."""
    body = _given(arguments, 'psk', 'name', 'admin_state_up', 'establish_mode', 'distribute_traffic')
    for argument, key in (('ike_policy_id', 'ike_policy'), ('ipsec_policy_id', 'ipsec_policy')):
        if arguments.get(argument):
            body[key] = {'id': arguments[argument]}
    dpd = {k: arguments[f'dpd_{k}'] for k in ('action', 'interval', 'timeout') if arguments.get(f'dpd_{k}') is not None}
    if dpd:
        body['dead_peer_detection'] = dpd
    peer = _peer(arguments)
    if peer:
        body['peer'] = peer
    return body


async def _gateway_mode(ctx: ToolContext, arguments: Dict[str, Any]) -> Optional[str]:
    gateway = await ctx.vpc_manager.get_vpn_gateway(arguments['vpn_gateway_id'], arguments['region'])
    return gateway.get('mode')


def _check_dpd(dpd: Dict[str, Any]) -> None:
    interval, timeout = dpd.get('interval'), dpd.get('timeout')
    if interval is not None and timeout is not None and timeout < interval:
        raise ValueError(f"dpd_timeout ({timeout}) must be at least dpd_interval ({interval})")


def _check_distribute_traffic(arguments: Dict[str, Any], mode: Optional[str]) -> None:
    if mode != 'route' and arguments.get('distribute_traffic') is not None:
        raise ValueError("distribute_traffic only applies to route-mode gateways")


@register(Tool(
    name="create_vpn_gateway_connection",
    description=(
        "Create a connection from a VPN gateway to a peer. Policy-mode gateways need local_cidrs and "
        f"peer_cidrs; route-mode gateways take neither. {_CONFIRM}"
    ),
    input_schema=_schema({
        "region": _REGION,
        "vpn_gateway_id": _GATEWAY,
        **_CONNECTION_SETTINGS,
        "local_cidrs": {**_CIDRS, "description": "VPC-side CIDRs (policy mode only)"},
        "peer_cidrs": {**_CIDRS, "description": "Peer-side CIDRs (policy mode only)"},
        "routing_protocol": {"type": "string", "enum": ["none"], "description": "Route mode only"},
    }, ["region", "vpn_gateway_id", "psk"]),
    annotations=_CREATE,
))
async def create_vpn_gateway_connection(ctx: ToolContext, arguments: Dict[str, Any]):
    if not _peer(arguments):
        raise ValueError("Provide exactly one of peer_address or peer_fqdn")
    mode = await _gateway_mode(ctx, arguments)
    local: Optional[List[str]] = arguments.get('local_cidrs')
    remote: Optional[List[str]] = arguments.get('peer_cidrs')
    _check_distribute_traffic(arguments, mode)
    prototype = _connection_body(arguments)
    _check_dpd(prototype.get('dead_peer_detection', {}))
    if mode == 'policy':
        if not (local and remote):
            raise ValueError("Policy-mode gateways need both local_cidrs and peer_cidrs")
        if arguments.get('routing_protocol'):
            raise ValueError("routing_protocol only applies to route-mode gateways")
        prototype['local'] = {'cidrs': local}
        prototype['peer']['cidrs'] = remote
    else:
        if local or remote:
            raise ValueError("local_cidrs and peer_cidrs only apply to policy-mode gateways")
        prototype.update(_given(arguments, 'routing_protocol'))

    plan = {'action': 'create_vpn_gateway_connection', 'vpn_gateway_id': arguments['vpn_gateway_id'],
            'gateway_mode': mode, 'region': arguments['region'], 'connection': prototype}
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_vpn_gateway_connection(
        arguments['vpn_gateway_id'], arguments['region'], prototype))


def _drops_tunnel(patch: Dict[str, Any]) -> bool:
    return patch.get('admin_state_up') is False or any(
        k in patch for k in ('peer', 'psk', 'ike_policy', 'ipsec_policy'))


@register(Tool(
    name="update_vpn_gateway_connection",
    description=(
        "Change a VPN gateway connection. Disabling it, or changing the peer, key or policies, can drop the "
        f"tunnel and asks the user first. {_CONFIRM}"
    ),
    input_schema=_schema(
        {"region": _REGION, "vpn_gateway_id": _GATEWAY, "connection_id": _CONNECTION, **_CONNECTION_SETTINGS},
        ["region", "vpn_gateway_id", "connection_id"]),
    annotations=_DESTRUCTIVE,
))
async def update_vpn_gateway_connection(ctx: ToolContext, arguments: Dict[str, Any]):
    patch = _connection_body(arguments)
    _require_change(patch)
    _check_distribute_traffic(arguments, await _gateway_mode(ctx, arguments))
    current = await ctx.vpc_manager.get_vpn_gateway_connection(
        arguments['vpn_gateway_id'], arguments['connection_id'], arguments['region'])
    if 'dead_peer_detection' in patch:
        _check_dpd({**(current.get('dead_peer_detection') or {}), **patch['dead_peer_detection']})
    plan = {'action': 'update_vpn_gateway_connection', 'vpn_gateway_id': arguments['vpn_gateway_id'],
            'connection_id': arguments['connection_id'], 'name': current.get('name'), 'region': arguments['region'],
            'current': {k: current.get(k) for k in patch}, 'new': patch}
    return await _gate(arguments, plan, lambda: ctx.vpc_manager.update_vpn_gateway_connection(
        arguments['vpn_gateway_id'], arguments['connection_id'], arguments['region'], patch),
        prompt=_drops_tunnel(patch))


@register(Tool(
    name="delete_vpn_gateway_connection",
    description=f"Permanently delete a VPN gateway connection. Its tunnel stops carrying traffic. {_CONFIRM}",
    input_schema=_schema(
        {"region": _REGION, "vpn_gateway_id": _GATEWAY, "connection_id": _CONNECTION},
        ["region", "vpn_gateway_id", "connection_id"]),
    annotations=_DESTRUCTIVE,
))
async def delete_vpn_gateway_connection(ctx: ToolContext, arguments: Dict[str, Any]):
    ids = (arguments['vpn_gateway_id'], arguments['connection_id'], arguments['region'])
    current = await ctx.vpc_manager.get_vpn_gateway_connection(*ids)
    plan = {'action': 'delete_vpn_gateway_connection', 'vpn_gateway_id': ids[0], 'connection_id': ids[1],
            'name': current.get('name'), 'status': current.get('status'), 'region': ids[2]}
    return await _delete(arguments, plan, lambda: ctx.vpc_manager.delete_vpn_gateway_connection(*ids))


def _cidr_tool(side: str):
    async def handler(ctx: ToolContext, arguments: Dict[str, Any]):
        if await _gateway_mode(ctx, arguments) != 'policy':
            raise ValueError("CIDRs can only be added to connections of policy-mode gateways")
        plan = {'action': f'add_vpn_gateway_connection_{side}_cidr', 'region': arguments['region'],
                **_given(arguments, 'vpn_gateway_id', 'connection_id', 'cidr')}

        async def execute():
            await ctx.vpc_manager.add_vpn_gateway_connection_cidr(
                side, arguments['vpn_gateway_id'], arguments['connection_id'], arguments['cidr'], arguments['region'])
            return {'added': True}
        return await _gate(arguments, plan, execute)

    register(Tool(
        name=f"add_vpn_gateway_connection_{side}_cidr",
        description=f"Add a {side} CIDR to a policy-mode VPN gateway connection. {_CONFIRM}",
        input_schema=_schema({
            "region": _REGION, "vpn_gateway_id": _GATEWAY, "connection_id": _CONNECTION,
            "cidr": {"type": "string", "description": "CIDR block, e.g. 10.1.0.0/24"},
        }, ["region", "vpn_gateway_id", "connection_id", "cidr"]),
        annotations=_UPDATE,
    ))(handler)


_cidr_tool('local')
_cidr_tool('peer')


# ---------------------------------------------------------------------------
# IKE and IPsec policies
# ---------------------------------------------------------------------------

_KEY_LIFETIME = {"type": "integer", "minimum": 1800, "maximum": 86400, "description": "Key lifetime in seconds"}

_IKE_SETTINGS: Dict[str, Any] = {
    "authentication_algorithm": {"type": "string", "enum": _HASHES, "description": "Authentication algorithm"},
    "dh_group": {"type": "integer", "enum": _DH_GROUPS, "description": "Diffie-Hellman group"},
    "encryption_algorithm": {"type": "string", "enum": _CIPHERS, "description": "Encryption algorithm"},
    "ike_version": {"type": "integer", "enum": [1, 2], "description": "IKE protocol version"},
    "key_lifetime": _KEY_LIFETIME,
    "name": _NAME,
}

_IPSEC_SETTINGS: Dict[str, Any] = {
    "authentication_algorithm": {
        "type": "string", "enum": ["disabled", *_HASHES],
        "description": "Authentication algorithm (disabled for, and only for, gcm encryption)"},
    "encryption_algorithm": {"type": "string", "enum": _IPSEC_CIPHERS, "description": "Encryption algorithm"},
    "pfs": {"type": "string", "enum": ["disabled", *(f"group_{g}" for g in _DH_GROUPS)],
            "description": "Perfect forward secrecy group"},
    "key_lifetime": _KEY_LIFETIME,
    "name": _NAME,
}


def _check_gcm(settings: Dict[str, Any]) -> None:
    encryption = settings.get('encryption_algorithm')
    authentication = settings.get('authentication_algorithm')
    if encryption and authentication and encryption.endswith('gcm16') != (authentication == 'disabled'):
        raise ValueError("authentication_algorithm must be 'disabled' for gcm encryption, and only then")


def _policy_tools(kind: str, label: str, settings: Dict[str, Any], required: List[str]) -> None:
    id_argument = f"{kind}_policy_id"
    id_schema = {"type": "string", "description": f"{label} policy ID"}

    async def create(ctx: ToolContext, arguments: Dict[str, Any]):
        prototype = _given(arguments, *settings)
        if kind == 'ipsec':
            _check_gcm(prototype)
        if arguments.get('resource_group_id'):
            prototype['resource_group'] = {'id': arguments['resource_group_id']}
        plan = {'action': f'create_{kind}_policy', 'region': arguments['region'], 'policy': prototype}
        return await _gate(arguments, plan, lambda: ctx.vpc_manager.create_vpn_policy(
            kind, arguments['region'], prototype))

    async def update(ctx: ToolContext, arguments: Dict[str, Any]):
        patch = _given(arguments, *settings)
        _require_change(patch)
        policy_id, region = arguments[id_argument], arguments['region']
        policy = await getattr(ctx.vpc_manager, f'get_{kind}_policy')(policy_id, region)
        if kind == 'ipsec':
            _check_gcm({**policy, **patch})
        used_by = await getattr(ctx.vpc_manager, f'list_{kind}_policy_connections')(policy_id, region)
        connections = [c.get('name') for c in used_by.get('connections', [])]
        plan = {'action': f'update_{kind}_policy', id_argument: policy_id, 'name': policy.get('name'),
                'region': region, 'used_by_connections': connections,
                'current': {k: policy.get(k) for k in patch}, 'new': patch}
        return await _gate(arguments, plan, lambda: ctx.vpc_manager.update_vpn_policy(
            kind, policy_id, region, patch), prompt=bool(connections))

    async def delete(ctx: ToolContext, arguments: Dict[str, Any]):
        policy_id, region = arguments[id_argument], arguments['region']
        policy = await getattr(ctx.vpc_manager, f'get_{kind}_policy')(policy_id, region)
        plan = {'action': f'delete_{kind}_policy', id_argument: policy_id, 'name': policy.get('name'),
                'region': region}
        return await _delete(arguments, plan, lambda: ctx.vpc_manager.delete_vpn_policy(kind, policy_id, region))

    register(Tool(
        name=f"create_{kind}_policy",
        description=f"Create an {label} policy for VPN connections. {_CONFIRM}",
        input_schema=_schema(
            {"region": _REGION, **settings, "resource_group_id": _RESOURCE_GROUP}, ["region", *required]),
        annotations=_CREATE,
    ))(create)
    register(Tool(
        name=f"update_{kind}_policy",
        description=(
            f"Change an {label} policy. If connections use it their tunnels can drop, so the user is asked "
            f"first. {_CONFIRM}"),
        input_schema=_schema({"region": _REGION, id_argument: id_schema, **settings}, ["region", id_argument]),
        annotations=_DESTRUCTIVE,
    ))(update)
    register(Tool(
        name=f"delete_{kind}_policy",
        description=f"Permanently delete an {label} policy. {_CONFIRM}",
        input_schema=_schema({"region": _REGION, id_argument: id_schema}, ["region", id_argument]),
        annotations=_DESTRUCTIVE,
    ))(delete)


_policy_tools('ike', 'IKE', _IKE_SETTINGS,
              ["authentication_algorithm", "dh_group", "encryption_algorithm", "ike_version"])
_policy_tools('ipsec', 'IPsec', _IPSEC_SETTINGS, ["authentication_algorithm", "encryption_algorithm", "pfs"])
