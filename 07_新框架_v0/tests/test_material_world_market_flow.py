from nw.story_state import current_head, state_at

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, draft_operations, user_json, world_replies


def test_quote_and_settled_payment_have_distinct_evidence_and_values(tmp_path):
    quote = '商贩报价四枚潮币'
    paid = '小任实付三枚潮币'
    rule = '北港钱市挂牌比价为1枚灯币换4枚潮币。报盘不等同于成交。'
    limits = '当日闭市前须凭商票结算。'
    extraction = draft_operations(
        {'quote': quote, 'entity_id': 'cargo', 'predicate': 'quoted_price', 'new_value': 4},
        {'quote': paid, 'entity_id': 'cargo', 'predicate': 'paid_price', 'new_value': 3},
    )
    book = DesktopBook(tmp_path, RecordingModel(world_replies(
        {'rule': rule, 'limits': limits}, text=f'[FAKE] {quote}。验过商票后，{paid}。', extract=extraction,
    )))
    book.start(chapter_count=1)
    assert user_json(book.model.calls[4])['world_cards'][0]['limits'] == limits
    book.decide(FINAL_GATE, 'accept')
    with book.open() as store:
        head = current_head(store, 'main')
        facts = {f.predicate: f for f in state_at(store, 'main', head.revision, 1, 'WORLD').facts}
        draft, = store.list('draft')
    assert {k: f.value for k, f in facts.items()} == {'quoted_price': 4, 'paid_price': 3}
    for predicate, expected in [('quoted_price', quote), ('paid_price', paid)]:
        proof, = facts[predicate].evidence
        assert draft.text[proof['start']:proof['end']] == expected
