"""Creative planning and scoped 2D handoff, independent of genre and calling model."""
from copy import deepcopy

import pytest

from nw.substep_pipeline import (
    SUB1A_CONTRACT_PROMPT,
    SUB1B_OUTLINE_SYSTEM_PROMPT,
    apply_sub2d_book_outline_calibration,
    compile_sub2c_briefing,
    compile_sub2d_briefing,
    format_contract_for_sub1b,
    validate_sub2d_major_events,
)


def test_author_advantage_reaches_outline_without_clipping() -> None:
    ability = '带回的本领' * 110 + '，受伤后仍受行动能力限制。'
    assert ability in format_contract_for_sub1b({'golden_finger': ability})
    assert '具体事件留给大纲' in SUB1A_CONTRACT_PROMPT
    assert '支线分类白名单' not in SUB1B_OUTLINE_SYSTEM_PROMPT


def test_cards_and_subplots_reach_relationship_step() -> None:
    outline = {'sub_arcs': [{'id': 'A', 'title': '试训', 'root_and_cast': '武馆想争取护卫生意', 'mainline_handoff': '有试训机会'}]}
    b = compile_sub2c_briefing({'book_outline': outline}, [{'title': '夜场', 'cost': '两小时十八元'}], [])
    assert '武馆想争取护卫生意' in b and '有试训机会' in b and '两小时十八元' in b


def test_no_conflict_preserves_everything() -> None:
    book = {'title': '试题', 'text': '先前定稿'}
    response = {'calibration_notes': '沿用原稿'}
    validate_sub2d_major_events(response, book_body=book)
    assert apply_sub2d_book_outline_calibration(book, response) == book
    with pytest.raises(ValueError):
        validate_sub2d_major_events({'text': '新写的全书'}, book_body=book)


def test_local_fix_does_not_reject_other_arcs_for_absent_first_volume_cast() -> None:
    book = {'sub_arcs': [
        {'id': 'S1', 'title': '外港长约', 'root_and_cast': '外港航会', 'mainline_handoff': '取得通行证'},
        {'id': 'S2', 'title': '改线', 'root_and_cast': '张云', 'mainline_handoff': '缩短夜路'},
    ]}
    change = {'calibration_notes': '改为当班人复核', 'sub_arcs': [{'id': 'S2', 'root_and_cast': '张云和工友'}]}
    validate_sub2d_major_events(change, known_entities={'张云'}, book_body=book)
    assert apply_sub2d_book_outline_calibration(book, change)['sub_arcs'][0] == book['sub_arcs'][0]
    change['sub_arcs'][0]['root_and_cast'] = '未登记的陌生人'
    with pytest.raises(ValueError, match='改线'):
        validate_sub2d_major_events(change, known_entities={'张云'}, book_body=book)


def test_correct_one_volume_event_and_subplot_without_losing_others() -> None:
    book = {
        'volume_roadmap': [{'volume_index': i, 'title': f'卷{i}', 'volume_master_event': {
            'arena_location': '旧馆', 'event_title': '换班', 'irreversible_world_outcome': '离校',
        }} for i in range(1, 14)],
        'book_major_events': [{'event_index': 'ME1'}, {'event_index': 'ME2', 'event_title': '会面'}],
        'sub_arcs': [{'id': 'S1', 'title': '试训'}, {'id': 'S2', 'title': '收徒'}],
    }
    original = deepcopy(book)
    result = apply_sub2d_book_outline_calibration(book, {
        'calibration_notes': '旧馆已经闭馆，须改地点',
        'volume_roadmap': [{'volume_index': '13', 'volume_master_event': {'arena_location': '新馆'}}],
        'book_major_events': [{'event_index': 'ME2', 'arena_location': '新馆'}],
        'sub_arcs': [{'id': 'S1', 'root_and_cast': '新馆试训'}],
    })
    assert original == book
    assert result['volume_roadmap'][:-1] == book['volume_roadmap'][:-1]
    assert result['volume_roadmap'][-1]['volume_master_event'] == {
        'arena_location': '新馆', 'event_title': '换班', 'irreversible_world_outcome': '离校',
    }
    assert result['sub_arcs'] == [{'id': 'S1', 'title': '试训', 'root_and_cast': '新馆试训'}, {'id': 'S2', 'title': '收徒'}]
    assert result['book_major_events'] == [{'event_index': 'ME1'}, {'event_index': 'ME2', 'event_title': '会面', 'arena_location': '新馆'}]
    assert '卷13' in compile_sub2d_briefing({'book_outline': book}, [], [])
    with pytest.raises(ValueError, match='唯一定位'):
        apply_sub2d_book_outline_calibration(book, {'volume_roadmap': [{'volume_index': 19, 'title': '凭空增加'}]})
