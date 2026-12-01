from copy import deepcopy

from six_step_fixture import STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def test_asymmetric_relationship_stays_in_its_owners_card_and_view(tmp_path):
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['asymmetric_relations'] = [{'target_id': 'qiao', 'attitude': '怀疑他藏过冷链货号。'}]
    cards['character_cards'][1]['asymmetric_relations'] = [{'target_id': 'ren', 'attitude': '暗中相信她能守住旧合约。'}]
    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards) + chapter_replies()))
    book.start(chapter_count=1)

    cast = {card['id']: card for card in user_json(book.model.calls[4])['character_cards']}
    assert cast['ren']['asymmetric_relations'][0]['target_id'] == 'qiao'
    assert cast['ren']['asymmetric_relations'][0]['attitude'] == '怀疑他藏过冷链货号。'
    assert cast['qiao']['asymmetric_relations'][0]['target_id'] == 'ren'
    assert cast['qiao']['asymmetric_relations'][0]['attitude'] == '暗中相信她能守住旧合约。'
    visible = work_items(user_json(book.model.calls[5]))
    assert '怀疑他藏过冷链货号' in visible['card:ren']
    assert '暗中相信' not in visible['card:qiao']
