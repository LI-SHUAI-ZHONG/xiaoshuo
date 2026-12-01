from nw.story_state import current_head, state_at

from six_step_fixture import FINAL_GATE, CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations, user_json


def test_resource_consumption_seen_in_prose_reaches_the_next_chapter(tmp_path):
    quote = '剩下的三盆净水都给船工用完了'
    extraction = draft_operations({'quote': quote, 'entity_id': 'water', 'predicate': 'remaining', 'new_value': 0})
    next_chapter = {**CHAPTER, 'title': '取水', 'text': '小任发现水用完了，决定去取水。'}
    replies = book_replies() + chapter_replies(text=f'[FAKE] {quote}。', extract=extraction)
    book = DesktopBook(tmp_path, RecordingModel(replies + [next_chapter] + chapter_replies()))
    book.start(chapter_count=2)

    with book.open() as store:
        head = current_head(store, 'main')
        assert not state_at(store, 'main', head.revision, 1, 'WORLD').facts
    book.decide(FINAL_GATE, 'accept')
    facts = user_json(book.model.calls[9])['accepted_facts']
    assert [(f['entity_id'], f['predicate'], f['value']) for f in facts] == [('water', 'remaining', 0)]
