// Exercise the real setup, update and controller paths with Android responses stubbed.
const {chromium}=require('playwright');
const {pathToFileURL}=require('url');
const assert=require('node:assert/strict');
const url=pathToFileURL('app/src/main/assets/ui/index.html').href;
async function test(browser,profile){
 const page=await browser.newPage({viewport:{width:836,height:446}}),errors=[];
 page.setDefaultTimeout(9000);page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(profile=>{
  const f=window.fixture={profile,alive:profile!=='custom',client:false,running:false,calls:[],jobs:[],rev:0,backedUp:false,stale:false};
  const legacy={id:'scripts',group:'server',label:'Quests, plugins and opcodes',target:'quest-scan',state:'attention',detail:'Server support files: Duplicate source support filename; review configured destinations: patch_SoD.conf'};
  const opcodeRow=()=>({id:'opcodes',group:'server',target:'opcode-scan',label:'Opcodes & patches',state:'attention',checked_at:f.rev,detail:'Check the installed files.'});
  const state=()=>({profile,running:f.running,source:{commit:'local'},source_update:{deployed_revision:'example'},
   settings:{ip:'127.0.0.1',login_port:5999,repo:'local',ref:'main',workers:1,jobs:1},processes:{},jobs:f.jobs,client:{imported:true,prepared:true,files:1,bytes:100,spell_test:{state:'off'}},maps_ready:true,database_imported:true,binaries_ready:true,free_bytes:32e9,
   setup:{profile,rows:[{...legacy,label:'Quests, plugins and Lua modules',state:f.rev?'verified':'stale',recheck_with_opcodes:!f.rev,detail:'Check again.'},opcodeRow()],ready:false,events:[]},
   [profile]:{build:{deployed_valid:true},deployment:{start_allowed:true},components:{},source_ready:true}});
  const names=['patch_SoD.conf','opcodes.conf','patch_RoF2.conf'];
  function files(){
   const rows=names.map((name,i)=>({
    name,status:i===2||i===0&&f.backedUp?'matching':i===0?'changed':'missing',source:'sources/current/Release-NMS-Server/utils/patches/'+name,
    target:'server/cfg/'+name,repairable:profile==='custom',sha256:'b'.repeat(64),installed_sha256:i===1?null:'a'.repeat(64),
    ignored:profile==='custom'&&i===0?['sources/current/Release-NMS-Server/utils/EQExtractor2/EQExtractor2/patch_SoD.conf']:[]
   }));
   if(f.noSource)Object.assign(rows[0],{source:'logs/matched-release.json',repairable:false});
   return {profile,source_label:'Local source',state:'attention',files:rows,token:'review-'+f.rev,counts:{matching:f.backedUp?2:1,changed:f.backedUp?0:1,missing:1,unavailable:0},
    can_repair:profile==='custom',can_restore:f.backedUp,restore_count:f.backedUp?1:0,restore_token:f.backedUp?'backup-token':null,detail:'Review the different files.'};
  }
  function finish(op,result,error){
   const id='job'+f.jobs.length;f.jobs.push({id,operation:op,status:error?'error':'done',error,result});return {id};
  }
  window.Trasc={call(id,op,raw){
   const args=JSON.parse(raw);let result={};f.calls.push({op,args});
   if(op==='native_state')result={profile,installed:true,alive:f.alive,status:'Ready',free_bytes:32e9,setup_profiles:{[profile]:{configured:true,saved:{profile,rows:{scripts:legacy}}}}};
   else if(op==='client_native_state')result={profile,installed:true,alive:f.client,directx_installed:true,launch_options:{}};
   else if(op==='runtime_start')f.alive=true;
   else if(op==='state')result=state();
   else if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
   else if(op==='source_update_status')result={profile,source_available:true};
   else if(op==='update_checklist_scan')result=finish(op,{profile,scanned_at:10,rows:[{id:'assets',label:'Server support files',state:'attention',detail:'Review files',action:{target:'source-update-deploy'}}]});
   else if(op.startsWith('opcode_')){
    f.rev++;
    if(op==='opcode_apply'&&f.stale)result=finish(op,{},'The opcode review changed. Check the files again.');
    else{
     if(op==='opcode_apply')f.backedUp=true;
     if(op==='opcode_restore')f.backedUp=false;
     result=finish(op,files());
    }
   }
   queueMicrotask(()=>window.nativeReply(id,{ok:true,result}));
  }};
 },profile);
 await page.goto(url);
 const idle=()=>page.waitForFunction(()=>activeProfile&&lastClientNative&&lastNative&&!busy&&!polling);
 await idle();await page.evaluate(()=>window.openGuidedSetup('existing'));
 assert(await page.isVisible('#setup-opcodes'));
 await page.evaluate(()=>document.getElementById('setup-group-server').open=true);
 if(profile==='custom'){
  assert.match(await page.innerText('#setup-evidence-server'),/patch_SoD/);
  assert.match(await page.innerText('#setup-fix-scripts'),/Review opcodes/);
  await page.click('#setup-fix-scripts');
 }else await page.click('#setup-fix-opcodes');
 assert(await page.isVisible('#opcode-scan'));
 assert(await page.evaluate(()=>document.activeElement.id==='opcode-scan'&&!document.getElementById('setup-manual-server').open));
 assert.equal(await page.evaluate(()=>fixture.calls.filter(c=>/^opcode_|^(quest_sync_scan|runtime_start)$/.test(c.op)).length),0);
 await page.evaluate(()=>{window.launcherMenuController.command('accept');document.getElementById('opcode-scan').click();});
 await page.waitForSelector('#opcode-files .opcode-file');
 await idle();
 assert.equal(await page.evaluate(()=>fixture.calls.filter(c=>c.op==='opcode_scan').length),1);
 if(profile==='custom'){
  assert.match(await page.innerText('#opcode-ignored'),/EQExtractor2/);
  assert.match(await page.innerText('#opcode-files'),/server\/cfg\/patch_SoD.conf/);
  assert.equal(await page.locator('#opcode-files input').count(),2);
  assert(await page.isDisabled('#opcode-apply'));
  assert.equal(await page.locator('#opcode-files input:checked').count(),0);
  await page.locator('#opcode-files input').first().check();
  if(process.env.TRASC_CAPTURE){
   await page.evaluate(()=>window.restoreLauncherAppearance({theme:'1999'}));
   for(const [width,height] of [[836,446],[393,852],[1280,720]]){
    await page.setViewportSize({width,height});
    await page.evaluate(()=>document.getElementById('opcode-panel').scrollIntoView({block:'start'}));
    await page.screenshot({path:process.env.TRASC_CAPTURE+'/opcode-'+width+'.png'});
   }
  }
  for(const [width,height] of [[320,640],[393,852],[640,360],[836,446],[1280,720]]){
   await page.setViewportSize({width,height});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'No overflow at '+width);
  }
  await page.evaluate(async()=>{fixture.running=true;await poll();});
  assert(await page.isDisabled('#opcode-apply'));assert(await page.isEnabled('#opcode-scan'));
  await page.evaluate(async()=>{fixture.running=false;fixture.client=true;await poll();});
  assert(await page.isDisabled('#opcode-apply'));
  await page.evaluate(async()=>{fixture.client=false;await poll();});
  assert(await page.isEnabled('#opcode-apply'));
  let prompt;
  page.once('dialog',d=>{prompt=d.message();return d.dismiss();});
  await page.click('#opcode-apply');
  assert.match(prompt,/patch_SoD.conf/);assert.doesNotMatch(prompt,/opcodes.conf/);
  assert.equal(await page.evaluate(()=>fixture.calls.some(c=>c.op==='opcode_apply')),false);
  page.once('dialog',d=>d.accept());await page.click('#opcode-apply');await idle();
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='opcode_apply').args),{__profile:'custom',token:'review-1',confirm:true,files:['patch_SoD.conf']});
  assert.equal(await page.locator('#opcode-files input:checked').count(),0);
  assert(await page.isVisible('#opcode-restore'));
  page.once('dialog',d=>d.accept());await page.click('#opcode-restore');await idle();
  assert.deepEqual(await page.evaluate(()=>fixture.calls.find(c=>c.op==='opcode_restore').args),{__profile:'custom',token:'backup-token',confirm:true});
  assert(await page.isHidden('#opcode-restore'));
  await page.locator('#opcode-files input').first().check();
  await page.evaluate(()=>fixture.stale=true);
  page.once('dialog',d=>d.accept());await page.click('#opcode-apply');await idle();
  assert.match(await page.innerText('#opcode-status'),/review changed/);
  assert(await page.isHidden('#opcode-apply'));
  await page.evaluate(()=>fixture.noSource=true);
  await page.click('#opcode-scan');await idle();
  assert.equal(await page.locator('#opcode-files input[value="patch_SoD.conf"]').count(),0);
  assert.match(await page.innerText('#opcode-files'),/saved checksum/);
  assert.match(await page.innerText('#opcode-source'),/matched package/);
  await page.click('#opcode-source');assert(await page.isVisible('#matched-update-check'));
  await page.click('#setup-opcodes');assert(await page.isVisible('#opcode-scan'));
  await page.evaluate(()=>{fixture.rev++;renderReadiness();});await page.evaluate(()=>poll());
  assert.equal(await page.locator('#opcode-files input').count(),0,'Stale approval cannot outlive a new verification');
  await page.evaluate(()=>{document.getElementById('opcode-panel').open=false;tab('play');});
  assert.match(await page.innerText('#play-primary'),/Review Opcodes/);
  await page.click('#play-primary');assert(await page.isVisible('#opcode-scan'));
  await page.evaluate(()=>tab('build'));
  await page.click('#update-checklist-scan');await page.waitForSelector('#update-row-assets');
  await page.click('#update-row-assets');
  assert.equal(await page.evaluate(()=>currentTab),'setup');assert(await page.isVisible('#opcode-scan'));
 }else{
  assert.equal(await page.locator('#opcode-files input').count(),0);
  assert(await page.isHidden('#opcode-apply'));assert(await page.isHidden('#opcode-restore'));
  await page.click('#opcode-source');assert(await page.isVisible(profile==='traditional'?'#assets-git':'#takp-setup'));
 }
 assert.deepEqual(await page.evaluate(()=>fixture.calls.filter(c=>['quest_sync_apply','import_source','import_content','deploy','deploy_update','start','setup_run','matched_update_apply','takp_setup'].includes(c.op))),[]);
 assert.deepEqual(errors,[]);await page.close();
}
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{for(const profile of ['custom','traditional','takp'])await test(browser,profile);}
 finally{await browser.close();}
 console.log('PASS: opcode file review, legacy warning, controller navigation, selected-file consent, backup restore, stale protection, profile-specific tools and update links');
})().catch(e=>{console.error(e);process.exitCode=1});
