import {esc, readable} from '../ui.js';

const scopes = {book:'全书', volume:'卷纲', chapter:'章节卡', scene:'场景', replan:'改案', world:'世界卡', character:'人物卡', plot:'剧情卡', promise:'伏笔/承诺卡'};
const fields = {
  world:{rule:'世界规则', limits:'适用限制与代价', visibility:'可见范围'},
  character:{role:'身份', want:'核心欲望', goal:'核心目标', independent_goal:'角色独立目标',
    creation_reason:'建卡依据', traits:'特征与习惯', background:'关键背景经历', behavior:'立场与压力反应', voice:'声线与口吻',
    capabilities:'能力与边界', boundaries:'知情与隐私边界', limits:'局限与代价', visibility:'可见范围', casting:'出场与身份配置'},
  plot:{premise:'剧情前提', conflict:'核心冲突', choice:'关键选择', cost:'代价', consequence:'后果', ending_direction:'收束方向'},
  promise:{plant:'埋设方式', expectation:'读者预期', payoff:'回收安排'},
  volume:{goal:'阶段目标', turn:'卷末转折', ending_direction:'卷末交接'},
  chapter:{goal:'本章目标', consequence:'章末变化', reader_promise:'读者期待'},
  scene:{goal:'本场目标', location:'地点', story_time:'故事时间',
    pov:'视角人物', characters:'在场人物', character_goals:'在场人物目标',
    entering_state:'进入状态', conflict:'本场冲突', choice:'人物选择', planned_result:'本场结果',
    allowed_disclosure:'可披露的信息'},
};
const eventFields = {goal:'事件目标', setting:'发生处境', obstacle:'阻碍', completion_condition:'完成条件'};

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

function scopeArtifact(member) {
  const {kind, body} = member;
  const {title, name, text, ...other} = body;
  if (kind === 'volume' && Array.isArray(other.detailed_chapters)) {
    other.detailed_chapters = other.detailed_chapters.map(chapter => {
      if (typeof chapter?.event_progression !== 'string') return chapter;
      const paragraphs = chapter.event_progression.split(/\n\s*\n|(?<=[。！？])；/u);
      return paragraphs.length > 1 ? {...chapter, event_progression: paragraphs} : chapter;
    });
  }
  for (const key of Object.keys(fields[kind])) delete other[key];
  return `<section class="design-card">
    <p class="muted">${scopeName(kind)}</p><h3>${esc(title || name || member.key || scopeName(kind))}</h3>
    ${text ? `<div class="prose">${esc(text)}</div>` : ''}
    ${definitionList(body, fields[kind])}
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

export function planArtifacts(output) {
  const members = output?.members;
  if (!Array.isArray(members)) return '';
  return members.filter(member => fields[member?.kind] && member.body).map(scopeArtifact).join('');
}
