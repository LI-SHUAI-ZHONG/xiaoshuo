import {api, enc} from '../api.js';
import {$, $$, esc, icon, modal, busy, toast} from '../ui.js';

const KIND_LABELS = {genre: '题材', setting: '世界背景', premise: '开局设定'};

export function comboBadgeHtml(target, {compact = false} = {}) {
  const cp = target?.combo_profile || (target?.channel && target?.label ? target : null);
  if (!cp || !cp.label) {
    return `<span class="tag" style="font-size:${compact ? '10px' : '11px'}">未定流派组合</span>`;
  }
  const chCls = cp.channel === 'female' ? 'female' : 'male';
  const text = compact ? cp.label.replace(/^男频 › |^女频 › /, '') : cp.label;
  return `<span class="tag ${chCls}" style="font-size:${compact ? '10px' : '11px'}" title="${esc(cp.label)}">${compact ? (cp.channel === 'female' ? '女频·' : '男频·') : ''}${esc(text)}</span>`;
}

export function comboAssetCountsHtml(counts = {}) {
  const pills = [
    counts.books ? `<span class="tag green">参考书 ${counts.books} 本</span>` : '',
    counts.methods ? `<span class="tag blue">核验方法 ${counts.methods} 条</span>` : '',
    counts.techniques ? `<span class="tag green">4D 实战技法 ${counts.techniques} 条</span>` : '',
    counts.atlas ? `<span class="tag blue">人物图鉴 ${counts.atlas} 条</span>` : '',
    counts.attitudes ? `<span class="tag blue">态度表达卡 ${counts.attitudes} 张</span>` : '',
    counts.expressions ? `<span class="tag green">灵动用词卡 ${counts.expressions} 条</span>` : '',
    counts.fingerprints ? `<span class="tag green">四维指纹 ${counts.fingerprints} 张</span>` : '',
    counts.excerpts ? `<span class="tag">三检实文 ${counts.excerpts} 段</span>` : '',
    counts.concepts ? `<span class="tag blue">概念提示 ${counts.concepts} 条</span>` : '',
  ].filter(Boolean);
  return pills.join('');
}

export function comboAssetSummaryHtml(assets, {showItems = false} = {}) {
  if (!assets) return '';
  const c = assets.counts || {};
  if (!assets.has_assets) {
    return `<div class="combo-asset-banner empty-strict">
      <div class="row spread wrap">
        <strong>本精准流派组合暂无专属参考资料（0 本参考书）</strong>
        <span class="tag amber">严格隔离 · 绝不借用</span>
      </div>
      <p class="muted" style="font-size:12px;margin:0">遵循「没有对应精准参考绝不使用」原则：使用此组合立项写作时，六步写作流程将<strong>零借用</strong>其他频道、父类型或相邻流派的拆解/反推资料，仅按内置六步通用底线独立创作。如需专属方案，可先到 <a class="text-link" href="#/staging" data-wizard-nav-link>拆解库</a> 或 <a class="text-link" href="#/reverse" data-wizard-nav-link>反推库</a> 导入对应精准组合的参考书。</p>
    </div>`;
  }
  const booksList = (assets.books || []).map(b => `《${esc(b.title)}》`).join('、');
  let detailHtml = '';
  if (showItems) {
    const blocks = [];
    if ((assets.methods || []).length) {
      blocks.push(`<div class="stack" style="gap:6px"><strong style="font-size:12px">已核验拆解方法（${assets.methods.length}）</strong><div class="rec-grid">${assets.methods.slice(0, 12).map(m => {
        const appTxt = Array.isArray(m.applicability) ? m.applicability.join('；') : (m.applicability || '');
        return `<a class="card" style="padding:10px 12px" href="#/kb/items?method=${enc(m.id)}&version=${m.version}"><div style="font-weight:600;font-size:13px">${esc(m.title)}</div><p class="muted" style="font-size:11px;margin-top:4px">${esc(appTxt)}</p></a>`;
      }).join('')}</div></div>`);
    }
    if ((assets.techniques || []).length) {
      blocks.push(`<div class="stack" style="gap:6px"><strong style="font-size:12px">专属 4D 实战技法卡（共 ${c.techniques || assets.techniques.length} 条 · 展示前 ${Math.min(12, assets.techniques.length)} 条）</strong><div class="rec-grid">${assets.techniques.slice(0, 12).map(t => `<div class="card" style="padding:10px 12px"><div class="row spread wrap"><strong style="font-size:12px">${esc(t.title)}</strong><span class="tag green" style="font-size:10px">${esc(t.dimension || t.source_kind || '技法')}</span></div><p class="muted" style="font-size:11px;margin-top:4px">${esc(t.pattern_text || '')}</p></div>`).join('')}</div></div>`);
    }
    if ((assets.atlas || []).length || (assets.attitudes || []).length || (assets.expressions || []).length) {
      blocks.push(`<div class="stack" style="gap:6px"><strong style="font-size:12px">专属反推与人物/用词专项卡（人物 ${c.atlas || 0} · 态度 ${c.attitudes || 0} · 用词 ${c.expressions || 0}）</strong><div class="rec-grid">
        ${(assets.atlas || []).slice(0, 8).map(a => `<div class="card" style="padding:10px 12px"><span class="tag blue" style="font-size:10px">人物原型</span><div style="font-weight:600;font-size:12px;margin-top:4px">${esc(a.title)}</div><p class="muted" style="font-size:11px;margin-top:3px">${esc(a.leverage_root || '')}</p></div>`).join('')}
        ${(assets.attitudes || []).slice(0, 8).map(a => `<div class="card" style="padding:10px 12px"><span class="tag blue" style="font-size:10px">态度表达</span><div style="font-weight:600;font-size:12px;margin-top:4px">${esc(a.name)}</div><p class="muted" style="font-size:11px;margin-top:3px">${esc(a.dialogue_channel || '')}</p></div>`).join('')}
        ${(assets.expressions || []).slice(0, 8).map(e => `<div class="card" style="padding:10px 12px"><span class="tag green" style="font-size:10px">灵动用词</span><div style="font-weight:600;font-size:12px;margin-top:4px">${esc(e.title)}</div><p class="muted" style="font-size:11px;margin-top:3px">${esc(e.after_craft || '')}</p></div>`).join('')}
      </div></div>`);
    }
    if ((assets.excerpts || []).length) {
      blocks.push(`<div class="stack" style="gap:6px"><strong style="font-size:12px">专属三检实文范例（共 ${c.excerpts || assets.excerpts.length} 段 · 展示前 ${Math.min(6, assets.excerpts.length)} 段）</strong><div class="stack" style="gap:6px">${assets.excerpts.slice(0, 6).map(ex => `<div class="card" style="padding:10px 12px"><div class="row spread wrap"><span class="tag" style="font-size:10px">${esc(ex.scene_function || '实文')}</span><span class="muted" style="font-size:11px">${esc(ex.learn_what || '')}</span></div><p class="muted" style="font-size:12px;margin-top:4px">${esc(ex.preview || '')}</p></div>`).join('')}</div></div>`);
    }
    const ck = assets.concept_knowledge || {};
    if (ck.has_concepts) {
      const ckGroups = [
        ['item_mechanics', '道具/器物/资源机制'],
        ['power_factions', '能力体系与势力架构'],
        ['role_archetypes', '角色功能原型'],
        ['anti_drift_cues', '防跑偏提示词'],
        ['public_canon_reusables', '公域可用设定'],
      ].filter(([k]) => (ck[k] || []).length);
      blocks.push(`<div class="stack" style="gap:6px"><strong style="font-size:12px">本组合专属模糊概念提示词（共 ${c.concepts || 0} 条 · 写作时自动防跑偏）</strong><div class="rec-grid">${ckGroups.map(([k, lbl]) => `<div class="card" style="padding:10px 12px"><span class="tag blue" style="font-size:10px">${esc(lbl)}</span><ul class="muted" style="margin:6px 0 0 16px;font-size:11px">${(ck[k] || []).slice(0, 5).map(v => `<li>${esc(v)}</li>`).join('')}</ul></div>`).join('')}</div></div>`);
    }
    detailHtml = blocks.join('');
  } else {
    const previewItems = [
      ...(assets.methods || []).slice(0, 3).map(m => `[核验方法] ${m.title}`),
      ...(assets.techniques || []).slice(0, 3).map(t => `[4D技法] ${t.title}`),
      ...(assets.atlas || []).slice(0, 2).map(a => `[人物原型] ${a.title}`),
      ...(assets.attitudes || []).slice(0, 2).map(a => `[态度表达] ${a.name}`),
      ...(assets.expressions || []).slice(0, 2).map(e => `[灵动用词] ${e.title}`),
    ];
    if (previewItems.length) {
      detailHtml = `<ul class="muted" style="margin:2px 0 0 18px;font-size:12px">${previewItems.slice(0, 6).map(s => `<li>${esc(s)}</li>`).join('')}</ul>`;
    }
  }
  return `<div class="combo-asset-banner populated">
    <div class="row spread wrap">
      <strong>已命中本组合专属参考资料${booksList ? `（来源：${booksList}）` : ''}</strong>
      <span class="tag green">精准隔离 · 共 ${assets.total_assets} 项</span>
    </div>
    <div class="row wrap" style="gap:6px">${comboAssetCountsHtml(c)}</div>
    ${detailHtml}
  </div>`;
}

/**
 * Mount the interactive 5-Layer Cascading Combo Picker into `container`.
 * Layers:
 *   0. Channel hard isolation (`male` 男频 | `female` 女频)
 *   1. Main Type (pure atomic type)
 *   2. Sub-type 1 (cascading mutual exclusion)
 *   3. Sub-type 2 (optional, pure atomic 3-layer stacking)
 *   4. Curated Multi-Trope Combos + Free Multi-Trope Selection (2~3 tropes recommended)
 */
export async function mountComboPicker(container, {
  initial = null,
  onChange = null,
  showAssetBanner = true,
  showPopulatedQuickBar = true,
  showAssetItems = false,
  compact = false,
} = {}) {
  const state = {
    channel: initial?.channel === 'female' ? 'female' : 'male',
    main_type: initial?.main_type || '',
    sub_types: Array.isArray(initial?.sub_types) ? [...initial.sub_types].slice(0, 2) : [],
    tropes: Array.isArray(initial?.tropes) ? [...initial.tropes].slice(0, 4) : [],
  };
  let lastResult = null;
  let populatedCombos = [];
  let seq = 0;

  async function loadPopulated() {
    if (!showPopulatedQuickBar) return;
    try {
      const res = await api.get(`/combos?channel=${enc(state.channel)}`);
      populatedCombos = (res.combos || []).filter(c => c.has_assets);
    } catch {
      populatedCombos = [];
    }
  }

  async function refresh(emit = true) {
    const mySeq = ++seq;
    const res = await api.post('/combos/filter', {
      channel: state.channel,
      main_type: state.main_type,
      sub_types: state.sub_types,
      tropes: state.tropes,
    });
    if (mySeq !== seq) return;
    state.channel = res.channel;
    state.main_type = res.main_type || '';
    state.sub_types = res.sub_types || [];
    state.tropes = res.tropes || [];
    lastResult = res;
    paint();
    if (emit && typeof onChange === 'function') {
      onChange({
        ...state,
        combo_profile: res.combo_profile || null,
        assets: res.assets || null,
      });
    }
  }

  function paint() {
    const res = lastResult;
    if (!res) return;
    const isFemale = state.channel === 'female';
    const chCls = isFemale ? 'female' : 'male';
    const sub1 = state.sub_types[0] || '';
    const sub2 = state.sub_types[1] || '';
    const tropesSet = new Set(state.tropes);

    const quickHtml = showPopulatedQuickBar && populatedCombos.length ? `
      <div class="combo-quick-bar">
        <span class="muted" style="font-size:12px">本频道已有专属资料的精准组合：</span>
        ${populatedCombos.map(c => {
          const active = res.combo_profile?.id === c.id;
          return `<button type="button" class="combo-quick-chip ${active ? 'active' : ''}" data-quick-combo="${esc(c.id)}">
            <span>${esc(c.label.replace(/^男频 › |^女频 › /, ''))}</span>
            <span class="tag green" style="font-size:10px;padding:1px 5px">${c.total_assets} 项</span>
          </button>`;
        }).join('')}
      </div>` : '';

    // Group eligible tropes by `group`
    const tropeGroups = new Map();
    for (const tr of (res.eligible_tropes || [])) {
      if (!tropeGroups.has(tr.group)) tropeGroups.set(tr.group, []);
      tropeGroups.get(tr.group).push(tr);
    }

    const coordHtml = res.combo_profile
      ? `<div class="combo-coord-bar ready ${chCls}">
           <div>
             <div class="muted" style="font-size:11px">当前精准五层组合坐标（顺序无关 · 唯一隔离方案）</div>
             <strong style="font-size:14px">${esc(res.combo_profile.label)}</strong>
           </div>
           <span class="tag ${chCls}">${esc(res.combo_profile.id)}</span>
         </div>`
      : `<div class="combo-coord-bar">
           <span class="muted" style="font-size:12px">请依次选择：<strong>${isFemale ? '女频' : '男频'}</strong> → <strong>主类型</strong> → （可选 1~2 层子类型）→ <strong>流派组合（推荐 2~3 项）</strong></span>
         </div>`;

    container.innerHTML = `<div class="combo-picker">
      <div class="combo-channel-bar" role="group" aria-label="频道硬隔离选择">
        <button type="button" class="combo-channel-btn male ${!isFemale ? 'active' : ''}" data-cp-channel="male" aria-pressed="${!isFemale}">
          <strong>♂ 男频创作频道 ${!isFemale ? '<span class="tag male" style="font-size:10px">当前</span>' : ''}</strong>
          <small>独立体系 · 事业晋升、战力突破、势力争霸、逻辑博弈（与女频资料零串味）</small>
        </button>
        <button type="button" class="combo-channel-btn female ${isFemale ? 'active' : ''}" data-cp-channel="female" aria-pressed="${isFemale}">
          <strong>♀ 女频创作频道 ${isFemale ? '<span class="tag female" style="font-size:10px">当前</span>' : ''}</strong>
          <small>独立体系 · 情感拉扯、大女主成长、万人迷、宅斗权谋（与男频资料零串味）</small>
        </button>
      </div>

      ${quickHtml}

      <section class="combo-layer">
        <div class="combo-layer-head">
          <span class="combo-layer-title"><span class="combo-layer-step">1</span>选择主类型（纯原子题材 · 绝不造混合假词）</span>
          <span class="muted" style="font-size:11px">选中后自动屏蔽所有互斥子类型与流派</span>
        </div>
        <div class="combo-pill-grid">
          ${(res.main_types || []).map(t => `<button type="button" class="combo-pill ${chCls} ${state.main_type === t.id ? 'active' : ''}" data-cp-main="${esc(t.id)}">${esc(t.name)}${t.kind === 'premise' ? '<span class="combo-pill-kind">开局</span>' : ''}</button>`).join('')}
        </div>
      </section>

      ${state.main_type ? `
      <section class="combo-layer">
        <div class="combo-layer-head">
          <span class="combo-layer-title"><span class="combo-layer-step">2</span>叠加子类型 1（可选 · 已自动过滤冲突题材）</span>
          ${sub1 ? `<button type="button" class="ghost" style="padding:2px 8px;font-size:11px" data-cp-clear-sub1>清除子类型</button>` : '<span class="muted" style="font-size:11px">例如：玄幻+异世大陆、言情+都市、穿越+古代</span>'}
        </div>
        <div class="combo-pill-grid">
          ${(res.sub_types_1 || []).map(t => `<button type="button" class="combo-pill ${chCls} ${sub1 === t.id ? 'active' : ''}" data-cp-sub1="${esc(t.id)}">${esc(t.name)}<span class="combo-pill-kind">${esc(KIND_LABELS[t.kind] || '')}</span></button>`).join('') || '<span class="muted" style="font-size:12px">当前无更多兼容子类型</span>'}
        </div>
      </section>` : ''}

      ${state.main_type && sub1 ? `
      <section class="combo-layer">
        <div class="combo-layer-head">
          <span class="combo-layer-title"><span class="combo-layer-step">3</span>叠加子类型 2（可选 · 最多三层题材自由叠加）</span>
          ${sub2 ? `<button type="button" class="ghost" style="padding:2px 8px;font-size:11px" data-cp-clear-sub2>清除第 3 层</button>` : '<span class="muted" style="font-size:11px">例如：言情+都市+奇幻、穿越+古代+战争</span>'}
        </div>
        <div class="combo-pill-grid">
          ${(res.sub_types_2 || []).map(t => `<button type="button" class="combo-pill ${chCls} ${sub2 === t.id ? 'active' : ''}" data-cp-sub2="${esc(t.id)}">${esc(t.name)}<span class="combo-pill-kind">${esc(KIND_LABELS[t.kind] || '')}</span></button>`).join('') || '<span class="muted" style="font-size:12px">已达最佳兼容组合</span>'}
        </div>
      </section>` : ''}

      ${state.main_type ? `
      <section class="combo-layer">
        <div class="combo-layer-head">
          <span class="combo-layer-title"><span class="combo-layer-step">4</span>选择精准流派组合（已隐藏不适用流派 · 推荐 2~3 项构成完整方案）</span>
          ${state.tropes.length ? `<button type="button" class="ghost" style="padding:2px 8px;font-size:11px" data-cp-clear-tropes>清空流派 (${state.tropes.length})</button>` : ''}
        </div>
        ${(res.recommended_combos || []).length ? `
          <div class="muted" style="font-size:11px">一键选择精选流派组合：</div>
          <div class="combo-preset-grid">
            ${res.recommended_combos.map(rc => {
              const rcKey = [...rc.tropes].sort().join(',');
              const curKey = [...state.tropes].sort().join(',');
              const isAct = rcKey === curKey && state.tropes.length > 0;
              return `<button type="button" class="combo-preset-card ${chCls} ${isAct ? 'active' : ''}" data-cp-preset="${esc(rc.tropes.join(','))}">
                <div class="combo-preset-title">
                  <span>${esc(rc.title)}</span>
                  ${rc.has_assets ? `<span class="tag green" style="font-size:10px;padding:1px 6px">专属 ${rc.total_assets} 项</span>` : '<span class="tag" style="font-size:10px;padding:1px 5px">0 本参考</span>'}
                </div>
                <div class="combo-preset-desc">${esc(rc.desc)}</div>
              </button>`;
            }).join('')}
          </div>` : ''}
        <div class="muted" style="font-size:11px;margin-top:4px">或自由勾选 1~4 个固定流派自定义组合（已选 ${state.tropes.length}/4 · 悬停查看主角处境/主线定义）：</div>
        <div class="stack" style="gap:8px">
          ${[...tropeGroups.entries()].map(([grp, list]) => `<div class="row wrap" style="gap:6px;align-items:center">
            <span class="muted" style="font-size:11px;min-width:68px">${esc(grp)}</span>
            <div class="combo-pill-grid" style="flex:1">
              ${list.map(tr => `<button type="button" class="combo-pill ${chCls} ${tropesSet.has(tr.id) ? 'active' : ''}" data-cp-trope="${esc(tr.id)}" title="${esc(tr.desc || tr.name)}">${esc(tr.name)}</button>`).join('')}
            </div>
          </div>`).join('')}
        </div>
        ${state.tropes.length ? `<div class="notice" style="margin:2px 0 0;padding:8px 12px;font-size:11px"><strong>已选固定流派判定标准：</strong>${state.tropes.map(tid => {
          const info = (res.eligible_tropes || []).find(x => x.id === tid);
          return info ? `<span><b>${esc(info.name)}</b>（${esc(info.desc || '')}）</span>` : '';
        }).filter(Boolean).join('；')}</div>` : ''}
      </section>` : ''}

      ${coordHtml}
      ${showAssetBanner && res.assets ? comboAssetSummaryHtml(res.assets, {showItems: showAssetItems}) : ''}
    </div>`;

    // Bind events
    $$('[data-cp-channel]', container).forEach(btn => {
      btn.onclick = async () => {
        const nextCh = btn.dataset.cpChannel;
        if (nextCh === state.channel) return;
        state.channel = nextCh;
        state.main_type = '';
        state.sub_types = [];
        state.tropes = [];
        await loadPopulated();
        await refresh(true);
      };
    });

    $$('[data-quick-combo]', container).forEach(btn => {
      btn.onclick = async () => {
        const picked = populatedCombos.find(c => c.id === btn.dataset.quickCombo);
        if (!picked) return;
        state.channel = picked.channel;
        state.main_type = picked.main_type;
        state.sub_types = [...(picked.sub_types || [])];
        state.tropes = [...(picked.tropes || [])];
        await refresh(true);
      };
    });

    $$('[data-cp-main]', container).forEach(btn => {
      btn.onclick = async () => {
        const id = btn.dataset.cpMain;
        if (state.main_type === id) return;
        state.main_type = id;
        state.sub_types = [];
        state.tropes = [];
        await refresh(true);
      };
    });

    $$('[data-cp-sub1]', container).forEach(btn => {
      btn.onclick = async () => {
        const id = btn.dataset.cpSub1;
        state.sub_types = state.sub_types[0] === id ? [] : [id];
        await refresh(true);
      };
    });
    $('[data-cp-clear-sub1]', container)?.addEventListener('click', () => {
      state.sub_types = [];
      refresh(true);
    });

    $$('[data-cp-sub2]', container).forEach(btn => {
      btn.onclick = async () => {
        const id = btn.dataset.cpSub2;
        if (!state.sub_types[0]) return;
        state.sub_types = state.sub_types[1] === id ? [state.sub_types[0]] : [state.sub_types[0], id];
        await refresh(true);
      };
    });
    $('[data-cp-clear-sub2]', container)?.addEventListener('click', () => {
      if (state.sub_types[0]) state.sub_types = [state.sub_types[0]];
      refresh(true);
    });

    $$('[data-cp-preset]', container).forEach(btn => {
      btn.onclick = async () => {
        state.tropes = btn.dataset.cpPreset.split(',').filter(Boolean);
        await refresh(true);
      };
    });

    $$('[data-cp-trope]', container).forEach(btn => {
      btn.onclick = async () => {
        const tid = btn.dataset.cpTrope;
        if (state.tropes.includes(tid)) {
          state.tropes = state.tropes.filter(x => x !== tid);
        } else {
          if (state.tropes.length >= 4) {
            toast('流派组合最多选 4 项（推荐 2~3 项）', true);
            return;
          }
          state.tropes = [...state.tropes, tid];
        }
        await refresh(true);
      };
    });
    $('[data-cp-clear-tropes]', container)?.addEventListener('click', () => {
      state.tropes = [];
      refresh(true);
    });
  }

  await loadPopulated();
  await refresh(true);

  return {
    getState: () => ({
      ...state,
      combo_profile: lastResult?.combo_profile || null,
      assets: lastResult?.assets || null,
    }),
    setState: async next => {
      const chChanged = next.channel && next.channel !== state.channel;
      if (next.channel) state.channel = next.channel;
      if (next.main_type !== undefined) state.main_type = next.main_type;
      if (next.sub_types !== undefined) state.sub_types = [...next.sub_types];
      if (next.tropes !== undefined) state.tropes = [...next.tropes];
      if (chChanged) await loadPopulated();
      await refresh(true);
    },
  };
}

/**
 * Open a modal to bind a reference book (from Staging or Reverse Hub) to an exact 5-layer combo.
 */
export async function openBookComboModal(book, onSaved) {
  const bookId = book.book_id || book.id;
  const bookTitle = book.title || bookId;
  const dlg = modal(
    `设定精准频道与流派组合 · 《${bookTitle}》`,
    `<div class="stack" style="gap:10px">
      <div class="notice" style="margin:0;font-size:12px">
        本书拆解出的全部方法、4D 技法、指纹、三检实文与反推专项卡都将<strong>严格绑定</strong>到此五层精准组合下，绝不串味污染其他频道或流派。
      </div>
      <div id="bookComboDetectSlot"></div>
      <div id="bookComboPickerMount"></div>
    </div>`,
    `<button class="secondary" data-close-modal>取消</button><button class="button" id="btnSaveBookCombo" disabled>${icon('check')} 保存精准组合并迁移本书资料</button>`,
    true,
  );
  const mountEl = $('#bookComboPickerMount', dlg);
  const detectEl = $('#bookComboDetectSlot', dlg);
  const saveBtn = $('#btnSaveBookCombo', dlg);
  let currentCombo = null;

  const picker = await mountComboPicker(mountEl, {
    initial: book.combo_profile || null,
    showAssetBanner: true,
    showPopulatedQuickBar: true,
    onChange: st => {
      currentCombo = st.combo_profile ? {
        channel: st.channel,
        main_type: st.main_type,
        sub_types: st.sub_types,
        tropes: st.tropes,
      } : null;
      saveBtn.disabled = !currentCombo;
    },
  });

  // Load 0-Token fixed-trope auto-detection suggestion so decomposition classification is transparent & fast
  api.get(`/staging/${enc(bookId)}/detect-combo`).then(det => {
    if (!dlg.open || !det?.combo_profile) return;
    const confLabel = det.confidence === 'high' ? '高置信命中' : (det.confidence === 'medium' ? '中置信参考' : '弱特征推测');
    const typeHits = Object.entries(det.evidence?.type_hits || {}).map(([k, v]) => `${k}(${(v || []).slice(0, 3).join('/')})`).join('、');
    const tropeHits = Object.entries(det.evidence?.trope_hits || {}).map(([k, v]) => `${k}(${(v || []).slice(0, 3).join('/')})`).join('、');
    detectEl.innerHTML = `<div class="card" style="padding:10px 14px;border:1px solid var(--accent)">
      <div class="row spread wrap" style="gap:8px">
        <div>
          <span class="tag blue" style="font-size:10px">拆解智能识别 · ${esc(confLabel)}</span>
          <strong style="margin-left:6px;font-size:13px">${esc(det.combo_profile.label)}</strong>
        </div>
        <button type="button" class="secondary" style="padding:4px 10px;font-size:11px" id="btnApplyDetectedCombo">一键采纳识别结果</button>
      </div>
      ${(typeHits || tropeHits) ? `<p class="muted" style="font-size:11px;margin:6px 0 0">${typeHits ? `题材特征：${esc(typeHits)}` : ''}${typeHits && tropeHits ? ' ｜ ' : ''}${tropeHits ? `流派特征：${esc(tropeHits)}` : ''}</p>` : ''}
    </div>`;
    $('#btnApplyDetectedCombo', detectEl)?.addEventListener('click', () => {
      picker.setState({
        channel: det.channel,
        main_type: det.main_type,
        sub_types: det.sub_types || [],
        tropes: det.tropes || [],
      });
    });
  }).catch(() => {});

  saveBtn.onclick = e => busy(e.currentTarget, async () => {
    if (!currentCombo) throw new Error('请先完整选择频道、主类型与至少 1 个流派');
    const res = await api.post(`/staging/${enc(bookId)}/combo`, currentCombo);
    dlg.close();
    toast(`《${bookTitle}》已精准绑定至：${res.combo_profile.label}`);
    if (typeof onSaved === 'function') await onSaved(res);
  });
}
