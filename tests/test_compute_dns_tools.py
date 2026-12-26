"""
Tests for SSH key, image, placement group, dedicated host, bare metal and DNS tools
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from utils import VPCManager


def result_of(payload):
    return MagicMock(get_result=MagicMock(return_value=payload))


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


@pytest.fixture
def service(vpc_manager):
    svc = MagicMock()
    with patch.object(vpc_manager, '_get_vpc_client', return_value=svc):
        yield svc


LISTS = [
    # manager method, SDK method, response key
    ('list_ssh_keys', 'list_keys', 'keys'),
    ('list_images', 'list_images', 'images'),
    ('list_placement_groups', 'list_placement_groups', 'placement_groups'),
    ('list_dedicated_host_groups', 'list_dedicated_host_groups', 'groups'),
    ('list_dedicated_hosts', 'list_dedicated_hosts', 'dedicated_hosts'),
    ('list_bare_metal_servers', 'list_bare_metal_servers', 'bare_metal_servers'),
]

GETS = [
    ('get_ssh_key', 'get_key'),
    ('get_image', 'get_image'),
    ('get_placement_group', 'get_placement_group'),
    ('get_dedicated_host', 'get_dedicated_host'),
    ('get_bare_metal_server', 'get_bare_metal_server'),
]


@pytest.mark.asyncio
@pytest.mark.parametrize('method,sdk_method,key', LISTS)
async def test_list_methods_return_items_with_region(vpc_manager, service, method, sdk_method, key):
    getattr(service, sdk_method).return_value = result_of({key: [{'id': 'x1'}, {'id': 'x2'}]})

    result = await getattr(vpc_manager, method)('us-east')

    assert result['count'] == 2
    assert result[key][0]['region'] == 'us-east'


@pytest.mark.asyncio
@pytest.mark.parametrize('method,sdk_method', GETS)
async def test_get_methods_call_sdk_with_id(vpc_manager, service, method, sdk_method):
    getattr(service, sdk_method).return_value = result_of({'id': 'x1'})

    result = await getattr(vpc_manager, method)('x1', 'us-east')

    getattr(service, sdk_method).assert_called_once_with('x1')
    assert result == {'id': 'x1', 'region': 'us-east'}


@pytest.mark.asyncio
async def test_list_images_defaults_to_private(vpc_manager, service):
    service.list_images.return_value = result_of({'images': []})

    await vpc_manager.list_images('us-east')

    assert service.list_images.call_args.kwargs['visibility'] == 'private'


@pytest.mark.asyncio
async def test_list_images_tool_defaults_to_private():
    manager = MagicMock()
    manager.list_images = AsyncMock(return_value={})

    await tools.call_tool(ToolContext(vpc_manager=manager), 'list_images', {'region': 'us-east'})

    assert manager.list_images.call_args.args[1] == 'private'


class TestDns:
    def dns_client(self, *pages):
        client = MagicMock()
        client.list_dnszones.side_effect = [result_of(p) for p in pages]
        return client

    @pytest.mark.asyncio
    async def test_all_pages_by_default(self, vpc_manager):
        client = self.dns_client(
            {'dnszones': [{'id': 'z1'}, {'id': 'z2'}], 'total_count': 3},
            {'dnszones': [{'id': 'z3'}], 'total_count': 3})
        with patch.object(vpc_manager, '_get_dns_client', return_value=client):
            result = await vpc_manager.list_dns_zones('inst-1')

        assert [z['id'] for z in result['dnszones']] == ['z1', 'z2', 'z3']
        assert 'next_offset' not in result
        assert client.list_dnszones.call_args_list[1].kwargs['offset'] == 2

    @pytest.mark.asyncio
    async def test_single_page_reports_next_offset(self, vpc_manager):
        client = self.dns_client({'dnszones': [{'id': 'z1'}], 'total_count': 5})
        with patch.object(vpc_manager, '_get_dns_client', return_value=client):
            result = await vpc_manager.list_dns_zones('inst-1', limit=1)

        assert result['next_offset'] == 1
        client.list_dnszones.assert_called_once_with('inst-1', limit=1, offset=0)

    @pytest.mark.asyncio
    async def test_last_page_has_no_next_offset(self, vpc_manager):
        client = self.dns_client({'dnszones': [{'id': 'z5'}], 'total_count': 5})
        with patch.object(vpc_manager, '_get_dns_client', return_value=client):
            result = await vpc_manager.list_dns_zones('inst-1', limit=1, offset=4)

        assert 'next_offset' not in result

    @pytest.mark.asyncio
    async def test_list_records_passes_filters(self, vpc_manager):
        client = MagicMock()
        client.list_resource_records.return_value = result_of(
            {'resource_records': [{'id': 'r1'}], 'total_count': 1})
        with patch.object(vpc_manager, '_get_dns_client', return_value=client):
            result = await vpc_manager.list_dns_records('inst-1', 'zone-1', type='A')

        client.list_resource_records.assert_called_once_with('inst-1', 'zone-1', limit=200, offset=0, type='A')
        assert result['zone_id'] == 'zone-1'
        assert result['count'] == 1

    @pytest.mark.asyncio
    async def test_get_zone(self, vpc_manager):
        client = MagicMock()
        client.get_dnszone.return_value = result_of({'id': 'zone-1'})
        with patch.object(vpc_manager, '_get_dns_client', return_value=client):
            assert await vpc_manager.get_dns_zone('inst-1', 'zone-1') == {'id': 'zone-1'}
