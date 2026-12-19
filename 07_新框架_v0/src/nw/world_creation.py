"""Create the starting world, with separate public conditions and author knowledge."""
from __future__ import annotations

import json
from typing import Any

from nw.book_proposal import has_content

Row = dict[str, Any]

SYNOPSIS_PROMPT = """你是这本小说的世界设定作者。把作者所选类型、流派、立项和全书设计发展成一份连贯的世界总纲。
从作者给定的前提创造这本书独有的时代和生活条件，说明现有秩序怎样形成、靠什么运转、各方为什么难以同时如愿。
写到故事开始时可见的局势，交付一个 JSON 对象，唯一字段 world_outline 是中文设定原文。"""

_OUTLINE = '世界总纲。连贯写明时代与背景的来由、各体系如何共同运转、根本矛盾和眼下的公开局势。'
_SECRET = {
    'id': '隐情唯一编号', 'world_id': '关联的世界卡编号',
    'truth': '作者掌握的幕后事实、成因和实际影响',
    'signs': '现在能察觉什么，凭这些迹象还无法确定什么',
    'condition': '变化继续发展或真相能够被查明的条件',
    'known_by': '哪些身份凭何知道哪一部分，谁只掌握表象',
}


def _project(payload: Row) -> tuple[Row, Row, Row]:
    from nw.project_intent import _card_profile

    reference = payload.get('project_card_reference') or {}
    card = reference.get('card') or reference
    prefs = payload.get('wizard_preferences') or {}
    profile = _card_profile(card, card.get('combo_playbook') or {}) or _card_profile(prefs, prefs.get('combo_playbook') or {})
    return card, prefs, profile


def needs_expansion(payload: Row) -> bool:
    """Spend a separate pass on a large invented setting or intertwined world systems."""
    from nw.length_settings import MICRO_SHORT_MAX_WORDS, nearest_word_tier
    from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP

    card, prefs, profile = _project(payload)
    length = {**prefs, **(card.get('length_preferences') or {})}
    words = length.get('target_words')
    if length.get('length_mode') == 'micro_short' or type(words) is int and 0 < words <= MICRO_SHORT_MAX_WORDS:
        return False
    tier = nearest_word_tier(words) if type(words) is int else None
    types = (profile.get('main_type'), *(profile.get('sub_types') or ()))
    if any(types):
        invented = any(ATOMIC_TYPE_MAP.get(k, {}).get('era') in ('fantasy', 'scifi') for k in types)
    else:
        genres = card.get('genres') or card.get('genre_ids') or prefs.get('genre_ids') or ()
        ids = {g.get('id') if isinstance(g, dict) else g for g in genres}
        invented = any(row.get('legacy_genre_id') in ids and row.get('era') in ('fantasy', 'scifi')
                       for row in ATOMIC_TYPE_MAP.values())
    if tier and tier >= 1_000_000 and invented:
        return True

    # Look for linked concerns in the authored design, never in genre examples
    # or the reference library. A long word count by itself says little here.
    design = payload.get('substep_1a_contract') or {}
    basis = ' '.join(str(design.get(k) or '') for k in (
        'contract_summary', 'world_factions_and_stakes', 'core_conflict_direction', 'world_rules', 'power_system',
    ))
    multiple_regions = any(k in basis for k in ('跨世界', '多世界', '诸界', '星系', '诸国', '多国', '多大陆', '跨星域'))
    rival_orders = bool(design.get('world_factions_and_stakes')) or any(
        k in basis for k in ('阵营', '势力', '同盟', '邦联', '诸侯', '政权'))
    systems = bool(design.get('world_rules') or design.get('power_system')) or any(
        k in basis for k in ('力量体系', '修炼体系', '资源循环', '贸易体系', '不同法则', '资源分配'))
    return multiple_regions and rival_orders and systems


def _source_parts(payload: Row) -> list[str]:
    """Use library definitions and this step's method, including in a bare workspace."""
    from nw.materials.steps.world_design_ecology import MATERIAL as ecology
    from nw.materials.steps.world_design_setting import MATERIAL as setting
    from nw.narrative_paradigms import get_explicit_material_specs
    from nw.opening_design import _sources

    # The old reference pages also teach when to expose information in prose.
    # Only their definitions belong in the starting-world design assignment.
    definitions = {}
    for source in (setting, ecology):
        for section in source.split('\n### ')[1:]:
            name, _, body = section.partition('\n【定义】\n')
            if body:
                definitions[name] = body.partition('\n')[0]
    references = list(payload.get('step_materials') or ())
    methods = dict(get_explicit_material_specs('2W'))
    # Include the original geography, factions and resource references in a
    # new workspace too. A detached book need not have a material index yet.
    supplied = {row.get('key'): row for row in references if isinstance(row, dict)}
    core = [
        {'key': key, 'use_for': supplied.get(key, {}).get('use_for') or method, 'excerpt': definitions.get(key)}
        for key, method in methods.items()
    ]
    others = [row for row in references if isinstance(row, dict) and row.get('key') not in methods]
    return _sources({**payload, 'step_materials': core + others}, 'world')


def _method(payload: Row) -> str:
    from nw.studio.plot_materials import modern_martial

    _, _, profile = _project(payload)
    types = {profile.get('main_type'), *(profile.get('sub_types') or ())}
    if modern_martial(profile):
        approach = ('在现代社会，武力怎样练成、怎样被承认、能换来哪些实实在在的权利？'
                    '沿训练条件的来路，写出不同家庭、授业者和用人者各自的处境。')
    elif types & {'AT_XIANXIA', 'AT_XUANHUAN', 'AT_QIHUAN', 'AT_YISHI'}:
        approach = ('沿力量的来源和传承推想地域、势力与谋生方式。'
                    '强者能做到什么，又为什么仍需要别人？普通人靠什么安身？')
    elif types & {'AT_XUANYI', 'AT_TUILI'}:
        approach = '谁有资格接触什么，平时凭什么认定一件事可信，哪些异常能被当事人察觉？'
    elif types & {'AT_KEHUAN', 'AT_MOSHI', 'AT_XINGJI', 'AT_SAIBO'}:
        approach = '沿一项关键技术或生存条件推想它怎样改变生活空间、供给和权力，谁能维持它的运转？'
    else:
        approach = '从本书人物生活的圈子想起。他们靠什么立足，谁的判断最有分量，什么条件正在改变？'
    return (
        '## 怎样从立项写出世界总纲\n'
        '选一件最能体现本书看点的事物。它为什么会在这个时代出现？' + approach +
        '沿这些影响找到今天的规矩、受益者和代价承担者，把来历和现状写成相互解释的一份设定。'
        '按本书的范围取舍，集中写透最能左右人物处境的部分。'
    )


def synopsis_brief(payload: Row) -> str:
    return '\n\n'.join([*_source_parts(payload), _method(payload), json.dumps({'world_outline': _OUTLINE}, ensure_ascii=False)])


def creation_brief(payload: Row, card_format: Row) -> str:
    parts = _source_parts(payload)
    result = {}
    if outline := payload.get('world_outline'):
        parts.append('## 已定世界总纲原文\n' + outline)
        parts.append('沿用这份总纲，把它交代的条件具体化。本次只交付世界卡和幕后资料。')
    else:
        parts.append(_method(payload))
        result['world_outline'] = _OUTLINE
    parts.append(
        '## 从总纲展开世界卡\n'
        '沿着总纲中互相影响的事物分卡。把笼统的制度、能力和资源落实到当地的取得途径、实权掌握者、'
        '实际门槛与代价。写出相同条件为什么会使不同身份的人有不同的机会。'
        '关系紧密的内容可以合在一张卡里。每张写 id、title、text，按题材选用其余字段。\n'
        '## 危机和隐情\n'
        '世界总纲与世界卡写可以公开的背景。已显现的危机在 public_crisis 写明受影响的人和目前的程度。'
        '如果眼下的安稳另有代价，或者危机的来由还藏在幕后，把真实原委和知情范围单列在 world_secrets，'
        '用 world_id 关联受影响的卡。迹象、发展条件或知情人尚不存在时相应字段可留空。'
        '平常的利益分歧也能构成根本矛盾。没有隐情时 world_secrets 用空数组。'
    )
    result.update(world_cards=[card_format], world_secrets=[_SECRET])
    parts.append(json.dumps(result, ensure_ascii=False, separators=(',', ':')))
    return '\n\n'.join(parts)


def validate_synopsis(data: Row) -> None:
    value = data.get('world_outline') if isinstance(data, dict) else None
    if not isinstance(value, str) or not has_content(value) or value.strip() == _OUTLINE:
        raise ValueError('请在 world_outline 用连贯的世界总纲写明背景、运转体系和根本矛盾。')


def _public_texts(item: Any):
    if isinstance(item, str):
        yield item
    elif isinstance(item, (dict, list)):
        for value in item.values() if isinstance(item, dict) else item:
            yield from _public_texts(value)


def validate_delivery(data: Row, *, outline: str | Row | None = None) -> None:
    """Join the two-pass delivery without replacing an accepted synopsis."""
    from nw.opening_design import validate_world

    if not isinstance(data, dict):
        raise ValueError('世界设计应为 JSON 对象。')
    if outline is not None:
        previous = outline if isinstance(outline, dict) else {'world_outline': outline}
        validate_synopsis(previous)
        if 'world_outline' in data and data['world_outline'] != previous['world_outline']:
            raise ValueError('世界总纲 world_outline 已经确定，请沿用原文。')
        data['world_outline'] = previous['world_outline']
    validate_synopsis(data)
    cards = data.get('world_cards')
    if not isinstance(cards, list):
        raise ValueError('请用 world_cards 数组交付世界卡。')
    for card in cards:
        if isinstance(card, dict) and (not isinstance(card.get('text'), str) or not has_content(card['text'])):
            raise ValueError('请在每张世界卡的 text 写清这项设定如何运作、目前有什么影响。')
    validate_world(data)
    cards = data['world_cards']
    for card in cards:
        if not isinstance(card.get('public_crisis', ''), str):
            raise ValueError('public_crisis 用文字说明已显现的危机，没有时省略。')
        if card.get('world_secrets') or card.get('truth'):
            raise ValueError('幕后真相请单独写入顶层 world_secrets。')
    rows = data.get('world_secrets')
    if not isinstance(rows, list):
        raise ValueError('请交付 world_secrets 数组，没有隐情时用空数组。')
    worlds = {card['id'] for card in cards}
    used = set(worlds)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('world_secrets 每项须为对象。')
        for key in _SECRET:
            value = row.get(key, '')
            if not isinstance(value, str) or value.strip() == _SECRET[key] or (
                    key in ('id', 'world_id', 'truth') and not has_content(value)):
                raise ValueError(f'请核对 world_secrets 的 {key} 文本。')
            row[key] = value.strip() if key in ('id', 'world_id') else value
        if row['id'] in used:
            raise ValueError(f"world_secrets 的 id 重复 {row['id']}。")
        used.add(row['id'])
        if row['world_id'] not in worlds:
            raise ValueError(f"world_id 未对应本次世界卡 {row['world_id']}。")
        # Check exact copying of a substantive passage. Names and short shared
        # terminology alone do not establish that a public document gave it away.
        truth = row['truth'].strip()
        if sum(c.isalnum() for c in truth) >= 8 and any(
                truth in text for text in _public_texts([data['world_outline'], cards])):
            raise ValueError(f"请把 {row['id']} 的 truth 原文留在 world_secrets，公开设定只写可观察到的部分。")
