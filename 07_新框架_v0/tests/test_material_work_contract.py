from nw.materials.phase_routes import REFERENCE_READING

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def test_project_card_and_upstream_content_are_present_in_actual_model_messages(tmp_path):
    constraint = '前文已定的水位与时间必须保留。'
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.start(chapter_count=1, constraints=constraint)
    for call in book.model.calls[1:5]:
        packet = user_json(call)
        assert REFERENCE_READING in call[0]['content']
        assert packet['project_card_reference']['card']['author_constraints'] == constraint
        assert packet['step_usage_rules']
        assert {'material_work', '_criteria', '_uses'}.isdisjoint(packet)
    assert constraint in work_items(user_json(book.model.calls[5]))['project_card_reference']
