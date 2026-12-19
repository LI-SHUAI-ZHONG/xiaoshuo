# -*- coding: utf-8 -*-
"""Comprehensive tests for Blueprint-to-Script v4 architecture & all 11 audited loopholes (L1-L11)."""
from __future__ import annotations

import json
from pathlib import Path

from nw.card_updater import apply_post_acceptance_card_updates
from nw.cards import _append, _body, read_card
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import _render_reference_block, compile_plan_briefing
from nw.context.story import StoryProvider, _filter_settings_for_pov
from nw.fact_ledger import (
    collect_active_secret_locks,
    format_world_cursor_prose,
    load_latest_world_cursor,
    save_world_cursor,
)
from nw.length_settings import resolve_chapter_word_budget
from nw.models import Run
from nw.momentum_ledger import build_momentum_advisory_packet, record_chapter_momentum_in_tx
from nw.pre_review_gate import run_pre_review_gate
from nw.scene_messages import REVIEW_PROMPT
from nw.step_materials_reader import _is_purified_noise, retrieve_explicit_materials
from nw.store import Store
from nw.story_models import CardRef, StateDelta
from nw.story_state import current_head, revision_state
from nw.studio.combo_playbooks import (
    PIPELINE_STEP_COLLAB_MAP,
    compile_product_dna,
    format_pipeline_collab_header,
    format_playbook_for_step,
    freeze_playbook_snapshot,
)
from nw.studio.combo_taxonomy import normalize_combo_spec
from nw.substep_pipeline import (
    compile_sub3a_briefing,
    compile_sub3c_rolling_briefing,
    normalize_chapter_card,
    select_relevant_cards_for_chapter,
    validate_sub3c_rolling_chapters,
)
from nw.workflow_v2 import _target_words_hint
from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE


def test_l1_step0_genre_length_matrix_collab_map_and_sub3a_scale() -> None:
    """L1: Step 0 combines genre x target_words into scale_and_pacing_matrix, genre-pluggable
    ledger_slots, prose_breath_profile, all 6 pipeline collab headers, and Step 3A receives scale."""
    fanren_prof = normalize_combo_spec({
        'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN'],
    })
    mystery_prof = normalize_combo_spec({
        'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': ['AT_TUILI'], 'tropes': ['TR_TANAN'],
    })
    romance_prof = normalize_combo_spec({
        'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG'],
    })

    dna_100w, _ = compile_product_dna(fanren_prof, target_words=1_000_000, length_mode='tiered')
    dna_3w, _ = compile_product_dna(fanren_prof, target_words=30_000, length_mode='tiered')
    assert dna_100w['scale_and_pacing_matrix']['target_words'] == 1_000_000
    assert dna_3w['scale_and_pacing_matrix']['target_words'] == 30_000
    assert dna_100w['scale_and_pacing_matrix']['recommended_volumes'] != dna_3w['scale_and_pacing_matrix']['recommended_volumes']
    assert dna_100w['pacing_speed'] == 'layered_build'
    assert any('境界' in s or '资源' in s for s in dna_100w['ledger_slots'])

    dna_my, _ = compile_product_dna(mystery_prof, target_words=300_000)
    dna_ro, _ = compile_product_dna(romance_prof, target_words=300_000)
    assert dna_my['pacing_speed'] == 'layered_build'
    assert any('线索' in s or '嫌疑' in s for s in dna_my['ledger_slots'])
    assert any('情感' in s or '关系' in s for s in dna_ro['ledger_slots'])

    # All 6 pipeline collaboration headers exist and explain step scope + downstream handoff
    for sid in ('book_outline', 'story_cards', 'volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'):
        assert sid in PIPELINE_STEP_COLLAB_MAP
        hdr = format_pipeline_collab_header(sid)
        assert '全链路协作定位' in hdr

    # The volume planner inherits the book's chosen scale and roadmap.
    snap = freeze_playbook_snapshot({'combo_id': 'cm_fr', 'version': 1, 'locked': True, 'product_dna': dna_100w, 'qa_rubric': {}, 'step_slots': {}})
    pb_vol = format_playbook_for_step(snap, 'volume_outline')
    assert '1,000,000' in pb_vol or '100万' in pb_vol or '篇幅' in pb_vol
    b3a = compile_sub3a_briefing({
        'volume_index': 1,
        'book_outline': {'title': '青岚问道', 'conflict': '寻仙求长生',
                         'length_plan': {'target_words': 1_000_000},
                         'volume_roadmap': [{'volume_index': 4, 'title': '山门重开'}]},
        'combo_playbook_guidance': pb_vol,
        'craft_plot_pacing_spec': {'prompt_block': '【全书体量与跨章历练标尺】100万字分5-7卷'},
    })
    assert '1,000,000 字' in b3a and '第4卷·山门重开' in b3a
    assert '100万字分5-7卷' not in b3a


def test_l2_secret_unlock_ledger_lookahead_isolation_and_spoiler_gate() -> None:
    """L2: Secret locks enforce forbidden_terms before unlock_chapter, auto-unlock at unlock_chapter,
    Step 5 strips Step 4 lookahead_note, and pre_review_gate flags PRE_SPOILER_TERM_LEAK."""
    vol_cards = [{
        'secret_unlock_ledger': [
            {'secret': '墨居仁真正图谋是夺舍韩立肉身', 'unlock_chapter': 12, 'forbidden_terms': ['夺舍', '借体还魂']},
            {'secret': '小绿瓶月光凝液原理', 'unlock_chapter': 3, 'forbidden_terms': ['参天造化露']},
        ]
    }]
    locks_ch2 = collect_active_secret_locks(vol_cards, chapter_index=2)
    assert set(locks_ch2['forbidden_terms']) == {'夺舍', '借体还魂', '参天造化露'}
    assert '第12章解锁' in locks_ch2['prompt_block']

    locks_ch5 = collect_active_secret_locks(vol_cards, chapter_index=5)
    assert locks_ch5['forbidden_terms'] == ['夺舍', '借体还魂']

    locks_ch12 = collect_active_secret_locks(vol_cards, chapter_index=12)
    assert locks_ch12['forbidden_terms'] == []

    # Step 5 StoryProvider strips lookahead_note so Step 5 never sees future plot
    pkg = StoryProvider().build(
        {
            'brief': None,
            'holder': 'char_1',
            'settings': [],
            'facts': [],
        },
        {
            'card_id': 'scene_ch1_1',
            'body': {
                'title': '第1章',
                'pov': 'char_1',
                'lookahead_note': '第2章墨大夫要露出真面目',
                'forbidden_spoiler_terms': ['夺舍'],
            },
        },
    )
    scene_item = next(it for it in pkg.items if it.source == 'scene:scene_ch1_1')
    assert 'lookahead_note' not in scene_item.text
    assert '夺舍' in scene_item.text

    # Deterministic PRE_SPOILER_TERM_LEAK catches leaked locked secret
    leaked = run_pre_review_gate(
        None, 'sc1',
        '山风吹过竹楼，韩立忽然察觉墨大夫留自己在身边原来是打算夺舍自己的肉身。',
        forbidden_spoiler_terms=['夺舍', '借体还魂'],
    )
    codes = [i['code'] for i in leaked['issues']]
    assert 'PRE_SPOILER_TERM_LEAK' in codes

    clean = run_pre_review_gate(
        None, 'sc1',
        '山风吹过竹楼，韩立端着药碗敲开门，只觉墨大夫看自己的眼神比前些日子更沉了几分。',
        forbidden_spoiler_terms=['夺舍', '借体还魂'],
    )
    assert 'PRE_SPOILER_TERM_LEAK' not in [i['code'] for i in clean['issues']]


def test_l3_rolling_batch_3c_briefing_and_validation() -> None:
    """L3: Step 3C rolling expansion briefing carries stages, world cursor, recent summaries, and dead cast."""
    b3c = compile_sub3c_rolling_briefing({
        'start_chapter': 9,
        'end_chapter': 14,
        'volume_title': '第一卷·七玄风云',
        'volume_goal': '拜师学艺并识破墨居仁图谋',
        'volume_stages': [{'stage_index': 2, 'title': '神手谷学医', 'chapter_range': '7-16', 'locations_route': '神手谷→彩霞山', 'protagonist_journey': '习药理并试绿瓶'}],
        'world_cursor_prose': '当前书内时间：景和三年秋｜主角当前位置：神手谷竹楼',
        'recent_chapter_summaries': ['第7章《初入谷中》：韩立拜墨大夫为师'],
        'remaining_planned_chapters': [
            {'chapter_index': 8, 'title': '入药园', 'event_progression': '主角在药园接下看守的差事。',
             'chapter_gain_or_shift': '他拿到了药园钥匙。'}
        ],
        'active_cast_lines': ['- char_1「韩立」[active]', '- char_9「张铁」[dead]'],
    })
    assert '第 9 章至第 14 章' in b3c
    assert '神手谷竹楼' in b3c
    assert '张铁' in b3c
    assert '已排好、尚未写成' in b3c and '主角在药园接下看守的差事。' in b3c and '药园钥匙' in b3c
    entry = {'chapter_index': 9, 'event_progression': '韩立在药园发现新苗。'}
    validate_sub3c_rolling_chapters({'detailed_chapters': [entry]}, start_chapter=9, end_chapter=9)
    import pytest
    for bad_rows in ([None], [dict(entry, chapter_index=5)], [entry, entry], [{'chapter_index': 9}]):
        with pytest.raises(ValueError):
            validate_sub3c_rolling_chapters({'detailed_chapters': bad_rows}, start_chapter=9, end_chapter=9)


def test_l4_unified_chapter_word_budget() -> None:
    """L4: Single source of truth for chapter word budgets across Step 0/4/5/6."""
    b_default = resolve_chapter_word_budget({'length_mode': 'tiered'})
    assert b_default['target_min'] == 2000
    assert b_default['target_max'] == 2500
    assert b_default['max_words'] == 2500
    assert '2,000–2,500' in _target_words_hint({'length_mode': 'tiered'})
    assert '2,200–3,500' in resolve_chapter_word_budget({})['label']

    b_custom = resolve_chapter_word_budget({'target_words': 300_000, 'target_chapters': 100})
    assert b_custom['avg_words'] == 3000
    assert b_custom['max_words'] >= 3600


def test_l5_l6_world_cursor_and_lifecycle_writeback(tmp_path: Path) -> None:
    """L5 & L6: World Cursor round-trips through fact_ledger and Step 6 card_updater writes back
    both __WORLD_CURSOR__ and character lifecycle_status (dead/retired) + last_known_location."""
    with Store(tmp_path / 'wc_book', create=True, test_mode=True) as store:
        store.init_project('游标与生命周期测试')
        ch1 = store.add_chapter(1, '山道遇险')
        sc1 = store.add_scene(ch1.id, 1, '{}')
        store.add_run(Run('r1', sc1.id, 'write', 'fake', 'test', '{}', '{}', '{}', '', 'complete', '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'))
        draft = store.add_draft(sc1.id, '暮色沉进青牛镇北坡，匪首孙虎当场毙命，林渊连夜赶往渡口。', 'complete', 'r1')

        c1 = _append(store, {
            'card_id': 'char_1', 'kind': 'character', 'origin': 'model',
            'body': _body('character', {'name': '林渊', 'role': '主角', 'want': '求道', 'lifecycle_status': 'active'}),
            'source_refs': [],
        }, None)
        c2 = _append(store, {
            'card_id': 'char_2', 'kind': 'character', 'origin': 'model',
            'body': _body('character', {'name': '孙虎', 'role': '山匪', 'want': '劫财', 'lifecycle_status': 'active'}),
            'source_refs': [],
        }, None)
        store.connection.commit()
        # Direct cursor save/load
        saved_wc = save_world_cursor(
            store,
            {'time_cursor': '深秋初三黄昏', 'protagonist_location': '青牛镇北坡', 'countdowns': ['距船帮启航剩2日']},
            chapter_index=1,
            branch_id='main',
        )
        assert saved_wc['chapter_index'] == 1
        assert load_latest_world_cursor(store, branch_id='main', before_chapter=1) is None
        loaded_ch2 = load_latest_world_cursor(store, branch_id='main', before_chapter=2)
        assert loaded_ch2 is not None and loaded_ch2['protagonist_location'] == '青牛镇北坡'
        assert '青牛镇北坡' in format_world_cursor_prose(loaded_ch2)

        # Post-acceptance writeback updates __WORLD_CURSOR__, char_2 lifecycle_status=dead, char_1 location!
        snap = {
            'settings': [
                {'card_id': c1.card_id, 'version': c1.version},
                {'card_id': c2.card_id, 'version': c2.version},
            ],
            'slots': {},
        }
        delta = StateDelta(
            id='d1', draft_id=draft.id, manifest_id='m1',
            branch_id='main', base_revision=0, sha256='0' * 64,
            operations=[
                {
                    'op': 'set', 'entity_id': '__WORLD_CURSOR__', 'predicate': 'world_cursor',
                    'holder': 'WORLD', 'claim': 'fact',
                    'new_value': {'time_cursor': '深秋初三入夜', 'protagonist_location': '老渡口客栈', 'countdowns': ['距启航剩1日']},
                },
                {
                    'op': 'set', 'entity_id': 'char_2', 'predicate': 'lifecycle_status',
                    'holder': 'WORLD', 'claim': 'fact', 'new_value': 'dead',
                },
                {
                    'op': 'set', 'entity_id': 'char_1', 'predicate': 'location',
                    'holder': 'WORLD', 'claim': 'fact', 'new_value': '老渡口客栈',
                },
            ],
            findings=[], extraction_task_id='t1', review_task_id='t2',
        )
        updates = apply_post_acceptance_card_updates(store, snap, {sc1.id: delta})
        loaded_after = load_latest_world_cursor(store, branch_id='main', before_chapter=2)
        assert loaded_after is not None and loaded_after['protagonist_location'] == '老渡口客栈'
        ref_map = {r['card_id']: r['new_version'] for r in updates}
        c1_after = read_card(store, CardRef('char_1', ref_map['char_1']))['body']
        c2_after = read_card(store, CardRef('char_2', ref_map['char_2']))['body']
        assert c2_after['lifecycle_status'] == 'dead'
        assert c1_after['last_known_location'] == '老渡口客栈'


def test_l7_long_run_ch50_relevance_routing_and_step5_dead_filter() -> None:
    """L7: At Chapter 50 with 30 characters & 15 worlds, relevance routing picks Ch 50 cast/locations
    beyond index 12 while quarantining dead/retired and future unintroduced characters."""
    cards: list[dict] = [
        {'card_id': 'char_1', 'kind': 'character', 'body': {'name': '主角', 'character_tier': 'protagonist', 'lifecycle_status': 'active'}},
        {'card_id': 'char_dead', 'kind': 'character', 'body': {'name': '早逝反派', 'lifecycle_status': 'dead'}},
        {'card_id': 'char_future', 'kind': 'character', 'body': {'name': '终卷剑尊', 'lifecycle_status': 'unintroduced', 'first_appear_chapter': 90}},
    ]
    for i in range(4, 29):
        cards.append({'card_id': f'char_{i}', 'kind': 'character', 'body': {'name': f'路人{i}', 'lifecycle_status': 'active', 'updated_at_chapter': 2}})
    cards.append({'card_id': 'char_29', 'kind': 'character', 'body': {'name': '北境向导老周', 'lifecycle_status': 'active', 'first_appear_chapter': 50}})
    for i in range(1, 14):
        cards.append({'card_id': f'world_{i}', 'kind': 'world', 'body': {'title': f'早期地标{i}', 'locations': f'南村{i}'}})
    cards.append({'card_id': 'world_14', 'kind': 'world', 'body': {'title': '霜狼谷商道', 'locations': '霜狼谷北口与寒石驿'}})

    res = select_relevant_cards_for_chapter(
        cards,
        chapter_index=50,
        chapter_cast_ids=['char_1', 'char_29'],
        chapter_locations=['霜狼谷'],
        max_chars=10,
        max_worlds=4,
    )
    picked_cids = [c['id'] for c in res['character_cards']]
    picked_wids = [w['id'] for w in res['world_cards']]
    assert 'char_1' in picked_cids and 'char_29' in picked_cids
    assert 'char_dead' not in picked_cids and 'char_future' not in picked_cids
    assert any('早逝反派' in x for x in res['dead_or_retired_names'])
    assert any('终卷剑尊' in x for x in res['upcoming_unintroduced'])
    assert 'world_14' in picked_wids

    # Step 5 POV filter also excludes non-present dead/retired/unintroduced cards
    filtered_s5 = _filter_settings_for_pov(
        [
            {'card_id': 'char_1', 'kind': 'character', 'status': 'approved', 'body': {'name': '主角', 'visibility': 'public', 'lifecycle_status': 'active'}},
            {'card_id': 'char_dead', 'kind': 'character', 'status': 'approved', 'body': {'name': '早逝反派', 'visibility': 'public', 'lifecycle_status': 'dead'}},
            {'card_id': 'char_future', 'kind': 'character', 'status': 'approved', 'body': {'name': '终卷剑尊', 'visibility': 'public', 'lifecycle_status': 'unintroduced'}},
        ],
        {'pov': 'char_1', 'characters': ['char_1']},
        pov='char_1',
    )
    assert [c['card_id'] for c in filtered_s5] == ['char_1']


def test_l8_slow_burn_momentum_threshold(tmp_path: Path) -> None:
    """L8: Slow-burn `layered_build` genres tolerate up to 3 build-up chapters without nagging."""
    with Store(tmp_path / 'mom_book', create=True, test_mode=True) as store:
        store.init_project('慢热测试')
        record_chapter_momentum_in_tx(store, branch_id='main', chapter_index=1, ch_body={'payoff_type': '蓄压布局'})
        record_chapter_momentum_in_tx(store, branch_id='main', chapter_index=2, ch_body={'payoff_type': '蓄压布局'})
        store.connection.commit()

        std_adv = build_momentum_advisory_packet(store, branch_id='main', current_chapter=3, pacing_speed='standard')
        slow_adv = build_momentum_advisory_packet(store, branch_id='main', current_chapter=3, pacing_speed='layered_build')
        assert '压抑欠账预警' in std_adv['prompt_block']
        assert '压抑欠账预警' not in slow_adv['prompt_block']


def test_l9_l10_l11_static_material_purification_explicit_use_for_and_lean_step5() -> None:
    """L9/L10/L11: Obsolete 4-scene/fixed-quota materials are blocked; explicit materials carry use_for;
    Step 5B with `chapter_script` renders full script, strips noise walls, and has zero obsolete dogma."""
    for obsolete_key in ('板块91 场景结构检查#每章4场', '板块48#场景分配规则', '122.10_推进速度控制', '板块61#节奏类型选择规则'):
        assert _is_purified_noise({'key': obsolete_key, 'excerpt': '固定每章必须4个场景并强行提速。'}) is True

    rendered_ref = '\n'.join(_render_reference_block({
        'step_materials': [{'key': '124.2_按篇幅划分', 'use_for': '据此规划分卷数量与经历跨度', 'excerpt': '按字数定卷数。'}],
    }))
    # Keep the supplied use with its source and avoid repeating the raw instruction.
    assert '124.2_按篇幅划分' in rendered_ref and rendered_ref.count('据此规划分卷数量与经历跨度') == 1
    assert '按字数定卷数。' not in rendered_ref

    # Step 4 briefing renders current_detailed_chapter & lookahead_chapters cleanly
    b4 = compile_plan_briefing('chapter_card', {
        'chapter_index': 2,
        'current_detailed_chapter': {
            'chapter_index': 2, 'title': '渡口借宿', 'story_time_and_span': '深秋初四暮色至深夜',
            'locations': ['老渡口客栈'], 'event_progression': '林渊在客栈借宿时察觉账房先生神色有异，顺藤摸瓜问出上游封河真相。',
        },
        'lookahead_chapters': [
            {'chapter_index': 3, 'title': '雾江截船', 'locations': ['青江中游'], 'event_progression': '次日清晨乘船遇水匪盘查。'},
        ],
        'world_cursor_prose': '当前书内时间：深秋初四暮色｜主角当前位置：老渡口客栈',
        'dead_or_retired_guard': ['孙虎（char_2，已故）'],
        'recent_chapter_patterns': ['第1章《山道遇险》｜档位:中章｜事件:山道反制'],
    })
    assert '渡口借宿' in b4 and '雾江截船' in b4 and '不提前抢演下章剧情' in b4
    assert b4.index('渡口借宿') < b4.index('邻章前瞻') < b4.index('雾江截船')
    assert '老渡口客栈' in b4 and '孙虎（char_2，已故）' in b4

    # Step 5B with `chapter_script`: full script rendered untruncated, absent cast excluded, attitude_matrix & static_craft suppressed!
    sc_norm = normalize_chapter_card({
        'title': '渡口借宿',
        'pov': 'char_1',
        'characters': ['char_1', 'char_3'],
        'forbidden_spoiler_terms': ['幕后真凶真名'],
        'world_cursor_in': {'time_cursor': '深秋初四暮色', 'protagonist_location': '老渡口客栈'},
        'world_cursor_out': {'time_cursor': '深秋初四子夜', 'protagonist_location': '老渡口客栈二楼客房'},
        'chapter_script': [
            {
                'scene_no': 1,
                'scene_header': '深秋初四暮色｜老渡口客栈大堂，油灯晃着江雾味',
                'present_and_intent': '林渊想打听上游封河口风；掌柜老周想多收半吊房钱又怕惹上官差',
                'action_and_drama_flow': '林渊点了一碗阳春面，借付钱试探封河告示来历，顺口套出巡河官船三日前曾在此停泊。',
                'dialogue_subtext_anchors': '林渊装作南下贩茶客问水路，老周嘴上说风大浪急，眼角却瞟向角落里的青衣客。',
                'pacing_and_skip_notes': '客栈烟火气与问答拉扯从容写实，跳过上楼洗漱琐事。',
                'scene_exit_state': '林渊摸清青衣客正是上游官船随从，退回二楼客房暗中观察码头动静。',
            }
        ],
    })
    b5 = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'scene:scene_ch2_1', 'text': json.dumps(sc_norm, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps({'name': '林渊', 'role': '主角', 'speech_and_habits': '说话克制带试探'}, ensure_ascii=False)},
            {'source': 'card:char_3', 'text': json.dumps({'name': '周掌柜', 'role': '客栈掌柜', 'speech_and_habits': '精明市侩见风使舵'}, ensure_ascii=False)},
            {'source': 'card:char_absent', 'text': json.dumps({'name': '远在京城的丞相', 'role': '幕后大佬', 'life_background': '三千字无关履历'}, ensure_ascii=False)},
            {'source': 'attitude-matrix', 'text': json.dumps([{'name': '木偶冷笑模板', 'dialogue_channel': '哼'}], ensure_ascii=False)},
            {'source': 'kb-references', 'text': json.dumps([{'layer': 'static_craft', 'key': '嘈杂规则墙', 'excerpt': '不要出现'}], ensure_ascii=False)},
            {'source': 'verified-excerpts', 'text': json.dumps({'excerpts': [{'scene_function': 'travel', 'text': '江雾涌上渡口木桩，油灯在风里晃了晃。'}]}, ensure_ascii=False)},
        ],
    })
    assert '本章《视角亲历剧本》' in b5 and '场 1｜老渡口客栈大堂' in b5
    assert '雾江截船' not in b5
    assert '林渊点了一碗阳春面' in b5
    assert '幕后真凶真名' in b5
    assert '周掌柜' in b5
    assert '远在京城的丞相' not in b5
    assert '木偶冷笑模板' not in b5
    assert '嘈杂规则墙' not in b5
    assert '江雾涌上渡口木桩' in b5

    # Zero obsolete dogma in Step 5 & Step 6 core guides
    assert '极简地点定场' not in PRE_WRITE_CRAFT_GUIDE
    assert '极简地点定场' not in REVIEW_PROMPT

    # Live workspace explicit materials smoke check (read-only)
    live_ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    if (live_ws / 'materials_by_step').is_dir():
        pinned = retrieve_explicit_materials(live_ws, 'book_outline', [('124.2', '按总字数规划分卷')])
        assert len(pinned) >= 1 and pinned[0]['use_for'] == '按总字数规划分卷'



def test_book_length_uses_author_choices_with_new_and_frozen_playbooks():
    from copy import deepcopy

    from nw.studio.combo_playbooks import format_playbook_for_step, resolve_runtime_combo_playbook

    profile = {'id': 'male:AT_XUANHUAN', 'main_type': 'AT_XUANHUAN', 'channel': 'male'}
    card = {'combo_profile': profile, 'length_preferences': {'target_words': 1_000_000}}
    initial = resolve_runtime_combo_playbook({'card': card})
    baseline = format_playbook_for_step(initial, 'book_outline')
    assert '2,000–2,500' not in baseline and baseline.count('2,200–3,500') == 1
    initial['product_dna']['scale_and_pacing_matrix']['estimated_chapters'] = '约 400–500 章（单章 2,000–2,500 字）'
    frozen = deepcopy(initial)
    for active in (card, {**card, 'combo_playbook': initial}):
        changed = resolve_runtime_combo_playbook({'card': active},
                                                {'chapter_count': 125, 'volume_count': 3, 'chapter_target_words': 8000})
        prompt = format_playbook_for_step(changed, 'book_outline')
        assert '作者预计 125 章' in prompt and '作者预计 3 卷' in prompt
        assert prompt.count('均章约 8000 字') == 1 and '2,000–2,500' not in prompt
        assert '2,200–3,500' not in prompt
    assert initial == frozen
