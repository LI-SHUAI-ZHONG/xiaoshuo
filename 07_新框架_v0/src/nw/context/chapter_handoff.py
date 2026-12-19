"""Carry the approved current experience into prose without the author's future plan."""
from __future__ import annotations

import json
import re
from typing import Any

Row = dict[str, Any]


def chapter_scene_indices(store: Any, scene: Any, settings: list[Row]) -> set[int]:
    """Count calls in the pinned version, ignoring replaced scenes and other branches."""
    active = {(row['card_id'], row['version']) for row in settings if row.get('kind', 'scene') == 'scene'}
    indices = {scene.index}
    if active:
        for other in store.list('scene'):
            if other.chapter_id != scene.chapter_id or other.index == scene.index:
                continue
            binding = json.loads(other.card_json).get('story') or {}
            ref = binding.get('scene_ref') or {}
            if (ref.get('card_id'), ref.get('version')) in active:
                indices.add(other.index)
    return indices


def has_scene_story(scene: Row) -> bool:
    """A complete set of scenes replaces earlier recaps. Keep old partial cards readable."""
    from nw.chapter_planning import sequence
    script = scene.get('chapter_script')
    return isinstance(script, list) and bool(script) and all(
        isinstance(beat, dict) and sequence(beat) for beat in script
    )


def is_opening_scene(scene: Row) -> bool:
    """Identify an opening even when the previous prose tail was dropped for space."""
    script = scene.get('chapter_script')
    first = script[0] if isinstance(script, list) and script and isinstance(script[0], dict) else {}
    for raw in (scene.get('chapter_index'), first.get('scene_no')):
        if (number := re.search(r'\d+', str(raw or ''))) and int(number.group()) > 1:
            return False
    return True


def directed_scene(package: Row) -> Row:
    """Read the actual scene that was frozen for this prose call."""
    for item in package.get('items') or ():
        if not isinstance(item, dict) or not str(item.get('source')).startswith('scene:'):
            continue
        try:
            scene = json.loads(item.get('text') or '{}')
        except (TypeError, ValueError):
            continue
        if isinstance(scene, dict) and has_scene_story(scene):
            return scene
    return {}


# The editor needs to compare the actual chapter with its source. The writer
# only needs the present-tense part, never a future answer or an NPC timeline.
EDITOR_FIELDS = (
    ('protagonist_active_task', '此时想做的事'),
    ('event_conditions', '行动前提'),
    ('chapter_causal_spine', '本章因果主线'),
    ('event_progression', '事件经过'),
    ('protagonist_solo_space', '主角自己的时间与想法'),
    ('narrative_speed_mix', '本章详略'),
    ('character_dynamics', '人物关系和开口缘由'),
    ('chapter_gain_or_shift', '本章所得、状态与知情范围'),
    ('chapter_hook', '后势'),
)


def onstage(value: Any, forbidden: list[str] | tuple[str, ...] = ()) -> str:
    """Project prose paragraphs only. Do not flatten private structured notes."""
    if isinstance(value, list):
        return '\n'.join(filter(None, (onstage(v, forbidden) for v in value)))
    if not isinstance(value, str):
        return ''
    visible = []
    for line in value.splitlines():
        line = re.split(r'【(?:幕后|作者|场外)】', line, maxsplit=1)[0].strip()
        if not line:
            continue
        if forbidden:
            line = ''.join(part for part in re.split(r'(?<=[。！？；])', line)
                           if not any(word and word in part for word in forbidden))
        if line:
            visible.append(line)
    return '\n'.join(visible)


def approved_experience(scene: Row, row: Row) -> Row:
    """Supplement a single call without restoring the outline's earlier version of the action."""
    forbidden = [str(x) for x in scene.get('forbidden_spoiler_terms') or () if x]
    scripted = has_scene_story(scene)
    fields = {}
    for src, dest in (
        ('protagonist_active_task', 'approved_goal'), ('event_conditions', 'event_conditions'),
        ('event_progression', 'approved_event'), ('protagonist_solo_space', 'protagonist_solo_space'),
        ('narrative_speed_mix', 'narrative_speed_mix'), ('chapter_gain_or_shift', 'planned_result'),
    ):
        if scripted and (dest == 'approved_event' or
                         (dest == 'narrative_speed_mix' and scene.get('focus_and_omission'))):
            continue
        if dest == 'planned_result' and scene.get(dest):
            continue
        if text := onstage(row.get(src), forbidden):
            if scripted and dest in ('approved_goal', 'protagonist_solo_space', 'narrative_speed_mix') and text in onstage(row.get('event_progression'), forbidden):
                continue
            fields[dest] = text
    return fields


def fresh_text(text: str, rendered: list[str]) -> str:
    """Drop literal repeats only. In particular, keep distinct outcomes and negations."""
    seen = '\n'.join(rendered)
    parts = re.split(r'(?<=[。！？])|\n', text.strip())
    return ''.join(p for p in parts if p.strip() and p.strip() not in seen).strip()


def add_scene_context(lines: list[str], scene: Row, forbidden: list[str]) -> None:
    """Give a directed scene its missing reasons without reciting the plan twice."""
    evidence = []
    scripted = has_scene_story(scene)
    for key, label in (
        ('approved_event', '本章原定经过'), ('approved_goal', '此时所求'),
        ('goal', '本场目标'), ('event_conditions', '此刻生效的条件'),
        ('protagonist_solo_space', '主角自己的时间'),
        ('protagonist_inner_shift', '心里怎样想'), ('causal_order_note', '知情先后'),
        ('chapter_causal_spine', '事情的来由'), ('conflict', '难处'),
        ('obstacle_and_reversal', '应变'), ('choice', '取舍'),
        ('chapter_synopsis', '本章梗概'),
    ):
        if scripted and key in ('approved_event', 'chapter_synopsis'):
            continue
        if key == 'chapter_synopsis' and scene.get('approved_event'):
            continue
        value = onstage(scene.get(key), forbidden)
        if value and (addition := fresh_text(value, lines + evidence)):
            evidence.append(f'  · {label}：{addition}')
    if evidence:
        lines.extend(['- 本章依据（供理解场面，已经写清的事无需复述）', *evidence])


def revision_package(package: Row) -> Row:
    """Keep the chapter evidence that a reviser can use, including in JSON mode."""
    from nw.context.world_visibility import writer_package
    package = writer_package(package)
    rows = package.get('approved_review_chapter_outlines')
    if not rows:
        return package
    terms = []
    scripted = False
    for item in package.get('items') or ():
        if not isinstance(item, dict) or not str(item.get('source')).startswith('scene:'):
            continue
        try:
            body = json.loads(item.get('text') or '{}')
        except (ValueError, TypeError):
            continue
        if isinstance(body, dict):
            terms.extend(str(x) for x in body.get('forbidden_spoiler_terms') or () if x)
            scripted = scripted or has_scene_story(body)
    projected = []
    for row in rows:
        visible = {k: row[k] for k in ('chapter_index', 'version', 'volume') if k in row}
        for key, _ in EDITOR_FIELDS:
            # The reviewer compares both versions. The reviser works from the
            # current scenes and diagnosed issues, not the previous scene list.
            if scripted and key not in ('event_conditions', 'chapter_gain_or_shift'):
                continue
            if key not in ('character_dynamics', 'chapter_hook') and (value := onstage(row.get(key), terms)):
                visible[key] = value
        if any(key in visible for key, _ in EDITOR_FIELDS):
            projected.append(visible)
    return {**package, 'approved_review_chapter_outlines': projected}
