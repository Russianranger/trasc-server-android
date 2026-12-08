// Exercise real Play/Setup, controller and native-launch handlers with only Android's bridge stubbed.
const { chromium } = require('playwright');
const { pathToFileURL } = require('url');
const assert = require('node:assert/strict');
const url = pathToFileURL('app/src/main/assets/ui/index.html').href;

async function pageFor(browser,profile,alive=true){
 const errors=[];
 const page=await browser.newPage({viewport:{width:393,height:852}});
 page.setDefaultTimeout(10000);
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(({profile,alive})=>{
  const f=window.fixture={profile,alive,client:false,running:false,allowStart:true,failStart:false,missingZone:false,cancel:false,failCheck:false,helpers:true,jobs:[],calls:[]};
  const rows=['server','database','maps','scripts','opcodes','client_files','client_data','compatibility','connection','account','bots','rules'].map(id=>({
   id,label:id,group:({database:'imports',maps:'imports',client_files:'imports',client_data:'client',compatibility:'client',connection:'client',account:'account'})[id]||'server',
   state:profile==='traditional'&&id==='compatibility'?'optional':'verified',detail:'Profile-local check',target:'client-prepare'}));
  f.setup={profile,ready:true,rows,verified:profile==='traditional'?11:12,required:profile==='traditional'?11:12,checked_at:100,events:[]};
  const state=()=>({
   profile:f.profile,running:f.running,source:{commit:'fixture'},source_update:{deployed_revision:'fixture'},
   settings:{ip:'127.0.0.1',login_port:profile==='takp'?6000:5999,repo:'local',ref:'main',workers:1,jobs:1},
   processes:f.running?Object.fromEntries(['world','loginserver','eqlaunch'].map(k=>[k,{running:k!=='eqlaunch'||!f.missingZone,pid:71}])):{},
   jobs:f.jobs,client:{imported:true,prepared:true,files:1,bytes:200,spell_test:{state:'off'}},maps_ready:true,database_imported:true,
   binaries_ready:true,build_ready:false,free_bytes:50e9,setup:f.setup,
   ...(['traditional','takp'].includes(profile)?{[profile]:{build:{deployed_valid:true},deployment:{start_allowed:f.allowStart&&!f.running,deployed_valid:true,message:'Deployment check failed.'},components:{},source_ready:true,quests_ready:true,maps_ready:true,database_ready:true,bot_schema_ready:true,local_accounts:1}}:{})
  });
  function job(op,failed=false){
   const id='task-'+f.jobs.length;
   f.jobs.push({id,operation:op,status:failed?'error':'done',result:op==='setup_scan'?f.setup:{},error:failed?'World startup failed':undefined});return {id};
  }
  window.Trasc={call(id,op,input){setTimeout(()=>{
   const args=JSON.parse(input);f.calls.push({op,args});let result={};
   if(op==='native_state')result={profile:f.profile,installed:true,alive:f.alive,status:'Ready',free_bytes:50e9,setup_profiles:{[profile]:{configured:true,saved:{...f.setup,rows:Object.fromEntries(rows.map(r=>[r.id,r]))}}}};
   if(op==='client_native_state')result={profile:f.profile,installed:true,directx_installed:f.helpers,alive:f.client,display_ready:f.client,busy:false,status:'Stopped',launch:{mode:f.mode||'client'},launch_options:{audio:true}};
   if(op==='state')result=state();
   if(op==='runtime_start'){f.alive=true;f.setup.checking=false;}
   if(op==='setup_scan'){
    f.setup.ready=!f.failCheck;
    rows[6].state=f.failCheck?'attention':'verified';rows[6].detail=f.failCheck?'Client data needs repair':'Files match';
    result=job(op);
   }
   if(op==='start'){f.running=!f.failStart;result=job(op,f.failStart);}
   if(op==='client_start'){f.client=!f.cancel;result={cancelled:f.cancel,message:f.cancel?'Declined optional compatibility warning.':''};}
   if(op==='client_view'&&f.failView){window.nativeReply(id,{ok:false,error:'Display connection lost'});return;}
   if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
   if(op==='logs')result={profile:f.profile,text:'Test log',entries:[]};
   if(op==='log_retention')result={count:5};
   window.nativeReply(id,{ok:true,result});
  },2)}};
 },{profile,alive});
 await page.goto(url);
 await page.waitForFunction(()=>lastNative&&lastClientNative&&!busy&&!polling&&activeProfile);
 await page.evaluate(()=>tab('play'));
 const calls=()=>page.evaluate(()=>fixture.calls.filter(c=>['runtime_start','setup_scan','start','client_start','client_view','import_database','stop','runtime_stop'].includes(c.op)).map(c=>c.op));
 const click=async()=>{await page.click('#play-primary');await page.waitForFunction(()=>!busy&&!polling&&window.guidedPlayDecision().kind!=='working');};
 const done=async()=>{assert.deepEqual(errors,[]);assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.close();};
 return {page,calls,click,done};
}

(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  for(const p of ['custom','traditional','takp']){
   const {page,calls,click,done}=await pageFor(browser,p,false);
   for(const [width,height] of [[393,852],[640,360],[1280,720]]){
    await page.setViewportSize({width,height});
    const pos=await page.locator('#play-primary').boundingBox();
    assert(pos&&pos.y+pos.height<=height&&pos.y>=0,p+' Play button must be visible before scrolling at '+width);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   }
   assert.match(await page.textContent('#play-sync-summary'),/Saved results/);
   assert.match(await page.textContent('#play-primary'),/Verify & play/);
   // A double press during the initial async verification must never produce a second start.
   await page.evaluate(()=>{const b=document.getElementById('play-primary');b.click();b.click();});
   await page.waitForFunction(()=>fixture.client&&!busy&&!polling);
   assert.deepEqual(await calls(),['runtime_start','setup_scan','start','client_start','client_view']);
   assert.equal(await page.evaluate(()=>fixture.calls.find(c=>c.op==='client_start').args.__profile),p);
   assert.equal(await page.evaluate(()=>fixture.calls.find(c=>c.op==='client_start').args.mode),'client');
   assert.equal(await page.evaluate(()=>fixture.calls.find(c=>c.op==='client_start').args.native_dinput8),p==='custom','Keep the per-profile client adapter');
   assert.equal(await page.evaluate(()=>fixture.calls.find(c=>c.op==='client_start').args.audio),true,'Keep saved client options');
   if(p==='traditional')assert.match(await page.textContent('#play-sync-summary'),/11 of 11/);
   assert.equal(await page.textContent('#play-primary'),'Return to game');
   await click();assert.deepEqual((await calls()).slice(-2),['client_view','client_view']);
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'custom',false);
   await page.evaluate(()=>{fixture.failCheck=true;});
   await click();assert.deepEqual(await calls(),['runtime_start','setup_scan']);
   assert.equal(await page.evaluate(()=>currentTab),'setup');
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'custom');
   await page.evaluate(async()=>{fixture.setup.rows=[];fixture.setup.ready=false;fixture.setup.verified=0;await poll()});
   await page.waitForFunction(()=>window.guidedPlayDecision().kind==='verify');
   await click();assert.deepEqual(await calls(),['setup_scan'],'Checking unverified files does not launch the game');
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'custom');
   await page.evaluate(async()=>{fixture.helpers=false;await poll();});
   await page.waitForFunction(()=>window.guidedPlayDecision().kind==='setup');
   await click();assert.deepEqual(await calls(),[],'Missing native dependencies block even fully checked world data');
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'custom');
   await page.evaluate(async()=>{
    const s=fixture.setup;s.ready=false;s.verified=10;
    Object.assign(s.rows[1],{state:'found',checked_at:100,detail:'Check the migration history.'});await poll();
   });
   await page.waitForFunction(()=>window.guidedPlayDecision().row==='database');
   await click();assert.deepEqual(await calls(),[],'An inconclusive check leads to the relevant fix without a verification loop');
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'custom',false);
   // A saved scan flag cannot mean a job is still running after Android killed the runtime.
   await page.evaluate(async()=>{fixture.setup.checking=true;fixture.setup.rows[6].state='verifying';await poll();});
   await page.waitForFunction(()=>window.guidedPlayDecision().kind==='verify');
   assert(!await page.isDisabled('#play-primary'));
   await click();assert.deepEqual(await calls(),['runtime_start','setup_scan']);
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'traditional',false);
   await page.evaluate(async()=>{
    Object.assign(fixture.setup,{checking:true,plan:{profile:'traditional',state:'running',steps:[],completed:0}});
    fixture.setup.rows[6].state='verifying';await poll();
   });
   await page.waitForFunction(()=>window.guidedSetupState().resumable);
   assert.equal(await page.textContent('#play-primary'),'Resume setup');
   await click();
   assert(await page.isVisible('#setup-next'));assert(!await page.isVisible('#setup-pause'));
   assert.equal(await page.textContent('#setup-next'),'Review & resume');
   assert.deepEqual(await calls(),[],'Returning to an interrupted plan must not start new work automatically');
   await done();
  }
  {
   const {page,calls,done}=await pageFor(browser,'traditional');
   await page.evaluate(()=>{
    fixture.failStart=true;
    document.querySelector('.log-reader [data-controller-card-heading]').click();
   });
   await page.click('#play-manage');await page.click('#setup-launch');
   await page.waitForFunction(()=>fixture.calls.some(c=>c.op==='start'));
   // Simulate a poll in the gap between requesting startup and reading its result.
   assert(await page.evaluate(async()=>{
    await clientRuntimeState();
    const controls=['client-launch','client-desktop','client-prefix-repair'].map(id=>document.getElementById(id));
    const blocked=controls.every(control=>control.disabled);
    controls.forEach(control=>control.click());
    return blocked;
   }),'Manual starts stay disabled while Play waits for the server');
   await page.waitForFunction(()=>!busy&&!polling);
   assert.deepEqual(await calls(),['start'],'A failed startup cannot race a manual launch');
   assert(!await page.isDisabled('#client-launch'),'Manual use is restored after failure');
   assert(await page.isVisible('#play-log'),'Starting from Setup also reveals the failure and its log link');
   await page.click('#play-log');
   assert(await page.isVisible('[data-log-category="server"][aria-pressed="true"]'),'Open the correct section even if log browsing was collapsed');
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'custom');
   await page.evaluate(async()=>{fixture.client=true;fixture.mode='compiler';await poll();});
   await page.waitForFunction(()=>document.getElementById('play-primary').textContent==='Compiler active');
   assert(await page.isDisabled('#play-primary'),'A compiler is not a game session');
   await page.evaluate(async()=>{fixture.mode='client';fixture.failView=true;await poll();});
   await page.waitForFunction(()=>window.guidedPlayDecision().kind==='return');
   await click();
   assert(await page.isVisible('#play-log'));assert.equal(await page.textContent('#play-error'),'Display connection lost');
   await page.evaluate(()=>{fixture.failView=false;});
   await click();assert.deepEqual(await calls(),['client_view','client_view']);
   assert(!await page.isVisible('#play-log'),'Retrying the display never relaunches a client');
   assert(!await page.isVisible('#notice'),'Successful retry clears the previous display error');
   await done();
  }
  for(const fault of ['failStart','missingZone','cancel']){
   const {page,calls,click,done}=await pageFor(browser,'custom');
   await page.evaluate(k=>{fixture[k]=true;},fault);await click();
   assert.deepEqual(await calls(),fault==='cancel'?['start','client_start']:['start'],fault+' must stop the launch sequence');
   if(fault==='cancel')assert.match(await page.textContent('#notice'),/Declined/);
   else assert(await page.isVisible('#play-log'));
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'traditional');
   await page.evaluate(async()=>{fixture.allowStart=false;await poll();});
   await page.waitForFunction(()=>window.guidedPlayDecision().kind==='setup');
   await click();assert.deepEqual(await calls(),[],'Deployment gate prevents server and client launch');
   await done();
  }
  {
   const {page,calls,click,done}=await pageFor(browser,'takp');
   await page.evaluate(async()=>{fixture.running=true;await poll();});
   await page.waitForFunction(()=>lastState?.running);
   await click();assert.deepEqual(await calls(),['client_start','client_view'],'A healthy server is reused');
   await done();
  }
  {
   const {page,calls,done}=await pageFor(browser,'traditional');
   await page.click('#play-manage');
   assert.equal(await page.evaluate(()=>currentTab),'setup');
   await page.click('#setup-launch');
   await page.waitForFunction(()=>fixture.client&&!busy&&!polling);
   assert.deepEqual(await calls(),['start','client_start','client_view'],'Setup uses the same verified launch sequence as Play');
   await done();
  }
  console.log('Guided Play passed for all profiles, offline evidence, first check, duplicate taps, failed checks, deployment, incomplete startup, cancellation and returning to a game.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
