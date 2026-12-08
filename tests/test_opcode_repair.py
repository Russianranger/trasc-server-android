"""Exercise real Triptych repair files, backups and restart recovery."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import custom_deployment as dep
import opcode_repair as repair
import opcode_support as support


class OpcodeRepairs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.running = self.cancelled = False
        self.engine = types.SimpleNamespace(work=self.work, profile='custom',
            server_running=lambda: self.running, check_cancel=self.check)
        self.root = self.work / 'sources/current/Release-NMS-Server/utils/patches'
        self.root.mkdir(parents=True)
        self.server = self.work / 'server'
        self.server.mkdir()
        self.config = self.server / 'eqemu_config.json'
        self.config.write_text('{"server":{"directories":{"patches":".","opcodes":"opcodes"}}}')
        self.new, self.changed, self.same = 'opcodes.conf', 'patch_SoD.conf', 'patch_RoF2.conf'
        self.files = [self.new, self.changed, self.same]
        for name in self.files:
            (self.root / name).write_text(name + ' from server')
        self.existing = self.server / self.changed
        self.existing.write_text('before')
        self.existing.chmod(0o640)
        os.utime(self.existing, (12000, 12000))
        self.missing = self.server / 'opcodes' / self.new
        (self.server / self.same).write_bytes((self.root / self.same).read_bytes())
        self.layout = self.work / dep.RECOVERY
        self.journal = self.layout / 'journal.json'

    def check(self):
        if self.cancelled:
            raise ValueError('Operation cancelled')

    def args(self):
        return dict(token=support.scan(self.engine)['token'], files=[self.new, self.changed], confirm=True)

    def restore(self, token=None):
        token = token or repair.restore_info(self.engine)['restore_token']
        return repair.restore(self.engine, dict(token=token, confirm=True))

    def test_selected_replacements_have_protected_originals_and_undo(self):
        unrelated = self.server / 'patch_Aug04-2011.conf'
        unrelated.write_text('leave alone')
        original_inode = (self.server / self.same).stat().st_ino
        self.assertIn('Repaired', repair.apply(self.engine, self.args()))
        self.assertEqual(self.missing.read_bytes(), (self.root / self.new).read_bytes())
        self.assertEqual(self.existing.read_bytes(), (self.root / self.changed).read_bytes())
        info = repair.restore_info(self.engine)
        self.assertTrue(info['can_restore'])
        self.assertEqual(info['restore_count'], 2)
        backup = self.layout / 'history' / info['restore_token'] / '1.original'
        self.assertEqual(backup.read_text(), 'before')
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o400)
        self.assertIn('Undid', self.restore())
        self.assertEqual(self.existing.read_text(), 'before')
        self.assertEqual(stat.S_IMODE(self.existing.stat().st_mode), 0o640)
        self.assertEqual(self.existing.stat().st_mtime, 12000)
        self.assertFalse(self.missing.parent.exists())
        self.assertFalse(repair.restore_info(self.engine)['can_restore'])
        self.assertEqual(unrelated.read_text(), 'leave alone')
        self.assertEqual((self.server / self.same).stat().st_ino, original_inode)
        self.assertFalse(self.journal.exists())

    def test_review_and_repair_ignore_extractor_file_with_same_name(self):
        extractor = self.root.parents[1] / support.TOOL_DIR / self.changed
        extractor.parent.mkdir(parents=True)
        extractor.write_text('extractor-only')
        self.existing.write_bytes(extractor.read_bytes())
        review = support.scan(self.engine)
        row = next(r for r in review['files'] if r['name'] == self.changed)
        self.assertEqual(row['ignored'], [str(extractor.relative_to(self.work))])
        self.assertEqual(row['status'], 'changed')
        repair.apply(self.engine, dict(confirm=True, token=review['token'], files=[self.changed]))
        self.assertEqual(self.existing.read_text(), self.changed + ' from server')
        self.assertEqual(extractor.read_text(), 'extractor-only')
        self.restore()
        self.assertEqual(self.existing.read_text(), 'extractor-only')

    def test_matched_release_repair_uses_only_receipt_qualified_bytes(self):
        release = 'a' * 64
        cache = self.work / 'builds' / ('matched-' + release[:16]) / 'patches' / self.changed
        cache.parent.mkdir(parents=True)
        cache.write_bytes(b'matched release')
        receipt = self.work / support.RECEIPT
        receipt.parent.mkdir(exist_ok=True)
        receipt.write_text(json.dumps(dict(release_sha256=release,
            installed={'server/' + self.changed: hashlib.sha256(cache.read_bytes()).hexdigest()})))
        args = {**self.args(), 'files': [self.changed]}
        cache.write_bytes(b'wrong package')
        with self.assertRaises(ValueError):
            repair.apply(self.engine, args)
        self.assertEqual(self.existing.read_text(), 'before')
        cache.write_bytes(b'matched release')
        repair.apply(self.engine, args)
        self.assertEqual(self.existing.read_bytes(), b'matched release')
        self.assertEqual(support.scan(self.engine)['state'], 'current')
        self.restore()
        self.assertEqual(self.existing.read_text(), 'before')

    def test_subset_and_old_restore_token(self):
        repair.apply(self.engine, {**self.args(), 'files': [self.changed]})
        self.assertFalse(self.missing.exists())
        token = repair.restore_info(self.engine)['restore_token']
        repair.apply(self.engine, {**self.args(), 'files': [self.new]})
        with self.assertRaisesRegex(ValueError, 'latest'):
            self.restore(token)
        self.restore()
        self.assertFalse(self.missing.exists())
        self.assertEqual(self.existing.read_bytes(), (self.root / self.changed).read_bytes())

    def test_no_default_overwrite_or_unreviewed_files(self):
        for changes in ({'confirm': 1}, {'confirm': False}, {'files': []}, {'files': self.new},
                        {'files': [self.same]}, {'files': ['../eqemu_config.json']},
                        {'files': [self.changed, self.changed]}, {'token': ''},
                        {'__profile': 'takp'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                repair.apply(self.engine, {**self.args(), **changes})
        self.assertFalse(self.layout.exists())
        self.assertEqual(self.existing.read_text(), 'before')

    def test_scope_running_pending_and_other_leases(self):
        for profile in ('traditional', 'takp'):
            self.engine.profile = profile
            self.assertFalse(repair.restore_info(self.engine)['can_restore'])
            with self.assertRaises(ValueError):
                repair.apply(self.engine, self.args())
        self.engine.profile = 'custom'
        self.running = True
        with self.assertRaisesRegex(ValueError, 'Stop'):
            repair.apply(self.engine, self.args())
        self.running = False
        with dep.lease(self.engine), self.assertRaisesRegex(ValueError, 'Another'):
            repair.apply(self.engine, self.args())
        for name in ('backups/matched-update/pending.json', 'run/source-update.json',
                     dep.RECOVERY + '/journal.json', dep.RECOVERY + '/journal.events'):
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'pending'):
                repair.apply(self.engine, self.args())
            path.unlink()
        self.assertFalse(self.missing.exists())

    def test_source_and_target_changes_invalidate_preview(self):
        for p in (self.existing, self.root / self.new, self.config):
            before, args = p.read_bytes(), self.args()
            p.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'review changed'):
                repair.apply(self.engine, args)
            p.write_bytes(before)
        self.assertFalse(self.missing.exists())

    def test_symlink_target_and_source_are_rejected_even_with_matching_bytes(self):
        for p in (self.existing, self.root / self.changed):
            args = self.args()
            saved = p.with_suffix('.other')
            p.rename(saved)
            p.symlink_to(saved)
            self.assertIn('symbolic', support.scan(self.engine)['detail'])
            with self.assertRaises(ValueError):
                repair.apply(self.engine, args)
            p.unlink()
            saved.rename(p)
        self.assertFalse(self.missing.exists())

    def test_forward_copy_failure_rolls_back_and_removes_new_files(self):
        original = dep._copy
        def copy(engine, source, target, expected, **kwargs):
            if Path(source) == self.root / self.changed:
                self.assertTrue(self.missing.exists())
                self.cancelled = True
            return original(engine, source, target, expected, **kwargs)
        with patch.object(dep, '_copy', side_effect=copy), self.assertRaisesRegex(ValueError, 'cancelled'):
            repair.apply(self.engine, self.args())
        self.assertFalse(self.journal.exists())
        self.assertFalse(self.missing.parent.exists())
        self.assertEqual(self.existing.read_text(), 'before')

    def test_process_death_during_apply_recovers_with_shared_journal(self):
        original = dep._copy
        def copy(engine, source, target, expected, **kwargs):
            if Path(source) == self.root / self.changed:
                raise OSError('interrupted')
            return original(engine, source, target, expected, **kwargs)
        with patch.object(dep, '_copy', side_effect=copy), patch.object(dep, '_rollback', side_effect=SystemExit), self.assertRaises(SystemExit):
            repair.apply(self.engine, self.args())
        self.assertTrue(self.missing.exists())
        self.assertTrue(dep.recover(self.engine)['rolled_back'])
        self.assertFalse(self.missing.parent.exists())
        self.assertEqual(self.existing.read_text(), 'before')
        self.assertFalse(repair.restore_info(self.engine)['can_restore'])

    def test_restore_rechecks_all_targets_backup_and_configuration(self):
        repair.apply(self.engine, self.args())
        token = repair.restore_info(self.engine)['restore_token']
        backup = self.layout / 'history' / token / '1.original'
        backup.chmod(0o600)
        for p in (self.missing, self.existing, self.config, backup):
            original = p.read_bytes()
            p.write_text('{}')
            self.assertFalse(repair.restore_info(self.engine)['can_restore'])
            with self.assertRaises(ValueError):
                self.restore(token)
            self.assertTrue(self.missing.exists())
            self.assertEqual(p.read_text(), '{}')
            self.assertFalse(self.journal.exists())
            p.write_bytes(original)
        self.running = True
        with self.assertRaisesRegex(ValueError, 'Stop'):
            self.restore(token)
        self.running = False
        with self.assertRaisesRegex(ValueError, 'confirm'):
            repair.restore(self.engine, {'token': token})
        self.assertTrue(repair.restore_info(self.engine)['can_restore'])

    def test_interrupted_restore_resumes_all_files_after_restart(self):
        repair.apply(self.engine, self.args())
        original = Path.unlink
        def unlink(path, *args, **kwargs):
            if path == self.missing:
                raise SystemExit('lost process')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'unlink', unlink), self.assertRaises(SystemExit):
            self.restore()
        self.assertTrue(self.missing.exists())
        self.assertTrue(self.journal.exists())
        self.assertEqual(self.existing.read_text(), 'before')
        self.assertTrue(dep.recover(self.engine)['rolled_back'])
        self.assertFalse(self.missing.exists())
        self.assertFalse(repair.restore_info(self.engine)['can_restore'])


if __name__ == '__main__':
    unittest.main()
