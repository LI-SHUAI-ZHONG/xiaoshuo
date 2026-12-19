"""[FAKE] The novel reader, planner and fact extractor need different evidence."""
import json
from copy import deepcopy

from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.chapter_handoff import approved_experience, revision_package
from nw.context.stage_briefings import compile_review_or_revise_briefing
from nw.context.story import _pov_goals
from nw.story_extract import _compact_delta_context


def package(scene):
    return {'items': [{'source': 'scene:sample', 'text': json.dumps(scene, ensure_ascii=False)}]}


def test_writer_keeps_attempt_and_response_without_hidden_answer_or_another_mind():
    event = {'participants': [
        {'cast_id': '任', 'mode': '在场', 'action': '先松手', 'effect': '自己能站稳了'},
        {'cast_id': '乔', 'mode': '在场', 'entry': '他进场时就坐在那里', 'action': '把表还给他',
         'basis': '带队参赛。【幕后】为查私账而来', 'effect': '暗中决定作废', 'knowledge': '知道签名是假的'},
        {'cast_id': '顾', 'mode': '场外', 'action': '转卖器械'}]}
    scene = {'pov': '任', 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '他又试了一次。【幕后】已有人收买裁判',
             'protagonist_inner_shift': '这回该试试左脚。', 'sub_arc_ids': ['S-2']}],
             'character_goals': {'任': '能走回家', '乔': '等清场后销账'}, 'cast_events': [event],
             'sub_arc_ids': ['S-2'], 'offscreen_clock_tick': '给买家写信',
             'new_promises': [{'setup': '左上角有一道折痕', 'payoff': '折痕里藏着密码'}]}
    detail = {'protagonist_active_task': '能走回家', 'event_conditions': '没有人扶他',
              'event_progression': '他又试了一次。\n【场外】联络买家',
              'protagonist_solo_space': '想起头一天连站也不敢。', 'chapter_gain_or_shift': '他走到了门口。'}
    scene.update(approved_experience(scene, detail))
    snapshot = deepcopy(scene)
    safe = _pov_goals(scene, '任')
    assert snapshot == scene
    assert safe == _pov_goals(safe, '任')
    natural = compile_writer_briefing(package(scene))
    for text in (natural, str(safe)):
        for private in ('S-2', '转卖器械', '给买家写信', '收买裁判', '联络买家', '为查私账而来',
                        '暗中决定作废', '签名是假的', '等清场后销账', '藏着密码'):
            assert private not in text
        for visible in ('又试了一次', '这回该试试左脚', '把表还给他', '带队参赛', '没有人扶他', '想起头一天',
                        '能走回家', '走到了门口', '左上角有一道折痕'):
            assert visible in text
    assert natural.count('他又试了一次。') == 1


def test_editor_sees_the_actual_end_of_the_last_scene_revision_does_not_receive_private_notes():
    last = {'scene_no': 7, 'action_and_natural_turn': '远处的灯暗了。' * 45 + '船老大亲自注销了欠条。',
            'event_closure_and_aftermath': '老乔当天回乡', 'exit_momentum': '债已结清'}
    pack = package({'pov': '小任', 'chapter_script': [{'scene_no': i} for i in range(1, 7)] + [last]})
    pack['approved_review_chapter_outlines'] = [{
        'volume': 'v1', 'version': 3, 'chapter_index': 18,
        'protagonist_active_task': '想拿回欠条', 'event_conditions': '两人同时到场才能注销',
        'event_progression': '老人把印按在欠条上。【幕后】印章被换',
        'character_dynamics': '老乔计划换人', 'chapter_hook': '第三卷倒戈',
        'protagonist_solo_space': '自己算清尾款', 'chapter_gain_or_shift': '注销原件'}]
    review = compile_review_or_revise_briefing(pack, 'review', '他说下星期再来。')
    revision = compile_review_or_revise_briefing(pack, 'revise', '他说下星期再来。')
    for text in (review, revision):
        assert all(x in text for x in ('注销了欠条', '老乔当天回乡', '债已结清', '注销原件',
                                       '自己算清尾款', '同时到场', '把印按在欠条上'))
    for word in ('第三卷倒戈', '印章被换', '计划换人'):
        assert word in review and word not in revision and word not in str(revision_package(pack))


def test_actual_state_keeps_last_change_while_discarding_future_plot_and_other_volumes():
    payload = {'settings': [
        {'kind': 'scene', 'card_id': 's', 'body': {'pov': 'a', 'sub_arc_ids': ['S-67']}},
        {'kind': 'volume', 'card_id': 'v1', 'body': {'title': '入队', 'ending_shift': '未来夺冠',
          'detailed_chapters': [{'chapter_index': 3, 'offscreen_clock_tick': '暗中试训'}]}},
        {'kind': 'volume', 'card_id': 'v2', 'body': {'title': '远征'}},
        {'kind': 'character', 'card_id': 'a', 'body': {
            'name': '阿任', 'current_state': '早年经历' * 90 + '今天能站起来了',
            'knowledge_scope': '只知道要复查', 'ongoing_affairs': '自费康复', 'resources_held': '仅余一百'}}]}
    compact = str(_compact_delta_context(payload, draft_text='阿任站起来了。', chapter_index=3,
                                         chapter_title='出院', scene_card_id='s'))
    assert all(x in compact for x in ('入队', '自费康复', '仅余一百', '今天能站起来了', '只知道要复查'))
    assert not any(x in compact for x in ('远征', '未来夺冠', '暗中试训', 'S-67'))


def test_craft_uses_current_scene_and_keeps_relevant_camera_without_changing_the_pov():
    from nw.narrative_paradigms import select_5b_specs_for_scene

    assert not any('资源交互' in k for k, _ in select_5b_specs_for_scene({'title': '散步'}))
    scene = {'pov': '林川', 'narrative_person': 'first', 'protagonist_solo_space': '试着教自己一遍。',
             'chapter_script': [{'action_and_natural_turn': '我试着走慢了一步。'}]}
    assert any('思想描写' in k for k, _ in select_5b_specs_for_scene(scene))
    pkt = package(scene)
    pkt['items'].append({'source': 'combo-playbook', 'text': json.dumps({
        'guidance': '【本流派组合底层概念】\n- 视角距离：默认远景第三人称\n- 现场画面：留意有用的脚印'})})
    text = compile_writer_briefing(pkt)
    assert '留意有用的脚印' in text and '默认远景第三人称' not in text
    assert '查案勘验' not in text
