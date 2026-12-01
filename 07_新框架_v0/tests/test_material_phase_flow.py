import json

from nw.cards import read_card
from nw.llm.base import GenResult
from nw.novel_store import show_job
from nw.story_models import CardRef

from six_step_fixture import (
    BOOK_OUTLINE, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials,
    user_json, work_items,
)


def test_planning_retry_starts_at_failed_step_without_repeating_confirmed_direction_or_outline(tmp_path):
    replies = book_replies()
    replies.insert(2, GenResult('', 'error', {}, None, {'error': 'simulated timeout'}))
    book = DesktopBook(tmp_path, RecordingModel(replies + chapter_replies()))
    book.create(chapter_count=1)
    confirmed = book.confirm_card()

    blocked = book.choose_direction()
    assert blocked['status'] == 'BLOCKED'
    assert blocked['job']['id'] == confirmed['job']['id']
    assert blocked['job']['step'] == 'sixstep:story_cards'
    previous = book.cards()['book_outline']

    book.reopen()
    book.app.run(book.ident, {}, retry=True)
    result = book.progress()

    assert result['job']['step'] == 'batch:confirm', result.get('reason')
    assert book.cards()['book_outline']['body'] == previous['body']
    assert len(book.model.calls) == 10
    assert book.model.calls[2] == book.model.calls[3]
    with book.open() as store:
        job = show_job(store, confirmed['job']['id'])
        assert read_card(store, CardRef(previous['card_id'], previous['version'])) == previous
    assert job.status == 'DONE'
    assert job.outputs['budget']['used_calls'] == 6


def test_planning_lookup_sends_one_addendum_in_the_actual_story_card_request(tmp_path):
    replies = book_replies()
    replies.insert(2, {'kb_query': '盐票制度'})
    book = DesktopBook(tmp_path, RecordingModel(replies + chapter_replies()))
    world = material_row('salt', 'world', '盐票制度', '盐票制度：卖盐前须由当班船户按印。')
    excluded = material_row('anchor', 'anchor', '盐票制度里的动作', '将印泥在布面上抹开。')
    seed_materials(book.studio.workspace, world, excluded)
    book.start(chapter_count=1)

    base, followup = book.model.calls[2:4]
    assert followup[:-2] == base
    assert json.loads(followup[-2]['content']) == {'kb_query': '盐票制度'}
    assert world['meaning'] in followup[-1]['content']
    assert excluded['meaning'] not in followup[-1]['content']
    assert book.cards()['ren']['body']['name'] == STORY_CARDS['character_cards'][0]['name']


def test_query_uses_actual_book_outline_and_precedes_story_card_delivery(tmp_path):
    outline = {**BOOK_OUTLINE, 'conflict': '盐票制度卡住了船料补给。'}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(outline=outline) + chapter_replies()))
    rule = material_row('rule', 'world', '盐票制度', '盐票制度：过渡码头只接受双方见证过的商票。')
    seed_materials(book.studio.workspace, rule)
    book.start(chapter_count=1)

    payload = user_json(book.model.calls[2])
    assert payload['book_outline']['conflict'] == outline['conflict']
    assert {record['id']: record['excerpt'] for record in payload['step_materials']} == {'rule': rule['meaning']}
    assert user_json(book.model.calls[3])['world_cards'][0]['text'] in work_items(user_json(book.model.calls[5]))['card:ferry']
