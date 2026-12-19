"""Starting conditions for the novelist. Future events are authored after this pass."""
from __future__ import annotations

import json
from typing import Any

from nw.cast_relations import relation_entries, validate_relation_plan
from nw.character_delivery import CAST_CARD_SPEC, COGNITION, CORE, SUPPORT, _filled, character_method

Row = dict[str, Any]

WORLD_PROMPT = """你是这本小说的世界设定作者。根据作者选定的类型、流派、立项和全书设计，创造故事开始时已经运转的世界。
从本书最有吸引力的设定推开去。普通人怎样生活，什么能改变处境，各方靠什么维持地位，哪些变化正使原来的平衡难以维持？
已有世界总纲时沿用原文，否则先写世界总纲。用中文设定资料交代实际条件和来由，区分公开局势与幕后真相。按本次交付格式返回一个 JSON 对象。"""

CAST_PROMPT = """你是这本小说的人物设计作者。根据立项与世界卡，为主角和决定本书核心矛盾的各方创造有姓名、有来历的人。
从每人过的日子、受过的教训和手上真正有的东西，写出他眼下的处境和所求。相同条件下，不同出身、实力和见识的人会认出什么机会、相信什么办法，又会看错什么？重要对手和配角也有自己的营生、牵挂与立场。
沿用作者已定的人名和身份，其余由你创作。用中文人物资料写到故事起点，在同一 JSON 对象交付 character_cards 和本次资料要求的知情记录。"""

RELATIONS_PROMPT = """你是这本小说的人物关系设计作者。依据人物卡和世界卡，补全故事开始前已经形成、至今仍影响彼此的关系。
从双方各自的经历分别写。为什么打过交道，谁对谁有何权利或亏欠，谁亲历过什么、误信了什么，因此如何看待对方，愿意把什么事交给对方。两人对同一段往事可以有不同的理解。
用中文关系资料写到当前。只交付 JSON 对象 character_relations。彼此陌生的留空，全体尚无往来时交空数组。"""

_WORLD = {
    'id': '世界卡唯一编号', 'title': '设定名称', 'text': '用一段设定说明串起形成原因、实际运作和当前影响',
    'history': '塑造眼下局面的历史', 'time_and_terminology': '时代、纪年和本书用语',
    'locations': '地域与场所各有什么用', 'travel_and_connections': '往来、运输或联络的条件',
    'scene_visuals': '建筑、地貌或设施的辨识特征', 'opening_and_scene_world_anchors': '当地人视作常识的事',
    'exploration_hooks': '已知地域之外还有哪些可查证的未知之处',
    'professions_and_classes': '谋生方式和社会分层', 'factions_and_hierarchy': '哪些人掌权，各自的利益和依仗',
    'rule': '通行规则及生效条件', 'permissions': '谁能决定、谁受约束、凭什么获得资格',
    'physics_and_power_engine': '力量或特殊机制的来源与运作', 'advancement_paths': '怎样学会本领或改变地位',
    'resources': '资源的价值、来源、流通与控制者', 'limits': '适用范围和边界', 'cost': '使用者或他人承担什么代价',
    'structural_tension': '哪些利益难以兼顾，矛盾从何而来', 'current_state': '目前的实际局面',
    'public_crisis': '公开可知的危机、范围与已经显现的后果，未发生时省略',
    'world_autonomous_events': '即使主角尚未参与，已经在发生的变化及其影响范围',
}

# Keep the historical card vocabulary. Only the development pass knows the story.
_DEVELOPMENT = {
    'appear_stage', 'first_appear_stage', 'first_appear_chapter', 'lifecycle_status',
    'story_function', 'arc_type', 'arc_direction', 'arc_milestones', 'character_outline',
}
_CAST = {
    **{k: v for k, v in CAST_CARD_SPEC.items() if k not in _DEVELOPMENT},
    'id': '为此人确定唯一且沿用的编号', 'name': '正式姓名或本书中稳定使用的名字',
    'role': '身份、职业、立场和现实责任', 'last_known_location': '现在所在的地方',
    'personal_key_events': '已经影响过他的往事、本人所作的选择及其后果',
    'resources_held': '实际能动用的财物、资质、渠道与人情，区别于他估计的价值',
}
_BASE_FIELDS = tuple(k for k in SUPPORT if k in _CAST)
_MAIN_FIELDS = tuple(k for k in CORE if k in _CAST)

_RELATION = {
    'character_id': '本人编号',
    'asymmetric_relations': [{
        'target_id': '对方编号', 'target_name': '对方姓名',
        'initial_status': '两人现有的关系', 'shared_history': '已有往来和留下的利害或情分',
        'perceived_tier': '本人眼中对方的分量与权限', 'counterparty_camp': '本人认定的对方立场',
        'knows_about_target': '本人了解、误解和不知的事', 'knowledge_source': '消息或判断依据',
        'surface_attitude': '待对方的公开态度', 'true_attitude': '私下看法和缘由',
        'trust': '信任到什么程度，在哪件事上仍有保留',
    }],
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def design_document(record: Row) -> str:
    """The prose in an approved design is meant to be read with its paragraphs intact."""
    lines = []
    for field, value in record.items():
        if (field in ('story_segments', 'volume_roadmap', 'character_relations', 'asymmetric_relations')
                and isinstance(value, list) and value and all(isinstance(row, dict) for row in value)):
            lines.append(field + '\n' + '\n\n'.join(map(design_document, value)))
        else:
            lines.append(f'{field}　{value if isinstance(value, str) else _json(value)}')
    return '\n'.join(lines)


# The same library entries are also used later to plan appearances and arcs.
_AT_START = {
    '1.1_主角': '从主角自己的生活和处境中确定他最在乎的事与办事习惯。',
    '121.2_配角功能分类': '看这个人靠什么立足，掌握什么，和谁的利益相关。',
    '144_配角级别出场分类': '',
    '121.15_配角工具化检查': '从配角自己的立场判断他为什么愿意或不愿意帮人。',
    '147_他人视角与人格锚点': '旁人依据什么认识他，熟人比陌生人多了解哪一面。',
    '121.9_配角独立行动线': '配角自己正在办什么事，和哪些人已经有往来。',
    '121.14_配角关系的演变节奏': '从已有共同经历判断两人今天的亲疏。',
}


def _craft_at_start(packet: Any) -> list[str]:
    """Use the selected specialty, preserving author edits to its generated defaults."""
    from nw.cast_specs import CAST_BASE_MAP, CAST_KNOBS
    from nw.context.stage_briefings import _render_craft_packet
    from nw.world_specs import WORLD_BASE_MAP

    clock = WORLD_BASE_MAP['WORLD_HYBRID_BALANCED']['dimensions']['background_clock']
    questions = {
        '- 外部变化：' + clock: '目前有哪些期限或周期正在影响这里的生活？',
    }
    for key, question in (
        ('CAST_LONE_BREAKER', '主角眼下最难放手的是什么？哪些旧经验让他更容易相信或误判别人？'),
        ('CAST_DUAL_TENSION', '关系中的两人各有怎样的生活和追求？各自的心防从何而来？'),
        ('CAST_SQUAD_COMPLEMENT', '各人擅长解决什么难题，什么事还得靠旁人帮忙？'),
        ('CAST_POWER_ENSEMBLE', '主角的野心和信念受制于哪些人的利益，手上又有哪些筹码？'),
    ):
        questions['- 主角驱动：' + CAST_BASE_MAP[key]['dimensions']['protagonist_drive']] = question
    for option in CAST_KNOBS['antagonist_style']['options']:
        if option['id'] in ('tiered_factions', 'rival_duel'):
            key = f"- 反派逻辑：【{option['label']}】{option['directive']}"
            questions[key] = ('哪些利益把各方分开，又有哪些共同需要？' if option['id'] == 'tiered_factions'
                              else '双方因何不能同时如愿，各自的消息、人脉和手段有何长短？')
    return [questions.get(line, line) for line in _render_craft_packet(packet).splitlines() if not line.startswith(
        ('- 弧光代价：', '- 配角独立线：', '- 配角复用：', '- 微对照'))]


def _sources(payload: Row, domain: str) -> list[str]:
    from nw.substep_pipeline import _outline_author_input

    premise = {k: payload[k] for k in ('brief', 'project_card_reference', 'wizard_preferences',
                                       'approved_direction', 'project_proposal') if k in payload}
    parts = [_outline_author_input(premise, stage={'world': '2A', 'cast': '2B', 'relations': '2C'}[domain])]
    if contract := payload.get('substep_1a_contract'):
        parts.append('## 全书设计原件\n' + design_document(contract))
    if domain != 'world':
        from nw.world_handoff import cast_notes
        parts.extend(cast_notes(payload))
        parts.append('## 已定世界卡\n' + '\n\n'.join(map(design_document, payload['world_cards_2a'])))
    if domain == 'relations':
        parts.append('## 已定人物卡\n' + '\n\n'.join(map(design_document, payload['character_cards_2b'])))
    refs = _craft_at_start(payload.get(f'craft_{domain}_spec'))
    for item in payload.get('step_materials') or ():
        if not isinstance(item, dict):
            continue
        key = item.get('key') or item.get('title') or ''
        if key in _AT_START:
            content = _AT_START[key]
        else:
            use = item.get('use_for')
            excerpt = item.get('excerpt') or item.get('operation') or item.get('summary')
            content = '\n'.join(dict.fromkeys(str(v) for v in (use, excerpt) if v))
        if content:
            refs.append(f'【{key}】{content}')
    if refs:
        parts.append('## 与本书起点有关的设计参考\n' + '\n'.join(refs))
    return parts


def world_brief(payload: Row) -> str:
    from nw.world_creation import creation_brief

    return creation_brief(payload, _WORLD)


def cast_brief(payload: Row) -> str:
    from nw.substep_pipeline import _cast_atlas_lines

    parts = _sources(payload, 'cast')
    references = [{k: v for k, v in row.items() if k != 'relation_chain_hint'}
                  for row in payload.get('character_atlas_references') or () if isinstance(row, dict)]
    if atlas := _cast_atlas_lines({'character_atlas_references': references}):
        parts.append('## 可参考的人物图鉴，采用时沿用原编号\n' + '\n'.join(atlas))
    parts.append(character_method({'brief': parts[0], 'world_cards_2a': payload['world_cards_2a']}))
    parts.append('## 人物卡交付格式\n主角一人用 protagonist，重要人物用 core，常驻配角用 supporting。'
                 '主角和重要人物完整设计。已定特殊优势写入主角 golden_finger，分清作者设定与本人此时会用的部分。'
                 '把下列问题换成本书内容，其余字段按人物实际情况展开。\n'
                 '共同项 ' + '、'.join(_BASE_FIELDS) + '\n主角和重要人物另交 '
                 + '、'.join(k for k in _MAIN_FIELDS if k not in _BASE_FIELDS) + '\n' + _json({'character_cards': [_CAST]}))
    return '\n\n'.join(parts)


def relations_brief(payload: Row) -> str:
    parts = _sources(payload, 'relations')
    parts.append('## 已有关系交付格式\n沿用人物编号。每一对有往来的人互换本人和对方，分别写两条方向记录，'
                 '同一人对不同人的看法放在自己的 asymmetric_relations 数组中。\n'
                 + _json({'character_relations': [_RELATION]}))
    return '\n\n'.join(parts)


def _unique(cards: list[Row], field: str, label: str) -> None:
    seen = set()
    for card in cards:
        value = card.get(field)
        if not isinstance(value, str) or not _filled(value) or value.strip() in seen:
            raise ValueError(f'{label}的 {field} 须为非空且唯一的字符串，请核对 {value!r}。')
        card[field] = value.strip()
        seen.add(card[field])


def validate_world(data: Row) -> None:
    from nw.substep_pipeline import validate_sub2a_world

    try:
        validate_sub2a_world(data, complete=True)
    except ValueError as exc:
        if '大纲' in str(exc):
            raise ValueError('请补充实际影响人们生活和选择的规则、权限或资源条件。') from exc
        raise
    _unique(data['world_cards'], 'id', '世界卡')


def validate_cast(data: Row, *, atlas: list[Row] | None = None) -> None:
    from nw.substep_pipeline import validate_sub2b_cast

    validate_sub2b_cast(data, complete=True)
    cards = data['character_cards']
    _unique(cards, 'id', '人物卡')
    _unique(cards, 'name', '人物卡')
    references = {str(a['id']) for a in atlas or () if a.get('id')}
    for card in cards:
        name, tier = card['name'], card.get('character_tier')
        if atlas is not None and card.get('bound_atlas_id') and str(card['bound_atlas_id']) not in references:
            raise ValueError(f'「{name}」的 bound_atlas_id 请沿用本次提供的图鉴编号，未采用时省略。')
        if tier not in ('protagonist', 'core', 'supporting', 'L1', 'L2'):
            raise ValueError(f'请核对「{name}」的 character_tier。')
        main = tier in ('protagonist', 'core', 'L1')
        needed = _MAIN_FIELDS if main else _BASE_FIELDS
        missing = [k for k in needed if not _filled(card.get(k)) or card[k] == _CAST[k]]
        if missing:
            raise ValueError(f'「{name}」的起始人物卡缺少 ' + '、'.join(missing))
        if main and all(card[k] == card[COGNITION[0]] for k in COGNITION):
            raise ValueError(f'「{name}」的五类认知重复，请分开写世界、提升途径、资源、目的和专业判断。')
    if sum(c['character_tier'] == 'protagonist' for c in cards) != 1:
        raise ValueError('请用 character_tier 为 protagonist 标出一位主角。')


def validate_relations(data: Row, cards: list[Row]) -> None:
    if not isinstance(data, dict) or not isinstance(data.get('character_relations'), list):
        raise ValueError('请交付 character_relations 数组，确无既有关系时用空数组。')
    names = {c['id']: c['name'] for c in cards}
    rows = relation_entries({'character_relations': data['character_relations']}, names, strict=True)
    result = []
    for row in rows:
        cid, links = row['character_id'], row['asymmetric_relations']
        if not links:
            raise ValueError(f'请写明 {cid} 的联系对象，尚无往来时省略此人。')
        for link in links:
            if link.get('initial_status') == 'strangers_at_ch1' or not _filled(link.get('shared_history')):
                raise ValueError(f'请用 shared_history 说明 {cid} 与 {link["target_id"]} 的既有往来，陌生人省略。')
        result.append({'character_id': cid, 'asymmetric_relations': links})
    # Validate the two viewpoints independently of any later plans or earlier drafts.
    validate_relation_plan({'character_relations': result}, [{'id': k, 'name': v} for k, v in names.items()])
    data['character_relations'] = result
