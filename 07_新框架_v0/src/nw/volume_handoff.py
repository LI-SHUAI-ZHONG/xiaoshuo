"""The passages assigned to a volume and the chapter allocations made from that draft."""
from __future__ import annotations

import re
from typing import Any

from nw.story_threads import for_window, ids, matching_arcs, normalize_sub_arcs

Row = dict[str, Any]


def volume_sources(book: Row, volume: int) -> tuple[list[Row], list[Row]]:
    routes = [row for i, row in enumerate(book.get('volume_roadmap') or (), 1)
              if isinstance(row, dict) and str(row.get('volume_index') or i) == str(volume)]
    segments = [row for row in book.get('story_segments') or ()
                if isinstance(row, dict) and isinstance(row.get('volume_indices'), list)
                and str(volume) in map(str, row['volume_indices'])]
    return routes, segments


def volume_passages(book: Row, volume: int) -> list[str]:
    """Use the volume's own allocation even when one story segment spans several volumes."""
    routes, segments = volume_sources(book, volume)
    lines: list[str] = []
    seen = set()
    # Distinct volume passages from older projects are still authoritative.
    original = '\n\n'.join(r['story'].strip() for r in segments if isinstance(r.get('story'), str))
    for row in [*(r for r in routes if r.get('story') != original), *segments]:
        story = row.get('story')
        if not isinstance(story, str) or not story.strip() or story.strip() in seen:
            continue
        seen.add(story.strip())
        if row in routes:
            heading = f'分给第{volume}卷的剧情原文'
        else:
            span = '、'.join(map(str, row['volume_indices']))
            heading = f"大纲 · {row.get('title') or '阶段故事'}（第{span}卷）"
            if ids := row.get('event_ids'):
                heading += ' ' + '、'.join(map(str, ids))
        lines.append(f'### {heading}\n{story.strip()}')
    return lines


def ability_tree(tree: Any) -> dict:
    """Book cards can store a mapping or its older flattened representation."""
    if isinstance(tree, dict):
        return tree
    if isinstance(tree, str):
        parts = re.split(r'(?:^|；)\s*([a-z][a-z_0-9]*)[：:]', tree)
        if len(parts) > 1 and not parts[0].strip():
            return dict(zip(parts[1::2], parts[2::2]))
    return {}


def last_chapter(stages: list[Row] | None) -> int | None:
    from nw.workflow_v2 import _parse_chapter_bounds

    spans = [_parse_chapter_bounds(row, 0)[1] for row in stages or () if isinstance(row, dict)]
    return max(spans) if spans and all(spans) else None


def chapter_allocations(story: Row, start: int, end: int) -> list[Row]:
    return [row for row in story.get('chapter_splits') or ()
            if isinstance(row, dict) and type(row.get('chapter_index')) is int
            and start <= row['chapter_index'] <= end]


def validate_allocations(rows: Any, *, start: int = 1, end: int | None = None) -> None:
    if not isinstance(rows, list):
        raise ValueError('卷内分章 chapter_splits 需要按章交付数组')
    seen = set()
    for row in rows:
        number = row.get('chapter_index') if isinstance(row, dict) else None
        if type(number) is not int or number < start or (end and number > end) or number in seen:
            raise ValueError('chapter_splits 请使用本卷范围内不重复的全书章号')
        if not any(isinstance(row.get(k), str) and row[k].strip() for k in ('mission', 'story', 'key_turn')):
            raise ValueError(f'第{number}章分配请写出这一章分到的剧情（mission）')
        seen.add(number)


def bind_arc_allocations(story: Row, rows: list[Row], *, strict: bool = False,
                         include_passages: bool = False, require_chapter_tags: bool = False) -> list[Row]:
    """Join the volume schedule to chapter boundaries. Never change the author's own chapter text."""
    arcs = normalize_sub_arcs(story.get('sub_arcs'))
    if strict and len({a['id'] for a in arcs}) != len(arcs):
        raise ValueError('本卷支线编号重复，请核对 sub_arcs')
    owners: dict[str, str] = {}
    for arc in arcs:
        for part in arc.get('passages') or ():
            if part['id'] in owners:
                raise ValueError(f"本卷支线段落编号重复 {part['id']}")
            owners[part['id']] = arc['id']
    # Older schedules may store a shared passage's chapter numbers only on the splits.
    placements: dict[str, set[int]] = {}
    for source in [*(story.get('chapter_splits') or ()), *rows]:
        if isinstance(source, dict) and type(source.get('chapter_index')) is int:
            for key in ids(source.get('arc_passage_ids')):
                placements.setdefault(key, set()).add(source['chapter_index'])
    result = []
    for source in rows:
        row = dict(source)
        n = row['chapter_index']
        available = for_window(arcs, start=n, end=n)
        known = {a['id']: a for a in available}
        parts = {p['id']: p for a in available for p in a.get('passages') or ()}
        planned = [key for key, p in parts.items() if n in p.get('chapters', ())]
        selected = ids(row.get('arc_passage_ids'))
        if wrong := set(selected) - parts.keys():
            raise ValueError(f'第{n}章引用的支线段落 {sorted(wrong)} 不在本章分配内')
        requested = ids(row.get('sub_arc_ids'))
        if (arcs or strict) and (wrong := set(requested) - known.keys()):
            raise ValueError(f'第{n}章引用的支线编号 {sorted(wrong)} 在本章卷纲中不存在。')
        if requested and (conflict := {owners[k] for k in selected} - set(requested)):
            raise ValueError(f'第{n}章支线与段落归属不符，请核对 {sorted(conflict)}')
        keys = ids([*planned, *selected])
        scheduled = [a['id'] for a in available if n in a.get('chapters', ())]
        arcs_here = ids([*scheduled, *requested, *(owners[k] for k in keys)])
        if not arcs_here and 'sub_arc_ids' not in row:
            from nw.workflow_v2 import _parse_chapter_bounds
            events = []
            for stage in story.get('volume_stages') or ():
                if not isinstance(stage, dict):
                    continue
                lo, hi = _parse_chapter_bounds(stage, 0)
                if not lo or lo <= n <= hi:
                    events.extend(ev for ev in stage.get('cast_events') or () if isinstance(ev, dict))
            arcs_here = matching_arcs(row, available, events)
        for aid in arcs_here:
            passages = known.get(aid, {}).get('passages') or []
            if not passages or any(owners[k] == aid for k in keys):
                continue
            # Old local passages sometimes only carried the actual P/X reference.
            candidates = [p['id'] for p in passages if set(assigned_events(row)).intersection(p.get('event_ids', ()))]
            if len(candidates) == 1:
                keys.extend(candidates)
            elif strict:
                raise ValueError(f'第{n}章请用 arc_passage_ids 标明 {aid} 分到本章的段落')
        if arcs_here:
            row['sub_arc_ids'] = arcs_here
        if keys:
            row['arc_passage_ids'] = keys
            # A shared passage may include turns, participants and outcomes belonging
            # to a later chapter. Its own split supplies the chapter-specific material.
            local = [parts[k] for k in keys if len(parts[k].get('chapters') or placements.get(k, ())) <= 1]
            for field in ('event_ids', 'main_event_ids', 'cast_ids', 'thread_ids'):
                links = [link for part in local for link in part.get(field, ())]
                if links:
                    row[field] = ids([*ids(row.get(field)), *links])
            # A multi-chapter passage's phase can give away the outcome. Ask the volume
            # author for this chapter's own tags. Older saved splits remain readable.
            shared = len(local) != len(keys)
            for field in ('phase', 'pace'):
                if isinstance(row.get(field), str) and row[field].strip():
                    continue
                if require_chapter_tags and shared:
                    raise ValueError(f'第{n}章与其他章节共用支线段落，请单独标出本章进度 phase 和详略 pace。')
                if markers := ids([part.get(field) for part in local]):
                    row[field] = '、'.join(markers)
            if include_passages and local:
                row['_assigned_passages'] = local
        result.append(row)
    return result


def allocation_lines(rows: list[Row]) -> list[str]:
    """Preserve authored paragraphs and the separate fields in older split cards."""
    if not rows:
        return []
    lines = ['### 本批各章分到的剧情原文（按全书章号展开）']
    for row in sorted(rows, key=lambda r: r['chapter_index']):
        title = f"《{row['title']}》" if row.get('title') else ''
        lines.append(f"第{row['chapter_index']}章{title}")
        seen = set()
        for key, label in (
            ('mission', ''), ('story', ''), ('entering_state', '起点'), ('key_turn', '转向'),
            ('ending_change', '结果'), ('handoff_to_next', '承接'), ('hook_or_foreshadow', '伏笔'),
            ('phase', '进展'), ('pace', '详略'), ('event_conditions', '本章条件'),
        ):
            value = row.get(key)
            if isinstance(value, str) and value.strip() and value.strip() not in seen:
                lines.append((label + '：' if label else '') + value.strip())
                seen.add(value.strip())
        for passage in row.get('_assigned_passages') or ():
            if (text := passage.get('story')) and text not in seen:
                lines.append(f"  {passage['id']} 分到本章的支线原文　{text}")
                seen.add(text)
        links = []
        for key, label in [('event_ids', '本段事件'), ('main_event_ids', '主角事件'), ('time_id', '时期'),
                           ('cast_ids', '相关人物'), ('present_cast_ids', '在场'), ('thread_ids', '场外行动'),
                           ('sub_arc_ids', '支线'), ('arc_passage_ids', '支线段落')]:
            values = assigned_events(row) if key == 'event_ids' else ids(row.get(key))
            if values:
                links.append(label + ' ' + '、'.join(values))
        if links:
            lines.append('  ' + ' · '.join(links))
    return lines


def add_allocations(story: Row, batch: Row) -> list[Row]:
    """Read older combined replies without replacing the volume author’s assignments."""
    existing = {row['chapter_index']: row for row in story.get('chapter_splits') or ()}
    if additions := batch.get('chapter_splits'):
        validate_allocations(additions)
        numbers = {c['chapter_index'] for c in batch.get('detailed_chapters') or ()}
        for row in additions:
            n = row['chapter_index']
            if n not in numbers:
                raise ValueError(f'第{n}章分配超出本批章纲范围')
            existing.setdefault(n, row)
    return [existing[n] for n in sorted(existing)]


def assigned_events(row: Row) -> list[str]:
    """Both compact references and older full participant lists identify an occurrence."""
    return ids([*ids(row.get('event_ids')), *(ev.get('event_id') for ev in row.get('cast_events') or ()
                                               if isinstance(ev, dict))])


def planned_end(story: Row) -> int:
    from nw.workflow_v2 import _parse_chapter_bounds
    ranges = [_parse_chapter_bounds(stage, 0)[1] for stage in story.get('volume_stages') or ()
              if isinstance(stage, dict)]
    chapters = [c['chapter_index'] for key in ('chapter_splits', 'detailed_chapters')
                for c in story.get(key) or () if isinstance(c, dict) and type(c.get('chapter_index')) is int]
    return max([0, *ranges, *chapters])


def allocation_brief(payload: Row) -> str:
    """Return to the authored volume passage when a long volume needs more chapter boundaries."""
    from nw.cast_planning import event_lines, recall_lines
    lines = [f"卷纲《{payload['title']}》续分章节。只交全书第" + '、'.join(map(str, payload['missing'])) + '章的分配。']
    if payload.get('recent'):
        lines.extend(['前文进展（定稿优先，已排章节按预期衔接）', *payload['recent']])
    from nw.world_handoff import author_world
    lines.extend(author_world(payload.get('author_world') or {}))
    lines.extend(payload.get('world_conditions') or [])
    lines.extend(recall_lines(payload))
    if payload.get('neighbor'):
        lines.extend(['已定的章节边界（保留原分配）', *allocation_lines(payload['neighbor'])[1:]])
        for row in payload['neighbor']:
            lines.extend(event_lines(row))
    if names := payload.get('cast'):
        lines.append('本段人物 ' + '、'.join(names))
    lines.append('同一份卷纲中需要分章的部分')
    for stage in payload['stages']:
        lines.append(' '.join(str(stage[k]) for k in ('chapter_range', 'title', 'pacing_tone',
                                                        'pacing_and_compression_plan') if stage.get(k)))
        for k in ('caused_by_prev', 'protagonist_journey', 'event_conditions', 'key_encounters_and_turns',
                  'cost_and_shift', 'consequence_ripples'):
            if value := stage.get(k):
                lines.append(str(value))
        lines.extend(event_lines(stage))
    if payload.get('arc_parts'):
        lines.append('本批分到的支线段落（章号沿用已定安排，跨章只分到本章进展为止）')
        for part in payload['arc_parts']:
            nums = '、'.join(str(n) for n in part['chapters'])
            lines.append(f"{part['arc_id']} {part['title']}　{part['id']}　全书第{nums}章")
            lines.append(part['story'])
            lines.extend(f'{label} {part[key]}' for key, label in (
                ('phase', '进展'), ('pace', '详略'), ('main_event_ids', '主角事件'),
                ('event_ids', '关联事件'), ('cast_ids', '相关人物'), ('thread_ids', '场外行动')) if part.get(key))
    if payload.get('rhythm'):
        lines.append('卷纲已定的详略安排')
        lines.extend(str(row) for row in payload['rhythm'])
    return '\n'.join(lines)


def allocate_window(calls: Any, story: Row, volume: int, start: int, end: int, *,
                    downstream: str, cards: list[Row], recent: list[str] | None = None) -> Row:
    """Only the volume author allocates unassigned chapters. Preserve frozen requests on resume."""
    from nw.chapter_planning import CHAPTER_ALLOCATION
    from nw.workflow_v2 import _parse_chapter_bounds, _run_json_step

    existing = {s['chapter_index']: s for s in story.get('chapter_splits') or ()}
    missing = sorted(set(range(start, end + 1)) - existing.keys())
    if not missing:
        return story
    key = f'sixstep:volume_outline:{volume}:{start}_{end}:allocate'
    if calls.journal.latest(downstream) and not calls.journal.latest(key):
        return story

    def relevant(row: Row) -> bool:
        lo, hi = _parse_chapter_bounds(row, 0)
        return not lo or any(lo <= n <= hi for n in missing)

    stages = [s for s in story.get('volume_stages') or () if isinstance(s, dict) and relevant(s)]
    if not stages and not story.get('volume_stages'):
        # Legacy single-paragraph volumes have no stage objects.
        stages = [{'protagonist_journey': story.get('text') or story.get('volume_arcs')}]
    neighbor = chapter_allocations(story, start - 1, end + 1)
    planned = {c['chapter_index']: c for c in story.get('detailed_chapters') or ()
               if isinstance(c, dict) and c.get('chapter_index') in (start - 1, end + 1)}
    neighbor = [s for s in neighbor if s['chapter_index'] not in planned]
    neighbor.extend({'chapter_index': n, 'story': c.get('event_progression'),
                     'cast_events': c.get('cast_events') or []} for n, c in planned.items())
    arc_parts = [dict(part, arc_id=arc['id'], title=arc['title'])
                 for arc in for_window(story.get('sub_arcs'), volume=volume, start=start, end=end)
                 for part in arc.get('passages') or () if set(missing).intersection(part.get('chapters', ()))]
    linked = {p.get('cast_id') for s in stages for ev in s.get('cast_events') or ()
              for p in ev.get('participants') or ()}
    linked.update(c for p in arc_parts for c in p.get('cast_ids', ()))
    cast = {c['card_id']: c['body'].get('name') for c in cards if c['kind'] == 'character'}
    cast.update({c.get('id'): c.get('name') for c in story.get('volume_l2_cast') or () if isinstance(c, dict)})
    from nw import chapter_planning, world_handoff
    from nw.protagonist_schedule import MainSchedule
    book = next((c['body'] for c in cards if c['kind'] == 'plot'), {})
    author = world_handoff.for_volume(book, volume, MainSchedule(cards).brief(volume, stages))
    worlds = [{'id': c['card_id'], **c['body']} for c in cards if c['kind'] == 'world']
    from nw.cast_continuity import recall_transients
    payload = dict(volume_index=volume, start_chapter=start, end_chapter=end, missing=missing, stages=stages,
                   prior_transients=recall_transients(cards, stages, before=start),
                   author_world=author, world_conditions=chapter_planning.world_context(worlds, stages, level='batch'),
                   cast=[f'{cid} {name}' for cid, name in cast.items() if cid in linked and name],
                   title=story.get('title', ''), neighbor=neighbor, recent=(recent or [])[-3:],
                   rhythm=[r for r in story.get('pacing_table') or () if isinstance(r, dict) and relevant(r)])

    if arc_parts:
        payload['arc_parts'] = arc_parts

    def validate(data: Row) -> None:
        rows = data.get('chapter_splits')
        validate_allocations(rows, start=start, end=end)
        bind_arc_allocations(story, rows, strict=True, require_chapter_tags=True)
        world_handoff.validate_splits(story, author, cards, extra=rows)
        if sorted(c['chapter_index'] for c in rows) != missing:
            raise ValueError(f'请只分配卷纲中尚缺的全书章号 {missing}，保留已有分配。')

    allocation = _run_json_step(
        calls, key, '继续完成卷纲的分章工作。' + CHAPTER_ALLOCATION
        + (world_handoff.REVEAL_TASK if author.get('world_secrets') else '') + '只返回含 chapter_splits 的 JSON 对象。',
        payload, validate, 'volume-chapter-allocation-v1', step_id='volume_outline', max_kb_lookups=0,
        include_stage_handoff=False, include_corpus_refs=False, briefing_compiler=allocation_brief,
    )
    additions = bind_arc_allocations(story, allocation['chapter_splits'], strict=True)
    existing.update({r['chapter_index']: r for r in additions})
    return {**story, 'chapter_splits': [existing[n] for n in sorted(existing)]}


def check_chapter_links(story: Row, chapters: list[Row]) -> None:
    """Confirm existing references against their own chapter rather than only the whole stage."""
    current = {c.get('chapter_index') for c in chapters}
    rows = [s for s in story.get('chapter_splits') or () if s.get('chapter_index') in current]
    splits = {s['chapter_index']: s for s in bind_arc_allocations(story, rows)}
    for chapter in chapters:
        n = chapter.get('chapter_index')
        split = splits.get(n, {})
        selected = set(assigned_events(split))
        reported = {e.get('event_id') for e in chapter.get('cast_events') or () if isinstance(e, dict)}
        if selected and reported:
            actual = reported | set(ids(chapter.get('main_event_ids')))
            for event in chapter.get('cast_events') or ():
                actual.update(ids(event.get('main_event_ids')))
            if missing := selected - actual:
                raise ValueError(f'第{n}章缺少卷纲分到的事件 {sorted(missing)}，请核对本章经过。')
        for key in ('phase', 'pace'):
            if isinstance(split.get(key), str) and split[key].strip():
                chapter[key] = split[key]
        for key in ('event_ids', 'main_event_ids', 'cast_ids', 'thread_ids'):
            if split.get(key):
                chapter[key] = ids([*ids(split[key]), *ids(chapter.get(key))])
        for key in ('sub_arc_ids', 'arc_passage_ids'):
            if key not in split:
                continue
            actual_ids = ids(chapter.get(key))
            if actual_ids and set(actual_ids) != set(ids(split[key])):
                raise ValueError(f'第{n}章 {key} {actual_ids} 与卷纲分配 {split[key]} 不符')
            chapter[key] = ids(split[key])
        if story.get('sub_arcs') and type(n) is int:
            chapter.update(bind_arc_allocations(story, [chapter])[0])
