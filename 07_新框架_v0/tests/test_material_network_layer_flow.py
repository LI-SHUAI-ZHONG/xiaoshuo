from nw.story_state import current_head, state_at

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations, work_items, user_json


def test_relationship_change_is_bound_to_an_accepted_chapter(tmp_path):
    quote = '她这一次愿意把钥匙交给老乔'
    new = '愿意托付钥匙'
    extraction = draft_operations({'entity_id': 'qiao', 'predicate': 'trust', 'holder': 'ren',
                                   'new_value': new, 'quote': quote})
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies(
        text=f'[FAKE] 她看了对方一眼，{quote}。', extract=extraction,
    )))
    book.start(chapter_count=1)
    assert quote in user_json(book.model.calls[6])['draft']['text']
    assert 'card:ren' in work_items(user_json(book.model.calls[5]))
    with book.open() as store:
        assert not state_at(store, 'main', current_head(store, 'main').revision, 1, 'ren').facts

    book.decide(FINAL_GATE, 'accept')
    book.reopen()
    with book.open() as store:
        rev = current_head(store, 'main').revision
        trust, = state_at(store, 'main', rev, 1, 'ren').facts
        assert trust.value == new
        assert not state_at(store, 'main', rev, 1, 'qiao').facts
