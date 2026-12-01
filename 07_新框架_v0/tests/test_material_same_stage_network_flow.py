from nw.llm.base import GenResult

from six_step_fixture import (
    BOOK_OUTLINE, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies,
    material_row, seed_materials, user_json,
)


def test_retried_story_card_uses_original_reference_snapshot_after_library_changes(tmp_path):
    replies = book_replies(outline={**BOOK_OUTLINE, 'conflict': '码头关闭的世界规则'})
    replies.insert(2, GenResult('', 'error', {}, None, {'error': 'simulated timeout'}))
    book = DesktopBook(tmp_path, RecordingModel(replies + chapter_replies()))
    original = material_row('rule', 'world', '码头关闭的世界规则', '世界规则：码头关闭要先告知留守人员。')
    seed_materials(book.studio.workspace, original)
    book.create(chapter_count=1, world_ids=['31.1'])
    book.confirm_card()
    assert book.choose_direction()['status'] == 'BLOCKED'

    packet = user_json(book.model.calls[2])
    assert packet['step_materials'][0]['excerpt'] == original['meaning']
    changed = material_row('rule', 'world', original['key'], '新世界规则：码头可随时封闭。')
    seed_materials(book.studio.workspace, changed)
    book.app.run(book.ident, {}, retry=True)
    assert book.progress()['job']['step'] == 'batch:confirm'
    assert book.model.calls[2] == book.model.calls[3]
    assert book.cards()['qiao']['body']['name'] == STORY_CARDS['character_cards'][1]['name']
