import json

from nw.production_methods.sources import step_method_references

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, seed_corpus_references, user_json, work_items


def test_real_approved_decomposition_is_optional_reading_in_matching_model_calls(tmp_path, monkeypatch):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    seed_corpus_references(book.library, monkeypatch)
    result = book.start(chapter_count=1, genre_ids=['GENRE_XUANHUAN'])

    story_refs = user_json(book.model.calls[2])['corpus_method_references']
    chart_refs = user_json(book.model.calls[4])['corpus_method_references']
    prose_refs = json.loads(work_items(user_json(book.model.calls[5]))['kb-references'])
    assert len(story_refs) == 2 and len(chart_refs) == 1
    assert len(prose_refs) == 1
    assert prose_refs == step_method_references(book.studio.workspace, 'draft_chapter', ['GENRE_XUANHUAN'], limit=1)
    assert {ref['method_id'] for ref in story_refs}.isdisjoint(ref['method_id'] for ref in chart_refs)
    assert all('原作示例' in ref['excerpt'] for ref in prose_refs)
    assert [gate['step'] for gate in result['gates']] == [FINAL_GATE]
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'


def test_type_only_opening_can_proceed_with_no_approved_corpus_methods(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    result = book.start(chapter_count=1, design_mode='auto')

    assert result['job']['step'] == FINAL_GATE
    assert all('corpus_method_references' not in user_json(call) for call in book.model.calls[1:5])
    assert len(book.model.calls) == 9
