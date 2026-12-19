"""Use the volume author's chapter boundaries for both opening and rolling batches."""
from __future__ import annotations

from typing import Any

from nw.cast_events import event_rows
from nw.story_threads import for_window, ids
from nw.volume_handoff import assigned_events, bind_arc_allocations, chapter_allocations

Row = dict[str, Any]


def _links(rows: list[Row], field: str) -> set[str]:
    return {key for row in rows for key in ids(row.get(field))}


def _clocks(cards: list[Row], threads: set[str]) -> list[Row]:
    from nw.context.stage_briefings import _split_world_and_clock_cards

    ordinary, clocks = _split_world_and_clock_cards(cards)
    result = list(ordinary)
    for card in clocks:
        # The text fallback contains every thread, including those in other volumes.
        chosen = {k: [e for e in card.get(k) or () if isinstance(e, dict) and e.get('id') in threads]
                  for k in ('npc_autonomous_events', 'villain_schemes')}
        if any(chosen.values()):
            result.append({**{k: card[k] for k in ('id', 'card_id', 'title') if k in card}, **chosen})
    return result


def _chapter_passages(volume: Row, start: int, end: int, volume_index: int | None) -> Row:
    """Show this installment, never all the alternatives or the book-level resolution."""
    rows = bind_arc_allocations(volume, chapter_allocations(volume, start, end), include_passages=True)
    selected = _links(rows, 'sub_arc_ids')
    catalog = for_window(volume.get('sub_arcs'), volume=volume_index, start=start, end=end)
    fields = ('id', 'title') if rows else ('id', 'title', 'event_ids', 'thread_ids', 'chapter_range', 'chapters')
    projections = [{key: arc[key] for key in fields if key in arc}
                   for arc in catalog if not rows or arc['id'] in selected]
    scoped = {**volume, 'sub_arcs': projections}
    if 'chapter_splits' in volume:
        scoped['chapter_splits'] = rows
    return scoped


def select_sources(payload: Row, volume: Row, start: int, end: int) -> tuple[Row, Row]:
    """Project only explicit allocations. Old text-only assignments keep their stage references."""
    from nw.workflow_v2 import _parse_chapter_bounds
    from nw.cast_profiles import identity

    scheduled = any(isinstance(arc, dict) and (arc.get('passages') or arc.get('chapters'))
                    for arc in volume.get('sub_arcs') or ())
    if volume.get('sub_arcs') or volume.get('chapter_splits'):
        volume = _chapter_passages(volume, start, end, payload.get('volume_index'))
        payload = {**payload, 'sub_arcs': volume['sub_arcs'], 'chapter_splits': volume.get('chapter_splits') or []}
    rows = chapter_allocations(volume, start, end)
    if {r['chapter_index'] for r in rows} != set(range(start, end + 1)):
        return payload, volume
    if not scheduled and any(not assigned_events(row) for row in rows):
        return payload, volume

    assigned = {key for row in rows for key in assigned_events(row)}
    main = _links(rows, 'main_event_ids') | {v for v in assigned if v.startswith('M-')}
    actors = _links(rows, 'cast_ids') | _links(rows, 'present_cast_ids')
    threads = _links(rows, 'thread_ids')
    stages = []
    events = []
    for stage in volume.get('volume_stages') or ():
        if not isinstance(stage, dict):
            continue
        lo, hi = _parse_chapter_bounds(stage, 0)
        if lo and (lo > end or hi < start):
            continue
        selected = [e for e in event_rows(stage) if e['event_id'] in assigned]
        # The chapter author's own references take precedence over broad stage notes.
        local = [row for row in rows if not lo or lo <= row['chapter_index'] <= hi]
        if local and all(r.get('world_refs') for r in local):
            stage = {k: v for k, v in stage.items() if k != 'world_refs'}
        if local and all(r.get('event_conditions') for r in local):
            stage = {k: v for k, v in stage.items() if k != 'event_conditions'}
        events.extend(selected)
        main.update(_links(selected, 'main_event_ids'))
        stages.append({**stage, 'cast_events': selected})
    for stage in stages:
        stage['main_event_ids'] = [k for k in ids(stage.get('main_event_ids')) if k in main]
    details = [e for r in rows for e in r.get('cast_events') or () if isinstance(e, dict)]
    parts = [p for event in events + details for p in event.get('participants') or ()]
    main.update(_links(details, 'main_event_ids'))
    threads.update(_links(details, 'thread'))
    actors.update(_links(parts, 'cast_id'))
    threads.update(_links(events + parts, 'thread'))
    causes = _links(parts, 'personal_event_ids')

    people = []
    for person in payload.get('character_arcs') or ():
        if not isinstance(person, dict):
            continue
        related = identity(person) in actors or person.get('character_tier') == 'protagonist'
        outline = person.get('character_outline') or {}
        if isinstance(outline, dict) and outline:
            meetings = [e for e in outline.get('encounters') or () if e.get('event_id') in assigned]
            linked = causes | _links(meetings, 'personal_event_ids')
            personal = [e for e in outline.get('personal_events') or () if e.get('event_id') in assigned | linked]
            related = related or bool(meetings or personal)
            threads.update(_links(meetings + personal, 'thread'))
            plan = {**outline, 'encounters': meetings, 'personal_events': personal}
            if (len(meetings) < len(outline.get('encounters') or ()) or
                    len(personal) < len(outline.get('personal_events') or ())):
                plan.pop('story', None)
                plan.pop('outlook', None)
            person = {**person, 'character_outline': plan}
        if related or (not scheduled and not actors):
            people.append(person)

    # The end of a full-book milestone can be several chapters away. This installment's
    # actions and outcomes come from mission and the selected event, never from that end.
    milestones = []
    for item in payload.get('protagonist_events') or ():
        if item.get('event_id') in main:
            milestones.append({**{k: item[k] for k in ('event_id', 'time_id') if k in item},
                               'linked_people': {k: v for k, v in (item.get('linked_people') or {}).items()
                                                 if k in assigned}})
    l2 = [c for c in volume.get('volume_l2_cast') or () if isinstance(c, dict)
          and ((not scheduled and not actors) or identity(c) in actors)]
    focus = dict(volume_stages=stages, volume_l2_cast=l2)
    return ({**payload, **focus, 'character_arcs': people, 'protagonist_events': milestones,
             'world_cards': _clocks(payload.get('world_cards') or [], threads)}, {**volume, **focus})


def local_cast_lines(volume: Row, end: int) -> list[str]:
    """New volume characters keep their errand, entry and departure in rolling batches too."""
    lines = []
    linked = {k for row in volume.get('chapter_splits') or () for k in ids(row.get('cast_ids'))}
    for stage in volume.get('volume_stages') or ():
        if isinstance(stage, dict):
            linked.update(p['cast_id'] for e in event_rows(stage) for p in e['participants'])
    for ch in volume.get('volume_l2_cast') or ():
        if not isinstance(ch, dict) or not ch.get('name'):
            continue
        first = ch.get('first_appear_chapter')
        if type(first) is int and first > end and ch.get('id') not in linked:
            continue
        when = f'第{first}章' if first else ch.get('appear_stage') or ch.get('first_appear_stage') or '按事件定章'
        fields = (('role', '身份'), ('world_binding', '身份与权限'), ('resources_held', '资源'),
                  ('public_persona', '可见身份'), ('own_errand', '来由'), ('story_connection', '与本段的联系'),
                  ('knowledge_scope', '所知'), ('knowledge_source', '依据'), ('disclosure', '当前可透露'),
                  ('connection_event', '事件'), ('exit_or_reappear', '去向'))
        lines.append(f"  · {ch.get('id', '')}「{ch['name']}」 {when} " + ' · '.join(
            f'{label} {ch[k]}' for k, label in fields if ch.get(k)))
    return ['- 本卷新人物（按原定时期取用）：', *lines] if lines else []
