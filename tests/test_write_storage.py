"""
Write tools for block volumes, volume attachments and file shares
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

import tools
from tools import ToolContext
from tools.registry import WRITE_ENV_VAR
from utils import VPCManager


@pytest.fixture(autouse=True)
def write_on(monkeypatch):
    monkeypatch.setenv(WRITE_ENV_VAR, 'true')


@pytest.fixture
def ctx():
    return ToolContext(vpc_manager=AsyncMock())


@pytest.fixture
def vpc_manager():
    return VPCManager(Mock(spec=IAMAuthenticator))


VOLUME = {'name': 'data-1', 'capacity': 100, 'iops': 3000, 'attachment_state': 'attached',
          'profile': {'name': 'general-purpose'}, 'zone': {'name': 'us-south-1'},
          'adjustable_capacity_states': ['attached', 'unattached'], 'adjustable_iops_states': ['unattached']}


class TestExpandVolume:
    ARGS = {'volume_id': 'v', 'region': 'us-south', 'capacity': 200}

    async def test_preview_then_expand(self, ctx):
        ctx.vpc_manager.get_volume.return_value = VOLUME

        preview = await tools.call_tool(ctx, 'expand_volume', self.ARGS)
        assert preview['executed'] is False
        assert (preview['current_capacity_gb'], preview['new_capacity_gb']) == (100, 200)
        ctx.vpc_manager.update_volume.assert_not_called()

        await tools.call_tool(ctx, 'expand_volume', {**self.ARGS, 'confirm': True})
        ctx.vpc_manager.update_volume.assert_awaited_once_with('v', 'us-south', {'capacity': 200})

    @pytest.mark.parametrize('capacity', [100, 50])
    async def test_cannot_shrink_or_keep_size(self, ctx, capacity):
        ctx.vpc_manager.get_volume.return_value = VOLUME

        with pytest.raises(ValueError, match='greater than the current capacity'):
            await tools.call_tool(ctx, 'expand_volume', {**self.ARGS, 'capacity': capacity, 'confirm': True})

        ctx.vpc_manager.update_volume.assert_not_called()

    async def test_refused_in_a_state_that_cannot_be_resized(self, ctx):
        ctx.vpc_manager.get_volume.return_value = {**VOLUME, 'adjustable_capacity_states': []}

        with pytest.raises(ValueError, match='cannot be changed while it is .attached.'):
            await tools.call_tool(ctx, 'expand_volume', {**self.ARGS, 'confirm': True})

        ctx.vpc_manager.update_volume.assert_not_called()


class TestVolumePerformance:
    ARGS = {'volume_id': 'v', 'region': 'us-south'}

    async def test_profile_change_and_iops_when_adjustable(self, ctx):
        ctx.vpc_manager.get_volume.return_value = {**VOLUME, 'attachment_state': 'unattached'}

        preview = await tools.call_tool(ctx, 'update_volume_performance', {**self.ARGS, 'iops': 6000, 'profile': 'sdp'})
        assert preview['current'] == {'iops': 3000, 'profile': 'general-purpose'}
        assert preview['new'] == {'iops': 6000, 'profile': 'sdp'}
        ctx.vpc_manager.update_volume.assert_not_called()

        await tools.call_tool(ctx, 'update_volume_performance',
                              {**self.ARGS, 'iops': 6000, 'profile': 'sdp', 'confirm': True})
        ctx.vpc_manager.update_volume.assert_awaited_once_with(
            'v', 'us-south', {'iops': 6000, 'profile': {'name': 'sdp'}})

    async def test_iops_refused_in_a_non_adjustable_state(self, ctx):
        ctx.vpc_manager.get_volume.return_value = VOLUME

        with pytest.raises(ValueError, match='IOPS of this volume cannot be changed'):
            await tools.call_tool(ctx, 'update_volume_performance', {**self.ARGS, 'iops': 6000, 'confirm': True})

        ctx.vpc_manager.update_volume.assert_not_called()

    async def test_profile_only_does_not_need_adjustable_iops(self, ctx):
        ctx.vpc_manager.get_volume.return_value = VOLUME

        await tools.call_tool(ctx, 'update_volume_performance', {**self.ARGS, 'profile': 'sdp', 'confirm': True})

        ctx.vpc_manager.update_volume.assert_awaited_once_with('v', 'us-south', {'profile': {'name': 'sdp'}})

    async def test_needs_something_to_change(self, ctx):
        with pytest.raises(ValueError, match='iops and/or profile'):
            await tools.call_tool(ctx, 'update_volume_performance', {**self.ARGS, 'confirm': True})


class TestVolumeAttachments:
    ARGS = {'instance_id': 'i', 'volume_id': 'v', 'region': 'us-south'}

    async def test_attach_preview_then_attach(self, ctx):
        ctx.vpc_manager.get_instance.return_value = {'name': 'web', 'status': 'running', 'zone': {'name': 'us-south-1'}}
        ctx.vpc_manager.get_volume.return_value = {**VOLUME, 'attachment_state': 'unattached'}

        preview = await tools.call_tool(ctx, 'attach_volume', self.ARGS)
        assert preview['executed'] is False and preview['volume_name'] == 'data-1' and 'warning' not in preview
        assert preview['delete_volume_on_instance_delete'] is False
        ctx.vpc_manager.create_instance_volume_attachment.assert_not_called()

        await tools.call_tool(ctx, 'attach_volume', {**self.ARGS, 'name': 'att', 'confirm': True,
                                                      'delete_volume_on_instance_delete': True})
        ctx.vpc_manager.create_instance_volume_attachment.assert_awaited_once_with(
            'i', 'us-south', 'v', 'att', True)

    async def test_attach_refused_across_zones(self, ctx):
        ctx.vpc_manager.get_instance.return_value = {'name': 'web', 'zone': {'name': 'us-south-2'}}
        ctx.vpc_manager.get_volume.return_value = VOLUME

        with pytest.raises(ValueError, match='same zone'):
            await tools.call_tool(ctx, 'attach_volume', {**self.ARGS, 'confirm': True})

        ctx.vpc_manager.create_instance_volume_attachment.assert_not_called()

    async def test_attach_warns_when_volume_already_attached(self, ctx):
        ctx.vpc_manager.get_instance.return_value = {'name': 'web', 'zone': {'name': 'us-south-1'}}
        ctx.vpc_manager.get_volume.return_value = VOLUME

        preview = await tools.call_tool(ctx, 'attach_volume', self.ARGS)

        assert 'already attached' in preview['warning']

    async def test_detach_preview_warns_for_running_instance_then_detaches(self, ctx):
        ctx.vpc_manager.get_instance_volume_attachment.return_value = {
            'type': 'data', 'volume': {'name': 'data-1'}, 'device': {'id': 'dev-1'}}
        ctx.vpc_manager.get_instance.return_value = {'name': 'web', 'status': 'running'}
        args = {'instance_id': 'i', 'volume_attachment_id': 'a', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, 'detach_volume', args)
        assert preview['executed'] is False and preview['volume'] == 'data-1' and preview['device'] == 'dev-1'
        assert 'unmount' in preview['warning']
        ctx.vpc_manager.delete_instance_volume_attachment.assert_not_called()

        await tools.call_tool(ctx, 'detach_volume', {**args, 'confirm': True})
        ctx.vpc_manager.delete_instance_volume_attachment.assert_awaited_once_with('i', 'a', 'us-south')

    async def test_detach_stopped_instance_has_no_warning(self, ctx):
        ctx.vpc_manager.get_instance_volume_attachment.return_value = {'type': 'data'}
        ctx.vpc_manager.get_instance.return_value = {'name': 'web', 'status': 'stopped'}

        preview = await tools.call_tool(ctx, 'detach_volume', {
            'instance_id': 'i', 'volume_attachment_id': 'a', 'region': 'us-south'})

        assert 'warning' not in preview

    async def test_boot_volume_cannot_be_detached(self, ctx):
        ctx.vpc_manager.get_instance_volume_attachment.return_value = {'type': 'boot'}

        with pytest.raises(ValueError, match='boot volume'):
            await tools.call_tool(ctx, 'detach_volume', {
                'instance_id': 'i', 'volume_attachment_id': 'a', 'region': 'us-south', 'confirm': True})

        ctx.vpc_manager.delete_instance_volume_attachment.assert_not_called()


class TestShareMountTargets:
    async def test_vpc_mode_share(self, ctx):
        ctx.vpc_manager.get_share.return_value = {'name': 'fs', 'access_control_mode': 'vpc'}
        args = {'share_id': 's', 'region': 'us-south', 'vpc_id': 'vpc-1', 'name': 'mt'}
        expected = {'vpc': {'id': 'vpc-1'}, 'name': 'mt'}

        preview = await tools.call_tool(ctx, 'create_share_mount_target', args)
        assert preview['executed'] is False and preview['mount_target'] == expected
        ctx.vpc_manager.create_share_mount_target.assert_not_called()

        await tools.call_tool(ctx, 'create_share_mount_target', {**args, 'confirm': True})
        ctx.vpc_manager.create_share_mount_target.assert_awaited_once_with('s', 'us-south', expected)

    async def test_security_group_mode_share(self, ctx):
        ctx.vpc_manager.get_share.return_value = {
            'name': 'fs', 'access_control_mode': 'security_group',
            'allowed_transit_encryption_modes': ['none', 'user_managed']}

        await tools.call_tool(ctx, 'create_share_mount_target', {
            'share_id': 's', 'region': 'us-south', 'subnet_id': 'sn', 'security_group_ids': ['sg1', 'sg2'],
            'transit_encryption': 'user_managed', 'confirm': True})

        ctx.vpc_manager.create_share_mount_target.assert_awaited_once_with('s', 'us-south', {
            'virtual_network_interface': {'subnet': {'id': 'sn'}, 'security_groups': [{'id': 'sg1'}, {'id': 'sg2'}]},
            'transit_encryption': 'user_managed'})

    @pytest.mark.parametrize('mode,extra,message', [
        ('vpc', {}, 'provide vpc_id'),
        ('vpc', {'vpc_id': 'v', 'subnet_id': 'sn'}, "only apply to shares in 'security_group'"),
        ('security_group', {}, 'provide subnet_id'),
        ('security_group', {'subnet_id': 'sn', 'vpc_id': 'v'}, "only applies to shares in 'vpc'"),
        ('security_group', {'subnet_id': 'sn', 'transit_encryption': 'user_managed'}, 'not allowed for this share'),
    ])
    async def test_invalid_combinations_are_rejected(self, ctx, mode, extra, message):
        ctx.vpc_manager.get_share.return_value = {
            'access_control_mode': mode, 'allowed_transit_encryption_modes': ['none']}

        with pytest.raises(ValueError, match=message):
            await tools.call_tool(ctx, 'create_share_mount_target', {
                'share_id': 's', 'region': 'us-south', 'confirm': True, **extra})

        ctx.vpc_manager.create_share_mount_target.assert_not_called()

    async def test_delete_previews_then_deletes(self, ctx):
        ctx.vpc_manager.get_share_mount_target.return_value = {
            'name': 'mt', 'mount_path': '10.0.0.4:/share', 'access_control_mode': 'security_group'}
        args = {'share_id': 's', 'mount_target_id': 'mt-1', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, 'delete_share_mount_target', args)
        assert preview['executed'] is False and preview['mount_path'] == '10.0.0.4:/share'
        ctx.vpc_manager.delete_share_mount_target.assert_not_called()

        await tools.call_tool(ctx, 'delete_share_mount_target', {**args, 'confirm': True})
        ctx.vpc_manager.delete_share_mount_target.assert_awaited_once_with('s', 'mt-1', 'us-south')


class TestShareSnapshots:
    async def test_create_previews_share_then_creates(self, ctx):
        ctx.vpc_manager.get_share.return_value = {'name': 'fs', 'size': 500, 'snapshot_count': 3}
        args = {'share_id': 's', 'region': 'us-south', 'name': 'nightly', 'user_tags': ['env:prod']}

        preview = await tools.call_tool(ctx, 'create_share_snapshot', args)
        assert preview['executed'] is False and preview['share_size_gb'] == 500
        assert preview['existing_snapshot_count'] == 3
        assert preview['snapshot'] == {'name': 'nightly', 'user_tags': ['env:prod']}
        ctx.vpc_manager.create_share_snapshot.assert_not_called()

        await tools.call_tool(ctx, 'create_share_snapshot', {**args, 'confirm': True})
        ctx.vpc_manager.create_share_snapshot.assert_awaited_once_with('s', 'us-south', 'nightly', ['env:prod'])

    async def test_delete_previews_then_deletes(self, ctx):
        ctx.vpc_manager.get_share_snapshot.return_value = {'name': 'old', 'size': 12, 'created_at': '2026-01-01'}
        args = {'share_id': 's', 'snapshot_id': 'sn', 'region': 'us-south'}

        preview = await tools.call_tool(ctx, 'delete_share_snapshot', args)
        assert preview['executed'] is False and preview['name'] == 'old'
        ctx.vpc_manager.delete_share_snapshot.assert_not_called()

        await tools.call_tool(ctx, 'delete_share_snapshot', {**args, 'confirm': True})
        ctx.vpc_manager.delete_share_snapshot.assert_awaited_once_with('s', 'sn', 'us-south')


class TestManagerMethods:
    async def test_volume_and_attachment_calls(self, vpc_manager):
        service = MagicMock()
        service.update_volume.return_value.get_result.return_value = {'id': 'v'}
        service.create_instance_volume_attachment.return_value.get_result.return_value = {'id': 'a'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            vol = await vpc_manager.update_volume('v', 'us-south', {'capacity': 200})
            plain = await vpc_manager.create_instance_volume_attachment('i', 'us-south', 'v')
            named = await vpc_manager.create_instance_volume_attachment('i', 'us-south', 'v', 'att', False)
            await vpc_manager.delete_instance_volume_attachment('i', 'a', 'us-south')

        assert vol == {'id': 'v', 'region': 'us-south'} and plain['region'] == 'us-south'
        service.update_volume.assert_called_once_with('v', {'capacity': 200})
        calls = service.create_instance_volume_attachment.call_args_list
        assert calls[0].args == ('i', {'id': 'v'}) and calls[0].kwargs == {}
        assert calls[1].kwargs == {'name': 'att', 'delete_volume_on_instance_delete': False}
        service.delete_instance_volume_attachment.assert_called_once_with('i', 'a')

    async def test_share_calls(self, vpc_manager):
        service = MagicMock()
        service.create_share_mount_target.return_value.get_result.return_value = {'id': 'mt'}
        service.create_share_snapshot.return_value.get_result.return_value = {'id': 'ss'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            await vpc_manager.create_share_mount_target('s', 'us-south', {'vpc': {'id': 'v'}})
            await vpc_manager.create_share_snapshot('s', 'us-south')
            await vpc_manager.create_share_snapshot('s', 'us-south', 'n', ['t'])
            await vpc_manager.delete_share_mount_target('s', 'mt', 'us-south')
            await vpc_manager.delete_share_snapshot('s', 'ss', 'us-south')

        service.create_share_mount_target.assert_called_once_with('s', {'vpc': {'id': 'v'}})
        calls = service.create_share_snapshot.call_args_list
        assert calls[0].args == ('s',) and calls[0].kwargs == {}
        assert calls[1].kwargs == {'name': 'n', 'user_tags': ['t']}
        service.delete_share_mount_target.assert_called_once_with('s', 'mt')
        service.delete_share_snapshot.assert_called_once_with('s', 'ss')

    async def test_raw_get_share_and_attachment(self, vpc_manager):
        service = MagicMock()
        service.get_share.return_value.get_result.return_value = {'id': 's'}
        service.get_instance_volume_attachment.return_value.get_result.return_value = {'id': 'a'}
        with patch.object(vpc_manager, '_get_vpc_client', return_value=service):
            assert (await vpc_manager.get_share('s', 'us-south'))['region'] == 'us-south'
            await vpc_manager.get_instance_volume_attachment('i', 'a', 'us-south')

        service.get_instance_volume_attachment.assert_called_once_with('i', 'a')
