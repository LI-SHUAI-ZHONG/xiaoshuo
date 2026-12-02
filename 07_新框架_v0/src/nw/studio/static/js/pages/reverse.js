import {api,enc} from '../api.js';
import {$,$$,esc,icon,loading,modal,busy,toast,fail,number} from '../ui.js';
import {openStorageCleanupModal} from './staging.js';
import {comboBadgeHtml,openBookComboModal} from '../components/ComboPicker.js';

const SIDE_LINKS=[
  ['reverse','反推工作台','reverse'],
  ['staging?tab=reverse','单段反推实验室','search'],
  ['staging','前往拆解库','decompose'],
  ['radar','扫榜雷达','spark'],
];

const STATUS_META={
  observing:{label:'观察中（孤例·防污染）',cls:''},
  common_defect:{label:'高频共性缺陷',cls:'amber'},
  verified_fix:{label:'已验证最佳方案',cls:'green'},
  conflict_blocked:{label:'冲突拦截（禁止入库）',cls:'error'},
  applied:{label:'已启用生效',cls:'blue'},
  rolled_back:{label:'已停用回滚',cls:''},
};

function decodeRevBuffer(buf, encName){
  try{return new TextDecoder(encName,{fatal:true}).decode(buf);}
  catch{
    const fb=encName==='utf-8'?'gb18030':'utf-8';
    return new TextDecoder(fb,{fatal:true}).decode(buf);
  }
}

function openImportReverse(refresh){
  modal('导入小说到待反推仓库',`<div class="stack">
    <label class="field"><span>选择 TXT / Markdown 文件，可多选（单本最大 64 MiB，只进待反推仓库）</span><input type="file" id="revFiles" accept=".txt,.md,text/plain,text/markdown" multiple></label>
    <label class="field"><span>或直接填写本机文件路径（推荐超长篇大文件秒级直导，每行一个路径）</span><textarea id="revLocalPaths" rows="2" placeholder="例如：D:\\小说下载\\凡人修仙传.txt"></textarea></label>
    <label class="field"><span>文本编码（解码失败会自动尝试切换 UTF-8 / GB18030）</span><select id="revEnc"><option value="utf-8">UTF-8（自动兼容 GBK）</option><option value="gb18030">GB18030 / GBK</option></select></label>
    <div id="revImportRes" role="status"></div>
  </div>`,'<button class="secondary" data-close-modal>取消</button><button class="button" id="confirmRevImport">导入到待反推仓库</button>');
  $('#confirmRevImport').onclick=ev=>busy(ev.currentTarget,async()=>{
    const files=[...$('#revFiles').files];
    const localPaths=String($('#revLocalPaths')?.value||'').split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
    if(!files.length&&!localPaths.length)throw new Error('请先选择文件或填写本机 TXT 路径');
    const encName=$('#revEnc').value;
    let count=0;
    const errors=[];
    for(const file of files){
      try{
        if(file.size>64*1024*1024)throw new Error('文件超过 64 MiB');
        const text=decodeRevBuffer(await file.arrayBuffer(),encName);
        await api.post('/reverse-hub/import',{filename:file.name,text});
        count++;
      }catch(err){errors.push(`${file.name}：${err.message}`);}
    }
    for(const lp of localPaths){
      try{
        await api.post('/reverse-hub/import',{local_path:lp});
        count++;
      }catch(err){errors.push(`${lp}：${err.message}`);}
    }
    if(count)await refresh();
    if(errors.length){
      $('#revImportRes').textContent=`已导入 ${count} 本。${errors.join('；')}`;
      return;
    }
    $('#modalBackdrop').close();
    toast(`已导入 ${count} 本小说到待反推仓库`);
  });
}

export async function render(ctx){
  ctx.sidebar('反推库',SIDE_LINKS,'<strong>四层防污染修复闭环</strong>待反推仓库自动逐本压测 → 6 大根因聚类 → 跨书共性过滤 + 局部资产优先 → 隔离沙盒零退化验证 → 一键启用与随时回滚。');

  let queue=[];
  let warehouse={buckets:[],total_clusters:0,verified_total:0,applied_total:0,blocked_total:0};
  let autoState={reverse:{running:false}};
  let bgRevRunning=false;
  let bgOptRunning=false;
  let selectedBookId='';
  let deepReverse=false;        // 不勾=0-Token 极速反推；勾=AI深度复刻盲评
  let requireCrossBook=true;    // 默认勾选：仅限跨书共性(≥2书)防个案过拟合污染
  let openPanel='';             // '' | 'pending' | 'issues'
  let activeBucketId='';        // 右侧反推问题仓库中当前点开的问题分类 id
  let timer=null;

  ctx.content.innerHTML=`<div class="page decomp-hub">
    <div class="decomp-hub-head">
      <div>
        <div class="eyebrow">REVERSE PROBE HUB · 自动反推压测 & 四层防污染修复</div>
        <h1>反推库</h1>
      </div>
      <div class="row wrap">
        <a class="secondary" href="#/staging?tab=reverse">单段手工反推</a>
        <button class="secondary" id="cleanupReverseStorageBtn" title="安全清理已完成书籍的本地 TXT 缓存（保留全部反推报告与修复方案）">清理缓存</button>
        <button class="button" id="importReverseBooks">${icon('plus')} 导入待反推小说</button>
      </div>
    </div>

    <div class="decomp-stage" id="revStage">
      <div class="decomp-rail">
        <button type="button" class="decomp-warehouse-trigger" id="btnRevPending" aria-expanded="false">
          <span class="wh-badge" id="revPendingBadge">0</span>
          ${icon('inbox')}
          <strong>待反推<br>仓库</strong>
        </button>
        <button type="button" class="decomp-auto-rail-btn" id="btnAutoReverseRail" title="按顺序自动反推待反推仓库里的全部小说，直到库存清空">
          ${icon('play')} <span>自动反推</span>
        </button>
      </div>

      <div class="decomp-center">
        <div class="decomp-hero-actions">
          <div class="decomp-action-col">
            <button type="button" class="decomp-big-btn reverse-run" id="btnOneClickReverse">
              <span class="decomp-big-icon">${icon('reverse')}</span>
              <span class="decomp-big-title">一键反推</span>
              <span class="decomp-big-sub" id="revRunSub">0-Token 管线与门禁压测</span>
            </button>
            <div class="row wrap" id="revCtrlBar" style="gap:6px;justify-content:center;margin-top:4px">
              <button type="button" class="button" id="btnRevStart" style="padding:5px 12px;font-size:12px">▶ 开始反推</button>
              <button type="button" class="secondary" id="btnRevPause" style="padding:5px 12px;font-size:12px" disabled>⏸ 暂停</button>
              <button type="button" class="ghost" id="btnRevReset" style="padding:5px 10px;font-size:12px" hidden title="将当前书反推状态复位为待反推，方便重新运行">↺ 重置</button>
            </div>
            <label class="decomp-option-toggle" title="不勾选=0-Token 极速压测；勾选=调用 AI 逆向蓝图 + 沙盒复刻盲评">
              <input type="checkbox" id="chkDeepReverse">
              <span>AI 深度复刻评判</span>
            </label>
            <span class="decomp-option-hint" id="revRunHint">未勾选：极速抽取 3 段代表场景压测并聚类</span>
          </div>

          <div class="decomp-action-col">
            <button type="button" class="decomp-big-btn extract" id="btnOneClickOptimize">
              <span class="decomp-big-icon">${icon('shield')}</span>
              <span class="decomp-big-title">智能寻优修复</span>
              <span class="decomp-big-sub" id="revOptSub">跨书聚类 + 沙盒零退化验证</span>
            </button>
            <div class="row wrap" id="optCtrlBar" style="gap:6px;justify-content:center;margin-top:4px">
              <button type="button" class="button" id="btnOptStart" style="padding:5px 12px;font-size:12px">▶ 开始寻优</button>
              <button type="button" class="secondary" id="btnOptApplyAll" style="padding:5px 12px;font-size:12px" title="先经四层防污染审计与沙盒零退化验证，再将所有合格局部资产一键写入主资料库并同步类型知识库">🚀 一键入库主资料库</button>
            </div>
            <label class="decomp-option-toggle" title="默认勾选：同类问题需在同题材至少 2 本书反复出现才生成修复，防止单本孤例带偏正常写作">
              <input type="checkbox" id="chkCrossBook" checked>
              <span>仅限跨书共性（≥2书）</span>
            </label>
            <span class="decomp-option-hint" id="revOptHint">已开启防污染护栏：孤例仅观察，不改正常写作</span>
          </div>
        </div>

        <div class="decomp-active-pill" id="revTargetPill">
          <span>正在读取反推库…</span>
        </div>
      </div>

      <div class="decomp-rail">
        <button type="button" class="decomp-warehouse-trigger" id="btnRevIssues" aria-expanded="false">
          <span class="wh-badge" id="revIssuesBadge">0</span>
          ${icon('warehouse')}
          <strong>反推问题<br>仓库</strong>
        </button>
        <button type="button" class="decomp-auto-rail-btn" id="btnQuickVerifyRail" title="对反推问题仓库执行沙盒零退化寻优验证">
          ${icon('shield')} <span>沙盒寻优</span>
        </button>
      </div>

      <aside class="decomp-popover left-narrow" id="revPendingPop" hidden aria-label="待反推小说仓库"></aside>
      <aside class="decomp-popover right-medium" id="revIssuesPop" hidden aria-label="反推问题修复仓库"></aside>
    </div>
  </div>`;

  const pendingPop=$('#revPendingPop',ctx.content);
  const issuesPop=$('#revIssuesPop',ctx.content);
  const btnPending=$('#btnRevPending',ctx.content);
  const btnIssues=$('#btnRevIssues',ctx.content);
  const btnAutoRail=$('#btnAutoReverseRail',ctx.content);

  function getQueued(){
    return queue.filter(q=>q.status==='queued'||q.status==='failed');
  }

  function resolveTargetBook(){
    if(selectedBookId){
      const found=queue.find(q=>q.book_id===selectedBookId);
      if(found)return found;
    }
    return queue.find(q=>q.status==='queued')||queue[0]||null;
  }

  function closePopovers(){
    if(!openPanel)return;
    openPanel='';
    pendingPop.hidden=true;
    issuesPop.hidden=true;
    btnPending.classList.remove('active');
    btnIssues.classList.remove('active');
    btnPending.setAttribute('aria-expanded','false');
    btnIssues.setAttribute('aria-expanded','false');
  }

  function openPopover(which){
    if(openPanel===which){closePopovers();return;}
    openPanel=which;
    pendingPop.hidden=which!=='pending';
    issuesPop.hidden=which!=='issues';
    btnPending.classList.toggle('active',which==='pending');
    btnIssues.classList.toggle('active',which==='issues');
    btnPending.setAttribute('aria-expanded',String(which==='pending'));
    btnIssues.setAttribute('aria-expanded',String(which==='issues'));
    if(which==='pending')renderPendingPopover();
    if(which==='issues')renderIssuesPopover();
  }

  const onDocPointerDown=e=>{
    if(!openPanel)return;
    if($('#modalBackdrop')?.open||$('#drawer')?.open)return;
    const t=e.target;
    if(pendingPop.contains(t)||issuesPop.contains(t)||btnPending.contains(t)||btnIssues.contains(t))return;
    closePopovers();
  };
  const onKeyDown=e=>{if(e.key==='Escape'&&openPanel)closePopovers();};
  document.addEventListener('pointerdown',onDocPointerDown);
  document.addEventListener('keydown',onKeyDown);
  ctx.onCleanup(()=>{
    clearTimeout(timer);
    document.removeEventListener('pointerdown',onDocPointerDown);
    document.removeEventListener('keydown',onKeyDown);
  });

  function updateModeLabels(){
    $('#revRunSub').textContent=deepReverse?'AI 逆向蓝图 + 沙盒复刻盲评':'0-Token 管线与门禁压测';
    $('#revRunHint').textContent=deepReverse?'已勾选：深度找文风/态度/用词缺口并入问题库':'未勾选：极速抽取 3 段代表场景压测并聚类';
    $('#revOptHint').textContent=requireCrossBook?'已开启防污染护栏：孤例仅观察，≥2书共性才寻优':'已放宽：允许对单书发现的问题也执行沙盒验证';
  }

  function renderSummary(){
    const qPending=getQueued();
    const revAuto=autoState.reverse||{};
    const isAutoRunning=Boolean(revAuto.running);
    $('#revPendingBadge').textContent=String(qPending.length);
    $('#revPendingBadge').classList.toggle('running',isAutoRunning);
    $('#revIssuesBadge').textContent=String(warehouse.total_clusters||0);
    $('#revIssuesBadge').classList.toggle('running',(warehouse.total_clusters||0)>0);

    btnAutoRail.classList.toggle('danger-stop',isAutoRunning);
    btnAutoRail.disabled=!isAutoRunning&&!qPending.length;
    btnAutoRail.innerHTML=isAutoRunning?`${icon('pause')} <span>暂停自动</span>`:(qPending.length?`${icon('play')} <span>开始自动反推</span>`:`${icon('check')} <span>队列已空</span>`);

    const runningItem=queue.find(q=>q.status==='running')||null;
    const target=runningItem||resolveTargetBook();
    const isAnyRevRunning=Boolean(isAutoRunning||bgRevRunning||runningItem);
    const btnRS=$('#btnRevStart',ctx.content);
    const btnRP=$('#btnRevPause',ctx.content);
    const btnRR=$('#btnRevReset',ctx.content);
    if(btnRS&&btnRP&&btnRR){
      btnRS.disabled=!target||isAnyRevRunning;
      btnRS.textContent=isAnyRevRunning?'反推中…':(target?.status==='failed'?'▶ 继续反推':'▶ 开始反推');
      btnRP.disabled=!isAnyRevRunning;
      btnRR.hidden=!(target&&['running','failed','done'].includes(target.status));
    }
    const remClusters=warehouse.total_clusters||0;
    const pushedTotal=warehouse.pushed_total||0;
    const btnOS=$('#btnOptStart',ctx.content);
    if(btnOS){
      btnOS.disabled=bgOptRunning||remClusters===0;
      btnOS.textContent=bgOptRunning?'寻优中…':(remClusters===0?'✓ 无待寻优项':'▶ 开始寻优');
    }
    const btnOA=$('#btnOptApplyAll',ctx.content);
    if(btnOA){
      btnOA.disabled=bgOptRunning||remClusters===0;
      btnOA.textContent=remClusters===0
        ?`✓ 仓库已清空（累计入主库 ${pushedTotal} 项）`
        :`🚀 一键入库并清出（${remClusters} 项）`;
    }

    const pill=$('#revTargetPill');
    if(isAutoRunning){
      pill.innerHTML=`<span class="tag blue">自动顺序反推中</span><strong>${esc(revAuto.current_book_title||'队列运行中')}</strong><span>已完成 ${revAuto.processed||0}/${revAuto.total||'?'} 本（成功 ${revAuto.succeeded||0}）</span>`;
      return;
    }
    if(runningItem||bgRevRunning){
      pill.innerHTML=`<span class="tag blue">后台反推中</span><strong>${esc(runningItem?.title||target?.title||'压测中')}</strong><span>切换其他板块不会中断 · 可点「暂停」停止</span>`;
      return;
    }
    if(!target){
      pill.innerHTML=`<span>待反推仓库暂无小说 · 问题仓库剩余 ${remClusters} 项（累计已入主库 ${pushedTotal} 项）· 可从 <a class="text-link" href="#/radar">扫榜雷达</a> 送书</span>`;
      return;
    }
    pill.innerHTML=`<span>当前目标：</span><strong>${esc(target.title)}</strong>${comboBadgeHtml(target,{compact:true})}<span>${number(target.words)} 字 · ${target.chapter_count||0} 章 · 问题仓待推 ${remClusters} 项${pushedTotal?`（累计已入主库 ${pushedTotal} 项）`:''}</span><button type="button" class="secondary" style="padding:2px 8px;font-size:11px" id="btnSetRevTargetCombo">设定频道/流派</button>`;
    $('#btnSetRevTargetCombo',pill)?.addEventListener('click',()=>openBookComboModal(target,refresh));
  }

  function renderPendingPopover(){
    const revAuto=autoState.reverse||{};
    const isAutoRunning=Boolean(revAuto.running);
    const scrollTop=pendingPop.querySelector('.decomp-pop-body')?.scrollTop||0;
    const statusMap={queued:'待反推',running:'反推中',done:'已反推',failed:'失败'};
    pendingPop.innerHTML=`
      <div class="decomp-pop-head">
        <h3>待反推仓库（待跑 ${getQueued().length} / 共 ${queue.length}）</h3>
        <button type="button" class="ghost" style="padding:2px 6px" id="closeRevPending">×</button>
      </div>
      <div class="decomp-pop-body">
        ${queue.length?queue.map(q=>{
          const isSel=resolveTargetBook()?.book_id===q.book_id;
          return `<div class="wh-book-item ${isSel?'selected':''}" data-pick-rev="${esc(q.book_id)}" role="button" tabindex="0">
            <div class="wh-book-row">
              <span class="wh-book-title">${esc(q.title)}</span>
              ${q.from_radar?'<span class="tag blue" style="font-size:10px;padding:1px 5px">扫榜</span>':''}
            </div>
            <div class="wh-book-meta">
              ${comboBadgeHtml(q,{compact:true})}
              <button type="button" class="ghost" style="padding:1px 5px;font-size:10px" data-edit-rev-combo="${esc(q.book_id)}">改组合</button>
            </div>
            <div class="wh-book-meta">
              <span>${number(q.words)} 字 · ${q.chapter_count||0} 章</span>
              <span class="tag ${q.status==='done'?'green':q.status==='running'?'blue':q.status==='failed'?'amber':''}" style="font-size:10px;padding:1px 5px">${esc(statusMap[q.status]||q.status)}${q.gaps_found?` · ${q.gaps_found}问题`:''}</span>
            </div>
            ${q.last_error?`<div class="error" style="font-size:10px">${esc(q.last_error.slice(0,70))}</div>`:''}
          </div>`;
        }).join(''):`<div class="empty-state" style="padding:28px 12px"><p class="muted" style="font-size:12px">待反推仓库为空<br>可在扫榜雷达点「进待反推」或「批量进待反推」。</p><a class="secondary" href="#/radar" style="margin-top:8px">去扫榜雷达选书</a></div>`}
      </div>
      <div class="decomp-pop-footer">
        <button type="button" class="${isAutoRunning?'danger':(getQueued().length?'button':'secondary')}" style="padding:5px 10px;font-size:11px;width:100%" id="popAutoRevBtn" ${!isAutoRunning&&!getQueued().length?'disabled':''}>${isAutoRunning?'⏹ 停止自动顺序反推':(getQueued().length?`▶ 自动顺序反推全部待跑（${getQueued().length} 本）`:'✓ 待反推队列已清空')}</button>
      </div>`;
    $('#closeRevPending',pendingPop).onclick=closePopovers;
    $('#popAutoRevBtn',pendingPop).onclick=e=>busy(e.currentTarget,()=>toggleAutoReverse());
    $$('[data-edit-rev-combo]',pendingPop).forEach(btn=>{
      btn.onclick=e=>{
        e.stopPropagation();
        const item=queue.find(x=>x.book_id===btn.dataset.editRevCombo);
        if(item)openBookComboModal(item,refresh);
      };
    });
    $$('[data-pick-rev]',pendingPop).forEach(el=>{
      el.onclick=()=>{
        selectedBookId=el.dataset.pickRev;
        renderSummary();
        renderPendingPopover();
        toast(`已选中《${queue.find(x=>x.book_id===selectedBookId)?.title||''}》`);
      };
    });
    const body=pendingPop.querySelector('.decomp-pop-body');
    if(body)body.scrollTop=scrollTop;
  }

  function renderIssuesPopover(){
    const buckets=warehouse.buckets||[];
    const scrollTop=issuesPop.querySelector('.decomp-pop-body')?.scrollTop||0;

    // 视图 2：某问题根因分类下的聚类条目 + 四层防污染沙盒报告 + 一键启用/回滚
    if(activeBucketId){
      const b=buckets.find(x=>x.id===activeBucketId);
      const items=b?.items||[];
      issuesPop.innerHTML=`
        <div class="decomp-pop-head">
          <button type="button" class="ghost" style="padding:2px 8px;font-size:12px" id="backToBuckets">← 返回分类</button>
          <h3>${esc(b?.name||'问题详情')}（${items.length}）</h3>
          <button type="button" class="ghost" style="padding:2px 6px" id="closeRevIssues">×</button>
        </div>
        <div class="decomp-pop-body">
          ${items.length?items.map(c=>{
            const sm=STATUS_META[c.status]||{label:c.status,cls:''};
            const bf=c.best_fix||{};
            const sb=c.sandbox_check||{};
            const canApply=c.status==='verified_fix'||c.status==='rolled_back';
            const canRollback=c.status==='applied';
            return `<div class="wh-detail-card">
              <div class="row spread wrap">
                <strong>${esc(c.title)}</strong>
                <span class="tag ${sm.cls}" style="font-size:10px">${esc(sm.label)}</span>
              </div>
              <div class="wh-book-meta">
                <span>命中 ${c.evidence_count} 次 · 涉及 ${c.book_count} 本书</span>
                ${c.combo_label?`<span class="tag ${c.combo_channel==='female'?'female':'male'}" style="font-size:10px;padding:1px 6px">${esc(c.combo_label)}</span>`:((c.genre_tags||[]).length?`<span>· 题材 ${esc(c.genre_tags.join(','))}</span>`:'')}
              </div>
              ${(c.book_titles||[]).length?`<p style="font-size:11px">来源书目：${esc(c.book_titles.slice(0,4).join('、'))}</p>`:''}
              ${c.description?`<p>${esc(c.description)}</p>`:''}
              ${bf.summary?`<div class="wh-after-box">
                <div><strong>最佳局部修复方案（${esc(bf.layer_label||bf.fix_layer||'')}）</strong></div>
                <div>${esc(bf.summary)}</div>
                ${bf.rationale?`<small class="muted">${esc(bf.rationale)}</small>`:''}
              </div>`:''}
              ${sb.checks?.length?`<div style="font-size:11px;padding:6px 8px;border-radius:6px;background:var(--bg-panel);border:1px solid var(--border)">
                <strong>沙盒零退化验证：${sb.passed?`通过（${sb.before_score} → ${sb.after_score}，+${sb.delta}）`:'已拦截（存在污染/冲突风险）'}</strong>
                ${sb.checks.map(ck=>`<div style="margin-top:2px;color:${ck.passed?'var(--success)':'var(--danger)'}">${ck.passed?'✓':'✗'} ${esc(ck.name)}：${esc(ck.detail)}</div>`).join('')}
              </div>`:''}
              <div class="row wrap" style="gap:6px;margin-top:4px">
                ${canApply?`<button type="button" class="button" style="padding:4px 10px;font-size:11px" data-apply-cluster="${esc(c.id)}">一键启用最佳方案</button>`:''}
                ${canRollback?`<button type="button" class="secondary" style="padding:4px 10px;font-size:11px" data-rollback-cluster="${esc(c.id)}">停用并回滚</button>`:''}
                ${!canApply&&!canRollback?`<button type="button" class="secondary" style="padding:4px 10px;font-size:11px" data-verify-cluster="${esc(c.id)}">单独沙盒寻优验证</button>`:''}
              </div>
            </div>`;
          }).join(''):'<p class="muted" style="padding:14px">该分类暂未发现反推问题。</p>'}
        </div>
        <div class="decomp-pop-footer">
          <span>仅通过沙盒零退化验证的局部方案才允许启用</span>
        </div>`;
      $('#backToBuckets',issuesPop).onclick=()=>{activeBucketId='';renderIssuesPopover();};
      $('#closeRevIssues',issuesPop).onclick=closePopovers;
      $$('[data-verify-cluster]',issuesPop).forEach(btn=>btn.onclick=e=>busy(e.currentTarget,async()=>{
        const res=await api.post('/reverse-hub/optimize',{require_cross_book:false,cluster_id:btn.dataset.verifyCluster});
        warehouse=res.warehouse;
        renderSummary();
        renderIssuesPopover();
        toast(res.verified_count?'沙盒零退化验证通过，已生成可启用最佳方案！':'沙盒检测到冲突或退化风险，已自动拦截',!res.verified_count);
      }));
      $$('[data-apply-cluster]',issuesPop).forEach(btn=>btn.onclick=e=>busy(e.currentTarget,async()=>{
        const res=await api.post(`/reverse-hub/clusters/${enc(btn.dataset.applyCluster)}/apply`,{purge_after_apply:true});
        warehouse=res.warehouse;
        renderSummary();
        renderIssuesPopover();
        const comboHit=(res.affected_combos||[]).map(x=>x.label).join('、');
        toast(`已推送至精准方案库并从反推仓库清除${comboHit?`（${comboHit}）`:''}`);
      }));
      $$('[data-rollback-cluster]',issuesPop).forEach(btn=>btn.onclick=e=>busy(e.currentTarget,async()=>{
        const res=await api.post(`/reverse-hub/clusters/${enc(btn.dataset.rollbackCluster)}/rollback`,{});
        warehouse=res.warehouse;
        renderSummary();
        renderIssuesPopover();
        toast('已一键停用并回滚，正常写作已恢复原状');
      }));
      return;
    }

    // 视图 1：6 大问题根因分类竖排列表（已推送完成的项自动清出仓库，仅展示仍待处理的问题）
    const remTotal=warehouse.total_clusters||0;
    const pushedTotal=warehouse.pushed_total||0;
    issuesPop.innerHTML=`
      <div class="decomp-pop-head">
        <h3>反推问题修复仓库（待处理 ${remTotal} 项）</h3>
        <button type="button" class="ghost" style="padding:2px 6px" id="closeRevIssues">×</button>
      </div>
      <div class="decomp-pop-body">
        <div class="wh-detail-card" style="margin-bottom:8px">
          <div class="row wrap" style="gap:6px">
            <span class="tag ${remTotal?'amber':'green'}">仓库待推 ${remTotal}</span>
            <span class="tag green">已验证待推 ${warehouse.verified_total||0}</span>
            <span class="tag blue">累计已入主库 ${pushedTotal}</span>
            ${warehouse.blocked_total?`<span class="tag error">冲突拦截 ${warehouse.blocked_total}</span>`:''}
          </div>
          <p style="font-size:11px">推送至主资料库成功后会自动从本仓库清除，不会残留或重复推送。</p>
        </div>
        ${remTotal>0?`<div class="wh-cat-list">
          ${buckets.map(b=>`
            <button type="button" class="wh-cat-row ${b.count===0?'is-empty':''}" data-open-bucket="${esc(b.id)}">
              <div style="min-width:0">
                <div class="wh-cat-name">${esc(b.name)}</div>
                <small class="muted" style="display:block;font-size:10.5px">${esc(b.desc)}</small>
              </div>
              <span class="wh-cat-count">${b.count} 项${b.verified_count?` · ${b.verified_count}待启`:''} ${icon('chevron')}</span>
            </button>
          `).join('')}
        </div>`:`<div class="empty-state" style="padding:28px 14px">
          <p style="font-size:12.5px;color:var(--success);margin:0 0 6px">✓ 反推问题仓库已清空</p>
          <p class="muted" style="font-size:11.5px;margin:0">${pushedTotal?`全部合格反推方案均已推送至主资料库并清出仓库（累计已入主库 ${pushedTotal} 项），不会重复推送。`:'当前无待处理的反推问题。导入新书反推后将自动聚类到此。'}</p>
        </div>`}
      </div>
      <div class="decomp-pop-footer" style="flex-direction:column;gap:6px">
        ${remTotal>0?`<button type="button" class="secondary" style="padding:5px 10px;font-size:11px;width:100%" id="popRunOptimize">🛡 仅执行沙盒寻优与零退化验证</button>`:''}
        <button type="button" class="${remTotal?'button':'secondary'}" style="padding:5px 10px;font-size:11px;width:100%" id="popApplyAllVerified" ${remTotal?'':'disabled'}>${remTotal?`🚀 一键验证并推送全部合格方案入主库并清出（${remTotal} 项）`:`✓ 仓库已清空（累计已入主库 ${pushedTotal} 项）`}</button>
      </div>`;
    $('#closeRevIssues',issuesPop).onclick=closePopovers;
    $('#popRunOptimize',issuesPop)?.addEventListener('click',e=>busy(e.currentTarget,()=>runOptimize()));
    $('#popApplyAllVerified',issuesPop).onclick=e=>busy(e.currentTarget,()=>runApplyAllVerified());
    $$('[data-open-bucket]',issuesPop).forEach(btn=>{
      btn.onclick=()=>{activeBucketId=btn.dataset.openBucket;renderIssuesPopover();};
    });
    const body=issuesPop.querySelector('.decomp-pop-body');
    if(body)body.scrollTop=scrollTop;
  }

  async function runOneClickReverse(){
    const target=resolveTargetBook();
    if(!target){
      toast('待反推仓库里还没有小说，请先导入或从扫榜雷达送入',true);
      openImportReverse(refresh);
      return;
    }
    const res=await api.post('/reverse-hub/run-book',{book_id:target.book_id,use_llm:deepReverse,background:true});
    if(res.async&&res.task){
      toast(`已在后台启动《${target.title||target.book_id}》反推，切换其他板块不会中断`);
      if(ctx.alive()){
        await refresh();
        timer=setTimeout(poll,2000);
      }
      return;
    }
    toast(`《${res.book_title}》反推完成：压测 ${res.excerpts_tested} 段，归入问题库 ${res.gaps_found} 项`);
    if(ctx.alive()){
      await refresh();
      openPanel='';
      openPopover('issues');
    }
  }

  async function runOptimize(){
    const res=await api.post('/reverse-hub/optimize',{require_cross_book:requireCrossBook,background:true});
    if(res.async&&res.task){
      toast('已在后台启动沙盒寻优与零退化验证，切换其他板块不会中断');
      if(ctx.alive()){
        await refresh();
        timer=setTimeout(poll,2000);
      }
      return;
    }
    warehouse=res.warehouse;
    renderSummary();
    if(openPanel==='issues')renderIssuesPopover();
    else openPopover('issues');
    toast(`沙盒寻优完成：已验证最佳方案 ${res.verified_count} 项 · 冲突拦截 ${res.blocked_count} 项 · 孤例观察 ${res.observing_kept} 项`);
  }

  async function runApplyAllVerified(){
    if(!(warehouse.total_clusters||0)){
      toast('反推问题仓库已清空，无待推送方案');
      return;
    }
    const includeSingle=!requireCrossBook;
    const res=await api.post('/reverse-hub/apply-all',{include_single_book_assets:includeSingle,purge_applied:true});
    warehouse=res.warehouse;
    renderSummary();
    if(openPanel==='issues')renderIssuesPopover();
    else openPopover('issues');
    if(!res.applied_count&&!res.purged_count&&res.observing_kept>0&&requireCrossBook){
      toast(`当前勾选了「仅限跨书共性（≥2书）」，有 ${res.observing_kept} 项单书反推方案暂在观察中；取消勾选后再点「一键入库」即可安全推送并清出单书局部卡`,true);
      return;
    }
    const comboHit=(res.affected_combos||[]).map(x=>x.label).slice(0,2).join('、');
    toast(`已安全推送 ${res.applied_count||0} 项并清出仓库 ${res.purged_count||0} 项（${comboHit?`命中组合：${comboHit} · `:''}当前剩余 ${warehouse.total_clusters||0} 项 · 累计入主库 ${warehouse.pushed_total||0} 项）`);
  }

  async function toggleAutoReverse(){
    if(autoState.reverse?.running){
      await api.post('/auto-pipeline/stop',{name:'reverse'});
      toast('已发送停止自动反推指令');
    }else{
      if(!getQueued().length){
        toast('待反推仓库暂无待跑库存小说',true);
        return;
      }
      await api.post('/auto-pipeline/reverse',{use_llm:deepReverse});
      toast('已启动自动顺序反推队列，将逐本反推直到库存清空');
    }
    await refresh();
  }

  async function pauseReverseTarget(){
    const runningItem=queue.find(q=>q.status==='running')||resolveTargetBook();
    await api.post('/reverse-hub/control',{book_id:runningItem?.book_id||'',action:'pause'});
    toast('已发送暂停反推指令（本段结束后安全停住，随时可再点开始）');
    await refresh();
  }

  async function resetReverseTarget(){
    const target=queue.find(q=>q.status==='running')||resolveTargetBook();
    if(!target){toast('请先在待反推仓库选中一本书',true);return;}
    await api.post('/reverse-hub/control',{book_id:target.book_id,action:'reset'});
    toast(`已将《${target.title}》复位为待反推状态，现在可以重新开始`);
    await refresh();
  }

  $('#chkDeepReverse',ctx.content).onchange=e=>{deepReverse=e.target.checked;updateModeLabels();};
  $('#chkCrossBook',ctx.content).onchange=e=>{requireCrossBook=e.target.checked;updateModeLabels();};
  btnPending.onclick=()=>openPopover('pending');
  btnIssues.onclick=()=>{activeBucketId='';openPopover('issues');};
  btnAutoRail.onclick=e=>busy(e.currentTarget,()=>toggleAutoReverse());
  $('#btnQuickVerifyRail',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOptimize());
  $('#btnOneClickReverse',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOneClickReverse());
  $('#btnRevStart',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOneClickReverse());
  $('#btnRevPause',ctx.content).onclick=e=>busy(e.currentTarget,()=>pauseReverseTarget());
  $('#btnRevReset',ctx.content).onclick=e=>busy(e.currentTarget,()=>resetReverseTarget());
  $('#btnOneClickOptimize',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOptimize());
  $('#btnOptStart',ctx.content).onclick=e=>busy(e.currentTarget,()=>runOptimize());
  $('#btnOptApplyAll',ctx.content).onclick=e=>busy(e.currentTarget,()=>runApplyAllVerified());
  $('#cleanupReverseStorageBtn',ctx.content).onclick=()=>openStorageCleanupModal(refresh);
  $('#importReverseBooks',ctx.content).onclick=()=>openImportReverse(refresh);
  updateModeLabels();

  async function refresh(){
    clearTimeout(timer);
    const data=await api.get('/reverse-hub',ctx.signal);
    if(!ctx.alive())return;
    queue=data.queue||[];
    warehouse=data.warehouse||warehouse;
    autoState=data.auto||{reverse:{running:false}};
    bgRevRunning=Boolean(data.bg_reverse_running);
    bgOptRunning=Boolean(data.bg_optimize_running);
    renderSummary();
    if(openPanel==='pending')renderPendingPopover();
    if(openPanel==='issues')renderIssuesPopover();
    if(autoState.reverse?.running||bgRevRunning||bgOptRunning||queue.some(q=>q.status==='running')){
      timer=setTimeout(poll,2500);
    }
  }
  async function poll(){
    try{await refresh();}
    catch(err){if(ctx.alive()&&err.name!=='AbortError')timer=setTimeout(poll,5000);}
  }
  await refresh();
}
