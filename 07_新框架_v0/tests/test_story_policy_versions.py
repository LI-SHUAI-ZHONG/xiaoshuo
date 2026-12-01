import json

from nw.materials.phase_routes import POLICY
from nw.novel_store import show_job

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies


def test_reopened_jobs_keep_the_original_input_snapshots_and_current_policy(tmp_path):
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.create()
    direction = book.confirm_card()
    finished_design = book.choose_direction()
    write_job = finished_design['job']['id']

    def frozen():
        with book.open() as store:
            rows = store.connection.execute('SELECT id,payload_json,package_json,sha256 FROM input_manifests ORDER BY id')
            return [tuple(row) for row in rows]

    original = frozen()
    book.reopen()
    resumed = book.progress()
    assert resumed['job']['id'] == write_job
    assert resumed['workflow_policy'] == POLICY
    assert frozen() == original
    assert any('project_card_reference' in row[2] for row in original)
    with book.open() as store:
        job = show_job(store, direction['job']['id'])
        request = json.loads(store.connection.execute(
            'SELECT request_json FROM novel_jobs WHERE id=?', (job.id,)).fetchone()[0])
    assert not any(step['step_key'].startswith('plan:') for step in job.outputs['steps'])
    assert request['mode'] == 'design'
