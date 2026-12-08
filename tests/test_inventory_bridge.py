"""Movement adapter qualification is independent of any game or player database."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import inventory_bridge as bridge


class InventoryBridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'zone').mkdir()
        self.source, self.header = self.root / bridge.SOURCE, self.root / bridge.HEADER
        self.pristine = b'// test source\n' + bridge.ENTRY + b'\tbool ret = true;\n' + bridge.CONNECTED + b'\t}\n}\n'
        self.source.write_bytes(self.pristine)
        self.other = self.root / 'zone/inventory.cpp'
        self.other.write_bytes(b'guarded move handler')
        guards = {bridge.SOURCE: bridge._sha(self.pristine), 'zone/inventory.cpp': bridge._sha(self.other.read_bytes())}
        changed = patch.object(bridge, 'GUARDS', dict(custom=guards, traditional=guards))
        changed.start()
        self.addCleanup(changed.stop)

    def test_idempotent_custom_patch_and_unchanged_object_inputs(self):
        self.source.write_bytes(self.pristine.replace(b'\n', b'\r\n'))
        expected = bridge.prepare(self.root, 'custom')
        self.assertEqual(expected, bridge.metadata('custom'))
        self.assertEqual(self.header.read_bytes(), bridge.BUNDLED.read_bytes())
        code = self.source.read_bytes()
        self.assertEqual(code.count(b'TrascInventoryMove::Poll'), 1)
        self.assertIn(b'#define TRASC_CUSTOM_INVENTORY 1\r\n', code)
        self.assertNotIn(b'\n', code.replace(b'\r\n', b''))
        with patch.object(bridge, '_replace', side_effect=AssertionError('would force a recompile')):
            self.assertEqual(bridge.prepare(self.root, 'custom'), expected)
        self.assertEqual(self.other.read_bytes(), b'guarded move handler')

    def test_traditional_overlay_does_not_mutate_pristine_source(self):
        result = bridge.output_files(self.root, 'traditional')
        self.assertEqual(self.source.read_bytes(), self.pristine)
        self.assertFalse(self.header.exists())
        self.assertNotIn(b'#define TRASC_CUSTOM', result[bridge.SOURCE])
        self.assertIn(b'Handle_OP_MoveItem(p)', result[bridge.SOURCE])
        self.other.write_bytes(b'unaudited movement')
        with self.assertRaisesRegex(ValueError, 'changed'):
            bridge.output_files(self.root, 'traditional')

    def test_unreviewed_custom_source_remains_usable_without_move(self):
        self.other.write_bytes(b'unaudited movement')
        self.assertIsNone(bridge.prepare(self.root, 'custom'))
        self.assertFalse(self.header.exists())
        self.assertEqual(self.source.read_bytes(), self.pristine)

    def test_edited_managed_inputs_fail_without_overwrite(self):
        bridge.prepare(self.root, 'custom')
        for path in (self.source, self.header, self.other):
            data = path.read_bytes()
            path.write_bytes(data + b'changed')
            with self.assertRaises(ValueError):
                bridge.prepare(self.root, 'custom')
            self.assertEqual(path.read_bytes(), data + b'changed')
            path.write_bytes(data)
        self.header.unlink()
        with self.assertRaises(ValueError):
            bridge.prepare(self.root, 'custom')

    def test_no_linked_inputs_and_failed_install_preserves_original(self):
        self.header.symlink_to(self.other)
        with self.assertRaises(ValueError):
            bridge.prepare(self.root, 'custom')
        self.header.unlink()
        replace = bridge._replace
        def write(path, data):
            if path == self.source:
                raise OSError('no space')
            replace(path, data)
        with patch.object(bridge, '_replace', side_effect=write):
            with self.assertRaises(OSError):
                bridge.prepare(self.root, 'custom')
        self.assertFalse(self.header.exists())
        self.assertEqual(self.source.read_bytes(), self.pristine)

    def test_only_matching_deployed_zone_and_recipe_unlock_moves(self):
        engine = SimpleNamespace(work=self.root, profile='custom')
        binary = self.root / 'server/bin/zone'
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b'fixture zone')
        info = binary.with_name('build-info.json')
        receipt = dict(zone_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
        info.write_text(json.dumps(receipt))
        self.assertFalse(bridge.deployed(engine))
        receipt['inventory_bridge'] = bridge.metadata('custom')
        info.write_text(json.dumps(receipt))
        self.assertTrue(bridge.deployed(engine))
        for profile in ('traditional', 'takp'):
            engine.profile = profile
            self.assertFalse(bridge.deployed(engine))
        engine.profile = 'custom'
        binary.write_bytes(b'different zone')
        self.assertFalse(bridge.deployed(engine))
        for malformed in ('[1]', 'null', '{'):
            info.write_text(malformed)
            self.assertFalse(bridge.deployed(engine))


if __name__ == '__main__':
    unittest.main()
