"""Offline 3A–3C handoffs. No library, provider or generated chapter is needed."""
from copy import deepcopy

from nw import substep_pipeline as plan
from nw.cast_events import validate_chapter_events
from nw.chapter_planning import recent_chapter_history
from nw.volume_editing import VOLUME_EDITOR_PROMPT


def test_volume_to_first_batch_keeps_prior_result_and_selected_world_stakes():
    packet = {
        'start_chapter': 9, 'end_chapter': 16,
        'previous_volume_summary': '前卷定稿实况\n第8章 她已把队伍交给陈老师。',
        'step_materials': [{'key': '取舍', 'use_for': '保留人物原有选择'}],
        'world_cards': [{'id': 'school', 'title': '校际赛', 'rule': '各校可派一队。',
                         'current_state': '队员还剩三人。', 'factions_and_hierarchy': '陈老师主张留下替补。',
                         'professions_and_classes': '领队须持教师证。'}],
    }
    story = {'volume_stages': [
        {'chapter_range': '9-16', 'protagonist_journey': '她回校看替补练习。',
         'world_refs': [{'world_card': 'school', 'field': 'professions_and_classes'}]},
        {'chapter_range': '17-21', 'title': '决赛', 'protagonist_journey': '未来才揭晓的胜法。'},
    ]}
    a = plan.compile_sub3a_briefing(packet)
    b = plan.compile_sub3b_briefing(packet, story)
    for msg in (a, b):
        assert '她已把队伍交给陈老师' in msg
        assert '队员还剩三人' in msg and '陈老师主张留下替补' in msg
    assert '领队须持教师证' in b and '第17至21章' in b and '未来才揭晓的胜法' not in b
    assert '卷末不可逆新局与下卷隐患' not in plan.SUB3A_VOLUME_STORY_PROMPT
    assert '享受成果' in VOLUME_EDITOR_PROMPT


def test_solo_experience_can_end_a_chapter_without_a_hook_or_encounter():
    packet = {'detailed_chapters': [{
        'chapter_index': 98, 'event_progression': '独练到深夜，他试出了落脚的轻重。',
        'protagonist_solo_space': '他终于喜欢上了这里的日子。',
        'cast_events': [{'event_id': 'P-chuan-02', 'owner_id': 'chuan', 'kind': 'personal',
                         'participants': [{'cast_id': 'chuan', 'mode': '在场', 'action': '独练'}]}],
    }]}
    cards = [{'card_id': 'chuan', 'kind': 'character', 'body': {'character_tier': 'protagonist'}}]
    for rolling in (False, True):
        batch = deepcopy(packet)
        if rolling:
            plan.validate_sub3c_rolling_chapters(batch, start_chapter=98, end_chapter=98)
        else:
            plan.validate_sub3b_volume_pacing(batch)
        validate_chapter_events(batch, {}, cards, rolling=rolling)
        assert plan.check_volume_chapters_substance(batch['detailed_chapters']) == []
        row = batch['detailed_chapters'][0]
        assert row['present_cast_ids'] == ['chuan'] and not row.get('chapter_hook')
        assert row['cast_events'][0]['event_id'] == 'P-chuan-02'


def test_volume_prioritises_this_stage_over_early_cards_in_a_long_book():
    packet = {
        'volume_index': 6,
        'book_outline': {'volume_roadmap': [
            {'volume_index': 6, 'title': '试训', 'core_conflict': '校际赛改了报名资格。'},
            {'volume_index': 7, 'title': '奖学金'},
        ]},
        'world_cards': [
            *[{'title': f'旅舍{i}', 'rule': '门禁'} for i in range(14)],
            {'title': '校际赛', 'current_state': '还有一支队伍没有领队。'},
            {'title': '奖学金', 'current_state': '下一卷才会发放的奖励。'},
        ],
    }
    text = plan.compile_sub3a_briefing(packet)
    assert '还有一支队伍没有领队' in text
    assert '下一卷才会发放的奖励' not in text


def test_rolling_uses_real_order_retains_final_decision_and_distinguishes_unwritten_thoughts():
    cards = [
        {'body': {'updated_at_chapter': 97, 'actual_summary': '上场。' * 80 + '她拒绝了进修合同。',
                  'consequence': '作废的签约计划'}},
        {'body': {'updated_at_chapter': 96, 'consequence': '练习结束'}},
        {'body': {'updated_at_chapter': 101, 'actual_summary': '未来不能算既成事实'}},
    ]
    recent = recent_chapter_history(cards, before=98)
    assert '章卡预期' in recent[0] and '她拒绝了进修合同' in recent[-1]
    assert '作废的签约计划' not in str(recent) and '未来不能算' not in str(recent)
    story = plan.merge_volume_outline_substeps({}, {'detailed_chapters': [
        {'chapter_index': 98, 'event_progression': '他重试那一步。', 'chapter_gain_or_shift': '他重试那一步。',
         'protagonist_solo_space': '旧事。' * 160 + '他决定留校。',
         'character_dynamics': '愿意向学生请教。', 'offscreen_clock_tick': '对方独自在筹款。'},
    ]})
    packet = {'start_chapter': 99, 'end_chapter': 100, 'recent_chapter_summaries': recent,
              'remaining_planned_chapters': story['detailed_chapters'],
              'next_planned_chapter': {'chapter_index': 101, 'event_progression': '她已答应带学生来。'},
              'pacing_table': [{'chapter_range': '97-99', 'beat_role': '旧友重逢'},
                               {'chapter_range': '112-118', 'beat_role': '更远的节奏'}]}
    original = deepcopy(packet)
    text = plan.compile_sub3c_rolling_briefing(packet)
    assert packet == original and text.count('他重试那一步。') == 1
    actual, planned = text.split('已排好、尚未写成')
    assert '她拒绝了进修合同' in actual and '他决定留校' not in actual
    assert '他决定留校' in planned and '愿意向学生请教' in planned
    assert '场外动向，主角未亲历：对方独自在筹款' in planned
    assert '第101章' in planned and '她已答应带学生来' in planned
    assert '旧友重逢' in text and '更远的节奏' not in text


def test_pacing_ranges_apply_to_detailed_chapters_with_explicit_choices_first():
    packet = {'detailed_chapters': [
        {'chapter_index': 3, 'event_progression': '独练。'},
        {'chapter_index': 4, 'event_progression': '再战。', 'tension_level': '重'},
        {'chapter_index': 5, 'event_progression': '决赛。'},
    ], 'pacing_table': [
        {'chapter_index': 4, 'beat_role': '重逢'},
        {'chapter_range': '第3至4章', 'beat_role': '沉淀', 'tension_level': '轻'},
    ]}
    a, b, c = plan.normalize_volume_outline(packet)['detailed_chapters']
    assert (a['beat_role'], a['tension_level']) == ('沉淀', '轻')
    assert (b['beat_role'], b['tension_level']) == ('重逢', '重')
    assert not c.get('beat_role')
    rolling = [{'chapter_index': 4}]
    plan.apply_chapter_rhythm(rolling, packet['pacing_table'])
    assert rolling[0]['beat_role'] == '重逢' and rolling[0]['tension_level'] == '轻'
