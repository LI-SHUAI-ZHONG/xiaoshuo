# -*- coding: utf-8 -*-
"""Verification suite for v5.2 Runtime Craft Knowledge Layer, Anti-Freeze Situational Routing,
Cleaned Materials Distillation, and Cross-Step Ban Reduction."""
from __future__ import annotations

import re
from pathlib import Path

from nw.context.briefing_compiler import compile_writer_briefing
from nw.narrative_paradigms import (
    PARADIGMS,
    STAGE_ENGINES,
    STEP_EXPLICIT_MATERIAL_SPECS,
    format_paradigm_slot_for_step,
)
from nw.runtime_craft_knowledge import (
    ANCHOR_12_DIMENSIONS,
    STEP_RUNTIME_PHYSICS,
    audit_runtime_craft_purity,
    format_runtime_craft_for_step,
    select_situational_craft,
)
from nw.step_materials_reader import _is_purified_noise, retrieve_explicit_materials
from nw.studio.combo_playbooks import compile_product_dna, format_playbook_for_step
from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, PRE_WRITE_CRAFT_GUIDE


REPO_WS = Path(r"D:\搭建\07_新框架_v0\workspace")


def test_runtime_craft_layer_purity_zero_dirty_translations():
    report = audit_runtime_craft_purity()
    assert report['passed'] is True, f"Purity violations: {report['violations']}"
    assert report['anchor_dimension_count'] == 12
    assert 'ID' in ANCHOR_12_DIMENSIONS  # Repaired inline-<details> identity dimension
    assert set(STEP_RUNTIME_PHYSICS.keys()) == {'step1', 'step2', 'step3', 'step4', 'step5', 'step6'}


def test_se_life_entry_includes_m5_and_m8_without_truncation():
    se = STAGE_ENGINES['SE_LIFE_ENTRY']
    assert 'M5' in se['craft_modules']
    assert 'M8' in se['craft_modules']
    slot = format_paradigm_slot_for_step(
        PARADIGMS['P1'],
        'step4',
        stage_engine=se,
        context_text='十二岁少年告别父母离开石溪村，初听七峰门大派招徒',
        chapter_index=1,
    )
    assert 'M5·情绪蓄放与真实心理流工艺' in slot
    assert 'M8·悬念埋放、开篇方向与防剧透工艺' in slot
    assert '运行层单章调度因果' in slot
    assert '离别余波' in slot
    assert '开篇方向感' in slot


def test_situational_routing_never_freezes_other_chapter_types():
    # 1) Fast P5 morgue mystery -> gets mystery & confrontation, NEVER separation monologue
    p5_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='九号停尸间溺水尸体登记号重复，停车票时间差四小时，审讯保安对峙',
            stage_engine_id='SE_MYSTERY_CASE',
            paradigm_id='P5',
            chapter_index=1,
            max_packs=3,
        )
    ]
    assert 'SIT_MYSTERY_CLUE' in p5_packs
    assert 'SIT_SOLITARY_AFTERMATH' not in p5_packs

    # 2) Pure action/trial chapter -> gets action pack, NEVER separation monologue or opening direction (Ch 4)
    action_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='彩霞岭三千级石阶背石试炼，同辈少年咬牙攀爬抢占先机并突围',
            stage_engine_id='SE_ANTAGONIST_DUEL',
            paradigm_id='P2',
            chapter_index=4,
            max_packs=2,
        )
    ]
    assert 'SIT_ACTION_COST' in action_packs
    assert 'SIT_SOLITARY_AFTERMATH' not in action_packs
    assert 'SIT_OPENING_DIRECTION' not in action_packs

    # 3) Slow Ch 1 farewell + unfamiliar mismatch -> retains all 3 (solitary + mismatch + opening direction)
    ch1_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='深秋石溪村告别爹娘坐驴车离开，头一回听说江湖大派飞檐走壁与月钱二两，夜里车篷独处睡不着',
            stage_engine_id='SE_LIFE_ENTRY',
            paradigm_id='P1',
            chapter_index=1,
            max_packs=2,
        )
    ]
    assert 'SIT_OPENING_DIRECTION' in ch1_packs
    assert 'SIT_SOLITARY_AFTERMATH' in ch1_packs
    assert 'SIT_UNFAMILIAR_MISMATCH' in ch1_packs


def test_step_materials_reader_blocks_circular_machine_templates():
    dirty_row = {
        'path': '02_原版资料/原始资料/资料库.txt',
        'key': '板块48#起承转合',
        'excerpt': '在写作阶段按起承转合规则逐条执行；对朋友：自然运用起承转合；如不合格，重新审视。',
    }
    assert _is_purified_noise(dirty_row) is True

    # All 10 substeps explicit gold materials still resolve 100% cleanly on live read-only workspace
    if (REPO_WS / 'materials_by_step').is_dir():
        step_map = {
            '1A': 'book_outline', '1B': 'book_outline',
            '2A': 'story_cards', '2B': 'story_cards', '2C': 'story_cards',
            '3A': 'volume_outline', '3B': 'volume_outline',
            '4A': 'chapter_card', '4B': 'chapter_card',
            '5B': 'draft_chapter',
        }
        for code, sid in step_map.items():
            specs = STEP_EXPLICIT_MATERIAL_SPECS[code]
            hits = retrieve_explicit_materials(REPO_WS, sid, specs, max_chars=220, purify=True)
            assert len(hits) == len(specs), f"{code} expected {len(specs)} hits, got {len(hits)}"


def test_step5_lean_compiler_includes_old_experience_baseline_and_reduces_neg_bans():
    p1_profile = {
        'id': 'male:AT_XIANXIA:TR_FANREN',
        'label': '男频 › 仙侠 › 凡人流',
        'channel': 'male',
        'main_type': 'AT_XIANXIA',
        'tropes': ['TR_FANREN'],
        'trope_names': ['凡人流'],
    }
    dna, qa = compile_product_dna(p1_profile, target_words=1_000_000)
    pb = {'combo_id': p1_profile['id'], 'version': 1, 'locked': False, 'product_dna': dna, 'qa_rubric': qa}

    s4_txt = format_playbook_for_step(
        pb, 'chapter_card', stage_engine=STAGE_ENGINES['SE_LIFE_ENTRY'],
        context_text='离家告别去青牛镇见七峰门执事', chapter_index=1,
    )
    s5_txt = format_playbook_for_step(
        pb, 'draft_chapter', stage_engine=STAGE_ENGINES['SE_LIFE_ENTRY'],
        context_text='离家告别去青牛镇见七峰门执事', chapter_index=1,
    )
    s6_txt = format_playbook_for_step(pb, 'review_and_update', stage_engine=STAGE_ENGINES['SE_LIFE_ENTRY'])

    # Negative-ban spam & textbook jargon strictly kept out of Step 5 drafting!
    neg_re = re.compile(r'严禁|绝不|切忌|禁止|不要|勿')
    assert len(neg_re.findall(s5_txt + '\n' + PRE_WRITE_CRAFT_GUIDE)) <= 24
    assert len(neg_re.findall(s4_txt)) <= 18
    # Zero storyteller-dump or rule-ID lecture leakage in Step 5 drafting!
    for forbidden_in_s5 in ('说书人娓娓道来', '白描说书流', '大方用 1–3 段', '源自动态网', '锚点 12 维', '119.5', 'T1.12'):
        assert forbidden_in_s5 not in s5_txt, f"Unexpected lecture/storyteller leak in Step 5: {forbidden_in_s5}"
    assert '本场写作手法提醒' in s5_txt and '点出地点即可' in s5_txt
    assert '段落25法' in s4_txt and '说书' in s4_txt
    assert '旧经验落差' in s6_txt and '反说书腔' in s6_txt
    assert '废物片段清理' in ANTI_AI_REVIEW_GUIDE

    # Step 5B lean character rendering MUST include cognitive_ceiling & action-bound props,
    # while omitting design-only fields (chosen_craft/spatial_anchor/lore_exposition_seeds/scene_visuals)!
    pkg = {
        'items': [
            {
                'source': 'scene:sc_1',
                'text': '{"title":"山边石溪","pov":"char_1","characters":["char_1"],"spatial_anchor":"EMPTY_ROOM_TOUR_MARKER","chosen_craft":"DESIGN_ONLY_MARKER","chapter_script":[{"scene_no":1,"narrative_mode":"实时场景","scene_header":"初三夜｜石溪村陈家堂屋","action_and_natural_turn":"离家","rule_in_action":"外门招徒验白纸少年","concrete_anchors":["陈大柱盯着的乌木牌","包袱里两个烫手红薯"]}]}',
            },
            {
                'source': 'card:char_1',
                'text': '{"kind":"character","name":"陈安","role":"十二岁山村少年","cognitive_ceiling":"只在石溪村生活过，从未见过大镇和武林人物"}',
            },
            {
                'source': 'card:world_1',
                'text': '{"kind":"world","title":"七峰门","lore_exposition_seeds":"ENCYCLOPEDIA_LEAK_MARKER","scene_visuals":"DETACHED_SCENERY_MARKER"}',
            },
        ],
        'combo_playbook': {'guidance': s5_txt},
    }
    compiled = compile_writer_briefing(pkg)
    assert '旧世界经验与认知边界' in compiled
    assert '只在石溪村生活过' in compiled
    assert '随动作/目光带出的现场物件' in compiled and '陈大柱盯着的乌木牌' in compiled
    assert 'DESIGN_ONLY_MARKER' not in compiled
    assert 'EMPTY_ROOM_TOUR_MARKER' not in compiled
    assert 'ENCYCLOPEDIA_LEAK_MARKER' not in compiled
    assert 'DETACHED_SCENERY_MARKER' not in compiled


def test_all_six_steps_runtime_physics_non_empty():
    for st in ('step1', 'step2', 'step3', 'step4', 'step5', 'step6'):
        txt = format_runtime_craft_for_step(st, context_text='离家见大派', stage_engine_id='SE_LIFE_ENTRY', chapter_index=1)
        assert len(txt) > 80


def test_cognition_directives_and_three_new_situational_packs():
    from nw.runtime_craft_knowledge import (
        CLEAN_ZK_DIRECTIVES,
        SITUATIONAL_CRAFT_PACKS,
        format_writer_live_hint,
    )

    for key in (
        '158_角色认知阶梯',
        '147_他人视角与观察者滤镜',
        '148_149_观察权衡与立场',
        '117_认知错位',
        '121.11_配角信息承载功能',
        '120.14_主角视角与行动主脊',
        '17类功能对话筛选',
    ):
        assert key in CLEAN_ZK_DIRECTIVES, f'Missing cognition directive: {key}'

    report = audit_runtime_craft_purity()
    assert report['passed'] is True, f"Purity violations: {report['violations']}"
    assert report['situational_pack_count'] == len(SITUATIONAL_CRAFT_PACKS) == 10

    # 1) Supporting-character offscreen result colliding into protagonist node
    col_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='主角院中练桩，三叔求见被拒后闯入告知，随后决定独自上山挖药分头离场',
            stage_engine_id='SE_LIFE_ENTRY',
            paradigm_id='P1',
            chapter_index=2,
            max_packs=2,
        )
    ]
    assert 'SIT_SUPPORTING_COLLISION' in col_packs

    # 2) Story NPC 6-step natural inquiry loop
    npc_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='青牛镇外事院外茶摊，主角先寻到熟面孔杂役与管事打听招徒规矩',
            stage_engine_id='SE_LIFE_ENTRY',
            paradigm_id='P1',
            chapter_index=2,
            max_packs=2,
        )
    ]
    assert 'SIT_STORY_NPC_INQUIRY' in npc_packs

    # 3) Pre-move deliberation & close gaze (`看向`) transition
    lens_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='主角动身赴镇前权衡利弊筹码，转折处眼光看向门外做出应对并暗自盘算',
            stage_engine_id='SE_LIFE_ENTRY',
            paradigm_id='P1',
            chapter_index=2,
            max_packs=2,
        )
    ]
    assert 'SIT_LENS_DECISION_TURN' in lens_packs

    # Anti-bleed check: pure P5 morgue scene NEVER pulls supporting-collision or NPC tea-stall packs
    p5_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='九号停尸间溺水尸体登记号重复，停车票时间差四小时',
            stage_engine_id='SE_MYSTERY_CASE',
            paradigm_id='P5',
            chapter_index=1,
            max_packs=3,
        )
    ]
    assert 'SIT_MYSTERY_CLUE' in p5_packs
    assert 'SIT_SUPPORTING_COLLISION' not in p5_packs
    assert 'SIT_STORY_NPC_INQUIRY' not in p5_packs
    assert 'SIT_LENS_DECISION_TURN' not in p5_packs

    # Writer live hint stays 100% jargon-free (no rule codes or section numbers)
    hint = format_writer_live_hint(
        context_text='三叔求见被拒后闯入打断修炼告知，主角动身前权衡筹码看向门外',
        stage_engine_id='SE_LIFE_ENTRY',
        paradigm_id='P1',
        chapter_index=2,
        max_packs=3,
    )
    assert '配角撞入' in hint and '权衡与眼光转场' in hint
    for bad_jargon in ('板块158', '板块147', '120.14', '121.11', '源自动态网'):
        assert bad_jargon not in hint


def test_story_non_pov_cognition_passthrough_without_leaking_secrets():
    import json
    from nw.context.story import _filter_settings_for_pov

    pov_card = {
        'card_id': 'char_1',
        'kind': 'character',
        'body': {
            'name': '陈安',
            'role': '山村少年',
            'visibility': 'public',
            'cognitive_ceiling': '只去过两次青牛镇集市',
            'knowledge_scope': '知道三叔去外事院替自己打点名额',
        },
    }
    uncle_card = {
        'card_id': 'char_2',
        'kind': 'character',
        'body': {
            'name': '陈德顺',
            'role': '三叔',
            'visibility': 'public',
            'moral_stance': '护短务实的正派亲人长辈',
            'attitudes_by_tier': '对侄子直爽护短｜对外事院管事忍让赔笑',
            'cognitive_ceiling': '熟知青牛镇药铺行情，不懂宗门深层秘辛',
            'public_knowledge_scope': '知道外事院收徒验白纸、杂役管事看银钱办事',
            'ongoing_affairs': '打算趁天早独自上后山挖几株老参凑盘缠',
            'knowledge_scope': 'PRIVATE_AUTHOR_SECRET_MUST_NOT_LEAK',
            'asymmetric_relations': [{
                'target_id': 'char_1',
                'target_name': '陈安',
                'initial_status': 'existing_bond',
                'perceived_tier': '自小看大的实在侄子',
                'surface_attitude': '直话护短',
                'true_attitude': 'PRIVATE_INNER_WORRY_NEVER_LEAK',
                'trust': '极高',
                'shared_history': '前年冬月陈安高烧，三叔连夜踏雪背去镇上抓药',
                'connection_event': '过年带点心并揽下外事院跑腿',
            }],
        },
    }
    stranger_card = {
        'card_id': 'char_3',
        'kind': 'character',
        'body': {
            'name': '吴执事',
            'role': '外事院执事',
            'visibility': 'public',
            'moral_stance': '唯利是图的灰派门人',
            'knowledge_scope': 'PRIVATE_FACTION_PLOT',
            'asymmetric_relations': [{
                'target_id': 'char_1',
                'target_name': '陈安',
                'initial_status': 'strangers_at_ch1',
                'perceived_tier': '山村穷小子',
                'surface_attitude': '冷淡公事公办',
                'true_attitude': 'PRIVATE_KILL_INTENT',
                'shared_history': 'UNILATERAL_PORTRAIT_SECRET',
            }],
        },
    }
    sc_body = {
        'title': '三叔撞入告知',
        'pov': 'char_1',
        'narrative_person': 'third_limited',
        'characters': ['char_1', 'char_2', 'char_3'],
        'chapter_script': [{
            'scene_no': 1,
            'narrative_mode': '实时场景',
            'scene_header': '辰时｜石溪村陈家后院',
            'action_and_natural_turn': '陈安正练桩，三叔求管事被拒后闯入告知并决定上山挖药。',
        }],
    }
    filtered = _filter_settings_for_pov([pov_card, uncle_card, stranger_card], sc_body, 'char_1')
    by_id = {c['card_id']: c['body'] for c in filtered}

    # Established kin exposes POV-safe cognition, stance, ongoing business & mutually lived history
    u = by_id['char_2']
    assert u['moral_stance'] == '护短务实的正派亲人长辈'
    assert '对侄子直爽护短' in u['attitudes_by_tier']
    assert '熟知青牛镇药铺行情' in u['cognitive_ceiling']
    assert '外事院收徒验白纸' in u['public_knowledge_scope']
    assert '上后山挖几株老参' in u['ongoing_affairs']
    assert 'knowledge_scope' not in u  # Raw private knowledge_scope STILL stripped!
    u_rel = u['asymmetric_relations'][0]
    assert '前年冬月陈安高烧' in u_rel['shared_history']
    assert '过年带点心' in u_rel['connection_event']
    assert u_rel['trust'] == '极高'
    assert 'true_attitude' not in u_rel  # Private true_attitude STILL stripped!

    # Unacquainted stranger STILL hides unilateral shared_history & private secrets!
    st = by_id['char_3']
    assert st['moral_stance'] == '唯利是图的灰派门人'
    assert 'knowledge_scope' not in st
    st_rel = st['asymmetric_relations'][0]
    assert 'shared_history' not in st_rel
    assert 'true_attitude' not in st_rel

    # Compiled Step 5 writer briefing renders all unlocked living-cognition fields cleanly
    compiled = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'scene:sc_1', 'text': json.dumps(sc_body, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps(by_id['char_1'], ensure_ascii=False)},
            {'source': 'card:char_2', 'text': json.dumps(u, ensure_ascii=False)},
            {'source': 'card:char_3', 'text': json.dumps(st, ensure_ascii=False)},
        ],
    })
    assert '护短务实的正派亲人长辈' in compiled
    assert '对侄子直爽护短' in compiled
    assert '上后山挖几株老参' in compiled
    assert '前年冬月陈安高烧' in compiled
    assert 'PRIVATE_AUTHOR_SECRET_MUST_NOT_LEAK' not in compiled
    assert 'PRIVATE_INNER_WORRY_NEVER_LEAK' not in compiled
    assert 'UNILATERAL_PORTRAIT_SECRET' not in compiled


def test_spoiler_world_cards_and_excerpts_blocked_in_step5b(tmp_path: Path):
    import json
    import sqlite3
    from nw.verified_excerpts import build_writer_verified_excerpts_packet, ensure_verified_excerpt_table

    # 1) Locked future artifact world card MUST be excluded when matching forbidden_spoiler_terms!
    sc_body = {
        'title': '外事院红印',
        'pov': 'char_1',
        'characters': ['char_1'],
        'forbidden_spoiler_terms': ['青石药臼', '月露催熟', '炼气期', '筑基'],
        'chapter_script': [{'scene_no': 1, 'scene_header': '青牛镇外事院', 'action_and_natural_turn': '递牌造册'}],
    }
    compiled = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'scene:sc_2', 'text': json.dumps(sc_body, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps({'name': '陈安', 'role': '少年'}, ensure_ascii=False)},
            {'source': 'card:world_map', 'text': json.dumps({'kind': 'world', 'title': '青牛镇实景地图', 'locations': '青牛镇、外事院'}, ensure_ascii=False)},
            {'source': 'card:world_gf', 'text': json.dumps({'kind': 'world', 'title': '残旧青石药臼（卷一中段奇物）', 'rule': '月露催熟百年灵药，绝密不可提前出场'}, ensure_ascii=False)},
        ],
    })
    assert '青牛镇实景地图' in compiled
    assert '残旧青石药臼（卷一中段奇物）' not in compiled
    assert '绝密不可提前出场' not in compiled

    # 2) Verified excerpts containing forbidden_spoiler_terms MUST be filtered out!
    dbp = tmp_path / 'vex.db'
    conn = sqlite3.connect(str(dbp))
    conn.row_factory = sqlite3.Row
    ensure_verified_excerpt_table(conn)
    conn.execute(
        """INSERT INTO verified_corpus_excerpts
           (id, book_id, chapter_index, start_offset, end_offset, source_sha256,
            excerpt_text, anonymized_text, type_tags_json, scene_function,
            learn_what, do_not_copy, verification_json, status, created_at)
           VALUES (?, 'bk1', 1, 0, 30, 'sha1', ?, ?, '["GENRE_XIANXIA"]', 'dialogue_daily',
                   '对白', '勿抄', '{}', 'verified', '2026-12-07T00:00:00Z')""",
        (
            'vex_spoiler',
            '“前辈没弄错吧，筑基期修士怎会和炼气期小修士纠缠？”',
            '“前辈没弄错吧，筑基期修士怎会和炼气期小修士纠缠？”',
        ),
    )
    conn.execute(
        """INSERT INTO verified_corpus_excerpts
           (id, book_id, chapter_index, start_offset, end_offset, source_sha256,
            excerpt_text, anonymized_text, type_tags_json, scene_function,
            learn_what, do_not_copy, verification_json, status, created_at)
           VALUES (?, 'bk1', 1, 0, 30, 'sha2', ?, ?, '["GENRE_XIANXIA"]', 'dialogue_daily',
                   '对白', '勿抄', '{}', 'verified', '2026-12-06T00:00:00Z')""",
        (
            'vex_clean',
            '“掌柜的，这一碗粗茶两文钱，镇口马车什么时候发？”',
            '“掌柜的，这一碗粗茶两文钱，镇口马车什么时候发？”',
        ),
    )
    conn.commit()
    pkt = build_writer_verified_excerpts_packet(
        conn, type_tags=['GENRE_XIANXIA'], scene_function='dialogue_daily',
        limit=2, forbidden_terms=['炼气期', '筑基'],
    )
    conn.close()
    assert pkt is not None
    ids = [e['id'] for e in pkt['excerpts']]
    assert 'vex_clean' in ids
    assert 'vex_spoiler' not in ids

    # 3) Supporting collision triggers reliably in Ch 2 alongside opening direction!
    ch2_packs = [
        p['id']
        for p in select_situational_craft(
            context_text='三叔被周管事退礼被拒后推门进来闯入告知，拿药锄决定独自上山挖药分头离场',
            stage_engine_id='SE_LIFE_ENTRY',
            paradigm_id='P1',
            chapter_index=2,
            max_packs=3,
        )
    ]
    assert 'SIT_SUPPORTING_COLLISION' in ch2_packs


def test_material_valve_channels_and_u1_to_u6_sealed(tmp_path: Path):
    """Verify 3-Channel Dynamic Material Valve integration + U1–U6 fixes end-to-end."""
    import json
    import re
    from pathlib import Path as _P
    from nw.context.briefing_compiler import _clean_scene_header_location, compile_writer_briefing
    from nw.fact_ledger import build_writer_fact_ledger_packet, upsert_fact_entry
    from nw.materials.evidence import review_result
    from nw.models import Draft, Run
    from nw.spot_fix import route_repair_scope
    from nw.store import Store
    from nw.substep_pipeline import check_volume_chapters_substance, merge_chapter_card_substeps, normalize_chapter_card
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1) U1: pure-location scene_header strips leading timestamps & has_script hides time_and_span
    assert _clean_scene_header_location('深秋初四未时｜顺风酒楼后院｜石桌茶礼') == '顺风酒楼后院'
    assert _clean_scene_header_location('次日五更｜青牛镇外事院侧门') == '青牛镇外事院侧门'
    assert _clean_scene_header_location('偏厅') == '偏厅'

    # 1b) normalize_chapter_card & merge_chapter_card_substeps MUST preserve turn_lens_and_foreshadow & dialogue_filter_result
    norm_card = merge_chapter_card_substeps(
        {'title': '外事院红印', 'pov': 'c1', 'forbidden_spoiler_terms': ['孙老药师']},
        {
            'title': '第2章',
            'chapter_causal_spine': '三叔递牌被卡转而凑银，陈安携牌探外事院',
            'cast_stakes_and_cognition': [{'name': '陈德顺', 'tier_and_stance': '镇上掌柜｜护短'}],
            'chapter_script': [{
                'scene_no': 1,
                'scene_header': '顺风酒楼后院',
                'action_and_natural_turn': '三叔报被拒并离场。',
                'turn_lens_and_foreshadow': '陈安盯紧院门算准申时死线。',
                'dialogue_filter_result': '去说教与空宽慰，留实用规矩。',
            }],
        },
    )
    assert norm_card['chapter_causal_spine'].startswith('三叔递牌被卡')
    assert norm_card['cast_stakes_and_cognition'][0]['name'] == '陈德顺'
    assert norm_card['chapter_script'][0]['turn_lens_and_foreshadow'] == '陈安盯紧院门算准申时死线。'
    assert norm_card['chapter_script'][0]['dialogue_filter_result'] == '去说教与空宽慰，留实用规矩。'

    # 2) Channel 1 + U1 + U2 + U4 + U6 inside compiled writer briefing
    pkg = {
        'items': [
            {
                'source': 'story-spine',
                'text': json.dumps({
                    'book_mainline': '山村少年踏出山沟闯入江湖；中段偶得残旧青石药臼踏入修仙大道',
                    'core_mystery_hook': '地方武门为何到穷村招人；核心道具：残旧青石药臼',
                    'volume_stage': '开局处境：石溪村秋税逼人；本卷目标：闯七峰门招徒并在百草园反杀孙老药师',
                }, ensure_ascii=False),
            },
            {
                'source': 'scene:ch2',
                'text': json.dumps({
                    'title': '外事院红印',
                    'pov': 'c1',
                    'narrative_person': 'third_limited',
                    'time_and_span': '深秋初四未时至夜二更',
                    'location': '顺风酒楼后院、七峰门外事院',
                    'allowed_disclosure': '陈安已知药车受损；不知青石药臼、孙老药师与修仙界。',
                    'forbidden_spoiler_terms': ['青石药臼', '炼气期', '筑基', '孙老药师', '百草园'],
                    'chapter_causal_spine': '三叔递牌被卡转而凑银，陈安携牌探外事院借药桶线索与护卫验伤直破门房盘剥',
                    'cast_stakes_and_cognition': [
                        {
                            'char_id': 'c2',
                            'name': '陈德顺',
                            'tier_and_stance': '镇上掌柜｜护短自己人',
                            'ongoing_affair_and_stake': '结清席面账并凑保金，绝不动哥嫂五百文',
                            'knows_and_blindspot': '知吴执事急要石溪村名额，不知后山破庙旧事',
                            'shared_history_or_exit': '前年雪夜背侄子二十里抓药；拎黄精去药行折现离场',
                        }
                    ],
                    'chapter_script': [
                        {
                            'scene_no': 1,
                            'narrative_mode': '实时场景',
                            'scene_header': '深秋初四未时｜顺风酒楼后院',
                            'bridge_in': '陈安正在柴房码齐六只粗竹篓，院门推开三叔拎退礼闯入。',
                            'action_and_natural_turn': '三叔报被拒并拎货奔药行离场，陈安掂量时限后揣牌出门。',
                            'turn_lens_and_foreshadow': '陈安看向晃动院门算准申时死线，决定先去探底。',
                            'dialogue_filter_result': '去说教与空宽慰，留实用规矩与前年雪夜旧事。',
                            'exit_momentum': '陈安揣牌奔外事院。',
                        }
                    ],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:c3',
                'text': json.dumps({
                    'name': '吴守仁',
                    'role': '外事院执事',
                    'cognitive_ceiling': '熟谙镇上收徒盘剥门道；不知后山孙老药师涉足炼气期秘密。',
                }, ensure_ascii=False),
            },
            {
                'source': 'card:world_2',
                'reason': '本场确认世界设定',
                'text': json.dumps({
                    'title': '凡俗武林与修仙暗阶秩序',
                    'rule': '世俗江湖只知外家拳脚与内家真气；踏入炼气期与筑基须具灵根。',
                    'limits': '凡俗武功练至极境亦难敌炼气期修士。',
                }, ensure_ascii=False),
            },
            {
                'source': 'expression-craft',
                'text': json.dumps([
                    {
                        'category_name': '阶层分寸',
                        'title': '借器物显威压',
                        'before_ai': '执事十分威严，让少年感到害怕。',
                        'after_craft': '方印轻轻一压，原本往前探半步的少年把后半句话咽了回去。',
                    },
                    {
                        'category_name': '修仙泄底',
                        'title': '筑基灵压',
                        'before_ai': '筑基修士很强',
                        'after_craft': '筑基威压横扫全场',
                    },
                ], ensure_ascii=False),
            },
        ]
    }
    briefing = compile_writer_briefing(pkg)
    # U1: no time_and_span, pure-location scene_header
    assert '故事时间与跨度' not in briefing
    assert '#### 场 1［实时场景］｜顺风酒楼后院' in briefing
    assert '深秋初四未时｜' not in briefing
    # Channel 1 + U2 + U6 fields rendered cleanly
    assert '本章一句话因果主轴：三叔递牌被卡' in briefing
    assert '本场人物立场、算盘与认知错位' in briefing
    assert '陈安看向晃动院门' in briefing
    assert '本场对话要义与态度：去说教与空宽慰' in briefing
    # Channel 2 soft expression craft rendered & spoiler card filtered out
    assert '具象表达软示范' in briefing
    assert '借器物显威压' in briefing
    assert '筑基灵压' not in briefing
    # U4: ALL locked spoilers scrubbed from story_spine & non-item world card (except the explicit lock list line itself)
    body_no_lock = '\n'.join(ln for ln in briefing.splitlines() if '本章暂未解锁机密词' not in ln)
    for leaked in ('青石药臼', '炼气期', '筑基', '孙老药师', '百草园'):
        assert leaked not in body_no_lock, f'Spoiler term {leaked} leaked into briefing!'
    assert '世俗江湖只知外家拳脚与内家真气' in body_no_lock

    # 3) U4 fact_ledger: delayed golden finger & forbidden_terms filtered out in Ch1-2
    store = Store(tmp_path / 'fl_test', create=True, test_mode=True)
    store.init_project('测试书')
    upsert_fact_entry(
        store,
        name='陈安金手指',
        category='term',
        first_chapter=9,
        planned_reveal_chapter=9,
        reader_known='残旧青石药臼（卷一中段第9-12章才偶得，当前完全未知）',
        full_truth='夜露催熟灵药',
    )
    upsert_fact_entry(
        store,
        name='五百文家底',
        category='number',
        first_chapter=1,
        reader_known='500文铜钱',
    )
    pkt_ch2 = build_writer_fact_ledger_packet(
        store, chapter_index=2, scene_text='石溪村 铜钱', forbidden_terms=['青石药臼'],
    )
    assert pkt_ch2 is not None
    joined_fl = '\n'.join(pkt_ch2['lines'])
    assert '五百文家底' in joined_fl
    assert '青石药臼' not in joined_fl

    # 4) Channel 2 System Prompt: 0 negative ban words!
    neg_re = re.compile(r'严禁|绝不|切忌|禁止|不要|勿')
    assert len(neg_re.findall(CHANNEL2_VALVE_WRITER_PROMPT)) == 0

    # 5) U3 Step 3 substance gate flags empty trailer chapters, passes solid causal chapters
    bad_3b = check_volume_chapters_substance([
        {'chapter_index': 1, 'event_progression': '坐堂屋听人预告以后要招徒，听完介绍后回屋睡觉。', 'chapter_gain_or_shift': ''},
    ])
    assert len(bad_3b) >= 2
    good_3b = check_volume_chapters_substance([
        {
            'chapter_index': 1,
            'chapter_causal_spine': '里正拿免税强征人头，三叔押粮车保名免租，陈安权衡后登车赴青牛镇',
            'protagonist_active_task': '交租谷并保住父亲免服采石役',
            'event_progression': '晒谷场里正推回铜钱强征名额，三叔当场出银补租改保陈安，陈安权衡后抓包袱上车并发现官道被炭灰涂掉的告示。',
            'chapter_gain_or_shift': '免去父亲采石役并取得顺风酒楼保送乌木牌赴青牛镇',
        }
    ])
    assert good_3b == []

    # 6) U5: workflow_v2 no longer queries blacklisted 122.10
    wf_src = _P(r'D:\搭建\07_新框架_v0\src\nw\workflow_v2.py').read_text(encoding='utf-8')
    assert '122.10 推进速度控制' not in wf_src
    assert '122.10 推进与信息量' not in wf_src

    # 7) Channel 3: PASS_UNTOUCHED + excerpt_anchor spot-fix routing + review_result schema
    draft_txt = (
        '第一段正常开篇，晒谷场石碾旁围着半村人，里正把红印文书按在石面上。\n\n'
        '第二段这里有个穿帮问题，把早上说成了傍晚。\n\n'
        '第三段陈德顺跳下运粮驴车，把乌木牌直接递到里正眼前，顺手替陈大柱解了围。\n\n'
        '第四段陈安攥着包袱带子，先把家里薄田和采石差的利害在心里过了一遍，才点头上车。\n\n'
        '第五段驴车驶过山坳，镇外石墩上那张被炭灰涂抹的招徒告示在风里啪啪作响。'
    )
    assert route_repair_scope({'verdict': 'PASS_UNTOUCHED', 'recommendation': 'pass'}, draft_text=draft_txt)['scope'] == 'pass_untouched'
    routed = route_repair_scope(
        {
            'recommendation': 'revise',
            'verdict': 'NEEDS_SURGICAL_FIX',
            'repair_scope': 'local',
            'notes': '局部时序穿帮',
            'issues': [{'flaw_type': 'speaker_or_logic_error', 'excerpt_anchor': '把早上说成了傍晚', 'diagnosis': '改为午后'}],
        },
        draft_text=draft_txt,
    )
    assert routed['scope'] == 'local'
    assert routed['plan']['ranges'][0]['start_paragraph'] == 1
    from types import SimpleNamespace
    dummy_draft = Draft('d1', 's1', 'b1', 0, draft_txt, 'sha', '2026-01-01T00:00:00Z')
    dummy_run = SimpleNamespace(
        output_text=json.dumps({
            'recommendation': 'pass',
            'verdict': 'PASS_UNTOUCHED',
            'notes': '人物鲜活，推进干净，直接放行。',
            'core_changes': [],
            'issues': [],
        }, ensure_ascii=False),
    )
    parsed_rev = review_result(dummy_run, None, dummy_draft, None)
    assert parsed_rev['verdict'] == 'PASS_UNTOUCHED'
    assert parsed_rev['recommendation'] == 'pass'


def test_wazhongqing_valve_state_delta_lean_step5_and_vex_fix(tmp_path: Path):
    """Verify full WaZhongQing Material Valve parity: zoom_mode, state_delta, lean Step 5B, and vex OCR fallback."""
    import json
    import sqlite3
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.substep_pipeline import validate_chapter_script_valve
    from nw.verified_excerpts import build_writer_verified_excerpts_packet, ensure_verified_excerpt_table

    # 1) validate_chapter_script_valve rejects missing state_delta & macro micro-actions, passes real plot deltas
    bad_card = {
        'zoom_mode': 'macro_advance',
        'chapter_causal_spine': '等待发车',
        'state_delta_summary': [],
        'cast_stakes_and_cognition': [{'name': '陈安'}],
        'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': '对折两下租谷单，又拭去茶水并摞齐麻袋。'}],
    }
    errs = validate_chapter_script_valve(bad_card)
    assert len(errs) >= 3

    good_card = {
        'zoom_mode': 'macro_advance',
        'chapter_causal_spine': '陈安带伤闯石渠抢进外门试力，功亏一篑落入杂役后被药谷执事当众截胡改派',
        'state_delta_summary': ['过石渠救同伴伤手失先机', '试力举第四档伤口崩裂落选内门', '当众盖印改派后山药谷'],
        'cast_stakes_and_cognition': [
            {'name': '陈安', 'tier_and_stance': '山村少年'},
            {'name': '魏执事', 'tier_and_stance': '外门执事'},
        ],
        'chapter_script': [{
            'scene_no': 1,
            'scene_header': '石渠双闸',
            'compressed_skip': '前夜赶路与排队验名一句带过',
            'state_delta': '拉回同伴却割裂左掌，失掉先交号位次',
            'key_plot_actions': ['双闸急流中捞住同伴衣袖', '左掌拖过石沿割裂'],
            'action_and_natural_turn': '激流撞人，捞人伤手。',
        }],
    }
    assert validate_chapter_script_valve(good_card) == []

    # 2) Lean Step 5B under valve digestion suppresses redundant combo wall, world trivia & character essays
    pkg = {
        'items': [
            {'source': 'scene:ch2', 'text': json.dumps(good_card, ensure_ascii=False)},
            {
                'source': 'card:c1',
                'text': json.dumps({
                    'name': '陈安',
                    'role': '少年',
                    'public_persona': '踏实沉稳',
                    'text': 'VERBOSE_BIO_SHOULD_BE_SUPPRESSED_IN_VALVE_MODE',
                    'asymmetric_relations': [{'target_name': '魏执事', 'shared_history': 'VERBOSE_REL_SUPPRESSED'}],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:w1',
                'text': json.dumps({
                    'title': '青牛镇物价与风土',
                    'locations': '石渠、试力场',
                    'rule': '内门只取前六名，同档按出渠先后排序。',
                    'time_and_terminology': 'TRIVIA_NOODLES_SIX_COINS_SUPPRESSED',
                }, ensure_ascii=False),
            },
            {
                'source': 'combo-playbook',
                'text': json.dumps({'guidance': 'VERBOSE_COMBO_RULE_WALL_SUPPRESSED'}, ensure_ascii=False),
            },
        ],
    }
    briefing = compile_writer_briefing(pkg)
    assert '本章镜头节奏：macro_advance' in briefing
    assert '本章不可逆状态位移链：过石渠救同伴伤手失先机' in briefing
    assert '幕后略过项（直接跳过不细演）：前夜赶路与排队验名一句带过' in briefing
    assert '本场不可逆结果位移：拉回同伴却割裂左掌' in briefing
    assert '本场剧情关键动作/决定性物证：双闸急流中捞住同伴衣袖' in briefing
    assert '内门只取前六名' in briefing
    assert 'VERBOSE_BIO_SHOULD_BE_SUPPRESSED_IN_VALVE_MODE' not in briefing
    assert 'VERBOSE_REL_SUPPRESSED' not in briefing
    assert 'TRIVIA_NOODLES_SIX_COINS_SUPPRESSED' not in briefing
    assert 'VERBOSE_COMBO_RULE_WALL_SUPPRESSED' not in briefing

    # 3) Verified excerpts OCR quote (“...“) & clean fallback work cleanly without spoiling
    dbp = tmp_path / 'vex_ocr.db'
    conn = sqlite3.connect(str(dbp))
    conn.row_factory = sqlite3.Row
    ensure_verified_excerpt_table(conn)
    conn.execute(
        """INSERT INTO verified_corpus_excerpts
           (id, book_id, chapter_index, start_offset, end_offset, source_sha256,
            excerpt_text, anonymized_text, type_tags_json, scene_function,
            learn_what, do_not_copy, verification_json, status, created_at)
           VALUES ('vex_ocr_dlg', 'bk1', 1, 0, 40, 'sha1', ?, ?, '["GENRE_XIANXIA"]', 'dialogue_daily',
                   '对白', '勿抄', '{}', 'verified', '2026-12-07T00:00:00Z')""",
        (
            '“此鼎是不是石兄所说之物，我也不太清楚。眼下要紧的还是先验货。“中年人笑了一笑，说道。',
            '“此鼎是不是石兄所说之物，我也不太清楚。眼下要紧的还是先验货。“中年人笑了一笑，说道。',
        ),
    )
    conn.commit()
    pkt = build_writer_verified_excerpts_packet(
        conn, type_tags=['GENRE_XIANXIA'], scene_function='confrontation', limit=2, forbidden_terms=['筑基', '炼气期'],
    )
    conn.close()
    assert pkt is not None and pkt['excerpts'][0]['id'] == 'vex_ocr_dlg'


def test_l1_to_l11_restored_materials_and_clarity_anchor(tmp_path: Path) -> None:
    """Verify all 11 restored materials & clarity mechanisms (L1–L11) without textbook ID or spoiler leaks."""
    import json
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.stage_briefings import compile_plan_briefing, format_project_card_prose
    from nw.pre_review_gate import run_pre_review_gate
    from nw.step_materials_reader import retrieve_explicit_materials, retrieve_step_materials

    # L6: Colon-stub hydration rescues 7.2/7.4/7.7/2.7/2.3 from read-only raw source in memory
    if (REPO_WS / 'materials_by_step').is_dir():
        rescued = retrieve_explicit_materials(
            REPO_WS,
            'draft_chapter',
            (
                ('7.2_情感在对话中的呈现', '对话里藏住真实情绪'),
                ('7.4_情感与身体反应', '借真实生理反应写情绪'),
                ('7.7_情感铺垫-释放距离', '铺垫到位再释放'),
                ('2.7_角色价值', '每个角色有不可替代功能'),
                ('2.3_角色动作', '动作服务人物目标'),
            ),
            max_chars=260,
            purify=True,
        )
        assert len(rescued) == 5, f"L6 expected 5 rescued entries, got {[r['key'] for r in rescued]}"
        assert all(len(r['excerpt']) >= 35 for r in rescued)

        # L1: 5B explicit specs include 板块54 快节奏短句 & 156.5_动作审美 and all resolve cleanly
        specs_5b = STEP_EXPLICIT_MATERIAL_SPECS['5B']
        assert any('板块54' in k for k, _ in specs_5b)
        assert any('156.5_动作审美' in k for k, _ in specs_5b)
        got_5b = retrieve_explicit_materials(REPO_WS, 'draft_chapter', specs_5b, max_chars=220, purify=True)
        assert len(got_5b) == len(specs_5b)

        # L7: Step 6 perspective & knowledge-boundary file (`06_审稿与更新/视角与知情边界核查.jsonl`) is retrievable
        pov_hits = retrieve_step_materials(
            REPO_WS,
            'review_and_update',
            '视角 知情 边界 信息 披露 盲区',
            functional_hint='视角与知情边界核查',
            limit=2,
            purify=True,
        )
        assert len(pov_hits) >= 1 and any('视角与知情边界核查' in str(h.get('source_file') or '') for h in pov_hits)

    # L8: compact_concept_guide skips header/public-canon boilerplate and preserves concrete genre rules
    proj_ref = {
        'card': {
            'title': '青阳破壁录',
            'genres': [{
                'id': 'GENRE_XIANXIA',
                'name': '仙侠',
                'concept_guide': (
                    '【仙侠·类型概念提示（模糊参考，防跑偏）】\n'
                    '可自然借鉴的公域与类型常识（非特定作品独创，可按本作需要改写）：封神/西游/洪荒等公域母题。\n'
                    '防跑偏：道争与资源账本并重，位阶压迫靠气机礼数与宗门规矩自然呈现。\n'
                    '宗门阶层架构：外门、内门、真传与长老各司其职，资源按功劳配额发放。'
                ),
            }],
        },
    }
    compact_prose = format_project_card_prose(proj_ref, compact_concept_guide=True)
    assert '道争与资源账本并重' in compact_prose
    assert '宗门阶层架构' in compact_prose
    assert '封神/西游/洪荒' not in compact_prose

    # L9: Step 4 briefing renders `step3_chosen_craft` from volume outline payload
    step4_b = compile_plan_briefing('chapter_card', {
        'volume_title': '第一卷·七峰试力',
        'chapter_index': 2,
        'chapter_plan': {'title': '青石高台', 'goal': '当众破力碑夺甲等'},
        'step3_chosen_craft': '大空间宽幅切换 + 123.26 高潮前置亮牌',
    })
    assert '大空间宽幅切换 + 123.26 高潮前置亮牌' in step4_b

    # L1/L2/L3/L5/L11: Step 5B valve briefing keeps spotlight, camera_plan, clean craft cues, and clear cadence
    # while emitting ZERO textbook rule codes (`板块49`, `156.5_`) and ZERO locked spoiler terms!
    scene_v = {
        'title': '青石高台破碑',
        'pov': 'char_1',
        'paradigm_id': 'P1',
        'zoom_mode': 'macro_advance',
        'chapter_causal_spine': '陈安当众一掌震裂测力石碑夺外门魁首，逼得偏私执事改口授令',
        'state_delta_summary': ['过百级玉阶进演武大坪', '当众震裂测力石碑惊动高台三长老', '当场夺甲等玉牌改写杂役命运'],
        'chapter_payoff': '千人演武大坪上陈安一掌震裂五百斤测力碑，压服嘲讽并让高台长老起身夺人（注：绝不提前泄露筑基老怪）',
        'payoff_type': '当众逆袭破局',
        'camera_plan': '千人演武坪全景→石碑裂纹特写→高台长老起身俯瞰',
        'leverage_note': '青玉残片发烫护脉助他发力，仍不暴露青玉老祖底细',
        'forbidden_spoiler_terms': ['筑基老怪', '青玉老祖'],
        'cast_stakes_and_cognition': [{'name': '陈安', 'tier_and_stance': '山村少年'}],
        'chapter_script': [{
            'scene_no': 1,
            'scene_header': '七峰门外门千人演武大坪',
            'state_delta': '陈安一掌震裂测力石碑，从垫底杂役跃升甲等首位',
            'key_plot_actions': ['踏上三丈青石高台', '一掌拍裂五百斤测力碑'],
            'action_and_natural_turn': '石碑裂开，全场鸦雀无声，高台三名长老齐齐起身。',
        }],
    }
    pkg_5b = {
        'pov': 'char_1',
        'items': [
            {'source': 'story-spine', 'text': json.dumps({
                'book_mainline': '山村少年闯七峰仙门争一线生机',
                'protagonist_payoff_dna': '临危不怯、一击破局，在众目睽睽下凭硬实力翻盘',
            }, ensure_ascii=False)},
            {'source': 'scene:ch2', 'text': json.dumps(scene_v, ensure_ascii=False)},
            {'source': 'voice-spec', 'text': json.dumps({
                'voice_name': '古典清雅机锋流',
                'base_voice_id': 'VOICE_CLASSICAL_EDGE',
                'six_dimensions': {'register': '半文半白冷笑道', 'imagery_budget': '只取当场一两处实触物件'},
            }, ensure_ascii=False)},
            {'source': 'kb-references', 'text': json.dumps([
                {'layer': 'pinned_5b', 'key': '板块49 句子控制#短句使用时机', 'use_for': '快转折切利落短句', 'excerpt': '特定场景优先使用短句。'},
                {'layer': 'pinned_5b', 'key': '156.5_动作审美', 'use_for': '只写推动结果的精准动作', 'excerpt': '让人“看见”动作而不是“知道”动作。'},
                {'layer': 'corpus_library', 'key': '拆解技法·当众压场', 'excerpt': '[同题材·节奏] 高台众目睽睽下直接落结果，不必先铺三百字议论。'},
            ], ensure_ascii=False)},
        ],
    }
    b5 = compile_writer_briefing(pkg_5b)
    assert '临危不怯、一击破局' in b5
    assert '千人演武大坪上陈安一掌震裂五百斤测力碑' in b5
    assert '千人演武坪全景→石碑裂纹特写' in b5
    assert '清亮短句与画面呼吸' in b5
    assert '只取当场一两处实触物件' in b5
    assert '特定场景优先使用短句' in b5
    assert '高台众目睽睽下直接落结果' in b5
    # Zero textbook rule ID leaks & zero spoiler leaks & zero P1 classical clash
    assert '板块49' not in b5 and '156.5_' not in b5
    assert '半文半白冷笑道' not in b5
    b5_body = '\n'.join(ln for ln in b5.splitlines() if '本章暂未解锁机密词' not in ln)
    assert '筑基老怪' not in b5_body and '青玉老祖' not in b5_body

    # Clarity gate: severe em-dash narrator explanations (>=5 & >=2.0/1k) trigger PRE_NARRATION_EM_DASH_OVERLOAD
    bloated = (
        '陈安站在演武坪边——他心里其实早有盘算——这会儿绝不能退。\n'
        '魏执事冷哼一声——显然是拿准了山村少年没后台——故意压低了名次。\n'
        '旁边弟子纷纷低头——他们可不敢得罪执事——气氛一时压抑无比。\n'
        '陈安抬步走上高台——众人还以为他要认输——却见他直接一掌拍了上去。'
    ) * 3
    rep_dash = run_pre_review_gate(None, 'sc_dash', bloated)
    assert any(i['code'] == 'PRE_NARRATION_EM_DASH_OVERLOAD' for i in rep_dash['issues'])
    # Clean WaZhongQing prose with 0-1 em-dashes passes with 0 em-dash alerts
    clean_wzq = (
        '演武坪上风大。\n\n陈安走上青石高台，站定。\n\n'
        '五百斤测力碑立在正中，石面冰凉。台下数百双眼睛全盯着他。\n\n'
        '他深吸一口气，右掌拍在碑心。\n\n咔嚓。\n\n一道指宽的裂纹顺着石脊窜到碑顶。'
    ) * 4
    rep_clean = run_pre_review_gate(None, 'sc_clean', clean_wzq)
    assert not any(i['code'] == 'PRE_NARRATION_EM_DASH_OVERLOAD' for i in rep_clean['issues'])

    # L10: Core `accept_batch` automatically extracts Chapter 1 calibration anchor without Studio UI!
    from nw.acceptance import accept_batch
    from nw.craft_evolution import load_book_calibration_anchor
    from nw.store import Store
    from nw.story_state import adopt_story
    from story_fixture import baseline, draft_for, proposal, seed_book

    with Store(tmp_path / 'l10_auto_anchor', create=True, test_mode=True) as st10:
        sc1, _ = seed_book(st10)
        d1 = draft_for(st10, sc1.id, clean_wzq)
        head0 = adopt_story(st10, baseline(), {})
        req1 = proposal(st10, head0, d1, [])
        accept_batch(st10, [req1], head0, 'c_l10')
        anc = load_book_calibration_anchor(st10)
        assert anc is not None and anc['chapter_index'] == 1 and '咔嚓' in anc['excerpt']


def test_v67_tiered_camera_grammar_and_cross_step_alignment() -> None:
    """Verify M9 tiered static/dynamic camera grammar, dual-routed recipes by step & genre/stage,
    elastic third_omniscient normalization, per-scene camera_direction passthrough, 0-ban Step 5B
    system prompt, Step 6 review alignment, and 100% runtime craft purity."""
    import json
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.stage_briefings import compile_review_or_revise_briefing
    from nw.narrative_paradigms import (
        CRAFT_MODULES,
        STEP_EXPLICIT_MATERIAL_SPECS,
        get_camera_recipe_for_stage,
    )
    from nw.runtime_craft_knowledge import audit_runtime_craft_purity
    from nw.step_materials_reader import retrieve_explicit_materials
    from nw.substep_pipeline import normalize_chapter_card
    from nw.workflow_v2 import _normalize_narrative_person
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1. Purity audit passes with zero violations & M9 + Block 50 verb limit active
    pur = audit_runtime_craft_purity()
    assert pur['passed'] is True, pur['violations']
    assert 'M9' in CRAFT_MODULES and '主角视角宏观扫描' in CRAFT_MODULES['M9']['techniques'][0]
    specs_5b = STEP_EXPLICIT_MATERIAL_SPECS['5B']
    assert any('板块50' in k and '通用动词限制使用' in k for k, _ in specs_5b)
    if (REPO_WS / 'materials_by_step').is_dir():
        got_5b = retrieve_explicit_materials(REPO_WS, 'draft_chapter', specs_5b, max_chars=220, purify=True)
        assert len(got_5b) == len(specs_5b)

    # 2. Dual-routed camera recipes differentiate cleanly by step consumer & genre/stage (NOT one-size-fits-all!)
    r_step2 = get_camera_recipe_for_stage('step2', 'P1', '')
    r_arena = get_camera_recipe_for_stage('step4', 'P1', 'SE_ANTAGONIST_DUEL')
    r_myst = get_camera_recipe_for_stage('step4', 'P5', 'SE_MYSTERY_CASE')
    r_rom = get_camera_recipe_for_stage('step4', 'P7', 'SE_RELATIONSHIP_PULL')
    r_farm = get_camera_recipe_for_stage('step4', 'P6', 'SE_GROWTH_EXPLORE')
    assert 'L2 核心重要人物' in r_step2 and '内外立场反差' in r_step2
    assert '全景立热闹' in r_arena and 'L3 功能配角' in r_arena and '承受不住裂了' in r_arena
    assert 'third_limited' in r_myst and '宏观扫描' in r_myst and '擂台' not in r_myst
    assert '过肩交锋' in r_rom and '嘴上体面' in r_rom and '不硬塞男频擂台' in r_rom
    assert '种田经营' in r_farm and '不强套擂台打脸' in r_farm

    # 3. Elastic third_omniscient normalization & Step 4 -> 5B -> 6 zero-conflict passthrough
    assert _normalize_narrative_person('弹性第三人称') == 'third_omniscient'
    assert _normalize_narrative_person('third_limited') == 'third_limited'
    assert len(re.compile(r'严禁|绝不|切忌|禁止|不要|勿').findall(CHANNEL2_VALVE_WRITER_PROMPT)) == 0

    ch_card = normalize_chapter_card({
        'title': '大坪试力',
        'pov': 'char_1',
        'narrative_person': 'third_omniscient',
        'zoom_mode': 'macro_advance',
        'chapter_causal_spine': '世家子先上台炒热全场，陈安凭半年苦练暗劲登台一掌震裂测力碑',
        'state_delta_summary': ['配角立标尺炒热全场', '陈安一掌让测力碑承受不住裂开夺魁'],
        'camera_plan': '全景立六百人热闹→L3配角炒场→移镜头跟陈安登台→静物一笔落结果→切L2苏晚与对手1拍贴身反应→拉回全景炸锅',
        'forbidden_spoiler_terms': ['玄玉剑尊'],
        'cast_stakes_and_cognition': [{'name': '陈安', 'tier_and_stance': 'L1主角'}],
        'chapter_script': [{
            'scene_no': 1,
            'scene_header': '外门千人演武大坪',
            'camera_direction': '全景起势，移镜头跟陈安登台，静物石碑只写承受不住裂了，授权L2核心人物苏晚1拍贴身心念（不提玄玉剑尊）',
            'state_delta': '一掌破顶夺魁',
            'key_plot_actions': ['一掌拍裂测力碑'],
            'action_and_natural_turn': '石碑承受不住裂开，全场哗然，白眉长老起身开口赐魁首。',
        }],
    })
    assert ch_card['chapter_script'][0]['camera_direction'].startswith('全景起势')

    pkg = {'pov': 'char_1', 'items': [{'source': 'scene:ch1', 'text': json.dumps(ch_card, ensure_ascii=False)}]}
    b5 = compile_writer_briefing(pkg)
    assert '弹性第三人称' in b5
    assert '本场镜头走法与权限：全景起势' in b5
    b5_body = '\n'.join(ln for ln in b5.splitlines() if '本章暂未解锁机密词' not in ln)
    assert '玄玉剑尊' not in b5_body

    b6 = compile_review_or_revise_briefing(pkg, 'review', '大坪上人声鼎沸。')
    assert 'third_omniscient' in b6 and '本章授权视角与多机位镜头调度' in b6 and '镜头:全景起势' in b6


def test_v68_genre_kb_plot_engine_valve_and_diction_upgrade() -> None:
    """Verify v6.8 end-to-end: 35-genre KB bridge across Steps 1-5, full living-world + 5D character
    cognition + daily life + L1/L2 multi-camp relations + villain_schemes/npc_autonomous_events,
    3-mode combat camera rules, restored valve character/world soul, dialogue craft 5B pins,
    0-ban Step 5B writer prompt, and genre-stratified diction & real-time explanation gates."""
    import json
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.story import _filter_settings_for_pov
    from nw.genre_kb_bridge import build_step_genre_kb_packet, get_genre_diction_profile
    from nw.narrative_paradigms import CRAFT_MODULES, STEP_EXPLICIT_MATERIAL_SPECS
    from nw.pre_review_gate import run_pre_review_gate
    from nw.step_materials_reader import retrieve_explicit_materials
    from nw.substep_pipeline import (
        SUB2A_WORLD_PROMPT,
        SUB2B_CAST_PROMPT,
        SUB2C_RELATIONS_PROMPT,
        SUB3A_VOLUME_STORY_PROMPT,
        SUB3B_VOLUME_PACING_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
        merge_story_cards_substeps,
        normalize_character_card,
        normalize_world_card,
    )
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1. Precision 35-genre KB bridge wires world/cast/plot/execution KBs across steps & genres
    for mode, expected in (
        ('1A', '灵石'),
        ('2A', '职业'),
        ('2B', '道心执念'),
        ('2C', '师承因果'),
        ('3A', '修炼筹谋'),
        ('4B', '神识探查'),
        ('5B', '清亮顺口'),
    ):
        pkt = build_step_genre_kb_packet(REPO_WS, mode, ['GENRE_XIANXIA'], substep=mode)
        blk = pkt['prompt_block']
        assert expected in blk, f'mode={mode} missing {expected}: {blk}'
        assert '晋阶辅材' not in blk and '拉满压抑期' not in blk

    assert get_genre_diction_profile(['GENRE_XIANXIA'])['id'] == 'xianxia_xuanhuan'
    assert get_genre_diction_profile(['GENRE_DUSHI'])['id'] == 'urban_modern'
    assert get_genre_diction_profile(['GENRE_LISHI'])['id'] == 'historical_court'
    assert get_genre_diction_profile(['GENRE_JIATING'])['id'] == 'warm_slice'
    assert get_genre_diction_profile(['GENRE_XUANYI'])['id'] == 'mystery_thriller'
    assert get_genre_diction_profile(['GENRE_XUANYI'])['allow_cold_scene_words'] is True

    # 2. Step 2-4 plot engine prompts & normalizers carry full-world, 5D cognition, daily life, schemes & 3-mode combat
    assert 'professions_and_classes' in SUB2A_WORLD_PROMPT and 'world_autonomous_events' in SUB2A_WORLD_PROMPT
    assert 'daily_life_and_routine' in SUB2B_CAST_PROMPT and 'identity_expertise' in SUB2B_CAST_PROMPT
    assert 'villain_schemes' in SUB2C_RELATIONS_PROMPT and 'counterparty_camp' in SUB2C_RELATIONS_PROMPT
    assert '三轨咬合' in SUB3A_VOLUME_STORY_PROMPT and 'consequence_ripples' in SUB3A_VOLUME_STORY_PROMPT
    assert '个人生活' in SUB3B_VOLUME_PACING_PROMPT and 'offscreen_clock_tick' in SUB3B_VOLUME_PACING_PROMPT
    assert '剔除所有非关键节点的发问、说教、客套' not in SUB4B_SYNOPSIS_ADDENDUM
    assert '主角暗中旁观' in SUB4B_SYNOPSIS_ADDENDUM and '主角亲战锁主角' in SUB4B_SYNOPSIS_ADDENDUM
    assert '主角暗中旁观' in CRAFT_MODULES['M9']['techniques'][1]
    assert len(re.compile(r'严禁|绝不|切忌|禁止|不要|勿').findall(CHANNEL2_VALVE_WRITER_PROMPT)) == 0

    w_norm = normalize_world_card({
        'id': 'world_1', 'title': '大周与青云宗格局',
        'locations': '大周北境、青云宗、黑风坊市',
        'factions_and_hierarchy': '大周皇室、青云宗、血煞帮三方鼎立',
        'professions_and_classes': '剑修、丹师、阵师、散修商行',
        'physics_and_power_engine': '灵气守恒、剑气反震',
        'advancement_paths': '炼体九重→筑基需灵髓洗脉',
        'world_autonomous_events': '黑风坊市灵脉枯竭引发帮派夜袭',
        'resources': '头等灵髓、百年赤血参',
        'rule': '外门大比禁杀同门',
    })
    assert w_norm['professions_and_classes'] and w_norm['world_autonomous_events']

    merged_2 = merge_story_cards_substeps(
        {'world_cards': [w_norm]},
        {'character_cards': [
            normalize_character_card({
                'id': 'char_1', 'name': '陈安', 'role': '外门弟子', 'character_tier': 'protagonist',
                'daily_life_and_routine': '住西坡竹院，每日辰时练暗劲，领赏后清点灵髓闭门修炼',
                'identity_expertise': '熟知底层采药与暗劲发力',
            }),
            normalize_character_card({
                'id': 'char_2', 'name': '沈清璃', 'role': '宗室女剑修', 'character_tier': 'core',
                'identity_and_appearance': '青衫佩霜剑，眉眼明艳清冷，站在杂役人群外自成气度',
                'personality': '清雅有礼却心细如发',
                'character_depth': '暗查父王旧案，不轻信外人',
                'identity_expertise': '一眼认得大周宗室秘纹与古剑脉路',
                'attitudes_by_tier': '对平辈拱手有礼、言辞温润有度',
                'speech_and_habits': '吐字清朗有礼，话留三分余地',
                'personal_key_events': '追查北境军械流向青云宗的黑线',
            }),
        ]},
        {
            'character_relations': [{
                'character_id': 'char_2', 'character_name': '沈清璃',
                'asymmetric_relations': [{
                    'target_id': 'char_1', 'target_name': '陈安', 'counterparty_camp': '正派',
                    'initial_status': 'existing_bond', 'surface_attitude': '温言致礼',
                    'true_attitude': 'SECRET_PRIVATE_DOUBT', 'shared_history': '大坪同席相识',
                }],
            }],
            'villain_schemes': [{
                'title': '黑风堂截脉换丹', 'mastermind_id': 'char_3', 'mastermind_name': '赵执事',
                'motive_and_obsession': '贪墨头等灵髓补自身暗伤', 'stages': '试力压分→夜换灵髓',
                'exposure_weakness': '灵髓瓶底宗室暗印', 'trigger_window': '第2-4章',
            }],
            'npc_autonomous_events': [{
                'title': '黑风帮夜袭药谷', 'actors': ['char_2'], 'faction_stance': '反派',
                'offscreen_actions': '血煞帮暗伏药谷与魔狼交手', 'convergence_impact': '陈安采药偷看撞破阴谋',
            }],
        },
    )
    assert len(merged_2['villain_schemes']) == 1 and len(merged_2['npc_autonomous_events']) == 1

    # 3. POV filter + Step 5B valve mode preserve character soul & macro worldview without leaking private secrets
    sc_body = {
        'title': '清院炼髓', 'pov': 'char_1', 'narrative_person': 'third_omniscient',
        'characters': ['char_1', 'char_2'],
        'chapter_index': 2,
        'zoom_mode': 'micro_ignition',
        'chapter_causal_spine': '领新院清点灵髓闭门突破，沈清璃登门致谢并认出秘纹',
        'state_delta_summary': ['陈安清点灵髓炼破暗劲四重', '沈清璃凭宗室认知认出瓶底秘纹'],
        'cast_stakes_and_cognition': [{
            'char_id': 'char_2', 'name': '沈清璃', 'tier_and_stance': 'L2正派宗室女剑修',
            'interest_and_goal': '核验瓶底秘纹找父王旧案线索',
            'identity_cognition_reads': '一眼认出大周宗室暗印，不知陈安暗劲底牌',
            'speech_purpose_and_art': '先拱手致谢显名门礼数，顺势借茶探问瓶身来历',
        }],
        'chapter_script': [{'scene_no': 1, 'scene_header': '西坡新院', 'action_and_natural_turn': '验髓破境，沈清璃拜访认印'}],
    }
    raw_cards = [
        {'card_id': 'char_1', 'kind': 'character', 'body': {**merged_2['character_cards'][0], 'visibility': 'public'}},
        {'card_id': 'char_2', 'kind': 'character', 'body': {**merged_2['character_cards'][1], 'visibility': 'public', 'knowledge_scope': 'SECRET_HIDDEN_SCOPE'}},
        {'card_id': 'world_1', 'kind': 'world', 'body': {**w_norm, 'visibility': 'public'}},
    ]
    filtered = _filter_settings_for_pov(raw_cards, sc_body, 'char_1')
    compiled = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {'genres': [{'id': 'GENRE_XIANXIA', 'name': '仙侠'}]}}, ensure_ascii=False)},
            {'source': 'scene:ch2', 'text': json.dumps(sc_body, ensure_ascii=False)},
            *[{'source': f"card:{c['card_id']}", 'text': json.dumps(c['body'], ensure_ascii=False)} for c in filtered],
        ],
    })
    assert '青衫佩霜剑，眉眼明艳清冷' in compiled
    assert '一眼认得大周宗室秘纹' in compiled
    assert '大周皇室、青云宗、血煞帮三方鼎立' in compiled
    assert '剑修、丹师、阵师' in compiled
    assert '本题材用字调性' in compiled
    assert 'SECRET_HIDDEN_SCOPE' not in compiled and 'SECRET_PRIVATE_DOUBT' not in compiled

    # 4. Step 5B explicit materials include dialogue art & distinctive traits from 对白与潜台词.jsonl
    specs_5b = STEP_EXPLICIT_MATERIAL_SPECS['5B']
    for k_need in ('121.8_配角对话风格区分', '121.23_配角的标志性特征', '156.1_用词审美', '板块146 人格外化表现'):
        assert any(k_need in k for k, _ in specs_5b)
    if (REPO_WS / 'materials_by_step').is_dir():
        got_5b = retrieve_explicit_materials(REPO_WS, 'draft_chapter', specs_5b, max_chars=220, purify=True)
        assert len(got_5b) == len(specs_5b)

    # 5. Pre-review gate catches rare/awkward/depressing diction & real-time explanations while passing bright clean prose
    bad_prose = (
        '院里气氛格外压抑，一片死寂，令人窒息。他神色阴鸷，脸色惨白，脚下踟蹰不前，山石嶙峋。\n'
        '蓦地，他旋即兀自想起，因为规矩如此，所以他不敢乱动，要知道所谓外门铁律便是如此，原是因为长老立下的规矩，由此可见绝望无比。\n'
        '登时他发出一声冷笑，心里感到一阵窒息感，只因今日已是申时，空气瞬间凝固。'
    ) * 3
    rep_bad = run_pre_review_gate(None, 'ch_2', bad_prose, genre_ids=['GENRE_XIANXIA'])
    codes_bad = {r['code'] for r in rep_bad['issues']}
    assert 'PRE_RARE_AWKWARD_OR_DEPRESSING_DICTION' in codes_bad
    assert 'PRE_OVER_EXPLANATION_CLUTTER' in codes_bad

    clean_prose = (
        '青云宗西坡竹院清风徐来，晨光落在青石案上。\n'
        '陈安解开锦盒，两瓶头等灵髓光润透亮。他数清丹药与灵石，闭门运起暗劲，气血顺着经脉稳稳推过四重关口。\n'
        '院门轻叩两声。沈清璃一袭青衫站在檐下，拱手笑道：“陈师弟初得头名，扰了清修，还望见谅。”\n'
        '陈安请她入座奉茶。沈清璃目光落到灵髓瓶底的半道霜纹，眉梢微动：“这枚印记出自北境宗室库房，师弟可知是谁经手发下来的？”\n'
    ) * 3
    rep_good = run_pre_review_gate(
        None, 'ch_2', clean_prose, genre_ids=['GENRE_XIANXIA'], allowed_realms={'凝气境', '筑基境'},
    )
    codes_good = {r['code'] for r in rep_good['issues']}
    assert 'PRE_RARE_AWKWARD_OR_DEPRESSING_DICTION' not in codes_good
    assert 'PRE_OVER_EXPLANATION_CLUTTER' not in codes_good
    assert 'PRE_UNDEFINED_REALM' not in codes_good


def test_v69_352_hydration_multi_genre_etiquette_lean_valve_and_anti_explain() -> None:
    """Verify v6.9: 352 master-block hydration, 6-family genre-stratified respectful dialogue/convergence
    profiles, new builtin etiquette & anti-explain cards, lean Step 5B valve (0 bans), and anti-telemetry/
    anti-narrator-resume pre-review gates."""
    import json
    import re
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.genre_kb_bridge import build_step_genre_kb_packet, get_genre_interaction_profile
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS
    from nw.pre_review_gate import run_pre_review_gate
    from nw.step_materials_reader import retrieve_explicit_materials
    from nw.studio.character_atlas import BUILTIN_ATTITUDE_CARDS, EXTENDED_ETIQUETTE_ATTITUDE_CARDS
    from nw.studio.expression_craft import select_expression_craft_for_scene
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1. Zero negative ban words in upgraded CHANNEL2_VALVE_WRITER_PROMPT
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)

    # 2. All rescued master blocks & omitted resonance/cast-timing/agency specs hydrate cleanly
    if (REPO_WS / 'materials_by_step').is_dir():
        for sid, step_dir_id in (
            ('1A', 'book_outline'), ('2B', 'story_cards'), ('2C', 'story_cards'),
            ('3A', 'volume_outline'), ('3B', 'volume_outline'), ('4A', 'chapter_card'), ('4B', 'chapter_card'),
        ):
            specs = STEP_EXPLICIT_MATERIAL_SPECS[sid]
            got = retrieve_explicit_materials(REPO_WS, step_dir_id, specs, max_chars=240, purify=True)
            assert len(got) == len(specs), f'{sid} hydrated {len(got)}/{len(specs)}: {[r["key"] for r in got]}'
            assert all('原位置只提供标题' not in r['excerpt'] and len(r['excerpt']) >= 15 for r in got)

    # 3. 6-family genre-stratified interaction profiles keep each genre distinct (no one-size-fits-all!)
    ip_xx = get_genre_interaction_profile(['GENRE_XIANXIA'])
    ip_hi = get_genre_interaction_profile(['GENRE_LISHI'])
    ip_ur = get_genre_interaction_profile(['GENRE_DUSHI'])
    ip_my = get_genre_interaction_profile(['GENRE_XUANYI'])
    ip_ap = get_genre_interaction_profile(['GENRE_MOSHI'])
    ip_lt = get_genre_interaction_profile(['GENRE_QINGXIAOSHUO'])
    assert len({ip['id'] for ip in (ip_xx, ip_hi, ip_ur, ip_my, ip_ap, ip_lt)}) == 6
    assert '师弟' in ip_xx['step5_writer_cue'] and '陈总' in ip_ur['address_and_etiquette']
    assert '不端古风长礼' in ip_ap['address_and_etiquette'] or '不端古风繁礼' in ip_ap['address_and_etiquette']
    assert '嫌疑人' in ip_my['step5_writer_cue']

    pkt_4b_ap = build_step_genre_kb_packet(REPO_WS, 'chapter_card', ['GENRE_MOSHI'], substep='4B')
    assert '实用尊重' in pkt_4b_ap['prompt_block'] or '战术' in pkt_4b_ap['prompt_block']

    # 4. New multi-genre expression & attitude builtins surface cleanly (even on read-only DB)
    ex_xx = select_expression_craft_for_scene(
        None, genre_ids=['GENRE_XIANXIA'], scene_body={'conflict': '礼貌问打算 委婉建议'}, limit=3,
    )
    assert any('礼貌问主角打算' in c['title'] or '去旁白替人解释' in c['title'] for c in ex_xx)
    ex_ap = select_expression_craft_for_scene(
        None, genre_ids=['GENRE_MOSHI'], scene_body={'conflict': '西闸口换班 补给'}, limit=3,
    )
    assert any('末世/科幻' in c['title'] or '去旁白替人解释' in c['title'] for c in ex_ap)
    assert not any('仙侠/古风' in c['title'] for c in ex_ap)
    att_ids = {c['id'] for c in (*BUILTIN_ATTITUDE_CARDS, *EXTENDED_ETIQUETTE_ATTITUDE_CARDS)}
    assert {'att-respectful-consult', 'att-villain-beneficial-advice', 'att-polite-stranger-distance'} <= att_ids

    # 5. Step 5B lean valve renders genre etiquette cue & initial distance while capping pinned_5b cues
    sc_body = {
        'title': '药房旧账',
        'pov': 'char_1',
        'zoom_mode': 'micro_ignition',
        'chapter_causal_spine': '陈安核查外事药库偶遇查军需的沈清璃，两人守着陌生距离礼貌问策各留后手',
        'state_delta_summary': ['发现药库账单缺口', '廊下与沈清璃初次照面互相试探留线'],
        'cast_stakes_and_cognition': [{
            'char_id': 'char_2', 'name': '沈清璃', 'tier_and_stance': 'L2正派宗室女修',
            'address_and_initial_distance': '称「陈师弟」，素昧平生礼貌疏离',
            'own_errand_converging_here': '核对黑风关军库旧印流向路经药库回廊',
            'speech_purpose_and_art': '先带称呼礼貌问陈安准备怎么处置玉瓶，听完藏锋回答再委婉给建议',
        }],
        'chapter_script': [{'scene_no': 1, 'scene_header': '外事药库廊下', 'action_and_natural_turn': '廊下照面，礼貌问策点到即止'}],
    }
    compiled = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {'genres': [{'id': 'GENRE_XIANXIA', 'name': '仙侠'}]}}, ensure_ascii=False)},
            {'source': 'scene:ch2', 'text': json.dumps(sc_body, ensure_ascii=False)},
            {'source': 'card:char_2', 'text': json.dumps({
                'name': '沈清璃', 'role': '宗室女剑修',
                'initial_distance_to_protagonist': '素昧平生礼貌疏离',
                'interaction_etiquette_and_tactics': '称陈师弟，先礼貌问打算再给委婉建议',
                'identity_and_appearance': '素青剑裙佩霜剑',
                'personality': 'VERBOSE_TRAIT_NOT_DUMPED_IN_LEAN_VALVE',
                'personal_key_events': 'VERBOSE_EVENT_NOT_DUMPED_IN_LEAN_VALVE',
            }, ensure_ascii=False)},
            {'source': 'kb-references', 'text': json.dumps([
                {'layer': 'pinned_5b', 'key': f'k{i}', 'use_for': f'提示{i}', 'excerpt': f'实操短提示内容编号{i}足够长度验证截断。'}
                for i in range(6)
            ], ensure_ascii=False)},
        ],
    })
    assert '称呼分寸参考' in compiled and '现场气口' in compiled
    assert '素昧平生礼貌疏离' in compiled
    assert '先带称呼礼貌问陈安准备怎么处置玉瓶' in compiled
    assert 'VERBOSE_TRAIT_NOT_DUMPED_IN_LEAN_VALVE' not in compiled
    assert '提示3' not in compiled  # pinned_5b capped to 3 in lean valve mode

    # 6. Pre-review gate catches tone/smile telemetry & narrator resume/motive explanation, passes clean respectful prose
    expl_prose = (
        '她放下茶盏，神色依旧温雅，语声却沉稳了几分。她是镇北王府嫡女，自幼出入王府武库，对北境封存印记再熟悉不过。\n'
        '她懂大周军中淬体古法，一眼便看出陈安用的是收束暗劲。她心里暗暗记下这个名字，面上仍维持从容浅笑。\n'
        '案侧魏照壁笑容不减半分，今年灵髓原打算塞给不懂成色的旁支。陈安心里有数，今日高台上有长老压阵谁也别想动手脚。\n'
        '她抬眸看他，眼底掠过一分欣赏。陈安早料到这位师姐见识非凡，绝非寻常散修能轻易弄到。礼数周全，不卑不亢。\n'
    ) * 2
    rep_expl = run_pre_review_gate(None, 'ch_2', expl_prose, genre_ids=['GENRE_XIANXIA'])
    codes_expl = {r['code'] for r in rep_expl['issues']}
    assert 'PRE_TONE_SMILE_TELEMETRY' in codes_expl
    assert 'PRE_NARRATOR_MOTIVE_RESUME_EXPLAIN' in codes_expl

    natural_prose = (
        '青石廊下刚飘过一阵药烟。沈清璃停住步子，目光落到陈安袖口半露的白玉瓶上，略一颔首：“陈师弟，冒昧打扰。你手里那只玉瓶底磨了一道月牙痕，不知师弟打算怎么处置它？”\n\n'
        '陈安把玉瓶拢回掌心，拱手回礼：“沈师姐。这是昨日秋比头名的份例，晚辈才进内院，原打算过两日去执事房问问清楚。”\n\n'
        '沈清璃没再多问，只在廊柱边停了半步：“黑风关军库去年少过四十瓶灵髓，封泥刮得与你这只一般无二。师弟若信得过，这几日暂且莫动瓶中灵髓，也别急着找外事院对账——往后怎么走，全凭师弟自己拿主意。”\n\n'
        '说完她朝陈安点点头，转身进了北侧卷宗房。陈安站在廊下看着手里的白玉瓶，把刚才抄下的半页药库出货时辰折好塞进怀里。\n'
    ) * 3
    rep_nat = run_pre_review_gate(None, 'ch_2', natural_prose, genre_ids=['GENRE_XIANXIA'])
    codes_nat = {r['code'] for r in rep_nat['issues']}
    assert 'PRE_TONE_SMILE_TELEMETRY' not in codes_nat
    assert 'PRE_NARRATOR_MOTIVE_RESUME_EXPLAIN' not in codes_nat


def test_v70_human_nature_values_solo_thinking_and_network_synergy() -> None:
    """Verify v7.0: deep archive hydration (bold-markdown 101-125 + colon-stub 2.7/3.1-3.7 synthesis),
    6-family stratified human-nature desire/value-hierarchy profiles + 4 archive dynamic-network chains,
    Steps 1-6 wiring (solo thinking, setup/process, pragmatic superior favor, uncontrived mirror contrast),
    0-ban Step 5B valve, and mundane-chore/skip-process pre-review check."""
    import json
    import re
    from nw.cards import _body
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.story import _filter_settings_for_pov
    from nw.genre_kb_bridge import (
        ARCHIVE_SYNERGY_CHAINS,
        build_step_genre_kb_packet,
        get_human_nature_value_profile,
    )
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS
    from nw.pre_review_gate import run_pre_review_gate
    from nw.step_materials_reader import retrieve_explicit_materials
    from nw.studio.character_atlas import BUILTIN_ATTITUDE_CARDS, EXTENDED_ETIQUETTE_ATTITUDE_CARDS
    from nw.studio.expression_craft import BUILTIN_EXPRESSION_CARDS
    from nw.substep_pipeline import normalize_chapter_card, normalize_character_card
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1. Zero negative ban words in Step 5B valve prompt & intact 26-card DB contract
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)
    assert len(BUILTIN_ATTITUDE_CARDS) == 26
    ext_ids = {c['id'] for c in EXTENDED_ETIQUETTE_ATTITUDE_CARDS}
    assert {'att-superior-talent-hunger', 'att-excellent-woman-intrigue', 'att-ordinary-peer-value-gap'} <= ext_ids
    exp_ids = {c['id'] for c in BUILTIN_EXPRESSION_CARDS}
    assert {
        'exp-builtin-solo-high-value-research',
        'exp-builtin-uncontrived-value-mirror',
        'exp-builtin-pragmatic-earn-superior-favor',
        'exp-builtin-stratified-desires-cast',
    } <= exp_ids

    # 2. Hydrator rescues BOTH colon-stub psychological entries (2.7, 3.1, 3.7) AND bold-markdown 101-125 entries
    if (REPO_WS / 'materials_by_step').is_dir():
        got_2b = retrieve_explicit_materials(REPO_WS, 'story_cards', STEP_EXPLICIT_MATERIAL_SPECS['2B'], max_chars=260, purify=True)
        assert len(got_2b) == len(STEP_EXPLICIT_MATERIAL_SPECS['2B']), f'2B hydrated {len(got_2b)}/{len(STEP_EXPLICIT_MATERIAL_SPECS["2B"])}'
        got_2b_map = {r['key']: r['excerpt'] for r in got_2b}
        assert '生理生存' in got_2b_map['3.1_角色欲望_马斯洛层级']
        assert '真实偏好与不屑厌恶' in got_2b_map['3.7_角色喜好']
        assert '后果优先' in got_2b_map['2.7_角色价值']

        for sid, step_dir_id in (('1A', 'book_outline'), ('3A', 'volume_outline'), ('4A', 'chapter_card'), ('4B', 'chapter_card')):
            specs = STEP_EXPLICIT_MATERIAL_SPECS[sid]
            got = retrieve_explicit_materials(REPO_WS, step_dir_id, specs, max_chars=260, purify=True)
            assert len(got) == len(specs), f'{sid} hydrated {len(got)}/{len(specs)}: {[r["key"] for r in got]}'
            assert all(len(r['excerpt']) >= 18 for r in got)

    # 3. 6-family neutral human-nature value profiles & 5 zero-raw-ID archive synergy chains
    fams = [get_human_nature_value_profile([g]) for g in ('GENRE_XIANXIA', 'GENRE_LISHI', 'GENRE_DUSHI', 'GENRE_XUANYI', 'GENRE_MOSHI', 'GENRE_QINGXIAOSHUO')]
    assert len({f['id'] for f in fams}) == 6
    assert len(ARCHIVE_SYNERGY_CHAINS) == 5
    assert '价值落差' in fams[0]['archetype_desire_matrix'] and '看不透的神秘感男性' not in fams[0]['archetype_desire_matrix']
    assert '上位者' in fams[0]['archetype_desire_matrix']
    assert '指挥官' in fams[4]['archetype_desire_matrix']

    pkt_2b = build_step_genre_kb_packet(REPO_WS, 'story_cards', ['GENRE_XIANXIA'], substep='2B')
    assert '【人性驱动链】' in pkt_2b['prompt_block'] and '看不透的神秘感男性' not in pkt_2b['prompt_block']
    pkt_4b = build_step_genre_kb_packet(REPO_WS, 'chapter_card', ['GENRE_DUSHI'], substep='4B')
    assert '【独处钻研与生命力链】' in pkt_4b['prompt_block'] and '无价值' in pkt_4b['prompt_block']

    # 4. Card validation, normalization, POV filter & lean Step 5B compilation preserve new v7.0 fields
    norm_c = normalize_character_card({
        'id': 'char_2', 'name': '沈清璃', 'role': '剑峰内门天骄女修', 'want': '冲击筑基稳固自身前程',
        'values_scale': '实力与独立未来远高于虚礼吹捧',
        'current_desires': '渴望自身实力、丰厚灵石与更好未来，对有真本事却看不透的克制男性生出好奇',
        'dislikes': '不屑浅薄献殷勤与安于月例的庸碌同门',
    })
    assert norm_c['values_and_worldview_scale'] and norm_c['high_value_pursuit'] and norm_c['disdained_and_despised']
    validated_c = _body('character', {
        'name': norm_c['name'], 'role': norm_c['role'], 'want': norm_c['want'],
        'values_and_worldview_scale': norm_c['values_and_worldview_scale'],
        'high_value_pursuit': norm_c['high_value_pursuit'],
        'disdained_and_despised': norm_c['disdained_and_despised'],
        'visibility': 'public',
    })
    assert validated_c['high_value_pursuit'] == norm_c['high_value_pursuit']

    norm_ch = normalize_chapter_card({
        'title': '断桩改槽', 'pov': 'char_1', 'goal': '独处拆解寒铁桩破损根由，凭硬货赢得剑峰长老赏识换取甲等名额',
        'protagonist_solo_thinking': '省去打扫洗漱等零价值日常，独灯剖开三截废桩测出内膛积潮裂纹并画出双泄水槽图样',
        'value_mirror_contrast': '前期先铺垫拆桩试温过程；周朗热衷抢看库闲差与酒局，陈安礼貌婉拒径直去后山试槽，无声照出高价值追求反差',
        'zoom_mode': 'micro_ignition',
        'chapter_causal_spine': '独处剖桩找到省铁五年的硬解法，当众献策赢长老垂青拿甲等牌',
        'state_delta_summary': ['拆解废桩摸出潮气裂纹规律', '凭改桩实策赢长老赏识拿到主峰进山牌'],
        'cast_stakes_and_cognition': [{
            'char_id': 'char_2', 'name': '沈清璃', 'tier_and_stance': 'L2正派天骄女修',
            'current_pursuit_and_disdain': '渴望实力与更好未来、好奇藏锋看不透的强手；不屑浮夸献殷勤',
            'address_and_initial_distance': '称「陈师弟」，素昧平生礼貌疏离',
        }],
        'chapter_script': [{'scene_no': 1, 'scene_header': '外门废桩库与演武坪', 'action_and_natural_turn': '独处剖桩→献策赢长老赏识'}],
    })
    validated_sc = _body('scene', {
        'title': norm_ch['title'], 'goal': norm_ch['goal'], 'pov': 'char_1',
        'solo_thinking_and_prep': norm_ch['solo_thinking_and_prep'],
        'value_contrast_and_setup_chain': norm_ch['value_contrast_and_setup_chain'],
    })
    assert validated_sc['solo_thinking_and_prep'] and validated_sc['value_contrast_and_setup_chain']

    filtered = _filter_settings_for_pov(
        [{'card_id': 'char_2', 'kind': 'character', 'body': validated_c}],
        {'pov': 'char_1', 'characters': ['char_1', 'char_2'], 'narrative_person': 'third_limited'},
        'char_1',
    )
    compiled = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps({'card': {'genres': [{'id': 'GENRE_XIANXIA', 'name': '仙侠'}]}}, ensure_ascii=False)},
            {'source': 'scene:ch2', 'text': json.dumps(norm_ch, ensure_ascii=False)},
            {'source': 'card:char_2', 'text': json.dumps(filtered[0]['body'], ensure_ascii=False)},
        ],
    })
    assert '主角独处心思与准备' in compiled
    assert '前置因果与人物取舍落差' in compiled
    assert '当下渴望' not in compiled and '不屑厌恶' not in compiled  # director-only labels stay out of 5B!
    assert '仙侠人性与现场气口' in compiled

    # 5. Pre-review gate catches mundane chore filler / skipped-process slogans, passes rich solo thinking prose
    bad_chore = (
        '回到西坡新院后，陈安先把屋前屋后仔细扫完地，又打来清水把木桌和窗棂里外擦了擦桌子，折腾了大半个时辰才算利索。\n'
        '午后太阳渐暖，他又去灶房生火烧水洗漱完毕，把外门发的青衫一件件叠好放进木箱，顺手把角落的被褥整理完床铺才坐在院中歇气。\n'
        '傍晚吃过午饭后他又在院里转了两圈，看了看篱笆外的野草，琢磨着明天要不要顺手再修补一下院门木栓，总算把安顿屋子的零碎活儿全干完了。\n'
        '院子里安静极了，远处的炊烟缓缓升起，风从青云宗北坡吹过来，院角的几株苦竹沙沙作响，陈安倒了一杯白开水慢慢喝完，又把碗洗净放回木架。\n'
        '接着他又把院门前几块歪掉的石砖摆正，清扫完墙角堆积的枯叶，给水缸重新添满山泉，忙完这些琐碎起居后天色已经彻底黑了下来。\n'
        '入夜之后，他吹熄油灯回到蒲团上，照着外门发的基础吐纳诀盘腿修炼了一夜，感觉修为精进了不少，浑身经脉似乎比昨日又通畅了一大截。\n'
        '次日天亮推开院门，陈安望着远处剑峰云海暗暗发誓早晚要出人头地，把从前那些轻视自己的外门同辈全都远远甩在身后，再也不受任何人的白眼。\n'
    )
    rep_c = run_pre_review_gate(None, 'ch_2', bad_chore, genre_ids=['GENRE_XIANXIA'])
    assert 'PRE_MUNDANE_CHORE_OR_SKIP_PROCESS' in {r['code'] for r in rep_c['issues']}

    good_solo = (
        '陈安没去碰桌角那叠旧衣，径直把三截锯开的废寒铁桩搬到油灯下。外门弟子每月领两块下品灵石，苦熬三年也攒不够半瓶甲等灵髓；'
        '可剑峰主脉每年单换废桩就要耗掉三百斤玄铁。他拿竹签挑出桩芯那层发暗的潮锈，往底座刻出两道斜向泄水沟，浇了半瓢冷水试流——水顺着斜槽三息便排净，桩壁再不存潮。\n'
        '檐外周朗拎着酒壶路过，招呼他下月一起去求外事堂看库闲差。陈安笑着抱拳谢过，说自己手头几块废木铁还没琢磨顺，转身继续把改桩尺寸刻在竹片上。\n'
    ) * 3
    rep_s = run_pre_review_gate(None, 'ch_2', good_solo, genre_ids=['GENRE_XIANXIA'])
    assert 'PRE_MUNDANE_CHORE_OR_SKIP_PROCESS' not in {r['code'] for r in rep_s['issues']}


def test_v72_three_channel_continuity_and_flexibility_invariants() -> None:
    """Permanent architecture invariants (v7.2 — leak-free 3-channel valve + 1->6 continuity + zero rigid quotas):
    1) Zero hardcoded dialogue-ratio / sentence-length / per-chapter checklist quotas in 3B/4B/5B/KB;
    2) Restored depth in 2B (5-dim cognition, personal life, obsession, POV appearance),
       4B (protagonist_inner_shift, causal_order_note, high-tension escape continuity, sensory POV),
       and ultra-light 5B valve (0 bans, <= 520 chars, glued to POV eyes/ears & inner shifts);
    3) Complete 1->6 handoffs: 2C villain/NPC clock dedicated rendering, 2B values/obsession/life -> 5B,
       4B -> 5B & 6 full script benchmark visibility, and Step 6 single-POV camera alignment (NEVER injects third_omniscient on third_limited!);
    4) Pre-review gate protects high-tension sneaking/escape & high-dialogue negotiation scenes while preserving objective hard guards."""
    import json
    import re
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.stage_briefings import (
        _render_villain_and_npc_clock_section,
        _split_world_and_clock_cards,
        compile_review_or_revise_briefing,
    )
    from nw.genre_kb_bridge import get_human_nature_value_profile
    from nw.narrative_paradigms import get_camera_recipe_for_stage
    from nw.pre_review_gate import run_pre_review_gate
    from nw.scene_messages import REVIEW_PROMPT
    from nw.studio.expression_craft import select_expression_craft_for_scene
    from nw.substep_pipeline import (
        SUB2B_CAST_PROMPT,
        SUB3B_VOLUME_PACING_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
    )
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1. Zero rigid numeric quotas or fixed dialogue-ratio locks across Steps 3B/4B/5B/KB
    for txt_name, txt in (
        ('SUB3B', SUB3B_VOLUME_PACING_PROMPT),
        ('SUB4B', SUB4B_SYNOPSIS_ADDENDUM),
        ('5B_VALVE', CHANNEL2_VALVE_WRITER_PROMPT),
    ):
        assert '20%–35%' not in txt and '20%-35%' not in txt, f'{txt_name} re-introduced rigid dialogue quota!'
        assert '18–24' not in txt and '18-24' not in txt, f'{txt_name} re-introduced rigid sentence-length quota!'
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)
    assert len(CHANNEL2_VALVE_WRITER_PROMPT) <= 520
    assert '人物知情范围' in CHANNEL2_VALVE_WRITER_PROMPT
    assert '读者已经领会的事可以留在背景里' in CHANNEL2_VALVE_WRITER_PROMPT

    for g_id in ('GENRE_XIANXIA', 'GENRE_XUANYI', 'GENRE_MOSHI', 'GENRE_LISHI', 'GENRE_DUSHI', 'GENRE_QINGXIAOSHUO'):
        hnp = get_human_nature_value_profile([g_id])
        cue = hnp.get('step5_human_nature_cue', '')
        assert '控在两三成' not in cue and '冒昧问一句' not in cue

    # 2. Restored 2B depth & 4B continuity/inner-shift/escape-process anchors
    for k in ('daily_life_and_routine', 'personal_key_events', 'obsession_or_distortion', 'values_and_worldview_scale', 'world_cognition', 'identity_expertise'):
        assert k in SUB2B_CAST_PROMPT, f'SUB2B missing {k}'
    for k in ('protagonist_inner_shift', 'causal_order_note', '即时生死危险', '眼耳', '主角暗中旁观', 'dialogue_subtext_anchors'):
        assert k in SUB4B_SYNOPSIS_ADDENDUM, f'SUB4B missing {k}'

    # 3. 1->6 handoff welds: 2C clock split, 5B enriched POV sensory boundary & character depth, 6 full benchmark + POV-locked camera
    normal_w, clock_w = _split_world_and_clock_cards([
        {'id': 'world_1', 'title': '青云宗铁律', 'rule': '寒煞反噬'},
        {'id': 'world_villain_schemes', 'title': '反派阴谋链', 'rule': '魏照壁吞玄铁'},
        {'id': 'world_independent_subplots', 'title': '幕后自主事件钟', 'rule': '血刀帮夜潜后山'},
    ])
    assert len(normal_w) == 1 and len(clock_w) == 2
    clk_md = _render_villain_and_npc_clock_section(clock_w)
    assert '反派阴谋链' in clk_md and '血刀帮夜潜后山' in clk_md

    sample_pkg = {
        'items': [
            {
                'source': 'scene:ch1',
                'text': json.dumps({
                    'title': '寒潭借煞', 'pov': 'char_1', 'narrative_person': 'third_limited',
                    'spatial_anchor': '后山寒潭、东侧松沟、西坡暗沟',
                    'chapter_causal_spine': '冲关受挫遇血刀帮追狐，负伤夺草后屏息贴沟躲巡山回院',
                    'obstacle_and_reversal': '左肩中刀后顶肘反杀，再躲过西坡巡山铁钟搜查',
                    'solo_thinking_and_prep': '寒潭验粗丹无用，归院后避人上药熬汁',
                    'cast_stakes_and_cognition': [{'char_id': 'char_1', 'name': '陈安', 'current_pursuit_and_disdain': '破瓶颈夺高纯赤髓草'}],
                    'chapter_script': [{
                        'scene_no': 1, 'narrative_mode': '实时场景', 'scene_header': '后山寒潭与暗沟',
                        'camera_direction': '严格单视角限知，紧贴陈安眼耳观察',
                        'action_and_natural_turn': '搏杀后听钟声逼近，贴暗沟屏息避过巡山',
                        'protagonist_inner_shift': '肩伤发麻但死盯草叶血痕确认狐狸踪迹已断，听钟声立刻压低呼吸',
                        'causal_order_note': '先听西坡铁钟→见湿衣探子拖走同伴→扫视石沟发现赤髓草与断血痕→再贴沟潜行',
                        'dialogue_filter_result': '极简无战吼',
                    }],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_1',
                'text': json.dumps({
                    'kind': 'character', 'name': '陈安', 'role': '外门杂役',
                    'daily_life_and_routine': '晨起寒潭引气，夜拆旧桩',
                    'want': '拿高纯赤髓草与甲等试炼牌',
                    'ooc_redline': '绝不把命交给旁人施舍',
                    'knowledge_scope': '只知寒潭阴煞与外门份例，不知黑风关军库内幕',
                }, ensure_ascii=False),
            },
        ]
    }
    w_brief = compile_writer_briefing(sample_pkg)
    assert '晨起寒潭引气' in w_brief
    assert '拿高纯赤髓草与甲等试炼牌' in w_brief
    assert '绝不把命交给旁人施舍' in w_brief
    assert '视角人物此刻念头与反应' in w_brief and '眼耳发现先后顺序' in w_brief
    assert '人物当时所知' in w_brief and '不知黑风关军库内幕' in w_brief
    assert '18–24' not in w_brief

    r_brief = compile_review_or_revise_briefing(sample_pkg, 'review', '正文测试段落。')
    assert '本章核心阻力、代价与应变' in r_brief
    assert '本场出场人物立场与算盘基准' in r_brief
    assert '主角心境:' in r_brief and '因果先后:' in r_brief

    # Step 6 camera recipe MUST honor third_limited and NEVER inject third_omniscient grand-crowd rules!
    cam_lim = get_camera_recipe_for_stage('review_and_update', 'P1', 'SE_ANTAGONIST_DUEL', narrative_person='third_limited')
    assert 'third_limited' in cam_lim and 'third_omniscient' not in cam_lim and '公开大场面' not in cam_lim
    assert '主角光彩、主角推进线、性格绑定爽感与亲身经历感' in REVIEW_PROMPT
    assert '旁观解说' in REVIEW_PROMPT
    assert '时间/空间断裂' in REVIEW_PROMPT

    # Slot-aware expression card routing remains clean
    picks_act = select_expression_craft_for_scene(
        None, genre_ids=['GENRE_XIANXIA'], scene_body={'conflict': '暗算 伏击 脱险 受阻', 'title': '寒潭借煞'}, limit=3,
    )
    assert picks_act and picks_act[0]['category'] in ('action_pacing', 'scene_rendering')

    # 4. Pre-review gate respects high-tension sneaking/escape & high-dialogue negotiation (zero rigid prose policing!)
    sneak_escape_prose = (
        '石沟里静了下来。陈安靠着湿石喘息，手按住渗血的左肩，目光缓缓扫过沟底。北侧乱草里只留下一串断掉的血珠，几步外青苔上静静躺着那株沾露的红茎药草，赤狐已不见踪影。\n\n'
        '西坡山道忽然传来急促的巡山铁钟响，脚步声顺着石阶压了下来。陈安用枯松枝扫乱血脚印，贴着潮冷的后山暗沟猫腰滑下去，沿着渠底乱草慢慢往前挪，每走十步便停下屏息听一回头顶动静。\n\n'
        '两条火把光柱从头顶青石桥扫过，又渐渐往东坡远去。陈安伏在沟泥里等到夜风再无杂音，才顺着西墙缺口绕回柴院后巷，先用冷水冲净袖口血痕、把赤髓草裹进油布贴肉塞好，确认院外无人尾随，这才轻轻推门进去。\n'
    )
    rep_sneak = run_pre_review_gate(None, 'ch_1', sneak_escape_prose, genre_ids=['GENRE_XIANXIA'])
    sneak_codes = {r['code'] for r in rep_sneak['issues']}
    assert 'PRE_TRANSIT_FILLER_RISK' not in sneak_codes
    assert 'PRE_DIALOGUE_PARADE_OR_FORMULA_CLICHE' not in sneak_codes
    assert 'PRE_LONG_BLOATED_SENTENCES' not in sneak_codes

    negotiation_prose = (
        '账房里灯芯噼啪轻响，两人隔着青漆长案坐定。\n\n'
        '“赵掌柜，城南粮仓三百石陈米，账册上记的是八月初四入库，可南门水闸的过船底单写着初六才靠岸。这两天差出来的米，去了哪儿？”\n\n'
        '“沈公子说笑了。秋汛涨水，船行晚两日是常事，账房先照旧例提前落墨，省得误了总号月初盘账。”\n\n'
        '“提前落墨我信，可底单上押运脚夫签的是三号仓，您这本蓝册却盖着七号废仓的印。东家午后便到码头，您打算拿哪一本去对？”\n\n'
        '赵掌柜端着茶盏没接话，半晌把册子合上推回案心：“沈公子想要什么，不妨直说。”\n\n'
        '“把今年北线三条采买契退出来，旧账我不翻。”\n'
    ) * 2
    rep_neg = run_pre_review_gate(None, 'ch_2', negotiation_prose, genre_ids=['GENRE_LISHI'])
    neg_codes = {r['code'] for r in rep_neg['issues']}
    assert 'PRE_DIALOGUE_PARADE_OR_FORMULA_CLICHE' not in neg_codes
    assert 'PRE_LONG_BLOATED_SENTENCES' not in neg_codes





