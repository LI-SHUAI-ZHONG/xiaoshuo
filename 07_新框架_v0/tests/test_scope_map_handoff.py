from nw.world_map_data import format_world_map, map_names, volume_map, volume_targets


HEADER = '世界设定：群岛\n通道：公海航路\n'
EAST = '总区域：东海（暖流）\n边界：雾墙\n通道：潮门\n跨区势力：海商会\n'
PORT = '区域：旧港\n地点：钟楼（红砖）\n区域势力：船工会\n'
ISLAND = '区域：石岛\n特殊地点：沉船湾\n'
WEST = '总区域：西海\n通道：暗流\n'
TOWN = '区域：盐镇\n地点：钟楼（木制）\n地点：盐仓\n'
ATLAS = {'text': HEADER + EAST + PORT + ISLAND + WEST + TOWN}


def test_scope_and_child_selection_preserve_source_blocks():
    assert {'东海', '西海', '沉船湾', '海商会'} <= map_names(ATLAS)
    assert format_world_map(ATLAS)[-1] == ATLAS['text']
    assert format_world_map(ATLAS, '东海')[-1] == HEADER + EAST + PORT + ISLAND
    assert format_world_map(ATLAS, '海商会经过潮门')[-1] == HEADER + EAST
    assert format_world_map(ATLAS, {'本卷': '东海', '章': ['船工会']})[-1] == HEADER + EAST + PORT
    assert format_world_map(ATLAS, '沉船湾至盐仓')[-1] == HEADER + EAST + ISLAND + WEST + TOWN


def test_ambiguous_place_requires_owner():
    assert format_world_map(ATLAS, '钟楼')[-1] == HEADER
    assert format_world_map(ATLAS, '旧港的钟楼')[-1] == HEADER + EAST + PORT
    assert format_world_map(ATLAS, '东海·钟楼')[-1] == HEADER + EAST + PORT
    assert format_world_map(ATLAS, '西海·钟楼')[-1] == HEADER + WEST + TOWN
    assert format_world_map(ATLAS, '盐镇到东海·钟楼')[-1] == HEADER + EAST + PORT + WEST + TOWN
    assert volume_map(ATLAS, '盐镇到东海·钟楼')['locations'][0]['region'] == '旧港'


def test_reading_scope_does_not_unlock_every_child_or_treat_scope_as_a_place():
    rows = volume_map(ATLAS, '东海', for_reading=True)
    assert rows['world_map_tiers'] == [
        {'region_name': name, 'parent_region': '东海'} for name in ('旧港', '石岛')
    ]
    assert not any(volume_map(ATLAS, '东海').values())
    targets = volume_targets(ATLAS, 1, '东海·钟楼和潮门', [{'title': '西海·钟楼'}])
    assert targets['unlock_regions'] == rows['world_map_tiers'][:1]
    assert [(r['region'], r['location_name']) for r in targets['unlock_locations']] == [
        ('东海', '潮门'), ('旧港', '钟楼'),
    ]


def test_flat_maps_and_prose_remain_compatible():
    flat = {'text': HEADER + PORT + ISLAND}
    assert format_world_map(flat, '沉船湾')[-1] == HEADER + ISLAND
    assert volume_map(flat, '沉船湾')['world_map_tiers'] == [{'region_name': '石岛'}]
    prose = {'text': '海上有两座孤岛。'}
    assert format_world_map(prose, '孤岛')[-1] == prose['text']


ROOT = '一级区域：蓝星\n2级区域：大夏国\n三级区域：临江市\n通道：沿江线\n'
NORTH = '四级区域：北港\n边界：旧城墙\n'
SCHOOL = '五级区域：一中\n地点：训练馆（旧馆）\n区域势力：校队\n'
LAB = '6级区域：研究楼\n地点：力学室\n'
SOUTH = '四级区域：南港\n5级区域：一中\n地点：训练馆（新馆）\n'
OTHER = '一级区域：红星\n二级区域：小城\n地点：车站\n'
TREE = {'text': HEADER + ROOT + NORTH + SCHOOL + LAB + SOUTH + OTHER}


def test_variable_depth_and_separate_roots():
    assert format_world_map(TREE, '力学室')[-1] == HEADER + ROOT + NORTH + SCHOOL + LAB
    assert format_world_map(TREE, '小城')[-1] == HEADER + OTHER
    assert format_world_map(TREE, '蓝星')[-1] == HEADER + ROOT + NORTH + SCHOOL + LAB + SOUTH
    assert format_world_map(TREE, '临江市', include_children=False)[-1] == HEADER + ROOT
    assert format_world_map(TREE, '校队与车站', include_children=False)[-1] == HEADER + ROOT + NORTH + SCHOOL + OTHER
    assert format_world_map(ATLAS, '东海', include_children=False)[-1] == HEADER + EAST


def test_same_school_and_facility_names_require_branch_context():
    assert format_world_map(TREE, '一中的训练馆', include_children=False)[-1] == HEADER
    assert format_world_map(TREE, '临江市北港·一中·训练馆', include_children=False)[-1] == HEADER + ROOT + NORTH + SCHOOL
    assert format_world_map(TREE, '南港的训练馆', include_children=False)[-1] == HEADER + ROOT + SOUTH
    targets = volume_targets(TREE, 2, '北港一中训练馆', [{'title': '南港一中训练馆'}])
    assert targets['unlock_regions'] == [
        {'region_name': '北港', 'parent_region': '临江市'},
        {'region_name': '一中', 'parent_region': '北港'},
    ]
    assert [e['location_name'] for e in targets['unlock_locations']] == ['训练馆']


def test_two_digit_depth_and_return_to_sibling():
    raw = '一级区域：星球\n十级区域：校园\n第十一级区域：食堂\n11级区域：操场\n地点：跑道\n'
    assert format_world_map({'text': raw}, '跑道')[-1] == raw.replace('第十一级区域：食堂\n', '')
