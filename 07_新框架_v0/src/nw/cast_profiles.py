"""Select evidence from approved character cards for a volume, chapter batch or scene."""
from __future__ import annotations

import re
from typing import Any

Row = dict[str, Any]
IDENTITY = ('id', 'card_id', 'name', 'role', 'character_tier', 'first_appear_stage',
            'appear_stage', 'first_appear_chapter', 'lifecycle_status')
COGNITION = {
    'world_cognition': '对世道的理解', 'advancement_cognition': '所知的进阶途径',
    'resource_cognition': '对资源的估计', 'goal_cognition': '如何理解各方目的',
    'identity_expertise': '凭经历能看出', 'cognitive_ceiling': '推断上限',
}
CHOICE = {
    'want': '起初所求', 'ongoing_affairs': '起初在忙', 'situation': '起初处境',
    'high_value_pursuit': '长期追求', 'moral_stance': '原则与立场',
    'fear_and_bottom_line': '顾忌与底线', 'decision_and_bias': '判断与偏差',
    'operating_code': '处事原则', 'knowledge_scope': '本人所知', 'public_knowledge_scope': '外人所见',
    **COGNITION, 'ability_limits': '能力边界', 'golden_finger': '作者设定的特殊本领（本人是否知晓看所见）',
    'world_binding': '受制于', 'ooc_redline': '改判条件',
}
BACKGROUND = {
    'story_function': '剧情作用', 'personal_key_events': '关键经历', 'character_depth': '内在冲突',
    'values_and_worldview_scale': '价值取舍', 'obsession_or_distortion': '执念',
    'initial_distance_to_protagonist': '初始交情',
    'personal_secret': '作者掌握的隐衷',
}
STATE = {
    'current_state': '最新状态', 'physical_state': '身体与实力', 'current_mood': '心情记录',
    'resources_held': '现有资源', 'last_known_location': '已知位置',
}
MANNER = {
    'personality': '性情', 'interaction_etiquette_and_tactics': '试探分寸',
    'attitudes_by_tier': '待人分寸', 'emotional_traits': '情绪反应', 'speech_and_habits': '言行习惯',
    'appellations': '称呼', 'public_persona': '外在印象',
}
STAGES = {
    'volume': {**CHOICE, **BACKGROUND, **STATE, 'arc_start': '起点', 'arc_direction': '走向'},
    'batch': {**CHOICE, **STATE, 'character_depth': '内在冲突',
              'arc_start': '起点', 'arc_direction': '走向'},
    'director': {**CHOICE, **STATE, 'personal_secret': '作者掌握的隐衷', 'story_function': '剧情作用',
                 'initial_distance_to_protagonist': '初始交情', 'interaction_etiquette_and_tactics': '交往分寸'},
    'script': {**CHOICE, **STATE, **MANNER, 'personal_key_events': '关键往事'},
}
RELATION = {
    'initial_status': '起初', 'perceived_tier': '眼中地位', 'surface_attitude': '表面',
    'true_attitude': '本人心里', 'attitude': '自身判断', 'trust': '信任', 'shared_history': '往事',
    'knows_about_target': '对其所知', 'knowledge_source': '依据',
}
PLANNED_RELATION = {'connection_event': '交会安排', 'evolution_path': '可能走向'}


def identity(card: Row) -> str:
    return str(card.get('id') or card.get('card_id') or card.get('name') or '')


def _separate_opening(body: Row, chapter: int | None) -> None:
    """Separate 2B starting circumstances on a projected copy, never on the saved card."""
    first = body.get('first_appear_chapter')
    later = type(chapter) is int and type(first) is int and chapter > max(first, 1)
    if not (later or body.get('updated_at_chapter') or (type(chapter) is int and chapter > 1 and body.get('current_state'))):
        return
    opening = {k: body.pop(k) for k in ('want', 'situation', 'ongoing_affairs') if body.get(k)}
    if later and not body.get('updated_at_chapter') and body.get('current_mood'):
        opening['current_mood'] = body.pop('current_mood')
    if opening:
        body['opening_context'] = opening


def _recent(value: Any, limit: int) -> Any:
    """card_updater appends chapter-stamped facts. Keep the newest entry within view."""
    if not isinstance(value, str) or len(value) <= limit:
        return value
    entries = re.split(r'[；\n](?=第[0-9]+章)', value)
    if len(entries) == 1:
        return value
    recent = entries.pop()
    while entries and len(recent) + len(entries[-1]) + 1 <= limit:
        recent = entries.pop() + '；' + recent
    return recent


def profile_card(card: Row, stage: str) -> Row:
    """Retain the evidence the stage can use, including old text-only cards."""
    extra = ('character_outline', 'arc_milestones') if stage in ('batch', 'volume') else (
        'character_outline', 'bound_atlas_id', 'bound_attitudes')
    keys = (*IDENTITY, *STAGES[stage], *extra, 'asymmetric_relations', 'updated_at_chapter', 'opening_context')
    row = {key: card[key] for key in keys if card.get(key)}
    # Legacy cards often pair a narrative motive with a separate knowledge boundary.
    # Neither that boundary nor a status update replaces the person's own story.
    needs_story = not any(card.get(k) for k in ('want', 'ongoing_affairs', 'situation', 'opening_context',
                                                'character_outline', 'character_details', 'arc_milestones'))
    if card.get('text') and (needs_story or not any(k in row for k in STAGES[stage])):
        row['text'] = card['text']
    return row


def relations(card: Row, peers: set[str], names: set[str], stage: str, *,
              meetings: list[Row] | None = None) -> list[Row]:
    """Match by stable IDs. A name is only a fallback on older cards without an ID."""
    links = []
    fields = (*RELATION, *PLANNED_RELATION) if stage == 'volume' else tuple(RELATION)
    for rel in card.get('asymmetric_relations') or ():
        if not isinstance(rel, dict):
            continue
        if rel.get('target_id'):
            if rel['target_id'] not in peers:
                continue
        elif rel.get('target_name') not in names:
            continue
        item = {k: rel[k] for k in ('target_id', 'target_name', *fields) if k in rel}
        if stage != 'writer' and 'updated_at_chapter' in rel:
            item['updated_at_chapter'] = rel['updated_at_chapter']
        changes = rel.get('attitude_evolution_stages')
        if isinstance(changes, list) and meetings is not None:
            relevant = [row for row in changes if isinstance(row, dict) and (
                (stage == 'volume' and not meetings) or any(
                    (row.get('event_id') or row.get('time_id'))
                    and (not row.get('event_id') or row['event_id'] == event.get('event_id'))
                    and (not row.get('time_id') or row['time_id'] == event.get('time_id'))
                    for event in meetings))]
            if relevant:
                item['attitude_evolution_stages'] = relevant
        elif stage == 'volume' and isinstance(changes, str):
            item['attitude_evolution_stages'] = changes
        links.append(item)
    return links


def profile_rows(people: list[Row], stage: str, events: list[Row], *,
                 present: set[str] | None = None, chapter: int | None = None) -> list[Row]:
    """Different intersections in the same batch do not establish mutual knowledge."""
    scene = stage in ('director', 'script')
    cards = {identity(c): c for c in people if isinstance(c, dict) and identity(c)}
    meetings: dict[str, set[str]] = {}
    for event in events:
        for part in event['participants']:
            if part['mode'] == '在场' or (not scene and part['mode'] == '场外'):
                meetings.setdefault(part['cast_id'], set()).add(event['event_id'])
    if not events and stage == 'volume':
        for cid, c in cards.items():
            for enc in (c.get('character_outline') or {}).get('encounters') or ():
                if isinstance(enc, dict) and enc.get('event_id') and enc.get('placement') != 'background':
                    meetings.setdefault(cid, set()).add(enc['event_id'])
    selected = set(meetings) if events else {
        cid for cid, c in cards.items() if not present or cid in present or c.get('name') in present}
    for cid, c in cards.items():
        first = c.get('first_appear_chapter')
        status = c.get('lifecycle_status')
        explicit = cid in meetings or (present and (cid in present or c.get('name') in present))
        if (status in ('dead', 'retired') or (chapter and type(first) is int and first > chapter)
                or (scene and status == 'unintroduced' and not explicit and not (type(first) is int and chapter and first <= chapter))):
            selected.discard(cid)
    result = []
    for cid, c in cards.items():
        if cid not in selected:
            if not scene:
                result.append({k: c[k] for k in IDENTITY if c.get(k)})
            continue
        card = profile_card(c, stage)
        _separate_opening(card, chapter)
        if scene and (events or stage == 'script'):
            card.pop('character_outline', None)
        peers = selected - {cid}
        if meetings and (events or cid in meetings):
            peers = {other for other in peers if meetings[cid].intersection(meetings.get(other, set()))}
        names = {cards[k].get('name') for k in peers if k in cards and cards[k].get('name')}
        if 'asymmetric_relations' in card:
            if stage == 'director' and not events and not present and not card.get('character_outline'):
                # A legacy selection pass may only have name-based leads. Missing
                # profiles remain possible acquaintances, never inferred attendees.
                roster_names = {row.get('name') for row in cards.values()}
                names.update(r['target_name'] for r in card['asymmetric_relations']
                             if isinstance(r, dict) and r.get('target_name') and r['target_name'] not in roster_names)
            encounters = (card.get('character_outline') or {}).get('encounters') or []
            own_meetings = ([e for e in events if e['event_id'] in meetings.get(cid, set())] if events else encounters)
            card['asymmetric_relations'] = relations(card, peers, names, stage, meetings=own_meetings)
        if stage == 'batch':
            card['arc_milestones'] = [a for a in card.get('arc_milestones') or ()
                                      if isinstance(a, dict) and a.get('status') == 'active']
            if events:
                outline = card.get('character_outline') or {}
                relevant = [e for e in outline.get('encounters') or () if e.get('event_id') in meetings[cid]]
                linked = {key for e in relevant for key in e.get('personal_event_ids') or ()}
                linked.update(key for e in events for p in e['participants'] if p['cast_id'] == cid
                              for key in p.get('personal_event_ids') or ())
                if outline:
                    card['character_outline'] = {
                        'objective': outline.get('objective'), 'encounters': relevant,
                        'personal_events': [e for e in outline.get('personal_events') or ()
                                            if e.get('event_id') in meetings[cid] | linked]}
        result.append(card)
    return result


def chapter_profiles(payload: Row, *, director: bool) -> list[Row]:
    from nw.cast_events import event_rows
    detail = payload.get('current_detailed_chapter') or {}
    decision = {} if director else (payload.get('substep_4a_director') or {})
    events = event_rows(detail) or event_rows(decision)
    present = {x for x in (detail.get('present_cast_ids') or decision.get('characters') or ())
               if isinstance(x, str)}
    people = payload.get('character_cards') or []
    book = payload.get('book_outline') or {}
    if (director and not events and not present and book.get('protagonist_events')
            and (book.get('single_volume') or (payload.get('volume_outline') or {}).get('reused_from_book'))):
        # A short book has no 3B debut date. Its current encounters can nominate
        # candidates without declaring they have met or inviting future actors.
        main = {row['event_id'] for row in book['protagonist_events']}
        linked = {eid for row in book['protagonist_events'] for eid in row.get('encounter_ids') or ()}
        for card in people:
            plan = card.get('character_outline') or {}
            if (card.get('character_tier') == 'protagonist' or identity(card) == 'char_1'
                    or (card.get('name') and card.get('name') == book.get('protagonist_name'))
                    or any(e.get('event_id') in linked or main.intersection(e.get('main_event_ids') or ())
                           for e in plan.get('encounters') or ())
                    or plan.get('personal_events')):
                present.add(identity(card))
            elif not plan and card.get('lifecycle_status') != 'unintroduced':
                present.add(identity(card))
    return profile_rows(people, 'director' if director else 'script', events,
                        present=present, chapter=payload.get('chapter_index'))


def profile_text(card: Row, stage: str) -> str:
    """Display one short value once per person. Preserve direction on each paired judgement."""
    from nw.context.briefing_compiler import _format_value
    from nw.director_lens import clip_clean_sentence
    seen: set[str] = set()

    def parts(body: Row, labels: dict[str, str]) -> str:
        pieces = []
        for key, label in labels.items():
            if not body.get(key) and not (key == 'trust' and body.get(key) == 0):
                continue
            limit = 100 if key in ('knowledge_scope', 'ability_limits', 'golden_finger', 'knows_about_target', 'current_state') else 70
            raw = _recent(body[key], limit) if key in (*STATE, 'knowledge_scope', 'knows_about_target') else body[key]
            value = clip_clean_sentence(_format_value(raw, limit + 40), limit)
            if not value or value in seen:
                continue
            seen.add(value)
            pieces.append(f'{label}：{value}')
        return '；'.join(pieces)

    labels = {**STATE, 'knowledge_scope': '本人所知', **STAGES[stage], 'text': '概况'}
    if card.get('opening_context') or card.get('updated_at_chapter'):
        labels.update({key: '起初' + label for key, label in COGNITION.items()})
    text = parts(card, labels)
    lines = [text] if text else []
    if (stage == 'volume' or not card.get('current_state')) and card.get('opening_context'):
        if history := parts(card['opening_context'], {**CHOICE, 'current_mood': '当时心情'}):
            lines.append('人物起点　' + history)
    for rel in card.get('asymmetric_relations') or ():
        seen.clear()
        target = rel.get('target_name') or rel.get('target_id')
        if details := parts(rel, {**RELATION, **PLANNED_RELATION}):
            lines.append(f"对{target}　{details}")
        if changes := rel.get('attitude_evolution_stages'):
            if isinstance(changes, list):
                for change in changes:
                    seen.clear()
                    evidence = parts(change, {'event_id': '交集', 'time_id': '时期', 'before': '原先',
                                              'trigger': '若发生', 'after': '才可能'})
                    if evidence:
                        lines.append(f'对{target}的变化设想　{evidence}')
            else:
                lines.append(f'对{target}的变化设想　{str(changes)[:140]}')
    return '\n  '.join(lines)


def chapter_profile_text(card: Row, *, director: bool) -> str:
    role = f"（{card['role']}）" if card.get('role') else ''
    if card.get('lifecycle_status') == 'unintroduced':
        role += '〔尚未确认登场〕'
    details = profile_text(card, 'director' if director else 'script')
    return f"- {identity(card)}「{card.get('name', '')}」{role}" + (f"　{details}" if details else '')


def milestone_text(row: Row, *, author: bool = False) -> str:
    values = [row.get('stage')]
    if author:
        values.append(row.get('trigger'))
    if author or row.get('status') == 'done':
        values.append(row.get('shift') or row.get('change'))
    if author:
        values.append(row.get('status'))
    return ' / '.join(dict.fromkeys(str(value).strip() for value in values if value))


def writer_spine(spine: Row | None) -> Row:
    """Retain placement, not a second copy of the designer's power and reveal plan."""
    return {k: v for k, v in (spine or {}).items() if k in (
        'chapter_index', 'chapter_title', 'volume_title', 'volume_stage', 'protagonist_predicament')}


def writer_actor(card: Row, cid: str, scene: Row, pov: str, names: dict[str, str]) -> Row:
    """The writer can use a witness's own judgement and other people's visible conduct."""
    from nw.context.briefing_compiler import _strip_blindspot_spoiler_clauses, _strip_non_pov_hidden_power
    events = scene.get('cast_events') or ()
    own = cid == pov
    public = ('name', 'role', 'character_tier', 'identity_and_appearance', 'public_persona', 'public_mask',
              'speech_and_habits', 'appellations', 'voice', 'physical_state', 'ability_limits', 'memory_anchor')
    private = (*CHOICE, *MANNER, *STATE, 'initial_distance_to_protagonist', 'values_and_worldview_scale',
               'life_background', 'personal_key_events', 'emotional_traits', 'arc_type', 'updated_at_chapter',
               'cognitive_baseline', 'bound_attitudes', 'first_appear_chapter', 'opening_context', 'text')
    keys = (*public, *private) if own else public
    body = {k: card[k] for k in keys if card.get(k)}
    # The author's complete power design is independent of a person's current
    # training and discoveries. Use actual limits, the witness's knowledge and
    # the approved encounter for those, including the instant of a revelation.
    body.pop('golden_finger', None)
    body.pop('public_knowledge_scope', None)
    if own:
        _separate_opening(body, scene.get('chapter_index'))
        body.pop('first_appear_chapter', None)
        for key in ('current_state', 'knowledge_scope', 'physical_state'):
            if body.get(key):
                body[key] = _recent(body[key], 105)
        if card.get('arc_milestones'):
            body['arc_milestones'] = [
                {k: m[k] for k in ('stage', 'status', 'chapter', 'change', 'shift')
                 if m.get(k) and (k not in ('change', 'shift') or m.get('status') == 'done')}
                for m in card['arc_milestones'] if isinstance(m, dict) and m.get('status') in ('done', 'active')]
        if body.get('opening_context') or any(k in body for k in CHOICE):
            body.pop('text', None)
    elif body.get('ability_limits'):
        body['ability_limits'] = _strip_non_pov_hidden_power(body['ability_limits'])
    for key in (*COGNITION, 'knowledge_scope', 'public_knowledge_scope', 'ability_limits'):
        if isinstance(body.get(key), str):
            body[key] = _strip_blindspot_spoiler_clauses(body[key])
    # The card may contrast someone's present judgement with an author-only
    # correction. Keep one judgement per dimension. The actual scene and facts
    # supply any discoveries beyond it, not the rest of the author's notes.
    for key in (*COGNITION, 'ooc_redline'):
        if isinstance(body.get(key), str):
            head, stop, _ = body[key].partition('。')
            body[key] = head + stop
            if key in COGNITION and body.get('opening_context') and body[key] and not body[key].startswith('起初'):
                body[key] = '起初' + body[key]
    groups = [{p['cast_id'] for p in event.get('participants') or () if p.get('mode') == '在场'}
              for event in events]
    peers = ({person for group in groups if cid in group for person in group} if groups else
             {pov, *(scene.get('characters') or ())}) - {cid}
    links = relations(card, peers, {names[k] for k in peers if k in names}, 'writer')
    visible = []
    for rel in links:
        if rel.get('initial_status') == 'strangers_at_ch1' and not card.get('updated_at_chapter'):
            continue
        if not own:
            # An outsider can observe how someone addresses them. Their private
            # assessment, degree of trust and unspoken history are inaccessible.
            rel = {k: rel[k] for k in ('target_id', 'target_name', 'surface_attitude') if rel.get(k)}
        elif rel.get('knows_about_target'):
            rel['knows_about_target'] = _strip_blindspot_spoiler_clauses(rel['knows_about_target'])
        if set(rel) - {'target_id', 'target_name'}:
            visible.append(rel)
    if visible:
        body['asymmetric_relations'] = visible
    return body
