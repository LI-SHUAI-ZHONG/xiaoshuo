import json
from types import SimpleNamespace

import pytest

from nw.context.stage_briefings import compile_review_or_revise_briefing
from nw.first_principles_compiler import blind_edit_changes_name, build_step5b_blind_subtraction_messages
from nw.materials.evidence import review_result
from nw.spot_fix import apply_spot_fix_edits, build_spot_fix_messages, route_repair_scope, select_spot_fix_ranges
from nw.pre_review_gate import run_pre_review_gate
from nw.novel_scene import _review_chapter_sources
from nw.context.stage_briefings import EDITOR_FACT_RELEVANCE, editor_chapter_source_text, editor_local_source_notes


def test_blind_editor_preserves_source_names_and_may_remove_redundant_mentions():
    original = '沈筠拉住绳头。\n\n沈筠回头看了一眼。\n\n绳索正在岩棱上断裂。'
    names = ('沈筠', '沈芸', '上游尚未现身的人')
    assert blind_edit_changes_name(original, original.replace('沈筠', '沈芸'), names)
    assert blind_edit_changes_name(original, original.replace('沈筠', '沈云', 1), names)
    assert not blind_edit_changes_name(original, original.replace('沈筠回头看了一眼。\n\n', ''), names)
    assert not blind_edit_changes_name(original, original.replace('沈筠回头', '她回头'), names)
    messages = build_step5b_blind_subtraction_messages(original, source_names=names)
    assert '沈筠' in messages[-1]['content']
    assert '沈芸' not in messages[-1]['content'] and '上游尚未现身的人' not in messages[-1]['content']


def test_review_reads_whole_frozen_predecessor_and_numbers_the_current_draft_separately():
    start = '旧桥只剩一根绳。'
    previous = start + ('船工去城里报信。' * 95) + '沈筠先把绳头留给了岸上的伤员。'
    draft = '绳索正在岩棱上断裂。\n\n她松开系在自己腰上的一圈，把余绳递给船工。'
    package = {'items': [{'source': 'previous:scene-a', 'text': previous}]}
    text = compile_review_or_revise_briefing(package, 'review', draft, None)
    assert previous in text
    assert '[P0]' in text and '[P1]' in text and draft.split('\n\n')[1] in text
    assert text.index(previous) < text.index('[P0]') < text.index('本场核验基准')


def test_uncommon_character_report_does_not_order_renaming_or_replacing_an_accurate_action():
    report = run_pre_review_gate(None, '', '林烬拴好门闩。阿烬回过身，听见有人叫他。',
                                 extra_canonical_names={'林烬'})
    spelling = [x for x in report['blind_reader_regressions']['issues'] if x['code']=='BLIND_RARE_OBSCURE_CHARS']
    assert spelling and all(x['severity']=='advisory' and '烬' not in x['excerpt'] for x in spelling)
    assert all(x['code']!='BLIND_RARE_OBSCURE_CHARS' for x in report['review_required_items'])
    assert 'BLIND_RARE_OBSCURE_CHARS' not in report['review_handoff_note']


def test_review_revision_and_rereview_keep_exact_approved_chapter_and_specific_issue(monkeypatch):
    from nw import workflow_v2

    source = '她只记下暗格的位置。' + '记录由老人保管。' * 300 + '离船时账册仍在暗格里。'
    other = '下一章才揭晓雇主身份。'
    card = {'kind':'volume', 'card_id':'volume_1', 'version':2,
            'body':{'detailed_chapters':[{'chapter_index':2,'chapter_gain_or_shift':source,
                                          'narrative_speed_mix':'第一次细写，重做只记新发现。',
                                          'chapter_causal_spine':'她借还灯之机问船工水路。'},
                                         {'chapter_index':3,'chapter_gain_or_shift':other}]}}
    store = SimpleNamespace(get=lambda kind,key: SimpleNamespace(chapter_id='chapter_2',index=2))
    def cards_at_revision(_store, head):
        assert _store is store and (head.branch_id,head.revision)==('fork',6)
        return [card]
    monkeypatch.setattr(workflow_v2,'_active_cards',cards_at_revision)
    outlines,refs = _review_chapter_sources(store,{'branch_id':'fork','state_revision':6},'scene2')
    assert [(r['id'],r['version']) for r in refs]==[('volume_1',2)]
    package = {'items':[],'approved_review_chapter_outlines':outlines}
    diagnosis = '她只知道藏处，拿走账册会改变日后查验的人。'
    issue = {'issues':[{'excerpt_anchor':'她拿走了账册。','diagnosis':diagnosis}],'notes':'校准物品归属。'}
    for purpose in ('review','revise'):
        brief = compile_review_or_revise_briefing(package,purpose,'她拿走了账册。',issue)
        assert source in brief and other not in brief and diagnosis in brief
        assert '第一次细写，重做只记新发现。' in brief
        assert '她借还灯之机问船工水路。' in brief
        assert editor_chapter_source_text(package) in brief
    assert _review_chapter_sources(store,{},'scene2')==([],[])


def test_bounded_revision_preserves_unresolved_facts_in_scene_sources():
    scene = {'world_cursor_in': {'resources': {'信笺':'一封'}},'time_and_span':'傍晚抵达。',
             'leverage_note':'行囊中第二封信的出处待核。'}
    package = {'items':[{'source':'scene:s1','text':json.dumps(scene,ensure_ascii=False)}]}
    text = editor_local_source_notes(package)
    assert scene['leverage_note'] in text and '一封' in text and scene['time_and_span'] in text


def test_bounded_editor_can_leave_an_inconsequential_old_issue_alone_while_repairing_evidence_custody():
    text = ('窗外船笛响了。\n\n她又擦亮了一根火柴。\n\n老人将舱门掩上。\n\n'
            '她取走了原账，可老人次日仍得用原账作证。\n\n风转了，船开始离岸。')
    plan = select_spot_fix_ranges(text, [1, 3], max_affected_ratio=0.95)
    messages = build_spot_fix_messages(text, plan, instruction='旧意见还问到了火柴的来历。')
    assert '保留该区间原文' in messages[0]['content']
    assert EDITOR_FACT_RELEVANCE in messages[0]['content']
    edits = [{'range_id':r['range_id'], 'replacement':r['original_text'].replace('她取走了原账，可', '她记下账册的位置，')}
             for r in plan['ranges']]
    patched = apply_spot_fix_edits(text, plan, json.dumps({'edits':edits},ensure_ascii=False))
    assert patched['text'] == text.replace('她取走了原账，可', '她记下账册的位置，')
    assert patched['protected_intact']


def test_chapter_reader_needs_a_story_defect_to_override_a_pass():
    from nw.arc_engine import compile_chapter_repair_briefing, compile_reader_stress_test_briefing, should_rework_from_stress_test
    from nw.narrative_paradigms import build_stage_aware_gate_prompt

    prompt = build_stage_aware_gate_prompt(None,None)
    assert '能由处境和反应读懂的选择可以留白' in prompt
    report = {'verdict':'pass','scores':{'cast_authenticity':3,'continuity_and_spoiler_guard':2},
              'weaknesses':[],'surgical_upgrade':''}
    assert not should_rework_from_stress_test(report)
    report['weaknesses'] = ['当夜原账始终由老人锁在船上，翌晨伙计却把同一本账呈给县官。']
    assert should_rework_from_stress_test(report)
    payload = {'chapter_index':2,'candidate_chapter_card':{'knowledge_boundary':'她只听见船哨。'},
           'approved_world_cursor_in':{'resources_and_inventory':'火柴一盒','protagonist_location':'船舱'},
           'current_detailed_chapter':{'event_progression':'她以火柴看清舱壁上的旧字。','chapter_hook':'巡船已经封住下游。'}}
    text = compile_reader_stress_test_briefing(payload)
    assert text.index('船舱') < text.index('前章归档的随身物件') < text.index('火柴一盒')
    assert text.index('作者掌握的章尾形势') < text.index('巡船已经封住下游。')
    assert '人物知道或仍不能确定的事' in text and '她只听见船哨。' in text
    repair = compile_chapter_repair_briefing({**payload,'gate_report':{'weaknesses':['末场主语有歧义']}})
    assert '其余场次与段落照录' in repair and '末场主语有歧义' in repair


def test_editor_respects_a_visible_action_and_uses_machine_flags_only_to_locate_questions():
    from nw.narrative_paradigms import get_camera_recipe_for_stage
    guidance = get_camera_recipe_for_stage('review','P2','SE_ANTAGONIST_DUEL',narrative_person='third_limited')
    assert '场内原可看见听见的事' in guidance and '须由视角人物亲眼看到' not in guidance
    user = build_step5b_blind_subtraction_messages('她吹灭灯，回船。',detected_issues=[
        {'paragraph_index':0,'code':'EXAMPLE','excerpt':'吹灭灯','diagnosis':'测试用旧机检强制指令'}])[-1]['content']
    assert '吹灭灯' in user and 'EXAMPLE' in user and '测试用旧机检强制指令' not in user


@pytest.mark.parametrize(('rec','verdict','issues','result'), [
    ('revise','PASS_UNTOUCHED',[], 'revise'),
    ('pass','PASS_UNTOUCHED',[{'excerpt_anchor':'绳索正在断裂','diagnosis':'与旧稿的道具状态冲突'}], 'revise'),
    ('pass','NEEDS_SURGICAL_FIX',[], 'revise'),
    ('pass','PASS_UNTOUCHED',[], 'pass'),
])
def test_review_decision_and_revision_route_agree(rec, verdict, issues, result):
    payload = {'recommendation':rec,'verdict':verdict,'issues':issues,'notes':'编辑意见','core_changes':[]}
    text = '绳索正在断裂。'
    review = review_result(SimpleNamespace(output_text=json.dumps(payload)),None,SimpleNamespace(text=text),None)
    assert review['recommendation'] == result
    route = route_repair_scope(review, draft_text=text)
    assert (route['scope'] == 'pass_untouched') == (result == 'pass')


def test_independent_events_keep_actions_and_future_conditions_across_old_and_new_cards():
    from nw.substep_pipeline import merge_story_cards_substeps

    events = {'npc_autonomous_events': [{'title': '守信', 'actors': ['a'], 'offscreen_actions': '保管来信'}],
              'independent_subplot_arcs': [{'title': '守信', 'progression': '约定见到本人后才转交信件'}]}
    merged = merge_story_cards_substeps({}, {}, events)
    saved, = merged['npc_autonomous_events']
    assert saved['offscreen_actions'] == '保管来信'
    assert saved['progression'] == '约定见到本人后才转交信件'
    assert saved['actors'] == ['a']


def test_director_review_reads_the_condition_attached_to_a_present_relationship():
    from nw.arc_engine import chapter_review_source_evidence

    cards = [{'id': 'a', 'name': '苏姐', 'asymmetric_relations': [
        {'target_id': 'b', 'evolution_path': '到家之后才转交来信'},
        {'target_id': 'c', 'evolution_path': '将来经营车行'}]},
        {'id': 'b', 'name': '表妹'}, {'id': 'c', 'name': '掌柜'}]
    evidence = chapter_review_source_evidence({}, {'present_cast_ids': ['a', 'b']}, [], [], '', cards)
    sent = str(evidence['present_character_details'])
    assert '到家之后才转交来信' in sent and '将来经营车行' not in sent
