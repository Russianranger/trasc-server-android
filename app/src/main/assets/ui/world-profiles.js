'use strict';

const worldClients={rof2:'Rain of Fear II',takp:'Windows TAKP',hailstone:'Project Hailstone (experimental)',tob:'The Outer Brood (inspection only)'};
const clientHelp={
 rof2:'Use a complete Windows RoF2 client ZIP compatible with this server.',
 takp:'Use the Windows TAKP 2.1 or 2.2 client. This template includes its pinned server and database.',
 hailstone:'Import the Hailstone Windows x64 package and your own EverQuest game assets. Use Import client ZIP twice if they are separate. Experimental play requires a compatible server and Turnip graphics.',
 tob:'Import your Windows x64 client to inspect its executable and game files. This launcher has no verified ToB launch path.'
};
const worldFamilies={custom:'Triptych-compatible',traditional:'Traditional EQEmu',takp:'TAKP'};
const bundledWorlds=[
 {id:'custom',name:'TRASC Custom',family:'custom',client:'rof2'},
 {id:'traditional',name:'Traditional EQEmu',family:'traditional',client:'rof2'},
 {id:'takp',name:'TAKP World',family:'takp',client:'takp'}
];
let worldList=bundledWorlds,worldListKey='',worldEditorBusy=false;
const namedWorld=id=>/^world[1-3]$/.test(id);
const worldRecord=(id=activeProfile)=>worldList.find(entry=>entry.id===id);
const worldFamily=(id=activeProfile)=>worldRecord(id)?.family||(id===lastNative?.profile&&lastNative?.profile_family)||'custom';
const experimentalClient=(kind=worldRecord()?.client)=>kind==='hailstone'||kind==='tob';
const worldCount=()=>worldList.filter(w=>namedWorld(w.id)).length;
function syncWorldList(n){
 const extras=Array.isArray(n.world_profiles)?n.world_profiles.filter(w=>w&&namedWorld(w.id)&&typeof w.name==='string'&&Object.hasOwn(worldFamilies,w.family)&&Object.hasOwn(worldClients,w.client)):[];
 const list=[...bundledWorlds,...extras],key=JSON.stringify(list);
 if(key!==worldListKey){
  worldList=list;worldListKey=key;
  const select=$('world-profile'),selected=select.value;
  select.replaceChildren(...list.map(w=>new Option(w.name,w.id)));
  select.value=worldRecord(selected)?selected:n.profile;
 }
 renderWorldEditor();
}
function renderWorldEditor(){
 const count=worldCount(),full=count>=3;
 $('world-slots').textContent=count+' of 3 additional worlds used';
 $('world-add').disabled=full||worldEditorBusy||!lastNative||!!lastNative.session_busy;
 $('world-export').disabled=worldEditorBusy||!activeProfile||!!lastNative?.session_busy;
 for(const control of $('world-editor').elements)control.disabled=worldEditorBusy||full;
}
function worldClientOptions(preferred){
 const family=$('world-family').value,select=$('world-client'),old=preferred||select.value;
 const allowed=family==='takp'?['takp']:['rof2','hailstone','tob'];
 select.replaceChildren(...allowed.map(id=>new Option(worldClients[id],id)));
 select.value=allowed.includes(old)?old:allowed[0];
 $('world-client-help').textContent=clientHelp[select.value];
 $('world-source').hidden=family==='takp';
}
function worldMessage(message,error=false){
 const el=$('world-message');el.hidden=!message;el.classList.toggle('error',error);el.textContent=message;
}
function worldEditorOpen(open){
 $('world-editor').hidden=!open;$('world-add').setAttribute('aria-expanded',String(open));
 if(open){worldClientOptions();$('world-name').focus();}
}
function templateFor(world){
 const data={version:1,name:world.name,family:world.family,client:world.client};
 if(world.requirements){
  data.version=2;data.requirements=templateEditor.checked(world.requirements,world.family);
 }
 if(world.repo)data.repo=world.repo;
 if(world.ref)data.ref=world.ref;
 return data;
}
function checkWorldTemplate(value){
 if(!value||![1,2].includes(value.version)||(value.version===1&&value.requirements!==undefined)||typeof value.name!=='string'||!Object.hasOwn(worldFamilies,value.family)||
    !Object.hasOwn(worldClients,value.client)||(value.family==='takp')!==(value.client==='takp'))
  throw Error('Choose a version 1 or 2 TRASC world template with a world name, server template and matching client.');
 if(!value.name.trim()||[...value.name.trim()].length>40)throw Error('Choose a world name of 1 to 40 characters.');
 const repoName=typeof value.repo==='string'?value.repo.split('/').at(-1).replace(/[.]git$/i,''):'';
 if((value.repo!=null&&typeof value.repo!=='string')||(value.ref!=null&&typeof value.ref!=='string')||
    (value.repo&&!/^https:\/\/github\.com\/[A-Za-z0-9][\w.-]{0,99}\/[\w.-]{1,100}$/.test(value.repo))||
    (value.repo&&['','.','..'].includes(repoName))||
    (value.ref&&(!value.repo||!/^[A-Za-z0-9_][A-Za-z0-9._/+\-]{0,199}$/.test(value.ref)||
      value.ref.includes('..')||value.ref.includes('//')||/[./]$/.test(value.ref)||
      value.ref.split('/').some(part=>part.startsWith('.')||part.endsWith('.lock'))))||(value.family==='takp'&&(value.repo||value.ref)))
  throw Error('Choose an HTTPS GitHub repository and an optional revision, or leave both blank for the template default.');
 if(value.version===2)templateEditor.checked(value.requirements,value.family);
 return templateFor(value);
}
async function worldEditAction(fn){
 if(worldEditorBusy)return;
 worldEditorBusy=true;renderWorldEditor();worldMessage('');
 try{await fn();}
 catch(error){worldMessage(error.message,true);}
 finally{worldEditorBusy=false;renderWorldEditor();}
}
document.addEventListener('DOMContentLoaded',()=>{
 $('world-add').addEventListener('click',()=>{worldMessage('');worldEditorOpen($('world-editor').hidden);});
 $('world-cancel').addEventListener('click',()=>{worldEditorOpen(false);worldMessage('');$('world-add').focus();});
 $('world-family').addEventListener('change',()=>worldClientOptions());
 $('world-client').addEventListener('change',()=>{$('world-client-help').textContent=clientHelp[$('world-client').value];});
 $('world-import').addEventListener('click',()=>worldEditAction(async()=>{
  const result=await api('profile_template_open');if(result.cancelled)return;
  const w=checkWorldTemplate(result.template);
  $('world-family').value=w.family;worldClientOptions(w.client);$('world-name').value=w.name;
  $('world-repo').value=w.repo||'';$('world-ref').value=w.ref||'';$('world-source').open=!!w.repo;
  templateEditor.write(w.requirements);
  worldMessage('Template loaded. Review the name, server and client before creating the world.');
 }));
 $('world-export').addEventListener('click',()=>worldEditAction(async()=>{
  const w=worldRecord($('world-profile').value);
  if(!w)throw Error('Select a world to export.');
  const result=await api('profile_template_save',{template:templateFor(w)});
  if(!result.cancelled)worldMessage('Saved the server and client template for '+w.name+'.');
 }));
 $('world-editor').addEventListener('submit',event=>{
  event.preventDefault();
  worldEditAction(async()=>{
   if(worldCount()>=3)throw Error('All three additional world slots are in use.');
   const family=$('world-family').value;
   const req=templateEditor.read();
   const extra=req.files.length||req.client_builds.length?{version:2,requirements:req}:{version:1};
   const recipe=checkWorldTemplate({...extra,name:$('world-name').value.trim(),family,client:$('world-client').value,
    repo:family==='takp'?'':$('world-repo').value.trim(),ref:family==='takp'?'':$('world-ref').value.trim()});
   const {version,...fields}=recipe;
   const result=await api('profile_create',version===2?recipe:fields);
   if(!namedWorld(result.id))throw Error('Refresh the world list to check the newly created world.');
   // A running game can delay switching. Preserve the new world and select it for later.
   const created={...fields,id:result.id};
   syncWorldList({world_profiles:[...worldList.filter(w=>w.id!==result.id),created],profile:activeProfile});
   $('world-profile').value=result.id;syncProfileControls();
   worldEditorOpen(false);$('world-editor').reset();templateEditor.write(null);
   worldMessage('Created '+created.name+'.'+($('world-profile').disabled?' Stop the client and server runtime to switch to it.':''));
   window.renderLauncherHome?.();
   if(!$('world-profile').disabled)await window.openWorldSetup(result.id,'new');
  });
 });
});

function configureClientTemplate(){
 const kind=worldRecord()?.client;
 if(!experimentalClient(kind))return;
 document.body.dataset.gameClient=kind;
 $('client-import-title').textContent='Import '+(kind==='hailstone'?'Project Hailstone':'The Outer Brood');
 $('client-import-help').textContent=clientHelp[kind]+' Open this world’s server runtime before importing.';
 $('client-launch-label').textContent=kind==='hailstone'?'Hailstone':'ToB';
 $('client-identity').hidden=false;
 const legacyPanels=['client-ui-panel','addon-panel','dll-panel','client-options','spell-fix-panel','client-spellbook-panel',
  'client-4gb-panel','game-settings-tile','client-connection-panel','prefix-fix-panel'];
 for(const id of legacyPanels)$(id).setAttribute('data-legacy-client','');
 for(const id of ['export-client','client-directx-online'])$(id).closest('.card')?.setAttribute('data-legacy-client','');
}
function renderClientIdentity(identity=lastState?.profile===activeProfile?lastState.client_identity:null){
 const kind=worldRecord()?.client;if(!experimentalClient(kind))return;
 $('client-identity-label').textContent=identity?.label||worldClients[kind];
 $('client-identity-message').textContent=identity?.message||(lastNative?.alive?'Import your program and game files to inspect this client.':'Open this world’s server runtime to inspect its client files.');
 $('client-identity-build').textContent=[identity?.architecture,identity?.protocol,identity?.verification,identity?.fingerprint].filter(Boolean).join(' · ');
 const blocked=!!(busy||!lastNative?.alive||lastNative.session_busy||lastClientNative?.alive||lastClientNative?.busy);
 $('inspect-client').disabled=blocked;
 $('prepare-hailstone').hidden=kind!=='hailstone';
 $('prepare-hailstone').disabled=blocked||!!lastState?.running;
 $('client-launch').disabled=!!(kind==='tob'||!identity?.launch_supported||!lastClientNative?.installed||lastClientNative.alive||lastClientNative.busy||busy);
}
