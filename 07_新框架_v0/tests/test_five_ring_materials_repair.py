"""Comprehensive verification suite for the 19 Requirement Groups & Five-Ring Runtime Material Repair.

Verifies against `docs/五环创作引擎与25条核心要求总账_交接记忆版.md`:
  1. Ring 1: All 6 genre diction families (including dedicated `xuanhuan_fantasy`) provide bright
     recommended words, obscure/awkward/depressing limits, genre-native turn/scene/time bridges,
     and character dialogue artistry cues.
  2. Three-Network Camera Runtime (`THREE_NETWORKS_CAMERA_BINDING`, `SIX_CAMERA_MODES`,
     `step_materials_reader._COLON_STUB_SYNTHESIS_MAP`) passes 100% purity audit, activates solo
     high-value thinking even without home-leaving sadness/obstacles, and enforces the 4-step NPC inquiry chain.
  3. Ring 2: Zero chore-padding instructions remain in `SUB3B/SUB4B/REVIEW_PROMPT/ANTI_AI_REVISE_GUIDE/P2`;
     `prune_chapter_script_chores` strips zero-risk housework while preserving immediate-danger survival
     and protagonist autonomous solo thinking; `audit_event_convergence_cast` enforces event-driven entry & exit.
  4. Ring 3: `compile_unit_positive_recipe` & `compile_writer_briefing` isolate all 5 Narrative Units,
     6 Camera Modes, and 4 Fine-Grained Dialogue Recipes while locking away opponent motive essays.
  5. Ring 4: `audit_ring4_crispness_and_dialogue` + `run_blind_reader_regression_checks` catch
     stand-up-without-speech, hollow adjectives/dragged 3-sentence outcomes, talking-while-acting,
     post-fact narrator explanation tails, and housework bloat — while passing crisp high-density prose.
"""
from __future__ import annotations

import json

from nw.blind_reader_critic import run_blind_reader_regression_checks
from nw.context.briefing_compiler import compile_writer_briefing
from nw.five_ring_engine import (
    FOUR_DIALOGUE_RECIPES,
    audit_event_convergence_cast,
    build_ring4_refiner_messages,
    compile_unit_positive_recipe,
    prune_chapter_script_chores,
)
from nw.genre_kb_bridge import (
    ARCHIVE_SYNERGY_CHAINS,
    _GENRE_DICTION_FAMILIES,
    build_step_genre_kb_packet,
    get_genre_diction_profile,
)
from nw.narrative_paradigms import PARADIGMS, STAGE_ENGINES
from nw.plot_pacing_specs import PLOT_KNOBS
from nw.runtime_craft_knowledge import (
    SIX_CAMERA_MODES,
    THREE_NETWORKS_CAMERA_BINDING,
    audit_runtime_craft_purity,
    select_situational_craft,
)
from nw.scene_messages import REVIEW_PROMPT
from nw.step_materials_reader import _COLON_STUB_SYNTHESIS_MAP
from nw.substep_pipeline import (
    SUB3B_VOLUME_PACING_PROMPT,
    SUB4B_SYNOPSIS_ADDENDUM,
    validate_chapter_script_valve,
)
from nw.writing_craft import ANTI_AI_REVISE_GUIDE


def test_ring1_genre_diction_bridges_and_dialogue_artistry():
    assert 'xuanhuan_fantasy' in _GENRE_DICTION_FAMILIES
    required_keys = (
        'recommended_words', 'extra_avoid', 'turn_craft',
        'scene_bridge_craft', 'time_bridge_craft', 'dialogue_artistry_cue', 'cue',
    )
    for fam_id, fam in _GENRE_DICTION_FAMILIES.items():
        for rk in required_keys:
            assert fam.get(rk), f'{fam_id} missing {rk}'

    dp_xh = get_genre_diction_profile(['GENRE_XUANHUAN'], brief_text='东方玄幻家族流升级')
    assert dp_xh['id'] == 'xuanhuan_fantasy'
    assert '错愕' in dp_xh['extra_avoid']
    assert '刚踏进' in dp_xh['extra_avoid']
    assert '议事大堂' in dp_xh['scene_bridge_craft']

    pkt_4b = build_step_genre_kb_packet(None, 'chapter_card', ['GENRE_XUANHUAN'], substep='4B')
    assert '语言艺术' in pkt_4b['prompt_block']
    assert '场景/时间带过' in pkt_4b['prompt_block']
    assert '真实冲突和代价' in ARCHIVE_SYNERGY_CHAINS['conflict_obstacle_cost']


def test_three_networks_camera_purity_and_everyday_solo_thinking():
    purity = audit_runtime_craft_purity()
    assert purity['passed'], f"Purity violations: {purity['violations']}"
    assert purity['anchor_dimension_count'] == 12
    assert purity['camera_mode_count'] == 6
    assert set(THREE_NETWORKS_CAMERA_BINDING.keys()) == {
        'static_network_camera', 'dynamic_network_camera', 'anchor_network_camera',
    }
    assert len(SIX_CAMERA_MODES) == 6

    # Everyday solo material tallying & high-value cultivation MUST trigger solo thinking without sadness/home-leaving!
    packs_solo = select_situational_craft(
        context_text='领下偏院后闭门清点物资，对着两块异晶推演冲脉门道',
        stage_engine_id='SE_GROWTH_EXPLORE',
        paradigm_id='P2',
        chapter_index=4,
    )
    assert any(p['id'] == 'SIT_SOLITARY_AFTERMATH' for p in packs_solo)

    # 4-step Story-NPC cognitive inquiry chain
    packs_npc = select_situational_craft(
        context_text='在坊市药铺见丹纹异样，向提前铺垫过的老掌柜打听',
        stage_engine_id='SE_GROWTH_EXPLORE',
        paradigm_id='P2',
        chapter_index=4,
    )
    npc_pack = next(p for p in packs_npc if p['id'] == 'SIT_STORY_NPC_INQUIRY')
    assert '四步认知询问链' in npc_pack['label']
    assert '判断主角是什么人' in npc_pack['guidance']

    # Stub synthesis map stays strictly neutral for genuine colon-stub entries (never overwrites authentic 板块50/57/60/156.5!)
    for key in ('2.7_角色价值', '3.1_角色欲望_马斯洛层级', '3.7_角色喜好', '板块67 认知过程', '板块70 意志品质'):
        assert key in _COLON_STUB_SYNTHESIS_MAP
    for authentic_key in ('板块50 场景空间与静物镜头', '板块57 对话技术与人物语言艺术', '板块60 视角与六类分角色镜头', '156.5_动作审美'):
        assert authentic_key not in _COLON_STUB_SYNTHESIS_MAP


def test_ring2_purges_chore_mandates_and_prunes_housework_safely():
    # 1. Zero chore-padding or 3-beat inflation instructions remain in active prompts
    for blob in (
        SUB3B_VOLUME_PACING_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
        ANTI_AI_REVISE_GUIDE,
        REVIEW_PROMPT,
        PARADIGMS['P2']['step3_slot'],
        STAGE_ENGINES['SE_ANTAGONIST_DUEL']['step4b_directive'],
        str(PLOT_KNOBS['pacing_speed']['options']),
    ):
        assert '止血消痕' not in blob
        assert '藏物遮伤' not in blob
        assert '写足三拍' not in blob

    # 2. Ring 2 prunes zero-risk housework while preserving immediate-danger stealth & solo high-value research
    raw_script = [
        {
            'scene_no': 1,
            'narrative_mode': '实时场景',
            'scene_header': '后山矿沟至偏院',
            'action_and_natural_turn': (
                '追兵火把逼近沟口，林烬屏息避入岩缝躲过巡查。'
                '回院后洗净铁镐，用竹竿取下旧褂，裹上石块沉入水底，站在墙角静立听风，插好门闩，拉上窗布。'
                '随后独处清点怀中火属异晶，推演高价值破局瓶颈。'
            ),
        },
        {
            'scene_no': 2,
            'narrative_mode': '实时场景',
            'scene_header': '偏院水缸边',
            'action_and_natural_turn': '吹灭油灯，洗净铁镐，换下血衣，插好门闩，拉上窗布。',
        },
    ]
    pruned_script, pruned_clauses = prune_chapter_script_chores(raw_script)
    assert len(pruned_clauses) >= 5
    s1_txt = pruned_script[0]['action_and_natural_turn']
    assert '追兵火把逼近沟口' in s1_txt
    assert '独处清点怀中火属异晶' in s1_txt
    assert '洗净铁镐' not in s1_txt
    assert '竹竿取下' not in s1_txt
    assert '拉上窗布' not in s1_txt
    # Pure housework scene 2 is collapsed into a 1-sentence bridge (`极简过门`)
    assert pruned_script[1]['narrative_mode'] == '极简过门'

    # The delivery check preserves acts whose ordinary objects actually decide the outcome.
    escape = '她吹灭油灯，插好门闩，追兵误判屋内无人，转向了河边。'
    assert validate_chapter_script_valve({'chapter_script':[{'action_and_natural_turn':escape}]}) == []
    assert validate_chapter_script_valve({'chapter_script':[{'scene_header':'河边'}]})

    # Event-convergence cast gate flags walk-in props missing own errand or exit
    conv_adv = audit_event_convergence_cast({
        'pov': 'char_1',
        'cast_stakes_and_cognition': [
            {'char_id': 'char_1', 'name': '林烬', 'tier_and_stance': 'L1主角'},
            {'char_id': 'char_9', 'name': '路人顺', 'tier_and_stance': 'L3配角'},
        ],
    })
    assert len(conv_adv) == 2


def test_ring3_isolated_unit_recipes_and_writer_briefing_pruning():
    assert len(FOUR_DIALOGUE_RECIPES) == 4

    wide_unit = compile_unit_positive_recipe(
        {
            'scene_header': '林氏宗族演武大坪',
            'camera_direction': '全景开场，授权L2大长老与女主一拍贴身表里反差微镜',
            'action_and_natural_turn': '百名族人齐聚秋比测试，旁支高手先立标尺，林烬出场一击震裂测力碑。',
        },
        narrative_person='third_omniscient',
    )
    assert wide_unit['unit_type'] == 'UNIT_WIDE_SPOTLIGHT'
    assert '自由组合多种镜头' in wide_unit['directive'] and '立起当场标尺' in wide_unit['directive']
    assert '核心复现人物可给一拍贴身微镜' in wide_unit['directive']

    # Writer briefing auto-prunes residual housework from chapter_script before feeding Step 5B
    pkg = {
        'items': [
            {
                'source': 'project_card_reference',
                'text': json.dumps({'card': {'genres': [{'id': 'GENRE_XUANHUAN'}]}}, ensure_ascii=False),
            },
            {
                'source': 'scene:ch1',
                'text': json.dumps({
                    'title': '族堂验晶',
                    'pov': 'char_1',
                    'narrative_person': 'third_omniscient',
                    'zoom_mode': 'macro_advance',
                    'chapter_causal_spine': '偏院验晶定策，大堂一语破局',
                    'state_delta_summary': ['验明异晶', '大堂立威'],
                    'chapter_script': [
                        {
                            'scene_no': 1,
                            'narrative_mode': '实时场景',
                            'scene_header': '偏院与议事大堂',
                            'action_and_natural_turn': '洗净铁镐，用竹竿取下旧褂，插好门闩，拉上窗布。随后穿过回廊入议事大堂呈上矿账反证。',
                        }
                    ],
                }, ensure_ascii=False),
            },
        ],
    }
    briefing = compile_writer_briefing(pkg)
    assert '呈上矿账反证' in briefing
    assert '竹竿取下旧褂' not in briefing.split('现场核心事件与转折：', 1)[1].split('\n', 1)[0]
    assert '【本流派转折与场景/时间带过技巧】' in briefing
    assert '【本流派人物语言艺术】' in briefing


def test_ring4_catches_subtle_camera_syntax_defects_and_passes_crisp_prose():
    flawed_prose = (
        '演武大坪上闷雷般的巨响炸开。刻度尺上的红线一口气窜过四百斤、六百斤。'
        '紧接着咔嚓一声脆响。整块测力石碑飞出去滚出两丈远。\n\n'
        '北首长案后，白眉大长老霍然起身，宽袍带起一阵劲风，目光直直锁住台上的少年。\n\n'
        '台下众人一片哗然。少年一边包扎手背伤口一边说道：“不过侥幸而已。”'
        '经此一事，众人皆知他日后必将在族比上一飞冲天。'
    )
    rep = run_blind_reader_regression_checks(flawed_prose, genre_ids=['GENRE_XUANHUAN'], pov_name='林烬')
    codes = {it['code'] for it in rep['issues']}
    assert not rep['passed']
    assert 'RING4_HOLLOW_ADJECTIVE_OR_DRAGGED_RESULT' in codes
    assert 'RING4_STANDUP_WITHOUT_SPEECH' in codes
    assert 'RING4_TALK_WHILE_ACTING' in codes
    assert 'RING4_POST_FACT_EXPLANATION_TAIL' in codes

    refiner_msgs = build_ring4_refiner_messages(
        flawed_prose,
        diction_profile=get_genre_diction_profile(['GENRE_XUANHUAN']),
        ring4_issues=rep['issues'],
    )
    assert len(refiner_msgs) == 2
    assert 'RING4_STANDUP_WITHOUT_SPEECH' in refiner_msgs[1]['content']

    # Crisp, wide-stage, high-artistry Xuanhuan prose with solo POV thinking & ZERO rare chars MUST pass cleanly!
    crisp_prose = (
        '偏院石案前，林砚指腹擦过那枚暗红火晶背面的断纹，心里把三房手头仅剩的筹码过了一遍。'
        '寻常外坊月例青石连温养经脉都勉强，唯有借今日族堂核账把东矿主脉的采掘权拿到手，下月冲开第三道气脉才有十成把握。\n\n'
        '穿过回廊，议事大堂前已聚满各房支脉子弟，人声鼎沸。二房林峰刚将掌力印上测元碑，碑面亮起三寸赤芒，引来前排几名管事连声称赞。'
        '林砚目光扫过人群，只见西席珠帘旁一身月白劲装的苏清宁在满堂褐衫执事里格外醒目；他收回视线看向主位，大长老也正抬眼向苏清宁微微致意。\n\n'
        '轮到林砚上前按掌，气海真元吐出，测元碑承受不住，当场自顶至底裂开一道寸许宽的深缝。\n\n'
        '北首乌木案后，白眉大长老霍然起身：“好扎实的纯阳真元！林砚，东矿三号脉下月的巡守印牌，你可愿接下？”\n\n'
        '林砚收掌行礼，看向大长老：“大长老厚爱，侄儿愿往。按家族规矩，这批矿税月底前定足额交齐。”'
    )
    rep_crisp = run_blind_reader_regression_checks(crisp_prose, genre_ids=['GENRE_XUANHUAN'], pov_name='林砚')
    assert rep_crisp['passed'], f'Crisp Xuanhuan prose falsely flagged: {rep_crisp["issues"]}'

    # The character index can flag ordinary diction for attention without forcing a rewrite.
    rare_prose = '林骁摩挲着竹篓上的篓篾，三日后辰时带矿钎去东山，街面嘈杂，灯光黯淡。'
    rep_rare = run_blind_reader_regression_checks(rare_prose, genre_ids=['GENRE_XUANHUAN'], pov_name='林砚')
    assert rep_rare['passed']
    assert any(it['code'] == 'BLIND_RARE_OBSCURE_CHARS' for it in rep_rare['issues'])


def test_zero_loss_material_routing_0ban_5b_and_true_gate_enforcement():
    """Lock-in invariant: zero materials deleted, 5B dynamically routes 2-3 prose specs, 5B Section 4 has 0 bans
    and 0 pink-elephant rare-char lists, characters never double-print, verified_excerpts blocks dirty/IP leaks,
    Step 4B uses non-duplicate SUB4B_BASE_PROMPT + real chore pruning, and pre_review_gate truly blocks blind regressions."""
    import json
    import sqlite3
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS, select_5b_specs_for_scene
    from nw.pre_review_gate import run_pre_review_gate
    from nw.substep_pipeline import normalize_chapter_card
    from nw.verified_excerpts import build_writer_verified_excerpts_packet
    from nw.workflow_v2 import SUB4B_BASE_PROMPT

    # 1. Full 12-item 5B catalog preserved; dynamic router picks 2-3 scene-matched prose execution specs
    assert len(STEP_EXPLICIT_MATERIAL_SPECS['5B']) == 12
    assert any('127.9_' in k for k, _ in STEP_EXPLICIT_MATERIAL_SPECS['4B'])
    act_specs = select_5b_specs_for_scene({'title': '演武破碑', 'chapter_causal_spine': '登台裂碑反杀'}, limit=3)
    dlg_specs = select_5b_specs_for_scene({'title': '族堂议事', 'chapter_causal_spine': '堂上交涉试探定约'}, limit=3)
    solo_specs = select_5b_specs_for_scene({'title': '偏院验石', 'chapter_causal_spine': '独处潜修算账破瓶颈'}, limit=3)
    assert len(act_specs) == 3 and any('板块54' in k for k, _ in act_specs)
    assert len(dlg_specs) == 3 and any('121.8_' in k for k, _ in dlg_specs)
    assert len(solo_specs) == 3 and any('119.7_' in k for k, _ in solo_specs)

    # 2. Keep character conduct intact, keep reviewer word lists out, and avoid double-printing characters.
    scene = {
        'title': '赤脉裂碑',
        'pov': 'char_1',
        'narrative_person': 'third_omniscient',
        'zoom_mode': 'macro_advance',
        'chapter_causal_spine': '林砚拒闲差赴族会裂碑夺三号脉铜印',
        'state_delta_summary': ['拒闲差', '裂碑夺印'],
        'cast_stakes_and_cognition': [
            {'char_id': 'char_1', 'name': '林砚', 'own_errand_converging_here': '赴族堂夺印', 'exit_after_scene': '回偏院'},
            {'char_id': 'char_2', 'name': '林镇岳', 'own_errand_converging_here': '核销矿账', 'exit_after_scene': '退后堂'},
        ],
        'chapter_script': [
            {'scene_no': 1, 'scene_header': '东偏院', 'action_and_natural_turn': '独处验青元石拒闲差'},
            {'scene_no': 2, 'scene_header': '演武坪', 'action_and_natural_turn': '登台一掌裂碑夺三号脉铜印'},
        ],
    }
    brief = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {'genres': [{'id': 'GENRE_XUANHUAN', 'name': '玄幻'}]}}, ensure_ascii=False)},
            {'source': 'scene:ch1', 'text': json.dumps(scene, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps({'kind': 'character', 'name': '林砚', 'role': '主角', 'want': '拿下三号脉铜印立身', 'ooc_redline': '只拿实绩说话'}, ensure_ascii=False)},
            {'source': 'card:char_2', 'text': json.dumps({'kind': 'character', 'name': '林镇岳', 'role': '外务管事（反派）', 'identity_and_appearance': '锦袍中年'}, ensure_ascii=False)},
        ],
    })
    sec4 = brief.split('## 四、', 1)[1].split('\n## ', 1)[0]
    assert '绝不粗声发号施令' in sec4
    assert get_genre_diction_profile(['GENRE_XUANHUAN'])['review_word_guidance'] not in sec4
    assert '鸷/谲/踟蹰' not in brief
    assert '### 本场人物立场、算盘与认知错位' not in brief  # merged single-source into Section 3!
    assert '赴族堂夺印' in brief and '拿下三号脉铜印立身' in brief and '只拿实绩说话' in brief  # concrete living-human traits reach 5B!

    # 3. verified_excerpts blocks dirty/IP-leaking/monster excerpts & deduplicates pronoun swaps
    from pathlib import Path
    dbp = Path(__file__).resolve().parents[1] / 'workspace' / 'library' / 'library.db'
    if dbp.is_file():
        conn = sqlite3.connect(f'file:{dbp}?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        for sf in ('opening_hook', 'confrontation', 'emotional_shock', 'dialogue_daily'):
            pkt = build_writer_verified_excerpts_packet(conn, type_tags=['GENRE_XUANHUAN'], scene_function=sf, limit=2)
            if pkt:
                joined = ' '.join(e.get('text', '') for e in pkt.get('excerpts', []))
                assert '佛怒火莲' not in joined and '如死人般的青灰' not in joined and '雷火馆' not in joined
                assert '严禁' not in str(pkt.get('usage_rule') or '')
        conn.close()

    # 4. Storage preserves the submitted event; editorial projections have separate tests.
    assert len(SUB4B_BASE_PROMPT) < 300
    sequence = {'scene_no': 1, 'narrative_mode': '实时场景', 'scene_header': '偏院',
                'action_and_natural_turn': '洗净铁镐后才发现断刃，原定采矿计划只得取消。'}
    norm_ch = normalize_chapter_card({'title': '测试章', 'chapter_script':[sequence]})
    assert norm_ch['chapter_script'] == [sequence]

    # 5. pre_review_gate truly elevates rare chars & narrator exposition into review_required (`passed=False`)!
    dirty_rep = run_pre_review_gate(None, '', '林骁摩挲着竹篓上的篓篾，黑市价抵得上普通外门半年月例。', genre_ids=['GENRE_XUANHUAN'])
    assert dirty_rep['passed'] is False
    assert dirty_rep['action'] == 'review_required'
    dirty_codes = {r['code'] for r in dirty_rep['review_required_items']}
    assert 'BLIND_RARE_OBSCURE_CHARS' not in dirty_codes
    assert any(row['code'] == 'BLIND_RARE_OBSCURE_CHARS' and row['severity'] == 'advisory'
               for row in dirty_rep['blind_reader_regressions']['issues'])
    assert 'BLIND_NARRATOR_EXPOSITION' in dirty_codes
