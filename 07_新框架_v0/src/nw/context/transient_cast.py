"""Resolve chapter-local people against the approved script, then expose only their public part."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
import re

from nw.context.chapter_handoff import onstage


def _labels(row: dict, *keys: str) -> set[str]:
    return {s.strip() for k in keys if isinstance(s := row.get(k), str) and s.strip()}


def _number(raw: object, fallback: int) -> int:
    match = re.fullmatch(r'(?:第)?([0-9]+)(?:场)?', str(raw).strip())
    return (int(match[1]) or fallback) if match else fallback


def _numbers(row: dict) -> set[int]:
    raw = row.get('scene_numbers') or row.get('scene_no')
    return {n for s in (raw if isinstance(raw, list) else [raw]) if (n := _number(s, 0))}


def _selected(chapter: dict, index: int | None = None) -> list[dict]:
    """Prefer explicit beat links. For old scripts use only the actual event, never offstage notes."""
    from nw.chapter_planning import sequence

    rows = [r for r in chapter.get('transient_l3_cast') or () if isinstance(r, dict)]
    counts = Counter(label for r in rows for label in _labels(r, 'name', 'role'))
    beats = []
    for i, beat in enumerate(chapter.get('chapter_script') or (), 1):
        if not isinstance(beat, dict):
            continue
        refs = beat.get('transient_cast_ids')
        links = {s.strip() for s in refs if isinstance(s, str)} if isinstance(refs, list) else set()
        no = _number(beat.get('scene_no'), i)
        beats.append((no, links, onstage(sequence(beat))))

    selected = []
    for row in rows:
        labels = {s for s in _labels(row, 'name', 'role') if counts[s] == 1}
        aliases = labels | _labels(row, 'id', 'cast_id', 'char_id')
        assigned = {n for n, links, _ in beats if links & aliases} or _numbers(row)
        if assigned and beats:
            assigned.intersection_update(n for n, _, _ in beats)
            if not assigned:
                continue
        elif not assigned and beats:
            assigned = {n for n, links, text in beats if not links and any(s in text for s in labels)}
            if not assigned and (len(beats) > 1 or beats[0][1] or beats[0][2]):
                continue
        if index is not None:
            current = beats[index - 1][0] if index <= len(beats) else index
            if current not in assigned:
                continue
            assigned = {current}
        selected.append({**row, 'scene_numbers': sorted(assigned)} if assigned else row.copy())
    return selected


def assign_scene_cast(scene: dict, chapter: dict, index: int, total: int) -> None:
    """Called after the regular cast and legacy scene splitters have finished."""
    scene.pop('transient_l3_cast', None)
    if chapter.get('transient_l3_cast'):
        if rows := _selected(chapter, index if total > 1 else None):
            scene['transient_l3_cast'] = rows
            script = scene.get('chapter_script')
            if total > 1 and script and isinstance(script[0], dict) and not script[0].get('scene_no'):
                scene['chapter_script'] = [{**script[0], 'scene_no': index}]


def public_transients(scene: dict) -> list[dict]:
    """The actor's source and knowledge are planning evidence. Only disclosure is public."""
    result = []
    forbidden = scene.get('forbidden_spoiler_terms') or ()
    for row in _selected(scene):
        person = {key: text for key in ('name', 'role', 'function', 'disclosure')
                  if (text := onstage(row.get(key), forbidden))}
        if not (person.get('name') or person.get('role')):
            continue
        if numbers := _numbers(row):
            person['scene_numbers'] = sorted(numbers)
        result.append(person)
    return result


def transient_lines_by_beat(scene: dict) -> dict[int, list[str]]:
    """Index by the beat's position within this call, including split calls and unnumbered scripts."""
    if not scene.get('transient_l3_cast'):
        return {}
    lines: dict[int, list[str]] = {}
    script = scene.get('chapter_script') or ()
    positions = {_number(beat.get('scene_no'), i): i for i, beat in enumerate(script, 1) if isinstance(beat, dict)}
    for person in public_transients(scene):
        who = '，'.join(dict.fromkeys(person[k] for k in ('name', 'role') if person.get(k)))
        details = [f'  · {who}', person.get('function')]
        if message := person.get('disclosure'):
            details.append('本次可透露的消息为' + message)
        line = '　'.join(filter(None, details))
        indices = [positions[n] for n in person.get('scene_numbers') or () if n in positions]
        for i in indices or [1 if script else 0]:
            lines.setdefault(i, []).append(line)
    return lines


def mentioned_transients(scene: dict, draft_text: str) -> list[dict]:
    """Give extraction only designations present in the draft, never a plan or a card ID."""
    return [seen for row in public_transients(scene)
            if (seen := {k: row[k] for k in ('name', 'role') if row.get(k) and row[k] in draft_text})]


def unregistered_cast_ids(settings: Iterable[dict]) -> set[str]:
    """The same local ID can have a real card after a later promotion."""
    local, cards = set(), set()
    for item in settings:
        if not isinstance(item, dict):
            continue
        if item.get('kind') == 'character':
            cards.add(item.get('card_id'))
        elif item.get('kind') in ('chapter', 'scene'):
            for row in (item.get('body') or {}).get('transient_l3_cast') or ():
                if isinstance(row, dict):
                    local.update(_labels(row, 'id', 'char_id', 'cast_id'))
    return local - cards
