from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def test_switching_pov_changes_access_to_character_text_without_rewriting_cards(tmp_path):
    next_chapter = {**CHAPTER, 'title': '老乔的选择', 'pov': '老乔', 'text': '老乔自己决定要不要开口。'}
    model = RecordingModel(book_replies() + chapter_replies() + [next_chapter] + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=2)

    first = work_items(user_json(model.calls[5]))
    assert 'pov:ren' in first and 'pov:qiao' not in first
    assert '远湾口令' not in first['card:qiao']
    assert '开口前捋一下绳头' in first['card:qiao']
    book.decide(FINAL_GATE, 'accept')

    second = work_items(user_json(model.calls[10]))
    assert 'pov:qiao' in second and 'pov:ren' not in second
    assert '远湾口令' in second['card:qiao']
    assert '她想核清失踪货物的去向' not in second['card:ren']
    assert '远湾口令' in book.cards()['qiao']['body']['text']
