'use strict';
// One page, real controls and persisted backend evidence. No cloned forms or simulated completion.
(()=>{
 const groups=[['runtime','Runtimes'],['imports','Database, maps & client files'],['server','Server, scripts & offline companions'],['client','Client preparation & connection'],['account','Local account'],['final','Final verification']];
 const labels={verified:'Verified',found:'Found · not verified',restored:'Restored · check needed',stale:'Check again',verifying:'Checking…',attention:'Needs attention',input:'Needs input',pending:'Not checked',optional:'Device check'};
 const names={custom:'TRASC Custom',traditional:'Traditional EQEmu',takp:'TAKP World'};
 let running=false,mode='existing',profile=null,plan=null,mounted=false;
 const followed=new Set();let followJob=null;
 const docks=new Map(),renderOriginal=window.renderReadiness;
 const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
 function button(id,label,handler){const n=node('button',label,'secondary');n.id=id;n.type='button';n.addEventListener('click',handler);return n;}
 function say(id,text){const n=$(id);if(n&&n.textContent!==text)n.textContent=text;}
 function state(){return lastState?.profile===activeProfile?lastState:null;}
 function evidence(){
  if(lastNative?.alive&&state()?.setup)return state().setup;
  const snapshot=lastNative?.setup_profiles?.[activeProfile],saved=snapshot?.saved;
  return saved?{...saved,rows:Object.values(saved.rows||{}),ready:Object.values(saved.rows||{}).length===11&&Object.values(saved.rows||{}).every(r=>['verified','optional'].includes(r.state)),historical:true}: {profile:activeProfile,rows:[],origin:snapshot?.origin,configured:snapshot?.configured};
 }
 function locked(){return running||busy||sessionAction||lastNative?.installing||lastNative?.session_busy||lastClientNative?.busy||state()?.jobs?.some(j=>['queued','running'].includes(j.status));}
 function rememberMode(value){mode=value;try{localStorage.setItem('trasc.setup-mode.'+activeProfile,value);}catch{}render();}
 function cardFor(id){const target=$(id);return target?.closest('article.card,details.card')||null;}
 function dock(card,group){
  if(!card||card.closest('#setup-step-list'))return;
  if(!docks.has(card)){
   const anchor=document.createComment('setup-original-location');card.before(anchor);
   const inherited=[];for(const flag of ['data-custom-only','data-traditional-only','data-takp-only','data-takp-hide'])if(!card.hasAttribute(flag)&&card.parentElement?.closest('['+flag+']')){card.setAttribute(flag,'');inherited.push(flag);}
   docks.set(card,{anchor,inherited,group});
  }
  $('setup-body-'+group).append(card);
 }
 const mapping={runtime:['runtime-online','client-runtime-online','client-directx-online'],imports:['maps-git','database-deployment','client-import','takp-setup','takp-initialize','content-git','assets-git','plugins-import-panel','lua-modules-import-panel'],server:['source-updates-panel','custom-quest-sync','custom-lon-data'],advanced:['source-git','build-server','deploy-build'],client:['client-prepare','client-options','client-connection-reload','client-spellbook-check','export-client'],extras:['client-ui-panel','game-settings-tile','controller-layer','takp-skeleton-panel'],account:['takp-create-account','save-network']};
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
  if(id==='gameplay'){for(const control of ['ruleset','save-rules','rule-categories'])dock(cardFor(control),'server');id='load-rules';}
  if(id==='server')id='save-network';
  if(id==='bots'){for(const card of [...$('bots').querySelectorAll('article.card')])dock(card,'server');try{await loadBots();}catch(e){notice(e.message,true);}id='bots-status';}
  if(currentTab!=='setup')tab('setup');
  const card=cardFor(id);if(card&&!card.closest('#setup-step-list'))dock(card,group||'server');
  const target=$(id);if(!target)return;
  if(target.closest('#setup-restore-panels'))rememberMode('restore');
  for(let p=target;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;if(p.matches('article.card')){p.dataset.controllerCardCollapsed='false';p.querySelectorAll('[data-controller-card-heading]').forEach(h=>h.setAttribute('aria-expanded','true'));}}
  if(target.matches('.tab'))return;
  if(!target.matches('button,input,select,summary,[tabindex]'))target.tabIndex=-1;
  (target.disabled?target.closest('article.card,details')?.querySelector('h3,summary'):target)?.focus({preventScroll:true});target.scrollIntoView({block:'start'});
 }
 async function work(fn){if(locked())return;running=true;busy++;renderSessionControls();render();try{await fn();}catch(e){notice(e.message,true);say('setup-result',e.message);}finally{running=false;busy--;renderSessionControls();await poll().catch(()=>{});render();}}
 async function check(){await work(async()=>{
  if(lastClientNative?.alive||state()?.running)throw Error('Stop the client and server using the red controls, then check the installed setup.');
  if(!lastNative?.installed)throw Error('Install or restore the server runtime in step 1 first.');
  if(!lastNative.alive)await api('runtime_start');
  await job('setup_scan',{allow_database_start:true,client_options:{native_dinput8:$('client-native-dll')?.checked!==false}});
  notice('Installation check completed. Each result below states what was verified and what remains.');
 });}
 function freshTasks(){
  const s=state();if(mode!=='new'||!s)return [];
  const tasks=[],add=(operation,args={})=>tasks.push({operation,args});
  if(activeProfile==='takp'){
   if(!s.source)add('takp_setup');
   if(!s.database_imported)add('takp_initialize_database');
  }else{
   if(activeProfile!=='custom'&&!s.source)add('import_source',sourceArgs());
   if(!s.maps_ready)add('import_maps',{url:$('maps-url').value.trim(),ref:$('maps-ref').value.trim()});
   if(!s.database_imported){const c=selectedDatabaseCandidate();if(!c)throw Error('Choose the full database in step 2 before reviewing first setup.');add('import_database',{selection:c.id,replace:false});}
  }
  if(!s.client?.imported)throw Error('Import your owned client in step 2, then review the remaining setup tasks.');
  if(!s.binaries_ready){if(activeProfile==='custom')add('setup_matched_install');else{if(!s.build_ready)add('build',{jobs:Number($('build-jobs').value)});add('deploy');}}
  if(!s.client?.prepared||!s.binaries_ready)add('prepare_client',{resolution:$('client-resolution').value,fullscreen:$('client-fullscreen').checked});
  return tasks;
 }
 async function review(){await work(async()=>{
  if(!lastNative?.alive)throw Error('Open or install the runtime in step 1, then check the existing setup.');
  if(lastClientNative?.alive)throw Error('Stop the client before reviewing file changes.');
  const resume=['paused','interrupted'].includes(evidence().plan?.state),tasks=resume?[]:freshTasks();
  const args=resume?{resume:true}:{tasks};if(!resume&&!tasks.length&&typeof matchedUpdatePreview!=='undefined'&&matchedUpdatePreview?.token&&!matchedUpdatePreview.conflicts?.length)args.matched_token=matchedUpdatePreview.token;
  plan=await job('setup_plan',args);renderPlan();openGroup('final');
 });}
 async function apply(){await work(async()=>{
  if(!plan||plan.profile!==activeProfile)throw Error('Review the remaining tasks first.');
  const token=plan.token;plan=null;renderPlan();
  const result=await job('setup_run',{token,confirmed:true});
  say('setup-result',result.message||'Tasks completed. Check remaining items below.');
 });}
 function renderPlan(){
  const box=$('setup-plan');box.replaceChildren();const p=plan||evidence().plan;
  if(!p){box.append(node('p','Review the remaining tasks to see exactly what will run. Existing verified work is retained.'));return;}
  box.append(node('p',p.message||'Saved setup progress'));
  const list=node('ol');for(const [i,step]of p.steps.entries())list.append(node('li',(i<(p.completed||0)?'Completed · ':'')+step.label));box.append(list);
  if(p.error)box.append(node('p',p.error,'error'));
  box.append(node('p','Plan: '+p.state.replaceAll('_',' ')+' · '+(p.completed||0)+' / '+p.steps.length+' tasks completed.','hint'));
 }
 function mount(){if(mounted)return;mounted=true;const root=$('setup-guide');
  root.append(node('h2','Set up & verify your profile'),node('p','Server and client setup in one place. Checks reuse installed or restored files and retain your accounts, gameplay rules and offline companions.','hint'));
  const modes=node('div',undefined,'buttons');for(const [key,label]of [['new','New setup'],['existing','Check installed setup'],['restore','Restore a backup']])modes.append(button('setup-mode-'+key,label,()=>rememberMode(key)));root.append(modes);
  const help=node('p');help.id='setup-path-help';root.append(help);
  const profileList=node('div');profileList.id='setup-profile-summary';profileList.setAttribute('aria-label','Profile verification');root.append(profileList);
  const restore=node('div');restore.id='setup-restore-panels';root.append(restore);
  const progress=node('p');progress.id='setup-progress';progress.setAttribute('role','status');root.append(progress);
  const actions=node('div',undefined,'buttons');actions.append(button('setup-check','Check installed setup',check),button('setup-next','Review remaining tasks',review),button('setup-pause','Pause after current task',async()=>{try{const result=await api('setup_pause');notice(result.message);}catch(e){notice(e.message,true);}}));root.append(actions);const bar=node('div',undefined,'setup-progress-bar');progress.before(bar);bar.append(progress,actions);
  const follow=node('label',undefined,'check'),toggle=node('input');toggle.type='checkbox';toggle.id='setup-follow';toggle.checked=true;toggle.addEventListener('change',()=>{try{localStorage.setItem('trasc.setup-follow.'+activeProfile,String(toggle.checked));}catch{}});follow.append(toggle,document.createTextNode('Follow the active setup task'));root.append(follow);
  const list=node('ol',undefined,'setup-steps');list.id='setup-step-list';root.append(list);
  for(const [i,[id,label]]of groups.entries()){
   const item=node('li');item.dataset.key=id;const d=node('details',undefined,'setup-group');d.id='setup-group-'+id;d.open=i===0;d.dataset.persistPanel='setup-'+id;
   const summary=node('summary');summary.addEventListener('click',()=>{delete d.dataset.autoOpened;});summary.append(node('span',String(i+1).padStart(2,'0'),'setup-number'),node('strong',label));const badge=node('span','Not checked','setup-badge');badge.id='setup-status-'+id;summary.append(badge);d.append(summary);
   const body=node('div',undefined,'setup-body');body.id='setup-body-'+id;const results=node('div',undefined,'setup-evidence');results.id='setup-evidence-'+id;body.append(results);d.append(body);item.append(d);list.append(item);
  }
  const extras=node('details');extras.id='setup-client-extras';extras.dataset.persistPanel='setup-client-extras';extras.append(node('summary','Optional: appearance, models & controller bindings'));const extrasBody=node('div');extrasBody.id='setup-body-extras';extras.append(extrasBody);$('setup-body-client').append(extras);
  const advanced=node('details');advanced.id='setup-advanced-build';advanced.dataset.persistPanel='setup-advanced-build';advanced.append(node('summary','Advanced: source import, manual compilation & recovery'));const advancedBody=node('div');advancedBody.id='setup-body-advanced';advanced.append(advancedBody);$('setup-body-server').append(advanced);
  $('setup-body-runtime').prepend(button('setup-runtime-open','Open installed runtime',()=>work(async()=>{await api('runtime_start');})),button('setup-install-runtimes','Install missing runtimes & helpers',()=>work(async()=>{
   if(lastClientNative?.alive||state()?.running)throw Error('Stop the current game before installing missing components.');
   if(!lastNative?.installed)await api('runtime_install');
   if(!lastNative?.alive)await api('runtime_start');
   if(!lastClientNative?.installed)await api('client_runtime_online');
   const c=await api('client_native_state');if(!c.directx_installed)await api('client_directx_online');
   await job('setup_scan',{allow_database_start:true});
  })));
  $('setup-body-account').append(node('p','Existing accounts are retained. Custom and Traditional local login can create an account at first login when enabled. TAKP account creation stays in this step.','hint'));
  const planBox=node('div');planBox.id='setup-plan';$('setup-body-final').append(planBox,button('setup-apply','Run reviewed tasks & verify',apply),node('p','World entry, zoning and companion summoning still need one in-game test. These checks never launch the game automatically.','hint'));
  $('setup-body-final').append(button('setup-launch','Start server & launch client',()=>work(async()=>{
   if(!evidence().ready)throw Error('Finish the required installation checks first. The top controls remain available for manual launch.');
   if(!state()?.running)await job('start');
   await launchEmbeddedClient('client');
  })));
  for(const [scope,label]of [['world_entry','I confirmed world entry'],['companion_summon','I confirmed companion summoning']])$('setup-body-final').append(button('setup-confirm-'+scope,label,()=>work(async()=>{await api('setup_confirm',{scope,confirmed:true});})));
  const manual=node('p');manual.id='setup-device-checks';$('setup-body-final').append(manual);
  const result=node('p');result.id='setup-result';result.setAttribute('role','status');$('setup-body-final').append(result);
  const history=node('details');history.dataset.persistPanel='setup-history';history.append(node('summary','Activity & verification history'));const events=node('ol');events.id='setup-events';history.append(events);root.append(history);
  const update=node('article',undefined,'card');update.id='installation-verification';update.append(node('h3','Installed profile verification'),node('p','Completed operations automatically refresh affected checks. Source update availability is separate.','hint'));
  const status=node('p');status.id='installation-verification-summary';status.setAttribute('role','status');update.append(status,button('installation-recheck','Check installed setup',()=>{tab('setup');check();}));$('update-checklist').before(update);
  renderPlan();window.placeSetupTools(currentTab);
 }
 function render(){mount();
  if(profile!==activeProfile){profile=activeProfile;plan=null;try{mode=localStorage.getItem('trasc.setup-mode.'+profile)||'existing';}catch{mode='existing';}renderPlan();}
  const e=evidence(),rows=e.rows||[],isHistorical=!!e.historical;
  if(plan&&e.plan?.token===plan.token&&e.plan.state!=='reviewed')plan=null;
  if(!plan&&!running&&!busy&&e.plan?.state==='reviewed'&&e.plan.profile===activeProfile){plan=e.plan;renderPlan();}
  const activeJob=state()?.jobs?.find(j=>['queued','running'].includes(j.status));
  if(followJob!==activeJob?.id){followJob=activeJob?.id;followed.clear();}
  try{$('setup-follow').checked=localStorage.getItem('trasc.setup-follow.'+activeProfile)!=='false';}catch{}
  const activeGroup=rows.find(r=>r.state==='verifying')?.group;
  if(activeGroup&&$('setup-follow').checked&&!followed.has(activeGroup)){followed.add(activeGroup);const panel=$('setup-group-'+activeGroup);if(!panel.open){panel.dataset.autoOpened='true';panel.open=true;}}
  $('setup-pause').disabled=e.plan?.state!=='running'||!!e.plan?.pause_requested;
  $('setup-launch').disabled=!!locked()||!e.ready||isHistorical||!!lastClientNative?.alive;
  for(const scope of ['world_entry','companion_summon'])$('setup-confirm-'+scope).disabled=!!locked()||!lastNative?.alive;
  say('setup-device-checks',Object.entries(e.device_checks||{}).map(([scope,value])=>'User confirmed '+scope.replaceAll('_',' ')+' · '+new Date(value.at*1000).toLocaleString()).join(' · ')||'Device gameplay checks have not been confirmed.');
  for(const key of ['new','existing','restore'])$('setup-mode-'+key).setAttribute('aria-pressed',String(mode===key));
  $('setup-restore-panels').hidden=mode!=='restore';
  say('setup-path-help',mode==='restore'?'Choose Single Profile Restore or All Profile Restore. Review the archive before replacing anything; fresh checks run automatically afterward.':mode==='new'?'Select your inputs below. Review remaining tasks, then run the listed work in order on this page.':'Check what is already installed. Found or restored files become Verified only after the relevant check passes.');
  const good=rows.filter(r=>r.state==='verified').length,detail=(isHistorical?'Saved results · ':'')+good+' / '+(e.required||11)+' checks verified'+(e.checked_at?' · '+new Date(e.checked_at*1000).toLocaleString():'')+'.';
  say('setup-progress',(names[activeProfile]||'Profile')+' · '+(e.origin==='restored'?'Restored':'Installed')+' · '+detail+(isHistorical?' Open runtime for a fresh check.':''));say('installation-verification-summary',detail+(e.checking?' Checking…':e.ready?' Installed profile verified.':' Review remaining needs in Setup.'));
  say('play-sync-summary',detail+' Update availability is checked separately.');
  $('setup-check').disabled=!!locked()||!lastNative?.installed;$('setup-next').disabled=!!locked()||!lastNative?.alive;$('setup-apply').disabled=!!locked()||!lastNative?.alive||!plan||plan.profile!==activeProfile;
  $('setup-runtime-open').disabled=!!locked()||!lastNative?.installed||lastNative?.alive;
  $('setup-install-runtimes').disabled=!!locked();
  $('installation-recheck').disabled=!!locked()||!lastNative?.installed;
  const runtimeRows=[{id:'runtime',label:'Server runtime',state:lastNative?.alive?'verified':lastNative?.installed?'found':'input',detail:lastNative?.alive?'Control service responded.':lastNative?.installed?'Installed; open it to verify.':'Download the runtime or choose an offline archive.',target:'runtime-online'},{id:'client_runtime',label:'Client runtime & DirectX',state:lastClientNative?.installed&&lastClientNative?.directx_installed?'found':'input',detail:lastClientNative?.installed&&lastClientNative?.directx_installed?'Installed components detected; first client launch is the runtime test.':'Install the missing client runtime and model helpers.',target:'client-runtime-online'}];
  for(const [id]of groups){
   const values=id==='runtime'?runtimeRows:id==='final'?[{id:'overall',label:'Installation checks',state:e.ready&&!isHistorical?'verified':e.checking?'verifying':'pending',detail:e.ready?(isHistorical?'Saved installation checks passed. Open the runtime for a fresh check.':'Installation checks passed. Confirm gameplay on your device.'):'Run Check installed setup after the listed work finishes.'}]:rows.filter(r=>r.group===id);
   const content=$('setup-evidence-'+id),signature=JSON.stringify(values);if(content.dataset.signature!==signature){content.dataset.signature=signature;content.replaceChildren();
    if(!values.length)content.append(node('p',e.origin==='restored'?'Restored · awaiting fresh verification.':'Not checked. Existing files will be inspected before work is proposed.','hint'));
    for(const r of values){const box=node('div',undefined,'setup-check-row');box.dataset.state=r.state;box.append(node('strong',r.label),node('span',labels[r.state]||r.state,'setup-badge'),node('p',r.detail));if(r.id==='rules'&&Array.isArray(r.values)){const table=node('table');for(const value of r.values){if(!Array.isArray(value))continue;const tr=node('tr');for(const item of value)tr.append(node('td',String(item)));table.append(tr);}box.append(table);}if(r.checked_at)box.append(node('small','Checked '+new Date(r.checked_at*1000).toLocaleString()));if(r.target&&r.state!=='verified')box.append(button('setup-fix-'+r.id,'Review here',()=>inline(r.target,id)));content.append(box);}
   }
   const all=values.length&&values.every(r=>['verified','optional'].includes(r.state));const checking=values.some(r=>r.state==='verifying');say('setup-status-'+id,checking?'Checking…':all?'Verified':values.some(r=>['attention','stale'].includes(r.state))?'Needs attention':values.some(r=>r.state==='input')?'Needs input':values.length?'Review':'Not checked');
   const panel=$('setup-group-'+id),previous=panel.dataset.state;
   panel.dataset.state=all?'verified':checking?'verifying':'pending';
   if(all&&!isHistorical&&previous!=='verified'){
    let expanded=false;try{expanded=localStorage.getItem('trasc.panels.'+activeProfile+'.setup-'+id)==='true';}catch{}
    if((!expanded||panel.dataset.autoOpened==='true')&&!panel.contains(document.activeElement)){delete panel.dataset.autoOpened;panel.open=false;}
   }
  }
  const summaries=$('setup-profile-summary');const ps=lastNative?.setup_profiles||{};const text=Object.entries(names).map(([id,label])=>{const p=ps[id],r=p?.saved?.rows||{};return label+': '+(p?.configured?Object.values(r).filter(v=>v.state==='verified').length+' saved checks verified':p?'Not configured':'Not inspected');}).join(' · ');if(summaries.textContent!==text)summaries.textContent=text;
  const events=$('setup-events'),eventText=JSON.stringify(e.events||[]);if(events.dataset.signature!==eventText){events.dataset.signature=eventText;events.replaceChildren();for(const v of [...(e.events||[])].reverse())events.append(node('li',new Date(v.at*1000).toLocaleTimeString()+' · '+v.text));}
  if(!plan&&e.plan)renderPlan();
  if(typeof window.refreshCollapsiblePanels==='function')window.refreshCollapsiblePanels();
 }
 window.renderReadiness=function(){renderOriginal();render();};
 Object.assign(operationLabels,{setup_scan:'Verifying installed setup',setup_plan:'Reviewing remaining setup tasks',setup_run:'Completing setup and verification'});
 // Restore returns here after native verification, including when the runtime was closed.
 try{if(sessionStorage.getItem('trasc.open-restored-setup')){sessionStorage.removeItem('trasc.open-restored-setup');tab('setup');}}catch{}
 render();
})();
