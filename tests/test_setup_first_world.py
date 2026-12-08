"""Exercise the real worker's file import and database identity boundary."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import Engine
from test_client_connection import pe
import setup_workflow as setup


class FirstWorld(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def engine(self, profile='custom'):
        with patch('threading.Thread.start'):
            engine = Engine(self.work / profile, profile)
        (engine.work / 'incoming/seed.sql').write_text('SELECT 1;')
        with zipfile.ZipFile(engine.work / 'incoming/client.zip', 'w') as archive:
            archive.writestr('game/eqgame.exe', pe())
            archive.writestr('game/freeport.eqg', b'map')
        return engine

    @staticmethod
    def checked(engine,key,*args):
        watch={'watch_paths':['server/patch_RoF2.conf']} if key=='opcodes' else {}
        return setup._row(key,'verified','checked',**watch)

    def test_new_directories_do_not_skip_maps_or_replace_existing_content(self):
        for profile in ['custom', 'traditional']:
            engine = self.engine(profile)
            request = {'tasks': [{'operation': 'import_maps', 'args': {'url': 'https://example.test/maps'}}]}
            self.assertEqual(setup.preview(engine, request)['steps'][0]['operation'], 'import_maps')
            (engine.work / 'maps/local.map').touch()
            self.assertEqual(setup.preview(engine, request)['steps'][0]['operation'], 'setup_scan')

    def test_real_import_rotates_identity_preserves_pause_and_resumes(self):
        for profile in ['custom', 'traditional']:
            engine = self.engine(profile)
            with patch.object(setup, '_check', side_effect=self.checked):
                setup.scan(engine)
            plan = setup.preview(engine, {'guided': True, 'tasks': [
                {'operation': 'import_client_zip', 'args': {'file': 'client.zip'}},
                {'operation': 'import_database', 'args': {'selection': 'incoming/seed.sql'}},
                {'operation': 'import_maps', 'args': {'url': 'https://example.test/maps'}}]})
            tables = 'account\ncharacter_data\nrule_values\nrule_sets\nvariables\nlauncher\n'
            # Real archive, catalog, import, SQL normalization and settings writes.
            # Only external database processes are substituted.
            with patch.object(engine, 'ensure_db'), patch.object(engine, 'mysql', return_value=tables), \
                    patch.object(engine, 'run', side_effect=lambda *a, **kw: setup.pause(engine, {})):
                result = setup.run(engine, {'token': plan['token'], 'confirmed': True})
            self.assertTrue(engine.config['database_imported'])
            self.assertTrue((engine.work / 'client/current/eqgame.exe').exists())
            self.assertFalse((engine.work / 'incoming/client.zip').exists())
            self.assertEqual(result['plan']['state'], 'paused')
            self.assertEqual(result['plan']['completed'], 2)
            self.assertEqual(result['epoch'], engine.config['bot_database_epoch'])
            self.assertEqual(result['plan']['epoch'], result['epoch'])
            self.assertEqual(result['verified'], 0)
            with patch('threading.Thread.start'):
                reopened = Engine(engine.work, profile)
            resumed = setup.preview(reopened, {'resume': True, 'guided': True})
            self.assertEqual([s['operation'] for s in resumed['steps']], ['import_maps', 'setup_scan'])
            with patch.object(reopened, 'import_maps'), patch.object(setup, '_check', side_effect=self.checked):
                self.assertTrue(setup.run(reopened, {'token': resumed['token'], 'confirmed': True})['ready'])

    def test_interruption_after_client_activation_keeps_installed_files(self):
        engine = self.engine()
        plan = setup.preview(engine, {'guided': True, 'tasks': [
            {'operation':'import_client_zip','args':{'file':'client.zip'}},
            {'operation':'import_database','args':{'selection':'incoming/seed.sql'}}]})
        record = setup.load(engine)
        record['plan']['state'] = 'running'
        setup._save(engine, record)
        engine.import_client_zip(plan['steps'][0]['args'])
        self.assertFalse((engine.work/'incoming/client.zip').exists())
        setup.initialize(engine)
        resumed = setup.preview(engine, {'guided':True, 'resume':True})
        self.assertEqual([s['operation'] for s in resumed['steps']], ['import_database','setup_scan'])
        self.assertTrue((engine.work/'client/current/eqgame.exe').is_file())

    def test_different_identity_cannot_inherit_progress(self):
        engine = self.engine()
        plan = setup.preview(engine, {'tasks': [{'operation': 'import_database', 'args': {'selection': 'incoming/seed.sql'}}]})
        def replace(args):
            engine.config.update(database_imported=True, database_source='incoming/seed.sql', setup_restore_epoch='restored')
        with patch.object(engine, 'import_database', side_effect=replace), self.assertRaisesRegex(ValueError, 'database changed'):
            setup.run(engine, {'token': plan['token'], 'confirmed': True})
        self.assertIsNone(setup.status(engine)['plan'])
