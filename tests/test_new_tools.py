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
    'list_region_zones': ['region'],
    'get_region_zone': ['region', 'zone_name'],
    'list_operating_systems': ['region'],
    'get_operating_system': ['region', 'name'],
    'list_vpc_address_prefixes': ['region', 'vpc_id'],
    'get_vpc_address_prefix': ['region', 'vpc_id', 'address_prefix_id'],
    'list_vpn_gateway_connections': ['vpn_gateway_id', 'region'],
    'get_vpn_gateway_connection': ['vpn_gateway_id', 'connection_id', 'region'],
    'list_vpn_gateway_connection_local_cidrs': ['vpn_gateway_id', 'connection_id', 'region'],
    'list_vpn_gateway_connection_peer_cidrs': ['vpn_gateway_id', 'connection_id', 'region'],
    'list_ike_policy_connections': ['ike_policy_id', 'region'],
    'list_ipsec_policy_connections': ['ipsec_policy_id', 'region'],
    'list_routing_table_routes': ['vpc_id', 'routing_table_id', 'region'],
    'get_routing_table_route': ['vpc_id', 'routing_table_id', 'route_id', 'region'],
    'list_subnet_reserved_ips': ['region', 'subnet_id'],
    'get_subnet_reserved_ip': ['region', 'subnet_id', 'reserved_ip_id'],
    'list_instance_network_interface_ips': ['region', 'instance_id', 'network_interface_id'],
    'get_instance_network_interface_ip': ['region', 'instance_id', 'network_interface_id', 'ip_id'],
    'list_instance_network_interface_floating_ips': ['region', 'instance_id', 'network_interface_id'],
    'list_endpoint_gateway_ips': ['endpoint_gateway_id', 'region'],
    'list_virtual_network_interface_floating_ips': ['vni_id', 'region'],
    'list_load_balancer_listener_policies': ['load_balancer_id', 'listener_id', 'region'],
    'get_load_balancer_listener_policy': ['load_balancer_id', 'listener_id', 'policy_id', 'region'],
    'list_load_balancer_listener_policy_rules': ['load_balancer_id', 'listener_id', 'policy_id', 'region'],
    'get_load_balancer_listener_policy_rule': ['load_balancer_id', 'listener_id', 'policy_id', 'rule_id', 'region'],
    'list_load_balancer_profiles': ['region'],
    'get_load_balancer_profile': ['name', 'region'],
    'get_subnet': ['region', 'subnet_id'],
    'get_floating_ip': ['region', 'floating_ip_id'],
    'get_public_gateway': ['region', 'public_gateway_id'],
    'get_instance_network_interface': ['region', 'instance_id', 'network_interface_id'],
    'get_instance_volume_attachment': ['region', 'instance_id', 'attachment_id'],
    'get_instance_network_interface_floating_ip': ['region', 'instance_id', 'network_interface_id', 'floating_ip_id'],
    'get_instance_profile': ['region', 'name'],
    'get_region': ['name'],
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


class TestRegionReferenceTools:
    @pytest.mark.asyncio
    async def test_list_region_zones_passes_region_name_and_sends_no_paging(self, vpc_manager, service):
        service.list_region_zones.return_value = result_of({'zones': [{'name': 'us-east-1'}, {'name': 'us-east-2'}]})

        result = await vpc_manager.list_region_zones('us-east')

        service.list_region_zones.assert_called_once_with('us-east')
        assert [z['name'] for z in result['zones']] == ['us-east-1', 'us-east-2']
        assert result['count'] == 2 and result['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_get_region_zone_and_operating_system(self, vpc_manager, service):
        service.get_region_zone.return_value = result_of({'name': 'us-east-1'})
        service.get_operating_system.return_value = result_of({'name': 'ubuntu-24-04-amd64'})

        zone = await vpc_manager.get_region_zone('us-east', 'us-east-1')
        os_ = await vpc_manager.get_operating_system('us-east', 'ubuntu-24-04-amd64')

        service.get_region_zone.assert_called_once_with('us-east', 'us-east-1')
        service.get_operating_system.assert_called_once_with('ubuntu-24-04-amd64')
        assert zone['region'] == 'us-east' and os_['name'] == 'ubuntu-24-04-amd64'

    @pytest.mark.asyncio
    async def test_list_operating_systems_fetches_all_pages(self, vpc_manager, service):
        first = {'operating_systems': [{'name': 'a'}], 'next': {'href': 'https://x/v1/operating_systems?start=p2'}}
        service.list_operating_systems.side_effect = [result_of(first), result_of({'operating_systems': [{'name': 'b'}]})]

        result = await vpc_manager.list_operating_systems('us-east')

        assert [o['name'] for o in result['operating_systems']] == ['a', 'b']
        assert service.list_operating_systems.call_args_list[1].kwargs['start'] == 'p2'

    @pytest.mark.asyncio
    async def test_list_vpc_address_prefixes_single_page_reports_next_start(self, vpc_manager, service):
        body = {'address_prefixes': [{'id': 'ap1'}], 'next': {'href': 'https://x/v1/vpcs/vpc-1/address_prefixes?start=p2'}}
        service.list_vpc_address_prefixes.return_value = result_of(body)

        result = await vpc_manager.list_vpc_address_prefixes('vpc-1', 'us-east', limit=1)

        service.list_vpc_address_prefixes.assert_called_once_with('vpc-1', limit=1)
        assert result['next_start'] == 'p2' and result['address_prefixes'][0]['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_get_vpc_address_prefix(self, vpc_manager, service):
        service.get_vpc_address_prefix.return_value = result_of({'id': 'ap1', 'cidr': '10.0.0.0/18'})

        result = await vpc_manager.get_vpc_address_prefix('vpc-1', 'ap1', 'us-east')

        service.get_vpc_address_prefix.assert_called_once_with('vpc-1', 'ap1')
        assert result['cidr'] == '10.0.0.0/18'


class TestVpnConnectionTools:
    @pytest.mark.asyncio
    async def test_list_connections_sends_gateway_and_only_given_filters(self, vpc_manager, service):
        service.list_vpn_gateway_connections.return_value = result_of(
            {'connections': [{'id': 'c1', 'status': 'down'}]})

        result = await vpc_manager.list_vpn_gateway_connections('gw-1', 'us-east', status='down')
        await vpc_manager.list_vpn_gateway_connections('gw-1', 'us-east')

        first, second = service.list_vpn_gateway_connections.call_args_list
        assert first.args == ('gw-1',) and first.kwargs == {'status': 'down', 'limit': 100}
        assert second.args == ('gw-1',) and second.kwargs == {'limit': 100}
        assert result['count'] == 1 and result['connections'][0]['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_list_connections_single_page_reports_next_start(self, vpc_manager, service):
        body = {'connections': [{'id': 'c1'}], 'next': {'href': 'https://x/v1/vpn_gateways/gw-1/connections?start=p2'}}
        service.list_vpn_gateway_connections.return_value = result_of(body)

        result = await vpc_manager.list_vpn_gateway_connections('gw-1', 'us-east', limit=1)

        service.list_vpn_gateway_connections.assert_called_once_with('gw-1', limit=1)
        assert result['next_start'] == 'p2'

    @pytest.mark.asyncio
    async def test_get_connection_and_cidrs(self, vpc_manager, service):
        service.get_vpn_gateway_connection.return_value = result_of({'id': 'c1', 'peer_address': '1.2.3.4'})
        service.list_vpn_gateway_connections_local_cidrs.return_value = result_of({'local_cidrs': ['10.0.0.0/24']})
        service.list_vpn_gateway_connections_peer_cidrs.return_value = result_of({'peer_cidrs': ['192.168.0.0/24']})

        conn = await vpc_manager.get_vpn_gateway_connection('gw-1', 'c1', 'us-east')
        local = await vpc_manager.list_vpn_gateway_connection_local_cidrs('gw-1', 'c1', 'us-east')
        peer = await vpc_manager.list_vpn_gateway_connection_peer_cidrs('gw-1', 'c1', 'us-east')

        service.get_vpn_gateway_connection.assert_called_once_with('gw-1', 'c1')
        service.list_vpn_gateway_connections_local_cidrs.assert_called_once_with('gw-1', 'c1')
        service.list_vpn_gateway_connections_peer_cidrs.assert_called_once_with('gw-1', 'c1')
        assert conn['peer_address'] == '1.2.3.4'
        assert local['local_cidrs'] == ['10.0.0.0/24'] and peer['peer_cidrs'] == ['192.168.0.0/24']

    @pytest.mark.asyncio
    @pytest.mark.parametrize('method,sdk_method', [
        ('list_ike_policy_connections', 'list_ike_policy_connections'),
        ('list_ipsec_policy_connections', 'list_ipsec_policy_connections'),
    ])
    async def test_policy_connections_fetch_all_pages(self, vpc_manager, service, method, sdk_method):
        first = {'connections': [{'id': 'c1'}], 'next': {'href': 'https://x/v1/policies/p-1/connections?start=p2'}}
        getattr(service, sdk_method).side_effect = [result_of(first), result_of({'connections': [{'id': 'c2'}]})]

        result = await getattr(vpc_manager, method)('p-1', 'us-east')

        assert [c['id'] for c in result['connections']] == ['c1', 'c2']
        assert getattr(service, sdk_method).call_args_list[1].kwargs['start'] == 'p2'


class TestRoutingTableRouteTools:
    @pytest.mark.asyncio
    async def test_list_routes_fetches_all_pages_for_the_table(self, vpc_manager, service):
        first = {'routes': [{'id': 'r1'}], 'next': {'href': 'https://x/v1/vpcs/vpc-1/routing_tables/rt-1/routes?start=p2'}}
        service.list_vpc_routing_table_routes.side_effect = [result_of(first), result_of({'routes': [{'id': 'r2'}]})]

        result = await vpc_manager.list_routing_table_routes('vpc-1', 'rt-1', 'us-east')

        calls = service.list_vpc_routing_table_routes.call_args_list
        assert calls[0].args == ('vpc-1', 'rt-1') and calls[1].kwargs['start'] == 'p2'
        assert [r['id'] for r in result['routes']] == ['r1', 'r2']
        assert result['routes'][0]['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_list_routes_single_page_reports_next_start(self, vpc_manager, service):
        body = {'routes': [{'id': 'r1'}], 'next': {'href': 'https://x/v1/routes?start=p2'}}
        service.list_vpc_routing_table_routes.return_value = result_of(body)

        result = await vpc_manager.list_routing_table_routes('vpc-1', 'rt-1', 'us-east', limit=1)

        service.list_vpc_routing_table_routes.assert_called_once_with('vpc-1', 'rt-1', limit=1)
        assert result['next_start'] == 'p2'

    @pytest.mark.asyncio
    async def test_get_route(self, vpc_manager, service):
        service.get_vpc_routing_table_route.return_value = result_of({'id': 'r1', 'destination': '10.0.0.0/8'})

        result = await vpc_manager.get_routing_table_route('vpc-1', 'rt-1', 'r1', 'us-east')

        service.get_vpc_routing_table_route.assert_called_once_with('vpc-1', 'rt-1', 'r1')
        assert result['destination'] == '10.0.0.0/8' and result['region'] == 'us-east'


class TestReservedIpTools:
    @pytest.mark.asyncio
    async def test_list_subnet_reserved_ips_passes_target_filters(self, vpc_manager, service):
        service.list_subnet_reserved_ips.return_value = result_of({'reserved_ips': [{'id': 'ip1'}]})

        result = await vpc_manager.list_subnet_reserved_ips(
            'sn-1', 'us-east', target_resource_type='endpoint_gateway')

        service.list_subnet_reserved_ips.assert_called_once_with(
            'sn-1', limit=100, target_resource_type='endpoint_gateway')
        assert result['reserved_ips'][0]['id'] == 'ip1'

    @pytest.mark.asyncio
    async def test_list_subnet_reserved_ips_fetches_all_pages(self, vpc_manager, service):
        first = {'reserved_ips': [{'id': 'ip1'}], 'next': {'href': 'https://x/v1/subnets/sn-1/reserved_ips?start=p2'}}
        service.list_subnet_reserved_ips.side_effect = [result_of(first), result_of({'reserved_ips': [{'id': 'ip2'}]})]

        result = await vpc_manager.list_subnet_reserved_ips('sn-1', 'us-east')

        assert service.list_subnet_reserved_ips.call_args_list[1].kwargs['start'] == 'p2'
        assert [r['id'] for r in result['reserved_ips']] == ['ip1', 'ip2']

    @pytest.mark.asyncio
    async def test_get_subnet_reserved_ip(self, vpc_manager, service):
        service.get_subnet_reserved_ip.return_value = result_of({'id': 'ip1', 'address': '10.0.0.4'})

        result = await vpc_manager.get_subnet_reserved_ip('sn-1', 'ip1', 'us-east')

        service.get_subnet_reserved_ip.assert_called_once_with('sn-1', 'ip1')
        assert result['address'] == '10.0.0.4' and result['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_list_instance_network_interface_ips_single_page(self, vpc_manager, service):
        body = {'ips': [{'id': 'ip1'}], 'next': {'href': 'https://x/v1/ips?start=p2'}}
        service.list_instance_network_interface_ips.return_value = result_of(body)

        result = await vpc_manager.list_instance_network_interface_ips('i-1', 'nic-1', 'us-east', limit=1)

        service.list_instance_network_interface_ips.assert_called_once_with('i-1', 'nic-1', limit=1)
        assert result['next_start'] == 'p2'

    @pytest.mark.asyncio
    async def test_get_instance_network_interface_ip(self, vpc_manager, service):
        service.get_instance_network_interface_ip.return_value = result_of({'id': 'ip1'})

        result = await vpc_manager.get_instance_network_interface_ip('i-1', 'nic-1', 'ip1', 'us-east')

        service.get_instance_network_interface_ip.assert_called_once_with('i-1', 'nic-1', 'ip1')
        assert result['id'] == 'ip1'

    @pytest.mark.asyncio
    async def test_list_instance_network_interface_floating_ips(self, vpc_manager, service):
        service.list_instance_network_interface_floating_ips.return_value = result_of(
            {'floating_ips': [{'id': 'fip1'}]})

        result = await vpc_manager.list_instance_network_interface_floating_ips('i-1', 'nic-1', 'us-east')

        service.list_instance_network_interface_floating_ips.assert_called_once_with('i-1', 'nic-1')
        assert result['floating_ips'][0]['id'] == 'fip1'

    @pytest.mark.asyncio
    async def test_list_endpoint_gateway_ips(self, vpc_manager, service):
        service.list_endpoint_gateway_ips.return_value = result_of({'ips': [{'id': 'ip1'}]})

        result = await vpc_manager.list_endpoint_gateway_ips('egw-1', 'us-east')

        service.list_endpoint_gateway_ips.assert_called_once_with('egw-1', limit=100)
        assert result['ips'][0]['id'] == 'ip1'

    @pytest.mark.asyncio
    async def test_list_virtual_network_interface_floating_ips_uses_sdk_method(self, vpc_manager, service):
        service.list_network_interface_floating_ips.return_value = result_of({'floating_ips': [{'id': 'fip1'}]})

        result = await vpc_manager.list_virtual_network_interface_floating_ips('vni-1', 'us-east')

        service.list_network_interface_floating_ips.assert_called_once_with('vni-1', limit=100)
        assert result['floating_ips'][0]['id'] == 'fip1'


class TestLoadBalancerPolicyAndProfileTools:
    @pytest.mark.asyncio
    async def test_list_policies_adds_parent_ids(self, vpc_manager, service):
        service.list_load_balancer_listener_policies.return_value = result_of({'policies': [{'id': 'p1'}]})

        result = await vpc_manager.list_load_balancer_listener_policies('lb-1', 'l-1', 'us-east')

        service.list_load_balancer_listener_policies.assert_called_once_with('lb-1', 'l-1')
        assert result['policies'][0]['id'] == 'p1'
        assert result['load_balancer_id'] == 'lb-1' and result['listener_id'] == 'l-1'

    @pytest.mark.asyncio
    async def test_get_policy(self, vpc_manager, service):
        service.get_load_balancer_listener_policy.return_value = result_of({'id': 'p1', 'action': 'forward'})

        result = await vpc_manager.get_load_balancer_listener_policy('lb-1', 'l-1', 'p1', 'us-east')

        service.get_load_balancer_listener_policy.assert_called_once_with('lb-1', 'l-1', 'p1')
        assert result['action'] == 'forward' and result['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_list_policy_rules_adds_parent_ids(self, vpc_manager, service):
        service.list_load_balancer_listener_policy_rules.return_value = result_of({'rules': [{'id': 'r1'}]})

        result = await vpc_manager.list_load_balancer_listener_policy_rules('lb-1', 'l-1', 'p1', 'us-east')

        service.list_load_balancer_listener_policy_rules.assert_called_once_with('lb-1', 'l-1', 'p1')
        assert result['rules'][0]['id'] == 'r1' and result['policy_id'] == 'p1'

    @pytest.mark.asyncio
    async def test_get_policy_rule(self, vpc_manager, service):
        service.get_load_balancer_listener_policy_rule.return_value = result_of({'id': 'r1'})

        result = await vpc_manager.get_load_balancer_listener_policy_rule('lb-1', 'l-1', 'p1', 'r1', 'us-east')

        service.get_load_balancer_listener_policy_rule.assert_called_once_with('lb-1', 'l-1', 'p1', 'r1')
        assert result['id'] == 'r1'

    @pytest.mark.asyncio
    async def test_list_profiles_fetches_all_pages(self, vpc_manager, service):
        first = {'profiles': [{'name': 'a'}], 'next': {'href': 'https://x/v1/load_balancer/profiles?start=p2'}}
        service.list_load_balancer_profiles.side_effect = [result_of(first), result_of({'profiles': [{'name': 'b'}]})]

        result = await vpc_manager.list_load_balancer_profiles('us-east')

        assert service.list_load_balancer_profiles.call_args_list[1].kwargs['start'] == 'p2'
        assert [p['name'] for p in result['profiles']] == ['a', 'b']

    @pytest.mark.asyncio
    async def test_get_profile_by_name(self, vpc_manager, service):
        service.get_load_balancer_profile.return_value = result_of({'name': 'network-fixed'})

        result = await vpc_manager.get_load_balancer_profile('network-fixed', 'us-east')

        service.get_load_balancer_profile.assert_called_once_with('network-fixed')
        assert result['name'] == 'network-fixed'


class TestCoreGetTools:
    @pytest.mark.asyncio
    @pytest.mark.parametrize('method,sdk_method,args,sdk_args', [
        ('get_subnet', 'get_subnet', ('sn-1',), ('sn-1',)),
        ('get_floating_ip', 'get_floating_ip', ('fip-1',), ('fip-1',)),
        ('get_public_gateway', 'get_public_gateway', ('pgw-1',), ('pgw-1',)),
        ('get_instance_network_interface', 'get_instance_network_interface', ('i-1', 'nic-1'), ('i-1', 'nic-1')),
        ('get_instance_volume_attachment', 'get_instance_volume_attachment', ('i-1', 'va-1'), ('i-1', 'va-1')),
        ('get_instance_network_interface_floating_ip', 'get_instance_network_interface_floating_ip',
         ('i-1', 'nic-1', 'fip-1'), ('i-1', 'nic-1', 'fip-1')),
        ('get_instance_profile', 'get_instance_profile', ('bx2-2x8',), ('bx2-2x8',)),
    ])
    async def test_get_calls_sdk_and_tags_region(self, vpc_manager, service, method, sdk_method, args, sdk_args):
        getattr(service, sdk_method).return_value = result_of({'id': 'x'})

        result = await getattr(vpc_manager, method)(*args, 'us-east')

        getattr(service, sdk_method).assert_called_once_with(*sdk_args)
        assert result['id'] == 'x' and result['region'] == 'us-east'

    @pytest.mark.asyncio
    async def test_get_region_asks_us_south_without_tagging_a_region(self, vpc_manager):
        svc = MagicMock()
        svc.get_region.return_value = result_of({'name': 'eu-de', 'status': 'available'})
        with patch.object(vpc_manager, '_get_vpc_client', return_value=svc) as get_client:
            result = await vpc_manager.get_region('eu-de')

        get_client.assert_called_once_with('us-south')
        svc.get_region.assert_called_once_with('eu-de')
        assert result == {'name': 'eu-de', 'status': 'available'}
