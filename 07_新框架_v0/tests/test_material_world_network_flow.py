from six_step_fixture import DesktopBook, RecordingModel, user_json, work_items, world_replies


def test_formula_and_its_units_travel_with_one_world_card(tmp_path):
    formula = 'P=E×Q；总量 E 以灵值计，范围 0 至 100 灵值。'
    limits = '只适用于经校准的滤晶匣，Q 取当日验标系数。'
    book = DesktopBook(tmp_path, RecordingModel(world_replies({'rule': formula, 'limits': limits})))
    book.start(chapter_count=1)
    book.reopen()

    saved = book.cards()['ferry']['body']
    context = work_items(user_json(book.model.calls[5]))
    assert saved['rule'] == formula and saved['limits'] == limits
    assert formula in context['card:ferry'] and limits in context['card:ferry']
    assert 'material_work' not in user_json(book.model.calls[4])
