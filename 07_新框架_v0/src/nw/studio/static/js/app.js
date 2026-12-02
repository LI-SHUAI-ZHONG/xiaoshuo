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
$('#btnSidebarToggle').onclick=()=>toggleSidebar();
$('#btnThemeToggle').onclick=()=>{persist({theme:store.theme==='dark'?'light':'dark'});document.documentElement.dataset.theme=store.theme;};
$('#statusPanel').onclick=()=>togglePanel();
const pageSource = document.querySelector('meta[name="studio-source"]').content;
$('#statusGit').onclick=()=>{if($('#statusGit').dataset.reload==='true') location.reload(); else location.hash='#/settings';};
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
async function bootstrap(){try{const [status,novels,routing]=await Promise.all([api.get('/status'),api.get('/novels'),api.get('/config/routing').catch(()=>null)]);state.status=status;state.novels=novels.novels||[];$('#statusConnection').innerHTML='<span class="status-dot"></span>后端已连接';const rModel=routing?.current?.model;const rName=typeof rModel==='string'?rModel:rModel?.model;$('#statusModel').textContent=routing?.valid&&rName?`模型：${rName}`:(status.config_valid?'API 配置已保存':'API 待配置');refreshHeader();}catch(error){$('#statusConnection').innerHTML='<span class="status-dot offline"></span>后端未连接';fail(error);}renderPanel();}
window.addEventListener('hashchange',navigate);window.addEventListener('studio:created',()=>{api.get('/novels').then(r=>{state.novels=r.novels||[];refreshHeader();}).catch(fail);});
bootstrap();navigate();
async function refreshGitStatus(){
  const button=$('#statusGit');
  try {
    const status=await api.get('/repository');
    const changed=Boolean(status.running_source_sha256 && pageSource!==status.running_source_sha256);
    button.dataset.reload=String(changed);
    const names={disabled:'GitHub 未启用',pending:'GitHub 待同步',syncing:'GitHub 同步中',synced:'GitHub 已同步',error:'GitHub 同步未完成'};
    button.textContent=changed?'页面有新版 · 重新载入':status.restart_required?'工作流已更新 · 请重启':names[status.state]||'GitHub 待检查';
    button.title=changed?'后台已切换版本。保留需要的输入后，点击载入新版页面。':status.error||status.message;
  }catch{button.textContent='GitHub 状态待检查';}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden) refreshGitStatus();});
refreshGitStatus();setInterval(()=>{if(!document.hidden)refreshGitStatus();},5000);
