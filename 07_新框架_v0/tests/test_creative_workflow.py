import json

from nw.materials.phase_routes import ORDER

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_desktop_builds_only_current_deliverables_and_finishes_in_book_directory(tmp_path):
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    initial = book.create(chapter_count=1)
    assert initial['run'] == {'status': 'PROJECT_CARD_SAVED', 'job_id': None}
    assert not model.calls
    book.confirm_card()
    page = book.choose_direction()

    assert page['current_stage'] == ORDER[-1]
    assert set(user_json(model.calls[5])) == {'items', 'token_estimate'}
    assert 'draft' in user_json(model.calls[6])
    assert not any('_criteria' in call[0]['content'] for call in model.calls)
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
    assert book.app.finish(book.ident)['status'] == 'DONE'
    with book.open() as store:
        card_path = store.data_file('成品', 'project_card.json')
        manuscript = card_path.with_name('全书.txt')
        assert '[FAKE]' in manuscript.read_text(encoding='utf-8')
        assert json.loads(card_path.read_text(encoding='utf-8'))['project_id'] == store.project().id
