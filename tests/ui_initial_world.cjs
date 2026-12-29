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
  async function scenario(profile,compile,interrupt){
    const page=await browser.newPage({viewport:{width:885,height:520}});
    page.setDefaultTimeout(18000);
    const errors=[];
    page.on('pageerror',err=>errors.push(err.message));
    await page.addInitScript(({profile,interrupt})=>{
      const f=window.fixture={calls:[],jobs:[],installed:false,alive:false,client:false,direct:false,
        sdk:false,dll:false,initial:{state:'empty'},interrupt};
      window.Trasc={call(id,op,input){setTimeout(()=>{
        const a=JSON.parse(input); f.calls.push(op);
        let result={};
        if(op==='native_state')result={profile,installed:f.installed,alive:f.alive,initial:f.initial,free_bytes:50e9,client_storage:{supported:true,access:true}};
        if(op==='runtime_install')f.installed=true;
        if(op==='runtime_start')f.alive=true;
        if(op==='client_native_state')result={profile,installed:f.client,directx_installed:f.direct,alive:false,busy:false};
        if(op==='client_runtime_online')f.client=true;
        if(op==='client_directx_online')f.direct=true;
        if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
        if(op==='state')result={profile,initial:f.initial,version:'0.15',running:false,
          settings:{ip:'127.0.0.1',login_port:5999,repo:'x',ref:'main',workers:3,jobs:1},
          processes:{},jobs:f.jobs,source:{},client:{},free_bytes:50e9};
        if(op==='pick')result={linked:a.kind==='initial-link',external:6e9,profile,token:'selected',name:'SD card game',bytes:7e9,needed:a.kind==='initial-zip'?55e9:29e9,files:5100};
        if(op==='initial_copy'){
          if(!a.confirmed||a.token!=='selected'||a.__profile!==profile)throw Error('stale selection');
          result=f.initial={state:'staged',token:a.token};
        }
        if(op==='client_dll_status')result={compiler:f.sdk,sdk:f.sdk,runtime:f.client,freshness:{staged:{state:f.dll?'current':'missing'}}};
        if(op==='client_dll_download_info')result={token:'terms',license_url:'https://example.invalid',toolset:'v142',sdk:'SDK',download_bytes:2e9,required_free_bytes:3e9};
        if(op==='client_start'){if(a.mode!=='compiler'||!f.sdk)throw Error('Unexpected launch'); f.dll=true;}
        if(op==='client_dll_download'||op==='initial_world'){
          result={id:f.jobs.length+1};let outcome={};
          if(op==='client_dll_download'){
            if(!a.accepted||a.token!=='terms')throw Error('Unapproved terms');
            f.sdk=true;
          }else{
            if(profile==='takp'&&!f.initial.account&&(a.username!=='thor'||a.password!=='fixture-only'))throw Error('Missing login');
            if(a.token!=='selected'||!a.confirmed||!f.direct||a.__profile!==profile)throw Error('Incorrect initial inputs');
            const phase=a.compile&&!f.dll?'compiler':f.interrupt?'paused':'complete';
            f.interrupt=false;outcome={state:phase,message:phase};
            f.initial={state:phase==='complete'?'complete':'resume',account:true,token:a.token,compile:a.compile,phase};
          }
          f.jobs.push({id:result.id,operation:op,status:'done',result:outcome});
        }
        window.nativeReply(id,{ok:true,result});
      },3);}};
    },{profile,interrupt});
    try{
      await page.goto('http://127.0.0.1:'+server.address().port+'/');
      const idle=()=>page.waitForFunction(()=>lastNative&&lastClientNative&&!polling&&busy===0);
      await idle();await openTab(page,'setup');await idle();
      await page.click('#setup-mode-new');
      assert(await page.isVisible('#initial-folder'));
      assert(!await page.isVisible('#setup-step-list'));
      assert(await page.isDisabled('#initial-build'));
      await page.click('#initial-manual');assert(await page.isVisible('#setup-step-list'));
      await page.click('#initial-manual');
      await page.click('#initial-zip');await idle();
      assert(await page.isDisabled('#initial-build'));
      await page.click('#initial-folder');await idle();
      if(!compile){
        await page.click('#initial-link');await idle();
        assert((await page.textContent('#initial-selection')).includes('on card'));
      }
      if(profile==='takp'){await page.fill('#initial-user','thor');await page.fill('#initial-password','fixture-only');}
      if(profile==='custom'&&!compile)await page.uncheck('#initial-compile');
      await page.click('#initial-build');
      if(compile){
        await page.waitForSelector('#initial-accept');
        assert(!await page.evaluate(()=>fixture.calls.includes('client_dll_download')));
        await page.click('#initial-accept');
      }
      await idle();
      if(interrupt){
        assert((await page.textContent('#initial-build')).includes('Resume'));
        await page.click('#initial-build');await idle();
      }
      const result=await page.evaluate(()=>({calls:fixture.calls,state:fixture.initial.state,saved:JSON.stringify(localStorage)+JSON.stringify(sessionStorage)}));
      assert.equal(result.state,'complete');
      assert(!result.saved.includes('fixture-only'));
      assert(!await page.isVisible('#initial-world'));
      for(const key of ['runtime_install','initial_copy','client_runtime_online','client_directx_online'])
        assert.equal(result.calls.filter(x=>x===key).length,1,key);
      assert.equal(result.calls.filter(x=>x==='client_start').length,compile?1:0);
      assert.deepEqual(errors,[]);
      console.log('PASS initial',profile,compile?'compile':'automatic',interrupt?'resume':'continuous');
    }catch(e){
      console.error(profile,errors,await page.evaluate(()=>[fixture.initial,fixture.calls.slice(-12),document.querySelector('#initial-status')?.textContent]));
      throw e;
    }finally{await page.close();}
  }
  try{
    await Promise.all([scenario('traditional',false,true),scenario('custom',true,false),
      scenario('custom',false,false),scenario('takp',false,false)]);
  }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exit(1);});
