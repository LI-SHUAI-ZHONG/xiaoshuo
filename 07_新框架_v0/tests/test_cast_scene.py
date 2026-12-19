"""Event handoff from chapter planning to each writer request. No live provider."""
from dataclasses import asdict
import json

import pytest

from nw.cast_scene import bind_scene_events, chapter_actor, materialize_cast, scope_mainline
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import StoryProvider
from nw.substep_pipeline import (
    compile_sub4a_briefing, compile_sub4b_briefing, merge_chapter_card_substeps, select_relevant_cards_for_chapter,
)
from nw.workflow_v2 import _chapter_cast


def actor(cid: str, mode: str = '在场', **params: str) -> dict:
    return {'cast_id': cid, 'mode': mode, **params}


def event(key: str, *people: dict) -> dict:
    return {'event_id': key, 'title': '[FAKE] 作者端标题', 'participants': list(people)}


def card(cid: str, **body) -> dict:
    return {'card_id': cid, 'kind': 'character', 'body': {'name': '人物' + cid, 'visibility': 'public', **body}}


def scene(*rows: dict) -> dict:
    return {'title': '[FAKE] 复赛', 'goal': '[FAKE] 争取名额', 'pov': 'a',
            'characters': ['a', 'b'], 'chapter_script': list(rows)}


def messages(body: dict) -> tuple[str, str]:
    settings = [card('a', character_outline={'story': '远期结局'}), card('b', character_outline={'story': '远期结局'})]
    pkg = StoryProvider().build({'brief': None, 'holder': body['pov'], 'settings': settings, 'facts': []},
                                {'card_id': 'sc', 'body': body})
    packed = {'items': [asdict(it) for it in pkg.items]}
    return json.dumps(packed, ensure_ascii=False), compile_writer_briefing(packed)


def test_planners_receive_the_difference_between_presence_and_mention():
    meet = event('rematch', actor('a', action='坚持重赛'), actor('b', basis='带队参加复赛', departure='改判后先行离开'),
                 actor('c', '场外', action='私下申请替补'), actor('d', '提及', effect='旧赛记录'))
    detail = {'chapter_index': 5, 'cast_events': [meet], 'event_progression': '[FAKE] 重赛'}
    payload = {'current_detailed_chapter': detail, 'chapter_index': 5}
    for render in (compile_sub4a_briefing, compile_sub4b_briefing):
        result = render(payload)
        assert all(x in result for x in ('rematch', '带队参加复赛', '坚持重赛', '改判后先行离开', 'c〔场外〕', 'd〔提及〕'))


def test_short_book_can_plan_the_encounter_at_4a():
    c = {'id': 'a', 'name': '沈白', 'character_outline': {
        'story': '未定的远期一生', 'objective': '争到直送名额',
        'personal_events': [{'event_id': 'own_17', 'stage': '赛前', 'action': '给队员补报资格',
                             'effect': '未披露的处理决定'}],
        'encounters': [{'event_id': 'rematch', 'stage': '开篇', 'basis': '带队参加复赛', 'effect': '一年后的结果',
                        'personal_event_ids': ['own_17']}],
    }}
    projected = chapter_actor(c, scheduled=False)
    text = compile_sub4a_briefing({'character_cards': [projected], 'chapter_index': 1})
    assert '带队参加复赛' in text and '争到直送名额' in text and 'cast_events' in text
    assert 'own_17' in text and 'rematch' in text and '给队员补报资格' in text
    assert '未披露的处理决定' not in text
    assert '未定的远期一生' not in text and '一年后的结果' not in text
    assert '未定的远期一生' not in str(chapter_actor(c, scheduled=False))
    assert 'character_outline' not in chapter_actor(c, scheduled=True)


def test_personal_events_and_intersections_retain_storage_links_only():
    personal = {**event('P-a-8', actor('a', action='复查自己的成绩', effect='发现漏项')), 'kind': 'personal', 'owner_id': 'a'}
    away = {**event('P-b-4', actor('b', '场外', action='未公开的联名申请')), 'kind': 'personal', 'owner_id': 'b'}
    shared = {**event('X-92', actor('a', action='提出复核', personal_event_ids=['P-a-8']),
                       actor('b', action='出示证明', personal_event_ids=['P-b-4'])), 'kind': 'encounter'}
    director = {'characters': ['a', 'b'], 'pov': 'a', 'cast_events': [personal, away, shared]}
    short_4b = compile_sub4b_briefing({'substep_4a_director': director, 'chapter_index': 1})
    assert all(s in short_4b for s in ('个人事件 P-a-8', 'P-b-4', '交集 X-92', '出示证明', '个人前因'))
    body = scene({'cast_event_ids': ['P-a-8'], 'action_and_natural_turn': '[FAKE] P-a-8 核对成绩单'},
                 {'event_id': 'X-92', 'personal_event_ids': ['P-b-4'],
                  'action_and_natural_turn': '[FAKE] X-92 复核申请已提交，另有 X-17 型读卡机。'})
    groups = bind_scene_events(body, director['cast_events'], 'a')
    ready = materialize_cast(body, groups, 1, 1)
    assert [(e['event_id'], e['kind']) for e in ready['cast_events']] == [
        ('P-a-8', 'personal'), ('X-92', 'encounter')]
    assert ready['cast_events'][0]['owner_id'] == 'a'
    assert ready['cast_events'][1]['participants'][1]['personal_event_ids'] == ['P-b-4']
    raw, natural = messages(ready)
    for text in (raw, natural):
        assert all(s not in text for s in ('X-92', 'P-a-8', 'P-b-4', '未公开的联名申请'))
        assert all(s in text for s in ('复查自己的成绩', '提出复核', '出示证明', 'X-17 型读卡机'))
    assert '人物a　主动选择' in natural and '人物b　主动选择' in natural
    assert 'P-a-8' in str(ready) and 'X-92' in str(ready)


def test_single_volume_director_uses_confirmed_progress_and_script_only_gets_selected_goal():
    payload = {'chapter_index': 4, 'book_outline': {'single_volume': True, 'text': '大结局',
        'no_easy_exit': '复核截止在即', 'protagonist_events': [
            {'event_id': 'M-001', 'time_id': 'T-01', 'goal': '争取复核', 'encounter_ids': ['X-01'],
             'action': '改投新队', 'effect': '败诉'},
            {'event_id': 'M-002', 'time_id': 'T-02', 'goal': '保住替补资格', 'effect': '夺魁'},
            {'event_id': 'M-003', 'time_id': 'T-03', 'goal': '转任教练'}]},
        'volume_outline': {'reused_from_book': True, 'text': '大结局'},
        'character_cards': [{'id': 'b', 'name': '小乙', 'character_outline': {'encounters': [
            {'event_id': 'X-01', 'time_id': 'T-01', 'basis': '替队员作证'},
            {'event_id': 'X-03', 'time_id': 'T-03', 'basis': '私下谈判'}]}}]}
    for text in (compile_sub4a_briefing(payload), str(scope_mainline(payload, director=True))):
        assert all(k in text for k in ('M-001', 'T-01', 'X-01', '争取复核', '复核截止在即', '替队员作证'))
        assert not any(k in text for k in ('败诉', '大结局', '改投新队', '私下谈判', '保住替补资格'))
    payload['previous_chapters'] = [{'main_event_ids': ['M-001'], 'actual_summary': '复核材料已交'}]
    director = compile_sub4a_briefing(payload)
    assert '保住替补资格' in director and '争取复核' in director and '转任教练' not in director
    payload['substep_4a_director'] = {
        'main_event_ids': ['M-002'], 'time_id': 'T-02', 'cast_events': [event('M-002', actor('a'))]}
    for text in (compile_sub4b_briefing(payload), str(scope_mainline(payload, director=False))):
        assert '保住替补资格' in text and 'T-02' in text
        assert not any(k in text for k in ('争取复核', '夺魁', '转任教练', '私下谈判'))


def test_main_line_goals_do_not_replace_chapter_tasks_or_attach_to_unrelated_personal_events():
    payload = {'chapter_index': 7, 'book_outline': {'protagonist_events': [
        {'event_id': 'M-023', 'time_id': 'T-07', 'goal': '拿到复赛权', 'effect': '得到裁决'},
        {'event_id': 'M-025', 'time_id': 'T-07', 'goal': '追讨奖金'}]},
        'current_detailed_chapter': {'event_progression': '[FAKE] 收集证词', 'protagonist_active_task': '找裁判',
            'obstacle_and_info_gap': '裁判拒签', 'time_id': 'T-07', 'main_event_ids': ['M-023'],
            'cast_events': [event('X-08', actor('a'))]}}
    for render in (compile_sub4a_briefing, compile_sub4b_briefing):
        text = render(payload)
        assert all(k in text for k in ('M-023', 'T-07', '拿到复赛权', '找裁判', '裁判拒签'))
        assert '得到裁决' not in text and '追讨奖金' not in text
    payload['current_detailed_chapter'] = {'event_progression': '[FAKE] 教练另行请假', 'time_id': 'T-07',
        'main_event_ids': [], 'cast_events': [event('P-b-01', actor('b'))]}
    assert '拿到复赛权' not in compile_sub4a_briefing(payload)


def test_single_protagonist_and_linked_encounter_get_scene_specific_clocks_without_prose_ids():
    solo = {**event('M-001', actor('a', action='坚持申诉')), 'kind': 'protagonist', 'time_id': 'T-01'}
    meet = {**event('X-07', actor('a', action='提交证词'), actor('b', action='同意重审', personal_event_ids=['P-b-3'])),
            'kind': 'encounter', 'main_event_ids': ['M-002'], 'time_id': 'T-02'}
    planning = {'main_event_ids': ['M-001', 'M-002'], 'time_id': 'T-01', 'cast_events': [solo, meet]}
    body = scene({'cast_event_ids': ['M-001'], 'action_and_natural_turn': '[FAKE] M-001 T-01 补报申诉'},
                 {'cast_event_ids': ['X-07'], 'action_and_natural_turn': '[FAKE] M-002 T-02 X-07 P-b-3 核对证词'})
    merged = merge_chapter_card_substeps({**planning, 'pov': 'a'}, {**body, 'main_event_ids': ['M-099'], 'time_id': 'T-99'})
    assert merged['main_event_ids'] == planning['main_event_ids'] and merged['time_id'] == 'T-01'
    groups = bind_scene_events(body, planning['cast_events'], 'a')
    for i, visible in ((1, '坚持申诉'), (2, '同意重审')):
        ready = materialize_cast({**body, **planning}, groups, i, 2)
        assert ready['time_id'] == f'T-0{i}' and ready['main_event_ids'] == [f'M-00{i}']
        for text in messages(ready):
            assert visible in text
            assert not any(k in text for k in ('M-001', 'M-002', 'X-07', 'P-b-3', 'T-01', 'T-02'))


def test_corrected_scene_title_and_public_spine_cannot_reintroduce_registered_references():
    body = {**scene(), 'main_event_ids': ['M-08'], 'time_id': 'T-07'}
    project = {'brief': None, 'holder': 'a', 'settings': [], 'facts': [],
               'resolved_scene_title': 'M-08 复赛', 'story_spine': {'chapter_title': 'T-07 明日揭榜'}}
    pkg = StoryProvider().build(project, {'card_id': 'sc', 'body': body})
    sent = json.dumps([asdict(it) for it in pkg.items], ensure_ascii=False)
    assert '复赛' in sent and '明日揭榜' in sent
    assert 'M-08' not in sent and 'T-07' not in sent


def test_planned_cast_not_truncated_or_overridden_by_a_side_mention():
    group = [f'p{i}' for i in range(21)]
    cards = [card('a', character_tier='protagonist'), *(card(cid) for cid in group)]
    chosen = select_relevant_cards_for_chapter(cards, chapter_index=3, chapter_cast_ids=group)['character_cards']
    assert {c['id'] for c in chosen} == set(group)
    detail = {'cast_events': [event('final', *(actor(cid) for cid in group))], 'present_cast_ids': group,
              'event_progression': '[FAKE] 选拔赛'}
    for render in (compile_sub4a_briefing, compile_sub4b_briefing):
        text = render({'chapter_index': 3, 'current_detailed_chapter': detail, 'character_cards': chosen})
        assert '人物p20' in text


@pytest.mark.parametrize('participants', [['a'], ['a', 'b', 'c'], ['a', 'b', 'unknown']])
def test_only_onstage_participants_enter_the_chapter(participants):
    plan = {'cast_events': [event('test', actor('a'), actor('b'), actor('c', '场外'))]}
    with pytest.raises(ValueError):
        _chapter_cast({'characters': participants, 'pov': 'a'}, [card(k) for k in 'abc'], 2, plan=plan)


@pytest.mark.parametrize('status', ['dead', 'retired', 'unintroduced'])
def test_explicit_name_cannot_revive_or_advance_a_character(status):
    cards = [card('a'), card('b', lifecycle_status=status, first_appear_chapter=6)]
    routed = select_relevant_cards_for_chapter(cards, chapter_index=5, chapter_cast_ids=['a', 'b'])
    assert [c['id'] for c in routed['character_cards']] == ['a']
    with pytest.raises(ValueError):
        _chapter_cast(scene(), cards, 5)


def test_writer_gets_the_decision_without_the_private_plan_or_other_actors_knowledge():
    meet = event('rematch', actor('a', action='坚持重赛', knowledge='已见判分表'),
                 actor('b', basis='带队参加复赛', action='放弃申诉', knowledge='暗中知晓赞助人', departure='复核后离开',
                       destination='会见赞助人', return_if='两年后的约定'),
                 actor('c', '场外', action='私下申请替补'), actor('d', '提及', effect='旧赛记录'))
    body = scene({'action_and_natural_turn': '[FAKE] 核对名单', 'cast_events': [meet]})
    groups = bind_scene_events(body, [meet], 'a')
    ready = materialize_cast(body, groups, 1, 1)
    for text in messages(ready):
        assert all(s in text for s in ('坚持重赛', '已见判分表', '带队参加复赛', '放弃申诉', '复核后离开'))
        assert all(s not in text for s in ('暗中知晓赞助人', '会见赞助人', '两年后的约定', '私下申请替补',
                                           '旧赛记录', '作者端标题', '远期结局'))
    assert meet['participants'][1]['destination'] == '会见赞助人'


def test_split_writer_receives_only_its_scene_and_the_current_witnesses():
    events = [event('match', actor('a'), actor('b', action='当场让赛')),
              event('decision', actor('a', action='重新报名'))]
    body = scene({'cast_event_ids': ['match'], 'action_and_natural_turn': '[FAKE] 比赛中止'},
                 {'cast_event_ids': ['decision'], 'action_and_natural_turn': '[FAKE] 赛后决定'})
    body.update(scene_splits=['赛场', '赛后'], chapter_synopsis='赛后决定', chapter_hook='赛后决定')
    groups = bind_scene_events(body, events, 'a')
    early = materialize_cast({**body, 'goal': '赛场'}, groups, 1, 2)
    late = materialize_cast({**body, 'goal': '赛后'}, groups, 2, 2)
    assert early['characters'] == ['a', 'b'] and late['characters'] == ['a']
    for text in messages(early):
        assert '当场让赛' in text and '重新报名' not in text and '赛后决定' not in text
    for text in messages(late):
        assert '重新报名' in text and '当场让赛' not in text


def test_continuous_encounter_does_not_repeat_the_entry_or_reveal_the_end_early():
    events = [event('match', actor('a', entry='替班参赛', action='决定加赛', effect='获得名额'))]
    body = scene({'action_and_natural_turn': '[FAKE] 资格复核'}, {'action_and_natural_turn': '[FAKE] 主动争取'})
    groups = bind_scene_events(body, events, 'a')
    early = materialize_cast(body, groups, 1, 2)
    late = materialize_cast(body, groups, 2, 2)
    assert '获得名额' not in str(early) and '替班参赛' in str(early)
    assert '获得名额' in str(late) and '替班参赛' not in str(late)


def test_split_cannot_move_an_absent_person_into_a_scene():
    events = [event('match', actor('a'), actor('b')), event('decision', actor('a'))]
    with pytest.raises(ValueError, match='present_cast_ids'):
        bind_scene_events(scene({'cast_event_ids': ['match']},
                                {'cast_event_ids': ['decision'], 'present_cast_ids': ['a', 'b']}), events, 'a')


def test_authorized_secondary_witness_has_a_separate_scene_and_knowledge():
    events = [event('match', actor('a', knowledge='请赛举证')), event('decision', actor('b', knowledge='内部审结'))]
    body = scene({'cast_event_ids': ['match'], 'action_and_natural_turn': '[FAKE] 赛场'},
                 {'cast_event_ids': ['decision'], 'scene_pov': 'b', 'action_and_natural_turn': '[FAKE] 会后'})
    with pytest.raises(ValueError, match='授权'):
        bind_scene_events({**body, 'secondary_pov_beats': [{'pov': 'c'}]}, events, 'a')
    body['secondary_pov_beats'] = [{'pov': 'b', 'beat': '离席后'}]
    groups = bind_scene_events(body, events, 'a')
    first = materialize_cast(body, groups, 1, 2)
    second = materialize_cast(body, groups, 2, 2)
    assert first['pov'] == 'a' and second['pov'] == 'b'
    assert '请赛举证' in str(first) and '内部审结' not in str(first)
    assert '请赛举证' not in str(second) and '内部审结' in str(second)


def test_recorded_workflow_keeps_the_authors_offstage_plan_out_of_the_prose_request(tmp_path):
    from copy import deepcopy
    from six_step_fixture import CHAPTER, STORY_CARDS, VOLUME, DesktopBook, RecordingModel, book_replies, chapter_replies

    people = deepcopy(STORY_CARDS)
    people['character_cards'].append({'id': 'gao', 'name': '老高', 'text': '[FAKE] 在外地驻勤。'})
    meet = event('dock_exchange_072', actor('ren', action='主动追问货号', basis='当班值守'),
                 actor('qiao', action='交回账簿', basis='受船户委托', knowledge='只有老乔知道的暗号'),
                 actor('gao', '场外', action='秘密设法补票'))
    clock = {'main_event_ids': ['M-001'], 'time_id': 'T-01'}
    vol = {**VOLUME, 'detailed_chapters': [{'chapter_index': 1, 'event_progression': '[FAKE] 小任核对账簿。',
                                           **clock, 'cast_events': [{**meet, **clock}]}]}
    ch = {**CHAPTER, 'chapter_script': [{'action_and_natural_turn': '[FAKE] 老乔交回账簿。', 'cast_event_ids': ['dock_exchange_072']}]}
    model = RecordingModel(book_replies(cards=people, volume=vol, chapter=ch) + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start()
    cards = book.cards()
    chapter = next(c for c in cards.values() if c['kind'] == 'chapter')
    scene_card = next(c for c in cards.values() if c['kind'] == 'scene')
    assert '秘密设法补票' in str(chapter['body']['cast_events'])
    assert '秘密设法补票' not in str(scene_card['body']['cast_events'])
    assert 'dock_exchange_072' in str(scene_card['body']['cast_events'])
    for body in (chapter['body'], scene_card['body']):
        assert all(body[k] == body['cast_events'][0][k] == v for k, v in clock.items())
    sent = json.dumps(model.calls[5], ensure_ascii=False)
    assert all(k not in sent for k in ('dock_exchange_072', 'M-001', 'T-01'))
    assert '主动追问货号' in sent and '受船户委托' in sent
    assert '秘密设法补票' not in sent and '只有老乔知道的暗号' not in sent


def test_single_volume_4a_binds_a_book_intersection_before_the_script_and_prose(tmp_path, monkeypatch):
    from six_step_fixture import BOOK_OUTLINE, CHAPTER, DIRECTION, STORY_CARDS, DesktopBook, RecordingModel, chapter_replies

    outline = {**BOOK_OUTLINE, 'single_volume': True, 'text': '[FAKE] 结局才重开货运', 'protagonist_events': [
        {'event_id': 'M-001', 'time_id': 'T-01', 'stage': '开篇', 'goal': '核对货号', 'action': '拆封',
         'effect': '暗格里藏着真账', 'encounter_ids': ['X-01']},
        {'event_id': 'M-002', 'time_id': 'T-02', 'stage': '月底', 'goal': '追回薪金', 'action': '报官',
         'effect': '账目全清', 'encounter_ids': []}]}
    exchange = event('X-01', actor('ren', action='追问货号', basis='值夜班'),
                     actor('qiao', action='交回账簿', basis='代表船户'))
    director = {**CHAPTER, 'cast_events': [exchange]}
    script = {'chapter_script': [{'cast_event_ids': ['X-01'], 'action_and_natural_turn': '[FAKE] 老乔交回账簿。'}]}
    model = RecordingModel([DIRECTION, outline, STORY_CARDS, director, script, *chapter_replies()])
    # Exercise the real 4A and 4B calls, preserving the fixture's single-call replies for other steps.
    monkeypatch.setattr('nw.substep_pipeline.should_use_substeps', lambda *_a, **_k: len(model.calls) == 3)
    book = DesktopBook(tmp_path, model)
    book.start()
    saved = [c['body'] for c in book.cards().values() if c['kind'] in ('chapter', 'scene')]
    assert len(saved) == 2
    for body in saved:
        assert body['main_event_ids'] == body['cast_events'][0]['main_event_ids'] == ['M-001']
        assert body['time_id'] == body['cast_events'][0]['time_id'] == 'T-01'
    for call in model.calls[3:5]:
        sent = json.dumps(call, ensure_ascii=False)
        assert all(k in sent for k in ('M-001', 'T-01', 'X-01', '核对货号'))
        assert not any(k in sent for k in ('暗格里藏着真账', '追回薪金', '结局才重开货运'))
    sent = json.dumps(model.calls[5], ensure_ascii=False)
    assert '追问货号' in sent and '交回账簿' in sent
    assert not any(k in sent for k in ('M-001', 'T-01', 'X-01', '暗格里藏着真账', '追回薪金', '结局才重开货运'))
