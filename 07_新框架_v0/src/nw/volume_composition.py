"""Author one volume subplot per call, then weave its passages into the volume's timeline."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Any, Callable

from nw.cast_planning import FORMAL_CAST, STAGE_GUIDE
from nw.chapter_planning import CHAPTER_ALLOCATION
from nw.story_threads import ids, normalize_sub_arcs

Row = dict[str, Any]

ARC_TASK = (
    '接过本卷总体安排，完成指定这一条支线在本卷的全部剧情。'
    '交一份按发展先后分段、连起来可直接阅读的故事大纲，写到事情了结或本卷实际停下的地方。'
    '保留主角自身进度和已有的卷末结果。章号由后面的全卷统筹分配。\n'
    '返回 JSON，id 和 title 沿用指定支线。passages 数组每段用 story 写实际经过，'
    'phase 标明这段进展，pace 标明详略与节奏，相关人物、事件、主角事件和场外行动分别用 '
    'cast_ids、event_ids、main_event_ids、thread_ids 引用原编号。'
    'resolution 写这一卷的实际结果和去向，arc_status 写收束或跨卷延续。'
    '可附 protagonist_benefit 记录对主角的影响。若需新增或补全正式人物，附 volume_l2_cast。' + FORMAL_CAST
)

ARRANGE_TASK = (
    '用主角在本卷的经历和各条支线原稿统筹整卷。按剧情和节奏把各段放到具体章节，'
    '主角独处、成长或处理自己的事可以单独占章。支线可中断、跨章、同章交会。'
    '返回 JSON。volume_stages 按先后写定稿卷纲，各段含 title、chapter_range（连续的全书章号）、'
    'protagonist_journey（整合后的阶段经过）、caused_by_prev、cost_and_shift 及本段人物事件。'
    '保留本段用到的世界条件和引用。ending_shift 写卷末结果。'
    '整卷排期用 arc_schedule 数组，每项为 {"passage_id":"所给段落编号","chapters":[全书章号]}，'
    '排完全部支线段落，章节用整数逐个列出。同一章可以分到多段。'
    '另用 chapter_splits 连续交付从卷首起的首批分章，最多八章，后续按本次排期续分。'
    + CHAPTER_ALLOCATION + '分章要把分给这章的经过和实际变化交给章纲作者。'
    '按需附 pacing_table（chapter_range、tension_level、beat_role）和 volume_l2_cast。'
    + STAGE_GUIDE
)


def _render(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


def _clean(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _light(row: Row) -> Row:
    return {k: v for k, v in row.items() if k not in ('story', 'passages', 'chapters', 'chapter_range')}


def _references(row: Row) -> set[str]:
    return {ref for key in ('event_ids', 'main_event_ids', 'cast_ids', 'thread_ids') for ref in ids(row.get(key))}


def _setup(volume: Row) -> Row:
    return {k: volume[k] for k in ('title', 'goal', 'opening_situation', 'ending_shift', 'volume_stages',
            'volume_l2_cast', 'background_event_ids', 'pacing_table', 'volume_promises') if volume.get(k)}


def continuing_arcs(cards: list[Row], volume: int, before: int) -> list[Row]:
    """Only unclosed plans can propose a local continuation. Actual chapters take precedence."""
    from nw.story_threads import actual_arc_history

    previous = next((c['body'] for c in cards if c.get('card_id') == f'volume_{volume - 1}'), {})
    notes = []
    for arc in normalize_sub_arcs(previous.get('sub_arcs')):
        if arc.get('status') not in ('跨卷延续', '未完', '延续', 'ongoing', 'continuing'):
            continue
        note = {'id': arc['id'], 'title': arc['title'], '上卷原定进度': arc.get('resolution', '')}
        if actual := actual_arc_history(cards, [arc], before=before):
            note['定稿实况'] = actual
        notes.append(note)
    return notes


def include_continuations(book: Row, notes: list[Row]) -> Row:
    """An ID-only choice recovers the title without rescheduling last volume's events."""
    if not notes:
        return book
    catalog = normalize_sub_arcs(book.get('sub_arcs'))
    known = {a['id'] for a in catalog}
    catalog.extend({'id': n['id'], 'title': n['title']} for n in notes if n['id'] not in known)
    return {**book, 'sub_arcs': catalog}



def composition_brief(payload: Row) -> str:
    from nw.substep_pipeline import compile_sub3a_briefing
    parts = [compile_sub3a_briefing(payload), '## 本卷总体安排（含已采纳的修改）', _render(payload['volume_setup'])]
    if target := payload.get('arc_to_write'):
        parts.extend(['## 本次只制作这条支线', _render(target)])
        if links := payload.get('related_arcs'):
            parts.extend(['## 与本线有关的其他支线进展', _render(links)])
    else:
        parts.append('## 各支线完整原稿与待分配的段落编号')
        for arc in payload['completed_arcs']:
            parts.append(_render(arc))
    return '\n\n'.join(parts)


def complete_arc(seed: Row, result: Row) -> Row:
    """The numbered passages own the text. Derive the reading copy without a second rewrite."""
    if not isinstance(result, dict) or result.get('id') != seed['id']:
        raise ValueError(f"本次只交付支线 {seed['id']}，请沿用原编号。")
    raw = result.get('passages')
    if not isinstance(raw, list) or not raw or not _clean(result.get('resolution')):
        raise ValueError('请用 passages 交付本卷支线原文，resolution 写这一卷实际达到的结果。')
    parts = []
    for i, part in enumerate(raw, 1):
        if not isinstance(part, dict) or not _clean(part.get('story')):
            raise ValueError(f'支线第{i}段缺少 story 原文。')
        if not _clean(part.get('phase')) or not _clean(part.get('pace')):
            raise ValueError(f'请给支线第{i}段标出进展 phase 和详略 pace，供分章时沿用。')
        passage = {**part, 'id': f"{seed['id']}.{i}"}
        passage.pop('chapters', None)
        parts.append(passage)
    status = _clean(result.get('arc_status') or result.get('status'))
    if status not in ('收束', '跨卷延续'):
        raise ValueError('请用 arc_status 标明本卷收束或跨卷延续，便于下卷接续。')
    extra = {key: result[key] for key in ('resolution', 'protagonist_benefit', 'pace') if result.get(key)}
    arc = {**_light(seed), **extra, 'status': status, 'passages': parts}
    if seed.get('title') in (None, seed['id']) and _clean(result.get('title')):
        arc['title'] = result['title']
    arc['story'] = '\n\n'.join(p['story'].strip() for p in parts)
    for key in ('cast_ids', 'event_ids', 'main_event_ids', 'thread_ids'):
        linked = ids([*ids(seed.get(key)), *ids(result.get(key)), *(s for p in parts for s in ids(p.get(key)))])
        if linked:
            arc[key] = linked
    return normalize_sub_arcs([arc])[0]


def _with_cast(known: list[Row], result: Row) -> list[Row]:
    added = result.get('volume_l2_cast') or []
    if not isinstance(added, list) or any(not isinstance(r, dict) or not _clean(r.get('id'))
                                           or not _clean(r.get('name')) for r in added):
        raise ValueError('新增人物请给出 volume_l2_cast 数组，沿用原编号和可辨称谓。')
    return [*known, *(p for p in added if p not in known)]


def scheduled_arcs(complete: list[Row], schedule: Any, start: int, end: int) -> list[Row]:
    """One authoritative placement per passage, allowing gaps and overlapping threads."""
    arcs = deepcopy(complete)
    parts = {p['id']: p for a in arcs for p in a['passages']}
    if not isinstance(schedule, list):
        raise ValueError('请在 arc_schedule 中列出支线各段的全书章号。')
    for row in schedule:
        key = _clean(row.get('passage_id')) if isinstance(row, dict) else ''
        if key not in parts or 'chapters' in parts[key]:
            raise ValueError(f'请核对支线段 {key}，每段在 arc_schedule 中只分配一次。')
        numbers = row.get('chapters')
        if not isinstance(numbers, list) or not numbers or any(
                type(n) is not int or not start <= n <= end for n in numbers):
            raise ValueError(f'{key} 的 chapters 应列出第{start}到第{end}章内的全书章号。')
        parts[key]['chapters'] = sorted(set(numbers))
    if missing := [k for k, p in parts.items() if not p.get('chapters')]:
        raise ValueError('以下支线段还没有安排到章节　' + '、'.join(missing))
    for arc in arcs:
        numbers = sorted({n for p in arc['passages'] for n in p['chapters']})
        arc.update(chapters=numbers, chapter_range=f'{numbers[0]}-{numbers[-1]}')
    return arcs


def arrange_volume(setup: Row, complete: list[Row], result: Row, start: int) -> Row:
    from nw.workflow_v2 import _parse_chapter_bounds
    from nw.volume_handoff import bind_arc_allocations, validate_allocations
    if not isinstance(result, dict) or not isinstance(result.get('volume_stages'), list) or not result['volume_stages']:
        raise ValueError('请把本卷各条经历合入定稿 volume_stages。')
    expected = start
    for stage in result['volume_stages']:
        if not isinstance(stage, dict) or not _clean(stage.get('protagonist_journey')):
            raise ValueError('请写出统筹后的阶段经过 protagonist_journey。')
        lo, hi = _parse_chapter_bounds(stage, 0)
        if lo != expected or hi < lo:
            raise ValueError(f'卷纲各阶段应连续，此段请从全书第{expected}章开始。')
        expected = hi + 1
    arcs = scheduled_arcs(complete, result.get('arc_schedule'), start, expected - 1)
    splits = result.get('chapter_splits')
    validate_allocations(splits, start=start, end=expected - 1)
    if not splits or [r['chapter_index'] for r in splits] != list(range(start, start + len(splits))):
        raise ValueError(f'请从第{start}章起连续交付首批分章。')
    # Never send an earlier full-volume text or old stage windows beside the new allocation.
    merged = {k: deepcopy(v) for k, v in setup.items() if k not in (
        'text', 'volume_arcs', 'sub_arcs', 'volume_sub_arcs', 'volume_stages', 'chapter_splits',
        'chapter_roadmap', 'detailed_chapters', 'chapter_outline_summary', 'pacing_table')}
    for k in ('volume_stages', 'ending_shift', 'pacing_table', 'volume_promises', 'background_event_ids'):
        if k in result:
            merged[k] = deepcopy(result[k])
    if setup.get('pacing_table') and 'pacing_table' not in result:
        original = [_parse_chapter_bounds(s, 0) for s in setup.get('volume_stages', ())]
        if original == [_parse_chapter_bounds(s, 0) for s in result['volume_stages']]:
            merged['pacing_table'] = deepcopy(setup['pacing_table'])
    merged['sub_arcs'] = arcs
    people = _with_cast(merged.get('volume_l2_cast') or [], result)
    if people:
        merged['volume_l2_cast'] = people
    merged['chapter_splits'] = bind_arc_allocations(
        merged, deepcopy(splits), strict=True, require_chapter_tags=True)
    return merged


def compose_volume(calls: Any, payload: Row, setup: Row, validate: Callable[[Row], None]) -> Row:
    """Freeze each authored subplot independently, then assign the whole volume once."""
    from nw.workflow_v2 import _run_json_step
    from nw.world_handoff import REVEAL_TASK

    key = f"sixstep:volume_outline:{payload['volume_index']}"
    start = payload['start_chapter']
    seeds = setup['sub_arcs']
    people = list(setup.get('volume_l2_cast') or [])
    completed = []
    # The volume plan already selected the arcs. Keep the book passage, not a second set of plans.
    source = {**payload, 'book_outline': {k: v for k, v in payload['book_outline'].items() if k != 'sub_arcs'}}
    common = dict(step_id='volume_outline', max_kb_lookups=1, briefing_compiler=composition_brief,
                  include_stage_handoff=False, include_corpus_refs=False)
    for number, seed in enumerate(seeds, 1):
        focus = _references(seed)
        linked = [_light(a) for a in [*completed, *seeds[number:]] if focus & _references(a)]
        target = _light(seed)
        if seed.get('story'):
            target['story'] = seed['story']
        context = {**source, 'volume_setup': {**_setup(setup), 'volume_l2_cast': people},
                   'arc_to_write': target, 'related_arcs': linked}
        if 'previous_arc_notes' in context:
            context['previous_arc_notes'] = [n for n in context['previous_arc_notes'] if n['id'] == seed['id']]
        # The volume cast can include many future participants. Select the named people and
        # protagonist when the seed explicitly binds them. Additional parties remain in the setup.
        if refs := ids(seed.get('cast_ids')):
            context['character_cards'] = [p for p in source.get('character_cards') or ()
                                          if (p.get('id') or p.get('card_id')) in refs
                                          or p.get('character_tier') == 'protagonist'
                                          or p.get('name') == source['book_outline'].get('protagonist_name')]
        def check_arc(data: Row) -> None:
            complete_arc(seed, data)
            _with_cast(people, data)

        response = _run_json_step(calls, f'{key}:arc:{number}', ARC_TASK, context, check_arc,
                                  'sixstep-volume-arc-v1', **common)
        people = _with_cast(people, response)
        completed.append(complete_arc(seed, response))
    draft = {**setup, 'volume_l2_cast': people}
    arrange = {**source, 'volume_setup': _setup(draft),
               'completed_arcs': [{k: v for k, v in arc.items() if k != 'story'} for arc in completed]}

    def check_schedule(data: Row) -> None:
        validate(arrange_volume(draft, completed, data, start))

    reveal = REVEAL_TASK if (payload.get('author_world') or {}).get('world_secrets') else ''
    result = _run_json_step(calls, key + ':arrange', ARRANGE_TASK + reveal, arrange, check_schedule,
                            'sixstep-volume-arrange-v1', **common)
    final = arrange_volume(draft, completed, result, start)
    validate(final)
    return final
