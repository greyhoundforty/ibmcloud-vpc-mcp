"""
Tests for analyze_unused_resources
"""

import pytest
from unittest.mock import MagicMock, Mock, patch

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

from utils import VPCManager


def result_of(payload):
    return MagicMock(get_result=MagicMock(return_value=payload))


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


def make_service(reserved_ips_by_subnet=None):
    """A fake regional client: vpc-1 has a default ACL/SG plus one of each unused resource."""
    reserved_ips_by_subnet = reserved_ips_by_subnet or {'sn-used': 3, 'sn-empty': 0}
    svc = MagicMock()
    svc.list_vpcs.return_value = result_of({'vpcs': [{
        'id': 'vpc-1', 'default_network_acl': {'id': 'acl-default'},
        'default_security_group': {'id': 'sg-default'}}]})
    svc.list_volumes.return_value = result_of({'volumes': [
        {'id': 'vol-1', 'name': 'orphan', 'capacity': 100, 'profile': {'name': 'general-purpose'},
         'zone': {'name': 'us-south-1'}},
        {'id': 'vol-2', 'name': 'orphan2', 'capacity': 50, 'profile': {'name': '5iops-tier'},
         'zone': {'name': 'us-south-2'}}]})
    svc.list_floating_ips.return_value = result_of({'floating_ips': [
        {'id': 'fip-1', 'address': '1.2.3.4'},
        {'id': 'fip-2', 'address': '5.6.7.8', 'target': {'id': 'nic-1'}}]})
    svc.list_instances.return_value = result_of({'instances': [
        {'id': 'i-1', 'name': 'off', 'status': 'stopped'},
        {'id': 'i-2', 'name': 'on', 'status': 'running'}]})
    svc.list_subnets.return_value = result_of({'subnets': [
        {'id': 'sn-used', 'public_gateway': {'id': 'pgw-used'}},
        {'id': 'sn-empty'}]})
    svc.list_subnet_reserved_ips.side_effect = lambda subnet_id, **kw: result_of(
        {'reserved_ips': [], 'total_count': reserved_ips_by_subnet[subnet_id]})
    svc.list_public_gateways.return_value = result_of({'public_gateways': [
        {'id': 'pgw-used', 'vpc': {'id': 'vpc-1'}}, {'id': 'pgw-idle', 'vpc': {'id': 'vpc-1'}},
        {'id': 'pgw-other-vpc', 'vpc': {'id': 'vpc-2'}}]})
    svc.list_network_acls.return_value = result_of({'network_acls': [
        {'id': 'acl-default', 'vpc': {'id': 'vpc-1'}, 'subnets': []},
        {'id': 'acl-used', 'vpc': {'id': 'vpc-1'}, 'subnets': [{'id': 'sn-used'}]},
        {'id': 'acl-idle', 'vpc': {'id': 'vpc-1'}, 'subnets': []}]})
    svc.list_security_groups.return_value = result_of({'security_groups': [
        {'id': 'sg-default', 'vpc': {'id': 'vpc-1'}, 'targets': []},
        {'id': 'sg-used', 'vpc': {'id': 'vpc-1'}, 'targets': [{'id': 'nic-1'}]},
        {'id': 'sg-idle', 'vpc': {'id': 'vpc-1'}, 'targets': []}]})
    return svc


def ids(items):
    return [i['id'] for i in items]


@pytest.mark.asyncio
async def test_reports_each_kind_of_unused_resource(vpc_manager):
    with patch.object(vpc_manager, '_get_vpc_client', return_value=make_service()):
        result = await vpc_manager.analyze_unused_resources('us-south')

    findings = result['findings']
    assert ids(findings['unattached_volumes']) == ['vol-1', 'vol-2']
    assert ids(findings['unbound_floating_ips']) == ['fip-1']
    assert ids(findings['stopped_instances']) == ['i-1']
    assert ids(findings['empty_subnets']) == ['sn-empty']
    assert ids(findings['unused_public_gateways']) == ['pgw-idle', 'pgw-other-vpc']
    assert ids(findings['unused_network_acls']) == ['acl-idle']
    assert ids(findings['unused_security_groups']) == ['sg-idle']
    assert result['summary']['unattached_volume_capacity_gb'] == 150
    assert result['summary']['total_findings'] == 9


@pytest.mark.asyncio
async def test_vpc_filter_is_sent_to_api_and_limits_gateways(vpc_manager):
    service = make_service()
    with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
        result = await vpc_manager.analyze_unused_resources('us-south', vpc_id='vpc-1')

    assert service.list_subnets.call_args.kwargs['vpc_id'] == 'vpc-1'
    assert service.list_instances.call_args.kwargs['vpc_id'] == 'vpc-1'
    assert service.list_security_groups.call_args.kwargs['vpc_id'] == 'vpc-1'
    assert ids(result['findings']['unused_public_gateways']) == ['pgw-idle']
    assert result['vpc_filter'] == 'vpc-1'


@pytest.mark.asyncio
async def test_clean_region_has_no_findings(vpc_manager):
    service = make_service({'sn-used': 3, 'sn-empty': 1})
    service.list_volumes.return_value = result_of({'volumes': []})
    service.list_floating_ips.return_value = result_of({'floating_ips': []})
    service.list_instances.return_value = result_of({'instances': []})
    service.list_public_gateways.return_value = result_of({'public_gateways': []})
    service.list_network_acls.return_value = result_of({'network_acls': []})
    service.list_security_groups.return_value = result_of({'security_groups': []})
    with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
        result = await vpc_manager.analyze_unused_resources('us-south')

    assert result['summary']['total_findings'] == 0
