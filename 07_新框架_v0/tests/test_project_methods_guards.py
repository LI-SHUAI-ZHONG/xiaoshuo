from copy import deepcopy

import pytest

from nw.production_methods.sources import MethodReader, step_method_references

from six_step_fixture import DesktopBook, RecordingModel, seed_corpus_references


def test_withdrawn_source_retires_future_references_but_keeps_history(tmp_path, monkeypatch):
    book = DesktopBook(tmp_path, RecordingModel([]))
    ident = seed_corpus_references(book.library, monkeypatch)
    workspace = book.studio.workspace
    existing = step_method_references(workspace, 'chapter_card', ['GENRE_XUANHUAN'])[0]
    reader = MethodReader(workspace)
    row = reader.get_method(existing['method_id'], existing['version'])
    pin = reader.snapshot(row)
    reader.verify(pin)

    book.library.review_book(ident, {'decision': 'reject', 'note': '撤回测试原文'})
    assert not step_method_references(workspace, 'chapter_card', ['GENRE_XUANHUAN'])
    historical = reader.get_method(row['id'], row['version'])
    assert historical['body_sha256'] == pin['body_sha256']
    assert historical['body']['evidence'] == pin['body']['evidence']
    with pytest.raises(ValueError, match='STALE_PROJECT_METHOD'):
        reader.verify(pin)


def test_modified_original_quote_cannot_pass_the_snapshot_check(tmp_path, monkeypatch):
    book = DesktopBook(tmp_path, RecordingModel([]))
    seed_corpus_references(book.library, monkeypatch)
    reader = MethodReader(book.studio.workspace)
    row = reader.current_methods()[0]
    pin = deepcopy(reader.snapshot(row))
    pin['body']['evidence'][0]['quote'] += '（已改写）'

    with pytest.raises(ValueError, match='STALE_PROJECT_METHOD'):
        reader.verify(pin)
