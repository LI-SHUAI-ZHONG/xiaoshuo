from nw.materials.phase_routes import POLICY
from nw.materials.step_organizer import load_rules
from nw.studio.runtime import PROJECT, identity, source_digest
from nw.task_models import content_sha256

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials


def test_runtime_identity_uses_the_same_material_rules_as_book_progress(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.start(chapter_count=1)
    runtime = identity(PROJECT, book.studio, source_digest(PROJECT))

    assert runtime['workflow_policy'] == book.progress()['workflow_policy'] == POLICY
    assert runtime['material_rules_sha256'] == content_sha256(load_rules())
    assert runtime['workspace'] == str(book.studio.workspace)


def test_review_receives_its_consistency_reference_without_leaking_it_into_planning(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    row = material_row('review', 'editor', '剧情完成度与人物合理性', '对照前文核实物品交接是否已经发生。')
    seed_materials(book.studio.workspace, row)
    book.start(chapter_count=1)

    review_prompt = book.model.calls[6][0]['content']
    assert row['meaning'] in review_prompt and '无需交回执' in review_prompt
    for call in book.model.calls[:6]:
        assert all(row['meaning'] not in message['content'] for message in call)
