"""Story plans stay in their assigned volume and chapter until accepted."""
from copy import deepcopy

import pytest
import json

from nw.context.stage_briefings import _volume_span_covers
from nw.outline_refinement import (
    note_planned_subplot_closures,
    render_scoped_characters_for_stage,
    render_static_facts_and_subplots_block,
)
from nw.substep_pipeline import (
    compile_sub3a_briefing,
    compile_sub4a_briefing,
    compile_sub4b_briefing,
    merge_story_cards_substeps,
)
from nw.workflow_v2 import _active_character_arcs, _normalize_arc_milestones


@pytest.mark.parametrize('span, expected', [
    ('2—4', [2, 3, 4]), ('2至4卷', [2, 3, 4]), ('第二卷至第四卷', [2, 3, 4]),
    ('第1卷起线并收口', [1]), ('第3卷起', [3, 4, 5]), ('卷二、卷四', [2, 4]),
    ('1、3—4', [1, 3, 4]), ('贯穿全书', [1, 2, 3, 4, 5]), ('终卷', [5]),
])
def test_volume_span(span: str, expected: list[int]) -> None:
    assert [n for n in range(1, 6) if _volume_span_covers(span, n, 5)] == expected


def test_long_current_volume_and_only_allocated_subplots_reach_planner() -> None:
    events = [f'第{i}次协商。' + '已经停航。' * 60 + f'协议{i}生效。' for i in range(8)]
    master = '风向变了。' * 70 + '船队获准返港。'
    roadmap = [{'volume_index': n, 'title': str(n)} for n in range(1, 15)]
    roadmap[12].update(core_events_chain=events, protagonist_journey=master,
                       volume_master_event={'trigger_choice_and_turn': master + '全员上岸。'},
                       volume_subplot_seeds=['S10'])
    arcs = [{'id': f'S{i}', 'title': f'旧事{i}', 'volume_span': '2—4'} for i in range(2, 10)]
    arcs.extend([{'id': 'S1', 'title': '未定卷', 'root_and_cast': '未定详情'},
                 {'id': 'S10', 'title': '凭编号承接'},
                 {'id': 'S11', 'title': '查验沉船', 'volume_span': '12—14', 'mainline_handoff': master + '找回原件。'}])
    book = {'volume_roadmap': roadmap, 'sub_arcs': arcs}
    original = deepcopy(book)
    text = compile_sub3a_briefing({'volume_index': 13, 'book_outline': book})
    assert book == original and all(event in text for event in events)
    assert master + '全员上岸。' in text and master + '找回原件。' in text
    assert '【支线·凭编号承接（S10）】' in text and '【支线·查验沉船（S11）】' in text
    assert '未定详情' not in text and '尚未分卷' in text
    assert '【支线·旧事' not in text
    first = compile_sub3a_briefing({'book_outline': book, 'volume_index': 1})
    assert '【支线·旧事' not in first and '【支线·未定卷' not in first


def test_offstage_events_are_kept_separately_from_character_growth() -> None:
    future = {'stage': '取得执照', 'trigger': '通过考核', 'status': 'planned'}
    person = {'name': '许安', 'id': 'A', 'arc_milestones': [future]}
    story = merge_story_cards_substeps({}, {'character_cards': [person]}, {
        'npc_autonomous_events': [{'title': '航道改线', 'actors': ['A'], 'trigger_window': '第7章',
                                   'convergence_impact': '货船改在北闸停泊'}],
        'villain_schemes': [{'title': '私运', 'mastermind_id': 'A', 'stages': '收买船工'}],
    })
    assert story['character_cards'][0]['arc_milestones'] == [future]
    assert story['npc_autonomous_events'][0]['convergence_impact'] == '货船改在北闸停泊'
    assert story['villain_schemes'][0]['stages'] == '收买船工'
    assert _normalize_arc_milestones([future]) == [future]
    old = {**person, 'arc_milestones': [future, {'stage': '独立暗线·航道改线：货船改在北闸停泊', 'status': 'active'}]}
    assert _active_character_arcs([{'card_id': 'A', 'body': old}]) == []
    prompt = render_scoped_characters_for_stage([old], chapter_index=1, focus_ids=['A'])
    assert '北闸' not in prompt and '取得执照' not in prompt
    assert '取得执照' in render_scoped_characters_for_stage([old])


def test_single_chapter_uses_only_its_own_subplot_assignment() -> None:
    volume = {
        'chapter_slots': [{'chapter_index': 1, 'sub_arc_ids': ['S10']}],
        'sub_arcs': [
            {'id': 'S1', 'title': '寻找船工', 'chapter_span': '1—8', 'closure_static_changes': '挖出账本'},
            {'id': 'S10', 'title': '买票', 'chapter_span': '1—3', 'source_and_cast': '许安赶末班船'},
            {'id': 'S2', 'title': '找人', 'chapter_span': '3—8', 'closure_static_changes': '船长被救回'},
        ],
    }
    payload = {'volume_outline': volume, 'chapter_index': 1, 'current_detailed_chapter': {
        'chapter_index': 1, 'event_progression': '许安排队买票。'}}
    for compile_brief in (compile_sub4a_briefing, compile_sub4b_briefing):
        text = compile_brief(payload)
        assert '许安赶末班船' in text and '挖出账本' not in text and '船长被救回' not in text
        assert '找人' in text.split('后续窗口支线')[-1]


def test_future_stages_stay_out_of_the_current_character_state() -> None:
    people = [
        {'card_id': 'A', 'body': {'name': '许安', 'arc_milestones': [
            {'stage': '任站长', 'chapter': 11, 'status': 'active'}]}},
        {'card_id': 'B', 'body': {'name': '李东', 'first_appear_chapter': 4,
                                  'lifecycle_status': 'unintroduced', 'arc_milestones': [
                                      {'stage': '进修', 'status': 'active'}]}},
    ]
    payload = {'active_character_arcs': _active_character_arcs(people)}
    assert not render_static_facts_and_subplots_block(payload, chapter_index=1)
    assert '任站长' in render_static_facts_and_subplots_block(payload, chapter_index=11)
    prompt = render_scoped_characters_for_stage([p['body'] for p in people], chapter_index=1, focus_text='许安出发')
    assert '许安' in prompt and '任站长' not in prompt and '李东' not in prompt


def test_rolling_predictions_and_old_batch_status_are_not_accepted_outcomes() -> None:
    arc = {'id': 'S3', 'title': '原件去向', 'chapter_span': '4—9', 'closure_static_changes': '找到复印件'}
    actual = {'id': 'S1', 'title': '换班', 'closed_at_chapter': 2, 'actual_outcome': '李勤接手'}
    note_planned_subplot_closures([actual, arc], ['S1', 'S3'], 10)
    assert 'planned_closure_by' not in actual
    assert arc['planned_closure_by'] == 10 and 'status' not in arc and 'closed_at_chapter' not in arc
    for candidate in (arc, {**arc, 'status': '已收束（第10章批）', 'closed_at_chapter': 10},
                      {**arc, 'status': '已收束', 'closed_at_chapter': 9}):
        text = render_static_facts_and_subplots_block({'volume_sub_arcs': [actual, candidate]}, chapter_index=4)
        assert '李勤接手' in text and '原件去向' not in text.split('已收束支线')[-1]
    arc.update(status='已收束（第7章）', closed_at_chapter=7, actual_outcome='原件已交还')
    after = render_static_facts_and_subplots_block({'volume_sub_arcs': [arc]}, chapter_index=8)
    assert '原件已交还' in after and '找到复印件' not in after
    first = render_static_facts_and_subplots_block({'volume_sub_arcs': [arc]}, chapter_index=2)
    assert '原件已交还' not in first and '找到复印件' not in first


def test_assigned_detail_hides_other_cast_clues_and_later_subplots():
    payload = {'chapter_index': 1,
        'current_detailed_chapter': {'chapter_index': 1, 'present_cast_ids': ['A'],
                                     'event_progression': '许安进了渡口，拿旧票要求退费。', 'sub_arc_ids': ['S1']},
        'active_character_arcs': [{'id': 'B', 'name': '迟来的对手'}, {'id': 'A', 'name': '许安'}],
        'world_cards': [{'title': '车场', 'secrets': [
                {'visible_signs': '迟来的对手要换班', 'unlock_chapter': 8},
                {'visible_signs': '拿旧票要查记录', 'truth': '最后一班被包下', 'unlock_chapter': 7}]}],
        'volume_sub_arcs': [
            {'id': 'S1', 'title': '退费', 'chapter_span': '1—4', 'closure_static_changes': '店主答应赔钱'},
            {'id': 'S2', 'title': '迟来的对手', 'chapter_span': '7—9'}]}
    for compiler in (compile_sub4a_briefing, compile_sub4b_briefing):
        prompt = compiler(payload)
        assert '拿旧票要查记录' in prompt and '最后一班被包下' not in prompt
        assert '迟来的对手' not in prompt and '店主答应赔钱' not in prompt


def test_writer_does_not_receive_wrong_genre_outcome_or_unrelated_sword_example():
    from nw.context.briefing_compiler import compile_writer_briefing
    pack = [('scene:one', {'chapter_script': [{'steps': [{'action_and_dialogue': '姐姐请假'}]}],
                           'forbidden_spoiler_terms': ['真凶在隔壁']}),
            ('project_card_reference', {'card': {'title': '未命名小说', 'genres': [{'name':'玄幻'}],
                                                  'combo_profile': {'label':'都市重生'}}}),
            ('story-spine', {'volume_stage': '已经逃离渡口'}),
            ('expression-craft',[{'after_craft': '石壁边有人在斗剑。'}])]
    result = compile_writer_briefing({'items':[{'source':k,'text':json.dumps(v,ensure_ascii=False)} for k,v in pack]})
    assert '都市重生' in result and '姐姐请假' in result
    assert not any(item in result for item in ['未命名小说','玄幻','真凶在隔壁','斗剑','已经逃离渡口'])


def test_legacy_ability_is_not_automatically_first_shown(monkeypatch):
    from nw import fact_ledger as ledger
    monkeypatch.setattr(ledger, 'list_fact_entries', lambda *a, **k: [
        {'category':'term', 'name':'赵甲金手指','reader_known':'辨认双印','first_chapter':1,
         'planned_reveal_chapter':None}])
    assert '辨认双印' not in str(ledger.build_writer_fact_ledger_packet(None, scene_text='在家收拾行李'))
    active = str(ledger.build_writer_fact_ledger_packet(None, scene_text='靠辨认双印分清两封信'))
    assert '辨认双印' in active and '本章首现' not in active


def test_combination_excludes_cached_legacy_scope_and_rollover_keeps_tagged_arcs():
    from nw.context.stage_briefings import _render_reference_block
    from nw.substep_pipeline import _allocated_batch
    p = {'genre_scope': {'legacy': '旧模板'}, 'project_card_reference': {
        'card': {'combo_profile': {'label': '本次组合', 'main_type': 'TYPE'}}}}
    assert '旧模板' not in str(_render_reference_block(p))
    assert '旧模板' in str(_render_reference_block({'genre_scope': p['genre_scope']}))
    rows = [{'chapter_index': 1, 'plot_mission': '申领', 'exit_shift': '缺少材料', 'sub_arc_ids':['S1']},
            {'chapter_index': 2, 'plot_mission': '训练', 'exit_shift': '过关'}]
    story = {'chapter_slots':rows,'sub_arcs':[{'id':'S1','chapter_span':'1—9','source_and_cast':'原件在老家',
             'closure_static_changes':'准予登记'}, {'id':'S10','title':'第十件事'}]}
    _, arcs = _allocated_batch({},story,1,2)
    assert [a['id'] for a in arcs]==['S1'] and arcs[0]['source_and_cast']=='原件在老家'
    assert '准予登记' not in str(arcs) and _allocated_batch({},story,2,2)[1]==[]
    assert _allocated_batch({},story,2,4)[1] is None


def test_opening_correction_reaches_volume_instead_of_uncalibrated_hook():
    from nw.substep_pipeline import (compile_sub2d_briefing, apply_sub2d_book_outline_calibration,
                                     validate_sub2d_major_events)
    original = {'title':'回乡','opening_hook':'邮差上门退钱', 'opening_arc_promise':'取回包裹',
                'text':'主角改去自取。'}
    source = compile_sub2d_briefing({'book_outline': original}, [], [])
    assert '邮差上门退钱' in source and '取回包裹' in source
    update = {'opening_hook':'镇上停派，主角改去自取。', 'opening_arc_promise':'找回错投件',
              'calibration_notes':'包裹到付，还没有预付费用。'}
    validate_sub2d_major_events(update, book_body=original)
    revised = apply_sub2d_book_outline_calibration(original, update)
    assert revised['text']==original['text'] and original['opening_hook']=='邮差上门退钱'
    result=compile_sub3a_briefing({'book_outline': revised,'volume_index':1})
    assert '镇上停派' in result and '找回错投件' in result and '邮差上门退钱' not in result
