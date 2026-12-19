import {esc, readable} from '../ui.js';

const tags = {
  phase:'阶段', pace:'节奏', sub_arc_ids:'支线', arc_passage_ids:'剧情段',
  main_event_ids:'主角事件', event_ids:'事件', cast_ids:'关联人物', thread_ids:'场外行动', time_id:'时期',
};
const arcLabels = {
  chapters:'所分章节', chapter_range:'章节范围', kind:'类型', ...tags,
  trigger_and_person:'卷入缘由', foreshadow_and_conflict:'变化与转折',
  protagonist_benefit:'对主角的影响', resolution:'本卷收场', main_line_return:'后续影响',
  status:'进度', volume_indices:'所在卷', drift_check:'与主线的联系',
};
const splitLabels = {
  ...tags, entering_state:'起点', mission:'本章剧情', story:'分配原文',
  key_turn:'转向', ending_change:'变化', handoff_to_next:'后续承接', hook_or_foreshadow:'伏笔',
  event_conditions:'条件', present_cast_ids:'在场人物',
};

const list = value => Array.isArray(value) ? value.filter(v => v && typeof v === 'object') : [];
const detail = (row, labels) => Object.entries(labels).flatMap(([key, label]) => {
  const raw = row[key];
  const text = Array.isArray(raw) ? raw.join('、') : typeof raw === 'string' ? raw.trim() : '';
  return text ? [label + '　' + text] : [];
});

// Keep a single ordered view of the authored paragraphs and their chapter assignment for display and download.
function arcBlock(arc) {
  const passages = list(arc.passages);
  const story = arc.story || arc.progression || '';
  const sameStory = passages.map(p => p.story || '').join('').replace(/\s/g,'') === String(story).replace(/\s/g,'');
  const rows = [];
  const index = [];
  if (story && !sameStory) rows.push(story);
  for (const p of passages) {
    const position = Array.isArray(p.chapters) && p.chapters.length ? '第 ' + p.chapters.join('、') + ' 章' : '';
    const heading = [p.id, position, ...detail(p, tags)].filter(Boolean).join(' · ');
    index.push(heading);
    rows.push(heading);
    if (p.story) rows.push(p.story);
  }
  const info = detail(arc, arcLabels);
  if (arc.progression && story !== arc.progression) info.push('支线发展　' + arc.progression);
  rows.push(...info);
  // Keep the original continuous text intact for reuse, with its index immediately below.
  const exportRows = sameStory && story ? [story, '', ...index, ...info] : rows;
  return {name:[arc.id, arc.title].filter(Boolean).join(' · '), rows, exportRows};
}

function splitBlock(row, chapter) {
  const name = ['第' + row.chapter_index + '章', row.title].filter(Boolean).join('　');
  const rows = detail(row, splitLabels);
  if (chapter) {
    const links = {present_cast_ids:'章纲在场人物'};
    if (!row.main_event_ids?.length) links.main_event_ids = '章纲主角事件';
    if (!row.time_id) links.time_id = '章纲时期';
    rows.push(...detail(chapter, links));
  }
  return {name, rows};
}

function scheduleBlock(row) {
  return {name:row.passage_id, rows:detail(row, {chapters:'所分章节', ...tags})};
}

function group(title, blocks) {
  const html = blocks.map(({name,rows}) =>
    '<section class="design-card"><h4>' + esc(name) + '</h4>' +
    rows.map(line => '<div class="prose">' + esc(line) + '</div>').join('') + '</section>').join('');
  const text = blocks.map(({name,rows,exportRows}) => [name, ...(exportRows || rows)].join('\n')).join('\n\n');
  return {html:'<details class="details" open><summary>' + esc(title) + '（' + blocks.length +
    '）</summary>' + html + '</details>', text:title + '\n\n' + text};
}

function take(rows, represented) {
  return rows.map(row => Object.fromEntries(Object.entries(row).filter(([key]) =>
    !represented.includes(key)))).filter(row => Object.keys(row).length > 0);
}

export function volumeSchedule(title, other, authorReview) {
  const arcs = list(other.sub_arcs);
  const schedule = list(other.arc_schedule);
  const splits = list(other.chapter_splits);
  const sections = [];
  const extras = [];
  const consume = (key, label, rows, draw, fields) => {
    if (!rows.length || rows.length !== other[key].length) return;
    sections.push(group(label, rows.map(draw)));
    const rest = take(rows, fields);
    if (rest.length) extras.push(readable(rest));
    delete other[key];
  };
  if (arcs.some(arc => arc.story || arc.passages?.length || arc.chapters?.length)) {
    consume('sub_arcs', '本卷支线原文与排期', arcs, arcBlock,
      ['id', 'title', 'story', 'passages', 'progression', ...Object.keys(arcLabels)]);
  }
  consume('arc_schedule', '支线段落分配', schedule, scheduleBlock, ['passage_id', 'chapters', ...Object.keys(tags)]);
  if (sections.length || splits.some(s => s.phase || s.pace || s.arc_passage_ids?.length)) {
    const chapters = new Map(list(other.detailed_chapters).map(c => [c.chapter_index, c]));
    consume('chapter_splits', '分章剧情与节奏', splits, row => splitBlock(row, chapters.get(row.chapter_index)),
      ['chapter_index', 'title', ...Object.keys(splitLabels)]);
  }
  if (!sections.length) return '';
  let link = '';
  if (authorReview) {
    const name = String(title || '卷纲').replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').slice(0,80);
    const content = [title || '卷纲', ...sections.map(s => s.text)].join('\n\n');
    link = '<a class="secondary" download="' + esc(name) +
      '-支线与分章安排.txt" href="data:text/plain;charset=utf-8,' + encodeURIComponent(content) +
      '">导出支线与分章安排</a>';
  }
  return link + sections.map(s => s.html).join('') +
    (extras.length ? '<details class="details"><summary>其他分配资料</summary>' + extras.join('') + '</details>' : '');
}
