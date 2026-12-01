import pytest

from nw.materials import narration_review
from nw.story_state import current_head, state_at

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations


def test_hearing_a_self_introduction_is_not_independent_proof_of_identity():
    heard = {'start':0, 'end':12, 'cast_subject':'keeper', 'cast_basis':'cast_entry',
             'time':'current', 'mode':'speech', 'holders':['keeper','yan']}
    proof = {'start':20, 'end':34, 'cast_subject':'keeper', 'cast_basis':'cast_reveal',
             'time':'current', 'mode':'perception', 'holders':['yan']}
    op = {'holder':'yan','entity_id':'keeper','claim':'fact','predicate':'identity_status:巡官','evidence':[heard]}
    for holder in ('yan', 'WORLD', 'READER'):
        with pytest.raises(ValueError, match='不能单独证实'):
            narration_review.check_state_audience([{**op, 'holder':holder}], [heard, proof])
    narration_review.check_state_audience([{**op,'claim':'utterance'}], [heard, proof])
    narration_review.check_state_audience([{**op,'evidence':[proof]}], [heard, proof])
    with pytest.raises(ValueError, match='不能单独证实'):
        narration_review.check_state_audience([{**op, 'entity_id':'messenger','evidence':[proof]}], [heard, proof])


@pytest.mark.parametrize('claim', ['utterance', 'plan'])
def test_reported_information_is_visible_to_its_holder_without_becoming_world_fact(tmp_path, claim):
    quote = '老乔说：“等收据拿到再查旧库。”'
    extraction = draft_operations({
        'quote': quote, 'entity_id': 'warehouse', 'predicate': 'access', 'new_value': '等待收据',
        'holder': 'ren', 'claim': claim,
    })
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies(
        text=f'[FAKE] 小任停下手。{quote}', extract=extraction,
    )))
    book.start(chapter_count=1)
    book.decide(FINAL_GATE, 'accept')
    with book.open() as store:
        rev = current_head(store, 'main').revision
        facts = state_at(store, 'main', rev, 1, 'ren').facts
        assert [(f.holder, f.claim, f.value) for f in facts] == [('ren', claim, '等待收据')]
        assert not state_at(store, 'main', rev, 1, 'qiao').facts
        assert not state_at(store, 'main', rev, 1, 'WORLD').facts
