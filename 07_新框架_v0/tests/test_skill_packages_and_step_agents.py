# -*- coding: utf-8 -*-
"""Regression & integrity tests for non-restrictive 3-layer Skills, model-selected addons, Step 5A slimness, and story readiness."""
from __future__ import annotations

import json
from pathlib import Path

from nw.context.briefing_compiler import compile_writer_briefing
from nw.skill_loader import (
    ADDON_SKILL_IDS,
    CORE_SKILL_IDS,
    GENRE_SKILL_IDS,
    audit_skill_packages,
    audit_step5_slimness,
    load_skill,
    render_step5_compact_principles,
    resolve_genre_skills,
)
from nw.step_agents import (
    audit_story_pipeline_readiness,
    build_step5b_light_edit_packet,
    build_step_agent_packet,
    evaluate_review_agent,
    verify_all_skills_and_agents,
)


def test_all_three_skill_layers_pass_anti_deletion_and_genre_agnostic_audit() -> None:
    report = verify_all_skills_and_agents()
    assert report['passed'] is True, f"Skill audit failed: {report['skill_audit']['issues']}"
    assert len(report['agents']) == 6
    audit = audit_skill_packages()
    assert audit['passed'] is True
    assert audit['core_count'] == len(CORE_SKILL_IDS) == 6
    assert audit['genre_count'] == len(GENRE_SKILL_IDS) == 15
    assert audit['addon_count'] == len(ADDON_SKILL_IDS) == 4
    assert audit['skills_count'] == 25
    for sid in CORE_SKILL_IDS:
        pkg = load_skill(sid)
        assert pkg['manifest']['bound_materials'], f'{sid} missing bound_materials'
        assert pkg['manifest'].get('genre_agnostic') is True
        assert len(pkg['core_rules']) >= 3
    # Step 5 core skill MUST stay ultra-slim (Xingyue 3-question lens <= 420 chars)
    s5_md = load_skill('step05_draft_prose')['content']
    assert len(s5_md) <= 420
    assert '我在人物里面吗' in s5_md and '这一段往前挪了吗' in s5_md and '读者已经看懂了吗' in s5_md


def test_step5_stays_ultra_slim_and_only_mounts_model_selected_addons() -> None:
    compact = render_step5_compact_principles()
    assert '我在人物里面吗' in compact
    assert '这一段往前挪了吗' in compact
    assert len(compact) <= 180

    # Optional Step 5B light editor defaults cleanly to PASS_UNTOUCHED
    pkt5b = build_step5b_light_edit_packet('测试正文一段。', pov_name='沈砚', source_names=('沈砚',))
    assert pkt5b['agent']['optional'] is True
    assert pkt5b['agent']['default_action'] == 'PASS_UNTOUCHED'
    assert 'PASS_UNTOUCHED' in pkt5b['system_prompt']

    base_payload = {'items': [
        {'source': 'project_card_reference', 'text': json.dumps({'card': {
            'title': '测试书',
            'combo_profile': {'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': [], 'tropes': ['TR_FANREN']},
        }}, ensure_ascii=False)},
        {'source': 'scene:1', 'text': json.dumps({
            'title': '试章', 'pov': 'c1', 'narrative_person': 'third_limited',
            'chosen_craft': '先压死局再凭听石绝活翻盘，章尾激活旧石片金手指',
            'skip_fast': '赶路寒暄与无关衣着描写一句滑过',
            'solo_thinking_and_prep': '夜深独处时陈墨试探旧石片，发现能吸干废灵石粉转化为纯净灵气。',
            'chapter_script': [{'scene_no': 1, 'scene_craft': '直入冲突硬碰硬', 'action_and_natural_turn': '主角凭手艺破局并激活金手指。'}],
        }, ensure_ascii=False)},
        {'source': 'card:c1', 'text': json.dumps({
            'id': 'c1', 'name': '陈墨', 'role': '主角',
            'arc_type': 'positive',
            'arc_milestones': [
                {'stage': '在磨石棚忍气吞声求活', 'status': 'done', 'chapter': 0},
                {'stage': '亮手艺破死局并握住异宝金手指', 'status': 'active', 'trigger': '三方暗裂逼锤'},
            ],
        }, ensure_ascii=False)},
    ]}

    # 1. When Step 4 does NOT request extra addons, Step 5 mounts 0 addons and passes slimness guard!
    pkt_default = build_step_agent_packet('step5', base_payload)
    assert pkt_default['agent']['addons_mounted'] == []
    assert pkt_default['slimness_audit']['passed'] is True, f"Slimness failed: {pkt_default['slimness_audit']}"
    assert pkt_default['slimness_audit']['system_chars'] <= 400
    assert pkt_default['slimness_audit']['section4_chars'] <= 640
    # Zero stacked stickers, zero ban words, zero mid-sentence truncation in Section 4!
    assert '反杂碎红线' not in pkt_default['user_prompt']
    assert '题材用字' not in pkt_default['user_prompt']
    assert '流派默认刀法' not in pkt_default['user_prompt']
    assert 'OP-S5-' not in pkt_default['user_prompt']
    assert '奇幻（）：' not in pkt_default['user_prompt']
    assert '当前弧光阶段' in pkt_default['user_prompt']
    assert '主角戏眼、独处心思与临场盘算' in pkt_default['user_prompt']
    assert '【本书题材制法·凡人流 / 传统修仙 / 苟道长生】' in pkt_default['user_prompt']
    assert '【本场情境触发·' not in pkt_default['user_prompt']

    # 2. When Step 4 model explicitly selects 1 or multiple addons (`selected_skills`), Step 5 mounts ONLY those!
    chosen_payload = json.loads(json.dumps(base_payload, ensure_ascii=False))
    sc_obj = json.loads(chosen_payload['items'][1]['text'])
    sc_obj['selected_skills'] = ['high_stakes_confrontation', 'solo_mind_and_aftermath']
    chosen_payload['items'][1]['text'] = json.dumps(sc_obj, ensure_ascii=False)
    pkt_chosen = build_step_agent_packet('step5', chosen_payload)
    assert pkt_chosen['agent']['addons_mounted'] == ['high_stakes_confrontation', 'solo_mind_and_aftermath']
    assert '【本场情境触发·高压交锋与干脆落定】' in pkt_chosen['user_prompt']


def test_story_pipeline_readiness_catches_flat_scripts_and_passes_gripping_chapters() -> None:
    flat = audit_story_pipeline_readiness(
        step1_outline={'title': '平淡日常'},
        step4_scene={'title': '散步', 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '上山散步看风景回家睡觉。'}]},
    )
    assert flat['ready'] is False
    assert len(flat['advisories']) >= 3

    gripping = audit_story_pipeline_readiness(
        step1_outline={'core_selling_point': '抠门免赔触发三倍骨纹爆发', 'golden_finger': '免赔赔率系统', 'book_mainline': '底层高三生横推武考揭开骨纹秘密'},
        step4_scene={
            'title': '三号靶',
            'obstacle_and_reversal': '教官暗箱塞老旧靶想把名额给外甥，主角逼出免赔公证一拳打爆918kg',
            'chapter_payoff': '系统激活+打穿测力柱+二楼偷拍警告与门缝皮鞋钩子',
            'chosen_craft': '前段反差对白逼免赔，中段三拍爆靶，尾段冷悬念',
            'skip_fast': '跳过地铁排队与前二十人普通挥拳',
        },
    )
    assert gripping['ready'] is True
    assert gripping['advisories'] == []


def test_multi_step_genre_isolation_and_step4_optional_skills_catalog() -> None:
    pkt_rom_s1 = build_step_agent_packet('step1', {
        'idea': '豪门契约先婚后爱，两人因项目被迫共事、旧账未清',
        'combo_profile': {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_HAOMEN'], 'tropes': ['TR_XIANHUN']},
    })
    assert pkt_rom_s1['agent']['genre_skills_mounted'] == ['modern_romance']
    assert '男女主为何互相吸引又为何横着现实障碍' in pkt_rom_s1['system_prompt']
    assert '凡人入仙途' not in pkt_rom_s1['system_prompt']

    # Step 4 receives optional skills shelf so model can choose 0, 1, or multiple freely!
    pkt_sus_s4 = build_step_agent_packet('step4', {
        'combo_profile': {'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': ['AT_XINGZHEN'], 'tropes': ['TR_TANAN']},
        'scene': {'title': '反锁诊室', 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '发现反常物证与矛盾口供。'}]},
    })
    assert pkt_sus_s4['agent']['genre_skills_mounted'] == ['suspense_mystery']
    assert '口供与物证矛盾' in pkt_sus_s4['system_prompt']
    assert '可选专项技能架' in pkt_sus_s4['system_prompt']

    primary, secondary = resolve_genre_skills(
        combo_profile={'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GAOXIAO'], 'tropes': ['TR_FANREN', 'TR_DIHUA']},
    )
    assert primary == 'mortal_xianxia'
    assert secondary == ('light_comedy_entertainment',)
    assert resolve_genre_skills() == (None, ())


def test_step_agent_isolated_packet_snapshot_and_pov_addon_mounting(tmp_path: Path) -> None:
    base_payload = {'items': [
        {'source': 'scene:1', 'text': json.dumps({
            'title': '单视角章', 'pov': 'c1', 'narrative_person': 'third_limited',
            'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '主视角推进。'}],
        }, ensure_ascii=False)},
        {'source': 'card:c1', 'text': json.dumps({'id': 'c1', 'name': '林砚', 'role': '主角'}, ensure_ascii=False)},
    ]}
    pkt_single = build_step_agent_packet('step5', base_payload, snapshot_dir=tmp_path)
    assert pkt_single['agent']['pov_addon_mounted'] is False
    assert (tmp_path / 'step5_step05_draft_prose_prompt.md').is_file()

    multi_payload = {'items': [
        {'source': 'scene:2', 'text': json.dumps({
            'title': '切视角章', 'pov': 'c1', 'narrative_person': 'third_limited',
            'secondary_pov_beats': [{'pov': '周长顺', 'beat': '章尾短切'}],
            'chapter_script': [
                {'scene_no': 1, 'action_and_natural_turn': '主视角破局。'},
                {'scene_no': 2, 'scene_pov': '周长顺', 'scene_pov_mode': 'secondary_pov_cut', 'action_and_natural_turn': '反派落子。'},
            ],
        }, ensure_ascii=False)},
        {'source': 'card:c1', 'text': json.dumps({'id': 'c1', 'name': '林砚', 'role': '主角'}, ensure_ascii=False)},
    ]}
    pkt_multi = build_step_agent_packet('step5', multi_payload)
    assert pkt_multi['agent']['pov_addon_mounted'] is True
    assert '视角与人称切换' in pkt_multi['system_prompt']


def test_review_agent_distinguishes_mechanical_name_log_from_natural_name_starts() -> None:
    mechanical_prose = '\n\n'.join([
        '林砚走近河岸，看了一眼浑浊的急水。',
        '周长顺转过身，冷冷打量着岸边两条旧船。',
        '林老栓放下粥碗，快步迎到石阶旁边。',
        '林砚拿起刷子，把木缝里的旧麻丝挑了出来。',
        '周长顺抬起手，示意身后两人往前靠拢。',
        '林老栓退后半步，声音里带着几分压不住的急色。',
        '林砚指着官船尾侧，点出吃水线偏了半寸。',
        '周长顺停下脚步，转头看向船夫掀开的舱板。',
        '林老栓站在棚口，目光一直落在孙子背影上。',
        '林砚跳上甲板，三两下把木楔砸进裂缝里。',
        '周长顺踩了踩船板，脸上神色松缓了几分。',
        '林老栓长舒一口气，把干鱼篓抬到岸边。',
        '林砚关上棚门，把暗格里的黑木匣抱回土屋。',
        '周长顺转身登船，顺着秋雾往上游撑远了。',
    ]) * 2
    res_bad = evaluate_review_agent(
        mechanical_prose,
        genre_ids=['GENRE_XIANXIA'],
        pov_name='林砚',
        character_names=['林砚', '周长顺', '林老栓'],
    )
    assert res_bad['passed'] is False
    assert any(i['code'] == 'PRE_PROTAGONIST_NAME_REPETITION' for i in res_bad['blocking_issues'])

    natural_with_names = '\n\n'.join([
        '秋雨刚停，青溪水位还没退，院里已经飘起早饭的米香。',
        '林砚把刚修好的木桨靠在墙边，心里却还在琢磨昨晚听见的那半句风声。',
        '“今秋抽成加三成，老渡船也先撬开底板查一查。”',
        '周长顺站在石阶上说完这话，目光直接越过老人落到了年轻人身上。',
        '屋檐水滴在青石上噼啪作响，院里一时静得听得见河水翻涌。',
        '“官船尾吃水偏了半寸，再等一炷香，底舱的药草就得全泡坏。”',
        '林砚没去拦那两个拎撬棍的杂役，只朝十丈外的官船抬了抬下巴。',
        '船夫掀开舱板的一瞬，混着泥腥的浑水果然已经漫过脚踝。',
        '“我替执事封死漏口，换老渡船免拆、今月加税勾销。”',
        '周长顺盯着他看了一息，终于挥手叫停了浅滩边的杂役。',
        '木楔砸进裂缝的闷响落定，翻涌的浑水渐渐止住。',
        '官船离岸后，林砚独自关上棚门，把刚才暗中记下的异样在心里又过了一遍。',
    ]) * 2
    res_good = evaluate_review_agent(
        natural_with_names,
        genre_ids=['GENRE_XIANXIA'],
        pov_name='林砚',
        character_names=['林砚', '周长顺', '林老栓'],
    )
    assert not any(i['code'] == 'PRE_PROTAGONIST_NAME_REPETITION' for i in res_good['blocking_issues'])


def test_five_point_reconciliation_transitions_clean_craft_and_no_meta_explanations() -> None:
    """Locks in the holistic Xingyue-style situational integrated material pack:
    1) Protagonist's own lived time (`focus_and_omission`, `time_and_span`, `spatial_anchor`, `emotional_arc`,
       `character_initial_moods`) and full director scene fields (`bridge_in`, `dialogue_filter_result`,
       `causal_order_note`, `turn_lens_and_foreshadow`, `camera_direction`) pass cleanly into Step 5A;
    2) Micro-action / expression craft cards are PRESERVED with Xingyue situational guidance (never blindly
       deleted by regex!), mutually exclusive with verified_excerpts;
    3) Original 05_写正文 materials (`kb_references`) and un-quarantined `127.9–127.12` reconnect cleanly;
    4) SEVEN_PARAGRAPH_CRAFT_CUE (direct location transitions) restored; zero forced '大白话' or negative bans;
    5) Redundant chapter_causal_spine & academic arc trigger labels suppressed while rich character/world fields
       (`life_background`, `shared_history`, `values_and_worldview_scale`, `golden_finger`, `cost`, `resources`) stay intact.
    """
    import re
    from nw.operational_cards import is_quarantined_material_key
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    s5_md = load_skill('step05_draft_prose')['content']
    assert '大白话' not in s5_md and '大白话' not in CHANNEL2_VALVE_WRITER_PROMPT
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', s5_md)
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)
    assert '过往经历' in s5_md and '转场可直接从新地点写起' in s5_md and '细微动作' in s5_md
    assert '独自试错' in s5_md and '独自试错' in CHANNEL2_VALVE_WRITER_PROMPT
    assert is_quarantined_material_key('127.9_设计转化为对话的操作规则') is False
    assert is_quarantined_material_key('127.12_设计转化的篇幅控制') is False
    assert is_quarantined_material_key('7.4_情感与身体反应') is True

    base_items = [
        {'source': 'project_card_reference', 'text': json.dumps({'card': {
            'title': '残炉',
            'combo_profile': {'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': [], 'tropes': ['TR_FANREN']},
        }}, ensure_ascii=False)},
        {'source': 'scene:1', 'text': json.dumps({
            'title': '冷灰', 'pov': 'c1', 'chapter_index': 1, 'narrative_person': 'third_limited',
            'chapter_causal_spine': '孙执事欲借炸炉拿沈砚平账，沈砚拆穿冷热掺炉保命并触发古碗吞火。',
            'time_and_span': '傍晚接炉至深夜守炉试错，次日清晨开炉验丹',
            'spatial_anchor': '青岚宗外门废丹房石台与后灶冷炉',
            'emotional_arc': '沉静受压 → 深夜试错绷紧蓄压 → 开炉暗松 → 暗青细沙骤寒',
            'character_initial_moods': {'c1': '隐忍警觉，防着丹堂旧账砸到头上'},
            'chosen_craft': '给足主角深夜独自守炉试错的实时时间，暗流交锋精准用细微动作',
            'skip_fast': '跳过进门通报与无用衣着描写',
            'chapter_script': [{
                'scene_no': 1,
                'scene_header': '外门废丹房',
                'bridge_in': '承接前院杂役散工后的冷灶静气压迫',
                'focus_and_omission': '重点等时写透主角深夜独自试碗、压火失败再临场变招的实时过程，绝不用次日清晨硬跳',
                'camera_direction': '前两句短段立废丹房，拆炉交锋贴沈砚手眼近景',
                'action_and_natural_turn': '孙执事逼沈砚接炸过炉的废鼎，沈砚凭灶底旧火痕点出寒热两渣混炉，夜里独自守炉反复试火压温终成三丹。',
                'dialogue_filter_result': '钱伯冒风险通风报信出于同乡旧情，孙执事拿矿役压人却绝不提甲字房炸炉旧事。',
                'causal_order_note': '先闻硫甜味起疑，再试铁碗见红丝，最后联系去年腊月铲炉旧事定计。',
                'turn_lens_and_foreshadow': '碗底遇风不化的暗青细沙与去年冬夜师兄暴毙旧案呼应。',
                'exit_momentum': '暗青细沙沾风凝冷，山腰早钟敲响。',
            }],
        }, ensure_ascii=False)},
        {'source': 'card:c1', 'text': json.dumps({
            'id': 'c1', 'name': '沈砚', 'role': '外门废丹房杂役',
            'life_background': '幼年随开药铺伯父辨草看灰，在废丹房扫了三年残炉',
            'shared_history': '去年腊月替甲字房铲过炸废的赤阳炭灰',
            'values_and_worldview_scale': '先活命藏拙，不拿意气赌命',
            'golden_finger': '缺口黑铁碗可借冷水析出丹渣杂气，但每次抽干半条臂力',
            'arc_type': 'positive',
            'arc_milestones': [
                {'stage': '低头扫灰忍气求存', 'status': 'done', 'chapter': 0},
                {'stage': '借辨火手艺反制平账局', 'status': 'active', 'trigger': '孙执事强塞炸炉废鼎'},
            ],
        }, ensure_ascii=False)},
        {'source': 'card:world_1', 'text': json.dumps({
            'title': '外门丹堂与毒瘴矿规矩',
            'rule': '领料成丹不足须顶缺入毒瘴矿',
            'cost': '毒瘴矿三年难出活口',
            'resources': '清心丹残料与冷涧水',
        }, ensure_ascii=False)},
        {'source': 'kb-references', 'text': json.dumps([
            {'layer': 'pinned_5b', 'key': '113.4_叙事时间与故事时间的关系', 'excerpt': '关键试错与蓄压过程保持等时或减速，让读者亲历主角的时间与权衡。'},
        ], ensure_ascii=False)},
        {'source': 'expression-craft', 'text': json.dumps([
            {'title': '暗流试探微动作示范', 'after_craft': '他端起粗瓷茶碗抿了一口，指腹在温热碗沿轻轻一顿，抬眼时语气依旧平稳。'},
            {'title': '多余第二张', 'after_craft': '第二张不应该同时出现。'},
        ], ensure_ascii=False)},
        {'source': 'attitude-matrix', 'text': json.dumps([
            {'name': '轻叩账本压人', 'dialogue_channel': '他轻叩账本冷笑一声。', 'behavior_channel': '端茶添水敲桌面。'},
        ], ensure_ascii=False)},
    ]

    pkt_cold = build_step_agent_packet('step5', {'items': base_items})
    up_cold = pkt_cold['user_prompt']
    # 1) Protagonist lived time & full director fields restored!
    assert '本场详略与主角时间' in up_cold and '重点等时写透主角深夜独自试碗' in up_cold
    assert '承接前场处境' in up_cold and '本场对白推进要点（L3 剧情人物直说直办不绕弯' in up_cold
    assert '知情先后与披露顺序' in up_cold and '后文伏笔与线索落点' in up_cold
    assert '故事时间与跨度' in up_cold and '空间站位、遮挡与感官感知边界' in up_cold
    assert '情绪走向' in up_cold and '入场心境' in up_cold
    assert '观察位置与镜头尺度' in up_cold and '前两句短段立废丹房' in up_cold
    # 2) Clean Section 6: when micro-action craft anchor is present, no redundant wall is stacked;
    #    on pure cold start without excerpts/craft, crisp 1-line 【分段呼吸】 is emitted.
    pkt_pure_cold = build_step_agent_packet('step5', {'items': [it for it in base_items if it['source'] != 'expression-craft']})
    assert '【分段呼吸】' in pkt_pure_cold['user_prompt']
    assert '普通转场可直接从新地点写起' in pkt_pure_cold['user_prompt']
    # 3) Micro-action expression craft PRESERVED with situational guidance (max 1), attitude_matrix still excluded!
    assert '暗流试探微动作示范' in up_cold
    assert '暗流试探、克制情绪或借细部立威/露破绽时按需化用' in up_cold
    assert '多余第二张' not in up_cold
    assert '轻叩账本' not in up_cold
    # 4) Real 05_写正文 kb_references reconnected!
    assert '113.4_叙事时间与故事时间的关系' in up_cold
    # 5) Redundant chapter_causal_spine & academic arc tags suppressed, rich character/world fields preserved
    assert '本章一句话因果主轴' not in up_cold
    assert '[正向成长弧]' not in up_cold
    assert '（触发：' not in up_cold
    assert '幼年随开药铺伯父辨草看灰' in up_cold
    assert '先活命藏拙' in up_cold
    assert '缺口黑铁碗可借冷水析出丹渣杂气' in up_cold
    assert '毒瘴矿三年难出活口' in up_cold

    # Mutual exclusion: when verified_excerpts is present, expression_craft MUST NOT stack!
    items_with_vex = base_items + [
        {'source': 'verified-excerpts', 'text': json.dumps({
            'excerpts': [{'text': '铁门推开，一股焦苦的药烟扑到脸上。灶底还剩半寸暗红炭火。'}],
        }, ensure_ascii=False)},
    ]
    pkt_vex = build_step_agent_packet('step5', {'items': items_with_vex})
    assert '焦苦的药烟扑到脸上' in pkt_vex['user_prompt']
    assert '暗流试探微动作示范' not in pkt_vex['user_prompt']


def test_substeps_3b_3c_4a_preserve_step_materials_and_fix_sensory_prop_misuse() -> None:
    """Locks in:
    1) compile_sub3b_briefing, compile_sub3c_rolling_briefing, and compile_sub4a_briefing
       no longer silently drop `step_materials`;
    2) `select_5b_specs_for_scene` routes action-first sensory/prop/real-time specs (`板块52`, `板块84`, `159.2`, `113.4`);
    3) `_AUTHOR_CRAFT_NOTES` fixes static prop-sniffing & rigid 3-sense / 2-distance quotas.
    """
    from nw.narrative_paradigms import select_5b_specs_for_scene
    from nw.step_materials_reader import _AUTHOR_CRAFT_NOTES
    from nw.substep_pipeline import (
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub4a_briefing,
    )

    sample_mats = [{'key': '116.6_信息释放时机控制', 'excerpt': '信息在角色决策最需要的一刻自然融出。'}]
    b3b = compile_sub3b_briefing(
        {'step_materials': sample_mats},
        {'title': '卷一', 'volume_stages': [{'title': '入局', 'chapter_range': '1-3'}]},
    )
    assert '116.6_信息释放时机控制' in b3b

    b3c = compile_sub3c_rolling_briefing({
        'start_chapter': 6, 'end_chapter': 10, 'volume_title': '卷一', 'step_materials': sample_mats,
    })
    assert '116.6_信息释放时机控制' in b3c

    b4a = compile_sub4a_briefing({
        'chapter_index': 1,
        'current_detailed_chapter': {'chapter_index': 1, 'title': '冷灰', 'event_progression': ['主角直入废炉化解危机。']},
        'step_materials': sample_mats,
    })
    assert '116.6_信息释放时机控制' in b4a

    solo_specs = dict(select_5b_specs_for_scene({'title': '守炉', 'chapter_script': [{'action_and_natural_turn': '主角独处钻研压火，石片异变。'}]}, limit=4))
    assert '板块52 感官描写' in solo_specs
    assert '板块84 资源交互' in solo_specs
    assert '159.2_行动中思想描写' in solo_specs
    assert '113.4_叙事时间与故事时间的关系' in solo_specs

    assert '静态展品描写' in _AUTHOR_CRAFT_NOTES['板块52 感官描写']
    assert '绝不硬凑' in _AUTHOR_CRAFT_NOTES['板块52 感官描写#五感规则']
    assert '直接指挥主角拿去办事' in _AUTHOR_CRAFT_NOTES['板块84 资源交互']
    assert '回忆小作文' in _AUTHOR_CRAFT_NOTES['116.6_信息释放时机控制']


def test_24_item_whitelist_pack_cold_storage_and_l3_functional_tiering() -> None:
    """Locks in the approved 24-item whitelist, cold-storage retirement of toxic raw keys,
    and strict L1/L2/L3 character tiering (L3 functional characters get 0 subtext/chatter bloat)."""
    from nw.step_materials_reader import _is_purified_noise
    from nw.whitelist_pack import (
        NATIVE_ADVANCED_MODULES,
        audit_whitelist_pack,
        get_native_modules_for_step,
        get_step_whitelist,
        is_cold_storage_material_key,
        render_native_step_block,
        render_step_whitelist_block,
    )

    wl_audit = audit_whitelist_pack()
    assert wl_audit['passed'] is True
    assert wl_audit['native_modules_count'] == len(NATIVE_ADVANCED_MODULES) == 16
    assert wl_audit['total_items'] == 24
    assert len(get_step_whitelist('step5')) == 4
    assert [m['id'] for m in get_native_modules_for_step('step5')] == ['N7']  # only structural tiering core; all craft cards N11-N16 are on-demand!
    assert any(m['id'] == 'N14' for m in get_native_modules_for_step('step5', include_on_demand=True))
    assert not any(m['id'] == 'N12' for m in get_native_modules_for_step('step5'))  # on_demand only!
    assert any(m['id'] == 'N12' for m in get_native_modules_for_step('step5', active_triggers=('N12',)))
    assert '借影响判断的感官细节与对比带出临场感和触动' in render_native_step_block('step5', include_on_demand=True)
    assert 'W4-02' in render_step_whitelist_block('step4', include_tier_law=True)
    assert 'L3 剧情功能人物' in render_step_whitelist_block('step2', include_tier_law=True)

    # All audited toxic quota/template raw keys are sealed in cold storage across both helpers!
    toxic_keys = (
        '板块95 对话规则检查#对话潜台词',
        '板块95 对话规则检查#非台词元素',
        '板块95 对话规则检查#非直接回答',
        '板块97 角色规则检查#配角里层目标',
        '板块94 语言规则检查#句长比例',
        '板块52 感官描写#五感规则',
        '板块53 叙述距离#距离变化规则',
        '板块60 镜头类型#摇镜头',
        '7.4_情感与身体反应',
        '120.22_配角POV强制性门槛',
        '122.11_推进速度切换规则',
    )
    for tk in toxic_keys:
        assert is_cold_storage_material_key(tk) is True, f'Failed to retire toxic key: {tk}'
        assert _is_purified_noise({'key': tk, 'excerpt': '测试条目内容'}) is True, f'_is_purified_noise leaked {tk}'

    # Clean whitelist-compatible keys remain unblocked!
    for good_k in ('113.4_叙事时间与故事时间的关系', '116.6_信息释放时机控制', '159.2_行动中思想描写', '板块84 资源交互'):
        assert is_cold_storage_material_key(good_k) is False

    # Step 5A blocks cold-storage kb_references AND renders L3 functional cast cleanly as 1-line direct role!
    pkt = build_step_agent_packet('step5', {'items': [
        {'source': 'scene:1', 'text': json.dumps({
            'title': '验单', 'pov': 'c_main', 'characters': ['c_main', 'c_l3'], 'chapter_index': 1, 'narrative_person': 'third_limited',
            'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '周衡接过门房老刘送来的加急调单，立刻查对旧账反制对手。'}],
        }, ensure_ascii=False)},
        {'source': 'card:c_main', 'text': json.dumps({'id': 'c_main', 'name': '周衡', 'role': '主角', 'character_tier': 'protagonist'}, ensure_ascii=False)},
        {'source': 'card:c_l3', 'text': json.dumps({
            'id': 'c_l3', 'name': '门房老刘', 'role': '报信门房', 'character_tier': 'l3',
            'story_function': '递送加急调单并报出截止时间后即退场',
            'speech_and_habits': '嗓门大、直来直去',
            'obsession_or_distortion': '不应出现在L3简报里的多余心理',
        }, ensure_ascii=False)},
        {'source': 'kb-references', 'text': json.dumps([
            {'layer': 'pinned_5b', 'key': '板块95 对话规则检查#对话潜台词', 'excerpt': '每句对话必须有潜台词。'},
            {'layer': 'pinned_5b', 'key': '159.2_行动中思想描写', 'excerpt': '边做边想，思想紧贴手上正在办的事。'},
        ], ensure_ascii=False)},
    ]})
    up = pkt['user_prompt']
    assert '［L3 剧情功能人物·直说直办即退］' in up
    assert '递送加急调单并报出截止时间后即退场' in up
    assert '不应出现在L3简报里的多余心理' not in up
    assert '板块95 对话规则检查' not in up
    assert '159.2_行动中思想描写' in up


def test_xingyue_style_two_tier_hard_constraints_and_native_operational_cards() -> None:
    """Locks in the approved constructive Xingyue-style digested writing methods:
    1) Zero single-book proper nouns OR plot props (`林叙/赵明远/三号桩/放行联单/焊死假管/蓝章原单/改派令/沈砚/陆知行`) anywhere;
    2) Zero prohibitions, rigid commands, or raw catalog jargon (`严禁/绝不/切忌/禁止/不准/必须/必守/硬限制/铁律/五维代价/三阶演化/五节点/五类手段/认知阶梯`);
    3) Step 4 & Step 6 receive constructive `本步常用构造方法参考` + `按场景选用的创作方法`;
    4) Step 5A SKILL.md stays ultra-slim (<= 340 chars), defaults to 0 extra methods forced, and stays slim even when 2 methods are chosen!
    """
    import re
    from nw.whitelist_pack import (
        CORE_HARD_CONSTRAINTS,
        NATIVE_ADVANCED_MODULES,
        audit_whitelist_pack,
        render_hard_constraints_block,
        render_native_reference_catalog,
        resolve_selected_native_cards,
    )
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, CHANNEL2_VALVE_WRITER_PROMPT

    wl = audit_whitelist_pack()
    assert wl['passed'] is True, f"Constructive methods pack audit failed: {wl['issues']}"
    assert wl['hard_constraints_count'] == len(CORE_HARD_CONSTRAINTS) == 8
    assert wl['native_modules_count'] == len(NATIVE_ADVANCED_MODULES) == 16

    doc_path = Path(__file__).resolve().parents[1] / 'docs' / '外部创作方法参考' / '自研小说创作方法精华.md'
    assert doc_path.is_file()
    doc_txt = doc_path.read_text(encoding='utf-8')

    single_book_re = re.compile(
        r'林叙|赵明远|三号桩|三号主桩|周明浩|江北高架|放行联单|焊死假管|蓝章原单|改派令|沈砚|陆知行'
    )
    ban_jargon_re = re.compile(
        r'严禁|绝不|切忌|禁止|不准|必须|必守|硬限制|铁律|五维代价|三阶演化|五节点|五类手段|认知阶梯|L1/L2/L3'
    )
    assert not single_book_re.search(doc_txt)
    assert not ban_jargon_re.search(doc_txt)
    assert not ban_jargon_re.search(CHANNEL2_VALVE_WRITER_PROMPT)
    assert not ban_jargon_re.search(ANTI_AI_REVIEW_GUIDE)

    for sid in CORE_SKILL_IDS:
        txt = load_skill(sid)['content']
        assert not single_book_re.search(txt), f'{sid} leaked single-book plot or name'
        assert not ban_jargon_re.search(txt), f'{sid} still contains prohibition or jargon wording'

    hc4 = render_hard_constraints_block('step4')
    assert '本步常用构造方法参考' in hc4
    assert not ban_jargon_re.search(hc4)

    pkt_s4 = build_step_agent_packet('step4', {
        'scene': {'title': '试章', 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '主角按现场情况临场变招。'}]},
    })
    assert '本步常用构造方法参考' in pkt_s4['system_prompt']
    assert '按场景选用的创作方法' in pkt_s4['system_prompt']
    assert 'selected_native_cards' in pkt_s4['system_prompt']

    pkt_s6 = build_step_agent_packet('step6', {
        'scene': {'title': '试章'},
        'draft_prose': '测试正文。',
    })
    assert '本步常用构造方法参考' in pkt_s6['system_prompt']
    assert '最小疏通' in pkt_s6['system_prompt']

    s5_md = load_skill('step05_draft_prose')['content']
    assert len(s5_md) <= 340
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', s5_md)
    for bad_label in ('N11', 'N14', 'N15', 'N16', '多维感官', '快慢句式换挡', '真身体本能'):
        assert bad_label not in s5_md

    assert '按场景选用的创作方法' in render_native_reference_catalog('step4')
    assert 'N9' not in render_native_reference_catalog('step4')

    base_items = [
        {'source': 'scene:2', 'text': json.dumps({
            'title': '试章二', 'pov': 'c1', 'narrative_person': 'third_limited',
            'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '主角顺着现场变化推进事件。'}],
        }, ensure_ascii=False)},
        {'source': 'card:c1', 'text': json.dumps({'id': 'c1', 'name': '陈青', 'role': '主角'}, ensure_ascii=False)},
    ]
    pkt_zero = build_step_agent_packet('step5', {'items': base_items})
    assert pkt_zero['agent']['native_cards_mounted'] == []
    assert '【方法参考·' not in pkt_zero['user_prompt']
    assert pkt_zero['slimness_audit']['passed'] is True
    assert pkt_zero['slimness_audit']['system_chars'] <= 340

    chosen_items = json.loads(json.dumps(base_items, ensure_ascii=False))
    sc_obj = json.loads(chosen_items[0]['text'])
    sc_obj['selected_native_cards'] = ['N11', 'N16']
    chosen_items[0]['text'] = json.dumps(sc_obj, ensure_ascii=False)
    assert resolve_selected_native_cards(sc_obj) == ['N11', 'N16']
    pkt_picked = build_step_agent_packet('step5', {'items': chosen_items})
    assert pkt_picked['agent']['native_cards_mounted'] == ['N11', 'N16']
    assert '【方法参考·借顺手动作微露打算，遇阻当场换招、见效再点破原理】' in pkt_picked['user_prompt']
    assert '【方法参考·让对白贴合当场意图，与行动自然接力】' in pkt_picked['user_prompt']


def test_cross_card_linkage_three_layer_persona_and_unbound_step5() -> None:
    """Locks in the approved fundamental-principle + cross-card linkage upgrade:
    1) L1/L2 cards pass three-layer persona (`public_mask`, `relaxed_habit`, `pressure_bottom_line`, `mask_broken_with`);
    2) Scene passes `scene_pressure_type`, `background_echo_cast`, and `pov_unknown_boundary`;
    3) L3 functional cast stays 1 crisp line with zero persona bloat;
    4) Step 5 stays slim (`<= 340` system chars, `passed=True`) and free of rushed-synopsis micro-rules.
    """
    payload = {'items': [
        {'source': 'project_card_reference', 'text': json.dumps({'card': {
            'title': '跨卡联动试测',
            'combo_profile': {'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': [], 'tropes': ['TR_FANREN']},
        }}, ensure_ascii=False)},
        {'source': 'scene:1', 'text': json.dumps({
            'title': '夜访', 'pov': 'c_pov', 'characters': ['c_pov', 'c_core', 'c_l3'],
            'chapter_index': 1, 'narrative_person': 'third_limited',
            'scene_pressure_type': '由外人社交试探骤转为踩底线逼迫',
            'background_echo_cast': [{'name': '前巷旧匠', 'echo': '半月前接急单后离奇暴毙，笔癖成残物暗证'}],
            'pov_unknown_boundary': '视角人物摸出残物死意与旧匠笔癖，但不知对手背后另有三日催命债主。',
            'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '大铺主深夜上门出高价请主角补残物，主角摸出杀机后不动声色暗埋反制。'}],
        }, ensure_ascii=False)},
        {'source': 'card:c_pov', 'text': json.dumps({
            'id': 'c_pov', 'name': '陈越', 'role': '外巷小匠', 'character_tier': 'protagonist',
            'public_mask': '见人赔笑认穷的底层小手艺人',
            'relaxed_habit': '算账极细、连废料残粉都要刮下来再用',
            'pressure_bottom_line': '退无可退时极能藏锋，敢在对方眼皮底下压进反制暗扣',
        }, ensure_ascii=False)},
        {'source': 'card:c_core', 'text': json.dumps({
            'id': 'c_core', 'name': '齐掌柜', 'role': '正街大铺主', 'character_tier': 'core',
            'public_mask': '笑眯眯讲体面的和善老掌柜',
            'relaxed_habit': '谈价时左手拇指无意识搓袖口黑木算珠',
            'pressure_bottom_line': '踩到自身三日死期时笑意像揭纸般落净，冷眼挑活口',
            'mask_broken_with': '陈越（今夜已见其冷酷底色）',
        }, ensure_ascii=False)},
        {'source': 'card:c_l3', 'text': json.dumps({
            'id': 'c_l3', 'name': '小顺', 'role': '提灯伙计', 'character_tier': 'l3',
            'story_function': '提灯守门、递匣子后退立门边',
            'speech_and_habits': '低眉顺眼少言',
            'pressure_bottom_line': '不应出现在L3简报里的三层人格字段',
        }, ensure_ascii=False)},
    ]}
    pkt = build_step_agent_packet('step5', payload)
    up = pkt['user_prompt']
    assert pkt['slimness_audit']['passed'] is True
    assert pkt['slimness_audit']['system_chars'] <= 340
    assert '一章稳稳迈出几大步' not in pkt['system_prompt']
    assert '本场压力场合（自然激发人物三层落差）' in up
    assert '未出场背景传闻人物（撑起环境厚度与暗证）' in up
    assert '本视角当下所见与认知' in up
    assert '但不知' not in up
    # Non-POV cast physically isolates hidden relaxed_habit / pressure_bottom_line spoilers; keeps only visible impression!
    assert '对外印象：笑眯眯讲体面的和善老掌柜' in up
    assert '踩底线绝境底色：踩到自身三日死期时笑意像揭纸般落净' not in up
    assert '左手拇指无意识搓袖口黑木算珠' not in up
    assert '面具已破对象：陈越' in up
    assert '不应出现在L3简报里的三层人格字段' not in up


def test_unified_six_step_spec_compatibility_and_ring4_step6_reconnection() -> None:
    """Locks in the unified Xingyue-standard spec (S1-01..S6-02) across all pipeline modules
    and verifies reconnected five_ring_engine Step 6 post-fact explanation tail detection."""
    from nw.substep_pipeline import compile_sub1a_briefing, compile_sub4b_briefing
    from nw.whitelist_pack import UNIFIED_SIX_STEP_SPEC, audit_whitelist_pack, render_unified_step_spec

    wl = audit_whitelist_pack()
    assert wl['passed'] is True
    assert wl['unified_spec_count'] == len(UNIFIED_SIX_STEP_SPEC) == 17
    for st in ('step1', 'step2', 'step3', 'step4', 'step5', 'step6'):
        rendered = render_unified_step_spec(st)
        assert '本步统一星月式规范' in rendered
        assert '原库' not in rendered and '板块' not in rendered
    for sid in CORE_SKILL_IDS:
        stxt = load_skill(sid)['content']
        assert '原库' not in stxt and '板块' not in stxt, f'{sid} still references raw block ids'

    # Verify substep_pipeline (used by workflow_v2) is clean of duplicate stacked unified-spec banners & bans!
    b1a = compile_sub1a_briefing({'brief': {'text': '星港修船师在公开试航中凭听纹识破暗损'}})
    assert '本步统一星月式规范' not in b1a and 'OP-S1-' in b1a
    b4b = compile_sub4b_briefing({
        'chapter_index': 1,
        'current_detailed_chapter': {'chapter_index': 1, 'title': '试航', 'event_progression': ['公开试航抓出伪检记录。']},
    })
    assert '本步统一星月式规范' not in b4b and '大/中/小' not in b4b and '少人单线' not in b4b

    pkt4 = build_step_agent_packet('step4', {'scene': {'title': '试航'}})
    assert 'S4-01' in pkt4['system_prompt'] and '星月法02/12' in pkt4['system_prompt']

    # Verify Step 6 catches narrator post-fact explanation tails that previously slipped through!
    tail_draft = (
        '屏幕上的旧字在红框里慢慢显出来：切勿熄火，提速过八十。\n\n'
        '一旦刚才照做靠边熄火，现在已经被拖进冷厢冻成僵肉了！'
    )
    rev = evaluate_review_agent(tail_draft, genre_ids=['GENRE_XUANYI'], pov_name='陈越')
    assert rev['ring4_checked'] is True
    assert rev['passed'] is False
    assert any(i['code'] == 'RING4_POST_FACT_EXPLANATION_TAIL' for i in rev['blocking_issues'])


def test_restored_82e994b_upstream_depth_briefing_guardrails_and_policy_lecture_advisory() -> None:
    """Locks in the approved multi-version restoration (V0 82e994b + V1-V4):
    1) SUB1B/3B/4B restore protagonist_daily_life_base, lived personal life, and '处境、关系或感受';
    2) briefing_compiler restores 82e994b soft guardrails (连续性备查 / 世界条件备查 / 本章写到的结果（写手在此收住）);
    3) Step 6 catches long policy-recitation dialogue speeches as advisory without any rigid dialogue quota.
    """
    from nw.substep_pipeline import SUB1B_OUTLINE_ADDENDUM, SUB3B_VOLUME_PACING_PROMPT, SUB4B_SYNOPSIS_ADDENDUM

    assert 'protagonist_daily_life_base' in SUB1B_OUTLINE_ADDENDUM
    assert '人物各有生活与牵挂' in SUB1B_OUTLINE_ADDENDUM
    assert '保留书中人的个人生活' in SUB3B_VOLUME_PACING_PROMPT
    assert '长事件可以在本章停在半途' in SUB3B_VOLUME_PACING_PROMPT
    assert '值得让读者经历的事' in SUB4B_SYNOPSIS_ADDENDUM
    assert '改变了人物处境、关系或感受' in SUB4B_SYNOPSIS_ADDENDUM

    pkt = build_step_agent_packet('step5', {'items': [
        {'source': 'scene:1', 'text': json.dumps({
            'title': '雨夜试舟', 'pov': 'c1', 'narrative_person': 'third_limited',
            'planned_result': '木筏试水撑过急弯，捡回半块漂木旧牌。',
            'chapter_script': [{
                'scene_no': 1,
                'action_and_natural_turn': '主角趁潮落独自放筏试渡青溪急弯，中途竹篙卡石几乎翻船，凭水性稳住筏尾捞起一块刻字漂木。',
                'rule_in_action': '秋汛退潮后仅有半个时辰浅滩露底',
                'key_plot_actions': ['捞起刻字漂木并收进干草篓'],
            }],
        }, ensure_ascii=False)},
        {'source': 'card:c1', 'text': json.dumps({'id': 'c1', 'name': '阿石', 'role': '摆渡少年'}, ensure_ascii=False)},
    ]})
    up = pkt['user_prompt']
    assert '世界条件备查（动作造成的变化按本场详略写）' in up
    assert '连续性备查（无需逐项写成句子）' in up
    assert '本章写到的结果（写手在此收住）' in up

    policy_draft = (
        '堂上安静片刻，执事慢条斯理开口：“按大周学制，凡持州城主府特荐保单赴试的甲等生员，复试前书院外门执事不得私调考位、不得更改结伴名册，违者须行文通报并一律革除执事资格。”'
    )
    rev_pol = evaluate_review_agent(policy_draft, genre_ids=['GENRE_XUANHUAN'], pov_name='阿石')
    assert any(i['code'] == 'RING4_DIALOGUE_POLICY_LECTURE' for i in rev_pol['advisory_issues'])


def test_pure_xingyue_25_skills_zero_bans_and_step5a_zero_stickers_or_spoilers() -> None:
    """Locks in the approved pure-Xingyue refactoring across ALL 25 skills, self-method doc, and Step 5A:
    1) ZERO prescriptive/ban words (`红线/严禁/严防/切忌/绝不/必须/禁止`) and ZERO raw block refs (`原库/原资料/板块\\d/N12`)
       across all 6 core + 15 genre + 4 addon skills and `自研小说创作方法精华.md`;
    2) Step 5A Section 4 NEVER stacks the old 8 truncated stickers (`反杂碎红线/题材用字/流派默认刀法/OP-S5-/正文叙事声音/光影、气味。`);
    3) Step 5A physically strips non-POV hidden habits/bottom-lines and `但不知…` unrevealed spoiler clauses.
    """
    from pathlib import Path
    import re
    from nw.skill_loader import ADDON_SKILL_IDS, CORE_SKILL_IDS, GENRE_SKILL_IDS, load_skill

    ban_re = re.compile(r'红线|严禁|严防|切忌|绝不|必须|禁止')
    raw_re = re.compile(r'原库|原资料|板块\d|N12')

    all_ids = list(CORE_SKILL_IDS) + list(GENRE_SKILL_IDS) + list(ADDON_SKILL_IDS)
    assert len(all_ids) == 25
    for sid in all_ids:
        txt = load_skill(sid)['content']
        assert not ban_re.search(txt), f'{sid} leaked prescriptive ban word: {ban_re.findall(txt)}'
        assert not raw_re.search(txt), f'{sid} leaked raw block id: {raw_re.findall(txt)}'

    self_doc = Path(__file__).resolve().parents[1] / 'docs' / '外部创作方法参考' / '自研小说创作方法精华.md'
    doc_txt = self_doc.read_text(encoding='utf-8')
    assert not ban_re.search(doc_txt), f'自研小说创作方法精华.md leaked ban word: {ban_re.findall(doc_txt)}'
    assert not raw_re.search(doc_txt), f'自研小说创作方法精华.md leaked raw block id: {raw_re.findall(doc_txt)}'

    pkt = build_step_agent_packet('step5', {'items': [
        {'source': 'project_card_reference', 'text': json.dumps({'card': {
            'title': '无贴纸实测',
            'combo_profile': {'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': ['AT_LISHI'], 'tropes': ['TR_TANAN']},
        }}, ensure_ascii=False)},
        {'source': 'scene:1', 'text': json.dumps({
            'title': '夜审',
            'pov': 'c_pov',
            'narrative_person': 'third_limited',
            'pov_unknown_boundary': '主角只看到柜门新撬痕和半枚泥印，但不知暗格里藏着县丞私印且账房早已收买捕头。',
            'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '主角核对门闩泥印，当场拆穿胡账房谎报失窃时辰。'}],
        }, ensure_ascii=False)},
        {'source': 'card:c_pov', 'text': json.dumps({
            'id': 'c_pov', 'name': '陆平', 'role': '捕快', 'character_tier': 'protagonist',
            'relaxed_habit': '查案前先摸门框看灰尘厚薄',
        }, ensure_ascii=False)},
        {'source': 'card:c_antag', 'text': json.dumps({
            'id': 'c_antag', 'name': '胡账房', 'role': '典当账房', 'character_tier': 'core',
            'public_mask': '战战兢兢报官喊冤的老账房',
            'relaxed_habit': '撒谎时袖口里悄悄攥紧铜钥匙',
            'pressure_bottom_line': '真查到暗格时会立刻灭口嫁祸给徒弟',
        }, ensure_ascii=False)},
    ]})
    up = pkt['user_prompt']
    for old_sticker in ('反杂碎红线', '题材用字', '流派默认刀法', 'OP-S5-', '正文叙事声音', '光影、气味。', '冷、静、旧、空、潮、雾、影、痕'):
        assert old_sticker not in up, f'Old Step 5A sticker leaked back: {old_sticker}'
    assert '【本书题材制法·悬疑探案 / 刑侦 / 推理破案】' in up
    # Non-POV spoilers & `但不知…` clause physically stripped!
    assert '主角只看到柜门新撬痕和半枚泥印' in up
    assert '县丞私印' not in up and '收买捕头' not in up and '但不知' not in up
    assert '对外印象：战战兢兢报官喊冤的老账房' in up
    assert '悄悄攥紧铜钥匙' not in up
    assert '灭口嫁祸给徒弟' not in up








