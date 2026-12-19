import {api, query, enc} from '../api.js';
import {$, $$, esc, icon, modal, drawer, loading, fail, toast, busy, readable} from '../ui.js';
import {STEPS, stepsBar, FlatOptionSection, autoCapabilitiesHtml, selectionLimit, slotName} from '../components/WizardStep.js';
import {lengthFields, lengthSummary, readLengthFields, readTierRecommendation} from '../components/LengthPlan.js';
import {renderCraftSpecPreview, renderVoiceSpecPreview} from '../components/CraftTools.js';
import {showProjectCardSaved} from '../components/ProjectCardSaved.js';
import {mountComboPicker} from '../components/ComboPicker.js';

const LEGACY_TO_ATOMIC = {
  GENRE_XUANHUAN: {channel: 'male', main_type: 'AT_XUANHUAN'},
  GENRE_XIANXIA: {channel: 'male', main_type: 'AT_XIANXIA'},
  GENRE_QIHUAN: {channel: 'male', main_type: 'AT_QIHUAN'},
  GENRE_WUXIA: {channel: 'male', main_type: 'AT_WUXIA'},
  GENRE_DUSHI: {channel: 'male', main_type: 'AT_DUSHI'},
  GENRE_YANQING: {channel: 'female', main_type: 'AT_YANQING'},
  GENRE_GUDAI_YANQING: {channel: 'female', main_type: 'AT_YANQING', sub_types: ['AT_GUDAI']},
  GENRE_XIANDAI_YANQING: {channel: 'female', main_type: 'AT_YANQING', sub_types: ['AT_DUSHI']},
  GENRE_LISHI: {channel: 'male', main_type: 'AT_LISHI'},
  GENRE_JUNSHI: {channel: 'male', main_type: 'AT_JUNSHI'},
  GENRE_KEHUAN: {channel: 'male', main_type: 'AT_KEHUAN'},
  GENRE_MOSHI: {channel: 'male', main_type: 'AT_MOSHI'},
  GENRE_SAIBO: {channel: 'male', main_type: 'AT_SAIBO'},
  GENRE_XUANYI: {channel: 'male', main_type: 'AT_XUANYI'},
  GENRE_TUILI: {channel: 'male', main_type: 'AT_TUILI'},
  GENRE_LINGYI: {channel: 'male', main_type: 'AT_LINGYI'},
  GENRE_KONGBU: {channel: 'male', main_type: 'AT_KONGBU'},
  GENRE_YOUXI: {channel: 'male', main_type: 'AT_YOUXI'},
  GENRE_DIANJING: {channel: 'male', main_type: 'AT_DIANJING'},
  GENRE_TIYU: {channel: 'male', main_type: 'AT_TIYU'},
  GENRE_QINGCHUN: {channel: 'female', main_type: 'AT_XIAOYUAN'},
  GENRE_XIANSHI: {channel: 'female', main_type: 'AT_NIANDAI'},
  GENRE_ZHIYE: {channel: 'female', main_type: 'AT_ZHICHANG'},
  GENRE_ERCIYUAN: {channel: 'male', main_type: 'AT_ERCIYUAN'},
  GENRE_TONGREN: {channel: 'male', main_type: 'AT_TONGREN'},
  GENRE_ZHUTIAN: {channel: 'male', main_type: 'AT_ZHUTIAN'},
  GENRE_GONGTING: {channel: 'female', main_type: 'AT_YANQING', sub_types: ['AT_GONGTING']},
};

const PLATFORM_CHANNELS = [
  {id: 'fanqie', titleKey: 'fanqie', name: '番茄小说', badge: '默认 · 星月通用版', desc: '全题材兼容：读者视角强抓核、随题材自由变化的张弛呼吸、主角主动扛事与动作态度立人'},
  {id: 'qidian', titleKey: 'qidian', name: '起点中文网', badge: '大世界强主线', desc: '大世界观纵深、蓄势厚积、阶梯严谨、长中短线伏笔并行'},
  {id: 'jinjiang', titleKey: 'jjwxc', name: '晋江文学城', badge: '强人设细腻情感', desc: '人设动作态度反差、细腻情绪拉扯、关系演变与成长弧光'},
  {id: 'qimao', titleKey: 'qimao', name: '七猫小说', badge: '强脑洞高反转', desc: '一眼抓人强脑洞、高密度悬念反转、明快起势与大众可读性'},
];

const fields = {tone:'tone_ids', style:'style_ids', narration:'narration_ids', world:'world_ids',
  character:'character_ids', structure:'structure_ids', hook:'mechanism_ids'};
let session = 0;

function chooseMode(prefill) {
  modal('新建小说', `<div class="stack">
    <p class="muted">两个入口均使用六步写作流程。先选题材，也可以指定篇幅、视角和文风。</p>
    <div class="option-grid">
      <article class="card"><h3>手动配置创作偏好</h3><p class="muted">选择题材与篇幅，按需指定结构、视角与文风，再提交故事构想。</p></article>
      <article class="card"><h3>AI 自动开写</h3><p class="muted">选定题材，可选填篇幅和灵感。核对项目卡后查看立项书，确认立项方向后进入全书设计。</p></article>
    </div>
  </div>`, `
    <button class="secondary" data-wizard-mode="manual">手动配置</button>
    <button class="button" data-wizard-mode="auto">AI 自动开写</button>`);
  $$('#modalFooter [data-wizard-mode]').forEach(button => {
    button.onclick = () => openWizard({mode:button.dataset.wizardMode, prefill});
  });
}

export async function openWizard({mode, prefill} = {}) {
  const token = ++session;
  if (!mode) { chooseMode(prefill); return; }
  const auto = mode === 'auto';
  const dialog = modal(auto ? '新建小说 · AI 自动' : '新建小说 · 配置创作偏好', loading(), '', true);
  const known = new Map();
  const chosen = {};
  let step = 0, revision = 0, selectedMain = '', selectedSub = '';
  let secondary = [], genres = [], combinations = [];
  let comboSpec = {channel: 'male', main_type: '', sub_types: [], tropes: []};
  let comboProfile = null, comboAssets = null, profileSyncSeq = 0;
  let title = '', idea = '', constraints = '', lengthPlan = {length_mode:'tiered'};
  let directionReview = true, submitting = false;
  let limits = {}, defaultBudget = {}, tierRecommendation = null;
  let setupProfile = null, stepBlueprint = null, wizardPrefs = null, titleWorkshopRes = null, titlePlatform = 'fanqie', platformChannel = 'fanqie';
  let selectedVoiceBase = '', voiceKnobs = null, selectedFingerprints = new Set(), voiceCustomNotes = '';
  const craftState = {world: null, cast: null, plot_pacing: null, voice: null};

  const alive = () => token === session && dialog.open;
  const currentStep = () => STEPS[step] || STEPS[0];
  const types = () => comboProfile?.legacy_type_ids?.length ? [...comboProfile.legacy_type_ids] : [selectedMain, selectedSub, ...secondary].filter(Boolean);
  const flatGenres = () => genres.flatMap(genre => [genre, ...genre.children]);
  const names = () => comboProfile?.label || types().map(id => flatGenres().find(genre => genre.id === id)?.name || id).join(' › ') || '待选择频道与流派组合';
  const selections = slot => chosen[slot] || [];
  const limitFor = slot => limits[slot] || 10;
  const canPick = (slot, key) => selections(slot).includes(key) || selections(slot).length < limitFor(slot);
  const repainted = () => paint().catch(fail);

  function rememberProfile(profile) {
    if (!profile?.sections) return;
    for (const list of Object.values(profile.sections)) {
      for (const item of list || []) known.set(item.key, item);
    }
    const csetup = profile.craft_specs_setup || {};
    for (const dom of ['world', 'cast', 'plot_pacing', 'voice']) {
      const ds = csetup[dom];
      if (!ds?.bases?.length) continue;
      const cur = craftState[dom];
      if (!cur || !ds.bases.some(b => b.id === cur.base_id)) {
        const recId = ds.recommended_base_id || ds.bases[0].id;
        const base = ds.bases.find(b => b.id === recId) || ds.bases[0];
        craftState[dom] = {
          base_id: base.id,
          knobs: JSON.parse(JSON.stringify(base.default_knobs || {})),
          fpIds: new Set((ds.available_fingerprints || []).slice(0, 2).map(f => f.id)),
          custom_notes: cur?.custom_notes || '',
        };
      } else {
        const allowed = new Set((ds.available_fingerprints || []).map(f => f.id));
        cur.fpIds = new Set([...cur.fpIds].filter(id => allowed.has(id)));
      }
    }
    const vs = profile.voice_setup;
    if (vs?.voice_bases?.length) {
      if (!selectedVoiceBase || !vs.voice_bases.some(b => b.id === selectedVoiceBase)) {
        selectedVoiceBase = vs.recommended_base_id || vs.voice_bases[0].id;
        const base = vs.voice_bases.find(b => b.id === selectedVoiceBase) || vs.voice_bases[0];
        voiceKnobs = JSON.parse(JSON.stringify(base.default_knobs || {}));
        selectedFingerprints = new Set((vs.available_fingerprints || []).slice(0, 2).map(f => f.id));
      } else if (!voiceKnobs) {
        const base = vs.voice_bases.find(b => b.id === selectedVoiceBase) || vs.voice_bases[0];
        voiceKnobs = JSON.parse(JSON.stringify(base.default_knobs || {}));
      }
      const allowedFpIds = new Set((vs.available_fingerprints || []).map(f => f.id));
      selectedFingerprints = new Set([...selectedFingerprints].filter(id => allowedFpIds.has(id)));
    }
  }

  function toggle(slot, key) {
    // Enforce mutual exclusion of single vs multi POV immediately in UI
    if (key === 'structure.NARRATIVE_STRUCTURE_SINGLE_POV' && selections('structure').includes('structure.NARRATIVE_STRUCTURE_MULTI_POV')) {
      chosen.structure = selections('structure').filter(x => x !== 'structure.NARRATIVE_STRUCTURE_MULTI_POV');
    } else if (key === 'structure.NARRATIVE_STRUCTURE_MULTI_POV' && selections('structure').includes('structure.NARRATIVE_STRUCTURE_SINGLE_POV')) {
      chosen.structure = selections('structure').filter(x => x !== 'structure.NARRATIVE_STRUCTURE_SINGLE_POV');
    }
    if (!canPick(slot, key)) { toast(`${slotName(slot)}最多选 ${limitFor(slot)} 项，请先取消一项。`, true); return; }
    const items = selections(slot);
    chosen[slot] = items.includes(key) ? items.filter(item => item !== key) : [...items, key];
  }

  function allPickedSummary() {
    const picked = Object.keys(fields).flatMap(slot => selections(slot).map(k => known.get(k)?.name || k));
    return picked.length ? picked.slice(0, 6).join('、') + (picked.length > 6 ? ` 等 ${picked.length} 项` : '') : names();
  }

  function footer(pending = false) {
    const stepMeta = currentStep();
    const isFirst = step === 0;
    const isLast = stepMeta.id === 'confirm';
    const hasCombo = Boolean(comboProfile && comboProfile.id);
    const disabled = pending || submitting || !hasCombo;
    const unavailable = disabled ? 'disabled' : '';
    $('#modalFooter').innerHTML = `<div class="wizard-selection">${isFirst ? '已定精准组合' : '已定创作配置'} <strong>${esc(isFirst ? names() : allPickedSummary())}</strong></div>
      ${step && !auto ? '<button class="secondary" id="wizardPrev">上一步</button>' : '<button class="secondary" data-close-modal>取消</button>'}
      ${!auto && !isFirst && !isLast ? '<button class="ghost" id="wizardSkip">跳过此步</button>' : ''}
      ${auto || isLast ? `<button class="button" id="wizardNext" ${unavailable}>保存项目卡 ${icon('arrow')}</button>`
        : `<button class="button" id="wizardNext" ${unavailable}>下一步：${STEPS[step + 1].name} ${icon('arrow')}</button>`}`;
    const move = delta => {
      if (submitting) return;
      if (stepMeta.id === 'genre' && delta > 0) {
        const invalid = $('#modalBody [data-length-field]:invalid,#modalBody [data-budget-field]:invalid');
        if (invalid) {
          const group = invalid.closest('details');
          if (group) group.open = true;
          invalid.reportValidity();
          return;
        }
      }
      capture();
      step = Math.max(0, Math.min(STEPS.length - 1, step + delta));
      repainted();
    };
    $('#wizardPrev')?.addEventListener('click', () => move(-1));
    $('#wizardSkip')?.addEventListener('click', () => move(1));
    $('#wizardNext').onclick = auto ? event => submitAuto(event.currentTarget)
      : isLast ? event => submitManual(event.currentTarget) : () => move(1);
  }

  function capture() {
    if ($('#wizardTitle')) title = $('#wizardTitle').value.trim();
    if ($('#wizardIdea')) idea = $('#wizardIdea').value.trim();
    if ($('#wizardConstraints')) constraints = $('#wizardConstraints').value.trim();
    if ($('#wizardDirectionReview')) directionReview = $('#wizardDirectionReview').checked;
    if ($('#modalBody [data-tier-mode]')) lengthPlan = readLengthFields($('#modalBody'));
    if ($('#wizardVoiceBase')) selectedVoiceBase = $('#wizardVoiceBase').value;
    if ($('#wizardKnob_register')) {
      voiceKnobs = {
        register: $('#wizardKnob_register')?.value || '',
        cadence: $('#wizardKnob_cadence')?.value || '',
        dialogue_mind: $('#wizardKnob_dialogue_mind')?.value || '',
        anti_drift_bans: $$('#modalBody [name=wizardAntiDriftBans]:checked').map(el => el.value),
      };
    }
    if ($$('#modalBody [name=wizardVoiceFp]').length) {
      selectedFingerprints = new Set($$('#modalBody [name=wizardVoiceFp]:checked').map(el => el.value));
    }
    if ($('#wizardVoiceNotes')) voiceCustomNotes = $('#wizardVoiceNotes').value.trim();
    for (const dom of ['world', 'cast', 'plot_pacing']) {
      const box = $(`#modalBody [data-wiz-spec-block="${dom}"]`);
      if (!box || !craftState[dom]) continue;
      const baseSel = box.querySelector('[data-wiz-spec-base]');
      if (baseSel) craftState[dom].base_id = baseSel.value;
      const ds = setupProfile?.craft_specs_setup?.[dom];
      const knobsMeta = ds?.knobs || {};
      const nextKnobs = {};
      for (const [k, meta] of Object.entries(knobsMeta)) {
        if (meta.multi) {
          nextKnobs[k] = [...box.querySelectorAll(`[data-wiz-spec-multi="${k}"]:checked`)].map(el => el.value);
        } else {
          const el = box.querySelector(`[data-wiz-spec-knob="${k}"]`);
          if (el) nextKnobs[k] = el.value;
        }
      }
      if (Object.keys(nextKnobs).length) craftState[dom].knobs = nextKnobs;
      const fpBoxes = box.querySelectorAll('[data-wiz-spec-fp]');
      if (fpBoxes.length) {
        craftState[dom].fpIds = new Set([...box.querySelectorAll('[data-wiz-spec-fp]:checked')].map(el => el.value));
      }
      const noteEl = box.querySelector('[data-wiz-spec-notes]');
      if (noteEl) craftState[dom].custom_notes = noteEl.value.trim();
    }
  }

  async function paint() {
    const current = ++revision;
    const stepMeta = currentStep();
    $('#modalTitle').textContent = auto ? '新建小说 · AI 自动开写' : `立项配置 · ${stepMeta.name}`;
    $('#modalBody').innerHTML = (auto ? '' : stepsBar(step)) + loading();
    $('#modalBody').scrollTop = 0;
    footer(true);
    try {
      const selectedTypes = types();
      const profileQuery = {
        types: selectedTypes,
        ...(comboProfile?.id ? {combo_id: comboProfile.id} : {}),
        ...(lengthPlan.target_words ? {target_words: lengthPlan.target_words} : {}),
      };
      const [profileData, tierData, auditData] = await Promise.all([
        selectedTypes.length ? api.get(`/wizard/setup-profile?${query(profileQuery)}`) : null,
        selectedTypes.length && (auto || stepMeta.id === 'genre') ? readTierRecommendation(selectedTypes).catch(() => null) : null,
        selectedTypes.length && (auto || stepMeta.id === 'confirm') ? api.get('/kb/step-blueprint').catch(() => null) : null,
      ]);
      if (!alive() || current !== revision) return;
      setupProfile = profileData;
      rememberProfile(setupProfile);
      if (tierData) tierRecommendation = tierData;
      stepBlueprint = auditData;
      render();
    } catch (error) {
      if (!alive() || current !== revision) return;
      $('#modalBody').innerHTML = `${auto ? '' : stepsBar(step)}<p class="error">${esc(error.message)}</p><button class="secondary" id="wizardRetry">重试</button>`;
      $('#wizardRetry').onclick = repainted;
      throw error;
    }
  }

  function render() {
    if (auto) paintAuto();
    else {
      const stepId = currentStep().id;
      if (stepId === 'genre') paintGenreAndLength();
      else if (stepId === 'architecture') paintArchitecture();
      else if (stepId === 'craft') paintCraftAndMethods();
      else paintConfirm();
    }
    footer();
    bindCommonEvents();
  }

  function bindCommonEvents() {
    $$('#modalBody [data-option]').forEach(button => button.onclick = () => {
      capture();
      const key = button.dataset.option;
      const slot = button.dataset.slot || known.get(key)?.slot || '';
      if (!slot) return;
      toggle(slot, key);
      render();
    });
    $$('[data-wizard-nav-link]').forEach(link => link.onclick = () => dialog.close());
  }

  function genreBoundMaterialsHtml() {
    if (!selectedMain) return '';
    const bm = setupProfile?.genre_bound_materials;
    if (!bm) return '';
    if (!bm.has_bound_materials) {
      return `<div class="notice" style="margin-top:10px"><strong>当前类型尚未绑定参考小说拆解资料</strong>：将先使用内置六步写作资料与四维基座开写；在<a href="#/staging" data-wizard-nav-link>拆解库</a>或<a href="#/reverse" data-wizard-nav-link>反推库</a>推送同类型资料后，将自动绑定到该类型并随项目卡注入六步工作流。</div>`;
    }
    const methodPreview = (bm.methods || []).slice(0, 4).map(m => `<li>[核验方法] ${esc(m.title)}</li>`).join('');
    const highlightPreview = (bm.craft_highlights || []).slice(0, methodPreview ? 4 : 6).map(h => `<li>${esc(h)}</li>`).join('');
    return `<section class="card stack" id="wizardGenreBoundMaterials" style="margin-top:10px;padding:12px 14px">
      <div class="row spread wrap">
        <strong>本类型已自动绑定拆解与反推资料（立项即注入项目卡与六步写作主链）</strong>
        <div class="row wrap" style="gap:6px">
          ${bm.book_count ? `<span class="tag green">参考书 ${bm.book_count} 本</span>` : ''}
          ${bm.method_count ? `<span class="tag blue">核验方法 ${bm.method_count} 条</span>` : ''}
          ${bm.technique_count ? `<span class="tag green">4D 实战技法 ${bm.technique_count} 条</span>` : ''}
          ${bm.atlas_count ? `<span class="tag blue">人物图鉴 ${bm.atlas_count} 条</span>` : ''}
          ${bm.attitude_count ? `<span class="tag blue">态度表达卡 ${bm.attitude_count} 张</span>` : ''}
          ${bm.expression_count ? `<span class="tag green">灵动用词卡 ${bm.expression_count} 条</span>` : ''}
          ${bm.fingerprint_count ? `<span class="tag green">四维指纹 ${bm.fingerprint_count} 张</span>` : ''}
          ${bm.excerpt_count ? `<span class="tag">三检实文 ${bm.excerpt_count} 段</span>` : ''}
          ${bm.module_count ? `<span class="tag">情绪模块 ${bm.module_count} 个</span>` : ''}
          ${bm.ready_steps ? `<span class="tag">覆盖 ${bm.ready_steps}/${bm.total_steps} 步</span>` : ''}
        </div>
      </div>
      ${(methodPreview || highlightPreview) ? `<ul class="muted" style="margin:4px 0 0 18px;font-size:12px">${methodPreview}${highlightPreview}</ul>` : ''}
    </section>`;
  }

  function platformChannelPickerHtml() {
    return `<section class="card stack" id="wizardPlatformChannelSection" style="gap:8px;padding:12px 14px">
      <div class="row spread wrap">
        <div>
          <h3 style="margin:0;font-size:15px">一、选择目标平台写作通道（默认：番茄小说）</h3>
          <p class="muted" style="margin:2px 0 0;font-size:12px">四个平台各自独立驱动第 1–6 步写作与审稿重点；番茄通道已完成全六步精雕并默认启用。</p>
        </div>
        <span class="tag green">四平台独立通道</span>
      </div>
      <div class="option-grid" style="grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:8px">
        ${PLATFORM_CHANNELS.map(p => {
          const active = platformChannel === p.id;
          return `<button type="button" class="card" data-platform-channel="${esc(p.id)}" aria-pressed="${active ? 'true' : 'false'}" style="text-align:left;padding:10px 12px;cursor:pointer;border:${active ? '2px solid var(--accent, #2563eb)' : '1px solid var(--border, #e2e8f0)'};background:${active ? 'var(--accent-soft, rgba(37,99,235,0.06))' : 'var(--surface, #fff)'}">
            <div class="row spread wrap" style="gap:4px"><strong>${esc(p.name)}</strong><span class="tag ${active ? 'green' : ''}" style="font-size:11px">${esc(p.badge)}</span></div>
            <p class="muted" style="margin:4px 0 0;font-size:11.5px;line-height:1.45">${esc(p.desc)}</p>
          </button>`;
        }).join('')}
      </div>
    </section>`;
  }

  function genrePickerHtml() {
    return `<div id="wizardTypeSelection" class="stack" style="gap:10px">
      ${platformChannelPickerHtml()}
      <div class="row spread wrap">
        <div>
          <h2>二、选择流派组合（点击列表直接用于制作）</h2>
          <p class="muted" style="margin-top:3px">男女频硬隔离 · 点击上方流派组合列表即可一键选定制作方案（自动带入专属模板与同组合资料）；需要拼装新搭配时，可在下方展开自定义手选组合。</p>
        </div>
      </div>
      <div id="wizardComboPickerMount">${loading()}</div>
    </div>`;
  }

  async function syncProfileForCombo() {
    const mySeq = ++profileSyncSeq;
    const selectedTypes = types();
    if (!selectedTypes.length) {
      setupProfile = null;
      tierRecommendation = null;
      updateWizardSidePanels();
      return;
    }
    try {
      const profileQuery = {
        types: selectedTypes,
        ...(comboProfile?.id ? {combo_id: comboProfile.id} : {}),
        ...(lengthPlan.target_words ? {target_words: lengthPlan.target_words} : {}),
      };
      const [profileData, tierData, auditData] = await Promise.all([
        api.get(`/wizard/setup-profile?${query(profileQuery)}`).catch(() => null),
        readTierRecommendation(selectedTypes).catch(() => null),
        stepBlueprint ? Promise.resolve(stepBlueprint) : api.get('/kb/step-blueprint').catch(() => null),
      ]);
      if (!alive() || mySeq !== profileSyncSeq) return;
      setupProfile = profileData;
      rememberProfile(setupProfile);
      if (tierData) tierRecommendation = tierData;
      if (auditData) stepBlueprint = auditData;
      updateWizardSidePanels();
    } catch {
      /* keep picker responsive */
    }
  }

  function updateWizardSidePanels() {
    const capEl = $('#wizardAutoCapabilitiesSlot');
    if (capEl) {
      capEl.innerHTML = comboProfile ? autoCapabilitiesHtml(setupProfile?.auto_enforced_capabilities, setupProfile?.genre_scope) : '';
    }
    const statusEl = $('#wizardAutoReadinessSlot');
    if (statusEl) {
      if (!comboProfile) {
        statusEl.innerHTML = '';
      } else {
        const defaults = setupProfile?.ai_auto_defaults || {};
        const cp = defaults.craft_profiles || {};
        const pb = setupProfile?.combo_playbook || null;
        const payoffLine = pb?.product_dna?.core_payoff_formula || '';
        const pillarSummary = [
          cp.plot_pacing?.base_name ? `剧情节奏：${cp.plot_pacing.base_name}` : '',
          cp.world?.base_name ? `世界：${cp.world.base_name}` : '',
          cp.cast?.base_name ? `人物：${cp.cast.base_name}` : '',
          (cp.voice?.base_name || defaults.voice_profile?.base_voice_name) ? `语感：${cp.voice?.base_name || defaults.voice_profile?.base_voice_name}` : '',
        ].filter(Boolean);
        statusEl.innerHTML = `<section class="card stack" id="wizardAutoReadiness" style="margin-bottom:14px">
          <div class="row spread wrap">
            <strong>六步流水线专属配方 · ${esc(comboProfile.label)}</strong>
            <div class="row wrap" style="gap:6px">
              ${pb?.locked ? `<span class="tag green">🔒 已锁定专属模板 v${pb.version || 1}</span>` : (pb ? `<span class="tag blue">配方覆盖 ${pb.ready_steps || 0}/6 工位</span>` : '')}
              <span class="tag ${stepBlueprint?.material_index_ready ? 'green' : ''}">${stepBlueprint?.material_index_ready ? '通用工艺百科已提纯就绪' : '资料索引待核验'}</span>
            </div>
          </div>
          ${payoffLine ? `<p style="margin:0;font-size:12.5px"><strong>本产品专属看点公式：</strong>${esc(payoffLine)}</p>` : ''}
          <p class="muted">AI 将按精准组合与篇幅档位编译<strong>四维创作基座卡</strong>${pillarSummary.length ? `（<strong>${esc(pillarSummary.join(' ｜ '))}</strong>）` : ''}；仅召回本精准组合的专属资料（零跨类借用，通用规则已零偏置提纯）。</p>
          ${workflowPreview()}
        </section>`;
      }
    }
    const extrasEl = $('#wizardAutoExtrasSlot');
    if (extrasEl) {
      extrasEl.hidden = !comboProfile;
    }
    $$('[data-wizard-nav-link]').forEach(link => link.onclick = () => dialog.close());
  }

  function bindGenrePicker() {
    $$('#wizardPlatformChannelSection [data-platform-channel]').forEach(btn => {
      btn.onclick = () => {
        const picked = PLATFORM_CHANNELS.find(p => p.id === btn.dataset.platformChannel);
        if (!picked) return;
        platformChannel = picked.id;
        titlePlatform = picked.titleKey;
        $$('#wizardPlatformChannelSection [data-platform-channel]').forEach(el => {
          const isAct = el.dataset.platformChannel === platformChannel;
          el.setAttribute('aria-pressed', isAct ? 'true' : 'false');
          el.style.border = isAct ? '2px solid var(--accent, #2563eb)' : '1px solid var(--border, #e2e8f0)';
          el.style.background = isAct ? 'var(--accent-soft, rgba(37,99,235,0.06))' : 'var(--surface, #fff)';
        });
      };
    });
    const mountEl = $('#wizardComboPickerMount');
    if (!mountEl) return;
    mountComboPicker(mountEl, {
      initial: comboSpec,
      showAssetBanner: true,
      showPopulatedQuickBar: true,
      primaryActionLabel: '点击流派组合即可直接用于制作',
      onChange: st => {
        const prevId = comboProfile?.id || '';
        comboSpec = {
          channel: st.channel,
          main_type: st.main_type,
          sub_types: [...(st.sub_types || [])],
          tropes: [...(st.tropes || [])],
        };
        comboProfile = st.combo_profile || null;
        comboAssets = st.assets || null;
        const legacy = comboProfile?.legacy_type_ids || [];
        selectedMain = legacy[0] || '';
        selectedSub = '';
        secondary = legacy.slice(1);
        if ((comboProfile?.id || '') !== prevId) {
          selectedVoiceBase = '';
          voiceKnobs = null;
          craftState.world = null;
          craftState.cast = null;
          craftState.plot_pacing = null;
          craftState.voice = null;
          syncProfileForCombo();
        }
        footer();
        updateWizardSidePanels();
      },
    }).catch(fail);
  }

  function workflowPreview() {
    const steps = stepBlueprint?.steps || [];
    return steps.length ? `<ol id="wizardWorkflowSteps" aria-label="六步写作流程">${steps.map(step =>
      `<li>${esc((step.title || step.name || '').replace(/^\d+\.\s*/, ''))}</li>`).join('')}</ol>` : '';
  }

  function paintAuto() {
    $('#modalBody').innerHTML = `
      <p id="wizardAutoError" class="error" role="alert" tabindex="-1" hidden></p>
      <div id="wizardAutoReadinessSlot"></div>
      ${genrePickerHtml()}
      <div id="wizardAutoExtrasSlot" ${comboProfile ? '' : 'hidden'}>
        <div class="divider"></div>
        <section class="stack" style="margin-top:12px">
          <h3>可选填篇幅和灵感。确认项目卡后，AI 会为你撰写立项书。</h3>
          ${lengthFields(lengthPlan, tierRecommendation, defaultBudget)}
          <label class="field"><span>暂定书名（选填）</span><input id="wizardTitle" maxlength="120" placeholder="留空自动命名" value="${esc(title)}"></label>
          <label class="field"><span>灵感或想看的卖点（选填）</span><textarea id="wizardIdea" rows="3" maxlength="12000" placeholder="最想读到什么样的小说？可写题材组合的独特看点或希望读到的感受。留空由 AI 构思。">${esc(idea)}</textarea></label>
          <label class="field"><span>硬约束（选填）</span><textarea id="wizardConstraints" rows="2" maxlength="12000" placeholder="如：单女主、不圣母、无后宫、严禁系统面板…">${esc(constraints)}</textarea></label>
        </section>
        <div id="wizardAutoCapabilitiesSlot"></div>
      </div>`;
    updateWizardSidePanels();
    bindGenrePicker();
  }

  function paintGenreAndLength() {
    $('#modalBody').innerHTML = stepsBar(step) + genrePickerHtml() + `
      <div class="divider"></div>
      <section aria-label="篇幅计划" style="margin-top:12px">
        <h3>目标篇幅档位</h3>
        ${lengthFields(lengthPlan, tierRecommendation, defaultBudget)}
      </section>
      <div id="wizardAutoCapabilitiesSlot"></div>`;
    updateWizardSidePanels();
    bindGenrePicker();
  }

  function renderWizardSpecBlock(domain, {openByDefault = false, heading = '', stageHint = ''} = {}) {
    const ds = setupProfile?.craft_specs_setup?.[domain];
    const st = craftState[domain];
    if (!ds?.bases?.length || !st) return '';
    const bases = ds.bases;
    const activeBase = bases.find(b => b.id === st.base_id) || bases[0];
    const knobsMeta = ds.knobs || {};
    const curKnobs = st.knobs || activeBase.default_knobs || {};
    const fps = ds.available_fingerprints || [];
    const pickedFps = fps.filter(f => st.fpIds.has(f.id));
    const singleKeys = Object.keys(knobsMeta).filter(k => !knobsMeta[k]?.multi);
    const multiKey = Object.keys(knobsMeta).find(k => knobsMeta[k]?.multi) || '';

    const innerHtml = `<div class="stack" data-wiz-spec-block="${esc(domain)}" style="gap:10px;margin-top:${openByDefault ? '0' : '10px'}">
      <label class="field">
        <span>选择底层基座（已按 <strong>${esc(names())}</strong> 智能排序）</span>
        <select data-wiz-spec-base="${esc(domain)}">
          ${bases.map(b => `<option value="${esc(b.id)}" ${b.id === activeBase.id ? 'selected' : ''}>${esc(b.name)} · ${esc(b.relevance_label || '')}</option>`).join('')}
        </select>
      </label>
      ${renderCraftSpecPreview(domain, activeBase, {
        scaleProfile: domain === 'plot_pacing' ? ds.scale_profile : null,
        fps: pickedFps,
        compact: !openByDefault,
      })}
      <div class="form-grid">
        ${singleKeys.map(k => {
          const meta = knobsMeta[k];
          return `<label class="field"><span>${esc(meta.label)}</span><select data-wiz-spec-knob="${esc(k)}">
            ${(meta.options || []).map(o => `<option value="${esc(o.id)}" ${o.id === curKnobs[k] ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}
          </select></label>`;
        }).join('')}
      </div>
      ${multiKey && knobsMeta[multiKey] ? `<div><span class="muted" style="font-size:12px">${esc(knobsMeta[multiKey].label)}</span>
        <div class="row wrap" style="gap:10px;margin-top:6px">
          ${(knobsMeta[multiKey].options || []).map(o => `<label class="check-row" style="margin:0"><input type="checkbox" data-wiz-spec-multi="${esc(multiKey)}" value="${esc(o.id)}" ${(curKnobs[multiKey] || []).includes(o.id) ? 'checked' : ''}> <span>${esc(o.label)}</span></label>`).join('')}
        </div></div>` : ''}
      <div>
        <div class="row spread wrap" style="margin-bottom:4px">
          <strong style="font-size:12px">可选 · 叠加同题材拆解指纹（自动屏蔽跨题材串味）</strong>
          <span class="tag">${fps.length ? `${fps.length} 条可用` : '暂无（内置基座已就绪）'}</span>
        </div>
        ${fps.length ? fps.map(fp => `<label class="check-row"><input type="checkbox" data-wiz-spec-fp="${esc(domain)}" value="${esc(fp.id)}" ${st.fpIds.has(fp.id) ? 'checked' : ''}> <span><strong>${esc(fp.title)}</strong> <small class="muted">(${esc(fp.base_name || '')} · ${(fp.body?.techniques || []).length} 条手法)</small></span></label>`).join('')
          : '<p class="muted" style="margin:0;font-size:12px">在拆解库运行「精准步骤拆解」后将自动沉淀本维同题材指纹。</p>'}
      </div>
      <label class="field"><span>本维补充细则（选填）</span><input data-wiz-spec-notes="${esc(domain)}" maxlength="800" value="${esc(st.custom_notes || '')}" placeholder="选填补充边界或专属要求…"></label>
    </div>`;

    if (openByDefault) {
      return `<section class="method-section stack" style="gap:12px" aria-label="${esc(heading)}">
        <div class="row spread wrap">
          <h3>${esc(heading)}</h3>
          <span class="tag green">${esc(stageHint)}</span>
        </div>
        ${innerHtml}
      </section>`;
    }
    return `<details class="details" style="margin-top:12px">
      <summary><strong>${esc(heading)}</strong> · 已自动推荐「<strong>${esc(activeBase.name)}</strong>」${pickedFps.length ? ` + ${pickedFps.length} 条指纹` : ''} <span class="muted">（点此展开换基座或调旋钮 · ${esc(stageHint)}）</span></summary>
      ${innerHtml}
    </details>`;
  }

  function paintArchitecture() {
    const sections = setupProfile?.sections || {};
    const scope = setupProfile?.genre_scope || {};
    const plotFocus = scope.plot_focus || {};
    $('#modalBody').innerHTML = stepsBar(step) + `
      <div class="row spread wrap"><h2>剧情节奏、世界规则与人物群像基座</h2><span class="tag blue">用于大纲、设定卡、卷纲与章节卡</span></div>
      <p class="wizard-description">基于 <strong>${esc(names())}</strong> —— 已为你自动配齐 3 张可执行基座卡（只管力学边界与节奏标尺，绝不套路化具体桥段）。默认展开核心的<strong>剧情引擎与篇幅节奏基座</strong>，世界与人物基座点开即可微调。</p>
      ${plotFocus.arc_pattern ? `<div class="notice"><strong>本类型架构提示</strong>：${esc(plotFocus.arc_pattern)}${plotFocus.hook_foreshadow_pattern ? ` ｜ <strong>钩子重点</strong>：${esc(plotFocus.hook_foreshadow_pattern)}` : ''}</div>` : ''}
      ${renderWizardSpecBlock('plot_pacing', {openByDefault:true, heading:'1. 剧情引擎、篇幅联动节奏与钩子基座（内置 8 套可执行引擎）', stageHint:'第 1、3、4 步 · 大纲、卷纲、章节卡'})}
      ${renderWizardSpecBlock('world', {openByDefault:false, heading:'2. 世界规则底座（内置 7 套运转力学）', stageHint:'大纲前设计世界，大纲后细化世界发展'})}
      ${renderWizardSpecBlock('cast', {openByDefault:false, heading:'3. 人物群像力学底座（内置 7 套关系与阵容架构）', stageHint:'大纲前设计人物与关系，大纲后细化人物经历'})}
      <details class="details" style="margin-top:16px">
        <summary><strong>4. 进阶补充 · 传统叙事结构 / 核心卖点 / 特殊世界与危机标签（选填，已自动转译并入基座编译）</strong></summary>
        <div class="stack" style="margin-top:12px">
          ${FlatOptionSection({id:'structures', title:'叙事结构框架（直接点选，单/多视角互斥）', hint:`最多选 ${limitFor('structure')} 项；不选则由剧情基座按本类型推进。`, items:sections.structures || [], selectedForSlot:selections, limitForSlot:limitFor})}
          ${FlatOptionSection({id:'mechanisms', title:'核心推进机制与卖点（直接点选）', hint:`最多选 ${limitFor('hook')} 项；将自动转译为可执行推进指令。`, items:sections.mechanisms || [], selectedForSlot:selections, limitForSlot:limitFor})}
          ${FlatOptionSection({id:'special_mechanisms', title:'特殊世界 / 金手指 / 危机机制（系统、血脉、无限流、副本等）', hint:'仅当故事明确带有特殊顶层机制或金手指时勾选；常规世界观与人物能力由引擎按类型自动生成。', items:sections.special_mechanisms || [], selectedForSlot:selections, limitForSlot:limitFor, collapsedAll:true})}
        </div>
      </details>`;

    $$('#modalBody [data-wiz-spec-base]').forEach(sel => sel.addEventListener('change', e => {
      const dom = sel.dataset.wizSpecBase;
      capture();
      const ds = setupProfile?.craft_specs_setup?.[dom];
      const picked = ds?.bases?.find(b => b.id === e.target.value);
      if (craftState[dom] && picked) {
        craftState[dom].base_id = picked.id;
        craftState[dom].knobs = JSON.parse(JSON.stringify(picked.default_knobs || {}));
      }
      render();
    }));
    $$('#modalBody [data-wiz-spec-fp]').forEach(cb => cb.addEventListener('change', () => {
      capture();
      render();
    }));
  }

  function paintCraftAndMethods() {
    const sections = setupProfile?.sections || {};
    const craftFocus = setupProfile?.genre_scope?.craft_focus || {};
    const vs = setupProfile?.voice_setup || {};
    const voiceBases = vs.voice_bases || [];
    const knobsMeta = vs.knobs || {};
    const fingerprints = vs.available_fingerprints || [];
    const activeBase = voiceBases.find(b => b.id === selectedVoiceBase) || voiceBases[0] || null;
    const curKnobs = voiceKnobs || activeBase?.default_knobs || {};

    const voiceSpecHtml = voiceBases.length ? `<section class="method-section stack" id="wizardVoiceSpecSection" style="gap:12px" aria-label="本书语感规范卡">
      <div class="row spread wrap">
        <h3>1. 本书语感规范基座（内置 9 套可执行规范 · 替代空洞形容词）</h3>
        <span class="tag green">6 维语言规则 + 防漂移红线 + 50 字正反微对照</span>
      </div>
      <label class="field">
        <span>选择底层语感基座（已按 <strong>${esc(names())}</strong> 智能排序）</span>
        <select id="wizardVoiceBase">
          ${voiceBases.map(b => `<option value="${esc(b.id)}" ${b.id === activeBase?.id ? 'selected' : ''}>${esc(b.name)} · ${esc(b.relevance_label || '')}</option>`).join('')}
        </select>
      </label>
      <div id="wizardVoicePreview">${renderVoiceSpecPreview(activeBase, curKnobs, fingerprints.filter(f => selectedFingerprints.has(f.id)))}</div>
      <div class="form-grid">
        ${['register', 'cadence', 'dialogue_mind'].map(k => {
          const meta = knobsMeta[k];
          if (!meta) return '';
          return `<label class="field"><span>${esc(meta.label)}</span><select id="wizardKnob_${k}">
            ${(meta.options || []).map(o => `<option value="${esc(o.id)}" ${o.id === curKnobs[k] ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}
          </select></label>`;
        }).join('')}
      </div>
      ${knobsMeta.anti_drift_bans ? `<div><span class="muted" style="font-size:12px">${esc(knobsMeta.anti_drift_bans.label)}</span>
        <div class="row wrap" style="gap:10px;margin-top:6px">
          ${(knobsMeta.anti_drift_bans.options || []).map(o => `<label class="check-row" style="margin:0"><input type="checkbox" name="wizardAntiDriftBans" value="${esc(o.id)}" ${(curKnobs.anti_drift_bans || []).includes(o.id) ? 'checked' : ''}> <span>${esc(o.label)}</span></label>`).join('')}
        </div></div>` : ''}
      <div>
        <div class="row spread wrap" style="margin-bottom:6px">
          <strong style="font-size:13px">2. 可选 · 叠加同题材已拆解收录的语感指纹（自动屏蔽跨题材串味）</strong>
          <span class="tag">${fingerprints.length ? `${fingerprints.length} 条同题材可用` : '暂无（内置规范已就绪）'}</span>
        </div>
        ${fingerprints.length ? fingerprints.map(fp => `<label class="check-row"><input type="checkbox" name="wizardVoiceFp" value="${esc(fp.id)}" ${selectedFingerprints.has(fp.id) ? 'checked' : ''}> <span><strong>${esc(fp.title)}</strong> <small class="muted">(${esc(fp.base_voice_name || '')} · ${(fp.body?.techniques || []).length} 条脱剧情语言手法)</small></span></label>`).join('')
          : '<p class="muted" style="margin:0;font-size:12px">当前题材尚无拆解收录的语感指纹。拆解同题材小说时勾选第 4 轨即自动按题材收录，绝不串味，也无需整章抄样章。</p>'}
      </div>
      <label class="field"><span>补充语感细则（选填）</span><input id="wizardVoiceNotes" maxlength="800" value="${esc(voiceCustomNotes)}" placeholder="例如：主角在长辈面前克制有礼，独处时内心盘算更直白犀利…"></label>
    </section>` : '';

    $('#modalBody').innerHTML = stepsBar(step) + `
      <div class="row spread wrap"><h2>语感规范与叙事视角</h2><span class="tag blue">第 4–6 步 · 章节卡、正文、审稿</span></div>
      <p class="wizard-description">基于 <strong>${esc(names())}</strong> —— 先选定精确有边界的<strong>本书语感规范卡</strong>（内置 6 维语言力学 + 50 字正反微对照），再按需微调叙事视角。</p>
      ${craftFocus.expression_focus ? `<div class="notice"><strong>本类型表达重点</strong>：${esc(craftFocus.expression_focus)}</div>` : ''}
      ${voiceSpecHtml}
      <p class="muted">写正文时，模型会按当前章节需要读取动作、对白、情绪和其他相关写法。<a class="text-link" href="#/kb/prerequisites" data-wizard-nav-link>查看六步资料</a></p>
      <details class="details" style="margin-top:16px">
        <summary><strong>4. 进阶细项 · 叙事人称/时序与传统语气/文风标签（选填，已自动并入语感规范编译）</strong></summary>
        <div class="stack" style="margin-top:12px">
          ${FlatOptionSection({id:'viewpoint', title:'叙事人称、距离与时序偏好', hint:'需要明确指定第一/第三人称有限、不可靠叙述或插叙/倒叙时勾选。', items:sections.viewpoint_choices || [], selectedForSlot:selections, limitForSlot:limitFor})}
          ${FlatOptionSection({id:'tones', title:'补充语气基调（10 类）', hint:`最多选 ${limitFor('tone')} 项，将自动转译为可执行语言指令并入语感规范。`, items:sections.tones || [], selectedForSlot:selections, limitForSlot:limitFor})}
          ${FlatOptionSection({id:'styles', title:'补充文风标签（20 类）', hint:`最多选 ${limitFor('style')} 项，将自动转译为可执行写作聚焦点。`, items:sections.styles || [], selectedForSlot:selections, limitForSlot:limitFor})}
        </div>
      </details>`;

    $('#wizardVoiceBase')?.addEventListener('change', e => {
      selectedVoiceBase = e.target.value;
      const picked = voiceBases.find(b => b.id === selectedVoiceBase);
      if (picked?.default_knobs) {
        voiceKnobs = JSON.parse(JSON.stringify(picked.default_knobs));
      }
      render();
    });
    $$('#modalBody [name=wizardVoiceFp]').forEach(cb => cb.addEventListener('change', () => {
      capture();
      render();
    }));
  }

  function paintConfirm() {
    const pickedRows = [
      ['叙事结构', selections('structure')],
      ['核心推进机制', selections('hook')],
      ['特殊世界/人物机制', [...selections('world'), ...selections('character')]],
      ['视角与时序', selections('narration')],
      ['语气基调', selections('tone')],
      ['文风质感', selections('style')],
    ].map(([label, keys]) => `<dt>${label}</dt><dd>${esc(keys.map(k => known.get(k)?.name || k).join('、') || '按本类型工作流自动展开')}</dd>`).join('');

    const activeVoice = (setupProfile?.voice_setup?.voice_bases || []).find(b => b.id === selectedVoiceBase);
    const pillarName = (dom, fallback) => {
      const ds = setupProfile?.craft_specs_setup?.[dom];
      const st = craftState[dom];
      const b = ds?.bases?.find(x => x.id === st?.base_id);
      return b ? `${b.name}${st.fpIds.size ? `（+${st.fpIds.size} 指纹）` : ''}` : fallback;
    };
    const voiceSummaryText = activeVoice
      ? `${activeVoice.name}${selectedFingerprints.size ? `（+${selectedFingerprints.size} 指纹）` : ''}`
      : '按本类型自动编译语感规范卡';
    $('#modalBody').innerHTML = stepsBar(step) + `<div class="wizard-confirm">
      <h2>填写构想，核对立项偏好</h2>
      <div class="card"><dl class="selection-summary">
        <dt>题材边界</dt><dd>${esc(names())}</dd>
        ${lengthSummary(lengthPlan, tierRecommendation?.tiers)}
        <dt>剧情与节奏基座</dt><dd><strong>${esc(pillarName('plot_pacing', '按题材与篇幅自动编译'))}</strong></dd>
        <dt>世界规则基座</dt><dd><strong>${esc(pillarName('world', '按题材自动编译'))}</strong></dd>
        <dt>人物群像基座</dt><dd><strong>${esc(pillarName('cast', '按题材自动编译'))}</strong></dd>
        <dt>本书语感规范卡</dt><dd><strong>${esc(voiceSummaryText)}</strong></dd>
        ${pickedRows}
      </dl></div>
      <div class="divider"></div>
      <div class="stack">
        <label class="field"><span>小说书名</span><input id="wizardTitle" maxlength="120" placeholder="给故事起一个暂定书名（或用下方商业标题工坊一键生成）" value="${esc(title)}"></label>
        <details class="details" ${titleWorkshopRes ? 'open' : ''}>
          <summary><strong>商业标题工坊（5 种互斥技法 · 实时校验 6 大平台字数与禁词）</strong></summary>
          <div class="stack" style="margin-top:10px;gap:8px">
            <div class="row wrap" style="gap:8px">
              <label class="field" style="flex:1"><span>目标发书平台</span>
                <select id="wizardTitlePlatform">
                  <option value="fanqie" ${titlePlatform==='fanqie'?'selected':''}>番茄小说（≤15字）</option>
                  <option value="qidian" ${titlePlatform==='qidian'?'selected':''}>起点读书（≤15字）</option>
                  <option value="qimao" ${titlePlatform==='qimao'?'selected':''}>七猫免费小说（≤15字）</option>
                  <option value="jjwxc" ${titlePlatform==='jjwxc'?'selected':''}>晋江文学城（≤14字）</option>
                  <option value="zhihu_yanyan" ${titlePlatform==='zhihu_yanyan'?'selected':''}>知乎盐言故事（≤30字）</option>
                  <option value="ciweimao" ${titlePlatform==='ciweimao'?'selected':''}>刺猬猫阅读（≤15字）</option>
                </select>
              </label>
              <button type="button" class="secondary" id="btnTitleZero" style="align-self:flex-end">0-Token 生成 5 候选</button>
              <button type="button" class="button" id="btnTitleLlm" style="align-self:flex-end">AI 商业起名</button>
            </div>
            ${titleWorkshopRes ? `<div class="stack" style="gap:6px">${(titleWorkshopRes.candidates || []).map((c, idx) => `<div class="review-item row spread wrap">
              <div>
                <strong>《${esc(c.title)}》</strong> <span class="tag">${esc(c.technique)}</span>
                <span class="tag ${c.passed ? 'green' : 'amber'}">${c.weighted_length}/${c.max_length}字</span>
                ${(c.radar_hot_hits || []).length ? `<span class="tag blue">命中榜热词：${esc(c.radar_hot_hits.join('/'))}</span>` : ''}
                <p class="muted" style="margin:3px 0 0;font-size:12px">${esc(c.reason)}${(c.issues || []).length ? ` · ⚠️ ${esc(c.issues.join('；'))}` : ''}</p>
              </div>
              <button type="button" class="secondary" data-pick-title="${idx}">选用</button>
            </div>`).join('')}</div>` : '<p class="muted" style="margin:0;font-size:12px">先在下方写一句故事构想，再点按钮即可按目标平台红线生成 5 个风格各异的合规书名。</p>'}
          </div>
        </details>
        <label class="field"><span>作品构想 <span class="error">*</span></span><textarea id="wizardIdea" rows="4" maxlength="12000" required placeholder="这本书写给谁看？最想突出什么新意或阅读乐趣？一句话也可以。">${esc(idea)}</textarea></label>
        <label class="field"><span>硬约束（选填${wizardPrefs?.taboos?.length ? ' · 已读取你的全局忌讳记忆' : ''}）</span><textarea id="wizardConstraints" rows="3" maxlength="12000" placeholder="必须保留的设定、不能发生的情节、阅读对象…">${esc(constraints)}</textarea></label>
        <label class="check-row"><input type="checkbox" id="wizardDirectionReview" ${directionReview ? 'checked' : ''}> 先看立项书，确认立项方向后进入全书设计</label>
        <section class="notice">
          <strong>开写后的六步流程</strong>
          ${workflowPreview()}
          <p>取消勾选后，模型会自动完成立项和全书设计，建立世界、人物和初始关系，再写大纲。大纲确定后，结合各阶段的大事规划人物经历和世界变化。每章正文仍由你确认定稿。</p>
        </section>
      </div>
    </div>`;

    const runTitleWorkshop = (useLlm, btn) => busy(btn, async () => {
      capture();
      titlePlatform = $('#wizardTitlePlatform')?.value || 'fanqie';
      titleWorkshopRes = await api.post('/radar/title-workshop', {
        platform: titlePlatform,
        genre_name: names(),
        idea: idea || names(),
        use_llm: useLlm,
      });
      paintConfirm();
    });
    $('#wizardTitlePlatform')?.addEventListener('change', e => { titlePlatform = e.target.value; });
    $('#btnTitleZero')?.addEventListener('click', e => runTitleWorkshop(false, e.currentTarget));
    $('#btnTitleLlm')?.addEventListener('click', e => runTitleWorkshop(true, e.currentTarget));
    $$('#modalBody [data-pick-title]').forEach(btn => btn.onclick = () => {
      const picked = titleWorkshopRes?.candidates?.[Number(btn.dataset.pickTitle)];
      if (picked?.title) {
        title = picked.title;
        if ($('#wizardTitle')) $('#wizardTitle').value = title;
        toast(`已选用书名：《${title}》`);
      }
    });
  }

  function compatibilityText() {
    if (!secondary.length) return '可选副类型。';
    const selected = types();
    const matching = combinations.filter(row => Array.isArray(row.types) && row.types.length > 1
      && row.types.every(id => selected.includes(id)) && secondary.some(id => row.types.includes(id)));
    const review = '多类型组合会在全书设计中做融合边界校核。';
    return matching.length ? review + matching.map(row => esc((String(row.status).toLowerCase().includes('blocked') ? '不兼容警告 · ' : '')
      + (row.description || row.name || '已有组合资料'))).join('。') : review;
  }

  async function showGenre(id) {
    drawer('类型图鉴', loading());
    try {
      const genre = flatGenres().find(row => row.id === id);
      const data = await api.get(`/kb/types/${enc(id)}`);
      $('#drawerBody').innerHTML = `<h2>${esc(genre?.name || id)}</h2><div class="divider"></div>${readable(data.type || data)}<a class="secondary" href="#/atlas/${enc(id)}" id="openAtlas">打开完整图鉴</a>`;
      $('#openAtlas').onclick = () => { $('#drawer').close(); dialog.close(); };
    } catch {
      $('#drawerBody').innerHTML = '<p class="muted">类型定义待补充，可以在知识库维护。</p>';
    }
  }

  async function createNovel(payload) {
    const result = await api.post('/novels', {
      direction_review:true, ...payload,
    });
    const novel = result.novel || result;
    if (!novel.id) throw new Error('项目创建结果没有返回作品标识');
    const active = alive();
    document.dispatchEvent(new CustomEvent('studio:created', {bubbles:true}));
    if (active) {
      const openWorkbench = () => { location.hash = `#/studio/${enc(novel.id)}`; };
      if (result.project_card) openWorkbench();
      showProjectCardSaved(novel.id, result.project_card, {reason:result.run?.reason,onStarted:openWorkbench});
    }
  }

  async function submitAuto(button) {
    if (submitting || !comboProfile) return;
    capture();
    const errorMessage = $('#wizardAutoError');
    const typeSelection = $('#wizardTypeSelection');
    if (errorMessage) errorMessage.hidden = true;
    submitting = true;
    if (typeSelection) typeSelection.inert = true;
    try {
      await busy(button, async () => {
        try {
          const payload = {
            design_mode:'auto',
            platform_channel: platformChannel,
            combo: {
              channel: comboSpec.channel,
              main_type: comboSpec.main_type,
              sub_types: comboSpec.sub_types,
              tropes: comboSpec.tropes,
            },
            combo_id: comboProfile.id,
            combo_profile: comboProfile,
            genre_ids:types(),
            auto_length:true,
            ...Object.fromEntries(Object.entries(lengthPlan).filter(([,value]) => value != null)),
            ...(title ? {title} : {}),
            ...(idea ? {idea} : {}),
            ...(constraints ? {constraints} : {}),
          };
          await createNovel(payload);
        } catch (error) {
          if (!alive()) return;
          if (errorMessage) {
            errorMessage.hidden = false;
            errorMessage.textContent = error.message;
            errorMessage.focus();
          } else {
            fail(error);
          }
        }
      });
    } finally {
      submitting = false;
      if (typeSelection) typeSelection.inert = false;
    }
  }

  async function submitManual(button) {
    if (submitting) return;
    capture();
    if (!idea) { $('#wizardIdea')?.focus(); toast('请先填写作品构想', true); return; }
    const craftProfilesPayload = {};
    for (const dom of ['world', 'cast', 'plot_pacing']) {
      if (craftState[dom]?.base_id) {
        craftProfilesPayload[dom] = {
          enabled: true,
          base_id: craftState[dom].base_id,
          knobs: craftState[dom].knobs || {},
          fingerprint_ids: [...craftState[dom].fpIds],
          custom_notes: craftState[dom].custom_notes || '',
        };
      }
    }
    if (selectedVoiceBase) {
      craftProfilesPayload.voice = {
        enabled: true,
        base_voice_id: selectedVoiceBase,
        base_id: selectedVoiceBase,
        knobs: voiceKnobs || {},
        fingerprint_ids: [...selectedFingerprints],
        custom_notes: voiceCustomNotes,
      };
    }
    const payload = {
      title:title || '未命名小说', idea, constraints, genre_ids:types(),
      platform_channel: platformChannel,
      ...(comboProfile ? {
        combo: {
          channel: comboSpec.channel,
          main_type: comboSpec.main_type,
          sub_types: comboSpec.sub_types,
          tropes: comboSpec.tropes,
        },
        combo_id: comboProfile.id,
        combo_profile: comboProfile,
      } : {}),
      design_mode:'manual',
      direction_review: $('#wizardDirectionReview')?.checked ?? true,
      ...(Object.keys(craftProfilesPayload).length ? {craft_profiles: craftProfilesPayload} : {}),
      ...(selectedVoiceBase ? {
        voice_profile: {
          enabled: true,
          base_voice_id: selectedVoiceBase,
          knobs: voiceKnobs || {},
          fingerprint_ids: [...selectedFingerprints],
          custom_notes: voiceCustomNotes,
        },
      } : {}),
      choices:types().map(id => ({slot:'genre', option_key:'genre.' + id})),
      auto_length:true,
      ...Object.fromEntries(Object.entries(lengthPlan).filter(([,value]) => value != null)),
    };
    for (const [slot, field] of Object.entries(fields)) {
      payload[field] = selections(slot);
      payload.choices.push(...selections(slot).map(option_key => ({slot, option_key})));
    }
    submitting = true;
    try {
      await busy(button, () => createNovel(payload));
    } finally {
      submitting = false;
    }
  }

  try {
    const [data, prefs] = await Promise.all([
      api.get('/genres'),
      api.get('/wizard/preferences').catch(() => null),
    ]);
    if (!alive()) return;
    wizardPrefs = prefs;
    if (!constraints && prefs?.taboos?.length) {
      constraints = prefs.taboos.map(t => `全局忌讳：${t}`).join('\n');
    }
    if (lengthPlan.length_mode === 'tiered' && !lengthPlan.target_words && prefs?.preferred_length_mode === 'micro_short') {
      lengthPlan = {length_mode: 'micro_short', target_words: 15000, chapter_count: 6};
    }
    genres = data.genres || [];
    combinations = data.combinations || [];
    limits = data.selection_limits;
    defaultBudget = {...data.default_budget, book_design_output_default:data.book_design_output_default};
    if (prefill && typeof prefill === 'object' && prefill.main_type) {
      comboSpec = {
        channel: prefill.channel === 'female' ? 'female' : 'male',
        main_type: prefill.main_type || '',
        sub_types: [...(prefill.sub_types || [])].slice(0, 2),
        tropes: [...(prefill.tropes || [])].slice(0, 4),
      };
    } else if (typeof prefill === 'string' && prefill) {
      const g = flatGenres().find(row => row.id === prefill);
      const rootId = g?.parent_id || g?.id || prefill;
      const mapped = LEGACY_TO_ATOMIC[rootId];
      if (mapped) {
        comboSpec = {
          channel: mapped.channel || 'male',
          main_type: mapped.main_type || '',
          sub_types: [...(mapped.sub_types || [])],
          tropes: [],
        };
      }
    }
    repainted();
  } catch (error) {
    if (!alive()) return;
    $('#modalBody').innerHTML = `<p class="error">${esc(error.message)}</p>`;
    $('#modalFooter').innerHTML = '<button class="secondary" data-close-modal>关闭</button>';
    fail(error);
  }
}
