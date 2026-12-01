from nw.production_methods.sources import MethodReader, step_method_references

from six_step_fixture import DesktopBook, RecordingModel, seed_corpus_references


def test_prose_reference_is_stage_and_genre_scoped_and_keeps_original_evidence(tmp_path, monkeypatch):
    book = DesktopBook(tmp_path, RecordingModel([]))
    seed_corpus_references(book.library, monkeypatch)
    workspace = book.studio.workspace
    prose = step_method_references(workspace, 'draft_chapter', ['GENRE_XUANHUAN'])
    assert len(prose) == 2
    assert not step_method_references(workspace, 'draft_chapter', ['GENRE_DUSHI'])
    assert not step_method_references(workspace, 'action_design', ['GENRE_XUANHUAN'])

    reader = MethodReader(workspace)
    for method in prose:
        row = reader.get_method(method['method_id'], method['version'])
        quote = row['body']['evidence'][0]['quote']
        assert quote in method['excerpt']
        reader.verify(reader.snapshot(row))
