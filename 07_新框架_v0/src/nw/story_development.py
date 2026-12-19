"""Complete the world and cast plans after the author has designed the book."""
from __future__ import annotations

from copy import deepcopy
import json

from nw.book_design import outline_for_reader
from nw.cast_outline_design import OUTLINE_FORMAT, OUTLINE_TASK, validate_cast_outlines
from nw.cast_relations import offscreen_rows, relation_entries
from nw.character_delivery import CAST_CARD_SPEC, CORE, SUPPORT, validate_delivery
from nw.context.stage_briefings import _render_craft_packet, _render_reference_block
from nw.opening_design import design_document
from nw.outline_handoff import inherit_outline_cast_fields, needed_for_opening, outline_cast_rows
from nw.substep_pipeline import (
    _cast_atlas_lines,
    _outline_author_input,
    check_story_cards_consistency,
    merge_story_cards_substeps,
    validate_sub2a_world,
    validate_sub2b_cast,
    validate_sub2c_relations,
)


DEVELOPMENT_PROMPT = (
    '你是本书作者。大纲已定，给卷纲补全跨阶段的人物经历、关系发展与世界变化。'
    '开篇事实沿用原卡，主角自己的成长（如独自修炼）归入主角经历。\n'
    + OUTLINE_TASK
    + '交付一个 JSON 对象，以下各组均为数组，按本书需要填写。\n'
    '【人物发展】character_outline_updates 每人用 character_id 关联原卡。'
    '沿用大纲中的 story_function 与 appear_stage，尚缺的在此补明此人影响哪件事、何时开始介入。'
    '主角和核心人物从 arc_start 推演 arc_type（positive 成长、negative 失守、flat 坚守）、'
    'arc_direction（改变或守住什么）及 arc_milestones 数组，每个节点写 trigger、stage（具体变化与代价）、status 为 planned。'
    + OUTLINE_FORMAT.replace('在各自卡内', '在更新内')
    + '【关系发展】character_relations 只写实际往来，每项写 character_id 与 asymmetric_relations 数组。'
    '仅受同一件事影响、互不认识时，各自保留所知即可。'
    '分双方立场各写 target_id、evolution_path，必要时用 attitude_evolution_stages 数组写 event_id、time_id、trigger、before、after。'
    '按各人的 knowledge_source 判断谁先知道什么、这件事如何改变他下一次对待对方的方式。'
    '已有的关系只补变化。以后才认识的双方写 initial_status 为 strangers_at_ch1、knows_about_target 和 connection_event（何时因何事相识）。'
    '新人物如有旧交，另写 initial_status、shared_history、knows_about_target、surface_attitude、true_attitude、trust。\n'
    '【世界发展】world_updates 每项写 world_id 和 world_development，沿大纲的大事写明哪一阶段因何事改变了谁的处境、资源、权限或机会。隐情在这里写其造成的影响。'
    '需要持续跟进的场外事件用 npc_autonomous_events。写 id、title、actors（人物编号数组）、trigger_window（何时因何事开始）、'
    'offscreen_actions（为自己的目的如何行事）、world_impact（使当地什么条件发生改变）。立场分歧影响后续时附 faction_stance 和 progression。'
    '若影响传到主线，再用 convergence_impact 交代何时、通过什么途径影响了哪件事。'
    '涉及暗中谋划时 villain_schemes 写 id、title、mastermind_id、motive_and_obsession、target_and_stakes、stages、exposure_weakness。'
    '个人事件或交集可用 thread 关联对应的场外事件编号。\n'
    '【补建资料】一般消息按当地人的身份、职业和接触渠道判断能知道多少，具体经手人留给卷章选择。'
    '若转折或伏笔依赖某个特定的人，沿用此人的编号与经历。新出现且还没有卡的重要人物用 new_character_cards 补全，待定名者在 name 给出姓名。'
    '新世界条件用 new_world_cards，沿用世界卡的 id、title、text 等格式，按需说明地点、势力、资源、权限和代价。'
    '新编号须唯一。人物的 lifecycle_status 记录开篇已登场 active 或尚未登场 unintroduced，日后的退出与重返记入人物大纲。'
)


_DEVELOPMENT_FORMAT = {
    'character_outline_updates': [{
        'character_id': '人物编号', 'arc_type': CAST_CARD_SPEC['arc_type'],
        'arc_direction': CAST_CARD_SPEC['arc_direction'],
        'arc_milestones': [{'trigger': '促成变化的经历', 'stage': '具体变化与代价', 'status': 'planned'}],
        'character_outline': CAST_CARD_SPEC['character_outline'],
    }],
    'character_relations': [{'character_id': '本人编号', 'asymmetric_relations': [
        {'target_id': '对方编号', 'evolution_path': '由什么事改变了双方往来'}]}],
    'world_updates': [{'world_id': '世界卡编号', 'world_development': '形势变化的来由、经过与影响'}],
    'npc_autonomous_events': [],
}


def _development_example(book: dict, opening: dict) -> dict:
    """A template illustrates the supplied type of event without preassigning an encounter."""
    sample = deepcopy(_DEVELOPMENT_FORMAT)
    plan = sample['character_outline_updates'][0]['character_outline']
    if not opening.get('character_relations'):
        sample['character_relations'] = []
    for main in book.get('protagonist_events') or ():
        if not isinstance(main, dict) or not main.get('event_id') or not main.get('time_id'):
            continue
        references = main.get('encounter_ids')
        if not isinstance(references, list) or not references:
            continue
        plan['encounters'][0].update(
            event_id=references[0], main_event_ids=[main['event_id']], time_id=main['time_id'],
            knowledge='从何得知哪些情况，仍会误判什么',
        )
        break
    else:
        plan['encounters'] = []
    return sample


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _cards(payload: dict, key: str, field: str) -> list[dict]:
    value = payload.get(key)
    if isinstance(value, dict):
        value = value.get(field)
    if not isinstance(value, list) or not value or not all(isinstance(c, dict) for c in value):
        raise ValueError(f'请先完成开篇资料 {field}。')
    return value


def _profile_gaps(book: dict, cast: list[dict]) -> dict[str, dict]:
    """An outline can give a supporting character a central role, or develop an advantage."""
    core = {row['id'] for row in outline_cast_rows(book) if row.get('id')}
    gaps = {}
    for card in cast:
        fields = []
        if card['id'] in core and card.get('character_tier') in ('supporting', 'L2'):
            fields.extend(k for k in CORE if k not in (
                'story_function', 'arc_type', 'arc_direction', 'arc_milestones') and not card.get(k))
        if card.get('character_tier') == 'protagonist' and not card.get('golden_finger'):
            advantage = str(book.get('golden_finger') or '').strip()
            if advantage and not advantage.startswith(('无金手指', '没有金手指', '不设金手指')):
                fields.append('golden_finger')
        if fields:
            gaps[card['id']] = {k: CAST_CARD_SPEC[k] for k in fields}
    return gaps


def development_brief(payload: dict) -> str:
    book = payload['book_outline']
    worlds = _cards(payload, 'world_cards_2a', 'world_cards')
    cast = _cards(payload, 'character_cards_2b', 'character_cards')
    sections = [
        _outline_author_input(payload, stage='2C'),
        '【大纲和主角事件】\n' + design_document(outline_for_reader(book)),
        '【开篇世界】\n' + '\n\n'.join(map(design_document, worlds)),
        '【开篇人物】\n' + '\n\n'.join(map(design_document, cast)),
        '【开篇已有的关系】\n' + design_document(payload['opening_relations']),
    ]
    from nw.world_handoff import author_world
    sections.extend(author_world(payload))
    if craft := _render_craft_packet(payload.get('craft_relations_spec')):
        sections.append(craft)
    if refs := _render_reference_block(payload):
        sections.extend(refs)
    if atlas := _cast_atlas_lines(payload):
        sections.extend(['【人物图鉴参考】', *atlas])
    for cid, fields in _profile_gaps(book, cast).items():
        sections.append('【大纲确定后需补齐的原卡资料】在此人的 character_outline_updates 条目里补写以下栏目。'
                        '保留原卡的职业、经历和姓名。\n' + _json({'character_id': cid, **fields}))
    known = {card['id'] for card in cast}
    missing = [row for row in outline_cast_rows(book) if row.get('id') and row['id'] not in known]
    if missing:
        new_card = {
            **{k: CAST_CARD_SPEC[k] for k in CORE if k not in ('arc_type', 'arc_direction', 'arc_milestones')},
            'resources_held': '实际能动用的财物、资质、渠道与人情',
        }
        sections.append('【大纲中需要补卡的人物】' + '、'.join(f"{c['id']} {c['name']}" for c in missing)
                        + '\n' + _json({'new_character_cards': [new_card]}))
    sections.append('【发展资料交付格式】人物按原编号写增量，开篇卡由程序保留。'
                    '若需补建常驻配角，另在 new_character_cards 填写 ' + '、'.join(SUPPORT)
                    + '。示意中的数组按每人的实际经历取舍，采用本书编号。\n'
                    + _json(_development_example(book, payload['opening_relations'])))
    return '\n\n'.join(sections)


def _rows(data: dict, key: str) -> list[dict]:
    rows = data.get(key, [])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f'{key} 应为对象数组。')
    return rows


def _index(rows: list[dict], key: str) -> dict[str, dict]:
    result = {}
    for row in rows:
        value = row.get(key)
        if not isinstance(value, str) or not value.strip() or value != value.strip() or value in result:
            raise ValueError(f'请核对缺失或重复的 {key}，每项只交一次。涉及 {value}。')
        result[value] = row
    return result


def _worlds(payload: dict, data: dict) -> list[dict]:
    worlds = deepcopy(_cards(payload, 'world_cards_2a', 'world_cards'))
    worlds.extend(_rows(data, 'new_world_cards'))
    world_data = {'world_cards': worlds}
    validate_sub2a_world(world_data)
    by_id = _index(world_data['world_cards'], 'id')
    for patch in _rows(data, 'world_updates'):
        wid = patch.get('world_id')
        change = patch.get('world_development', patch.get('world_autonomous_events'))
        if not isinstance(wid, str) or wid not in by_id or not isinstance(change, str) or not change.strip():
            raise ValueError(f'请核实世界卡编号 {wid}，并用 world_development 交代局势变化。')
        card = by_id[wid]
        # Keep the prior state and proposed changes in separate storage.
        before = card.get('world_development') or ''
        card['world_development'] = f'{before}\n{change.strip()}'.strip()
    return list(by_id.values())


def _cast(payload: dict, data: dict) -> tuple[list[dict], list[dict]]:
    cards = deepcopy(_cards(payload, 'character_cards_2b', 'character_cards'))
    additions = _rows(data, 'new_character_cards')
    # Opening characters may retain an approved reference outside this pass's selection.
    atlas_ids = {str(a['id']) for a in payload.get('character_atlas_references') or () if a.get('id')}
    initial_arcs = {card.get('id') for card in cards if card.get('arc_milestones')}
    book = payload['book_outline']
    gaps = _profile_gaps(book, cards)
    core = {row['id'] for row in outline_cast_rows(book) if row.get('id')}
    for card in cards:
        if card['id'] in core and card.get('character_tier') in ('supporting', 'L2'):
            card['character_tier'] = 'core'
    cards.extend(additions)
    by_id = _index(cards, 'id')
    _index(cards, 'name')
    if sum(c.get('character_tier') == 'protagonist' for c in cards) != 1:
        raise ValueError('请沿用开篇人物卡中唯一的主角。')
    inherit_outline_cast_fields(book, cards)
    updates = _index(_rows(data, 'character_outline_updates'), 'character_id')
    if unknown := updates.keys() - by_id.keys():
        raise ValueError('以下人物没有卡，请在 new_character_cards 补齐 ' + '、'.join(sorted(unknown)))
    for card in additions:
        if card.get('bound_atlas_id') and str(card['bound_atlas_id']) not in atlas_ids:
            raise ValueError('新增人物的 bound_atlas_id 请沿用本次提供的图鉴编号。')
        # Route nested outlines through the same event and thread checks as updates.
        if 'character_outline' in card:
            patch = updates.setdefault(card['id'], {'character_id': card['id']})
            if 'character_outline' in patch:
                raise ValueError(f"请为 {card['id']} 只交一份人物大纲。")
            patch['character_outline'] = card.pop('character_outline')
    outlines = []
    for cid, patch in updates.items():
        card = by_id[cid]
        for key in gaps.get(cid, ()):
            if key in patch:
                card[key] = patch[key]
        for field in ('story_function', 'appear_stage', 'lifecycle_status', 'arc_type', 'arc_direction', 'arc_milestones'):
            if field in patch and not card.get(field):
                card[field] = patch[field]
        if 'character_outline' in patch:
            outlines.append({'character_id': cid, 'character_outline': patch['character_outline']})
    validate_delivery(cards, book)
    for card in cards:
        if not card.get('lifecycle_status'):
            if not isinstance(card.get('appear_stage', ''), str):
                raise ValueError(f"请用文字写明 {card['id']} 的首次介入阶段 appear_stage。")
            at_start = card['character_tier'] == 'protagonist' or needed_for_opening(card)
            card['lifecycle_status'] = 'active' if at_start else 'unintroduced'
        if card['lifecycle_status'] not in ('active', 'unintroduced'):
            raise ValueError(f"请用 lifecycle_status 说明 {card['id']} 开篇是否已经登场，后来退场的经过写入人物大纲。")
        if card['id'] in initial_arcs:
            continue
        for milestone in card.get('arc_milestones') or []:
            if isinstance(milestone, dict):
                milestone['status'] = 'planned'
    cast_data = {'character_cards': cards}
    validate_sub2b_cast(cast_data, complete=True)
    return cast_data['character_cards'], outlines


def _relations(opening: dict, data: dict, names: dict[str, str]) -> list[dict]:
    known = relation_entries(opening, names, strict=True)
    existing = {(row['character_id'], r['target_id']): r
                for row in known for r in row['asymmetric_relations']}
    result = list(known)
    for row in relation_entries(data, names, strict=True):
        cid = row['character_id']
        for rel in row['asymmetric_relations']:
            old = existing.get((cid, rel['target_id']))
            if old:
                for field in old.keys() & rel.keys():
                    if old[field] != rel[field] and field not in ('evolution_path', 'attitude_evolution_stages'):
                        raise ValueError(f"请保留 {cid} 对 {rel['target_id']} 开篇的 {field}，后续变化写入 evolution_path。")
        # Relationship records can never enrich or replace an opening card's other fields.
        result.append({'character_id': cid, 'asymmetric_relations': row['asymmetric_relations']})
    return result


def merge_development(payload: dict, data: dict) -> dict:
    """Keep approved inputs unchanged. Return the complete cards for volume planning."""
    if not isinstance(data, dict):
        raise ValueError('大纲后的发展资料请交付 JSON 对象。')
    data = deepcopy(data)
    book = payload['book_outline']
    worlds = _worlds(payload, data)
    cards, updates = _cast(payload, data)
    names = {c['id']: c['name'] for c in cards}
    if overlap := names.keys() & {w['id'] for w in worlds}:
        raise ValueError('人物卡与世界卡不能共用编号 ' + '、'.join(sorted(overlap)))
    events = offscreen_rows(data, strict=True)
    schemes = offscreen_rows(data, scheme=True, strict=True)
    actors = [actor for row in events for actor in row['actors']]
    actors.extend(row.get('mastermind_id') for row in schemes)
    for actor in actors:
        if not isinstance(actor, str) or actor not in names:
            raise ValueError(f'请核对场外事件的人物编号 {actor}。')
    plan = {
        'character_outline_updates': updates,
        'character_relations': _relations(payload['opening_relations'], data, names),
        'npc_autonomous_events': events,
        'villain_schemes': schemes,
    }
    validate_sub2c_relations(plan, cards)
    result = merge_story_cards_substeps(
        {'world_cards': worlds}, {'character_cards': cards}, plan, book_outline=book,
    )
    validate_cast_outlines(book, result['character_cards'], required=True)
    if issues := check_story_cards_consistency(book, worlds, result['character_cards']):
        raise ValueError('。'.join(issues))
    return result
