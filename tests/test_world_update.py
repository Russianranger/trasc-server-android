"""No downloads, device, Windows or live DB required. Exercise the actual journal on disk."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import tempfile
import unittest
from unittest import mock

from engine import Engine
import source_updates as su
import world_checkpoint as cp
import world_sql as sql
import world_target as target
import world_update as update


class World(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = self.w = Path(tmp.name)
        self.e = Engine(w)
        self.e.config['database_imported'] = True
        self.e.save()
        self.e.write_config()
        for folder in ('database/mysql', 'server/bin', 'maps/base', 'client/current', 'server/quests'):
            (w/folder).mkdir(parents=True, exist_ok=True)
        (w/'server/maps').symlink_to('../maps')
        cp.write(w, 'server/bin/build-info.json', {'source': {'commit': target.BASE}})
        cp.write(w, 'client/current/trasc-client.json', {'executable': 'eqgame.exe'})
        self.player = w/'database/player'
        self.player.write_text('level 1')
        self.binary = w/'server/bin/world'
        self.binary.write_text('old')
        self.binary.chmod(0o750)
        self.lock = w/'client/current/my.xml'
        self.lock.write_text('custom')
        self.e.ensure_db = mock.Mock()
        self.e.mysql = mock.Mock(return_value='version\n9333\n')
        self.e.export_client = mock.Mock(return_value={'copied_files': 8, 'local_client_synced': True})

    def stub(self, obj, name, **kw):
        p = mock.patch.object(obj, name, **kw)
        self.addCleanup(p.stop)
        return p.start()

    def test_linked_checkpoint_keeps_private_state_without_traversing_sd(self):
        import hashlib
        card=self.w/'disposable-sd'
        card.mkdir()
        zone=card/'zone.s3d'
        zone.write_bytes(b'a'*1048576)
        checksum=hashlib.sha256(zone.read_bytes()).hexdigest()
        index=self.w/'client/current/.trasc-sd-index'
        index.write_text(f'TRASC1 custom\n1048576\t{checksum}\tzone.s3d\n')
        marker=self.w/'client/current/zone.s3d'
        marker.write_text(f'TRASC-SD1 {checksum}\n')
        directory=self.w/'.sd-links'
        directory.mkdir()
        (directory/'location').write_text(str(card))
        point=cp.create(self.e)
        saved=cp.verify(self.w,point)
        self.assertFalse((saved/'.sd-links').exists())
        self.assertLess(point['inventory']['bytes'],zone.stat().st_size)
        cp.begin(self.w,point,'update')
        self.lock.write_text('new local UI')
        marker.write_bytes(b'an internal replacement')
        # Removing the card cannot prevent restoration of world progress.
        card.rename(self.w/'disconnected')
        cp.recover(self.w)
        self.assertEqual(marker.read_text(),f'TRASC-SD1 {checksum}\n')
        self.assertEqual(self.lock.read_text(),'custom')
        self.assertTrue(index.is_file())
        self.assertEqual((self.w/'disconnected/zone.s3d').read_bytes(),b'a'*1048576)
        self.assertFalse((self.w/cp.PENDING).exists())

    def test_power_loss_mid_commit_and_again_mid_rollback(self):
        point = cp.create(self.e)
        cp.begin(self.w, point, 'update')
        self.player.write_text('half')
        (self.w/'settings.json').write_text('truncated')
        (self.w/'server/bin/new').write_text('partial')
        with mock.patch.object(cp, 'stream', side_effect=[point['inventory'], OSError('lost power')]):
            with self.assertRaises(OSError):
                cp.replace(self.w, point)
        self.assertTrue((self.w/cp.PENDING).exists())
        restarted = Engine(self.w)
        self.assertEqual(cp.read(self.w, cp.REPORT)['status'], 'recovered')
        self.assertEqual(self.player.read_text(), 'level 1')
        self.assertEqual(self.binary.stat().st_mode & 0o777, 0o750)
        self.assertEqual(self.lock.read_text(), 'custom')
        self.assertTrue((self.w/'server/maps').is_symlink())
        self.assertFalse((self.w/'server/bin/new').exists())
        self.assertFalse(cp.recover(restarted.work))

    def test_link_escape_stops_snapshot(self):
        (self.w/'database/fake').symlink_to(self.lock)
        with self.assertRaisesRegex(ValueError, 'link'):
            cp.create(self.e)

    def test_backup_failure_never_calls_install(self):
        called = mock.Mock()
        with mock.patch.object(cp, 'verify', side_effect=ValueError('read-back failed')):
            with self.assertRaisesRegex(ValueError, 'read-back failed'):
                update._transaction(self.e, called, 'update')
        called.assert_not_called()
        self.assertFalse((self.w/cp.PENDING).exists())
        self.assertEqual(self.player.read_text(), 'level 1')
        self.assertFalse(list((self.w/cp.ROOT).glob('*/manifest.json')))

    def test_failed_rollback_keeps_journal_and_blocks_play(self):
        def fail(point):
            self.player.write_text('half')
            (cp.location(self.w, point)/'database/player').write_text('corrupt')
            raise ValueError('bad')
        with self.assertRaisesRegex(ValueError, 'read-back'):
            update._transaction(self.e, fail, 'update')
        with self.assertRaisesRegex(ValueError, 'recovery'):
            update.guard_start(self.e)
        self.assertTrue((self.w/cp.PENDING).exists())

    def test_restore_requires_confirmation_preserves_newer_progress(self):
        old = cp.create(self.e)
        cp.write(self.w, cp.PREVIOUS, old)
        self.player.write_text('level 22')
        for arg in ({}, {'confirmed': True, 'checkpoint': 'stale'}, {'checkpoint': old['id']}):
            with self.assertRaisesRegex(ValueError, 'Confirm'):
                update.restore(self.e, arg)
        result = update.restore(self.e, {'checkpoint': old['id'], 'confirmed': True})
        self.assertEqual(result['status'], 'restored')
        self.assertEqual(self.player.read_text(), 'level 1')
        newer = cp.read(self.w, cp.PREVIOUS)
        self.assertEqual((cp.verify(self.w, newer)/'database/player').read_text(), 'level 22')
        update.restore(self.e, {'checkpoint': newer['id'], 'confirmed': True})
        self.assertEqual(self.player.read_text(), 'level 22')

    def test_tampered_checkpoint_blocks_restore(self):
        old = cp.create(self.e)
        cp.write(self.w, cp.PREVIOUS, old)
        (cp.location(self.w, old)/'database/player').unlink()
        with self.assertRaisesRegex(ValueError, 'read-back'):
            update.restore(self.e, {'checkpoint': old['id'], 'confirmed': True})
        self.assertEqual(self.player.read_text(), 'level 1')

    def retained_pair(self, *, newer=False):
        self.first = cp.create(self.e, preserve_progress=newer)
        cp.write(self.w, cp.PREVIOUS, self.first)
        cp.write(self.w, cp.LAST, {'checkpoint':self.first['id']})
        self.player.write_text('level 2')
        def apply(point):
            cp.write(self.w, cp.ACTIVE, {'checkpoint':point['id']})
            self.player.write_text('level 3')
            return {'status':'verified', 'active':target.COMMIT}
        self.result = update._transaction(self.e, apply, 'update')
        self.latest = cp.read(self.w, cp.PREVIOUS)
        self.bundle = self.w/target.BUNDLE
        cp.write(self.bundle, 'sources/current/trasc-source.json', {'commit':target.COMMIT})
        self.retain = self.w/cp.ROOT/'retain-latest'

    def test_opt_in_retention_only_after_verified_commit(self):
        self.retained_pair()
        update._cleanup_committed(self.e, self.result, True)
        self.assertTrue(self.bundle.exists())
        cp.verify(self.w, self.first)
        self.retain.touch()
        cp.begin(self.w, self.latest, 'update')
        update._cleanup_committed(self.e, self.result, True)
        self.assertTrue(self.bundle.exists())
        cp.verify(self.w, self.first)
        cp.finish(self.w)
        update._cleanup_committed(self.e, dict(self.result, status='review'), True)
        self.assertTrue(self.bundle.exists())
        cp.verify(self.w, self.first)
        update._cleanup_committed(self.e, self.result, True)
        self.assertFalse(self.bundle.exists())
        self.assertFalse(cp.location(self.w,self.first).exists())
        self.assertEqual(self.player.read_text(),'level 3')
        self.assertEqual((cp.verify(self.w,self.latest)/'database/player').read_text(),'level 2')
        self.assertEqual(cp.read(self.w,cp.PREVIOUS), self.latest)

    def test_retention_protects_newer_progress_and_existing_cache(self):
        self.retained_pair(newer=True)
        self.retain.touch()
        update._cleanup_committed(self.e,self.result,False)
        self.assertTrue(self.bundle.exists())
        cp.verify(self.w,self.latest)
        cp.verify(self.w,self.first)

    def test_optional_cleanup_failure_cannot_roll_back_update(self):
        self.rehearse()
        with mock.patch.object(update,'_cleanup_committed',side_effect=OSError('cannot reclaim')):
            report = update.update(self.e,{})
        self.assertEqual(self.player.read_text(),'migrated')
        self.assertEqual(cp.read(self.w,cp.REPORT)['checkpoint'],report['checkpoint'])
        self.assertFalse((self.w/cp.PENDING).exists())
        cp.verify(self.w, cp.read(self.w,cp.PREVIOUS))

    def _full_restore(self):
        marker = 'server/bin/build-info.json'
        cp.write(self.w, marker, {'source': {'commit': target.PREVIOUS}})
        installed = {name: su._digest(self.w/name) for name in
                     (marker, 'server/bin/world', 'client/current/my.xml')}
        record = dict(format=1, profile='custom', database=self.e.config['database'],
                      source_commit=target.PREVIOUS, database_epoch='a'*32,
                      installed=installed, checks={'test.sql': {'sha256':'1'*64}})
        cp.write(self.w, cp.ACTIVE, record)
        self.e.config.update(bot_database_epoch='b'*32, setup_restore_epoch='new-profile',
            world_restore_binding=dict(previous='a'*32, current='b'*32, restore='new-profile',
                                       sha256=su._digest(self.w/cp.ACTIVE)))
        self.e.save()
        self.e.github_download=mock.Mock(side_effect=AssertionError('Restore must stay offline'))
        self.stub(update.inventory_bridge, 'deployed', return_value=True)
        self.stub(update.modern_bot_bridge, '_deployed')
        return record

    def test_profile_restore_offline_play_after_read_only_checks(self):
        old = self._full_restore()
        with self.assertRaisesRegex(ValueError,'changed'):
            cp.validate_binding(self.e,old)
        with mock.patch.object(update,'check_database') as proof:
            update.guard_start(self.e)
            update.guard_start(self.e)
            proof.assert_called_once_with(self.e,dict(old,database_epoch='b'*32))
        self.e.ensure_db.assert_called_once_with(existing_only=True)
        self.assertEqual(cp.active(self.e),dict(old,database_epoch='b'*32))
        self.assertNotIn('world_restore_binding',cp.read(self.w,'settings.json'))
        self.e.config['bot_database_epoch']='c'*32
        with self.assertRaisesRegex(ValueError,'changed'):
            update.guard_start(self.e)

    def test_profile_restore_no_passive_activation_and_failed_sql_retries(self):
        old = self._full_restore()
        options = dict(checks=['client_files'],allow_database_start=True)
        with mock.patch.object(update,'check_database',side_effect=ValueError('wrong SQL')):
            update.setup_workflow.scan(self.e,dict(options,allow_database_start=False))
            self.e.ensure_db.assert_not_called()
            with self.assertRaisesRegex(ValueError,'wrong SQL'):
                update.setup_workflow.scan(self.e,options)
        self.assertEqual(cp.active(self.e),old)
        with mock.patch.object(update,'check_database') as proof:
            update.setup_workflow.scan(self.e,options)
            proof.assert_called_once()
        self.assertEqual(cp.active(self.e),dict(old,database_epoch='b'*32))

    def test_profile_restore_rejects_incomplete_and_changed_evidence(self):
        old = self._full_restore()
        request = self.e.config['world_restore_binding']
        for key in ('restore','previous','current','sha256'):
            with self.subTest(field=key), mock.patch.dict(request, {key:'e'*32}):
                with self.assertRaisesRegex(ValueError, 'archived deployment'):
                    update.guard_start(self.e)
        with mock.patch.dict(self.e.config, bot_database_epoch='d'*32):
            with self.assertRaisesRegex(ValueError,'archived deployment'):
                update.guard_start(self.e)
        with mock.patch.object(update.inventory_bridge,'deployed',return_value=False):
            with self.assertRaisesRegex(ValueError, 'inventory Move'):
                update.guard_start(self.e)
        self.lock.write_text('edited')
        with self.assertRaisesRegex(ValueError, 'client/current/my.xml'):
            update.guard_start(self.e)
        self.lock.write_text('custom')
        (self.w/'database/mysql').rmdir()
        with self.assertRaisesRegex(ValueError, 'archived deployment'):
            update.guard_start(self.e)
        self.e.ensure_db.assert_not_called()
        self.assertEqual(cp.active(self.e),old)

    def test_profile_restore_never_blesses_replaced_record(self):
        old = self._full_restore()
        new = dict(old,created=1)
        def swap(engine,record):
            cp.write(self.w,cp.ACTIVE,new)
        with mock.patch.object(update,'check_database',side_effect=swap):
            with self.assertRaisesRegex(ValueError,'changed while checking'):
                update.guard_start(self.e)
        self.assertEqual(cp.active(self.e),new)

    def test_prior_world_play_uses_its_own_sql_and_binary_evidence(self):
        self._play_prior(target.PREVIOUS, sql.PREVIOUS_REPAIRS)

    def test_pet_release_keeps_offline_play_and_twenty_checks(self):
        self._play_prior(target.PET_RELEASE, sql.PET_REPAIRS)

    def _play_prior(self, prior, manifest):
        marker = 'server/bin/build-info.json'
        cp.write(self.w, marker, {'source': {'commit':prior}})
        checks = {name: {'sha256':data[0]} for name,data in manifest.items()}
        record = dict(format=1, profile='custom', database=self.e.config['database'],
                      source_commit=prior, database_epoch=self.e.config.get('bot_database_epoch'),
                      installed={marker:target.su._digest(self.w/marker)}, checks=checks)
        cp.write(self.w, cp.ACTIVE, record)
        self.stub(update.inventory_bridge,'deployed',return_value=True)
        self.stub(sql,'audit_bots')
        self.e.github_download=mock.Mock(side_effect=AssertionError('Play must stay offline'))
        update.guard_start(self.e)
        with mock.patch.object(sql,'probe',return_value=checks) as probe:
            update.check_database(self.e,record)
            probe.assert_called_once_with(self.e,self.w/'server/.trasc-repairs',revision=prior)
        with mock.patch.object(sql,'probe',return_value={**checks,'wrong.sql':{}}):
            with self.assertRaisesRegex(ValueError,'Live repair results'):
                update.check_database(self.e,record)
        for changed in ('f'*40, target.COMMIT):
            with self.assertRaisesRegex(ValueError,'changed'):
                cp.validate_binding(self.e,dict(record,source_commit=changed))
        with self.assertRaisesRegex(ValueError,'changed'):
            cp.validate_binding(self.e,dict(record,database_epoch='other'))
        self.e.github_download.assert_not_called()

    def test_previous_source_rejects_untracked_edits_before_download(self):
        cp.write(self.w,'server/bin/build-info.json',{'source':{'commit':target.PREVIOUS}})
        root=self.w/'sources/current'
        cp.write(root,'trasc-source.json',{'commit':target.PREVIOUS})
        (root/'Release-NMS-Server').mkdir()
        src=root/'Release-NMS-Server/CMakeLists.txt'
        src.write_text('original')
        self.e.github_download=mock.Mock()
        with self.assertRaisesRegex(ValueError,'baseline'):
            target.stage_source(self.e)
        target.su.remember(self.e)
        src.write_text('edited')
        with self.assertRaisesRegex(ValueError,'local changes'):
            target.stage_source(self.e)
        self.e.github_download.assert_not_called()

    def test_insufficient_storage_prevents_download(self):
        stage = self.stub(target, 'stage_source')
        self.stub(update, '_check_exports')
        self.stub(cp.shutil, 'disk_usage', return_value=mock.Mock(free=10))
        with self.assertRaisesRegex(ValueError, 'storage'):
            update.update(self.e, {})
        stage.assert_not_called()

    def test_regressed_move_or_bots_rejected_before_build(self):
        root = self.w/'candidate'
        cp.write(root, 'trasc-source.json', {'commit': target.COMMIT})
        self.stub(target.offline_sources, 'custom_missing', return_value=[])
        self.stub(target.server_ferry, 'prepare')
        bots = self.stub(target.modern_bot_bridge, 'prepare', return_value=False)
        self.stub(target.inventory_bridge, 'prepare', return_value=False)
        with self.assertRaisesRegex(ValueError, 'bot'):
            target.qualify(root, self.e.check_cancel)
        bots.return_value = True
        with self.assertRaisesRegex(ValueError, 'Move'):
            target.qualify(root, self.e.check_cancel)
        self.assertFalse((self.w/cp.PENDING).exists())

    def test_independent_nms_and_database_binding(self):
        self.rehearse()
        update.update(self.e, {})
        update.guard_start(self.e)
        self.lock.write_text('changed after install')
        with self.assertRaisesRegex(ValueError, 'my.xml'):
            update.guard_start(self.e)
        self.lock.write_text('custom')
        self.e.config['bot_database_epoch'] = 'replacement'
        with self.assertRaisesRegex(ValueError, 'changed'):
            update.guard_start(self.e)

    def rehearse(self):
        # Substitute the ARM64 build, DB and game services. Keep orchestration,
        # file verification, journal, restart and recovery code real.
        self.stub(update, '_check_exports')
        self.stub(cp, 'space')
        self.stub(target.inventory_bridge, 'deployed', return_value=True)
        self.stub(self.e, '_client_data_changes', return_value={})
        self.e._world_entries = {}
        self.stage = self.stub(target, 'stage_source', return_value=self.e)
        plan = dict(installed={'client/current/my.xml': su._digest(self.lock)},
                    counts={}, nms=[{'file':'my.xml','state':'locked'}], removed=0, preserved=['my.xml'])
        self.stub(target, 'plan_files', return_value=(plan, []))
        self.stub(target, 'plan_dll', return_value='current')
        self.build = self.stub(target, 'build', return_value=(None, 'reused'))
        def install(*args):
            self.assertTrue((self.w/cp.PENDING).is_file())
            self.binary.write_text('new')
            self.player.write_text('migrated')
            dll = self.w/'client/current/dinput8.dll'
            dll.write_text('fixture')
            cp.write(self.w, 'logs/client-dll-deploy.json', {'sha256': su._digest(dll)})
            cp.write(self.w, 'server/bin/build-info.json', {'source':{'commit':target.COMMIT}})
        self.stub(target, 'install', side_effect=install)
        self.stub(self.e, 'source_root', return_value=self.w)
        self.stub(update.gameplay_rules, '_rows', return_value=[['1','2','3']])
        self.stub(update.bots, '_schema', return_value={})
        self.cap = self.stub(update.modern_bot_bridge, 'capabilities', return_value={'offline_create': True})
        self.stub(update.setup_workflow, '_check', return_value={'state':'verified'})
        self.stub(update.setup_workflow, 'scan')
        self.stub(update.setup_workflow, 'load', return_value={'rows':{'server':{'state':'verified'}}})
        self.stub(update.content_baseline, 'inventory', return_value={})
        self.stub(sql, 'needs_bot_setup', return_value=False)
        self.stub(sql, 'audit_bots', return_value={})
        self.stub(sql, 'ensure_merchant_cache', return_value='existing table retained')
        repairs = {'fix.sql':dict(verified=True, exceptions=0, sha256='a')}
        self.stub(sql, 'probe', return_value=repairs)
        self.migration = self.stub(update, 'migrate', return_value=(repairs, {}, {'schema':{}}))
        self.startup = self.stub(update, 'smoke')

    def test_one_job_repeated_without_second_download_or_build(self):
        self.rehearse()
        result = self.e.dispatch('world_update', {})
        self.assertEqual(result['status'], 'review')
        self.assertEqual(self.binary.read_text(), 'new')
        self.assertEqual(cp.read(self.w, cp.ACTIVE)['checks'], result['sql'])
        self.assertEqual(update.update(self.e, {})['status'], 'review')
        self.stage.assert_called_once()
        self.build.assert_called_once()
        self.migration.assert_called_once()
        self.startup.assert_called_once()
        self.assertEqual((cp.verify(self.w, cp.read(self.w, cp.PREVIOUS))/'server/bin/world').read_text(), 'old')

    def test_new_database_epoch_needs_fresh_checkpoint_and_verification(self):
        self.rehearse()
        old = update.update(self.e, {})
        self.e.config['bot_database_epoch'] = 'new-world'
        self.e.save()
        with self.assertRaisesRegex(ValueError,'changed'):
            update.guard_start(self.e)
        fresh = update.update(self.e, {})
        self.assertNotEqual(fresh['checkpoint'],old['checkpoint'])
        self.assertEqual(self.migration.call_count,2)
        self.assertEqual(cp.active(self.e)['database_epoch'],'new-world')
        update.guard_start(self.e)

    def test_interrupted_download_has_no_live_changes(self):
        before = cp.stream(self.w)
        update.progress(self.e, 'source', 'fetching')
        restarted = Engine(self.w)
        self.assertEqual(update.status(restarted)['report']['status'],'paused')
        self.assertEqual(cp.stream(self.w),before)

    def test_checking_same_world_joins_queued_job(self):
        import threading
        hold = threading.Event()
        self.addCleanup(hold.set)
        self.stub(update, 'update', side_effect=lambda e,args: hold.wait(5))
        first = self.e.enqueue('world_update', {})
        second = self.e.enqueue('world_update', {})
        self.assertEqual(first['id'],second['id'])
        hold.set()
        self.e.queue.join()
        self.assertEqual(first['status'],'done')

    def test_remote_db_or_newer_schema_never_migrates(self):
        config = cp.read(self.w,'server/eqemu_config.json')
        config['server']['content_database']['host'] = 'remote.invalid'
        cp.write(self.w,'server/eqemu_config.json',config)
        with self.assertRaisesRegex(ValueError,'local database'):
            target.check_origin(self.e)
        self.e.mysql.return_value='version\n9333\t9055\t536\n'
        with self.assertRaisesRegex(ValueError,'Downgrade refused'):
            sql.protect_groups(self.e)

    def test_new_bot_tables_are_empty_and_read_after_native_setup(self):
        self.rehearse()
        sql.needs_bot_setup.return_value = True
        self.e.mysql.return_value = 'fields\n'
        result = update.update(self.e, {})
        self.assertEqual(result['bots']['setup'], 'created offline and verified')
        reads = [c for c in self.e.mysql.call_args_list if 'FROM bot_data ORDER BY' in c.args[0]]
        self.assertEqual(len(reads),2)

    def test_new_bot_tables_cannot_introduce_a_bot(self):
        self.rehearse()
        sql.needs_bot_setup.return_value = True
        self.e.mysql.side_effect = lambda q,**kw: 'header\nunexpected\n' if 'FROM bot_data ORDER BY' in q else 'header\n'
        self.assert_rollback('migration.*bot roster')
        self.startup.assert_not_called()

    def test_legacy_bot_groups_are_preserved(self):
        self.e.mysql.side_effect=['fields\n9333\t9035\t536\n','tables\nbot_groups\n','count\n1\n']
        with self.assertRaisesRegex(ValueError,'legacy bot groups'):
            sql.protect_groups(self.e)

    def test_managed_boot_skips_second_native_update_and_restores_exact_config(self):
        path = self.w/'server/eqemu_config.json'
        for location in (path, self.w/'eqemu_config.json'):
            if location != path:
                path.rename(location)
            before = location.read_bytes()
            self.assertTrue(cp.read(self.w, location.relative_to(self.w).as_posix())['server']['auto_database_updates'])
            def launch():
                data = cp.read(self.w, location.relative_to(self.w).as_posix())
                self.assertFalse(data['server']['auto_database_updates'])
                self.assertEqual(location.stat().st_mode & 0o777, 0o600)
                return {'started': True}
            with mock.patch.object(self.e, '_launch_custom', side_effect=launch):
                self.assertTrue(update.launch_migrated(self.e)['started'])
            self.assertEqual(location.read_bytes(), before)
            with mock.patch.object(self.e, '_launch_custom', side_effect=ValueError('startup failed')):
                with self.assertRaisesRegex(ValueError, 'startup failed'):
                    update.launch_migrated(self.e)
            self.assertEqual(location.read_bytes(), before)

    def test_disabled_bot_rule_is_not_ignored_by_safety_check(self):
        self.rehearse()
        saved = [['1', b'Bots:Enabled'.hex().upper(), b'false'.hex().upper()]]
        changed = [['1', saved[0][1], b'true'.hex().upper()]]
        update.gameplay_rules._rows.side_effect = [saved, saved, changed]
        self.assert_rollback('zone startup.*Bots:Enabled')
        self.assertNotIn(saved[0][2], cp.read(self.w, cp.REPORT)['message'])

    def test_saved_rules_checked_before_launch(self):
        self.rehearse()
        update.gameplay_rules._rows.side_effect = [[['1','AB','10']], [['1','AB','11']]]
        self.assert_rollback('migration.*saved rule')
        self.startup.assert_not_called()

    def test_real_roster_mismatch_gets_its_own_rollback_reason(self):
        self.rehearse()
        initial = {'character_data':'one','bot_data':'two','account':'three'}
        self.stub(update, '_players', side_effect=[initial, initial, dict(initial, bot_data='different')])
        self.assert_rollback('zone startup.*bot roster')
        self.assertNotIn('different', cp.read(self.w, cp.REPORT)['message'])

    def test_existing_merchant_table_is_never_replaced(self):
        self.e.mysql.return_value = 'table\ttype\nmerchantlist_temp\tBASE TABLE\n'
        self.assertEqual(sql.ensure_merchant_cache(self.e), 'existing table retained')
        self.assertEqual(self.e.mysql.call_count, 1)
        self.e.mysql.return_value = 'table\ttype\nmerchantlist_temp\tVIEW\n'
        with self.assertRaisesRegex(ValueError, 'Preserving'):
            sql.ensure_merchant_cache(self.e)
        self.assertTrue(all(c.args[0].startswith('SELECT ') for c in self.e.mysql.call_args_list))

    def test_missing_merchant_table_creation_error_rolls_back(self):
        self.rehearse()
        sql.ensure_merchant_cache.side_effect = ValueError('Temporary merchant table failed verification')
        self.assert_rollback('merchant table failed')
        self.startup.assert_not_called()

    def test_bot_migration_error_on_success_exit_restores_database(self):
        self.rehearse()
        self.migration.side_effect = lambda e, server: sql.verify(e,server,{},'World | MySQL Erro | QueryDatabase MySQL Error (1064)')
        self.assert_rollback('SQL error')

    def test_migration_error_restores_full_world(self):
        self.rehearse()
        self.migration.side_effect = ValueError('SQL 1064')
        self.assert_rollback('1064')
        self.startup.assert_not_called()

    def test_startup_error_restores_full_world(self):
        self.rehearse()
        self.startup.side_effect = ValueError('zone failed')
        self.assert_rollback('zone failed')

    def test_cancelled_after_activation_does_not_cancel_rollback(self):
        self.rehearse()
        self.startup.side_effect = lambda engine: engine.cancel.set()
        self.assert_rollback('cancelled')

    def test_move_runtime_regression_restores_full_world(self):
        self.rehearse()
        target.inventory_bridge.deployed.return_value = False
        self.assert_rollback('Move failed')

    def test_progress_and_last_good_evidence_survive_failed_attempt(self):
        self.rehearse()
        self.e.current_job = {}
        update.update(self.e, {})
        self.assertIn('progress',self.e.current_job)
        self.e.config['bot_database_epoch'] = 'restored'
        self.stub(cp,'create',side_effect=OSError('out of space'))
        with self.assertRaisesRegex(OSError,'space'):
            update.update(self.e, {})
        report = update.status(self.e)['report']
        self.assertEqual(report['status'],'stopped')
        self.assertTrue(report['evidence_time'])
        self.assertEqual(report['sql'],cp.read(self.w,cp.LAST)['sql'])

    def test_bot_runtime_regression_restores_full_world(self):
        self.rehearse()
        self.cap.return_value = {'offline_create':False}
        self.assert_rollback('Offline bot')

    def assert_rollback(self, why):
        before = cp.stream(self.w)
        with self.assertRaisesRegex(ValueError, why):
            update.update(self.e, {})
        self.assertEqual(cp.stream(self.w), before)
        self.assertEqual(cp.read(self.w, cp.REPORT)['status'], 'rolled_back')
        self.assertIsNone(cp.active(self.e))


class Evidence(unittest.TestCase):
    def test_bot_error_despite_zero_exit_or_current_version(self):
        for text in ('MySQL Error 1064 9037', '| Error | bad query', 'Fork data fix [a.sql] check failed'):
            with self.assertRaisesRegex(ValueError, 'SQL error'):
                sql.verify(None, None, {}, text)

    def test_included_is_not_applied(self):
        before = {'a.sql': {'sha256':'a','exceptions':1}}
        with mock.patch.object(sql,'probe',return_value={'a.sql':dict(included=True,sha256='a',exceptions=0,target_present=True)}):
            with self.assertRaisesRegex(ValueError, 'Missing migration'):
                sql.verify(None,None,before,'exit 0')
            result = sql.verify(None,None,before,'Fork data fix [a.sql] verified, changed [1] rows')
            self.assertEqual(result['a.sql']['result'], 'applied and verified')

    def test_native_terminal_states_and_mismatched_results(self):
        before={'a.sql':dict(sha256='a',exceptions=3,target_present=True)}
        def check(message, exceptions):
            item=dict(sha256='a',exceptions=exceptions,target_present=True)
            with mock.patch.object(sql,'probe',return_value={'a.sql':item}):
                return sql.verify(None,None,before,'World | Info | Fork data fix [a.sql] '+message)['a.sql']
        self.assertFalse(check('in place',0)['applied'])
        self.assertEqual(check('verified, changed [120] rows',0)['changed_rows'],120)
        warning='skipped missing or customized content, [2] unresolved rows'
        self.assertEqual(check(warning,2)['result'],'local exception')
        for message,n in [(warning,0),('verified, changed [5] rows',1),('in place',1),
                          ('in place corrupt',0),('in place\nFork data fix [a.sql] in place',0)]:
            with self.assertRaises(ValueError):
                check(message,n)


class NativeRepairEvidence(unittest.TestCase):
    def test_summary_is_bound_to_exact_files_and_schema(self):
        rows = {name: dict(exceptions=int(i==0)) for i,name in enumerate(sql.REPAIRS)}
        lines = ['Fork data fix ['+name+'] in place' for name in rows]
        lines[0] = 'Fork data fix ['+next(iter(rows))+'] skipped missing or customized content, [1] unresolved rows'
        lines.extend(['Fork schema fix [merchantlist_temp] in place',
                      'Fork schema fix [npc_types] applied',
                      'Fork schema fix [spell_buckets] left alone, the table has rows in its old layout. See F154 in FORK_FIXES.md',
                      'Checked [21] fork data fixes. Files with exceptions [1]'])
        log = '\n'.join(lines)
        result = sql.migration_summary(rows,log)
        self.assertEqual((result['checked'], result['exceptions']), (21,1))
        self.assertEqual(result['schema']['spell_buckets'], 'local layout retained')
        # World pads each console line after the log message, including
        # "in place" and "applied". The saved output is the evidence.
        native = '\n'.join(' World |    Info    | ApplyForkSchemaFixes '+line+' ' for line in lines)
        self.assertEqual(sql.migration_summary(rows,native), result)
        self.assertEqual(sql.migration_summary(rows,native.replace(' \n',' \t\r\n')), result)
        with self.assertRaises(ValueError):
            sql.migration_summary(rows,native.replace('[npc_types] applied ', '[npc_types] applied with error '))
        for invalid in (log.replace('[21]', '[20]'),log.replace('exceptions [1]', 'exceptions [0]'),
                        log+'\n'+lines[-2],log+'\nFork schema fix [unrecognized] applied ',
                        log+'\n'+lines[-1],log.replace('npc_types','missing'),log+'\n'+lines[0],
                        log.replace(lines[0],''),log.replace(lines[-1],'')):
            with self.assertRaises(ValueError):
                sql.migration_summary(rows,invalid)

    def test_revision_specific_sql(self):
        self.assertEqual([len(sql._manifest(rev)[0]) for rev in target.PLAYABLE],[8,20,21])
        self.assertEqual(len({sql._manifest(rev)[1] for rev in target.PLAYABLE}),3)
        with self.assertRaises(ValueError):
            sql._manifest('f'*40)
