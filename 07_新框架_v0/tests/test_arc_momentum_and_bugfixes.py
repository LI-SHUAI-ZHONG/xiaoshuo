"""Tests for Round 9: 6 backend bug fixes + Momentum Ledger + Arc Duel Engine + Step 4.5 Reader Gate."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nw.arc_engine import (
    compile_reader_stress_test_briefing,
    find_arc_for_chapter,
    format_arc_blueprint_for_chapter,
    mark_earlier_arcs_completed,
    pick_arc_antagonist,
    save_story_arc,
    select_volume_arc_seed,
    should_rework_from_stress_test,
)
from nw.card_updater import apply_post_acceptance_card_updates
from nw.cards import _append, _body, read_card
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import _filter_settings_for_pov
from nw.momentum_ledger import (
    build_momentum_advisory_packet,
    list_momentum_entries,
    normalize_payoff_type,
    record_chapter_momentum_in_tx,
)
from nw.store import Store
from nw.story_models import CardRef, StateDelta
from nw.task_models import _parse_task_json
from nw.workflow_v2 import _chapter_cast, _nonempty


def test_bug1_chapter_cast_recovers_dict_entries_and_initial_moods():
    cards = [
        {'card_id': 'char_1', 'body': {'name': '陈默'}},
        {'card_id': 'char_2', 'body': {'name': '罗绍庭'}},
        {'card_id': 'char_3', 'body': {'name': '邵祁'}},
    ]
    data = {
        'pov': 'char_1',
        'characters': [
            {'id': 'char_1', 'name': '陈默', 'role_in_chapter': '主视角'},
            {'id': 'char_2', 'name': '罗绍庭', 'role_in_chapter': '管事对手'},
        ],
        'character_initial_moods': {
            'char_1': '警觉',
            'char_2': '压人交割',
            '邵祁': '暗中封门',
        },
    }
    pov, cast, additions = _chapter_cast(data, cards, chapter_index=1)
    assert pov == 'char_1'
    assert cast == ['char_1', 'char_2', 'char_3']
    assert additions == []


def test_bug2_filter_settings_preserves_life_background_and_character_depth():
    settings = [
        {
            'card_id': 'char_2',
            'version': 1,
            'kind': 'character',
            'status': 'approved',
            'body': {
                'name': '罗绍庭',
                'role': '外门管事',
                'visibility': 'public',
                'life_background': '掌管外门药田与工食派发，日常在丹房门边点人点货。',
                'character_depth': '爱惜体面又精于转嫁风险，失算时会冷静割席止损。',
                'knowledge_scope': '作者侧秘密',
            },
        }
    ]
    filtered = _filter_settings_for_pov(settings, {'narrative_person': 'third_limited'}, pov='char_1')
    assert len(filtered) == 1
    body = filtered[0]['body']
    assert body['life_background'].startswith('掌管外门药田')
    assert body['character_depth'].startswith('爱惜体面')
    assert 'knowledge_scope' not in body


def test_bug3_card_updater_does_not_prematurely_complete_future_arc_milestones(tmp_path: Path):
    ws = tmp_path / 'ws'
    ws.mkdir()
    store = Store(ws / 'book1', create=True, test_mode=True)
    from nw.models import Run
    store.init_project('测试书')
    ch = store.add_chapter(1, '第1章')
    sc = store.add_scene(ch.id, 1, '{}')
    store.add_run(Run('run_fake', sc.id, 'write', 'fake', 'test', '{}', '{}', '{}', '', 'complete', '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'))
    draft = store.add_draft(sc.id, '第一章测试正文，陈默识破了药匣里的破绽。', 'complete', 'run_fake')

    c_ref = _append(store, {
        'card_id': 'char_1',
        'kind': 'character',
        'origin': 'model',
        'body': _body('character', {
            'name': '陈默',
            'role': '主角',
            'want': '筑基',
            'arc_milestones': [
                {'stage': '毒窟借雾破境反杀巡守', 'status': 'active', 'trigger': '入废丹毒窟破入炼气四层并反杀邵祁夺密令'},
                {'stage': '大比公开三层换取外门籍', 'status': 'planned', 'trigger': '测灵大比公开炼气三层换外门籍'},
            ],
        }),
        'source_refs': [],
    }, None)
    w_ref = _append(store, {
        'card_id': 'world_1',
        'kind': 'world',
        'origin': 'model',
        'body': _body('world', {
            'title': '青岚宗地图',
            'rule': '外门药田与毒窟相连',
            'limits': '夜禁森严',
            'scene_visuals': '丹房外晨雾弥漫',
        }),
        'source_refs': [],
    }, None)
    ch_ref = _append(store, {
        'card_id': 'chapter_1',
        'kind': 'chapter',
        'origin': 'model',
        'body': _body('chapter', {
            'title': '第1章',
            'goal': '丹房交药反将一军',
            'consequence': '拿到预支灵石与药匣异常线索',
            'pov': 'char_1',
            'arc_beat': '陈默在丹房门边识破栽赃并反客为主逼罗绍庭立字据',
            'updated_at_chapter': 1,
        }),
        'source_refs': [],
    }, None)

    snapshot = {
        'settings': [
            {'card_id': c_ref.card_id, 'version': c_ref.version, 'decision_id': 'd1'},
            {'card_id': w_ref.card_id, 'version': w_ref.version, 'decision_id': 'd2'},
            {'card_id': ch_ref.card_id, 'version': ch_ref.version, 'decision_id': 'd3'},
        ]
    }
    delta = StateDelta(
        id='delta_1',
        branch_id='main',
        base_revision=0,
        draft_id=draft.id,
        manifest_id='m1',
        operations=[{
            'op': 'set',
            'entity_id': 'world_1',
            'predicate': '阵门戒备',
            'holder': 'WORLD',
            'claim': 'fact',
            'new_value': '丹房与毒窟交割路开始加派夜巡',
        }],
        findings=[],
        sha256='0' * 64,
    )
    with store.connection:
        apply_post_acceptance_card_updates(store, snapshot, {sc.id: delta})

    by_id = {row['card_id']: read_card(store, CardRef(row['card_id'], row['version'])) for row in snapshot['settings']}
    # Milestone 1 is about killing patrol in the toxic cave — NOT reached in Ch1 pill-room scene!
    ms = by_id['char_1']['body']['arc_milestones']
    assert ms[0]['status'] == 'active'
    assert ms[1]['status'] == 'planned'
    # World card current_state WAS updated dynamically!
    assert '加派夜巡' in by_id['world_1']['body']['current_state']


def test_bug4_nonempty_formats_dict_and_list_cleanly_without_python_repr():
    kb_dict = {
        'pov_scope': '全章贴近陈默',
        'protagonist_knows': '熟知护根银砂',
    }
    rendered = _nonempty(kb_dict)
    assert "{'pov_scope'" not in rendered
    assert '视角范围：全章贴近陈默' in rendered
    assert '主角确知：熟知护根银砂' in rendered

    items_list = [{'name': '青灰旧痕', 'role': '触毒雾返灵气'}, {'name': '巡守密令', 'role': '缺角印线索'}]
    rendered_items = _nonempty(items_list)
    assert "{'name'" not in rendered_items
    assert '「青灰旧痕」（触毒雾返灵气）' in rendered_items


def test_bug6_relaxed_json_parser_handles_raw_newlines_and_trailing_commas():
    raw_with_glitches = '{\n  "title": "毒窟一夜",\n  "text": "第一段。\n第二段。",\n  "items": ["甲", "乙",],\n}'
    parsed = _parse_task_json(raw_with_glitches)
    assert parsed['title'] == '毒窟一夜'
    assert '第一段。\n第二段。' == parsed['text']
    assert parsed['items'] == ['甲', '乙']


def test_feature2_momentum_ledger_tracks_debt_rotation_and_leverage(tmp_path: Path):
    ws = tmp_path / 'ws'
    ws.mkdir()
    store = Store(ws / 'book_mom', create=True, test_mode=True)
    store.init_project('爽感账本测试')

    book_outline = {
        'protagonist_payoff_dna': '藏锋智斗型主角，爽在看穿暗算反制与实力到位后干脆镇场，禁 OOC 跳脱装逼。',
        'golden_finger': '掌心青灰旧痕，遇淡毒雾可返微弱灵气。',
    }
    # Chapter 1 advisory highlights Ch1 spark + golden finger
    adv1 = build_momentum_advisory_packet(store, current_chapter=1, book_outline=book_outline)
    assert '金手指高上限火花提醒' in adv1['prompt_block']
    assert 'protagonist_payoff_dna' not in adv1['prompt_block']
    assert '藏锋智斗型主角' in adv1['prompt_block']

    # Record 2 consecutive buildup chapters -> tension_debt == 2 alert!
    with store.connection:
        record_chapter_momentum_in_tx(
            store, branch_id='main', chapter_index=1,
            ch_body={'payoff_type': '蓄压布局', 'chapter_payoff': '暗中观察局势', 'pov': 'char_1'},
            active_by_id={'book_outline': {'kind': 'plot', 'body': book_outline}},
        )
        record_chapter_momentum_in_tx(
            store, branch_id='main', chapter_index=2,
            ch_body={'payoff_type': '蓄压布局', 'chapter_payoff': '继续试探对手', 'pov': 'char_1'},
            active_by_id={'book_outline': {'kind': 'plot', 'body': book_outline}},
        )
    adv3 = build_momentum_advisory_packet(store, current_chapter=3, book_outline=book_outline)
    assert adv3['tension_debt'] == 2
    assert '压抑欠账预警' in adv3['prompt_block']

    # Record 2 repeated 智斗反制 chapters -> repeated payoff rotation advisory!
    with store.connection:
        record_chapter_momentum_in_tx(
            store, branch_id='main', chapter_index=3,
            ch_body={'payoff_type': '智斗反制', 'chapter_payoff': '识破反杀', 'leverage_note': '旧痕初次发微热异动', 'pov': 'char_1'},
            active_by_id={'book_outline': {'kind': 'plot', 'body': book_outline}},
        )
        record_chapter_momentum_in_tx(
            store, branch_id='main', chapter_index=4,
            ch_body={'payoff_type': '智斗反制', 'chapter_payoff': '借力打力再破局', 'pov': 'char_1'},
            active_by_id={'book_outline': {'kind': 'plot', 'body': book_outline}},
        )
    adv5 = build_momentum_advisory_packet(store, current_chapter=5, book_outline=book_outline)
    assert adv5['repeated_payoff'] == '智斗反制'
    assert '爽法换挡提醒' in adv5['prompt_block']
    assert adv5['leverage_stage'] == '初现火花'
    assert len(list_momentum_entries(store)) == 4


def test_feature1_and_3_arc_engine_and_reader_stress_gate(tmp_path: Path):
    ws = tmp_path / 'ws'
    ws.mkdir()
    store = Store(ws / 'book_arc', create=True, test_mode=True)
    store.init_project('博弈弧测试')

    vol_body = {
        'volume_arcs': [
            {'id': 'arc_1', 'title': '毒窟反杀局', 'chapter_range': '1-4', 'key_opponent': '罗绍庭'},
            {'id': 'arc_2', 'title': '大比藏锋立威局', 'chapter_range': '5-10', 'key_opponent': '沈怀璧'},
        ]
    }
    idx, cs, ce, seed = select_volume_arc_seed(vol_body, chapter_index=2)
    assert (idx, cs, ce) == (1, 1, 4)
    assert seed['title'] == '毒窟反杀局'

    chars = [
        {'card_id': 'char_1', 'body': {'name': '陈默', 'character_tier': 'protagonist'}},
        {'card_id': 'char_2', 'body': {'name': '罗绍庭', 'role': '外门管事'}},
    ]
    ant = pick_arc_antagonist(seed, chars, vol_body)
    assert ant['card_id'] == 'char_2'

    saved = save_story_arc(
        store,
        branch_id='main',
        arc_id='vol1_arc1',
        volume_index=1,
        arc_index=1,
        title='毒窟反杀局',
        chapter_start=1,
        chapter_end=4,
        antagonist_id='char_2',
        antagonist_name='罗绍庭',
        antagonist_plan={'opening_move': '当众甩死差逼签', 'defeat_or_shift_reaction': '失算后迅速割席保身'},
        duel_blueprint={
            'protagonist_growth_goal': '借毒窟绝境反杀破入四层',
            'stakes_and_incentive': '活命与密令药源',
            'payoff_tier_and_flavor': '识破暗算 + 绝境反杀',
            'leverage_evolution_step': '第1章旧痕遇毒煞初现异热火花',
            'rounds': [{'chapter_hint': '第1章', 'beat_role': '起局立亮点', 'opponent_move': '栽赃死差', 'protagonist_shine_and_counter': '反将一军并摸出暗印', 'payoff_type': '智斗反制', 'chapter_hook_direction': '入夜旧痕异动'}],
        },
    )
    found = find_arc_for_chapter(store, chapter_index=3)
    assert found is not None and found['arc_id'] == saved['arc_id']
    brief_txt = format_arc_blueprint_for_chapter(found, chapter_index=1)
    assert '毒窟反杀局' in brief_txt and '罗绍庭' in brief_txt

    mark_earlier_arcs_completed(store, before_chapter=5)
    assert find_arc_for_chapter(store, chapter_index=3)['status'] == 'completed'

    # Step 4.5 Reader Blind-Test Gate triggers rework when Ch 1 protagonist_shine <= 3
    weak_report = {'verdict': 'pass', 'scores': {'protagonist_shine': 3, 'payoff_fit': 4, 'cast_depth': 4, 'hook_and_leverage': 3, 'growth_substance': 4}}
    assert should_rework_from_stress_test(weak_report, chapter_index=1) is True
    strong_report = {'verdict': 'pass', 'scores': {'protagonist_shine': 4, 'payoff_fit': 4, 'cast_depth': 4, 'hook_and_leverage': 5, 'growth_substance': 4}}
    assert should_rework_from_stress_test(strong_report, chapter_index=1) is False

    # The writer may use the viewpoint character's motives and the visible world,
    # but a separate character card doesn't make its private motive known.
    pkg = {
        'items': [
            {'source': 'story-spine', 'text': json.dumps({'book_mainline': '主线', 'protagonist_payoff_dna': '藏锋智斗爽感不OOC'}, ensure_ascii=False)},
            {'source': 'scene:scene_ch1_1', 'text': json.dumps({'title': '第1章', 'pov': 'char_1', 'payoff_type': '智斗反制'}, ensure_ascii=False)},
            {'source': 'card:char_1', 'text': json.dumps({'name': '陈安', 'role': '主角', 'character_depth': '想保住师弟的药田'}, ensure_ascii=False)},
            {'source': 'card:char_2', 'text': json.dumps({'name': '罗绍庭', 'role': '管事', 'life_background': '掌外门药田', 'character_depth': '精于算计失算则割席'}, ensure_ascii=False)},
            {'source': 'card:world_1', 'text': json.dumps({'title': '青岚宗地图', 'rule': '外门规则', 'current_state': '第1章后加派夜巡'}, ensure_ascii=False), 'reason': '本场确认世界设定'},
        ]
    }
    compiled = compile_writer_briefing(pkg)
    assert '藏锋智斗爽感不OOC' in compiled
    assert '想保住师弟的药田' in compiled
    assert '精于算计失算则割席' not in compiled
    assert '第1章后加派夜巡' in compiled


def test_accept_batch_records_momentum_ledger_automatically(tmp_path):
    """Regression guard: accept_batch() must automatically populate chapter_momentum_ledger without NameError."""
    from nw.acceptance import accept_batch
    from nw.cards import decide_card, save_card
    from nw.momentum_ledger import list_momentum_entries
    from nw.story_state import adopt_story, current_head
    from story_fixture import baseline, draft_for, operation, proposal

    ws = tmp_path / 'accept_mom'
    ws.mkdir()
    with Store(ws, create=True, test_mode=True) as store:
        store.init_project('自动落账测试')
        ch = store.add_chapter(1, '第一章')
        book = save_card(store, {'card_id': 'book_outline', 'kind': 'plot', 'origin': 'author', 'body': {
            'title': '总纲', 'conflict': '外门生存冲突', 'consequence': '借势反杀立威',
            'golden_finger': '右掌旧痕可吸纳微弱毒雾返气',
        }}, None)
        b_dec = decide_card(store, book, 'approved', 'ok')
        ch_card = save_card(store, {'card_id': 'chapter_1', 'kind': 'chapter', 'origin': 'author', 'body': {
            'title': '第一章', 'goal': '钉死条件并试出掌痕返气', 'consequence': '拿下书面差牌并试出掌痕第一缕异热',
            'arc_id': 'vol1_arc1', 'payoff_type': '弱势智斗、金手指首现',
            'chapter_payoff': '陈默以差牌钉死条件并试出掌痕返气',
            'leverage_note': '铜令水纹与掌痕返气双线索初现',
        }}, None)
        c_dec = decide_card(store, ch_card, 'approved', 'ok')
        sc_card = save_card(store, {'card_id': 'scene_ch1_1', 'kind': 'scene', 'origin': 'author', 'body': {
            'title': '第一章', 'goal': '钉死条件', 'pov': 'char_1', 'story_time': '1',
        }}, None)
        s_dec = decide_card(store, sc_card, 'approved', 'ok')
        sc = store.add_scene(ch.id, 1, json.dumps({'story': {'story_order': 1, 'scene_ref': {'card_id': 'scene_ch1_1', 'version': 1}}}))
        adopt_story(store, baseline(
            as_of_story_order=0,
            disclosure_order=[0, 0, 0],
            card_refs=[
                {'card_id': 'book_outline', 'version': 1, 'decision_id': b_dec.id},
                {'card_id': 'chapter_1', 'version': 1, 'decision_id': c_dec.id},
                {'card_id': 'scene_ch1_1', 'version': 1, 'decision_id': s_dec.id},
            ],
        ), {})

        draft = draft_for(store, sc.id, '陈默收下差牌，掌痕微冷返气。')
        head = current_head(store)
        req = proposal(store, head, draft, [
            operation(draft, time=1, order=(1, 1, 0), holder='char_2', claim='fact',
                      entity='char_1', predicate='attitude', new='从轻视转为暗生忌惮'),
        ])
        accept_batch(store, [req], head, 'ch1-accept')

        rows = list_momentum_entries(store, branch_id='main')
        assert len(rows) == 1
        assert rows[0]['chapter_index'] == 1
        assert rows[0]['arc_id'] == 'vol1_arc1'
        assert rows[0]['payoff_type'] == '智斗反制'
        assert rows[0]['leverage_stage'] == '初现火花'
        assert rows[0]['leverage_touched'] is True
        assert rows[0]['opponent_shifts'] and rows[0]['opponent_shifts'][0]['stance_stage'] == '忌惮/改观'


def test_round10_name_repetition_diff_cap_semantic_order_and_golden_three_gate():
    """Verify Round 10 engineering fixes & craft guardrails."""
    from nw.arc_engine import should_rework_from_stress_test
    from nw.pre_review_gate import run_pre_review_gate
    from nw.spot_fix import compute_revision_diff
    from nw.workflow_v2 import _nonempty

    # 1. PRE_PROTAGONIST_NAME_REPETITION triggers on robotic repeated name starts, silent on natural prose
    robotic = '\n\n'.join(f'陈默走到第{i}块石头旁，停下来看了一眼水纹。陈默又退了半步。' for i in range(1, 18))
    rep_bad = run_pre_review_gate(None, 'sc_1', robotic)
    assert any(i['code'] == 'PRE_PROTAGONIST_NAME_REPETITION' for i in rep_bad['issues'])

    natural = (
        '丹房里炭火噼啪作响，炉沿烤着一枚湿漉漉的铜令。\n\n'
        '陈默跨过门槛，一眼便认出那只阔口药盆的缺口。他没急着开口，顺手把药盆往里推了半寸。\n\n'
        '案后罗有成笑得温和，指尖却把早已平整的册角又抹了一遍。院外扁担落地，候差的杂役纷纷收了声。\n\n'
        '这笔账绝不只是报损那么简单。心念一转，他迎着对方的目光，把话头往西甬道一引。'
    ) * 3
    rep_ok = run_pre_review_gate(None, 'sc_2', natural)
    assert not any(i['code'] == 'PRE_PROTAGONIST_NAME_REPETITION' for i in rep_ok['issues'])

    # 2. compute_revision_diff shows up to 12 changed paragraphs and states full-revision scope
    base = '\n\n'.join(f'原段{i}：山道石阶湿滑难行。' for i in range(15))
    curr = '\n\n'.join(f'改段{i}：山道石阶更滑了些。' if i < 10 else f'原段{i}：山道石阶湿滑难行。' for i in range(15))
    diff = compute_revision_diff(base, curr, authorized_paragraphs=None)
    assert '常规修订' in diff['summary_for_review']
    assert 'P9（modified）' in diff['summary_for_review']

    # 3. _nonempty sorts protagonist_payoff_dna semantically: 过人亮点 -> 初段 -> 中段 -> 强盛期 -> 防跑偏红线
    ordered_txt = _nonempty({
        '中段': '打脸改观',
        '强盛期': '正面破阵',
        '初段': '暗手反杀',
        '防跑偏红线': '不OOC',
        '过人亮点': '毒辣眼光',
    })
    assert ordered_txt.index('过人亮点') < ordered_txt.index('初段') < ordered_txt.index('中段') < ordered_txt.index('强盛期') < ordered_txt.index('防跑偏红线')

    # 4. Golden-Three Ch 2-3 solo walking (cast_depth=3 or growth_substance=3) triggers rework
    ch2_walk = {'verdict': 'pass', 'scores': {'protagonist_shine': 4, 'payoff_fit': 4, 'cast_depth': 3, 'hook_and_leverage': 4, 'growth_substance': 3}}
    assert should_rework_from_stress_test(ch2_walk, chapter_index=2) is True
    assert should_rework_from_stress_test(ch2_walk, chapter_index=6) is False


def test_round11_event_rhythm_debloat_and_leverage_spark_detection():
    """Verify Round 11 anti-scene-decoration, event-rhythm 5A, crisp transitions, and GF surge detection."""
    from nw.arc_engine import ARC_DUEL_BLUEPRINT_PROMPT, READER_STRESS_TEST_PROMPT
    from nw.momentum_ledger import infer_leverage_stage
    from nw.scene_messages import REVIEW_PROMPT
    from nw.substep_pipeline import SUB5A_TRANSLATE_PROMPT, format_translation_plan_for_writer
    from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE

    # 1. Step 5A fallback is organic & bans puppet micro-actions (no longer a 3D camera blocking form)
    assert '事件节奏' in SUB5A_TRANSLATE_PROMPT
    assert '机械微动作' in SUB5A_TRANSLATE_PROMPT
    rendered = format_translation_plan_for_writer({
        'camera_and_scene_plan': '丹房→执事堂→毒窟',
        'hard_cut_transitions': '打完硬仗跳过归途，次日住处清点收获',
        'beat_translations': [{'beat': '毒窟反杀夺令', 'camera_shot': '废丹毒窟，剑锋已至'}],
    })
    assert '地点定场与事件切口' in rendered
    assert '运镜景别与五感场景定场' not in rendered

    # 2. Craft, Arc Engine, Reader Gate, and Review all enforce natural rhythm & ban puppet micro-action bloat
    assert '高危逃生连续写透' in PRE_WRITE_CRAFT_GUIDE
    assert '普通过场可以直接从新地点写起' in PRE_WRITE_CRAFT_GUIDE
    assert '原地僵持' in READER_STRESS_TEST_PROMPT and '跨多章大历练' in READER_STRESS_TEST_PROMPT
    assert '有机长短线事件棋谱' in ARC_DUEL_BLUEPRINT_PROMPT and '大步幅' not in ARC_DUEL_BLUEPRINT_PROMPT
    assert '审稿保护红线' in REVIEW_PROMPT and '木偶微动作' in REVIEW_PROMPT

    # 3. Massive Ch1 golden-finger surge ("满窟毒雾伏地涌入，净灵抵一季苦攒") is detected as 初现火花
    stage, touched = infer_leverage_stage('旧痕的回报随汇来的雾势骤增，第一股净灵抵一季苦攒', has_gf=True)
    assert stage == '初现火花' and touched is True
