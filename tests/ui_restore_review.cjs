// Production page, picker response and persistent native receipt. No real files are replaced.
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:393,height:852}});
  page.setDefaultTimeout(6500);
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.addInitScript(()=>{
   const f=window.fixture={profile:localStorage.testProfile||'custom',calls:[],cancel:false};
   const custom={work:'replace',runtime:'add',state:'attention',required:11,verified:10,issue:'client_data'};
   const traditional={work:'add',runtime:'add',state:'verified',required:10,verified:10};
   const retained={work:'keep',runtime:'keep',state:'retained'};
   window.Trasc={call(id,op,input){setTimeout(()=>{
    const args=JSON.parse(input);f.calls.push({op,args});let result={};
    if(op==='native_state')result={profile:f.profile,installed:true,alive:false,status:'Runtime stopped',free_bytes:50e9,last_restore:JSON.parse(localStorage.testReceipt||'{}'),setup_profiles:{custom:{configured:true},traditional:{configured:true},takp:{configured:false}}};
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
  await page.goto(pathToFileURL('app/src/main/assets/ui/index.html').href);await idle();
  assert(await page.isHidden('#restore-last-result'),'No history on first launch');
  await page.evaluate(()=>tab('setup'));await page.click('#setup-mode-restore');
  await page.evaluate(()=>fixture.cancel=true);await page.click('#session-import');await idle();
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='pick').args),{kind:'session',__profile:'custom'},'Single-profile picker cannot pre-authorize replacement');
  assert(await page.isHidden('#restore-last-result'),'Cancellation does not create a receipt');
  await page.evaluate(()=>{
   fixture.cancel=false;
   for(const id of ['custom','traditional','takp'])localStorage.setItem('trasc.staged-setup.'+id,'{"client":{"file":"previous.zip"}}');
  });
  await Promise.all([page.waitForEvent('load'),page.click('#session-import-all')]);await idle();
  assert.equal(await page.evaluate(()=>currentTab),'setup','Successful restore stays in Setup');
  const receipt=page.locator('#restore-last-result');
  assert(await receipt.isVisible()&&await receipt.evaluate(e=>e.open),'Show receipt after the automatic reload');
  assert.match(await receipt.innerText(),/10 of 10 required checks passed/);
  assert.match(await receipt.innerText(),/10 of 11 required checks passed/);
  assert.match(await receipt.innerText(),/Kept unchanged · TAKP/);
  assert.match(await receipt.innerText(),/recovery copies/);
  assert.equal(await receipt.locator('[data-review-profile=custom]').textContent(),'Recheck & review','A stopped runtime must be rechecked before opening a repair');
  assert(await page.evaluate(()=>!localStorage.getItem('trasc.staged-setup.traditional')&&localStorage.getItem('trasc.staged-setup.takp')?.includes('previous.zip')),'Only restored work invalidates staged picker inputs');
  assert.equal(await receipt.locator('[data-review-profile=takp]').count(),0);
  await page.evaluate(()=>poll());assert(await receipt.evaluate(e=>e.open),'Polling does not collapse the result');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Phone fits the result');
  await page.reload();await idle();await page.evaluate(()=>tab('files'));
  const files=page.locator('#files-restore-last-result');await files.locator('summary').click();
  assert.match(await files.innerText(),/Triptych · Review needed/);
  await Promise.all([page.waitForEvent('load'),files.locator('[data-review-profile=traditional]').click()]);await idle();
  await page.waitForFunction(()=>activeProfile==='traditional'&&currentTab==='setup');
  assert.equal(await page.evaluate(()=>fixture.calls.some(c=>['setup_run','setup_scan','start','client_start','pick'].includes(c.op))),false,'Switching to a result cannot start or repair a world');
  assert.deepEqual(errors,[]);
  console.log('PASS: restore cancellation, native consent only, per-profile outcomes, retained profiles, receipt after reload and cross-world navigation');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
