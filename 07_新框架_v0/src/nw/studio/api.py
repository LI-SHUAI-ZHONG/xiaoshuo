"""Backend service layer for the Novel Workflow Studio client (offline-first, API-optional)."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import re
import threading
import tomllib
from typing import Any
from uuid import uuid4

from nw.acceptance import accept_batch
from nw.cards import decide_card, decision_history, link_cards, read_card, read_decision, read_links, save_card
from nw.chapter_records import chapter_index, chapter_review, chapter_summary
from nw.chapter_state import chapter_state
from nw.project_paths import project_directory, projects_root_for
from nw.config import ConfigRequired, ROOT, configured_workspace, load_config, model_window
from nw.context.story import StoryScope, build_story_context, scene_scope
from nw.materials.phase_routes import ORDER, POLICY, phase_order
from nw.materials.step_guard import PRIORITY_HIERARCHY
from nw.step_materials_reader import ensure_step_materials, material_directory, retrieve_step_materials
from nw.llm.base import GenResult
from nw.models import Run
from nw.novel_store import JobRequest, cancel_job, show_job, start_job
from nw.planning import show_plan
from nw.store import Store, now
from nw.story_delta import check_delta, draft_digest, read_delta, save_delta
from nw.studio.production_branches import latest_branch_draft_id
from nw.story_extract import freeze_delta_input
from nw.story_models import AcceptanceRequest, CardRef, StateHead
from nw.story_state import adopt_story, approved_scene_positions, current_head, fork_story, position, revision_state, state_at
from nw.task_models import Budget, canonical, content_sha256

STAGE_LABELS: dict[str, dict[str, str]] = {
    'book_outline': {'zh': '1. 定方向、写书纲', 'group': '开书设计稿', 'owner_hint': '规划模型'},
    'story_cards': {'zh': '2. 建世界卡和人物卡', 'group': '开书设计稿', 'owner_hint': '规划模型'},
    'volume_outline': {'zh': '3. 写卷纲', 'group': '分卷设计稿', 'owner_hint': '规划模型'},
    'chapter_card': {'zh': '4. 写章节卡', 'group': '单章设计稿', 'owner_hint': '规划模型'},
    'draft_chapter': {'zh': '5. 写正文（按需读资料库）', 'group': '正文与审稿', 'owner_hint': '写作模型'},
    'review_and_update': {'zh': '6. 审稿、更新卡片、续写', 'group': '正文与审稿', 'owner_hint': '审稿模型'},
}

RUNTIME_STAGE_LABELS: dict[str, dict[str, str]] = {
    'decompose': {'zh': '参考小说拆解与方法提炼 (decompose)', 'owner_hint': '长上下文强推理模型'},
    'plan': {'zh': '方向、书纲、设定卡、卷纲与章节卡 (plan)', 'owner_hint': '规划模型'},
    'write': {'zh': '场景正文创作 (write)', 'owner_hint': 'Opus 5.5 主力'},
    'review': {'zh': '独立场景审稿与证据核验 (review)', 'owner_hint': 'Carbon 主力'},
    'cold_read': {'zh': '零背景陌生读者冷读 (cold_read)', 'owner_hint': '独立读者模型'},
    'revise': {'zh': '按审稿意见修订正文 (revise)', 'owner_hint': 'Opus 5.5 主力'},
    'state_extract': {'zh': '正文事实增量提取 (state_extract)', 'owner_hint': 'Carbon 主力'},
    'fact_review': {'zh': '独立事实证据复核 (fact_review)', 'owner_hint': 'Carbon 主力'},
}

ROUTING_PRESETS: dict[str, dict[str, Any]] = {
    'offline_sandbox': {
        'id': 'offline_sandbox',
        'name': '暂不接 API · 离线沙盘与架构调校模式（当前默认）',
        'description': '不发起任何外部大模型网络调用；完整开放项目管理、六步资料检索预览、POV上下文检查、手工草稿与状态增量排练、2.29万条资料库及F2问题台账检视。',
        'live_api': False,
        'model': {
            'provider': 'ollama',
            'base_url': 'http://127.0.0.1:11434',
            'model': 'qwen2.5:14b',
            'api_key_env': '',
            'timeout': 120,
        },
        'params': {'temperature': 0.2},
        'stage_models': {},
    },
    'carbon_opus_dual': {
        'id': 'carbon_opus_dual',
        'name': 'Gemini 4 Carbon + Claude Opus 5.5 黄金双模型分工模式',
        'description': 'Carbon 负责编写大纲和设定卡、审稿及事实核验。Opus 5.5 负责正文写作和修订。',
        'live_api': True,
        'model': {
            'provider': 'openai_compat',
            'base_url': 'https://api.example-gateway.com/v1',
            'model': 'gemini-4-carbon',
            'api_key_env': 'NOVEL_GATEWAY_API_KEY',
            'timeout': 180,
        },
        'params': {'temperature': 0.3, 'max_tokens': 8192},
        'stage_models': {
            'write': {'model': 'claude-opus-5-5', 'params': {'temperature': 0.72, 'max_tokens': 8192}},
            'revise': {'model': 'claude-opus-5-5', 'params': {'temperature': 0.65, 'max_tokens': 8192}},
        },
    },
    'opus_single': {
        'id': 'opus_single',
        'name': 'Claude Opus 5.5 单模型主力创作模式',
        'description': '全流程统一使用 Claude Opus 5.5（适合接入单一 Anthropic 兼容网关进行全链路实测）。',
        'live_api': True,
        'model': {
            'provider': 'openai_compat',
            'base_url': 'https://api.example-gateway.com/v1',
            'model': 'claude-opus-5-5',
            'api_key_env': 'ANTHROPIC_COMPAT_API_KEY',
            'timeout': 180,
        },
        'params': {'temperature': 0.5, 'max_tokens': 8192},
        'stage_models': {},
    },
    'ollama_local': {
        'id': 'ollama_local',
        'name': '本地 Ollama 离线大模型联调模式',
        'description': '连接本机 127.0.0.1:11434 的本地模型验证全自动任务状态机，无需云端 API Key。',
        'live_api': True,
        'model': {
            'provider': 'ollama',
            'base_url': 'http://127.0.0.1:11434',
            'model': 'qwen2.5:14b',
            'api_key_env': '',
            'timeout': 180,
        },
        'params': {'temperature': 0.3, 'num_predict': 4096},
        'stage_models': {},
    },
}

_SECRET_LIKE_RE = re.compile(r'^(?:sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|Bearer\s+)', re.IGNORECASE)
_ENV_NAME_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{1,63}$')


def _default_ledger_path(workspace: Path | None = None) -> Path:
    ws = workspace or (ROOT / 'workspace')
    local = ws / 'materials' / 'F2_统一问题台账.jsonl'
    if ws.resolve() != (ROOT / 'workspace').resolve():
        return local
    for candidate in (
        local,
        ROOT.parent / '08_工作流设计' / 'F2_统一问题台账.jsonl',
        ROOT.parent / '08_工作流设计' / '05_资料问题台账.jsonl',
    ):
        if candidate.is_file():
            return candidate
    return local


class StudioService:
    """Thread-safe local service exposing the complete novel workflow to the Studio frontend."""

    def __init__(self, workspace: Path | None = None, *, config_path: Path | None = None,
                 ledger_path: Path | None = None, projects_root: Path | None = None) -> None:
        shared = ROOT / 'studio.config.toml'
        default_config = shared if shared.is_file() else ROOT / 'config.toml'
        self.config_path = (config_path or default_config).resolve()
        if workspace is not None:
            self.workspace = workspace.resolve()
        elif self.config_path.is_file():
            try:
                self.workspace = configured_workspace(self.config_path)
            except ConfigRequired:
                self.workspace = (ROOT / 'workspace').resolve()
        else:
            self.workspace = (ROOT / 'workspace').resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.projects_root = projects_root_for(self.workspace, projects_root)
        self.ledger_path = (ledger_path or _default_ledger_path(self.workspace)).resolve()
        self._lock = threading.Lock()
        self._ledger_cache: list[dict] | None = None
        self._ledger_mtime: float = 0.0

    def _get_ledger(self) -> list[dict]:
        if not self.ledger_path.is_file():
            return []
        with self._lock:
            try:
                current_mtime = self.ledger_path.stat().st_mtime
            except OSError:
                return self._ledger_cache or []
            if self._ledger_cache is None or current_mtime != self._ledger_mtime:
                rows: list[dict] = []
                for idx, line in enumerate(self.ledger_path.read_text(encoding='utf-8').splitlines(), start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        item.setdefault('_line', idx)
                        rows.append(item)
                    except ValueError:
                        continue
                self._ledger_cache = rows
                self._ledger_mtime = current_mtime
            return self._ledger_cache

    def _open_store(self, project_name: str, *, create: bool = False) -> Store:
        directory = project_directory(self.workspace, project_name)
        return Store(directory, create=create, projects_root=self.projects_root)

    # ---------- 1. System & Workspace Status ----------

    def system_status(self) -> dict[str, Any]:
        cfg_state = self.get_routing_config()
        available = ensure_step_materials(self.workspace) is not None
        entries = material_directory(self.workspace) if available else {}
        catalog_info = {
            'available': available,
            'total_sources': len(entries),
            'by_state': dict(Counter(row['state'] for row in entries.values())),
            'by_profile': dict(Counter(row['profile'] for row in entries.values())),
        }
        ledger = self._get_ledger()
        ledger_summary = {
            'available': self.ledger_path.is_file(),
            'path': str(self.ledger_path),
            'total_issues': len(ledger),
            'by_disposition': dict(Counter(
                str(r.get('disposition') or r.get('status') or r.get('action') or 'unknown') for r in ledger
            )),
        }
        return {
            'workspace': str(self.workspace),
            'projects_root': str(self.projects_root),
            'config_path': str(self.config_path),
            'api_mode': cfg_state['mode'],
            'config_valid': cfg_state['valid'],
            'projects_count': len(self.list_projects()),
            'catalog': catalog_info,
            'f2_ledger': ledger_summary,
            'policy': POLICY,
            'priority_hierarchy': PRIORITY_HIERARCHY,
            'repository_sync': self.repository_sync.status() if hasattr(self, 'repository_sync') else None,
        }

    # ---------- 2. Projects, Brief, Bible, Outline, Story Adoption ----------

    def list_projects(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if not self.projects_root.is_dir():
            return items
        for child in sorted(self.projects_root.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.name.casefold() in ('materials', '_novel_cache') or not (child / 'nw.db').is_file():
                continue
            try:
                with self._open_store(child.name) as store:
                    proj = store.project()
                    managed = store.managed_story()
                    head = asdict(current_head(store, 'main')) if managed else None
                    briefs = store.briefs()
                    chapters = store.list('chapter')
                    scenes = store.list('scene')
                    cards_count = store.connection.execute('SELECT COUNT(DISTINCT card_id) FROM cards').fetchone()[0]
                    jobs_count = store.connection.execute('SELECT COUNT(*) FROM novel_jobs').fetchone()[0]
                    items.append({
                        'dir_name': child.name,
                        'id': proj.id,
                        'name': proj.name,
                        'created_at': proj.created_at,
                        'managed_story': managed,
                        'head': head,
                        'brief_versions': len(briefs),
                        'latest_brief': asdict(briefs[-1]) if briefs else None,
                        'chapters_count': len(chapters),
                        'scenes_count': len(scenes),
                        'cards_count': cards_count,
                        'jobs_count': jobs_count,
                    })
            except Exception as exc:
                items.append({'dir_name': child.name, 'name': child.name, 'error': str(exc)})
        return items

    def create_project(self, dir_name: str, title: str, *, brief_text: str = '', constraints: str = '') -> dict[str, Any]:
        with self._open_store(dir_name, create=True) as store:
            proj = store.init_project(title.strip() or dir_name)
            if brief_text.strip():
                store.add_brief(brief_text.strip(), constraints.strip())
        return self.project_overview(dir_name)

    def project_overview(self, project_name: str, *, branch: str = 'main') -> dict[str, Any]:
        with self._open_store(project_name) as store:
            proj = store.project()
            managed = store.managed_story()
            branches: list[dict[str, Any]] = []
            active_slots: dict[str, Any] = {}
            active_settings: list[dict[str, Any]] = []
            approved_positions: dict[str, tuple[int, int]] = {}
            main_positions: dict[str, tuple[int, int]] = {}
            manuscript_scenes = set()
            if managed:
                from nw.length_plan import manuscript_scene_ids
                for brow in store.connection.execute('SELECT id, head_revision, parent_branch_id AS parent_branch, parent_at_fork AS forked_revision FROM story_branches WHERE enabled=1 ORDER BY id'):
                    branches.append(dict(brow))
                head = current_head(store, branch)
                snap = revision_state(store, head)
                active_slots = snap.get('slots', {})
                active_settings = snap.get('settings', [])
                approved_positions = approved_scene_positions(store, snap)
                manuscript_scenes = manuscript_scene_ids(store, snap, approved_positions=approved_positions)
                main_positions = approved_positions if branch == 'main' else approved_scene_positions(
                    store, revision_state(store, current_head(store, 'main')))
            briefs = [asdict(b) for b in store.briefs()]
            bibles = [asdict(b) for b in store.bible()]
            chapters = [asdict(c) for c in store.list('chapter')]
            chapter_by_id = {c['id']: c for c in chapters}
            scenes: list[dict[str, Any]] = []
            from nw.studio.continuation_views import resolve_scene_card_body
            for sc in store.list('scene'):
                card_obj = json.loads(sc.card_json)
                resolved_body = resolve_scene_card_body(store, card_obj)
                draft_ids = [r[0] for r in store.connection.execute(
                    'SELECT id FROM drafts WHERE scene_id=? ORDER BY version', (sc.id,))]
                slot = active_slots.get(sc.id)
                legacy_acc = store.accepted(sc.id) if not managed else None
                accepted_id = slot['draft_id'] if slot else (legacy_acc.draft_id if legacy_acc else None)
                latest_id = draft_ids[-1] if draft_ids else None
                if managed and latest_id != accepted_id:
                    latest_id = latest_branch_draft_id(store, sc.id, branch, accepted_id)
                in_manuscript = not managed or sc.id in manuscript_scenes
                binding = card_obj.get('story')
                planned = isinstance(binding, dict) and binding.get('scene_ref')
                in_workbench = in_manuscript or (not planned and bool(latest_id or not draft_ids))
                scenes.append({
                    'id': sc.id,
                    'chapter_id': sc.chapter_id,
                    'chapter_index': chapter_by_id.get(sc.chapter_id, {}).get('index', 0),
                    'index': sc.index,
                    'title': str(resolved_body.get('title') or '').strip(),
                    'card': card_obj,
                    'drafts_count': len(draft_ids),
                    'latest_draft_id': latest_id,
                    'accepted_draft_id': accepted_id,
                    'accepted_delta_id': slot['delta_id'] if slot else None,
                    'in_branch_manuscript': in_manuscript,
                    'in_branch_workbench': in_workbench,
                    'story_approved_on_main': sc.id in main_positions,
                    'story_approved_on_branch': sc.id in approved_positions,
                })
            scenes.sort(key=lambda s: (s['chapter_index'], s['index']))
            plans = self._list_plans(store)
            jobs = self._list_jobs(store)
            cards = self._list_cards_internal(store)
            return {
                'dir_name': project_name,
                'data_directory': str(store.data_directory),
                'branch_id': branch,
                'project': asdict(proj),
                'managed_story': managed,
                'branches': branches,
                'active_settings': active_settings,
                'briefs': briefs,
                'bible': bibles,
                'chapters': sorted(chapters, key=lambda c: c['index']),
                'scenes': scenes,
                'cards': cards,
                'plans': plans,
                'jobs': jobs,
            }

    def save_brief(self, project_name: str, text: str, constraints: str = '') -> dict[str, Any]:
        if not text.strip():
            raise ValueError('Brief 需求正文不能为空')
        with self._open_store(project_name) as store:
            brief = store.add_brief(text.strip(), constraints.strip())
            return asdict(brief)

    def save_bible(self, project_name: str, kind: str, name: str, body: str) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            entry = store.add_bible(kind, name.strip(), body.strip())
            return asdict(entry)

    def create_chapter(self, project_name: str, index: int, title: str) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            return asdict(store.add_chapter(int(index), title.strip()))

    def create_scene(self, project_name: str, chapter_id: str, index: int, card: dict[str, Any]) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            sc = store.add_scene(chapter_id, int(index), canonical(card))
            return {'id': sc.id, 'chapter_id': sc.chapter_id, 'index': sc.index, 'card': json.loads(sc.card_json)}

    def adopt_project_story(self, project_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            entities = [str(x).strip() for x in payload.get('entities', ['protagonist']) if str(x).strip()] or ['protagonist']
            predicates = [str(x).strip() for x in payload.get('predicates', ['status', 'location', 'goal']) if str(x).strip()] or ['status']
            facts = payload.get('facts', [])
            card_refs: list[dict[str, Any]] = []
            if payload.get('include_approved_cards', True):
                seen_ids: set[str] = set()
                for row in store.connection.execute(
                    'SELECT card_id, MAX(version) AS version, kind FROM cards GROUP BY card_id ORDER BY card_id'
                ):
                    if row['kind'] == 'rule' or row['card_id'] in seen_ids:
                        continue
                    ref = CardRef(row['card_id'], row['version'])
                    card = read_card(store, ref)
                    if card['status'] == 'approved':
                        hist = decision_history(store, ref)
                        if hist and hist[-1].decision == 'approved':
                            card_refs.append({'card_id': ref.card_id, 'version': ref.version, 'decision_id': hist[-1].id})
                            seen_ids.add(ref.card_id)
            baseline = {
                'as_of_story_order': int(payload.get('as_of_story_order', 0)),
                'disclosure_order': list(payload.get('disclosure_order', [0, 0, 0])),
                'coverage': {'entities': entities, 'predicates': predicates},
                'facts': facts,
                'card_refs': card_refs,
            }
            expected_accepted = {row.scene_id: row.draft_id for row in store.list('accepted')}
            head = adopt_story(store, baseline, expected_accepted)
            return asdict(head)

    def fork_branch(self, project_name: str, from_branch: str, revision: int, new_name: str) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            head = fork_story(store, StateHead(from_branch, int(revision)), new_name.strip())
            return asdict(head)

    # ---------- 3. Cards & Multi-Holder Knowledge Matrix ----------

    def _list_cards_internal(self, store: Store) -> list[dict[str, Any]]:
        rows = store.connection.execute(
            'SELECT card_id, MAX(version) AS latest_version FROM cards GROUP BY card_id ORDER BY kind, card_id'
        ).fetchall()
        cards: list[dict[str, Any]] = []
        for row in rows:
            ref = CardRef(row['card_id'], row['latest_version'])
            card = read_card(store, ref)
            card['links'] = [asdict(link) for link in read_links(store, ref)]
            card['decisions'] = [asdict(read_decision(store, d.id)) for d in decision_history(store, ref)]
            cards.append(card)
        return cards

    def list_cards(self, project_name: str) -> list[dict[str, Any]]:
        with self._open_store(project_name) as store:
            return self._list_cards_internal(store)

    def list_jobs(self, project_name: str) -> dict[str, Any]:
        """List jobs for the Job Stepper Drawer."""
        with self._open_store(project_name) as store:
            jobs: list[dict[str, Any]] = []
            for row in store.connection.execute(
                'SELECT id, branch_id, status, step_key, request_json, reason '
                'FROM novel_jobs ORDER BY rowid DESC LIMIT 20'
            ):
                req = json.loads(row['request_json'])
                scenes = req.get('scene_ids') or []
                jobs.append({
                    'id': row['id'],
                    'scene_id': scenes[0] if scenes else None,
                    'status': row['status'],
                    'current_step': row['step_key'],
                    'reason': row['reason'],
                    'mode': req.get('mode'),
                    'scope': req.get('design_scope') or req.get('mode'),
                    'branch_id': row['branch_id'],
                    'needs_confirm': row['status'] == 'WAITING',
                })
            return {'jobs': jobs}

    def save_author_card(self, project_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            card_id = str(payload['card_id']).strip()
            row = store.connection.execute(
                'SELECT MAX(version) AS v FROM cards WHERE card_id=?', (card_id,)
            ).fetchone()
            expected = row['v'] if row and row['v'] is not None else None
            card_doc = {
                'card_id': card_id,
                'kind': payload['kind'],
                'origin': 'author',
                'body': payload['body'],
                'source_refs': payload.get('source_refs', []),
            }
            if expected is not None:
                card_doc['version'] = expected
            ref = save_card(store, card_doc, expected)
            if payload.get('auto_approve'):
                decide_card(store, ref, 'approved', str(payload.get('reason') or '作者在客户端确认启用'))
                if store.managed_story() and payload.get('apply_to_branch') and payload['kind'] != 'rule':
                    from nw.story_state import apply_settings
                    branch = str(payload.get('branch') or 'main')
                    head = current_head(store, branch)
                    hist = decision_history(store, ref)
                    apply_settings(store, head, [hist[-1].id], f'studio-card:{ref.card_id}:v{ref.version}:{uuid4().hex[:8]}')
            if payload.get('bind_scene_id') and payload['kind'] == 'scene':
                sc_id = str(payload['bind_scene_id'])
                raw_order = payload.get('story_order')
                story_order = 1 if raw_order is None else int(raw_order)
                sc = store.get('scene', sc_id)
                card_json = json.loads(sc.card_json)
                card_json['story'] = {'scene_ref': {'card_id': ref.card_id, 'version': ref.version}, 'story_order': story_order}
                with store.connection:
                    store.connection.execute('UPDATE scenes SET card_json=? WHERE id=?', (canonical(card_json), sc_id))
            return read_card(store, ref)

    def decide_project_card(self, project_name: str, card_id: str, version: int, decision: str, reason: str) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            ref = CardRef(card_id, int(version))
            dref = decide_card(store, ref, decision, reason.strip() or '客户端决策')
            return {'decision': asdict(dref), 'card': read_card(store, ref)}

    def add_card_link(self, project_name: str, source_id: str, source_ver: int, relation: str,
                      target_id: str, target_ver: int) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            link = link_cards(store, CardRef(source_id, int(source_ver)), CardRef(target_id, int(target_ver)), relation)
            return asdict(link)

    def inspect_state_matrix(self, project_name: str, *, branch: str = 'main', revision: int | None = None,
                             story_order: int = 999999, disclosure: list[int] | None = None) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            if not store.managed_story():
                return {'managed_story': False, 'holders': [], 'matrix': []}
            head = current_head(store, branch) if revision is None else StateHead(branch, int(revision))
            disc = position(disclosure) if disclosure else (9999, 9999, 9999)
            snap = revision_state(store, head)
            char_holders: list[str] = []
            for sref in snap.get('settings', ()):
                c = read_card(store, CardRef(sref['card_id'], sref['version']))
                if c['kind'] == 'character':
                    char_holders.append(c['card_id'])
            holders = ['WORLD', 'READER', *char_holders]
            views: dict[str, dict[str, Any]] = {}
            rows_map: dict[tuple[str, str], dict[str, Any]] = {}
            for holder in holders:
                view = state_at(store, head.branch_id, head.revision, int(story_order), holder, disc)
                views[holder] = {
                    'visible_cards': [c['card_id'] for c in view.settings],
                    'facts_count': len(view.facts),
                }
                for f in view.facts:
                    key = (f.entity_id, f.predicate)
                    entry = rows_map.setdefault(key, {'entity_id': f.entity_id, 'predicate': f.predicate, 'cells': {}})
                    entry['cells'].setdefault(holder, []).append({
                        'claim': f.claim,
                        'value': f.value,
                        'story_order': f.story_order,
                        'disclosure_order': list(f.disclosure_order),
                    })
            return {
                'managed_story': True,
                'head': asdict(head),
                'story_order': int(story_order),
                'disclosure_order': list(disc),
                'holders': holders,
                'holder_summaries': views,
                'matrix': [rows_map[k] for k in sorted(rows_map)],
            }

    # ---------- 4. Workflow materials and local preview ----------

    def pipeline_blueprint(self, scope: str = 'chapter', *, planning_hierarchy: bool = False) -> dict[str, Any]:
        from nw.studio.step_material_blueprint import build_step_blueprint

        blueprint = build_step_blueprint(workspace=self.workspace)
        steps = {step['step_id']: {**step, 'stage': step['step_id'], 'zh_title': step['name']}
                 for step in blueprint['steps']}
        return {
            **blueprint, 'scope': scope, 'policy': POLICY,
            'design_steps': [steps[step] for step in phase_order(scope, planning_hierarchy=planning_hierarchy)
                             if step not in ('draft_chapter', 'review_and_update')],
            'runtime_steps': [steps['draft_chapter'], steps['review_and_update']],
        }

    def simulate_step_materials(self, *, scope: str = 'chapter', stage: str = 'story_cards',
                                brief_text: str = '', constraints: str = '',
                                project_name: str | None = None,
                                simulate_prior_products: bool = True) -> dict[str, Any]:
        from nw.studio.step_material_blueprint import build_step_blueprint

        blueprint = build_step_blueprint(workspace=self.workspace)
        step = next((row for row in blueprint['steps'] if row['step_id'] == stage), None)
        if step is None:
            raise ValueError('请选择新版六步流程中的资料步骤')
        if project_name and not brief_text.strip():
            with self._open_store(project_name) as store:
                briefs = store.briefs()
                if briefs:
                    brief_text = briefs[-1].text
                    constraints = constraints or briefs[-1].constraints
        query = ' '.join(value.strip() for value in (brief_text, constraints) if value.strip())
        sources = retrieve_step_materials(self.workspace, stage, query, limit=12) if query else []
        if query and len(sources) < 4:
            # Story briefs often use plot nouns while step craft files use craft terms;
            # append this step's core functional keywords as secondary recall cues.
            step_kws = list(dict.fromkeys(
                kw for f in step.get('functional_files', ()) for kw in (f.get('keywords') or ())[:4]
            ))[:12]
            if step_kws:
                seen_ids = {row['id'] for row in sources}
                extra = retrieve_step_materials(
                    self.workspace, stage, f"{query} {' '.join(step_kws)}", limit=12,
                )
                for row in extra:
                    if row['id'] not in seen_ids and len(sources) < 12:
                        sources.append(row)
                        seen_ids.add(row['id'])
        return {
            'scope': scope, 'stage': stage, 'zh_title': step['name'], 'policy': POLICY,
            'catalog_available': blueprint['material_index_ready'], 'requires': step['requires'],
            'brief': {'text': brief_text, 'constraints': constraints},
            'functional_files': step['functional_files'], 'usage_rules': step['usage_rules'],
            'sources_count': len(sources), 'sources': [{**row, 'meaning': row['excerpt'],
                                                         'source_state': 'reference'} for row in sources],
        }

    # ---------- 5. Scene Workbench, Live POV Context, Manual Rehearsal & Chapter Records ----------

    def inspect_scene_context(self, project_name: str, scene_id: str, *, branch: str = 'main',
                              char_limit: int = 24000) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            scope = scene_scope(store, scene_id, branch)
            work = build_story_context(store, scene_id, scope, int(char_limit))
            pkg_json = canonical(work.package)
            total_chars = len(work.prompt) + len(pkg_json)
            items_breakdown = [
                {
                    'key': item['source'],
                    'reason': item['reason'],
                    'chars': len(item['text']),
                    'content': item['text'],
                }
                for item in work.package.get('items', ())
            ]
            return {
                'scene_id': scene_id,
                'scope': asdict(work.scope),
                'disclosure': list(work.disclosure),
                'char_limit': int(char_limit),
                'prompt_chars': len(work.prompt),
                'package_chars': len(pkg_json),
                'total_chars': total_chars,
                'usage_ratio': round(total_chars / max(1, int(char_limit)), 4),
                'prompt': work.prompt,
                'writing_source_keys': list(work.writing_source_keys),
                'has_situation_card': any(item['source'].startswith('situation:') for item in work.package.get('items', ())),
                'has_voice_spec': any(item['source'] == 'voice-spec' for item in work.package.get('items', ())),
                'has_style_reference': any(item['source'] == 'style-reference' for item in work.package.get('items', ())),
                'items': items_breakdown,
                'selection': work.selection,
                'predecessor_drafts': [asdict(r) for r in work.predecessor_drafts],
                'card_refs': list(work.card_refs),
            }

    def scene_workbench(self, project_name: str, scene_id: str, *, branch: str = 'main') -> dict[str, Any]:
        with self._open_store(project_name) as store:
            sc = store.get('scene', scene_id)
            ch = store.get('chapter', sc.chapter_id)
            drafts = [asdict(d) for d in store.drafts(scene_id)]
            latest_id = drafts[-1]['id'] if drafts else None
            if store.managed_story():
                state = revision_state(store, current_head(store, branch))
                accepted_id = state['slots'].get(scene_id, {}).get('draft_id')
                if latest_id != accepted_id:
                    latest_id = latest_branch_draft_id(store, scene_id, branch, accepted_id)
            runs = [
                asdict(r) for r in store.list('run')
                if r.scene_id == scene_id
            ]
            deltas: list[dict[str, Any]] = []
            if drafts:
                placeholders = ','.join('?' for _ in drafts)
                for drow in store.connection.execute(
                    f'SELECT id FROM state_deltas WHERE branch_id=? AND draft_id IN ({placeholders}) ORDER BY rowid DESC',
                    (branch, *(d['id'] for d in drafts)),
                ):
                    delta = read_delta(store, drow['id'])
                    findings = [asdict(f) for f in check_delta(store, delta)]
                    deltas.append({'delta': asdict(delta), 'check_findings': findings})
            context_preview = None
            context_error = None
            if store.managed_story():
                try:
                    context_preview = self.inspect_scene_context(project_name, scene_id, branch=branch)
                except Exception as exc:
                    context_error = str(exc)
            return {
                'scene': {'id': sc.id, 'chapter_id': sc.chapter_id, 'chapter_index': ch.index,
                          'chapter_title': ch.title, 'index': sc.index, 'card': json.loads(sc.card_json)},
                'drafts': drafts,
                'latest_draft_id': latest_id,
                'runs': runs,
                'deltas': deltas,
                'context_preview': context_preview,
                'context_error': context_error,
            }

    def get_draft(self, project_name: str, scene_id: str, draft_id: str) -> dict[str, Any]:
        """Return a single draft by ID for the Zen Reader / Diff View."""
        with self._open_store(project_name) as store:
            draft = store.get('draft', draft_id)
            if draft.scene_id != scene_id:
                raise ValueError('草稿不属于当前场景')
            return asdict(draft)

    def save_manual_draft(self, project_name: str, scene_id: str, text: str, *, branch: str = 'main') -> dict[str, Any]:
        if not text.strip():
            raise ValueError('草稿正文不能为空')
        with self._open_store(project_name) as store:
            store.get('scene', scene_id)
            if branch != 'main':
                current_head(store, branch)
            run_id = uuid4().hex
            started = now()
            store.add_run(Run(
                run_id, scene_id, 'write', 'author', 'manual-studio', '{}',
                canonical({'source': 'studio_manual_author', 'branch_id': branch}),
                canonical({'messages': []}), '', 'error', '{}', started, '',
            ))
            run, draft = store.finish_run(run_id, GenResult(
                text=text, finish_reason='complete', usage={'source': 'author'}, request_id=f'manual:{run_id}', raw={'author': True},
            ))
            return {'run': asdict(run), 'draft': asdict(draft) if draft else None}

    def save_manual_delta(self, project_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            draft_id = str(payload['draft_id'])
            draft = store.get('draft', draft_id)
            branch = str(payload.get('branch') or 'main')
            head = current_head(store, branch)
            sc = store.get('scene', draft.scene_id)
            binding = json.loads(sc.card_json).get('story') or {}
            raw_order = payload.get('story_order')
            story_order = int(binding.get('story_order', 1) or 1) if raw_order is None else int(raw_order)
            delta_id = str(payload.get('id') or f'delta-manual-{uuid4().hex[:10]}')
            scope = {
                'id': f'manifest-{delta_id}',
                'branch_id': head.branch_id,
                'base_revision': head.revision,
                'story_order': story_order,
            }
            settings = {
                'provider': 'author', 'model': 'manual', 'params': {},
                'prompt_version': 'manual-state-v1', 'base_url': None, 'timeout': None, 'stream': False,
            }
            manifest_id = freeze_delta_input(store, draft_id, scope, settings)
            digest = draft_digest(draft)
            normalized_ops: list[dict[str, Any]] = []
            for raw_op in payload.get('operations', []):
                if isinstance(raw_op, dict) and isinstance(raw_op.get('evidence'), list):
                    ev_list = [
                        {
                            'draft_id': ev.get('draft_id', draft_id),
                            'text_sha256': ev.get('text_sha256', digest),
                            'start': ev['start'],
                            'end': ev['end'],
                        }
                        if isinstance(ev, dict) and 'start' in ev and 'end' in ev else ev
                        for ev in raw_op['evidence']
                    ]
                    normalized_ops.append({**raw_op, 'evidence': ev_list})
                else:
                    normalized_ops.append(raw_op)
            delta = save_delta(store, delta_id, draft_id, manifest_id, normalized_ops)
            findings = [asdict(f) for f in check_delta(store, delta)]
            return {'delta': asdict(delta), 'findings': findings}

    def accept_scene_delta(self, project_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            branch = str(payload.get('branch') or 'main')
            head = current_head(store, branch)
            scene_id = str(payload['scene_id'])
            draft_id = str(payload['draft_id'])
            delta_id = str(payload['delta_id'])
            delta = read_delta(store, delta_id)
            from nw.acceptance import record_story_decision
            decision_id = record_story_decision(
                store,
                action='accept',
                targets={'branch_id': branch, 'scene_id': scene_id, 'draft_id': draft_id,
                         'delta_id': delta_id, 'manifest_id': delta.manifest_id},
                reason=str(payload.get('reason') or '客户端审核通过并接收正文与状态增量'),
            )
            req = AcceptanceRequest(
                branch_id=branch,
                scene_id=scene_id,
                draft_id=draft_id,
                delta_id=delta_id,
                manifest_id=delta.manifest_id,
                decision_id=decision_id,
            )
            new_head = accept_batch(store, [req], head, f'studio-accept:{uuid4().hex[:10]}')
            return {'head': asdict(new_head), 'decision_id': decision_id}

    def inspect_chapter_ledger(self, project_name: str, chapter_idx: int, *, branch: str = 'main') -> dict[str, Any]:
        with self._open_store(project_name) as store:
            if not store.managed_story():
                return {'managed_story': False}
            head = current_head(store, branch)
            st = chapter_state(store, head, int(chapter_idx))
            summ = chapter_summary(store, head, int(chapter_idx))
            idx_list = chapter_index(store, head)
            return {'managed_story': True, 'head': asdict(head), 'chapter_state': st, 'summary': summ, 'chapter_index': idx_list}

    def record_chapter_summary(self, project_name: str, chapter_idx: int, summary_text: str, *,
                               comparison: str | None = None, branch: str = 'main') -> dict[str, Any]:
        with self._open_store(project_name) as store:
            head = current_head(store, branch)
            current = chapter_summary(store, head, int(chapter_idx))
            if current.get('status') == 'drafts_pending' or 'input_sha256' not in current:
                raise ValueError('CHAPTER_SCOPE_INCOMPLETE: 本章仍有未接受的场景，请先完成审稿并接受后再填写章总结')
            body: dict[str, Any] = {'input_sha256': current['input_sha256'], 'summary': summary_text.strip()}
            if comparison and comparison.strip():
                body['comparison'] = comparison.strip()
            return chapter_summary(store, head, int(chapter_idx), body)

    def _list_plans(self, store: Store) -> list[dict[str, Any]]:
        rows = store.connection.execute(
            "SELECT id, status, validation, reason, started_at, ended_at FROM task_calls WHERE kind='plan' ORDER BY rowid DESC LIMIT 30"
        ).fetchall()
        plans: list[dict[str, Any]] = []
        for row in rows:
            entry = dict(row)
            if row['validation'] == 'VALID':
                try:
                    prop = show_plan(store, row['id'])
                    entry['scope'] = prop.scope
                    entry['candidate_cards'] = [asdict(c) for c in prop.candidate_cards]
                    entry['applied'] = prop.application is not None
                except Exception:
                    pass
            plans.append(entry)
        return plans

    def _list_jobs(self, store: Store) -> list[dict[str, Any]]:
        rows = store.connection.execute('SELECT id FROM novel_jobs ORDER BY rowid DESC LIMIT 30').fetchall()
        return [asdict(show_job(store, row['id'])) for row in rows]

    def create_novel_job(self, project_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            budget_raw = payload.get('budget') or {
                'max_calls': 40, 'context_char_limit': 32000, 'output_limit': 4096, 'max_revisions': 2,
            }
            req = JobRequest(
                mode=payload['mode'],
                budget=Budget(**budget_raw),
                branch_id=str(payload.get('branch_id') or 'main'),
                design_scope=str(payload.get('design_scope') or 'chapter'),
                brief_ref=payload.get('brief_ref', payload.get('brief_version')),
                parent_id=payload.get('parent_id'),
                scene_ids=list(payload.get('scene_ids', ())),
                governance_inputs=dict(payload.get('governance_inputs') or {}),
            )
            ref = start_job(store, req)
            return asdict(show_job(store, ref.id))

    def cancel_novel_job(self, project_name: str, job_id: str) -> dict[str, Any]:
        with self._open_store(project_name) as store:
            return asdict(cancel_job(store, job_id))

    # ---------- 6. 6-Corpus Material Desk & F2 Unified Issue Ledger ----------

    def search_materials(self, *, query: str = '', state: str = '', profile: str = '',
                         stage: str = '', limit: int = 40, offset: int = 0) -> dict[str, Any]:
        if stage and stage not in ORDER:
            raise ValueError('请选择新版六步流程中的资料步骤')
        if ensure_step_materials(self.workspace) is None:
            return {'available': False, 'total': 0, 'items': []}
        q = query.strip().casefold()
        matched = []
        for row in material_directory(self.workspace).values():
            if state and row['state'] != state or profile and row['profile'] != profile:
                continue
            if stage and stage not in row['files_by_step']:
                continue
            hay = f"{row['id']} {row['key']} {row['excerpt']} {row['path']}".casefold()
            if q and q not in hay:
                continue
            matched.append(row)
        offset = max(0, int(offset))
        limit = max(1, min(int(limit), 100))
        return {
            'available': True, 'total': len(matched), 'offset': offset, 'limit': limit,
            'items': [
                {'id': row['id'], 'key': row['key'], 'profile': row['profile'], 'state': row['state'],
                 'path': row['path'], 'meaning': row['excerpt'], 'stages': list(row['files_by_step'])}
                for row in matched[offset:offset + limit]
            ],
        }

    def get_material_detail(self, source_id: str) -> dict[str, Any]:
        from nw.materials.catalog import show_fragment
        from nw.materials.step_organizer import load_rules
        from nw.materials.work_catalog import original_text

        row = material_directory(self.workspace).get(source_id)
        if row is None:
            raise FileNotFoundError('这条资料不在当前六步资料索引中')
        fragment = show_fragment(self.workspace, source_id) if (self.workspace / 'materials/catalog.db').is_file() else None
        if fragment is not None and fragment['sha256'] != row['sha256']:
            raise ValueError('资料正文与当前索引不一致')
        usages = {}
        for step in load_rules()['steps']:
            files = row['files_by_step'].get(step['step_id'], ())
            if files:
                usages[step['step_id']] = '\n'.join(file['when_to_read'] for file in step['functional_files']
                                                       if file['title'] in files)
        return {
            'source': {key: row[key] for key in ('id', 'key', 'profile', 'path', 'sha256')},
            'source_state': row['state'], 'use_mode': 'optional_on_demand_reference',
            'meaning': row['excerpt'], 'original_text': original_text(fragment['text'])[0] if fragment else '',
            'routed_stages': list(row['files_by_step']), 'step_usages': usages,
            'functional_files': row['files_by_step'], 'source_issues': {},
        }

    def search_f2_ledger(self, *, query: str = '', disposition: str = '', corpus: str = '',
                         limit: int = 50, offset: int = 0) -> dict[str, Any]:
        rows = self._get_ledger()
        q = query.strip().lower()
        disp_filter = disposition.strip().lower()
        corp_filter = corpus.strip().lower()
        matched: list[dict] = []
        corpora = Counter()
        dispositions = Counter()
        for r in rows:
            loc = r.get('source_locator') if isinstance(r.get('source_locator'), dict) else {}
            c_val = str(r.get('corpus') or r.get('source_file') or r.get('path') or loc.get('path') or '未分类')
            d_val = str(r.get('disposition') or r.get('status') or r.get('action') or r.get('severity') or 'unknown')
            corpora[c_val] += 1
            dispositions[d_val] += 1
            if disp_filter and disp_filter not in d_val.lower():
                continue
            if corp_filter and corp_filter not in c_val.lower():
                continue
            if q and q not in json.dumps(r, ensure_ascii=False).lower():
                continue
            matched.append(r)
        offset = max(0, int(offset))
        limit = max(1, min(int(limit), 100))
        return {
            'available': self.ledger_path.is_file(),
            'total': len(matched),
            'offset': offset,
            'limit': limit,
            'facets': {
                'corpora': dict(corpora.most_common(20)),
                'dispositions': dict(dispositions.most_common(20)),
            },
            'items': matched[offset: offset + limit],
        }

    # ---------- 7. Model Routing & Safe API Configuration ----------

    def get_routing_config(self) -> dict[str, Any]:
        env_checks = {}
        for env_name in ('NW_API_KEY', 'NOVEL_GATEWAY_API_KEY', 'ANTHROPIC_COMPAT_API_KEY', 'OPENAI_API_KEY', 'GEMINI_API_KEY'):
            env_checks[env_name] = bool(os.environ.get(env_name))
        current: dict[str, Any] | None = None
        valid = False
        error = None
        if self.config_path.is_file():
            try:
                cfg = load_config(self.config_path)
                valid = True
                if cfg.api_key_env:
                    env_checks[cfg.api_key_env] = bool(os.environ.get(cfg.api_key_env))
                for spec in cfg.stage_models.values():
                    if spec.get('api_key_env'):
                        env_checks[spec['api_key_env']] = bool(os.environ.get(spec['api_key_env']))
                current = {
                    'provider': cfg.provider,
                    'base_url': cfg.base_url,
                    'model': cfg.model,
                    'api_key_env': cfg.api_key_env,
                    'timeout': cfg.timeout,
                    'context_window_tokens': cfg.context_window_tokens,
                    'stage_overrides': tomllib.loads(self.config_path.read_text(encoding='utf-8')).get('stage_models', {}),
                    'params': cfg.params,
                    'workspace': str(cfg.workspace),
                    'source_driven': cfg.source_driven,
                    'stage_models': cfg.stage_models,
                }
            except ConfigRequired as exc:
                error = str(exc)
                try:
                    current = tomllib.loads(self.config_path.read_text(encoding='utf-8'))
                except Exception:
                    current = None
        mode = 'configured_ready' if valid else 'offline_sandbox'
        return {
            'mode': mode,
            'valid': valid,
            'error': error,
            'config_path': str(self.config_path),
            'current': current,
            'repository_managed': bool(getattr(self, 'repository_sync', None)
                                       and self.repository_sync.enabled),
            'env_present': env_checks,
            'presets': ROUTING_PRESETS,
            'design_stages': [{'stage': s, **STAGE_LABELS[s]} for s in ORDER],
            'runtime_stages': [{'stage': s, **meta} for s, meta in RUNTIME_STAGE_LABELS.items()],
        }

    def render_config_toml(self, payload: dict[str, Any]) -> str:
        model = payload.get('model') or {}
        provider = str(model.get('provider') or 'openai_compat').strip()
        base_url = str(model.get('base_url') or '').strip()
        model_name = str(model.get('model') or '').strip()
        api_key_env = str(model.get('api_key_env') or '').strip()
        raw_timeout = model.get('timeout', 120)
        timeout = 120.0 if raw_timeout in (None, '') else float(raw_timeout)
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('调用超时必须是大于 0 的有限数值')

        def check_toml_key(key: str, label: str) -> str:
            if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', key):
                raise ValueError(f'无效的{label}字段名：{key}')
            return key

        if _SECRET_LIKE_RE.match(api_key_env):
            raise ValueError('安全拦截：api_key_env 只能填写环境变量名（如 NOVEL_GATEWAY_API_KEY），严禁直接粘贴密钥明文！')
        if api_key_env and not _ENV_NAME_RE.match(api_key_env):
            raise ValueError('api_key_env 必须是合法的环境变量名（字母/数字/下划线）')
        if not base_url:
            raise ValueError('请填写 API 服务地址')
        if not model_name:
            raise ValueError('请填写模型名称')
        if provider == 'openai_compat' and not api_key_env:
            raise ValueError('请填写保存 API 密钥的环境变量名称')

        lines = [
            '# 由 07_新框架_v0 小说工作流客户端生成（严禁在此文件写入 API Key 明文）',
            '[model]',
            f'provider = {json.dumps(provider)}',
            f'base_url = {json.dumps(base_url)}',
            f'model = {json.dumps(model_name)}',
            f'api_key_env = {json.dumps(api_key_env)}',
            f'timeout = {timeout:g}',
            *([f"context_window_tokens = {model_window(model['context_window_tokens'])}"]
              if model.get('context_window_tokens') is not None else []),
            '',
            '[params]',
        ]
        for k, v in (payload.get('params') or {}).items():
            if v is not None:
                lines.append(f'{check_toml_key(k, "采样参数")} = {json.dumps(v)}')
        lines.extend([
            '',
            '[paths]',
            f'workspace = {json.dumps(self.workspace.relative_to(self.config_path.parent).as_posix() if self.workspace.is_relative_to(self.config_path.parent) else str(self.workspace))}',
            '',
            '[workflow]',
            f'source_driven = {"true" if payload.get("source_driven", True) else "false"}',
        ])
        stage_models = payload.get('stage_models') or {}
        if stage_models:
            lines.append('')
            for stage_name, spec in stage_models.items():
                if not spec:
                    continue
                stage_key = check_toml_key(stage_name, '步骤模型')
                if isinstance(spec, str):
                    lines.append(f'[stage_models.{stage_key}]')
                    lines.append(f'model = {json.dumps(spec)}')
                elif isinstance(spec, dict) and any(
                    spec.get(k) not in (None, '', {})
                    for k in ('provider', 'base_url', 'model', 'api_key_env', 'timeout', 'context_window_tokens', 'params')
                ):
                    sp_env = str(spec.get('api_key_env') or '').strip()
                    if _SECRET_LIKE_RE.match(sp_env):
                        raise ValueError(f'安全拦截：stage_models.{stage_key}.api_key_env 严禁填写密钥明文！')
                    if sp_env and not _ENV_NAME_RE.match(sp_env):
                        raise ValueError(f'stage_models.{stage_key}.api_key_env 必须是合法的环境变量名')
                    lines.append(f'[stage_models.{stage_key}]')
                    for field in ('provider', 'base_url', 'model', 'api_key_env', 'timeout'):
                        if field in spec and spec[field] not in (None, ''):
                            if field == 'timeout':
                                val = float(spec[field])
                                if not math.isfinite(val) or val <= 0:
                                    raise ValueError(f'stage_models.{stage_key}.timeout 必须是大于 0 的有限数值')
                                lines.append(f'timeout = {val:g}')
                            else:
                                lines.append(f'{field} = {json.dumps(spec[field])}')
                    if spec.get('context_window_tokens') not in (None, ''):
                        lines.append(f"context_window_tokens = {model_window(spec['context_window_tokens'])}")
                    if isinstance(spec.get('params'), dict) and spec['params']:
                        lines.append(f'[stage_models.{stage_key}.params]')
                        for pk, pv in spec['params'].items():
                            if pv is not None:
                                lines.append(f'{check_toml_key(pk, "步骤采样参数")} = {json.dumps(pv)}')
        return '\n'.join(lines) + '\n'

    def save_routing_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        toml_text = self.render_config_toml(payload)
        tmp = self.config_path.parent / f'.config_validate_{uuid4().hex[:8]}.toml'
        try:
            tmp.write_text(toml_text, encoding='utf-8')
            load_config(tmp)
            tmp.replace(self.config_path)
        finally:
            tmp.unlink(missing_ok=True)
        return {'saved': True, 'toml': toml_text, 'status': self.get_routing_config()}
