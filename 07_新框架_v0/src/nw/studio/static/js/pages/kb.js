import {api,enc,query} from '../api.js';
import {$,$$,esc,icon,empty,loading,readable,drawer,fail,busy,toast} from '../ui.js';
import {slotName,STEPS} from '../components/WizardStep.js';
import {RecCard} from '../components/RecCard.js';
import {mountComboPicker,comboAssetCountsHtml,comboAssetSummaryHtml} from '../components/ComboPicker.js';
import {openWizard} from './wizard.js';
import {renderMethods} from './methods.js';
import {renderPrerequisites} from './prerequisites.js';
import {analysisCatalogHtml} from './corpus_view.js';
export async function render(ctx){const page=ctx.subpage||'combos';ctx.sidebar('知识库',[['kb/combos','精准流派组合方案库','layers'],['kb/types','底层原子类型知识','brain'],['kb/decomposition','拆解条目与方法论','book'],['kb/prerequisites','步骤资料需求蓝图','list'],['kb/items','制作方法目录','layers'],['kb/search','高级检索','search']],'<strong>精准流派组合隔离沉淀</strong>所有拆解与反推资料按「男/女频 › 主类型 + 子类型1 + 子类型2 › 流派组合」精准绑定，无对应参考绝不跨类借用。');const titles={combos:'精准流派组合方案库',types:'底层原子类型知识',items:'制作方法目录',prerequisites:'步骤资料需求蓝图与前置',decomposition:'拆解条目与步骤绑定',legacy:'历史局部短文',upgrades:'历史升级记录',search:'高级检索'};ctx.content.innerHTML=`<div class="page"><div class="page-heading"><div><div class="eyebrow">KNOWLEDGE & CRAFT</div><h1>${titles[page]||titles.combos}</h1><p class="page-description">${{combos:'男频/女频完全隔离；查看每个精准流派组合专属绑定的核验方法、4D 技法、人物图鉴、态度卡、用词卡与三检实文。',types:'维护底层原子类型定义与防跑偏概念提示词。',items:'按制作步骤、生产任务、层级和设计产物组织可复用方法。',prerequisites:'查看新版六步各自读取的资料、交付内容和使用说明。',legacy:'保留历史短文、证据及统计；完整方法需要另行补齐与审核。',decomposition:'按各制作步骤所需资料组织拆解条目：先读取与检索，再分别判定作用性与方式性，并绑定到对应步骤。',upgrades:'查阅局部短文的升级记录与当时的审核依据。',search:'需要查证时，在这里检索六大资料与 F2 台账。'}[page]}</p></div></div><div id="kbContent"></div></div>`;if(page==='combos')await combos(ctx);else if(page==='decomposition'){
    const catalog=await api.get('/corpus/catalog',ctx.signal);
    if(!ctx.alive())return;
    const natures=(catalog.material_natures||[]).length?`<section class="card" style="margin-bottom:20px"><h3>资料性质分类（不同用途绑定不同制作步骤）</h3><div class="stack" style="margin-top:10px">${catalog.material_natures.map(n=>`<div><strong>${esc(n.name)}</strong>：<span class="muted">${esc(n.description)}</span></div>`).join('')}</div></section>`:'';
    $('#kbContent').innerHTML=natures+analysisCatalogHtml(catalog)+`<div class="row wrap" style="margin-top:16px"><a class="button" href="#/kb/prerequisites">查看六步资料与读取规则</a><a class="secondary" href="#/staging">打开作品拆解</a><a class="secondary" href="#/kb/items">按步骤查看制作方法</a></div><details class="details" style="margin-top:16px"><summary>历史资料</summary><a class="text-link" href="#/kb/legacy">局部短文与原文</a> · <a class="text-link" href="#/kb/upgrades">升级审核记录</a></details>`;
  }else if(page==='items')await renderMethods(ctx);else if(page==='prerequisites')await renderPrerequisites(ctx);else if(page==='legacy')await items(ctx);else if(page==='upgrades')await upgrades(ctx);else if(page==='search')search(ctx);else await types(ctx);}
async function combos(ctx){
  let activeCh=ctx.params.get('channel')==='female'?'female':'male';
  let allCombos=[];
  let statusFilter='all';
  $('#kbContent').innerHTML=`<div class="stack" style="gap:20px">
    <div class="row spread wrap">
      <div class="segmented" id="kbChannelSwitch">
        <button type="button" data-kb-ch="male" class="${activeCh==='male'?'active':''}">♂ 男频精准方案库</button>
        <button type="button" data-kb-ch="female" class="${activeCh==='female'?'active':''}">♀ 女频精准方案库</button>
      </div>
      <div class="row wrap" style="gap:8px">
        <a class="secondary" href="#/staging">去拆解库补齐资料</a>
        <a class="secondary" href="#/atlas">打开精准组合图鉴</a>
      </div>
    </div>
    <section class="stack" style="gap:10px">
      <div class="row spread wrap">
        <h2 id="kbComboListTitle">精准流派组合列表</h2>
        <div class="combo-filter-row" id="kbComboFilterRow"></div>
      </div>
      <div id="kbComboCards">${loading()}</div>
    </section>
    <div class="divider" style="margin:6px 0"></div>
    <section class="stack" style="gap:10px">
      <div>
        <h2>流派组合核验与自定义手选</h2>
        <p class="muted" style="font-size:12px;margin-top:3px">点击上方组合列表即可核验该精准组合下已绑定的专属资料；如需新搭配，可在下方展开五层手选自由拼装（无对应精准参考绝不借用其他组合）。</p>
      </div>
      <div id="kbComboExplorerMount"></div>
    </section>
  </div>`;

  let pickerHandle=null;
  function paintList(){
    const chCls=activeCh==='female'?'female':'male';
    const readyList=allCombos.filter(c=>c.has_assets||c.playbook_locked);
    const pendingList=allCombos.filter(c=>!c.has_assets&&!c.playbook_locked);
    const visible=statusFilter==='ready'?readyList:(statusFilter==='pending'?pendingList:allCombos);
    $('#kbComboListTitle').textContent=`${activeCh==='female'?'♀ 女频':'♂ 男频'} · 流派组合列表（已补料 ${readyList.length} / 共 ${allCombos.length} 个）`;
    const filterEl=$('#kbComboFilterRow');
    if(filterEl){
      filterEl.innerHTML=`<button type="button" class="combo-filter-chip ${chCls} ${statusFilter==='all'?'active':''}" data-kb-st="all">全部 (${allCombos.length})</button>
        <button type="button" class="combo-filter-chip ${chCls} ${statusFilter==='ready'?'active':''}" data-kb-st="ready">✅ 已有资料 / 模板 (${readyList.length})</button>
        <button type="button" class="combo-filter-chip ${chCls} ${statusFilter==='pending'?'active':''}" data-kb-st="pending">⏳ 待补资料 (${pendingList.length})</button>`;
      $$('[data-kb-st]',filterEl).forEach(b=>{b.onclick=()=>{statusFilter=b.dataset.kbSt||'all';paintList();};});
    }
    const listEl=$('#kbComboCards');
    if(!visible.length){
      listEl.innerHTML=empty(`当前筛选条件下暂无流派组合`,'可在拆解库或反推库导入对应频道的参考书并绑定流派组合，资料将自动隔离归档至此。','<a class="secondary" href="#/staging">前往拆解库</a>','layers');
      return;
    }
    listEl.innerHTML=`<div class="rec-grid">${visible.map(c=>{
      const typePath=[c.main_type_name,...(c.sub_type_names||[])].filter(Boolean).join(' + ');
      const tropeTitle=(c.trope_names||[]).join(' / ')||c.label.replace(/^男频 › |^女频 › /,'');
      return `<article class="card stack" style="gap:8px;padding:16px">
        <div class="row spread wrap">
          <span class="tag ${chCls}">${esc(typePath)}</span>
          <div class="row wrap" style="gap:4px">
            ${c.playbook_locked?`<span class="tag green">🔒 专属模板 v${c.playbook_version||1}</span>`:''}
            <span class="tag ${c.has_assets?'green':''}">${c.has_assets?`专属资料 ${c.total_assets} 项`:'待补资料'}</span>
          </div>
        </div>
        <h3 style="font-size:14px;line-height:1.45">${esc(tropeTitle)}</h3>
        ${c.desc?`<p class="muted" style="font-size:11px;margin:0;line-height:1.45">${esc(c.desc)}</p>`:''}
        <div class="row wrap" style="gap:5px">${comboAssetCountsHtml(c.counts)||'<span class="muted" style="font-size:11px">待补专属资产</span>'}</div>
        <div class="row wrap" style="gap:8px;margin-top:auto">
          <a class="secondary" href="#/atlas/${enc(c.id)}">${c.playbook_locked?'查看锁定模板':'配置专属模板'}</a>
          <button type="button" class="button" data-kb-write-combo="${esc(c.id)}">${icon('pen')} 用此组合开写</button>
        </div>
      </article>`;
    }).join('')}</div>`;
    $$('[data-kb-write-combo]',listEl).forEach(btn=>{
      btn.onclick=()=>{
        const picked=allCombos.find(x=>x.id===btn.dataset.kbWriteCombo);
        if(picked)openWizard({prefill:picked});
      };
    });
  }
  async function loadList(){
    const res=await api.get(`/combos?channel=${enc(activeCh)}&include_catalog=1`,ctx.signal);
    if(!ctx.alive())return;
    allCombos=res.combos||[];
    paintList();
  }

  $$('[data-kb-ch]').forEach(btn=>{
    btn.onclick=async()=>{
      const next=btn.dataset.kbCh;
      if(next===activeCh)return;
      activeCh=next;
      statusFilter='all';
      $$('[data-kb-ch]').forEach(b=>b.classList.toggle('active',b===btn));
      await loadList();
      if(pickerHandle)await pickerHandle.setState({channel:activeCh,main_type:'',sub_types:[],tropes:[]});
    };
  });

  await loadList();
  if(!ctx.alive())return;
  pickerHandle=await mountComboPicker($('#kbComboExplorerMount'),{
    initial:{channel:activeCh,main_type:'',sub_types:[],tropes:[]},
    showAssetBanner:true,
    showPopulatedQuickBar:true,
    showAssetItems:true,
    primaryActionLabel:'点击流派组合核验专属资料',
  });
}
async function types(ctx){const data=await api.get('/genres',ctx.signal);if(!ctx.alive())return;const flat=data.genres.flatMap(g=>[g,...g.children]);const optTag=g=>{const bits=[];if(g.method_count)bits.push(`${g.method_count}法`);if(g.technique_count)bits.push(`${g.technique_count}技`);if(g.card_count)bits.push(`${g.card_count}卡`);if(g.excerpt_count)bits.push(`${g.excerpt_count}文`);return bits.length?`（已绑 ${bits.join(' · ')}）`:'';};$('#kbContent').innerHTML=`<div class="row" style="margin-bottom:24px"><select id="kbType" aria-label="选择类型" class="grow">${flat.map(g=>`<option value="${esc(g.id)}" ${ctx.params.get('type')===g.id?'selected':''}>${g.parent_id?'　':''}${esc(g.name)}${optTag(g)}</option>`).join('')}</select><a class="secondary" id="typeAtlas">查看图鉴</a></div><div id="typeForm"></div>`;let sequence=0;async function load(){const seq=++sequence;const id=$('#kbType').value;$('#typeAtlas').href=`#/atlas/${enc(id)}`;$('#typeForm').innerHTML=loading();const row=await api.get(`/kb/types/${enc(id)}`,ctx.signal);if(!ctx.alive()||seq!==sequence)return;const bc=row.bound_corpus;const ck=row.concept_knowledge||{};const hlPreview=[...(bc?.methods||[]).slice(0,4).map(m=>`[核验方法] ${m.title}`),...(bc?.craft_highlights||[]).slice(0,6)];const boundCard=bc&&bc.has_bound_materials?`<section class="card stack" style="margin-bottom:16px"><div class="row spread wrap"><strong>已绑定拆解与反推资料（立项选此类型时自动带入六步写作）</strong><button type="button" class="secondary" id="syncCorpusToType">${icon('refresh')} 从拆解资料同步补全本类型</button></div><div class="row wrap">${bc.book_count?`<span class="tag green">参考书 ${bc.book_count} 本</span>`:''}${bc.method_count?`<span class="tag blue">核验方法 ${bc.method_count} 条</span>`:''}${bc.technique_count?`<span class="tag green">4D 实战技法 ${bc.technique_count} 条</span>`:''}${bc.atlas_count?`<span class="tag blue">人物图鉴 ${bc.atlas_count} 条</span>`:''}${bc.attitude_count?`<span class="tag blue">态度表达卡 ${bc.attitude_count} 张</span>`:''}${bc.expression_count?`<span class="tag green">灵动用词卡 ${bc.expression_count} 条</span>`:''}${bc.fingerprint_count?`<span class="tag green">四维指纹 ${bc.fingerprint_count} 张</span>`:''}${bc.excerpt_count?`<span class="tag">三检实文 ${bc.excerpt_count} 段</span>`:''}${bc.ready_steps?`<span class="tag">覆盖 ${bc.ready_steps}/${bc.total_steps} 步</span>`:''}${ck.has_concepts?`<span class="tag blue">类型概念知识 v${ck.version||1}</span>`:''}</div>${hlPreview.length?`<ul class="muted" style="margin:0 0 0 18px;font-size:12px">${hlPreview.slice(0,8).map(t=>`<li>${esc(t)}</li>`).join('')}</ul>`:''}</section>`:'';const conceptFields=[['public_canon_reusables','公域可直接沿用角色与背景（如三国/历史人物、官制格局）'],['item_mechanics','道具/器物/资源概念与用法（模糊概念提示，脱原作专名）'],['power_factions','能力体系与势力架构概念'],['role_archetypes','常见角色功能原型'],['anti_drift_cues','防跑偏概念提示词']];$('#typeForm').innerHTML=`${boundCard}<form id="saveTypeForm" class="stack"><div class="notice">每次保存都会增加知识版本。包含、排除与特征每行填写一条；拆解新书入库后也会自动提炼脱剧情特征与「类型概念知识」到此知识库，并随项目卡自动送给六步模型读取。</div><label class="field"><span>定义</span><textarea name="definition" rows="3" placeholder="待补充">${esc(row.definition)}</textarea></label><div class="form-grid">${[['includes','包含项'],['excludes','排除项'],['features','区别特征（用于自动建议）'],['examples','典型元素'],['counterexamples','反例']].map(([key,label])=>`<label class="field"><span>${label}</span><textarea name="${key}" rows="4" placeholder="每行一条">${esc((row[key]||[]).join('\n'))}</textarea></label>`).join('')}</div><fieldset class="method-section stack" style="gap:10px"><legend><strong>类型概念知识提示词（供六步模型读取防跑偏 · 已汇集 ${(ck.source_book_ids||[]).length} 本参考书）</strong></legend>${ck.prompt_summary?`<div class="notice" style="margin:0;white-space:pre-wrap;font-size:12px"><strong>当前送给模型的模糊概念提示预览：</strong>\n${esc(ck.prompt_summary)}</div>`:'<p class="muted" style="margin:0;font-size:12px">尚无已提炼的类型概念知识；可在拆解库对本类型参考书点击「提炼类型概念知识」或运行精准拆解自动沉淀，也可在此手工维护。</p>'}<div class="form-grid">${conceptFields.map(([key,label])=>`<label class="field"><span>${label}</span><textarea name="concept_${key}" rows="3" placeholder="每行一条模糊概念提示">${esc((ck[key]||[]).join('\n'))}</textarea></label>`).join('')}</div></fieldset><div class="row spread"><span class="muted">当前版本 ${row.version}</span><button class="button" type="submit">${icon('check')} 保存类型知识与概念提示</button></div></form>`;$('#syncCorpusToType')?.addEventListener('click',e=>busy(e.currentTarget,async()=>{const res=await api.post(`/kb/types/${enc(id)}/sync-corpus`,{});toast(res.synced?.length?'已从拆解资料同步补全本类型知识':'本类型已包含全部拆解提炼条目');await load();}));$('#saveTypeForm').onsubmit=e=>{e.preventDefault();const body={version:row.version,concept_knowledge:{}};new FormData(e.target).forEach((v,k)=>{if(k.startsWith('concept_')){body.concept_knowledge[k.slice(8)]=String(v).split('\n').map(x=>x.trim()).filter(Boolean);}else{body[k]=k==='definition'?v:String(v).split('\n').map(x=>x.trim()).filter(Boolean);}});busy(e.target.querySelector('button[type=submit]'),async()=>{await api.post(`/kb/types/${enc(id)}`,body);toast('类型知识与概念提示词已保存');await load();});};}$('#kbType').onchange=()=>load().catch(fail);await load();}
async function items(ctx){const genreData=await api.get('/genres',ctx.signal);if(!ctx.alive())return;$('#kbContent').innerHTML=`<div class="row wrap" style="margin-bottom:24px"><select id="itemSlot" aria-label="资料板块">${STEPS.slice(0,8).map(s=>`<option value="${s.slot}">${s.name}</option>`).join('')}</select><select id="itemType" aria-label="资料类型"><option value="">全部类型</option>${genreData.genres.map(g=>`<option value="${esc(g.id)}">${esc(g.name)}</option>`).join('')}</select><span class="muted">同一本书、同一用法最多计一次</span></div><div id="itemResults"></div>`;let serial=0;async function load(){const seq=++serial;const slot=$('#itemSlot').value,types=$('#itemType').value?[$('#itemType').value]:[];$('#itemResults').innerHTML=loading();const [data,recs]=await Promise.all([api.get(`/kb/items?${query({slot,types})}`,ctx.signal),api.get(`/recommend?${query({slot,types})}`,ctx.signal)]);if(!ctx.alive()||seq!==serial)return;$('#itemResults').innerHTML=`<div class="rec-grid">${recs.recommendations.map((r,i)=>RecCard(r,i)).join('')}</div>${data.stats.length?`<div class="table-wrap"><table class="data-table"><thead><tr><th>板块 / 选项</th><th>拆解用法</th><th>审稿后采用</th><th>来源作品</th><th></th></tr></thead><tbody>${data.stats.map((s,i)=>`<tr><td>${esc(slotName(s.slot||slot))} · ${esc(s.name)}</td><td>${s.corpus_count}</td><td>${s.adopt_count}</td><td>${(s.books||[]).length} 本</td><td><button class="ghost" data-item-row="${i}">展开条目</button></td></tr>`).join('')}</tbody></table></div>`:empty('没有符合条件的历史短文','当前拆解内容可在拆解条目页查看。','<a class="secondary" href="#/staging">前往拆解库</a>','layers')}`;async function detail(key){let rows=data.items.filter(i=>i.option_key===key);if(!rows.length){const rec=recs.recommendations.find(r=>r&&r.option_key===key);const allSlot=await api.get(`/kb/items?${query({slot})}`,ctx.signal);const bookIds=new Set((rec?.books||[]).map(b=>b.id));rows=allSlot.items.filter(i=>i.option_key===key&&(!bookIds.size||bookIds.has(i.book_id)));}drawer('用法与原文证据',rows.length?rows.map(i=>`<section class="card" style="margin-bottom:16px"><h3>${esc(i.name||i.option_key)}</h3><p style="margin:12px 0">${esc(i.usage_text)}</p><blockquote class="evidence">${esc(i.evidence?.quote||'')}</blockquote><p class="muted">${esc(i.book_title||i.book_id)} · 位置 ${i.evidence?.start??'—'}–${i.evidence?.end??'—'}</p><a class="text-link" href="#/staging/${enc(i.book_id)}?view=legacy" data-source-book>查看来源作品 →</a></section>`).join(''):empty('暂无更多条目证据','请前往拆解库查看来源作品。','','layers'));$$('[data-source-book]').forEach(a=>a.onclick=()=>$('#drawer').close());}$$('[data-item-row]').forEach(b=>b.onclick=()=>detail(data.stats[Number(b.dataset.itemRow)].option_key).catch(fail));$$('#itemResults [data-rec]').forEach(b=>b.onclick=()=>detail(b.dataset.rec).catch(fail));}$('#itemSlot').onchange=()=>load().catch(fail);$('#itemType').onchange=()=>load().catch(fail);await load();}
async function upgrades(ctx){const data=await api.get('/kb/upgrades',ctx.signal);if(!ctx.alive())return;const rows=data.upgrades||[];$('#kbContent').innerHTML=`<div class="notice" style="margin-bottom:24px">这里保存局部短文的历史升级审核。新建制作任务使用已批准的结构拆解方法。</div><div class="tabs" id="upgradeTabs"><button class="active" data-upgrade-status="pending">待批准</button><button data-upgrade-status="approved">已批准</button><button data-upgrade-status="rejected">已驳回</button></div><div id="upgradeList"></div>`;function paint(status){const selected=rows.filter(u=>u.status===status);$('#upgradeList').innerHTML=selected.length?selected.map(u=>`<section class="card" style="margin-bottom:16px"><div class="row spread"><h3>${esc(u.name||u.usage_text||u.id)}</h3><span class="tag">${{enhance:'增强',fill:'补缺',new:'新增'}[u.kind]||esc(u.kind)}</span></div><p class="muted" style="margin:14px 0">${esc(u.reason||u.description||'与现有资料比对后提出，等待作者核对。')}</p><div class="row wrap"><button class="secondary" data-upgrade-detail="${esc(u.id)}">查看依据</button></div></section>`).join(''):empty('暂无'+({pending:'待批准',approved:'已批准',rejected:'已驳回'}[status])+'候选','本页记录局部短文历史升级的审核情况。','','spark');$$('[data-upgrade-detail]').forEach(b=>b.onclick=()=>drawer('升级候选依据',readable(rows.find(u=>u.id===b.dataset.upgradeDetail))));}$$('[data-upgrade-status]').forEach(b=>b.onclick=()=>{$$('[data-upgrade-status]').forEach(x=>x.classList.toggle('active',x===b));paint(b.dataset.upgradeStatus);});paint('pending');}
async function search(ctx){
  const blueprint = await api.get('/kb/step-blueprint', ctx.signal);
  if (!ctx.alive()) return;
  const stageOpts = [['', '全部创作环节'], ...blueprint.steps.map(step => [step.step_id, step.title])];
  const stepNames = Object.fromEntries(stageOpts);
  let offset=0,limit=40,ledgerFacets={dispositions:{},corpora:{}};
  $('#kbContent').innerHTML=`<form id="kbSearchForm" class="stack" style="gap:12px">
    <div class="row wrap">
      <input class="grow" id="advancedQuery" placeholder="输入原文关键词、条目编号或资料名称（可留空按步骤/状态筛选）…" aria-label="原文检索关键词">
      <select id="advancedScope" aria-label="检索范围"><option value="materials">六步创作资料</option><option value="ledger">F2 问题台账</option></select>
      <button class="button" type="submit">${icon('search')} 检索</button>
    </div>
    <div id="kbSearchFilters" class="row wrap"></div>
  </form>
  <div id="kbSearchPagination" style="margin-top:16px"></div>
  <div id="advancedResults" style="margin-top:14px">${empty('查阅六步资料与历史问题台账','可按制作步骤、资料就绪状态（design_ready / reference / blocked）、资料域或台账处置状态精准筛选。','','search')}</div>`;

  function renderFilterControls(){
    const isMat=$('#advancedScope').value==='materials';
    const prevStage=$('#materialStageFilter')?.value||ctx.params.get('stage')||'';
    const prevState=$('#materialStateFilter')?.value||'';
    const prevProf=$('#materialProfileFilter')?.value||'';
    const prevDisp=$('#ledgerDispositionFilter')?.value||'';
    const prevCorp=$('#ledgerCorpusFilter')?.value||'';
    if(isMat){
      $('#kbSearchFilters').innerHTML=`
        <label class="field"><span>路由步骤</span><select id="materialStageFilter">${stageOpts.map(([v,l])=>`<option value="${esc(v)}" ${v===prevStage?'selected':''}>${esc(l)}</option>`).join('')}</select></label>
        <label class="field"><span>资料状态</span><select id="materialStateFilter">
          <option value="" ${!prevState?'selected':''}>全部状态</option>
          <option value="design_ready" ${prevState==='design_ready'?'selected':''}>design_ready（可直接设计）</option>
          <option value="reference" ${prevState==='reference'?'selected':''}>reference（参考需实例化）</option>
          <option value="blocked" ${prevState==='blocked'?'selected':''}>blocked（原义待核隔离）</option>
        </select></label>
        <label class="field"><span>资料域（Profile）</span><input id="materialProfileFilter" value="${esc(prevProf)}" placeholder="如 character / world / anchor"></label>`;
    }else{
      const disps=Object.entries(ledgerFacets.dispositions||{});
      const corps=Object.entries(ledgerFacets.corpora||{});
      $('#kbSearchFilters').innerHTML=`
        <label class="field"><span>处置状态（Disposition）</span><select id="ledgerDispositionFilter">
          <option value="">全部状态</option>
          ${disps.map(([k,c])=>`<option value="${esc(k)}" ${k===prevDisp?'selected':''}>${esc(k)}（${c}）</option>`).join('')}
          ${!disps.length?`<option value="open" ${prevDisp==='open'?'selected':''}>open</option><option value="resolved" ${prevDisp==='resolved'?'selected':''}>resolved</option>`:''}
        </select></label>
        <label class="field"><span>来源分卷（Corpus）</span><select id="ledgerCorpusFilter">
          <option value="">全部分卷</option>
          ${corps.map(([k,c])=>`<option value="${esc(k)}" ${k===prevCorp?'selected':''}>${esc(k)}（${c}）</option>`).join('')}
        </select></label>`;
    }
  }

  async function executeSearch(){
    const source=$('#advancedScope').value;
    const params=source==='materials'
      ?{q:$('#advancedQuery').value,stage:$('#materialStageFilter')?.value||'',state:$('#materialStateFilter')?.value||'',profile:($('#materialProfileFilter')?.value||'').trim(),limit,offset}
      :{q:$('#advancedQuery').value,disposition:$('#ledgerDispositionFilter')?.value||'',corpus:$('#ledgerCorpusFilter')?.value||'',limit,offset};
    const data=await api.get(`/${source}/search?${query(params)}`,ctx.signal);
    if(!ctx.alive())return;
    if(source==='ledger'&&data.facets){ledgerFacets=data.facets;renderFilterControls();}
    const rows=data.items||data.results||data.rows||data.sources||data.issues||[];
    const total=Number(data.total||rows.length||0);
    const startIdx=total?offset+1:0,endIdx=Math.min(total,offset+rows.length);
    $('#kbSearchPagination').innerHTML=total?`<div class="row spread wrap"><span class="muted">显示第 ${startIdx}–${endIdx} 条 / 共 ${total} 条</span><div class="row" style="gap:8px"><button type="button" class="secondary" id="kbPrevPage" ${offset<=0?'disabled':''}>上一页</button><button type="button" class="secondary" id="kbNextPage" ${offset+limit>=total?'disabled':''}>下一页</button></div></div>`:'';
    $('#kbPrevPage')?.addEventListener('click',()=>{offset=Math.max(0,offset-limit);executeSearch().catch(fail);});
    $('#kbNextPage')?.addEventListener('click',()=>{offset+=limit;executeSearch().catch(fail);});
    $('#advancedResults').innerHTML=rows.length?rows.map((r,i)=>`<div class="card" style="margin-bottom:12px">
      <div class="row spread wrap">
        <h3>${esc(r.key||r.name||r.title||r.source_id||r.issue_id||r.id||'检索记录')}</h3>
        <div class="row wrap" style="gap:6px">
          ${r.profile?`<span class="tag blue">${esc(r.profile)}</span>`:''}
          ${r.state?`<span class="tag ${r.state==='design_ready'?'green':r.state==='reference'?'amber':''}">${esc(r.state)}</span>`:''}
          ${r.disposition?`<span class="tag">${esc(r.disposition)}</span>`:''}
        </div>
      </div>
      <p class="muted" style="margin:10px 0;white-space:pre-wrap">${esc(r.meaning||r.snippet||r.text||r.summary||r.problem||r.description||r.source_key||'')}</p>
      ${r.stages?.length?`<small class="muted">路由步骤：${r.stages.map(stage=>esc(stepNames[stage]||stage)).join('、')}</small><br>`:''}
      ${r.path?`<small class="faint">来源路径：${esc(r.path)}</small><br>`:''}
      <button class="ghost" style="margin-top:6px" data-search-row="${i}">查看详情与本步用法</button>
    </div>`).join(''):empty('没有匹配记录','尝试调整筛选条件、缩短关键词或切换检索范围。','','search');

    $$('[data-search-row]').forEach(b=>b.onclick=()=>{
      const row=rows[Number(b.dataset.searchRow)];
      if(source==='materials'&&row.id){
        drawer('资料原文与各步用法',loading());
        api.get(`/materials/detail?${query({id:row.id})}`,ctx.signal).then(detail=>{
          const usages=Object.entries(detail.step_usages||{});
          $('#drawerBody').innerHTML=`<div class="stack" style="gap:12px">
            <div class="row wrap" style="gap:6px">
              <span class="tag blue">${esc(detail.source?.profile||'')}</span>
              <span class="tag ${detail.source_state==='design_ready'?'green':'amber'}">${esc(detail.source_state||'')}</span>
              <span class="tag">使用方式：${esc(detail.use_mode||'')}</span>
            </div>
            ${(detail.routed_stages||[]).length?`<p class="muted" style="margin:0;font-size:12px"><strong>绑定步骤：</strong>${detail.routed_stages.map(stage=>esc(stepNames[stage]||stage)).join(' → ')}</p>`:''}
            ${usages.length?`<div class="card stack"><strong>各制作步骤【本步用法】说明</strong>${usages.map(([st,txt])=>`<div><span class="tag blue">${esc(stepNames[st]||st)}</span><p class="muted" style="margin:6px 0 0;white-space:pre-wrap;font-size:12px">${esc(txt)}</p></div>`).join('')}</div>`:''}
            ${detail.meaning?`<div class="card"><strong>核定释义</strong><p style="margin:6px 0 0;white-space:pre-wrap;font-size:13px">${esc(detail.meaning)}</p></div>`:''}
            ${detail.original_text?`<div class="card"><strong>原始条文全文</strong><pre class="raw-data" style="white-space:pre-wrap">${esc(detail.original_text)}</pre></div>`:''}
            <details class="details"><summary>原始定位、问题台账与完整字段</summary><pre class="raw-data">${esc(JSON.stringify(detail,null,2))}</pre></details>
          </div>`;
        }).catch(err=>{$('#drawerBody').innerHTML=`<p class="error">${esc(err.message)}</p>`;});
      }else{
        drawer('台账记录查证',readable(row)+`<details class="details"><summary>原始定位与字段</summary><pre class="raw-data">${esc(JSON.stringify(row,null,2))}</pre></details>`);
      }
    });
  }

  renderFilterControls();
  if (ctx.params.get('stage')) await executeSearch();
  $('#advancedScope').onchange=()=>{offset=0;renderFilterControls();executeSearch().catch(fail);};
  $('#kbSearchForm').onsubmit=e=>{e.preventDefault();offset=0;busy(e.target.querySelector('button[type=submit]'),()=>executeSearch());};
}
