"""Round-trip the actual saved 1B → 2B → 2C character story on an isolated branch."""
from copy import deepcopy

import pytest

from nw.cards import read_card
from nw.cast_outline_design import (
    bind_character_timeline, validate_book_timeline, validate_cast_outlines, validate_character_event_ids,
    validate_character_outline, validate_protagonist_events,
)
from nw.outline_handoff import validate_outline_cast
from nw.novel_flow import resume_job
from nw.novel_store import JobRequest, start_job
from nw.store import Store
from nw.story_models import CardRef
from nw.story_state import adopt_story, current_head, revision_state
from nw.substep_pipeline import compile_sub2c_briefing, compile_sub3a_briefing, merge_story_cards_substeps
from nw.task_models import Budget
from cast_design_fixture import enrich_cast, ferry_relations
from six_step_fixture import DIRECTION, RecordingModel, desktop_config
from story_fixture import baseline


def encounter(eid='meet'):
    return {'event_id': eid, 'stage': '夜航复开', 'basis': '联名船户都得来表决',
            'action': '为自己当年的那张假票作证', 'effect': '补贴改按船次发放'}


def personal(eid='P-qiao-01'):
    return {'event_id': eid, 'volume_index': 1, 'stage': '开篇', 'action': '赎回老船', 'effect': '拿回船籍'}


def main_event(eid='M-001', time='T-01', links=('X-01',)):
    return {'event_id': eid, 'time_id': time, 'stage': '开春的表决会', 'goal': '让船户自己签字',
            'action': '承认冒签', 'effect': '要交出值夜牌', 'encounter_ids': list(links), 'volume_index': 1}


def story():
    return {'story': '[FAKE] 老乔把船卖给同业才还清了旧债。\n' + '船户的孩子轮流在他家吃晚饭。' * 35
            + '他到会才知道自己买回的船连着欠了三年的夜航税。',
            'objective': '买回老船，亲自带徒弟', 'outlook': '徒弟独自出师',
            'encounters': [encounter(), {**encounter('launch'), 'stage': '新船下水', 'action': '把船交给徒弟'}]}


def test_story_passes_unchanged_through_actual_requests_and_saved_cards(tmp_path):
    contract = {'contract_summary': DIRECTION, 'reader_promise': '船户自己决定归路',
                'protagonist_daily_life_base': '在码头值夜', 'protagonist_payoff_dna': '懂签字规程却低估了代签的代价',
                'story_drive_mode': '让原本不会签字的船户也能亲自行使表决权',
                'combo_design_blueprint': '码头群像与职业悬疑', 'protagonist_want': '为船户争取签字权',
                'core_conflict_direction': '谁有权签字', 'core_selling_point': '船户自证清白',
                'no_easy_exit': '小任是唯一在假票上签了字的人'}
    book = {
        'title': '[FAKE] 码头记事', 'text': '小任冒名签字的事传遍码头。\n老乔最后也来做了证。',
        'single_volume': True, 'opening_hook': '小任被撤职', 'ending_direction': '夜航由船户联署',
        'key_turns': '老乔决定出面作证', 'choice': '小任公开承认自己的代签',
        'world_and_cast_needs': '投票资格与船籍跟船走', 'protagonist_name': '小任',
        'protagonist_events': [
            main_event(),
            {**main_event('M-002', 'T-02', ('X-02',)), 'stage': '入夏', 'goal': '让徒弟认全船籍字样',
             'action': '在船上办夜校', 'effect': '第一位学徒拿到行船许可'},
        ],
        'core_cast': [
            {'id': 'ren', 'name': '小任', 'role': '值夜员', 'appear_stage': '开篇',
             'story_function': '替没有投票权的船户签字', 'outlook': '辞了职在家开夜校', 'encounter_ids': ['X-01']},
            {'id': 'qiao', 'name': '老乔', 'role': '船户', 'appear_stage': '中段',
             'story_function': '联署重开夜航', 'outlook': '徒弟独自出师', 'encounter_ids': ['X-01', 'X-02']},
        ],
    }
    world = {'id': 'rule', 'title': '表决', 'rule': '船户实名', 'text': '持旧契的船户也有表决权。'}
    original = story()
    original['personal_events'] = [
        personal(),
        {**personal('P-qiao-02'), 'action': '替小徒弟找回生父', 'effect': '过年两家一起过'},
    ]
    original['encounters'][0].update(event_id='X-01', volume_index=1)
    original['encounters'][1]['event_id'] = 'X-02'
    cast = [
        {'name': '小任', 'role': '值夜员', 'want': '争取签字权', 'character_tier': 'protagonist',
         'character_outline': {'story': '从代人签字到教人识字', 'objective': '船户自己签字', 'outlook': '开夜校',
                               'personal_events': [],
                               'encounters': [{**encounter('X-01'), 'action': '承认冒签', 'effect': '丢了差事'}]}},
        {'name': '老乔', 'role': '船户', 'want': '买回船', 'character_tier': 'core',
         'personal_key_events': '十二年前卖船', 'knowledge_scope': '知道船的旧账',
         'lifecycle_status': 'unintroduced', 'character_outline': original,
         'arc_milestones': [{'stage': '独自还债', 'trigger': '卖船', 'status': 'active'}]},
    ]
    cast = [enrich_cast(c) for c in cast]
    action = '替徒弟向商会申诉。' * 350 + '商会同意减免过期税。'
    own_patch = {'event_id': 'P-qiao-01', 'thread': 'old_tax', 'effect': '拿回船籍也背上旧债',
                 'time_id': 'T-00', 'main_event_ids': ['M-001']}
    patch = {'event_id': 'X-01', 'personal_event_ids': ['P-qiao-01'], 'knowledge': '只知道欠税，没收到减免批文',
             'destination': '转去船厂', 'return_if': '船厂补开旧契', 'effect': '替同船的人补办了船籍'}
    relations = {
        'character_relations': ferry_relations(),
        'npc_autonomous_events': [{'id': 'old_tax', 'title': '夜航税', 'actors': ['qiao'], 'offscreen_actions': action}],
        'villain_schemes': [{'id': 'scheme', 'title': '冒名', 'mastermind_id': 'qiao', 'stages': action}],
        'character_outline_updates': [{'character_id': 'qiao', 'character_outline': {
            'encounters': [patch], 'personal_events': [own_patch]}}],
    }
    stages = [{'event_id': 'X-01', 'time_id': 'T-01', 'trigger': '承认冒签', 'before': '信她守规矩', 'after': '只信原件'}]
    relations['character_relations'][1]['asymmetric_relations'][0].update(
        knowledge_source=action, attitude_evolution_stages=stages, trust=0,
    )
    provider = RecordingModel([contract, book, {'world_cards': [world]}, {'character_cards': cast}, relations])
    config = desktop_config(tmp_path)
    object.__setattr__(config, 'natural_briefing', True)
    object.__setattr__(config, 'substeps_mode', 'on')
    with Store(tmp_path / 'book', create=True, test_mode=True) as store:
        store.init_project('[FAKE] 码头记事')
        store.add_brief('[FAKE] 老乔带过三个徒弟', '救人旧事不改')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest('design', design_scope='book', budget=Budget(10, 100000, 8192),
                                         governance_inputs={'confirm_steps': {'story_cards': True}}))
        from cast_design_fixture import freeze_legacy_design
        freeze_legacy_design(store, job, provider, config)
        result = resume_job(store, job.id, provider, config)
        assert result.step == 'sixstep:story_cards:confirm', result.reason
        settings = revision_state(store, current_head(store, 'main'))['settings']
        cards = {ref['card_id']: read_card(store, CardRef(ref['card_id'], ref['version']))['body'] for ref in settings}

    assert len(provider.calls) == 5
    assert 'outlook' in provider.calls[1][0]['content']
    assert 'encounter_ids' in provider.calls[1][0]['content']
    assert 'protagonist_events' in provider.calls[1][0]['content']
    assert 'character_outline' in provider.calls[3][0]['content']
    assert 'character_outline_updates' in provider.calls[4][0]['content']
    assert all(field in provider.calls[4][0]['content'] for field in (
        'knowledge_source', 'attitude_evolution_stages', 'cast-relations-v2',
    ))
    for messages in provider.calls[3:5]:
        assert 'personal_event_ids' in messages[0]['content'] and 'personal_events' in messages[0]['content']
        assert 'main_event_ids' in messages[0]['content'] and 'time_id' in messages[0]['content']
        received = messages[-1]['content']
        assert 'X-01、X-02' in received
        assert 'M-002' in received and 'T-02' in received and '第一位学徒拿到行船许可' in received
        for required in ('老乔带过三个徒弟', '救人旧事不改', DIRECTION, book['text'], '辞了职在家开夜校', world['text']):
            assert required in received
    assert original['story'] in provider.calls[4][-1]['content']
    assert 'P-qiao-02' in provider.calls[4][-1]['content'] and '替小徒弟找回生父' in provider.calls[4][-1]['content']
    assert '"main_event_ids": ["M-001"]' in provider.calls[4][-1]['content']
    assert cards['book_outline']['core_cast'] == book['core_cast']
    assert cards['book_outline']['protagonist_events'] == book['protagonist_events']
    assert cards['world_independent_subplots']['npc_autonomous_events'][0]['offscreen_actions'] == action
    assert cards['world_villain_schemes']['villain_schemes'][0]['stages'] == action
    for key, event_id in (('world_independent_subplots', 'old_tax'), ('world_villain_schemes', 'scheme')):
        volume = compile_sub3a_briefing({'world_cards': [{'id': key, **cards[key]}]})
        assert event_id in volume and volume.count(action) == 1
    qiao = cards['qiao']
    expected = deepcopy(original)
    expected['encounters'][0].update(patch)
    expected['encounters'][0].update(main_event_ids=['M-001'], time_id='T-01')
    expected['encounters'][1].update(main_event_ids=['M-002'], time_id='T-02')
    expected['personal_events'][0].update(own_patch)
    assert qiao['character_outline'] == expected
    assert qiao['first_appear_stage'] == '中段' and qiao['lifecycle_status'] == 'unintroduced'
    assert qiao['knowledge_scope'] == '知道船的旧账' and qiao['personal_key_events'] == '十二年前卖船'
    assert qiao['asymmetric_relations'][0]['target_id'] == 'ren'
    assert qiao['asymmetric_relations'][0]['knowledge_source'] == action
    assert qiao['asymmetric_relations'][0]['attitude_evolution_stages'] == stages
    assert qiao['asymmetric_relations'][0]['trust'] == 0
    assert qiao['arc_milestones'] == cast[1]['arc_milestones']
    expected_ren = deepcopy(cast[0]['character_outline'])
    expected_ren['encounters'][0].update(main_event_ids=['M-001'], time_id='T-01')
    assert cards['ren']['character_outline'] == expected_ren
    assert cards['ren']['asymmetric_relations'][0]['target_id'] == 'qiao'
    assert cards['ren']['asymmetric_relations'][0]['knowledge_source'] == '当年一同在场'


@pytest.mark.parametrize('events', [
    [], [main_event(), main_event(time='T-02')], [main_event('X-01')], [main_event(time='')],
    [main_event(links=('P-ren-01',))], [main_event(links=('X-01', 'X-01'))],
    [{**main_event(), 'volume_index': 0}], [{**main_event(), 'goal': None}],
])
def test_protagonist_events_need_unique_ids_with_complete_story_facts(events):
    with pytest.raises(ValueError):
        validate_protagonist_events(events)


def test_only_established_intersections_link_two_people_to_the_same_main_event():
    book = {'protagonist_events': [main_event(), main_event('M-002', links=())]}
    validate_book_timeline(book)
    validate_book_timeline({'title': '旧版书纲'})
    with pytest.raises(ValueError, match='protagonist_events'):
        validate_book_timeline({}, required=True)
    with pytest.raises(ValueError, match='X-02'):
        validate_book_timeline({**book, 'core_cast': [{'id': 'a', 'name': '甲', 'encounter_ids': ['X-02']}]})
    own = {**personal(), 'time_id': 'T-01'}
    card = {'id': 'qiao', 'character_outline': {**story(), 'personal_events': [own], 'encounters': [encounter('X-01')]}}
    old = deepcopy(card)
    bind_character_timeline({}, [card])
    assert card == old
    bind_character_timeline(book, [card])
    assert card['character_outline']['personal_events'] == [own]
    event = card['character_outline']['encounters'][0]
    assert event == {**encounter('X-01'), 'main_event_ids': ['M-001'], 'time_id': 'T-01'}
    assert 'knowledge' not in event and 'asymmetric_relations' not in card


def test_multiple_main_events_are_not_guessed_and_unrelated_personal_threads_stay_independent():
    book = {'protagonist_events': [main_event(), main_event('M-002', 'T-02')]}
    card = {'id': 'a', 'character_outline': {**story(), 'encounters': [encounter('X-01')]}}
    with pytest.raises(ValueError, match='X-01'):
        bind_character_timeline(book, [card])
    card['character_outline']['encounters'][0]['time_id'] = 'T-02'
    bind_character_timeline(book, [card])
    assert card['character_outline']['encounters'][0]['main_event_ids'] == ['M-002']


@pytest.mark.parametrize('change', [
    {'main_event_ids': ['M-777']}, {'main_event_ids': ['M-002']}, {'time_id': 'T-02'},
    {'main_event_ids': ['X-01']}, {'main_event_ids': ['M-001', 'M-001']},
])
def test_2c_cannot_detach_an_encounter_from_its_story_time(change):
    book = {'protagonist_events': [main_event(), main_event('M-002', 'T-02', ('X-02',))]}
    cast = {'character_cards': [{'id': 'a', 'character_outline': {**story(), 'encounters': [encounter('X-01')]}}]}
    before = deepcopy(cast)
    patch = {'character_id': 'a', 'character_outline': {'encounters': [{'event_id': 'X-01', **change}]}}
    with pytest.raises(ValueError, match='X-01'):
        merge_story_cards_substeps({}, cast, {'character_outline_updates': [patch]}, book_outline=book)
    assert cast == before


@pytest.mark.parametrize('ids', ['X-01', ['P-qiao-01'], ['X-01', 'X-01'], [''], [None]])
def test_book_declares_distinct_shared_events_per_person(ids):
    with pytest.raises(ValueError, match='encounter_ids'):
        validate_outline_cast({'core_cast': [{'name': '乔', 'id': 'qiao', 'encounter_ids': ids}]})


def test_book_handoff_cannot_drop_a_named_encounter():
    book = {'core_cast': [{'id': 'qiao', 'name': '乔', 'encounter_ids': ['X-01', 'X-02']}]}
    plan = {**story(), 'personal_events': [], 'encounters': [encounter('X-01')]}
    with pytest.raises(ValueError, match='X-02'):
        validate_cast_outlines(book, [{'id': 'qiao', 'name': '乔', 'character_outline': plan}])


def test_independent_event_does_not_require_a_meeting_or_a_return():
    validate_character_outline({**story(), 'personal_events': [personal()], 'encounters': []})
    validate_character_outline({**story(), 'personal_events': [], 'encounters': [encounter('X-01')]})


@pytest.mark.parametrize('refs', [['P-ren-01'], ['X-01'], ['P-qiao-01', 'P-qiao-01'], 'P-qiao-01'])
def test_link_must_be_a_list_of_this_persons_own_events(refs):
    with pytest.raises(ValueError, match='personal_event_ids'):
        validate_character_outline({**story(), 'personal_events': [personal()],
                                    'encounters': [{**encounter('X-01'), 'personal_event_ids': refs}]})


def test_personal_ids_cannot_be_reassigned_in_cast_or_relation_revision():
    owner = {'id': 'qiao', 'name': '乔', 'character_outline': {**story(), 'personal_events': [personal()]}}
    other = {'id': 'ren', 'name': '任', 'character_outline': story()}
    duplicate = {**other, 'character_outline': owner['character_outline']}
    saved = {'card_id': 'qiao', 'kind': 'character', 'body': {'character_outline': owner['character_outline']}}
    validate_character_event_ids([owner, saved, other])
    with pytest.raises(ValueError, match='P-qiao-01'):
        validate_cast_outlines({}, [owner, duplicate])
    with pytest.raises(ValueError, match='P-qiao-01'):
        validate_cast_outlines({}, [duplicate], existing=[saved])
    patch = {'character_id': 'ren', 'character_outline': {'personal_events': [personal()]}}
    with pytest.raises(ValueError, match='P-qiao-01'):
        merge_story_cards_substeps({}, {'character_cards': [owner, other]}, {'character_outline_updates': [patch]})
    with pytest.raises(ValueError, match='P-qiao-01'):
        validate_character_outline({**story(), 'encounters': [encounter('P-qiao-01')]})
    with pytest.raises(ValueError, match='X-01'):
        validate_character_outline({**story(), 'personal_events': [personal('X-01')]})


def test_legacy_roster_needs_no_backfill_but_new_work_includes_later_people():
    book = {'core_cast': [{'name': '甲', 'id': 'a'}, {'name': '乙', 'id': 'b', 'appear_stage': '卷三'}]}
    card = {'name': '甲', 'id': 'a', 'character_tier': 'protagonist'}
    validate_cast_outlines(book, [card])
    with pytest.raises(ValueError, match='乙'):
        validate_cast_outlines(book, [card], required=True)
    book['core_cast'][1]['outlook'] = '继续出海'
    with pytest.raises(ValueError, match='甲'):
        validate_cast_outlines(book, [card, {'name': '乙', 'id': 'b'}])
    validate_cast_outlines(book, [{**card, 'character_outline': story()}, {'name': '乙', 'id': 'b', 'character_outline': story()},
                                  {'name': '丙', 'id': 'c', 'character_tier': 'supporting'}])


@pytest.mark.parametrize('partial', [
    {'story': ''}, {'encounters': []}, {'encounters': [encounter(), encounter()]},
    {'encounters': [{**encounter(), 'basis': ''}]},
])
def test_incomplete_story_is_reported_without_making_up_a_result(partial):
    with pytest.raises(ValueError, match='人物'):
        validate_character_outline({**story(), **partial})


def test_updates_are_addressed_by_identity_and_event_without_dropping_other_plans():
    old = {'character_cards': [{'name': '乔', 'id': 'q', 'character_outline': story()}]}
    before = deepcopy(old)
    plan = {'encounters': [encounter('later')]}
    row = {'character_id': 'q', 'character_outline': plan}
    data = {'character_outline_updates': [row],
            'npc_autonomous_events': [{'id': 'one', 'title': '同名'}, {'id': 'two', 'title': '同名'}]}
    merged = merge_story_cards_substeps({}, old, data)
    assert [x['id'] for x in merged['npc_autonomous_events']] == ['one', 'two']
    assert merged['character_cards'][0]['character_outline']['encounters'] == story()['encounters'] + plan['encounters']
    assert old == before
    with pytest.raises(ValueError, match='unknown'):
        merge_story_cards_substeps({}, old, {'character_outline_updates': [{**row, 'character_id': 'unknown'}]})
    plan['encounters'][0]['thread'] = 'unknown'
    with pytest.raises(ValueError, match='thread'):
        merge_story_cards_substeps({}, old, data)


def test_late_encounter_and_its_world_condition_reach_2c_beyond_old_caps():
    cards = [{'id': str(i), 'name': '人' + str(i)} for i in range(17)]
    cards[-1]['character_outline'] = story()
    worlds = [{'title': '码头规则', 'rule': '规则' + str(i)} for i in range(12)]
    actual = compile_sub2c_briefing({}, worlds, cards)
    assert story()['story'] in actual and '规则11' in actual
