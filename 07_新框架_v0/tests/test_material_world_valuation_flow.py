from copy import deepcopy

from six_step_fixture import STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_two_market_prices_keep_their_location_period_and_currency(tmp_path):
    cards = deepcopy(STORY_CARDS)
    cards['world_cards'] = [
        {'id': 'north', 'title': '北港盐市', 'rule': '封航期灯盐每袋4枚铜铢。'},
        {'id': 'west', 'title': '西港钱市', 'rule': '开航期灯盐每袋9枚青钱。'},
    ]
    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards) + chapter_replies()))
    book.start(chapter_count=1)

    book.reopen()
    planned = {row['id']: row for row in user_json(book.model.calls[4])['world_cards']}
    assert {(row['title'], row['rule']) for row in planned.values()} == {
        ('北港盐市', '封航期灯盐每袋4枚铜铢。'), ('西港钱市', '开航期灯盐每袋9枚青钱。'),
    }
    assert all(book.cards()[key]['body']['rule'] == row['rule'] for key, row in planned.items())
