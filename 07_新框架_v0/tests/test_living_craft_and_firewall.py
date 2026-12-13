"""Regression tests for the Living-Human Craft Overhaul & Cross-Genre Firewall."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from nw.five_ring_engine import FOUR_DIALOGUE_RECIPES, LIVING_DIALOGUE_RECIPES, _select_dialogue_subrecipes
from nw.genre_kb_bridge import get_genre_diction_profile, get_genre_interaction_profile
from nw.runtime_craft_knowledge import STEP_RUNTIME_PHYSICS, audit_runtime_craft_purity
from nw.studio.character_atlas import BUILTIN_ATLAS_ENTRIES, EXTENDED_ETIQUETTE_ATTITUDE_CARDS
from nw.studio.expression_craft import BUILTIN_EXPRESSION_CARDS, select_expression_craft_for_scene


def test_xianxia_expression_cards_are_free_of_forensic_and_court_contamination() -> None:
    banned_pollutants = ('黑风关军库', '军库批次', '刮开桩芯黑锈', '折两成功勋', '怕误了执事过目', '核对账册')
    for card in BUILTIN_EXPRESSION_CARDS:
        gtags = set(card.get('genre_tags') or ())
        if not gtags or 'GENRE_XIANXIA' in gtags:
            after = str(card.get('after_craft') or '')
            for bad in banned_pollutants:
                assert bad not in after, f'{card["id"]} still contains pollutant `{bad}`'

    # Historical court scene card must be excluded from GENRE_XIANXIA
    picked_xx = select_expression_craft_for_scene(
        None,
        genre_ids=['GENRE_XIANXIA'],
        scene_body={'title': '山门夜谈', 'goal': '同门师兄闲聊打趣，商量明早下山采药'},
        char_cards=[{'body': {'name': '林砚', 'role': '年轻外门弟子'}}],
        limit=3,
    )
    picked_ids = {c['id'] for c in picked_xx}
    assert 'exp-builtin-scene-ancient' not in picked_ids
    assert picked_ids & {
        'exp-builtin-xianxia-dao-atmosphere',
        'exp-builtin-plain-spoken-storyteller',
        'exp-builtin-zero-action-ping-pong',
        'exp-builtin-non-transactional-human-banter',
    }


def test_non_accountant_atlas_and_non_transactional_dialogue_spectrum() -> None:
    atlas_ids = {a['id'] for a in BUILTIN_ATLAS_ENTRIES}
    for expected in (
        'atlas-protagonist-spirited-wanderer',
        'atlas-ally-warm-sharp-elder',
        'atlas-ally-blunt-craft-obsessive',
        'atlas-antagonist-zealot-pride',
    ):
        assert expected in atlas_ids

    att_ids = {c['id'] for c in EXTENDED_ETIQUETTE_ATTITUDE_CARDS}
    assert 'att-casual-camaraderie' in att_ids
    assert 'att-blunt-frankness' in att_ids

    assert len(FOUR_DIALOGUE_RECIPES) == 4
    assert 'DLG_E_CASUAL_HUMAN_BANTER' in LIVING_DIALOGUE_RECIPES
    assert 'DLG_F_ZERO_ACTION_PING_PONG' in LIVING_DIALOGUE_RECIPES
    casual_picks = _select_dialogue_subrecipes('师兄在墙根烤火喝酒打趣，两人随口拌嘴')
    assert any('非交易家常' in p for p in casual_picks)
    assert any('纯对白零微动作快拍' in p for p in casual_picks)

    # Genre interaction & diction cues no longer mandate universal polite consultation template
    xx_int = get_genre_interaction_profile(['GENRE_XIANXIA'])
    assert '先问主角准备怎么做' not in xx_int['step5_writer_cue']
    assert '纯对白快拍' in xx_int['step5_writer_cue']
    xx_dic = get_genre_diction_profile(['GENRE_XIANXIA'])
    assert '大白话' in xx_dic['cue']


def test_runtime_craft_wild_plot_motifs_and_purity() -> None:
    rep = audit_runtime_craft_purity()
    assert rep['passed'], rep['violations']
    step1_blob = ' '.join(STEP_RUNTIME_PHYSICS['step1']['principles'])
    step3_blob = ' '.join(STEP_RUNTIME_PHYSICS['step3']['principles'])
    step5_blob = ' '.join(STEP_RUNTIME_PHYSICS['step5']['principles'])
    assert '办事大厅考核八股' in step1_blob
    assert '山野奇遇异变' in step1_blob
    assert '多元野生剧情轮换' in step3_blob
    assert '纯对白快拍' in step5_blob


def test_workspace_materials_and_library_db_purified() -> None:
    ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    mbs_05 = ws / 'materials_by_step' / '05_写正文'
    if mbs_05.is_dir():
        forbidden_rules = (
            '来源字段、选型或核验合同',
            '原位置只提供标题或不完整的语义结构',
            '限制使用走/看/说/拿/放/做/有/是等通用动词',
            '每句对话至少有1层未说出口的含义',
            '每场对话至少1次非直接回答',
            '每段对话至少1个非台词元素',
            '控制在4:3:3左右',
            '核心剧情转折300-500字',
        )
        for fp in mbs_05.glob('*.jsonl'):
            txt = fp.read_text(encoding='utf-8')
            for bad in forbidden_rules:
                assert bad not in txt, f'{fp.name} still contains poisoned rule `{bad}`'

    lib_db = ws / 'library' / 'library.db'
    if lib_db.is_file():
        conn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True)
        try:
            tot_vex = conn.execute('SELECT COUNT(*) FROM verified_corpus_excerpts').fetchone()[0]
            uniq_vex = conn.execute('SELECT COUNT(DISTINCT source_sha256) FROM verified_corpus_excerpts').fetchone()[0]
            assert tot_vex == uniq_vex and tot_vex >= 25
            lc_cnt = conn.execute("SELECT COUNT(*) FROM craft_technique_cards WHERE source_kind='living_craft_v9'").fetchone()[0]
            assert lc_cnt == 6
            xx_kb = conn.execute("SELECT definition, includes, excludes, examples_json FROM type_kb WHERE type_id='GENRE_XIANXIA'").fetchone()
            assert xx_kb and '反问拆证式试探' not in ' '.join(str(x) for x in xx_kb)
            xh_kb = conn.execute("SELECT includes FROM type_kb WHERE type_id='GENRE_XUANHUAN'").fetchone()
            assert xh_kb and '晋阶辅材' not in str(xh_kb[0])
        finally:
            conn.close()
