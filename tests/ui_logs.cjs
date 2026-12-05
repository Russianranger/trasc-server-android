const {openTab}=require('./launcher-ui-helper.cjs');
const {chromium}=require('playwright');
const fs=require('fs'),http=require('http'),path=require('path'),assert=require('assert');
const root=path.resolve('app/src/main/assets/ui');
const server=http.createServer((req,res)=>{
 const name=req.url==='/'?'index.html':req.url.slice(1);if(!/^[\w.-]+$/.test(name)){res.writeHead(404).end();return;}
 try{res.setHeader('Content-Type',name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':name.endsWith('.webp')?'image/webp':name.endsWith('.ttf')?'font/ttf':'text/html');res.end(fs.readFileSync(path.join(root,name)));}catch{res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 try{
  for(const profile of ['custom','traditional','takp']){
   const page=await browser.newPage({viewport:{width:412,height:915}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.addInitScript(profile=>{
    const entries=[['world.log','server',true],['server/zone/gfaydark_123.log','server',false],['client-wine.log','client',true],['client/Logs/dbg.txt','client',false],['server-build.log','build',true],['client-compiler.log','build',false],['control.log','launcher',true],['operation.log','launcher',false],['notes.txt','misc',true]].map(([name,category,active])=>({name,category,active,size:123,modified_ms:Date.now()}));
    const f=window.fixture={profile,entries,calls:[],hold:false};
    window.Trasc={call(id,op,input){const args=JSON.parse(input);f.calls.push({op,args});setTimeout(()=>{
     let result={};
     if(op==='native_state')result={profile:f.profile,installed:true,alive:false,status:'Runtime stopped'};
     if(op==='client_native_state')result={profile:f.profile,installed:true,alive:false,status:'Client stopped'};
     if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
     if(op==='log_retention')result={count:5};
     if(op==='logs')result={profile:f.profile,entries:structuredClone(f.entries),text:args.name?f.profile+' output: '+args.name+' '+f.suffix:''};
     if(op==='logs'&&f.hold){f.hold=false;f.release=()=>window.nativeReply(id,{ok:true,result});return;}
     window.nativeReply(id,{ok:true,result});
    },5);}};
   },profile);
   await page.goto('http://127.0.0.1:'+server.address().port);await page.waitForFunction(()=>activeProfile!==null);await openTab(page,'logs');
   await page.waitForFunction(()=>document.getElementById('log-output').textContent.includes('world.log'));
   assert.equal(await page.locator('[data-log-category="active"] .log-count').textContent(),'5');
   assert.deepEqual(await page.locator('#log-name optgroup').evaluateAll(nodes=>nodes.map(n=>n.label)),['Server logs','Client logs','Build logs','Launcher logs','Misc logs']);
   for(const [category,name,count]of [['server','server/zone/gfaydark_123.log',2],['client','client/Logs/dbg.txt',2],['build','client-compiler.log',2],['launcher','operation.log',2],['misc','notes.txt',1]]){
    await page.click('[data-log-category="'+category+'"]');await page.selectOption('#log-name',name);
    await page.waitForFunction(name=>document.getElementById('log-output').textContent.includes(name),name);
    assert.equal(await page.locator('#log-name option').count(),count);
    assert((await page.textContent('#log-selection-status')).toLowerCase().includes(category+' logs'));
   }
   // An out-of-order reply must not reopen another category or replace its text.
   await page.evaluate(()=>{fixture.hold=true;logs(true);});await page.waitForFunction(()=>!!fixture.release);
   await page.click('[data-log-category="build"]');await page.waitForFunction(()=>document.getElementById('log-output').textContent.includes('server-build.log'));
   await page.evaluate(()=>fixture.release());assert((await page.textContent('#log-output')).includes('server-build.log'));
   await page.click('[data-log-category="active"]');await page.selectOption('#log-name','client-wine.log');
   await page.waitForFunction(()=>document.getElementById('log-output').textContent.includes('client-wine.log'));
   await page.evaluate(async()=>{fixture.entries.forEach(e=>e.active=false);await logs(false);});
   assert.equal(await page.locator('[data-log-category="active"] .log-count').textContent(),'0');
   assert(await page.locator('#log-empty').isVisible());
   assert.equal(await page.locator('#log-name optgroup').getAttribute('label'),'Last viewed · no recent writes');
   assert((await page.textContent('#log-selection-status')).includes('No recent writes'));
   // Pause affects output only; activity counts continue to refresh.
   await page.uncheck('#follow-log');const old=await page.textContent('#log-output');
   await page.evaluate(async()=>{fixture.entries.find(e=>e.name==='notes.txt').active=true;fixture.suffix='changed';await logs(false);});
   assert.equal(await page.textContent('#log-output'),old);assert.equal(await page.locator('[data-log-category="active"] .log-count').textContent(),'1');
   await page.click('#refresh-log');await page.waitForFunction(()=>document.getElementById('log-output').textContent.includes('changed'));
   await page.evaluate(async()=>{fixture.entries=fixture.entries.filter(e=>e.category!=='build');await logs(false);});
   await page.click('[data-log-category="build"]');assert(await page.locator('#log-name').isDisabled());assert(await page.locator('#log-empty').isVisible());
   assert(!(await page.evaluate(()=>fixture.calls.some(c=>c.op==='runtime_start'||c.op==='state'))),'Logs work without starting or polling the server');
   assert(await page.evaluate(()=>fixture.calls.filter(c=>c.op==='logs').every(c=>c.args.__profile===fixture.profile)),'Every request belongs to selected profile');
   await page.click('[data-log-category="active"]');await page.evaluate(async()=>{fixture.entries.forEach(e=>e.active=true);await logs(true);});
   for(const viewport of [{width:412,height:915},{width:1280,height:720}]){
    await page.setViewportSize(viewport);await page.locator('.log-reader').scrollIntoViewIfNeeded();
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No horizontal page overflow');
    await page.evaluate(()=>document.fonts.ready);
    fs.mkdirSync('ui-reports',{recursive:true});await page.screenshot({path:`ui-reports/logs-${profile}-${viewport.width}.png`,fullPage:true});
   }
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS: all-profile log categories, Active grouping/expiry, quiet selection, paused output, stale replies, empty states and mobile/Thor layouts');
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exit(1);});
