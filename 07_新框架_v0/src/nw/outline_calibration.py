"""Apply corrections to an existing author outline without regenerating other volumes."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


def _present(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value not in (None, [], {})


def _overlay(original: dict, patch: dict) -> dict:
    """Omitted and blank values never erase data held by the previous step."""
    merged = dict(original)
    for field, value in patch.items():
        if not _present(value):
            continue
        old = original.get(field)
        if isinstance(old, dict) and isinstance(value, dict):
            merged[field] = _overlay(old, value)
        elif isinstance(old, dict):
            raise ValueError(f'2D 请沿用 {field} 的原有对象格式。')
        else:
            merged[field] = value
    return merged


def _correct_rows(
    rows: list[dict],
    updates: list[dict],
    key: str,
    *,
    allow_new: bool = False,
) -> list[dict]:
    result = list(rows)
    positions: dict[str, list[int]] = {}
    for i, item in enumerate(rows):
        if isinstance(item, dict):
            positions.setdefault(str(item.get(key, '')).strip(), []).append(i)
    seen: set[str] = set()
    for update in updates:
        uid = str(update.get(key) or '').strip() if isinstance(update, dict) else ''
        if not uid or uid in seen:
            raise ValueError(f'2D 校准条目缺少或重复使用 {key}。')
        seen.add(uid)
        matches = positions.get(uid, [])
        if not matches and allow_new:
            result.append(dict(update))
            continue
        if len(matches) != 1:
            raise ValueError(f'2D 无法在原大纲中唯一定位 {key}={uid}。')
        index = matches[0]
        result[index] = _overlay(rows[index], {k: v for k, v in update.items() if k != key})
    return result


def merge_outline_updates(
    original: dict[str, Any],
    updates: dict[str, Any],
    normalize_arcs: Callable[[Any], list[dict]] | None = None,
) -> dict[str, Any]:
    """Match corrections by the stable keys already used in 1B and old 2D outputs."""
    from nw.major_event_specs import (
        normalize_book_major_events,
        normalize_macro_landmarks_and_bosses,
        normalize_major_event_blueprint,
    )

    result = dict(original)
    for key in ('text', 'opening_hook', 'opening_arc_promise', 'key_turns', 'antagonist_force', 'macro_events_and_schemes', 'consequence'):
        if _present(updates.get(key)):
            value = updates[key]
            if (key == 'macro_events_and_schemes' and isinstance(value, list)
                    and value and all(isinstance(item, str) and item.strip() for item in value)):
                # 1B accepts an ordered list. The persisted book stores this
                # field as text, so use the same projection for 2D revisions.
                value = '；'.join(item.strip() for item in value)
            if not isinstance(value, str):
                raise ValueError(f'2D 请沿用 {key} 的原有文本格式。')
            result[key] = value.strip()
    if _present(updates.get('finale_master_event')):
        finale = normalize_major_event_blueprint(updates['finale_master_event'])
        if not isinstance(finale, dict) or not finale:
            raise ValueError('2D 请用原有大事件格式修正终局。')
        result = _overlay(result, {'finale_master_event': finale})

    for group, key in (('volume_roadmap', 'volume_index'), ('book_major_events', 'event_index'), ('sub_arcs', 'id')):
        rows = updates.get(group)
        if not _present(rows):
            continue
        if not isinstance(rows, list):
            raise ValueError(f'2D 的 {group} 应当为数组。')
        previous = original.get(group) or []
        if previous:
            result[group] = _correct_rows(previous, rows, key)
        elif group == 'book_major_events':
            # Legacy 1B deliverables sometimes omitted this group entirely.
            result[group] = normalize_book_major_events(rows)
        elif group == 'sub_arcs' and callable(normalize_arcs):
            result[group] = normalize_arcs(rows)
        else:
            result[group] = _correct_rows([], rows, key, allow_new=True)

    if _present(updates.get('macro_landmarks_and_bosses')):
        group = 'macro_landmarks_and_bosses'
        previous = original.get(group) or {}
        changed = updates[group]
        if not previous:
            result[group] = normalize_macro_landmarks_and_bosses(changed)
        elif isinstance(changed, dict):
            result[group] = dict(previous)
            for kind in ('landmarks', 'boss_ladder'):
                if rows := changed.get(kind) or (changed.get('bosses') if kind == 'boss_ladder' else None):
                    result[group][kind] = _correct_rows(previous.get(kind, []), rows, 'name')
        else:
            raise ValueError('2D 请按 landmarks 或 boss_ladder 修正原有条目。')

    if result != original and _present(updates.get('calibration_notes')):
        result['calibration_notes'] = str(updates['calibration_notes']).strip()
    return result
