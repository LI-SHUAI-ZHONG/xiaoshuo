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
    assert res_both['ok'] is True and res_both['duplicate'] is True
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
