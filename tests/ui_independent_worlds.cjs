const {openTab} = require('./launcher-ui-helper.cjs');
const {chromium} = require('playwright');
const fs = require('fs'), http = require('http'), path = require('path'), assert = require('assert');
const root = path.resolve('app/src/main/assets/ui');
const server = http.createServer((req,res)=>{
  const file = req.url==='/' ? 'index.html' : req.url.slice(1);
  if(!/^[\w.-]+$/.test(file)||!fs.existsSync(path.join(root,file))) {
    res.writeHead(404);res.end();return;
  }
  res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html');
  res.end(fs.readFileSync(path.join(root,file)));
});
(async()=>{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const browser = await chromium.launch({headless:true});
  try{
    for(const family of ['traditional','takp']){
      const page=await browser.newPage({viewport:{width:900,height:540}});
      const errors=[],dialogs=[];
      page.setDefaultTimeout(7000);
      page.on('pageerror',e=>errors.push(e.stack));
      page.on('dialog',d=>{dialogs.push(d.message());return d.accept();});
      await page.addInitScript(profile=>{
        const f=window.fixture={calls:[],jobs:[],alive:true};
        const data={target:'41aa77bb',installed:'aabb1122',report:{}};
        const name=profile==='traditional'?'Traditional EQEmu':'TAKP';
        window.Trasc={call(id,op,input){setTimeout(()=>{
          const args=JSON.parse(input);f.calls.push({op,args});let result={};
          if(op==='native_state')result={profile,app_version:'0.14.0-beta',profile_label:name,installed:true,alive:f.alive,free_bytes:50e9,
            client_storage:{supported:true,access:true,installed:true,linked:!!f.linked,available:true,retained:!!f.retained}};
          if(op==='runtime_start')f.alive=true;
          if(op==='runtime_stop')f.alive=false;
          if(op==='native_files'||op==='files')result={path:'.',items:[],total:0,offset:0,limit:200,next_offset:null};
          if(op==='client_native_state')result={profile,installed:true,alive:false,busy:false};
          if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
          if(op==='state')result={profile,world_update:data,version:'0.14',running:false,
            settings:{ip:'127.0.0.1',login_port:5999,repo:'x',ref:'main',workers:2,jobs:1},
            processes:{},jobs:f.jobs,source:{commit:data.target},maps_ready:true,database_imported:true,
            binaries_ready:true,client:{imported:true,prepared:true},free_bytes:50e9};
          if(op==='world_update'||op==='world_restore'){
            result={id:op};
            f.jobs.push({id:op,operation:op,status:'done',result:{message:'done'}});
            data.installed=data.target;data.previous='point';data.created=1710101010;
            data.report={message:'World verified.',active:data.target,quest_commit:'acaa0203',schema:{tables:'verified'}};
          }
          if(op==='pick'&&args.kind==='sd-export')result={profile,token:'fixture',message:'Verified export'};
          if(op==='sd_use_export'){f.linked=f.retained=true;result={profile,message:'Linked'};}
          if(op==='sd_release'){f.retained=false;result={profile,message:'Reclaimed'};}
          if(op==='sd_internal'){f.linked=false;result={profile,message:'Internal'};}
          if(op==='world_storage_scan')result={profile,app_bytes:50e9,token:'backups',
            items:[{kind:'checkpoint',path:'old',bytes:1e9,created:1,suggested:true},{kind:'restore',path:'current',bytes:2e9,created:2}]};
          if(op==='world_storage_delete')result={removed:1e9,free_bytes:20e9};
          if(op==='profile_clear_review')result={profile,name,bytes:20e9,files:200,token:'review-'+profile};
          if(op==='profile_clear')return window.nativeReply(id,{ok:false,error:'Changed after review'});
          window.nativeReply(id,{ok:true,result});
        },4);}};
      },family);
      await page.goto('http://127.0.0.1:'+server.address().port+'/');
      const idle=()=>page.waitForFunction(()=>lastNative&&lastClientNative&&!polling&&busy===0);
      const requests=op=>page.evaluate(op=>fixture.calls.filter(v=>v.op===op).map(v=>v.args),op);
      await idle();await openTab(page,'build');await idle();
      await page.click('#world-go');await idle();
      assert(!await page.isVisible('#source-update-check'));
      const actions=await requests('world_update');
      assert(actions.length===1&&actions[0].__profile===family&&!('native_dinput8' in actions[0]));
      assert((await page.textContent('#world-report-body')).includes('Quest revision · acaa0203'));
      await page.click('#world-undo');await idle();
      const restore=(await requests('world_restore'))[0];
      assert(restore.confirmed&&restore.__profile===family&&restore.checkpoint==='point');
      await page.click('#world-storage-link');await page.click('#storage-scan');await idle();
      assert(await page.isDisabled('#storage-items input[value=current]'));
      await page.click('#storage-suggest');await page.click('#storage-review-delete');
      await page.check('#storage-consent');await page.click('#storage-remove');await idle();
      const del=(await requests('world_storage_delete'))[0];
      assert(del.__profile===family&&del.token==='backups'&&del.confirmed);
      assert.deepStrictEqual(del.paths,['old']);
      assert((await page.textContent('#launcher-version')).includes('0.14.0-beta'));
      await page.click('#sd-export');await idle();
      assert((await requests('sd_use_export'))[0].token==='fixture');
      assert(await page.isVisible('#sd-relink'));
      await page.click('#sd-release');await idle();
      assert(!await page.isVisible('#sd-release'));
      await page.click('#sd-internal');await idle();
      assert(await page.isVisible('#sd-link'));
      await page.click('#profile-clear-panel > summary');
      await page.click('#profile-clear-panel [data-guide-topic=clear-profile]');
      assert((await page.textContent('#user-guide-body')).includes('Single Profile Backup'));
      await page.click('#user-guide-close');
      await page.click('#profile-clear-review');await idle();
      const title=family==='traditional'?'Traditional EQEmu':'TAKP';
      assert(dialogs[0].includes(title));
      assert((await page.textContent('#profile-clear-summary')).includes(title));
      await page.fill('#profile-clear-word','clear');
      assert(await page.isDisabled('#profile-clear-submit'));
      await page.fill('#profile-clear-word','CLEAR');await page.click('#profile-clear-cancel');
      assert.deepStrictEqual(await requests('profile_clear'),[]);
      await page.click('#profile-clear-review');await idle();
      assert(await page.isDisabled('#profile-clear-submit'));
      await page.fill('#profile-clear-word','CLEAR');await page.click('#profile-clear-submit');await idle();
      const reset=(await requests('profile_clear'))[0];
      assert(reset.__profile===family&&reset.typed==='CLEAR'&&reset.confirmed&&reset.token==='review-'+family&&!reset.paths);
      assert(!await page.isVisible('#profile-clear-check'));
      assert.deepStrictEqual(errors,[]);
      await page.close();
      console.log('PASS update, restore, storage, guarded profile clear for '+family);
    }
  }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exit(1);});
