const {switchWorld,openControls,openWorldDrawer,openTab,openClientOptions,revealControl}=require('./launcher-ui-helper.cjs');
const {chromium}=require('playwright');
const fs=require('fs'),http=require('http'),path=require('path'),assert=require('assert');
const root=path.resolve('app/src/main/assets/ui');
const server=http.createServer((req,res)=>{
 const name=req.url==='/'?'index.html':req.url.slice(1);
 if(!/^[\w.-]+$/.test(name)){res.writeHead(404);res.end();return;}
 try{const types={js:'text/javascript',css:'text/css',svg:'image/svg+xml',webp:'image/webp',ttf:'font/ttf',html:'text/html'};res.setHeader('Content-Type',types[name.split('.').pop()]||'application/octet-stream');res.end(fs.readFileSync(path.join(root,name)));}catch{res.writeHead(404);res.end();}
});
const key='trasc.launcher.theme';
const scenes=['play','theme','appearance','bots','setup','server','gameplay','build','spire','fixes','database','client','files','logs'];
const themeImages={
 necromancer:{play:'crypt',theme:'crypt',appearance:'ritual',bots:'grimoire',setup:'crypt',server:'crypt',gameplay:'ritual',fixes:'ritual',spire:'grimoire',database:'grimoire',build:'ossuary',client:'ossuary',files:'ossuary',logs:'ossuary'},
 monk:{play:'temple',theme:'temple',appearance:'combat',bots:'meditation',setup:'temple',server:'temple',gameplay:'combat',fixes:'combat',spire:'meditation',database:'meditation',build:'dojo',client:'dojo',files:'dojo',logs:'dojo'},
 '1999':{play:'gates',theme:'gates',setup:'gates',server:'gates',gameplay:'wilds',appearance:'wilds',client:'wilds',spire:'spellbook',database:'spellbook',bots:'spellbook',logs:'spellbook',build:'dragon',files:'dragon',fixes:'dragon'}
};
const sceneImage=(theme,scene)=>`theme-${theme}-${themeImages[theme][scene]}.webp`;
const screenshotRoot=process.env.THEME_SCREENSHOT_DIR;
if(screenshotRoot)fs.mkdirSync(screenshotRoot,{recursive:true});
function contrast(a,b){const l=c=>c.slice(0,3).map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0),x=l(a),y=l(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.fixture={profile:localStorage.profile||'custom',calls:[],jobs:[]};
   // Count invocations immediately, independent of delayed bridge replies.
   window.Trasc={call(id,op,input){
    const f=fixture,a=JSON.parse(input);f.calls.push({op,a});
    setTimeout(()=>{let result={};
    if(op==='native_state')result={profile:f.profile,installed:true,alive:false,status:'Runtime stopped',free_bytes:50e9};
    else if(op==='client_native_state')result={profile:f.profile,installed:true,alive:false,busy:false,status:'Stopped',launch_options:{resolution:'1280x720',native_d3dx:true}};
    else if(op==='profile_switch'){localStorage.profile=a.profile;f.profile=a.profile;result={profile:f.profile};}
    else if(op==='controller_state')result={sources:[],actions:[],layers:[{name:'Main',bindings:{}}],deadzone:.2,sensitivity:700};
    else if(op==='native_files'||op==='files')result={path:'.',items:[],total:0,offset:0,next_offset:null};
    else if(op==='logs')result={text:'Theme fixture log',names:['control.log']};
    else if(op==='log_retention')result={count:5};
    else if(op==='state')result={profile:f.profile,running:false,settings:{ip:'127.0.0.1',login_port:5999,repo:'https://github.com/Russianranger/Server',ref:'main',workers:3,jobs:1},processes:{},jobs:f.jobs,client:{imported:true},traditional:{components:{},build:{},deployment:{}},free_bytes:50e9};
    else{result={id:String(f.jobs.length+1),operation:op,status:'done',result:op==='spire_catalog'?{entities:[]}:{}};f.jobs.push(result);}
    window.nativeReply(id,{ok:true,result});
   },5);}};
  });
  const url=`http://127.0.0.1:${server.address().port}/`;
  await page.goto(url);await openTab(page,'setup');await page.waitForFunction(()=>!document.getElementById('world-profile').disabled);
  assert.equal(await page.getAttribute('body','data-launcher-theme'),'default');
  await openWorldDrawer(page);
  assert.equal(await page.locator('#launcher-theme').count(),1,'There is a single theme picker');
  assert(!await page.isVisible('#launcher-theme'),'Opening the world drawer does not expose appearance preferences');
  assert.equal(await page.locator('#profile-drawer #launcher-theme').count(),0);
  await openTab(page,'theme');
  assert(await page.isVisible('#theme #launcher-theme'));
  assert.equal(await page.getAttribute('#settings-theme','aria-current'),'page');
  assert.equal(await page.getAttribute('#launcher-theme','aria-describedby'),'launcher-theme-status');
  const appearance=()=>page.evaluate(()=>['body','.card','nav','.runtime-toolbar','.overview','input','button'].map(selector=>{const s=getComputedStyle(document.querySelector(selector));return [selector,s.color,s.background,s.borderColor,s.borderRadius,s.fontFamily];}));
  const original=await appearance();
  await page.evaluate(()=>localStorage.setItem('unrelated.preference','keep me'));
  // Compare the actual input/change events, not the time between two
  // Playwright commands, which can span a scheduled native status poll.
  await page.evaluate(()=>{
   const snapshot=()=>({calls:fixture.calls.length,resolution:document.getElementById('client-resolution').value,d3dx:document.getElementById('client-native-models').checked});
   const control=document.getElementById('launcher-theme');
   control.addEventListener('input',()=>{fixture.before=snapshot();},{capture:true,once:true});
   control.addEventListener('change',()=>{fixture.after=snapshot();},{once:true});
  });
  await page.selectOption('#launcher-theme','necromancer');
  const {before,after}=await page.evaluate(()=>({before:fixture.before,after:fixture.after}));
  assert(before&&after,'Both real selector events were observed');
  assert.deepEqual(after,before,'Appearance does not invoke native operations or change client choices');
  assert.equal(await page.evaluate(k=>localStorage.getItem(k),key),'necromancer');
  await page.reload();await page.waitForFunction(()=>!document.getElementById('world-profile').disabled);
  assert.equal(await page.inputValue('#launcher-theme'),'necromancer');
  await switchWorld(page,'traditional');
  await page.waitForFunction(()=>document.body.dataset.profile==='traditional');
  assert.equal(await page.inputValue('#launcher-theme'),'necromancer','Theme survives real profile-switch reload');
  for(const theme of ['necromancer','monk','1999']){
   await openTab(page,'theme');
   const selection=await page.evaluate(value=>{
    const snapshot=()=>({calls:fixture.calls.length,resolution:document.getElementById('client-resolution').value,d3dx:document.getElementById('client-native-models').checked});
    const before=snapshot(),select=document.getElementById('launcher-theme');
    select.value=value;select.dispatchEvent(new Event('change',{bubbles:true}));
    return {before,after:snapshot()};
   },theme);
   assert.deepEqual(selection.after,selection.before,`${theme}: changing appearance invokes no native operation and preserves client choices`);
   assert.equal(await page.evaluate(k=>localStorage.getItem(k),key),theme,`${theme}: selection is saved`);
   await page.reload();await page.waitForFunction(()=>!document.getElementById('world-profile').disabled);
   assert.equal(await page.inputValue('#launcher-theme'),theme,`${theme}: selection survives reopening`);
   const artwork=[...new Set(scenes.map(scene=>sceneImage(theme,scene)))];
   assert.equal(artwork.length,4,`${theme}: scenes use four distinct artworks`);
   const loaded=await page.evaluate(files=>Promise.all(files.map(file=>new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve({file,width:image.naturalWidth,height:image.naturalHeight});image.onerror=()=>reject(Error(`Artwork failed to load: ${file}`));image.src=file;}))),artwork);
   assert(loaded.every(image=>image.width>0&&image.height>0),'Referenced artwork is packaged and decodes in Chromium');
   await openTab(page,'setup');
   await openWorldDrawer(page);await openControls(page);
   const frames=await page.evaluate(()=>['.card','.runtime-toolbar','.profile-selector','.primary-nav','.secondary-nav','#setup-guide'].map(selector=>{
    const element=document.querySelector(selector),frame=getComputedStyle(element,'::after'),box=element.getBoundingClientRect();
    return {selector,source:frame.borderImageSource,pointerEvents:frame.pointerEvents,width:frame.borderImageWidth,radius:getComputedStyle(element).borderTopLeftRadius,borderColor:getComputedStyle(element).borderTopColor,shadow:getComputedStyle(element).boxShadow,boxWidth:box.width};
   }));
   for(const frame of frames){
    assert.equal(frame.source.includes('theme-necromancer-bones.webp'),theme==='necromancer',`${theme}: bones are scoped to Necromancer ${frame.selector}`);
    if(theme==='necromancer'){
     assert.equal(frame.pointerEvents,'none','Decorative bones never intercept controls');
     assert.equal(frame.borderColor,'rgba(0, 0, 0, 0)','Bones replace the old border line');
     assert(!frame.shadow.includes('inset'),'No old inset frame remains beneath the bones');
    }
    if(theme==='1999'&&frame.selector!=='.secondary-nav')assert.equal(frame.radius,'2px','1999 uses squared classic frames on '+frame.selector);
   }
   if(theme==='necromancer')assert(await page.evaluate(()=>new Promise(resolve=>{const img=new Image();img.onload=()=>{const canvas=document.createElement('canvas');canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);resolve(img.naturalWidth>=512&&img.naturalHeight===img.naturalWidth&&ctx.getImageData(img.naturalWidth/2,img.naturalHeight/2,1,1).data[3]===0);};img.onerror=()=>resolve(false);img.src='theme-necromancer-bones.webp';})),'Textured bone frame decodes offline with a transparent center');
   const colors=await page.evaluate(()=>{
    const s=getComputedStyle(document.body),canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
    const color=name=>{ctx.clearRect(0,0,1,1);ctx.fillStyle=s.getPropertyValue(name).trim();ctx.fillRect(0,0,1,1);return [...ctx.getImageData(0,0,1,1).data];};
    return Object.fromEntries(['--bg','--text','--muted','--green','--theme-muted','--theme-card','--theme-surface','--theme-header','--theme-button','--theme-button-edge','--theme-button-text','--theme-secondary','--gold'].map(n=>[n,color(n)]));
   });
   for(const text of ['--text','--muted','--green','--theme-muted'])for(const bg of ['--theme-card','--theme-surface','--theme-header'])assert(contrast(colors[text],colors[bg])>=4.5,`${theme}: readable ${text} on ${bg}`);
   for(const bg of ['--theme-button','--theme-button-edge'])assert(contrast(colors['--theme-button-text'],colors[bg])>=4.5,`${theme}: readable primary button`);
   assert(contrast(colors['--gold'],colors['--theme-surface'])>=3,`${theme}: visible focus color`);
   if(theme==='necromancer'){
    assert(colors['--bg'].slice(0,3).every(v=>v<=12),'Necromancer base is near black');
    for(const name of ['--theme-button','--theme-button-edge'])assert(colors[name][0]>=colors[name][1]*2&&colors[name][0]>=colors[name][2]*2,'Necromancer primary actions use dark red');
   }else if(theme==='monk'){
    for(const name of ['--bg','--theme-card','--theme-surface','--theme-header','--theme-secondary'])assert(colors[name][2]>colors[name][1]&&colors[name][1]>colors[name][0],`Monk: ${name} uses sea blue`);
    const coral=colors['--gold'];assert(coral[0]>=220&&coral[1]>=120&&coral[2]>=120&&coral[0]>coral[1]+40&&coral[0]>coral[2]+40,'Monk accents use light coral red');
   }
   if(theme==='1999'){
    const bronze=colors['--gold'];assert(bronze[0]>bronze[1]&&bronze[1]>bronze[2],'1999 uses warm bronze accents');
    assert.deepEqual(await page.evaluate(()=>window.launcherAppearanceSnapshot()),{theme:'1999'},'1999 can be captured for native backups');
   }
   for(const profile of ['traditional','custom','takp']){
    await page.waitForFunction(()=>!document.getElementById('world-profile').disabled);
    if(await page.getAttribute('body','data-profile')!==profile){
     await switchWorld(page,profile);
     await page.waitForFunction(p=>document.body.dataset.profile===p,profile);
     await page.waitForFunction(()=>!document.getElementById('world-profile').disabled);
    }
    await openWorldDrawer(page);
    assert.equal(await page.inputValue('#launcher-theme'),theme,'Art theme persists across all profiles');
    for(const scene of scenes.filter(scene=>profile!=='takp'||scene!=='spire')){
     await openTab(page,scene);
     assert.equal(await page.getAttribute('body','data-scene'),scene);
     const layers=await page.evaluate(()=>({scene:getComputedStyle(document.body).getPropertyValue('--scene-image'),backdrop:getComputedStyle(document.body,'::before').backgroundImage,hero:getComputedStyle(document.querySelector(document.body.dataset.scene==='play'?'.readiness-hero':'.overview')).backgroundImage}));
     for(const layer of Object.values(layers))assert(layer.includes(sceneImage(theme,scene)),`${theme}/${profile}: scene artwork appears in background and hero on ${scene}`);
     if(screenshotRoot&&['play','setup','gameplay','build','bots'].includes(scene)){
      await page.evaluate(()=>window.scrollTo(0,0));
      await page.screenshot({path:path.join(screenshotRoot,`${theme}-${profile}-${scene}-desktop.png`)});
      if(profile==='custom'&&scene==='setup')await page.locator('.card:visible').first().screenshot({path:path.join(screenshotRoot,`${theme}-setup-card.png`)});
     }
    }
    await openTab(page,'theme');
    await page.locator('#launcher-theme').focus();
    assert.equal(await page.locator('#launcher-theme').evaluate(e=>getComputedStyle(e).outlineWidth),'2px');
    await page.setViewportSize({width:375,height:812});
    for(const scene of scenes.filter(scene=>profile!=='takp'||scene!=='spire')){
     await openTab(page,scene);
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${theme}/${profile}: no page overflow on ${scene}`);
    }
    await openTab(page,'theme');
    for(const width of [375,320]){
     await page.setViewportSize({width,height:812});
     for(const id of ['launcher-theme','world-profile','switch-profile']){
      const geometry=await page.locator(`#${id}`).boundingBox();assert(geometry.height>=44&&geometry.x>=0&&geometry.x+geometry.width<=width,`${theme}/${profile}: ${id} stays visible and touch-sized at ${width}px`);
     }
    }
    if(screenshotRoot){
     await page.setViewportSize({width:390,height:844});
     for(const scene of ['play','setup']){
      await openTab(page,scene);await page.evaluate(()=>window.scrollTo(0,0));
      await page.screenshot({path:path.join(screenshotRoot,`${theme}-${profile}-${scene}-mobile.png`)});
     }
    }
    await page.setViewportSize({width:1280,height:720});
   }
  }
  await openTab(page,'theme');await page.selectOption('#launcher-theme','default');
  await page.waitForFunction(()=>!document.getElementById('world-profile').disabled);
  if(await page.getAttribute('body','data-profile')!=='custom'){
   await switchWorld(page,'custom');
   await page.waitForFunction(()=>document.body.dataset.profile==='custom');
  }
  await openTab(page,'theme');await openWorldDrawer(page);
  assert.deepEqual(await appearance(),original,'Default restores the original artwork and component appearance');
  if(screenshotRoot){await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(screenshotRoot,'default-custom-desktop.png')});}
  assert.equal(await page.evaluate(()=>localStorage.getItem('unrelated.preference')),'keep me');
  await page.evaluate(k=>localStorage.setItem(k,'untrusted-value'),key);await page.reload();
  assert.equal(await page.inputValue('#launcher-theme'),'default','Unknown saved choices fall back safely');
  const blocked=await browser.newPage();
  await blocked.addInitScript(()=>Object.defineProperty(window,'localStorage',{get(){throw Error('Storage blocked');}}));
  await blocked.goto(url);await openTab(blocked,'theme');await blocked.selectOption('#launcher-theme','monk');
  assert.equal(await blocked.getAttribute('body','data-launcher-theme'),'monk');
  assert((await blocked.textContent('#launcher-theme-status')).includes('this session'),'Blocked storage still allows session-only choice');
  await blocked.close();
  assert.deepEqual(errors,[]);console.log('Launcher themes: dedicated Settings page, four artworks per theme, Necromancer bone frames and 1999 bronze/stone styling, native/client isolation, persistence, Default restoration, all three worlds, all tabs, contrast and phone layout passed.');
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
