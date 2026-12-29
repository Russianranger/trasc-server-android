'use strict';
// Readiness is derived from the selected world's live state. A checked box is
// never a substitute for an import receipt or a file comparison.
(()=>{
 const names={custom:'TRASC Custom',traditional:'Traditional EQEmu',takp:'TAKP World'};
 // Unknown future operations are conservatively treated as possible mutations.
 const readOnlyJob=/(?:^update_checklist_scan$|_(?:status|scan|preview|verify|catalog|search|detail|history|files|diff|characters|roster)$)/;
 let profile=null,report=null,reportFingerprint=null,scanning=false,scanError='',scanGeneration=0;
 const cache=new Map();
 function el(tag,text,className){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(className)node.className=className;return node;}
 function button(id,text,handler,className='secondary'){const node=el('button',text,className);node.type='button';node.id=id;node.addEventListener('click',handler);return node;}
 async function go(id){
  try{
   if(id==='opcode-scan'){await window.openOpcodeReview();return;}
   if(/^takp-content-(quests|maps)$/.test(id)&&typeof window.reviewTakpContent==='function'){
    window.reviewTakpContent(id.slice('takp-content-'.length));return;
   }
   // Build eligibility may have changed since this tab last loaded its receipt.
   if(/^source-update-(build|fresh|deploy)$/.test(id)&&lastNative?.alive&&!busy&&typeof loadSourceUpdates==='function'){
    await loadSourceUpdates();
    if(id!=='source-update-deploy')id=sourceUpdateData?.requires_fresh_build?'source-update-fresh':'source-update-build';
   }
   if(typeof window.navigateToControl==='function')window.navigateToControl(id);
  }catch(error){notice(error.message,true);}
 }
 function text(id,value){const node=$(id);if(node&&node.textContent!==value)node.textContent=value;}
 function profileState(){return lastState&&(!lastState.profile||lastState.profile===activeProfile)?lastState:null;}
 function fingerprint(){
  const s=profileState();if(!s)return null;
  const update=s.source_update||{};
  return JSON.stringify([activeProfile,s.source,update.deployed_revision,update.staged_revision,update.update_build_ready,update.recovery_required,s.build_ready,s.binaries_ready,s.database_imported,s.maps_ready,
   s.client?.imported_at,s.client?.prepared_at,$('client-native-dll')?.checked,(s.jobs||[]).filter(j=>!readOnlyJob.test(j.operation)).map(j=>[j.id,j.operation,j.status])]);
 }
 function locked(){return !!(scanning||busy||sessionAction||!lastNative||lastNative.installing||lastNative.session_busy||lastNative.lon_input?.busy||lastClientNative?.busy||profileState()?.jobs?.some(j=>['queued','running'].includes(j.status)));}
 function invalidate(reason){if(report){report=null;reportFingerprint=null;scanError=reason||'Files or build state changed. Run the checklist again.';}}
 function renderRows(root,rows,prefix){
  const signature=JSON.stringify(rows);if(cache.get(root)===signature)return;cache.set(root,signature);
  const existing=new Map([...root.children].map(n=>[n.dataset.key,n]));
  for(const row of rows){
   let item=existing.get(row.id);
   if(!item){item=el('li',undefined,'readiness-row');item.dataset.key=row.id;const copy=el('div',undefined,'readiness-copy');copy.append(el('strong'),el('span',undefined,'readiness-detail'));item.append(el('span',undefined,'readiness-state'),copy,button(prefix+row.id,'Review',()=>go(item.dataset.target)));root.append(item);}
   existing.delete(row.id);item.dataset.state=row.state;item.dataset.target=row.target||'';
   item.querySelector('strong').textContent=row.label;item.querySelector('.readiness-detail').textContent=row.detail;
   item.querySelector('.readiness-state').textContent=({current:'✓ Checked',missing:'Missing',outdated:'Outdated',modified:'Modified',attention:'Action needed',review:'Needs review',not_applicable:'Not applicable'})[row.condition||row.state]||'Not checked';
   const action=item.querySelector('button');action.hidden=!row.target;action.textContent=row.actionLabel||'Review';
  }
  for(const item of existing.values())item.remove();
 }
 const titles={custom:'Triptych',traditional:'Traditional',takp:'TAKP'};
 let launchStage='',failure=null;
 const worldName=()=>titles[activeProfile]||worldRecord()?.name||'this world';
 const checks=()=>window.guidedSetupState?.()||{evidence:{rows:[]}};
 const current=(s)=>s&&(!s.profile||s.profile===activeProfile);
 const outstanding=(e)=>e.rows?.find(row=>['attention','input'].includes(row.state))
  ||e.rows?.find(row=>row.state==='found'&&row.checked_at)
  ||e.rows?.find(row=>row.state==='stale');
 const canUseServer=(s)=>s?.running&&['loginserver','world','eqlaunch'].every(k=>s.processes?.[k]?.running);
 async function setup(mode,runCheck=false){
  try{
   if(window.openGuidedSetup)await window.openGuidedSetup(mode,runCheck);
   else await go('setup-guide');
  }catch(error){notice(error.message,true);}
 }
 function mainAction(ignoreStage=false){
  const s=profileState(),n=lastNative,c=lastClientNative,g=checks(),e=g.evidence;
  const world=worldName(),play='Play '+world;
  const result=(kind,label,detail,extra={})=>({kind,label,detail,...extra});
  if(s?.world_update?.pending)return result('working','Updating or restoring world','Play will reopen after verification or recovery.',{disabled:true});
  if(launchStage&&!ignoreStage)return result('working',launchStage,'Keep the launcher open while this finishes.',{disabled:true});
  if(!activeProfile||!current(n)||!current(c))return result('refresh','Refresh status','Waiting for this profile’s runtime and client status.');
  if(c.alive&&(c.launch?.compiler||c.launch?.mode==='compiler'))return result('working','Compiler active','Wait for client compilation to finish, or review its progress in Controls.',{disabled:true});
  if(c.alive)return c.display_ready
   ?result('return',c.launch?.mode==='desktop'?'Return to desktop':'Return to game','The client is already open. Return without restarting it.')
   :result('working','Opening display…','The client is running. Waiting for its display.',{disabled:true});
  if((n.client_storage?.linked||n.client_storage?.staged)&&!n.client_storage.available)
   return result('sd','Review linked client','Insert the card, relink its game folder, or return to the retained internal copy.');
  const initial=s?.initial||n.initial;
  if(['staged','resume','blocked'].includes(initial?.state)){
   const task=s?.jobs?.find(j=>j.operation==='initial_world'&&['queued','running'].includes(j.status));
   return result('setup',task?'View build progress':initial.state==='blocked'?'Review initial setup':'Resume build',
    task?.progress?.message||initial.message||'Finish your first verified recovery point before playing.',{mode:'new'});
  }
  if(e.checking)return result('working','Verifying installation…','TRASC is checking the files on this device.',{disabled:true});
  if(g.resumable)return result('setup','Resume setup','Continue the saved tasks after checking completed work.',{mode:'new'});
  if(!n.installed)return result('setup','Set up '+world,'Select your files or restore a backup to get started.',{mode:'new'});
  if(!g.runtimeReady)return result('setup','Finish game services','Install the missing client runtime or graphics helpers in Setup.',{mode:g.mode==='new'?'new':'existing'});
  if(n.alive&&!s)return result('refresh','Refresh status','The runtime is open. Refresh to check the server before playing.');
  if(experimentalClient()&&s&&(!s.client_identity?.launch_supported||worldRecord().client==='tob'))
   return result('inspect','Review client compatibility',s.client_identity?.message||clientHelp[worldRecord().client]);
  if(s?.running&&!canUseServer(s))return result('logs','Review server logs','Some server processes are missing. Check the server logs before launching the game.');
  const problem=outstanding(e);
  if(s?.running&&!g.ready)return result('setup','Review setup','The server is running. Stop it in Controls before verifying this installation.',{mode:'existing'});
  if(!n.alive||g.historical){
   // Historical evidence can qualify for a recheck, never for a direct game launch.
   if(e.ready)return result('recheck','Verify & play '+world,'TRASC will open the runtime and recheck the saved installation before starting the game.');
   return result('verify','Verify '+world,'Check the saved files before playing. This may start the runtime and local database.');
  }
  if(!g.ready){
   if(problem&&problem.state!=='stale')return result('setup','Review '+problem.label,problem.detail,{mode:g.mode==='new'?'new':'existing',row:problem.id});
   if(!s.database_imported||!s.maps_ready||!s.client?.imported||!s.binaries_ready)return result('setup','Continue setup','Complete the missing world or game files on the setup page.',{mode:'new'});
   return result('verify','Verify '+world,problem?.detail||'Check the installed files and local database. Verification keeps your saved world in place.');
  }
  const deployment=worldFamily()==='custom'?null:s[worldFamily()]?.deployment;
  if(!s.running&&(!s.database_imported||!s.binaries_ready||!s.maps_ready||!s.client?.imported||
     (worldFamily()!=='custom'&&!deployment?.start_allowed))){
   return result('setup','Review server setup',deployment?.message||'The installed server is not ready to start. Review the world files and deployment.',{mode:'existing'});
  }
  return result('play',play,s.running?'Your server is running. Open the game using this profile’s client.':'TRASC will start the server, wait for it to finish starting, then open the game.');
 }
 function stage(label){launchStage=label;renderSessionControls();}
 // Polling refreshes manual buttons even during a guided launch. Keep manual
 // starts locked until the guided action finishes, without blocking Stop client.
 const manualStarts=['client-launch','client-desktop','client-prefix-repair'];
 function clientUnavailable(client){
  return !client||client.alive||client.busy||(typeof sdkDownloadActive==='function'&&sdkDownloadActive());
 }
 function guard(selected){
  if(selected!==activeProfile||!current(lastNative)||!current(lastClientNative))throw Error('The selected world changed. Check its status before playing.');
 }
 async function launchGuidedGame(){
  const selected=activeProfile,action=mainAction();
  if(action.disabled||locked())return;
  if(failure&&$('notice').textContent===failure.message)$('notice').hidden=true;
  failure=null;
  // Setup launches use the same progress, retry and log controls as Play.
  if(action.kind==='play'&&currentTab==='setup'){tab('play');window.scrollTo(0,0);}
  if(action.kind==='sd'){$('world-storage-link').click();return;}
  if(action.kind==='inspect'){await go('client-import');return;}
  if(action.kind==='setup'){
   await setup(action.mode);
   if(action.row&&selected===activeProfile)await go(action.row==='opcodes'?'opcode-scan':'setup-fix-'+action.row);
   return;
  }
  if(action.kind==='refresh'){await poll();return;}
  if(action.kind==='logs'){openLogs('server');return;}
  let ownsBusy=false,area='launcher';
  try{
   if(action.kind==='return'){
    if($('client-view').disabled)return;
    busy++;ownsBusy=true;area='client';stage('Opening the display…');
    await api('client_view');
    return;
   }
   if(action.kind==='verify'||action.kind==='recheck'){
    stage('Verifying '+worldName()+'…');
    const g=await window.verifyGuidedSetup();
    guard(selected);
    if(!g.ready||!checks().ready){await setup('existing');return;}
    if(action.kind==='verify'){
     const next=mainAction(true);
     notice(next.kind==='play'?'Required installation checks passed. You can now play '+worldName()+'.':next.detail);
     return;
    }
   }
   if(locked())throw Error('Finish the current task before starting the game.');
   busy++;ownsBusy=true;
   stage('Checking local services…');
   // Refresh each boundary before any launch. The normal status timer can be in flight.
   const n=await api('native_state',{},10000);guard(selected);
   if(!current(n)||!n.alive||n.installing||n.session_busy||n.lon_input?.busy)throw Error('The runtime is no longer available. Check this profile again.');
   lastNative=n;
   const c=await clientRuntimeState();guard(selected);
   if(clientUnavailable(c))throw Error('The client is already open or busy. Wait for it to finish.');
   const live=await api('state',{},10000);guard(selected);
   if(live.profile!==selected||live.jobs?.some(j=>['queued','running'].includes(j.status)))throw Error('The selected server is busy or changed. Wait and check again.');
   render(live);
   const fresh=mainAction(true);
   if(fresh.kind!=='play')throw Error(fresh.detail||'Check the installation before starting the game.');
   area='server';
   if(!live.running){
    lifecycleErrors.server='';
    stage('Starting the server…');
    await serverAction('start');
    guard(selected);
   }
   // The backend start job waits for the world endpoint. A single surviving
   // process also counts as "running", so check the login, world and zone launcher.
   const ready=await api('state',{},10000);guard(selected);
   if(ready.profile!==selected||!canUseServer(ready)||ready.jobs?.some(j=>['queued','running'].includes(j.status)))throw Error('The server did not finish starting. Check the server logs.');
   render(ready);
   if(!checks().ready)throw Error('The installation changed at startup. Review Setup before opening the client.');
   area='client';
   stage('Opening the game…');
   const client=await clientRuntimeState();guard(selected);
   if(clientUnavailable(client))throw Error('The client is already open or busy. Check Controls.');
   lifecycleErrors.client='';
   // Reuse the original native launcher so saved options, compatibility prompts,
   // controller capture release and user cancellation work exactly as in Controls.
   await launchEmbeddedClient('client');
  }catch(error){
   if(selected===activeProfile){
    failure={area,message:error.message};
    notice(error.message,true);
   }
  }finally{
   if(ownsBusy)busy--;
   launchStage='';renderSessionControls();
   await poll().catch(()=>{});
  }
 }
 window.launchGuidedGame=launchGuidedGame;
 window.guidedPlayDecision=()=>mainAction();
 function openLogs(category){
  tab('logs');
  const target=document.querySelector('[data-log-category="'+category+'"]');
  if(target){
   const card=target.closest('article.card');
   if(card?.dataset.controllerCardCollapsed==='true')card.querySelector('[data-controller-card-heading]')?.click();
   target.click();target.focus();target.scrollIntoView({block:'nearest'});
  }
 }
 function updateTarget(row){
  const targets={source:'source-update-check',build:profileState()?.source_update?.requires_fresh_build?'source-update-fresh':'source-update-build',deployed:'source-update-deploy',quests:worldFamily()==='custom'?'quest-scan':worldFamily()==='takp'?'takp-setup':'content-git',plugins:worldFamily()==='custom'?'quest-scan':worldFamily()==='takp'?'takp-setup':'content-git',lua_modules:worldFamily()==='custom'?'quest-scan':worldFamily()==='takp'?'takp-setup':'content-git',maps:worldFamily()==='takp'?'takp-setup':'maps-git',assets:'opcode-scan',lon:'lon-scan',client_data:'export-client',database:'database'};
  if(row.state==='not_applicable')return null;
  if(worldFamily()==='takp'&&['quests','lua_modules','maps'].includes(row.id))return 'takp-content-'+(row.id==='maps'?'maps':'quests');
  if(row.id==='build')return targets.build;
  if(row.id==='assets'||row.id==='opcodes')return 'opcode-scan';
  const target=row.action?.target;
  return target&&(!window.launcherControlAvailable||window.launcherControlAvailable($(target)))?target:targets[row.id];
 }
 async function scan(){
  if(locked())return;
  if(!lastNative?.alive){if(!$('runtime-open').disabled)$('runtime-open').click();return;}
  const selected=activeProfile,generation=++scanGeneration;scanning=true;scanError='';report=null;renderReadiness();
  try{
   const result=await job('update_checklist_scan',{client_options:{native_dinput8:$('client-native-dll')?.checked!==false}});
   if(generation!==scanGeneration||selected!==activeProfile)return;
   if(result.profile!==selected||!Array.isArray(result.rows))throw Error('The checklist did not return results for this world. Try again.');
   report=result;reportFingerprint=fingerprint();
  }catch(error){if(generation===scanGeneration)scanError=error.message;}
  finally{if(generation===scanGeneration)scanning=false;renderReadiness();}
 }
 function mount(){
  const play=$('play-checklist'),guide=$('setup-guide'),updates=$('update-checklist');if(!play||!guide||!updates)return false;
  if(play.dataset.ready)return true;play.dataset.ready='true';
  const hero=el('section',undefined,'guided-play');hero.setAttribute('aria-labelledby','play-title');
  const intro=el('div',undefined,'play-intro readiness-hero');
  const create=(tag,id,cls)=>{const n=el(tag,undefined,cls);n.id=id;return n;};
  const title=create('h2','play-title'),description=create('p','play-readiness-summary');
  description.setAttribute('role','status');
  const actions=el('div',undefined,'buttons');
  actions.append(button('play-primary','Checking…',launchGuidedGame,''),
   button('play-manage','Review setup',()=>setup(checks().resumable?'new':'existing')));
  const problem=create('div','play-problem');
  problem.append(create('p','play-error'),button('play-log','View logs',()=>openLogs(failure?.area||'launcher')));
  intro.append(create('div','play-world','eyebrow'),title,description,actions,problem,create('p','play-login-note'));
  const panel=el('details',undefined,'play-verification');panel.id='play-verification';
  panel.open=matchMedia('(min-width: 900px) and (min-height: 650px)').matches;
  const heading=create('summary','play-sync-summary'),bars=create('div','play-bars'),list=create('ul','play-checks');
  bars.setAttribute('aria-hidden','true');
  panel.append(heading,bars,create('p','play-checked-at'),list);
  hero.append(intro,panel);play.append(hero);
  const quick=el('div',undefined,'buttons readiness-shortcuts');
  quick.append(button('play-controls','Controller mappings',()=>go('controller-layer')),button('play-content','Customize gameplay',()=>go('gameplay')),button('play-backup','Back up this world',()=>go('session-export')),button('play-updates','Review server updates',()=>go($('world-update')&&!$('world-update').hidden?'world-go':'update-checklist')));
  play.append(quick);
  updates.append(el('h2','Source comparison'),el('p','Compare the installed world with your imported source and recorded component revisions. This check does not download, replace, or delete files.','hint'));
  const buttons=el('div',undefined,'buttons');buttons.append(button('update-checklist-scan','Compare with imported source',scan,''),button('update-checklist-source','Review source updates',()=>go('source-update-check')),button('update-opcodes','Opcodes',()=>go('opcode-scan')));updates.append(buttons);
  const summary=el('p');summary.id='update-checklist-summary';summary.setAttribute('role','status');summary.setAttribute('aria-live','polite');updates.append(summary);
  const revisions=el('p',undefined,'hint');revisions.id='update-checklist-revisions';updates.append(revisions);
  const updateRows=el('ul',undefined,'readiness-list');updateRows.id='update-checklist-rows';updates.append(updateRows);
  const stages=el('ol',undefined,'update-workflow');
  for(const message of ['Compare installed files with imported source and inspect any conflicts.','Review each change and use the existing backup and deployment tools.','After applying changes, verify the installed profile in Setup.'])stages.append(el('li',message));
  updates.insertBefore(stages,buttons);
  updates.append(button('update-checklist-verify','Verify installed profile',()=>setup('existing',true)));
  updates.append(el('p','Source, quests, maps and database content can have different revisions. “Needs review” remains visible when a component cannot be verified. Use its Review button, then check again after applying changes.','hint'));
  return true;
 }
 function renderPlay(){
  const a=mainAction(),g=checks(),e=g.evidence,rows=e.rows||[];
  for(const id of manualStarts){
   const control=$(id);
   if(launchStage){control.dataset.guidedLock='true';control.disabled=true;}
   else if(control.dataset.guidedLock){
    delete control.dataset.guidedLock;
    control.disabled=!!(clientUnavailable(lastClientNative)||activeUiActions.has(id));
   }
  }
  const primary=$('play-primary');
  text('play-primary',a.label);
  primary.disabled=!!(a.disabled||locked()||(a.kind==='return'&&$('client-view')?.disabled));
  const verified=g.ready&&a.kind==='play',saved=!!g.historical;
  const header={sd:'Game folder unavailable',working:'Please wait',return:'Session open',refresh:'Checking your world',recheck:'Welcome back',verify:'Check your installation',setup:g.resumable?'Pick up where you left off':'Finish setup',logs:'Server needs attention',play:'Ready to play'};
  text('play-title',failure?(a.kind==='return'?'Couldn’t open the display':'Couldn’t start the game'):header[a.kind]);
  text('play-world',worldRecord()?.name||names[activeProfile]||'Selected world');
  text('play-readiness-summary',a.detail);
  const review=$('play-manage');review.hidden=a.kind==='setup';review.disabled=!!launchStage;
  $('play-problem').hidden=!failure;
  text('play-error',failure?.message||'');
  text('play-log','View '+(failure?.area||'launcher')+' logs');
  const note=$('play-login-note');
  note.hidden=!verified||!!e.device_checks?.world_entry;
  text('play-login-note',worldFamily()==='traditional'?'At first login, enter a zone to confirm client compatibility.':'On your first login, enter a zone to confirm your character loads.');
  const list=$('play-checks'),bars=$('play-bars'),panel=$('play-verification');
  const good=g.verified||0,required=g.required||0;
  const count=required?good+' of '+required+' required checks passed':'No results yet';
  text('play-sync-summary',(saved?'Saved results · ':'')+count);
  text('play-checked-at',saved?'Previous checks only. Verify again on this device.':e.checked_at?'Last check · '+new Date(e.checked_at*1000).toLocaleString():'Verify the installation to see results.');
  panel.dataset.state=saved?'saved':g.ready?'verified':'pending';
  const key=JSON.stringify([activeProfile,rows.map(r=>[r.label,r.state]),saved]);
  if(cache.get(list)!==key){
   cache.set(list,key);list.replaceChildren();bars.replaceChildren();
   const labels={verified:'Passed',optional:'At login',input:'Needs input',attention:'Review',found:'Found',stale:'Recheck',verifying:'Checking',restored:'Restored'};
   for(const row of rows){
    const item=el('li');item.dataset.state=row.state;
    item.append(el('span',row.label),el('strong',labels[row.state]||'Pending'));list.append(item);
    if(row.state!=='optional'){const bar=el('i');bar.dataset.state=row.state;bars.append(bar);}
   }
  }
 }
 window.renderReadiness=function(){
  if(!mount())return;
  if(profile!==activeProfile){profile=activeProfile;report=null;reportFingerprint=null;scanError='';failure=null;++scanGeneration;scanning=false;cache.clear();}
  if(report&&(!lastNative?.alive||reportFingerprint!==fingerprint()))invalidate();
  renderPlay();
  const scanButton=$('update-checklist-scan');scanButton.textContent=scanning?'Checking files…':lastNative?.alive?'Compare with imported source':'Open runtime to check';scanButton.disabled=locked()||!lastNative?.installed;
  $('update-checklist-verify').disabled=scanButton.disabled||!!profileState()?.running||!!lastClientNative?.alive;
  const summary=report?report.rows.reduce((c,r)=>{c[r.state]=(c[r.state]||0)+1;return c;},{}):null;
  const message=scanning?'Checking files. Progress and cancellation are available in the activity panel.':scanError||(!lastNative?.alive?'Open this world’s runtime to inspect its files.':report?`${summary.current||0} checked · ${summary.attention||0} need action · ${summary.review||0} need review. Checked ${new Date(report.scanned_at*1000).toLocaleTimeString()}.`:'Not checked in this session. Run this after updating source, deploying binaries or synchronizing content.');
  text('update-checklist-summary',message);
  const revision=record=>record?.revision||record?.commit||'Not recorded';
  text('update-checklist-revisions',report?'Imported source: '+revision(report.source)+' · Staged build: '+revision(report.staged)+' · Deployed: '+revision(report.deployed):'');
  renderRows($('update-checklist-rows'),report?report.rows.map(row=>({...row,target:updateTarget(row),actionLabel:['assets','opcodes'].includes(row.id)?'Review opcodes':'Review'})):[],'update-row-');
 };
 Object.assign(operationLabels,{update_checklist_scan:'Checking installed world files'});
 // Native imports/restores can replace a world outside the backend job queue.
 document.addEventListener('click',event=>{const id=event.target.closest('button')?.id||'';if(/^(session-import|client-import|file-copy|file-move|file-upload|cleanup-delete|runtime-online|runtime-offline)/.test(id)){invalidate('World files may have changed. Check again when the operation finishes.');renderReadiness();}},true);
 window.renderReadiness();
})();
