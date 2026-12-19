"""Hand off planned intersections to the director and only onstage parts to prose."""
from __future__ import annotations

import re
from typing import Any

from nw.cast_event_index import event_kind
from nw.cast_events import event_rows
from nw.cast_planning import EVENT_FORMAT, event_lines


def _present(event: dict) -> list[dict]:
    return [p for p in event.get('participants') or () if isinstance(p, dict) and p.get('mode') == '在场']


def _roles(event: dict) -> set[str]:
    return {p['cast_id'] for p in _present(event)}


def chapter_actor(card: dict, *, scheduled: bool) -> dict:
    """Do not send a complete life story through the structured planner path either."""
    if not isinstance(outline := card.get('character_outline'), dict):
        return card
    result = {k: v for k, v in card.items() if k != 'character_outline'}
    if not scheduled:
        plan = {'objective': outline.get('objective')}
        for key in ('personal_events', 'encounters'):
            plan[key] = [{k: row[k] for k in ('event_id', 'stage', 'title', 'basis', 'action',
                                             'personal_event_ids', 'main_event_ids', 'time_id')
                          if row.get(k)} for row in outline.get(key) or () if isinstance(row, dict)]
        result['character_outline'] = plan
    return result


def scope_mainline(payload: dict, *, director: bool) -> dict:
    from nw.cast_profiles import chapter_profiles
    scoped = _current_mainline(payload, director=director)
    if not scoped.get('character_cards'):
        return scoped
    people = chapter_profiles(scoped, director=director)
    result = {**scoped, 'character_cards': people}
    ids = {c.get('id') or c.get('card_id') for c in people}
    for k in ('cast_appearance_recency', 'active_character_arcs'):
        if k in result:
            result[k] = [row for row in result[k] or () if isinstance(row, dict) and row.get('id') in ids]
    return result


def _current_mainline(payload: dict, *, director: bool) -> dict:
    """Select by story IDs, never by equating chapter numbers with event numbers."""
    book = payload.get('book_outline') or {}
    main = [r for r in book.get('protagonist_events') or () if isinstance(r, dict) and r.get('event_id')]
    if not main:
        return payload
    detail = payload.get('current_detailed_chapter') or {}
    decision = {} if director else (payload.get('substep_4a_director') or {})
    selected = detail.get('main_event_ids') or decision.get('main_event_ids') or []
    time = detail.get('time_id') or decision.get('time_id')
    events = event_rows(detail) or event_rows(decision)
    if not selected:
        selected = [key for e in events for key in e.get('main_event_ids') or ()]
        selected.extend(e['event_id'] for e in events if event_kind(e) == 'protagonist')
    volume = payload.get('volume_outline') or {}
    short = volume.get('reused_from_book') or book.get('single_volume')
    if selected:
        candidates = [row for row in main if row['event_id'] in selected]
    elif time and not events and 'main_event_ids' not in detail and 'main_event_ids' not in decision:
        candidates = [row for row in main if row.get('time_id') == time]
    elif short and director and not events and not detail.get('event_progression'):
        # The last choice may still be unfolding. The next goal is an option,
        # never a claim that an unwritten result has occurred.
        previous = next((c for c in reversed(payload.get('previous_chapters') or ())
                         if isinstance(c, dict) and c.get('main_event_ids')), {})
        pos = max((i for i, row in enumerate(main) if row['event_id'] in previous.get('main_event_ids', ())), default=-1)
        width = 2 if previous.get('actual_summary') or payload.get('previous_prose_tail') else 1
        candidates = main[pos:pos + width] if pos >= 0 else main[:1]
    else:
        candidates = []
    keys = ('event_id', 'time_id', 'stage', 'goal', 'obstacle', 'encounter_ids')
    projected = [{k: row[k] for k in keys if row.get(k)} for row in candidates]
    # Reused volumes contain a copy of the entire story, including the ending.
    # Project at the payload boundary as well as in the natural-language compiler.
    scoped_book = {k: v for k, v in book.items() if k in (
        'title', 'single_volume', 'core_selling_point', 'conflict', 'core_conflict_direction',
        'golden_finger', 'protagonist_want', 'protagonist_name', 'reader_promise', 'no_easy_exit',
    )}
    scoped_vol = {k: v for k, v in volume.items() if k in (
        'title', 'reused_from_book', 'opening_situation', 'goal', 'volume_antagonist',
    )}
    scope = {**payload, 'book_outline': {**scoped_book, 'protagonist_events': projected},
             'volume_outline': scoped_vol, 'lookahead_chapters': []}
    if short and not events and director:
        ids = {row['event_id'] for row in projected}
        times = {row.get('time_id') for row in projected}
        people = []
        for card in payload.get('character_cards') or ():
            if not isinstance(card, dict):
                continue
            person = chapter_actor(card, scheduled=False)
            if outline := person.get('character_outline'):
                for key in ('personal_events', 'encounters'):
                    outline[key] = [row for row in outline[key]
                                    if (not row.get('main_event_ids') or ids.intersection(row['main_event_ids']))
                                    and (not row.get('time_id') or row['time_id'] in times)]
            people.append(person)
        scope['character_cards'] = people
    elif payload.get('character_cards'):
        scope['character_cards'] = [chapter_actor(c, scheduled=True) for c in payload['character_cards']]
    return scope


def _mainline_brief(payload: dict, director: bool) -> list[str]:
    choices = (payload.get('book_outline') or {}).get('protagonist_events') or []
    if not choices:
        return []
    detail = payload.get('current_detailed_chapter') or {}
    lines = ['主角当前的追求与难处。沿用同一事件的进度，具体选择依本章经过。']
    for row in choices:
        lines.append('　'.join(str(row[k]) for k in ('event_id', 'time_id', 'stage', 'goal', 'obstacle') if row.get(k)))
        if director and row.get('encounter_ids'):
            lines.append('相关交集　' + '、'.join(row['encounter_ids']))
    if director and not detail.get('event_progression') and (payload.get('volume_outline') or {}).get('reused_from_book'):
        if difficulty := (payload.get('book_outline') or {}).get('no_easy_exit'):
            lines.append(f'全书的难处（供判断主线进展）　{difficulty}')
    if director and not detail.get('main_event_ids'):
        lines.append('依据前章实绩决定这次仍在继续哪件事或已进入下一件事。'
                     '随本章人物安排交付 main_event_ids 数组和 time_id。'
                     '有交集就把关联编号附在交集上，主角独自办事可沿用 M 编号并标 kind 为 protagonist。')
    return lines


def chapter_cast_brief(payload: dict, *, director: bool) -> str:
    """Only planning roles can see offstage decisions and the limits of each witness."""
    detail = payload.get('current_detailed_chapter') or {}
    events = event_rows(detail) or event_rows(payload.get('substep_4a_director') or {})
    lines = _mainline_brief(payload, director)
    if not events:
        # A short book can go straight to the chapter card. Give 4A the reasons
        # people might meet, without scheduling their entire lives here.
        if director:
            for card in payload.get('character_cards') or ():
                outline = card.get('character_outline') if isinstance(card, dict) else None
                if not isinstance(outline, dict):
                    continue
                links = []
                for key, label in (('personal_events', '自己的事'), ('encounters', '与他人的交集')):
                    for row in outline.get(key) or ():
                        if not isinstance(row, dict):
                            continue
                        line = '　'.join(str(row[k]) for k in ('event_id', 'time_id', 'stage', 'title', 'basis', 'action')
                                        if row.get(k))
                        if mids := row.get('main_event_ids'):
                            line += '　关联主角事件 ' + '、'.join(mids)
                        if linked := row.get('personal_event_ids'):
                            line += '　关联个人事件 ' + '、'.join(linked)
                        if line:
                            links.append(f'{label}　{line}')
                if links or outline.get('objective'):
                    lines.append(f"{card.get('id', '')} {card.get('name', '')}　{outline.get('objective', '')}　"
                                 + '；'.join(links))
        if lines and director:
            lines.insert(0, '人物个人安排与交会依据（作者计划，按本章进度取舍，未来经历尚未发生）')
            lines.append('本章尚未分配人物事件。沿用原有编号，个人事件可以独立推进。'
                         '有关联的交集引用对应的个人事件，场外进展和被谈及的事保持原有范围。' + EVENT_FORMAT)
        return '\n'.join(lines)
    lines.append('本章人物安排（供编排核对，尚未发生）。同一事件可连续展开。'
                 '保留各自影响结果的选择，承接上场时可直接写已经在做的事。')
    if director:
        lines.append('characters 收齐各场实际在场的编号。场外行动和仅被谈起的人不据此入场。核对相遇依据和离场后的见闻。')
    else:
        lines.append('只把视角当时能感知或经可靠途径收到的影响写入分场。场外计划、后来去向和他人的私密认知留在作者资料中。'
                     '若有多件在场事件，每场用 cast_event_ids 数组指出本场承接的事件编号。'
                     '只有引用关系的个人事件不另排一场。编号仅用于关联，交给写手的分场文字用人名和具体事情。'
                     '同一事件分场且人员有变化时，用 present_cast_ids 标明这一场实际在场者。'
                     '视角人不在时须有已授权的独立视角，写明 scene_pov。')
    lines.extend(event_lines({'cast_events': events}))
    return '\n'.join(lines)


def bind_scene_events(data: dict, events: list[dict], pov: str) -> list[list[dict]]:
    """Associate script scenes with the approved chapter plan, never by guessing from prose."""
    by_id = {event['event_id']: event for event in event_rows({'cast_events': events}) if _present(event)}
    script = data.get('chapter_script') or []
    if not script:
        raise ValueError('已有本章人物安排，请交付 chapter_script，沿用已排事件及在场人物。')
    splits = [x for x in data.get('scene_splits') or () if isinstance(x, str) and x.strip()]
    if len(splits) > 1 and len(splits) != len(script):
        raise ValueError('分场交付时 scene_splits 与 chapter_script 必须逐场对应，可保留整章一次交稿。')
    seen: dict[str, set[str]] = {key: set() for key in by_id}
    scenes = []
    for index, sc in enumerate(script, 1):
        ids = sc.get('cast_event_ids') or ([sc['event_id']] if sc.get('event_id') else [])
        if not ids and (len(script) == 1 or len(by_id) == 1):
            ids = list(by_id)
        if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or i not in by_id for i in ids):
            raise ValueError(f'第{index}场请用 cast_event_ids 标明对应在场事件，范围为 {"、".join(by_id)}。')
        allowed = set().union(*(_roles(by_id[i]) for i in ids))
        raw = sc.get('present_cast_ids')
        if raw is not None and (not isinstance(raw, list) or not raw or
                                any(not isinstance(cid, str) or cid not in allowed for cid in raw)):
            raise ValueError(f'第{index}场 present_cast_ids 只能取对应事件的在场者 {"、".join(sorted(allowed))}。')
        present = set(raw) if raw else allowed
        scene_pov = str(sc.get('scene_pov') or pov)
        if scene_pov not in present:
            raise ValueError(f'第{index}场视角人物 {scene_pov} 不在场。请核对人员与已授权的 scene_pov。')
        if scene_pov != pov:
            witnesses = [str(b.get('pov') or b.get('pov_id') or '') if isinstance(b, dict) else str(b)
                         for b in data.get('secondary_pov_beats') or ()]
            if scene_pov not in witnesses or data.get('narrative_person') == 'first':
                raise ValueError(f'第{index}场视角变化须有 4A 对该人物的授权，请核对 scene_pov。')
        slice_events = []
        for key in dict.fromkeys(ids):
            group = [p for p in _present(by_id[key]) if p['cast_id'] in present]
            if not group:
                raise ValueError(f'第{index}场的 {key} 缺在场者，请校对分场安排。')
            seen[key].update(p['cast_id'] for p in group)
            slice_events.append({'event_id': key, 'participants': group, 'scene_no': index,
                                 'kind': event_kind(by_id[key]),
                                 **{k: by_id[key][k] for k in ('owner_id', 'main_event_ids', 'time_id') if by_id[key].get(k)}})
        scenes.append(slice_events)
    for key, event in by_id.items():
        if missing := _roles(event) - seen[key]:
            raise ValueError(f'分场漏掉了 {key} 中的在场者 {"、".join(sorted(missing))}。')
    # If the same event runs through several scenes, don't repeat the entrance
    # or disclose its outcome to an earlier scene.
    first, last = {}, {}
    for index, rows in enumerate(scenes):
        for row in rows:
            for actor in row['participants']:
                key = (row['event_id'], actor['cast_id'])
                first.setdefault(key, index)
                last[key] = index
    for index, rows in enumerate(scenes):
        for row in rows:
            people = []
            for actor in row['participants']:
                key = (row['event_id'], actor['cast_id'])
                person = dict(actor)
                if index > first[key]:
                    person.pop('entry', None)
                    person.pop('basis', None)
                if index < last[key]:
                    for k in ('effect', 'action', 'departure', 'destination', 'knowledge'):
                        person.pop(k, None)
                people.append(person)
            row['participants'] = people
    return scenes


def writer_cast_events(events: list[dict], pov: str, *, keep_links: bool = False) -> list[dict]:
    """Persist event links on the approved scene. Strip them from both prose request formats."""
    from nw.context.chapter_handoff import onstage
    visible = []
    for event in events:
        people = []
        for person in _present(event):
            keys = ['cast_id', 'mode', 'entry', 'action', 'weight', 'departure']
            # The private consequence of a meeting can be another person's new
            # opinion. Preserve it on the planning card, not in a witness's brief.
            if keep_links or person['cast_id'] == pov:
                keys.append('effect')
            if keep_links:
                keys.append('personal_event_ids')
            if person['cast_id'] == pov:
                keys.extend(('knowledge', 'destination'))
            actor = {k: person[k] for k in keys if person.get(k)}
            if basis := person.get('basis'):
                actor['basis'] = basis
            if not keep_links:
                actor = {k: onstage(v) if isinstance(v, str) and '【' in v else v
                         for k, v in actor.items()}
            people.append(actor)
        if people:
            entry = {'participants': people}
            for key in (('scene_no', 'event_id', 'kind', 'owner_id', 'main_event_ids', 'time_id') if keep_links else ('scene_no',)):
                if event.get(key):
                    entry[key] = event[key]
            visible.append(entry)
    return visible


def project_writer_scene(scene: dict, pov: str) -> dict:
    """Use only scene-visible decisions, including when a script echoes planning links."""
    events = scene.get('cast_events') or []
    ids = set()
    for row in [scene, *events, *(scene.get('chapter_script') or ())]:
        if isinstance(row, dict):
            for field in ('main_event_ids', 'cast_event_ids', 'personal_event_ids', 'encounter_ids'):
                ids.update(key for key in row.get(field) or () if isinstance(key, str))
            ids.update(key for key in (row.get('time_id'), row.get('event_id')) if isinstance(key, str))
    ids.update(link for event in events for p in event.get('participants') or ()
               for link in p.get('personal_event_ids') or ())
    # Ordinary story language and names can double as legacy IDs. Only remove
    # explicitly registered M-/T-/P-/X- references from text, never similar plot tokens.
    refs = [re.escape(key) for key in ids if isinstance(key, str) and key.startswith(('M-', 'T-', 'P-', 'X-'))]
    marker = re.compile(r'(?<![a-zA-Z0-9_-])(?:' + '|'.join(refs) + r')(?![a-zA-Z0-9_-])') if refs else None
    internal = {'event_id', 'cast_event_ids', 'personal_event_ids', 'participants', 'cast_events',
                'personal_events', 'character_outline', 'encounters', 'offscreen_clock_tick',
                'main_event_ids', 'time_id', 'protagonist_events', 'encounter_ids', 'sub_arcs', 'sub_arc_ids'}

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in internal}
        if isinstance(value, list):
            return [clean(item) for item in value]
        if marker and isinstance(value, str):
            return marker.sub('', value)
        return value

    result = clean(scene)
    if events:
        result['cast_events'] = [
            {**event, 'participants': [clean(person) for person in event['participants']]}
            for event in writer_cast_events(events, pov)
        ]
        result['characters'] = list(dict.fromkeys(p['cast_id'] for event in result['cast_events']
                                                  for p in event['participants']))
    return result


def materialize_cast(scene: dict, groups: list[list[dict]], index: int, total: int) -> dict:
    """A chapter can be written in one call or explicitly split into independent calls."""
    # Nested copies of the author's plan can be echoed by the director. Only
    # the authoritative, individually filtered participants below go to prose.
    script = [{k: v for k, v in sc.items() if k not in (
        'cast_events', 'participants', 'offscreen_clock_tick', 'character_outline',
    )} for sc in scene['chapter_script']]
    scene = {**scene, 'chapter_script': script}
    if total > 1:
        sc = script[index - 1]
        # Keep prose from the other calls, the chapter synopsis, late payoff and
        # the chapter-wide knowledge map off this scene's input.
        scene = {key: value for key, value in scene.items() if key in (
            'title', 'goal', 'pov', 'story_time', 'visibility', 'narrative_person', 'target_words_hint',
            'chosen_craft', 'paradigm_id', 'stage_engine', 'forbidden_spoiler_terms', 'character_initial_moods',
            'main_event_ids', 'time_id', 'function',
        ) or (index == total and key == 'planned_result')}
        scene['chapter_script'] = [sc]
        scene['pov'] = sc.get('scene_pov') or scene['pov']
        scene['allowed_disclosure'] = str(sc.get('knowledge_boundary') or '只采用本场视角亲历或已获知的信息')
        scene['characters'] = list(dict.fromkeys(
            p['cast_id'] for row in groups[index - 1] for p in row['participants']))
        if moods := scene.get('character_initial_moods'):
            scene['character_initial_moods'] = {k: v for k, v in moods.items() if k in scene['characters']}
    selected = groups if total == 1 else [groups[index - 1]]
    scene['cast_events'] = [event for group in selected for event in writer_cast_events(group, scene['pov'], keep_links=True)]
    linked = [mid for e in scene['cast_events'] for mid in (
        [e['event_id']] if event_kind(e) == 'protagonist' else e.get('main_event_ids') or ())]
    if linked and (total > 1 or not scene.get('main_event_ids')):
        scene['main_event_ids'] = list(dict.fromkeys(linked))
    if total > 1 and not linked:
        scene.pop('main_event_ids', None)
    clocks = {e['time_id'] for e in scene['cast_events'] if e.get('time_id')}
    if len(clocks) == 1 and (total > 1 or not scene.get('time_id')):
        scene['time_id'] = clocks.pop()
    return scene


def writer_cast_lines(scene: dict, index: int, names: dict[str, str]) -> list[str]:
    events = writer_cast_events(scene.get('cast_events') or [], scene.get('pov', ''))
    if len(scene.get('chapter_script') or ()) > 1:
        events = [e for e in events if e.get('scene_no', 1) == index]
    if not events:
        return []
    lines = []
    if index == 1 and any(p['cast_id'] != scene.get('pov') for e in events for p in e['participants']):
        lines.append('在场人物（进退缘由供理解处境，按当前视角取用）')
    for event in events:
        for person in event['participants']:
            text = '；'.join(f'{label}　{person[k]}' for k, label in (
                ('basis', '相遇缘由'), ('entry', '承接'), ('action', '主动选择'), ('effect', '影响'),
                ('weight', '轻重'), ('departure', '离场节点'), ('destination', '去向'),
                ('knowledge', '本视角所知')) if person.get(k))
            if not text or (person.get('weight') and text == f"轻重　{person['weight']}"):
                continue
            fallback = '视角人物' if person['cast_id'] == scene.get('pov') else '在场人物'
            lines.append(f"{names.get(person['cast_id']) or fallback}　{text}")
    return lines
