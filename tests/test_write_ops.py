"""
Opt-in write operations: gated by VPC_MCP_ALLOW_WRITE, preview unless confirm=true
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from tools.registry import WRITE_ENV_VAR
from utils import VPCManager

INSTANCE_TOOLS = ['start_instance', 'stop_instance', 'reboot_instance', 'delete_instance']
WRITE_TOOLS = INSTANCE_TOOLS + [
    'attach_tags', 'detach_tags', 'create_floating_ip', 'delete_floating_ip',
    'create_security_group_rule', 'delete_security_group_rule',
    'create_snapshot', 'update_snapshot', 'delete_snapshot', 'create_snapshot_clone',
    'delete_snapshot_clone', 'create_volume_from_snapshot',
    'expand_volume', 'update_volume_performance', 'attach_volume', 'detach_volume',
    'create_share_mount_target', 'delete_share_mount_target', 'create_share_snapshot', 'delete_share_snapshot']
DESTRUCTIVE = ['stop_instance', 'reboot_instance', 'delete_instance', 'detach_tags',
               'delete_floating_ip', 'delete_security_group_rule', 'delete_snapshot', 'delete_snapshot_clone',
               'detach_volume', 'delete_share_mount_target', 'delete_share_snapshot']
ARGS = {'instance_id': 'i-1', 'region': 'us-south'}


@pytest.fixture
def write_on(monkeypatch):
    monkeypatch.setenv(WRITE_ENV_VAR, 'true')


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


@pytest.fixture
def ctx():
    ctx = ToolContext(vpc_manager=AsyncMock())
    ctx.vpc_manager.get_instance.return_value = {'name': 'web-1', 'status': 'running'}
    return ctx


def names():
    return {t.name for t in tools.list_tools()}


def test_write_tools_hidden_by_default(monkeypatch):
    monkeypatch.delenv(WRITE_ENV_VAR, raising=False)
    assert not set(WRITE_TOOLS) & names()


@pytest.mark.parametrize('value', ['0', 'false', ''])
def test_falsey_values_keep_write_tools_hidden(monkeypatch, value):
    monkeypatch.setenv(WRITE_ENV_VAR, value)
    assert not set(WRITE_TOOLS) & names()


def test_write_tools_listed_when_enabled(write_on):
    assert set(WRITE_TOOLS) <= names()


@pytest.mark.parametrize('name', INSTANCE_TOOLS)
async def test_call_refused_when_disabled(monkeypatch, ctx, name):
    monkeypatch.delenv(WRITE_ENV_VAR, raising=False)
    with pytest.raises(ValueError, match=WRITE_ENV_VAR):
        await tools.call_tool(ctx, name, {**ARGS, 'confirm': True})
    ctx.vpc_manager.instance_action.assert_not_called()
    ctx.vpc_manager.delete_instance.assert_not_called()


def test_write_tool_annotations(write_on):
    by_name = {t.name: t for t in tools.list_tools()}
    for name in WRITE_TOOLS:
        assert by_name[name].annotations.read_only_hint is False
    for name in WRITE_TOOLS:
        assert by_name[name].annotations.destructive_hint is (name in DESTRUCTIVE)
    for name in WRITE_TOOLS:
        props = by_name[name].input_schema['properties']
        assert 'confirm' in props and 'dry_run' in props
        assert 'confirm' not in by_name[name].input_schema['required']


@pytest.mark.parametrize('name', INSTANCE_TOOLS)
@pytest.mark.parametrize('extra', [{}, {'confirm': False}, {'confirm': True, 'dry_run': True}])
async def test_previews_without_confirm(write_on, ctx, name, extra):
    result = await tools.call_tool(ctx, name, {**ARGS, **extra})

    assert result['executed'] is False
    assert result['instance_name'] == 'web-1'
    assert result['instance_status'] == 'running'
    ctx.vpc_manager.instance_action.assert_not_called()
    ctx.vpc_manager.delete_instance.assert_not_called()


@pytest.mark.parametrize('name,action', [
    ('start_instance', 'start'), ('stop_instance', 'stop'), ('reboot_instance', 'reboot')])
async def test_confirmed_action_runs(write_on, ctx, name, action):
    ctx.vpc_manager.instance_action.return_value = {'id': 'act-1'}

    result = await tools.call_tool(ctx, name, {**ARGS, 'confirm': True})

    assert result['executed'] is True
    assert result['action'] == action
    assert result['result'] == {'id': 'act-1'}
    ctx.vpc_manager.instance_action.assert_awaited_once_with('i-1', 'us-south', action, *(
        [] if action == 'start' else [False]))


async def test_force_is_passed_to_stop(write_on, ctx):
    await tools.call_tool(ctx, 'stop_instance', {**ARGS, 'confirm': True, 'force': True})

    ctx.vpc_manager.instance_action.assert_awaited_once_with('i-1', 'us-south', 'stop', True)


async def test_confirmed_delete_runs(write_on, ctx):
    result = await tools.call_tool(ctx, 'delete_instance', {**ARGS, 'confirm': True})

    assert result['executed'] is True
    ctx.vpc_manager.delete_instance.assert_awaited_once_with('i-1', 'us-south')


async def test_missing_instance_fails_before_any_change(write_on, ctx):
    ctx.vpc_manager.get_instance.side_effect = RuntimeError('not found')

    with pytest.raises(RuntimeError):
        await tools.call_tool(ctx, 'delete_instance', {**ARGS, 'confirm': True})

    ctx.vpc_manager.delete_instance.assert_not_called()


TAGS = {'resource_crn': 'crn:v1:bluemix:public:is:us-south:a/x::instance:i-1', 'tags': ['env:dev']}
RULE = {'security_group_id': 'sg-1', 'region': 'us-south', 'direction': 'inbound', 'protocol': 'tcp'}


@pytest.mark.parametrize('name', ['attach_tags', 'detach_tags'])
async def test_tags_preview_then_confirm(write_on, ctx, name):
    preview = await tools.call_tool(ctx, name, TAGS)
    assert preview['executed'] is False and preview['tags'] == ['env:dev']
    getattr(ctx.vpc_manager, name).assert_not_called()

    result = await tools.call_tool(ctx, name, {**TAGS, 'confirm': True})
    assert result['executed'] is True
    getattr(ctx.vpc_manager, name).assert_awaited_once_with(TAGS['resource_crn'], ['env:dev'])


def test_tag_schema_requires_crn_and_tags(write_on):
    from tools.registry import validate_arguments
    with pytest.raises(ValueError, match='does not match'):
        validate_arguments('attach_tags', {'resource_crn': 'not-a-crn', 'tags': ['a']})
    with pytest.raises(ValueError, match='non-empty'):
        validate_arguments('attach_tags', {'resource_crn': TAGS['resource_crn'], 'tags': []})


class TestFloatingIps:
    async def test_create_in_zone(self, write_on, ctx):
        args = {'region': 'us-south', 'zone': 'us-south-1', 'name': 'fip-1'}
        preview = await tools.call_tool(ctx, 'create_floating_ip', args)
        assert preview['executed'] is False
        assert preview['floating_ip'] == {'zone': {'name': 'us-south-1'}, 'name': 'fip-1'}
        ctx.vpc_manager.create_floating_ip.assert_not_called()

        await tools.call_tool(ctx, 'create_floating_ip', {**args, 'confirm': True})
        ctx.vpc_manager.create_floating_ip.assert_awaited_once_with(
            'us-south', {'zone': {'name': 'us-south-1'}, 'name': 'fip-1'})

    async def test_create_on_network_interface_with_resource_group(self, write_on, ctx):
        await tools.call_tool(ctx, 'create_floating_ip', {
            'region': 'us-south', 'target_network_interface_id': 'nic-1',
            'resource_group_id': 'rg-1', 'confirm': True})
        ctx.vpc_manager.create_floating_ip.assert_awaited_once_with(
            'us-south', {'target': {'id': 'nic-1'}, 'resource_group': {'id': 'rg-1'}})

    @pytest.mark.parametrize('extra', [{}, {'zone': 'z', 'target_network_interface_id': 'n'}])
    async def test_create_needs_exactly_one_placement(self, write_on, ctx, extra):
        with pytest.raises(ValueError, match='exactly one'):
            await tools.call_tool(ctx, 'create_floating_ip', {'region': 'us-south', 'confirm': True, **extra})
        ctx.vpc_manager.create_floating_ip.assert_not_called()

    async def test_delete_previews_address_then_deletes(self, write_on, ctx):
        ctx.vpc_manager.get_floating_ip.return_value = {
            'name': 'fip-1', 'address': '1.2.3.4', 'target': {'name': 'nic-a'}}
        args = {'floating_ip_id': 'fip-id', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, 'delete_floating_ip', args)
        assert preview['executed'] is False and preview['address'] == '1.2.3.4' and preview['target'] == 'nic-a'
        ctx.vpc_manager.delete_floating_ip.assert_not_called()

        await tools.call_tool(ctx, 'delete_floating_ip', {**args, 'confirm': True})
        ctx.vpc_manager.delete_floating_ip.assert_awaited_once_with('fip-id', 'us-south')


class TestSecurityGroupRules:
    async def test_tcp_rule_with_ports_and_cidr(self, write_on, ctx):
        args = {**RULE, 'port_min': 22, 'port_max': 22, 'remote_cidr': '10.0.0.0/8'}
        preview = await tools.call_tool(ctx, 'create_security_group_rule', args)
        expected = {'direction': 'inbound', 'protocol': 'tcp', 'port_min': 22, 'port_max': 22,
                    'remote': {'cidr_block': '10.0.0.0/8'}}
        assert preview['rule'] == expected and 'warning' not in preview
        ctx.vpc_manager.create_security_group_rule.assert_not_called()

        await tools.call_tool(ctx, 'create_security_group_rule', {**args, 'confirm': True})
        ctx.vpc_manager.create_security_group_rule.assert_awaited_once_with('sg-1', 'us-south', expected)

    async def test_open_to_internet_warns(self, write_on, ctx):
        preview = await tools.call_tool(ctx, 'create_security_group_rule', {**RULE, 'remote_cidr': '0.0.0.0/0'})
        assert 'entire internet' in preview['warning']

    async def test_outbound_open_rule_does_not_warn(self, write_on, ctx):
        preview = await tools.call_tool(ctx, 'create_security_group_rule', {
            **RULE, 'direction': 'outbound', 'protocol': 'all', 'remote_cidr': '0.0.0.0/0'})
        assert 'warning' not in preview

    async def test_icmp_and_remote_security_group(self, write_on, ctx):
        preview = await tools.call_tool(ctx, 'create_security_group_rule', {
            **RULE, 'protocol': 'icmp', 'icmp_type': 8, 'icmp_code': 0, 'remote_security_group_id': 'sg-2'})
        assert preview['rule'] == {'direction': 'inbound', 'protocol': 'icmp', 'type': 8, 'code': 0,
                                   'remote': {'id': 'sg-2'}}

    @pytest.mark.parametrize('extra,message', [
        ({'port_min': 22}, 'together'),
        ({'port_min': 90, 'port_max': 80}, 'greater'),
        ({'icmp_type': 8}, 'only apply to protocol icmp'),
        ({'remote_cidr': '10.0.0.0/8', 'remote_security_group_id': 'sg-2'}, 'at most one'),
    ])
    async def test_invalid_tcp_rules_rejected(self, write_on, ctx, extra, message):
        with pytest.raises(ValueError, match=message):
            await tools.call_tool(ctx, 'create_security_group_rule', {**RULE, **extra, 'confirm': True})
        ctx.vpc_manager.create_security_group_rule.assert_not_called()

    @pytest.mark.parametrize('args,message', [
        ({'protocol': 'icmp', 'port_min': 1, 'port_max': 2}, 'only apply to protocols tcp and udp'),
        ({'protocol': 'icmp', 'icmp_code': 1}, 'requires icmp_type'),
        ({'protocol': 'all', 'port_min': 1, 'port_max': 2}, 'do not apply to protocol all'),
    ])
    async def test_invalid_other_rules_rejected(self, write_on, ctx, args, message):
        with pytest.raises(ValueError, match=message):
            await tools.call_tool(ctx, 'create_security_group_rule', {**RULE, **args})

    def test_schema_rejects_unknown_protocol_and_bad_port(self, write_on):
        from tools.registry import validate_arguments
        with pytest.raises(ValueError):
            validate_arguments('create_security_group_rule', {**RULE, 'protocol': 'gre'})
        with pytest.raises(ValueError):
            validate_arguments('create_security_group_rule', {**RULE, 'port_min': 70000, 'port_max': 70000})

    async def test_delete_previews_rule_then_deletes(self, write_on, ctx):
        ctx.vpc_manager.get_security_group_rule.return_value = {
            'id': 'r-1', 'direction': 'inbound', 'protocol': 'tcp', 'port_min': 22, 'port_max': 22,
            'remote': {'cidr_block': '0.0.0.0/0'}, 'href': 'ignored'}
        args = {'security_group_id': 'sg-1', 'rule_id': 'r-1', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, 'delete_security_group_rule', args)
        assert preview['executed'] is False
        assert preview['rule']['port_min'] == 22 and 'href' not in preview['rule']
        ctx.vpc_manager.delete_security_group_rule.assert_not_called()

        await tools.call_tool(ctx, 'delete_security_group_rule', {**args, 'confirm': True})
        ctx.vpc_manager.delete_security_group_rule.assert_awaited_once_with('sg-1', 'r-1', 'us-south')


SNAP = {'name': 'snap-1', 'size': 40, 'minimum_capacity': 100, 'created_at': '2026-01-01T00:00:00Z',
        'encryption': 'provider_managed', 'source_volume': {'id': 'v', 'name': 'vol-a'},
        'clones': [{'zone': {'name': 'us-south-2'}}]}


class TestSnapshots:
    async def test_create_previews_volume_then_creates(self, write_on, ctx):
        ctx.vpc_manager.get_volume.return_value = {'name': 'vol-a', 'capacity': 100, 'attachment_state': 'attached'}
        args = {'volume_id': 'v-1', 'region': 'us-south', 'name': 's', 'user_tags': ['backup:daily'],
                'clone_zones': ['us-south-2'], 'resource_group_id': 'rg'}
        expected = {'source_volume': {'id': 'v-1'}, 'name': 's', 'user_tags': ['backup:daily'],
                    'clones': [{'zone': {'name': 'us-south-2'}}], 'resource_group': {'id': 'rg'}}

        preview = await tools.call_tool(ctx, 'create_snapshot', args)
        assert preview['executed'] is False and preview['snapshot'] == expected
        assert preview['volume_name'] == 'vol-a' and preview['volume_capacity_gb'] == 100
        ctx.vpc_manager.create_snapshot.assert_not_called()

        await tools.call_tool(ctx, 'create_snapshot', {**args, 'confirm': True})
        ctx.vpc_manager.create_snapshot.assert_awaited_once_with('us-south', expected)

    async def test_create_with_only_required_arguments(self, write_on, ctx):
        await tools.call_tool(ctx, 'create_snapshot', {'volume_id': 'v-1', 'region': 'us-south', 'confirm': True})

        ctx.vpc_manager.create_snapshot.assert_awaited_once_with('us-south', {'source_volume': {'id': 'v-1'}})

    async def test_update_shows_before_and_after(self, write_on, ctx):
        ctx.vpc_manager.get_snapshot.return_value = {'name': 'old', 'user_tags': ['a']}
        args = {'snapshot_id': 'sn', 'region': 'us-south', 'user_tags': []}

        preview = await tools.call_tool(ctx, 'update_snapshot', args)
        assert preview['current'] == {'user_tags': ['a']} and preview['new'] == {'user_tags': []}
        ctx.vpc_manager.update_snapshot.assert_not_called()

        await tools.call_tool(ctx, 'update_snapshot', {**args, 'name': 'new', 'confirm': True})
        ctx.vpc_manager.update_snapshot.assert_awaited_once_with(
            'sn', 'us-south', {'name': 'new', 'user_tags': []})

    async def test_update_needs_something_to_change(self, write_on, ctx):
        with pytest.raises(ValueError, match='name and/or user_tags'):
            await tools.call_tool(ctx, 'update_snapshot', {'snapshot_id': 'sn', 'region': 'us-south', 'confirm': True})
        ctx.vpc_manager.update_snapshot.assert_not_called()

    async def test_delete_previews_details_then_deletes(self, write_on, ctx):
        ctx.vpc_manager.get_snapshot.return_value = SNAP
        args = {'snapshot_id': 'sn', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, 'delete_snapshot', args)
        assert preview['executed'] is False and preview['name'] == 'snap-1'
        assert preview['clone_zones'] == ['us-south-2'] and 'warning' not in preview
        ctx.vpc_manager.delete_snapshot.assert_not_called()

        await tools.call_tool(ctx, 'delete_snapshot', {**args, 'confirm': True})
        ctx.vpc_manager.delete_snapshot.assert_awaited_once_with('sn', 'us-south')

    async def test_delete_warns_when_source_volume_is_gone(self, write_on, ctx):
        ctx.vpc_manager.get_snapshot.return_value = {
            **SNAP, 'source_volume': {'id': 'v', 'name': 'gone', 'deleted': {'more_info': 'x'}}}

        preview = await tools.call_tool(ctx, 'delete_snapshot', {'snapshot_id': 'sn', 'region': 'us-south'})

        assert 'only remaining copy' in preview['warning']

    @pytest.mark.parametrize('name,method', [
        ('create_snapshot_clone', 'create_snapshot_clone'), ('delete_snapshot_clone', 'delete_snapshot_clone')])
    async def test_clone_tools_preview_then_run(self, write_on, ctx, name, method):
        ctx.vpc_manager.get_snapshot.return_value = SNAP
        args = {'snapshot_id': 'sn', 'zone_name': 'us-south-3', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, name, args)
        assert preview['executed'] is False and preview['existing_clone_zones'] == ['us-south-2']
        getattr(ctx.vpc_manager, method).assert_not_called()

        await tools.call_tool(ctx, name, {**args, 'confirm': True})
        getattr(ctx.vpc_manager, method).assert_awaited_once_with('sn', 'us-south-3', 'us-south')

    async def test_restore_builds_volume_prototype(self, write_on, ctx):
        ctx.vpc_manager.get_snapshot.return_value = SNAP
        args = {'snapshot_id': 'sn', 'region': 'us-south', 'zone': 'us-south-1', 'name': 'restored',
                'capacity': 200, 'user_tags': ['env:dr'], 'resource_group_id': 'rg',
                'encryption_key_crn': 'crn:key'}
        expected = {'profile': {'name': 'general-purpose'}, 'zone': {'name': 'us-south-1'},
                    'source_snapshot': {'id': 'sn'}, 'capacity': 200, 'name': 'restored',
                    'user_tags': ['env:dr'], 'resource_group': {'id': 'rg'}, 'encryption_key': {'crn': 'crn:key'}}

        preview = await tools.call_tool(ctx, 'create_volume_from_snapshot', args)
        assert preview['executed'] is False and preview['volume'] == expected
        assert preview['snapshot_minimum_capacity_gb'] == 100
        ctx.vpc_manager.create_volume.assert_not_called()

        await tools.call_tool(ctx, 'create_volume_from_snapshot', {**args, 'confirm': True})
        ctx.vpc_manager.create_volume.assert_awaited_once_with('us-south', expected)

    async def test_restore_defaults_and_custom_profile(self, write_on, ctx):
        ctx.vpc_manager.get_snapshot.return_value = SNAP
        base = {'snapshot_id': 'sn', 'region': 'us-south', 'zone': 'z', 'confirm': True}

        await tools.call_tool(ctx, 'create_volume_from_snapshot', base)
        await tools.call_tool(ctx, 'create_volume_from_snapshot', {**base, 'profile': 'sdp'})

        calls = ctx.vpc_manager.create_volume.await_args_list
        assert calls[0].args[1] == {'profile': {'name': 'general-purpose'}, 'zone': {'name': 'z'},
                                    'source_snapshot': {'id': 'sn'}}
        assert calls[1].args[1]['profile'] == {'name': 'sdp'}

    async def test_restore_rejects_capacity_below_minimum(self, write_on, ctx):
        ctx.vpc_manager.get_snapshot.return_value = SNAP

        with pytest.raises(ValueError, match='minimum capacity'):
            await tools.call_tool(ctx, 'create_volume_from_snapshot', {
                'snapshot_id': 'sn', 'region': 'us-south', 'zone': 'z', 'capacity': 50, 'confirm': True})

        ctx.vpc_manager.create_volume.assert_not_called()


class TestManagerMethods:
    async def test_instance_action_sends_force_only_when_set(self, vpc_manager):
        service = MagicMock()
        service.create_instance_action.return_value.get_result.return_value = {'id': 'a'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.instance_action('i-1', 'us-south', 'stop')
            await vpc_manager.instance_action('i-1', 'us-south', 'stop', True)

        calls = service.create_instance_action.call_args_list
        assert calls[0].args == ('i-1', 'stop') and calls[0].kwargs == {}
        assert calls[1].kwargs == {'force': True}

    async def test_delete_instance_calls_sdk(self, vpc_manager):
        service = MagicMock()
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.delete_instance('i-1', 'us-south')

        service.delete_instance.assert_called_once_with('i-1')

    async def test_create_floating_ip_and_security_group_rule_call_sdk(self, vpc_manager):
        service = MagicMock()
        service.create_floating_ip.return_value.get_result.return_value = {'id': 'f'}
        service.create_security_group_rule.return_value.get_result.return_value = {'id': 'r'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            fip = await vpc_manager.create_floating_ip('us-south', {'zone': {'name': 'z'}})
            rule = await vpc_manager.create_security_group_rule('sg-1', 'us-south', {'protocol': 'all'})
            await vpc_manager.delete_floating_ip('f', 'us-south')
            await vpc_manager.delete_security_group_rule('sg-1', 'r', 'us-south')

        assert fip == {'id': 'f', 'region': 'us-south'} and rule == {'id': 'r', 'region': 'us-south'}
        service.create_floating_ip.assert_called_once_with({'zone': {'name': 'z'}})
        service.create_security_group_rule.assert_called_once_with('sg-1', {'protocol': 'all'})
        service.delete_floating_ip.assert_called_once_with('f')
        service.delete_security_group_rule.assert_called_once_with('sg-1', 'r')

    async def test_tag_changes_use_user_tags(self, vpc_manager):
        client = MagicMock()
        client.attach_tag.return_value.get_result.return_value = {'results': [{'resource_id': 'crn:x', 'is_error': False}]}
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client):
            await vpc_manager.attach_tags('crn:x', ['a'])

        client.attach_tag.assert_called_once_with([{'resource_id': 'crn:x'}], tag_names=['a'], tag_type='user')

    async def test_tag_error_in_results_raises(self, vpc_manager):
        client = MagicMock()
        client.detach_tag.return_value.get_result.return_value = {'results': [{'resource_id': 'crn:x', 'is_error': True}]}
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client):
            with pytest.raises(RuntimeError, match='detach_tag failed'):
                await vpc_manager.detach_tags('crn:x', ['a'])

    async def test_snapshot_and_volume_writes_call_sdk(self, vpc_manager):
        service = MagicMock()
        for method in ('create_snapshot', 'create_volume', 'update_snapshot', 'create_snapshot_clone'):
            getattr(service, method).return_value.get_result.return_value = {'id': method}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            snap = await vpc_manager.create_snapshot('us-south', {'source_volume': {'id': 'v'}})
            vol = await vpc_manager.create_volume('us-south', {'profile': {'name': 'p'}})
            upd = await vpc_manager.update_snapshot('sn', 'us-south', {'name': 'n'})
            clone = await vpc_manager.create_snapshot_clone('sn', 'z', 'us-south')
            await vpc_manager.delete_snapshot('sn', 'us-south')
            await vpc_manager.delete_snapshot_clone('sn', 'z', 'us-south')

        assert [r['id'] for r in (snap, vol, upd, clone)] == [
            'create_snapshot', 'create_volume', 'update_snapshot', 'create_snapshot_clone']
        assert snap['region'] == 'us-south'
        service.create_snapshot.assert_called_once_with({'source_volume': {'id': 'v'}})
        service.create_volume.assert_called_once_with({'profile': {'name': 'p'}})
        service.update_snapshot.assert_called_once_with('sn', {'name': 'n'})
        service.create_snapshot_clone.assert_called_once_with('sn', 'z')
        service.delete_snapshot.assert_called_once_with('sn')
        service.delete_snapshot_clone.assert_called_once_with('sn', 'z')

    async def test_raw_get_volume_and_snapshot(self, vpc_manager):
        service = MagicMock()
        service.get_volume.return_value.get_result.return_value = {'id': 'v'}
        service.get_snapshot.return_value.get_result.return_value = {'id': 'sn'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            assert await vpc_manager.get_volume('v', 'us-south') == {'id': 'v', 'region': 'us-south'}
            assert await vpc_manager.get_snapshot('sn', 'us-south') == {'id': 'sn', 'region': 'us-south'}
