'use strict';
const $=id=>document.getElementById(id), pending=new Map(),activeUiActions=new Set();
let activeProfile=null,lastClientNative=null;
let databaseCandidates=[],databaseScanning=false,databaseScanGeneration=0;
let seq=0,currentTab='play',lastState=null,lastNative=null,busy=0,rulesLoaded=false,rulesValues={},initialSettings=false,polling=false,sessionAction=null;
let lifecycleErrors={profile:null,runtime:'',server:'',client:''};
function lifecycleKind(id){return /^runtime-(open|close)$/.test(id)?'runtime':/^(start|stop|restart)-server$/.test(id)?'server':/^client-(launch|desktop|stop)$/.test(id)?'client':null;}
window.nativeReply=(id,response)=>{const p=pending.get(id);if(!p)return;pending.delete(id);clearTimeout(p.timer);response.ok?p.resolve(response.result):p.reject(new Error(response.error));};
function api(op,args={},timeoutMs=0){return new Promise((resolve,reject)=>{const id=String(++seq);const timer=timeoutMs?setTimeout(()=>{pending.delete(id);reject(new Error('Status check timed out.'));},timeoutMs):null;pending.set(id,{resolve,reject,timer});if(!window.Trasc){pending.delete(id);clearTimeout(timer);reject(new Error('Open this interface in the TRASC Android app.'));return;}Trasc.call(id,op,JSON.stringify(activeProfile?{...args,__profile:activeProfile}:args));});}
function notice(text,error=false,actionId=''){
 const box=$('notice');box.hidden=false;box.classList.toggle('error',error);box.textContent=text;
 if(error)window.addGuideIssueLink?.(box,text,actionId);
}
function bytes(n){if(n==null)return '—';return n>=1073741824?(n/1073741824).toFixed(1)+' GB':n>=1048576?(n/1048576).toFixed(1)+' MB':(n/1024).toFixed(0)+' KB';}
function ready(id,ok){$(id).textContent=ok?'Ready':'Required';$(id).classList.toggle('done',ok);}
function tab(name){if(!$(name)?.classList.contains('tab'))return;if(typeof launcherTabAllowed==='function'&&!launcherTabAllowed(name))return;if(currentTab==='client'&&name!=='client')api('controller_capture',{active:false}).catch(()=>{});currentTab=name;if(typeof window.placeSetupTools==='function')window.placeSetupTools(name);document.body.dataset.scene=name;renderOverview();document.querySelectorAll('.tab').forEach(e=>e.classList.toggle('active',e.id===name));document.querySelectorAll('nav [data-tab]').forEach(e=>e.classList.toggle('active',e.dataset.tab===name));if(typeof syncLauncherNavigation==='function')syncLauncherNavigation();window.renderOfflineBuild?.();if(typeof renderImprovedUi==='function')renderImprovedUi();if(name==='setup'&&typeof loadCustomDeployment==='function')loadCustomDeployment().catch(e=>notice(e.message,true));if(name==='client'&&typeof loadController==='function')loadController().catch(e=>notice(e.message,true));if(name==='gameplay'&&typeof refreshEraStatus==='function')refreshEraStatus().catch(e=>notice(e.message,true));if(name==='spire'&&typeof loadSpire==='function')loadSpire().catch(e=>notice(e.message,true));if(name==='bots'&&typeof loadBots==='function')loadBots().catch(e=>notice(e.message,true));if(name==='build'&&typeof loadSourceUpdates==='function')loadSourceUpdates().catch(e=>notice(e.message,true));if(name==='client'&&typeof loadClientConnection==='function')loadClientConnection().catch(e=>notice(e.message,true));if(['client','appearance'].includes(name)&&typeof loadTakpSkeletons==='function')loadTakpSkeletons().catch(e=>notice(e.message,true));if(name==='files')browse().catch(e=>notice(e.message,true));if(name==='logs'){logs().catch(()=>{});loadLogRetention().catch(e=>notice(e.message,true));}}
window.appBack=()=>{if(!window.closeUserGuide?.())tab('play');};
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>tab(b.dataset.tab)));
function action(id,fn){$(id).addEventListener('click',async()=>{const b=$(id),profile=activeProfile,kind=lifecycleKind(id);b.disabled=true;busy++;activeUiActions.add(id);if(kind)lifecycleErrors[kind]='';renderSessionControls();try{await fn();}catch(e){if(kind&&profile===activeProfile)lifecycleErrors[kind]=e.message;notice(e.message,true,id);}finally{activeUiActions.delete(id);busy--;b.disabled=false;renderSessionControls();poll().catch(()=>{});}});}
const operationLabels={import_content:'Importing world content',import_client_ui:'Importing client UI skin',client_dll_download:'Preparing Microsoft toolchain',ferry_service_status:'Checking Qeynos–Erudin route',ferry_service_preview:'Previewing route changes',ferry_service_apply:'Saving route changes',boat_trial_status:'Checking ferry',boat_trial_preview:'Previewing ferry changes',boat_trial_apply:'Saving ferry changes',start:'Starting server',stop:'Stopping server',spire_catalog:'Loading Spire',spire_search:'Searching content',spire_detail:'Loading record',spire_preview:'Validating changes',spire_apply:'Saving content',spire_history:'Loading change history'};
Object.assign(operationLabels,{activate_client_ui:'Saving client UI skin',restore_client_ui:'Restoring client UI settings',era_preview:'Reviewing era rules',era_apply:'Applying era rules',era_restore:'Restoring database default'});
Object.assign(operationLabels,{bots_storage_preview:'Reviewing bot storage',bots_storage_enable:'Backing up and enabling bot storage',bots_preview:'Reviewing companions',bots_generate:'Generating companions',bots_socials_preview:'Reviewing summon buttons',bots_socials_install:'Saving summon buttons',bots_socials_restore:'Restoring character buttons'});
Object.assign(operationLabels,{source_update_preview:'Checking source update',source_update_apply:'Applying reviewed source changes',build_update:'Building updated source',deploy_update:'Deploying updated binaries',set_takp_skeletons:'Updating skeleton models'});
Object.assign(operationLabels,{takp_setup:'Downloading TAKP world files',takp_initialize_database:'Initializing TAKP database and playerbots',takp_create_account:'Creating local TAKP account'});
Object.assign(operationLabels,{client_spellbook_apply:'Applying the 1,440-slot client patch',client_spellbook_restore:'Restoring the original client executable',quest_sync_scan:'Scanning quests and plugins',quest_sync_apply:'Synchronizing reviewed scripts',lon_data_scan:'Validating Legends of Norrath data',lon_data_apply:'Installing reviewed Legends of Norrath data',lon_data_verify:'Checking deployed card data',custom_deployment_recover:'Recovering Custom content'});
function operationLabel(operation){return operationLabels[operation]||operation.replaceAll('_',' ');}
async function job(operation,args={}){
 const j=await api(operation,args);notice(operationLabels[operation]?operationLabel(operation)+'…':operationLabel(operation)+' started.');
 for(;;){await new Promise(r=>setTimeout(r,1400));const state=await api('state');render(state);const item=state.jobs.find(x=>x.id===j.id);if(!item)throw new Error('Operation status was lost. Check logs.');if(['error','cancelled'].includes(item.status))throw new Error(item.error||'Operation cancelled.');if(item.status==='done'){const result=item.result||{};notice(operation==='start'?'Server started. Verify zone readiness in server logs.':result.message||'Operation completed.');return result;}}
}
const tabStories={
 'second-screen':['Second screen','Keep your map, inventory, class icon or hotkeys on a separate display during play.'],
 theme:['Launcher appearance','Choose the artwork and colors for all worlds. Your in-game interface stays the same.'],
 play:['Your next adventure.','Check your world, finish setup and return to the game.'],
 appearance:['Make it your world.','Choose player models and the look of your game interface.'],
 setup:['Set up your world','Choose your files, prepare the game and verify this profile.'],
 server:['Your realm awaits.','Launch your world, manage connections and preserve your adventures.'],
 gameplay:['Shape the adventure.','Tune the rules and bring your world to life.'],
 build:['Keep your world current.','Update your world and review the last result.'],
 bots:['Gather your companions.','Create your character’s roster and prepare summon buttons for the journey.'],
 spire:['Discover your world.','Explore items, creatures, merchants and the treasures they hold.'],
 fixes:['Restore the journey.','Find world repairs and client recovery tools in one place.'],
 database:['The world’s memory.','Preserve characters, explore records and manage your database.'],
 client:['Beyond the gate.','Return to your adventure with your saved controls and settings.'],
 files:['Pack for the journey.','Find and organize the files that make your world.'],
 logs:['Chronicles of your realm.','Review recent events and gather clues when something goes wrong.']
};
function renderOverview(){const [title,summary]=tabStories[currentTab]||tabStories.setup;$('headline').textContent=currentTab==='server'&&lastState?.running?'Your world is running.':title;$('summary').textContent=worldFamily()==='takp'&&currentTab==='setup'?'Download your TAKP forks, prepare the local world and bring in your Windows TAKP client.':worldFamily()==='takp'&&currentTab==='build'?'Compile and stage the pinned TAKP server with playerbots.':worldFamily()==='traditional'&&currentTab==='build'?'Prepare a copy of the tested source, then compile and stage its binaries.':summary;}
function statusBadge(id,label,state){const el=$(id);if(!el)return;el.textContent=label;el.dataset.state=state;el.classList.toggle('online',state==='running');}
function clientStopBlocked(s=lastClientNative){return !s?.alive||!!(s.busy||lastNative?.session_busy||['client-stop','session-import','session-export','session-import-all','session-export-all','files-session-export-all'].some(id=>activeUiActions.has(id))||(s.profile&&activeProfile&&s.profile!==activeProfile));}
function renderClientActivity(s){
 lastClientNative=s;window.renderOfflineBuild?.();if(typeof syncProfileControls==='function')syncProfileControls();if(typeof cleanupControls==='function')cleanupControls();
 let label='Client · Stopped',state='stopped';
 if(!s.busy&&(lifecycleErrors.client||s.launch?.phase==='error')){label='Client · Error';state='error';}
 else if(s.alive){
  const launch=s.launch||{};
  if(launch.compiler||launch.mode==='compiler'){label='Client · Compiler active';state='busy';}
  else if(launch.mode==='desktop'){label='Client · Wine desktop';state='busy';}
  else if(['stopped','error'].includes(launch.phase)){label='Client · Closing';state='busy';}
  else {const sample=launch.thread_sample,fresh=sample&&Date.now()/1000-sample.sampled_at<25;
   label=fresh&&sample.game_running?'Client · Running in background':s.display_ready?'Client · Runtime open':'Client · Starting';state=fresh&&sample.game_running?'running':'busy';}
 }else if(s.busy){label='Client · Preparing';state='busy';}
 statusBadge('client-badge',label,state);
 $('client-stop').disabled=clientStopBlocked(s);
 if(typeof renderBotsControls==='function')renderBotsControls();
 if(typeof renderSourceUpdatesControls==='function')renderSourceUpdatesControls();
 if(typeof renderTakpSkeletonControls==='function')renderTakpSkeletonControls();
 if(typeof renderClientConnectionControls==='function')renderClientConnectionControls();
 if(typeof renderSpellbookCompatibilityControls==='function')renderSpellbookCompatibilityControls();
 if(typeof renderClientCompatibilityWarnings==='function')renderClientCompatibilityWarnings();
 if(typeof renderCustomDeploymentControls==='function')renderCustomDeploymentControls();
 if(typeof renderImprovedUi==='function')renderImprovedUi();
}
function renderSessionControls(){
 if(lastNative?.app_version)$('launcher-version').textContent='TRASC · '+lastNative.app_version;
 window.renderWorldUpdate?.();
 window.renderOfflineBuild?.();
 if(lifecycleErrors.profile!==activeProfile)lifecycleErrors={profile:activeProfile,runtime:'',server:'',client:''};
 const n=lastNative,s=lastState,active=s?.jobs?.find(j=>['queued','running'].includes(j.status));
 const runtimeAction=activeUiActions.has('runtime-open')?'Starting':activeUiActions.has('runtime-close')?'Stopping':n?.installing?'Installing':n?.session_busy?'Transferring':null;
 statusBadge('runtime-badge','Runtime · '+(runtimeAction|| (lifecycleErrors.runtime?'Error':!n?'Status unavailable':n.alive?'Running':n.installed?'Stopped':'Not installed')),runtimeAction?'busy':lifecycleErrors.runtime?'error':!n?'unknown':n.alive?'running':'stopped');
 const blocked=!!(busy||sessionAction||n?.installing||n?.session_busy||n?.lon_input?.busy||active);
 $('runtime-open').disabled=blocked||!n?.installed||!!n?.alive;
 $('runtime-close').disabled=blocked||!n?.alive;
 $('start-server').disabled=blocked||s?.world_update?.pending||!n?.alive||!s||!!s.running||!s.binaries_ready||!s.database_imported;
 $('stop-server').disabled=$('restart-server').disabled=blocked||!n?.alive||!s?.running;
 $('client-stop').disabled=clientStopBlocked();
 const operation=sessionAction||active?.operation;
 const recentLifecycle=[...(s?.jobs||[])].reverse().find(j=>['start','stop','restart'].includes(j.operation));
 if(['start','stop','restart'].includes(operation)){statusBadge('badge','Server · '+({start:'Starting',stop:'Stopping',restart:'Restarting'}[operation]),'busy');}
 else if(lifecycleErrors.server||recentLifecycle?.status==='error'){statusBadge('badge','Server · Error','error');}
 else if(!n){statusBadge('badge','Server · Status unavailable','unknown');}
 else if(!n.alive){statusBadge('badge','Server · Offline','stopped');}
 else if(!s){statusBadge('badge','Server · Status unavailable','unknown');}
 else {statusBadge('badge',s.running?'Server · Running':'Server · Stopped',s.running?'running':'stopped');}
 if(typeof syncProfileControls==='function')syncProfileControls();
 if(typeof dllControls==='function')dllControls();
 if(typeof cleanupControls==='function')cleanupControls();
 if(typeof renderEraRules==='function')renderEraRules();
 if(typeof renderBotsControls==='function')renderBotsControls();
 if(typeof renderSourceUpdatesControls==='function')renderSourceUpdatesControls();
 if(typeof renderTakpSkeletonControls==='function')renderTakpSkeletonControls();
 if(typeof renderClientConnectionControls==='function')renderClientConnectionControls();
 if(typeof renderSpellbookCompatibilityControls==='function')renderSpellbookCompatibilityControls();
 if(typeof renderClientCompatibilityWarnings==='function')renderClientCompatibilityWarnings();
 if(typeof renderCustomDeploymentControls==='function')renderCustomDeploymentControls();
 renderDatabaseSelection();
 if(typeof renderImprovedUi==='function')renderImprovedUi();
}
function render(s){lastState=s;renderSessionControls();renderOverview();if(typeof renderBoatTrial==='function')renderBoatTrial();if(typeof renderFerryService==='function')renderFerryService();$('free').textContent=bytes(s.free_bytes);
 $('nektulos-status').textContent=s.nektulos?.applied?'Legacy pair applied · original backup: backups/nektulos/'+s.nektulos.backup:s.nektulos?.legacy_ready?'Both legacy files are available.':'Import both legacy Nektulos files before applying the fix.';if(typeof renderClientStatus==='function')renderClientStatus(s.client);ready('source-ready',!!s.source);ready('maps-ready',s.maps_ready);ready('database-ready',s.database_imported);
 $('source-info').textContent=s.source?JSON.stringify(s.source,null,2):'Import a server repository in Setup.';
 const world=worldFamily(s.profile)==='takp'?s.takp:worldFamily(s.profile)==='traditional'?s.traditional:null;
 $('build-status').textContent=world?((world.deployment?.deployed_valid||world.build?.deployed_valid)&&!world.build?.staged_valid?'Nine verified binaries deployed.':world.build?.staged_message||(world.build?.staged_valid?'Nine verified binaries staged.':'No staged build yet.'))+' '+(world.deployment?.message||'Import world content to check deployment readiness.'):(s.build_ready?'A successful build is ready to deploy.':'No staged build yet.')+(s.binaries_ready?' Deployed binaries are available.':'')+(s.rollback_ready?' Previous binaries can be restored.':'');
 $('pending-rules').textContent=s.settings.rules_pending_restart?'Settings saved · restart required.':'';
 $('endpoint').textContent=$('login-address').textContent=s.settings.ip+':'+s.settings.login_port;
 if(!initialSettings){if(s.settings.maps_url?.trim())$('maps-url').value=s.settings.maps_url;$('server-ip').value=s.settings.ip;$('source-url').value=s.settings.repo;$('source-ref').value=s.settings.ref;$('workers').value=s.settings.workers;$('build-jobs').value=['traditional','takp'].includes(worldFamily(s.profile))&&![1,2].includes(Number(s.settings.jobs))?'1':s.settings.jobs;initialSettings=true;}
 $('processes').replaceChildren();for(const [name,p]of Object.entries(s.processes)){const row=document.createElement('div');row.className='process';const title=document.createElement('strong');title.textContent=name;const state=document.createElement('span');state.textContent=p.running?'Running · '+p.pid:'Stopped · '+p.exit;if(!p.running)state.className='failed';row.append(title,state);$('processes').append(row);}if(!Object.keys(s.processes).length)$('processes').textContent='No server processes running.';
 const running=s.jobs.find(j=>j.status==='running'||j.status==='queued');if(running){$('activity').hidden=false;$('activity-title').textContent=operationLabel(running.operation);$('activity-detail').textContent=running.progress?.message||'In progress · open Logs for command output';$('cancel').hidden=false;}else if(!busy){$('activity').hidden=true;}
 if(typeof renderSdkDownload==='function')renderSdkDownload(s);
}
// A successful profile switch or restore owns one WebView reload. A final
// action poll must not reload again while the new document is being loaded.
let launcherReloading=false;
function reloadLauncher(){
 if(launcherReloading)return;
 launcherReloading=true;
 try{location.reload();}catch(error){launcherReloading=false;throw error;}
}
async function poll(){
 if(polling||launcherReloading||window.worldStorageBusy)return;polling=true;
 try{await Promise.allSettled([
  (async()=>{let nativeKnown=false;try{
   const n=await api('native_state',{},10000);nativeKnown=true;lastNative=n;if(typeof window.restoreLauncherAppearanceReceipt==='function')window.restoreLauncherAppearanceReceipt(n);if(typeof renderProfile==='function'&&!renderProfile(n))return;$('runtime-status').textContent=n.status;ready('runtime-ready',n.installed);
   if(n.session_busy||n.installing){lastState=null;$('activity').hidden=false;$('activity-title').textContent=n.session_busy?'Profile backup or restore':'Runtime installation';$('activity-detail').textContent=n.status+(n.session_busy&&n.session_total>0?' · '+bytes(n.session_bytes||0)+' / '+bytes(n.session_total):'');$('cancel').hidden=!n.session_busy||!n.session_cancellable;}
   else if(n.alive){render(await api('state',{},10000));}
   else {lastState=null;$('free').textContent=bytes(n.free_bytes);if(!busy)$('activity').hidden=true;}
  }catch(e){if(!nativeKnown)lastNative=null;lastState=null;$('runtime-status').textContent=e.message;}
  finally{renderSessionControls();renderOverview();}})(),
  (async()=>{try{if(typeof clientRuntimeState==='function')await clientRuntimeState();else renderClientActivity(await api('client_native_state',{},10000));}
   catch(e){lastClientNative=null;if(typeof syncProfileControls==='function')syncProfileControls();if(typeof cleanupControls==='function')cleanupControls();statusBadge('client-badge','Client · Status unavailable','unknown');}})()
 ]);}finally{polling=false;if(typeof checkClientConnectionStatus==='function')checkClientConnectionStatus();if(typeof checkSpellbookCompatibilityStatus==='function')checkSpellbookCompatibilityStatus();if(typeof checkCustomDeploymentStatus==='function')checkCustomDeploymentStatus();if(typeof checkEraStatus==='function')checkEraStatus();}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll();});
function selectedDatabaseCandidate(){return databaseCandidates.find(c=>c.id===$('db-candidate').value);}
function databaseArchiveName(c){const [archive,member]=c.id.split('!'),name=archive.split('/').pop();return member&&databaseCandidates.filter(x=>x.kind==='peq_bundle'&&x.id.split('!')[0]===archive).length>1?name+' / '+member.split('/').slice(0,-1).join('/'):name;}
function databaseModified(c){const value=c.modified;return typeof value==='number'&&Number.isFinite(value)&&Number.isFinite(new Date(value*1000).getTime())?value:null;}
function databaseMetadata(c){const modified=databaseModified(c);return bytes(c.size)+(modified===null?' · modified time unavailable':' · modified '+new Date(modified*1000).toLocaleString());}
function databaseCandidateOrder(a,b){
 const sort=$('db-sort').value;
 const value=c=>sort==='modified_desc'?databaseModified(c):typeof c.size==='number'&&Number.isFinite(c.size)&&c.size>=0?c.size:null;
 if(sort==='size_desc'||sort==='modified_desc'){
  const av=value(a),bv=value(b);
  if(av===null&&bv!==null)return 1;
  if(bv===null&&av!==null)return -1;
  if(av!==null&&bv!==null&&av!==bv)return bv-av;
 }else{
  const rank=c=>c.kind==='peq_bundle'?0:c.kind==='unsupported_bundle'?1:c.origin==='source'?3:2;
  const difference=rank(a)-rank(b);if(difference)return difference;
 }
 return a.id<b.id?-1:a.id>b.id?1:0;
}
function renderDatabaseSelection(){
 const c=selectedDatabaseCandidate(),blocked=!!(busy||databaseScanning||sessionAction),unsupported=c?.kind==='unsupported_bundle',catalogOnly=worldFamily()==='takp',wrongProfile=c?.kind==='peq_bundle'&&worldFamily()!=='traditional';
 $('db-card-title').textContent=catalogOnly?'Database files':'Select database';
 $('db-candidate-label').textContent=catalogOnly?'Database file to review':'Database to import';
 $('upload-db').textContent=catalogOnly?'Choose file to review':'Choose database file';
 $('import-db').textContent=c?.kind==='peq_bundle'?'Import complete PEQ database':'Import selected database';
 $('import-db').disabled=blocked||!c||unsupported||wrongProfile||catalogOnly;
 $('db-candidate').disabled=databaseScanning;
 $('db-sort').disabled=databaseScanning;
 $('db-parts').replaceChildren();$('db-parts').hidden=catalogOnly||c?.kind!=='peq_bundle';
 if(databaseScanning)$('db-detail').textContent='Checking database files…';
 else if(catalogOnly)$('db-detail').textContent=(c?c.id+' · '+databaseMetadata(c)+'. ':'')+'TAKP uses its matching pinned database. Use Initialize fresh TAKP database below for a new world; generic SQL imports are unavailable.';
 else if(unsupported)$('db-detail').textContent=worldFamily()==='custom'?'Choose a full Triptych SQL or SQL.GZ database. This bundle cannot be used here.':c.reason||'This database bundle is incomplete or unsupported. Choose a complete PEQ ZIP.';
 else if(c?.kind==='peq_bundle'){
  $('db-detail').textContent=wrongProfile?'This split PEQ database belongs to Traditional EQEmu. Stop the runtimes and switch worlds before importing.':'Selected '+databaseArchiveName(c)+' · '+databaseMetadata(c)+'. These five parts import together in the required order:';
  for(const part of c.parts||[]){const item=document.createElement('li');item.textContent=part;$('db-parts').append(item);}
 }else if(c)$('db-detail').textContent=c.id+' · '+databaseMetadata(c)+'. Individual SQL file selected; check that it is a full seed before importing.';
 else $('db-detail').textContent=databaseCandidates.length?'No matching database selected. Clear the search or show individual SQL files and source scripts.':worldFamily()==='custom'?'Choose a full Triptych database in SQL or SQL.GZ format.':'Choose a complete PEQ ZIP, SQL or SQL.GZ file to import your database.';
 if(typeof renderSeedBundle==='function')renderSeedBundle();
}
function renderDatabaseCandidates(preferred=null){
 const select=$('db-candidate'),previous=preferred??select.value,query=$('db-search').value.trim().toLowerCase(),advanced=$('db-show-scripts').checked;
 const parts=new Set(databaseCandidates.filter(c=>c.kind==='peq_bundle').flatMap(c=>c.selections||[]));
 const candidates=databaseCandidates.filter(c=>{
  const fullSeed=c.kind==='peq_bundle'||/(^|[!/])release[-_]peq\.sql(?:\.gz)?$/i.test(c.id);
  if(!advanced&&((c.origin==='source'||c.id.startsWith('sources/'))&&!fullSeed||parts.has(c.id)))return false;
  return !query||[c.label,c.id,...(c.parts||[])].filter(Boolean).join(' ').toLowerCase().includes(query);
 });
 candidates.sort(databaseCandidateOrder);select.replaceChildren();
 for(const c of candidates){const option=document.createElement('option');option.value=c.id;option.textContent=(c.label?c.label+' · '+databaseArchiveName(c):c.id)+' · '+bytes(c.size);option.title=c.id+' · '+databaseMetadata(c);option.disabled=c.kind==='unsupported_bundle';select.append(option);}
 if(!candidates.length||preferred===''){const option=document.createElement('option');option.value='';option.textContent=candidates.length?'Choose a database seed below':databaseCandidates.length?'No matching seeds. Show individual files or clear the search.':'Choose or find a database file first';select.prepend(option);}
 if(candidates.some(c=>c.id===previous))select.value=previous;
 else if(preferred!==null)select.value='';
 renderDatabaseSelection();
}
async function scanDB(preferredFile=null){
 const generation=++databaseScanGeneration,previous=$('db-candidate').value;
 if(preferredFile){databaseCandidates=[];$('db-search').value='';$('db-show-scripts').checked=false;renderDatabaseCandidates('');}
 databaseScanning=true;renderDatabaseSelection();
 try{
  const data=await api('databases');if(generation!==databaseScanGeneration)return;
  databaseCandidates=data.candidates||[];
  let preferred=previous||null;
  if(preferredFile){
   const archive=preferredFile.startsWith('incoming/')?preferredFile:'incoming/'+preferredFile;
   const uploaded=databaseCandidates.filter(c=>c.id.split('!')[0]===archive||c.id.split('!')[0]===preferredFile);
   const bundles=uploaded.filter(c=>c.kind==='peq_bundle');
   preferred=bundles.length>1?'':(bundles[0]||uploaded.find(c=>c.kind==='unsupported_bundle')||uploaded.find(c=>c.kind==='sql'||!c.kind))?.id||'';
  }
  databaseScanning=false;renderDatabaseCandidates(preferred);
  const c=selectedDatabaseCandidate();
  notice(worldFamily()==='takp'?'TAKP database files refreshed. Initialize a new world with the pinned TAKP database below.':c?.kind==='peq_bundle'?(worldFamily()==='traditional'?'Complete PEQ database selected: all five parts are ready to import.':'Split PEQ selected. Switch to Traditional EQEmu before importing.'):c?.kind==='unsupported_bundle'?c.reason||'This database bundle is incomplete or unsupported.':preferredFile?(c?'Database file selected. Review it below, then import.':'Choose a database seed from the uploaded file below.'):'Database files refreshed. '+($('db-sort').value==='size_desc'?'Largest files appear first.':$('db-sort').value==='modified_desc'?'Most recently modified files appear first.':'Complete seeds appear first.'),c?.kind==='unsupported_bundle');
 }finally{if(generation===databaseScanGeneration){databaseScanning=false;renderDatabaseSelection();}}
}
try{const saved=localStorage.getItem('trasc.databaseSort');if(['recommended','size_desc','modified_desc'].includes(saved))$('db-sort').value=saved;}catch{}
$('db-sort').addEventListener('change',()=>{try{localStorage.setItem('trasc.databaseSort',$('db-sort').value);}catch{}renderDatabaseCandidates();});
$('db-search').addEventListener('input',()=>renderDatabaseCandidates());
$('db-show-scripts').addEventListener('change',()=>renderDatabaseCandidates());
$('db-candidate').addEventListener('change',renderDatabaseSelection);
async function exportResult(result){
 const completed=result.message?result.message+' ':'';
 try{if(result.file)await api('export',{path:result.file});}
 catch(e){if(!result.local_client_synced)throw e;notice(completed+'ZIP not saved: '+e.message+'. The generated ZIP is retained in the app.',e.message!=='File selection cancelled');return;}
 notice(completed+'File exported. A local copy is retained.');
}
action('runtime-online',async()=>{await api('runtime_install');await api('runtime_start');notice('Runtime ready. Import your server next.');});
action('runtime-offline',async()=>{const imported=await api('pick',{kind:'runtime'});if(imported?.cancelled)return;await api('runtime_start');notice('Offline runtime ready.');});
action('runtime-open',async()=>{await api('runtime_start');notice('Runtime opened.');});
action('runtime-close',async()=>{await api('runtime_stop');notice('Server and database shut down.');});
const sourceArgs=()=>({url:$('source-url').value.trim(),ref:$('source-ref').value.trim()});
action('source-git',async()=>{await job('import_source',sourceArgs());await scanDB();});
action('source-zip',async()=>{const f=await api('pick',{kind:'source'});if(f.cancelled)return;await job('import_source',{file:f.file});await scanDB();});
function confirmMapImport(){return !lastState?.maps_ready||window.confirm('Import maps into this profile? Matching filenames will be replaced, including customized maps. A complete backup of the current maps is retained; unrelated local files are kept. Review the selected source and installed-file checklist before continuing.');}
action('maps-git',async()=>{if(confirmMapImport())await job('import_maps',{url:$('maps-url').value.trim(),ref:$('maps-ref').value.trim()});});
action('maps-zip',async()=>{if(!confirmMapImport())return;const f=await api('pick',{kind:'maps'});await job('import_maps',{file:f.file});});
action('scan-db',scanDB);
action('upload-db',async()=>{const f=await api('pick',{kind:'database'});if(typeof clearSeedBundle==='function')clearSeedBundle();await scanDB(f.path||f.file);});
action('import-db',async()=>{if(worldFamily()==='takp')throw new Error('Use Initialize fresh TAKP database to deploy its matching pinned database.');const c=selectedDatabaseCandidate();if(!c)throw new Error('Choose a database file first.');if(c.kind==='unsupported_bundle')throw new Error(c.reason||'Choose a complete database bundle.');if(c.kind==='peq_bundle'&&worldFamily()!=='traditional')throw new Error('Switch to Traditional EQEmu to import this split PEQ database.');await job('import_database',{selection:c.id,replace:$('replace-db').checked});});
async function serverAction(operation){
 sessionAction=operation;renderSessionControls();
 try{if(operation==='restart'){await job('stop');await job('start');}else await job(operation);}
 finally{sessionAction=null;renderSessionControls();}
}
action('start-server',()=>serverAction('start'));action('stop-server',()=>serverAction('stop'));
action('restart-server',()=>serverAction('restart'));
action('save-network',()=>job('network',{ip:$('server-ip').value.trim()}));
action('export-client',async()=>exportResult(await job('export_client')));
for(const id of ['quick-backup','db-backup'])action(id,async()=>exportResult(await job('backup_database')));
for(const id of ['quick-logs','export-logs'])action(id,async()=>exportResult(await api('export_logs')));
action('refresh-source',()=>worldFamily()==='takp'?job('takp_setup'):job('import_source',sourceArgs()));
action('build-server',()=>job('build',{jobs:Number($('build-jobs').value)}));
action('deploy-build',()=>job('deploy'));action('rollback-build',()=>job('rollback'));
action('cancel',async()=>{await api(lastNative?.session_busy?'session_cancel':'cancel');notice('Cancellation requested. Cleanup can take a moment.');});
action('load-backups',async()=>{const r=await api('files',{path:'backups'});$('backup-select').replaceChildren();for(const f of r.items.filter(x=>x.name.endsWith('.sql.gz'))){const o=document.createElement('option');o.value=f.path;o.textContent=f.name+' · '+bytes(f.size);$('backup-select').append(o);}if(!$('backup-select').options.length)notice('No local database backups yet.');});
action('restore-backup',async()=>{if(!$('backup-select').value)throw new Error('Select a snapshot first.');await job('restore_database',{file:$('backup-select').value});});
document.querySelectorAll('[data-query]').forEach(b=>b.addEventListener('click',()=>{$('sql-query').value=b.dataset.query;$('sql-write').checked=false;}));
action('run-sql',async()=>{const r=await job('sql',{query:$('sql-query').value,write:$('sql-write').checked});$('sql-result').textContent=r.output+(r.truncated?'\n[Output truncated]':'');});
let fileBrowseGeneration=0,fileOffset=0,fileNext=null;
const filePageSize=200;
function clearFileResults(message){
 ++fileBrowseGeneration;if(typeof cleanupInvalidate==='function')cleanupInvalidate();if(typeof cleanupPage==='function')cleanupPage([],$('file-path').value.trim(),$('file-search').value.trim());$('file-list').replaceChildren();$('selected-file').value='';
 $('file-prev').disabled=$('file-next').disabled=true;$('file-results').textContent=message;
}
async function browse(offset=0){
 clearFileResults('Loading files…');const request=fileBrowseGeneration;
 const path=$('file-path').value.trim(),query=$('file-search').value.trim();
 try{
  const r=await api('native_files',{path,query,offset,limit:filePageSize});
  if(request!==fileBrowseGeneration)return;
  $('file-path').value=r.path==='.'?'':r.path;fileOffset=r.offset;fileNext=r.next_offset;
  cleanupPage(r.items,$('file-path').value,query);
  for(const f of r.items){
   const row=document.createElement('tr'),name=document.createElement('td'),size=document.createElement('td'),select=document.createElement('td');
   if(f.directory){const b=document.createElement('button');b.className='folder';b.textContent='▸ '+f.name;
    b.onclick=()=>{$('file-path').value=f.path;$('file-search').value='';browse().catch(e=>notice(e.message,true));};name.append(b);
   }else name.textContent=f.name;
   size.textContent=f.directory?'Folder':bytes(f.size);const b=document.createElement('button');b.className='secondary';b.textContent='Select';
   b.onclick=()=>{$('selected-file').value=f.path;};select.append(b);row.append(name,size,select,cleanupCell(f));$('file-list').append(row);
  }
  $('file-results').textContent=r.total?`${r.offset+1}–${r.offset+r.items.length} of ${r.total} ${query?'matches':'entries'}`:query?'No matching names in this folder.':r.path==='client/prefix-backups'?'No old Wine prefixes saved for this profile. Backups appear here after Repair Wine prefix.':r.path==='builds'?'No compiler caches in this profile yet. Server builds and client DLL builds create them here.':'This folder is empty.';
  $('file-prev').disabled=r.offset===0;$('file-next').disabled=r.next_offset==null;
  $('file-list').closest('.table-wrap').scrollTop=0;
 }catch(e){if(request!==fileBrowseGeneration)return;$('file-results').textContent='Could not load files. '+e.message;throw e;}
}
for(const id of ['file-path','file-search'])$(id).addEventListener('input',()=>{cleanupReset();clearFileResults('Press Search or Open folder to load files.');});
function fileBrowseAction(id,fn){$(id).addEventListener('click',()=>fn().catch(e=>notice(e.message,true)));}
fileBrowseAction('file-go',()=>browse());fileBrowseAction('file-search-go',()=>browse());
fileBrowseAction('file-search-clear',()=>{$('file-search').value='';return browse();});
fileBrowseAction('file-up',()=>{$('file-path').value=$('file-path').value.split('/').slice(0,-1).join('/');$('file-search').value='';return browse();});
fileBrowseAction('file-prev',()=>browse(Math.max(0,fileOffset-filePageSize)));
fileBrowseAction('file-next',()=>browse(fileNext??0));
for(const [id,button] of [['file-path','file-go'],['file-search','file-search-go']])$(id).addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$(button).click();}});
action('file-upload',async()=>{const f=await api('pick',{kind:'file'});$('file-path').value='incoming';$('file-search').value='';await browse();$('selected-file').value=f.path;notice('File imported. Set its destination, then Copy or Move.');});
for(const op of ['copy','move'])action('file-'+op,async()=>{await job('edit_file',{action:op,path:$('selected-file').value,destination:$('destination-file').value.trim()});await browse();});
action('file-export',()=>api('export',{path:$('selected-file').value}));
let logRetentionRead=0,logRetentionWrite=Promise.resolve();
async function loadLogRetention(){
 const request=++logRetentionRead,select=$('log-retention'),save=$('save-log-retention');select.disabled=save.disabled=true;
 try{await logRetentionWrite;const r=await api('log_retention');if(request===logRetentionRead)select.value=String(r.count);}
 finally{if(request===logRetentionRead)select.disabled=save.disabled=false;}
}
action('save-log-retention',async()=>{
 const select=$('log-retention');if(select.disabled)return;const request=++logRetentionRead;select.disabled=true;
 const write=api('log_retention',{count:Number(select.value)});logRetentionWrite=write.catch(()=>{});
 try{const r=await write;$('log-retention-status').textContent=r.message+' Freed '+bytes(r.removed_bytes)+'.';await logs();}
 finally{if(request===logRetentionRead)select.disabled=false;}
});
async function logs(force=true){return window.refreshLogBrowser?.(force);}
action('refresh-log',()=>logs(true));
action('export-runtime-log',()=>api('export',{path:'logs/runtime.log'}));
// Defer the first bridge request until every profile guard and view is registered.
function startStatusPolling(){
 setInterval(()=>{poll();if(currentTab==='logs')logs(false).catch(()=>{});},2500);
 poll();
}
if(document.readyState==='loading'||document.readyState==='interactive')document.addEventListener('DOMContentLoaded',startStatusPolling,{once:true});
else startStatusPolling();

action('fix-nektulos',()=>job('fix_nektulos'));
action('revert-nektulos',()=>job('revert_nektulos'));
// Like All Profile Backup: choose the destination first, then the backup streams straight into it (no copy in exports/).
async function exportSingleProfile(){
 const panel=$('session-result');
 panel.textContent=lastNative?.client_storage?.linked?
  'Keep the linked SD game folder with this backup. Restore a linked world with TRASC 0.16 or later.':
  'Choose where to save this backup. Restore requires TRASC 0.13 or later.';
 notice(panel.textContent);
 let r;
 try{r=await api('pick',{kind:'session-export'});}
 catch(error){panel.textContent='Single Profile Backup failed. '+error.message;throw error;}
 if(r.cancelled){panel.textContent='Single Profile Backup cancelled.';notice(panel.textContent);return;}
 $('session-result').textContent=r.message||'Single Profile Backup saved to the selected destination.';
 notice(r.message||'Single Profile Backup exported. Open runtime when you want to play again.');
}
action('session-export',exportSingleProfile);
async function restoreBackup(all){
 const label=all?'All Profile Restore':'Single Profile Restore';
 // Replacement consent is collected only after Android inspects the selected archive.
 const r=await api('pick',{kind:all?'session-all':'session'});
 if(r.cancelled){notice(label+' cancelled.');return;}
 if(all){
  if(typeof window.restoreLauncherAppearanceReceipt==='function'&&r.restored_activation)window.restoreLauncherAppearanceReceipt(r);
  else if(typeof window.restoreLauncherAppearance==='function')window.restoreLauncherAppearance(r.launcher_preferences);
 }
 // A replaced work tree no longer contains the old picker inputs. Leave omitted worlds alone.
 for(const profile of Object.keys(r.last_restore?.profiles||{})){
  const effect=r.last_restore?.profiles?.[profile]?.work;
  if(effect==='add'||effect==='replace')try{localStorage.removeItem('trasc.staged-setup.'+profile);}catch{}
 }
 // A committed restore must still reload the selected world when WebView storage is unavailable.
 try{
  sessionStorage.setItem('trasc.open-restored-setup','1');
  if(r.last_restore?.profiles)sessionStorage.setItem('trasc.show-restore-result',JSON.stringify(r.last_restore));
 }catch{}
 initialSettings=false;rulesLoaded=false;notice(r.message||label+' completed.');reloadLauncher();
}
action('session-import',()=>restoreBackup(false));
async function exportAllProfiles(){
 const launcher_preferences=typeof window.launcherAppearanceSnapshot==='function'?window.launcherAppearanceSnapshot():{};
 notice('Choose where to save the backup of all profiles. Keep any linked SD folders separately.');
 const r=await api('pick',{kind:'session-export-all',launcher_preferences});
 if(r.cancelled){notice('All-profile backup cancelled.');return;}
 for(const id of ['session-result','files-session-result'])$(id).textContent=r.message||'All profiles exported to the selected destination.';
 notice(r.message||'All-profile backup exported. Open the runtime when you want to play again.');
}
for(const id of ['session-export-all','files-session-export-all'])action(id,exportAllProfiles);
action('session-import-all',()=>restoreBackup(true));

for(const [id,mode] of [['clear-old-logs','older_2_days'],['reset-logs','reset']])action(id,async()=>{
 const buttons=[$('clear-old-logs'),$('reset-logs')];buttons.forEach(b=>b.disabled=true);
 try{const r=await api('clear_logs',{mode});$('log-cleanup-status').textContent=r.message+' Freed '+bytes(r.cleared_bytes)+'.';notice(r.message);await logs();}
 finally{buttons.forEach(b=>b.disabled=false);}
});
