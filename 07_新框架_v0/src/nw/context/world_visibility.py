"""Project world facts for prose without the author's plans or future disclosures."""
from __future__ import annotations

import json
from typing import Any

from nw.task_models import canonical, content_sha256


_CLOCK_IDS = {'world_independent_subplots', 'world_villain_schemes'}
_PRIVATE = {
    'opening_design', 'world_outline', 'world_secrets', 'secret_knowledge', 'world_reveals', 'world_development',
    'secret_ids', 'secret_unlock_ledger', 'world_knowledge', 'author_world',
    'hidden_truth', 'full_truth', 'author_truth', 'author_only',
    'lore_exposition_seeds', 'exposition_seeds', 'world_lore_seeds', 'faction_lore', 'lore_seeds',
    'npc_autonomous_events', 'independent_subplot_arcs', 'villain_schemes',
}
_LEGACY_PLAN = '【预定发展，尚未发生】'
_CAST_PLANS = {
    'transient_cast_ids', 'transient_l3_cast', 'first_appear_stage', 'first_appear_chapter',
    'change_conditions', 'foreshadow', 'return_if', 'exit_or_reappear', 'exit_condition',
    'surface_and_hidden', 'future_role', 'payoff_plan', 'promotion_reason', 'promote_from',
    'prior_transients', 'new_l2_cast', 'foreshadow_followup', 'appear_stage',
}


def public_design(value: Any, *, for_prose: bool = False) -> Any:
    """Remove author metadata before serializing any nested setting or scene."""
    if isinstance(value, dict):
        return {key: public_design(item, for_prose=for_prose) for key, item in value.items()
                if key not in _PRIVATE and not (for_prose and key in _CAST_PLANS)}
    if isinstance(value, list):
        return [public_design(item, for_prose=for_prose) for item in value]
    if isinstance(value, str) and _LEGACY_PLAN in value:
        return value.partition(_LEGACY_PLAN)[0].rstrip()
    return value


def writer_design(value: Any, *, scene: bool = False) -> Any:
    """Only the current scene can authorize a local participant, never an outline or echoed beat."""
    visible = public_design(value, for_prose=True)
    if scene and isinstance(value, dict) and value.get('transient_l3_cast'):
        from nw.context.transient_cast import public_transients
        if rows := public_transients(value):
            visible['transient_l3_cast'] = public_design(rows)
    return visible


def writer_character(body: dict, *, own: bool) -> dict:
    """Legacy volume cards can repeat surface_and_hidden or story_function in text."""
    visible = writer_design(body)
    for key in ('character_outline', 'character_details', 'story_function', 'story_connection'):
        visible.pop(key, None)
    if not own:
        for key in ('knowledge_scope', 'knowledge_source', 'personal_secret', 'secret', 'text'):
            visible.pop(key, None)
    elif body.get('surface_and_hidden') or body.get('text') == body.get('story_function'):
        visible.pop('text', None)
    if isinstance(body.get('arc_milestones'), list):
        visible['arc_milestones'] = [
            {k: m[k] for k in ('stage', 'chapter', 'status', 'shift', 'change')
             if k in m and (k not in ('shift', 'change') or m.get('status') == 'done')}
            for m in visible['arc_milestones'] if isinstance(m, dict) and m.get('status') in ('done', 'active')]
    return visible


def writer_world(card_id: str, body: dict, *, opening: bool, holder: str | None = None) -> dict:
    """Preserve usable rules, abilities and costs. Backstory belongs to an authorized beat."""
    if card_id in _CLOCK_IDS or body.get('visibility') == 'author_only' or body.get('author_only') is True:
        return {}
    if body.get('visibility') == 'holders' and holder not in (body.get('holders') or ()):
        return {}
    visible = writer_design(body)
    for key in ('history', 'world_history', 'truth', 'secret'):
        visible.pop(key, None)
    # Earlier normalization mirrored private lore into the opening field and vice versa.
    if not opening or body.get('opening_and_scene_world_anchors') == body.get('lore_exposition_seeds'):
        visible.pop('opening_and_scene_world_anchors', None)
    if not visible.get('world_autonomous_events'):
        visible.pop('world_autonomous_events', None)
    return visible


def writer_ledger(packet: dict) -> dict:
    """A due date alone does not authorize the reveal in this particular scene."""
    visible = writer_design(packet)
    if isinstance(visible.get('lines'), list):
        lines = []
        for line in visible['lines']:
            if isinstance(line, str):
                line = line.partition('（到期揭示要点：')[0]
                if '章到期必兑】' in line:
                    line = line.partition('章到期必兑】')[2]
            if line:
                lines.append(line)
        visible['lines'] = lines
        if 'due_reveals_count' in visible:
            visible['due_reveals_count'] = 0
    return visible


def writer_package(package: dict) -> dict:
    """Project a stored package on read, including older packages supplied for revision."""
    from nw.context.chapter_handoff import is_opening_scene

    items = package.get('items')
    if not isinstance(items, list):
        return writer_design(package)
    visible = []
    opening = True
    holder = package.get('holder')
    for item in items:
        if isinstance(item, dict) and str(item.get('source')).startswith('scene:'):
            try:
                scene = json.loads(item.get('text') or '{}')
            except (ValueError, TypeError):
                continue
            if isinstance(scene, dict):
                opening = is_opening_scene(scene)
                holder = holder or scene.get('pov')
                break
    for item in items:
        source = str(item.get('source') or '') if isinstance(item, dict) else ''
        if not source.startswith(('card:', 'scene:', 'story-spine', 'fact-ledger', 'situation:', 'project_card_reference')):
            visible.append(item)
            continue
        cid = source.removeprefix('card:')
        if cid in _CLOCK_IDS:
            continue
        try:
            body = json.loads(item.get('text') or '{}')
        except (ValueError, TypeError):
            visible.append(item)
            continue
        if source == 'fact-ledger' and isinstance(body, dict):
            clean = writer_ledger(body)
        elif source.startswith('card:') and isinstance(body, dict) and (
            item.get('reason') == '本场确认世界设定' or cid.startswith('world_')
            or body.get('visibility') == 'author_only' or body.get('author_only') is True
            or any(k in body for k in ('rule', 'world_autonomous_events', 'world_development',
                                       'lore_exposition_seeds', 'opening_and_scene_world_anchors'))
        ):
            clean = writer_world(cid, body, opening=opening, holder=holder)
            if not clean:
                continue
        elif source.startswith('card:') and isinstance(body, dict) and any(
                k in body for k in ('role', 'character_tier', 'character_outline', 'casting')):
            clean = writer_character(body, own=cid == holder)
        else:
            clean = writer_design(body, scene=source.startswith('scene:'))
        visible.append(item if clean == body else {**item, 'text': canonical(clean)})
    result = {**writer_design({k: v for k, v in package.items() if k != 'items'}), 'items': visible}
    if 'token_estimate' in result and visible != items:
        result['token_estimate'] = sum(len(str(item.get('text') or '')) for item in visible if isinstance(item, dict))
    return result


def _revision_input(content: str, package: dict) -> str:
    """Replace only the context. The frozen instructions and draft are authoritative."""

    if content.lstrip().startswith('{'):
        try:
            data = json.loads(content)
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get('context'), dict) and 'draft' in data:
            return canonical({**data, 'context': writer_package(data['context'])})
    else:
        # The front matter contains the original review and length feedback. The
        # last section contains the draft, including any deliberate blank lines.
        start, end = '\n\n## 二、', '\n\n## 三、待修订旧稿'
        front, delimiter, draft = content.partition(end)
        if delimiter and front.count(start) == 1 and front.startswith('## 一、本次修订指令'):
            from nw.context.stage_briefings import compile_review_or_revise_briefing
            rebuilt = compile_review_or_revise_briefing(package, 'revise', '')
            context = rebuilt.partition(start)[2].partition(end)[0]
            if context:
                return front.partition(start)[0] + start + context + end + draft
    raise ValueError('旧修订请求含未公开的世界资料，无法区分资料、审稿意见与原稿。请从已保存的原稿和审稿意见重建修订请求。')


def writer_inputs(frozen: dict, char_limit: int) -> dict:
    """Reproject older selections for new calls without editing their original journal rows."""
    purpose = frozen['manifest'].get('purpose', 'write')
    if purpose not in ('write', 'revise'):
        return frozen
    package = writer_package(frozen['package'])
    if package == frozen['package']:
        return frozen
    messages = list(frozen['messages'])
    first = next((i for i, m in enumerate(messages) if m.get('role') == 'user'), None)
    if first is None or not isinstance(messages[first].get('content'), str):
        raise ValueError('旧请求含未公开的世界资料，找不到本次任务的资料段。请从已保存的分场资料重建请求。')
    old = messages[first]['content']
    if purpose == 'revise':
        content = _revision_input(old, package)
    elif frozen.get('natural_briefing', not old.lstrip().startswith('{')):
        from nw.context.briefing_compiler import compile_writer_briefing
        content = compile_writer_briefing(package, char_limit=char_limit)
    else:
        content = canonical(package)
    # Further turns can contain a request for writing techniques and its reply.
    messages[first] = {**messages[first], 'content': content}
    return {**frozen, 'messages': messages, 'package': package,
            'manifest': {**frozen['manifest'], 'context_sha256': content_sha256(package)}}
