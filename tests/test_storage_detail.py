"""
Tests for the backup/file share/snapshot detail tools and the backup coverage and orphaned snapshot analyses
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from utils import VPCManager


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


def result_of(payload):
    return MagicMock(get_result=MagicMock(return_value=payload))


# (tool, arguments, manager method, expected positional args)
TOOL_CALLS = [
    ('get_backup_policy', {'backup_policy_id': 'bp', 'region': 'r'}, 'get_backup_policy', ('bp', 'r')),
    ('get_backup_policy_plan', {'backup_policy_id': 'bp', 'plan_id': 'pl', 'region': 'r'},
     'get_backup_policy_plan', ('bp', 'pl', 'r')),
    ('get_backup_policy_job', {'backup_policy_id': 'bp', 'job_id': 'j', 'region': 'r'},
     'get_backup_policy_job', ('bp', 'j', 'r')),
    ('analyze_backup_coverage', {'region': 'r'}, 'analyze_backup_coverage', ('r',)),
    ('list_share_mount_targets', {'share_id': 's', 'region': 'r', 'name': 'n', 'limit': 5, 'start': 't'},
     'list_share_mount_targets', ('s', 'r', 'n', 5, 't')),
    ('get_share_mount_target', {'share_id': 's', 'mount_target_id': 'm', 'region': 'r'},
     'get_share_mount_target', ('s', 'm', 'r')),
    ('list_share_snapshots', {'share_id': 's', 'region': 'r', 'backup_policy_plan_id': 'pl', 'name': 'n',
                              'limit': 5, 'start': 't'},
     'list_share_snapshots', ('s', 'r', 'pl', 'n', 5, 't')),
    ('get_share_snapshot', {'share_id': 's', 'snapshot_id': 'sn', 'region': 'r'},
     'get_share_snapshot', ('s', 'sn', 'r')),
    ('get_share_source', {'share_id': 's', 'region': 'r'}, 'get_share_source', ('s', 'r')),
    ('list_share_accessor_bindings', {'share_id': 's', 'region': 'r', 'limit': 5, 'start': 't'},
     'list_share_accessor_bindings', ('s', 'r', 5, 't')),
    ('get_share_profile', {'name': 'dp2', 'region': 'r'}, 'get_share_profile', ('dp2', 'r')),
    ('get_volume_profile', {'name': 'general-purpose', 'region': 'r'}, 'get_volume_profile',
     ('general-purpose', 'r')),
    ('list_snapshot_clones', {'snapshot_id': 'sn', 'region': 'r'}, 'list_snapshot_clones', ('sn', 'r')),
    ('get_snapshot_clone', {'snapshot_id': 'sn', 'zone_name': 'z', 'region': 'r'},
     'get_snapshot_clone', ('sn', 'z', 'r')),
    ('list_snapshot_consistency_groups', {'region': 'r', 'resource_group_id': 'rg', 'name': 'n',
                                          'backup_policy_plan_id': 'pl', 'limit': 5, 'start': 't'},
     'list_snapshot_consistency_groups', ('r', 'rg', 'n', 'pl', 5, 't')),
    ('get_snapshot_consistency_group', {'consistency_group_id': 'cg', 'region': 'r'},
     'get_snapshot_consistency_group', ('cg', 'r')),
    ('analyze_orphaned_snapshots', {'region': 'r', 'min_age_days': 30}, 'analyze_orphaned_snapshots', ('r', 30)),
]


@pytest.mark.parametrize('tool,arguments,method,expected', TOOL_CALLS, ids=[c[0] for c in TOOL_CALLS])
async def test_tool_passes_arguments_to_manager(tool, arguments, method, expected):
    ctx = ToolContext(vpc_manager=AsyncMock())

    await tools.call_tool(ctx, tool, arguments)

    getattr(ctx.vpc_manager, method).assert_awaited_once_with(*expected)


async def test_orphaned_snapshots_default_age_is_90_days():
    ctx = ToolContext(vpc_manager=AsyncMock())

    await tools.call_tool(ctx, 'analyze_orphaned_snapshots', {'region': 'r'})

    ctx.vpc_manager.analyze_orphaned_snapshots.assert_awaited_once_with('r', 90)


class TestManagerSdkCalls:
    # (manager call, SDK method, SDK positional args, SDK keyword args, SDK response, result key)
    CASES = [
        (lambda m: m.get_backup_policy('bp', 'us-south'), 'get_backup_policy', ('bp',), {}, {'id': 'bp'}, None),
        (lambda m: m.get_backup_policy_plan('bp', 'pl', 'us-south'), 'get_backup_policy_plan',
         ('bp', 'pl'), {}, {'id': 'pl'}, None),
        (lambda m: m.get_backup_policy_job('bp', 'j', 'us-south'), 'get_backup_policy_job',
         ('bp', 'j'), {}, {'id': 'j'}, None),
        (lambda m: m.get_share_mount_target('s', 'mt', 'us-south'), 'get_share_mount_target',
         ('s', 'mt'), {}, {'id': 'mt'}, None),
        (lambda m: m.get_share_snapshot('s', 'sn', 'us-south'), 'get_share_snapshot',
         ('s', 'sn'), {}, {'id': 'sn'}, None),
        (lambda m: m.get_share_source('s', 'us-south'), 'get_share_source', ('s',), {}, {'id': 'src'}, None),
        (lambda m: m.get_share_profile('dp2', 'us-south'), 'get_share_profile', ('dp2',), {}, {'name': 'dp2'}, None),
        (lambda m: m.get_volume_profile('gp', 'us-south'), 'get_volume_profile', ('gp',), {}, {'name': 'gp'}, None),
        (lambda m: m.get_snapshot_clone('sn', 'us-south-2', 'us-south'), 'get_snapshot_clone',
         ('sn', 'us-south-2'), {}, {'zone': {'name': 'us-south-2'}}, None),
        (lambda m: m.get_snapshot_consistency_group('cg', 'us-south'), 'get_snapshot_consistency_group',
         ('cg',), {}, {'id': 'cg'}, None),
    ]

    @pytest.mark.parametrize('call,sdk_method,sdk_args,sdk_kwargs,response,_', CASES,
                             ids=[c[1] for c in CASES])
    async def test_get_calls(self, vpc_manager, call, sdk_method, sdk_args, sdk_kwargs, response, _):
        service = MagicMock()
        getattr(service, sdk_method).return_value = result_of(dict(response))
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await call(vpc_manager)

        getattr(service, sdk_method).assert_called_once_with(*sdk_args, **sdk_kwargs)
        assert result == {**response, 'region': 'us-south'}

    async def test_list_share_mount_targets_filters_and_context(self, vpc_manager):
        service = MagicMock()
        service.list_share_mount_targets.return_value = result_of({'mount_targets': [{'id': 'mt'}]})
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_share_mount_targets('s', 'us-south', name='n')

        service.list_share_mount_targets.assert_called_once_with('s', name='n', limit=100)
        assert result['share_id'] == 's' and result['mount_targets'][0]['region'] == 'us-south'

    async def test_list_share_snapshots_and_accessor_bindings(self, vpc_manager):
        service = MagicMock()
        service.list_share_snapshots.return_value = result_of({'snapshots': [{'id': 'x'}]})
        service.list_share_accessor_bindings.return_value = result_of({'accessor_bindings': []})
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            snaps = await vpc_manager.list_share_snapshots('s', 'us-south', backup_policy_plan_id='pl')
            bindings = await vpc_manager.list_share_accessor_bindings('s', 'us-south')

        service.list_share_snapshots.assert_called_once_with('s', backup_policy_plan_id='pl', limit=100)
        service.list_share_accessor_bindings.assert_called_once_with('s', limit=100)
        assert snaps['count'] == 1 and bindings['count'] == 0

    async def test_snapshot_clones_are_not_paginated(self, vpc_manager):
        service = MagicMock()
        service.list_snapshot_clones.return_value = result_of({'clones': [{'zone': {'name': 'z'}}]})
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            result = await vpc_manager.list_snapshot_clones('sn', 'us-south')

        service.list_snapshot_clones.assert_called_once_with('sn')
        assert result['snapshot_id'] == 'sn' and result['count'] == 1

    async def test_list_consistency_groups_sends_only_given_filters(self, vpc_manager):
        service = MagicMock()
        service.list_snapshot_consistency_groups.return_value = result_of({'snapshot_consistency_groups': []})
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.list_snapshot_consistency_groups('us-south', name='n')

        service.list_snapshot_consistency_groups.assert_called_once_with(name='n', limit=100)


def service_with(**lists):
    """A fake regional client whose list_* calls return the given payloads (filtered by plan id where given)."""
    service = MagicMock()
    for method, key in (('list_backup_policies', 'backup_policies'), ('list_volumes', 'volumes'),
                        ('list_shares', 'shares')):
        service_payload = lists.get(key, [])
        getattr(service, method).side_effect = lambda payload=service_payload, key=key, **kw: result_of(
            {key: payload})
    snapshots = lists.get('snapshots', [])
    by_plan = lists.get('snapshots_by_plan', {})

    def list_snapshots(**kwargs):
        plan = kwargs.get('backup_policy_plan_id')
        return result_of({'snapshots': by_plan.get(plan, []) if plan else snapshots})
    service.list_snapshots.side_effect = list_snapshots
    return service


class TestBackupCoverage:
    POLICIES = [
        {'id': 'bp-vol', 'name': 'daily-volumes', 'match_resource_type': 'volume', 'match_user_tags': ['Backup:Daily']},
        {'id': 'bp-share', 'name': 'share-policy', 'match_resource_type': 'share', 'match_user_tags': ['backup:share']},
        {'id': 'bp-inst', 'name': 'instance-policy', 'match_resource_type': 'instance', 'match_user_tags': ['x']},
    ]

    async def test_finds_uncovered_volumes_and_shares(self, vpc_manager):
        service = service_with(
            backup_policies=self.POLICIES,
            volumes=[
                {'id': 'v1', 'name': 'covered', 'capacity': 100, 'user_tags': ['backup:daily'],
                 'zone': {'name': 'z1'}, 'attachment_state': 'attached'},
                {'id': 'v2', 'name': 'bare', 'capacity': 50, 'zone': {'name': 'z1'},
                 'attachment_state': 'unattached'},
                {'id': 'v3', 'name': 'wrong-tag', 'capacity': 10, 'user_tags': ['env:dev']},
            ],
            shares=[{'id': 'sh1', 'name': 'fs', 'size': 200, 'user_tags': ['x'], 'zone': {'name': 'z1'}}],
        )
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            report = await vpc_manager.analyze_backup_coverage('us-south')

        volumes = report['volumes']
        assert (volumes['total'], volumes['covered'], volumes['uncovered']) == (3, 1, 2)
        assert [v['id'] for v in volumes['uncovered_resources']] == ['v2', 'v3']
        assert volumes['uncovered_resources'][0]['capacity_gb'] == 50
        assert volumes['policies'] == ['daily-volumes']
        # tag 'x' belongs to the instance policy, so it does not cover a share
        assert report['shares']['uncovered'] == 1
        assert report['shares']['uncovered_resources'][0]['size_gb'] == 200

    async def test_instance_policies_are_reported_but_not_evaluated(self, vpc_manager):
        service = service_with(backup_policies=self.POLICIES)
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            report = await vpc_manager.analyze_backup_coverage('us-south')

        assert report['instance_policies_not_evaluated'] == ['instance-policy']
        assert any('Instance-type policies' in note for note in report['notes'])

    async def test_no_policies_means_everything_uncovered(self, vpc_manager):
        service = service_with(volumes=[{'id': 'v1', 'capacity': 10}])
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            report = await vpc_manager.analyze_backup_coverage('us-south')

        assert report['backup_policy_count'] == 0
        assert report['volumes']['uncovered'] == 1
        assert report['instance_policies_not_evaluated'] == []


def snapshot(snapshot_id, age_days, size=10, source=None, tags=None):
    created = datetime.now(timezone.utc) - timedelta(days=age_days)
    entry = {'id': snapshot_id, 'name': snapshot_id, 'size': size,
             'created_at': created.strftime('%Y-%m-%dT%H:%M:%SZ'), 'user_tags': tags or []}
    if source is not None:
        entry['source_volume'] = source
    return entry


class TestOrphanedSnapshots:
    async def test_classifies_manual_snapshots(self, vpc_manager):
        policy = {'id': 'bp', 'name': 'daily', 'plans': [{'id': 'plan-1'}]}
        backup_snap = snapshot('s-backup', 400, source={'id': 'v', 'name': 'gone', 'deleted': {'more_info': 'x'}})
        service = service_with(
            backup_policies=[policy],
            snapshots_by_plan={'plan-1': [backup_snap]},
            snapshots=[
                backup_snap,
                snapshot('s-orphan', 5, size=40, source={'id': 'v2', 'name': 'gone2', 'deleted': {'more_info': 'x'}}),
                snapshot('s-old', 200, size=25, source={'id': 'v3', 'name': 'alive'}),
                snapshot('s-new', 10, source={'id': 'v3', 'name': 'alive'}),
                snapshot('s-nosource', 300),
            ],
        )
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            report = await vpc_manager.analyze_orphaned_snapshots('us-south')

        assert [s['id'] for s in report['orphaned_snapshots']] == ['s-orphan']
        assert [s['id'] for s in report['old_snapshots']] == ['s-old', 's-nosource']
        assert report['old_snapshots'][0]['age_days'] == 200
        summary = report['summary']
        assert summary['total_snapshots'] == 5
        assert summary['backup_policy_snapshots_excluded'] == 1
        assert (summary['orphaned'], summary['orphaned_size_gb']) == (1, 40)
        assert summary['old_size_gb'] == 25 + 10

    async def test_min_age_days_is_respected(self, vpc_manager):
        service = service_with(snapshots=[snapshot('s-30', 30), snapshot('s-5', 5)])
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            report = await vpc_manager.analyze_orphaned_snapshots('us-south', min_age_days=7)

        assert [s['id'] for s in report['old_snapshots']] == ['s-30']
        assert report['min_age_days'] == 7

    async def test_queries_each_plan_for_its_snapshots(self, vpc_manager):
        policies = [{'id': 'a', 'plans': [{'id': 'p1'}, {'id': 'p2'}]}, {'id': 'b', 'plans': [{'id': 'p3'}]}]
        service = service_with(backup_policies=policies)
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.analyze_orphaned_snapshots('us-south')

        plan_ids = [c.kwargs.get('backup_policy_plan_id') for c in service.list_snapshots.call_args_list]
        assert plan_ids == ['p1', 'p2', 'p3', None]
