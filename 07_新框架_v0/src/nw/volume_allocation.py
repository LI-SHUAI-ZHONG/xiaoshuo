"""Keep a single set of chapter assignments across volume and rolling planning."""
from __future__ import annotations

from typing import Any

from nw.outline_refinement import _parse_chapter_num


def _slot_rows(rows: Any) -> dict[int, dict[str, Any]]:
    by_chapter: dict[int, dict[str, Any]] = {}
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            number = _parse_chapter_num(row.get('chapter_index') or row.get('chapter'))
            if number and number > 0:
                by_chapter[number] = row
    return by_chapter


def _has_assignment(row: dict[str, Any]) -> bool:
    return any(isinstance(row.get(key), str) and row[key].strip() for key in ('plot_mission', 'mission'))


def unassigned_chapters(volume: dict[str, Any], start: int, end: int) -> list[int]:
    """An index, a rhythm label or a list of actors alone cannot replace an event."""
    slots = _slot_rows(volume.get('chapter_slots'))
    return [ch for ch in range(start, end + 1) if not _has_assignment(slots.get(ch, {}))]


def validate_new_allocations(rows: Any, missing: list[int] | None = None) -> None:
    assignments = _slot_rows(rows)
    if not assignments or len(assignments) != len(rows):
        raise ValueError('分章安排需要可辨认且不重复的章号')
    if missing is not None and set(assignments) != set(missing):
        raise ValueError(f'请只补齐尚未分配的章号 {missing}')
    for ch, row in assignments.items():
        if not _has_assignment(row):
            raise ValueError(f'第{ch}章缺少分到的事件经过（plot_mission）')


def merge_allocations(original: Any, additions: Any) -> list[dict[str, Any]]:
    """Fill missing plot assignments while retaining 3A metadata and future chapters."""
    assigned = _slot_rows(original)
    for ch, row in _slot_rows(additions).items():
        prior = assigned.get(ch, {})
        if not _has_assignment(prior):
            keep = {k: v for k, v in prior.items() if v and k not in ('mission', 'plot_mission')}
            assigned[ch] = {**row, **keep, 'chapter_index': ch}
    return [assigned[ch] for ch in sorted(assigned)]


def volume_last_chapter(volume: dict[str, Any], book: dict[str, Any], index: int) -> int | None:
    """Respect an explicit volume end. Partial chapter slots do not indicate an end."""
    from nw.workflow_v2 import _parse_chapter_bounds

    for row in book.get('volume_roadmap') or ():
        if isinstance(row, dict) and str(row.get('volume_index')) == str(index):
            span = row.get('chapter_span') or row.get('chapter_range')
            if span:
                end = _parse_chapter_bounds({'chapter_range': span}, 0)[1]
                if end:
                    return end
    stages = volume.get('volume_stages')
    if isinstance(stages, list) and stages and all(isinstance(r, dict) and r.get('chapter_range') for r in stages):
        return max(_parse_chapter_bounds(r, 0)[1] for r in stages) or None
    return None
