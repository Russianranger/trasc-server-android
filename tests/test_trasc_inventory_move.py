"""Exercise the actual header on both qualified API surfaces, including mailbox races."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class ZoneMoveHostTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('g++'), 'requires g++')
    def test_zone_move_adapter(self):
        for profile in ('custom', 'traditional'):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as temp:
                exe = Path(temp) / 'move'
                command = ['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                           str(Path(__file__).with_name('trasc_inventory_move.cpp')), '-o', str(exe)]
                if profile == 'custom':
                    command.append('-DTRASC_CUSTOM_INVENTORY=1')
                subprocess.run(command, check=True, timeout=90)
                subprocess.run([str(exe), temp], check=True, timeout=15)
