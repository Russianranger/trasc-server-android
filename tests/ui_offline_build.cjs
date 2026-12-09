const {chromium}=require('playwright');
const {openTab}=require('./launcher-ui-helper.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve('app/src/main/assets/ui');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1040,height:700}});
  page.setDefaultTimeout(10000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('http://launcher.local/**',route=>{
   const name=new URL(route.request().url()).pathname.slice(1)||'index.html',file=path.join(root,name);
   return /^[\w.-]+$/.test(name)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
  });
  await page.addInitScript(()=>{
   const f=window.fixture={profile:'world1',ready:false,archive:false,wrong:false,cancel:true,held:null,delay:false,jobs:[],calls:[]};
   const revision='4aceae18b94ffaafc08e2b17bc41cd72c77f795d';
   const state=()=>({profile:f.profile,source:f.noSource?null:{commit:revision},settings:{ip:'127.0.0.1',login_port:5999,jobs:1,workers:3,ref:revision},
    processes:{},jobs:f.jobs.slice(),traditional:{build:{runtime_ready:true,build_allowed:true},deployment:{},components:{}},client:{},free_bytes:40e9});
   window.Trasc={call(id,op,json){
    const args=JSON.parse(json);f.calls.push({op,args});
    let result={};const profile=f.profile;
    if(op==='native_state')result={profile,installed:true,alive:true,free_bytes:40e9,world_profiles:[{id:profile,name:'Frost Keep',family:'traditional',client:'rof2'}],
      runtime_archive:{version:'Traditional ARM64',available:f.archive,sha256:'01652c10'.repeat(8),bytes:245909000,installed_sha256:'',matches_installed:false}};
    if(op==='client_native_state')result={profile,alive:false,busy:false};
    if(op==='state')result=state();
    if(op==='source_update_status')result={profile,source_available:true,current_revision:revision};
    if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}]};
    if(op==='offline_build_status'){
     result={profile:f.wrong?'world2':profile,revision,ready:f.ready,can_build:f.ready,status:f.ready?'ready':'dependency_missing',
      message:f.ready?'The local source and compiler are ready.':'Import the pinned websocketpp headers or prepare them online.',
      missing:f.ready?[]:['websocketpp'],actions:f.ready?['check','build']:['import_websocketpp','prepare_online','check']};
     if(f.noSource)Object.assign(result,{status:'no_source',ready:false,can_build:false,actions:['import_source'],message:'Import the server source for this world.'});
     if(f.unverified)Object.assign(result,{status:'unverified',ready:false,can_build:true,actions:['build','check'],message:'A clean offline build can verify this source.'});
     if(f.delay){f.held=()=>nativeReply(id,{ok:true,result});return;}
    }
    if(op==='pick')result=f.cancel?{cancelled:true}:{file:args.kind==='source'?'prepared-source.zip':'official-websocketpp.tar.gz'};
    if(op==='runtime_archive_download')f.archive=true;
    if(['offline_source_prepare','offline_source_dependency','offline_source_export','offline_verify_build','import_source'].includes(op)){
     if(op!=='offline_source_export')f.ready=true;
     if(op==='offline_verify_build')f.unverified=false;
     if(op==='import_source')f.noSource=false;
     const job={id:String(f.jobs.length+1),operation:op,status:'done',result:op==='offline_source_export'?{file:'exports/prepared.zip'}:{}};
     f.jobs.push(job);result={id:job.id};
    }
    queueMicrotask(()=>nativeReply(id,{ok:true,result}));
   }};
  });
  await page.goto('http://launcher.local/');await page.waitForFunction(()=>lastState?.profile==='world1'&&!polling);
  await openTab(page,'build');
  const text=id=>page.locator('#'+id).textContent();
  const status=value=>page.waitForFunction(value=>document.querySelector('#offline-build-status').textContent===value,value);
  const idle=()=>page.waitForFunction(()=>!busy&&!polling);
  await status('Missing build dependency');
  assert.match(await text('offline-build-world'),/Frost Keep · 4aceae18b94f/);
  assert(await page.isDisabled('#build-server'));assert(await page.isDisabled('#source-update-build'));
  assert.equal(await page.locator('#offline-build-help').getAttribute('data-guide-topic'),'websocketpp');
  const checks=await page.evaluate(()=>fixture.calls.filter(c=>c.op==='offline_build_status').length);
  await page.evaluate(async()=>{await poll();await poll();});
  assert.equal(await page.evaluate(()=>fixture.calls.filter(c=>c.op==='offline_build_status').length),checks,'Polling preserves the checked revision');
  const capture=process.env.TRASC_CAPTURE||'ui-reports';fs.mkdirSync(capture,{recursive:true});
  await page.locator('#offline-build-panel').scrollIntoViewIfNeeded();await page.evaluate(()=>document.fonts.ready);
  await page.screenshot({path:path.join(capture,'offline-build.png')});
  await page.click('#offline-source-pick');await idle();
  assert(!(await page.evaluate(()=>fixture.calls.some(c=>c.op==='offline_source_dependency'))),'Cancelled picker must leave the source alone');
  await page.evaluate(()=>fixture.cancel=false);
  await page.click('#offline-source-pick');await idle();await status('Ready to build offline');
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='offline_source_dependency').args),{file:'official-websocketpp.tar.gz',__profile:'world1'});
  assert(await page.isEnabled('#build-server'));assert(await page.isEnabled('#source-update-build'));
  await page.click('#offline-source-export');await idle();
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='export').args),{path:'exports/prepared.zip',__profile:'world1'});
  await page.evaluate(()=>{fixture.wrong=true;});
  await page.click('#offline-build-check');await status('Readiness check failed');assert(await page.isDisabled('#build-server'));
  await page.evaluate(()=>{fixture.wrong=false;fixture.delay=true;});
  await page.click('#offline-build-check');await status('Checking build inputs…');
  await page.evaluate(()=>{lastNative={...lastNative,alive:false};window.renderOfflineBuild();fixture.held();});
  assert.equal(await page.evaluate(()=>offlineBuildAllowed()),false,'A late response cannot authorize a stopped runtime');
  await page.evaluate(()=>{fixture.delay=false;fixture.ready=false;return poll();});
  await status('Missing build dependency');await page.click('#offline-source-prepare');await idle();await status('Ready to build offline');
  await page.evaluate(()=>{fixture.unverified=true;});await page.click('#offline-build-check');await status('Source needs qualification');
  assert(await page.isHidden('#offline-source-export'));assert(await page.isEnabled('#offline-verify-build'));
  await page.click('#offline-verify-build');await idle();await status('Ready to build offline');
  assert(await page.evaluate(()=>fixture.calls.some(c=>c.op==='offline_verify_build'&&c.args.jobs===1&&c.args.__profile==='world1')));
  await page.evaluate(()=>{fixture.noSource=true;return poll();});await status('Source needed');
  await page.click('#offline-source-open');await idle();await status('Ready to build offline');
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='import_source').args),{file:'prepared-source.zip',__profile:'world1'});
  await openTab(page,'setup');
  await page.locator('#offline-runtime-archive > summary').click();
  assert.match(await text('offline-runtime-status'),/no archive receipt/);
  await page.click('#offline-runtime-download');await idle();await page.waitForFunction(()=>!document.querySelector('#offline-runtime-save').hidden);
  await page.click('#offline-runtime-save');await idle();
  assert(await page.evaluate(()=>fixture.calls.some(c=>c.op==='pick'&&c.args.kind==='runtime-export'&&c.args.__profile==='world1')));
  await page.evaluate(()=>{fixture.cancel=true;});
  await page.click('#runtime-offline');await idle();
  assert(!(await page.evaluate(()=>fixture.calls.some(c=>c.op==='runtime_start'))),'Cancelling offline runtime import must preserve the current session');
  assert.deepEqual(errors,[]);console.log('PASS offline build readiness, archive actions, stale receipts, source import/export and profile fences');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
