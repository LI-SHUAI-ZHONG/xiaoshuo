from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_studio_designs_next_chapter_after_acceptance_using_saved_predecessor(tmp_path):
    first = '[FAKE] 小任把缺一角的收据塞进抽屉，过了一夜才决定开口问。'
    second = {**CHAPTER, 'title': '重开抽屉', 'text': '小任摊开缺角的收据。'}
    model = RecordingModel(book_replies() + chapter_replies(text=first) + [second] + chapter_replies())
    book = DesktopBook(tmp_path, model)

    book.start(chapter_count=2)
    assert len(model.calls) == 9
    assert 'chapter_2' not in book.cards()
    page = book.decide(FINAL_GATE, 'accept')

    assert page['job']['step'] == FINAL_GATE
    chapter_two = user_json(model.calls[9])
    assert chapter_two['chapter_index'] == 2
    assert '缺一角的收据' in chapter_two['previous_prose_tail']
    assert chapter_two['volume_outline']['title'] == '第一卷'
    assert book.cards()['chapter_2']['body']['title'] == second['title']
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
