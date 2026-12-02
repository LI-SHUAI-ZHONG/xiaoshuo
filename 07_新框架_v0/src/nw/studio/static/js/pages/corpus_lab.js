import {api,enc} from '../api.js';
import {$,$$,esc,loading,busy,toast,fail} from '../ui.js';

const BUCKET_COLORS={
  schema_or_plumbing_gap:'red',
  gate_false_positive:'orange',
  kb_or_craft_missing:'blue',
  prompt_guidance_gap:'purple',
};

const SLOT_OPTIONS=[
  ['opening','开篇黄金三章'],
  ['confrontation','高压对峙交锋'],
  ['dialogue','日常与机锋对白'],
  ['action_reveal','动作爆发与能力亮相'],
  ['emotional_shock','情绪冲击与内心转折'],
  ['transition','跨时空转场与缓冲'],
  ['payoff','爽点反杀与收益兑现'],
  ['climax','卷末/阶段大高潮'],
  ['twist','信息差与剧情反转'],
  ['foreshadow','伏笔埋设与回收'],
  ['hook','章尾追读钩子'],
  ['daily_light','日常轻戏与群像烟火'],
  ['voice','全篇用词与语感基调'],
];

export async function renderCoverageAudit(container,ctx){
  container.innerHTML=loading();
  let filterDim='',filterStep='',filterCombo='';
  const combosData=await api.get('/combos',ctx.signal).catch(()=>({combos:[]}));
  if(!ctx.alive())return;
  const combos=combosData.combos||[];

  async function refresh(){
    const [audit,techData]=await Promise.all([
      api.get('/corpus/coverage-audit',ctx.signal),
      api.get(`/corpus/techniques?limit=120${filterDim?`&dimension=${enc(filterDim)}`:''}${filterStep?`&step=${enc(filterStep)}`:''}${filterCombo?`&combo_id=${enc(filterCombo)}`:''}`,ctx.signal),
    ]);
    if(!ctx.alive())return;
    const rc=audit.raw_counts||{};
    const dims=audit.dimensions||[];
    const steps=audit.steps||[];
    const gmat=audit.genre_matrix||[];
    const cards=techData.techniques||[];

    container.innerHTML=`<div class="stack" style="gap:16px">
      <div class="row spread wrap" style="align-items:center">
        <div>
          <h2 style="margin:0 0 4px">全量资料需求覆盖体检（题材 × 步骤 × 8维技法 × 使用方法）</h2>
          <p class="muted" style="margin:0;font-size:13px">检查现有资料库对 6 个制作步骤与 8 大核心写作技法的覆盖缺口，并一键整理已有拆解成果入库。</p>
        </div>
        <button class="button" id="reclassifyMaterialsBtn">整理已有资料并补齐四维路由</button>
      </div>
      ${audit.needs_reclassify?'<div class="notice warning">检测到资料库已有拆解指纹/方法/范例，但四维精准技法库尚未同步，建议点击上方按钮一键整理分类（0-Token）。</div>':''}

      <div class="row wrap" style="gap:10px">
        <span class="tag">暂存书 ${rc.staging_books||0} 本</span>
        <span class="tag">已拆解 ${rc.decomposed_books||0} 本</span>
        <span class="tag">四维技法卡 ${rc.craft_technique_cards||0} 条</span>
        <span class="tag blue">灵动用词卡 ${rc.expression_craft_cards||0} 条</span>
        <span class="tag blue">人物图鉴 ${rc.character_atlas_entries||0} 项</span>
        <span class="tag blue">态度组合卡 ${rc.attitude_expression_cards||0} 套</span>
        <span class="tag">工艺指纹 ${(rc.craft_fingerprints||0)+(rc.voice_fingerprints||0)} 组</span>
        <span class="tag">三检实文范例 ${rc.verified_excerpts||0} 条</span>
        <span class="tag">类型概念库 ${rc.type_concepts||0} 类</span>
        <span class="tag">05_写正文资料 ${rc.local_step_materials||0} 份</span>
      </div>

      <section class="card stack" style="gap:10px">
        <strong>一、8 大微观写作技法维度覆盖</strong>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px">
          ${dims.map(d=>{
            const cls=d.status==='ok'?'green':(d.status==='thin'?'orange':'red');
            return `<div class="card stack" style="gap:6px;padding:10px;cursor:pointer;border:${filterDim===d.id?'2px solid var(--accent,#2563eb)':''}" data-pick-dim="${esc(d.id)}">
              <div class="row spread"><strong style="font-size:13px">${esc(d.name)}</strong><span class="tag ${cls}">${d.count} 条</span></div>
              <p class="muted" style="margin:0;font-size:12px">${esc(d.description)}</p>
              <small class="muted">适用步骤：${esc((d.default_steps||[]).join(' / '))}</small>
            </div>`;
          }).join('')}
        </div>
      </section>

      <section class="card stack" style="gap:10px">
        <strong>二、6 个制作步骤与使用方法分布</strong>
        <div class="row wrap" style="gap:8px">
          ${steps.map(s=>`<button class="secondary" data-pick-step="${esc(s.step_id)}" style="${filterStep===s.step_id?'border-color:var(--accent,#2563eb);font-weight:600':''}">${esc(s.name)}（${s.count}）</button>`).join('')}
          ${(filterDim||filterStep)?'<button class="secondary" id="clearAuditFilter">清除筛选</button>':''}
        </div>
        <div class="row wrap" style="gap:8px">
          ${(audit.usage_modes||[]).map(u=>`<span class="tag">${esc(u.name)}：${u.count}</span>`).join('')}
        </div>
      </section>

      <section class="card stack" style="gap:10px">
        <strong>三、题材覆盖矩阵与缺口清单</strong>
        ${gmat.length?`<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:12px">
          <thead><tr style="text-align:left;border-bottom:1px solid var(--border,#ddd)">
            <th style="padding:6px">题材</th><th style="padding:6px">完整度</th><th style="padding:6px">技法卡</th><th style="padding:6px">概念知识</th><th style="padding:6px">仍缺写作维度</th><th style="padding:6px">仍缺步骤</th>
          </tr></thead>
          <tbody>${gmat.map(g=>`<tr style="border-bottom:1px solid var(--border,#eee)">
            <td style="padding:6px"><strong>${esc(g.name)}</strong></td>
            <td style="padding:6px"><span class="tag ${g.coverage_score>=70?'green':g.coverage_score>=35?'orange':'red'}">${g.coverage_score}%</span></td>
            <td style="padding:6px">${g.total_cards}</td>
            <td style="padding:6px">${g.has_type_concepts?'已建':'未建'}</td>
            <td style="padding:6px" class="muted">${esc((g.missing_dimensions||[]).slice(0,4).join('、')||'全部覆盖')}</td>
            <td style="padding:6px" class="muted">${esc((g.missing_steps||[]).join('、')||'全部覆盖')}</td>
          </tr>`).join('')}</tbody>
        </table></div>`:'<p class="muted">暂无可评估题材，请先导入并确认小说类型或运行整理。</p>'}
      </section>

      <section class="card stack" style="gap:10px">
        <div class="row spread wrap" style="align-items:center;gap:8px">
          <strong>四、四维精准技法卡明细（${cards.length} 条）</strong>
          <div class="row wrap" style="gap:8px;align-items:center">
            <select id="auditComboFilter" aria-label="按精准流派组合筛选" style="max-width:340px">
              <option value="">全部流派组合（含通用）</option>
              ${combos.map(c=>`<option value="${esc(c.id)}" ${filterCombo===c.id?'selected':''}>${esc(c.label)}（${c.counts?.techniques||0}技）</option>`).join('')}
            </select>
            <span class="muted" style="font-size:12px">严格按精准流派组合隔离投递</span>
          </div>
        </div>
        ${cards.length?`<div class="stack" style="gap:8px;max-height:420px;overflow:auto">${cards.map(c=>`<div class="card stack" style="gap:4px;padding:10px">
          <div class="row spread wrap">
            <strong>${esc(c.title)}</strong>
            <div class="row wrap" style="gap:4px">
              <span class="tag blue">${esc(c.craft_dimension_name)}</span>
              <span class="tag">${esc(c.scene_slot_name)}</span>
              <span class="tag">${esc(c.usage_mode_name)}</span>
            </div>
          </div>
          <p style="margin:0;font-size:13px">${esc(c.pattern_text)}</p>
          ${c.boundary_text?`<small class="muted">边界：${esc(c.boundary_text)}</small>`:''}
          <small class="muted">步骤：${esc((c.target_steps||[]).join('、'))} ｜ 题材：${esc((c.genre_tags||[]).join('、')||'全题材通用')} ｜ 来源：${esc(c.source_kind)}</small>
        </div>`).join('')}</div>`:'<p class="muted">当前筛选下暂无技法卡。可点击上方「整理已有资料并补齐四维路由」，或到「反推压测实验室」提炼入库。</p>'}
      </section>
    </div>`;

    $('#reclassifyMaterialsBtn',container)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
      const res=await api.post('/corpus/reclassify-materials',{});
      toast(`已整理并路由 ${res.reclassified_count||0} 条技法卡`);
      await refresh();
    }).catch(fail));
    $$('[data-pick-dim]',container).forEach(el=>el.onclick=()=>{
      const id=el.dataset.pickDim;filterDim=filterDim===id?'':id;refresh().catch(fail);
    });
    $$('[data-pick-step]',container).forEach(el=>el.onclick=()=>{
      const id=el.dataset.pickStep;filterStep=filterStep===id?'':id;refresh().catch(fail);
    });
    $('#clearAuditFilter',container)?.addEventListener('click',()=>{filterDim='';filterStep='';filterCombo='';refresh().catch(fail);});
    $('#auditComboFilter',container)?.addEventListener('change',e=>{filterCombo=e.target.value;refresh().catch(fail);});
  }

  await refresh();
}

export async function renderReverseLab(container,ctx,{prefillBookId=''}={}){
  container.innerHTML=loading();
  const [booksData,genresData,reportsData,combosData]=await Promise.all([
    api.get('/staging',ctx.signal),
    api.get('/genres',ctx.signal),
    api.get('/corpus/reverse-probes?limit=25',ctx.signal),
    api.get('/combos',ctx.signal).catch(()=>({combos:[]})),
  ]);
  if(!ctx.alive())return;

  const books=(booksData.books||[]).filter(b=>b.status!=='rejected');
  const genres=(genresData.genres||[]).flatMap(g=>[g,...(g.children||[])]).filter(g=>!g.parent_id);
  const combos=combosData.combos||[];
  const comboMap=Object.fromEntries(combos.map(c=>[c.id,c]));
  let reports=reportsData.reports||[];
  let activeReport=null;
  if(reports.length){
    try{
      activeReport=(await api.get(`/corpus/reverse-probes/${enc(reports[0].id)}`,ctx.signal)).report;
    }catch(_){}
  }
  if(!ctx.alive())return;

  function renderReportDetail(rep){
    if(!rep)return '<p class="muted">运行一次反推压测，或从右侧选择历史诊断报告查看详细缺口与复刻对比。</p>';
    const gaps=rep.gaps||[];
    const gate=rep.gate_audit||{};
    const plumb=rep.plumbing_audit||{};
    const comp=rep.comparison||{};
    const promoted=new Set(rep.promoted_ids||[]);
    const dimScores=comp.dimension_scores||[];
    const comboLabel=rep.combo_label||comboMap[rep.combo_id]?.label||'';
    return `<div class="stack" style="gap:12px">
      <div class="row spread wrap">
        <div>
          <h3 style="margin:0">${esc(rep.excerpt_title)}</h3>
          <small class="muted">模式：${esc(rep.mode)} ｜ 场景：${esc(rep.scene_slot_name)}${comboLabel?` ｜ 精准组合：${esc(comboLabel)}`:` ｜ 题材：${esc((rep.genre_ids||[]).join('、'))}`}</small>
        </div>
        <span class="tag ${rep.readiness_score>=80?'green':rep.readiness_score>=55?'orange':'red'}" style="font-size:14px">复刻就绪度 ${rep.readiness_score}/100</span>
      </div>
      <p style="margin:0;font-size:13px">${esc(rep.summary)}</p>
      <div class="row wrap" style="gap:8px;font-size:12px">
        <span class="tag">机检命中 ${gate.triggered_count||0}（硬拦截 ${gate.hard_count||0} / 需审 ${gate.review_required_count||0}）</span>
        <span class="tag">Schema缺口 ${(plumb.schema_gaps||[]).length}</span>
        <span class="tag">非POV裁字段 ${(plumb.pov_filter_drops||[]).length}</span>
        <span class="tag">简报漏透传 ${(plumb.briefing_drops||[]).length}</span>
        <span class="tag">总缺口 ${gaps.length} 项</span>
      </div>

      ${dimScores.length?`<div class="card stack" style="gap:6px;padding:10px">
        <strong>8 维盲评对照（标杆原文 vs 当前客户端复刻试稿）</strong>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:8px;font-size:12px">
          ${dimScores.map(d=>`<div class="card" style="padding:8px">
            <div class="row spread"><strong>${esc(d.dimension)}</strong><span>标杆 ${d.benchmark_score} / 复刻 ${d.replica_score}</span></div>
            <p class="muted" style="margin:4px 0 0">${esc(d.gap_note||'')}</p>
          </div>`).join('')}
        </div>
      </div>`:''}

      <div class="stack" style="gap:8px">
        <strong>四类归因缺口清单（${gaps.length} 项）</strong>
        ${gaps.length?gaps.map(g=>{
          const bcls=BUCKET_COLORS[g.bucket]||'';
          const isAtlas=Boolean(g.promotable_atlas);
          const isAtt=Boolean(g.promotable_attitude);
          const isExpr=Boolean(g.promotable_expression);
          const canPromote=isAtlas||isAtt||isExpr||Boolean(g.promotable_technique)||g.bucket==='kb_or_craft_missing';
          const btnLabel=isAtlas?'一键入库到人物图鉴':isAtt?'一键入库到态度库':isExpr?'一键入库到用词技巧包':'一键入库到技法库';
          return `<div class="card stack" style="gap:6px;padding:10px">
            <div class="row spread wrap">
              <div><span class="tag ${bcls}">${esc(g.bucket_label||g.bucket)}</span> <strong style="margin-left:6px">${esc(g.title)}</strong></div>
              ${canPromote?`<button class="secondary" data-promote-gap="${g.index}" data-report-id="${esc(rep.id)}">${btnLabel}</button>`:''}
            </div>
            <p style="margin:0;font-size:13px">${esc(g.detail||'')}</p>
            ${g.quote?`<blockquote style="margin:0;padding:4px 8px;border-left:3px solid var(--border,#ccc);font-size:12px" class="muted">触发句：${esc(g.quote)}</blockquote>`:''}
            ${g.suggested_fix?`<small class="muted">改进建议：${esc(g.suggested_fix)}</small>`:''}
          </div>`;
        }).join(''):'<p class="muted">本次未检出明显能力缺口或机检误伤！</p>'}
      </div>

      ${rep.replication_draft?`<details class="card" style="padding:10px"><summary><strong>查看客户端脱敏复刻试稿（对比原标杆片段）</strong></summary>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px">
          <div><small class="muted">标杆原文片段</small><pre style="white-space:pre-wrap;font-size:12px;max-height:320px;overflow:auto">${esc(rep.excerpt_text||'')}</pre></div>
          <div><small class="muted">当前客户端真实试写复刻稿</small><pre style="white-space:pre-wrap;font-size:12px;max-height:320px;overflow:auto">${esc(rep.replication_draft)}</pre></div>
        </div>
      </details>`:''}
      ${promoted.size?`<small class="muted">本报告已提炼入库 ${promoted.size} 条四维技法卡。</small>`:''}
    </div>`;
  }

  function paint(){
    container.innerHTML=`<div class="stack" style="gap:16px">
      <div>
        <h2 style="margin:0 0 4px">小说反推与客户端复刻压测实验室</h2>
        <p class="muted" style="margin:0;font-size:13px">粘贴任意高质量小说片段（或从暂存库选章），反向检验现有客户端的 Schema/非POV透传、0-Token 机检是否误伤好文，并可用真实第 5 步流水线脱敏复刻试写、精准找出系统能力短板。</p>
      </div>
      <div class="card stack" style="gap:10px">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px">
          <label class="field"><span>来源暂存书（可选，不选则直接粘贴片段）</span>
            <select id="rvpBookSelect"><option value="">— 直接粘贴片段 —</option>${books.map(b=>`<option value="${esc(b.id)}" ${prefillBookId===b.id?'selected':''}>${esc(b.title)}（${b.chapters?.length||0}章）</option>`).join('')}</select>
          </label>
          <label class="field"><span>章节序号（选书时生效）</span>
            <input type="number" id="rvpChapterIndex" min="1" value="1">
          </label>
          <label class="field"><span>精准流派组合（优先用于隔离体检与入库绑定）</span>
            <select id="rvpComboSelect"><option value="">— 自动识别（优先取所选暂存书组合或智能判定） —</option>${combos.map(c=>`<option value="${esc(c.id)}">${esc(c.label)}</option>`).join('')}</select>
          </label>
          <label class="field"><span>底层题材（兜底）</span>
            <select id="rvpGenreSelect"><option value="">— 自动 —</option>${genres.map(g=>`<option value="${esc(g.id)}">${esc(g.name)}</option>`).join('')}</select>
          </label>
          <label class="field"><span>场景功能定位</span>
            <select id="rvpSlotSelect">${SLOT_OPTIONS.map(([k,v])=>`<option value="${k}" ${k==='confrontation'?'selected':''}>${v}</option>`).join('')}</select>
          </label>
        </div>
        <label class="field"><span>片段标题（可选）</span>
          <input id="rvpExcerptTitle" placeholder="例如：高压账房对峙·潜台词反杀">
        </label>
        <label class="field"><span>高质量标杆小说片段（≥40字；若已选暂存书可留空自动截取该章）</span>
          <textarea id="rvpExcerptText" rows="6" placeholder="粘贴一段你认为写得极好的开场、对峙、语言交锋、转场、镜头画面、内心戏或爽点段落……"></textarea>
        </label>
        <div class="row wrap" style="gap:10px">
          <button class="secondary" id="runFastProbeBtn">0-Token 快速体检（机检误杀 + 链路透传 + 缺口）</button>
          <button class="button" id="runDeepProbeBtn">AI 深度反推 + 沙盒真实复刻对比（3次调用）</button>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:2fr 1fr;gap:14px;align-items:start">
        <section class="card" id="rvpDetailBox">${renderReportDetail(activeReport)}</section>
        <aside class="card stack" style="gap:8px">
          <strong>历史反推诊断报告（${reports.length}）</strong>
          ${reports.length?reports.map(r=>`<button class="secondary" style="text-align:left;justify-content:space-between;display:flex;gap:8px;${activeReport?.id===r.id?'border-color:var(--accent,#2563eb)':''}" data-open-report="${esc(r.id)}">
            <span><strong>${esc(r.excerpt_title)}</strong><br><small class="muted">${esc(r.mode)} · 缺口 ${r.gaps_count}</small></span>
            <span class="tag">${r.readiness_score}分</span>
          </button>`).join(''):'<p class="muted" style="font-size:12px">暂无历史报告</p>'}
        </aside>
      </div>
    </div>`;

    const launch=(mode,useLlm,btn)=>busy(btn,async()=>{
      const payload={
        book_id:$('#rvpBookSelect',container).value,
        chapter_index:Number($('#rvpChapterIndex',container).value||1),
        combo_id:$('#rvpComboSelect',container).value,
        genre_ids:[$('#rvpGenreSelect',container).value].filter(Boolean),
        scene_slot:$('#rvpSlotSelect',container).value,
        excerpt_title:$('#rvpExcerptTitle',container).value.trim(),
        excerpt_text:$('#rvpExcerptText',container).value.trim(),
        mode,
        use_llm:useLlm,
      };
      const res=await api.post('/corpus/reverse-probes',payload);
      activeReport=res.report;
      reports=(await api.get('/corpus/reverse-probes?limit=25',ctx.signal)).reports||[];
      toast(`反推压测完成：复刻就绪度 ${activeReport.readiness_score}/100`);
      paint();
    }).catch(fail);

    $('#runFastProbeBtn',container).onclick=e=>launch('fast',false,e.currentTarget);
    $('#runDeepProbeBtn',container).onclick=e=>launch('deep',true,e.currentTarget);

    $$('[data-open-report]',container).forEach(btn=>btn.onclick=async()=>{
      try{
        activeReport=(await api.get(`/corpus/reverse-probes/${enc(btn.dataset.openReport)}`,ctx.signal)).report;
        paint();
      }catch(err){fail(err);}
    });

    $$('[data-promote-gap]',container).forEach(btn=>btn.onclick=e=>busy(e.currentTarget,async()=>{
      const rid=btn.dataset.reportId,idx=Number(btn.dataset.promoteGap);
      const res=await api.post(`/corpus/reverse-probes/${enc(rid)}/promote`,{gap_index:idx});
      const label={atlas:'人物图鉴',attitude:'分题材态度表达库',expression:'灵动用词技巧包'}[res.promoted_kind]||'四维技法库';
      toast(`已入库${label}：${res.technique?.title||res.technique?.name||''}`);
      activeReport=(await api.get(`/corpus/reverse-probes/${enc(rid)}`,ctx.signal)).report;
      paint();
    }).catch(fail));
  }

  paint();
}

export async function renderExpressionPack(container,ctx){
  container.innerHTML=loading();
  let filterCat='',filterPersona='',filterCombo='';
  const combosData=await api.get('/combos',ctx.signal).catch(()=>({combos:[]}));
  if(!ctx.alive())return;
  const combos=combosData.combos||[];

  async function refresh(){
    const data=await api.get(`/corpus/expression-craft?limit=120${filterCat?`&category=${enc(filterCat)}`:''}${filterPersona?`&persona=${enc(filterPersona)}`:''}${filterCombo?`&combo_id=${enc(filterCombo)}`:''}`,ctx.signal);
    if(!ctx.alive())return;
    const cats=data.categories||[];
    const personas=data.persona_presets||[];
    const cards=data.cards||[];

    container.innerHTML=`<div class="stack" style="gap:16px">
      <div class="row spread wrap" style="align-items:center;gap:8px">
        <div>
          <h2 style="margin:0 0 4px">灵动用词与表达技巧包（7大手法 × 身份/性别正反微对照）</h2>
          <p class="muted" style="margin:0;font-size:13px">每章写正文时严格按精准流派组合隔离匹配，并按出场人物身份/性别与场景冲突精选 2–3 条正反对照投递给模型（无对应精准参考绝不跨类借用）。</p>
        </div>
        <select id="exprComboFilter" aria-label="按精准流派组合筛选" style="max-width:340px">
          <option value="">全部流派组合</option>
          ${combos.map(c=>`<option value="${esc(c.id)}" ${filterCombo===c.id?'selected':''}>${esc(c.label)}（${c.counts?.expressions||0}卡）</option>`).join('')}
        </select>
      </div>

      <div class="row wrap" style="gap:8px">
        <button class="secondary" data-expr-cat="" style="${!filterCat?'border-color:var(--accent,#2563eb);font-weight:600':''}">全部手法（${cards.length}）</button>
        ${cats.map(c=>`<button class="secondary" data-expr-cat="${esc(c.id)}" style="${filterCat===c.id?'border-color:var(--accent,#2563eb);font-weight:600':''}">${esc(c.name)}</button>`).join('')}
      </div>
      <div class="row wrap" style="gap:6px">
        <span class="muted" style="font-size:12px">适用身份/性别：</span>
        <button class="secondary" style="padding:2px 8px;font-size:12px;${!filterPersona?'border-color:var(--accent,#2563eb)':''}" data-expr-persona="">全部</button>
        ${personas.map(p=>`<button class="secondary" style="padding:2px 8px;font-size:12px;${filterPersona===p?'border-color:var(--accent,#2563eb)':''}" data-expr-persona="${esc(p)}">${esc(p)}</button>`).join('')}
      </div>

      <details class="card" style="padding:12px">
        <summary><strong>+ 新增一条自定义「原本平庸写法 → 灵动巧妙写法」对照卡</strong></summary>
        <div class="stack" style="gap:8px;margin-top:10px">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px">
            <label class="field"><span>表达手法类别</span>
              <select id="newExprCat">${cats.map(c=>`<option value="${esc(c.id)}">${esc(c.name)}</option>`).join('')}</select>
            </label>
            <label class="field"><span>适用身份/性别标签（逗号分隔）</span>
              <input id="newExprPersona" value="通用" placeholder="如：女性角色, 上位掌权者">
            </label>
            <label class="field"><span>技巧标题</span>
              <input id="newExprTitle" placeholder="如：女性角色克制反击·笑着递软钉子">
            </label>
          </div>
          <label class="field"><span>❌ 客户端原本平庸/直白写法</span>
            <textarea id="newExprBefore" rows="2" placeholder="贴一句平庸直白或带AI腔的写法……"></textarea>
          </label>
          <label class="field"><span>✅ 高质量灵动巧妙写法（脱敏示范）</span>
            <textarea id="newExprAfter" rows="3" placeholder="写出更灵动、精准、带潜台词或画面感的写法……"></textarea>
          </label>
          <label class="field"><span>💡 为什么这样写更好（可迁移要领）</span>
            <input id="newExprWhy" placeholder="一句话点明遣词、动词、节奏或反差原理">
          </label>
          <div><button class="button" id="saveNewExprBtn">保存到灵动用词技巧包</button></div>
        </div>
      </details>

      <div class="stack" style="gap:10px">
        ${cards.map(c=>`<article class="card stack" style="gap:6px;padding:12px">
          <div class="row spread wrap">
            <strong>${esc(c.title)}</strong>
            <div class="row wrap" style="gap:4px">
              <span class="tag blue">${esc(c.category_name)}</span>
              ${(c.persona_tags||[]).map(p=>`<span class="tag">${esc(p)}</span>`).join('')}
              <span class="tag ${c.source_kind==='reverse_probe'?'green':''}">${c.source_kind==='curated'?'内置基线':c.source_kind==='reverse_probe'?'反推沉淀':'作者自建'}</span>
            </div>
          </div>
          <div style="font-size:13px;background:rgba(239,68,68,.06);padding:6px 10px;border-radius:6px"><strong>❌ 原本平庸写法：</strong>${esc(c.before_ai)}</div>
          <div style="font-size:13px;background:rgba(34,197,94,.08);padding:6px 10px;border-radius:6px"><strong>✅ 灵动巧妙写法：</strong>${esc(c.after_craft)}</div>
          <small class="muted"><strong>💡 巧处与要领：</strong>${esc(c.why_better)}</small>
        </article>`).join('')||'<p class="muted">当前筛选条件下暂无用词对照卡。</p>'}
      </div>
    </div>`;

    $$('[data-expr-cat]',container).forEach(b=>b.onclick=()=>{filterCat=b.dataset.exprCat;refresh().catch(fail);});
    $$('[data-expr-persona]',container).forEach(b=>b.onclick=()=>{filterPersona=b.dataset.exprPersona;refresh().catch(fail);});
    $('#exprComboFilter',container)?.addEventListener('change',e=>{filterCombo=e.target.value;refresh().catch(fail);});
    $('#saveNewExprBtn',container)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
      const ptags=$('#newExprPersona',container).value.split(/[,，、]/).map(s=>s.trim()).filter(Boolean);
      await api.post('/corpus/expression-craft',{
        category:$('#newExprCat',container).value,
        title:$('#newExprTitle',container).value.trim(),
        persona_tags:ptags.length?ptags:['通用'],
        combo_id:filterCombo,
        before_ai:$('#newExprBefore',container).value.trim(),
        after_craft:$('#newExprAfter',container).value.trim(),
        why_better:$('#newExprWhy',container).value.trim(),
      });
      toast('已保存至灵动用词技巧包');
      await refresh();
    }).catch(fail));
  }

  await refresh();
}

export async function renderCharacterAtlas(container,ctx){
  container.innerHTML=loading();
  let subTab='atlas',filterRole='',filterLineage='',filterCombo='';
  const combosData=await api.get('/combos',ctx.signal).catch(()=>({combos:[]}));
  if(!ctx.alive())return;
  const combos=combosData.combos||[];

  async function refresh(){
    const qs=[];
    if(filterRole)qs.push(`role_function=${enc(filterRole)}`);
    if(filterLineage)qs.push(`lineage=${enc(filterLineage)}`);
    if(filterCombo)qs.push(`combo_id=${enc(filterCombo)}`);
    const data=await api.get(`/corpus/character-atlas${qs.length?'?'+qs.join('&'):''}`,ctx.signal);
    if(!ctx.alive())return;
    const entries=data.entries||[];
    const attitudes=data.attitudes||[];
    const roles=data.role_functions||[];
    const lineages=data.attitude_lineages||[];

    container.innerHTML=`<div class="stack" style="gap:16px">
      <div class="row spread wrap" style="align-items:center;gap:8px">
        <div>
          <h2 style="margin:0 0 4px">人物图鉴与角色态度组合库（认知位阶触发 × 动作外化态度转变）</h2>
          <p class="muted" style="margin:0;font-size:13px">核心原则：严格按精准流派组合隔离匹配；角色态度由其自身主观认知位阶（perceived_tier）触发，绝不按上帝视角，亲历者借具体物理动作外化态度骤转。</p>
        </div>
        <div class="row wrap" style="gap:8px;align-items:center">
          <select id="atlasComboFilter" aria-label="按精准流派组合筛选" style="max-width:300px">
            <option value="">全部流派组合</option>
            ${combos.map(c=>`<option value="${esc(c.id)}" ${filterCombo===c.id?'selected':''}>${esc(c.label)}（图${c.counts?.atlas||0}/态${c.counts?.attitudes||0}）</option>`).join('')}
          </select>
          <button class="${subTab==='atlas'?'button':'secondary'}" id="switchAtlasSub">人物图鉴与关系链（${entries.length}）</button>
          <button class="${subTab==='attitudes'?'button':'secondary'}" id="switchAttitudeSub">态度表达组合表（${attitudes.length}）</button>
        </div>
      </div>

      ${subTab==='atlas'?`
        <div class="row wrap" style="gap:6px">
          <button class="secondary" data-atlas-role="" style="${!filterRole?'border-color:var(--accent,#2563eb);font-weight:600':''}">全部职能</button>
          ${roles.map(r=>`<button class="secondary" data-atlas-role="${esc(r.id)}" style="${filterRole===r.id?'border-color:var(--accent,#2563eb);font-weight:600':''}">${esc(r.name)}</button>`).join('')}
        </div>
        <details class="card" style="padding:12px">
          <summary><strong>+ 新增分题材人物图鉴原型与关系链模板</strong></summary>
          <div class="stack" style="gap:8px;margin-top:10px">
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px">
              <label class="field"><span>角色职能定位</span><select id="newAtlasRole">${roles.map(r=>`<option value="${esc(r.id)}">${esc(r.name)}</option>`).join('')}</select></label>
              <label class="field"><span>原型名称</span><input id="newAtlasTitle" placeholder="如：欺下媚上的外门势利女弟子"></label>
              <label class="field"><span>自身位阶</span><input id="newAtlasTier" value="下位（背靠中位靠山）"></label>
              <label class="field"><span>性别/气质</span><input id="newAtlasGender" value="通用"></label>
            </div>
            <label class="field"><span>对上位者表里态度</span><input id="newAtlasSup" placeholder="表面：谄媚抢梯子；背地：借其名头狐假虎威"></label>
            <label class="field"><span>对平级（中位）表里态度</span><input id="newAtlasPeer" placeholder="表面：阴阳怪气；背地：嫉妒排挤"></label>
            <label class="field"><span>对下位者表里态度</span><input id="newAtlasSub" placeholder="表面：轻蔑看低；背地：踩人找安全感"></label>
            <label class="field"><span>态度依仗根源（防降智工具人）</span><input id="newAtlasLev" placeholder="如：背靠某位内门执事，手里攥着杂役份额签字权"></label>
            <label class="field"><span>态度反转触发与标志性物理动作</span><input id="newAtlasShift" placeholder="如：靠山被掀后刻薄话卡在半截、玉牌落地、一秒改口尊称"></label>
            <label class="field"><span>推荐关系链设计参考</span><input id="newAtlasRel" placeholder="绑定1名中上位靠山 + 1名下位主角"></label>
            <div><button class="button" id="saveNewAtlasBtn">保存到人物图鉴</button></div>
          </div>
        </details>
        <div class="stack" style="gap:10px">
          ${entries.map(e=>`<article class="card stack" style="gap:6px;padding:12px">
            <div class="row spread wrap">
              <div><span class="tag blue">${esc(e.role_function_name)}</span> <strong style="margin-left:6px">${esc(e.title)}</strong></div>
              <div class="row wrap" style="gap:4px"><span class="tag">${esc(e.self_tier)}</span><span class="tag">${esc(e.gender_profile)}</span></div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:6px;font-size:12px">
              <div class="card" style="padding:6px"><strong>对上位：</strong>${esc(e.vs_superior)}</div>
              <div class="card" style="padding:6px"><strong>对平级：</strong>${esc(e.vs_peer)}</div>
              <div class="card" style="padding:6px"><strong>对下位：</strong>${esc(e.vs_subordinate)}</div>
            </div>
            <small class="muted"><strong>依仗根源：</strong>${esc(e.leverage_root)}</small>
            <small class="muted"><strong>态度骤转动作：</strong>${esc(e.shift_trigger_and_action)}</small>
            <small class="muted"><strong>关系链设计：</strong>${esc(e.relation_chain_hint)}</small>
          </article>`).join('')}
        </div>
      `:`
        <div class="row wrap" style="gap:6px">
          <button class="secondary" data-att-lineage="" style="${!filterLineage?'border-color:var(--accent,#2563eb);font-weight:600':''}">全部谱系（${attitudes.length}）</button>
          ${lineages.map(l=>`<button class="secondary" data-att-lineage="${esc(l.id)}" style="${filterLineage===l.id?'border-color:var(--accent,#2563eb);font-weight:600':''}">${esc(l.name)}</button>`).join('')}
        </div>
        <details class="card" style="padding:12px">
          <summary><strong>+ 新增自定义态度四通道表达组合卡</strong></summary>
          <div class="stack" style="gap:8px;margin-top:10px">
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px">
              <label class="field"><span>态度谱系</span><select id="newAttLin">${lineages.map(l=>`<option value="${esc(l.id)}">${esc(l.name)}</option>`).join('')}</select></label>
              <label class="field"><span>态度名称</span><input id="newAttName" placeholder="如：外松内紧的试探"></label>
              <label class="field"><span>触发关键词（逗号分隔）</span><input id="newAttKws" placeholder="试探, 套话, 敲打"></label>
            </div>
            <label class="field"><span>触发认知条件（我眼中的对方位阶/判断）</span><input id="newAttCog" placeholder="认为对方藏着底牌但尚不敢翻脸"></label>
            <label class="field"><span>语言通道</span><input id="newAttDial" placeholder="如何措辞、留半句、称呼变化"></label>
            <label class="field"><span>细小动作与物件/距离通道</span><input id="newAttAct" placeholder="如：架在脖子上的剑挪开半寸归鞘"></label>
            <label class="field"><span>实际行为通道</span><input id="newAttBeh" placeholder="压迫、让步、试探或暗中兜底"></label>
            <label class="field"><span>真实内心独白与破绽通道</span><input id="newAttInn" placeholder="心里真实盘算与表里反差"></label>
            <div><button class="button" id="saveNewAttBtn">保存到态度表达库</button></div>
          </div>
        </details>
        <div class="stack" style="gap:10px">
          ${attitudes.map(a=>`<article class="card stack" style="gap:5px;padding:12px">
            <div class="row spread wrap">
              <div><span class="tag ${a.lineage==='attitude_shift'?'green':'blue'}">${esc(a.lineage_name)}</span> <strong style="margin-left:6px">${esc(a.name)}</strong></div>
              <div class="row wrap" style="gap:4px">
                ${(a.genre_tags||[]).map(g=>`<span class="tag">${esc(g)}</span>`).join('')}
                <span class="tag">${esc(a.perceived_tier_scope)}</span>
              </div>
            </div>
            <small class="muted"><strong>认知触发条件：</strong>${esc(a.trigger_cognition)}</small>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:6px;font-size:12px">
              <div class="card" style="padding:6px"><strong>语言：</strong>${esc(a.dialogue_channel)}</div>
              <div class="card" style="padding:6px"><strong>动作/距离：</strong>${esc(a.action_channel)}</div>
              <div class="card" style="padding:6px"><strong>行为：</strong>${esc(a.behavior_channel)}</div>
              <div class="card" style="padding:6px"><strong>内心/破绽：</strong>${esc(a.inner_channel)}</div>
            </div>
          </article>`).join('')}
        </div>
      `}
    </div>`;

    $('#switchAtlasSub',container)?.addEventListener('click',()=>{subTab='atlas';refresh().catch(fail);});
    $('#switchAttitudeSub',container)?.addEventListener('click',()=>{subTab='attitudes';refresh().catch(fail);});
    $('#atlasComboFilter',container)?.addEventListener('change',e=>{filterCombo=e.target.value;refresh().catch(fail);});
    $$('[data-atlas-role]',container).forEach(b=>b.onclick=()=>{filterRole=b.dataset.atlasRole;refresh().catch(fail);});
    $$('[data-att-lineage]',container).forEach(b=>b.onclick=()=>{filterLineage=b.dataset.attLineage;refresh().catch(fail);});
    $('#saveNewAtlasBtn',container)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
      await api.post('/corpus/character-atlas',{
        role_function:$('#newAtlasRole',container).value,
        title:$('#newAtlasTitle',container).value.trim(),
        self_tier:$('#newAtlasTier',container).value.trim(),
        gender_profile:$('#newAtlasGender',container).value.trim(),
        vs_superior:$('#newAtlasSup',container).value.trim(),
        vs_peer:$('#newAtlasPeer',container).value.trim(),
        vs_subordinate:$('#newAtlasSub',container).value.trim(),
        leverage_root:$('#newAtlasLev',container).value.trim(),
        shift_trigger_and_action:$('#newAtlasShift',container).value.trim(),
        relation_chain_hint:$('#newAtlasRel',container).value.trim(),
        combo_id:filterCombo,
      });
      toast('已保存至人物图鉴');
      await refresh();
    }).catch(fail));
    $('#saveNewAttBtn',container)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{
      await api.post('/corpus/attitudes',{
        lineage:$('#newAttLin',container).value,
        name:$('#newAttName',container).value.trim(),
        keywords:$('#newAttKws',container).value,
        trigger_cognition:$('#newAttCog',container).value.trim(),
        dialogue_channel:$('#newAttDial',container).value.trim(),
        action_channel:$('#newAttAct',container).value.trim(),
        behavior_channel:$('#newAttBeh',container).value.trim(),
        inner_channel:$('#newAttInn',container).value.trim(),
        combo_id:filterCombo,
      });
      toast('已保存至态度表达组合库');
      await refresh();
    }).catch(fail));
  }

  await refresh();
}
