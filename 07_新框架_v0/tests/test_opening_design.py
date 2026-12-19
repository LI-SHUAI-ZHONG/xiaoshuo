"""[FAKE] Pre-outline authoring, normalization and handoff. No model or store."""
from copy import deepcopy
import json

import pytest

from cast_design_fixture import enrich_cast, ferry_relations
from nw.character_delivery import COGNITION
from nw.opening_design import (
    CAST_PROMPT, RELATIONS_PROMPT, WORLD_PROMPT, cast_brief, relations_brief,
    validate_cast, validate_relations, validate_world, world_brief,
)


def _cards():
    cards = [enrich_cast({'id': 'ren', 'name': '小任', 'character_tier': 'protagonist', 'want': '取回夜班薪水'}),
             enrich_cast({'id': 'qiao', 'name': '老乔', 'character_tier': 'core', 'want': '替徒弟办到船籍'})]
    for card in cards:
        for key in ('story_function', 'arc_type', 'arc_direction', 'arc_milestones'):
            del card[key]
    cards[0]['resources_held'] = {'物品': ['原契', '值夜印章']}
    return cards


def _relations():
    rows = ferry_relations()
    for row in rows:
        rel = row['asymmetric_relations'][0]
        del rel['connection_event'], rel['evolution_path']
    return {'character_relations': rows}


def test_each_task_reads_only_its_own_inputs_and_full_prior_deliveries():
    payload = dict(
        brief={'text': '河上人家的生意', 'constraints': '以船户为主'},
        project_card_reference={'card': {'genres': [{'name': '水运传奇'}], 'author_constraints': '沿用旧船名'}},
        approved_direction={'candidate': {'text': '夜航停了，船户争取重开。'}},
        substep_1a_contract={'core_selling_point': '船籍投票决定通航'},
        world_cards_2a=[{'id': 'river', 'title': '州河', 'text': '水路' * 700 + '西堤的弯道'}],
        character_cards_2b=_cards(), book_outline={'text': '旧版后续安排'},
        character_atlas_references=[{'id': 'dock', 'title': '码头旧工', 'vs_peer': '对同行客气'}],
        craft_world_spec={'prompt_block': '水路条件'}, craft_cast_spec={'prompt_block': '船户识潮\n- 弧光代价：提前规划转折'},
        craft_relations_spec={'prompt_block': '船籍上的人情债\n- 配角独立线：提前规划转折'},
        step_materials=[{'key': '条目', 'use_for': '以行业经验判断', 'excerpt': '辨别旧船的水线'},
                        {'key': '144_配角级别出场分类', 'use_for': '提前规划转折'}],
    )
    original = deepcopy(payload)
    world, cast, ties = world_brief(payload), cast_brief(payload), relations_brief(payload)
    assert payload == original
    for brief in (world, cast, ties):
        for expected in ('水运传奇', '沿用旧船名', '河上人家的生意', '以船户为主', '夜航停了，船户争取重开。',
                         '船籍投票决定通航', '以行业经验判断', '辨别旧船的水线'):
            assert expected in brief
        assert '旧版后续安排' not in brief and '提前规划转折' not in brief
    assert '水路条件' in world and '水路条件' not in cast + ties
    assert '码头旧工' in cast and '对同行客气' in cast and '码头旧工' not in world + ties
    assert '船户识潮' in cast and '船户识潮' not in world + ties
    assert '船籍上的人情债' in ties and '船籍上的人情债' not in world + cast
    assert '西堤的弯道' not in world and all('西堤的弯道' in b for b in (cast, ties))
    assert '值夜印章' not in world + cast and '值夜印章' in ties and '老乔' in ties


def test_templates_cover_starting_conditions_without_planning_future_events():
    payload = dict(world_cards_2a=[], character_cards_2b=[], project_proposal='作者已确认的船户构想')
    world, cast, ties = world_brief(payload), cast_brief(payload), relations_brief(payload)
    for text in (WORLD_PROMPT, CAST_PROMPT, RELATIONS_PROMPT, world, cast, ties):
        for forbidden in ('大纲', 'story_function', 'appear_stage', 'arc_milestones', 'character_outline',
                          'connection_event', 'evolution_path', '出场章号', '规划相遇'):
            assert forbidden not in text
    assert '作者已确认的船户构想' in world
    world_card = json.loads(world.splitlines()[-1])['world_cards'][0]
    assert {'professions_and_classes', 'world_autonomous_events', 'permissions', 'advancement_paths'} <= world_card.keys()
    cast_card = json.loads(cast.splitlines()[-1])['character_cards'][0]
    assert {*COGNITION, 'life_background', 'ongoing_affairs', 'arc_start', 'resources_held', 'personal_key_events'} <= cast_card.keys()
    relation = json.loads(ties.splitlines()[-1])['character_relations'][0]['asymmetric_relations'][0]
    assert {'shared_history', 'knowledge_source', 'surface_attitude', 'true_attitude', 'trust'} <= relation.keys()


def test_real_combo_and_specialties_reach_all_designers_without_future_assignments():
    from nw.cast_specs import compile_cast_spec
    from nw.craft_specs import build_stage_craft_spec_packet
    from nw.studio.combo_taxonomy import normalize_combo_spec
    from nw.world_specs import compile_world_spec

    profile = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU'],
                                    'tropes': ['TR_SHENGJI', 'TR_TIANFU']})
    saved = {'saved': True, 'product_dna': {'reader_promise': '练功也能养家', 'emotion_engine': '后续排章用'}}
    specs = build_stage_craft_spec_packet('story_cards', 'book', {
        'world': compile_world_spec([], base_id='WORLD_HYBRID_BALANCED', custom_notes='武馆只认旧式介绍信'),
        'cast': compile_cast_spec([], base_id='CAST_LONE_BREAKER', custom_notes='退役拳师也有自己的营生'),
    })
    contract = '武馆欠债\n\n旧学员还惦记着那张欠条。'
    proposal = '都市高武\n主角是学徒。'
    package = dict(project_card_reference={'card': {'combo_profile': profile, 'combo_playbook': saved}},
                   project_proposal=proposal, substep_1a_contract={'contract_summary': contract},
                   craft_world_spec=specs['world'], craft_cast_spec=specs['cast'], craft_relations_spec=specs['relationships'],
                   length_context={'available_tiers': ['旧版选篇幅']}, world_cards_2a=[], character_cards_2b=[])
    world, cast, ties = world_brief(package), cast_brief(package), relations_brief(package)
    for text in (world, cast, ties):
        for value in ('都市', '高武', '升级流', '天赋觉醒', '练功也能养家', contract, proposal):
            assert value in text
        for value in ('旧版选篇幅', '后续排章用', '弧光代价', '配角独立线', '至少 1 条', '靠代价修正判断'):
            assert value not in text
    assert '武馆只认旧式介绍信' in world
    assert '考核名次' in cast
    assert '退役拳师也有自己的营生' in cast and '退役拳师也有自己的营生' in ties


def test_atlas_binding_must_be_available_to_the_model():
    refs = [{'id': 'harbor', 'title': '旧港验船员', 'relation_chain_hint': '日后才有的往来'}]
    text = cast_brief({'world_cards_2a': [], 'character_atlas_references': refs})
    assert 'harbor' in text and '旧港验船员' in text and '日后才有的往来' not in text
    data = {'character_cards': _cards()}
    data['character_cards'][0]['bound_atlas_id'] = 'harbor'
    validate_cast(data, atlas=refs)
    for atlas in ([], [{'id': 'other'}]):
        with pytest.raises(ValueError, match='bound_atlas_id'):
            validate_cast(data, atlas=atlas)


def test_world_accepts_old_card_fields_and_preserves_current_trends():
    data = {'world_rules': [{'rule_id': 'river', 'rule_name': '州河', 'core_rule': '有船籍才能投票',
                             'world_clock': '水位连月下降'}]}
    validate_world(data)
    card = data['world_cards'][0]
    assert (card['id'], card['title'], card['rule'], card['world_autonomous_events']) == (
        'river', '州河', '有船籍才能投票', '水位连月下降')


@pytest.mark.parametrize('rows', [
    [], [{'id': 'a', 'title': '州河'}], [{'title': '州河', 'rule': '有船籍才能投票'}],
    [{'id': 'a', 'title': '州河', 'rule': '有船籍才能投票'}] * 2,
    [{'id': 'a', 'title': '州河', 'scene_visuals': '弯曲河道'}],
])
def test_invalid_world_cannot_supply_character_design(rows):
    with pytest.raises(ValueError) as exc:
        validate_world({'world_cards': rows})
    assert '大纲' not in str(exc.value)


def test_starting_profiles_retain_the_whole_design_without_future_fields():
    cards = _cards()
    data = {'characters': deepcopy(cards)}
    validate_cast(data)
    for original, normalized in zip(cards, data['character_cards']):
        full = {**normalized, **normalized.get('character_details', {})}
        assert all(full[k] == v for k, v in original.items())
        assert 'arc_milestones' not in normalized and 'character_outline' not in normalized


@pytest.mark.parametrize('key', [*COGNITION, 'daily_life_and_routine', 'ongoing_affairs', 'want', 'id', 'name'])
def test_identity_life_and_cognition_are_deliverables(key):
    cards = _cards()
    cards[0].pop(key)
    with pytest.raises(ValueError, match=key):
        validate_cast({'character_cards': cards})


@pytest.mark.parametrize('key', ['id', 'name', 'character_tier'])
def test_duplicates_and_missing_protagonist_are_rejected(key):
    cards = _cards()
    cards[0][key] = cards[1][key]
    with pytest.raises(ValueError):
        validate_cast({'character_cards': cards})


def test_existing_ties_are_reciprocal_without_forcing_a_meeting():
    cards, data = _cards(), _relations()
    original = deepcopy(data)
    validate_relations(data, cards)
    assert cards == _cards()
    for old, new in zip(original['character_relations'], data['character_relations'], strict=True):
        assert old['character_id'] == new['character_id']
        assert old['asymmetric_relations'][0].items() <= new['asymmetric_relations'][0].items()
    validate_relations({'character_relations': []}, cards)
    data['character_relations'].pop()
    with pytest.raises(ValueError, match='qiao'):
        validate_relations(data, cards)


@pytest.mark.parametrize('field,value', [('target_id', 'unknown'), ('target_name', '小任'), ('shared_history', ''),
                                         ('true_attitude', ''), ('initial_status', 'strangers_at_ch1')])
def test_require_anchored_existing_ties(field, value):
    data = _relations()
    data['character_relations'][0]['asymmetric_relations'][0][field] = value
    with pytest.raises(ValueError):
        validate_relations(data, _cards())
