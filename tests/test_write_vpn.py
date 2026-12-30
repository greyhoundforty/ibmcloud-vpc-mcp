"""Site-to-site VPN write tools: request payloads, mode checks, psk masking and prompts."""

import base64
import hashlib
import json

import ibm_vpc
import pytest
from ibm_cloud_sdk_core import ApiException, DetailedResponse
from ibm_cloud_sdk_core.authenticators import NoAuthAuthenticator
from mcp.client import Client
from mcp.types import ElicitResult

import tools
from tools import ToolContext
from tools.prompts import OVERRIDE_ENV_VAR
from tools.registry import WRITE_ENV_VAR
from utils import VPCManager
from vpc_mcp_server import VPCMCPServer

SECRET = 'S3cret-psk-value'
R = 'us-south'


class Api:
    """The real SDK client with `send` replaced: records requests and answers GETs from `resources`."""

    def __init__(self):
        self.requests = []
        self.resources = {}
        self.service = ibm_vpc.VpcV1(version='2026-01-01', authenticator=NoAuthAuthenticator())
        self.service.set_service_url('https://example.test/v1')
        self.service.send = self.send
        self.manager = VPCManager(NoAuthAuthenticator())
        self.manager.vpc_clients[R] = self.service
        self.ctx = ToolContext(vpc_manager=self.manager)

    def send(self, request, **kwargs):
        method = request['method']
        path = request['url'].split('/v1', 1)[1]
        data = request.get('data')
        body = json.loads(data) if data else None
        if method == 'GET':
            response = self.resources.get(path, {})
        else:
            self.requests.append((method, path, body))
            response = None if method in ('PUT', 'DELETE') else {'id': 'new-1', **(body or {})}
        return DetailedResponse(response=json.loads(json.dumps(response)), status_code=200)

    async def call(self, tool, /, **arguments):
        return await tools.call_tool(self.ctx, tool, {'region': R, **arguments})


@pytest.fixture(autouse=True)
def write_on(monkeypatch):
    monkeypatch.setenv(WRITE_ENV_VAR, 'true')


@pytest.fixture
def api():
    api = Api()
    api.resources['/vpn_gateways/gw-r'] = {'id': 'gw-r', 'name': 'route-gw', 'mode': 'route'}
    api.resources['/vpn_gateways/gw-p'] = {'id': 'gw-p', 'name': 'policy-gw', 'mode': 'policy'}
    for gateway in ('gw-r', 'gw-p'):
        api.resources[f'/vpn_gateways/{gateway}/connections/c-1'] = {
            'id': 'c-1', 'name': 'to-office', 'psk': SECRET, 'admin_state_up': True}
        api.resources[f'/vpn_gateways/{gateway}/connections'] = {
            'connections': [{'id': 'c-1', 'name': 'to-office', 'psk': SECRET}]}
    for kind in ('ike', 'ipsec'):
        api.resources[f'/{kind}_policies/p-1'] = {
            'id': 'p-1', 'name': 'custom', 'encryption_algorithm': 'aes256', 'authentication_algorithm': 'sha256'}
        api.resources[f'/{kind}_policies/p-1/connections'] = {'connections': [{'id': 'c-1', 'name': 'to-office'}]}
    return api


CREATES = [
    ('create_vpn_gateway', {'subnet_id': 's-1', 'mode': 'route', 'name': 'gw'},
     '/vpn_gateways', {'subnet': {'id': 's-1'}, 'mode': 'route', 'name': 'gw'}),
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-r', 'peer_address': '203.0.113.5', 'psk': SECRET, 'ike_policy_id': 'ik',
      'ipsec_policy_id': 'ip', 'dpd_action': 'restart', 'dpd_interval': 2, 'dpd_timeout': 10,
      'distribute_traffic': True},
     '/vpn_gateways/gw-r/connections',
     {'peer': {'address': '203.0.113.5'}, 'psk': SECRET, 'ike_policy': {'id': 'ik'},
      'ipsec_policy': {'id': 'ip'}, 'dead_peer_detection': {'action': 'restart', 'interval': 2, 'timeout': 10},
      'distribute_traffic': True}),
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-p', 'peer_fqdn': 'vpn.example.com', 'psk': SECRET,
      'local_cidrs': ['10.0.0.0/24'], 'peer_cidrs': ['192.168.0.0/24']},
     '/vpn_gateways/gw-p/connections',
     {'peer': {'fqdn': 'vpn.example.com', 'cidrs': ['192.168.0.0/24']}, 'psk': SECRET,
      'local': {'cidrs': ['10.0.0.0/24']}}),
    ('create_ike_policy',
     {'authentication_algorithm': 'sha256', 'dh_group': 14, 'encryption_algorithm': 'aes256', 'ike_version': 2,
      'key_lifetime': 28800, 'name': 'ike-1', 'resource_group_id': 'rg'},
     '/ike_policies',
     {'authentication_algorithm': 'sha256', 'dh_group': 14, 'encryption_algorithm': 'aes256', 'ike_version': 2,
      'key_lifetime': 28800, 'name': 'ike-1', 'resource_group': {'id': 'rg'}}),
    ('create_ipsec_policy',
     {'authentication_algorithm': 'disabled', 'encryption_algorithm': 'aes256gcm16', 'pfs': 'group_19'},
     '/ipsec_policies',
     {'authentication_algorithm': 'disabled', 'encryption_algorithm': 'aes256gcm16', 'pfs': 'group_19'}),
]


@pytest.mark.parametrize('name,arguments,path,body', CREATES)
async def test_create_previews_then_posts_the_payload(api, name, arguments, path, body):
    preview = await api.call(name, **arguments)
    assert preview['executed'] is False and api.requests == []
    result = await api.call(name, confirm=True, **arguments)
    assert api.requests == [('POST', path, body)]
    assert result['executed'] is True
    assert SECRET not in json.dumps([preview, result])


@pytest.mark.parametrize('name,arguments,path,body', [
    ('update_vpn_gateway', {'vpn_gateway_id': 'gw-r', 'name': 'new'}, '/vpn_gateways/gw-r', {'name': 'new'}),
    ('update_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', 'psk': SECRET},
     '/vpn_gateways/gw-r/connections/c-1', {'psk': SECRET}),
    ('update_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', 'admin_state_up': False, 'peer_address': '203.0.113.9'},
     '/vpn_gateways/gw-r/connections/c-1', {'admin_state_up': False, 'peer': {'address': '203.0.113.9'}}),
    ('update_ike_policy', {'ike_policy_id': 'p-1', 'dh_group': 19}, '/ike_policies/p-1', {'dh_group': 19}),
    ('update_ipsec_policy', {'ipsec_policy_id': 'p-1', 'pfs': 'group_19'}, '/ipsec_policies/p-1',
     {'pfs': 'group_19'}),
])
async def test_update_previews_then_patches(api, name, arguments, path, body):
    preview = await api.call(name, **arguments)
    assert preview['executed'] is False and api.requests == []
    result = await api.call(name, confirm=True, **arguments)
    assert api.requests == [('PATCH', path, body)]
    assert SECRET not in json.dumps([preview, result])


@pytest.mark.parametrize('name,arguments,path', [
    ('delete_vpn_gateway', {'vpn_gateway_id': 'gw-r'}, '/vpn_gateways/gw-r'),
    ('delete_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1'},
     '/vpn_gateways/gw-r/connections/c-1'),
    ('delete_ike_policy', {'ike_policy_id': 'p-1'}, '/ike_policies/p-1'),
    ('delete_ipsec_policy', {'ipsec_policy_id': 'p-1'}, '/ipsec_policies/p-1'),
])
async def test_delete_previews_then_deletes(api, name, arguments, path):
    preview = await api.call(name, **arguments)
    assert preview['executed'] is False and api.requests == []
    assert preview['name']
    result = await api.call(name, confirm=True, **arguments)
    assert api.requests == [('DELETE', path, None)]
    assert result['result'] == {'deleted': True}


async def test_gateway_delete_preview_lists_its_connections(api):
    preview = await api.call('delete_vpn_gateway', vpn_gateway_id='gw-r')
    assert preview['connections'] == [{'id': 'c-1', 'name': 'to-office'}]


@pytest.mark.parametrize('side', ['local', 'peer'])
async def test_add_cidr(api, side):
    arguments = {'vpn_gateway_id': 'gw-p', 'connection_id': 'c-1', 'cidr': '10.1.0.0/24'}
    name = f'add_vpn_gateway_connection_{side}_cidr'
    assert (await api.call(name, **arguments))['executed'] is False
    await api.call(name, confirm=True, **arguments)
    assert api.requests == [('PUT', f'/vpn_gateways/gw-p/connections/c-1/{side}/cidrs/10.1.0.0%2F24', None)]


@pytest.mark.parametrize('name,arguments,message', [
    ('create_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'psk': SECRET}, 'exactly one of peer'),
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-r', 'psk': SECRET, 'peer_address': '1.2.3.4', 'peer_fqdn': 'a.b'}, 'exactly one of peer'),
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-p', 'psk': SECRET, 'peer_address': '1.2.3.4'}, 'local_cidrs and peer_cidrs'),
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-r', 'psk': SECRET, 'peer_address': '1.2.3.4', 'peer_cidrs': ['10.0.0.0/8']},
     'policy-mode'),
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-p', 'psk': SECRET, 'peer_address': '1.2.3.4', 'local_cidrs': ['10.0.0.0/24'],
      'peer_cidrs': ['10.1.0.0/24'], 'distribute_traffic': True}, 'route-mode'),
    ('update_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-p', 'connection_id': 'c-1', 'distribute_traffic': True}, 'route-mode'),
    ('update_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1'}, 'something to change'),
    ('update_ike_policy', {'ike_policy_id': 'p-1'}, 'something to change'),
    ('add_vpn_gateway_connection_local_cidr',
     {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', 'cidr': '10.0.0.0/24'}, 'policy-mode'),
    ('create_ipsec_policy',
     {'authentication_algorithm': 'sha256', 'encryption_algorithm': 'aes256gcm16', 'pfs': 'group_19'}, 'gcm'),
    ('update_ipsec_policy', {'ipsec_policy_id': 'p-1', 'encryption_algorithm': 'aes256gcm16'}, 'gcm'),
])
async def test_invalid_requests_send_nothing(api, name, arguments, message):
    with pytest.raises(ValueError, match=message):
        await api.call(name, confirm=True, **arguments)
    assert api.requests == []


@pytest.mark.parametrize('name,arguments', [
    ('get_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1'}),
    ('list_vpn_gateway_connections', {'vpn_gateway_id': 'gw-r'}),
])
async def test_reads_mask_the_key(api, name, arguments):
    result = json.dumps(await api.call(name, **arguments))
    assert SECRET not in result and '"psk": "********"' in result


# ---------------------------------------------------------------------------
# Through the server: prompts and error text
# ---------------------------------------------------------------------------

async def prompted(api, name, arguments, action='accept'):
    """Call a tool through a client that answers prompts; return the result and the prompts shown."""
    server = VPCMCPServer()
    server.ctx = api.ctx
    server._ensure_managers = lambda: None
    seen = []

    async def answer(context, params):
        seen.append(params.message)
        return ElicitResult(action=action, content={'approve': True})

    async with Client(server.server, elicitation_callback=answer) as client:
        result = await client.call_tool(name, {'region': R, 'confirm': True, **arguments})
    return result, seen


@pytest.mark.parametrize('change', [
    {'admin_state_up': False}, {'peer_address': '1.2.3.4'}, {'psk': SECRET}, {'ike_policy_id': 'x'},
    {'ipsec_policy_id': 'x'}])
async def test_disruptive_connection_updates_prompt_without_showing_the_key(api, change, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    arguments = {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', **change}
    result, seen = await prompted(api, 'update_vpn_gateway_connection', arguments, action='decline')
    assert len(seen) == 1 and SECRET not in seen[0]
    assert result.structured_content['executed'] is False and api.requests == []


@pytest.mark.parametrize('change', [{'name': 'n'}, {'admin_state_up': True}, {'dpd_interval': 5}])
async def test_harmless_connection_updates_do_not_prompt(api, change, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    arguments = {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', **change}
    result, seen = await prompted(api, 'update_vpn_gateway_connection', arguments)
    assert seen == [] and result.structured_content['executed'] is True


@pytest.mark.parametrize('kind', ['ike', 'ipsec'])
async def test_policy_update_prompts_only_when_in_use(api, kind, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    arguments = {f'{kind}_policy_id': 'p-1', 'key_lifetime': 3600}
    _, seen = await prompted(api, f'update_{kind}_policy', arguments)
    assert len(seen) == 1 and 'to-office' in seen[0]
    api.resources[f'/{kind}_policies/p-1/connections'] = {'connections': []}
    _, seen = await prompted(api, f'update_{kind}_policy', arguments)
    assert seen == []


@pytest.mark.parametrize('arguments', [
    {'psk': 12345678901}, {'psk': SECRET, 'peer_address': '1.2.3.4', 'peer_fqdn': 'x'}])
async def test_errors_do_not_repeat_the_key(api, arguments):
    result, _ = await prompted(api, 'create_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', **arguments})
    assert result.is_error
    assert str(arguments['psk']) not in result.content[0].text


# ---------------------------------------------------------------------------
# Review findings
# ---------------------------------------------------------------------------

AWKWARD = 'qu"ote\\back-sl\u00e4sh-SECRET'


@pytest.mark.parametrize('secret', [SECRET, AWKWARD])
async def test_api_errors_leak_the_key_to_neither_client_nor_log(api, secret, caplog):
    def fail(request, **kwargs):
        if request['method'] == 'GET':
            return api.send(request)
        raise ApiException(400, message=f'psk {secret} invalid')

    api.service.send = fail
    result, _ = await prompted(api, 'create_vpn_gateway_connection',
                               {'vpn_gateway_id': 'gw-r', 'peer_address': '1.2.3.4', 'psk': secret})
    assert result.is_error
    text = result.content[0].text + caplog.text
    assert 'SECRET' not in text and 'S3cret' not in text


@pytest.mark.parametrize('secret', [AWKWARD, 12345678901])
async def test_schema_errors_do_not_repeat_awkward_keys(api, secret):
    arguments = {'vpn_gateway_id': 'gw-r', 'psk': [secret]}
    result, _ = await prompted(api, 'create_vpn_gateway_connection', arguments)
    assert result.is_error and 'SECRET' not in result.content[0].text
    assert '12345678901' not in result.content[0].text


async def rounds(api, name, arguments, between=lambda: None):
    """Ask for approval, then answer it twice by hand; return both answers' results."""
    server = VPCMCPServer()
    server.ctx = api.ctx
    server._ensure_managers = lambda: None
    arguments = {'region': R, 'confirm': True, **arguments}

    async def unused(context, params):
        return ElicitResult(action='cancel')

    async with Client(server.server, elicitation_callback=unused) as client:
        first = await client.session.call_tool(name, arguments, allow_input_required=True)
        between()
        answer = {
            'input_responses': {key: ElicitResult(action='accept', content={'approve': True})
                                for key in first.input_requests},
            'request_state': first.request_state, 'allow_input_required': True}
        results = [await client.session.call_tool(name, arguments, **answer) for _ in range(2)]
    return first, results


async def test_one_approval_runs_the_action_once(api, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    _, (once, again) = await rounds(api, 'delete_vpn_gateway', {'vpn_gateway_id': 'gw-r'})
    assert once.structured_content['executed'] is True
    assert again.result_type == 'input_required'
    assert len(api.requests) == 1


async def test_a_changed_resource_is_asked_about_again(api, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)

    def add_connection():
        api.resources['/vpn_gateways/gw-r/connections'] = {'connections': [{'id': 'c-2', 'name': 'new'}]}

    _, (once, _) = await rounds(api, 'delete_vpn_gateway', {'vpn_gateway_id': 'gw-r'}, add_connection)
    assert once.result_type == 'input_required' and api.requests == []


async def test_a_status_change_alone_does_not_ask_again(api, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    connection = api.resources['/vpn_gateways/gw-r/connections/c-1']

    def flap():
        connection['status'] = 'down'

    _, (once, _) = await rounds(api, 'delete_vpn_gateway_connection',
                                {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1'}, flap)
    assert once.structured_content['executed'] is True


async def test_request_state_does_not_hold_a_guessable_hash_of_the_key(api, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    name = 'update_vpn_gateway_connection'
    arguments = {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', 'psk': SECRET}
    first, _ = await rounds(api, name, arguments)
    plain = hashlib.sha256(json.dumps(
        [name, {'region': R, 'confirm': True, **arguments}], sort_keys=True).encode()).hexdigest()
    payload = base64.urlsafe_b64decode(first.request_state.split('.')[0]).decode()
    assert plain not in payload


@pytest.mark.parametrize('name,arguments,effect', [
    ('delete_vpn_gateway', {'vpn_gateway_id': 'gw-r'}, 'stop carrying traffic'),
    ('update_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', 'psk': SECRET},
     'drop the tunnel'),
])
async def test_prompt_states_the_effect(api, name, arguments, effect, monkeypatch):
    monkeypatch.delenv(OVERRIDE_ENV_VAR, raising=False)
    _, seen = await prompted(api, name, arguments, action='decline')
    assert effect in seen[0] and 'confirm=true' not in seen[0]


@pytest.mark.parametrize('name,arguments', [
    ('create_vpn_gateway_connection',
     {'vpn_gateway_id': 'gw-r', 'peer_address': '1.2.3.4', 'psk': SECRET, 'dpd_interval': 30, 'dpd_timeout': 10}),
    ('update_vpn_gateway_connection', {'vpn_gateway_id': 'gw-r', 'connection_id': 'c-1', 'dpd_interval': 30}),
])
async def test_dead_peer_timeout_cannot_be_below_the_interval(api, name, arguments):
    api.resources['/vpn_gateways/gw-r/connections/c-1']['dead_peer_detection'] = {'interval': 2, 'timeout': 10}
    with pytest.raises(ValueError, match='dpd_timeout'):
        await api.call(name, confirm=True, **arguments)
    assert api.requests == []
