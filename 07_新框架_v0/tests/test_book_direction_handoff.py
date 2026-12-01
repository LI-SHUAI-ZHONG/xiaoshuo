import json

from nw.novel_store import show_job
from nw.task_models import content_sha256

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_selected_direction_reaches_book_outline_and_survives_reopen(tmp_path):
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.create()
    progress = book.confirm_card()
    direction_job = progress['job']['id']
    candidate = progress['gates'][0]['target']['candidates'][0]

    book.reopen()
    book.choose_direction()
    approved = user_json(model.calls[1])['approved_direction']
    assert approved['candidate'] == candidate
    assert approved['candidate_id'] == candidate['id']
    assert approved['sha256'] == content_sha256(candidate)
    assert user_json(model.calls[2])['book_outline']['text'] == book.cards()['book_outline']['body']['text']

    with book.open() as store:
        done = show_job(store, direction_job)
        assert done.status == 'DONE'
        snapshots = [
            json.loads(row[0]) for row in
            store.connection.execute('SELECT package_json FROM input_manifests')
        ]
    assert any(snapshot.get('approved_direction') == approved for snapshot in snapshots)
    assert len(model.calls) == 9
