"""
Opt-in create operations for core resources: gated by VPC_MCP_ALLOW_WRITE, preview unless confirm=true
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from tools.registry import WRITE_ENV_VAR
from utils import VPCManager

CREATE_TOOLS = [
    'create_vpc', 'create_subnet', 'create_public_gateway', 'create_vpc_address_prefix',
    'create_subnet_reserved_ip', 'create_instance_network_interface',
    'add_instance_network_interface_floating_ip', 'create_instance']
REGION = 'us-south'


@pytest.fixture
def write_on(monkeypatch):
    monkeypatch.setenv(WRITE_ENV_VAR, 'true')


@pytest.fixture
def ctx():
    ctx = ToolContext(vpc_manager=AsyncMock())
    ctx.vpc_manager.get_instance.return_value = {'name': 'web-1', 'status': 'stopped'}
    ctx.vpc_manager.get_floating_ip.return_value = {'address': '1.2.3.4', 'target': None}
    return ctx


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


def test_create_tools_hidden_by_default(monkeypatch):
    monkeypatch.delenv(WRITE_ENV_VAR, raising=False)
    assert not set(CREATE_TOOLS) & {t.name for t in tools.list_tools()}


def test_create_tools_are_non_destructive_writes_with_safety_flags(write_on):
    by_name = {t.name: t for t in tools.list_tools()}
    for name in CREATE_TOOLS:
        tool = by_name[name]
        assert tool.annotations.read_only_hint is False and tool.annotations.destructive_hint is False
        assert {'confirm', 'dry_run'} <= set(tool.input_schema['properties'])
        assert 'confirm' not in tool.input_schema['required']
    assert by_name['add_instance_network_interface_floating_ip'].annotations.idempotent_hint is True


class TestCreateVpc:
    async def test_previews_then_creates(self, write_on, ctx):
        args = {'region': REGION, 'name': 'v1', 'address_prefix_management': 'manual', 'resource_group_id': 'rg-1'}
        preview = await tools.call_tool(ctx, 'create_vpc', args)
        expected = {'name': 'v1', 'address_prefix_management': 'manual', 'resource_group': {'id': 'rg-1'}}
        assert preview['executed'] is False and preview['vpc'] == expected
        ctx.vpc_manager.create_vpc.assert_not_called()

        await tools.call_tool(ctx, 'create_vpc', {**args, 'confirm': True})
        ctx.vpc_manager.create_vpc.assert_awaited_once_with(REGION, expected)

    async def test_classic_access_false_is_sent(self, write_on, ctx):
        await tools.call_tool(ctx, 'create_vpc', {'region': REGION, 'classic_access': False, 'confirm': True})
        ctx.vpc_manager.create_vpc.assert_awaited_once_with(REGION, {'classic_access': False})

    async def test_dry_run_overrides_confirm(self, write_on, ctx):
        result = await tools.call_tool(ctx, 'create_vpc', {'region': REGION, 'confirm': True, 'dry_run': True})
        assert result['executed'] is False
        ctx.vpc_manager.create_vpc.assert_not_called()


class TestCreateSubnet:
    BASE = {'region': REGION, 'vpc_id': 'vpc-1', 'zone': 'us-south-1'}

    async def test_by_cidr_with_optional_attachments(self, write_on, ctx):
        await tools.call_tool(ctx, 'create_subnet', {
            **self.BASE, 'ipv4_cidr_block': '10.0.0.0/24', 'name': 's1', 'public_gateway_id': 'pgw-1',
            'network_acl_id': 'acl-1', 'routing_table_id': 'rt-1', 'resource_group_id': 'rg-1', 'confirm': True})
        ctx.vpc_manager.create_subnet.assert_awaited_once_with(REGION, {
            'vpc': {'id': 'vpc-1'}, 'zone': {'name': 'us-south-1'}, 'ipv4_cidr_block': '10.0.0.0/24', 'name': 's1',
            'public_gateway': {'id': 'pgw-1'}, 'network_acl': {'id': 'acl-1'},
            'routing_table': {'id': 'rt-1'}, 'resource_group': {'id': 'rg-1'}})

    async def test_by_address_count_previews_first(self, write_on, ctx):
        args = {**self.BASE, 'total_ipv4_address_count': 256}
        preview = await tools.call_tool(ctx, 'create_subnet', args)
        assert preview['executed'] is False and preview['subnet']['total_ipv4_address_count'] == 256
        ctx.vpc_manager.create_subnet.assert_not_called()

    @pytest.mark.parametrize('extra', [{}, {'ipv4_cidr_block': '10.0.0.0/24', 'total_ipv4_address_count': 256}])
    async def test_needs_exactly_one_sizing(self, write_on, ctx, extra):
        with pytest.raises(ValueError, match='exactly one'):
            await tools.call_tool(ctx, 'create_subnet', {**self.BASE, **extra, 'confirm': True})
        ctx.vpc_manager.create_subnet.assert_not_called()


class TestCreatePublicGateway:
    async def test_previews_then_creates(self, write_on, ctx):
        args = {'region': REGION, 'vpc_id': 'vpc-1', 'zone': 'us-south-1', 'name': 'pgw', 'floating_ip_id': 'fip-1'}
        expected = {'vpc': {'id': 'vpc-1'}, 'zone': {'name': 'us-south-1'}, 'name': 'pgw',
                    'floating_ip': {'id': 'fip-1'}}
        preview = await tools.call_tool(ctx, 'create_public_gateway', args)
        assert preview['executed'] is False and preview['public_gateway'] == expected
        ctx.vpc_manager.create_public_gateway.assert_not_called()

        await tools.call_tool(ctx, 'create_public_gateway', {**args, 'confirm': True})
        ctx.vpc_manager.create_public_gateway.assert_awaited_once_with(REGION, expected)


class TestCreateAddressPrefix:
    async def test_previews_then_creates(self, write_on, ctx):
        args = {'region': REGION, 'vpc_id': 'vpc-1', 'cidr': '10.0.0.0/18', 'zone': 'us-south-1', 'is_default': True}
        expected = {'cidr': '10.0.0.0/18', 'zone': {'name': 'us-south-1'}, 'is_default': True}
        preview = await tools.call_tool(ctx, 'create_vpc_address_prefix', args)
        assert preview['executed'] is False and preview['address_prefix'] == expected

        await tools.call_tool(ctx, 'create_vpc_address_prefix', {**args, 'confirm': True})
        ctx.vpc_manager.create_vpc_address_prefix.assert_awaited_once_with('vpc-1', REGION, expected)


class TestCreateReservedIp:
    async def test_with_only_required_arguments_sends_empty_prototype(self, write_on, ctx):
        await tools.call_tool(ctx, 'create_subnet_reserved_ip', {'region': REGION, 'subnet_id': 'sn-1', 'confirm': True})
        ctx.vpc_manager.create_subnet_reserved_ip.assert_awaited_once_with('sn-1', REGION, {})

    async def test_with_address_name_and_auto_delete(self, write_on, ctx):
        args = {'region': REGION, 'subnet_id': 'sn-1', 'address': '10.0.0.9', 'name': 'ip', 'auto_delete': False}
        preview = await tools.call_tool(ctx, 'create_subnet_reserved_ip', args)
        assert preview['reserved_ip'] == {'address': '10.0.0.9', 'name': 'ip', 'auto_delete': False}
        ctx.vpc_manager.create_subnet_reserved_ip.assert_not_called()


class TestCreateInstanceNetworkInterface:
    async def test_previews_instance_then_creates(self, write_on, ctx):
        args = {'region': REGION, 'instance_id': 'i-1', 'subnet_id': 'sn-1', 'name': 'nic2',
                'security_group_ids': ['sg-1', 'sg-2'], 'allow_ip_spoofing': False}
        expected = {'subnet': {'id': 'sn-1'}, 'name': 'nic2', 'allow_ip_spoofing': False,
                    'security_groups': [{'id': 'sg-1'}, {'id': 'sg-2'}]}
        preview = await tools.call_tool(ctx, 'create_instance_network_interface', args)
        assert preview['executed'] is False and preview['network_interface'] == expected
        assert preview['instance_name'] == 'web-1' and preview['instance_status'] == 'stopped'
        ctx.vpc_manager.create_instance_network_interface.assert_not_called()

        await tools.call_tool(ctx, 'create_instance_network_interface', {**args, 'confirm': True})
        ctx.vpc_manager.create_instance_network_interface.assert_awaited_once_with('i-1', REGION, expected)


class TestAddFloatingIp:
    ARGS = {'region': REGION, 'instance_id': 'i-1', 'network_interface_id': 'nic-1', 'floating_ip_id': 'fip-1'}

    async def test_previews_address_then_binds(self, write_on, ctx):
        preview = await tools.call_tool(ctx, 'add_instance_network_interface_floating_ip', self.ARGS)
        assert preview['executed'] is False and preview['floating_ip_address'] == '1.2.3.4'
        assert 'warning' not in preview
        ctx.vpc_manager.add_instance_network_interface_floating_ip.assert_not_called()

        await tools.call_tool(ctx, 'add_instance_network_interface_floating_ip', {**self.ARGS, 'confirm': True})
        ctx.vpc_manager.add_instance_network_interface_floating_ip.assert_awaited_once_with(
            'i-1', 'nic-1', 'fip-1', REGION)

    async def test_warns_when_already_bound(self, write_on, ctx):
        ctx.vpc_manager.get_floating_ip.return_value = {'address': '1.2.3.4', 'target': {'name': 'other-nic'}}
        preview = await tools.call_tool(ctx, 'add_instance_network_interface_floating_ip', self.ARGS)
        assert 'other-nic' in preview['warning']


class TestCreateInstance:
    ARGS = {'region': REGION, 'zone': 'us-south-1', 'profile': 'bx2-2x8', 'vpc_id': 'vpc-1',
            'subnet_id': 'sn-1', 'image_id': 'img-1'}

    async def test_minimal_prototype(self, write_on, ctx):
        await tools.call_tool(ctx, 'create_instance', {**self.ARGS, 'confirm': True})
        ctx.vpc_manager.create_instance.assert_awaited_once_with(REGION, {
            'zone': {'name': 'us-south-1'}, 'profile': {'name': 'bx2-2x8'}, 'vpc': {'id': 'vpc-1'},
            'image': {'id': 'img-1'}, 'primary_network_interface': {'subnet': {'id': 'sn-1'}}})

    async def test_full_prototype_and_user_data_hidden_in_preview(self, write_on, ctx):
        args = {**self.ARGS, 'name': 'web-1', 'ssh_key_ids': ['k1'], 'security_group_ids': ['sg-1'],
                'user_data': '#!/bin/sh\necho secret', 'resource_group_id': 'rg-1'}
        preview = await tools.call_tool(ctx, 'create_instance', args)
        assert preview['executed'] is False
        assert preview['instance']['user_data'] == '<21 characters>'
        assert 'secret' not in str(preview)
        ctx.vpc_manager.create_instance.assert_not_called()

        await tools.call_tool(ctx, 'create_instance', {**args, 'confirm': True})
        sent = ctx.vpc_manager.create_instance.await_args.args[1]
        assert sent['user_data'] == '#!/bin/sh\necho secret'
        assert sent['keys'] == [{'id': 'k1'}] and sent['name'] == 'web-1'
        assert sent['resource_group'] == {'id': 'rg-1'}
        assert sent['primary_network_interface'] == {'subnet': {'id': 'sn-1'}, 'security_groups': [{'id': 'sg-1'}]}


class TestManagerMethods:
    async def test_create_methods_call_sdk_and_tag_region(self, vpc_manager):
        service = MagicMock()
        for method in ('create_vpc', 'create_subnet', 'create_public_gateway', 'create_vpc_address_prefix',
                       'create_subnet_reserved_ip', 'create_instance_network_interface',
                       'add_instance_network_interface_floating_ip', 'create_instance'):
            getattr(service, method).return_value.get_result.side_effect = lambda: {'id': 'x'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            results = [
                await vpc_manager.create_vpc(REGION, {'name': 'v'}),
                await vpc_manager.create_subnet(REGION, {'vpc': {'id': 'v'}}),
                await vpc_manager.create_public_gateway(REGION, {'vpc': {'id': 'v'}, 'zone': {'name': 'z'}}),
                await vpc_manager.create_vpc_address_prefix('v', REGION, {'cidr': 'c', 'zone': {'name': 'z'}}),
                await vpc_manager.create_subnet_reserved_ip('sn', REGION, {'name': 'n'}),
                await vpc_manager.create_instance_network_interface('i', REGION, {'subnet': {'id': 'sn'}}),
                await vpc_manager.add_instance_network_interface_floating_ip('i', 'nic', 'fip', REGION),
                await vpc_manager.create_instance(REGION, {'name': 'i'}),
            ]

        assert all(r == {'id': 'x', 'region': REGION} for r in results)
        service.create_vpc.assert_called_once_with(name='v')
        service.create_subnet.assert_called_once_with({'vpc': {'id': 'v'}})
        service.create_public_gateway.assert_called_once_with(vpc={'id': 'v'}, zone={'name': 'z'})
        service.create_vpc_address_prefix.assert_called_once_with('v', cidr='c', zone={'name': 'z'})
        service.create_subnet_reserved_ip.assert_called_once_with('sn', name='n')
        service.create_instance_network_interface.assert_called_once_with('i', subnet={'id': 'sn'})
        service.add_instance_network_interface_floating_ip.assert_called_once_with('i', 'nic', 'fip')
        service.create_instance.assert_called_once_with({'name': 'i'})
