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
    const page = await browser.newPage({viewport:{width:900,height:540}});
    const errors=[];
    page.setDefaultTimeout(11000);
    page.on('pageerror',e=>errors.push(e.message));
    await page.addInitScript(()=>{
      const profile='custom';
      const f=window.fixture={calls:[],jobs:[],client:false,alive:true};
      const data={target:'b527d055',installed:'ae16ef07',report:{status:'verified'}};
      window.Trasc={call(id,op,input){setTimeout(()=>{
        const args=JSON.parse(input); f.calls.push({op,args}); let result={};
        if(op==='native_state')result={profile,installed:true,alive:f.alive,free_bytes:50e9};
        if(op==='runtime_start')f.alive=true;
        if(op==='client_native_state')result={profile,installed:true,alive:f.client,busy:false};
        if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
        if(op==='state')result={profile,world_update:data,version:'0.13',running:false,
          settings:{ip:'127.0.0.1',login_port:5999,repo:'x',ref:'main',workers:3,jobs:1},
          processes:{},jobs:f.jobs,source:{commit:'b527d055'},maps_ready:true,database_imported:true,
          binaries_ready:true,client:{imported:true,prepared:true},free_bytes:50e9};
        if(op==='world_update'||op==='world_restore'){
          result={id:op};
          f.jobs.push({id:op,operation:op,status:'done',result:{message:'done'}});
          if(op==='world_update')data.installed=data.target;
          data.previous='point';data.created=1710101010;
          data.report={message:'World started and verified.',active:'b527d055',dll:'current',
            migration:{checked:21,exceptions:0,schema:{merchantlist_temp:'in place',spell_buckets:'applied',npc_types:'in place'}},
            sql:{'2026_12_21_pet_definitions.sql':{included:true,result:'already verified'},'2026_12_22_swarm_pet_definitions.sql':{included:true,result:'applied and verified',changed_rows:12},'repair.sql':{included:true,result:'applied and verified'}},
            nms:Array.from({length:44},(_,i)=>({file:'uifiles/skin/'+i+'.xml',state:'verified'}))};
        }
        window.nativeReply(id,{ok:true,result});
      },5);}};
    });
    await page.goto('http://127.0.0.1:'+server.address().port+'/');
    const idle=()=>page.waitForFunction(()=>lastState && lastClientNative&&!polling&&busy===0);
    await idle(); await openTab(page,'build'); await idle();
    assert(await page.isVisible('#world-go'));
    assert((await page.textContent('#world-result')).includes('Play offline now'));
    assert(!await page.isVisible('#source-update-check'));
    await page.click('#world-go'); await idle();
    assert.deepStrictEqual(await page.evaluate(()=>fixture.jobs.map(x=>x.operation)),['world_update']);
    await page.click('#world-report>summary');
    const text=await page.textContent('#world-report-body');
    for(const t of ['Server checked 21 repairs','spell_buckets · applied','Temporary pets and AA ranks','Summoned pets and warders','12 rows changed','repair.sql','included','applied and verified','Client DLL','NMS client files · 44','44 of 44 match the target','43.xml'])
      assert(text.includes(t),t);
    page.once('dialog',d=>d.dismiss());
    await page.click('#world-undo');await idle();
    assert.strictEqual(await page.evaluate(()=>fixture.jobs.length),1);
    page.once('dialog',d=>d.accept());
    await page.click('#world-undo');await idle();
    const args=await page.evaluate(()=>fixture.calls.find(c=>c.op==='world_restore').args);
    assert.deepStrictEqual(args,{__profile:'custom',checkpoint:'point',confirmed:true});
    await page.evaluate(async()=>{fixture.client=true;await poll();});
    assert(await page.isDisabled('#world-go'));
    await page.click('#world-tools>summary');
    assert(await page.isVisible('#source-update-check'));
    assert.deepStrictEqual(errors,[]);
    console.log('PASS: one tap, hidden tools, independent SQL/NMS and DLL evidence, restore confirmation and client guard');
  }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exit(1);});
