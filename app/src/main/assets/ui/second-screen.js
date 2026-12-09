'use strict';
// The game menu shares these settings. Read when this page opens or returns from
// the game. Ordinary launcher status polls must never reset a selection or save it.
(()=>{
 const toggle=$('second-enabled'),stone=$('second-stone'),dark=$('second-dark'),start=$('second-start');
 const status=$('second-status'),retry=$('second-retry');
 const names={custom:'Triptych',traditional:'Traditional',takp:'TAKP'};
 let page=null;
 const visible=()=>currentTab==='second-screen'&&activeProfile&&!document.hidden;
 const current=state=>state===page&&state.profile===activeProfile;
 function message(text,error=false){
  status.textContent=text;status.classList.toggle('error',error);retry.hidden=!error;
 }
 function paint(values){
  for(const control of [toggle,stone,dark,start])control.disabled=!values;
  toggle.textContent=values?.enabled?'On':'Off';toggle.setAttribute('aria-checked',String(!!values?.enabled));
  stone.setAttribute('aria-pressed',String(!!values&&!values.dark));dark.setAttribute('aria-pressed',String(!!values?.dark));
  start.value=values?.start||'last';
 }
 function unpack(result,profile){
  if(result?.profile!==profile||typeof result.enabled!=='boolean'||typeof result.dark!=='boolean'||
      ![...start.options].some(option=>option.value===result.start))throw Error('Could not verify the settings for this world.');
  return {enabled:result.enabled,dark:result.dark,start:result.start};
 }
 function describe(state,saved=false){
  const text=state.values.enabled?'Opens with the game when a second display is available.':'The game uses one screen.';
  message((saved?'Saved. ':'')+(names[state.profile]||worldRecord(state.profile)?.name||state.profile)+' · '+text);
 }
 async function read(){
  const state=page={profile:activeProfile};
  paint(null);message('Loading this world’s settings…');
  try{
   const result=await api('client_second_screen',{},10000);
   if(!current(state))return;
   state.values=unpack(result,state.profile);paint(state.values);describe(state);
  }catch(error){if(current(state))message(error.message,true);}
 }
 async function change(key,value){
  const state=page;
  if(!visible()||!state||!current(state)||!state.values||state.values[key]===value)return;
  // Serialize fast controller edits. Keep focus on the same control while a
  // previous save is in flight, then send only the newest complete selection.
  state.values={...state.values,[key]:value};paint(state.values);
  if(state.saving)return;
  state.saving=true;message('Saving…');
  try{
   while(current(state)){
    const requested=state.values;
    const result=await api('client_second_screen',requested,10000);
    if(!current(state))return;
    const saved=unpack(result,state.profile);
    if(state.values!==requested)continue;
    state.values=saved;paint(saved);describe(state,true);break;
   }
  }catch(error){
   if(!current(state))return;
   state.values=null;paint(null);message('Could not confirm changes. '+error.message,true);
  }finally{
   state.saving=false;
   if(current(state)&&!visible())page=null;
  }
 }
 window.renderSecondScreenSettings=()=>{
  if(!visible()){if(!page?.saving)page=null;return;}
  if(page?.profile!==activeProfile)read();
 };
 toggle.addEventListener('click',()=>change('enabled',!page?.values?.enabled));
 stone.addEventListener('click',()=>change('dark',false));
 dark.addEventListener('click',()=>change('dark',true));
 start.addEventListener('change',()=>change('start',start.value));
 retry.addEventListener('click',()=>{if(visible()&&!page?.saving)read();});
 document.addEventListener('visibilitychange',window.renderSecondScreenSettings);
})();
