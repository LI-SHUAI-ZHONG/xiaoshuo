import {api,enc} from '../api.js';
import {$,$$,esc,empty,loading,drawer,modal,busy,toast,fail} from '../ui.js';
import {openCorpusEditor} from './corpus_editor.js';
import {openCorpusRun,openCorpusResume,jobState,phaseName} from './corpus_jobs.js';
import {castDistributionHtml,recordsHtml,recordDrawer,sourceDrawer,sectionNames} from './corpus_view.js';

export async function renderCorpus(ctx,book,{jobs=false}={}){
  const root=`/staging/${enc(book.id)}/corpus`;
  const latestCatalog=await api.get('/corpus/catalog',ctx.signal);if(!ctx.alive())return;
  const view=ctx.params.get('view');
  const anatomyTools=view==='anatomy';
  const editTools=view==='structure'||(!view&&ctx.params.has('tab'));
  const requestedTab=ctx.params.get('tab')||(anatomyTools?'anatomy':view);
  let record,catalog,tab=['overview','anatomy','distribution','methods','fingerprints','legacy','source',...Object.keys(sectionNames)].includes(requestedTab)?requestedTab:'overview';
  let page=0,search='',unitFilter='',domainFilter='',timer,stopped=false,shownJob='';
  ctx.onCleanup(()=>{stopped=true;clearTimeout(timer);});
  ctx.sidebar('预存库',[
    ['staging?tab=queued','待拆解','inbox'],
    ['staging?tab=running','拆解中','refresh'],
    ['staging?tab=materials','小说拆解资料','layers'],
    ['staging?tab=coverage','资料覆盖体检','check'],
    ['staging?tab=expression','灵动用词技巧包','edit'],
    ['staging?tab=atlas','人物图鉴与态度库','users'],
    ['staging?tab=reverse','反推压测实验室','search'],
  ]);
  async function loadSource(){
    if(book.text===undefined){
      const data=await api.get(`/staging/${enc(book.id)}`,ctx.signal);
      book.text=data.text;
    }
    return book.text;
  }
  const active=()=>record.jobs.some(j=>['running','pending'].includes(j.status));
  const editable=()=>editTools&&record.initialized&&record.version===record.latest_version
    &&!active()&&book.status!=='rejected';
  async function editor(section,row=null){
    try{
      if(section==='threads')await loadSource();
      if(ctx.alive())openCorpusEditor({book,catalog:latestCatalog,record,section,row,initialDomain:domainFilter,
        reload:()=>{if(ctx.params.has('version'))location.hash=`#/staging/${enc(book.id)}?view=structure&tab=${enc(tab)}`;else return load();}});
    }catch(error){fail(error);}
  }
  async function openExtractConceptsModal(){
    let genreList=[];
    const confirmed=book.confirmed_types||[];
    if(!confirmed.length){
      const gd=await api.get('/genres',ctx.signal);
      genreList=(gd.genres||[]).flatMap(g=>[g,...(g.children||[])]);
    }
    const body=`<div class="stack" style="gap:12px">
      <p class="muted" style="margin:0">从《${esc(book.title)}》提炼本类型【模糊概念性提示词】写入类型知识库，供模型在六步创作中读取防跑偏：<br>
      · 历史/三国/神话等公域题材：自动识别可直接调用的公域历史角色与官制背景；<br>
      · 玄幻/仙侠/科幻等虚构题材：自动把道具用途、催动方式与边界转化为模糊概念提示（脱原作专名）。</p>
      ${confirmed.length?`<div class="row wrap"><span>绑定目标类型：</span>${confirmed.map(t=>`<span class="tag blue">${esc(t)}</span>`).join(' ')}</div>`
        :`<label class="field"><span>选择要绑定的目标类型</span><select id="conceptTargetType">${genreList.map(g=>`<option value="${esc(g.id)}">${g.parent_id?'　':''}${esc(g.name)}</option>`).join('')}</select></label>`}
      <div id="conceptExtractResult"></div>
    </div>`;
    modal('提炼类型概念知识到类型知识库',body,
      `<button class="secondary" data-close-modal>关闭</button><button class="secondary" id="runConceptRule">0-Token 快速提炼</button><button class="button" id="runConceptLlm">AI 深度提炼概念提示</button>`);
    const run=async(useLlm,btn)=>busy(btn,async()=>{
      const types=confirmed.length?confirmed:[$('#conceptTargetType')?.value].filter(Boolean);
      const res=await api.post(`/staging/${enc(book.id)}/extract-type-concepts`,{use_llm:useLlm,types});
      const ex=res.extracted||{};
      const firstTid=(res.target_types||[])[0]||'';
      const labels=[
        ['public_canon_reusables','公域可直接沿用角色与背景'],
        ['item_mechanics','道具/器物/资源概念与用法'],
        ['power_factions','能力体系与势力架构概念'],
        ['role_archetypes','常见角色功能原型'],
        ['anti_drift_cues','防跑偏概念提示'],
      ];
      $('#conceptExtractResult').innerHTML=`<div class="card stack" style="gap:8px;max-height:280px;overflow:auto">
        <div class="row spread wrap"><strong>已写入类型知识库（${res.mode==='llm_plus_rules'?'AI 深度 + 规则':'0-Token 规则'}）</strong>${firstTid?`<a class="text-link" href="#/kb/types?type=${enc(firstTid)}" id="gotoKbTypeLink">打开类型知识库查看/编辑 →</a>`:''}</div>
        ${labels.map(([k,lbl])=>(ex[k]||[]).length?`<div><strong>${lbl}：</strong><ul style="margin:4px 0 0 18px;font-size:12px">${ex[k].map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>`:'').join('')||'<p class="muted">本书暂未检出明显类型概念条目，建议改用 AI 深度提炼或在类型知识库手动补充。</p>'}
      </div>`;
      $('#gotoKbTypeLink')?.addEventListener('click',()=>$('#modalBackdrop')?.close());
      toast('类型概念知识已提炼并绑定到对应类型知识库');
    }).catch(fail);
    $('#runConceptRule').onclick=e=>run(false,e.currentTarget);
    $('#runConceptLlm').onclick=e=>run(true,e.currentTarget);
  }
  async function load(){
    if(stopped||!ctx.alive())return;clearTimeout(timer);
    record=await api.get(`${root}${ctx.params.get('version')?'?version='+enc(ctx.params.get('version')):''}`,ctx.signal);
    if(stopped||!ctx.alive())return;
    catalog=record.body.schema_version===latestCatalog.schema_version?latestCatalog:
      await api.get(`/corpus/catalog?version=${enc(record.body.schema_version)}`,ctx.signal);
    if(stopped||!ctx.alive())return;
    paint();
    if(jobs){await paintJobs();if(active())timer=setTimeout(poll,1500);}
  }
  async function poll(){
    if(stopped||!ctx.alive())return;
    try{
      const before=record.jobs.map(j=>`${j.id}:${j.status}`).join('|');
      record.jobs=(await api.get(root+'/jobs',ctx.signal)).jobs;
      const after=record.jobs.map(j=>`${j.id}:${j.status}`).join('|');
      if(before!==after&&!active()){
        if(record.jobs[0]?.status==='completed'){
          location.hash=`#/staging/${enc(book.id)}?view=materials`;
          return;
        }
        await load();return;
      }
      await paintJobs();if(active())timer=setTimeout(poll,1500);
    }catch(error){fail(error);if(!stopped)timer=setTimeout(poll,3000);}
  }
  function paint(){
    const inProgress=record.jobs.some(j=>['pending','running','paused','failed'].includes(j.status));
    const canStart=book.status!=='rejected'&&!inProgress;
    const back='#/staging?tab='+(jobs?(active()?'running':'queued'):'materials');
    if(jobs){
      ctx.content.innerHTML=`<div class="page stack"><div class="page-heading"><h1>${esc(book.title)}</h1>
        <a class="secondary" href="${back}">返回预存库</a></div>
        <div class="row wrap corpus-toolbar">
          ${canStart?'<button class="button" id="startTargetedCorpus">开始精准拆解</button><button class="secondary" id="startCorpus">全书图谱拆解</button>':''}
          ${book.status!=='rejected'?'<button class="secondary" id="extractTypeConceptsBtn">提炼类型概念知识</button>':''}
          ${book.status!=='rejected'?`<a class="secondary" href="#/staging?tab=reverse&book=${enc(book.id)}">反推复刻压测</a>`:''}
          ${record.initialized?`<a class="secondary" href="#/staging/${enc(book.id)}?view=structure">管理结构记录</a>`:''}
          ${canStart?`<a class="secondary" href="#/staging/${enc(book.id)}?view=anatomy">黄金三章拆解</a>`:''}
          <a class="secondary" href="#/staging/${enc(book.id)}?view=source">查看导入原文</a></div>
        <div id="corpusJobPanel"></div></div>`;
      const start=kind=>{
        const request=book.confirmed_types?.length?Promise.resolve([]):api.get('/genres',ctx.signal).then(data=>data.genres);
        return request.then(genres=>{
          if(ctx.alive())openCorpusRun({book,record,catalog:latestCatalog,reload:load,kind,genres});
        }).catch(fail);
      };
      $('#startTargetedCorpus')?.addEventListener('click',()=>start('targeted'));
      $('#startCorpus')?.addEventListener('click',()=>start('structure'));
      $('#extractTypeConceptsBtn')?.addEventListener('click',()=>openExtractConceptsModal());
      return;
    }

    const sections=Object.entries(sectionNames).filter(([key])=>record.initialized&&record.body[key]?.length);
    const tabs=[['overview','资料总览'],
      ...(record.derived_methods.length?[['methods','制作方法']]:[]),
      ...(record.fingerprints?.length?[['fingerprints','拆解指纹']]:[]),
      ...(book.has_anatomy||anatomyTools?[['anatomy','黄金三章与情绪模块']]:[]),
      ...(record.initialized&&record.body.units.length?[['distribution','逐章进展与人物分布']]:[]),
      ...sections,
      ...(book.items?.some(i=>i.status!=='discarded')?[['legacy','原文局部标注']]:[]),
      ['source','导入原文']];
    if(!tabs.some(([id])=>id===tab))tab='overview';
    ctx.content.innerHTML=`<div class="page"><div class="page-heading"><div><div class="eyebrow">${editTools?'结构记录':'小说拆解资料'}</div><h1>${esc(book.title)}</h1></div>
      <div class="row wrap">${canStart&&!record.derived_methods.length?'<button class="button" id="startTargetedFromMaterials">开始精准拆解</button>':''}<button class="secondary" id="extractTypeConceptsFromMat">提炼类型概念知识</button><a class="secondary" href="#/staging?tab=reverse&book=${enc(book.id)}">反推复刻压测</a><a class="secondary" href="#/staging/${enc(book.id)}?view=jobs">拆解任务</a><a class="secondary" href="${back}">返回小说拆解资料列表</a></div></div>
      ${record.initialized?`<div class="row wrap corpus-toolbar"><span class="tag">${esc(catalog.source_extents[record.body.source_extent.status])}</span>
        <span class="muted">${record.body.events.length} 个事件 · ${record.body.threads.length} 条拆解观察 · ${record.body.links.length} 条关系</span>
        <label>结构版本 <select id="corpusVersion" aria-label="拆解版本">${record.history.map(v=>`<option value="${v.version}" ${v.version===record.version?'selected':''}>版本 ${v.version}</option>`).join('')}</select></label></div>`:''}
      ${record.status==='source_unavailable'?'<p class="notice warning">原文来源当前不可用，以下为已保存记录。</p>':''}
      <div class="tabs corpus-tabs">${tabs.map(([id,name])=>`<button data-corpus-tab="${id}" class="${tab===id?'active':''}">${name}</button>`).join('')}</div>
      <div id="corpusSection"></div></div>`;
    $('#extractTypeConceptsFromMat')?.addEventListener('click',()=>openExtractConceptsModal());
    $('#startTargetedFromMaterials')?.addEventListener('click',()=>{
      const request=book.confirmed_types?.length?Promise.resolve([]):api.get('/genres',ctx.signal).then(data=>data.genres);
      request.then(genres=>{
        if(ctx.alive())openCorpusRun({book,record,catalog:latestCatalog,reload:()=>{location.hash=`#/staging/${enc(book.id)}?view=jobs`;},kind:'targeted',genres});
      }).catch(fail);
    });
    $$('[data-corpus-tab]').forEach(b=>b.onclick=()=>{
      tab=b.dataset.corpusTab;page=0;search='';unitFilter='';domainFilter='';
      paintSection();$$('[data-corpus-tab]').forEach(t=>t.classList.toggle('active',t===b));
    });
    $('#corpusVersion')?.addEventListener('change',e=>{
      location.hash=`#/staging/${enc(book.id)}?view=${editTools?'structure':'materials'}&version=${enc(e.target.value)}&tab=${enc(tab)}`;
    });
    paintSection();
  }
  function paintSection(){
    if(tab==='anatomy'){
      paintAnatomy().catch(fail);
      return;
    }
    if(tab==='distribution'){
      const stats=record.statistics;
      const threads=new Map(record.body.threads.map(t=>[t.id,t]));
      const showProgress=record.body.schema_version>=4;
      const observations=ids=>(ids||[]).map(id=>{
        const t=threads.get(id);
        return t?`<button class="ghost" data-chapter-observation="${esc(id)}">${esc(t.title)}${t.status==='uncertain'?'（存疑）':''}</button>`:`<span class="muted">${esc(id)}</span>`;
      }).join('<br>')||'未登记';
      $('#corpusSection').innerHTML=`<p class="notice">${esc(stats.counting_basis)}机器通读 ${stats.survey.characters}/${stats.survey.total} 字符，细拆 ${stats.detail.characters}/${stats.detail.total}；人工确认 ${stats.manual_reviewed_units.length} 个章节范围。</p>
        ${castDistributionHtml(stats.cast_distribution,record,catalog)}
        <div class="table-wrap"><table class="data-table"><thead><tr><th>当前目录范围</th><th>细节事件</th>${showProgress?'<th>剧情进展</th><th>人物出场与交集</th>':''}<th>钩子引入 / 回应</th><th>伏笔埋设 / 提示 / 回收</th><th>情绪前后</th></tr></thead><tbody>${stats.chapter_ranges.map(r=>`<tr><td>${esc(r.title)}</td><td>${r.detail_events.length}</td>${showProgress?`<td>${observations(r.chapter_progress)}</td><td>${observations(r.cast_entry)}</td>`:''}<td>${r.hook_opens.length} / ${r.hook_responses.length}</td><td>${r.foreshadow_plants.length} / ${r.foreshadow_hints.length} / ${r.foreshadow_payoffs.length}</td><td>${r.emotional_transitions.map(e=>`${esc(e.before||'未明确')} → ${esc(e.after||'未明确')}`).join('<br>')||'未登记'}</td></tr>`).join('')}</tbody></table></div><p class="muted">尚未闭合或存疑的线索：${stats.open_thread_ids.map(esc).join('、')||'没有登记；仍需作者核对是否找全。'}</p>`;
      $$('[data-chapter-observation]').forEach(b=>b.onclick=()=>recordDrawer('threads',threads.get(b.dataset.chapterObservation),record,catalog));
      $$('[data-cast-person]').forEach(b=>b.onclick=()=>recordDrawer('characters',record.body.characters.find(c=>c.id===b.dataset.castPerson),record,catalog));
      return;
    }
    if(tab==='overview'){
      const body=record.body;
      const list=[
        ...Object.entries(sectionNames).filter(([id])=>record.initialized&&body[id]?.length).map(([id,label])=>[id,label,body[id].length]),
        ...(record.derived_methods.length?[['methods','制作方法',record.derived_methods.length]]:[]),
        ...(record.fingerprints?.length?[['fingerprints','拆解指纹',record.fingerprints.length]]:[]),
        ...(book.has_anatomy?[['anatomy','黄金三章与情绪模块',null]]:[]),
        ...(book.items?.some(i=>i.status!=='discarded')?[['legacy','原文局部标注',book.items.filter(i=>i.status!=='discarded').length]]:[]),
      ];
      const summaries=record.initialized?Object.entries(catalog.overview_fields).filter(([id])=>body.overview[id]):[];
      $('#corpusSection').innerHTML=`<div class="stack">
        <section class="card"><h3>本书已产出</h3>
          ${list.length?list.map(([id,label,count])=>`<button class="todo-row" data-material-tab="${id}"><strong class="grow">${esc(label)}</strong>${count!=null?`<span class="muted">${count} 项</span>`:''}</button>`).join(''):'<p class="muted">暂无拆解资料</p>'}
        </section>
        ${summaries.map(([id,label])=>`<section class="card"><h3>${esc(label)}</h3><p class="corpus-text">${esc(body.overview[id])}</p></section>`).join('')}
      </div>`;
      $$('[data-material-tab]').forEach(b=>b.onclick=()=>$(`[data-corpus-tab="${b.dataset.materialTab}"]`).click());
      return;
    }
    if(tab==='methods'){
      $('#corpusSection').innerHTML=`<div class="stack">${record.derived_methods.map((method,i)=>`<button class="todo-row card" data-material-method="${i}"><strong class="grow">${esc(method.title||method.method_id)}</strong><span class="muted">方法版本 ${method.method_version} · 结构版本 ${method.structure_version}</span></button>`).join('')}</div>`;
      $$('[data-material-method]').forEach(button=>button.onclick=()=>busy(button,async()=>{
        const method=record.derived_methods[Number(button.dataset.materialMethod)];
        const {body}=await api.get(`/kb/methods/${enc(method.method_id)}?version=${method.method_version}`,ctx.signal);
        if(!ctx.alive())return;
        const sections=[
          ['适用条件',body.applicability],['所需前置',body.prerequisites.map(item=>item.requirement)],
          ['具体用法',body.operations.map(item=>item.instruction)],['预期产物',body.outputs.map(item=>item.description)],
          ['下游用法',body.downstream.map(item=>item.usage)],['验收方法',body.acceptance.map(item=>item.check)],
          ['使用边界',body.non_applicability],
        ];
        drawer(body.title,`<div class="stack">${sections.filter(([,rows])=>rows.length).map(([label,rows])=>`<section class="card"><h3>${label}</h3><ul>${rows.map(item=>`<li>${esc(item)}</li>`).join('')}</ul></section>`).join('')}
          ${body.evidence.map(item=>`<blockquote class="evidence">${esc(item.quote)}</blockquote><p>${esc(item.explanation)}</p>`).join('')}</div>`);
      }));
      return;
    }
    if(tab==='fingerprints'){
      $('#corpusSection').innerHTML=`<div class="stack">${record.fingerprints.map(item=>`
        <article class="card"><h3>${esc(item.title||item.id)}</h3>
          <p class="muted">${esc(item.base_name||item.base_voice_name||'')}${item.techniques_count!=null?` · ${item.techniques_count} 项技巧`:''}</p>
          ${item.techniques?.length?`<ul>${item.techniques.map(text=>`<li>${esc(text)}</li>`).join('')}</ul>`:''}</article>`).join('')}</div>`;
      return;
    }
    if(tab==='legacy'){
      $('#corpusSection').innerHTML=`<div class="stack">${book.items.filter(i=>i.status!=='discarded').map(item=>`
        <article class="card"><h3>${esc(item.name||item.option_key)}</h3><p>${esc(item.usage_text)}</p>
          <blockquote class="evidence">${esc(item.evidence?.quote)}</blockquote>
          <small class="muted">原文字符 ${item.evidence?.start}–${item.evidence?.end}</small></article>`).join('')}</div>`;
      return;
    }
    if(tab==='source'){
      $('#corpusSection').innerHTML=loading();
      loadSource().then(text=>{
        if(ctx.alive()&&tab==='source')$('#corpusSection').innerHTML=`<label class="field"><span>导入原文</span><textarea class="corpus-source" readonly rows="24">${esc(text)}</textarea></label>`;
      }).catch(error=>{if(ctx.alive()&&tab==='source')$('#corpusSection').innerHTML=`<p class="error">${esc(error.message)}</p>`;});
      return;
    }
    const all=record.body[tab]||[];
    const selected=all.filter(row=>{
      if(search&&!JSON.stringify(row).includes(search))return false;
      if(domainFilter){const domain=row.domain||record.body.threads.find(t=>t.id===row.thread_id)?.domain;if(domain!==domainFilter)return false;}
      if(unitFilter){let id=row.unit_id||row.id;const seen=new Set();while(id&&!seen.has(id)){if(id===unitFilter)return true;seen.add(id);id=record.body.units.find(u=>u.id===id)?.parent_id;}return false;}return true;
    });
    const rows=selected.slice(page*30,page*30+30);
    $('#corpusSection').innerHTML=`<div class="row wrap corpus-toolbar"><input id="corpusSearch" value="${esc(search)}" placeholder="检索内容或标识" aria-label="结构记录检索">
      ${['events','units'].includes(tab)?`<select id="corpusUnitFilter" aria-label="按卷章场筛选"><option value="">全部范围</option>${record.body.units.map(u=>`<option value="${esc(u.id)}" ${unitFilter===u.id?'selected':''}>${catalog.levels[u.level]} · ${esc(u.title)}</option>`).join('')}</select>`:''}
      ${['threads','links','domains'].includes(tab)?`<select id="corpusDomainFilter" aria-label="按制作职责筛选"><option value="">全部职责</option>${Object.entries(catalog.domains).map(([id,name])=>`<option value="${id}" ${domainFilter===id?'selected':''}>${name}</option>`).join('')}</select>`:''}
      <button class="secondary" id="applyCorpusFilter">筛选</button>${editable()?'<button class="button" id="addCorpusRecord">添加记录</button>':''}<span class="muted">匹配 ${selected.length} / 共 ${all.length}</span></div>
      <div class="stack">${rows.length?recordsHtml(rows,tab,record,catalog,editable()):empty('暂无匹配记录','可以调整筛选条件。','','layers')}</div>
      ${selected.length>30?`<div class="row corpus-toolbar"><button class="secondary" id="corpusPrevious" ${page===0?'disabled':''}>上一页</button><span>${page+1} / ${Math.ceil(selected.length/30)}</span><button class="secondary" id="corpusNext" ${(page+1)*30>=selected.length?'disabled':''}>下一页</button></div>`:''}`;
    $('#applyCorpusFilter').onclick=()=>{search=$('#corpusSearch').value;unitFilter=$('#corpusUnitFilter')?.value||'';domainFilter=$('#corpusDomainFilter')?.value||'';page=0;paintSection();};
    $('#addCorpusRecord')?.addEventListener('click',()=>editor(tab));
    $$('[data-corpus-edit]').forEach(b=>b.onclick=()=>editor(tab,rows[Number(b.dataset.corpusEdit)]));
    $$('[data-corpus-detail]').forEach(b=>b.onclick=()=>{
      const row=rows[Number(b.dataset.corpusDetail)];
      if(tab==='units')return busy(b,async()=>{await loadSource();if(ctx.alive())sourceDrawer(book,row);});
      recordDrawer(tab,row,record,catalog);
    });
    $('#corpusPrevious')?.addEventListener('click',()=>{page--;paintSection();});$('#corpusNext')?.addEventListener('click',()=>{page++;paintSection();});
  }
  async function paintAnatomy(){
    const box=$('#corpusSection');
    if(!box||stopped||!ctx.alive())return;
    box.innerHTML=loading();
    const art=await api.get(`/staging/${enc(book.id)}/anatomy?existing_only=1`,ctx.signal);
    if(stopped||!ctx.alive()||!box.isConnected||tab!=='anatomy')return;
    const controls=anatomyTools?`<div class="row wrap">
      <button class="secondary" id="runAnatomyZero">量化体检与实文范例</button>
      <button class="button" id="runAnatomyLlm">AI 黄金三章深拆与情绪模块</button>
    </div>`:'';
    function bindControls(){
      const trigger=(useLlm,btn)=>busy(btn,async()=>{
        await api.post(`/staging/${enc(book.id)}/anatomy`,{use_llm:useLlm,harvest_excerpts:true});
        book.has_anatomy=true;
        toast('黄金三章拆解已保存');
        if(ctx.alive()&&tab==='anatomy')await paintAnatomy();
      });
      $('#runAnatomyZero')?.addEventListener('click',e=>trigger(false,e.currentTarget));
      $('#runAnatomyLlm')?.addEventListener('click',e=>trigger(true,e.currentTarget));
    }
    if(!art.book_id){
      box.innerHTML=`<section class="card stack"><p class="muted">本书尚无黄金三章拆解资料。</p>${controls}</section>`;
      bindControls();
      return;
    }
    const q=art.quantitative||{};
    const g3s=q.golden_three_summary||{};
    const p=g3s.paragraphs||{};
    const d=g3s.dialogue||{};
    const pu=g3s.punctuation||{};
    const pb=g3s.prose_balance||{};
    const g3=art.golden_three||{};
    const rh=art.rhythm_registry||{};
    const ems=art.emotion_modules||[];
    const harvested=art.harvested_excerpts||[];
    const backfilled=art.backfilled_topic_ids||art.backfilled_topics||[];
    const pct=v=>v!=null?`${Math.round(Number(v)*1000)/10}%`:'—';

    box.innerHTML=`<div class="stack">
      <section class="card stack">
        <div class="row spread wrap">
          <div>
            <h3>黄金三章量化体检 & 可复用情绪模块</h3>
            <p class="muted">体量识别：<strong>${q.book_scale==='short'?'短篇 (<2.5万字)':'长篇网文'}</strong> · 正文 ${q.story_chapters_count||0} 章（跳过杂项 ${q.skipped_paratext_count||0}） · 总可见字数 ${q.total_visible_chars||0}</p>
          </div>
          ${controls}
        </div>
        <div class="row wrap">
          <span class="tag blue">黄金三章卡点率 ${esc(q.golden_three_cliffhanger_rate||'0/0')}</span>
          <span class="tag">金手指信号：${q.golden_finger_signal_chapter?`第 ${q.golden_finger_signal_chapter} 章`:'未检测到明显系统亮牌'}</span>
          <span class="tag green">已采摘三检实文范例 ${harvested.length} 段</span>
          ${backfilled.length?`<a class="tag green" href="#/radar?tab=topics">已回填验证 ${backfilled.length} 条雷达选题 →</a>`:''}
        </div>
        ${(q.benchmark_deviations||[]).length?`<div class="notice warning"><strong>商业常模偏离提示</strong><ul>${q.benchmark_deviations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>`:'<p class="muted">黄金三章竖屏节奏与对话比例处于常见商业常模区间。</p>'}
        ${q.short_lead&&q.short_lead.placement!=='none'?`<p class="notice"><strong>短篇导语检测：</strong>检测到首章内嵌导语（${q.short_lead.chars} 字，分隔符 <code>${esc(q.short_lead.separator)}</code>）。</p>`:''}
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>竖屏段落指标</th><th>对话与视角</th><th>标点张力（每千字）</th><th>15万章实证文风平衡</th></tr></thead>
          <tbody><tr>
            <td>中位段长 <strong>${p.median_chars??'—'} 字</strong>（均值 ${p.mean_chars??'—'}）<br>≤30字短段 ${pct(p.short_30_ratio)} · >80字长段 ${pct(p.over_80_ratio)}<br>单句成段率 ${pct(p.single_sentence_rate)} · 首段 ${p.first_para_chars??'—'} 字</td>
            <td>对话占比 <strong>${pct(d.ratio)}</strong>（≤15字短句 ${pct(d.short_15_ratio)}）<br>首对话位置：${d.first_dialogue_char!=null?`第 ${d.first_dialogue_char} 字`:'无'}<br>引号规范：${esc(d.quote_style||'—')} · ${esc(g3s.pov?.label||'—')}</td>
            <td>感叹/问号 <strong>${pu.exclaim_question_per_1k??'—'}</strong><br>叙述破折号 ${pu.narration_em_dash_per_1k??'—'}<br>省略号 ${pu.ellipsis_per_1k??'—'}</td>
            <td>动作/感官句占比 <strong>${pct(pb.body_action_sentence_ratio)}</strong><br>心理/因果句占比 ${pct(pb.causal_thought_sentence_ratio)}<br>口语衔接词 ${pb.colloquial_connective_per_1k??'—'}/千字 · 叙述句中位 ${pb.narration_sentence_median??'—'} 字</td>
          </tr></tbody>
        </table></div>
      </section>

      <section class="card stack">
        <div class="row spread wrap">
          <h3>黄金三章逐章解剖</h3>
          <span class="tag">${g3.mode==='llm_deep'?'AI 深拆':'0-Token 量化基线'}</span>
        </div>
        ${g3.overall_verdict?`<p>${esc(g3.overall_verdict)}</p>`:''}
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>章次</th><th>开篇手法 / 核心事件</th><th>爽点或数据摘要</th><th>章尾卡点</th><th>可复用写法</th></tr></thead>
          <tbody>${(g3.chapters||[]).map(c=>`<tr>
            <td><strong>第 ${c.chapter} 章</strong>${c.title?`<br><small class="muted">${esc(c.title)}</small>`:''}</td>
            <td>${esc(c.hook_method||'—')}${c.core_event?`<br><small>${esc(c.core_event)}</small>`:''}</td>
            <td>${esc(c.payoff_type||(c.chars?`${c.chars}字 · 段中位${c.median_para_chars}字 · 对话${pct(c.dialogue_ratio)}`:'—'))}</td>
            <td>${esc(c.cliffhanger||'—')}</td>
            <td>${esc(c.transferable||'—')}</td>
          </tr>`).join('')||'<tr><td colspan="5" class="muted">暂无前三章记录</td></tr>'}</tbody>
        </table></div>
      </section>

      <section class="card stack">
        <div class="row spread wrap">
          <h3>爽点循环台账（RH）与情绪触发点（TR）</h3>
          <span class="tag">${esc(rh.story_framework||'待深拆')}</span>
        </div>
        <p class="muted">${esc(rh.core_engine||'这份资料没有爽点循环或情绪触发点记录。')}</p>
        ${(rh.rh_loops||[]).length?`<h4>RH 爽点循环</h4><div class="table-wrap"><table class="data-table">
          <thead><tr><th>编号</th><th>章节</th><th>铺垫压抑</th><th>释放兑现</th><th>反应层级</th><th>新钩子与升级</th></tr></thead>
          <tbody>${rh.rh_loops.map(r=>`<tr><td><strong>${esc(r.id)}</strong></td><td>${esc(r.chapters||'')}</td><td>${esc(r.setup||'')}</td><td>${esc(r.release||'')}</td><td>${esc(r.reaction||'')}</td><td>${esc(r.next_hook||'')} ${r.escalation?`（${esc(r.escalation)}）`:''}</td></tr>`).join('')}</tbody>
        </table></div>`:''}
        ${(rh.tr_triggers||[]).length?`<h4>TR 情绪触发点</h4><div class="table-wrap"><table class="data-table">
          <thead><tr><th>编号</th><th>章</th><th>触发事件</th><th>目标情绪</th><th>爆发与余波</th><th>复用要点</th></tr></thead>
          <tbody>${rh.tr_triggers.map(t=>`<tr><td><strong>${esc(t.id)}</strong></td><td>${esc(String(t.chapter||''))}</td><td>${esc(t.event||'')}</td><td><span class="tag blue">${esc(t.target_emotion||'')}</span></td><td>${esc(t.peak||'')} → ${esc(t.aftermath||'')}</td><td>${esc(t.reuse_tip||'')}</td></tr>`).join('')}</tbody>
        </table></div>`:''}
      </section>

      ${harvested.length?`<section class="card stack"><h3>实文范例</h3>
        ${harvested.map(item=>`<article><strong>第 ${item.chapter_index} 章</strong><p>${esc(item.learn_what)}</p>
          <blockquote class="evidence">${esc(item.excerpt_text)}</blockquote></article>`).join('')}</section>`:''}

      <section class="card stack">
        <h3>脱剧情可复用情绪模块卡（EM-*）</h3>
        ${ems.length?`<div class="grid two">${ems.map(em=>`<article class="card stack">
          <div class="row spread wrap"><strong>${esc(em.id||'EM')} · ${esc(em.name||'情绪模块')}</strong>${em.related_rhythm?`<span class="tag">${esc(em.related_rhythm)}</span>`:''}</div>
          <p><strong>读者想看什么：</strong>${esc(em.reader_want||'')}</p>
          <p><strong>情绪链：</strong>${esc(em.emotion_chain||'')}</p>
          <p><strong>核心戏剧单元：</strong>${esc(em.dramatic_unit||'')}</p>
          ${(em.replaceable_slots||[]).length?`<p class="muted"><strong>可替换功能位：</strong>${esc(em.replaceable_slots.join(' / '))}</p>`:''}
          ${(em.do_not_copy||[]).length?`<p class="error"><strong>严禁照搬：</strong>${esc(em.do_not_copy.join('；'))}</p>`:''}
          ${em.failure_conditions?`<p class="muted"><strong>失效条件：</strong>${esc(em.failure_conditions)}</p>`:''}
        </article>`).join('')}</div>`:'<p class="muted">这份资料没有独立的情绪模块卡。</p>'}
      </section>
    </div>`;

    bindControls();
  }
  async function paintJobs(){
    if(stopped||!ctx.alive()||!$('#corpusJobPanel'))return;
    const jobs=record.jobs;
    if(!jobs.length){$('#corpusJobPanel').innerHTML='';return;}
    if(!shownJob||!jobs.some(j=>j.id===shownJob))shownJob=jobs[0].id;
    const job=await api.get(root+'/jobs/'+enc(shownJob),ctx.signal);if(stopped||!ctx.alive())return;
    const coverage=job.coverage;
    const chars=ranges=>{const merged=[];for(const r of [...(ranges||[])].sort((a,b)=>a.start-b.start)){if(merged.length&&r.start<=merged.at(-1).end)merged.at(-1).end=Math.max(r.end,merged.at(-1).end);else merged.push({start:r.start,end:r.end});}return merged.reduce((n,r)=>n+r.end-r.start,0);};
    const kindLabel=k=>k==='targeted'?'精准步骤拆解':k==='methods'?'方法提炼':'全书图谱拆解';
    const publishedCount=Array.isArray(job.progress?.published_methods)?job.progress.published_methods.length:0;
    const skippedList=Array.isArray(job.progress?.skipped_methods)?job.progress.skipped_methods:[];
    const xingyueCount=Number(job.progress?.xingyue_notes_count||0);
    const fpMap=job.progress?.published_craft_fingerprints||{};
    const fpEntries=Object.values(fpMap).filter(Boolean);
    const fpSummary=fpEntries.length?` · <strong>已收录 ${fpEntries.length} 项脱剧情基座指纹</strong>（${fpEntries.map(f=>esc(f.title)).join(' / ')}）`:(job.progress?.published_voice_fingerprint?` · <strong>已收录语感指纹</strong>（${esc(job.progress.published_voice_fingerprint.title)}）`:'');
    const xySummary=xingyueCount?` · 局面位移/信息差/慢段/伏笔证据 ${xingyueCount} 条`:'';
    const skipNotice=skippedList.length?`<p class="notice warning">有 ${skippedList.length} 条候选方法未通过下游合同复核：${skippedList.slice(0,3).map(s=>`${esc(s.title||'未命名')}（${esc(s.reason||'合同未通过')}）`).join('；')}</p>`:'';
    $('#corpusJobPanel').innerHTML=`<section class="card corpus-job"><div class="row spread wrap"><h3>${kindLabel(job.kind)} · ${phaseName[job.phase]||job.phase} · ${jobState[job.status]||job.status}${job.control==='pause'?' · 当前调用后暂停':''}</h3><select id="chooseCorpusJob" aria-label="选择拆解任务">${jobs.map(j=>`<option value="${esc(j.id)}" ${j.id===shownJob?'selected':''}>${kindLabel(j.kind)} · ${jobState[j.status]} · ${esc(j.created_at)}</option>`).join('')}</select></div>
      <p class="muted">任务规格 v${esc(job.structure_schema_version)} · 调用 ${job.calls_used} / 上限 ${job.options.max_calls} · 已读 ${chars(coverage.survey_ranges)} 字符${publishedCount?` · <strong>已直接核验入库 ${publishedCount} 条方法</strong>`:''}${fpSummary}${xySummary}</p>
      ${skipNotice}${job.error?`<p class="error">${esc(job.error)}</p>`:''}<div class="row wrap">${job.status==='running'?'<button class="secondary" id="pauseCorpusJob">当前调用后暂停</button>':''}${['paused','failed'].includes(job.status)?'<button class="button" id="resumeCorpusJob">续接 / 重试</button>':''}${['pending','running','paused','failed'].includes(job.status)?'<button class="ghost" id="cancelCorpusJob">取消此任务（保留记录）</button>':''}${publishedCount?'<a class="button" href="#/kb/items">查看已入库方法</a>':''}<button class="ghost" id="corpusCallList">查看逐次调用记录</button></div></section>`;
    $('#chooseCorpusJob').onchange=e=>{shownJob=e.target.value;paintJobs().catch(fail);};
    for(const action of ['pause','cancel'])$(`#${action}CorpusJob`)?.addEventListener('click',e=>busy(e.currentTarget,async()=>{await api.post(root+'/jobs/'+enc(job.id),{action});await load();}));
    $('#resumeCorpusJob')?.addEventListener('click',()=>openCorpusResume({book,job,reload:load}));
    $('#corpusCallList').onclick=()=>{
      drawer('拆解调用记录',`<p class="muted">每条保留完整输入、模型输出、状态及校验错误。未知结果不会自动重试。</p>${job.calls.map(c=>`<div class="todo-row"><span class="grow">${c.seq} · ${phaseName[c.phase]} · ${esc(c.status)} ${esc(c.error||'')}</span><button class="ghost" data-corpus-call="${c.seq}">查看输入输出</button></div>`).join('')||'<p>尚未发送调用。</p>'}`);
      $$('[data-corpus-call]').forEach(b=>b.onclick=()=>busy(b,async()=>{
        const call=await api.get(root+'/jobs/'+enc(job.id)+'/calls/'+b.dataset.corpusCall,ctx.signal);
        drawer('完整调用输入与输出',`<pre class="raw-data">${esc(JSON.stringify(call,null,2))}</pre>`);
      }));
    };
  }
  ctx.content.innerHTML=loading();await load();
}
