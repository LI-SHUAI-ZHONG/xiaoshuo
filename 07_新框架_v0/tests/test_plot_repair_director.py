"""Exercise the chapter handoff and the real persistence path with scripted offline replies."""
from copy import deepcopy
from pathlib import Path

import pytest

from nw import substep_pipeline as step
from nw.director_handoff import chapter_promise_scope, promise_reveal_chapter, visible_chapter_hook
from nw.novel_flow import JobRequest, resume_job, start_job
from nw.store import Store
from nw.story_state import adopt_story, current_head
from nw.task_models import Budget
from nw.workflow_v2 import _active_cards
from six_step_fixture import CHAPTER, VOLUME, RecordingModel, book_replies, design_scope_in_store, desktop_config
from story_fixture import baseline


CHAPTER_TWO = {
    'chapter_index': 2, 'title': '半掌', 'present_cast_ids': ['ren'],
    'event_progression': '小任以为腿力不够，换了张好板才觉出自己下沉太早。',
    'protagonist_solo_space': '小任独自对照两张板试过。', 'chapter_gain_or_shift': '小任找出了发力时机。',
    'sub_arc_ids': ['S-08'],
}
CLUE = {'title': '告密人身份', 'setup': '门锁落了灰。', 'payoff': '药铺掌柜是告密人', 'due': '第129章才可回收'}
DIRECTOR = {
    'pov': 'ren', 'characters': ['ren'], 'knowledge_boundary': '只看见旧板下沉。',
    'protagonist_inner_shift': '她原来只怀疑自己的腿力。', 'causal_order_note': '先换板，再判断。',
}


def _chapter_job(tmp_path: Path, replies: list[dict], *, natural: bool, gate: bool) -> tuple[dict, list[str]]:
    with Store(tmp_path / 'story', create=True, test_mode=True) as store:
        store.init_project('试板')
        store.add_brief('小任学会借船身起伏登岸。')
        adopt_story(store, baseline(), {})
        future = {'chapter_index': 3, 'title': '江上', 'event_progression': '次日她当众胜了船主。'}
        volume = {**VOLUME, 'detailed_chapters': [CHAPTER_TWO, future]}
        chapter = {**CHAPTER, 'new_promises': [CLUE]}
        design_scope_in_store(store, 'book', book_replies(volume=volume, chapter=chapter)[1:])
        model = RecordingModel(replies)
        config = desktop_config(store.directory.parent)
        object.__setattr__(config, 'substeps_mode', 'on')
        object.__setattr__(config, 'natural_briefing', natural)
        job = start_job(store, JobRequest(
            'design', design_scope='chapter', budget=Budget(12, 80000, 4096),
            governance_inputs={'chapter_card': {'enable_reader_gate': gate}},
        ))
        result = resume_job(store, job.id, model, config)
        assert result.status == 'DONE', result.reason
        assert not model.replies
        cards = {c['card_id']: c['body'] for c in _active_cards(store, current_head(store))}
        messages = [request[-1]['content'] for request in model.calls]
        assert all(future['event_progression'] not in text for text in messages[:2])
        return cards, messages


@pytest.mark.parametrize('natural', [True, False])
def test_director_gate_and_repair_keep_approved_result_and_clue_timing(tmp_path: Path, natural: bool) -> None:
    candidate = {
        'chapter_script': [{'action_and_natural_turn': '一夜练完，小任学会了。'}],
        'chapter_hook': CLUE['payoff'], 'consequence': '小任已经赢了船主。', 'planned_result': '突然得到了赏钱。',
    }
    report = {'verdict': 'rework_plot', 'weaknesses': ['看不出是什么使她改了想法。']}
    fixed = {**candidate, 'chapter_script': [{'action_and_natural_turn': CHAPTER_TWO['event_progression']}]}
    cards, (view, script, review, repair) = _chapter_job(tmp_path, [DIRECTOR, candidate, report, fixed],
                                                      natural=natural, gate=True)
    for text in (view, script):
        assert text.count(CLUE['setup']) == 1 and CLUE['due'] in text
        assert CLUE['payoff'] not in text and CLUE['title'] not in text
        assert CHAPTER_TWO['protagonist_solo_space'] in text and 'S-08' in text
    for key in ('protagonist_inner_shift', 'causal_order_note'):
        assert script.count(DIRECTOR[key]) == 1
        assert DIRECTOR[key] in review and DIRECTOR[key] in repair
    assert candidate['consequence'] in review and candidate['planned_result'] in review
    if natural:
        assert review.index(candidate['chapter_script'][0]['action_and_natural_turn']) < review.index(candidate['consequence'])
    assert CHAPTER_TWO['chapter_gain_or_shift'] in review and report['weaknesses'][0] in repair
    chapter, scene = cards['chapter_2'], cards['scene_ch2_1']
    assert chapter['sub_arc_ids'] == ['S-08'] and 'sub_arc_ids' not in scene
    assert chapter['consequence'] == scene['planned_result'] == CHAPTER_TWO['chapter_gain_or_shift']
    assert 'chapter_hook' not in scene and 'chapter_hook' not in chapter
    assert cards['promise_ch1_1']['payoff'] == CLUE['payoff']
    beat = scene['chapter_script'][0]
    assert beat['action_and_natural_turn'] == CHAPTER_TWO['event_progression']
    assert beat['protagonist_inner_shift'] == DIRECTOR['protagonist_inner_shift']


def test_legacy_splits_receive_their_own_scene_without_an_extra_ending(tmp_path: Path) -> None:
    trial = {'action_and_natural_turn': '她在坏板上试了一回，竟然跳得很远。'}
    insight = {'action_and_natural_turn': '换成好板，这次她趁板弹回时起脚。',
               'protagonist_inner_shift': '坏板多弹了那一下。'}
    result = {'scene_splits': ['试旧板', '换新板'], 'chapter_script': [trial, insight],
              'event_closure_and_aftermath': '小任决定把自己的发现告诉船老大。'}
    cards, messages = _chapter_job(tmp_path, [DIRECTOR, result], natural=True, gate=False)
    assert len(messages) == 2
    first, last = cards['scene_ch2_1'], cards['scene_ch2_2']
    assert len(first['chapter_script']) == len(last['chapter_script']) == 1
    assert cards['chapter_2']['event_closures'][0]['event'] == result['event_closure_and_aftermath']
    assert result['event_closure_and_aftermath'] not in str(first)
    assert insight['protagonist_inner_shift'] not in str(first)
    assert insight['protagonist_inner_shift'] == last['chapter_script'][0]['protagonist_inner_shift']
    assert 'planned_result' not in first and last['planned_result'] == CHAPTER_TWO['chapter_gain_or_shift']
    assert '转场' not in str(last) and '钩子' not in str(last)


@pytest.mark.parametrize('compile_step', [step.compile_sub4a_briefing, step.compile_sub4b_briefing])
def test_promises_do_not_spoil_the_hook_and_current_reveals_take_priority(compile_step) -> None:
    payload = {'chapter_index': 2, 'current_detailed_chapter': {**CHAPTER_TWO, 'chapter_hook': CLUE['payoff']},
               'active_promises': [CLUE]}
    old = deepcopy(payload)
    brief = compile_step(payload)
    assert CLUE['payoff'] not in brief and CLUE['setup'] in brief and CLUE['due'] in brief
    assert '章尾主动授权' not in brief
    assert payload == old
    payload['active_promises'] = [{'setup': f'旧线索 {i}'} for i in range(12)] + [CLUE]
    payload['chapter_index'] = 129
    assert CLUE['payoff'] in compile_step({**payload, 'current_detailed_chapter': CHAPTER_TWO})
    locked = chapter_promise_scope({**payload, 'secret_locks': {'forbidden_terms': ['药铺掌柜']}})
    assert CLUE['payoff'] not in str(locked['active_promises'])


@pytest.mark.parametrize('due', ['第2卷第12章', '第5章后等他回家', '入学后3章', '第20至24章', '见面才说', ''])
def test_ambiguous_or_relative_deadlines_do_not_turn_into_early_reveals(due: str) -> None:
    assert promise_reveal_chapter(due) is None
    payload = {'chapter_index': 2, 'active_promises': [{**CLUE, 'due': due}]}
    assert CLUE['payoff'] not in str(chapter_promise_scope(payload))


def test_a_visible_ending_can_survive_while_an_author_aside_stays_in_the_outline() -> None:
    detail = {**CHAPTER_TWO, 'chapter_hook': '远处有人正替她报名。'}
    assert not visible_chapter_hook(detail['chapter_hook'], detail, {}, [])
    assert visible_chapter_hook('她脚下的板又弹了一下。', detail, {}, [])
    assert visible_chapter_hook('下沉太早', {**detail, 'chapter_hook': '下沉太早'}, {}, [])


def test_no_outline_or_scheduled_reveal_is_required_for_older_chapters() -> None:
    payload = {'chapter_index': 2, 'active_promises': [CLUE]}
    for compiler in (step.compile_sub4a_briefing, step.compile_sub4b_briefing):
        text = compiler(payload)
        assert text.count(CLUE['setup']) == 1 and CLUE['due'] in text and CLUE['payoff'] not in text
    old = {'chapter_script': [{'action_and_natural_turn': '她想起老师的叮嘱。'}], 'planned_result': '她决定再试。'}
    from nw.director_handoff import align_chapter_delivery
    assert align_chapter_delivery(old, approved_result='')['consequence'] == old['planned_result']
