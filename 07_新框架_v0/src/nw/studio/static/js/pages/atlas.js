import {api, enc, query} from '../api.js';
import {$, $$, esc, icon, empty, safeColor, number, loading, fail} from '../ui.js';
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
    api.get('/combos?channel=male', ctx.signal).catch(() => ({combos: []})),
    api.get('/combos?channel=female', ctx.signal).catch(() => ({combos: []})),
  ]);
  if (!ctx.alive()) return;
  const genres = data.genres || [];
  const flat = genres.flatMap(g => [g, ...(g.children || [])]);
  ctx.state.genres = genres;

  const maleCombos = maleCombosRes.combos || [];
  const femaleCombos = femaleCombosRes.combos || [];

  ctx.sidebar(
    '类型图鉴',
    [['atlas', '精准流派组合图鉴', 'atlas'], ['kb/combos', '精准组合方案库', 'layers'], ['kb/types', '底层原子类型知识', 'brain']],
    `<strong>男频 ${maleCombos.length} 套 · 女频 ${femaleCombos.length} 套精准方案</strong><br>严格按「频道 › 最多 3 层原子题材 › 流派组合」隔离绑定，无对应精准参考绝不借用。`,
  );

  const genre = flat.find(g => g.id === ctx.id);
  if (ctx.id && genre) {
    await legacyGenreDetail(ctx, data, genre, flat);
    return;
  }

  let activeCh = ctx.params.get('channel') === 'female' ? 'female' : 'male';
  let activeView = ctx.params.get('view') === 'legacy' ? 'legacy' : 'combos';

  ctx.content.innerHTML = `<div class="page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">THE ATLAS OF PRECISE COMBOS</div>
        <h1>精准流派组合图鉴</h1>
        <p class="page-description">男频与女频独立分区；按主类型、最多两层子类型与完整流派组合精准沉淀专属写法方案。</p>
      </div>
      <div class="segmented" id="atlasChannelBar">
        <button type="button" data-atlas-ch="male" class="${activeCh === 'male' ? 'active' : ''}">♂ 男频（${maleCombos.length}）</button>
        <button type="button" data-atlas-ch="female" class="${activeCh === 'female' ? 'active' : ''}">♀ 女频（${femaleCombos.length}）</button>
      </div>
    </div>

    <div class="tabs" id="atlasModeTabs">
      <button type="button" data-atlas-view="combos" class="${activeView === 'combos' ? 'active' : ''}">已沉淀精准组合方案</button>
      <button type="button" data-atlas-view="explore" class="${activeView === 'explore' ? 'active' : ''}">五层联动探索任意组合</button>
      <button type="button" data-atlas-view="legacy" class="${activeView === 'legacy' ? 'active' : ''}">底层原子题材目录</button>
    </div>

    <div id="atlasMainBody"></div>
  </div>`;

  async function paintBody() {
    const body = $('#atlasMainBody');
    const combos = activeCh === 'female' ? femaleCombos : maleCombos;
    if (activeView === 'combos') {
      if (!combos.length) {
        body.innerHTML = empty(
          `当前${activeCh === 'female' ? '女频' : '男频'}尚无已沉淀精准组合`,
          '导入对应频道的参考小说并在拆解库/反推库设定精准五层组合后，其专属方法、4D 技法与反推卡片会隔离呈现于此。',
          '<a class="secondary" href="#/staging">前往拆解库</a>',
          'atlas',
        );
        return;
      }
      body.innerHTML = `<div class="atlas-grid">${combos.map(c => {
        const accent = c.channel === 'female' ? '#e066a6' : '#4f7cff';
        const shortLabel = c.label.replace(/^男频 › |^女频 › /, '');
        return `<article class="atlas-card" style="--genre-color:${accent};display:flex;flex-direction:column;gap:10px">
          <div class="row spread wrap">
            <span class="tag ${c.channel === 'female' ? 'female' : 'male'}">${esc(c.channel_name)}</span>
            <span class="tag ${c.has_assets ? 'green' : ''}">${c.has_assets ? `专属 ${c.total_assets} 项` : '0 本参考'}</span>
          </div>
          <a href="#/atlas/${enc(c.id)}" style="display:block">
            <h3 style="font-size:15px;line-height:1.45">${esc(shortLabel)}</h3>
          </a>
          <div class="row wrap" style="gap:5px">${comboAssetCountsHtml(c.counts) || '<span class="muted" style="font-size:11px">暂无专属参考资产</span>'}</div>
          <div class="row spread wrap" style="margin-top:auto;padding-top:6px">
            <a class="text-link" href="#/atlas/${enc(c.id)}">查看全部专属资料 →</a>
            <button type="button" class="secondary" style="padding:4px 10px;font-size:11px" data-atlas-write="${esc(c.id)}">${icon('pen')} 开写</button>
          </div>
        </article>`;
      }).join('')}</div>`;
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
  const detail = await api.get(`/combos/${enc(comboId)}`, ctx.signal);
  if (!ctx.alive()) return;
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
        <div class="eyebrow">EXACT COMBO BLUEPRINT · 零跨类借用</div>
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

    <div class="stack" style="gap:18px">
      ${comboAssetSummaryHtml(assets, {showItems: true})}
      ${(assets.books || []).length ? `<section class="card stack" style="gap:10px">
        <h3>本精准组合的来源参考作品（${assets.books.length} 本）</h3>
        ${assets.books.map(b => `<a class="todo-row" href="#/staging/${enc(b.id)}">${icon('book')}<span class="grow">《${esc(b.title)}》</span><span class="muted">${number(b.words || 0)} 字</span>${icon('chevron')}</a>`).join('')}
      </section>` : ''}
    </div>
  </div>`;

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
