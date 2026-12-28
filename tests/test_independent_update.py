"""Use real profiles and journals, with no installation, network or running DB."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from engine import Engine
import independent_update as iw
import world_checkpoint as cp
import world_update as world


class IndependentWorld(unittest.TestCase):
    def make(self, family='traditional'):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        e = Engine(root, family)
        e.config['database_imported'] = True
        e.save()
        for d in ('database/mysql','server/bin','server/quests','maps/base','builds'):
            (root/d).mkdir(parents=True,exist_ok=True)
        (root/'server/bin/world').write_bytes(b'original')
        (root/'database/mysql/player').write_text('level 30')
        e.github_download = mock.Mock(side_effect=AssertionError('Unexpected download'))
        return e

    def test_partial_backup_or_wrong_world_never_activates(self):
        for family in iw.SERVERS:
            e = self.make(family)
            apply = mock.Mock()
            with mock.patch.object(cp,'verify',side_effect=OSError('incomplete backup')):
                with self.assertRaisesRegex(OSError,'incomplete backup'):
                    world._transaction(e,apply,'update')
            apply.assert_not_called()
            self.assertFalse((e.work/cp.PENDING).exists())
            self.assertEqual((e.work/'server/bin/world').read_bytes(),b'original')
            self.assertEqual(iw.status(e)['report']['status'],'stopped')
            with self.assertRaisesRegex(ValueError,'[Pp]rofile changed'):
                e.dispatch('world_update',{'__profile':'custom'})
            point = cp.create(e)
            self.assertFalse(point['client'])
            cp.write(e.work,cp.PREVIOUS,dict(point,profile='custom'))
            self.assertTrue(world.status(e)['pending'])
            with self.assertRaises(ValueError):
                world.restore(e,dict(checkpoint=point['id'],confirmed=True))
            self.assertFalse((e.work/cp.PENDING).exists())

    def test_both_server_only_profiles_recover_before_reading_settings(self):
        for family in iw.SERVERS:
            e = self.make(family)
            point = cp.create(e)
            cp.begin(e.work,point,'update')
            (e.work/'settings.json').write_text('{')
            player = e.work/'database/mysql/player'
            player.unlink()
            (e.work/'server/bin/world').write_text('partial')
            with self.assertRaises(ValueError):
                cp.recover(e.work,'custom')
            self.assertTrue((e.work/cp.PENDING).exists())
            again = Engine(e.work,family)
            self.assertEqual(world.status(again)['report']['status'],'recovered')
            self.assertEqual(player.read_text(),'level 30')
            self.assertEqual((e.work/'server/bin/world').read_bytes(),b'original')
            self.assertFalse((e.work/'client/current').exists())
            self.assertFalse(cp.recover(e.work,family))

    def test_failure_restores_settings_data_and_previous_pointer(self):
        for family in iw.SERVERS:
            e = self.make(family)
            player = e.work/'database/mysql/player'
            first = cp.create(e)
            cp.write(e.work,cp.PREVIOUS,first)
            def fail(point):
                self.assertTrue(cp.verify(e.work,point).is_dir())
                self.assertEqual(cp.read(e.work,cp.PENDING)['point'],point)
                player.write_text('partial')
                cp.write(e.work,cp.PREVIOUS,point)
                (e.work/'server/bin/world').unlink()
                (e.work/'settings.json').write_text('{}')
                raise ValueError('bot migration failed')
            with self.assertRaisesRegex(ValueError,'restored and verified.*bot migration failed'):
                world._transaction(e,fail,'update')
            self.assertEqual(player.read_text(),'level 30')
            self.assertEqual(e.config['profile'],family)
            self.assertEqual(cp.read(e.work,cp.PREVIOUS),first)
            self.assertEqual(iw.status(e)['report']['status'],'rolled_back')

    def test_preserve_edit_add_delete_and_upgrade_only_unmodified_files(self):
        for family in iw.SERVERS:
            e = self.make(family)
            root = e.work/'server/quests'
            nextdir = e.work/'builds/next'
            def fill(directory, entries):
                for name,value in entries.items():
                    path = directory/name
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_text(value)
            fill(root,{'global/a.pl':'old','plugins/b.pl':'old','lua_modules/c.lua':'old','gone.pl':'old'})
            meta = dict(repo=iw.QUESTS[family][0],commit='a'*40)
            iw.baseline.capture(e,root,'quests',meta)
            marker = iw.mac.MARKER if family=='takp' else iw.content.MARKER
            cp.write(root,marker,meta)
            fill(root,{'plugins/b.pl':'my edit','local.txt':'extra'})
            (root/'lua_modules/c.lua').unlink()
            fill(nextdir,{'global/a.pl':'new','plugins/b.pl':'new','lua_modules/c.lua':'new','new.pl':'new'})
            entries = iw.baseline.inventory(e,nextdir)
            pin = (*iw.QUESTS[family][:2],iw.files.identity(entries))
            with mock.patch.dict(iw.QUESTS,{family:pin}):
                with mock.patch.object(iw,'_quest_target',return_value=(nextdir,entries)):
                    plan = iw._quest_plan(e)
                self.assertEqual(set(plan['retained']),{'plugins/b.pl','local.txt','lua_modules/c.lua'})
                iw._install_quests(e,plan)
                self.assertEqual((root/'global/a.pl').read_text(),'new')
                self.assertEqual((root/'plugins/b.pl').read_text(),'my edit')
                self.assertEqual((root/'new.pl').read_text(),'new')
                self.assertFalse((root/'gone.pl').exists())
                self.assertFalse((root/'lua_modules/c.lua').exists())
                again = iw._quest_plan(e)
                self.assertEqual(again['changes'],{})
                self.assertEqual(again['retained'],plan['retained'])
                e.github_download.assert_not_called()
                (root/iw.baseline.NAME).write_text('{}')
                with self.assertRaisesRegex(ValueError,'provenance'):
                    iw._quest_plan(e)

    def test_changed_or_locked_generated_file_blocks_install(self):
        for family in iw.SERVERS:
            e = self.make(family)
            cp.write(e.work,'client/current/trasc-client.json',{'executable':'eqgame.exe'})
            client = e.work/'client/current'
            changes = e._client_data_changes(client)
            first = next(iter(changes))
            first.parent.mkdir(exist_ok=True)
            first.write_text('edited')
            data = dict(database_fingerprint='a',sha256={p.name:'f'*64 for p in changes.values()})
            e._export_client_data = mock.Mock(return_value=data)
            e.export_client = mock.Mock()
            with self.assertRaisesRegex(ValueError,'Local client data'):
                iw._client(e)
            cp.write(e.work,'client/addon-locks.json',dict(format=1,locked=[first.relative_to(client).as_posix()]))
            with self.assertRaisesRegex(ValueError,'locked'):
                iw._client(e)
            e.export_client.assert_not_called()
            self.assertEqual(first.read_text(),'edited')

    def test_orphan_rules_are_reinstated_and_checked_after_boot_only(self):
        e = self.make('takp')
        values = {(1,'Saved','30','notes')}
        roster = {'character_data':'roster'}
        with mock.patch.object(iw,'_roster',return_value=roster), \
             mock.patch.object(iw,'_restore_rules') as restore, \
             mock.patch.object(iw,'_rules',return_value=set()) as rows:
            with self.assertRaisesRegex(ValueError,'roster'):
                iw._preserved(e,{'character_data':'different'},values,after_boot=True)
            with self.assertRaisesRegex(ValueError,'unexpectedly'):
                iw._preserved(e,roster,values)
            restore.assert_not_called()
            with self.assertRaisesRegex(ValueError,'could not be verified'):
                iw._preserved(e,roster,values,after_boot=True)
            rows.side_effect = [[],list(values)]
            self.assertEqual(iw._preserved(e,roster,values,after_boot=True),1)

    def test_required_rule_notes_including_empty_and_null(self):
        e = self.make('takp')
        e.mysql = mock.Mock(side_effect=['Field\nnotes\n',
            'id\tname\tvalue\tnotes\n1\t4141\t31\t410A09\n2\t42\t32\t\n3\t43\t33\tNULL\n',''])
        rows = iw._rules(e)
        iw._restore_rules(e,rows)
        sql = e.mysql.call_args.args[0]
        self.assertIn('rule_value,notes)',sql)
        self.assertIn("UNHEX('410A09')",sql)
        self.assertIn("UNHEX('')",sql)
        self.assertIn("UNHEX('33'),NULL",sql)
        self.assertIn('notes=VALUES(notes)',sql)
        e.mysql = mock.Mock(side_effect=['Field\nnotes\n','header\n1\t4141\t31\tbogus\n'])
        with self.assertRaisesRegex(ValueError,'Invalid saved'):
            iw._rules(e)

    def test_stale_current_report_does_not_exempt_files_or_epoch(self):
        e = self.make('takp')
        record = dict(profile=e.profile,format=1,source_commit=iw.revision(e),quest_commit=iw.QUESTS[e.profile][1],
                      installed={'server/bin/world':'b'*64},database=e.config['database'],epoch='outdated',
                      database_epoch=e.config.get('bot_database_epoch'),assets={})
        cp.write(e.work,cp.ACTIVE,record)
        cp.write(e.work,cp.REPORT,dict(status='current'))
        self.assertFalse(iw._current(e,iw._record(e)))
        record.update(epoch=iw.setup_workflow._epoch(e))
        (e.work/'server/quests/test.pl').write_text('test')
        record.update(quests_hash=iw.files.identity(iw.baseline.inventory(e,e.work/'server/quests')))
        with mock.patch.object(iw,'_asset_digest',return_value={}):
            self.assertFalse(iw._current(e,record))
        cp.write(e.work,cp.ACTIVE,dict(record,profile='traditional'))
        self.assertTrue(world.status(e)['pending'])
