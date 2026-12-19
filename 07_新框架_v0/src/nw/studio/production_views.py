"""Read-only production snapshots and exports from actual persisted artifacts."""
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Any

from nw import story_order
from nw.book_directions import AUTO_PROPOSAL
from nw.book_direction_flow import (CONFIRM as DIRECTION_CONFIRM, GATE_KIND as DIRECTION_GATE,
                                    LABEL as DIRECTION_LABEL, PROPOSE as DIRECTION_PROPOSE)
from nw.length_plan import count_words
from nw.length_settings import saved_brief_length
from nw.materials.phase_routes import POLICY
from nw.novel_flow import TERMINAL
from nw.novel_store import show_job
from nw.project_card import PENDING_PROJECT_CARD, project_card_receipt, save_project_card
from nw.project_paths import BOOK_EXPORT_DIRECTORY
from nw.studio.api import STAGE_LABELS
from nw.studio.production_inputs import SLOTS
from nw.studio.production_design import next_design
from nw.studio.production_plans import (
    design_gate_name, design_label, opening_nodes, opening_step, saved_cards, volume_nodes, volume_part,
)
from nw.workflow_v2 import STEP_LABELS_ZH, six_step_overview


def _legacy_planning(job: dict) -> bool:
    return str(job.get('step') or '').startswith('plan:') or any(
        row['step_key'].startswith('plan:') for row in job['outputs'].get('steps', ())
    )


def _workflow_step(key: str | None) -> str | None:
    if key in (DIRECTION_PROPOSE, DIRECTION_CONFIRM, AUTO_PROPOSAL):
        return 'book_outline'
    if not key:
        return None
    if key.startswith('sixstep:'):
        stage = key.split(':')[1]
        return stage if stage in STEP_LABELS_ZH else None
    if key.startswith('batch:'):
        return 'review_and_update'
    if key.startswith('scene:'):
        return 'draft_chapter' if key.split(':')[2:3] in (['freeze'], ['write']) else 'review_and_update'
    return None


class ProductionViews:
    @staticmethod
    def call_logs(store: Any, *, limit: int = 100) -> list[dict]:
        labels = {row['task_id']: design_label(row['step_key']) or STEP_LABELS_ZH.get(_workflow_step(row['step_key']))
                  for row in store.connection.execute('''
                      SELECT step_key, COALESCE(json_extract(output_json,'$.task_id'),
                              json_extract(input_json,'$.request.id')) AS task_id
                      FROM novel_steps WHERE step_key LIKE 'sixstep:book_outline%'
                          OR step_key LIKE 'sixstep:story_cards%'
                          OR step_key LIKE 'sixstep:volume_outline%'
                  ''') if row['task_id']}
        calls = [dict(row) for row in store.connection.execute('''SELECT t.id,t.kind,t.status,t.validation,
            t.started_at,t.ended_at,t.usage_json,t.reason,json_extract(t.manifest_json,'$.settings.model') AS model,
            json_extract(m.package_json,'$.study_input.stage') AS stage FROM task_calls t
            JOIN input_manifests m ON m.id=t.manifest_id ORDER BY t.rowid DESC LIMIT ?''', (limit,))]
        calls.extend({**dict(row), 'status': row['finish_reason'] if row['ended_at'] else 'RUNNING',
                      'validation': None, 'reason': None} for row in store.connection.execute('''
            SELECT id,kind,model,started_at,ended_at,usage_json,finish_reason FROM runs ORDER BY rowid DESC LIMIT ?''', (limit,)))
        logs = []
        for row in calls:
            usage = json.loads(row.pop('usage_json'))
            row['usage'] = usage
            end = datetime.fromisoformat(row['ended_at']) if row['ended_at'] else datetime.now(timezone.utc)
            elapsed = max(0, round((end - datetime.fromisoformat(row['started_at'])).total_seconds(), 1))
            row['elapsed_seconds'] = elapsed
            label = labels.get(row['id']) or (
                '小说立项书' if row['kind'] == 'book_directions'
                else STAGE_LABELS.get(row.get('stage'), {}).get('zh', row['kind']))
            row['label'] = label
            tokens = {key: usage[key] for key in ('total_tokens', 'input_tokens', 'output_tokens', 'prompt_tokens',
                                                 'completion_tokens', 'eval_count', 'prompt_eval_count') if key in usage}
            summary = f"{label} · {row['model'] or '模型未记录'} · {elapsed}s · {row['status']}"
            if tokens:
                summary += ' · ' + ' / '.join(f'{key}={value}' for key, value in tokens.items())
            logs.append({'ts': row['started_at'], 'kind': row['kind'], 'summary': summary, 'ref': row})
        return sorted(logs, key=lambda row: row['ts'])[-limit:]

    def _repo_writable(self) -> bool:
        repo = getattr(self.studio, 'repository_sync', None)
        if not repo or not repo.enabled:
            return True
        return not (repo._draining or repo.restore_required or repo.check_running_source())

    def _wake_repo(self) -> None:
        repo = getattr(self.studio, 'repository_sync', None)
        if repo and repo.enabled:
            repo._wake.set()

    def list(self, status: str = '') -> dict:
        known = {row['project_dir'] for row in self.db.list()}
        discovered = False
        if self._repo_writable():
            for project in self.studio.list_projects():
                if project['dir_name'] in known or project.get('error'):
                    continue
                wizard = {field: [] for field in SLOTS.values()}
                wizard.update(title=project['name'], idea=(project.get('latest_brief') or {}).get('text', ''),
                              constraints=(project.get('latest_brief') or {}).get('constraints', ''),
                              choices=[], author_references=[], upgrade_snapshot={'items': []}, imported=True)
                try:
                    wizard.update(saved_brief_length(wizard['idea']))
                except ValueError:
                    pass  # Handwritten legacy Briefs can contain free-form length preferences.
                if not self.db.add(project['id'], project['dir_name'], project['name'], wizard):
                    continue
                jobs = self.studio.project_overview(project['dir_name']).get('jobs', [])
                self.db.update(project['id'], status='writing', job_id=jobs[0]['id'] if jobs else None)
                self.db.event(project['id'], 'import', '已连接现有工作流项目。原始 Brief 和正文保持原样。')
                discovered = True
            if discovered:
                self._wake_repo()
        items = []
        for row in self.db.list(status):
            try:
                progress = self.progress(row['id'], include_logs=False)
                row.update(words=progress['words'], progress=progress['progress'], pending_gates=len(progress['gates']),
                           current_step=progress['current_step'])
            except (ValueError, FileNotFoundError) as exc:
                row['error'] = str(exc)
            items.append(row)
        return {'novels': items}

    def gates(self, ident: str) -> dict:
        novel = self.db.get(ident)
        with self.open_store(novel) as store:
            rows = store.connection.execute("SELECT id,branch_id FROM novel_jobs WHERE status='WAITING' ORDER BY rowid").fetchall()
            result = []
            for row in rows:
                job = show_job(store, row['id'])
                gate = job.outputs.get('gate')
                if gate and not _legacy_planning(asdict(job)):
                    design = design_gate_name(gate, job.outputs.get('steps', []))
                    summary = (f'{design}待确认' if design else
                               '立项书待确认' if gate.get('kind') == DIRECTION_GATE else
                               '章节卡待确认' if gate.get('kind') == 'chapter_card_approval' else
                               '卷纲待确认' if gate.get('scope') == 'volume' else
                               '核心设定变化需确认' if 'core' in str(job.step) else '本章定稿与卡片更新待确认')
                    if type(index := gate.get('chapter_index')) is int:
                        summary = f'第 {index} 章 · {summary}'
                    # The original token is tied to the exact gate payload. Attach previews separately.
                    cards = (saved_cards(store, job.id, 'story_cards')
                             if gate.get('kind') == 'story_cards_approval' else [])
                    result.append({'id': gate['token'], 'job_id': job.id, 'step': job.step, 'token': gate['token'],
                                   **({'artifacts': {'members': cards}} if cards else {}),
                                   **({'design': design} if design else {}),
                                   'branch_id': row['branch_id'],
                                   'actions': gate['actions'], 'target': gate,
                                   'summary': summary})
        return {'gates': result}

    @staticmethod
    def _direction_node(job: dict, row: dict | None) -> dict:
        target = json.loads(row['input_json']) if row else {}
        choice = json.loads(row['output_json']).get('choice', {}) if row else {}
        selected = choice.get('root') if choice.get('action') == 'approve' else None
        if selected or choice.get('action') == 'reject':
            status = 'done' if selected else 'rejected'
        elif job['status'] in ('BLOCKED', 'STALE', 'CANCELLED'):
            status = 'blocked'
        elif target:
            status = 'waiting'
        else:
            status = 'running' if job['status'] == 'RUNNING' else 'pending'
        return {'id': f"{job['id']}:book:direction", 'job_id': job['id'], 'scope': 'book',
                'kind': 'book_direction', 'label': DIRECTION_LABEL, 'status': status,
                'output': {'candidates': target.get('candidates', []), 'selected_id': selected}, 'children': []}

    def progress(self, ident: str, *, include_logs: bool = True) -> dict:
        novel = self.db.get(ident)
        project = self.project(novel)
        branch = novel.get('current_branch', 'main')
        upcoming = None
        can_plan_volume = False
        route = None
        gateway_timeout = False
        awaiting_card = PENDING_PROJECT_CARD in novel['wizard']
        card_receipt = None
        card_error = None
        with self.open_store(novel) as store:
            if awaiting_card and novel['wizard'][PENDING_PROJECT_CARD]:
                try:
                    receipt = project_card_receipt(store)
                    if receipt['sha256'] != novel['wizard'][PENDING_PROJECT_CARD]:
                        raise ValueError('PROJECT_CARD_REQUIRED: 项目卡已经变化，请重新保存')
                    card_receipt = receipt
                except ValueError as exc:
                    card_error = str(exc)
            job = asdict(show_job(store, novel['job_id'])) if novel['job_id'] else None
            if job and job['status'] == 'BLOCKED' and (task_id := job['outputs'].get('task_id')):
                response = store.connection.execute(
                    """SELECT json_extract(raw_json,'$.http_status') FROM task_calls
                       WHERE id=? AND budget_id=? AND finish_reason='error'""",
                    (task_id, job['id']),
                ).fetchone()
                gateway_timeout = bool(response and response[0] == 504)
            model_logs = self.call_logs(store) if include_logs else []
            rows = store.connection.execute('SELECT id,request_json,status FROM novel_jobs ORDER BY rowid').fetchall()
            job_requests = {row['id']: json.loads(row['request_json']) for row in rows}
            checkpoints = {(row['job_id'], row['step_key']): dict(row) for row in store.connection.execute(
                'SELECT job_id,step_key,input_json,output_json FROM novel_steps WHERE step_key=?',
                (DIRECTION_CONFIRM,))}
            if not awaiting_card and project['managed_story'] and novel['status'] != 'done' and (
                not job or job['status'] in TERMINAL or _legacy_planning(job)
            ):
                route = self._job_route(novel, project, store, {})
                if route['mode'] == 'design':
                    upcoming = next_design(store, branch)
                    can_plan_volume = upcoming['scope'] != 'book'
            continuation = None
            serial_health_summary = None
            evolution_alerts_count = 0
            if include_logs:
                from nw.studio.continuation_views import continuation_signal
                continuation = continuation_signal(novel, store, upcoming)
                try:
                    from nw.craft_evolution import list_promotion_proposals
                    from nw.craft_specs import load_all_craft_specs
                    from nw.serial_health import build_serial_health_board
                    branch_cur = novel.get('current_branch', 'main')
                    specs_cur = load_all_craft_specs(store, wizard=novel['wizard'])
                    tw_cur = novel['wizard'].get('target_words') if isinstance(novel['wizard'].get('target_words'), int) else None
                    sb = build_serial_health_board(store, branch=branch_cur, plot_spec=specs_cur.get('plot_pacing'), target_words=tw_cur)
                    serial_health_summary = {
                        'status': sb['status'],
                        'rhythm_debt_score': sb['rhythm_debt_score'],
                        'latest_chapter': sb['latest_chapter'],
                        'corrections': sb['next_chapter_corrections'][:3],
                    }
                    evolution_alerts_count = len(list_promotion_proposals(store, branch=branch_cur, min_count=3))
                except Exception:
                    pass
            reviews = {scene['id']: self.review_for_draft(store, scene['id'], scene['latest_draft_id'])
                       for scene in project['scenes'] if scene['latest_draft_id']}
            words = 0
            for scene in project['scenes']:
                draft_id = scene['accepted_draft_id'] or scene['latest_draft_id']
                if draft_id and scene['in_branch_manuscript']:
                    words += count_words(store.get('draft', draft_id).text)
            jobs_by_id = {row['id']: row for row in project['jobs']}
            design_jobs = [jobs_by_id.get(row['id']) or asdict(show_job(store, row['id']))
                           for row in reversed(rows)
                           if job_requests.get(row['id'], {}).get('mode') == 'design']
            snapshots = {(row['id'], stage): saved_cards(store, row['id'], stage)
                         for row in design_jobs if job_requests[row['id']].get('design_scope') == 'book'
                         for stage in ('book_outline', 'story_cards')}
            # During confirmation the job may contain only a gate. The final volume
            # preserves the disclosure plan that a later chapter batch doesn't repeat.
            for row in design_jobs:
                if (job_requests[row['id']].get('design_scope') in ('book', 'volume')
                        and not row['outputs'].get('volume_outline')):
                    snapshots[row['id'], 'volume_outline'] = [
                        c for c in saved_cards(store, row['id'], 'volume_outline') if c['kind'] == 'volume']
            plan_results = {
                row['id']: json.loads(row['result_json']) for row in store.connection.execute('''
                    SELECT t.id,t.result_json FROM task_calls t JOIN input_manifests m ON m.id=t.manifest_id
                    WHERE t.validation='VALID' AND (m.id LIKE 'sixstep:%' OR t.kind='book_directions')
                ''')
            }
        tree = []
        current_branch = novel.get('current_branch', 'main')
        visible_branches = {'main'} if current_branch == 'main' else {'main', current_branch}
        for job_row in design_jobs:
            request = job_requests.get(job_row['id'], {})
            if (job_row.get('branch_id') or request.get('branch_id', 'main')) not in visible_branches:
                continue
            scope = request.get('design_scope', 'chapter')
            group = {'book': '开书设计', 'volume': '卷纲设计', 'chapter': '章节卡设计'}
            if _legacy_planning(job_row):
                tree.append({'id': f"{job_row['id']}:archive", 'label': '旧版规划记录',
                             'status': 'archived', 'children': []})
                continue
            stages = {
                'book': ('book_outline', 'story_cards', 'volume_outline', 'chapter_card'),
                'volume': ('volume_outline',), 'chapter': ('chapter_card',),
            }.get(scope, ('chapter_card',))
            retry = request.get('governance_inputs', {}).get('resume_approved_outline', {})
            if scope == 'book' and retry.get('enabled') is True:
                stages = stages[1:]
                group['book'] = '重做人物大纲与世界发展'
            six_nodes = []
            if scope == 'chapter':
                # A later chapter batch can need a new allocation from the approved volume.
                six_nodes.extend(volume_nodes(job_row, job_row['outputs'].get('steps', []), plan_results))
            if scope == 'book' and request.get('direction_review'):
                dir_node = self._direction_node(job_row, checkpoints.get((job_row['id'], DIRECTION_CONFIRM)))
                dir_node['label'] = '立项书 · 选定全书方向'
                six_nodes.append(dir_node)
            elif scope == 'book':
                auto = next((row for row in reversed(job_row['outputs'].get('steps', ()))
                             if row['step_key'] == AUTO_PROPOSAL), None)
                if auto:
                    proposal = (plan_results.get(auto['output'].get('task_id')) or {}).get('text')
                    six_nodes.append({'id': f"{job_row['id']}:book:proposal", 'stage': 'book_outline',
                                      'label': design_label(AUTO_PROPOSAL), 'scope': scope, 'children': [],
                                      'status': 'done' if proposal else job_row['status'].lower(),
                                      'output': {'proposal': proposal} if proposal else None})
            for stage in stages:
                stage_steps = [row for row in job_row['outputs'].get('steps', ())
                               if _workflow_step(row['step_key']) == stage and row['step_key'].startswith('sixstep:')]
                card = job_row['outputs'].get(stage)
                members = snapshots.get((job_row['id'], stage)) or (
                    [card] if isinstance(card, dict) and 'kind' in card else [])
                if stage == 'book_outline':
                    book = next((m for m in members if m['kind'] == 'plot'), None)
                    six_nodes.extend(opening_nodes(job_row, stage_steps, book, plan_results))
                    stage_steps = [row for row in stage_steps if not opening_step(row['step_key'])]
                if stage == 'volume_outline':
                    six_nodes.extend(volume_nodes(job_row, stage_steps, plan_results))
                    stage_steps = [row for row in stage_steps if not volume_part(row['step_key'])]
                output = {'members': members} if members else None
                # The first batch, a review or an allocation alone is never a completed volume.
                if output is None and stage != 'volume_outline':
                    for row in reversed(stage_steps):
                        parsed = plan_results.get(row['output'].get('task_id'))
                        if not isinstance(parsed, dict) or 'kb_query' in parsed:
                            continue
                        if stage == 'story_cards':
                            if row['step_key'].startswith(story_order.DEVELOPMENT):
                                # Wait for the update to be merged with the original cards.
                                continue
                            output = {'members': [{'kind': kind, 'body': body}
                                                  for kind in ('world', 'character')
                                                  for body in parsed.get(f'{kind}_cards', ())]}
                        else:
                            kind = {'book_outline': 'plot', 'chapter_card': 'chapter'}[stage]
                            output = {'members': [{'kind': kind, 'body': parsed}]}
                        break
                job_status = job_row['status']
                state = 'done' if job_status == 'DONE' or output else 'pending'
                current = job_row.get('step') or ''
                if (current.startswith('sixstep:') and _workflow_step(current) == stage
                        and not opening_step(current) and not volume_part(current)
                        and job_status in ('BLOCKED', 'WAITING', 'REJECTED')):
                    state = job_status.lower()
                elif stage_steps and stage_steps[-1]['status'] == 'STARTED' and job_status == 'RUNNING':
                    state = 'running'
                stage_label = STEP_LABELS_ZH[stage]
                if stage == 'story_cards' and stage_steps and not any(
                        row['step_key'].startswith(story_order.DEVELOPMENT) for row in stage_steps):
                    stage_label = '2. 世界卡和人物卡'
                six_nodes.append({'id': f"{job_row['id']}:{stage}", 'stage': stage, 'label': stage_label,
                                  'status': state, 'scope': scope, 'output': output, 'children': []})
            tree.append({'id': f"{job_row['id']}:{scope}", 'label': group.get(scope, '章节卡设计'),
                         'scope': scope, 'status': job_row['status'].lower(), 'children': six_nodes})
        for chapter in project['chapters']:
            children = []
            chapter_scenes = [row for row in project['scenes'] if row['chapter_id'] == chapter['id']]
            visible_scenes = [row for row in chapter_scenes if row['in_branch_workbench']]
            if chapter_scenes and not visible_scenes:
                continue
            for scene in visible_scenes:
                review = reviews.get(scene['id'])
                reviewed = bool(review and review['result'].get('recommendation') == 'pass')
                accepted_current = bool(scene['accepted_draft_id'] and
                                        scene['accepted_draft_id'] == scene['latest_draft_id'])
                current = bool(job and scene['id'] in str(job.get('step')) and job['status'] == 'RUNNING')
                children.append({'id': scene['id'], 'scene_id': scene['id'],
                    'label': f"场{scene['index']} · {scene.get('title') or scene['card'].get('title') or '场景'}",
                    'status': 'done' if accepted_current else 'running' if current else 'pending',
                    'draft_id': scene['latest_draft_id'], 'accepted_draft_id': scene['accepted_draft_id'],
                    'segments': {'write': bool(scene['latest_draft_id']), 'review': reviewed,
                                 'accept': accepted_current}, 'children': []})
            tree.append({'id': chapter['id'], 'label': f"第{chapter['index']}章 · {chapter['title']}",
                         'status': 'done' if children and all(row['status'] == 'done' for row in children) else 'pending',
                         'children': children})
        leaves = [child for node in tree for child in node['children']]
        percentage = round(100 * sum(row['status'] == 'done' for row in leaves) / len(leaves)) if leaves else 0
        if novel['status'] != 'done':
            percentage = min(99, percentage)
        runtime = novel['runtime_status']
        if job and runtime not in ('CONFIG_REQUIRED', 'PAUSED', 'PAUSING', 'BLOCKED') and not (
            runtime == 'RUNNING' and job['status'] == 'READY'
        ):
            runtime = job['status']
        gates = [gate for gate in self.gates(ident)['gates'] if gate['branch_id'] == branch]
        next_action = {'kind': 'run', 'label': '继续制作'}
        active_key = job.get('step') if job else None
        if job and runtime == 'RUNNING' and job['outputs'].get('steps'):
            active_key = job['outputs']['steps'][-1]['step_key']
        active_stage = _workflow_step(active_key)
        if not active_stage and job and not route:
            req = job_requests[job['id']]
            active_stage = (
                {'book': 'book_outline', 'volume': 'volume_outline', 'chapter': 'chapter_card'}.get(req.get('design_scope'))
                if req['mode'] == 'design' else 'draft_chapter' if req['mode'] == 'write' else 'review_and_update'
            )
        if route:
            active_stage = (
                {'book': 'book_outline', 'volume': 'volume_outline', 'chapter': 'chapter_card'}[route['scope']]
                if route['mode'] == 'design' else 'draft_chapter' if route['mode'] == 'write' else 'review_and_update'
            )
            label = upcoming['label'] if upcoming else (
                '开始写正文' if route['mode'] == 'write' else '继续审稿'
            )
            if upcoming and upcoming.get('stage'):
                active_stage = upcoming['stage']
            next_action['label'] = label
        if job and _legacy_planning(job):
            next_action['label'] = '按六步流程继续'
        active_gate = next((gate for gate in gates if job and gate['job_id'] == job['id']), None)
        if awaiting_card:
            runtime = 'PROJECT_CARD_SAVED' if card_receipt else 'PROJECT_CARD_REQUIRED'
            next_action = {'kind': 'project_card', 'label': '查看项目卡保存结果' if card_receipt else '重新保存项目卡'}
        elif novel['status'] == 'done':
            next_action = {'kind': 'none', 'label': '已完稿'}
        elif runtime in ('RUNNING', 'PAUSING'):
            next_action = {'kind': 'none', 'label': '正在制作' if runtime == 'RUNNING' else '正在暂停'}
        elif active_gate and runtime == 'WAITING':
            kind = active_gate['target'].get('kind')
            label = ('确认' + active_gate['design'] if active_gate.get('design') else
                     '选择全书方向' if kind == DIRECTION_GATE else
                     '确认章节卡' if kind == 'chapter_card_approval' else '确认定稿并更新卡片')
            next_action = {'kind': 'confirm', 'label': label, 'gate_id': active_gate['id']}
        elif runtime == 'CONFIG_REQUIRED':
            next_action = {'kind': 'configure', 'label': '配置模型'}
        elif runtime == 'BLOCKED' and not route:
            next_action = {'kind': 'retry', 'label': '重试当前步骤'}
        current_step = (None if route else design_label(active_key)) or STEP_LABELS_ZH.get(active_stage)
        if not route and active_key in (DIRECTION_PROPOSE, DIRECTION_CONFIRM):
            current_step = DIRECTION_LABEL
        logs = self.db.timeline(ident)['events'][-100:] if include_logs else []
        if include_logs:
            logs.extend(model_logs)
            logs.sort(key=lambda row: row['ts'])
        raw_reason = card_error or novel['reason'] or (job.get('reason') if job else None)
        if gateway_timeout and runtime == 'BLOCKED':
            raw_reason = 'MODEL_GATEWAY_TIMEOUT: HTTP 504'
        author_reason = None
        if raw_reason:
            from nw.studio.author_shell import translate_error
            author_reason = translate_error(raw_reason)
        return {'novel_id': ident, 'status': runtime, 'novel_status': novel['status'], 'job': job,
                'branch_id': novel.get('current_branch', 'main'),
                'main_revision': next((row['head_revision'] for row in project['branches'] if row['id'] == 'main'), None),
                'current_step': current_step, 'current_stage': active_stage, 'next_action': next_action,
                **({'project_card': card_receipt} if awaiting_card else {}),
                'progress': percentage, 'tree': tree,
                'creative_workflow': True, 'workflow_policy': POLICY, 'workflow_overview': six_step_overview(),
                'next_design': upcoming, 'can_plan_volume': can_plan_volume,
                **({'continuation': continuation} if continuation is not None else {}),
                **({'serial_health_summary': serial_health_summary} if serial_health_summary is not None else {}),
                'evolution_alerts_count': evolution_alerts_count,
                'gates': gates, 'words': words, 'connection': True,
                'reason': raw_reason,
                **({'author_reason': author_reason} if author_reason is not None else {}),
                'logs': logs[-100:]}

    def continuation(self, ident: str) -> dict:
        from nw.studio.continuation_views import continuation_overview
        return continuation_overview(self, ident)

    def save_chapter_summary(self, ident: str, chapter_idx: int, body: dict) -> dict:
        from nw.studio.continuation_views import save_chapter_summary_record
        return save_chapter_summary_record(self, ident, chapter_idx, body)

    def save_chapter_review(self, ident: str, chapter_idx: int, kind: str, body: dict) -> dict:
        from nw.studio.continuation_views import save_chapter_review_record
        return save_chapter_review_record(self, ident, chapter_idx, kind, body)

    def finish_check(self, ident: str) -> dict:
        from nw.studio.continuation_views import finish_readiness
        return finish_readiness(self, ident)

    def sync_history(self, ident: str) -> None:
        novel = self.db.get(ident)
        with self.open_store(novel) as store:
            call_labels = {}
            for log in self.call_logs(store, limit=10000):
                row = log['ref']
                call_labels[row['id']] = row['label']
                self.db.event(ident, log['kind'], log['summary'], row,
                              dedup=f"{ident}:call:{row['id']}:{row['status']}:{row['validation']}", timestamp=log['ts'])
            for row in store.connection.execute('SELECT id,kind,status,validation,started_at,ended_at,reason FROM task_calls'):
                self.db.event(ident, 'design' if row['kind'] in ('plan', 'material_work') else row['kind'],
                              f"{call_labels.get(row['id'], row['kind'])} · {row['status']} · {row['validation']}", dict(row),
                              dedup=f"{ident}:task:{row['id']}:{row['status']}:{row['validation']}",
                              timestamp=row['ended_at'] or row['started_at'])
            for draft in store.list('draft'):
                self.db.event(ident, 'write', f'草稿 v{draft.version} 已保存',
                              {'scene_id': draft.scene_id, 'draft_id': draft.id, 'version': draft.version},
                              dedup=f'{ident}:draft:{draft.id}', timestamp=draft.created_at)
            for row in store.connection.execute('SELECT * FROM story_decisions'):
                self.db.event(ident, 'confirmation', row['reason'],
                              {'action': row['action'], 'targets': json.loads(row['targets_json'])},
                              dedup=f"{ident}:decision:{row['id']}", timestamp=row['created_at'])

    def timeline(self, ident: str) -> dict:
        if self._repo_writable():
            self.sync_history(ident)
            self._wake_repo()
        return self.db.timeline(ident)

    def quality(self, ident: str, scene: str = '') -> dict:
        novel = self.db.get(ident)
        project = self.project(novel)
        if not scene:
            scene = next((row['id'] for row in project['scenes'] if row['in_branch_workbench']), '')
        result = {'scene_id': scene or None, 'review': None, 'guards': [], 'materials': [], 'metrics': {}}
        with self.open_store(novel) as store:
            if novel['job_id']:
                job = show_job(store, novel['job_id'])
                if (job.status == 'BLOCKED' and job.reason != 'AUTHOR_PAUSED'
                        and (not scene or scene in str(job.step))
                        and not _legacy_planning(asdict(job))):
                    result['guards'].append({'kind': 'step_guard', 'detail': job.reason, 'severity': 'error'})
            if scene:
                store.get('scene', scene)
                runs = [run for run in store.list('run') if run.scene_id == scene]
                drafts = store.drafts(scene)
                scene_row = next(row for row in project['scenes'] if row['id'] == scene)
                from nw.studio.cast_view import scene_cast_view
                if cast := scene_cast_view(store, scene_row):
                    result['cast'] = cast
                draft_id = scene_row['latest_draft_id']
                accepted_id = scene_row['accepted_draft_id']
                draft_obj = store.get('draft', draft_id) if draft_id else None
                draft_run = store.get('run', draft_obj.run_id) if draft_obj else None
                is_manual = bool(draft_run and draft_run.provider == 'author')
                review = self.review_for_draft(store, scene, draft_id) if draft_id else None
                if review:
                    result['review'] = {**review['result'], 'draft_id': draft_id, 'run_id': review['run_id']}
                    result['materials'] = review['result'].get('material_checks', [])
                    if review['result'].get('length_feedback'):
                        result['length_feedback'] = review['result']['length_feedback']
                    if review['result'].get('chapter_break'):
                        result['chapter_break'] = review['result']['chapter_break']
                # State extraction and fact review for the active draft.
                delta_info = None
                fact_findings: list[dict] = []
                if draft_id:
                    branch_id = novel.get('current_branch', 'main')
                    drow = store.connection.execute(
                        'SELECT id FROM state_deltas WHERE draft_id=? AND branch_id=? ORDER BY rowid DESC LIMIT 1',
                        (draft_id, branch_id),
                    ).fetchone()
                    if drow:
                        from nw.story_delta import check_delta, read_delta
                        delta_obj = read_delta(store, drow['id'])
                        fact_findings = [asdict(f) for f in check_delta(store, delta_obj)]
                        delta_info = {
                            'id': delta_obj.id,
                            'draft_id': delta_obj.draft_id,
                            'manifest_id': delta_obj.manifest_id,
                            'branch_id': delta_obj.branch_id,
                            'base_revision': delta_obj.base_revision,
                            'operations': list(delta_obj.operations),
                            'world_operations': [op for op in delta_obj.operations if op.get('holder') == 'WORLD'],
                            'character_operations': [op for op in delta_obj.operations if op.get('holder') != 'WORLD'],
                        }
                result['delta'] = delta_info
                result['fact_findings'] = fact_findings
                # 15 Writing contract: upstream 09/12/13/14 handoff summary + genre 15–17 focuses.
                card_body = dict(scene_row.get('card') or {})
                story_meta = card_body.get('story') if isinstance(card_body.get('story'), dict) else {}
                scene_ref = story_meta.get('scene_ref') if isinstance(story_meta.get('scene_ref'), dict) else None
                if scene_ref and scene_ref.get('card_id') and scene_ref.get('version'):
                    try:
                        from nw.cards import read_card
                        from nw.story_models import CardRef
                        resolved = read_card(store, CardRef(str(scene_ref['card_id']), int(scene_ref['version'])))
                        if isinstance(resolved, dict) and isinstance(resolved.get('body'), dict):
                            card_body = {**card_body, **resolved['body']}
                    except Exception:
                        pass
                from nw.studio.craft_materials import craft_profile_for_types
                try:
                    cprof = craft_profile_for_types(novel['wizard'].get('genre_ids') or ())
                except ValueError:
                    cprof = craft_profile_for_types(())
                result['writing_contract'] = {
                    'title': card_body.get('title', ''),
                    'pov': card_body.get('pov', ''),
                    'time_and_span': card_body.get('time_and_span', ''),
                    'location': card_body.get('location', ''),
                    'goal': card_body.get('goal', ''),
                    'conflict': card_body.get('conflict', ''),
                    'chapter_synopsis': card_body.get('chapter_synopsis', ''),
                    'plot_beats': list(card_body.get('plot_beats', ())) if isinstance(card_body.get('plot_beats'), list) else [],
                    'arc_beat': card_body.get('arc_beat', ''),
                    'allowed_disclosure': card_body.get('allowed_disclosure', ''),
                    'characters': list(card_body.get('characters', ())) if isinstance(card_body.get('characters'), list) else [],
                    'writer_review_focus': cprof['craft_profile']['writer_review_focus'],
                    'acceptance_focus': cprof['craft_profile']['acceptance_focus'],
                }
                # Writing and review status for this scene.
                rec = review['result'].get('recommendation') if review else None
                hard_count = sum(1 for f in fact_findings if f.get('severity') == 'hard')
                is_accepted = bool(draft_id and accepted_id == draft_id)
                if not draft_id:
                    stage_label = '待写正文'
                elif is_accepted:
                    stage_label = '已定稿入库'
                elif is_manual and not review:
                    stage_label = '手动修改待审稿'
                elif not review:
                    stage_label = '待独立审稿'
                elif rec != 'pass':
                    stage_label = '审稿要求修订'
                elif not delta_info:
                    stage_label = '审稿通过，待更新状态'
                elif hard_count:
                    stage_label = f'事实复核受阻（{hard_count} 项硬问题）'
                else:
                    stage_label = '待确认定稿与状态更新'
                result['draft_status'] = {
                    'draft_id': draft_id,
                    'accepted_draft_id': accepted_id,
                    'is_accepted': is_accepted,
                    'is_manual': is_manual,
                    'needs_review': bool(draft_id and not is_accepted and rec != 'pass'),
                    'review_recommendation': rec,
                    'has_delta': bool(delta_info),
                    'hard_findings_count': hard_count,
                    'stage_label': stage_label,
                }
                result['draft_id'] = draft_id
                from nw.cold_read import cold_read_summary
                result['cold_read'] = cold_read_summary(
                    store, scene_id=scene, draft_id=draft_id, chapter_index=scene_row.get('chapter_index'),
                )
                # Lens 0 (0-Token Pre-Review Gate) + Explicit Soft Overrides + 3-Second Unified Author Review View
                branch_cur = novel.get('current_branch', 'main')
                pre_review = None
                if draft_obj and (draft_obj.text or '').strip():
                    from nw.pre_review_gate import run_pre_review_gate
                    pre_review = run_pre_review_gate(store, scene, draft_obj.text, branch=branch_cur)
                from nw.override_ledger import OVERRIDE_RATIONALE_TAGS, list_overrides
                from nw.studio.author_shell import build_unified_review_view
                scene_overrides = list_overrides(store, branch_id=branch_cur, scene_id=scene, status='active', limit=30)
                result['pre_review'] = pre_review
                result['overrides'] = scene_overrides
                result['override_rationale_tags'] = OVERRIDE_RATIONALE_TAGS
                result['author_review_view'] = build_unified_review_view(
                    pre_review=pre_review,
                    review=result.get('review'),
                    fact_findings=fact_findings,
                    cold_read=result.get('cold_read'),
                    overrides=scene_overrides,
                )
                if is_manual:
                    from nw.craft_evolution import detect_author_edit_candidates
                    result['author_edit_contrasts'] = detect_author_edit_candidates(
                        store, scene_id=scene, branch=branch_cur, max_candidates=2,
                    )
                else:
                    result['author_edit_contrasts'] = []
                def _is_main_review_run(run_obj: Any) -> bool:
                    if run_obj.kind != 'review' or run_obj.finish_reason != 'complete':
                        return False
                    try:
                        snap_r = json.loads(run_obj.input_snapshot_json or '{}')
                        if snap_r.get('prompt_version') == 'novel-prose-reading-v1':
                            return False
                    except (ValueError, TypeError):
                        pass
                    return True

                result['metrics'] = {'draft_versions': len(drafts), 'review_rounds': sum(_is_main_review_run(run) for run in runs),
                                     'words': count_words(draft_obj.text) if draft_obj else 0,
                                     'model_calls': sum(run.provider != 'author' for run in runs)}
            from nw.craft_specs import load_all_craft_specs, summarize_craft_specs
            from nw.writing_craft import style_reference_overview
            from nw.voice_specs import load_book_voice_spec
            style_ov = style_reference_overview(store, branch=novel.get('current_branch', 'main'))
            result['style_reference'] = {
                'enabled': style_ov['enabled'],
                'mode': style_ov['mode'],
                'title': style_ov['title'],
                'excerpt_chars': len(style_ov.get('excerpt') or ''),
                'can_use_auto_book_prose': style_ov['can_use_auto_book_prose'],
            }
            all_specs = load_all_craft_specs(store, wizard=novel['wizard'])
            result['craft_specs'] = summarize_craft_specs(all_specs)
            vspec = all_specs.get('voice') or load_book_voice_spec(store)
            result['voice_spec'] = (
                {
                    'enabled': bool(vspec.get('enabled', True)),
                    'base_voice_id': vspec.get('base_voice_id', ''),
                    'base_voice_name': vspec.get('base_voice_name', ''),
                    'fingerprint_count': len(vspec.get('fingerprints') or ()),
                    'drift_redlines_count': len(vspec.get('drift_redlines') or ()),
                }
                if vspec else None
            )
        return result

    @staticmethod
    def review_for_draft(store: Any, scene: str, draft_id: str) -> dict | None:
        """Only a review whose frozen prompt or manifest names this exact version can clear it."""
        records = store.connection.execute("""SELECT id,input_snapshot_json,output_text FROM runs
            WHERE scene_id=? AND kind='review' AND finish_reason='complete' ORDER BY rowid DESC""", (scene,))
        for run in records:
            try:
                snapshot = json.loads(run['input_snapshot_json'])
                if snapshot.get('prompt_version') == 'novel-prose-reading-v1':
                    continue
                reviewed_draft_id = None
                last_content = str((snapshot.get('messages') or [{}])[-1].get('content') or '')
                if last_content.lstrip().startswith('{'):
                    try:
                        payload = json.loads(last_content)
                        if isinstance(payload, dict):
                            reviewed_draft_id = (payload.get('draft') or {}).get('id')
                    except (ValueError, TypeError, AttributeError):
                        reviewed_draft_id = None
                if reviewed_draft_id is None:
                    # Natural-briefing reviews store prose in messages[-1]; resolve the exact draft ref from input_manifests.
                    mid = snapshot.get('manifest_id') or f"run:{run['id']}"
                    mrow = store.connection.execute(
                        'SELECT payload_json FROM input_manifests WHERE id=?', (mid,)
                    ).fetchone()
                    if mrow and mrow['payload_json']:
                        mdata = json.loads(mrow['payload_json'])
                        draft_refs = [
                            ref.get('id')
                            for ref in (mdata.get('dependency_refs') or ())
                            if isinstance(ref, dict) and ref.get('kind') == 'draft' and ref.get('id')
                        ]
                        if draft_refs:
                            reviewed_draft_id = draft_refs[-1]
                if reviewed_draft_id != draft_id:
                    continue
                result = json.loads(run['output_text'])
                if isinstance(result, dict):
                    checkpoint = store.connection.execute('''SELECT status,output_json FROM novel_steps
                        WHERE json_extract(output_json,'$.run_id')=? ORDER BY rowid DESC LIMIT 1''', (run['id'],)).fetchone()
                    if checkpoint is not None:
                        validated = json.loads(checkpoint['output_json'])
                        if checkpoint['status'] != 'DONE':
                            return {'run_id': run['id'], 'result': {'recommendation': 'invalid',
                                    'notes': validated.get('reason', '审稿输出尚未通过校验')}}
                        if validated.get('recommendation') in ('pass', 'revise'):
                            result = {key: value for key, value in validated.items()
                                      if key not in ('manifest_id', 'draft_id', 'run_id')}
                    return {'run_id': run['id'], 'result': result}
            except (ValueError, KeyError, TypeError, IndexError):
                continue
        return None

    def export(self, ident: str, fmt: str = 'txt', scope: str = 'book') -> tuple[str, str]:
        if fmt not in ('txt', 'md'):
            raise ValueError('首版支持 TXT / Markdown 导出')
        novel = self.db.get(ident)
        project = self.project(novel)
        chapters = project['chapters']
        label = '全书'
        if scope.startswith('chapter:'):
            target = scope.split(':', 1)[1]
            chapters = [row for row in chapters if row['id'] == target or str(row['index']) == target]
            if chapters:
                label = f"第{chapters[0]['index']}章"
        elif scope.startswith('volume:'):
            target = scope.split(':', 1)[1]
            with self.open_store(novel) as store:
                chapter_ids = self.volume_chapters(store, target, project['active_settings'])
            chapters = [row for row in chapters if row['id'] in chapter_ids]
            label = '卷-' + self._export_label(target)
        elif scope not in ('book', 'all', ''):
            raise ValueError('无效的导出范围')
        with self.open_store(novel) as store:
            text = self._write_export(store, novel, chapters, project['scenes'], label, fmt)
        return text, f"{novel['id']}.{fmt}"

    def _write_export(self, store: Any, novel: dict, chapters: list, scenes: list, label: str, fmt: str) -> str:
        lines = [('# ' if fmt == 'md' else '') + novel['title'], '']
        count = 0
        for chapter in chapters:
            texts = [store.get('draft', scene['accepted_draft_id']).text for scene in scenes
                     if scene['chapter_id'] == chapter['id'] and scene['in_branch_manuscript'] and scene['accepted_draft_id']]
            if texts:
                count += len(texts)
                lines.extend([('## ' if fmt == 'md' else '') + f"第{chapter['index']}章 {chapter['title']}", '', '\n\n'.join(texts), ''])
        if not count:
            raise ValueError('所选范围还没有已接受的正文，完成审稿并接受后即可导出')
        text = '\n'.join(lines)
        branch = novel.get('current_branch', 'main')
        if branch != 'main':
            label += '-候选-' + self._export_label(branch)
        save_project_card(store, novel['wizard'])
        path = store.data_file(BOOK_EXPORT_DIRECTORY, f'{label}.{fmt}')
        path.parent.mkdir(exist_ok=True)
        # A download and its on-disk copy represent the same accepted set of scenes.
        staged = NamedTemporaryFile('w', encoding='utf-8', newline='', dir=path.parent,
                                   prefix='.export-', suffix='.tmp', delete=False)
        tmp = Path(staged.name)
        try:
            with staged:
                staged.write(text)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return text

    @staticmethod
    def _export_label(identity: str) -> str:
        if re.fullmatch(r'[\w-]{1,56}', identity):
            return identity
        return sha256(identity.encode('utf-8')).hexdigest()[:24]

    @staticmethod
    def volume_chapters(store: Any, volume_id: str, active_settings: list[dict]) -> set[str]:
        """Resolve actual applied volume plans and their applied descendants; never guess."""
        from nw.cards import read_card
        from nw.planning import plan_input, show_plan
        from nw.story_models import CardRef
        active = {(row['card_id'], row['version']) for row in active_settings}
        applications = {}
        roots = set()
        for row in store.connection.execute('SELECT proposal_id FROM plan_applications'):
            proposal = show_plan(store, row['proposal_id'])
            app = proposal.application
            if not app or (app['root']['card_id'], app['root']['version']) not in active:
                continue
            _, frozen = plan_input(store, proposal.id)
            applications[proposal.id] = (app, frozen.get('parent_id'))
            if proposal.scope == 'volume':
                volumes = [ref for ref in app['approvals'] if read_card(store, CardRef(ref['card_id'], ref['version']))['kind'] == 'volume']
                if any(ref['card_id'] == volume_id for ref in volumes):
                    if len(volumes) != 1:
                        raise ValueError('此方案包含多个卷但未记录逐章归属，不能推断卷导出范围')
                    roots.add(proposal.id)
        if not roots:
            raise ValueError('所选卷没有当前分支已批准的卷方案和章节归属')
        previous = set()
        while previous != roots:
            previous = set(roots)
            roots.update(ident for ident, (_, parent) in applications.items() if parent in roots)
        return {row['chapter_id'] for ident in roots for row in applications[ident][0]['chapters']}
