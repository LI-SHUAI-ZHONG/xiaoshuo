"""End-to-end alignment tests for Decomposition, Knowledge Base, and Reverse Hub
against the Five-Layer Fixed Combo Taxonomy (`channel + up to 3 atomic types + fixed multi-trope combo`).
"""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import threading
import time
from types import SimpleNamespace
from typing import Any

from nw.llm.base import GenResult
from nw.studio.api import StudioService
from nw.studio.auto_pipeline import list_reverse_issue_warehouse
from nw.studio.combo_taxonomy import (
    classify_combo_from_decomposition,
    get_combo_bound_assets,
    normalize_combo_spec,
)
from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
from nw.studio.library import LibraryService
from nw.studio.reverse_probe import promote_reverse_gap_to_technique, run_reverse_probe
from nw.studio.server import create_studio_server


def test_classify_combo_from_decomposed_materials_enforces_fixed_taxonomy_and_firewalls() -> None:
    # 1. Decomposed female palace/rebirth/merchant observations override vague filename & reject fake/cross-channel tropes
    res = classify_combo_from_decomposition(
        title='book_01',
        content='她回到侯府后院，掌管家权、查账翻身，顺手整治恶毒姨娘与庶妹。',
        all_obs=[
            {
                'title': '侯府后院查账夺权法',
                'what_happened': '重生嫡女盘点铺子账本，反手压制偏心主母与庶妹。',
                'reusable_pattern': '用具体银钱亏空与宅斗规矩反杀，开商铺积累独立底气。',
                'function_effect': '强化大女主宅斗虐渣与经商致富爽感。',
            },
        ],
        synthesis={
            'book_overview': {'mainline': '女频古代侯府重生嫡女宅斗虐渣、开铺经商掌权'},
            'inferred_combo': {
                'channel': 'female',
                'main_type': 'AT_GUDAI',
                # Mix valid sub-types (AT_CHONGSHENG, AT_YANQING) with conflicting AT_DUSHI
                'sub_types': ['AT_CHONGSHENG', 'AT_DUSHI', 'AT_YANQING'],
                # Mix valid female fixed tropes with cross-channel male trope TR_FANREN and invented fake name
                'tropes': ['宅斗流', 'TR_JINGSHANG', 'TR_FANREN', '瞎起流派名'],
                'reason': '依据拆解出的侯府宅斗与商铺经商观察判定。',
            },
        },
    )
    cp = res['combo_profile']
    assert res['source'] == 'llm_plus_decomposed'
    assert cp['channel'] == 'female'
    assert cp['main_type'] == 'AT_GUDAI'
    assert 'AT_DUSHI' not in cp['sub_types']
    assert 'AT_CHONGSHENG' in cp['sub_types']
    assert {'TR_ZHAIDOU', 'TR_JINGSHANG'} <= set(cp['tropes'])
    assert 'TR_FANREN' not in cp['tropes']

    # 2. Pure deterministic classification from decomposed materials when LLM didn't return inferred_combo
    res2 = classify_combo_from_decomposition(
        title='sample_unknown',
        content='林风站在山门外，掏出两块下品灵石打听坊市筑基丹的消息。',
        all_obs=[
            {
                'title': '伪灵根凡人宗门苟道发育法',
                'what_happened': '资质平庸的底层外门弟子隐藏底牌，在修仙宗门里步步逆袭筑基。',
                'reusable_pattern': '低阶灵根谨慎藏拙、靠丹药灵石资源差翻盘。',
                'function_effect': '立住男频仙侠凡人流与苟道流核心预期。',
            },
        ],
        synthesis={'book_overview': {'mainline': '男频修仙凡人隐忍发育逆袭'}},
    )
    cp2 = res2['combo_profile']
    assert cp2['channel'] == 'male'
    assert cp2['main_type'] == 'AT_XIANXIA'
    assert 'AT_YOUXI' not in cp2['sub_types']  # craft terms like 副本 must NEVER trigger 游戏!
    assert any(t in cp2['tropes'] for t in ('TR_FANREN', 'TR_GOUDAO', 'TR_NIXI'))


def test_decomposition_phase3_binds_all_assets_to_exact_combo_with_zero_orphans(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    lib = LibraryService(tmp_path / 'ws_decomp_full')
    sample_text = (
        '第一章 青石山门\n'
        '韩青攥着那块泛黄的下品灵石坐在外门杂役院的青石阶上，四灵根资质平平的他处处受制。\n'
        '戒律堂执事冷眼瞥了他一眼：“筑基无望的伪灵根散修，乖乖去照看灵药田吧，别惦记宗门大比。”\n'
        '韩青垂眸不语，袖中却早已藏好从坊市旧摊淘来的残缺丹方与小瓶灵液，决心隐忍发育、步步逆袭。\n'
    )
    book = lib.import_book({'title': '青石问道传', 'filename': 'qingshi.txt', 'text': sample_text}, queue_for_decomposition=True)
    assert book['combo_id'] == ''

    saw_combo_taxonomy = {'ok': False}

    class FullAssetDecompProvider:
        name = 'fake'

        def __init__(self) -> None:
            self.n = 0

        def generate(self, messages: list[dict[str, str]], **_params: Any) -> GenResult:
            self.n += 1
            payload = json.loads(messages[-1]['content'])
            if 'source_text' in payload:
                return GenResult(json.dumps({
                    'chapter_summary': '凡人外门弟子受压隐忍、暗藏丹方逆袭筑基',
                    'key_characters': [{'name': '韩青', 'role': '外门主角', 'quote': '韩青垂眸不语，袖中却早已藏好从坊市旧摊淘来的残缺丹方与小瓶灵液'}],
                    'observations': [{
                        'track': 'genre_world_rules',
                        'craft_dimension': 'progression_economy',
                        'scope': 'genre_specific',
                        'title': '低阶灵根资源卡脖子与隐秘副业破局法',
                        'what_happened': '外门杂役被执事以伪灵根打压，却暗藏坊市残缺丹方积攒灵石筹码。',
                        'function_effect': '建立凡人修仙资源稀缺压迫与冷静逆袭预期。',
                        'reusable_pattern': '主角受限于低阶灵根与门派压榨，凭隐蔽丹药/灵石差价暗中发育破局。',
                        'boundary': '适用于男频仙侠凡人逆袭流。',
                        'quotes': ['戒律堂执事冷眼瞥了他一眼：“筑基无望的伪灵根散修，乖乖去照看灵药田吧，别惦记宗门大比。”'],
                    }],
                    'atlas_archetypes': [{
                        'role_function': 'low_tier_antagonist',
                        'title': '看人下菜碟的外门戒律执事',
                        'self_tier': '外门中层执事',
                        'gender_profile': '冷厉世故',
                        'vs_superior': '唯命是从、抢先表忠',
                        'vs_peer': '利益交换、笑面防备',
                        'vs_subordinate': '拿灵根资质与杂役份额随意拿捏',
                        'leverage_root': '掌握外门考核与药田分派实权',
                        'shift_trigger_and_action': '见主角拿出内门长老亲赐玉牌后冷笑僵在半空、改口尊称师弟',
                        'relation_chain_hint': '依附内门堂主、打压无靠山杂役',
                    }],
                    'attitude_expressions': [{
                        'lineage': 'cold_pressure',
                        'name': '拿资质门规轻描淡写定生死态',
                        'trigger_cognition': '认定对方只是无背景伪灵根杂役',
                        'perceived_tier_scope': '视对方为底层杂役',
                        'keywords': ['伪灵根', '药田', '大比'],
                        'dialogue_channel': '不用高声呵斥，只淡淡点破资质与去处，把人一笔划出晋升名单。',
                        'action_channel': '眼皮不抬，指尖轻敲名册边缘便转头处理下一件事。',
                        'behavior_channel': '直接将最苦差事派下，不给申辩余地。',
                        'inner_channel': '料定这等小人物翻不起浪，省得多费口舌。',
                    }],
                    'expression_contrasts': [{
                        'category': 'inner_vs_outer',
                        'title': '垂眸藏锋代替内心怒吼',
                        'persona_tags': ['底层隐忍主角'],
                        'before_ai': '他心里愤怒极了，暗暗发誓一定要让执事付出代价。',
                        'after_craft': '他垂眸应了声是，指节却隔着破旧衣袖悄悄抵紧了那枚温热的残缺玉简。',
                        'why_better': '用细微触觉动作外化隐忍与底牌，避免直白口号。',
                    }],
                }, ensure_ascii=False), 'complete', {'total_tokens': 120}, f'd-e-{self.n}', {})

            if 'combo_taxonomy' in payload and 'fixed_tropes' in payload['combo_taxonomy']:
                saw_combo_taxonomy['ok'] = True
            return GenResult(json.dumps({
                'book_overview': {
                    'central_question': '伪灵根底层散修如何隐忍破局筑基',
                    'mainline': '靠丹药资源差与谨慎藏拙步步逆袭',
                    'character_arcs': '外冷内慎、不露底牌',
                    'information_payoffs': '暗藏丹方与灵液底牌',
                    'structure': '压迫起势→隐忍积蓄→反杀翻盘',
                },
                'methods': [{
                    'track': 'genre_world_rules',
                    'task': 'world_rules',
                    'scope': 'genre_specific',
                    'title': '灵根资质分级与宗门资源封锁规则设计法',
                    'obs_ids': ['O001'],
                    'applicability': ['男频仙侠凡人逆袭流世界规则设计'],
                    'non_applicability': ['开局满级无敌流'],
                    'operation': '将资质分级直接挂钩宗门考核与资源配额，逼迫主角绕开常规路径寻找稀缺丹药筹码。',
                    'output_desc': '含资源封锁规则与破局路径的世界规则卡',
                    'acceptance_check': '正文主角受压时体现制度性资源门槛。',
                    'evidence_required': '正文出现具体灵石/考核门槛对白。',
                }],
                'inferred_combo': {
                    'channel': 'male',
                    'main_type': 'AT_XIANXIA',
                    'sub_types': ['AT_GUDIAN_XX'],
                    'tropes': ['TR_FANREN', 'TR_NIXI'],
                    'reason': '依据拆解出的灵根压迫、外门药田与凡人隐忍逆袭观察精准判定。',
                },
                'genre_concepts': {
                    'item_mechanics': ['下品灵石与残缺丹方：修仙底层散修换取修为的核心稀缺资源。'],
                    'power_factions': ['外门杂役院与戒律堂：按灵根与考核分配资源的宗门阶梯。'],
                },
            }, ensure_ascii=False), 'complete', {'total_tokens': 140}, f'd-s-{self.n}', {})

    cfg = SimpleNamespace(provider='openai_compat', model='test', base_url='', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, FullAssetDecompProvider()))

    job = lib.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {'extent': 'complete', 'note': '全资产精准组合绑定验证', 'sample_count': 1, 'auto_approve': True, 'max_calls': 8},
    })
    deadline = time.time() + 15
    done = None
    while time.time() < deadline:
        done = lib.get_corpus_job(book['id'], job['id'])
        if done['status'] in ('completed', 'failed', 'paused', 'cancelled'):
            break
        time.sleep(0.05)
    assert done and done['status'] == 'completed', done
    assert saw_combo_taxonomy['ok'] is True

    refreshed = lib.get_staging(book['id'], include_text=False)
    cid = refreshed['combo_id']
    assert cid.startswith('cm_')
    assert refreshed['combo_profile']['channel'] == 'male'
    assert refreshed['combo_profile']['main_type'] == 'AT_XIANXIA'
    assert refreshed['combo_profile']['sub_types'] == ['AT_GUDIAN_XX']
    assert set(refreshed['combo_profile']['tropes']) == {'TR_FANREN', 'TR_NIXI'}

    # Verify ZERO orphan assets across ALL produced tables and combo-scoped concepts exist!
    with lib.connect() as conn:
        for tbl in (
            'production_methods',
            'craft_fingerprints',
            'craft_technique_cards',
            'character_atlas_entries',
            'attitude_expression_cards',
            'expression_craft_cards',
            'book_deconstruct_artifacts',
        ):
            orphans = conn.execute(
                f"SELECT count(*) FROM {tbl} WHERE (combo_id='' OR combo_id IS NULL)"
                + (" AND source_kind='targeted_decomp'" if tbl in ('craft_technique_cards', 'character_atlas_entries', 'attitude_expression_cards', 'expression_craft_cards') else ''),
            ).fetchone()[0]
            assert orphans == 0, f'Found {orphans} orphan rows in {tbl}!'

        # Verify zero SUB_* rows polluted type_kb!
        sub_rows = conn.execute("SELECT type_id FROM type_kb WHERE type_id LIKE 'SUB_%'").fetchall()
        assert sub_rows == []

        assets = get_combo_bound_assets(conn, cid, include_items=True)
        assert assets['method_count'] >= 1
        assert assets['technique_count'] >= 1
        assert assets['atlas_count'] >= 1
        assert assets['attitude_count'] >= 1
        assert assets['expression_count'] >= 1
        assert assets['fingerprint_count'] >= 1
        assert assets['concept_count'] >= 1
        assert assets['concept_knowledge']['has_concepts'] is True

    # Breakdown must show combo_profile + inferred_combo + strict combo-scoped atlas/attitudes/concepts
    bd = lib.book_deconstruct_breakdown(book['id'])
    assert bd['combo_profile']['id'] == cid
    assert bd['inferred_combo'] and bd['inferred_combo']['active_combo_id'] == cid
    sec_map = {s['key']: s for s in bd['sections']}
    assert sec_map['atlas']['count'] >= 1
    assert sec_map['attitudes']['count'] >= 1
    assert sec_map['expressions']['count'] >= 1
    assert sec_map['concepts']['count'] >= 1

    # Push staging warehouse must return affected_combos and never pollute SUB_* in type_kb
    pushed = lib.push_staging_warehouse(warehouse='decomp', book_id=book['id'])
    assert pushed['pushed_count'] == 1
    assert any(c['id'] == cid for c in pushed['affected_combos'])
    with lib.connect() as conn:
        assert conn.execute("SELECT count(*) FROM type_kb WHERE type_id LIKE 'SUB_%'").fetchone()[0] == 0


def test_kb_filters_and_reverse_hub_end_to_end_combo_isolation(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws_kb_rev', config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    lib = server.library
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def req(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=15)
        headers = {'Content-Type': 'application/json'} if body is not None else {}
        conn.request(method, path, json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None, headers)
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        conn.close()
        return resp.status, json.loads(raw)

    try:
        male_text = (
            '第一章 山门试炼\n'
            + ('韩青抬手亮出外门青铜旧牌，执事验过灵根印记后脸色微僵，收起轻蔑态度连忙让出灵石与丹药份例。\n' * 15)
            + '\n第二章 坊市暗流\n'
            + ('散修在青石坊市暗中盘点灵石账目，靠伪装修为与冷静算计逼退筑基期窥探者，步步逆袭修仙。\n' * 15)
        )
        female_text = (
            '第一章 侯府归来\n'
            + ('她重生回到侯府后院，翻出恶毒姨娘与庶妹贪墨嫁妆的旧账本，当着老夫人面一页页拍在案上虐渣夺权。\n' * 15)
            + '\n第二章 开铺立业\n'
            + ('嫡女接管京城三间绸缎铺子，以精准账目与宫廷人脉反制侯府偏心长辈，宅斗经商双线翻盘。\n' * 15)
        )

        # Import both into reverse hub WITHOUT pre-setting combos
        imp_m = lib.import_book_for_reverse({'title': '凡人仙门逆袭', 'filename': 'm_rev.txt', 'text': male_text})
        imp_f = lib.import_book_for_reverse({'title': '嫡女重生宅斗经商', 'filename': 'f_rev.txt', 'text': female_text})
        bid_m, bid_f = imp_m['book']['id'], imp_f['book']['id']

        # Running reverse queue MUST auto-detect & bind distinct male vs female 5-layer combos!
        res_m = lib.run_reverse_queue_book(bid_m, use_llm=False, max_excerpts=1)
        res_f = lib.run_reverse_queue_book(bid_f, use_llm=False, max_excerpts=1)
        cid_m = res_m['combo_id']
        cid_f = res_f['combo_id']
        assert cid_m.startswith('cm_') and cid_f.startswith('cm_') and cid_m != cid_f
        assert res_m['combo_profile']['channel'] == 'male'
        assert res_f['combo_profile']['channel'] == 'female'

        # Verify reverse reports stored exact combo_id & combo_label AND audited strictly by combo_id!
        rep_m = lib.corpus_get_reverse_probe(res_m['report_ids'][0])['report']
        rep_f = lib.corpus_get_reverse_probe(res_f['report_ids'][0])['report']
        assert rep_m['combo_id'] == cid_m and rep_m['combo_label'] == res_m['combo_profile']['label']
        assert rep_f['combo_id'] == cid_f and rep_f['combo_label'] == res_f['combo_profile']['label']
        assert cid_m in (rep_m['plumbing_audit']['replicability_audit']['pillar_coverage'] or {})
        assert cid_f in (rep_f['plumbing_audit']['replicability_audit']['pillar_coverage'] or {})

        # Verify reverse issue warehouse clusters are isolated by combo_id and enriched with combo_label & combo_channel!
        with lib.connect() as conn:
            wh = list_reverse_issue_warehouse(conn)
        all_clusters = [c for b in wh['buckets'] for c in b['items']]
        m_clusters = [c for c in all_clusters if c['combo_id'] == cid_m]
        f_clusters = [c for c in all_clusters if c['combo_id'] == cid_f]
        assert m_clusters and f_clusters
        assert all(c['combo_channel'] == 'male' and c['combo_label'] for c in m_clusters)
        assert all(c['combo_channel'] == 'female' and c['combo_label'] for c in f_clusters)

        # Promote a gap directly from male report -> MUST carry cid_m and NEVER leak into cid_f!
        kb_gap_idx = next(g['index'] for g in rep_m['gaps'] if g.get('promotable_technique'))
        with lib.connect() as conn:
            prom = promote_reverse_gap_to_technique(conn, rep_m['id'], gap_index=kb_gap_idx)
        assert prom['technique']['combo_id'] == cid_m

        # Also test all 4 manual KB card saves & HTTP combo_id filter isolation!
        lib.corpus_save_expression_card({
            'category': 'dialogue_craft',
            'title': '男频仙侠专属用词卡',
            'before_ai': '他很生气。',
            'after_craft': '他袖口微沉，指尖在剑柄青穗上轻轻一扣。',
            'why_better': '以动作藏锋代替直白情绪标签',
            'combo_id': cid_m,
        })
        lib.corpus_save_atlas_entry({
            'role_function': 'core_antagonist',
            'title': '女频侯府笑面主母',
            'self_tier': '侯府当家主母',
            'leverage_root': '执掌中馈对牌与族中名分',
            'shift_trigger_and_action': '见账本实证呈给老夫人时端茶手一颤',
            'combo_id': cid_f,
        })
        lib.corpus_save_attitude_card({
            'lineage': 'cold_pressure',
            'name': '女频后院绵里藏针敲打态',
            'trigger_cognition': '料定庶女不敢当众顶撞',
            'dialogue_channel': '笑着夸赞懂事，话尾却点出月例账册差额。',
            'action_channel': '拨弄佛珠不看对方正眼。',
            'behavior_channel': '借规矩克扣份例。',
            'inner_channel': '稳稳立住主母威严。',
            'combo_id': cid_f,
        })

        # HTTP KB endpoints strictly respect ?combo_id=... with zero cross-channel bleed!
        st_tm, d_tm = req('GET', f'/api/corpus/techniques?combo_id={cid_m}')
        st_tf, d_tf = req('GET', f'/api/corpus/techniques?combo_id={cid_f}')
        assert st_tm == 200 and st_tf == 200
        assert any(t['id'] == prom['technique']['id'] for t in d_tm['techniques'])
        assert not any(t['id'] == prom['technique']['id'] for t in d_tf['techniques'])

        st_em, d_em = req('GET', f'/api/corpus/expression-craft?combo_id={cid_m}')
        st_ef, d_ef = req('GET', f'/api/corpus/expression-craft?combo_id={cid_f}')
        assert st_em == 200 and st_ef == 200
        assert any(c['title'] == '男频仙侠专属用词卡' for c in d_em['cards'])
        assert d_ef['cards'] == []

        st_am, d_am = req('GET', f'/api/corpus/character-atlas?combo_id={cid_m}')
        st_af, d_af = req('GET', f'/api/corpus/character-atlas?combo_id={cid_f}')
        assert st_am == 200 and st_af == 200
        assert d_am['entries'] == [] and d_am['attitudes'] == []
        assert any(e['title'] == '女频侯府笑面主母' for e in d_af['entries'])
        assert any(a['name'] == '女频后院绵里藏针敲打态' for a in d_af['attitudes'])

        # Apply-all reverse clusters returns affected_combos & keeps type_kb clean of SUB_*
        apply_res = lib.apply_all_reverse_clusters(include_single_book_assets=True, purge_applied=True)
        assert apply_res['applied_count'] >= 2
        affected_ids = {c['id'] for c in apply_res['affected_combos']}
        assert cid_m in affected_ids and cid_f in affected_ids
        with lib.connect() as conn:
            assert conn.execute("SELECT count(*) FROM type_kb WHERE type_id LIKE 'SUB_%'").fetchone()[0] == 0
            # Verify historical reverse_gap_reports were compacted once clusters were applied & purged!
            raw_excerpts_left = conn.execute(
                "SELECT count(*) FROM reverse_gap_reports WHERE length(excerpt_text) > 0 OR blueprint_json != '{}'"
            ).fetchone()[0]
            assert raw_excerpts_left == 0
    finally:
        server.shutdown()
        server.server_close()


def test_slim_git_snapshot_excludes_debug_bloat_and_is_deterministic(tmp_path: Path) -> None:
    from nw.studio import repository_data as rdata

    ws = tmp_path / 'ws_slim'
    lib = LibraryService(ws)
    book = lib.import_book({
        'title': '凡人修仙传测试',
        'filename': 'fanren.txt',
        'text': '第一章 山村\n' + ('韩立四灵根在七玄门低调收集灵石筑基逆袭。\n' * 30),
    }, queue_for_decomposition=True)
    lib.ensure_book_combo(book['id'])

    # Plant bulky transient junk: corpus_calls disk files, corpus_calls DB rows, cancelled job, radar cache, completed job bulky state
    calls_dir = lib.root / 'corpus_calls' / 'job_dead_1'
    calls_dir.mkdir(parents=True, exist_ok=True)
    (calls_dir / '00001.output.json').write_text('{"raw":"' + ('x' * 60000) + '"}', encoding='utf-8')
    with lib.connect() as conn:
        conn.execute(
            "INSERT INTO corpus_jobs(id, book_id, kind, status, control, phase, source_sha256, base_version, options_json, runtime_json, state_json, error, original_book_status, created_at, updated_at) "
            "VALUES('job_dead_1', ?, 'targeted', 'cancelled', '', 'extract', 'sha_dead', 0, '{}', '{}', ?, '', 'queued', '2026-01-01', '2026-01-01')",
            (book['id'], json.dumps({'extracted': [{'big': 'y' * 80000}], 'spans': [1, 2, 3]})),
        )
        conn.execute(
            "INSERT INTO corpus_jobs(id, book_id, kind, status, control, phase, source_sha256, base_version, options_json, runtime_json, state_json, error, original_book_status, created_at, updated_at) "
            "VALUES('job_done_1', ?, 'targeted', 'completed', '', 'publish', 'sha_done', 0, '{}', '{}', ?, '', 'archived', '2026-01-01', '2026-01-01')",
            (book['id'], json.dumps({
                'inferred_combo': {'reason': '凡人修仙'},
                'covered_chapters': 10,
                'extracted': [{'huge_raw': 'z' * 80000}],
                'document': {'units': ['u' * 20000]},
            })),
        )
        conn.execute(
            "INSERT INTO corpus_calls(job_id, seq, call_key, phase, status, request_sha256, input_path, output_path, result_json, error, created_at, updated_at) "
            "VALUES('job_dead_1', 1, 'k1', 'extract', 'ok', 'sha', 'in', 'out', ?, '', '2026-01-01', '2026-01-01')",
            ('{"dump":"' + ('w' * 80000) + '"}',),
        )
        conn.execute(
            "INSERT OR IGNORE INTO chart_snapshots(id, platform, platform_name, list_name, source_mode, source_url, captured_date, entry_count, quality_status, quality_notes_json, signature_sha256, meta_json, created_at) "
            "VALUES('cs1', 'qidian', '起点', '畅销榜', 'live', '', '2026-01-01', 1, 'ok', '[]', 'sig', '{}', '2026-01-01')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO chart_entries(id, snapshot_id, rank, title, author, genre_raw, mapped_type_ids_json, status_text, words, metric_name, metric_value, metrics_json, tags_json, desc_text, book_url, book_key, extra_json) "
            "VALUES('ce1', 'cs1', 1, '榜单书', '作者', '仙侠', '[]', '连载', 100000, '月票', 1000, '{}', '[]', ?, '', 'k1', '{}')",
            ('简介' * 5000,),
        )

    snap_dir = tmp_path / 'git-runtime'
    snap1 = rdata.snapshot(ws, snap_dir)
    snap2 = rdata.snapshot(ws, snap_dir)
    # 1. Byte-for-byte deterministic across repeated snapshots!
    assert snap1['changed'] is True
    assert snap2['changed'] is False
    assert snap1['content_sha256'] == snap2['content_sha256']

    # 2. Zero imports/*.txt and zero corpus_calls/* disk files in manifest!
    paths = [e['path'] for e in snap1['entries']]
    assert not any('/imports/' in p for p in paths)
    assert not any('/corpus_calls/' in p for p in paths)
    assert 'library/library.db' in paths

    # 3. Restore to a clean target and verify transient bloat is gone while real combo & book assets survive 100%!
    restored_ws = tmp_path / 'restored_ws'
    restored_ws.mkdir()
    rdata.restore(snap_dir, restored_ws)
    restored_lib = LibraryService(restored_ws)
    with restored_lib.connect() as conn:
        assert conn.execute('SELECT count(*) FROM corpus_calls').fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM corpus_jobs WHERE status='cancelled'").fetchone()[0] == 0
        assert conn.execute('SELECT count(*) FROM chart_entries').fetchone()[0] == 0
        done_st = json.loads(conn.execute("SELECT state_json FROM corpus_jobs WHERE id='job_done_1'").fetchone()[0])
        assert done_st.get('covered_chapters') == 10
        assert done_st.get('inferred_combo') == {'reason': '凡人修仙'}
        assert 'extracted' not in done_st and 'document' not in done_st
        # Real staging book + combo profile are 100% preserved!
        assert conn.execute('SELECT count(*) FROM staging_books').fetchone()[0] == 1
        assert conn.execute('SELECT count(*) FROM combo_profiles').fetchone()[0] >= 1
