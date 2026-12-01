import {api, enc} from '../api.js';
import {$, esc, loading, busy} from '../ui.js';

const list = items => items?.length ? '<ul>' + items.map(item => '<li>' + esc(item) + '</li>').join('') + '</ul>' : '';

export async function renderPrerequisites(ctx) {
  const root = $('#kbContent');
  root.innerHTML = loading();
  const blueprint = await api.get('/kb/step-blueprint', ctx.signal);
  if (!ctx.alive()) return;
  const steps = blueprint.steps;
  root.innerHTML = `
    <p class="notice">${blueprint.material_index_ready ? '六步资料目录已就绪。' : '本工作区尚未建立六步资料索引。'}</p>
    ${steps.map(step => `<details class="details" data-step-blueprint="${esc(step.step_id)}">
      <summary>${esc(step.title)}</summary>
      <div class="stack">
        <div><strong>读取</strong>${list(step.execution.inputs)}</div>
        <div><strong>交付</strong>${list(step.execution.deliverables)}</div>
        <div><strong>资料文件</strong><ul>${step.functional_files.map(file => `<li>
          ${esc(file.title)}${file.item_count == null ? '' : '（' + file.item_count + ' 条）'}
          <p class="muted">${esc(file.when_to_read || file.description)}</p>
        </li>`).join('')}</ul></div>
        <details><summary>使用规则</summary>${list(step.usage_rules)}</details>
        <a class="secondary" href="#/kb/search?stage=${enc(step.step_id)}">检索本步资料</a>
      </div>
    </details>`).join('')}
    <section class="card stack">
      <h3>查阅本步实际可用的资料</h3>
      <form id="stepMaterialPreview" class="stack">
        <label class="field"><span>制作步骤</span><select name="stage">
          ${steps.map(step => `<option value="${esc(step.step_id)}">${esc(step.title)}</option>`).join('')}
        </select></label>
        <label class="field"><span>当前写作任务或关键词</span><input name="brief_text" required></label>
        <button class="secondary" type="submit">查看匹配资料</button>
      </form>
      <div id="stepMaterialResults" aria-live="polite"></div>
    </section>`;
  const form = $('#stepMaterialPreview', root);
  form.onsubmit = event => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(form));
    busy(form.querySelector('button'), async () => {
      const data = await api.post('/pipeline/simulate', fields, ctx.signal);
      if (!ctx.alive()) return;
      $('#stepMaterialResults', root).innerHTML = data.sources.length
        ? data.sources.map(item => `<article class="card"><strong>${esc(item.key)}</strong>
          <p class="muted">${esc(item.source_file)}</p><p>${esc(item.excerpt)}</p></article>`).join('')
        : '<p class="muted">没有检出匹配资料。</p>';
    });
  };
}
