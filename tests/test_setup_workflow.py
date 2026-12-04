"""Check isolation, evidence freshness and durable reviewed work."""
import json
from pathlib import Path
import sys, tempfile, types, unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import setup_workflow as setup

class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.engine=self.make('custom')
    def make(self, profile):
        work=self.root/profile;work.mkdir(exist_ok=True)
        return types.SimpleNamespace(work=work,profile=profile,config={'database_imported':True},
            current_job={},check_cancel=lambda:None,server_running=lambda:False,
            _local_client=lambda required=True:None,dispatch=Mock(),ensure_db=Mock(),
            mysql=Mock(return_value='column\n1\n'),db=types.SimpleNamespace(poll=lambda:None))
    def verified(self, engine=None):
        with patch.object(setup,'_check',side_effect=lambda e,k,a,args:setup._row(k,'verified','checked')):
            return setup.scan(engine or self.engine)
    def rows(self,engine=None):return {r['id']:r for r in setup.status(engine or self.engine)['rows']}
    def put(self,path,text):
        p=self.engine.work/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
    def test_presence_is_not_verification(self):
        self.put('server/bin/world','unverified')
        self.assertEqual(self.rows()['server']['state'],'found')
        self.assertFalse(setup.status(self.engine)['ready'])
    def test_reopen_and_targeted_invalidation(self):
        self.verified();setup.initialize(self.engine)
        self.assertTrue(setup.status(self.engine)['ready'])
        setup.invalidate(self.engine,'import_maps')
        self.assertEqual(self.rows()['maps']['state'],'stale')
        self.assertEqual(self.rows()['server']['state'],'verified')
    def test_restore_epoch_discards_archived_green_results(self):
        self.verified();self.engine.config.update(setup_restore_epoch='new',setup_restored_at=123)
        self.assertFalse(setup.status(self.engine)['ready'])
        self.assertEqual(setup.status(self.engine)['origin'],'restored')
        self.assertEqual(setup.load(self.engine)['rows'],{})
    def test_profiles_never_share_evidence(self):
        self.verified();other=self.make('takp')
        self.assertFalse(setup.status(other)['ready']);self.assertTrue(setup.status(self.engine)['ready'])
    def test_file_change_invalidates_only_dependent_rows(self):
        self.verified();self.put('client/current/eqhost.txt','changed')
        self.assertEqual(self.rows()['connection']['state'],'stale')
        self.assertEqual(self.rows()['maps']['state'],'verified')
    def test_failed_operation_retains_unaffected_results(self):
        self.verified();setup.invalidate(self.engine,'import_maps')
        setup.operation_finished(self.engine,'import_maps',error=ValueError('interrupted'))
        self.assertEqual(self.rows()['maps']['state'],'stale')
        self.assertIn('failed',setup.load(self.engine)['events'][-1]['text'])
        self.assertEqual(self.rows()['database']['state'],'verified')
    def test_missing_database_never_initializes(self):
        self.engine.config['database_imported']=False
        setup.scan(self.engine,{'checks':['database','rules','account','bots'],'allow_database_start':True})
        self.engine.ensure_db.assert_not_called();self.engine.mysql.assert_not_called()
    def test_database_start_never_stops_server_or_creates_seed(self):
        self.engine.db=None;setup._database_ready(self.engine,True)
        self.engine.ensure_db.assert_called_once_with(existing_only=True)
        self.engine.server_running=lambda:True
        with self.assertRaisesRegex(ValueError,'Stop the server'):setup._database_ready(self.engine,True)
    def test_content_fingerprint_detects_change_without_writes(self):
        self.engine.mysql.return_value='Table\tChecksum\ndb.spells_new\t1\ndb.skill_caps\t2\ndb.base_data\t3\ndb.db_str\t4\n'
        first=setup.client_fingerprint(self.engine)
        self.engine.mysql.return_value=self.engine.mysql.return_value.replace('db.db_str\t4','db.db_str\t9')
        self.assertNotEqual(first,setup.client_fingerprint(self.engine))
        self.assertTrue(all(c.args[0].startswith('CHECKSUM TABLE ') for c in self.engine.mysql.call_args_list))
    def test_interrupted_check_not_completed(self):
        value=setup.load(self.engine);value['checking']=True;value['rows']['server']=setup._row('server','verifying','running');setup._save(self.engine,value)
        setup.initialize(self.engine);self.assertEqual(self.rows()['server']['state'],'stale')
    def test_plan_needs_review_and_rejects_changed_files(self):
        p=setup.preview(self.engine,{})
        with self.assertRaises(ValueError):setup.run(self.engine,{'token':p['token']})
        self.put('client/current/eqhost.txt','changed')
        with self.assertRaisesRegex(ValueError,'changed after review'):setup.run(self.engine,{'token':p['token'],'confirmed':True})
        self.engine.dispatch.assert_not_called()
    def test_plan_single_use_with_real_completion(self):
        p=setup.preview(self.engine,{})
        with patch.object(setup,'_check',side_effect=lambda e,k,a,args:setup._row(k,'verified','checked')):
            result=setup.run(self.engine,{'token':p['token'],'confirmed':True})
        self.assertEqual(result['plan']['state'],'complete');self.assertEqual(result['plan']['completed'],1)
        with self.assertRaises(ValueError):setup.run(self.engine,{'token':p['token'],'confirmed':True})
    def test_new_setup_never_replaces_existing_database(self):
        p=setup.preview(self.engine,{'tasks':[{'operation':'import_database','args':{'selection':'db'}}]})
        self.assertEqual([s['operation'] for s in p['steps']],['setup_scan'])
        with self.assertRaises(ValueError):setup.preview(self.engine,{'tasks':[{'operation':'import_database','args':{'replace':True}}]})
    def test_no_arbitrary_mutation_in_plan(self):
        for op in ['sql','restore_database','edit_file','start']:
            with self.assertRaises(ValueError):setup.preview(self.engine,{'tasks':[{'operation':op}]})
    def test_corrupt_ledger_does_not_block_runtime(self):
        self.put(setup.LEDGER,'{');setup.initialize(self.engine)
        self.assertFalse(setup.status(self.engine)['ready'])
    def test_rules_and_accounts_read_only(self):
        names=['Custom:AbsolutePetLimit','Custom:StarvationDeath','Custom:NPCWeaponModelProcs','Custom:BazaarExileUnauthedClients']
        self.engine.mysql.return_value='ruleset_id\trule_name\trule_value\n'+'\n'.join('1\t'+k+'\t'+v for k,v in zip(names,['9','false','false','false']))
        row=setup._check(self.engine,'rules',False,{})
        self.assertEqual(row['state'],'verified');self.assertEqual(row['values'][0][2],'9')
        self.engine.mysql.return_value='count\n2\n'
        self.assertEqual(setup._check(self.engine,'account',False,{})['state'],'verified')
        self.assertTrue(all(c.args[0].startswith('SELECT ') for c in self.engine.mysql.call_args_list))

if __name__=='__main__':unittest.main()
