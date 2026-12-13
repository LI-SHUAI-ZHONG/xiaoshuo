"""v8.0 Decoupled Narrative Engine verification tests.

Verifies:
1. Information-Role Separation in `director_lens` + `compile_writer_briefing`:
   - Omniscient book/volume/villain-motive essays stripped from Step 5B actor view in valve mode
   - POV protagonist keeps full solo inner mind (daily routine, values, high-value pursuit, obsession)
   - Non-POV opponents expose ONLY observable external demeanor, errand & speech register
   - Static/Dynamic Network Camera & Speed Shots injected cleanly per scene
   - Zero duplicate `causal_order_note` printing
2. Blind-Reader Regression Critic (`blind_reader_critic.py`):
   - Catches narrator price/countdown/backstory exposition, live-time micro-choreography clutter,
     banned emotion labels ("错愕", "面上仍维持微笑"), omniscient offscreen leaks, empty-scenery opening,
     gloomy diction drift, and mechanical polite clichés
   - Passes clean, lived-in POV prose with autonomous solo thinking!
   - Builds zero-outline Blind-Reader review messages
3. Runtime KB Quality Water-Valve (`verified_excerpts.py`):
   - Rejects broken anonymization garbles (`青年收功而起，中年人问道`, `雷火馆`, `陆檬檬`) and
     mislabeled horror/monster passages in `dialogue_daily`
4. Cross-genre isolation & rule-conflict fixes:
   - `GENRE_XUANHUAN` resolves to `xuanhuan_fantasy` (`【玄幻人性与现场气口】`), zero Xianxia bleed
   - `atl_seed_xuanhuan_elder` isolated from `元婴老祖`
   - `CAST_LONE_BREAKER` adapts to `宗族破局` when `TR_JIAZU` is present
   - `VOICE_HIGH_KINETIC` no longer contradicts result-first anti-adjective rules
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from nw.blind_reader_critic import (
    build_blind_reader_review_messages,
    run_blind_reader_regression_checks,
)
from nw.cast_specs import compile_cast_spec
from nw.context.briefing_compiler import compile_writer_briefing
from nw.director_lens import clip_clean_sentence, infer_scene_camera_shot
from nw.genre_kb_bridge import get_genre_interaction_profile, get_human_nature_value_profile
from nw.pre_review_gate import run_pre_review_gate
from nw.studio.genre_kb_seed import GENRE_ATLAS_SEEDS
from nw.verified_excerpts import _excerpt_matches_slot
from nw.voice_specs import VOICE_BASES
from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT


def test_v80_information_role_separation_and_camera_shots():
    pkg = {
        'items': [
            {
                'source': 'story-spine',
                'text': json.dumps({
                    'book_mainline': '全书主线超级大段说明书，不应塞进写手提示词里诱导解说。',
                    'volume_title': '黑鸦燃血',
                    'volume_stage': '本卷大段背景总结说明书，不应塞进写手提示词。',
                    'protagonist_payoff_dna': '受压盘算→实操撬动高价值筹码→硬战破局',
                }, ensure_ascii=False),
            },
            {
                'source': 'scene:ch1',
                'text': json.dumps({
                    'title': '黑鸦旧井',
                    'pov': 'char_1',
                    'narrative_person': 'third_limited',
                    'zoom_mode': 'micro_ignition',
                    'chapter_causal_spine': '冲关受挫夜查塌方夺晶，暗沟避巡归棚验晶',
                    'solo_thinking_and_prep': '独处验明劣石无路，归棚落闩以残晶试压三年寒煞',
                    'obstacle_and_reversal': '大段后台硬阻力总结不应重复堆在写手顶部',
                    'state_delta_summary': ['冲关受挫', '夺晶避巡', '首验火印'],
                    'causal_order_note': '整章顶部重复顺序，不应在第二节再次刷屏',
                    'cast_stakes_and_cognition': [
                        {
                            'char_id': 'char_1',
                            'name': '林烬',
                            'tier_and_stance': 'L1主角',
                            'current_pursuit_and_disdain': '宁搏高纯火晶，不耗死在劣石闲差里',
                            'own_errand_converging_here': '闻落石冒雨巡井',
                        },
                        {
                            'char_id': 'char_4',
                            'name': '赵四',
                            'tier_and_stance': 'L3直接对手（反派暗手）',
                            'current_pursuit_and_disdain': '秘密动机：为周烈五十中品元石与破境丹冒险',
                            'address_and_initial_distance': '陌生死敌，见面无声下死手',
                            'own_errand_converging_here': '趁雨夜撬东岔道火晶',
                            'speech_purpose_and_art': '动作狠辣极简，闻锣低骂即撤',
                            'shared_history_or_exit': '负伤扛同伙入荒林',
                        },
                    ],
                    'chapter_script': [
                        {
                            'scene_no': 1,
                            'narrative_mode': '实时场景',
                            'scene_header': '土石棚屋与老井东岔道',
                            'camera_direction': '严格单视角紧贴林烬眼耳',
                            'action_and_natural_turn': '冲关反震后闻落石巡井，窄巷借腐木横梁设伏夺晶。',
                            'protagonist_inner_shift': '冲关再败后的沉冷盘算→撞见陌生高手的警觉权衡',
                            'causal_order_note': '先反震退炕→再闻落石出门→再吹灯伏石设伏',
                            'dialogue_filter_result': '全程无战吼无动机解释',
                        },
                        {
                            'scene_no': 2,
                            'narrative_mode': '减速延展',
                            'scene_header': '棚屋屋内独处',
                            'action_and_natural_turn': '插死门闩后独处清点伤口、以残晶首压三年寒刺并见晶背旧印。',
                            'protagonist_inner_shift': '独处验晶见寒刺初退，盯住旧印思索家族旧事',
                        },
                    ],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_1',
                'text': json.dumps({
                    'kind': 'character',
                    'name': '林烬',
                    'role': '三房偏支少年（主角）',
                    'daily_life_and_routine': '白日核矿渣修撑架，入夜粗盐擦淤脉。',
                    'values_and_worldview_scale': '实力筹码胜过虚名安稳。',
                    'high_value_pursuit': '高纯火属矿晶与族比核心名额。',
                    'obsession_or_distortion': '绝不把性命寄托在本家施舍上。',
                    'knowledge_scope': '只知黑鸦矿地形，不知郡城黑煞帮内情。',
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_4',
                'text': json.dumps({
                    'kind': 'character',
                    'name': '赵四',
                    'role': '周家探矿暗手（对手）',
                    'identity_and_appearance': '三十出头精瘦汉子，左颊旧石疤，落脚极轻。',
                    'values_and_worldview_scale': '【反派内心隐秘三观不应直喂写手】重赏惜命。',
                    'obsession_or_distortion': '【反派内心隐秘执念不应直喂写手】活人知道越少越安全。',
                    'speech_and_habits': '极少开口，下手前反握短刃。',
                    'ability_limits': '聚元五重短刃快攻。',
                }, ensure_ascii=False),
            },
        ],
    }

    briefing = compile_writer_briefing(pkg)
    # 1. Omniscient author blurbs & opponent hidden motive essays stripped!
    assert '全书主线超级大段说明书' not in briefing
    assert '本卷大段背景总结说明书' not in briefing
    assert '大段后台硬阻力总结不应重复堆在写手顶部' not in briefing
    assert '【反派内心隐秘三观不应直喂写手】' not in briefing
    assert '【反派内心隐秘执念不应直喂写手】' not in briefing
    assert '秘密动机：为周烈五十中品元石' not in briefing
    # 2. POV protagonist's rich solo inner mind PRESERVED!
    assert '白日核矿渣修撑架' in briefing
    assert '高纯火属矿晶与族比核心名额' in briefing
    assert '绝不把性命寄托在本家施舍上' in briefing
    # 3. Opponent's observable surface cues PRESERVED!
    assert '左颊旧石疤' in briefing
    assert '极少开口，下手前反握短刃' in briefing
    # 4. Static/Dynamic Network Camera & Speed Shots injected!
    assert any(tok in briefing for tok in ('动静分镜与速度［重场实演镜', '动静分镜与速度［高危交锋与试错'))
    assert any(tok in briefing for tok in ('动静分镜与速度［独处心流/实干镜', '动静分镜与速度［独处实干与盘算'))
    # 5. No duplicate Section-2 `causal_order_note` when scenes already have it!
    assert '整章顶部重复顺序，不应在第二节再次刷屏' not in briefing
    assert '先反震退炕→再闻落石出门→再吹灯伏石设伏' in briefing
    # 6. Lean positive writer prompt keeps 0 negative ban words & <=520 chars
    assert len(CHANNEL2_VALVE_WRITER_PROMPT) <= 520
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)


def test_v80_blind_reader_catches_regressions_and_passes_clean_solo_pov():
    bad_prose = (
        '黑鸦废矿夜雨不停，风从屋檐灌进来，地上满是泥水，破桌瘸腿立在墙角，窗纸被吹得哗啦作响，'
        '半块青石压着旧草席，油灯芯结了灯花，整个破屋冷清又空旷，外头山林漆黑一片。\n\n'
        '他刚踏进屋子，叹了叹气，心里盘算着这块矿晶黑市价抵得上两年份例，距离秋末族比只剩四十五天，'
        '照着这条老路苦熬三年肯定完蛋。\n\n'
        '石沟里静了下来，赤狐早趁乱窜没了影。他错愕地抬头，面上仍维持着微笑，语声沉了几分。'
        '他先把铁镐靠定在石墩边，拍掉袖口草屑，这才转身：“冒昧问一句，既如此全凭你自己拿主意。”'
    )
    rep_bad = run_blind_reader_regression_checks(bad_prose, genre_ids=['GENRE_XUANHUAN'], pov_name='林烬')
    codes = {it['code'] for it in rep_bad['issues']}
    assert not rep_bad['passed']
    assert 'BLIND_NARRATOR_EXPOSITION' in codes
    assert 'BLIND_PRESENT_TENSE_CLUTTER' in codes
    assert 'BLIND_EMOTION_LABEL_OR_TELEMETRY' in codes
    assert 'BLIND_OMNISCIENT_POV_LEAK' in codes
    assert 'BLIND_EMPTY_SCENERY_OPENING' in codes
    assert 'BLIND_MECHANICAL_POLITE_CLICHE' in codes

    # Pre-review gate surfaces blind_reader_regressions in report & handoff note!
    pre = run_pre_review_gate(None, '', bad_prose)
    assert 'blind_reader_regressions' in pre
    blocking_codes = {row['code'] for row in pre['blind_reader_regressions']['issues']
                      if row['severity'] == 'review'}
    assert 'BLIND_OMNISCIENT_POV_LEAK' in blocking_codes
    assert 'BLIND_PRESENT_TENSE_CLUTTER' not in blocking_codes
    assert '盲读读者回归体检线索' in pre['review_handoff_note']

    # Clean lived-in prose WITH autonomous solo POV thinking MUST pass 0 blocking!
    clean_prose = (
        '坡下土石棚屋里，林砚收掌吐出半口腥气，把桌角那两块发灰的青元石拨到一旁。\n\n'
        '掌心还留着石屑的凉意。去年入冬前，三叔替他换回的也是这种夹渣劣石，连熬了三个月，'
        '右臂旧伤一寸都没松动。他盯着木桌上那册翻烂的矿耗旧账，指腹蹭过东岔道那页的折角——'
        '若还守着外坊每月两块残石往下熬，明年开春一样挪不出这道矿沟。\n\n'
        '后山老井闷闷传来一声石块滑响。林砚吹灭油灯，抄起短柄铁镐推门进了夜雨。'
    )
    rep_clean = run_blind_reader_regression_checks(clean_prose, genre_ids=['GENRE_XUANHUAN'], pov_name='林砚')
    assert rep_clean['passed'], f'Clean solo POV prose falsely flagged: {rep_clean["issues"]}'
    assert rep_clean['metrics']['pov_mind_signals'] >= 1

    # Blind-reader LLM prompt contains ZERO outline & ONLY draft + prev tail
    msgs = build_blind_reader_review_messages(clean_prose, pov_name='林砚', prev_prose='上一章尾段。', genre_label='东方玄幻')
    assert len(msgs) == 2
    assert '不看大纲' in msgs[0]['content']
    assert '林砚' in msgs[1]['content']


def test_v80_kb_water_valve_and_cross_genre_isolation():
    # 1. KB Quality Water-Valve rejects broken anonymization & mislabeled horror in dialogue_daily
    broken_ex = {'scene_function': 'opening_hook', 'anonymized_text': '“陆檬檬，什么喜事？”青年收功而起，中年人问道。这座雷火馆是青年的爷爷对手所创建，老大那人，老二陆惊雷。'}
    horror_daily = {'scene_function': 'dialogue_daily', 'anonymized_text': '“快跑！”前方青皮恶鬼张开血盆大口扑向死尸堆，阴风阵阵。'}
    good_ex = {'scene_function': 'dialogue_daily', 'anonymized_text': '林长老合上手中名册，看向阶下少年：“这批矿账你核过几遍？准备明日一早去大堂递上去，还是再留一日补全人证？”'}
    assert _excerpt_matches_slot(broken_ex, 'opening_hook') is False
    assert _excerpt_matches_slot(horror_daily, 'dialogue_daily') is False
    assert _excerpt_matches_slot(good_ex, 'dialogue_daily') is True

    # 2. Xuanhuan gets Xuanhuan family — ZERO Xianxia bleed!
    ip_xh = get_genre_interaction_profile(['GENRE_XUANHUAN'])
    hn_xh = get_human_nature_value_profile(['GENRE_XUANHUAN'])
    assert ip_xh['id'] == 'xuanhuan_fantasy'
    assert '玄幻人性与现场气口' in hn_xh['step5_human_nature_cue']
    assert '仙侠人性' not in hn_xh['step5_human_nature_cue']
    assert '道友' not in ip_xh['address_and_etiquette']
    # Xianxia stays Xianxia!
    assert '仙侠人性与现场气口' in get_human_nature_value_profile(['GENRE_XIANXIA'])['step5_human_nature_cue']

    # 3. Atlas seed isolation: Xuanhuan elder has no 元婴老祖
    xh_seeds = [s for s in GENRE_ATLAS_SEEDS if 'GENRE_XUANHUAN' in (s.get('genre_tags') or ())]
    assert xh_seeds and all('元婴老祖' not in str(s) for s in xh_seeds)

    # 4. CAST_LONE_BREAKER adapts when TR_JIAZU (family clan) is active
    cs = compile_cast_spec(['GENRE_XUANHUAN'], character_mechanism_ids=['TR_JIAZU'])
    assert '孤狼' not in cs['base_name'] and '宗族' in cs['base_name']

    # 5. VOICE_HIGH_KINETIC no longer contradicts result-first / anti-adjective principles
    vk = next(v for v in VOICE_BASES if v['id'] == 'VOICE_HIGH_KINETIC')
    assert '贴切比喻' not in vk['dimensions']['register']
    assert '蓄力前兆 → 爆发撞击' not in vk['dimensions']['imagery_budget']

    # 6. Sentence-boundary clean clipping + shot classifier
    clipped = clip_clean_sentence('第一句很完整。第二句也非常长，里面有很多字用来测试是不是在句号处干净截断。', 14)
    assert clipped == '第一句很完整。'
    wide = infer_scene_camera_shot({'scene_header': '演武大坪', 'action_and_natural_turn': '数百人围观秋比测试'})
    assert wide['shot_type'] == 'WIDE_SCAN'
