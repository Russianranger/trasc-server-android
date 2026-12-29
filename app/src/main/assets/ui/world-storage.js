'use strict';
(()=>{
 const card=document.createElement('article');card.className='card';card.id='world-storage';card.hidden=true;
 card.innerHTML=`<div class="section-title"><h3>World storage</h3><button id="storage-scan">Scan storage</button></div>
 <p id="storage-note" class="hint" role="status" aria-live="polite"></p>
 <div id="sd-client-panel" hidden>
  <strong id="sd-label">Game client</strong>
  <p class="hint" id="sd-info"></p>
  <button type="button" class="guide-link" data-guide-topic="sd-client">Moving or restoring a client</button>
  <div class="buttons">
   <button id="sd-export">Export internal client</button>
   <button id="sd-link" class="secondary">Link existing folder</button>
   <button id="sd-relink" class="secondary">Relink client folder</button>
   <button id="sd-internal" class="secondary">Return to internal storage</button>
   <button id="sd-release" class="secondary">Reclaim internal copies</button>
   <button id="sd-cancel" class="secondary" hidden>Cancel transfer</button>
  </div>
  <p id="sd-result" aria-live="polite" role="status"></p>
 </div>
 <div id="storage-review" hidden>
  <div class="storage-sizes">
   <div>App now<strong id="storage-now"></strong></div>
   <div>Selected<strong id="storage-save"></strong></div>
   <div>After cleanup<strong id="storage-after"></strong></div>
  </div>
  <p class="hint" id="storage-target"></p>
  <div id="storage-items"></div>
  <div class="buttons"><button id="storage-review-delete" class="danger">Review deletion</button><button id="storage-suggest" class="secondary">Select old copies</button><button id="storage-none" class="secondary">Clear</button></div>
  <div id="storage-prompt" hidden>
   <p id="storage-warning"></p><label class="check"><input id="storage-consent" type="checkbox"> <span id="storage-agree"></span></label>
   <div class="buttons"><button id="storage-remove" class="danger" disabled>Delete permanently</button><button class="secondary" id="storage-cancel">Cancel</button></div>
  </div>
  <details id="storage-options"><summary>Future updates and restore point</summary>
   <label class="check"><input type="checkbox" id="storage-keep"> Clean up after successful updates</label>
   <small>Keep the new restore point. Remove the one it replaces and eligible temporary build files. Restores and failed updates keep their safety copies.</small>
   <div id="storage-last" hidden><p>This removes your one-tap way back. Keep a separate profile backup first.</p><button id="storage-discard" class="danger">Review removing restore point</button></div>
  </details>
 </div>
 <details id="profile-clear-panel">
  <summary>Clear profile data</summary>
  <p id="profile-clear-description"></p>
  <button type="button" class="guide-link" data-guide-topic="clear-profile">What will be deleted?</button>
  <button type="button" id="profile-clear-review" class="secondary">Review profile data</button>
  <div id="profile-clear-check" hidden>
   <p id="profile-clear-summary" role="status"></p>
   <label>Type CLEAR to confirm<input id="profile-clear-word" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="5"></label>
   <div class="buttons">
    <button type="button" id="profile-clear-cancel" class="secondary">Cancel</button>
    <button type="button" id="profile-clear-submit" class="danger" disabled>Clear profile permanently</button>
   </div>
  </div>
 </details>`;
 $('files-session-backup').before(card);
 const builtIn=()=>['custom','traditional','takp'].includes(activeProfile);
 let clearReview=null;
 function forgetClear(){
  clearReview=null;$('profile-clear-check').hidden=true;$('profile-clear-word').value='';
  $('profile-clear-submit').disabled=true;
 }
 let review=null,working=false,selected=new Set(),confirmation=null;
 const types={partial:'Incomplete world backup',progress:'Newer progress saved before a restore',checkpoint:'Older world backup',build:'Update build cache',database:'Database backup',players:'Player backup',restore:'Restore previous world',interrupted:'Unfinished cleanup'};
 const size=n=>n==null||n<0?'Unavailable':n>=1e9?(n/1e9).toFixed(1)+' GB':n>=1e6?(n/1e6).toFixed(1)+' MB':Math.ceil(n/1000)+' KB';
 const clearPrompt=()=>{confirmation=null;$('storage-prompt').hidden=true;$('storage-consent').checked=false;};
 function reset(){
  clearPrompt();review=null;selected.clear();$('storage-review').hidden=true;$('storage-items').replaceChildren();
 }
 function selection(){return review.items.filter(item=>selected.has(item.path)&&item.kind!=='restore');}
 function sum(items){return items.reduce((total,item)=>total+item.bytes,0);}
 function totals(){
  if(!review)return;
  const now=review.app_bytes,amount=sum(selection()),after=now>=amount?now-amount:-1;
  $('storage-now').textContent=size(now);$('storage-save').textContent=size(amount);$('storage-after').textContent=size(after);
  $('storage-target').textContent=after<0?'Android’s total is unavailable. Sizes below are the selected world’s file sizes.':
   (after>60e9?'About '+size(after-60e9)+' above 60 GB.':'Within the 60 GB target.')+' App total includes all profiles. File sizes are estimates.';
  $('storage-review-delete').textContent='Review deletion · '+size(amount);
  for(const node of $('storage-items').querySelectorAll('input'))node.checked=selected.has(node.value);
  controls();
 }
 function controls(){
  card.hidden=!activeProfile||activeProfile!==lastNative?.profile;
  $('storage-scan').hidden=!builtIn();
  const n=lastNative,c=lastClientNative;
  if(!working&&review&&(card.hidden||!builtIn()||review.profile!==activeProfile||!cleanupStopped())){reset();$('storage-note').textContent='Scan again with the game closed.';}
  const blocked=working||!!busy;
  $('storage-scan').textContent=working?'Working…':n?.alive?'Stop runtime & scan':'Scan storage';
  $('storage-scan').disabled=blocked||!n||!c||n.installing||n.session_busy||c.alive||c.busy||lastState?.jobs?.some(j=>['queued','running'].includes(j.status));
  const sd=n?.client_storage||{},linked=sd.linked||sd.staged;
  $('sd-client-panel').hidden=!builtIn()||!sd.supported||!(sd.installed||sd.staged);
  if($('sd-result').dataset.profile!==activeProfile)$('sd-result').textContent='';
  $('sd-label').textContent=linked?'Linked game client':'Internal game client';
  $('sd-info').textContent=linked?
   (sd.available?'Keep the card inserted to play. ':'Insert the card or relink the matching folder. ')+
   'Backups include private changes and a file list. Keep the external game folder separately. Clearing this profile leaves it untouched.':
   'Export the modified game to a new folder on your card, or link an existing folder with identical assets. Your world stays here.';
  $('sd-link').hidden=!!linked;
  $('sd-relink').hidden=!linked;
  $('sd-export').hidden=!sd.installed;
  $('sd-export').textContent=linked?'Export complete client':'Export internal client';
  $('sd-release').hidden=!sd.linked||!sd.retained;
  $('sd-internal').hidden=!sd.linked;
  for(const b of $('sd-client-panel').querySelectorAll('button:not(#sd-cancel)'))b.disabled=$('storage-scan').disabled;
  const label=n?.profile_label||worldRecord()?.name||'this profile';
  $('profile-clear-description').textContent='Clear all app data for '+label+', including characters, accounts, bots, settings, server, client, imports and internal backups. The profile stays available for a fresh setup. Other worlds and backups saved outside this profile are kept.';
  if(clearReview&&(clearReview.profile!==activeProfile||!cleanupStopped()))forgetClear();
  $('profile-clear-review').disabled=$('storage-scan').disabled||!!clearReview;
  $('profile-clear-submit').disabled=blocked||!clearReview||!cleanupStopped()||$('profile-clear-word').value!=='CLEAR';
  $('profile-clear-cancel').disabled=working;
  if(!working&&!review){
   if(c?.alive||c?.busy){delete $('storage-note').dataset.result;$('storage-note').textContent='Exit the game to scan its backups.';}
   else if(!builtIn())$('storage-note').textContent='Manage this saved profile.';
   else if(!$('storage-note').dataset.result)$('storage-note').textContent='Check full world backups, build caches and database saves. Your live game stays untouched.';
  }
  const locked=blocked||!review||!cleanupStopped();
  $('storage-review-delete').disabled=locked||!selected.size||!!confirmation;
  for(const id of ['storage-keep','storage-discard','storage-none','storage-suggest'])$(id).disabled=locked;
  $('storage-remove').disabled=locked||!confirmation||!$('storage-consent').checked;
  $('storage-cancel').disabled=working;
 }
 function describe(items,heading){
  if(!items.length)return;
  const group=document.createElement('details'),summary=document.createElement('summary');
  group.open=heading!=='Database and player saves';
  summary.textContent=heading+' · '+items.length+' · '+size(sum(items));group.append(summary);
  for(const item of items.sort((a,b)=>b.created-a.created)){
   const row=document.createElement('label'),input=document.createElement('input'),text=document.createElement('span'),amount=document.createElement('strong');
   input.type='checkbox';input.value=item.path;input.disabled=item.kind==='restore';row.className='storage-row';
   input.onchange=()=>{
    clearPrompt();if(input.checked)selected.add(item.path);else selected.delete(item.path);totals();
   };
   const when=new Date(item.created).toLocaleString();
   text.textContent=types[item.kind]+(item.kind==='restore'?' · Kept':'');
   const hint=document.createElement('small');
   hint.textContent=item.kind==='build'?item.path.split('world-').pop()+' · Can be rebuilt':when;
   text.append(hint);amount.textContent=size(item.bytes);row.append(input,text,amount);group.append(row);
  }
  $('storage-items').append(group);
 }
 function suggest(){clearPrompt();selected=new Set(review.items.filter(v=>v.suggested&&v.kind!=='restore').map(v=>v.path));totals();}
 function show(r){
  reset();review=r;$('storage-review').hidden=false;
  describe(r.items.filter(v=>v.kind==='restore'||v.kind==='checkpoint'||v.kind==='partial'||v.kind==='progress'||v.kind==='interrupted'),'World backups');
  describe(r.items.filter(v=>v.kind==='build'),'Update build caches');
  describe(r.items.filter(v=>v.kind==='players'||v.kind==='database'),'Database and player saves');
  $('storage-keep').checked=r.retain;$('storage-last').hidden=!r.can_discard;
  $('storage-options').open=false;
  const remaining=r.app_bytes-sum(r.items);
  const other=remaining>0?' Other app data and worlds use about '+size(remaining)+'.':'';
  const extra=r.protected_folders?' '+r.protected_folders+' unrecognized folders kept.':'';
  $('storage-note').textContent=(r.items.length?'Suggested cleanup keeps the restore point and individual saves.':'No managed copies found in this world.')+other+extra;
  suggest();
 }
 async function task(label,fn){
  if(working||busy||!activeProfile||activeProfile!==lastNative?.profile)return;
  working=window.worldStorageBusy=true;busy++;controls();renderSessionControls();
  $('storage-note').textContent=label;$('storage-note').dataset.result='yes';
  try{await fn();}
  catch(e){reset();$('storage-note').textContent=e.message+' Scan again to check remaining files.';notice(e.message,true);}
  finally{working=window.worldStorageBusy=false;busy--;renderSessionControls();controls();poll().catch(()=>{});}
 }
 const sdPrompts={
  export:'Select a destination folder. TRASC will create and verify a new game folder with your current files, including modified settings, logs and screenshots. Keep it private. Your characters and server data stay in the app.',
  link:'Select the game folder containing eqgame.exe. TRASC checks that its bulk assets match this world and keeps internal copies until you reclaim them.',
  relink:'Select the matching game folder. All linked files will be verified before the location changes.',
  internal:'Restore private copies of linked assets? Retained files are used first. The SD folder stays untouched.',
  release:'Have you played and zoned from the card? This removes the retained internal copies only after checking the card again. Keep your external folder safe.'
 };
 $('sd-cancel').onclick=()=>api('sd_cancel').catch(e=>notice(e.message,true));
 for(const op of Object.keys(sdPrompts))$('sd-'+op).onclick=async()=>{
  const profile=activeProfile,pick=['link','relink','export'].includes(op);
  const access=(pick&&!lastNative.client_storage.access)?' This needs Android’s broad All files access. Enable it for TRASC, then return to the picker.':'';
  const stop=lastNative.alive?' Save and stop this server and runtime first.':'';
  if(!confirm(sdPrompts[op]+access+stop))return;
  reset();forgetClear();
  const result=$('sd-result');result.dataset.profile=profile;
  await task('Preparing client storage…',async()=>{
   if(lastNative.alive){await api('runtime_stop');lastNative=await api('native_state');}
   if(!cleanupStopped()||profile!==activeProfile)throw Error('Wait for this world and the game to stop.');
   result.textContent=pick?'Select a folder…':'Checking files…';
   const timer=setInterval(async()=>{
    try{
     const p=await api('sd_progress',{},3500);
     if(!p.active||!working||activeProfile!==profile)return;
     $('sd-cancel').hidden=false; result.textContent='Checking and transferring files · '+size(p.done)+' processed';
    }catch{}
   },1000);
   try{
    let r=pick?await api('pick',{kind:'sd-'+op}):await api('sd_'+op,{confirmed:true});
    if(r.cancelled){result.textContent='Cancelled. Your active client is unchanged.';return;}
    if(profile!==activeProfile||r.profile!==profile)throw Error('World changed. Review client storage again.');
    result.textContent=r.message;
    if(op==='export'&&!lastNative.client_storage.linked&&confirm(r.message+' Use the verified folder for this world now? Your private copies will be kept until you reclaim them.')){
     r=await api('sd_use_export',{token:r.token,confirmed:true});result.textContent=r.message;
    }
    $('storage-note').textContent='Client storage checked.';
    notice(r.message);
   }catch(e){result.textContent=e.message;throw e;}
   finally{clearInterval(timer);$('sd-cancel').hidden=true;lastNative=await api('native_state');}
  });
 };
 $('profile-clear-word').oninput=controls;
 $('profile-clear-cancel').onclick=()=>{forgetClear();controls();$('storage-note').textContent='Cancelled. Your profile is unchanged.';};
 $('profile-clear-panel').ontoggle=()=>{if(!$('profile-clear-panel').open){forgetClear();controls();}};
 $('profile-clear-review').onclick=async()=>{
  const id=activeProfile;
  if(lastNative?.alive&&!confirm('Save and stop the server and runtime to review this profile? Exit connected games first.'))return;
  reset();forgetClear();
  await task('Measuring the selected profile…',async()=>{
   if(lastNative?.alive){await api('runtime_stop');lastNative=await api('native_state');}
   if(!cleanupStopped()||id!==activeProfile)throw Error('Wait for this world and the game to stop.');
   const r=await api('profile_clear_review');
   if(!r.token||r.profile!==id||id!==activeProfile)throw Error('World changed. Review it again.');
   clearReview=r;
   $('storage-note').textContent='Review the selected profile before clearing it.';
   $('profile-clear-summary').textContent=r.name+' · '+size(r.bytes)+' across '+r.files.toLocaleString()+' files. This includes every internal restore point for this world. Save a Single Profile Backup elsewhere first if you want to keep your progress.';
   $('profile-clear-check').hidden=false;
   $('profile-clear-word').scrollIntoView({block:'nearest'});
  });
 };
 $('profile-clear-submit').onclick=async()=>{
  const r=clearReview,typed=$('profile-clear-word').value;
  if(!r||r.profile!==activeProfile||typed!=='CLEAR'||!cleanupStopped())return;
  forgetClear();
  await task('Clearing '+r.name+'…',async()=>{
   const result=await api('profile_clear',{token:r.token,typed,confirmed:true});
   if(result.profile!==r.profile||!result.cleared)throw Error('Could not confirm the reset.');
   for(const key of ['setup-mode','staged-setup','setup-follow']){
    try{localStorage.removeItem('trasc.'+key+'.'+r.profile);}catch{}
   }
   try{
    for(const key of Object.keys(localStorage))if(key.startsWith('trasc.panels.'+r.profile+'.'))localStorage.removeItem(key);
   }catch{}
   reloadLauncher();
  });
 };
 $('storage-scan').onclick=async()=>{
  if(!builtIn())return;
  forgetClear();
  if(lastNative?.alive&&!confirm('Save and stop the local server and runtime to measure backups? Exit all connected clients first.'))return;
  if(card.dataset.controllerCardCollapsed==='true')card.querySelector('h3').click();
  reset();
  await task('Measuring backups and update files… Large worlds can take a moment.',async()=>{
   if(lastNative?.alive){await api('runtime_stop');lastNative=await api('native_state');}
   if(!cleanupStopped())throw Error('Wait for the game and runtime to close.');
   const result=await api('world_storage_scan');
   if(result.profile!==activeProfile)throw Error('World changed.');
   show(result);
  });
 };
 function prompt(discard){
  if(discard){selected.clear();totals();}
  const items=discard?review.items.filter(i=>i.kind==='restore'):selection();
  if(!items.length||items.length>500){notice('Choose between 1 and 500 copies.',true);return;}
  confirmation={token:review.token,paths:items.map(i=>i.path),confirmed:true,discard:discard?items[0].path:''};
  $('storage-warning').textContent=discard?'Remove the '+size(sum(items))+' backup from '+new Date(items[0].created).toLocaleString()+'? Restore previous world will be unavailable until an update changes your world again.':
   'Permanently delete '+items.length+' selected '+(items.length===1?'copy':'copies')+' ('+size(sum(items))+')? Your world and current restore point stay in place. Removing build caches can require downloading or compiling again.';
  $('storage-agree').textContent=discard?'I understand I will lose Restore previous world.':'I understand these copies cannot be recovered.';
  $('storage-consent').checked=false;$('storage-remove').textContent=discard?'Delete restore point':'Delete permanently';$('storage-prompt').hidden=false;controls();$('storage-prompt').scrollIntoView({block:'nearest'});
 }
 $('storage-review-delete').onclick=()=>prompt(false);
 $('storage-discard').onclick=()=>prompt(true);
 $('storage-cancel').onclick=()=>{clearPrompt();controls();};
 $('storage-consent').onchange=controls;
 $('storage-none').onclick=()=>{clearPrompt();selected.clear();totals();};
 $('storage-suggest').onclick=suggest;
 $('storage-remove').onclick=async()=>{
  if(!confirmation||!$('storage-consent').checked||!cleanupStopped()||confirmation.token!==review?.token)return;
  const args=confirmation;reset();
  await task('Rechecking and removing selected copies…',async()=>{
   const r=await api('world_storage_delete',args);
   const msg='Removed '+size(r.removed)+' of files. '+size(r.free_bytes)+' free on device.';
   $('storage-note').textContent=msg;notice(msg);
   cleanupReset();await browse().catch(()=>{});
  });
 };
 $('storage-keep').onchange=async()=>{
  clearPrompt();const enabled=$('storage-keep').checked;
  if(enabled&&!confirm('After each verified update, permanently remove the restore point it replaces and eligible temporary build files? This leaves the new restore point in place.')){$('storage-keep').checked=false;return;}
  await task('Saving cleanup preference…',async()=>{
   await api('world_storage_retention',{enabled});
   reset();$('storage-note').textContent=enabled?'Cleanup enabled for future verified updates. No files were deleted.':'Automatic cleanup off. Your backups are unchanged.';
  });
 };
 window.refreshWorldStorage=controls;controls();
})();
