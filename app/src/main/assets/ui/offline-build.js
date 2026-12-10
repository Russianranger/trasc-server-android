'use strict';
(() => {
 const sourceJobs=new Set(['template_input_apply','import_source','source_update_apply','offline_source_prepare','offline_source_dependency','takp_setup','build','build_update','offline_verify_build','setup_matched_install','matched_release_apply']);
 let key=null,checked=false,report=null,error='',request=0,checking=false;
 Object.assign(operationLabels,{
  offline_source_prepare:'Preparing offline dependencies',offline_source_dependency:'Checking imported websocketpp',
  offline_source_export:'Exporting prepared source',offline_verify_build:'Verifying source with a clean offline build'
 });
 function say(id,text){const node=$(id);if(node.textContent!==text)node.textContent=text;}
 function bound(){
  return !!(activeProfile&&lastNative?.profile===activeProfile&&lastNative.alive&&!lastNative.installing&&
    !lastNative.session_busy&&lastState?.profile===activeProfile);
 }
 function stateKey(){
  if(!bound())return null;
  const s=lastState.source||{},jobs=(lastState.jobs||[]).filter(j=>sourceJobs.has(j.operation));
  return JSON.stringify([activeProfile,s.commit,s.ref,s.imported,s.archive_sha256,s.prepared_source?.tree_sha256,s.file,jobs.map(j=>[j.id,j.status])]);
 }
 function receiving(){
  return !!(busy||sessionAction||lastNative?.installing||lastNative?.session_busy||lastNative?.lon_input?.busy);
 }
 function working(){
  return !!(lastState?.running||!lastClientNative||lastClientNative.alive||lastClientNative.busy||
    (lastClientNative.profile&&lastClientNative.profile!==activeProfile)||lastState?.jobs?.some(j=>['queued','running'].includes(j.status)));
 }
 function refreshControls(){
  window.renderOfflineBuild();
  if(typeof syncProfileControls==='function')syncProfileControls();
  if(typeof renderSourceUpdatesControls==='function')renderSourceUpdatesControls();
 }
 function visible(){
  const panel=$('offline-build-panel');
  return panel.closest('.tab')?.classList.contains('active')&&!panel.closest('details:not([open])')&&!panel.closest('[hidden]');
 }
 async function check(){
  const current=stateKey();
  if(!current||checking||!bound())return;
  const sequence=++request,profile=activeProfile;
  checked=true;checking=true;report=null;error='';refreshControls();
  try{
   const data=await api('offline_build_status');
   if(sequence!==request||stateKey()!==current)return;
   if(data?.profile!==profile||typeof data.can_build!=='boolean')throw Error('Readiness is unavailable for this world. Check again.');
   report=data;
  }catch(e){if(sequence===request&&stateKey()===current)error=e.message;}
  finally{if(sequence===request){checking=false;refreshControls();}}
 }
 window.offlineBuildAllowed=()=>!!(report?.can_build&&key&&key===stateKey()&&!checking);
 function renderArchive(){
  const n=lastNative,archive=n?.profile===activeProfile?n.runtime_archive:null;
  const digest=$('offline-runtime-digest');
  const unavailable=receiving()||!archive||archive.busy;
  $('offline-runtime-download').hidden=!!archive?.available;
  $('offline-runtime-save').hidden=!archive?.available;
  $('offline-runtime-download').disabled=unavailable||!!archive?.available;
  $('offline-runtime-save').disabled=unavailable||!archive?.available;
  if(!archive){say('offline-runtime-status','Checking the archive for this world…');digest.hidden=true;return;}
  const saved=archive.available?'Available to save.':'Download once to save a copy.';
  const receipt=!n.installed?'':!archive.installed_sha256?' The installed runtime has no archive receipt.':
    !archive.matches_installed?' The installed runtime uses a different archive.':' Matches the installed runtime.';
  say('offline-runtime-status',(archive.version||'Pinned runtime')+' · '+bytes(archive.bytes)+' · '+saved+receipt);
  digest.textContent='SHA-256 '+archive.sha256;digest.hidden=!archive.sha256;
 }
 const statusLabels={
  no_source:'Source needed',runtime_missing:'Build tools needed',dependency_missing:'Missing build dependency',
  unverified:'Source needs qualification',invalid:'Source needs attention'
 };
 window.renderOfflineBuild=function(){
  const current=stateKey();
  if(current!==key){key=current;checked=false;report=null;error='';request++;checking=false;}
  renderArchive();
  const own=!!activeProfile&&lastNative?.profile===activeProfile;
  const actions=report?.actions||[];
  const name=own?worldRecord(activeProfile)?.name||activeProfile:'';
  const revision=report?.revision||(bound()&&lastState.source?.commit)||'';
  const short=/^[a-f0-9]{40,64}$/i.test(revision)?revision.slice(0,12):revision;
  $('offline-build-world').textContent=[name,short].filter(Boolean).join(' · ');
  $('offline-build-world').title=revision;
  const state=report?.status||'';
  const closed=own&&!lastNative.alive;
  const summary=error?'Readiness check failed':checking?'Checking build inputs…':closed?
   (lastNative.installed?'Open the server runtime to check this world.':'Install the server runtime to check this world.'):
   report?.ready?'Ready to build offline':statusLabels[state]||'Check this world’s build inputs.';
  $('offline-build-summary').dataset.state=state;
  say('offline-build-status',summary);
  const detail=error||report?.message||(current&&!checked&&working()?'Stop the server and client and finish current operations to check readiness.':'');
  const missing=(report?.missing||[]).filter(item=>typeof item==='string'&&!detail.toLowerCase().includes(item.toLowerCase()));
  const cleanBuildNote=state==='unverified'&&report?.can_build?'Success stages new binaries for manual deployment.':'';
  const text=[detail.replace(/\.$/,'')!==summary?detail:'',cleanBuildNote,missing.length?'Missing: '+missing.join(', '):''].filter(Boolean).join(' ');
  say('offline-build-detail',text);$('offline-build-detail').hidden=!text;
  const controlsBlocked=!current||receiving()||working()||checking;
  $('offline-source-replace').disabled=controlsBlocked;
  $('offline-build-check').disabled=!current||receiving()||checking||working();
  for(const [id,shown]of [
   ['offline-verify-build',state==='unverified'&&report?.can_build],
   ['offline-template-open',actions.includes('template_requirements')],
   ['offline-source-pick',actions.includes('import_websocketpp')],
   ['offline-source-prepare',actions.includes('prepare_online')],
   ['offline-source-export',report?.ready],
   ['offline-source-open',actions.includes('import_source')],
   ['offline-runtime-open',closed||actions.includes('install_runtime')]
  ]){
   const el=$(id);el.hidden=!shown;
   el.disabled=id==='offline-runtime-open'?(!own||receiving()):controlsBlocked||!shown;
  }
  $('offline-runtime-open').textContent=closed&&lastNative.installed?'Open runtime controls':'Open runtime setup';
  const help=$('offline-build-help'),dependency=actions.includes('import_websocketpp');
  help.dataset.guideTopic=dependency?'websocketpp':'offline-build';
  help.textContent=dependency?'Where do I get websocketpp?':'Offline build help';
  if(current&&!checked&&!checking&&!receiving()&&!working()&&visible())check();
 };
 // The browser sends toggle after the outer disclosure opens in guided setup.
 document.addEventListener('toggle',event=>{
  if(event.target.open&&event.target.contains($('offline-build-panel')))window.renderOfflineBuild();
 },true);
 $('offline-template-open').addEventListener('click',()=>templateSetup.open());
 $('offline-build-check').addEventListener('click',check);
 action('offline-verify-build',()=>job('offline_verify_build',{jobs:Number($('build-jobs').value)}));
 action('offline-source-prepare',()=>job('offline_source_prepare'));
 action('offline-source-pick',async()=>{
  const profile=activeProfile,file=await api('pick',{kind:'offline-dependency'});
  if(file.cancelled||profile!==activeProfile)return;
  await job('offline_source_dependency',{file:file.file});
 });
 action('offline-source-export',async()=>{
  const profile=activeProfile,file=await job('offline_source_export');
  if(profile!==activeProfile)return;
  if(!file.file)throw Error('The source export did not produce a ZIP.');
  const result=await api('export',{path:file.file});
  if(!result?.cancelled)notice('Prepared source ZIP saved.');
 });
 async function importSource(){
  const profile=activeProfile,file=await api('pick',{kind:'source'});
  if(file.cancelled||profile!==activeProfile)return;
  await job('import_source',{file:file.file});
 }
 action('offline-source-open',importSource);
 action('offline-source-replace',importSource);
 $('offline-runtime-open').addEventListener('click',()=>{
  if(lastNative?.installed&&!lastNative.alive){window.navigateToControl('runtime-open');return;}
  tab('setup');window.navigateToControl('runtime-online');
 });
 action('offline-runtime-download',async()=>{
  await api('runtime_archive_download');notice('Runtime archive downloaded and verified.');
 });
 action('offline-runtime-save',async()=>{
  const result=await api('pick',{kind:'runtime-export'});
  if(!result?.cancelled)notice('Runtime archive saved.');
 });
})();
