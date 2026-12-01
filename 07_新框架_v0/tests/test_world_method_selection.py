from nw.production_methods.sources import step_method_references

from six_step_fixture import DesktopBook, RecordingModel, seed_corpus_references


def test_world_methods_stay_with_story_cards_and_respect_reference_limit(tmp_path, monkeypatch):
    book = DesktopBook(tmp_path, RecordingModel([]))
    seed_corpus_references(book.library, monkeypatch)
    workspace = book.studio.workspace
    types = ['GENRE_XUANHUAN']
    full = step_method_references(workspace, 'story_cards', types)
    assert len(full) == 2
    assert step_method_references(workspace, 'story_cards', types, limit=1) == full[:1]
    assert not step_method_references(workspace, 'story_cards', ['GENRE_DUSHI'])
    for step in ('volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'):
        actual = step_method_references(workspace, step, types)
        assert {row['method_id'] for row in actual}.isdisjoint(row['method_id'] for row in full)
