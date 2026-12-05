'use strict';
// The Android inventory stays available with either runtime stopped or broken.
(()=>{
 const labels={active:'Active logs',server:'Server logs',client:'Client logs',build:'Build logs',launcher:'Launcher logs',misc:'Misc logs'};
 const descriptions={active:'Written within the last 10 seconds, grouped by category. Quiet processes may still be running.',server:'World, zones, login, database and other server processes.',client:'Game, Wine, graphics, audio and client runtime diagnostics.',build:'Server compilation and client component compiler output.',launcher:'TRASC controls, setup tasks, runtime startup and Android diagnostics.',misc:'Other diagnostic files that do not match a category.'};
 let category='active',entries=[],selected='',profile=null,sequence=0,pendingScan=false;
 const buttons=[...document.querySelectorAll('[data-log-category]')];
 const fresh=ticket=>ticket===sequence&&profile===activeProfile;
 function resetProfile(){
  if(profile===activeProfile)return;
  profile=activeProfile;entries=[];selected='';category='active';sequence++;pendingScan=false;
  $('log-output').textContent='Checking this profile’s logs…';
 }
 function paint(){
  for(const button of buttons){const key=button.dataset.logCategory,count=entries.filter(e=>key==='active'?e.active:e.category===key).length;
   button.querySelector('.log-count').textContent=String(count);button.setAttribute('aria-pressed',String(category===key));
  }
  $('log-category-title').textContent=labels[category];$('log-category-help').textContent=descriptions[category];
  const visible=entries.filter(e=>category==='active'?e.active:e.category===category);
  let current=entries.find(e=>e.name===selected);
  // Keep the reader on a log that has just become quiet. It is explicitly separate
  // from Active and does not contribute to its count.
  if(!current||(category!=='active'&&current.category!==category)){selected=visible[0]?.name||'';current=entries.find(e=>e.name===selected);}
  const select=$('log-name'),fragment=document.createDocumentFragment();
  function addOption(parent,entry){const option=document.createElement('option');option.value=entry.name;option.textContent=entry.name+(entry.active?' · Active':'');parent.append(option);}
  if(category==='active'){
   for(const key of Object.keys(labels).filter(k=>k!=='active')){
    const groupEntries=visible.filter(e=>e.category===key);if(!groupEntries.length)continue;
    const group=document.createElement('optgroup');group.label=labels[key];groupEntries.forEach(e=>addOption(group,e));fragment.append(group);
   }
   if(current&&!current.active){const group=document.createElement('optgroup');group.label='Last viewed · no recent writes';addOption(group,current);fragment.append(group);}
  }else visible.forEach(e=>addOption(fragment,e));
  if(!fragment.childNodes.length){const option=document.createElement('option');option.value='';option.textContent='No logs in this category';fragment.append(option);}
  // Avoid replacing an open native select on every poll when nothing changed.
  const signature=JSON.stringify([category,visible.map(e=>[e.name,e.active]),current?.active===false&&category==='active'?selected:null]);
  if(select.dataset.catalog!==signature){select.replaceChildren(fragment);select.dataset.catalog=signature;}
  select.value=selected;select.disabled=!selected;
  $('log-empty').hidden=visible.length>0;
  $('log-empty').textContent=category==='active'?'No logs have been written to in the last 10 seconds. Choose another category to read saved logs.':'No '+labels[category].toLowerCase()+' have been recorded for this profile.';
  $('log-selection-status').textContent=current?labels[current.category]+' · '+(current.active?'Active':'No recent writes')+' · '+bytes(current.size)+' · Updated '+new Date(current.modified_ms).toLocaleString():'';
  if(!selected)$('log-output').textContent='Choose a category with logs to read its output.';
 }
 window.refreshLogBrowser=async(force=true)=>{
  resetProfile();if(pendingScan&&!force)return;
  const ticket=++sequence;pendingScan=true;
  const read=force||$('follow-log').checked,name=read?selected:'';
  try{
   const result=await api('logs',{name});if(!fresh(ticket)||(result.profile&&result.profile!==profile))return;
   entries=(result.entries||[]).filter(e=>e&&typeof e.name==='string'&&labels[e.category]&&e.category!=='active');
   paint();
   if(read&&selected){
    let text=result.text;
    if(selected!==name){const tail=await api('logs',{name:selected});if(!fresh(ticket)||(tail.profile&&tail.profile!==profile))return;text=tail.text;}
    const view=$('log-output');view.textContent=text||'No log output yet.';
    if($('follow-log').checked)view.scrollTop=view.scrollHeight;
   }
  }finally{if(ticket===sequence)pendingScan=false;}
 };
 for(const button of buttons)button.addEventListener('click',()=>{
  resetProfile();category=button.dataset.logCategory;selected='';sequence++;paint();
  $('log-output').textContent=selected?'Loading log…':'Choose a category with logs to read its output.';
  window.refreshLogBrowser(true).catch(e=>notice(e.message,true));
 });
 $('log-name').addEventListener('change',()=>{selected=$('log-name').value;sequence++;$('log-output').textContent='Loading log…';window.refreshLogBrowser(true).catch(e=>notice(e.message,true));});
 $('follow-log').addEventListener('change',()=>{if($('follow-log').checked)window.refreshLogBrowser(true).catch(e=>notice(e.message,true));});
 paint();
})();
