from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_normal_outputs_skip_old_receipts_and_unused_reference_gates(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    page = book.start(chapter_count=1)

    for call in book.model.calls[1:5]:
        packet = user_json(call)
        assert {'_criteria', '_excluded', 'material_work', '_requirements'}.isdisjoint(packet)
    assert 'material_review' not in user_json(book.model.calls[6])
    assert page['gates'][0]['step'] == FINAL_GATE
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
