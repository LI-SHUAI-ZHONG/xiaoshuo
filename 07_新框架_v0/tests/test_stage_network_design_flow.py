from six_step_fixture import CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def test_new_episode_character_is_created_once_with_existing_cast_ids(tmp_path):
    new_character = {'id': 'guard', 'name': '巡夜人', 'text': '认得两种印章，但没见过收据。'}
    chapter = {**CHAPTER, 'pov': '巡夜人', 'characters': ['guard', '新误拼', '小任', 'ren'],
               'new_character_cards': [new_character]}
    replies = book_replies(chapter=chapter) + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=1)

    scene = book.cards()['scene_ch1_1']['body']
    assert scene['pov'] == 'guard'
    assert scene['characters'] == ['guard', 'ren']
    context = work_items(user_json(book.model.calls[5]))
    assert '认得两种印章' in context['card:guard']
    assert 'card:qiao' not in context
