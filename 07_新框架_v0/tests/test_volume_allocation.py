"""Offline checks for 3A → optional 3U → 3B/3C chapter assignment."""
import pytest

from nw.substep_pipeline import (
    compile_sub3b_briefing, compile_sub3c_rolling_briefing, compile_sub3u_unit_briefing,
    merge_volume_outline_substeps, normalize_unit_blueprint, validate_sub3u_unit_craft,
    check_volume_chapters_substance, validate_sub3a_volume_story,
)
from nw.volume_allocation import merge_allocations, unassigned_chapters, volume_last_chapter


def test_complete_batch_needs_no_unit() -> None:
    vol = {'chapter_slots': [{'chapter_index': n, 'plot_mission': f'安排{n}'} for n in range(1, 11)]}
    for lo in (1, 6):
        assert not unassigned_chapters(vol, lo, lo + 4)
    first = compile_sub3b_briefing({'start_chapter': 1, 'end_chapter': 5}, vol)
    second = compile_sub3c_rolling_briefing({**vol, 'start_chapter': 6, 'end_chapter': 10})
    assert '安排5' in first and '安排6' not in first
    assert '安排6' in second and '安排5' not in second
    assert '3U 单元局' not in first + second


def test_partial_volume_gets_only_missing_assignments() -> None:
    vol = {'chapter_slots': [
        {'chapter_index': 3, 'plot_mission': '甲独练'},
        {'chapter_index': 4, 'present_cast_ids': ['guest']},
        {'chapter_index': 5, 'plot_mission': '交货'},
    ]}
    missing = unassigned_chapters(vol, 3, 4)
    assert missing == [4]
    payload = {'start_chapter': 3, 'end_chapter': 4}
    guide = compile_sub3u_unit_briefing(payload, vol)
    assert '甲独练' in guide and '需要补充的章号：4' in guide and '交货' not in guide
    extra = {'chapter_slots': [{'chapter_index': 4, 'plot_mission': '按约复验', 'sub_arc_ids': ['A2']}]}
    validate_sub3u_unit_craft(extra, missing=missing)
    bp = normalize_unit_blueprint(extra, start_chapter=3, end_chapter=4)
    saved = merge_volume_outline_substeps(vol, {}, unit_blueprint=bp)
    assert saved['chapter_slots'][1]['present_cast_ids'] == ['guest']
    assert saved['chapter_slots'][2]['plot_mission'] == '交货'
    payload['current_unit_blueprint'] = bp
    for text in (compile_sub3b_briefing(payload, vol), compile_sub3c_rolling_briefing({**payload, **vol})):
        assert text.count('按约复验') == 1 and '甲独练' in text and 'A2' in text
    assert merge_allocations(saved['chapter_slots'], extra['chapter_slots']) == saved['chapter_slots']


@pytest.mark.parametrize('rows', [[], [{'chapter_index': 4}], [{'chapter_index': 3, 'plot_mission': '改写别章'}]])
def test_reject_unallocated_slots(rows: list) -> None:
    with pytest.raises(ValueError):
        validate_sub3u_unit_craft({'chapter_slots': rows}, missing=[4])


def test_one_event_can_span_batches_and_end_on_a_short_batch() -> None:
    vol = {'volume_stages': [
        {'title': n, 'chapter_range': interval, 'protagonist_journey': '延续前一阶段的探索',
         'propulsion_mode': '主角已知与自主谋划'}
        for n, interval in (('一', '41-43'), ('二', '44-47'))
    ]}
    validate_sub3a_volume_story(vol)
    assert volume_last_chapter(vol, {}, 2) == 47
    assert volume_last_chapter({'chapter_slots': [{'chapter_index': 3}]}, {}, 1) is None
    chapters = [{'chapter_index': i, 'event_progression': f'第{i}次改变练法',
                 'chapter_gain_or_shift': f'学会第{i}式', 'tension_level': '轻章',
                 'propulsion_mode': '主角已知与自主谋划'} for i in range(1, 6)]
    assert not check_volume_chapters_substance(chapters)
