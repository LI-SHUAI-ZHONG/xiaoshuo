import {api, enc, query} from '../api.js';
import {$, $$, esc, icon, empty, safeColor, number, loading, fail, busy, toast} from '../ui.js';
import {readCastSamples, castSamplesHtml} from '../components/CastSamples.js';
import {mountComboPicker, comboAssetCountsHtml, comboAssetSummaryHtml} from '../components/ComboPicker.js';
import {openWizard} from './wizard.js';

export async function render(ctx) {
  // Direct exact-match combo detail page: #/atlas/cm_xxxxxxxxxxxx
  if (ctx.id && ctx.id.startsWith('cm_')) {
    await comboDetail(ctx, ctx.id);
    return;
  }

  const [data, maleCombosRes, femaleCombosRes] = await Promise.all([
    api.get('/genres', ctx.signal),
    api.get('/combos?channel=male&include_catalog=1', ctx.signal).catch(() => ({combos: []})),
    api.get('/combos?channel=female&include_catalog=1', ctx.signal).catch(() => ({combos: []})),
  ]);
  if (!ctx.alive()) return;
  const genres = data.genres || [];
  const flat = genres.flatMap(g => [g, ...(g.children || [])]);
  ctx.state.genres = genres;

  const maleCombos = maleCombosRes.combos || [];
  const femaleCombos = femaleCombosRes.combos || [];
  const maleReady = maleCombos.filter(c => c.has_assets || c.playbook_locked).length;
  const femaleReady = femaleCombos.filter(c => c.has_assets || c.playbook_locked).length;

  ctx.sidebar(
    '类型图鉴',
    [['atlas', '精准流派组合图鉴', 'atlas'], ['kb/combos', '精准组合方案库', 'layers'], ['kb/types', '底层原子类型知识', 'brain']],
    `<strong>男频 ${maleReady}/${maleCombos.length} · 女频 ${femaleReady}/${femaleCombos.length} 套流派组合已补料</strong><br>严格按「频道 › 最多 3 层原子题材 › 流派组合」隔离绑定，无对应精准参考绝不借用。`,
  );

  const genre = flat.find(g => g.id === ctx.id);
  if (ctx.id && genre) {
    await legacyGenreDetail(ctx, data, genre, flat);
    return;
  }

  let activeCh = ctx.params.get('channel') === 'female' ? 'female' : 'male';
  let activeView = ctx.params.get('view') === 'legacy' ? 'legacy' : 'combos';
  let atlasComboStatus = 'all';

  ctx.content.innerHTML = `<div class="page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">THE ATLAS OF PRECISE COMBOS</div>
        <h1>精准流派组合图鉴</h1>
        <p class="page-description">男频与女频独立分区；直接从流派组合列表配置专属模板或一键开写，补齐拆解资料后自动就绪。</p>
      </div>
      <div class="segmented" id="atlasChannelBar">
        <button type="button" data-atlas-ch="male" class="${activeCh === 'male' ? 'active' : ''}">♂ 男频（${maleReady}/${maleCombos.length}）</button>
        <button type="button" data-atlas-ch="female" class="${activeCh === 'female' ? 'active' : ''}">♀ 女频（${femaleReady}/${femaleCombos.length}）</button>
      </div>
    </div>

    <div class="tabs" id="atlasModeTabs">
      <button type="button" data-atlas-view="combos" class="${activeView === 'combos' ? 'active' : ''}">流派组合列表（全部产品线）</button>
      <button type="button" data-atlas-view="explore" class="${activeView === 'explore' ? 'active' : ''}">组合挑选与自定义手选</button>
      <button type="button" data-atlas-view="legacy" class="${activeView === 'legacy' ? 'active' : ''}">底层原子题材目录</button>
    </div>

    <div id="atlasMainBody"></div>
  </div>`;

  async function paintBody() {
    const body = $('#atlasMainBody');
    const combos = activeCh === 'female' ? femaleCombos : maleCombos;
    if (activeView === 'combos') {
      const readyList = combos.filter(c => c.has_assets || c.playbook_locked);
      const pendingList = combos.filter(c => !c.has_assets && !c.playbook_locked);
      const visible = atlasComboStatus === 'ready' ? readyList : (atlasComboStatus === 'pending' ? pendingList : combos);
      const chCls = activeCh === 'female' ? 'female' : 'male';
      body.innerHTML = `<div class="row spread wrap" style="margin-bottom:14px">
        <div class="combo-filter-row">
          <button type="button" class="combo-filter-chip ${chCls} ${atlasComboStatus === 'all' ? 'active' : ''}" data-atlas-st="all">全部组合 (${combos.length})</button>
          <button type="button" class="combo-filter-chip ${chCls} ${atlasComboStatus === 'ready' ? 'active' : ''}" data-atlas-st="ready">✅ 已补资料 / 已锁模板 (${readyList.length})</button>
          <button type="button" class="combo-filter-chip ${chCls} ${atlasComboStatus === 'pending' ? 'active' : ''}" data-atlas-st="pending">⏳ 待补资料 (${pendingList.length})</button>
        </div>
        <a class="secondary" href="#/staging">去拆解库补齐组合资料</a>
      </div>
      ${visible.length ? `<div class="atlas-grid">${visible.map(c => {
        const accent = c.channel === 'female' ? '#e066a6' : '#4f7cff';
        const typePath = [c.main_type_name, ...(c.sub_type_names || [])].filter(Boolean).join(' + ');
        const tropeTitle = (c.trope_names || []).join(' / ') || c.label.replace(/^男频 › |^女频 › /, '');
        return `<article class="atlas-card" style="--genre-color:${accent};display:flex;flex-direction:column;gap:8px">
          <div class="row spread wrap">
            <span class="tag ${c.channel === 'female' ? 'female' : 'male'}">${esc(typePath)}</span>
            <div class="row wrap" style="gap:4px">
              ${c.playbook_locked ? `<span class="tag green">🔒 模板 v${c.playbook_version || 1}</span>` : ''}
              <span class="tag ${c.has_assets ? 'green' : ''}">${c.has_assets ? `专属 ${c.total_assets} 项` : '待补资料'}</span>
            </div>
          </div>
          <a href="#/atlas/${enc(c.id)}" style="display:block">
            <h3 style="font-size:15px;line-height:1.45">${esc(tropeTitle)}</h3>
          </a>
          ${c.desc ? `<p class="muted" style="font-size:12px;margin:0;line-height:1.45">${esc(c.desc)}</p>` : ''}
          <div class="row wrap" style="gap:5px">${comboAssetCountsHtml(c.counts) || '<span class="muted" style="font-size:11px">暂无专属参考资产，仍可先配置/锁定模板或直接开写</span>'}</div>
          <div class="row spread wrap" style="margin-top:auto;padding-top:6px">
            <a class="text-link" href="#/atlas/${enc(c.id)}">${c.playbook_locked ? '查看锁定模板 →' : '查看资料 / 配置模板 →'}</a>
            <button type="button" class="button" style="padding:5px 12px;font-size:11px" data-atlas-write="${esc(c.id)}">${icon('pen')} 用此组合开写</button>
          </div>
        </article>`;
      }).join('')}</div>` : empty('该筛选条件下暂无流派组合', '切换全部组合或前往拆解库导入对应流派参考书。', '<a class="secondary" href="#/staging">前往拆解库</a>', 'atlas')}`;
      $$('[data-atlas-st]', body).forEach(btn => {
        btn.onclick = () => {
          atlasComboStatus = btn.dataset.atlasSt || 'all';
          paintBody().catch(fail);
        };
      });
      $$('[data-atlas-write]', body).forEach(btn => {
        btn.onclick = () => {
          const picked = combos.find(x => x.id === btn.dataset.atlasWrite);
          if (picked) openWizard({prefill: picked});
        };
      });
    } else if (activeView === 'explore') {
      body.innerHTML = `<div id="atlasExplorerMount"></div>`;
      await mountComboPicker($('#atlasExplorerMount', body), {
        initial: {channel: activeCh, main_type: '', sub_types: [], tropes: []},
        showAssetBanner: true,
        showPopulatedQuickBar: true,
        showAssetItems: true,
        primaryActionLabel: '点击流派组合实时核验专属资料',
      });
    } else {
      body.innerHTML = `<div class="row spread wrap" style="margin-bottom:16px">
        <span class="muted">共 ${data.counts.main} 个主类型定义 · 仅用于底层题材释义与防跑偏概念词（写作资料统一按精准组合隔离）</span>
        <input id="atlasSearch" placeholder="搜索基础题材…" aria-label="搜索基础题材">
      </div>
      <div class="atlas-grid" id="atlasLegacyGrid"></div>`;
      const paintLegacy = () => {
        const q = ($('#atlasSearch')?.value || '').trim();
        const rows = q ? flat.filter(g => g.name.includes(q)) : genres;
        $('#atlasLegacyGrid').innerHTML = rows.map(g => `<a class="atlas-card" style="--genre-color:${safeColor(g.color || genres.find(p => p.id === g.parent_id)?.color)}" href="#/atlas/${enc(g.id)}"><span class="genre-swatch">${esc(g.name.slice(0, 1))}</span><h3>${esc(g.name)}</h3><p>${esc(g.definition || '基础题材定义待补充')}</p><div class="atlas-meta"><span>知识库 v${g.type_kb_version || 0}</span></div></a>`).join('') || empty('没有匹配的类型', '尝试更短的关键词。', '', 'search');
      };
      $('#atlasSearch').oninput = paintLegacy;
      paintLegacy();
    }
  }

  $$('[data-atlas-ch]').forEach(btn => {
    btn.onclick = () => {
      activeCh = btn.dataset.atlasCh;
      $$('[data-atlas-ch]').forEach(b => b.classList.toggle('active', b === btn));
      paintBody().catch(fail);
    };
  });
  $$('[data-atlas-view]').forEach(btn => {
    btn.onclick = () => {
      activeView = btn.dataset.atlasView;
      $$('[data-atlas-view]').forEach(b => b.classList.toggle('active', b === btn));
      paintBody().catch(fail);
    };
  });

  await paintBody();
}

async function comboDetail(ctx, comboId) {
  const [detail, initialPlaybook] = await Promise.all([
    api.get(`/combos/${enc(comboId)}`, ctx.signal),
    api.get(`/combos/${enc(comboId)}/playbook`, ctx.signal).catch(() => null),
  ]);
  if (!ctx.alive()) return;
  let pb = initialPlaybook;
  const assets = detail.assets || {};
  const chCls = detail.channel === 'female' ? 'female' : 'male';

  ctx.sidebar(
    '类型图鉴',
    [['atlas', '← 返回精准组合图鉴', 'atlas'], ['kb/combos', '精准组合方案库', 'layers'], ['staging', '拆解库', 'decompose']],
    `<strong>${esc(detail.channel_name)}专属隔离方案</strong><br>坐标 ID：<code>${esc(detail.id)}</code>`,
  );

  ctx.content.innerHTML = `<div class="page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">EXACT COMBO BLUEPRINT · 专属产品生产线</div>
        <h1>${esc(detail.label)}</h1>
        <p class="page-description">频道：${esc(detail.channel_name)} · 题材层：${esc([detail.main_type_name, ...(detail.sub_type_names || [])].join(' + '))} · 流派组合：${esc((detail.trope_names || []).join(' / '))}</p>
      </div>
      <div class="row wrap" style="gap:8px">
        <a class="secondary" href="#/atlas?channel=${enc(detail.channel)}">返回图鉴</a>
        <button class="button" id="writeWithCombo">${icon('pen')} 用这个精准组合写一本</button>
      </div>
    </div>

    <div class="row wrap" style="gap:8px;margin-bottom:20px">
      <span class="tag ${chCls}">${esc(detail.channel_name)}硬隔离</span>
      <span class="tag">坐标 ${esc(detail.id)}</span>
      ${comboAssetCountsHtml(assets.counts)}
    </div>

    <div id="comboPlaybookBox" style="margin-bottom:20px"></div>

    <div class="stack" style="gap:18px">
      ${comboAssetSummaryHtml(assets, {showItems: true})}
      ${(assets.books || []).length ? `<section class="card stack" style="gap:10px">
        <h3>本精准组合的来源参考作品（${assets.books.length} 本）</h3>
        ${assets.books.map(b => `<a class="todo-row" href="#/staging/${enc(b.id)}">${icon('book')}<span class="grow">《${esc(b.title)}》</span><span class="muted">${number(b.words || 0)} 字</span>${icon('chevron')}</a>`).join('')}
      </section>` : ''}
    </div>
  </div>`;

  function renderPlaybook() {
    const box = $('#comboPlaybookBox');
    if (!box) return;
    if (!pb) {
      box.innerHTML = '';
      return;
    }
    const dna = pb.product_dna || {};
    const qa = pb.qa_rubric || {};
    const slots = Object.values(pb.step_slots || {});
    const isLocked = Boolean(pb.locked);
    box.innerHTML = `<section class="card stack" style="gap:14px;padding:18px">
      <div class="row spread wrap" style="gap:10px">
        <div>
          <div class="row wrap" style="gap:8px;align-items:center">
            <h2 style="margin:0;font-size:16px">专属写作模板（Combo Playbook）</h2>
            <span class="tag ${isLocked ? 'green' : 'blue'}">${isLocked ? `🔒 已锁定 v${pb.version}` : `📝 动态装配 v${pb.version}`}</span>
            <span class="tag">6 步工位就绪 ${pb.ready_steps || 0}/${pb.total_steps || 6}</span>
            ${isLocked && pb.has_newer_materials ? '<span class="tag amber">有新拆解/反推料可合入升级</span>' : ''}
          </div>
          <p class="muted" style="margin:4px 0 0;font-size:12px">锁定后，凡立项此精准组合的新小说将 100% 稳定复用这套核心看点公式、四维基座与专属审稿质检尺，新书入库不会冲歪稳定模板。</p>
        </div>
        <div class="row wrap" style="gap:8px">
          ${isLocked && pb.has_newer_materials ? `<button type="button" class="secondary" id="pbRefreshBtn">✨ 合入新料升级为 v${(pb.version || 1) + 1}</button>` : ''}
          <button type="button" class="${isLocked ? 'secondary' : 'button'}" id="pbToggleLockBtn">${isLocked ? '🔓 解锁模板' : '🔒 锁定为专属写作模板'}</button>
        </div>
      </div>

      <div class="row wrap" style="gap:6px">
        ${slots.map(s => {
          const cntBits = Object.entries(s.counts || {}).map(([k, v]) => `${({methods:'法',techniques:'技',fingerprints:'纹',atlas:'图',attitudes:'态',expressions:'词',excerpts:'文'})[k] || k}${v}`).join('·');
          return `<span class="tag ${s.ready ? 'green' : ''}" title="${esc((s.items || []).map(x => x.title).join('；'))}">${esc(s.title)}${cntBits ? ` (${cntBits})` : ' (通用基线)'}</span>`;
        }).join('')}
      </div>

      <form id="comboPlaybookForm" class="stack" style="gap:10px">
        <div class="form-grid">
          <label class="field"><span>核心看点与情绪兑现公式（第 1 / 4 / 5 步对齐）</span>
            <textarea name="core_payoff_formula" rows="2" ${isLocked ? 'readonly' : ''}>${esc(dna.core_payoff_formula || '')}</textarea></label>
          <label class="field"><span>情绪波浪引擎（第 3 / 4 步节奏标尺）</span>
            <textarea name="emotion_engine" rows="2" ${isLocked ? 'readonly' : ''}>${esc(dna.emotion_engine || '')}</textarea></label>
        </div>
        <label class="field"><span>核心读者承诺</span>
          <input name="reader_promise" value="${esc(dna.reader_promise || '')}" ${isLocked ? 'readonly' : ''}></label>
        <div class="form-grid">
          <label class="field"><span>防跑偏红线（每行一条）</span>
            <textarea name="anti_drift_redlines" rows="4" ${isLocked ? 'readonly' : ''}>${esc((dna.anti_drift_redlines || []).join('\n'))}</textarea></label>
          <label class="field"><span>第 6 步专属审稿质检尺（每行一条）</span>
            <textarea name="qa_checks" rows="4" ${isLocked ? 'readonly' : ''}>${esc((qa.checks || []).join('\n'))}</textarea></label>
        </div>
        ${isLocked ? '<p class="muted" style="margin:0;font-size:12px">当前模板已锁定保护；如需微调配方文字，请先点击右上角「解锁模板」。</p>' : `<div class="row wrap" style="gap:8px">
          <button type="submit" class="secondary">保存配方草稿</button>
          <button type="button" class="button" id="pbSaveAndLockBtn">🔒 保存并锁定为专属模板</button>
        </div>`}
      </form>
    </section>`;

    const collectPayload = lockedFlag => {
      const form = $('#comboPlaybookForm', box);
      const fd = new FormData(form);
      const linesOf = k => String(fd.get(k) || '').split('\n').map(x => x.trim()).filter(Boolean);
      const redlines = linesOf('anti_drift_redlines');
      return {
        locked: lockedFlag,
        sync_materials: true,
        product_dna: {
          core_payoff_formula: String(fd.get('core_payoff_formula') || '').trim(),
          emotion_engine: String(fd.get('emotion_engine') || '').trim(),
          reader_promise: String(fd.get('reader_promise') || '').trim(),
          anti_drift_redlines: redlines,
        },
        qa_rubric: {
          checks: linesOf('qa_checks'),
          forbidden_drift: redlines,
        },
      };
    };

    $('#comboPlaybookForm', box)?.addEventListener('submit', e => {
      e.preventDefault();
      busy(e.target.querySelector('[type=submit]'), async () => {
        pb = await api.post(`/combos/${enc(comboId)}/playbook`, collectPayload(false));
        toast(`专属配方已保存（v${pb.version}）`);
        renderPlaybook();
      }).catch(fail);
    });
    $('#pbSaveAndLockBtn', box)?.addEventListener('click', e => busy(e.currentTarget, async () => {
      pb = await api.post(`/combos/${enc(comboId)}/playbook`, collectPayload(true));
      toast(`已锁定本组合专属写作模板（v${pb.version}）`);
      renderPlaybook();
    }).catch(fail));
    $('#pbToggleLockBtn', box)?.addEventListener('click', e => busy(e.currentTarget, async () => {
      pb = await api.post(`/combos/${enc(comboId)}/playbook`, {locked: !pb.locked, sync_materials: !pb.locked});
      toast(pb.locked ? `已锁定为专属写作模板（v${pb.version}）` : '已解锁模板，现在可自由编辑配方');
      renderPlaybook();
    }).catch(fail));
    $('#pbRefreshBtn', box)?.addEventListener('click', e => busy(e.currentTarget, async () => {
      pb = await api.post(`/combos/${enc(comboId)}/playbook/refresh`, {});
      toast(`已安全合入新拆解/反推资料并升级为锁定模板 v${pb.version}`);
      renderPlaybook();
    }).catch(fail));
  }

  renderPlaybook();
  $('#writeWithCombo').onclick = () => openWizard({prefill: detail});
}

async function legacyGenreDetail(ctx, data, genre, flat) {
  let tab = ctx.params.get('tab') === 'cast' ? 'cast' : 'definition';
  const knowledge = await api.get(`/kb/types/${enc(genre.id)}`, ctx.signal);
  if (!ctx.alive()) return;
  const headerSummary = [genre.parent_id ? flat.find(g => g.id === genre.parent_id)?.name || '' : '', '底层原子基础题材定义（精准写作参考请在「精准流派组合图鉴」查看）'].filter(Boolean).join(' · ');
  ctx.content.innerHTML = `<div class="page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">ATOMIC GENRE DEFINITION</div>
        <h1>${esc(genre.name)}</h1>
        <p class="page-description">${esc(headerSummary)}</p>
      </div>
      <button class="button" id="writeWithGenre">${icon('pen')} 以此题材配置组合开写</button>
    </div>
    <div class="tabs" id="atlasTabs"></div>
    <div id="atlasDetail"></div>
  </div>`;
  $('#writeWithGenre').onclick = () => openWizard({prefill: genre.id});

  async function paint() {
    const current = tab;
    $('#atlasTabs').innerHTML = [['definition', '基础题材定义'], ['cast', '人物阵容样例'], ['combinations', '参考融合说明']].map(([key, label]) => `<button data-atlas-tab="${key}" class="${tab === key ? 'active' : ''}">${label}</button>`).join('');
    $$('[data-atlas-tab]').forEach(b => b.onclick = () => { tab = b.dataset.atlasTab; paint().catch(fail); });
    const body = $('#atlasDetail');
    if (tab === 'definition') {
      body.innerHTML = `<div class="row spread" style="margin-bottom:20px"><span class="muted">知识库版本 ${esc(knowledge.version)}</span><a class="secondary" href="#/kb/types?type=${enc(genre.id)}">编辑定义</a></div>` +
        (knowledge.definition ? `<p>${esc(knowledge.definition)}</p>` : '<p class="muted">暂无定义。</p>') +
        Object.entries({includes: '涵盖范围', excludes: '排除范围', features: '类型特征', examples: '典型元素', counterexamples: '反例'})
          .filter(([key]) => knowledge[key]?.length)
          .map(([key, label]) => `<section class="card"><h3>${esc(label)}</h3><ul>${knowledge[key].map(value => `<li>${esc(value)}</li>`).join('')}</ul></section>`).join('');
    } else if (tab === 'cast') {
      body.innerHTML = loading();
      const samples = await readCastSamples([genre.id], ctx.signal);
      if (!ctx.alive() || tab !== current) return;
      body.innerHTML = castSamplesHtml(samples);
    } else {
      const combos = data.combinations.filter(c => c.types.includes(genre.id));
      body.innerHTML = combos.length ? combos.map(c => `<div class="card" style="margin-bottom:16px"><h3>${esc(c.name)}</h3><p class="muted" style="margin:12px 0">${esc(c.description || '组合说明待补充')}</p><span class="tag">${esc(c.status)}</span></div>`).join('') : empty('请前往「精准流派组合图鉴」按五层筛选查看专属组合方案', '', '<a class="secondary" href="#/atlas">打开精准组合图鉴</a>', 'layers');
    }
  }
  await paint();
}
