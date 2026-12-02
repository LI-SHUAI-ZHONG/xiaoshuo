"""Regression tests for Decomposition + Reverse Warehouse -> Main Materials Sync:
1. `reclassify_existing_materials` imports v2 structured `production_methods`
   (`operations`, `type_tags`, `outputs`/`scopes`, `applicability`/`non_applicability`, `evidence`)
   into `craft_technique_cards` (`source_kind='production_method'`).
2. `reclassify_existing_materials` imports genuine `rhythm_registry` skeletons while skipping
   0-token UI placeholder hint strings.
3. `extract_book_knowledge` accurately reports `reclassified_techniques > 0`.
4. `kb.type_corpus_bindings` & `library.genres()` count `verified_corpus_excerpts` with `status='verified'`,
   and `sync_corpus_to_type_kb` handles > 8 genres without hitting `catalog.canonical_types` single-book limit
   and merges promoted `reverse_verified_fix` atlas/attitude/expression cards into `type_kb`.
5. `apply_all_reverse_clusters` & `POST /api/reverse-hub/apply-all` audit, verify via Shadow Sandbox,
   promote all clean local assets into main tables, block AI-slop / cross-era drift, and sync `type_kb`.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import threading
import urllib.request

from nw.studio.api import StudioService
from nw.studio.auto_pipeline import ingest_probe_report_into_clusters
from nw.studio.corpus_audit import list_craft_technique_cards, reclassify_existing_materials
from nw.studio.library import LibraryService
from nw.studio.library_util import encode, timestamp
from nw.studio.server import create_studio_server


def _seed_v2_production_method(lib: LibraryService, *, method_id: str, title: str, type_tags: list[str]) -> None:
    now = timestamp()
    body = {
        'id': method_id,
        'title': title,
        'type_tags': type_tags,
        'scopes': ['scene_card', 'draft_chapter'],
        'outputs': [{'stage': 'story_cards', 'kind': 'rule'}],
        'applicability': ['适用于资源博弈与代价兑现场景'],
        'non_applicability': ['禁用于纯日常闲聊无 stakes 场景'],
        'operations': [
            {'instruction': '先登记稀缺投入的预计收益与被挤掉的原用途。'},
            {'instruction': '在后续结算拍中让原用途缺口改变主角选择。'},
        ],
        'acceptance': [{'check': '每笔稀缺投入都能追到明确代价与反噬'}],
        'evidence': [{'quote': '他捏着最后两块灵石，把原本留给修补剑鞘的账划掉了。'}],
    }
    serialized = encode(body)
    with lib.connect() as conn:
        conn.execute(
            'INSERT INTO production_methods(id, latest_version, approved_version, origin_item_id, created_at, updated_at) VALUES(?, 1, 1, NULL, ?, ?)',
            (method_id, now, now),
        )
        conn.execute(
            'INSERT INTO production_method_versions(method_id, version, body_json, body_sha256, evidence_json, legacy_json, created_at) VALUES(?, 1, ?, ?, ?, ?, ?)',
            (method_id, serialized, hashlib.sha256(serialized.encode('utf-8')).hexdigest(), '[]', '{}', now),
        )


def test_reclassify_imports_v2_production_methods_and_filters_rhythm_placeholders(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path)
    _seed_v2_production_method(
        lib,
        method_id='pm_v2_cost',
        title='为稀缺投入登记可追踪的损失',
        type_tags=['GENRE_XUANHUAN', 'SUB_XUANHUAN_01'],
    )
    b1 = lib.import_book({
        'title': '零令牌占位书',
        'text': '第一章 试探\n' + ('山门石阶上风声阵阵，少年低头看了一眼手中的旧账本。\n' * 20),
        'types': ['GENRE_XUANHUAN'],
    })
    b2 = lib.import_book({
        'title': '深拆节奏样本书',
        'text': '第一章 验资\n' + ('外堂柜台前，掌柜抬手摸过灵石成色，原本轻慢的神情慢慢收了回去。\n' * 20),
        'types': ['GENRE_XUANHUAN'],
    })
    now = timestamp()
    with lib.connect() as conn:
        for bid, rhythm in [
            (
                b1['id'],
                {
                    'core_engine': '以客观量化体检为基线；可点击「AI 黄金三章深拆与情绪模块」抽取完整 RH 爽点循环与 EM 模块卡。',
                    'story_framework': '长篇黄金三章递进结构',
                    'rh_loops': [],
                },
            ),
            (
                b2['id'],
                {
                    'core_engine': '以底层生存资源缺口驱动阶段性以弱胜强与身份升级',
                    'story_framework': '三拍蓄压后在公开核验节点集中兑现反转',
                    'rh_loops': [{'name': '验资反杀循环', 'summary': '先被压价试探再亮真实凭据反客为主'}],
                },
            ),
        ]:
            conn.execute('UPDATE staging_books SET confirmed_types_json=? WHERE id=?', (encode(['GENRE_XUANHUAN']), bid))
            conn.execute(
                'INSERT INTO book_deconstruct_artifacts(book_id, golden_three_json, quantitative_json, emotion_modules_json, rhythm_registry_json, updated_at) VALUES(?,?,?,?,?,?)',
                (bid, '{}', '{}', '[]', encode(rhythm), now),
            )

        res = reclassify_existing_materials(conn)
        assert res['by_source']['production_methods'] == 1
        assert res['by_source']['book_deconstruct_artifacts'] == 2  # real rhythm skeleton + real rh_loop; 0 from placeholder!

        pm_cards = conn.execute("SELECT * FROM craft_technique_cards WHERE source_kind='production_method'").fetchall()
        assert len(pm_cards) == 1
        assert pm_cards[0]['title'] == '为稀缺投入登记可追踪的损失'
        assert '稀缺投入' in pm_cards[0]['pattern_text']
        assert 'GENRE_XUANHUAN' in json.loads(pm_cards[0]['genre_tags_json'])
        assert 'story_cards' in json.loads(pm_cards[0]['target_steps_json'])
        assert '禁用于' in pm_cards[0]['boundary_text']
        assert '最后两块灵石' in pm_cards[0]['example_quote']

        rh_cards = conn.execute("SELECT * FROM craft_technique_cards WHERE source_kind='rhythm_registry'").fetchall()
        assert len(rh_cards) == 2
        assert all('零令牌占位书' not in c['title'] and '可点击' not in c['pattern_text'] for c in rh_cards)
        assert any('深拆节奏样本书' in c['title'] for c in rh_cards)
        assert any('验资反杀循环' in c['title'] for c in rh_cards)


def test_verified_excerpts_count_and_sync_over_eight_genres_and_extract_book_knowledge_count(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path)
    _seed_v2_production_method(
        lib,
        method_id='pm_v2_xianxia',
        title='凭证替代口舌',
        type_tags=['GENRE_XIANXIA'],
    )
    sample_text = (
        '第一章 凭据入山\n'
        + ('韩青抬手摸出腰间青铜旧牌递过去，执事弟子低头验过印记，原本敷衍的神色立刻收敛，换作双手奉茶细问来意。\n' * 30)
        + '\n第二章 账目暗线\n'
        + ('外堂账册缺了三年前北麓药田的那一页，韩青不动声色记下日期与经手人，只道自己刚出关不晓得旧规。\n' * 30)
    )
    imported = lib.import_book({'title': '青铜旧牌录', 'text': sample_text, 'types': ['GENRE_XIANXIA']})
    book_id = imported['id']

    ex_res = lib.extract_book_knowledge(book_id, {'types': ['GENRE_XIANXIA'], 'use_llm': False})
    assert ex_res['counts']['reclassified_techniques'] >= 1

    # Add a status='verified' excerpt directly and confirm BOTH kb.type_corpus_bindings and lib.genres() count it!
    excerpt_prose = (
        '他话音未落，反手将青铜令牌拍在案上，茶盏里的水晃出一圈细纹，对面管事的笑意顿时僵在嘴角。'
        '管事盯着令牌背面的刻痕看了两息，这才慢慢挪开搭在账册上的手指，起身拱手改口道：“方才眼拙，原来是内堂师兄当面。”'
        '屋里原本低头抄录的两个杂役也停下笔，悄悄抬眼打量案前那道身影，谁也不敢先出声打破沉寂。'
    )
    lib.add_verified_excerpt({
        'book_id': book_id,
        'scene_function': 'confrontation',
        'text': excerpt_prose,
        'learn_what': '用物件落地细节替代直白写威慑',
        'type_tags': ['GENRE_XIANXIA'],
    })
    bound = lib.type_corpus_bindings('GENRE_XIANXIA')
    assert bound['excerpt_count'] >= 1
    assert bound['technique_count'] >= 1

    genres_res = lib.genres()
    xianxia_row = next(g for g in genres_res['genres'] if g['id'] == 'GENRE_XIANXIA')
    assert xianxia_row['excerpt_count'] >= 1
    assert xianxia_row['technique_count'] >= 1

    # Passing > 8 genres to sync_corpus_to_type_kb MUST NOT crash with canonical_types 8-item limit!
    ten_genres = [
        'GENRE_XUANHUAN', 'SUB_XUANHUAN_01', 'SUB_XUANHUAN_02', 'SUB_XUANHUAN_06', 'SUB_XUANHUAN_12',
        'GENRE_XIANXIA', 'SUB_XIANXIA_06', 'SUB_XIANXIA_18', 'SUB_XIANXIA_01', 'GENRE_YANQING',
    ]
    synced = lib.sync_corpus_to_type_kb(ten_genres)
    assert isinstance(synced, list)
    assert any(s['type_id'] == 'GENRE_XIANXIA' for s in synced)


def test_apply_all_reverse_clusters_promotes_clean_blocks_polluted_and_syncs_type_kb(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path)
    report = {
        'id': 'rp_batch_test_1',
        'genre_ids': ['GENRE_XIANXIA', 'SUB_XIANXIA_01'],
        'scene_slot': 'confrontation',
        'gaps': [
            {
                'bucket': 'attitude_expression_gap',
                'title': '凭证试探时的表热里防',
                'description': '面对旧识试探，口头热络但目光停在凭证上核验真伪。',
                'promotable_attitude': {
                    'name': '口热心防核验态',
                    'lineage': '圆滑试探',
                    'trigger_cognition': '听对方问起旧事但尚未验明身份',
                    'dialogue_channel': '“师兄闭关这许多年，连外门换了规矩都不晓得么？”',
                    'action_channel': '笑意未减，目光却顺着腰牌边缘扫过印记缺口',
                    'behavior_channel': '先递半杯冷茶留出观察空档，待验真后再换热盏',
                    'inner_channel': '先稳住场面，等印记对得上再决定交多少实底',
                },
            },
            {
                'bucket': 'character_atlas_gap',
                'title': '旧友家系护卫',
                'description': '忠于当主的贴身护卫，以试探来客深浅为责。',
                'promotable_atlas': {
                    'title': '旧友家系护卫',
                    'role_function': '护卫/试探者',
                    'self_tier': '外门好手',
                    'vs_superior': '执礼克制',
                    'vs_peer': '戒备试探',
                    'vs_subordinate': '干脆利落',
                    'leverage_root': '护卫职责、家传武艺与对当主的忠诚',
                    'shift_trigger_and_action': '发现来客可轻易伤己却主动留手后，收起杀意并报告判断',
                },
            },
            {
                'bucket': 'expression_craft_gap',
                'title': '结果代替力量标签',
                'description': '不用强悍等抽象词，用对手退步与无伤落脚体现差距。',
                'promotable_expression': {
                    'category': 'scene_rendering',
                    'title': '结果代替力量标签',
                    'before_ai': '他一拳打出恐怖的威压，护卫震惊无比。',
                    'after_craft': '拳头落下，护卫倒退数步，脚尖触地时却没有伤口，来客仍站在原处。',
                    'why_better': '以物理位移和留手结果让读者自行体会实力差距',
                },
            },
            {
                'bucket': 'technique_card_gap',
                'title': '拿手上的活跨过时距',
                'description': '前镜交代一件小任务，下镜第一拍用任务成果承接时间跳跃。',
                'promotable_technique': {
                    'title': '拿手上的活跨过时距',
                    'pattern_text': '前镜结束前交代下一时段的一桩小任务，跳过可反推的过程，下镜第一拍让成果被看见并被新消息改写用途。',
                    'craft_dimension': 'transition_craft',
                    'scene_slot': 'transition',
                },
            },
            {
                'bucket': 'expression_craft_gap',
                'title': '含AI套话的坏样本',
                'description': '用于验证沙盒防AI味防火墙仍会拦截',
                'promotable_expression': {
                    'category': 'dialogue_craft',
                    'title': '含AI套话的坏样本',
                    'before_ai': '他很吃惊。',
                    'after_craft': '他瞳孔骤缩，倒吸一口凉气，一股难以言喻的寒意瞬间席卷全身。',
                    'why_better': '坏样本必须被拦截',
                },
            },
            {
                'bucket': 'expression_craft_gap',
                'title': '修仙里混入现代词坏样本',
                'description': '跨时代串味样本必须被审计清理',
                'promotable_expression': {
                    'category': 'dialogue_craft',
                    'title': '修仙里混入现代词坏样本',
                    'before_ai': '他查了消息。',
                    'after_craft': '他掏出手机点开微信查了宗门大比通知。',
                    'why_better': '现代词串味必须拦截',
                },
            },
        ],
    }
    with lib.connect() as conn:
        ingest_probe_report_into_clusters(conn, report, book_id='book_xianxia_1', book_title='测试修仙样本')

    # 1) Default require_cross_book (include_single_book_assets=False) keeps single-book clusters observing!
    strict_res = lib.apply_all_reverse_clusters(include_single_book_assets=False)
    assert strict_res['applied_count'] == 0
    assert strict_res['observing_kept'] == 5  # 6th cross-era '手机/微信' purged during audit!

    # 2) Explicit include_single_book_assets=True promotes all 4 clean cards, DELETES them from reverse warehouse,
    #    blocks AI-slop, and syncs type_kb!
    promo_res = lib.apply_all_reverse_clusters(include_single_book_assets=True, purge_applied=True)
    assert promo_res['applied_count'] == 4
    assert promo_res['purged_count'] == 4
    assert promo_res['pushed_total'] == 4
    assert promo_res['blocked_count'] == 1
    assert promo_res['warehouse']['total_clusters'] == 1  # ONLY the 1 blocked AI-slop cluster remains!
    assert promo_res['warehouse']['pushed_total'] == 4
    assert promo_res['by_asset_kind'] == {
        'attitude_card': 1,
        'atlas_entry': 1,
        'expression_card': 1,
        'technique_card': 1,
    }
    assert any(s['type_id'] == 'GENRE_XIANXIA' for s in promo_res['synced_type_kb'])

    # Verify all 4 main tables received the exact promoted assets AND type_kb folded them!
    with lib.connect() as conn:
        assert conn.execute("SELECT count(*) FROM attitude_expression_cards WHERE source_kind='reverse_verified_fix'").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM character_atlas_entries WHERE source_kind='reverse_verified_fix'").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM expression_craft_cards WHERE source_kind='reverse_verified_fix'").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM craft_technique_cards WHERE source_kind='reverse_verified_fix'").fetchone()[0] == 1
        techs = list_craft_technique_cards(conn, genre_ids=['GENRE_XIANXIA'], status='approved', include_universal=False)
        assert any(t['title'] == '拿手上的活跨过时距' for t in techs)

    tkb = lib.get_type('GENRE_XIANXIA')
    assert any('旧友家系护卫' in f for f in tkb['features'])
    assert any('口热心防核验态' in e or '结果代替力量标签' in e for e in tkb['examples'])

    # 3) Verify POST /api/reverse-hub/apply-all AND POST /api/staging/push-warehouse prevent duplicate pushes!
    imported_kb = lib.import_book({
        'title': '待清仓验证书',
        'text': '第一章 试探\n' + ('韩青摸出青铜令牌递给执事，执事验过印记后立刻收敛傲气双手奉茶。\n' * 30),
        'types': ['GENRE_XIANXIA'],
    })
    lib.extract_book_knowledge(imported_kb['id'], {'types': ['GENRE_XIANXIA'], 'use_llm': False})
    before_list = {b['id']: b for b in lib.list_staging()['books']}
    assert before_list[imported_kb['id']]['knowledge_pushed_at'] == ''

    studio = StudioService(tmp_path, config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_port
        req = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/reverse-hub/apply-all',
            data=json.dumps({'include_single_book_assets': True, 'purge_applied': True}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
            payload = json.loads(resp.read().decode('utf-8'))
        assert payload['applied_count'] == 0  # idempotent: already pushed & purged
        assert payload['purged_count'] == 0
        assert payload['warehouse']['total_clusters'] == 1
        assert payload['warehouse']['pushed_total'] == 4
        assert payload['warehouse']['blocked_total'] == 1

        # Push knowledge warehouse once -> clears it; second push -> already_empty=True!
        req_p1 = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/staging/push-warehouse',
            data=json.dumps({'warehouse': 'knowledge'}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with urllib.request.urlopen(req_p1, timeout=10) as resp:
            assert resp.status == 200
            p1 = json.loads(resp.read().decode('utf-8'))
        assert p1['already_empty'] is False and p1['pushed_knowledge_count'] == 1

        req_p2 = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/staging/push-warehouse',
            data=json.dumps({'warehouse': 'knowledge'}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with urllib.request.urlopen(req_p2, timeout=10) as resp:
            assert resp.status == 200
            p2 = json.loads(resp.read().decode('utf-8'))
        assert p2['already_empty'] is True and p2['pushed_count'] == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
