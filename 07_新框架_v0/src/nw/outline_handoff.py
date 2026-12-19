"""Stable identities shared by the book plan and the cast, independent of narrative prose."""

from collections.abc import Iterable
from typing import Any


def _first_text(row: dict[str, Any], *keys: str) -> str:
    return next((v.strip() for key in keys if isinstance(v := row.get(key), str) and v.strip()), '')


def outline_protagonist_name(outline: dict[str, Any]) -> str:
    protagonist = outline.get('protagonist')
    return _first_text(outline, 'protagonist_name') or (
        _first_text(protagonist, 'name') if isinstance(protagonist, dict) else ''
    )


def outline_cast_rows(outline: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep older name-only lists as references. Never invent a stable ID or a debut."""
    cast = outline.get('core_cast')
    rows = []
    for item in cast if isinstance(cast, list) else ():
        if isinstance(item, str):
            item = {'name': item}
        if not isinstance(item, dict):
            continue
        fields = {
            'name': _first_text(item, 'name', 'character_name'),
            'id': _first_text(item, 'id', 'card_id', 'character_id', 'char_id'),
            'role': _first_text(item, 'role', 'identity'),
            'appear_stage': _first_text(item, 'appear_stage', 'first_appear_stage'),
            'story_function': _first_text(item, 'story_function'),
            'outlook': _first_text(item, 'outlook'),
        }
        if fields['name']:
            row: dict[str, Any] = {key: value for key, value in fields.items() if value}
            if item.get('name_pending') is True:
                row['name_pending'] = True
            if 'encounter_ids' in item:
                row['encounter_ids'] = item['encounter_ids']
            rows.append(row)
    return rows


def validate_outline_cast(outline: dict[str, Any]) -> None:
    """Only check identity pairs when 1B actually supplies stable IDs."""
    ids: set[str] = set()
    names: set[str] = set()
    cast = outline.get('core_cast')
    for item in cast if isinstance(cast, list) else ():
        if not isinstance(item, dict) or 'name_pending' not in item:
            continue
        if type(item['name_pending']) is not bool:
            raise ValueError('大纲人物的 name_pending 只能是布尔值，姓名已定时可省略。')
        if item['name_pending'] and not (
            _first_text(item, 'id', 'card_id', 'character_id', 'char_id')
            and _first_text(item, 'name', 'character_name')
        ):
            raise ValueError('大纲待定名人物需要稳定 id 和可指认的身份称呼 name。')
    for row in outline_cast_rows(outline):
        if 'encounter_ids' in row:
            events = row['encounter_ids']
            if (not isinstance(events, list)
                    or any(not isinstance(e, str) or not e.startswith('X-') or not e[2:].strip() or e != e.strip()
                           for e in events)
                    or len(set(events)) != len(events)):
                raise ValueError(f"请为「{row['name']}」用 encounter_ids 数组列出不同的交集编号，如 X-01。")
        if not (cid := row.get('id')):
            continue
        if cid in ids or row['name'] in names:
            raise ValueError(f"大纲人物清单的姓名与 ID 重复或冲突，请核对「{row['name']}」和「{cid}」。")
        ids.add(cid)
        names.add(row['name'])


def bind_cast_names(
    outline: dict[str, Any], cards: Iterable[dict[str, Any]], *, existing: Iterable[dict[str, Any]] = (),
) -> dict[str, Any]:
    """Resolve only explicitly unnamed identities in a working view. Preserve the saved story."""
    roster = outline_cast_rows(outline)
    pending = {r['id']: r['name'] for r in roster if r.get('id') and r.get('name_pending')}
    if not pending:
        return outline
    validate_outline_cast(outline)
    owners = {r['name']: r.get('id') for r in roster}
    saved = {c['card_id']: c['body']['name'] for c in existing
             if c.get('kind') == 'character' and c.get('card_id') and (c.get('body') or {}).get('name')}
    owners.update({name: cid for cid, name in saved.items()})
    bindings: dict[str, str] = {}
    for card in cards:
        cid = _first_text(card, 'id', 'card_id', 'character_id', 'char_id')
        name = _first_text(card, 'name', 'character_name')
        if name in pending.values():
            raise ValueError(f'2B 请为「{name}」保留大纲编号并给出正式姓名，不能把身份称呼另建为人物。')
        if cid in pending:
            if not name or cid in bindings or (cid in saved and name != saved[cid]):
                raise ValueError(f'2B 请核对「{pending[cid]}」的编号 {cid}，同一人物只能有一个已定姓名。')
            bindings[cid] = name
        if name and cid and owners.setdefault(name, cid) != cid:
            raise ValueError(f'2B 姓名「{name}」与已有编号冲突，请核对 {cid}。')
    if not bindings:
        return outline
    bound = {**outline, 'core_cast': roster}
    hero = outline_protagonist_name(outline)
    for row in roster:
        if (cid := row.get('id')) in bindings:
            if row['name'] == hero:
                bound['protagonist_name'] = bindings[cid]
            row['name'] = bindings[cid]
            row.pop('name_pending')
    return bound


def needed_for_opening(row: dict[str, Any]) -> bool:
    # Later volumes have their own openings. Only unambiguous first-book markers count.
    return row.get('appear_stage', '').replace(' ', '') in {
        '开篇', '开局', '开卷', '卷一开篇', '卷1开篇', '第一卷开篇', '第1卷开篇', '首卷开篇',
    }


def inherit_outline_cast_fields(outline: dict[str, Any], cards: list[dict[str, Any]]) -> None:
    """Complete only exact matches to the saved, unique name/ID pairs before 2C."""
    outline = bind_cast_names(outline, cards)
    named = {row['name']: row for row in outline_cast_rows(outline) if row.get('id')}
    if not named:
        return
    for card in cards:
        row = named.get(_first_text(card, 'name'))
        if not row:
            continue
        cid = next((str(value).strip() for key in ('id', 'card_id', 'character_id', 'char_id')
                    if (value := card.get(key)) is not None and str(value).strip()), '')
        if cid and cid != row['id']:
            continue  # The 2B consistency check reports conflicts instead of overwriting them.
        if not cid:
            card['id'] = row['id']
        if row.get('appear_stage') and not _first_text(card, 'appear_stage', 'first_appear_stage'):
            card['appear_stage'] = row['appear_stage']
            card['first_appear_stage'] = row['appear_stage']
        if row.get('story_function') and not _first_text(card, 'story_function'):
            card['story_function'] = row['story_function']
