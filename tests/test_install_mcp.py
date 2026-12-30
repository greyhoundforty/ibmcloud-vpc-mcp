"""scripts/install_mcp.py registers the server with MCP clients without losing existing config."""

import json
import stat

import pytest

from scripts import install_mcp

KEY = 'api-key-value'


@pytest.fixture
def home(tmp_path):
    for client in ('desktop', 'bob'):
        install_mcp.config_path(client, tmp_path, 'darwin').parent.mkdir(parents=True)
    return tmp_path


def read(client, home):
    return json.loads(install_mcp.config_path(client, home, 'darwin').read_text())


def install(client, home, env=None, **kwargs):
    return install_mcp.install_json(
        client, home, {'IBMCLOUD_API_KEY': KEY} if env is None else env, platform='darwin', **kwargs)


def test_paths(tmp_path):
    assert install_mcp.config_path('desktop', tmp_path, 'darwin') == (
        tmp_path / 'Library/Application Support/Claude/claude_desktop_config.json')
    assert install_mcp.config_path('bob', tmp_path, 'darwin') == tmp_path / '.bob/settings/mcp.json'


@pytest.mark.parametrize('client', ['desktop', 'bob'])
def test_new_entry_runs_the_docker_image(home, client):
    install(client, home)
    entry = read(client, home)['mcpServers']['ibmcloud-vpc']
    assert entry == {
        'command': 'docker',
        'args': ['run', '--rm', '-i', '-e', 'IBMCLOUD_API_KEY', 'ibmcloud-vpc-mcp:latest'],
        'env': {'IBMCLOUD_API_KEY': KEY},
    }


def test_other_settings_and_entry_fields_are_kept_and_backed_up(home):
    path = install_mcp.config_path('bob', home, 'darwin')
    before = {'preferences': {'a': 1}, 'mcpServers': {
        'other': {'command': 'x'},
        'ibmcloud-vpc': {'command': 'old', 'disabled': True,
                         'env': {'IBMCLOUD_API_KEY': 'old-key', 'VPC_MCP_ALLOW_WRITE': 'true'}}}}
    path.write_text(json.dumps(before))
    install('bob', home, env={})
    after = read('bob', home)
    assert after['preferences'] == {'a': 1} and after['mcpServers']['other'] == {'command': 'x'}
    entry = after['mcpServers']['ibmcloud-vpc']
    assert entry['disabled'] is True and entry['command'] == 'docker'
    assert entry['env'] == {'IBMCLOUD_API_KEY': 'old-key', 'VPC_MCP_ALLOW_WRITE': 'true'}
    assert '-e' in entry['args'] and 'VPC_MCP_ALLOW_WRITE' in entry['args']
    backup, = path.parent.glob('mcp.json.bak-*')
    assert json.loads(backup.read_text()) == before
    for written in (path, backup):
        assert stat.S_IMODE(written.stat().st_mode) == 0o600


def test_dry_run_writes_nothing_and_hides_the_key(home):
    message = install('desktop', home, dry_run=True)
    assert KEY not in message and 'ibmcloud-vpc' in message
    assert not install_mcp.config_path('desktop', home, 'darwin').exists()


def test_missing_key_is_an_error(home):
    with pytest.raises(install_mcp.InstallError, match='IBMCLOUD_API_KEY'):
        install('desktop', home, env={})


def test_invalid_json_is_left_alone(home):
    path = install_mcp.config_path('desktop', home, 'darwin')
    path.write_text('{not json')
    with pytest.raises(install_mcp.InstallError, match='not valid JSON'):
        install('desktop', home)
    assert path.read_text() == '{not json'


def test_client_that_is_not_installed_is_skipped(tmp_path):
    assert 'not installed' in install('bob', tmp_path)
    assert not (tmp_path / '.bob').exists()


def test_claude_code_stores_no_key(tmp_path):
    calls = []
    install_mcp.install_code({'IBMCLOUD_API_KEY': KEY}, run=lambda cmd: calls.append(cmd) or 0, which=lambda _: 'x')
    remove, add = calls
    assert remove == ['claude', 'mcp', 'remove', '--scope', 'user', 'ibmcloud-vpc']
    assert add[:7] == ['claude', 'mcp', 'add', '--scope', 'user', 'ibmcloud-vpc', '--']
    assert KEY not in ' '.join(add)
    for name in install_mcp.PASSED_VARS:
        assert name in add
