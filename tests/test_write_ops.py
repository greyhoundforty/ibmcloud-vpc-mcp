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

WRITE_TOOLS = ['start_instance', 'stop_instance', 'reboot_instance', 'delete_instance']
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


@pytest.mark.parametrize('name', WRITE_TOOLS)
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
    assert by_name['start_instance'].annotations.destructive_hint is False
    for name in ('stop_instance', 'reboot_instance', 'delete_instance'):
        assert by_name[name].annotations.destructive_hint is True
    for name in WRITE_TOOLS:
        props = by_name[name].input_schema['properties']
        assert 'confirm' in props and 'dry_run' in props
        assert 'confirm' not in by_name[name].input_schema['required']


@pytest.mark.parametrize('name', WRITE_TOOLS)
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
