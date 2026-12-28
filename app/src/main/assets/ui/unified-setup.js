'use strict';
// One page, real controls and persisted backend evidence. No cloned forms or simulated completion.
(()=>{
 const groups=[['imports','Your files'],['runtime','Game services'],['server','World & server'],['client','Client & login'],['final','Final checks']];
 const labels={verified:'Verified',found:'Found',restored:'Restored · check needed',stale:'Check again',verifying:'Checking…',attention:'Needs attention',input:'Needs input',pending:'Not checked',optional:'At first login'};
 const guide={
  custom:{name:'Triptych',client:'Rain of Fear II client',zip:'A ZIP of your complete RoF2 game folder. The matched server package supplies the client add-on.',db:'Full Triptych database',seed:'Use one compatible SQL or SQL.GZ seed. Five-part PEQ archives belong to Traditional.',auto:'Install the matched server, scripts and client add-on. Download maps, prepare local login and check gameplay rules.'},
  traditional:{name:'Traditional',client:'Clean Rain of Fear II client',zip:'A separate ZIP of an unmodified RoF2 game folder.',db:'PEQ world database',seed:'Use one full database or the complete five-part PEQ ZIP.',auto:'Fetch the server, maps, quests, plugins and assets. Build on this device and prepare the clean client.'},
  takp:{name:'TAKP',client:'Windows TAKP client',zip:'Choose the complete 2.1 or 2.2 game ZIP with eqmac.exe, including zone and model files.',db:'Included TAKP database',seed:'No database file needed. You’ll create your own local account in Client & login.',auto:'Initialize the included database, download maps and quests, build the server and prepare your TAKP client.'}
 };
 const fileHelp={
  custom:'ZIP your complete Rain of Fear II installation, including eqgame.exe and the zone files. Use a full database from the matching Triptych server release. A migration script cannot create a new world.',
  traditional:'Make a ZIP from a separate, unmodified Rain of Fear II installation. Use a complete ProjectEQ database release. Keep all five SQL components and their create_all_tables.sql file together in the ZIP.',
  takp:'ZIP your complete Windows Al’Kabor Project installation, including eqgame.exe, eqmac.exe and the zone files. The server download supplies the database. Create a local account when prompted.'
 };
 function info(){
  const family=worldFamily(),base=guide[family]||guide.custom,world=worldRecord(),type=world?.client;
  const value={...base,name:namedWorld(activeProfile)?world?.name||base.name:base.name};
  if(family==='custom'&&(state()?.matched_install_available===false||world?.repo)){
   value.db='Full server database';value.seed='Choose a compatible SQL or SQL.GZ database for your server revision.';
   value.auto='Import and build the selected source, deploy the binaries and verify your world files.';
  }
  if(experimentalClient(type)){
   value.client=worldClients[type];value.zip=clientHelp[type]+' Open Client settings to import a second ZIP or inspect the build.';
   value.auto='Build and verify the server separately. Client compatibility depends on the selected build and server protocol.';
  }
  return value;
 }
 let running=false,mode='new',profile=null,plan=null,mounted=false,staged={},forcedMode=null,changingInputs=false;
 let restored=false;
 try{restored=!!sessionStorage.getItem('trasc.open-restored-setup');}catch{}
 const checkCount=12;
 const oldOpcodeWarning=r=>r.id==='scripts'&&(r.recheck_with_opcodes||/duplicate source support filename|server support files|(?:patch_|opcodes).*\.conf/i.test(r.detail||''));
 let opcodes,initial;
 const followed=new Set();let followJob=null;
 const docks=new Map(),renderOriginal=window.renderReadiness;
 const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
 const named=(tag,id,text,cls)=>{const n=node(tag,text,cls);n.id=id;return n;};
 function button(id,label,handler){const n=node('button',label,'secondary');n.id=id;n.type='button';n.addEventListener('click',handler);return n;}
 function say(id,text){const n=$(id);if(n&&n.textContent!==text)n.textContent=text;}
 function state(){return lastNative?.alive&&lastState?.profile===activeProfile?lastState:null;}
 function evidence(){
  if(state()?.setup)return state().setup;
  const snapshot=lastNative?.setup_profiles?.[activeProfile],saved=snapshot?.saved;
  if(saved&&(!saved.profile||saved.profile===activeProfile)){
   // A dead worker cannot still be checking or installing. Mirror the
   // backend's recovery state until the selected runtime is reopened.
   const stopped=lastNative.alive===false;
   const rows=Object.values(saved.rows||{}).map(r=>stopped&&r.state==='verifying'
    ?{...r,state:'stale',detail:'Check interrupted. Verify this world again.'}:r);
   const plan=stopped&&saved.plan?.state==='running'?{...saved.plan,state:'interrupted'}:saved.plan;
   return {...saved,rows,plan,checking:!stopped&&!!saved.checking,ready:rows.length===checkCount&&rows.some(r=>r.id==='opcodes'&&r.state==='verified')&&rows.every(r=>['verified','optional'].includes(r.state)),historical:true};
  }
  return {profile:activeProfile,rows:[],origin:snapshot?.origin,configured:snapshot?.configured};
 }
 function status(){
  const e=evidence(),rows=e.rows||[],historical=!!e.historical;
  const verified=rows.filter(r=>r.state==='verified').length,required=checkCount-rows.filter(r=>r.state==='optional').length;
  const runtimeReady=!!(lastNative?.installed&&lastClientNative?.installed&&(experimentalClient()||lastClientNative?.directx_installed));
  const resumable=['paused','interrupted'].includes(e.plan?.state);
  return {mode,evidence:e,verified,required,historical,runtimeReady,resumable,
   ready:!!(runtimeReady&&lastNative?.alive&&!historical&&e.ready&&!e.checking&&rows.some(r=>r.id==='opcodes'&&r.state==='verified')&&verified===required)};
 }
 function locked(){return !!(running||busy||sessionAction||lastNative?.installing||lastNative?.session_busy||lastNative?.lon_input?.busy||lastClientNative?.busy||state()?.jobs?.some(j=>['queued','running'].includes(j.status)));}
 function rememberMode(value){
  if(!['new','existing','restore'].includes(value))return;
  forcedMode=value;mode=value;
  try{if(activeProfile)localStorage.setItem('trasc.setup-mode.'+activeProfile,value);}catch{}
  render();
 }
 function stepFor(r){
  if(r.id==='maps')return 'server';
  if(r.group==='account')return 'client';
  return r.group;
 }
 function setupLog(row){
  const details=node('details',undefined,'guide-log');
  const log=node('pre','Open to view the latest entries for this profile.');
  details.append(node('summary','View related log'),log);
  details.addEventListener('toggle',async()=>{
   if(!details.open)return;
   const selected=activeProfile;
   const area=['database','account','bots','rules'].includes(row.id)?'server':
    row.id==='server'?'build':row.group==='client'||row.id==='client_files'?'client':'launcher';
   log.textContent='Reading the local log…';
   try{
    const catalog=await api('logs',{name:''},10000);
    if(selected!==activeProfile||!details.isConnected)return;
    const entries=(catalog.entries||[]).filter(e=>e.size>0).sort((a,b)=>b.modified_ms-a.modified_ms);
    const preferred=row.id==='database'?'mariadb.log':row.id==='account'?'loginserver.log':null;
    const file=entries.find(e=>e.name===preferred)||entries.find(e=>e.category===area)||entries.find(e=>e.name==='control.log');
    if(!file){log.textContent='No relevant log has been written for this profile yet.';return;}
    const result=await api('logs',{name:file.name},10000);
    if(selected===activeProfile&&details.isConnected)log.textContent=file.name+'\n'+(result.text||'No output yet.').trim().split('\n').slice(-14).join('\n').slice(-3500);
   }catch(error){log.textContent=error.message;}
  });
  return details;
 }
 function repair(r){
  const takp=worldFamily()==='takp',trad=worldFamily()==='traditional',custom=worldFamily()==='custom';
  const s=state();
  if(r.id==='opcodes'||oldOpcodeWarning(r))return ['opcode-scan','Review opcodes'];
  if(experimentalClient()&&['compatibility','connection','client_data'].includes(r.id))
   return [worldRecord().client==='hailstone'&&r.id==='connection'?'prepare-hailstone':'inspect-client','Review client compatibility'];
  const matched=custom&&s?.matched_install_available!==false;
  const actions={
   runtime:[lastNative?.installed?'setup-runtime-open':'setup-install-runtimes',lastNative?.installed?'Open runtime':'Install services'],
   client_runtime:['setup-install-runtimes','Install missing helpers'],
   client_files:[!s?.client?.imported&&mode==='new'?'guide-client-pick':'client-import','Choose client ZIP'],
   database:takp?[s?.database_imported?'takp-setup':'takp-initialize','Review TAKP world']:matched&&s?.database_imported?['matched-update-check','Review migrations']:['database-deployment','Review database'],
   server:matched?['matched-update-check','Review matched server']:[s?.build_ready?'deploy-build':'build-server','Review server build'],
   maps:takp?['review-takp-maps','Review TAKP maps']:['maps-git','Review maps'],
   scripts:custom?['quest-scan','Check scripts']:takp?(s?.takp?.components?.assets?.imported?['review-takp-quests','Review TAKP quests']:['takp-setup','Review TAKP world']):['content-git','Review quests & helpers'],
   compatibility:custom?['client-spellbook-check','Review client compatibility']:['client-prepare','Prepare client'],
   connection:['client-connection-reload','Check login address'],
   client_data:s?.client?.imported&&s?.database_imported&&s?.binaries_ready&&!s?.running?['review-client-data','Review file refresh']:['client-prepare','Review client preparation'],
   account:takp?['takp-create-account','Create local account']:[matched?'matched-update-check':'deploy-build','Review login setup'],
   bots:['bots','Review companion support'],rules:['gameplay','Review saved rules']
  };
  return actions[r.id]||[r.target,'Review '+r.label.toLowerCase()];
 }
 function cardFor(id){const target=$(id);return target?.closest('article.card,details.card')||null;}
 function dock(card,group){
  if(!card||card.closest('#setup-step-list'))return;
  if(!docks.has(card)){
   const anchor=document.createComment('setup-original-location');card.before(anchor);
   const inherited=[];for(const flag of ['data-custom-only','data-traditional-only','data-takp-only','data-takp-hide'])if(!card.hasAttribute(flag)&&card.parentElement?.closest('['+flag+']')){card.setAttribute(flag,'');inherited.push(flag);}
   docks.set(card,{anchor,inherited,group});
  }
  ($('setup-manual-body-'+group)||$('setup-body-'+group)).append(card);
 }
 const mapping={runtime:['runtime-online','client-runtime-online','client-directx-online'],imports:['database-deployment','client-import'],server:['maps-git','takp-setup','takp-initialize','content-git','assets-git','plugins-import-panel','lua-modules-import-panel','source-updates-panel','custom-quest-sync','custom-lon-data'],advanced:['offline-build-panel','source-git','build-server','deploy-build'],client:['save-network','client-prepare','client-options','client-connection-reload','client-spellbook-check','export-client'],extras:['client-ui-panel','game-settings-tile','controller-layer','takp-skeleton-panel'],account:['takp-create-account'],};
 window.placeSetupTools=function(tabName){
  if(!mounted)return;
  if(tabName!=='setup'){
   for(const [card,{anchor,inherited}]of docks){anchor.after(card);for(const flag of inherited)card.removeAttribute(flag);anchor.remove();}docks.clear();return;
  }
  for(const [group,ids]of Object.entries(mapping))for(const id of ids)dock(cardFor(id),group);
  for(const id of ['session-import','session-import-all']){
   const card=cardFor(id);if(card&&!card.closest('#setup-restore-panels'))$('setup-restore-panels').append(card);
  }
 };
 function openGroup(group){const panel=$('setup-group-'+group);if(panel){panel.open=true;panel.scrollIntoView({block:'start'});panel.querySelector('summary').focus({preventScroll:true});}}
 async function inline(id,group){
  if(id==='opcode-scan'){await window.openOpcodeReview();return;}
  if(id==='review-client-data'){rememberMode('existing');await review(true);return;}
  if(id==='review-takp-maps'||id==='review-takp-quests'){
   // A damaged installed component can still have a valid marker. The
   // first-install button is then disabled. Open the component's own review.
   const kind=id==='review-takp-maps'?'maps':'quests';
   id='takp-content-kind';
   if($(id).value!==kind){$(id).value=kind;takpContentChoice();}
  }
  if(id==='gameplay'){for(const control of ['ruleset','save-rules','rule-categories'])dock(cardFor(control),'server');id='ruleset';try{if(!rulesLoaded&&typeof loadRules==='function')await loadRules();}catch(e){notice(e.message,true);}}
  if(id==='server')id='save-network';
  if(id==='bots'){for(const card of [...$('bots').querySelectorAll('article.card')])dock(card,'server');try{await loadBots();}catch(e){notice(e.message,true);}id='bots-status';}
  if(currentTab!=='setup')tab('setup');
  const card=cardFor(id);if(card&&!card.closest('#setup-step-list'))dock(card,group||'server');
  const target=$(id);if(!target||typeof launcherControlAvailable==='function'&&!launcherControlAvailable(target)){openGroup(group);return;}
  if(target.closest('#setup-restore-panels'))rememberMode('restore');
  for(let p=target;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;if(p.matches('article.card')){p.dataset.controllerCardCollapsed='false';p.querySelectorAll('[data-controller-card-heading]').forEach(h=>h.setAttribute('aria-expanded','true'));}}
  if(id==='matched-update-check'&&typeof loadSourceUpdates==='function')loadSourceUpdates().catch(e=>notice(e.message,true));
  if(id==='client-connection-reload'&&typeof loadClientConnection==='function')loadClientConnection().catch(e=>notice(e.message,true));
  if(target.matches('.tab'))return;
  if(!target.matches('button,input,select,summary,[tabindex]'))target.tabIndex=-1;
  (target.disabled?target.closest('article.card,details')?.querySelector('h3,summary'):target)?.focus({preventScroll:true});target.scrollIntoView({block:'start'});
 }
 function feedback(message,error=false){
  say('setup-result',message);$('setup-result').classList.toggle('error',error);
  if(message)notice(message,error);
 }
 function saveFiles(){
  try{if(activeProfile)localStorage.setItem('trasc.staged-setup.'+activeProfile,JSON.stringify(staged));}catch{}
 }
 async function work(fn,rethrow=false){
  if(locked()){if(rethrow)throw Error('Finish the current action before starting another check.');return;}
  running=true;busy++;renderSessionControls();render();
  try{await fn();}
  catch(e){feedback(e.message,true);if(rethrow)throw e;}
  finally{running=false;busy--;renderSessionControls();await poll().catch(()=>{});render();}
 }
 async function openRuntime(install=false){
  if(!activeProfile||!lastNative)throw Error('Wait for this world’s status before continuing.');
  if(lastClientNative?.alive||state()?.running)throw Error('Stop the game and server in Controls first. Your files are unchanged.');
  if(!lastNative.installed){
   if(!install)throw Error('Install or restore the game services before checking this profile.');
   feedback('Downloading and installing the server runtime…');await api('runtime_install');
  }
  if(!lastNative.alive){feedback('Opening the local runtime…');await api('runtime_start');}
  const n=await api('native_state',{},10000);
  if(!n.alive||n.profile&&n.profile!==activeProfile)throw Error('The selected runtime could not be opened. Check Game services.');
  lastNative=n;
  const live=await api('state',{},10000);
  if(live.profile!==activeProfile||live.running)throw Error('Stop the active server before changing this world.');
  lastState=live;
 }
 async function installHelpers(){
  let c=await clientRuntimeState();
  if(!c||c.alive||c.busy)throw Error('The client is active or its status is unavailable. Check Controls.');
  if(!c.installed){feedback('Installing the client runtime…');await api('client_runtime_online');c=await clientRuntimeState();}
  if(!c?.installed)throw Error('The client runtime was not installed. Retry in Game services.');
  if(experimentalClient())return;
  if(!c.directx_installed){feedback('Installing DirectX graphics helpers…');await api('client_directx_online');c=await clientRuntimeState();}
  if(!c?.directx_installed)throw Error('Graphics helpers are missing. Retry in Game services.');
 }
 async function verify(){
  await openRuntime();
  feedback('Checking the installed world and local database…');
  const result=await job('setup_scan',{allow_database_start:true,client_options:{native_dinput8:$('client-native-dll')?.checked!==false}});
  if(result.profile!==activeProfile)throw Error('The active world changed. Verify this world again.');
  feedback(result.ready?'Required world checks passed.':'Installation checked. Review the items that need attention.');
 }
 async function check(){await work(verify,true);return status();}
 function invalidInput(c){
  if(c?.kind==='unsupported_bundle')return worldFamily()==='custom'
   ?'This PEQ archive belongs to Traditional. Choose the full Triptych SQL database.'
   :c.reason||'Choose a complete database archive.';
  if(c?.kind==='sql'&&/(?:^|[!/])(?:\d+-)?create_tables_(content|login|player|state|system)\.sql(?:\.gz)?$/i.test(c.id))
   return worldFamily()==='custom'?'This PEQ component belongs to Traditional. Choose the full Triptych SQL database.':'This is only one PEQ component. Choose the complete five-part ZIP.';
  if(c?.kind==='peq_bundle'&&worldFamily()!=='traditional')return 'This five-part PEQ ZIP belongs to Traditional. Choose the full Triptych SQL database.';
  return '';
 }
 function editInputs(){
  changingInputs=true;plan=null;renderPlan();
 }
 async function pick(kind){await work(async()=>{
  if(lastClientNative?.alive||state()?.running)throw Error('Stop the server and client before staging files.');
  const error=$('guide-'+kind+'-error');
  error.hidden=true;
  let f;
  try{f=await api('pick',{kind,guided:true});}
  catch(reason){
   error.textContent=reason.message+(staged[kind]?' Your previous selection is still in place.':'');
   error.hidden=false;error.scrollIntoView({block:'nearest'});
   throw reason;
  }
  if(!f?.file||f.cancelled)return;
  editInputs();
  if(kind==='client'&&!/\.zip$/i.test(f.file))throw Error('Choose a ZIP of the complete game folder.');
  if(kind==='database'&&!/\.(?:sql(?:\.gz)?|zip)$/i.test(f.file))throw Error('Choose SQL, SQL.GZ or a supported ZIP.');
  staged[kind]={file:f.file,name:f.name||f.file,size:f.size,clientBytes:f.client_bytes};saveFiles();
  if(kind==='database'&&state()){
   await scanDB(f.file);const c=selectedDatabaseCandidate();
   if(!c){await inline('database-deployment','imports');throw Error('Select a full database from the uploaded archive, then review setup.');}
   if(invalidInput(c))throw Error(invalidInput(c));
  }
  feedback('Selected '+(f.name||f.file)+'. Review setup to check the file contents.');
 });}
 function freshTasks(){
  const s=state();if(mode!=='new'||!s)return [];
  const tasks=[],add=(operation,args={})=>tasks.push({operation,args});
  if(!s.client?.imported){
   if(!staged.client?.file)throw Error('Choose the complete '+info().client+' ZIP in Your files.');
   add('import_client_zip',{file:staged.client.file});
  }
  if(worldFamily()==='takp'){
   const hasTemplateContent=templateSetup.declares('maps')||templateSetup.declares('quests');
   const needsContent=hasTemplateContent&&['quests','maps','assets'].some(kind=>!s.takp?.components?.[kind]?.imported);
   if(!s.source||needsContent)add('takp_setup');
   if(!s.database_imported)add('takp_initialize_database');
  }else{
   if(!s.database_imported){
    const c=selectedDatabaseCandidate();if(!c)throw Error('Choose a complete database in Your files.');
    if(invalidInput(c))throw Error(invalidInput(c));
    add('import_database',{selection:c.id,replace:false});
   }
   if(!s.source&&(worldFamily()==='traditional'||s.matched_install_available===false))add('import_source',sourceArgs());
   if(worldFamily()==='traditional'){
    const components=s.traditional?.components||{};
    if(!components.quests?.imported&&!templateSetup.declares('quests'))add('import_content',{kind:'quests',url:$('content-kind').value==='quests'&&$('content-url').value.trim()||questContentRepository,ref:$('content-kind').value==='quests'?$('content-ref').value.trim():'',replace:false});
    if(!components.assets?.imported&&!templateSetup.declares('assets'))add('import_content',{kind:'assets',url:$('assets-url').value.trim()||serverAssetsRepository,ref:$('assets-ref').value.trim(),replace:false});
   }
   if(!s.maps_ready&&!templateSetup.declares('maps'))add('import_maps',{url:$('maps-url').value.trim(),ref:$('maps-ref').value.trim()});
  }
  if(!s.binaries_ready){if(worldFamily()==='custom'&&s.matched_install_available!==false)add('setup_matched_install');else{if(!s.build_ready)add('build',{jobs:Number($('build-jobs').value)});add('deploy');}}
  if(worldRecord()?.client!=='tob'&&(!s.client?.prepared||!s.binaries_ready))add('prepare_client',{resolution:$('client-resolution').value,fullscreen:$('client-fullscreen').checked});
  return tasks;
 }
 async function review(filesOnly=false){await work(async()=>{
  const resume=status().resumable&&!changingInputs;
  if(filesOnly===true&&resume)throw Error('Resume the saved plan before preparing a separate file refresh.');
  if(mode==='new'&&!resume&&!lastNative?.installed){
   if(!staged.client?.file||worldFamily()!=='takp'&&!templateSetup.declares('database')&&!staged.database?.file)throw Error('Choose your client and required database before installing game services.');
  }
  await openRuntime(mode==='new');
  if(mode==='new'&&!resume)await templateSetup.requireFiles();
  if(mode==='new'&&!resume&&worldFamily()!=='takp'&&!state().database_imported&&staged.database?.file){
   const chosen=selectedDatabaseCandidate(),path=chosen?.id?.split('!')[0];
   if(path!=='incoming/'+staged.database.file&&path!==staged.database.file)await scanDB(staged.database.file);
   if(!selectedDatabaseCandidate()){await inline('database-deployment','imports');throw Error('Select a complete database from this archive or choose another file.');}
  }
  if(resume)await verify();
  const args=resume?{resume:true,guided:true}:{tasks:freshTasks(),guided:true};
  if(filesOnly!==true&&!resume&&!args.tasks.length&&typeof matchedUpdatePreview!=='undefined'&&matchedUpdatePreview?.token&&!matchedUpdatePreview.conflicts?.length)args.matched_token=matchedUpdatePreview.token;
  feedback('Reviewing selected files and remaining work…');
  plan=await job('setup_plan',args);changingInputs=false;
  feedback('Review complete. Confirm the listed work to install and verify it.');
  renderPlan();$('setup-plan-wrap').scrollIntoView({block:'start'});
 });}
 async function apply(){await work(async()=>{
  if(!plan||plan.profile!==activeProfile)throw Error('Review the remaining tasks first.');
  await openRuntime();
  if(!status().runtimeReady)await installHelpers();
  const token=plan.token;plan=null;renderPlan();
  feedback('Working through the reviewed tasks. You can pause after a task finishes.');
  const result=await job('setup_run',{token,confirmed:true});
  feedback(result.message||'Tasks completed. Check remaining items below.');
  if(result.plan?.state==='paused')return;
  if(result.ready){rememberMode('existing');$('setup-progress').scrollIntoView({block:'start'});}
  const account=result.rows?.find(r=>r.id==='account'&&r.state==='input');
  if(account&&worldFamily()==='takp')await inline('takp-create-account','client');
  else if(result.ready)$('setup-group-final').open=true;
 });}
 function renderPlan(){
  const box=$('setup-plan'),p=plan||(!changingInputs&&evidence().plan);
  const signature=JSON.stringify([p,status().runtimeReady,mode]);
  if(box.dataset.signature===signature)return;
  box.dataset.signature=signature;box.replaceChildren();
  $('setup-plan-wrap').hidden=!p||mode==='restore';
  if(!p||mode==='restore')return;
  const reviewed=p.state==='reviewed';
  const titles={reviewed:'Review your setup',complete:'Setup completed',needs_attention:'Setup needs attention',interrupted:'Setup interrupted',paused:'Setup paused',running:'Setup in progress'};
  box.append(node('h3',titles[p.state]||'Saved progress'));
  if(reviewed&&!status().runtimeReady)box.append(node('p','TRASC will install missing client services and graphics helpers first.','hint'));
  if(reviewed&&p.space?.client_bytes)box.append(node('p',bytes(p.space.free_bytes)+' free · '+bytes(p.space.client_bytes)+' for extracted game files. The server, database and build need additional space.','hint'));
  const list=node('ol');
  for(const [i,step]of (p.steps||[]).entries()){
   const done=i<(p.completed||0),active=p.state==='running'&&i===(p.completed||0);
   const item=node('li',undefined,done?'done':active?'active':'');
   item.append(node('span',done?'✓ Done':active?'Working':'Pending'),node('span',step.label));list.append(item);
  }
  box.append(list);
  if(p.error)box.append(node('p',p.error,'error'));
  box.append(node('p',reviewed?p.message:(p.completed||0)+' / '+p.steps.length+' tasks completed.','hint'));
 }
 function mount(){if(mounted)return;mounted=true;const root=$('setup-guide');
  root.append(named('p','setup-world',undefined,'guide-kicker'),named('h2','setup-title','Prepare your files'));
  const modes=node('div',undefined,'guide-modes');modes.setAttribute('role','group');modes.setAttribute('aria-label','Setup path');
  for(const [key,label]of [['new','New setup'],['existing','Use existing files'],['restore','Restore a backup']])modes.append(button('setup-mode-'+key,label,()=>{rememberMode(key);if(key==='new')$('setup-group-imports').open=true;}));
  if(window.makeGuideLink)root.append(window.makeGuideLink('first-setup','Which setup path should I use?'));
  root.append(modes,named('p','setup-path-help'),$('template-checklist'));
  const profileList=node('details');profileList.append(node('summary','Saved checks for all worlds'),named('div','setup-profile-summary'));
  root.append(named('div','setup-restore-panels'));
  const progress=named('p','setup-progress');progress.setAttribute('role','status');
  const actions=node('div',undefined,'buttons');
  actions.append(button('setup-check','Verify this world',()=>check().catch(()=>{})),button('setup-next','Review setup',()=>review()),button('setup-pause','Pause after current task',async()=>{try{const result=await api('setup_pause');feedback(result.message);}catch(e){feedback(e.message,true);}}));
  const route=button('setup-empty-action','Choose setup files',()=>window.openGuidedSetup('new'));
  route.className='';actions.append(route,button('setup-opcodes','Opcodes',()=>window.openOpcodeReview()));
  const bar=node('div',undefined,'setup-progress-bar');
  const result=named('p','setup-result');result.setAttribute('role','status');
  const meter=named('progress','setup-meter');meter.setAttribute('aria-label','Required checks verified');
  bar.append(progress,meter,actions,result);
  const planWrap=named('div','setup-plan-wrap');planWrap.hidden=true;
  const install=button('setup-apply','Install & verify',apply);install.className='';
  planWrap.append(named('div','setup-plan'),install);
  const follow=node('label',undefined,'check'),toggle=node('input');toggle.type='checkbox';toggle.id='setup-follow';toggle.checked=true;toggle.addEventListener('change',()=>{try{localStorage.setItem('trasc.setup-follow.'+activeProfile,String(toggle.checked));}catch{}});follow.append(toggle,document.createTextNode('Follow the active setup task'));
  const list=named('ol','setup-step-list',undefined,'setup-steps');root.append(list);
  const manualLabels={imports:'Database catalog & manual imports',runtime:'Offline archives & individual downloads',server:'Server components & advanced tools',client:'Client settings & connection'};
  for(const [i,[id,label]]of groups.entries()){
   const item=node('li');item.dataset.key=id;const d=named('details','setup-group-'+id,undefined,'setup-group');d.open=i===0;d.dataset.persistPanel='setup-'+id;
   const summary=node('summary');summary.addEventListener('click',()=>{delete d.dataset.autoOpened;});summary.append(node('span',String(i+1),'setup-number'),node('strong',label),named('span','setup-status-'+id,'Not checked','setup-badge'));d.append(summary);
   const body=named('div','setup-body-'+id,undefined,'setup-body');body.append(named('div','setup-evidence-'+id,undefined,'setup-evidence'));
   if(id!=='final'){
    const manual=named('details','setup-manual-'+id,undefined,'guide-manual');
    manual.append(node('summary',manualLabels[id]),named('div','setup-manual-body-'+id,undefined,'setup-manual-content'));body.append(manual);
   }
   d.append(body);item.append(d);list.append(item);
  }
  opcodes=window.createOpcodeReview({work,locked,openRuntime,state,inline});
  $('setup-body-server').prepend(opcodes.panel);
  const picker=named('div','guide-inputs'),files=node('div',undefined,'guide-files'),auto=node('div',undefined,'guide-services');
  files.append(node('h3','You provide'));
  for(const [key,label]of [['client','Choose ZIP'],['database','Choose file']]){
   const item=named('div','guide-'+key+'-row',undefined,'guide-input');
   const copy=node('div');copy.append(named('strong','guide-'+key+'-name'),named('p','guide-'+key+'-hint'),named('p','guide-'+key+'-chosen'));
   const error=named('p','guide-'+key+'-error',undefined,'error');
   error.hidden=true;error.setAttribute('role','alert');copy.append(error);
   const choose=button('guide-'+key+'-pick',label,()=>pick(key));
   choose.setAttribute('aria-describedby','guide-'+key+'-hint guide-'+key+'-chosen');
   item.append(copy,choose);files.append(item);
  }
  auto.append(node('h3','TRASC handles'),named('p','guide-automatic'),named('p','guide-space'),node('p','Internet is used for downloads. Play offline once setup is complete.','hint'));
  const sources=named('details','guide-sources');
  sources.append(node('summary','Where do I get these files?'),named('p','guide-source-help'));
  files.append(sources);
  files.append(button('guide-client-packages','Open client imports',()=>{
   tab('client');window.navigateToControl('client-import');
  }));
  picker.append(files,auto);$('setup-body-imports').prepend(picker);
  const extras=named('details','setup-client-extras');extras.dataset.persistPanel='setup-client-extras';extras.append(node('summary','Appearance, models & controller bindings'),named('div','setup-body-extras'));$('setup-manual-body-client').append(extras);
  const advanced=named('details','setup-advanced-build');advanced.dataset.persistPanel='setup-advanced-build';advanced.append(node('summary','Source import, manual compilation & recovery'),named('div','setup-body-advanced'));$('setup-manual-body-server').append(advanced);
  $('setup-body-runtime').prepend(button('setup-runtime-open','Open installed runtime',()=>work(()=>openRuntime())),button('setup-install-runtimes','Install missing services & helpers',()=>work(async()=>{
   await openRuntime(true);await installHelpers();feedback('Game services installed. Continue with your files or check the existing installation.');
  })));
  $('setup-body-client').prepend(named('div','setup-body-account'));
  $('setup-body-account').append(named('p','guide-account-help',undefined,'hint'));
  const launch=button('setup-launch','Play',()=>window.launchGuidedGame());launch.className='';actions.prepend(launch);
  $('setup-body-final').append(named('p','setup-first-login',undefined,'hint'));
  const confirm=node('details');confirm.append(node('summary','Record in-game checks'));
  for(const [scope,label]of [['world_entry','I confirmed world entry'],['companion_summon','I confirmed companion summoning']])confirm.append(button('setup-confirm-'+scope,label,()=>work(async()=>{await api('setup_confirm',{scope,confirmed:true});})));
  confirm.append(named('p','setup-device-checks'));$('setup-body-final').append(confirm);
  const history=node('details');history.dataset.persistPanel='setup-history';history.append(node('summary','Activity & verification history'),named('ol','setup-events'),follow);
  initial=window.createInitialWorld({root,work,openRuntime,installHelpers,locked,state,rememberMode,render});
  root.append(bar,planWrap,list,history,profileList);
  const update=named('article','installation-verification',undefined,'card');update.append(node('h3','Installed profile verification'),node('p','Completed operations refresh affected checks. Source update availability is separate.','hint'));
  const status=named('p','installation-verification-summary');status.setAttribute('role','status');update.append(status,button('installation-recheck','Verify installed profile',()=>window.openGuidedSetup('existing',true).catch(()=>{})));$('update-checklist').before(update);
  for(const id of ['db-candidate','source-url','source-ref','maps-url','maps-ref','content-url','content-ref','assets-url','assets-ref','client-resolution','client-fullscreen','build-jobs']){
   $(id)?.addEventListener('change',()=>{if(currentTab==='setup'){if(id==='db-candidate'){delete staged.database;saveFiles();}editInputs();render();}});
  }
  renderPlan();window.placeSetupTools(currentTab);
 }
 function renderFiles(s){
  const v=info(),takp=worldFamily()==='takp',c=selectedDatabaseCandidate();
  const detected={client:!!s?.client?.imported,database:!!s?.database_imported};
  const seed=c?invalidInput(c)||c.id:'';
  say('guide-client-name',v.client);say('guide-client-hint',v.zip);
  say('guide-database-name',v.db);say('guide-database-hint',templateSetup.declares('database')?'Apply the database listed in Template requirements.':v.seed);
  for(const key of ['client','database']){
   const f=staged[key],picked=key==='database'&&seed||f?.name||'';
   const b=$('guide-'+key+'-pick');
   b.hidden=detected[key]||key==='database'&&(takp||templateSetup.declares('database'));
   b.disabled=locked()||!!lastClientNative?.alive||!!state()?.running;
   b.classList.toggle('secondary',!!picked);
   say(b.id,picked?'Change':key==='database'?'Choose file':'Choose ZIP');
   const hint=$('guide-'+key+'-chosen');
   hint.classList.toggle('error',key==='database'&&!!invalidInput(c)&&!detected[key]);
   say(hint.id,detected[key]?'Installed · keep existing files':key==='database'&&takp?'Included':picked+(f?.size?' · '+bytes(f.size):''));
  }
  $('guide-client-packages').hidden=!experimentalClient();
  say('guide-automatic',v.auto);
  say('guide-source-help',experimentalClient(worldRecord()?.client)?v.zip:fileHelp[worldFamily()]||fileHelp.custom);
  const free=lastNative?.free_bytes??s?.free_bytes,extract=staged.client?.clientBytes;
  const space=Number.isFinite(free)?bytes(free)+' free on this device.':'Free space will be checked during review.';
  say('guide-space',space+(Number.isFinite(extract)&&extract>0?' The client needs '+bytes(extract)+' to extract. Allow extra space for the server and database.':detected.client?' Your game files are already installed.':' Choose a client ZIP for an extraction estimate.'));
  say('guide-account-help',takp?'Use an existing local account or create one here when the database is ready.':'Existing accounts are kept. This world can create a local account at first login when enabled.');
  say('setup-first-login',worldFamily()==='traditional'?'Confirm compatibility at first login by entering a zone. This in-game check is separate from installation.':'Sign in and enter a zone to confirm gameplay. Companion summoning can be checked in the game.');
  $('guide-inputs').hidden=mode!=='new';
  return !!((detected.client||staged.client?.file)&&(takp||templateSetup.declares('database')||detected.database||(!invalidInput(c)&&(staged.database?.file||c))));
 }
 function currentGroup(e){
  const p=e.plan,op=p?.state==='running'?p.steps?.[p.completed]?.operation:null;
  if(op&&op!=='setup_scan')return op==='prepare_client'||op==='export_client'?'client':op==='import_client_zip'||op==='import_database'?'imports':'server';
  const checking=e.rows?.find(r=>r.state==='verifying');
  return checking?stepFor(checking):op==='setup_scan'?'final':null;
 }
 function render(){mount();
  if(profile!==activeProfile){
   profile=activeProfile;plan=null;changingInputs=false;staged={};
   const fresh=!lastNative?.installed&&!lastNative?.setup_profiles?.[profile]?.configured;
   let previous;
   try{
    previous=localStorage.getItem('trasc.setup-mode.'+profile);
    staged=JSON.parse(localStorage.getItem('trasc.staged-setup.'+profile)||'{}')||{};
   }catch{}
   if(typeof staged!=='object'||Array.isArray(staged))staged={};
   mode=forcedMode||(['staged','resume'].includes(lastNative?.initial?.state)||fresh?'new':previous==='new'&&!evidence().ready?'new':'existing');
  }
  const g=status(),e=g.evidence,s=state(),rows=e.rows||[],isHistorical=g.historical;
  if(s?.client?.imported&&staged.client){delete staged.client;saveFiles();}
  if(s?.database_imported&&staged.database){delete staged.database;saveFiles();}
  if(plan&&s?.setup&&!running&&(!e.plan||e.plan.token!==plan.token||e.plan.state!=='reviewed'))plan=null;
  if(!plan&&!changingInputs&&!running&&!busy&&e.plan?.state==='reviewed'&&e.plan.profile===activeProfile&&!isHistorical)plan=e.plan;
  const activeJob=s?.jobs?.find(j=>['queued','running'].includes(j.status));
  if(followJob!==activeJob?.id){followJob=activeJob?.id;followed.clear();}
  try{$('setup-follow').checked=localStorage.getItem('trasc.setup-follow.'+activeProfile)!=='false';}catch{}
  const activeGroup=currentGroup(e);
  if(activeGroup&&$('setup-follow').checked&&!followed.has(activeGroup)){followed.add(activeGroup);const panel=$('setup-group-'+activeGroup);if(panel&&!panel.open){panel.dataset.autoOpened='true';panel.open=true;}}
  const filesReady=renderFiles(s),fresh=mode==='new',restore=mode==='restore';
  templateSetup.render(mode);
  const missingRuntime=mode==='existing'&&lastNative&&!lastNative.installed&&!lastNative.installing;
  const partial=!!(lastNative?.setup_profiles?.[activeProfile]?.configured||lastClientNative?.installed||rows.length||staged.client||staged.database);
  $('setup-opcodes').hidden=!lastNative?.installed&&!rows.some(r=>r.id==='opcodes'||oldOpcodeWarning(r));
  opcodes.render(rows.find(r=>r.id==='opcodes'),rows.find(oldOpcodeWarning));
  const firstIssue=rows.find(r=>['attention','input'].includes(r.state))||rows.find(r=>r.state==='found'&&r.checked_at)||rows.find(r=>r.state==='stale');
  const launch=window.guidedPlayDecision?.();
  const canPlay=g.ready&&(!launch||launch.kind==='play');
  const title=restore?'Restore a backup':e.plan?.state==='running'?'Installing your world':plan?'Review your setup':g.resumable?'Resume setup':canPlay?'Ready to play':e.checking?'Checking this world':fresh?'Prepare your files':firstIssue?'Review your setup':'Check what’s installed';
  say('setup-world',info().name+' · '+(restore?'Backups':fresh?'New setup':'Existing setup'));
  say('setup-title',missingRuntime?(partial?'Finish game services':'No installation found'):title);
  $('setup-empty-action').hidden=!missingRuntime||partial;
  $('setup-empty-action').disabled=locked();
  const services=$('setup-install-runtimes');
  const offerServices=missingRuntime&&partial;
  const serviceTarget=offerServices?$('setup-empty-action').parentElement:$('setup-body-runtime');
  if(services.parentElement!==serviceTarget)serviceTarget.prepend(services);
  services.classList.toggle('secondary',!offerServices);
  $('setup-runtime-open').hidden=!lastNative?.installed||!!lastNative.alive;

  $('setup-pause').hidden=e.plan?.state!=='running';$('setup-pause').disabled=!!e.plan?.pause_requested;
  $('setup-launch').disabled=locked()||!canPlay||!!lastClientNative?.alive;
  $('setup-launch').hidden=!canPlay;
  say('setup-launch','Play '+info().name);
  for(const scope of ['world_entry','companion_summon'])$('setup-confirm-'+scope).disabled=locked()||!lastNative?.alive;
  say('setup-device-checks',Object.entries(e.device_checks||{}).map(([scope,value])=>'User confirmed '+scope.replaceAll('_',' ')+' · '+new Date(value.at*1000).toLocaleString()).join(' · ')||'No in-game checks confirmed yet.');
  for(const key of ['new','existing','restore'])$('setup-mode-'+key).setAttribute('aria-pressed',String(mode===key));
  $('setup-restore-panels').hidden=!restore;
  $('setup-step-list').hidden=restore;
  $('setup-tools').hidden=restore;
  $('setup-events').closest('details').hidden=restore;
  $('setup-profile-summary').closest('details').hidden=restore;
  const help=restore?'Review the archive before replacing any profiles. TRASC will check each world after restoration.':canPlay?'All required checks passed. Confirm first login on your device.':g.resumable?'Completed tasks are saved. Review the remaining work to resume.':fresh?'Choose your files. TRASC uses the local runtime to check them before you confirm installation.':'Verify the files on this device. This may open the runtime and database. No files, characters or rules are replaced by a check.';
  say('setup-path-help',missingRuntime?(partial?
   'Some files are present. Install the missing services to verify them, or choose Restore a backup to recover an archived profile.':
   'Choose New setup to import your client and world files, or Restore a backup if you have a TRASC profile ZIP.'):help);
  const detail=(isHistorical?'Saved results · ':'')+g.verified+' / '+g.required+' required checks passed'+(e.checked_at?' · '+new Date(e.checked_at*1000).toLocaleString():'');
  const empty=!lastNative?.installed&&(!rows.length||missingRuntime);
  const bar=$('setup-progress').parentElement;
  bar.hidden=restore;
  const inFiles=fresh&&empty&&!plan&&!running&&!g.resumable;
  if(inFiles&&bar.parentElement!==$('setup-body-imports'))$('guide-inputs').after(bar);
  if(!inFiles&&bar.parentElement!==$('setup-guide'))$('setup-plan-wrap').before(bar);
  if(inFiles&&!$('setup-group-imports').open&&!$('setup-group-imports').dataset.initialized)$('setup-group-imports').open=true;
  if(inFiles)$('setup-group-imports').dataset.initialized='true';
  const stateLabel=e.origin==='restored'?'Restored':empty?'New profile':e.checking?'Checking':canPlay?'Verified':isHistorical?'Last checked':'Current installation';
  say('setup-progress',empty?(fresh?(filesReady?'Files selected · Ready for review':'Step 1 of 5 · Choose your files'):'No server runtime found for this world.'):stateLabel+' · '+detail);
  $('setup-meter').max=g.required;$('setup-meter').value=g.verified;$('setup-meter').hidden=empty;
  say('installation-verification-summary',detail+(e.checking?' · Checking…':canPlay?' · Ready to play':isHistorical?' · Verify for current results':' · Review remaining needs in Setup'));
  $('setup-check').hidden=!lastNative?.installed;
  $('setup-check').disabled=locked()||!lastNative?.installed;
  say('setup-check','Verify '+info().name+' now');
  const resume=g.resumable&&!changingInputs;
  $('setup-check').classList.toggle('secondary',canPlay||fresh||resume||!!plan);
  const stalled=!lastNative?.installed&&!fresh;
  $('setup-next').hidden=restore||!!plan||stalled||e.plan?.state==='running'||(!fresh&&!resume);
  $('setup-next').disabled=locked()||stalled||(!resume&&fresh&&!filesReady&&(!lastNative?.installed||!!s));
  $('setup-next').classList.toggle('secondary',canPlay&&!resume);
  say('setup-next',resume?'Review & resume':fresh&&!lastNative?.installed?'Install runtime & review':fresh?'Review setup':'Review remaining work');
  $('setup-apply').disabled=locked()||!plan||plan.profile!==activeProfile;
  $('setup-apply').hidden=!plan||restore;
  const actions=plan?.steps?.map(step=>step.operation).join(',');
  say('setup-apply',g.runtimeReady&&actions==='export_client,setup_scan'?'Rebuild files & recheck':g.runtimeReady&&actions==='setup_scan'?'Run final checks':'Install & verify');
  $('setup-runtime-open').disabled=locked()||!lastNative?.installed||!!lastNative?.alive;
  $('setup-install-runtimes').disabled=locked()||g.runtimeReady;
  $('installation-recheck').disabled=locked()||!lastNative?.installed;
  const runtimeRows=[{id:'runtime',label:'Server runtime',state:lastNative?.alive&&s?'verified':lastNative?.installed?'found':'input',detail:lastNative?.alive&&s?'Local service responded.':lastNative?.installed?'Installed. Open it to verify.':'Install online or choose an offline archive.',target:'runtime-online'},{id:'client_runtime',label:experimentalClient()?'Client runtime':'Client runtime & DirectX',state:lastClientNative?.installed&&(experimentalClient()||lastClientNative?.directx_installed)?'verified':'input',detail:lastClientNative?.installed&&(experimentalClient()||lastClientNative?.directx_installed)?(experimentalClient()?'Client runtime installed.':'Both components are installed. Confirm first launch in the game.'):'Install the missing client runtime and graphics helpers.',target:'client-runtime-online'}];
  for(const [id]of groups){
   const values=id==='runtime'?runtimeRows:id==='final'?[{id:'overall',label:'Installation checks',state:canPlay?'verified':e.checking?'verifying':'pending',detail:canPlay?'All required checks passed.':isHistorical?'Saved results only. Verify this world for current checks.':firstIssue?firstIssue.label+' needs attention.':!g.runtimeReady?'Finish Game services before launching.':launch?.detail||'Verify this profile before starting the game.'}]:rows.filter(r=>stepFor(r)===id);
   const content=$('setup-evidence-'+id),signature=JSON.stringify([values,activeProfile,mode,isHistorical,s?.database_imported,s?.binaries_ready,s?.client?.imported,s?.build_ready,s?.traditional?.components?.quests?.imported]);
   if(content.dataset.signature!==signature){
    content.dataset.signature=signature;content.replaceChildren();
    if(!values.length&&!(fresh&&id==='imports'))content.append(node('p',id==='server'?info().auto:e.origin==='restored'?'Restored · awaiting fresh verification.':'This step will be checked during setup.','hint'));
    for(const r of values){
     if(fresh&&id==='imports'&&!r.checked_at&&['pending','found'].includes(r.state))continue;
     const box=node('div',undefined,'setup-check-row');box.dataset.state=r.state;
     box.append(node('strong',r.label),node('span',isHistorical&&r.state==='verified'&&id!=='runtime'?'Previously verified':labels[r.state]||r.state,'setup-badge'),node('p',r.detail));
     if(r.id==='rules'&&Array.isArray(r.values)){const table=node('table');for(const value of r.values){if(!Array.isArray(value))continue;const tr=node('tr');for(const item of value)tr.append(node('td',String(item)));table.append(tr);}box.append(table);}
     if(r.checked_at)box.append(node('small','Checked '+new Date(r.checked_at*1000).toLocaleString()));
     if((r.target||r.id==='opcodes'||oldOpcodeWarning(r))&&!['verified','optional','verifying'].includes(r.state)){
      const [target,label]=repair(r);
      if(target==='review-client-data')box.append(node('p','Refresh only the generated game data from the current database. Your world and characters stay in place.','hint'));
      box.append(button('setup-fix-'+r.id,label,()=>inline(target,id)));
      if(window.makeGuideLink&&r.state==='attention'){
       const help=window.makeGuideLink('verify-world','How do I resolve this check?');
       help.id='setup-guide-help-'+r.id;box.append(help);
      }
      if(['attention','input','stale'].includes(r.state)&&r.checked_at)box.append(setupLog(r));
     }
     content.append(box);
    }
   }
   const all=values.length&&values.every(r=>['verified','optional'].includes(r.state));
   const checking=values.some(r=>r.state==='verifying');
   const badge=checking?'Checking…':activeGroup===id?'Working…':all?isHistorical?'Saved':'Verified':values.some(r=>['attention','stale'].includes(r.state))?'Needs attention':id==='imports'&&fresh&&filesReady?'Selected':values.some(r=>r.state==='input')?'Needs input':values.length?'Review':'Not checked';
   say('setup-status-'+id,badge);
   const panel=$('setup-group-'+id),previous=panel.dataset.state;
   panel.dataset.state=all&&!isHistorical?'verified':checking?'verifying':'pending';
   if(all&&!isHistorical&&previous!=='verified'&&!(id==='server'&&opcodes.panel.open)){
    let expanded=false;try{expanded=localStorage.getItem('trasc.panels.'+activeProfile+'.setup-'+id)==='true';}catch{}
    if((!expanded||panel.dataset.autoOpened==='true')&&!panel.contains(document.activeElement)){delete panel.dataset.autoOpened;panel.open=false;}
   }
  }
  const summaries=$('setup-profile-summary');const ps=lastNative?.setup_profiles||{};const text=worldList.map(({id,name})=>{const p=ps[id],r=p?.saved?.rows||{};return name+': '+(p?.configured?Object.values(r).filter(v=>v.state==='verified').length+' saved checks verified':p?'Not configured':'Not inspected');}).join(' · ');if(summaries.textContent!==text)summaries.textContent=text;
  const events=$('setup-events'),eventText=JSON.stringify(e.events||[]);if(events.dataset.signature!==eventText){events.dataset.signature=eventText;events.replaceChildren();for(const v of [...(e.events||[])].reverse())events.append(node('li',new Date(v.at*1000).toLocaleTimeString()+' · '+v.text));}
  renderPlan();
  initial.render(mode);
  if(typeof window.refreshCollapsiblePanels==='function')window.refreshCollapsiblePanels();
 }
 window.renderReadiness=function(){renderOriginal();render();};
 window.guidedSetupState=status;
 window.verifyGuidedSetup=check;
 window.openOpcodeReview=async function(){
  if(currentTab!=='setup'||mode==='restore')await window.openGuidedSetup('existing');
  $('setup-group-server').open=true;opcodes.open();
 };
 window.openGuidedSetup=async function(value='existing',runCheck=false){
  rememberMode(value);tab('setup');
  const g=status();
  const unfinished=g.resumable&&g.evidence.plan.steps?.[g.evidence.plan.completed||0]?.operation;
  const failed=g.evidence.rows?.find(r=>['attention','input'].includes(r.state)||r.state==='found'&&r.checked_at);
  const target=value==='restore'?null:unfinished?currentGroup({...g.evidence,plan:{...g.evidence.plan,state:'running'}})
   :value==='new'?'imports':!g.runtimeReady?'runtime':g.ready?'final':failed?stepFor(failed):null;
  if(value==='existing'&&!lastNative?.installed)$('setup-group-imports').open=false;
  if(target)$('setup-group-'+target).open=true;
  $('setup-guide').scrollIntoView({block:'start'});
  return runCheck?check():g;
 };
 Object.assign(operationLabels,{setup_scan:'Verifying installed setup',setup_plan:'Reviewing remaining setup tasks',setup_run:'Completing setup and verification'});
 render();
 if(restored){
  try{sessionStorage.removeItem('trasc.open-restored-setup');}catch{}
  window.openGuidedSetup('restore');
 }
})();
