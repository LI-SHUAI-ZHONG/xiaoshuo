"""[FAKE] In-memory chapter planning. No production library or remote model."""
from copy import deepcopy

import pytest

from nw import substep_pipeline as sub


def sources() -> dict:
    return {
        'book_outline': {
            'core_selling_point': '以舞台机关破密室案',
            'story_drive_mode': '保住无人肯接的戏台',
            'protagonist_want': '让台下病人平安离场',
            'conflict': '老板要封死地道',
            'golden_finger': '隔板听声',
            'golden_finger_tree': {'hard_limits_and_risks': '钟声会掩去脚步', 'late_unlock': '结尾才学会识别谎言'},
        },
        'previous_volume_summary': '上卷定稿中师徒分道扬镳',
        'volume_stages': [
            {'title': '开台', 'chapter_range': '1-3', 'protagonist_journey': '徒弟抢在开台前自请顶班。',
             'consequence_ripples': '失去作证机会', 'caused_by_prev': '证人不肯出面',
             'event_conditions': '开台后地下通道封闭',
             'world_refs': [{'world_card': 'locks', 'field': 'permissions'}]},
            {'chapter_range': '15-20', 'protagonist_journey': '密门之后才发现的事',
             'world_refs': [{'world_card': 'future', 'field': 'cost'}]},
        ],
        'world_cards': [
            {'id': 'future', 'name': '将来才用的门', 'cost': '触碰机关会失去记忆'},
            *[{'id': f'other{i}', 'title': f'无关地段{i}', 'rule': '无关规则'} for i in range(6)],
            {'id': 'locks', 'title': '老戏台', 'rule': '入场者只领一枚木牌', 'permissions': '台主才能开地门',
             'resources': '幕布下暗藏的银子'},
        ],
        'start_chapter': 1, 'end_chapter': 3,
        'combo_playbook_guidance': '戏班经营和密室推理彼此影响',
        'genre_kb_guidance': '嫌疑人要有自己的来意',
        'step_materials': [{'key': '抉择', 'use_for': '决定登台的人选'}],
        'candidate_detailed_chapters': [{'chapter_index': 2, 'event_progression': '上一稿等待修订'}],
        'volume_upgrade_issues': ['第二章重复上一章的抉择'],
    }


def test_author_decisions_previous_volume_and_world_sources_reach_each_batch(monkeypatch):
    import nw.operational_cards as cards

    def unexpected(*args, **kwargs):
        pytest.fail('重复调用操作卡')

    monkeypatch.setattr(cards, 'render_operational_cards_block', unexpected)
    src = sources()
    original = deepcopy(src)
    volume = sub.compile_sub3a_briefing(src)
    assert '师徒分道扬镳' in volume and '以舞台机关破密室案' in volume
    assert '台主才能开地门' not in volume and 'permissions' in volume
    assert '幕布下暗藏的银子' not in volume
    story = sub.normalize_volume_outline({'volume_stages': src['volume_stages']})
    assert story['volume_stages'][0]['cost_and_shift'] == story['volume_arcs'][0]['harvest_and_shift'] == '失去作证机会'
    for text in [sub.compile_sub3b_briefing(src, story), sub.compile_sub3c_rolling_briefing(src)]:
        for needed in ('证人不肯出面', '失去作证机会', '开台后地下通道封闭', '台主才能开地门', '以舞台机关破密室案',
                       '保住无人肯接的戏台', '让台下病人平安离场', '老板要封死地道', '隔板听声', '钟声会掩去脚步',
                       '戏班经营和密室推理彼此影响', '嫌疑人要有自己的来意', '决定登台的人选',
                       '上一稿等待修订', '第二章重复上一章的抉择'):
            assert text.count(needed) == 1, needed
        for other in ('幕布下暗藏的银子', '触碰机关会失去记忆', '密门之后才发现的事', '结尾才学会识别谎言'):
            assert other not in text
    assert src == original


def test_rolling_and_first_batch_convert_old_rows_without_losing_event_or_siblings():
    src = sources()
    stage = src['volume_stages'][0]
    row = {
        'chapter_number': 9, 'core_event': ['徒弟强行开门。', '师父让他交还钥匙。'],
        'protagonist_drive': '抢在开场前救人', 'location': '地门、前台', 'gain': '救出病人', 'hook': '师父抓他报官',
        'event_conditions': stage['event_conditions'], 'world_refs': stage['world_refs'],
        'main_event_ids': ['M-2'], 'time_id': 'T-2',
    }
    packet = {'chapters': [row], 'pacing_table_additions': [{'chapter_index': 9, 'tension_level': '中'}],
              'new_secret_locks': [{'secret': '尚未揭晓'}], 'new_l2_cast': [{'id': 'doctor'}]}
    first, rolling = deepcopy(packet), deepcopy(packet)
    sub.validate_sub3b_volume_pacing(first)
    sub.validate_sub3c_rolling_chapters(rolling, start_chapter=9, end_chapter=9)
    assert first['detailed_chapters'] == rolling['detailed_chapters']
    assert not first.get('pacing_table')
    assert not sub.merge_volume_outline_substeps({}, first).get('pacing_table')
    assert rolling['new_l2_cast'] == packet['new_l2_cast']
    assert rolling['new_secret_locks'] == packet['new_secret_locks']
    assert rolling['pacing_table_additions'] == packet['pacing_table_additions']
    detail = sub.normalize_volume_outline(rolling)['detailed_chapters'][0]
    assert detail['event_progression'] == '徒弟强行开门。\n\n师父让他交还钥匙。'
    assert detail['chapter_hook'] == '师父抓他报官' and detail['locations'] == ['地门', '前台']
    assert detail['time_id'] == 'T-2' and detail['main_event_ids'] == ['M-2']
    assert detail['tension_level'] == '中'
    for compiler in [sub.compile_sub4a_briefing, sub.compile_sub4b_briefing]:
        brief = compiler({**src, 'chapter_index': 9, 'current_detailed_chapter': detail})
        for needed in ('抢在开场前救人', '开台后地下通道封闭', '救出病人', '台主才能开地门'):
            assert needed in brief
        assert '幕布下暗藏的银子' not in brief
    with pytest.raises(ValueError, match='覆盖'):
        sub.validate_sub3c_rolling_chapters(rolling, start_chapter=8, end_chapter=9)


def test_outline_quality_checks_do_not_count_words_or_set_a_schedule_for_climaxes():
    events = ['病人拒绝下台。', '台主带头罢演。', '徒弟取出卖身契，替病人赎身。', '病人撕了契书，决定自首。']
    chapters = [
        {'chapter_index': i, 'event_progression': event, 'chapter_gain_or_shift': '人选仍未定', 'tension_level': '高',
         'main_event_ids': ['M-1']}
        for i, event in enumerate(events, 1)
    ]
    assert sub.check_volume_chapters_substance(chapters) == []
    chapters[-1]['event_progression'] = events[0]
    assert any('第4章' in text and '第1章' in text for text in sub.check_volume_chapters_substance(chapters))
    assert sub.check_volume_chapters_substance([{'title': '代价', 'event_progression': '代价'}])


def test_a_ledger_does_not_turn_into_a_volume_or_chapter_plan():
    with pytest.raises(ValueError, match='卷故事'):
        sub.validate_sub3a_volume_story({'volume_l2_cast': [{'name': '病人'}]})
    with pytest.raises(ValueError, match='逐章经过'):
        sub.validate_sub3b_volume_pacing({'secret_unlock_ledger': [{'secret': '钟声是信号'}]})
    packet = {'secret_unlock_ledger': [{'secret': '钟声是信号'}],
              'detailed_chapters': [{'chapter_index': 2, 'event_progression': '台主决定放弃演出。'}]}
    sub.validate_sub3b_volume_pacing(packet)
    assert 'pacing_table' not in packet and 'chapter_roadmap' not in packet
    merged = sub.merge_volume_outline_substeps({}, packet)
    assert '台主决定放弃演出' in merged['chapter_roadmap'][0]
    assert '钟声是信号' not in merged['chapter_roadmap'][0]


@pytest.mark.parametrize('scene', [
    {'state_delta': '病人获救'}, {'scene_header': '地下', 'result_delta': '台主离开'},
    {'irreversible_delta': '断绝师徒关系'}, {'events': [' ', {}]},
    {'events': [{'state_delta': '病人获救'}]},
])
def test_an_outcome_without_the_event_cannot_pass_as_a_scene(scene):
    assert sub.validate_chapter_script_valve({'chapter_script': [scene]})


def test_scene_aliases_and_director_knowledge_have_distinct_authority():
    director = {'pov': 'student', 'narrative_person': 'first', 'knowledge_boundary': '只听见第三声钟',
                'leverage_note': '隔板听声不能辨人'}
    scenes = {'chapter_script': [{'key_actions': ['徒弟听见钟声', '请人开门']}],
              'pov': 'teacher', 'narrative_person': 'third_omniscient', 'knowledge_boundary': '已经知道师父在场',
              'leverage_note': '立刻认出师父'}
    assert sub.validate_chapter_script_valve(scenes) == []
    merged = sub.merge_chapter_card_substeps(director, scenes)
    assert all(merged[key] == value for key, value in director.items())
    assert merged['chapter_script'][0]['action_and_natural_turn'] == '徒弟听见钟声；请人开门'


def test_replacement_script_cannot_authorize_its_own_second_viewpoint():
    from nw.cast_scene import bind_scene_events

    event = {'event_id': 'X-01', 'kind': 'encounter',
             'participants': [{'cast_id': cid, 'mode': '在场'} for cid in ['student', 'teacher']]}
    director = {'pov': 'student', 'cast_events': [event], 'person_mix_beats': []}
    proposed = {'secondary_pov_beats': [{'pov': 'teacher'}], 'person_mix_beats': ['teacher'],
                'chapter_script': [{'scene_pov': 'teacher', 'action_and_natural_turn': '师父独自决定不去赴约。'}]}
    merged = sub.merge_chapter_card_substeps(director, proposed)
    assert not merged.get('person_mix_beats')
    with pytest.raises(ValueError, match='4A'):
        bind_scene_events(merged, [event], 'student')
    director['secondary_pov_beats'] = [{'pov': 'teacher'}]
    authorized = sub.merge_chapter_card_substeps(director, proposed)
    assert bind_scene_events(authorized, [event], 'student')
