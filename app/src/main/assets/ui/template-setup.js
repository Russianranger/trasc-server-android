'use strict';
const templateSetup = (() => {
 const box=$('template-checklist'), list=$('template-required-files'), clients=$('template-supported-clients');
 const node=(tag,value,cls='')=>Object.assign(document.createElement(tag),{textContent:value,className:cls});
 const phase={missing:'File needed',available:'Verified · ready to apply',applied:'Applied'};
 let scope='',report=null,pending=null,error='',attempted=false,displayKey='',setupMode='new',working=false;
 Object.assign(operationLabels,{template_input_import:'Checking template file',template_input_download:'Downloading template file',template_input_apply:'Applying template file'});
 function recipe(){return namedWorld(activeProfile)&&lastNative?.profile===activeProfile?worldRecord()?.requirements:null;}
 function live(){return !!(activeProfile&&lastNative?.alive&&lastNative.profile===activeProfile&&lastState?.profile===activeProfile);}
 function scopeKey(){return JSON.stringify([activeProfile,recipe(),live()]);}
 function activity(){return !!(sessionAction||lastNative?.session_busy||lastNative?.installing||lastState?.running||!lastClientNative||
  (lastClientNative.profile&&lastClientNative.profile!==activeProfile)||lastClientNative.alive||lastClientNative.busy||
  lastState?.jobs?.some(j=>['queued','running'].includes(j.status)));}
 function check(){
  if(!live()||!recipe())return Promise.resolve(null);
  if(pending)return pending;
  const before=scopeKey(),world=activeProfile;
  attempted=true;error='';
  const query=api('template_inputs_status',{}).then(result=>{
   if(before!==scopeKey())return null;
   if(result?.profile!==world||!Array.isArray(result.inputs)||!result.client)
    throw Error('The template report did not match this world. Check files again.');
   report=result;return result;
  }).catch(e=>{if(before===scopeKey()){error=e.message;report=null;}return null;}).finally(()=>{
   if(pending===query){pending=null;render();}
  });
  pending=query;render();
  return query;
 }
 function control(label,fn,role){
  const button=node('button',label,'secondary');button.type='button';button.addEventListener('click',fn);
  if(role)button.dataset.templateAction=role;
  return button;
 }
 function metadata(f){
  const details=document.createElement('details');
  details.append(node('summary','File details'),node('p','SHA-256 '+f.sha256,'template-meta'));
  if(f.url)details.append(node('p',f.url,'template-meta'));
  if(f.target)details.append(node('p','Source directory · '+f.target,'template-meta'));
  if(f.stripRoot)details.append(node('p','ZIP wrapper · '+f.stripRoot,'template-meta'));
  return details;
 }
 async function act(role,f,choice='',replace=false){
  if(working||busy||pending||!live()||activity())return;
  const before=scopeKey();
  working=true;busy++;error='';renderSessionControls();render();
  try{
   let args={id:f.id};
   if(role==='import'){
    const selected=await api('pick',{kind:'template-input'});
    if(selected.cancelled||before!==scopeKey())return;
    if(!selected.file||activity())throw Error('The world changed while choosing a file. Check its requirements again.');
    args.file=selected.file;
   }
   if(role==='apply'){
    args.confirm=true;if(choice)args.selection=choice;if(replace)args.replace=true;
   }
   await job('template_input_'+role,args);
   if(before===scopeKey())await check();
  }catch(e){if(before===scopeKey()){error=e.message;notice(e.message,true);}}
  finally{working=false;busy--;renderSessionControls();render();poll().catch(()=>{});}
 }
 function renderFile(declaration){
  const f=report?.inputs.find(i=>i.id===declaration.id)||declaration;
  const row=node('div','','template-file');row.dataset.templateId=f.id;
  const head=node('div','','template-file-head');
  head.append(node('h4',f.label),node('small',phase[f.state]||'Unchecked',f.state==='applied'?'template-applied':''));
  row.append(head,node('p',templateEditor.kinds[f.kind]+' · '+f.filename),metadata(f));
  if(f.message)row.append(node('p',f.message,'hint'));
  if(!f.state||f.state==='applied')return row;
  const buttons=node('div','','buttons');
  if(!f.cached){
   buttons.append(control('Choose file',()=>act('import',f),'import'));
   if(f.url)buttons.append(control('Download',()=>act('download',f),'download'));
  }
  row.append(buttons);
  if(f.state==='available'){
   const confirm=node('div','','template-confirm');confirm.hidden=true;
   const review=control('Review & apply',()=>{confirm.hidden=false;review.hidden=true;confirm.querySelector('select,button').focus();},'review');
   buttons.append(review);
   confirm.append(node('p',f.replace_required?'Replace the current '+templateEditor.kinds[f.kind].toLowerCase()+' in '+worldRecord().name+' with '+f.filename+'?':
    'Apply '+f.filename+' to '+worldRecord().name+'?'));
   const choices=f.database_choices||[];let select=null;
   if(choices.length){
    const field=node('label','Database to install');select=document.createElement('select');
    if(choices.length>1)select.add(new Option('Choose a database',''));
    for(const c of choices)select.add(new Option(c.label||c.id,c.id));
    field.append(select);confirm.append(field);
   }
   const actions=node('div','','buttons');
   const applyButton=control(f.replace_required?'Replace & apply':'Apply file',()=>act('apply',f,select?.value,!!f.replace_required),'apply');
   const updateChoice=()=>{applyButton.dataset.needsChoice=String(!!select&&!select.value);updateControls();};
   applyButton.dataset.needsChoice=String(!!select&&!select.value);
   if(select)select.addEventListener('change',updateChoice);
   actions.append(applyButton,control('Cancel',()=>{confirm.hidden=true;review.hidden=false;review.focus();}));
   confirm.append(actions);row.append(confirm);
  }
  return row;
 }
 function renderClients(requirements){
  const builds=requirements.client_builds||[];
  clients.hidden=!builds.length;clients.replaceChildren();
  if(!builds.length)return;
  clients.append(node('h4','Supported client builds'));
  const state=report?.client;
  clients.append(node('p',state?.message||'Compare the installed client executable to any listed build.'));
  const details=document.createElement('details');
  details.append(node('summary','View '+builds.length+' accepted '+(builds.length===1?'build':'builds')));
  for(const b of builds)details.append(node('p',b.label+' · '+b.sha256,'template-meta'));
  if(state?.fingerprint)details.append(node('p','Installed · '+state.fingerprint,'template-meta'));
  clients.append(details);
  if(['missing','mismatch','unknown'].includes(state?.state))
   clients.append(control('Open client import',()=>window.navigateToControl('client-import')));
 }
 function updateControls(){
  const disabled=!live()||!!pending||working||!!busy||activity();
  for(const b of list.querySelectorAll('button,select'))b.disabled=disabled||b.dataset.needsChoice==='true';
  $('template-refresh').hidden=!live();$('template-refresh').disabled=!!pending||working||!!busy||activity();
  $('template-runtime').hidden=live();$('template-runtime').textContent=lastNative?.installed?'Open runtime controls':'Open runtime setup';
  $('template-source').hidden=!live()||!!lastState?.source||!recipe()?.files?.some(f=>f.kind==='dependency');
 }
 function render(mode=setupMode){
  setupMode=mode;
  const current=scopeKey(),req=recipe();
  if(current!==scope){scope=current;pending=null;report=null;attempted=false;error='';displayKey='';}
  box.hidden=mode==='restore'||!req||!(req.files?.length||req.client_builds?.length);
  if(box.hidden)return;
  const files=req.files||[], builds=req.client_builds||[];
  const applied=report?.inputs.filter(f=>f.state==='applied').length;
  $('template-checklist-count').textContent=[files.length?(applied===undefined?files.length+' required':applied+' / '+files.length+' applied'):'',builds.length?builds.length+' client '+(builds.length===1?'build':'builds'):''].filter(Boolean).join(' · ');
  const status=$('template-checklist-status');status.classList.toggle('error',!!error);
  status.textContent=error||(pending?'Checking this world’s files…':!live()?'Open the server runtime to import or download the listed files.':
   activity()?'Finish current operations and stop the game and server before applying files.':report?'':'Check the installed files for '+worldRecord().name+'.');
  status.hidden=!status.textContent;
  const key=JSON.stringify([scope,report]);
  if(key!==displayKey){
   displayKey=key;list.replaceChildren(...files.map(renderFile));renderClients(req);
  }
  updateControls();
  if(box.open&&currentTab==='setup'&&live()&&!attempted&&!pending&&!busy&&!activity())check();
 }
 function open(){
  if(setupMode==='restore')window.openGuidedSetup('new');
  else tab('setup');
  box.open=true;box.scrollIntoView({block:'start'});box.querySelector('summary').focus({preventScroll:true});render();
 }
 async function requireFiles(){
  if(!recipe()?.files?.length)return;
  const result=await check();
  const missing=result?.inputs.find(f=>f.state!=='applied');
  if(!result||missing){open();throw Error(missing?'Apply '+missing.label+' in Template requirements, then review setup.':error||'Check the template files before reviewing setup.');}
 }
 $('template-refresh').onclick=check;
 $('template-source').onclick=()=>window.navigateToControl('source-git');
 $('template-runtime').onclick=()=>window.navigateToControl(lastNative?.installed?'setup-runtime-open':'runtime-online');
 box.addEventListener('toggle',()=>{if(box.open&&live()&&!busy&&!activity())check();});
 return {render,open,requireFiles,declares:kind=>!!recipe()?.files?.some(f=>f.kind===kind)};
})();
