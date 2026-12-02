import {api,enc} from '../api.js';
import {renderCorpus} from './corpus.js';
import {renderCoverageAudit,renderReverseLab,renderExpressionPack,renderCharacterAtlas} from './corpus_lab.js';
import {$,$$,esc,icon,loading,modal,busy,toast,fail,number} from '../ui.js';
import {comboBadgeHtml,openBookComboModal} from '../components/ComboPicker.js';

const SIDE_LINKS=[
  ['staging','拆解工作台','decompose'],
  ['staging?tab=expression','灵动用词技巧包','pen'],
  ['staging?tab=atlas','人物图鉴与态度库','atlas'],
  ['staging?tab=reverse','反推压测实验室','search'],
  ['staging?tab=coverage','资料覆盖体检','check'],
];
const LAB_TABS={
  coverage:'资料覆盖体检',
  expression:'灵动用词技巧包',
  atlas:'人物图鉴与态度库',
  reverse:'反推压测实验室',
};
const activeJob=status=>['pending','running'].includes(status);
const jobLabels={pending:'正在启动',running:'正在拆解',paused:'已暂停',failed:'拆解失败'};

function decodeBookBuffer(buf, encoding){
  try{return new TextDecoder(encoding,{fatal:true}).decode(buf);}
  catch{
    const fallback=encoding==='utf-8'?'gb18030':'utf-8';
    return new TextDecoder(fallback,{fatal:true}).decode(buf);
  }
}

function openImport(refresh){
  modal('导入小说到拆解库',`<div class="stack"><label class="field"><span>选择 TXT / Markdown 文件，可多选（单本最大 64 MiB）</span><input type="file" id="stagingFiles" accept=".txt,.md,text/plain,text/markdown" multiple></label><label class="field"><span>或直接填写本机文件路径（推荐超长篇大文件秒级直导，支持每行一个路径）</span><textarea id="stagingLocalPaths" rows="2" placeholder="例如：D:\\小说下载\\凡人修仙传.txt"></textarea></label><label class="field"><span>文本编码（解码失败会自动尝试切换 UTF-8 / GB18030）</span><select id="stagingEncoding"><option value="utf-8">UTF-8（自动兼容 GBK）</option><option value="gb18030">GB18030 / GBK</option></select></label><div id="importResult" role="status"></div></div>`,
    '<button class="secondary" data-close-modal>取消</button><button class="button" id="confirmImport">导入到待拆解仓库</button>');
  $('#confirmImport').onclick=event=>busy(event.currentTarget,async()=>{
    const files=[...$('#stagingFiles').files];
    const localPaths=String($('#stagingLocalPaths')?.value||'').split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
    if(!files.length&&!localPaths.length)throw new Error('请先选择文件或填写本机 TXT 路径');
    const encoding=$('#stagingEncoding').value,errors=[];
    let count=0,total=files.length+localPaths.length;
    for(const file of files){
      try{
        if(file.size>64*1024*1024)throw new Error('文件超过 64 MiB');
        const text=decodeBookBuffer(await file.arrayBuffer(),encoding);
        const result=await api.post('/staging',{filename:file.name,text});
        if(!result.duplicate)count++;
      }catch(error){errors.push(`${file.name}：${error.message}`);}
    }
    for(const lp of localPaths){
      try{
        const result=await api.post('/staging',{local_path:lp});
        if(!result.duplicate)count++;
      }catch(error){errors.push(`${lp}：${error.message}`);}
    }
    if(count)await refresh();
    if(errors.length){
      $('#importResult').textContent=`已导入 ${count} 本。${errors.join('；')}`;
      return;
    }
    $('#modalBackdrop').close();
    toast(count===total?`已导入 ${count} 本小说到待拆解仓库`:`已导入 ${count} 本，另有 ${total-count} 本已存在`);
  });
}

export async function openStorageCleanupModal(refresh){
  const dlg=modal('清理本地原书缓存（零资料丢失）',`<div id="storageCleanupBody" class="stack" style="gap:12px">${loading()}</div>`,
    '<button class="secondary" data-close-modal>关闭</button><button class="button" id="btnCleanCompletedNow">一键清理已完成书籍原文</button>');
  const bodyEl=$('#storageCleanupBody',dlg);
  const btnClean=$('#btnCleanCompletedNow',dlg);

  async function loadStatus(){
    const st=await api.get('/staging/storage');
    const books=st.books||[];
    btnClean.textContent=st.reclaimable_count>0||st.orphan_count>0
      ?`一键清理已完成书籍原文（可释放 ${st.reclaimable_mb} MB）`
      :'当前无待清理已完成原书';
    btnClean.disabled=(st.reclaimable_count===0&&st.orphan_count===0);

    bodyEl.innerHTML=`
      <div class="notice" style="margin:0;font-size:13px">
        <strong>安全说明：</strong>清理仅删除本机 <code>workspace/library/imports/</code> 里的整本 TXT 副本，<strong>100% 完整保留</strong>所有已拆解的方法、4D 技法、灵动用词、人物图鉴、态度卡、类型概念与反推报告，也绝不碰您原下载文件夹里的源文件。
      </div>
      <div class="row wrap" style="gap:8px">
        <span class="tag blue">原书 TXT 缓存：${st.imports_mb} MB</span>
        <span class="tag green">可安全释放：${st.reclaimable_mb} MB（${st.reclaimable_count} 本${st.orphan_count?` + ${st.orphan_count} 残留`:''}）</span>
        <span class="tag">知识数据库：${st.db_mb} MB</span>
        ${st.purged_count?`<span class="tag">已清理原文保留资料：${st.purged_count} 本</span>`:''}
      </div>
      <label class="row" style="gap:8px;cursor:pointer;font-size:13px">
        <input type="checkbox" id="chkAutoCleanupTxt" ${st.auto_cleanup_done_txt?'checked':''}>
        <span><strong>拆解/反推完成后自动清理原书 TXT 副本</strong>（开启后后台自动释放硬盘空间，无需手工清理）</span>
      </label>
      <div class="stack" style="gap:6px;max-height:260px;overflow:auto;border-top:1px solid var(--line,#e5e7eb);padding-top:10px">
        ${books.length?books.map(b=>{
          const badge=b.is_running?'<span class="tag amber">运行中</span>'
            :(!b.file_exists?'<span class="tag">已清理·资料保留</span>'
            :(b.safe_to_clean?'<span class="tag green">已完成·可安全清理</span>'
            :(b.waiting_extract?'<span class="tag blue">排队待处理·待更新资料</span>':'<span class="tag blue">排队待处理</span>')));
          return `<div class="row spread wrap" style="gap:8px;padding:6px 8px;border:1px solid var(--line,#e5e7eb);border-radius:8px">
            <div style="min-width:0;flex:1">
              <div style="font-weight:600;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">《${esc(b.title)}》</div>
              <div class="row wrap" style="gap:6px;margin-top:2px;font-size:12px">
                ${badge}
                <span class="muted">${number(b.words||0)} 字 · ${b.file_exists?`${b.file_mb} MB`:'0 MB'}</span>
              </div>
            </div>
            <div class="row" style="gap:6px">
              ${b.file_exists&&!b.is_running?`<button type="button" class="secondary" style="padding:4px 10px;font-size:12px" data-clean-one="${esc(b.id)}">清原文</button>`:''}
              ${!b.is_running&&!b.has_done_work?`<button type="button" class="ghost" style="padding:4px 10px;font-size:12px" data-remove-one="${esc(b.id)}">彻底移除</button>`:''}
            </div>
          </div>`;
        }).join(''):'<p class="muted" style="margin:0">当前书库为空。</p>'}
      </div>`;

    $('#chkAutoCleanupTxt',bodyEl).onchange=async e=>{
      const checked=e.target.checked;
      await api.post('/staging/storage/cleanup',{mode:'settings_only',auto_cleanup_done_txt:checked});
      toast(checked?'已开启：拆解/反推完成后将自动清理原书 TXT 副本':'已关闭自动清理原书副本');
    };
    $$('[data-clean-one]',bodyEl).forEach(btn=>{
      btn.onclick=e=>busy(e.currentTarget,async()=>{
        const res=await api.post('/staging/storage/cleanup',{mode:'book',book_id:btn.dataset.cleanOne,remove_record:false});
        toast(`已清理原文缓存，释放 ${res.freed_mb} MB（资料完整保留）`);
        await loadStatus();
        if(refresh)await refresh();
      });
    });
    $$('[data-remove-one]',bodyEl).forEach(btn=>{
      btn.onclick=e=>busy(e.currentTarget,async()=>{
        const res=await api.post('/staging/storage/cleanup',{mode:'book',book_id:btn.dataset.removeOne,remove_record:true});
        toast(`已彻底移除未拆解书籍并释放 ${res.freed_mb} MB`);
        await loadStatus();
        if(refresh)await refresh();
      });
    });
  }

  btnClean.onclick=e=>busy(e.currentTarget,async()=>{
    const res=await api.post('/staging/storage/cleanup',{mode:'completed'});
    toast(`已清理 ${res.cleaned_books} 本已完成原书${res.orphans_removed?`与 ${res.orphans_removed} 个残留文件`:''}，共释放 ${res.freed_mb} MB`);
    await loadStatus();
    if(refresh)await refresh();
  });

  await loadStatus();
}

async function pickTypesIfNeeded(book,signal,actionLabel='开始拆解'){
  if(book.combo_id&&(book.confirmed_types||[]).length)return book.confirmed_types;
  return new Promise(resolve=>{
    let settled=false;
    openBookComboModal(book,async res=>{
      settled=true;
      resolve(res?.combo_profile?.legacy_type_ids||['GENRE_XUANHUAN']);
    }).then(()=>{
      const d=$('#modalBackdrop');
      d?.addEventListener('close',()=>{if(!settled){settled=true;resolve(null);}},{once:true});
    }).catch(()=>{if(!settled){settled=true;resolve(null);}});
  });
}

function renderCategoryItemsHtml(section){
  const key=section.key;
  const items=section.items;
  if(key==='anatomy'){
    const g3=items?.golden_three||[];
    const ems=items?.emotion_modules||[];
    const q=items?.quantitative||{};
    const g3s=q.golden_three_summary||{};
    if(!g3.length&&!ems.length&&!q.story_chapters_count){
      return '<p class="muted" style="padding:12px">暂无黄金三章与情绪模块记录，可点击右侧「一键提取知识」生成。</p>';
    }
    return `<div class="stack" style="gap:8px">
      ${q.story_chapters_count?`<div class="wh-detail-card"><strong>量化节奏体检</strong><p>正文 ${q.story_chapters_count} 章 · 总可见字数 ${number(q.total_visible_chars||0)} · 黄金三章卡点率 ${esc(q.golden_three_cliffhanger_rate||'—')} · 中位段长 ${g3s.paragraphs?.median_chars??'—'} 字</p></div>`:''}
      ${g3.map(c=>`<div class="wh-detail-card"><strong>第 ${c.chapter} 章${c.title?` · ${esc(c.title)}`:''}</strong>${c.hook_method?`<p>开篇手法：${esc(c.hook_method)}</p>`:''}${c.core_event?`<p>核心事件：${esc(c.core_event)}</p>`:''}${c.cliffhanger?`<p>章尾卡点：${esc(c.cliffhanger)}</p>`:''}${c.transferable?`<p>可复用写法：${esc(c.transferable)}</p>`:''}</div>`).join('')}
      ${ems.map(em=>`<div class="wh-detail-card"><strong>${esc(em.id||'EM')} · ${esc(em.name||'情绪模块')}</strong><p>情绪链：${esc(em.emotion_chain||'')}</p><p>核心戏剧单元：${esc(em.dramatic_unit||'')}</p></div>`).join('')}
    </div>`;
  }
  if(!Array.isArray(items)||!items.length){
    return '<p class="muted" style="padding:12px">本条目暂无拆解资料。</p>';
  }
  if(key==='methods'){
    return items.map(m=>`<div class="wh-detail-card">
      <strong>${esc(m.title)}</strong>
      ${(m.tasks||[]).length?`<div class="row wrap" style="gap:4px">${m.tasks.map(t=>`<span class="tag blue">${esc(t)}</span>`).join('')}</div>`:''}
      ${(m.applicability||[]).length?`<p>适用：${esc(m.applicability.join('；'))}</p>`:''}
      ${(m.operations||[]).length?`<p>做法：${esc(m.operations.join('；'))}</p>`:''}
      ${(m.acceptance||[]).length?`<p>验收：${esc(m.acceptance.join('；'))}</p>`:''}
      ${(m.quotes||[]).map(q=>`<blockquote class="wh-detail-quote">${esc(q)}</blockquote>`).join('')}
    </div>`).join('');
  }
  if(key==='fingerprints'){
    const domMap={world:'世界基座',cast:'人物基座',plot_pacing:'剧情节奏',voice:'语感规范'};
    return items.map(fp=>`<div class="wh-detail-card">
      <div class="row spread"><strong>${esc(fp.title)}</strong><span class="tag blue">${esc(domMap[fp.domain]||fp.domain)}</span></div>
      ${Object.entries(fp.dimensions||{}).filter(([,v])=>v).slice(0,5).map(([k,v])=>`<p>${esc(k)}：${esc(v)}</p>`).join('')}
      ${(fp.techniques||[]).slice(0,4).map(t=>`<p>· ${esc(t)}</p>`).join('')}
    </div>`).join('');
  }
  if(key==='techniques'){
    return items.map(t=>`<div class="wh-detail-card">
      <div class="row spread wrap"><strong>${esc(t.title)}</strong><div class="row wrap" style="gap:4px">${t.scope==='universal'?'<span class="tag green">跨题材通用</span>':''}<span class="tag">${esc(t.craft_dimension||'技法')}</span></div></div>
      <p>${esc(t.pattern_text||'')}</p>
      ${t.boundary_text?`<p>边界：${esc(t.boundary_text)}</p>`:''}
      ${t.example_quote?`<blockquote class="wh-detail-quote">${esc(t.example_quote)}</blockquote>`:''}
    </div>`).join('');
  }
  if(key==='attitudes'){
    return items.map(a=>`<div class="wh-detail-card">
      <div class="row spread wrap"><strong>${esc(a.name)}</strong><span class="tag blue">${esc(a.lineage||'态度')}</span></div>
      ${a.trigger_cognition?`<p>触发认知：${esc(a.trigger_cognition)}</p>`:''}
      ${a.dialogue_channel?`<p>语言：${esc(a.dialogue_channel)}</p>`:''}
      ${a.action_channel?`<p>微动作：${esc(a.action_channel)}</p>`:''}
      ${a.behavior_channel?`<p>行为：${esc(a.behavior_channel)}</p>`:''}
      ${a.inner_channel?`<p>心理：${esc(a.inner_channel)}</p>`:''}
    </div>`).join('');
  }
  if(key==='atlas'){
    return items.map(e=>`<div class="wh-detail-card">
      <div class="row spread wrap"><strong>${esc(e.title)}</strong><span class="tag">${esc(e.role_function||'原型')} · ${esc(e.self_tier||'')}</span></div>
      ${e.vs_superior?`<p>对上位：${esc(e.vs_superior)}</p>`:''}
      ${e.vs_peer?`<p>对同位：${esc(e.vs_peer)}</p>`:''}
      ${e.vs_subordinate?`<p>对下位：${esc(e.vs_subordinate)}</p>`:''}
      ${e.shift_trigger_and_action?`<p>转变动作：${esc(e.shift_trigger_and_action)}</p>`:''}
    </div>`).join('');
  }
  if(key==='expressions'){
    return items.map(c=>`<div class="wh-detail-card">
      <div class="row spread wrap"><strong>${esc(c.title)}</strong><span class="tag green">${esc(c.category||'用词')}</span></div>
      <div class="wh-before-box"><strong>AI平淡写法：</strong>${esc(c.before_ai||'')}</div>
      <div class="wh-after-box"><strong>高质量灵动写法：</strong>${esc(c.after_craft||'')}</div>
      ${c.why_better?`<p>为什么更好：${esc(c.why_better)}</p>`:''}
    </div>`).join('');
  }
  if(key==='excerpts'){
    return items.map(x=>`<div class="wh-detail-card">
      <div class="row spread"><strong>${esc(x.scene_function||'实文范例')}</strong><span class="muted">${number(x.word_count||0)} 字</span></div>
      ${x.learn_what?`<p>学什么：${esc(x.learn_what)}</p>`:''}
      <blockquote class="wh-detail-quote">${esc(x.excerpt_text||'')}</blockquote>
    </div>`).join('');
  }
  if(key==='concepts'){
    return items.map(c=>`<div class="wh-detail-card">
      <div class="row spread"><strong>${esc(c.group||'类型概念')}</strong><span class="tag">${esc(c.type_id||'')}</span></div>
      <p>${esc(c.text||'')}</p>
    </div>`).join('');
  }
  return items.map(ev=>`<div class="wh-detail-card">
    <strong>${esc(ev.title||'事件')}</strong>
    <p>${esc(ev.summary||'')}</p>
    ${ev.result?`<p>变化：${esc(ev.result)}</p>`:''}
  </div>`).join('');
}

export async function render(ctx){
  if(ctx.id){
    const book=await api.get(`/staging/${enc(ctx.id)}?include_text=0`,ctx.signal);
    if(!ctx.alive())return;
    const view=ctx.params.get('view');
    const jobs=view==='jobs'||(!view&&!ctx.params.has('version')&&!ctx.params.has('tab')
      &&['queued','decomposing','pending_review'].includes(book.status));
    await renderCorpus(ctx,book,{jobs});
    return;
  }

  const tabParam=ctx.params.get('tab')||'';
  ctx.sidebar('拆解库',SIDE_LINKS);

  if(LAB_TABS[tabParam]){
    ctx.content.innerHTML=`<div class="page">
      <div class="page-heading">
        <div><div class="eyebrow">拆解库 · 工具实验室</div><h1>${esc(LAB_TABS[tabParam])}</h1></div>
        <div class="row wrap"><a class="secondary" href="#/staging">返回拆解库工作台</a><button class="button" id="importBooks">${icon('plus')} 导入小说</button></div>
      </div>
      <section class="card" id="stagingLabBody">${loading()}</section>
    </div>`;
    const body=$('#stagingLabBody',ctx.content);
    $('#importBooks',ctx.content).onclick=()=>openImport(async()=>{});
    if(tabParam==='coverage')await renderCoverageAudit(body,ctx);
    else if(tabParam==='expression')await renderExpressionPack(body,ctx);
    else if(tabParam==='atlas')await renderCharacterAtlas(body,ctx);
    else await renderReverseLab(body,ctx,{prefillBookId:ctx.params.get('book')||''});
    return;
  }

  let books=[];
  let autoState={decompose:{running:false},update_materials:{running:false}};
  let selectedBookId='';
  let fastMode=false;      // 未勾选=拆全书(100%打包通拆)，勾选=快速精拆(12章)
  let deepExtract=false;   // 未勾选=0-Token瞬提，勾选=AI深度提取
  let openPanel='';        // '' | 'pending' | 'done' | 'knowledge'
  let detailBookId='';     // 拆解仓库中展开查看的书 ID
  let detailData=null;     // /staging/{id}/breakdown 数据
  let detailSectionKey=''; // 拆解仓库当前展开查看的具体条目 key
  let kbBookId='';         // 知识仓库中展开查看的书 ID
  let kbData=null;         // /staging/{id}/breakdown 数据（知识仓视图）
  let kbSectionKey='';     // 知识仓库当前展开查看的具体条目 key
  let timer=null;

  ctx.content.innerHTML=`<div class="page decomp-hub">
    <div class="decomp-hub-head">
      <div>
        <div class="eyebrow">DECOMPOSITION HUB · 全书通拆 & 独立知识提炼</div>
        <h1>拆解库</h1>
      </div>
      <div class="row wrap">
        <button class="secondary" id="cleanupStorageBtn" title="安全清理已完成书籍的本地 TXT 缓存（保留全部已拆解资料）">清理缓存</button>
        <button class="button" id="importBooks">${icon('plus')} 导入小说</button>
      </div>
    </div>
    <div class="decomp-stage" id="decompStage">
      <div class="decomp-rail">
        <button type="button" class="decomp-warehouse-trigger" id="btnPendingWarehouse" aria-expanded="false">
          <span class="wh-badge" id="pendingBadge">0</span>
          ${icon('inbox')}
          <strong>待拆解<br>仓库</strong>
        </button>
        <button type="button" class="decomp-auto-rail-btn" id="btnAutoDecompRail" title="按顺序自动把待拆解仓库里的全部小说推送到拆解，直到库存清空">
          ${icon('play')} <span>自动拆解</span>
        </button>
      </div>

      <div class="decomp-center">
        <div class="decomp-hero-actions">
          <div class="decomp-action-col">
            <button type="button" class="decomp-big-btn" id="btnOneClickDecompose">
              <span class="decomp-big-icon">${icon('decompose')}</span>
              <span class="decomp-big-title">一键拆书</span>
              <span class="decomp-big-sub" id="decomposeModeSub">全书打包通拆 · 存入「拆解仓库」</span>
            </button>
            <div class="row wrap" id="decompCtrlBar" style="gap:6px;justify-content:center;margin-top:4px">
              <button type="button" class="button" id="btnDecompStart" style="padding:5px 12px;font-size:12px">▶ 开始拆解</button>
              <button type="button" class="secondary" id="btnDecompPause" style="padding:5px 12px;font-size:12px" disabled>⏸ 暂停</button>
              <button type="button" class="ghost" id="btnDecompCancel" style="padding:5px 10px;font-size:12px" hidden title="取消当前暂停/异常任务并重置，可重新开始">↺ 重置</button>
            </div>
            <label class="decomp-option-toggle" title="勾选后仅抽样 12 章快速精拆；不勾选则自动通拆全书所有正文章节">
              <input type="checkbox" id="chkFast12">
              <span>快速精拆（12章）</span>
            </label>
            <span class="decomp-option-hint" id="fastModeHint">未勾选：自动拆解全书全部正文章节 → 存入右侧「拆解仓库」</span>
          </div>

          <div class="decomp-action-col">
            <button type="button" class="decomp-big-btn extract" id="btnOneClickExtract">
              <span class="decomp-big-icon">${icon('knowledge')}</span>
              <span class="decomp-big-title">一键提取知识</span>
              <span class="decomp-big-sub" id="extractModeSub">类型概念 + 实文 · 存入「知识仓库」</span>
            </button>
            <div class="row wrap" id="extractCtrlBar" style="gap:6px;justify-content:center;margin-top:4px">
              <button type="button" class="button" id="btnExtractStart" style="padding:5px 12px;font-size:12px">▶ 开始提取</button>
              <button type="button" class="secondary" id="btnExtractPause" style="padding:5px 12px;font-size:12px" disabled>⏸ 停止更新</button>
            </div>
            <label class="decomp-option-toggle" title="不勾选使用 0-Token 极速提取；勾选将调用 AI 深度提炼类型概念与情绪模块">
              <input type="checkbox" id="chkDeepExtract">
              <span>AI 深度提取</span>
            </label>
            <span class="decomp-option-hint" id="extractModeHint">未勾选：0-Token 瞬时提取 → 存入右侧「知识仓库」</span>
          </div>
        </div>

        <div class="decomp-active-pill" id="activeTargetPill">
          <span>正在读取拆解库…</span>
        </div>
      </div>

      <div class="decomp-rail">
        <button type="button" class="decomp-warehouse-trigger compact" id="btnDoneWarehouse" aria-expanded="false" title="查看「一键拆书」拆解出的写作方法、四维指纹、15 维技法、人物图鉴与用词资料">
          <span class="wh-badge" id="doneBadge">0</span>
          ${icon('warehouse')}
          <strong>拆解<br>仓库</strong>
        </button>
        <button type="button" class="decomp-warehouse-trigger compact knowledge" id="btnKnowledgeWarehouse" aria-expanded="false" title="查看「一键提取知识」提取的类型概念、黄金三章体检、情绪模块与三检实文范例">
          <span class="wh-badge" id="knowledgeBadge">0</span>
          ${icon('knowledge')}
          <strong>知识<br>仓库</strong>
        </button>
        <button type="button" class="decomp-auto-rail-btn" id="btnAutoUpdateRail" title="批量提取并同步类型概念、实文范例与知识库条目到「知识仓库」和类型知识库">
          ${icon('refresh')} <span>更新知识</span>
        </button>
      </div>

      <aside class="decomp-popover left-narrow" id="pendingPopover" hidden aria-label="待拆解小说仓库"></aside>
      <aside class="decomp-popover right-medium" id="donePopover" hidden aria-label="拆解仓库"></aside>
      <aside class="decomp-popover right-medium" id="knowledgePopover" hidden aria-label="知识仓库"></aside>
    </div>
  </div>`;

  const stage=$('#decompStage',ctx.content);
  const pendingPop=$('#pendingPopover',ctx.content);
  const donePop=$('#donePopover',ctx.content);
  const knowledgePop=$('#knowledgePopover',ctx.content);
  const btnPending=$('#btnPendingWarehouse',ctx.content);
  const btnDone=$('#btnDoneWarehouse',ctx.content);
  const btnKnowledge=$('#btnKnowledgeWarehouse',ctx.content);
  const btnAutoDecompRail=$('#btnAutoDecompRail',ctx.content);
  const btnAutoUpdateRail=$('#btnAutoUpdateRail',ctx.content);

  function getPartitions(){
    const included=books.filter(b=>b.status!=='rejected'&&b.queue_scope!=='reverse');
    const running=included.filter(b=>activeJob(b.job_status)||b.status==='decomposing');
    // 待拆解仓库：严格只按真正拆书状态（has_decomposition）划分，绝不因点过「一键提取知识」而被踢出待拆队列！
    const pending=included.filter(b=>!activeJob(b.job_status)&&b.status!=='decomposing'
      &&(!b.has_decomposition||['paused','failed'].includes(b.job_status)));
    // 拆解仓库：只展示正在拆解 + 已完成拆书但尚未推送清出的小说（已推送的清出仓库，防重复推送）
    const doneAll=included.filter(b=>b.has_decomposition&&!activeJob(b.job_status)&&b.status!=='decomposing');
    const donePending=doneAll.filter(b=>!b.decomp_pushed_at);
    const donePushed=doneAll.filter(b=>Boolean(b.decomp_pushed_at));
    // 知识仓库：只展示已提取知识但尚未推送清出的小说（已推送的清出仓库，防重复推送）
    const kbAll=included.filter(b=>Boolean(b.has_knowledge_extract||b.has_anatomy));
    const kbPending=kbAll.filter(b=>!b.knowledge_pushed_at);
    const kbPushed=kbAll.filter(b=>Boolean(b.knowledge_pushed_at));
    const kbUnextracted=included.filter(b=>!b.has_knowledge_extract&&!b.has_anatomy&&!activeJob(b.job_status)&&b.status!=='decomposing');
    return {pending,running,done:donePending,donePending,donePushed,knowledge:kbPending,kbPending,kbPushed,kbUnextracted,all:included};
  }

  function resolveTargetBook(prefer='pending'){
    const parts=getPartitions();
    if(selectedBookId){
      const found=parts.all.find(b=>b.id===selectedBookId);
      if(found)return found;
    }
    if(prefer==='pending'){
      return parts.pending[0]||parts.done[0]||parts.running[0]||null;
    }
    if(prefer==='knowledge'){
      const unextracted=parts.all.find(b=>!b.has_knowledge_extract&&!b.has_anatomy);
      return unextracted||parts.done[0]||parts.knowledge[0]||parts.pending[0]||parts.running[0]||null;
    }
    return parts.done[0]||parts.pending[0]||parts.running[0]||null;
  }

  function closePopovers(){
    if(!openPanel)return;
    openPanel='';
    pendingPop.hidden=true;
    donePop.hidden=true;
    knowledgePop.hidden=true;
    btnPending.classList.remove('active');
    btnDone.classList.remove('active');
    btnKnowledge.classList.remove('active');
    btnPending.setAttribute('aria-expanded','false');
    btnDone.setAttribute('aria-expanded','false');
    btnKnowledge.setAttribute('aria-expanded','false');
  }

  function openPopover(which){
    if(openPanel===which){closePopovers();return;}
    openPanel=which;
    pendingPop.hidden=which!=='pending';
    donePop.hidden=which!=='done';
    knowledgePop.hidden=which!=='knowledge';
    btnPending.classList.toggle('active',which==='pending');
    btnDone.classList.toggle('active',which==='done');
    btnKnowledge.classList.toggle('active',which==='knowledge');
    btnPending.setAttribute('aria-expanded',String(which==='pending'));
    btnDone.setAttribute('aria-expanded',String(which==='done'));
    btnKnowledge.setAttribute('aria-expanded',String(which==='knowledge'));
    if(which==='pending')renderPendingPopover();
    if(which==='done')renderDonePopover();
    if(which==='knowledge')renderKnowledgePopover();
  }

  // 点击悬浮窗外部自动关闭，绝不挡住中间两个大图标的直接点击
  const onDocPointerDown=e=>{
    if(!openPanel)return;
    if($('#modalBackdrop')?.open||$('#drawer')?.open)return;
    const t=e.target;
    if(pendingPop.contains(t)||donePop.contains(t)||knowledgePop.contains(t)
      ||btnPending.contains(t)||btnDone.contains(t)||btnKnowledge.contains(t))return;
    closePopovers();
  };
  const onKeyDown=e=>{
    if(e.key==='Escape'&&openPanel)closePopovers();
  };
  document.addEventListener('pointerdown',onDocPointerDown);
  document.addEventListener('keydown',onKeyDown);
  ctx.onCleanup(()=>{
    clearTimeout(timer);
    document.removeEventListener('pointerdown',onDocPointerDown);
    document.removeEventListener('keydown',onKeyDown);
  });

  function updateModeLabels(){
    $('#decomposeModeSub').textContent=fastMode?'快速精拆（12章 · 4路并发）· 存入「拆解仓库」':'全书智能打包 · 4路并发通拆';
    $('#fastModeHint').textContent=fastMode?'已勾选：黄金前 3 章 + 全书均匀 9 章（4路并发加速）→ 存入右侧「拆解仓库」':'未勾选：短书自动合并少批、长书 4 路并发打包通拆 → 存入右侧「拆解仓库」';
    $('#extractModeSub').textContent=deepExtract?'AI 深度提炼 · 存入「知识仓库」':'类型概念 + 实文 · 存入「知识仓库」';
    $('#extractModeHint').textContent=deepExtract?'已勾选：AI 深度提炼类型概念与情绪模块 → 存入右侧「知识仓库」':'未勾选：0-Token 瞬时提取并同步类型库 → 存入右侧「知识仓库」';
  }

  function renderSummaryBar(){
    const parts=getPartitions();
    const autoDec=autoState.decompose||{};
    const autoUpd=autoState.update_materials||{};
    $('#pendingBadge').textContent=String(parts.pending.length);
    $('#pendingBadge').classList.toggle('running',Boolean(autoDec.running));
    const doneTotal=parts.running.length+parts.donePending.length;
    const doneBadge=$('#doneBadge');
    doneBadge.textContent=String(doneTotal);
    doneBadge.classList.toggle('running',parts.running.length>0||parts.donePending.length>0);
    const kbBadge=$('#knowledgeBadge');
    kbBadge.textContent=String(parts.kbPending.length);
    kbBadge.classList.toggle('running',Boolean(autoUpd.running)||parts.kbPending.length>0);

    btnAutoDecompRail.classList.toggle('danger-stop',Boolean(autoDec.running));
    btnAutoDecompRail.disabled=!autoDec.running&&!parts.pending.length;
    btnAutoDecompRail.innerHTML=autoDec.running?`${icon('pause')} <span>暂停自动</span>`:(parts.pending.length?`${icon('play')} <span>自动拆解</span>`:`${icon('check')} <span>无待拆书</span>`);

    const unpushedTotal=parts.donePending.length+parts.kbPending.length;
    btnAutoUpdateRail.classList.toggle('danger-stop',Boolean(autoUpd.running));
    btnAutoUpdateRail.disabled=!autoUpd.running&&unpushedTotal===0&&parts.kbUnextracted.length===0;
    btnAutoUpdateRail.innerHTML=autoUpd.running
      ?`${icon('pause')} <span>暂停更新</span>`
      :unpushedTotal>0
        ?`${icon('refresh')} <span>推送入库(${unpushedTotal})</span>`
        :parts.kbUnextracted.length>0
          ?`${icon('refresh')} <span>提取入库(${parts.kbUnextracted.length})</span>`
          :`${icon('check')} <span>已全入库</span>`;

    const target=resolveTargetBook('pending');
    const runningNow=parts.running[0]||null;
    const activeTarget=runningNow||target;
    const isTargetRunning=Boolean(activeTarget&&(activeJob(activeTarget.job_status)||activeTarget.status==='decomposing'));
    const isTargetPausedOrFailed=Boolean(activeTarget&&['paused','failed'].includes(activeTarget.job_status)&&activeTarget.latest_job_id);

    const btnDS=$('#btnDecompStart',ctx.content);
    const btnDP=$('#btnDecompPause',ctx.content);
    const btnDC=$('#btnDecompCancel',ctx.content);
    if(btnDS&&btnDP&&btnDC){
      btnDS.disabled=!activeTarget||isTargetRunning;
      btnDS.textContent=isTargetRunning?'拆解中…':(isTargetPausedOrFailed?'▶ 继续拆解':'▶ 开始拆解');
      btnDP.disabled=!isTargetRunning;
      btnDC.hidden=!(isTargetRunning||isTargetPausedOrFailed);
    }
    const btnES=$('#btnExtractStart',ctx.content);
    const btnEP=$('#btnExtractPause',ctx.content);
    if(btnES&&btnEP){
      btnES.disabled=!parts.all.length;
      btnEP.disabled=!autoUpd.running;
    }

    const pill=$('#activeTargetPill');
    if(autoUpd.running){
      pill.innerHTML=`<span class="tag green">自动更新资料中</span><strong>${esc(autoUpd.current_book_title||'批量同步中')}</strong><span>已更新 ${autoUpd.processed||0}/${autoUpd.total||'?'} 本</span>`;
      return;
    }
    if(autoDec.running){
      pill.innerHTML=`<span class="tag blue">自动顺序拆解中</span><strong>${esc(autoDec.current_book_title||'队列运行中')}</strong><span>已完成 ${autoDec.processed||0}/${autoDec.total||'?'} 本 · 直到库存清空</span>`;
      return;
    }
    if(!target){
      pill.innerHTML=`<span>仓库暂无小说 · 请点击右上角「导入小说」或从 <a class="text-link" href="#/radar">扫榜雷达</a> 传书入库</span>`;
      return;
    }
    const chCount=target.total_story_chapters||target.chapters?.length||0;
    if(runningNow){
      const pct=Math.round(Number(runningNow.progress||0)*100);
      const conc=Number(runningNow.job_concurrency||1);
      const concTxt=conc>1?` · ${conc}路并发`:'';
      pill.innerHTML=`<span class="tag blue">拆解中 ${pct}%</span><strong>${esc(runningNow.title)}</strong><span>${runningNow.extract_cursor||0}/${runningNow.spans_total||'?'} 批${concTxt} · 点击暂停或右侧查看</span>`;
      return;
    }
    if(isTargetPausedOrFailed){
      pill.innerHTML=`<span class="tag amber">${activeTarget.job_status==='paused'?'已暂停':'拆解中断'}</span><strong>${esc(activeTarget.title)}</strong>${comboBadgeHtml(activeTarget,{compact:true})}<button type="button" class="secondary" style="padding:2px 8px;font-size:11px" id="btnSetTargetCombo">设定频道/流派</button>`;
      $('#btnSetTargetCombo',pill)?.addEventListener('click',()=>openBookComboModal(activeTarget,refresh));
      return;
    }
    const megaHint=!fastMode&&Number(target.words||0)>=300000?' · 超长篇建议勾选「快速精拆(12章)」仅需4轮':'';
    pill.innerHTML=`<span>当前目标：</span><strong>${esc(target.title)}</strong>${comboBadgeHtml(target,{compact:true})}<span>${number(target.words)} 字 · ${chCount} 章${target.has_decomposition?' · 已拆解':' · 待拆解'}${megaHint}</span><button type="button" class="secondary" style="padding:2px 8px;font-size:11px" id="btnSetTargetCombo">设定频道/流派</button>`;
    $('#btnSetTargetCombo',pill)?.addEventListener('click',()=>openBookComboModal(target,refresh));
  }

  function renderPendingPopover(){
    const parts=getPartitions();
    const rows=parts.pending;
    const scrollTop=pendingPop.querySelector('.decomp-pop-body')?.scrollTop||0;
    pendingPop.innerHTML=`
      <div class="decomp-pop-head">
        <h3>待拆解小说仓库（${rows.length}）</h3>
        <button type="button" class="ghost" style="padding:2px 6px" id="closePendingPop" title="关闭">×</button>
      </div>
      <div class="decomp-pop-body">
        ${rows.length?rows.map(b=>{
          const fromRadar=(b.note||'').includes('扫榜雷达');
          const st=jobLabels[b.job_status];
          const isSel=resolveTargetBook('pending')?.id===b.id;
          return `<div class="wh-book-item ${isSel?'selected':''}" data-pick-pending="${esc(b.id)}" role="button" tabindex="0">
            <div class="wh-book-row">
              <span class="wh-book-title">${esc(b.title)}</span>
              ${fromRadar?'<span class="tag blue" style="font-size:10px;padding:1px 5px">扫榜</span>':''}
            </div>
            <div class="wh-book-meta">
              ${comboBadgeHtml(b,{compact:true})}
              <button type="button" class="ghost" style="padding:1px 5px;font-size:10px" data-edit-book-combo="${esc(b.id)}">改组合</button>
            </div>
            <div class="wh-book-meta">
              <span>${number(b.words)} 字</span>
              <span>· ${b.chapters?.length||0} 章</span>
              ${b.has_knowledge_extract?'<span class="tag green" style="font-size:10px;padding:1px 5px">已入知识仓</span>':''}
              ${st?`<span class="tag amber" style="font-size:10px;padding:1px 5px">${esc(st)}</span>`:''}
            </div>
          </div>`;
        }).join(''):`<div class="empty-state" style="padding:28px 12px"><p class="muted" style="font-size:12px">暂无待拆解小说<br>可导入本地 TXT/MD，或从扫榜雷达直接传书入库。</p><a class="secondary" href="#/radar" style="margin-top:8px">去扫榜雷达选书</a></div>`}
      </div>
      <div class="decomp-pop-footer" style="gap:6px">
        <button type="button" class="${autoState.decompose?.running?'danger':'button'}" style="padding:4px 8px;font-size:11px;flex:1" id="popAutoDecompBtn">${autoState.decompose?.running?'⏹ 停止自动拆解':'▶ 自动顺序拆解全部'}</button>
        <button type="button" class="ghost" style="padding:2px 6px;font-size:11px" id="popImportBtn">+ 导入</button>
      </div>`;
    $('#closePendingPop',pendingPop).onclick=closePopovers;
    $('#popAutoDecompBtn',pendingPop).onclick=e=>busy(e.currentTarget,()=>toggleAutoDecompose());
    $('#popImportBtn',pendingPop).onclick=()=>openImport(refresh);
    $$('[data-edit-book-combo]',pendingPop).forEach(btn=>{
      btn.onclick=e=>{
        e.stopPropagation();
        const b=books.find(x=>x.id===btn.dataset.editBookCombo);
        if(b)openBookComboModal(b,refresh);
      };
    });
    $$('[data-pick-pending]',pendingPop).forEach(el=>{
      el.onclick=()=>{
        selectedBookId=el.dataset.pickPending;
        renderSummaryBar();
        renderPendingPopover();
        toast(`已选中《${books.find(x=>x.id===selectedBookId)?.title||''}》，点击「一键拆书」即可开始`);
      };
    });
    const body=pendingPop.querySelector('.decomp-pop-body');
    if(body)body.scrollTop=scrollTop;
  }

  async function openBookBreakdown(bookId){
    detailBookId=bookId;
    detailSectionKey='';
    detailData=null;
    renderDonePopover();
    try{
      const res=await api.get(`/staging/${enc(bookId)}/breakdown`,ctx.signal);
      if(!ctx.alive()||detailBookId!==bookId)return;
      detailData=res;
      renderDonePopover();
    }catch(error){
      if(!ctx.alive())return;
      fail(error);
      detailBookId='';
      renderDonePopover();
    }
  }

  function renderDonePopover(){
    const parts=getPartitions();
    const scrollTop=donePop.querySelector('.decomp-pop-body')?.scrollTop||0;

    // 视图 3：拆解仓库某条目的具体拆解资料
    if(detailBookId&&detailData&&detailSectionKey){
      const decompSecs=detailData.decomp_sections||(detailData.sections||[]).filter(s=>s.warehouse!=='knowledge');
      const sec=decompSecs.find(s=>s.key===detailSectionKey)||(detailData.sections||[]).find(s=>s.key===detailSectionKey);
      donePop.innerHTML=`
        <div class="decomp-pop-head">
          <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToBreakdown">← 返回</button>
          <h3>${esc(sec?.label||'详情')}（${sec?.count??0}${esc(sec?.unit||'')}）</h3>
          <button type="button" class="ghost" style="padding:2px 6px" id="closeDonePop" title="关闭">×</button>
        </div>
        <div class="decomp-pop-body">
          ${sec?renderCategoryItemsHtml(sec):'<p class="muted">条目不存在</p>'}
        </div>`;
      $('#backToBreakdown',donePop).onclick=()=>{detailSectionKey='';renderDonePopover();};
      $('#closeDonePop',donePop).onclick=closePopovers;
      return;
    }

    // 视图 2：单本小说的竖排拆解条目与数量（仅拆书产出）
    if(detailBookId){
      const bk=books.find(b=>b.id===detailBookId)||detailData?.book;
      if(!detailData){
        donePop.innerHTML=`
          <div class="decomp-pop-head">
            <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToDoneList">← 拆解仓库</button>
            <h3>${esc(bk?.title||'加载中…')}</h3>
            <button type="button" class="ghost" style="padding:2px 6px" id="closeDonePop">×</button>
          </div>
          <div class="decomp-pop-body">${loading()}</div>`;
        $('#backToDoneList',donePop).onclick=()=>{detailBookId='';detailData=null;renderDonePopover();};
        $('#closeDonePop',donePop).onclick=closePopovers;
        return;
      }
      const job=detailData.job;
      const isRun=job&&activeJob(job.status);
      const modeText=job?.sample_mode==='all_chapters'?'全书通拆':job?.sample_mode==='key_chapters'?'快速精拆':'拆解记录';
      const pct=Math.round(Number(job?.progress||0)*100);
      const decompSecs=detailData.decomp_sections||(detailData.sections||[]).filter(s=>s.warehouse!=='knowledge');
      const decompTotal=detailData.decomp_total_items??decompSecs.reduce((acc,s)=>acc+(s.count||0),0);
      const inferredInfo=detailData.inferred_combo||null;
      const comboReason=inferredInfo?.reason||(detailData.book.detected_types||[]).find(d=>d&&d.basis)?.basis||'';
      donePop.innerHTML=`
        <div class="decomp-pop-head">
          <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToDoneList">← 拆解仓库</button>
          <h3 title="${esc(detailData.book.title)}">${esc(detailData.book.title)}</h3>
          <a class="ghost" style="padding:2px 6px;font-size:11px;flex-shrink:0" href="#/staging/${enc(detailBookId)}?view=${isRun?'jobs':'materials'}">高级页</a>
        </div>
        <div class="decomp-pop-body">
          <div class="wh-detail-card" style="margin-bottom:10px">
            <div class="row spread wrap" style="gap:6px">
              <strong>拆解精准匹配组合</strong>
              <button type="button" class="secondary" style="padding:2px 8px;font-size:11px" id="editDoneBookCombo">改组合</button>
            </div>
            <div style="margin-top:6px">${comboBadgeHtml(detailData.book)}</div>
            ${comboReason?`<p class="muted" style="font-size:11px;margin:6px 0 0">判定依据：${esc(comboReason)}</p>`:''}
          </div>
          ${job?`<div class="wh-detail-card" style="margin-bottom:10px">
            <div class="row spread wrap">
              <strong>${esc(modeText)} · ${esc(jobLabels[job.status]||(job.status==='completed'?'已完成':job.status))}</strong>
              <span class="tag ${isRun?'blue':'green'}">${job.covered_chapters||0} / ${job.total_story_chapters||0} 章</span>
            </div>
            ${isRun?`<div class="wh-progress-bar"><i style="width:${Math.max(5,pct)}%"></i></div><div class="row spread wrap" style="font-size:11px;gap:6px"><span class="muted">进度 ${pct}%（第 ${job.extract_cursor}/${job.spans_total||'?'} 批）</span><span class="row" style="gap:4px"><button type="button" class="secondary" style="padding:1px 7px;font-size:11px" id="pauseDetailJob">⏸ 暂停</button><button type="button" class="ghost" style="padding:1px 6px;font-size:11px" id="cancelDetailJob">↺ 重置</button></span></div>`:''}
            ${['paused','failed'].includes(job.status)?`<div class="row spread wrap" style="font-size:11px;gap:6px;margin-top:6px"><span class="muted">已完成 ${job.extract_cursor||0}/${job.spans_total||'?'} 批</span><span class="row" style="gap:4px"><button type="button" class="button" style="padding:2px 8px;font-size:11px" id="resumeDetailJob">▶ 继续拆解</button><button type="button" class="ghost" style="padding:2px 6px;font-size:11px" id="cancelDetailJob">↺ 取消重置</button></span></div>`:''}
            ${job.error?`<p class="error" style="font-size:11px">${esc(job.error)}</p>`:''}
          </div>`:''}
          <div class="wh-cat-list">
            ${decompSecs.map(s=>`
              <button type="button" class="wh-cat-row ${s.count===0?'is-empty':''}" data-open-sec="${esc(s.key)}">
                <span class="wh-cat-name">${esc(s.label)}</span>
                <span class="wh-cat-count">${s.count} ${esc(s.unit)} ${icon('chevron')}</span>
              </button>
            `).join('')}
          </div>
        </div>
        <div class="decomp-pop-footer" style="gap:6px">
          <span>共 ${decompTotal} 项拆书资料${detailData.book.decomp_pushed_at?' · 已推送入主库':''}</span>
          <span class="row" style="gap:4px">
            ${!isRun&&!detailData.book.decomp_pushed_at?`<button type="button" class="button" style="padding:2px 8px;font-size:11px" id="pushSingleDecompBtn">🚀 推送入主库并清出</button>`:''}
            <button type="button" class="ghost" style="padding:2px 6px;font-size:11px" id="reRunThisBook">重新拆此书</button>
          </span>
        </div>`;
      $('#backToDoneList',donePop).onclick=()=>{detailBookId='';detailData=null;detailSectionKey='';renderDonePopover();};
      $('#editDoneBookCombo',donePop)?.addEventListener('click',()=>openBookComboModal(detailData.book,async()=>{
        await refresh();
        if(detailBookId)await openBookBreakdown(detailBookId);
      }));
      $('#pushSingleDecompBtn',donePop)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
        await pushStagingWarehouse('decomp',detailBookId);
        detailBookId='';detailData=null;detailSectionKey='';
      }));
      $('#reRunThisBook',donePop).onclick=()=>{
        selectedBookId=detailBookId;
        closePopovers();
        renderSummaryBar();
        $('#btnOneClickDecompose').click();
      };
      $('#pauseDetailJob',donePop)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
        await api.post(`/staging/${enc(detailBookId)}/corpus/jobs/${enc(job.id)}`,{action:'pause'});
        toast('已请求暂停拆解（当前批次结束后安全暂停）');
        await refresh();
        await openBookBreakdown(detailBookId);
      }));
      $('#resumeDetailJob',donePop)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
        await api.post(`/staging/${enc(detailBookId)}/corpus/jobs/${enc(job.id)}`,{action:'resume',retry_failed:true});
        toast('已恢复继续拆解（切换其他板块不会中断）');
        await refresh();
        await openBookBreakdown(detailBookId);
      }));
      $('#cancelDetailJob',donePop)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
        await api.post(`/staging/${enc(detailBookId)}/corpus/jobs/${enc(job.id)}`,{action:'cancel'});
        toast('已取消旧任务并重置，现在可以重新开始拆解');
        await refresh();
        await openBookBreakdown(detailBookId);
      }));
      $$('[data-open-sec]',donePop).forEach(btn=>{
        btn.onclick=()=>{detailSectionKey=btn.dataset.openSec;renderDonePopover();};
      });
      return;
    }

    // 视图 1：拆解仓库书目列表（仅保留正在拆解 + 待推送至主库的拆书资料；推送完成后即清出仓库）
    const running=parts.running;
    const donePending=parts.donePending;
    const donePushed=parts.donePushed;
    donePop.innerHTML=`
      <div class="decomp-pop-head">
        <h3>拆解仓库（待推送 ${donePending.length}${running.length?` · 拆解中 ${running.length}`:''}）</h3>
        <button type="button" class="ghost" style="padding:2px 6px" id="closeDonePop" title="关闭">×</button>
      </div>
      <div class="decomp-pop-body">
        ${running.length?`<div style="padding:4px 6px;font-size:11px;color:var(--running);font-weight:600">正在拆解</div>
          ${running.map(b=>{
            const pct=Math.round(Number(b.progress||0)*100);
            const modeTag=b.latest_job_mode==='all_chapters'?'全书通拆':'快速精拆';
            return `<button type="button" class="wh-book-item" data-open-done="${esc(b.id)}">
              <div class="wh-book-row">
                <span class="wh-book-title">${esc(b.title)}</span>
                <span class="tag blue" style="font-size:10px;padding:1px 6px">${pct}%</span>
              </div>
              <div class="wh-progress-bar"><i style="width:${Math.max(6,pct)}%"></i></div>
              <div class="wh-book-meta"><span>${esc(modeTag)}</span><span>· 批次 ${b.extract_cursor||0}/${b.spans_total||'?'}</span><span>· 覆盖 ${b.covered_chapters||0}/${b.total_story_chapters||0} 章</span></div>
            </button>`;
          }).join('')}`:''}
        ${donePending.length?`<div style="padding:8px 6px 4px;font-size:11px;color:var(--muted);font-weight:600">已完成拆书 · 待推送至主资料库（推送后自动清出仓库）</div>
          ${donePending.map(b=>{
            const covText=b.covered_chapters?`${b.covered_chapters}/${b.total_story_chapters||b.chapters?.length||0} 章`:`${b.chapters?.length||0} 章`;
            const isFull=b.total_story_chapters>0&&b.covered_chapters>=b.total_story_chapters;
            return `<button type="button" class="wh-book-item" data-open-done="${esc(b.id)}">
              <div class="wh-book-row">
                <span class="wh-book-title">${esc(b.title)}</span>
                <span class="tag amber" style="font-size:10px;padding:1px 6px">待推送 · ${esc(covText)}</span>
              </div>
              <div class="wh-book-meta">
                ${comboBadgeHtml(b,{compact:true})}
              </div>
              <div class="wh-book-meta">
                <span>${number(b.words)} 字</span>
                ${b.decomp_method_count?`<span>· 方法 ${b.decomp_method_count} 条</span>`:''}
              </div>
            </button>`;
          }).join('')}`:''}
        ${!running.length&&!donePending.length?`<div class="empty-state" style="padding:28px 14px">
          <p style="font-size:12.5px;color:var(--success);margin:0 0 6px">✓ 拆解仓库已清空</p>
          <p class="muted" style="font-size:11.5px;margin:0">${donePushed.length?`所有已完成拆书的资料均已推送至主资料库并清出（累计已推送 ${donePushed.length} 本），不会重复推送。`:'尚无待推送拆书资料，请先从左侧「待拆解仓库」选书开始拆解。'}</p>
        </div>`:''}
      </div>
      <div class="decomp-pop-footer">
        <button type="button" class="${donePending.length?'button':'secondary'}" style="padding:5px 10px;font-size:11px;width:100%" id="popPushDecompBtn" ${donePending.length?'':'disabled'}>${donePending.length?`🚀 推送全部拆解资料入主库并清出（${donePending.length} 本）`:`✓ 拆解仓库已清空（累计已入主库 ${donePushed.length} 本）`}</button>
      </div>`;
    $('#closeDonePop',donePop).onclick=closePopovers;
    $('#popPushDecompBtn',donePop).onclick=e=>busy(e.currentTarget,()=>pushStagingWarehouse('decomp'));
    $$('[data-open-done]',donePop).forEach(btn=>{
      btn.onclick=()=>openBookBreakdown(btn.dataset.openDone);
    });
    const body=donePop.querySelector('.decomp-pop-body');
    if(body)body.scrollTop=scrollTop;
  }

  async function openKnowledgeBreakdown(bookId){
    kbBookId=bookId;
    kbSectionKey='';
    kbData=null;
    renderKnowledgePopover();
    try{
      const res=await api.get(`/staging/${enc(bookId)}/breakdown`,ctx.signal);
      if(!ctx.alive()||kbBookId!==bookId)return;
      kbData=res;
      renderKnowledgePopover();
    }catch(error){
      if(!ctx.alive())return;
      fail(error);
      kbBookId='';
      renderKnowledgePopover();
    }
  }

  function renderKnowledgePopover(){
    const parts=getPartitions();
    const scrollTop=knowledgePop.querySelector('.decomp-pop-body')?.scrollTop||0;

    // 视图 3：知识仓库某条目的具体知识资料
    if(kbBookId&&kbData&&kbSectionKey){
      const kbSecs=kbData.knowledge_sections||(kbData.sections||[]).filter(s=>s.warehouse==='knowledge');
      const sec=kbSecs.find(s=>s.key===kbSectionKey)||(kbData.sections||[]).find(s=>s.key===kbSectionKey);
      knowledgePop.innerHTML=`
        <div class="decomp-pop-head">
          <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToKbBreakdown">← 返回</button>
          <h3>${esc(sec?.label||'知识详情')}（${sec?.count??0}${esc(sec?.unit||'')}）</h3>
          <button type="button" class="ghost" style="padding:2px 6px" id="closeKbPop" title="关闭">×</button>
        </div>
        <div class="decomp-pop-body">
          ${sec?renderCategoryItemsHtml(sec):'<p class="muted">条目不存在</p>'}
        </div>`;
      $('#backToKbBreakdown',knowledgePop).onclick=()=>{kbSectionKey='';renderKnowledgePopover();};
      $('#closeKbPop',knowledgePop).onclick=closePopovers;
      return;
    }

    // 视图 2：单本小说的知识仓库详情（类型概念 / 黄金三章与情绪模块 / 三检实文）
    if(kbBookId){
      const bk=books.find(b=>b.id===kbBookId)||kbData?.book;
      if(!kbData){
        knowledgePop.innerHTML=`
          <div class="decomp-pop-head">
            <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToKbList">← 知识仓库</button>
            <h3>${esc(bk?.title||'加载中…')}</h3>
            <button type="button" class="ghost" style="padding:2px 6px" id="closeKbPop">×</button>
          </div>
          <div class="decomp-pop-body">${loading()}</div>`;
        $('#backToKbList',knowledgePop).onclick=()=>{kbBookId='';kbData=null;renderKnowledgePopover();};
        $('#closeKbPop',knowledgePop).onclick=closePopovers;
        return;
      }
      const kbSecs=kbData.knowledge_sections||(kbData.sections||[]).filter(s=>s.warehouse==='knowledge');
      const kbTotal=kbData.knowledge_total_items??kbSecs.reduce((acc,s)=>acc+(s.count||0),0);
      knowledgePop.innerHTML=`
        <div class="decomp-pop-head">
          <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToKbList">← 知识仓库</button>
          <h3 title="${esc(kbData.book.title)}">${esc(kbData.book.title)}</h3>
          <button type="button" class="ghost" style="padding:2px 6px" id="closeKbPop">×</button>
        </div>
        <div class="decomp-pop-body">
          <div class="wh-detail-card" style="margin-bottom:10px">
            <div class="row spread wrap" style="gap:6px">
              <strong>知识库提取资料 · 精准流派绑定</strong>
              <button type="button" class="secondary" style="padding:2px 8px;font-size:11px" id="editKbBookCombo">改组合</button>
            </div>
            <div style="margin-top:6px">${comboBadgeHtml(kbData.book)}</div>
            <p style="font-size:11px;margin:6px 0 0">与「拆解仓库」独立储存：此处收纳本流派组合专属概念知识、黄金三章/副本情绪模块及三检匿名实文范例，严格按精准组合隔离入库。</p>
          </div>
          <div class="wh-cat-list">
            ${kbSecs.map(s=>`
              <button type="button" class="wh-cat-row ${s.count===0?'is-empty':''}" data-open-kb-sec="${esc(s.key)}">
                <span class="wh-cat-name">${esc(s.label)}</span>
                <span class="wh-cat-count">${s.count} ${esc(s.unit)} ${icon('chevron')}</span>
              </button>
            `).join('')}
          </div>
        </div>
        <div class="decomp-pop-footer" style="gap:6px">
          <span>共 ${kbTotal} 项知识资料${kbData.book.knowledge_pushed_at?' · 已推送入主库':''}</span>
          <span class="row" style="gap:4px">
            ${!kbData.book.knowledge_pushed_at?`<button type="button" class="button" style="padding:2px 8px;font-size:11px" id="pushSingleKbBtn">🚀 推送入主库并清出</button>`:''}
            <button type="button" class="ghost" style="padding:2px 6px;font-size:11px" id="reExtractThisBook">重新提取知识</button>
          </span>
        </div>`;
      $('#backToKbList',knowledgePop).onclick=()=>{kbBookId='';kbData=null;kbSectionKey='';renderKnowledgePopover();};
      $('#editKbBookCombo',knowledgePop)?.addEventListener('click',()=>openBookComboModal(kbData.book,async()=>{
        await refresh();
        if(kbBookId)await openKnowledgeBreakdown(kbBookId);
      }));
      $('#pushSingleKbBtn',knowledgePop)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
        await pushStagingWarehouse('knowledge',kbBookId);
        kbBookId='';kbData=null;kbSectionKey='';
      }));
      $('#closeKbPop',knowledgePop).onclick=closePopovers;
      $('#reExtractThisBook',knowledgePop).onclick=()=>{
        selectedBookId=kbBookId;
        closePopovers();
        renderSummaryBar();
        $('#btnOneClickExtract').click();
      };
      $$('[data-open-kb-sec]',knowledgePop).forEach(btn=>{
        btn.onclick=()=>{kbSectionKey=btn.dataset.openKbSec;renderKnowledgePopover();};
      });
      return;
    }

    // 视图 1：知识仓库书目列表（仅保留待推送至类型知识库的书目；推送完成后即清出仓库）
    const kbPending=parts.kbPending;
    const kbPushed=parts.kbPushed;
    const kbUnext=parts.kbUnextracted;
    knowledgePop.innerHTML=`
      <div class="decomp-pop-head">
        <h3>知识仓库（待推送 ${kbPending.length} 本）</h3>
        <button type="button" class="ghost" style="padding:2px 6px" id="closeKbPop" title="关闭">×</button>
      </div>
      <div class="decomp-pop-body">
        ${kbPending.length?`<div style="padding:4px 6px 6px;font-size:11px;color:var(--muted);font-weight:600">已提取知识 · 待推送入主知识库（推送后自动清出仓库）</div>
          ${kbPending.map(b=>`
            <button type="button" class="wh-book-item" data-open-kb="${esc(b.id)}">
              <div class="wh-book-row">
                <span class="wh-book-title">${esc(b.title)}</span>
                <span class="tag amber" style="font-size:10px;padding:1px 6px">待推送</span>
              </div>
              <div class="wh-book-meta">
                ${comboBadgeHtml(b,{compact:true})}
              </div>
              <div class="wh-book-meta">
                <span>${number(b.words)} 字</span>
                ${b.knowledge_excerpt_count?`<span>· 实文 ${b.knowledge_excerpt_count} 段</span>`:''}
              </div>
            </button>
          `).join('')}`:`<div class="empty-state" style="padding:28px 14px">
          <p style="font-size:12.5px;color:var(--success);margin:0 0 6px">✓ 知识仓库已清空</p>
          <p class="muted" style="font-size:11.5px;margin:0">${kbPushed.length?`全部已提取知识均已推送至类型知识库并清出仓库（累计已推送 ${kbPushed.length} 本），无需重复推送。`:'尚无待推送知识记录；点「一键提取知识」后将先存此仓待你确认推送。'}</p>
        </div>`}
      </div>
      <div class="decomp-pop-footer" style="flex-direction:column;gap:6px">
        ${kbPending.length?`<button type="button" class="button" style="padding:5px 10px;font-size:11px;width:100%" id="popPushKbBtn">🚀 推送全部知识入主库并清出（${kbPending.length} 本）</button>`:''}
        ${!kbPending.length&&kbUnext.length?`<button type="button" class="${autoState.update_materials?.running?'danger':'button'}" style="padding:5px 10px;font-size:11px;width:100%" id="popAutoUpdateBtn">${autoState.update_materials?.running?'⏹ 停止批量提取':`🔄 提取剩余 ${kbUnext.length} 本新书并直接入主库`}</button>`:''}
        ${!kbPending.length&&!kbUnext.length?`<button type="button" class="secondary" style="padding:5px 10px;font-size:11px;width:100%" disabled>✓ 全部书籍知识已推送入主库（累计 ${kbPushed.length} 本）</button>`:''}
      </div>`;
    $('#closeKbPop',knowledgePop).onclick=closePopovers;
    $('#popPushKbBtn',knowledgePop)?.addEventListener('click',e=>busy(e.currentTarget,()=>pushStagingWarehouse('knowledge')));
    $('#popAutoUpdateBtn',knowledgePop)?.addEventListener('click',e=>busy(e.currentTarget,()=>toggleAutoUpdate()));
    $$('[data-open-kb]',knowledgePop).forEach(btn=>{
      btn.onclick=()=>openKnowledgeBreakdown(btn.dataset.openKb);
    });
    const body=knowledgePop.querySelector('.decomp-pop-body');
    if(body)body.scrollTop=scrollTop;
  }

  async function runOneClickDecompose(btn){
    const target=resolveTargetBook('pending');
    if(!target){
      toast('待拆解仓库里还没有小说，请先导入或从扫榜雷达传书',true);
      openImport(refresh);
      return;
    }
    if(activeJob(target.job_status)||target.status==='decomposing'){
      toast(`《${target.title}》正在后台拆解中，可点击「暂停」或查看右侧进度`);
      openPanel='';
      openPopover('done');
      await openBookBreakdown(target.id);
      return;
    }
    // If the book has a paused or failed job (e.g. after client restart), smartly resume it directly!
    if(['paused','failed'].includes(target.job_status)&&target.latest_job_id){
      try{
        await api.post(`/staging/${enc(target.id)}/corpus/jobs/${enc(target.latest_job_id)}`,{
          action:'resume',
          retry_failed:true,
          options:{concurrency:4},
        });
        selectedBookId=target.id;
        toast(`已继续拆解《${target.title}》（接续上次进度，切换其他板块不会中断）`);
        if(ctx.alive()){
          await refresh();
          openPanel='';
          openPopover('done');
          await openBookBreakdown(target.id);
        }
        return;
      }catch(resumeErr){
        // If incompatible runtime/config prevented direct resume, cancel the stale job and start fresh cleanly!
        await api.post(`/staging/${enc(target.id)}/corpus/jobs/${enc(target.latest_job_id)}`,{action:'cancel'}).catch(()=>{});
      }
    }
    const sampleMode=fastMode?'key_chapters':'all_chapters';
    const req={
      kind:'targeted',
      options:{
        extent:'complete',
        note:fastMode?'一键快速精拆（12章核心样本 · 4路并发）':'一键全书智能打包通拆（100%正文章节覆盖 · 4路并发）',
        sample_mode:sampleMode,
        sample_count:12,
        chunk_chars:14000,
        concurrency:4,
        max_input_chars:64000,
        auto_approve:true,
      },
    };
    await api.post(`/staging/${enc(target.id)}/corpus/jobs`,req);
    selectedBookId=target.id;
    const autoTypeHint=target.combo_id?'':'，拆解完成后将依据拆解资料精准匹配频道、主/子类型与流派组合';
    toast(`已在后台启动《${target.title}》${fastMode?'快速精拆（12章）':'全书通拆'}${autoTypeHint}（切换其他板块不会中断）`);
    if(ctx.alive()){
      await refresh();
      openPanel='';
      openPopover('done');
      await openBookBreakdown(target.id);
    }
  }

  async function pauseDecomposeTarget(){
    const parts=getPartitions();
    const activeTarget=parts.running[0]||resolveTargetBook('pending');
    if(!activeTarget||!activeTarget.latest_job_id){
      toast('当前没有正在运行的拆解任务',true);
      return;
    }
    await api.post(`/staging/${enc(activeTarget.id)}/corpus/jobs/${enc(activeTarget.latest_job_id)}`,{action:'pause'});
    toast(`已请求暂停《${activeTarget.title}》（当前批次完成后安全停住，随时可点「继续拆解」）`);
    await refresh();
  }

  async function cancelDecomposeTarget(){
    const parts=getPartitions();
    const activeTarget=parts.running[0]||resolveTargetBook('pending');
    if(!activeTarget||!activeTarget.latest_job_id){
      toast('当前没有需要重置的拆解任务',true);
      return;
    }
    await api.post(`/staging/${enc(activeTarget.id)}/corpus/jobs/${enc(activeTarget.latest_job_id)}`,{action:'cancel'});
    toast(`已取消并重置《${activeTarget.title}》的旧任务，现在可以重新开始拆解`);
    await refresh();
  }

  async function runOneClickExtract(btn){
    const target=resolveTargetBook('knowledge');
    if(!target){
      toast('拆解库里还没有小说，请先导入小说',true);
      openImport(refresh);
      return;
    }
    const res=await api.post(`/staging/${enc(target.id)}/extract-knowledge`,{
      use_llm:deepExtract,
      background:true,
    });
    if(res.async&&res.task){
      toast(`已在后台启动《${target.title}》知识提取，完成后将存入右侧「知识仓库」`);
      if(ctx.alive()){
        await refresh();
        openPanel='';
        openPopover('knowledge');
      }
      return;
    }
    const c=res.counts||{};
    toast(`《${target.title}》知识已存入「知识仓库」：概念 ${c.type_concepts||0} 条 · 实文 ${c.verified_excerpts||0} 段 · 情绪模块 ${c.emotion_modules||0} 项`);
    if(ctx.alive()){
      await refresh();
      openPanel='';
      openPopover('knowledge');
      await openKnowledgeBreakdown(target.id);
    }
  }

  async function toggleAutoDecompose(){
    if(autoState.decompose?.running){
      await api.post('/auto-pipeline/stop',{name:'decompose'});
      toast('已发送停止自动顺序拆解指令');
    }else{
      const parts=getPartitions();
      if(!parts.pending.length){
        toast('待拆解仓库暂无库存小说',true);
        return;
      }
      await api.post('/auto-pipeline/decompose',{fast_12:fastMode});
      toast(`已启动自动顺序拆解（${fastMode?'12章快拆':'全书打包通拆'}），将按顺序拆完仓库全部 ${parts.pending.length} 本小说`);
    }
    await refresh();
  }

  async function pushStagingWarehouse(warehouse='all',bookId=''){
    const res=await api.post('/staging/push-warehouse',{warehouse,book_id:bookId});
    toast(res.message||(res.already_empty?'仓库已清空，无待推送资料':'已推送至主资料库并清出仓库'),Boolean(res.already_empty));
    await refresh();
  }

  async function toggleAutoUpdate(){
    if(autoState.update_materials?.running){
      await api.post('/auto-pipeline/stop',{name:'update_materials'});
      toast('已发送停止自动更新指令');
      await refresh();
      return;
    }
    const parts=getPartitions();
    // If there are already-extracted/decomposed books waiting in warehouse, push & clear them immediately!
    if(parts.donePending.length+parts.kbPending.length>0){
      await pushStagingWarehouse('all');
      return;
    }
    if(!parts.kbUnextracted.length){
      toast('所有书籍资料均已推送入主知识库，仓库已清空，无需重复推送');
      return;
    }
    await api.post('/auto-pipeline/update-materials',{use_llm:deepExtract});
    toast(`已启动批量提取并入库，将同步剩余 ${parts.kbUnextracted.length} 本新书至类型知识库并自动清出仓库`);
    await refresh();
  }

  $('#chkFast12',ctx.content).onchange=e=>{fastMode=e.target.checked;updateModeLabels();};
  $('#chkDeepExtract',ctx.content).onchange=e=>{deepExtract=e.target.checked;updateModeLabels();};
  btnPending.onclick=()=>openPopover('pending');
  btnDone.onclick=()=>{detailBookId='';detailData=null;detailSectionKey='';openPopover('done');};
  btnKnowledge.onclick=()=>{kbBookId='';kbData=null;kbSectionKey='';openPopover('knowledge');};
  btnAutoDecompRail.onclick=e=>busy(e.currentTarget,()=>toggleAutoDecompose());
  btnAutoUpdateRail.onclick=e=>busy(e.currentTarget,()=>toggleAutoUpdate());
  $('#btnOneClickDecompose',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOneClickDecompose(e.currentTarget));
  $('#btnDecompStart',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOneClickDecompose(e.currentTarget));
  $('#btnDecompPause',ctx.content).onclick=e=>busy(e.currentTarget,()=>pauseDecomposeTarget());
  $('#btnDecompCancel',ctx.content).onclick=e=>busy(e.currentTarget,()=>cancelDecomposeTarget());
  $('#btnOneClickExtract',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOneClickExtract(e.currentTarget));
  $('#btnExtractStart',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOneClickExtract(e.currentTarget));
  $('#btnExtractPause',ctx.content).onclick=e=>busy(e.currentTarget,()=>toggleAutoUpdate());
  $('#cleanupStorageBtn',ctx.content).onclick=()=>openStorageCleanupModal(refresh);
  $('#importBooks',ctx.content).onclick=()=>openImport(refresh);
  updateModeLabels();

  async function refresh(){
    clearTimeout(timer);
    const data=await api.get('/staging',ctx.signal);
    if(!ctx.alive())return;
    books=data.books||[];
    autoState=data.auto||{decompose:{running:false},update_materials:{running:false}};
    renderSummaryBar();
    if(openPanel==='pending')renderPendingPopover();
    if(openPanel==='done'){
      if(detailBookId&&detailData?.job&&activeJob(detailData.job.status)){
        const updated=await api.get(`/staging/${enc(detailBookId)}/breakdown`,ctx.signal).catch(()=>null);
        if(ctx.alive()&&updated){detailData=updated;}
      }
      renderDonePopover();
    }
    if(openPanel==='knowledge'){
      if(kbBookId&&autoState.update_materials?.running){
        const updated=await api.get(`/staging/${enc(kbBookId)}/breakdown`,ctx.signal).catch(()=>null);
        if(ctx.alive()&&updated){kbData=updated;}
      }
      renderKnowledgePopover();
    }
    const parts=getPartitions();
    if(parts.running.length>0||autoState.decompose?.running||autoState.update_materials?.running){
      timer=setTimeout(poll,2500);
    }
  }
  async function poll(){
    try{await refresh();}
    catch(error){if(ctx.alive()&&error.name!=='AbortError')timer=setTimeout(poll,5000);}
  }
  await refresh();
}
