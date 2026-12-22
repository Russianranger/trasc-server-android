"""Offline, full source rehearsal. TRASC_TRIPTYCH_ZIP points to a git archive of the reviewed commit."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from tempfile import TemporaryDirectory
import os
import shutil
import unittest
from unittest import mock

from engine import Engine, BINARIES
import client_addons
import offline_build
import setup_workflow
import source_updates as su
import traditional_build
import world_checkpoint as cp
import world_sql
import world_target as target


@unittest.skipUnless(os.environ.get('TRASC_TRIPTYCH_ZIP'), 'needs a local pinned source archive')
class Archive(unittest.TestCase):
    def test_build_install_reuse_and_restore(self):
        with TemporaryDirectory() as tmp:
            w = Path(tmp)
            e = Engine(w)
            e.write_config()
            (w/'database/mysql').mkdir()
            (w/'maps/base').mkdir()
            (w/'server/bin').mkdir()
            (w/'server/bin/world').write_text('old')
            cp.write(w,'client/current/trasc-client.json',{'executable':'eqgame.exe'})
            cp.write(w,'server/bin/build-info.json',{'source':{'commit':target.PREVIOUS}})
            cp.write(w,'sources/current/trasc-source.json',{'commit':target.PREVIOUS})
            (w/'sources/current/Release-NMS-Server').mkdir()
            (w/'sources/current/Release-NMS-Server/CMakeLists.txt').write_text('previous')
            su.remember(e)
            def fetch(repo, ref, archive):
                self.assertEqual((repo, ref), (target.matched_release.TRIPTYCH_REPOSITORY, target.COMMIT))
                try:
                    os.link(os.environ['TRASC_TRIPTYCH_ZIP'], archive)
                except OSError:
                    shutil.copyfile(os.environ['TRASC_TRIPTYCH_ZIP'], archive)
                return dict(repo=repo, ref=ref, commit=ref)
            e.github_download = mock.Mock(side_effect=fetch)
            candidate = target.stage_source(e)
            self.assertTrue(offline_build.known_build_inputs('custom',candidate.source_root()/'Release-NMS-Server'))
            self.assertEqual(len(world_sql.checks(candidate.source_root()/'Release-NMS-Server')), len(world_sql.REPAIRS))
            self.assertEqual(target.stage_source(e)._world_entries,candidate._world_entries)
            e.github_download.assert_called_once()
            plan, actions = target.plan_files(e,candidate)
            self.assertEqual(len(actions),11402)
            self.assertEqual(len(plan['nms']),44)
            self.assertEqual(plan['counts']['opcodes']['installed'],11)
            relative = plan['nms'][0]['file']
            locked = client_addons.target_path(e._local_client(),relative)
            locked.parent.mkdir(parents=True,exist_ok=True)
            locked.write_text('own UI')
            cp.write(w,'client/addon-locks.json',{'format':1, 'locked':[relative]})
            quest = next(d for _,d,_ in actions if d.suffix=='.pl')
            quest.parent.mkdir(parents=True,exist_ok=True)
            quest.write_text('custom quest')
            old = quest.parent/'obsolete.pl'
            old.write_text('obsolete')
            cp.write(w,'logs/matched-release.json',{'installed':{old.relative_to(w).as_posix():su._digest(old)}})
            plan, actions = target.plan_files(e,candidate)
            self.assertEqual(plan['removed'],1)
            self.assertEqual(len(plan['preserved']),2)
            self.assertEqual(plan['nms'][0]['state'],'locked')
            def fake_cmake(engine, argv, timeout):
                if argv[0]=='--build':
                    for name in BINARIES:
                        (Path(argv[1])/name).write_bytes(b'\x7fELF\x02'+b'\0'*13+b'\xb7\0'+name.encode())
            # Synthetic ELF headers exercise launcher staging only. No executable is run.
            with mock.patch.object(su,'custom_runtime_identity',return_value='a'*64), \
                 mock.patch.object(traditional_build,'_cmake',side_effect=fake_cmake) as cmake:
                folder, kind = target.build(e,candidate)
                self.assertEqual(kind,'built')
                self.assertEqual(target.build(e,candidate)[1],'reused')
                self.assertEqual(cmake.call_count,2)
                saved = cp.create(e)
                cp.begin(w,saved,'update')
                target.install(e,candidate,folder,actions,'current')
                self.assertFalse(old.exists())
                self.assertEqual(quest.read_text(),'custom quest')
                self.assertEqual(locked.read_text(),'own UI')
                for f in (w/'server/bin').iterdir():
                    plan['installed'][f.relative_to(w).as_posix()]=su._digest(f)
                active=dict(plan,profile='custom',format=1,source_commit=target.COMMIT,checks={'test':True},
                            database=e.config['database'], database_epoch=e.config.get('bot_database_epoch'))
                cp.write(w,cp.ACTIVE,active)
                cp.validate_binding(e,active)
                cp.verify_files(e,active)
                for key in ('server','scripts','opcodes'):
                    row=setup_workflow._check(e,key,False,{})
                    self.assertEqual(row['state'],'verified',row)
                self.assertTrue(target.ready_build(candidate,w/'server/bin'))
                # SQL evidence remains available after compiler source cleanup.
                shutil.rmtree(w/'sources/current')
                self.assertEqual(len(world_sql.checks(w/'server/.trasc-repairs')),len(world_sql.REPAIRS))
                damaged=w/'server/.trasc-repairs/utils/sql/fork_verify.sql'
                damaged.write_text('SELECT 1;')
                with self.assertRaisesRegex(ValueError,'read-only'):
                    world_sql.checks(w/'server/.trasc-repairs')
                (w/'server/bin/zone').write_text('bad zone')
                self.assertFalse(target.ready_build(candidate,w/'server/bin'))
                cp.replace(w,saved)
                cp.finish(w)
                self.assertEqual((w/'server/bin/world').read_text(),'old')
                self.assertEqual(old.read_text(),'obsolete')
                self.assertEqual(locked.read_text(),'own UI')
            e.github_download.assert_called_once()
