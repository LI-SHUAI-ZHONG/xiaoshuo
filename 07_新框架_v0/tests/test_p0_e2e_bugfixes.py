"""Regression tests for the 6 empirically verified P0 backend defects from E2E book runs."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import sqlite3

import pytest

from nw.config import Config
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import StoryScope, build_story_context
from nw.genre_kb_bridge import detect_rare_obscure_chars
from nw.llm.base import GenResult
from nw.models import Run
from nw.novel_calls import JobCalls
from nw.novel_scene import _run_step5b_blind_subtraction_pass
from nw.novel_store import JobPaused, JobRequest, Journal, start_job
from nw.pre_review_gate import _extract_declared_realms, _paragraph_index_at, run_pre_review_gate
from nw.project_paths import resolve_library_db_path
from nw.store import Store, now
from nw.story_state import adopt_story
from nw.substep_pipeline import check_story_cards_consistency
from nw.task_models import Budget, InputManifest, canonical, content_sha256
from nw.tasks import freeze_manifest
from nw.workflow_v2 import _run_json_step, _validate_book_outline


def test_p0_1_multi_scene_chapter_loads_verified_excerpts_and_expression_craft(tmp_path: Path) -> None:
    """Multi-scene chapter_script chapters must still receive verified_excerpts & expression_craft."""
    from nw.cards import decide_card
    from story_fixture import baseline, seed_book
    from test_selection import add_card

    real_lib = Path(__file__).resolve().parents[1] / 'workspace' / 'library' / 'library.db'
    if not real_lib.is_file():
        pytest.skip('workspace/library/library.db not present')

    with Store(tmp_path / 'book_p01', create=True, test_mode=True) as store:
        [scene] = seed_book(store, 1)
        store.add_brief('旁系少年测脉前夜在旧器房觉醒残碑灵纹', '严守第三人称限知视角')
        cards = [
            ('char_1', 'character', {'name': '林尘', 'role': '主角', 'want': '突破凝气四层', 'visibility': 'public'}),
            ('char_2', 'character', {'name': '周铁山', 'role': '旧器房老匠', 'want': '暗中指点', 'visibility': 'public'}),
            ('sc1', 'scene', {
                'title': '旧器房残碑鸣',
                'goal': '起开残碑感应金铁灵纹',
                'pov': 'char_1',
                'characters': ['char_1', 'char_2'],
                'story_time': '1',
                'visibility': 'public',
                'chapter_script': [
                    {'scene_no': 1, 'scene_header': '旧器房', 'action_and_natural_turn': '林尘抡铁锤起开残碑，金铁灵纹抽干散灵石。'},
                    {'scene_no': 2, 'scene_header': '偏院', 'action_and_natural_turn': '周铁山敲酒葫芦点破矿脉根底被挖空，赠精铁料。'},
                ],
            }),
        ]
        approvals = []
        for cid, kind, body in cards:
            ref = add_card(store, cid, kind, body)
            dec = decide_card(store, ref, 'approved', 'ok')
            approvals.append({**asdict(ref), 'decision_id': dec.id})
        adopt_story(store, baseline(card_refs=approvals), {})
        scope = StoryScope('main', 0, 1, {'card_id': 'sc1', 'version': 1})
        conn = sqlite3.connect(f'file:{real_lib}?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            work = build_story_context(store, scene.id, scope, 120000, library_conn=conn)
        finally:
            conn.close()
    sources = {it['source'] for it in work.package['items']}
    assert 'verified-excerpts' in sources or any('verified' in s for s in sources)
    assert 'expression-craft' in sources or any('expression' in s for s in sources)

    # Also verify resolve_library_db_path locates sibling library/library.db cleanly
    ws_dir = tmp_path / 'ws_test'
    (ws_dir / 'library').mkdir(parents=True)
    lib_file = ws_dir / 'library' / 'library.db'
    lib_file.write_bytes(b'')
    assert resolve_library_db_path(ws_dir / 'novel-abc') == lib_file


def test_p0_2_realm_extraction_and_blank_line_paragraph_index() -> None:
    """Realm extractor must parse bare tier chains cleanly, avoid verb hallucinations, and count non-empty paragraphs."""
    world_text = (
        '修炼分凝气（九层）、开脉（九重）、筑基、金丹、元婴、化神六大境。'
        '每逢突破便要兑现脉境突破承诺，传说宗门曾有上古铸脉圣境传承。'
    )
    realms = _extract_declared_realms(world_text)
    assert {'凝气境', '开脉境', '筑基境', '金丹境', '元婴境', '化神境'} <= realms
    assert '现脉境' not in realms
    assert '脉圣境' not in realms

    prose = '第一段开场。\n\n第二段继续。\n\n第三段出现开脉境修士。'
    pos = prose.index('开脉境')
    assert _paragraph_index_at(prose, pos) == '第3段'

    rep_ok = run_pre_review_gate(None, 'ch1', prose, allowed_realms=realms)
    assert not any(i['code'] == 'PRE_UNDEFINED_REALM' for i in rep_ok['issues'])

    rep_bad = run_pre_review_gate(None, 'ch1', '第一段。\n\n第二段出现通脉境强者。', allowed_realms=realms)
    realm_issues = [i for i in rep_bad['issues'] if i['code'] == 'PRE_UNDEFINED_REALM']
    assert len(realm_issues) == 1
    assert realm_issues[0]['location'] == '第2段'


def test_p0_3_cross_step_character_name_consistency_and_common_names() -> None:
    """Everyday fantasy names pass, genuinely obscure names fail at 1B, and 2B never contradicts 1B locked names."""
    assert detect_rare_obscure_chars('林昊')['rare_chars'] == []
    assert detect_rare_obscure_chars('沈清漪')['rare_chars'] == []
    assert '鸷' in detect_rare_obscure_chars('林鸷')['rare_chars']

    # Step 1B catches genuinely obscure names BEFORE book_outline is committed
    with pytest.raises(ValueError, match='生僻/冷门字'):
        _validate_book_outline({
            'protagonist': {'name': '林鸷'},
            'protagonist_want': '破局',
            'conflict': '强敌压迫',
            'key_turns': '反制',
        })

    # Step 2B never rejects names already locked in book_outline (prevents 1B vs 2B name split)
    outline = {
        'protagonist': {'name': '林尘'},
        'core_cast': [{'name': '旧名鸷'}, {'name': '沈清漪'}],
        'conflict': '林尘与旧名鸷在演武场交锋',
    }
    chars = [
        {'id': 'c1', 'name': '林尘', 'role': '主角'},
        {'id': 'c2', 'name': '旧名鸷', 'role': '对手'},
        {'id': 'c3', 'name': '沈清漪', 'role': '盟友'},
    ]
    assert check_story_cards_consistency(outline, [], chars) == []

    # Newly coined obscure name NOT in book_outline IS still caught at 2B
    chars_new_bad = chars + [{'id': 'c4', 'name': '韩踯', 'role': '路人'}]
    errs = check_story_cards_consistency(outline, [], chars_new_bad)
    assert any('韩踯' in e for e in errs)


def test_p0_4_step5_pov_secret_leaks_stripped_and_pre_review_checks_locked_terms() -> None:
    """Blind-POV writer briefing must strip negated-secret blindspots and non-POV concealed ability_limits."""
    pkg = {
        'items': [
            {
                'source': 'scene:ch1',
                'text': json.dumps({
                    'title': '旧器房残碑鸣',
                    'pov': 'char_linchen',
                    'characters': ['char_linchen', 'char_zhoutieshan'],
                    'narrative_person': 'third_limited',
                    'forbidden_spoiler_terms': ['地髓炉心', '百炼峰落难执事'],
                    'chapter_script': [
                        {'scene_no': 1, 'scene_header': '旧器房', 'action_and_natural_turn': '林尘起开残碑，周铁山赠精铁料。'},
                    ],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_linchen',
                'text': json.dumps({
                    'kind': 'character',
                    'name': '林尘',
                    'role': '主角',
                    'knowledge_scope': '熟知林氏外房规矩与打铁杂务，尚不知林渊勾结赤砂帮偷引地脉及周叔真实出身',
                    'ability_limits': '凝气三层巅峰，催动残碑需消耗灵石',
                    'asymmetric_relations': [{
                        'target_id': 'char_zhoutieshan',
                        'target_name': '周铁山',
                        'surface_attitude': '恭敬称周叔',
                        'knows_about_target': '以为周叔只是落魄老铁匠，敬重其手艺，不知其乃玄霄宗百炼峰旧执事',
                    }],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_zhoutieshan',
                'text': json.dumps({
                    'kind': 'character',
                    'name': '周铁山',
                    'role': '旧器房老铁匠',
                    'ability_limits': '旧伤未愈，平日仅显露普通开脉境气力，不可轻易全力出手以免旧伤复发与暴露行藏',
                }, ensure_ascii=False),
            },
        ],
    }
    briefing = compile_writer_briefing(pkg)
    assert '熟知林氏外房规矩与打铁杂务' in briefing
    assert '尚不知林渊勾结' not in briefing
    assert '百炼峰旧执事' not in briefing
    assert '以为周叔只是落魄老铁匠' in briefing
    assert '暴露行藏' not in briefing
    assert '平日仅显露' not in briefing

    rep = run_pre_review_gate(
        None, 'ch1', '林尘擦净残碑上的煤灰。',
        forbidden_spoiler_terms=['地髓炉心', '吸灵邪阵'],
    )
    assert rep['pov_secret_terms_checked'] == 2
    assert rep['locked_spoiler_terms_checked'] == 2


def test_p0_5_step5b_provider_error_blocks_and_retries_cleanly(tmp_path: Path) -> None:
    """Step 5B provider error must mark FAILED and raise JobPaused instead of silently stamping DONE."""
    class _ErrThenOk:
        name = 'openai_compat'

        def __init__(self) -> None:
            self.calls = 0

        def generate(self, messages: list[dict], **params) -> GenResult:
            self.calls += 1
            if self.calls <= 2:
                return GenResult(text='', finish_reason='error', usage={}, request_id=f'e{self.calls}', raw={'error': 'timeout'})
            return GenResult(text='{"edits": []}', finish_reason='complete', usage={}, request_id='ok1', raw={})

    budget = Budget(max_calls=10, context_char_limit=120000, output_limit=4096, max_revisions=2)
    with Store(tmp_path / 'proj_p05', test_mode=True, create=True) as store:
        store.init_project('P05测试')
        store.add_brief('测试错误不吞错', '无')
        adopt_story(store, {
            'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': [],
        }, {})
        ch = store.add_chapter(1, '第一章')
        sc = store.add_scene(ch.id, 1, '{"title": "测"}')
        pkg = {'items': [{'source': 'card:c1', 'text': json.dumps({'name': '林尘'}, ensure_ascii=False)}]}
        manifest = InputManifest(
            id='m_p05', purpose='write',
            settings={'provider': 'openai_compat', 'model': 'm', 'params': {},
                      'prompt_version': 'story-write-v1', 'base_url': None, 'timeout': 30, 'stream': False},
            context_sha256=content_sha256(pkg), branch_id='main', state_revision=0,
            story_order=1, disclosure_order=(1, 1, 0),
        )
        freeze_manifest(store, manifest, pkg)
        store.add_run(Run('r_p05', sc.id, 'write', 'openai_compat', 'm', '{}',
                          canonical({'manifest_id': 'm_p05'}), canonical(pkg), '', 'error', '{}', now(), ''))
        _, draft0 = store.finish_run('r_p05', GenResult(
            text='林尘推开旧器房木门，炉火正旺。', finish_reason='complete', usage={}, request_id='r0', raw={},
        ))
        frozen = {'manifest': asdict(manifest), 'package': pkg, 'messages': [], 'genre_ids': ['GENRE_XUANHUAN']}
        cfg = Config(provider='openai_compat', base_url=None, model='m', api_key_env='',
                     timeout=30, params={}, workspace='workspace', context_window_tokens=128000)
        job = start_job(store, JobRequest('design', design_scope='book', budget=budget))
        j = Journal(store, job.id)
        prov = _ErrThenOk()

        # First run: provider error -> FAILED + JobPaused (NOT silently DONE!)
        calls1 = JobCalls(j, prov, cfg, retry_failed=False)
        with pytest.raises(JobPaused) as exc_info:
            _run_step5b_blind_subtraction_pass(calls1, f'scene:{sc.id}:step5b-subtract', sc.id, frozen, draft0, lambda: None)
        assert 'provider_error' in str(exc_info.value)
        assert j.latest(f'scene:{sc.id}:step5b-subtract')['status'] == 'FAILED'

        # Retry with retry_failed=True succeeds cleanly on attempt 2
        calls2 = JobCalls(j, prov, cfg, retry_failed=True)
        out_draft = _run_step5b_blind_subtraction_pass(calls2, f'scene:{sc.id}:step5b-subtract', sc.id, frozen, draft0, lambda: None)
        assert out_draft.id == draft0.id
        assert j.latest(f'scene:{sc.id}:step5b-subtract')['status'] == 'DONE'
        assert prov.calls == 3


def test_p0_6_jsonfix_done_not_reexecuted_on_subsequent_retry(tmp_path: Path) -> None:
    """Once step:jsonfix is DONE, later resume with retry_failed=True must NOT re-run the failed base step."""
    class _FailFirstFixSecond:
        name = 'openai_compat'

        def __init__(self) -> None:
            self.calls = 0

        def generate(self, messages: list[dict], **params) -> GenResult:
            self.calls += 1
            if self.calls == 1:
                return GenResult(text='{"bad": true}', finish_reason='complete', usage={}, request_id='c1', raw={})
            return GenResult(text='{"ok": 1}', finish_reason='complete', usage={}, request_id='c2', raw={})

    def _validate(data: dict) -> None:
        if data.get('ok') != 1:
            raise ValueError('missing ok=1')

    budget = Budget(max_calls=10, context_char_limit=120000, output_limit=4096, max_revisions=2)
    with Store(tmp_path / 'proj_p06', test_mode=True, create=True) as store:
        store.init_project('P06测试')
        store.add_brief('测试jsonfix续跑不重跑', '无')
        adopt_story(store, {
            'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': [],
        }, {})
        cfg = Config(provider='openai_compat', base_url=None, model='m', api_key_env='',
                     timeout=30, params={}, workspace='workspace', context_window_tokens=128000)
        job = start_job(store, JobRequest('design', design_scope='book', budget=budget))
        j = Journal(store, job.id)
        prov = _FailFirstFixSecond()

        # First call: base fails validation -> jsonfix succeeds (2 provider calls total)
        calls1 = JobCalls(j, prov, cfg, retry_failed=True)
        res1 = _run_json_step(calls1, 'sixstep:test_step', '返回 JSON', {'x': 1}, _validate, 'test-v1', step_id='story_cards', max_kb_lookups=0)
        assert res1 == {'ok': 1}
        assert prov.calls == 2
        assert j.latest('sixstep:test_step')['status'] == 'FAILED'
        assert j.latest('sixstep:test_step:jsonfix')['status'] == 'DONE'

        # Second call (simulating downstream failure + resume with retry_failed=True): 0 new provider calls!
        calls2 = JobCalls(j, prov, cfg, retry_failed=True)
        res2 = _run_json_step(calls2, 'sixstep:test_step', '返回 JSON', {'x': 1}, _validate, 'test-v1', step_id='story_cards', max_kb_lookups=0)
        assert res2 == {'ok': 1}
        assert prov.calls == 2
