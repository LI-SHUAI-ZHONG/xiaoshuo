from six_step_fixture import DesktopBook, RecordingModel, material_row, seed_materials, user_json, world_replies

PRODUCTION = '湿雾井的灵雾经滤晶匣转化为凝聚态灵液。'
STORAGE = '滤晶匣产出的灵液存入青瓷仓。'
CONSUMPTION = '灯塔从青瓷仓领用灵液点灯。'
RENEWAL = '回雾池用熄灯后的余汽再生灵液，送回青瓷仓。'


def test_world_card_keeps_resource_cycle_together_for_chapter_planning(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(world_replies(
        {'rule': PRODUCTION, 'resources': STORAGE + CONSUMPTION + RENEWAL},
    )))
    book.start(chapter_count=1)

    world = user_json(book.model.calls[4])['world_cards'][0]
    assert world['rule'] == PRODUCTION
    assert world['resources'] == STORAGE + CONSUMPTION + RENEWAL


def test_world_material_search_filters_before_taking_its_window(tmp_path):
    from nw.step_materials_reader import retrieve_step_materials

    target = material_row('cycle', 'world', '回雾池', RENEWAL)
    noise = [material_row(f'dialogue-{i}', 'expression', '回雾池', RENEWAL) for i in range(12)]
    seed_materials(tmp_path, *noise, target)
    result = retrieve_step_materials(tmp_path, 'story_cards', '回雾池', limit=1, test_mode=True)
    assert [item['id'] for item in result] == ['cycle']
    assert result[0]['excerpt'] == RENEWAL
