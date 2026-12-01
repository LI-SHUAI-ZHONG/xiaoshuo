"""Regression tests for audited Studio backend/frontend and workflow fixes."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import pytest

from nw.config import ROOT
from nw.novel_store import JobRequest, start_job
from nw.store import Store
from nw.story_state import adopt_story, current_head, revision_state
from nw.studio.api import StudioService
from nw.studio.corpus_methods import manual_method
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.studio.repository import RepositorySync
from nw.studio.repository_git import SyncError, shared_config_safe
from nw.studio.server import create_studio_server
from nw.task_models import Budget
from corpus_fixture import CorpusModel, make_book, start_analysis
from story_fixture import baseline
from test_studio_project_methods import desktop_api


def test_save_author_card_applies_settings_and_handles_null_story_order(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    proj = studio.create_project('book1', '测试')
    with studio._open_store('book1') as store:
        adopt_story(store, baseline(), {})
        ch = store.add_chapter(1, '第一章')
        sc = store.add_scene(ch.id, 1, '{"title":"场1"}')
    saved_world = studio.save_author_card('book1', {
        'card_id': 'rule-1',
        'kind': 'world',
        'body': {'title': '法则', 'rule': '不能无凭施法', 'limits': '仅限白昼'},
        'auto_approve': True,
        'apply_to_branch': True,
    })
    assert saved_world['card_id'] == 'rule-1'
    with studio._open_store('book1') as store:
        snap = revision_state(store, current_head(store, 'main'))
        assert any(s['card_id'] == 'rule-1' for s in snap['settings'])
    saved_scene = studio.save_author_card('book1', {
        'card_id': 'scene-card-1',
        'kind': 'scene',
        'body': {'title': '场1卡', 'goal': '探查', 'pov': '沈砚'},
        'bind_scene_id': sc.id,
        'story_order': None,
    })
    link = studio.add_card_link('book1', 'rule-1', 1, 'depends_on', saved_scene['card_id'], 1)
    assert link['relation'] == 'depends_on'


def test_list_jobs_reads_novel_jobs_and_search_clamps_bounds(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    studio.create_project('book2', '任务列表')
    with studio._open_store('book2') as store:
        store.add_brief('需求')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest('design', design_scope='book', budget=Budget(10, 8000, 1000)))
    listed = studio.list_jobs('book2')['jobs']
    assert len(listed) == 1 and listed[0]['id'] == job.id and listed[0]['scope'] == 'book'
    res = studio.search_f2_ledger(limit=-5, offset=-10)
    assert res['offset'] == 0 and res['limit'] == 1


def test_render_config_toml_validates_keys_timeouts_and_preserves_provider_overrides(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'studio.config.toml')
    with pytest.raises(ValueError, match='超时'):
        studio.render_config_toml({'model': {'provider': 'ollama', 'base_url': 'http://127.0.0.1:11434',
                                             'model': 'qwen', 'timeout': 0}})
    with pytest.raises(ValueError, match='无效'):
        studio.render_config_toml({'model': {'provider': 'ollama', 'base_url': 'http://127.0.0.1:11434',
                                             'model': 'qwen'}, 'params': {'bad\n[x]': 1}})
    toml_text = studio.render_config_toml({
        'model': {'provider': 'openai_compat', 'base_url': 'https://api.example.test/v1',
                  'model': 'main-m', 'api_key_env': 'TEST_KEY', 'timeout': 60},
        'stage_models': {'write': {'provider': 'ollama', 'base_url': 'http://127.0.0.1:11434'}},
    })
    assert '[stage_models.write]' in toml_text and 'provider = "ollama"' in toml_text


def test_shared_config_safe_allows_ollama_params(tmp_path: Path) -> None:
    cfg = tmp_path / 'studio.config.toml'
    cfg.write_text(
        '[model]\nprovider = "ollama"\nbase_url = "http://127.0.0.1:11434"\nmodel = "qwen2.5:14b"\n'
        'api_key_env = ""\ntimeout = 120\n\n[params]\ntemperature = 0.3\nnum_predict = 2048\n\n'
        '[paths]\nworkspace = "workspace"\n\n[workflow]\nsource_driven = true\n',
        encoding='utf-8',
    )
    shared_config_safe(cfg)


def test_repository_mutation_blocks_when_git_init_failed(tmp_path: Path) -> None:
    proj = tmp_path / 'proj'
    ws = proj / 'workspace'
    ws.mkdir(parents=True)
    (proj / 'studio.repository.toml').write_text('[sync]\nenabled = true\nremote = "..bad"\n', encoding='utf-8')
    svc = StudioService(ws, config_path=proj / 'studio.config.toml')
    repo = RepositorySync(svc, project=proj)
    assert repo.enabled is True and repo.git is None
    with pytest.raises(SyncError, match='RESTART|尚未就绪'):
        with repo.mutation():
            pass


def test_manual_method_defaults_version_and_server_returns_400_on_type_error(tmp_path: Path, monkeypatch) -> None:
    lib = LibraryService(tmp_path / 'lib')
    provider = CorpusModel()
    book, _, _ = start_analysis(lib, monkeypatch, provider)
    rec = lib.get_corpus(book['id'])
    lib.review_corpus(book['id'], {'version': rec['version'], 'decision': 'approve',
                                   'note': '核对通过', 'accept_limitations': True})
    tid = lib.get_corpus(book['id'])['body']['threads'][0]['id']
    draft = manual_method(lib, book['id'], {'thread_ids': [tid]})
    assert draft['structure_origin']['structure_version'] == rec['version']

    server = create_studio_server(StudioService(tmp_path / 'srv'), port=0)
    import threading
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        conn.request('POST', '/api/projects', json.dumps({'dir_name': 'p1', 'title': 't'}).encode(),
                     {'Content-Type': 'application/json'})
        assert conn.getresponse().status == 201
        conn.request('POST', '/api/projects/p1/scenes/s1/delta', json.dumps({'draft_id': 123, 'story_order': []}).encode(),
                     {'Content-Type': 'application/json'})
        resp = conn.getresponse()
        assert resp.status in (400, 404)
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=5)


def test_frontend_fixed_guards_present() -> None:
    js_root = ROOT / 'src' / 'nw' / 'studio' / 'static' / 'js'
    decisions = (js_root / 'pages' / 'studio-decisions.js').read_text(encoding='utf-8')
    assert "action==='reject'" in decisions
    settings = (js_root / 'pages' / 'settings.js').read_text(encoding='utf-8')
    assert "!old.provider||old.provider==='openai_compat'" not in settings
    timeline = (js_root / 'components' / 'Timeline.js').read_text(encoding='utf-8')
    for key in ('branch:', 'method_configuration:', 'confirmation:'):
        assert key in timeline
    corpus = (js_root / 'pages' / 'corpus.js').read_text(encoding='utf-8')
    assert 't?`<button' in corpus
    wizard = (js_root / 'pages' / 'wizard.js').read_text(encoding='utf-8')
    assert 'showProjectCardSaved' in wizard and '/kb/step-blueprint' in wizard
    kb = (js_root / 'pages' / 'kb.js').read_text(encoding='utf-8')
    assert 'allSlot=await api.get' in kb


def test_book_directions_creation_input_forwards_length_hierarchy_and_methods(tmp_path: Path) -> None:
    from nw.book_directions import _creation_input
    from nw.novel_store import Journal

    with Store(tmp_path / 'dir', create=True, test_mode=True) as store:
        store.init_project('测试书')
        store.add_brief('主角追查失踪记录。')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest(
            'design',
            design_scope='book',
            budget=Budget(10, 32000, 2000),
            planning_hierarchy=True,
            production_method_policy={'policy': 'project-corpus-methods-v1', 'tasks': ['hook'],
                                      'type_ids': ['GENRE_XUANYI'], 'preferred_methods': {'m1': 1}},
            governance_inputs={
                'type_selection': {'creation_plan': {'types': [{'id': 'GENRE_XUANYI', 'name': '悬疑'}]}},
                'plot_design': {'length_policy': {'target_words': 300000, 'chapter_count': 60}},
                'world_design': {'cast_sample_reference': {'source': 'sample-1'}},
            },
        ))
        pkg = _creation_input(Journal(store, job.id))
        assert pkg['planning_hierarchy'] is True
        assert pkg['length_policy'] == {'target_words': 300000, 'chapter_count': 60}
        assert pkg['cast_sample_reference'] == {'source': 'sample-1'}
        assert pkg['production_methods']['preferred_methods'] == {'m1': 1}


def test_volume_blueprint_exposes_only_the_current_volume_design(tmp_path: Path) -> None:
    from nw.materials.phase_routes import REQUIRES

    studio = StudioService(tmp_path)
    current = studio.pipeline_blueprint('volume')
    assert [row['stage'] for row in current['design_steps']] == ['volume_outline']
    [volume] = current['design_steps']
    assert volume['requires'] == list(REQUIRES['volume_outline'])
    assert 'chapter_card' == volume['execution']['next_step']
    assert [row['stage'] for row in current['runtime_steps']] == ['draft_chapter', 'review_and_update']


def test_configure_methods_manual_to_auto_invokes_freeze_automatic_policy(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True)
    created = app.create({
        'title': '手动切自动', 'idea': '排查印记来源。',
        'genre_ids': ['GENRE_XUANYI'], 'design_mode': 'manual',
    })
    ident = created['novel']['id']
    with pytest.raises(ValueError, match='AUTO_RECOMMENDATIONS_MISSING'):
        app.configure_methods(ident, {'policy': {'recommendation_mode': 'auto', 'max_methods': 3},
                                      'reason': '切换为AI自动推荐'})


def test_progress_retains_book_design_tree_beyond_thirty_jobs(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True)
    created = app.create({
        'title': '长篇保留设计树', 'idea': '多章后仍可查看全书设计。',
        'genre_ids': ['GENRE_XUANYI'], 'design_mode': 'manual',
    })
    novel = created['novel']
    app.confirm_project_card(novel['id'], {'sha256': created['project_card']['sha256']})
    with app.open_store(novel) as store:
        opening = app._new_job(app.db.get(novel['id']), {}, store)
        ch = store.add_chapter(1, '第一章')
        sc = store.add_scene(ch.id, 1, '{"title":"场1"}')
        for _ in range(32):
            start_job(store, JobRequest('write', scene_ids=[sc.id], budget=Budget(4, 8000, 1000)))
    progress = app.progress(novel['id'])
    [opening_node] = [node for node in progress['tree'] if node['id'] == f'{opening}:book']
    assert [child['stage'] for child in opening_node['children']] == [
        'book_outline', 'story_cards', 'volume_outline', 'chapter_card',
    ]


def test_render_config_toml_empty_stage_window_and_frontend_branch_wizard_guards(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'studio.config.toml')
    toml_text = studio.render_config_toml({
        'model': {'provider': 'ollama', 'base_url': 'http://127.0.0.1:11434', 'model': 'qwen'},
        'stage_models': {'write': {'model': 'qwen-writer', 'context_window_tokens': ''}},
    })
    assert 'qwen-writer' in toml_text and 'context_window_tokens' not in toml_text
    js_root = ROOT / 'src' / 'nw' / 'studio' / 'static' / 'js'
    assert 'wizardDirectionReview' in (js_root / 'pages' / 'wizard.js').read_text(encoding='utf-8')
    assert 'prevBranch !== nextBranch' in (js_root / 'pages' / 'studio.js').read_text(encoding='utf-8')
    assert 'passage_sequences?.[sequence.kind]' in (js_root / 'pages' / 'corpus_view.js').read_text(encoding='utf-8')


def test_plan_remote_deletions_allows_removed_aux_files_on_matching_book(tmp_path: Path) -> None:
    from nw.studio.repository_books import plan_remote_deletions

    ws, staged = tmp_path / 'ws', tmp_path / 'staged'
    (ws / 'library').mkdir(parents=True)
    (staged / 'library').mkdir(parents=True)
    with Store(ws / 'b1', create=True, test_mode=True) as s:
        proj = s.init_project('同书')
    (staged / 'b1').mkdir()
    import shutil
    shutil.copy2(ws / 'b1' / 'nw.db', staged / 'b1' / 'nw.db')
    local = {'library/library.db', 'library/old.json', 'b1/nw.db', 'b1/exports/old.txt'}
    expected = {'library/library.db', 'b1/nw.db'}
    assert plan_remote_deletions(staged, ws, ws, local, expected) == []


def test_accept_scene_through_production_and_repo_writable_guard(tmp_path: Path) -> None:
    from types import SimpleNamespace

    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True)
    created = app.create({
        'title': '单场接受测试', 'idea': '检验事件和读写守卫。',
        'genre_ids': ['GENRE_XUANYI'], 'design_mode': 'manual',
    })
    ident, pdir = created['novel']['id'], created['novel']['project_dir']
    with app.open_store(created['novel']) as store:
        ch = store.add_chapter(1, '第一章')
        sc = store.add_scene(ch.id, 1, '{"title":"场1"}')
    draft = studio.save_manual_draft(pdir, sc.id, '手工撰写的一场正文。')['draft']
    delta = studio.save_manual_delta(pdir, {'draft_id': draft['id'], 'operations': []})['delta']
    res = app.accept_scene(ident, sc.id, {'draft_id': draft['id'], 'delta_id': delta['id'], 'reason': '手工审核通过'})
    assert res['head']['revision'] == 1
    assert any(ev['kind'] == 'confirmation' for ev in app.timeline(ident)['events'])

    studio.repository_sync = SimpleNamespace(enabled=True, _draining=False, restore_required=True,
                                            check_running_source=lambda: False)
    assert app._repo_writable() is False

    res_cfg = app.configure_methods(ident, {'policy': {'tasks': ['hook'], 'preferred_methods': {'m9': 2}},
                                            'reason': '人工指定方法偏好'})
    assert res_cfg['policy']['preferred_methods'] == {'m9': 2}


def test_corpus_not_observed_domain_and_nonstory_preamble_do_not_block_roster_approval(tmp_path: Path) -> None:
    from nw.studio.corpus_catalog import DOMAINS, OVERVIEW
    from nw.studio.corpus_checks import graph_issues
    from nw.studio.corpus_index import empty_document

    text = '书籍信息：神通者\n【简介】异骨设定。\n第0章 新书感言\n感谢支持！\n第1章 雷火馆\n林动推门而入，接过木牌。'
    lib = LibraryService(tmp_path / 'ws')
    book = lib.import_book({'title': '前言测试', 'filename': 'preamble.txt', 'text': text})
    lib.review_book(book['id'], {'types': ['GENRE_XUANHUAN'], 'decompose': False})
    doc = empty_document(text, 'complete', '含简介与感言的完整文本')
    doc['overview'] = {k: '全书主线完整核对' for k in OVERVIEW}
    ch1 = next(u for u in doc['units'] if '第1章' in u['title'])
    ch0 = next(u for u in doc['units'] if '第0章' in u['title'])
    q1 = '林动推门而入，接过木牌。'
    q_head = '第0章 新书感言'
    doc['evidence'] = [
        {'id': 'e1', 'start': text.index(q1), 'end': text.index(q1) + len(q1), 'quote': q1, 'explanation': '第一章出场'},
        {'id': 'e0', 'start': ch0['start'], 'end': ch0['start'] + len(q_head), 'quote': q_head, 'explanation': '感言章名', 'text_role': 'heading'},
    ]
    doc['characters'] = [{'id': 'p1', 'name': '林动', 'canonical_id': None, 'role': '主角', 'goal': '入会', 'initial_state': '初入', 'final_state': '领牌', 'evidence_ids': ['e1']}]
    doc['events'] = [
        {'id': 'ov1', 'unit_id': ch1['id'], 'granularity': 'overview', 'parent_event_ids': [], 'story_order': 1,
         'summary': '入会领牌', 'characters': ['p1'], 'goal': '进馆', 'conflict': '门槛', 'choice': '推门', 'cost': '无', 'result': '领牌',
         'information_before': '', 'information_after': '', 'emotion_before': '', 'emotion_after': '', 'evidence_ids': ['e1']},
        {'id': 'ev1', 'unit_id': ch1['id'], 'granularity': 'detail', 'parent_event_ids': ['ov1'], 'story_order': 1,
         'summary': '推门领牌', 'characters': ['p1'], 'goal': '进馆', 'conflict': '门槛', 'choice': '推门', 'cost': '无', 'result': '领牌',
         'information_before': '', 'information_after': '', 'emotion_before': '', 'emotion_after': '', 'evidence_ids': ['e1']},
    ]
    doc['threads'] = [
        {'id': 'tr1', 'domain': 'cast_roster', 'title': '林动出场', 'status': 'resolved', 'characters': ['p1'], 'node_ids': ['ev1'],
         'initial_state': '馆外', 'final_state': '领牌', 'explanation': '主角出场',
         'details': {'presence': 'onstage', 'subject_kind': 'individual', 'standing': 'protagonist', 'function_kind': 'driver',
                     'chapter_function': '推动入会', 'appearance_evidence': 'e1', 'standing_evidence': 'e1'}, 'evidence_ids': ['e1']},
    ]
    doc['domains'] = [
        {'domain': d, 'status': 'observed' if d == 'cast_roster' else 'not_observed',
         'explanation': '已核实阵容' if d == 'cast_roster' else '本段未观察到',
         'evidence_ids': ['e1'] if d == 'cast_roster' else []}
        for d in DOMAINS
    ]
    saved = lib.save_corpus(book['id'], {'expected_version': 0, 'body': doc, 'reviewed_units': [u['id'] for u in doc['units'] if u['level'] == 'chapter']})
    assert not any(i['severity'] == 'error' for i in saved['issues']), saved['issues']
    assert graph_issues(saved['body'], len(text), saved['coverage'], content=text) == []
    approved = lib.review_corpus(book['id'], {'version': 1, 'decision': 'approve', 'note': '非故事前言不阻断阵容核对'})
    assert approved['available'] is True


def test_corpus_calls_extract_fence_null_end_and_crlf_locate(tmp_path: Path) -> None:
    from nw.studio.corpus_calls import parse_result
    from nw.studio.corpus_merge import resolve_fragment
    from nw.studio.corpus_index import empty_document

    assert parse_result({'finish_reason': 'complete', 'text': '```json {"events":[]}```'}, lambda x: x) == {'events': []}
    assert parse_result({'finish_reason': 'complete', 'text': '说明如下：\n```json\n{"ok": 1}\n```'}, lambda x: x) == {'ok': 1}

    text = '第一章\r\n第一行正文。\r\n第二行正文。'
    lib = LibraryService(tmp_path / 'ws')
    book = lib.import_book({'title': 'CRLF测试', 'filename': 'crlf.txt', 'text': text})
    lib.review_book(book['id'], {'types': ['GENRE_XUANYI'], 'decompose': False})

    located = lib.locate_method_evidence({'book_id': book['id'], 'quote': '第一行正文。\n第二行正文。', 'explanation': '跨行摘录'})
    assert located['quote'] == '第一行正文。\r\n第二行正文。'
    assert text[located['start']:located['end']] == located['quote']

    doc = empty_document(text)
    ch = next(u for u in doc['units'] if u['level'] == 'chapter')
    patch = resolve_fragment(
        {'characters': [], 'events': [{'id': 'M00001_ev1', 'unit_id': ch['id'], 'granularity': 'overview',
                                       'parent_event_ids': [], 'story_order': None, 'summary': '两行事件',
                                       'characters': [], 'goal': '', 'conflict': '', 'choice': '', 'cost': '',
                                       'result': '继续', 'information_before': '', 'information_after': '',
                                       'emotion_before': '', 'emotion_after': '', 'evidence_ids': ['M00001_q1']}],
         'evidence': [{'id': 'M00001_q1', 'start': None, 'end': None, 'quote': '第一行正文。', 'explanation': '唯一引文'}]},
        doc, text, span={'unit_id': ch['id'], 'start': ch['start'], 'end': ch['end']}, prefix='M00001', phase='survey',
    )
    assert patch['evidence'][0]['start'] == text.index('第一行正文。')


def test_kb_method_origin_binding_expression_narration_reclassify_and_downstream(tmp_path: Path) -> None:
    from nw.studio.corpus_catalog import DOMAINS, OVERVIEW
    from nw.studio.corpus_index import empty_document
    from nw.studio.corpus_methods import approved_structures_summary
    text = '第1章 起步\n林渊紧握残玉，低声自语。'
    lib = LibraryService(tmp_path / 'ws')
    book = lib.import_book({'title': '结构绑定测试书', 'filename': 'bind.txt', 'text': text})
    lib.review_book(book['id'], {'types': ['GENRE_XUANHUAN'], 'decompose': False})
    doc = empty_document(text, 'complete', '单章完整测试文本')
    doc['overview'] = {k: '主线核对' for k in OVERVIEW}
    ch = next(u for u in doc['units'] if u['level'] == 'chapter')
    q = '林渊紧握残玉，低声自语。'
    doc['evidence'] = [{'id': 'e1', 'start': text.index(q), 'end': text.index(q) + len(q), 'quote': q, 'explanation': '叙述细节'}]
    doc['characters'] = [{'id': 'p1', 'name': '林渊', 'canonical_id': None, 'role': '主角', 'goal': '求存', 'initial_state': '弱', 'final_state': '坚定', 'evidence_ids': ['e1']}]
    doc['events'] = [
        {'id': 'ov1', 'unit_id': ch['id'], 'granularity': 'overview', 'parent_event_ids': [], 'story_order': 1, 'summary': '握玉自语', 'characters': ['p1'], 'goal': '求存', 'conflict': '危境', 'choice': '握玉', 'cost': '无', 'result': '稳住心神', 'information_before': '', 'information_after': '', 'emotion_before': '', 'emotion_after': '', 'evidence_ids': ['e1']},
        {'id': 'ev1', 'unit_id': ch['id'], 'granularity': 'detail', 'parent_event_ids': ['ov1'], 'story_order': 1, 'summary': '林渊握玉', 'characters': ['p1'], 'goal': '求存', 'conflict': '危境', 'choice': '握玉', 'cost': '无', 'result': '稳住心神', 'information_before': '', 'information_after': '', 'emotion_before': '', 'emotion_after': '', 'evidence_ids': ['e1']},
    ]
    doc['threads'] = [
        {'id': 't_narr', 'domain': 'narration', 'title': '握玉呈现心理', 'status': 'resolved', 'characters': ['p1'], 'node_ids': ['ev1'],
         'initial_state': '紧张', 'final_state': '镇定', 'explanation': '以动作承载内心',
         'details': {'time_order': '当下即时', 'presentation': '动作与低语并呈', 'voice_access': '第三人称贴近林渊',
                     'claim_status': 'stated', 'causal_basis': '', 'character_response': '林渊自语稳心', 'reader_effect': '读者察觉残玉重要'},
         'evidence_ids': ['e1']},
        {'id': 't_roster', 'domain': 'cast_roster', 'title': '林渊在场', 'status': 'resolved', 'characters': ['p1'], 'node_ids': ['ev1'],
         'initial_state': '单独在场', 'final_state': '仍在场', 'explanation': '主角出场',
         'details': {'presence': 'onstage', 'subject_kind': 'individual', 'standing': 'protagonist', 'function_kind': 'driver',
                     'chapter_function': '推动自救', 'appearance_evidence': 'e1', 'standing_evidence': 'e1'}, 'evidence_ids': ['e1']},
    ]
    doc['domains'] = [
        {'domain': d, 'status': 'observed' if d in ('narration', 'cast_roster') else 'not_observed',
         'explanation': '已观察' if d in ('narration', 'cast_roster') else '本篇未见',
         'evidence_ids': ['e1'] if d in ('narration', 'cast_roster') else []}
        for d in DOMAINS
    ]
    lib.save_corpus(book['id'], {'expected_version': 0, 'body': doc, 'reviewed_units': [ch['id']]})
    lib.review_corpus(book['id'], {'version': 1, 'decision': 'approve', 'note': '已批准结构'})

    summaries = approved_structures_summary(lib)
    assert len(summaries) == 1 and len(summaries[0]['threads']) == 2

    ev = lib.locate_method_evidence({'book_id': book['id'], 'quote': q, 'explanation': '表达指导证据'})
    method_body = {
        'title': '动作载体文风方法', 'tasks': ['expression'], 'scopes': ['chapter'], 'type_tags': ['GENRE_XUANHUAN'],
        'applicability': ['贴近视角下须通过细微动作展现心理压力'],
        'prerequisites': [{'key': 'i1', 'input_kind': 'chapter_card', 'artifact': '章节卡', 'requirement': '已确定在场人物与心理压力'}],
        'operations': [{'key': 'op1', 'instruction': '用掌心物件动作代替直白心理描写', 'input_keys': ['i1'], 'output_keys': ['o1']}],
        'outputs': [{'key': 'o1', 'stage': 'draft_chapter', 'field': 'prose', 'artifact_kind': 'stage_product', 'description': '表达节拍指导'}],
        'downstream': [
            {'output_key': 'o1', 'consumer': 'review_and_update', 'usage': '核查动作节拍可读性'},
        ],
        'acceptance': [{'output_key': 'o1', 'check': '动作与心理压力一致', 'evidence_required': '正文动作段落'}],
        'evidence': [ev], 'non_applicability': ['远景概览跳跃段不适用'],
    }
    standalone = lib.save_method({'body': method_body, 'expected_version': 0})
    assert standalone['runtime_integration'] == 'requires_approved_structure'
    bound = lib.bind_method_origin(standalone['id'], {'expected_version': 1, 'book_id': book['id'], 'thread_ids': ['t_narr']})
    assert bound['version'] == 2 and bound['runtime_integration'] == 'project_design_and_review'
    approved_method = lib.review_method(bound['id'], {'version': 2, 'decision': 'approve', 'note': '已绑定结构并独立批准'})
    assert approved_method['current_for_production'] is True

    from nw.production_methods.sources import step_method_references

    recs = step_method_references(lib.workspace, 'draft_chapter', ['GENRE_XUANHUAN'])
    assert any(r['method_id'] == approved_method['id'] for r in recs)

    with pytest.raises(ValueError, match='已有衍生方法依赖原确认类型'):
        lib.reclassify_book(book['id'], {'types': ['GENRE_XUANYI'], 'grade': 'A', 'note': '冲突缩减'})
    reclassified = lib.reclassify_book(book['id'], {'types': ['GENRE_XUANHUAN', 'GENRE_QIHUAN'], 'grade': 'S', 'note': '增补副类型'})
    assert set(reclassified['confirmed_types']) == {'GENRE_XUANHUAN', 'GENRE_QIHUAN'} and reclassified['grade'] == 'S'

    js_root = ROOT / 'src' / 'nw' / 'studio' / 'static' / 'js'
    assert 'deleteCorpusRecord' in (js_root / 'pages' / 'corpus_editor.js').read_text(encoding='utf-8')
    assert 'origin_book_id' in (js_root / 'pages' / 'methods.js').read_text(encoding='utf-8')
    staging = (js_root / 'pages' / 'staging.js').read_text(encoding='utf-8')
    assert '拆解库' in staging and '拆解仓库' in staging and '一键拆书' in staging and '一键提取知识' in staging and 'renderCorpus(ctx,book' in staging
    assert 'materials/detail' in (js_root / 'pages' / 'kb.js').read_text(encoding='utf-8')
    assert 'current_for_production' in (js_root / 'pages' / 'atlas.js').read_text(encoding='utf-8')


def test_nonstory_preamble_preserves_cast_distribution_and_genre_samples(tmp_path: Path) -> None:
    from nw.studio.cast_samples import genre_cast_samples
    from nw.studio.corpus_cast import cast_distribution
    from nw.studio.corpus_catalog import DOMAINS, FIELDS, OVERVIEW
    from nw.studio.corpus_index import empty_document

    p1 = '阿霜递过路引，老许接过并核验印记。'
    p2 = '被称作小霜的阿霜登舟，秦师傅拦住船头。'
    text = f'书名简介内容。\n第0章 新书感言\n感谢读者支持。\n# 第一章 渡口\n{p1}\n# 第二章 登舟\n{p2}'
    lib = LibraryService(tmp_path / 'ws')
    book = lib.import_book({'title': '带感言完整样本', 'filename': 'preamble.txt', 'text': text})['id']
    lib.review_book(book, {'types': ['GENRE_XUANYI'], 'decompose': False})

    doc = empty_document(text, extent='complete', note='含简介与新书感言的完整文本')
    chapters = [u for u in doc['units'] if u['level'] == 'chapter']
    assert len(chapters) == 4  # preamble + 第0章 新书感言 + 第一章 + 第二章
    c1, c2 = chapters[2]['id'], chapters[3]['id']
    doc['overview'] = dict.fromkeys(OVERVIEW, '核对过全书主线')
    doc['evidence'] = [
        {'id': 'q0', 'start': text.index('感谢读者支持。'), 'end': text.index('感谢读者支持。') + len('感谢读者支持。'),
         'quote': '感谢读者支持。', 'explanation': '作者感言', 'text_role': 'reader_address'},
        {'id': 'q1', 'start': text.index(p1), 'end': text.index(p1) + len(p1), 'quote': p1, 'explanation': '第一章事件'},
        {'id': 'q2', 'start': text.index(p2), 'end': text.index(p2) + len(p2), 'quote': p2, 'explanation': '第二章事件'},
    ]
    for key, name, alias, q in [('a', '阿霜', None, 'q1'), ('x', '小霜', 'a', 'q2'), ('b', '老许', None, 'q1'), ('c', '秦师傅', None, 'q2')]:
        doc['characters'].append({**dict.fromkeys(FIELDS['characters'], ''), 'id': key, 'name': name,
                                  'canonical_id': alias, 'evidence_ids': [q]})
    doc['events'] = [
        {**dict.fromkeys(FIELDS['events'], ''), 'id': 'o1', 'unit_id': c1, 'granularity': 'overview',
         'parent_event_ids': [], 'story_order': 1, 'summary': p1, 'result': '完成核验', 'characters': ['a', 'b'], 'evidence_ids': ['q1']},
        {**dict.fromkeys(FIELDS['events'], ''), 'id': 'e1', 'unit_id': c1, 'granularity': 'detail',
         'parent_event_ids': ['o1'], 'story_order': 1, 'summary': p1, 'result': '完成核验', 'characters': ['a', 'b'], 'evidence_ids': ['q1']},
        {**dict.fromkeys(FIELDS['events'], ''), 'id': 'o2', 'unit_id': c2, 'granularity': 'overview',
         'parent_event_ids': [], 'story_order': 2, 'summary': p2, 'result': '船头受阻', 'characters': ['x', 'c'], 'evidence_ids': ['q2']},
        {**dict.fromkeys(FIELDS['events'], ''), 'id': 'e2', 'unit_id': c2, 'granularity': 'detail',
         'parent_event_ids': ['o2'], 'story_order': 2, 'summary': p2, 'result': '船头受阻', 'characters': ['x', 'c'], 'evidence_ids': ['q2']},
    ]
    for tid, person, ev_id, q, standing, fn in [
        ('ra', 'a', 'e1', 'q1', 'protagonist', 'driver'),
        ('rb', 'b', 'e1', 'q1', 'supporting', 'handoff'),
        ('rx', 'x', 'e2', 'q2', 'protagonist', 'driver'),
        ('rc', 'c', 'e2', 'q2', 'antagonist', 'opponent'),
    ]:
        doc['threads'].append({
            'id': tid, 'domain': 'cast_roster', 'title': '核对' + person, 'status': 'resolved',
            'characters': [person], 'node_ids': [ev_id], 'initial_state': '入场', 'final_state': '离场',
            'explanation': '按原句登记', 'evidence_ids': [q],
            'details': {'presence': 'onstage', 'subject_kind': 'individual', 'standing': standing,
                        'function_kind': fn, 'chapter_function': '推动/阻碍渡口事件',
                        'appearance_evidence': q, 'standing_evidence': q},
        })
    doc['domains'] = [
        {'domain': d, 'status': 'observed' if d == 'cast_roster' else 'not_observed',
         'explanation': '逐章核对' if d == 'cast_roster' else '本样本仅测阵容',
         'evidence_ids': ['q1'] if d == 'cast_roster' else []}
        for d in DOMAINS
    ]
    lib.save_corpus(book, {'expected_version': 0, 'body': doc, 'reviewed_units': [u['id'] for u in chapters]})
    lib.review_corpus(book, {'version': 1, 'decision': 'approve', 'note': '已核对含感言完整文本', 'accept_limitations': True})

    stats = cast_distribution(lib.get_corpus(book)['body'])
    assert [row['coverage'] for row in stats['chapters']] == ['non_story', 'non_story', 'verified', 'verified']
    assert stats['chapters'][2]['first_count'] == 2 and stats['chapters'][2]['returning_count'] == 0
    assert stats['chapters'][3]['first_count'] == 1 and stats['chapters'][3]['returning_count'] == 1
    assert stats['chapters'][3]['prior_appearance_unresolved_ids'] == []

    sample = genre_cast_samples(lib, ['GENRE_XUANYI'])
    assert sample['complete_count'] == 1 and sample['book_range'] == {'min': 3, 'max': 3}
    assert sample['sources'][0]['included_in_book_range'] is True
    assert sample['sources'][0]['coverage_gaps'] == []
    assert sample['chapter_bands']['opening']['chapter_count'] == 1
    assert sample['chapter_bands']['ending']['first'] == {'min': 1, 'max': 1}
    assert sample['chapter_bands']['ending']['returning'] == {'min': 1, 'max': 1}


def test_corpus_progress_timeout_resume_context_and_non_narration_expression(tmp_path: Path, monkeypatch) -> None:
    from types import SimpleNamespace
    from corpus_fixture import CorpusModel, make_book, runtime, start_analysis, wait_job
    from nw.studio.corpus_catalog import DOMAINS, OVERVIEW, corpus_catalog
    from nw.studio.corpus_context import window_payload
    from nw.studio.corpus_index import empty_document
    from nw.studio.corpus_methods import check_narration_method
    from nw.studio.corpus_pipeline import save_state
    from nw.studio.corpus_prompts import INSTRUCTIONS, messages

    cat = corpus_catalog()
    assert 'analyst_inference' in cat['boundary_bases']
    assert 'overview_events为空' in INSTRUCTIONS['detail']
    rel_msg = messages('relations', {'domain': 'cast_entry', 'events': []}, version=5)[0]['content']
    assert '不得修改既有线索的details' in rel_msg

    # Verify window_payload propagates open_threads characters, canonical_id ancestors and character evidence.
    doc = {
        'schema_version': 5, 'source_extent': {'status': 'complete', 'note': 'ok'}, 'overview': dict.fromkeys(OVERVIEW, 'ok'),
        'units': [{'id': 'c1', 'level': 'chapter', 'title': 'c1', 'parent_id': 'book', 'start': 0, 'end': 40}],
        'characters': [
            {'id': 'p_root', 'name': '沈青', 'canonical_id': None, 'evidence_ids': ['e_root']},
            {'id': 'p_alias', 'name': '青衣客', 'canonical_id': 'p_root', 'evidence_ids': ['e_alias']},
            {'id': 'p_thread', 'name': '周掌柜', 'canonical_id': None, 'evidence_ids': ['e_thr']},
        ],
        'events': [
            {'id': 'ev1', 'unit_id': 'c1', 'granularity': 'detail', 'parent_event_ids': [],
             'characters': ['p_alias'], 'evidence_ids': ['e_ev1']},
        ],
        'threads': [
            {'id': 't1', 'domain': 'cast_entry', 'title': '登场', 'status': 'open', 'characters': ['p_thread'],
             'node_ids': ['ev1'], 'evidence_ids': ['e_ev1']},
        ],
        'evidence': [
            {'id': 'e_root', 'start': 0, 'end': 5, 'quote': '沈青出场。'},
            {'id': 'e_alias', 'start': 5, 'end': 10, 'quote': '人称青衣。'},
            {'id': 'e_thr', 'start': 10, 'end': 15, 'quote': '周掌柜道。'},
            {'id': 'e_ev1', 'start': 15, 'end': 25, 'quote': '青衣客递上信件。'},
        ],
    }
    payload = window_payload(doc, doc['events'], domain='cast_entry', prefix='R_1_00000', last=True)
    assert {c['id'] for c in payload['characters']} == {'p_root', 'p_alias', 'p_thread'}
    assert {'e_root', 'e_alias', 'e_thr', 'e_ev1'} <= {e['id'] for e in payload['evidence']}

    # Verify save_state updates staging_books.progress and timeout-only changes allow corpus resume.
    from corpus_fixture import SOURCE
    lib = LibraryService(tmp_path / 'ws')
    provider = CorpusModel()
    provider.fail_at = 2
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (runtime(), provider))
    book = lib.import_book({'filename': '[FAKE] queued.md', 'title': '[FAKE] 实时进度测试', 'text': SOURCE})
    lib.review_book(book['id'], {'types': ['GENRE_XUANYI'], 'decompose': True})
    assert lib.get_staging(book['id'])['progress'] == 0.0
    started = lib.start_corpus_job(book['id'], {'options': {'extent': 'complete', 'note': '[FAKE] 进度测试'}})
    job = wait_job(lib, book['id'], started['id'])
    assert job['status'] == 'paused'
    assert 0.0 < lib.get_staging(book['id'])['progress'] < 1.0

    provider.fail_at = None
    slower = SimpleNamespace(**{**runtime().__dict__, 'timeout': 300.0})
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (slower, provider))
    lib.control_corpus_job(book['id'], job['id'], {'action': 'resume', 'retry_failed': True})
    done = wait_job(lib, book['id'], job['id'])
    assert done['status'] == 'completed', done['error']
    assert done['runtime']['timeout'] == 300.0
    assert lib.get_staging(book['id'])['progress'] == 1.0

    # Verify non-narration threads (e.g., pacing) can still derive expression (style) methods without being blocked.
    lib.review_corpus(book['id'], {'version': 1, 'decision': 'approve', 'note': '通过'})
    structure = lib.get_corpus(book['id'])
    pacing_thread = next(t for t in structure['body']['threads'] if t['domain'] == 'pacing')
    ev_row = next(e for e in structure['body']['evidence'] if e['id'] in pacing_thread['evidence_ids'])
    pacing_expression_body = {
        'tasks': ['expression'], 'type_tags': ['GENRE_XUANYI'],
        'evidence': [{'book_id': book['id'], 'start': ev_row['start'], 'end': ev_row['end'], 'quote': ev_row['quote']}],
    }
    pacing_basis = {'thread_ids': [pacing_thread['id']], 'event_ids': pacing_thread['node_ids'], 'link_ids': []}
    check_narration_method(lib, structure, pacing_expression_body, pacing_basis)
    with pytest.raises(ValueError, match='叙述方法须使用已核实的叙述观察'):
        check_narration_method(lib, structure, {**pacing_expression_body, 'tasks': ['narration']}, pacing_basis)


def test_approved_volume_is_reused_for_the_actual_next_chapter(tmp_path: Path) -> None:
    from nw.novel_flow import resume_job
    from six_step_fixture import BOOK_OUTLINE, CHAPTER, VOLUME, RecordingModel, book_replies, design_scope_in_store, desktop_config, user_json

    with Store(tmp_path / 'book', create=True, test_mode=True) as store:
        store.init_project('接续测试')
        store.add_brief('调查码头签名。')
        adopt_story(store, baseline(), {})
        design_scope_in_store(store, 'book', book_replies()[1:])
        next_volume = {**VOLUME, 'title': '过渡卷', 'text': '本卷查访下一位签名人。'}
        design_scope_in_store(store, 'volume', [next_volume])
        model = RecordingModel([CHAPTER])
        job = start_job(store, JobRequest('design', design_scope='chapter', budget=Budget(5, 30000, 4000)))
        result = resume_job(store, job.id, model, desktop_config(tmp_path))
        assert result.status == 'DONE', result.reason
        payload = user_json(model.calls[0])
        assert payload['volume_outline']['text'] == next_volume['text']
        assert payload['book_outline']['text'] == BOOK_OUTLINE['text']
        assert payload['chapter_index'] == 2


def test_current_step_blueprint_uses_live_reconciled_reference_files(tmp_path: Path) -> None:
    from nw.materials.phase_routes import ORDER, REQUIRES
    from nw.studio.corpus_catalog import DOMAINS
    from nw.studio.step_material_blueprint import build_step_blueprint
    from six_step_fixture import material_row, seed_materials

    initial = build_step_blueprint(workspace=tmp_path)
    assert initial['summary'] == {'total_steps': 6, 'design_steps': 4, 'execution_steps': 2}
    assert [row['step_id'] for row in initial['steps']] == list(ORDER)
    assert not initial['material_index_ready']
    assert set(initial['domain_bindings']) == set(DOMAINS)
    assert [row['step'] for row in initial['methodology']] == ['read', 'retrieve', 'judge_function', 'judge_method']
    source = material_row('action', 'expression', '叙述现场动作', '让人物以手上动作回应。')
    seed_materials(tmp_path, source)
    populated = build_step_blueprint(workspace=tmp_path)
    assert populated['material_index_ready']
    for step in populated['steps']:
        assert step['requires'] == list(REQUIRES[step['step_id']])
        assert step['execution']['deliverables'] and step['usage_rules']
        assert all((tmp_path / 'materials_by_step' / step['dir_name'] / entry['filename']).is_file()
                   for entry in step['functional_files'])
    writer = next(row for row in populated['steps'] if row['step_id'] == 'draft_chapter')
    assert sum(file['item_count'] for file in writer['functional_files']) >= 1


def test_six_step_material_and_method_routes_agree_with_the_desktop(desktop_api) -> None:
    from nw.materials.phase_routes import ORDER
    from nw.studio.corpus_catalog import DOMAINS

    request, _ = desktop_api
    status, blueprint = request('GET', '/api/kb/step-blueprint')
    assert status == 200 and [step['step_id'] for step in blueprint['steps']] == list(ORDER)
    status, pipeline = request('GET', '/api/pipeline/blueprint?scope=volume')
    assert status == 200
    assert [row['stage'] for row in pipeline['design_steps']] == ['volume_outline']
    assert [row['stage'] for row in pipeline['runtime_steps']] == list(ORDER[-2:])
    status, corpus = request('GET', '/api/corpus/catalog')
    assert status == 200 and set(corpus['domain_bindings']) == set(DOMAINS)
    assert all(set(binding['target_steps']) <= set(ORDER) for binding in corpus['domain_bindings'].values())
    status, methods = request('GET', '/api/kb/methods?stage=draft_chapter')
    assert status == 200 and methods['methods'] == []
    assert request('GET', '/api/kb/methods?stage=invalid_stage')[0] == 400
    status, routes = request('GET', '/api/config/routing')
    assert status == 200 and any(row['stage'] == 'decompose' for row in routes['runtime_stages'])


def _approved_hook_method(library, monkeypatch):
    from corpus_fixture import wait_job

    book, done, _ = start_analysis(library, monkeypatch)
    assert done['status'] == 'completed', done['error']
    ident = book['id']
    library.review_corpus(ident, {'version': 1, 'decision': 'approve', 'note': '核对原文'})
    job = library.start_corpus_job(ident, {'kind': 'methods', 'options': {'thread_ids': ['T_hook']}})
    done = wait_job(library, ident, job['id'])
    assert done['status'] == 'completed', done['error']
    method = library.list_methods()['methods'][0]
    return book, method


def test_downstream_handoff_counts_only_currently_approved_methods(tmp_path: Path, monkeypatch) -> None:
    from nw.materials.phase_routes import ORDER
    from nw.studio.downstream_handoff import audit_downstream_handoff

    lib = LibraryService(tmp_path)
    source, method = _approved_hook_method(lib, monkeypatch)
    assert audit_downstream_handoff(lib)['summary']['receivable_methods'] == 0
    lib.review_method(method['id'], {'version': 1, 'decision': 'approve', 'note': '核对上下游'})
    audit = audit_downstream_handoff(lib, book_id=source['id'], types=['GENRE_XUANYI'])
    assert audit['summary']['receivable_methods'] == 1
    assert [row['step_id'] for row in audit['steps']] == list(ORDER)
    chapter = next(row for row in audit['steps'] if row['step_id'] == 'chapter_card')
    assert chapter['receivable_methods'][0]['id'] == method['id']
    assert sum(row['receivable_count'] for row in audit['steps']) == 1
    assert audit_downstream_handoff(lib, active_tasks=['state_change'])['summary']['receivable_methods'] == 0
    assert audit_downstream_handoff(lib, types=['GENRE_XIANXIA'])['summary']['receivable_methods'] == 0


def test_approved_source_method_is_available_at_the_stage_it_can_serve(desktop_api, monkeypatch) -> None:
    from six_step_fixture import user_json

    request, book = desktop_api
    library = book.app.library
    source, method = _approved_hook_method(library, monkeypatch)
    library.review_method(method['id'], {'version': 1, 'decision': 'approve', 'note': '核对上下游'})
    status, audit = request('GET', f"/api/kb/handoff-audit?types=GENRE_XUANYI&book_id={source['id']}")
    assert status == 200 and audit['summary']['receivable_methods'] == 1
    status, methods = request('GET', '/api/kb/methods?stage=chapter_card')
    assert status == 200 and [row['id'] for row in methods['methods']] == [method['id']]
    book.start(genre_ids=['GENRE_XUANYI'], chapter_count=1)
    writer_input = user_json(book.model.calls[4])
    [reference] = writer_input['corpus_method_references']
    assert reference['method_id'] == method['id'] and method['body']['outputs'][0]['field'] == 'chapter_hook'
    assert 'corpus_method_references' not in user_json(book.model.calls[1])
    assert '_method_receipts' not in writer_input


def test_world_materials_taxonomy_covers_all_35_genres_with_strict_boundaries(tmp_path: Path) -> None:
    from nw.studio import catalog
    from nw.studio.library import LibraryService
    from nw.studio.production_inputs import freeze_wizard
    from nw.studio.world_materials import (
        GENRE_WORLD_PROFILES,
        WORLD_CATEGORIES,
        WORLD_STEP_BOUNDARY,
        classify_world_method,
        world_profile_for_types,
    )

    main_genres = [g['id'] for g in catalog.genres()]
    assert len(main_genres) == 35
    assert set(main_genres) == set(GENRE_WORLD_PROFILES)
    assert len(WORLD_CATEGORIES) == 9
    assert WORLD_STEP_BOUNDARY['step_id'] == 'world_design'
    assert WORLD_STEP_BOUNDARY['out_of_scope']

    # Verify all 9 world groups and legacy + newly wired keys exist and every option has valid meaning.
    world_groups = catalog.options('world')
    assert len(world_groups) == 9
    world_map = catalog.option_map('world')
    for expected_key in (
        'world.31.1', 'world.32.5', 'world.33.1', 'world.39.1', 'world.10.1',
        'world.124.9', 'world.125.1', 'world.20.1', 'world.25.1', 'world.28.2',
        'world.115.6', 'world.PLOT_MECHANISM_SYSTEM',
    ):
        assert expected_key in world_map, f'missing expected world key: {expected_key}'
    for key, opt in world_map.items():
        if opt.get('selectable', True):
            assert opt.get('definition') or opt.get('description') or opt.get('source_excerpt'), key

    # Genre differentiation: Xianxia activates power_energy; Xuanyi/Xianshi guard power_energy & race_construct.
    xianxia = world_profile_for_types(['GENRE_XIANXIA'])
    assert 'power_energy' in xianxia['primary_categories']
    assert 'resource_market' in xianxia['primary_categories']
    assert '灵石' in xianxia['resource_profile']['preferred_resources']

    xuanyi = world_profile_for_types(['GENRE_XUANYI'])
    assert 'institution' in xuanyi['primary_categories']
    assert 'items_props' in xuanyi['primary_categories']
    assert 'power_energy' in xuanyi['out_of_scope_categories']
    assert 'race_construct' in xuanyi['out_of_scope_categories']

    # Subgenre inherits parent profile; multi-genre crossover merges via max relevance.
    sub_profile = world_profile_for_types(['SUB_XUANHUAN_01'])
    assert 'power_energy' in sub_profile['primary_categories']
    crossover = world_profile_for_types(['GENRE_XUANYI', 'GENRE_LINGYI'])
    assert 'power_energy' in crossover['primary_categories']
    assert 'institution' in crossover['primary_categories']

    # Newly added world options freeze cleanly through freeze_wizard without breaking creation_plan.
    lib = LibraryService(tmp_path / 'ws')
    wizard = freeze_wizard({
        'genre_ids': ['GENRE_XUANYI'], 'title': '边界验证', 'idea': '封闭档案馆失窃案',
        'design_mode': 'manual', 'world_ids': ['124.9', '28.2', '115.6', 'PLOT_MECHANISM_PARALLEL'],
    }, lib)
    assert set(wizard['world_ids']) == {'124.9', '28.2', '115.6', 'PLOT_MECHANISM_PARALLEL'}
    assert len(wizard['creation_plan']['preferences']) == 4

    # Method classification maps world methods to matching sub-categories.
    assert 'institution' in classify_world_method({
        'tasks': ['world_rules'], 'outputs': [{'stage': 'world_design', 'field': 'members'}],
        'title': '宗门执法与禁令约束', 'operations': [{'instruction': '确立律法执行机构与违规代价'}],
    })
    assert 'power_energy' in classify_world_method({
        'tasks': ['world_rules'], 'outputs': [{'stage': 'world_design', 'field': 'members'}],
        'title': '灵气潮汐与境界突破反噬', 'operations': [{'instruction': '按能量总量与突破代价限制角色'}],
    })


def _assert_corpus_guide(domain: str, required_stage: str) -> dict:
    from nw.materials.phase_routes import ORDER
    from nw.studio.corpus_prompts import messages, method_messages

    analysis = messages('relations', {'domain': domain})
    derivation = method_messages({'thread': {'domain': domain}})
    blueprint = json.loads(derivation[-1]['content'])['target_step_blueprint']
    assert blueprint['source_domain'] == domain
    target_stages = {row['step'] for row in blueprint['target_steps']}
    assert required_stage in target_stages and target_stages <= set(ORDER)
    assert blueprint['functional_role_check'] and blueprint['method_pattern_check']
    assert '回查原作证据' in analysis[0]['content']
    assert 'target_step_blueprint' in derivation[0]['content']
    assert '不得照搬原作情节为本项目事实' in derivation[0]['content']
    return blueprint


def test_decomposed_world_rules_have_a_current_deliverable_and_evidence_requirement() -> None:
    guide = _assert_corpus_guide('world_rules', 'story_cards')
    targets = {row['stage']: row['fields'] for row in guide['recommended_outputs']}
    assert 'world_cards' in targets['story_cards']
    assert 'key_choice_and_cost' in targets['chapter_card']


def test_world_materials_surface_in_the_unified_setting_card_step(desktop_api) -> None:
    request, _ = desktop_api
    status, blueprint = request('GET', '/api/kb/step-blueprint')
    assert status == 200
    [setting] = [step for step in blueprint['steps'] if step['step_id'] == 'story_cards']
    assert {'world_cards', 'character_cards'} <= set(setting['output_fields'])
    assert any('world' in file['profiles'] for file in setting['functional_files'])
    assert setting['requires'] == ['book_outline']
    assert setting['execution']['next_step'] == 'volume_outline'
    status, result = request('POST', '/api/pipeline/simulate', {'stage': 'story_cards', 'brief_text': '宗门权限'})
    assert status == 200 and result['stage'] == 'story_cards' and result['usage_rules'] == setting['usage_rules']


def test_character_and_static_relations_taxonomy_and_strict_stage_routing(tmp_path: Path) -> None:
    from nw.materials.author_references import author_stage_input
    from nw.studio import catalog
    from nw.studio.character_materials import (
        CHARACTER_CATEGORIES,
        CHARACTER_STEP_BOUNDARY,
        GENRE_CHARACTER_PROFILES,
        STATIC_RELATIONS_STEP_BOUNDARY,
        character_profile_for_types,
        classify_character_method,
    )
    from nw.studio.library import LibraryService
    from nw.studio.production_inputs import freeze_wizard, governance

    main_genres = [g['id'] for g in catalog.genres()]
    assert len(main_genres) == 35
    assert set(main_genres) == set(GENRE_CHARACTER_PROFILES)
    assert len(CHARACTER_CATEGORIES) == 10
    assert CHARACTER_STEP_BOUNDARY['step_id'] == 'character_design'
    assert STATIC_RELATIONS_STEP_BOUNDARY['step_id'] == 'static_relations'

    char_groups = catalog.options('character')
    assert len(char_groups) == 10
    char_map = catalog.option_map('character')
    for expected_key in (
        'character.1.1', 'character.3.2', 'character.8.1', 'character.39.2',
        'character.121.1', 'character.123.20', 'character.block.144', 'character.block.146', 'character.block.151',
        'character.block.68.确认偏误', 'character.block.74.是非', 'character.block.81.抗争',
        'character.PLOT_MECHANISM_TEAM', 'character.PLOT_MECHANISM_BLOODLINE',
        'character.rel.1.7', 'character.rel.5.6', 'character.rel.117.4', 'character.rel.115.7',
        'character.rel.block.86.合作', 'character.rel.block.153', 'character.rel.36.4',
    ):
        assert expected_key in char_map, f'missing expected character/relation key: {expected_key}'
    for key, opt in char_map.items():
        if opt.get('selectable', True):
            assert opt.get('definition') or opt.get('description') or opt.get('source_excerpt'), key

    # Genre boundaries: Xuanyi guards supernatural_ability & racial_relation; Xuanhuan activates both.
    xuanyi = character_profile_for_types(['GENRE_XUANYI'])
    assert 'cognition_ethics' in xuanyi['primary_categories']
    assert 'relation_tension' in xuanyi['primary_categories']
    assert 'supernatural_ability' in xuanyi['out_of_scope_categories']
    assert 'racial_relation' in xuanyi['out_of_scope_categories']

    xuanhuan = character_profile_for_types(['GENRE_XUANHUAN'])
    assert 'supernatural_ability' in xuanhuan['primary_categories']
    assert 'racial_relation' in xuanhuan['primary_categories']

    crossover = character_profile_for_types(['GENRE_XUANYI', 'GENRE_XUANHUAN'])
    assert 'supernatural_ability' in crossover['primary_categories']
    assert 'cognition_ethics' in crossover['primary_categories']

    # The current setting-card step receives both kinds of character preferences.
    lib = LibraryService(tmp_path / 'ws')
    only_char = freeze_wizard({
        'genre_ids': ['GENRE_XUANYI'], 'title': '纯人物偏好', 'idea': '值夜员排查封条',
        'design_mode': 'manual', 'character_ids': ['1.1'],
    }, lib)
    gov_only_char = governance(only_char)
    assert gov_only_char['story_cards']['author_preferences']['character'] == ['1.1']

    mixed = freeze_wizard({
        'genre_ids': ['GENRE_XUANYI'], 'title': '双步路由验证', 'idea': '孤岛档案馆封条失窃',
        'design_mode': 'manual',
        'character_ids': ['1.1', 'block.68.确认偏误', 'rel.5.6', 'rel.117.4', 'rel.block.153'],
    }, lib)
    gov_mixed = governance(mixed)
    pkg = {'governance_inputs': gov_mixed}
    current = author_stage_input(pkg, 'story_cards')
    expected = {'1.1', 'block.68.确认偏误', 'rel.5.6', 'rel.117.4', 'rel.block.153'}
    assert set(gov_mixed['story_cards']['author_preferences']['character']) == expected
    assert {p['id'] for p in current['creation_plan']['preferences']} == expected

    assert 'cognition_ethics' in classify_character_method({
        'tasks': ['character_arc'], 'outputs': [{'stage': 'character_design', 'field': 'members'}],
        'title': '确认偏误与道德底线崩塌', 'operations': [{'instruction': '确立心智模型盲点与道德抉择'}],
    })
    assert 'relation_tension' in classify_character_method({
        'tasks': ['relationships'], 'outputs': [{'stage': 'static_relations', 'field': 'relations'}],
        'title': '信息不对称与情感错位对立', 'operations': [{'instruction': '建立权力差、情感债务与信任怀疑光谱'}],
    })


def test_decomposed_character_and_relation_methods_target_the_existing_cards() -> None:
    guide = _assert_corpus_guide('character_arc', 'story_cards')
    targets = {row['stage']: row['fields'] for row in guide['recommended_outputs']}
    assert {'character_cards', 'asymmetric_relations'} <= set(targets['story_cards'])
    assert 'card_updates' in targets['review_and_update']


def test_character_and_relation_materials_share_an_actual_handoff(desktop_api) -> None:
    from nw.studio import catalog

    request, _ = desktop_api
    rows = catalog.option_map('character')
    assert rows['character.1.1']['stages'] == ['story_cards']
    assert rows['character.rel.5.6']['stages'] == ['story_cards']
    status, blueprint = request('GET', '/api/kb/step-blueprint')
    assert status == 200
    setting = next(step for step in blueprint['steps'] if step['step_id'] == 'story_cards')
    assert {'character_cards', 'asymmetric_relations'} <= set(setting['output_fields'])
    assert 'character' in setting['output_artifact_kinds']['asymmetric_relations']


def test_plot_and_event_taxonomy_item_level_ranking_and_strict_stage_routing(tmp_path: Path) -> None:
    from nw.materials.author_references import author_stage_input
    from nw.studio import catalog
    from nw.studio.library import LibraryService
    from nw.studio.plot_materials import (
        EVENT_STEP_BOUNDARY,
        GENRE_PLOT_PROFILES,
        PLOT_EVENT_CATEGORIES,
        PLOT_STEP_BOUNDARY,
        classify_plot_event_method,
        plot_profile_for_types,
    )
    from nw.studio.production_inputs import freeze_wizard, governance

    main_genres = [g['id'] for g in catalog.genres()]
    assert len(main_genres) == 35
    assert set(main_genres) == set(GENRE_PLOT_PROFILES)
    assert len(PLOT_EVENT_CATEGORIES) == 12
    assert PLOT_STEP_BOUNDARY['step_id'] == 'plot_design'
    assert EVENT_STEP_BOUNDARY['step_id'] == 'event_design'

    assert len(catalog.options('structure')) == 6
    assert len(catalog.options('hook')) == 6
    s_map = catalog.option_map('structure')
    h_map = catalog.option_map('hook')
    for k in ('structure.NARRATIVE_STRUCTURE_LINEAR', 'structure.41.1', 'structure.112.4',
              'structure.block.48.起承转合', 'structure.block.61.重章（快节奏）',
              'structure.120.8', 'structure.121.4', 'structure.125.17'):
        assert k in s_map, f'missing structure key: {k}'
    for k in ('hook.PLOT_MECHANISM_UPGRADE', 'hook.123.4', 'hook.block.45.伏笔埋设',
              'hook.116.2', 'hook.117.7', 'hook.111.1',
              'hook.ev.block.73.决策连锁反应', 'hook.PLOT_MECHANISM_DUNGEON'):
        assert k in h_map, f'missing hook key: {k}'
    for mapping in (s_map, h_map):
        for key, opt in mapping.items():
            if opt.get('selectable', True):
                assert opt.get('definition') or opt.get('description') or opt.get('source_excerpt'), key

    # Item-level ranking inside hook.group.types and event_crisis_mechanisms genre guard.
    xuanyi_hook = catalog.options('hook', types=['GENRE_XUANYI'])
    by_cat_xy = {g['plot_category']: g for g in xuanyi_hook}
    assert by_cat_xy['event_crisis_mechanisms']['relevance'] == 'out_of_scope'
    mechs_xy = by_cat_xy['plot_mechanism']['children']
    assert mechs_xy[0]['relevance'] == 'primary'
    mech_rel_xy = {m['id']: m['relevance'] for m in mechs_xy}
    assert mech_rel_xy['PLOT_MECHANISM_MYSTERY'] == 'primary'
    assert mech_rel_xy['PLOT_MECHANISM_INVESTIGATION'] == 'primary'
    assert mech_rel_xy['PLOT_MECHANISM_STAR'] == 'out_of_scope'

    kehuan_profile = plot_profile_for_types(['GENRE_KEHUAN'])
    assert 'event_crisis_mechanisms' in kehuan_profile['primary_categories']
    assert 'PLOT_MECHANISM_SPACE' in kehuan_profile['preferred_mechanisms']

    # Current projects pass structure by the actual outline and chapter scopes.
    lib = LibraryService(tmp_path / 'ws')
    wizard = freeze_wizard({
        'genre_ids': ['GENRE_XUANYI'], 'title': '悬案结构验证', 'idea': '暴雨夜孤岛失窃案',
        'design_mode': 'manual',
        'structure_ids': ['NARRATIVE_STRUCTURE_LINEAR', '112.4'],
        'mechanism_ids': ['PLOT_MECHANISM_MYSTERY', 'block.45.伏笔埋设', 'ev.block.73.决策连锁反应', 'PLOT_MECHANISM_DUNGEON'],
    }, lib)
    gov = governance(wizard)
    pkg = {'governance_inputs': gov}
    assert set(gov['book_outline']['author_preferences']['structure']) == {'NARRATIVE_STRUCTURE_LINEAR', '112.4'}
    assert gov['chapter_card']['author_preferences']['structure'] == ['NARRATIVE_STRUCTURE_LINEAR']
    assert 'block.45.伏笔埋设' in gov['volume_outline']['author_preferences']['hook']
    assert 'ev.block.73.决策连锁反应' in gov['chapter_card']['author_preferences']['hook']

    assert 'foreshadow_twist' in classify_plot_event_method({
        'tasks': ['foreshadow'], 'outputs': [{'stage': 'plot_design', 'field': 'promise_plan'}],
        'title': '深层掩体伏笔延迟解码与反转联动', 'operations': [{'instruction': '埋设伏笔并设置回收窗口'}],
    })
    assert 'event_chain_triggers' in classify_plot_event_method({
        'tasks': ['event_chain'], 'outputs': [{'stage': 'event_design', 'field': 'candidates'}],
        'title': '前驱完成门与决策连锁后继事件法', 'operations': [{'instruction': '引用前驱事件完成条件生成候选事件'}],
    })


def test_decomposed_story_progress_targets_readable_plots_and_chapters() -> None:
    plot = _assert_corpus_guide('main_plot', 'book_outline')
    assert any('conflict' in row['fields'] for row in plot['recommended_outputs'] if row['stage'] == 'book_outline')
    chapter = _assert_corpus_guide('chapter_progress', 'chapter_card')
    target = next(row for row in chapter['recommended_outputs'] if row['stage'] == 'chapter_card')
    assert {'core_event', 'inherits_from', 'plot_beats'} <= set(target['fields'])


def test_plot_methods_feed_the_current_book_volume_or_chapter_card(desktop_api):
    request, _ = desktop_api
    status, catalog = request('GET', '/api/kb/method-catalog')
    assert status == 200
    tasks = {row['id']: row for row in catalog['tasks']}
    assert tasks['main_plot']['stages'] == ['book_outline']
    assert tasks['volume_outline']['stages'] == ['volume_outline']
    assert tasks['event_chain']['stages'] == ['chapter_card']
    assert tasks['foreshadow']['stages'] == ['volume_outline','chapter_card','review_and_update']


def test_execution_08_11_taxonomy_covers_all_35_genres_and_boundaries() -> None:
    from nw.studio import catalog
    from nw.studio.execution_materials import (
        ACTION_STEP_BOUNDARY,
        EXECUTION_CATEGORIES,
        GENRE_EXECUTION_PROFILES,
        SCENE_STEP_BOUNDARY,
        STATE_PROPAGATION_STEP_BOUNDARY,
        STATE_TRANSITION_STEP_BOUNDARY,
        classify_execution_method,
        execution_profile_for_types,
    )

    main_genres = [g['id'] for g in catalog.genres()]
    assert len(main_genres) == 35
    assert set(main_genres) == set(GENRE_EXECUTION_PROFILES)
    assert len(EXECUTION_CATEGORIES) == 12
    assert sum(1 for c in EXECUTION_CATEGORIES if c['target_stage'] == 'action_design') == 4
    assert sum(1 for c in EXECUTION_CATEGORIES if c['target_stage'] == 'scene_design') == 3
    assert sum(1 for c in EXECUTION_CATEGORIES if c['target_stage'] == 'state_transition') == 3
    assert sum(1 for c in EXECUTION_CATEGORIES if c['target_stage'] == 'state_propagation') == 2
    for bnd, sid in (
        (ACTION_STEP_BOUNDARY, 'action_design'),
        (SCENE_STEP_BOUNDARY, 'scene_design'),
        (STATE_TRANSITION_STEP_BOUNDARY, 'state_transition'),
        (STATE_PROPAGATION_STEP_BOUNDARY, 'state_propagation'),
    ):
        assert bnd['step_id'] == sid and bnd['out_of_scope']

    # Strict genre isolation: Xuanyi/Xianshi isolate supernatural craft, tech/mecha containment, breakthrough & energy construct.
    xuanyi = execution_profile_for_types(['GENRE_XUANYI'])
    assert set(xuanyi['out_of_scope_categories']) == {
        'action_supernatural_craft',
        'action_tech_containment',
        'scene_supernatural_breakthrough',
        'state_energy_construct',
    }
    assert 'action_chain_tactics' in xuanyi['primary_categories']
    assert 'scene_pov_disclosure' in xuanyi['primary_categories']
    assert 'state_causal_cost' in xuanyi['primary_categories']
    assert 'propagation_information_social' in xuanyi['primary_categories']

    # Xianxia activates supernatural categories while keeping sci-fi mecha/AI containment out_of_scope.
    xianxia = execution_profile_for_types(['GENRE_XIANXIA'])
    assert 'action_supernatural_craft' in xianxia['primary_categories']
    assert 'scene_supernatural_breakthrough' in xianxia['primary_categories']
    assert 'state_energy_construct' in xianxia['primary_categories']
    assert 'action_tech_containment' in xianxia['out_of_scope_categories']

    # Kehuan activates tech/AI/mecha/containment while keeping alchemy/array supernatural craft out_of_scope.
    kehuan = execution_profile_for_types(['GENRE_KEHUAN'])
    assert 'action_tech_containment' in kehuan['primary_categories']
    assert 'action_supernatural_craft' in kehuan['out_of_scope_categories']

    # Subgenre inheritance & crossover promotion.
    sub_profile = execution_profile_for_types(['SUB_XIANXIA_01'])
    assert 'action_supernatural_craft' in sub_profile['primary_categories']
    crossover = execution_profile_for_types(['GENRE_XUANYI', 'GENRE_LINGYI'])
    assert 'action_tech_containment' in crossover['primary_categories']
    assert 'scene_supernatural_breakthrough' in crossover['primary_categories']

    # Deterministic method classification across 08–11.
    assert 'action_cost_dilemma' in classify_execution_method({
        'tasks': ['action_chain'], 'outputs': [{'stage': 'action_design', 'field': 'candidates'}],
        'title': '能力门槛与试错失败代价行动链', 'operations': [{'instruction': '检验能力门槛、记录失败回撤与道德困境代价'}],
    })
    assert 'scene_pov_disclosure' in classify_execution_method({
        'tasks': ['scene_composition'], 'outputs': [{'stage': 'scene_design', 'field': 'members'}],
        'title': '受限POV知情差披露控场法', 'operations': [{'instruction': '锁定单场POV与allowed_disclosure边界，严防缺席者信息偷跑'}],
    })
    assert 'state_cognition_relation' in classify_execution_method({
        'tasks': ['state_change'], 'outputs': [{'stage': 'state_transition', 'field': 'transitions'}],
        'title': '信念崩溃与信任易崩难建迁移法', 'operations': [{'instruction': '围绕心智模型破裂、权力反转与活跃状态过载核对前后态'}],
    })
    assert 'propagation_information_social' in classify_execution_method({
        'tasks': ['state_propagation'], 'outputs': [{'stage': 'state_propagation', 'field': 'candidates'}],
        'title': '非全知流言传信三门传播法', 'operations': [{'instruction': '用目击与流言作为传播载体生成conditional_candidate并守住三门'}],
    })


def test_decomposed_actions_lead_to_a_chapter_and_state_update() -> None:
    chapter = _assert_corpus_guide('chapter_progress', 'review_and_update')
    assert any(row['stage'] == 'chapter_card' for row in chapter['recommended_outputs'])
    assert any(row['stage'] == 'review_and_update' and 'card_updates' in row['fields']
               for row in chapter['recommended_outputs'])
    cast = _assert_corpus_guide('cast_entry', 'chapter_card')
    assert any(row['stage'] == 'chapter_card' and 'cast_notes' in row['fields']
               for row in cast['recommended_outputs'])


def test_actions_are_writer_resources_and_state_changes_are_review_products(desktop_api) -> None:
    request, _ = desktop_api
    status, catalog = request('GET', '/api/kb/method-catalog')
    assert status == 200
    tasks = {row['id']: row for row in catalog['tasks']}
    assert tasks['action_chain']['stages'] == ['draft_chapter']
    assert tasks['scene_composition']['stages'] == ['chapter_card']
    assert tasks['state_change']['stages'] == ['review_and_update']
    assert tasks['state_propagation']['stages'] == ['review_and_update']
    status, blueprint = request('GET', '/api/kb/step-blueprint')
    assert status == 200
    by_step = {step['step_id']: step for step in blueprint['steps']}
    writer = by_step['draft_chapter']
    assert any({'anchor', 'expression'} & set(file['profiles']) for file in writer['functional_files'])
    assert 'card_updates' in by_step['review_and_update']['output_fields']


def test_craft_12_17_taxonomy_covers_all_35_genres_and_narration_stage_routing(tmp_path: Path) -> None:
    from nw.studio import catalog
    from nw.studio.craft_materials import (
        ACCEPTANCE_STEP_BOUNDARY,
        ANCHOR_STEP_BOUNDARY,
        BIND_SCOPE_STEP_BOUNDARY,
        CRAFT_CATEGORIES,
        EXPRESSION_STEP_BOUNDARY,
        GENRE_CRAFT_PROFILES,
        REVIEW_STEP_BOUNDARY,
        WRITER_STEP_BOUNDARY,
        classify_craft_method,
        craft_profile_for_types,
    )
    from nw.studio.library import LibraryService
    from nw.studio.production_inputs import freeze_wizard, governance

    main_genres = [g['id'] for g in catalog.genres()]
    assert len(main_genres) == 35
    assert set(main_genres) == set(GENRE_CRAFT_PROFILES)
    assert len(CRAFT_CATEGORIES) == 12
    for bnd, sid in (
        (ANCHOR_STEP_BOUNDARY, 'anchor_design'),
        (EXPRESSION_STEP_BOUNDARY, 'expression_design'),
        (BIND_SCOPE_STEP_BOUNDARY, 'bind_scope'),
        (WRITER_STEP_BOUNDARY, 'writer'),
        (REVIEW_STEP_BOUNDARY, 'review'),
        (ACCEPTANCE_STEP_BOUNDARY, 'acceptance'),
    ):
        assert bnd['step_id'] == sid and bnd['out_of_scope']

    nar_groups = catalog.options('narration')
    assert {row['key'].split('.')[-1] for row in nar_groups} == {
        'narrator_voice', 'viewpoint', 'narrative_time', 'disclosure', 'sensory_atmosphere',
    }
    tone_children = catalog.options('tone')[0]['children']
    style_children = catalog.options('style')[0]['children']
    assert len(tone_children) == 10 and len(style_children) == 20
    for slot in ('narration', 'tone', 'style'):
        for key, option in catalog.option_map(slot).items():
            if option.get('selectable', True):
                assert option.get('definition') or option.get('description') or option.get('source_excerpt'), key
    lib = LibraryService(tmp_path / 'ws')
    wizard = freeze_wizard({'genre_ids': ['GENRE_XUANYI'], 'title': '写法路由',
        'idea': '档案员辨认谎言', 'design_mode': 'manual', 'narration_ids': ['109.2'],
        'tone_ids': ['TONE_COLD'], 'style_ids': ['STYLE_SUSPENSE']}, lib)
    assert governance(wizard, library=lib)['draft_chapter']['author_preferences'] == {
        'narration': ['109.2'], 'tone': ['TONE_COLD'], 'style': ['STYLE_SUSPENSE'],
    }

    # Item-level genre differentiation for tone & style.
    xy_styles = {c['id']: c['relevance'] for c in catalog.options('style', types=['GENRE_XUANYI'])[0]['children']}
    assert xy_styles['STYLE_SUSPENSE'] == 'primary' and xy_styles['STYLE_GRITTY'] == 'primary'
    assert xy_styles['STYLE_FANTASY'] == 'out_of_scope' and xy_styles['STYLE_ROMANTIC'] == 'out_of_scope'

    xx_styles = {c['id']: c['relevance'] for c in catalog.options('style', types=['GENRE_XIANXIA'])[0]['children']}
    assert xx_styles['STYLE_FANTASY'] == 'primary' and xx_styles['STYLE_POETIC'] == 'primary'
    assert xx_styles['STYLE_REALISTIC'] == 'out_of_scope' and xx_styles['STYLE_HORROR'] == 'out_of_scope'

    yq_tones = {c['id']: c['relevance'] for c in catalog.options('tone', types=['GENRE_YANQING'])[0]['children']}
    assert yq_tones['TONE_WARM'] == 'primary' and yq_tones['TONE_INTIMATE'] == 'primary'
    assert yq_tones['TONE_EPIC'] == 'out_of_scope'

    # Subgenre inheritance & crossover promotion.
    sub_p = craft_profile_for_types(['SUB_XIANXIA_01'])
    assert 'STYLE_FANTASY' in sub_p['preferred_styles']
    cross_p = craft_profile_for_types(['GENRE_XUANYI', 'GENRE_XIANXIA'])
    assert 'STYLE_SUSPENSE' in cross_p['preferred_styles'] and 'STYLE_FANTASY' in cross_p['preferred_styles']

    # Deterministic method classification across 12–17.
    assert 'anchor_body_camera' in classify_craft_method({
        'tasks': ['anchors'], 'outputs': [{'stage': 'anchor_design', 'field': 'beats'}],
        'title': '特写镜头与脉搏点身体微反应锚点', 'operations': [{'instruction': '围绕POV观察者安排身体反应与特写镜头节拍'}],
    })
    assert 'expr_dialogue_sensory' in classify_craft_method({
        'tasks': ['expression'], 'outputs': [{'stage': 'expression_design', 'field': 'guidance'}],
        'downstream': [{'consumer': 'writer'}, {'consumer': 'review'}],
        'title': '潜台词对白与快慢语言质感指导', 'operations': [{'instruction': '通过非直接回答与五感距离生成表达指导并交付写审'}],
    })
    assert 'bind_scope_contract' in classify_craft_method({
        'tasks': ['method_binding'], 'outputs': [{'stage': 'bind_scope', 'field': 'method_guidance'}],
        'downstream': [{'consumer': 'acceptance'}],
        'title': '三层精准筛选与方法落场收口', 'operations': [{'instruction': '汇总method_guidance并校验数据传递完整性'}],
    })


def test_decomposed_narration_targets_prose_with_independent_followup_review() -> None:
    guide = _assert_corpus_guide('narration', 'draft_chapter')
    assert any(row['stage'] == 'draft_chapter' and 'prose' in row['fields']
               for row in guide['recommended_outputs'])
    assert 'review_and_update' in {row['id'] for row in guide['recommended_consumers']}


def test_narration_and_craft_have_current_output_and_review_routes(desktop_api) -> None:
    from nw.studio import catalog

    request, _ = desktop_api
    assert 'draft_chapter' in catalog.option_map('narration')['narration.109.2']['stages']
    status, method_catalog = request('GET', '/api/kb/method-catalog')
    assert status == 200
    tasks = {row['id']: row for row in method_catalog['tasks']}
    assert tasks['narration']['stages'] == ['chapter_card', 'draft_chapter']
    assert tasks['expression']['stages'] == ['draft_chapter']
    assert tasks['method_binding']['stages'] == ['review_and_update']
    status, blueprint = request('GET', '/api/kb/step-blueprint')
    assert status == 200
    steps = {step['step_id']: step for step in blueprint['steps']}
    assert steps['draft_chapter']['output_fields'] == ['prose']
    assert steps['review_and_update']['requires'] == ['draft_chapter', 'chapter_card']


def test_writing_15_17_genre_guidance_prompts_and_legacy_zero_drift(tmp_path: Path) -> None:
    from dataclasses import asdict
    from nw.cards import decide_card, save_card
    from nw.config import Config
    from nw.llm.base import GenResult
    from nw.llm.fake import FakeProvider
    from nw.models import Draft
    from nw.scene_messages import draft_messages
    from nw.store import Store
    from nw.story_extract import freeze_delta_input, prepare_delta
    from nw.story_state import adopt_story
    from nw.studio.craft_materials import (
        acceptance_genre_guidance,
        design_genre_ids,
        review_genre_guidance,
        writing_genre_guidance,
    )
    from story_fixture import baseline

    # 1) design_genre_ids extracts canonical IDs cleanly and returns [] for legacy/untyped designs.
    assert design_genre_ids(None) == []
    assert design_genre_ids({}) == []
    assert design_genre_ids({'work_session': {'stages': []}}) == []
    assert design_genre_ids({
        'work_session': {'stages': [{'stage': 'type_selection', 'products': {'selection': [{'id': 'GENRE_XUANYI'}]}}]}
    }) == ['GENRE_XUANYI']
    assert design_genre_ids({
        'work_session': {'production_method_policy': {'type_ids': ['GENRE_XIANXIA']}}
    }) == ['GENRE_XIANXIA']

    # 2) Empty genre list produces empty guidance (zero legacy drift).
    assert writing_genre_guidance([]) == ''
    assert review_genre_guidance([]) == ''
    assert acceptance_genre_guidance([]) == ''

    w_guide = writing_genre_guidance(['GENRE_XUANYI'])
    r_guide = review_genre_guidance(['GENRE_XUANYI'])
    a_guide = acceptance_genre_guidance(['GENRE_XUANYI'])
    assert '15正文写作·悬疑约束' in w_guide and 'allowed_disclosure' in w_guide
    assert '16独立审稿·悬疑红线' in r_guide
    assert '17状态提取与事实复核·悬疑口径' in a_guide and 'WORLD' in a_guide

    # 3) draft_messages appends system-only guidance without changing user payload bytes (evidence.py:336 invariant).
    pkg = {'scene': 's1', 'items': [{'source': 'scene:s1', 'text': '核验封条'}]}
    draft = Draft('d1', 's1', 'r1', 1, '沈砚借手电光看清封条边沿。', '2026-11-27T00:00:00Z', 'complete')
    rev_base, _ = draft_messages(pkg, 'review', draft, None, None, '', (), None, genre_ids=None)
    rev_xy, _ = draft_messages(pkg, 'review', draft, None, None, '', (), None, genre_ids=['GENRE_XUANYI'])
    assert rev_xy[-1]['content'] == rev_base[-1]['content']
    assert '【本步必读资料】' in rev_xy[0]['content'] and '【本步必读资料】' in rev_base[0]['content']
    assert '16独立审稿·悬疑红线' in rev_xy[0]['content']
    assert '16独立审稿·悬疑红线' not in rev_base[0]['content']

    rv_base, _ = draft_messages(pkg, 'revise', draft, {'notes': '补动作'}, None, '', (), None, genre_ids=None)
    rv_xy, _ = draft_messages(pkg, 'revise', draft, {'notes': '补动作'}, None, '', (), None, genre_ids=['GENRE_XUANYI'])
    assert rv_xy[-1]['content'] == rv_base[-1]['content']
    assert '15正文写作·悬疑约束' in rv_xy[0]['content']

    # 4) story_extract freezes genre_ids, strips it from model context JSON, and injects 17 guidance into both prompts.
    class _ExtractSpy(FakeProvider):
        def generate(self, messages, **params):
            self.calls.append(messages)
            prompt = messages[0]['content']
            if '{"operations"' in prompt:
                return GenResult(json.dumps({'operations': []}, ensure_ascii=False), 'complete', {}, 'test', {})
            return GenResult(json.dumps({'findings': []}, ensure_ascii=False), 'complete', {}, 'test', {})

    with Store(tmp_path / 'extract_book', create=True, test_mode=True) as store:
        store.init_project('提取测试')
        store.add_brief('雨夜档案室封条失窃')
        c_ref = save_card(store, {'card_id': 'yan', 'kind': 'character', 'origin': 'author',
                                  'body': {'name': '沈砚', 'role': '主角', 'want': '核验封条', 'visibility': 'public'}}, None)
        c_dec = decide_card(store, c_ref, 'approved', '确认')
        s_ref = save_card(store, {'card_id': 'sc1', 'kind': 'scene', 'origin': 'author',
                                  'body': {'title': '封条', 'pov': 'yan', 'goal': '核验封条', 'story_time': '1'}}, None)
        s_dec = decide_card(store, s_ref, 'approved', '确认')
        ch = store.add_chapter(1, '封条')
        sc = store.add_scene(ch.id, 1, json.dumps({'story': {
            'scene_ref': {'card_id': 'sc1', 'version': 1}, 'story_order': 1}}))
        adopt_story(store, baseline(card_refs=[
            {**asdict(c_ref), 'decision_id': c_dec.id},
            {**asdict(s_ref), 'decision_id': s_dec.id},
        ]), {})
        from nw.call_budget import create_budget
        from nw.models import Run
        from nw.store import now as nw_now
        from nw.task_models import Budget
        store.add_run(Run('r-manual', sc.id, 'write', 'author', 'manual', '{}', '{}', '{}', '', 'error', '{}', nw_now(), ''))
        _, d_obj = store.finish_run('r-manual', GenResult('[FAKE] 沈砚借灯光核验门上封条。', 'complete', {}, 'test', {}))
        budget_id = create_budget(store, 'b-ext', Budget(max_calls=10, context_char_limit=60000, output_limit=2000))
        from nw.call_budget import prepare_call
        from nw.call_control import model_settings
        spy = _ExtractSpy()
        cfg = Config('fake', 'http://localhost', 'test', '', 5, {}, store.directory, source_driven=False)
        scope = {'id': 'm-ext-1', 'branch_id': 'main', 'base_revision': 0, 'story_order': 1, 'candidate_delta_refs': []}
        ext_params, _ = prepare_call(store, budget_id, spy.name, cfg.params, [])
        freeze_delta_input(
            store, d_obj.id, scope,
            model_settings(spy, cfg.model, ext_params, 'state-extract-v1'),
            genre_ids=['GENRE_XUANYI'],
        )
        prepare_delta(store, d_obj.id, 'm-ext-1', spy, cfg, budget_id)
        assert len(spy.calls) == 2
        for call in spy.calls:
            assert '17状态提取与事实复核·悬疑口径' in call[0]['content']
            payload = json.loads(call[-1]['content'])
            assert 'genre_ids' not in payload.get('context', {})


def test_manual_author_draft_flows_through_independent_review_extract_and_accept(tmp_path: Path) -> None:
    from dataclasses import asdict
    from nw.cards import decide_card, save_card
    from nw.config import Config
    from nw.llm.base import GenResult
    from nw.novel_flow import resume_job
    from nw.story_state import adopt_story, current_head, state_at
    from nw.studio.library import LibraryService
    from nw.studio.production import ProductionService
    from story_fixture import baseline
    from test_novel_flow import Model, author

    ws = tmp_path / 'ws'
    studio = StudioService(workspace=ws, config_path=tmp_path / 'missing.toml')
    lib = LibraryService(ws)
    prod = ProductionService(studio, lib, test_mode=True)

    # Create a managed novel project directly in the workspace with an approved character + scene.
    ident = 'manualclosure01'
    proj_dir = 'novel-manualclosure'
    assert prod.db.add(ident, proj_dir, '手动稿闭环', {
        'title': '手动稿闭环', 'genre_ids': ['GENRE_XUANYI'], 'idea': '值夜核验封条', 'constraints': '现实悬疑',
    })
    with prod.open_store({'project_dir': proj_dir}, create=True) as store:
        proj = store.init_project('手动稿闭环')
        prod.db.update(ident, project_id=proj.id)
        store.add_brief('值夜核验封条', '现实悬疑')
        c_ref = save_card(store, {'card_id': 'yan', 'kind': 'character', 'origin': 'author',
                                  'body': {'name': '沈砚', 'role': '主角', 'want': '核验封条', 'visibility': 'public'}}, None)
        c_dec = decide_card(store, c_ref, 'approved', '确认')
        s_ref = save_card(store, {'card_id': 'sc-1-1', 'kind': 'scene', 'origin': 'author',
                                  'body': {'title': '封条夜查', 'pov': 'yan', 'goal': '核验门上封条',
                                           'conflict': '值夜人闪烁其词', 'allowed_disclosure': '仅限沈砚现场目击',
                                           'story_time': '1'}}, None)
        s_dec = decide_card(store, s_ref, 'approved', '确认')
        ch = store.add_chapter(1, '封条')
        scene = store.add_scene(ch.id, 1, json.dumps({'story': {
            'scene_ref': {'card_id': 'sc-1-1', 'version': 1}, 'story_order': 1}}))
        adopt_story(store, baseline(card_refs=[
            {**asdict(c_ref), 'decision_id': c_dec.id},
            {**asdict(s_ref), 'decision_id': s_dec.id},
        ]), {})

    class _ManualClosureProvider(Model):
        def __init__(self) -> None:
            super().__init__()
            self.write_or_revise_calls = 0

        def generate(self, messages, **params):
            prompt = messages[0]['content']
            payload = json.loads(messages[-1]['content'])
            if '{"recommendation"' in prompt:
                self.calls.append(messages)
                return GenResult(json.dumps({
                    'recommendation': 'pass', 'notes': '[FAKE] 手动稿通过独立审稿', 'core_changes': [],
                }, ensure_ascii=False), 'complete', {}, 'test', {})
            if '{"operations"' in prompt:
                self.calls.append(messages)
                txt = payload['draft']['text']
                value = '铜钥匙在手' if '铜钥匙' in txt else '封条破损'
                # Revising scene 1 replaces scene 1 at story_order=1, so the prior world state before scene 1 is None.
                ops = [{
                    'op': 'set', 'entity_id': 'seal', 'predicate': 'status',
                    'holder': 'WORLD', 'claim': 'fact',
                    'story_order': payload['story_order'],
                    'disclosure_order': payload['disclosure_order'],
                    'expected_old': None, 'new_value': value,
                    'evidence': [payload['evidence_format']],
                }]
                return GenResult(json.dumps({'operations': ops}, ensure_ascii=False), 'complete', {}, 'test', {})
            if '{"findings"' in prompt:
                self.calls.append(messages)
                return GenResult(json.dumps({'findings': []}, ensure_ascii=False), 'complete', {}, 'test', {})
            self.write_or_revise_calls += 1
            return super().generate(messages, **params)

    # Round A: Author writes a manual draft before first acceptance -> must NOT be overwritten by AI write!
    manual_v1 = '雨夜寂静，沈砚举起手电照向档案室木门，发现门上的封条已经破损。'
    saved_v1 = studio.save_manual_draft(proj_dir, scene.id, manual_v1, branch='main')
    assert saved_v1['draft']['text'] == manual_v1

    novel = prod.db.get(ident)
    provider = _ManualClosureProvider()
    with prod.open_store(novel) as store:
        job_id = prod._new_job(novel, {}, store)
        req = json.loads(store.connection.execute(
            'SELECT request_json FROM novel_jobs WHERE id=?', (job_id,)).fetchone()[0])
        assert req['mode'] == 'revise' and req['scene_ids'] == [scene.id]
        cfg = Config('fake', 'http://localhost', 'test', '', 5, {}, store.directory, source_driven=False)
        pending = resume_job(store, job_id, provider, cfg)
        assert pending.status == 'WAITING' and pending.step == 'batch:confirm', pending.reason
        assert provider.write_or_revise_calls == 0
        # Verify independent review inspected the exact manual prose.
        review_payload = json.loads(provider.calls[0][-1]['content'])
        assert review_payload['draft']['text'] == manual_v1
        done = resume_job(store, job_id, provider, cfg, author('accept'))
        assert done.status == 'DONE', done.reason
        accepted_1 = store.get('draft', store.accepted(scene.id).draft_id)
        assert accepted_1.text == manual_v1
        head_1 = current_head(store)
        assert [f.value for f in state_at(store, 'main', head_1.revision, 1, 'WORLD').facts] == ['封条破损']

    # Round B: Author manually edits the ALREADY-accepted scene -> must trigger revise & close finish() deadlock!
    manual_v2 = '雨夜寂静，沈砚举起手电，不但发现封条破损，还在门缝下拾到一枚旧铜钥匙。'
    studio.save_manual_draft(proj_dir, scene.id, manual_v2, branch='main')
    novel = prod.db.get(ident)
    provider2 = _ManualClosureProvider()
    with prod.open_store(novel) as store:
        job_id2 = prod._new_job(novel, {}, store)
        req2 = json.loads(store.connection.execute(
            'SELECT request_json FROM novel_jobs WHERE id=?', (job_id2,)).fetchone()[0])
        assert req2['mode'] == 'revise' and req2['scene_ids'] == [scene.id]
        cfg = Config('fake', 'http://localhost', 'test', '', 5, {}, store.directory, source_driven=False)
        pending2 = resume_job(store, job_id2, provider2, cfg)
        assert pending2.status == 'WAITING' and pending2.step == 'batch:confirm', pending2.reason
        assert provider2.write_or_revise_calls == 0
        done2 = resume_job(store, job_id2, provider2, cfg, author('accept'))
        assert done2.status == 'DONE', done2.reason
        accepted_2 = store.get('draft', store.accepted(scene.id).draft_id)
        assert accepted_2.text == manual_v2
        head_2 = current_head(store)
        assert [f.value for f in state_at(store, 'main', head_2.revision, 1, 'WORLD').facts] == ['铜钥匙在手']


def test_studio_quality_15_17_http_and_frontend_execution_hooks(tmp_path: Path) -> None:
    from dataclasses import asdict
    import http.client
    import threading
    from nw.cards import decide_card, save_card
    from nw.config import Config
    from nw.llm.base import GenResult
    from nw.novel_flow import resume_job
    from nw.story_state import adopt_story
    from nw.studio.library import LibraryService
    from nw.studio.production import ProductionService
    from nw.studio.server import create_studio_server
    from story_fixture import baseline
    from test_novel_flow import Model, author

    js_root = ROOT / 'src' / 'nw' / 'studio' / 'static' / 'js'
    inspector_js = (js_root / 'components' / 'Inspector.js').read_text(encoding='utf-8')
    assert 'inspectorExecutionStatus' in inspector_js and 'inspectorWritingContract' in inspector_js
    assert 'inspectorStateDelta' in inspector_js and 'inspectorReviewDraft' in inspector_js
    studio_js = (js_root / 'pages' / 'studio.js').read_text(encoding='utf-8')
    assert 'sceneExecutionRibbon' in studio_js and 'sceneWritingBrief' in studio_js
    assert 'reviewManualDraft' in studio_js and 'sceneExecutionRibbonBox' in studio_js
    decisions_js = (js_root / 'pages' / 'studio-decisions.js').read_text(encoding='utf-8')
    assert 'batchAcceptanceGate' in decisions_js and 'batchAcceptanceSummary' in decisions_js

    ws = tmp_path / 'ws'
    studio = StudioService(workspace=ws, config_path=tmp_path / 'missing.toml')
    lib = LibraryService(ws)
    prod = ProductionService(studio, lib, test_mode=True)
    ident = 'qualityhttp01'
    proj_dir = 'novel-qualityhttp'
    assert prod.db.add(ident, proj_dir, '质量接口验收', {
        'title': '质量接口验收', 'genre_ids': ['GENRE_XUANYI'], 'idea': '档案夜查', 'constraints': '现实悬疑',
    })
    with prod.open_store({'project_dir': proj_dir}, create=True) as store:
        proj = store.init_project('质量接口验收')
        prod.db.update(ident, project_id=proj.id)
        store.add_brief('档案夜查', '现实悬疑')
        c_ref = save_card(store, {'card_id': 'yan', 'kind': 'character', 'origin': 'author',
                                  'body': {'name': '沈砚', 'role': '主角', 'want': '查找缺失页码', 'visibility': 'public'}}, None)
        c_dec = decide_card(store, c_ref, 'approved', '确认')
        s_ref = save_card(store, {'card_id': 'sc-q-1', 'kind': 'scene', 'origin': 'author',
                                  'body': {'title': '档案核验', 'pov': 'yan', 'goal': '查找缺失页码',
                                           'conflict': '门禁记录被改写', 'allowed_disclosure': '仅限现场所见',
                                           'story_time': '1'}}, None)
        s_dec = decide_card(store, s_ref, 'approved', '确认')
        ch = store.add_chapter(1, '档案')
        scene = store.add_scene(ch.id, 1, json.dumps({'story': {
            'scene_ref': {'card_id': 'sc-q-1', 'version': 1}, 'story_order': 1}}))
        adopt_story(store, baseline(card_refs=[
            {**asdict(c_ref), 'decision_id': c_dec.id},
            {**asdict(s_ref), 'decision_id': s_dec.id},
        ]), {})

    studio.save_manual_draft(proj_dir, scene.id, '沈砚翻开值班簿，确认第三页被人整页撕去。', branch='main')

    server = create_studio_server(studio, host='127.0.0.1', port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]

        def get_json(path: str) -> tuple[int, dict]:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            try:
                conn.request('GET', path)
                resp = conn.getresponse()
                return resp.status, json.loads(resp.read().decode('utf-8'))
            finally:
                conn.close()

        # Before review: manual draft surfaced as needs_review with writing_contract & zero delta.
        st1, q1 = get_json(f'/api/novels/{ident}/quality?scene={scene.id}')
        assert st1 == 200
        assert q1['writing_contract']['pov'] == 'yan'
        assert q1['writing_contract']['allowed_disclosure'] == '仅限现场所见'
        assert q1['writing_contract']['writer_review_focus']
        assert q1['writing_contract']['acceptance_focus']
        assert q1['draft_status']['is_manual'] is True
        assert q1['draft_status']['is_accepted'] is False
        assert q1['draft_status']['needs_review'] is True
        assert q1['draft_status']['stage_label'] == '手动修改待审稿'
        assert q1['delta'] is None and q1['fact_findings'] == []

        # Run independent review + extract + accept on the manual draft.
        class _AcceptModel(Model):
            def generate(self, messages, **params):
                prompt = messages[0]['content']
                payload = json.loads(messages[-1]['content'])
                if '{"recommendation"' in prompt:
                    return GenResult(json.dumps({'recommendation': 'pass', 'notes': '通过', 'core_changes': []}, ensure_ascii=False), 'complete', {}, 'test', {})
                if '{"operations"' in prompt:
                    return GenResult(json.dumps({'operations': [{
                        'op': 'set', 'entity_id': 'logbook', 'predicate': 'page3',
                        'holder': 'WORLD', 'claim': 'fact',
                        'story_order': payload['story_order'],
                        'disclosure_order': payload['disclosure_order'],
                        'expected_old': None, 'new_value': '已撕毁',
                        'evidence': [payload['evidence_format']],
                    }]}, ensure_ascii=False), 'complete', {}, 'test', {})
                if '{"findings"' in prompt:
                    return GenResult(json.dumps({'findings': []}, ensure_ascii=False), 'complete', {}, 'test', {})
                return super().generate(messages, **params)

        novel = prod.db.get(ident)
        with prod.open_store(novel) as store:
            jid = prod._new_job(novel, {}, store)
            cfg = Config('fake', 'http://localhost', 'test', '', 5, {}, store.directory, source_driven=False)
            prov = _AcceptModel()
            wait_res = resume_job(store, jid, prov, cfg)
            assert wait_res.step == 'batch:confirm'
            assert resume_job(store, jid, prov, cfg, author('accept')).status == 'DONE'

        st2, q2 = get_json(f'/api/novels/{ident}/quality?scene={scene.id}')
        assert st2 == 200
        assert q2['draft_status']['is_accepted'] is True
        assert q2['draft_status']['needs_review'] is False
        assert q2['draft_status']['review_recommendation'] == 'pass'
        assert q2['draft_status']['has_delta'] is True
        assert q2['draft_status']['stage_label'] == '已定稿入库'
        assert len(q2['delta']['world_operations']) == 1
        assert q2['delta']['world_operations'][0]['new_value'] == '已撕毁'
        assert q2['fact_findings'] == []
    finally:
        server.shutdown()
        server.server_close()


def test_post17_chapter_summary_and_periodic_reviews_feed_next_chapter_planning(tmp_path: Path) -> None:
    from dataclasses import asdict
    from nw.acceptance import accept_batch
    from nw.call_budget import create_budget
    from nw.cards import decide_card, save_card
    from nw.config import Config
    from nw.llm.base import GenResult
    from nw.models import Run
    from nw.planning import prepare_plan_task
    from nw.store import now as nw_now
    from nw.story_state import adopt_story, current_head
    from nw.studio.library import LibraryService
    from nw.studio.production import ProductionService
    from nw.task_models import Budget
    from story_fixture import baseline, draft_for, proposal

    ws = tmp_path / 'ws'
    studio = StudioService(workspace=ws, config_path=tmp_path / 'missing.toml')
    lib = LibraryService(ws)
    prod = ProductionService(studio, lib, test_mode=True)
    ident = 'post17loop01'
    proj_dir = 'novel-post17loop'
    assert prod.db.add(ident, proj_dir, '三章复盘闭环', {
        'title': '三章复盘闭环', 'genre_ids': ['GENRE_XUANYI'], 'idea': '三章连查旧案', 'constraints': '现实悬疑',
    })

    scene_ids: list[str] = []
    with prod.open_store({'project_dir': proj_dir}, create=True) as store:
        proj = store.init_project('三章复盘闭环')
        prod.db.update(ident, project_id=proj.id)
        store.add_brief('三章连查旧案', '现实悬疑')
        approvals = []
        c_ref = save_card(store, {'card_id': 'yan', 'kind': 'character', 'origin': 'author',
                                  'body': {'name': '沈砚', 'role': '主角', 'want': '追查旧案', 'visibility': 'public'}}, None)
        approvals.append({**asdict(c_ref), 'decision_id': decide_card(store, c_ref, 'approved', '确认').id})
        p_ref = save_card(store, {'card_id': 'p-key', 'kind': 'promise', 'origin': 'author',
                                  'body': {'title': '七道刻痕', 'setup': '钥匙上的七道刻痕对应七次查验',
                                           'payoff': '终章核验簿册揭晓第七次查验真相'}}, None)
        approvals.append({**asdict(p_ref), 'decision_id': decide_card(store, p_ref, 'approved', '确认').id})
        titles = {1: '夜查封条', 2: '值班簿裂页', 3: '档案室对质'}
        for ch_idx in (1, 2, 3):
            s_ref = save_card(store, {'card_id': f'sc-{ch_idx}-1', 'kind': 'scene', 'origin': 'author',
                                      'body': {'title': titles[ch_idx], 'pov': 'yan', 'goal': '核验线索', 'story_time': str(ch_idx)}}, None)
            approvals.append({**asdict(s_ref), 'decision_id': decide_card(store, s_ref, 'approved', '确认').id})
            ch = store.add_chapter(ch_idx, f'第{ch_idx}章案卷')
            sc = store.add_scene(ch.id, 1, json.dumps({'story': {
                'scene_ref': {'card_id': f'sc-{ch_idx}-1', 'version': 1}, 'story_order': ch_idx}}))
            scene_ids.append(sc.id)
        head = adopt_story(store, baseline(card_refs=approvals), {})

        # Before acceptance, saving chapter summary raises clean ValueError (never KeyError).
        with pytest.raises(ValueError, match='CHAPTER_SCOPE_INCOMPLETE'):
            studio.record_chapter_summary(proj_dir, 1, '未接受前尝试填写')
        with pytest.raises(ValueError, match='CHAPTER_SCOPE_INCOMPLETE'):
            prod.save_chapter_summary(ident, 1, {'summary': '未接受前尝试填写'})

        # Accept all 3 chapters with real WORLD facts, character beliefs, and promise planting.
        for ch_idx, sid in enumerate(scene_ids, start=1):
            head = current_head(store, 'main')
            txt = f'[FAKE] 第{ch_idx}章正文：沈砚查到钥匙上的七道刻痕，并怀疑值夜人撒谎。'
            draft = draft_for(store, sid, txt)
            ops = []
            if ch_idx == 1:
                ops.extend([
                    {'op': 'set', 'entity_id': 'p-key', 'predicate': 'promise_stage', 'holder': 'WORLD',
                     'claim': 'fact', 'story_order': 1, 'disclosure_order': [1, 1, 0],
                     'expected_old': None, 'new_value': 'planted',
                     'evidence': [{'draft_id': draft.id, 'text_sha256': '', 'start': 0, 'end': 10}]},
                    {'op': 'set', 'entity_id': 'guard', 'predicate': 'trust', 'holder': 'yan',
                     'claim': 'suspicion', 'story_order': 1, 'disclosure_order': [1, 1, 0],
                     'expected_old': None, 'new_value': '值夜人撒谎',
                     'evidence': [{'draft_id': draft.id, 'text_sha256': '', 'start': 0, 'end': 10}]},
                ])
            from nw.story_delta import draft_digest
            for op in ops:
                op['evidence'][0]['text_sha256'] = draft_digest(draft)
            req = proposal(store, head, draft, ops)
            accept_batch(store, [req], head, f'accept-ch-{ch_idx}')
            snap = {'messages': [{'content': json.dumps({'draft': {'id': draft.id}})}]}
            run = Run(f'rev-{sid}', sid, 'review', 'author', 'manual-review', '{}',
                      json.dumps(snap), '{}', '', 'error', '{}', nw_now(), '')
            store.add_run(run)
            store.finish_run(run.id, GenResult('{"recommendation":"pass"}', 'complete', {}, 'fixture', {}))

    # Versioned scene titles surface cleanly in project_overview and ProgressTree!
    overview = studio.project_overview(proj_dir)
    assert [s['title'] for s in overview['scenes']] == ['夜查封条', '值班簿裂页', '档案室对质']
    prog = prod.progress(ident)
    chapter_nodes = [n for n in prog['tree'] if n['label'].startswith('第1章')]
    assert chapter_nodes and chapter_nodes[0]['children'][0]['label'] == '场1 · 夜查封条'

    # Continuation overview surfaces all 3 chapters, due periodic reviews at ch3, promise snapshot, and knowledge matrix.
    cont = prod.continuation(ident)
    assert cont['managed_story'] is True and len(cont['chapters']) == 3
    ch3 = cont['chapters'][2]
    assert ch3['scope_complete'] is True and ch3['summary_status'] == 'ready'
    ch3_review_kinds = {r['kind'] for r in ch3['reviews']}
    assert {'resource-update', 'character', 'cost', 'commitment', 'resource-inventory', 'commitment-ending'} <= ch3_review_kinds
    assert cont['promises']['items'][0]['card_id'] == 'p-key'
    assert cont['promises']['items'][0]['accepted_stage'] == 'planted'
    assert cont['promises']['items'][0]['planted_chapter'] == 1
    assert set(cont['knowledge_matrix']['holders']) >= {'WORLD', 'READER', 'yan'}
    assert any(row['entity_id'] == 'guard' and 'yan' in row['cells'] for row in cont['knowledge_matrix']['matrix'])

    # Save chapter 3 summary and periodic character/cost reviews -> verify next-chapter planning receives them!
    prod.save_chapter_summary(ident, 3, {'summary': '沈砚在档案室与值夜人对质，锁定钥匙七道刻痕指向旧查验簿。'})
    prod.save_chapter_review(ident, 3, 'character', {'finding': '沈砚三章行为均符合谨慎求证的初始设定，无突变。'})
    prod.save_chapter_review(ident, 3, 'cost', {'finding': '三章累积了值夜人警惕与体力消耗代价，需在第四章延续。'})

    with prod.open_store({'project_dir': proj_dir}) as store:
        from nw.chapter_records import continuation_reviews, continuation_summary
        from nw.chapter_state import continuation_chapter_state
        from nw.models import Chapter
        from nw.story_state import revision_state

        head = current_head(store, 'main')
        handoff = continuation_chapter_state(store, head, revision_state(store, head))
        assert handoff is not None and handoff['chapter']['index'] == 3
        summ = continuation_summary(store, head, 3)
        assert summ is not None and summ['summary'] == '沈砚在档案室与值夜人对质，锁定钥匙七道刻痕指向旧查验簿。'
        revs = continuation_reviews(store, head, Chapter(**handoff['chapter']))
        findings = [r['finding'] for r in revs]
        assert any('沈砚三章行为' in f for f in findings)
        assert any('累积了值夜人警惕' in f for f in findings)


def test_post17_branch_continuation_signals_and_finish_check_lifecycle(tmp_path: Path) -> None:
    from dataclasses import asdict
    from nw.acceptance import accept_batch
    from nw.cards import decide_card, save_card
    from nw.llm.base import GenResult
    from nw.models import Run
    from nw.store import now as nw_now
    from nw.story_state import adopt_story, apply_settings, current_head
    from nw.studio.library import LibraryService
    from nw.studio.production import ProductionService
    from story_fixture import baseline, draft_for, proposal

    ws = tmp_path / 'ws'
    studio = StudioService(workspace=ws, config_path=tmp_path / 'missing.toml')
    lib = LibraryService(ws)
    prod = ProductionService(studio, lib, test_mode=True)
    ident = 'post17finish01'
    proj_dir = 'novel-post17finish'
    assert prod.db.add(ident, proj_dir, '分支与完稿体检', {
        'title': '分支与完稿体检', 'genre_ids': ['GENRE_XUANYI'], 'idea': '一章短篇测试', 'constraints': '现实悬疑',
    })

    with prod.open_store({'project_dir': proj_dir}, create=True) as store:
        proj = store.init_project('分支与完稿体检')
        prod.db.update(ident, project_id=proj.id)
        store.add_brief('一章短篇测试', '现实悬疑')
        c_ref = save_card(store, {'card_id': 'yan', 'kind': 'character', 'origin': 'author',
                                  'body': {'name': '沈砚', 'role': '主角', 'want': '核验', 'visibility': 'public'}}, None)
        s_ref = save_card(store, {'card_id': 'sc-1', 'kind': 'scene', 'origin': 'author',
                                  'body': {'title': '夜查封条', 'pov': 'yan', 'goal': '核验', 'story_time': '1'}}, None)
        ch = store.add_chapter(1, '封条')
        sc = store.add_scene(ch.id, 1, json.dumps({'story': {
            'scene_ref': {'card_id': 'sc-1', 'version': 1}, 'story_order': 1}}))
        head = adopt_story(store, baseline(card_refs=[
            {**asdict(c_ref), 'decision_id': decide_card(store, c_ref, 'approved', '确认').id},
            {**asdict(s_ref), 'decision_id': decide_card(store, s_ref, 'approved', '确认').id},
        ]), {})
        draft = draft_for(store, sc.id, '[FAKE] 沈砚查明封条真相。')
        accept_batch(store, [proposal(store, head, draft, [])], head, 'accept-1')
        snap = {'messages': [{'content': json.dumps({'draft': {'id': draft.id}})}]}
        run = Run('rev-1', sc.id, 'review', 'author', 'manual-review', '{}',
                  json.dumps(snap), '{}', '', 'error', '{}', nw_now(), '')
        store.add_run(run)
        store.finish_run(run.id, GenResult('{"recommendation":"pass"}', 'complete', {}, 'fixture', {}))

    # The main branch can continue directly and can finish when the checks pass.
    prog_main = prod.progress(ident)
    assert prog_main['continuation']['needs_candidate_branch'] is False
    assert prog_main['continuation']['summary_pending_chapters'] == [1]

    fc_main = prod.finish_check(ident)
    assert fc_main['ready'] is True and fc_main['blockers'] == []
    assert fc_main['summary']['passed_count'] == fc_main['summary']['total_checks'] == 9
    assert any(a['kind'] == 'chapter_summary' for a in fc_main['advisories'])

    # 2) Fork candidate branch and change approved setting -> human-readable revalidation labels + finish_check blocked on branch_main.
    prod.fork_branch(ident, {'name': '第二章候选'})
    with prod.open_store({'project_dir': proj_dir}) as store:
        w_ref = save_card(store, {'card_id': 'w-new', 'kind': 'world', 'origin': 'author',
                                  'body': {'title': '新规', 'rule': '夜间封锁档案库', 'limits': '限时进入'}}, None)
        w_dec = decide_card(store, w_ref, 'approved', '新增规则')
        apply_settings(store, current_head(store, '第二章候选'), [w_dec.id], 'apply-w-new')

    b_status = prod.branch_status(ident)
    assert b_status['needs_revalidation'] == [sc.id]
    assert b_status['revalidation_details'] == [{'id': sc.id, 'label': '第1章·场1 夜查封条'}]
    fc_cand = prod.finish_check(ident)
    assert fc_cand['ready'] is False
    assert any(c['id'] == 'branch_main' and not c['passed'] for c in fc_cand['checks'])

    # 3) Revalidate & accept on candidate branch -> progress signals can_promote, promote succeeds, finish() completes!
    with prod.open_store({'project_dir': proj_dir}) as store:
        cand_head = current_head(store, '第二章候选')
        new_draft = draft_for(store, sc.id, '[FAKE] 沈砚在封锁前查明封条真相。')
        accept_batch(store, [proposal(store, cand_head, new_draft, [])], cand_head, 'reval-1')
        snap2 = {'messages': [{'content': json.dumps({'draft': {'id': new_draft.id}})}]}
        run2 = Run('rev-2', sc.id, 'review', 'author', 'manual-review', '{}',
                   json.dumps(snap2), '{}', '', 'error', '{}', nw_now(), '')
        store.add_run(run2)
        store.finish_run(run2.id, GenResult('{"recommendation":"pass"}', 'complete', {}, 'fixture', {}))

    b_ready = prod.branch_status(ident)
    assert b_ready['can_promote'] is True
    assert b_ready['changed_scene_details'] == [{'id': sc.id, 'label': '第1章·场1 夜查封条'}]
    assert prod.progress(ident)['continuation']['can_promote'] is True

    promoted = prod.promote_branch(ident, {
        'expected_main': b_ready['main_head']['revision'],
        'expected_candidate': b_ready['candidate_head']['revision'],
        'reason': '旧稿复核完毕，确认合并回主线',
    })
    assert promoted['status'] == 'PROMOTED' and promoted['current_branch'] == 'main'
    assert prod.finish_check(ident)['ready'] is True
    assert prod.finish(ident)['status'] == 'DONE'


def test_post17_continuation_finish_check_http_and_frontend_hooks(tmp_path: Path) -> None:
    from dataclasses import asdict
    import http.client
    import threading
    from nw.acceptance import accept_batch
    from nw.cards import decide_card, save_card
    from nw.llm.base import GenResult
    from nw.models import Run
    from nw.store import now as nw_now
    from nw.story_state import adopt_story
    from nw.studio.library import LibraryService
    from nw.studio.production import ProductionService
    from nw.studio.server import create_studio_server
    from story_fixture import baseline, draft_for, proposal

    js_root = ROOT / 'src' / 'nw' / 'studio' / 'static' / 'js'
    bc_js = (js_root / 'components' / 'BookContinuation.js').read_text(encoding='utf-8')
    for tok in ('bookContinuationHub', 'chapterContinuationList', 'promiseContinuityPanel',
                'knowledgeMatrixPanel', 'finishReadinessPanel', 'finishReadinessDrawer',
                'confirmFinishBook', 'data-summary-form', 'data-review-form'):
        assert tok in bc_js
    book_js = (js_root / 'pages' / 'book.js').read_text(encoding='utf-8')
    assert 'renderContinuationHub' in book_js and '/continuation' in book_js and '/finish-check' in book_js
    studio_js = (js_root / 'pages' / 'studio.js').read_text(encoding='utf-8')
    for tok in ('studioContinuationNotice', 'branchBadge', 'quickOpenBranches', 'quickRevalidate'):
        assert tok in studio_js
    decisions_js = (js_root / 'pages' / 'studio-decisions.js').read_text(encoding='utf-8')
    assert 'revalidation_details' in decisions_js and 'changed_scene_details' in decisions_js

    ws = tmp_path / 'ws'
    studio = StudioService(workspace=ws, config_path=tmp_path / 'missing.toml')
    lib = LibraryService(ws)
    prod = ProductionService(studio, lib, test_mode=True)
    ident = 'post17http01'
    proj_dir = 'novel-post17http'
    assert prod.db.add(ident, proj_dir, '续写接口测试', {
        'title': '续写接口测试', 'genre_ids': ['GENRE_XUANYI'], 'idea': '档案复盘', 'constraints': '现实悬疑',
    })
    with prod.open_store({'project_dir': proj_dir}, create=True) as store:
        proj = store.init_project('续写接口测试')
        prod.db.update(ident, project_id=proj.id)
        store.add_brief('档案复盘', '现实悬疑')
        c_ref = save_card(store, {'card_id': 'yan', 'kind': 'character', 'origin': 'author',
                                  'body': {'name': '沈砚', 'role': '主角', 'want': '核验', 'visibility': 'public'}}, None)
        s_ref = save_card(store, {'card_id': 'sc-h1', 'kind': 'scene', 'origin': 'author',
                                  'body': {'title': '初章验封', 'pov': 'yan', 'goal': '核验', 'story_time': '1'}}, None)
        ch = store.add_chapter(1, '初章')
        sc = store.add_scene(ch.id, 1, json.dumps({'story': {
            'scene_ref': {'card_id': 'sc-h1', 'version': 1}, 'story_order': 1}}))
        head = adopt_story(store, baseline(card_refs=[
            {**asdict(c_ref), 'decision_id': decide_card(store, c_ref, 'approved', '确认').id},
            {**asdict(s_ref), 'decision_id': decide_card(store, s_ref, 'approved', '确认').id},
        ]), {})
        draft = draft_for(store, sc.id, '[FAKE] 沈砚记录档案页码并收好钥匙。')
        accept_batch(store, [proposal(store, head, draft, [])], head, 'http-accept-1')
        snap = {'messages': [{'content': json.dumps({'draft': {'id': draft.id}})}]}
        run = Run('rev-h1', sc.id, 'review', 'author', 'manual-review', '{}',
                  json.dumps(snap), '{}', '', 'error', '{}', nw_now(), '')
        store.add_run(run)
        store.finish_run(run.id, GenResult('{"recommendation":"pass"}', 'complete', {}, 'fixture', {}))

    server = create_studio_server(studio, host='127.0.0.1', port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]

        def req_json(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            try:
                headers = {'Content-Type': 'application/json'} if body is not None else {}
                conn.request(method, path, body=json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None, headers=headers)
                resp = conn.getresponse()
                return resp.status, json.loads(resp.read().decode('utf-8'))
            finally:
                conn.close()

        st_c, cont = req_json('GET', f'/api/novels/{ident}/continuation')
        assert st_c == 200 and cont['managed_story'] is True and len(cont['chapters']) == 1
        assert cont['chapters'][0]['summary_status'] == 'ready'

        st_s, saved_s = req_json('POST', f'/api/novels/{ident}/chapters/1/summary', {
            'summary': '沈砚核验档案并收好钥匙，锁定次日追查方向。',
            'input_sha256': cont['chapters'][0]['summary_input_sha256'],
        })
        assert st_s == 200 and saved_s['status'] == 'recorded'

        res_rev = next(r for r in cont['chapters'][0]['reviews'] if r['kind'] == 'resource-update')
        st_r, saved_r = req_json('POST', f'/api/novels/{ident}/chapters/1/reviews/resource-update', {
            'finding': '本章沈砚新增铜钥匙一件，其余资源无消耗。',
            'input_sha256': res_rev['input_sha256'],
        })
        assert st_r == 200 and saved_r['status'] == 'recorded'

        st_f, fc = req_json('GET', f'/api/novels/{ident}/finish-check')
        assert st_f == 200 and fc['ready'] is True and len(fc['checks']) == 9
        assert not any(a['kind'] == 'chapter_summary' for a in fc['advisories'])
    finally:
        server.shutdown()
        server.server_close()


def test_current_reference_search_excludes_navigation_and_unrelated_step_materials(tmp_path: Path) -> None:
    from nw.materials.stage_input import extract_step_keys
    from nw.step_materials_reader import retrieve_step_materials
    from six_step_fixture import material_row, seed_materials

    text = '# 资料导航\n1.1_动机\nPLOT_MECHANISM_DUNGEON\n'
    assert '资料导航' not in extract_step_keys(text)
    rule = material_row('authority', 'world', '印章权限', '当班记录员签名方可改动。')
    action = material_row('gesture', 'expression', '印章权限', '让手上动作承担停顿。')
    seed_materials(tmp_path, rule, action)
    matching = retrieve_step_materials(tmp_path, 'story_cards', '印章权限', test_mode=True)
    assert [row['id'] for row in matching] == ['authority']
    matching = retrieve_step_materials(tmp_path, 'draft_chapter', '印章权限', test_mode=True)
    assert [row['id'] for row in matching] == ['gesture']


def test_wizard_options_bind_to_current_steps_and_reach_the_saved_project_card(tmp_path: Path) -> None:
    from nw.studio import catalog
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    selected = 'PLOT_MECHANISM_DUNGEON'
    assert catalog.option_map('hook')[f'hook.{selected}']['stages'] == [
        'book_outline', 'volume_outline', 'chapter_card',
    ]
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.start(genre_ids=['GENRE_XUANHUAN'], mechanism_ids=[selected], chapter_count=1)
    chapter = user_json(book.model.calls[4])
    choice_ids = {row['id'] for row in chapter['project_card_reference']['card']['preferences']}
    assert selected in choice_ids
    assert selected in chapter['wizard_preferences']['mechanism_ids']


def test_round12_client_sandbox_context_cards_search_and_adopt_hooks(tmp_path: Path) -> None:
    import http.client
    import threading
    from nw.studio.api import StudioService
    from nw.studio.server import create_studio_server

    js_root = ROOT / 'src' / 'nw' / 'studio' / 'static' / 'js'
    prerequisites = (js_root / 'pages' / 'prerequisites.js').read_text(encoding='utf-8')
    assert 'stepMaterialPreview' in prerequisites and 'data.sources' in prerequisites
    kb = (js_root / 'pages' / 'kb.js').read_text(encoding='utf-8')
    assert '/kb/step-blueprint' in kb and '/materials/detail' in kb
    ws = tmp_path / 'ws'
    studio = StudioService(workspace=ws, config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, host='127.0.0.1', port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]

        def req_json(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            try:
                headers = {'Content-Type': 'application/json'} if body is not None else {}
                raw = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
                conn.request(method, path, body=raw, headers=headers)
                resp = conn.getresponse()
                return resp.status, json.loads(resp.read().decode('utf-8'))
            finally:
                conn.close()

        st_bp, bp = req_json('GET', '/api/pipeline/blueprint?scope=chapter')
        assert st_bp == 200 and [step['stage'] for step in bp['design_steps']] == ['chapter_card'] and len(bp['runtime_steps']) == 2

        st_sim, sim = req_json('POST', '/api/pipeline/simulate', {
            'scope': 'chapter', 'stage': 'draft_chapter', 'brief_text': '按现场人物的说话习惯写对白',
        })
        assert st_sim == 200 and 'usage_rules' in sim and 'sources' in sim

        st_ms, ms = req_json('GET', '/api/materials/search?stage=story_cards&limit=5&offset=0')
        assert st_ms == 200 and 'items' in ms
        st_ls, ls = req_json('GET', '/api/ledger/search?disposition=open&limit=5&offset=0')
        assert st_ls == 200 and 'facets' in ls

        st_n, created = req_json('POST', '/api/novels', {
            'genre_ids': ['GENRE_XUANYI'], 'title': '客户端全闭环验证',
            'idea': '旧港封条夜查', 'design_mode': 'manual',
        })
        assert st_n == 201
        novel = created['novel']
        ident = novel['id']
        proj = novel['project_dir']

        st_br, br = req_json('POST', f'/api/projects/{proj}/brief', {
            'text': '旧港刑警林沉夜查封条破口', 'constraints': '单章单POV；禁止机械降神',
        })
        assert st_br == 200 and br['version'] >= 2

        st_bi, bi = req_json('POST', f'/api/projects/{proj}/bible', {
            'kind': 'world', 'name': '潮汐锁港表', 'body': '每日23:00涨潮漫过北栈桥',
        })
        assert st_bi == 200 and bi['name'] == '潮汐锁港表'

        st_ch, ch = req_json('POST', f'/api/projects/{proj}/chapters', {'index': 1, 'title': '潮封栈桥'})
        assert st_ch == 200
        st_sc, sc = req_json('POST', f'/api/projects/{proj}/scenes', {
            'chapter_id': ch['id'], 'index': 1, 'card': {'title': '夜查封条'},
        })
        assert st_sc == 200

        st_c1, c1 = req_json('POST', f'/api/projects/{proj}/cards', {
            'card_id': 'char_lin', 'kind': 'character',
            'body': {'name': '林沉', 'role': '刑警主角', 'want': '查清封条破损真相', 'visibility': 'public'},
            'auto_approve': True, 'apply_to_branch': True, 'branch': 'main',
        })
        assert st_c1 == 200 and c1['status'] == 'approved'

        st_c2, c2 = req_json('POST', f'/api/projects/{proj}/cards', {
            'card_id': 'sc_card_01', 'kind': 'scene',
            'body': {
                'title': '夜查封条', 'pov': 'char_lin', 'goal': '核验封条完整性',
                'conflict': '涨潮倒计时', 'allowed_disclosure': '仅限手电可见物证',
                'characters': ['char_lin'],
            },
            'auto_approve': True, 'apply_to_branch': True, 'branch': 'main',
            'bind_scene_id': sc['id'], 'story_order': 1,
        })
        assert st_c2 == 200 and c2['status'] == 'approved'

        st_cl, cl = req_json('GET', f'/api/projects/{proj}/cards')
        assert st_cl == 200 and {c['card_id'] for c in cl['cards']} >= {'char_lin', 'sc_card_01'}

        # Legacy unmanaged project can also be adopted one-click via /api/projects/{dir}/adopt
        st_lp, _ = req_json('POST', '/api/projects', {
            'dir_name': 'legacy-adopt-proj', 'title': '历史未接管项目', 'brief_text': '旧稿导入',
        })
        assert st_lp == 201
        st_ad, ad = req_json('POST', '/api/projects/legacy-adopt-proj/adopt', {
            'include_approved_cards': True, 'entities': ['seal'], 'predicates': ['status'],
        })
        assert st_ad == 200 and ad['branch_id'] == 'main'

        st_ctx, ctx_data = req_json('GET', f'/api/projects/{proj}/scenes/{sc["id"]}/context?branch=main&char_limit=24000')
        assert st_ctx == 200 and ctx_data['total_chars'] > 0 and len(ctx_data['items']) >= 1

        draft_text = '林沉蹲在北栈桥边，借着手电筒看清封条已经断裂。'
        st_dr, dr = req_json('POST', f'/api/projects/{proj}/scenes/{sc["id"]}/draft', {
            'text': draft_text, 'branch': 'main',
        })
        assert st_dr == 200 and dr['draft']['id']
        quote = '封条已经断裂'
        q_start = draft_text.index(quote)
        q_end = q_start + len(quote)

        st_dl, dl = req_json('POST', f'/api/projects/{proj}/scenes/{sc["id"]}/delta', {
            'draft_id': dr['draft']['id'],
            'branch': 'main',
            'story_order': 1,
            'operations': [{
                'op': 'set',
                'entity_id': 'seal',
                'predicate': 'status',
                'holder': 'WORLD',
                'claim': 'fact',
                'story_order': 1,
                'disclosure_order': [1, 1, 0],
                'expected_old': None,
                'new_value': 'broken',
                'evidence': [{'start': q_start, 'end': q_end}],
            }],
        })
        assert st_dl == 200 and dl['findings'] == []

        st_q, q_res = req_json('GET', f'/api/novels/{ident}/quality?scene={sc["id"]}')
        assert st_q == 200
        assert q_res['writing_contract']['pov'] == 'char_lin'
        assert q_res['writing_contract']['writer_review_focus']
        assert q_res['delta']['id'] == dl['delta']['id']
    finally:
        server.shutdown()
        server.server_close()


def test_round13_quarantine_unblocking_f2_closure_and_step_material_slimming() -> None:
    """Verify Round 13 raw-material unblocking, F2 closure, network prerequisites, and step slimming."""
    from collections import Counter
    from nw.materials import character_prerequisites, stage_input, world_prerequisites
    from nw.materials.step_organizer import reference_snapshot_matches
    from nw.studio import catalog as studio_catalog

    # 1. World & Character derived network prerequisites adjudicated and expanded
    assert len(world_prerequisites.SPECS) == 86
    assert {k for k, v in world_prerequisites.SPECS.items() if v['status'] == 'unresolved'} == set()
    for wid in ('C00045', 'C00110', 'C00062', 'C00116', 'C00415', 'C00419'):
        assert world_prerequisites.SPECS[wid]['status'] == 'conditional'
    assert len(character_prerequisites.SPECS) == 55
    for cid in ('C00616', 'C00618', 'C00619', 'C00627', 'C00856', 'C01235', 'C01304', 'C01707'):
        assert character_prerequisites.SPECS[cid]['status'] == 'conditional'

    # 2. Step modules slimmed, boilerplate stripped, parsers & explicit usage boundaries intact
    steps_dir = ROOT / 'src' / 'nw' / 'materials' / 'steps'
    total_step_bytes = sum(p.stat().st_size for p in steps_dir.glob('*.py'))
    assert total_step_bytes < 9_500_000, f'Expected slimmed steps/*.py < 9.5 MB, got {total_step_bytes}'

    for dyn_file in steps_dir.glob('*dynamic_network*.py'):
        assert '【追溯原值】' not in dyn_file.read_text(encoding='utf-8'), dyn_file.name
    for combo_file in steps_dir.glob('type_adaptation_type_combinations*.py'):
        assert '【现行裁定依据】' not in combo_file.read_text(encoding='utf-8'), combo_file.name

    studio_catalog.material.cache_clear()
    studio_catalog._genres.cache_clear()
    studio_catalog._options.cache_clear()
    studio_catalog.combinations.cache_clear()
    stage_input.step_uses.cache_clear()

    combos = studio_catalog.combinations()
    combo_counts = Counter(c['status'] for c in combos)
    assert len(combos) == 4200
    assert combo_counts['design_ready'] == 4095
    assert combo_counts['blocked'] == 105
    for slot in studio_catalog.SLOTS:
        assert studio_catalog.options(slot), slot

    from nw.materials.step_organizer import load_rules
    steps = {step['step_id']: step for step in load_rules()['steps']}
    assert any('world' in row['profiles'] for row in steps['story_cards']['functional_files'])
    assert any('expression' in row['profiles'] for row in steps['draft_chapter']['functional_files'])

    # The current reference builder verifies the shipped classification snapshot.
    ws = ROOT / 'workspace'
    if (ws / 'materials' / 'catalog.db').is_file() and (ws / 'materials' / 'adjudication.db').is_file():
        import sqlite3
        from contextlib import closing

        assert reference_snapshot_matches(ws)
        archive = ws / 'materials' / 'adjudication.db'
        with closing(sqlite3.connect(archive.as_uri() + '?mode=ro', uri=True)) as db:
            rows = db.execute('SELECT state,profile FROM positions WHERE id=owner_id').fetchall()
        states = Counter(state for state, _ in rows)
        assert states['design_ready'] >= 15000, states
        assert states['blocked'] == 316, states
        blocked_profiles = {profile for state, profile in rows if state == 'blocked'}
        assert blocked_profiles == {'type_combination'}, f'Unexpected blocked profiles: {blocked_profiles}'

    ledger = ws / 'materials' / 'F2_统一问题台账.jsonl'
    if ledger.is_file():
        items = [json.loads(ln) for ln in ledger.read_text(encoding='utf-8').splitlines() if ln.strip()]
        assert sum(1 for x in items if x.get('status') == 'open') == 0
        assert sum(1 for x in items if x.get('status') == 'resolved') >= 2437
        assert (ws / 'materials' / 'F2_权威核定结项报告_batch38.md').is_file()












