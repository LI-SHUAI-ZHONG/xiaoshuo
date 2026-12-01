import {api, enc} from '../api.js';
import {$, drawer, esc, loading} from '../ui.js';

export async function showProjectMethods(novelId) {
  drawer('制作资料', loading());
  try {
    const [data, blueprint] = await Promise.all([
      api.get('/novels/' + enc(novelId) + '/methods'),
      api.get('/kb/step-blueprint'),
    ]);
    const target = $('#drawerBody');
    if (!target) return;
    target.innerHTML = '<div class="stack"><h3>六步资料</h3><ul>' +
      blueprint.steps.map(step => '<li><a class="text-link" href="#/kb/search?stage=' + enc(step.step_id) +
        '">' + esc(step.title) + '</a></li>').join('') + '</ul>' +
      (data.uses?.length ? '<details><summary>历史制作资料使用记录 · ' + data.uses.length +
        ' 条</summary><pre class="raw-data">' + esc(JSON.stringify(data.uses, null, 2)) + '</pre></details>' : '') +
      '</div>';
  } catch (error) {
    const target = $('#drawerBody');
    if (target) target.innerHTML = '<p class="error">' + esc(error.message) + '</p>';
  }
}
