'use strict';
// The cards preview a profile. Only a deliberate action switches the native
// workspace. Never open a picker or begin a write as a side effect of a reload.
(()=>{
 const worlds={
  custom:['Triptych','Choose a RoF2 folder or ZIP on your device or SD card. TRASC supplies the Triptych database.'],
  traditional:['Traditional','Choose a clean RoF2 folder or ZIP on your device or SD card. TRASC supplies the PEQ database.'],
  takp:['TAKP','Choose a Windows TAKP 2.1 or 2.2 folder or ZIP. The database is included.']
 };
 const panels={'profile-drawer':'world-toggle','manual-drawer':'controls-toggle'};
 const cardGroup=document.querySelector('#welcome .world-cards');
 let paintedCatalog='';
 function syncCards(){
  if(paintedCatalog===worldListKey)return;
  paintedCatalog=worldListKey;
  for(const card of cardGroup.querySelectorAll('[data-family]'))card.remove();
  for(const world of worldList.filter(w=>namedWorld(w.id))){
   const card=cardGroup.querySelector('[data-world="'+world.family+'"]').cloneNode(true);
   card.dataset.world=world.id;card.dataset.family=world.family;
   card.querySelector('strong').textContent=world.name;
   card.querySelector('.world-label').textContent=worldFamilies[world.family];
   card.querySelector('.world-info').textContent=worldClients[world.client];
   cardGroup.append(card);
  }
 }
 const nameFor=id=>worlds[id]?.[0]||worldRecord(id)?.name;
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
  if(!worldRecord())return;
  syncCards();
  routeAfterSwitch();
  $('world-toggle').setAttribute('aria-label',nameFor(activeProfile)+' · Choose world');
  const on=lastNative?.alive||lastClientNative?.alive;
  $('controls-toggle').classList.toggle('services-on',!!on);
  $('controls-toggle').setAttribute('aria-label',on?'Manual controls, services running':'Manual controls');
  const fresh=!!(lastNative&&lastClientNative&&!hasFiles(activeProfile)&&!lastNative.installing&&!lastNative.session_busy);
  const show=fresh&&currentTab==='play';
  write('world-short',show?'Worlds':nameFor(activeProfile));
  $('welcome').hidden=!show;
  document.body.classList.toggle('first-visit',show);
  if(!show)return;
  if(!worldRecord(selected))selected=activeProfile;
  const known=hasFiles(selected),name=nameFor(selected);
  for(const card of cardGroup.querySelectorAll('[data-world]')){
   card.setAttribute('aria-pressed',String(card.dataset.world===selected));
   card.disabled=switching;
  }
  write('welcome-world',known?name+' files found':'New '+name+' profile');
  write('welcome-needs',known?'Open this world to check its installation and continue where you left off.':(worlds[selected]?.[1]||clientHelp[worldRecord(selected)?.client]));
  write('welcome-start',switching?'Opening '+name+'…':(known?'Open ':'Set up ')+name);
  const blocked=switching||!!(busy||sessionAction||lastClientNative?.busy||(selected!==activeProfile&&$('world-profile').disabled));
  for(const id of ['welcome-start','welcome-existing','welcome-restore'])$(id).disabled=blocked;
  $('welcome-existing').hidden=known;
 }
 async function begin(mode,target=selected,restoreAt){
  if(!worldRecord(target)||!['new','existing','restore','play'].includes(mode))return;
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
 cardGroup.addEventListener('click',event=>{
  const card=event.target.closest('[data-world]');if(!card)return;
  selected=card.dataset.world;render();
 });
 $('welcome-start').addEventListener('click',()=>begin(hasFiles(selected)?'play':'new'));
 $('welcome-existing').addEventListener('click',()=>begin('existing'));
 $('welcome-restore').addEventListener('click',()=>begin('restore'));
 window.renderLauncherHome=render;
 render();
})();
