"""[FAKE] Isolated world-design contracts, without a model or production library."""
from copy import deepcopy
import json

import pytest

from nw.narrative_paradigms import get_explicit_material_specs
from nw.opening_design import world_brief, validate_world
from nw.world_creation import needs_expansion, synopsis_brief, validate_delivery, validate_synopsis


OUTLINE = ('潮港依靠退潮时露出的桥面向岛上运粮。首批修桥人以通行费养桥，后人沿用了世袭的验潮资格。\n\n'
           '海平面升高，通行时间越来越短。岛上船户要求提前开桥，守桥人却要为每一起翻车事故赔偿。')


def _delivery():
    return dict(
        world_outline=OUTLINE,
        world_cards=[dict(id='bridge', title='潮桥', text='验潮人认定桥面可通行时才收通行费。',
                          public_crisis='潮水退得晚，运粮时间缩短。', permissions='仅持牌人可开桥')],
        world_secrets=[dict(id='tide', world_id='bridge', truth='两座潮标在同一夜被抬高。',
                            signs='桥面旧刻度线与水渍错位。', condition='对照造桥时的基准记录。',
                            known_by='修桥匠知道潮标拆过，不知改了高度。')],
    )


def test_new_references_are_original_definitions_and_compatible_with_legacy_selection():
    legacy = get_explicit_material_specs('2A')
    current = get_explicit_material_specs('2W')
    assert set(legacy) < set(current)
    assert len(dict(current)) == len(current)
    sources = {
        '34.1_先验预设': '世界的最基础前提',
        '20.1_生态系统层级': '世界生态从宏观到微观的组织结构',
        '31.3_核心矛盾': '世界层面的根本冲突',
        '32.5_暗流期': '表面稳定之下矛盾积累的阶段',
        '23.1_隐蔽流': '主角视线之外的、暗中运作的力量或事件',
    }
    assert sources.keys() <= dict(current).keys()
    payload = dict(step_materials=[{'key': '32.5_暗流期', 'use_for': '观察桥面变化', 'excerpt': '开篇三章写满异象'},
                                   {'key': '31.2_地理结构', 'use_for': '对照潮路与海道'}])
    for brief in (world_brief(payload), synopsis_brief(payload)):
        for key, definition in sources.items():
            assert brief.count(key) == 1
            assert definition in brief
        assert '观察桥面变化' in brief and '对照潮路与海道' in brief
        assert all(brief.count(key) == 1 for key, _ in legacy)
        assert '世界的地理划分和空间框架' in brief and '资源从低到高的价值梯级' in brief
        assert '开篇三章写满异象' not in brief


def test_single_and_split_briefs_read_the_design_without_rewriting_the_previous_task():
    base = dict(project_proposal='潮港的运粮生意', substep_1a_contract={'contract_summary': '验潮人与岛上船户的通行之争'},
                craft_world_spec={'prompt_block': '作者补充　以潮汐定作息'}, book_outline={'text': '后期大纲误入'})
    first = synopsis_brief(base)
    together = world_brief(base)
    second = world_brief({**base, 'world_outline': OUTLINE})
    for part in (first, together, second):
        assert all(value in part for value in ('潮港的运粮生意', '验潮人与岛上船户的通行之争', '以潮汐定作息'))
        assert '后期大纲误入' not in part
    assert set(json.loads(first.splitlines()[-1])) == {'world_outline'}
    assert OUTLINE in second
    combined_fields = json.loads(together.splitlines()[-1])
    assert combined_fields.pop('world_outline')
    assert json.loads(second.splitlines()[-1]) == combined_fields
    assert {'world_cards', 'world_secrets'} == combined_fields.keys()
    assert {'id', 'world_id', 'truth', 'signs', 'known_by', 'condition'} == combined_fields['world_secrets'][0].keys()
    assert {'public_crisis', 'world_autonomous_events', 'current_state', 'structural_tension',
            'permissions', 'professions_and_classes', 'history', 'physics_and_power_engine'} <= combined_fields['world_cards'][0].keys()


def test_tier_and_subject_jointly_select_a_separate_overview():
    def project(words, main, *subs):
        return {'project_card_reference': {'card': {'length_preferences': {'target_words': words},
                                                    'combo_profile': {'main_type': main, 'sub_types': list(subs)}}}}

    assert needs_expansion(project(1_000_000, 'AT_DUSHI', 'AT_GAOWU'))
    assert needs_expansion(project(1_500_000, 'AT_XIANXIA'))
    assert not needs_expansion(project(1_000_000, 'AT_DUSHI'))
    assert not needs_expansion(project(300_000, 'AT_DUSHI', 'AT_ZHICHANG'))
    assert not needs_expansion(project(300_000, 'AT_XIANXIA'))
    assert not needs_expansion({'wizard_preferences': {'combo_profile': {'main_type': 'AT_KEHUAN'}}})
    assert needs_expansion({'wizard_preferences': {'target_words': 1_000_000, 'genre_ids': ['GENRE_KEHUAN']}})
    complex_book = {'substep_1a_contract': {'contract_summary': '诸国依靠贸易体系维持秩序。', 'world_factions_and_stakes': '东西两大同盟争夺水路。'}}
    assert needs_expansion(complex_book)
    assert not needs_expansion({**complex_book, 'wizard_preferences': {'length_mode': 'micro_short'}})


def test_selected_subject_changes_the_method_not_the_facts():
    modern = {'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU']}
    fantasy = {'main_type': 'AT_XIANXIA'}
    for render in (world_brief, synopsis_brief):
        book = render({'project_card_reference': {'card': {'combo_profile': modern}}})
        assert '武力怎样练成' in book and '力量的来源和传承' not in book
        book = render({'wizard_preferences': {'combo_profile': fantasy}})
        assert '力量的来源和传承' in book and '武力怎样练成' not in book


def test_both_deliveries_preserve_the_same_overview_and_keep_secrets_out_of_cards():
    single = _delivery()
    split = deepcopy(single)
    previous = {'world_outline': split.pop('world_outline')}
    validate_synopsis(previous)
    validate_delivery(split, outline=previous)
    validate_delivery(single)
    assert single == split
    assert single['world_outline'] == OUTLINE
    assert '被抬高' not in str(single['world_cards'])
    assert '被抬高' in single['world_secrets'][0]['truth']
    split['world_outline'] = '替换总纲'
    with pytest.raises(ValueError, match='world_outline'):
        validate_delivery(split, outline=OUTLINE)


@pytest.mark.parametrize('value', [None, [], ['背景'], '待定', '  '])
def test_synopsis_must_be_design_text(value):
    with pytest.raises(ValueError, match='world_outline'):
        validate_synopsis({'world_outline': value})


def test_a_public_world_needs_no_hidden_crisis_or_invented_signs():
    data = _delivery()
    del data['world_cards'][0]['public_crisis']
    data['world_secrets'] = []
    validate_delivery(data)
    assert data['world_secrets'] == []
    old = {'world_cards': data['world_cards']}
    validate_world(old)
    with pytest.raises(ValueError, match='world_outline'):
        validate_delivery(old)
    with pytest.raises(ValueError, match='world_secrets'):
        validate_delivery(old, outline=OUTLINE)
    data['world_secrets'].append({'id': 'tide', 'world_id': 'bridge', 'truth': '旧桥曾经改名。'})
    validate_delivery(data)
    assert all(data['world_secrets'][0][k] == '' for k in ('known_by', 'condition', 'signs'))


@pytest.mark.parametrize('key,value', [('id', ' '), ('world_id', 'missing'), ('truth', '暂无'),
                                       ('known_by', []), ('condition', 2), ('signs', {})])
def test_hidden_details_use_named_cards_and_text(key, value):
    data = _delivery()
    data['world_secrets'][0][key] = value
    with pytest.raises(ValueError, match=key):
        validate_delivery(data)


def test_secret_ids_do_not_collide_and_truth_is_not_a_public_card_field():
    data = _delivery()
    data['world_secrets'].append(deepcopy(data['world_secrets'][0]))
    with pytest.raises(ValueError, match='id'):
        validate_delivery(data)
    data['world_cards'][0]['truth'] = data['world_secrets'].pop()['truth']
    with pytest.raises(ValueError, match='world_secrets'):
        validate_delivery(data)


@pytest.mark.parametrize('location', ['overview', 'card', 'nested'])
def test_full_hidden_passages_do_not_belong_in_public_material(location):
    data = _delivery()
    truth = data['world_secrets'][0]['truth']
    if location == 'overview':
        data['world_outline'] += '\n' + truth
    elif location == 'card':
        data['world_cards'][0]['public_crisis'] += truth
    else:
        data['world_cards'][0]['details'] = [{'remarks': truth}]
    with pytest.raises(ValueError, match='truth'):
        validate_delivery(data)
    shared_term = _delivery()
    shared_term['world_secrets'][0]['truth'] = '潮桥'
    validate_delivery(shared_term)
