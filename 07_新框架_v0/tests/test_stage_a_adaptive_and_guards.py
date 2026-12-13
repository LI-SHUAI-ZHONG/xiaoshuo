# -*- coding: utf-8 -*-
"""Stage-A unit tests: adaptive Step 1->3 toolbox & cast lock, retrieval purification,
atlas protagonist protection, deterministic pre-review guards, and Gemini relay sanitization.
"""
from __future__ import annotations

from pathlib import Path
import sqlite3

from nw.llm.resilience import sanitize_provider_params
from nw.pre_review_gate import DEFAULT_STRICT_MAX_CHAPTER_WORDS, run_pre_review_gate
from nw.step_materials_reader import _is_purified_noise
from nw.studio.character_atlas import (
    ensure_builtin_atlas_and_attitudes,
    select_atlas_for_planning,
    select_attitudes_for_scene,
    upsert_atlas_entry,
    upsert_attitude_card,
)
from nw.substep_pipeline import (
    build_adaptive_craft_toolbox,
    chapter_planning_method,
    check_story_cards_consistency,
    chapter_event_text,
    compile_sub3a_briefing,
    compile_sub3b_briefing,
    compile_sub3c_rolling_briefing,
    compile_sub4a_briefing,
    compile_sub4b_briefing,
    lookup_chapter_world_condition,
    lookup_volume_book_condition,
    normalize_volume_outline,
    validate_sub3a_volume_story,
    validate_sub3c_rolling_chapters,
    volume_stage_display_text,
)
from nw.workflow_v2 import _normalize_pacing_table


def _make_memory_atlas_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    ensure_builtin_atlas_and_attitudes(conn)
    return conn


def test_step_materials_purification_filters_audit_bureaucracy_noise():
    audit_row = {
        'key': 'METHOD_AUDIT_01',
        'excerpt': '为每项资源功效设置独立验收指标并走审批流转完成财务核销。',
        'path': '04_写章节卡/methods.jsonl',
    }
    craft_row = {
        'key': '122.17_推进不可逆性',
        'excerpt': '每一章核心冲突必须产生不可撤销的处境或关系变化，绝不原地打转。',
        'path': '03_写卷纲/pacing.jsonl',
    }
    assert _is_purified_noise(audit_row, genre_ids=['GENRE_XUANHUAN']) is True
    assert _is_purified_noise(audit_row, genre_ids=['GENRE_XIANXIA']) is True
    assert _is_purified_noise(audit_row, genre_ids=['GENRE_ZHIYE']) is False
    assert _is_purified_noise(craft_row, genre_ids=['GENRE_XUANHUAN']) is False


def test_character_atlas_blocks_returning_elder_overwrite_for_underdog_start():
    conn = _make_memory_atlas_conn()
    upsert_atlas_entry(conn, {
        'id': 'atlas-returning-elder-test',
        'title': '归来的隐世长辈',
        'role_function': 'protagonist',
        'genre_tags': ['GENRE_XIANXIA'],
        'self_tier': '高阶隐世老祖',
        'vs_superior': '平视宗主',
        'vs_peer': '淡然',
        'vs_subordinate': '指点小辈',
        'leverage_root': '百年修为',
        'shift_trigger_and_action': '显露真身',
        'source_kind': 'reverse_extracted',
        'status': 'approved',
    })
    picked_underdog = select_atlas_for_planning(
        conn,
        ['GENRE_XIANXIA'],
        limit=4,
        protagonist_context='苍云山脉底层凡骨采药少年，开局微末求存',
    )
    titles_underdog = [e['title'] for e in picked_underdog]
    assert '归来的隐世长辈' not in titles_underdog
    assert any(e['id'] == 'atlas-protagonist-underdog' for e in picked_underdog)

    picked_elder = select_atlas_for_planning(
        conn,
        ['GENRE_XIANXIA'],
        limit=4,
        protagonist_context='隐世老祖归来重整宗门，满级大佬重来',
    )
    assert any(e['id'] == 'atlas-returning-elder-test' for e in picked_elder)
    conn.close()


def test_attitude_selection_demotes_ledger_cards_in_combat_scenes():
    conn = _make_memory_atlas_conn()
    upsert_attitude_card(conn, {
        'id': 'att-ledger-test',
        'name': '经营宗门·把疑问落到原账',
        'attitude_key': 'ledger_check',
        'lineage': 'suspicion',
        'genre_tags': ['GENRE_XUANHUAN'],
        'keywords': ['冲突', '试探', '对峙'],
        'dialogue_channel': '把原账拿出来核对',
        'action_channel': '翻账册',
        'behavior_channel': '对账',
        'source_kind': 'reverse_extracted',
        'status': 'approved',
    })
    picked_combat = select_attitudes_for_scene(
        conn,
        genre_ids=['GENRE_XUANHUAN'],
        scene_body={'conflict': '死牢暗廊搏杀冲突，试探对手杀机对峙', 'title': '暗廊截药'},
        limit_base=1,
        limit_shift=0,
    )
    assert all('原账' not in str(c.get('name') or '') for c in picked_combat)
    conn.close()


def test_story_cards_consistency_catches_protag_rename_and_faction_leader_clash():
    book_outline = {'title': '高武：斩煞破限', 'protagonist': {'name': '陆沉舟'}}
    worlds_bad = [
        {'title': '镇南关势力', 'factions_and_hierarchy': '本土军功派以天戮营统领裴屠为首，与内域世家对立。'}
    ]
    chars_good_protag_clash_leader = [
        {'id': 'char_1', 'name': '陆沉舟', 'role': '主角、死牢罪卒'},
        {'id': 'char_2', 'name': '公孙狂', 'role': '天戮营统领'},
    ]
    errs = check_story_cards_consistency(book_outline, worlds_bad, chars_good_protag_clash_leader)
    assert any('天戮营统领裴屠' in e and '公孙狂' in e for e in errs)

    chars_wrong_protag = [
        {'id': 'char_1', 'name': '许知行', 'role': '主角'},
        {'id': 'char_2', 'name': '公孙狂', 'role': '天戮营统领'},
    ]
    worlds_clean = [
        {'title': '镇南关势力', 'factions_and_hierarchy': '本土军功派以天戮营统领公孙狂为首。'}
    ]
    errs2 = check_story_cards_consistency(book_outline, worlds_clean, chars_wrong_protag)
    assert any('主角命名串台' in e and '陆沉舟' in e for e in errs2)

    assert check_story_cards_consistency(book_outline, worlds_clean, chars_good_protag_clash_leader) == []


def test_volume_story_carries_consequential_actions_and_author_choices():
    project = {'card': {'author_constraints': '保留两次擦拭题签的对照'}}
    for outcome, routine in [
        ('修复师擦开题签，发现误标，于是馆方叫停借展', '保管员下班前擦拭桌面'),
        ('送餐人从回单上看出老人没有领饭，折返探望', '送餐人交班前洗净饭盒'),
    ]:
        source = {'book_outline': {'text': outcome}, 'world_cards': [
            {'title': '交接', 'rule': '变更须通知接手人', 'scene_visuals': routine},
            {'title': '旧档', 'text': '借展由市馆决定'},
        ], 'character_cards': [
            {'name': '小周', 'want': '把东西交还原主', 'daily_life_and_routine': routine},
        ], 'combo_playbook_guidance': '清理物件要详细分镜', 'project_card_reference': project}
        briefing = compile_sub3a_briefing(source)
        for fact in (outcome, '变更须通知接手人', '借展由市馆决定', '把东西交还原主', '保留两次擦拭题签的对照'):
            assert fact in briefing
        assert routine not in briefing and '清理物件要详细分镜' not in briefing


def test_stages_without_titles_survive_validation_display_and_chapter_handoffs():
    stages = [{'chapter_range': str(i), 'protagonist_journey': f'第{i}处码头决定新的接船人。'} for i in range(1, 12)]
    volume = {'title': '沿河', 'volume_stages': stages}
    validate_sub3a_volume_story(volume)
    assert 'text' not in normalize_volume_outline(volume)
    display = volume_stage_display_text(stages)
    assert stages[-1]['protagonist_journey'] in display
    first = compile_sub3b_briefing({}, {**volume, 'text': display})
    assert first.count(stages[0]['protagonist_journey']) == 1 and stages[-1]['protagonist_journey'] not in first
    later = compile_sub3c_rolling_briefing({'start_chapter': 10, 'end_chapter': 11, 'volume_stages': stages})
    assert stages[-1]['protagonist_journey'] in later and stages[0]['protagonist_journey'] not in later
    edited = compile_sub3b_briefing({}, {**volume, 'text': '旧卷原有经过。' * 500 + '作者批注：收船人是来客的叔叔。'})
    assert '收船人是来客的叔叔' in edited
    assert '收船人是来客的叔叔' not in later


def test_volume_world_conditions_are_available_by_field_without_staging_the_manual():
    condition = '检材受潮就无法辨认题签；借展时须用旧蓝箱封存。'
    source = {'book_outline': {'text': '修复师主动要求停止借展。',
                               'golden_finger_tree': {'hard_limits_and_risks': '冷藏期间必须逐日翻面。'}},
              'world_cards': [{'id': 'w1', 'title': '馆藏规则', 'rule': '独一份的题签决定藏品来历。',
                               'structural_tension': '题签失真使借展失去依据。', 'cost': condition},
                              {'id': 'w2', 'title': '旧船票', 'cost': '跳船会失去继承权。'}]}
    first = compile_sub3a_briefing(source)
    assert '要求停止借展' in first and '借展失去依据' in first and '失去继承权' in first
    assert '旧蓝箱' not in first and '逐日翻面' not in first and 'w1：cost' in first
    assert condition in lookup_chapter_world_condition(source, {'world_card': 'w1', 'field': 'cost', 'kb_query': '能否辨认藏品'})
    assert '逐日翻面' in lookup_volume_book_condition(source, {'field': 'golden_finger_tree.hard_limits_and_risks'})


def test_stage_heading_keeps_written_chapter_numbers_and_separates_undated_direction():
    stages = [{'title': '约见', 'chapter_range': '第2章'}, {'title': '过河', 'chapter_range': '3—4'},
              {'title': '归来', 'protagonist_journey': '认出故人。'}]
    for brief in (compile_sub3b_briefing({}, {'volume_stages': stages}),
                  compile_sub3c_rolling_briefing({'start_chapter': 1, 'end_chapter': 8, 'volume_stages': stages})):
        fixed, undated = brief.split('### 尚未定章的全卷走向（分章时再定落点）')
        assert '已定在本批的章段' in fixed and '约见（第2章）' in fixed and '过河（第3—4章）' in fixed
        assert '归来' not in fixed and '归来' in undated and '认出故人。' in undated


def test_chapter_event_paragraphs_survive_first_batch_rolling_and_director_handoff():
    paragraphs = ['借展日期提前；收件人仍未回信。', '他又去了一趟。' * 40, '午后终于见到她。']
    expected = '\n\n'.join(paragraphs)
    source = {'detailed_chapters': [{'chapter_index': 1, 'event_progression': paragraphs}]}
    detail = normalize_volume_outline(source)['detailed_chapters'][0]
    assert detail['event_progression'] == expected and source['detailed_chapters'][0]['event_progression'] == paragraphs
    validate_sub3c_rolling_chapters(source, start_chapter=1, end_chapter=1)
    assert source['detailed_chapters'][0]['event_progression'] == expected
    old = '；'.join(paragraphs)
    assert chapter_event_text(old) == old
    for compiler in (compile_sub4a_briefing, compile_sub4b_briefing):
        assert expected in compiler({'chapter_index': 1, 'current_detailed_chapter': {**detail, 'event_progression': old}})


def test_adaptive_toolbox_and_sub3b_briefing_preserve_chosen_craft():
    lib_db = Path(r'D:\搭建\07_新框架_v0\workspace\library\library.db')
    tb = build_adaptive_craft_toolbox(lib_db if lib_db.is_file() else None, ['GENRE_XUANHUAN'], limit=6)
    assert len(tb) >= 2
    assert tb[0]['code'] == 'T1' and '广视角多机位' in tb[0]['title']
    assert tb[-1]['code'] == 'T6' and '概要快切' in tb[-1]['title']
    assert all('视角锚定镜头法' not in item['title'] for item in tb)

    stage = {'title': '雪融封山', 'chapter_range': '1-6', 'pacing_and_compression_plan': '重复修路带过',
             'chosen_craft': '前后两次赶集相互照应'}
    context = {'volume_index': 1, 'adaptive_craft_toolbox': tb, 'volume_stages': [stage],
               'combo_playbook_guidance': '其他题材默认分镜示例', 'genre_kb_guidance': '建议每场列三方筹码',
               'chapter_planning_method': chapter_planning_method({'base_name': '旅途中渐次相识', 'custom_notes': '留出雪融的时间',
                                                                    'prompt_block': '示范每两步切换机位'}),
               'project_card_reference': {'card': {'title': '雪野', 'genres': [{'name': '公路故事', 'concept_guide': '示范长台词'}],
                                                   'author_constraints': '用祖母的两封信串起这一卷'}}}
    first = compile_sub3b_briefing(context, {'title': '第一卷', 'goal': '过山', 'volume_stages': [stage]})
    rolling = compile_sub3c_rolling_briefing(context)
    for briefing in (first, rolling):
        for retained in ('重复修路带过', '前后两次赶集相互照应', '旅途中渐次相识', '留出雪融的时间', '用祖母的两封信', '公路故事'):
            assert retained in briefing
        for automatic in ('广视角多机位反应', '默认分镜示例', '每场列三方筹码', '示范长台词', '每两步切换机位'):
            assert automatic not in briefing

    pt = _normalize_pacing_table([
        {'chapter_range': '1', 'tension_level': '高', 'beat_role': '绝境反杀', 'chosen_craft': 'T2+T4'}
    ])
    assert pt[0]['chosen_craft'] == 'T2+T4'


def test_pre_review_gate_stage_a_guards_cover_all_six_defects():
    # 1. Strict chapter cap > 3800 words
    long_prose = ('镇南关风雪卷过黑石校场，三万将士默然肃立，战旗在寒风中猎猎作响。' * 130)
    rep_len = run_pre_review_gate(None, 'ch1', long_prose)
    codes_len = {i['code'] for i in rep_len['issues']}
    assert DEFAULT_STRICT_MAX_CHAPTER_WORDS == 3800
    assert 'PRE_CHAPTER_OVERSIZED' in codes_len
    assert rep_len['passed'] is False

    # 2. Platform publish-safe combat guard (default ON, toggleable OFF)
    gore_prose = '黑水里漂浮着污浊的排泄物，他一拳捣烂眼球，对方吓得下身失禁。'
    rep_gore = run_pre_review_gate(None, 'ch1', gore_prose)
    assert 'PRE_PLATFORM_GORE_GUARD' in {i['code'] for i in rep_gore['issues']}
    rep_gore_off = run_pre_review_gate(None, 'ch1', gore_prose, publish_safe_combat=False)
    assert 'PRE_PLATFORM_GORE_GUARD' not in {i['code'] for i in rep_gore_off['issues']}

    # 3. Genre-aware anachronism slang (blocks in xuanhuan, exempts dushi & inside 【...】 panel)
    slang_prose = '陆沉舟零帧启动撞入敌阵，双手如铸铁液压巨锁扣住手腕。'
    rep_xh = run_pre_review_gate(None, 'ch1', slang_prose, genre_ids=['GENRE_XUANHUAN'])
    assert 'PRE_ANACHRONISM_SLANG' in {i['code'] for i in rep_xh['issues']}
    rep_ds = run_pre_review_gate(None, 'ch1', slang_prose, genre_ids=['GENRE_DUSHI'])
    assert 'PRE_ANACHRONISM_SLANG' not in {i['code'] for i in rep_ds['issues']}
    panel_prose = '视界浮现微光：【血条：39/100】，他翻身挥铁索反制敌手。'
    rep_panel = run_pre_review_gate(None, 'ch1', panel_prose, genre_ids=['GENRE_XUANHUAN'])
    assert 'PRE_ANACHRONISM_SLANG' not in {i['code'] for i in rep_panel['issues']}

    # 4. Realm whitelist (flags 通脉境, allows declared 气血境/锻骨境 and ordinary 绝境/处境)
    realm_prose = '台下几名通脉境老囚冷笑出声，以为这少年落入绝境必死无疑。'
    rep_realm = run_pre_review_gate(
        None, 'ch3', realm_prose, allowed_realms={'气血境', '锻骨境', '罡煞境'}
    )
    realm_issues = [i for i in rep_realm['issues'] if i['code'] == 'PRE_UNDEFINED_REALM']
    assert len(realm_issues) == 1 and '通脉境' in realm_issues[0]['message']

    # 5. Intra-sentence phrase repeat
    rep_prose = '冰冷腥臭的污水倒灌入气管，冰冷腥臭的暗渠黑水封死口鼻。碑面如蛛网般的裂痕已如蛛网般爬满石身。'
    rep_dup = run_pre_review_gate(None, 'ch1', rep_prose)
    assert 'PRE_INTRA_SENTENCE_REPEAT' in {i['code'] for i in rep_dup['issues']}

    # 6. Cross-chapter exclusive physical trait drift
    drift_prose = '赵莽瘫在地上，满嘴血沫，残存的独眼里泛起扭曲恶毒的快意。'
    rep_trait = run_pre_review_gate(
        None,
        'ch2',
        drift_prose,
        extra_canonical_names={'陆沉舟', '赵莽', '老姜头'},
        exclusive_trait_owners={'独眼': '老姜头'},
    )
    assert 'PRE_FEATURE_TRAIT_DRIFT' in {i['code'] for i in rep_trait['issues']}
    ok_trait_prose = '老姜头站在阴影里，浑浊的独眼里闪过一丝精光。'
    rep_trait_ok = run_pre_review_gate(
        None,
        'ch2',
        ok_trait_prose,
        extra_canonical_names={'陆沉舟', '赵莽', '老姜头'},
        exclusive_trait_owners={'独眼': '老姜头'},
    )
    assert 'PRE_FEATURE_TRAIT_DRIFT' not in {i['code'] for i in rep_trait_ok['issues']}


def test_resilience_sanitize_provider_params_gemini4_vs_gpt():
    g4 = sanitize_provider_params(
        'https://api.shensuan-ai.com/v1',
        {'model': 'gemini-4-hydrogen', 'max_tokens': 6400, 'reasoning_effort': 'high', 'temperature': 0.7},
    )
    assert 'max_tokens' not in g4
    assert 'reasoning_effort' not in g4
    assert g4['temperature'] == 0.7

    gpt = sanitize_provider_params(
        'https://api.shensuan-ai.com/v1',
        {'model': 'gpt-6.2-sol', 'max_tokens': 4000, 'reasoning_effort': 'medium', 'temperature': 0.7},
    )
    assert gpt['max_tokens'] == 4000
    assert gpt['reasoning_effort'] == 'medium'

    from nw.llm.resilience import is_leaked_english_thinking_only
    zh_prompt = [{'role': 'user', 'content': '请根据以下玄幻高武章纲撰写第2章正文，严格控制在3000字以内。' * 4}]
    leaked_cot = (
        'Chapter outline requires opening with Lin Yuan regulating triple blood Qi within a tight fissure '
        'alongside Lu Heng collapse, followed by law enforcement arriving to confront the explosive talisman fragment. '
        'Word count exceeds the structural ceiling, requiring aggressive trimming while preserving tension.'
    )
    assert is_leaked_english_thinking_only(leaked_cot, zh_prompt) is True
    assert is_leaked_english_thinking_only('林渊提刀走出矿道狭缝，冷眼看向大坪上御风而来的传功长老沈墨山。' * 5, zh_prompt) is False
    assert is_leaked_english_thinking_only('{"recommendation": "pass", "notes": "good", "core_changes": []}', zh_prompt) is False
