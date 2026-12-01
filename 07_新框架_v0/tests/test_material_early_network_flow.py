from copy import deepcopy

from six_step_fixture import STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_early_cast_relationship_is_available_to_the_chapter_planner(tmp_path):
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['asymmetric_relations'] = [
        {'target_id': 'qiao', 'attitude': '人可以信，账目的第三栏还得查。', 'trust': '有限'},
    ]
    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards) + chapter_replies()))
    book.start(chapter_count=1)

    current = book.cards()['ren']['body']['asymmetric_relations']
    assert user_json(book.model.calls[4])['character_cards'][0]['asymmetric_relations'] == current
    assert current[0]['target_id'] == 'qiao'
    assert current[0]['trust'] == '有限'
