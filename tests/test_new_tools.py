"""
Tests for instance detail, network ACL, load balancer and endpoint gateway tools
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core import ApiException
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from utils import VPCManager


NEW_TOOLS = {
    'get_instance': ['instance_id', 'region'],
    'list_instance_network_interfaces': ['instance_id', 'region'],
    'list_instance_volume_attachments': ['instance_id', 'region'],
    'list_network_acls': ['region'],
    'get_network_acl': ['network_acl_id', 'region'],
    'list_network_acl_rules': ['network_acl_id', 'region'],
    'list_load_balancers': ['region'],
    'get_load_balancer': ['load_balancer_id', 'region'],
    'list_load_balancer_listeners': ['load_balancer_id', 'region'],
    'list_load_balancer_pools': ['load_balancer_id', 'region'],
    'list_load_balancer_pool_members': ['load_balancer_id', 'pool_id', 'region'],
    'list_endpoint_gateways': ['region'],
    'get_endpoint_gateway': ['endpoint_gateway_id', 'region'],
}


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


@pytest.fixture
def service(vpc_manager):
    """Patch the regional client with a MagicMock and return it"""
    svc = MagicMock()
    with patch.object(vpc_manager, '_get_vpc_client', return_value=svc):
        yield svc


def result_of(payload):
    return MagicMock(get_result=MagicMock(return_value=payload))


class TestToolRegistration:
    def test_new_tools_registered_with_required_args(self):
        registered = {t.name: t for t in tools.list_tools()}
        for name, required in NEW_TOOLS.items():
            assert name in registered, name
            assert registered[name].input_schema['required'] == required

    @pytest.mark.asyncio
    @pytest.mark.parametrize('name,required', NEW_TOOLS.items())
    async def test_dispatch_reaches_manager(self, name, required):
        manager = MagicMock()
        method = AsyncMock(return_value={'ok': True})
        setattr(manager, name, method)
        ctx = ToolContext(vpc_manager=manager)

        result = await tools.call_tool(ctx, name, {arg: f'{arg}-value' for arg in required})

        assert result == {'ok': True}
        method.assert_awaited_once()


class TestInstanceTools:
    @pytest.mark.asyncio
    async def test_get_instance_adds_region(self, vpc_manager, service):
        service.get_instance.return_value = result_of({'id': 'i-1', 'name': 'web'})

        result = await vpc_manager.get_instance('i-1', 'us-south')

        service.get_instance.assert_called_once_with('i-1')
        assert result == {'id': 'i-1', 'name': 'web', 'region': 'us-south'}

    @pytest.mark.asyncio
    async def test_list_network_interfaces(self, vpc_manager, service):
        service.list_instance_network_interfaces.return_value = result_of(
            {'network_interfaces': [{'id': 'nic-1'}]})

        result = await vpc_manager.list_instance_network_interfaces('i-1', 'us-south')

        service.list_instance_network_interfaces.assert_called_once_with('i-1')
        assert result['instance_id'] == 'i-1'
        assert result['count'] == 1
        assert result['network_interfaces'][0]['region'] == 'us-south'

    @pytest.mark.asyncio
    async def test_list_volume_attachments(self, vpc_manager, service):
        service.list_instance_volume_attachments.return_value = result_of(
            {'volume_attachments': [{'id': 'va-1'}, {'id': 'va-2'}]})

        result = await vpc_manager.list_instance_volume_attachments('i-1', 'us-south')

        assert result['count'] == 2
        assert result['total_count'] == 2


class TestNetworkAclTools:
    @pytest.mark.asyncio
    async def test_list_network_acls_filters_by_vpc_and_omits_none_args(self, vpc_manager, service):
        service.list_network_acls.return_value = result_of({
            'network_acls': [
                {'id': 'a1', 'vpc': {'id': 'vpc-1'}},
                {'id': 'a2', 'vpc': {'id': 'vpc-2'}},
            ],
            'total_count': 2,
        })

        result = await vpc_manager.list_network_acls('us-south', vpc_id='vpc-1')

        service.list_network_acls.assert_called_once_with(limit=100)
        assert [a['id'] for a in result['network_acls']] == ['a1']
        assert result['count'] == 1
        assert result['vpc_filter'] == 'vpc-1'

    @pytest.mark.asyncio
    async def test_list_network_acl_rules_passes_direction(self, vpc_manager, service):
        service.list_network_acl_rules.return_value = result_of({'rules': [{'id': 'r1'}]})

        result = await vpc_manager.list_network_acl_rules('a1', 'us-south', direction='inbound', limit=50, start='tok')

        service.list_network_acl_rules.assert_called_once_with(
            'a1', direction='inbound', limit=50, start='tok')
        assert result['network_acl_id'] == 'a1'
        assert result['count'] == 1


class TestLoadBalancerTools:
    @pytest.mark.asyncio
    async def test_list_load_balancers(self, vpc_manager, service):
        service.list_load_balancers.return_value = result_of(
            {'load_balancers': [{'id': 'lb-1'}], 'total_count': 7})

        result = await vpc_manager.list_load_balancers('eu-de', limit=10)

        service.list_load_balancers.assert_called_once_with(limit=10)
        assert result['total_count'] == 7
        assert result['load_balancers'][0]['region'] == 'eu-de'

    @pytest.mark.asyncio
    async def test_list_pool_members_passes_both_ids(self, vpc_manager, service):
        service.list_load_balancer_pool_members.return_value = result_of({'members': [{'id': 'm1'}]})

        result = await vpc_manager.list_load_balancer_pool_members('lb-1', 'pool-1', 'eu-de')

        service.list_load_balancer_pool_members.assert_called_once_with('lb-1', 'pool-1')
        assert result['load_balancer_id'] == 'lb-1'
        assert result['pool_id'] == 'pool-1'
        assert result['count'] == 1


class TestEndpointGatewayTools:
    @pytest.mark.asyncio
    async def test_list_endpoint_gateways_sends_only_given_filters(self, vpc_manager, service):
        service.list_endpoint_gateways.return_value = result_of({'endpoint_gateways': [{'id': 'e1'}]})

        result = await vpc_manager.list_endpoint_gateways('us-east', vpc_id='vpc-1')

        service.list_endpoint_gateways.assert_called_once_with(vpc_id='vpc-1', limit=100)
        assert result['count'] == 1

    @pytest.mark.asyncio
    async def test_api_errors_propagate(self, vpc_manager, service):
        service.get_endpoint_gateway.side_effect = ApiException(404, message='not found')

        with pytest.raises(ApiException):
            await vpc_manager.get_endpoint_gateway('missing', 'us-east')
