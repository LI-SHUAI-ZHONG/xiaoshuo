"""Carry a small role across assignments without converting a plan into a biography."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import re
from typing import Any, Iterable

from nw.cards import CHARACTER_TEXT_FIELDS, _body
from nw.story_threads import chapter_number

Row = dict[str, Any]
_IDENTITY = ('name', 'role', 'location', 'world_binding', 'social_status', 'faction', 'permissions',
             'identity_expertise', 'public_persona', 'speech_and_habits', 'resources_held',
             'knowledge_scope', 'knowledge_source', 'public_knowledge_scope')
_DESIGN = ('function', 'disclosure', 'own_errand')


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _identity(row: Row, chapter: int, index: int) -> Row:
    label = _text(row.get('name')) or _text(row.get('role'))
    cid = _text(row.get('id')) or _text(row.get('cast_id')) or f'l3_ch{chapter}_{index}'
    return {**row, 'id': cid, 'name': label}


def normalize_transients(rows: list[Row] | None, chapter_index: int, cards: Iterable[Row] = ()) -> list[Row]:
    """Assign IDs once, including to a shopkeeper who has only a local designation."""
    if rows is None:
        return []
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise ValueError('请将本章临时人物放入 transient_l3_cast 数组。')
    reserved = {c['card_id'] for c in cards if c.get('kind') != 'character' and c.get('card_id')}
    result = []
    seen = set()
    for i, original in enumerate(rows, 1):
        row = _identity(deepcopy(original), chapter_index, i)
        if not row['name']:
            raise ValueError('临时人物可用本章能辨认的称呼或职业，不必专门起名。')
        cid = row['id']
        if cid in reserved or cid in seen:
            raise ValueError(f'请核对第{chapter_index}章临时人物编号 {cid}，同一个人只列一次。')
        if original.get('cast_id') and original['cast_id'] != cid:
            raise ValueError(f'第{chapter_index}章临时人物 {cid} 的 id 与 cast_id 不一致。')
        seen.add(cid)
        result.append(row)
    return result


def _records(cards: Iterable[Row], before: int | None = None) -> dict[str, list[Row]]:
    """Prefer a chapter card over its volume assignment, including an intentional cut."""
    chapters: dict[int, tuple[str, Row]] = {}
    for card in cards:
        body = card.get('body') or {}
        if card.get('kind') == 'volume':
            for detail in body.get('detailed_chapters') or ():
                if isinstance(detail, dict) and type(n := detail.get('chapter_index')) is int:
                    chapters.setdefault(n, ('章纲预排', detail))
        elif card.get('kind') == 'chapter' and (n := chapter_number(card)):
            chapters[n] = ('章卡预排', body)
    grouped = defaultdict(list)
    for n in sorted(chapters):
        if before is not None and n >= before:
            break
        status, body = chapters[n]
        summary = _text(body.get('actual_summary'))
        for i, raw in enumerate(body.get('transient_l3_cast') or (), 1):
            if not isinstance(raw, dict):
                continue
            person = _identity(raw, n, i)
            if not person['name']:
                continue
            note = {key: person[key] for key in ('id', *_IDENTITY, *_DESIGN) if _text(person.get(key))}
            note.update(chapter_index=n, record_status=status)
            if not note.get('location') and _text(body.get('location')):
                note['location'] = body['location']
            if summary:
                # A mention in the accepted summary cannot certify all planned acts or disclosures.
                note['record_status'] = '定稿摘要未提及，保留身份供核对'
                for key in _DESIGN:
                    note.pop(key, None)
                for part in re.split(r'(?<=[。！？\n])', summary):
                    if person['name'] in part or _contains_id(part, person['id']):
                        note.update(record_status='定稿摘要提及', actual_excerpt=part.strip())
                        break
            grouped[person['id']].append(note)
    return grouped


def _contains_id(text: str, cid: str) -> bool:
    return bool(re.search(r'(?<![A-Za-z0-9_-])' + re.escape(cid) + r'(?![A-Za-z0-9_-])', text))


def recall_transients(cards: Iterable[Row], focus: Any, *, before: int | None = None, limit: int = 6) -> list[Row]:
    """Find candidates by exact ID, local name or role and place. Never merge by similarity."""
    if not focus or limit <= 0:
        return []
    cards = list(cards)
    formal = {c['card_id'] for c in cards if c.get('kind') == 'character'}
    text = str(focus)
    matches = []
    records = _records(cards, before)
    labels = defaultdict(set)
    for cid, history in records.items():
        for row in history:
            labels[row['name']].add(cid)
    for cid, history in records.items():
        if cid in formal:
            continue
        score = 0
        for row in history:
            name, role, place = row['name'], row.get('role', ''), row.get('location', '')
            named = len(name) >= 2 and name in text
            local = place and place in text and (named or (role and role in text))
            unique = named and name != role and len(labels[name]) == 1
            score = max(score, 3 if local else 2 if unique else 0)
        if _contains_id(text, cid):
            score = 4
        if score:
            note = dict(history[-1], first_appear_chapter=history[0]['chapter_index'])
            prior = next((r for r in reversed(history[:-1]) if r.get('actual_excerpt')), None)
            if prior and not note.get('actual_excerpt'):
                note['earlier_record'] = {k: prior[k] for k in ('chapter_index', 'actual_excerpt')}
            matches.append((score, note))
    matches.sort(key=lambda pair: (-pair[0], -pair[1]['chapter_index'], pair[1]['id']))
    return [row for _, row in matches[:limit]]


def _former_names(body: Row) -> list[str]:
    previous = (body.get('character_details') or {}).get('appellations')
    return previous.get('previous_names', []) if isinstance(previous, dict) else []


def can_rename(previous: Row, row: Row) -> bool:
    """Formal identities change only via an explicit link to the previous designation."""
    return (_text(previous.get('name')) in (_text(row.get('name')), _text(row.get('previous_name')))
            or _text(row.get('name')) in _former_names(previous))


def _join(*parts: Any) -> str:
    return '\n'.join(dict.fromkeys(p for v in parts if (p := _text(v))))


def _profile(row: Row) -> Row:
    """Keep the full character schema, including the structured source of compound fields."""
    from nw.substep_pipeline import normalize_character_card
    raw = deepcopy(row)
    for target, keys in {
        'want': ('own_errand',), 'ongoing_affairs': ('own_errand',),
        'story_function': ('story_connection', 'purpose', 'function'),
        'first_appear_stage': ('appear_stage',), 'change_conditions': ('exit_condition', 'exit_or_reappear'),
        'text': ('surface_and_hidden',),
    }.items():
        if not raw.get(target):
            raw[target] = next((raw[k] for k in keys if raw.get(k)), '')
    if source := _text(raw.get('knowledge_source')):
        raw['knowledge_scope'] = {'所知': raw['knowledge_scope'], '依据': source} if raw.get('knowledge_scope') else {'依据': source}
    world = {k: raw[k] for k in ('world_binding', 'social_status', 'faction', 'permissions') if raw.get(k)}
    if world.keys() - {'world_binding'}:
        raw['world_binding'] = world
    norm = normalize_character_card(raw)
    body = {k: _text(norm[k]) for k in CHARACTER_TEXT_FIELDS if _text(norm.get(k))}
    # A compatibility summary synthesized by the old normalizer can include private information.
    if not raw.get('text'):
        body.pop('text', None)
    for key in ('arc_milestones', 'asymmetric_relations', 'character_outline', 'bound_attitudes'):
        if norm.get(key):
            body[key] = norm[key]
    if details := {k: v for k, v in (norm.get('character_details') or {}).items()
                   if k in body and isinstance(v, (dict, list))}:
        body['character_details'] = details
    for key in ('lifecycle_status', 'character_tier'):
        body.pop(key, None)
    return body


def volume_character(row: Row, volume_index: int) -> Row:
    """Materialize a new volume actor. Only reviewed prose activates a planned appearance."""
    body = _profile(row)
    body.setdefault('role', f'第{volume_index}卷阶段性人物')
    body.update(visibility='public', lifecycle_status='unintroduced',
                character_tier='core' if row.get('character_tier') == 'core' else 'L2')
    if 'want' not in body and 'text' not in body:
        body['text'] = body.get('story_function') or body['role']
    first = str(row.get('first_appear_chapter') or '').strip()
    if first.isdecimal() and int(first) > 0:
        body['first_appear_chapter'] = int(first)
    return body


def _remember(body: Row, name: str) -> None:
    if name and name != body['name'] and name not in _former_names(body):
        prior = _text(body.get('appellations'))
        if name not in prior.splitlines():
            body['appellations'] = _join(prior, name)
        details = body.setdefault('character_details', {})
        original = details.get('appellations')
        if not isinstance(original, dict) or 'previous_names' not in original:
            details['appellations'] = {'previous_names': []}
            if original:
                details['appellations']['original'] = original
        details['appellations']['previous_names'].append(name)


def _supplement(previous: Row, row: Row) -> Row:
    """A replay can fill missing design, never replace accepted state or resurrect a retired card."""
    if _text(row.get('name')) in _former_names(previous):
        # The old volume entry is replayed along with its new_l2_cast update.
        return deepcopy(previous)
    body = deepcopy(previous)
    supplied = _profile(row)
    old_name = body['name']
    if not can_rename(previous, row):
        raise ValueError(f"人物 {row.get('id', '')} 已有姓名 {old_name}，补全真名时请注明 previous_name。")
    body['name'] = supplied['name']
    details = supplied.pop('character_details', {})
    # An earlier card may contain only the scope of a rumour, or only its source.
    # Fill a missing part without importing a later claim over the original scope.
    if not previous.get('updated_at_chapter'):
        from nw.substep_pipeline import normalize_character_card
        for key, label in (('knowledge_scope', '所知'), ('world_binding', 'world_binding')):
            if not previous.get(key) or not supplied.get(key):
                continue
            old = (previous.get('character_details') or {}).get(key) or {label: previous[key]}
            extra = details.get(key) or {label: supplied[key]}
            if isinstance(old, dict) and isinstance(extra, dict) and extra.keys() - old.keys():
                merged = {**extra, **old}
                body[key] = normalize_character_card({key: merged})[key]
                body.setdefault('character_details', {})[key] = merged
    for key, value in supplied.items():
        if not body.get(key) or (key == 'role' and re.fullmatch(r'第\d+卷阶段性人物', body[key])):
            body[key] = value
            if key in details:
                body.setdefault('character_details', {})[key] = details[key]
    _remember(body, old_name)
    if row.get('character_tier') == 'core' and body.get('character_tier') in ('L2', 'supporting'):
        body['character_tier'] = 'core'
    return body


def volume_actors(cards: Iterable[Row], rows: Iterable[Row], volume_index: int) -> dict[str, Row]:
    """Return changed formal bodies by ID, preserving the earliest assignment across promotions."""
    cards = list(cards)
    original = {c['card_id']: c['body'] for c in cards if c.get('kind') == 'character'}
    reserved = {c['card_id'] for c in cards if c.get('kind') != 'character' and c.get('card_id')}
    history = _records(cards)
    changes = {}
    names = {c['name']: cid for cid, c in original.items() if c.get('name')}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not (name := _text(row.get('name'))):
            continue
        cid = _text(row.get('id')) or f'l2_v{volume_index}_{index}'
        if cid in reserved:
            raise ValueError(f'人物编号 {cid} 已用于其他卡片。')
        if name in names and names[name] != cid:
            if not row.get('id'):
                continue
            raise ValueError(f'{name} 已有对应人物，请核对编号。')
        old = changes.get(cid, original.get(cid))
        if old:
            body = _supplement(old, row)
        else:
            notes = history.get(cid, [])
            first = str(row.get('first_appear_chapter') or '').strip()
            if first.isdecimal() and int(first) > 0:
                notes = [note for note in notes if note['chapter_index'] <= int(first)]
            previous = {k: note[k] for note in notes for k in _IDENTITY if k in note}
            body = volume_character({**previous, **row}, volume_index)
            for note in notes:
                _remember(body, note['name'])
        if cid in history:
            first = history[cid][0]['chapter_index']
            body['first_appear_chapter'] = min(body.get('first_appear_chapter') or first, first)
        names[name] = cid
        if body != original.get(cid):
            changes[cid] = _body('character', body)
    return changes
