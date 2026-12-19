"""Isolated fake-model coverage of 1A → saved 1B → 2A/2B and later volume selection."""

import pytest

from nw.cards import read_card
from nw.novel_flow import resume_job
from nw.novel_store import JobRequest, start_job
from nw.outline_handoff import inherit_outline_cast_fields, outline_cast_rows, validate_outline_cast
from nw.store import Store
from nw.story_models import CardRef
from nw.story_state import adopt_story, current_head, revision_state
from nw.substep_pipeline import (
    check_book_outline_substance, check_story_cards_consistency, compile_sub2b_briefing, compile_sub3a_briefing,
)
from nw.task_models import Budget
from six_step_fixture import STORY_CARDS, RecordingModel, desktop_config
from story_fixture import baseline


CAST = [
    {'id': 'ren', 'name': '小任', 'role': '记账员', 'appear_stage': '开篇', 'story_function': '要求验签'},
    {'id': 'qiao', 'name': '老乔', 'role': '船户', 'appear_stage': '卷一开篇', 'story_function': '拒交底账'},
    {'id': 'lin', 'name': '林静', 'role': '领航员', 'appear_stage': '卷二开篇', 'story_function': '带来新航线'},
]


def test_saved_outline_supplies_actual_substep_prompts_and_later_volume(tmp_path):
    from six_step_fixture import DIRECTION
    contract = {
        'contract_summary': DIRECTION,
        'reader_promise': '还原船户生计与航路管理之间的难题',
        'protagonist_daily_life_base': '负责码头夜间记账', 'protagonist_payoff_dna': '认识旧印记却没上过远洋船',
        'story_drive_mode': '从代船户记账到让船户管理自己出资开辟的航路',
        'combo_design_blueprint': '职业悬疑与小城群像相互支撑',
        'protagonist_want': '替船户查清签名', 'core_conflict_direction': '谁有权放行',
        'core_selling_point': '船户自证清白', 'no_easy_exit': '小任是夜航票据上唯一的签字人。',
    }
    outline = {
        'title': '[FAKE] 码头记事', 'text': '小任在码头核账。' * 420 + '\n最后把航权交还船户。',
        'opening_hook': '停航通知贴上了小任的签名。', 'ending_direction': '小任把航权交还船户。',
        'protagonist_name': '小任', 'core_cast': CAST,
        'key_turns': '船户合伙另开航路。' * 120 + '林静带人从海上回来。',
        'macro_events_and_schemes': '船户已经集资买下了新船。' * 80 + '老乔成了领航人。',
        'choice': '小任把自己的票投给船户。',
        'world_and_cast_needs': '夜航必须签字。' * 110 + '唯有旧船可向领航员申诉。',
        'story_segments': [{'title': '收回航路', 'volume_indices': list(range(1, 15)),
                            'story': '小任逐条查清航路，船户用集资买来的船重开夜航。'}],
        'volume_roadmap': [
            {'volume_index': i, 'story': f'船户凭旧契找到第{i}条航线的原始底账。', 'title': f'航线{i}', 'opening_deadlock': '旧账缺页。', 'core_conflict': '谁交账簿',
             'protagonist_journey': '小任问船户。' * 40 + f'查明第{i}条路线的去向。',
             'volume_climax': f'交回第{i}本底账。'}
            for i in range(1, 15)
        ],
    }
    world = {'id': 'ferry', 'title': '码头权限', 'rule': '签名后才能开船。',
             'text': '前夜签名作废。' * 65 + '旧船凭旧契可例外。'}
    model = RecordingModel([
        contract, outline, {'world_cards': [world]}, {'character_cards': [
            {'name': '小任', 'text': '她想核清失踪货物的去向。'},
            {**STORY_CARDS['character_cards'][1], 'story_function': '扣下账本以保住夜航权。'},
        ]},
        {'character_relations': []},
    ])
    cfg = desktop_config(tmp_path)
    object.__setattr__(cfg, 'natural_briefing', True)
    object.__setattr__(cfg, 'substeps_mode', 'on')
    with Store(tmp_path / 'book', create=True, test_mode=True) as store:
        store.init_project('[FAKE] 码头记事')
        store.add_brief('[FAKE] 小任追查签名。', '第三人称')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest(
            'design', design_scope='book', budget=Budget(10, 100000, 8192),
            governance_inputs={'confirm_steps': {'story_cards': True}},
        ))
        from cast_design_fixture import freeze_legacy_design
        freeze_legacy_design(store, job, model, cfg)
        result = resume_job(store, job.id, model, cfg)
        assert result.step == 'sixstep:story_cards:confirm', result.reason
        settings = revision_state(store, current_head(store, 'main'))['settings']
        bodies = {s['card_id']: read_card(store, CardRef(s['card_id'], s['version']))['body'] for s in settings}
    saved = bodies['book_outline']
    assert saved['contract_summary'] == contract['contract_summary']
    assert not check_book_outline_substance(saved, require_handoff=True)
    for key in ('text', 'protagonist_name', 'core_cast', 'world_and_cast_needs', 'volume_roadmap', 'story_segments'):
        assert saved[key] == outline[key]
    assert bodies['ren']['name'] == '小任' and bodies['qiao']['name'] == '老乔' and 'lin' not in bodies
    assert bodies['ren']['story_function'] == '要求验签' and bodies['ren']['first_appear_stage'] == '开篇'
    assert bodies['qiao']['story_function'] == '扣下账本以保住夜航权。'
    for messages in model.calls[2:5]:
        prompt = messages[-1]['content']
        assert outline['text'] in prompt and outline['world_and_cast_needs'] in prompt
        assert '林静' in prompt and 'ID：lin' in prompt and '卷二开篇' in prompt and '带来新航线' in prompt
        assert '交回第14本底账。' in prompt
        assert all(outline[key] in prompt for key in ('choice', 'key_turns', 'macro_events_and_schemes'))
        assert '查明第14条路线的去向。' in prompt
    assert world['rule'] in model.calls[3][-1]['content'] and world['text'] in model.calls[3][-1]['content']
    volume = compile_sub3a_briefing({'book_outline': saved, 'volume_index': 13})
    assert saved['story_segments'][0]['story'] in volume and saved['volume_roadmap'][12]['story'] in volume
    assert '本卷【第13卷·航线13】' in volume and '查明第13条路线的去向。' in volume
    assert saved['volume_roadmap'][13]['story'] not in volume
    # Legacy outlines have no separately allocated passages. Keep their neighbouring milestones.
    legacy = {key: value for key, value in saved.items() if key != 'story_segments'}
    legacy['volume_roadmap'] = [{k: v for k, v in row.items() if k != 'story'} for row in saved['volume_roadmap']]
    old = compile_sub3a_briefing({'book_outline': legacy, 'volume_index': 13})
    assert '交回第12本底账。' in old and '交回第14本底账。' in old


def test_cast_checks_only_explicit_opening_people_and_preserves_reserved_pairs():
    book = {'protagonist_name': '小任', 'core_cast': CAST + [{'name': '张平'}, {'id': 'xu', 'name': '小许'}]}
    chars = STORY_CARDS['character_cards']
    assert not check_story_cards_consistency(book, [], chars)
    assert any('老乔' in err for err in check_story_cards_consistency(book, [], chars[:1]))
    assert any('小任' in err for err in check_story_cards_consistency(book, [], chars[1:]))
    for wrong in ({'id': 'lin', 'name': '新人'}, {'id': 'someone', 'name': '林静'}, {'name': '林静'}):
        assert any('lin' in err for err in check_story_cards_consistency(book, [], [*chars, wrong]))
    with pytest.raises(ValueError, match='ID'):
        validate_outline_cast({'core_cast': [*CAST, {'id': 'ren', 'name': '新人'}]})


def test_legacy_names_and_unstructured_needs_do_not_force_cast_creation():
    book = {'text': '旧书纲', 'world_and_cast_needs': '名单待定。', 'core_cast': ['老乔', {'name': '林静'}]}
    validate_outline_cast(book)
    assert outline_cast_rows(book) == [{'name': '老乔'}, {'name': '林静'}]
    assert not check_story_cards_consistency(book, [], [{'name': '小任'}])
    assert not check_story_cards_consistency({'text': '旧书纲'}, [], [{'name': '小任'}])
    cards = [{'name': '林静'}, {'name': '老乔', 'id': 'other'}]
    inherit_outline_cast_fields(book, cards)
    assert cards == [{'name': '林静'}, {'name': '老乔', 'id': 'other'}]
    inherit_outline_cast_fields({'core_cast': CAST}, cards)
    assert cards[1] == {'name': '老乔', 'id': 'other'}
    worlds = [{'title': f'岸线{i}', 'rule': f'第{i}条权限'} for i in range(1, 13)]
    worlds[-1]['limits'] = [f'第{i}条补充限制' for i in range(1, 10)]
    prompt = compile_sub2b_briefing({'book_outline': book}, worlds)
    assert '名单待定。' in prompt and '第12条权限' in prompt and '第9条补充限制' in prompt
