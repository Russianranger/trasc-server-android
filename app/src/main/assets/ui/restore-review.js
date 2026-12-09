'use strict';
// A restore receipt is a historical snapshot. Never use it to enable Play or to skip
// a fresh check, and never send a repair to the currently selected world by mistake.
(()=>{
 const labels={custom:'Triptych',traditional:'Traditional',takp:'TAKP'};
 const issues={client_data:'Generated client files',client_files:'Client installation',compatibility:'Client compatibility',
  server:'Server files',maps:'World maps',scripts:'Quests and scripts',opcodes:'Opcodes and patches',database:'Database',connection:'Login address',
  account:'Login account',rules:'Gameplay rules',bots:'Companion data'};
 const build=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;};
 const pendingKey='trasc.show-restore-result';
 let justRestored=null,shown=false;
 try{
  justRestored=JSON.parse(sessionStorage.getItem(pendingKey)||'null');
  sessionStorage.removeItem(pendingKey);
 }catch{}
 function button(label,fn,primary=false){
  const el=build('button',label,primary?'restore-next':'secondary');
  el.type='button';el.addEventListener('click',fn);return el;
 }
 function mount(id,before,after){
  const box=build('details',null,'restore-outcome');box.id=id;box.hidden=true;
  box.append(build('summary','Last restore results'),build('div',null,'restore-results'));
  if(before)before.before(box);else after.after(box);
  return box;
 }
 const restore=$('setup-restore-panels'),backups=$('files-session-backup');
 if(!restore||!backups)return;
 const setupBox=mount('restore-last-result',restore),filesBox=mount('files-restore-last-result',null,backups);
 const jump=button('Restore a backup',()=>window.openGuidedSetup('restore'));
 jump.id='files-restore-backup';$('files-session-export-all').after(jump);
 for(const id of ['session-import','session-import-all']){
  const card=$(id).closest('article');
  if(!card)continue;
  const hint=card.querySelector('p');
  if(hint)hint.textContent=id==='session-import'
   ?'Choose a backup ZIP for the selected world. Review the local data and runtime it would replace before confirming.'
   :'Choose a multi-profile ZIP. See what will change in each world before restoring. Profiles missing from the backup stay untouched.';
 }
 // A profile switch reloads the WebView. Reopen only the receipt that the
 // player selected. Starting a stopped runtime still needs a separate tap.
 window.focusRestoreReview=(id,at)=>{
  if(currentTab!=='setup'||activeProfile!==id||lastNative?.last_restore?.at!==at)return;
  const action=setupBox.querySelector('[data-review-profile="'+id+'"]');
  if(!action)return;
  setupBox.open=true;
  action.focus({preventScroll:true});action.closest('.restore-profile').scrollIntoView({block:'center'});
 };
 async function review(id,row,at){
  if(!activeProfile||busy||lastNative?.session_busy)return;
  const passed=row.state==='verified';
  if(id!==activeProfile){
   if($('world-profile').disabled){notice('Stop the client and server runtime, then finish transfers before switching profiles.',true);return;}
   window.openWorldSetup(id,passed?'play':'existing',row.issue?at:undefined);return;
  }
  if(passed){tab('play');window.scrollTo(0,0);return;}
  const issue=Object.hasOwn(issues,row?.issue)&&row.issue;
  let current;
  try{current=await window.openGuidedSetup('existing',!!(issue&&lastNative?.installed&&!lastNative.alive));}
  catch(error){notice(error.message,true);return;}
  if(!issue||activeProfile!==id||currentTab!=='setup'||current.historical||!lastNative?.alive||lastState?.profile!==id)return;
  // A historical issue may already be fixed. Never open an obsolete repair
  // or apply the old action to a different issue that appeared since then.
  const fix=$('setup-fix-'+issue);
  if(fix&&!fix.disabled){fix.click();return;}
  const next=current.evidence.rows.find(r=>Object.hasOwn(issues,r.id)&&$('setup-fix-'+r.id));
  if(next)window.navigateToControl('setup-fix-'+next.id);
 }
 function description(row){
  const counts=row.required>0?row.verified+' of '+row.required+' required checks passed.':'';
  switch(row.state){
   case 'retained':return 'No data in the ZIP for this profile. Local files kept.';
   case 'runtime_only':return 'Only the runtime was restored. Local world data kept. Verify before playing.';
   case 'not_configured':return 'Files restored. Complete the missing runtime or profile setup.';
   case 'unchecked':return 'Files restored. Verification did not finish. Run a fresh check.';
   case 'verified':return counts||'Installation checks passed.';
   default:return (counts?counts+' ':'')+(Object.hasOwn(issues,row.issue)?'Review '+issues[row.issue].toLowerCase()+'.':'Open this profile and run a fresh check.');
  }
 }
 function paint(box,receipt){
  const key=JSON.stringify([activeProfile,receipt,lastNative.installed,lastNative.alive]);
  if(box.dataset.receipt===key)return;
  box.dataset.receipt=key;box.hidden=false;
  const content=box.querySelector('.restore-results');
  content.replaceChildren();
  const scope=receipt.all?'All Profile Restore':'Single Profile Restore';
  const date=new Date(receipt.at).toLocaleString();
  box.querySelector('summary').textContent='Last restore results · '+scope;
  content.append(build('p','Results at the time of restore · '+date,'restore-stamp'));
  const retained=[];
  for(const [id,row] of Object.entries(receipt.profiles)){
   if(!row||!Object.hasOwn(labels,id)&&!namedWorld(id))continue;
   const label=labels[id]||row.name||worldRecord(id)?.name||id;
   if(row.state==='retained'){retained.push(label);continue;}
   const entry=build('div',null,'restore-profile');
   entry.dataset.profileId=id;entry.dataset.outcome=row.state;
   const copy=build('div'),state=row.state==='verified'?'Checks passed':row.state==='not_configured'?'Setup needed':'Review needed';
   copy.append(build('strong',label+' · '+state),build('p',description(row)));
   const intent=row.state==='verified'?'Open Play · '+label:id!==activeProfile?'Switch to '+label:
    Object.hasOwn(issues,row.issue)&&lastNative.installed?lastNative.alive?'Review fix':'Recheck & review':'Review setup';
   const action=button(intent,()=>review(id,row,receipt.at),id===activeProfile&&row.state!=='verified');
   action.dataset.reviewProfile=id;
   entry.append(copy,action);content.append(entry);
  }
  if(retained.length)content.append(build('p','Kept unchanged · '+retained.join(' and '),'restore-kept'));
  if(Object.values(receipt.profiles).some(r=>r?.work==='replace'||r?.runtime==='replace')){
   const copy=receipt.all?'TRASC retained recovery copies in app storage.':'TRASC kept the previous files in this profile’s recovery folders until its next replacement.';
   content.append(build('p',copy,'restore-kept'));
  }
 }
 function render(){
  if(!activeProfile||!lastNative||lastNative.session_busy)return;
  const saved=lastNative.last_restore;
  const receipt=justRestored?.profiles&&(!saved?.profiles||justRestored.at>=saved.at)?justRestored:saved;
  if(!receipt?.profiles||!Number.isFinite(receipt.at))return;
  for(const box of [setupBox,filesBox]){
   paint(box,receipt);
   for(const b of box.querySelectorAll('[data-review-profile]'))b.disabled=!!busy||!!sessionAction||!!lastNative.installing;
  }
  if(shown)return;
  shown=true;
  if(justRestored&&receipt.at===justRestored.at){
   setupBox.open=true;
   requestAnimationFrame(()=>{if(currentTab==='setup')setupBox.scrollIntoView({block:'start'});});
  }
 }
 const original=window.renderReadiness;
 window.renderReadiness=function(){original();render();};
 render();
})();
