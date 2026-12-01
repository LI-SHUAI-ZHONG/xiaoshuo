import pytest

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_tampered_project_card_stops_before_any_model_call(tmp_path):
    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create()
    with book.open() as store:
        path = store.data_file('成品', 'project_card.json')
        original = path.read_text(encoding='utf-8')
    path.write_text(original.replace('都市', '武侠', 1), encoding='utf-8')

    with pytest.raises(ValueError, match='PROJECT_CARD_REQUIRED'):
        book.confirm_card()

    assert model.calls == []


def test_unchanged_parent_is_reused_after_desktop_reopen(tmp_path):
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.create()
    book.confirm_card()
    book.reopen()
    book.choose_direction()
    assert user_json(model.calls[3])['book_outline'] == user_json(model.calls[4])['book_outline']
    assert user_json(model.calls[2])['project_card_reference'] == user_json(model.calls[4])['project_card_reference']
