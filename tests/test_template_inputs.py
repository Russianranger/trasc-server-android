import contextlib
import hashlib
import gzip
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from engine import Engine
import template_inputs


def zipped(entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        for path, value in entries.items():
            z.writestr(path,value)
    return data.getvalue()


def item(kind, payload, filename=None, **extra):
    return dict(id=kind, kind=kind, filename=filename or kind+'.zip', label=kind.title(),
                sha256=hashlib.sha256(payload).hexdigest(), **extra)


class TestTemplateInputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def engine(self, files=(), builds=(), family='traditional', slot='world1'):
        folder = self.root / slot
        path = folder/'run/template-requirements.json'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({'files':list(files),'client_builds':list(builds)}))
        return Engine(folder, family, slot, template_requirements=path)

    def import_file(self, e, f, value):
        (e.work/'incoming/picked.zip').write_bytes(value)
        return e.dispatch('template_input_import',dict(id=f['id'],file='picked.zip'))['inputs'][0]

    def test_maps_are_only_applied_after_confirmation_and_preserve_old_data(self):
        data = zipped({'maps/base/pok.map':'new'})
        f = item('maps',data)
        e = self.engine([f])
        old = e.work/'maps/base/previous.map'
        old.parent.mkdir()
        old.write_text('existing')
        row = self.import_file(e,f,data)
        self.assertEqual(row['state'],'available')
        self.assertTrue(row['replace_required'])
        self.assertTrue(old.exists())
        for args in ({}, {'confirm':True}):
            with self.assertRaisesRegex(ValueError,'[Cc]onfirm'):
                e.dispatch('template_input_apply',dict(id='maps',**args))
        result = e.dispatch('template_input_apply',dict(id='maps', confirm=True,replace=True))
        self.assertEqual(result['inputs'][0]['state'],'applied')
        self.assertEqual((e.work/'maps/base/pok.map').read_text(),'new')
        self.assertTrue(list((e.work/'backups/maps-before-import').glob('*/base/previous.map')))
        self.assertEqual(self.engine([f]).dispatch('template_inputs_status',{})['inputs'][0]['state'],'applied')
        self.assertEqual(self.engine([f],slot='world2').dispatch('template_inputs_status',{})['inputs'][0]['state'],'missing')

    def test_checksum_failure_keeps_verified_archive_and_cancel_is_atomic(self):
        data = b'original'
        f = item('database',data,'world.sql')
        e = self.engine([f])
        self.import_file(e,f,data)
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            self.import_file(e,f,b'invalid')
        self.assertEqual(template_inputs.cached(e,f).read_bytes(),data)
        with patch.object(e,'check_cancel',side_effect=InterruptedError('cancelled')),self.assertRaises(InterruptedError):
            self.import_file(e,f,data)
        self.assertEqual(template_inputs.cached(e,f).read_bytes(),data)
        self.assertEqual(list(template_inputs.cached(e,f).parent.glob('.receive-*')),[])

    def test_database_choice_is_bound_to_verified_archive_and_stale_replacement_prevented(self):
        data = zipped({'db/one.sql':'select 1;','db/two.sql':'select 2;'})
        f = item('database',data)
        e = self.engine([f])
        row = self.import_file(e,f,data)
        ids = [c['id'] for c in row['database_choices']]
        self.assertEqual(len(ids),2)
        with patch.object(e,'import_database') as apply:
            for choice in ({}, {'selection':'incoming/picked.zip!db/one.sql'}):
                with self.assertRaisesRegex(ValueError,'Select a database'):
                    e.dispatch('template_input_apply',dict(id='database',confirm=True,**choice))
            e.config['database_imported'] = True
            with self.assertRaisesRegex(ValueError,'replacement confirmation'):
                e.dispatch('template_input_apply',dict(id='database',confirm=True,selection=ids[0]))
            apply.assert_not_called()
            e.dispatch('template_input_apply',dict(id='database',confirm=True,replace=True,selection=ids[0]))
            self.assertEqual(apply.call_args.args[0]['selection'],ids[0])

    def test_pinned_peq_bundle_and_compressed_database_keep_the_original_format(self):
        import peq_database
        parts = {name:b'SELECT 1;' for name in peq_database.PARTS}
        parts['create_all_tables.sql'] = ''.join('SOURCE ' + name + ';\n' for name in peq_database.PARTS)
        fixtures = [(zipped(parts),'peq.zip','peq_bundle'),(gzip.compress(b'SELECT 42;'),'archive.sql.gz','sql')]
        for data, filename, kind in fixtures:
            f = item('database',data,filename)
            e = self.engine([f])
            choices = self.import_file(e,f,data)['database_choices']
            self.assertEqual(len(choices),1)
            selected = choices[0]['id']
            candidate = next(c for c in e.database_catalog() if c['id'] == selected)
            self.assertEqual(candidate['kind'],kind)
            if kind == 'sql':
                with e.database_stream(selected) as inp:
                    self.assertEqual(inp.read(),b'SELECT 42;')
            else:
                self.assertEqual(len(candidate['selections']),5)

    def test_native_pick_is_verified_promoted_in_place_and_cleared_on_failure(self):
        data = b'input'
        f = item('database',data,'world.sql')
        e = self.engine([f])
        incoming = e.work/'incoming/.trasc-template-123456.part'
        for valid in (True,False):
            incoming.write_bytes(data if valid else b'wrong')
            inode = incoming.stat().st_ino
            args = {'id':f['id'],'file':incoming.name}
            if valid:
                e.dispatch('template_input_import',args)
                self.assertEqual(template_inputs.cached(e,f).stat().st_ino,inode)
            else:
                with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
                    e.dispatch('template_input_import',args)
                self.assertEqual(template_inputs.cached(e,f).read_bytes(),data)
            self.assertFalse(incoming.exists())

    def test_custom_quests_install_through_transaction_and_guard_stock_guided_plan(self):
        data = zipped({'quests/qeynos/quest.pl':'sub EVENT_SAY {}'})
        f = item('quests',data)
        e = self.engine([f],family='custom')
        import matched_release
        e.config['ref'] = matched_release.pin()['source_commit']
        self.assertFalse(matched_release.eligible(e))
        self.import_file(e,f,data)
        row = e.dispatch('template_input_apply',dict(id='quests',confirm=True))['inputs'][0]
        self.assertEqual(row['state'],'applied')
        self.assertTrue((e.work/'server/quests/qeynos/quest.pl').is_file())
        with self.assertRaisesRegex(ValueError,'Template requirements'):
            template_inputs.guard_setup(e,'setup_matched_install',{})

    def test_client_fingerprint_rechecks_changed_binary_without_blocking_world_files(self):
        from test_client_identity import windows
        from client_identity import inspect
        binary = windows(b'Example client',machine=0x14c)
        data = zipped({'maps/base/qeynos.map':'map'})
        f = item('maps',data)
        e = self.engine([f],[{'label':'RoF2', 'sha256':hashlib.sha256(binary).hexdigest()}])
        (e.work/'incoming/client.zip').write_bytes(zipped({'Example/EqGame.exe':binary}))
        e.dispatch('import_client_zip',{'file':'client.zip'})
        with patch('client_identity.inspect', wraps=inspect) as check:
            for _ in range(2):
                self.assertEqual(e.dispatch('template_inputs_status',{})['client']['state'],'matched')
            check.assert_called_once()
            (e.work/'client/current/EqGame.exe').write_bytes(binary+b'changed')
            self.assertEqual(e.dispatch('template_inputs_status',{})['client']['state'],'mismatch')
            self.assertEqual(check.call_count,2)
        (e.work/'client/current/trasc-client.json').write_text('malformed')
        results = e.dispatch('template_inputs_status',{})
        self.assertEqual(results['client']['state'],'unknown')
        self.assertEqual(results['inputs'][0]['state'],'missing')
        self.assertEqual(self.import_file(e,f,data)['state'],'available')

    def test_downloader_cache_reuse_and_redirect_dns_scope(self):
        data = zipped({'maps/base/test.map':'x'})
        f = item('maps',data,url='https://example.com/pinned.zip')
        e = self.engine([f])
        class Response(io.BytesIO):
            def getheader(self,name): return str(len(data))
        with patch.object(template_inputs,'_response',side_effect=lambda url:contextlib.closing(Response(data))) as fetch:
            for attempt in range(2):
                self.assertEqual(e.dispatch('template_input_download',{'id':'maps'})['inputs'][0]['state'],'available')
            fetch.assert_called_once()
        for private in ('127.0.0.1','10.0.0.1','169.254.169.254','::1','ff02::1'):
            family = socket.AF_INET6 if ':' in private else socket.AF_INET
            with patch('socket.getaddrinfo',return_value=[(family,1,6,'',(private,443))]),self.assertRaisesRegex(ValueError,'public network'):
                with template_inputs._response('https://example.com/download'):
                    self.fail('Private route reached')

    def test_immutable_schema_and_client_claims(self):
        for kwargs in ({'files':[item('assets',b'x')], 'family':'custom'},
                       {'files':[item('database',b'x')], 'family':'takp'},
                       {'files':[item('maps',b'x',url='https://user:secret@example.com/a')]},
                       {'files':[item('dependency',b'x',target='submodules/websocketpp/foo')]},
                       {'files':[item('maps',b'x','../other.zip')]}):
            with self.assertRaises(ValueError):
                self.engine(**kwargs)
        fingerprint = '1'*64
        e = self.engine(builds=[{'label':'Verified client', 'sha256':fingerprint}])
        self.assertEqual(e.dispatch('template_inputs_status',{})['client']['state'],'missing')
        for digest,expected in ((fingerprint,'matched'),('2'*64,'mismatch')):
            with patch('client_identity.inspect', return_value={'fingerprint':digest}):
                self.assertEqual(e.dispatch('template_inputs_status',{})['client']['state'],expected)
        v1 = Engine(self.root/'old','custom')
        self.assertEqual(v1.dispatch('template_inputs_status',{})['inputs'], [])
        with self.assertRaisesRegex(ValueError,'Choose a file declared'):
            v1.dispatch('template_input_download',dict(id='maps',url='https://example.com/anything'))
