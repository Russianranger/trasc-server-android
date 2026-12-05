"""Compiler output stays identifiable across profiles, errors and setup plans."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import Engine


class BuildLogsTests(unittest.TestCase):
    def test_build_output_and_rotation_across_profiles(self):
        for profile in ('custom', 'traditional', 'takp'):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as temporary:
                engine = Engine(Path(temporary), profile)
                def compile_server(args):
                    engine.run([sys.executable, '-c', 'import sys; print("compiler stdout"); print("compiler stderr", file=sys.stderr)'])
                    return {'staged': True}
                with patch.object(engine, '_build', side_effect=compile_server):
                    self.assertTrue(engine.build({})['staged'])
                    self.assertTrue(engine.build({})['staged'])
                log = engine.work / 'logs/server-build.log'
                text = log.read_text()
                self.assertIn('compiler stdout', text)
                self.assertIn('compiler stderr', text)
                self.assertIn('Server build completed', text)
                self.assertIn('compiler stdout', log.with_name('server-build.previous.log').read_text())
                engine.run([sys.executable, '-c', 'print("maintenance output")'])
                self.assertNotIn('maintenance output', log.read_text())
                self.assertIn('maintenance output', (engine.work / 'logs/operation.log').read_text())

    def test_failure_restores_normal_task_output_and_names_build_log(self):
        with tempfile.TemporaryDirectory() as temporary:
            engine = Engine(Path(temporary))
            def fail(args):
                engine.run([sys.executable, '-c', 'import sys; print("compile failed"); sys.exit(3)'])
            with patch.object(engine, '_build', side_effect=fail):
                with self.assertRaisesRegex(ValueError, 'server-build.log'): engine.build({})
            self.assertEqual(engine.command_log, 'operation.log')
            self.assertIn('Server build failed', (engine.work / 'logs/server-build.log').read_text())
            engine.run([sys.executable, '-c', 'print("later task")'])
            self.assertIn('later task', (engine.work / 'logs/operation.log').read_text())


if __name__ == '__main__': unittest.main()
