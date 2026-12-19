import json

from nw.production_methods.sources import step_method_references

from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, seed_corpus_references, user_json, work_items


def test_approved_narration_reference_reaches_reopened_books_next_writer(tmp_path, monkeypatch):
    replies = book_replies() + chapter_replies() + [{**CHAPTER, 'pov': 'qiao'}] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    seed_corpus_references(book.library, monkeypatch)
    book.start(chapter_count=2, genre_ids=['GENRE_XUANHUAN'])
    book.reopen()
    result = book.decide(FINAL_GATE, 'accept')

    assert result['job']['step'] == FINAL_GATE
    references = json.loads(work_items(user_json(book.model.calls[10]))['kb-references'])
    # Approved methods retain an ID. A separate passage analysis may travel
    # alongside the method. Neither one can stand in for the other.
    method, = [row for row in references if row.get('method_id')]
    assert any(row.get('craft_dimension') and row['excerpt'] for row in references)
    assert all(row['layer'] == 'corpus_library' for row in references)
    eligible = step_method_references(book.studio.workspace, 'draft_chapter', ['GENRE_XUANHUAN'])
    assert method in [{**row, 'layer': 'corpus_library'} for row in eligible]
    assert any(row['key'] == '受限视角微动作与视线落点写法' for row in eligible)
    assert '只看写法' in method['excerpt']
    assert '林渊没有抬头' in method['excerpt']
