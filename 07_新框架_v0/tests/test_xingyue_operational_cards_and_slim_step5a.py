# -*- coding: utf-8 -*-
"""Regression tests for Xingyue-style operational cards, dogma quarantine, and <=3,000-char Step 5A."""
from __future__ import annotations

import json
from pathlib import Path
import re

from nw.context.briefing_compiler import compile_writer_briefing
from nw.operational_cards import (
    BUILTIN_OPERATIONAL_CARDS,
    is_quarantined_material_key,
    load_operational_cards,
    render_operational_cards_block,
    select_operational_cards,
)
from nw.step_materials_reader import _is_purified_noise
from nw.substep_pipeline import (
    compile_sub1a_briefing,
    compile_sub2a_briefing,
    compile_sub2b_briefing,
    compile_sub3a_briefing,
    compile_sub4a_briefing,
    compile_sub4b_briefing,
)
from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, CHANNEL2_VALVE_WRITER_PROMPT


def test_operational_cards_coverage_and_quarantine() -> None:
    from nw.operational_cards import STEP_ARTIFACT_CONTRACTS
    cards = load_operational_cards()
    assert len(cards) == len(BUILTIN_OPERATIONAL_CARDS) == 44
    assert len(STEP_ARTIFACT_CONTRACTS) == 13
    steps = {c['step'] for c in cards}
    assert steps == {'step1', 'step2', 'step3', 'step4', 'step5', 'step6'}
    for c in cards:
        assert c['card_id'].startswith('OP-S')
        assert c['task_title']
        assert len(c['actions_and_questions']) >= 2
        assert c['boundary']
        assert c['micro_cue']

    # Dogma quarantine works both directly and through `_is_purified_noise`
    assert is_quarantined_material_key('7.4_情感与身体反应') is True
    assert is_quarantined_material_key('板块51 禁止词汇#总结句') is True
    assert is_quarantined_material_key('116.3_角色知道但读者不知道') is False
    assert _is_purified_noise({'key': '7.4_情感与身体反应', 'excerpt': '身体反应是情感的唯一出口'}) is True
    assert _is_purified_noise({'key': '板块51 禁止词汇#总结句', 'excerpt': '禁止出现总结句'}) is True

    # Verify exported audit manifest in repo workspace if present
    audit_path = Path(r'D:\搭建\07_新框架_v0\workspace\materials_by_step\operational_cards\coverage_audit.json')
    if audit_path.is_file():
        audit = json.loads(audit_path.read_text(encoding='utf-8'))
        assert audit['total_core_rows'] == 1689
        assert audit['unmapped_named_rows'] == 0
        assert audit['quarantined_rows'] >= 20
        assert audit.get('library_playbook_card_count', 0) >= 200


def test_dynamic_router_diverges_across_genres_and_chapter_rhythms() -> None:
    """Same router must pick distinct, genre-pure & rhythm-appropriate cards across 6 diverse scenarios."""
    # 1. Xianxia suspense vs Xianxia buffer harvest (same genre, different rhythm!)
    c_susp = select_operational_cards(
        'step4', genre_ids=['GENRE_XIANXIA'], rhythm_hint='紧戏暗流试探 高张力',
        context_text='封口石墙下惊见失踪老周头与青灰水锈破草鞋', limit=3,
    )
    c_buf = select_operational_cards(
        'step4', genre_ids=['GENRE_XIANXIA'], rhythm_hint='缓冲收获 低张力 松弛日常',
        context_text='攒够灵石买下续骨灵膏突破炼气，与老友烤火喝酒闲聊', limit=3,
    )
    assert c_susp[0]['card_id'] == 'OP-S4-01'
    assert c_buf[0]['card_id'] == 'OP-S4-08'
    assert 'OP-S4-05' not in {c['card_id'] for c in c_buf}

    # 2. Xuanhuan climax breakthrough
    c_xh = select_operational_cards(
        'step4', genre_ids=['GENRE_XUANHUAN'], rhythm_hint='高潮爆发 决战反杀',
        explicit_choice='正面亮牌反杀', context_text='宗门大比压阶反杀强敌夺魁', limit=3,
    )
    assert c_xh[0]['card_id'] == 'OP-S4-09'
    assert any('玄幻' in c['task_title'] for c in c_xh)

    # 3. Romance sweet banter (zero supernatural leakage!)
    c_yq = select_operational_cards(
        'step4', genre_ids=['GENRE_YANQING'], rhythm_hint='情感拉扯 暧昧升温 轻喜',
        context_text='大雨困在旧书屋里拌嘴递外套，误会悄悄化开', limit=3,
    )
    assert c_yq[0]['card_id'] == 'OP-S4-10'
    assert any('言情' in c['task_title'] for c in c_yq)
    assert all('超自然' not in c['task_title'] for c in c_yq)

    # 4. Urban realistic counter-attack & Sci-fi hard-anomaly deduction
    c_ds = select_operational_cards(
        'step4', genre_ids=['GENRE_DUSHI'], rhythm_hint='交锋博弈 爽点兑现',
        context_text='甩出真实回款数字与合同条款体面反杀拿下项目', limit=3,
    )
    assert any('都市' in c['task_title'] for c in c_ds)

    c_kh = select_operational_cards(
        'step4', genre_ids=['GENRE_KEHUAN'], rhythm_hint='异常调查 悬疑反转',
        context_text='空间站重力读数异常偏移，顺着传感器延迟反推舱外未知质量体', limit=3,
    )
    assert any('科幻' in c['task_title'] for c in c_kh)

    # 5. Step 5A strictly stays lean (never pulls heavy library_playbook cards)
    c_s5 = select_operational_cards(
        'step5', genre_ids=['GENRE_XUANHUAN'], rhythm_hint='高潮爆发',
        context_text='死战台交锋', limit=1,
    )
    assert len(c_s5) == 1 and c_s5[0]['card_id'].startswith('OP-S5-')


def test_multi_genre_plus_liupai_combo_fusion_routing() -> None:
    """Type + Type + Liupai (combo_profile.tropes) must pull specialized cards for BOTH genres."""
    # A. Romance + Urban + Contract Marriage / Business Duel
    b_a = compile_sub4b_briefing({
        'chapter_index': 1,
        'project_card_reference': {'card': {
            'title': '协议之外',
            'genres': [{'id': 'GENRE_YANQING', 'name': '言情'}, {'id': 'GENRE_DUSHI', 'name': '都市'}],
            'combo_profile': {'tropes': ['TR_XIANHUN', 'TR_SHANGZHAN'], 'label': '女频 › 言情 + 都市 › 先婚后爱 / 商战拉扯'},
        }},
        'current_detailed_chapter': {
            'chapter_index': 1, 'title': '第三条之外', 'stage_engine': '交锋拉扯 情感升温',
            'tension_level': '中高', 'event_progression': ['旧改评审会沈知微用真实荷载数据替协议丈夫周砚深掀翻对手伪证。'],
        },
    })
    assert '言情' in b_a and '都市' in b_a
    assert 'ct_g35_yanqing_1' in b_a and 'ct_g35_dushi_1' in b_a

    # B. Sci-Fi + Suspense + Rule Horror / Investigation
    b_b = compile_sub4b_briefing({
        'chapter_index': 1,
        'project_card_reference': {'card': {
            'title': '第七次校准',
            'genres': [{'id': 'GENRE_KEHUAN', 'name': '科幻'}, {'id': 'GENRE_XUANYI', 'name': '悬疑'}],
            'combo_profile': {'tropes': ['TR_TANAN', 'TR_GUITAN'], 'label': '男频 › 科幻 + 悬疑 › 探案推演 / 规则怪谈'},
        }},
        'current_detailed_chapter': {
            'chapter_index': 1, 'title': '零点十四分', 'stage_engine': '异常调查 悬疑反转',
            'tension_level': '高', 'event_progression': ['深海声呐测出异常平直回波，纸质日志惊现自己休眠时段的禁灯字迹。'],
        },
    })
    assert 'ct_g35_kehuan_1' in b_b and 'ct_g35_xuanyi_1' in b_b

    # C. History + Grounded Business / Farming
    b_c = compile_sub4b_briefing({
        'chapter_index': 1,
        'project_card_reference': {'card': {
            'title': '汴京炭行',
            'genres': [{'id': 'GENRE_LISHI', 'name': '历史'}, {'id': 'GENRE_XIANSHI', 'name': '经营'}],
            'combo_profile': {'tropes': ['TR_JINGSHANG', 'TR_ZHONGTIAN'], 'label': '男频 › 历史 + 经营 › 经商流 / 种田流'},
        }},
        'current_detailed_chapter': {
            'chapter_index': 1, 'title': '无烟泥炭', 'stage_engine': '缓冲经营 爽点兑现',
            'tension_level': '中', 'event_progression': ['大雪压窑，顾远压制无烟蜂窝炭在瓦子口羊杂汤摊试烧赢下五十担定单。'],
        },
    })
    assert 'OP-S4-08' in b_c
    assert 'ct_g35_xianshi_1' in b_c


def test_step5a_restores_p1_p8_paradigms_yanqing_diction_and_supporting_cast() -> None:
    """Step 5A must differentiate writing craft via P1-P8 paradigms, fix GENRE_YANQING diction, and keep cast."""
    from nw.genre_kb_bridge import get_genre_diction_profile

    # 1. Bare GENRE_YANQING must not fall back to xianxia
    yq_dp = get_genre_diction_profile(['GENRE_YANQING'])
    assert '仙侠' not in yq_dp['label']

    # 2. P8 (Romance+Urban) vs P6 (History+Business) produce genuinely distinct Step 5A craft cues & keep all cast
    p_a = compile_writer_briefing({
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {
                'title': '协议之外',
                'genres': [{'id': 'GENRE_YANQING', 'name': '言情'}, {'id': 'GENRE_DUSHI', 'name': '都市'}],
                'combo_profile': {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_XIANHUN', 'TR_SHANGZHAN']},
            }}, ensure_ascii=False)},
            {'source': 'scene:1', 'text': json.dumps({
                'title': '第三条之外', 'pov': 'char_shen',
                'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '沈知微在评审会掀翻林振宇假账，雨夜车库周砚深撑伞接她回景园。'}],
            }, ensure_ascii=False)},
            {'source': 'card:char_shen', 'text': json.dumps({'name': '沈知微', 'role': '审核师', 'speech_and_habits': '清冷精准'}, ensure_ascii=False)},
            {'source': 'card:char_zhou', 'text': json.dumps({'name': '周砚深', 'role': '协议丈夫', 'speech_and_habits': '克制带笑意'}, ensure_ascii=False)},
            {'source': 'card:char_lin', 'text': json.dumps({'name': '林振宇', 'role': '竞标对手', 'speech_and_habits': '笑面虎'}, ensure_ascii=False)},
        ]
    })
    p_c = compile_writer_briefing({
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {
                'title': '汴京炭行',
                'genres': [{'id': 'GENRE_LISHI', 'name': '历史'}, {'id': 'GENRE_XIANSHI', 'name': '经营'}],
                'combo_profile': {'channel': 'male', 'main_type': 'AT_LISHI', 'sub_types': ['AT_JINGYING'], 'tropes': ['TR_JINGSHANG', 'TR_ZHONGTIAN']},
            }}, ensure_ascii=False)},
            {'source': 'scene:1', 'text': json.dumps({
                'title': '无烟泥炭', 'pov': 'char_gu',
                'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '顾远在瓦子口试烧无烟蜂窝炭，街对面赵掌柜隔街拱手。'}],
            }, ensure_ascii=False)},
            {'source': 'card:char_gu', 'text': json.dumps({'name': '顾远', 'role': '炭窑少东家', 'speech_and_habits': '话实账清'}, ensure_ascii=False)},
            {'source': 'card:char_zhao', 'text': json.dumps({'name': '赵掌柜', 'role': '大炭行东家', 'speech_and_habits': '笑里藏刀'}, ensure_ascii=False)},
        ]
    })
    assert '【本书题材制法·现代言情 / 甜宠 / 豪门虐恋 / 破镜重圆】' in p_a and '周砚深' in p_a and '林振宇' in p_a
    assert '【本书题材制法·历史争霸 / 朝堂军事 / 架空治世】' in p_c and '赵掌柜' in p_c
    assert 'P8 正文叙事声音' not in p_a and 'P6 正文叙事声音' not in p_c
    assert '省去旁白科普' in CHANNEL2_VALVE_WRITER_PROMPT


def test_steps_1_to_4_and_6_receive_xingyue_operational_cards() -> None:
    from nw.substep_pipeline import (
        compile_sub2c_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        format_contract_for_sub1b,
    )

    b1a = compile_sub1a_briefing({'brief': {'text': '石匠少年凭听石辨脉求存'}})
    # Plot techniques are supplied only once 1B starts telling the story.
    assert '石匠少年凭听石辨脉求存' in b1a and 'OP-S1-' not in b1a

    b1b = format_contract_for_sub1b({
        'title': '青瓦朱门',
        'core_selling_point': '庶女以旧契骑缝票反杀嫡母',
        'genre_fusion_plan': '古言礼制骨架 + 宅斗账本冲突',
    })
    assert 'OP-S1-07' in b1b and 'OP-S1-06' in b1b

    b2a = compile_sub2a_briefing({'book_outline': {'title': '白石问仙'}})
    assert 'OP-S2-01' in b2a or 'OP-S2-02' in b2a

    b2b = compile_sub2b_briefing({'book_outline': {'title': '白石问仙'}}, [])
    assert 'OP-S2-' in b2b

    b2c = compile_sub2c_briefing(
        {'project_card_reference': {'card': {'combo_profile': {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_GUDAI'], 'tropes': ['TR_ZHAIDOU', 'TR_QUANMOU']}}}},
        [{'id': 'w1', 'title': '茶税骑缝制', 'rule': '官府副票核验'}],
        [{'id': 'c1', 'name': '沈清晏', 'character_tier': 'protagonist'}, {'id': 'c2', 'name': '周氏', 'character_tier': 'core'}],
    )
    assert 'OP-S2-07' in b2c or 'OP-S2-08' in b2c or 'OP-S2-09' in b2c

    b3a = compile_sub3a_briefing({'book_outline': {'text': '开篇救棚免赔'}})
    assert 'OP-S3-' in b3a

    b3b = compile_sub3b_briefing({}, {'title': '卷一', 'volume_stages': [{'title': '入局', 'chapter_range': '1-3', 'protagonist_journey': '破局立威'}]})
    assert 'OP-S3-06' in b3b

    b3c = compile_sub3c_rolling_briefing({'start_chapter': 6, 'end_chapter': 10, 'volume_title': '卷一'})
    assert 'OP-S3-07' in b3c

    b4a = compile_sub4a_briefing({'chapter_index': 1, 'current_detailed_chapter': {'chapter_index': 1, 'title': '剥裂'}})
    assert 'OP-S4-' in b4a

    b4b = compile_sub4b_briefing({'chapter_index': 1, 'current_detailed_chapter': {'chapter_index': 1, 'title': '剥裂'}})
    assert 'OP-S4-' in b4b

    assert 'OP-S6-01' in ANTI_AI_REVIEW_GUIDE
    assert 'OP-S6-02' in ANTI_AI_REVIEW_GUIDE

    op6b = render_operational_cards_block('step6', substep='6b', limit=2, compact=True, include_library_cards=False)
    assert 'OP-S6-06' in op6b and 'OP-S6-07' in op6b

    # Verify all 2C three pillars, 4A vs 4B differentiation, pure combo_profile `reference_genre_ids`,
    # `chapter_outline_project_reference` combo preservation, and zero supernatural/wrong-era leakage!
    assert 'OP-S2-07' in b2c and 'OP-S2-08' in b2c and 'OP-S2-09' in b2c
    assert '狐狸精' not in b2c and '电竞' not in b2c
    from nw.project_card import reference_genre_ids
    from nw.substep_pipeline import chapter_outline_project_reference
    pure_ref = {'card': {'title': '青瓦朱门', 'combo_profile': {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_GUDAI'], 'tropes': ['TR_ZHAIDOU', 'TR_QUANMOU']}}}
    assert reference_genre_ids(pure_ref) == ['GENRE_YANQING', 'GENRE_LISHI']
    proj_cp = chapter_outline_project_reference(pure_ref)['card']['combo_profile']
    assert proj_cp['main_type'] == 'AT_YANQING' and proj_cp['tropes'] == ['TR_ZHAIDOU', 'TR_QUANMOU']
    b1a_guyan = compile_sub1a_briefing({'project_card_reference': pure_ref, 'brief': {'text': '庶女以旧契骑缝票破嫡母夺产局'}})
    assert '电竞' not in b1a_guyan and '狐狸精' not in b1a_guyan
    b2a_guyan = compile_sub2a_briefing({'project_card_reference': pure_ref, 'book_outline': {'title': '青瓦朱门'}})
    assert '灵石' not in b2a_guyan and '狐狸精' not in b2a_guyan
    p4_guyan = {'project_card_reference': pure_ref, 'chapter_index': 1, 'current_detailed_chapter': {'chapter_index': 1, 'title': '秋库对印', 'event_progression': '嫡母设局夺产，庶女以骑缝票破局。'}}
    b4a_g = compile_sub4a_briefing(p4_guyan)
    b4b_g = compile_sub4b_briefing(p4_guyan)
    assert '4A 视角' in b4a_g and '4B 场景因果' in b4b_g


def test_step5a_prompt_stays_slim_under_3000_chars_with_zero_ban_words() -> None:
    # Zero pink-elephant negative bans in CHANNEL2_VALVE_WRITER_PROMPT
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)
    assert len(CHANNEL2_VALVE_WRITER_PROMPT) <= 380

    # Realistic heavy upstream package: full project card, 3 thick character cards, 2 world cards,
    # 6-dim voice, expression craft, attitude matrix, kb_references, and previous prose
    pkg = {
        'items': [
            {
                'source': 'project_card_reference',
                'text': json.dumps({
                    'card': {
                        'title': '白石问仙',
                        'author_idea': '石匠之子凭听石辨脉在底层凡人修仙世界步步求存。' * 10,
                        'genres': [{'id': 'GENRE_XIANXIA', 'name': '古典修仙', 'concept_guide': '长段题材概念说明。' * 25}],
                        'author_constraints': '保留听石辨脉的凡人巧劲',
                    }
                }, ensure_ascii=False),
            },
            {
                'source': 'scene:1',
                'text': json.dumps({
                    'title': '剥裂',
                    'pov': 'char_chenmo',
                    'chapter_index': 1,
                    'chapter_script': [
                        {
                            'scene_no': 1,
                            'scene_header': '南涧磨石棚',
                            'camera_direction': '大场景三句立住雨后石棚，验裂交锋切中场景，听锤剥壳切近景1-2拍即拉走',
                            'protagonist_inner_shift': '听出灰线向内反渗→赌一把当众自验→剥出活脉反将赵管事一军',
                            'action_and_natural_turn': '赵管事借裂坯欲扣全棚季度工钱，陈墨当众顺灰线一凿剥壳，露出温润青云活芯，保住工钱却引来门外青衣买主留意。',
                            'dialogue_filter_result': '赵管事拿账本压人，陈墨话短不卑，纯对白快拍交锋。',
                            'exit_momentum': '工钱保住，但陈墨发现贴过裂口的灰白旧石片竟微微发烫，门外青衣客已朝他走来。',
                        }
                    ],
                    'planned_result': '保住工钱、露出听石手艺、埋下买主盯梢与旧石片异变。',
                    'chapter_hook': '门外青衣买主径直叫住陈墨，问他刚才那一凿是谁教的。',
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_chenmo',
                'text': json.dumps({
                    'name': '陈墨',
                    'role': '外门磨石学徒',
                    'life_background': '很长的出身背景档案。' * 20,
                    'daily_life_and_routine': '很长的日常作息档案。' * 20,
                    'high_value_pursuit': '保住季度工钱给娘抓药，攒出第一块下品灵石',
                    'ooc_redline': '吃亏不硬顶蠢仗，有实据才亮底牌',
                    'speech_and_habits': '话短平实，带石匠行话，不卑不亢',
                    'ability_limits': '凡人少年，善听锤辨裂，无灵力修为',
                    'knowledge_scope': '熟知南涧石棚规矩，尚不知废矿底层暗流',
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_zhao',
                'text': json.dumps({
                    'name': '赵管事',
                    'role': '南涧石棚验货管事',
                    'identity_and_appearance': '青衫微胖，袖口常夹硬皮验货簿',
                    'speech_and_habits': '开口拿行规与账目压人，笑里藏算计',
                    'interaction_etiquette_and_tactics': '对学徒居高临下，对买主满脸赔笑',
                    'ability_limits': '炼气二层，平日仅显露普通外门管事气度，不可暴露私吞残料之事',
                }, ensure_ascii=False),
            },
            {
                'source': 'card:world_rules',
                'text': json.dumps({
                    'title': '磨石棚行规',
                    'rule': '青云石原坯验裂崩口，整批工钱扣净并赔三块下品灵石',
                    'cost': '下品灵石市价十两银子，凡人学徒半年难攒一块',
                    'factions_and_hierarchy': '超长势力百科。' * 30,
                }, ensure_ascii=False),
            },
            {
                'source': 'voice-spec',
                'text': json.dumps({
                    'voice_name': '平实白描现场流',
                    'six_dimensions': {k: '冗长语感说明。' * 15 for k in ('register', 'cadence', 'psychic_distance', 'dialogue_texture', 'imagery_budget', 'pacing_payoff')},
                }, ensure_ascii=False),
            },
            {
                'source': 'expression-craft',
                'text': json.dumps([{'title': '示范卡', 'after_craft': '很长的示范段落。' * 25}], ensure_ascii=False),
            },
            {
                'source': 'attitude-matrix',
                'text': json.dumps([{'name': '态度卡', 'dialogue_channel': '很长的态度说明。' * 20}], ensure_ascii=False),
            },
            {
                'source': 'kb-references',
                'text': json.dumps([
                    {'layer': 'pinned_5b', 'key': '119.7_', 'excerpt': '很长的技法段落。' * 20},
                    {'layer': 'corpus_library', 'key': 'combat_tip', 'excerpt': '不相关的打斗技法。' * 20},
                ], ensure_ascii=False),
            },
            {
                'source': 'previous:0',
                'text': '前文铺垫段落。' * 120 + '\n\n雨终于停了，竹棚外的水槽发出哗哗闷响。',
            },
        ]
    }
    user_brief = compile_writer_briefing(pkg)
    total_len = len(CHANNEL2_VALVE_WRITER_PROMPT) + len(user_brief)
    assert total_len <= 3000, f'Step 5A prompt bloated: sys={len(CHANNEL2_VALVE_WRITER_PROMPT)} usr={len(user_brief)} total={total_len}'
    assert '古典修仙' in user_brief and '保留听石辨脉的凡人巧劲' in user_brief
    assert '【本书题材制法·' not in user_brief
    assert 'OP-S5-' not in user_brief
    assert '反杂碎红线' not in user_brief
    assert '题材用字' not in user_brief
    assert '冗长语感说明' not in user_brief
    assert '很长的示范段落' not in user_brief
    assert '不相关的打斗技法' not in user_brief
    assert '尚不知废矿底层暗流' not in user_brief
    assert '平日仅显露' not in user_brief
    assert '雨终于停了' in user_brief


def test_exhaustive_all_35_genres_40_atoms_42_tropes_40_presets_and_cascading_combos() -> None:
    """Exhaustive full-matrix guard across ALL 35 GENRE_*, ALL 40 AT_*, ALL 42 TR_*,
    ALL 40 CURATED_TROPE_COMBOS, and ALL valid cascading (channel x main x sub x trope) combos."""
    import sqlite3
    from nw.genre_kb_bridge import (
        _ATOM_TO_GENRE,
        get_genre_diction_profile,
        get_genre_interaction_profile,
        resolve_precise_genre_ids,
    )
    from nw.narrative_paradigms import resolve_narrative_paradigm
    from nw.operational_cards import (
        _TROPE_TO_SLOTS,
        extract_routing_signals_from_payload,
        select_operational_cards,
    )
    from nw.studio.combo_taxonomy import (
        ATOMIC_TYPES,
        ATOMIC_TYPE_MAP,
        CURATED_TROPE_COMBOS,
        TROPES,
        TROPE_MAP,
        filter_sub_types,
        filter_tropes_and_combos,
        list_main_types_for_channel,
    )

    # 1. 100% of ATOMIC_TYPES with a legacy_genre_id map cleanly in _ATOM_TO_GENRE
    for at in ATOMIC_TYPES:
        if at.get('legacy_genre_id'):
            assert at['id'] in _ATOM_TO_GENRE, f'Unmapped atomic type: {at["id"]}'

    # 2. 100% of 42 TROPES in combo_taxonomy map cleanly in _TROPE_TO_SLOTS
    for tr in TROPES:
        assert tr['id'] in _TROPE_TO_SLOTS, f'Unmapped trope in _TROPE_TO_SLOTS: {tr["id"]}'

    # 3. All 35 GENRE_* in library.db type_kb route cleanly with zero supernatural leakage into grounded genres
    lib_db = Path(r'D:\搭建\07_新框架_v0\workspace\library\library.db')
    if lib_db.is_file():
        conn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True)
        main_genres = [r[0] for r in conn.execute('SELECT type_id FROM type_kb ORDER BY type_id') if r[0].startswith('GENRE_')]
        conn.close()
        assert len(main_genres) == 35
        supernatural_set = {
            'GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_QIHUAN', 'GENRE_LINGYI',
            'GENRE_KONGBU', 'GENRE_MOSHI', 'GENRE_ZHUTIAN', 'GENRE_YOUXI', 'GENRE_ERCIYUAN',
        }
        for gid in main_genres:
            p = resolve_narrative_paradigm(genre_ids=[gid])
            d = get_genre_diction_profile(genre_ids=[gid])
            inter = get_genre_interaction_profile(genre_ids=[gid])
            assert p['id'] in {'P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8'}
            assert d['id'] and inter['id']
            for st in ('step1', 'step2', 'step3', 'step4', 'step5', 'step6'):
                cards = select_operational_cards(st, genre_ids=[gid], limit=3)
                assert len(cards) >= 1, f'{gid} {st} returned 0 cards'
                if gid not in supernatural_set:
                    for c in cards:
                        title = str(c.get('task_title') or '')
                        assert not any(k in title for k in ('超自然', '灵气', '功法', '修为', '鬼怪', '仙侠', '修仙')), (
                            f'Cross-genre leak on {gid} {st}: {c["card_id"]} {title}'
                        )

        # Spot-check critical single-genre fixes that previously fell back to wrong defaults
        assert resolve_narrative_paradigm(genre_ids=['GENRE_GUDAI_YANQING'])['id'] == 'P7'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_XIANDAI_YANQING'])['id'] == 'P8'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_NVXING'])['id'] == 'P8'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_KEHUAN'])['id'] == 'P3'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_SAIBO'])['id'] == 'P3'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_MOSHI'])['id'] == 'P5'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_SHEHUI'])['id'] == 'P5'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_XIANSHI'])['id'] == 'P6'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_JIATING'])['id'] == 'P6'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_ERTONG'])['id'] == 'P6'
        assert resolve_narrative_paradigm(genre_ids=['GENRE_TONGHUA'])['id'] == 'P6'
        assert get_genre_interaction_profile(['GENRE_YANQING'])['id'] != 'xianxia_wuxia'

    # 4. All 42 CURATED_TROPE_COMBOS (pure combo_profile without legacy_type_ids!) route cleanly & compile slim Step 5A
    assert len(CURATED_TROPE_COMBOS) == 42
    for preset in CURATED_TROPE_COMBOS:
        ch = preset['channel']
        mt = preset['match_any'][0]
        sub = [preset['match_any'][1]] if len(preset['match_any']) > 1 else []
        tropes = list(preset['tropes'])
        lbl = f"{'男频' if ch == 'male' else '女频'} › {ATOMIC_TYPE_MAP[mt]['name']} › {' / '.join(TROPE_MAP[t]['name'] for t in tropes)}"
        cp = {'channel': ch, 'main_type': mt, 'sub_types': sub, 'tropes': tropes, 'label': lbl}
        sigs = extract_routing_signals_from_payload({'project_card_reference': {'card': {'combo_profile': cp}}})
        assert sigs['genre_ids'], f'{preset["id"]} extracted empty genre_ids from pure combo_profile'
        p = resolve_narrative_paradigm(combo_profile=cp, genre_ids=sigs['genre_ids'])
        d = get_genre_diction_profile(genre_ids=sigs['genre_ids'], combo_profile=cp)

        # Zero paradigm/diction mis-routing across all 40 presets
        if mt in ('AT_DUSHI', 'AT_ZHICHANG') and 'TR_SHANGZHAN' in tropes:
            assert p['id'] == 'P3', f'{preset["id"]} urban business mis-routed to {p["id"]}'
        if mt in ('AT_LISHI', 'AT_GUDAI') and 'TR_ZHENGBA' in tropes:
            assert p['id'] == 'P4', f'{preset["id"]} historical hegemony mis-routed to {p["id"]}'
        if mt == 'AT_XIANXIA':
            assert p['id'] in ('P1', 'P2'), f'{preset["id"]} xianxia mis-routed to {p["id"]}'
            assert d['id'] == 'xianxia_xuanhuan', f'{preset["id"]} xianxia diction mis-routed to {d["id"]}'
        if ch == 'female' and mt in ('AT_DUSHI', 'AT_YANQING') and not (set(sub) & {'AT_GUDAI', 'AT_LISHI', 'AT_GONGTING', 'AT_JIAKONG'}):
            assert p['id'] != 'P7', f'{preset["id"]} modern female mis-routed to ancient court P7'
        if ch == 'female' and mt in ('AT_GUDAI', 'AT_LISHI') and (set(tropes) & {'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_QUANMOU'}):
            assert p['id'] == 'P7' and d['id'] == 'historical_court', f'{preset["id"]} ancient female mis-routed: {p["id"]}/{d["id"]}'

        # Step 5A slim compilation check
        s5 = compile_writer_briefing({
            'items': [
                {'source': 'project_card_reference', 'text': json.dumps({'card': {'title': preset['id'], 'combo_profile': cp}}, ensure_ascii=False)},
                {'source': 'scene:1', 'text': json.dumps({
                    'title': '首章', 'pov': 'c1',
                    'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '林青与周衡当面对峙，抛出核心筹码。'}],
                }, ensure_ascii=False)},
                {'source': 'card:c1', 'text': json.dumps({'name': '林青', 'want': '破局'}, ensure_ascii=False)},
                {'source': 'card:c2', 'text': json.dumps({'name': '周衡', 'want': '试探'}, ensure_ascii=False)},
            ]
        })
        assert len(s5) <= 2600 and 'OP-S5-' not in s5 and '题材用字' not in s5 and '周衡' in s5 and lbl in s5
        if mt in ('AT_DUSHI', 'AT_ZHICHANG') and 'TR_SHANGZHAN' in tropes:
            assert '都市职场 / 商战' in s5
        elif 'AT_ZHICHANG' not in [mt, *sub] and 'TR_SHANGZHAN' not in tropes:
            assert '都市职场 / 商战' not in s5

    # Ancient war (AT_LISHI + AT_ZHANZHENG) keeps ancient interaction profile, NOT modern squad!
    cp_ancient_war = {'channel': 'male', 'main_type': 'AT_LISHI', 'sub_types': ['AT_ZHANZHENG'], 'tropes': ['TR_ZHENGBA', 'TR_JIJIAN']}
    assert get_genre_interaction_profile(resolve_precise_genre_ids([], cp_ancient_war), combo_profile=cp_ancient_war)['id'] == 'history_court_ancient_romance'

    # 5. Sweep ALL valid cascading (channel x main_type x sub_type x trope) combos (>1,600 combinations)
    swept = 0
    for ch in ('male', 'female'):
        for m in list_main_types_for_channel(ch):
            mid = m['id']
            for sv in ([], *([s['id']] for s in filter_sub_types(ch, mid))):
                elig = filter_tropes_and_combos(ch, mid, sv)
                elig_tr = elig.get('tropes') if isinstance(elig, dict) else []
                tr_ids = [elig_tr[0]['id']] if elig_tr else []
                cp = {'channel': ch, 'main_type': mid, 'sub_types': sv, 'tropes': tr_ids}
                sigs = extract_routing_signals_from_payload({'project_card_reference': {'card': {'combo_profile': cp}}})
                assert resolve_narrative_paradigm(combo_profile=cp, genre_ids=sigs['genre_ids'])['id']
                assert get_genre_diction_profile(genre_ids=sigs['genre_ids'], combo_profile=cp)['id']
                assert select_operational_cards('step4', genre_ids=sigs['genre_ids'], tropes=sigs['tropes'], limit=3)
                swept += 1
    assert swept >= 1500


def test_full_chained_upstream_downstream_handoff_1a_to_6b_to_ch2(tmp_path: Path) -> None:
    """True chained end-to-end relay across ALL 13 substeps (0 -> 1A -> 1B -> 2A -> 2B -> 2C -> 3A -> 3B
    -> Ch1 4A/4B/5A/6A/6B real `card_updater` -> Ch2 4A/4B/5A & 3C rolling) with a real SQLite Store."""
    from nw.card_updater import apply_post_acceptance_card_updates
    from nw.cards import read_card, save_card
    from nw.models import Run
    from nw.project_card import project_card_reference, reference_genre_ids, save_project_card
    from nw.store import Store
    from nw.story_models import CardRef, StateDelta
    from nw.substep_pipeline import (
        check_story_cards_consistency,
        compile_sub2c_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        format_contract_for_sub1b,
        format_director_for_sub4b,
        merge_book_outline_with_contract,
        merge_chapter_card_substeps,
        merge_story_cards_substeps,
        merge_volume_outline_substeps,
    )

    store = Store(tmp_path / 'relay_book', create=True, test_mode=True)
    store.init_project('青瓦朱门')
    try:
        pure_cp = {
            'id': 'female:AT_YANQING+AT_GUDAI+AT_JIAKONG:TR_ZHAIDOU+TR_QUANMOU',
            'channel': 'female',
            'main_type': 'AT_YANQING',
            'sub_types': ['AT_GUDAI', 'AT_JIAKONG'],
            'tropes': ['TR_ZHAIDOU', 'TR_QUANMOU'],
            'label': '女频 › 言情 + 古代 + 架空朝代 › 宅斗流 / 权谋流',
        }
        save_project_card(store, {'idea': '庶女凭骑缝税票破夺产局', 'constraints': '雅致克制', 'combo_id': pure_cp['id'], 'combo_profile': pure_cp})
        proj_ref = project_card_reference(store)
        assert proj_ref and reference_genre_ids(proj_ref) == ['GENRE_YANQING', 'GENRE_LISHI']

        # 1A -> 1B -> merged book_outline
        b1a = compile_sub1a_briefing({'project_card_reference': proj_ref, 'brief': {'text': '庶女凭旧契破嫡母夺产局'}})
        assert '宅斗流' in b1a and '权谋流' in b1a and '雅致克制' in b1a
        assert 'OP-S1-' not in b1a and '电竞' not in b1a
        sub1a = {
            'title': '青瓦朱门', 'core_selling_point': '骑缝票反杀嫡母夺产', 'genre_fusion_plan': '古言礼制+宅斗账本',
            'core_mystery_and_symbol': {'surface_mystery': '税票来路', 'hidden_truth': '漕运欠单', 'core_plot_items': '双斜纹暗纹竹牌'},
        }
        p1b = format_contract_for_sub1b(sub1a)
        assert 'OP-S1-07' in p1b and 'OP-S1-06' in p1b and '双斜纹暗纹竹牌' in p1b
        sub1b = {
            'title': '青瓦朱门', 'text': '沈清晏破周氏夺产局并查入西市茶仓。',
            'world_and_cast_needs': '世界卡：顺天府茶税骑缝制；人物卡：沈清晏、周氏、谢珩。',
        }
        outline = merge_book_outline_with_contract(sub1a, sub1b)
        assert outline['core_mystery_and_symbol']['core_plot_items'] == '双斜纹暗纹竹牌'

        # 2A -> 2B -> 2C -> merged story_cards + clock cards
        p2 = {'project_card_reference': proj_ref, 'book_outline': outline}
        b2a = compile_sub2a_briefing(p2)
        assert '顺天府茶税骑缝制' in b2a and '灵石' not in b2a
        sub2a = {'world_cards': [{'id': 'world_tax', 'title': '顺天府茶税骑缝制', 'rule': '官册与家册合缝盖朱印', 'cost': '差三成坐实侵产', 'locations': '伯府正厅、西市茶行'}]}
        b2b = compile_sub2b_briefing(p2, sub2a['world_cards'])
        assert '沈清晏' in b2b and '狐狸精' not in b2b
        sub2b = {'character_cards': [
            {'id': 'char_shen', 'name': '沈清晏', 'role': '主角', 'character_tier': 'protagonist', 'want': '保茶田', 'speech_and_habits': '温软沉静', 'knowledge_scope': '熟知茶庄旧账'},
            {'id': 'char_zhou', 'name': '周氏', 'role': '嫡母', 'character_tier': 'core', 'want': '吞茶田', 'speech_and_habits': '春风藏刀'},
            {'id': 'char_xie', 'name': '谢珩', 'role': '世子', 'character_tier': 'core', 'want': '查漕运', 'speech_and_habits': '懒散带笑'},
        ]}
        assert check_story_cards_consistency(outline, sub2a['world_cards'], sub2b['character_cards']) == []
        b2c = compile_sub2c_briefing(p2, sub2a['world_cards'], sub2b['character_cards'])
        assert 'OP-S2-07' in b2c and 'OP-S2-08' in b2c and 'OP-S2-09' in b2c
        sub2c = {
            'character_relations': [{'character_id': 'char_shen', 'character_name': '沈清晏', 'asymmetric_relations': [{'target_id': 'char_zhou', 'target_name': '周氏', 'trust': '低', 'surface_attitude': '端方', 'true_attitude': '戒备'}]}],
            'villain_schemes': [{'id': 'sch_1', 'title': '周氏暗吞茶田案', 'mastermind_id': 'char_zhou', 'mastermind_name': '周氏', 'stages': '1→2→3', 'exposure_weakness': '骑缝税票', 'trigger_window': '第1-5章'}],
            'npc_autonomous_events': [{'id': 'ev_1', 'title': '西市茶行提前封仓', 'actors': ['char_zhou'], 'trigger_window': '第2章', 'offscreen_actions': '连夜转运旧册'}],
        }
        s2 = merge_story_cards_substeps(sub2a, sub2b, sub2c)
        all_worlds = [
            *s2['world_cards'],
            {'id': 'world_independent_subplots', 'title': 'NPC自主事件与势力暗线时钟', 'world_autonomous_events': '西市茶行提前封仓', 'text': '西市茶行提前封仓', 'visibility': 'author_only'},
            {'id': 'world_villain_schemes', 'title': '反派阴谋链与暗流推进时钟', 'structural_tension': '周氏暗吞茶田案', 'text': '周氏暗吞茶田案', 'visibility': 'author_only'},
        ]

        # 3A -> 3B -> merged volume_outline
        p3 = {'project_card_reference': proj_ref, 'book_outline': outline, 'world_cards': all_worlds, 'character_cards': s2['character_cards'], 'volume_index': 1}
        b3a = compile_sub3a_briefing(p3)
        assert '周氏暗吞茶田案' in b3a and '西市茶行提前封仓' in b3a and 'OP-S3-' in b3a
        sub3a = {'title': '第一卷', 'goal': '破夺产局', 'volume_stages': [{'title': '秋库立威', 'chapter_range': '1-3', 'protagonist_journey': '破夺产局获竹牌'}]}
        b3b = compile_sub3b_briefing(p3, sub3a)
        assert 'OP-S3-06' in b3b and '非历史朝堂题材' not in b3b
        sub3b = {'detailed_chapters': [
            {'chapter_index': 1, 'title': '秋库对印', 'chosen_craft': '礼数藏锋', 'event_progression': '沈清晏以骑缝票破周氏夺产局，获谢珩竹牌。', 'chapter_gain_or_shift': '暂理茶庄三个月'},
            {'chapter_index': 2, 'title': '西市暗秤', 'event_progression': '沈清晏携竹牌赴西市茶仓，与谢珩联手截下漕运副账。', 'chapter_gain_or_shift': '截获副账'},
        ]}
        vol = merge_volume_outline_substeps(sub3a, sub3b)

        # Ch1 4A -> 4B -> 5A -> 6B real `card_updater` -> Ch2 4A/4B/5A & 3C rolling
        p4_1 = {'project_card_reference': proj_ref, 'chapter_index': 1, 'current_detailed_chapter': vol['detailed_chapters'][0], 'character_cards': s2['character_cards'], 'world_cards': all_worlds}
        sub4a = {'pov': 'char_shen', 'characters': ['char_shen', 'char_zhou', 'char_xie'], 'narrative_person': 'third_limited', 'forbidden_spoiler_terms': ['户部尚书幕后主使']}
        assert '4A 视角' in compile_sub4a_briefing(p4_1)
        assert '4B 场景因果' in compile_sub4b_briefing({**p4_1, 'substep_4a_director': sub4a})
        assert '礼数藏锋' in compile_sub4b_briefing({**p4_1, 'substep_4a_director': sub4a})
        assert format_director_for_sub4b(sub4a, vol['detailed_chapters'][0])
        wc_out = {'time_cursor': '秋祭当日午后', 'protagonist_location': '定远伯府偏院', 'countdowns': ['三日后西市茶行开秤'], 'resources_and_inventory': '骑缝票、暗纹竹牌'}
        ch1_card = merge_chapter_card_substeps(sub4a, {'title': '秋库对印', 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '沈清晏呈骑缝票破周氏局，谢珩赠暗纹竹牌。'}], 'world_cursor_out': wc_out})

        # Save v1 cards + Ch1 draft into Store and run REAL `apply_post_acceptance_card_updates`
        settings_refs = []
        for w in all_worlds:
            ref = save_card(store, {'card_id': w['id'], 'kind': 'world', 'origin': 'author', 'body': {'visibility': 'public', 'text': w.get('text') or w.get('rule') or w['title'], **{k: v for k, v in w.items() if k != 'id'}}}, None)
            settings_refs.append({'card_id': ref.card_id, 'version': ref.version})
        for c in s2['character_cards']:
            ref = save_card(store, {'card_id': c['id'], 'kind': 'character', 'origin': 'author', 'body': {'visibility': 'public', **{k: v for k, v in c.items() if k != 'id'}}}, None)
            settings_refs.append({'card_id': ref.card_id, 'version': ref.version})
        ref_ch1 = save_card(store, {'card_id': 'chapter_1', 'kind': 'chapter', 'origin': 'author', 'body': {'visibility': 'public', 'goal': '破局', 'consequence': '暂理茶庄', 'text': '秋库对印', **{k: v for k, v in ch1_card.items() if k not in ('id', 'chapter_index')}}}, None)
        settings_refs.append({'card_id': ref_ch1.card_id, 'version': ref_ch1.version})

        ch1_prose = '秋雨斜打青瓦。沈清晏呈出顺天府骑缝票保住茶庄，西廊下谢珩留下双斜纹暗纹竹牌。'
        ch1_row = store.add_chapter(1, '秋库对印')
        sc1_row = store.add_scene(ch1_row.id, 1, json.dumps(ch1_card, ensure_ascii=False))
        store.add_run(Run('run1', sc1_row.id, 'write', 'fake', 'test', '{}', '{}', '{}', ch1_prose, 'stop', '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:01Z'))
        dr1_row = store.add_draft(sc1_row.id, ch1_prose, 'complete', 'run1')

        delta = StateDelta(
            id='d1', branch_id='main', base_revision=0, draft_id=dr1_row.id, manifest_id='m1',
            operations=(
                {'op': 'set', 'entity_id': 'char_shen', 'predicate': 'mood', 'holder': 'char_shen', 'claim': 'fact', 'new_value': '警觉沉定，决意赴西市拆局'},
                {'op': 'set', 'entity_id': 'char_shen', 'predicate': 'location', 'holder': 'WORLD', 'claim': 'fact', 'new_value': '定远伯府西廊偏院'},
                {'op': 'set', 'entity_id': 'char_shen', 'predicate': 'physical_state', 'holder': 'WORLD', 'claim': 'fact', 'new_value': '淋雨微寒，袖藏暗纹竹牌'},
                {'op': 'set', 'entity_id': 'char_shen', 'predicate': 'knowledge_about_xie', 'holder': 'char_shen', 'claim': 'fact', 'new_value': '得知茶田牵涉户部漕运欠单'},
                {'op': 'set', 'entity_id': '__WORLD_CURSOR__', 'predicate': 'world_cursor', 'holder': 'WORLD', 'claim': 'fact', 'new_value': wc_out},
            ),
            findings=(), sha256='0' * 64,
        )
        snapshot = {'settings': settings_refs}
        updated = apply_post_acceptance_card_updates(store, snapshot, {sc1_row.id: delta})
        assert len(updated) >= 2

        v2_by_id = {s['card_id']: read_card(store, CardRef(s['card_id'], s['version'])) for s in snapshot['settings']}
        ch2_chars = [{'id': cid, **row['body']} for cid, row in v2_by_id.items() if row['kind'] == 'character']
        ch2_worlds = [{'id': cid, **row['body']} for cid, row in v2_by_id.items() if row['kind'] == 'world']

        # Ch2 4A, 4B, 5A slim & 3C rolling ALL inherit real Store v2 state!
        p4_2 = {'project_card_reference': proj_ref, 'chapter_index': 2, 'current_detailed_chapter': vol['detailed_chapters'][1], 'character_cards': ch2_chars, 'world_cards': ch2_worlds, 'world_cursor_in': wc_out, 'previous_prose_tail': ch1_prose}
        b4a_2 = compile_sub4a_briefing(p4_2)
        assert '警觉沉定' in b4a_2 and '淋雨微寒' in b4a_2 and '三日后西市茶行开秤' in b4a_2
        s5_2 = compile_writer_briefing({
            'items': [
                {'source': 'project_card_reference', 'text': json.dumps(proj_ref, ensure_ascii=False)},
                {'source': 'scene:2', 'text': json.dumps({'title': '西市暗秤', 'pov': 'char_shen', 'chapter_index': 2, 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '沈清晏与谢珩截下漕运副账。'}]}, ensure_ascii=False)},
                *[{'source': f'card:{c["id"]}', 'text': json.dumps(c, ensure_ascii=False)} for c in ch2_chars],
                *[{'source': f'card:{w["id"]}', 'text': json.dumps(w, ensure_ascii=False)} for w in ch2_worlds],
                {'source': 'previous:1', 'text': ch1_prose},
            ]
        })
        assert len(s5_2) <= 2600 and '警觉沉定' in s5_2 and '淋雨微寒' in s5_2 and '户部漕运欠单' in s5_2
        b3c = compile_sub3c_rolling_briefing({'project_card_reference': proj_ref, 'start_chapter': 3, 'end_chapter': 8, 'volume_title': '第一卷', 'recent_chapter_summaries': [v2_by_id['chapter_1']['body']['actual_summary']], 'world_cursor_prose': '三日后西市茶行开秤'})
        assert 'OP-S3-07' in b3c and '定稿正文约' in b3c and '三日后西市茶行开秤' in b3c
    finally:
        store.connection.close()


def test_82_atomic_trope_playbooks_parity_isolation_and_cascading_combos() -> None:
    """Lock 40/40 AT_*, 42/42 TR_*, 40/40 curated combos, 5 drive modes, Step 5A zero-bloat, and strict gates."""
    from nw.atomic_trope_playbooks import (
        ATOMIC_TYPE_PLAYBOOKS,
        CURATED_COMBO_SYNERGY,
        STORY_DRIVE_MODES,
        TROPE_PLAYBOOKS,
        assemble_combo_design_block,
        infer_default_story_drive_mode,
        resolve_secret_mode,
    )
    from nw.genre_kb_bridge import resolve_precise_genre_ids
    from nw.narrative_paradigms import resolve_narrative_paradigm
    from nw.operational_cards import render_operational_cards_block
    from nw.studio.combo_taxonomy import (
        ATOMIC_TYPES,
        CHANNELS,
        CURATED_TROPE_COMBOS,
        TROPES,
        filter_sub_types,
        filter_tropes_and_combos,
        list_main_types_for_channel,
    )

    assert set(ATOMIC_TYPE_PLAYBOOKS.keys()) == {a['id'] for a in ATOMIC_TYPES}
    assert set(TROPE_PLAYBOOKS.keys()) == {t['id'] for t in TROPES}
    assert set(CURATED_COMBO_SYNERGY.keys()) == {c['id'] for c in CURATED_TROPE_COMBOS}
    assert len(STORY_DRIVE_MODES) == 5
    assert 'TR_TIANFU' in TROPE_PLAYBOOKS and 'TR_XUEMAI' in TROPE_PLAYBOOKS

    # 6 golden-finger archetype cards auto-route cleanly in 1A/1B/2B/3A (never Step 5A)
    from nw.atomic_trope_playbooks import GOLDEN_FINGER_PLAYBOOKS, detect_golden_finger_archetype
    assert len(GOLDEN_FINGER_PLAYBOOKS) == 6
    assert detect_golden_finger_archetype({'main_type': 'AT_XUANHUAN', 'tropes': ['TR_TIANFU']})['id'] == 'GF_TALENT_BLOODLINE'
    assert detect_golden_finger_archetype({'main_type': 'AT_XUANHUAN', 'tropes': ['TR_XUEMAI']})['id'] == 'GF_TALENT_BLOODLINE'
    assert detect_golden_finger_archetype({'main_type': 'AT_DUSHI', 'tropes': ['TR_XITONG']})['id'] == 'GF_SYSTEM_PANEL'
    assert detect_golden_finger_archetype({'main_type': 'AT_XIANXIA'}, '戒指老祖残魂随身指点')['id'] == 'GF_MENTOR_SPIRIT'
    assert detect_golden_finger_archetype({'main_type': 'AT_MOSHI'}, '觉醒随身空间囤货')['id'] == 'GF_ARTIFACT_SPACE'
    assert detect_golden_finger_archetype({'main_type': 'AT_GUDAI', 'sub_types': ['AT_CHONGSHENG']})['id'] == 'GF_FORESIGHT_SIM'
    assert detect_golden_finger_archetype({'main_type': 'AT_DUSHI'}, '无金手指靠专业商战')['id'] == 'GF_CRAFT_NO_CHEAT'
    b1a_tf = assemble_combo_design_block(
        'step1', substep='1a',
        combo_profile={'channel': 'male', 'main_type': 'AT_XUANHUAN', 'sub_types': ['AT_GAOWU'], 'tropes': ['TR_SHENGJI', 'TR_TIANFU']},
    )
    assert '金手指分型「天赋/血脉/异能/基因觉醒类金手指」' in b1a_tf and 'P_M_XH_09' in b1a_tf

    # All 5 opening premises have dedicated craft cues in 1A
    for prem_id, kw in (
        ('AT_CHUANYUE', '认知差'),
        ('AT_CHONGSHENG', '蝴蝶效应'),
        ('AT_CHUANSHU', '原著'),
        ('AT_KUAICHUAN', '双层结构'),
        ('AT_XITONG', '放大器'),
    ):
        blk = assemble_combo_design_block(
            'step1', substep='1a',
            combo_profile={'channel': 'female', 'main_type': 'AT_GUDAI', 'sub_types': [prem_id], 'tropes': ['TR_ZHAIDOU']},
        )
        assert kw in blk

    # Secret mode adaptation prevents forcing dark secrets onto slice-of-life/sweet romance
    assert resolve_secret_mode({'channel': 'female', 'main_type': 'AT_XIAOYUAN', 'sub_types': ['AT_YANQING'], 'tropes': ['TR_TIANCHONG']}) == 'light'
    assert resolve_secret_mode({'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': [], 'tropes': ['TR_TANAN']}) == 'required'

    # Short-drama 4-step escalation gate: ON for high-conflict climax, OFF for buffer & P1/P4/P6
    assert '四阶升级链' in assemble_combo_design_block(
        'step4', substep='4b',
        combo_profile={'channel': 'female', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_HAOMEN'], 'tropes': ['TR_NUEZHA']},
        rhythm_hint='高潮 climax 打脸', paradigm_id='P8',
    )
    assert '四阶升级链' not in assemble_combo_design_block(
        'step4', substep='4b',
        combo_profile={'channel': 'female', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_HAOMEN'], 'tropes': ['TR_NUEZHA']},
        rhythm_hint='缓冲 buffer 日常', paradigm_id='P8',
    )
    assert '四阶升级链' not in assemble_combo_design_block(
        'step4', substep='4b',
        combo_profile={'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN']},
        rhythm_hint='高潮 climax', paradigm_id='P1',
    )

    # All 40 curated multi-trope combos match their exact synergy rule
    for cc in CURATED_TROPE_COMBOS:
        cp = {'channel': cc['channel'], 'main_type': cc['match_any'][0], 'sub_types': [], 'tropes': list(cc['tropes'])}
        assert cc['id'] in assemble_combo_design_block('step1', substep='1a', combo_profile=cp)

    # Step 5A & 6B strictly zero-bloat
    op5 = render_operational_cards_block(
        'step5', substep='5a', limit=1, compact=True,
        combo_profile={'channel': 'female', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_HAOMEN'], 'tropes': ['TR_NUEZHA']},
        genre_ids=['GENRE_DUSHI', 'GENRE_YANQING'],
    )
    assert '精准类型×流派星月设计规格' not in op5
    assert assemble_combo_design_block('step6', substep='6b', combo_profile={'main_type': 'AT_DUSHI', 'tropes': ['TR_SHANGZHAN']}) == ''

    # Exhaustive sweep across cascading combos: 100% non-empty in 1A/2B/3A/4B/6A and compact
    audited = 0
    for ch in CHANNELS:
        cid = ch['id']
        for mt in list_main_types_for_channel(cid):
            for st in filter_sub_types(cid, mt['id']):
                ti = filter_tropes_and_combos(cid, mt['id'], [st['id']])
                for tr in ti.get('eligible_tropes', [])[:2]:
                    audited += 1
                    cp = {'channel': cid, 'main_type': mt['id'], 'sub_types': [st['id']], 'tropes': [tr['id']]}
                    gids = resolve_precise_genre_ids({'combo_profile': cp}, cp)
                    pid = resolve_narrative_paradigm(genre_ids=gids, combo_profile=cp)['id']
                    assert infer_default_story_drive_mode(cp, gids)['id'] in STORY_DRIVE_MODES
                    b1a = assemble_combo_design_block('step1', substep='1a', combo_profile=cp, genre_ids=gids, paradigm_id=pid)
                    b4b = assemble_combo_design_block('step4', substep='4b', combo_profile=cp, genre_ids=gids, rhythm_hint='高潮 climax', paradigm_id=pid)
                    assert b1a and len(b1a) <= 850
                    assert b4b and len(b4b) <= 850
                    if pid in ('P1', 'P4', 'P6'):
                        assert '四阶升级链' not in b4b
    assert audited >= 2500


def test_new_schema_handoffs_drive_mode_secret_and_secondary_pov() -> None:
    """Verify story_drive_mode, ending_tone, combo_design_blueprint, personal_secret, and secondary_pov_beats handoffs."""
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.stage_briefings import _render_book_outline_prose, _render_character_card
    from nw.substep_pipeline import (
        compile_sub4b_briefing,
        format_contract_for_sub1b,
        merge_book_outline_with_contract,
        merge_chapter_card_substeps,
    )

    cp = {'channel': 'female', 'main_type': 'AT_GUDAI', 'sub_types': ['AT_CHONGSHENG'], 'tropes': ['TR_ZHAIDOU', 'TR_JINGSHANG'], 'label': '古代+重生+宅斗/经商'}
    proj_ref = {'card': {'title': '青瓦商局', 'combo_profile': cp, 'author_idea': '重生庶女靠商号翻盘'}}
    c1a = {
        'title': '青瓦商局',
        'reader_promise': '重生避祸与宅斗经商双线翻盘',
        'story_drive_mode': 'plot_driven（以经商攒底气与宅斗夺权为主轴，严禁中途转向恋爱脑）',
        'ending_tone': 'HE（大势落定、商号独立、良人并肩）',
        'dual_climax_plan': '卷中感情线升温，卷末主线宅斗翻盘错峰爆发',
        'combo_design_blueprint': '古代宗法礼制做骨架，重生先知+蝴蝶效应供变量，经商私产支撑宅斗反杀',
    }
    b1b = format_contract_for_sub1b(c1a, {'project_card_reference': proj_ref})
    assert 'plot_driven' in b1b and 'HE（大势落定' in b1b and '经商攒下的私产与人脉成为后院宅斗的硬底气' in b1b
    merged_outline = merge_book_outline_with_contract(c1a, {'title': '青瓦商局', 'text': '全书总纲'})
    prose_2 = '\n'.join(_render_book_outline_prose(merged_outline, focus='story_cards'))
    prose_3 = '\n'.join(_render_book_outline_prose(merged_outline, focus='volume'))
    assert 'plot_driven' in prose_2 and '青瓦商局' in prose_2 and '经商私产支撑宅斗反杀' in prose_2
    assert '错峰爆发' in prose_3 and 'HE（大势落定' in prose_3

    char_md = _render_character_card({
        'id': 'char_shen', 'name': '沈清晏', 'role': '主角', 'want': '拿回生母嫁妆',
        'fear_and_bottom_line': '最怕幼弟再遭前世横祸', 'personal_secret': '重生归来知晓三年后盐政旧案',
    })
    assert '最怕幼弟再遭前世横祸' in char_md and '重生归来知晓三年后盐政旧案' in char_md

    # Secondary POV beats: carried cleanly in third_limited, suppressed in first-person!
    d4a_third = {'pov': 'char_shen', 'characters': ['char_shen', 'char_lin'], 'narrative_person': 'third_limited',
                 'secondary_pov_beats': [{'pov': 'char_lin', 'beat': '章尾短场切反派误判主角底牌'}]}
    b4b_third = compile_sub4b_briefing({
        'project_card_reference': proj_ref, 'chapter_index': 1,
        'current_detailed_chapter': {'chapter_index': 1, 'title': '试秤', 'event_progression': '沈清晏亮出旧账。'},
        'substep_4a_director': d4a_third,
    })
    assert '4A 已授权副视角短场' in b4b_third and 'char_lin' in b4b_third
    m4 = merge_chapter_card_substeps(d4a_third, {'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '亮账。'}]})
    assert m4.get('secondary_pov_beats') == d4a_third['secondary_pov_beats']

    s5_third = compile_writer_briefing({'items': [
        {'source': 'project_card_reference', 'text': json.dumps(proj_ref, ensure_ascii=False)},
        {'source': 'scene:1', 'text': json.dumps(m4, ensure_ascii=False)},
        {'source': 'card:char_shen', 'text': json.dumps({'id': 'char_shen', 'name': '沈清晏', 'role': '主角'}, ensure_ascii=False)},
    ]})
    assert '本章授权短切副视角' in s5_third and 'char_lin' in s5_third

    m4_first = {**m4, 'narrative_person': 'first'}
    s5_first = compile_writer_briefing({'items': [
        {'source': 'project_card_reference', 'text': json.dumps(proj_ref, ensure_ascii=False)},
        {'source': 'scene:1', 'text': json.dumps(m4_first, ensure_ascii=False)},
        {'source': 'card:char_shen', 'text': json.dumps({'id': 'char_shen', 'name': '沈清晏', 'role': '主角'}, ensure_ascii=False)},
    ]})
    assert '本章授权短切副视角' not in s5_first


def test_prewrite_persistence_anti_fluff_gates_and_step0_anchors(tmp_path: Path) -> None:
    """Verify Step 0 anchors + solo AT_CHUANYUE, TOC pruning, pacing backfill, anti-fluff gates,
    Step 1.5/3.5 stress-test builders, and real workflow_v2 card persistence whitelists."""
    from nw.context.stage_briefings import format_project_card_prose
    from nw.narrative_paradigms import (
        build_outline_stress_test_prompt,
        build_volume_blueprint_stress_test_prompt,
        get_explicit_material_specs,
    )
    from nw.project_card import project_card_reference, save_project_card
    from nw.store import Store
    from nw.studio.production_inputs import freeze_wizard
    from nw.substep_pipeline import (
        check_book_outline_substance,
        check_volume_chapters_substance,
        normalize_volume_outline,
    )

    # 1. Step 0: solo AT_CHUANYUE (legacy_genre_id='') bridges cleanly by channel; combo label enters auto_brief; 4 anchors persist
    class _StubLib:
        def get_type(self, ident: str) -> dict:
            return {'id': ident, 'name': ident, 'definition': '', 'includes': [], 'excludes': [], 'features': [], 'examples': [], 'counterexamples': [], 'version': 0}
    wiz = freeze_wizard(
        {
            'design_mode': 'auto',
            'creative_workflow': True,
            'combo': {'channel': 'female', 'main_type': 'AT_CHUANYUE', 'sub_types': [], 'tropes': ['TR_JINGSHANG']},
            'narrative_person': 'third_limited',
            'story_drive_mode': 'plot_driven',
            'ending_tone': 'HE',
            'golden_finger_hint': '无超自然外挂，靠现代商业账本破局',
        },
        library=_StubLib(),
        six_step=True,
    )
    assert wiz['genre_ids'] == ['GENRE_YANQING']
    assert '穿越' in wiz['idea'] and '经商流' in wiz['idea']
    store = Store(tmp_path / 'step0_book', create=True, test_mode=True)
    store.init_project('商账破局')
    try:
        save_project_card(store, wiz)
        pref = project_card_reference(store)
        prose = format_project_card_prose(pref)
        assert '叙述人称：third_limited' in prose
        assert '主驱动轴：plot_driven' in prose
        assert '结局基调：HE' in prose
        assert '现代商业账本破局' in prose
    finally:
        store.connection.close()

    # 2. Pure TOC textbook directory stubs pruned from pinned stage materials
    assert not any(k.startswith('板块132') for k, _ in get_explicit_material_specs('1A'))
    assert not any(k.startswith('板块61') or k.startswith('板块47') for k, _ in get_explicit_material_specs('3B'))
    assert not any(k.startswith('板块47') for k, _ in get_explicit_material_specs('4A'))
    assert not any(k.startswith('板块67') for k, _ in get_explicit_material_specs('4B'))

    # 3. normalize_volume_outline preserves obstacle_and_info_gap & auto-backfills tension_level from pacing_table
    norm_vol = normalize_volume_outline({
        'title': '第一卷',
        'pacing_table': [{'chapter_index': 1, 'tension_level': '重章高潮', 'stage_engine': 'SE_ANTAGONIST_DUEL'}],
        'detailed_chapters': [{
            'chapter_index': 1,
            'title': '秋库验票',
            'protagonist_active_task': '凭半张骑缝税票保住生母茶田',
            'obstacle_and_info_gap': '嫡母以为官册已销毁，不知女主藏有顺天府副票',
            'event_progression': '沈清晏在阖府请安时当众摊开骑缝税票与采买实录，逼得周氏当场改口退田，却暗中惊动西市眼线。',
            'chapter_gain_or_shift': '保住茶田地契，被西市茶行盯上',
            'chapter_hook': '管家袖中滑出与三年前失踪兄长同款的双斜纹竹牌',
        }],
    })
    dc0 = norm_vol['detailed_chapters'][0]
    assert dc0['tension_level'] == '重章高潮'
    assert dc0['stage_engine'] == 'SE_ANTAGONIST_DUEL'
    assert '顺天府副票' in dc0['obstacle_and_info_gap']

    # 4. Zero-token book_outline substance gate catches cliché/hollow outlines, passes solid Xingyue outline
    bad_outline_issues = check_book_outline_substance({
        'title': '空心书',
        'core_selling_point': '主角凭借智慧与努力逆袭，一路逆袭成为绝世强者',
    }, substep_mode=True)
    assert any('万金油套话' in x for x in bad_outline_issues)
    assert any('no_easy_exit' in x for x in bad_outline_issues)
    assert any('first_30_payoff_ladder' in x for x in bad_outline_issues)
    assert any('volume_roadmap' in x for x in bad_outline_issues)
    assert any('world_and_cast_needs' in x for x in bad_outline_issues)

    good_outline_issues = check_book_outline_substance({
        'title': '青瓦朱门',
        'core_selling_point': '被夺嫁妆的庶女手握顺天府骑缝副票，在七日交割死线前借宗法礼制反杀嫡母与漕运黑手',
        'no_easy_exit': '出逃即被以逃奴发卖、报官则顺天府主簿与嫡母勾结，唯有在阖府寿宴当众合缝验票',
        'first_30_payoff_ladder': '1-3章合缝保田→8-12章截获西市茶仓暗账→25-30章揭穿户部漕运亏空',
        'world_and_cast_needs': '世界卡：茶税骑缝制；人物卡：沈清晏、周氏、谢珩',
        'volume_roadmap': [{'volume_index': 1, 'title': '第一卷', 'core_conflict': '夺产与茶税暗账', 'volume_climax': '逼嫡母交出中馈却引来户部追查'}],
    }, substep_mode=True)
    assert good_outline_issues == []

    # 5. A tense sequence may span chapters. Structural checks catch missing
    # or copied events. Send the actual vague passage to the story editor.
    sequence = [
        {'chapter_index': 1, 'tension_level': '重章高潮', 'protagonist_active_task': '查案', 'event_progression': '主角出门查案，与反派展开激烈交锋，一番试探后略占上风，发现关键线索留悬念。', 'chapter_gain_or_shift': '占上风', 'chapter_hook': '风暴才刚刚开始'},
        {'chapter_index': 2, 'tension_level': '重章高潮', 'protagonist_active_task': '对峙', 'event_progression': '主角来到茶楼与管事谈妥三百两银子的契约条款，当场验明印鉴并扣留押金收据。', 'chapter_gain_or_shift': '拿收据'},
        {'chapter_index': 3, 'tension_level': '重章高潮', 'protagonist_active_task': '截货', 'event_progression': '主角在码头拦下三车假茶，当众撬开木箱露出夹层里的私盐账册，掌柜脸色大变。', 'chapter_gain_or_shift': '截私盐'},
        {'chapter_index': 4, 'tension_level': '重章高潮', 'protagonist_active_task': '摊牌', 'event_progression': '主角在祠堂当众合对两半骑缝票，戳穿二房侵吞祭田的旧账，族老拍案逐人出祠。', 'chapter_gain_or_shift': '夺祭田'},
    ]
    from nw.plot_review import volume_review_briefing, revision_notes
    issues = check_volume_chapters_substance(sequence)
    assert not any('连续 4 章' in issue for issue in issues)
    assert any('第1章' in text for text in check_volume_chapters_substance([
        {**sequence[0], 'event_progression': '查案'},
    ]))
    assert any('第4章' in text for text in check_volume_chapters_substance([
        *sequence[:3], {**sequence[3], 'event_progression': sequence[2]['event_progression']},
    ]))
    review = volume_review_briefing({'candidate_volume_outline': {'detailed_chapters': sequence},
                                    'substance_issues': issues})
    assert all(row['event_progression'] in review for row in sequence)
    feedback = '第1章发现的线索是什么，凭什么据此找上茶楼管事？'
    assert feedback in revision_notes({'verdict': 'rework_volume', 'weaknesses': [feedback]})
    assert check_volume_chapters_substance(norm_vol['detailed_chapters']) == []

    # 6. Step 1.5 & 3.5 editorial stress-test prompt builders
    p15 = build_outline_stress_test_prompt()
    p35 = build_volume_blueprint_stress_test_prompt()
    assert 'high_concept_hook' in p15 and 'deadlock_solidity' in p15 and 'rework_outline' in p15
    assert '发现了什么' in p35 and '改变了局面' in p35 and 'rework_volume' in p35
    assert '重要的一场戏可以跨章' in p35 and '具体章号' in p35

    # 7. Verify workflow_v2 persistence whitelists actually include all newly added fields
    from nw import workflow_v2
    from nw.cards import CHARACTER_TEXT_FIELDS
    assert 'personal_secret' in CHARACTER_TEXT_FIELDS
    private = {'name':'赵安', 'role':'班长', 'want':'保住全班名额', 'personal_secret':'自己已经退学'}
    assert workflow_v2._character_card_body(private, 0)['personal_secret'] == private['personal_secret']
    wf_src = Path(workflow_v2.__file__).read_text(encoding='utf-8')
    for required_field in ("'story_drive_mode'", "'ending_tone'", "'dual_climax_plan'", "'combo_design_blueprint'", "'no_easy_exit'", "'first_30_payoff_ladder'", "'secondary_pov_beats'"):
        assert required_field in wf_src, f'Missing persistence whitelist field in workflow_v2.py: {required_field}'


def test_per_scene_craft_switching_chosen_craft_and_urban_gaowu_fix() -> None:
    """Verify 3-tier flexible writing craft (44 trope baselines -> chapter chosen_craft/skip_fast ->
    per-scene scene_craft switching in 4B->5A), AT_DUSHI+AT_GAOWU routing fix, and legacy guidance dedup."""
    from nw.atomic_trope_playbooks import (
        SCENE_CRAFT_TOOLKIT,
        TROPE_WRITING_CRAFT,
        assemble_combo_design_block,
        get_step5_trope_craft_cue,
    )
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.genre_kb_bridge import get_genre_diction_profile, resolve_precise_genre_ids
    from nw.models import Draft
    from nw.narrative_paradigms import resolve_narrative_paradigm
    from nw.scene_messages import draft_messages
    from nw.studio.combo_taxonomy import TROPES
    from nw.substep_pipeline import compile_sub4b_briefing, merge_chapter_card_substeps

    # 1. 44/44 trope writing craft parity + 10-piece scene craft toolkit
    assert set(TROPE_WRITING_CRAFT.keys()) == {t['id'] for t in TROPES}
    assert all(4 <= len(v) <= 45 for v in TROPE_WRITING_CRAFT.values())
    assert len(SCENE_CRAFT_TOOLKIT) == 10

    # 2. Urban high-martial + system + talent awakening routes to P3 + urban_modern (NEVER P2 / xuanhuan_fantasy)
    cp_ug = {
        'channel': 'male',
        'main_type': 'AT_DUSHI',
        'sub_types': ['AT_GAOWU', 'AT_XITONG'],
        'tropes': ['TR_XITONG', 'TR_TIANFU'],
        'label': '都市+高武+系统+系统流+天赋觉醒',
    }
    gids_ug = resolve_precise_genre_ids({'combo_profile': cp_ug}, cp_ug)
    para_ug = resolve_narrative_paradigm(genre_ids=gids_ug, combo_profile=cp_ug)
    dict_ug = get_genre_diction_profile(gids_ug, combo_profile=cp_ug)
    assert para_ug['id'] == 'P3', f'Expected P3 for urban high-martial, got {para_ug}'
    assert dict_ug['id'] == 'urban_modern', f'Expected urban_modern diction, got {dict_ug}'

    # 3. 4B receives optional 10-piece narrative craft reference (no forced one-craft-per-scene rule); 5A NEVER receives it
    b4b_ug = assemble_combo_design_block('step4', substep='4b', combo_profile=cp_ug, genre_ids=gids_ug, paradigm_id=para_ug['id'])
    assert '可选叙事拍法参考' in b4b_ug and '纯对白话赶话' in b4b_ug and '短句快拍动作流' in b4b_ug
    assert '绝不全章同一种写法' not in b4b_ug
    proj_ref = {'card': {'title': '钢骨武馆', 'combo_profile': cp_ug, 'genre_ids': gids_ug, 'author_idea': '都市高武系统觉醒'}}
    full_4b = compile_sub4b_briefing({
        'project_card_reference': proj_ref,
        'chapter_index': 3,
        'current_detailed_chapter': {
            'chapter_index': 3,
            'title': '武考测力',
            'chosen_craft': '先冷幽默错位铺垫，压轴三秒暴力破表',
            'event_progression': '陆沉赶赴武考馆，先在走廊与教官快嘴周旋，随后一拳轰穿测力靶，末了在更衣室发现血脉裂纹。',
        },
        'substep_4a_director': {'pov': 'char_lu', 'characters': ['char_lu', 'char_coach'], 'narrative_person': 'third_limited'},
    })
    assert '可选叙事拍法参考' in full_4b and '先冷幽默错位铺垫' in full_4b

    # 4. Single chapter with 4 scenes switching 4 distinct scene_craft modes + chosen_craft + skip_fast
    merged_ch = merge_chapter_card_substeps(
        {'pov': 'char_lu', 'characters': ['char_lu', 'char_coach'], 'narrative_person': 'third_limited',
         'chosen_craft': '先冷幽默错位铺垫，压轴三秒暴力破表'},
        {
            'title': '武考测力',
            'skip_fast': ['地铁换乘与大厅排队签到一句话滑过'],
            'chapter_script': [
                {'scene_no': 1, 'scene_header': '清晨·城南武考馆门口', 'scene_craft': '速切带过+全景定场（三句立住武馆压迫感，直接撞入点名）',
                 'camera_direction': '远景扫馆门→中景推走廊', 'action_and_natural_turn': '陆沉卡点踏入武考大厅，跳过签到直接领号。'},
                {'scene_no': 2, 'scene_header': '检录走廊', 'writing_craft': '纯对白话赶话+反差吐槽（剥离废动作，用互呛推高火药味）',
                 'camera_direction': '中景双人贴面交锋', 'action_and_natural_turn': '教官借体测单刁难，陆沉三句冷吐槽反将一军。'},
                {'scene_no': 3, 'scene_header': '三号测力台', 'scene_craft': '短句快拍动作流+众生反应放大（出拳三拍落表，借裁判与人群震动显威）',
                 'camera_direction': '中景起势→特写拳锋→拉远收全场', 'action_and_natural_turn': '陆沉一拳轰碎测力靶，面板红字飙破二级上限。'},
                {'scene_no': 4, 'scene_header': '更衣室隔间', 'scene_craft': '微观物证悬停+贴身余震心理流（慢下来停在指节裂纹与系统警报）',
                 'camera_direction': '近景定格指节血纹', 'action_and_natural_turn': '陆沉盯着褪去的淡金血纹，系统弹出夜间异常扫描提示。'},
            ],
        },
    )
    assert merged_ch['chapter_script'][1]['scene_craft'].startswith('纯对白话赶话')
    assert merged_ch.get('chosen_craft') == '先冷幽默错位铺垫，压轴三秒暴力破表'
    assert merged_ch.get('skip_fast') == ['地铁换乘与大厅排队签到一句话滑过']

    s5 = compile_writer_briefing({'items': [
        {'source': 'project_card_reference', 'text': json.dumps(proj_ref, ensure_ascii=False)},
        {'source': 'scene:3', 'text': json.dumps(merged_ch, ensure_ascii=False)},
        {'source': 'card:char_lu', 'text': json.dumps({'id': 'char_lu', 'name': '陆沉', 'role': '主角', 'want': '拿武考甲等名额'}, ensure_ascii=False)},
        {'source': 'card:char_coach', 'text': json.dumps({'id': 'char_coach', 'name': '周教官', 'role': '考官', 'want': '保关系户名额'}, ensure_ascii=False)},
        {'source': 'previous:2', 'text': '陆沉合上旧手机，抬头望见城南武考馆亮起的蓝白灯牌。'},
    ]})
    assert '可选叙事拍法参考' not in s5 and '按场自由选法工具箱' not in s5, 'Step 5A must NEVER be dumped with the 10-piece 4B menu'
    assert '先冷幽默错位铺垫，压轴三秒暴力破表' in s5, 'chosen_craft must NOT be dropped in has_script mode'
    assert '地铁换乘与大厅排队签到一句话滑过' in s5
    assert '速切带过+全景定场' in s5 and '纯对白话赶话+反差吐槽' in s5 and '短句快拍动作流+众生反应放大' in s5 and '微观物证悬停+贴身余震心理流' in s5
    assert '流派默认刀法' not in s5 and '【本书题材制法·都市高武 / 异能 / 系统 / 天赋觉醒】' in s5
    assert '说书' not in s5 and '仙侠' not in s5
    assert len(s5) <= 2400, f'Step 5A bloated: {len(s5)} chars'

    # 5. scene_messages suppresses conflicting legacy 17-step writing_genre_guidance when combo_profile is active
    sample_draft = Draft(
        id='d1', scene_id='sc1', version=1, text='陆沉一拳轰穿测力靶，全场安静半秒。',
        status='complete', run_id='r1', created_at='2026-01-01T00:00:00Z',
    )
    packet_with_combo = {
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps(proj_ref, ensure_ascii=False)},
            {'source': 'scene:3', 'text': json.dumps(merged_ch, ensure_ascii=False)},
        ],
    }
    msgs_combo, _ = draft_messages(
        packet_with_combo, 'revise', sample_draft, {'recommendation': 'revise', 'notes': '微调'}, None, '', (),
        genre_ids=['GENRE_DUSHI'],
    )
    sys_combo = str(msgs_combo[0].get('content') or '')
    assert '酒局' not in sys_combo and '利益博弈' not in sys_combo

    packet_legacy = {
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {'title': '旧都市书', 'genre_ids': ['GENRE_DUSHI']}}, ensure_ascii=False)},
            {'source': 'scene:1', 'text': json.dumps({'title': '开局', 'pov': 'char_a'}, ensure_ascii=False)},
        ],
    }
    msgs_legacy, _ = draft_messages(
        packet_legacy, 'revise', sample_draft, {'recommendation': 'revise', 'notes': '微调'}, None, '', (),
        genre_ids=['GENRE_DUSHI'],
    )
    sys_legacy = str(msgs_legacy[0].get('content') or '')
    assert '都市' in sys_legacy and len(sys_legacy) > len(sys_combo)


def test_dynamic_pov_planner_per_scene_modes_and_drift_guard() -> None:
    """Verify Step 0->4A narrative_person handoff fix, zero-token POV auto-planner,
    per-scene scene_pov/scene_pov_mode rendering in 5A, and 6A drift/omniscient awareness."""
    from nw.blind_reader_critic import run_blind_reader_regression_checks
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.director_lens import (
        build_person_step5_label,
        check_same_paragraph_person_drift,
        infer_chapter_pov_plan,
    )
    from nw.substep_pipeline import compile_sub4a_briefing, merge_chapter_card_substeps

    # 1. Step 0 `narrative_person` (NOT just legacy `narrative_pov`) is read by 4A AND drives auto-plan!
    b4a_first = compile_sub4a_briefing({
        'project_card_reference': {'card': {
            'title': '雨夜档案', 'narrative_person': 'first',
            'combo_profile': {'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': [], 'tropes': ['TR_TANAN']},
        }},
        'chapter_index': 2,
        'current_detailed_chapter': {'title': '反锁的证物室', 'event_progression': '我推开门看到桌上放着一封陌生信件。'},
    })
    assert '本书已选叙述人称与视角：first' in b4a_first
    assert '全书第一人称「我」限知锁死' in b4a_first

    # 2. Auto-planner distinguishes grand ensemble/crowd (third_omniscient) vs mystery/stealth (third_limited) + offscreen cut
    plan_crowd = infer_chapter_pov_plan(
        {'title': '宗门大比', 'stage_engine': 'SE_ANTAGONIST_DUEL', 'event_progression': '百人演武场宗门大比，各方势力齐聚。', 'offscreen_clock_tick': '长老在暗中改签名单'},
        combo_profile={'channel': 'male', 'main_type': 'AT_XUANHUAN', 'sub_types': [], 'tropes': ['TR_SHENGJI']},
        paradigm_id='P2',
    )
    assert plan_crowd['recommended_person'] == 'third_omniscient'
    assert 'secondary_pov_cut' in plan_crowd['scene_switching_hint']

    plan_myst = infer_chapter_pov_plan(
        {'title': '密室勘验', 'stage_engine': 'SE_MYSTERY_CASE', 'event_progression': '沈清晏潜入账房查案搜证。'},
        combo_profile={'channel': 'female', 'main_type': 'AT_XUANYI', 'sub_types': [], 'tropes': ['TR_TANAN']},
        paradigm_id='P5',
    )
    assert plan_myst['recommended_person'] == 'third_limited'

    # 3. Differentiated Step 5A person execution guides for all 4 persons
    assert '第一人称「我」' in build_person_step5_label('first', '我') and '悬念' in build_person_step5_label('first', '我')
    assert '第二人称「你」' in build_person_step5_label('second', '你')
    assert '第三人称全知' in build_person_step5_label('third_omniscient', '陈墨')
    assert '第三人称限知' in build_person_step5_label('third_limited', '沈清晏')

    # 4. Per-scene `scene_pov` + `scene_pov_mode` (third_omniscient -> third_limited -> secondary_pov_cut -> first_insert)
    merged = merge_chapter_card_substeps(
        {
            'pov': 'char_shen', 'characters': ['char_shen', 'char_zhou', 'char_pei'],
            'narrative_person': 'third_omniscient',
            'secondary_pov_beats': [{'pov': 'char_pei', 'beat': '场3章尾独立短场切裴砚查账'}],
            'person_mix_beats': [{'mode': 'first_insert', 'beat': '场4强情绪独白节点'}],
        },
        {
            'title': '风起东厅',
            'chapter_script': [
                {'scene_no': 1, 'scene_header': '定远伯府正厅', 'scene_pov': '沈清晏', 'pov_mode': '全知',
                 'action_and_natural_turn': '正厅群像议事，沈清晏与周氏当众交锋，各怀算盘。'},
                {'scene_no': 2, 'scene_header': '旧库暗室', 'scene_pov': '沈清晏', 'scene_pov_mode': 'third_limited',
                 'action_and_natural_turn': '沈清晏独自查验旧库暗锁，发现少了一页盐账。'},
                {'scene_no': 3, 'scene_header': '西廊暗影', 'scene_pov': '裴砚', 'scene_pov_mode': 'secondary_pov_cut',
                 'action_and_natural_turn': '裴砚隔窗听见关键日期，改签搜查令。'},
                {'scene_no': 4, 'scene_header': '偏院孤灯（强情绪节点）', 'scene_pov': '沈清晏', 'scene_pov_mode': 'first_insert',
                 'action_and_natural_turn': '回到偏院后回想前世惨祸的独白爆发。'},
            ],
        },
    )
    assert merged['chapter_script'][0]['scene_pov_mode'] == 'third_omniscient'
    assert merged['chapter_script'][2]['scene_pov_mode'] == 'secondary_pov_cut'
    assert merged['chapter_script'][3]['scene_pov_mode'] == 'first_insert'

    s5 = compile_writer_briefing({'items': [
        {'source': 'scene:1', 'text': json.dumps(merged, ensure_ascii=False)},
        {'source': 'card:char_shen', 'text': json.dumps({'id': 'char_shen', 'name': '沈清晏', 'role': '主角'}, ensure_ascii=False)},
    ]})
    # Scene 1 shares the chapter's default POV/mode (`third_omniscient` + 沈清晏), so Step 5A suppresses
    # repetitive POV banners on Scene 1 and ONLY annotates actual switches (Scenes 2, 3, 4)!
    assert '不逐人播报心理' in s5 and '可自然写出在场核心对手' not in s5
    scene1_block = s5.split('#### 场 1', 1)[1].split('#### 场 2', 1)[0]
    assert '本场视角切换' not in scene1_block and '本场人称与视角' not in scene1_block
    assert '本场视角切换：第三人称限知视角' in s5
    assert '独立副视角短切【裴砚】' in s5 and '前 3 句定清' in s5
    assert '显式人称混用·独立第一人称「我」强情绪节点' in s5

    # 5. Step 6A deterministic drift guard catches unmarked same-paragraph drift, allows clean *** separated mix & omniscient
    bad_same_para = '沈清晏心里一沉，她看着桌上的假账，我转身推开门冲进雨里，心里冷笑一声。'
    assert any(x['code'] == 'BLIND_SAME_PARAGRAPH_PERSON_DRIFT' for x in check_same_paragraph_person_drift(bad_same_para, pov_name='沈清晏'))

    good_separated_mix = (
        '沈清晏走进正厅，把旧账拍在案上，周氏脸色顿时沉了下去。\n\n'
        '***\n\n'
        '我关上偏院的门，背靠着潮冷的木板，耳边全是前世抄家那夜的哭喊声。'
    )
    assert check_same_paragraph_person_drift(good_separated_mix, narrative_person='third_omniscient', pov_name='沈清晏') == []
    res_omni = run_blind_reader_regression_checks(
        good_separated_mix, narrative_person='third_omniscient', scene_pov_modes=('third_omniscient', 'first_insert'), pov_name='沈清晏',
    )
    assert not any(i['code'] == 'BLIND_SAME_PARAGRAPH_PERSON_DRIFT' for i in res_omni['issues'])


def test_pov_handoff_7_defects_fixed_with_real_store_and_gate(tmp_path: Path) -> None:
    """Lock all 7 upstream/downstream POV handoff fixes with real Store.save_card & pre_review_gate."""
    from nw.cards import save_card
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.first_principles_compiler import CANONICAL_BLIND_AND_RING_REVIEW_CODES, compile_step4c_script_list
    from nw.pre_review_gate import run_pre_review_gate
    from nw.store import Store
    from nw.substep_pipeline import compile_sub4a_briefing, format_director_for_sub4b

    # Fix #2: BLIND_SAME_PARAGRAPH_PERSON_DRIFT is registered in CANONICAL_BLIND_AND_RING_REVIEW_CODES
    assert 'BLIND_SAME_PARAGRAPH_PERSON_DRIFT' in CANONICAL_BLIND_AND_RING_REVIEW_CODES

    # Fix #3: format_director_for_sub4b renders secondary_pov_beats (except in first-person) & person_mix_beats
    d_third = {
        'pov': 'char_shen', 'narrative_person': 'third_omniscient',
        'secondary_pov_beats': [{'pov': 'char_pei', 'beat': '章尾切裴砚'}],
        'person_mix_beats': [{'mode': 'first_insert', 'beat': '强情绪独白'}],
    }
    pref_third = format_director_for_sub4b(d_third)
    assert 'char_pei' in pref_third and 'first_insert' in pref_third
    pref_first = format_director_for_sub4b({**d_third, 'narrative_person': 'first'})
    assert 'char_pei' not in pref_first

    # Fix #4: compile_sub4a_briefing fallback branch (no event_progression) still runs infer_chapter_pov_plan
    fb_4a = compile_sub4a_briefing({
        'project_card_reference': {'card': {'title': '老书测试', 'narrative_person': 'first'}},
        'chapter_index': 1,
        'current_detailed_chapter': {},
    })
    assert '本书已选叙述人称与视角：first' in fb_4a and '全书第一人称「我」限知锁死' in fb_4a

    # Fix #6: First-person lock in Step 5A blocks unauthorized third_omniscient / secondary_pov_cut scene overrides
    s5_first_guard = compile_writer_briefing({'items': [
        {'source': 'scene:1', 'text': json.dumps({
            'title': '雨夜档案', 'pov': 'char_me', 'narrative_person': 'first',
            'chapter_script': [
                {'scene_no': 1, 'scene_pov': '反派', 'scene_pov_mode': 'secondary_pov_cut', 'action_and_natural_turn': '推门见信。'},
                {'scene_no': 2, 'scene_pov': '全局', 'scene_pov_mode': 'third_omniscient', 'action_and_natural_turn': '盘点线索。'},
            ],
        }, ensure_ascii=False)},
        {'source': 'card:char_me', 'text': json.dumps({'id': 'char_me', 'name': '林默', 'role': '主角'}, ensure_ascii=False)},
    ]})
    assert '独立副视角短切' not in s5_first_guard and '第三人称全知' not in s5_first_guard

    # Fix #7: Step 4C script list respects per-scene `scene_pov_mode`
    proj_4c = compile_step4c_script_list(
        [{'scene_no': 1, 'scene_pov_mode': 'third_omniscient', 'scene_header': '大堂', 'action_and_drama_flow': '授权核心爱人表里反差交锋。'}],
        narrative_person='third_limited',
    )
    assert any('L2' in x for x in (proj_4c[0].get('camera_sequence') or ()))

    # Fix #1 & #5: Real Store + save_card() persists secondary_pov_beats & person_mix_beats WITHOUT ValueError,
    # and run_pre_review_gate elevates BLIND_SAME_PARAGRAPH_PERSON_DRIFT + matches authorized secondary POV by name!
    store = Store(tmp_path / 'pov_handoff_store', create=True, test_mode=True)
    store.init_project('青账测试')
    try:
        ch_row = store.add_chapter(1, '四万两盐账')
        r_shen = save_card(store, {'card_id': 'char_shen', 'kind': 'character', 'origin': 'author', 'body': {'visibility': 'public', 'name': '沈清晏', 'role': '主角', 'want': '保兄长'}}, None)
        r_pei = save_card(store, {'card_id': 'char_pei', 'kind': 'character', 'origin': 'author', 'body': {'visibility': 'public', 'name': '裴砚', 'role': '大理寺少卿', 'want': '查清盐案', 'personal_secret': '密旨暗查使'}}, None)
        ch_body = {
            'visibility': 'public', 'title': '四万两盐账', 'goal': '破假账', 'consequence': '保住原页',
            'pov': 'char_shen', 'narrative_person': 'third_omniscient',
            'secondary_pov_beats': [{'pov': '裴砚', 'beat': '章尾切裴砚改签密令'}],
            'person_mix_beats': [{'mode': 'first_insert', 'beat': '独立强情绪独白'}],
            'chapter_script': [
                {'scene_no': 1, 'scene_pov': '沈清晏', 'scene_pov_mode': 'third_omniscient', 'action_and_natural_turn': '账房摊牌。'},
                {'scene_no': 2, 'scene_pov': '裴砚', 'scene_pov_mode': 'secondary_pov_cut', 'action_and_natural_turn': '廊外改签。'},
            ],
        }
        sc_row = store.add_scene(ch_row.id, 1, json.dumps(ch_body, ensure_ascii=False))
        r_ch = save_card(store, {'card_id': 'chapter_1', 'kind': 'chapter', 'origin': 'author', 'body': ch_body}, None)
        r_sc = save_card(store, {'card_id': 'scene_1_1', 'kind': 'scene', 'origin': 'author', 'body': {
            'visibility': 'public', 'title': '账房对质', 'goal': '破假账', 'pov': 'char_shen', 'narrative_person': 'third_omniscient',
            'secondary_pov_beats': ch_body['secondary_pov_beats'], 'person_mix_beats': ch_body['person_mix_beats'],
            'chapter_script': ch_body['chapter_script'],
        }}, None)
        assert r_ch.version == 1 and r_sc.version == 1

        # Verify real pre_review_gate catches unmarked same-paragraph person drift AND elevates it!
        drift_draft = (
            '沈清晏走进账房，她心里一沉，盯着桌上那张假领银条，我猛地推开木门冲进大雨里，心里冷笑一声，'
            '随后把门房簿子往案上一拍，周氏顿时说不出话来。' * 4
        )
        gate_bad = run_pre_review_gate(store, sc_row.id, drift_draft)
        assert any(i.get('code') == 'BLIND_SAME_PARAGRAPH_PERSON_DRIFT' for i in gate_bad.get('issues', ()))
    finally:
        store.connection.close()


def test_step5a_restores_novel_flesh_and_longform_breathing_without_rule_bloat() -> None:
    """Verify Step 5A restores lived character routine, shared history, world visuals/state,
    volume stage, and ~760-char previous prose continuity while staying slim and non-dogmatic."""
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, CHANNEL2_VALVE_WRITER_PROMPT

    prev_tail = ('秋雨沿着青瓦檐角滴进石槽，院子里飘着新焙粗茶的焦香味。' * 12) + '\n\n' + ('老掌柜把旧算盘推回柜台里侧，低声道明早卯时还要去码头验船。' * 12)
    s5 = compile_writer_briefing({'items': [
        {'source': 'project_card_reference', 'text': json.dumps({'card': {
            'title': '江雾旧账',
            'combo_profile': {'channel': 'male', 'main_type': 'AT_GUDAI', 'sub_types': ['AT_XUANYI'], 'tropes': ['TR_TANAN']},
        }}, ensure_ascii=False)},
        {'source': 'story-spine', 'text': json.dumps({
            'volume_title': '第一卷·雨落瓜洲',
            'volume_stage': '主角初抵瓜洲税关安顿，在日常验货与旧账核对中摸清地方官商盘根错节的格局。',
        }, ensure_ascii=False)},
        {'source': 'scene:2', 'text': json.dumps({
            'title': '旧栈早茶', 'pov': 'char_lu', 'narrative_person': 'third_limited',
            'chapter_script': [{
                'scene_no': 1, 'scene_header': '清晨·瓜洲渡口老茶栈',
                'action_and_natural_turn': '陆知行在渡口茶栈吃早茶，听老船工闲聊前年盐船翻沉的旧话，偶遇前来结清船税的沈听澜，两人借一碗咸豆花试探彼此口风。',
            }],
        }, ensure_ascii=False)},
        {'source': 'card:char_lu', 'text': json.dumps({
            'id': 'char_lu', 'name': '陆知行', 'role': '主角',
            'daily_life_and_routine': '每日晨起必走半里江堤，爱在码头的老茶棚喝粗茶听船工闲话',
            'identity_and_appearance': '青衫洗得发白却熨贴齐整，袖口总别着半截竹尺',
            'want': '查清瓜洲官盐旧账与兄长失踪去向',
            'speech_and_habits': '言语平和有礼，惯从家常细账里听破绽',
            'ooc_redline': '不拿情绪发泄代替实证',
            'asymmetric_relations': [{
                'target_id': 'char_shen', 'target_name': '沈听澜',
                'surface_attitude': '客气疏离',
                'shared_history': '三年前兄长陆知远曾雇沈家盐船跑过两趟急运，留有半张押货单',
                'knows_about_target': '知道沈家船帮在瓜洲根基极深',
            }],
        }, ensure_ascii=False)},
        {'source': 'card:char_shen', 'text': json.dumps({
            'id': 'char_shen', 'name': '沈听澜', 'role': '船帮当家',
            'identity_and_appearance': '靛蓝窄袖短袄，说话干脆利落',
            'daily_life_and_routine': '天不亮就在码头盯卸货核水单',
            'initial_distance_to_protagonist': '初见戒备，拿不准京官底细',
            'speech_and_habits': '拿实数说话，不绕弯子',
        }, ensure_ascii=False)},
        {'source': 'card:world_guazhou', 'text': json.dumps({
            'title': '瓜洲渡口与税关',
            'scene_visuals': '秋晨江雾低垂，码头青石板常年泛着咸湿盐霜，茶棚炭炉混着江鱼腥气',
            'current_state': '九月新盐刚抵岸，税关连日盘查过往民船，船帮怨声四起',
            'rule': '官盐入库须由司秤官与税关书吏双印画押',
        }, ensure_ascii=False)},
        {'source': 'previous:1', 'text': prev_tail},
    ]})
    assert '本卷当前局面（第一卷·雨落瓜洲）' in s5
    assert '日常营生：每日晨起必走半里江堤' in s5
    assert '青衫洗得发白' in s5
    assert '旧交往事：' in s5 or '旧交往事:' in s5
    assert '风貌气息：秋晨江雾低垂' in s5
    assert '近期变化：九月新盐刚抵岸' in s5
    tail_part = s5.split('【紧邻前文尾段（从前文落点续写）】\n', 1)[1]
    assert len(tail_part) >= 550, f'Previous prose tail still over-truncated: {len(tail_part)}'
    assert len(s5) <= 2900, f'Step 5A bloated: {len(s5)}'
    assert '生活烟火气' in ANTI_AI_REVIEW_GUIDE and '没少就砍或并' not in ANTI_AI_REVIEW_GUIDE
    assert '活人温度' in CHANNEL2_VALVE_WRITER_PROMPT








