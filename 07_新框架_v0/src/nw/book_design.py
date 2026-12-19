"""Keep the author's decisions and the plot author's elaborations separate."""
from __future__ import annotations

import re
from typing import Any

from nw.book_proposal import check_trope_roles, has_content
from nw.project_intent import selected_tropes


# Historic planning calls used different names for the same design decisions.
ALIASES = {
    'golden_finger': ('golden_finger_core', 'system_and_cheat_design', 'golden_finger_system',
                      'power_and_cheat_system', 'cheat_system'),
    'core_selling_point': ('core_selling_points',),
    'story_drive_mode': ('mainline', 'main_line', 'mainline_direction', 'long_term_drive'),
    'core_conflict_direction': ('main_conflict', 'core_conflict'),
    'combo_design_blueprint': ('genre_fusion_plan',),
}
DESIGN_OWNED = {
    'reader_promise', 'core_selling_point', 'combo_design_blueprint', 'no_easy_exit', 'protagonist_want',
    'protagonist_daily_life_base', 'protagonist_payoff_dna', 'story_drive_mode', 'ending_tone', 'golden_finger',
}


def design_values(data: dict[str, Any]) -> dict[str, Any]:
    """Return a new view. The input and the author's original words stay untouched."""
    result = dict(data)
    for key, aliases in ALIASES.items():
        if not has_content(result.get(key)):
            for alias in aliases:
                if has_content(data.get(alias)):
                    result[key] = data[alias]
                    break
    return result


def ability_choice(reference: dict | None) -> str:
    """A genre like adventure or detective fiction alone never mandates an extraordinary power."""
    card = (reference or {}).get('card', reference) or {}
    hint = str(card.get('golden_finger_hint') or '').strip()
    explicit = ('无金手指', '不用金手指', '不要金手指', '没有金手指', '不设金手指', '无外挂', '不开挂', '没有外挂')
    if hint in ('无', '没有', '不要', '不设') or any(
        phrase in str(card.get(k) or '') for phrase in explicit
        for k in ('golden_finger_hint', 'author_constraints', 'author_idea')
    ):
        return 'ordinary'
    profile = card.get('combo_profile') or card.get('combo') or {}
    if not isinstance(profile, dict):
        profile = {}
    if has_content(hint) or 'AT_XITONG' in [profile.get('main_type'), *(profile.get('sub_types') or ())]:
        return 'special'
    if any(key in ('TR_XITONG', 'TR_QIANDAO', 'TR_MONI') for key, _ in selected_tropes(reference)):
        return 'special'
    return 'open'


def validate_design_decisions(data: dict, reference: dict | None, *, complete: bool) -> None:
    values = design_values(data)
    fields = ['reader_promise', 'combo_design_blueprint']
    choice = ability_choice(reference)
    if complete:
        fields += ['protagonist_daily_life_base', 'protagonist_payoff_dna', 'story_drive_mode']
    if choice == 'special':
        fields.append('golden_finger')
        power = values.get('golden_finger')
        if isinstance(power, dict):
            power = {k: v for k, v in power.items() if k not in ('id', 'name', 'title')}
        if not has_content(power) or str(power).strip(' 。') in ('系统', '金手指', '有金手指', '有系统', '外挂') or (
            isinstance(power, str) and ability_choice({'golden_finger_hint': power}) == 'ordinary'
        ):
            raise ValueError('请在 golden_finger 中交代已定能力的用法与边界，保留原设。')
    if choice == 'ordinary':
        if has_content(values.get('golden_finger')) and ability_choice({'golden_finger_hint': values['golden_finger']}) != 'ordinary':
            raise ValueError('作者已定无外挂。请把实际本领与局限写入 protagonist_payoff_dna，保留原设。')
        if 'protagonist_payoff_dna' not in fields:
            fields.append('protagonist_payoff_dna')
    missing = [key for key in fields if not has_content(values.get(key))]
    if missing:
        raise ValueError('1A 请从本书设计补齐 ' + '、'.join(missing) + '。')
    names = tuple(name for _, name in selected_tropes(reference))
    check_trope_roles(values['combo_design_blueprint'], names)
    if len({str(values[key]).strip() for key in ('protagonist_want', 'core_selling_point', 'core_conflict_direction')}) == 1:
        raise ValueError('1A 追求、卖点和长期矛盾重复，请写清三者分别是什么。')


def outline_text(outline: dict) -> str:
    """The original ordered paragraphs, without summaries or generated transitions."""
    rows = outline.get('story_segments')
    if not isinstance(rows, list):
        return ''
    return '\n\n'.join(row['story'].strip() for row in rows
                       if isinstance(row, dict) and isinstance(row.get('story'), str) and row['story'].strip())


def outline_view(outline: dict) -> dict:
    """Expose a single authored outline to existing full-text and volume-index readers."""
    text = outline_text(outline)
    if not text:
        return outline
    result = dict(outline)
    if not has_content(result.get('text')):
        result['text'] = text
    # Keep older authored volume passages, including volumes with their own titles.
    if not result.get('volume_roadmap') and not result.get('volume_structure'):
        numbers = sorted({int(str(n)) for row in result['story_segments'] if isinstance(row, dict)
                          and isinstance(row.get('volume_indices'), list) for n in row['volume_indices']
                          if re.fullmatch(r'[1-9]\d{0,7}', str(n))})
        if numbers:
            result['volume_roadmap'] = [{'volume_index': n} for n in numbers]
            result['single_volume'] = numbers == [1]
    return result


def outline_for_reader(outline: dict) -> dict:
    """Do not send a storage copy alongside its source. Preserve distinct legacy originals."""
    if outline.get('text') and outline.get('text') == outline_text(outline):
        return {key: value for key, value in outline.items() if key != 'text'}
    return outline


def stage_delivery_issues(outline: dict) -> list[str]:
    """Do not save a new multivolume plan that a later volume cannot look up."""
    outline = outline_view(outline)
    segments = outline.get('story_segments')
    volumes = outline.get('volume_roadmap') or []
    if not isinstance(volumes, list):
        return ['卷次索引 volume_roadmap 应为数组。']
    if segments is None and len(volumes) < 2 and outline.get('single_volume') is True:
        return []  # One self-contained story can be its own stage.
    if not isinstance(segments, list) or not segments:
        return ['请交付大纲 story_segments，每段写明经过与承接卷号。']
    from nw.length_settings import declared_chapter_span
    routes = set()
    previous_end = 0
    for n, volume in enumerate(volumes, 1):
        if not isinstance(volume, dict):
            return ['请核对大纲各段的卷号。']
        key = str(volume.get('volume_index') or n)
        if key in routes or key != str(n):
            return ['请核对大纲的卷号，卷次从 1 开始连续排列。']
        routes.add(key)
        span = declared_chapter_span(volume)
        if span:
            lo, hi = span
            if lo < 1 or hi < lo:
                return [f'第{n}卷的 chapter_span 请按全书正文章号从小到大填写。']
            if previous_end is not None and lo != previous_end + 1:
                return [f'第{n}卷的 chapter_span 请从全书第{previous_end + 1}章接起，核对是否重复或漏章。']
        previous_end = span[1] if span else None
    allowed = routes or {'1'}
    used: set[str] = set()
    for n, row in enumerate(segments, 1):
        if not isinstance(row, dict) or not isinstance(row.get('story'), str) or not has_content(row['story']):
            return [f'请给 story_segments 第{n}段补上实际发生的阶段故事。']
        refs = row.get('volume_indices')
        if not isinstance(refs, list) or not refs or not set(map(str, refs)) <= allowed:
            return [f'请用 volume_indices 把 story_segments 第{n}段分给书里实际存在的卷。']
        used.update(map(str, refs))
    if missing := routes - used:
        return ['这些卷还没有全书大纲段落可以承接，请核对 volume_indices　' + '、'.join(sorted(missing))]
    return []


def story_delivery_issues(outline: dict, *, complete: bool, reference: dict | None) -> list[str]:
    """A complete new delivery states the decisions and turns. A legacy story can carry them in prose."""
    issues = []
    outline = outline_view(outline)
    story = outline.get('text')
    if not isinstance(story, str) or not has_content(story) or re.fullmatch(
        r'(?:全书故事|书纲正文|大纲|(?:事件|阶段|情节)[一二三四五六七八九十0-9]+)[。.]?', story.strip(),
    ):
        issues.append('请在大纲各段 story 中写出主角的主要经历和改变结果的选择。')
    if complete:
        for key, need in (('key_turns', '改变走向的关键经历'), ('choice', '决定结局的选择')):
            if not has_content(outline.get(key)):
                issues.append(f'请从大纲中提取{need}（{key}）。')
        choice = ability_choice(reference)
        if choice == 'ordinary' and has_content(outline.get('golden_finger')) and (
            ability_choice({'golden_finger_hint': outline['golden_finger']}) != 'ordinary'
        ):
            issues.append('作者已定无外挂，大纲请沿用人物已有本领和局限。')
        if choice == 'special' and not has_content(outline.get('golden_finger_tree')):
            issues.append('请用 golden_finger_tree 交代已定能力何时可用、代价和局限。固定能力也可说明一直不变的边界。')
    card = (reference or {}).get('card', reference) or {}
    length = card.get('length_preferences') or {}
    count = length.get('volume_count')
    if type(count) is int and count > 0 and not length.get('auto_length'):
        roadmap = outline.get('volume_roadmap')
        actual = len(roadmap) if isinstance(roadmap, list) and roadmap else int(outline.get('single_volume') is True)
        if actual != count or (count > 1 and outline.get('single_volume') is True):
            issues.append(f'请在大纲的 volume_indices 中分配作者已定的 {count} 卷。')
    return issues
