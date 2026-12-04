"""Exercise file backups, interruption recovery and local-edit protection."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
from engine import Engine
import matched_release as matched
import modern_bot_bridge


def sha(data):
    return hashlib.sha256(data).hexdigest()


class MatchedReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.engine = Engine(self.work)
        self.engine.config['database_imported'] = True
        self.client = self.work/'client/current'
        self.client.mkdir()
        (self.client/'trasc-client.json').write_text('{"imported":true}')
        self.engine.write_config()
        self.release = {'format': 1, 'available': True, 'sha256': 'a'*64,
                        'source_commit': 'b'*40, 'file': 'matched.tar.gz', 'url': 'https://example.invalid/matched'}
        self.root = matched._root(self.engine, self.release)
        self.root.mkdir(parents=True)
        self.files = {'bin/world': b'new binary', 'patches/patch_RoF2.conf': b'new opcodes',
                      'quests/global/new.lua': b'new quest', 'client/uifiles/default/New.xml': b'new UI'}
        self.files.update({'client/dinput8.dll': b'qualified DLL',
            'verification/client-build.json': json.dumps({'sha256': sha(b'qualified DLL'),
                'source_identity': {'commit': 'b'*40}}).encode(),
            'verification/client-source-manifest.json': b'{}'})
        for name, data in self.files.items():
            target = self.root/name; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
        self.oldquest = self.work/'server/quests/global/old.lua'
        self.oldquest.parent.mkdir(parents=True); self.oldquest.write_bytes(b'old upstream')
        (self.work/'server/quests/local.lua').write_bytes(b'local quest')
        (self.work/'server/patch_RoF2.conf').write_bytes(b'old opcodes')
        self.record = {'source_commit': 'b'*40, 'files': {n: sha(v) for n, v in self.files.items()},
                       'previous': {'quests/global/old.lua': sha(b'old upstream'),
                                    'patches/patch_RoF2.conf': sha(b'old opcodes')},
                       'bot_creation_bridge': modern_bot_bridge.metadata('custom'),
                       'database_versions': [9332, 9054, 536]}
        self.save_record()
        for name, value in [('pin', lambda: self.release), ('_ready', lambda e: self.client)]:
            p = patch.object(matched, name, value); p.start(); self.addCleanup(p.stop)
        self.events = []
        p = patch.object(matched, 'bootstrap_bots', return_value=False)
        p.start(); self.addCleanup(p.stop)
        for name, value in [('ensure_db', lambda: None), ('backup_database', self.backup),
                            ('export_client', self.export), ('run', lambda args, **k: self.events.append('restore' if str(args[0]) == 'mariadb' else 'shared')),
                            ('mysql', lambda *a, **k: 'version\tbots\tcustom\n9332\t9054\t536\n')]:
            p = patch.object(self.engine, name, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(matched.gameplay_rules, 'migrate', side_effect=self.migrate)
        p.start(); self.addCleanup(p.stop)

    def save_record(self):
        path = self.root/'release.json'; path.write_text(json.dumps(self.record))
        self.release['manifest_sha256'] = sha(path.read_bytes())

    def backup(self, args):
        self.events.append('backup')
        with gzip.open(self.work/'backups/full.sql.gz', 'wb') as stream:
            stream.write(b'CREATE TABLE saved (id INT);\nINSERT INTO saved VALUES(7);\n')
        return {'file': 'backups/full.sql.gz'}

    def migrate(self, engine, include_bots=False):
        self.assertTrue(include_bots)
        self.assertEqual((self.work/'server/bin/world').read_bytes(), b'new binary')
        self.events.append('migrate')
        return {'preserved_rules': 25}

    def export(self, args):
        self.events.append('export')
        return {'local_client_synced': True}

    def apply(self, preview):
        return matched.apply(self.engine, {'token': preview['token'], 'confirmed': True})

    def test_matched_install_backs_up_replaced_deleted_files_and_keeps_local_quests(self):
        preview = matched.preview(self.engine, {})
        self.assertEqual(preview['deletions'], 1)
        self.apply(preview)
        self.assertEqual(self.events, ['backup', 'migrate', 'export', 'shared'])
        self.assertFalse(self.oldquest.exists())
        self.assertEqual((self.work/'server/quests/local.lua').read_bytes(), b'local quest')
        self.assertEqual((self.work/'server/patch_RoF2.conf').read_bytes(), b'new opcodes')
        history = self.work/'backups/matched-update'/preview['token']
        backups = [p.read_bytes() for p in history.iterdir() if p.name.isdigit()]
        self.assertIn(b'old upstream', backups); self.assertIn(b'old opcodes', backups)
        self.assertFalse((self.work/matched.PENDING).exists())
        self.assertEqual(json.loads((self.work/'logs/client-dll-deploy.json').read_text())['sha256'], sha(b'qualified DLL'))

    def test_locally_modified_obsolete_script_blocks_deletion_and_migrations(self):
        self.oldquest.write_bytes(b'private edit')
        preview = matched.preview(self.engine, {})
        self.assertIn('server/quests/global/old.lua', preview['conflicts'])
        with self.assertRaisesRegex(ValueError, 'local edits'):
            self.apply(preview)
        self.assertEqual(self.events, [])
        self.assertEqual(self.oldquest.read_bytes(), b'private edit')

    def test_client_lock_and_post_preview_change_are_not_overwritten(self):
        target = self.client/'addon-locks.json'  # Locks live beside current client.
        (self.work/'client/addon-locks.json').write_text(json.dumps({'format': 1, 'locked': ['uifiles/default/New.xml']}))
        preview = matched.preview(self.engine, {})
        self.assertTrue(preview['conflicts'])
        (self.work/'client/addon-locks.json').unlink()
        preview = matched.preview(self.engine, {})
        self.oldquest.write_bytes(b'late edit')
        with self.assertRaisesRegex(ValueError, 'files changed'):
            self.apply(preview)

    def test_modified_download_and_wrong_bot_adapter_are_rejected(self):
        (self.root/'bin/world').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'files changed'):
            matched.preview(self.engine, {})
        (self.root/'bin/world').write_bytes(self.files['bin/world'])
        self.record['bot_creation_bridge'] = {}; self.save_record()
        with self.assertRaisesRegex(ValueError, 'offline-bot adapter'):
            matched.preview(self.engine, {})

    def test_interrupted_file_replacement_resumes_using_original_backups(self):
        preview = matched.preview(self.engine, {})
        original = matched._replace
        def interrupt(source, target, mode):
            original(source, target, mode)
            if target == self.work/'server/bin/world':
                raise RuntimeError('power lost')
        with patch.object(matched, '_replace', side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, 'power lost'):
                self.apply(preview)
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            matched.require_complete(self.engine)
        resumed = matched.preview(self.engine, {})
        self.assertTrue(resumed['resume']); self.apply(resumed)
        self.assertEqual(self.events.count('backup'), 1)
        matched.require_complete(self.engine)

    def test_failed_migration_keeps_new_binaries_stopped_and_resumes(self):
        preview = matched.preview(self.engine, {})
        with patch.object(matched.gameplay_rules, 'migrate', side_effect=RuntimeError('SQL failed')):
            with self.assertRaisesRegex(RuntimeError, 'SQL failed'):
                self.apply(preview)
        self.assertTrue((self.work/matched.PENDING).exists())
        self.assertEqual((self.work/'server/bin/world').read_bytes(), b'new binary')
        self.apply(matched.preview(self.engine, {}))
        self.assertEqual(self.events.count('backup'), 1)
        self.assertLess(self.events.index('restore'), self.events.index('migrate'))

    def test_corrupt_backup_prevents_migration_retry(self):
        preview = matched.preview(self.engine, {})
        with patch.object(matched.gameplay_rules, 'migrate', side_effect=RuntimeError('interrupted SQL')):
            with self.assertRaises(RuntimeError):
                self.apply(preview)
        (self.work/'backups/full.sql.gz').write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'original database backup'):
            self.apply(matched.preview(self.engine, {}))
        self.assertNotIn('restore', self.events)
        self.assertNotIn('migrate', self.events)
        self.assertTrue((self.work/matched.PENDING).exists())

    def test_export_failure_resume_does_not_repeat_completed_migrations(self):
        preview = matched.preview(self.engine, {})
        with patch.object(self.engine, 'export_client', side_effect=RuntimeError('export failed')):
            with self.assertRaisesRegex(RuntimeError, 'export failed'):
                self.apply(preview)
        self.apply(matched.preview(self.engine, {}))
        self.assertEqual(self.events.count('migrate'), 1)

    def test_symbolic_target_is_refused(self):
        self.oldquest.unlink(); self.oldquest.symlink_to(self.work/'server/patch_RoF2.conf')
        with self.assertRaisesRegex(ValueError, 'symbolic'):
            matched.preview(self.engine, {})

    def test_new_upstream_quest_cannot_overwrite_a_local_script_with_same_name(self):
        target = self.work/'server/quests/global/new.lua'
        target.write_bytes(b'local authored quest')
        preview = matched.preview(self.engine, {})
        self.assertIn('server/quests/global/new.lua', preview['conflicts'])

    def test_tampered_pending_binary_is_rejected_before_migration_retry(self):
        preview = matched.preview(self.engine, {})
        with patch.object(matched.gameplay_rules, 'migrate', side_effect=RuntimeError('SQL failed')):
            with self.assertRaises(RuntimeError):
                self.apply(preview)
        (self.work/'server/bin/world').write_bytes(b'changed during interruption')
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            self.apply(matched.preview(self.engine, {}))
        self.assertNotIn('migrate', self.events)


if __name__ == '__main__':
    unittest.main()
