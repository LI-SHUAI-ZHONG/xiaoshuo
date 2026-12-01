from nw.story_state import current_head, state_at

from six_step_fixture import FINAL_GATE, CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_chapter_promise_travels_to_continuation_without_becoming_a_fact(tmp_path):
    promise = {'id': 'receipt-promise', 'title': '缺角的收据',
               'setup': '小任发现收据少了一角。', 'payoff': '后来揭示是谁撕的。', 'due': '第2章'}
    first = {**CHAPTER, 'reader_promise': promise['payoff'], 'new_promises': [promise]}
    second = {**CHAPTER, 'title': '找收据', 'text': '小任去办公室找缺角的收据。'}
    model = RecordingModel(book_replies(chapter=first) + chapter_replies() + [second] + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=2)

    assert book.cards()['chapter_1']['body']['reader_promise'] == first['reader_promise']
    book.decide(FINAL_GATE, 'accept')
    payload = user_json(model.calls[9])
    assert payload['chapter_index'] == 2
    waiting, = payload['active_promises']
    assert {key: waiting[key] for key in promise} == promise
    assert not payload['accepted_facts']
    with book.open() as store:
        assert not state_at(store, 'main', current_head(store, 'main').revision, 1, 'WORLD').facts
