"""[FAKE] A continuing thread can disappear from view and return in a later window."""
from copy import deepcopy

from nw.story_threads import for_window, inherit_arcs, normalize_sub_arcs
from nw.substep_pipeline import (
    compile_sub3b_briefing, compile_sub3c_rolling_briefing, merge_volume_outline_substeps,
)
from test_cast_events import fixture


def test_entire_back_catalog_survives_an_id_only_reply_and_sparse_volume():
    old = {'name': '退会', 'id': 'S-1', 'trigger_and_person': '会首要退股',
           'protagonist_benefit': '房租可能降下来', 'foreshadow_and_conflict': '股东拒收',
           'main_line_return': '退股成功', 'drift_check': '不离开商会', 'status': '待议',
           'kind': '同行', 'volume_indices': [1, 3], 'event_ids': ['P-a-1'], 'thread_ids': ['guild']}
    book = {'sub_arcs': [old, '未指定卷次', {'id': 'later', 'title': '明年', 'volume_index': 2}]}
    unrelated = inherit_arcs(book, {}, 2)
    assert [row['id'] for row in unrelated['sub_arcs']] == ['later']
    planned = inherit_arcs(book, {'sub_arcs': [{'id': 'S-1', 'progression': '商会请他延期'}]}, 1)
    saved = planned['sub_arcs'][0]
    assert {**old, 'title': '退会', 'progression': '商会请他延期'} == {**saved, 'name': '退会'}
    assert inherit_arcs(book, planned, 1) == planned
    assert inherit_arcs(book, {}, 3)['sub_arcs'][0]['id'] == 'S-1'
    assert inherit_arcs({'sub_arcs': ['一场意外']}, {}, 1) == {}
    assert inherit_arcs({}, {'title': '独练'}, 1) == {'title': '独练'}


def test_legacy_strings_and_aliases_do_not_steal_an_existing_id():
    old = normalize_sub_arcs(['一', {'title': '二', 'id': 'sub_arc_1'},
                              {'arc_title': '三', 'type': '成长', 'trigger': '背井离乡', 'payoff': '独立'}])
    assert len({row['id'] for row in old}) == 3
    assert old[-1]['kind'] == '成长' and old[-1]['main_line_return'] == '独立'
    assert normalize_sub_arcs(old) == old


def test_seventh_arc_comes_through_only_when_scheduled_and_keeps_event_links():
    _, volume, batch = fixture()
    book = {'sub_arcs': [{'title': f'收股{n}', 'id': f'S-{n}', 'volume_indices': [1],
                          'chapter_range': '1-3' if n < 8 else '9至11'} for n in range(1, 9)]}
    book['sub_arcs'][6].update(event_ids=['X-07'], thread_ids=['guild'])
    stage = inherit_arcs(book, volume, 1)
    opening = compile_sub3b_briefing({'volume_index': 1, 'start_chapter': 1}, stage)
    assert all(x in opening for x in ('收股7', 'S-7', 'X-07', 'guild'))
    assert '收股8' not in opening
    batch['detailed_chapters'][0]['sub_arc_ids'] = ['S-7', 'S-7']
    snapshot = deepcopy(batch)
    merged = merge_volume_outline_substeps(stage, batch)
    assert merged['detailed_chapters'][0]['sub_arc_ids'] == ['S-7']
    assert 'sub_arc_ids' not in merged['detailed_chapters'][1]
    assert snapshot == batch
    later = compile_sub3c_rolling_briefing({'start_chapter': 9, 'end_chapter': 11,
                                            'sub_arcs': merged['sub_arcs']})
    assert '收股8' in later and '收股7' not in later
    assert for_window(merged['sub_arcs'], volume='1', start='4', end='8') == []


def test_director_sees_todays_installment_without_an_unrelated_clock_or_future_scheme():
    from nw.director_handoff import chapter_promise_scope
    from nw.substep_pipeline import compile_sub4a_briefing, compile_sub4b_briefing

    detail = {'chapter_index': 2, 'event_progression': '小任独自写下申诉。', 'offscreen_clock_tick': '船厂还没复工。'}
    packet = {'chapter_index': 2, 'current_detailed_chapter': detail, 'world_cards': [
        {'id': 'world_independent_subplots', 'text': '远在北方的同学在筹备婚礼'},
        {'id': 'world_villain_schemes', 'text': '会长最终私吞船契', 'limits': '须两人共同签字'},
        {'id': 'ship', 'rule': '登记要看印章'}]}
    for view in (str(chapter_promise_scope(packet)), compile_sub4a_briefing(packet), compile_sub4b_briefing(packet)):
        assert '船厂还没复工' in view and '私吞船契' not in view and '筹备婚礼' not in view
    assert len(packet['world_cards']) == 3
    assert len(chapter_promise_scope({'world_cards': packet['world_cards']})['world_cards']) == 3
    detail['world_refs'] = [{'world_card': 'world_villain_schemes', 'field': 'limits'}]
    projected = str(chapter_promise_scope(packet))
    assert '须两人共同签字' in projected and '私吞船契' not in projected and '登记要看印章' in projected
