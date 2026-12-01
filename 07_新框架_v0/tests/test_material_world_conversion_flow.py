from nw.story_delta import read_delta
from nw.story_state import current_head, revision_state, state_at

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, draft_operations, user_json, world_replies


def test_conversion_result_is_recorded_only_after_author_accepts_exact_prose_evidence(tmp_path):
    rule = '滤晶匣在封闭条件下使游离态灵雾转为可储存的凝聚态灵液。'
    limit = '必须先验封和核对匣上验标。'
    quote = '匣底留下了一滴可储存的凝聚态灵液'
    text = '[FAKE] 小任验过封印和匣标，' + quote + '。'
    extract = draft_operations({'quote': quote, 'entity_id': 'ferry', 'predicate': 'product', 'new_value': '凝聚态灵液'})
    model = RecordingModel(world_replies({'rule': rule, 'limits': limit}, text=text, extract=extract))
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1)

    assert user_json(model.calls[3])['world_cards'][0]['limits'] == limit
    with book.open() as store:
        assert revision_state(store, current_head(store, 'main'))['slots'] == {}

    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
    book.reopen()
    with book.open() as store:
        head = current_head(store, 'main')
        slot, = revision_state(store, head)['slots'].values()
        delta = read_delta(store, slot['delta_id'])
        proof, = delta.operations[0]['evidence']
        saved = store.get('draft', slot['draft_id'])
        assert saved.text[proof['start']:proof['end']] == quote
        assert proof['draft_id'] == saved.id
        facts = state_at(store, 'main', head.revision, 1, 'WORLD').facts
    assert [(f.entity_id, f.predicate, f.value) for f in facts] == [('ferry', 'product', '凝聚态灵液')]
