"""Regression tests for Five-Layer Cascading Combo Taxonomy & Strict Exact-Match Isolation."""
from __future__ import annotations

import json
from pathlib import Path
import threading
import urllib.request
import urllib.error

import pytest

from nw.project_card import project_card_reference, reference_combo_id, save_project_card
from nw.production_methods.sources import step_deconstruct_references, step_method_references
from nw.store import Store
from nw.studio.auto_pipeline import (
    apply_cluster_fix,
    ingest_probe_report_into_clusters,
    optimize_and_verify_clusters,
)
from nw.studio.character_atlas import (
    select_atlas_for_planning,
    select_attitudes_for_scene,
    upsert_atlas_entry,
    upsert_attitude_card,
)
from nw.studio.combo_taxonomy import (
    ATOMIC_TYPES,
    TROPES,
    detect_book_combo,
    ensure_combo_tables,
    filter_sub_types,
    filter_tropes_and_combos,
    get_combo_bound_assets,
    normalize_combo_spec,
)
from nw.studio.corpus_audit import list_craft_technique_cards, upsert_craft_technique_card
from nw.studio.expression_craft import select_expression_craft_for_scene, upsert_expression_craft_card
from nw.studio.api import StudioService
from nw.studio.library import LibraryService
from nw.studio.production_inputs import freeze_wizard
from nw.studio.server import create_studio_server
from nw.verified_excerpts import (
    build_writer_verified_excerpts_packet,
    extract_and_verify_corpus_excerpt,
    save_verified_excerpt,
)


def test_pure_atomic_three_layer_stacking_and_exclusions() -> None:
    # 1. Zero invented compound type names or non-standard made-up trope names
    names = {t['name'] for t in ATOMIC_TYPES}
    assert '奇幻都市' not in names
    assert {'言情', '都市', '奇幻', '玄幻', '仙侠', '穿越', '重生', '古代', '战争', '系统'} <= names

    trope_names = {t['name'] for t in TROPES}
    assert not ({'万人迷', '双强拉扯', '打脸装逼', '甜宠拉扯', '铁血战争'} & trope_names)
    assert {'升级流', '凡人流', '逆袭流', '废柴流', '种田流', '家族流', '宗门流', '系统流', '团宠流', '大女主', '宅斗流', '宫斗流', '马甲流', '虐渣流', '甜宠流', '萌宝流'} <= trope_names
    assert all(t.get('desc') and t.get('cues') for t in TROPES)

    # 2. Pure 3-layer atomic stacking: 女频 › 言情 + 都市 + 奇幻 › 大女主 / 团宠流
    sub1_ids = {t['id'] for t in filter_sub_types('female', 'AT_YANQING', [])}
    assert 'AT_DUSHI' in sub1_ids
    sub2_ids = {t['id'] for t in filter_sub_types('female', 'AT_YANQING', ['AT_DUSHI'])}
    assert 'AT_QIHUAN' in sub2_ids
    # Selecting 都市 must exclude 古代 & 宫廷 & 异世大陆!
    assert 'AT_GUDAI' not in sub2_ids
    assert 'AT_GONGTING' not in sub2_ids
    assert 'AT_YISHI' not in sub2_ids

    # 3. Cascading exclusions on 古代: excludes 都市 / 赛博朋克 / 职场 / 电竞
    gd_subs = {t['id'] for t in filter_sub_types('male', 'AT_GUDAI', [])}
    assert {'AT_CHUANYUE', 'AT_ZHANZHENG', 'AT_JIAKONG'} <= gd_subs
    assert not ({'AT_DUSHI', 'AT_SAIBO', 'AT_ZHICHANG', 'AT_DIANJING'} & gd_subs)

    # 4. Hard channel isolation on fixed tropes
    male_tropes = {t['id'] for t in filter_tropes_and_combos('male', 'AT_XUANHUAN', ['AT_YISHI'])['eligible_tropes']}
    assert {'TR_SHENGJI', 'TR_NIXI', 'TR_JIAZU'} <= male_tropes
    assert not ({'TR_DANVZHU', 'TR_TUANCHONG', 'TR_ZHAIDOU', 'TR_GONGDOU'} & male_tropes)

    female_tropes = {t['id'] for t in filter_tropes_and_combos('female', 'AT_YANQING', ['AT_DUSHI', 'AT_QIHUAN'])['eligible_tropes']}
    assert {'TR_DANVZHU', 'TR_TUANCHONG', 'TR_TIANCHONG', 'TR_MAJIA'} <= female_tropes
    assert not ({'TR_FANREN', 'TR_GOUDAO', 'TR_ZHENGBA', 'TR_SHENHAO'} & female_tropes)

    # 5. Cross-channel invalid trope rejected at validation boundary
    with pytest.raises(ValueError, match='不适用于男频'):
        normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XUANHUAN', 'sub_types': [], 'tropes': ['TR_DANVZHU']})

    # 6. Auto-detector distinguishes male Xianxia vs female Ancient Palace cleanly
    d_male = detect_book_combo('凡人修仙传', '韩立出身山村，四灵根资质平平，在七玄门靠谨慎保命、收集灵石丹药炼气筑基一步步逆袭修仙。')
    assert d_male['channel'] == 'male'
    assert d_male['main_type'] == 'AT_XIANXIA'
    assert 'TR_FANREN' in d_male['tropes']

    d_fem = detect_book_combo('嫡女重生宅斗经商记', '她重生回侯府后院，手撕恶毒姨娘与庶妹，掌管家权、开铺子经商赚钱虐渣。')
    assert d_fem['channel'] == 'female'
    assert any(t in d_fem['tropes'] for t in ('TR_ZHAIDOU', 'TR_JINGSHANG', 'TR_NUEZHA'))


def test_order_independent_canonical_combo_id() -> None:
    a = normalize_combo_spec({
        'channel': 'female',
        'main_type': 'AT_YANQING',
        'sub_types': ['AT_DUSHI', 'AT_QIHUAN'],
        'tropes': ['TR_DANVZHU', 'TR_TUANCHONG'],
    })
    b = normalize_combo_spec({
        'channel': 'female',
        'main_type': 'AT_YANQING',
        'sub_types': ['AT_QIHUAN', 'AT_DUSHI'],
        'tropes': ['TR_TUANCHONG', 'TR_DANVZHU'],
    })
    assert a['id'] == b['id']
    assert a['label'] == b['label']
    assert a['id'].startswith('cm_')

    # Male vs female with identical types & tropes MUST get distinct combo_ids!
    m = normalize_combo_spec({
        'channel': 'male',
        'main_type': 'AT_XUANHUAN',
        'sub_types': ['AT_YISHI'],
        'tropes': ['TR_JIAZU', 'TR_SHENGJI'],
    })
    f = normalize_combo_spec({
        'channel': 'female',
        'main_type': 'AT_XUANHUAN',
        'sub_types': ['AT_YISHI'],
        'tropes': ['TR_JIAZU', 'TR_SHENGJI'],
    })
    assert m['id'] != f['id']


def test_strict_zero_borrowing_across_all_six_step_recall_paths(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path)
    combo_a = normalize_combo_spec({
        'channel': 'male',
        'main_type': 'AT_XUANHUAN',
        'sub_types': ['AT_YISHI'],
        'tropes': ['TR_JIAZU', 'TR_SHENGJI'],
    })
    combo_sibling = normalize_combo_spec({
        'channel': 'male',
        'main_type': 'AT_XUANHUAN',
        'sub_types': ['AT_YISHI'],
        'tropes': ['TR_SHENGJI', 'TR_NIXI'],
    })
    combo_female = normalize_combo_spec({
        'channel': 'female',
        'main_type': 'AT_XUANHUAN',
        'sub_types': ['AT_YISHI'],
        'tropes': ['TR_JIAZU', 'TR_SHENGJI'],
    })
    cid_a = combo_a['id']
    cid_sib = combo_sibling['id']
    cid_fem = combo_female['id']

    # Populate Combo A with one of every asset category
    with lib.connect() as conn:
        ensure_combo_tables(conn)
        upsert_craft_technique_card(
            conn,
            title='家族考核压迫起势',
            pattern_text='开篇先亮族内灵石配额断供账本，逼主角当场拿实力换配额，不靠旁白交代背景。',
            genre_tags=['GENRE_XUANHUAN'],
            target_steps=['draft_chapter', 'chapter_card'],
            craft_dimension='pacing_hook',
            scene_slot='confrontation',
            usage_mode='write_technique',
            source_kind='manual',
            source_id='test:a1',
            combo_id=cid_a,
        )
        upsert_atlas_entry(conn, {
            'role_function': 'mentor_elder',
            'title': '算盘精明的庶务族老',
            'genre_tags': ['GENRE_XUANHUAN'],
            'leverage_root': '掌握宗族月例丹药发放权与药田签押账本',
            'shift_trigger_and_action': '见到主角炼成聚灵阵后当场合账起身让座',
            'combo_id': cid_a,
            'source_kind': 'reverse_verified_fix',
        })
        upsert_attitude_card(conn, {
            'lineage': 'probing_game',
            'name': '查账试探式冷压',
            'genre_tags': ['GENRE_XUANHUAN'],
            'keywords': ['查账', '配额', '试探'],
            'dialogue_channel': '不提名字，只把旧账本推到桌沿问缺口怎么补',
            'action_channel': '指节轻敲账册封皮，目光不离对方手腕',
            'combo_id': cid_a,
            'source_kind': 'reverse_verified_fix',
        })
        upsert_expression_craft_card(
            conn,
            category='dialogue_craft',
            title='用账面缺口替代直白嘲讽',
            before_ai='族老嘲讽他天赋太差，配不上家族资源。',
            after_craft='族老拿朱笔在三两灵砂上画了道红杠，抬眼看他：“上季的账还没平，这季的丹药先缓一缓。”',
            why_better='具体物件和账目裁决直接体现压迫感。',
            genre_tags=['GENRE_XUANHUAN'],
            source_kind='reverse_verified_fix',
            source_id='test:e1',
            combo_id=cid_a,
        )
        sample_prose = (
            '厅内铜炉里的沉香烧到半截，管事把账册往桌沿推了半寸。“上个月外院欠的那批玄铁还没补齐，”'
            '他抬眼瞥了少年一眼，“今儿领月例，先扣三成。”少年没接话，只将腰间布袋解下倒在青石案上，'
            '三块带着暗纹的矿石滚出半尺，撞得茶盏叮当一响。管事伸向算盘的手顿在半空，脸色缓了半分。'
        )
        ex = extract_and_verify_corpus_excerpt(
            sample_prose,
            0,
            len(sample_prose),
            book_id='book_a',
            chapter_index=1,
            type_tags=['GENRE_XUANHUAN'],
            scene_function='confrontation',
            min_chars=80,
        )
        if ex['passed']:
            save_verified_excerpt(conn, ex, combo_id=cid_a)

        # The production reader opens a separate SQLite connection.
        conn.commit()

        # Positive recall on exact Combo A (Layer 1 combo-bound cards prioritized first!)
        assert len(list_craft_technique_cards(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=cid_a, step_id='draft_chapter')) == 1
        atl_a = select_atlas_for_planning(conn, ['GENRE_XUANHUAN'], combo_id=cid_a)
        assert any(e['title'] == '算盘精明的庶务族老' and e.get('combo_id') == cid_a for e in atl_a)
        att_a = select_attitudes_for_scene(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=cid_a, scene_body={'conflict': '查账配额试探'})
        assert any(c['name'] == '查账试探式冷压' and c.get('combo_id') == cid_a for c in att_a)
        exp_a = select_expression_craft_for_scene(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=cid_a)
        assert any(c['title'] == '用账面缺口替代直白嘲讽' and c.get('combo_id') == cid_a for c in exp_a)
        assert len(step_deconstruct_references(tmp_path, 'draft_chapter', ['GENRE_XUANHUAN'], combo_id=cid_a)) >= 1
        if ex['passed']:
            assert build_writer_verified_excerpts_packet(conn, type_tags=['GENRE_XUANHUAN'], combo_id=cid_a) is not None

        # STRICT CROSS-COMBO FIREWALL on sibling combo & cross-channel combo!
        # Corpus-extracted books/techniques/excerpts & BOM listings stay 100% empty (`[]` / `None`);
        # layered runtime selectors may serve universal/same-genre curated base (`combo_id == ''`),
        # and MUST NEVER borrow ANY card bound to `cid_a` (or any other combo)!
        from nw.studio.character_atlas import list_atlas_entries, list_attitude_cards
        from nw.studio.expression_craft import list_expression_craft_cards
        for other_cid in (cid_sib, cid_fem):
            assert get_combo_bound_assets(conn, other_cid)['total_assets'] == 0
            assert list_craft_technique_cards(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=other_cid, step_id='draft_chapter') == []
            assert list_atlas_entries(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=other_cid) == []
            assert list_attitude_cards(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=other_cid) == []
            assert list_expression_craft_cards(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=other_cid) == []
            other_atl = select_atlas_for_planning(conn, ['GENRE_XUANHUAN'], combo_id=other_cid)
            assert all(str(e.get('combo_id') or '') == '' for e in other_atl)
            assert not any(e['title'] == '算盘精明的庶务族老' for e in other_atl)
            other_att = select_attitudes_for_scene(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=other_cid, scene_body={'conflict': '查账配额试探'})
            assert all(str(c.get('combo_id') or '') == '' for c in other_att)
            assert not any(c['name'] == '查账试探式冷压' for c in other_att)
            other_exp = select_expression_craft_for_scene(conn, genre_ids=['GENRE_XUANHUAN'], combo_id=other_cid)
            assert all(str(c.get('combo_id') or '') == '' for c in other_exp)
            assert not any(c['title'] == '用账面缺口替代直白嘲讽' for c in other_exp)
            assert build_writer_verified_excerpts_packet(conn, type_tags=['GENRE_XUANHUAN'], combo_id=other_cid) is None
            assert step_method_references(tmp_path, 'draft_chapter', ['GENRE_XUANHUAN'], combo_id=other_cid) == []
            assert step_deconstruct_references(tmp_path, 'draft_chapter', ['GENRE_XUANHUAN'], combo_id=other_cid) == []


def test_wizard_project_card_and_reverse_cluster_combo_propagation(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path)
    spec_fem = {
        'channel': 'female',
        'main_type': 'AT_YANQING',
        'sub_types': ['AT_DUSHI', 'AT_QIHUAN'],
        'tropes': ['TR_DANVZHU', 'TR_TUANCHONG'],
    }
    # 1. Wizard freeze + project_card persistence
    wiz = freeze_wizard(
        {'title': '都市狐影', 'idea': '大女主下山破局', 'design_mode': 'manual', 'combo': spec_fem},
        lib,
        six_step=True,
    )
    assert wiz['combo_id'] == normalize_combo_spec(spec_fem)['id']
    assert wiz['genre_ids'] == ['GENRE_YANQING', 'GENRE_DUSHI', 'GENRE_QIHUAN']
    with Store(tmp_path / 'novel-demo', test_mode=True, create=True) as store:
        store.init_project(wiz['title'])
        save_project_card(store, wiz)
        ref = project_card_reference(store)
        assert reference_combo_id(ref) == wiz['combo_id']

    # 2. Book import + set_book_combo + reverse cluster isolation & apply propagation
    book = lib.import_book({'filename': 'demo.txt', 'text': '第一章 进城\n她提着箱子走下石阶。' * 40, 'combo': spec_fem})
    assert book['combo_id'] == wiz['combo_id']
    assert book['combo_profile']['label'] == '女频 › 言情 + 都市 + 奇幻 › 大女主 / 团宠流'

    with lib.connect() as conn:
        clusters = ingest_probe_report_into_clusters(
            conn,
            {
                'id': 'rep_1',
                'genre_ids': ['GENRE_YANQING'],
                'excerpt_text': '她把茶杯放在桌沿，目光落在对方袖口。',
                'gaps': [{
                    'title': '用动作显出女主掌控感',
                    'detail': '对白偏直白，应把压迫感落在具体物件与节奏停顿上',
                    'severity': 'high',
                    'promotable_expression': {
                        'category': 'dialogue_craft',
                        'title': '以停顿控场替代直白宣示',
                        'before_ai': '她霸气地表示自己绝对不会妥协。',
                        'after_craft': '她把合同往前推回两寸，端起凉透的茶抿了一口，没看他：“条款第三行，改完再签。”',
                        'why_better': '具体推合同与喝凉茶动作天然撑起大女主气场。',
                    },
                }],
            },
            book_id=book['id'],
            book_title=book['title'],
        )
        assert len(clusters) == 1
        assert clusters[0]['combo_id'] == wiz['combo_id']
        assert clusters[0]['genre_key'].startswith(wiz['combo_id'] + '|')
        optimize_and_verify_clusters(conn, require_cross_book=False, cluster_id=clusters[0]['id'])
        applied = apply_cluster_fix(conn, clusters[0]['id'], purge_after_apply=True)
        assert applied['purged'] is True
        # Card is bound ONLY to female combo, NEVER visible to male combo (layered curated base only)!
        from nw.studio.expression_craft import list_expression_craft_cards
        fem_cards = select_expression_craft_for_scene(conn, combo_id=wiz['combo_id'])
        assert any(c['title'] == '以停顿控场替代直白宣示' for c in fem_cards)
        male_other = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': [], 'tropes': ['TR_SHANGZHAN']})['id']
        assert list_expression_craft_cards(conn, combo_id=male_other) == []
        male_cards = select_expression_craft_for_scene(conn, combo_id=male_other)
        assert all(str(c.get('combo_id') or '') == '' for c in male_cards)
        assert not any(c['title'] == '以停顿控场替代直白宣示' for c in male_cards)


def test_combo_http_endpoints(tmp_path: Path) -> None:
    server = create_studio_server(StudioService(tmp_path / 'workspace'), port=0)
    port = server.server_port
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f'http://127.0.0.1:{port}/api'
    src_hdr = server.repository.loaded_source

    def _req(path: str, body: dict | None = None) -> dict:
        data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
        hdrs = {'Content-Type': 'application/json', 'X-Studio-Source': src_hdr} if data is not None else {}
        req = urllib.request.Request(
            f'{base}{path}',
            data=data,
            headers=hdrs,
            method='POST' if data is not None else 'GET',
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode('utf-8'))

    try:
        tax = _req('/combos/taxonomy')
        assert len(tax['channels']) == 2
        assert any(t['id'] == 'AT_CHUANYUE' for t in tax['atomic_types'])

        filt = _req('/combos/filter', {
            'channel': 'female',
            'main_type': 'AT_YANQING',
            'sub_types': ['AT_DUSHI', 'AT_QIHUAN'],
            'tropes': ['TR_DANVZHU', 'TR_TUANCHONG'],
        })
        assert filt['combo_profile']['label'] == '女频 › 言情 + 都市 + 奇幻 › 大女主 / 团宠流'
        assert filt['assets']['has_assets'] is False
        assert filt['assets']['total_assets'] == 0

        book = _req('/staging', {'filename': 'fox.txt', 'text': '第一章 进城\n狐狸精下山成为全员团宠。' * 40})
        det = _req(f"/staging/{book['id']}/detect-combo")
        assert det['channel'] == 'female'
        assert det['combo_profile']['id'].startswith('cm_')
        bound = _req(f"/staging/{book['id']}/combo", {
            'channel': 'female',
            'main_type': 'AT_YANQING',
            'sub_types': ['AT_DUSHI', 'AT_QIHUAN'],
            'tropes': ['TR_DANVZHU', 'TR_TUANCHONG'],
        })
        cid = bound['combo_profile']['id']
        assert cid == filt['combo_profile']['id']

        listed_f = _req('/combos?channel=female')
        listed_m = _req('/combos?channel=male')
        assert any(c['id'] == cid for c in listed_f['combos'])
        assert not any(c['id'] == cid for c in listed_m['combos'])

        detail = _req(f'/combos/{cid}')
        assert detail['id'] == cid
        assert detail['assets']['counts']['books'] == 1
    finally:
        server.shutdown()
        server.server_close()
