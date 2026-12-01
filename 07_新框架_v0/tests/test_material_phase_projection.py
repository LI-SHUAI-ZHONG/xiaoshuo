from nw.story_state import current_head, revision_state

from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations, user_json, work_items


def test_accepted_state_reaches_next_plan_without_promoting_candidate_knowledge(tmp_path):
    quote = '告示上写着渡口开了'
    extraction = draft_operations({'entity_id': 'ferry', 'predicate': 'ongoing', 'new_value': '开了', 'quote': quote})
    chapter = {**CHAPTER, 'title': '恢复通行', 'text': '她再去通知船户渡口开了。'}
    replies = book_replies() + chapter_replies(text=f'[FAKE] 小任走近了些。{quote}。', extract=extraction)
    book = DesktopBook(tmp_path, RecordingModel(replies + [chapter] + chapter_replies()))
    book.start(chapter_count=2)

    with book.open() as store:
        assert not revision_state(store, current_head(store, 'main'))['slots']
    book.decide(FINAL_GATE, 'accept')
    assert user_json(book.model.calls[9])['accepted_facts'][0]['predicate'] == 'ongoing'
    items = work_items(user_json(book.model.calls[10]))
    assert '渡口开了' in items['scene:scene_ch2_1']
    assert all('远湾口令' not in item for item in items.values())
