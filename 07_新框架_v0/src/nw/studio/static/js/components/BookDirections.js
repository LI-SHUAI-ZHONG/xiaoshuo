import {api, enc} from '../api.js';
import {$, busy, drawer, esc, toast} from '../ui.js';

const fields = [
  ['opening_hook', '开篇与黄金三章钩子'],
  ['protagonist', '主角处境'],
  ['goal', '主角目标'],
  ['conflict', '核心矛盾'],
  ['story_arcs', '全书阶段因果路线'],
  ['protagonist_arc', '主角核心弧光'],
  ['world_premise', '世界前提'],
  ['design_needs', '所需世界规则与人物条件'],
  ['long_term_drive', '长篇推进'],
  ['type_fit', '类型依据'],
  ['author_fit', '立项要求落实'],
];

function cards(candidates, selectedId = null, choosing = false) {
  return `<div class="direction-grid">${candidates.map((candidate, index) => {
    const selected = candidate.id === selectedId;
    const plainText = typeof candidate.text === 'string';
    const title = plainText ? (candidates.length > 1 ? `采用立项方向 ${index + 1}` : '采用这个立项方向') : esc(candidate.title);
    const inputId = `direction-choice-${index}`;
    const textId = `${inputId}-text`;
    const badge = selected ? '<span class="tag green">已选定</span>' : '';
    const heading = choosing
      ? `<label class="row direction-choice" for="${inputId}"><input type="radio" name="root"
          id="${inputId}" value="${esc(candidate.id)}" ${plainText ? `aria-describedby="${textId}"` : ''} required><strong>${title}</strong></label>`
      : (plainText ? badge : `<div class="row spread direction-title"><h3>${title}</h3>${badge}</div>`);
    const content = plainText
      ? `<div class="direction-premise" ${choosing ? `id="${textId}"` : ''} style="white-space:pre-wrap">${esc(candidate.text)}</div>`
      : `<p class="direction-premise">${esc(candidate.premise)}</p>
        <dl>${fields.filter(([field]) => candidate[field]).map(([field, label]) =>
          `<div><dt>${label}</dt><dd>${esc(candidate[field])}</dd></div>`).join('')}</dl>`;
    return `<article class="direction-card${selected ? ' selected' : ''}">${heading}${content}</article>`;
  }).join('')}</div>`;
}

export function approvedBookDirection(direction) {
  if (!direction?.candidate) return '';
  return `<details class="details" open><summary>全书设计采用的立项方向</summary>
    ${cards([direction.candidate], direction.candidate_id)}</details>`;
}

export function renderBookDirections(editor, node, openDecision) {
  const {candidates = [], selected_id = null} = node.output || {};
  const guidance = {
    pending: '等待生成立项书。',
    running: '正在根据项目卡和你的构想撰写立项书。',
    waiting: '请核对立项书。确认后，AI 会完成全书设计，建立世界、人物和初始关系，再写大纲。',
    done: '全书设计、开篇设定和大纲沿用你确认的立项方向。',
    rejected: '已退回本轮立项方向。可在制作台重新生成立项书。',
    blocked: '立项书生成已暂停，请查看制作台提示。',
    failed: '立项书生成失败，请查看制作台提示。',
  };
  editor.innerHTML = `<h2>${esc(node.label)}</h2>
    <p class="direction-intro">${esc(guidance[node.status] || '可查看本轮立项方向和作者决定。')}</p>
    ${openDecision ? '<div class="row direction-intro"><button type="button" class="button" id="chooseBookDirection">选择立项方向</button></div>' : ''}
    ${cards(candidates, selected_id)}`;
  if (openDecision) $('#chooseBookDirection', editor).onclick = openDecision;
}

export function showBookDirectionGate(gate, {novelId, onSaved}) {
  const dialog = drawer('选择立项方向', `<form id="bookDirectionDecision" class="direction-decision">
    <fieldset><legend class="direction-intro">请选择一个立项方向，作为全书设计、世界、人物和大纲的依据。</legend>
      ${cards(gate.target.candidates, null, true)}
    </fieldset>
    <label class="field direction-intro"><span>决定理由（必填）</span>
      <textarea name="reason" rows="3" required placeholder="记录选择或退回的原因"></textarea></label>
    <div class="row wrap direction-intro">
      ${gate.actions.includes('approve') ? '<button type="submit" class="button" name="action" value="approve">确认立项，进入全书设计</button>' : ''}
      ${gate.actions.includes('reject') ? '<button type="submit" class="ghost" name="action" value="reject" formnovalidate>退回全部立项方向</button>' : ''}
    </div></form>`);
  const form = $('#bookDirectionDecision', dialog);
  form.onsubmit = event => {
    event.preventDefault();
    const button = event.submitter;
    if (!button || form.inert) return;
    const action = button.value;
    const reason = form.elements.reason.value.trim();
    const body = {action, token:gate.token, reason};
    if (action === 'approve') {
      const selected = $('input[name="root"]:checked', form);
      if (!selected) return;
      body.root = selected.value;
    }
    if (!reason) {
      toast('请填写本次决定的理由', true);
      form.elements.reason.focus();
      return;
    }
    form.inert = true;
    busy(button, async () => {
      try {
        const result = await api.post(`/novels/${enc(novelId)}/gates/${enc(gate.id)}`, body);
        if (form.isConnected) dialog.close();
        toast(result.reason || (action === 'approve' ? '已确认立项方向' : '已退回本轮立项方向'));
        await onSaved();
      } finally {
        form.inert = false;
      }
    });
  };
}
