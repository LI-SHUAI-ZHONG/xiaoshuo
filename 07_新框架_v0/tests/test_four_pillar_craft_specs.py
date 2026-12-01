"""End-to-end tests for the 4-Pillar Executable Craft Spec Pack:
  - World Rule-Engine Spec (`world_specs.py`, 7 bases)
  - Cast & Character Dynamics Spec (`cast_specs.py`, 7 bases)
  - Plot Engine, 5-Tier Length-Linked Pacing & Hook Spec (`plot_pacing_specs.py`, 8 bases)
  - Unified Facade & `craft_fingerprints` DB registry (`craft_specs_base.py`, `craft_specs.py`)
  - Track 1-4 automatic fingerprint collection in `corpus_direct.py` (0 extra LLM calls + cross-genre firewall)
  - Strict Step-Scoped Injection Matrix (00/03/04/05/06/07/08/09/15 lightweight 2-line beat / 16 same-source review)
  - HTTP API (`/api/novels/<id>/craft-specs`, `/api/kb/craft-fingerprints`, length-tier auto-sync).
"""
from __future__ import annotations

from dataclasses import asdict
import json
import threading
from urllib.request import Request, urlopen

from nw.cards import decide_card
from nw.cast_specs import CAST_BASES, CAST_MECHANISM_EXECUTION_HINTS, recommend_cast_bases
from nw.config import Config
from nw.context.story import StoryScope, build_story_context
from nw.craft_specs import (
    build_direction_specs_summary,
    build_review_craft_guards,
    build_stage_craft_spec_packet,
    compile_craft_spec,
    load_all_craft_specs,
    save_craft_spec,
)
from nw.length_settings import WORD_TIERS
from nw.llm.base import GenResult
from nw.plot_pacing_specs import (
    PLOT_BASES,
    PLOT_MECHANISM_EXECUTION_HINTS,
    STRUCTURE_EXECUTION_HINTS,
    compute_scale_profile,
    recommend_plot_bases,
)
from nw.scene_messages import draft_messages
from nw.story_state import adopt_story
from nw.studio import catalog
from nw.studio.api import StudioService
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.studio.production_inputs import freeze_wizard, governance
from nw.studio.server import create_studio_server
from nw.studio.wizard_setup import setup_profile_for_types
from nw.world_specs import WORLD_BASES, WORLD_MECHANISM_EXECUTION_HINTS, recommend_world_bases
from story_fixture import baseline, draft_for
from test_selection import add_card


def test_all_35_genres_recommend_complete_world_cast_and_plot_bases():
    all_main = [g['id'] for g in catalog.genres()]
    assert len(all_main) == 35
    for gid in all_main:
        w_ranked = recommend_world_bases([gid])
        c_ranked = recommend_cast_bases([gid])
        p_ranked = recommend_plot_bases([gid])
        assert len(w_ranked) == len(WORLD_BASES) == 7
        assert len(c_ranked) == len(CAST_BASES) == 7
        assert len(p_ranked) == len(PLOT_BASES) == 8
        for top in (w_ranked[0], c_ranked[0], p_ranked[0]):
            assert len(top['dimensions']) == 6 and all(top['dimensions'].values())
            assert len(top['anti_drift_redlines']) >= 3
            assert len(top['micro_contrasts']) == 3
            for mc in top['micro_contrasts']:
                assert mc['bad_ai'] and mc['target_craft'] and mc['why']
                assert mc['bad_ai'] != mc['target_craft']

    # Verify all 5 length tiers + auto compile distinct executable pacing scales
    labels = set()
    for tw in (*WORD_TIERS, None):
        for speed in ('fast_punchy', 'steady_wave', 'layered_build'):
            sc = compute_scale_profile(tw, pacing_speed=speed)
            assert sc['tier_label'] and sc['recommended_volumes'] and sc['chapter_weight_ratio']
            assert len(sc['small_climax_every_chapters']) == 2
            labels.add(sc['tier_label'])
    assert len(labels) == 6

    # Verify legacy structure & mechanism translation hints cover catalog items cleanly
    assert len(STRUCTURE_EXECUTION_HINTS) == 15
    assert len(PLOT_MECHANISM_EXECUTION_HINTS) == 23
    assert len(WORLD_MECHANISM_EXECUTION_HINTS) == 14
    assert len(CAST_MECHANISM_EXECUTION_HINTS) == 5


def test_targeted_decomp_all_4_tracks_auto_collect_isolated_craft_fingerprints(tmp_path):
    lib = LibraryService(tmp_path)
    ch1 = '山门青石阶在暴雨里发滑，外门杂役陆清河攥紧旧账册，灵气反噬灼痛经脉，却盯着执事沉声问：“这三百灵石的亏空，执事打算拿谁填？”'
    ch2 = '三日后执事设局借宗门戒律压人，陆清河亮出药童与牙人私下换丹的残契，反逼对方退步，却在赏赐令牌背面发现失踪师父的旧印。'
    full_text = f'书籍信息\n书名：太虚账录\n【简介】测试。\n\n第1章 暴雨旧账\n{ch1 * 3}\n\n第2章 残契反制\n{ch2 * 3}\n'
    book = lib.import_book({'title': '太虚账录', 'filename': 'taixu_zhang.txt', 'text': full_text})
    lib.review_book(book['id'], {'action': 'confirm', 'types': ['GENRE_XIANXIA'], 'grade': 'A'})

    call_count = {'n': 0}

    class MockFourTrackProvider:
        name = 'mock_real'

        def generate(self, messages, *, model='', params=None, **kwargs):
            call_count['n'] += 1
            user = json.loads(messages[-1]['content'])
            if 'source_text' in user:
                q = ch1[:55] if user['chapter_index'] == 1 else ch2[:55]
                return GenResult(
                    text=json.dumps({
                        'chapter_summary': f"第{user['chapter_index']}章推进",
                        'key_characters': [{'name': '陆清河', 'role': '主角', 'quote': q[:20]}],
                        'observations': [
                            {
                                'track': 'genre_world_rules',
                                'title': '灵气反噬与宗门账目双约束',
                                'what_happened': '超阶动用真气灼痛经脉且受戒律约束',
                                'function_effect': '逼主角靠规矩与账目破局而非无脑对轰',
                                'reusable_pattern': '把修行代价与宗门资源分配制度绑死在同场冲突里。',
                                'boundary': '适用于仙侠/玄幻阶层压迫题材，不适用于现代都市。',
                                'quotes': [q],
                            },
                            {
                                'track': 'character_conflict',
                                'title': '理性利害反派与配角独立暗线',
                                'what_happened': '执事为遮亏空施压，药童与牙人私下交易留下裂缝',
                                'function_effect': '反派不降智，配角暗线给主角提供借势支点',
                                'reusable_pattern': '为反派设计真实账目软肋，并安排两条不经主角的配角利益线。',
                                'boundary': '适用于宗门/权谋/悬疑，不适用于无厘头搞笑。',
                                'quotes': [q],
                            },
                            {
                                'track': 'opening_plot_hooks',
                                'title': '当场反制加赏赐物带新悬念',
                                'what_happened': '赢下退步后令牌背面现师父旧印',
                                'function_effect': '胜利成果落地同时自然长出下一章追读钩子',
                                'reusable_pattern': '先兑现眼前收益，再让战利品本身携带更深一层人物线索。',
                                'boundary': '适用于连载长篇，严禁硬截半句话断章。',
                                'quotes': [q],
                            },
                            {
                                'track': 'scene_prose_craft',
                                'title': '冷雨实景起手与利害反问收束',
                                'what_happened': '借石阶发滑与旧账册起手，短问句压场',
                                'function_effect': '克制古风下自带锋芒',
                                'reusable_pattern': '用冷硬物件和具体筹码问句替代抽象气氛旁白。',
                                'boundary': '适用于仙侠古风对峙，不适用于现代轻喜剧。',
                                'quotes': [q],
                            },
                        ],
                        'world_signals': {
                            'card_function': 'rule_limit',
                            'premise_law': '强催真气必灼经脉且留痕',
                            'scarcity_cost': '丹药与灵石受内堂额度垄断',
                            'institution_gate': '宗门戒律可借题压人也可反制',
                            'exposition_policy': '借亏空对峙自然带出规矩',
                            'quote': q,
                        },
                        'cast_signals': {
                            'card_function': 'antagonist_logic',
                            'protagonist_drive': '底层杂役借旧账求生破局',
                            'antagonist_logic': '执事护私账讲体面不亲自留把柄',
                            'relation_asymmetry': '强弱权力差下握有对方致命账目',
                            'supporting_roster': '药童与牙人私下换丹独立互动',
                            'quote': q,
                        },
                        'plot_signals': {
                            'plan_function': 'hook_aftermath',
                            'drive_loop': '栽赃压迫→查裂缝反制→新线索抬头',
                            'hook_contract': '赏赐物内侧旧印自然抛新钩',
                            'pacing_cadence': '首章压迫次章破局节奏紧凑',
                            'aftermath_carry': '退步成果真实改变地位并引出高阶对手',
                            'quote': q,
                        },
                        'voice_signals': {
                            'scene_function': 'confrontation',
                            'register': '半文半白凝练骨力',
                            'cadence': '静景舒缓问句骤收',
                            'dialogue_texture': '礼数下直指利害筹码',
                            'psychic_distance': '贴身克制不直喊情绪词',
                            'quote': q,
                        },
                    }, ensure_ascii=False),
                    finish_reason='complete', usage={}, request_id='m-ext', raw={},
                )
            return GenResult(
                text=json.dumps({
                    'book_overview': {
                        'central_question': '底层杂役如何在宗门亏空局中借势破局',
                        'mainline': '旧账反制逐步撬开内门秘案',
                        'character_arcs': '隐忍求生到主动控局',
                        'information_payoffs': '战利品自然引出下层线索',
                        'structure': '压迫起势与借势翻盘交替',
                    },
                    'methods': [{
                        'track': 'opening_plot_hooks',
                        'task': 'hook',
                        'title': '战利品带新线索章尾留钩法',
                        'obs_ids': ['O003'],
                        'applicability': ['长篇连载阶段破局收尾'],
                        'non_applicability': ['不适用于全书终章'],
                        'operation': '先完整兑现主角当场赢下的实利，再在战利品或赏赐细节中露出指向下一局的具体异常物证。',
                        'output_desc': 'reader_plan 标注收益兑现与新异常钩子',
                        'acceptance_check': '正文完整交付胜利成果并留下可追问具体异常',
                        'evidence_required': '正文引文同时体现成果落地与异常细节',
                    }],
                    'world_fingerprint': {
                        'title': '修行代价与宗门税账双锁指纹',
                        'base_id': 'WORLD_TRANSCENDENT_COST',
                        'target_functions': ['rule_limit', 'resource_cost'],
                        'dimensions': {'premise_law': '超阶施法留经脉反噬', 'scarcity_cost': '丹药额度受阶层垄断'},
                        'techniques': ['将能力物理反噬与宗门制度追责叠加在同一场抉择中'],
                        'drift_guards': ['严禁低阶越阶出手零代价且不被执法机构察觉'],
                    },
                    'cast_fingerprint': {
                        'title': '体面利害反派与独立暗线指纹',
                        'base_id': 'CAST_LONE_BREAKER',
                        'target_functions': ['antagonist_logic', 'supporting_relation'],
                        'dimensions': {'antagonist_logic': '反派靠制度体面压人绝不降智吼叫'},
                        'techniques': ['在反派阵营外围埋设不经主角的配角利益裂缝供借势'],
                        'drift_guards': ['严禁反派明知有账目把柄还主动自爆'],
                    },
                    'plot_pacing_fingerprint': {
                        'title': '实利落地接战利品异常钩指纹',
                        'base_id': 'PLOT_PRESSURE_BREAKTHROUGH',
                        'target_functions': ['golden_three', 'hook_aftermath'],
                        'dimensions': {'hook_contract': '兑现回报后借战利品细节抛新钩'},
                        'techniques': ['赢下筹码必改变下一章地位，并用赏赐物细节牵出高阶对手'],
                        'drift_guards': ['严禁刚赢成果下一段立刻被抢回清零'],
                    },
                    'voice_fingerprint': {
                        'title': '暴雨山门冷硬机锋语感指纹',
                        'base_voice_id': 'VOICE_CLASSICAL_EDGE',
                        'scene_functions': ['confrontation'],
                        'dimensions': {'register': '半文半白凝练骨力'},
                        'techniques': ['实景冷物起手加具体筹码短句反问'],
                        'drift_guards': ['严禁古风对峙塞现代网梗'],
                    },
                }, ensure_ascii=False),
                finish_reason='complete', usage={}, request_id='m-syn', raw={},
            )

    cfg = Config('openai_compat', 'http://localhost', 'mock-model', '', 300.0, {}, tmp_path, True, {})
    lib._corpus_runtime = lambda: (cfg, MockFourTrackProvider())
    job = lib.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {
            'extent': 'complete', 'note': '四轨测试', 'sample_mode': 'key_chapters',
            'sample_count': 2, 'auto_approve': True, 'max_calls': 10, 'max_input_chars': 32000,
        },
    })
    worker = lib._tasks.get(job['id'])
    if worker:
        worker.join(timeout=15)

    done = lib.get_corpus_job(book['id'], job['id'])
    assert done['status'] == 'completed', done.get('error')
    # Zero extra LLM calls: 2 chapters + 1 synthesis = 3 calls total!
    assert call_count['n'] == 3
    pub_fps = done['progress'].get('published_craft_fingerprints') or {}
    assert set(pub_fps.keys()) == {'world', 'cast', 'plot_pacing', 'voice'}
    for dom, info in pub_fps.items():
        assert 'GENRE_XIANXIA' in info['type_tags']
        assert 'GENRE_DUSHI' in info['excluded_types']

    # Setup profile exposes ALL 4 fingerprints + 100万字 pacing scale for GENRE_XIANXIA, blocks ALL 4 for GENRE_DUSHI!
    prof_xx = setup_profile_for_types(['GENRE_XIANXIA'], library=lib, target_words=1_000_000)
    assert prof_xx['craft_specs_setup']['plot_pacing']['scale_profile']['tier_label'] == '100 万字标准长篇档'
    for dom in ('world', 'cast', 'plot_pacing', 'voice'):
        assert len(prof_xx['craft_specs_setup'][dom]['available_fingerprints']) == 1

    prof_ds = setup_profile_for_types(['GENRE_DUSHI'], library=lib, target_words=300_000)
    assert prof_ds['craft_specs_setup']['plot_pacing']['scale_profile']['tier_label'] == '30 万字紧凑档'
    for dom in ('world', 'cast', 'plot_pacing', 'voice'):
        assert prof_ds['craft_specs_setup'][dom]['available_fingerprints'] == []

    # AI Auto freeze_wizard compiles all 4 specs with matching fingerprints!
    wiz = freeze_wizard({
        'design_mode': 'auto',
        'genre_ids': ['GENRE_XIANXIA'],
        'length_mode': 'tiered',
        'target_words': 1_000_000,
        'creative_workflow': True,
        'planning_hierarchy': True,
    }, lib)
    assert set(wiz['craft_specs'].keys()) == {'world', 'cast', 'plot_pacing', 'voice'}
    assert wiz['craft_specs']['plot_pacing']['scale_profile']['tier_label'] == '100 万字标准长篇档'
    for dom in ('world', 'cast', 'plot_pacing', 'voice'):
        assert pub_fps[dom]['id'] in wiz['craft_specs'][dom]['fingerprint_ids']


def test_current_design_prose_and_review_receive_scoped_craft_references(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    outline, setting, volume, chapter = [user_json(call) for call in model.calls[1:5]]
    summary = outline['craft_specs_summary']
    assert len(summary) <= 300 and all(label in summary for label in ('世界：', '人物：', '剧情节奏：'))
    assert len(outline['craft_plot_pacing_spec']['prompt_block']) <= 1100
    assert '50 万字中长篇档' in outline['craft_plot_pacing_spec']['prompt_block']
    assert len(volume['craft_plot_pacing_spec']['prompt_block']) <= 1100
    assert len(setting['craft_world_spec']['prompt_block']) <= 900
    assert len(setting['craft_cast_spec']['prompt_block']) <= 900
    assert len(setting['craft_relations_spec']['prompt_block']) <= 400
    assert len(chapter['craft_pacing_spec']['prompt_block']) <= 340

    items = work_items(user_json(model.calls[5]))
    assert {'voice-spec', 'scene-beat', 'card:ferry', 'card:ren'} <= set(items)
    assert not {'world-spec', 'cast-spec'} & items.keys()
    beat = json.loads(items['scene-beat'])
    assert len(beat['beat_hint']) <= 150
    review = model.calls[6][0]['content']
    for focus in ('剧情节奏防漂移', '世界规则防漂移', '人物行为防漂移'):
        assert focus in review


def test_http_craft_specs_endpoints_and_length_tier_auto_sync(tmp_path):
    workspace = tmp_path / 'ws'
    cfg_path = tmp_path / 'studio.config.toml'
    cfg_path.write_text('[model]\nprovider="ollama"\nbase_url="http://127.0.0.1:11434"\nmodel="mock"\ntimeout=60\n', encoding='utf-8')
    service = StudioService(workspace, config_path=cfg_path)
    server = create_studio_server(service, host='127.0.0.1', port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def call(method: str, path: str, body: dict | None = None):
        data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
        headers = {'Content-Type': 'application/json'} if data is not None else {}
        req = Request(f'http://127.0.0.1:{port}{path}', data=data, headers=headers, method=method)
        with urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode('utf-8'))

    try:
        # 1. Wizard setup profile with target_words=300000 recommends GENRE_XUANYI 4 pillars + 30万字 scale!
        st, prof = call('GET', '/api/wizard/setup-profile?types=GENRE_XUANYI&target_words=300000')
        assert st == 200
        cs = prof['craft_specs_setup']
        assert cs['world']['recommended_base_id'] == 'WORLD_REALISTIC_INSTITUTION'
        assert cs['cast']['recommended_base_id'] == 'CAST_MYSTERY_SUSPECTS'
        assert cs['plot_pacing']['recommended_base_id'] == 'PLOT_CLUE_REVELATION'
        assert cs['voice']['recommended_base_id'] == 'VOICE_HARD_REALISM'
        assert cs['plot_pacing']['scale_profile']['tier_label'] == '30 万字紧凑档'

        # 2. KB craft fingerprints endpoint
        st, kb = call('GET', '/api/kb/craft-fingerprints?domain=plot_pacing&types=GENRE_XUANYI')
        assert st == 200
        assert kb['domain'] == 'plot_pacing'
        assert len(kb['setup']['plot_pacing']['bases']) == 8

        # 3. Seed a novel & test GET/POST craft-specs + length-tier auto-recompilation
        prod = server.production
        ident = 'http-four-pillar-novel'
        proj_dir = 'novel-4p'
        prod.db.add(ident, proj_dir, '旧案迷雾', {
            'title': '旧案迷雾', 'genre_ids': ['GENRE_XUANYI'],
            'length_mode': 'tiered', 'target_words': 300_000,
        })
        with prod.open_store({'project_dir': proj_dir}, create=True) as store:
            project = store.init_project('旧案迷雾')
            prod.db.update(ident, project_id=project.id)
            store.add_brief('旧案迷雾', '单POV')

        st, saved = call('POST', f'/api/novels/{ident}/craft-specs/plot_pacing', {
            'enabled': True,
            'base_id': 'PLOT_CLUE_REVELATION',
            'knobs': {'pacing_speed': 'fast_punchy', 'hook_style': 'reveal_twist', 'payoff_ratio': 'deep_foreshadow', 'plot_bans': ['no_fake_cliffhanger']},
            'custom_notes': '每三章必有新物证对撞。',
        })
        assert st == 200
        assert saved['specs']['plot_pacing']['scale_profile']['tier_label'] == '30 万字紧凑档'
        assert saved['specs']['plot_pacing']['custom_notes'] == '每三章必有新物证对撞。'

        st, saved_w = call('POST', f'/api/novels/{ident}/craft-specs/world', {
            'enabled': True, 'base_id': 'WORLD_REALISTIC_INSTITUTION',
        })
        assert st == 200 and saved_w['specs']['world']['enabled'] is True

        st, saved_c = call('POST', f'/api/novels/{ident}/craft-specs/cast', {
            'enabled': True, 'base_id': 'CAST_MYSTERY_SUSPECTS',
        })
        assert st == 200 and saved_c['specs']['cast']['enabled'] is True

        # Change target_words from 300k -> 2,000,000 via /length and verify plot_pacing_spec auto-syncs!
        st, _ = call('POST', f'/api/novels/{ident}/length', {'length_mode': 'tiered', 'target_words': 2_000_000})
        assert st == 200
        st, after = call('GET', f'/api/novels/{ident}/craft-specs')
        assert st == 200
        assert after['specs']['plot_pacing']['scale_profile']['tier_label'] == '200 万字超长篇档'

        # Quality view reports all 4 pillars cleanly
        st, q = call('GET', f'/api/novels/{ident}/quality')
        assert st == 200
        assert q['craft_specs']['world']['enabled'] is True
        assert q['craft_specs']['cast']['enabled'] is True
        assert q['craft_specs']['plot_pacing']['tier_label'] == '200 万字超长篇档'
    finally:
        server.shutdown()
        server.server_close()


def test_all_35_main_genres_explicitly_covered_and_firewalled_across_4_pillars():
    from nw.craft_specs_base import excluded_types_for_genres
    from nw.voice_specs import VOICE_BASES, recommend_voice_bases

    all_main = {g['id'] for g in catalog.genres()}
    assert len(all_main) == 35
    for name, bases in (
        ('world', WORLD_BASES),
        ('cast', CAST_BASES),
        ('plot_pacing', PLOT_BASES),
        ('voice', VOICE_BASES),
    ):
        covered = {gid for b in bases for gid in b.get('recommended_genres', ())}
        missing = sorted(all_main - covered)
        assert not missing, f'{name} missing main genres: {missing}'

    # Spot-check newly covered main genres pick exact genre-fit bases rather than generic fallbacks
    assert recommend_world_bases(['GENRE_GONGTING'])[0]['id'] == 'WORLD_GEOPOLITICAL_POWER'
    assert recommend_cast_bases(['GENRE_GONGTING'])[0]['id'] == 'CAST_POWER_ENSEMBLE'
    assert recommend_plot_bases(['GENRE_GONGTING'])[0]['id'] == 'PLOT_FACTION_CHESS'
    assert recommend_voice_bases(['GENRE_GONGTING'])[0]['id'] == 'VOICE_STRATEGIC_GROUP'

    assert recommend_world_bases(['GENRE_SHEHUI'])[0]['id'] == 'WORLD_REALISTIC_INSTITUTION'
    assert recommend_cast_bases(['GENRE_SHEHUI'])[0]['id'] == 'CAST_MYSTERY_SUSPECTS'
    assert recommend_plot_bases(['GENRE_SHEHUI'])[0]['id'] == 'PLOT_CLUE_REVELATION'
    assert recommend_voice_bases(['GENRE_SHEHUI'])[0]['id'] == 'VOICE_HARD_REALISM'

    assert recommend_cast_bases(['GENRE_XIANDAI_YANQING'])[0]['id'] == 'CAST_DUAL_TENSION'
    assert recommend_plot_bases(['GENRE_GUDAI_YANQING'])[0]['id'] == 'PLOT_EMOTION_ESCALATION'

    # Cross-genre firewall isolates ancient palace vs modern urban/romance
    assert 'GENRE_XIANDAI_YANQING' in excluded_types_for_genres(['GENRE_GONGTING'])
    assert 'GENRE_XIANXIA' in excluded_types_for_genres(['GENRE_SHEHUI'])


def test_step4_world_gate_minimal_create_dynamic_sync_and_type_kb_counterexamples(tmp_path):
    from nw.craft_specs_base import save_craft_fingerprint
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    # 1. Step 4 receives BOTH craft_pacing_spec (<=340) AND craft_world_gate_spec (<=260)
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path / 'step4', model)
    book.start(genre_ids=['GENRE_GONGTING'], length_mode='tiered', target_words=500000)
    chapter_payload = user_json(model.calls[4])
    assert len(chapter_payload['craft_pacing_spec']['prompt_block']) <= 340
    assert 'craft_world_gate_spec' in chapter_payload
    assert len(chapter_payload['craft_world_gate_spec']['prompt_block']) <= 260
    assert '地缘势力与制度博弈底座' in chapter_payload['craft_world_gate_spec']['prompt_block']

    # 2. Minimal 6-step create compiles all 4 pillars; later decomposed fingerprints can be synced live
    #    via HTTP POST /api/novels/<id>/craft-specs/sync-corpus; and type_kb distills do_not_copy into counterexamples.
    ws = tmp_path / 'ws_sync'
    cfg_path = tmp_path / 'studio.config.toml'
    cfg_path.write_text('[model]\nprovider="ollama"\nbase_url="http://127.0.0.1:11434"\nmodel="mock"\ntimeout=60\n', encoding='utf-8')
    service = StudioService(ws, config_path=cfg_path)
    server = create_studio_server(service, host='127.0.0.1', port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    prod = server.production
    lib = prod.library

    def call(method: str, path: str, body: dict | None = None):
        data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
        headers = {'Content-Type': 'application/json'} if data is not None else {}
        req = Request(f'http://127.0.0.1:{port}{path}', data=data, headers=headers, method=method)
        with urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode('utf-8'))

    try:
        created = prod.create({
            'title': '宫墙暗算',
            'idea': '庶女入宫凭借账册破局',
            'genre_ids': ['GENRE_GONGTING'],
        })
        nid = created['novel']['id']
        st, initial = call('GET', f'/api/novels/{nid}/craft-specs')
        assert st == 200
        assert set(initial['specs'].keys()) == {'world', 'cast', 'plot_pacing', 'voice'}
        assert all(initial['specs'][d]['enabled'] is True for d in ('world', 'cast', 'plot_pacing', 'voice'))
        assert initial['specs']['world']['base_id'] == 'WORLD_GEOPOLITICAL_POWER'
        assert initial['corpus_sync_status']['newly_available'] == 0

        # Author adds custom note before decomposing a reference book
        st, _ = call('POST', f'/api/novels/{nid}/craft-specs/world', {
            'enabled': True,
            'base_id': 'WORLD_GEOPOLITICAL_POWER',
            'custom_notes': '内务府开销必须按季对账。',
        })
        assert st == 200

        # Now decompose / add approved fingerprints for GENRE_GONGTING AFTER novel creation
        ref_book = lib.import_book({'title': '宫闱旧账', 'filename': 'gongwei.txt', 'text': '第1章 宫门\n宫灯未灭，账册已封。\n'})
        lib.review_book(ref_book['id'], {'action': 'confirm', 'types': ['GENRE_GONGTING'], 'grade': 'A'})
        with lib.connect() as conn:
            for dom, bid in (
                ('world', 'WORLD_GEOPOLITICAL_POWER'),
                ('cast', 'CAST_POWER_ENSEMBLE'),
                ('plot_pacing', 'PLOT_FACTION_CHESS'),
                ('voice', 'VOICE_STRATEGIC_GROUP'),
            ):
                save_craft_fingerprint(
                    conn,
                    domain=dom,
                    book_id=ref_book['id'],
                    structure_version=1,
                    title=f'{dom}-宫廷账本指纹',
                    base_id=bid,
                    type_tags=['GENRE_GONGTING'],
                    target_functions=['rule_limit'],
                    body={
                        'techniques': [f'{dom}借礼制与账本形成双层压迫'],
                        'drift_guards': [f'{dom}严禁无视后宫位份礼制硬怼'],
                        'do_not_copy': ['不可照搬原作“翠微宫玉牒案”专名桥段'],
                    },
                )

        st, before_sync = call('GET', f'/api/novels/{nid}/craft-specs')
        assert st == 200 and before_sync['corpus_sync_status']['newly_available'] == 4

        st, synced = call('POST', f'/api/novels/{nid}/craft-specs/sync-corpus', {})
        assert st == 200
        assert synced['added_fingerprints'] == 4
        assert set(synced['synced_domains']) == {'world', 'cast', 'plot_pacing', 'voice'}
        assert synced['specs']['world']['custom_notes'] == '内务府开销必须按季对账。'
        assert all(len(synced['specs'][d]['fingerprint_ids']) == 1 for d in ('world', 'cast', 'plot_pacing', 'voice'))
        assert synced['corpus_sync_status']['newly_available'] == 0

        # Type KB binding distills do_not_copy into counterexamples (via HTTP & library)
        bound = lib.type_corpus_bindings('GENRE_GONGTING')
        assert any('翠微宫玉牒案' in item for item in bound['distilled']['counterexamples'])
        st, _ = call('POST', '/api/kb/types/GENRE_GONGTING/sync-corpus', {})
        assert st == 200
        st, tk = call('GET', '/api/kb/types/GENRE_GONGTING')
        assert st == 200
        assert any('翠微宫玉牒案' in item for item in tk['counterexamples'])
    finally:
        server.shutdown()
        server.server_close()

