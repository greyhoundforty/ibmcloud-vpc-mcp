"""
Tests for consistent pagination (limit/start/next_start) and structured tool errors
"""

import json
import pytest
from unittest.mock import MagicMock, Mock, patch

from ibm_cloud_sdk_core import ApiException
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from mcp.types import CallToolRequest, CallToolRequestParams

import utils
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
        assert utils._start_token({'next': {'href': 'https://x/v1/vpcs?limit=50&start=abc%3D'}}) == 'abc='

    def test_no_next_page(self):
        assert utils._start_token({'vpcs': []}) is None
        assert utils._next_start_meta({}) == {}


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


class TestServerErrorResult:
    @pytest.mark.asyncio
    async def test_failed_call_is_flagged_and_structured(self, monkeypatch):
        monkeypatch.setenv('IBMCLOUD_API_KEY', 'test-key')
        server = VPCMCPServer()
        server.ctx.vpc_manager = MagicMock()
        server.ctx.vpc_manager.get_vpc.side_effect = ApiException(404, message='VPC not found')
        handler = server.server.request_handlers[CallToolRequest]

        result = await handler(CallToolRequest(
            method='tools/call',
            params=CallToolRequestParams(name='get_vpc', arguments={'vpc_id': 'v', 'region': 'us-south'})))

        assert result.root.isError is True
        body = json.loads(result.root.content[0].text)
        assert body['error']['status_code'] == 404

    @pytest.mark.asyncio
    async def test_missing_argument_is_flagged_as_error(self):
        server = VPCMCPServer()
        server.ctx.vpc_manager = MagicMock()
        handler = server.server.request_handlers[CallToolRequest]

        result = await handler(CallToolRequest(
            method='tools/call', params=CallToolRequestParams(name='get_vpc', arguments={})))

        # Newer MCP SDKs reject the call during schema validation, older ones reach our handler
        assert result.root.isError is True
