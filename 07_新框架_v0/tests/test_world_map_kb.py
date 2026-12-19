"""Comprehensive offline test suite for the Specialized World Map Knowledge Base (`nw.world_map_kb`).

Verifies:
  1. 100% coverage of all 40 atomic types, all 44 tropes, and all 42 curated trope combos.
  2. Compatibility validity of every cross-type synergy pair under `combo_taxonomy.are_types_compatible`.
  3. Strict genre/channel/trope/combo isolation (zero legacy_type_ids leakage, zero unselected-trope pulling,
     zero cross-genre pink-elephant vocabulary bleed).
  4. Premise-as-main resolution (e.g., `重生 + 都市`, `穿越 + 古代 + 宫廷`, `快穿`).
  5. Extended plain-text world-map parser support (`边界`, `通道`, `跨区势力`) with 100% backward compatibility.
  6. Prompt builder & relay integration.
"""
from __future__ import annotations

from unittest.mock import Mock

import pytest

from nw.llm import openai_compat
from nw.major_event_specs import (
    check_world_macro_atlas_substance,
    collect_known_story_entities,
    extract_volume_unlock_targets,
    format_world_macro_atlas_prose,
)
from nw.studio.combo_taxonomy import (
    ATOMIC_TYPES,
    CURATED_TROPE_COMBOS,
    TROPES,
    are_types_compatible,
)
from nw.world_map import WORLD_MAP_PROMPT, build_world_map_prompt
from nw.world_map_kb import (
    ALL_ATOMIC_TYPE_MAP_KB,
    CURATED_COMBO_MAP_KB,
    ERA_NAMING_CRAFT,
    GENRE_MAP_KB,
    PREMISE_MAP_KB,
    SETTING_MAP_KB,
    SPECIAL_ZONE_CATALOG,
    TROPE_MAP_KB,
    TYPE_HIERARCHY_PROFILES,
    TYPE_PAIR_SYNERGIES,
    parse_book_scale,
    render_world_map_kb,
    resolve_world_map_selection,
    retrieve_world_map_kb,
    select_naming_craft,
    select_special_zones,
)


# ── 1. 100% Taxonomy Coverage & Schema Integrity ──────────────────────────────

def test_100_percent_coverage_of_all_atomic_types_tropes_and_curated_combos() -> None:
    atomic_ids = {row['id'] for row in ATOMIC_TYPES}
    genre_ids = {row['id'] for row in ATOMIC_TYPES if row['kind'] == 'genre'}
    setting_ids = {row['id'] for row in ATOMIC_TYPES if row['kind'] == 'setting'}
    premise_ids = {row['id'] for row in ATOMIC_TYPES if row['kind'] == 'premise'}
    trope_ids = {row['id'] for row in TROPES}
    preset_ids = {row['id'] for row in CURATED_TROPE_COMBOS}

    assert set(GENRE_MAP_KB) == genre_ids
    assert set(SETTING_MAP_KB) == setting_ids
    assert set(PREMISE_MAP_KB) == premise_ids
    assert set(ALL_ATOMIC_TYPE_MAP_KB) == atomic_ids
    assert len(ALL_ATOMIC_TYPE_MAP_KB) == 40
    assert set(TROPE_MAP_KB) == trope_ids
    assert len(TROPE_MAP_KB) == 44
    assert set(CURATED_COMBO_MAP_KB) == preset_ids
    assert len(CURATED_COMBO_MAP_KB) == 42

    world_required = (
        'spatial_topology', 'scale_and_depth', 'exclusive_elements',
        'placement_and_ownership', 'design_vs_omit', 'map_entry_guidance',
        'downstream_hooks', 'role_as_subtype',
    )
    for tid in genre_ids | setting_ids:
        spec = ALL_ATOMIC_TYPE_MAP_KB[tid]
        for field in world_required:
            assert spec.get(field), (tid, field)
        assert isinstance(spec['exclusive_elements'], list) and len(spec['exclusive_elements']) >= 3

    for pid in premise_ids:
        spec = PREMISE_MAP_KB[pid]
        for field in ('spacetime_boundary', 'overlay_impact', 'must_omit', 'downstream_handoff'):
            assert spec.get(field), (pid, field)

    for tr_id in trope_ids:
        spec = TROPE_MAP_KB[tr_id]
        for field in ('spatial_demand', 'must_have_nodes', 'scale_and_density_shift', 'must_omit_or_guard', 'compatibility_notes'):
            assert spec.get(field), (tr_id, field)

    for preset_id in preset_ids:
        spec = CURATED_COMBO_MAP_KB[preset_id]
        for field in ('label', 'fusion_architecture', 'scale_and_layers', 'core_anchors', 'tension_resolution', 'omissions'):
            assert spec.get(field), (preset_id, field)


def test_every_type_pair_synergy_is_valid_and_compatible() -> None:
    valid_ids = set(ALL_ATOMIC_TYPE_MAP_KB)
    assert len(TYPE_PAIR_SYNERGIES) >= 30
    for pair, spec in TYPE_PAIR_SYNERGIES.items():
        assert len(pair) == 2
        a, b = tuple(pair)
        assert a in valid_ids and b in valid_ids
        assert are_types_compatible(a, b), f'Incompatible pair in TYPE_PAIR_SYNERGIES: {a}, {b}'
        assert spec.get('title') and spec.get('rule')


# ── 2. Strict Selection Resolution & Zero Legacy Borrowing ────────────────────

def test_urban_gaowu_never_borrows_xuanhuan_via_legacy_type_ids() -> None:
    selection = {
        'combo': {
            'channel': 'male',
            'main_type': 'AT_DUSHI',
            'sub_types': ['AT_GAOWU', 'AT_CHONGSHENG'],
            'tropes': ['TR_SHENGJI', 'TR_TIANFU'],
        },
        'label': '男频 › 都市 + 高武 + 重生 › 升级流 / 天赋觉醒',
        'legacy_type_ids': ['GENRE_DUSHI', 'GENRE_XUANHUAN'],
    }
    pkt = retrieve_world_map_kb(selection)
    assert pkt['resolved']['ordered_types'] == ['AT_DUSHI', 'AT_GAOWU', 'AT_CHONGSHENG']
    assert pkt['resolved']['primary_world_type'] == 'AT_DUSHI'
    assert pkt['resolved']['secondary_world_types'] == ['AT_GAOWU']
    assert pkt['resolved']['premises'] == ['AT_CHONGSHENG']
    assert [cb['id'] for cb in pkt['curated_combos']] == ['P_M_XH_09']
    assert any(set(s['types']) == {'AT_DUSHI', 'AT_GAOWU'} for s in pkt['type_pair_synergies'])

    rendered = render_world_map_kb(selection)
    for must in ('主体世界空间骨架（都市）', '叠加【高武】', '前提【重生】', '流派【升级流】', '流派【天赋觉醒】', '现代都市高武边界'):
        assert must in rendered
    # Strict zero bleed: must NOT pull 玄幻 / 仙侠 / 御兽流 / 宗门流 / 游戏电竞 clauses
    for forbidden in ('玄幻', '仙侠', '御兽流', '宗门流', '宫斗', '星际', '游戏/电竞'):
        assert forbidden not in rendered, f'Leaked forbidden term {forbidden!r} into 都市+高武 KB'


def test_premise_as_main_type_anchors_world_skeleton_properly() -> None:
    selection = {
        'combo': {
            'channel': 'female',
            'main_type': 'AT_CHONGSHENG',
            'sub_types': ['AT_GUDAI', 'AT_GONGTING'],
            'tropes': ['TR_GONGDOU', 'TR_NUEZHA'],
        },
    }
    pkt = retrieve_world_map_kb(selection)
    assert pkt['resolved']['primary_world_type'] == 'AT_GUDAI'
    assert pkt['resolved']['secondary_world_types'] == ['AT_GONGTING']
    assert pkt['resolved']['premises'] == ['AT_CHONGSHENG']
    assert pkt['primary_world_spec']['id'] == 'AT_GUDAI'
    assert any(set(s['types']) == {'AT_GUDAI', 'AT_GONGTING'} for s in pkt['type_pair_synergies'])
    assert [cb['id'] for cb in pkt['curated_combos']] == ['P_F_GD_03']

    rendered = render_world_map_kb(selection)
    assert '主体世界空间骨架（古代）' in rendered
    assert '叠加【宫廷】' in rendered
    assert '前提【重生】' in rendered
    assert '重生时间切片红线' in rendered
    for forbidden in ('赛博', '星际', '高武', '仙侠', '电竞'):
        assert forbidden not in rendered


def test_pure_kuaichuan_without_world_subtype_does_not_fabricate_genre() -> None:
    selection = {'label': '女频 › 快穿 › 虐渣流 / 甜宠流'}
    pkt = retrieve_world_map_kb(selection)
    assert pkt['resolved']['primary_world_type'] == ''
    assert pkt['resolved']['premises'] == ['AT_KUAICHUAN']
    assert pkt['primary_world_spec'] is None
    assert pkt['curated_combos'] == []
    rendered = render_world_map_kb(selection)
    assert '前提【快穿】' in rendered
    assert '跨界克制红线' in rendered
    assert '主体世界空间骨架' not in rendered


# ── 3. Strict Curated Combo Isolation (Zero Unselected-Trope Pulling) ─────────

def test_single_trope_never_pulls_multi_trope_curated_presets() -> None:
    selection = {'label': '男频 › 玄幻 + 东方玄幻 › 升级流'}
    pkt = retrieve_world_map_kb(selection)
    assert pkt['curated_combos'] == []
    assert any(set(s['types']) == {'AT_XUANHUAN', 'AT_DONGFANG_XH'} for s in pkt['type_pair_synergies'])
    rendered = render_world_map_kb(selection)
    for unselected in ('家族流', '宗门流', '御兽流', '废柴流', '无敌流', '逆袭流'):
        assert unselected not in rendered


def test_broader_matching_curated_combo_deduplicates_narrower_subset_combo() -> None:
    # P_M_XH_03 requires {废柴流, 逆袭流, 升级流}; P_M_XH_01 requires {升级流, 逆袭流}.
    # Only the exact broader combo P_M_XH_03 should be emitted.
    selection = {'label': '男频 › 玄幻 › 废柴流 / 逆袭流 / 升级流'}
    pkt = retrieve_world_map_kb(selection)
    assert [cb['id'] for cb in pkt['curated_combos']] == ['P_M_XH_03']


def test_channel_isolation_blocks_cross_channel_curated_presets() -> None:
    # Same type+tropes in male vs female must only match their own channel's presets
    male_pkt = retrieve_world_map_kb({'label': '男频 › 都市 › 逆袭流 / 商战流'})
    female_pkt = retrieve_world_map_kb({'label': '女频 › 言情 + 都市 › 甜宠流 / 先婚后爱'})
    assert all(cb['id'].startswith('P_M_') for cb in male_pkt['curated_combos'])
    assert [cb['id'] for cb in female_pkt['curated_combos']] == ['P_F_MD_02']


# ── 4. Cross-Genre Isolation Across Diverse Real Novel Combos ─────────────────

@pytest.mark.parametrize(
    ('label', 'must_contain', 'must_not_contain'),
    [
        (
            '女频 › 言情 › 甜宠流 / 先婚后爱',
            ('主体世界空间骨架（言情）', '流派【甜宠流】', '流派【先婚后爱】', '生活与情感主轴边界'),
            ('修仙', '灵脉', '异兽', '星际', '赛博', '宫斗', '武馆', '副本', '荒野'),
        ),
        (
            '男频 › 仙侠 + 古典修仙 › 凡人流 / 苟道流',
            ('主体世界空间骨架（仙侠）', '叠加【古典修仙】', '流派【凡人流】', '流派【苟道流】', '仙侠 + 古典修仙'),
            ('都市高武', '赛博', '星际', '电竞', '豪门', '娱乐圈'),
        ),
        (
            '男频 › 悬疑 + 推理 › 探案流',
            ('主体世界空间骨架（悬疑）', '叠加【推理】', '悬疑 + 推理', '现实逻辑探案边界'),
            ('灵异', '修仙', '异兽', '星际', '宫斗', '仙侠'),
        ),
        (
            '男频 › 科幻 + 星际 › 升级流 / 争霸流',
            ('主体世界空间骨架（科幻）', '叠加【星际】', '科幻 + 星际', '科技与近未来/深空边界'),
            ('修仙', '灵脉', '宫斗', '宅斗', '古风', '武馆'),
        ),
        (
            '男频 › 游戏 + 电竞 › 升级流 / 逆袭流',
            ('主体世界空间骨架（游戏）', '叠加【电竞】', '游戏 + 电竞'),
            ('修仙', '灵脉', '宫斗', '星际', '异兽'),
        ),
        (
            '女频 › 年代现实 › 种田流 / 经商流',
            ('主体世界空间骨架（年代现实）', '流派【种田流】', '流派【经商流】', '现实日常/当代题材边界'),
            ('修仙', '灵脉', '赛博', '星际', '高武', '异兽'),
        ),
        (
            '男频 › 古代 + 历史 + 战争 › 权谋流 / 争霸流',
            ('主体世界空间骨架（古代）', '叠加【历史】', '叠加【战争】', '古代现实时代边界'),
            ('赛博', '星际', '修仙', '电竞', '娱乐圈'),
        ),
        (
            '男频 › 末世 + 高武 › 囤货流 / 基建流',
            ('主体世界空间骨架（末世）', '叠加【高武】', '末世 + 高武', '流派【囤货流】', '流派【基建流】'),
            ('宫斗', '娱乐圈', '电竞', '修仙'),
        ),
        (
            '男频 › 都市 + 系统 › 神豪流 / 商战流',
            ('主体世界空间骨架（都市）', '前提【系统】', '系统边界红线', '流派【神豪流】'),
            ('修仙', '灵脉', '异兽', '宫斗', '星际'),
        ),
        (
            '男频 › 同人 › 升级流',
            ('主体世界空间骨架（同人）', '同人忠实红线'),
            ('宫斗', '娱乐圈', '年代现实'),
        ),
    ],
)
def test_diverse_combos_render_tailored_kb_with_zero_cross_genre_bleed(
    label: str,
    must_contain: tuple[str, ...],
    must_not_contain: tuple[str, ...],
) -> None:
    rendered = render_world_map_kb(label)
    for token in must_contain:
        assert token in rendered, f'Missing {token!r} for {label}'
    for forbidden in must_not_contain:
        assert forbidden not in rendered, f'Unexpected leak {forbidden!r} in {label}'


def test_legacy_genre_fallback_works_only_when_combo_and_label_absent() -> None:
    resolved = resolve_world_map_selection({'genre_ids': ['GENRE_XUANYI', 'GENRE_TUILI']})
    assert resolved['source'] == 'legacy_genre_ids'
    assert resolved['ordered_types'] == ['AT_XUANYI', 'AT_TUILI']
    assert resolved['channel'] == ''

    resolved_named = resolve_world_map_selection({'genres': [{'id': 'GENRE_LISHI', 'name': '古代'}]})
    assert resolved_named['ordered_types'] == ['AT_GUDAI']


def test_empty_selection_returns_core_principles_without_inventing_genre() -> None:
    pkt = retrieve_world_map_kb({})
    assert pkt['resolved']['ordered_types'] == []
    assert pkt['primary_world_spec'] is None
    assert pkt['curated_combos'] == []
    rendered = render_world_map_kb({})
    assert '一、世界地图造图通则' in rendered
    assert '主体世界空间骨架' not in rendered


# ── 5. Extended Plain-Text World Map Parser (`边界` / `通道` / `跨区势力`) ───────

def test_world_map_data_supports_global_and_regional_boundaries_routes_and_cross_factions() -> None:
    raw = (
        '世界设定：现代滨海都市高武\n'
        '边界：东海城防高墙（隔开城区与外海荒野）\n'
        '通道：跨海高速大桥（连结洄江市与外海前哨岛）\n'
        '跨区势力：华东武道总会\n\n'
        '区域：洄江市（省域核心港城）\n'
        '区域势力：洄江武协\n'
        '地点：滨海三中（公办武科中学）\n'
        '通道：旧港货运渡口（限通行证夜航）\n\n'
        '区域：外海前哨岛（城防高墙以东二十里）\n'
        '边界：礁石封锁带（退潮可见旧防线）\n'
        '区域势力：外海守备营\n'
        '地点：补给船坞（军民共管）\n'
    )
    atlas = {'text': raw}
    assert not check_world_macro_atlas_substance(atlas)
    names = collect_known_story_entities(world_macro_atlas=atlas)
    assert {
        '东海城防高墙', '跨海高速大桥', '华东武道总会',
        '洄江市', '洄江武协', '滨海三中', '旧港货运渡口',
        '外海前哨岛', '礁石封锁带', '外海守备营', '补给船坞',
    } == names

    # Volume touching only 洄江市 keeps global header (世界设定+边界+通道+跨区势力) + 洄江市, omits 区域：外海前哨岛 block
    scoped = format_world_macro_atlas_prose(atlas, volume_context='主角在滨海三中备战武考并联系华东武道总会。')[-1]
    assert '华东武道总会' in scoped and '跨海高速大桥' in scoped and '滨海三中' in scoped
    assert '区域：外海前哨岛' not in scoped and '补给船坞' not in scoped and '外海守备营' not in scoped

    # Targets extract global cross-region faction and regional corridor cleanly
    targets = extract_volume_unlock_targets(
        atlas, 1, volume_context='华东武道总会经由旧港货运渡口向滨海三中调拨物资。'
    )
    assert [r['region_name'] for r in targets['unlock_regions']] == ['洄江市']
    assert [f['faction_name'] for f in targets['unlock_factions']] == ['华东武道总会']
    assert sorted((loc['location_name'], loc['features']) for loc in targets['unlock_locations']) == [
        ('旧港货运渡口', '通道'),
        ('滨海三中', ''),
    ]


def test_regionless_location_still_rejected_as_unstructured_text() -> None:
    bad = {'text': '世界设定：滨海都市\n地点：未归属码头\n'}
    assert not collect_known_story_entities(world_macro_atlas=bad)


# ── 6. Prompt Builder & Relay Compatibility ───────────────────────────────────

def test_build_world_map_prompt_combines_concise_prompt_and_exact_kb(monkeypatch: pytest.MonkeyPatch) -> None:
    selection = {'combo': {'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU'], 'tropes': ['TR_SHENGJI']},
                 'label': '男频 › 都市 + 高武 › 升级流'}
    prompt = build_world_map_prompt(selection)
    assert prompt.startswith(WORLD_MAP_PROMPT)
    assert '【本题材与流派组合专属世界地图知识库】' in prompt
    assert '主体世界空间骨架（都市）' in prompt
    assert '叠加【高武】' in prompt
    assert '流派【升级流】' in prompt
    assert '小说级命名规范' in prompt and '现代超凡命名语感' in prompt
    assert '仙侠' not in prompt and '玄幻' not in prompt

    # Verify OpenAICompatProvider preserves the composed prompt verbatim when `_preserve_messages=True`
    messages = [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': selection['label']}]
    relay = openai_compat.OpenAICompatProvider('http://localhost/v1', 'unused')
    post = Mock(return_value=({'choices': [{'finish_reason': 'stop', 'message': {'content': 'ok'}}]}, None))
    monkeypatch.setattr(openai_compat, 'post', post)
    assert relay.generate(messages, model='gemini-4-local', _preserve_messages=True).text == 'ok'
    assert post.call_args.args[1]['messages'] == messages


@pytest.mark.parametrize(
    ('types', 'expected_key'),
    [
        (['AT_YANQING'], 'modern_life'),
        (['AT_DUSHI', 'AT_ZHICHANG'], 'modern_life'),
        (['AT_DUSHI', 'AT_GAOWU'], 'modern_supernatural'),
        (['AT_NIANDAI'], 'era_realistic'),
        (['AT_GUDAI', 'AT_GONGTING'], 'ancient_realistic'),
        (['AT_XIANXIA', 'AT_GUDIAN_XX'], 'eastern_fantasy'),
        (['AT_QIHUAN', 'AT_YISHI'], 'western_fantasy'),
        (['AT_KEHUAN', 'AT_XINGJI'], 'scifi_cyber'),
    ],
)
def test_naming_craft_routes_to_exact_era_family(types: list[str], expected_key: str) -> None:
    assert select_naming_craft(types) == ERA_NAMING_CRAFT[expected_key]


# ── 7. Supplemental Task: Hierarchy, Control, Opening Zone, Length & Special Zones ─

def test_100_percent_hierarchy_profile_coverage_for_all_35_world_types() -> None:
    world_ids = {row['id'] for row in ATOMIC_TYPES if row['kind'] != 'premise'}
    assert set(TYPE_HIERARCHY_PROFILES) == world_ids
    assert len(TYPE_HIERARCHY_PROFILES) == 35
    valid_mobilities = {
        'tiered_realm', 'deep_local', 'corridor_network',
        'closed_high_density', 'dual_track', 'hub_and_world',
    }
    for tid in world_ids:
        spec = TYPE_HIERARCHY_PROFILES[tid]
        for field in (
            'typical_levels', 'branch_depth_rule', 'ownership_patterns',
            'opening_zone_archetypes', 'stage_mapping_hint',
        ):
            assert spec.get(field), (tid, field)
        assert spec['spatial_mobility'] in valid_mobilities


@pytest.mark.parametrize(
    ('length_prefs', 'expected_tier', 'must_contain'),
    [
        ({'length_mode': 'micro_short', 'target_words': 20_000}, 'micro_short', '极短篇体量'),
        ({'length_mode': 'tiered', 'target_words': 300_000}, 'compact_long', '紧凑长篇体量'),
        ({'length_mode': 'tiered', 'target_words': 500_000}, 'medium_long', '中长篇体量'),
        ({'length_mode': 'tiered', 'target_words': 1_000_000}, 'standard_long', '标准百万字长篇体量'),
        ({'length_mode': 'tiered', 'target_words': 2_000_000}, 'epic_long', '超长篇体量'),
        ({}, 'unspecified', '篇幅未硬性限定'),
    ],
)
def test_autonomous_length_scaling_adapts_without_rigid_quotas(
    length_prefs: dict, expected_tier: str, must_contain: str,
) -> None:
    scale = parse_book_scale(length_prefs)
    assert scale['tier'] == expected_tier
    assert must_contain in scale['guidance']
    prompt = build_world_map_prompt(
        '男频 › 仙侠 + 古典修仙 › 凡人流',
        book_context={'length_preferences': length_prefs, 'author_idea': '山村少年踏入灵途'},
    )
    assert must_contain in prompt
    assert '拒绝统一数量配额' in prompt
    assert '开篇活动区' in prompt
    assert '紧扣已提供的作者构想与金手指方向' in prompt


def test_opening_zone_switches_to_incremental_fallback_when_no_author_idea() -> None:
    prompt = build_world_map_prompt('男频 › 玄幻 + 东方玄幻 › 升级流')
    assert '构想/主角未全定时的留白与后续补全' in prompt
    assert '紧扣已提供的作者构想与金手指方向' not in prompt


def test_special_zones_strictly_isolated_per_genre() -> None:
    assert len(SPECIAL_ZONE_CATALOG) == 11
    romance_zones = select_special_zones(['AT_YANQING'], business=False)
    romance_blob = str(romance_zones)
    assert '秘境' not in romance_blob and '荒野' not in romance_blob and '副本' not in romance_blob

    mystery_zones = select_special_zones(['AT_XUANYI', 'AT_TUILI'], business=False)
    mystery_blob = str(mystery_zones)
    assert '悬疑/推理专属特殊性质区域' in mystery_blob
    assert '灵异' not in mystery_blob and '民俗' not in mystery_blob and '秘境' not in mystery_blob

    xianxia_zones = select_special_zones(['AT_XIANXIA'], business=False)
    xianxia_blob = str(xianxia_zones)
    assert '仙侠专属特殊性质区域' in xianxia_blob and '玄幻' not in xianxia_blob


def test_extract_map_hierarchy_tracks_variable_depth_control_and_opening_zone() -> None:
    from nw.world_map_data import extract_map_hierarchy, format_world_map

    raw = (
        '世界设定：古典修仙五级界域格局\n'
        '跨区势力：万商盟（跨洲灵石与灵舟商盟）\n'
        '一级区域：人界\n'
        '　二级区域：青州（掌控：大乾皇朝名义疆域）\n'
        '　　三级区域：大乾皇朝（掌控：大乾皇室）\n'
        '　　　四级区域：临安城（开篇活动区；掌控：大乾官府）\n'
        '　　　　区域势力：临安商会\n'
        '　　　　地点：百宝阁（掌控：临安商会）\n'
        '　　　　地点：城南矿场（争议：临安官府与黑山帮争夺）\n'
        '　　　四级区域：青松宗领地（独立掌控：青松宗）\n'
        '　　　　地点：试炼塔（掌控：青松宗）\n'
        '　　　四级区域：断魂林（险地；无主无人区）\n'
        '　二级区域：中州（远方高阶大域；掌控：各大圣地分治）\n'
        '一级区域：灵界（远方上界；传闻飞升可达）\n'
    )
    nodes = extract_map_hierarchy({'text': raw})
    by_name = {n['name']: n for n in nodes}
    assert by_name['临安城']['parent'] == '大乾皇朝'
    assert by_name['临安城']['ancestors'] == ['人界', '青州', '大乾皇朝']
    assert by_name['临安城']['is_opening_zone'] is True
    assert by_name['临安城']['control_relation'] == '掌控：大乾官府'
    assert by_name['青松宗领地']['parent'] == '大乾皇朝'
    assert by_name['青松宗领地']['control_relation'] == '独立掌控：青松宗'
    assert by_name['城南矿场']['parent'] == '临安城'
    assert by_name['城南矿场']['control_relation'] == '争议：临安官府与黑山帮争夺'
    assert by_name['断魂林']['control_relation'] == '无主无人区'
    assert by_name['中州']['parent'] == '人界'
    assert by_name['灵界']['parent'] == ''

    # Scoped reading for volume 1 in 临安城 includes its full ancestor chain (人界→青州→大乾皇朝→临安城) and omits 灵界 & 中州
    scoped = format_world_map({'text': raw}, '主角在百宝阁换取灵石并探查城南矿场。')[-1]
    assert '一级区域：人界' in scoped and '二级区域：青州' in scoped and '四级区域：临安城' in scoped
    assert '一级区域：灵界' not in scoped and '二级区域：中州' not in scoped


def test_extract_map_hierarchy_supports_natural_chinese_control_clauses() -> None:
    from nw.world_map_data import extract_map_hierarchy

    raw = (
        '世界设定：现代都市与高武裂隙并存\n'
        '一级区域：东海省（东海行省武管局实控）\n'
        '　二级区域：临海市（临海市武管局实控）\n'
        '　　三级区域：老港区（开篇活动区，老港街道办实控）\n'
        '　　　地点：潮汐旧货市场（老港商盟与城管共管）\n'
        '　　　地点：东海武协分馆（东海武协独立掌控）\n'
        '　　三级区域：黑礁裂隙区（高危无人区，驻军与武协联合封控）\n'
    )
    nodes = extract_map_hierarchy({'text': raw})
    by_name = {n['name']: n for n in nodes}
    assert by_name['老港区']['is_opening_zone'] is True
    assert '实控' in by_name['老港区']['control_relation']
    assert '共管' in by_name['潮汐旧货市场']['control_relation']
    assert '独立掌控' in by_name['东海武协分馆']['control_relation']
    assert '无人区' in by_name['黑礁裂隙区']['control_relation']



