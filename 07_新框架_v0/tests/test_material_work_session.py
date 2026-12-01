from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials


def test_writer_looks_up_only_the_requested_reference_and_can_continue_without_a_receipt(tmp_path):
    lookup = '{"kb_query":"用动作落点写出松手","category":"action"}'
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + [lookup] + chapter_replies()))
    row = material_row('action', 'anchor', '用动作落点写出松手', '手指离开绳结前先表现短促的犹豫。')
    legacy = material_row('old', 'usage_process', '用动作落点写出松手', '交回每项 use_id 的评分回执。')
    seed_materials(book.studio.workspace, row, legacy)
    book.start(chapter_count=1)
    before, after = book.model.calls[5:7]
    assert before == after[:-2]
    assert row['meaning'] in after[-1]['content']
    assert legacy['meaning'] not in after[-1]['content']
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
