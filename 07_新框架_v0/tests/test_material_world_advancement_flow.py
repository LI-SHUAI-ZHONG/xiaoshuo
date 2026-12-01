from six_step_fixture import DesktopBook, RecordingModel, user_json, work_items, world_replies


def test_advancement_threshold_from_world_card_reaches_chapter_and_review(tmp_path):
    rule = '养舟人必须把稳舵课计满三段才能领夜航牌。'
    limits = '只统计已经签记的实练，缺一段要先补练。'
    book = DesktopBook(tmp_path, RecordingModel(world_replies({'rule': rule, 'limits': limits})))
    book.start(chapter_count=1)

    chapter_world = user_json(book.model.calls[4])['world_cards'][0]
    assert (chapter_world['rule'], chapter_world['limits']) == (rule, limits)
    review = work_items(user_json(book.model.calls[6]))['card:ferry']
    assert rule in review and limits in review
