"""2C authors each perspective independently, with a separate place for offstage outcomes."""
from copy import deepcopy
import json

import pytest

from cast_design_fixture import ferry_relations
from nw.cast_relations import offscreen_rows
from nw.substep_pipeline import (
    SUB2C_RELATIONS_PROMPT, apply_combined_relations, compile_sub2c_briefing,
    merge_story_cards_substeps, validate_sub2c_relations,
)


def _cast():
    return [
        {'id': cid, 'name': name, 'character_tier': tier, 'character_outline': {
            'story': '为夜航复开验船。', 'objective': '核实船籍', 'outlook': '恢复夜航',
            'encounters': [{'event_id': 'X-01', 'stage': '船检', 'basis': '查契',
                            'action': '验印', 'effect': '发现错票'}],
        }}
        for cid, name, tier in [('ren', '小任', 'protagonist'), ('qiao', '老乔', 'core')]
    ]


def test_template_is_json_and_does_not_drop_the_knowledge_source():
    sample = json.loads(SUB2C_RELATIONS_PROMPT.split('只输出合法 JSON：', 1)[1].rstrip('。'))
    rel = sample['character_relations'][0]['asymmetric_relations'][0]
    assert rel['knowledge_source'] and rel['attitude_evolution_stages'][0]['trigger']
    assert sample['character_relations'][1]['asymmetric_relations'][0]['target_id'] == 'char_1'


def test_person_without_an_outline_still_passes_their_knowledge_boundaries_to_2c():
    card = {'id': 'clerk', 'name': '钱掌柜', 'role': '经手人', 'character_tier': 'L3',
            'resource_cognition': '凭单可重开船籍', 'cognitive_ceiling': '没有见过扣押单据的人'}
    briefing = compile_sub2c_briefing({}, [], [card])
    assert card['resource_cognition'] in briefing and card['cognitive_ceiling'] in briefing


def test_shared_encounter_needs_a_real_plan_but_frozen_old_requests_are_readable():
    cards = _cast()
    empty = {'character_relations': []}
    with pytest.raises(ValueError, match='X-01'):
        validate_sub2c_relations(empty, cards)
    validate_sub2c_relations(empty, cards, strict=False)
    with pytest.raises(ValueError, match='character_relations'):
        validate_sub2c_relations({'npc_autonomous_events': [{'title': '合作'}]}, cards)
    with pytest.raises(ValueError, match='角度'):
        validate_sub2c_relations({'character_relations': ferry_relations()[:1]}, cards)
    with pytest.raises(ValueError, match='initial_status'):
        validate_sub2c_relations({'character_relations': [
            {'source_id': 'ren', 'target_id': 'qiao', 'relation': '朋友'},
        ]}, cards)


@pytest.mark.parametrize('change', [
    {'target_id': 'typo'}, {'target_id': 'ren', 'target_name': '小任'},
    {'target_name': '另一个人'}, {'trust': ''}, {'true_attitude': ''}, {'knows_about_target': ''},
])
def test_unknown_target_self_relation_and_missing_personal_assessment_are_rejected(change):
    rels = ferry_relations()
    rels[0]['asymmetric_relations'][0].update(change)
    with pytest.raises(ValueError, match='2C'):
        validate_sub2c_relations({'character_relations': rels}, _cast())


def test_no_inferred_meeting_when_their_stories_only_share_a_time_or_a_future_event():
    ren, qiao = _cast()
    for group in ([ren], [ren, {**qiao, 'character_tier': 'L3'}]):
        validate_sub2c_relations({'character_relations': []}, group)
    for future in ({'lifecycle_status': 'unintroduced'}, {'first_appear_chapter': 9}):
        with pytest.raises(ValueError, match='X-01'):
            validate_sub2c_relations({'character_relations': []}, [ren, {**qiao, **future}])
    ren['character_outline']['encounters'][0].update(event_id='X-02', time_id='T-01')
    qiao['character_outline']['encounters'][0].update(time_id='T-01')
    validate_sub2c_relations({'character_relations': []}, [ren, qiao])
    rels = ferry_relations()
    for entry in rels:
        entry['asymmetric_relations'][0].update(initial_status='strangers_at_ch1', shared_history='无',
                                               connection_event='验票时第一次见', knows_about_target='开篇未见')
    planned = _cast()
    planned[1]['lifecycle_status'] = 'unintroduced'
    validate_sub2c_relations({'character_relations': rels}, planned)


def test_indirect_intersection_can_be_explained_without_assigning_an_acquaintance():
    cards = _cast()
    data = {'character_relations': [], 'character_outline_updates': [
        {'character_id': cid, 'character_outline': {'encounters': [{'event_id': 'X-01', 'knowledge': known}]}}
        for cid, known in [('ren', '只见错票，没见抄票的人'), ('qiao', '只见退票，无从知道谁退的')]
    ]}
    validate_sub2c_relations(data, cards)
    merged = merge_story_cards_substeps({}, {'character_cards': cards}, data)
    for card in merged['character_cards']:
        assert not card.get('asymmetric_relations')
        assert card['character_outline']['encounters'][0]['knowledge']
    data['character_outline_updates'].pop()
    with pytest.raises(ValueError, match='qiao'):
        validate_sub2c_relations(data, cards)


def test_three_people_do_not_require_a_clique():
    cast = _cast()
    cast.append({**deepcopy(cast[1]), 'id': 'wang', 'name': '小王'})
    rels = ferry_relations()
    qiao_to_wang = deepcopy(rels[1])
    qiao_to_wang['asymmetric_relations'][0].update(target_id='wang', target_name='小王')
    wang_to_qiao = {**deepcopy(rels[0]), 'character_id': 'wang'}
    validate_sub2c_relations({'character_relations': rels + [qiao_to_wang, wang_to_qiao]}, cast)


def test_combined_step_accepts_nested_and_separate_directions_then_saves_them_on_the_right_card():
    ren, qiao = _cast()
    left, right = ferry_relations()
    ren['asymmetric_relations'] = left['asymmetric_relations']
    data = {'character_cards': [ren, qiao], 'character_relations': [right]}
    apply_combined_relations(data, book={}, existing=[], strict=True)
    assert ren['asymmetric_relations'][0]['true_attitude'] == '担心害他丢船'
    assert qiao['asymmetric_relations'][0]['true_attitude'] == '感激她肯冒险'
    del data['character_relations']
    apply_combined_relations(data, book={}, existing=[], strict=True)
    data['character_relations'] = [{**right, 'character_id': 'bad_id'}]
    with pytest.raises(ValueError, match='bad_id'):
        apply_combined_relations(data, book={}, existing=[], strict=True)


def test_2c_extends_2b_draft_and_retains_all_stages_evidence_and_zero_trust():
    cast = _cast()
    old = {'time_id': 'T-00', 'after': '肯在收条上签字'}
    cast[0]['relationships'] = [{'target_id': 'qiao', 'true_attitude': '原以为对方会逃债',
                                 'attitude_stages': [old], 'ledger': {'voucher': '旧船契'}}]
    rels = ferry_relations()
    after = {'time_id': 'T-02', 'trigger': '船契被退回', 'after': '拒绝再签'}
    source = '查过全年票据。' * 100 + '终于核实承运人。'
    rels[0]['asymmetric_relations'][0].update(
        knowledge_source=source, trust=0, attitude_evolution_stages=[after], ledger={'seal': '旧公章'},
    )
    data = {'character_relations': rels}
    original = deepcopy((cast, data))
    validate_sub2c_relations(data, cast)
    merged = merge_story_cards_substeps({}, {'character_cards': cast}, data)
    ren, qiao = merged['character_cards']
    [rel] = ren['asymmetric_relations']
    assert rel['ledger'] == {'voucher': '旧船契', 'seal': '旧公章'}
    assert rel['attitude_evolution_stages'] == [old, after]
    assert rel['knowledge_source'] == source and rel['trust'] == 0
    assert rel['true_attitude'] == '担心害他丢船'
    assert qiao['asymmetric_relations'][0]['knowledge_source'] == '当年一同在场'
    assert (cast, data) == original


def test_legacy_duplicate_account_survives_but_new_requests_are_returned_for_clarification():
    rels = ferry_relations()
    group = rels[0]['asymmetric_relations']
    group.append({**group[0], 'true_attitude': '认定这人会逃债'})
    with pytest.raises(ValueError, match='重复关系'):
        validate_sub2c_relations({'character_relations': rels}, _cast())
    old = merge_story_cards_substeps({}, {'character_cards': _cast()}, {'character_relations': rels})
    assert [r['true_attitude'] for r in old['character_cards'][0]['asymmetric_relations']] == [
        '担心害他丢船', '认定这人会逃债',
    ]


def test_legacy_unspoken_attitude_is_not_automatically_a_visible_gesture():
    data = {'character_relations': [
        {'source_id': 'qiao', 'target_id': 'ren', 'attitude': '暗中相信小任'},
    ]}
    merged = merge_story_cards_substeps({}, {'character_cards': _cast()}, data)
    [rel] = merged['character_cards'][1]['asymmetric_relations']
    assert rel['attitude'] == '暗中相信小任' and 'surface_attitude' not in rel


def test_historical_flat_relations_and_independent_actions_keep_their_original_content():
    # Historical scratch libraries 34/5 and 38/10 used these field names.
    data = {
        'character_relations': [
            {'source_id': 'ren', 'target_id': 'qiao', 'target_name': '老乔', 'surface_attitude': '当面致谢'},
            {'character_id': 'qiao', 'related_to': '小任', 'relation': '怕她背锅'},
        ],
        'independent_subplots': [{'id': 'night', 'title': '夜航复开', 'character_id': 'qiao',
                                  'autonomous_action': '查船税', 'collision_point': '会审时拿出税单'}],
        'npc_autonomous_events': [{'actor': '小任', 'event': '辞工'}, {'actor': '小任', 'event': '夜校开班'}],
        'villain_schemes': [{'actor': '票号', 'goal': '垄断夜航'}],
        'character_outline_updates': [{'character_id': 'qiao', 'character_outline': {
            'encounters': [{'event_id': 'X-01', 'thread': 'night'}],
        }}],
    }
    merged = merge_story_cards_substeps({}, {'character_cards': _cast()}, data)
    ren, qiao = merged['character_cards']
    assert ren['asymmetric_relations'][0]['surface_attitude'] == '当面致谢'
    assert qiao['asymmetric_relations'][0]['target_id'] == 'ren'
    assert qiao['asymmetric_relations'][0]['relation'] == '怕她背锅'
    assert qiao['character_outline']['encounters'][0]['thread'] == 'night'
    events = merged['npc_autonomous_events']
    assert [e['offscreen_actions'] for e in events] == ['辞工', '夜校开班', '查船税']
    assert events[-1]['convergence_impact'] == '会审时拿出税单'
    assert merged['villain_schemes'][0]['target_and_stakes'] == '垄断夜航'
    assert not ren.get('arc_milestones') and not qiao.get('arc_milestones')


def test_structured_offscreen_actions_are_not_stringified_and_same_title_need_not_mean_same_event():
    stages = [{'time_id': 'T-01', 'action': '暂扣船契'}, {'time_id': 'T-02', 'action': '撤回许可'}]
    data = {
        'character_relations': [],
        'npc_autonomous_events': [{'id': 'a', 'title': '复查', 'actors': ['ren'], 'offscreen_actions': stages},
                                  {'id': 'b', 'title': '复查', 'actors': ['qiao'], 'offscreen_actions': '另找担保人'}],
        'independent_subplot_arcs': [{'subplot_id': 'a', 'title': '复查', 'progression': stages}],
        'villain_schemes': [{'title': '夺船', 'mastermind_name': '行会', 'stages': stages}],
    }
    validate_sub2c_relations(data, [])
    merged = merge_story_cards_substeps({}, {'character_cards': []}, data)
    a, b = offscreen_rows(merged)
    assert a['progression'] == a['offscreen_actions'] == stages
    assert b['offscreen_actions'] == '另找担保人'
    assert merged['villain_schemes'][0]['stages'] == stages
    with pytest.raises(ValueError, match='行动者'):
        validate_sub2c_relations({'character_relations': [], 'npc_autonomous_events': [{'title': '只有名称'}]}, [])
