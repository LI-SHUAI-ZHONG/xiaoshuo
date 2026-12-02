"""Regression tests for open-discovery 15-dim long-form decomposition, macro anchors,
dual-tier universal/genre routing, dynamic long-book scaling, and 6-step downstream recall."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import time

from nw.context.stage_briefings import compile_plan_briefing
from nw.llm.base import GenResult
from nw.production_methods.sources import step_deconstruct_references, step_method_references
from nw.studio.book_deconstructor import harvest_verified_excerpts_from_book
from nw.studio.corpus_audit import MICRO_CRAFT_IDS, list_craft_technique_cards
from nw.studio.corpus_direct import DEFAULT_TRACK_IDS, _validate_extract
from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
from nw.studio.genre_router import classify_craft_scope
from nw.studio.kb import freeze_type_knowledge
from nw.studio.library import LibraryService


def test_open_discovery_macro_anchor_and_dual_tier_scope_classification() -> None:
    # Verify all 15 dimensions (8 micro + 6 macro + 1 open_discovery) are registered
    for dim in (
        'arc_dungeon', 'map_switch_macro', 'progression_economy',
        'expectation_emotion', 'faction_foreshadow', 'living_cast', 'open_discovery',
    ):
        assert dim in MICRO_CRAFT_IDS

    chapter_text = (
        '第一章 试炼善后与坊市缓冲\n'
        '众人从险地脱身之后并未立刻赶赴下一场死斗，而是先到镇口集市清点收获、打探风声。'
        '账房老陈一边拨算盘一边提醒，这批货虽然眼下赚了银子，却已引来城西两股人马暗中盯梢。'
        '林默面上不动声色，只买了两张寻常地图，暗地里却把最值钱的筹码分散藏进三家商行。\n'
    )
    span = {
        'unit_id': 'U0001',
        'story_chapter_index': 1,
        'title': '第一章 试炼善后与坊市缓冲',
        'start': 0,
        'end': len(chapter_text),
    }
    raw = {
        'chapter_summary': '副本脱身后借集市清点收获缓冲节奏并埋下新势力暗线',
        'observations': [
            {
                # Open-ended track + macro dimension + NO verbatim quote -> MUST NOT be dropped!
                'track': 'open_discovery',
                'craft_dimension': 'arc_dungeon',
                'scope': 'universal',
                'target_steps': ['volume_outline', 'chapter_card'],
                'title': '副本出局善后与集市呼吸缓冲法',
                'what_happened': '经历高强度副本险地后，安排集市清点战利品与打探风声，既舒缓阅读张力又引出新势力盯梢。',
                'function_effect': '防止连续大战造成审美疲劳，同时把上轮收获自然转化为下轮危机钩子。',
                'reusable_pattern': '每次大型副本或高潮冲突结束后，安排半章到一章的盘点收获+交易/日常轻戏，借旁人闲谈释放声望反馈并埋入下一卷隐患。',
                'boundary': '缓冲段必须携带至少一项实质信息或隐患推进，严禁写成纯水日常。',
                'quotes': ['（这段总结为跨段结构设计，非逐字引文）'],
            },
            {
                'track': 'custom_unlisted_track',
                'craft_dimension': 'open_discovery',
                'scope': 'universal',
                'target_steps': ['draft_chapter'],
                'title': '化整为零分散藏筹码的稳健心理战',
                'what_happened': '主角察觉被人盯梢后表面只买寻常物件，暗中分散藏匿核心筹码。',
                'function_effect': '用具体微操动作兑现稳健谨慎人设，拉满读者对后续反杀的期待感。',
                'reusable_pattern': '主角获利后不急于炫耀，先做表面障眼动作，再在暗处分散风险留后手。',
                'boundary': '适用于智斗/稳健流主角。',
                'quotes': ['林默面上不动声色，只买了两张寻常地图，暗地里却把最值钱的筹码分散藏进三家商行。'],
            },
        ],
    }
    validated = _validate_extract(raw, chapter_text, span, set(DEFAULT_TRACK_IDS))
    assert len(validated['observations']) == 2
    obs0, obs1 = validated['observations']
    assert obs0['craft_dimension'] == 'arc_dungeon'
    assert obs0['anchor_mode'] == 'chapter_anchor'
    assert obs0['quotes'] and obs0['quotes'][0]['quote'] in chapter_text
    assert obs0['scope'] == 'universal'
    assert 'volume_outline' in obs0['target_steps']
    assert obs1['craft_dimension'] == 'open_discovery'
    assert obs1['anchor_mode'] == 'exact'

    # Dual-tier scope classification: pure story craft -> universal; genre setting craft -> genre_specific
    sc_u, tags_u = classify_craft_scope(
        '大战后用集市清点收获缓冲节奏，并借旁人闲谈引出下一阶段危机钩子。',
        ['GENRE_XIANXIA', 'SUB_XIANXIA_01'],
        explicit_scope='universal',
        craft_dimension='arc_dungeon',
    )
    assert sc_u == 'universal' and tags_u == []

    sc_g, tags_g = classify_craft_scope(
        '伪灵根凡人散修在宗门受压，靠炼丹与下品灵石筹备筑基突破瓶颈。',
        ['GENRE_XIANXIA', 'SUB_XIANXIA_01'],
        craft_dimension='progression_economy',
    )
    assert sc_g == 'genre_specific' and 'GENRE_XIANXIA' in tags_g


def test_longform_hierarchical_synthesis_universal_and_all_six_steps_recall(tmp_path: Path, monkeypatch) -> None:
    lib = LibraryService(tmp_path / 'ws_long')
    lib.seed_all_main_genres()

    # Build a 16-chapter novel (triggers multi-chapter extraction & hierarchical synthesis!)
    chapters_txt = []
    for i in range(1, 17):
        chapters_txt.append(
            f'第{i}章 秘境博弈与境界破关（第{i}幕）\n'
            f'韩青站在青石广场边缘，盯着手里仅剩的两块下品灵石，心里早已把退路算了三遍。\n'
            f'“外门大比不是拼谁嗓门大，谁能活着走出秘境带回灵药，谁才算赢家。”执法长老冷声敲打。\n'
            f'人群顿时鸦雀无声，几个原本跃跃欲试的弟子悄悄收住了脚步。\n'
            f'韩青垂下眼帘不与人争锋，趁着众人争抢明面宝物时绕向侧廊，顺手记下了对手露出的破绽，准备等大战落幕再到坊市清点收获。\n'
        )
    full_text = '\n'.join(chapters_txt)
    book = lib.import_book({'title': '长篇修仙样本', 'filename': 'long_xianxia.txt', 'text': full_text}, queue_for_decomposition=True)
    lib.review_book(book['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA', 'SUB_XIANXIA_01'], 'grade': 'A', 'decompose': True})

    class RichLongFormProvider:
        name = 'fake'

        def __init__(self) -> None:
            self.n = 0

        def generate(self, messages: list[dict[str, str]], **_params) -> GenResult:
            self.n += 1
            payload = json.loads(messages[-1]['content'])
            if 'source_text' in payload:
                ch_idx = payload['chapter_index']
                # Return 4 distinct high-value observations per chapter so total > 36 (triggers multi-batch synthesis!)
                return GenResult(json.dumps({
                    'chapter_summary': f'第{ch_idx}章推进副本入局、稳健算计与资源约束',
                    'situation_shift': {
                        'before': f'第{ch_idx}章前资源受限',
                        'trigger_choice': '避开明面争锋改走侧廊',
                        'after': '掌握对手破绽并保住筹码',
                        'next_question': '出秘境后如何避开盯梢',
                    },
                    'observations': [
                        {
                            'track': 'opening_plot_hooks',
                            'craft_dimension': 'arc_dungeon',
                            'scope': 'universal',
                            'target_steps': ['book_outline', 'volume_outline', 'chapter_card'],
                            'title': f'副本入局规则威慑与暗线绕行法{ch_idx}',
                            'what_happened': '副本开场先亮出残酷生存规则，主角避开正面血拼改走暗线收割。',
                            'function_effect': '立刻建立压迫感与智斗期待，避免套路化无脑乱战。',
                            'reusable_pattern': '副本入局先借权威宣读高淘汰规则，再让主角观察环境漏洞制定反常识路线。',
                            'boundary': '须保证规则对所有人公平生效。',
                            'quotes': ['（跨段副本结构，交由章节锚点自动定位）'],
                        },
                        {
                            'track': 'genre_world_rules',
                            'craft_dimension': 'progression_economy',
                            'scope': 'genre_specific',
                            'target_steps': ['story_cards', 'volume_outline'],
                            'title': f'灵石稀缺倒逼凡人修仙决策法{ch_idx}',
                            'what_happened': '主角仅剩两块下品灵石，凡事必须先算成本与退路。',
                            'function_effect': '强化修仙资源稀缺真实感与凡人流谨慎气质。',
                            'reusable_pattern': '把灵石、丹药等修炼资源量化到具体缺口，让每次出手都伴随成本权衡。',
                            'boundary': '适用于凡人流与资源稀缺仙侠题材。',
                            'quotes': ['韩青站在青石广场边缘，盯着手里仅剩的两块下品灵石，心里早已把退路算了三遍。'],
                        },
                        {
                            'track': 'character_conflict',
                            'craft_dimension': 'living_cast',
                            'scope': 'universal',
                            'target_steps': ['story_cards', 'chapter_card', 'review_and_update'],
                            'title': f'权威一句敲打映出群像畏缩反应{ch_idx}',
                            'what_happened': '执事冷声点破生死代价，原本叫嚣的围观者立刻收声退步。',
                            'function_effect': '用群像微动作衬托局势凶险，让配角拥有趋利避害的真实反应。',
                            'reusable_pattern': '高压场中借上位者一句利害警告，写出不同配角收声、退步等差异化应激反应。',
                            'boundary': '配角反应须贴合其自身利害。',
                            'quotes': ['人群顿时鸦雀无声，几个原本跃跃欲试的弟子悄悄收住了脚步。'],
                        },
                        {
                            'track': 'open_discovery',
                            'craft_dimension': 'expectation_emotion',
                            'scope': 'universal',
                            'target_steps': ['draft_chapter', 'review_and_update'],
                            'title': f'大战后坊市盘点与风险前置缓冲法{ch_idx}',
                            'what_happened': '主角动手前先算三遍退路，战后再安排集市盘点收获过渡。',
                            'function_effect': '形成蓄压→冷静破局→余韵缓冲的波浪情绪曲线。',
                            'reusable_pattern': '关键行动前先写明风险与退路算计，高潮后用一拍盘点收获与新隐患做节奏缓冲。',
                            'boundary': '缓冲段不可丢失下步悬念。',
                            'quotes': ['韩青垂下眼帘不与人争锋，趁着众人争抢明面宝物时绕向侧廊，顺手记下了对手露出的破绽'],
                        },
                    ],
                }, ensure_ascii=False), 'complete', {'total_tokens': 120}, f'lf-e-{self.n}', {})

            # Batch synthesis call (has 'observations' and NO 'tracks_allowed_tasks')
            if 'observations' in payload and 'tracks_allowed_tasks' not in payload:
                obs = payload['observations']
                oids = [o['obs_id'] for o in obs]
                return GenResult(json.dumps({
                    'selected_obs_ids': oids[:12],
                    'batch_summary': f'本批提炼 {len(obs)} 条副本与预期管理观察',
                    'batch_methods': [
                        {
                            'track': 'opening_plot_hooks',
                            'task': 'volume_outline',
                            'scope': 'universal',
                            'title': f'分阶段副本四步闭环节奏法（批{self.n}）',
                            'obs_ids': [oids[0]],
                            'applicability': ['长篇副本与分卷结构规划'],
                            'non_applicability': ['纯日常无冲突短篇'],
                            'operation': '按入局定规→暗线博弈→高潮收割→出局善后四拍编排每卷副本，并在出局后衔接坊市缓冲段。',
                            'output_desc': '带四步闭环与缓冲拍的卷纲节奏表',
                            'acceptance_check': '卷纲与正文均可见入局规则、破局博弈、收益落袋与善后隐患四环。',
                            'evidence_required': '正文呈现明确规则压力与战后盘点缓冲段落。',
                        },
                    ],
                    'arc_modules': [
                        {
                            'name': f'隐忍破局副本情绪链{self.n}',
                            'reader_want': '看稳健主角避开正面炮灰局、借规则漏洞暗中赢麻',
                            'emotion_chain': '残酷规则压迫→冷静算退路→暗线反制→战利品落袋与余波悬念',
                            'dramatic_unit': '高淘汰副本暗线收割',
                            'failure_conditions': '主角强行降智正面硬刚或战后无余波',
                        },
                    ],
                    'genre_concepts': {
                        'item_mechanics': ['下品灵石与秘境灵药：支撑低阶修士修炼与交易的核心稀缺硬通货。'],
                    },
                }, ensure_ascii=False), 'complete', {'total_tokens': 120}, f'lf-b-{self.n}', {})

            # Master synthesis call
            obs = payload['observations']
            oids = [o['obs_id'] for o in obs]
            return GenResult(json.dumps({
                'book_overview': {
                    'central_question': '资源稀缺的底层修士如何在高压修仙界步步求生',
                    'mainline': '秘境副本积累资源与跨图升级递进',
                    'character_arcs': '稳健谨慎与群像利害博弈',
                    'information_payoffs': '风险前置、信息差绕行与战后缓冲',
                    'structure': '压迫入局→暗线破局→盘点缓冲波浪推进',
                },
                'methods': [
                    {
                        'track': 'genre_world_rules',
                        'task': 'world_rules',
                        'scope': 'genre_specific',
                        'title': '修仙灵石资源缺口倒逼决策法',
                        'obs_ids': [oids[1]] if len(oids) > 1 else [oids[0]],
                        'applicability': ['仙侠凡人流世界卡与资源经济设计'],
                        'non_applicability': ['无限资源无敌爽文'],
                        'operation': '为每一境界突破设定明确灵石/丹药硬缺口，迫使主角通过副本冒险或交易博弈换取资源。',
                        'output_desc': '含资源稀缺缺口与代价的世界规则卡',
                        'acceptance_check': '正文主角每次重大行动前须体现资源成本权衡。',
                        'evidence_required': '正文出现具体资源缺口与算计动作。',
                    },
                    {
                        'track': 'scene_prose_craft',
                        'task': 'pacing',
                        'scope': 'universal',
                        'title': '高潮后日常盘点与隐患埋设缓冲法',
                        'obs_ids': [oids[3]] if len(oids) > 3 else [oids[0]],
                        'applicability': ['所有长篇网文大战后的节奏调节'],
                        'non_applicability': ['千字超短篇'],
                        'operation': '大战收尾后立刻切入半章盘点收获与集市闲谈，顺手埋入下一阶段盯梢隐患。',
                        'output_desc': '带情绪冷却与新钩子的正文缓冲段',
                        'acceptance_check': '战后缓冲段兼具收获兑现与新冲突引子。',
                        'evidence_required': '正文呈现清点战利品与新威胁露头的细节。',
                    },
                ],
                'arc_modules': [
                    {
                        'name': '风险前置预期管理模块',
                        'reader_want': '看主角提前算清九死一生代价后冷静翻盘',
                        'emotion_chain': '明码标价危机→低调留后手→绝境兑现底牌→旁人震惊冷却',
                        'dramatic_unit': '高风险稳健反杀单元',
                        'failure_conditions': '毫无风险铺垫直接秒杀',
                    },
                ],
                'genre_concepts': {
                    'power_factions': ['宗门外门与执法堂：按考核贡献与实力分配修炼资源的阶梯秩序。'],
                },
            }, ensure_ascii=False), 'complete', {'total_tokens': 140}, f'lf-m-{self.n}', {})

    cfg = SimpleNamespace(provider='openai_compat', model='test', base_url='', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, RichLongFormProvider()))

    job = lib.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {'extent': 'complete', 'note': '长篇分层拆解回归测试', 'sample_mode': 'key_chapters', 'sample_count': 16, 'auto_approve': True, 'max_calls': 40},
    })
    deadline = time.time() + 20
    done = None
    while time.time() < deadline:
        done = lib.get_corpus_job(book['id'], job['id'])
        if done['status'] in ('completed', 'failed', 'paused', 'cancelled'):
            break
        time.sleep(0.05)
    assert done and done['status'] == 'completed', done

    # 1) Verify stage-level batch_methods + master methods merged cleanly AND arc_modules saved!
    bd = lib.book_deconstruct_breakdown(book['id'])
    sec_map = {s['key']: s for s in bd['sections']}
    assert len(sec_map['methods']['items']) >= 3
    assert len(sec_map['techniques']['items']) >= 30
    assert any(t.get('scope') == 'universal' for t in sec_map['techniques']['items'])
    assert any(t.get('scope') == 'genre_specific' for t in sec_map['techniques']['items'])
    assert len(sec_map['anatomy']['items'].get('emotion_modules') or ()) >= 2

    # 2) Verify cross-genre universal techniques & methods are recalled by a DIFFERENT genre (GENRE_LISHI) across ALL 6 steps!
    ws = tmp_path / 'ws_long'
    for step_id in ('book_outline', 'story_cards', 'volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'):
        refs = step_deconstruct_references(ws, step_id, ['GENRE_LISHI'], limit=6)
        assert len(refs) >= 1, f'Step {step_id} got zero references!'
        # Must NOT leak Xianxia-specific灵石 card into GENRE_LISHI!
        assert not any('灵石稀缺倒逼凡人修仙决策法' in r['key'] for r in refs)
    # Specifically verify Step 2 (`story_cards`) now receives decomposed craft (previously excluded!)
    story_card_refs = step_deconstruct_references(ws, 'story_cards', ['GENRE_XIANXIA'], limit=6)
    assert len(story_card_refs) >= 2
    assert any(r.get('scope') == 'universal' for r in story_card_refs)
    # Cross-genre universal production method recalled for GENRE_LISHI in draft_chapter!
    lishi_methods = step_method_references(ws, 'draft_chapter', ['GENRE_LISHI'], limit=6)
    assert any('高潮后日常盘点与隐患埋设缓冲法' in m['key'] for m in lishi_methods)

    # 3) Verify frozen type knowledge carries actionable `craft_highlights` into natural stage briefings!
    frozen = freeze_type_knowledge(lib, ['GENRE_XIANXIA'])
    assert frozen and frozen[0].get('corpus_binding', {}).get('craft_highlights')
    briefing = compile_plan_briefing('book_outline', {
        'brief': {'text': '写一本凡人稳健修仙长篇'},
        'project_card_reference': {'card': {'title': '新书测试', 'genres': frozen}},
        'deconstruct_method_references': step_deconstruct_references(ws, 'book_outline', ['GENRE_XIANXIA'], limit=6),
    })
    assert '该类型实战拆解写法要点' in briefing
    assert '多维实战技法与副本/节奏参考' in briefing


def test_long_book_excerpt_harvester_scales_across_early_mid_late(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_harv')
    chapters_meta = []
    parts = []
    pos = 0
    for i in range(1, 151):
        body = (
            f'第{i}章 远行第{i}站\n'
            f'石阶上的雨水顺着屋檐往下滴，林青收起沾泥的草鞋，回头望了眼半掩的旧木门，又摸了摸怀里那半张泛黄的水路图。\n'
            f'“第{i}批货今晚必须过江，船老大可别临时变卦。”他把铜牌往案上一压，指节敲了两下木面，目光沉静如水。\n'
            f'船老大捻着胡须沉吟片刻，扫过门口候着的几个伙计，终究还是点了点头，低声吩咐解缆放船，江面雾气瞬间散开一角，远岸灯火隐约浮现。\n'
        )
        chapters_meta.append({'title': f'第{i}章 远行第{i}站', 'start': pos, 'end': pos + len(body)})
        parts.append(body)
        pos += len(body)
    raw_text = ''.join(parts)
    book = lib.import_book({'title': '百五十章长卷', 'filename': '150ch.txt', 'text': raw_text})
    with lib.connect() as conn:
        harvested = harvest_verified_excerpts_from_book(
            conn,
            book_id=book['id'],
            raw_text=raw_text,
            chapters=chapters_meta,
            type_tags=['GENRE_WUXIA'],
        )
    # 150-chapter book scales beyond the old 3-excerpt cap!
    assert len(harvested) >= 4


def test_decomp_warehouse_and_knowledge_warehouse_are_strictly_decoupled(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_dual_wh')
    text = (
        '第一章 山村起势\n'
        '韩立站在青石小径旁，摸了摸袖中仅剩的两块下品灵石，心里早已算清楚宗门外门考核的退路。\n'
        '“伪灵根散修想在宗门里站稳脚跟，靠的不是嗓门大，而是谁先拿到筑基丹方与灵药资源。”师兄低声提醒。\n'
        '韩立不动声色点点头，转头便绕去坊市旧摊收集残缺药材，暗自谋划长生之路。\n'
    )
    book = lib.import_book({'title': '双仓隔离测试传', 'filename': 'dual.txt', 'text': text}, queue_for_decomposition=True)
    listed0 = {b['id']: b for b in lib.list_staging()['books']}
    assert listed0[book['id']]['has_decomposition'] is False
    assert listed0[book['id']]['has_knowledge_extract'] is False

    # Running ONLY one-click knowledge extraction MUST put the book into Knowledge Warehouse
    # WITHOUT falsely marking it as decomposed (it MUST stay eligible in Pending Decomposition Warehouse!)
    lib.extract_book_knowledge(book['id'], {'use_llm': False})
    listed1 = {b['id']: b for b in lib.list_staging()['books']}
    assert listed1[book['id']]['has_knowledge_extract'] is True
    assert listed1[book['id']]['has_decomposition'] is False

    # Breakdown cleanly separates `decomp_sections` (7) vs `knowledge_sections` (3)
    bd = lib.book_deconstruct_breakdown(book['id'])
    assert len(bd['decomp_sections']) == 7
    assert len(bd['knowledge_sections']) == 3
    assert all(s['warehouse'] == 'decomp' for s in bd['decomp_sections'])
    assert all(s['warehouse'] == 'knowledge' for s in bd['knowledge_sections'])
    assert bd['decomp_total_items'] == 0
    assert bd['knowledge_total_items'] >= 1

