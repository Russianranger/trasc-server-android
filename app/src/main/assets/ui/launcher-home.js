'use strict';
// The cards preview a profile. Only a deliberate action switches the native
// workspace. Never open a picker or begin a write as a side effect of a reload.
(()=>{
 const worlds={
  custom:['Triptych','You’ll need a RoF2 client ZIP and a full Triptych database.'],
  traditional:['Traditional','You’ll need a clean RoF2 ZIP and a complete PEQ database.'],
  takp:['TAKP','Bring a Windows TAKP 2.1 or 2.2 client ZIP. The database is included.']
 };
 const panels={'profile-drawer':'world-toggle','manual-drawer':'controls-toggle'};
 const cards=[...document.querySelectorAll('#welcome [data-world]')];
 const key='trasc.pending-setup-route';
 let selected=null,switching=false,checkedRoute=false;
 function toggle(id,open){
  $(id).hidden=!open;
  $(panels[id]).setAttribute('aria-expanded',String(open));
 }
 window.openLauncherDrawer=id=>{if(panels[id])toggle(id,true);};
 for(const [id,btn] of Object.entries(panels)){
  toggle(id,false);
  $(btn).addEventListener('click',()=>toggle(id,$(id).hidden));
 }
 $('launcher-home').addEventListener('click',()=>{
  for(const id in panels)toggle(id,false);
  tab('play');window.scrollTo(0,0);
 });
 $('welcome-help').addEventListener('click',()=>{
  const help=$('welcome-hints');help.hidden=!help.hidden;
  $('welcome-help').setAttribute('aria-expanded',String(!help.hidden));
 });
 function hasFiles(id){
  const info=lastNative?.setup_profiles?.[id];
  return !!(info?.configured||info?.saved||info?.error||info?.origin==='restored'||
   (id===activeProfile&&(lastNative?.installed||lastNative?.alive||lastClientNative?.installed||lastClientNative?.alive)));
 }
 function routeAfterSwitch(){
  if(checkedRoute||!activeProfile||!lastNative||!lastClientNative||!window.openGuidedSetup)return;
  checkedRoute=true;
  let route;
  try{route=JSON.parse(sessionStorage.getItem(key));sessionStorage.removeItem(key);}catch{return;}
  if(!route||route.profile!==activeProfile||!['new','existing','restore','play'].includes(route.mode)||
     !Number.isFinite(route.at)||Math.abs(Date.now()-route.at)>60000)return;
  // Let the active profile and setup ledger settle before showing the guide.
  queueMicrotask(async()=>{
   if(activeProfile!==route.profile||currentTab!=='play')return;
   if(route.mode==='play'){window.scrollTo(0,0);return;}
   await window.openGuidedSetup(route.mode);
   if(Number.isFinite(route.restoreAt))window.focusRestoreReview?.(route.profile,route.restoreAt);
  });
 }
 const write=(id,text)=>{if($(id).textContent!==text)$(id).textContent=text;};
 function render(){
  if(!worlds[activeProfile])return;
  routeAfterSwitch();
  $('world-toggle').setAttribute('aria-label',worlds[activeProfile][0]+' · Choose world');
  const on=lastNative?.alive||lastClientNative?.alive;
  $('controls-toggle').classList.toggle('services-on',!!on);
  $('controls-toggle').setAttribute('aria-label',on?'Manual controls, services running':'Manual controls');
  const fresh=!!(lastNative&&lastClientNative&&!hasFiles(activeProfile)&&!lastNative.installing&&!lastNative.session_busy);
  const show=fresh&&currentTab==='play';
  write('world-short',show?'Worlds':worlds[activeProfile][0]);
  $('welcome').hidden=!show;
  document.body.classList.toggle('first-visit',show);
  if(!show)return;
  if(!selected)selected=activeProfile;
  const known=hasFiles(selected),name=worlds[selected][0];
  for(const card of cards){
   card.setAttribute('aria-pressed',String(card.dataset.world===selected));
   card.disabled=switching;
  }
  write('welcome-world',known?name+' files found':'New '+name+' profile');
  write('welcome-needs',known?'Open this world to check its installation and continue where you left off.':worlds[selected][1]);
  write('welcome-start',switching?'Opening '+name+'…':(known?'Open ':'Set up ')+name);
  const blocked=switching||!!(busy||sessionAction||lastClientNative?.busy||(selected!==activeProfile&&$('world-profile').disabled));
  for(const id of ['welcome-start','welcome-existing','welcome-restore'])$(id).disabled=blocked;
  $('welcome-existing').hidden=known;
 }
 async function begin(mode,target=selected,restoreAt){
  if(!Object.hasOwn(worlds,target)||!['new','existing','restore','play'].includes(mode))return;
  if(switching||busy||sessionAction||lastNative?.installing||lastNative?.session_busy||lastClientNative?.busy)return;
  if(target===activeProfile){if(mode==='play')tab('play');else window.openGuidedSetup(mode);return;}
  if($('world-profile').disabled){notice('Finish the current operation before switching worlds.',true);return;}
  switching=true;busy++;activeUiActions.add('switch-profile');renderSessionControls();
  try{
   await api('profile_switch',{profile:target});
   // Storage may be turned off. In that case land on the selected world.
   try{sessionStorage.setItem(key,JSON.stringify({profile:target,mode,at:Date.now(),restoreAt}));}catch{}
   if(typeof resetBots==='function')resetBots();
   reloadLauncher();
  }catch(error){
   activeUiActions.delete('switch-profile');busy--;switching=false;renderSessionControls();notice(error.message,true);
  }
 }
 window.openWorldSetup=(target,mode,restoreAt)=>begin(mode,target,restoreAt);
 for(const card of cards)card.addEventListener('click',()=>{selected=card.dataset.world;render();});
 $('welcome-start').addEventListener('click',()=>begin(hasFiles(selected)?'play':'new'));
 $('welcome-existing').addEventListener('click',()=>begin('existing'));
 $('welcome-restore').addEventListener('click',()=>begin('restore'));
 window.renderLauncherHome=render;
 render();
})();
