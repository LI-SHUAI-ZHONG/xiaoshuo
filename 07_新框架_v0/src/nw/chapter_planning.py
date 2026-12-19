"""Short source selections and structural checks shared by volume and chapter planners."""
from __future__ import annotations

import re
from typing import Any


# Shared by the first batch, rolling batches and the combined volume call.
BOOK_STORY = (
    '围绕决定全书走向的大事件写剧情，交代它们怎样接连发生，主角主要经历和成长、关键人物的命运、世界局势怎样随之改变，直到结局。'
    '按本书的看点设计节奏，哪些变化值得铺开，哪些时期可以跨过，重要经历从什么处境开始、最终造成什么结果。'
    '把这些起点、转折和归宿交给卷纲，由卷纲创造当中的故事。'
)

VOLUME_STORY = (
    '接过全书大纲分给本卷的大事件、发展节奏和既定结果，衔接上卷定稿。'
    '由你创作这期间实际发生的完整故事，包括在这一卷开始、延续、交会或结束的支线。'
    '从人物各自已有的经历、处境和可用的条件中找出引发事情的具体事件，'
    '写清事情怎样发展，什么使原来的做法失效或带来新的机会，关键转折怎样改变各方处境，事情如何了结。'
    '跨卷的事写到本卷真正发生的变化。主角自身的成长写在他正在经历的事情里。'
    '把彼此影响的事情写进同一份连贯卷纲，按看点和节奏决定详略。'
)

CHAPTER_ALLOCATION = (
    '从这份卷纲分章。一段经历可以跨章，几件互相影响的事也可合在一章。'
    '哪里值得让读者细看，哪里可以顺带交代，依剧情转折和阅读节奏决定章界。'
    'chapter_splits 每项用 chapter_index 标全书章号，mission 写本章分到的那段剧情，从哪里接起、实际进展到哪里。'
    '有对应事件时附 event_ids，引用这一段实际展开的 P、X 或独立 M 事件，跨章沿用。'
    '关联的主角事件用 main_event_ids，相关人物用 cast_ids。可附本章用到的条件 event_conditions、设定 world_refs、场外行动 thread_ids。'
    'phase、pace 用简短文字标明这章的剧情进度和节奏详略。涉及支线时沿用 sub_arc_ids 及 arc_passage_ids 标明分到的支线和段落。'
    '同一段分到多章时，按各章进展划清起止并分别标出涉及的人物和事件。主角个人经历可独立成章。'
)

CHAPTER_OUTLINE_EXAMPLE = (
    '邹老板挖走戏班台柱，趁沈青赔不起庙会的违约金，压价收购戏班。'
    '沈青向邻班借角遭拒，查出演约只限定三夜戏目，便以首夜的分账换邻班合演。'
    '两班补齐缺角，依约演完三夜，沈青用余款赎回戏箱。邻班靠首夜打响名声，邀沈青合办冬巡。'
    '邹老板收购落空，抢先租下冬巡首站唯一的戏楼。'
)

CHAPTER_OUTLINE_WRITING = (
    '依据卷纲分给本章的剧情，接住前情，结合相关人物卡、人物经历和世界设定，创作本章的详细事件经过。'
    '卷纲已定的转折和结果，中间究竟怎样发生，由你补出来。\n'
    '拟章名，把本章写成一段可供后续作者直接展开的章节大纲。'
    '从引发这段经历的事写起，顺着前因后果写明在什么地方、谁因何采取了什么办法、怎样奏效或受阻，'
    '受影响的人又怎样应对，由此引出了什么变化。几件事在同一处交会时，把它们彼此影响的经过写在一起。'
    '写到本章分到的最后一件事，交代已解决的事如何收场。留到以后才发生的转折，只写本章已经埋下的缘由。'
    '保留书中人的个人生活对这件事的实际影响。长事件可以在本章停在半途，写到实际进展，后续打算以已经作出的决定为准。\n'
    '以下是从卷内分章到章纲的写法示范，情节与本书无关。\n'
    '卷纲分给本章　邹老板趁庙会缺角收购戏班。沈青靠合演保住戏班，结下冬巡的合伙人。邹老板改从场地阻挠冬巡。\n'
    '章节大纲　《两班合演》' + CHAPTER_OUTLINE_EXAMPLE + '\n'
)

CHAPTER_OUTLINE_FIELDS = (
    'detailed_chapters 每章用 title 写章节标题，event_progression 写本章实际如何发生的完整章纲。'
    '另用 chapter_index、story_time_and_span、locations、present_cast_ids 记录章号、时间、地点和在场人物。'
    'chapter_gain_or_shift 从章纲提取结果和承接，tension_level、stage_engine 记录节奏和重心。'
)


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return '；'.join(t for item in value if (t := _text(item)))
    if isinstance(value, dict):
        return '；'.join(f'{k}：{t}' for k, v in value.items() if (t := _text(v)))
    return ''


def _event_passage(raw: Any) -> str:
    if isinstance(raw, list):
        return '；'.join(part for item in raw if (part := _event_passage(item)))
    if isinstance(raw, dict):
        # A legacy scene can contain structured action rows alongside headers and results.
        if not any(_text(raw.get(key)) for key in (
            'action', 'actions', 'event', 'events', 'plot', 'event_progression', 'action_and_natural_turn',
            'core_event', 'text', 'content', 'description', 'summary', 'beat', 'decision', 'choice',
            '行动', '事件', '经过', '选择', '内容', '情节',
        )):
            return ''
    return _text(raw)


def sequence(scene: dict) -> str:
    """An outcome or a scene header does not describe what happened."""
    for key in ('action_and_natural_turn', 'action_and_drama_flow', 'drama_flow', 'events',
                'action_flow', 'story_flow', 'plot', 'key_plot_actions', 'key_actions', 'plot_actions'):
        if text := _event_passage(scene.get(key)):
            return text
    return ''


def outline_issues(chapters: list[dict] | None) -> list[str]:
    """Only diagnose observable omissions and copies. Narrative quality needs editorial review."""
    issues: list[str] = []
    seen: dict[str, Any] = {}
    for i, row in enumerate(chapters or [], 1):
        if not isinstance(row, dict):
            issues.append(f'第{i}项不是逐章详纲，请补齐相应章号和经过。')
            continue
        number = row.get('chapter_index', i)
        event = _text(row.get('event_progression') or row.get('core_event') or row.get('summary'))
        signature = re.sub(r'[\s，,。；;！!?？]+', '', event)
        if not signature:
            issues.append(f'第{number}章缺少本章经过，请说明人物实际做了什么。')
            continue
        if signature in seen:
            issues.append(f'第{number}章照抄第{seen[signature]}章经过。若同一件事尚未解决，写本章接着发生的部分。')
        else:
            seen[signature] = number
        if any(event == _text(row.get(k)) for k in ('title', 'stage_engine', 'protagonist_active_task', 'chapter_hook')):
            issues.append(f'第{number}章经过只复述了标题、任务或悬念，请补足促成选择的经历。')
        if not any(_text(row.get(k)) for k in ('chapter_gain_or_shift', 'gain', 'chapter_causal_spine',
                                              'chapter_hook', 'hook', 'state_delta_summary',
                                              'protagonist_solo_space', 'character_dynamics')) and not any(
            _text(p.get('effect')) for e in row.get('cast_events') or [] if isinstance(e, dict)
            for p in e.get('participants') or [] if isinstance(p, dict)
        ):
            issues.append(f'第{number}章缺少本章落点。可写事情的结果、当事人的感受或仍未定的处境。')
    return issues


def recent_chapter_history(cards: list[dict], before: int) -> list[str]:
    """Use actual outcomes in chapter order, even if an older card was just edited."""
    from nw.story_threads import chapter_number

    by_number = {}
    for card in cards:
        if (index := chapter_number(card)) and index < before:
            by_number[index] = card.get('body') or {}
    lines = []
    for number in sorted(by_number)[-6:]:
        row = by_number[number]
        actual = _text(row.get('actual_summary'))
        summary = actual or _text(row.get('consequence') or row.get('core_event'))
        if not summary:
            continue
        label = '已写' if actual else '章卡预期'
        tags = [_text(row.get('chapter_rhythm_type')), _text(row.get('payoff_type') or row.get('chosen_craft'))]
        tag = '[' + '/'.join(filter(None, tags)) + ']' if any(tags) else ''
        lines.append(f"第{number}章《{_text(row.get('title'))}》{tag}：{label} {summary}")
    return lines


def book_direction(book: dict, ability: dict) -> str:
    """Carry the author's premise without importing a future roadmap as current ability."""
    chunks = []
    seen = set()
    for label, value in (
        ('卖点', book.get('core_selling_point') or book.get('selling_point')),
        ('读者期待', book.get('reader_promise')),
        ('流派组合', book.get('combo_design_blueprint')),
        ('主线', book.get('story_drive_mode') or book.get('main_storyline')),
        ('主角所求', book.get('protagonist_want') or book.get('protagonist_goal') or book.get('core_goal')),
        ('主线阻力', book.get('conflict') or book.get('core_conflict_direction')),
        ('两难', book.get('no_easy_exit')),
        ('特殊手段', book.get('golden_finger') or ability.get('core_mechanism')),
        ('能力边界', ability.get('hard_limits_and_risks')),
    ):
        if (text := _text(value)) and text not in seen:
            seen.add(text)
            chunks.append(f'{label}：{text}')
    return ('## 大纲的选择依据（作者参考，实际可用程度依本段经历）\n' + '\n'.join(chunks)) if chunks else ''


# Show the governing rule even in a text-only legacy card. Costs, permits, etc. remain
# available by name where a project has not yet established what this episode depends on.
_CONDITIONS = {
    'rule': '规则', 'structural_tension': '现实矛盾', 'current_state': '现状', 'public_crisis': '公开危机',
    'limits': '限制', 'cost': '代价', 'permissions': '权限', 'physics_and_power_engine': '力量法则',
    'resources': '资源', 'advancement_paths': '成长条件', 'locations': '地点',
    'travel_and_connections': '路程', 'factions_and_hierarchy': '势力', 'time_and_terminology': '时间',
    'world_autonomous_events': '外部动向', 'professions_and_classes': '职业与身份',
    'opening_and_scene_world_anchors': '场景常识', 'scene_visuals': '场景特征',
    'history': '来历', 'exploration_hooks': '待探索', 'text': '原设',
}


def _identities(card: dict) -> list[str]:
    return [str(card[k]).strip() for k in ('id', 'card_id', 'title', 'name') if card.get(k)]


def _references(rows: list[dict]) -> list[tuple[str, str]]:
    keys = []
    for row in rows:
        refs = row.get('world_refs') or []
        for ref in refs if isinstance(refs, list) else [refs]:
            if not isinstance(ref, dict):
                continue
            name = str(ref.get('world_card') or '').strip()
            key = str(ref.get('field') or '').strip()
            if name and key in _CONDITIONS and (name, key) not in keys:
                keys.append((name, key))
    return keys


def world_context(cards: list[dict], rows: list[dict], *, level: str) -> list[str]:
    """Selected facts first. A shared place alone never authorizes importing an entire manual."""
    from nw.world_handoff import public_worlds
    cards = public_worlds(cards)
    selected: dict[int, list[str]] = {}
    lines = []
    for ident, key in _references(rows):
        matches = [i for i, card in enumerate(cards) if ident in _identities(card)]
        if len(matches) == 1 and _text(cards[matches[0]].get(key)):
            selected.setdefault(matches[0], []).append(key)
        else:
            lines.append(f'{ident} 的 {key} 尚未核实，保留未定之处。')

    topic = ' '.join(_text(row.get(k)) for row in rows for k in (
        'title', 'stage_engine', 'protagonist_journey', 'key_encounters_and_turns', 'event_conditions',
        'locations_route', 'locations', 'growth_incentive', 'event_progression', 'obstacle_and_info_gap',
        'goal', 'action', 'stage', 'effect', 'opening_deadlock', 'core_conflict',
    ))
    # For older outlines with no explicit field references, prefer matching cards and otherwise
    # give a brief map of the basic rules. Chapter cards have already been scoped by the caller.
    priority = [i for i, card in enumerate(cards) if any(len(s) > 1 and s in topic for s in _identities(card))]
    if level != 'volume' and (priority or selected):
        order = [*selected, *priority]
    else:
        limit = {'volume': 12, 'batch': 6, 'chapter': 4}[level]
        order = [*selected, *priority, *range(min(len(cards), limit))]
    for index in dict.fromkeys(order):
        card = cards[index]
        ids = _identities(card)
        name = card.get('title') or card.get('name') or (ids[0] if ids else '设定')
        prefix = f'{name}（{ids[0]}）' if ids and ids[0] != name else str(name)
        primary = [k for k in ('rule', 'structural_tension', 'current_state', 'public_crisis') if _text(card.get(k))]
        if level == 'volume' or (level == 'batch' and (index in selected or index in priority)):
            primary.extend(k for k in ('factions_and_hierarchy', 'world_autonomous_events') if _text(card.get(k)))
        # The exception can reverse the meaning of the rule (e.g. who may choose a team).
        # Never leave the decision-maker with a rule and just the name of its limitation.
        if 'rule' in primary and _text(card.get('limits')):
            primary.append('limits')
        if not primary and level != 'chapter':
            primary = [k for k in _CONDITIONS if _text(card.get(k))][:1]
        if not primary and level == 'chapter' and not any(card.get(k) for k in _CONDITIONS if k != 'text'):
            primary = ['text']
        keys = list(dict.fromkeys([*selected.get(index, []), *primary]))
        parts = []
        for field in keys:
            text = _text(card.get(field))
            if not text:
                continue
            if (field not in ('rule', 'limits', 'current_state', 'factions_and_hierarchy')
                    and field not in selected.get(index, []) and len(text) > 280):
                text = text[:280] + '…'
            parts.append(f'{_CONDITIONS[field]}：{text}')
        if level != 'volume':
            extra = [k for k in _CONDITIONS if k not in keys and k != 'text' and card.get(k)]
            if extra:
                parts.append('其他栏目 ' + '、'.join(extra))
        if parts:
            lines.append(f'- {prefix}：' + '；'.join(parts))
    if not lines:
        return []
    return ['## 影响选择的世界条件（按实际需要使用，设定不代表在场者已知）', *lines]
