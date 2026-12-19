"""Regression & end-to-end real-message tests for progressive novel plotting refinement.

Covers:
  - Single-source author intent & genre/trope purity (no unchosen system/clan/ancient leaks)
  - Whole-book complete plot architecture (1A/1B) without double Xingyue walls
  - Public-vs-secret world separation + lean character cards + empty-allowed relations (2A/2B/2C)
  - Complete full-volume plot arcs + chapter slots (3A) -> pure causal chapter outlines (3B/3C)
  - Step 3C rolling batch fix (no UnboundLocalError) & max_tokens frozen-manifest consistency
  - Step 4A/4B restored character/world/prior-chapter context + spoiler/future-payoff isolation
  - Step 4 saved 细纲 clean of injected `camera_sequence` (`镜头1`) + Step 5 rendering of `scene_beats`
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from nw.cast_specs import compile_cast_spec
from nw.config import Config
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import compile_plan_briefing
from nw.fact_ledger import collect_active_secret_locks, format_world_cursor_prose
from nw.llm.base import GenResult
from nw.narrative_paradigms import resolve_narrative_paradigm
from nw.novel_calls import JobCalls
from nw.novel_store import JobRequest, Journal, start_job
from nw.outline_refinement import (
    detect_outline_detail_bleed,
    filter_promises_for_chapter,
    render_project_intent_block,
    split_world_public_and_secrets,
)
from nw.project_card import save_project_card
from nw.store import Store
from nw.story_state import adopt_story
from nw.studio.combo_playbooks import compile_product_dna
from nw.studio.production_inputs import freeze_wizard
from nw.substep_pipeline import (
    check_book_outline_substance,
    compile_sub3b_briefing,
    compile_sub4a_briefing,
    compile_sub4b_briefing,
    lookup_chapter_world_condition,
    normalize_chapter_card,
    normalize_volume_outline,
)
from nw.task_models import Budget
from nw.workflow_v2 import (
    run_book_outline,
    run_chapter_card,
    run_story_cards,
    run_volume_outline,
)


def test_genre_purity_stops_unchosen_system_clan_and_ancient_contamination():
    # 1) cast_specs bugfix: CAST_LONE_BREAKER must NOT become 宗族破局 without clan/group tropes
    cs = compile_cast_spec(['GENRE_DUSHI'], base_id='CAST_LONE_BREAKER')
    assert '宗族破局' not in cs['base_name']
    cs_clan = compile_cast_spec(['GENRE_XUANHUAN'], base_id='CAST_LONE_BREAKER', character_mechanism_ids=['TR_JIAZU'])
    assert '宗族破局' in cs_clan['base_name']

    # 2) narrative_paradigms: modern urban+gaowu WITHOUT system trope must not inject 系统杠杆流 / 丹药 / 银钱
    combo_modern_fanren = {
        'channel': 'male',
        'main_type': 'AT_DUSHI',
        'sub_types': ['AT_GAOWU'],
        'tropes': ['TR_FANREN', 'TR_SHENGJI'],
        'label': '都市高武·凡人升级',
    }
    p_fanren = resolve_narrative_paradigm(
        combo_profile=combo_modern_fanren,
        genre_ids=['GENRE_DUSHI', 'GENRE_GAOWU'],
        brief_text='高三学生陈渡在旧港修船铺打零工，准备镇海武协考核。',
    )
    assert '系统杠杆' not in p_fanren['name']
    assert '丹药' not in ' '.join(p_fanren['ledger_slots'])
    assert '银钱' not in ' '.join(p_fanren['ledger_slots'])

    combo_urban_nosys = {
        'channel': 'male',
        'main_type': 'AT_DUSHI',
        'sub_types': ['AT_GAOWU'],
        'tropes': ['TR_SHENGJI'],
        'label': '都市高武·升级',
    }
    p_urban = resolve_narrative_paradigm(
        combo_profile=combo_urban_nosys,
        genre_ids=['GENRE_DUSHI', 'GENRE_GAOWU'],
        brief_text='都市高武普通学生靠苦练突破武道。',
    )
    assert '系统杠杆' not in p_urban['name']
    assert '系统/神医' not in p_urban['step1_slot']

    # 3) combo_playbooks: modern fanren must not leak 借入派 / 银钱 / 丹药
    dna, _ = compile_product_dna(combo_modern_fanren, target_words=1_000_000)
    assert '借入派' not in dna['core_payoff_formula']
    assert '丹药' not in ' '.join(dna['ledger_slots'])
    assert '银钱' not in ' '.join(dna['ledger_slots'])


def test_secret_isolation_promise_filtering_and_custom_world_cursor():
    # Custom cursor keys must not render empty
    prose = format_world_cursor_prose({'chapter_index': 1, 'countdown': '两周复测0.8', 'clue': '退役艇同频异响'})
    assert '两周复测0.8' in prose
    assert '退役艇同频异响' in prose

    # Secret locks must NOT echo raw Ch15 secret truth verbatim in prompt_block
    locks = collect_active_secret_locks(
        [{'secret_unlock_ledger': [{'secret': '冷库私药源自退役巡海艇军用淬体残液', 'unlock_chapter': 15, 'forbidden_terms': ['淬体残液']}]}],
        chapter_index=1,
    )
    assert '淬体残液' not in locks['prompt_block']
    assert '冷库私药源自退役巡海艇' not in locks['prompt_block']
    assert '淬体残液' in locks['forbidden_terms']

    # Future promises must strip `payoff` before `due` chapter
    promises = [
        {'id': 'p1', 'title': '铜阀暗纹', 'setup': '陈渡察觉压舱阀异响', 'payoff': '第15章揭晓为军用淬体残液容器', 'due': '第15章'},
        {'id': 'p2', 'title': '复测名额', 'setup': '林晚争回观察位', 'payoff': '本章签下确认单', 'due': '第2章'},
    ]
    ch2_promises = filter_promises_for_chapter(promises, 2)
    p1_view = next(p for p in ch2_promises if p['id'] == 'p1')
    p2_view = next(p for p in ch2_promises if p['id'] == 'p2')
    assert 'payoff' not in p1_view
    assert '军用淬体残液' not in json.dumps(p1_view, ensure_ascii=False)
    assert p2_view['payoff'] == '本章签下确认单'

    # World lookup must block secret fields and author_only cards
    wcards = [
        {'id': 'w1', 'title': '旧港冷库', 'rule': '无货单不得强开封条', 'secrets': [{'truth': '军用淬体残液'}]},
        {'id': 'w_sec', 'title': '幕后阴谋', 'visibility': 'author_only', 'rule': '上游批文黑幕'},
    ]
    assert '不可在单章查询' in lookup_chapter_world_condition({'world_cards': wcards}, {'kb_query': '查私药', 'world_card': 'w1', 'field': 'secrets'})
    assert '未能确定' in lookup_chapter_world_condition({'world_cards': wcards}, {'kb_query': '查阴谋', 'world_card': 'w_sec', 'field': 'rule'})


def test_step4_normalization_removes_camera_choreography_and_step5_renders_beats():
    raw_card = {
        'title': '两周之限',
        'pov': 'char_1',
        'chapter_script': [
            {
                'scene_header': '晚间·修船铺',
                'pacing_weight': '详写重心约40%',
                'compressed_skip': '放学路程与常规拆洗直接略过',
                'scene_beats': [
                    '拍1（异常打破平静）：冷库方反常上门高价借棚',
                    '拍2（利益推拉与暗中辨声）：老周婉拒，陈渡确认物件同频',
                    '拍3（克制退场）：冷库方体面离场，陈渡按兵不动',
                ],
                'key_turn_focus': '陈渡在旁确认韩松随身物件与前夜冷库货箱同源',
                'causal_order_note': '只呈现听声同频事实，不提前揭露私药成分',
                'event_closure_and_aftermath': '韩松离场转向他处，陈渡警觉升级',
            }
        ],
    }
    norm = normalize_chapter_card(raw_card)
    sc0 = norm['chapter_script'][0]
    assert 'camera_sequence' not in sc0
    assert 'passage_25_ops' not in sc0
    assert 'step4c_editorial_contract' not in sc0
    assert sc0['pacing_weight'] == '详写重心约40%'
    assert len(sc0['scene_beats']) == 3
    assert '冷库方反常上门' in sc0['action_and_natural_turn']

    # Step 5 briefing renders legacy scene_beats cleanly without 280-char chop or camera/report bloat
    pkg = {
        'items': [
            {'source': 'scene:chapter_2', 'text': json.dumps(norm, ensure_ascii=False)},
            {'source': 'card:character:char_1', 'text': json.dumps({'name': '陈渡', 'role': '高三学生'}, ensure_ascii=False)},
        ]
    }
    writer_brief = compile_writer_briefing(pkg)
    assert '本章完整细纲（单场连续推进' in writer_brief
    assert '#### 场 1' not in writer_brief
    assert '段前一句略过：放学路程与常规拆洗直接略过' in writer_brief
    assert '依次推进步骤' in writer_brief
    assert '本场详略定位' not in writer_brief
    assert '镜头1[' not in writer_brief


def test_concrete_4b_single_segment_and_multi_segment_pov_compile_untruncated_into_step5():
    """Verify 1-segment continuous chapter AND multi-segment *** secondary-POV chapter pass validation & compile into Step 5 with ZERO truncation."""
    from nw.substep_pipeline import validate_chapter_script_valve

    single_seg_card = {
        'title': '修船铺夜谈',
        'pov': 'char_1',
        'narrative_person': 'third_limited',
        'forbidden_spoiler_terms': ['军用淬体残液'],
        'opening_static_state': '晚上九点，陈渡在旧港修船铺后院擦洗退役巡海艇铜压舱阀，气血0.72；老周在前屋对修船账本；韩松拎着铁皮箱从码头方向快步走来，不知陈渡能听见金属回响。',
        'skip_fast': ['放学坐公交回码头与吃晚饭的过程一句略过'],
        'chapter_script': [
            {
                'where_and_when': '晚上九点·旧港修船铺前屋与后院（单一连续地点，第三人称有限视角·陈渡）',
                'skip_before': '傍晚放学回铺和常规拆洗螺丝直接一句略过',
                'steps': [
                    {
                        'who_and_where': '韩松、老周、陈渡｜修船铺前屋门廊',
                        'action_and_response': '韩松提出出三倍租金借修船铺后棚堆放三天冷链周转箱，老周掂量拆迁验收在即不愿担风险，嘴上客气推托后棚漏雨且要留着放客户船件。',
                        'static_change': '老周拒绝意向明朗，但韩松未立刻起身，而是把随身铁皮箱搁在门槛边顺势试探老周口风。',
                    },
                    {
                        'who_and_where': '陈渡、韩松｜修船铺前屋门槛旁',
                        'action_and_response': '陈渡端工具路过门槛，听见韩松脚边铁皮箱内传出与手里退役巡海艇铜压舱阀完全同频的低沉震响，同时隐约听见箱盖内壁有玻璃管相碰声；陈渡压住异样照常递扳手。',
                        'static_change': '陈渡确认韩松私货与退役艇构件同源，但尚不知箱内具体为何物；韩松完全没察觉陈渡已锁定异响特征。',
                    },
                    {
                        'who_and_where': '老周、韩松｜修船铺前屋账桌前',
                        'action_and_response': '韩松加码愿现付五千押金并承诺周四凌晨前清空，老周翻出拆迁办停电通知单摆在桌面，坚持不接外货，还顺嘴提了句昨夜巡检车在三号冷库外多绕了两圈。',
                        'static_change': '借棚交易彻底告吹；韩松得知冷库外已有巡检盯梢，脸色微沉后立刻收起加价打算，决定改找武馆渠道分散存货。',
                    },
                    {
                        'who_and_where': '韩松、陈渡、老周｜修船铺大门口',
                        'action_and_response': '韩松拎箱体面告辞，临出门扫了眼后院工作台上的旧铜阀却没多问；老周拉下卷闸门半截，叮嘱陈渡这阵子晚班早半小时走别往冷库巷子绕。',
                        'static_change': '韩松离开修船铺转向武馆线；老周对三号冷库的戒心从模糊顾虑转为明确防备，修船铺晚班收工时间提前半小时。',
                    },
                    {
                        'who_and_where': '陈渡｜修船铺后院工作台',
                        'action_and_response': '陈渡趁收摊前把退役艇铜压舱阀的编号与异常同频点抄进作业本背页，并按新摸出的呼吸节律微调气血搬运，确认耳鸣负荷未超限。',
                        'static_change': '陈渡手里多出一份可核对的铜阀编号记录，气血实测稳在0.73，距离两周0.8复测线还差0.07。',
                    },
                    {
                        'who_and_where': '陈渡、沈砚｜修船铺卷闸门外巷口',
                        'action_and_response': '陈渡正要锁后门，便衣模样的沈砚顺着刚关半截的卷闸门探头进来，先问修船铺接不接旧艇拆件，话锋一转直接指着工作台上的铜压舱阀问这批旧件是谁送来修的。',
                        'static_change': '修船铺与退役艇旧阀正式进入沈砚的摸排视线；陈渡不知对方巡检身份，只能当场绷紧神经应对追问（注：绝不提及军用淬体残液）。',
                    },
                ],
                'ending_static_state': '晚上十点十分，韩松已离开并决定改走武馆分销线；老周守在前屋账桌后保持戒备；陈渡站在后院与前屋过道口，手里攥着刚记下铜阀编号的本子，正面迎上便衣沈砚对退役艇旧阀来路的追问。',
            }
        ],
        'chapter_hook': '便衣沈砚盯上工作台上的退役艇铜压舱阀并当场追问来源，陈渡不知对方底细必须立刻作答。',
        'world_cursor_out': {
            'time_cursor': '第2晚十点十分',
            'protagonist_location': '旧港修船铺过道口',
            'summary': '老周拒借棚迫使韩松转向武馆；陈渡记下铜阀编号且气血达0.73；便衣沈砚进铺追问旧阀来源。',
        },
    }
    assert validate_chapter_script_valve(single_seg_card) == []
    norm_single = normalize_chapter_card(single_seg_card)
    assert norm_single['opening_static_state'].startswith('晚上九点')
    assert len(norm_single['chapter_script']) == 1
    assert len(norm_single['chapter_script'][0]['steps']) == 6

    pkg_single = {
        'items': [
            {'source': 'scene:chapter_2', 'text': json.dumps(norm_single, ensure_ascii=False)},
            {'source': 'card:character:char_1', 'text': json.dumps({'name': '陈渡', 'role': '高三学生'}, ensure_ascii=False)},
        ]
    }
    wb_single = compile_writer_briefing(pkg_single)
    assert '开章静态起点' in wb_single
    assert '晚上九点，陈渡在旧港修船铺后院擦洗退役巡海艇铜压舱阀' in wb_single
    assert '### 本章完整细纲（单场连续推进，沿用经过与结果）' in wb_single
    assert '#### 场 1' not in wb_single
    assert '#### 场 2' not in wb_single
    # All 6 steps & static changes must survive completely UNTRUNCATED (proves 280-char chop is dead!)
    assert '1. 【韩松、老周、陈渡｜修船铺前屋门廊】' in wb_single
    assert '6. 【陈渡、沈砚｜修船铺卷闸门外巷口】' in wb_single
    assert '气血实测稳在0.73，距离两周0.8复测线还差0.07' in wb_single
    assert '修船铺与退役艇旧阀正式进入沈砚的摸排视线' in wb_single
    # Ending static state must survive >150 chars (proves 95-char chop is dead!)
    assert '手里攥着刚记下铜阀编号的本子，正面迎上便衣沈砚对退役艇旧阀来路的追问' in wb_single
    # Spoiler scrubbed from fine outline body!
    outline_body = wb_single.split('### 本章完整细纲', 1)[1]
    assert '军用淬体残液' not in outline_body
    # Zero report-box clutter!
    assert '本场详略定位' not in wb_single
    assert '本场拍法提示' not in wb_single

    # Multi-segment with authorized *** secondary-POV aftermath
    multi_seg_card = {
        'title': '风声起',
        'pov': 'char_1',
        'narrative_person': 'third_limited',
        'opening_static_state': '陈渡刚应对完沈砚离开修船铺，返回宿舍。',
        'chapter_script': [
            {
                'where_and_when': '晚上十点半·旧船厂宿舍（主视角·陈渡）',
                'steps': [
                    {
                        'who_and_where': '陈渡｜旧船厂宿舍单间',
                        'action_and_response': '陈渡复盘沈砚问话顺序，确认对方重点不在老周而在退役艇铜阀来路，决定明早先去校武科房复测气血稳住学籍线。',
                        'static_change': '陈渡把铜阀编号纸夹进课本并定下明早复测与避开冷库巷口的行动方案。',
                    }
                ],
                'ending_static_state': '陈渡熄灯休息，明早七点去滨海三中武科房复测。',
            },
            {
                'where_and_when': '*** 副视角·沈砚｜晚上十一点·港务巡检队值班车',
                'scene_pov': 'char_5',
                'scene_pov_mode': 'secondary_pov_cut',
                'steps': [
                    {
                        'who_and_where': '沈砚、队员周明｜巡检队值班车',
                        'action_and_response': '沈砚向副手周明口头核对修船铺铜阀批次号与三号冷库夜车进出时间，拍板暂不打草惊蛇、先查退役艇报废拆解审批单。',
                        'static_change': '巡检队把侦查重点从单纯蹲守冷库外围转向核查退役艇拆解批文与修船铺进货渠道。',
                    }
                ],
                'ending_static_state': '沈砚签发次日调档单，决定先暗查批文流向再决定是否二次接触修船铺。',
            },
        ],
    }
    norm_multi = normalize_chapter_card(multi_seg_card)
    pkg_multi = {
        'items': [
            {'source': 'scene:chapter_3', 'text': json.dumps(norm_multi, ensure_ascii=False)},
            {'source': 'card:character:char_1', 'text': json.dumps({'name': '陈渡', 'role': '高三学生'}, ensure_ascii=False)},
            {'source': 'card:character:char_5', 'text': json.dumps({'name': '沈砚', 'role': '港务巡检队外勤'}, ensure_ascii=False)},
        ]
    }
    wb_multi = compile_writer_briefing(pkg_multi)
    assert '### 本章细纲（共 2 段' in wb_multi
    assert '#### 场 1' in wb_multi
    assert '#### 场 2' in wb_multi
    assert '本场视角切换' in wb_multi
    assert '巡检队把侦查重点从单纯蹲守冷库外围转向核查退役艇拆解批文与修船铺进货渠道' in wb_multi


def test_upstream_entity_facts_and_subplots_reach_3a_to_4b_without_drops():
    """Verify Step 1-2 & 3U fixes: full cast/world fields, static facts, unclosed sub_arcs, adaptive toolbox & 3A/3U/3B plot materials."""
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS
    from nw.substep_pipeline import (
        compile_sub3a_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
        normalize_unit_blueprint,
        volume_story_card_reference,
    )

    # 1) Newly pinned plot/climax/twist/subplot/hook materials are cleanly partitioned across 1B/2C/3A/3U/3B
    specs_1b = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['1B']}
    specs_2c = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['2C']}
    specs_3a = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['3A']}
    specs_3u = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['3U']}
    specs_3b = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['3B']}
    assert {'154_主线支线与任务目标', '112.5_终章设计'} <= specs_1b
    assert {'121.9_配角独立行动线', '121.11_配角之间的互动关系'} <= specs_2c
    assert {'154_主线支线与任务目标', '44.6_大爽点分布', '44.9_高潮余波', '板块45 伏笔与反转'} <= specs_3a
    assert '42.5_余波链' in specs_3u and {'44.1_爽点三压抑', '42.8_失败设计', '123.20_反派设计'}.isdisjoint(specs_3u)
    assert {'122.8_推进单位：章节推进量', '板块48 章节结构#钩子设计', '154_主线支线与任务目标'} <= specs_3b

    # 2) volume_story_card_reference preserves rich character & world fields (previously stripped!)
    full_cards = [
        {
            'kind': 'world', 'card_id': 'w1',
            'body': {
                'title': '旧港修船区', 'rule': '拆迁公告已贴出',
                'locations': '老周修船铺、三号冷库、旧船厂宿舍',
                'scene_visuals': '锈蚀龙门吊与潮湿水泥码头',
                'travel_and_connections': '修船铺沿防波堤步行十分钟可达三号冷库',
                'professions_and_classes': '持证船机技师与码头散工分层鲜明',
                'world_autonomous_events': '拆迁办每周四核查断电名单',
                'secrets': [{'title': '残液来源', 'truth': '退役艇军用淬体残液', 'visible_signs': '铜阀同频异响'}],
            },
        },
        {
            'kind': 'character', 'card_id': 'char_2',
            'body': {
                'name': '老周', 'character_tier': 'core', 'role': '修船铺老板',
                'identity_and_appearance': '五十出头、左手缺半截小指的老技师',
                'life_background': '在国营船厂干了二十年钳工后自开小铺',
                'daily_life_and_routine': '早七点开铺对账，晚十点拉闸核对工具',
                'ongoing_affairs': '核对拆迁补偿评估单并催收两笔陈年修船尾款',
                'physical_state': '右膝风湿天阴作痛',
                'current_mood': '警惕不安、只想平安拿补偿',
                'speech_and_habits': '开口先看单据，不轻信口头许诺',
                'last_known_location': '旧港修船铺前屋',
            },
        },
    ]
    w_ref = [volume_story_card_reference({'id': full_cards[0]['card_id'], **full_cards[0]['body']}, character=False)]
    c_ref = [volume_story_card_reference({'id': full_cards[1]['card_id'], **full_cards[1]['body']}, character=True)]
    assert w_ref[0].get('professions_and_classes') and w_ref[0].get('secrets')
    assert c_ref[0].get('ongoing_affairs') == '核对拆迁补偿评估单并催收两笔陈年修船尾款'
    assert c_ref[0].get('daily_life_and_routine') and c_ref[0].get('speech_and_habits')

    # 3) 3A, 3B, 3C, 4A, 4B all read full world/cast details, static facts & active unclosed subplots with closure gains
    sub_arc = {
        'id': 'sub_linwan',
        'title': '林晚保观察位与补剂名额支线',
        'source_and_cast': '起于主角气血缺口与班主任林晚私下向教导处争名额，涉及陈渡、林晚｜滨海三中教导处与武科房',
        'chapter_span': '第2-8章',
        'concrete_steps': '第2章定两周0.8复测 → 第5章模拟压测遭质疑 → 第8章实测达标保住观察位',
        'closure_static_changes': '主角正式拿到公费补剂申购单且气血破0.8；林晚稳住普通班考核席位；借公费名额直接入场主线武馆试训',
    }
    unit_bp = normalize_unit_blueprint({
        'unit_title': '冷库借棚与复测双压',
        'chapter_range': '第1-5章',
        'climax_and_setpiece': '陈渡在滨海三中武科房当众复测破0.8，同时借退役艇铜阀编号逼退冷库暗探。',
        'opponent_concrete_scheme': '韩松趁拆迁断电前借外棚藏私货，并买通武科房记录员压低边缘生数据；破绽在于铜阀批次号可查。',
        'pressure_setback_and_counter': '初次模拟压测因耳鸣过载失利落后0.04 → 借老周拆迁停电单摸清韩松动线并稳住节律 → 正式复测反超破线。',
        'unit_subplots': [{
            'arc_id_or_title': '林晚保观察位与补剂名额支线',
            'root_from_cast_or_world': '班主任林晚私下跟教导处硬保普通班三个观察位',
            'unexpected_turn': '教导处临时把复测提前三天打乱陈渡备考节奏',
            'closure_gain_and_mainline_key': '陈渡拿到公费补剂申购单且气血破0.8，借此获得武馆试训入场资格。',
        }],
        'info_gap_ledger': {
            'protagonist_and_reader_know': '陈渡已听出韩松铁皮箱与退役艇铜阀同频',
            'opponent_misjudgment': '韩松以为修船铺小工只是普通学生毫无防备',
            'reveal_moment': '第5章旧件核验现场当面报出异常同频批次号',
        },
    }, start_chapter=1, end_chapter=5)
    shared_payload = {
        'volume_index': 2,
        'chapter_index': 3,
        'start_chapter': 3,
        'end_chapter': 7,
        'world_cards': w_ref,
        'character_cards': c_ref,
        'volume_sub_arcs': [sub_arc],
        'volume_outline': {'sub_arcs': [sub_arc]},
        'current_unit_blueprint': unit_bp,
        'volume_summaries': ['第1卷《旧港潮声》：陈渡晋准武者，上游拆船批文黑幕浮出。'],
        'active_promises': [{'id': 'p_cross', 'title': '上游拆船批文印章', 'setup': '卷一末只截到半页残单', 'due': '第2卷'}],
        'accepted_facts': [
            {'kind': 'fact', 'chapter_index': 2, 'text': '老周已拒绝韩松借棚，陈渡手里留有退役艇铜阀编号纸。'},
        ],
        'fact_ledger': [{'chapter_index': 2, 'text': '滨海三中已正式登记陈渡的两周0.8复测观察位。'}],
        'adaptive_craft_toolbox': [
            {'code': 'T1', 'title': '信息差反杀套路', 'use_when': '对手盲区做局', 'pattern': '先让对手基于误判主动加码，再凭早先埋好的实物凭证当场翻面。'},
        ],
        'deconstruct_method_references': [
            {'key': 'DECON_UNIT_1', 'excerpt': '高武单元常用“先吃真亏丢半格筹码 → 借副线拿到关键凭证 → 公开场合翻盘”结构。'},
        ],
        'current_detailed_chapter': {
            'chapter_index': 3, 'title': '早测过线', 'present_cast_ids': ['char_2'],
            'entry_state': '老周在修船铺整理拆迁评估单，陈渡刚记下铜阀编号。',
            'event_chain': [
                {'who_and_where': '老周｜修船铺', 'action': '催收尾款并盘点工具', 'static_change': '老周凑齐一半搬迁押金'},
            ],
            'subplot_progress': '林晚保观察位与补剂名额支线推进至模拟摸底前夜。',
            'chapter_gain_or_shift': '老周稳住铺面资金，陈渡拿到复测排队号。',
        },
        'book_outline': {
            'title': '旧港听潮', 'conflict': '寒门考武与冷库私药线',
            'golden_finger': '听受力回响辨器物与经络暗伤',
            'long_lines': [{'name': '暗线旧案', 'start_state': '冷库私药', 'final_payoff': '清算外海防线主谋'}],
        },
        'step_materials': [
            {'key': f'PIN_{i}', 'use_for': f'用途{i}', 'excerpt': f'第{i}条核心转折要求。'}
            for i in range(1, 20)
        ],
    }

    b3a = compile_sub3a_briefing(shared_payload)
    b3u = compile_sub3u_unit_briefing(shared_payload, {'title': '第二卷', 'goal': '主城武院破壁', 'sub_arcs': [sub_arc]})
    b3b = compile_sub3b_briefing(shared_payload, {'title': '第二卷', 'goal': '主城武院破壁', 'sub_arcs': [sub_arc]})
    b3c = compile_sub3c_rolling_briefing(shared_payload)
    b4a = compile_sub4a_briefing(shared_payload)
    b4b = compile_sub4b_briefing(shared_payload)

    for tag, txt in (('3A', b3a), ('3U', b3u), ('3B', b3b), ('3C', b3c), ('4A', b4a), ('4B', b4b)):
        assert '锈蚀龙门吊与潮湿水泥码头' in txt, f'{tag} dropped world scene_visuals'
        assert '修船铺沿防波堤步行十分钟可达三号冷库' in txt, f'{tag} dropped travel_and_connections'
        assert '核对拆迁补偿评估单并催收两笔陈年修船尾款' in txt, f'{tag} dropped char ongoing_affairs'
        assert '早七点开铺对账，晚十点拉闸核对工具' in txt, f'{tag} dropped char daily_life_and_routine'
        assert '老周已拒绝韩松借棚' in txt, f'{tag} dropped accepted_facts'
        assert '主角正式拿到公费补剂申购单且气血破0.8' in txt, f'{tag} dropped subplot closure_static_changes'
    # Verify 3A/3U/3B/3C receive cross-volume ledgers, adaptive toolbox, 3U blueprint, book long-lines & deconstruct refs!
    assert '上游拆船批文印章' in b3a and '第1卷《旧港潮声》' in b3a and '信息差反杀套路' in b3a
    assert '上游拆船批文印章' in b3u and '信息差反杀套路' not in b3u and 'DECON_UNIT_1' not in b3u
    assert '铜阀同频异响' in b3u and '铜阀同频异响' in b3b  # chapter-safe visible signs reach 3U & 3B!
    assert '军用淬体残液' not in b3u  # author secret isolated from 3U!
    assert '冷库借棚与复测双压' in b3b and '教导处临时把复测提前三天' in b3b and '听受力回响辨器物与经络暗伤' in b3b and 'DECON_UNIT_1' in b3b
    assert '冷库借棚与复测双压' in b3c and 'DECON_UNIT_1' in b3c and '信息差反杀套路' in b3c
    # Verify 19 pinned materials survive without getting clipped at old 16 cap!
    assert 'PIN_19' in b3a
    assert 'PIN_19' in b3b
    # Verify 4B does NOT duplicate accepted_facts twice
    assert b4b.count('老周已拒绝韩松借棚') == 1


def test_book_outline_substance_catches_hollow_later_volumes():
    hollow = {
        'core_selling_point': '普通高三生以听声辨伤在旧港破局立身',
        'reader_promise': '踏实升级、靠手艺走出底层',
        'no_easy_exit': '高考武科线与拆迁双重期限逼近，退无可退',
        'escalation_ladder': '旧港立身 → 主城武院破壁 → 外海防线定局',
        'world_and_cast_needs': '旧港修船铺、武协考核规则；陈渡、老周、林晚、沈砚、韩松',
        'volume_roadmap': [
            {'volume_index': 1, 'title': '旧港潮声', 'core_events_chain': ['触发辨伤', '过预审线', '端掉冷库线'], 'volume_climax': '成准武者赴主城'},
            {'volume_index': 2, 'title': '武院断纹'},  # hollow!
        ],
    }
    issues = check_book_outline_substance(hollow, substep_mode=True)
    assert any('第 2 卷' in i for i in issues)


class _RecordingProvider:
    """Offline mock provider mimicking a real production LLM (non-'fake' name) to capture exact sent messages."""

    name = 'offline_recorder'

    def __init__(self, responses_by_substr: list[tuple[str, dict[str, Any] | str]]):
        self.responses_by_substr = responses_by_substr
        self.calls: list[dict[str, Any]] = []

    def generate(self, messages: list[dict[str, str]], **params: Any) -> GenResult:
        sys_txt = messages[0]['content'] if messages else ''
        usr_txt = messages[1]['content'] if len(messages) > 1 else ''
        self.calls.append({'system': sys_txt, 'user': usr_txt, 'params': dict(params)})
        for marker, payload in self.responses_by_substr:
            if marker in sys_txt:
                return GenResult(
                    text=payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False),
                    finish_reason='complete',
                    usage={'prompt_tokens': 500, 'completion_tokens': 400},
                    request_id=f'req-{len(self.calls)}',
                    raw=None,
                )
        raise AssertionError(f'Unexpected prompt in offline recorder: {sys_txt[:160]}')


def test_end_to_end_progressive_refinement_pipeline_with_step3c_and_ch2(tmp_path: Path):
    from nw.studio.library import LibraryService

    lib_dir = tmp_path / 'library'
    lib_dir.mkdir(parents=True, exist_ok=True)
    library = LibraryService(lib_dir)
    proj_dir = tmp_path / 'proj_jiugang'
    proj_dir.mkdir(parents=True)
    store = Store(proj_dir, create=True, test_mode=False)
    store.init_project('旧港听潮')
    adopt_story(
        store,
        {
            'as_of_story_order': 0,
            'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []},
            'facts': [],
            'card_refs': [],
        },
        {},
    )
    idea_txt = (
        '陈渡是滨海三中高三学生，晚自习后在码头修船铺打零工。他检修报废巡海艇铜压舱阀时发现能听见金属与经络受力回响，'
        '借此摸索省药纠伤的土法淬体。武协考核将近，冷库私药暗流涌动。'
    )
    cons_txt = '第三人称有限视角；不写无脑降智挑衅；无系统面板；配角按各自利益行事。'
    brief = store.add_brief(idea_txt, cons_txt)
    from nw.world_map import (
        DESIGN_STEP, INITIAL_WORLD_PROMPT, INITIAL_WORLD_STEP, MAP_STEP, WORLD_MAP_PROMPT, save_world_map,
        WORLD_ROSTER_PROMPT, WORLD_ROSTER_STEP, WORLD_SYSTEMS_PROMPT, WORLD_SYSTEMS_STEP,
    )

    wizard_raw = {
        'title': '旧港听潮',
        'idea': idea_txt,
        'constraints': cons_txt,
        'design_mode': 'manual',
        'platform_channel': 'qidian',
        'narrative_person': 'third_limited',
        'story_drive_mode': 'plot_driven',
        'ending_tone': 'HE',
        'golden_finger_hint': '能听见金属与经络受力回响，连听过久会引发明显生理负荷。',
        'length_mode': 'tiered',
        'target_words': 1_000_000,
        'combo': {
            'channel': 'male',
            'main_type': 'AT_DUSHI',
            'sub_types': ['AT_GAOWU'],
            'tropes': ['TR_SHENGJI', 'TR_FANREN'],
        },
        'direction_review': False,
    }
    wizard = freeze_wizard(wizard_raw, library=library, six_step=True)
    save_project_card(store, wizard)

    canned = [
        ('子步骤 1A', {
            'title': '旧港听潮',
            'positioning': '都市高武长篇，普通人靠手艺和实战成长',
            'world_concept': '武道与航运共生的沿海社会，从港区生活圈拓展到近海防区',
            'growth_route': '从辨认损伤到自主修炼，最后能独立承担海防作战',
            'ending_concept': '武备回流民间，陈渡留下自修的传承',
            'core_selling_point': '普通高三生凭听声辨伤省药纠偏，以真手艺打破资源壁垒',
            'reader_promise': '层层升级、因果咬合、普通人靠真本事走通武道正路',
            'no_easy_exit': '武科考核期限与旧港拆迁同时逼近，退路封死',
            'escalation_ladder': '旧港求生破预审 → 主城武院破资源壁垒 → 外海防线清算旧案',
            'first_30_payoff_ladder': '修件立信并验证自修 → 顶住削减名额破0.8线 → 介入武馆私药链与巡检合作',
            'story_drive_mode': 'plot_driven',
            'ending_tone': 'HE',
            'combo_design_blueprint': '都市现实秩序为底、高武考核与暗伤规则为变量、凡人流踏实升级驱动抉择',
            'world_factions_and_stakes': '镇海武协配额体系、旧港拆迁利益方、港务巡检队、主城武院与外海防务',
            'protagonist_daily_life_base': '滨海三中高三学生，住旧船厂宿舍，夜间在老周修船铺打零工',
            'core_mystery_and_symbol': {'surface_mystery': '冷库异常夜运与退役艇构件同频', 'hidden_truth': '外海武备非法拆解与武协配额贪腐链'},
            'protagonist_want': '考入武院、稳住家里拆迁前生计并查清波及身边人的隐患',
            'protagonist_payoff_dna': '沉得住气、先核实后表态，靠辨伤手艺把不利局面翻成实利',
            'core_conflict_direction': '底层无资源寒门与暗箱资源垄断利益链的层层碰撞',
            'antagonist_force_direction': '冷库私药中转线及上游拆船批文既得利益方',
            'golden_finger': '听受力回响辨器物与经络暗伤，连听过久会引发明显生理负荷',
            'contract_summary': '普通高三生陈渡以听声辨伤切入，在旧港、武院与外海防线三级跃迁并掀开退役武备黑幕。',
        }),
        (WORLD_MAP_PROMPT, (
            '镇海市由主城、旧港和沿海防线组成。北至内陆货运线，南至外海防线。\n'
            '滨海旧港区在主城南侧。滨海三中位于码头北侧，三号冷库由滨海旧港区·港务巡检队监管。\n'
            '镇海主城武院区在旧港以北，镇海主城武院区·镇海武协掌控全市考核与淬体补剂配额。\n'
            '外海防线三号主阵区位于旧港正南，防线船坞维修巡海艇，防务艇凭调令从旧港往返。'
        )),
        (INITIAL_WORLD_PROMPT, '区域：滨海旧港区\n\n【作者隐情】\n实情：检修台账封存于防线船坞。\n'),
        (WORLD_SYSTEMS_PROMPT, '淬体补剂：镇海武协按考核成绩分配。\n\n【作者隐情】\n实情：旧批次掺有未申报的抑制剂。\n'),
        (WORLD_ROSTER_PROMPT, '区域：滨海旧港区\n势力：港务巡检队\n\n【作者隐情】\n知情者：巡检队长握有调令副本。\n'),
        ('子步骤 1B', {
            'title': '旧港听潮',
            'text': '全书以陈渡三级阶梯跃迁为主脉：卷一旧港立身并端掉冷库私药线，卷二主城武院破资源壁垒掀开配额黑幕，卷三外海防线化解武备群体暗伤危机并清算主谋。',
            'book_major_events': [
                {
                    'event_index': 'ME1', 'volume_span': '第1卷', 'event_archetype': '公开大比考核立威',
                    'event_title': '镇海武协准武者公开考核掀桌与三号冷库收网',
                    'arena_location': '滨海旧港区三号冷库与镇海武协公开考核厅',
                    'participants_and_factions': '陈渡、林晚、沈砚、老周 vs 韩松与拆船批文压案派',
                    'required_chips_and_foreshadows': '两周0.8复测公费位、听声辨伤节律、退役艇铜阀同频铁证',
                    'trigger_choice_and_turn': '旧港拆迁断电逼出韩松清仓并触发上游压案；陈渡选择公开考核当众破1.2并摊出批号铁证迫使督察下场',
                    'protagonist_breakthrough_and_gain': '气血破1.2晋准武者、获主城武院推荐名额',
                    'irreversible_world_outcome': '韩松落网，拆船批文黑幕浮出水面撬开第2卷主城武院大门',
                    'world_atlas_anchor': '滨海旧港区拆迁断电现状 + 镇海武协公费名额壁垒 + 退役艇残液稀缺私药线',
                    'feeds_into_finale_chip': '拿到主城武院推荐门票与首份退役艇残液批号复印件，指向主谋赵明远',
                },
                {
                    'event_index': 'ME2', 'volume_span': '第2卷', 'event_archetype': '暗线摊牌多方博弈',
                    'event_title': '镇海主城武院公开验器掀开军备配额黑幕',
                    'arena_location': '镇海主城武院区报废武备库与演武大殿',
                    'participants_and_factions': '陈渡、沈砚、镇海武协监查委 vs 世家检修派与赵明远代理人',
                    'required_chips_and_foreshadows': '卷一残液批号、修好滞留高阶武备攒下的实绩口碑',
                    'trigger_choice_and_turn': '世家借故障武备构陷封杀，陈渡迎战当众听声验器坐实配额造假，反逼赵明远借外海调令脱身',
                    'protagonist_breakthrough_and_gain': '晋正式武者并获得高阶武备检修权限与监查委背书',
                    'irreversible_world_outcome': '主城武协内鬼被清，陈渡被征调赴外海防线三号主阵区',
                    'world_atlas_anchor': '镇海主城武院区世家垄断壁垒 + 高阶武备真材配额资源 + 拆船批文利益链',
                    'feeds_into_finale_chip': '锁定外海防线主力武备批量暗伤的源头铁证与检修入场权限',
                },
                {
                    'event_index': 'ME3', 'volume_span': '第3卷终局', 'event_archetype': '限时危局绝境破境',
                    'event_title': '外海三号主阵兽潮决战与拆船黑幕总清算',
                    'arena_location': '外海防线三号主阵区主阵塔',
                    'participants_and_factions': '陈渡、沈砚、镇海武协联防队 vs 赵明远利益链与兽潮总攻',
                    'required_chips_and_foreshadows': '卷一残液批号 + 卷二高阶武备检修权限与监查铁证 + 高阶听声辨伤绝技',
                    'trigger_choice_and_turn': '兽潮总攻撞上主力武备暗伤集中爆发且赵明远企图借战损灭口；陈渡拒退选择临阵拆修核心阵器并当场公开铁证',
                    'protagonist_breakthrough_and_gain': '共振风暴中破境入高阶武者，稳住三号主阵成防线定局骨干',
                    'irreversible_world_outcome': '兽潮击退、赵明远旧案彻底清算，寒门武科考核与公开检修新制落地',
                    'world_atlas_anchor': '外海防线三号主阵区战时管制 + 主力武备群体暗伤与兽潮危机现状',
                    'feeds_into_finale_chip': '全书筹码总汇流完成终局闭环，重塑镇海武协寒门晋升格局',
                },
            ],
            'finale_master_event': {
                'event_title': '外海三号主阵兽潮决战与拆船黑幕总清算',
                'arena_location': '外海防线三号主阵塔与镇海武协应急指挥舰',
                'participants_and_factions': '陈渡、沈砚、主城武院联防队 vs 幕后军备主谋赵明远及其战时利益集团',
                'required_chips_and_foreshadows': '卷一退役艇铜阀残液批号、卷二武院高阶武备检修权限与监查委实证、全书打磨至高阶的听声辨伤绝技',
                'trigger_choice_and_turn': '兽潮总攻撞上主力武备暗伤集中爆发，赵明远借战时管制封口灭证；陈渡拒退选择临阵拆修主阵核心，却发现阵基暗伤系刻意预埋',
                'protagonist_breakthrough_and_gain': '陈渡于共振风暴中突破高阶武者并稳住主阵核心，凭手艺赢得防线与武协最高认可',
                'irreversible_world_outcome': '兽潮击退、赵明远旧案铁证公开清算，寒门武科考核与军备公开检修新制落地',
            },
            'macro_landmarks_and_bosses': {
                'landmarks': [
                    {'name': '主城武院报废武备库', 'appear_stage': '第2卷', 'tier_or_rule': '世家垄断的高阶武备检修权限区', 'bound_major_event': '主城武院公开验器掀桌'},
                    {'name': '外海防线三号主阵塔', 'appear_stage': '第3卷', 'tier_or_rule': '外海防务主力核心阵器', 'bound_major_event': '外海三号主阵兽潮决战与拆船黑幕总清算'},
                ],
                'boss_ladder': [
                    {'name': '韩松', 'appear_stage': '第1卷', 'tier_or_rule': '旧港冷库私药清仓执行人', 'bound_major_event': '准武者公开考核掀桌端掉冷库线'},
                    {'name': '赵明远', 'appear_stage': '第2-3卷', 'tier_or_rule': '主城拆船批文与外海武备偷工利益链主谋', 'bound_major_event': '外海三号主阵兽潮决战与拆船黑幕总清算'},
                ],
            },
            'long_lines': [
                {'name': '成长主线', 'start_state': '旧港土法听声纠伤破预审', 'mid_escalation': '主城武院修高阶武备换话语权', 'final_payoff': '外海防线临阵破境稳定核心阵器'},
                {'name': '暗线旧案', 'start_state': '冷库流出退役艇残液私药', 'mid_escalation': '牵出拆船批文与武协配额造假', 'final_payoff': '坐实外海防线偷工主谋铁证'},
            ],
            'volume_roadmap': [
                {
                    'volume_index': 1, 'title': '旧港潮声', 'chapter_span': '第1-40章', 'map_and_tier': '旧港与滨海三中·准武者阶段',
                    'volume_master_event': {
                        'event_title': '准武者公开考核掀桌与旧港冷库收网',
                        'arena_location': '镇海武协公开考核厅与滨海三号冷库码头',
                        'participants_and_factions': '陈渡、林晚、沈砚、老周 vs 韩松及上游压案势力',
                        'required_chips_and_foreshadows': '听声辨伤负荷节律、两周0.8复测公费资格、退役艇铜阀同频铁证',
                        'trigger_choice_and_turn': '拆迁断电逼出韩松清仓，截货却遭上游压案调离沈砚；陈渡放弃退避，选择借公开考核公信力当众破境并摊出同频批号',
                        'protagonist_breakthrough_and_gain': '气血破1.2晋准武者、获武协公开嘉奖与主城武院推荐名额',
                        'irreversible_world_outcome': '韩松线落网，老周铺面保住，落网供词直指主城拆船批文黑幕撬开第2卷入口',
                    },
                    'opening_deadlock': '气血不足买不起正规补剂，武科预审与旧港拆迁双重逼近',
                    'core_events_chain': ['修船铺触发听声辨伤并确立负荷上限', '顶住削减名额风波通过0.8预审', '介入武馆私药困局并遭上游压案反扑', '借准武者考核公开立身配合端掉冷库线'],
                    'core_conflict': '寒门备考与拆迁前私药转移利益链的碰撞',
                    'protagonist_journey': '从躲事自保成长为敢借公开规则破局的准武者',
                    'volume_climax': '陈渡晋准武者获主城武院推荐，落网供词直指主城拆船批文黑幕',
                },
                {
                    'volume_index': 2, 'title': '武院断纹', 'chapter_span': '第41-90章', 'map_and_tier': '主城武院·正式武者阶段',
                    'volume_master_event': {
                        'event_title': '主城武院公开验器掀开军备配额黑幕',
                        'arena_location': '主城武院演武大殿与报废武备库',
                        'participants_and_factions': '陈渡、沈砚、武协监查委 vs 世家检修派与赵明远代理人',
                        'required_chips_and_foreshadows': '卷一旧港批文复印页、修好滞留高阶武备积累的口碑',
                        'trigger_choice_and_turn': '世家借故障武备构陷陈渡，陈渡主动迎战当众听声验器拆穿批号造假，却反逼出赵明远借外海调令脱身',
                        'protagonist_breakthrough_and_gain': '跨入正式武者、拿到高阶武备检修权限与监查信任',
                        'irreversible_world_outcome': '武协内鬼被清，陈渡被征调赴外海防线推入第3卷',
                    },
                    'opening_deadlock': '凭推荐入主城武院却被边缘化分入报废武备组，遭上游势力盯防',
                    'core_events_chain': ['修好滞留高阶武备打破世家资源封锁', '查实报废军备流向与补剂配额造假同源', '顶住派系构陷借公开验器掀开黑幕'],
                    'core_conflict': '武院世家垄断与军备配额暗箱',
                    'protagonist_journey': '以专业手艺赢得监查合作并跨入正式武者',
                    'volume_climax': '武协内鬼被清但主谋借外海防务调令脱身，陈渡被征调赴外海防线',
                },
                {
                    'volume_index': 3, 'title': '外海听澜', 'chapter_span': '第91-140章', 'map_and_tier': '外海防线·高阶武者阶段',
                    'volume_master_event': {
                        'event_title': '外海三号主阵兽潮决战与拆船黑幕总清算',
                        'arena_location': '外海防线三号主阵塔',
                        'participants_and_factions': '陈渡、沈砚、联防骨干 vs 赵明远利益链与兽潮主攻',
                        'required_chips_and_foreshadows': '全书三卷收集的拆船批文与武备暗伤铁证',
                        'trigger_choice_and_turn': '兽潮总攻叠加核心阵器暗伤爆发，赵明远企图借战损销毁旧账；陈渡冒死稳阵反手公开批号铁证',
                        'protagonist_breakthrough_and_gain': '临阵破境入高阶武者并成为防线核心检修骨干',
                        'irreversible_world_outcome': '防线守住、旧案清算、平民考核与武备检修通道重立',
                    },
                    'opening_deadlock': '前线主力武备隐现群体暗伤且兽潮将至，主谋借战时管制遮盖旧账',
                    'core_events_chain': ['实测坐实主力武备暗伤推翻盲目迎战方案', '抢修关键防段稳住阵线', '兽潮总攻临阵破境化解核心阵器崩裂并坐实铁证'],
                    'core_conflict': '防线生死存亡与主谋毁证灭口',
                    'protagonist_journey': '从修器学员成长为扛住防线定局的骨干',
                    'volume_climax': '防线守住、旧案清算、平民考核与武备检修通道重立',
                },
            ],
            'world_and_cast_needs': '世界：镇海武协考核与补剂配额、旧港拆迁与码头冷库；人物：陈渡、老周、林晚、赵明远、沈砚、韩松',
            'opening_arc_promise': '首段兑现听声辨伤实效、负荷上限与冷库异响悬念',
            'opening_hook': '退役巡海艇压舱阀暗伤与冷库货箱同频异响',
            'ending_direction': '回应普通学生靠真手艺走通正路的开篇期待',
            'ending_echo': '从修旧阀起步到稳住外海主阵',
        }),
        ('子步骤 2A', {
            'world_cards': [
                {
                    'id': 'world_exam', 'title': '镇海武协考核与补剂配额',
                    'rule': '高三武科预审线气血0.8，准武者考核线1.2；正规补剂凭学籍限量申购',
                    'limits': '劣质私药会留经脉暗伤，体检仪检出即取消考籍',
                    'cost': '正规补剂价格高，寒门难长期负担',
                },
                {
                    'id': 'world_port', 'title': '旧港船厂与三号冷库',
                    'rule': '旧船厂半年内拆迁；巡检队无确凿货单不得强开民用冷库封条',
                    'limits': '夜间冷库货车进出有交接空档',
                    'secrets': [{
                        'title': '退役艇残液私药',
                        'truth': '冷库灰色针剂系退役巡海艇军用淬体残液私配而成',
                        'visible_signs': '冷库货箱金属回响与退役巡海艇旧件同频',
                        'initial_knowers': '韩松（经手转运）；沈砚（仅怀疑冷库、不知源头为退役艇残液）',
                        'unlock_chapter': 15,
                    }],
                },
            ],
        }),
        ('子步骤 2B', {
            'character_cards': [
                {
                    'id': 'char_1', 'name': '陈渡', 'character_tier': 'protagonist', 'role': '滨海三中高三学生',
                    'situation': '住旧船厂宿舍，气血0.68，夜间在老周修船铺打零工',
                    'ongoing_affairs': '备战武科预审线0.8并兼顾拆迁前家里开销',
                    'want': '稳过武科考核、靠本事立身',
                    'ability_limits': '听声辨伤连续使用过久会引发明显生理负荷',
                    'golden_finger': '听金属与经络受力回响辨暗伤，受负荷上限约束',
                    'knowledge_scope': '起初仅知修船行当与校内考核，不知冷库私药和沈砚身份',
                    'speech_and_habits': '先核实再表态，少说空话',
                },
                {
                    'id': 'char_2', 'name': '老周', 'character_tier': 'core', 'role': '旧港修船铺老板',
                    'situation': '盼着拆迁补偿落地，不愿招惹是非',
                    'ongoing_affairs': '按期交付修件、平稳撑到拆迁',
                    'want': '平安拿补偿不赔钱',
                    'knowledge_scope': '熟悉码头人情，察觉冷库夜车频次反常但不愿多管',
                    'speech_and_habits': '务实重凭据，对不熟的人客气留分寸',
                },
                {
                    'id': 'char_3', 'name': '林晚', 'character_tier': 'core', 'role': '高三七班班主任',
                    'situation': '面临年级组削减普通班武科公费体测名额压力',
                    'ongoing_affairs': '整理边缘生数据跟教导处争取保留观察位',
                    'want': '为普通班学生守住考核通道',
                    'knowledge_scope': '只知陈渡成绩与体测基线，不知他夜间打工与听声异能',
                    'speech_and_habits': '公事公办、直摊利害',
                },
                {
                    'id': 'char_4', 'name': '韩松', 'character_tier': 'core', 'role': '三号冷库夜班调度',
                    'situation': '拆迁停电临近且外围似有盯梢',
                    'ongoing_affairs': '寻找冷库外临时藏货点并清空存货',
                    'want': '拆迁前安全出货套现',
                    'knowledge_scope': '经手灰色货箱，不知修船铺小工有听声异能',
                    'speech_and_habits': '面和心细、见阻力即退不硬碰',
                },
                {
                    'id': 'char_5', 'name': '沈砚', 'character_tier': 'core', 'role': '港务巡检队外勤',
                    'situation': '查获残次针剂但缺强开冷库封条的实证',
                    'ongoing_affairs': '夜间便衣摸排三号冷库周边动向攒证据',
                    'want': '拿到合法开箱查验依据',
                    'knowledge_scope': '盯上三号冷库夜车，起初不知陈渡与退役艇旧件关联',
                    'speech_and_habits': '善借寻常话题套实情、观察极细',
                },
            ],
        }),
        ('子步骤 2C', {
            'character_relations': [
                {
                    'character_id': 'char_1', 'character_name': '陈渡',
                    'asymmetric_relations': [
                        {'target_id': 'char_2', 'target_name': '老周', 'initial_status': 'existing_bond', 'surface_attitude': '本分雇工', 'true_attitude': '感念去年垫修屋顶之恩、不愿连累他', 'shared_history': '去年垫钱帮陈家修屋顶', 'knows_about_target': '知老周只求拆迁前平安'},
                    ],
                },
                {'character_id': 'char_5', 'character_name': '沈砚', 'asymmetric_relations': []},
            ],
            'villain_schemes': [{'id': 'sch_1', 'title': '拆迁前清仓转移私药', 'mastermind_id': 'char_4', 'mastermind_name': '韩松', 'motive_and_obsession': '拆迁停电前套现', 'target_and_stakes': '三箱灰色针剂', 'stages': '试借外棚→转向武馆分销→停电前整批转运', 'exposure_weakness': '退役艇铜扣容器与拆件单据', 'trigger_window': '卷一第2-30章'}],
            'npc_autonomous_events': [{'id': 'npc_1', 'title': '林晚教导处争名额', 'actors': ['char_3'], 'trigger_window': '第1-2章', 'offscreen_actions': '清晨整理数据据理力争三个观察位', 'convergence_impact': '第2章向陈渡摊明两周0.8复测倒计时'}],
        }),
        ('子步骤 2D', {
            'finale_master_event': {
                'event_title': '外海三号主阵兽潮决战与拆船黑幕总清算',
                'arena_location': '外海防线三号主阵塔与镇海武协应急指挥舰',
                'participants_and_factions': '陈渡、沈砚、主城武院联防队 vs 幕后主谋赵明远及其战时利益集团',
                'required_chips_and_foreshadows': '卷一三号冷库军用淬体残液批号、卷二主城武院报废武备铁证、高阶听声辨伤绝技',
                'trigger_choice_and_turn': '兽潮总攻叠加主力武备群体暗伤爆发，赵明远封口灭证；陈渡拒退选择临阵拆修主阵核心，反手坐实偷工主谋',
                'protagonist_breakthrough_and_gain': '突破高阶武者并稳住主阵核心，立住平民武备检修骨干地位',
                'irreversible_world_outcome': '兽潮击退、赵明远旧案清算，平民武科考核与军备公开检修通道重立',
            },
            'volume_roadmap': [
                {
                    'volume_index': 1, 'title': '第一卷·旧港潮声', 'chapter_span': '第1-40章',
                    'world_macro_trigger': '滨海旧港区限期拆迁停电叠加武协削减普通班公费预审名额（2D实卡定盘）',
                    'volume_master_event': {
                        'event_title': '镇海武协准武者公开考核掀桌与三号冷库收网',
                        'arena_location': '镇海武协公开考核厅与旧港三号冷库码头',
                        'participants_and_factions': '陈渡、老周、林晚、沈砚 vs 韩松及上游拆船批文压案势力',
                        'required_chips_and_foreshadows': '林晚保下的公费观察位、陈渡听声辨伤节律、退役巡海艇铜阀同频批号',
                        'trigger_choice_and_turn': '拆迁停电倒计时逼出韩松清仓转移，沈砚反遭上游压案调离；陈渡选择公开考核破1.2当众亮出同频实证迫使督察下场',
                        'protagonist_breakthrough_and_gain': '气血破1.2晋准武者、获武协嘉奖与主城武院推荐名额',
                        'irreversible_world_outcome': '韩松落网、老周保住铺面补偿，供词锁定主城拆船批文黑幕推入第2卷',
                    },
                    'opening_deadlock': '气血0.68买不起补剂，老周修船铺临拆迁且韩松趁机找外棚藏货',
                    'core_events_chain': [
                        '事件1【修船铺同频惊变】：韩松借棚受老周婉拒，陈渡听声辨伤察觉铁箱与退役艇铜阀同频并自损耳膜止步，进入便衣沈砚查案视野',
                        '事件2【两周复测破壁】：林晚硬扛保住观察位，陈渡借精准控药破0.8拿公费资格并进武馆截断韩松私药试销',
                        '事件3【拆迁截货反扑与准武者正名】：配合沈砚查实批号反遭上游拆船批文势力压案，陈渡于公开考核破1.2晋准武者当众掀桌拿主城推荐门票',
                    ],
                    'protagonist_three_bars': '实力：晋准武者破1.2｜资源：拿公费补剂与赏金｜身份：获主城武院推荐名额',
                    'volume_subplot_seeds': 'S1 林晚保观察位与补剂名额线（第1卷收口）；S2 韩松冷库私药与沈砚查案线（跨卷）',
                    'volume_climax': '公开考核破1.2晋准武者并撬开主城拆船批文黑幕',
                },
            ],
            'sub_arcs': [
                {'id': 'S1', 'title': '林晚保观察位与补剂名额线', 'volume_span': '第1卷起线并收口', 'subplot_category': '能力副职进阶', 'origin_type': '大事件衍生', 'root_and_cast': '班主任林晚（char_3）与陈渡（char_1）在滨海三中应对名额削减', 'protagonist_gain_and_shift': '陈渡气血破0.8获公费补剂资格', 'mainline_handoff': '凭公费名额进入主城武馆线'},
                {'id': 'S2', 'title': '韩松冷库私药与沈砚查案线', 'volume_span': '第1-2卷', 'subplot_category': '身世幕后暗查', 'origin_type': '途中人物生发', 'root_and_cast': '韩松（char_4）清仓转移私药撞上沈砚（char_5）便衣摸排与老周（char_2）修船铺', 'protagonist_gain_and_shift': '陈渡获武协公开嘉奖并锁定上游拆船批文线索', 'mainline_handoff': '直接把陈渡推进第2卷主城武院批文黑幕'},
            ],
            'key_turns': '修船铺同频入局 → 两周复测破0.8 → 拆迁截货反遭压案 → 公开考核破1.2掀桌',
            'antagonist_force': '首卷以三号冷库韩松及其上游拆船批文利益链为核心阻力',
            'calibration_notes': '已将首卷大事件全部实名实卡锚定至老周修船铺、三号冷库、韩松阴谋链与沈砚巡检线',
        }),
        ('子步骤 3A', {
            'title': '第一卷·旧港潮声',
            'opening_situation': '高三普通班边缘生气血不足、拆迁临近，冷库暗流初动',
            'goal': '通过准武者考核立身并配合端掉旧港冷库私药线',
            'turn': '拆迁截货反遭上游拆船批文势力压案反扑，沈砚被调离一线',
            'ending_shift': '陈渡晋准武者获主城武院推荐，上游批文黑幕浮出推入卷二',
            'volume_stages': [
                {'title': '立足破局与暗线入耳', 'chapter_range': '1-10', 'stage_engine': 'SE_LIFE_ENTRY', 'conflict_type': '成长破线与暗线潜伏', 'pacing_tone': '蓄势抬压', 'caused_by_prev': '卷首困境', 'protagonist_journey': '触发听声辨伤并确立负荷上限 → 接下两周复测倒计时并稳过0.8预审 → 察觉冷库与退役艇同源异常进入双边视野', 'clock_convergence': '林晚争名额线与沈砚外围摸排交汇', 'cost_and_shift': '保住学籍获公费补剂，冷库方转向武馆引出下段'},
                {'title': '武馆交锋与私药链浮现', 'chapter_range': '11-20', 'stage_engine': 'SE_GROWTH_EXPLORE', 'conflict_type': '资源门槛与暗算博弈', 'pacing_tone': '抬压升级', 'caused_by_prev': '过预审进武馆且韩松转向武馆分销', 'protagonist_journey': '入武馆遇瓶颈 → 借辨伤稳住同门截断私药试销 → 遭排挤反查并与沈砚建有限合作', 'clock_convergence': '私药分销线撞入武馆', 'cost_and_shift': '锁定私药流转链，逼出韩松清仓转移'},
                {'title': '拆迁截货与上游反扑', 'chapter_range': '21-32', 'stage_engine': 'SE_FACTION_CHESS', 'conflict_type': '势力压案与两难抉择', 'pacing_tone': '反转高压', 'caused_by_prev': '拆迁停电倒计时触发韩松清仓', 'protagonist_journey': '配合截获实据却遭上游压案反扑 → 老周与武馆受牵连、沈砚被调离 → 转向借公开考核掀桌', 'clock_convergence': '上游拆船批文势力首次露面', 'cost_and_shift': '主角完成从自保到正面破局的立场转变'},
                {'title': '考核正名与旧港收网', 'chapter_range': '33-40', 'stage_engine': 'SE_ANTAGONIST_DUEL', 'conflict_type': '公开考核与当场掀桌', 'pacing_tone': '高潮收束', 'caused_by_prev': '决定借准武者考核公信力公开破局', 'protagonist_journey': '顶住刁难破境过1.2成准武者 → 借实据当众拆穿私药暗箱配合端掉韩松线', 'clock_convergence': '武协督察介入迫使上游弃卒', 'cost_and_shift': '获主城武院推荐，线索直指主城批文黑幕'},
            ],
            'sub_arcs': [
                {'id': 'A1', 'title': '林晚争名额线', 'subplot_category': '能力副职进阶', 'origin_type': '大事件衍生', 'source_and_cast': '林晚、陈渡｜滨海三中', 'chapter_span': '第2-8章', 'concrete_steps': '2章立倒计时→7章提前压测→8章过线', 'closure_static_changes': '保住公费体测资格并接入武馆线', 'volume_outcome': '收束'},
                {'id': 'A2', 'title': '冷库私药与沈砚查案线', 'subplot_category': '身世幕后暗查', 'origin_type': '途中人物生发', 'source_and_cast': '韩松、沈砚、老周｜旧港修船铺与三号冷库', 'chapter_span': '第1-38章', 'concrete_steps': '2章租棚受阻与进铺追问→16章合作→28章压案→38章收网', 'closure_static_changes': '韩松落网并交出主城拆船批文线索转卷二', 'volume_outcome': '韩松落网、上游转卷二'},
            ],
            'chapter_slots': [
                {'chapter_index': 1, 'stage_title': '立足破局与暗线入耳', 'rhythm_role': '蓄势起局', 'threads': ['A2'], 'plot_mission': '触发听声辨伤、确认自修路径与负荷上限、单向察觉冷库货箱异响', 'entry_state': '高三边缘生气血0.68', 'exit_shift': '能力与代价确立、冷库疑点入脑', 'present_cast_ids': ['char_1', 'char_2', 'char_4'], 'offscreen_cast_ids': ['char_5']},
                {'chapter_index': 2, 'stage_title': '立足破局与暗线入耳', 'rhythm_role': '多线交会抬压', 'threads': ['A1', 'A2'], 'plot_mission': '接下两周0.8复测倒计时；韩松借棚受阻暴露同源；沈砚摸排进铺追问退役艇旧件', 'entry_state': '自修起步、冷库疑点未明', 'exit_shift': '两周倒计时确立、韩松转向他处、陈渡进入查案视野', 'present_cast_ids': ['char_1', 'char_2', 'char_3', 'char_4', 'char_5']},
            ],
            'volume_promises': [{'id': 'p1', 'title': '退役艇构件与冷库同频', 'setup': '第1章单向察觉同频异响', 'payoff': '第15章揭晓退役艇残液私药来源', 'due': '第15章'}],
        }),
        ('子步骤 3U', {
            'unit_title': '旧港试压与双线暗交',
            'chapter_range': '第1-5章',
            'climax_and_setpiece': '陈渡顶住名额削减与冷库借棚试探，凭听声辨伤稳住老周并记下同频铜阀线索，反手接下两周0.8复测倒计时。',
            'opponent_concrete_scheme': '韩松趁拆迁停电前以高价租棚掩护转移冷库私货，同时避开外围巡检视线；破绽在于所携铁皮箱与退役艇铜阀同频。',
            'pressure_setback_and_counter': '学籍削减名额与听声过载耳鸣双重夹击 → 陈渡初次自修因连续听声受挫止步 → 调整节律稳住修船铺立信并识破韩松同源物件 → 引出便衣沈砚进铺追问旧件来源的新局。',
            'unit_subplots': [
                {
                    'arc_id_or_title': '林晚争名额线',
                    'root_from_cast_or_world': '班主任林晚私下向教导处争取保留三个普通班观察位',
                    'unexpected_turn': '年级组附带两周内必须破0.8的硬复测条件',
                    'closure_gain_and_mainline_key': '陈渡锁定公费体测资格并明确补剂申购路径，直接接入主线升级节奏。',
                }
            ],
            'info_gap_ledger': {
                'protagonist_and_reader_know': '陈渡听出冷库货箱与退役艇铜压舱阀同频且摸清耳鸣负荷上限',
                'opponent_misjudgment': '韩松不知修船铺小工能听声辨物，沈砚不知陈渡已提前锁定同频线索',
                'reveal_moment': '沈砚进铺指认工作台退役艇旧阀追问来源',
            },
            'active_cast_and_locations': '陈渡、老周、林晚、韩松、沈砚｜旧港修船铺、滨海三中办公室',
        }),
        ('子步骤 3B', {
            'detailed_chapters': [
                {
                    'chapter_index': 1, 'title': '暗裂回响', 'tension_level': '中章', 'stage_engine': 'SE_LIFE_ENTRY',
                    'present_cast_ids': ['char_1', 'char_2', 'char_4'], 'locations': ['旧港修船铺', '修船铺外墙'],
                    'entry_context': '全书开局：高三气血0.68、拆迁临近、夜间修船贴补家用',
                    'protagonist_active_task': '按期修好退役艇构件并摸索自修提速路径',
                    'protagonist_solo_space': '收工后独自试桩验证听声纠偏并撞上生理负荷上限',
                    'obstacle_and_info_gap': '老周最初怀疑推活；陈渡不知冷库货箱内为私药，韩松不知小工听觉异样',
                    'event_chain': [
                        {'event': '能力触发与立信', 'trigger': '夜间检修退役艇构件遇高赔风险', 'action_and_obstacle': '陈渡指认隐蔽暗伤，老周起疑后核实验证', 'turn': '暗伤坐实避免赔付', 'outcome': '老周加信，陈渡确认能力对器物有效'},
                        {'event': '自修验证与负荷边界', 'trigger': '收工后独自练功尝试迁移听声能力', 'action_and_obstacle': '借听声纠偏发力堵点见效，但连续使用引发过载负荷', 'turn': '摸清硬代价上限', 'outcome': '确立省药自修路径及使用节制原则'},
                        {'event': '冷库暗线埋勾', 'trigger': '离铺时偶遇冷库夜运', 'action_and_obstacle': '听出冷库货箱与退役艇构件同频，双方无接触', 'turn': '单向建立关联疑点', 'outcome': '疑点记入陈渡认知'},
                    ],
                    'offscreen_clock_tick': '沈砚在冷库外围记录夜运异常，决定摸排周边商户',
                    'chapter_gain_or_shift': '能力与负荷上限落地；老周信任加深；冷库与退役艇同源疑点埋下',
                    'chapter_hook': '冷库夜运与退役艇构件同源异常待解，外围巡检正收拢摸排范围',
                },
                {
                    'chapter_index': 2, 'title': '两周之限', 'tension_level': '中重章', 'stage_engine': 'SE_FACTION_CHESS',
                    'present_cast_ids': ['char_1', 'char_2', 'char_3', 'char_4', 'char_5'], 'locations': ['滨海三中办公室', '旧港修船铺'],
                    'entry_context': '接第1章出口：自修起步并记下冷库疑点，校内削减名额与冷库寻藏货点同步爆发',
                    'protagonist_active_task': '争取复测资格并在冷库与巡检两方试探间稳住阵脚',
                    'obstacle_and_info_gap': '林晚不知陈渡打工与异能；陈渡不知沈砚巡检身份；沈砚缺开箱依据',
                    'event_chain': [
                        {'event': '学籍线立倒计时', 'trigger': '校方削减普通班名额，林晚争回观察位', 'action_and_obstacle': '林晚摊明两周破0.8硬门槛与公费补剂利害', 'turn': '陈渡结合自修进度当场接下名额', 'outcome': '确立两周0.8硬期限'},
                        {'event': '私药方借棚受阻与二次印证', 'trigger': '冷库受盯迫使韩松外寻临时藏货点', 'action_and_obstacle': '韩松高价商借外棚，老周顾忌拆迁风险拒绝', 'turn': '陈渡在旁确认韩松随身物件与冷库货箱同源并隐忍不发', 'outcome': '韩松体面离场被迫转向武馆等渠道'},
                        {'event': '查案方摸排追问', 'trigger': '沈砚紧随韩松之后借故进铺套话', 'action_and_obstacle': '老周如实交代冷库借棚被拒，沈砚意外发现铺内退役艇旧件', 'turn': '沈砚直接向陈渡追问旧件来源', 'outcome': '修船铺与退役艇线索进入查案视野，陈渡警惕骤升'},
                    ],
                    'offscreen_clock_tick': '韩松借棚受阻后转向武馆边缘学员寻分销口',
                    'chapter_gain_or_shift': '两周破0.8倒计时确立；韩松转向武馆；沈砚把修船铺纳入线索链',
                    'chapter_hook': '面对身份不明的沈砚追问退役艇旧件来源，陈渡须当场应对',
                },
            ],
            'chapter_outline_summary': '第1-2章完成能力落地、倒计时确立与冷库/巡检双线交汇',
            'pacing_table': [
                {'chapter_range': '1', 'tension_level': '中', 'beat_role': '蓄势起局'},
                {'chapter_range': '2', 'tension_level': '重', 'beat_role': '多线交会抬压'},
            ],
            'secret_unlock_ledger': [
                {'secret': '冷库灰色针剂系退役巡海艇军用淬体残液私配而成', 'unlock_chapter': 15, 'forbidden_terms': ['淬体残液', '军用残液']},
            ],
        }),
        ('子步骤 3C', {
            'detailed_chapters': [
                {
                    'chapter_index': idx, 'title': f'续批第{idx}章', 'tension_level': '中章', 'stage_engine': 'SE_GROWTH_EXPLORE',
                    'present_cast_ids': ['char_1', 'char_2', 'char_5'],
                    'protagonist_active_task': f'推进第{idx}章主线与应对追查',
                    'event_chain': [{'who_and_where': f'陈渡｜修船铺第{idx}场', 'action': '承接前章变化稳步破局', 'static_change': f'第{idx}章局势落定新态'}],
                    'chapter_gain_or_shift': f'第{idx}章净增量成立',
                    'chapter_hook': f'引向第{idx + 1}章',
                }
                for idx in range(3, 8)
            ],
        }),
        ('子步骤 4A', {
            'pov': 'char_1',
            'characters': ['char_1', 'char_2', 'char_3', 'char_4', 'char_5'],
            'narrative_person': 'third_limited',
            'inherits_from': '承接前章出口状态',
            'knowledge_boundary': '陈渡不知冷库货箱内为私药，亦不知沈砚巡检身份',
            'cast_notes': {'char_1': '主视角扛事', 'char_2': '守铺拒借棚', 'char_3': '交付复测期限', 'char_4': '试探借棚', 'char_5': '摸排追问旧件'},
        }),
        ('子步骤 4B', {
            'title': '细纲样本',
            'opening_static_state': '晚上九点，陈渡在旧港修船铺清理退役巡海艇旧件，气血0.68；老周在前屋看账；韩松拎箱上门欲借棚。',
            'skip_fast': ['常规赶路与日常准备'],
            'chapter_script': [
                {
                    'where_and_when': '晚间·旧港修船铺（单一连续地点）',
                    'skip_before': '常规通勤与拆洗直接略过',
                    'scene_pov': 'char_1',
                    'steps': [
                        {
                            'who_and_where': '韩松、老周、陈渡｜修船铺前屋',
                            'action_and_response': '韩松出高价商借修船铺外棚放冷库周转箱，老周顾忌拆迁验收当面婉拒。',
                            'static_change': '借棚被拒，韩松停在门口暗暗打量后棚与周边动静。',
                        },
                        {
                            'who_and_where': '陈渡、韩松｜修船铺门槛旁',
                            'action_and_response': '陈渡递工具时听出韩松随身箱内物件与退役艇铜压舱阀同频，稳住神色未露声色。',
                            'static_change': '陈渡确认冷库私货与退役艇旧件同源，韩松完全未察觉异样并体面离开转向武馆渠道。',
                        },
                        {
                            'who_and_where': '沈砚、老周、陈渡｜修船铺前屋',
                            'action_and_response': '便衣沈砚借修旧件进铺套话，听老周提起借棚被拒后盯上工作台上的退役艇旧件并直接向陈渡追问来源。',
                            'static_change': '修船铺与退役艇旧件进入沈砚查案视野；陈渡不知对方巡检身份，当场警觉绷紧。',
                        },
                    ],
                    'ending_static_state': '韩松离场改走武馆线；陈渡记下同频线索，正面迎上身份不明的沈砚对旧件来源的追问。',
                }
            ],
            'chapter_hook': '面对陌生来客追问旧件来源，陈渡须立刻稳住口径应对',
            'knowledge_boundary': '陈渡不知私药成分与沈砚巡检身份，严守未解锁暗线边界',
            'world_cursor_out': {'time_cursor': '第1晚收工后', 'protagonist_location': '旧船厂宿舍', 'countdown_note': '两周0.8复测准备', 'summary': '陈渡确认能力与负荷上限并记下冷库同频疑点'},
        }),
    ]

    provider = _RecordingProvider(canned)
    # Intentionally set max_tokens=4096 (< 10240) to prove frozen-manifest mismatch bug is fixed!
    config = Config(
        provider='offline_recorder',
        base_url='http://127.0.0.1:9999/v1',
        model='offline-v1',
        api_key_env='DUMMY_KEY',
        timeout=30.0,
        params={'temperature': 0.3, 'max_tokens': 4096},
        workspace=tmp_path,
        context_window_tokens=128000,
    )
    gov = {'wizard_preferences': wizard}
    job_ref = start_job(
        store,
        JobRequest(
            mode='design',
            branch_id='main',
            brief_ref=brief.version,
            budget=Budget(max_calls=30, context_char_limit=200_000, output_limit=200_000, max_revisions=1),
            design_scope='book',
            governance_inputs=gov,
            direction_review=False,
            planning_hierarchy=True,
            creative_workflow=True,
        ),
    )
    journal = Journal(store, job_ref.id)
    calls = JobCalls(journal, provider, config, retry_failed=False)

    # Run the world and book design stages through the first two chapter cards.
    book_card = run_book_outline(calls, lambda k, t: {'action': 'approve', 'reason': 'ok'})
    run_story_cards(calls, book_card)
    vol_card = run_volume_outline(calls, book_card, volume_index=1)
    ch1_card, _ = run_chapter_card(calls, chapter_index=1)

    job2_ref = start_job(
        store,
        JobRequest(
            mode='design',
            branch_id='main',
            brief_ref=brief.version,
            budget=Budget(max_calls=20, context_char_limit=200_000, output_limit=200_000, max_revisions=1),
            design_scope='chapter',
            governance_inputs=gov,
            direction_review=False,
            planning_hierarchy=True,
            creative_workflow=True,
        ),
    )
    calls2 = JobCalls(Journal(store, job2_ref.id), provider, config, retry_failed=False)
    ch2_card, _ = run_chapter_card(calls2, chapter_index=2)

    # Verify volume persisted complete stages + unit_blueprints + chapter_slots + structured event_chain
    assert len(vol_card['body']['volume_stages']) == 4
    assert len(vol_card['body']['unit_blueprints']) == 1
    assert vol_card['body']['unit_blueprints'][0]['unit_title'] == '旧港试压与双线暗交'
    assert len(vol_card['body']['chapter_slots']) == 2
    assert vol_card['body']['detailed_chapters'][0]['event_chain']

    # Verify saved chapter cards persist opening_static_state + structured concrete `steps` and are clean of `镜头1`
    for ch_card in (ch1_card, ch2_card):
        assert ch_card['body'].get('opening_static_state')
        sc0 = ch_card['body']['chapter_script'][0]
        assert 'camera_sequence' not in sc0
        assert 'passage_25_ops' not in sc0
        assert len(sc0['steps']) == 3
        assert sc0['steps'][1]['static_change']
        assert sc0.get('ending_static_state')

    # Inspect actual sent prompts across ALL captured calls!
    world_prompts = (WORLD_MAP_PROMPT, INITIAL_WORLD_PROMPT, WORLD_SYSTEMS_PROMPT, WORLD_ROSTER_PROMPT)
    assert '子步骤 1A' in provider.calls[0]['system']
    assert provider.calls[1]['system'].startswith(WORLD_MAP_PROMPT)
    assert tuple(call['system'] for call in provider.calls[2:5]) == world_prompts[1:]
    assert '子步骤 1B' in provider.calls[5]['system']
    by_tag: dict[str, list[dict[str, Any]]] = {}
    for call in provider.calls:
        sys_txt = call['system']
        for tag in (*world_prompts, '子步骤 1A', '子步骤 1B', '子步骤 2A', '子步骤 2B', '子步骤 2C', '子步骤 2D',
                    '子步骤 3A', '子步骤 3U', '子步骤 3B', '子步骤 3C', '子步骤 4A', '子步骤 4B'):
            if tag in sys_txt:
                by_tag.setdefault(tag, []).append(call)
                break

    map_request, = by_tag[WORLD_MAP_PROMPT]
    assert map_request['system'].startswith(WORLD_MAP_PROMPT)
    assert '【本题材与流派组合专属世界地图知识库】' in map_request['system']
    for topic in ('主体世界空间骨架（都市）', '叠加【高武】', '流派【升级流】', '流派【凡人流】',
                  '区域层级、归属掌控与步骤对应', '篇幅与区域规模自主决策法', '主角专属开篇活动区与后续补全机制'):
        assert topic in map_request['system']
    for forbidden in ('仙侠', '玄幻', '宫斗', '星际'):
        assert forbidden not in map_request['system']
    selection_label = '男频 › 都市 + 高武 › 升级流 / 凡人流'
    assert map_request['user'].startswith(selection_label)
    assert '预计篇幅：约 100 万字（标准长篇）' in map_request['user']
    assert idea_txt in map_request['user']
    atlas = {'text': dict(canned)[WORLD_MAP_PROMPT]}
    initial_request, = by_tag[INITIAL_WORLD_PROMPT]
    assert initial_request['system'] == INITIAL_WORLD_PROMPT
    assert initial_request['user'].endswith('\n\n' + atlas['text'])
    systems_request, = by_tag[WORLD_SYSTEMS_PROMPT]
    roster_request, = by_tag[WORLD_ROSTER_PROMPT]
    expected = dict(canned)
    pitch = expected['子步骤 1A']
    assert idea_txt in provider.calls[0]['user']
    assert '总区域原名' not in provider.calls[0]['system']
    for field in ('positioning', 'world_concept', 'growth_route', 'ending_concept'):
        assert book_card['body'][field] == pitch[field]
        assert by_tag['子步骤 1B'][0]['user'].count(pitch[field]) == 1
    # Independent expectations for the actual messages, not the renderer's own definitions.
    for request, must, omit in (
        (map_request, ('world_concept', 'growth_route', 'golden_finger'), ('antagonist_force_direction',)),
        (initial_request, ('world_concept', 'world_factions_and_stakes'), ('growth_route', 'golden_finger')),
        (systems_request, ('golden_finger', 'growth_route'), ('world_factions_and_stakes',)),
        (roster_request, ('protagonist_want', 'antagonist_force_direction'), ('golden_finger', 'growth_route')),
    ):
        msg = request['user']
        assert msg.startswith(selection_label) and msg.count(idea_txt) == 1
        assert all(msg.count(pitch[field]) == 1 for field in must)
        assert all(pitch[field] not in msg for field in (*omit, 'contract_summary', 'ending_concept'))
        assert pitch['core_mystery_and_symbol']['hidden_truth'] not in msg
    foundation = atlas['text'] + '\n\n' + expected[INITIAL_WORLD_PROMPT]
    assert systems_request['user'].count(foundation) == 1
    references = systems_request['user'].split(foundation)[1]
    for topic in ('都市', '高武', '升级流', '凡人流'):
        assert f'{topic}：' in references
    assert roster_request['user'].endswith(foundation + '\n\n' + expected[WORLD_SYSTEMS_PROMPT])
    from nw.tasks import read_task
    designs = (
        ('initial_world', INITIAL_WORLD_STEP, INITIAL_WORLD_PROMPT),
        ('world_systems', WORLD_SYSTEMS_STEP, WORLD_SYSTEMS_PROMPT),
        ('world_roster', WORLD_ROSTER_STEP, WORLD_ROSTER_PROMPT),
    )
    for key, step, prompt in designs:
        task = read_task(store, journal.latest(step)['output']['task_id'])
        assert task.output_text == expected[prompt]
        assert task.parsed == book_card['body'][key] == {'text': expected[prompt]}
    assert book_card['body']['world_macro_atlas'] == atlas and len(book_card['body']['book_major_events']) == 3
    assert journal.latest(MAP_STEP)['output'] == {'title': '世界地图', 'world_macro_atlas': atlas}
    assert save_world_map(Journal(store, job_ref.id), atlas) == atlas
    steps = [r[0] for r in store.connection.execute(
        'SELECT step_key FROM novel_steps WHERE job_id = ? ORDER BY rowid', (job_ref.id,))]
    assert steps.index(DESIGN_STEP) < steps.index(MAP_STEP) < steps.index(INITIAL_WORLD_STEP)
    assert steps.index(INITIAL_WORLD_STEP) < steps.index(WORLD_SYSTEMS_STEP) < steps.index(WORLD_ROSTER_STEP)
    assert steps.index('sixstep:book_outline:sub1_contract') < steps.index(DESIGN_STEP)
    assert steps.index(WORLD_ROSTER_STEP) < steps.index('sixstep:book_outline')
    assert steps.count(MAP_STEP) == 1
    assert atlas['text'] not in provider.calls[0]['user']
    assert all(expected[prompt] not in provider.calls[0]['user'] for _, _, prompt in designs)
    for tag in ('子步骤 1B', '子步骤 2A'):
        request, = by_tag[tag]
        assert request['user'].count(atlas['text']) == 1, (tag, 'world_macro_atlas')
        for key, _, prompt in designs:
            assert request['user'].count(expected[prompt]) == 1, (tag, key)
    for tag in ('子步骤 2B', '子步骤 2C', '子步骤 3A', '子步骤 3U', '子步骤 3B', '子步骤 3C', '子步骤 4A', '子步骤 4B'):
        for secret in ('检修台账封存于防线船坞', '旧批次掺有未申报的抑制剂', '巡检队长握有调令副本'):
            assert all(secret not in call['user'] for call in by_tag[tag]), (tag, secret)
    u2b_check = by_tag['子步骤 2B'][0]['user']
    assert '陈渡' in u2b_check and '三号冷库' in u2b_check
    assert 'core_cast_roster' not in by_tag['子步骤 2B'][0]['system']

    # Step 2D real-card calibration ran after 2C, received 1W sandbox + real 2A/2B/2C cards + secrets, and fed calibrated outline to 3A!
    assert len(by_tag['子步骤 2D']) == 1
    u2d = by_tag['子步骤 2D'][0]['user']
    assert atlas['text'] in u2d and 'book_major_events' in u2d and 'volume_roadmap' in u2d
    assert '镇海武协考核与补剂配额' in u2d and '军用淬体残液' in u2d  # 2D is author-level and sees 2A secrets!
    assert '拆迁前清仓转移私药' in u2d and '林晚教导处争名额' in u2d  # 2D sees 2C villain schemes & offscreen clocks!
    u3a = by_tag['子步骤 3A'][0]['user']
    assert u3a.count(pitch['growth_route']) == 1
    assert '2D实卡定盘' in u3a and '修船铺同频惊变' in u3a  # 3A reads the 2D-calibrated book_outline!

    # Both Unit 1 (3A -> 3U -> 3B) AND Rolling Unit 2 (3U_roll -> 3C) executed cleanly!
    assert len(by_tag['子步骤 3U']) == 2
    assert len(by_tag['子步骤 3C']) == 1
    # Four world requests, 1A/1B, 2A–2D, 3A/3U/3B/3U/3C and two pairs of 4A/4B.
    assert len(provider.calls) == 19
    # Rolling 3U receives previous unit blueprint so it rotates conflict forms; 3B & 3C receive crafted 3U blueprint!
    u3u_roll = by_tag['子步骤 3U'][1]['user']
    assert '旧港试压与双线暗交' in u3u_roll
    assert '军用淬体残液' not in by_tag['子步骤 3U'][0]['user']
    assert '军用淬体残液' not in u3u_roll
    u3c = by_tag['子步骤 3C'][0]['user']
    assert '既有 3U 事件安排' in u3c and '旧港试压与双线暗交' in u3c

    # 1) ZERO genre contamination across all prompts!
    for idx, call in enumerate(provider.calls, 1):
        combined = call['system'] + '\n' + call['user']
        assert '系统杠杆流' not in combined, f'Call #{idx} leaked 系统杠杆流'
        assert '宗族破局' not in combined, f'Call #{idx} leaked 宗族破局'
        assert '借入派' not in combined, f'Call #{idx} leaked 借入派'
        assert '灵石' not in combined, f'Call #{idx} leaked 灵石'
        assert '丹药/灵材' not in combined, f'Call #{idx} leaked 丹药/灵材'

    # 1B receives the proposal and long-form design guidance only once.
    u1b = by_tag['子步骤 1B'][0]['user']
    assert u1b.count('## 长篇发展') == 1
    assert '子步骤 1A' in u1b and '本步星月动态操作卡' not in u1b

    # 3) 2C stays lean (no 26k-34k blowup) while preserving combo/genre KB + operational cards + roadmap anchors
    u2c = by_tag['子步骤 2C'][0]['user']
    assert len(u2c) < 12000
    assert '都市 + 高武' in u2c and '凡人流 / 升级流' in u2c
    assert '资本合伙人' not in u2c and '高武考核与暗伤规则' in u2c
    assert '本步星月动态操作卡' in u2c
    assert '分卷安排' in u2c

    # 4) 3B receives crafted 3U unit blueprint + compact book long-line hooks + public world rules + scoped characters WITH relations + genre_kb + operational_cards
    u3b = by_tag['子步骤 3B'][0]['user']
    assert '既有 3U 事件安排' in u3b and '旧港试压与双线暗交' in u3b
    assert '全书长线期待与核心杠杆对照' in u3b
    assert '本卷 3A 已分配的章节剧情槽位' in u3b
    assert '镇海武协考核与补剂配额' in u3b
    assert '陈渡' in u3b and '去年垫钱帮陈家修屋顶' in u3b
    assert '都市 + 高武' in u3b and '凡人流 / 升级流' in u3b
    assert '核心牌桌' not in u3b and '商业合同漏洞' not in u3b
    assert '本步星月动态操作卡' in u3b
    assert '题材术语与过场口径' in u3b
    assert '军用淬体残液' not in u3b  # author secret isolated!

    # 5) Ch1 & Ch2 4A/4B receive real character profiles, public world rules, visible signs, director_lens, operational_cards & NO raw secrets!
    u4a_ch1 = by_tag['子步骤 4A'][0]['user']
    assert '本章人称与视角自动预判' in u4a_ch1
    assert '本步星月动态操作卡' in u4a_ch1
    u4b_ch1 = by_tag['子步骤 4B'][0]['user']
    assert '陈渡' in u4b_ch1 and '老周' in u4b_ch1
    assert '镇海武协考核与补剂配额' in u4b_ch1
    assert '可见征兆：冷库货箱金属回响与退役巡海艇旧件同频' in u4b_ch1
    assert '本段详略与转折参考' in u4b_ch1 and 'OP-S4-' in u4b_ch1
    assert '可选叙事拍法参考' not in u4b_ch1 and '话锋:' not in u4b_ch1
    assert '军用淬体残液' not in u4b_ch1  # secret truth NEVER leaked!

    # 6) Ch2 4A & 4B receive Ch1 handoff + world_cursor_out!
    u4a_ch2 = by_tag['子步骤 4A'][1]['user']
    u4b_ch2 = by_tag['子步骤 4B'][1]['user']
    assert '前章真实承接' in u4a_ch2 and '两周0.8复测准备' in u4a_ch2
    assert '前章真实承接' in u4b_ch2 and '两周0.8复测准备' in u4b_ch2
    assert '军用淬体残液' not in u4b_ch2

    # 7) Zero micro-detail bleed in clean 3B chapter outlines
    for dc in vol_card['body']['detailed_chapters']:
        assert detect_outline_detail_bleed(dc['event_progression']) == []


def test_all_seven_material_channels_preserved_without_truncation_or_duplication():
    """Verify every one of the 7 restored material/rule channels reaches its target substeps with zero slicing and zero brief duplication."""
    from nw.context.stage_briefings import compile_plan_briefing
    from nw.genre_kb_bridge import build_step_genre_kb_packet
    from nw.substep_pipeline import (
        compile_sub1a_briefing,
        compile_sub2a_briefing,
        compile_sub2b_briefing,
        compile_sub2c_briefing,
        compile_sub3a_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub4a_briefing,
        compile_sub4b_briefing,
        format_contract_for_sub1b,
    )

    combo_profile = {
        'channel': 'male',
        'channel_name': '男频',
        'label': '男频 · 都市 + 高武（升级流 + 凡人流）',
        'main_type': 'AT_DUSHI',
        'sub_types': ['AT_GAOWU'],
        'tropes': ['TR_SHENGJI', 'TR_FANREN'],
        'trope_names': ['升级流', '凡人流'],
    }
    proj_ref = {
        'card': {
            'title': '旧港听潮',
            'author_idea': '唯一构想锚点_UNIQUE_IDEA_TOKEN',
            'author_constraints': '唯一约束锚点_UNIQUE_CONS_TOKEN',
            'narrative_person': 'third_limited',
            'combo_profile': combo_profile,
            'genres': [{
                'id': 'GENRE_DUSHI',
                'name': '都市',
                'definition': '立足现代城市社会秩序与现实规则的故事框架',
                'concept_guide': '现代都市重资金、合同、考核门槛与人际现实代价。',
                'includes': ['现实利益账本', '现代职业与考核规则'],
                'excludes': ['无视常识的古代宗门腔'],
                'corpus_binding': {'craft_highlights': ['用真实生活门槛立住开篇压强']},
            }],
            'preferences': [{'id': 'pref_1', 'name': '写实逻辑', 'meaning': '人物按现实利益行事'}],
        }
    }
    atlas_refs = [{
        'role_function_name': '基层实权派',
        'title': '务实老技师',
        'self_tier': '基层熟手',
        'leverage_root': '掌握稀缺检修手艺与码头人脉',
        'vs_superior': '表面客气汇报、暗留一手凭据',
        'vs_peer': '看重手艺实在、不喜空话',
        'vs_subordinate': '嘴硬护短、按规矩给工钱',
        'shift_trigger_and_action': '一旦对方亮出真手艺并守信用，立刻从公事公办转为暗中照拂',
    }]

    def _mk_mats(n: int, prefix: str) -> list[dict[str, str]]:
        return [
            {'key': f'{prefix}_MAT_{i}', 'use_for': f'用途{i}', 'excerpt': f'关于转折节点{prefix}_{i}的具体判断依据与推进方式。'}
            for i in range(1, n + 1)
        ]

    base_payload: dict[str, Any] = {
        'brief': {'text': '唯一构想锚点_UNIQUE_IDEA_TOKEN', 'constraints': '唯一约束锚点_UNIQUE_CONS_TOKEN'},
        'project_card_reference': proj_ref,
        'combo_playbook_guidance': '【测试组合卡 · COMBO_GUIDE_MARKER】',
        'genre_kb_guidance': '【精准流派知识库路由 · GENRE_KB_MARKER】',
        'corpus_method_references': [{'key': 'CORPUS_REF_1', 'excerpt': '同组合拆书结构方法一的完整实操说明。'}],
        'deconstruct_method_references': [{'key': 'DECON_REF_1', 'excerpt': '同组合多维实战技法一的完整实操说明。'}],
        'character_atlas_references': atlas_refs,
        'chapter_planning_method': {'base_name': '蓄压-破局-余波三拍', 'custom_notes': '每三章给一章短缓冲'},
        'foreshadowing_opportunities': '冷库货箱异响可在第8章轻响、第15章引爆',
        'signal_vs_spoiler_guard': '未到揭晓章只露可见表象、不直说军用残液',
        'active_arc_brief': '【当前单元弧】第1单元·旧港立足（第1/5章·入局拍）',
        'target_words_hint': '约 3000 字',
        'step3_chosen_craft': '贴身信息差与快切过渡',
        'recent_chapter_patterns': ['第1章[中章·试探遇阻]'],
        'book_outline': {
            'title': '旧港听潮',
            'conflict': '寒门备考与冷库私药链冲突',
            'golden_finger_tree': {'stage1': '听声辨伤', 'hard_limits_and_risks': '连听过久引起生理负荷'},
            'volume_roadmap': [{'volume_index': 1, 'title': '旧港潮声', 'chapter_span': '第1-40章', 'opening_deadlock': '预审逼近'}],
            'sub_arcs': [{'title': '巡检队暗查线', 'trigger_and_person': '沈砚盯梢冷库'}],
        },
        'world_cards': [{'id': 'world_1', 'title': '武协考核规则', 'rule': '预审线0.8'}],
        'character_cards': [{'id': 'char_1', 'name': '陈渡', 'role': '高三学生', 'want': '过预审'}],
    }

    # 1A: full type concepts + BOTH combo & genre KB + operational cards + ALL 4 pinned materials + ZERO brief duplication
    b1a = compile_sub1a_briefing({**base_payload, 'approved_direction': '方向原文', 'step_materials': _mk_mats(4, 'S1A')})
    assert b1a.count('唯一构想锚点_UNIQUE_IDEA_TOKEN') == 1
    assert b1a.count('唯一约束锚点_UNIQUE_CONS_TOKEN') == 1
    assert '都市 + 高武' in b1a and '升级流' in b1a and '凡人流' in b1a
    assert '构想开发' in b1a and '方向原文' in b1a
    assert 'OP-S1-' not in b1a and 'COMBO_GUIDE_MARKER' not in b1a
    for i in range(1, 5):
        assert f'S1A_MAT_{i}' in b1a

    # 1B: format_contract_for_sub1b has NO duplicate Xingyue 1B, compile_plan_briefing has ALL channels + corpus/deconstruct
    pref1b = format_contract_for_sub1b({'title': '旧港听潮', 'core_selling_point': '听声辨伤'}, base_payload)
    assert '【星月写作原版规范 · 第 1 步（1B' not in pref1b
    b1b = compile_plan_briefing('book_outline', {**base_payload, 'substep_1a_contract': {'title': '旧港听潮'}, 'step_materials': _mk_mats(4, 'S1B')})
    assert (pref1b + '\n' + b1b).count('## 长篇发展') == 1
    assert '旧港听潮' in pref1b and 'OP-S1-' not in b1b and '大事与支线' in b1b
    assert 'CORPUS_REF_1' in b1b and 'DECON_REF_1' in b1b
    for i in range(1, 5):
        assert f'S1B_MAT_{i}' in b1b

    # 2A: full type concepts + BOTH combo & genre KB + operational cards + ALL 4 pinned + corpus/deconstruct
    b2a = compile_sub2a_briefing({**base_payload, 'step_materials': _mk_mats(4, 'S2A')})
    assert '本书类型概念知识与边界参考' in b2a and 'COMBO_GUIDE_MARKER' in b2a and 'GENRE_KB_MARKER' in b2a
    assert 'OP-S2-' in b2a and 'CORPUS_REF_1' in b2a and 'DECON_REF_1' in b2a
    for i in range(1, 5):
        assert f'S2A_MAT_{i}' in b2a

    # 2B: ALL 9 pinned materials survive + character_atlas + BOTH combo & genre KB + operational cards
    b2b = compile_sub2b_briefing({**base_payload, 'step_materials': _mk_mats(9, 'S2B')}, base_payload['world_cards'])
    assert 'COMBO_GUIDE_MARKER' in b2b and 'GENRE_KB_MARKER' in b2b and 'OP-S2-' in b2b
    assert '务实老技师' in b2b and '掌握稀缺检修手艺' in b2b
    for i in range(1, 10):
        assert f'S2B_MAT_{i}' in b2b

    # 2C: ALL 6 pinned materials survive + volume_roadmap/sub_arcs + character_atlas + BOTH combo & genre KB + operational cards + corpus
    b2c = compile_sub2c_briefing({**base_payload, 'step_materials': _mk_mats(6, 'S2C')}, base_payload['world_cards'], base_payload['character_cards'])
    assert 'COMBO_GUIDE_MARKER' in b2c and 'GENRE_KB_MARKER' in b2c and 'OP-S2-' in b2c
    assert '旧港潮声' in b2c and '巡检队暗查线' in b2c and '态度反转触发' in b2c and 'CORPUS_REF_1' in b2c
    for i in range(1, 7):
        assert f'S2C_MAT_{i}' in b2c

    # 3A: ALL 12 pinned materials survive + pacing method + foreshadowing/signal guard + kb_query hint + BOTH combo & genre KB + operational cards
    b3a = compile_sub3a_briefing({**base_payload, 'volume_index': 1, 'step_materials': _mk_mats(12, 'S3A')})
    assert 'COMBO_GUIDE_MARKER' in b3a and 'GENRE_KB_MARKER' in b3a and 'OP-S3-' in b3a
    assert '蓄压-破局-余波三拍' in b3a and '冷库货箱异响可在第8章轻响' in b3a and 'hard_limits_and_risks' in b3a
    assert 'CORPUS_REF_1' in b3a and 'DECON_REF_1' in b3a
    for i in range(1, 13):
        assert f'S3A_MAT_{i}' in b3a

    # 3B & 3C: ALL 10 pinned materials survive + pacing method + terminology guard + BOTH combo & genre KB + operational cards
    b3b = compile_sub3b_briefing({**base_payload, 'volume_index': 1, 'step_materials': _mk_mats(10, 'S3B')}, {'title': '第一卷', 'goal': '立足'})
    b3c = compile_sub3c_rolling_briefing({**base_payload, 'start_chapter': 9, 'end_chapter': 14, 'step_materials': _mk_mats(10, 'S3C')})
    for blk, pfx in ((b3b, 'S3B'), (b3c, 'S3C')):
        assert 'COMBO_GUIDE_MARKER' in blk and 'GENRE_KB_MARKER' in blk and 'OP-S3-' in blk
        assert '蓄压-破局-余波三拍' in blk and '题材术语与过场口径' in blk
        for i in range(1, 11):
            assert f'{pfx}_MAT_{i}' in blk

    # 4A: ALL 5 pinned materials + director_lens + active_arc_brief + BOTH combo & genre KB + OP-S4 (without 4B scene craft menu!)
    detail = {
        'chapter_index': 1, 'title': '回响初现', 'present_cast_ids': ['char_1'],
        'event_progression': '陈渡检修旧阀发现回响并察觉冷库异动。', 'locations': '旧港修船铺',
        'chapter_gain_or_shift': '确立听声辨伤与冷库线索',
    }
    b4a = compile_sub4a_briefing({**base_payload, 'chapter_index': 1, 'current_detailed_chapter': detail, 'step_materials': _mk_mats(5, 'S4A')})
    assert '本章人称与视角自动预判' in b4a and '当前单元弧推进位置' in b4a
    assert 'COMBO_GUIDE_MARKER' in b4a and 'GENRE_KB_MARKER' in b4a and 'OP-S4-' in b4a
    assert '可选叙事拍法参考' not in b4a  # 4A does NOT get 4B scene-craft menu!
    for i in range(1, 6):
        assert f'S4A_MAT_{i}' in b4a

    # 4B receives scoped story material, not the prose performance menu.
    b4b = compile_sub4b_briefing({**base_payload, 'chapter_index': 1, 'current_detailed_chapter': detail, 'step_materials': _mk_mats(7, 'S4B')})
    assert 'COMBO_GUIDE_MARKER' in b4b and 'GENRE_KB_MARKER' in b4b and 'OP-S4-' in b4b
    assert '可选叙事拍法参考' not in b4b and '约 3000 字' in b4b and '贴身信息差与快切过渡' in b4b
    assert '当前单元弧推进位置' in b4b and 'kb_query' in b4b and '题材术语与过场口径' not in b4b
    assert 'CORPUS_REF_1' in b4b and 'DECON_REF_1' in b4b
    for i in range(1, 8):
        assert f'S4B_MAT_{i}' in b4b

    # Modern high-martial genre_kb_bridge adaptation: zero archaic cultivation leaks regardless of genre order!
    pkt_2a = build_step_genre_kb_packet(None, 'story_cards', ['GENRE_DUSHI', 'GENRE_XUANHUAN'], combo_profile=combo_profile, substep='2A')
    pb_2a = pkt_2a['prompt_block']
    assert pb_2a and ('金钱' in pb_2a or '修炼能源/晶石' in pb_2a)
    pkt_2a_xh = build_step_genre_kb_packet(None, 'story_cards', ['GENRE_XUANHUAN', 'GENRE_DUSHI'], combo_profile=combo_profile, substep='2A')
    pb_2a_xh = pkt_2a_xh['prompt_block']
    assert pb_2a_xh and '能源晶石' in pb_2a_xh and '气血药剂/异兽材料' in pb_2a_xh
    for blk_kb in (pb_2a, pb_2a_xh):
        for bad in ('灵石', '丹药', '法宝', '宗门'):
            assert bad not in blk_kb, f'Modern gaowu genre_kb leaked {bad}'


def test_book_outline_protagonist_spine_subplot_matrix_and_volume_targeted_3a_handoff():
    """Verify _normalize_sub_arcs preserves all new subplot fields, 1A/1B protagonist axes & 3A volume-targeted book handoff."""
    from nw.cards import _body
    from nw.context.stage_briefings import _render_book_outline_prose
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS
    from nw.substep_pipeline import (
        compile_sub3a_briefing,
        format_contract_for_sub1b,
        merge_book_outline_with_contract,
    )
    from nw.workflow_v2 import _normalize_sub_arcs

    # 1) 1A & 1B explicit material specs include protagonist, growth cost, core mystery, subplot & ending design
    specs_1a = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['1A']}
    specs_1b = {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['1B']}
    assert {'1.1_主角', '112.4_', '123.18_类型融合策略', '24.2_资源价值层级'} <= specs_1a
    assert {'154_主线支线与任务目标', '122.24_长线推进与短线推进的关系', '板块45 伏笔与反转', '112.5_终章设计'} <= specs_1b

    # 2) _normalize_sub_arcs MUST NOT silently strip new book-level OR volume-level concrete subplot fields!
    raw_book_subs = [
        {
            'id': 'S1', 'title': '林晚保观察位与补剂名额线', 'volume_span': '第1卷起线并收口',
            'axis_type': '主角短板补强', 'root_and_cast': '陈渡气血不足，班主任林晚私下向教导处争名额',
            'protagonist_gain_and_shift': '陈渡气血破0.8拿到公费补剂申购单',
            'mainline_handoff': '凭公费名额获得主城武馆试训入场门票',
        },
        {
            'id': 'S2', 'title': '老周修船铺拆迁恩义反哺线', 'volume_span': '第1-2卷',
            'axis_type': '活人情感关系', 'root_and_cast': '老周早年垫钱帮陈家修屋顶，如今临近拆迁遭冷库施压',
            'protagonist_gain_and_shift': '陈渡从受照顾的学徒成长为能替老周撑腰保住拆迁补偿的主事者',
            'mainline_handoff': '老周提供的旧船厂检修档案直接牵出第2卷拆船批文黑幕',
        },
        {
            'id': 'S3', 'title': '外海主阵暗伤清查线', 'volume_span': '第3卷起线并收口',
            'axis_type': '核心悬念暗流', 'root_and_cast': '前线武备集体暗伤与主谋毁证',
            'protagonist_gain_and_shift': '陈渡凭修阵实绩获防线调配实权',
            'mainline_handoff': '坐实终局铁证完成全书清算',
        },
    ]
    norm_book_subs = _normalize_sub_arcs(raw_book_subs)
    assert norm_book_subs[0]['volume_span'] == '第1卷起线并收口'
    assert norm_book_subs[0]['axis_type'] == '主角短板补强'
    assert '公费补剂申购单' in norm_book_subs[0]['protagonist_gain_and_shift']
    assert '主城武馆试训' in norm_book_subs[0]['mainline_handoff']

    raw_vol_subs = [{
        'id': 'V1_S1', 'title': '旧港冷库截货线', 'chapter_span': '第3-10章',
        'source_and_cast': '承接大纲S1与韩松借棚私事｜陈渡、老周、韩松｜旧港修船铺',
        'concrete_steps': '韩松借棚被拒→转向武馆分销→陈渡联合沈砚查实批次号',
        'closure_static_changes': '陈渡拿到悬赏奖金与武协备案资历；老周平安拿补偿；线索直指主城批文',
    }]
    norm_vol_subs = _normalize_sub_arcs(raw_vol_subs)
    assert norm_vol_subs[0]['chapter_span'] == '第3-10章'
    assert '承接大纲S1' in norm_vol_subs[0]['source_and_cast']
    assert '悬赏奖金' in norm_vol_subs[0]['closure_static_changes']

    # 3) 1A -> 1B -> plot card persistence retains protagonist_arc_spine & protagonist_emotional_anchor
    contract = {
        'title': '旧港听潮',
        'core_selling_point': '普通高三生凭听声辨伤省药纠偏，靠真手艺打破武道资源壁垒',
        'escalation_ladder': '旧港修船铺立身 → 主城武院破壁 → 外海防线定局',
        'protagonist_arc_spine': '从躲事自保的底层高三生 → 吃亏后学会借公开规则反制 → 终局扛住外海防线的主事骨干（气血/资金/武协话语权三线交错跃升）',
        'protagonist_emotional_anchor': '老周早年垫钱帮陈家修屋顶、林晚硬扛压力保观察位；陈渡成长后护住老周拆迁补偿并撑起寒门武考通道，完成从被护者到扛事者的翻转',
        'protagonist_want': '考入武院并护住身边人',
        'core_conflict_direction': '寒门备考与暗箱资源垄断利益链碰撞',
    }
    pref_1b = format_contract_for_sub1b(contract)
    assert '主角全书弧光蜕变轴' in pref_1b and '主角活人情感锚点' in pref_1b
    merged_book = merge_book_outline_with_contract(contract, {
        'text': '全书围绕陈渡三级跃迁与拆船黑幕清算展开。',
        'consequence': '陈渡晋高阶武者并重立寒门检修与考核通道。',
        'volume_roadmap': [
            {
                'volume_index': 1, 'title': '旧港潮声', 'chapter_span': '第1-40章', 'map_and_tier': '旧港与滨海三中·准武者阶段',
                'opening_deadlock': '气血0.68买不起补剂，复测与拆迁双逼近',
                'core_events_chain': ['修阀触发听声辨伤', '顶住名额削减破0.8', '配合端掉冷库私药线'],
                'protagonist_three_bars': '实力：晋准武者破1.2｜资源：攒足武院首年学费与公费补剂资格｜身份：获滨海武协公开嘉奖与主城推荐名额',
                'volume_subplot_seeds': 'S1 林晚保观察位与补剂名额线（本卷收口）；S2 老周修船铺拆迁恩义反哺线（本卷起线并护住拆迁款）',
                'volume_climax': '当众破1.2晋准武者并撬开主城拆船批文线索',
            },
            {
                'volume_index': 2, 'title': '武院断纹', 'chapter_span': '第41-90章', 'map_and_tier': '主城武院·正式武者阶段',
                'opening_deadlock': '入武院遭世家边缘化并被上游批文方盯防',
                'core_events_chain': ['修高阶滞留武备立威', '顺老周旧档查实批文黑幕'],
                'protagonist_three_bars': '实力：晋正式武者｜资源：掌武备检修分成｜身份：获监查委特聘顾问身份',
                'volume_subplot_seeds': 'S2 老周修船铺拆迁恩义反哺线（本卷凭旧档收口回流主线）',
                'volume_climax': '清掉武协内鬼，主谋遁赴外海防线',
            },
            {
                'volume_index': 3, 'title': '外海听澜', 'chapter_span': '第91-140章', 'map_and_tier': '外海防线·高阶武者阶段',
                'opening_deadlock': '前线武备群体暗伤且兽潮将至',
                'core_events_chain': ['坐实主力武备暗伤', '兽潮总攻临阵破境清算主谋'],
                'protagonist_three_bars': '实力：高阶武者｜资源：防线武备统筹权｜身份：防线检修总执事',
                'volume_subplot_seeds': 'S3 外海主阵暗伤清查线（本卷起线并终局收口）',
                'volume_climax': '守住防线、清算旧案',
            },
        ],
        'sub_arcs': norm_book_subs,
    })
    # Validates cleanly against strict cards._body('plot', ...) schema!
    plot_card_body = _body('plot', {
        'title': merged_book['title'],
        'text': merged_book['text'],
        'conflict': merged_book['conflict'],
        'consequence': merged_book['consequence'],
        'core_selling_point': merged_book['core_selling_point'],
        'escalation_ladder': merged_book['escalation_ladder'],
        'protagonist_arc_spine': merged_book['protagonist_arc_spine'],
        'protagonist_emotional_anchor': merged_book['protagonist_emotional_anchor'],
        'volume_roadmap': merged_book['volume_roadmap'],
        'sub_arcs': merged_book['sub_arcs'],
    })
    assert plot_card_body['protagonist_arc_spine'] and plot_card_body['protagonist_emotional_anchor']

    # 4) Volume-targeted 3A handoff highlights ONLY current volume's tasks/subplots & fences future volumes!
    b3a_v1 = compile_sub3a_briefing({'volume_index': 1, 'book_outline': merged_book})
    assert '### ★ 本卷（第 1 卷）大纲硬交接包' in b3a_v1
    assert '全书核心卖点（本卷不可跑偏）：普通高三生凭听声辨伤省药纠偏' in b3a_v1
    assert '立项的转折与节奏构想：旧港修船铺立身' in b3a_v1
    assert '主角全书弧光蜕变轴' in b3a_v1 and '主角活人情感锚点' in b3a_v1
    assert '实力：晋准武者破1.2' in b3a_v1
    assert '【支线·林晚保观察位与补剂名额线（S1）】' in b3a_v1
    assert '【支线·老周修船铺拆迁恩义反哺线（S2）】' in b3a_v1
    # S3 belongs ONLY to Vol 3 -> must be fenced as other-volume subplot, NOT mixed into Vol 1's active list!
    assert '归属他卷的大纲支线（本卷勿提前消耗）：「外海主阵暗伤清查线」' in b3a_v1
    assert '【支线·外海主阵暗伤清查线（S3）】' not in b3a_v1

    b3a_v2 = '\n'.join(_render_book_outline_prose(merged_book, focus='volume', volume_index=2))
    assert '### ★ 本卷（第 2 卷）大纲硬交接包' in b3a_v2
    assert '实力：晋正式武者' in b3a_v2
    assert '【支线·老周修船铺拆迁恩义反哺线（S2）】' in b3a_v2
    assert '前卷来源参考（已完成，仅作因果承接）：' in b3a_v2
    assert '归属他卷的大纲支线（本卷勿提前消耗）' in b3a_v2
    assert '「林晚保观察位与补剂名额线」' in b3a_v2 and '「外海主阵暗伤清查线」' in b3a_v2
    assert '【支线·林晚保观察位与补剂名额线（S1）】' not in b3a_v2


def test_length_scale_selling_point_and_genre_adaptive_bagu_pipeline() -> None:
    """Verify full-chain length budgets, core selling-point anchors, genre-isolated Bagu methods,
    Step 5 prose isolation, and operational_cards metadata cleanup."""
    from nw.context.stage_briefings import compile_plan_briefing
    from nw.operational_cards import STEP_ARTIFACT_CONTRACTS, _LIBRARY_DOGMA_TOKENS
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_length_scale_block,
        render_scoped_characters_for_stage,
    )
    from nw.substep_pipeline import (
        compile_sub1a_briefing,
        compile_sub2b_briefing,
        compile_sub2c_briefing,
        compile_sub3a_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
        compile_sub4b_briefing,
    )

    # 1) operational_cards.py cleanup
    assert '三层压抑' not in _LIBRARY_DOGMA_TOKENS
    assert '3u' in STEP_ARTIFACT_CONTRACTS
    assert '1–5 章' in STEP_ARTIFACT_CONTRACTS['3b']['title']

    book_outline = {
        'title': '旧港听潮',
        'core_selling_point': '寒门高三生凭听声辨暗伤省药破壁，用真手艺掀开外海武备贪腐链',
        'reader_promise': '每一步破局靠实打实听声眼力与公开规则撬动阶层待遇提升',
        'protagonist_payoff_dna': '先查实后出手、以小博大靠手艺与规则翻盘',
        'protagonist_emotional_anchor': '老周早年垫钱修屋顶、林晚硬扛保名额；陈渡成势后护住旧港街坊完成身份翻转',
        'no_easy_exit': '用异能过频会伤及听觉与经络，不用则过不了两周预审线',
        'volume_roadmap': [
            {'volume_index': 1, 'title': '旧港潮声', 'chapter_span': '第1-45章', 'opening_deadlock': '气血0.68买不起补剂'},
            {'volume_index': 2, 'title': '武院断纹', 'chapter_span': '第46-95章', 'opening_deadlock': '入武院遭世家封锁'},
        ],
    }
    gaowu_prefs = {
        'channel': 'male',
        'genre_ids': ['GENRE_DUSHI'],
        'length_mode': 'tiered',
        'target_words': 1_000_000,
        'combo_profile': {
            'channel': 'male', 'channel_name': '男频', 'label': '都市高武·重生逆袭',
            'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU'], 'tropes': ['TR_CHONGSHENG'],
            'trope_names': ['重生流'],
        },
    }
    base_payload = {
        'book_outline': book_outline,
        'wizard_preferences': gaowu_prefs,
        'project_card_reference': {'card': {'title': '旧港听潮', 'combo_profile': gaowu_prefs['combo_profile'], 'length_preferences': {'target_words': 1_000_000}}},
    }

    # 2) Length scale flows across 1A -> 1B -> 3A -> 3U -> 3B -> 3C (plus micro_short check)
    b1a = compile_sub1a_briefing(base_payload)
    b1b = compile_plan_briefing('book_outline', base_payload)
    b3a = compile_sub3a_briefing({**base_payload, 'volume_index': 1})
    b3u_open = compile_sub3u_unit_briefing({**base_payload, 'volume_index': 1, 'start_chapter': 1, 'end_chapter': 5}, {'title': '旧港潮声'})
    b3u_mid = compile_sub3u_unit_briefing({**base_payload, 'volume_index': 1, 'start_chapter': 6, 'end_chapter': 10}, {'title': '旧港潮声'})
    b3u_v2 = compile_sub3u_unit_briefing({**base_payload, 'volume_index': 2, 'start_chapter': 1, 'end_chapter': 5}, {'title': '武院断纹'})
    b3b = compile_sub3b_briefing({**base_payload, 'volume_index': 1}, {'title': '旧港潮声'})
    b3c = compile_sub3c_rolling_briefing({**base_payload, 'volume_index': 1, 'start_chapter': 6, 'end_chapter': 10, 'volume_title': '旧港潮声', 'volume_goal': '过预审'})

    for label, txt in (('1A', b1a), ('1B', b1b), ('3A', b3a), ('3U', b3u_open), ('3B', b3b), ('3C', b3c)):
        assert '本步篇幅体量与容量标尺' in txt, f'{label} missing length scale'
        assert '2,200–3,500 字' in txt, f'{label} missing resolved chapter word budget'
    assert '100 万字' in b1a and '6–8 卷' in b1b and '第1-45章' in b3a
    assert '共 5 章' in b3u_open and '14,000 字' in b3u_open

    short_len = render_length_scale_block({'wizard_preferences': {'length_mode': 'micro_short', 'target_words': 15_000}}, stage='1a')
    assert '1,800–3,200 字' in short_len and '短篇快节拍' in short_len

    # 3) Core selling point anchor flows across 2B -> 2C -> 3U -> 3B -> 3C -> 4B
    b2b = compile_sub2b_briefing(base_payload, [])
    b2c = compile_sub2c_briefing(base_payload, [], [{'id': 'char_1', 'name': '陈渡', 'role': '高三生'}])
    b4b = compile_sub4b_briefing({
        **base_payload,
        'chapter_index': 1,
        'current_detailed_chapter': {
            'chapter_index': 1, 'title': '暗裂回响',
            'event_chain': [{'who_and_where': '陈渡｜修船铺', 'action': '验旧阀', 'static_change': '老周信任加深'}],
        },
        'character_cards': [{'id': 'char_1', 'name': '陈渡', 'role': '高三生'}],
        'world_cards': [],
    })
    for label, txt in (('2B', b2b), ('2C', b2c), ('3U', b3u_open), ('3B', b3b), ('3C', b3c), ('4B', b4b)):
        assert '本书核心看点锚点' in txt, f'{label} missing selling point anchor'
        assert '寒门高三生凭听声辨暗伤省药破壁' in txt, f'{label} missing selling point content'
    assert '老周早年垫钱修屋顶' in b3u_open  # compact=False in 3U includes emotional anchor

    # 4) Upgrade-payoff Bagu split + conditional Golden Three Chapters (Vol 1 Ch1-3 ONLY!)
    assert '构想开发' in b1a and '长篇发展' in b1b and '三条错峰进度条' not in b1a
    assert '人物交集' in b2c and '尚未发生的相遇' in b2c
    assert '本卷经历' in b3a and '认识的改变' in b3a
    assert '分配经过' in b3u_open and '黄金三章骨架' not in b3u_open
    assert '单元明线四拍' not in b3u_open and '乾卦六拍' not in b3u_open
    assert '黄金三章骨架' not in b3u_mid and '人物弧光即刻启动' not in b3u_mid
    assert '黄金三章骨架' not in b3u_v2 and '人物弧光即刻启动' not in b3u_v2
    assert '取舍' in b3b and '黄金三章逐章对位' not in b3b
    assert '取舍' in b3c and '黄金三章逐章对位' not in b3c

    # 2C attitude_evolution_stages surfaces cleanly to downstream character briefings
    char_rendered = render_scoped_characters_for_stage([{
        'id': 'char_master', 'name': '周教头', 'role': '武馆教头',
        'asymmetric_relations': [{
            'target_id': 'char_1', 'target_name': '陈渡',
            'surface_attitude': '公事公办', 'true_attitude': '暂当普通学员',
            'attitude_evolution_stages': '无视→留意→正视→欣赏→栽培→倚重→视为接班人',
        }],
    }])
    assert '态度演进:无视→留意→正视→欣赏→栽培→倚重→视为接班人' in char_rendered

    # 5) Strict genre isolation: romance / mystery / slice-of-life NEVER get battle/face-slap Bagu!
    romance_payload = {
        'wizard_preferences': {'channel': 'female', 'genre_ids': ['GENRE_XIANDAI_YANQING'], 'combo_profile': {'channel': 'female', 'channel_name': '女频', 'label': '现代言情·先婚后爱', 'main_type': 'AT_YANQING'}},
    }
    mystery_payload = {
        'wizard_preferences': {'genre_ids': ['GENRE_XUANYI'], 'combo_profile': {'label': '都市悬疑·刑侦探案', 'main_type': 'AT_XUANYI'}},
    }
    slice_payload = {
        'wizard_preferences': {'genre_ids': ['GENRE_XIANSHI'], 'combo_profile': {'label': '古代种田·美食经营', 'main_type': 'AT_ZHONGTIAN'}},
    }
    rom_1a = render_bagu_structure_method(romance_payload, stage='1a')
    rom_3u = render_bagu_structure_method(romance_payload, stage='3u', volume_index=1, start_chapter=1)
    assert '两人的相处' in rom_1a and '分配经过' in rom_3u
    assert '克制角色情感渐进释放' not in rom_3u
    assert '越阶升级' not in rom_3u and '压 → 忍 → 杀' not in rom_3u and '菲希特曲线' not in rom_3u

    mys_1a = render_bagu_structure_method(mystery_payload, stage='1a')
    mys_3a = render_bagu_structure_method(mystery_payload, stage='3a', volume_index=1)
    mys_3u = render_bagu_structure_method(mystery_payload, stage='3u', volume_index=1, start_chapter=6)
    assert '疑问' in mys_1a and '本卷经历' in mys_3a and '分配经过' in mys_3u
    assert '越阶升级' not in mys_3u and '黄金三章' not in mys_3u and '克制角色情感渐进释放' not in mys_3u

    slc_1a = render_bagu_structure_method(slice_payload, stage='1a')
    slc_3u = render_bagu_structure_method(slice_payload, stage='3u', volume_index=1, start_chapter=6)
    assert '日常的事' in slc_1a and '分配经过' in slc_3u
    assert '越阶升级' not in slc_3u and '克制角色情感渐进释放' not in slc_3u

    # 4A distinguishes attendance from contact. 4B explains the terms and outcome of an exchange.
    from nw.outline_refinement import collect_continuing_volume_sub_arcs
    from nw.substep_pipeline import (
        SUB3B_VOLUME_PACING_PROMPT,
        SUB3C_ROLLING_CHAPTERS_PROMPT,
        SUB3U_UNIT_CRAFT_PROMPT,
        SUB4A_DIRECTOR_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
    )
    assert '独处时只有主角' in SUB4A_DIRECTOR_PROMPT and '实际在场的人物ID' in SUB4A_DIRECTOR_PROMPT
    assert '场外/提及' in SUB4A_DIRECTOR_PROMPT
    assert '按自身处境作答' in SUB4B_SYNOPSIS_ADDENDUM and '实质内容与回应' in SUB4B_SYNOPSIS_ADDENDUM
    assert '尚未分配的章号' in SUB3U_UNIT_CRAFT_PROMPT and '事情可以延续到下一批' in SUB3U_UNIT_CRAFT_PROMPT
    assert '独处时' in SUB3B_VOLUME_PACING_PROMPT and '长事件可以在本章停在半途' in SUB3B_VOLUME_PACING_PROMPT
    assert '独处时' in SUB3C_ROLLING_CHAPTERS_PROMPT and '长事件可以在本章停在半途' in SUB3C_ROLLING_CHAPTERS_PROMPT
    assert '原来不值得' in b1a and '克制角色情感渐进释放' not in b3u_open and '菲希特曲线' not in b3a

    # Cross-volume continuing subplots auto-carry from Vol 1 -> Vol 2 3A (excluding closed Vol 1 arcs!)
    vol1_cards = [{
        'kind': 'volume', 'card_id': 'volume_1',
        'body': {
            'sub_arcs': [
                {'id': 'A1', 'title': '林晚争名额线', 'status': '收束', 'volume_outcome': '保住公费体测名额并收束'},
                {'id': 'A2', 'title': '冷库私药与上游批文线', 'status': '跨卷延续', 'source_and_cast': '韩松、沈砚', 'volume_outcome': '韩松落网但上游拆船批文主谋转入第2卷'},
            ],
        },
    }]
    cont_v2 = collect_continuing_volume_sub_arcs(vol1_cards, current_volume_index=2)
    assert len(cont_v2) == 1 and cont_v2[0]['id'] == 'A2' and cont_v2[0]['from_volume'] == 1
    b3a_v2_cont = compile_sub3a_briefing({**base_payload, 'volume_index': 2, 'continuing_prev_volume_sub_arcs': cont_v2})
    assert '前卷未完续接支线' in b3a_v2_cont
    assert '来自第1卷·冷库私药与上游批文线' in b3a_v2_cont
    assert '林晚争名额线' not in b3a_v2_cont

    # 6) Step 5 prose briefing stays 100% pure (zero selling-point slogans or Bagu templates!)
    step5_briefing = compile_writer_briefing({
        'items': [
            {
                'source': 'scene:chapter_1',
                'text': json.dumps({
                    'title': '暗裂回响',
                    'opening_static_state': '陈渡在修船铺清理退役艇旧件。',
                    'chapter_script': [{
                        'where_and_when': '晚间·旧港修船铺',
                        'steps': [{'who_and_where': '陈渡、老周｜前屋', 'action_and_response': '陈渡指认铜阀暗裂并核实。', 'static_change': '老周放下怀疑。'}],
                    }],
                }, ensure_ascii=False),
            },
            {'source': 'card:plot:book_outline', 'text': json.dumps(book_outline, ensure_ascii=False)},
            {'source': 'card:character:char_1', 'text': json.dumps({'name': '陈渡', 'role': '高三生'}, ensure_ascii=False)},
        ],
    })
    assert '本书核心看点锚点' not in step5_briefing
    assert '单元明线四拍' not in step5_briefing
    assert '黄金三章' not in step5_briefing
    assert '寒门高三生凭听声辨暗伤省药破壁' not in step5_briefing


def test_static_3b_to_dynamic_4b_to_literary_5b_split_and_untruncated_handoff() -> None:
    """Only prose stages a scene. Preserve every event in existing structured outlines."""
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS, select_5b_specs_for_scene
    from nw.substep_pipeline import (
        SUB3B_VOLUME_PACING_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
        normalize_chapter_card,
        validate_chapter_script_valve,
    )

    keys_4b = [k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['4B']]
    keys_5b = [k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['5B']]
    for req in ('115.2_地理空间与剧情关系', '板块46 场景结构#场景内部因果链', '116.6_信息释放时机控制'):
        assert req in keys_4b
    for prose_method in ('127.9_设计转化为对话的操作规则', '板块146 人格外化表现', '145_五节点链条'):
        assert prose_method not in keys_4b
    for lit in ('127.15_设计应用的创造性发挥规则', '127.10_设计转化为动作描写的操作规则', '127.11_设计转化为环境描写的操作规则'):
        assert lit in keys_5b

    assert '现场动作、对白、即时心理及环境描写留到正文' in SUB3B_VOLUME_PACING_PROMPT
    assert 'stage_snapshot' in SUB4B_SYNOPSIS_ADDENDUM
    assert 'action_and_dialogue' in SUB4B_SYNOPSIS_ADDENDUM and 'pov_mind_and_reactions' in SUB4B_SYNOPSIS_ADDENDUM
    assert '只在正文创作' in SUB4B_SYNOPSIS_ADDENDUM and '改判的依据' in SUB4B_SYNOPSIS_ADDENDUM
    assert '现场动态排演' not in SUB4B_SYNOPSIS_ADDENDUM

    # 3) Dynamic 4B card passes validation, normalizes losslessly, routes 5B specs, and compiles untruncated into Step 5
    dyn_card = {
        'title': '雨夜借棚',
        'opening_static_state': '晚九点，旧港修船铺前屋卷闸门半拉，陈渡正在拆洗退役艇压舱阀。',
        'chapter_script': [{
            'where_and_when': '晚九点·旧港修船铺前屋（主视角：陈渡）',
            'stage_snapshot': '卷闸门半拉挡住斜雨，工作台摆着拆开半截的退役艇铜压舱阀和扳手，里间后棚紧贴三号冷库外墙。',
            'skip_before': '放学赶回旧港的路程一句带过',
            'steps': [
                {
                    'who': '韩松、老周、陈渡',
                    'action_and_dialogue': '韩松进门先抛翻倍租金试探借用后棚存放周转箱；老周按拆迁验收红线直接婉拒，不接高价诱饵；韩松改口套话打听后棚空置情况。',
                    'pov_mind_and_reactions': '陈渡低头递扳手时注意到韩松眼神往后棚门缝扫，心下起疑；老周手里账本合得干脆，态度客气却半步不松。',
                    'static_change': '借棚提议当面落空，韩松停在门槛旁仍未立刻离开。',
                },
                {
                    'who': '陈渡',
                    'action_and_dialogue': '陈渡借起身扶铁箱的动作贴近半步，催动听声辨伤听出箱内瓶体受力回响与退役艇铜压舱阀完全同频；连听两息后耳膜发闷逼停，随即装作若无其事退回工作台。',
                    'pov_mind_and_reactions': '陈渡瞬间把冷库夜车与退役艇旧件连成一线，压住警觉决定绝不露口风；韩松见他埋头干活未生丝毫戒心，道别离去。',
                    'static_change': '陈渡坐实冷库私货与退役艇旧件同源并摸清耳鸣负荷边界；韩松离场转向武馆渠道。',
                },
            ],
            'ending_static_state': '韩松离去，陈渡手里攥着记下编号的皱纸，准备独自练桩核对气血变化。',
        }],
    }
    assert validate_chapter_script_valve(dyn_card) == []
    norm = normalize_chapter_card(dyn_card)
    sc0 = norm['chapter_script'][0]
    assert sc0['stage_snapshot'].startswith('卷闸门半拉挡住斜雨')
    assert sc0['steps'][0]['who'] == '韩松、老周、陈渡'
    assert '翻倍租金试探' in sc0['steps'][0]['action_and_dialogue']
    assert '账本合得干脆' in sc0['steps'][0]['pov_mind_and_reactions']

    # select_5b_specs_for_scene reads dynamic steps cleanly and returns 3 valid literary specs
    picked_5b = select_5b_specs_for_scene(norm, limit=3)
    assert len(picked_5b) == 3

    wb = compile_writer_briefing({
        'items': [
            {'source': 'scene:chapter_2', 'text': json.dumps(norm, ensure_ascii=False)},
            {'source': 'card:character:char_1', 'text': json.dumps({'name': '陈渡', 'role': '高三学生'}, ensure_ascii=False)},
        ],
    })
    assert '本段相关条件：卷闸门半拉挡住斜雨' in wb
    assert '1. 【韩松、老周、陈渡】韩松进门先抛翻倍租金试探借用后棚存放周转箱' in wb
    assert '人物判断依据与信息变化：陈渡低头递扳手时注意到韩松眼神往后棚门缝扫' in wb
    assert '结果：陈渡坐实冷库私货与退役艇旧件同源并摸清耳鸣负荷边界' in wb


def test_major_event_design_step1_toolbox_subplot_windowing_and_3c_6b_closure(tmp_path: Path) -> None:
    """Verify 6-element concrete major-event design (1B/3A), expanded 1B/2A/2B/3A materials,
    Step-1 library.db toolbox + craft_dimension fix, 3-bucket subplot windowing,
    3U L2 cast + operational card mount, 3C villain clock mount, and 6B subplot closure."""
    from nw.card_updater import apply_post_acceptance_card_updates
    from nw.cards import read_card, save_card
    from nw.context.stage_briefings import _render_book_outline_prose, compile_plan_briefing
    from nw.models import Run
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS
    from nw.outline_refinement import render_static_facts_and_subplots_block
    from nw.store import Store, now
    from nw.story_models import CardRef, StateDelta
    from nw.substep_pipeline import (
        SUB1B_OUTLINE_ADDENDUM,
        SUB3A_VOLUME_STORY_PROMPT,
        SUB3C_ROLLING_CHAPTERS_PROMPT,
        build_adaptive_craft_toolbox,
        compile_sub1a_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
    )

    # 1) Expanded explicit material specs for 1B(20)/2A(6)/2B(12)/3A(16) + 6-element major-event rules
    assert '112.5_终章设计' in dict(STEP_EXPLICIT_MATERIAL_SPECS['1B'])
    assert '31.2_地理结构' in dict(STEP_EXPLICIT_MATERIAL_SPECS['2A'])
    assert '121.15_配角工具化检查' in dict(STEP_EXPLICIT_MATERIAL_SPECS['2B'])
    assert '154_主线支线与任务目标' in dict(STEP_EXPLICIT_MATERIAL_SPECS['3A'])
    assert '20.2_自动运转事件' in {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['1B']}
    assert '23.2_暗线循环' in dict(STEP_EXPLICIT_MATERIAL_SPECS['2A'])
    assert '1.6_反派_对立角色' in {k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['2B']}
    assert '板块45 伏笔与反转' in dict(STEP_EXPLICIT_MATERIAL_SPECS['3A'])
    assert 'world_macro_trigger' in SUB1B_OUTLINE_ADDENDUM and '6 要素' in SUB1B_OUTLINE_ADDENDUM
    assert '迫不得已' in SUB1B_OUTLINE_ADDENDUM and '主动选择' in SUB1B_OUTLINE_ADDENDUM
    assert 'chapter_slots' in SUB3A_VOLUME_STORY_PROMPT and '经过分到本卷相应章节' in SUB3A_VOLUME_STORY_PROMPT
    assert 'closed_sub_arc_ids' in SUB3C_ROLLING_CHAPTERS_PROMPT

    # 2) Step-1 library.db adaptive craft toolbox (verifying craft_dimension SQL fix) + 1A/1B briefing render
    sample_tb = [{
        'title': '计划意外因果链与势力掣肘伏笔网',
        'use_when': '设计全书大事件与跨卷势力推演时',
        'pattern': '主角按理性做出计划，但被第三方势力暗中掣肘触发意外，迫使主角付出筹码改道破局。',
    }]
    lib_db = Path(r'D:\搭建\07_新框架_v0\workspace\library\library.db')
    if lib_db.exists():
        real_step1_tb = build_adaptive_craft_toolbox(
            lib_db, ['GENRE_DUSHI'], limit=4, dimensions=['plot_turn_design', 'payoff_chain'], target_step='book_outline',
        )
        assert real_step1_tb and any('计划意外' in c['title'] or '换地图' in c['title'] or c['pattern'] for c in real_step1_tb)
        sample_tb = real_step1_tb
    b1a = compile_sub1a_briefing({'brief': {'text': '旧港少年破局'}, 'adaptive_craft_toolbox': sample_tb})
    b1b = compile_plan_briefing('book_outline', {'brief': {'text': '旧港少年破局'}, 'adaptive_craft_toolbox': sample_tb})
    assert sample_tb[0]['title'] not in b1a  # Full-book plotting techniques belong to 1B.
    assert '长篇发展' in b1b and '大事与支线' in b1b

    # 3) _render_book_outline_prose surfaces world_macro_trigger & untruncated 6-element core_events_chain
    long_ev = (
        '事件1【旧港清退与武考预审双压】：镇海武协压缩寒门公费名额且冷库老板韩松趁拆迁强压老周交棚，'
        '陈渡被迫卷入并在旧港修船铺当众用听声辨伤点破退役艇铜阀暗裂，自损耳膜换取老周与巡检队信任，'
        '反杀识破货箱私药来源，气血破0.8并拿到主城复测公费凭证，老周铺面保住而幕后批文链浮出水面。'
    )
    rendered_v1 = '\n'.join(_render_book_outline_prose({
        'title': '旧港听潮',
        'volume_roadmap': [{
            'volume_index': 1,
            'title': '旧港潮声',
            'chapter_span': '第1-40章',
            'world_macro_trigger': '滨海旧港区限期拆迁清查叠加武协收紧寒门公费预审配额',
            'opening_deadlock': '气血0.68且补剂断供',
            'core_events_chain': [long_ev],
            'volume_climax': '当众破1.2晋准武者并撬出主城批文链',
        }],
    }, focus='volume', volume_index=1))
    assert '外部世界大变局:滨海旧港区限期拆迁清查叠加武协收紧寒门公费预审配额' in rendered_v1
    assert '幕后批文链浮出水面' in rendered_v1  # preserved without 90-char truncation!

    # 4) 3-bucket subplot windowing in render_static_facts_and_subplots_block + 3B(end_chapter=5)
    sub_arcs = [
        {'id': 'V1_S0', 'title': '旧阀试水线', 'chapter_span': '第1-2章', 'status': '已收束（第2章）', 'actual_outcome': '陈渡摸清听声负荷上限'},
        {'id': 'V1_S1', 'title': '林晚保名额线', 'chapter_span': '第1-5章', 'source_and_cast': '林晚、陈渡｜滨海三中', 'closure_static_changes': '拿到公费复测名额'},
        {'id': 'V1_S2', 'title': '冷库夜车截货线', 'chapter_span': '第15-22章', 'source_and_cast': '韩松、沈砚｜旧港冷库', 'closure_static_changes': '端掉旧港分销窝点'},
    ]
    part_1_5 = render_static_facts_and_subplots_block({'volume_sub_arcs': sub_arcs}, chapter_index=1, end_chapter=5)
    assert '当前窗口活跃支线' in part_1_5 and '林晚保名额线' in part_1_5
    assert '后续窗口支线（未到区间，本批勿提前抢演消耗）' in part_1_5 and '冷库夜车截货线' in part_1_5
    assert '已收束支线（仅作前情背景结果，严禁重演）' in part_1_5 and '旧阀试水线' in part_1_5
    # Verify order: active comes before future and closed, and V1_S2 is NOT inside active section
    idx_future = part_1_5.index('后续窗口支线')
    idx_closed = part_1_5.index('已收束支线')
    assert part_1_5.index('林晚保名额线') < idx_future < part_1_5.index('冷库夜车截货线') < idx_closed < part_1_5.index('旧阀试水线')

    b3b_win = compile_sub3b_briefing(
        {'volume_index': 1, 'volume_sub_arcs': sub_arcs},
        {'title': '旧港潮声', 'goal': '过预审'},
    )
    assert '后续窗口支线（未到区间，本批勿提前抢演消耗）' in b3b_win and '冷库夜车截货线' in b3b_win

    # 5) 3U mounts volume_l2_cast + 3u operational card; 3C mounts 2C villain/NPC clock + rolling window partitioning
    clock_worlds = [
        {'id': 'world_villain_schemes', 'title': '反派后台暗算钟', 'rule': '韩松每隔五日经三号冷库转移一批问题补剂并向上游交账'},
        {'id': 'world_independent_subplots', 'title': '场外配角各自奔忙', 'rule': '沈砚暗中核对旧港区近三年退役艇拆解批号'},
    ]
    b3u_l2 = compile_sub3u_unit_briefing(
        {
            'volume_index': 1, 'start_chapter': 6, 'end_chapter': 10,
            'volume_l2_cast': [{'id': 'l2_v1_1', 'name': '钱管事', 'role': '冷库记账员', 'first_appear_chapter': 6}],
            'volume_sub_arcs': sub_arcs,
        },
        {'title': '旧港潮声', 'goal': '破冷库线'},
    )
    assert '钱管事' in b3u_l2 and '需要补充的章号' in b3u_l2

    b3c_clk = compile_sub3c_rolling_briefing({
        'volume_index': 1, 'start_chapter': 6, 'end_chapter': 10,
        'volume_title': '旧港潮声', 'volume_goal': '破冷库线',
        'world_cards': clock_worlds,
        'volume_sub_arcs': sub_arcs,
    })
    assert '反派后台暗算' in b3c_clk and '韩松每隔五日经三号冷库转移一批问题补剂' in b3c_clk
    assert '沈砚暗中核对旧港区近三年退役艇拆解批号' in b3c_clk
    assert '后续窗口支线（未到区间，本批勿提前抢演消耗）' in b3c_clk

    # 6) Step 6B (apply_post_acceptance_card_updates) auto-marks closed volume sub_arcs while keeping continuing arcs open
    with Store(tmp_path / 'step6b_subarc_closure', create=True, test_mode=True) as store:
        store.init_project('旧港听潮')
        vol_ref = save_card(store, {
            'card_id': 'volume_1', 'kind': 'volume', 'origin': 'model',
            'body': {
                'title': '旧港潮声',
                'goal': '过预审并查实冷库私药线',
                'turn': '当众破1.2晋准武者',
                'sub_arcs': [
                    {'id': 'V1_S1', 'title': '林晚保名额线', 'chapter_span': '第1-5章', 'status': '进行中'},
                    {'id': 'V1_S2', 'title': '冷库夜车截货线', 'chapter_span': '第6-18章', 'status': '进行中'},
                ],
            },
        }, None)
        ch_ref = save_card(store, {
            'card_id': 'chapter_5', 'kind': 'chapter', 'origin': 'model',
            'body': {
                'title': '复测过关',
                'goal': '通过预审复测',
                'consequence': '拿到公费复测凭证',
                'updated_at_chapter': 5,
            },
        }, None)
        ch5 = store.add_chapter(5, '复测过关')
        sc5 = store.add_scene(ch5.id, 1, json.dumps({'goal': '过预审'}, ensure_ascii=False))
        run5 = store.add_run(Run(
            id='run_5_1', scene_id=sc5.id, kind='write',
            provider='fake', model='fake-v1',
            params_json='{}', input_snapshot_json='{}', context_package_json='{}',
            output_text='', finish_reason='complete',
            usage_json='{}', started_at=now(), ended_at=now(),
        ))
        dr5 = store.add_draft(sc5.id, '陈渡气血实测0.82过关，拿到公费复测凭证。', 'complete', run5.id)
        snapshot = {
            'branch_id': 'main',
            'settings': [
                {'card_id': vol_ref.card_id, 'version': vol_ref.version, 'decision_id': 'dec_v1'},
                {'card_id': ch_ref.card_id, 'version': ch_ref.version, 'decision_id': 'dec_c5'},
            ],
        }
        delta = StateDelta(
            id='d_5_1', branch_id='main', base_revision=0, draft_id=dr5.id, manifest_id='m_5_1',
            operations=[
                {'op': 'set', 'entity_id': '__CHAPTER_SUMMARY__', 'predicate': 'chapter_summary',
                 'new_value': '第5章林晚保名额线已收束，陈渡气血过0.8拿到公费复测凭证；冷库夜车截货线跨卷延续待续。'},
                {'op': 'set', 'entity_id': 'V1_S1', 'predicate': 'subplot_status',
                 'new_value': '林晚保名额线已收束并拿到公费复测凭证'},
            ],
            findings=[], sha256='0' * 64,
        )
        updates = apply_post_acceptance_card_updates(store, snapshot, {sc5.id: delta})
        vol_upd = next((u for u in updates if u['card_id'] == 'volume_1'), None)
        assert vol_upd is not None
        updated_vol = read_card(store, CardRef('volume_1', vol_upd['new_version']))
        subs_after = {s['id']: s for s in updated_vol['body']['sub_arcs']}
        assert '已收束（第5章）' in subs_after['V1_S1']['status']
        assert subs_after['V1_S1']['closed_at_chapter'] == 5
        assert '公费复测凭证' in subs_after['V1_S1']['actual_outcome']
        assert subs_after['V1_S2']['status'] == '进行中'


def test_plan_a_2d_calibration_4b_step5_6a_bridge_vol2_chapter_numbers_and_6b_clocks(tmp_path: Path) -> None:
    """End-to-end verification of all 5 Plan-A full-pipeline fixes:
    1. Step 2D real-card calibration preserves 1A/1B locks and passes strict plot card schema.
    2. New 4B dynamic script (`stage_snapshot` + `steps`) bridges cleanly into Step 5, Step 6A review/revise,
       director_lens performer refs, and outline_copy_guard.
    3. Vol 2+ 3B uses true start_chapter/end_chapter (e.g. 41-45), fences future subplots, and mounts active_promises.
    4. Step 6B `_compact_delta_context` preserves open sub_arcs & ongoing_affairs; `card_updater` updates
       ongoing_affairs AND auto-ticks 2C villain/NPC clock cards from `offscreen_clock_tick`; clock renderer shows live `current_state`.
    5. Step 4A/4B fence future subplots (`end_chapter=ch_idx`) and 4B leaves acting details to the writer.
    """
    from nw.card_updater import apply_post_acceptance_card_updates
    from nw.cards import _body, read_card, save_card
    from nw.context.stage_briefings import (
        _render_villain_and_npc_clock_section,
        compile_review_or_revise_briefing,
        editor_chapter_source_text,
    )
    from nw.context.story import _extract_script_prose_blob, _is_directed_script
    from nw.director_lens import scene_performer_refs
    from nw.models import Run
    from nw.outline_copy_guard import check_outline_copy, extract_outline_text_from_scene_card
    from nw.store import Store, now
    from nw.story_extract import _compact_delta_context
    from nw.story_models import CardRef, StateDelta
    from nw.substep_pipeline import (
        apply_sub2d_book_outline_calibration,
        compile_sub2d_briefing,
        compile_sub3b_briefing,
        compile_sub4a_briefing,
        compile_sub4b_briefing,
    )

    # 1) Step 2D real-card calibration briefing + merge + strict cards._body('plot', ...) validation
    raw_book = {
        'title': '旧港听潮',
        'text': '全书围绕陈渡三级跃迁与拆船黑幕清算展开。',
        'conflict': '寒门备考与暗箱利益链冲突',
        'consequence': '终局清算旧案',
        'core_selling_point': '听声辨暗伤省药破壁',
        'reader_promise': '靠真手艺与公开规则打破阶层封锁',
        'ending_tone': '热血实利收官',
        'volume_roadmap': [{'volume_index': 1, 'title': '旧港潮声', 'opening_deadlock': '草稿死结'}],
    }
    worlds_2a = [{
        'id': 'world_1', 'title': '旧港修船区与武协考核', 'rule': '预审线0.8', 'locations': '旧港修船铺、三号冷库',
        'world_autonomous_events': '月底旧港区限期拆迁断电',
        'secrets': [{'title': '退役艇私药真相', 'truth': '三号冷库箱内实为军用淬体残液', 'visible_signs': '铜阀同频回响', 'unlock_chapter': 15}],
    }]
    chars_2b = [
        {'id': 'char_1', 'name': '陈渡', 'role': '高三学生', 'want': '过预审'},
        {'id': 'char_4', 'name': '韩松', 'role': '三号冷库调度', 'want': '停电前清仓套现', 'ongoing_affairs': '找外棚转移货箱'},
    ]
    sub2c = {
        'villain_schemes': [{'title': '停电前清仓转移私药', 'mastermind_name': '韩松', 'motive_and_obsession': '怕拆迁暴露套现走人', 'trigger_window': '卷一前段'}],
        'npc_autonomous_events': [{'title': '沈砚摸排冷库夜车', 'actors': ['沈砚'], 'offscreen_actions': '核对近三年拆船单据', 'convergence_impact': '第2章进铺追问旧件'}],
    }
    b2d = compile_sub2d_briefing({'book_outline': raw_book}, worlds_2a, chars_2b, sub2c)
    assert '旧港修船铺、三号冷库' in b2d and '军用淬体残液' in b2d
    assert '停电前清仓转移私药' in b2d and '沈砚摸排冷库夜车' in b2d
    cal_book = apply_sub2d_book_outline_calibration(raw_book, {
        'volume_roadmap': [{
            'volume_index': 1, 'title': '旧港潮声', 'chapter_span': '第1-40章',
            'world_macro_trigger': '月底旧港区限期拆迁断电叠加武协收紧名额',
            'core_events_chain': ['修船铺听声察觉韩松货箱与退役艇铜阀同频，遭沈砚摸排入局'],
        }],
        'sub_arcs': [{'id': 'S1', 'title': '韩松冷库清仓线', 'volume_span': '第1卷', 'root_and_cast': '韩松、沈砚｜旧港冷库'}],
        'calibration_notes': '已全部绑定真实世界卡与反派阴谋链',
    })
    assert cal_book['title'] == '旧港听潮' and cal_book['core_selling_point'] == '听声辨暗伤省药破壁'
    assert cal_book['ending_tone'] == '热血实利收官'
    validated_plot = _body('plot', cal_book)
    assert validated_plot['calibration_notes'] == '已全部绑定真实世界卡与反派阴谋链'

    # 2) New 4B dynamic script bridges cleanly into Step 5, director_lens, Step 6A review/revise, and outline_copy_guard
    new_4b_scene = {
        'title': '雨夜借棚',
        'pov': 'char_1',
        'characters': ['char_1', 'char_2'],
        'opening_static_state': '晚九点，陈渡在修船铺清理退役艇铜压舱阀。',
        'chapter_script': [{
            'where_and_when': '晚九点·旧港修船铺前屋',
            'stage_snapshot': '卷闸门半拉挡住斜雨，工作台摆着退役艇铜压舱阀和扳手。',
            'skip_before': '放学赶路一句带过',
            'steps': [{
                'who': '韩松、老周、陈渡',
                'action_and_dialogue': '韩松进门抛翻倍租金试探借后棚存放周转箱，老周按拆迁验收红线当面婉拒不接诱饵。',
                'pov_mind_and_reactions': '陈渡递扳手时注意到韩松眼神往后棚门缝扫，压住警觉未露声色。',
                'static_change': '借棚当面落空，韩松停在门槛旁仍未离去。',
            }],
            'ending_static_state': '韩松离场改走武馆渠道，陈渡记下货箱编号。',
        }],
    }
    assert _is_directed_script(new_4b_scene['chapter_script']) is True
    blob = _extract_script_prose_blob(new_4b_scene['chapter_script'])
    assert '退役艇铜压舱阀' in blob and '抛翻倍租金试探借后棚' in blob and '眼神往后棚门缝扫' in blob
    perf_refs = scene_performer_refs(new_4b_scene)
    assert {'韩松', '老周', '陈渡'} <= perf_refs

    rev_brief = compile_review_or_revise_briefing(
        {
            'items': [{'source': 'scene:scene_ch1_1', 'text': json.dumps(new_4b_scene, ensure_ascii=False)}],
            'approved_review_chapter_outlines': [{
                'volume': 'volume_1', 'version': 1, 'chapter_index': 1,
                'entry_state': '陈渡在修船铺值晚班',
                'protagonist_active_task': '拆检退役艇铜阀并应对来客',
                'event_chain': [{'who_and_where': '韩松、老周｜前屋', 'action': '借棚被拒', 'static_change': '韩松改道武馆'}],
                'subplot_progress': '冷库私药线起线',
                'offscreen_clock_tick': '沈砚在旧港西口记录冷库夜车车牌',
            }],
        },
        'review',
        '雨点打在卷闸门上，韩松提着黑箱踏进修船铺前屋。',
    )
    assert '现场空间与物件:卷闸门半拉挡住斜雨' in rev_brief
    assert '韩松进门抛翻倍租金试探借后棚存放周转箱' in rev_brief
    assert '心理与在场表现:陈渡递扳手时注意到韩松眼神往后棚门缝扫' in rev_brief
    assert '静态改变:借棚当面落空' in rev_brief
    assert '开章静态起点：陈渡在修船铺值晚班' in rev_brief
    assert '场外暗流推进：沈砚在旧港西口记录冷库夜车车牌' in rev_brief

    outline_txt, _ = extract_outline_text_from_scene_card(new_4b_scene)
    assert '卷闸门半拉挡住斜雨' in outline_txt and '韩松进门抛翻倍租金试探借后棚存放周转箱' in outline_txt
    copy_res = check_outline_copy(
        '雨夜里，韩松进门抛翻倍租金试探借后棚存放周转箱，老周按拆迁验收红线当面婉拒不接诱饵。',
        outline_txt,
    )
    assert copy_res['passed'] is False and copy_res['hit_count'] >= 1

    # 3) Vol 2+ 3B uses true start_chapter=41, end_chapter=45, fences future subplots & renders active_promises
    v2_subs = [
        {'id': 'V2_S1', 'title': '主城武院试训线', 'chapter_span': '第41-45章', 'source_and_cast': '陈渡｜主城武院'},
        {'id': 'V2_S2', 'title': '批文内鬼收网线', 'chapter_span': '第58-65章', 'source_and_cast': '沈砚｜武协监查委'},
    ]
    b3b_v2 = compile_sub3b_briefing(
        {
            'volume_index': 2, 'start_chapter': 41, 'end_chapter': 45,
            'active_promises': [{'id': 'p_old', 'title': '旧港拆船批文原件', 'setup': '卷一末只拿到复印页', 'due': '第45-55章'}],
        },
        {'title': '武院断纹', 'goal': '立足主城武院', 'sub_arcs': v2_subs},
    )
    assert '第 41–45 章' in b3b_v2
    assert '主城武院试训线' in b3b_v2
    assert '后续窗口支线（未到区间，本批勿提前抢演消耗）' in b3b_v2 and '批文内鬼收网线' in b3b_v2
    assert '旧港拆船批文原件' in b3b_v2
    assert '黄金三章逐章对位' not in b3b_v2

    # 4) Step 6B compact context keeps open sub_arcs & ongoing_affairs; card_updater updates ongoing_affairs + auto-ticks 2C clock
    compact = _compact_delta_context(
        {
            'settings': [
                {
                    'card_id': 'volume_1', 'kind': 'volume', 'version': 1,
                    'body': {
                        'title': '旧港潮声', 'goal': '过预审',
                        'sub_arcs': [
                            {'id': 'V1_S0', 'title': '已完线', 'status': '已收束（第2章）'},
                            {'id': 'V1_S1', 'title': '林晚保名额线', 'chapter_span': '第1-5章', 'status': '进行中', 'closure_static_changes': '过0.8拿公费资格'},
                        ],
                    },
                },
                {
                    'card_id': 'chapter_3', 'kind': 'chapter', 'version': 1,
                    'body': {
                        'title': '夜车踪迹', 'pov': 'char_1', 'characters': ['char_1', 'char_4'],
                        'subplot_progress': '推进林晚保名额线', 'offscreen_clock_tick': '韩松私下联络武馆后勤转移冷库货箱',
                    },
                },
                {
                    'card_id': 'char_4', 'kind': 'character', 'version': 1,
                    'body': {
                        'name': '韩松', 'role': '冷库调度', 'ongoing_affairs': '寻找外棚藏货点',
                        'last_known_location': '三号冷库',
                        'arc_milestones': [{'stage': '弃棚改走武馆线', 'trigger': '老周拒借', 'status': 'active'}],
                    },
                },
            ],
        },
        draft_text='韩松在旧港街口打完电话离开。',
        chapter_index=3,
        chapter_title='夜车踪迹',
        scene_card_id=None,
    )
    by_cid_c = {s['card_id']: s['body'] for s in compact['settings']}
    assert [a['id'] for a in by_cid_c['volume_1']['sub_arcs']] == ['V1_S1']
    assert by_cid_c['chapter_3']['subplot_progress'] == '推进林晚保名额线'
    assert by_cid_c['chapter_3']['offscreen_clock_tick'] == '韩松私下联络武馆后勤转移冷库货箱'
    assert by_cid_c['char_4']['ongoing_affairs'] == '寻找外棚藏货点'
    assert by_cid_c['char_4']['last_known_location'] == '三号冷库'

    with Store(tmp_path / 'step6b_clock_and_affair', create=True, test_mode=True) as store:
        store.init_project('旧港听潮')
        char_ref = save_card(store, {
            'card_id': 'char_4', 'kind': 'character', 'origin': 'model',
            'body': {'name': '韩松', 'role': '冷库调度', 'want': '套现', 'ongoing_affairs': '找修船铺外棚'},
        }, None)
        clk_ref = save_card(store, {
            'card_id': 'world_villain_schemes', 'kind': 'world', 'origin': 'model',
            'body': {'title': '反派阴谋链与暗流推进时钟', 'rule': '韩松拆迁前清仓转移私药', 'limits': '铜阀批号为破绽', 'visibility': 'author_only'},
        }, None)
        ch_ref = save_card(store, {
            'card_id': 'chapter_3', 'kind': 'chapter', 'origin': 'model',
            'body': {
                'title': '夜车踪迹', 'goal': '摸排冷库', 'consequence': '确认货箱转移方向',
                'offscreen_clock_tick': '韩松暗算落子，改走武馆后勤渠道转移三箱私货',
                'updated_at_chapter': 3,
            },
        }, None)
        ch3 = store.add_chapter(3, '夜车踪迹')
        sc3 = store.add_scene(ch3.id, 1, json.dumps({'goal': '摸排冷库'}, ensure_ascii=False))
        run3 = store.add_run(Run(
            id='run_3_1', scene_id=sc3.id, kind='write', provider='fake', model='fake-v1',
            params_json='{}', input_snapshot_json='{}', context_package_json='{}',
            output_text='', finish_reason='complete', usage_json='{}', started_at=now(), ended_at=now(),
        ))
        dr3 = store.add_draft(sc3.id, '陈渡在街口看到韩松转头走向武馆后门。', 'complete', run3.id)
        snap = {
            'branch_id': 'main',
            'settings': [
                {'card_id': char_ref.card_id, 'version': char_ref.version, 'decision_id': 'd1'},
                {'card_id': clk_ref.card_id, 'version': clk_ref.version, 'decision_id': 'd2'},
                {'card_id': ch_ref.card_id, 'version': ch_ref.version, 'decision_id': 'd3'},
            ],
        }
        delta3 = StateDelta(
            id='d_3_1', branch_id='main', base_revision=0, draft_id=dr3.id, manifest_id='m_3_1',
            operations=[
                {'op': 'set', 'entity_id': 'char_4', 'predicate': 'ongoing_affairs', 'holder': 'WORLD', 'claim': 'fact',
                 'new_value': '放弃修船铺外棚，改走武馆后勤线清仓'},
            ],
            findings=[], sha256='0' * 64,
        )
        upds = apply_post_acceptance_card_updates(store, snap, {sc3.id: delta3})
        upd_map = {u['card_id']: u['new_version'] for u in upds}
        c4_after = read_card(store, CardRef('char_4', upd_map['char_4']))
        assert '改走武馆后勤线清仓' in c4_after['body']['ongoing_affairs']
        clk_after = read_card(store, CardRef('world_villain_schemes', upd_map['world_villain_schemes']))
        assert '第3章暗流推进' in clk_after['body']['current_state']
        assert '改走武馆后勤渠道转移三箱私货' in clk_after['body']['current_state']
        rendered_clk = _render_villain_and_npc_clock_section([{'id': 'world_villain_schemes', **clk_after['body']}], volume_context=True)
        assert '最新推进进度：第3章暗流推进' in rendered_clk

    # 5) Step 4A/4B fence future-window subplots and leave physical performance to prose
    detail_ch1 = {'chapter_index': 1, 'title': '回响初现', 'event_progression': '陈渡拆检铜阀。', 'present_cast_ids': ['char_1']}
    sub_arcs_4 = [
        {'id': 'V1_S1', 'title': '开篇试水线', 'chapter_span': '第1-3章'},
        {'id': 'V1_S9', 'title': '远期截货线', 'chapter_span': '第18-24章'},
    ]
    b4a_f = compile_sub4a_briefing({'chapter_index': 1, 'current_detailed_chapter': detail_ch1, 'volume_sub_arcs': sub_arcs_4})
    b4b_f = compile_sub4b_briefing({
        'chapter_index': 1, 'current_detailed_chapter': detail_ch1, 'volume_sub_arcs': sub_arcs_4,
        'channel1_atlas_refs': [{'role': '基层实权', 'title': '务实老技师', 'self_tier': '熟手', 'vs_superior': '客气留凭据', 'vs_peer': '重手艺', 'vs_subordinate': '嘴硬护短'}],
        'channel1_attitude_refs': [{'name': '客气挡回', 'bound_pair': '老周->韩松', 'dialogue_channel': '笑脸提规矩不松口', 'action_channel': '合上账本起身送客'}],
    })
    assert '后续窗口支线（未到区间，本批勿提前抢演消耗）' in b4a_f and '远期截货线' in b4a_f
    assert '后续窗口支线（未到区间，本批勿提前抢演消耗）' in b4b_f and '远期截货线' in b4b_f
    assert '务实老技师' not in b4b_f and '客气挡回' not in b4b_f and '笑脸提规矩不松口' not in b4b_f


def test_four_tier_event_hierarchy_l1_l2_l3_l4_across_1b_2d_3a_3u_and_normalization() -> None:
    """Verify the 4-tier event hierarchy (L1 master event / L2 stage milestones / L3 symbiotic subplots / L4 3U mid-journey craft)
    across prompts, normalization, strict card schema, book/volume prose rendering, cross-volume carry-over, and 3U/3B/3C handoffs."""
    from nw.cards import _body
    from nw.context.stage_briefings import _render_book_outline_prose
    from nw.outline_refinement import (
        collect_continuing_volume_sub_arcs,
        render_continuing_volume_sub_arcs,
        render_static_facts_and_subplots_block,
    )
    from nw.substep_pipeline import (
        SUB1B_OUTLINE_ADDENDUM,
        SUB2D_MAJOR_EVENTS_PROMPT,
        SUB3A_VOLUME_STORY_PROMPT,
        SUB3U_UNIT_CRAFT_PROMPT,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
    )
    from nw.workflow_v2 import _normalize_sub_arcs, _volume_master_event_for

    # 1) Prompt contracts cleanly distinguish L1 / L2 / L3 (origin_type + no duplication with L2) / L4 (3U only)
    assert 'volume_master_event' in SUB1B_OUTLINE_ADDENDUM
    assert 'origin_type' in SUB1B_OUTLINE_ADDENDUM and '途中人物生发' in SUB1B_OUTLINE_ADDENDUM
    assert 'calibration_notes' in SUB2D_MAJOR_EVENTS_PROMPT and '沿用原稿' in SUB2D_MAJOR_EVENTS_PROMPT
    assert 'volume_index' in SUB2D_MAJOR_EVENTS_PROMPT and 'event_index' in SUB2D_MAJOR_EVENTS_PROMPT
    assert 'origin_type' in SUB3A_VOLUME_STORY_PROMPT and 'concrete_steps' in SUB3A_VOLUME_STORY_PROMPT
    assert 'volume_stages' in SUB3A_VOLUME_STORY_PROMPT and 'sub_arc_ids' in SUB3A_VOLUME_STORY_PROMPT
    assert '补足本段分章安排' in SUB3U_UNIT_CRAFT_PROMPT and '已有的章号和结果沿用原稿' in SUB3U_UNIT_CRAFT_PROMPT

    # 2) Normalization & strict plot card schema preserve `volume_master_event` and `origin_type`
    raw_arcs = [
        {
            'id': 'S1', 'title': '海波东结盟破封线', 'volume_span': '第1卷',
            'origin_type': '大事件衍生', 'axis_type': '主角短板补强',
            'root_and_cast': '萧炎赴沙漠夺异火，途中结识被封印的冰皇海波东',
            'protagonist_gain_and_shift': '收获斗皇强援与净莲妖火残图',
            'mainline_handoff': '三年之约当日海波东现身护场扭转云岚宗围杀局面',
        },
        {
            'id': 'S2', 'title': '魔兽山脉云韵错位情缘线', 'volume_span': '第1-2卷',
            'origin_type': '途中人物生发', 'axis_type': '活人情感关系',
            'root_and_cast': '药岩与云芝在魔兽山脉山洞互救生情却互不知真实立场',
            'protagonist_gain_and_shift': '留下海心甲护身与深层情感牵挂',
            'mainline_handoff': '三年之约上云岚宗当场揭破身份，制造强烈情绪与立场反转',
        },
    ]
    norm_arcs = _normalize_sub_arcs(raw_arcs)
    assert [a['origin_type'] for a in norm_arcs] == ['大事件衍生', '途中人物生发']

    book_body = {
        'title': '破约踏云',
        'text': '以三年之约为第一卷总倒计时锚，借阶段主关口与双向共生支线撬开中州大局。',
        'conflict': '退婚之辱与云岚宗高压封杀',
        'consequence': '上云岚宗破约立威，牵出魂殿暗幕推入第二卷',
        'volume_roadmap': [
            {
                'volume_index': 1, 'title': '第一卷·三年之约', 'chapter_span': '第1-80章',
                'world_macro_trigger': '纳兰嫣然上门退婚并立下三年后云岚宗生死比试之约',
                'volume_master_event': '三年之约上云岚宗公开对决：败则家族蒙羞逐出帝国，胜则打脸立威并引出魂殿幕后黑手撬开第二卷',
                'opening_deadlock': '斗之气跌落三段、家族受辱且三年期限高悬',
                'core_events_chain': [
                    '关口1【魔兽山脉历练破境】：离家历练积累实战与丹道底气',
                    '关口2【塔戈尔沙漠夺青莲地心火】：吞噬异火完成功法质变',
                    '关口3【帝都炼药师大会扬名】：打响名号并撬动皇室与各大势力站队',
                ],
                'volume_subplot_seeds': 'S1 海波东结盟破封线；S2 魔兽山脉云韵错位情缘线',
                'volume_climax': '上云岚宗胜纳兰嫣然，却遭云山与魂殿联手反扑被迫逃亡黑角域',
            },
            {
                'volume_index': 2, 'title': '第二卷·迦南风云', 'chapter_span': '第81-160章',
                'volume_master_event': '迦南学院陨落心炎暴动与黑角域围城大战',
                'volume_climax': '炼化陨落心炎杀回加玛帝国彻底清算云岚宗',
            },
        ],
        'sub_arcs': norm_arcs,
    }
    validated = _body('plot', book_body)
    assert validated['volume_roadmap'][0]['volume_master_event'].startswith('三年之约上云岚宗公开对决')
    assert validated['sub_arcs'][1]['origin_type'] == '途中人物生发'
    assert _volume_master_event_for(book_body, 1).startswith('三年之约上云岚宗公开对决')
    assert _volume_master_event_for(book_body, 2).startswith('迦南学院陨落心炎暴动')

    # 3) _render_book_outline_prose surfaces L1 volume_master_event, L2 stage milestones, and L3 origin_type
    vol1_prose = '\n'.join(_render_book_outline_prose(book_body, focus='volume', volume_index=1))
    assert '本卷总大事件(L1):三年之约上云岚宗公开对决' in vol1_prose
    assert '阶段主关口链(L2):关口1【魔兽山脉历练破境】' in vol1_prose
    assert '来源类型:大事件衍生' in vol1_prose and '来源类型:途中人物生发' in vol1_prose
    assert '总大事件:迦南学院陨落心炎暴动' in vol1_prose  # future volume boundary summary includes compact L1!

    # 4) 3U / 3B / 3C briefings all surface L1 volume_master_event (both compact current_volume_master_event & roadmap fallback) + L3 origin_type
    vol_sub_arcs = [
        {
            'id': 'V1_S2', 'title': '魔兽山脉云韵错位情缘线', 'chapter_span': '第10-20章',
            'origin_type': '途中人物生发', 'source_and_cast': '萧炎、云芝｜魔兽山脉山洞',
            'closure_static_changes': '互换信物后分别，三年之约当日揭破宗主身份制造立场反转',
            'status': '跨卷延续',
        },
    ]
    compact_bo = {'title': '破约踏云', 'current_volume_master_event': _volume_master_event_for(book_body, 1)}
    b3u = compile_sub3u_unit_briefing(
        {'volume_index': 1, 'start_chapter': 11, 'end_chapter': 15, 'book_outline': compact_bo, 'volume_sub_arcs': vol_sub_arcs},
        {'title': '第一卷·三年之约', 'goal': '魔兽山脉历练破境'},
    )
    assert '本卷主要事件：三年之约上云岚宗公开对决' in b3u
    assert '来源类型:途中人物生发' in b3u

    # Test roadmap fallback on 3B and compact key on 3C
    b3b = compile_sub3b_briefing(
        {'volume_index': 1, 'start_chapter': 11, 'end_chapter': 15, 'book_outline': book_body, 'volume_sub_arcs': vol_sub_arcs},
        {'title': '第一卷·三年之约', 'goal': '魔兽山脉历练破境'},
    )
    assert '本卷主要事件：三年之约上云岚宗公开对决' in b3b
    assert '来源类型:途中人物生发' in b3b

    b3c = compile_sub3c_rolling_briefing({
        'volume_index': 1, 'start_chapter': 16, 'end_chapter': 20,
        'volume_title': '第一卷·三年之约', 'volume_goal': '魔兽山脉历练破境',
        'book_outline': compact_bo, 'volume_sub_arcs': vol_sub_arcs,
    })
    assert '本卷主要事件：三年之约上云岚宗公开对决' in b3c
    assert '来源类型:途中人物生发' in b3c

    # 5) Cross-volume carry-over preserves origin_type into Vol 2 3A
    cont = collect_continuing_volume_sub_arcs(
        [{'card_id': 'volume_1', 'kind': 'volume', 'body': {'sub_arcs': vol_sub_arcs}}],
        current_volume_index=2,
    )
    assert cont and cont[0]['origin_type'] == '途中人物生发'
    cont_md = render_continuing_volume_sub_arcs(cont)
    assert '来源类型:途中人物生发' in cont_md
    sf_md = render_static_facts_and_subplots_block({'volume_sub_arcs': vol_sub_arcs}, chapter_index=12, end_chapter=16)
    assert '来源类型:途中人物生发' in sf_md


def test_structured_7slot_l0_l1_major_events_6cat_subplots_and_anti_rogue_gates() -> None:
    """Verify Doupo-grade 7-slot concrete L0 finale & L1 volume master blueprints, far-horizon landmarks/bosses,
    genre-adaptive 6-category subplot whitelist (zero cross-genre bleed), and deterministic rejection of hollow
    events and rogue/ungrounded/duplicate subplots."""
    import pytest
    from nw.cards import _body
    from nw.context.stage_briefings import _render_book_outline_prose, compile_plan_briefing
    from nw.major_event_specs import (
        SUBPLOT_CATEGORIES,
        check_major_event_blueprint,
        check_subplots_governance,
        collect_known_story_entities,
        render_major_event_and_subplot_craft_block,
    )
    from nw.outline_refinement import collect_continuing_volume_sub_arcs, render_continuing_volume_sub_arcs
    from nw.substep_pipeline import (
        apply_sub2d_book_outline_calibration,
        check_book_outline_substance,
        compile_sub2d_briefing,
        compile_sub3a_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
        validate_sub2d_major_events,
        validate_sub3a_volume_story,
    )
    from nw.workflow_v2 import _normalize_sub_arcs, _volume_master_event_for

    # 1) Genre-adaptive 6-category subplot whitelist has ZERO cross-genre contamination!
    xh_blk = render_major_event_and_subplot_craft_block(
        {'project_card_reference': {'card': {'genres': [{'id': 'GENRE_XUANHUAN', 'name': '玄幻'}]}}}, stage='1b',
    )
    urban_blk = render_major_event_and_subplot_craft_block(
        {'project_card_reference': {'card': {'genres': [{'id': 'GENRE_DUSHI', 'name': '都市'}]}}}, stage='2d',
    )
    myst_blk = render_major_event_and_subplot_craft_block(
        {'project_card_reference': {'card': {'genres': [{'id': 'GENRE_XUANYI', 'name': '悬疑'}]}}}, stage='3a',
    )
    for block in (xh_blk, urban_blk, myst_blk):
        assert block and not any(example in block for example in ('异火', '行业利益黑幕', '犯罪侧写'))
        assert not all(cat in block for cat in SUBPLOT_CATEGORIES)
    assert '保留能成立的经过和结果' in urban_blk

    # 2) Doupo-grade 7-slot L0 finale + L1 volume master + macro landmarks/bosses pass strict plot schema & render cleanly
    doupo_book = {
        'title': '斗破苍穹式测试样卷',
        'text': '以三年之约起手，串联异火收服、盟友结交与古玉悬念，终局于古帝洞府突破斗帝决战魂天帝。',
        'conflict': '退婚之辱到魂族百年谋帝局的层层碰撞',
        'consequence': '突破斗帝封印魂天帝，重开斗气大陆源气通道',
        'core_selling_point': '废柴少爷凭异火吞噬与丹道双修一步步踏上斗帝之巅',
        'reader_promise': '伏笔筹码层层兑现、每卷高潮格局越级跃迁',
        'no_easy_exit': '三年期限高悬且魂殿盯上药老与萧家古玉，退无可退',
        'escalation_ladder': '加玛帝国→黑角域迦南学院→中州丹塔古族→古帝洞府双帝之战',
        'world_and_cast_needs': '地点：乌坦城、魔兽山脉、云岚宗；人物：萧炎、药老、纳兰嫣然、海波东、云韵、云山',
        'finale_master_event': {
            'event_title': '双帝之战·古帝洞府突破斗帝灭魂天帝',
            'arena_location': '古帝洞府遗迹→中州双帝渊虚空主战场',
            'participants_and_factions': '萧炎、古薰儿、彩鳞、紫妍、天府联盟与古族联军 vs 魂天帝、魂族大军与虚无吞炎',
            'required_chips_and_foreshadows': '八块陀舍古帝玉全貌、前文集齐的二十二种异火、药老传授焚诀与各卷盟友联军',
            'trigger_choice_and_turn': '魂天帝抢先吞帝品雏丹成斗帝血洗中州逼出绝境；萧炎在古帝洞府接下完整传承，以身燃帝炎硬撼斩帝鬼血刃',
            'protagonist_breakthrough_and_gain': '从九星斗圣圆满正式突破斗帝，万火臣服演化帝炎，登顶数千年大陆第一人',
            'irreversible_world_outcome': '封印魂天帝彻底覆灭魂族，重开斗气大陆前往大千世界的源气通道，亲友盟友全员晋阶改写大陆新秩序',
        },
        'macro_landmarks_and_bosses': {
            'landmarks': [
                {'name': '云岚宗山门广场', 'appear_stage': '第1卷', 'tier_or_rule': '加玛帝国第一大宗门', 'bound_major_event': '三年之约上云岚宗'},
                {'name': '古帝洞府', 'appear_stage': '终卷', 'tier_or_rule': '陀舍古帝遗留帝品传承禁地', 'bound_major_event': '双帝之战·古帝洞府突破斗帝灭魂天帝'},
            ],
            'boss_ladder': [
                {'name': '云山', 'appear_stage': '第1卷末', 'tier_or_rule': '云岚宗老宗主，暗中受魂殿扶持突破斗宗', 'bound_major_event': '三年之约上云岚宗'},
                {'name': '魂天帝', 'appear_stage': '终卷', 'tier_or_rule': '魂族族长，谋划千年集齐古玉成帝', 'bound_major_event': '双帝之战·古帝洞府突破斗帝灭魂天帝'},
            ],
        },
        'volume_roadmap': [
            {
                'volume_index': 1, 'title': '第一卷·三年之约', 'chapter_span': '第1-80章',
                'world_macro_trigger': '纳兰嫣然上门退婚并立下三年后云岚宗公开对决之约',
                'volume_master_event': {
                    'event_title': '三年之约·上云岚宗公开对决',
                    'arena_location': '云岚宗山门广场',
                    'participants_and_factions': '萧炎、海波东、药老 vs 纳兰嫣然、云棱、云山与暗中出手的魂殿',
                    'required_chips_and_foreshadows': '魔兽山脉实战历练、塔戈尔沙漠青莲地心火、炼药师大会名声与海波东强援',
                    'trigger_choice_and_turn': '萧炎击败纳兰嫣然却遭云棱反悔围杀并惊动斗宗云山，云韵现身揭破魔兽山脉错位身份制造情绪反转，药老耗力护徒脱身',
                    'protagonist_breakthrough_and_gain': '当众洗刷退婚之辱、凭佛怒火莲震慑加玛帝国、实力晋至大斗师巅峰',
                    'irreversible_world_outcome': '萧家遭袭被迫撤离、萧炎背负追杀令逃出加玛帝国奔赴黑角域迦南学院，直接撬开第2卷',
                },
                'core_events_chain': ['关口1【魔兽山脉历练】', '关口2【沙漠夺青莲地心火】', '关口3【帝都炼药师大会】'],
                'volume_subplot_seeds': 'S1 海波东结盟破封线；S2 云韵错位情缘线',
                'volume_climax': '上云岚宗胜约立威反遭云山追杀，逃入黑角域',
            },
            {
                'volume_index': 2, 'title': '第二卷·黑角迦南', 'chapter_span': '第81-160章',
                'volume_master_event': {
                    'event_title': '天焚炼气塔陨落心炎暴动与黑角域围城',
                    'arena_location': '迦南学院内院天焚炼气塔与地底岩浆',
                    'participants_and_factions': '萧炎、美杜莎、内院长老 vs 韩枫与黑角域群雄',
                    'required_chips_and_foreshadows': '青莲地心火、内院强榜名次与地底青莲台线索',
                    'trigger_choice_and_turn': '韩枫勾结强敌趁异火暴动围攻内院，萧炎被拖入岩浆绝境反炼陨落心炎破而后立',
                    'protagonist_breakthrough_and_gain': '炼化双异火晋斗王，与美杜莎缔结共生盟约',
                    'irreversible_world_outcome': '击溃黑角域联军并具备杀回加玛帝国彻底清算云岚宗的实力',
                },
                'core_events_chain': ['关口1【闯黑角域入内院】', '关口2【强榜大赛夺前十】'],
                'volume_climax': '炼化陨落心炎晋斗王，携强援杀回加玛帝国',
            },
        ],
        'sub_arcs': _normalize_sub_arcs([
            {
                'id': 'S1', 'title': '海波东结盟破封线', 'volume_span': '第1卷',
                'subplot_category': '势力强援博弈', 'origin_type': '大事件衍生',
                'root_and_cast': '萧炎在塔戈尔沙漠结识被封印的斗皇海波东并助其炼制破厄丹',
                'protagonist_gain_and_shift': '收获斗皇强援与净莲妖火残图',
                'mainline_handoff': '三年之约云岚宗围杀时海波东现身护场保萧炎突围',
            },
            {
                'id': 'S2', 'title': '魔兽山脉云韵错位情缘线', 'volume_span': '第1-2卷',
                'subplot_category': '情感羁绊私事', 'origin_type': '途中人物生发',
                'root_and_cast': '萧炎化名药岩与云韵化名云芝在魔兽山脉互救生情却互不知身份',
                'protagonist_gain_and_shift': '得海心甲护身与深层情感牵挂',
                'mainline_handoff': '三年之约上云岚宗当场揭破宗主身份，制造强烈情绪与立场反转',
            },
        ]),
    }

    assert check_book_outline_substance(doupo_book, substep_mode=True) == []
    validated_plot = _body('plot', doupo_book)
    assert validated_plot['finale_master_event']['arena_location'] == '古帝洞府遗迹→中州双帝渊虚空主战场'
    assert validated_plot['macro_landmarks_and_bosses']['boss_ladder'][1]['name'] == '魂天帝'
    assert validated_plot['sub_arcs'][0]['subplot_category'] == '势力强援博弈'

    # Render across 1B, 2D, 3A, 3U, 3B, 3C
    b1b = compile_plan_briefing('book_outline', {'brief': {'text': '废柴退婚逆袭'}, 'project_card_reference': {'card': {'genres': [{'name': '玄幻'}]}}})
    assert '大事与支线' in b1b and '六大支线分类白名单' not in b1b

    b2d = compile_sub2d_briefing({'book_outline': doupo_book, 'project_card_reference': {'card': {'genres': [{'name': '玄幻'}]}}}, [], [], {})
    assert '双帝之战·古帝洞府突破斗帝灭魂天帝' in b2d and '古帝洞府遗迹' in b2d and '魂天帝' in b2d
    assert 'volume_roadmap' in b2d and '六大支线分类白名单' not in b2d

    vol1_prose = '\n'.join(_render_book_outline_prose(doupo_book, focus='volume', volume_index=1))
    assert '本卷总大事件(L1):【三年之约·上云岚宗公开对决】' in vol1_prose
    assert '具体舞台地点:云岚宗山门广场' in vol1_prose
    assert '全书终局压轴大事件(L0·全书筹码总汇流终点):【双帝之战·古帝洞府突破斗帝灭魂天帝】' in vol1_prose
    assert '未到第1卷出场者严禁提前正面露面泄底' in vol1_prose and '魂天帝' in vol1_prose
    assert '支线分类:势力强援博弈' in vol1_prose and '支线分类:情感羁绊私事' in vol1_prose

    vme1_struct = _volume_master_event_for(doupo_book, 1)
    assert isinstance(vme1_struct, dict) and vme1_struct['arena_location'] == '云岚宗山门广场'
    compact_bo = {'title': doupo_book['title'], 'current_volume_master_event': vme1_struct}
    for blk in (
        compile_sub3u_unit_briefing({'volume_index': 1, 'start_chapter': 1, 'end_chapter': 5, 'book_outline': compact_bo}, {'title': '第一卷'}),
        compile_sub3b_briefing({'volume_index': 1, 'start_chapter': 1, 'end_chapter': 5, 'book_outline': compact_bo}, {'title': '第一卷', 'goal': '赴约'}),
        compile_sub3c_rolling_briefing({'volume_index': 1, 'start_chapter': 6, 'end_chapter': 10, 'volume_title': '第一卷', 'volume_goal': '赴约', 'book_outline': compact_bo}),
    ):
        assert '【三年之约·上云岚宗公开对决】' in blk and '具体舞台地点:云岚宗山门广场' in blk

    b3a = compile_sub3a_briefing({'volume_index': 1, 'book_outline': doupo_book, 'project_card_reference': {'card': {'genres': [{'name': '玄幻'}]}}})
    assert '大事与支线' in b3a and '六大支线分类白名单' not in b3a

    # Cross-volume carry-over preserves subplot_category
    cont_arcs = collect_continuing_volume_sub_arcs(
        [{'card_id': 'volume_1', 'kind': 'volume', 'body': {'sub_arcs': [{'id': 'S2', 'title': '云韵错位情缘线', 'subplot_category': '情感羁绊私事', 'origin_type': '途中人物生发', 'status': '跨卷延续'}]}}],
        current_volume_index=2,
    )
    assert cont_arcs and cont_arcs[0]['subplot_category'] == '情感羁绊私事'
    assert '支线分类:情感羁绊私事' in render_continuing_volume_sub_arcs(cont_arcs)

    # 3) Deterministic negative tests: hollow events & rogue subplots MUST be caught!
    assert any('空壳套话' in e for e in check_major_event_blueprint('最终突破最高境界打败幕后黑手获得胜利', scope_label='L0'))
    assert any('缺少关键具象槽位' in e for e in check_major_event_blueprint({'event_title': '最终决战', 'arena_location': '某处'}, scope_label='L0', require_chips=True))
    assert any('占位空词' in e for e in check_major_event_blueprint({
        'event_title': '决战', 'arena_location': '某未知地点', 'participants_and_factions': '主角 vs 反派',
        'required_chips_and_foreshadows': '神兵', 'trigger_choice_and_turn': '大战反转',
        'protagonist_breakthrough_and_gain': '突破', 'irreversible_world_outcome': '和平',
    }, scope_label='L0', require_chips=True))

    # Non-whitelist subplot category, bad origin_type, L2/L3 duplication, missing handoff, bloat, ungrounded Vol-1 subplot
    known_ents = collect_known_story_entities(
        world_cards=[{'title': '云岚宗', 'locations': '云岚宗山门、魔兽山脉、塔戈尔沙漠'}],
        character_cards=[{'name': '萧炎'}, {'name': '海波东'}, {'name': '云韵'}],
    )
    bad_subs = [
        {'id': 'B1', 'title': '村口打野猪线', 'volume_span': '第1卷', 'subplot_category': '随便打怪类', 'origin_type': '拍脑袋编的', 'root_and_cast': '无名猎户王二在黑风沟打野猪'},
        {'id': 'B2', 'title': '魔兽山脉历练线', 'volume_span': '第1卷', 'subplot_category': '机缘资源筹码', 'origin_type': '大事件衍生', 'root_and_cast': '萧炎在魔兽山脉历练', 'mainline_handoff': '提升修为'},
    ]
    gov_errs = check_subplots_governance(bad_subs, stage_titles=['魔兽山脉历练'], known_entities=known_ents, max_count=1, grounding_volume_index=1)
    assert any('支线数量过多' in e for e in gov_errs)
    assert any('不在六大支线白名单内' in e for e in gov_errs)
    assert any('origin_type' in e for e in gov_errs)
    assert any('缺少回流主线' in e for e in gov_errs)
    assert any('疑似凭空乱编支线' in e for e in gov_errs)
    assert any('高度重合' in e for e in gov_errs)

    # validate_sub2d_major_events & validate_sub3a_volume_story actively reject broken payloads in runtime mode!
    with pytest.raises(ValueError, match='不在六大支线白名单内|疑似凭空乱编支线'):
        validate_sub2d_major_events({
            'volume_roadmap': [doupo_book['volume_roadmap'][0]],
            'sub_arcs': [bad_subs[0]],
        }, known_entities=known_ents)

    with pytest.raises(ValueError, match='高度重合|疑似凭空乱编支线'):
        validate_sub3a_volume_story({
            'title': '第一卷', 'goal': '三年之约', 'turn': '云山现身',
            'volume_stages': [{'title': '魔兽山脉历练', 'protagonist_journey': '历练破境'}],
            'sub_arcs': [bad_subs[1]],
        }, known_entities=known_ents)

    # Grounded subplot using newly registered volume_l2_cast PASSES validate_sub3a_volume_story!
    validate_sub3a_volume_story({
        'title': '第一卷', 'goal': '三年之约', 'turn': '云山现身',
        'volume_stages': [{'title': '魔兽山脉历练', 'protagonist_journey': '历练破境'}],
        'volume_l2_cast': [{'id': 'l2_1', 'name': '小医仙', 'role': '青山镇医师'}],
        'sub_arcs': [{
            'id': 'S3', 'title': '青山镇厄难毒体结缘线',
            'subplot_category': '情感羁绊私事', 'origin_type': '途中人物生发',
            'source_and_cast': '萧炎与小医仙在魔兽山脉山洞共探毒经遗迹',
            'closure_static_changes': '小医仙离去闭关，中州篇重逢成强援反哺主线',
        }],
    }, known_entities=known_ents)

    # apply_sub2d_book_outline_calibration preserves 7-slot finale, macro_landmarks_and_bosses & normalized subplot_category
    cal = apply_sub2d_book_outline_calibration(
        {'title': '斗破苍穹式测试样卷', 'core_selling_point': '异火双修'},
        {
            'finale_master_event': doupo_book['finale_master_event'],
            'macro_landmarks_and_bosses': doupo_book['macro_landmarks_and_bosses'],
            'volume_roadmap': doupo_book['volume_roadmap'],
            'sub_arcs': [{'id': 'S1', 'title': '海波东线', 'axis_type': '主角短板补强', 'origin_type': '大事件衍生', 'mainline_handoff': '三年之约护场'}],
        },
        normalize_sub_arcs_fn=_normalize_sub_arcs,
    )
    assert cal['finale_master_event']['event_title'] == '双帝之战·古帝洞府突破斗帝灭魂天帝'
    assert cal['macro_landmarks_and_bosses']['landmarks'][1]['name'] == '古帝洞府'
    assert cal['sub_arcs'][0]['subplot_category'] == '机缘资源筹码'


def test_event_archetype_5types_and_conflict_43_8types_rotation_gates() -> None:
    """Verify the 5 genre-adaptive L1/L2 event stage archetypes (anti-repeat across volumes & stages)
    and restored original 板块43 8 conflict types + 43.10 consecutive-chapter anti-repeat in 3U/3B/3C."""
    import pytest
    from nw.context.stage_briefings import _render_book_outline_prose
    from nw.major_event_specs import (
        CONFLICT_TYPE_NAMES,
        EVENT_ARCHETYPES,
        check_chapter_conflict_rotation,
        check_stage_archetype_rotation,
        check_volume_event_archetype_rotation,
        render_conflict_rotation_and_pacing_block,
        render_major_event_and_subplot_craft_block,
    )
    from nw.substep_pipeline import (
        check_book_outline_substance,
        check_volume_chapters_substance,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
        format_unit_blueprint_for_chapters,
        normalize_unit_blueprint,
        normalize_volume_outline,
        validate_sub2d_major_events,
        validate_sub3a_volume_story,
    )

    # 1) 5 Event Stage Archetypes adapt per genre track with zero cross-genre contamination
    xh = render_major_event_and_subplot_craft_block(
        {'project_card_reference': {'card': {'genres': [{'id': 'GENRE_XUANHUAN', 'name': '玄幻'}]}}}, stage='1b',
    )
    urb = render_major_event_and_subplot_craft_block(
        {'project_card_reference': {'card': {'genres': [{'id': 'GENRE_DUSHI', 'name': '都市'}]}}}, stage='2d',
    )
    mys = render_major_event_and_subplot_craft_block(
        {'project_card_reference': {'card': {'genres': [{'id': 'GENRE_XUANYI', 'name': '悬疑'}]}}}, stage='3a',
    )
    for block in (xh, urb, mys):
        assert block and not all(arch in block for arch in EVENT_ARCHETYPES)
        assert not any(example in block for example in ('宗门大比', '竞标拍卖', '庭审质证'))

    # 2) L1 volume_master_event archetype rotation: consecutive same archetype caught; alternating passes!
    def _mk_vme(title: str, arch: str, loc: str) -> dict[str, str]:
        return {
            'event_title': title, 'event_archetype': arch, 'arena_location': loc,
            'participants_and_factions': '主角阵营 vs 对手势力',
            'required_chips_and_foreshadows': '前文筹码与伏笔',
            'trigger_choice_and_turn': '外部倒计时逼出主动选择并触发中段反转与硬代价',
            'protagonist_breakthrough_and_gain': '突破瓶颈收获实力资源身份跃迁',
            'irreversible_world_outcome': '改写格局并撬开下一卷入口',
        }

    same_vols = [
        {'volume_index': 1, 'title': '第一卷', 'volume_master_event': _mk_vme('三年之约', '公开大比考核立威', '云岚宗山门'), 'core_events_chain': ['历练'], 'volume_climax': '逃出加玛'},
        {'volume_index': 2, 'title': '第二卷', 'volume_master_event': _mk_vme('强榜大比', '公开大比考核立威', '迦南演武场'), 'core_events_chain': ['进内院'], 'volume_climax': '夺第一'},
    ]
    assert any('连续撞型同为「公开大比考核立威」' in e for e in check_volume_event_archetype_rotation(same_vols))
    validate_sub2d_major_events({'volume_roadmap': same_vols})  # Optional diagnosis, not an error.

    rotated_vols = [
        same_vols[0],
        {'volume_index': 2, 'title': '第二卷', 'volume_master_event': _mk_vme('陨落心炎暴动', '限时危局绝境破境', '天焚炼气塔'), 'core_events_chain': ['闯黑角域'], 'volume_climax': '炼化异火晋斗王'},
        {'volume_index': 3, 'title': '第三卷', 'volume_master_event': _mk_vme('丹塔丹会', '公开大比考核立威', '圣丹城广场'), 'core_events_chain': ['中州立威'], 'volume_climax': '夺冠收三千焱炎火'},
    ]
    assert check_volume_event_archetype_rotation(rotated_vols) == []
    vol_prose = '\n'.join(_render_book_outline_prose({'title': '测试', 'volume_roadmap': rotated_vols}, focus='volume', volume_index=1))
    assert '【三年之约】（公开大比考核立威）' in vol_prose

    book_dup_arch = {
        'title': '测试', 'core_selling_point': '异火双修破境', 'reader_promise': '层层升级',
        'no_easy_exit': '三年期限压顶', 'escalation_ladder': '帝国→中州', 'world_and_cast_needs': '云岚宗与萧炎',
        'finale_master_event': _mk_vme('双帝之战', '限时危局绝境破境', '古帝洞府'),
        'volume_roadmap': same_vols,
    }
    assert not any('连续撞型' in e for e in check_book_outline_substance(book_dup_arch, substep_mode=True))

    # 3) L2 stage archetype rotation in 3A: back-to-back duplicate rejected; rotated accepted!
    dup_stages = [
        {'title': '魔兽山脉历练', 'chapter_range': '1-15', 'event_archetype': '险境探索夺取筹码', 'protagonist_journey': '历练积累'},
        {'title': '塔戈尔沙漠寻火', 'chapter_range': '16-30', 'event_archetype': '险境探索夺取筹码', 'protagonist_journey': '夺青莲地心火'},
    ]
    assert any('连续撞型同为「险境探索夺取筹码」' in e for e in check_stage_archetype_rotation(dup_stages))
    # Repetition may be diagnosed separately, but it does not invalidate the story.
    validate_sub3a_volume_story({'title': '第一卷', 'goal': '赴约', 'turn': '云山出手', 'volume_stages': dup_stages})

    ok_stages = [
        dup_stages[0],
        {'title': '帝都炼药师大会', 'chapter_range': '16-30', 'event_archetype': '公开大比考核立威', 'protagonist_journey': '炼药大会夺冠立威'},
    ]
    validate_sub3a_volume_story({'title': '第一卷', 'goal': '赴约', 'turn': '云山出手', 'volume_stages': ok_stages})

    # 4) Restored original 板块43 8 conflict types + 43.10 anti-repeat in 3U / 3B / 3C (without rigidly classifying micro-events!)
    cr3u = render_conflict_rotation_and_pacing_block(stage='3u')
    cr3b = render_conflict_rotation_and_pacing_block(stage='3b')
    assert '详略' in cr3u and '详略' in cr3b
    assert '轮换' not in cr3u + cr3b


    bp = normalize_unit_blueprint({
        'unit_title': '青山镇山洞夺宝局',
        'chapter_range': '第11-15章',
        'dominant_conflict_type': '资源争夺',
        'climax_and_setpiece': '山洞内借药粉与陷阱反杀狼头佣兵团少团长',
    }, start_chapter=11, end_chapter=15)
    assert bp['dominant_conflict_type'] == '资源争夺'
    assert '本段主导冲突类型：资源争夺' in format_unit_blueprint_for_chapters(bp)

    b3u = compile_sub3u_unit_briefing(
        {'volume_index': 1, 'start_chapter': 16, 'end_chapter': 20, 'previous_unit_blueprints': [bp]},
        {'title': '第一卷', 'goal': '历练', 'volume_stages': ok_stages},
    )
    assert '主导冲突:资源争夺' in b3u and '板块43 八类主导冲突' not in b3u and '大事件舞台形态：公开大比考核立威' in b3u

    b3b = compile_sub3b_briefing(
        {'volume_index': 1, 'start_chapter': 1, 'end_chapter': 5, 'current_unit_blueprint': bp},
        {'title': '第一卷', 'goal': '历练'},
    )
    b3c = compile_sub3c_rolling_briefing({
        'volume_index': 1, 'start_chapter': 16, 'end_chapter': 20,
        'volume_title': '第一卷', 'volume_goal': '历练',
    })
    assert '板块43 八类主导冲突' not in b3b and '板块43 八类主导冲突' not in b3c

    # 5) 43.10 consecutive-chapter dominant conflict check in check_volume_chapters_substance & normalize_volume_outline
    norm_vol = normalize_volume_outline({
        'title': '第一卷',
        'detailed_chapters': [
            {
                'chapter_index': 1, 'title': '争宝', 'dominant_conflict_type': '资源争夺',
                'protagonist_active_task': '潜入山洞抢拿净莲残图与净心草',
                'event_progression': '萧炎潜入青山镇外山洞抢先取走净莲残图与净心草，退至洞口迎面撞上狼头佣兵团少团长带人截道封口，借药粉脱身。',
                'chapter_gain_or_shift': '净莲残图到手但暴露行踪遭佣兵团全镇悬赏',
            },
            {
                'chapter_index': 2, 'title': '再抢', 'dominant_conflict_type': '资源争夺',
                'protagonist_active_task': '强夺佣兵团库房里的紫晶源药材',
                'event_progression': '萧炎夜间折返青山镇强闯狼头佣兵团药材库房，与值守护卫正面争夺紫晶源药材并打翻执事后跃墙脱身离镇。',
                'chapter_gain_or_shift': '紫晶源到手且与佣兵团彻底撕破脸',
            },
        ],
    })
    assert norm_vol['detailed_chapters'][0]['dominant_conflict_type'] == '资源争夺'
    assert any('连续两章主导冲突同为「资源争夺」' in e for e in check_chapter_conflict_rotation(norm_vol['detailed_chapters']))
    assert not any('43.10' in e for e in check_volume_chapters_substance(norm_vol['detailed_chapters']))

    # Alternating Resource -> Info -> Resource passes cleanly!
    alt_chs = [
        {**norm_vol['detailed_chapters'][0], 'chapter_index': 1, 'dominant_conflict_type': '资源争夺'},
        {**norm_vol['detailed_chapters'][1], 'chapter_index': 2, 'dominant_conflict_type': '信息博弈'},
        {**norm_vol['detailed_chapters'][0], 'chapter_index': 3, 'dominant_conflict_type': '资源争夺'},
    ]
    assert check_chapter_conflict_rotation(alt_chs) == []
    assert check_volume_chapters_substance(alt_chs) == []


def test_sub1w_world_macro_atlas_and_backward_engineered_book_major_events() -> None:
    """Verify Step 1W Full-Book Macro World Sandbox (map tiers, factions, social hierarchy, scarce resources, world status quo)
    feeds 1B/2A/2D/3A and enforces backward-engineered multi-node `book_major_events` anchored to the world map."""
    import pytest
    from nw.cards import _body
    from nw.context.stage_briefings import _render_book_outline_prose
    from nw.major_event_specs import (
        check_book_major_events_chain,
        check_world_macro_atlas_substance,
        format_world_macro_atlas_prose,
    )
    from nw.substep_pipeline import (
        apply_sub2d_book_outline_calibration,
        check_book_outline_substance,
        compile_sub1w_briefing,
        compile_sub2a_briefing,
        compile_sub2d_briefing,
        compile_sub3a_briefing,
        format_contract_for_sub1b,
        validate_sub1w_world_atlas,
        validate_sub2d_major_events,
    )

    doupo_atlas = {
        'world_map_tiers': [
            {'region_name': '加玛帝国', 'tier_level': '低阶边缘帝国', 'appear_stage': '第1卷', 'core_features_and_entry_threshold': '斗皇为巅，云岚宗与皇室鼎立', 'connected_routes': '出帝国入黑角域赴迦南学院'},
            {'region_name': '黑角域与迦南学院', 'tier_level': '中低阶混乱强地', 'appear_stage': '第2卷', 'core_features_and_entry_threshold': '强者云集、天焚炼气塔藏陨落心炎', 'connected_routes': '空间虫洞直通中州'},
            {'region_name': '中州与丹塔', 'tier_level': '大陆核心大区', 'appear_stage': '第3卷', 'core_features_and_entry_threshold': '一殿一塔二宗三谷林立，斗尊遍地', 'connected_routes': '触及远古八族独立空间'},
            {'region_name': '远古八族与古帝洞府', 'tier_level': '终局顶级疆域', 'appear_stage': '终卷', 'core_features_and_entry_threshold': '八块陀舍古帝玉合一开启的成帝终极禁地', 'connected_routes': '通往大千世界源气通道'},
        ],
        'faction_distribution': [
            {'faction_name': '云岚宗', 'region': '加玛帝国', 'tier': '地方第一大宗', 'core_interest_and_stance': '垄断帝国修炼资源与尊严，暗受魂殿扶持', 'rival_or_ally': '与皇室及萧家矛盾激化'},
            {'faction_name': '丹塔', 'region': '中州与丹塔', 'tier': '超然炼药师圣地', 'core_interest_and_stance': '掌三千焱炎火与炼药师至高话语权', 'rival_or_ally': '忌惮魂殿吞并中州'},
            {'faction_name': '魂族与魂殿', 'region': '中州与远古八族', 'tier': '幕后终极反派帝族', 'core_interest_and_stance': '千年布局抓捕灵魂体并集齐八块古玉图谋斗帝', 'rival_or_ally': '与古族、天府联盟死敌对立'},
        ],
        'social_system_and_hierarchy': '斗者→斗师→大斗师→斗灵→斗王→斗皇→斗宗→斗尊→斗圣→斗帝；炼药师公会享有超然特权，远古血脉帝族垄断高阶资源。',
        'scarce_resources_map': '二十三种异火散落各疆域（青莲地心火在塔戈尔沙漠、陨落心炎在迦南学院、三千焱炎火在丹塔、净莲妖火在妖火空间）；八块陀舍古帝玉分藏远古八族。',
        'world_status_quo_and_crisis': '斗气大陆源气枯竭数千年无人成帝；魂族暗中集齐古玉已近尾声，一旦抢先吞噬帝品雏丹成帝，中州各族将被血洗覆灭。',
        'power_and_economy_rules': '异火吞噬极度凶险必借焚诀与丹药缓冲；高阶炼药与强者结盟皆需对等实力与稀缺筹码交换。',
        'core_cast_roster': [
            {'name': '萧炎', 'camp_role': '主角', 'region_and_faction': '加玛帝国·萧家', 'appear_stage': '第1卷', 'core_motive_and_tension': '洗刷退婚之辱、凭焚诀与异火登顶斗帝护住家人与师父'},
            {'name': '药老', 'camp_role': '核心领路人', 'region_and_faction': '加玛帝国→中州星陨阁', 'appear_stage': '第1卷', 'core_motive_and_tension': '遭徒弟韩枫背叛与魂殿追捕，寄居戒指托付萧炎重塑肉身'},
            {'name': '纳兰嫣然', 'camp_role': '首卷对立对手', 'region_and_faction': '加玛帝国·云岚宗', 'appear_stage': '第1卷', 'core_motive_and_tension': '自傲不甘包办婚约上门退婚，引爆三年之约总倒计时'},
            {'name': '云山', 'camp_role': '首卷幕后反派', 'region_and_faction': '加玛帝国·云岚宗', 'appear_stage': '第1卷末', 'core_motive_and_tension': '暗受魂殿扶持突破斗宗，图谋吞并帝国并覆灭萧家'},
            {'name': '韩枫', 'camp_role': '第二卷核心反派', 'region_and_faction': '黑角域', 'appear_stage': '第2卷', 'core_motive_and_tension': '昔日弑师叛徒，勾结黑角域群雄抢夺陨落心炎'},
            {'name': '魂天帝', 'camp_role': '终局主谋', 'region_and_faction': '远古八族与古帝洞府·魂族与魂殿', 'appear_stage': '终卷', 'core_motive_and_tension': '千年筹谋集齐八块古玉成帝血洗中州，与萧炎展开双帝决战'},
        ],
    }

    # 1) 1W validation & briefing compilation
    validate_sub1w_world_atlas(doupo_atlas, multi_volume=True)
    b1w = compile_sub1w_briefing({
        'brief': {'text': '废柴退婚凭异火登顶斗帝'},
        'substep_1a_contract': {'title': '斗破测试', 'core_selling_point': '异火双修破境登帝'},
    })
    assert '异火双修破境登帝' not in b1w and '废柴退婚' not in b1w

    # 1W flows directly into 1B prefix, 2A, 2B, 2D, and 3A (with anti-spoiler boundary on 3A!)
    p1b = format_contract_for_sub1b({'title': '斗破测试', 'core_selling_point': '异火双修'}, world_macro_atlas=doupo_atlas)
    assert '1W 全书宏观世界沙盘与核心人物总锚定' in p1b and '远古八族与古帝洞府' in p1b and '核心人物·魂天帝' in p1b
    vol1_atlas_lines = '\n'.join(format_world_macro_atlas_prose(doupo_atlas, volume_index=1, compact=True))
    assert '仅第 1 卷所属区域与人物可直接展开' in vol1_atlas_lines
    assert '仅第 1 卷登场人物直接启用，后卷/终局核心人物严禁提前正面露面泄底' in vol1_atlas_lines

    # 2) Backward-engineered multi-node book_major_events chain anchored to 1W sandbox
    chain = [
        {
            'event_index': 'ME1', 'volume_span': '第1卷', 'event_archetype': '公开大比考核立威',
            'event_title': '三年之约上云岚宗公开对决',
            'arena_location': '加玛帝国云岚宗山门广场',
            'participants_and_factions': '萧炎、海波东、药老 vs 云岚宗纳兰嫣然、云山与魂殿暗手',
            'required_chips_and_foreshadows': '青莲地心火、炼药师大会名声与海波东强援',
            'trigger_choice_and_turn': '胜约反遭云棱围杀与云山出手，药老耗力护徒脱身并暴露魂殿觊觎',
            'protagonist_breakthrough_and_gain': '洗刷退婚之辱晋大斗师巅峰，震慑加玛帝国',
            'irreversible_world_outcome': '背负追杀令逃出加玛帝国奔赴黑角域迦南学院',
            'world_atlas_anchor': '加玛帝国云岚宗垄断格局 + 魂殿暗中扶持扩张',
            'feeds_into_finale_chip': '引出魂殿追杀药老主暗线，逼萧炎迈向黑角域收服第二种异火',
        },
        {
            'event_index': 'ME2', 'volume_span': '第2卷', 'event_archetype': '限时危局绝境破境',
            'event_title': '天焚炼气塔陨落心炎暴动与黑角域围城',
            'arena_location': '黑角域与迦南学院内院天焚炼气塔',
            'participants_and_factions': '萧炎、美杜莎、内院长老 vs 韩枫与黑角域联军',
            'required_chips_and_foreshadows': '青莲地心火与内院强榜积累',
            'trigger_choice_and_turn': '韩枫趁异火暴动围攻内院，萧炎被拖入岩浆绝境反炼陨落心炎',
            'protagonist_breakthrough_and_gain': '融合双异火晋斗王并缔结美杜莎盟约',
            'irreversible_world_outcome': '击溃黑角域群雄并具备杀回加玛帝国灭云岚宗、进军中州的底气',
            'world_atlas_anchor': '黑角域与迦南学院天焚炼气塔稀缺异火分布',
            'feeds_into_finale_chip': '融合双异火演化高阶焚诀，攒下闯中州丹塔与抗衡魂殿的核心战力',
        },
        {
            'event_index': 'ME3', 'volume_span': '第3卷', 'event_archetype': '势力围剿破局突围',
            'event_title': '丹塔丹会夺魁与闯魂殿分殿营救药老',
            'arena_location': '中州与丹塔圣丹城及魂殿亡魂山分殿',
            'participants_and_factions': '萧炎、丹塔盟友、紫妍 vs 魂殿尊老与摘星老鬼',
            'required_chips_and_foreshadows': '双异火炼药造诣、风尊者旧谊与星陨阁盟友',
            'trigger_choice_and_turn': '丹会夺冠收服三千焱炎火后直闯魂殿救师反陷半圣围杀，血战突围',
            'protagonist_breakthrough_and_gain': '收服三千焱炎火晋斗尊，助药老重塑半圣肉身立星陨阁',
            'irreversible_world_outcome': '中州势力重洗牌，正式组建抗魂阵营直逼远古八族古玉之争',
            'world_atlas_anchor': '中州与丹塔炼药师特权阶级 + 三千焱炎火资源 + 魂殿灵魂收割网',
            'feeds_into_finale_chip': '立起天府联盟核心班底并集齐关键异火，直通古帝洞府终局',
        },
        {
            'event_index': 'ME4', 'volume_span': '终卷', 'event_archetype': '暗线摊牌多方博弈',
            'event_title': '古帝洞府突破斗帝与双帝之战灭魂天帝',
            'arena_location': '远古八族与古帝洞府及双帝渊虚空战场',
            'participants_and_factions': '萧炎、古族与天府联盟 vs 魂族与魂殿魂天帝',
            'required_chips_and_foreshadows': '八块陀舍古帝玉、二十二种异火与前文三卷攒齐的联盟强援',
            'trigger_choice_and_turn': '魂天帝抢先吞帝品雏丹成帝血洗中州；萧炎接下陀舍古帝传承以身燃帝炎破局',
            'protagonist_breakthrough_and_gain': '正式突破斗帝，数千年大陆第一人',
            'irreversible_world_outcome': '封印魂天帝覆灭魂族，重开斗气大陆前往大千世界源气通道',
            'world_atlas_anchor': '远古八族与古帝洞府禁地 + 源气枯竭与魂族千年谋帝世界现状',
            'feeds_into_finale_chip': '全书全部异火、古玉与盟友筹码总汇流完成终局闭环',
        },
    ]
    assert check_book_major_events_chain(chain, atlas=doupo_atlas, min_count=3) == []

    full_book = {
        'title': '斗破式全链样卷',
        'text': '以完整大陆世界沙盘起手，由双帝之战倒推四座全书大事件。',
        'conflict': '从退婚到抗衡魂族千年谋帝局',
        'consequence': '突破斗帝封印魂天帝重开源气通道',
        'core_selling_point': '异火双修破境登帝',
        'reader_promise': '伏笔筹码层层兑现',
        'no_easy_exit': '三年之约与魂殿追杀步步紧逼',
        'escalation_ladder': '加玛帝国→黑角域→中州→古帝洞府',
        'world_and_cast_needs': '加玛帝国云岚宗、萧炎、药老、海波东',
        'world_macro_atlas': doupo_atlas,
        'book_major_events': chain,
        'finale_master_event': chain[-1],
        'volume_roadmap': [
            {'volume_index': 1, 'title': '三年之约', 'volume_master_event': chain[0], 'core_events_chain': ['魔兽山脉历练'], 'volume_climax': '逃离加玛帝国'},
            {'volume_index': 2, 'title': '黑角迦南', 'volume_master_event': chain[1], 'core_events_chain': ['闯黑角域'], 'volume_climax': '炼化陨落心炎晋斗王'},
        ],
    }
    assert check_book_outline_substance(full_book, substep_mode=True) == []
    validated_plot = _body('plot', full_book)
    assert len(validated_plot['world_macro_atlas']['world_map_tiers']) == 4
    assert len(validated_plot['book_major_events']) == 4

    # Renders cleanly into 2A, 2B, 2D, and 3A briefings!
    from nw.substep_pipeline import check_story_cards_consistency, compile_sub2b_briefing

    b2a = compile_sub2a_briefing({'book_outline': full_book})
    b2b = compile_sub2b_briefing({'book_outline': full_book}, [])
    b2d = compile_sub2d_briefing({'book_outline': full_book}, [], [], {})
    b3a = compile_sub3a_briefing({'volume_index': 1, 'book_outline': full_book})
    assert '1W 全书宏观世界沙盘与核心人物总锚定' in b2a and '远古八族与古帝洞府' in b2a
    assert '全书核心人物与反派梯队实名锚定表' in b2b and '核心人物·萧炎' in b2b and '核心人物·魂天帝' in b2b
    assert 'book_major_events' in b2d and 'world_atlas_anchor' in b2d and 'feeds_into_finale_chip' in b2d
    assert '仅第 1 卷所属区域与人物可直接展开' in b3a and '全书核心大事件链' in b3a
    assert '1W 全书宏观世界沙盘与核心人物总锚定' in '\n'.join(_render_book_outline_prose(full_book, focus='book'))

    # 1W core_cast_roster locks protagonist name into check_story_cards_consistency!
    assert any('主角命名串台' in e for e in check_story_cards_consistency(full_book, [], [{'name': '林凡', 'role': '主角'}]))
    assert check_story_cards_consistency(full_book, [], [{'name': '萧炎', 'role': '主角'}]) == []

    # 3) Negative tests: incomplete 1W sandbox, missing core_cast_roster, placeholder names & detached events MUST be rejected!
    with pytest.raises(ValueError, match='不足 2 个疆域层级|势力分布'):
        validate_sub1w_world_atlas({'world_map_tiers': [{'region_name': '新手村'}]}, multi_volume=True)

    missing_cast_errs = check_world_macro_atlas_substance({
        'world_map_tiers': [{'region_name': '北境青州'}, {'region_name': '中州圣城'}],
        'faction_distribution': [{'faction_name': '青云阁'}],
        'social_system_and_hierarchy': '阶层清晰',
        'scarce_resources_map': '灵脉集中于中州',
        'world_status_quo_and_crisis': '危机逼近',
    })
    assert any('core_cast_roster' in e for e in missing_cast_errs)

    placeholder_errs = check_world_macro_atlas_substance({
        'world_map_tiers': [{'region_name': '某帝国'}, {'region_name': '中州圣城'}],
        'faction_distribution': [{'faction_name': '某神秘势力'}],
        'core_cast_roster': [{'name': '萧炎'}, {'name': '某大反派'}, {'name': '药老'}],
        'social_system_and_hierarchy': '阶层清晰',
        'scarce_resources_map': '灵脉集中于中州',
        'world_status_quo_and_crisis': '危机逼近',
    })
    assert any('区域名' in e and '占位空名' in e for e in placeholder_errs)
    assert any('势力名' in e and '占位空名' in e for e in placeholder_errs)
    assert any('核心人物名' in e and '占位空名' in e for e in placeholder_errs)

    # Lone single event for multi-volume + missing anchor/chip + detached from BOTH 1W map AND 1W core_cast_roster
    detached_ev = {
        'event_title': '无根空想大战', 'event_archetype': '公开大比考核立威',
        'arena_location': '火星基地', 'participants_and_factions': '路人甲 vs 外星人',
        'required_chips_and_foreshadows': '激光剑', 'trigger_choice_and_turn': '大战反转代价',
        'protagonist_breakthrough_and_gain': '升级变强', 'irreversible_world_outcome': '基地毁灭',
    }
    bad_chain_errs = check_book_major_events_chain([detached_ev], atlas=doupo_atlas, min_count=2)
    assert any('数量过少' in e for e in bad_chain_errs)
    assert any('缺少世界沙盘锚点' in e for e in bad_chain_errs)
    assert any('缺少终局倒推接口' in e for e in bad_chain_errs)
    assert any('未锚定到 1W 世界沙盘中的任何真实区域或势力名' in e for e in bad_chain_errs)
    assert any('未出现 1W 核心人物锚定表中的任何实名人物' in e for e in bad_chain_errs)

    # A volume correction need not regenerate the already accepted major events.
    validate_sub2d_major_events(
        {'volume_roadmap': [{'volume_index': 1, 'core_conflict': '火种失控'}],
         'calibration_notes': '据第一卷人物能力修正阻力'},
        known_entities={'萧炎', '加玛帝国'}, world_macro_atlas=doupo_atlas, book_body=full_book,
    )

    cal2d = apply_sub2d_book_outline_calibration(full_book, {'book_major_events': chain})
    assert len(cal2d['book_major_events']) == 4


def test_cross_volume_2v_unlock_five_state_dormancy_and_enriched_l2_cast(tmp_path: Path) -> None:
    """Verify full cross-volume character & world lifecycle:
      1. 1W strategic roster holds future cast dormant until their volume arrives (`extract_volume_unlock_targets`).
      2. Step 2V (`run_volume_unlock_cards`) auto-triggers inside `run_volume_outline(volume_index=2)` before 3A,
         expanding new 1W regions into tactical world cards, upgrading slated 1W cast into full 2B-grade living cards,
         blocking premature finale-boss spoilers, and parking old-map cast into `dormant` WITHOUT losing history.
      3. 3A/3U/3B see newly unlocked Vol-2 cast + compact `dormant_cast_guard` (not full old-map sheets), and
         enrich T2 `volume_l2_cast` with playable living fields (`speech_and_habits`, `ability_limits`, `knowledge_scope`).
      4. `select_relevant_story_cards` parks unmentioned `dormant` cast in `dormant_names`, auto-wakes them when
         mentioned/cast, and `card_updater` permanently wakes them back to `active` upon accepted chapter writeback.
    """
    import pytest
    from nw.card_updater import apply_post_acceptance_card_updates
    from nw.cards import _body, decide_card, read_card, save_card
    from nw.config import Config
    from nw.major_event_specs import extract_volume_unlock_targets, stage_matches_volume
    from nw.models import Run
    from nw.novel_calls import JobCalls
    from nw.novel_store import Journal, start_job
    from nw.store import Store
    from nw.story_models import CardRef, StateDelta
    from nw.story_state import apply_settings, current_head, revision_state
    from nw.substep_pipeline import (
        SUB4B_SYNOPSIS_ADDENDUM,
        compile_sub2v_briefing,
        select_relevant_cards_for_chapter,
        validate_sub2v_unlock,
    )
    from nw.workflow_v2 import _active_cards, run_volume_outline

    doupo_atlas = {
        'world_map_tiers': [
            {'region_name': '加玛帝国', 'tier_level': '低阶边缘帝国', 'appear_stage': '第1卷', 'core_features_and_entry_threshold': '斗皇为巅，云岚宗与皇室鼎立', 'connected_routes': '东出黑角域赴迦南学院'},
            {'region_name': '黑角域与迦南学院', 'tier_level': '中低阶混乱强地', 'appear_stage': '第2卷', 'core_features_and_entry_threshold': '无律法黑市与天焚炼气塔并立，塔底封印陨落心炎', 'connected_routes': '借空间虫洞直通中州'},
            {'region_name': '古界与魂界', 'tier_level': '终局顶级疆域', 'appear_stage': '终卷', 'core_features_and_entry_threshold': '远古八族隐秘空间与陀舍古帝洞府', 'connected_routes': '双帝终局战场'},
        ],
        'faction_distribution': [
            {'faction_name': '云岚宗', 'region': '加玛帝国', 'tier': '第1卷', 'core_interest_and_stance': '垄断加玛帝国修炼资源', 'rival_or_ally': '与萧家敌对'},
            {'faction_name': '迦南学院内院', 'region': '黑角域与迦南学院', 'tier': '第2卷', 'core_interest_and_stance': '依托天焚炼气塔培养大陆顶尖英才，严守陨落心炎封印', 'rival_or_ally': '常年抵御黑角域悍匪联盟窥伺'},
            {'faction_name': '黑角域药皇势力', 'region': '黑角域与迦南学院', 'tier': '第2卷', 'core_interest_and_stance': '以高阶丹药笼络黑角域宗门图谋陨落心炎', 'rival_or_ally': '与迦南学院明暗对峙'},
            {'faction_name': '魂族与魂殿', 'region': '古界与魂界', 'tier': '终卷', 'core_interest_and_stance': '集齐八块古玉图谋斗帝', 'rival_or_ally': '全大陆死敌'},
        ],
        'social_system_and_hierarchy': '斗者至斗帝十阶晋升，炼药师公会与内院火能积分定资源分配。',
        'scarce_resources_map': '塔戈尔沙漠青莲地心火、迦南学院天焚炼气塔陨落心炎、古帝洞府帝品雏丹。',
        'world_status_quo_and_crisis': '斗气大陆源气枯竭，魂殿暗中伸手西北黑角域并搜捕灵魂体。',
        'core_cast_roster': [
            {'name': '萧炎', 'camp_role': '主角', 'region_and_faction': '加玛帝国·萧家', 'appear_stage': '第1卷起', 'core_motive_and_tension': '踏平退婚之辱、凭焚诀吞噬异火登顶斗帝'},
            {'name': '雅妃', 'camp_role': '首卷商业盟友', 'region_and_faction': '加玛帝国·米特尔拍卖场', 'appear_stage': '第1卷', 'core_motive_and_tension': '凭拍卖场商路周旋各方并押注萧炎潜力'},
            {'name': '韩枫', 'camp_role': '第二卷核心反派', 'region_and_faction': '黑角域与迦南学院·黑角域药皇势力', 'appear_stage': '第2卷', 'core_motive_and_tension': '弑师盗半部焚诀的叛徒，借丹药集结黑角域群雄强抢陨落心炎'},
            {'name': '苏千', 'camp_role': '第二卷关键长老', 'region_and_faction': '黑角域与迦南学院·迦南学院内院', 'appear_stage': '第2卷', 'core_motive_and_tension': '死守天焚炼气塔封印与学院根基，对萧炎从审慎考察转向托付重任'},
            {'name': '魂天帝', 'camp_role': '终局主谋', 'region_and_faction': '古界与魂界·魂族与魂殿', 'appear_stage': '终卷', 'core_motive_and_tension': '千年图谋成帝血洗中州'},
        ],
    }

    # 1) Stage matcher & deterministic 1W unlock target extraction
    assert stage_matches_volume('第1卷起', 2, total_volumes=3) is True
    assert stage_matches_volume('第2卷', 2, total_volumes=3) is True
    assert stage_matches_volume('第2卷', 1, total_volumes=3) is False
    assert stage_matches_volume('终卷', 2, total_volumes=3) is False
    assert stage_matches_volume('终卷', 3, total_volumes=3) is True

    existing_v1_worlds = [
        {'card_id': 'world_1', 'kind': 'world', 'body': {'title': '加玛帝国修炼与拍卖规矩', 'locations': '加玛帝国·乌坦城·云岚山'}},
    ]
    existing_v1_chars = [
        {'card_id': 'char_1', 'kind': 'character', 'body': {'name': '萧炎', 'character_tier': 'protagonist', 'lifecycle_status': 'active'}},
        {'card_id': 'char_2', 'kind': 'character', 'body': {'name': '雅妃', 'character_tier': 'supporting', 'lifecycle_status': 'active', 'last_known_location': '乌坦城米特尔拍卖场', 'current_state': '第30章起掌管米特尔帝都总行并暗中托人护持萧家残部'}},
    ]
    targets_v2 = extract_volume_unlock_targets(
        doupo_atlas, 2, existing_v1_worlds, existing_v1_chars, total_volumes=3,
    )
    assert [r['region_name'] for r in targets_v2['unlock_regions']] == ['黑角域与迦南学院']
    assert {c['name'] for c in targets_v2['unlock_cast']} == {'韩枫', '苏千'}
    assert [c['name'] for c in targets_v2['future_locked_cast']] == ['魂天帝']

    # 2) Step 2V validation positive & negative gates
    with pytest.raises(ValueError, match='漏解锁本卷归属的 1W 战略核心人物'):
        validate_sub2v_unlock(
            {'unlocked_character_cards': [{'name': '韩枫', 'role': '药皇', 'want': '夺陨落心炎', 'speech_and_habits': '笑里藏刀', 'ability_limits': '六品炼药师兼斗皇'}]},
            required_unlock_cast_names=('韩枫', '苏千'),
            forbidden_future_cast_names=('魂天帝',),
        )
    with pytest.raises(ValueError, match='严禁提前解锁后卷/终局远期人物'):
        validate_sub2v_unlock(
            {
                'unlocked_character_cards': [
                    {'name': '韩枫', 'role': '药皇', 'want': '夺陨落心炎', 'speech_and_habits': '笑里藏刀', 'ability_limits': '六品炼药师兼斗皇'},
                    {'name': '苏千', 'role': '大长老', 'want': '守塔', 'speech_and_habits': '威严护短', 'ability_limits': '斗宗巅峰受阵法牵制'},
                    {'name': '魂天帝', 'role': '终局反派', 'want': '成帝', 'speech_and_habits': '冷酷', 'ability_limits': '九星斗圣'},
                ]
            },
            required_unlock_cast_names=('韩枫', '苏千'),
            forbidden_future_cast_names=('魂天帝',),
        )
    with pytest.raises(ValueError, match='含占位虚词'):
        validate_sub2v_unlock(
            {'unlocked_character_cards': [{'name': '某黑角域大反派', 'role': '反派', 'want': '夺火', 'speech_and_habits': '阴冷', 'ability_limits': '斗皇'}]},
        )
    with pytest.raises(ValueError, match='档案过薄'):
        validate_sub2v_unlock(
            {'unlocked_character_cards': [{'name': '韩枫', 'role': '药皇', 'want': '夺火'}]},
        )
    with pytest.raises(ValueError, match='不可将主角卡'):
        validate_sub2v_unlock(
            {'dormant_character_ids': ['char_1']},
            protagonist_id='char_1',
        )

    # Confirm 4B prompt explicitly states T3 vs T2 card promotion redline
    assert '确需后续复用' in SUB4B_SYNOPSIS_ADDENDUM and 'new_character_cards' in SUB4B_SYNOPSIS_ADDENDUM

    # 3) Full offline Volume 2 transition: `run_volume_outline(volume_index=2)` auto-runs 2V -> 3A -> 3U -> 3B!
    proj_dir = tmp_path / 'vol2_unlock_test'
    proj_dir.mkdir(parents=True)
    store = Store(proj_dir, create=True, test_mode=False)
    store.init_project('异火登帝录')
    adopt_story(
        store,
        {'as_of_story_order': 0, 'disclosure_order': [0, 0, 0], 'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': []},
        {},
    )
    brief = store.add_brief('主角离开加玛帝国赴迦南学院夺陨落心炎战药皇韩枫', '第三人称有限视角')
    book_body = _body('plot', {
        'title': '异火登帝录',
        'text': '萧炎从加玛帝国走向黑角域与中州，凭焚诀与异火一步步破境登帝。',
        'core_selling_point': '异火吞噬破境与逆袭打脸',
        'world_macro_atlas': doupo_atlas,
        'volume_roadmap': [
            {'volume_index': 1, 'title': '第一卷·三年之约', 'chapter_span': '1-40', 'volume_master_event': {'event_title': '云岚山三年之约', 'event_archetype': '公开大比考核立威', 'arena_location': '云岚山广场', 'participants_and_factions': '萧炎 vs 纳兰嫣然与云岚宗', 'required_chips_and_foreshadows': '青莲地心火与佛怒火莲', 'trigger_choice_and_turn': '击败纳兰嫣然遭云山发难', 'protagonist_breakthrough_and_gain': '洗刷退婚之辱被迫出走黑角域', 'irreversible_world_outcome': '云岚宗与萧家决裂'}},
            {'volume_index': 2, 'title': '第二卷·黑角域与陨落心炎', 'chapter_span': '41-80', 'volume_master_event': {'event_title': '天焚炼气塔强夺陨落心炎并败韩枫', 'event_archetype': '势力围剿破局突围', 'arena_location': '黑角域与迦南学院天焚炼气塔', 'participants_and_factions': '萧炎、苏千 vs 韩枫与黑角域群雄', 'required_chips_and_foreshadows': '青莲地心火、骨灵冷火与内院磐门根基', 'trigger_choice_and_turn': '韩枫率群雄趁陨落心炎暴动强攻内院，萧炎被拖入塔底岩浆死境吞火破境', 'protagonist_breakthrough_and_gain': '炼化陨落心炎晋升斗王，彻底重创药皇韩枫', 'irreversible_world_outcome': '黑角域群雄溃败，迦南学院欠下天大人情'}},
            {'volume_index': 3, 'title': '第三卷·双帝终战', 'chapter_span': '81-120', 'volume_master_event': {'event_title': '双帝终局决战', 'event_archetype': '暗线摊牌多方博弈', 'arena_location': '古界与魂界双帝战场', 'participants_and_factions': '萧炎与天府联盟 vs 魂天帝与魂族', 'required_chips_and_foreshadows': '二十二种异火与古帝传承', 'trigger_choice_and_turn': '魂天帝吞帝丹成帝血洗中州，萧炎聚万火成炎帝反封印', 'protagonist_breakthrough_and_gain': '成就斗帝重开大陆源气', 'irreversible_world_outcome': '魂族覆灭'}},
        ],
    })
    approvals = []
    for cid, kind, body_d in (
        ('book_outline', 'plot', book_body),
        ('world_1', 'world', _body('world', {'title': '加玛帝国修炼与拍卖规矩', 'locations': '加玛帝国·乌坦城·云岚山', 'rule': '帝国以斗气境界与炼药师品阶定资源权限', 'limits': '皇室与云岚宗互相制衡'})),
        ('char_1', 'character', _body('character', {'name': '萧炎', 'role': '主角', 'character_tier': 'protagonist', 'want': '吞噬异火提升实力', 'situation': '刚从加玛帝国突围抵近黑角域边缘', 'last_known_location': '黑角域外围', 'lifecycle_status': 'active'})),
        ('char_2', 'character', _body('character', {'name': '雅妃', 'role': '米特尔拍卖场首脑', 'character_tier': 'supporting', 'want': '守住米特尔商路并在帝都站稳脚跟', 'situation': '坐镇加玛帝都米特尔总行处理云岚宗施压', 'last_known_location': '加玛帝都米特尔总行', 'current_state': '第40章末已将密信与紫金卡交托萧炎并留在加玛帝都牵制云岚宗商路', 'lifecycle_status': 'active'})),
        ('volume_1', 'volume', _body('volume', {
            'title': '第一卷·三年之约', 'goal': '赴云岚山三年之约', 'turn': '败纳兰嫣然遭云山发难',
            'ending_shift': '萧炎突围离开加玛帝国直赴黑角域迦南学院，雅妃留守帝都商路',
            'volume_stages': [
                {
                    'title': '云岚山三年之约与帝国突围', 'chapter_range': '31-40',
                    'propulsion_mode': '不可抗外力逼迫',
                    'protagonist_journey': '败纳兰嫣然遭云山发难被迫突围离境',
                    'map_unlock_trigger': {
                        'target_region_or_area': '黑角域与迦南学院',
                        'unlock_scope': '跨卷大地图',
                        'propulsion_mode': '不可抗外力逼迫',
                        'entry_threshold_and_chip': '云岚宗全境通缉逼逃 + 前文已获迦南学院入学凭证',
                        'soft_reset_and_kept_assets': '离开帝国后名声归零在黑角域重新处于底层高危环境，但完整保留青莲地心火、玄重尺、焚诀与药老底牌',
                    },
                },
            ],
            'pacing_table': [{'chapter_range': '1-40', 'chapter_start': 1, 'chapter_end': 40, 'tension_level': '重章'}],
        })),
    ):
        ref = save_card(store, {'card_id': cid, 'kind': kind, 'origin': 'model', 'body': body_d}, None)
        approvals.append(decide_card(store, ref, 'approved', 'seed v1').id)
    apply_settings(store, current_head(store), approvals, 'seed-v1-before-v2')

    # Verify compile_sub2v_briefing cleanly highlights required Vol-2 unlock cast & locked finale boss
    b2v_preview = compile_sub2v_briefing({
        'volume_index': 2,
        'book_outline': book_body,
        'unlock_targets': targets_v2,
        'existing_character_roster': [{'id': 'char_2', 'name': '雅妃', 'role': '米特尔拍卖场首脑', 'lifecycle_status': 'active', 'last_known_location': '加玛帝都米特尔总行'}],
        'existing_world_summaries': ['world_1《加玛帝国修炼与拍卖规矩》'],
    })
    assert '【必解锁·韩枫】' in b2v_preview and '【必解锁·苏千】' in b2v_preview
    assert '严禁提前建卡' in b2v_preview and '魂天帝' in b2v_preview

    canned_v2 = [
        # Call 1: Step 2V cross-volume incremental unlock!
        ('跨卷按需解锁 2V', {
            'new_world_cards': [
                {
                    'id': 'world_v2_1',
                    'title': '黑角域无律黑市与迦南学院内院火能规矩',
                    'locations': '黑角域黑印城拍卖场、迦南学院外院广场、内院天焚炼气塔与藏书阁',
                    'rule': '黑角域强者为尊弱肉强食无帝国律法兜底；迦南学院内院一切修炼时长与丹药兑换皆以火能积分结算。',
                    'limits': '天焚炼气塔深层心火炙烤灵魂，斗王以下强闯易失控焚身。',
                    'cost': '进塔修炼按时辰扣除火能，黑印城交易须防黑吃黑截杀。',
                    'factions_and_hierarchy': '迦南学院内院长老会与强榜势力对抗黑角域药皇韩枫笼络的八扇门、血宗等悍匪宗门。',
                    'secrets': [
                        {
                            'title': '天焚炼气塔底封印暴动隐患',
                            'truth': '塔底陨落心炎灵智日渐成熟，百年封印将在今年火季出现裂隙，韩枫已暗中收买内应准备里应外合。',
                            'visible_signs': '内院高阶学员近期频繁感到塔内火毒躁动、心浮气躁。',
                            'initial_knowers': '苏千与内院极少数元老；韩枫通过内应探得风声',
                            'unlock_chapter': 68,
                        }
                    ],
                }
            ],
            'unlocked_character_cards': [
                {
                    'id': 'char_v2_hanfeng',
                    'name': '韩枫',
                    'character_tier': 'core',
                    'role': '黑角域药皇（六品炼药师兼巅峰斗皇）',
                    'situation': '在黑印城以高阶破宗丹、皇极丹笼络黑角域宗门强者，暗谋强攻迦南学院夺取陨落心炎。',
                    'ongoing_affairs': '正在黑印城秘密主持黑角域群雄盟约并筹备破除内院空间封印的阵具。',
                    'want': '夺取陨落心炎并补全残缺焚诀，彻底抹除药老遗留痕迹。',
                    'ability_limits': '掌握海心焰与六品炼药术，但缺焚诀下卷且忌惮苏千坐镇内院。',
                    'knowledge_scope': '尚不知药老残魂竟藏在萧炎戒中，误以为萧炎只是加玛帝国逃出的年轻炼药师。',
                    'speech_and_habits': '表面温润如儒雅名师，谈买卖必先赠丹示好，触及焚诀或药老旧事时目光瞬间阴寒。',
                    'fear_and_bottom_line': '最惧药老尚在人世与昔日弑师丑闻败露。',
                    'ooc_redline': '绝不亲身孤军硬拼苏千，必借黑角域群雄作炮灰渔翁得利。',
                    'last_known_location': '黑角域黑印城药皇阁',
                    'asymmetric_relations': [
                        {'target_id': 'char_1', 'target_name': '萧炎', 'initial_status': 'strangers_at_ch1', 'surface_attitude': '起初视作可拉拢或顺手碾死的黑印城年轻炼药师', 'true_attitude': '一旦发现对方懂药老手法便不惜一切格杀灭口', 'knows_about_target': '不知萧炎是药老新弟子'},
                    ],
                },
                {
                    'id': 'char_v2_suqian',
                    'name': '苏千',
                    'character_tier': 'core',
                    'role': '迦南学院内院大长老（巅峰斗宗）',
                    'situation': '独自镇守天焚炼气塔封印裂隙，外防黑角域群雄窥伺、内压各长老分歧。',
                    'ongoing_affairs': '每月亲赴塔底加固封印，暗中物色能扛起内院丹药与高阶战力的新生代苗子。',
                    'want': '保住迦南学院百年基业并稳住陨落心炎封印。',
                    'ability_limits': '虽为巅峰斗宗，但须长年分心镇压塔底封印不可轻易远征黑角域。',
                    'knowledge_scope': '深知塔底封印松动与黑角域蠢动，起初不知萧炎身怀两种异火与药老传承。',
                    'speech_and_habits': '言辞简短直爽、赏罚分明，护短但极重规矩，审人先看危急时刻敢不敢担责。',
                    'fear_and_bottom_line': '绝不拿内院学员性命向黑角域悍匪妥协。',
                    'ooc_redline': '绝不会在无实据时包庇违纪学员，也不轻易把学院底牌托付外人。',
                    'last_known_location': '迦南学院内院天焚炼气塔顶层',
                },
            ],
            'dormant_character_ids': ['char_2'],
            'reactivated_character_ids': [],
            'villain_schemes': [
                {
                    'title': '黑印城结盟围攻天焚炼气塔',
                    'mastermind_name': '韩枫',
                    'motive_and_obsession': '夺陨落心炎补全焚诀',
                    'target_and_stakes': '趁火季封印松动强夺陨落心炎',
                    'stages': '高阶丹药收买血宗金银二老→安插内应探封印裂隙→趁塔暴动率众强攻内院',
                    'exposure_weakness': '黑角域各宗利益不齐且韩枫不知萧炎身怀药老真传',
                    'trigger_window': '第2卷中后段',
                }
            ],
            'npc_autonomous_events': [
                {
                    'title': '内院火能猎捕赛与强榜洗牌',
                    'actors': ['char_v2_suqian'],
                    'trigger_window': '第41-55章',
                    'offscreen_actions': '内院老生联手设伏收割新生火能，强榜前列争夺塔底修炼位',
                    'convergence_impact': '逼迫萧炎在初入内院时立威建磐门攒齐第一桶修炼筹码',
                }
            ],
        }),
        # Call 2: Step 3A Volume 2 outline (adds enriched T2 L2 cast `林修崖`)
        ('子步骤 3A', {
            'title': '第二卷·黑角域与陨落心炎',
            'opening_situation': '萧炎从加玛帝国突围抵近黑角域黑印城，须筹齐丹药筹码穿过混乱地带进入迦南学院内院。',
            'goal': '在黑角域立足并入迦南学院内院，炼化陨落心炎击溃韩枫联盟。',
            'turn': '韩枫趁陨落心炎暴动率黑角域群雄强攻天焚炼气塔，萧炎被拖入岩浆死境吞火破境反杀。',
            'ending_shift': '萧炎炼化陨落心炎晋升斗王重创韩枫，率内院援军准备重返加玛帝国清算云岚宗。',
            'volume_stages': [
                {'title': '黑印城拍卖抢残图', 'chapter_range': '41-52', 'event_archetype': '险境探索夺取筹码', 'caused_by_prev': '离开加玛帝国急需高阶身法与丹材闯黑角域', 'protagonist_journey': '萧炎在黑印城拍卖场与血宗范痨和药皇韩枫暗中竞价，借信息差夺下净莲残图与阴阳玄龙丹方并在出城伏击中反杀血宗眼线。', 'cost_and_shift': '萧炎摸清韩枫势力底细并成功抵达迦南学院外院。'},
                {'title': '内院火能猎捕与磐门立威', 'chapter_range': '53-66', 'event_archetype': '公开大比考核立威', 'caused_by_prev': '凭外院选拔名额进入迦南学院内院', 'protagonist_journey': '萧炎率新生在火能猎捕赛反抢老生火能，于天焚炼气塔结识大长老苏千并凭炼药术与强榜高手林修崖联手做大磐门。', 'cost_and_shift': '磐门站稳内院并获苏千信任进入塔底深层修炼。'},
                {'title': '塔底吞火与黑角域围剿反杀', 'chapter_range': '67-80', 'event_archetype': '势力围剿破局突围', 'caused_by_prev': '陨落心炎暴动引爆韩枫黑角域群雄总攻', 'protagonist_journey': '韩枫率黑角域群雄围攻天焚炼气塔牵制苏千，萧炎被拖入岩浆死境吞噬陨落心炎晋升斗王，破塔而出联手苏千击溃韩枫。', 'cost_and_shift': '陨落心炎归萧炎，韩枫重伤败逃，迦南学院强者愿随萧炎返帝都。'},
            ],
            'sub_arcs': [
                {
                    'id': 'sub_v2_panmen',
                    'title': '磐门丹药商路与强榜结盟线',
                    'subplot_category': '势力强援博弈',
                    'origin_type': '大事件衍生',
                    'source_and_cast': '萧炎、林修崖、苏千在迦南学院内院围绕火能与高阶丹药资源建立磐门',
                    'chapter_span': '第45-70章',
                    'concrete_steps': '靠炼制四品丹药换取火能与药材→拉拢林修崖等强榜高手共同抵御白帮压榨→在韩枫攻山时磐门成为守卫内院的关键生力军',
                    'closure_static_changes': '萧炎坐拥内院第一势力磐门与大批斗王强援；林修崖成为生死盟友；磐门丹药与强榜人手在塔底决战时直接替苏千挡住黑角域杂兵围攻。',
                },
            ],
            'volume_l2_cast': [
                {
                    'id': 'l2_v2_linxiuya',
                    'name': '林修崖',
                    'role': '迦南学院内院强榜第二高手',
                    'first_appear_chapter': 45,
                    'want': '借强敌切磋磨砺剑意并求高阶破障丹冲击斗王',
                    'own_errand': '正独自在深山捕猎六阶魔兽筹措请炼药师出手的报酬',
                    'speech_and_habits': '性情洒脱好战，见强者先拔剑试手再称兄道弟，绝不屑玩弄阴私诡计',
                    'ability_limits': '巅峰斗灵剑法凌厉，但不擅丹道且缺高阶火能渠道',
                    'knowledge_scope': '熟知内院强榜各势力恩怨与黑角域外围动线，不知萧炎来自加玛帝国',
                    'fear_and_bottom_line': '最厌恃强凌弱与背后下毒',
                    'story_connection': '先与萧炎交手相惜，后成磐门强榜盟友在韩枫攻山时助守天焚炼气塔',
                    'exit_condition': '卷末留守内院晋阶斗王，约定中州再会',
                }
            ],
        }),
        # Call 3: Step 3U Unit 1 (Ch 41-45)
        ('子步骤 3U', {
            'unit_title': '黑印城拍卖暗战局',
            'chapter_range': '第41-45章',
            'dominant_conflict_type': '信息博弈',
            'climax_and_setpiece': '萧炎在黑印城拍卖场借高阶丹药抬价逼出韩枫底细并抢先拍得残图后脱身反伏击。',
            'opponent_concrete_scheme': '韩枫借药皇名头低价压买残图并派血宗眼线在拍卖场外盯梢截杀买主。',
            'pressure_setback_and_counter': '黑印城拍卖竞价遭血宗威胁→萧炎亮出伪装炼药手法吃下抬价亏损→暗换路线在城外废峡反杀截道眼线。',
            'active_cast_and_locations': '萧炎、韩枫、林修崖｜黑印城拍卖场、黑角域废峡、迦南学院外院',
        }),
        # Call 4: Step 3B Chapters 41-45
        ('子步骤 3B', {
            'detailed_chapters': [
                {
                    'chapter_index': 41, 'title': '初入黑印城', 'tension_level': '中章',
                    'dominant_conflict_type': '信息博弈', 'present_cast_ids': ['char_1', 'char_v2_hanfeng'],
                    'locations': ['黑印城拍卖场'],
                    'protagonist_active_task': '萧炎隐匿身份进入黑印城拍卖场打探迦南学院路线与残图消息',
                    'event_progression': '萧炎戴黑袍踏入黑印城拍卖场验资入席，意外见到药皇韩枫高调坐镇贵宾席，当场辨出对方掌心异火波动与药老旧徒特征，按捺杀意悄然改换竞拍筹码。',
                    'chapter_gain_or_shift': '萧炎锁定韩枫行踪且未被察觉，筹备竞拍净莲残图。',
                },
                {
                    'chapter_index': 42, 'title': '暗价截胡', 'tension_level': '重章',
                    'dominant_conflict_type': '资源争夺', 'present_cast_ids': ['char_1', 'char_v2_hanfeng'],
                    'locations': ['黑印城拍卖场'],
                    'protagonist_active_task': '萧炎借四品丹药抵押压过韩枫手下抢拍净莲残图',
                    'event_progression': '拍卖压轴净莲残图现身，韩枫派管事压价截购，萧炎直接抛出自炼丹药抵价强行夺图，引来血宗与药皇阁两拨眼线同时锁死出口。',
                    'chapter_gain_or_shift': '净莲残图落入萧炎手但成为黑印城多方截杀目标。',
                },
                {
                    'chapter_index': 43, 'title': '峡口脱身', 'tension_level': '重章',
                    'dominant_conflict_type': '时间压力', 'present_cast_ids': ['char_1'],
                    'locations': ['黑角域废峡'],
                    'protagonist_active_task': '萧炎趁天亮前冲出黑印城封锁线反杀血宗追兵',
                    'event_progression': '萧炎借黑角域废峡地形设下火莲引爆陷阱，击溃追兵头目夺其令牌与干粮，强忍斗气透支急行赶往迦南学院边境哨卡。',
                    'chapter_gain_or_shift': '成功甩脱黑印城追杀但左肩负轻伤、丹药耗去三成。',
                },
                {
                    'chapter_index': 44, 'title': '初叩学院门', 'tension_level': '轻章',
                    'dominant_conflict_type': '制度压迫', 'present_cast_ids': ['char_1', 'char_v2_suqian'],
                    'locations': ['迦南学院外院广场'],
                    'protagonist_active_task': '萧炎凭迟到生身份接受大长老苏千临时考校换取入内院资格',
                    'event_progression': '外院执事以逾期为由欲拒萧炎门外，苏千恰巧巡查经过当场以斗气威压试探萧炎根骨与心性，见其不卑不亢特批直入内院选拔。',
                    'chapter_gain_or_shift': '萧炎获得内院选拔资格并进入苏千观察视野。',
                },
                {
                    'chapter_index': 45, 'title': '强榜遇剑客', 'tension_level': '中章',
                    'dominant_conflict_type': '信任危机', 'present_cast_ids': ['char_1', 'l2_v2_linxiuya'],
                    'locations': ['迦南学院内院入口'],
                    'protagonist_active_task': '萧炎初入内院林地遇强榜高手林修崖试剑并探明火能猎捕赛内情',
                    'event_progression': '林修崖携猎获魔核路遇萧炎，见其气息沉凝主动拔剑三招切磋，彼此印证实力后林修崖顺口点破老生猎捕伏击点并约请萧炎日后合作炼丹。',
                    'chapter_gain_or_shift': '萧炎摸清猎捕赛埋伏布局并与林修崖结下初步信任。',
                },
            ],
            'chapter_outline_summary': '萧炎黑印城夺残图识破韩枫，脱身入迦南学院获苏千准入并结识林修崖。',
            'pacing_table': [{'chapter_range': '41-45', 'tension_level': '重章', 'beat_role': '换图开局'}],
        }),
    ]

    provider = _RecordingProvider(canned_v2)
    config = Config(
        provider='offline_recorder',
        base_url='http://127.0.0.1:9999/v1',
        model='offline-v1',
        api_key_env='DUMMY_KEY',
        timeout=30.0,
        params={'temperature': 0.3, 'max_tokens': 4096},
        workspace=tmp_path,
        context_window_tokens=128000,
    )
    job_v2 = start_job(
        store,
        JobRequest(
            mode='design', branch_id='main', brief_ref=brief.version,
            budget=Budget(max_calls=12, context_char_limit=200_000, output_limit=200_000, max_revisions=1),
            design_scope='volume', planning_hierarchy=True, creative_workflow=True,
        ),
    )
    j2 = Journal(store, job_v2.id)
    calls2 = JobCalls(j2, provider, config, retry_failed=False)
    book_card_latest = [c for c in _active_cards(store, j2.head) if c['kind'] == 'plot'][-1]

    vol2_card = run_volume_outline(calls2, book_card_latest, volume_index=2)
    assert vol2_card['card_id'] == 'volume_2'
    assert len(provider.calls) == 4  # 2V + 3A + 3U + 3B

    # Verify Step 2V ran BEFORE 3A, received Vol-1 cross-volume map_unlock_trigger, and 3A received newly unlocked cast + compact dormant guard!
    prompt_2v, prompt_3a = provider.calls[0]['user'], provider.calls[1]['user']
    assert '【必解锁·韩枫】' in prompt_2v and '【必解锁·苏千】' in prompt_2v
    assert '上卷卷末跨卷换图因果接口' in prompt_2v and '完整保留青莲地心火' in prompt_2v
    assert '韩枫' in prompt_3a and '苏千' in prompt_3a
    assert '异地暂离休眠老人物' in prompt_3a and '雅妃' in prompt_3a
    assert '坐镇加玛帝都米特尔总行处理云岚宗施压' not in prompt_3a  # Old-map full situation NOT bloating Vol-2 3A!

    # Verify Store state after Vol 2 unlock + 3A/3B commit
    active_after = {c['card_id']: c for c in _active_cards(store, j2.head)}
    assert 'world_v2_1' in active_after
    assert '黑角域' in active_after['world_v2_1']['body']['title']
    assert active_after['world_v2_1']['body'].get('secrets')
    assert 'world_villain_schemes' in active_after and '韩枫' in active_after['world_villain_schemes']['body']['text']

    # Upgraded 1W Vol-2 cast have full 2B-grade living sheets + synced first_appear_chapter!
    hanfeng = active_after['char_v2_hanfeng']['body']
    suqian = active_after['char_v2_suqian']['body']
    assert hanfeng['name'] == '韩枫' and '笑里藏刀' not in hanfeng['speech_and_habits'] and '儒雅名师' in hanfeng['speech_and_habits']
    assert hanfeng['first_appear_chapter'] == 41 and hanfeng['lifecycle_status'] == 'active'
    assert suqian['name'] == '苏千' and suqian['first_appear_chapter'] == 44 and suqian['lifecycle_status'] == 'unintroduced'
    # Finale boss 魂天帝 MUST remain unmaterialized!
    assert not any(c['kind'] == 'character' and c['body'].get('name') == '魂天帝' for c in active_after.values())

    # Old-map 雅妃 is cleanly `dormant` with her Vol-1 accumulated `current_state` 100% preserved!
    yafei = active_after['char_2']['body']
    assert yafei['lifecycle_status'] == 'dormant'
    assert '第40章末已将密信与紫金卡交托萧炎' in yafei['current_state']

    # Enriched T2 L2 cast (`林修崖`) retains playable living fields (`speech_and_habits`, `ability_limits`, `knowledge_scope`, `fear_and_bottom_line`)!
    linxiuya = active_after['l2_v2_linxiuya']['body']
    assert linxiuya['name'] == '林修崖' and linxiuya['lifecycle_status'] == 'unintroduced'
    assert '拔剑试手' in linxiuya['speech_and_habits']
    assert '巅峰斗灵' in linxiuya['ability_limits']
    assert '强榜各势力' in linxiuya['knowledge_scope']
    assert '背后下毒' in linxiuya['fear_and_bottom_line']

    # 4) Verify `select_relevant_cards_for_chapter`: dormant 雅妃 is excluded on normal Vol-2 Ch 41, auto-wakes on mention!
    all_cards_now = list(active_after.values())
    sel_ch41 = select_relevant_cards_for_chapter(
        all_cards_now, chapter_index=41, chapter_cast_ids=['char_1', 'char_v2_hanfeng'],
        chapter_locations=['黑印城拍卖场'], query_blob='黑印城拍卖场竞价残图',
    )
    sel41_ids = {c['id'] for c in sel_ch41['character_cards']}
    assert 'char_1' in sel41_ids and 'char_v2_hanfeng' in sel41_ids
    assert 'char_2' not in sel41_ids  # 雅妃 parked!
    assert 'char_v2_suqian' not in sel41_ids  # 苏千 debuts Ch 44 (> 41+1), still hidden!
    assert any('雅妃' in x and '暂离休眠' in x for x in sel_ch41['dormant_names'])
    assert any('苏千' in x and '第44章' in x for x in sel_ch41['upcoming_unintroduced'])

    # Now Ch 46 mentions a secret letter from 雅妃 -> AUTO-WAKES her full latest-state card!
    sel_ch46_wake = select_relevant_cards_for_chapter(
        all_cards_now, chapter_index=46, chapter_cast_ids=['char_1'],
        query_blob='萧炎拆开从加玛帝都寄来的密信，读到雅妃暗中转送的云岚宗异动情报',
    )
    woken_map = {c['id']: c for c in sel_ch46_wake['character_cards']}
    assert 'char_2' in woken_map
    assert '第40章末已将密信与紫金卡交托萧炎' in woken_map['char_2']['current_state']

    # 5) Verify `card_updater` permanently flips `dormant` -> `active` upon accepted chapter writeback!
    ch46 = store.add_chapter(46, '帝都密信')
    sc46 = store.add_scene(ch46.id, 1, json.dumps({'story': {'story_order': 46}}))
    store.add_run(Run('r46', sc46.id, 'write', 'fake', 'test', '{}', '{}', '{}', '', 'complete', '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'))
    d46 = store.add_draft(sc46.id, '雅妃趁夜押运一批珍稀药材秘密潜赴黑印城外围，与萧炎在客栈后院接头递出加玛帝都密报。', 'complete', 'r46')
    snap = revision_state(store, j2.head)
    delta = StateDelta(
        id='delta_46', draft_id=d46.id, manifest_id='m46',
        branch_id='main', base_revision=0, sha256='0' * 64,
        operations=[
            {'op': 'set', 'holder': 'WORLD', 'entity_id': 'char_2', 'predicate': 'current_state',
             'claim': 'fact', 'new_value': '第46章亲自押运一批珍稀药材秘密潜赴黑印城外围与萧炎接头'},
        ],
        findings=[], extraction_task_id='t46_1', review_task_id='t46_2',
    )
    updates = apply_post_acceptance_card_updates(store, snap, {sc46.id: delta})
    assert any(u['card_id'] == 'char_2' for u in updates)
    c2_ref = next(row for row in snap['settings'] if row['card_id'] == 'char_2')
    c2_after = read_card(store, CardRef(c2_ref['card_id'], c2_ref['version']))['body']
    assert c2_after['lifecycle_status'] == 'active'
    assert '亲自押运一批珍稀药材' in c2_after['current_state']


def test_propulsion_modes_two_tier_map_unlock_and_dual_exit_subplots() -> None:
    """Verify 7 plot propulsion trigger modes (122.4/42.7/116.6/121.11), two-tier map-unlock triggers,
    and dual-exit mid-journey subplots across 3A / 3U / 3B / 3C."""
    import pytest
    from nw.major_event_specs import (
        PROPULSION_MODE_NAMES,
        check_chapter_propulsion_rotation,
        check_stage_propulsion_rotation,
        format_map_unlock_trigger_prose,
        normalize_map_unlock_trigger,
        normalize_propulsion_mode,
        render_propulsion_and_map_unlock_block,
    )
    from nw.substep_pipeline import (
        _batch_stage_lines,
        check_volume_chapters_substance,
        compile_sub3a_briefing,
        compile_sub3b_briefing,
        compile_sub3c_rolling_briefing,
        compile_sub3u_unit_briefing,
        format_unit_blueprint_for_chapters,
        normalize_unit_blueprint,
        normalize_volume_outline,
        validate_sub3a_volume_story,
    )

    # 1) All 7 canonical propulsion modes + alias normalization
    assert len(PROPULSION_MODE_NAMES) == 7
    assert normalize_propulsion_mode('主角自主探索') == '主角已知与自主谋划'
    assert normalize_propulsion_mode('NPC委托') == '功能NPC按身份递线'
    assert normalize_propulsion_mode('关键角色提供消息') == '关键角色带私事入局'
    assert normalize_propulsion_mode('被追杀') == '不可抗外力逼迫'
    assert normalize_propulsion_mode('意外产生支线') == '意外偶发与错位撞破'
    assert normalize_propulsion_mode('反派暗线撞入') == '世界自动运转与暗线撞入'
    assert normalize_propulsion_mode('伏笔回收') == '旧账余波与伏笔兑现'

    # 2) 3A adjacent-stage propulsion rotation gate
    dup_prop_stages = [
        {'title': '坊市谋生', 'chapter_range': '1-10', 'event_archetype': '险境探索夺取筹码', 'propulsion_mode': '功能NPC按身份递线', 'protagonist_journey': '坊市接单'},
        {'title': '码头打探', 'chapter_range': '11-20', 'event_archetype': '公开大比考核立威', 'propulsion_mode': '功能NPC按身份递线', 'protagonist_journey': '再接委托'},
    ]
    assert any('连续撞同一种推进触发方式「功能NPC按身份递线」' in e for e in check_stage_propulsion_rotation(dup_prop_stages))
    # Repetition may be diagnosed separately, but it does not invalidate the story.
    validate_sub3a_volume_story({'title': '第一卷', 'goal': '攒钱破境', 'turn': '黑市遇袭', 'volume_stages': dup_prop_stages})

    rotated_stages = [
        dup_prop_stages[0],
        {
            'title': '血宗追杀闯峡谷', 'chapter_range': '11-20',
            'event_archetype': '势力围剿破局突围', 'propulsion_mode': '不可抗外力逼迫',
            'protagonist_journey': '遭血宗追杀被迫闯入魔兽山脉深处',
            'map_unlock_trigger': {
                'target_region_or_area': '魔兽山脉青山镇',
                'unlock_scope': '卷内新区域',
                'propulsion_mode': '被追杀',
                'entry_threshold_and_chip': '雇佣车队掩护出城 + 采药人旧地图',
            },
        },
    ]
    validate_sub3a_volume_story({'title': '第一卷', 'goal': '攒钱破境', 'turn': '黑市遇袭', 'volume_stages': rotated_stages})

    # Two-tier map_unlock_trigger normalization & rendering in `_batch_stage_lines`
    mu = normalize_map_unlock_trigger(rotated_stages[1]['map_unlock_trigger'])
    assert isinstance(mu, dict) and mu['propulsion_mode'] == '不可抗外力逼迫'
    assert '魔兽山脉青山镇' in format_map_unlock_trigger_prose(mu)
    st_lines = '\n'.join(_batch_stage_lines(rotated_stages, 1, 20))
    assert '推进触发方式：不可抗外力逼迫' in st_lines
    assert '新区域/新地图解锁口：' in st_lines and '魔兽山脉青山镇' in st_lines

    # 3) 3B/3C 122.4 anti-monotone 3-consecutive-chapter propulsion gate
    def _ch_row(idx: int, pmode: str, ctype: str) -> dict[str, Any]:
        return {
            'chapter_index': idx, 'title': f'第{idx}章',
            'dominant_conflict_type': ctype,
            'propulsion_mode': pmode,
            'protagonist_active_task': '筹集炼药经费并验证配方真伪',
            'event_progression': '萧炎在黑市药铺以自炼止血散换取银钱，顺手向掌柜打听魔兽山脉采集队发车时辰并谈妥随队护卫差事。',
            'chapter_gain_or_shift': '攒够路费并拿到次日随采药队进魔兽山脉的入队凭条。',
        }

    monotone_3 = [
        _ch_row(1, '主角已知与自主谋划', '资源争夺'),
        _ch_row(2, '主角已知与自主谋划', '信息博弈'),
        _ch_row(3, '主角已知与自主谋划', '时间压力'),
    ]
    assert any('连续 3 章同用一种推进触发方式「主角已知与自主谋划」' in e for e in check_chapter_propulsion_rotation(monotone_3))
    assert not any('122.4' in e for e in check_volume_chapters_substance(monotone_3))

    varied_3 = [
        _ch_row(1, '主角已知与自主谋划', '资源争夺'),
        _ch_row(2, '功能NPC按身份递线', '信息博弈'),
        _ch_row(3, '意外偶发与错位撞破', '时间压力'),
    ]
    assert check_chapter_propulsion_rotation(varied_3) == []
    assert check_volume_chapters_substance(varied_3) == []
    norm_v = normalize_volume_outline({'title': '第一卷', 'detailed_chapters': [_ch_row(1, 'NPC委托', '资源争夺')]})
    assert norm_v['detailed_chapters'][0]['propulsion_mode'] == '功能NPC按身份递线'

    # 4) 3U blueprint normalization & formatting preserves propulsion_mode, info_source_and_entry, map_unlock_trigger & dual-exit subplots
    bp_3u = normalize_unit_blueprint({
        'unit_title': '坊市筹钱撞暗线局',
        'chapter_range': '第6-10章',
        'dominant_conflict_type': '信息博弈',
        'propulsion_mode': 'NPC情报',
        'info_source_and_entry': '主角缺钱进万药斋卖药材，掌柜姚先生因自家货车被狼头佣兵团截货急需懂药护卫，按商人利益主动开价雇佣并透露山洞采药线',
        'climax_and_setpiece': '山洞内识破狼头佣兵团暗算反夺残图',
        'map_unlock_trigger': {
            'target_region_or_area': '魔兽山脉外围山洞',
            'unlock_scope': '卷内新区域',
            'propulsion_mode': '功能NPC按身份递线',
            'entry_threshold_and_chip': '护送采药队换取路线图与进山补给',
        },
        'unit_subplots': [
            {
                'arc_id_or_title': '万药斋护货与小医仙结缘',
                'exit_mode': '途中留痕埋伏笔',
                'root_from_cast_or_world': '万药斋采药队日常出山采集高阶药材',
                'unexpected_turn': '途中撞见小医仙暗查毒经线索并遭狼头佣兵团截道',
                'closure_gain_and_mainline_key': '当单元挣齐路费并留下七彩毒经残页伏笔，约定出山后再会',
            },
        ],
    }, start_chapter=6, end_chapter=10)
    assert bp_3u['propulsion_mode'] == '功能NPC按身份递线'
    bp_txt = format_unit_blueprint_for_chapters(bp_3u)
    assert '本单元主推进触发方式' in bp_txt and '信息来源与功能人物自然入场依据' in bp_txt
    assert '新区域解锁口' in bp_txt and '出口:途中留痕埋伏笔' in bp_txt

    # The chapter plan already contains the assigned travel, when applicable.
    assert '怎样抵达' in render_propulsion_and_map_unlock_block(stage='3a')
    for st_tag in ('3u', '3b', '3c'):
        assert not render_propulsion_and_map_unlock_block(stage=st_tag)
    b3a = compile_sub3a_briefing({'volume_index': 1, 'book_outline': {'title': '测试', 'text': '主线'}})
    b3u = compile_sub3u_unit_briefing(
        {'volume_index': 1, 'start_chapter': 11, 'end_chapter': 15, 'previous_unit_blueprints': [bp_3u]},
        {'title': '第一卷', 'goal': '破境'},
    )
    b3b = compile_sub3b_briefing({'volume_index': 1, 'start_chapter': 6, 'end_chapter': 10, 'current_unit_blueprint': bp_3u}, {'title': '第一卷', 'goal': '破境'})
    b3c = compile_sub3c_rolling_briefing({'volume_index': 1, 'start_chapter': 11, 'end_chapter': 15, 'volume_title': '第一卷', 'volume_goal': '破境'})
    assert '怎样抵达' in b3a and '七大推进触发方式' not in b3a
    assert '推进触发:功能NPC按身份递线' in b3u and '七大推进触发方式' not in b3u
    assert '七大推进触发方式' not in b3b and '七大推进触发方式' not in b3c










