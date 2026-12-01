"""Tests for Dual-Engine Super Decomposition: 4D Technique Cards, Coverage Audit, and Reverse Replication Probe."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from nw.llm.base import GenResult
from nw.production_methods.sources import step_deconstruct_references
from nw.studio.library import LibraryService
from nw.verified_excerpts import extract_and_verify_corpus_excerpt, save_verified_excerpt


class FakeReverseProvider:
    name = 'fake'

    def __init__(self, replies: list[dict | str]) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []

    def generate(self, messages: list[dict[str, str]], **_params: Any) -> GenResult:
        self.calls.append(messages)
        assert self.replies, f'Unexpected LLM call #{len(self.calls)}'
        item = self.replies.pop(0)
        text = json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else item
        return GenResult(text, 'complete', {'total_tokens': 120}, f'rvp-test-{len(self.calls)}', {})


BENCHMARK_EXCERPT = (
    '雨丝斜着打在账房的木窗棂上，案头那盏油灯的火苗晃了晃，把柜台后那张笑眯眯的脸拉出一道窄影。'
    '陈野没急着坐，先扫了眼半掩的后门和柜角那口上了铜锁的木箱，才把湿透的旧账簿往桌上一拍。\n'
    '“三百两亏空，王掌柜打算拿哪笔进项平？”\n'
    '王掌柜端茶的手在杯沿停了半拍，面上依旧客气：“年轻人火气别这么旺，账目来回周转，哪有当日结清的道理？”\n'
    '陈野心底冷笑一声——果然还是拿老一套拖字诀搪塞，换成半年前刚进门的他或许就被唬住了，可如今这页签字就在眼前。'
    '他指腹压住泛黄的页脚，把账册往前推了半寸：“不急，东家午后就到码头，这页画押我留着当面请教。”\n'
    '瓷盏啪地磕在托盘上，溅出几滴冷茶。王掌柜脸上的笑意头一回僵住，袖口悄悄往里收紧。'
)


def test_coverage_audit_reclassify_and_4d_step_retrieval(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws')
    # Seed a staging book with a verified excerpt & an emotion module
    snippet = (
        '青石阶在暴雨里发滑，外门杂役攥紧浸透雨水的旧账册，抬头盯着堂上执事慢慢开口：'
        '“这三百灵石的亏空，执事打算拿谁填？今日若不把账目核清，外门三十号弟子的月例都得断档。”'
        '执事端着茶盏的手顿了顿，面上仍旧挂着和气笑意，却已把袖口往里收了半寸。'
    )
    ref_text = f'第一章 暴雨山门\n{snippet}\n'
    book = lib.import_book({'title': '仙门旧账', 'filename': 'xianmen.txt', 'text': ref_text})
    lib.review_book(book['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A'})

    start = ref_text.index(snippet)
    ex = extract_and_verify_corpus_excerpt(
        ref_text, start, start + len(snippet),
        book_id=book['id'], chapter_index=1, type_tags=['GENRE_XIANXIA'],
        scene_function='confrontation', learn_what='利害反问+微失态反杀', do_not_copy='禁照搬人名宗门', min_chars=60,
    )
    assert ex['passed'] is True
    with lib.connect() as conn:
        save_verified_excerpt(conn, ex)
        conn.execute(
            '''INSERT OR REPLACE INTO book_deconstruct_artifacts
               (book_id, book_scale, quantitative_json, golden_three_json, rhythm_registry_json,
                emotion_modules_json, harvested_excerpts_json, backfilled_topic_ids_json, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)''',
            (
                book['id'], 'long', '{}', '{}', '{}',
                json.dumps([{
                    'id': 'EM-01',
                    'name': '当堂反咬反杀爽点',
                    'reader_want': '看底层主角拿实证掀翻体面反派',
                    'emotion_chain': '压迫→冷静亮底牌→反派失态→实利落袋',
                    'dramatic_unit': '公开对质反杀',
                    'failure_conditions': '反派降智自爆',
                }], ensure_ascii=False),
                '[]', '[]', '2026-01-01T00:00:00Z',
            ),
        )

    before = lib.corpus_coverage_audit(types=['GENRE_XIANXIA'])
    assert before['needs_reclassify'] is True
    assert before['raw_counts']['craft_technique_cards'] == 0

    # One-click reclassify routes existing library assets into 4D craft_technique_cards!
    reclass = lib.corpus_reclassify_materials()
    assert reclass['reclassified_count'] >= 2
    assert reclass['audit']['raw_counts']['craft_technique_cards'] >= 2

    # Save a manual 4D technique specifically for GENRE_XIANXIA + draft_chapter (and excluded from GENRE_DUSHI)
    saved = lib.corpus_save_technique({
        'title': '受压反问逼宫法',
        'pattern_text': '面对掌权者打太极时，不辩解情绪，直接抛具体时间期限与更高裁决者倒逼其当场失态。',
        'genre_tags': ['GENRE_XIANXIA'],
        'excluded_genres': ['GENRE_DUSHI'],
        'target_steps': ['draft_chapter'],
        'craft_dimension': 'verbal_duel',
        'scene_slot': 'confrontation',
        'usage_mode': 'write_technique',
        'boundary_text': '须有前文实证支撑，禁止空口威胁。',
    })
    assert saved['technique']['craft_dimension'] == 'verbal_duel'

    # Step 5 (`draft_chapter`) retrieval via step_deconstruct_references picks up matching GENRE_XIANXIA technique
    # and respects genre firewall for GENRE_DUSHI!
    refs_xianxia = step_deconstruct_references(tmp_path / 'ws', 'draft_chapter', ['GENRE_XIANXIA'], limit=5)
    assert any('受压反问逼宫法' in r['key'] for r in refs_xianxia)
    refs_dushi = step_deconstruct_references(tmp_path / 'ws', 'draft_chapter', ['GENRE_DUSHI'], limit=5)
    assert not any('受压反问逼宫法' in r['key'] for r in refs_dushi)


def test_reverse_probe_fast_and_deep_replication_with_gap_promotion(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_rvp')

    # 1. Fast 0-Token reverse probe on pasted high-craft excerpt
    fast_res = lib.corpus_run_reverse_probe({
        'excerpt_text': BENCHMARK_EXCERPT,
        'genre_ids': ['GENRE_LISHI'],
        'scene_slot': 'confrontation',
        'excerpt_title': '雨夜账房高压对峙',
        'mode': 'fast',
        'use_llm': False,
    })
    rep_fast = fast_res['report']
    assert rep_fast['mode'] == 'fast'
    assert rep_fast['plumbing_audit']['situation_card_ok'] is True
    assert rep_fast['plumbing_audit']['briefing_drops'] == []
    assert rep_fast['metrics']['dialogue_ratio'] > 0.2
    # Should flag kb_or_craft_missing because GENRE_LISHI has 0 verbal_duel cards yet!
    kb_gaps = [g for g in rep_fast['gaps'] if g['bucket'] == 'kb_or_craft_missing']
    assert kb_gaps

    # 2. Deep Live Replication Probe (3 LLM calls: Reverse Blueprint -> Real Step 5 Write -> 8-Dim Judge)
    blueprint_reply = {
        'pov': 'lead_a',
        'character_cards': [
            {
                'id': 'lead_a',
                'name': '沈青',
                'role': '主角',
                'visibility': 'public',
                'want': '拿回账目主动权',
                'public_persona': '沉稳克制的年轻伙计',
                'speech_and_habits': '开口直指利害、不接空话',
                'memory_anchor': '看似退让实则留后手',
                'ooc_redline': '绝不情绪失控骂街',
                'current_mood': '隐忍戒备、伺机反击',
                'secret_social_rank_index': '测试缺失字段',  # deliberately unsupported by cards.py!
            },
            {
                'id': 'rival_b',
                'name': '赵掌柜',
                'role': '对手',
                'visibility': 'public',
                'public_persona': '笑面老滑头',
                'speech_and_habits': '打太极拖延',
                'memory_anchor': '心虚时爱端茶掩饰',
                'ooc_redline': '绝不降智自爆',
                'current_mood': '心虚强装镇定',
            },
        ],
        'chapter_card': {
            'title': '雨夜对账',
            'pov': 'lead_a',
            'characters': ['lead_a', 'rival_b'],
            'goal': '逼赵掌柜当场露怯',
            'core_event': '账房亮底牌反问逼宫',
            'chapter_payoff': '瓷盏磕响失态，主角拿回主动权',
            'chapter_hook': '东家午后抵达码头的死限',
            'arc_beat': '从半年前被动受唬成长为凭实证反客为主',
            'character_initial_moods': {'lead_a': '冷冽戒备', 'rival_b': '强装从容'},
        },
        'scene_card': {
            'title': '雨夜对账',
            'pov': 'lead_a',
            'characters': ['lead_a', 'rival_b'],
            'location': '油灯摇晃的账房柜台',
            'time_and_span': '雨夜一炷香',
            'entering_state': '推门入房先扫后门与铜锁木箱',
            'goal': '逼赵掌柜当场露怯',
            'conflict': '赵掌柜拿拖字诀敷衍',
            'choice': '亮出签字并抛东家午后到场的期限',
            'planned_result': '赵掌柜失态收手',
            'chapter_payoff': '瓷盏磕响失态，主角拿回主动权',
            'chapter_hook': '东家午后抵达码头的死限',
            'arc_beat': '从半年前被动受唬成长为凭实证反客为主',
            'character_initial_moods': {'lead_a': '冷冽戒备', 'rival_b': '强装从容'},
        },
        'pov_facts': [
            {'holder': 'lead_a', 'entity_id': 'rival_b', 'predicate': '画押底单属实', 'value': '确认', 'claim': 'fact'},
        ],
        'required_extra_fields': [
            {'card_kind': 'scene', 'field_name': 'spatial_props_map', 'why': '标杆片段精准复用了门、木箱、茶盏三个道具'},
        ],
        'craft_breakdown': [
            {'dimension': 'spatial_camera', 'why_it_works': '开场先扫后门与铜锁木箱立住空间防备感，结尾茶盏磕响呼应情绪破防'},
        ],
        'distilled_techniques': [
            {
                'title': '道具起落承接情绪破防法',
                'craft_dimension': 'spatial_camera',
                'scene_slot': 'confrontation',
                'target_steps': ['draft_chapter', 'review_and_update'],
                'usage_mode': 'write_technique',
                'pattern_text': '对峙开场先埋一件对手手边物件（如茶盏/算盘），交锋升级时写停顿，反杀瞬间让物件磕响或失手，替代“他大吃一惊”标签。',
                'boundary_text': '每场只聚焦1件核心物件，忌堆砌多个无后果道具。',
            },
        ],
    }
    replica_prose = (
        '雨点敲着账房窗纸，沈青进门先扫过半掩后门与柜角木箱，才把账册拍在案上。'
        '“三百两亏空，赵掌柜打算拿哪笔平？”赵掌柜端盏赔笑，却在听见东家午后抵达码头时手一抖，茶水溅上托盘。'
    )
    judge_reply = {
        'overall_verdict': '客户端已能稳定复刻空间定锚与反问爽点，但在旧我对照内心戏深度上略逊一筹。',
        'readiness_score': 86,
        'dimension_scores': [
            {'dimension': 'spatial_camera', 'benchmark_score': 9, 'replica_score': 8, 'gap_note': '空间与道具衔接扎实'},
            {'dimension': 'inner_monologue_shift', 'benchmark_score': 9, 'replica_score': 7, 'gap_note': '可加强今昔对照内心波澜'},
        ],
        'gaps': [
            {
                'bucket': 'kb_or_craft_missing',
                'severity': 'medium',
                'dimension': 'inner_monologue_shift',
                'title': '对峙中嵌入一拍“旧我 vs 新我”反差内心戏',
                'detail': '标杆片段借“换作半年前或许被唬住”一笔点透成长，复刻稿偏重外部动作。',
                'suggested_fix': '将该技法入库至历史/权谋对峙场景技法库。',
                'promotable_technique': {
                    'title': '对峙中一笔旧我对照法',
                    'craft_dimension': 'inner_monologue_shift',
                    'scene_slot': 'confrontation',
                    'target_steps': ['draft_chapter'],
                    'usage_mode': 'write_technique',
                    'pattern_text': '在对手使出惯用施压话术瞬间，插半句主角“换作从前会被唬住、如今一眼看穿”的冷笑内心戏，顺势亮底牌反制。',
                    'boundary_text': '限半句到一句，绝不写成大段回忆杀拖慢交锋。',
                },
            }
        ],
    }

    prov = FakeReverseProvider([blueprint_reply, replica_prose, judge_reply])
    deep_res = lib.corpus_run_reverse_probe(
        {
            'excerpt_text': BENCHMARK_EXCERPT,
            'genre_ids': ['GENRE_LISHI'],
            'scene_slot': 'confrontation',
            'excerpt_title': '深度复刻·雨夜账房',
            'mode': 'deep',
            'use_llm': True,
        },
        provider=prov,
        model='fake-judge',
        params={'temperature': 0.2},
    )
    assert len(prov.calls) == 3
    # Verify Call 2 used our REAL Step 5 system craft guide + compiled natural briefing!
    assert '写出电影级画面感、空间镜头与无痕转场' in prov.calls[1][0]['content']
    assert '## 一、本场硬约束与眼前处境' in prov.calls[1][1]['content']

    rep_deep = deep_res['report']
    assert rep_deep['mode'] == 'deep'
    assert rep_deep['readiness_score'] == 86
    assert rep_deep['replication_draft'] == replica_prose
    # Schema gap detector caught `secret_social_rank_index` AND `spatial_props_map`!
    schema_gaps = [g for g in rep_deep['gaps'] if g['bucket'] == 'schema_or_plumbing_gap']
    assert any('secret_social_rank_index' in g['title'] for g in schema_gaps)
    assert any('spatial_props_map' in g['title'] for g in schema_gaps)

    # One-click promote a reverse-engineered technique gap into 4D craft_technique_cards!
    promotable_idx = next(
        g['index'] for g in rep_deep['gaps']
        if g.get('promotable_technique') and '道具起落承接情绪破防法' in g['promotable_technique'].get('title', '')
    )
    promoted = lib.corpus_promote_reverse_gap(rep_deep['id'], {'gap_index': promotable_idx})
    assert promoted['technique']['title'] == '道具起落承接情绪破防法'
    assert promoted['technique']['craft_dimension'] == 'spatial_camera'
    assert promoted['technique']['id'] in promoted['promoted_ids']

    # Verify persisted report list & Step 5 retrieval of newly promoted technique!
    listed = lib.corpus_list_reverse_probes()
    assert listed['count'] == 2
    refs_lishi = step_deconstruct_references(tmp_path / 'ws_rvp', 'draft_chapter', ['GENRE_LISHI'], limit=5)
    assert any('道具起落承接情绪破防法' in r['key'] for r in refs_lishi)


def test_expression_craft_pack_reverse_promotion_and_step5_injection(tmp_path: Path) -> None:
    """Verify 7-category expression craft pack, genre firewall, reverse-probe promotion, and live Step 5 injection."""
    from nw.studio.expression_craft import EXPRESSION_CATEGORY_IDS, select_expression_craft_for_scene
    from nw.studio.production import ProductionService
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, desktop_config

    lib = LibraryService(tmp_path / 'ws_expr')
    listed = lib.corpus_list_expression_cards()
    present_cats = {c['category'] for c in listed['cards']}
    assert set(EXPRESSION_CATEGORY_IDS) <= present_cats

    # Cross-genre firewall: ancient court card must NOT be served for modern GENRE_DUSHI
    dushi_cards = lib.corpus_list_expression_cards(types=['GENRE_DUSHI'])['cards']
    assert not any(c['id'] == 'exp-builtin-scene-ancient' for c in dushi_cards)

    # Persona-aware selection picks category-diverse top 3 including female poised card for female noble cast
    with lib.connect() as conn:
        picked = select_expression_craft_for_scene(
            conn,
            genre_ids=['GENRE_LISHI'],
            scene_body={'title': '茶室交锋', 'conflict': '试探对峙', 'emotional_arc': '外冷内紧'},
            char_cards=[{'body': {'role': '世家小姐', 'identity_and_appearance': '清冷女性', 'public_persona': '体面克制'}}],
            limit=3,
        )
    assert len(picked) == 3
    assert len({c['category'] for c in picked}) == 3  # strict category diversity
    assert any(c['id'] == 'exp-builtin-persona-female-poised' for c in picked)

    # Deep reverse probe judge outputs `expression_contrasts` -> one-click promote into `expression_craft_cards`
    prov = FakeReverseProvider([
        {
            'pov': 'p1',
            'character_cards': [{'id': 'p1', 'name': '苏宁', 'role': '女主', 'visibility': 'public'}],
            'chapter_card': {'title': '试探', 'pov': 'p1', 'characters': ['p1'], 'goal': '反制'},
            'scene_card': {'title': '试探', 'pov': 'p1', 'characters': ['p1'], 'goal': '反制'},
            'pov_facts': [],
        },
        '她淡淡一笑说我不会答应的。',
        {
            'overall_verdict': '复刻稿用词偏直白，可用反差动作和留白对白提升灵动度。',
            'readiness_score': 78,
            'dimension_scores': [],
            'gaps': [],
            'expression_contrasts': [
                {
                    'category': 'inner_vs_outer',
                    'title': '心里算死账、面上递台阶反差法',
                    'persona_tags': ['女性角色', '世家/体面人'],
                    'before_ai': '她心里很不高兴，觉得对方太贪心，但还是忍住没发火。',
                    'after_craft': '她心里早把这笔烂账拆了个底朝天，面上却仍替对方添了半盏热茶，语气轻得像拉家常：“账面数字我倒不急，就怕耽误了您下月报销的体面。”',
                    'why_better': '把抽象的“不高兴/忍住”换成内心拆账与面上添茶的反差，用对方在意的“体面”轻轻递出硬钉子。',
                }
            ],
        },
    ])
    res = lib.corpus_run_reverse_probe(
        {'excerpt_text': BENCHMARK_EXCERPT, 'genre_ids': ['GENRE_XIANXIA'], 'scene_slot': 'confrontation', 'mode': 'deep', 'use_llm': True},
        provider=prov,
        model='fake',
    )
    rep = res['report']
    expr_gap = next(g for g in rep['gaps'] if g.get('promotable_expression'))
    prom = lib.corpus_promote_reverse_gap(rep['id'], {'gap_index': expr_gap['index']})
    assert prom['promoted_kind'] == 'expression'
    assert prom['expression_card']['title'] == '心里算死账、面上递台阶反差法'

    # End-to-end live Step 5 run in DesktopBook automatically injects curated/promoted Expression Craft Pack!
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path / 'expr_step5_live', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)
    # Also promote our custom card into book.library so Step 5 picks it up from read-only library.db!
    book.library.corpus_save_expression_card({
        'category': 'inner_vs_outer',
        'title': '心里算死账、面上递台阶反差法',
        'persona_tags': ['女性角色', '底层/市井', '通用'],
        'genre_tags': ['GENRE_XIANXIA'],
        'scene_slots': ['confrontation', 'dialogue'],
        'before_ai': '她心里很不高兴，但忍住没发火。',
        'after_craft': '她心里把这笔烂账算得门清，面上却笑盈盈把茶盏往对方手边推了半寸。',
        'why_better': '内心算账与面上体面动作形成鲜明反差。',
        'priority': 95,
    })
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    step5_user = model.calls[5][-1]['content']
    assert '本场精选灵动用词与表达技巧包' in step5_user
    assert '心里算死账、面上递台阶反差法' in step5_user
    assert '❌ 原本平庸写法：' in step5_user
    assert '✅ 灵动巧妙写法：' in step5_user

