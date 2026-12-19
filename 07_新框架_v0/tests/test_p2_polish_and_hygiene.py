"""Regression tests for P2 polish items and library.db cleanliness."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3

import pytest

from nw.card_updater import _append_note
from nw.genre_kb_bridge import _load_db_genre_extras
from nw.project_card import save_project_card
from nw.spot_fix import compute_revision_diff
from nw.store import Store
from nw.substep_pipeline import compile_sub2a_briefing, compile_sub2b_briefing, compile_sub4a_briefing


def test_p2_1_append_note_dedups_superseded_prefix_and_revision_diff_centers_edit() -> None:
    """`_append_note` replaces superseded prefix instead of duplicating; `compute_revision_diff` centers late edits."""
    merged = _append_note(
        '凝气三层巅峰',
        '第1章（physical_state）：凝气三层巅峰，经残碑提纯两块下品灵石后凝气四层关窍已松动',
    )
    assert merged.count('凝气三层巅峰') == 1
    assert merged.startswith('第1章（physical_state）：')

    long_prefix = '夜色渐沉，青阳林氏西侧旧器房炉火余温未散，墙角铁砧上落满细碎煤灰，窗外二十里外的风声隐约掠过院墙与屋檐，'
    old_p = long_prefix + '十丈之内开脉境修士的神识只怕立刻就能察觉。'
    new_p = long_prefix + '十丈之内开脉修士的神识只怕立刻就能察觉。'
    diff = compute_revision_diff(old_p, new_p)
    assert '开脉境修士' in diff['summary_for_review']
    assert '开脉修士' in diff['summary_for_review']


def test_p2_1_project_card_syncs_target_words_in_combo_playbook(tmp_path: Path) -> None:
    """`save_project_card` must sync chosen `target_words` into frozen `combo_playbook.product_dna.scale_and_pacing_matrix`."""
    with Store(tmp_path / 'proj_pc', create=True, test_mode=True) as store:
        store.init_project('青阳铸脉录')
        store.add_brief('边城旁系少年修残碑破局', '严格受限第三人称')
        saved = save_project_card(
            store,
            wizard={
                'genre_ids': ['GENRE_XUANHUAN'],
                'target_words': 2000000,
                'length_mode': 'tiered',
                'idea': '边城旁系少年修残碑破局',
                'constraints': '严格受限第三人称',
                'combo_playbook': {
                    'combo_id': 'cm_test',
                    'version': 1,
                    'locked': True,
                    'product_dna': {
                        'pacing_speed': 'steady_wave',
                        'scale_and_pacing_matrix': {'target_words': None, 'recommended_volumes': '3–6 卷'},
                    },
                },
            },
        )
    card = saved['card'] if 'card' in saved else saved
    mat = card['combo_playbook']['product_dna']['scale_and_pacing_matrix']
    assert mat['target_words'] == 2000000


def test_p2_2_sequential_section_numbers_chinese_4a_labels_and_2a_dimension_filter() -> None:
    """2A/2B never skip section 四; 4A uses Chinese labels; 2A filters out `diction_cadence` voice cards."""
    b2a = compile_sub2a_briefing({
        'book_outline': {'title': '青阳铸脉录', 'protagonist_want': '破局'},
        'craft_world_spec': '世界基座正文',
        'step_materials': [{'key': '规则1', 'excerpt': '测试规则摘要'}],
    })
    assert '## 一、大纲摘要' in b2a
    assert '## 二、本书的世界设计' in b2a and '世界基座正文' in b2a
    assert '## 三、本子步骤专属参考资料' in b2a
    assert '## 四、' not in b2a and '## 五、' not in b2a

    b2b = compile_sub2b_briefing(
        {
            'book_outline': {'title': '青阳铸脉录', 'protagonist_want': '破局'},
            'craft_cast_spec': '群像基座正文',
            'step_materials': [{'key': '人物1', 'excerpt': '测试人物摘要'}],
        },
        [{'id': 'w1', 'title': '修炼体系', 'rule': '六大境'}],
    )
    assert '## 四、本子步骤专属参考资料' in b2b
    assert '## 五、' not in b2b

    b4a = compile_sub4a_briefing({
        'chapter_index': 2,
        'current_detailed_chapter': {
            'title': '演武场裂碑',
            'event_progression': '林尘登台测脉。',
            'locations': '演武大坪',
            'protagonist_active_task': '夺甲等份例',
            'character_dynamics': '林豪敌视升级',
            'chapter_gain_or_shift': '晋升凝气四层',
            'present_cast_ids': ['char_linchen'],
        },
        'previous_prose_tail': '子夜将至。',
    })
    for eng in ('locations：', 'protagonist_active_task：', 'character_dynamics：', 'chapter_gain_or_shift：', 'previous_prose_tail：'):
        assert eng not in b4a
    assert '本章地点：演武大坪' in b4a
    assert '## 上章定稿尾段\n子夜将至。' in b4a


def test_p2_3_workspace_library_db_active_rows_cleaned() -> None:
    """Active rows in workspace/library/library.db must be free of Fanqie metadata, audit bureaucracy, puppet actions & novel names."""
    ws_root = Path(__file__).resolve().parents[1] / 'workspace'
    lib_db = ws_root / 'library' / 'library.db'
    if not lib_db.is_file():
        pytest.skip('workspace/library/library.db not present')

    conn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    try:
        # 1. No verified Fanqie metadata excerpt
        bad_vex = conn.execute(
            "SELECT id FROM verified_corpus_excerpts WHERE status='verified' AND excerpt_text LIKE '%书籍信息%'"
        ).fetchall()
        assert bad_vex == []

        # 2. No approved audit-bureaucracy craft_technique_cards
        bad_ctc = conn.execute(
            "SELECT id FROM craft_technique_cards WHERE status='approved' "
            "AND (title LIKE '%验收指标%' OR title LIKE '%可追踪的损失%' OR pattern_text LIKE '%验收指标%')"
        ).fetchall()
        assert bad_ctc == []

        # 3. No puppet micro-action phrases in approved character_atlas_entries
        bad_atl = conn.execute(
            "SELECT id FROM character_atlas_entries WHERE status='approved' "
            "AND (shift_trigger_and_action LIKE '%按在案上的指节松开%' "
            "OR shift_trigger_and_action LIKE '%添茶手停在半空%' "
            "OR shift_trigger_and_action LIKE '%一直低头批阅的手停住%')"
        ).fetchall()
        assert bad_atl == []

        # 4. No specific ShenTongZhe novel names or audit terms in type_kb row 1 examples
        r1 = conn.execute('SELECT examples_json FROM type_kb WHERE rowid=1').fetchone()
        if r1:
            ex_txt = str(r1['examples_json'] or '')
            for bad in ('江绫', '章岳', '雷火馆', '陆瑾', '封灵咒', '验收指标', '可追踪的损失'):
                assert bad not in ex_txt
    finally:
        conn.close()

    # 5. 2A runtime technique retrieval must exclude `diction_cadence` voice cards
    _, tech_lines = _load_db_genre_extras(ws_root, '2A', ['GENRE_XUANHUAN'], combo_id='cm_fd07399cd084', limit_cards=6)
    assert all('用词密度' not in ln and '句式呼吸' not in ln for ln in tech_lines)
