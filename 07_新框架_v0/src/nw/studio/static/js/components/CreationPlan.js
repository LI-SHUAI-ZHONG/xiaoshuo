import {enc} from '../api.js';
import {esc} from '../ui.js';
import {lengthSummary} from './LengthPlan.js';
import {slotName} from './WizardStep.js';

const stageNames = {
  book_outline:'开篇设定与大纲', story_cards:'人物大纲与世界发展',
  volume_outline:'写卷纲', chapter_card:'写章节卡', draft_chapter:'写正文', review_and_update:'审稿、更新',
};
const scopeNames = {book:'全书', volume:'卷纲', chapter:'章场', scene:'场景'};
const stages = (keys = []) => keys.map(key => stageNames[key]).filter(Boolean).join('、');
const location = ({scope, stage, scope_name}) =>
  [scope_name || scopeNames[scope], stageNames[stage]].filter(Boolean).join(' · ');

function methodLink(method) {
  const label = esc(method.title || method.id);
  return `<a class="text-link" href="#/kb/items?method=${esc(enc(method.id))}&amp;version=${esc(enc(method.version))}">${label} · v${esc(method.version)}</a>`;
}

function typeDetails(row) {
  const label = `${esc(row.name || row.id)} <span class="muted"> ·
    ${row.version ? `知识库 v${esc(row.version)}` : '步骤原有定义'}</span>`;
  return row.definition ? `<details class="details"><summary>${label}</summary>
    <p class="prose">${esc(row.definition)}</p></details>` : `<p>${label}</p>`;
}

function preferenceDetails(row) {
  const source = row.source_ref || {};
  const locator = [source.file, source.section || (source.original_line ? `原行 ${source.original_line}` : '')]
    .filter(Boolean).join(' · ');
  return `<details class="details"><summary>${esc(slotName(row.slot))} · ${esc(row.name || row.id)}</summary>
    <p class="muted">本书参考${stages(row.stages) ? ` · ${esc(stages(row.stages))}` : ''}</p>
    ${row.meaning ? `<p class="prose">${esc(row.meaning)}</p>` : ''}
    ${locator ? `<p class="muted">来源　${esc(locator)}</p>` : ''}</details>`;
}

export function creationPlan(plan, wizard) {
  const {types, preferences, references, recommendations, preference_interactions: interactions} = plan;
  const length = lengthSummary(wizard);
  const preferenceNames = new Map(preferences.map(row => [row.key, row.name || row.id]));
  return `<div class="section-head"><h3>立项方案</h3>
    <span class="tag">${plan.mode === 'auto' ? 'AI 自动' : '人工选择'}</span></div>
    <section class="card stack">
      <h4>所选类型与知识版本</h4>
      ${types.map(typeDetails).join('')}
      ${length ? `<dl class="selection-summary">${length}</dl>` : ''}
      ${plan.mode === 'manual' && !preferences.length ? '<p class="muted">未勾选创作偏好，具体方案由各制作步骤设计。</p>' : ''}
    </section>
    ${plan.constraints ? `<section class="method-section stack"><h4>作者硬约束</h4>
      <p class="prose">${esc(plan.constraints)}</p></section>` : ''}
    ${preferences.length ? `<section class="method-section"><h4>创作偏好</h4>
      <p class="muted">由负责步骤按本书需要判断采用方式。</p>
      ${preferences.map(preferenceDetails).join('')}
      ${interactions.map(row => `<div class="details"><h5>${row.keys.map(key => esc(preferenceNames.get(key) || key)).join('、')}</h5>
        <p class="muted">${esc(stages(row.stages))}</p><p>${esc(row.guidance)}</p></div>`).join('')}
    </section>` : ''}
    ${references.length ? `<section class="method-section stack"><h4>作者勾选的参考方法</h4>
      ${references.map(row => `<div><p>${esc(slotName(row.slot))} · ${methodLink(row)}</p>
        <p class="muted">${esc(row.uses.map(use => use.conditions?.length
          ? location(use) + '（' + use.conditions.join('、') + '）' : location(use)).join('、'))}</p></div>`).join('')}
    </section>` : ''}
    ${recommendations.length ? `<section class="method-section stack"><h4>AI 自动推荐候选</h4>
      <p class="muted">这里记录立项时核定的候选版本。模型在相应步骤按需参考。</p>
      ${recommendations.map(row => `<div><p><strong>${esc(slotName(row.slot))}</strong> · ${esc(location(row))}</p>
        <p>${row.candidates.map(methodLink).join('、')}</p></div>`).join('')}
    </section>` : ''}`;
}
