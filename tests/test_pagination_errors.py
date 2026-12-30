"""
Tests for consistent pagination (limit/start/next_start) and structured tool errors
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core import ApiException
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from mcp.types import CallToolRequestParams

import pagination
from tools.errors import error_payload, format_error
from utils import VPCManager
from vpc_mcp_server import VPCMCPServer


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


def page(key, items, next_start=None, total=None):
    body = {key: items, 'total_count': total if total is not None else len(items)}
    if next_start:
        body['next'] = {'href': f'https://us-south.iaas.cloud.ibm.com/v1/{key}?limit=2&start={next_start}'}
    return MagicMock(get_result=MagicMock(return_value=body))


class TestStartToken:
    def test_extracts_start_from_next_href(self):
        assert pagination.start_token({'next': {'href': 'https://x/v1/vpcs?limit=50&start=abc%3D'}}) == 'abc='

    def test_prefers_explicit_start_field(self):
        assert pagination.start_token({'next': {'href': 'https://x/tgw', 'start': 'tok'}}) == 'tok'

    def test_reads_resource_controller_next_url(self):
        body = {'next_url': '/v2/resource_instances?limit=100&start=rc%3D%3D'}
        assert pagination.start_token(body) == 'rc=='

    def test_no_next_page(self):
        assert pagination.start_token({'vpcs': []}) is None
        assert pagination.next_start_meta({}) == {}


class TestPagination:
    @pytest.mark.asyncio
    async def test_default_fetches_all_pages(self, vpc_manager):
        service = MagicMock()
        service.list_subnets.side_effect = [
            page('subnets', [{'id': 's1'}, {'id': 's2'}], next_start='p2', total=3),
            page('subnets', [{'id': 's3'}], total=3),
        ]
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_subnets('us-south')

        assert [s['id'] for s in result['subnets']] == ['s1', 's2', 's3']
        assert result['count'] == 3
        assert 'next_start' not in result
        assert service.list_subnets.call_args_list[0].kwargs == {'limit': 100}
        assert service.list_subnets.call_args_list[1].kwargs == {'limit': 100, 'start': 'p2'}

    @pytest.mark.asyncio
    async def test_limit_returns_one_page_with_next_start(self, vpc_manager):
        service = MagicMock()
        service.list_instances.return_value = page('instances', [], next_start='p2', total=9)
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_instances('us-south', limit=2)

        service.list_instances.assert_called_once_with(limit=2)
        assert result['next_start'] == 'p2'
        assert result['total_count'] == 9

    @pytest.mark.asyncio
    async def test_start_token_is_forwarded(self, vpc_manager):
        service = MagicMock()
        service.list_floating_ips.return_value = page('floating_ips', [{'id': 'f1'}])
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_floating_ips('us-south', start='p2')

        service.list_floating_ips.assert_called_once_with(limit=100, start='p2')
        assert result['count'] == 1 and 'next_start' not in result

    @pytest.mark.asyncio
    async def test_security_group_analysis_sees_all_pages(self, vpc_manager):
        service = MagicMock()
        service.list_security_groups.side_effect = [
            page('security_groups', [{'id': 'sg1', 'name': 'a', 'vpc': {'id': 'v'}}], next_start='p2'),
            page('security_groups', [{'id': 'sg2', 'name': 'b', 'vpc': {'id': 'v'}}]),
        ]
        service.list_security_group_rules.return_value = MagicMock(
            get_result=MagicMock(return_value={'rules': []}))
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.analyze_ssh_security_groups('us-south')

        assert service.list_security_group_rules.call_count == 2

    @pytest.mark.asyncio
    async def test_existing_paginated_method_reports_next_start(self, vpc_manager):
        service = MagicMock()
        service.list_vpn_gateways.return_value = page('vpn_gateways', [], next_start='p2')
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_vpn_gateways('us-south', limit=1)

        assert result['next_start'] == 'p2'

    @pytest.mark.asyncio
    async def test_non_paginated_lists_send_no_limit(self, vpc_manager):
        service = MagicMock()
        service.list_instance_network_interfaces.return_value = page('network_interfaces', [{'id': 'n1'}])
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.list_instance_network_interfaces('i-1', 'us-south')

        service.list_instance_network_interfaces.assert_called_once_with('i-1')


class TestErrorPayload:
    def make_api_error(self):
        response = MagicMock()
        response.headers = {'X-Global-Transaction-ID': 'tx-1'}
        response.json.return_value = {
            'errors': [{'code': 'not_found', 'message': 'Instance not found', 'more_info': 'https://docs'}],
            'trace': 'trace-123',
        }
        return ApiException(404, message='Instance not found', http_response=response)

    def test_api_exception(self):
        payload = error_payload(self.make_api_error())
        assert payload == {
            'type': 'api_error',
            'status_code': 404,
            'message': 'Instance not found',
            'transaction_id': 'tx-1',
            'errors': [{'code': 'not_found', 'message': 'Instance not found', 'more_info': 'https://docs'}],
            'trace': 'trace-123',
        }

    def test_api_exception_without_response(self):
        payload = error_payload(ApiException(500, message='boom'))
        assert payload == {'type': 'api_error', 'status_code': 500, 'message': 'boom'}

    def test_missing_argument_and_value_errors(self):
        assert error_payload(KeyError('region')) == {
            'type': 'invalid_arguments', 'message': 'Missing required argument: region'}
        assert error_payload(ValueError('Invalid region: 1'))['type'] == 'invalid_request'

    def test_unexpected_error(self):
        assert error_payload(RuntimeError('x')) == {'type': 'internal_error', 'message': 'RuntimeError: x'}

    def test_format_error_is_json(self):
        assert json.loads(format_error(KeyError('region')))['error']['type'] == 'invalid_arguments'


async def call(server, name, arguments):
    return await server._call_tool(None, CallToolRequestParams(name=name, arguments=arguments))


class TestServerErrorResult:
    @pytest.mark.asyncio
    async def test_failed_call_is_flagged_and_structured(self, monkeypatch):
        monkeypatch.setenv('IBMCLOUD_API_KEY', 'test-key')
        server = VPCMCPServer()
        server.ctx.vpc_manager = MagicMock()
        server.ctx.vpc_manager.get_vpc.side_effect = ApiException(404, message='VPC not found')

        result = await call(server, 'get_vpc', {'vpc_id': 'v', 'region': 'us-south'})

        assert result.is_error is True
        body = json.loads(result.content[0].text)
        assert body['error']['status_code'] == 404

    @pytest.mark.asyncio
    async def test_missing_argument_is_flagged_as_error(self):
        server = VPCMCPServer()
        server.ctx.vpc_manager = MagicMock()

        result = await call(server, 'get_vpc', {})

        assert result.is_error is True
        body = json.loads(result.content[0].text)
        assert body['error']['type'] == 'invalid_request'
        assert body['error']['message'] == "Invalid arguments for get_vpc: 'vpc_id' is a required property"
        server.ctx.vpc_manager.get_vpc.assert_not_called()

    @pytest.mark.asyncio
    async def test_wrongly_typed_argument_is_flagged_as_error(self):
        server = VPCMCPServer()
        server.ctx.vpc_manager = MagicMock()

        result = await call(server, 'list_instances', {'region': 'us-south', 'limit': 'ten'})

        assert result.is_error is True
        body = json.loads(result.content[0].text)
        assert body['error']['message'] == "Invalid arguments for list_instances: 'ten' is not of type 'integer'"
        server.ctx.vpc_manager.list_instances.assert_not_called()


class TestServerStructuredResult:
    @pytest.mark.asyncio
    async def test_successful_call_returns_text_and_structured_content(self):
        server = VPCMCPServer()
        server.ctx.vpc_manager = MagicMock()
        server.ctx.vpc_manager.get_vpc = AsyncMock(return_value={'id': 'vpc-1', 'region': 'us-south'})

        result = await call(server, 'get_vpc', {'vpc_id': 'vpc-1', 'region': 'us-south'})

        assert result.is_error is False
        assert result.structured_content == {'id': 'vpc-1', 'region': 'us-south'}
        assert json.loads(result.content[0].text) == result.structured_content


class TestStoragePagination:
    @pytest.fixture
    def storage(self):
        from storage import StorageManager
        return StorageManager(None, Mock(spec=IAMAuthenticator))

    @pytest.mark.asyncio
    async def test_list_volumes_fetches_all_pages_by_default(self, storage):
        def volume(i):
            return {'id': f'v{i}', 'name': f'vol{i}', 'capacity': 10}
        service = MagicMock()
        service.list_volumes.side_effect = [
            page('volumes', [volume(1), volume(2)], next_start='p2'),
            page('volumes', [volume(3)]),
        ]
        with patch.object(storage, '_get_vpc_client', return_value=service):
            result = await storage.list_volumes('us-south')

        assert result['count'] == 3
        assert 'next_start' not in result
        assert service.list_volumes.call_args_list[1].kwargs['start'] == 'p2'

    @pytest.mark.asyncio
    async def test_list_snapshots_with_limit_reports_next_start(self, storage):
        service = MagicMock()
        service.list_snapshots.return_value = page('snapshots', [{'id': 's1', 'name': 'snap'}], next_start='p2')
        with patch.object(storage, '_get_vpc_client', return_value=service):
            result = await storage.list_snapshots('us-south', limit=1)

        assert result['next_start'] == 'p2'
        assert service.list_snapshots.call_count == 1

    @pytest.mark.asyncio
    async def test_analyze_storage_usage_counts_every_page(self, storage):
        def volume(i):
            return {'id': f'v{i}', 'name': f'vol{i}', 'capacity': 100,
                    'profile': {'name': 'general-purpose'}, 'zone': {'name': 'us-south-1'}, 'iops': 3000}
        service = MagicMock()
        service.list_volumes.side_effect = [
            page('volumes', [volume(1)], next_start='p2'),
            page('volumes', [volume(2)]),
        ]
        with patch.object(storage, '_get_vpc_client', return_value=service):
            result = await storage.analyze_storage_usage('us-south')

        assert 'error' not in result
        assert result['summary']['total_volumes'] == 2
        assert result['summary']['total_capacity_gb'] == 200

    @pytest.mark.asyncio
    @pytest.mark.parametrize('method,args', [
        ('list_volumes', ('us-south',)),
        ('list_snapshots', ('us-south',)),
        ('get_snapshot', ('snap-1', 'us-south')),
        ('analyze_snapshot_usage', ('us-south',)),
        ('analyze_storage_usage', ('us-south',)),
    ])
    async def test_api_errors_propagate(self, storage, method, args):
        service = MagicMock()
        for name in ('list_volumes', 'list_snapshots', 'get_snapshot'):
            getattr(service, name).side_effect = RuntimeError('boom')
        with patch.object(storage, '_get_vpc_client', return_value=service):
            with pytest.raises(RuntimeError, match='boom'):
                await getattr(storage, method)(*args)


class TestTransitGatewayPagination:
    @pytest.mark.asyncio
    async def test_list_transit_gateways_fetches_all_pages(self, vpc_manager):
        client = MagicMock()
        first = {'transit_gateways': [{'id': 'g1'}], 'next': {'href': 'https://tgw/x', 'start': 'tok'}}
        second = {'transit_gateways': [{'id': 'g2'}]}
        client.list_transit_gateways.side_effect = [
            MagicMock(get_result=MagicMock(return_value=first)),
            MagicMock(get_result=MagicMock(return_value=second)),
        ]
        with patch.object(vpc_manager, '_get_tgw_client', return_value=client):
            result = await vpc_manager.list_transit_gateways()

        assert [g['id'] for g in result['transit_gateways']] == ['g1', 'g2']
        assert client.list_transit_gateways.call_args_list[1].kwargs['start'] == 'tok'

    @pytest.mark.asyncio
    async def test_list_connections_single_page_reports_next_start(self, vpc_manager):
        client = MagicMock()
        body = {'connections': [{'id': 'c1'}], 'next': {'href': 'https://tgw/x', 'start': 'tok'}}
        client.list_transit_gateway_connections.return_value = MagicMock(
            get_result=MagicMock(return_value=body))
        with patch.object(vpc_manager, '_get_tgw_client', return_value=client):
            result = await vpc_manager.list_transit_gateway_connections('tg-1', limit=1)

        client.list_transit_gateway_connections.assert_called_once_with(transit_gateway_id='tg-1', limit=1)
        assert result['next_start'] == 'tok'


class TestVpnPolicyAndTagLists:
    @pytest.mark.asyncio
    @pytest.mark.parametrize('method,key', [
        ('list_ike_policies', 'ike_policies'),
        ('list_ipsec_policies', 'ipsec_policies'),
    ])
    async def test_policy_lists_fetch_all_pages_by_default(self, vpc_manager, method, key):
        service = MagicMock()
        getattr(service, method).side_effect = [
            page(key, [{'id': 'p1'}], next_start='p2'),
            page(key, [{'id': 'p2'}]),
        ]
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await getattr(vpc_manager, method)('us-south')

        assert [p['id'] for p in result[key]] == ['p1', 'p2']
        assert result['region'] == 'us-south' and result[key][0]['region'] == 'us-south'
        assert getattr(service, method).call_args_list[1].kwargs['start'] == 'p2'

    @pytest.mark.asyncio
    async def test_policy_list_with_limit_reports_next_start(self, vpc_manager):
        service = MagicMock()
        service.list_ike_policies.return_value = page('ike_policies', [{'id': 'p1'}], next_start='p2')
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_ike_policies('us-south', limit=1)

        service.list_ike_policies.assert_called_once_with(limit=1)
        assert result['next_start'] == 'p2'

    @pytest.mark.asyncio
    async def test_list_tags_fetches_all_pages_by_default(self, vpc_manager):
        client = MagicMock()
        client.list_tags.side_effect = [
            MagicMock(get_result=MagicMock(return_value={'total_count': 3, 'items': [{'name': 'a'}, {'name': 'b'}]})),
            MagicMock(get_result=MagicMock(return_value={'total_count': 3, 'items': [{'name': 'c'}]})),
        ]
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client):
            result = await vpc_manager.list_tags(attached_to='crn:x')

        assert result == {'tags': ['a', 'b', 'c'], 'count': 3, 'total_count': 3, 'tag_type': 'user'}
        assert client.list_tags.call_args_list[1].kwargs == {
            'offset': 2, 'tag_type': 'user', 'limit': 1000, 'attached_to': 'crn:x'}

    @pytest.mark.asyncio
    async def test_list_tags_single_page_reports_next_offset(self, vpc_manager):
        client = MagicMock()
        client.list_tags.return_value = MagicMock(
            get_result=MagicMock(return_value={'total_count': 5, 'items': [{'name': 'a'}, {'name': 'b'}]}))
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client):
            result = await vpc_manager.list_tags(limit=2, offset=1)

        client.list_tags.assert_called_once_with(offset=1, tag_type='user', limit=2)
        assert result['next_offset'] == 3 and result['tags'] == ['a', 'b']

    @pytest.mark.asyncio
    async def test_list_service_tags_send_the_account_id_of_the_api_key(self, vpc_manager):
        client = MagicMock()
        client.list_tags.return_value = MagicMock(
            get_result=MagicMock(return_value={'total_count': 1, 'items': [{'name': 'svc'}]}))
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client), \
                patch.object(vpc_manager, 'get_account_id', AsyncMock(return_value='acct-1')):
            result = await vpc_manager.list_tags(tag_type='service')

        assert client.list_tags.call_args.kwargs['account_id'] == 'acct-1'
        assert result['tags'] == ['svc'] and result['tag_type'] == 'service'

    @pytest.mark.asyncio
    async def test_list_user_tags_do_not_look_up_the_account_id(self, vpc_manager):
        client = MagicMock()
        client.list_tags.return_value = MagicMock(get_result=MagicMock(return_value={'total_count': 0, 'items': []}))
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client), \
                patch.object(vpc_manager, 'get_account_id', AsyncMock()) as account_id:
            await vpc_manager.list_tags()

        account_id.assert_not_called()
        assert 'account_id' not in client.list_tags.call_args.kwargs

    @pytest.mark.asyncio
    async def test_list_tags_empty_account(self, vpc_manager):
        client = MagicMock()
        client.list_tags.return_value = MagicMock(get_result=MagicMock(return_value={'total_count': 0, 'items': []}))
        with patch.object(vpc_manager, '_get_tagging_client', return_value=client):
            result = await vpc_manager.list_tags()

        assert result['tags'] == [] and 'next_offset' not in result


class TestDnsInstances:
    @staticmethod
    def instance(guid):
        return {'guid': guid, 'name': f'dns-{guid}', 'region_id': 'global', 'state': 'active',
                'resource_group_id': 'rg-1', 'crn': f'crn:{guid}', 'extra': 'dropped'}

    @pytest.mark.asyncio
    async def test_fetches_all_pages_filtered_to_dns_services_and_trims_fields(self, vpc_manager):
        client = MagicMock()
        client.list_resource_instances.side_effect = [
            MagicMock(get_result=MagicMock(return_value={
                'resources': [self.instance('g1')], 'next_url': '/v2/resource_instances?start=p2'})),
            MagicMock(get_result=MagicMock(return_value={'resources': [self.instance('g2')], 'next_url': None})),
        ]
        with patch.object(vpc_manager, '_get_resource_controller_client', return_value=client):
            result = await vpc_manager.list_dns_instances(name='dns-g1')

        first, second = (c.kwargs for c in client.list_resource_instances.call_args_list)
        assert first == {'resource_id': 'b4ed8a30-936f-11e9-b289-1d079699cbe5', 'name': 'dns-g1', 'limit': 100}
        assert second['start'] == 'p2'
        assert [i['guid'] for i in result['dns_instances']] == ['g1', 'g2']
        assert 'extra' not in result['dns_instances'][0]
        assert result['count'] == 2 and 'next_start' not in result

    @pytest.mark.asyncio
    async def test_single_page_reports_next_start(self, vpc_manager):
        client = MagicMock()
        client.list_resource_instances.return_value = MagicMock(get_result=MagicMock(return_value={
            'resources': [self.instance('g1')], 'next_url': '/v2/resource_instances?limit=1&start=p2'}))
        with patch.object(vpc_manager, '_get_resource_controller_client', return_value=client):
            result = await vpc_manager.list_dns_instances(limit=1)

        client.list_resource_instances.assert_called_once()
        assert result['next_start'] == 'p2' and result['count'] == 1
