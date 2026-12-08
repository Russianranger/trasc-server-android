// Full launcher page with native/worker boundary fixtures; actual controls and navigation run unchanged.
const {chromium}=require('playwright');
const fs=require('fs'),http=require('http'),path=require('path'),assert=require('assert');
const root=path.resolve('app/src/main/assets/ui');
const server=http.createServer((req,res)=>{const name=req.url==='/'?'index.html':req.url.slice(1);if(!/^[\w.-]+$/.test(name)){res.writeHead(404);return res.end();}try{res.setHeader('Content-Type',name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':'text/html');res.end(fs.readFileSync(path.join(root,name)));}catch{res.writeHead(404);res.end();}});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.fixture={profile:'custom',installed:true,alive:true,ready:true,running:false,client:false,jobs:[],calls:[],setup:{profile:'custom',rows:[],events:[],ready:false}};
   const f=fixture;
   const fresh=location.hash.slice(1);
   if(['custom','traditional','takp'].includes(fresh)){
    Object.assign(f,{profile:fresh,installed:false,alive:false,ready:false,staging:true,setup:{profile:fresh,rows:[],ready:false}});
   }
   const fields=[['server','server'],['database','imports'],['maps','imports'],['scripts','server'],['opcodes','server'],['client_files','imports'],['client_data','client'],['compatibility','client'],['connection','client'],['account','account'],['bots','server'],['rules','server']];
   f.state=()=>({profile:f.profile,source:f.ready?{commit:'old'}:null,source_update:{deployed_revision:'old'},settings:{ip:'127.0.0.1',login_port:5999,repo:'https://github.com/Russianranger/Triptych-Triumvirate',ref:'main',workers:3,jobs:2},processes:{},jobs:f.jobs,client:{imported:f.ready,prepared:f.ready,files:1,bytes:200,spell_test:{state:'off'}},maps_ready:f.ready,database_imported:f.ready,binaries_ready:f.ready,build_ready:false,running:f.running,free_bytes:50e9,setup:f.setup});
   function finish(op,result){const job={id:'job-'+f.jobs.length,operation:op,status:'done',result};f.jobs.push(job);return {id:job.id};}
   window.Trasc={call(id,op,input){setTimeout(()=>{
    const a=JSON.parse(input);f.calls.push({op,a});let result={};
    if(op==='native_state')result={profile:f.profile,installed:f.installed,alive:f.alive,status:'Ready',free_bytes:50e9,setup_profiles:f.staging?{custom:{configured:false},traditional:{configured:false},takp:{configured:false}}:{custom:{configured:true,saved:{...f.setup,rows:Object.fromEntries(f.setup.rows.map(r=>[r.id,r]))}},traditional:{configured:false},takp:{configured:false}}};
    else if(op==='client_native_state')result={profile:f.profile,installed:f.ready||!!f.clientRuntime,directx_installed:f.ready||!!f.helpers,alive:f.client,display_ready:f.client,busy:false,status:'Stopped',launch_options:{}};
    else if(op==='state')result=f.state();
    else if(op==='runtime_install')f.installed=true;
    else if(op==='client_runtime_online')f.clientRuntime=true;
    else if(op==='client_directx_online')f.helpers=true;
    else if(op==='databases')result={candidates:[{id:'incoming/seed.sql.gz',kind:'sql',size:1000}]};
    else if(op==='pick'&&f.staging){
     if(f.wrongFile&&a.guided){f.wrongFile=false;window.nativeReply(id,{ok:false,error:'The five-part PEQ ZIP belongs to Traditional. Choose a full Triptych SQL database.'});return;}
     result={file:a.kind==='client'?'game.zip':'seed.sql.gz',size:1000,client_bytes:a.guided&&a.kind==='client'?3*1024**3:undefined};
    }
    else if(op==='runtime_start')f.alive=true;
    else if(op==='runtime_stop')f.alive=false;
    else if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
    else if(op==='source_update_status')result={profile:f.profile,source_available:f.ready};
    else if(op==='setup_scan'){
     f.setup={profile:f.profile,checked_at:Date.now()/1000,required:12,ready:true,rows:fields.map(([id,group])=>({id,group,label:id,state:'verified',detail:'Verified existing '+id,checked_at:Date.now()/1000})),events:[{at:Date.now()/1000,text:'Existing installation verified'}]};result=finish(op,f.setup);
    }else if(op==='setup_plan')result=finish(op,f.setup.plan={profile:f.profile,token:'review-token',state:'reviewed',completed:0,steps:[{operation:'setup_scan',label:'Verify retained installation'}],message:'Existing database, accounts and rules retained.'});
    else if(op==='setup_run'){f.setup.plan.state='complete';f.setup.plan.completed=1;result=finish(op,{...f.setup,message:'Reviewed work completed and verified.'});}
    else if(op==='pick')result={cancelled:true};
    else if(op==='files'||op==='native_files')result={path:'.',items:[],total:0,offset:0,next_offset:null};
    else if(op==='logs')result={text:'Test log',names:['control.log']};
    else if(op==='log_retention')result={count:5};
    window.nativeReply(id,{ok:true,result});
   },5);}};
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  const idle=()=>page.waitForFunction(()=>activeProfile==='custom'&&lastNative&&lastClientNative&&!polling&&busy===0);
  await idle();await page.evaluate(()=>tab('setup'));
  assert.deepEqual(await page.locator('#setup-step-list>li').evaluateAll(r=>r.map(x=>x.dataset.key)),['imports','runtime','server','client','final']);
  for(const id of ['runtime-close','stop-server','client-stop'])assert((await page.getAttribute('#'+id,'class')).includes('danger'));
  assert.equal(await page.locator('#setup-step-list #client-import').count(),1,'Real client import form is inline');
  assert.equal(await page.locator('#setup-step-list #source-updates-panel').count(),1,'Matched updates remain on setup');
  assert.equal(await page.locator('#setup-step-list #takp-create-account').count(),1);
  assert((await page.textContent('#setup-progress')).includes('0 / 12'),'Presence alone is not verified');
  await page.click('#setup-mode-restore');
  for(const selector of ['.setup-progress-bar','#setup-step-list','#setup-plan-wrap','#setup-tools'])assert(await page.isHidden(selector),'Restore hides '+selector);
  for(const [id,heading,action] of [['session-import','Single Profile Restore','Choose single-profile ZIP'],['session-import-all','All Profile Restore','Choose all-profile ZIP']]){
   const card=page.locator('#setup-restore-panels .card').filter({has:page.locator('#'+id)});
   assert.equal(await card.locator('h3').textContent(),heading);
   assert.equal(await card.locator('button#'+id).textContent(),action);
   assert(await card.locator('button#'+id).isVisible());
  }
  await page.click('#session-import');await idle();assert.equal(await page.evaluate(()=>currentTab),'setup','Cancelled picker remains on setup');
  await page.click('#setup-mode-existing');
  assert(await page.isHidden('#setup-next'),'Existing setup leads with Verify, without a competing review action');
  await page.click('#setup-check');await page.waitForFunction(()=>document.getElementById('setup-progress').textContent.includes('12 / 12'));
  assert.equal(await page.evaluate(()=>fixture.calls.filter(c=>['import_database','takp_create_account','save_gameplay','start','client_start'].includes(c.op)).length),0,'Inspection cannot reset accounts/rules or launch');
  assert.equal(await page.locator('#setup-group-server').getAttribute('data-state'),'verified');
  assert(await page.isVisible('#setup-launch'),'Verified installation offers Play');
  assert(await page.isHidden('#setup-next'));
  await page.click('#setup-mode-new');
  await page.click('#setup-next');await page.waitForFunction(()=>!document.getElementById('setup-apply').disabled);
  assert((await page.textContent('#setup-plan')).includes('Verify retained installation'));
  await page.click('#setup-apply');await page.waitForFunction(()=>document.getElementById('setup-result').textContent.includes('completed and verified'));
  assert.equal(await page.evaluate(()=>fixture.calls.find(c=>c.op==='setup_run').a.token),'review-token');
  await page.evaluate(()=>{document.getElementById('source-ref').value='retained-branch';tab('client');});
  assert.equal(await page.locator('#client #client-import').count(),1,'Original client destination restored on leaving setup');
  await page.evaluate(()=>tab('setup'));assert.equal(await page.inputValue('#source-ref'),'retained-branch');
  await page.evaluate(()=>{const d=document.getElementById('setup-group-server');d.open=true;});await page.waitForTimeout(30);
  await page.evaluate(()=>tab('play'));await page.evaluate(()=>tab('setup'));assert(await page.locator('#setup-group-server').evaluate(n=>n.open),'Panel choice persists');
  await page.evaluate(async()=>{fixture.alive=false;lastState=null;await poll();});
  assert((await page.textContent('#setup-progress')).includes('Saved results'),'Offline snapshot is explicitly historical');
  assert((await page.textContent('#setup-profile-summary')).includes('TAKP World: Not configured'));
  // Responsive page and focus stay intact while status is refreshed.
  await page.setViewportSize({width:640,height:360});await page.evaluate(()=>document.getElementById('setup-group-runtime').open=true);
  await page.screenshot({path:'ui-reports/setup-072-compact.png',fullPage:true});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true,'No horizontal overflow');
  for(const profile of ['custom','traditional','takp']){
   await page.setViewportSize({width:393,height:852});
   await page.goto('http://127.0.0.1:'+server.address().port+'/#'+profile);
   await page.reload();
   await page.waitForFunction(p=>activeProfile===p&&lastNative&&lastClientNative&&!polling&&!busy,profile);
   await page.evaluate(()=>window.openGuidedSetup('existing'));
   assert.match(await page.textContent('#setup-progress'),/No server runtime/);
   assert.equal(await page.isVisible('#setup-next'),false);
   assert.equal(await page.isVisible('#setup-check'),false);
   await page.click('#setup-empty-action');
   assert.equal(await page.isVisible('#guide-client-pick'),true);
   assert.equal(await page.isVisible('#guide-database-pick'),profile!=='takp');
   assert.equal(await page.isDisabled('#setup-next'),true,'Review waits for the required inputs');
   await page.click('#guide-client-pick');
   await page.waitForFunction(()=>!busy&&document.getElementById('guide-space').textContent.includes('3.0 GB'));
   if(profile==='custom'){
    await page.evaluate(()=>fixture.wrongFile=true);
    await page.click('#guide-database-pick');
    await page.waitForFunction(()=>!busy&&!document.getElementById('guide-database-error').hidden);
    assert.match(await page.textContent('#guide-database-error'),/Traditional.*Triptych/);
    assert(await page.isDisabled('#setup-next'),'Rejected PEQ archive cannot unlock review');
   }
   if(profile!=='takp')await page.click('#guide-database-pick');
   assert(await page.isHidden('#guide-database-error'));
   await page.waitForFunction(()=>!busy&&!document.getElementById('setup-next').disabled);
   await page.click('#setup-mode-existing');
   assert(await page.isVisible('.setup-progress-bar #setup-install-runtimes'),'Partial setup offers missing services');
   await page.click('#setup-mode-new');
   assert.equal(await page.evaluate(()=>fixture.calls.filter(c=>['runtime_install','setup_plan','setup_run','import_client_zip','import_database'].includes(c.op)).length),0,'Staging files does not install anything');
   await page.screenshot({path:'ui-reports/setup-files-'+profile+'.png'});
   await page.click('#setup-next');
   await page.waitForFunction(()=>!busy&&!document.getElementById('setup-apply').disabled);
   const order=await page.evaluate(()=>fixture.calls.find(c=>c.op==='setup_plan').a.tasks.map(task=>task.operation+(task.args.kind?'/'+task.args.kind:'')));
   const expected=profile==='takp'?['takp_setup','takp_initialize_database','build','deploy']:profile==='traditional'?
     ['import_database','import_source','import_content/quests','import_content/assets','import_maps','build','deploy']:
     ['import_database','import_maps','setup_matched_install'];
   assert.deepEqual(order,['import_client_zip',...expected,'prepare_client']);
   assert.equal(await page.evaluate(()=>fixture.calls.filter(c=>['setup_run','client_runtime_online','client_directx_online','start'].includes(c.op)).length),0,'Only the server runtime is installed before explicit review');
   await page.click('#setup-apply');
   await page.waitForFunction(()=>!busy&&fixture.calls.some(c=>c.op==='setup_run'));
   assert.deepEqual(await page.evaluate(()=>fixture.calls.filter(c=>['client_runtime_online','client_directx_online','setup_run'].includes(c.op)).map(c=>c.op)),['client_runtime_online','client_directx_online','setup_run']);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'No phone layout overflow for '+profile);
   if(profile==='takp'){
    await page.evaluate(()=>{
     const s=fixture.state();
     s.takp={source_ready:true,quests_ready:true,maps_ready:true,components:{assets:{imported:true},maps:{imported:true},quests:{imported:true}}};
     fixture.setup.rows=['maps','scripts'].map(id=>({id,group:'server',state:'attention',target:'takp-setup',label:id,detail:'Files changed.',checked_at:1}));
     render(s);
     document.getElementById('setup-group-server').open=true;
    });
    for(const [row,component] of [['maps','maps'],['scripts','quests']]){
     await page.click('#setup-fix-'+row);
     assert(await page.isVisible('#setup-step-list #takp-content-kind'),'Repair stays in Setup');
     assert.equal(await page.inputValue('#takp-content-kind'),component);
     assert(!await page.isChecked('#takp-content-replace'),'Review cannot approve replacement');
    }
   }
   if(profile==='traditional'){
    await page.evaluate(()=>{
     fixture.setup.rows=['server','scripts','opcodes','database','maps','client_files','client_data','connection','account','bots','rules','compatibility'].map(id=>({id,group:'client',state:id==='compatibility'?'optional':'verified',label:id,detail:'Checked'}));
     fixture.setup.ready=true;render(fixture.state());
    });
    assert((await page.textContent('#setup-progress')).includes('11 / 11 required checks passed'));
    assert((await page.textContent('#setup-first-login')).includes('first login'));
   }
  }
  assert.deepEqual(errors,[]);
  console.log('Unified setup passed: real inline forms, exact restore names, red stop tiles, fresh checks, reviewed work, retained edits, saved evidence and isolated profiles.');
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
