// Exercise the shipped guide without a network or running game services.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const assets=path.resolve('app/src/main/assets/ui');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1024,height:600},hasTouch:true});
  const errors=[],external=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
   const u=new URL(route.request().url());
   if(u.origin!=='http://launcher.local'){external.push(u.origin);return route.abort();}
   const file=u.pathname.slice(1)||'index.html';
   if(!/^[\w.-]+$/.test(file)||!fs.existsSync(path.join(assets,file)))return route.fulfill({status:404,body:''});
   return route.fulfill({path:path.join(assets,file)});
  });
  await page.addInitScript(()=>{
   window.pendingGuideTest=null;
   window.Trasc={call(id,op){
    let result={};
    if(op==='native_state')result={profile:'custom',alive:false,installed:false,setup_profiles:{},free_bytes:30e9};
    if(op==='client_native_state')result={profile:'custom',alive:false,installed:false,launch_options:{}};
    if(op==='controller_state')result={layers:[{name:'Main',bindings:{}}],sources:[],actions:[]};
    if(op==='pending_operation_for_guide_test'){window.pendingGuideTest=id;return;}
    queueMicrotask(()=>window.nativeReply(id,{ok:true,result}));
   }};
  });
  await page.goto('http://launcher.local');
  await page.waitForFunction(()=>activeProfile&&lastNative&&lastClientNative&&!polling&&!busy);
  await page.click('#world-toggle');await page.click('#world-add');await page.fill('#world-name','Ashen Vale');
  await page.evaluate(()=>{window.stillRunning=api('pending_operation_for_guide_test');});
  await page.tap('#user-guide-open');assert(await page.isVisible('#user-guide-index'));
  await page.fill('#user-guide-search','websocketpp');assert.equal(await page.locator('#user-guide-results li').count(),1);
  await page.click('#user-guide-results [data-guide-topic="websocketpp"]');
  assert.match(await page.textContent('#user-guide-body'),/Import websocketpp/);
  const [,revision]=fs.readFileSync('backend/traditional_build.py','utf8').match(/^WEBSOCKET_REVISION = "([a-f0-9]{40})"/m);
  assert.equal(await page.inputValue('#guide-archive-url'),'https://codeload.github.com/zaphoyd/websocketpp/tar.gz/'+revision);
  await page.evaluate(()=>nativeReply(pendingGuideTest,{ok:true,result:'completed'}));
  assert.equal(await page.evaluate(()=>stillRunning),'completed','A pending native operation finishes while the guide is open.');
  await page.tap('#user-guide-close');
  await page.waitForFunction(()=>document.activeElement.id==='user-guide-open');
  assert.equal(await page.inputValue('#world-name'),'Ashen Vale');
  assert(await page.isVisible('#world-editor'));
  await page.click('#world-toggle');
  await page.evaluate(()=>navigateToControl('build-server'));
  const update=page.locator('[data-guide-topic="update-world"]').first();
  await update.scrollIntoViewIfNeeded();await update.focus();
  await page.evaluate(()=>document.addEventListener('click',()=>{window.guideBefore={tab:currentTab,y:scrollY,world:activeProfile};},{capture:true,once:true}));
  await page.keyboard.press('Enter');
  const before=await page.evaluate(()=>guideBefore);
  assert.equal(await page.textContent('#user-guide-heading'),'Build or update an existing world');
  await page.evaluate(()=>document.fonts.ready);
  const directory=process.env.TRASC_CAPTURE||'ui-reports';fs.mkdirSync(directory,{recursive:true});
  await page.screenshot({path:path.join(directory,'offline-guide.png')});
  await page.evaluate(()=>launcherMenuController.command('nextTab'));
  assert.deepEqual(await page.evaluate(()=>({tab:currentTab,y:scrollY,world:activeProfile})),before);
  await page.evaluate(()=>launcherMenuController.command('back'));
  await page.waitForFunction(()=>!document.querySelector('#user-guide').open&&document.activeElement?.dataset.guideTopic==='update-world');
  assert.deepEqual(await page.evaluate(()=>({tab:currentTab,y:scrollY,world:activeProfile})),before);
  await page.evaluate(()=>notice('Compilation stopped: missing websocketpp in this revision',true,'build-server'));
  await page.locator('#notice [data-guide-topic=websocketpp]').click();
  await page.evaluate(()=>window.appBack());await page.waitForFunction(()=>!document.querySelector('#user-guide').open);
  assert.equal(await page.evaluate(()=>currentTab),before.tab);
  await page.evaluate(()=>notice('Compiler returned exit code 1',true,'build-server'));
  assert.equal(await page.locator('#notice [data-guide-topic=build-logs]').count(),1);
  await page.click('#user-guide-open');await page.fill('#user-guide-search','zxq');
  assert(await page.isVisible('#user-guide-empty'));
  await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.querySelector('#user-guide').open);
  for(const width of [320,393,640]){
   await page.setViewportSize({width,height:360});await page.click('#user-guide-open');
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await page.locator('#user-guide-results [data-guide-topic=restore]').click();
   await page.evaluate(()=>launcherMenuController.command('down'));
   assert(await page.evaluate(()=>document.getElementById('user-guide-reading').scrollTop>0));
   await page.click('#user-guide-close');
  }
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log('PASS offline guide topics, search, contextual failures, state preservation, running operation, reading and Back');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
