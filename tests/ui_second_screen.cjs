// Real launcher, gamepad navigation and settings. No active server runtime is required.
const {chromium}=require('playwright');
const {pathToFileURL}=require('url');
const assert=require('node:assert/strict');
const url=pathToFileURL('app/src/main/assets/ui/index.html').href;
async function test(browser,profile){
 const page=await browser.newPage({viewport:{width:836,height:446}}),errors=[];
 page.setDefaultTimeout(6500);page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(profile=>{
  const f=window.fixture={calls:[],profile,hold:null,fail:false,wrong:false,delay:0,
   saved:{enabled:false,dark:false,start:'last'}};
  window.Trasc={call(id,op,raw){
   const args=JSON.parse(raw);let result={};f.calls.push({op,args});
   const reply=(result,error)=>window.nativeReply(id,{ok:!error,result,error});
   if(op==='native_state')result={profile,installed:true,alive:false,status:'Stopped',free_bytes:32e9,setup_profiles:{[profile]:{configured:true}}};
   else if(op==='client_native_state')result={profile,installed:true,alive:false,directx_installed:true,launch_options:{}};
   else if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
   else if(op==='client_second_screen'){
    if(args.__profile!==profile)throw Error('Wrong world in second screen request');
    if(f.fail){queueMicrotask(()=>reply({},'Failed to save preferences'));return;}
    const send=()=>{
     if('enabled' in args)f.saved={enabled:args.enabled,dark:args.dark,start:args.start};
     reply({profile:f.wrong?'other':profile,...f.saved});
    };
    if(f.hold===true)f.hold=send;else setTimeout(send,f.delay);
    return;
   }
   queueMicrotask(()=>reply(result));
  }};
 },profile);
 await page.goto(url);
 await page.waitForFunction(()=>activeProfile&&lastClientNative&&lastNative&&!busy&&!polling);
 const count=()=>page.evaluate(()=>fixture.calls.filter(c=>c.op==='client_second_screen').length);
 const accept=()=>page.evaluate(()=>window.launcherMenuController.command('accept'));
 const open=async()=>{await page.click('.primary-nav [data-area=settings]');await page.focus('#settings-second-screen');await accept();};
 const ready=()=>page.waitForSelector('#second-enabled:enabled');
 const saved=()=>page.waitForFunction(()=>document.getElementById('second-status').textContent.startsWith('Saved.'));
 await page.evaluate(()=>fixture.hold=true);await open();
 await page.waitForFunction(()=>typeof fixture.hold==='function');
 assert(await page.isDisabled('#second-enabled'));assert(await page.isDisabled('#second-dark'));
 assert.equal(await count(),1);
 await page.evaluate(()=>{fixture.hold();fixture.hold=null;});await ready();
 assert.equal(await page.getAttribute('#settings-second-screen','aria-current'),'page');
 assert.equal(await page.getAttribute('#second-enabled','aria-checked'),'false');
 assert.equal(await page.getAttribute('#second-stone','aria-pressed'),'true');
 assert.equal(await page.inputValue('#second-start'),'last');
 assert.deepEqual(await page.locator('#second-start option').evaluateAll(xs=>xs.map(x=>x.value)),['last','map','inventory','class','hotkeys']);
 await page.evaluate(()=>{renderImprovedUi();renderImprovedUi();});assert.equal(await count(),1);
 await page.focus('#second-enabled');await accept();await saved();
 assert.equal(await page.getAttribute('#second-enabled','aria-checked'),'true');
 assert.equal(await page.evaluate(()=>document.activeElement.id),'second-enabled');
 await page.evaluate(()=>{fixture.hold=true;document.getElementById('second-dark').click();});
 await page.focus('#second-start');await accept();
 await page.locator('.controller-select-dialog button',{hasText:'Inventory'}).click();
 await page.waitForFunction(()=>typeof fixture.hold==='function');
 await page.evaluate(()=>{const send=fixture.hold;fixture.hold=null;send();});await saved();
 assert.deepEqual(await page.evaluate(()=>fixture.saved),{enabled:true,dark:true,start:'inventory'});
 await page.click('#settings-theme');
 await page.evaluate(()=>fixture.saved={enabled:false,dark:false,start:'hotkeys'});
 await page.click('#settings-second-screen');await ready();
 assert.equal(await page.inputValue('#second-start'),'hotkeys');assert.equal(await page.getAttribute('#second-enabled','aria-checked'),'false');
 if(profile==='custom'){
  await page.evaluate(()=>fixture.fail=true);await page.click('#second-dark');await page.waitForSelector('#second-retry');
  assert(await page.isDisabled('#second-start'));assert.match(await page.innerText('#second-status'),/Failed to save/);
  await page.evaluate(()=>{fixture.fail=false;fixture.wrong=true;});await page.click('#second-retry');
  await page.waitForSelector('#second-retry');assert(await page.isDisabled('#second-enabled'));
  await page.evaluate(()=>fixture.wrong=false);await page.click('#second-retry');await ready();
  assert.equal(await page.getAttribute('#second-dark','aria-pressed'),'false');
  await page.click('button[data-tab="client"]');await page.fill('#preferences-query','dual screen');
  await page.click('[data-control="second-enabled"]');await ready();
  for(const width of [320,393,836]){
   await page.setViewportSize({width,height:width<500?800:446});
   assert(await page.evaluate(()=>[...document.querySelectorAll('#second-screen .second-options :is(button,select):not([hidden])')].every(el=>{
    const r=el.getBoundingClientRect();return r.height>=44&&r.left>=0&&r.right<=innerWidth&&el.scrollWidth<=el.clientWidth+1;
   })),'No spill or tiny controls at '+width);
  }
 }
 assert.equal(await page.evaluate(()=>fixture.calls.some(c=>['runtime_start','client_start','start','state'].includes(c.op))),false);
 assert.deepEqual(errors,[]);await page.close();
}
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{for(const profile of ['custom','traditional','takp'])await test(browser,profile);}
 finally{await browser.close();}
 console.log('PASS second screen settings, profile isolation, gamepad, read and write errors, rapid updates and compact screens');
})().catch(e=>{console.error(e);process.exit(1);});
