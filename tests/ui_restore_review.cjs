// Production page, picker response and persistent native receipt. No real files are replaced.
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path');
const root=path.resolve('app/src/main/assets/ui');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:393,height:852}});
  page.setDefaultTimeout(6500);
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  // Match MainActivity's private HTTPS origin. A file: URL has no stable
  // localStorage contract across reloads in different Chromium versions.
  await page.route('https://app.trasc.local/**',async route=>{
   const file=new URL(route.request().url()).pathname.slice(1);
   if(!/^[a-zA-Z0-9_.-]+$/.test(file)||!fs.existsSync(path.join(root,file)))return route.fulfill({status:404,body:''});
   await route.fulfill({path:path.join(root,file),headers:{
    'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'none'; base-uri 'none'; form-action 'none'"
   }});
  });
  await page.addInitScript(()=>{
   const f=window.fixture={profile:localStorage.testProfile||'custom',calls:[],cancel:false,alive:false,jobs:[]};
   f.setup={profile:f.profile,ready:false,rows:[],events:[]};
   function done(op,result){
    const id='job-'+f.jobs.length;f.jobs.push({id,operation:op,status:'done',result});return {id};
   }
   const custom={work:'replace',runtime:'add',state:'attention',required:11,verified:10,issue:'client_data'};
   const traditional={work:'add',runtime:'add',state:'verified',required:10,verified:10};
   const retained={work:'keep',runtime:'keep',state:'retained'};
   window.Trasc={call(id,op,input){setTimeout(()=>{
    const args=JSON.parse(input);f.calls.push({op,args});let result={};
    if(op==='native_state')result={profile:f.profile,installed:true,alive:f.alive,status:'Ready',free_bytes:50e9,last_restore:JSON.parse(localStorage.testReceipt||'{}'),setup_profiles:{custom:{configured:true},traditional:{configured:true},takp:{configured:false}}};
    if(op==='runtime_start')f.alive=true;
    if(op==='state')result={profile:f.profile,settings:{ip:'127.0.0.1',login_port:5999,repo:'local',ref:'main',workers:1,jobs:1},processes:{},jobs:f.jobs,client:{imported:true,prepared:true,files:1,bytes:200},maps_ready:true,database_imported:true,binaries_ready:true,running:false,free_bytes:50e9,setup:f.setup};
    if(op==='setup_scan'){
     f.setup.rows=[{id:'client_data',group:'client',label:'Generated client files',state:'attention',detail:'Refresh needed',target:'client-prepare',checked_at:1}];
     result=done(op,f.setup);
    }
    if(op==='setup_plan')result=done(op,f.setup.plan={profile:f.profile,token:'review',state:'reviewed',steps:[{operation:'export_client',label:'Refresh generated files'},{operation:'setup_scan',label:'Recheck'}],completed:0});
    if(op==='client_native_state')result={profile:f.profile,installed:true,directx_installed:true,alive:false,busy:false,status:'Stopped'};
    if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
    if(op==='pick'){
     if(f.cancel)result={cancelled:true};
     else{
      const all=args.kind==='session-all',profiles=all?{custom,traditional,takp:retained}:{custom,traditional:retained,takp:retained};
      result={message:'Restored',last_restore:{at:Date.now(),profiles,all,selected:f.profile}};
      localStorage.testReceipt=JSON.stringify(result.last_restore);
     }
    }
    if(op==='profile_switch'){localStorage.testProfile=args.profile;result.profile=args.profile;}
    window.nativeReply(id,{ok:true,result});
   },4)}};
  });
  const idle=()=>page.waitForFunction(()=>lastNative&&lastClientNative&&activeProfile&&!busy&&!polling);
  await page.goto('https://app.trasc.local/index.html');await idle();
  assert(await page.isHidden('#restore-last-result'),'No history on first launch');
  await page.evaluate(()=>tab('setup'));await page.click('#setup-mode-restore');
  await page.evaluate(()=>fixture.cancel=true);await page.click('#session-import');await idle();
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='pick').args),{kind:'session',__profile:'custom'},'Single-profile picker cannot pre-authorize replacement');
  assert(await page.isHidden('#restore-last-result'),'Cancellation does not create a receipt');
  await page.evaluate(()=>{
   fixture.cancel=false;
   for(const id of ['custom','traditional','takp'])localStorage.setItem('trasc.staged-setup.'+id,'{"client":{"file":"previous.zip"}}');
  });
  const staged=()=>page.evaluate(()=>['custom','traditional','takp'].map(id=>localStorage.getItem('trasc.staged-setup.'+id)));
  const before=await staged();assert(before.every(value=>value?.includes('previous.zip')));
  await Promise.all([page.waitForEvent('load'),page.click('#session-import-all')]);await idle();
  assert.equal(await page.evaluate(()=>currentTab),'setup','Successful restore stays in Setup');
  const receipt=page.locator('#restore-last-result');
  assert(await receipt.isVisible()&&await receipt.evaluate(e=>e.open),'Show receipt after the automatic reload');
  assert.match(await receipt.innerText(),/10 of 10 required checks passed/);
  assert.match(await receipt.innerText(),/10 of 11 required checks passed/);
  assert.match(await receipt.innerText(),/Kept unchanged · TAKP/);
  assert.match(await receipt.innerText(),/recovery copies/);
  assert.equal(await receipt.locator('[data-review-profile=custom]').textContent(),'Recheck & review','A stopped runtime must be rechecked before opening a repair');
  assert.deepEqual(await staged(),[null,null,before[2]],'Only restored work invalidates staged picker inputs');
  assert.equal(await receipt.locator('[data-review-profile=takp]').count(),0);
  await page.evaluate(()=>poll());assert(await receipt.evaluate(e=>e.open),'Polling does not collapse the result');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Phone fits the result');
  await page.reload();await idle();await page.evaluate(()=>tab('files'));
  const files=page.locator('#files-restore-last-result');await files.locator('summary').click();
  assert.match(await files.innerText(),/Triptych · Review needed/);
  await Promise.all([page.waitForEvent('load'),files.locator('[data-review-profile=traditional]').click()]);await idle();
  await page.waitForFunction(()=>activeProfile==='traditional'&&currentTab==='play');
  assert.match(await page.textContent('#play-primary'),/Verify Traditional/,'History alone cannot enable direct play');
  assert.equal(await page.evaluate(()=>fixture.calls.some(c=>['setup_run','setup_scan','start','client_start','pick'].includes(c.op))),false,'Switching to a result cannot start or repair a world');
  await page.evaluate(()=>tab('files'));await files.locator('summary').click();
  await Promise.all([page.waitForEvent('load'),files.locator('[data-review-profile=custom]').click()]);await idle();
  await page.waitForFunction(()=>activeProfile==='custom'&&currentTab==='setup'&&document.activeElement.dataset.reviewProfile==='custom');
  assert(await receipt.evaluate(e=>e.open),'A failed profile opens its own review after switching');
  assert.equal(await page.evaluate(()=>fixture.calls.some(c=>['runtime_start','setup_scan','setup_plan'].includes(c.op))),false,'Switching never starts a runtime or repair');
  await receipt.locator('[data-review-profile=custom]').click();
  await page.waitForFunction(()=>!busy&&!polling&&!document.getElementById('setup-apply').disabled);
  assert.match(await page.textContent('#setup-plan'),/Refresh generated files/);
  assert.deepEqual(await page.evaluate(()=>fixture.calls.filter(c=>['runtime_start','setup_scan','setup_plan','setup_run','start','client_start'].includes(c.op)).map(c=>[c.op,c.args.__profile])),
   [['runtime_start','custom'],['setup_scan','custom'],['setup_plan','custom']],'Review verifies the selected world and stops at the repair confirmation');
  assert.deepEqual(errors,[]);
  console.log('PASS: restore cancellation, native consent only, per-profile outcomes, retained profiles, receipt after reload and cross-world navigation');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
