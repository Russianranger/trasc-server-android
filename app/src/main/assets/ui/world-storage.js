'use strict';
(()=>{
 const card=document.createElement('article');card.className='card';card.id='world-storage';card.hidden=true;
 card.innerHTML=`<div class="section-title"><h3>World storage</h3><button id="storage-scan">Scan storage</button></div>
 <p id="storage-note" class="hint" role="status" aria-live="polite"></p>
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
   <small>Keep the new restore point. Remove the one it replaces and the temporary build created by that update. Restores and failed updates keep their safety copies.</small>
   <div id="storage-last" hidden><p>This removes your one-tap way back. Keep a separate profile backup first.</p><button id="storage-discard" class="danger">Review removing restore point</button></div>
  </details>
 </div>`;
 $('files-session-backup').before(card);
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
  card.hidden=activeProfile!=='custom';
  const n=lastNative,c=lastClientNative;
  if(!working&&review&&(card.hidden||!cleanupStopped())){reset();$('storage-note').textContent='Scan again with the game closed.';}
  const blocked=working||!!busy;
  $('storage-scan').textContent=working?'Working…':n?.alive?'Stop runtime & scan':'Scan storage';
  $('storage-scan').disabled=blocked||!n||!c||n.installing||n.session_busy||c.alive||c.busy||lastState?.jobs?.some(j=>['queued','running'].includes(j.status));
  if(!working&&!review){
   if(c?.alive||c?.busy){delete $('storage-note').dataset.result;$('storage-note').textContent='Exit the game to scan its backups.';}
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
  if(working||busy||activeProfile!=='custom')return;
  working=window.worldStorageBusy=true;busy++;controls();renderSessionControls();
  $('storage-note').textContent=label;$('storage-note').dataset.result='yes';
  try{await fn();}
  catch(e){reset();$('storage-note').textContent=e.message+' Scan again to check remaining files.';notice(e.message,true);}
  finally{working=window.worldStorageBusy=false;busy--;renderSessionControls();controls();poll().catch(()=>{});}
 }
 $('storage-scan').onclick=async()=>{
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
  if(enabled&&!confirm('After each verified update, permanently remove the restore point it replaces and that update’s new build cache? This leaves the new restore point in place.')){$('storage-keep').checked=false;return;}
  await task('Saving cleanup preference…',async()=>{
   await api('world_storage_retention',{enabled});
   reset();$('storage-note').textContent=enabled?'Cleanup enabled for future verified updates. No files were deleted.':'Automatic cleanup off. Your backups are unchanged.';
  });
 };
 window.refreshWorldStorage=controls;controls();
})();
