'use strict';
const $=id=>document.getElementById(id);let platform='windows',csrf='',busy=false,active=false,logTask=null,logFile=null,logEpoch=0,fileEpoch=0;
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
async function api(path,method='GET',body){const headers={};if(method!=='GET'){headers['X-CSRF-Token']=csrf;if(body!==undefined)headers['Content-Type']='application/json';}const res=await fetch(path,{method,headers,credentials:'same-origin',body:body===undefined?undefined:JSON.stringify(body)});const data=await res.json();if(!res.ok){if(res.status===401&&path!=='/api/login')showLogin();throw new Error(typeof data.detail==='string'?data.detail:'Request failed.');}return data;}
function showLogin(){closeLogs();closeManage();closeAgents();active=false;csrf='';$('setup').hidden=true;$('dashboard').hidden=true;$('logout').hidden=true;$('login').hidden=false;$('tasks').replaceChildren();$('audit').replaceChildren();$('notice').textContent='';$('password').focus();}
function showDashboard(){active=true;$('login').hidden=true;$('dashboard').hidden=false;$('logout').hidden=false;refresh();}
$('login-form').addEventListener('submit',async e=>{e.preventDefault();const btn=e.currentTarget.querySelector('button');btn.disabled=true;$('login-error').textContent='';try{const result=await api('/api/login','POST',{password:$('password').value});csrf=result.csrf;showDashboard();}catch(err){$('login-error').textContent=err.message;}finally{$('password').value='';btn.disabled=false;}});
$('logout').addEventListener('click',async()=>{try{await api('/api/logout','POST');showLogin();}catch(e){$('notice').textContent=e.message;}});
function result(t){if(t.last_result==null||!t.last_run)return 'No recorded run';const n=t.last_result>>>0;return n===0?'Succeeded':`Code 0x${n.toString(16).toUpperCase().padStart(8,'0')}`;}
function attention(t){return t.state==='Unavailable'||t.state==='Disabled'||(t.state!=='Running'&&t.last_run&&t.last_result!=null&&t.last_result!==0)||t.multiple_instances!=='IgnoreNew';}
function button(label,t,action,disabled,secondary=false){const b=el('button',label,secondary?'secondary':'');b.disabled=disabled;b.addEventListener('click',()=>operate(t,action));return b;}
function render(tasks){$('total').textContent=tasks.length;$('running').textContent=tasks.filter(t=>t.state==='Running').length;$('attention').textContent=tasks.filter(attention).length;const rows=tasks.map(t=>{const tr=el('tr'),name=el('td');name.append(el('strong',t.label),el('small',t.path+t.name,'path'));const state=el('td');state.append(el('span',t.pending?'Requested':t.state,'pill '+String(t.state).toLowerCase()));if(t.error)state.append(el('small',t.error));if(t.multiple_instances&&t.multiple_instances!=='IgnoreNew')state.append(el('small','Run blocked: duplicate policy is not IgnoreNew.'));const last=el('td',t.last_run||'—');last.append(el('small',result(t),t.last_run&&t.last_result!=null&&(t.last_result>>>0)!==0?'code':''));const next=el('td');next.append(el('span',t.next_run?relTime(t.next_run):'—'));if(t.next_run)next.append(el('small',t.next_run,'time'));const acts=el('td'),wrap=el('div',undefined,'actions');wrap.append(button('Run now',t,'run',t.pending||t.state!=='Ready'||!t.enabled||t.multiple_instances!=='IgnoreNew'));if(t.allow_stop)wrap.append(button('Stop',t,'stop',t.state!=='Running',true));if(t.allow_schedule_changes){wrap.append(button(t.enabled?'Disable':'Enable',t,t.enabled?'disable':'enable',t.state==='Running'||t.state==='Unavailable'||t.pending,true));}if(t.has_logs){const b=el('button','Logs','secondary');b.addEventListener('click',()=>openLogs(t));wrap.append(b);}acts.append(wrap);tr.append(name,state,last,next,acts);return tr;});$('tasks').replaceChildren(...(rows.length?rows:[msgRow('No tasks yet. Use Manage tasks to add your first task.',5)]));$('updated').textContent='Refreshed '+new Date().toLocaleTimeString();renderTimeline(tasks);}
function renderAudit(entries){const rows=entries.map(e=>{const tr=el('tr');for(const x of [e.ts,e.task,e.action,e.result])tr.append(el('td',x));return tr;});$('audit').replaceChildren(...rows);}
async function refresh(){if(!active||busy)return;busy=true;$('refresh').disabled=true;try{const [t,a]=await Promise.all([api('/api/tasks'),api('/api/audit')]);if(active){applyPlatform(t.platform);render(t.tasks);renderAudit(a.entries);}}catch(e){if(active){$('notice').textContent=e.message;$('tasks').replaceChildren();$('total').textContent=$('running').textContent=$('attention').textContent='—';$('updated').textContent='Status unavailable';}}finally{busy=false;$('refresh').disabled=false;}}
async function operate(t,action){if(busy||!active)return;if(!window.confirm(`${action.toUpperCase()} ${t.label}? ${action==='run'?'This triggers the existing task, not a new schedule.':'This may affect existing job execution.'}`))return;busy=true;$('refresh').disabled=true;document.querySelectorAll('#tasks button').forEach(b=>b.disabled=true);try{const d=await api(`/api/tasks/${encodeURIComponent(t.id)}/${action}`,'POST');$('notice').textContent=d.message;}catch(e){$('notice').textContent=e.message;}finally{busy=false;await refresh();}}
$('refresh').addEventListener('click',refresh);setInterval(refresh,15000);
function showSetup(){$('login').hidden=true;$('dashboard').hidden=true;$('logout').hidden=true;$('setup').hidden=false;$('setup-password').focus();}
$('setup-form').addEventListener('submit',async e=>{e.preventDefault();const btn=e.currentTarget.querySelector('button'),err=$('setup-error');err.textContent='';
  if($('setup-password').value!==$('setup-confirm').value){err.textContent='Passwords do not match.';return;}
  btn.disabled=true;try{csrf=(await api('/api/setup','POST',{password:$('setup-password').value,confirm:$('setup-confirm').value})).csrf;$('setup').hidden=true;showDashboard();}catch(x){err.textContent=x.message;}finally{$('setup-password').value=$('setup-confirm').value='';btn.disabled=false;}});
api('/api/setup').then(s=>s.needed?showSetup():api('/api/session').then(d=>{csrf=d.csrf;showDashboard();})).catch(showLogin);

function closeLogs(){logTask=null;logFile=null;++logEpoch;++fileEpoch;$('logs-panel').hidden=true;$('logs-files').replaceChildren();$('log-content').textContent='';$('log-file-title').textContent='Select a log file';$('log-meta').textContent='';$('logs-message').textContent='';$('log-reload').hidden=true;}
function fmtSize(n){return n<1024?`${n} B`:n<1048576?`${(n/1024).toFixed(1)} KB`:`${(n/1048576).toFixed(1)} MB`;}
function fmtTime(s){return new Date(s).toLocaleString();}
function openLogs(t){closeLogs();logTask=t;$('logs-title').textContent=t.label;$('logs-panel').hidden=false;$('log-content').textContent='Select a log file to view its contents.';$('logs-panel').scrollIntoView({block:'start'});loadFiles();}
async function loadFiles(){if(!active||!logTask)return;const t=logTask,epoch=++logEpoch;$('logs-message').textContent='Loading log files…';try{const data=await api(`/api/tasks/${encodeURIComponent(t.id)}/logs`);if(!active||epoch!==logEpoch)return;const rows=data.files.map(f=>{const b=el('button',undefined,'log-item');b.append(el('strong',f.name),el('small',`${fmtTime(f.modified)} · ${fmtSize(f.size)}`));b.addEventListener('click',()=>loadFile(f.name));b.setAttribute('aria-pressed',String(logFile===f.name));return b;});$('logs-files').replaceChildren(...rows);$('logs-message').textContent=rows.length?`${rows.length} ${rows.length===1?'log file':'log files'}, newest first`:'No .log files found.';}catch(e){if(epoch===logEpoch&&active){$('logs-files').replaceChildren();$('logs-message').textContent=e.message;}}}
async function loadFile(name){if(!active||!logTask)return;const t=logTask,epoch=++fileEpoch;logFile=name;$('log-file-title').textContent=name;$('log-reload').hidden=false;$('log-meta').textContent='';$('log-content').textContent='Loading…';for(const b of $('logs-files').children)b.setAttribute('aria-pressed',String(b.firstChild.textContent===name));try{const q=new URLSearchParams({name});const d=await api(`/api/tasks/${encodeURIComponent(t.id)}/logs/content?${q}`);if(!active||epoch!==fileEpoch)return;$('log-meta').textContent=`${fmtTime(d.modified)} · ${fmtSize(d.size)}${d.truncated?' · Showing latest 1 MiB only':''}`;$('log-content').textContent=d.content||'(Empty log file)';$('log-content').scrollTop=0;}catch(e){if(active&&epoch===fileEpoch)$('log-content').textContent=e.message;}}
$('logs-close').addEventListener('click',closeLogs);$('logs-refresh').addEventListener('click',loadFiles);$('log-reload').addEventListener('click',()=>{if(logFile)loadFile(logFile);});


let configTasks=[],editingId=null,removingId=null,pickerRows=null;
function msgRow(text,cols){const tr=el('tr'),td=el('td',text,'empty');td.colSpan=cols;tr.append(td);return tr;}
function sameTask(a,b){return a.path.toLowerCase()===b.path.toLowerCase()&&a.name.toLowerCase()===b.name.toLowerCase();}
function perms(t){return [t.allow_stop&&'Stop',t.allow_schedule_changes&&'Enable/Disable'].filter(Boolean).join(', ')||'Run only';}
function closeManage(){$('manage').hidden=true;closeTaskForm();closeCreateForm();removingId=null;configTasks=[];$('config-rows').replaceChildren();$('manage-message').textContent='';}
function openManage(){$('manage').hidden=false;$('manage').scrollIntoView({block:'start'});loadConfig();}
async function loadConfig(){$('manage-message').textContent='';try{const d=await api('/api/config/tasks');configTasks=d.tasks;$('task-create').hidden=!d.can_create;renderConfig();}catch(e){$('manage-message').textContent=e.message;}}
function renderConfig(){
  if(!configTasks.length){$('config-rows').replaceChildren(msgRow(`No tasks configured yet. Use “+ Add task” to pick one from ${schedulerName()}.`,5));return;}
  $('config-rows').replaceChildren(...configTasks.flatMap(t=>{
    const tr=el('tr'),acts=el('td'),wrap=el('div',undefined,'actions'),edit=el('button','Edit','secondary'),remove=el('button','Remove','secondary');
    edit.addEventListener('click',()=>{removingId=null;renderConfig();openTaskForm(t);});
    remove.addEventListener('click',()=>{removingId=removingId===t.id?null:t.id;renderConfig();});
    wrap.append(edit,remove);acts.append(wrap);tr.append(el('td',t.label),el('td',t.path+t.name),el('td',t.log_path||'—'),el('td',perms(t)),acts);
    return removingId===t.id?[tr,confirmRow(t)]:[tr];}));}
function confirmRow(t){
  const tr=el('tr'),td=el('td'),box=el('div',undefined,'confirm'),pass=el('input'),ok=el('button','Remove'),cancel=el('button','Cancel','secondary'),err=el('span','','err-inline');
  pass.type='password';pass.placeholder='Your password';pass.autocomplete='current-password';pass.setAttribute('aria-label','Your password');
  ok.addEventListener('click',()=>removeTask(t,pass.value,err,ok));cancel.addEventListener('click',()=>{removingId=null;renderConfig();});
  pass.addEventListener('keydown',e=>{if(e.key==='Enter')ok.click();});
  box.append(el('span',`Remove from dashboard? The ${platform==='systemd'?'systemd timer':'Windows task'} is not changed.`),pass,ok,cancel,err);td.colSpan=5;td.append(box);tr.append(td);setTimeout(()=>pass.focus());return tr;}
async function removeTask(t,password,err,btn){
  if(!password){err.textContent='Enter your password.';return;}
  btn.disabled=true;err.textContent='';
  try{await api(`/api/config/tasks/${encodeURIComponent(t.id)}`,'DELETE',{password});removingId=null;if(logTask&&logTask.id===t.id)closeLogs();$('notice').textContent=`Removed “${t.label}” from the dashboard.`;await loadConfig();refresh();}
  catch(e){err.textContent=e.message;btn.disabled=false;}}
function openTaskForm(t){
  closeCreateForm();editingId=t?t.id:null;pickerRows=null;$('task-form').hidden=false;$('picker').hidden=true;
  $('form-title').textContent=t?`Edit “${t.label}”`:'Add task';$('form-save').textContent=t?'Save changes':'Save task';
  $('f-task').value=t?t.path+t.name:'';$('f-label').value=t?t.label:'';$('f-log').value=t&&t.log_path||'';
  $('f-stop').checked=!!(t&&t.allow_stop);$('f-sched').checked=!!(t&&t.allow_schedule_changes);$('f-pass').value='';$('f-err').textContent='';
  $('task-form').scrollIntoView({block:'nearest'});(t?$('f-label'):$('f-task')).focus();}
function closeTaskForm(){$('task-form').hidden=true;editingId=null;pickerRows=null;$('f-pass').value='';$('f-err').textContent='';}
async function loadPicker(){
  if(pickerRows)return renderPicker();
  $('picker-rows').replaceChildren(msgRow(platform==='systemd'?'Loading timers…':'Loading Windows tasks…',3));
  try{pickerRows=(await api('/api/windows-tasks')).tasks;renderPicker();}
  catch(e){$('picker').hidden=true;$('f-err').textContent=e.message;}}
function renderPicker(){
  const q=$('picker-search').value.trim().toLowerCase(),hide=$('hide-ms').checked;
  const rows=(pickerRows||[]).filter(r=>(!hide||!r.path.toLowerCase().startsWith('\\microsoft\\'))&&(r.path+r.name).toLowerCase().includes(q));
  if(!rows.length){$('picker-rows').replaceChildren(msgRow('No matching tasks.',3));return;}
  $('picker-rows').replaceChildren(...rows.map(r=>{
    const tr=el('tr'),state=el('td'),cell=el('td'),added=configTasks.some(t=>t.id!==editingId&&sameTask(t,r)),b=el('button',added?'Added':'Select','secondary');
    b.type='button';b.disabled=added;
    b.addEventListener('click',()=>{$('f-task').value=r.path+r.name;if(!$('f-label').value.trim())$('f-label').value=r.name.replace(/[-_]+/g,' ').replace(/([a-z])([A-Z])/g,'$1 $2');$('picker').hidden=true;$('f-log').focus();});
    state.append(el('span',r.state||'—','pill '+(r.state||'').toLowerCase()));cell.append(b);tr.append(el('td',r.path+r.name),state,cell);return tr;}));}
async function saveTask(e){
  e.preventDefault();const err=m=>{$('f-err').textContent=m;},full=$('f-task').value.trim(),i=full.lastIndexOf('\\'),linux=platform==='systemd';
  if(linux&&!full)return err('Enter the timer name, for example backup, or use Browse timers.');
  if(!linux&&(!full.startsWith('\\')||i===full.length-1))return err('Enter the full task, for example \\Automation\\DataSync, or use Browse Windows tasks.');
  const task={label:$('f-label').value.trim(),path:linux?'':full.slice(0,i+1),name:linux?full.replace(/\.timer$/,''):full.slice(i+1),log_path:$('f-log').value.trim()||null,allow_stop:$('f-stop').checked,allow_schedule_changes:$('f-sched').checked};
  if(!task.label)return err('Enter a label.');
  const btn=$('form-save');btn.disabled=true;err('');
  try{const saved=await api(editingId?`/api/config/tasks/${encodeURIComponent(editingId)}`:'/api/config/tasks',editingId?'PUT':'POST',{password:$('f-pass').value,task});
    $('notice').textContent=editingId?`Saved changes to “${saved.label}”.`:`Added “${saved.label}”.`;closeTaskForm();await loadConfig();refresh();}
  catch(x){err(x.message);$('f-pass').value='';}
  finally{btn.disabled=false;}}
$('manage-open').addEventListener('click',openManage);$('manage-close').addEventListener('click',closeManage);
$('task-add').addEventListener('click',()=>{removingId=null;renderConfig();openTaskForm(null);});$('form-cancel').addEventListener('click',closeTaskForm);
$('browse').addEventListener('click',()=>{$('picker').hidden=!$('picker').hidden;if(!$('picker').hidden){$('picker-search').value='';$('picker-search').focus();loadPicker();}});
$('picker-search').addEventListener('input',renderPicker);$('hide-ms').addEventListener('change',renderPicker);$('task-form').addEventListener('submit',saveTask);

function syncTrigger(){const v=$('c-trigger').value,timed=['once','daily','weekly'].includes(v);
  document.querySelectorAll('.c-timed').forEach(n=>n.hidden=!timed);document.querySelectorAll('.c-weekly').forEach(n=>n.hidden=v!=='weekly');}
function openCreateForm(){
  closeTaskForm();removingId=null;renderConfig();$('create-form').reset();$('c-err').textContent='';
  const d=new Date(Date.now()+3600000);d.setMinutes(0,0,0);$('c-start').value=new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,16);
  syncTrigger();$('create-form').hidden=false;$('create-form').scrollIntoView({block:'nearest'});$('c-name').focus();}
function closeCreateForm(){$('create-form').hidden=true;$('c-pass').value='';$('c-err').textContent='';}
async function createTask(e){
  e.preventDefault();const err=m=>{$('c-err').textContent=m;},trigger=$('c-trigger').value,timed=['once','daily','weekly'].includes(trigger);
  const days=[...document.querySelectorAll('input[name=c-day]:checked')].map(x=>x.value);
  if(timed&&!$('c-start').value)return err('Choose a start date and time.');
  if(trigger==='weekly'&&!days.length)return err('Pick at least one day of the week.');
  const task={name:$('c-name').value.trim(),label:$('c-label').value.trim(),program:$('c-program').value.trim(),arguments:$('c-args').value.trim(),working_dir:$('c-dir').value.trim()||null,trigger,
    start:timed?$('c-start').value:null,days:trigger==='weekly'?days:[],repeat_minutes:timed&&$('c-repeat').value?Number($('c-repeat').value):null,log_path:$('c-log').value.trim()||null,allow_stop:$('c-stop').checked,allow_schedule_changes:$('c-sched').checked};
  const btn=$('c-save');btn.disabled=true;err('');
  try{const saved=await api('/api/windows-tasks','POST',{password:$('c-pass').value,task});$('notice').textContent=`Created “${saved.label}” in ${schedulerName()} and added it to the dashboard.`;pickerRows=null;closeCreateForm();await loadConfig();refresh();}
  catch(x){err(x.message);$('c-pass').value='';}
  finally{btn.disabled=false;}}
$('task-create').addEventListener('click',openCreateForm);$('c-cancel').addEventListener('click',closeCreateForm);$('c-trigger').addEventListener('change',syncTrigger);$('create-form').addEventListener('submit',createTask);

function schedulerName(){return platform==='systemd'?'systemd':'Windows Task Scheduler';}
function applyPlatform(p){
  if(!p||p===platform)return;platform=p;if(p!=='systemd')return;
  document.querySelectorAll('[data-systemd]').forEach(n=>n.textContent=n.dataset.systemd);
  document.querySelectorAll('[data-systemd-placeholder]').forEach(n=>n.placeholder=n.dataset.systemdPlaceholder);
  document.querySelectorAll('[data-windows-only]').forEach(n=>n.remove());}

let agentTokens=[],revokingAgent=null,projectDir='',uvPath='uv';
function closeAgents(){$('agents').hidden=true;$('a-new').hidden=true;$('a-token').value='';clearConfigs();$('a-pass').value='';revokingAgent=null;}
function openAgents(){$('agents').hidden=false;$('agents').scrollIntoView({block:'start'});loadAgents();}
async function loadAgents(){$('agents-message').textContent='';try{const d=await api('/api/agent-tokens');agentTokens=d.tokens;projectDir=d.project_dir;uvPath=d.uv||'uv';$('a-create-note').hidden=d.can_create;renderAgents();}catch(e){$('agents-message').textContent=e.message;}}
function agentPerms(t){return ['Read',t.operate&&'Run/Stop/Enable/Disable',t.create&&'Create'].filter(Boolean).join(', ');}
function renderAgents(){
  if(!agentTokens.length){$('agent-rows').replaceChildren(msgRow('No agent tokens yet. Create one below to connect an AI agent.',5));return;}
  $('agent-rows').replaceChildren(...agentTokens.flatMap(t=>{
    const tr=el('tr'),acts=el('td'),b=el('button','Revoke','secondary');
    b.addEventListener('click',()=>{revokingAgent=revokingAgent===t.id?null:t.id;renderAgents();});acts.append(b);
    tr.append(el('td',t.name),el('td',agentPerms(t)),el('td',(t.created||'').replace('T',' ').slice(0,19)),el('td',t.last_used?t.last_used.replace('T',' ').slice(0,19):'Never'),acts);
    if(revokingAgent!==t.id)return [tr];
    const row=el('tr'),td=el('td'),box=el('div',undefined,'confirm'),pass=el('input'),ok=el('button','Revoke'),cancel=el('button','Cancel','secondary'),err=el('span','','err-inline');
    pass.type='password';pass.placeholder='Your password';pass.autocomplete='current-password';pass.setAttribute('aria-label','Your password');
    ok.addEventListener('click',async()=>{if(!pass.value){err.textContent='Enter your password.';return;}ok.disabled=true;try{await api(`/api/agent-tokens/${t.id}`,'DELETE',{password:pass.value});revokingAgent=null;$('notice').textContent=`Revoked “${t.name}”. Agents using it are disconnected.`;loadAgents();}catch(x){err.textContent=x.message;ok.disabled=false;}});
    cancel.addEventListener('click',()=>{revokingAgent=null;renderAgents();});pass.addEventListener('keydown',e=>{if(e.key==='Enter')ok.click();});
    box.append(el('span',`Revoke “${t.name}”? Agents using it stop working immediately.`),pass,ok,cancel,err);td.colSpan=5;td.append(box);row.append(td);setTimeout(()=>pass.focus());return [tr,row];}));}
function mcpConfig(token){return JSON.stringify({mcpServers:{'task-scheduler-dashboard':{command:uvPath,args:['--directory',projectDir||'<path to task-scheduler-dashboard>','run','python','-m','task_dashboard.mcp_server'],env:{TASK_DASHBOARD_TOKEN:token}}}},null,2);}
$('agent-form').addEventListener('submit',async e=>{e.preventDefault();const btn=$('a-save');btn.disabled=true;$('a-err').textContent='';
  try{const d=await api('/api/agent-tokens','POST',{name:$('a-name').value.trim(),operate:$('a-operate').checked,create:$('a-create').checked,password:$('a-pass').value});
    $('a-token').value=d.token;$('a-config').textContent=mcpConfig(d.token);$('a-config-http').textContent=httpConfig(d.token);$('a-cli').textContent=claudeCodeCommand(d.token);$('a-new').hidden=false;$('agent-form').reset();$('a-new').scrollIntoView({block:'nearest'});loadAgents();}
  catch(x){$('a-err').textContent=x.message;}finally{$('a-pass').value='';btn.disabled=false;}});
const copy=(text,btn)=>navigator.clipboard.writeText(text).then(()=>{const t=btn.textContent;btn.textContent='Copied';setTimeout(()=>btn.textContent=t,1500);});
$('a-copy').addEventListener('click',()=>copy($('a-token').value,$('a-copy')));$('a-copy-config').addEventListener('click',()=>copy($('a-config').textContent,$('a-copy-config')));
$('a-done').addEventListener('click',()=>{$('a-new').hidden=true;$('a-token').value='';clearConfigs();});
$('agents-open').addEventListener('click',openAgents);$('agents-close').addEventListener('click',closeAgents);

// Tokens work only on this computer, so the MCP URL is always the local one (even when the page came through a tunnel).
const MCP_URL='http://127.0.0.1:8765/mcp';
function httpConfig(token){return JSON.stringify({mcpServers:{'task-scheduler-dashboard':{type:'http',url:MCP_URL,headers:{Authorization:`Bearer ${token}`}}}},null,2);}
function claudeCodeCommand(token){return `claude mcp add --transport http task-scheduler-dashboard ${MCP_URL} --header "Authorization: Bearer ${token}"`;}
function clearConfigs(){for(const id of ['a-config','a-config-http','a-cli'])$(id).textContent='';}
$('a-copy-http').addEventListener('click',()=>copy($('a-config-http').textContent,$('a-copy-http')));
$('a-copy-cli').addEventListener('click',()=>copy($('a-cli').textContent,$('a-copy-cli')));

// Next 24 hours: each task's next run on one clock axis. Times are the server's local time; the dashboard
// is local-only, so browser and server share a clock. shortcut: assumes same time zone; pass the server's offset if that ever changes.
function parseLocal(s){const d=new Date(String(s).replace(' ','T'));return isNaN(d)?null:d;}
function relTime(s){const d=parseLocal(s);if(!d)return s;const m=Math.round((d-Date.now())/60000);
  if(m<0)return 'Overdue';if(m<1)return 'Now';if(m<60)return `In ${m} min`;const h=Math.floor(m/60),r=m%60;
  return h<24?`In ${h} h${r?` ${r} min`:''}`:`In ${Math.round(h/24)} d`;}
let lastTasks=[];
function renderTimeline(tasks){
  lastTasks=tasks;const track=$('timeline'),now=Date.now(),span=864e5,width=track.clientWidth||1000,items=[];let later=0;
  for(const t of tasks){const d=t.next_run&&parseLocal(t.next_run);if(!d)continue;const off=d-now;
    if(off>span){later++;continue;}if(off>=0)items.push({t,d,pct:off/span*100});}
  items.sort((a,b)=>a.pct-b.pct);
  const nodes=[el('span','Now','tl-now')],first=new Date(now);first.setMinutes(0,0,0);
  const step=width<520?6:width<900?4:3,gap=46/width*100;  // keep hour labels apart on narrow screens
  for(let h=1;h<=24;h++){const tick=new Date(first.getTime()+h*36e5);if(tick.getHours()%step)continue;const pct=(tick-now)/span*100;
    if(pct<gap||pct>100-gap/2)continue;const n=el('span',String(tick.getHours()).padStart(2,'0')+':00','tl-tick');n.style.left=pct+'%';nodes.push(n);}
  const lanes=[],shown=[];let hidden=0;
  for(const it of items){const w=(it.t.label.length*7+30)/width*100;let lane=lanes.findIndex(end=>it.pct>end+0.5);
    if(lane<0&&lanes.length<4){lanes.push(-1);lane=lanes.length-1;}if(lane<0){hidden++;continue;}lanes[lane]=it.pct+w;
    const n=el('span',undefined,'tl-item '+(attention(it.t)?'attention':String(it.t.state).toLowerCase()));n.setAttribute('role','listitem');
    n.append(el('i'),el('span',it.t.label));n.title=`${it.t.label}: ${it.t.next_run} (${relTime(it.t.next_run).toLowerCase()})`;
    n.style.left=it.pct+'%';n.style.top=(34+lane*30)+'px';shown.push(n);}
  track.setAttribute('role','list');track.setAttribute('aria-label','Next runs in the next 24 hours');
  track.style.height=(52+Math.max(1,lanes.length)*30)+'px';
  track.replaceChildren(...nodes,...shown,...(items.length?[]:[el('p','Nothing is scheduled to run in the next 24 hours.','tl-empty')]));
  const more=[later&&`${later} more after 24 h`,hidden&&`${hidden} not shown`].filter(Boolean).join(', ');$('timeline-later').textContent=more;}
addEventListener('resize',()=>{clearTimeout(window.tlResize);window.tlResize=setTimeout(()=>renderTimeline(lastTasks),150);});

// Section tabs: underline the one just used.
document.querySelectorAll('.tabs .tab').forEach(t=>t.addEventListener('click',()=>{
  document.querySelectorAll('.tabs .tab').forEach(x=>x.classList.toggle('current',x===t));}));
