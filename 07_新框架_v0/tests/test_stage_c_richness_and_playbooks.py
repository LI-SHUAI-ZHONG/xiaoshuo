"""Stage-C regression tests: lossless Step 1-5A card preservation, live genre playbooks,
FDA concept boilerplate purification, toxic/noise material filtering, and review handoff prioritization.
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


def test_step1_to_step4_lossless_nested_card_recovery() -> None:
    from nw.cards import _body
    from nw.substep_pipeline import (
        check_story_cards_richness,
        merge_book_outline_with_contract,
        merge_chapter_card_substeps,
        merge_story_cards_substeps,
        merge_volume_outline_substeps,
        parse_sub5a_translation_plan,
        format_translation_plan_for_writer,
    )
    from nw.workflow_v2 import _normalize_event_closures, _normalize_pacing_table, _normalize_volume_arcs

    # 1. Step 1A + 1B nested bridge
    sub1a = {
        'core_selling_point': '极境破限逆袭',
        'reader_promise': '严密境界标尺与硬核爽感',
        'system_and_cheat_design': {'system_name': '天道破限碑', 'core_mechanic': '九重圆满强破十重'},
        'opening_hook_and_conflict': {'inciting_incident': '执事夺药灭口', 'first_turnaround': '破限反杀'},
    }
    sub1b = {
        'book_title': '破限登天',
        'text': '底层寒门武者林渊觉醒天道破限之核，打破阶层封锁。',
    }
    m1 = merge_book_outline_with_contract(sub1a, sub1b)
    assert m1['title'] == '破限登天'
    assert '天道破限碑' in m1['golden_finger']
    assert '执事夺药灭口' in m1['conflict']
    assert '破限反杀' in m1['opening_hook']

    # 2. Step 2A + 2B + 2C lossless recovery (closing the 95% character data-loss hole)
    sub2a = {
        'world_cards': [
            {
                'id': 'world_map',
                'rule_name': '青云宗外门与矿区舞台地图',
                'core_mechanism': '外门分黑铁矿区、演武坪与庶务堂三处高差格局',
                'behavioral_constraints': {'protagonist_constraints': '未入外门不得擅闯灵气石室'},
                'cost_and_backlash': '越界将触发戒律堂锁拿',
                'institutional_enforcement': '戒律堂执事巡山执掌',
                'narrative_impact': '逼迫主角必须靠大比夺籍跃迁',
                'locations': '黑铁矿道 -> 外门演武坪 -> 庶务堂',
                'scene_visuals': '矿道油灯昏黄、岩壁渗冷雾；演武坪青石开裂、金钟悬崖',
                'factions_and_hierarchy': '内门世家楚氏 > 传功长老派系 > 外门执事 > 矿区杂役',
            }
        ]
    }
    sub2b = {
        'character_cards': [
            {
                'id': 'char_lin',
                'name': '林渊',
                'identity': '黑铁矿区杂役弟子',
                'current_tier': '通脉三重',
                'core_motivation': '打破杂役死籍、夺回三年灵液配额',
                'tone_and_habits': '言语极简冰冷，出手前习惯微转右手食指骨节',
                'attitude_matrix': {'towards_superiors': '守礼扣律', 'towards_peers': '等价交换'},
                'blind_spots_and_flaws': '对无利好意本能戒备',
                'capabilities_and_constraints': {'abilities': ['十重破限拳'], 'hard_constraints': '需高阶气血资粮支撑'},
                'cognition_and_information': {'known': ['门规闭洞条款'], 'unknown': ['楚氏暗盘全貌']},
                'situation': '刚被克扣三年灵液配额',
                'relationships': [
                    {'target_id': 'char_zhao', 'relation_type': '死敌压迫', 'asymmetric_context': '赵坤视其为蝼蚁，不知其已藏破限底牌'}
                ],
            },
            {
                'id': 'char_zhao',
                'name': '赵坤',
                'identity': '外门矿监执事',
                'core_motivation': '吞没灵液讨好楚氏',
                'tone_and_habits': '笑里藏刀，爱敲青铜算盘',
                'situation': '带人封矿夺药',
            },
        ]
    }
    sub2c = {
        'character_relations': [
            {
                'character_id': 'char_lin',
                'name': '林渊',
                'behavioral_anchor': '情绪越稳眼底越冷',
                'core_chips': ['天道破限碑', '楚氏黑令'],
                'hierarchy_attitudes': {'to_superior': {'surface': '垂手听训', 'hidden': '紧盯派系裂痕'}},
                'ooc_redlines': ['绝不无退路情绪化宣战'],
                'vulnerabilities': ['缺高层背书'],
                'world_rule_bindings': ['world_map'],
            }
        ],
        'independent_subplot_arcs': [
            {
                'subplot_id': 'sub_1',
                'title': '执事内讧泄密案',
                'participating_characters': ['char_zhao'],
                'trigger_event': '矿道事败',
                'autonomous_actions': ['赵坤心腹私逃遗落账匣'],
                'plot_turning_impact': '引动戒律堂提前封锁传送阵',
            }
        ],
    }
    m2 = merge_story_cards_substeps(sub2a, sub2b, sub2c)
    assert check_story_cards_richness(m2['world_cards'], m2['character_cards']) == []
    lin = m2['character_cards'][0]
    assert '食指骨节' in lin['speech_and_habits'] and lin['voice'] == lin['speech_and_habits']
    assert '打破杂役死籍' in lin['want']
    assert '守礼扣律' in lin['operating_code'] and '垂手听训' in lin['operating_code']
    assert '天道破限碑' in lin['character_depth']
    assert '绝不无退路情绪化宣战' in lin['ooc_redline']
    assert len(lin['asymmetric_relations']) == 1 and lin['asymmetric_relations'][0]['target_name'] == '赵坤'
    zhao = m2['character_cards'][1]
    assert any('执事内讧泄密案' in m['stage'] for m in zhao.get('arc_milestones', []))
    assert len(m2.get('independent_subplot_arcs', [])) == 1

    # 3. Step 3A + 3B lossless recovery (`plot_progression` -> `volume_arcs`, dict roadmap -> clean strings)
    sub3a = {
        'volume_title': '第一卷：外门破限',
        'core_pitch': '从矿区杂役破限登顶外门大比',
        'opening_situation': {'protagonist_state': '被克扣配额', 'immediate_crisis': '执事灭口'},
        'plot_progression': {
            'stage_1_rise': {'chapter_range': '第1-8章', 'core_events': '矿道破限反杀立威'},
            'stage_2_midterm': {'chapter_range': '第9-20章', 'core_events': '大比连挑世家天骄'},
            'stage_3_climax': {'chapter_range': '第21-30章', 'core_events': '夺上品地煞穴'},
        },
        'cost_and_resource_ledger': {'life_and_physical_costs': ['消耗血参补气血'], 'loot_and_estate_carryover': ['楚氏黑令延续至第二卷']},
        'ending_status_and_transition': {'protagonist_ending_status': '通脉极境', 'world_state_displacement': '楚氏外门暗网崩塌', 'hook_for_volume_2': '古魔窟杀机开启'},
    }
    sub3b = {
        'chapter_roadmap': [
            {'chapter_number': 1, 'chapter_title': '矿道破限', 'pacing_type': '重', 'main_action': '反杀执事', 'hook_and_payoff': '黑令发烫', 'technique_applied': '压阶反杀三拍'}
        ],
        'pacing_table': [
            {'chapter_number': 1, 'chapter_title': '矿道破限', 'pacing_type': '重', 'main_action': '反杀执事', 'hook_and_payoff': '黑令发烫', 'technique_applied': '压阶反杀三拍'}
        ],
    }
    m3 = merge_volume_outline_substeps(sub3a, sub3b)
    arcs = _normalize_volume_arcs(m3.get('volume_arcs'))
    pt = _normalize_pacing_table(m3.get('pacing_table'))
    assert len(arcs) == 3
    assert m3['goal'] == '从矿区杂役破限登顶外门大比'
    assert '楚氏外门暗网崩塌' in m3['ending_shift']
    assert '古魔窟杀机开启' in m3['volume_promises']
    assert len(m3['text']) > 120
    assert isinstance(m3['chapter_roadmap'][0], str) and '第1章《矿道破限》' in m3['chapter_roadmap'][0]
    assert pt[0]['chosen_craft'] == '压阶反杀三拍'

    # 4. Step 4A + 4B lossless recovery (moods, goals, beats, payoff, hook, leverage + cards.py schema validation!)
    sub4a = {
        'characters': [
            {'character_id': 'char_lin', 'name': '林渊', 'initial_mood': '沉冷如铁', 'immediate_goal': '逼出物证反杀'},
            {'character_id': 'char_zhao', 'name': '赵坤', 'initial_mood': '志得意满', 'leverage_and_stakes': '借矿难灭口'},
        ],
        'time_space_positioning': {'primary_location': '第七黑铁矿道', 'timeline': '戌时暴雨夜', 'environmental_conditions': '碎石塌方烟尘弥漫'},
        'pov': 'char_lin',
        'pov_boundaries_and_revelation': {'perceptual_limits': '仅知眼前暗桩不知内门全盘', 'revelation_order': '先炸矿再亮残片'},
        'foreshadowing_and_scene_planning': {'planted_foreshadows': ['楚氏黑令异动']},
    }
    sub4b = {
        'chapter_title': '极境十重，熔炉吞天',
        'chapter_outline': '矿道残壁碎裂，林渊临阵破限反杀暗桩并当众掷出爆灵符残片赢得外门名分。',
        'payoff_and_hook': {'payoff': '八脉齐开震慑全场，当场赐下外门腰牌', 'hook': '传功长老冷声传音警告庶务堂已扣死石室'},
        'cost_and_compensation': {'immediate_cost': '耗尽百年血参', 'systemic_friction': '彻底得罪楚氏'},
        'golden_finger_state': {'talent_name': '破限天碑', 'evolution_result': '引气诀破限第十重'},
        'plot_beats': [
            {'beat_order': 1, 'beat_type': '起·破壁杀局', 'summary': '暗桩破壁灭口'},
            {'beat_order': 2, 'beat_type': '爆·破限反杀', 'summary': '林渊一拳轰碎护体罡气'},
        ],
    }
    m4 = merge_chapter_card_substeps(sub4a, sub4b)
    assert m4['title'] == '极境十重，熔炉吞天'
    assert m4['location'] == '第七黑铁矿道'
    assert m4['character_initial_moods']['char_lin'] == '沉冷如铁'
    assert m4['character_goals']['char_lin'] == '逼出物证反杀'
    assert '八脉齐开' in m4['chapter_payoff'] and '庶务堂' in m4['chapter_hook']
    assert '破限天碑' in m4['leverage_note']
    assert len(_normalize_event_closures(m4['event_closures'])) == 2
    assert all(isinstance(b, str) for b in m4['plot_beats'])
    # Validate chapter card schema in cards.py accepts promise_plan & character_goals cleanly
    ch_schema_sample = {
        'title': m4['title'],
        'goal': m4['chapter_synopsis'],
        'consequence': '夺下外门腰牌',
        'promise_plan': m4['promise_plan'],
        'character_goals': m4['character_goals'],
        'character_initial_moods': m4['character_initial_moods'],
        'event_closures': _normalize_event_closures(m4['event_closures']),
        'plot_beats': m4['plot_beats'],
    }
    assert _body('chapter', ch_schema_sample)['title'] == '极境十重，熔炉吞天'

    # 5. Step 5A resilient parsing (<think> wrapper + mild trailing truncation salvage!)
    raw_5a = (
        '<think>分析节奏与多机位切换...</think>\n'
        '```json\n'
        '{"scene_focus": "矿道破限反杀与长老震场", "rhythm_gear_plan": "高压爆发后直切授牌", '
        '"beats": [{"title": "暗桩破壁", "action": "林渊借暗影反击斩杀先头暗桩", "outcome": "震慑楚鹰"}'
    )
    plan_5a = parse_sub5a_translation_plan(raw_5a)
    assert plan_5a is not None
    assert plan_5a['scene_focus'] == '矿道破限反杀与长老震场'
    assert len(plan_5a['beat_translations']) == 1
    wblock = format_translation_plan_for_writer(plan_5a)
    assert '矿道破限反杀与长老震场' in wblock and '暗桩破壁' in wblock


def test_runtime_combo_playbook_concept_purification_and_material_filter() -> None:
    from nw.context.stage_briefings import format_project_card_prose
    from nw.step_materials_reader import _is_purified_noise, retrieve_step_materials
    from nw.studio.combo_playbooks import format_playbook_for_step, resolve_runtime_combo_playbook

    ref = {
        'instruction': '这是本书项目卡。',
        'card': {
            'title': '破限登天',
            'author_idea': '玄幻高武升级流+系统流，武技圆满强破十重极境，杀伐果断。',
            'genres': [
                {
                    'id': 'GENRE_XUANHUAN',
                    'name': '玄幻',
                    'definition': '东方高武修炼幻想',
                    'concept_guide': (
                        '核心武道体系：肉身破限、气血威压与阶层跃升。\n'
                        '道具/器物/资源概念与用法：晋阶辅材。购得或以资格换取，最终结果取决于受测者和环境。'
                        '；改良型修行耗材。分别设定总剂量、副作用阈值、适用对象和长期使用待验项。'
                    ),
                    'includes': [
                        '晋阶辅材。最终结果取决于受测者和环境。',
                        '高武境界体系与越阶反杀',
                    ],
                }
            ],
        },
    }

    # 1. Runtime playbook auto-compiles Gaowu+System DNA + 35-genre technique pack even with 0 DB rows!
    pb = resolve_runtime_combo_playbook(ref)
    assert pb is not None and pb['combo_id'].startswith('auto:male:')
    for sid in ('book_outline', 'story_cards', 'volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'):
        txt = format_playbook_for_step(pb, sid)
        assert txt, f'empty playbook for {sid}'
    draft_pb = format_playbook_for_step(pb, 'draft_chapter')
    ch_pb = format_playbook_for_step(pb, 'chapter_card')
    assert '破限' in draft_pb and '多机位' in draft_pb
    # The chapter designer receives the selected POV and disclosure method.
    # Sentence-level prose techniques are reserved for the writer.
    assert '视角与分场参考' in ch_pb and '谁知道什么' in ch_pb
    assert '消息传递到哪一步' in format_playbook_for_step(pb, 'chapter_card', substep='4A')

    # 2. Concept boilerplate purified in BOTH full and compact modes while real lore survives
    full_prose = format_project_card_prose(ref, compact_concept_guide=False)
    compact_prose = format_project_card_prose(ref, compact_concept_guide=True)
    assert '核心武道体系' in full_prose and '高武境界体系' in full_prose
    for bad_tok in ('晋阶辅材', '受测者', '副作用阈值', '长期使用待验项'):
        assert bad_tok not in full_prose
        assert bad_tok not in compact_prose

    # 3. Toxic/noise material filters block 111.1 self-mutilation trap, C0000x graph edges, SCENE_COMBO_, and mismatched GENRE_*
    assert _is_purified_noise({'key': '111.1_核心象征物', 'excerpt': '示例：碎玉象征代价换成长——每用一次身体裂一次'}) is True
    assert _is_purified_noise({'key': 'C00042', 'excerpt': '状态变化边'}) is True
    assert _is_purified_noise({'key': 'SCENE_COMBO_GENRE_XIANSHI_4064', 'excerpt': '现实场景元素组合'}) is True
    assert _is_purified_noise({'key': 'GENRE_TONGHUA', 'excerpt': '童话与寓言'}, genre_ids=['GENRE_XUANHUAN']) is True
    assert _is_purified_noise({'key': '112.3_开篇场景选择', 'excerpt': '从平衡被打破之前一刻开始'}, genre_ids=['GENRE_XUANHUAN']) is False

    ws = Path(__file__).resolve().parents[1] / 'workspace'
    if (ws / 'materials_by_step').is_dir():
        hits = retrieve_step_materials(
            ws, 'book_outline', '核心象征物 111.1 碎玉 开篇场景选择 112.3',
            limit=6, purify=True, genre_ids=['GENRE_XUANHUAN'],
        )
        # Keep the original definition. The imported example belongs to a different book.
        assert not any('碎玉' in h['excerpt'] or '身体裂一次' in h['excerpt'] for h in hits)
        for hit in hits:
            if hit['key'] == '111.1_核心象征物':
                assert '承载主题意义' in hit['excerpt']
        assert not any(h['key'].startswith(('SCENE_COMBO_', 'GENRE_TONGHUA')) for h in hits)


def test_self_run_edge_case_fixes_six_guards() -> None:
    """Verify the 6 subtle production edge cases caught during the full Stage-C self-run:
    1. `_REALM_TOKEN_RE` never slices generic '境界' (e.g. '差了一重硬境界') into a fake realm.
    2. `PRE_FEATURE_TRAIT_DRIFT` skips kinship nouns ('父亲断臂') and perpetrator harm verbs ('周烈构陷...断臂').
    3. `format_project_card_prose` strips residual FDA clauses and deduplicates inherited child genre guides.
    4. `_format_numbered_paragraphs` aligns 1-to-1 with `spot_fix.segment_prose` across single-newline blocks.
    5. `story_extract` passes `purify=True` so Step 6 state extraction blocks C0xxxx edges & 碎玉 examples.
    6. `_spot_fix_revise` renders project_card_reference via `format_project_card_prose` (not raw JSON).
    """
    from nw.context.stage_briefings import _format_numbered_paragraphs, format_project_card_prose
    from nw.pre_review_gate import run_pre_review_gate
    from nw.spot_fix import segment_prose

    # 1 & 2: Pre-review gate false-positive fixes
    prose_edge = (
        '沈苍站在黑铁战台边，清楚自己比锻骨六重还差了一重硬境界。\n\n'
        '三年前周烈借军械炸炉构陷父亲断臂背债，这笔账他记到现在。'
    )
    rep = run_pre_review_gate(
        None,
        'sc_edge',
        prose_edge,
        allowed_realms=['锻骨境', '换血境', '罡劲境'],
        extra_canonical_names={'沈苍', '周烈', '沈铁山'},
        exclusive_trait_owners={'断臂': '沈铁山'},
    )
    codes = [i['code'] for i in rep.get('issues', [])]
    assert 'PRE_UNDEFINED_REALM' not in codes, codes
    assert 'PRE_FEATURE_TRAIT_DRIFT' not in codes, codes

    # True drift MUST still be caught
    prose_true_drift = '周烈抬手抚过自己断臂袖口，阴冷一笑。'
    rep_drift = run_pre_review_gate(
        None,
        'sc_drift',
        prose_true_drift,
        extra_canonical_names={'沈苍', '周烈', '沈铁山'},
        exclusive_trait_owners={'断臂': '沈铁山'},
    )
    assert any(i['code'] == 'PRE_FEATURE_TRAIT_DRIFT' for i in rep_drift.get('issues', []))

    # 3: Residual FDA boilerplate & parent/child genre deduplication
    dup_ref = {
        'card': {
            'title': '破限登天',
            'genres': [
                {
                    'id': 'GENRE_XUANHUAN',
                    'name': '玄幻',
                    'concept_guide': (
                        '【玄幻·类型概念提示（模糊参考，防跑偏）】\n'
                        '道具/器物/资源概念与用法：晋阶辅材。购得或以资格换取，在转换仪式中消耗，用于稳定过程或降低失败风险。\n'
                        '能力体系：分层修行体系。以现场证据展示阶位差距。'
                    ),
                    'corpus_binding': {'craft_highlights': ['实战技巧A', '实战技巧B']},
                },
                {
                    'id': 'SUB_XUANHUAN_12',
                    'name': '升级流',
                    'concept_guide': (
                        '【升级流·类型概念提示（模糊参考，防跑偏）】\n'
                        '道具/器物/资源概念与用法：晋阶辅材。购得或以资格换取，在转换仪式中消耗，用于稳定过程或降低失败风险。\n'
                        '能力体系：分层修行体系。以现场证据展示阶位差距。'
                    ),
                    'corpus_binding': {'craft_highlights': ['实战技巧A', '实战技巧B']},
                },
            ],
        },
    }
    full_p = format_project_card_prose(dup_ref, compact_concept_guide=False)
    compact_p = format_project_card_prose(dup_ref, compact_concept_guide=True)
    assert '在转换仪式中消耗' not in full_p and '在转换仪式中消耗' not in compact_p
    assert full_p.count('以现场证据展示阶位差距') == 1
    assert compact_p.count('以现场证据展示阶位差距') == 1
    assert full_p.count('实战技巧A') == 1

    # 4: Review [P#] numbering matches spot_fix.segment_prose 1-to-1 with single-newline panel blocks
    panel_prose = (
        '第一段。\n\n'
        '面板刷新：\n【境界：锻骨六重】\n【武学：崩山铁拳】\n【破限源点：0.0】\n\n'
        '第三段目标正文。'
    )
    segs = segment_prose(panel_prose)
    numbered = _format_numbered_paragraphs(panel_prose, numbered=True)
    target_idx = next(s['index'] for s in segs if '第三段目标正文' in s['text'])
    assert f'[P{target_idx}] 第三段目标正文。' in numbered

    # 5 & 6: Static verification that story_extract uses purify=True & novel_scene uses format_project_card_prose
    src_root = Path(__file__).resolve().parents[1] / 'src' / 'nw'
    extract_src = (src_root / 'story_extract.py').read_text(encoding='utf-8')
    assert 'purify=True' in extract_src
    scene_src = (src_root / 'novel_scene.py').read_text(encoding='utf-8')
    assert 'format_project_card_prose' in scene_src

