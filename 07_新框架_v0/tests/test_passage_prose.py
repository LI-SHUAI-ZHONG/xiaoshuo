from copy import deepcopy

import pytest

from nw.story_delta import read_delta, save_delta

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations


@pytest.mark.parametrize('defect', ['hash', 'draft', 'span'])
def test_state_fact_checks_current_draft_identity_and_exact_bounds(tmp_path, defect):
    quote = '她按下盖过两枚印的收条'
    text = f'[FAKE] 一刻钟后，{quote}。'
    extract = draft_operations({'quote': quote, 'entity_id': 'cargo', 'predicate': 'receipt', 'new_value': '双印'})
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies(text=text, extract=extract)))
    book.start(chapter_count=1)
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'

    with book.open() as store:
        draft, = store.list('draft')
        accepted = store.accepted(draft.scene_id)
        row = store.connection.execute('SELECT id FROM state_deltas WHERE draft_id=?', (accepted.draft_id,)).fetchone()
        delta = read_delta(store, row['id'])
        operations = deepcopy(delta.operations)
        proof = operations[0]['evidence'][0]
        assert draft.text[proof['start']:proof['end']] == quote
        if defect == 'hash':
            proof['text_sha256'] = '0' * 64
        elif defect == 'draft':
            proof['draft_id'] = 'different-draft'
        else:
            proof['end'] = len(text) + 1
        with pytest.raises(ValueError, match='[Ee]vidence|证据'):
            save_delta(store, 'invalid-evidence', draft.id, delta.manifest_id, operations)
