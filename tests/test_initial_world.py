"""First-visit safety and resumability on private, disposable worlds."""
import io
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import initial_world as initial
import world_checkpoint as cp
from engine import Engine
from test_client_spellbook import synthetic


class InitialWorld(unittest.TestCase):
    def make(self, family='traditional', raw=b'bad exe'):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.e=e=Engine(directory.name,family)
        self.w=w=Path(directory.name)
        self.assertEqual(initial.status(e)['state'],'empty')
        root=w/initial.INPUT
        (root/'game').mkdir(parents=True)
        (root/'.owned').touch()
        (root/'game/eqgame.exe').write_bytes(raw)
        token=secrets.token_hex(16)
        cp.write(w,initial.INPUT+'/input.json',dict(format=1,profile=family,files=1,bytes=len(raw),token=token))
        self.args={'__profile':family,'token':token,'confirmed':True}
        self.assertEqual(initial.status(e)['state'],'staged')

    def run_setup(self, **overrides):
        return self.e.dispatch('initial_world',dict(self.args,**overrides))

    def test_refuse_every_existing_world_and_preserve_files(self):
        self.make()
        for f in ('server/bin/world','database/peq/player.ibd','maps/base/zone.map',
                  'client/current/eqgame.exe','client/addon-locks.json','sources/current/local.ini',
                  'incoming/source-download.zip','incoming/maps-download.zip',cp.PREVIOUS):
            dest=self.w/f
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(b'keep')
            with self.assertRaises(ValueError):self.run_setup()
            self.assertEqual(dest.read_bytes(),b'keep')
            self.assertFalse((self.w/initial.JOURNAL).exists())
            dest.unlink()
            while not any(dest.parent.iterdir()) and dest.parent.name not in ['server','database','maps','client','sources','incoming','backups']:
                dest.parent.rmdir()
                dest=dest.parent

    def test_stale_selection_and_no_confirmation(self):
        self.make()
        for changes in ({'__profile':'custom'},{'token':'expired'},{'confirmed':False}):
            with self.assertRaises(ValueError):self.run_setup(**changes)
            self.assertEqual(initial.status(self.e)['state'],'staged')
        with self.assertRaises(ValueError):self.e.enqueue('start',{})

    def test_only_owned_bad_input_is_released(self):
        self.make('custom')
        (self.w/'incoming/private.zip').write_bytes(b'keep')
        with self.assertRaises(ValueError):self.run_setup()
        self.assertEqual(initial.status(self.e)['state'],'empty')
        self.assertEqual((self.w/'incoming/private.zip').read_bytes(),b'keep')
        self.make()
        (self.w/initial.INPUT/'.owned').unlink()
        with self.assertRaises(ValueError):self.run_setup()
        self.assertTrue((self.w/initial.INPUT/'game/eqgame.exe').is_file())

    def test_exported_spellbook_recreates_protected_original(self):
        base=synthetic()
        with patch.object(initial.client_spellbook,'BASE_SHA256',initial.connection.sha(base)):
            raw=initial.client_spellbook.build(base)
            self.make("custom",raw)
            root=self.w/initial.INPUT
            receipt=cp.read(self.w,initial.INPUT+"/input.json")
            (root/"game/TRASC-RoF2-original.bin").write_bytes(base)
            with self.assertRaises(ValueError):
                initial._exported_original(root/"game",raw[:-1]+bytes([raw[-1]^1]))
            receipt.update(files=2,bytes=len(base)+len(raw))
            cp.write(self.w,initial.INPUT+"/input.json",receipt)
            initial._client(self.e,receipt)
            check=initial.client_spellbook.status(self.e)
            self.assertTrue(check["patched"] and check["backup_exists"],check)
            self.assertEqual(base,(self.w/check["backup_path"]).read_bytes())
            initial._client(self.e,receipt)
            self.assertEqual(raw,(self.w/initial.CLIENT/"eqgame.exe").read_bytes())

    def test_wrong_takp_credentials_never_start_install(self):
        self.make('takp')
        with self.assertRaisesRegex(ValueError,'local TAKP'):self.run_setup(username='invalid name',password='fake')
        self.assertEqual(initial.status(self.e)['state'],'staged')

    def test_pause_uses_activated_client_until_target_changes(self):
        self.make(raw=synthetic(True))
        self.e.current_job={'operation':'initial_world'}
        def pause(e):initial.pause(e,self.args)
        with patch.object(initial,'_source',side_effect=pause):
            self.assertEqual(self.run_setup()['state'],'paused')
        self.assertEqual(initial.status(self.e)['state'],'resume')
        self.assertTrue((self.w/initial.CLIENT/'eqgame.exe').exists())
        self.assertFalse((self.w/initial.INPUT/'game').exists())
        self.e.current_job=None
        with patch.object(initial,'pins',return_value={'source':'changed'}):
            self.assertEqual(initial.status(self.e)['state'],'blocked')
            with self.assertRaises(ValueError):self.run_setup()
        (self.w/'database/player.ibd').write_bytes(b'keep')
        self.assertEqual(initial.status(self.e)['state'],'blocked')
        with self.assertRaises(ValueError):self.run_setup()
        self.assertEqual((self.w/'database/player.ibd').read_bytes(),b'keep')

    def test_incomplete_seed_and_hash_failure(self):
        self.make()
        seed=self.w/'incoming/initial-seed.zip'
        with patch.object(initial.template_inputs,'_response',return_value=io.BytesIO(b'truncated')):
            with self.assertRaisesRegex(ValueError,'checksum'):initial._fetch_seed(self.e,seed)
        self.assertFalse(seed.exists())
        self.assertFalse(seed.with_suffix('.partial').exists())
        self.assertFalse(self.e.config.get('database_imported'))

    def test_first_checkpoint_failure_and_power_loss_resume_without_reinstall(self):
        self.make(raw=synthetic(True))
        e,w=self.e,self.w
        e.config['bot_database_epoch']='one'
        def initialize(e,r,args):
            e.config.update(initial_owner=r['token'],database_imported=True)
            r.update(database_started=True,database_epoch='one')
            e.save()
            (w/'database/mysql').mkdir()
            (w/'database/player').write_text('level 1')
        def activate(e,r,point):
            (w/'server/bin').mkdir()
            (w/'server/bin/world').write_bytes(b'world')
            cp.write(w,cp.ACTIVE,dict(profile=e.profile,source_commit=initial.pins(e)['source'],
                     checkpoint=point['id'],installed={}))
            return dict(status='verified')
        with patch.object(initial,'_source') as source,patch.object(initial,'_content'), \
             patch.object(initial,'_database',side_effect=initialize) as db, \
             patch.object(initial,'_activate',side_effect=activate) as install, \
             patch.object(cp,'verify_files'):
            with patch.object(cp,'verify',side_effect=OSError('readback failed')):
                with self.assertRaisesRegex(OSError,'readback failed'):self.run_setup()
            self.assertEqual(initial.status(e)['state'],'resume')
            self.assertFalse((w/cp.PREVIOUS).exists())
            self.assertFalse((w/cp.REPORT).exists())
            e.config['bot_database_epoch']='different'
            with self.assertRaises(ValueError):self.run_setup()
            e.config['bot_database_epoch']='one'
            self.e=Engine(w,e.profile)
            self.assertEqual(self.run_setup()['state'],'complete')
            cp.verify(w,cp.read(w,cp.PREVIOUS))
            self.assertEqual((w/'database/player').read_text(),'level 1')
            with self.assertRaises(ValueError):self.run_setup()
            for step in [db,source,install]:step.assert_called_once()
