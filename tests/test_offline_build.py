"""Offline readiness and real compiler subprocess policy at launcher entry points."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import Engine
import offline_build as offline
import offline_sources
import matched_release
import source_updates


class OfflineBuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.engine = Engine(Path(temp.name) / 'world', profile='custom', instance='world1')
        self.source = self.engine.work / 'sources/current'
        self.source.mkdir()
        self.server = self.source / 'Release-NMS-Server'
        self.server.mkdir()
        (self.server / 'CMakeLists.txt').write_text('project(test)')
        (self.source / 'trasc-source.json').write_text(json.dumps({'type': 'archive', 'archive_sha256': 'a'*64}))
        self.runtime = patch.object(offline, '_runtime', return_value='a'*64)
        self.runtime.start()
        self.addCleanup(self.runtime.stop)

    def prerequisites(self):
        for name in ('libs/luabind/CMakeLists.txt', 'submodules/fmt/CMakeLists.txt', 'submodules/libuv/CMakeLists.txt'):
            dest = self.server / name
            dest.parent.mkdir(parents=True)
            dest.write_text('project(test)')

    def state(self):
        return self.engine.dispatch('offline_build_status', {})

    def test_readiness_requires_local_files_or_cold_evidence(self):
        self.assertIn('submodules/libuv/CMakeLists.txt', self.state()['missing'])
        self.prerequisites()
        initial = self.state()
        self.assertEqual('unverified', initial['status'])
        self.assertTrue(initial['can_build'])
        self.assertFalse(initial['ready'])
        info = self.engine.work / 'server/bin.staged/build-info.json'
        info.parent.mkdir()
        info.write_text(json.dumps({'source_tree_sha256': source_updates.source_identity_cached(self.engine),
                                    'runtime_identity': 'a'*64}))
        offline.record_cold_build(self.engine)
        self.assertTrue(self.state()['ready'])
        (self.server / 'CMakeLists.txt').write_text('project(second)')
        self.assertFalse(self.state()['ready'])

    def test_import_provenance_does_not_qualify_missing_or_unverified_inputs(self):
        (self.source / 'trasc-source.json').write_text(json.dumps({'type': 'github', 'commit': '8dd1cd0cf4ac092cc746348fa0d51a34808b43e7'}))
        self.assertEqual('dependency_missing', self.state()['status'])
        self.prerequisites()
        self.assertEqual('unverified', self.state()['status'])

    def test_stock_vendor_diagnostics_allow_other_fork_layouts(self):
        self.prerequisites()
        marker = {'repo': matched_release.TRIPTYCH_REPOSITORY, 'commit': matched_release.pin()['source_commit']}
        file = self.server / 'CMakeLists.txt'
        with patch.object(offline_sources, 'CUSTOM_CMAKE_SHA', source_updates._digest(file)), \
             patch.object(offline_sources, 'SYSTEM_INCLUDE', self.source / 'include'):
            missing = offline_sources.custom_missing(self.source, marker)
            self.assertIn('submodules/websocketpp/websocketpp/server.hpp', missing)
            self.assertIn('submodules/cereal/include/cereal/cereal.hpp', missing)
            self.assertIn('submodules/glm/glm/glm.hpp', missing)
            self.assertEqual(['submodules/recastnavigation/CMakeLists.txt'],
                             offline_sources.custom_missing(self.source, dict(marker, repo='https://github.com/another/Server')))
            file.write_text('project(layout-with-system-libs)')
            self.assertEqual([], offline_sources.custom_missing(self.source, marker))

    def test_clean_verification_failure_leaves_existing_cache_and_stages(self):
        old = self.engine.work / 'builds/current'
        old.mkdir()
        (old / 'CMakeCache.txt').write_text('adopted normal compiler cache')
        staged = self.engine.work / 'server/bin.staged'
        staged.mkdir()
        (staged / 'world').write_text('last successful stage')
        def fail(_args):
            transient = self.engine._offline_verify_root
            self.assertTrue(transient.is_dir())
            self.assertFalse(list(transient.iterdir()))
            (transient / 'partial.o').write_text('interrupted')
            raise ValueError('compile failed')
        with patch.object(self.engine, 'build', side_effect=fail):
            with self.assertRaisesRegex(ValueError, 'compile failed'):
                self.engine.dispatch('offline_verify_build', {})
        self.assertEqual([old], list((self.engine.work / 'builds').iterdir()))
        self.assertEqual('last successful stage', (staged / 'world').read_text())
        self.assertFalse(hasattr(self.engine, '_offline_verify_root'))

    def test_guard_survives_exec_and_denies_network_only_inside_command(self):
        guard = Path(offline.__file__).with_name('offline_exec.py')
        command = [sys.executable, '-I', str(guard), sys.executable, '-c',
                   'import errno,socket,subprocess,sys\n'
                   'assert subprocess.run([sys.executable,"-c","import socket; socket.socket()"],capture_output=True).returncode != 0\n'
                   'try: socket.socket(socket.AF_INET6,socket.SOCK_STREAM)\n'
                   'except OSError as exc: assert exc.errno == errno.EPERM\n'
                   'else: sys.exit(2)\n'
                   'print("offline compile helper ran")']
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('offline compile helper ran', result.stdout)

    def test_cmake_configure_and_build_both_use_guard(self):
        from traditional_build import _cmake
        cache = self.engine.work / 'builds/verify'
        cache.mkdir()
        with patch.object(self.engine, 'run') as run:
            _cmake(self.engine, ['-S', str(self.server), '-B', str(cache)], 10)
            _cmake(self.engine, ['--build', str(cache)], 10)
        configure, compile_ = [call.args[0] for call in run.call_args_list]
        self.assertTrue(self.engine._offline_cold_source)
        for args in (configure, compile_):
            self.assertEqual('offline_exec.py', Path(args[2]).name)
        self.assertIn('-DFETCHCONTENT_FULLY_DISCONNECTED=ON', configure)
        self.assertNotIn('-DFETCHCONTENT_FULLY_DISCONNECTED=ON', compile_)


if __name__ == '__main__':
    unittest.main()
