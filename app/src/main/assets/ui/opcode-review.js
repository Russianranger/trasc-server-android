'use strict';
// Only the worker resolves paths and verifies sources. Selection sends logical
// names bound to the exact scan, never file paths supplied by the WebView.
window.createOpcodeReview=function({work,locked,openRuntime,state,inline}){
 let profile,report,stamp,operation='',error='';
 const selected=new Set();
 const make=(tag,text,id)=>{
  const el=document.createElement(tag);
  if(id)el.id=id;
  if(text)el.textContent=text;
  return el;
 };
 function button(id,label,fn,primary=false){
  const b=make('button',label,id);b.type='button';
  if(!primary)b.className='secondary';
  b.addEventListener('click',fn);return b;
 }
 const panel=make('details','','opcode-panel');panel.dataset.persistPanel='setup-opcodes';
 const summary=make('summary','Opcode files'),badge=make('span','','opcode-badge');summary.append(badge);
 const hint=make('p','','opcode-help'),notice=make('p','','opcode-status');notice.setAttribute('role','status');
 const scan=button('opcode-scan','Check opcodes',()=>run('opcode_scan'),true);
 const route=button('opcode-source','Review server files',()=>inline(route.dataset.target,'server'));
 const actions=make('div');actions.className='buttons';actions.append(scan,route);
 const files=make('div','','opcode-files'),backup=make('p','','opcode-backup');
 const apply=button('opcode-apply','Repair selected',()=>run('opcode_apply'),true);
 const restore=button('opcode-restore','Restore last backup',()=>run('opcode_restore'));
 const changes=make('div');changes.className='buttons';changes.append(apply,restore);
 panel.append(summary,hint,actions,notice,files,backup,changes);
 const progress={opcode_scan:'Checking opcode files',opcode_apply:'Backing up and repairing selected files',opcode_restore:'Restoring opcode backup'};
 Object.assign(operationLabels,progress);
 const labels={matching:'Matches',missing:'Missing',changed:'Different',unavailable:'Unavailable'};
 const stopped=()=>!!(state()&&!state().running&&lastClientNative&&!lastClientNative.alive&&!lastClientNative.busy&&(!lastClientNative.profile||lastClientNative.profile===profile));
 const live=()=>!!(profile&&profile===activeProfile&&lastNative?.profile===profile&&lastNative.alive&&state());
 const fingerprint=()=>{
  const s=state(),row=s?.setup?.rows?.find(r=>r.id==='opcodes');
  return JSON.stringify([profile,s?.source?.commit,s?.source_update?.deployed_revision,row?.signature,row?.checked_at,row?.state]);
 };
 function reset(message=''){
  report=null;stamp=null;selected.clear();error=message;files.replaceChildren();
 }
 function selectable(row){
  return worldFamily(profile)==='custom'&&report?.can_repair&&report.token&&row.repairable!==false&&['changed','missing'].includes(row.status);
 }
 function writeLines(parent,label,value){
  if(!value)return;
  const line=make('p',label+' ');line.append(make('code',value));parent.append(line);
 }
 function fileRow(row){
  const item=make('div');item.className='opcode-file';item.dataset.status=row.status;
  const canChoose=selectable(row);
  const title=make(canChoose?'label':'div');title.className='opcode-title';
  if(canChoose){
   const check=make('input');check.type='checkbox';check.value=row.name;
   check.addEventListener('change',()=>{
    if(check.checked)selected.add(row.name);else selected.delete(row.name);
    controls();
   });
   title.append(check);
  }
  title.append(make('strong',row.name),make('span',labels[row.status]||'Review'));item.append(title);
  writeLines(item,'Installed path',row.target);
  const receipt=row.source==='logs/matched-release.json';
  writeLines(item,receipt?'Recorded in':'Source',row.source);
  if(['changed','missing'].includes(row.status)&&(!row.source||receipt)&&row.sha256)item.append(make('p','Only a saved checksum is available. Review the matching package, then check opcodes again.'));
  else if(row.detail)item.append(make('p',row.detail));
  if(row.ignored?.length||row.sha256||row.installed_sha256){
   const more=make('details');
   more.append(make('summary',row.ignored?.length?'Ignored copies & checksums':'Checksums'));
   for(const path of row.ignored||[])writeLines(more,'Ignored',path);
   writeLines(more,'Expected SHA-256',row.sha256);
   writeLines(more,'Installed SHA-256',row.installed_sha256);item.append(more);
  }
  return item;
 }
 function paint(){
  files.replaceChildren();
  const remaining=report.files.filter(x=>x.status!=='matching'),matched=report.files.filter(x=>x.status==='matching');
  if(report.source_label)files.append(make('p',report.source_label));
  if(report.files.some(r=>r.ignored?.some(p=>/EQExtractor2/i.test(p)))){
   files.append(make('p','EQExtractor2 is a developer tool. Its copies are ignored, even when the filenames match the server files.','opcode-ignored'));
  }
  if(remaining.some(selectable))files.append(make('p','Choose the files to repair. A different file may contain your own changes. Existing copies will be backed up.'));
  for(const row of remaining)files.append(fileRow(row));
  if(matched.length){
   const list=make('details','','opcode-matches');list.append(make('summary',matched.length+' matching '+(matched.length===1?'file':'files')));
   for(const row of matched)list.append(fileRow(row));
   files.append(list);
  }
 }
 function controls(){
  const busy=locked()||!!operation;
  scan.disabled=busy||!lastNative?.installed||!profile;
  scan.textContent=lastNative?.installed&&!lastNative.alive?'Open runtime & check':'Check opcodes';
  const writable=!busy&&live()&&stopped();
  const canRepair=!!report?.files.some(selectable),canRestore=!!(worldFamily(profile)==='custom'&&report?.can_restore&&report.restore_token);
  for(const box of files.querySelectorAll('input'))box.disabled=!writable;
  apply.hidden=!canRepair;apply.disabled=!writable||!selected.size;
  apply.textContent=selected.size?'Repair selected ('+selected.size+')':'Repair selected';
  restore.hidden=!canRestore;restore.disabled=!writable;
  restore.textContent='Restore last backup'+(canRestore&&report.restore_count?' ('+report.restore_count+')':'');
  changes.hidden=!canRepair&&!canRestore;
  backup.textContent=[canRepair||canRestore?!stopped()?'Stop the server and game in Controls before changing files.':'':'',report?.restore_detail].filter(Boolean).join(' ');
  backup.hidden=!backup.textContent;
  const custom=worldFamily(profile)==='custom';
  const matched=report?.source_label?.startsWith('Installed matched release')||report?.files.some(f=>f.source==='logs/matched-release.json');
  route.dataset.target=custom?(matched?'matched-update-check':'source-git'):worldFamily(profile)==='traditional'?'assets-git':'takp-setup';
  route.textContent=custom?(matched?'Review matched package':'Review server source'):worldFamily(profile)==='traditional'?'Review server assets':'Review TAKP world files';
  route.hidden=!report||report.state==='current'||custom&&canRepair&&!report.files.some(r=>r.status==='unavailable'||r.status!=='matching'&&r.repairable===false);
  route.disabled=busy;
 }
 function render(row,legacy){
  if(profile!==activeProfile){profile=activeProfile;reset();operation='';}
  if(report&&!operation&&(!live()||stamp!==fingerprint()))reset('The world or installation changed. Check opcodes again.');
  const counts=report?.counts;
  badge.textContent=operation?'Checking…':report?.state==='review'?'Review':counts?counts.matching+' / '+report.files.length+' match':legacy?'Review':row?.state==='verified'?'Checked':'';
  hint.textContent=!lastNative?.installed?'Install the server runtime in Game services to check these files.':
   'Compare the files that translate messages between your client and server. Checking leaves files untouched.';
  const message=error||(operation?progress[operation]+'…':report?[report.message,report.detail].filter(Boolean).join(' '):
   legacy?'An older check included copies from developer tools. Check opcodes to compare the server files separately.':'');
  if(notice.textContent!==message)notice.textContent=message;
  notice.classList.toggle('error',!!error);
  controls();
 }
 async function run(op){
  if(locked()||operation||!profile||!lastNative?.installed)return;
  const world=profile,args={};
  if(op!=='opcode_scan'){
   if(!live()||!stopped()||!report||stamp!==fingerprint()||world!=='custom')return;
   const undo=op==='opcode_restore';
   if(undo?restore.disabled||restore.hidden:apply.disabled||apply.hidden)return;
   if(!undo)args.files=[...selected];
   args.token=undo?report.restore_token:report.token;
   const question=undo?'Restore the last Triptych opcode backup? This reverses the last repair, including removal of files it added.':
    'Repair these Triptych server files?\n\n'+args.files.join('\n')+'\n\nExisting copies will be backed up. Any local edits in the selected files will be replaced.';
   if(!confirm(question))return;
   args.confirm=true;
  }
  await work(async()=>{
   operation=op;error='';render();
   try{
    if(!lastNative.alive)await openRuntime();
    if(world!==activeProfile||lastNative.profile!==world||op!=='opcode_scan'&&!stopped())throw Error('The active world or game state changed. Check opcodes again.');
    const next=await job(op,args);
    if(world!==activeProfile)return;
    if(next?.profile!==world||!Array.isArray(next.files))throw Error('No file report was returned for this world. Check opcodes again.');
    reset();report=next;stamp=fingerprint();paint();
   }catch(e){
    if(world===activeProfile)reset(e.message);
   }finally{
    if(world===activeProfile){operation='';render();if(currentTab==='setup'&&panel.open)panel.scrollIntoView({block:'start'});}
   }
  });
 }
 function open(){
  panel.open=true;
  (scan.disabled?summary:scan).focus({preventScroll:true});panel.scrollIntoView({block:'start'});
 }
 return {panel,render,open};
};
