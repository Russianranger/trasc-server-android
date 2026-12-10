const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {openWorldDrawer}=require('./launcher-ui-helper.cjs');
const root=path.resolve('app/src/main/assets/ui');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1080,height:700},hasTouch:true});
  page.setDefaultTimeout(12000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('http://launcher.local/**',route=>{
   const name=new URL(route.request().url()).pathname.slice(1)||'index.html';
   return /^[\w.-]+$/.test(name)&&fs.existsSync(path.join(root,name))?route.fulfill({path:path.join(root,name)}):route.fulfill({status:404});
  });
  await page.addInitScript(()=>{
   const f=window.fixture={calls:[],jobs:[],runtime:false,fileState:{},fingerprint:null,hold:false};
   const recipe=f.recipe={version:2,name:'Cobalt Coast',family:'traditional',client:'rof2',
    requirements:{files:[{id:'peq',kind:'database',label:'Cobalt Coast database',filename:'cobalt-peq.zip',sha256:'a'.repeat(64)},
     {id:'terrain',kind:'maps',label:'Classic zone maps',filename:'coast-maps.zip',sha256:'b'.repeat(64),url:'https://example.org/coast-maps.zip'}],
    client_builds:[{label:'RoF2 September release',sha256:'c'.repeat(64)}]}};
   const worlds=JSON.parse(localStorage.worlds||'[]'), profile=localStorage.chosen||'custom';
   const current=worlds.find(w=>w.id===profile),guided=JSON.parse(localStorage.guidedFixture||'null');
   if(guided){
    f.runtime=true;
    for(const item of current.requirements.files)f.fileState[item.id]='applied';
    f.setup={profile,rows:[],events:[]};
    if(guided.resume)f.setup.plan={profile,state:'paused',completed:1,steps:[{operation:'takp_setup',label:'Prepare world'},
     {operation:'deploy',label:'Deploy server'}]};
   }
   const state=()=>({profile,settings:{ip:'127.0.0.1',login_port:5999,jobs:1,workers:1},source:{commit:'a'.repeat(40)},
    processes:{},jobs:f.jobs.slice(),traditional:{build:{runtime_ready:true,build_allowed:true},deployment:{},components:{}},client:{},free_bytes:40e9,
    ...(guided&&{database_imported:true,client:{imported:true},setup:f.setup,
      takp:{build:{},deployment:{},components:Object.fromEntries(['maps','quests','assets'].map(kind=>[kind,{imported:kind!==guided.missing}]))}})});
   window.Trasc={call(id,op,raw){
    const args=JSON.parse(raw);f.calls.push({op,args});
    function reply(result){queueMicrotask(()=>nativeReply(id,{ok:true,result}));}
    const entries=worlds.find(w=>w.id===profile)?.requirements||recipe.requirements;
    if(op==='native_state')return reply({profile,world_profiles:worlds,profile_family:current?.family||'custom',
      alive:f.runtime,installed:f.runtime,status:'Ready',setup_profiles:{},free_bytes:40e9});
    if(op==='client_native_state')return reply({profile,installed:true,alive:false,directx_installed:true,launch_options:{}});
    if(op==='state')return reply(state());
    if(op==='setup_scan'||op==='setup_plan'){
     const result=op==='setup_scan'?f.setup:(f.setup.plan={profile,state:'reviewed',token:'review-token',completed:0,
      steps:(args.tasks||[{operation:'deploy'}]).map(t=>({operation:t.operation,label:t.operation}))});
     const j={id:String(f.jobs.length+1),operation:op,status:'done',result};f.jobs.push(j);return reply(j);
    }
    if(op==='controller_state')return reply({layers:[{name:'Main',bindings:{}}],sources:[],actions:[]});
    if(op==='profile_template_open')return reply({template:recipe});
    if(op==='profile_create'){const {__profile,...fields}=args;worlds.push({...fields,id:'world1'});localStorage.worlds=JSON.stringify(worlds);return reply({id:'world1'});}
    if(op==='profile_switch'){localStorage.chosen=args.profile;return reply({profile:args.profile});}
    if(op==='profile_template_save'){f.saved=args.template;return reply({saved:true});}
    if(op==='pick'){
     if(args.kind==='template-fingerprint'){
      if(f.hold){f.fingerprint=()=>reply({filename:'stale.zip',sha256:'d'.repeat(64)});return;}
      return reply(f.picked||{cancelled:true});
     }
     return reply(f.cancel?{cancelled:true}:{file:'picked.zip'});
    }
    if(op==='template_inputs_status')return reply({profile,
     inputs:entries.files.map(row=>({...row,state:f.fileState[row.id]||'missing',cached:!!f.fileState[row.id],
      replace_required:row.id==='peq',database_choices:row.id==='peq'?[{id:'seed1',label:'First database'},{id:'seed2',label:'Cobalt database'}]:[]})),
     client:{state:'mismatch',message:'Installed executable differs from the supported builds.',fingerprint:'f'.repeat(64),builds:entries.client_builds}});
    if(['template_input_import','template_input_apply','template_input_download'].includes(op)){
     f.fileState[args.id]=op==='template_input_apply'?'applied':'available';
     const job={id:String(f.jobs.length+1),operation:op,status:'done',result:{message:'File checked'}};f.jobs.push(job);return reply(job);
    }
    return reply({});
   }};
  });
  const idle=()=>page.waitForFunction(()=>typeof activeProfile!=='undefined'&&activeProfile&&lastNative&&lastClientNative&&!polling&&!busy&&!worldEditorBusy);
  const screenshot=async name=>{
   const dir=process.env.TRASC_CAPTURE||'ui-reports';fs.mkdirSync(dir,{recursive:true});
   await page.evaluate(()=>document.fonts.ready);await page.screenshot({path:path.join(dir,name)});
  };
  await page.goto('http://launcher.local/');await idle();
  await openWorldDrawer(page);await page.click('#world-add');
  await page.click('#world-import');await idle();
  assert.equal(await page.inputValue('#world-name'),'Cobalt Coast');
  assert(await page.locator('#template-editor').evaluate(node=>node.open));
  assert.equal(await page.locator('#template-editor-files .template-entry').count(),2);
  const first=page.locator('#template-editor-files .template-entry').first();
  await first.locator('summary').click();
  await first.getByRole('button',{name:'Read file checksum'}).click();await idle();
  assert.equal(await first.locator('[data-field="sha256"]').inputValue(),'a'.repeat(64),'cancel keeps original digest');
  await page.evaluate(()=>fixture.picked={filename:'cobalt-release.zip',sha256:'e'.repeat(64)});
  await first.getByRole('button',{name:'Read file checksum'}).click();await idle();
  assert.equal(await first.locator('[data-field="filename"]').inputValue(),'cobalt-release.zip');
  await first.locator('summary').click();
  await page.click('#template-add-build');
  const extra=page.locator('#template-editor-builds .template-entry').last();
  await page.evaluate(()=>fixture.hold=true);await extra.getByRole('button',{name:'Read executable checksum'}).click();
  await page.waitForFunction(()=>fixture.fingerprint);
  await page.evaluate(()=>{templateEditor.write(fixture.recipe.requirements);fixture.fingerprint();});await idle();
  assert.equal(await first.locator('[data-field="sha256"]').inputValue(),'a'.repeat(64),'late picker cannot overwrite newly imported rows');
  await page.locator('#template-editor').scrollIntoViewIfNeeded();await screenshot('template-review.png');
  await Promise.all([page.waitForEvent('load'),page.click('#world-create')]);await idle();
  assert.equal(await page.evaluate(()=>activeProfile),'world1');
  await openWorldDrawer(page);await page.click('#world-export');await idle();
  assert.deepEqual(await page.evaluate(()=>fixture.saved),await page.evaluate(()=>fixture.recipe));
  await page.click('#world-toggle');
  await page.evaluate(()=>templateSetup.open());
  assert.match(await page.textContent('#template-checklist-status'),/Open the server runtime/);
  assert.equal(await page.locator('#template-required-files .template-file').count(),2);
  assert(!(await page.evaluate(()=>fixture.calls.some(x=>x.op==='template_inputs_status'))),'preview is available offline with closed runtime');
  await page.click('#template-checklist [data-guide-topic="world-template"]');
  assert.match(await page.textContent('#user-guide-heading'),/template/i);await page.click('#user-guide-close');
  await page.evaluate(()=>{fixture.runtime=true;return poll();});
  const db=page.locator('[data-template-id="peq"]'),maps=page.locator('[data-template-id="terrain"]');
  await db.locator('[data-template-action="import"]').waitFor();
  assert.match(await page.textContent('#template-supported-clients'),/differs from/);
  await page.evaluate(()=>fixture.cancel=true);await db.locator('[data-template-action="import"]').click();await idle();
  assert(!(await page.evaluate(()=>fixture.calls.some(x=>x.op==='template_input_import'))),'cancel never imports a file');
  await maps.locator('[data-template-action="download"]').click();await maps.locator('[data-template-action="review"]').waitFor();await idle();
  assert(!(await page.evaluate(()=>fixture.calls.some(x=>x.op==='template_input_apply'))),'downloading only verifies');
  await page.evaluate(()=>document.querySelector('#template-checklist').scrollIntoView({block:'start'}));
  await screenshot('template-requirements.png');
  await page.evaluate(()=>fixture.cancel=false);await db.locator('[data-template-action="import"]').click();
  await db.locator('[data-template-action="review"]').click();
  assert(await db.locator('[data-template-action="apply"]').isDisabled());
  await db.locator('select').selectOption('seed2');await db.getByRole('button',{name:'Replace & apply'}).click();
  await page.waitForFunction(()=>document.querySelector('[data-template-id="peq"] .template-applied'));
  const call=await page.evaluate(()=>fixture.calls.find(x=>x.op==='template_input_apply'));
  assert.deepEqual(call.args,{id:'peq',confirm:true,selection:'seed2',replace:true,__profile:'world1'});
  await page.setViewportSize({width:393,height:852});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'template panel fits the handset');
  async function reviewed({declared='maps',missing='',resume=false,client='takp'}={}){
   await page.evaluate(({declared,missing,resume,client})=>{
    const takp=client==='takp',f=fixture.recipe;
    const world={...f,id:'world1',family:takp?'takp':'traditional',client,requirements:{
     files:[{...f.requirements.files[takp?1:0],kind:takp?declared:'database'}],client_builds:[]}};
    localStorage.worlds=JSON.stringify([world]);localStorage.chosen='world1';
    localStorage.guidedFixture=JSON.stringify({missing,resume});
   },{declared,missing,resume,client});
   await page.reload();await idle();await page.evaluate(()=>openGuidedSetup('new'));
   await page.click('#setup-next');await page.waitForFunction(()=>!busy&&fixture.calls.some(c=>c.op==='setup_plan'));
   return page.evaluate(()=>fixture.calls.find(c=>c.op==='setup_plan').args);
  }
  for(const [declared,missing] of [['quests','maps'],['maps','quests'],['maps','assets']]){
   const args=await reviewed({declared,missing});
   assert.equal(args.tasks.filter(t=>t.operation==='takp_setup').length,1,'Prepare the missing '+missing+' with an existing pinned source.');
   assert(!args.tasks.some(t=>t.operation==='import_content'||t.operation==='import_maps'),'Use the TAKP adapter for default content.');
  }
  assert(!(await reviewed()).tasks.some(t=>t.operation==='takp_setup'),'Preserve existing verified components.');
  assert.deepEqual(await reviewed({resume:true}),{resume:true,guided:true,__profile:'world1'},'Resume only the saved tasks.');
  for(const client of ['hailstone','tob']){
   const args=await reviewed({client});
   assert(!args.tasks.some(t=>t.operation==='import_database'),'Preserve the applied template database.');
   assert.equal(args.tasks.some(t=>t.operation==='prepare_client'),client==='hailstone','Preserve the selected client adapter.');
  }
  assert.deepEqual(errors,[]);
  console.log('PASS template authoring and preview, SHA picker, world export, offline setup, explicit replacement and client checks');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
