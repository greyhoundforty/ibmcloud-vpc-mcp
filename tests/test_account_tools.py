"""
Tests for account-level discovery tools (resource groups)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core import ApiException
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from utils import VPCManager


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


@pytest.fixture
def client(vpc_manager):
    """Patch the Resource Manager client with a MagicMock and return it"""
    svc = MagicMock()
    with patch.object(vpc_manager, '_get_resource_manager_client', return_value=svc):
        yield svc


def result_of(payload):
    return MagicMock(get_result=MagicMock(return_value=payload))


class TestResourceGroupTools:
    def test_registered_with_required_args(self):
        registered = {t.name: t for t in tools.list_tools()}
        assert 'required' not in registered['list_resource_groups'].input_schema
        assert registered['get_resource_group'].input_schema['required'] == ['resource_group_id']

    @pytest.mark.asyncio
    async def test_dispatch_reaches_manager(self):
        manager = MagicMock()
        manager.list_resource_groups = AsyncMock(return_value={'resource_groups': []})
        manager.get_resource_group = AsyncMock(return_value={'id': 'rg-1'})
        ctx = ToolContext(vpc_manager=manager)

        await tools.call_tool(ctx, 'list_resource_groups', {'name': 'prod'})
        await tools.call_tool(ctx, 'get_resource_group', {'resource_group_id': 'rg-1'})

        manager.list_resource_groups.assert_awaited_once_with('prod', None)
        manager.get_resource_group.assert_awaited_once_with('rg-1')

    @pytest.mark.asyncio
    async def test_list_sends_only_given_filters(self, vpc_manager, client):
        client.list_resource_groups.return_value = result_of({'resources': [{'id': 'rg-1'}, {'id': 'rg-2'}]})

        result = await vpc_manager.list_resource_groups()
        await vpc_manager.list_resource_groups(name='prod', default=False)

        assert result == {'resource_groups': [{'id': 'rg-1'}, {'id': 'rg-2'}], 'count': 2}
        assert client.list_resource_groups.call_args_list[0].kwargs == {}
        assert client.list_resource_groups.call_args_list[1].kwargs == {'name': 'prod', 'default': False}

    @pytest.mark.asyncio
    async def test_get_and_api_errors(self, vpc_manager, client):
        client.get_resource_group.return_value = result_of({'id': 'rg-1', 'name': 'prod'})
        assert (await vpc_manager.get_resource_group('rg-1'))['name'] == 'prod'
        client.get_resource_group.assert_called_once_with('rg-1')

        client.list_resource_groups.side_effect = ApiException(403, message='forbidden')
        with pytest.raises(ApiException):
            await vpc_manager.list_resource_groups()
