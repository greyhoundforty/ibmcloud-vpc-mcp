"""scripts/desktop_solo.py runs Claude Desktop with only this server, and puts the config back."""

import json

import pytest

from scripts import desktop_solo, install_mcp

ORIGINAL = {'preferences': {'a': 1}, 'mcpServers': {
    'other': {'command': 'x'},
    'ibmcloud-vpc': {'command': 'old', 'env': {'IBMCLOUD_API_KEY': 'key-value'}}}}


class App:
    def __init__(self, path):
        self.path, self.events = path, []

    def quit(self):
        self.events.append('quit')

    def launch(self):
        self.events.append(('launch', sorted(json.loads(self.path.read_text())['mcpServers'])))


@pytest.fixture
def path(tmp_path):
    path = install_mcp.config_path('desktop', tmp_path, 'darwin')
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(ORIGINAL))
    return path


def test_quits_backs_up_writes_one_server_then_launches(path):
    app = App(path)
    desktop_solo.solo(path, {}, app)
    assert app.events == ['quit', ('launch', ['ibmcloud-vpc'])]
    after = json.loads(path.read_text())
    assert after['preferences'] == {'a': 1}
    assert after['mcpServers']['ibmcloud-vpc']['command'] == 'docker'
    assert after['mcpServers']['ibmcloud-vpc']['env'] == {'IBMCLOUD_API_KEY': 'key-value'}
    assert json.loads(desktop_solo.saved_path(path).read_text()) == ORIGINAL


def test_probe_needs_no_key_and_restore_returns_the_original(path):
    app = App(path)
    desktop_solo.solo(path, {}, app, probe=True)
    assert app.events[-1] == ('launch', ['vpc-probe'])
    desktop_solo.solo(path, {'IBMCLOUD_API_KEY': 'k'}, app)  # a second run must not replace the saved original
    desktop_solo.restore(path, app)
    assert json.loads(path.read_text()) == ORIGINAL
    assert not desktop_solo.saved_path(path).exists()


def test_problems_are_found_before_the_app_is_quit(path):
    path.write_text('{not json')
    app = App(path)
    with pytest.raises(install_mcp.InstallError):
        desktop_solo.solo(path, {}, app)
    with pytest.raises(install_mcp.InstallError, match='Nothing to restore'):
        desktop_solo.restore(path, app)
    assert app.events == [] and path.read_text() == '{not json'


@pytest.mark.parametrize('env,expected', [
    ({}, None),
    ({'VPC_MCP_UNPROMPTED_DESTRUCTIVE': 'allow'}, {'VPC_MCP_UNPROMPTED_DESTRUCTIVE': 'allow'}),
])
def test_probe_gets_the_override_only_when_asked_for(path, env, expected):
    desktop_solo.solo(path, env, App(path), probe=True)
    assert json.loads(path.read_text())['mcpServers']['vpc-probe'].get('env') == expected
