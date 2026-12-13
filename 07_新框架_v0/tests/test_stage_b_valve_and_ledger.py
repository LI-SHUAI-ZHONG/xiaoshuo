# -*- coding: utf-8 -*-
"""Stage-B unit tests: 3-channel dynamic material valve (Steps 4->5->6) & cross-chapter fact_ledger auto-sync."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from nw.card_updater import apply_post_acceptance_card_updates
from nw.cards import _body, save_card
from nw.context.briefing_compiler import compile_writer_briefing
from nw.fact_ledger import build_writer_fact_ledger_packet, list_fact_entries
from nw.models import Run
from nw.spot_fix import build_spot_fix_messages, prescribe_spot_fix_remedies, select_spot_fix_ranges
from nw.store import Store, now
from nw.story_models import StateDelta
from nw.substep_pipeline import format_director_for_sub4b, merge_chapter_card_substeps


def test_channel1_sub4_preserves_adaptive_craft_and_locked_realms():
    sub4a = {
        'pov': 'char_1',
        'chosen_craft': 'T1 广视角多机位反应与标尺烘托 + T4 物理落地',
        'camera_plan': '点将台全景→监军冷笑→三万罪卒标尺→碎碑特写→统领拔刀',
        'locked_npc_realms': '李福为一阶气血境七段；公孙狂为三阶罡煞境初期',
        'skip_fast': ['其他罪卒常规验血过场'],
    }
    sub4b = {'title': '拳碎玄碑', 'chapter_synopsis': '陆沉舟登台一拳轰断万斤玄碑，公孙狂拔刀护下封为队正。'}
    merged = merge_chapter_card_substeps(sub4a, sub4b)
    assert merged['chosen_craft'] == sub4a['chosen_craft']
    assert merged['camera_plan'] == sub4a['camera_plan']
    assert merged['locked_npc_realms'] == sub4a['locked_npc_realms']
    assert merged['skip_fast'] == ['其他罪卒常规验血过场']

    director_txt = format_director_for_sub4b(sub4a)
    assert '本章自选写作与镜头手法' in director_txt
    assert '出场NPC锁定境界与系统口径' in director_txt

    # Verify cards.py schema accepts all 4 new adaptive fields on both chapter and scene cards
    ch_valid = _body('chapter', {
        'title': '拳碎玄碑', 'goal': '破碑夺旗', 'consequence': '封破阵队正',
        'chosen_craft': sub4a['chosen_craft'],
        'camera_plan': sub4a['camera_plan'],
        'locked_npc_realms': sub4a['locked_npc_realms'],
        'skip_fast': sub4a['skip_fast'],
        'visibility': 'public',
    })
    assert ch_valid['chosen_craft'] == sub4a['chosen_craft']
    sc_valid = _body('scene', {
        'title': '拳碎玄碑', 'goal': '破碑夺旗', 'pov': 'char_1',
        'chosen_craft': sub4a['chosen_craft'],
        'camera_plan': sub4a['camera_plan'],
        'locked_npc_realms': sub4a['locked_npc_realms'],
        'skip_fast': sub4a['skip_fast'],
        'visibility': 'public',
    })
    assert sc_valid['skip_fast'] == ['其他罪卒常规验血过场']


def test_channel2_writer_briefing_renders_adaptive_fields_and_strict_guardrails():
    scene_payload = {
        'title': '第1章 死牢断骨',
        'narrative_person': 'third_limited',
        'chosen_craft': 'T2 压阶反杀三拍 + T4 物理落地',
        'camera_plan': '贴身暗渠窒息感官起步，末拍切老姜头暗处视角',
        'locked_npc_realms': '张奎一阶六段；李福一阶七段（非二阶）',
        'skip_fast': ['押送暗渠常规路线', '牢门铁链琐碎锈痕'],
        'chapter_synopsis': '濒死反杀狱卒激活破限仪。',
    }
    pkg = {
        'items': [
            {'source': 'scene:scene_ch1_1', 'text': json.dumps(scene_payload, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps({'name': '陆沉舟', 'role': '主角'}, ensure_ascii=False)},
            {'source': 'pov:char_1', 'text': '[]'},
        ]
    }
    briefing = compile_writer_briefing(pkg)
    assert '本章自选镜头与推进手法' in briefing
    assert 'T2 压阶反杀三拍' in briefing
    assert '出场人物锁定境界与系统口径' in briefing
    assert '一笔带过清单' in briefing
    assert '2,000–3,200 字' in briefing
    assert '符合主流平台过审标准' in briefing


def test_channel3_spot_fix_prescribes_live_remedies_and_injects_into_messages():
    ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    lib_db = ws / 'library' / 'library.db'
    pre_report = {
        'issues': [
            {
                'code': 'PRE_INTRA_SENTENCE_REPEAT',
                'category': 'voice_cliche',
                'message': '同一句内重复出现短语「如蛛网般」，语感啰嗦。',
                'location': '第2段',
            },
            {
                'code': 'PRE_PLATFORM_GORE_GUARD',
                'category': 'platform_safety',
                'message': '检测到低俗猎奇词「下身失禁」。',
                'location': '第2段',
            },
        ]
    }
    remedy_text, trace = prescribe_spot_fix_remedies(
        lib_db if lib_db.is_file() else None,
        ws if ws.is_dir() else None,
        instruction='请消除同句重复与过激词，并修正反派态度语气生硬问题。',
        pre_report=pre_report,
        genre_ids=['GENRE_XUANHUAN'],
        max_cards=2,
    )
    assert remedy_text.startswith('## 对症参考卡')
    assert 1 <= len(trace) <= 2
    assert all('原账' not in t for t in trace)

    draft_text = (
        '第一段正常开篇推进，风雪卷过镇南关黑石校场。\n\n'
        '第二段碑面如蛛网般的裂痕已如蛛网般爬满，赵莽骇得下身失禁。\n\n'
        '第三段公孙狂半拔断岳刀，罡煞震飞四名暗卫，当众封陆沉舟为破阵队正。'
    )
    plan = select_spot_fix_ranges(draft_text, [1])
    assert plan['eligible'] is True
    msgs = build_spot_fix_messages(
        draft_text,
        plan,
        instruction='修掉第2段重复与低俗词',
        remedy_cards_text=remedy_text,
    )
    assert '## 对症参考卡' in msgs[1]['content']
    assert '<<<EDIT_TARGET R1>>>' in msgs[1]['content']


def test_card_updater_auto_syncs_durable_marks_and_stats_to_fact_ledger(tmp_path):
    book_dir = tmp_path / 'book_b'
    book_dir.mkdir()
    store = Store(book_dir, create=True, test_mode=True)
    store.init_project('高武测试')
    ch = store.add_chapter(2, '暗廊截药')
    sc = store.add_scene(ch.id, 1, '{"goal":"截药"}')
    run_id = f'run_{uuid4().hex[:8]}'
    draft_text = '陆沉舟胸口固化出一道幽绿骷髅追魂煞印，气血冲至135点。'
    store.add_run(Run(run_id, sc.id, 'write', 'fake', 'fake', '{}', '{}', '{}', draft_text, 'complete', '{}', now(), now()))
    draft = store.add_draft(sc.id, draft_text, 'complete', run_id)

    ref_char = save_card(store, {
        'card_id': 'char_1',
        'kind': 'character',
        'origin': 'model',
        'body': {'name': '陆沉舟', 'role': '主角', 'want': '破限求生', 'visibility': 'public'},
    }, None)
    snapshot = {
        'branch_id': 'main',
        'settings': [{'card_id': ref_char.card_id, 'version': ref_char.version, 'decision_id': 'dec_0'}],
    }
    delta = StateDelta(
        id='delta_2_1',
        branch_id='main',
        base_revision=0,
        draft_id=draft.id,
        manifest_id='m_2_1',
        operations=[
            {
                'op': 'set',
                'holder': 'WORLD',
                'entity_id': 'char_1',
                'predicate': '追魂煞印印记',
                'new_value': '胸口正中指甲盖大小的幽绿骷髅纹路',
            },
            {
                'op': 'set',
                'holder': 'WORLD',
                'entity_id': 'char_1',
                'predicate': '气血数值',
                'new_value': '135点（一阶气血境九段巅峰）',
            },
        ],
        findings=[],
        sha256='0' * 64,
    )

    with store.connection:
        apply_post_acceptance_card_updates(store, snapshot, {sc.id: delta})
        assert store.connection.in_transaction is True  # Must NOT prematurely commit outer transaction!

    entries = list_fact_entries(store, branch_id='main')
    by_name = {e['name']: e for e in entries}
    assert '陆沉舟·追魂煞印印记' in by_name
    assert by_name['陆沉舟·追魂煞印印记']['category'] == 'term'
    assert '幽绿骷髅纹路' in by_name['陆沉舟·追魂煞印印记']['reader_known']
    assert '陆沉舟·气血数值' in by_name
    assert by_name['陆沉舟·气血数值']['category'] == 'number'

    pkt = build_writer_fact_ledger_packet(store, branch_id='main', chapter_index=3, max_chars=900)
    assert pkt is not None
    assert '幽绿骷髅纹路' in json.dumps(pkt, ensure_ascii=False)
    store.connection.close()


def test_step3b_chapters_synonym_preserves_chosen_craft_and_rhythm():
    from nw.substep_pipeline import validate_sub3b_volume_pacing
    from nw.workflow_v2 import _normalize_pacing_table

    raw_3b = {
        'volume_title': '第一卷：外门破限',
        'chapters': [
            {
                'chapter_number': 1,
                'chapter_title': '矿洞觉醒',
                'pacing_type': '重',
                'main_action': '濒死觉醒破限面板并当场反杀赵坤',
                'hook_and_payoff': '十重碎玉拳反杀立威，黑令异动引新危机',
                'technique_applied': 'T1 广视角多机位反应与标尺烘托 + T2 压阶反杀三拍',
            },
            {
                'chapter_number': 2,
                'chapter_title': '大坪对质',
                'pacing_type': '中',
                'main_action': '外门大坪当众亮账册立功晋升',
                'hook_and_payoff': '获正式弟子腰牌，楚云烈暗中封杀月俸',
                'technique_applied': 'T5 反派独立利益账本',
            },
        ],
    }
    validate_sub3b_volume_pacing(raw_3b)
    pt = _normalize_pacing_table(raw_3b.get('pacing_table'))
    assert len(pt) == 2
    assert pt[0]['chapter_start'] == 1 and pt[0]['chapter_rhythm_type'] == '重章'
    assert pt[0]['tension_level'] == '高'
    assert '广视角多机位' in pt[0]['chosen_craft']
    assert '黑令异动' in pt[0]['hook_direction']
    assert pt[1]['chosen_craft'] == 'T5 反派独立利益账本'


def test_step5_project_card_slims_textbook_and_compaction_protects_cast_cards():
    from nw.context.stage_briefings import format_project_card_prose
    from nw.llm.resilience import compact_messages_to_budget

    proj_ref = {
        'instruction': '这是本书项目卡。',
        'card': {
            'title': '破限登天',
            'author_idea': '玄幻高武系统流，开篇爽快。',
            'genres': [
                {
                    'id': 'GENRE_XUANHUAN',
                    'name': '玄幻',
                    'definition': '东方修炼幻想',
                    'concept_guide': '核心修炼体系：肉身破限与阶层跃迁。\n晋阶辅材。购得或以资格换取，在转换仪式中消耗，最终结果取决于受测者和环境。' * 10,
                    'includes': ['升级体系'],
                }
            ],
        },
    }
    full_txt = format_project_card_prose(proj_ref, include_concept_guide=True)
    slim_txt = format_project_card_prose(proj_ref, compact_concept_guide=True)
    assert '核心修炼体系' in full_txt
    assert '晋阶辅材' not in full_txt and '受测者' not in full_txt
    assert '受测者' not in slim_txt
    assert '破限登天' in slim_txt and '玄幻' in slim_txt

    # Compaction must trim verbose reference sections FIRST and preserve ## 三、本场出场人物与世界规则 intact!
    user_msg = (
        '【本书项目卡】\n- 书名：破限登天\n- 所属类型与概念知识（防跑偏参考）：\n'
        + ('  晋阶辅材定义与受测者实验参数。' * 160)
        + '\n\n## 一、本场硬约束与眼前处境\n- 场景目标：觉醒反杀\n'
        + '\n## 三、本场出场人物与世界规则\n'
        + '- 人物「林渊」：主角\n- 人物「赵坤」：矿区总执事，通脉九重\n- 人物「沈墨山」：传功长老，凝煞境\n'
        + '\n## 四、本书语感规范与本场微对照\n'
        + ('- 语感参考条目示例。' * 180)
        + '\n\n## 五、前文紧邻承接与近期脉络\n- 上章尾段：黑令发出血光预警。\n'
    )
    comp = compact_messages_to_budget(
        [{'role': 'system', 'content': '你是写手。'}, {'role': 'user', 'content': user_msg}],
        max_chars=3200,
    )
    out_u = comp[1]['content']
    assert '人物「赵坤」：矿区总执事' in out_u
    assert '人物「沈墨山」：传功长老' in out_u
    assert '上章尾段：黑令发出血光预警' in out_u


def test_pre_review_gate_escalates_severe_shouting_stack_and_blocks_vulgar_phrase():
    from nw.pre_review_gate import run_pre_review_gate

    vulgar_prose = '陆恒瘫在泥泞里，裤裆湿透，连抬头看的胆子都没了。'
    rep_v = run_pre_review_gate(None, 'ch2', vulgar_prose)
    assert 'PRE_PLATFORM_GORE_GUARD' in {i['code'] for i in rep_v['issues']}

    shouting_prose = '\n\n'.join([
        '林渊死死攥紧拳头，眼中闪过森然杀机，嘴角勾起一抹冰冷的弧度，胸膛里那股燥热气息在经脉间不断翻涌，石屑簌簌往下掉。',
        '对面的陆恒浑身筛糠般颤抖，他硬生生轰出骤然爆发的一拳，狠狠砸碎青石岩壁，轰然震响，痛如千万根钢针穿刺骨髓。',
        '石坪四周的杂役死死盯着场中，杀意刺骨滔天，赵坤彻底狂躁狰狞，猛地反扑却被生生震飞出两丈远，撞塌了矿车木架。',
        '外门巡查弟子们气急败坏地围拢上来，赵鹏恼羞成怒地拔出佩刀，狠狠劈落却被硬生生格开，骤然变色，虎口震出一道血口。',
        '矿道顶端的石梁在气劲冲击下微微摇晃，火把的余烬在尘雾中明灭不定，人群后排有人悄悄后退了半步，生怕被气浪波及。',
        '林渊收拳立定，呼吸逐渐压平，衣袖上的灰尘顺着小臂滑落地面，身旁的黑铁矿镐在青石板上发出清脆的磕碰声响。',
        '沈墨山负手站在台阶上方，目光平静地扫过狼藉的石坪与散落的账册，没有立刻发话，只静静等待场中众人自己露出破绽。',
        '夜风穿过外门山谷吹进坑口，带来一丝初秋的凉意，火把的烟气被吹散大半，把石坪上几道身影拉得斜长而分明。',
    ])
    rep_s = run_pre_review_gate(None, 'ch1', shouting_prose)
    intens = [i for i in rep_s['issues'] if i['code'] == 'PRE_ADJECTIVE_INTENSIFIER_STACK']
    assert len(intens) == 1
    assert intens[0]['tier'] == 'review_required'
    assert rep_s['action'] == 'review_required'
