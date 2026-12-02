"""Tests for 35 Main Genres Full Seed, Hierarchical Multi-Genre Auto-Detection,
and Per-Item Precision Main/Subgenre Routing (zero cross-subgenre pollution).
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import time

from nw.llm.base import GenResult
from nw.studio import catalog
from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
from nw.studio.genre_router import detect_book_genres, partition_concepts_by_genre, route_item_to_genres
from nw.studio.library import LibraryService


def test_seed_all_35_main_genres_populates_full_coverage_and_is_idempotent(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_35')
    res = lib.seed_all_main_genres()
    assert res['seed_stats']['type_kb_seeded'] == 35
    assert res['seed_stats']['type_concepts_seeded'] == 35
    assert res['seed_stats']['atlas_seeded'] >= 10
    assert res['seed_stats']['attitudes_seeded'] >= 8
    assert res['seed_stats']['expressions_seeded'] >= 9
    assert res['seed_stats']['techniques_seeded'] >= 12

    # Second run is 100% idempotent (0 duplicate writes)
    res2 = lib.seed_all_main_genres()
    assert all(v == 0 for v in res2['seed_stats'].values())

    # All 35 main genres exist in both type_kb & type_concept_knowledge
    main_ids = [g['id'] for g in catalog.genres()]
    assert len(main_ids) == 35
    for mid in main_ids:
        tinfo = lib.get_type(mid)
        assert tinfo['definition'].strip()
        assert tinfo['features']
        assert tinfo['concept_knowledge']['has_concepts'] is True

    # Coverage audit: all 6 steps ok and all 8 dimensions ok!
    audit = lib.corpus_coverage_audit()
    assert all(s['status'] == 'ok' for s in audit['steps'])
    assert all(d['count'] >= 1 for d in audit['dimensions'])


def test_hierarchical_multi_genre_detection_and_zero_subgenre_pollution_routing(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_route')
    lib.seed_all_main_genres()

    # 1) Multi-genre book: 仙侠(宗门成长) + 古代言情(宅斗)
    mixed_text = (
        '第一章 外门宗门与侯府旧约\n'
        '林清欢握着半块灵石走进外门戒律堂，峰主与长老正在清点筑基丹药和本命飞剑。\n'
        '与此同时，京城侯府老夫人递来一纸婚书与嫁妆单子，要求嫡女庶女按规矩请安掌家，姨娘在旁冷笑。\n'
    )
    with lib.connect() as conn:
        det = detect_book_genres(conn, '仙门庶女记', mixed_text)
    main_ids = [m['id'] for m in det['main_types']]
    assert 'GENRE_XIANXIA' in main_ids
    assert 'GENRE_GUDAI_YANQING' in main_ids
    # Every detected subgenre MUST belong strictly to a detected main genre!
    tmap = catalog.type_map()
    for sub in det['sub_types']:
        assert tmap[sub['id']]['parent_id'] in main_ids

    # 2) Per-item precision routing: NEVER broadcast across unrelated main/sub genres!
    book_types = ['GENRE_XIANXIA', 'SUB_XIANXIA_06', 'GENRE_GUDAI_YANQING', 'GENRE_XUANHUAN', 'SUB_XUANHUAN_05']
    # Item A: pure 宗门成长 (SUB_XIANXIA_06) -> routes ONLY to GENRE_XIANXIA + SUB_XIANXIA_06, NOT 学院流 / 古言!
    routed_a = route_item_to_genres(
        '外门弟子在宗门成长大比中借戒律堂条文与真传师兄周旋，换取筑基灵石。',
        book_types,
    )
    assert 'GENRE_XIANXIA' in routed_a and 'SUB_XIANXIA_06' in routed_a
    assert 'GENRE_GUDAI_YANQING' not in routed_a
    assert 'SUB_XUANHUAN_05' not in routed_a

    # Item B: pure 古代言情 -> routes ONLY to GENRE_GUDAI_YANQING, NOT 仙侠/玄幻 subgenres!
    routed_b = route_item_to_genres(
        '侯府老夫人执掌中馈对牌，庶女借嫁妆单子与请安规矩体面反制姨娘。',
        book_types,
    )
    assert 'GENRE_GUDAI_YANQING' in routed_b
    assert 'SUB_XIANXIA_06' not in routed_b
    assert 'SUB_XUANHUAN_05' not in routed_b

    # Item C: generic Xianxia cultivation (no 宗门/学院 keywords) -> routes to GENRE_XIANXIA ONLY, ZERO subgenres!
    routed_c = route_item_to_genres(
        '散修在灵脉山洞里打坐炼气渡劫，讲究道心稳固与寿元节制。',
        ['GENRE_XIANXIA', 'SUB_XIANXIA_06'],
    )
    assert routed_c == ['GENRE_XIANXIA']

    # 3) Concept partitioning + Public-Domain Canon Firewall
    part = partition_concepts_by_genre(
        {
            'public_canon_reusables': ['三国曹操、诸葛亮等公域历史人物可直接沿用。'],
            'item_mechanics': [
                '宗门丹药与飞剑灵石：修仙破境消耗资源，受丹毒制约。',
                '义体神经芯片与抑制剂：赛博改造必受排异与巨企锁死制约。',
            ],
            'power_factions': [],
            'role_archetypes': [],
            'anti_drift_cues': [],
        },
        ['GENRE_LISHI', 'GENRE_XIANXIA', 'GENRE_SAIBO'],
    )
    # Public canon ONLY goes to LISHI (and eligible), NEVER to GENRE_SAIBO!
    assert 'public_canon_reusables' not in part.get('GENRE_SAIBO', {}) or not part['GENRE_SAIBO']['public_canon_reusables']
    assert any('曹操' in x for x in part.get('GENRE_LISHI', {}).get('public_canon_reusables', []))
    # Cyber item ONLY goes to SAIBO, Xianxia item ONLY goes to XIANXIA!
    assert any('义体' in x for x in part.get('GENRE_SAIBO', {}).get('item_mechanics', []))
    assert not any('义体' in x for x in part.get('GENRE_XIANXIA', {}).get('item_mechanics', []))
    assert any('飞剑' in x for x in part.get('GENRE_XIANXIA', {}).get('item_mechanics', []))
    assert not any('飞剑' in x for x in part.get('GENRE_SAIBO', {}).get('item_mechanics', []))


def test_targeted_decomp_routes_multi_genre_assets_and_concepts_synchronously(tmp_path: Path, monkeypatch) -> None:
    lib = LibraryService(tmp_path / 'ws_decomp_route')
    lib.seed_all_main_genres()

    novel_text = (
        '第1章 宗门大比与婚约试探\n'
        '外门戒律堂内，峰主袖中灵压骤收，飞剑归鞘，改口称赞这名炼气弟子懂宗门规矩。\n'
        '另一侧，侯府老夫人端起茶盏，看着庶女呈上的嫁妆单子与婚书，神色终于缓和下来。\n'
        + ('青石阶上风声穿堂，修仙界与世家礼制的两条暗线在此刻悄然交汇。' * 15)
    )
    book = lib.import_book({'title': '仙门侯府录', 'filename': 'mix.txt', 'text': novel_text})
    lib.review_book(book['id'], {
        'decision': 'approve',
        'types': ['GENRE_XIANXIA', 'SUB_XIANXIA_06', 'GENRE_GUDAI_YANQING'],
        'grade': 'A',
        'decompose': True,
    })

    class MultiGenreProvider:
        name = 'openai_compat'

        def __init__(self) -> None:
            self.n = 0

        def generate(self, messages, **_params):
            self.n += 1
            payload = json.loads(messages[-1]['content'])
            if 'source_text' in payload:
                return GenResult(json.dumps({
                    'chapter_summary': '仙侠宗门规矩与古言侯府婚约并行展开',
                    'key_characters': [{'name': '峰主', 'role': '宗门高层', 'quote': '峰主袖中灵压骤收，飞剑归鞘'}],
                    'observations': [
                        {
                            'track': 'genre_world_rules',
                            'title': '宗门戒律堂灵压规矩约束',
                            'what_happened': '峰主在宗门戒律堂验明规矩后收剑敛压。',
                            'function_effect': '确立宗门成长秩序。',
                            'reusable_pattern': '外门宗门冲突须按戒律堂条文与修为灵压推进。',
                            'boundary': '仅限仙侠宗门流。',
                            'quotes': ['峰主袖中灵压骤收，飞剑归鞘'],
                            'target_types': ['GENRE_XIANXIA', 'SUB_XIANXIA_06'],
                        },
                        {
                            'track': 'character_conflict',
                            'title': '侯府请安借嫁妆单子立威',
                            'what_happened': '庶女呈上嫁妆单子与婚书让老夫人缓和态度。',
                            'function_effect': '展现古言内宅体面反制。',
                            'reusable_pattern': '古言宅斗用嫁妆账目与礼数体面翻转老夫人态度。',
                            'boundary': '仅限古代言情内宅场景。',
                            'quotes': ['侯府老夫人端起茶盏，看着庶女呈上的嫁妆单子与婚书'],
                            'target_types': ['GENRE_GUDAI_YANQING'],
                        },
                    ],
                    'attitude_expressions': [{
                        'lineage': 'attitude_shift',
                        'name': '【精准路由测】侯府老夫人见嫁妆单缓色赐座',
                        'trigger_cognition': '确认庶女手握嫁妆实权与婚书凭据',
                        'dialogue_channel': '“既如此，这中馈对牌便暂由你协理吧。”',
                        'action_channel': '原本紧握的茶盏轻放回几案，抬手示意丫鬟添锦垫。',
                        'target_types': ['GENRE_GUDAI_YANQING'],
                    }],
                }, ensure_ascii=False), 'complete', {'total_tokens': 120}, f'mg-{self.n}', {})
            obs = payload['observations']
            return GenResult(json.dumps({
                'book_overview': {
                    'central_question': '多题材双线交汇破局',
                    'mainline': '宗门与内宅双线推进',
                    'character_arcs': '借规则立身',
                    'information_payoffs': '双线留钩',
                    'structure': '紧凑交替',
                },
                'methods': [],
                'genre_concepts': {
                    'item_mechanics': [
                        '修仙宗门飞剑与灵石配额：宗门成长阶段核心修炼资源。',
                        '古言侯府嫁妆单与中馈对牌：古代言情内宅实权筹码。',
                    ],
                },
            }, ensure_ascii=False), 'complete', {'total_tokens': 80}, f'mg-s-{self.n}', {})

    cfg = SimpleNamespace(provider='openai_compat', model='test', base_url='', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, MultiGenreProvider()))
    job = lib.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {'extent': 'complete', 'note': '多类型精准路由单测', 'sample_count': 1, 'auto_approve': True, 'max_calls': 8},
    })
    deadline = time.time() + 15
    done = None
    while time.time() < deadline:
        done = lib.get_corpus_job(book['id'], job['id'])
        if done['status'] in ('completed', 'failed', 'paused', 'cancelled'):
            break
        time.sleep(0.05)
    assert done and done['status'] == 'completed', done

    # Verify precision routing: 古言 attitude card ONLY appears in GENRE_GUDAI_YANQING, NOT in SUB_XIANXIA_06!
    att_guyan = lib.corpus_character_atlas(types=['GENRE_GUDAI_YANQING'])['attitudes']
    att_zongmen = lib.corpus_character_atlas(types=['SUB_XIANXIA_06'])['attitudes']
    assert any('侯府老夫人见嫁妆单缓色赐座' in a['name'] for a in att_guyan)
    assert not any('侯府老夫人见嫁妆单缓色赐座' in a['name'] for a in att_zongmen)

    # Verify precision routing of 4D techniques!
    tech_guyan = lib.corpus_list_techniques(types=['GENRE_GUDAI_YANQING'])['techniques']
    tech_zongmen = lib.corpus_list_techniques(types=['SUB_XIANXIA_06'])['techniques']
    assert any('侯府请安借嫁妆单子立威' in t['title'] for t in tech_guyan)
    assert not any('侯府请安借嫁妆单子立威' in t['title'] for t in tech_zongmen)
    assert any('宗门戒律堂灵压规矩约束' in t['title'] for t in tech_zongmen)
    assert not any('宗门戒律堂灵压规矩约束' in t['title'] for t in tech_guyan)


def test_reverse_probe_distills_writing_techniques_and_audits_all_35_main_genres(tmp_path: Path):
    from nw.studio.catalog import type_map
    from nw.studio.reverse_probe import run_reverse_probe

    lib = LibraryService(tmp_path / 'ws_35_rvp')
    sample = (
        '夜雨斜敲在窗棂上，案头油灯晃出窄影。陈青先扫过半掩的后门与柜角木箱，才把湿透的账册压在案上。\n'
        '“三百两亏空，王掌柜打算拿哪笔进项平？”\n'
        '王掌柜端茶的手在杯沿停了半拍，面上依旧客气，袖口却悄悄收紧：“年轻人火气别太旺，凡事总有规矩。”\n'
        '陈青心底冷笑一声——果然还是拖字诀，不过如今筹码握在手里，省得再虚与委蛇。他指腹压住页脚往前推了半寸，对方脸色骤变，瓷盏啪地磕在托盘上。'
    )

    # 1. BEFORE seeding: reverse probe MUST honestly report not_ready & missing 4 pillars,
    #    AND still distill concrete writing techniques in 0-Token fast mode!
    before_res = lib.corpus_run_reverse_probe({
        'excerpt_text': sample,
        'genre_ids': ['GENRE_TIYU'],
        'scene_slot': 'confrontation',
        'mode': 'fast',
        'use_llm': False,
    })
    rep_before = before_res['report']
    ra_before = rep_before['plumbing_audit']['replicability_audit']
    assert ra_before['can_replicate_level'] == 'not_ready'
    assert ra_before['pillar_coverage']['GENRE_TIYU']['pillars_ready'] == 0
    assert ra_before['extracted_techniques_count'] >= 2
    assert len(rep_before['blueprint']['distilled_techniques']) >= 2
    assert len([g for g in rep_before['gaps'] if g['bucket'] == 'kb_or_craft_missing']) == 4

    # 2. AFTER seed_all_main_genres: ALL 35 Main Genres must have 4/4 craft pillars & ready=100!
    lib.seed_all_main_genres()
    main_gids = [k for k in type_map() if k.startswith('GENRE_')]
    assert len(main_gids) == 35
    with lib.connect() as conn:
        for gid in main_gids:
            rep = run_reverse_probe(
                conn,
                excerpt_text=sample,
                genre_ids=[gid],
                scene_slot='confrontation',
                mode='fast',
                use_llm=False,
            )
            ra = rep['plumbing_audit']['replicability_audit']
            assert ra['can_replicate_level'] == 'ready', f'{gid} not ready: {ra}'
            assert ra['pillar_coverage'][gid]['pillars_ready'] == 4, f'{gid} pillars incomplete: {ra}'
            assert rep['readiness_score'] == 100, f'{gid} readiness={rep["readiness_score"]} gaps={rep["gaps"]}'
            assert ra['extracted_techniques_count'] >= 2

    # 3. Untagged book in reverse queue must auto-detect real genres instead of defaulting to GENRE_XIANXIA!
    imp = lib.import_book_for_reverse({
        'title': '娇妻与总裁的甜蜜日常',
        'filename': 'yanqing.txt',
        'text': (
            '第一章 婚约\n'
            '顾深站在落地窗前，手里捏着那份婚前协议，目光落在客厅里正平静喝茶的林晚身上。\n'
            '“嫁给我只是契约合作，各取所需，别动不该有的心思。”总裁冷声提醒。\n'
            '林晚心底暗笑，顺手签下名字把协议推回去：“放心，顾总按月打生活费就行，谈恋爱耽误我搞事业。”\n'
            '顾深眉梢微挑，原本居高临下的神色僵了半拍。'
        ),
    })
    bid = (imp.get('book') or imp).get('id') or imp.get('book_id')
    with lib.connect() as conn:
        conn.execute("UPDATE staging_books SET detected_types_json='[]', confirmed_types_json='[]' WHERE id=?", (bid,))
    qres = lib.run_reverse_queue_book(bid)
    rep_q = lib.corpus_get_reverse_probe(qres['report_ids'][0])['report']
    assert 'GENRE_XIANXIA' not in rep_q['genre_ids']
    assert any(g in rep_q['genre_ids'] for g in ('GENRE_YANQING', 'GENRE_XIANDAI_YANQING', 'GENRE_DUSHI'))


def test_decompose_without_preselected_types_auto_infers_and_routes_genres(tmp_path: Path, monkeypatch):
    from types import SimpleNamespace
    import time
    from nw.llm.base import GenResult
    from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT

    lib = LibraryService(tmp_path / 'ws_auto_tag')
    lib.seed_all_main_genres()

    sample_text = (
        '第一章 凡骨引气\n'
        '韩青攥着那块泛黄的下品灵石坐在外门杂役院的青石阶上，灵根驳杂的他在宗门里处处受制。\n'
        '戒律堂执事冷眼瞥了他一眼：“筑基无望的伪灵根散修，连宗门大比的门槛都摸不到，乖乖去照看灵药田吧。”\n'
        '韩青垂眸不语，袖中却早已藏好那枚从坊市旧摊淘来的残缺丹方与秘境玉简，暗下决心隐忍发育、步步逆袭。\n'
    )
    # Import WITHOUT calling review_book / WITHOUT pre-selecting confirmed_types!
    book = lib.import_book({'title': '凡骨问道', 'filename': 'fangu.txt', 'text': sample_text}, queue_for_decomposition=True)
    assert book['confirmed_types'] == []

    saw_combo_taxonomy = {'seen': False}

    class AutoGenreProvider:
        name = 'fake'
        def __init__(self):
            self.n = 0
        def generate(self, messages, **_params):
            self.n += 1
            payload = json.loads(messages[-1]['content'])
            if 'source_text' in payload:
                return GenResult(json.dumps({
                    'chapter_summary': '凡人外门杂役在宗门受压后凭谨慎隐忍谋划筑基逆袭',
                    'key_characters': [{'name': '韩青', 'role': '外门主角', 'quote': '韩青垂眸不语，袖中却早已藏好那枚从坊市旧摊淘来的残缺丹方与秘境玉简'}],
                    'observations': [{
                        'track': 'genre_world_rules',
                        'title': '伪灵根凡人宗门藏拙发育法',
                        'what_happened': '外门杂役面对戒律堂执事轻视隐忍不发，暗中靠坊市丹方积累筹码。',
                        'function_effect': '立住凡人修仙谨慎求生基调。',
                        'reusable_pattern': '低阶灵根主角先受宗门资源卡脖子，再靠隐秘副业/丹药谋划翻身。',
                        'boundary': '仅限仙侠凡人流。',
                        'quotes': ['戒律堂执事冷眼瞥了他一眼：“筑基无望的伪灵根散修，连宗门大比的门槛都摸不到，乖乖去照看灵药田吧。”'],
                    }],
                }, ensure_ascii=False), 'complete', {'total_tokens': 100}, f'ag-{self.n}', {})
            if 'combo_taxonomy' in payload:
                saw_combo_taxonomy['seen'] = True
            return GenResult(json.dumps({
                'book_overview': {
                    'central_question': '伪灵根散修如何逆天筑基',
                    'mainline': '凡人修仙隐忍发育',
                    'character_arcs': '外冷内慎',
                    'information_payoffs': '暗藏丹方底牌',
                    'structure': '压抑起势',
                },
                'methods': [],
                'inferred_combo': {
                    'channel': 'male',
                    'main_type': 'AT_XIANXIA',
                    # Include 1 valid compatible sub-type (AT_GUDIAN_XX) + 1 conflicting/cross-era sub-type (AT_DUSHI) to prove firewall!
                    'sub_types': ['AT_GUDIAN_XX', 'AT_DUSHI'],
                    # Include 2 valid fixed tropes + 1 cross-channel female trope (TR_DANVZHU) + 1 made-up trope to prove firewall!
                    'tropes': ['TR_FANREN', 'TR_NIXI', 'TR_DANVZHU', '万人迷瞎起名'],
                    'reason': '全书围绕灵根筑基、宗门坊市与凡人隐忍发育展开，典型男频仙侠凡人逆袭流。',
                },
                'genre_concepts': {
                    'item_mechanics': ['下品灵石与坊市残缺丹方：修仙底层散修换取修为资源的核心媒介。'],
                },
            }, ensure_ascii=False), 'complete', {'total_tokens': 100}, f'ag-s-{self.n}', {})

    cfg = SimpleNamespace(provider='openai_compat', model='test', base_url='', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, AutoGenreProvider()))

    # Start decomposition WITHOUT passing `types`! Must NOT raise!
    job = lib.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {'extent': 'complete', 'note': '零预选自动定标单测', 'sample_count': 1, 'auto_approve': True, 'max_calls': 8},
    })
    deadline = time.time() + 15
    done = None
    while time.time() < deadline:
        done = lib.get_corpus_job(book['id'], job['id'])
        if done['status'] in ('completed', 'failed', 'paused', 'cancelled'):
            break
        time.sleep(0.05)
    assert done and done['status'] == 'completed', done
    assert saw_combo_taxonomy['seen'] is True

    # Verify finalized 5-layer combo was automatically inferred & persisted (with incompatible sub_type & cross-channel/fake tropes blocked!)
    refreshed = lib.get_staging(book['id'], include_text=False)
    assert refreshed['combo_id'].startswith('cm_')
    cp = refreshed['combo_profile']
    assert cp['channel'] == 'male'
    assert cp['main_type'] == 'AT_XIANXIA'
    assert 'AT_GUDIAN_XX' in cp['sub_types']
    assert 'AT_DUSHI' not in cp['sub_types']
    assert {'TR_FANREN', 'TR_NIXI'} <= set(cp['tropes'])
    assert 'TR_DANVZHU' not in cp['tropes']
    assert 'GENRE_XIANXIA' in refreshed['confirmed_types']

    # Verify extracted 4D technique was automatically bound to the exact combo_id!
    techs = lib.corpus_list_techniques(combo_id=refreshed['combo_id'])['techniques']
    assert any('伪灵根凡人宗门藏拙发育法' in t['title'] for t in techs)

    # Also verify one-click extract_book_knowledge works cleanly without pre-selected types on another untagged book
    book2 = lib.import_book({'title': '无预选知识提取', 'filename': 'b2.txt', 'text': sample_text}, queue_for_decomposition=True)
    ex = lib.extract_book_knowledge(book2['id'], {'use_llm': False})
    assert ex['combo_id'].startswith('cm_')
    assert ex['target_types'] and 'GENRE_XIANXIA' in ex['target_types']
