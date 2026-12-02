import {api,enc} from '../api.js';
import {$,$$,esc,empty,loading,drawer,modal,busy,toast,fail} from '../ui.js';

const FEASIBILITY_LABEL={high:'高可行',medium:'中（受限/首扫）',low:'低'};
const FEASIBILITY_CLASS={high:'green',medium:'amber',low:''};
const VERIFY_LABEL={verified:'已拆文验证',pending_deconstruction:'待拆文验证',unconfirmed:'待复核'};
const VERIFY_CLASS={verified:'green',pending_deconstruction:'amber',unconfirmed:''};

const SEARCH_GENRES=[
  ['','全部题材'],
  ['GENRE_XUANHUAN','玄幻'],['GENRE_XIANXIA','仙侠'],['GENRE_WUXIA','武侠'],
  ['GENRE_QIHUAN','奇幻'],['GENRE_DUSHI','都市'],['GENRE_LISHI','历史'],
  ['GENRE_KEHUAN','科幻'],['GENRE_MOSHI','末世'],['GENRE_XUANYI','悬疑'],
  ['GENRE_LINGYI','灵异'],['GENRE_QINGXIAOSHUO','轻小说'],['GENRE_ZHUTIAN','诸天'],
  ['GENRE_YANQING','言情'],['GENRE_ZHONGDIAN','种田'],['GENRE_QUANMOU','权谋'],
  ['GENRE_YOUXI','游戏'],
];

export async function render(ctx){
  let data=null;
  let tab=['search','collect','aggregate','topics','playbooks'].includes(ctx.params.get('tab'))?ctx.params.get('tab'):'search';
  let platformFilter=ctx.params.get('platform')||'';
  let diffResult=null;
  let fetchNote='';
  let recScale='long',recExp='beginner',recGenre='',recList=null;
  let searchState={
    query:'',
    source:'local',
    genre:'',
    status:'',
    full_only:false,
    sort:'click',
    page:1,
    result:null,
    selected:new Set(),
    loading:false,
  };
  const sendableBooks=new Map();
  const batchGroups=new Map();
  let sendableSeq=0;
  let batchSeq=0;

  function registerSendBook(item){
    const key=`sb-${++sendableSeq}`;
    sendableBooks.set(key,item);
    return key;
  }

  function registerBatchGroup(items){
    const key=`bg-${++batchSeq}`;
    batchGroups.set(key,items);
    return key;
  }

  function stagingActionHtml(item,{label='进待拆解',reverseLabel='进待反推',compact=false}={}){
    const key=registerSendBook(item);
    const st=item?.staging;
    const style=compact?'padding:2px 8px;font-size:11.5px':'';
    const decompBtn=st?.has_decomposition
      ?`<a class="tag green" href="#/staging/${enc(st.book_id)}?view=materials" title="已拆解完成，查看拆书报告">已拆解</a>`
      :(st?.book_id&&['pending','running'].includes(st.job_status)
        ?`<a class="tag blue" href="#/staging/${enc(st.book_id)}?view=jobs">拆解中</a>`
        :`<button type="button" class="${compact?'secondary':'secondary'}" style="${style}" data-send-book="${esc(key)}" data-send-target="decomp">${esc(label)}</button>`);
    const revBtn=`<button type="button" class="ghost" style="${style};border:1px solid var(--border)" data-send-book="${esc(key)}" data-send-target="reverse">${esc(reverseLabel)}</button>`;
    return `<span class="row wrap" style="gap:5px;display:inline-flex">${decompBtn}${revBtn}</span>`;
  }

  function batchSendButtonsHtml(items,{labelDecomp='一键全部进待拆解',labelReverse='一键全部进待反推',compact=false}={}){
    const list=Array.isArray(items)?items.filter(x=>x&&x.title):[];
    if(!list.length)return '';
    const key=registerBatchGroup(list);
    const st=compact?'padding:4px 10px;font-size:12px':'';
    return `<span class="row wrap" style="gap:6px;display:inline-flex">
      <button type="button" class="button" style="${st}" data-batch-send="${esc(key)}" data-batch-target="decomp">${esc(labelDecomp)}（${list.length}）</button>
      <button type="button" class="secondary" style="${st}" data-batch-send="${esc(key)}" data-batch-target="reverse">${esc(labelReverse)}（${list.length}）</button>
    </span>`;
  }

  async function runBatchSend(items,target,btn){
    const targetName=target==='reverse'?'待反推仓库':'待拆解仓库';
    const init=await api.post('/radar/batch-send',{items,target,max_chapters:500,background:true});
    let res=init;
    if(init.async&&init.task){
      toast(`已在后台启动批量送入${targetName}（${items.length} 本），切换其他板块不会中断`);
      res=await api.waitTask(init.task.id);
      if(!ctx.alive())return;
    }
    const okList=(res.results||[]).filter(r=>r.ok);
    const failList=(res.results||[]).filter(r=>!r.ok);
    toast(`批量送入${targetName}完成：新入库 ${res.imported||0} 本${res.matched_local?`（本地整本命中 ${res.matched_local} 本）`:''} · 已存在 ${res.duplicates||0} 本 · 需补正文 ${res.needs_manual||0} 本`);
    modal(`批量送入${targetName}结果`,
      `<div class="stack" style="gap:10px">
        <div class="row wrap" style="gap:8px">
          <span class="tag green">新入库 ${res.imported||0} 本</span>
          ${res.matched_local?`<span class="tag blue">匹配本地整本 ${res.matched_local} 本</span>`:''}
          <span class="tag">已存在 ${res.duplicates||0} 本</span>
          <span class="tag amber">需手动补正文 ${res.needs_manual||0} 本</span>
        </div>
        ${okList.length?`<div><strong>已成功进入${targetName}：</strong><ul style="margin:4px 0 0 18px;font-size:12px">${okList.slice(0,20).map(r=>`<li>《${esc(r.title)}》${r.matched_local_file?` · 本地整本（${esc(r.matched_local_file)}）`:(r.chapters_fetched?` · 抓公开免费章 ${r.chapters_fetched} 章`:'')}</li>`).join('')}</ul></div>`:''}
        ${failList.length?`<div class="notice warning" style="margin:0"><strong>以下书目因无公开直链或触发平台 VIP/登录墙，请配置「本地整本目录」或单本手动上传 TXT：</strong><ul style="margin:4px 0 0 18px;font-size:12px">${failList.slice(0,12).map(r=>`<li>《${esc(r.title)}》：${esc(r.reason||'需手动导入正文')}</li>`).join('')}</ul></div>`:''}
      </div>`,
      `<button class="secondary" data-close-modal>关闭</button><a class="button" href="#/${target==='reverse'?'reverse':'staging'}" id="gotoTargetHubAfterBatch">前往${target==='reverse'?'反推库':'拆解库'} →</a>`);
    $('#gotoTargetHubAfterBatch')?.addEventListener('click',()=>$('#modalBackdrop')?.close());
    await load();
  }

  function bindSendButtons(scope=document){
    $$('[data-send-book]',scope).forEach(btn=>{
      btn.onclick=e=>{
        e.preventDefault();
        const item=sendableBooks.get(btn.dataset.sendBook);
        const target=btn.dataset.sendTarget||'decomp';
        if(item)openSendToStagingModal(item,target);
      };
    });
    $$('[data-batch-send]',scope).forEach(btn=>{
      btn.onclick=e=>{
        e.preventDefault();
        const items=batchGroups.get(btn.dataset.batchSend)||[];
        const target=btn.dataset.batchTarget||'decomp';
        if(items.length)busy(btn,()=>runBatchSend(items,target,btn));
      };
    });
  }

  function openLocalDirModal(){
    const cur=data?.local_txt_dir||'';
    modal('配置本地免费全本小说目录（支持 .txt / .md / .epub）',
      `<div class="stack" style="gap:10px">
        <p class="muted" style="margin:0">填好本机小说文件夹路径（例如 <code>D:\\小说下载</code>）后：1）在「全量搜书」可直接全量扫描检索该目录下的 <code>.txt</code> / <code>.md</code> / <code>.epub</code> 全本并一键送拆解/反推；2）从公版库或公开直链下载的免费全本也会自动保存一份到该目录；3）榜单书目送拆解时会优先同名匹配此目录中的全本。</p>
        <label class="field"><span>本地小说文件夹绝对路径（留空则关闭）</span>
          <input id="radarLocalDirInput" value="${esc(cur)}" placeholder="例如：D:\\小说下载">
        </label>
      </div>`,
      `<button class="secondary" data-close-modal>取消</button><button class="button" id="saveRadarLocalDir">保存目录并刷新</button>`);
    $('#saveRadarLocalDir').onclick=ev=>busy(ev.currentTarget,async()=>{
      const val=$('#radarLocalDirInput')?.value||'';
      const res=await api.post('/radar/settings',{local_txt_dir:val});
      data.local_txt_dir=res.local_txt_dir||'';
      $('#modalBackdrop').close();
      toast(data.local_txt_dir?`已绑定本地全本目录：${data.local_txt_dir}`:'已清空本地全本目录');
      searchState.result=null;
      await load();
    });
  }

  function bytesToBase64(buf){
    const bytes=new Uint8Array(buf);
    let bin='';
    const chunk=0x8000;
    for(let i=0;i<bytes.length;i+=chunk){
      bin+=String.fromCharCode(...bytes.subarray(i,i+chunk));
    }
    return btoa(bin);
  }

  function openSendToStagingModal(item,target='decomp'){
    const targetName=target==='reverse'?'待反推仓库':'待拆解仓库';
    const hasUrl=Boolean((item.local_path||'').trim())||Boolean((item.download_url||'').trim())||Boolean((item.book_url||'').trim())||Boolean(data?.local_txt_dir);
    let mode=hasUrl?'fetch':'paste';
    let fallbackNotice='';
    let localFileText='';
    let localEpubB64='';
    const typesList=Array.isArray(item.mapped_type_ids)?item.mapped_type_ids:[];
    const renderBody=()=>{
      const body=`<div class="stack" style="gap:12px">
        <div class="notice" style="margin:0;font-size:13px">
          <strong>《${esc(item.title||'')}》</strong>${item.author?` · ${esc(item.author)}`:''}${item.platform_name||item.platform?` · <span class="tag">${esc(item.platform_name||item.platform)}</span>`:''} · 目标：<span class="tag ${target==='reverse'?'amber':'blue'}">${esc(targetName)}</span>
          ${typesList.length?`<div style="margin-top:6px">已自动匹配类型：${typesList.map(t=>`<span class="tag blue">${esc(t)}</span>`).join(' ')}</div>`:'<div class="muted" style="margin-top:6px">暂未自动映射到标准类型，可在仓库中确认分类。</div>'}
          ${item.local_path?`<div class="muted" style="margin-top:4px">📦 已命中本地整本：<code>${esc(item.local_path)}</code></div>`:(data?.local_txt_dir?`<div class="muted" style="margin-top:4px">本地全本目录：<code>${esc(data.local_txt_dir)}</code>（下载后自动同步保存）</div>`:'')}
          ${item.download_url?`<div class="muted" style="margin-top:4px;word-break:break-all">🌐 公版全本直链：${esc(item.download_url)}</div>`:''}
          ${item.book_url&&item.book_url!==item.download_url?`<div class="muted" style="margin-top:4px;word-break:break-all">公开页：${esc(item.book_url)}</div>`:''}
        </div>
        ${fallbackNotice?`<p class="notice warning" style="margin:0">${esc(fallbackNotice)}</p>`:''}
        <div class="tabs corpus-tabs" id="radarSendTabs">
          <button type="button" data-send-mode="fetch" class="${mode==='fetch'?'active':''}">自动获取（本地全本/公版直下/公开章）</button>
          <button type="button" data-send-mode="file" class="${mode==='file'?'active':''}">上传本地 TXT / MD / EPUB</button>
          <button type="button" data-send-mode="paste" class="${mode==='paste'?'active':''}">直接粘贴正文</button>
        </div>
        <div id="radarSendModeBox" class="stack" style="gap:10px">
          ${mode==='fetch'?`
            <label class="field"><span>公开下载链接 / 书籍页（已命中本地全本则直读；公版直链一键下全本；商业站抓公开免费章）</span>
              <input id="radarSendUrl" value="${esc(item.download_url||item.book_url||'')}" placeholder="https://...">
            </label>
            <label class="field"><span>最多抓取公开章节数（全本纯文本/EPUB 不受此限制）</span>
              <select id="radarSendMaxCh">
                <option value="500" selected>全部公开免费章（最多 500 章，遇 VIP/登录即停）</option>
                <option value="120">最多前 120 章</option>
                <option value="50">最多前 50 章</option>
                <option value="20">最多前 20 章</option>
                <option value="12">前 12 章</option>
              </select>
            </label>
            ${data?.local_txt_dir&&!item.local_path?`<label class="check-row" style="margin:0"><input type="checkbox" id="radarSaveLocalChk" checked> <span>在线下载后同步保存整本到 <code>${esc(data.local_txt_dir)}</code></span></label>`:''}
          `:mode==='file'?`
            <label class="field"><span>选择本地小说文件（支持 .txt / .md / .epub 整本，自动解析章节并绑定书名与类型）</span>
              <input type="file" id="radarSendFile" accept=".txt,.md,.epub,text/plain,text/markdown,application/epub+zip">
            </label>
            <label class="field"><span>TXT/MD 文件编码（EPUB 自动识别）</span>
              <select id="radarSendEnc"><option value="utf-8">UTF-8</option><option value="gb18030">GB18030 / GBK</option></select>
            </label>
          `:`
            <label class="field"><span>粘贴小说正文（自动补全书名信息与映射类型）</span>
              <textarea id="radarSendText" rows="8" placeholder="第1章 ...&#10;粘贴正文内容..."></textarea>
            </label>
          `}
        </div>
        <div class="row wrap" style="gap:14px">
          <label class="check-row" style="margin:0"><input type="checkbox" id="radarSendJump"> <span>入库后跳转到${target==='reverse'?'反推库':'拆解库'}</span></label>
        </div>
        <div id="radarSendStatus" role="status" class="muted" style="font-size:12px"></div>
      </div>`;
      modal(`送入${targetName}`,body,
        `<button class="secondary" data-close-modal>取消</button><button class="button" id="confirmRadarSend">确认送入${esc(targetName)}</button>`);

      $$('#radarSendTabs [data-send-mode]').forEach(b=>b.onclick=()=>{
        mode=b.dataset.sendMode;
        renderBody();
      });

      $('#radarSendFile')?.addEventListener('change',async e=>{
        const f=e.target.files?.[0];
        if(!f)return;
        try{
          if(f.size>64*1024*1024)throw new Error('文件超过 64 MiB');
          const buf=await f.arrayBuffer();
          if(f.name.toLowerCase().endsWith('.epub')){
            localEpubB64=bytesToBase64(buf);
            localFileText='';
            $('#radarSendStatus').textContent=`已载入 EPUB「${f.name}」（${(f.size/1024/1024).toFixed(2)} MB），点击右下角按钮将自动解包章节送入${targetName}。`;
          }else{
            localEpubB64='';
            const encName=$('#radarSendEnc')?.value||'utf-8';
            localFileText=new TextDecoder(encName,{fatal:true}).decode(buf);
            $('#radarSendStatus').textContent=`已读取「${f.name}」（约 ${localFileText.length} 字），点击右下角按钮即可送入${targetName}。`;
          }
        }catch(err){
          localFileText='';
          localEpubB64='';
          $('#radarSendStatus').textContent=`读取失败：${err.message}`;
        }
      });

      $('#confirmRadarSend').onclick=ev=>busy(ev.currentTarget,async()=>{
        const jump=Boolean($('#radarSendJump')?.checked);
        const inputUrl=(mode==='fetch'?($('#radarSendUrl')?.value||''):(item.book_url||'')).trim();
        const payload={
          title:item.title,
          author:item.author||'',
          platform:item.platform_id||item.platform||item.platform_name||'',
          genre_raw:item.genre_raw||item.genre||'',
          mapped_type_ids:typesList,
          desc_text:item.desc_text||'',
          book_url:item.book_url||inputUrl,
          download_url:item.download_url||(mode==='fetch'&&/\.(txt|md|epub)(\?|$)|wikisource\.org/i.test(inputUrl)?inputUrl:''),
          local_path:mode==='fetch'?(item.local_path||''):'',
          save_to_local:Boolean($('#radarSaveLocalChk')?.checked??true),
          target,
          auto_decompose:false,
        };
        if(mode==='fetch'){
          payload.mode='fetch';
          payload.max_chapters=Number($('#radarSendMaxCh')?.value||500);
        }else if(mode==='file'){
          if(!localFileText.trim()&&!localEpubB64){
            const f=$('#radarSendFile')?.files?.[0];
            if(!f)throw new Error('请先选择本地 TXT / MD / EPUB 文件');
            const buf=await f.arrayBuffer();
            if(f.name.toLowerCase().endsWith('.epub')){
              localEpubB64=bytesToBase64(buf);
            }else{
              const encName=$('#radarSendEnc')?.value||'utf-8';
              localFileText=new TextDecoder(encName,{fatal:true}).decode(buf);
            }
          }
          if(localEpubB64){
            payload.mode='epub';
            payload.epub_base64=localEpubB64;
          }else{
            payload.mode='text';
            payload.text=localFileText;
          }
        }else{
          const txt=String($('#radarSendText')?.value||'').trim();
          if(!txt)throw new Error('请先粘贴正文');
          payload.mode='text';
          payload.text=txt;
        }

        const res=await api.post('/radar/send-to-staging',payload);
        if(!res.ok&&res.needs_manual_text){
          fallbackNotice=res.reason||'未能自动抓取公开免费章节，已切换为手动上传/粘贴模式。';
          mode='file';
          renderBody();
          return;
        }
        if($('#modalBackdrop')?.open)$('#modalBackdrop').close();
        if($('#drawer')?.open)$('#drawer').close();
        const localMsg=res.matched_local_file?`（已读取本地整本：${res.matched_local_file}）`:'';
        const savedMsg=res.saved_local_path?`（已同步保存到 ${res.saved_local_path}）`:'';
        const chMsg=res.chapters_fetched>0?`（抓取 ${res.chapters_fetched} 章${res.stopped_at_vip?'，遇 VIP 已自动停止':''}）`:'';
        toast(`《${item.title}》已送入${targetName}${localMsg}${savedMsg}${chMsg}${res.auto_typed?'，已自动确认类型':''}`);
        if(jump&&res.next_hash){
          location.hash=res.next_hash;
          return;
        }
        searchState.result=null;
        await load();
      }).catch(fail);
    };
    renderBody();
  }

  ctx.sidebar('全量搜书与扫榜雷达',[
    ['radar?tab=search','全量搜书与免费全本','spark'],
    ['radar?tab=collect','扫榜采集与万能导入','layers'],
    ['radar?tab=aggregate','跨榜聚合与趋势差分','layers'],
    ['radar?tab=topics','选题决策与拆解验证','book'],
    ['radar?tab=playbooks','赚钱平台与榜单规则','shield'],
    ['staging','进入拆解库','decompose'],
    ['reverse','进入反推库','reverse'],
    ['atlas','对照类型图鉴','atlas'],
  ],'<strong>全量搜书 + 免费全本闭环</strong>支持检索本地目录（.txt/.md/.epub）、公版免费全本直下（古登堡/维基文库）及七猫/起点公开书库，一键下载保存到本地并送入待拆解/待反推仓库。');

  async function load(){
    const q=platformFilter?`?platform=${enc(platformFilter)}`:'';
    data=await api.get(`/radar${q}`,ctx.signal);
    if(!ctx.alive())return;
    if(tab==='search'&&!searchState.result){
      const initSource=data.local_txt_dir?'local':'snapshots';
      searchState.source=initSource;
      try{
        searchState.result=await api.post('/radar/search',{
          query:searchState.query,
          source:initSource,
          genre:searchState.genre,
          status:searchState.status,
          full_only:searchState.full_only,
          sort:searchState.sort,
          page:searchState.page,
          page_size:30,
        });
      }catch(_err){}
      if(!ctx.alive())return;
    }
    paint();
  }

  function paint(){
    const snaps=data.snapshots||[];
    const agg=data.aggregation||{snapshot_count:0,skipped_duplicates:[],platforms:[]};
    const topics=data.topics||[];
    const platforms=data.platforms||[];
    ctx.content.innerHTML=`<div class="page">
      <div class="page-heading">
        <div>
          <div class="eyebrow">FULL-CATALOG SEARCH · FREE FULL-NOVEL LIBRARY · MARKET RADAR</div>
          <h1>全量搜书与扫榜雷达</h1>
          <p class="page-description">全量检索本地免费全本（.txt/.md/.epub）+ 公版全本一键直下 + 公开书库/榜单筛选 → 批量送入待拆解仓库与待反推仓库</p>
        </div>
        <div class="row wrap">
          <select id="radarPlatformFilter" aria-label="按平台筛选">
            <option value="">全部平台</option>
            ${platforms.map(p=>`<option value="${esc(p.id)}" ${platformFilter===p.id?'selected':''}>${esc(p.name)}（${esc(p.full_name)}）</option>`).join('')}
          </select>
          <button type="button" class="secondary" id="btnConfigLocalDir">${data.local_txt_dir?`本地目录（${data.local_library_count||0} 本）`:'配置本地全本目录'}</button>
          <a class="secondary" href="#/staging">去拆解库</a>
          <a class="secondary" href="#/reverse">去反推库</a>
        </div>
      </div>

      <div class="row wrap corpus-toolbar">
        ${data.local_txt_dir?`<span class="tag green" title="${esc(data.local_txt_dir)}">📦 本地书库：${esc(data.local_txt_dir)}（${data.local_library_count||0} 本）</span>`:'<span class="tag amber">未配置本地全本目录（点击右上角绑定）</span>'}
        <span class="tag blue">已存榜单快照 ${snaps.length} 份</span>
        <span class="tag">覆盖平台 ${(agg.platforms||[]).length} 个</span>
        <span class="tag green">已验证选题 ${topics.filter(t=>t.verification_status==='verified').length}</span>
      </div>

      <div class="tabs corpus-tabs">
        ${[['search','🔍 全量搜书与免费全本'],['collect','扫榜采集与万能导入'],['aggregate','跨榜聚合与趋势差分'],['topics','选题决策与拆解验证'],['playbooks','赚钱平台与榜单规则库']].map(([id,label])=>
          `<button data-radar-tab="${id}" class="${tab===id?'active':''}">${label}</button>`
        ).join('')}
      </div>
      <div id="radarTabBody"></div>
    </div>`;

    $('#radarPlatformFilter').onchange=e=>{
      platformFilter=e.target.value;
      load().catch(fail);
    };
    $('#btnConfigLocalDir').onclick=()=>openLocalDirModal();
    $$('[data-radar-tab]').forEach(btn=>btn.onclick=()=>{
      tab=btn.dataset.radarTab;
      $$('[data-radar-tab]').forEach(t=>t.classList.toggle('active',t===btn));
      paintTab();
    });
    paintTab();
  }

  function paintTab(){
    if(tab==='search') paintSearch();
    else if(tab==='collect') paintCollect();
    else if(tab==='aggregate') paintAggregate();
    else if(tab==='playbooks') paintPlaybooks();
    else paintTopics();
  }

  async function runCatalogSearch(override={}){
    Object.assign(searchState,override);
    searchState.loading=true;
    searchState.selected=new Set();
    paintSearch();
    try{
      const res=await api.post('/radar/search',{
        query:searchState.query,
        source:searchState.source,
        genre:searchState.genre,
        status:searchState.status,
        full_only:searchState.full_only,
        sort:searchState.sort,
        page:searchState.page,
        page_size:30,
      });
      if(!ctx.alive())return;
      searchState.result=res;
    }finally{
      searchState.loading=false;
      if(ctx.alive())paintSearch();
    }
  }

  function paintSearch(){
    const sources=data.search_sources||[
      {id:'all',name:'全部可用源'},
      {id:'local',name:'本地免费全本库'},
      {id:'public_full',name:'公版免费全本（可直下）'},
      {id:'qimao',name:'七猫免费书库'},
      {id:'qidian',name:'起点公开检索'},
      {id:'snapshots',name:'已采榜单总库'},
    ];
    const res=searchState.result;
    const entries=res?.entries||[];
    const notes=res?.source_notes||[];
    const fullReadyEntries=entries.filter(e=>e.can_download_full);
    const selectedEntries=entries.filter((_,idx)=>searchState.selected.has(idx));

    const availBadge=e=>{
      if(e.availability==='local_full'){
        return `<span class="tag green">📦 本地全本${e.file_ext?` ${esc(e.file_ext)}`:''}</span>${e.file_size_mb?` <small class="muted">${e.file_size_mb} MB</small>`:''}`;
      }
      if(e.availability==='public_full'){
        return `<span class="tag blue">🌐 公版全本可直下</span>`;
      }
      return `<span class="tag amber">📖 公开目录/试读</span>`;
    };

    $('#radarTabBody').innerHTML=`<div class="stack">
      <section class="card stack">
        <div class="row spread wrap">
          <div>
            <h3>全量搜书雷达（支持本地全本 + 公版直下 + 公开书库多维筛选）</h3>
            <p class="muted" style="margin:4px 0 0">商业网文平台严格遵守合规原则不破解字体加密或 VIP 付费墙；优先检索您的本地免费全本目录（<code>${esc(data.local_txt_dir||'未配置')}</code>）与公版免费全本库（古登堡 / 中文维基文库），且商业站检索结果若在本地存在同名整本将自动升级为「📦 本地全本可直拆」。</p>
          </div>
          <div class="row wrap" style="gap:6px">
            <button type="button" class="secondary" id="btnQuickLocalScan">🔄 仅扫本地全本目录</button>
            <button type="button" class="secondary" id="btnQuickPublicFull">🌐 浏览公版免费全本</button>
          </div>
        </div>

        <form id="radarSearchForm" class="stack" style="gap:10px">
          <div class="row wrap" style="gap:8px;align-items:flex-end">
            <label class="field" style="flex:2;min-width:220px"><span>书名 / 作者 / 题材关键词（留空则按筛选条件全量浏览）</span>
              <input id="radarSearchQuery" value="${esc(searchState.query)}" placeholder="例如：凡人修仙传 / 西游记 / 三国 / 诡秘 / 修仙">
            </label>
            <label class="field" style="min-width:170px"><span>检索来源</span>
              <select id="radarSearchSource">
                ${sources.map(s=>`<option value="${esc(s.id)}" ${searchState.source===s.id?'selected':''}>${esc(s.name)}</option>`).join('')}
              </select>
            </label>
            <label class="field" style="min-width:120px"><span>题材</span>
              <select id="radarSearchGenre">
                ${SEARCH_GENRES.map(([gid,gname])=>`<option value="${esc(gid)}" ${searchState.genre===gid?'selected':''}>${esc(gname)}</option>`).join('')}
              </select>
            </label>
            <label class="field" style="min-width:120px"><span>连载状态</span>
              <select id="radarSearchStatus">
                <option value="" ${searchState.status===''?'selected':''}>全部状态</option>
                <option value="completed" ${searchState.status==='completed'?'selected':''}>仅看已完结</option>
                <option value="ongoing" ${searchState.status==='ongoing'?'selected':''}>连载中</option>
              </select>
            </label>
            <button type="submit" class="button" ${searchState.loading?'disabled':''}>${searchState.loading?'搜索中…':'立即全量搜索'}</button>
          </div>
          <div class="row wrap" style="gap:14px;align-items:center">
            <label class="check-row" style="margin:0">
              <input type="checkbox" id="radarSearchFullOnly" ${searchState.full_only?'checked':''}>
              <span>仅看可直接获取全本（本地全本 + 公版可直下）</span>
            </label>
            <small class="muted">本地目录支持 <code>.txt</code> / <code>.md</code> / <code>.epub</code> 原生解析，下载的免费全本自动保存到 <code>${esc(data.local_txt_dir||'已配置的本地目录')}</code></small>
          </div>
        </form>

        <details class="details">
          <summary>🔗 公开免费全本直链一键下载到本地（支持公开 .txt / .md / .epub 下载直链或维基文库页面）</summary>
          <form id="radarDirectDlForm" class="row wrap" style="gap:8px;margin-top:10px;align-items:flex-end">
            <label class="field" style="flex:2;min-width:240px"><span>公开免费全本直链 URL</span>
              <input name="download_url" required placeholder="https://www.gutenberg.org/...txt 或 https://zh.wikisource.org/wiki/...">
            </label>
            <label class="field" style="flex:1;min-width:140px"><span>书名（可选，自动识别）</span>
              <input name="title" placeholder="例如：西游记">
            </label>
            <label class="field" style="min-width:150px"><span>下载后动作</span>
              <select name="target">
                <option value="decomp">保存到本地并进待拆解</option>
                <option value="reverse">保存到本地并进待反推</option>
                <option value="">仅保存到本地目录</option>
              </select>
            </label>
            <button type="submit" class="button">一键下载全本</button>
          </form>
        </details>
      </section>

      <section class="card stack">
        <div class="row spread wrap" style="gap:8px">
          <div class="row wrap" style="gap:6px;align-items:center">
            <h3 style="margin:0">搜索结果${res?`（本页 ${entries.length} 本 / 共命中 ${res.total||entries.length} 本 · 第 ${searchState.page} 页）`:''}</h3>
            ${notes.map(n=>`<span class="tag ${n.ok?'':'amber'}" title="${esc(n.note||'')}">${esc(n.source)}：${n.count}</span>`).join('')}
          </div>
          <div class="row wrap" style="gap:6px">
            ${selectedEntries.length?`
              <button type="button" class="button" id="btnBatchSelDecomp">选中批量进待拆解（${selectedEntries.length}）</button>
              <button type="button" class="secondary" id="btnBatchSelReverse">选中批量进待反推（${selectedEntries.length}）</button>
            `:(fullReadyEntries.length?batchSendButtonsHtml(fullReadyEntries,{labelDecomp:'本页全本全部进待拆解',labelReverse:'本页全本全部进待反推',compact:true}):'')}
          </div>
        </div>

        ${searchState.loading?loading():(entries.length?`<div class="table-wrap"><table class="data-table">
          <thead><tr>
            <th style="width:30px"><input type="checkbox" id="radarSelAllChk" ${selectedEntries.length===entries.length&&entries.length>0?'checked':''} aria-label="全选本页"></th>
            <th>书名 / 作者 / 简介</th>
            <th>来源与可获取方式</th>
            <th>题材映射</th>
            <th>状态 / 估算字数</th>
            <th>操作（下载 / 拆解 / 反推）</th>
          </tr></thead>
          <tbody>${entries.map((e,idx)=>{
            const isSel=searchState.selected.has(idx);
            const itemForSend={
              ...e,
              platform:e.platform||'custom',
              platform_name:e.platform_name||e.platform||'全量搜书',
              mapped_type_ids:e.mapped_type_ids||[],
            };
            return `<tr>
              <td><input type="checkbox" data-search-chk="${idx}" ${isSel?'checked':''}></td>
              <td>
                <strong>《${esc(e.title)}》</strong>${e.author?` <small class="muted">· ${esc(e.author)}</small>`:''}
                ${e.local_filename?`<br><small class="muted">文件：<code>${esc(e.local_filename)}</code></small>`:''}
                ${e.desc_text?`<br><small class="faint">${esc(e.desc_text.slice(0,85))}</small>`:''}
              </td>
              <td>
                <span class="tag">${esc(e.platform_name||e.platform)}</span><br>
                <div style="margin-top:4px">${availBadge(e)}</div>
              </td>
              <td>${esc(e.genre_raw||'—')}${(e.mapped_type_ids||[]).length?`<br><small class="muted">${esc(e.mapped_type_ids.join(', '))}</small>`:''}</td>
              <td>
                ${esc(e.status_text||'—')}
                ${e.words!=null?`<br><small class="muted">约 ${Math.round(e.words/10000*10)/10} 万字</small>`:''}
              </td>
              <td>
                <div class="row wrap" style="gap:5px">
                  ${stagingActionHtml(itemForSend,{label:e.availability==='local_full'?'直进待拆解':(e.availability==='public_full'?'下全本进拆解':'进待拆解'),reverseLabel:'进待反推',compact:true})}
                  ${e.download_url&&e.availability==='public_full'?`<button type="button" class="ghost" style="padding:2px 8px;font-size:11.5px;border:1px solid var(--border)" data-save-local-idx="${idx}">仅存本地</button>`:''}
                </div>
              </td>
            </tr>`;
          }).join('')}</tbody>
        </table></div>
        <div class="row spread wrap" style="margin-top:8px">
          <small class="muted">${notes.map(n=>n.note).filter(Boolean).join(' ｜ ')}</small>
          <div class="row" style="gap:8px">
            <button type="button" class="secondary" id="btnSearchPrev" ${searchState.page<=1?'disabled':''}>← 上一页</button>
            <span class="tag">第 ${searchState.page} 页</span>
            <button type="button" class="secondary" id="btnSearchNext" ${res?.has_next?'':'disabled'}>下一页 →</button>
          </div>
        </div>`:empty('未检索到匹配书目',data.local_txt_dir?`当前筛选下未找到结果。你可以切换「检索来源」为「公版免费全本」或「全部可用源」，或将合法下载的免费全本 .txt/.epub 放入 ${data.local_txt_dir} 后点「仅扫本地全本目录」。`:'请先点击右上角绑定本地免费全本目录（如 D:\\小说下载），或切换至「公版免费全本 / 七猫免费书库」检索。','','spark'))}
      </section>
    </div>`;

    $('#radarSearchForm').onsubmit=e=>{
      e.preventDefault();
      runCatalogSearch({
        query:($('#radarSearchQuery')?.value||'').trim(),
        source:$('#radarSearchSource')?.value||'all',
        genre:$('#radarSearchGenre')?.value||'',
        status:$('#radarSearchStatus')?.value||'',
        full_only:Boolean($('#radarSearchFullOnly')?.checked),
        page:1,
      }).catch(fail);
    };
    $('#btnQuickLocalScan').onclick=()=>runCatalogSearch({source:'local',query:'',genre:'',status:'',full_only:false,page:1}).catch(fail);
    $('#btnQuickPublicFull').onclick=()=>runCatalogSearch({source:'public_full',full_only:true,page:1}).catch(fail);

    $('#radarDirectDlForm')?.addEventListener('submit',e=>{
      e.preventDefault();
      busy(e.target.querySelector('button[type=submit]'),async()=>{
        const fd=new FormData(e.target);
        const dlRes=await api.post('/radar/download-local',{
          download_url:String(fd.get('download_url')||'').trim(),
          title:String(fd.get('title')||'').trim(),
          target:String(fd.get('target')||''),
        });
        if(!dlRes.ok)throw new Error(dlRes.reason||'下载失败');
        toast(`《${dlRes.title}》全本已保存到 ${dlRes.saved_local_path}${dlRes.book?' 并已入库':''}`);
        e.target.reset();
        searchState.result=null;
        await load();
      });
    });

    $('#radarSelAllChk')?.addEventListener('change',e=>{
      if(e.target.checked){
        searchState.selected=new Set(entries.map((_,i)=>i));
      }else{
        searchState.selected=new Set();
      }
      paintSearch();
    });
    $$('[data-search-chk]').forEach(chk=>{
      chk.onchange=()=>{
        const i=Number(chk.dataset.searchChk);
        if(chk.checked)searchState.selected.add(i);
        else searchState.selected.delete(i);
        paintSearch();
      };
    });
    $('#btnBatchSelDecomp')?.addEventListener('click',e=>busy(e.currentTarget,()=>runBatchSend(selectedEntries,'decomp',e.currentTarget)));
    $('#btnBatchSelReverse')?.addEventListener('click',e=>busy(e.currentTarget,()=>runBatchSend(selectedEntries,'reverse',e.currentTarget)));
    $$('[data-save-local-idx]').forEach(btn=>{
      btn.onclick=()=>busy(btn,async()=>{
        const item=entries[Number(btn.dataset.saveLocalIdx)];
        if(!item)return;
        const dlRes=await api.post('/radar/download-local',{
          title:item.title,
          author:item.author||'',
          platform:item.platform||'public_full',
          platform_name:item.platform_name||'公版免费全本',
          download_url:item.download_url||item.book_url||'',
          target:'',
        });
        if(!dlRes.ok)throw new Error(dlRes.reason||'保存失败');
        toast(`《${dlRes.title}》已下载保存到 ${dlRes.saved_local_path}`);
        await runCatalogSearch({page:searchState.page});
      });
    });

    $('#btnSearchPrev')?.addEventListener('click',()=>{
      if(searchState.page>1)runCatalogSearch({page:searchState.page-1}).catch(fail);
    });
    $('#btnSearchNext')?.addEventListener('click',()=>{
      if(res?.has_next)runCatalogSearch({page:searchState.page+1}).catch(fail);
    });

    bindSendButtons($('#radarTabBody'));
  }

  function paintCollect(){
    const platforms=data.platforms||[];
    const livePlatforms=platforms.filter(p=>(p.live_lists||[]).length>0);
    const snaps=data.snapshots||[];
    const initialPid=livePlatforms[0]?.id||'qidian';
    const initialLists=livePlatforms.find(p=>p.id===initialPid)?.live_lists||[];

    $('#radarTabBody').innerHTML=`<div class="stack">
      <div class="grid two">
        <section class="card stack">
          <div>
            <h3>实时公开采集（公开 SSR / JSON 接口）</h3>
            <p class="muted">直接请求站点公开排行榜并入库快照。如目标站点触发风控或人机验证，系统会如实提示，绝不绕过，请改用右侧万能粘贴导入。</p>
          </div>
          <form id="radarFetchForm" class="stack">
            <div class="grid two">
              <label class="field"><span>目标平台</span>
                <select name="platform" id="fetchPlatformSel">
                  ${livePlatforms.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}（${esc(p.full_name)}）</option>`).join('')}
                </select>
              </label>
              <label class="field"><span>榜单类型</span>
                <select name="rank_type" id="fetchRankSel">
                  ${initialLists.map(l=>`<option value="${esc(l.id)}">${esc(l.label)}</option>`).join('')}
                </select>
              </label>
            </div>
            <label class="field" id="fetchPagesWrap" style="display:none"><span>采集页数（七猫书库 1-5 页）</span>
              <input name="pages" type="number" min="1" max="5" value="2">
            </label>
            <div class="row wrap">
              <button class="button" type="submit">立即采集并入库快照</button>
            </div>
          </form>
          ${fetchNote?`<p class="notice">${esc(fetchNote)}</p>`:''}
        </section>

        <section class="card stack">
          <div>
            <h3>万能榜单粘贴 / 文件导入（零风控）</h3>
            <p class="muted">支持 Markdown（含 oh-story 扫榜格式）、CSV、JSON，或直接从浏览器排行榜页面全选复制粘贴。</p>
          </div>
          <form id="radarImportForm" class="stack">
            <div class="grid two">
              <label class="field"><span>平台</span>
                <select name="platform">
                  <option value="">自动识别</option>
                  ${platforms.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}
                </select>
              </label>
              <label class="field"><span>榜单名称</span>
                <input name="list_name" placeholder="例如：黑马新书榜 / 月票榜 / 盐言热榜">
              </label>
            </div>
            <div class="grid two">
              <label class="field"><span>格式</span>
                <select name="format">
                  <option value="auto">自动识别（推荐）</option>
                  <option value="markdown">Markdown 榜单</option>
                  <option value="csv">CSV 表格</option>
                  <option value="json">JSON 数据</option>
                  <option value="paste">网页复制文本</option>
                </select>
              </label>
              <label class="field"><span>从本地文件载入（可选）</span>
                <input type="file" id="radarFileInput" accept=".md,.txt,.csv,.json">
              </label>
            </div>
            <label class="field"><span>榜单原文内容</span>
              <textarea name="text" id="radarImportText" rows="6" required placeholder="粘贴榜单内容，例如：&#10;1. 《诡秘之主》 | 爱潜水的乌贼 | 玄幻 | 连载 | 446万字 | 12.5万月票&#10;或直接粘贴 Markdown / CSV / JSON"></textarea>
            </label>
            <div class="row wrap">
              <button class="button" type="submit">解析并入库快照</button>
            </div>
          </form>
        </section>
      </div>

      <section class="card stack">
        <div class="row spread wrap">
          <h3>已入库榜单快照（${snaps.length}）</h3>
          ${snaps.length?`<button class="secondary" id="gotoAggFromSnaps">前往跨榜聚合与趋势分析 →</button>`:''}
        </div>
        ${snaps.length?`<div class="table-wrap"><table class="data-table">
          <thead><tr><th>日期</th><th>平台</th><th>榜单名称</th><th>来源方式</th><th>条目数</th><th>质量状态</th><th>操作</th></tr></thead>
          <tbody>${snaps.map(s=>`<tr>
            <td>${esc(s.captured_date)}</td>
            <td><strong>${esc(s.platform_name)}</strong></td>
            <td>${esc(s.list_name)}</td>
            <td><span class="muted">${esc(s.source_mode)}</span></td>
            <td>${s.entry_count}</td>
            <td><span class="tag ${s.quality_status==='[OK]'?'green':'amber'}">${esc(s.quality_status)}</span>${(s.quality_notes||[]).length?` <small class="muted">${esc(s.quality_notes.join('；'))}</small>`:''}</td>
            <td><button class="ghost" data-snap-detail="${esc(s.id)}">查看条目</button></td>
          </tr>`).join('')}</tbody>
        </table></div>`:empty('尚无榜单快照','请通过上方实时公开采集，或粘贴/上传一份排行榜数据开始市场雷达分析。','','spark')}
      </section>
    </div>`;

    const syncRankOptions=()=>{
      const pid=$('#fetchPlatformSel')?.value;
      const p=livePlatforms.find(x=>x.id===pid);
      const lists=p?.live_lists||[];
      $('#fetchRankSel').innerHTML=lists.map(l=>`<option value="${esc(l.id)}">${esc(l.label)}</option>`).join('');
      $('#fetchPagesWrap').style.display=pid==='qimao'?'block':'none';
    };
    $('#fetchPlatformSel')?.addEventListener('change',syncRankOptions);
    syncRankOptions();

    $('#radarFileInput')?.addEventListener('change',async e=>{
      const f=e.target.files?.[0];
      if(!f)return;
      if(f.size>4*1024*1024){
        e.target.value='';
        toast('此处仅用于导入排行榜单快照（≤4MB）；整本小说请前往「拆解库」或「反推库」导入！',true);
        return;
      }
      $('#radarImportText').value=await f.text();
      toast(`已读取文件：${f.name}`);
    });

    $('#radarFetchForm').onsubmit=e=>{
      e.preventDefault();
      busy(e.target.querySelector('button[type=submit]'),async()=>{
        const fd=new FormData(e.target);
        const init=await api.post('/radar/fetch',{
          platform:fd.get('platform'),
          rank_type:fd.get('rank_type'),
          pages:Number(fd.get('pages')||2),
          background:true,
        });
        const res=(init.async&&init.task)?await api.waitTask(init.task.id):init;
        if(!ctx.alive())return;
        if(res.fetched?.ok && res.saved){
          fetchNote=`采集成功：${res.saved.platform_name}·${res.saved.list_name}（共 ${res.saved.entry_count} 条）已入库。`;
          toast('榜单采集成功');
          await load();
        }else{
          fetchNote=`未能直接采集：${res.fetched?.reason||'站点返回空数据或触发风控'}。系统不绕过验证码，请使用右侧万能粘贴导入。`;
          paintCollect();
        }
      });
    };

    $('#radarImportForm').onsubmit=e=>{
      e.preventDefault();
      busy(e.target.querySelector('button[type=submit]'),async()=>{
        const fd=new FormData(e.target);
        const res=await api.post('/radar/import',{
          platform:fd.get('platform'),
          list_name:fd.get('list_name'),
          format:fd.get('format'),
          text:fd.get('text'),
        });
        toast(`已入库：${res.saved.platform_name} · ${res.saved.list_name}（${res.saved.entry_count} 条）`);
        await load();
      });
    };

    $('#gotoAggFromSnaps')?.addEventListener('click',()=>{
      tab='aggregate';
      $$('[data-radar-tab]').forEach(t=>t.classList.toggle('active',t.dataset.radarTab===tab));
      paintTab();
    });

    $$('[data-snap-detail]').forEach(btn=>btn.onclick=()=>busy(btn,async()=>{
      const snap=await api.get(`/radar/snapshots/${enc(btn.dataset.snapDetail)}`,ctx.signal);
      const batchItems=(snap.entries||[]).map(e=>({
        title:e.title,author:e.author,platform:snap.platform,platform_name:snap.platform_name,
        genre_raw:e.genre_raw,mapped_type_ids:e.mapped_type_ids||[],desc_text:e.desc_text||'',
        book_url:e.book_url||'',staging:e.staging||null,
      }));
      drawer(`${snap.platform_name} · ${snap.list_name}（${snap.captured_date}）`,
        `<div class="row spread wrap" style="margin-bottom:12px;gap:8px">
          <p class="muted" style="margin:0">共 ${snap.entry_count} 条 · 来源 ${esc(snap.source_mode)} · ${esc(snap.quality_status)}</p>
          ${batchSendButtonsHtml(batchItems,{compact:true})}
        </div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>#</th><th>书名 / 作者</th><th>平台题材 / 映射类型</th><th>指标</th><th>字数</th><th>送入仓库（拆解 / 反推）</th></tr></thead>
          <tbody>${(snap.entries||[]).map((e,idx)=>{
            const bookItem=batchItems[idx];
            return `<tr>
              <td>${e.rank}</td>
              <td><strong>${esc(e.title)}</strong>${e.author?`<br><small class="muted">${esc(e.author)}</small>`:''}${e.desc_text?`<br><small class="faint">${esc(e.desc_text.slice(0,70))}</small>`:''}</td>
              <td>${esc(e.genre_raw)}${(e.mapped_type_ids||[]).length?`<br><small class="muted">${esc(e.mapped_type_ids.join(', '))}</small>`:''}</td>
              <td>${e.metric_name?`${esc(e.metric_name)} ${esc(String(e.metric_value??''))}`:'—'}</td>
              <td>${e.words!=null?`${Math.round(e.words/10000*10)/10}万`:'—'}</td>
              <td>${stagingActionHtml(bookItem,{compact:true})}</td>
            </tr>`;
          }).join('')}</tbody>
        </table></div>`);
      bindSendButtons($('#drawerBody')||document);
    }));
  }

  function paintAggregate(){
    const agg=data.aggregation||{snapshot_count:0,skipped_duplicates:[],platforms:[]};
    const snaps=data.snapshots||[];
    const platforms=agg.platforms||[];

    $('#radarTabBody').innerHTML=`<div class="stack">
      ${(agg.skipped_duplicates||[]).length?`<p class="notice">已自动剔除 ${agg.skipped_duplicates.length} 份与历史内容完全一致的镜像重复榜单，防止虚假跨榜重叠。</p>`:''}
      ${platforms.length?platforms.map(p=>`<section class="card stack">
        <div class="row spread wrap">
          <div>
            <h3>${esc(p.platform_name)} · 跨榜去重总计 ${p.book_count} 本</h3>
            <p class="muted">汇总榜单：${esc((p.lists||[]).join(' / '))} ｜ 稀疏门槛 ${p.sparse_threshold} 本${p.primary_metric?` ｜ 主热度指标：${esc(p.primary_metric)}`:''}</p>
          </div>
          <div class="row wrap">
            ${p.heat_distribution?`<span class="tag blue">中位 ${esc(p.heat_distribution.p50_label)} · P75 ${esc(p.heat_distribution.p75_label)}</span>`:''}
            <span class="tag">字数中位 ${esc(p.words_distribution?.median_label||'—')}</span>
            ${batchSendButtonsHtml((p.genres||[]).flatMap(g=>(g.representatives||[]).map(r=>({...r,platform:r.platform||p.platform,platform_name:r.platform_name||p.platform_name,genre_raw:r.genre_raw||g.genre,mapped_type_ids:r.mapped_type_ids||g.mapped_type_ids||[]}))),{labelDecomp:'代表书批量进拆解',labelReverse:'代表书批量进反推',compact:true})}
            <button class="secondary" data-gen-for-platform="${esc(p.platform)}">基于此平台生成选题</button>
          </div>
        </div>

        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>题材</th><th>本数 / 占比</th><th>新书信号</th><th>热度中位</th><th>字数中位</th><th>知识库映射</th><th>代表书目</th></tr></thead>
          <tbody>${(p.genres||[]).slice(0,15).map(g=>`<tr>
            <td><strong>${esc(g.genre)}</strong> ${g.sparse?'<span class="tag amber">样本稀疏</span>':''}</td>
            <td>${g.count} 本（${Math.round((g.share||0)*100)}%）</td>
            <td>${g.new_count} 本</td>
            <td>${esc(g.heat_median_label)}</td>
            <td>${esc(g.words_median_label)}</td>
            <td>${(g.mapped_type_ids||[]).map(id=>`<a class="text-link" href="#/atlas/${enc(id)}">${esc(id)}</a>`).join(' ')||'—'}</td>
            <td>${(g.representatives||[]).map(r=>`<div class="row wrap" style="gap:6px;margin:2px 0"><span>《${esc(r.title)}》${r.heat_label&&r.heat_label!=='—'?`(${esc(r.heat_label)})`:''}</span>${stagingActionHtml({...r,platform:r.platform||p.platform,platform_name:r.platform_name||p.platform_name,genre_raw:r.genre_raw||g.genre,mapped_type_ids:r.mapped_type_ids||g.mapped_type_ids||[]},{compact:true})}</div>`).join('')||'—'}</td>
          </tr>`).join('')}</tbody>
        </table></div>

        <div class="grid two">
          <div>
            <h4>高频标签（Top 15）</h4>
            <div class="row wrap">${(p.hot_tags||[]).slice(0,15).map(t=>`<span class="tag">${esc(t.tag)} · ${t.count}</span>`).join('')||'<span class="muted">暂无标签数据</span>'}</div>
            <h4 style="margin-top:12px">书名高频二字词</h4>
            <div class="row wrap">${(p.title_bigrams||[]).slice(0,12).map(b=>`<span class="tag">${esc(b.gram)} (${b.count})</span>`).join('')||'<span class="muted">样本较少，未出现重复高频词</span>'}</div>
          </div>
          <div>
            <h4>多榜重叠黑马（跨榜印证）</h4>
            ${(p.multi_list_overlaps||[]).length?`<ul>${p.multi_list_overlaps.slice(0,8).map(o=>`<li style="margin:4px 0"><strong>《${esc(o.title)}》</strong>（${esc(o.genre)} · ${o.list_count} 榜：${esc(o.lists.join(' / '))}）${o.in_new_list?' <span class="tag green">新书</span>':''} ${stagingActionHtml({...o,platform:o.platform||p.platform,platform_name:o.platform_name||p.platform_name,genre_raw:o.genre},{label:'送去拆书',compact:true})}</li>`).join('')}</ul>`:'<p class="muted">当前平台仅单榜或尚无跨榜重叠书目。多采一份新书榜可自动识别黑马。</p>'}
            <h4 style="margin-top:12px">字数分布桶</h4>
            <div class="row wrap">${(p.words_distribution?.buckets||[]).filter(b=>b.count>0).map(b=>`<span class="tag">${esc(b.label)}：${b.count}</span>`).join('')||'<span class="muted">无字数字段</span>'}</div>
          </div>
        </div>
      </section>`).join(''):empty('暂无聚合数据','请先在「扫榜采集与万能导入」中至少入库一份榜单。','','layers')}

      <section class="card stack">
        <h3>期次趋势差分（对比上期 vs 本期）</h3>
        <p class="muted">选择两份同平台不同时间的快照，自动计算题材份额涨跌、热度变化、上升标签与新晋上榜书。</p>
        ${snaps.length>=2?`<form id="radarDiffForm" class="row wrap">
          <label class="field"><span>基线快照（较早）</span>
            <select name="baseline_id">${snaps.map((s,i)=>`<option value="${esc(s.id)}" ${i===snaps.length-1?'selected':''}>${esc(s.captured_date)} · ${esc(s.platform_name)} · ${esc(s.list_name)} (${s.entry_count})</option>`).join('')}</select>
          </label>
          <label class="field"><span>当前快照（较新）</span>
            <select name="current_id">${snaps.map((s,i)=>`<option value="${esc(s.id)}" ${i===0?'selected':''}>${esc(s.captured_date)} · ${esc(s.platform_name)} · ${esc(s.list_name)} (${s.entry_count})</option>`).join('')}</select>
          </label>
          <button class="button" type="submit" style="align-self:flex-end">计算趋势差分</button>
        </form>`:'<p class="muted">至少需要 2 份榜单快照才可进行期次趋势对比。</p>'}
        ${diffResult?renderDiffHtml(diffResult):''}
      </section>
    </div>`;

    $$('[data-gen-for-platform]').forEach(btn=>btn.onclick=()=>busy(btn,async()=>{
      await api.post('/radar/topics',{platform:btn.dataset.genForPlatform,use_llm:false,max_topics:3});
      toast('已生成证据约束选题方向');
      tab='topics';
      await load();
    }));

    $('#radarDiffForm')?.addEventListener('submit',e=>{
      e.preventDefault();
      busy(e.target.querySelector('button[type=submit]'),async()=>{
        const fd=new FormData(e.target);
        diffResult=await api.post('/radar/diff',{
          baseline_snapshot_ids:[fd.get('baseline_id')],
          current_snapshot_ids:[fd.get('current_id')],
        });
        paintAggregate();
      });
    });
    bindSendButtons($('#radarTabBody'));
  }

  function renderDiffHtml(res){
    if(!res.has_baseline||!(res.diffs||[]).length){
      return '<p class="notice">所选两份快照属于不同平台，请选择同一平台的两期快照对比。</p>';
    }
    return res.diffs.map(d=>`<div class="stack" style="margin-top:8px">
      <h4>${esc(d.platform_name)} · 趋势变化</h4>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>题材</th><th>本期 / 基线</th><th>份额变化</th><th>热度变化</th><th>趋势判定</th></tr></thead>
        <tbody>${(d.genre_trends||[]).slice(0,12).map(g=>`<tr>
          <td>${esc(g.genre)}</td>
          <td>${g.current_count} / ${g.baseline_count}</td>
          <td>${g.share_delta>=0?'+':''}${Math.round(g.share_delta*1000)/10}%</td>
          <td>${g.heat_delta_pct!=null?`${g.heat_delta_pct>=0?'+':''}${g.heat_delta_pct}%`:'—'}</td>
          <td><span class="tag ${g.trend==='rising'?'green':g.trend==='cooling'?'amber':''}">${g.trend==='rising'?'升温':g.trend==='cooling'?'退温':'持平'}</span></td>
        </tr>`).join('')}</tbody>
      </table></div>
      <div class="grid two">
        <div><strong>上升标签：</strong>${(d.rising_tags||[]).map(t=>`<span class="tag green">${esc(t.tag)} +${t.delta}</span>`).join(' ')||'<span class="muted">无明显上升</span>'}</div>
        <div><strong>新晋上榜书：</strong>${(d.new_entrants||[]).slice(0,6).map(e=>`<span style="display:inline-flex;align-items:center;gap:4px;margin-right:8px">《${esc(e.title)}》(#${e.rank})${stagingActionHtml({...e,platform:e.platform||d.platform,platform_name:e.platform_name||d.platform_name,genre_raw:e.genre},{label:'拆书',compact:true})}</span>`).join('')||'<span class="muted">无新增</span>'}</div>
      </div>
    </div>`).join('');
  }

  function paintTopics(){
    const topics=data.topics||[];
    const platforms=data.platforms||[];
    $('#radarTabBody').innerHTML=`<div class="stack">
      <section class="card stack">
        <div>
          <h3>生成证据约束选题决策</h3>
          <p class="muted">严格执行可行性上限规则：单榜或样本低于门槛的题材最高仅评「中」，并标记「待拆文验证」；在拆解库拆解对应对标书后自动回填为「已拆文验证」。</p>
        </div>
        <form id="radarTopicForm" class="stack">
          <div class="grid two">
            <label class="field"><span>限定平台（可选）</span>
              <select name="platform">
                <option value="">跨平台综合</option>
                ${platforms.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}
              </select>
            </label>
            <label class="field"><span>作者偏好 / 差异化优势（可选）</span>
              <input name="author_focus" placeholder="例如：擅长群像推理、偏冷硬写实、避免无脑系统流">
            </label>
          </div>
          <div class="row wrap">
            <button class="button" type="button" id="btnGenTopicsZero">0-Token 证据选题（快速）</button>
            <button class="secondary" type="button" id="btnGenTopicsLlm">AI 商业卖点深化选题</button>
          </div>
        </form>
      </section>

      ${topics.length?topics.map(t=>`<section class="card stack">
        <div class="row spread wrap">
          <div>
            <h3>${esc(t.title)}</h3>
            <div class="row wrap" style="margin-top:6px">
              <span class="tag ${FEASIBILITY_CLASS[t.feasibility]||''}">可行性：${esc(FEASIBILITY_LABEL[t.feasibility]||t.feasibility)}</span>
              <span class="tag ${VERIFY_CLASS[t.verification_status]||''}">${esc(VERIFY_LABEL[t.verification_status]||t.verification_status)}</span>
              ${t.primary_genre_id?`<a class="tag blue" href="#/atlas/${enc(t.primary_genre_id)}">${esc(t.primary_genre_id)}</a>`:''}
              ${(t.platforms||[]).map(p=>`<span class="tag">${esc(p)}</span>`).join('')}
            </div>
          </div>
          <div class="row wrap">
            <button type="button" class="button" data-new-novel="manual" ${t.primary_genre_id?`data-prefill="${esc(t.primary_genre_id)}"`:''}>以此方向新建小说</button>
            ${(t.benchmark_books||[]).length?stagingActionHtml({...(t.benchmark_books[0]),mapped_type_ids:t.benchmark_books[0].mapped_type_ids?.length?t.benchmark_books[0].mapped_type_ids:(t.genre_tags||[t.primary_genre_id].filter(Boolean))},{label:'一键送首本对标书去拆解'}):'<a class="secondary" href="#/staging">去拆解库拆书</a>'}
          </div>
        </div>
        <p><strong>目标读者：</strong>${esc(t.target_reader)}</p>
        <p><strong>核心卖点与开篇钩子：</strong>${esc(t.core_hook)}</p>
        <p><strong>榜单证据：</strong>${esc(t.why_it_works)}</p>
        <p><strong>差异化切口：</strong>${esc(t.differentiation)}</p>
        <p class="muted"><strong>可行性依据：</strong>${esc(t.feasibility_reason)} ｜ <strong>主要风险：</strong>${esc(t.risks)}</p>
        <p class="muted"><strong>建议验证动作：</strong>${esc(t.validation_action)}</p>
        ${(t.benchmark_books||[]).length?`<div class="stack" style="gap:6px"><div class="row spread wrap"><strong class="muted">对标参考书（支持单本/批量送入待拆解仓库与待反推仓库）：</strong>${batchSendButtonsHtml(t.benchmark_books.map(b=>({...b,mapped_type_ids:b.mapped_type_ids?.length?b.mapped_type_ids:(t.genre_tags||[t.primary_genre_id].filter(Boolean))})),{labelDecomp:'全部进待拆解',labelReverse:'全部进待反推',compact:true})}</div>${t.benchmark_books.map(b=>`<div class="row spread wrap" style="gap:8px;padding:6px 10px;border:1px solid var(--border);border-radius:8px">
          <span><strong>《${esc(b.title)}》</strong>${b.author?` <small class="muted">${esc(b.author)}</small>`:''}${b.platform?` <span class="tag">${esc(b.platform)}</span>`:''}${b.heat&&b.heat!=='—'?` <small class="muted">· ${esc(b.heat)}</small>`:''}</span>
          ${stagingActionHtml({...b,mapped_type_ids:b.mapped_type_ids?.length?b.mapped_type_ids:(t.genre_tags||[t.primary_genre_id].filter(Boolean))},{compact:true})}
        </div>`).join('')}</div>`:''}
        ${t.verification_note?`<p class="notice">${esc(t.verification_note)}${t.verified_by_book_id?` <a class="text-link" href="#/staging/${enc(t.verified_by_book_id)}?view=structure&amp;tab=anatomy">查看拆解体检报告 →</a>`:''}</p>`:''}
      </section>`).join(''):empty('尚未生成选题方向','采集或导入榜单后，点击上方按钮即可生成基于真实市场数据的选题卡片。','','book')}
    </div>`;

    const triggerGen=(useLlm,btn)=>busy(btn,async()=>{
      const form=$('#radarTopicForm');
      await api.post('/radar/topics',{
        platform:$('[name=platform]',form).value,
        author_focus:$('[name=author_focus]',form).value,
        use_llm:useLlm,
        max_topics:3,
      });
      toast(useLlm?'AI 深化选题已生成':'0-Token 证据选题已生成');
      await load();
    });
    $('#btnGenTopicsZero').onclick=e=>triggerGen(false,e.currentTarget);
    $('#btnGenTopicsLlm').onclick=e=>triggerGen(true,e.currentTarget);
    bindSendButtons($('#radarTabBody'));
  }

  function paintPlaybooks(){
    const playbooks=data.playbooks||[];
    const recs=recList||data.beginner_recommendations||[];
    const friendlyTag=f=>f==='high'?'<span class="tag green">新人高友好</span>':f==='medium'?'<span class="tag amber">中（需避坑）</span>':'<span class="tag">内卷高门槛</span>';

    $('#radarTabBody').innerHTML=`<div class="stack">
      <section class="card stack">
        <div class="row spread wrap">
          <div>
            <h3>按我的情况推荐最适合赚钱的发书平台（2025–2026 规则版）</h3>
            <p class="muted">综合签约门槛、2026 最新政策变化（如番茄新人完本签约、刺猬猫全勤改版）、全勤兜底与题材匹配度智能排序。</p>
          </div>
          <span class="tag blue">覆盖 6 大主流变现平台</span>
        </div>
        <form id="playbookRecForm" class="row wrap">
          <label class="field"><span>计划篇幅</span>
            <select name="scale">
              <option value="long" ${recScale==='long'?'selected':''}>长篇连载（20万–200万字）</option>
              <option value="short" ${recScale==='short'?'selected':''}>短篇快变现（0.5万–3万字完本）</option>
            </select>
          </label>
          <label class="field"><span>当前经验</span>
            <select name="experience">
              <option value="beginner" ${recExp==='beginner'?'selected':''}>新手 / 首本变现（稳健低试错优先）</option>
              <option value="experienced" ${recExp==='experienced'?'selected':''}>有完本经验 / Lv.2+（高流量与高订阅上限优先）</option>
            </select>
          </label>
          <label class="field"><span>主攻题材（可选）</span>
            <select name="genre">
              <option value="">不限题材</option>
              <option value="GENRE_DUSHI" ${recGenre==='GENRE_DUSHI'?'selected':''}>都市 / 脑洞</option>
              <option value="GENRE_XUANHUAN" ${recGenre==='GENRE_XUANHUAN'?'selected':''}>玄幻 / 奇幻</option>
              <option value="GENRE_XIANXIA" ${recGenre==='GENRE_XIANXIA'?'selected':''}>仙侠 / 修真</option>
              <option value="GENRE_YANQING" ${recGenre==='GENRE_YANQING'?'selected':''}>言情 / 女频</option>
              <option value="GENRE_XUANYI" ${recGenre==='GENRE_XUANYI'?'selected':''}>悬疑 / 规则怪谈</option>
              <option value="GENRE_LISHI" ${recGenre==='GENRE_LISHI'?'selected':''}>历史 / 架空</option>
              <option value="GENRE_QINGXIAOSHUO" ${recGenre==='GENRE_QINGXIAOSHUO'?'selected':''}>轻小说 / 二次元</option>
              <option value="GENRE_XIANSHI" ${recGenre==='GENRE_XIANSHI'?'selected':''}>现实 / 婚姻家庭</option>
            </select>
          </label>
          <button class="button" type="submit" style="align-self:flex-end">匹配推荐平台</button>
        </form>
        <div class="grid two">
          ${recs.slice(0,4).map((r,idx)=>`<article class="card stack">
            <div class="row spread wrap">
              <strong>#${idx+1} ${esc(r.platform_name)}</strong>
              <span class="tag ${r.fit_score>=80?'green':r.fit_score>=60?'blue':'amber'}">匹配度 ${r.fit_score}</span>
            </div>
            <p class="muted" style="margin:0">${esc(r.monetization_model)}</p>
            <p style="margin:0"><strong>推荐理由：</strong>${esc((r.fit_reasons||[]).join('；')||'符合综合变现需求')}</p>
            <p class="muted" style="margin:0"><strong>关键提醒：</strong>${esc((r.cautions||[]).join('；'))}</p>
            <p class="faint" style="margin:0">日更要求：${esc(r.daily_words)}</p>
          </article>`).join('')}
        </div>
      </section>

      <section class="card stack">
        <h3>6 大热门赚钱平台横向对比总表</h3>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>平台</th><th>定位与新人友好</th><th>核心赚钱模式</th><th>签约门槛</th><th>全勤规则</th><th>日更与单章建议</th></tr></thead>
          <tbody>${playbooks.map(pb=>`<tr>
            <td><strong>${esc(pb.name)}</strong><br><small class="muted">${esc(pb.tier)}</small></td>
            <td>${friendlyTag(pb.beginner_friendly)}<br><small class="muted">${esc(pb.audience_focus)}</small></td>
            <td>${esc(pb.monetization.model)}</td>
            <td>${esc(pb.signing.threshold)}</td>
            <td>${esc(pb.monetization.full_attendance)}</td>
            <td>${esc(pb.craft_requirements.daily_words)}<br><small class="muted">${esc(pb.craft_requirements.chapter_words)}</small></td>
          </tr>`).join('')}</tbody>
        </table></div>
      </section>

      ${playbooks.map(pb=>`<section class="card stack">
        <div class="row spread wrap">
          <div>
            <h3>${esc(pb.full_name)}</h3>
            <div class="row wrap" style="margin-top:4px">
              <span class="tag blue">${esc(pb.tier)}</span>
              ${friendlyTag(pb.beginner_friendly)}
              <span class="tag">合约性质：${esc(pb.signing.contract_binding)}</span>
            </div>
          </div>
          <div class="row wrap">
            ${pb.craft_requirements.hot_genres?.[0]?`<button type="button" class="button" data-new-novel="manual" data-prefill="${esc(pb.craft_requirements.hot_genres[0])}">按该平台强势题材开新书</button>`:''}
            <button type="button" class="secondary" data-jump-collect="${esc(pb.id)}">去采/导该平台榜单</button>
          </div>
        </div>
        <p class="notice">${esc(pb.signing.recent_2026_alert)}</p>
        <div class="grid two">
          <div>
            <h4>赚钱与分成机制</h4>
            <p><strong>收益模式：</strong>${esc(pb.monetization.model)}</p>
            <p><strong>分成细则：</strong>${esc(pb.monetization.revenue_split)}</p>
            <p><strong>全勤政策：</strong>${esc(pb.monetization.full_attendance)}</p>
            <p><strong>衍生加分渠道：</strong>${(pb.monetization.bonus_channels||[]).map(c=>`<span class="tag">${esc(c)}</span>`).join(' ')}</p>
          </div>
          <div>
            <h4>签约与写作硬规范</h4>
            <p><strong>签约通道：</strong>${esc(pb.signing.mode)} — ${esc(pb.signing.threshold)}</p>
            <p><strong>黄金三章 / 导语重点：</strong>${esc(pb.craft_requirements.golden_three_focus)}</p>
            <p class="error"><strong>平台硬红线：</strong></p>
            <ul>${(pb.craft_requirements.redlines||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul>
          </div>
        </div>
        <details class="details" open>
          <summary>推荐晋级阶梯（${(pb.progression_ladder||[]).length} 个关键节点）</summary>
          <div class="table-wrap" style="margin-top:8px"><table class="data-table">
            <thead><tr><th>阶段</th><th>字数 / 时间窗口</th><th>核心考核指标</th><th>实战策略</th></tr></thead>
            <tbody>${(pb.progression_ladder||[]).map(st=>`<tr>
              <td><strong>${esc(st.stage)}</strong></td>
              <td>${esc(st.words_or_time)}</td>
              <td>${esc(st.core_metrics)}</td>
              <td>${esc(st.action_tip)}</td>
            </tr>`).join('')}</tbody>
          </table></div>
        </details>
        <details class="details">
          <summary>主要榜单规则与冲榜策略（${(pb.rank_lists||[]).length} 个榜单）</summary>
          <div class="table-wrap" style="margin-top:8px"><table class="data-table">
            <thead><tr><th>榜单名称</th><th>榜单定位</th><th>核心驱动指标</th><th>上榜窗口</th><th>冲榜实操建议</th></tr></thead>
            <tbody>${(pb.rank_lists||[]).map(rl=>`<tr>
              <td><strong>${esc(rl.name)}</strong></td>
              <td>${esc(rl.category)}</td>
              <td>${esc(rl.driver_metrics)}</td>
              <td>${esc(rl.window)}</td>
              <td>${esc(rl.strategy)}</td>
            </tr>`).join('')}</tbody>
          </table></div>
        </details>
      </section>`).join('')}
      <p class="faint">注：以上规则基于 2025–2026 各平台公开作家政策整理，具体分成比例与当期激励请以对应平台官方作家后台合同及最新公告为准。</p>
    </div>`;

    $('#playbookRecForm').onsubmit=e=>{
      e.preventDefault();
      busy(e.target.querySelector('button[type=submit]'),async()=>{
        const fd=new FormData(e.target);
        recScale=fd.get('scale');
        recExp=fd.get('experience');
        recGenre=fd.get('genre');
        const q=new URLSearchParams({scale:recScale,experience:recExp,...(recGenre?{types:recGenre}:{})});
        const res=await api.get(`/radar/playbooks?${q.toString()}`,ctx.signal);
        recList=res.recommendations||[];
        paintPlaybooks();
      });
    };

    $$('[data-jump-collect]').forEach(btn=>btn.onclick=()=>{
      tab='collect';
      $$('[data-radar-tab]').forEach(t=>t.classList.toggle('active',t.dataset.radarTab===tab));
      paintTab();
    });
  }

  ctx.content.innerHTML=loading();
  await load();
}
