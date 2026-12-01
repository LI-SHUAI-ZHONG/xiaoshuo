
"""Persistent design and writing workflow over the M5–M8 services."""
from dataclasses import asdict
import json
from typing import Callable

from nw.acceptance import accept_batch
from nw.call_budget import extend_budget
from nw.call_control import check_test_provider, execution_lock, model_settings
from nw.config import Config
from nw.llm.base import LLMProvider
from nw.materials.scoped import precheck_scope, review_scope
from nw.novel_calls import JobCalls, call_id
from nw.novel_scene import scene_delta
from nw.novel_store import (JobPaused, JobRef, JobRequest, JobResult, Journal, cancel_job, checkpoint_input,
                            job_row, retire_legacy_design, show_job, start_job)
from nw.store import Store, now
from nw.story_models import AcceptanceRequest, StateDelta
from nw.task_models import canonical

__all__ = ['JobRef', 'JobRequest', 'JobResult', 'cancel_job', 'resume_job', 'show_job', 'start_job']

Decision = Callable[[str, dict], dict | None]
TERMINAL = frozenset({'DONE', 'CANCELLED', 'REJECTED', 'STALE'})


def _routing_identity(settings: dict, config: Config) -> dict:
    """Window declarations guide local checks; only route/sampling changes break a frozen job."""
    base = {key: getattr(config, key) for key in ('provider', 'base_url', 'model', 'api_key_env', 'timeout', 'params')}
    stages = {}
    for stage, spec in settings.get('stage_models', {}).items():
        if not isinstance(spec, dict):
            stages[stage] = spec
            continue
        route = {key: value for key, value in spec.items() if key != 'context_window_tokens'}
        if route != base:
            stages[stage] = route
    return {**{key: value for key, value in settings.items() if key not in ('stage_models', 'context_window_tokens')},
            'stage_models': stages}


def _freeze_model(journal: Journal, settings: dict, config: Config) -> None:
    with journal.store.connection:
        journal.store.connection.execute('BEGIN IMMEDIATE')
        journal.check_active('model', check_head=False)
        row = job_row(journal.store, journal.id)
        frozen = canonical(settings)
        if row['model_json'] is None:
            journal.store.connection.execute('UPDATE novel_jobs SET model_json=? WHERE id=?', (frozen, journal.id))
        elif (row['model_json'] != frozen and
              _routing_identity(json.loads(row['model_json']), config) != _routing_identity(settings, config)):
            raise JobPaused('BLOCKED', row['step_key'], 'CONFIG_CHANGED: restore the original model settings')


def resume_job(store: Store, job_id: str, provider: LLMProvider, config: Config,
               decision: Decision | None = None, retry_failed: bool = False, *,
               max_calls: int | None = None, max_cost: str | None = None) -> JobResult:
    initial = show_job(store, job_id)
    if initial.status in TERMINAL:
        return initial
    check_test_provider(store, provider)
    if provider.name != config.provider:
        raise ValueError('Model provider must match the job configuration')
    with execution_lock(store, f'novel:{job_id}') as acquired:
        if not acquired:
            return JobResult(job_id, 'RUNNING', initial.step, reason='Another process holds the job')
        if job_row(store, job_id)['status'] in TERMINAL:
            return show_job(store, job_id)
        if retire_legacy_design(store, job_id):
            return show_job(store, job_id)
        journal = Journal(store, job_id)
        calls = JobCalls(journal, provider, config, retry_failed)
        used_choice = False

        def decide(key: str, payload: dict) -> dict | None:
            nonlocal used_choice
            if decision is None or used_choice:
                return None
            choice = decision(key, payload)
            used_choice = choice is not None
            return choice

        try:
            frozen_model = model_settings(provider, config.model, config.params, 'novel-job-v1')
            if config.stage_models:
                frozen_model = {**frozen_model, 'stage_models': config.stage_models}
            _freeze_model(journal, frozen_model, config)
            extend_budget(store, job_id, max_calls, max_cost)
            journal.move('RUNNING', initial.step)
            if journal.request['mode'] == 'design':
                return _design(calls, decide)
            return _write_batch(calls, decide)
        except JobPaused as stop:
            return journal.move(stop.status, stop.step, str(stop), **stop.outputs)
        except ValueError as exc:
            reason = str(exc)
            status = 'STALE' if reason.startswith('STALE_') else 'BLOCKED'
            return journal.move(status, journal.current_step or initial.step, reason)


def _design(calls: JobCalls, decide: Decision) -> JobResult:
    journal = calls.journal
    from nw.workflow_v2 import run_six_step_design
    result = run_six_step_design(calls, decide)
    scope = journal.request.get('design_scope', 'book')
    journal.check_active(f'sixstep:{scope}:done')
    return journal.move('DONE', f'sixstep:{scope}:done', **result)


def _write_batch(calls: JobCalls, decide: Decision) -> JobResult:
    j = calls.journal
    scenes = j.request['scene_ids']
    if not j.store.require_project_card:
        precheck_scope(j.store, scenes, j.head)
    deltas = []
    chain = ()
    for scene in scenes:
        delta = scene_delta(calls, scene, chain, decide)
        deltas.append(delta)
        chain = (*chain, (delta.id, delta.sha256))
    scoped = None if j.store.require_project_card else review_scope(calls.for_stage('scope_review'), deltas)
    gate = 'batch:confirm'
    previews = [_preview(j, scene, delta) for scene, delta in zip(scenes, deltas, strict=True)]

    def check_choice(choice: dict) -> None:
        if 'scene_id' in choice and (choice['action'] != 'reject' or choice['scene_id'] not in scenes):
            raise ValueError('Reject a scene from this batch or reject the whole batch')

    choice = j.gate(gate, {'scenes': previews, 'head': asdict(j.head),
                         **({'material_scope_review': scoped} if scoped else {})}, decide,
                    {'accept': 'novel_confirm', 'reject': 'novel_reject'}, check_choice)
    if choice['action'] == 'reject':
        rejected = choice.get('scene_id')
        stale = scenes[scenes.index(rejected) + 1:] if rejected else scenes
        with j.store.connection:
            j.store.connection.execute('BEGIN IMMEDIATE')
            j.check_active(gate)
            for scene in stale:
                prefix = f'scene:{scene}:'
                j.store.connection.execute("""UPDATE novel_steps SET status='STALE'
                    WHERE job_id=? AND substr(step_key,1,length(?))=?""", (j.id, prefix, prefix))
            j.store.connection.execute(
                "UPDATE novel_jobs SET status='REJECTED',step_key=?,reason='BATCH_REJECTED',output_json=? WHERE id=?",
                (gate, canonical({'rejected_scene': rejected, 'stale_scenes': stale}), j.id))
        return show_job(j.store, j.id)
    requests = _acceptance_requests(j, scenes, deltas, choice['reason'])
    key = 'batch:accept'
    commit = f'novel:{j.id}'
    expected = checkpoint_input(requests, j.head, commit)
    row = j.latest(key)
    if row is None:
        row = j.reserve(key, expected)
    accept_batch(j.store, requests, j.head, commit, checkpoint=(j.id, key, row['attempt']))
    return show_job(j.store, j.id)


def _preview(j: Journal, scene: str, delta: StateDelta) -> dict:
    checks = j.latest(f'scene:{scene}:check')['output']
    return {'scene_id': scene, 'draft': asdict(j.store.get('draft', delta.draft_id)),
            'delta_id': delta.id, 'manifest_id': delta.manifest_id, 'delta_sha256': delta.sha256,
            'operations': delta.operations, **checks}


def _acceptance_requests(j: Journal, scenes: list[str], deltas: list[StateDelta],
                         reason: str) -> list[AcceptanceRequest]:
    requests = []
    with j.store.connection:
        j.store.connection.execute('BEGIN IMMEDIATE')
        j.check_active('batch:accept')
        for scene, delta in zip(scenes, deltas, strict=True):
            fields = {'branch_id': j.head.branch_id, 'scene_id': scene, 'draft_id': delta.draft_id,
                      'delta_id': delta.id, 'manifest_id': delta.manifest_id}
            ident = call_id(j.id, f'accept:{scene}', 1)
            j.store.connection.execute('INSERT INTO story_decisions VALUES (?,?,?,?,?) ON CONFLICT(id) DO NOTHING',
                                       (ident, 'accept', canonical(fields), reason, now()))
            requests.append(AcceptanceRequest(**fields, decision_id=ident))
    return requests
