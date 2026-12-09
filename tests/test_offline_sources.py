"""Exercise on-device import and export entry points with the network disabled."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import Engine
import offline_sources as sources
import source_updates as updates
import traditional_build as recipe


class OfflineSourceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.e = Engine(self.tmp / 'original', 'traditional')
        self.core = {'CMakeLists.txt': b'project(fake)', 'zone/zone.cpp': b'original'}
        tree = {'websocketpp/server.hpp': b'server', 'websocketpp/config/core.hpp': b'core'}
        self.dep = tree
        info = {k:{'bytes': len(v), 'sha256':hashlib.sha256(v).hexdigest()} for k, v in tree.items()}
        self.enterContext(patch.multiple(recipe, SOURCE_HASHES={'CMakeLists.txt': hashlib.sha256(self.core['CMakeLists.txt']).hexdigest()},
                                         WEBSOCKET_TREE_SHA256=recipe._tree_sha(info),
                                         WEBSOCKET_FILES=len(info), WEBSOCKET_BYTES=sum(len(v) for v in tree.values())))
        self.wrapper = 'websocketpp-' + recipe.WEBSOCKET_REVISION
        # These tests should never implicitly contact an origin.
        self.enterContext(patch('urllib.request.urlopen', side_effect=AssertionError('Unexpected network')))

    def zipped(self, path, files):
        with zipfile.ZipFile(path,'w') as output:
            for k,v in files.items():
                output.writestr(k, v)
        return path

    def dep_archive(self, target, tar=True, bad=False):
        files = {self.wrapper + '/' + k: (b'invalid' if bad else v) for k, v in self.dep.items()}
        if not tar:
            return self.zipped(target, files)
        with tarfile.open(target, 'w:gz') as archive:
            for name, data in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))

    def pull(self, url, ref, target):
        self.zipped(target, self.core)
        return {'repo':recipe.REPOSITORY,'commit':recipe.REVISION,'ref':ref}

    def test_online_source_pull_embeds_pinned_lib_and_offline_zip_round_trip(self):
        with patch.object(self.e,'github_download',side_effect=self.pull), patch.object(recipe,'_fetch_websocket',side_effect=lambda e, archive:self.dep_archive(archive)) as fetch:
            self.e.import_source({'url':recipe.REPOSITORY,'ref':recipe.REVISION})
        fetch.assert_called_once()
        installed = self.e.source_root()
        self.assertTrue((installed / 'submodules/websocketpp/websocketpp/server.hpp').is_file())
        # Ordinary executable permissions also survive the prepared bundle.
        (installed / 'zone/zone.cpp').chmod(0o755)
        saved=self.e.dispatch('offline_source_export', {})
        fresh=Engine(self.tmp/'other','traditional','world1','rof2')
        shutil.copyfile(self.e.work/saved['file'],fresh.work/'incoming/offline.zip')
        imported=fresh.import_source({'file':'offline.zip'})['source']
        self.assertEqual(imported['type'],'archive')
        self.assertNotIn('repo',imported)
        self.assertEqual(imported['prepared_source']['commit'],recipe.REVISION)
        self.assertEqual(updates.inventory(installed),updates.inventory(fresh.source_root()))
        self.assertEqual(saved['tree_sha256'],imported['prepared_source']['tree_sha256'])
        with self.assertRaisesRegex(ValueError,'template'):
            Engine(self.tmp/'custom').import_source({'file': self._copy_bundle(self.e.work/saved['file'], self.tmp/'custom')})

    def _copy_bundle(self, bundle, world):
        shutil.copyfile(bundle,world/'incoming/selected.zip')
        return 'selected.zip'

    def test_partial_archive_can_be_prepared_locally_and_wrong_pin_keeps_working_copy(self):
        self.zipped(self.e.work/'incoming/initial.zip', self.core)
        self.e.import_source({'file':'initial.zip'})
        marker=(self.e.work/'sources/managed-source.json').read_bytes()
        with self.assertRaisesRegex(ValueError,'websocketpp'):
            self.e.dispatch('offline_source_export',{})
        archive=self.e.work/'incoming/dep.zip'
        self.dep_archive(archive, tar=False)
        result=self.e.dispatch('offline_source_dependency',{'file':archive.name})
        self.assertEqual(result['revision'],recipe.WEBSOCKET_REVISION)
        for tar in (False,True):
            with self.subTest(tar=tar):
                self.dep_archive(archive,tar,bad=True)
                with self.assertRaises(ValueError):
                    self.e.dispatch('offline_source_dependency',{'file':archive.name})
                self.assertEqual(recipe.WEBSOCKET_FILES,len(sources.websocket_tree(self.e,self.e.source_root())[1]))
        old=self.e.dispatch('offline_source_export',{})
        self.assertEqual(marker,(self.e.work/'sources/managed-source.json').read_bytes())
        self.assertTrue((self.e.work/old['file']).is_file())
        self.zipped(self.e.work/'incoming/next.zip',dict(self.core,**{'zone/zone.cpp':b'next'}))
        preview=self.e.source_update_preview({'file':'next.zip'})
        self.e.source_update_apply({'token':preview['token']})
        self.assertTrue((self.e.source_root() / 'submodules/websocketpp/websocketpp/server.hpp').is_file())

    def test_bad_source_download_or_wrong_dependency_never_replaces_previous(self):
        complete=dict(self.core)
        complete.update({'submodules/websocketpp/'+k:v for k,v in self.dep.items()})
        self.zipped(self.e.work/'incoming/original.zip',complete)
        self.e.import_source({'file':'original.zip'})
        before=updates.inventory(self.e.source_root())
        for name in ('junk/ignored','submodules/websocketpp/websocketpp/server.hpp'):
            with self.subTest(name=name):
                invalid=dict(self.core)
                invalid[name]=b'unexpected'
                if name.startswith('junk'):
                    invalid['CMakeLists.txt']=b'different build recipe'
                self.zipped(self.e.work/'incoming/new.zip',invalid)
                with self.assertRaises(ValueError):
                    self.e.import_source({'file':'new.zip'})
                self.assertEqual(before,updates.inventory(self.e.source_root()))

    def test_prepared_zip_with_tampered_input_is_refused_before_activation(self):
        complete={**self.core,**{'submodules/websocketpp/'+k:v for k,v in self.dep.items()}}
        self.zipped(self.e.work/'incoming/original.zip',complete)
        self.e.import_source({'file':'original.zip'})
        saved=self.e.dispatch('offline_source_export',{})['file']
        with zipfile.ZipFile(self.e.work/saved) as archive:
            packed={name:archive.read(name) for name in archive.namelist()}
        packed['source/zone/zone.cpp']=b'different code'
        self.zipped(self.e.work/'incoming/tampered.zip',packed)
        with self.assertRaisesRegex(ValueError,'exported inventory'):
            self.e.import_source({'file':'tampered.zip'})
        self.assertEqual((self.e.source_root()/'zone/zone.cpp').read_bytes(),self.core['zone/zone.cpp'])

    def test_process_death_recovers_original_source_and_managed_receipt(self):
        self.zipped(self.e.work/'incoming/original.zip',self.core)
        self.e.import_source({'file':'original.zip'})
        ledger=self.e.work/'sources/managed-source.json'
        old=json.loads(ledger.read_text())
        journal=ledger.parent/'.import-transaction'
        journal.mkdir()
        updates._atomic(journal/'plan.json',{'family':'traditional','phase':'applying','had_current':True,'had_ledger':True})
        shutil.copyfile(ledger,journal/'old-ledger.json')
        os.replace(self.e.source_root(),journal/'old-current')
        (ledger.parent/'current').mkdir()
        (ledger.parent/'current/new-source').write_text('incomplete')
        updates._atomic(ledger,{'interrupted':True})
        reloaded=Engine(self.e.work,'traditional')
        self.assertEqual(old,json.loads(ledger.read_text()))
        self.assertEqual(self.core['zone/zone.cpp'],(reloaded.source_root()/'zone/zone.cpp').read_bytes())
        self.assertFalse(journal.exists())

if __name__ == '__main__':
    unittest.main()
