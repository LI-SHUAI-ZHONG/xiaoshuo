"""Project optional, continuing storylines into the relevant planning windows."""
from __future__ import annotations

import re
from typing import Any

Row = dict[str, Any]


def ids(values: Any) -> list[str]:
    rows = values if isinstance(values, (list, tuple)) else [values]
    return list(dict.fromkeys(x.strip() for x in rows if isinstance(x, str) and x.strip()))


def _chapters(values: Any) -> list[int]:
    if not isinstance(values, (list, tuple)):
        return []
    return sorted({int(v) for v in values if str(v).isdecimal() and int(v) > 0})


def _passages(data: Row) -> list[Row]:
    rows = data.get('passages') or []
    if not isinstance(rows, list):
        raise ValueError('支线 passages 应为按剧情排列的段落数组')
    result = []
    for item in rows:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip()
                                             for k in ('id', 'story')):
            raise ValueError('支线段落需要 id 和 story 原文')
        part = {k: item[k].strip() for k in ('id', 'story', 'phase', 'pace')
                if isinstance(item.get(k), str) and item[k].strip()}
        for k in ('event_ids', 'main_event_ids', 'cast_ids', 'thread_ids'):
            if links := ids(item.get(k)):
                part[k] = links
        if nums := _chapters(item.get('chapters')):
            part['chapters'] = nums
        result.append(part)
    return result


def normalize_sub_arcs(raw: Any, *, assign_ids: bool = True, reserved: set[str] | None = None) -> list[Row]:
    """Keep legacy card fields and IDs; an arc title is not a compulsory subplot type."""
    if not isinstance(raw, list):
        return []
    rows: list[Row] = []
    for item in raw:
        data = {'title': item} if isinstance(item, str) else item
        if not isinstance(data, dict):
            continue
        title = data.get('title') or data.get('arc_title') or data.get('name') or data.get('id')
        if not isinstance(title, str) or not title.strip():
            continue
        row: Row = {'title': title.strip()}
        for key in ('id', 'kind', 'trigger_and_person', 'protagonist_benefit', 'foreshadow_and_conflict',
                    'main_line_return', 'drift_check', 'status', 'progression', 'chapter_range',
                    'story', 'resolution', 'pace'):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                row[key] = val.strip()
        for key, aliases in (
            ('kind', ('type', 'arc_type')), ('trigger_and_person', ('trigger', 'lead')),
            ('protagonist_benefit', ('stake', 'benefit')), ('main_line_return', ('payoff', 'summary')),
        ):
            if key not in row and (value := ids([data.get(k) for k in aliases])):
                row[key] = value[0]
        if parts := _passages(data):
            row['passages'] = parts
        if nums := _chapters(data.get('chapters')):
            row['chapters'] = nums
        elif parts and all(part.get('chapters') for part in parts):
            row['chapters'] = sorted({n for part in parts for n in part['chapters']})
        for key in ('event_ids', 'main_event_ids', 'thread_ids', 'cast_ids'):
            if links := ids(data.get(key)):
                row[key] = links
        if people := ids(data.get('actors')):
            row.setdefault('cast_ids', people)
        volumes = data.get('volume_indices') or data.get('volume_index')
        if volumes:
            nums = volumes if isinstance(volumes, list) else [volumes]
            indexes = [int(str(v)) for v in nums if str(v).isdecimal() and int(str(v)) > 0]
            if indexes:
                row['volume_indices'] = list(dict.fromkeys(indexes))
        rows.append(row)
    if not assign_ids:
        return rows
    occupied = {a['id'] for a in rows if 'id' in a} | (reserved or set())
    for i, row in enumerate(rows, 1):
        if 'id' not in row:
            while f'sub_arc_{i}' in occupied:
                i += 1
            row['id'] = f'sub_arc_{i}'
            occupied.add(row['id'])
    return rows


def for_volume(raw: Any, volume: int | None) -> list[Row]:
    if isinstance(volume, str) and volume.isdecimal():
        volume = int(volume)
    return [row for row in normalize_sub_arcs(raw)
            if volume is None or not row.get('volume_indices') or volume in row['volume_indices']]


def inherit_arcs(book: Row, plan: Row, volume: int) -> Row:
    """An explicit volume assignment survives a sparse reply. Never promote every book arc."""
    catalog = normalize_sub_arcs(book.get('sub_arcs'))
    book_ids = {a['id'] for a in catalog}
    candidates = for_volume(catalog, volume)
    by_id = {a['id']: a for a in candidates}
    by_title = {a['title']: a for a in candidates}
    chosen = plan.get('sub_arcs') or plan.get('volume_sub_arcs') or []
    result = []
    # A continuation may refer to a known arc by its identifier alone.
    for item in chosen if isinstance(chosen, list) else ():
        if isinstance(item, str):
            item = {'id': item} if item in book_ids else {'title': item}
        if not isinstance(item, dict):
            continue
        key = item.get('id') if isinstance(item.get('id'), str) else ''
        if key in book_ids and key not in by_id:
            continue
        source = by_id.get(key, {})
        if not key and (names := normalize_sub_arcs([item], assign_ids=False)):
            source = by_title.get(names[0]['title'], {})
        merged = {**source, **item}
        if source and not key:
            merged['id'] = source['id']
        for field in ('event_ids', 'main_event_ids', 'thread_ids', 'cast_ids'):
            if links := ids(ids(source.get(field)) + ids(item.get(field))):
                merged[field] = links
        result.extend(normalize_sub_arcs([merged], assign_ids=False))
    result = normalize_sub_arcs(result, reserved=book_ids)
    selected = {a['id'] for a in result}
    # Follow explicit references to this volume's story. An actor alone is not an event.
    rows = [*(plan.get('volume_stages') or ()), *(plan.get('chapter_splits') or ())]
    rows = [r for r in rows if isinstance(r, dict)]
    event_ids = {v for r in rows for k in ('main_event_ids', 'event_ids') for v in ids(r.get(k))}
    threads = {v for r in rows for v in ids(r.get('thread_ids'))}
    referenced = {v for r in rows for v in ids(r.get('sub_arc_ids'))}
    for r in rows:
        for event in r.get('cast_events') or ():
            if isinstance(event, dict):
                event_ids.update(ids(event.get('event_id')) + ids(event.get('main_event_ids')))
                threads.update(ids(event.get('thread')))
                for p in event.get('participants') or ():
                    if isinstance(p, dict):
                        threads.update(ids(p.get('thread')))
    result.extend(a for a in candidates if a['id'] not in selected and (
        a.get('volume_indices') or a['id'] in referenced or event_ids.intersection(a.get('event_ids', ()))
        or threads.intersection(a.get('thread_ids', ())) or event_ids.intersection(a.get('main_event_ids', ()))
    ))
    if not result and not chosen:
        return plan
    return {**plan, 'sub_arcs': result}


def for_window(raw: Any, *, volume: int | None = None, start: int | None = None,
               end: int | None = None) -> list[Row]:
    first = int(str(start)) if str(start).isdecimal() else None
    last = int(str(end)) if str(end).isdecimal() else None
    rows = []

    def overlaps(numbers: list[int]) -> bool:
        return any((first is None or n >= first) and (last is None or n <= last) for n in numbers)

    for arc in for_volume(raw, volume):
        if arc.get('chapters') and not overlaps(arc['chapters']):
            continue
        if arc.get('passages'):
            arc['passages'] = [p for p in arc['passages'] if not p.get('chapters') or overlaps(p['chapters'])]
        bounds = re.fullmatch(r'\s*第?\s*(\d+)\s*章?(?:\s*[-–—至到~～]\s*第?\s*(\d+)\s*章?)?\s*',
                              arc.get('chapter_range', ''))
        if not arc.get('chapters') and bounds and ((last is not None and int(bounds[1]) > last)
                       or (first is not None and int(bounds[2] or bounds[1]) < first)):
            continue
        rows.append(arc)
    return rows


def arc_lines(raw: Any, *, volume: int | None = None, start: int | None = None,
              end: int | None = None) -> list[str]:
    """Give planners the story, not an assignment to put its cast on the page."""
    lines = []
    for arc in for_window(raw, volume=volume, start=start, end=end):
        parts = [arc['id']]
        if (start is not None or end is not None) and (arc.get('passages') or arc.get('chapters')):
            # Don't replay the scheduled plan to 4A. Unscheduled legacy cards may
            # still be its only source when there was no chapter allocation.
            arc = {k: v for k, v in arc.items() if k in ('id', 'title', 'event_ids', 'thread_ids')}
        for key, label in (
            ('kind', ''), ('trigger_and_person', '缘起'), ('foreshadow_and_conflict', '发展'),
            ('progression', '本卷经过'), ('story', '支线原文'), ('resolution', '本卷收场'),
            ('pace', '详略'), ('protagonist_benefit', '影响'),
            ('main_line_return', '交会或归宿'), ('status', '计划状态'),
            ('volume_indices', '所在卷'), ('chapter_range', '章节'), ('chapters', '章号'),
            ('event_ids', '事件'), ('main_event_ids', '主角事件'),
            ('thread_ids', '场外线'), ('cast_ids', '相关人物'),
        ):
            val = arc.get(key)
            if val:
                text = '、'.join(map(str, val)) if isinstance(val, list) else val
                parts.append((label + ' ' + text).strip())
        lines.append(f"  · 【支线·{arc['title']}】" + '｜'.join(parts))
    return ['相关支线（作者计划，何时呈现以当段经历为准）', *lines] if lines else []


def chapter_number(card: Row) -> int | None:
    body = card.get('body') or {}
    index = body.get('updated_at_chapter') or body.get('chapter_index')
    if not index and (match := re.fullmatch(r'chapter_(\d+)', str(card.get('card_id') or ''))):
        index = match[1]
    if isinstance(index, str) and index.isdecimal():
        index = int(index)
    return index if type(index) is int and index > 0 else None


def matching_arcs(row: Row, arcs: list[Row], events: list[Row] | None = None) -> list[str]:
    """Resolve older event-only chapters. A shared M alone cannot select multiple parallel lines."""
    if 'sub_arc_ids' in row:
        return ids(row.get('sub_arc_ids'))
    n = row.get('chapter_index')
    passages = set(ids(row.get('arc_passage_ids')))
    if passages:
        return [a['id'] for a in arcs if any(p['id'] in passages for p in a.get('passages', ()))]
    direct = set(ids(row.get('event_ids')))
    main = set(ids(row.get('main_event_ids')))
    threads = set(ids(row.get('thread_ids')))
    local = [ev for ev in row.get('cast_events') or () if isinstance(ev, dict)]
    direct.update(ev['event_id'] for ev in local if ev.get('event_id'))
    for ev in [*local, *(ev for ev in events or () if ev.get('event_id') in direct)]:
        main.update(ids(ev.get('main_event_ids')))
        threads.update(ids(ev.get('thread')))
        for p in ev.get('participants') or ():
            if isinstance(p, dict):
                threads.update(ids(p.get('thread')))
    main.update(v for v in direct if v.startswith('M-'))
    direct -= main
    matches, possible = [], []
    for arc in arcs:
        if arc.get('chapters'):
            if n in arc['chapters']:
                matches.append(arc['id'])
            continue
        refs = set(arc.get('event_ids') or ())
        if direct & refs or threads.intersection(arc.get('thread_ids', ())):
            matches.append(arc['id'])
        elif direct and main.intersection(refs | set(arc.get('main_event_ids') or ())):
            # A more specific X or P on the arc rules out a different occurrence of the same M.
            if all(e.startswith('M-') for e in refs):
                possible.append(arc['id'])
    return matches or (possible if len(possible) == 1 else [])


def actual_arc_history(cards: list[Row], raw: Any, *, before: int | None = None,
                       volume: int | None = None, start: int | None = None, end: int | None = None,
                       shown: list[str] | None = None) -> list[str]:
    """Use the outline as an index only. An accepted chapter may diverge from it."""
    current = for_window(raw, volume=volume, start=start, end=end)
    titles = {a['id']: a['title'] for a in current}
    if not titles:
        return []
    links: dict[int, set[str]] = {}
    unrelated: set[tuple[int, str]] = set()
    for card in cards:
        if card.get('kind') != 'volume':
            continue
        body = card.get('body') or {}
        # Older volume-local IDs can restart at sub_arc_1 in a different volume.
        local_arcs = normalize_sub_arcs(body.get('sub_arcs'))
        local = {a['id']: a['title'] for a in local_arcs}
        events = [e for s in body.get('volume_stages') or () if isinstance(s, dict)
                  for e in s.get('cast_events') or () if isinstance(e, dict)]
        prior: dict[int, Row] = {}
        for row in [*(body.get('chapter_splits') or ()), *(body.get('detailed_chapters') or ())]:
            if isinstance(row, dict) and type(n := row.get('chapter_index')) is int:
                prior[n] = {**prior.get(n, {}), **row}
        for n, row in prior.items():
            for key in matching_arcs(row, local_arcs or current, events):
                if key not in titles:
                    continue
                if re.fullmatch(r'sub_arc_\d+', key) and local.get(key, titles[key]) != titles[key]:
                    unrelated.add((row['chapter_index'], key))
                    continue
                links.setdefault(row['chapter_index'], set()).add(key)

    latest: dict[str, int] = {}
    actual: dict[int, str] = {}
    for card in cards:
        if card.get('kind') != 'chapter':
            continue
        n = chapter_number(card)
        if n is None or (before is not None and n >= before):
            continue
        body = card.get('body') or {}
        text = body.get('actual_summary')
        if not isinstance(text, str) or not text.strip() or re.fullmatch(r'定稿正文约\d+字', text.strip()):
            continue
        related = (ids(body.get('sub_arc_ids')) if 'sub_arc_ids' in body else
                   links.get(n) or matching_arcs({**body, 'chapter_index': n}, current))
        for key in related:
            if key in titles and (n, key) not in unrelated and n > latest.get(key, 0):
                latest[key] = n
                actual[n] = text.strip()

    if not latest:
        return []
    lines = ['支线排期对应的最近定稿章节（仅列该章实况，支线进度以正文为准）']
    for n in sorted(set(latest.values())):
        names = '、'.join(f'{key} {titles[key]}' for key in titles if latest.get(key) == n)
        visible = any(line.startswith(f'第{n}章') and actual[n] in line for line in shown or ())
        lines.append(f"- {names}｜第{n}章定稿实况　" + ('见上文该章' if visible else actual[n]))
    return lines
