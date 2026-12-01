from copy import deepcopy

from six_step_fixture import FINAL_GATE, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def test_character_card_carries_the_actors_limits_relationships_and_voice(tmp_path):
    cards = deepcopy(STORY_CARDS)
    actor = cards['character_cards'][0]
    attitude = '愿意借工具，对他签过的收据仍有疑心。'
    actor.update(ability_limits='签字前不得开启水闸。', speech_and_habits='开口先问收条。',
                 asymmetric_relations=[{'target_id': 'qiao', 'attitude': attitude}])
    model = RecordingModel(book_replies(cards=cards) + chapter_replies())
    book = DesktopBook(tmp_path, model)

    page = book.start(chapter_count=1)
    assert [gate['step'] for gate in page['gates']] == [FINAL_GATE]
    cast = book.cards()['ren']['body']
    assert cast['asymmetric_relations'][0]['target_id'] == 'qiao'
    assert cast['asymmetric_relations'][0]['attitude'] == attitude
    assert cast['ability_limits'] == actor['ability_limits']
    received = work_items(user_json(model.calls[5]))['card:ren']
    assert all(text in received for text in (actor['ability_limits'], actor['speech_and_habits'], attitude))
