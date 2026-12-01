import pytest

from six_step_fixture import DIRECTION_GATE, DesktopBook, RecordingModel, book_replies, user_json


@pytest.mark.parametrize('mode', ['manual', 'auto'])
def test_direction_reads_plain_content_for_each_wizard_mode(tmp_path, mode):
    brief = '封条上保留上一任值夜员的字迹。'
    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create(design_mode=mode, idea=brief)

    page = book.confirm_card()

    assert page['job']['step'] == DIRECTION_GATE
    assert page['gates'][0]['actions'] == ['approve', 'reject']
    assert len(model.calls) == 1
    assert brief in model.calls[0][-1]['content']
    assert user_json(model.calls[0][:-1])['project_card_reference']['card']['author_idea'] == brief


def test_rejecting_direction_does_not_start_detailed_planning(tmp_path):
    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create()
    book.confirm_card()

    page = book.decide(DIRECTION_GATE, 'reject')

    assert len(model.calls) == 1
    assert not book.cards()
    assert not page['gates']


def test_unknown_direction_cannot_replace_the_selected_reply(tmp_path):
    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create()
    book.confirm_card()

    with pytest.raises(ValueError, match='方向'):
        book.decide(DIRECTION_GATE, 'approve', root='another-book-direction')

    assert len(model.calls) == 1
    assert not book.cards()
