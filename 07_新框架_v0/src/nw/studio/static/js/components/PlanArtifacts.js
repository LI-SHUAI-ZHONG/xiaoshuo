import {esc, readable} from '../ui.js';
import {volumeSchedule} from './VolumeSchedule.js';

const scopes = {book:'全书', volume:'卷纲', chapter:'章节卡', scene:'场景', replan:'改案', world:'世界卡', character:'人物卡', plot:'大纲', promise:'伏笔/承诺卡'};
const fields = {
  world:{rule:'世界规则', limits:'适用限制与代价', visibility:'可见范围',
    locations:'地域与场所', factions_and_hierarchy:'势力与权力关系', resources:'资源与流通',
    permissions:'资格与权限', physics_and_power_engine:'力量与运作方式', advancement_paths:'提升途径',
    current_state:'开篇局面', structural_tension:'各方矛盾', public_crisis:'公开危机',
    world_autonomous_events:'世界动向'},
  character:{role:'身份', want:'核心欲望', goal:'核心目标', independent_goal:'角色独立目标',
    creation_reason:'建卡依据', traits:'特征与习惯', background:'关键背景经历', behavior:'立场与压力反应', voice:'声线与口吻',
    capabilities:'能力与边界', boundaries:'知情与隐私边界', limits:'局限与代价', visibility:'可见范围', casting:'出场与身份配置',
    situation:'开篇处境', ability_limits:'能力与代价', resources_held:'掌握资源', knowledge_scope:'开篇所知',
    appear_stage:'首次介入', arc_direction:'人物变化'},
  plot:{premise:'剧情前提', conflict:'核心冲突', choice:'关键选择', cost:'代价', consequence:'后果', ending_direction:'收束方向'},
  promise:{plant:'埋设方式', expectation:'读者预期', payoff:'回收安排'},
  volume:{goal:'阶段目标', turn:'卷末转折', ending_direction:'卷末交接'},
  chapter:{phase:'本章进展', pace:'节奏与详略', sub_arc_ids:'关联支线', arc_passage_ids:'支线段落',
    goal:'本章目标', consequence:'章末变化', reader_promise:'读者期待'},
  scene:{goal:'本场目标', location:'地点', story_time:'故事时间',
    pov:'视角人物', characters:'在场人物', character_goals:'在场人物目标',
    entering_state:'进入状态', conflict:'本场冲突', choice:'人物选择', planned_result:'本场结果',
    allowed_disclosure:'可披露的信息'},
};
const eventFields = {goal:'事件目标', setting:'发生处境', obstacle:'阻碍', completion_condition:'完成条件'};
const relationFields = {
  initial_status:'开篇关系', shared_history:'往来与渊源', perceived_tier:'对方的分量', counterparty_camp:'对方的立场',
  knows_about_target:'对对方的了解', knowledge_source:'依据', surface_attitude:'公开态度', true_attitude:'私下看法',
  trust:'信任与保留', connection_event:'相识经过', evolution_path:'关系发展',
};

function namedFields(data, labels) {
  const extra = Object.fromEntries(Object.entries(data).filter(([key]) => !(key in labels)));
  return definitionList(data, labels) + (Object.keys(extra).length ? readable(extra) : '');
}

function characterOutline(outline) {
  if (!outline || typeof outline !== 'object' || Array.isArray(outline)) return '';
  const {personal_events, encounters, ...other} = outline;
  const events = (title, rows) => Array.isArray(rows) && rows.length
    ? `<details class="details"><summary>${title}（${rows.length}）</summary>${rows.map(row =>
      row && typeof row === 'object' ? namedFields(row, {
        event_id:'事件编号', time_id:'时间编号', main_event_ids:'主角事件', personal_event_ids:'关联个人事件',
        thread:'关联支线', stage:'阶段', basis:'缘由', knowledge:'当时所知', action:'经过', effect:'结果',
      }) : readable(row)).join('')}</details>` : rows && !Array.isArray(rows) ? readable(rows) : '';
  return '<h4>人物大纲</h4>' + namedFields(other, {story:'个人经历', objective:'追求', outlook:'去向'})
    + events('个人事件', personal_events) + events('与主线的交集', encounters);
}

function definitionList(data, labels) {
  const entries = Object.entries(labels).filter(([key]) => data[key] != null && data[key] !== '' && (!Array.isArray(data[key]) || data[key].length));
  const renderVal = value => typeof value === 'string'
    ? esc(value)
    : Array.isArray(value) && value.every(item => typeof item === 'string')
      ? esc(value.join('、'))
      : readable(value);
  return entries.length ? `<dl class="selection-summary">${entries.map(([key, label]) =>
    `<dt>${label}</dt><dd>${renderVal(data[key])}</dd>`).join('')}</dl>` : '';
}

export function scopeName(scope) {
  return scopes[scope] || '';
}

export function approvedParent(parent) {
  const scope = scopeName(parent?.scope);
  if (!scope || !parent.title) return '';
  const number = parent.artifact?.ref?.version ?? parent.version ?? parent.root?.version;
  const version = Number.isInteger(number) && number > 0 ? ` · 第 ${number} 版` : '';
  return `<section class="design-card"><h3>上一级已批准方案</h3>
    <p>${scope}${version}</p><strong>${esc(parent.title)}</strong>
    ${parent.artifact?.kind === 'volume' ? definitionList(parent.artifact.body || {}, fields.volume) : ''}</section>`;
}

// The combined text is a compatibility view of the same outline, not another draft.
function outlineContent(text, other) {
  const segments = other.story_segments;
  const prose = value => value ? '<div class="prose">' + esc(value) + '</div>' : '';
  if (!Array.isArray(segments) || !segments.length ||
      !segments.every(s => typeof s?.story === 'string' && s.story.trim())) return prose(text);
  const whole = rows => rows.map(s => s.story.trim()).join('\n\n');
  const combined = whole(segments);
  const blocks = segments.map((s, i) => {
    const volumes = Array.isArray(s.volume_indices) ? s.volume_indices.join('、') : '';
    return '<section><h4>' + esc(s.title || '阶段 ' + (i+1)) + '</h4>'
      + (volumes ? '<p class="muted">第' + esc(volumes) + '卷</p>' : '')
      + prose(s.story) + '</section>';
  }).join('');
  const extraSegments = segments.map(({title, story, volume_indices, ...extra}, index) =>
    Object.keys(extra).some(k => k !== 'id' && !k.endsWith('_ids')) ? {title: title || '阶段 ' + (index+1), ...extra} : null
  ).filter(Boolean);
  if (extraSegments.length) other.story_segments = extraSegments;
  else delete other.story_segments;
  if (Array.isArray(other.volume_roadmap)) {
    other.volume_roadmap = other.volume_roadmap.map((route, i) => {
      if (typeof route?.story !== 'string' || !route.story.trim()) return route;
      const assigned = segments.filter(s => Array.isArray(s.volume_indices) &&
        s.volume_indices.some(n => String(n) === String(route.volume_index ?? i+1)));
      if (route.story.trim() !== whole(assigned)) return route;
      const {story, ...metadata} = route;
      return metadata;
    });
  }
  if (typeof text === 'string' && text.trim() && text.trim() !== combined) {
    return prose(text) + '<details class="details"><summary>原稿阶段资料</summary>' + blocks + '</details>';
  }
  return blocks;
}

function authorWorldNotes(data, names) {
  const secrets = Array.isArray(data.world_secrets) ? data.world_secrets : [];
  const knowledge = Array.isArray(data.secret_knowledge) ? data.secret_knowledge : [];
  if (!secrets.length && !knowledge.length) return '';
  const titles = new Map((data.world_cards || []).map(c => [c.id, c.title || c.name]));
  const rows = id => knowledge.filter(row => row.secret_id === id).map(row => {
    const name = names.get(row.character_id) || row.character_id;
    return `<h4>${esc(name)}的知情范围</h4>${definitionList(row, {knowledge:'已知内容', source:'获知途径'})}`;
  }).join('');
  const notes = secrets.map(secret => {
    const world = titles.get(secret.world_id) || secret.world_id;
    return `<section class="design-card"><h3>${esc(world)} · ${esc(secret.id)}</h3>
      ${definitionList(secret, {truth:'危机真相', signs:'可察觉的迹象', condition:'发展或发现条件', known_by:'知情身份'})}
      ${rows(secret.id)}</section>`;
  }).join('');
  return `<details class="details" data-author-world-notes>
    <summary>仅作者可见 · 危机真相与人物知情范围（${secrets.length}）</summary>
    ${notes}</details>`;
}

function chapterReveals(splits, volume, cards) {
  const pending = splits.filter(row => Array.isArray(row?.world_reveals) && row.world_reveals.length);
  if (!pending.length) return '';
  const names = new Map();
  for (const card of cards || []) {
    if (card.kind !== 'character' || !card.body?.name) continue;
    // When an older ID has had two names, keep the ID instead of guessing the historical name.
    const id = card.card_id || card.body.id;
    names.set(id, names.has(id) && names.get(id) !== card.body.name ? id : card.body.name);
  }
  for (const c of volume.volume_l2_cast || []) if (c.id && c.name) names.set(c.id, c.name);
  return `<details class="details" data-author-world-reveals>
    <summary>仅作者可见 · 各章隐情揭示计划（${pending.length} 章）</summary>
    ${pending.map(row => `<section class="design-card"><h4>第 ${esc(row.chapter_index)} 章</h4>
      ${row.world_reveals.map(reveal => {
        const id = reveal.character_id;
        const who = id === 'reader' ? '仅读者获知' : (names.get(id) || id) + '获知';
        return `<strong>${esc(who)} · ${esc(reveal.secret_id)}</strong>`
          + definitionList(reveal, {knowledge:'新获知的部分', source:'消息来源或证据'});
      }).join('')}</section>`).join('')}</details>`;
}

// The pre-outline cast is a snapshot. Use its names, even when later cards have changed.
function openingDesign(data, expanded = false, authorReview = false) {
  if (!data) return '';
  const names = new Map(Object.entries(data.names || {}));
  for (const c of data.character_cards || []) names.set(c.id || c.card_id || c.character_id, c.name);
  const group = (label, rows, draw) => {
    if (!Array.isArray(rows)) return '';
    return `<details class="details" ${expanded ? 'open' : ''}><summary>${label}（${rows.length}）</summary>
      ${rows.map(draw).join('') || '<p class="muted">暂无记录</p>'}</details>`;
  };
  const relation = row => {
    const {character_id, asymmetric_relations, ...other} = row;
    const from = names.get(character_id) || row.character_name || character_id || row.source_id || '';
    const edges = Array.isArray(asymmetric_relations) ? asymmetric_relations : [];
    const extra = Object.keys(other).length ? readable(other) : '';
    return `<section class="design-card"><h3>${esc(from)}</h3>${edges.map(edge => {
      const {target_name, target_id, ...facts} = edge;
      const to = target_name || names.get(target_id) || target_id || '';
      return `<h4>${esc(from)} 对 ${esc(to)}</h4>${namedFields(facts, relationFields)}`;
    }).join('')}${extra}</section>`;
  };
  const synopsis = data.world_outline
    ? `<section class="design-card"><h4>世界总纲</h4><div class="prose">${esc(data.world_outline)}</div></section>` : '';
  const world = data.world_outline || data.world_secrets || data.world_cards?.some(c => c.public_crisis)
    ? '世界专项卡' : '世界设计';
  return synopsis + group(world, data.world_cards, body => scopeArtifact({kind:'world', body}))
    + (authorReview ? authorWorldNotes(data, names) : '')
    + group('人物设计', data.character_cards, body => scopeArtifact({kind:'character', body}))
    + group('初始人物关系', data.character_relations, relation);
}

function scopeArtifact(member, authorReview = false, cards = []) {
  const {kind, body} = member;
  const {title, name, text, ...other} = body;
  const opening = kind === 'plot' ? openingDesign(other.opening_design, false, authorReview) : '';
  // Confidential facts are rendered only by the author's review section above.
  delete other.opening_design;
  delete other.world_secrets;
  delete other.secret_knowledge;
  delete other.world_development;
  const future = kind === 'world' && authorReview ? definitionList(body, {world_development:'后续世界发展'}) : '';
  const development = kind === 'character' ? characterOutline(other.character_outline) : '';
  if (development) delete other.character_outline;
  let reveals = '';
  if (kind === 'volume' && Array.isArray(other.chapter_splits)) {
    if (authorReview) reveals = chapterReveals(other.chapter_splits, body, cards);
    other.chapter_splits = other.chapter_splits.map(row => {
      if (!row?.world_reveals) return row;
      const {world_reveals, ...remaining} = row;
      return remaining;
    });
  }
  if (kind === 'volume' && Array.isArray(other.detailed_chapters)) {
    other.detailed_chapters = other.detailed_chapters.map(chapter => {
      if (typeof chapter?.event_progression !== 'string') return chapter;
      const paragraphs = chapter.event_progression.split(/\n\s*\n|(?<=[。！？])；/u);
      return paragraphs.length > 1 ? {...chapter, event_progression: paragraphs} : chapter;
    });
  }
  const schedule = kind === 'volume' ? volumeSchedule(title, other, authorReview) : '';
  const mainText = kind === 'plot' ? outlineContent(text, other)
    : text ? '<div class="prose">' + esc(text) + '</div>' : '';
  for (const key of Object.keys(fields[kind])) delete other[key];
  return (opening ? `<section class="design-card"><h3>大纲采用的开篇设定</h3>${opening}</section>` : '')
    + `<section class="design-card">
    <p class="muted">${scopeName(kind)}</p><h3>${esc(title || name || member.key || scopeName(kind))}</h3>
    ${mainText}
    ${definitionList(body, fields[kind])}
    ${future}
    ${development}
    ${schedule}
    ${reveals}
    ${Object.keys(other).length ? `<details class="details"><summary>更多${scopeName(kind)}字段</summary>${readable(other)}</details>` : ''}
    </section>`;
}

export function approvedChapter(chapter) {
  if (!chapter) return '';
  const body = chapter.body || chapter.chapter?.body;
  if (!body?.title && !chapter.title) return '';
  return `<details class="details" open><summary>本章已批准章纲</summary>
    ${body ? scopeArtifact({kind:'chapter',body}) : `<p>${esc(chapter.title)}</p>`}</details>`;
}

export function chapterOutline(chapter, events = [], direction = {}) {
  if (!chapter?.body) return '';
  const choice = definitionList(direction, {conflict:'本章矛盾', choice:'人物选择', cost:'选择代价'});
  return scopeArtifact({kind:'chapter',body:chapter.body})
    + (choice ? `<section class="design-card"><h3>本章关键选择</h3>${choice}</section>` : '')
    + (events.length ? `<section><h3>本章计划推进的事件</h3>${events.map(event =>
      `<div class="design-card">${definitionList(event, eventFields)}</div>`).join('')}</section>` : '');
}

export function planArtifacts(output, {authorReview = false, cards = []} = {}) {
  if (output?.proposal) return `<div class="prose">${esc(output.proposal)}</div>`;
  if (output?.contract) return readable(output.contract);
  if (output?.opening_design) return openingDesign(output.opening_design, true, authorReview);
  const members = output?.members;
  if (!Array.isArray(members)) return '';
  return members.filter(member => fields[member?.kind] && member.body)
    .map(member => scopeArtifact(member, authorReview, cards)).join('');
}
