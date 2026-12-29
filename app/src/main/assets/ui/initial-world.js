'use strict';
// Only native owns a read-only picker URI. The worker receives a profile-bound
// staging token. No game path, password or license acceptance is saved by this page.
window.createInitialWorld=({root,work,openRuntime,installHelpers,locked,state,rememberMode,render})=>{
 const panel=document.createElement('section');
 panel.id='initial-world';
 panel.hidden=true;
 panel.innerHTML=`
  <div id="initial-primary">
   <div id="initial-input">
    <strong id="initial-client-type"></strong>
    <p id="initial-origin">Link an extracted folder to play from the card. Keep it inserted. Folder and ZIP imports make private copies.</p>
    <div class="buttons"><button id="initial-link">Link client folder · SD card</button>
     <button class="secondary" id="initial-folder">Import game folder</button>
     <button class="secondary" id="initial-zip">Import client ZIP</button></div>
   </div>
   <p id="initial-selection"></p>
   <div id="initial-login">
    <label>Local TAKP login<input id="initial-user" autocomplete="off" maxlength="19" autocapitalize="none" spellcheck="false"></label>
    <label>Password<input id="initial-password" type="password" autocomplete="new-password" maxlength="19"></label>
   </div>
   <div id="initial-dll">
    <label class="check"><input id="initial-compile" type="checkbox" checked> Compile dinput8.dll on this device</label>
    <p class="hint">The first compiler download needs your approval of Microsoft’s terms. Uncheck to use the verified matching DLL.</p>
   </div>
   <div id="initial-license" hidden>
    <strong>Microsoft build tools</strong><p id="initial-terms"></p>
    <div class="buttons"><button id="initial-license-open" class="secondary">Read Microsoft license</button>
     <button id="initial-accept">Accept terms and download</button><button id="initial-decline" class="secondary">Cancel</button></div>
   </div>
   <p id="initial-status" role="status" aria-live="polite"></p>
   <progress id="initial-progress" aria-label="World installation" hidden></progress>
   <div class="buttons"><button id="initial-build">Build Initial World</button>
    <button class="secondary" id="initial-pause" hidden>Pause after this step</button>
    <button class="secondary" id="initial-cancel" hidden>Cancel copy</button></div>
   <details><summary>What gets installed?</summary><p id="initial-ingredients"></p>
    <p>Setup tests local startup and verifies your first recovery point. Your original files stay unchanged. Keep the launcher open, charging and online during setup. You can play offline afterward.</p>
   </details>
  </div>
  <button class="secondary" id="initial-manual">Troubleshoot or set up manually</button>`;
 root.append(panel);
 const families={
  custom:['Triptych Custom','Rain of Fear II','Triptych server, December 22 database, maps, scripts, plugins, Lua, opcodes, NMS client files, dinput8.dll and generated client data.'],
  traditional:['Traditional EQEmu','Clean Rain of Fear II','EQEmu server, five-part PEQ database, maps, quests, plugins, Lua, server assets, opcodes and generated client data.'],
  takp:['TAKP','Windows TAKP 2.1 or 2.2 with eqmac.exe','TAKP server, bundled database, playerbot migrations, local login, maps, quests, matching client helpers and generated data.']
 };
 let profile=null,selection=null,manual=false,copying=false,local='',error=false,waiting=false,stop=false;
 const wait=ms=>new Promise(r=>setTimeout(r,ms));
 const tell=(text,failed=false)=>{local=text;error=failed;render();};
 const info=()=>state()?.initial||lastNative?.initial;
 function paint(mode){
  if(profile!==activeProfile){
   profile=activeProfile;manual=false;selection=null;local='';error=false;
   $('initial-user').value=$('initial-password').value='';$('initial-compile').checked=true;
  }
  const s=info(),family=families[profile];
  const visible=mode==='new'&&family&&lastNative?.profile===profile&&['empty','staged','resume','blocked'].includes(s?.state);
  panel.hidden=!visible;
  root.classList.toggle('initial-compact',!!visible&&!manual);
  if(!visible)return;
  const resume=['staged','resume'].includes(s.state),blocked=s.state==='blocked';
  const active=state()?.jobs?.find(j=>j.operation==='initial_world'&&['queued','running'].includes(j.status));
  const disabled=locked()||!!lastClientNative?.alive||!!state()?.running;
  const short=!resume&&selection&&selection.needed>lastNative.free_bytes;
  $('initial-manual').disabled=locked();
  $('initial-manual').textContent=manual?'Back to Build Initial World':'Troubleshoot or set up manually';
  $('initial-primary').hidden=manual;
  if(manual)return;
  $('setup-title').textContent=resume?'Resume setup':'Build Initial World';
  $('initial-origin').hidden=!!selection;
  $('initial-client-type').textContent=family[1];
  $('initial-ingredients').textContent=family[2];
  $('initial-input').hidden=resume||blocked;
  $('initial-dll').hidden=profile!=='custom'||blocked;
  $('initial-login').hidden=profile!=='takp'||s.account===true||blocked;
  if(s.state==='resume'&&typeof s.compile==='boolean'&&s.phase!=='compiler')$('initial-compile').checked=s.compile;
  $('initial-compile').disabled=disabled||(s.state==='resume'&&s.phase!=='compiler');
  $('initial-link').hidden=lastNative.client_storage?.supported===false;
  for(const id of ['link','folder','zip','user','password'])$('initial-'+id).disabled=disabled;
  $('initial-selection').textContent=resume?'Client staged. Continue from the last saved step.':selection?
    (selection.linked?'Linked folder · '+bytes(selection.external)+' on card · ':'Private copy · ')+selection.name+' · '+selection.files.toLocaleString()+' files · '+bytes(selection.bytes)+'. Internal space including backup · '+bytes(selection.needed)+' needed, '+bytes(lastNative.free_bytes)+' free.':
    blocked?'Setup needs review.':'Internal storage available · '+bytes(lastNative.free_bytes);
  $('initial-selection').classList.toggle('error',!!short);
  $('initial-status').classList.toggle('error',error||blocked);
  $('initial-status').textContent=active?.progress?.message||local||s.message||
   (short?'Free some internal storage before continuing.':'');
  $('initial-build').disabled=disabled||!!short||blocked||(!resume&&!selection);
  $('initial-build').textContent=waiting?'Preparing world…':resume?'Resume build':'Build Initial World';
  $('initial-pause').hidden=!active||stop||s.phase==='backup';
  $('initial-cancel').hidden=!copying;
  $('initial-progress').hidden=!(waiting||active)||!$('initial-license').hidden;
  if(!copying)$('initial-progress').removeAttribute('value');
 }
 function task(action){
  work(async()=>{
   const original=profile;
   const check=()=>{if(original!==activeProfile)throw Error('The selected world changed. Reopen Setup.');};
   try{await action(check);}catch(e){
    if(info()?.state==='empty'&&copying)selection=null;
    tell(e.message,true);throw e;
   }
   finally{waiting=false;stop=false;}
  });
 }
 $('initial-manual').onclick=()=>{manual=!manual;render();};
 for(const kind of ['link','folder','zip'])$('initial-'+kind).onclick=()=>task(async check=>{
  if(kind==='link'&&!lastNative.client_storage?.access&&!confirm('Linking uses Android’s All files access. TRASC reads assets from your chosen game folder and keeps changes private. Allow access in Settings, then select the folder containing eqgame.exe. You can also import a private copy without this permission.'))return;
  tell('Checking client files and required space…');
  const picked=await api('pick',{kind:'initial-'+kind});
  check();
  if(picked.cancelled){tell('Selection cancelled.');return;}
  if(!picked.token||picked.profile!==profile)throw Error('Select the client for this profile again.');
  selection=picked;tell('');$('initial-build').scrollIntoView({block:'nearest'});
 });
 $('initial-pause').onclick=async()=>{
  try{stop=true;tell((await api('initial_pause')).message);}
  catch(e){stop=false;tell(e.message,true);}
 };
 $('initial-cancel').onclick=()=>api('initial_copy_cancel').catch(e=>tell(e.message,true));
 async function copy(){
  copying=true;window.worldStorageBusy=true;
  tell(selection.linked?'Checking card files and copying private settings…':'Copying the game to internal storage…');
  const meter=$('initial-progress');meter.max=selection.bytes;meter.value=0;
  const timer=setInterval(async()=>{
   try{const p=await api('initial_copy_state',{},3000);
    if(copying&&p.profile===profile){meter.value=p.copied;tell((selection?.linked?'Verifying game folder · ':'Copying game files · ')+bytes(p.copied)+' of '+bytes(p.bytes));}
   }catch{/* The final copy response is authoritative. */}
  },1100);
  try{return await api('initial_copy',{token:selection.token,confirmed:true});}
  finally{clearInterval(timer);copying=false;window.worldStorageBusy=false;}
 }
 async function approveTools(check){
  const current=await api('client_dll_status');
  if(current.compiler&&current.sdk)return true;
  tell('Checking the Microsoft toolchain download…');
  const details=await api('client_dll_download_info');
  if(!details.token||!details.license_url)throw Error('Microsoft license details unavailable. Try again later.');
  $('initial-terms').textContent=details.toolset+' · '+details.sdk+' · '+bytes(details.download_bytes)+' download. '+bytes(details.required_free_bytes)+' temporary space required.';
  $('initial-license-open').onclick=()=>api('client_dll_license',{url:details.license_url}).catch(e=>tell(e.message,true));
  $('initial-license').hidden=false;tell('Review the license to continue.');$('initial-license').scrollIntoView({block:'nearest'});
  const approved=await new Promise(resolve=>{
   $('initial-accept').onclick=()=>resolve(true);$('initial-decline').onclick=()=>resolve(false);
  });
  $('initial-license').hidden=true;
  for(const id of ['license-open','accept','decline'])$('initial-'+id).onclick=null;
  check();
  if(!approved){tell('Compiler download cancelled.');return false;}
  tell('Installing the Microsoft x86 compiler and Windows SDK…');
  await job('client_dll_download',{accepted:true,token:details.token});
  return true;
 }
 async function compile(check){
  tell('Compiling dinput8.dll in the separate Wine environment…');
  await api('controller_capture',{active:false});
  check();
  const launch=await api('client_start',{mode:'compiler',renderer:'software',resolution:'800x600',audio:false,runtime_mode:'compatibility'});
  if(launch?.cancelled)throw Error('Compiler stopped. Resume to retry.');
  for(;;){
   await wait(1600);check();
   const c=await clientRuntimeState();
   if(!c)throw Error('Check the compiler status and resume setup.');
   if(!c.alive&&!c.busy)break;
  }
  if((await api('client_dll_status')).freshness?.staged?.state!=='current')
   throw Error('dinput8.dll failed verification. Inspect client-compiler.log in Logs, then resume.');
 }
 $('initial-build').onclick=()=>task(async check=>{
  waiting=true;stop=false;
  const wantsDll=profile==='custom'&&$('initial-compile').checked;
  const login=$('initial-user').value,password=$('initial-password').value;
  const checkLogin=()=>{
   if(!/^[A-Za-z0-9_]{1,19}$/.test(login)||!/^[!-~]{1,19}$/.test(password))
    throw Error('Enter a local TAKP name using letters, numbers or underscores and a password without spaces. Use 1–19 ASCII characters each.');
  };
  if(profile==='takp'&&!info().account&&(lastNative.alive||info().state!=='resume'))checkLogin();
  tell('Preparing the server runtime…');await openRuntime(true);check();
  let current=state().initial;
  if(!['empty','staged','resume'].includes(current?.state))
   throw Error('This profile already contains files. Use existing files in Setup.');
  const args={confirmed:true,compile:wantsDll,token:current.token};
  if(profile==='takp'&&!current.account){
   checkLogin();args.username=login;args.password=password;$('initial-password').value='';
  }
  if(current.state==='empty'&&(!selection||selection.profile!==profile))throw Error('Choose a client folder or ZIP first.');
  if(wantsDll&&['empty','staged'].includes(current.state)&&!await approveTools(check))return;
  check();
  if(current.state==='empty'){
   const receipt=await copy();check();args.token=receipt.token;selection=null;
   lastState=await api('state');check();
  }
  tell('Installing the client runtime and DirectX helpers…');
  await installHelpers();check();
  tell(lastNative?.client_storage?.linked||lastNative?.client_storage?.staged?'Verifying the selected SD assets…':'Preparing the client and server source…');
  let result=await job('initial_world',args);
  if(result.state==='compiler'){
   if(!await approveTools(check))return;
   check();await compile(check);check();
   tell('Building and verifying the world…');
   result=await job('initial_world',args);
  }
  if(result.state==='complete'){
   rememberMode('existing');notice(result.message);$('setup-guide').scrollIntoView({block:'start'});
  }else tell(result.message||'Resume setup to continue.');
 });
 Object.assign(operationLabels,{initial_world:'Building initial world'});
 return {render:paint};
};
