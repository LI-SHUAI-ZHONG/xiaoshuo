"""[FAKE] Hand in contradictory chapters and inspect both review and revision inputs."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from nw import workflow_v2
from nw.arc_engine import chapter_review_source_evidence, compile_reader_stress_test_briefing
from nw.narrative_paradigms import build_stage_aware_gate_prompt
from nw.plot_review import (chapter_window, previous_volume_basis, revision_notes, select_book_basis,
                            validate_volume_review)
from nw.substep_pipeline import compile_sub3b_briefing, compile_sub3c_rolling_briefing


@pytest.mark.parametrize('rolling', [False, True])
def test_story_editor_actually_reads_the_batch_and_the_repair(monkeypatch, rolling):
    calls = SimpleNamespace(journal=SimpleNamespace(
        request={'governance_inputs': {'enable_volume_gate': True}},
        store=SimpleNamespace(test_mode=True),
    ))
    row = {
        'chapter_index': 1, 'protagonist_active_task': '为船户争取表决权',
        'event_progression': '小任去问车次。售票人把时刻表抄给他。他看了一遍，又问了价钱，觉得来回要花的钱太多，决定清早步行上路。',
        'chapter_gain_or_shift': '旧契可以认领',
    }
    revised = dict(row, event_progression='小任当众承认替人落了款，请码头核对旧契的船号。停航的船只有一条，码头贴出的无效船号却有两个。船户有了拿旧契认领的理由。')
    batch = {'detailed_chapters': [row], 'secret_unlock_ledger': [{'secret': '幕后另有买主'}]}
    stage = {'title': '夜航联署', 'chapter_range': '1-1', 'protagonist_journey': '替船户申辩'}
    story = {'title': '封港', 'volume_stages': [stage], 'goal': '恢复表决权'}
    book = {'reader_promise': '船户自己决定归路', 'ending_direction': '不要输入远期结局'}
    payload = dict(volume_index=1, volume_stages=[stage], volume_goal=story['goal'], start_chapter=1,
                   end_chapter=1, book_outline=select_book_basis(book),
                   protagonist_events=[dict(event_id='M-001', goal='争取票权')])
    checks = []

    def invoke(caller, key, prompt, data, validate, version, **kwargs):
        assert caller is calls
        brief = kwargs['briefing_compiler'](data)
        assert '不要输入远期结局' not in brief
        assert '小任去问车次' in brief
        if 'stress_gate' in key:
            assert all(s in brief for s in ('封港', '联署', '船户自己决定归路', '争取票权'))
            result = {'verdict': 'rework_volume', 'weaknesses': ['第1章问车次与目标无关']}
        else:
            assert '第1章问车次与目标无关' in brief
            with pytest.raises(ValueError, match='尚未修订'):
                validate(deepcopy(batch))
            result = {'detailed_chapters': [revised]}
        validate(result)
        return result

    monkeypatch.setattr(workflow_v2, '_run_json_step', invoke)
    compiler = compile_sub3c_rolling_briefing if rolling else lambda p: compile_sub3b_briefing(p, story)
    result = workflow_v2._review_chapter_batch(
        calls, 'test-batch', {**story, **batch}, batch, payload, 'test', checks.append, compiler, rolling=rolling)
    assert result['detailed_chapters'] == [revised]
    assert checks[-1]['detailed_chapters'] == [revised]
    assert result['secret_unlock_ledger'] == batch['secret_unlock_ledger']
    assert batch['detailed_chapters'] == [row]


def test_narrow_world_reference_reaches_the_existing_chapter_editor():
    candidate = {'chapter_script': [{'action_and_natural_turn': '挂好蚯蚓，架起鱼竿。'}],
                 'cast_events': [{'event_id': 'P-ren-01'}]}
    detail = {'event_progression': '他到驿站询问车次', 'protagonist_active_task': '申请表决',
              'chapter_gain_or_shift': '旧契可以认领',
              'world_refs': [{'world_card': 'quota', 'field': 'permissions'}]}
    worlds = [{'id': 'quota', 'title': '表决', 'permissions': '每条船只能委托一人。', 'cost': '秘密甲'}]
    evidence = chapter_review_source_evidence(candidate, detail, worlds, [], '')
    brief = compile_reader_stress_test_briefing(dict(current_detailed_chapter=detail,
        candidate_chapter_card=candidate, review_source_evidence=evidence))
    assert all(t in brief for t in ('P-ren-01', '委托一人', '询问车次', '申请表决', '蚯蚓', '旧契可以认领'))
    assert '秘密甲' not in brief
    assert '另一件事' in build_stage_aware_gate_prompt(None, None)


def test_world_rule_without_a_pointer_keeps_its_exception_in_all_planning_briefs():
    from nw import substep_pipeline as plan

    detail = {'chapter_index': 97, 'event_progression': '朋友替他争到了直送，两个队都需要他的成绩。'}
    body = {'volume_stages': [{'chapter_range': '96-98', 'protagonist_journey': '追问成绩归属'}]}
    packet = dict(body, volume_index=2, start_chapter=96, end_chapter=98, chapter_index=97,
                  current_detailed_chapter=detail, world_cards=[{
                      'id': 'quota', 'title': '代表资格', 'rule': '成绩只能归一方', 'limits': '冠军才有权自己选'}])
    for text in (plan.compile_sub3a_briefing(packet), plan.compile_sub3b_briefing(packet, body),
                 plan.compile_sub3c_rolling_briefing(packet), plan.compile_sub4a_briefing(packet),
                 plan.compile_sub4b_briefing(packet)):
        assert '成绩只能归一方' in text and '冠军才有权自己选' in text


def test_volume_review_rejects_an_unexplained_or_unknown_decision():
    for verdict in ('rework_volume', 'oops'):
        with pytest.raises(ValueError):
            validate_volume_review({'verdict': verdict})
    assert revision_notes({'verdict': 'rework_volume', 'weaknesses': '第三章与第二章重复'}) == ['第三章与第二章重复']


@pytest.mark.parametrize('key', ['scenes', 'scene_script', 'chapter_script'])
def test_old_scene_names_do_not_hide_empty_or_result_only_scenes(key):
    good = {'action_and_natural_turn': '船主留下旧契，逼小任说出是谁签的名。'}
    workflow_v2._validate_chapter_card_4b({key: [good]})
    for bad in (None, {}, {'state_delta': '结案'}):
        with pytest.raises(ValueError, match='第2场'):
            workflow_v2._validate_chapter_card_4b({key: [good, bad]})


def test_roll_forward_stops_before_an_existing_successor_and_at_the_last_chapter():
    chapters = [{'chapter_index': n} for n in (96, 97, 99, 100)]
    assert chapter_window(chapters, 96, 101) == (98, 98)
    assert chapter_window(chapters, 99, 101) == (101, 101)
    assert chapter_window(chapters, 99, 100) is None
    assert chapter_window(chapters, 96, 97) is None


def test_prior_volume_fact_is_distinguished_from_its_plan():
    cards = [{'kind': 'volume', 'card_id': 'volume_2', 'body': {
        'ending_shift': '他已经入学', 'detailed_chapters': [{'chapter_index': 102}]}},
        {'kind': 'chapter', 'body': {'updated_at_chapter': 102, 'actual_summary': '学费只够一学期'}},
        {'kind': 'chapter', 'body': {'updated_at_chapter': 3, 'actual_summary': '别卷内容'}}]
    summary = previous_volume_basis(cards, 2)
    assert '他已经入学' in summary and '前卷定稿实况' in summary and '学费只够一学期' in summary
    assert '别卷内容' not in summary
