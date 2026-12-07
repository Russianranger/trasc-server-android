"""Check isolation, evidence freshness and durable reviewed work."""
import json
import zipfile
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
    def test_mixed_case_windows_export_paths_verify_and_detect_later_changes(self):
        import hashlib
        names=('SkillCaps.txt','BaseData.txt','dbstr_us.txt','spells_us.txt')
        hashes={name:hashlib.sha256(name.encode()).hexdigest() for name in names}
        for name in names:
            self.put('server/export/'+name,name)
            self.put('client/current/'+name.upper(),name)
            self.put('client/current/resources/'+name.lower(),name)
        self.put('logs/client-data-sync.json',json.dumps({'local_client_synced':True,
            'sha256':hashes,'database_fingerprint':'matching'}))
        with patch.object(setup,'client_fingerprint',return_value='matching'):
            setup.scan(self.engine,{'checks':['client_data']})
        self.assertEqual(self.rows()['client_data']['state'],'verified')
        self.put('client/current/resources/skillcaps.txt','changed')
        self.assertEqual(self.rows()['client_data']['state'],'stale')
        setup.scan(self.engine,{'checks':['client_data']})
        self.assertEqual(self.rows()['client_data']['state'],'attention')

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
    def test_interrupted_manual_verification_does_not_reopen_a_completed_plan(self):
        value=setup.load(self.engine)
        value.update(checking=True,plan={'state':'complete','steps':[],'completed':0})
        setup._save(self.engine,value)
        setup.initialize(self.engine)
        self.assertFalse(setup.status(self.engine)['checking'])
        self.assertEqual(setup.status(self.engine)['plan']['state'],'complete')

    def test_plan_needs_review_and_rejects_changed_files(self):
        p=setup.preview(self.engine,{})
        with self.assertRaises(ValueError):setup.run(self.engine,{'token':p['token']})
        self.put('client/current/eqhost.txt','changed')
        with self.assertRaisesRegex(ValueError,'changed after review'):setup.run(self.engine,{'token':p['token'],'confirmed':True})
        self.engine.dispatch.assert_not_called()
        self.assertEqual(setup.status(self.engine)['plan']['state'],'interrupted')
        renewed=setup.preview(self.engine,{'resume':True})
        self.assertNotEqual(renewed['token'],p['token'])
        self.assertEqual(renewed['state'],'reviewed')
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
    def test_traditional_first_login_excluded_from_required_total(self):
        engine=self.make('traditional')
        def checked(e,key,*args):
            return setup._row(key,'optional' if key=='compatibility' else 'verified','ok')
        with patch.object(setup,'_check',side_effect=checked):
            result=setup.scan(engine)
        self.assertTrue(result['ready'])
        self.assertEqual((result['verified'],result['required']),(10,10))
        self.assertEqual(result['first_login'],['Client/server compatibility'])
        setup.invalidate(engine,'client_dll_deploy')
        self.assertFalse(setup.status(engine)['ready'])

    def test_identical_startup_configs_keep_checks_and_real_changes_invalidate(self):
        for name in ('login.json','eqemu_config.json'):
            self.put('server/'+name,'{}')
        self.verified()
        for name in ('login.json','eqemu_config.json'):
            self.put('server/'+name,'{}')
        self.assertTrue(setup.status(self.engine)['ready'])
        self.put('server/eqemu_config.json','{"other":1}')
        self.assertEqual(self.rows()['connection']['state'],'stale')
        with patch.object(setup,'_check',side_effect=lambda e,k,*a:setup._row(k,'verified','ok')) as check:
            setup.operation_finished(self.engine,'start')
        self.assertEqual({call.args[1] for call in check.call_args_list},{'scripts','connection'})
        self.assertTrue(setup.status(self.engine)['ready'])
        self.put('server/login.json','{"account":{}}')
        self.assertEqual(self.rows()['account']['state'],'stale')

    def test_staged_client_checked_before_any_world_changes(self):
        self.put('incoming/game.zip','not a ZIP')
        files=self.engine.work/'incoming/game.zip'
        args={'guided':True,'tasks':[{'operation':'import_client_zip','args':{'file':'game.zip'}}]}
        with self.assertRaisesRegex(ValueError,'readable ZIP'):
            setup.preview(self.engine,args)
        with zipfile.ZipFile(files,'w') as z:
            z.writestr('game/EQGAME.EXE',b'MZ123')
            z.writestr('game/common.eqg',b'data')
        with self.assertRaisesRegex(ValueError,'32-bit Windows'):
            setup.preview(self.engine,args)
        from test_client_connection import pe
        with zipfile.ZipFile(files,'w') as z:
            z.writestr('game/EQGAME.EXE',pe())
            z.writestr('game/common.eqg',b'data')
        plan=setup.preview(self.engine,args)
        self.assertEqual(plan['space']['client_bytes'],len(pe())+4)
        self.assertTrue(files.exists())
        with zipfile.ZipFile(files,'a') as z:z.writestr('game/changed','1')
        with self.assertRaisesRegex(ValueError,'file changed'):
            setup.run(self.engine,{'token':plan['token'],'confirmed':True})
        self.engine.dispatch.assert_not_called()
        with patch('setup_workflow.shutil.disk_usage',return_value=types.SimpleNamespace(free=10)):
            with self.assertRaisesRegex(ValueError,'Insufficient'):
                setup.preview(self.engine,args)

    def test_wrong_client_and_cross_profile_paths_rejected(self):
        self.put('incoming/game.zip','')
        with zipfile.ZipFile(self.engine.work/'incoming/game.zip','w') as z:
            for name in ('eqgame.exe','eqmac.exe','eqgfx_dx8.dll','game.s3d'):
                z.writestr(name,b'MZ')
        with self.assertRaisesRegex(ValueError,'TAKP client'):
            setup._client_preview(self.engine,'game.zip')
        with self.assertRaisesRegex(ValueError,'picker'):
            setup._client_preview(self.engine,'../incoming/game.zip')
        self.engine.dispatch.assert_not_called()

    def test_takp_review_checks_checksum_spell_and_model_files_before_import(self):
        from test_client_connection import pe
        engine=self.make('takp')
        (engine.work/'incoming').mkdir()
        files=engine.work/'incoming/game.zip'
        with zipfile.ZipFile(files,'w') as z:
            z.writestr('game/eqgame.exe',pe())
            for name in ('eqmac.exe','eqmain.dll','eqgfx_dx8.dll','eqstr_en.txt','zone.eqg'):
                z.writestr('game/'+name,b'present')
        with self.assertRaisesRegex(ValueError,'spells_en'):
            setup._client_preview(engine,'game.zip')
        with zipfile.ZipFile(files,'a') as z:z.writestr('game/spells_en.txt',b'export')
        with self.assertRaisesRegex(ValueError,'s3d'):
            setup._client_preview(engine,'game.zip')
        with zipfile.ZipFile(files,'a') as z:z.writestr('game/zone.s3d',b'zone data')
        self.assertGreater(setup._client_preview(engine,'game.zip')['client_bytes'],len(pe()))
        engine.dispatch.assert_not_called()

    def test_traditional_plan_includes_only_missing_components(self):
        engine=self.make('traditional')
        tasks=[{'operation':'import_content','args':{'kind':kind,'url':'https://github.com/owner/'+kind,'replace':False}}
               for kind in ('quests','assets')]
        p=setup.preview(engine,{'tasks':tasks})
        self.assertEqual([v['args'].get('kind') for v in p['steps']],['quests','assets',None])
        (engine.work/'server/quests').mkdir(parents=True)
        p=setup.preview(engine,{'tasks':tasks})
        self.assertEqual([v['args'].get('kind') for v in p['steps']],['assets',None])
        with self.assertRaises(ValueError):setup.preview(engine,{'tasks':tasks+tasks})
        with self.assertRaises(ValueError):setup.preview(self.engine,{'tasks':tasks})

    def test_wrong_database_front_loaded_before_client_import(self):
        self.engine.config['database_imported']=False
        self.engine.database_catalog=lambda:[{'id':'incoming/peq.zip!bundle','kind':'peq_bundle'}]
        task={'operation':'import_database','args':{'selection':'incoming/peq.zip!bundle','replace':False}}
        with self.assertRaisesRegex(ValueError,'Traditional'):
            setup.preview(self.engine,{'guided':True,'tasks':[task]})
        for selection in ('incoming/12345-create_tables_player.sql','incoming/partial.zip!world/create_tables_login.sql'):
            self.engine.database_catalog=lambda:[{'id':selection,'kind':'sql'}]
            task['args']['selection']=selection
            with self.assertRaisesRegex(ValueError,'single PEQ component'):
                setup.preview(self.engine,{'guided':True,'tasks':[task]})
        self.engine.ensure_db.assert_not_called()
        self.engine.dispatch.assert_not_called()

    def test_rules_and_accounts_read_only(self):
        names=['Custom:AbsolutePetLimit','Custom:StarvationDeath','Custom:NPCWeaponModelProcs','Custom:BazaarExileUnauthedClients']
        self.engine.mysql.return_value='ruleset_id\trule_name\trule_value\n'+'\n'.join('1\t'+k+'\t'+v for k,v in zip(names,['9','false','false','false']))
        row=setup._check(self.engine,'rules',False,{})
        self.assertEqual(row['state'],'verified');self.assertEqual(row['values'][0][2],'9')
        self.engine.mysql.return_value='count\n2\n'
        self.assertEqual(setup._check(self.engine,'account',False,{})['state'],'verified')
        self.assertTrue(all(c.args[0].startswith('SELECT ') for c in self.engine.mysql.call_args_list))

if __name__=='__main__':unittest.main()
