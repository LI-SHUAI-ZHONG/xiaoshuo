"""Exercise book setup against persisted pre-proposal map checkpoints."""
from pathlib import Path
from unittest.mock import Mock

import pytest

from nw import workflow_v2
from nw.book_proposal import OUTLINE_VERSION, PROPOSAL_VERSION
from nw.book_direction_flow import CONFIRM, PROPOSE
from nw.config import Config
from nw.llm.base import GenResult
from nw.llm.fake import FakeProvider
from nw.llm import openai_compat
from nw.novel_calls import JobCalls
from nw.novel_store import JobPaused, JobRequest, Journal, start_job
from nw.project_card import save_project_card
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget, INITIAL_WORLD_TEXT_VERSION, WORLD_MAP_TEXT_VERSION, canonical
from nw.tasks import read_input_manifest
from nw.world_map import (
    DESIGN_STEP, INITIAL_WORLD_PROMPT, INITIAL_WORLD_STEP, MAP_STEP, WORLD_MAP_PROMPT,
    WORLD_ROSTER_STEP, WORLD_SYSTEMS_STEP, compile_initial_world_briefing,
    compile_world_map_briefing, save_world_map, validate_world_text,
)

CONTRACT = 'sixstep:book_outline:sub1_contract'
MAP = '[FAKE] 区域：北岛\n地点：旧栈桥'
INITIAL = '[FAKE] 海峡只在退潮时开放'
SYSTEMS = '[FAKE] 夜航证由东港签发'
ROSTER = '[FAKE] 船主罗远掌管渡船'
DIRECTION = '[FAKE] 追查失踪的引航员'
LEGACY_PROPOSAL = {
    'contract_summary': '[FAKE] 失踪案牵出假证交易',
    'core_selling_point': '[FAKE] 从潮位记录查出破绽',
    'escalation_ladder': '[FAKE] 从失船查到发证人',
}


@pytest.fixture
def job_id(tmp_path: Path) -> str:
    with Store(tmp_path / 'book', create=True, test_mode=True) as store:
        store.init_project('[FAKE] 岛上')
        adopt_story(store, {
            'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': [],
        }, {})
        brief = store.add_brief('[FAKE] 海岛调查', '')
        save_project_card(store, {'genre_ids': ['GENRE_XUANYI']})
        return start_job(store, JobRequest(
            mode='design', design_scope='book', direction_review=True, brief_ref=brief.version,
            governance_inputs={'direction_input': {'text': brief.text}},
            budget=Budget(max_calls=10, context_char_limit=200_000, output_limit=200_000),
        )).id


def _calls(store: Store, job: str, *responses: str) -> JobCalls:
    config = Config('fake', '', 'test', '', 30, {}, store.directory.parent)
    config.substeps_mode = True
    config.natural_briefing = True
    provider = FakeProvider()
    provider.generate = Mock(side_effect=[GenResult(text, 'complete', {}, None, {}) for text in responses])
    return JobCalls(Journal(store, job), provider, config, retry_failed=False)


def _steps(journal: Journal) -> list[str]:
    return [row[0] for row in journal.store.connection.execute(
        'SELECT step_key FROM novel_steps WHERE job_id=? ORDER BY rowid', (journal.id,),
    )]


def _approve(key: str, gate: dict) -> dict:
    assert key == CONFIRM
    return {'action': 'approve', 'root': gate['candidates'][0]['id'], 'reason': '[FAKE] 选定'}


def _stop_after(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    run_step = workflow_v2._run_json_step

    def run_until_checkpoint(calls: JobCalls, step_key: str, *args, **kwargs) -> dict:
        parsed = run_step(calls, step_key, *args, **kwargs)
        if step_key == key:
            raise JobPaused('WAITING', step_key, '[FAKE] 已保存断点')
        return parsed

    monkeypatch.setattr(workflow_v2, '_run_json_step', run_until_checkpoint)


@pytest.mark.parametrize('old_initial', [False, True], ids=['map-only', 'initial-before-specialties'])
def test_resume_map_first_preserves_world_for_direction_and_1a(
    tmp_path: Path, job_id: str, old_initial: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Store(tmp_path / 'book', test_mode=True) as store:
        calls = _calls(store, job_id, MAP, INITIAL)
        atlas = workflow_v2._run_json_step(
            calls, DESIGN_STEP, WORLD_MAP_PROMPT, {'selection': {'label': '悬疑'}},
            validate_world_text, WORLD_MAP_TEXT_VERSION, step_id='book_outline',
            max_kb_lookups=0, briefing_compiler=compile_world_map_briefing,
        )
        save_world_map(calls.journal, atlas)
        if old_initial:
            # Early initial-world manifests had no author_idea or subsequent specialty stages.
            workflow_v2._run_json_step(
                calls, INITIAL_WORLD_STEP, INITIAL_WORLD_PROMPT, {'selection_text': '悬疑', 'map_text': MAP},
                validate_world_text, INITIAL_WORLD_TEXT_VERSION, step_id='book_outline',
                max_kb_lookups=0, briefing_compiler=compile_initial_world_briefing,
            )

    world_steps = [] if old_initial else [WORLD_SYSTEMS_STEP, WORLD_ROSTER_STEP]
    remaining = [] if old_initial else [INITIAL, SYSTEMS, ROSTER]
    expected = [DESIGN_STEP, MAP_STEP, INITIAL_WORLD_STEP, *world_steps, PROPOSE, CONFIRM, CONTRACT]
    with Store(tmp_path / 'book', test_mode=True) as store:
        calls = _calls(store, job_id, *remaining, DIRECTION, '[FAKE] 立项响应中断')
        with pytest.raises(JobPaused) as stopped:
            workflow_v2.run_book_outline(calls, _approve, direction_review=True)
        assert (stopped.value.status, stopped.value.step) == ('BLOCKED', CONTRACT)
        journal = calls.journal
        assert _steps(journal) == expected
        sent = calls.provider.generate.call_args_list
        assert len(sent) == len(remaining) + 2
        if not old_initial:
            assert sent[0].args[0][-1]['content'].startswith('悬疑\n\n')
        for call in sent[-2:]:
            user = '\n'.join(m['content'] for m in call.args[0] if m['role'] == 'user')
            for text in [MAP, INITIAL, *remaining[1:]]:
                assert user.count(text) == 1
        frozen = journal.latest(CONTRACT)['input']['request']
        manifest, package = read_input_manifest(store, frozen['manifest_id'])
        assert manifest['settings']['prompt_version'] == 'sixstep-book-outline-1a-v1'
        assert package['approved_direction']['candidate']['text'] == DIRECTION

    # Both checkpoints now exist. Only the failed 1A call should run again, using its frozen input.
    _stop_after(monkeypatch, CONTRACT)
    with Store(tmp_path / 'book', test_mode=True) as store:
        calls = _calls(store, job_id, canonical(LEGACY_PROPOSAL))
        calls.retry_failed = True
        with pytest.raises(JobPaused, match='已保存断点'):
            workflow_v2.run_book_outline(calls, lambda *_: pytest.fail('重复确认方向'), direction_review=True)
        assert _steps(calls.journal) == [*expected, CONTRACT]
        assert calls.journal.latest(CONTRACT)['status'] == 'DONE'
        calls.provider.generate.assert_called_once()
        assert calls.provider.generate.call_args.args[0] == frozen['payload']['messages']


def test_resume_proposal_first_reuses_1a_even_when_map_already_exists(
    tmp_path: Path, job_id: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    proposal = {
        **LEGACY_PROPOSAL, 'positioning': '[FAKE] 海岛悬疑', 'world_concept': '[FAKE] 孤岛靠船队补给',
        'protagonist_daily_life_base': '[FAKE] 见习船员', 'protagonist_want': '[FAKE] 寻回师父',
        'no_easy_exit': '[FAKE] 返程船已失联', 'growth_route': '[FAKE] 独立领航',
        'ending_concept': '[FAKE] 发证人自首',
    }
    with Store(tmp_path / 'book', test_mode=True) as store, monkeypatch.context() as patch:
        _stop_after(patch, DESIGN_STEP)
        calls = _calls(store, job_id, DIRECTION, canonical(proposal), MAP)
        with pytest.raises(JobPaused, match='已保存断点'):
            workflow_v2.run_book_outline(calls, _approve, direction_review=True)
        assert _steps(calls.journal) == [PROPOSE, CONFIRM, CONTRACT, DESIGN_STEP]
        manifest, _ = read_input_manifest(store, calls.journal.latest(CONTRACT)['output']['manifest_id'])
        assert manifest['settings']['prompt_version'] == 'sixstep-book-outline-1a-v2'
        assert DIRECTION in calls.provider.generate.call_args_list[1].args[0][-1]['content']
        save_project_card(store, {'idea': '[FAKE] 修改后的构想', 'genre_ids': ['GENRE_DUSHI']})

    with Store(tmp_path / 'book', test_mode=True) as store:
        _stop_after(monkeypatch, INITIAL_WORLD_STEP)
        calls = _calls(store, job_id, INITIAL)
        with pytest.raises(JobPaused, match='已保存断点'):
            workflow_v2.run_book_outline(calls, lambda *_: pytest.fail('重复确认方向'), direction_review=True)
        assert _steps(calls.journal) == [PROPOSE, CONFIRM, CONTRACT, DESIGN_STEP, MAP_STEP, INITIAL_WORLD_STEP]
        calls.provider.generate.assert_called_once()
        sent = calls.provider.generate.call_args.args[0][-1]['content']
        assert MAP in sent and proposal['world_concept'] in sent
        assert '[FAKE] 海岛调查' in sent and '修改后的构想' not in sent


def test_new_book_rejected_direction_never_starts_contract_or_map(tmp_path: Path, job_id: str) -> None:
    with Store(tmp_path / 'book', test_mode=True) as store:
        calls = _calls(store, job_id, DIRECTION, INITIAL, SYSTEMS, ROSTER, DIRECTION)
        with pytest.raises(JobPaused, match='BOOK_DIRECTION_REJECTED') as stopped:
            workflow_v2.run_book_outline(
                calls, lambda *_: {'action': 'reject', 'reason': '[FAKE] 另选方向'}, direction_review=True,
            )
        assert (stopped.value.status, stopped.value.step) == ('REJECTED', CONFIRM)
        assert _steps(calls.journal) == [PROPOSE, CONFIRM]
        calls.provider.generate.assert_called_once()


def test_incomplete_new_proposal_stays_before_world_map(tmp_path: Path, job_id: str) -> None:
    with Store(tmp_path / 'book', test_mode=True) as store:
        calls = _calls(store, job_id, canonical(LEGACY_PROPOSAL))
        with pytest.raises(JobPaused, match='世界背景与活动范围'):
            workflow_v2.run_book_outline(calls, _approve)
        assert _steps(calls.journal) == [CONTRACT]
        calls.provider.generate.assert_called_once()


@pytest.mark.parametrize('version', [PROPOSAL_VERSION, OUTLINE_VERSION])
def test_long_book_briefs_reach_relay_whole(
    tmp_path: Path, job_id: str, monkeypatch: pytest.MonkeyPatch, version: str,
) -> None:
    # [FAKE] Stop at the HTTP boundary and compare the request to the saved messages.
    reply = {'choices': [{'finish_reason': 'stop', 'message': {'content': '{"text":"[FAKE] 已收"}'}}]}
    post = Mock(return_value=(reply, None))
    monkeypatch.setattr(openai_compat, 'post', post)
    with Store(tmp_path / 'book', test_mode=True) as store:
        config = Config('openai_compat', 'http://localhost/v1', 'gemini-4-local', '', 30, {}, store.directory.parent)
        provider = openai_compat.OpenAICompatProvider('http://localhost/v1', 'unused')
        calls = JobCalls(Journal(store, job_id), provider, config, retry_failed=False)
        content = '[FAKE] 开头' + '资料' * 5100 + '构想末尾'
        key = CONTRACT if version == PROPOSAL_VERSION else 'sixstep:book_outline'
        workflow_v2._run_json_step(
            calls, key, '[FAKE] 检查完整消息', {'brief': {'text': content}},
            lambda _: None, version, step_id='book_outline', max_kb_lookups=0,
            briefing_compiler=lambda payload: payload['brief']['text'], include_corpus_refs=False,
        )
        saved = calls.journal.latest(key)['input']['request']['payload']['messages']
        assert content in saved[-1]['content']
        assert post.call_args.args[1]['messages'] == saved
