import {api,enc} from './api.js';
import {referenceReviews} from './reference-reviews.js';
import {moveToNovelCache} from './components/NovelCache.js';
import {store,state,persist} from './store.js';
import {$,$$,esc,icon,empty,loading,busy,fail,toast,modal,drawer,date,number} from './ui.js';
const NAV=[['home','首页','home'],['studio','制作台','pen'],['library','成品仓库','library'],['atlas','类型图鉴','atlas'],['kb','知识库','brain'],['staging','拆解库','decompose'],['reverse','反推库','reverse'],['radar','扫榜雷达','spark'],['settings','设置','settings']];
const content=$('#contentArea'); let generation=0, controller=null, cleanup=null;
document.documentElement.dataset.theme=store.theme;
document.documentElement.style.setProperty('--sidebar-width',`${Math.max(240,Math.min(320,store.sidebarWidth))}px`);
$('#appShell').classList.toggle('sidebar-hidden',!store.sidebar);
$('#btnSidebarToggle').innerHTML=icon('panel');$('#searchIcon').innerHTML=icon('search');$('#btnNotifications').innerHTML=icon('bell');$('#btnThemeToggle').innerHTML=icon('sun');
const btnUpdateRestart=$('#btnUpdateRestart');
if(btnUpdateRestart){
  btnUpdateRestart.innerHTML=`${icon('refresh')}<span>更新并重启</span>`;
  btnUpdateRestart.onclick=()=>{
    if($('#statusGit')?.dataset.reload==='true'){
      location.replace(location.pathname+'?_v='+Date.now()+location.hash);
      return;
    }
    triggerUpdateAndRestart(false);
  };
}
$('#btnSidebarToggle').onclick=()=>toggleSidebar();
$('#btnThemeToggle').onclick=()=>{persist({theme:store.theme==='dark'?'light':'dark'});document.documentElement.dataset.theme=store.theme;};
$('#statusPanel').onclick=()=>togglePanel();
const pageSource = document.querySelector('meta[name="studio-source"]').content;
$('#statusGit').onclick=()=>{
  if($('#statusGit').dataset.reload==='true'){location.replace(location.pathname+'?_v='+Date.now()+location.hash);return;}
  if($('#statusGit').dataset.restart==='true'){triggerUpdateAndRestart(false);return;}
  location.hash='#/settings';
};
$('#statusGuards').onclick=()=>{if(['studio','book'].includes(state.route)){persist({inspector:!store.inspector});$('#inspector').hidden=!store.inspector;}};
function resetNovelSessionState(){state.logs=[];state.outputs=[];state.problems=[];$('#statusTask').textContent='就绪';$('#statusWords').textContent='0 字';$('#statusBudget').textContent='调用 —';$('#statusGuards').textContent='守卫 0';$('#inspectorContent').innerHTML='';renderPanel();}
function decodeHashParts(path){return path.split('/').map(s=>{try{return decodeURIComponent(s);}catch{return s;}});}
$('#globalProjectSelect').onchange=e=>{const prev=store.activeNovel;persist({activeNovel:e.target.value});if(prev!==e.target.value)resetNovelSessionState();if(e.target.value)location.hash=`#/studio/${enc(e.target.value)}`;};
$('#runPill').onclick=()=>{const r=$('#runPill').dataset.route;if(r){location.hash=`#/${r}`;return;}if($('#runPill').dataset.novel)location.hash=`#/studio/${enc($('#runPill').dataset.novel)}`;};
$('#searchTrigger').onclick=openSearch;$('#btnNotifications').onclick=openNotifications;
document.addEventListener('click',event=>{const target=event.target.closest('button,a');if(!target)return;
  if(target.matches('[data-trash-novel]')) {
    busy(target, async () => {
      if (!await moveToNovelCache(target)) return;
      const id = target.dataset.trashNovel;
      const active = store.activeNovel === id;
      if (active) {
        persist({activeNovel:''});
        resetNovelSessionState();
      }
      state.novels = state.novels.filter(n => n.id !== id);
      refreshHeader();
      const [page, current] = decodeHashParts(location.hash.slice(2).split('?')[0]);
      if ((page === 'book' || page === 'studio') && (current === id || (!current && active))) {
        location.hash = '#/library?tab=' + (target.dataset.bookStatus === 'done' ? 'done' : 'writing');
      } else if (['home', 'library', 'studio', ''].includes(page)) {
        await navigate();
      }
    });
    return;
  }
  if(target.matches('[data-close-modal]'))$('#modalBackdrop').close();
  if(target.matches('[data-close-drawer]'))$('#drawer').close();
  if(target.matches('[data-close-search]'))$('#searchOverlay').close();
  if(target.matches('[data-close-notifications]'))$('#notificationPanel').close();
  if(target.matches('[data-new-novel]')){event.preventDefault();import('./pages/wizard.js').then(m=>m.openWizard({mode:target.dataset.newNovel,prefill:target.dataset.prefill||undefined})).catch(fail);}
  if(target.matches('[data-close-inspector]')){persist({inspector:false});$('#inspector').hidden=true;}
});
document.addEventListener('keydown',event=>{if(event.ctrlKey || event.metaKey){const key=event.key.toLowerCase();if(['k','j','b','1','2','3','4','5','6','7','8','9'].includes(key)){event.preventDefault();if(key==='k')openSearch();else if(key==='j')togglePanel();else if(key==='b')toggleSidebar();else if(NAV[Number(key)-1])location.hash=`#/${NAV[Number(key)-1][0]}`;}}});
$('#sidebarResize').addEventListener('pointerdown',event=>{const handle=event.currentTarget;handle.setPointerCapture(event.pointerId);const move=e=>{const width=Math.max(240,Math.min(320,e.clientX-48));document.documentElement.style.setProperty('--sidebar-width',`${width}px`);persist({sidebarWidth:width});};const end=()=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',end);};handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',end,{once:true});});
$('#sidebarResize').onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();persist({sidebarWidth:Math.max(240,Math.min(320,store.sidebarWidth+(e.key==='ArrowRight'?8:-8)))});document.documentElement.style.setProperty('--sidebar-width',`${store.sidebarWidth}px`);}};
const sidebarScrim=document.createElement('button');sidebarScrim.className='sidebar-scrim';sidebarScrim.setAttribute('aria-label','收起侧栏');sidebarScrim.hidden=true;document.body.append(sidebarScrim);sidebarScrim.onclick=()=>toggleSidebar();
const narrow=matchMedia('(max-width:959px)');narrow.addEventListener('change',e=>{if(e.matches){persist({desktopSidebar:store.sidebar,sidebar:false});}else{persist({sidebar:store.desktopSidebar??true});}$('#appShell').classList.toggle('sidebar-hidden',!store.sidebar);sidebarScrim.hidden=!e.matches||!store.sidebar;});
function toggleSidebar(){persist({sidebar:!store.sidebar,...(innerWidth>=960?{desktopSidebar:!store.sidebar}:{})});sidebarScrim.hidden=innerWidth>=960||!store.sidebar;$('#appShell').classList.toggle('sidebar-hidden',!store.sidebar);$('#btnSidebarToggle').setAttribute('aria-expanded',String(store.sidebar));}
function togglePanel(){persist({panel:!store.panel});$('#bottomPanel').hidden=!store.panel;renderPanel();}
export function renderPanel(){ $('#bottomPanel').hidden=!store.panel;$('#panelTabs').innerHTML=[['logs','运行日志'],['problems','问题'],['outputs','输出']].map(([key,label])=>`<button data-panel="${key}" class="${state.panelTab===key?'active':''}">${label}${key==='problems'&&state.problems.length?' · '+state.problems.length:''}</button>`).join('')+'<button id="closePanel" aria-label="收起底部面板">×</button>';$$('[data-panel]').forEach(b=>b.onclick=()=>{state.panelTab=b.dataset.panel;renderPanel();});$('#closePanel').onclick=togglePanel;const items=state[state.panelTab]||[];$('#panelBody').innerHTML=items.length?items.map(e=>`<div class="log-line"><time>${esc(e.ts?date(e.ts):'')}</time><span>${esc(typeof e==='string'?e:e.summary||e.message||e.title||e.kind||'运行记录')}${e.ref?` <button class="ghost" data-log-detail="${items.indexOf(e)}">详情</button>`:''}</span></div>`).join(''):'<span class="faint">暂无记录。制作开始后，这里会显示真实运行结果。</span>';$$('[data-log-detail]').forEach(b=>b.onclick=()=>{const entry=items[Number(b.dataset.logDetail)];drawer('运行记录 · 调用详情',`<p>${esc(entry.summary||'运行记录')}</p><details class="details" open><summary>已记录的调用元数据</summary><pre class="raw-data">${esc(JSON.stringify(entry.ref,null,2))}</pre></details>`);});}
function sidebar(title, links=[], note=''){ const raw=location.hash.slice(2),path=raw.split('?')[0];$('#sidebarContent').innerHTML=`<div class="sidebar-heading">${esc(title)}</div><nav class="side-nav">${links.map(([route,label,glyph])=>{const active=route.includes('?')?raw===route:path===route;return `<a class="side-link ${active?'active':''}" href="#/${esc(route)}">${icon(glyph)}${esc(label)}</a>`;}).join('')}</nav>${note?`<div class="side-note">${note}</div>`:''}<div class="sidebar-footer">NARRATIVE WORKSPACE<br>LOCAL · PRIVATE · YOURS</div>`; }
function refreshHeader(){const selected=store.activeNovel;$('#globalProjectSelect').innerHTML='<option value="">选择一本小说</option>'+state.novels.map(n=>`<option value="${esc(n.id)}" ${n.id===selected?'selected':''}>${esc(n.title)}</option>`).join('');renderRunPill();renderNav();}
const seenBgDone=new Set();let bgInitialized=false;
function renderRunPill(){
  const bgActive=state.bgActive||[];
  if(bgActive.length){
    const top=bgActive[0];
    $('#runPill').hidden=false;
    $('#runPill').dataset.route=top.route||'home';
    $('#runPill').dataset.novel='';
    $('#runPill').textContent=bgActive.length===1
      ?`● ${top.title} · ${top.detail||'后台运行中'}`
      :`● 后台运行中（${bgActive.length}项）· ${top.title}`;
    $('#runPill').title=bgActive.map(x=>`${x.title}：${x.detail||''}`).join('\n');
    return;
  }
  const running=state.novels.find(n=>n.running||n.job_status==='running'||n.runtime_status==='RUNNING');
  $('#runPill').hidden=!running;
  if(running){
    $('#runPill').dataset.route=`studio/${enc(running.id)}`;
    $('#runPill').dataset.novel=running.id;
    $('#runPill').textContent=`● ${running.title} · ${running.current_step||'制作中'}`;
    $('#runPill').title='点击返回正在运行的小说制作台';
  }
}
let overviewRequest=false;async function monitorOverview(){if(overviewRequest||document.hidden)return;overviewRequest=true;try{
  const bg=await api.get('/background-tasks').catch(()=>null);
  if(bg){
    state.bgActive=bg.active||[];
    for(const t of (bg.recent_tasks||[])){
      if(t.status==='done'||t.status==='failed'){
        if(bgInitialized&&!seenBgDone.has(t.id)){
          toast(t.status==='done'?(t.summary||`后台完成：${t.title}`):`后台失败（${t.title}）：${t.error||'请检查配置'}`,t.status==='failed');
        }
        seenBgDone.add(t.id);
      }
    }
    bgInitialized=true;
  }
  if(state.route!=='studio'){const result=await api.get('/novels');state.novels=result.novels||[];}
  renderRunPill();renderNav();
}catch{/* Page requests surface actionable connection errors. */}finally{overviewRequest=false;}}
setInterval(monitorOverview,2500);
async function refreshBadges(){
  try {
    const queue=await api.get('/kb/review-queue');
    state.methodPending=queue.methods.length;
    renderNav();
  } catch(error) { if(error.name!=='AbortError') console.warn(error.message); }
}
function renderNav(){const badges={studio:state.novels.reduce((n,b)=>n+Number(b.pending_gates||0),0),kb:state.methodPending||0,settings:state.status&&!state.status.config_valid?'!':0};$('#activityBar').innerHTML=NAV.map(([route,label,glyph])=>`<a class="activity-item ${state.route===route||(state.route==='book'&&route==='library')?'active':''}" href="#/${route==='studio'&&store.activeNovel?'studio/'+enc(store.activeNovel):route}" title="${label} · Ctrl+${NAV.findIndex(n=>n[0]===route)+1}" aria-label="${label}" ${state.route===route?'aria-current="page"':''}>${icon(glyph)}<span class="activity-label">${label}</span>${badges[route]?`<span class="nav-badge ${route==='settings'?'warning':''}">${esc(badges[route])}</span>`:''}</a>`).join('');}
async function openSearch(){const d=$('#searchOverlay');if(!d.open)d.showModal();$('#searchInput').value='';$('#searchInput').focus();renderSearch('');if(!state.genres.length){try{state.genres=(await api.get('/genres')).genres||[];renderSearch($('#searchInput').value);}catch(fail){/* Existing page and book search remain available. */}}}
function renderSearch(q){const text=q.trim().toLowerCase();const items=[...NAV.map(([id,name,glyph])=>({name,url:id,glyph,meta:'页面'})),{name:'拆解条目',url:'kb/decomposition',glyph:'book',meta:'知识库'},...state.novels.map(n=>({name:n.title,url:`studio/${enc(n.id)}`,glyph:'book',meta:'小说'})),...state.genres.flatMap(g=>[g,...(g.children||[])]).map(g=>({name:g.name,url:`atlas/${enc(g.id)}`,glyph:'atlas',meta:'类型'}))].filter(x=>x.name.toLowerCase().includes(text)).slice(0,40);$('#searchResults').innerHTML=items.length?items.map(x=>`<a class="search-result" href="#/${x.url}">${icon(x.glyph)}<span class="grow">${esc(x.name)}</span><small class="muted">${x.meta}</small></a>`).join(''):empty('没有找到匹配结果','试试其他书名或类型关键词。','','search');$$('.search-result').forEach(a=>a.onclick=()=>$('#searchOverlay').close());}
$('#searchInput').oninput=e=>renderSearch(e.target.value);
async function openNotifications(){const d=$('#notificationPanel');if(!d.open)d.showModal();$('#notificationList').innerHTML=loading();try{const [novels,queue]=await Promise.all([api.get('/novels'),api.get('/kb/review-queue')]);
    const rows=[...(novels.novels||[]).filter(n=>Number(n.pending_gates)>0).map(n=>({text:`《${n.title}》有 ${n.pending_gates} 个节点等待确认`,url:`studio/${enc(n.id)}`})),...referenceReviews(queue)];$('#notificationList').innerHTML=rows.length?rows.map(r=>`<a class="todo-row" href="#/${r.url}">${icon('alert')}<span>${esc(r.text)}</span>${icon('chevron')}</a>`).join(''):empty('目前没有待办','需要作者决定的事项会集中显示在这里。','','check');$$('#notificationList a').forEach(a=>a.onclick=()=>d.close());}catch(error){$('#notificationList').innerHTML=`<p class="error">${esc(error.message)}</p>`;}}
async function navigate(){if($('#drawer').open)$('#drawer').close();sidebarScrim.hidden=true;const version=++generation;controller?.abort();cleanup?.();cleanup=null;controller=new AbortController();const raw=location.hash.slice(2)||'home';const [path,search='']=raw.split('?');const parts=decodeHashParts(path);const page=parts[0];if(![...NAV.map(n=>n[0]),'book'].includes(page)){location.hash='#/home';return;}if(page==='studio'&&parts[1]&&store.activeNovel&&parts[1]!==store.activeNovel)resetNovelSessionState();state.route=page;renderNav();refreshBadges();$('#breadcrumbPage').textContent=NAV.find(n=>n[0]===page)?.[1]||(page==='book'?'作品详情':page);$('#inspector').hidden=true;if(!['studio','book'].includes(page))$('#inspectorContent').innerHTML='';renderRunPill();content.innerHTML=loading();content.scrollTop=0;if(innerWidth<960){persist({sidebar:false});$('#appShell').classList.add('sidebar-hidden');}const ctx={content,signal:controller.signal,id:parts[1]||'',subpage:parts[1]||'',params:new URLSearchParams(search),state,store,sidebar,refreshHeader,renderPanel,alive:()=>version===generation,onCleanup:fn=>{cleanup=fn;},navigate:()=>navigate()};
  try{const module=await import(`./pages/${page}.js`);if(!ctx.alive())return;await module.render(ctx);}catch(error){if(error.name==='AbortError'||!ctx.alive())return;if(page==='studio'&&store.activeNovel&&store.activeNovel===parts[1]&&/不存在|404|未找到/.test(error.message||'')){persist({activeNovel:''});refreshHeader();}content.innerHTML=`<div class="page">${empty('这个页面暂时无法加载',error.message,'<button class="secondary" id="retryPage">重新加载</button>','alert')}</div>`;$('#retryPage').onclick=navigate;state.problems.push({ts:new Date().toISOString(),summary:error.message});renderPanel();} }
async function bootstrap(){
  try{
    const updatedRaw=sessionStorage.getItem('studio_just_updated');
    if(updatedRaw){
      sessionStorage.removeItem('studio_just_updated');
      const info=JSON.parse(updatedRaw);
      const detail=info&&info.books_total!=null
        ?`已同步拆解 ${info.decomposed_books||0} 本 · 知识仓 ${info.knowledge_books||0} 本 · 反推聚类 ${info.reverse_clusters||0} 项`
        :info&&info.async
          ?'新版服务已就绪，正在后台自动刷新全部拆解/知识库/反推资料…'
          :'拆解、知识库、反推与类型库已全部同步就绪';
      toast(`客户端已更新并重启！${detail}`);
    }
  }catch{}
  try{const [status,novels,routing]=await Promise.all([api.get('/status'),api.get('/novels'),api.get('/config/routing').catch(()=>null)]);state.status=status;state.novels=novels.novels||[];$('#statusConnection').innerHTML='<span class="status-dot"></span>后端已连接';const rModel=routing?.current?.model;const rName=typeof rModel==='string'?rModel:rModel?.model;$('#statusModel').textContent=routing?.valid&&rName?`模型：${rName}`:(status.config_valid?'API 配置已保存':'API 待配置');refreshHeader();}catch(error){$('#statusConnection').innerHTML='<span class="status-dot offline"></span>后端未连接';fail(error);}renderPanel();
}
window.addEventListener('hashchange',navigate);window.addEventListener('studio:created',()=>{api.get('/novels').then(r=>{state.novels=r.novels||[];refreshHeader();}).catch(fail);});
bootstrap();navigate();
let restartInProgress=false;
async function triggerUpdateAndRestart(force=false,pullGit=true){
  if(restartInProgress)return;
  restartInProgress=true;
  const dlg=modal('一键更新并重启客户端',`<div class="stack" style="gap:10px" id="restartStatusBox">
    <p style="margin:0">${force?'正在安全跳过等待并原地重启客户端（重启后会在后台自动同步全部拆解、知识库、反推与 35 大类资料）…':'正在检查更新并准备原地重启（重启后自动刷新拆解、知识库、反推与全部 35 大类资料，无需手动 Ctrl+F5）…'}</p>
    <div class="muted" id="restartSubStatus" style="font-size:12px">步骤 1/3：校验后台任务与同步更新…</div>
  </div>`,'<button class="secondary" data-close-modal id="btnCancelRestartDlg">后台等待</button>');
  const subEl=$('#restartSubStatus',dlg);
  const setModalButtons=html=>{
    const ft=dlg.querySelector('#modalFooter')||dlg.querySelector('.modal-footer');
    if(ft)ft.innerHTML=html;
  };
  const bindRefreshOnly=()=>{
    const btn=$('#btnRefreshMaterialsOnly',dlg);
    if(!btn)return;
    btn.onclick=ev=>busy(ev.currentTarget,async()=>{
      const summary=await api.post('/runtime/refresh-all',{});
      dlg.close();
      toast(`已直接刷新全量资料：技法重整 ${summary.reclassified_count||0} 条 · 类型库 ${summary.synced_types_count||0} 个 · 反推 ${summary.reverse_clusters||0} 项`);
      refreshGitStatus();
      navigate();
    });
  };
  try{
    const resp=await fetch('/api/runtime/update-and-restart',{
      method:'POST',
      headers:{'Content-Type':'application/json','X-Studio-Source':pageSource},
      body:JSON.stringify({pull_git:force?false:pullGit,force}),
    });
    const payload=await resp.json().catch(()=>({}));
    if(!resp.ok){
      restartInProgress=false;
      if(resp.status===409&&payload.busy&&!force){
        $('#restartStatusBox',dlg).innerHTML=`<p class="error" style="margin:0">${esc(payload.error||'当前有后台任务或 GitHub 推送正在运行')}</p>
          <p class="muted" style="margin:0;font-size:12px">你可以等待当前任务自动完成，或直接跳过等待立即重启（已完成拆解批次进度不会丢失，GitHub 快照会在重启后继续自动同步）。</p>`;
        setModalButtons('<button class="secondary" data-close-modal>先等等</button><button class="secondary" id="btnRefreshMaterialsOnly">仅刷新资料</button><button class="button" id="btnForceRestartNow">跳过等待并立即重启</button>');
        bindRefreshOnly();
        $('#btnForceRestartNow',dlg).onclick=()=>{dlg.close();triggerUpdateAndRestart(true,false);};
        return;
      }
      $('#restartStatusBox',dlg).innerHTML=`<p class="error" style="margin:0">${esc(payload.error||'更新重启请求失败')}</p>
        <p class="muted" style="margin:0;font-size:12px">你也可以直接点「仅刷新资料」原地同步全部书库，或强制立即重载。</p>`;
      setModalButtons('<button class="secondary" data-close-modal>关闭</button><button class="secondary" id="btnRefreshMaterialsOnly">仅刷新资料</button><button class="button" id="btnRetryForceRestart">重试立即重启</button>');
      bindRefreshOnly();
      $('#btnRetryForceRestart',dlg).onclick=()=>{dlg.close();triggerUpdateAndRestart(true,false);};
      return;
    }
    const oldBootId=payload.boot_id||'';
    const note=payload.git_note||'正在以新版代码重启服务';
    if(subEl)subEl.textContent=`步骤 2/3：${note}，等待新版服务就绪…`;
    const startedAt=Date.now();
    const deadline=startedAt+90000;
    let readyData=null;
    while(Date.now()<deadline){
      await new Promise(r=>setTimeout(r,450));
      const sec=Math.max(1,Math.floor((Date.now()-startedAt)/1000));
      if(subEl)subEl.textContent=`步骤 2/3：${note}，等待新版服务就绪（已等待 ${sec} 秒）…`;
      try{
        const ping=await fetch('/api/runtime?_t='+Date.now(),{cache:'no-store'});
        if(ping.ok){
          const rt=await ping.json();
          if((oldBootId&&rt.boot_id&&rt.boot_id!==oldBootId)||(rt.source_sha256&&rt.source_sha256!==pageSource)){
            readyData=rt;
            break;
          }
        }
      }catch{/* Server is restarting and momentarily closed */}
    }
    if(readyData){
      if(subEl)subEl.textContent='步骤 3/3：新版客户端已就绪，正在自动无缓存重载页面…';
      try{sessionStorage.setItem('studio_just_updated',JSON.stringify(readyData.post_update_summary||{ok:true}));}catch{}
      setTimeout(()=>{location.replace(location.pathname+'?_v='+Date.now()+location.hash);},250);
      return;
    }
    restartInProgress=false;
    if(subEl)subEl.innerHTML='<span class="error">等待新版服务响应超时；如客户端终端已退出，请双击桌面快捷方式重新打开，或点击下方直接重载页面。</span>';
    setModalButtons('<button class="secondary" data-close-modal>关闭</button><button class="button" id="btnReloadPageNow">直接刷新页面</button>');
    $('#btnReloadPageNow',dlg).onclick=()=>location.replace(location.pathname+'?_v='+Date.now()+location.hash);
  }catch(error){
    restartInProgress=false;
    if(subEl)subEl.innerHTML=`<span class="error">操作中断：${esc(error.message||String(error))}</span>`;
    setModalButtons('<button class="secondary" data-close-modal>关闭</button><button class="button" id="btnReloadPageNow">刷新页面</button>');
    $('#btnReloadPageNow',dlg).onclick=()=>location.replace(location.pathname+'?_v='+Date.now()+location.hash);
  }
}
async function refreshGitStatus(){
  const button=$('#statusGit');
  try {
    const status=await api.get('/repository');
    const changed=Boolean(status.running_source_sha256 && pageSource!==status.running_source_sha256);
    const needRestart=Boolean(status.restart_required);
    button.dataset.reload=String(changed);
    button.dataset.restart=String(!changed && needRestart);
    const names={disabled:'GitHub 未启用',pending:'GitHub 待同步',syncing:'GitHub 同步中',synced:'GitHub 已同步',error:'GitHub 同步未完成'};
    button.textContent=changed?'页面有新版 · 点击载入':needRestart?'工作流已更新 · 点此重启':names[status.state]||'GitHub 待检查';
    button.title=changed?'后台已切换新版，点击立即无缓存重载。':needRestart?'检测到新代码，点击一键更新并重启客户端。':status.error||status.message;
    if(btnUpdateRestart){
      btnUpdateRestart.classList.toggle('has-update',changed||needRestart);
      btnUpdateRestart.innerHTML=`${icon('refresh')}<span>${changed?'载入新版':needRestart?'有新版 · 重启':'更新并重启'}</span>`;
    }
  }catch{button.textContent='GitHub 状态待检查';}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden) refreshGitStatus();});
refreshGitStatus();setInterval(()=>{if(!document.hidden)refreshGitStatus();},5000);
