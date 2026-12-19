"""Contract fragments exercise the renderers without making or replaying a model call."""
import pytest

from nw.book_proposal import PROPOSAL_SECTIONS, SUB1A_CONTRACT_PROMPT, validate_proposal
from nw.context.stage_briefings import compile_plan_briefing
from nw.substep_pipeline import (
    compile_sub1a_briefing, compile_sub3a_briefing, format_contract_for_sub1b,
    merge_book_outline_with_contract, validate_sub1a_contract,
)


def test_partial_pitch_is_not_a_story_but_no_superpower_is_allowed():
    with pytest.raises(ValueError, match='全书剧情构想'):
        validate_sub1a_contract({'protagonist_want': '求学'})
    story = {'contract_summary': '故事构想', 'core_selling_point': '独特做法'}
    with pytest.raises(ValueError, match='转折与节奏'):
        validate_sub1a_contract(story)
    validate_sub1a_contract({**story, 'escalation_ladder': ['早期转向', '后期选择']})


def test_proposal_receives_author_choices_without_old_world_or_volume_allocations():
    brief = {'text': '[FAKE] ' + '构想' * 620 + '保留构想结尾', 'constraints': '约束' * 320 + '保留约束结尾'}
    payload = {
        'brief': brief,
        'project_card_reference': {'card': {
            'combo_profile': {'label': '都市 › 职场', 'main_type': 'city'},
            'ending_tone': 'OE', 'narrative_person': '第一人称', 'story_drive_mode': 'emotion_driven',
            'golden_finger_hint': '不设', 'length_preferences': {'target_words': 1000000},
            'preferences': [{'name': '轻松', 'meaning': '好意外多一些'}],
        }},
        'world_macro_atlas': {'text': '[FAKE] 旧地图'},
        'initial_world': {'text': '[FAKE] 旧世界'},
    }
    text = compile_sub1a_briefing(payload)
    for value in ('都市 › 职场', '保留构想结尾', '保留约束结尾', 'OE', 'emotion_driven', '第一人称',
                  '好意外多一些', '无金手指'):
        assert text.count(value) == 1
    for unwanted in ('建议分卷', '旧地图', '旧世界', '总区域原名', 'volume_roadmap'):
        assert unwanted not in text + SUB1A_CONTRACT_PROMPT


def test_proposal_sections_reach_outline_once_and_a_realistic_book_needs_no_cheat():
    values = {key: f'[FAKE] 完整的{key}内容' for _, fields in PROPOSAL_SECTIONS for key, _ in fields}
    validate_proposal(values)
    rendered = format_contract_for_sub1b(values)
    assert len(PROPOSAL_SECTIONS) == 9
    for heading, fields in PROPOSAL_SECTIONS:
        assert f'【{heading}】' in SUB1A_CONTRACT_PROMPT
        assert rendered.count(f'### {heading}') == 1
        for key, _ in fields:
            assert key in SUB1A_CONTRACT_PROMPT and rendered.count(values[key]) == 1
    del values['golden_finger']
    values['escalation_ladder'] = ['[FAKE] 招工引发分歧', '[FAKE] 共同承担后果']
    validate_proposal(values)
    assert '### 金手指设计' not in format_contract_for_sub1b(values)
    assert 'golden_finger' not in merge_book_outline_with_contract(values, {'title': '港口'})


def test_story_pivot_and_ability_reach_both_planners_whole():
    pitch = {
        'contract_summary': '甲' * 800 + '全书构想末尾',
        'core_selling_point': '乙' * 800 + '卖点末尾',
        'golden_finger': '丙' * 800 + '金手指的边界',
        'escalation_ladder': ['丁' * 800 + '反转的起因', '转折的后果'],
        'first_30_payoff_ladder': ['只用于开篇的结果'],
    }
    one = format_contract_for_sub1b(pitch)
    book = merge_book_outline_with_contract(pitch, {'title': '标题', 'core_selling_point': '旧副本'})
    first = compile_sub3a_briefing({'book_outline': book, 'volume_index': 1})
    later = compile_sub3a_briefing({'book_outline': book, 'volume_index': 3})
    for phrase in ('全书构想末尾', '卖点末尾', '金手指的边界', '反转的起因', '转折的后果'):
        assert one.count(phrase) == first.count(phrase) == later.count(phrase) == 1
    assert '只用于开篇的结果' in first and '只用于开篇的结果' not in later
    assert '旧副本' not in first


def test_author_rhythm_is_read_once_without_generic_chapter_formula():
    method = dict(base_name='越走越近', custom_notes='相认以后放缓', prompt_block='不适用的分章配额')
    data = {'chapter_planning_method': method, 'substep_1a_contract': {'title': '两岸'}}
    for text in (compile_sub1a_briefing(data), compile_plan_briefing('book_outline', data),
                 compile_sub3a_briefing(data)):
        assert text.count('相认以后放缓') == 1
        assert '不适用的分章配额' not in text


def test_chapter_outline_sees_places_in_the_allocated_region_and_their_owner():
    from nw.substep_pipeline import compile_sub3b_briefing, compile_sub3c_rolling_briefing
    body = {'world_macro_atlas': {'text': '总区域：朔州\n区域：河东\n地点：槐花渡\n区域：河西\n地点：平沙寺'},
            'volume_roadmap': [{'part_title': '断流篇（朔州）', 'volume_index': 1, 'map_and_tier': '河东'}]}
    data = {'book_outline': body, 'volume_index': 1, 'start_chapter': 1, 'end_chapter': 1}
    vol = {'chapter_slots': [{'chapter_index': 1, 'plot_mission': '河东渡口停运', 'exit_shift': '断了商路'}],
           'text': '河东船户是原来船主的合伙人'}
    assert '断流篇（朔州）' in compile_sub3a_briefing(data)
    for txt in (compile_sub3b_briefing(data, vol),
                compile_sub3c_rolling_briefing({**data, **vol, 'volume_text': vol['text']})):
        assert '总区域：朔州' in txt and '地点：槐花渡' in txt
        assert '平沙寺' not in txt and txt.count(vol['text']) == 1

