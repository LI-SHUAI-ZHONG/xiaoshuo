"""Before 1A the author compares short pitches using the original wizard choices."""
from collections.abc import Iterator
from pathlib import Path

import pytest

from nw.book_direction_flow import CONFIRM, PROPOSE, choose_direction
from nw.novel_calls import JobCalls
from nw.novel_store import JobPaused, JobRequest, Journal, start_job
from nw.project_card import save_project_card
from nw.store import Store
from nw.story_state import adopt_story
from nw.studio.production import ProductionService
from nw.studio.production_inputs import brief_text
from nw.task_models import Budget
from nw.tasks import read_input_manifest
from six_step_fixture import RecordingModel, desktop_config
from story_fixture import baseline
from test_book_directions import options


IDEA = '渡工想弄清故乡为何消失。' + '船' * 1400 + '最后的渡口只对他开放。'
LIMIT = '不得让任何人复活。'
ABILITY = '听懂潮声。' + '潮' * 130 + '只有退潮时能听见。'
PITCHES = '[FAKE] 借潮找人\n---\n[FAKE] 以船为家'


@pytest.fixture
def book(tmp_path: Path) -> Iterator[Store]:
    wizard = {
        'idea': IDEA, 'golden_finger_hint': ABILITY, 'ending_tone': '温暖',
        'combo_profile': {'main_type': 'AT_DUSHI', 'label': '男频 › 都市 + 高武 › 天赋觉醒'},
        'creation_plan': {'version': 1, 'types': [{'name': '旧检索大类'}],
                          'preferences': [{'name': '悬疑', 'meaning': '先让读者看到矛盾'}]},
    }
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('渡口')
        store.add_brief(brief_text(wizard), LIMIT)
        save_project_card(store, wizard)
        adopt_story(store, baseline(), {})
        yield store


def _calls(store: Store, model: RecordingModel, *, inputs: dict, retry: str | None = None) -> JobCalls:
    job = start_job(store, JobRequest('design', design_scope='book', budget=Budget(3, 30000, 2400),
                                      governance_inputs=inputs, direction_review=True, creative_workflow=True,
                                      direction_retry_of=retry))
    config = desktop_config(store.directory)
    config.substeps_mode = True
    return JobCalls(Journal(store, job.id), model, config, False)


def _second(_key: str, gate: dict) -> dict:
    return {'action': 'approve', 'reason': '主线适合', 'root': gate['candidates'][1]['id']}


def test_short_pitches_are_selected_and_replay_without_regeneration(book: Store) -> None:
    model = RecordingModel([PITCHES])
    calls = _calls(book, model, inputs={'direction_input': {'text': ProductionService._direction_content(book)}})
    with pytest.raises(JobPaused, match='AUTHOR_DECISION_REQUIRED'):
        choose_direction(calls, lambda *_: None)
    decision = choose_direction(calls, _second)
    assert decision['candidate']['text'] == '[FAKE] 以船为家'
    assert choose_direction(calls, _second) == decision
    assert len(model.calls) == 1
    system, user = (msg['content'] for msg in model.calls[0])
    assert all(item in system for item in ('立项前', '独有的卖点', '主线前景', '不展开详细剧情', '不设计地图', '---'))
    assert all(user.count(item) == 1 for item in (IDEA, LIMIT, ABILITY, '温暖', '先让读者看到矛盾', '都市 + 高武 › 天赋觉醒'))
    assert not any(item in user for item in ('立项所选类型', '旧检索大类', '立项参数', 'project_card_reference'))
    _, package = read_input_manifest(book, calls.journal.latest(PROPOSE)['output']['manifest_id'])
    assert package['short_direction'] and package['brief']['text'] == IDEA
    assert 'established_world' not in package


def test_short_pitch_retry_keeps_custom_request_and_rejection_reason(book: Store) -> None:
    model = RecordingModel([PITCHES, '[FAKE] 换渡人\n---\n[FAKE] 换船'])
    inputs = {'direction_input': {'text': '请保留渡工的职业。'}}
    first = _calls(book, model, inputs=inputs)
    with pytest.raises(JobPaused, match='BOOK_DIRECTION_REJECTED'):
        choose_direction(first, lambda *_: {'action': 'reject', 'reason': '想看故乡的人。'})
    first.journal.move('REJECTED', CONFIRM)
    retry = _calls(book, model, inputs=inputs, retry=first.journal.id)
    choose_direction(retry, _second)
    assert all(s in model.calls[1][-1]['content'] for s in (IDEA, LIMIT, '请保留渡工的职业。', '想看故乡的人。'))


def test_wizard_preferences_reach_the_model_without_a_project_card(tmp_path: Path) -> None:
    model = RecordingModel([PITCHES])
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('迁移书')
        store.add_brief('末班船驶向旧港。\n\n立项所选类型：旧检索大类')
        adopt_story(store, baseline(), {})
        inputs = {'direction_input': {'text': ProductionService._direction_content(store)},
                  'wizard_preferences': {'golden_finger_hint': '不设金手指', 'chosen_options': [{'name': '轻松'}],
                                         'combo_profile': {'label': '都市 › 职业流'}}}
        choose_direction(_calls(store, model, inputs=inputs), _second)
    user = model.calls[0][-1]['content']
    assert all(s in user for s in ('末班船驶向旧港。', '不设金手指', '轻松', '都市 › 职业流'))
    assert '旧检索大类' not in user


def test_structured_pitch_keeps_creative_fields_without_requiring_an_ending(book: Store) -> None:
    data = options()
    for item in data['candidates']:
        item.update(opening_hook='一票失效', story_arcs='找回旧路', protagonist_arc='重建信任', design_needs='凭票通行')
    model = RecordingModel([data])
    result = choose_direction(_calls(book, model, inputs={}), _second)
    assert result['candidate']['title'] == data['candidates'][1]['title']
    messages = '\n'.join(msg['content'] for msg in model.calls[0])
    assert all(key in messages for key in data['candidates'][1])
    assert all(item in messages for item in (IDEA, LIMIT, ABILITY, '主线前景', 'candidates'))
    assert '黄金三章' not in messages and '从开端到结局' not in messages


def test_existing_world_still_reaches_legacy_direction_task(book: Store) -> None:
    model = RecordingModel([PITCHES])
    calls = _calls(book, model, inputs={'direction_input': {'text': '沿用旧渡口'}})
    established = {'world_macro_atlas': {'text': '旧渡口位于南岸'}, 'initial_world': {'text': '日出停船'}}
    choose_direction(calls, _second, world=established)
    messages = '\n'.join(msg['content'] for msg in model.calls[0])
    assert all(s in messages for s in ('沿用旧渡口', '旧渡口位于南岸', '日出停船', '已经设计好的世界'))
    _, package = read_input_manifest(book, calls.journal.latest(PROPOSE)['output']['manifest_id'])
    assert 'short_direction' not in package and package['established_world'] == established
