"""Editorial reads of the actual chapter batch, before it can be handed to 4A."""
from __future__ import annotations

import json
from typing import Any

from nw.book_design import design_values
from nw.volume_handoff import ability_tree


def select_book_basis(book: dict) -> dict:
    """Only the decisions the chapters can spend, never the whole ending or future cast."""
    book = design_values(book)
    keys = (
        'reader_promise', 'core_selling_point', 'combo_design_blueprint', 'protagonist_want',
        'conflict', 'no_easy_exit', 'golden_finger', 'story_drive_mode', 'protagonist_payoff_dna',
    )
    basis = {k: book[k] for k in keys if book.get(k)}
    if not basis.get('conflict') and book.get('core_conflict_direction'):
        basis['conflict'] = book['core_conflict_direction']
    tree = ability_tree(book.get('golden_finger_tree'))
    if current := {k: tree[k] for k in ('core_mechanism', 'hard_limits_and_risks') if tree.get(k)}:
        basis['golden_finger_tree'] = current
    elif not tree and isinstance(book.get('golden_finger_tree'), str):
        basis['golden_finger_tree'] = book['golden_finger_tree']
    return basis


def volume_review_briefing(payload: dict[str, Any]) -> str:
    """No generic volume generation brief here. The candidate must survive natural mode."""
    candidate = payload.get('candidate_volume_outline')
    if not isinstance(candidate, dict) or not candidate:
        raise ValueError('缺少待审的卷纲与逐章详纲。')
    if 'chapter_splits' in candidate and candidate.get('volume_stages'):
        candidate = {k: v for k, v in candidate.items() if k not in ('volume_arcs', 'text')}
    lines = []
    for label, item in (
        ('本书已经确定的追求与看点', select_book_basis(payload.get('book_outline') or {})),
        ('这一段的主角经历', payload.get('protagonist_events')),
        ('待审卷纲与本批逐章详纲', candidate),
        ('需要核实的问题', payload.get('substance_issues')),
    ):
        if item:
            lines.extend(['## ' + label, json.dumps(item, ensure_ascii=False)])
    return '\n'.join(lines)


def validate_volume_review(report: dict) -> None:
    if not isinstance(report, dict) or report.get('verdict') not in ('pass', 'rework_volume'):
        raise ValueError('卷纲审稿需要明确给出 pass 或 rework_volume。')
    if report.get('verdict') == 'rework_volume' and not revision_notes(report):
        raise ValueError('退修请指明出问题的阶段或章节及具体原因。')


def revision_notes(report: dict) -> list[str]:
    if report.get('verdict') != 'rework_volume':
        return []
    issues = report.get('weaknesses')
    rows = issues if isinstance(issues, list) else [issues]
    return [str(item).strip() for item in [*rows, report.get('surgical_upgrade')]
            if item and str(item).strip()]


def previous_volume_basis(cards: list[dict], previous: int, summary: str = '', *, before: int | None = None) -> str:
    """A planned ending is not a fact. Let the most recent accepted chapters qualify it."""
    from nw.story_threads import actual_arc_history, chapter_number, for_volume

    prev = next((c['body'] for c in cards if c.get('card_id') == f'volume_{previous}'), {})
    lines = []
    if summary or prev.get('ending_shift'):
        lines.append('前卷原定走向与记录（实际经过以定稿为准）\n' + (summary or str(prev['ending_shift'])))
    planned = [row.get('chapter_index') for row in prev.get('detailed_chapters') or () if isinstance(row, dict)]
    actual = {}
    for card in cards:
        body = card.get('body') or {}
        index = chapter_number(card)
        if ((prev or summary) and card.get('kind') == 'chapter' and index and body.get('actual_summary')
                and (before is None or index < before)
                and (not planned or index in planned)):
            actual[index] = str(body['actual_summary'])
    if actual:
        lines.append('前卷定稿实况')
        lines.extend(f'第{n}章 {actual[n]}' for n in sorted(actual)[-3:])
    book = next((c['body'] for c in reversed(cards) if c.get('kind') == 'plot'), {})
    arcs = for_volume(book.get('sub_arcs'), previous + 1)
    known = {a['id'] for a in arcs}
    arcs.extend(a for a in for_volume(prev.get('sub_arcs'), previous + 1)
                if a.get('volume_indices') and a['id'] not in known)
    lines.extend(actual_arc_history(cards, arcs, before=before, volume=previous + 1, shown=lines))
    return '\n'.join(lines)


def chapter_window(rows: list[dict], current: int, last: int | None) -> tuple[int, int] | None:
    """Continue from the first missing chapter without replacing any later approved plan."""
    existing = {row['chapter_index'] for row in rows}
    first = current
    while first in existing:
        first += 1
    if first > current + 2 or (last is not None and first > last):
        return None
    end = min(first + 5, last) if last is not None else first + 5
    later = [n for n in existing if first < n <= end]
    return first, min(later) - 1 if later else end
