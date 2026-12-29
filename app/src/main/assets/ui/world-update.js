'use strict';
// The WebView is a client of the durable worker. Reopening it never resubmits a job.
(()=>{
 const root=$('build'), card=document.createElement('article');
 card.className='card';card.id='world-update';card.hidden=true;
 card.innerHTML=`<div class="section-title"><h3>Update world</h3><small id="world-rev"></small></div>
 <p id="world-result" role="status" aria-live="polite"></p>
 <div class="buttons"><button id="world-go">Update world</button><button id="world-storage-link" class="secondary">Manage storage</button><button class="secondary" hidden id="world-open">View last update and backups</button><button class="secondary" hidden id="world-undo">Restore previous world</button></div>
 <small id="world-backup"></small>
 <details id="world-report" hidden><summary>Update details</summary><div id="world-report-body"></div></details>`;
 const tools=document.createElement('details');tools.className='navigation-tools';tools.id='world-tools';
 tools.innerHTML='<summary>Troubleshooting · individual update tools</summary><div class="navigation-tools-body"></div>';
 root.prepend(card);
 const labels={custom:'Triptych',traditional:'Traditional EQEmu',takp:'TAKP'};
 let last='',visible=false;
 function details(report){
  const key=JSON.stringify(report);if(last===key)return;last=key;
  const body=$('world-report-body');body.replaceChildren();
  const line=(parent,t)=>{const p=document.createElement('p');p.className='hint';p.textContent=t;parent.append(p);};
  const group=(name,labels)=>{
   if(!labels.length)return;
   const d=document.createElement('details'),s=document.createElement('summary');
   s.textContent=name+' · '+labels.length;d.append(s);body.append(d);labels.forEach(t=>line(d,t));
  };
  $('world-report').hidden=!report.time&&!report.active;
  if(report.time)line(body,new Date(report.time*1000).toLocaleString());
  if(report.evidence_time)line(body,'Last successful update · '+new Date(report.evidence_time*1000).toLocaleString());
  if(report.active)line(body,'Installed revision · '+report.active.slice(0,12));
  if(report.build)line(body,'Server · '+report.build+' · '+report.startup);
  if(report.features)line(body,'Offline bots · '+report.features.bots+' · Inventory Move · '+report.features.move);
  if(report.quest_commit)line(body,'Quest revision · '+report.quest_commit.slice(0,12));
  if(report.schema)group('Database verification',Object.entries(report.schema).map(([k,v])=>k.replaceAll('_',' ')+' · '+v));
  if(report.opcodes)line(body,'Server opcode and patch files · '+report.opcodes+' checked');
  if(report.server_only)line(body,'No local client was installed. Client files were skipped.');
  if(report.nms?.length){
   const preserved=report.nms.filter(v=>['locked','local edit'].includes(v.state)).length;
   line(body,'NMS client files · '+(report.nms.length-preserved)+' of '+report.nms.length+' match the target'+(preserved?' · '+preserved+' preserved':''));
  }
  if(report.preservation)line(body,report.preservation);
  if(report.merchant_cache)line(body,'Temporary merchant stock · '+report.merchant_cache);
  if(report.dll)line(body,'Client DLL · '+report.dll);
  if(report.exported)line(body,'Generated client data · '+report.exported+' copies verified');
  for(const [k,table] of Object.entries(report.counts||{}))
   line(body,k.replaceAll('_',' ')+' · '+Object.entries(table).map(([s,n])=>n+' '+s).join(' · '));
  if(report.removed)line(body,report.removed+' obsolete scripts retired');
  if(report.bots?.setup)line(body,'Bot tables · '+report.bots.setup);
  if(report.migration){
   line(body,'Server checked '+report.migration.checked+' repairs · '+report.migration.exceptions+' with exceptions');
   group('Database schema',Object.entries(report.migration.schema||{}).map(([name,result])=>name+' · '+result));
  }
  const petChecks=Object.entries(report.sql||{}).filter(([f])=>f.endsWith('_pet_definitions.sql'));
  for(const [f,v] of petChecks)line(body,(f.includes('_swarm_')?'Temporary pets and AA ranks':'Summoned pets and warders')+' · '+(v.result||'unverified'));
  group('Database repairs',Object.entries(report.sql||{}).map(([f,v])=>f+' · '+(v.included?'included · ':'')+(v.result||'unverified')+(v.changed_rows>0?' · '+v.changed_rows+' rows changed':'')+(v.exceptions?' · '+v.exceptions+' exceptions':'')));
  group('Bot migrations',Object.entries(report.bots||{}).map(([k,v])=>k+' · '+(Array.isArray(v)?v.join(', ')||'none':v)));
  group('NMS client files',(report.nms||[]).map(v=>v.file+' · '+v.state));
  group('Preserved local files',(report.preserved||[]));
 }
 function render(){
  const n=lastNative,s=lastState?.profile===activeProfile?lastState:null,data=s?.world_update;
  const show=!!labels[activeProfile]&&n?.profile===activeProfile&&n?.installed&&(!n.alive||!!data);
  if(visible!==!!show){
   visible=!!show;card.hidden=!visible;
   // Setup temporarily borrows cards and leaves comment anchors. Move
   // those anchors with the panel so switching tabs restores every card.
   const body=tools.lastElementChild;
   if(visible){
    tools.open=false;
    body.append(...[...root.childNodes].filter(node=>node!==card));
    root.append(tools);
   }else{
    tools.replaceWith(...body.childNodes);
    last='';
   }
  }
  if(!show)return;
  const job=s?.jobs?.find(j=>['queued','running'].includes(j.status)),r=data?.report||{};
  const waiting=!!(busy||sessionAction||n.session_busy||n.installing||job||lastClientNative?.alive||lastClientNative?.busy||data?.pending);
  $('world-go').disabled=waiting;
  $('world-open').hidden=!!n.alive;
  $('world-open').disabled=waiting;
  $('world-undo').hidden=!data?.previous;
  $('world-undo').disabled=waiting;
  const upgrade=data?.installed&&data.installed!==data.target;
  $('world-rev').textContent=upgrade?data.installed.slice(0,8)+' → '+data.target.slice(0,8):data?.target?labels[activeProfile]+' · '+data.target.slice(0,8):labels[activeProfile];
  $('world-result').textContent=job?.progress?.message||(
    data?.pending&&!job?data.message||'Restart the runtime to complete recovery.':
    lastClientNative?.alive?'Exit the game to update this world.':
    s?.running?'Updating will save zones and stop the server. Exit any connected games first.':
    !n.alive?'Open the runtime automatically, back up this world and update the server, database and client.':
    activeProfile==='custom'&&upgrade&&['current','verified','review'].includes(r.status)?'Triptych update available for pets, bots, quests and zone saves. Play offline now or update when connected. Allow about 1 GB for the download and time for a server build.':
    r.message||'Back up and update the server, database, scripts and client together.');
  $('world-backup').textContent=data?.previous?'Recovery point · '+new Date(data.created*1000).toLocaleString():'A verified backup is required before any files are replaced.';
  details(r);
 }
 async function run(restore){
  const selected=activeProfile;
  if(!labels[selected]||lastNative?.profile!==selected)throw Error('Choose the active built-in world.');
  if(!lastNative.alive)await api('runtime_start');
  const s=await api('state');
  if(activeProfile!==selected||s.profile!==selected||!s.world_update||s.world_update.pending)throw Error('World changed or recovery is pending. Reopen Updates.');
  const args={__profile:selected};
  if(restore){
   const id=s.world_update.previous;
   if(!id||id!==lastState?.world_update?.previous)throw Error('The recovery point changed. Refresh and try again.');
   if(!confirm('Restore '+labels[selected]+' saved '+new Date(s.world_update.created*1000).toLocaleString()+'? Your current progress will be backed up separately before restoring.'))return;
   Object.assign(args,{checkpoint:id,confirmed:true});
  }
  if(!restore&&selected==='custom')args.native_dinput8=$('client-native-dll')?.checked!==false;
  if(lastNative?.client_storage?.linked)notice('Checking the SD assets against the saved file list. Keep the card inserted…');
  await job(restore?'world_restore':'world_update',args);
 }
 Object.assign(operationLabels,{world_update:'Updating world',world_restore:'Restoring previous world'});
 action('world-open',async()=>{if(!lastNative.alive)await api('runtime_start');await poll();});
 action('world-go',()=>run(false));action('world-undo',()=>run(true));
 $('world-storage-link').addEventListener('click',()=>{tab('files');const panel=$('world-storage');if(panel?.dataset.controllerCardCollapsed==='true')panel.querySelector('h3').click();panel?.scrollIntoView({block:'start'});});
 window.renderWorldUpdate=render;render();
})();
