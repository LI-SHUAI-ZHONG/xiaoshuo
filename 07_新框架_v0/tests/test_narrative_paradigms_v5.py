"""Comprehensive v5 tests: Classified Multi-Genre Routing (P1-P8), 6 Stage Engines,
8 Craft Modules (M1-M8), Stage-Aware Gate, and all 5 verified architectural bug fixes."""
from __future__ import annotations

import json
from pathlib import Path

from nw.arc_engine import (
    compile_reader_stress_test_briefing,
    format_stress_test_upgrade_note,
    should_rework_from_stress_test,
    validate_reader_stress_test,
)
from nw.cards import save_card
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import compile_plan_briefing, compile_review_or_revise_briefing
from nw.momentum_ledger import build_momentum_advisory_packet
from nw.narrative_paradigms import (
    CRAFT_MODULES,
    PARADIGMS,
    STAGE_ENGINES,
    STEP_EXPLICIT_MATERIAL_SPECS,
    build_stage_aware_gate_prompt,
    format_craft_modules_block,
    format_paradigm_slot_for_step,
    get_explicit_material_specs,
    infer_stage_engine,
    resolve_narrative_paradigm,
    should_run_antagonist_engine,
)
from nw.plot_pacing_specs import build_writer_scene_beat_hint, compile_plot_pacing_spec
from nw.step_materials_reader import retrieve_explicit_materials
from nw.store import Store
from nw.studio.combo_playbooks import compile_product_dna, format_playbook_for_step
from nw.substep_pipeline import (
    build_adaptive_craft_toolbox,
    merge_story_cards_substeps,
    normalize_asymmetric_relations,
    normalize_chapter_card,
    normalize_volume_outline,
    normalize_world_card,
)


def test_eight_paradigms_routing_channel_isolation_and_negated_plugins() -> None:
    """All 8 paradigms P1-P8 route deterministically with strict male/female isolation & negated plugin guard."""
    # P1: Male classical Fanren chronicle; "不靠系统" must NOT mount PLUGIN_SYSTEM!
    p1 = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_XIANXIA', 'tropes': ['TR_FANREN']},
        brief_text='十二岁山村少年拜入地方武门，不靠系统、不靠穿越，一步步踏入修仙界。',
        target_words=1_000_000,
    )
    assert p1['id'] == 'P1'
    assert p1['resolved_channel'] == 'male'
    assert p1['default_stage_engine_ch1'] == 'SE_LIFE_ENTRY'
    assert 'PLUGIN_SYSTEM' not in p1['overlay_plugins']
    assert 'PLUGIN_INFO_GAP' not in p1['overlay_plugins']

    # P2: Male high-conflict Xuanhuan + positive system + clan overlays
    p2 = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_XUANHUAN', 'tropes': ['TR_SHENGJI', 'TR_XITONG', 'TR_JIAZU']},
        brief_text='边城武修激活破限系统并经营家族。',
        target_words=1_000_000,
    )
    assert p2['id'] == 'P2'
    assert 'PLUGIN_SYSTEM' in p2['overlay_plugins']
    assert 'PLUGIN_CLAN' in p2['overlay_plugins']

    # P3: Male urban fast-punchy
    p3 = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_DUSHI', 'tropes': ['TR_SHENHAO', 'TR_XITONG']},
        brief_text='都市打工人觉醒神豪鉴宝系统。',
    )
    assert p3['id'] == 'P3' and p3['pacing_speed'] == 'fast_punchy'

    # P4: Male historical political chess + transmigration info-gap overlay
    p4 = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_LISHI', 'tropes': ['TR_QUANMOU']},
        brief_text='穿越晚唐小吏在藩镇与朝堂之间步步谋局争霸。',
    )
    assert p4['id'] == 'P4' and 'PLUGIN_INFO_GAP' in p4['overlay_plugins']

    # P5: Suspense / mystery case
    p5 = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_XUANYI', 'tropes': ['TR_TANAN']},
        brief_text='雨夜旧楼诡秘规则探案推理。',
    )
    assert p5['id'] == 'P5' and p5['default_stage_engine_ch1'] == 'SE_MYSTERY_CASE'

    # P6: Slice-of-life farming / craft business
    p6 = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_NIANDAI', 'tropes': ['TR_ZHONGTIAN', 'TR_JINGSHANG']},
        brief_text='年代小院种田做豆腐发家致富。',
    )
    assert p6['id'] == 'P6' and p6['default_stage_engine_ch1'] == 'SE_LIFE_ENTRY'

    # P7: Female ancient court / zhaidou strong heroine
    p7 = resolve_narrative_paradigm(
        combo_profile={'channel': 'female', 'main_type': 'AT_GUDAI', 'tropes': ['TR_ZHAIDOU', 'TR_DANVZHU']},
        brief_text='女频嫡女重生宅斗掌家大女主。',
    )
    assert p7['id'] == 'P7' and p7['resolved_channel'] == 'female'
    assert 'PLUGIN_INFO_GAP' in p7['overlay_plugins']

    # P8: Female sweet-pull romance
    p8 = resolve_narrative_paradigm(
        combo_profile={'channel': 'female', 'main_type': 'AT_YANQING', 'tropes': ['TR_TIANCHONG', 'TR_XIANHUN']},
        brief_text='女频都市先婚后爱甜宠情感拉扯。',
    )
    assert p8['id'] == 'P8' and p8['resolved_channel'] == 'female'

    # Micro-short overrides pacing speed to fast_punchy without losing paradigm voice
    p1_short = resolve_narrative_paradigm(
        combo_profile={'channel': 'male', 'main_type': 'AT_XIANXIA', 'tropes': ['TR_FANREN']},
        target_words=20_000,
        length_mode='micro_short',
    )
    assert p1_short['id'] == 'P1' and p1_short['pacing_speed'] == 'fast_punchy'


def test_six_stage_engines_and_antagonist_gating() -> None:
    """Antagonist simulator & duel blueprint are strictly gated OFF on entry/exploration/romance stages."""
    p1 = PARADIGMS['P1']
    p5 = PARADIGMS['P5']
    p8 = PARADIGMS['P8']

    se_entry = infer_stage_engine({'title': '山村离家入派', 'stage_engine': 'SE_LIFE_ENTRY'}, chapter_index=1, paradigm=p1)
    assert se_entry['id'] == 'SE_LIFE_ENTRY'
    assert should_run_antagonist_engine(p1, se_entry) == (False, False)

    se_explore = infer_stage_engine({'title': '后山潜修摸索小瓶', 'stage_engine': 'SE_GROWTH_EXPLORE'}, chapter_index=8, paradigm=p1)
    assert se_explore['id'] == 'SE_GROWTH_EXPLORE'
    assert should_run_antagonist_engine(p1, se_explore) == (False, False)

    se_duel = infer_stage_engine({'title': '墨府摊牌反杀', 'stage_engine': 'SE_ANTAGONIST_DUEL'}, chapter_index=24, paradigm=p1)
    assert se_duel['id'] == 'SE_ANTAGONIST_DUEL'
    assert should_run_antagonist_engine(p1, se_duel) == (True, True)

    se_case = infer_stage_engine({'title': '雨夜停尸房勘验'}, chapter_index=1, paradigm=p5)
    assert se_case['id'] == 'SE_MYSTERY_CASE'
    assert should_run_antagonist_engine(p5, se_case) == (True, False)

    se_rel = infer_stage_engine({'title': '契约婚约试探'}, chapter_index=2, paradigm=p8)
    assert se_rel['id'] == 'SE_RELATIONSHIP_PULL'
    assert should_run_antagonist_engine(p8, se_rel) == (False, False)

    se_chess = infer_stage_engine({'title': '七派秘境大比群戏'}, chapter_index=40, paradigm=p1)
    assert se_chess['id'] == 'SE_FACTION_CHESS'
    assert should_run_antagonist_engine(p1, se_chess) == (True, True)

    # Craft modules M1-M8 formatting & per-step classified slot differentiation
    m_block = format_craft_modules_block(('M1', 'M2', 'M3', 'M4'))
    assert '拿手上的活跨过时距' in m_block and '借本地小人物视角一眼定场' in m_block
    slot_p1_s4 = format_paradigm_slot_for_step(p1, '4b', stage_engine=se_entry)
    slot_p5_s4 = format_paradigm_slot_for_step(p5, '4b', stage_engine=se_case)
    assert 'SE_LIFE_ENTRY' in slot_p1_s4 and '黑衣人破窗' in slot_p1_s4
    assert 'SE_MYSTERY_CASE' in slot_p5_s4 and '碎片物证' in slot_p5_s4


def test_bug1_bug2_bug3_step2_story_cards_and_card_schema(tmp_path: Path) -> None:
    """Bug 1 (independent_subplot_arcs), Bug 2 (relation initial_status/connection_event/evolution_path),
    and Bug 3 (lore_exposition_seeds/appear_stage/stage_engine/paradigm_id schema acceptance)."""
    # Bug 1 + Bug 2: Step 2C new keys survive normalization & merge cleanly
    sub2a = {
        'world_cards': [
            {
                'id': 'world_1',
                'title': '青牛镇与七玄门',
                'rule': '凡俗武林帮派受官府默许自定规矩',
                'limits': '入山门须经体魄与心性试炼',
                'locations': '石溪村、青牛镇、彩霞山',
                'travel_and_connections': '石溪村至青牛镇步行一日，至彩霞山乘马车三日',
                'exploration_hooks': '镇口酒楼常有跑江湖客商打听七玄门招徒消息',
                'lore_exposition_seeds': '七玄门立派百年，与野狼帮为争夺彩霞山矿脉已明争暗斗十余年。',
            }
        ]
    }
    sub2b = {
        'character_cards': [
            {
                'id': 'char_1',
                'name': '周平',
                'role': '十二岁山村少年',
                'appear_stage': '卷一开篇',
                'want': '进镇挣钱贴补家用',
                'speech_and_habits': '话不多，遇生人有些腼腆',
            },
            {
                'id': 'char_2',
                'name': '周三叔',
                'role': '青牛镇酒楼管事',
                'appear_stage': '卷一开篇',
                'want': '借举荐侄子在门派管事面前挣份体面',
                'speech_and_habits': '嗓门洪亮，爱拿镇上见闻显摆',
            },
        ]
    }
    sub2c = {
        'character_relations': [
            {
                'character_id': 'char_1',
                'character_name': '周平',
                'asymmetric_relations': [
                    {
                        'target_id': 'char_2',
                        'target_name': '周三叔',
                        'initial_status': 'existing_bond',
                        'connection_event': '卷一开篇三叔回村带周平去青牛镇参加招徒',
                        'perceived_tier': '镇上见过世面的能干长辈',
                        'surface_attitude': '恭敬听话',
                        'true_attitude': '既感激又有些怕在镇上丢脸',
                        'trust': '信任但不全懂其心思',
                        'shared_history': '过年时三叔曾带回半斤点心',
                        'knows_about_target': '知道三叔在酒楼当管事，不知他在门派外事堂地位其实不高',
                        'evolution_path': '入派后逐渐看清三叔也有难处，情分从依赖变为平和体谅',
                    }
                ],
            }
        ],
        'independent_subplot_arcs': [
            {
                'title': '野狼帮暗探摸底彩霞山',
                'actors': ['char_2'],
                'trigger_window': '卷一中段招徒结束前后',
                'offscreen_actions': '野狼帮派细作混入青牛镇商队收买酒楼伙计探听门派布防',
                'convergence_impact': '数月后七玄门与野狼帮火并波及外门弟子，改写周平去留',
            }
        ],
    }

    merged = merge_story_cards_substeps(sub2a, sub2b, sub2c)
    # Bug 1 check
    sps = merged.get('independent_subplot_arcs')
    assert isinstance(sps, list) and len(sps) == 1
    assert sps[0]['actors'] == ['char_2'] and sps[0]['participating_characters'] == ['char_2']
    assert '卷一中段' in sps[0]['trigger_window'] and '卷一中段' in sps[0]['trigger_event']
    assert '收买酒楼伙计' in sps[0]['offscreen_actions'] and '收买酒楼伙计' in sps[0]['autonomous_actions']
    assert '火并波及外门' in sps[0]['convergence_impact'] and '火并波及外门' in sps[0]['plot_turning_impact']

    # Bug 2 check
    rels = merged['character_cards'][0]['asymmetric_relations']
    assert rels[0]['initial_status'] == 'existing_bond'
    assert '带周平去青牛镇' in rels[0]['connection_event']
    assert '平和体谅' in rels[0]['evolution_path']

    # Direct normalize_asymmetric_relations check
    norm_r = normalize_asymmetric_relations(sub2c['character_relations'][0]['asymmetric_relations'])
    assert norm_r[0]['initial_status'] == 'existing_bond'
    assert norm_r[0]['connection_event'] and norm_r[0]['evolution_path']

    # World lore_exposition_seeds + character appear_stage + cards.py validation
    w_norm = normalize_world_card(sub2a['world_cards'][0])
    assert '七玄门立派百年' in w_norm['lore_exposition_seeds']
    assert merged['character_cards'][0]['appear_stage'] == '卷一开篇'
    assert merged['character_cards'][0]['first_appear_stage'] == '卷一开篇'

    with Store(tmp_path / 'proj', create=True) as store:
        save_card(store, {
            'card_id': 'world_1', 'kind': 'world', 'origin': 'model',
            'body': {
                'title': '青牛镇与七玄门', 'rule': '武林规矩', 'limits': '试炼门槛',
                'lore_exposition_seeds': w_norm['lore_exposition_seeds'], 'visibility': 'public',
            },
        }, expected_version=None)
        save_card(store, {
            'card_id': 'char_1', 'kind': 'character', 'origin': 'model',
            'body': {
                'name': '周平', 'role': '山村少年', 'want': '挣钱养家',
                'appear_stage': '卷一开篇', 'visibility': 'public',
            },
        }, expected_version=None)
        save_card(store, {
            'card_id': 'scene_ch1_1', 'kind': 'scene', 'origin': 'model',
            'body': {
                'title': '山边小村', 'goal': '跟三叔离家进镇', 'pov': 'char_1',
                'stage_engine': 'SE_LIFE_ENTRY', 'paradigm_id': 'P1', 'visibility': 'public',
            },
        }, expected_version=None)


def test_bug4_real_craft_toolbox_and_all_10_substeps_explicit_materials() -> None:
    """Bug 4: Zero empty-shell `三检实文范例` cards in toolbox; 100% explicit materials resolved across 1A..5B."""
    ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    lib_db = ws / 'library' / 'library.db'
    if lib_db.is_file():
        tb_p1 = build_adaptive_craft_toolbox(
            lib_db, ['GENRE_XIANXIA'], limit=6,
            dimensions=('transition_craft', 'plot_turn_design', 'spatial_camera', 'inner_monologue_shift'),
            paradigm_id='P1',
        )
        tb_p5 = build_adaptive_craft_toolbox(
            lib_db, ['GENRE_XUANYI'], limit=6,
            dimensions=('opening_hook', 'plot_turn_design', 'faction_foreshadow'),
            paradigm_id='P5',
        )
        assert len(tb_p1) == 6 and len(tb_p5) == 6
        assert not any('三检实文范例' in x['title'] for x in tb_p1)
        assert not any('三检实文范例' in x['title'] for x in tb_p5)
        assert len({x['title'] for x in tb_p1}) == len(tb_p1)
        assert len({x['title'] for x in tb_p5}) == len(tb_p5)
        assert tb_p1[0]['title'] != tb_p5[0]['title']

    if (ws / 'materials_by_step').is_dir():
        step_map = {
            '1A': 'book_outline', '1B': 'book_outline',
            '2A': 'story_cards', '2B': 'story_cards', '2C': 'story_cards', '2D': 'story_cards',
            '3A': 'volume_outline', '3U': 'volume_outline', '3B': 'volume_outline',
            '4A': 'chapter_card', '4B': 'chapter_card',
            '5B': 'draft_chapter',
        }
        assert set(STEP_EXPLICIT_MATERIAL_SPECS.keys()) == set(step_map.keys())
        for code, st in step_map.items():
            specs = get_explicit_material_specs(code)
            got = retrieve_explicit_materials(ws, st, specs)
            assert len(got) == len(specs), f'Substep {code} missed explicit materials: {got}'
            assert all(item.get('use_for') for item in got)


def test_bug5_director_script_step5_debloat_and_p1_voice_alignment(tmp_path: Path) -> None:
    """Bug 5: 10-field Director Shooting Script renders cleanly, suppresses duplicate synopsis/goal/conflict,
    overrides legacy VOICE_CLASSICAL_EDGE on P1, and flows into Step 6 review benchmark."""
    vol_norm = normalize_volume_outline({
        'title': '第一卷·青牛初行',
        'goal': '离开山村拜入地方门派站稳脚跟',
        'turn': '七玄门试炼后被墨姓老者收入药园',
        'volume_stages': [
            {
                'stage_index': 1, 'id': 'arc_1', 'title': '离家入青牛镇',
                'stage_engine': 'SE_LIFE_ENTRY', 'chapter_range': '1-4',
                'time_span_in_story': '约十日',
                'pacing_and_compression_plan': '日常准备用拿手上的活跨时距，进镇借门丁定场',
                'locations_route': '石溪村→青牛镇→彩霞山脚',
                'protagonist_journey': '周平随三叔离家进镇，初见世面并参加招徒',
            }
        ],
        'detailed_chapters': [
            {
                'chapter_index': 1, 'title': '山边小村',
                'narrative_speed_mix': '概要跨两日→实时家常饭桌→概要启程',
                'turn_and_bridge_craft': '拿手上的活跨过时距 + 小目标撞上新大门',
                'exposition_and_hook_type': '顺着三叔腰间牌子自然交代酒楼与七玄门渊源｜生活小盼头钩',
                'event_progression': '周平砍柴回村听闻三叔归来，一家人商议送他进镇试一试门派招徒。',
            }
        ],
    })
    assert vol_norm['volume_arcs'][0]['stage_engine'] == 'SE_LIFE_ENTRY'
    assert '拿手上的活' in vol_norm['detailed_chapters'][0]['turn_and_bridge_craft']

    ch_norm = normalize_chapter_card({
        'title': '青牛镇',
        'pov': 'char_1',
        'characters': ['char_1', 'char_2'],
        'stage_engine': 'SE_LIFE_ENTRY',
        'paradigm_id': 'P1',
        'goal': '重复的一百字目标段落不该在有剧本时再次塞进第5步',
        'conflict': '重复的冲突概述不该再塞进第5步',
        'planned_result': '重复的结果概述不该再塞进第5步',
        'chapter_synopsis': '这是一段超长重复梗概MARKER_DUP_SYNOPSIS不应该出现在有完整分场剧本的第5步简报里。',
        'chapter_payoff': '重复爽点MARKER_DUP_PAYOFF不该再出现',
        'world_cursor_out': {'time_cursor': '深秋初三傍晚', 'protagonist_location': '青牛镇三叔住处'},
        'forbidden_spoiler_terms': ['夺舍秘术'],
        'chapter_script': [
            {
                'scene_no': 1,
                'narrative_mode': '时间省略跳切 + 实时场景',
                'bridge_in': '借青牛镇门丁张二守门望路的眼光一眼定场，直接跳过一日山路',
                'scene_header': '深秋初三午后｜青牛镇北门石牌坊下，车马喧闹',
                'cast_alive_state': '十二岁周平头回进大镇既新奇又局促；三叔在熟人面前颇显体面',
                'action_and_natural_turn': '进镇正撞见七玄门招徒的青布大旗车队经过，周平看呆了眼，三叔顺口领他去后院安顿',
                'world_exposition_slot': '顺着那面青布七星旗，用两段平实流畅叙述交代七玄门与野狼帮十年纠葛',
                'focus_and_omission': '进镇见世面的烟火气与分层人群写活，途中步行歇脚一笔带过',
                'dialogue_register_and_subtext': '乡土家常口吻为主，叙事占八成、仅留三四句三叔交代规矩的自然对话',
                'exit_momentum': '周平捧着一碗热面，盘算着明早去门派考场能不能闯过关',
            }
        ],
    })
    sc_item = ch_norm['chapter_script'][0]
    assert sc_item['narrative_mode'] == '时间省略跳切 + 实时场景'
    assert sc_item['present_and_intent'] == sc_item['cast_alive_state']
    assert sc_item['action_and_drama_flow'] == sc_item['action_and_natural_turn']

    b5 = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'scene:scene_ch2_1', 'text': json.dumps(ch_norm, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps({'name': '周平', 'role': '山村少年'}, ensure_ascii=False)},
            {'source': 'card:world_1', 'text': json.dumps({'title': '青牛镇', 'lore_exposition_seeds': '七玄门立派百年与野狼帮争矿'}, ensure_ascii=False)},
            {'source': 'voice-spec', 'text': json.dumps({'voice_name': '古典清雅机锋流', 'base_voice_id': 'VOICE_CLASSICAL_EDGE', 'six_dimensions': {'register': '半文半白冷笑道'}}, ensure_ascii=False)},
            {'source': 'kb-references', 'text': json.dumps([{'layer': 'pinned_5b', 'key': '板块54 语言质感轮换', 'use_for': '按速度切换句式', 'excerpt': '慢段舒展，快段利落。'}], ensure_ascii=False)},
        ],
    })
    assert 'MARKER_DUP_SYNOPSIS' not in b5
    assert 'MARKER_DUP_PAYOFF' not in b5
    assert '重复的一百字目标段落' not in b5
    assert '时间省略跳切 + 实时场景' in b5
    assert '借青牛镇门丁张二守门望路的眼光一眼定场' in b5
    assert '顺着那面青布七星旗' in b5
    assert '平实鲜活现场流' in b5
    assert '说书流' not in b5
    assert '半文半白冷笑道' not in b5
    # When chapter_script is ready, Step 5 writer stays clean: suppress lore seeds and rule-code lectures
    assert '七玄门立派百年与野狼帮争矿' not in b5
    assert '板块54 语言质感轮换' not in b5

    # Step 6 review briefing renders chapter_script + world_exposition_slot + forbidden_spoiler_terms
    b6 = compile_review_or_revise_briefing(
        {'items': [{'source': 'scene:scene_ch2_1', 'text': json.dumps(ch_norm, ensure_ascii=False)}]},
        'review',
        '青牛镇北门的石牌坊下尘土飞扬。',
    )
    assert '授权自然背景交代' in b6 and '夺舍秘术' in b6 and '深秋初三傍晚' in b6

    # Plot pacing spec layered_build auto-aligns payoff_ratio & beat hint
    ps = compile_plot_pacing_spec(['GENRE_XIANXIA'], knobs={'pacing_speed': 'layered_build'}, target_words=1_000_000)
    assert ps['knobs']['payoff_ratio'] == 'balanced_arc'
    bh = build_writer_scene_beat_hint(ps, {'title': '山边小村', 'stage_engine': 'SE_LIFE_ENTRY'}, chapter_index=1, scene_index=1)
    assert '开篇稳健入局' in bh['beat_hint'] and '主动反制落子' not in bh['beat_hint']

    # Momentum ledger: P1 SE_LIFE_ENTRY Ch1 does NOT nag for Ch1 golden finger spark; P3 fast_punchy DOES!
    with Store(tmp_path / 'proj_mom', create=True) as store:
        m_p1 = build_momentum_advisory_packet(
            store, current_chapter=1,
            book_outline={'golden_finger': '神秘小绿瓶（催熟灵药）'},
            pacing_speed='layered_build', paradigm_id='P1', stage_engine_id='SE_LIFE_ENTRY',
        )
        assert '绝不强逼奇物发光显威' in m_p1['prompt_block']
        assert '开篇亮剑与金手指高上限火花提醒' not in m_p1['prompt_block']
        m_p3 = build_momentum_advisory_packet(
            store, current_chapter=1,
            book_outline={'golden_finger': '都市神豪系统'},
            pacing_speed='fast_punchy', paradigm_id='P3', stage_engine_id='SE_ANTAGONIST_DUEL',
        )
        assert '开篇亮剑与金手指高上限火花提醒' in m_p3['prompt_block']

    # Step 4.5 stage-aware gate passes grounded SE_LIFE_ENTRY scripts and catches continuity leaks
    gate_prompt = build_stage_aware_gate_prompt(PARADIGMS['P1'], STAGE_ENGINES['SE_LIFE_ENTRY'])
    assert 'SE_LIFE_ENTRY' in gate_prompt and 'cast_authenticity' in gate_prompt
    good_rep = {
        'verdict': 'pass',
        'scores': {
            'cast_authenticity': 5, 'transition_and_turn': 5,
            'paradigm_fit_and_pacing': 4, 'continuity_and_spoiler_guard': 5,
        },
        'weaknesses': [], 'surgical_upgrade': '',
    }
    validate_reader_stress_test(good_rep)
    assert should_rework_from_stress_test(good_rep, chapter_index=1, stage_engine_id='SE_LIFE_ENTRY') is False

    bad_rep = {
        'verdict': 'pass',
        'scores': {
            'cast_authenticity': 3, 'transition_and_turn': 4,
            'paradigm_fit_and_pacing': 4, 'continuity_and_spoiler_guard': 4,
        },
        'weaknesses': ['十二岁少年写成面瘫老特工'], 'surgical_upgrade': '还原真实少年心态',
    }
    assert should_rework_from_stress_test(bad_rep, chapter_index=1, stage_engine_id='SE_LIFE_ENTRY') is True
    assert '十二岁少年' in format_stress_test_upgrade_note(bad_rep, stage_engine_label='凡俗生活与命运入局引擎')

    gate_brief = compile_reader_stress_test_briefing({
        'chapter_index': 2,
        'paradigm_name': 'P1·男频·古典凡人 / 编年历练流',
        'stage_engine_label': 'SE_LIFE_ENTRY·凡俗生活与命运入局引擎',
        'candidate_chapter_card': ch_norm,
        'book_outline': {'core_selling_point': '凡人步步修仙'},
    })
    assert '借青牛镇门丁张二守门望路的眼光一眼定场' in gate_brief

    # Combo Playbook integrates paradigm_id & classified review slot
    dna, qa = compile_product_dna(
        {'id': 'male:AT_XIANXIA:TR_FANREN', 'label': '男频 › 仙侠 › 凡人流', 'channel': 'male', 'main_type': 'AT_XIANXIA', 'tropes': ['TR_FANREN']},
        target_words=1_000_000,
    )
    assert dna['paradigm_id'] == 'P1'
    pb_rev = format_playbook_for_step(
        {'combo_id': 'male:AT_XIANXIA:TR_FANREN', 'version': 1, 'product_dna': dna, 'qa_rubric': qa},
        'review_and_update',
        stage_engine=STAGE_ENGINES['SE_LIFE_ENTRY'],
    )
    assert 'P1 同源审稿尺' in pb_rev and 'SE_LIFE_ENTRY' in pb_rev

    # Stage briefing renders Step 3B narrative_speed_mix & turn_and_bridge_craft
    b4 = compile_plan_briefing('chapter_card', {
        'chapter_index': 1,
        'current_detailed_chapter': vol_norm['detailed_chapters'][0],
    })
    assert '概要跨两日→实时家常饭桌→概要启程' in b4
    assert '拿手上的活跨过时距' in b4
