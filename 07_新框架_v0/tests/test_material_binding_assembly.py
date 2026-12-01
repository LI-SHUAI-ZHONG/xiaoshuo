from six_step_fixture import CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def test_writer_uses_saved_chapter_text_and_reviewer_checks_written_draft(tmp_path):
    chapter = {**CHAPTER, 'text': '见到两份日期冲突的收据，小任决定留下最后一份复印件。'}
    prose = '[FAKE] 小任把两份收据并排摆下，给日期较晚的一张拍了照。'
    book = DesktopBook(tmp_path, RecordingModel(book_replies(chapter=chapter) + chapter_replies(text=prose)))
    book.start(chapter_count=1)

    writer = user_json(book.model.calls[5])
    review = user_json(book.model.calls[6])
    assert chapter['text'] in work_items(writer)['scene:scene_ch1_1']
    assert review['context'] == writer
    assert review['draft']['text'] == prose
    assert 'material_review' not in review
