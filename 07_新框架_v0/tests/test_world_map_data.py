"""Offline data tests for geographic world maps, independent of drafting or model calls."""
from __future__ import annotations

from typing import Any

import pytest

from nw.major_event_specs import (
    check_book_major_events_chain,
    check_world_macro_atlas_substance,
    collect_known_story_entities,
    extract_volume_unlock_targets,
    format_world_macro_atlas_prose,
    normalize_world_macro_atlas,
)


def _city() -> dict[str, Any]:
    return {
        'world_setting': '滨海现代都市',
        'world_boundary': '临江市行政界，外海有人居岛屿也属本市。',
        'social_system_and_hierarchy': '港区按工种发证，码头工、引水员和船长权限不同。',
        'scarce_resources_map': '深水泊位须向港务处排期。',
        'power_and_economy_rules': '普通人力和船用机械，船主按吨位结算。',
        'world_map_tiers': [{
            'region_name': '临江市',
            'position_and_neighbors': '陆地在西，出海口在东。',
            'boundary': '西侧以分水岭为界。',
            'connected_routes': '城际铁路接西邻，渡轮往返外岛。',
            'core_features_and_entry_threshold': '城区自由通行，货运作业区凭证进入。',
        }],
        'locations': [{'location_name': '石桥码头', 'region': '临江市', 'features': '唯一的深水泊位。'}],
        'faction_distribution': [{
            'faction_name': '临江市·远海船社', 'region': '临江市', 'core_interest_and_stance': '经营渡轮。',
        }],
    }


def test_single_city_needs_neither_cast_nor_future_crises() -> None:
    city = _city()
    assert not check_world_macro_atlas_substance(city, multi_volume=True)
    city['faction_distribution'] = []
    assert not check_world_macro_atlas_substance(city)
    assert not extract_volume_unlock_targets(city, 1)['unlock_regions']
    city['locations'][0]['region'] = '邻市'
    del city['world_boundary']
    del city['world_map_tiers'][0]['connected_routes']
    issues = ' '.join(check_world_macro_atlas_substance(city))
    assert '邻市' in issues and 'world_boundary' in issues and 'connected_routes' in issues
    assert 'core_cast_roster' not in issues
    city = _city()
    city['faction_distribution'][0]['faction_name'] = '远海船社'
    assert '须冠所属区域名' in ' '.join(check_world_macro_atlas_substance(city))


def test_extended_map_is_preserved_past_old_list_and_text_caps() -> None:
    city = _city()
    city['scarce_resources_map'] += '长' * 700 + '资料末尾'
    city['额外资料'] = {'标签': '风暴季封港'}
    for i in range(15):
        region = f'海岛{i}区'
        city['world_map_tiers'].append(
            dict(city['world_map_tiers'][0], region_name=region, parent_region='临江市')
        )
        city['locations'].append({'region': region, 'location_name': f'码头{i}号', 'features': f'吨位{i}'})
        city['faction_distribution'].append({
            'faction_name': f'{region}·船社{i}组', 'region': region, 'core_interest_and_stance': f'航线{i}',
            '补给': {'船只': f'拖船{i}'},
        })
    saved = normalize_world_macro_atlas({'world_macro_atlas': city})
    assert not check_world_macro_atlas_substance(saved)
    assert saved == city
    city['locations'].clear()
    assert len(saved['locations']) == 16
    text = '\n'.join(format_world_macro_atlas_prose(saved, compact=True))
    for value in ('资料末尾', '风暴季封港', '拖船14', '海岛14区·船社14组', '码头14号', '出海口在东'):
        assert value in text


@pytest.mark.parametrize('reference', ['石桥码头', '远海船社'])
def test_story_entities_include_locations_and_faction_short_names(reference: str) -> None:
    city = _city()
    names = collect_known_story_entities(world_macro_atlas=city)
    assert {'石桥码头', '临江市·远海船社', '远海船社', '临江市'} <= names
    event = {
        'event_title': '海上客运权招标', 'arena_location': '竞标大厅',
        'participants_and_factions': '林凡与张凯', 'required_chips_and_foreshadows': '旧船抵押合同',
        'trigger_choice_and_turn': '林凡撤回高价标，改用联营报价。',
        'protagonist_breakthrough_and_gain': '取得三年经营权。', 'irreversible_world_outcome': '旧航线改为联营。',
        'world_atlas_anchor': reference, 'feeds_into_finale_chip': '客运资格',
    }
    assert check_book_major_events_chain([event], atlas=city, min_count=1) == []


def test_volume_uses_current_references_and_existing_cards_instead_of_appearance_order() -> None:
    city = _city()
    city['world_status_quo_and_crisis'] = '隐藏危机'
    city['world_map_tiers'].append(dict(city['world_map_tiers'][0], region_name='外岛', parent_region='临江市'))
    city['locations'].append({'location_name': '海星港', 'region': '外岛', 'features': '潮间带适合勘探。'})
    city['faction_distribution'].append({
        'faction_name': '外岛·联运社', 'region': '外岛', 'core_interest_and_stance': '代管旧船。',
    })
    context = {'事件': {'核心地点': '海星港'}}
    text = '\n'.join(format_world_macro_atlas_prose(city, volume_index=3, volume_context=context))
    assert '外岛·联运社' in text and '海星港' in text and '区域·临江市' in text
    assert '远海船社' not in text and '隐藏危机' not in text
    cards = [{'body': {'title': '临江市', 'locations': '海星港'}}]
    selected = extract_volume_unlock_targets(city, 3, cards, volume_context='联运社')
    assert selected['unlock_regions'] == city['world_map_tiers'][1:]
    assert selected['unlock_factions'] == city['faction_distribution'][1:]
    assert not selected['unlock_locations'] and not selected['unlock_cast']
    city['faction_distribution'][0]['faction_name'] = '临江市·联运社'
    cards[0]['body']['factions_and_hierarchy'] = '临江市·联运社'
    selected = extract_volume_unlock_targets(city, 2, cards, volume_context='外岛·联运社')
    assert selected['unlock_factions'] == city['faction_distribution'][1:]


@pytest.mark.parametrize('explicit_city_row', [True, False])
def test_broad_city_reference_supplies_options_without_forcing_unlocks(explicit_city_row: bool) -> None:
    city = _city()
    top = city['world_map_tiers'][0]
    if not explicit_city_row:
        city['world_map_tiers'].clear()
        city['locations'].clear()
        city['faction_distribution'].clear()
    for district, site in [('西河区', '青桥站'), ('东海区', '蓝湾站')]:
        city['world_map_tiers'].append(dict(top, region_name=district, parent_region='临江市'))
        city['locations'].append({'location_name': site, 'region': district, 'features': '轨道交通站点'})
    assert '临江市' in collect_known_story_entities(world_macro_atlas=city)
    wide = '\n'.join(format_world_macro_atlas_prose(city, volume_context='临江市'))
    assert '青桥站' in wide and '蓝湾站' in wide
    narrow = '\n'.join(format_world_macro_atlas_prose(city, volume_context='临江市的西河区'))
    assert '青桥站' in narrow and '蓝湾站' not in narrow
    selected = extract_volume_unlock_targets(city, 2, volume_context='临江市')
    assert all(row['region_name'] == '临江市' for row in selected['unlock_regions'])
    assert all(row['region'] == '临江市' for row in selected['unlock_locations'])


_SETTING = '世界设定：蓝星高武世界\r\n\r\n'
_CITY = '区域：洄江市（江东省中部）\r\n区域势力：青隼猎团\r\n地点：白鹭洲大桥\r\n\r\n'
_DISTRICT = (
    '区域：船厂区（洄江市西部）\r\n区域势力：铁线拳社\r\n区域势力：同顺回收行\r\n'
    '地点：三号码头\r\n特殊地点：四号干船坞  \r\n\r\n'
)
_ISLAND = '区域: 白鹭洲 (洄江市中心)\n区域势力：白鹭会\n特殊地点：白鹭洲地下擂台'
_LIST = {'text': _SETTING + _CITY + _DISTRICT + _ISLAND}


def test_name_list_keeps_original_text_and_scopes_complete_local_blocks() -> None:
    saved = normalize_world_macro_atlas({'world_macro_atlas': _LIST})
    assert not check_world_macro_atlas_substance(saved)
    assert format_world_macro_atlas_prose(saved, compact=True)[-1] == _LIST['text']
    assert format_world_macro_atlas_prose(saved, volume_index=1)[-1] == _LIST['text']
    names = collect_known_story_entities(world_macro_atlas=saved)
    assert names == {
        '洄江市', '青隼猎团', '白鹭洲大桥', '船厂区', '铁线拳社', '同顺回收行', '三号码头',
        '四号干船坞', '白鹭洲', '白鹭会', '白鹭洲地下擂台',
    }
    context = [{'本卷剧情': {'活动范围': '林凡在四号干船坞追查失货。'}}]
    assert format_world_macro_atlas_prose(saved, volume_context=context)[-1] == _SETTING + _DISTRICT
    # The bridge belongs to the city. Its name contains the name of a different area.
    context = ['从白鹭洲大桥出发', {'支线': '铁线拳社收购旧船。'}]
    assert format_world_macro_atlas_prose(saved, volume_context=context)[-1] == _SETTING + _CITY + _DISTRICT
    assert format_world_macro_atlas_prose(saved, volume_context='临时增加的渔村')[-1] == _SETTING
    assert saved == _LIST


def test_name_list_unlocks_only_named_places_and_groups_in_each_volume() -> None:
    assert not extract_volume_unlock_targets(_LIST, 1)['unlock_regions']
    first = extract_volume_unlock_targets(_LIST, 1, volume_context='船厂区')
    assert [r['region_name'] for r in first['unlock_regions']] == ['船厂区']
    assert not first['unlock_locations'] and not first['unlock_factions']
    previous = [{'body': {'title': '船厂区', 'locations': '三号码头', 'factions_and_hierarchy': '同顺回收行'}}]
    second = extract_volume_unlock_targets(
        _LIST, 2, previous, volume_context='铁线拳社与同顺回收行从三号码头运货到四号干船坞，白鹭会接手。',
    )
    assert [r['region_name'] for r in second['unlock_regions']] == ['白鹭洲']
    assert [r['region_name'] for r in second['already_expanded_regions']] == ['船厂区']
    assert [r['faction_name'] for r in second['unlock_factions']] == ['铁线拳社', '白鹭会']
    assert second['unlock_locations'] == [{'region': '船厂区', 'location_name': '四号干船坞', 'features': '特殊地点'}]


def test_names_shared_by_regions_require_an_unambiguous_owner_even_on_old_cards() -> None:
    atlas = {'text': '区域：西河区\n地点：第一医院\n区域势力：联运社\n区域：东海区\n地点：第一医院\n区域势力：联运社'}
    assert not extract_volume_unlock_targets(atlas, 1, volume_context='第一医院和联运社')['unlock_regions']
    previous = [{'title': '西河区', 'locations': '第一医院', 'factions_and_hierarchy': '联运社'}]
    current = '东海区联运社为第一医院送药。'
    targets = extract_volume_unlock_targets(atlas, 2, previous, volume_context=current)
    assert [r['region_name'] for r in targets['unlock_regions']] == ['东海区']
    assert [r['region'] for r in targets['unlock_locations']] == ['东海区']
    assert [r['region'] for r in targets['unlock_factions']] == ['东海区']
    assert '西河区' not in '\n'.join(format_world_macro_atlas_prose(atlas, volume_context=current))
    cross = extract_volume_unlock_targets(atlas, 3, volume_context='西河区·联运社负责给东海区的第一医院送药。')
    assert [r['region'] for r in cross['unlock_locations']] == ['东海区']
    assert [r['region'] for r in cross['unlock_factions']] == ['西河区']


def test_unstructured_world_text_remains_available_without_creating_targets() -> None:
    atlas = {'text': '世界设定：滨海都市\n区域：港湾\n江面有三条轮渡线，风暴季只开通一条。'}
    assert not check_world_macro_atlas_substance(atlas)
    assert format_world_macro_atlas_prose(atlas, volume_context='林凡上船。')[-1] == atlas['text']
    assert not collect_known_story_entities(world_macro_atlas=atlas)
    assert not extract_volume_unlock_targets(atlas, 2, volume_context='港湾')['unlock_regions']


def test_name_list_does_not_force_a_map_reference_for_new_story_places() -> None:
    event = {
        'event_title': '旧厂房改租', 'arena_location': '滨江棉纺厂',
        'participants_and_factions': '方原与陈明', 'required_chips_and_foreshadows': '工人的联名担保书',
        'trigger_choice_and_turn': '陈明加价竞租，方原以承接欠薪换取原厂主让租。',
        'protagonist_breakthrough_and_gain': '方原拿到厂房租约，能独立接单。',
        'irreversible_world_outcome': '租约生效，原厂主交出生产线。', 'feeds_into_finale_chip': '独立生产能力',
    }
    assert not check_book_major_events_chain([event], atlas=_LIST, min_count=1)
