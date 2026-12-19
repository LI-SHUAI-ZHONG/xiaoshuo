"""[FAKE] Match the frozen planning manifest with actual dispatch and retries."""
import json

import pytest

from nw.call_budget import raise_context_limits
from nw.config import Config
from nw.llm.base import GenResult
from nw.novel_calls import JobCalls
from nw.novel_store import JobPaused, JobRequest, Journal, start_job
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from nw.workflow_v2 import _run_json_step
from story_fixture import baseline


class Scripted:
    def __init__(self, provider: str, *, fail_first: bool = False) -> None:
        self.name = provider
        self.fail_first = fail_first
        self.calls = []

    def generate(self, messages: list[dict], **params: object) -> GenResult:
        self.calls.append((messages, params))
        if self.fail_first and len(self.calls) == 1:
            return GenResult('[FAKE] 截断', 'truncated', {}, 'test', {'test': True})
        return GenResult('{"title":"[FAKE] 过桥"}', 'complete', {}, 'test', {'test': True})


def journal(store: Store, cap: int) -> Journal:
    store.init_project('[FAKE] 过桥')
    store.add_brief('[FAKE] 雨后过桥。', '桥已经被冲断。')
    adopt_story(store, baseline(), {})
    job = start_job(store, JobRequest('design', design_scope='book', budget=Budget(5, 100000, cap)))
    return Journal(store, job.id)


def dispatch(calls: JobCalls, key: str = 'sixstep:book_outline') -> dict:
    return _run_json_step(
        calls, key, '交回标题。', {'text': '[FAKE] 交回故事。'}, lambda _: None, 'sixstep-book-outline-1b-test',
        step_id='book_outline', briefing_compiler=lambda p: p['text'], include_corpus_refs=False, max_kb_lookups=0,
    )


@pytest.mark.parametrize('provider,params,limit,expected,key', [
    ('offline-plan', {}, 24000, 24000, 'max_tokens'),
    ('offline-plan', {'max_tokens': 5000}, 18000, 5000, 'max_tokens'),
    ('offline-plan', {'max_completion_tokens': 22000}, 17500, 17500, 'max_completion_tokens'),
    ('ollama', {'num_predict': 24000}, 4096, 4096, 'num_predict'),
    ('ollama', {}, 18000, 18000, 'num_predict'),
])
def test_planning_freezes_exact_effective_user_limit(tmp_path, provider, params, limit, expected, key):
    with Store(tmp_path, create=True, test_mode=True) as store:
        j = journal(store, limit)
        model = Scripted(provider)
        cfg = Config(provider, '', 'test', '', 3, dict(params), store.directory)
        assert dispatch(JobCalls(j, model, cfg, False)) == {'title': '[FAKE] 过桥'}
        assert model.calls[0][1] == {'model': 'test', key: expected}
        manifest = json.loads(store.connection.execute('SELECT manifest_json FROM task_calls').fetchone()[0])
        assert manifest['settings']['params'] == {key: expected} and cfg.params == params


@pytest.mark.parametrize('old_limit,original_budget', [(10240, 18000), (None, 14000)])
def test_frozen_plan_retry_survives_budget_increase_without_capping_new_steps(tmp_path, old_limit, original_budget):
    with Store(tmp_path, create=True, test_mode=True) as store:
        j = journal(store, original_budget)
        model = Scripted('offline-plan', fail_first=True)
        # Recreate the previous planner's implicit 10240-token manifest.
        cfg = Config(model.name, '', 'test', '', 3, {'max_tokens': old_limit} if old_limit else {}, store.directory)
        with pytest.raises(JobPaused):
            dispatch(JobCalls(j, model, cfg, False))
        cfg.params = {}
        raise_context_limits(store, j.id, context_char_limit=100000, output_limit=24000)
        calls = JobCalls(j, model, cfg, True)
        assert dispatch(calls)['title'] == '[FAKE] 过桥'
        assert dispatch(calls, 'sixstep:book_outline:next')['title'] == '[FAKE] 过桥'
        assert model.calls[0] == model.calls[1]
        assert model.calls[1][1]['max_tokens'] == (old_limit or original_budget)
        assert model.calls[2][1]['max_tokens'] == 24000 and cfg.params == {}
        tasks = store.connection.execute('SELECT id,retry_of,manifest_id FROM task_calls ORDER BY rowid').fetchall()
        assert tasks[0][0] == tasks[1][1] and tasks[0][2] == tasks[1][2] != tasks[2][2]
