"""Real-file tests for source selection, seeding and per-world opcode review."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import custom_deployment as dep
import matched_release
import opcode_support as support
import takp_runtime


class OpcodeSupport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.engine = types.SimpleNamespace(work=self.work, profile='custom')
        self.source = self.work / 'sources/current'
        self.root = self.source / 'Release-NMS-Server'
        self.server = self.work / 'server'
        self.config = self.put(self.server / 'eqemu_config.json', '{"server":{}}')

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def triptych(self):
        for name in support.NAMES:
            directory = 'loginserver/login_util' if name.startswith('login_') else 'utils/patches'
            self.put(self.root / directory / name, 'server ' + name)

    def scan(self):
        return support.scan(self.engine)

    def test_first_deploy_ignores_tool_copies_and_preserves_existing_edits(self):
        self.config.unlink()
        tool = self.root / 'utils/EQExtractor2/EQExtractor2'
        self.put(tool / 'patch_SoD.conf', 'different extractor opcodes')
        self.put(tool / 'patch_April15-2013.conf', 'only used by extractor')
        self.put(self.root / 'utils/patches/examples/patch_Test.conf', 'nested sample')
        self.put(self.root / 'utils/patches/ordinary.conf', 'not an opcode')
        self.triptych()
        kept = self.put(self.server / 'patch_UF.conf', 'user edit')
        support.install_missing(self.engine)
        self.assertEqual({p.name for p in self.server.iterdir()}, set(support.NAMES))
        self.assertEqual((self.server / 'patch_SoD.conf').read_text(), 'server patch_SoD.conf')
        self.assertEqual(kept.read_text(), 'user edit')
        self.config.write_text('{"server":{}}')
        report = self.scan()
        self.assertEqual(report['counts'], dict(matching=10, changed=1, missing=0, unavailable=0))
        self.assertTrue(report['can_repair'])
        paths = support.watch_paths(self.engine, report)
        self.assertIn('server/patch_SoD.conf', paths)
        self.assertFalse(any('EQExtractor' in path for path in paths))

    def test_runtime_duplicates_fail_before_seeding(self):
        self.triptych()
        self.put(self.root / 'loginserver/login_util/patch_SoD.conf', 'conflict')
        self.assertEqual(self.scan()['state'], 'review')
        self.assertFalse(self.scan()['can_repair'])
        with self.assertRaisesRegex(ValueError, 'patch_SoD.conf'):
            support.install_missing(self.engine)
        self.assertEqual(list(self.server.iterdir()), [self.config])

    def test_seed_failure_leaves_no_partial_file(self):
        self.put(self.root / 'utils/patches/patch_RoF2.conf', 'canonical')
        def fail(engine, source, temp, digest):
            self.put(temp, 'unfinished')
            raise ValueError('interrupted')
        with patch.object(dep, '_copy', side_effect=fail), self.assertRaisesRegex(ValueError, 'interrupted'):
            support.install_missing(self.engine)
        self.assertEqual(list(self.server.iterdir()), [self.config])
        support.install_missing(self.engine)
        self.assertEqual(self.scan()['state'], 'current')

    def test_configured_destinations_and_file_overrides_are_shared_by_scan_and_seed(self):
        self.triptych()
        self.config.write_text(json.dumps({'server': {
            'directories': {'patches': 'live/patches', 'opcodes': str(self.server / 'live/login')},
            'files': {'mail_opcodes': 'chat/mail_opcodes.conf', 'opcodes': 'common/opcodes.conf'}}}))
        support.install_missing(self.engine)
        report = self.scan()
        self.assertEqual(report['state'], 'current')
        actual = {r['name']: r['target'] for r in report['files']}
        for name, directory in [('patch_SoD.conf', 'live/patches'), ('login_opcodes.conf', 'live/login'),
                                ('mail_opcodes.conf', 'chat'), ('opcodes.conf', 'common')]:
            self.assertEqual(actual[name], 'server/' + directory + '/' + name)
            self.assertFalse((self.server / name).exists())

    def test_unsafe_paths_symlinks_and_protected_directories_are_blocked(self):
        self.triptych()
        (self.server / 'linked').symlink_to(self.work, target_is_directory=True)
        for directory in ('../database', 'bin', 'shared', 'linked', str(self.work / 'other'), 'logs'):
            with self.subTest(directory=directory):
                self.config.write_text(json.dumps({'server': {'directories': {'patches': directory}}}))
                self.assertEqual(self.scan()['state'], 'review')
                with self.assertRaises(ValueError):
                    support.install_missing(self.engine)
        self.config.write_text('{"server":{"files":{"mail_opcodes":"eqemu_config.json"}}}')
        with self.assertRaises(ValueError):
            support.install_missing(self.engine)
        self.assertFalse(list(self.work.rglob('server/*/*.conf')))

    def test_missing_pinned_file_is_unavailable_even_if_extractor_and_installed_copy_exist(self):
        self.triptych()
        support.install_missing(self.engine)
        self.put(self.source / 'trasc-source.json', json.dumps({'commit': matched_release.pin()['source_commit']}))
        (self.root / 'utils/patches/patch_SoD.conf').unlink()
        self.put(self.root / 'utils/EQExtractor2/EQExtractor2/patch_SoD.conf', 'tool')
        report = self.scan()
        self.assertEqual(report['state'], 'review')
        self.assertFalse(report['can_repair'])
        self.assertEqual(report['counts']['unavailable'], 1)
        row = next(r for r in report['files'] if r['name'] == 'patch_SoD.conf')
        self.assertEqual(row['status'], 'unavailable')
        self.assertFalse(row['repairable'])

    def test_matched_receipt_uses_verified_cache_then_import_then_hash_only(self):
        name = 'patch_SoD.conf'
        release = 'a' * 64
        digest = hashlib.sha256(b'valid').hexdigest()
        self.put(self.work / support.RECEIPT, json.dumps({'release_sha256': release,
                 'installed': {'server/' + name: digest, 'server/bin/world': 'b' * 64}}))
        installed = self.put(self.server / name, 'valid')
        self.assertEqual(self.scan()['state'], 'current')
        installed.write_text('locally changed')
        self.assertFalse(self.scan()['can_repair'])
        imported = self.put(self.root / 'utils/patches' / name, 'valid')
        cached = self.put(self.work / 'builds' / ('matched-' + release[:16]) / 'patches' / name, 'valid')
        self.assertEqual(self.scan()['files'][0]['source'], str(cached.relative_to(self.work)))
        cached.write_text('wrong bytes')
        self.assertEqual(self.scan()['files'][0]['source'], str(imported.relative_to(self.work)))
        imported.write_text('unrelated bytes')
        report = self.scan()
        self.assertFalse(report['can_repair'])
        self.assertEqual(report['files'][0]['source'], support.RECEIPT)
        self.assertEqual(report['files'][0]['status'], 'changed')
        self.assertEqual(installed.read_text(), 'locally changed')

    def test_traditional_uses_server_assets_and_omits_license(self):
        self.engine.profile = 'traditional'
        self.put(self.source / 'LICENSE', 'license')
        for name in ('patch_RoF2.conf', 'mail_opcodes.conf', 'opcodes.conf'):
            self.put(self.source / 'utils/patches' / name, 'valid')
        self.put(self.source / 'loginserver/login_util/login_opcodes.conf', 'valid')
        self.assert_read_only({'patches/patch_RoF2.conf', 'opcodes/mail_opcodes.conf',
                               'opcodes/opcodes.conf', 'opcodes/login_opcodes.conf'})

    def test_takp_uses_its_own_assets_only(self):
        self.engine.profile = 'takp'
        for relative in takp_runtime.ASSETS.values():
            self.put(self.source / relative, 'valid')
        self.put(self.source / 'utils/patches/patch_RoF2.conf', 'ignored Triptych file')
        self.assert_read_only(set(takp_runtime.ASSETS))

    def assert_read_only(self, paths):
        report = self.scan()
        self.assertEqual({r['target'] for r in report['files']}, {'server/assets/' + path for path in paths})
        self.assertEqual(report['counts']['missing'], len(paths))
        self.assertFalse(report['can_repair'] or report['can_restore'])
        self.assertFalse(any(r['repairable'] for r in report['files']))
        with self.assertRaises(ValueError):
            support.install_missing(self.engine)
        self.assertFalse((self.server / 'assets').exists())
        for relative in paths:
            self.put(self.server / 'assets' / relative, 'valid')
        self.assertEqual(self.scan()['state'], 'current')


if __name__ == '__main__':
    unittest.main()
