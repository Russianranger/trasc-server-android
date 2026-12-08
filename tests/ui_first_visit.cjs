// Real scripts, mock Android responses. Navigation must never import, build or launch.
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve('app/src/main/assets/ui');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({hasTouch:true,viewport:{width:393,height:852}});
  page.setDefaultTimeout(8000);
  const errors=[];
  page.on('pageerror',e=>{console.error(e.stack);errors.push(e.message)});
  await page.route('http://launcher.local/**',async route=>{
   const file=new URL(route.request().url()).pathname.slice(1)||'index.html';
   if(!/^[\w.-]+$/.test(file)||!fs.existsSync(path.join(root,file)))return route.fulfill({status:404,body:''});
   await route.fulfill({path:path.join(root,file)});
  });
  await page.addInitScript(()=>{
   const profile=sessionStorage.getItem('native.active')||'custom';
   let history=JSON.parse(sessionStorage.getItem('native.history')||'[]');
   window.FirstRun={profile,history,configured:{},reject:false};
   window.Trasc={call(id,op,raw){
    const args=JSON.parse(raw);
    history.push({op,args});
    sessionStorage.setItem('native.history',JSON.stringify(history));
    const configured=!!FirstRun.configured[profile];
    let result={};
    if(op==='native_state')result={profile,installed:configured,alive:false,status:'Stopped',free_bytes:48e9,
     setup_profiles:Object.fromEntries(['custom','traditional','takp'].map(k=>[k,{configured:!!FirstRun.configured[k],saved:k===profile?FirstRun.saved:undefined}]))};
    if(op==='client_native_state')result={profile,installed:configured,alive:false,busy:false,directx_installed:configured,launch_options:{}};
    if(op==='profile_switch'){
     if(FirstRun.reject){queueMicrotask(()=>window.nativeReply(id,{ok:false,error:'Transfer in progress'}));return;}
     sessionStorage.setItem('native.active',args.profile);
    }
    if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
    // Even a very fast native callback must find the profile guard installed.
    queueMicrotask(()=>window.nativeReply(id,{ok:true,result}));
   }};
  });
  await page.goto('http://launcher.local/');
  const idle=()=>page.waitForFunction(()=>window.renderLauncherHome&&lastNative&&lastClientNative&&!polling&&!busy);
  await idle().catch(async e=>{console.error(errors,await page.evaluate(()=>[typeof window.renderLauncherHome,typeof activeProfile,!!lastNative,!!lastClientNative,polling,busy,window.FirstRun?.history?.slice(-4),document.getElementById('runtime-status')?.textContent]));throw e});await page.evaluate(()=>document.fonts.ready);
  const visible=id=>page.locator('#'+id).isVisible();
  assert(await visible('welcome'));assert(!await visible('manual-drawer'));assert(!await visible('profile-drawer'));
  assert(!await visible('play-primary'));assert.equal(await page.locator('#welcome .world-card').count(),3);
  await page.keyboard.press('ArrowDown');
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.world),'custom');
  await page.keyboard.press('ArrowDown');await page.keyboard.press('Enter');
  assert.equal(await page.textContent('#welcome-start'),'Set up Traditional');
  await page.click('#controls-toggle');await page.keyboard.press('Escape');
  assert(!await visible('manual-drawer'));assert.equal(await page.evaluate(()=>document.activeElement.id),'controls-toggle');
  for(const [width,height] of [[320,640],[360,740],[393,852],[640,360],[720,480],[850,490],[1024,600],[1280,720]]){
   await page.setViewportSize({width,height});
   for(const profile of ['custom','traditional','takp']){
    await page.locator('[data-world="'+profile+'"]').click();
    const dims=await page.evaluate(()=>{scrollTo(0,0);const c=document.getElementById('welcome-start'),r=c.getBoundingClientRect();return [document.documentElement.scrollWidth,Math.ceil(r.bottom),r.height];});
    assert(dims[0]<=width,'No horizontal scroll on '+profile+' at '+width+' ('+dims+')');
    assert(dims[1]<=height,'First action fully visible on '+profile+' at '+width+' ('+dims+')');
    assert(dims[2]>=48);
    if(width===393||width===640||width===1280){
     for(const id of ['welcome-existing','welcome-restore']){
      const rect=await page.locator('#'+id).boundingBox();
      assert(rect&&rect.y>=0&&rect.y+rect.height<=height&&rect.height>=48,
       id+' is a full touch target without scrolling on '+profile+' at '+width);
     }
    }
   }
  }
  assert.equal(await page.evaluate(()=>FirstRun.history.filter(h=>h.op==='profile_switch').length),0);
  await page.click('#welcome-help');assert(await visible('welcome-hints'));await page.click('#welcome-help');
  await page.click('#controls-toggle');assert(await visible('manual-drawer'));await page.click('#controls-toggle');
  await page.click('#world-toggle');assert(await visible('profile-drawer'));await page.click('#world-toggle');
  await page.evaluate(async()=>{FirstRun.configured.traditional=true;await poll()});
  await page.click('[data-world=traditional]');assert.equal(await page.textContent('#welcome-start'),'Open Traditional');
  await page.evaluate(()=>FirstRun.reject=true);
  await page.click('#welcome-start');await idle();assert((await page.textContent('#notice')).includes('Transfer in progress'));
  assert.equal(await page.evaluate(()=>activeProfile),'custom');
  await page.evaluate(()=>FirstRun.reject=false);
  if(process.env.TRASC_CAPTURE){await page.click('[data-world=custom]');await page.evaluate(()=>document.getElementById('notice').hidden=true);
   for(const [width,height] of [[393,852],[1280,720],[640,360]]){
    await page.setViewportSize({width,height});await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:process.env.TRASC_CAPTURE+'/first-'+width+'.png'});
   }
  }
  await page.click('[data-world=custom]');
  await page.click('#welcome-existing');await page.waitForFunction(()=>currentTab==='setup'&&window.guidedSetupState?.().mode==='existing');
  // Revisit an interrupted Triptych installation on a landscape handheld.
  // Navigation may focus Review & resume, but only an explicit press may run it.
  await page.setViewportSize({width:836,height:446});
  await page.evaluate(async()=>{
   window.restoreLauncherAppearance({theme:'1999'});
   FirstRun.configured.custom=true;
   FirstRun.saved={profile:'custom',rows:{},plan:{state:'interrupted',completed:0,steps:[
    {operation:'export_client',label:'Refresh generated client data from the current database'},
    {operation:'setup_scan',label:'Verify the current installation and retain each result'}
   ]}};
   await poll();
  });
  await idle();
  assert(await visible('setup-next'));
  assert.equal(await page.textContent('#setup-next'),'Review & resume');
  await page.locator('#setup-mode-existing').focus();
  const movement=await page.evaluate(()=>{
   const surfaces=()=>['body','main','#setup-guide','.setup-progress-bar'].map(selector=>{
    const s=getComputedStyle(document.querySelector(selector));
    return [s.backgroundColor,s.opacity,s.filter,s.boxShadow];
   });
   const before=surfaces(),start=FirstRun.history.length;
   const moves=['down','down','down','up'].map(direction=>{
    window.launcherMenuController.command(direction);
    const target=document.activeElement;
    return {target:target.id,ring:[...document.querySelectorAll('.controller-menu-focus')].map(e=>e.id),
     outlined:getComputedStyle(target).outlineStyle==='solid',mode:window.guidedSetupState().mode,
     unchanged:JSON.stringify(surfaces())===JSON.stringify(before)};
   });
   return {moves,calls:FirstRun.history.slice(start).map(h=>h.op)};
  });
  assert.deepEqual(movement.calls,[],'Moving through setup must not start a setup or profile operation');
  assert.deepEqual(movement.moves,['setup-mode-restore','setup-check','setup-next','setup-check'].map(target=>({
   target,ring:[target],outlined:true,mode:'existing',unchanged:true
  })),'Only the focused control gets a ring and the selected path stays unchanged');
  await page.locator('#setup-mode-existing').tap();
  assert.equal(await page.locator('.controller-menu-focus').count(),0,'Touch removes the controller ring');
  assert.equal(await page.getAttribute('body','data-controller-menu'),null);
  assert.equal(await page.evaluate(()=>window.guidedSetupState().mode),'existing');
  await page.evaluate(async()=>{
   window.restoreLauncherAppearance({theme:'default'});
   FirstRun.configured.custom=false;delete FirstRun.saved;await poll();
  });
  await idle();
  await page.click('#launcher-home');await page.click('#welcome-restore');await page.waitForFunction(()=>currentTab==='setup'&&window.guidedSetupState?.().mode==='restore');
  await page.click('#launcher-home');await page.click('[data-world=takp]');
  await Promise.all([page.waitForEvent('load'),page.click('#welcome-start')]);await idle();
  await page.waitForFunction(()=>activeProfile==='takp'&&currentTab==='setup'&&window.guidedSetupState?.().mode==='new');
  assert(!await visible('welcome'));
  assert.equal(await page.evaluate(()=>sessionStorage.getItem('trasc.pending-setup-route')),null);
  assert(await page.evaluate(()=>FirstRun.history.filter(h=>h.op==='profile_switch').every(h=>h.args.__profile==='custom')));
  assert.deepEqual(await page.evaluate(()=>FirstRun.history.filter(h=>/^(start|client_start|pick|setup_run|runtime_install|profile_delete|save_gameplay|import_.+)$/.test(h.op))),[]);
  await page.click('#launcher-home');await page.evaluate(async()=>{FirstRun.configured.takp=true;await poll()});
  assert(!await visible('welcome'));assert(await visible('play-primary'));
  await page.click('.primary-nav [data-area=settings]');await page.click('#settings-theme');assert(await visible('launcher-theme'));
  assert.deepEqual(errors,[]);
  console.log('PASS: first run, responsive choices, controller focus and touch handoff, safe native transition, known profile and restore paths');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
