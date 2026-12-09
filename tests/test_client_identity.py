"""Real import/prepare entry points for isolated non-stock clients; no game assets required."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
import client_identity as identity
from engine import Engine
import setup_workflow


def windows(payload, machine=0x8664):
    data = bytearray(512)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 60, 64)
    data[64:68] = b'PE\0\0'
    struct.pack_into('<HH', data, 68, machine, 1)
    struct.pack_into('<HHH', data, 84, 240, 2, 0x20b if machine == 0x8664 else 0x10b)
    struct.pack_into('<II', data, 64+24+240+16, len(payload), 512)
    return bytes(data) + payload


def program():
    return {'app/hailstone.exe': windows(b'Hailstone\0--game-dir\0'), 'app/ui/modern/ui.ini': b'[Pack]',
            'app/shaders/default.spv': b'SPV'}


def assets(root='EQ/'):
    return {root+name: b'owned' for name in (*identity.HAIL_ASSETS, 'snd1.pfs', 'EqHost.txt')}


class IdentityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.engine = self.world('world1', 'hailstone')

    def world(self, slot, kind):
        return Engine(self.root/slot, 'traditional', slot, kind)

    @staticmethod
    def stage(engine, files):
        with zipfile.ZipFile(engine.work/'incoming/client.zip','w') as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        return {'file':'client.zip'}

    def install(self, engine, files):
        return engine.dispatch('import_client_zip', self.stage(engine, files))

    def test_separate_imports_are_additive_and_prepare_records_the_endpoint(self):
        for index, order in enumerate(((program(), assets()), (assets(), program())), 2):
            with self.subTest(order=list(order[0])[0]):
                engine = self.world('world'+str(index), 'hailstone')
                for package in order:
                    self.install(engine, package)
                self.assertFalse(identity.inspect(engine)['launch_supported'])
                engine.config['login_port'] = 6201
                engine.dispatch('prepare_client', {})
                info = engine.dispatch('client_identity_status', {})
                self.assertEqual('recognized', info['verification'])
                self.assertTrue(info['launch_supported'], info['message'])
                self.assertEqual('x86_64', info['architecture'])
                self.assertEqual(64, len(info['fingerprint']))
                target = engine.work/'client/hailstone-assets/EqHost.txt'
                self.assertEqual(identity._local_host(6201), target.read_bytes())
                originals = list((engine.work/'backups/client-setup').glob('*/EqHost.txt'))
                self.assertEqual([b'owned'], [p.read_bytes() for p in originals])
                target.write_text('changed')
                self.assertFalse(identity.summary(engine)['prepared'])
                engine.dispatch('prepare_client', {})
                self.install(engine, assets())
                self.assertFalse(identity.inspect(engine)['prepared'])
                self.assertFalse(identity.summary(self.engine)['program_present'])

    def test_asset_only_import_needs_all_game_data_before_rotation(self):
        self.install(self.engine, assets())
        receipt = self.engine.work/'client/hailstone-assets/trasc-assets.json'
        original = receipt.read_bytes()
        incomplete = assets()
        del incomplete['EQ/resources/skillcaps.txt']
        with self.assertRaisesRegex(ValueError, 'skillcaps'):
            self.install(self.engine, incomplete)
        self.assertEqual(original, receipt.read_bytes())

    def test_combined_import_prepare_and_manual_change_detection(self):
        self.install(self.engine, dict(program(), **assets('app/game/')))
        self.engine.dispatch('prepare_client', {})
        self.assertTrue(identity.inspect(self.engine)['launch_supported'])
        host = self.engine.work/'client/current/game/EqHost.txt'
        self.assertEqual(identity._local_host(5999), host.read_bytes())
        self.assertEqual('verified', setup_workflow._check(self.engine, 'connection', False, {})['state'])
        self.assertEqual('attention', setup_workflow._check(self.engine, 'compatibility', False, {})['state'])
        (self.engine.work/'server/patch_RoF2.conf').write_text('OP_Test=1')
        self.assertEqual('optional', setup_workflow._check(self.engine, 'compatibility', False, {})['state'])
        with (self.engine.work/'client/current/hailstone.exe').open('ab') as stream:
            stream.write(b'changed')
        self.assertIn('changed since import', identity.inspect(self.engine)['message'])

    def test_wrong_binary_or_incomplete_package_cannot_replace_recognized_program(self):
        self.install(self.engine, program())
        old = identity.inspect(self.engine)['fingerprint']
        bad = program()
        bad['app/hailstone.exe'] = windows(b'An unrelated x64 program')
        with self.assertRaisesRegex(ValueError, 'Hailstone'):
            self.install(self.engine, bad)
        del bad['app/ui/modern/ui.ini']
        with self.assertRaisesRegex(ValueError, 'ui/modern'):
            self.install(self.engine, bad)
        self.assertEqual(old, identity.inspect(self.engine)['fingerprint'])
        for operation in ('client_dll_deploy', 'client_spellbook_apply', 'client_4gb_apply',
                          'export_client', 'import_client_ui', 'matched_release_apply'):
            with self.subTest(op=operation), self.assertRaisesRegex(ValueError, 'own client files'):
                self.engine.dispatch(operation, {})

    def test_first_setup_review_only_prepares_after_both_hailstone_inputs(self):
        for package, expected in ((program(),False), (assets(),False), (dict(program(), **assets('app/data/')),True)):
            self.stage(self.engine,package)
            plan = setup_workflow.preview(self.engine, {'tasks': [
                {'operation':'import_client_zip','args':{'file':'client.zip'}},
                {'operation':'prepare_client'}]})
            self.assertEqual(expected, 'prepare_client' in [step['operation'] for step in plan['plan']['steps']])

    def test_tob_requires_build_evidence_and_never_enables_launch(self):
        engine = self.world('world2','tob')
        files = {'eqgame.exe': windows(b'Sep 11 2025\0\0\x0011:54:10'), 'game.eqg':b'zone'}
        self.stage(engine, files)
        self.assertGreater(setup_workflow._client_preview(engine, 'client.zip')['client_bytes'], 512)
        self.install(engine, files)
        result = identity.inspect(engine)
        self.assertEqual('candidate',result['verification'])
        self.assertFalse(result['catalog_match'])
        self.assertFalse(result['launch_supported'])
        self.assertIn('ToB login', result['message'])
        self.assertEqual(identity.TOB_BUILD,result['build'])
        for exe in (windows(b'Another live client'), windows(b'Sep 11 2025 11:54:10', 0x14c)):
            with self.assertRaisesRegex(ValueError, 'Unrecognized ToB'):
                self.install(engine, {**files,'eqgame.exe':exe})
        with self.assertRaisesRegex(ValueError, 'inspection only'):
            engine.dispatch('prepare_client', {})

    def test_valid_x64_binary_cannot_be_misclassified_as_legacy_client(self):
        engine = self.world('world2','rof2')
        with self.assertRaisesRegex(ValueError, '64-bit'):
            self.install(engine, {'eqgame.exe':windows(b'64bit'), 'zone.eqg':b'zone'})


if __name__ == '__main__':
    unittest.main()
