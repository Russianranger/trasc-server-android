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
    def test_client_marker_cannot_verify_missing_or_truncated_executable(self):
        import client_connection
        from test_client_connection import pe
        self.put('client/current/trasc-client.json',json.dumps({'imported':True,'executable':'eqgame.exe'}))
        for raw in [None,b'MZbroken',pe()[:-40]]:
            if raw is not None:(self.engine.work/'client/current/eqgame.exe').write_bytes(raw)
            result=setup.scan(self.engine,{'checks':['client_files']})
            self.assertNotEqual(next(row for row in result['rows'] if row['id']=='client_files')['state'],'verified')
        (self.engine.work/'client/current/eqgame.exe').write_bytes(pe())
        self.assertEqual(setup._check(self.engine,'client_files',False,{})['state'],'verified')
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
    def test_bot_inspection_checks_binary_adapter_and_storage_without_identity_writes(self):
        import bots, modern_bot_bridge
        shape={'tables':{'bot_data':'InnoDB'},'column_names':{}}
        with patch.object(bots,'_schema',return_value=shape), patch.object(bots,'_instance',side_effect=AssertionError('No identity writes')), patch.object(modern_bot_bridge,'_deployed') as deployed, patch.object(modern_bot_bridge,'_database_schema') as schema, patch.object(bots,'storage_status',return_value={'needed':False,'available':True}):
            self.assertEqual(setup._check(self.engine,'bots',False,{})['state'],'verified')
            deployed.assert_called_once();schema.assert_called_once();self.engine.mysql.assert_not_called()
        with patch.object(bots,'_schema',return_value=shape), patch.object(modern_bot_bridge,'_deployed',side_effect=ValueError('wrong helper')):
            result=setup.scan(self.engine,{'checks':['bots']})
            self.assertNotEqual(next(r for r in result['rows'] if r['id']=='bots')['state'],'verified')
    def test_pause_finishes_current_task_and_resume_skips_it(self):
        p=setup.preview(self.engine,{'tasks':[{'operation':'import_maps','args':{'url':'https://example.test/maps'}}]})
        self.engine.dispatch.side_effect=lambda op,args:setup.pause(self.engine,{})
        result=setup.run(self.engine,{'token':p['token'],'confirmed':True})
        self.assertEqual(result['plan']['state'],'paused');self.assertEqual(result['plan']['completed'],1)
        resumed=setup.preview(self.engine,{'resume':True})
        self.assertEqual([step['operation'] for step in resumed['steps']],['setup_scan'])
        self.assertNotEqual(resumed['token'],p['token'])
    def test_fresh_custom_plan_uses_pinned_package_after_database_import(self):
        import matched_release
        self.engine.config['database_imported']=False
        order=[]
        def dispatch(op,args):
            order.append(op)
            if op=='import_database':self.engine.config['database_imported']=True
        def review(engine,args):
            self.assertTrue(engine.config['database_imported']);order.append('review matched');return {'token':'reviewed','conflicts':[]}
        self.engine.dispatch.side_effect=dispatch
        release={'sha256':'a'*64,'version':'0.7.1-beta'}
        with patch.object(matched_release,'pin',return_value=release),patch.object(matched_release,'preview',side_effect=review),patch.object(matched_release,'apply',side_effect=lambda e,a:order.append('apply matched')),patch.object(setup,'_check',side_effect=lambda e,k,a,args:setup._row(k,'verified','checked')):
            p=setup.preview(self.engine,{'tasks':[{'operation':'import_database','args':{'selection':'seed'}},{'operation':'setup_matched_install'},{'operation':'prepare_client','args':{'resolution':'1280x720'}}]})
            self.assertIn('matched Custom release 0.7.1-beta',p['steps'][1]['label'])
            setup.run(self.engine,{'token':p['token'],'confirmed':True})
        self.assertEqual(order,['import_database','review matched','apply matched','prepare_client'])
    def test_matched_conflict_pauses_without_applying(self):
        import matched_release
        with patch.object(matched_release,'pin',return_value={'sha256':'a'*64,'version':'tested'}),patch.object(matched_release,'preview',return_value={'token':'x','conflicts':['server/quests/local.lua']}),patch.object(matched_release,'apply') as apply:
            p=setup.preview(self.engine,{'tasks':[{'operation':'setup_matched_install'}]})
            with self.assertRaisesRegex(ValueError,'local file conflicts'):setup.run(self.engine,{'token':p['token'],'confirmed':True})
            apply.assert_not_called();self.assertEqual(setup.load(self.engine)['plan']['state'],'interrupted')
    def test_custom_package_cannot_enter_other_profile(self):
        with self.assertRaises(ValueError):setup.preview(self.make('takp'),{'tasks':[{'operation':'setup_matched_install'}]})
    def test_user_gameplay_confirmation_is_separate_and_invalidated(self):
        with self.assertRaises(ValueError):setup.confirm_device(self.engine,{'scope':'world_entry'})
        result=setup.confirm_device(self.engine,{'scope':'world_entry','confirmed':True})
        self.assertFalse(result['ready']);self.assertEqual(result['device_checks']['world_entry']['state'],'user_confirmed')
        self.engine.mysql.assert_not_called()
        setup.invalidate(self.engine,'client_spellbook_apply');self.assertNotIn('device_checks',setup.load(self.engine))
    def test_rules_and_accounts_read_only(self):
        names=['Custom:AbsolutePetLimit','Custom:StarvationDeath','Custom:NPCWeaponModelProcs','Custom:BazaarExileUnauthedClients']
        self.engine.mysql.return_value='ruleset_id\trule_name\trule_value\n'+'\n'.join('1\t'+k+'\t'+v for k,v in zip(names,['9','false','false','false']))
        row=setup._check(self.engine,'rules',False,{})
        self.assertEqual(row['state'],'verified');self.assertEqual(row['values'][0][2],'9')
        self.engine.mysql.return_value='count\n2\n'
        self.assertEqual(setup._check(self.engine,'account',False,{})['state'],'verified')
        self.assertTrue(all(c.args[0].startswith('SELECT ') for c in self.engine.mysql.call_args_list))

if __name__=='__main__':unittest.main()
