"""End-to-end tests for Radar dual-warehouse single/batch send, local TXT auto-matching,
autonomous sequential queues, and the 4-layer anti-pollution Reverse Issue Repair Warehouse.
"""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import threading
import time

import pytest

from nw.studio.api import StudioService
from nw.studio.auto_pipeline import ingest_probe_report_into_clusters
from nw.studio.library import LibraryService
from nw.studio.server import create_studio_server


def _sample_novel(hero: str, ch_count: int = 4) -> str:
    blocks = []
    for i in range(1, ch_count + 1):
        blocks.append(
            f'第{i}章 试剑锋芒{i}\n'
            f'“你连山门规矩都不懂，也敢站在这里说话？”外门执事冷笑一声，抬手便将木牌甩在案上。\n'
            f'{hero}没有接话，只垂眼盯着那块裂了一角的木牌，指节缓缓抵住剑柄。\n'
            f'人群瞬间安静下来。片刻后，{hero}将一枚内门真传铜令拍在桌面，执事原本昂着的下巴骤然僵住，脸色刷地一白，连忙起身退后半步拱手改口称师兄。\n'
            + (f'第{i}章山门石阶上风声猎猎，周围弟子面面相觑，谁也没料到局势在三息之间彻底倒转。' * 12)
            + '\n\n'
        )
    return ''.join(blocks)


def test_radar_local_dir_match_dual_batch_send_and_queue_isolation(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws')
    local_dir = tmp_path / 'local_novels'
    local_dir.mkdir()
    (local_dir / '青云问道.txt').write_text(_sample_novel('陆沉'), encoding='utf-8')
    (local_dir / '沧溟剑录.txt').write_text(_sample_novel('沈寒'), encoding='utf-8')
    (local_dir / '仅反推测试书.txt').write_text(_sample_novel('顾明'), encoding='utf-8')

    saved = lib.save_radar_settings({'local_txt_dir': str(local_dir)})
    assert saved['local_txt_dir'] == str(local_dir)

    # Batch send 2 books into 待拆解仓库
    res_decomp = lib.radar_batch_send({
        'target': 'decomp',
        'items': [
            {'title': '青云问道', 'author': '甲', 'platform': 'qidian', 'mapped_type_ids': ['GENRE_XIANXIA']},
            {'title': '沧溟剑录', 'author': '乙', 'platform': 'qidian', 'mapped_type_ids': ['GENRE_XIANXIA']},
            {'title': '无本地无链接书', 'author': '丙', 'platform': 'qidian', 'mapped_type_ids': ['GENRE_DUSHI']},
        ],
    })
    assert res_decomp['imported'] == 2
    assert res_decomp['matched_local'] == 2
    assert res_decomp['needs_manual'] == 1

    # Batch send 1 book ONLY into 待反推仓库 -> must NOT pollute 待拆解仓库 (queue_scope == 'reverse')
    res_rev_only = lib.radar_batch_send({
        'target': 'reverse',
        'items': [
            {'title': '仅反推测试书', 'author': '丁', 'platform': 'qidian', 'mapped_type_ids': ['GENRE_XIANXIA']},
        ],
    })
    assert res_rev_only['imported'] == 1
    assert res_rev_only['matched_local'] == 1

    staging_books = lib.list_staging()['books']
    by_title = {b['title']: b for b in staging_books}
    assert by_title['青云问道']['queue_scope'] == 'decomp'
    assert by_title['仅反推测试书']['queue_scope'] == 'reverse'

    # Now also send 青云问道 into 待反推仓库 -> queue_scope merges cleanly to 'both' without duplicate file
    res_both = lib.radar_send_to_staging({
        'title': '青云问道', 'platform': 'qidian', 'mapped_type_ids': ['GENRE_XIANXIA'], 'target': 'reverse',
    })
    assert res_both['ok'] is True and res_both['duplicate'] is False
    assert len(list((lib.root / 'imports').glob('*.txt'))) == 3
    by_title2 = {b['title']: b for b in lib.list_staging()['books']}
    assert by_title2['青云问道']['queue_scope'] == 'both'

    rev_hub = lib.reverse_hub_state()
    q_titles = {q['title'] for q in rev_hub['queue']}
    assert {'仅反推测试书', '青云问道'} <= q_titles


def test_four_layer_anti_pollution_reverse_repair_warehouse_and_rollback(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_guard')

    # 1) Singleton gap from Book 1 only -> Layer 2 MUST hold as 'observing' and refuse apply!
    rep1 = {
        'id': 'rp_1',
        'genre_ids': ['GENRE_XIANXIA'],
        'excerpt_text': '执事冷笑甩牌，见到真传令符后瞬间敛去灵压改口称师兄。',
        'gaps': [{
            'kind': 'attitude_expression_missing',
            'title': '仙侠执事见令符瞬间改口收压',
            'detail': '复刻稿只写了执事很害怕，缺少微动作与称呼陡变。',
            'severity': 'high',
            'promotable_attitude': {
                'lineage': 'attitude_shift',
                'name': '【反推验真】见真传令符瞬间收压改称师兄',
                'trigger_cognition': '认出对方亮出真传令符，身份认知由外门杂役骤升为内门上位',
                'dialogue_channel': '训斥截断半空，喉头轻滚改称“师兄请进”。',
                'action_channel': '指尖灵压骤收，案上震颤的茶盏瞬间平息。',
                'behavior_channel': '起身退后半步侧身让出主道。',
                'inner_channel': '背脊发凉，暗幸刚才未曾动真格。',
            },
        }],
    }
    with lib.connect() as conn:
        touched1 = ingest_probe_report_into_clusters(conn, rep1, book_id='b1', book_title='书一')
    cid = touched1[0]['id']
    assert touched1[0]['status'] == 'observing'

    opt1 = lib.optimize_reverse_warehouse(require_cross_book=True)
    assert opt1['verified_count'] == 0 and opt1['observing_kept'] == 1
    with pytest.raises(ValueError, match='禁止直接应用'):
        lib.apply_reverse_cluster_fix(cid)

    # 2) Same gap confirmed in a 2nd independent book -> promotes to common_defect -> Shadow Sandbox verifies -> apply & rollback!
    rep2 = {**rep1, 'id': 'rp_2'}
    with lib.connect() as conn:
        touched2 = ingest_probe_report_into_clusters(conn, rep2, book_id='b2', book_title='书二')
    assert touched2[0]['id'] == cid and touched2[0]['book_count'] == 2
    assert touched2[0]['status'] == 'common_defect'

    opt2 = lib.optimize_reverse_warehouse(require_cross_book=True)
    assert opt2['verified_count'] == 1 and opt2['blocked_count'] == 0
    cl_verified = next(c for b in opt2['warehouse']['buckets'] for c in b['items'] if c['id'] == cid)
    assert cl_verified['status'] == 'verified_fix'
    assert cl_verified['sandbox_check']['passed'] is True
    assert cl_verified['sandbox_check']['benchmark_zero_regression'] is True
    assert cl_verified['sandbox_check']['cross_genre_safe'] is True

    applied = lib.apply_reverse_cluster_fix(cid)
    assert applied['applied_asset_kind'] == 'attitude_card'
    asset_id = applied['applied_asset_id']
    # Verify card exists in GENRE_XIANXIA and NOT in GENRE_DUSHI (cross-genre firewall!)
    att_xx = lib.corpus_character_atlas(types=['GENRE_XIANXIA'])['attitudes']
    att_ds = lib.corpus_character_atlas(types=['GENRE_DUSHI'])['attitudes']
    assert any(a['id'] == asset_id for a in att_xx)
    assert not any(a['id'] == asset_id for a in att_ds)

    # Instant rollback removes the asset cleanly
    rb = lib.rollback_reverse_cluster_fix(cid)
    assert rb['removed_asset'] is True and rb['cluster']['status'] == 'rolled_back'
    att_xx_after = lib.corpus_character_atlas(types=['GENRE_XIANXIA'])['attitudes']
    assert not any(a['id'] == asset_id for a in att_xx_after)

    # 3) Layer 3 Shadow Sandbox catches AI-slop pollution and BLOCKS it ('conflict_blocked')!
    bad_rep = {
        'id': 'rp_bad',
        'genre_ids': ['GENRE_DUSHI'],
        'excerpt_text': '会议室冲突片段',
        'gaps': [{
            'kind': 'prose_flatness',
            'title': '含AI套话的坏用词建议',
            'detail': '测试冲突拦截',
            'promotable_expression': {
                'category': 'dialogue_craft',
                'title': '坏用词对照',
                'before_ai': '他很生气。',
                'after_craft': '他不禁十分震惊，空气仿佛凝固，缓缓开口说道。',
                'why_better': '反面测试用例',
            },
        }],
    }
    with lib.connect() as conn:
        t_bad = ingest_probe_report_into_clusters(conn, bad_rep, book_id='b1', book_title='书一')
        ingest_probe_report_into_clusters(conn, {**bad_rep, 'id': 'rp_bad2'}, book_id='b2', book_title='书二')
    bad_cid = t_bad[0]['id']
    opt_bad = lib.optimize_reverse_warehouse(require_cross_book=True, cluster_id=bad_cid)
    assert opt_bad['blocked_count'] == 1
    assert opt_bad['clusters'][0]['status'] == 'conflict_blocked'
    with pytest.raises(ValueError, match='禁止直接应用'):
        lib.apply_reverse_cluster_fix(bad_cid)


def test_http_reverse_hub_and_auto_reverse_queue_drains_all_books(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws_http', config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def req(method: str, path: str, body: dict | None = None):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=15)
        conn.request(
            method,
            path,
            json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None,
            {'Content-Type': 'application/json'},
        )
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        conn.close()
        return resp.status, json.loads(raw)

    try:
        st1, r1 = req('POST', '/api/reverse-hub/import', {'title': '自动反推甲', 'filename': 'a.txt', 'text': _sample_novel('林一')})
        st2, r2 = req('POST', '/api/reverse-hub/import', {'title': '自动反推乙', 'filename': 'b.txt', 'text': _sample_novel('林二')})
        assert st1 == 201 and st2 == 201

        st, hub = req('GET', '/api/reverse-hub')
        assert st == 200 and len(hub['queue']) == 2
        assert len(hub['warehouse']['buckets']) == 6

        # Trigger sequential auto-reverse until queue is empty
        st_auto, _ = req('POST', '/api/auto-pipeline/reverse', {'use_llm': False})
        assert st_auto == 200
        deadline = time.time() + 20
        while time.time() < deadline:
            _, cur = req('GET', '/api/reverse-hub')
            if not cur['auto']['reverse']['running'] and all(q['status'] == 'done' for q in cur['queue']):
                break
            time.sleep(0.15)
        _, final_hub = req('GET', '/api/reverse-hub')
        assert final_hub['auto']['reverse']['running'] is False
        assert all(q['status'] == 'done' for q in final_hub['queue'])
        assert final_hub['auto']['reverse']['succeeded'] == 2
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def test_reverse_probe_gate_precision_and_clean_excerpt_clipping():
    from nw.pre_review_gate import _IDIOM_STACK_RE, run_pre_review_gate
    from nw.studio.auto_pipeline import classify_gap_bucket, extract_representative_excerpts_for_reverse

    # 1. Idiom stacking regex must anchor on full 4-char clauses (no partial-clause misfire)
    natural_line = '金罡剑馆素来是坐山观虎斗，从不插手，而这一次，林长空却是亲自下场了。'
    stacked_line = '刹那间，风起云涌，电闪雷鸣，山崩地裂，日月无光，众人皆骇然失色。'
    assert _IDIOM_STACK_RE.search(natural_line) is None
    assert _IDIOM_STACK_RE.search(stacked_line) is not None

    # 2. Excerpt clipping must break on clean sentence/line boundaries and preserve quote balance
    dialogue_para = '“这家伙想干什么？我们雷火馆对他们也算是客气了，从来井水不犯河水，他今日偏要越界！”陆惊雷拍案而起。\n'
    long_novel = '第1章 试探\n' + (dialogue_para * 60)
    excerpts = extract_representative_excerpts_for_reverse(long_novel, max_excerpts=3)
    assert len(excerpts) >= 1
    for ex in excerpts:
        txt = ex['text']
        assert txt.count('“') == txt.count('”'), f'Unbalanced quotes after clipping: {txt[-80:]}'

    # 3. classify_gap_bucket must respect explicit gate_false_positive bucket & Chinese labels
    assert classify_gap_bucket({
        'bucket': 'gate_false_positive',
        'title': '机检规则 PRE_DRY_NARRATION 误伤高质量标杆片段',
    }) == 'gate_false_positive'
    assert classify_gap_bucket({
        'title': '机检规则 PRE_IDIOM_STACKING 误伤标杆章节',
    }) == 'gate_false_positive'

    # 4. Narration stats must exclude stripped-dialogue spaces and use narration chars denominator,
    #    while still catching genuinely dry AI prose.
    dialogue_heavy = (
        '“你真打算今晚动身？”陆青炎压低声音问。\n'
        '“不然呢？再拖一天，赤砂馆的人就要把山门堵死了。”陆瑾冷笑一声，点起烟斗，不过神色依旧沉稳。\n'
        '“可城主府那边未必会坐视不管。”\n'
        '“毕竟他们也怕撕破脸，所以此刻只会观望，咱们干脆趁夜先下手，省得夜长梦多。”\n'
    ) * 6
    good_res = run_pre_review_gate(None, 'dlg-heavy', dialogue_heavy)
    assert 'PRE_DRY_NARRATION' not in [i['code'] for i in good_res['issues']]
    assert good_res['metrics']['narration_sentence_median'] < 30.0

    dry_ai = (
        '林尘站在青石广场中央，目光平静地注视着前方那座高达十丈的测灵碑，周围数百名外门弟子屏息凝神地等待着最终测试结果的公布。'
        '执事长老缓缓走到高台边缘，手持青铜法印轻点虚空，测灵碑表面立刻浮现出三道清晰的淡蓝色光纹，沿着碑身古老的符文沟槽向上蔓延。'
        '高台下方的看客们彼此交换着意味深长的眼神，青云宗内门长老坐在红木太师椅上微微颔首，手指轻轻敲击着光滑的扶手表面。'
        '演武场四周旌旗猎猎作响，微风卷起地面残留的些许浮尘，在午后略显刺眼的阳光下缓缓飘散开来，映照着众人神色各异的脸庞。'
        '三名负责记录成绩的杂役弟子低头翻开厚重的玄铁名册，提笔蘸满特制朱砂墨汁，工整地将这一轮考核的灵力数值登记在册页之中。'
        '广场北侧的钟楼适时传来一声沉闷悠长的铜钟回响，宣告着上半场外门小比正式告一段落，晋级名单将在半个时辰之后张贴在功德殿外墙。'
        '林尘收回停留在石碑表面的视线，转身沿着青石铺就的宽阔石阶缓缓走下高台，准备前往西侧偏殿领取今日份的下品灵石与聚气丹。'
    )
    dry_res = run_pre_review_gate(None, 'dry-ai', dry_ai)
    assert 'PRE_DRY_NARRATION' in [i['code'] for i in dry_res['issues']]


def test_large_book_import_and_local_path_direct_import(tmp_path: Path):
    from nw.studio.chart_radar import find_local_book_file

    # 1. GB18030 local_path direct import into both staging and reverse-hub
    books_dir = tmp_path / 'books'
    books_dir.mkdir()
    gbk_path = books_dir / '大长篇测试.txt'
    gbk_text = '第1章 起风\n' + ('韩立盘膝坐在石室中，缓缓吐出一口浊气，灵气沿经脉流转一周。\n' * 80)
    gbk_path.write_bytes(gbk_text.encode('gb18030'))

    found = find_local_book_file(str(books_dir), '大长篇测试')
    assert found is not None and '韩立盘膝' in found['text']

    studio = StudioService(tmp_path / 'ws_big', config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def req(path: str, body: dict):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=30)
        conn.request('POST', path, json.dumps(body, ensure_ascii=False).encode('utf-8'), {'Content-Type': 'application/json'})
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        conn.close()
        return resp.status, json.loads(raw)

    try:
        # Direct local_path import into reverse-hub (handles GB18030 automatically)
        st, data = req('/api/reverse-hub/import', {'local_path': str(gbk_path)})
        assert st == 201, data
        assert data['book']['title'] == '大长篇测试'

        # 14 MiB UTF-8 novel uploaded over HTTP JSON (> old 12 MiB limit!)
        big_text = '第1章 巨卷\n' + ('青石山道微雨初歇，外门弟子背负长剑缓步前行，心中暗自盘算今夜宗门大比。\n' * 135000)
        assert len(big_text.encode('utf-8')) > 13 * 1024 * 1024
        st2, data2 = req('/api/staging', {'filename': '十四兆超长篇.txt', 'text': big_text})
        assert st2 == 201, data2
        assert data2['title'] == '十四兆超长篇'

        # Exceeding 8 MiB limit on a regular non-import route returns clean JSON 400 without TCP reset!
        st3, data3 = req('/api/radar/import', {'text': '甲' * (3 * 1024 * 1024)})
        assert st3 == 400 and '上限' in data3.get('error', '')
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def test_storage_cleanup_preserves_materials_supports_auto_cleanup_and_reimport_restore(tmp_path: Path):
    lib = LibraryService(tmp_path / 'ws_clean')
    sample_a = _sample_novel('韩立')
    sample_b = _sample_novel('林动')

    # Book A: imported to reverse queue and completed
    imp_a = lib.import_book_for_reverse({'title': '已反推完成书', 'filename': 'done_a.txt', 'text': sample_a})
    bid_a = imp_a['book']['id']
    res_a = lib.run_reverse_queue_book(bid_a)
    assert len(res_a['report_ids']) >= 1

    # Book B: imported to pending decomposition queue (in_use -> MUST be protected during mode='completed'!)
    imp_b = lib.import_book({'title': '排队待拆书', 'filename': 'queued_b.txt', 'text': sample_b}, queue_for_decomposition=True)
    bid_b = imp_b['id']

    # Plant an orphan TXT inside imports/
    orphan = lib.root / 'imports' / 'orphan_leftover.txt'
    orphan.write_text('残留测试文件' * 50, encoding='utf-8')

    st0 = lib.staging_storage_status()
    assert st0['reclaimable_count'] == 1
    assert st0['orphan_count'] == 1
    by_id = {b['id']: b for b in st0['books']}
    assert by_id[bid_a]['safe_to_clean'] is True
    assert by_id[bid_b]['safe_to_clean'] is False and by_id[bid_b]['in_use'] is True

    # 1. One-click clean completed books + orphans
    cleaned = lib.cleanup_staging_storage({'mode': 'completed'})
    assert cleaned['cleaned_books'] == 1
    assert cleaned['orphans_removed'] == 1
    assert cleaned['freed_bytes'] > 0
    assert not orphan.exists()

    # Book A TXT is purged, yet its detail & reverse report remain 100% intact; Book B TXT is untouched!
    det_a = lib.get_staging(bid_a, include_text=True)
    assert det_a['text_purged'] is True and det_a['text'] == ''
    assert lib.corpus_get_reverse_probe(res_a['report_ids'][0])['report']['id'] == res_a['report_ids'][0]
    assert lib.get_staging(bid_b, include_text=True)['text_purged'] is False

    # 2. Re-importing Book A automatically restores its TXT cache
    restored = lib.import_book({'title': '已反推完成书', 'filename': 'done_a.txt', 'text': sample_a})
    assert restored.get('restored') is True and restored.get('duplicate') is False
    assert lib.get_staging(bid_a, include_text=True)['text_purged'] is False

    # 3. Enabling auto_cleanup_done_txt automatically cleans TXT right after reverse probe completes
    lib.cleanup_staging_storage({'mode': 'settings_only', 'auto_cleanup_done_txt': True})
    imp_c = lib.import_book_for_reverse({'title': '自动清理验证书', 'filename': 'auto_c.txt', 'text': _sample_novel('石昊')})
    bid_c = imp_c['book']['id']
    res_c = lib.run_reverse_queue_book(bid_c)
    assert res_c['auto_cleaned_txt'] is True
    assert lib.get_staging(bid_c, include_text=True)['text_purged'] is True

    # 4. A decomp book that finished decomposition (`archived`) but has NOT extracted knowledge yet
    #    MUST be treated as `waiting_extract=True, in_use=True, safe_to_clean=False` (protected!),
    #    and only auto-clean AFTER `extract_book_knowledge` finishes!
    imp_d = lib.import_book({'title': '只拆完未更新资料书', 'filename': 'only_decomp.txt', 'text': _sample_novel('叶凡')}, queue_for_decomposition=True)
    bid_d = imp_d['id']
    with lib.connect() as conn:
        conn.execute("UPDATE staging_books SET status='archived', confirmed_types_json='[\"GENRE_XIANXIA\"]' WHERE id=?", (bid_d,))
    st_d = {b['id']: b for b in lib.staging_storage_status()['books']}[bid_d]
    assert st_d['waiting_extract'] is True
    assert st_d['in_use'] is True
    assert st_d['safe_to_clean'] is False
    # One-click completed cleanup must NOT delete bid_d yet (only previously restored completed book A is cleaned)!
    lib.cleanup_staging_storage({'mode': 'completed'})
    assert lib.get_staging(bid_d, include_text=True)['text_purged'] is False
    # Once knowledge extraction runs, auto_cleanup_done_txt cleans it immediately!
    ex_res = lib.extract_book_knowledge(bid_d, {'use_llm': False})
    assert ex_res['auto_cleaned_txt'] is True
    assert lib.get_staging(bid_d, include_text=True)['text_purged'] is True


def test_same_book_can_be_imported_into_both_decomp_and_reverse_warehouses_in_either_order(tmp_path: Path):
    lib = LibraryService(tmp_path / 'ws_dual_import')

    # Direction 1: Reverse warehouse FIRST -> then Decomposition warehouse
    txt1 = _sample_novel('韩立双仓')
    r1 = lib.import_book_for_reverse({'title': '先反推后拆解', 'filename': 'b1.txt', 'text': txt1})
    b1_id = r1['book']['id']
    assert r1['book']['queue_scope'] == 'reverse'
    assert r1['duplicate'] is False
    # Not yet in decomp warehouse (frontend filters queue_scope !== 'reverse')
    assert all(b['queue_scope'] == 'reverse' for b in lib.list_staging()['books'] if b['id'] == b1_id)

    # Now import the SAME book into Decomposition warehouse!
    d1 = lib.import_book({'title': '先反推后拆解', 'filename': 'b1.txt', 'text': txt1}, queue_for_decomposition=True)
    assert d1['id'] == b1_id
    assert d1['duplicate'] is False
    assert d1.get('added_to_queue') is True
    assert d1['queue_scope'] == 'both'
    assert d1['status'] == 'queued'
    # Re-importing into decomp warehouse a second time IS a genuine duplicate
    d1_dup = lib.import_book({'title': '先反推后拆解', 'filename': 'b1.txt', 'text': txt1}, queue_for_decomposition=True)
    assert d1_dup['duplicate'] is True

    # Direction 2: Decomposition warehouse FIRST -> then Reverse warehouse
    txt2 = _sample_novel('萧炎双仓')
    d2 = lib.import_book({'title': '先拆解后反推', 'filename': 'b2.txt', 'text': txt2}, queue_for_decomposition=True)
    b2_id = d2['id']
    assert d2['queue_scope'] == 'decomp'

    # Even if Book 2's TXT was manually purged before importing into Reverse warehouse,
    # it must restore TXT AND merge scope to 'both' (never drop 'decomp'!)
    lib.cleanup_staging_storage({'mode': 'book', 'book_id': b2_id, 'remove_record': False})
    assert lib.get_staging(b2_id, include_text=True)['text_purged'] is True

    r2 = lib.import_book_for_reverse({'title': '先拆解后反推', 'filename': 'b2.txt', 'text': txt2})
    assert r2['book']['id'] == b2_id
    assert r2['book']['queue_scope'] == 'both'
    assert r2['duplicate'] is False
    assert lib.get_staging(b2_id, include_text=True)['text_purged'] is False
    # Both books are present in reverse hub queue AND visible in decomp warehouse, sharing only 2 TXT files total!
    rev_ids = {q['book_id'] for q in lib.reverse_hub_state()['queue']}
    assert {b1_id, b2_id}.issubset(rev_ids)
    assert len(list((lib.root / 'imports').glob('*.txt'))) == 2


def test_background_tasks_non_blocking_across_reverse_extract_and_global_overview(tmp_path: Path):
    studio = StudioService(tmp_path / 'ws_bg', config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def req(method: str, path: str, body: dict | None = None):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=20)
        conn.request(
            method,
            path,
            json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None,
            {'Content-Type': 'application/json'} if body is not None else {},
        )
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        conn.close()
        return resp.status, json.loads(raw)

    def wait_bg(task_id: str):
        deadline = time.time() + 20
        while time.time() < deadline:
            st, data = req('GET', f'/api/background-tasks/{task_id}')
            assert st == 200
            if data['status'] in ('done', 'failed'):
                return data
            time.sleep(0.05)
        raise AssertionError(f'background task {task_id} timed out')

    try:
        st_imp, imp = req('POST', '/api/reverse-hub/import', {'title': '后台不中断验证', 'filename': 'bg.txt', 'text': _sample_novel('陈安')})
        assert st_imp == 201
        bid = imp['book']['id']

        # 1. Single-book reverse runs asynchronously (HTTP 202 immediate return!)
        st_r, r_init = req('POST', '/api/reverse-hub/run-book', {'book_id': bid, 'use_llm': False, 'background': True})
        assert st_r == 202 and r_init['async'] is True
        r_done = wait_bg(r_init['task']['id'])
        assert r_done['status'] == 'done', r_done
        assert r_done['result']['excerpts_tested'] >= 1

        # 2. Knowledge extraction runs asynchronously (HTTP 202 immediate return!)
        st_e, e_init = req('POST', f'/api/staging/{bid}/extract-knowledge', {'use_llm': False, 'background': True})
        assert st_e == 202 and e_init['async'] is True
        e_done = wait_bg(e_init['task']['id'])
        assert e_done['status'] == 'done', e_done

        # 3. Reverse optimize runs asynchronously (HTTP 202 immediate return!)
        st_o, o_init = req('POST', '/api/reverse-hub/optimize', {'require_cross_book': True, 'background': True})
        assert st_o == 202 and o_init['async'] is True
        o_done = wait_bg(o_init['task']['id'])
        assert o_done['status'] == 'done', o_done

        # 4. Global background tasks overview returns clean summary without errors
        st_ov, ov = req('GET', '/api/background-tasks')
        assert st_ov == 200
        assert len(ov['recent_tasks']) >= 3
        assert all(t['status'] == 'done' for t in ov['recent_tasks'][:3])

        # 5. Reverse-hub control (pause & reset) cleanly resets book to 'queued'
        st_rst, hub_after = req('POST', '/api/reverse-hub/control', {'book_id': bid, 'action': 'reset'})
        assert st_rst == 200
        q_item = next(q for q in hub_after['queue'] if q['book_id'] == bid)
        assert q_item['status'] == 'queued' and q_item['gaps_found'] == 0
        st_p, _ = req('POST', '/api/reverse-hub/control', {'book_id': bid, 'action': 'pause'})
        assert st_p == 200
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
