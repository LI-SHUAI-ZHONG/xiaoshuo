"""Chapter-specific projections. Keep the source outline and author promises intact."""
from __future__ import annotations

import re
from typing import Any


def promise_reveal_chapter(due: Any) -> int | None:
    """A volume number, a relative interval or a conditional date cannot unlock a secret."""
    value = re.sub(r'\s+', '', str(due or '')).rstrip('。')
    match = re.fullmatch(r'(?:第)?(\d+)章?(?:才可|可|再)?(?:回收|揭晓|揭露|兑现|揭示|解锁)?', value)
    return int(match[1]) if match else None


def chapter_promise_scope(payload: dict) -> dict:
    """Give 4A/4B the current installment of a plan, independently of transport."""
    detail = payload.get('current_detailed_chapter')
    if not isinstance(detail, dict):
        detail = {}
    if detail.get('event_progression') and payload.get('world_cards'):
        # The 2C clock holds whole offstage stories, including future decisions.
        # 3B/3C already selected today's installment in offscreen_clock_tick and
        # cast_events. Preserve an explicit reference to a source field.
        selected_worlds = []
        for card in payload['world_cards']:
            if not isinstance(card, dict):
                continue
            cid = card.get('id') or card.get('card_id')
            if cid not in ('world_independent_subplots', 'world_villain_schemes'):
                selected_worlds.append(card)
                continue
            keys = {ref.get('field') for ref in detail.get('world_refs') or ()
                    if isinstance(ref, dict) and ref.get('world_card') == cid and isinstance(ref.get('field'), str)}
            if keys:
                selected_worlds.append({k: v for k, v in card.items() if k in keys or k in ('id', 'card_id', 'title')})
        payload = {**payload, 'world_cards': selected_worlds}
    if not payload.get('active_promises'):
        return payload
    chapter = str(payload.get('chapter_index') or detail.get('chapter_index') or '')
    current = str(detail.get('event_progression') or '')
    locks = payload.get('secret_locks') or {}
    forbidden = [str(t) for t in locks.get('forbidden_terms') or () if t]
    forbidden.extend(str(row['secret']) for row in locks.get('active_locks') or ()
                     if isinstance(row, dict) and row.get('secret'))
    hook = str(detail.get('chapter_hook') or '')
    people = set(detail.get('present_cast_ids') or ())
    events = set(detail.get('event_ids') or ()) | set(detail.get('main_event_ids') or ())
    people.update(p.get('id') for p in detail.get('transient_l3_cast') or () if isinstance(p, dict))
    for event in detail.get('cast_events') or ():
        if isinstance(event, dict):
            events.add(event.get('event_id'))
            people.update(p.get('cast_id') for p in event.get('participants') or () if isinstance(p, dict))
    selected = []
    for item in payload['active_promises']:
        if not isinstance(item, dict):
            continue
        setup = str(item.get('setup') or item.get('description') or '').strip()
        answer = str(item.get('payoff') or item.get('next_step') or '').strip()
        due = str(item.get('due') or item.get('payoff_chapter') or '').strip()
        reveal = promise_reveal_chapter(due)
        scheduled = reveal is not None and str(reveal) == chapter
        # An explicit reveal in the approved action also works for condition-based promises.
        disclosed = bool(answer and answer in current and (reveal is None or (chapter.isdigit() and reveal <= int(chapter))))
        row = {'setup': setup}
        if item.get('id'):
            row['id'] = item['id']
        if due:
            row['due'] = due
        if answer and (scheduled or disclosed) and not any(t in answer for t in forbidden):
            row['payoff'] = answer
        elif answer:
            if answer in hook:
                hook = ''
            if answer in setup:
                row['setup'] = setup.replace(answer, '（未揭晓）')
            if due and answer in due:
                row['due'] = due.replace(answer, '（未揭晓）')
        # Author titles can name the culprit. Keep only titles already visible in the setup.
        title = str(item.get('title') or '').strip()
        if title and (title in row['setup'] or title in current or row.get('payoff')):
            row['title'] = title
        if setup or row.get('payoff') or row.get('title'):
            relevant = any(token and token in current for token in (setup, title, str(row.get('id') or '')))
            # The link selects a clue. Only the approved timing can release the answer.
            linked = bool(people.intersection(item.get('cast_ids') or ()) or
                          events.intersection(item.get('event_ids') or ()))
            if (item.get('cast_ids') or item.get('event_ids')) and not (linked or scheduled or disclosed or relevant):
                continue
            relevant = relevant or linked
            selected.append((scheduled, relevant, row))
    selected.sort(key=lambda entry: entry[:2], reverse=True)
    result = {**payload, 'active_promises': [row for _, _, row in selected]}
    if detail.get('chapter_hook') and not hook:
        result['current_detailed_chapter'] = {k: v for k, v in detail.items() if k != 'chapter_hook'}
    return result


def promise_brief(scoped: dict) -> str:
    rows = []
    for item in scoped.get('active_promises') or ():
        if len(rows) >= 8 and not item.get('payoff'):
            continue
        parts = [item.get('setup') or item.get('title') or '前文线索']
        if due := item.get('due'):
            parts.append(f'原定回收：{due}')
        if answer := item.get('payoff'):
            parts.append(f'本章可揭示：{answer}')
        rows.append('- ' + '｜'.join(parts))
    return '\n'.join(['## 前文留下的线索（按本章经历取用，时机未到可搁置）', *rows]) if rows else ''


def align_chapter_delivery(card: dict, *, approved_result: str) -> dict:
    """Run after the reader gate sees the unmodified candidate, before confirmation."""
    result = dict(card)
    if approved_result:
        result['consequence'] = approved_result
        if 'planned_result' in result:
            result['planned_result'] = approved_result
    elif result.get('planned_result') and not result.get('consequence'):
        result['consequence'] = result['planned_result']
    script = card.get('chapter_script') or []
    if script and not result.get('consequence'):
        last = script[-1]
        if outcome := last.get('exit_momentum') or last.get('state_delta'):
            result['consequence'] = outcome
    if len(script) == 1:
        scene = dict(script[0])
        if not scene.get('scene_pov') or scene['scene_pov'] == card.get('pov'):
            for key in ('protagonist_inner_shift', 'solo_thinking_and_prep', 'causal_order_note',
                        'event_closure_and_aftermath'):
                note = card.get(key)
                if note and not scene.get(key) and str(note) not in str(scene.get('action_and_natural_turn') or ''):
                    scene[key] = note
        result['chapter_script'] = [scene]
    return result


def visible_chapter_hook(hook: str, detail: dict, scoped: dict, forbidden: list[str]) -> bool:
    """A copy of an author-only note is not evidence that the viewpoint witnessed it."""
    if not hook or any(term in hook for term in forbidden if term):
        return False
    approved = str(detail.get('event_progression') or '')
    if hook in approved:
        return True
    if hook == detail.get('offscreen_clock_tick'):
        return False
    if hook == detail.get('chapter_hook'):
        return any(row.get('payoff') == hook for row in scoped.get('active_promises') or ())
    return True


def split_legacy_script(scene: dict, index: int) -> dict:
    """Older, unnumbered scripts can also be dispatched one scene per call."""
    beat = scene['chapter_script'][index - 1]
    local = {key: scene[key] for key in (
        'title', 'goal', 'function', 'story_time', 'visibility', 'narrative_person', 'target_words_hint',
        'chosen_craft', 'paradigm_id', 'stage_engine', 'forbidden_spoiler_terms', 'entering_state',
    ) if key in scene}
    if index == len(scene['chapter_script']):
        local.update({k: scene[k] for k in ('planned_result', 'chapter_hook') if k in scene})
    roster = scene.get('characters') or []
    present = beat.get('present_cast_ids')
    people = [cid for cid in roster if cid in present] if isinstance(present, list) else []
    allowed = [b['pov'] for b in scene.get('secondary_pov_beats') or () if isinstance(b, dict) and b.get('pov')]
    pov = beat.get('scene_pov') if beat.get('scene_pov') in allowed else scene['pov']
    local['pov'] = pov
    local['characters'] = people if pov in people else roster
    if moods := scene.get('character_initial_moods'):
        local['character_initial_moods'] = {k: v for k, v in moods.items() if k in local['characters']}
    local['chapter_script'] = [beat]
    local['allowed_disclosure'] = str(beat.get('knowledge_boundary') or '只采用本场视角亲历或已获知的信息')
    return local
