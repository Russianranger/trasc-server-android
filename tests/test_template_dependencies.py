import hashlib
import json
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import Engine
import offline_build
import offline_sources
import source_updates
import template_dependencies as deps
import template_inputs


class TemplateDependencyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.archive = self.tmp/'library.zip'
        self.zip(self.archive, {'project/include/library.h': b'#define API 1'})
        self.item = dict(id='library', kind='dependency', label='Fork library', filename='library.zip',
                         target='libs/fork', stripRoot='project', sha256=source_updates._digest(self.archive))
        self.engine = self.world('one')
        self.source_files = {'Release-NMS-Server/CMakeLists.txt': 'project(fake)',
                             'Release-NMS-Server/zone/zone.cpp': 'build me'}
        for name in offline_sources.CUSTOM_DEPS:
            self.source_files['Release-NMS-Server/' + name] = 'project(fake)'
        self.source = self.engine.work/'incoming/fork.zip'
        self.zip(self.source, self.source_files)
        self.engine.import_source({'file': self.source.name})
        self.header = self.engine.source_root()/'Release-NMS-Server/libs/fork/include/library.h'
        self.enterContext(patch('urllib.request.urlopen', side_effect=AssertionError('No network')))

    def world(self, name):
        engine = Engine(self.tmp/name, profile='custom', instance='world1')
        file = engine.work/'run/template-requirements.json'
        file.write_text(json.dumps({'files':[self.item]}))
        engine.template_requirements = template_inputs.read(engine, file)
        return engine

    def zip(self, path, contents):
        with zipfile.ZipFile(path, 'w') as z:
            for name, data in contents.items():
                z.writestr(name, data)

    def apply(self):
        return deps.apply(self.engine, self.item, template_inputs.store(self.engine, self.item, self.archive))

    def test_block_missing_input_install_repeat_apply_and_invalidate_after_edit(self):
        with patch.object(self.engine, '_build') as compile_:
            with self.assertRaisesRegex(ValueError, 'Fork library'):
                self.engine.build({})
            compile_.assert_not_called()
        with patch.object(offline_build, '_runtime', return_value='a'*64):
            self.assertEqual(['Fork library'], offline_build.status(self.engine)['missing'])
        self.apply()
        self.assertEqual(b'#define API 1', self.header.read_bytes())
        ledger = source_updates._read(self.engine.work/'sources/managed-source.json')
        self.assertEqual(ledger['entries'], source_updates.inventory(self.engine.source_root()))
        self.apply()
        self.assertTrue(deps.installed(self.engine, self.item))
        self.header.write_text('hand edited')
        self.assertFalse(deps.installed(self.engine, self.item))
        for fn in (lambda:self.engine.deploy({}), lambda:self.engine.dispatch('offline_source_export',{}), self.apply):
            with self.assertRaises(ValueError):
                fn()
        self.assertEqual('hand edited', self.header.read_text())

    def test_prepared_source_reimports_exact_zip_offline_and_rejects_tampering(self):
        self.apply()
        saved = self.engine.work/self.engine.dispatch('offline_source_export',{})['file']
        recipient = self.world('two')
        incoming = recipient.work/'incoming/saved.zip'
        shutil.copyfile(saved, incoming)
        receipt = recipient.import_source({'file':incoming.name})['source']['prepared_source']
        self.assertEqual(2, receipt['format'])
        self.assertEqual(self.archive.read_bytes(), template_inputs.cached(recipient,self.item).read_bytes())
        self.assertTrue(deps.installed(recipient,self.item))
        original = source_updates.inventory(recipient.source_root())
        with zipfile.ZipFile(saved) as z:
            files = {k:z.read(k) for k in z.namelist()}
        key = 'template-dependencies/' + self.item['sha256'] + '.zip'
        self.zip(incoming, dict(files, **{key:b'corrupt'}))
        with self.assertRaisesRegex(ValueError, 'exact dependency'):
            recipient.import_source({'file':incoming.name})
        self.assertEqual(original, source_updates.inventory(recipient.source_root()))
        # The prepared source inventory is advisory. Even recomputing it cannot
        # override the template's independently pinned dependency bytes.
        local_header = 'Release-NMS-Server/libs/fork/include/library.h'
        fake = b'#define API 2'
        changed_entries = dict(original)
        changed_entries[local_header] = dict(bytes=len(fake), sha256=hashlib.sha256(fake).hexdigest(), executable=False)
        manifest = json.loads(files[offline_sources.MANIFEST])
        manifest['tree_sha256'] = source_updates.identity(changed_entries)
        self.zip(incoming, dict(files, **{'source/'+local_header:fake,
                                          offline_sources.MANIFEST:json.dumps(manifest)}))
        with self.assertRaisesRegex(ValueError, 'different files'):
            recipient.import_source({'file':incoming.name})
        self.assertEqual(original, source_updates.inventory(recipient.source_root()))
        recipient.template_requirements = template_inputs.EMPTY
        shutil.copyfile(saved, incoming)
        with self.assertRaisesRegex(ValueError, 'matching'):
            recipient.import_source({'file':incoming.name})
        self.assertEqual(original, source_updates.inventory(recipient.source_root()))

    def test_source_update_keeps_installed_dependency(self):
        ledger = self.engine.work/'sources/managed-source.json'
        pre_install = ledger.read_bytes()
        self.apply()
        # Process loss after the atomic directory move and before receipt save.
        ledger.write_bytes(pre_install)
        self.source_files['Release-NMS-Server/zone/zone.cpp'] = 'new revision'
        self.zip(self.source,self.source_files)
        preview = self.engine.source_update_preview({'file':self.source.name})
        self.engine.source_update_apply({'token':preview['token']})
        self.assertTrue(deps.installed(self.engine,self.item))
        self.assertEqual('new revision',(self.engine.source_root()/'Release-NMS-Server/zone/zone.cpp').read_text())

    def test_bad_wrapper_traversal_and_links_never_modify_live_input(self):
        self.apply()
        original = self.header.read_bytes()
        link = zipfile.ZipInfo('project/alias')
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in ('other/file', 'project/../../outside', link):
            with self.subTest(name=name):
                bad = self.tmp/'bad.zip'
                self.zip(bad,{name:'payload'})
                item = dict(self.item,sha256=source_updates._digest(bad))
                with self.assertRaises(ValueError):
                    deps.apply(self.engine,item,template_inputs.store(self.engine,item,bad))
                self.assertEqual(original,self.header.read_bytes())


if __name__ == '__main__':
    unittest.main()
