"""Regression tests for the chapter outline -> POV -> fine outline -> prose path."""
import json

from nw.context.briefing_compiler import compile_writer_briefing
from nw.director_lens import infer_chapter_pov_plan
from nw.substep_pipeline import (
    compile_sub4a_briefing,
    compile_sub4b_briefing,
    format_director_for_sub4b,
    merge_chapter_card_substeps,
    normalize_chapter_card,
)


def test_solo_event_chain_reaches_both_planners_without_extra_cast() -> None:
    detail = {
        'chapter_index': 2,
        'title': '武考前的测力',
        'event_chain': [{
            'who_and_where': '林川在训练场',
            'action': '用同一负重复测以排除器械误差',
            'static_change': '确认左手变弱',
        }],
        'present_cast_ids': ['hero'],
        'protagonist_solo_space': '独自测力',
        'offscreen_clock_tick': '无',
    }
    plan = infer_chapter_pov_plan(detail, chapter_index=2)
    assert plan['recommended_person'] == 'third_limited'
    assert 'secondary_pov_cut' not in plan['scene_switching_hint']
    payload = {'chapter_index': 2, 'current_detailed_chapter': detail}
    for compile_brief in (compile_sub4a_briefing, compile_sub4b_briefing):
        briefing = compile_brief(payload)
        assert '排除器械误差' in briefing and '确认左手变弱' in briefing
        assert '主动授权 1 拍' not in briefing


def test_approved_knowledge_and_full_event_sequence_reach_writer() -> None:
    director = {
        'pov': 'hero',
        'characters': ['hero'],
        'narrative_person': 'third_limited',
        'knowledge_boundary': '知' * 520 + '尚未确定记录是否可信',
        'inherits_from': '复测资格尚在',
    }
    assert '尚未确定记录是否可信' in format_director_for_sub4b(director)
    steps = [{'who': '林川', 'action_and_dialogue': f'第{i}份记录'} for i in range(16)]
    steps.append({
        'who': '林川',
        'action_and_dialogue': '经' * 920 + '排除器械误差',
        'pov_mind_and_reactions': '据' * 520 + '旧记录来自右手',
        'static_change': '果' * 520 + '撤回更正申请',
    })
    segment = {
        'where_and_when': '训练场，上午',
        'stage_snapshot': '条' * 620 + '只能免费复测一次',
        'steps': steps,
        'causal_order_note': '比对原始记录后才能确认',
        'ending_static_state': '终' * 720 + '保留初次测试成绩',
    }
    merged = merge_chapter_card_substeps(director, {'chapter_script': [segment]})
    saved = normalize_chapter_card(merged)['chapter_script'][0]
    assert saved['steps'] == steps
    assert saved['ending_static_state'] == segment['ending_static_state']
    prose_input = compile_writer_briefing({'items': [
        {'source': 'scene:chapter_2', 'text': json.dumps(merged, ensure_ascii=False)},
    ]})
    for fact in ('尚未确定记录是否可信', '只能免费复测一次', '比对原始记录后才能确认',
                 '排除器械误差', '旧记录来自右手', '撤回更正申请', '保留初次测试成绩'):
        assert fact in prose_input
    assert prose_input.count('排除器械误差') == 1
    assert '随行手下按立场交流' not in prose_input
