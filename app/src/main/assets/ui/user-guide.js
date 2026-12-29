'use strict';
// Shipped with the launcher so that every link works with the server closed or offline.
(()=>{
 const topics={
  'first-setup':{
   title:'Choose a setup path',group:'World setup',keywords:'first visit new setup existing files verify interrupted restore Build Initial World SD card folder ZIP dinput8',
   steps:['Choose your world on Play. For another copy of a world, open Worlds → Add world, enter a name, and choose its server template and client.',
    'In Manage → Setup, choose New setup for a fresh installation. Choose Use existing files for a world already on this device, or Restore a backup for a complete TRASC session ZIP.',
    'Choose Link client folder to play from an extracted SD card folder containing eqgame.exe. Import game folder and Import client ZIP make independent internal copies.',
    'For TAKP, enter a local name and password. For Triptych, choose whether to compile dinput8.dll or use the matching package. Review Microsoft’s terms if you download the compiler.',
    'Tap Build Initial World. Keep the device online, charging and the launcher open until startup and the first backup are verified. For manual imports and named worlds, review the proposed setup tasks. For installed worlds, use Verify this world.'],
   success:'Play shows the verified world or points to a specific unfinished check.',
   trouble:'If interrupted, tap Resume build. Reselect the source if copying was interrupted. For manual setup, open Use existing files and Review & resume.'
  },
  'sd-client':{
   title:'Move a modified client to the SD card',group:'World setup',keywords:'external storage client assets export transfer link relink SD backup',
   steps:['Close the game. In Updates & builds → Manage storage, select Export internal client. Allow All files access and choose a destination on your card.',
    'TRASC creates a new verified game folder. Accept Use this folder to switch this world. Your characters and server remain internal. You can also link an existing folder with matching assets.',
    'Play offline, log in and change zones. Exit the game before choosing Reclaim internal copies. Before that step you can switch back even without the card.',
    'Keep the card inserted while playing and updating. Each world keeps its own settings, patches and generated data. A clean RoF2 folder can serve both RoF2 worlds. Use a separate folder for TAKP.',
    'Keep a separate copy of the external folder with your profile backup. For a self-contained client snapshot, export the complete client. Exports can contain account names, logs and screenshots.'],
   success:'Game assets are read from the card. Updates and Clear profile leave the external game folder untouched.',
   trouble:'Insert the original card or choose Relink client folder. After a failed export delete only the matching .partial folder. After an interrupted switch, choose Return to internal storage and retry.'
  },
  'world-template':{
   title:'Prepare a world from a template',group:'World setup',keywords:'requirements template named world checksum SHA-256 client build database maps quests dependency ZIP maintainer',
   steps:['Open Worlds → Add world → Import template file. Review the server source, client and Template requirements. Pick a name and create your world.',
    'In Manage → Setup, open Template requirements. After opening the server runtime, choose a local file or download the maintainer’s copy. TRASC checks its SHA-256. Review & apply installs the verified file in this world. A replacement requires a separate confirmation.',
    'For a build dependency, first import the server source. Apply the dependency, then check Offline build in Manage → Updates & builds. For client builds, import your own game files and use Check files to compare the executable.',
    'To share your own setup, add file or client build entries under Template requirements in the creation form. Read file checksum fills in a digest from your device. Export the template from the world switcher.'],
   success:'Applied marks a file installed in this world. A client build match means its executable matches one listed by the maintainer. Play also requires a supported client runtime and server.',
   trouble:'For a checksum mismatch, choose the exact release named by the maintainer. Open File details to see the expected filename, SHA-256, download URL and any dependency destination.'
  },
  'runtime-archive':{
   title:'Save or import a server runtime',group:'World setup',keywords:'runtime archive download offline tar.gz checksum sha256 template compiler services',
   steps:['In Manage → Setup, open the server runtime tools for the selected world. Open Offline runtime archive.',
    'If Download runtime archive is offered, use it once while online. Choose Save runtime archive and select an SD card destination. Saving the release installer leaves the running installation in place.',
    'On the receiving device, select the world with the matching server template and choose Import runtime archive. Select the saved .tar.gz in the Android file picker.'],
   success:'After saving, the .tar.gz is on your SD card. After a fresh import, the launcher reports the runtime installed for the selected world.',
   trouble:'Worlds installed before this release may show “no archive receipt.” The saved file is the pinned release installer. Use a complete session backup to preserve the exact runtime already installed on that device. If archive verification fails, check the world template and choose another copy of the pinned archive.'
  },
  'source-archive':{
   title:'Prepare and transfer server source',group:'World setup',keywords:'import source zip github repository branch commit export prepared source revision dependency fork TAKP',
   steps:['Choose the world first. For Triptych or Traditional, open Manage → Setup → Import server. Import from GitHub uses the chosen repository and revision. TAKP uses the source supplied by its world setup.',
    'In Manage → Updates & builds, open Offline build and choose Check readiness. Resolve each missing dependency for the displayed source revision.',
    'Choose Export prepared source and save the ZIP. On the receiving installation, open that world’s server runtime. In Manage → Updates & builds → Offline build, choose Import source ZIP and check readiness again.'],
   success:'The receiving world shows the expected revision and its build inputs pass verification. A prepared source ZIP carries source code and dependencies. To move an installed world with its characters, database and client, use a session backup.',
   trouble:'For an unverified fork with local inputs, choose Verify with clean build. This stages binaries from a separate empty cache. If a dependency is missing, supply it and repeat the check.'
  },
  'offline-build':{
   title:'Build with the network disconnected',group:'Build and deploy',keywords:'build offline airplane mode ready readiness incremental downloads switcher profile',
   steps:['In Manage → Updates & builds, open Offline build. Confirm the world and source revision, then select Check readiness.',
    'If a requirement is missing, use the action beside it to supply it. For a supported fork with local files and no build record, Verify with clean build compiles from an empty cache. Success qualifies the revision and stages it for deployment.',
    'When Ready to build offline appears, disconnect from the network. Use Build imported source for the installed revision, or Build updated source after a reviewed update. If a clean verification already staged this revision, you can proceed to deployment.'],
   success:'The build finishes and stages binaries for this world. Deployment is a separate action.',
   trouble:'If readiness changes after a source update, check the new revision. For a compiler failure, open Settings → Logs → Build logs.'
  },
  websocketpp:{
   title:'Supply the Traditional websocketpp dependency',group:'Build and deploy',keywords:'websocketpp missing headers pinned hash dependency checksum Traditional tar.gz',
   steps:['In Manage → Updates & builds, open Offline build for the Traditional world and check its source revision.',
    'While online, choose Prepare dependencies online. To supply it offline, download the pinned archive below on another device, copy it to the Thor, then choose Import websocketpp and select the archive itself.',
    'Choose Check readiness. To use the prepared source on another installation, choose Export prepared source.'],
   download:'https://codeload.github.com/zaphoyd/websocketpp/tar.gz/b9aeec6eaf3d5610503439b4fae3581d9aff08e8',
   success:'The websocketpp requirement passes. Ready to build offline appears when all the other requirements also pass.',
   trouble:'A checksum mismatch means the file differs from the required revision. Download the exact revision listed here and import it again, or use Prepare dependencies online.'
  },
  'update-world':{
   title:'Build or update an existing world',group:'Build and deploy',keywords:'first build imported source incremental update existing world inventory move swap bags second screen compile one tap EQEmu TAKP Triptych',
   steps:['Select your installed Triptych Custom, Traditional EQEmu or TAKP world and exit the game. Open Manage → Updates & builds and tap Update world. Stay connected for any missing files.',
    'The launcher checks the supported revision and verifies a recovery point before replacing live data. Open Update details to see the database checks, files updated and local edits kept.',
    'To go back, choose Restore previous world. The launcher saves your newer progress in a separate recovery point before restoring the selected one.'],
   success:'Look for the verified update or up-to-date message. Check preserved files if a review is suggested. You can play the installed world offline.',
   trouble:'If space is low, open Manage storage. If the launcher was interrupted, reopen the runtime to finish recovery. For individual checks, rebuilding imported source or deploying a staged build, expand Troubleshooting · individual update tools.'
  },
  'clear-profile':{
   title:'Delete backups or clear one profile',group:'Backups and recovery',keywords:'world storage reclaim free space prune remove reset data start over wipe',
   steps:['Select the world and exit the game. Open Manage → Backups & files → World storage.',
    'To free space and keep playing, scan storage and review only the copies you want to delete. The current restore point is protected during ordinary cleanup.',
    'To start over, first save a Single Profile Backup outside the app if you want a way back. Open Clear profile data → Review profile data. Check the world name and size, then type CLEAR and choose Clear profile permanently.'],
   success:'The cleared profile remains in the switcher, ready for setup. Its characters, bots, settings, client, server, downloads and internal backups are gone. Other worlds and exported backups outside this profile are kept.',
   trouble:'Cancel until you are sure. After a clear, Restore previous world is unavailable for that profile. Use Restore a backup with an external ZIP to recover it.'
  },
  deploy:{
   title:'Deploy a successful build',group:'Build and deploy',keywords:'deploy staged binaries zone rollback previous build start failed inventory',
   steps:['Wait for the build to finish. Confirm the staged revision under Manage → Updates & builds.',
    'Stop the game client and server for this world. Choose Deploy successful build after Build imported source, or Deploy updated binaries after Build updated source.',
    'Start the server, then open Play. For second-screen movement, open Inventory → Bags → Move and tap the source and destination slots.'],
   success:'The selected build is deployed and the server starts with your existing world and characters.',
   trouble:'If startup fails, open Settings → Logs → Server logs. To return to the previous binaries, stop the server and use Restore previous binaries when available.'
  },
  backup:{
   title:'Choose a backup for your world',group:'Backups and recovery',keywords:'backup world all single profile save sd card database characters complete session',
   steps:['Stop the client. Use Single Profile Backup under the server’s session backup tools for the selected world, or Manage → Backups & files → All Profile Backup for several worlds.',
    'Choose a destination with enough space for the ZIP. Both backups stream straight to it, with progress and Cancel in the activity panel. For a large session, use storage that accepts files over 4 GB.',
    'Wait for the backup to finish before moving the ZIP. Keep the archive private because it can contain accounts, characters and settings.'],
   success:'The launcher reports a completed export and the ZIP is present at the saved destination.',
   trouble:'If the destination fills up, choose another location and export again. To make backups smaller, remove old compiler caches under Manage → Backups & files → Free up storage. A world template shares setup choices. A complete session backup transfers installed files and characters.'
  },
  restore:{
   title:'Restore a complete session',group:'Backups and recovery',keywords:'restore named slot all profiles matching single backup replace save declined conflict',
   steps:['Open Manage → Setup → Restore a backup and stop the client. Select the matching single-profile or all-profile ZIP option.',
    'Choose the session archive in the Android file picker. Review each listed world and any data that will be replaced. Replacing a world can discard newer character progress.',
    'Confirm only the intended restore and wait for validation. Open the restored world, choose Use existing files and verify it before launching.'],
   success:'The restored world appears under its saved name and verification finds its installed files.',
   trouble:'If the identities conflict, compare the name, backup type and occupied profile before continuing. A database seed belongs in New setup. Use a complete session ZIP for this restore.'
  },
  'build-logs':{
   title:'Find the cause of a failed build',group:'Troubleshooting',keywords:'logs compiler cmake ninja failed error configure killed build server-build.log export log bundle',
   steps:['Keep the same world selected. Open Settings → Logs, expand Browse logs, select Build logs and choose server-build.log when available.',
    'Find the first failing command or compiler error. Missing-file messages usually name the dependency. If a compiler process was killed, retry with fewer Parallel compiler jobs when memory is limited.',
    'For support, choose Export log bundle after the failure and record the world name, source revision and action that failed.'],
   success:'You have the error from the failed operation and the matching world’s log.',
   trouble:'If Build logs is empty, choose Launcher logs for runtime or import errors. After a successful deployment, use Server logs to investigate startup.'
  },
  'verify-world':{
   title:'Resolve a failed world check',group:'Troubleshooting',keywords:'attention verification maps opcodes opcode duplicate patch_SoD.conf scripts connection client login database bots',
   steps:['In Manage → Setup, choose Use existing files and verify the world. Open the check that needs attention and read its recorded result.',
    'Use the action beside that check. For a duplicate patch or opcode warning, open Opcodes and choose Check opcodes. Review the source and installed paths before any repair.',
    'For maps, client data, or a connection warning, open the matching review action for that world. Run verification again after changes.'],
   success:'The check shows a new result and timestamp. When required checks pass, return to Play.',
   trouble:'Use View related log on the check when available. In Settings → Logs, Server logs covers world startup and Client logs covers game launch.'
  }
 };
 const dialog=document.getElementById('user-guide');
 if(!dialog)return;
 const get=id=>document.getElementById('user-guide-'+id);
 const search=get('search'),results=get('results'),reading=get('reading');
 const entryText=Object.entries(topics).map(([id,t])=>[id,[t.title,t.keywords,...t.steps,t.trouble].join(' ').toLowerCase()]);
 let origin=null;
 function node(tag,text){
  const el=document.createElement(tag);
  if(text)el.textContent=text;
  return el;
 }
 function topicLink(id,text){
  const button=node('button',text);
  button.type='button';button.className='guide-link';button.dataset.guideTopic=id;
  button.setAttribute('aria-haspopup','dialog');
  return button;
 }
 function showIndex(){
  get('index').hidden=false;get('topic').hidden=true;
  const tokens=search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matches=entryText.filter(([,text])=>tokens.every(token=>text.includes(token)));
  results.replaceChildren();
  let group=null,list;
  for(const [id] of matches){
   const t=topics[id];
   if(t.group!==group){
    group=t.group;results.append(node('h3',group));
    list=node('ul');results.append(list);
   }
   const li=node('li');li.append(topicLink(id,t.title));list.append(li);
  }
  get('empty').hidden=matches.length>0;
 }
 function showTopic(id){
  const t=topics[id];
  get('index').hidden=true;get('topic').hidden=false;get('heading').textContent=t.title;
  const list=node('ol');
  for(const step of t.steps)list.append(node('li',step));
  const body=get('body');
  body.replaceChildren(list);
  if(t.download){
   const label=node('label','Pinned archive URL');label.htmlFor='guide-archive-url';
   const url=node('input');url.id=label.htmlFor;url.type='text';url.readOnly=true;url.value=t.download;
   url.addEventListener('focus',()=>url.select());
   body.append(label,url);
  }
  body.append(node('h4','How to check'),node('p',t.success),node('h4','If you get stuck'),node('p',t.trouble));
  reading.scrollTop=0;
 }
 function open(id,trigger){
  if(id!=='index'&&!Object.hasOwn(topics,id))return;
  const opening=!dialog.open;
  if(opening){
   origin={element:trigger||document.activeElement,id:trigger?.id,x:window.scrollX,y:window.scrollY};
   search.value='';
  }
  if(id==='index')showIndex();else showTopic(id);
  if(opening)dialog.showModal();
  if(id==='index')get('close').focus({preventScroll:true});else reading.focus({preventScroll:true});
 }
 window.openUserGuide=open;
 window.closeUserGuide=()=>{
  if(!dialog.open)return false;
  dialog.close();
  return true;
 };
 dialog.addEventListener('close',()=>{
  if(!origin||dialog.open)return;
  const {element,id,x,y}=origin;origin=null;
  // Setup checks can complete and redraw their row while the user is reading.
  const target=element?.isConnected&&element.getClientRects().length?element:document.getElementById(id)||get('open');
  target?.focus({preventScroll:true});
  window.scrollTo(x,y);
 });
 get('close').addEventListener('click',()=>dialog.close());
 get('contents').addEventListener('click',()=>{showIndex();search.focus({preventScroll:true});});
 search.addEventListener('input',showIndex);
 document.addEventListener('click',event=>{
  const link=event.target.closest('[data-guide-topic]');
  if(link){event.preventDefault();open(link.dataset.guideTopic,link);}
 });
 function issueTopic(message,id){
  if(/websocketpp/i.test(message))return ['websocketpp','Where do I get websocketpp?'];
  if(/^runtime-/.test(id)||/runtime archive|runtime checksum/i.test(message))return ['runtime-archive','How do I check the runtime archive?'];
  if(/^session-import/.test(id))return ['restore','How do I restore my world?'];
  if(/^session-export/.test(id))return ['backup','Which backup should I choose?'];
  if(/offline|dependencies not prepared/i.test(message)&&/build|source|dependency/i.test(message))return ['offline-build','How do I prepare an offline build?'];
  if(/^(build-server|source-update-(build|fresh))$/.test(id)||/compiler|cmake|ninja|server-build\.log/i.test(message))return ['build-logs','Where do I find the build log?'];
  if(/^(deploy-build|source-update-deploy)$/.test(id))return ['deploy','How do I check deployment?'];
  if(/^(source-update-|world-go|world-undo)/.test(id))return ['update-world','How do I update this world?'];
  if(/^source-(git|zip)$/.test(id))return ['source-archive','How do I prepare the source?'];
  return null;
 }
 window.addGuideIssueLink=(parent,message,id)=>{
  const link=issueTopic(message,id||'');
  if(link)parent.append(' ',topicLink(...link));
 };
 window.makeGuideLink=topicLink;
})();
