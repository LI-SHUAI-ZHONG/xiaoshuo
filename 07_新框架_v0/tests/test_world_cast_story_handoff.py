"""[FAKE] Stage 2 reads the complete story and names people without changing their IDs."""
from copy import deepcopy

import pytest

from nw.cast_outline_design import validate_cast_outlines
from nw.character_delivery import CAST_CARD_SPEC, COGNITION, validate_delivery
from nw.context.stage_briefings import compile_plan_briefing
from nw.narrative_paradigms import get_explicit_material_specs
from nw.outline_handoff import bind_cast_names, inherit_outline_cast_fields, validate_outline_cast
from nw.story_material_selection import select_story_materials
from nw.substep_pipeline import (
    check_story_cards_consistency, compile_sub2a_briefing, compile_sub2b_briefing, compile_sub2c_briefing,
    merge_story_cards_substeps, validate_sub2c_relations,
)
from test_character_delivery import inputs, run_recorded


def _story():
    plan, book, world, people, relations = inputs()
    book['core_cast'][1].update(name='外校队长', name_pending=True)
    book['text'] = '[FAKE] 林川争回资格，外校队长自己另组一队。'
    book['story_segments'] = [
        dict(title='组队', story='[FAKE] 训练场被封，两校临时合租。', volume_indices=[1, 2], event_ids=['M-021']),
        dict(title='各走各的', story='[FAKE] ' + '秋季试赛。' * 800 + '\n老队长回校另办联赛。',
             volume_indices=[2, 3], event_ids=['M-022', 'M-023', 'M-024']),
    ]
    for i, route in enumerate(book['volume_roadmap'], 1):
        route['story'] = f'[FAKE] 第{i}次进城发生的事。\n该卷第{i}场赛果。'
    world['world_cards'][0]['text'] = '[FAKE] 小队靠校友相助维持。\n后来各校自立联盟。'
    return plan, book, world, people, relations


def test_all_story_paragraphs_and_ids_reach_the_three_authors_once():
    _, book, world, people, _ = _story()
    worlds, actors = world['world_cards'], people['character_cards']
    payload = {'book_outline': book}
    a = compile_sub2a_briefing(payload)
    b = compile_sub2b_briefing(payload, worlds)
    c = compile_sub2c_briefing(payload, worlds, actors)
    for message in (a, b, c, compile_plan_briefing('story_cards', payload)):
        assert book['text'] in message
        for row in [*book['story_segments'], *book['volume_roadmap']]:
            assert message.count(row['story']) == 1
        assert '各走各的（第2、3卷） M-022、M-023、M-024' in message
    assert '外校队长｜身份称呼，待定名' in b
    assert '外校队长｜人物卡定名「祝遥」' in c
    assert worlds[0]['text'] in b and worlds[0]['text'] in c
    for actor in actors:
        assert actor['character_outline']['story'] in c
        assert all(actor[key] in c for key in COGNITION)


@pytest.mark.parametrize('natural, split', [(True, True), (False, True), (True, False)])
def test_pending_name_crosses_the_actual_batches_and_relations(tmp_path, natural, split):
    plan, book, world, people, relations = _story()
    assignments = [{'character_cards': [actor]} for actor in people['character_cards']]
    replies = [plan, book, world, *assignments, relations] if split else [book, {**world, **people, **relations}]
    result, saved, calls = run_recorded(tmp_path, replies, cap=4096, natural=natural, mode='on' if split else 'off')
    assert result.step == 'sixstep:story_cards:confirm', result.reason
    assert saved['book_outline']['core_cast'][1]['name_pending'] is True
    assert saved['book_outline']['core_cast'][1]['name'] == '外校队长'
    assert saved['char_zhuyao']['name'] == '祝遥'
    assert saved['char_linchuan']['asymmetric_relations'][0]['target_id'] == 'char_zhuyao'
    assert saved['char_zhuyao']['character_outline']['encounters'][1]['main_event_ids'] == ['M-022']
    assert saved['quota']['text'] == world['world_cards'][0]['text']
    assert saved['book_outline']['story_segments'] == book['story_segments']
    for call in calls[2 if split else 1:]:
        assert '老队长回校另办联赛。' in call[-1]['content']
        assert '该卷第3场赛果。' in call[-1]['content']
    if split:
        # Each specialist gets their own deliverable, even though the store
        # groups all these calls under the same story_cards design step.
        for request in calls[2:]:
            assert '全链路协作定位' not in request[0]['content']
            assert '最多1次' in request[0]['content']
        assert 'character_cards' not in calls[2][0]['content']
        assert all(key in calls[3][0]['content'] for key in CAST_CARD_SPEC)
        assert '本批只制作 外校队长' in calls[4][-1]['content']
        assert '祝遥' in calls[5][-1]['content']


@pytest.mark.parametrize('natural', [True, False])
def test_real_request_keeps_design_references_but_not_old_chapter_quotas(tmp_path, monkeypatch, natural):
    from nw import step_materials_reader as reader

    original = reader.retrieve_explicit_materials

    def read(workspace, step, specs, **kwargs):
        if step != 'story_cards':
            return original(workspace, step, specs, **kwargs)
        assert not kwargs['for_author']
        return [dict(key=key, use_for=note, excerpt=f'[FAKE] 资料定义 {key}。；1. 每章至少登场3人。')
                for key, note in specs]

    monkeypatch.setattr(reader, 'retrieve_explicit_materials', read)
    result, _, calls = run_recorded(tmp_path, list(_story()), natural=natural)
    assert result.step == 'sixstep:story_cards:confirm', result.reason
    for stage, call in zip(('2A', '2B', '2C'), calls[2:], strict=True):
        body = call[-1]['content']
        for key, note in get_explicit_material_specs(stage):
            assert f'资料定义 {key}。' in body
            assert note in body
        assert '每章至少登场3人' not in body


def test_relation_reference_keeps_the_selected_id_and_the_actual_reason_for_a_change():
    atlas = [dict(id=f'card-{i}', title=f'范例{i}', vs_peer='同伴的处境。' * 30 + f'第{i}次分歧。',
                  shift_trigger_and_action='权衡得失。' * 30 + f'第{i}次改变。') for i in range(5)]
    data = {'character_atlas_references': atlas}
    for message in (compile_sub2b_briefing(data, []), compile_sub2c_briefing(data, [], []),
                    compile_plan_briefing('story_cards', data)):
        assert 'card-4' in message and '第4次分歧。' in message and '第4次改变。' in message


def test_curated_note_is_never_presented_as_quoted_source_text():
    row = dict(key='3.7_角色喜好', excerpt='[FAKE] 整理者的补充。', excerpt_basis='curated_fallback',
               use_for='按人物经历选用。')
    data = select_story_materials({'step_materials': [row]}, '2B', profile=None)
    result = compile_sub2b_briefing(data, [])
    assert row['use_for'] in result and row['excerpt'] not in result and '资料原文节选' not in result


def test_hero_naming_preserves_plan_tier_appearance_and_assigned_encounters():
    _, book, world, people, _ = _story()
    book['protagonist_name'] = '借场的学生'
    book['core_cast'][0].update(name='借场的学生', name_pending=True)
    before = deepcopy(book)
    cards = people['character_cards']
    hero = cards[0]
    hero.pop('appear_stage', None)
    hero.pop('first_appear_stage', None)
    inherit_outline_cast_fields(book, cards)
    assert hero['appear_stage'] == book['core_cast'][0]['appear_stage']
    assert bind_cast_names(book, cards)['protagonist_name'] == '林川'
    validate_cast_outlines(book, cards, required=True)
    assert not check_story_cards_consistency(book, world['world_cards'], cards)
    assert book == before
    with pytest.raises(ValueError, match='主角'):
        validate_delivery([{**hero, 'character_tier': 'core'}], book)
    hero['character_outline']['encounters'].pop()
    with pytest.raises(ValueError, match='交集编号'):
        validate_cast_outlines(book, cards, required=True)


def test_identity_lock_cannot_be_bypassed_by_a_pending_person():
    _, book, _, people, _ = _story()
    hero, peer = people['character_cards']
    for edits in ({'id': hero['id']}, {'name': hero['name']}, {'name': '外校队长'}):
        assert check_story_cards_consistency(book, [], [hero, {**peer, **edits}])
    assert check_story_cards_consistency(book, [], [{**hero, 'name': '新姓名'}, peer])
    with pytest.raises(ValueError, match='已定姓名'):
        validate_cast_outlines(book, [hero, peer], existing=[
            dict(kind='character', card_id=peer['id'], body={'name': '原姓名'}),
        ])
    with pytest.raises(ValueError, match='name_pending'):
        validate_outline_cast({'core_cast': [{'name': '队长', 'id': 'x', 'name_pending': 'false'}]})
    with pytest.raises(ValueError, match='稳定 id'):
        validate_outline_cast({'core_cast': [{'name': '队长', 'name_pending': True}]})


def test_independent_shared_activity_needs_no_main_event_or_forced_encounter():
    _, book, world, people, _ = _story()
    book['core_cast'] = []
    book.pop('protagonist_name')
    cards = people['character_cards']
    for person in cards:
        person['character_outline'] = dict(
            story='[FAKE] 两人留在校内自办比赛。', objective='办赛', outlook='留校',
            personal_events=[dict(event_id=f"P-{person['id']}-01", time_id='T-14', stage='冬季',
                                  action='筹款', effect='办成比赛')], encounters=[],
        )
    delivery = dict(
        character_relations=[],
        npc_autonomous_events=[dict(id='league', actors=[p['id'] for p in cards],
                                    title='校内赛', offscreen_actions='两人共同办赛', world_impact='校内有了联赛')],
        character_outline_updates=[dict(character_id=p['id'], character_outline=dict(
            personal_events=[dict(event_id=f"P-{p['id']}-01", thread='league')])) for p in cards],
    )
    validate_cast_outlines(book, cards)
    validate_sub2c_relations(delivery, cards)
    combined = merge_story_cards_substeps(world, people, delivery, book_outline=book)
    assert len(combined['npc_autonomous_events']) == 1
    for card in combined['character_cards']:
        plan = card['character_outline']
        assert not plan['encounters']
        assert plan['personal_events'][0]['thread'] == 'league'
        assert 'main_event_ids' not in plan['personal_events'][0]
