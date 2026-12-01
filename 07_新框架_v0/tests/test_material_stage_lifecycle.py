from copy import deepcopy

import pytest

from nw.materials.phase_routes import ORDER
from nw.story_state import current_head, revision_state, state_at

from six_step_fixture import (
    CHAPTER, FINAL_GATE, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies,
    draft_operations, material_row, seed_materials, user_json, work_items,
)


def test_current_chapter_materializes_the_selected_known_character_ids(tmp_path):
    chapter = {**CHAPTER, 'pov': '老乔', 'characters': ['小任', 'qiao', '不存在']}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(chapter=chapter) + chapter_replies()))
    book.start(chapter_count=1)

    actual_people = {row['id'] for row in user_json(book.model.calls[4])['character_cards']}
    saved = book.cards()['chapter_1']['body']
    assert saved['pov'] == 'qiao'
    assert set(saved['characters']) == actual_people


def test_retired_template_does_not_create_a_requirement_in_active_step(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    row = material_row('template', 'usage_process', '开篇', '回传所有模板编号及不适用说明。')
    seed_materials(book.studio.workspace, row)
    book.start(chapter_count=1)

    outline_call = book.model.calls[1]
    assert not user_json(outline_call).get('step_materials')
    assert row['meaning'] not in outline_call[-1]['content']
    assert '_requirements' not in user_json(outline_call)


def test_writer_gets_the_constraint_on_the_actual_character_card(tmp_path):
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['ability_limits'] = '沈砚只准用木片查验，不能明火。'
    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards) + chapter_replies()))
    page = book.start(chapter_count=1)
    inputs = work_items(user_json(book.model.calls[5]))
    assert '不能明火' in inputs['card:ren']
    assert '不能明火' not in inputs['card:qiao']
    assert page['current_stage'] == ORDER[-1]


@pytest.mark.parametrize('decision', ['accept', 'reject'])
def test_state_changes_follow_the_confirmed_draft_instead_of_a_template(tmp_path, decision):
    quote = '她已经认出收条上的签名'
    extraction = draft_operations({'quote': quote, 'entity_id': 'receipt', 'predicate': 'knows_signature',
                                   'holder': 'ren', 'new_value': '确认是昨夜值守签过字'})
    text = '[FAKE] 小任比对了两份纸，' + quote + '。'
    replies = book_replies() + chapter_replies(text=text, extract=extraction)
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=1)
    before = book.cards()['ren']
    book.decide(FINAL_GATE, decision)

    with book.open() as store:
        head = current_head(store)
        slots = revision_state(store, head)['slots']
        view = state_at(store, 'main', head.revision, 1, 'ren')
    if decision == 'accept':
        assert len(slots) == 1
        assert [(fact.predicate, fact.value) for fact in view.facts] == [
            ('knows_signature', '确认是昨夜值守签过字'),
        ]
        assert book.cards()['ren']['version'] > before['version']
    else:
        assert not slots and not view.facts
        assert book.cards()['ren'] == before
