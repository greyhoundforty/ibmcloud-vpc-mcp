"""Destructive actions ask the user through MCP elicitation before they run."""

import json
from unittest.mock import AsyncMock

import pytest
from mcp.client import Client
from mcp.types import ElicitResult

import tools
from tools import ToolContext, registry
from tools.prompts import OVERRIDE_ENV_VAR
from tools.registry import WRITE_ENV_VAR
from vpc_mcp_server import VPCMCPServer

ARGS = {'instance_id': 'i-1', 'region': 'us-south', 'confirm': True}
MODES = ['auto', 'legacy']


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv(WRITE_ENV_VAR, 'true')
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)


@pytest.fixture
def server():
    server = VPCMCPServer()
    server.ctx.vpc_manager = AsyncMock()
    server.ctx.storage_manager = AsyncMock()
    server.ctx.vpc_manager.get_instance.return_value = {'name': 'web-1', 'status': 'running'}
    server.ctx.vpc_manager.instance_action.return_value = {'type': 'start'}
    return server


def answering(action, content=None, seen=None):
    async def callback(context, params):
        if seen is not None:
            seen.append(params.message)
        return ElicitResult(action=action, content=content)
    return callback


async def call(server, mode, callback=None, name='delete_instance', arguments=ARGS):
    async with Client(server.server, mode=mode, elicitation_callback=callback) as client:
        return await client.call_tool(name, arguments)


@pytest.mark.parametrize('mode', MODES)
async def test_accept_executes(server, mode):
    seen = []
    result = await call(server, mode, answering('accept', {'approve': True}, seen))
    assert result.structured_content['executed'] is True
    server.ctx.vpc_manager.delete_instance.assert_awaited_once_with('i-1', 'us-south')
    assert len(seen) == 1
    assert 'delete_instance' in seen[0] and 'web-1' in seen[0] and 'us-south' in seen[0]


@pytest.mark.parametrize('mode', MODES)
@pytest.mark.parametrize('action,content', [
    ('decline', None), ('cancel', None), ('accept', {'approve': False}), ('accept', {})])
async def test_anything_but_approval_changes_nothing(server, mode, action, content):
    result = await call(server, mode, answering(action, content))
    assert result.structured_content['executed'] is False
    server.ctx.vpc_manager.delete_instance.assert_not_awaited()


@pytest.mark.parametrize('mode', MODES)
async def test_client_without_prompts_is_refused(server, mode):
    result = await call(server, mode)
    assert result.is_error
    message = json.loads(result.content[0].text)['error']['message']
    assert OVERRIDE_ENV_VAR in message and 'protocol' in message
    server.ctx.vpc_manager.delete_instance.assert_not_awaited()


@pytest.mark.parametrize('mode', MODES)
async def test_override_runs_and_says_no_prompt_was_shown(server, mode, monkeypatch):
    monkeypatch.setenv(OVERRIDE_ENV_VAR, 'allow')
    result = await call(server, mode)
    assert result.structured_content['executed'] is True
    assert 'No prompt' in result.structured_content['approval']


async def test_preview_and_non_destructive_tools_do_not_prompt(server):
    seen = []
    callback = answering('accept', {'approve': True}, seen)
    await call(server, 'auto', callback, arguments={'instance_id': 'i-1', 'region': 'us-south'})
    await call(server, 'auto', callback, name='start_instance')
    assert seen == []


async def test_approval_cannot_be_reused_for_other_arguments(server):
    async with Client(server.server, elicitation_callback=answering('accept', {'approve': True})) as client:
        first = await client.session.call_tool('delete_instance', ARGS, allow_input_required=True)
        key = next(iter(first.input_requests))
        second = await client.session.call_tool(
            'delete_instance', {**ARGS, 'instance_id': 'i-2'}, allow_input_required=True,
            input_responses={key: ElicitResult(action='accept', content={'approve': True})},
            request_state=first.request_state)
    assert second.result_type == 'input_required'
    server.ctx.vpc_manager.delete_instance.assert_not_awaited()


async def test_direct_call_without_a_client_is_refused():
    ctx = ToolContext(vpc_manager=AsyncMock())
    ctx.vpc_manager.get_instance.return_value = {'name': 'web-1'}
    with pytest.raises(ValueError, match=OVERRIDE_ENV_VAR):
        await tools.call_tool(ctx, 'delete_instance', ARGS)
    ctx.vpc_manager.delete_instance.assert_not_awaited()


class ReadOnlyManager:
    """Answers every get_* with an empty resource and records any other call."""

    def __init__(self):
        self.writes = []

    def __getattr__(self, method):
        async def answer(*args, **kwargs):
            if not method.startswith(('get_', 'list_')):
                self.writes.append(method)
            return {}
        return answer


# Updates that only prompt for some changes; test_write_vpn.py covers when they do.
CONDITIONAL = {'update_vpn_gateway_connection', 'update_ike_policy', 'update_ipsec_policy'}
DESTRUCTIVE = sorted(
    name for name, (definition, _) in registry._TOOLS.items()
    if definition.annotations.destructive_hint and name not in CONDITIONAL)


@pytest.mark.parametrize('name', DESTRUCTIVE)
async def test_no_destructive_tool_runs_without_approval(name):
    schema = registry._TOOLS[name][0].input_schema
    arguments = {
        key: ['x'] if schema['properties'][key].get('type') == 'array' else 'x' for key in schema['required']}
    manager = ReadOnlyManager()
    ctx = ToolContext(vpc_manager=manager, storage_manager=manager)
    with pytest.raises(ValueError, match=OVERRIDE_ENV_VAR):
        await tools.call_tool(ctx, name, {**arguments, 'confirm': True})
    assert manager.writes == []
