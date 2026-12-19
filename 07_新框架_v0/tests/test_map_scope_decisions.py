"""Selections determine the map's era, locations and institutions."""

import pytest

from nw.world_map import WORLD_MAP_PROMPT, build_world_map_prompt
from nw.world_map_kb import (
    GENRE_MAP_KB,
    PREMISE_MAP_KB,
    SETTING_MAP_KB,
    retrieve_world_map_kb,
    select_naming_craft,
)


@pytest.mark.parametrize('premise', list(PREMISE_MAP_KB))
def test_premise_does_not_choose_an_era(premise: str) -> None:
    selection = {'combo': {'channel': 'female', 'main_type': premise}}
    prompt = build_world_map_prompt(selection)
    assert f"前提【{PREMISE_MAP_KB[premise]['name']}】" in prompt
    assert '主体世界空间骨架' not in prompt
    assert not select_naming_craft([premise])
    assert '当代现实命名语感' not in prompt
    assert '现实日常/当代题材边界' not in prompt
    assert '公司' not in prompt
    assert '开篇公开' in prompt


@pytest.mark.parametrize(
    ('selection', 'expected', 'excluded'),
    [
        ('女频 › 快穿 + 古代 + 宫廷', ('跨界克制红线', '古代写实命名语感'), ('当代现实命名语感', '公司')),
        ('男频 › 穿越 + 都市', ('当代现实命名语感', '当代真实生活'), ('古代写实命名语感',)),
        ('女频 › 重生 + 年代现实', ('年代写实命名语感', '重生时间切片红线'), ('当代真实生活',)),
        ('男频 › 穿越 + 仙侠', ('东方幻想命名语感', '主体世界空间骨架（仙侠）'), ('当代现实命名语感',)),
    ],
)
def test_premise_with_setting_uses_selected_world(
    selection: str, expected: tuple[str, ...], excluded: tuple[str, ...]
) -> None:
    prompt = build_world_map_prompt(selection)
    for term in expected:
        assert term in prompt
    for term in excluded:
        assert term not in prompt


def test_location_questions_allow_reuse_and_omission() -> None:
    prompt = build_world_map_prompt('男频 › 悬疑 + 推理')
    assert '无需逐类凑齐' in WORLD_MAP_PROMPT
    assert '已有地点能兼顾就复用' in prompt
    assert '完整布设' not in prompt and '自然布齐' not in prompt
    assert '区域势力：' in prompt and '跨区势力：' in prompt
    assert '现实逻辑探案边界' in prompt


@pytest.mark.parametrize('subtypes', [['AT_CHONGSHENG', 'AT_GAOWU'], ['AT_GAOWU', 'AT_CHONGSHENG']])
def test_urban_martial_arts_uses_selected_scale_and_hooks(subtypes: list[str]) -> None:
    selection = {
        'combo': {
            'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': subtypes,
            'tropes': ['TR_SHENGJI', 'TR_TIANFU'],
        },
    }
    packet = retrieve_world_map_kb(selection)
    city = packet['primary_world_spec']
    assert city['id'] == 'AT_DUSHI'
    for field in ('scale_and_depth', 'downstream_hooks'):
        assert city[field] == SETTING_MAP_KB['AT_GAOWU'][field]
    assert [combo['id'] for combo in packet['curated_combos']] == ['P_M_XH_09']
    prompt = build_world_map_prompt(selection)
    for term in ('通勤', '武道', '持牌药企', '城防', '重生时间切片红线', '现代超凡命名语感'):
        assert term in prompt
    for term in ('商战', '职场', '公司', '招投标', '金融商务区', '仙侠'):
        assert term not in prompt


def test_urban_selection_keeps_explicit_business_materials_without_leakage() -> None:
    plain = '男频 › 都市 + 重生'
    business = '男频 › 都市 + 重生 › 商战流 / 逆袭流'
    before = build_world_map_prompt(plain)
    packet = retrieve_world_map_kb(business)
    assert packet['primary_world_spec'] == GENRE_MAP_KB['AT_DUSHI']
    assert packet['premise_specs'] == [PREMISE_MAP_KB['AT_CHONGSHENG']]
    assert [combo['id'] for combo in packet['curated_combos']] == ['P_M_DS_01']
    assert '招投标' in build_world_map_prompt(business)
    assert '商战' not in before and '招投标' not in before
    assert build_world_map_prompt(plain) == before
    assert '商战' not in build_world_map_prompt('男频 › 悬疑 + 都市')


def test_trope_guidance_requires_both_types_for_compound_label() -> None:
    for label in ('男频 › 都市 › 升级流', '男频 › 穿越 + 都市 › 天赋觉醒'):
        prompt = build_world_map_prompt(label)
        assert '都市高武' not in prompt and '武协' not in prompt
    full = build_world_map_prompt('男频 › 都市 + 高武 › 升级流 / 天赋觉醒')
    assert '都市高武表现为城内武考' in full
    assert '都市高武常与学校/武协合署' in full


def test_trope_guidance_keeps_only_selected_alternative_and_its_advice() -> None:
    prompt = build_world_map_prompt('女频 › 快穿 + 古代 › 甜宠流')
    assert '古代甜宠' in prompt and '清净共同起居与游历小景' in prompt
    assert '跨界克制红线' in prompt
    for unwanted in ('仙侠', '都市', '末世', '校园'):
        assert unwanted not in prompt
    fantasy = build_world_map_prompt('男频 › 仙侠 › 升级流')
    assert '仙侠表现为灵气域与秘境梯次' in fantasy
    assert '玄幻' not in fantasy
