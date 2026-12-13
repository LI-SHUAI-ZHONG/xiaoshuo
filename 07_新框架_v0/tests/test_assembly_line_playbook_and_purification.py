"""Regression tests for the assembly-line production architecture:
1. Universal writing rule purification (zero male-Xianxia/slap-face bias).
2. Six-step material reader runtime purification (blocks 静态/动态/锚点网络 + 旧类型连接; domain-filters 资料库.txt).
3. Combo Playbook compilation, locking, immutability on new asset arrival, and explicit versioned refresh.
4. Zero combo_id leakage across wizard setup-profile, project_card freeze, and Step 6 review.
5. End-to-end Playbook injection across Steps 1-6 + Step 5 context deduplication.
"""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import threading

from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import compile_plan_briefing
from nw.project_card import reference_combo_playbook
from nw.scene_messages import REVIEW_PROMPT
from nw.step_materials_reader import _is_purified_noise, retrieve_step_materials
from nw.studio.api import StudioService
from nw.studio.combo_playbooks import (
    compile_product_dna,
    format_playbook_for_step,
    freeze_playbook_snapshot,
)
from nw.studio.combo_taxonomy import normalize_combo_spec, upsert_combo_profile
from nw.studio.corpus_audit import upsert_craft_technique_card
from nw.studio.kb import freeze_type_knowledge
from nw.studio.library import LibraryService
from nw.studio.production_inputs import freeze_wizard
from nw.studio.server import create_studio_server
from nw.studio.type_concepts import save_type_concepts
from nw.studio.wizard_setup import setup_profile_for_types
from nw.workflow_v2 import CHAPTER_CARD_PROMPT
from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE


def test_universal_rules_are_purified_of_male_slapface_bias() -> None:
    # No hardcoded Xianxia / slap-face / sword clichés in universal parts
    for banned in ('架在脖子上的剑挪开', '茶盏磕响', '力量体系上限', '越界滥用金手指', '反派强行降智送菜'):
        assert banned not in PRE_WRITE_CRAFT_GUIDE
        assert banned not in REVIEW_PROMPT
        assert banned not in CHAPTER_CARD_PROMPT

    # Pure universal narrative craft stays intact (soft, non-rigid, multi-genre)
    for kept in ('活在人物里面去经历', '真实画面感与生活前置', '拉远看全局', '废片裁剪尺', '自然呼吸'):
        assert kept in PRE_WRITE_CRAFT_GUIDE
    assert 'chapter_payoff' in CHAPTER_CARD_PROMPT
    assert '本书专属模板' in REVIEW_PROMPT


def test_six_step_reader_purifies_legacy_networks_and_filters_supernatural_by_domain() -> None:
    # 1) Unit checks on _is_purified_noise
    static_edge = {'key': '1.1_主角 / 3.1_欲望 / 驱动', 'path': '02_原版资料/原始资料/静态网络.txt', 'excerpt': '1.1_主角 经 驱动 关系连接 3.1_欲望。'}
    dynamic_edge = {'key': 'C00002', 'path': '02_原版资料/原始资料/动态网络.txt', 'excerpt': '从静态绑定推导出终点状态可能随起点变化。'}
    anchor_tag = {'key': 'B3.27', 'path': '02_原版资料/原始资料/锚点网络.txt', 'excerpt': '信号_手部_握拳'}
    old_combo = {'key': 'CONFLICT_COMBO_GENRE_CHUANYUE_2316', 'path': '02_原版资料/原始资料/类型系统.txt', 'excerpt': '基于穿越的情感纽带冲突驱动搭配'}
    old_adapt = {'key': 'ADAPT_B_00001', 'path': '02_原版资料/原始资料/类型连接.txt', 'excerpt': '类型概念适配.json 的来源字段、选型或核验合同'}
    energy_rule = {'key': '10.1_能量总量', 'path': '02_原版资料/原始资料/资料库.txt', 'excerpt': '角色可调用的能量储备，是能力发挥的基础。'}
    pure_craft = {'key': '115.3_空间象征化', 'path': '02_原版资料/原始资料/资料库.txt', 'excerpt': '特定空间绑定特定主题或情感，高处象征权力或孤独。'}

    romance_combo = normalize_combo_spec({'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG']})
    xianxia_combo = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN']})

    for noise in (static_edge, dynamic_edge, anchor_tag, old_combo, old_adapt):
        assert _is_purified_noise(noise, combo_profile=romance_combo) is True
        assert _is_purified_noise(noise, combo_profile=xianxia_combo) is True

    # Supernatural energy rule is filtered out for urban romance, allowed for Xianxia!
    assert _is_purified_noise(energy_rule, combo_profile=romance_combo) is True
    assert _is_purified_noise(energy_rule, combo_profile=xianxia_combo) is False

    # Pure universal craft principle is ALWAYS preserved!
    assert _is_purified_noise(pure_craft, combo_profile=romance_combo) is False
    assert _is_purified_noise(pure_craft, combo_profile=xianxia_combo) is False

    # 2) Read-only check against actual workspace/materials_by_step if present on disk
    real_ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    if (real_ws / 'materials_by_step' / '分类对账单.json').is_file():
        hits_cards = retrieve_step_materials(
            real_ws, 'story_cards', '人物关系 权力 信任 能量 规则',
            limit=5, purify=True, combo_profile=romance_combo,
        )
        assert hits_cards
        for h in hits_cards:
            assert '关系连接' not in h['excerpt']
            assert '能量总量' not in h['key']
        hits_draft = retrieve_step_materials(
            real_ws, 'draft_chapter', '动作 情绪 氛围 空间 握拳',
            limit=5, purify=True, combo_profile=romance_combo,
        )
        assert hits_draft
        for h in hits_draft:
            assert not h['excerpt'].startswith(('信号_', '移动_', '交谈_'))


def test_combo_playbook_dna_locking_immutability_and_http_lifecycle(tmp_path: Path) -> None:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    lib = server.library
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def req(method: str, path: str, body: dict | None = None):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        conn.request(method, path, json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None,
                     {'Content-Type': 'application/json'})
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        conn.close()
        return resp.status, json.loads(raw)

    female_spec = {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG']}
    male_spec = {'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN']}
    mystery_spec = {'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': [], 'tropes': ['TR_TANAN']}

    try:
        with lib.connect() as conn:
            f_prof = upsert_combo_profile(conn, female_spec)
            m_prof = upsert_combo_profile(conn, male_spec)
            y_prof = upsert_combo_profile(conn, mystery_spec)
            # Seed 1 technique card strictly into female combo
            upsert_craft_technique_card(
                conn,
                source_kind='corpus_book', source_id='bk_f1',
                combo_id=f_prof['id'], genre_tags=f_prof['legacy_type_ids'],
                craft_dimension='verbal_duel',
                target_steps=['chapter_card', 'draft_chapter'],
                title='双向嘴硬心动推拉对白法',
                pattern_text='借嘴硬反话与下意识护短微动作拉升暧昧张力。',
                boundary_text='严禁写成油腻霸总命令口吻。',
            )
            # Seed distinct male concept & technique card into male combo (must NEVER leak into female!)
            save_type_concepts(conn, m_prof['id'], {'item_mechanics': ['下品灵石与筑基丹：凡人流硬通货。']}, source_book_id='bk_m1')
            upsert_craft_technique_card(
                conn,
                source_kind='corpus_book', source_id='bk_m1',
                combo_id=m_prof['id'], genre_tags=m_prof['legacy_type_ids'],
                craft_dimension='progression_economy',
                target_steps=['book_outline', 'draft_chapter'],
                title='灵石缺口倒逼隐忍算计法',
                pattern_text='每次突破前制造资源缺口逼主角冷静布局。',
            )

        # 1) Product DNA & QA Rubric are strictly tailored per product type
        f_dna, f_qa = compile_product_dna(f_prof)
        m_dna, m_qa = compile_product_dna(m_prof)
        y_dna, y_qa = compile_product_dna(y_prof)
        assert '心动' in f_dna['core_payoff_formula'] or '拉扯' in f_dna['core_payoff_formula']
        assert '男频' in f_dna['anti_drift_redlines'][0]
        assert '灵石' not in f_dna['core_payoff_formula'] and '资源稀缺' in m_dna['core_payoff_formula']
        assert '线索' in y_dna['core_payoff_formula']
        assert any('女主' in c or '互动' in c for c in f_qa['checks'])
        assert any('力量体系' in c or '资源消耗' in c for c in m_qa['checks'])
        assert any('线索' in c or '逻辑' in c for c in y_qa['checks'])

        # 2) HTTP Playbook GET -> save & lock -> new material arrival does NOT overwrite locked snapshot -> explicit refresh upgrades vN+1!
        st, pb0 = req('GET', f"/api/combos/{f_prof['id']}/playbook")
        assert st == 200 and pb0['locked'] is False and pb0['ready_steps'] >= 2

        st, pb_locked = req('POST', f"/api/combos/{f_prof['id']}/playbook", {
            'locked': True,
            'sync_materials': True,
            'product_dna': {'core_payoff_formula': '定制高甜公式：嘴硬心软反差 → 偏爱护短名场面 → 关系推进'},
            'qa_rubric': {'checks': ['核验每章至少有一处高甜互动或情绪递进落点']},
        })
        assert st == 200 and pb_locked['locked'] is True and pb_locked['version'] == 1
        assert pb_locked['has_newer_materials'] is False
        assert '定制高甜公式' in pb_locked['product_dna']['core_payoff_formula']

        # Arrive a new technique into the locked female combo
        with lib.connect() as conn:
            upsert_craft_technique_card(
                conn,
                source_kind='corpus_book', source_id='bk_f2',
                combo_id=f_prof['id'], genre_tags=f_prof['legacy_type_ids'],
                craft_dimension='opening_hook',
                target_steps=['book_outline'],
                title='开篇社死误会结缘法',
                pattern_text='第一章用轻松反差误会立刻绑死男女主初次交集。',
            )

        # Locked template stays IMMUTABLE and flags has_newer_materials=True!
        st, pb_check = req('GET', f"/api/combos/{f_prof['id']}/playbook")
        assert st == 200 and pb_check['locked'] is True and pb_check['has_newer_materials'] is True
        assert pb_check['step_slots']['book_outline']['ready'] is False  # frozen before new book arrived!

        # Explicit refresh merges new asset and bumps version -> v2 while keeping custom DNA & locked=True!
        st, pb_upgraded = req('POST', f"/api/combos/{f_prof['id']}/playbook/refresh", {})
        assert st == 200 and pb_upgraded['locked'] is True and pb_upgraded['version'] == 2
        assert pb_upgraded['has_newer_materials'] is False
        assert pb_upgraded['step_slots']['book_outline']['ready'] is True
        assert '定制高甜公式' in pb_upgraded['product_dna']['core_payoff_formula']

        # 3) Wizard setup-profile with combo_id strictly isolates assets & delivers locked combo_playbook!
        st, prof = req('GET', f"/api/wizard/setup-profile?combo_id={f_prof['id']}")
        assert st == 200 and prof['combo_id'] == f_prof['id']
        assert prof['combo_playbook']['locked'] is True
        assert prof['genre_bound_materials']['technique_count'] == 2
        assert all('灵石' not in t['title'] for t in prof['genre_bound_materials']['techniques'])

        # 4) Unified Combo Catalog API (`include_catalog=1`): merges DB + curated standard combos, locked/populated first!
        st, db_only = req('GET', '/api/combos?channel=female')
        assert st == 200 and db_only['total'] == 1
        st, cat_res = req('GET', '/api/combos?channel=female&include_catalog=1')
        assert st == 200 and cat_res['include_catalog'] is True
        assert cat_res['total'] >= 15
        cat_ids = [c['id'] for c in cat_res['combos']]
        assert len(cat_ids) == len(set(cat_ids))  # zero duplicate combo IDs
        assert cat_res['combos'][0]['id'] == f_prof['id']  # locked + populated combo sorted first!
        assert cat_res['locked_count'] == 1 and cat_res['populated_count'] == 1
        # Even an unseeded catalog combo can open its detail & playbook cleanly on demand!
        unseeded = next(c for c in cat_res['combos'] if not c.get('in_db'))
        assert unseeded.get('desc')
        st, unseeded_pb = req('GET', f"/api/combos/{unseeded['id']}/playbook")
        assert st == 200 and unseeded_pb['combo_id'] == unseeded['id'] and unseeded_pb['locked'] is False
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def test_combo_strict_freeze_and_step_briefings_deduplication(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_freeze')
    f_spec = {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG']}
    m_spec = {'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': [], 'tropes': ['TR_SHENHAO']}
    with lib.connect() as conn:
        f_prof = upsert_combo_profile(conn, f_spec)
        m_prof = upsert_combo_profile(conn, m_spec)
        # Put male urban concept on coarse GENRE_DUSHI to ensure combo_id freeze NEVER borrows it!
        save_type_concepts(conn, 'GENRE_DUSHI', {'item_mechanics': ['粗粒度都市男频神豪返现卡（绝不能漏进女频甜宠！）']}, source_book_id='bk_m')
        save_type_concepts(conn, f_prof['id'], {'role_archetypes': ['嘴硬心软的清冷男主与元气女主双向奔赴。']}, source_book_id='bk_f')

    # Freeze type knowledge strictly for female combo -> zero leak from GENRE_DUSHI male concept!
    frozen_types = freeze_type_knowledge(lib, list(f_prof['legacy_type_ids']), combo_id=f_prof['id'])
    blob = json.dumps(frozen_types, ensure_ascii=False)
    assert '双向奔赴' in blob
    assert '男频神豪返现卡' not in blob

    # Wizard freeze embeds frozen combo_playbook snapshot
    wiz = freeze_wizard({
        'title': '甜宠组装测试',
        'idea': '欢喜冤家同屋合租的轻松都市甜宠故事。',
        'design_mode': 'manual',
        'combo': f_spec,
    }, lib, six_step=True)
    assert wiz['combo_id'] == f_prof['id']
    assert wiz['combo_playbook']['combo_id'] == f_prof['id']
    assert '心动' in wiz['combo_playbook']['product_dna']['core_payoff_formula'] or '拉扯' in wiz['combo_playbook']['product_dna']['core_payoff_formula']

    # Verify Step 1-4 & Step 6 Playbook formatting
    pb = wiz['combo_playbook']
    ch_pb_txt = format_playbook_for_step(pb, 'chapter_card')
    rev_pb_txt = format_playbook_for_step(pb, 'review_and_update')
    assert 'chapter_payoff' in ch_pb_txt
    assert '专属审稿质检尺' in rev_pb_txt

    plan_brief = compile_plan_briefing('chapter_card', {
        'chapter_index': 1,
        'combo_playbook_guidance': ch_pb_txt,
        'character_cards': [], 'world_cards': [],
    })
    assert '本产品单章看点公式' in plan_brief

    # Verify Step 5 briefing renders combo-playbook AND deduplicates scene vs situation_card!
    pkg = {
        'items': [
            {
                'source': 'scene:scene_ch1_1',
                'text': json.dumps({
                    'title': '雨夜错拿伞',
                    'pov': 'heroine',
                    'conflict': '两人误拿彼此雨伞在楼道撞个正着',
                    'planned_result': '互留联系方式，暧昧气氛初生',
                    'entering_state': '刚加班淋雨回公寓',
                }, ensure_ascii=False),
            },
            {
                'source': 'situation:scene_ch1_1',
                'text': json.dumps({
                    'entering_state': '刚加班淋雨回公寓',
                    'spotlight_to_expand': '两人误拿彼此雨伞在楼道撞个正着',
                    'target_outcome_and_stop': '互留联系方式，暧昧气氛初生',
                    'immediate_pressure': '门禁卡消磁回不去家',
                    'craft_reminder': '不照剧本报点',
                }, ensure_ascii=False),
            },
            {
                'source': 'combo-playbook',
                'text': json.dumps({
                    'combo_id': f_prof['id'],
                    'version': 1,
                    'locked': True,
                    'guidance': format_playbook_for_step(pb, 'draft_chapter'),
                }, ensure_ascii=False),
            },
        ],
    }
    writer_brief = compile_writer_briefing(pkg)
    assert '本产品专属风味与看点落点' in writer_brief
    assert '门禁卡消磁回不去家' in writer_brief
    # Deduplicated fields from situation_card must NOT repeat when already in scene_data
    assert '开场承接处境' not in writer_brief
    assert '本场推进落点' not in writer_brief
    assert '写前提醒' not in writer_brief
    assert writer_brief.count('互留联系方式，暧昧气氛初生') == 1
    assert '不照剧本报点' not in writer_brief

    # Verify Step 6 review message skips coarse legacy genre_guidance when combo-playbook is present
    # AND embeds combo_playbook qa_rubric cleanly!
    from nw.models import Draft
    from nw.scene_messages import draft_messages
    rev_msgs, _ = draft_messages(
        pkg, 'review',
        Draft(
            id='draft_1', scene_id='scene_ch1_1', version=1,
            text='林晚星把雨伞还给顾沉舟，两人在走廊灯下对视一瞬。',
            status='complete', run_id='run_1', created_at='2026-01-01T00:00:00Z',
        ),
        None, None, '', (),
        genre_ids=['GENRE_DUSHI'],
        pre_review_note=rev_pb_txt,
        use_natural_briefing=True,
    )
    rev_sys = rev_msgs[0]['content']
    assert '专属审稿质检尺' in rev_sys
    assert '【题材审稿重点】' not in rev_sys  # coarse legacy guidance skipped because combo-playbook is active!
