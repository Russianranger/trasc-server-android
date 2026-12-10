'use strict';
const templateEditor = (() => {
 const kinds = {dependency:'Build dependency',database:'Database',quests:'Quests',maps:'Maps',assets:'Server assets'};
 const permitted = {custom:['dependency','database','quests','maps'],traditional:Object.keys(kinds),takp:['quests','maps']};
 const namePattern = /^[a-z0-9][a-z0-9._ -]{0,159}$/i;
 const partPattern = /^[a-z0-9][a-z0-9_.-]{0,79}$/i;
 const digestPattern = /^[a-f0-9]{64}$/;
 const text = (tag, value) => Object.assign(document.createElement(tag), {textContent:value});
 function checked(requirements, family) {
  if(!requirements || typeof requirements !== 'object' || Array.isArray(requirements))
   throw Error('Choose a version 2 template with file or client build declarations.');
  const {files=[],client_builds=[]}=requirements;
  if(!Array.isArray(files)||!Array.isArray(client_builds)||files.length>32||client_builds.length>16)
   throw Error('A template can list up to 32 files and 16 client builds.');
  const ids=new Set(),singleKinds=new Set(),digests=new Set(),targets=[];
  function common(row){
   if(!row||typeof row.label!=='string'||!row.label.trim()||[...row.label].length>80||/[\u0000-\u001f\u007f]/.test(row.label))
    throw Error('Give each file and client build a label of 1 to 80 characters.');
   if(typeof row.sha256!=='string'||!digestPattern.test(row.sha256))throw Error('Enter the 64-character SHA-256 for '+row.label+'.');
  }
  for(const f of files){
   common(f);
   if(!permitted[family]?.includes(f.kind))throw Error('Choose a file type supported by the selected server template.');
   if(typeof f.id!=='string'||!/^[a-z][a-z0-9_-]{0,47}$/.test(f.id)||ids.has(f.id))throw Error('Give each file a unique lowercase ID starting with a letter.');
   ids.add(f.id);
   if(f.kind!=='dependency'&&singleKinds.has(f.kind))throw Error('Choose one '+kinds[f.kind].toLowerCase()+' file for this template.');
   singleKinds.add(f.kind);
   if(typeof f.filename!=='string'||!namePattern.test(f.filename))throw Error('Enter a filename without folders for '+f.label+'.');
   if(f.kind==='database'&&!/\.(?:sql(?:\.gz)?|zip)$/i.test(f.filename))throw Error('Choose SQL, SQL.GZ or ZIP for the database.');
   if(!['database','dependency'].includes(f.kind)&&!/[.](zip|tar|tar[.](?:gz|bz2|xz)|tgz|tbz2|txz)$/i.test(f.filename))
    throw Error('Choose a ZIP or TAR content archive for '+f.label+'.');
   if(f.url){
    let address;try{address=new URL(f.url);}catch{}
    if(!address||address.protocol!=='https:'||address.username||address.password||address.hash||f.url.length>2048)
     throw Error('Use a public HTTPS download URL without credentials or a fragment.');
   }
   if(f.kind==='dependency'){
    const path=String(f.target||'').split('/');
    if(!/\.zip$/i.test(f.filename)||path.length<2||!['libs','submodules'].includes(path[0])||path.some(part=>!partPattern.test(part))||
      (f.stripRoot&&!partPattern.test(f.stripRoot)))throw Error('Choose a dependency ZIP and a target directory inside libs or submodules.');
    if(targets.some(t=>f.target===t||f.target.startsWith(t+'/')||t.startsWith(f.target+'/')))
     throw Error('Each dependency needs its own non-overlapping source directory.');
    targets.push(f.target);
   }else if(f.target||f.stripRoot)throw Error('Only build dependencies accept a source directory.');
  }
  for(const b of client_builds){
   common(b);
   if(digests.has(b.sha256))throw Error('Each supported client executable needs a distinct SHA-256.');
   digests.add(b.sha256);
  }
  return {files,client_builds};
 }
 function field(grid,entry,key,title,opts={}){
  const label=text('label',title), input=document.createElement(opts.options?'select':'input');
  input.dataset.field=key;
  if(opts.options)for(const choice of opts.options)input.add(new Option(kinds[choice]||choice,choice));
  else{
   input.type=opts.type||'text';input.autocomplete='off';input.spellcheck=false;
   if(opts.max)input.maxLength=opts.max;
   if(opts.placeholder)input.placeholder=opts.placeholder;
  }
  input.value=entry[key]??(opts.options?.[0]||'');label.append(input);grid.append(label);
  return input;
 }
 let editorGeneration=0;
 function limitKinds(){
  const allowed=permitted[$('world-family').value]||[];
  for(const select of $('template-editor-files').querySelectorAll('[data-field="kind"]')){
   for(const o of select.options)o.disabled=!allowed.includes(o.value);
  }
 }
 function counts(){
  const files=$('template-editor-files').children.length,builds=$('template-editor-builds').children.length;
  $('template-editor-count').textContent=files||builds?files+' '+(files===1?'file':'files')+' · '+builds+' client '+(builds===1?'build':'builds'):'';
 }
 function add(type,entry={},open=true) {
  const file=type==='file',parent=$(file?'template-editor-files':'template-editor-builds');
  if(parent.children.length>=(file?32:16))throw Error(file?'The template already lists 32 files.':'The template already lists 16 builds.');
  const row=document.createElement('details'),summary=text('summary',''),grid=document.createElement('div');
  row.className='template-entry';row.open=open;grid.className='world-fields';row.append(summary,grid);
  const kind=file?field(grid,entry,'kind','File type',{options:Object.keys(kinds)}):null;
  const name=field(grid,entry,'label',file?'File label':'Build label',{max:80,placeholder:file?'World maps':'RoF2 build name'});
  if(file){
   field(grid,entry,'id','File ID',{max:48,placeholder:'world-maps'});
   field(grid,entry,'filename','Filename',{max:160,placeholder:'world-maps.zip'});
  }
  field(grid,entry,'sha256',file?'File SHA-256':'Executable SHA-256',{max:64});
  if(file){
   field(grid,entry,'url','Download URL (optional)',{type:'url',max:2048,placeholder:'https://'});
   field(grid,entry,'target','Source directory',{max:240,placeholder:'submodules/example'});
   field(grid,entry,'stripRoot','ZIP wrapper directory (optional)',{max:160,placeholder:'example-1.0'});
  }
  const remove=text('button',file?'Remove file':'Remove build');remove.type='button';remove.className='secondary';
  remove.onclick=()=>{row.remove();counts();$(file?'template-add-file':'template-add-build').focus();};
  function describe(){
   summary.textContent=(name.value.trim()||(file?'Required file':'Client build'))+(file?' · '+kinds[kind.value]:'');
   if(file)for(const key of ['target','stripRoot'])grid.querySelector('[data-field="'+key+'"]').parentElement.hidden=kind.value!=='dependency';
  }
  const checksum=text('button',file?'Read file checksum':'Read executable checksum');checksum.type='button';checksum.className='secondary';
  checksum.addEventListener('click',()=>worldEditAction(async()=>{
   const world=activeProfile,generation=editorGeneration,family=$('world-family').value,client=$('world-client').value;
   const picked=await api('pick',{kind:'template-fingerprint'});
   if(picked.cancelled||!row.isConnected||$('world-editor').hidden||generation!==editorGeneration||
      world!==activeProfile||family!==$('world-family').value||client!==$('world-client').value)return;
   if(!digestPattern.test(picked.sha256))throw Error('Could not read the selected file checksum.');
   grid.querySelector('[data-field="sha256"]').value=picked.sha256;
   if(file&&picked.filename)grid.querySelector('[data-field="filename"]').value=picked.filename;
   describe();worldMessage('Read SHA-256 from '+picked.filename+'.');
  }));
  row.oninput=describe;row.onchange=describe;row.append(checksum,remove);parent.append(row);describe();counts();limitKinds();
  if(open)name.focus();
 }
 function read(){
  function rows(parent){return Array.from($(parent).children,entry=>{
   const result={};
   for(const input of entry.querySelectorAll('[data-field]')){
    let value=input.value.trim();const key=input.dataset.field;
    if(key==='sha256')value=value.toLowerCase();
    if(value&&!input.parentElement.hidden)result[key]=value;
   }
   return result;
  });}
  return {files:rows('template-editor-files'),client_builds:rows('template-editor-builds')};
 }
 function write(requirements){
  editorGeneration++;
  $('template-editor-files').replaceChildren();$('template-editor-builds').replaceChildren();
  for(const f of requirements?.files||[])add('file',f,false);
  for(const b of requirements?.client_builds||[])add('build',b,false);
  $('template-editor').open=!!(requirements?.files?.length||requirements?.client_builds?.length);
  counts();
 }
 document.addEventListener('DOMContentLoaded',()=>{
  for(const id of ['world-family','world-client'])$(id).addEventListener('change',()=>{editorGeneration++;limitKinds();});
  $('world-cancel').addEventListener('click',()=>{editorGeneration++;});
  for(const [id,type] of [['template-add-file','file'],['template-add-build','build']]){
   $(id).addEventListener('click',()=>{try{
    add(type,type==='file'?{kind:'maps'}:{});
   }catch(e){worldMessage(e.message,true);}});
  }
 });
 return {kinds,checked,read,write};
})();
