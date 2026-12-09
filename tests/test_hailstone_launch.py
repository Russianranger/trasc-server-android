import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import client_runner
import client_vulkan


class HailstoneLaunchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.client = Path(directory.name) / 'client'
        self.client.mkdir()
        self.separate = Path(directory.name) / 'assets'
        program = bytearray(512)
        program[:2] = b'MZ'
        struct.pack_into('<I', program, 60, 64)
        program[64:68] = b'PE\0\0'
        struct.pack_into('<HH', program, 68, 0x8664, 1)
        struct.pack_into('<HHH', program, 84, 112, 2, 0x20b)
        program.extend(b'Hailstone\0--game-dir\0')
        (self.client/'Hailstone.exe').write_bytes(program)
        self.request = dict(mode='client', executable='Hailstone.exe', renderer='turnip',
                            resolution='800x600', profile='custom', client_kind='hailstone',
                            asset_dir='EverQuest Assets', login_port=5999)
        self.metadata = dict(client_kind='hailstone', format='pe', architecture='x86_64',
                             executable='Hailstone.exe', prepared=True, prepared_assets='bundled',
                             login_port=5999, asset_dir=self.request['asset_dir'], fingerprint=hashlib.sha256(program).hexdigest())
        self.assets = self.client/'EverQuest Assets'
        self.assets.mkdir()
        self.endpoint = b'[LoginServer]\r\nHost=127.0.0.1:5999\r\n'
        (self.assets/'EQHost.txt').write_bytes(self.endpoint)
        self.receipt = self.client/'trasc-client.json'
        self.receipt.write_text(json.dumps(self.metadata))

    def test_uses_game_assets_without_stock_args_or_dlls(self):
        with patch.object(client_runner, 'CLIENT', self.client):
            self.assertEqual(client_runner.validate_request(self.request)['client_type'], 'hailstone')
            self.assertEqual(client_runner.client_arguments(self.request),
                             [r'D:\Hailstone.exe', '--game-dir', r'D:\EverQuest Assets'])
        env = {'WINEDLLOVERRIDES': ''}
        client_vulkan.configure_environment(env, self.client, self.client, self.client, dxvk=False)
        self.assertNotIn('DXVK_HUD', env)
        self.assertNotIn('d3d9', env['WINEDLLOVERRIDES'])

    def test_separate_assets_and_stale_generation(self):
        self.separate.mkdir()
        (self.separate/'EQHost.txt').write_bytes(self.endpoint)
        self.request['asset_dir'] = ''
        self.metadata.update(asset_dir='', prepared_assets='first')
        self.receipt.write_text(json.dumps(self.metadata))
        generation = self.separate/'trasc-assets.json'
        generation.write_text('{"id":"first"}')
        client_runner.validate_hailstone(self.request, self.client, self.separate)
        self.assertEqual(client_runner.hailstone_assets(self.request, self.client, self.separate),
                         (self.separate, 'E:\\'))
        generation.write_text('{"id":"second"}')
        with self.assertRaisesRegex(ValueError, 'Prepare'):
            client_runner.validate_hailstone(self.request, self.client, self.separate)

    def test_changed_port_binary_and_unsupported_adapters(self):
        with patch.object(client_runner, 'CLIENT', self.client):
            with self.assertRaisesRegex(ValueError, 'local login'):
                client_runner.validate_request(dict(self.request, login_port=6010))
            with self.assertRaisesRegex(ValueError, 'Turnip'):
                client_runner.validate_request(dict(self.request, renderer='software'))
            with self.assertRaisesRegex(ValueError, 'ToB login'):
                client_runner.validate_request(dict(self.request, client_kind='tob'))
            with (self.client/'Hailstone.exe').open('ab') as program:
                program.write(b'new build')
            with self.assertRaisesRegex(ValueError, 'changed since import'):
                client_runner.validate_request(self.request)

    def test_asset_paths_cannot_escape_world(self):
        (self.client/'linked').symlink_to(self.client.parent, target_is_directory=True)
        for relative in ('../otherworld', 'C:/outside', '/outside', 'linked'):
            with self.subTest(relative=relative), self.assertRaises(ValueError):
                client_runner.hailstone_assets(dict(self.request, asset_dir=relative), self.client, self.separate)


if __name__ == '__main__':
    unittest.main()
