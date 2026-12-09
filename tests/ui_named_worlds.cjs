// Use the same bridge and reload path as the APK, including rejected switches and SAF callbacks.
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const assets=path.resolve('app/src/main/assets/ui');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({hasTouch:true,viewport:{width:1100,height:730}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(8000);
  await page.route('http://launcher.local/**',async route=>{
   const file=new URL(route.request().url()).pathname.slice(1)||'index.html';
   if(!/^[\w.-]+$/.test(file)||!fs.existsSync(path.join(assets,file)))return route.fulfill({status:404,body:''});
   return route.fulfill({path:path.join(assets,file)});
  });
  await page.addInitScript(()=>{
   const active=localStorage.selected||'custom',worlds=JSON.parse(localStorage.worlds||'[]');
   const selected=worlds.find(w=>w.id===active);
   window.fixture={active,worlds,clientRunning:false,template:null,exported:null,requests:[]};
   window.Trasc={call(id,op,raw){
    const args=JSON.parse(raw);fixture.requests.push({op,args});
    let result={};
    try{
     if(args.__profile&&args.__profile!==active)throw Error('Wrong workspace');
     if(op==='native_state')result={profile:active,world_profiles:worlds,profile_family:selected?.family||active,
      installed:false,alive:false,status:'Stopped',setup_profiles:{},free_bytes:40e9};
     if(op==='client_native_state')result={profile:active,installed:false,alive:fixture.clientRunning,launch_options:{}};
     if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}]};
     if(op==='profile_create'){
      if(worlds.length===3)throw Error('All slots filled');
      if(worlds.some(w=>w.name===args.name))throw Error('Choose a unique world name');
      const {__profile,...recipe}=args;result={id:'world'+(worlds.length+1)};
      worlds.push({...recipe,id:result.id});localStorage.worlds=JSON.stringify(worlds);
     }
     if(op==='profile_switch'){if(fixture.clientRunning)throw Error('Stop the game first');localStorage.selected=args.profile;}
     if(op==='profile_template_open')result=fixture.template?{template:fixture.template}:{cancelled:true};
     if(op==='profile_template_save'){fixture.exported=args.template;result={saved:true};}
     queueMicrotask(()=>nativeReply(id,{ok:true,result}));
    }catch(error){queueMicrotask(()=>nativeReply(id,{ok:false,error:error.message}));}
   }};
  });
  const idle=()=>page.waitForFunction(()=>activeProfile&&lastNative&&lastClientNative&&!polling&&!busy);
  const drawer=async()=>{if(!await page.isVisible('#profile-drawer'))await page.click('#world-toggle');};
  const create=async()=>{await Promise.all([page.waitForEvent('load'),page.click('#world-create')]);await idle();};
  const capture=async file=>{
   if(!process.env.TRASC_CAPTURE)return;
   await page.evaluate(()=>document.fonts.ready);
   fs.mkdirSync(process.env.TRASC_CAPTURE,{recursive:true});await page.screenshot({path:path.join(process.env.TRASC_CAPTURE,file)});
  };
  await page.goto('http://launcher.local/');await idle();await drawer();
  assert.equal(await page.locator('#world-profile option').count(),3);await page.click('#world-add');
  await page.click('#world-import');assert.equal(await page.inputValue('#world-name'),'');
  await page.fill('#world-name','Cobalt Coast');await page.selectOption('#world-family','traditional');
  await page.click('#world-source summary');await page.fill('#world-repo','https://github.com/Russianranger/Server');
  await page.fill('#world-ref','4aceae18b94ffaafc08e2b17bc41cd72c77f795d');
  await capture('named-world-setup.png');await create();
  assert.equal(await page.evaluate(()=>activeProfile),'world1');assert.equal(await page.getAttribute('body','data-profile'),'traditional');
  assert.equal(await page.inputValue('#source-url'),'https://github.com/Russianranger/Server');
  await drawer();await page.click('#world-export');
  const exported=await page.evaluate(()=>fixture.exported);
  assert.deepEqual(exported,{version:1,name:'Cobalt Coast',family:'traditional',client:'rof2',repo:'https://github.com/Russianranger/Server',ref:'4aceae18b94ffaafc08e2b17bc41cd72c77f795d'});
  await page.click('#world-add');
  await page.evaluate(()=>fixture.template={version:9,name:'Unknown format',family:'traditional',client:'rof2'});
  await page.click('#world-import');assert.match(await page.textContent('#world-message'),/version 1/i);
  await page.evaluate(()=>fixture.template={version:1,name:'Hailstone Workshop',family:'traditional',client:'hailstone'});
  await page.click('#world-import');assert.equal(await page.inputValue('#world-client'),'hailstone');
  await page.evaluate(()=>{fixture.clientRunning=true;return clientRuntimeState();});
  await page.click('#world-create');await page.waitForFunction(()=>document.getElementById('world-profile').value==='world2');
  assert.equal(await page.evaluate(()=>activeProfile),'world1');assert(await page.isDisabled('#switch-profile'));
  assert.match(await page.textContent('#world-message'),/Stop the client/);
  await page.evaluate(()=>{fixture.clientRunning=false;return clientRuntimeState();});
  await Promise.all([page.waitForEvent('load'),page.click('#switch-profile')]);await idle();
  assert.equal(await page.getAttribute('body','data-game-client'),'hailstone');
  assert.match(await page.textContent('#client-import-help'),/twice/);assert(await page.isDisabled('#client-launch'));
  await drawer();await page.click('#world-add');
  await page.fill('#world-name','Hailstone Workshop');await page.click('#world-create');assert.match(await page.textContent('#world-message'),/unique/);
  await page.fill('#world-name','Outer Brood Archive');await page.selectOption('#world-family','takp');
  assert.equal(await page.locator('#world-client option').count(),1);assert(!await page.isVisible('#world-source'));
  await page.selectOption('#world-family','traditional');await page.selectOption('#world-client','tob');await create();
  await drawer();assert.equal(await page.locator('#world-profile option').count(),6);assert(await page.isDisabled('#world-add'));
  assert.equal(await page.textContent('#world-slots'),'3 of 3 additional worlds used');assert(await page.isDisabled('#client-launch'));
  await page.click('#launcher-home');await page.waitForFunction(()=>!document.getElementById('welcome').hidden);
  assert.equal(await page.locator('#welcome [data-world]').count(),6);
  // The original three and all named worlds are visible at once.
  await page.setViewportSize({width:1280,height:880});await page.evaluate(()=>scrollTo(0,0));
  await capture('named-world-switcher.png');
  await page.setViewportSize({width:393,height:852});await drawer();
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'world drawer fits on a phone');
  assert.deepEqual(errors,[]);
  console.log('PASS: named slots, template round trip, stable selection, safe switch, client-family gates and slot limit');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
