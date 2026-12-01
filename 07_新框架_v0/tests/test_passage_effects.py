import pytest

from nw.materials import passage_effects as effects
from nw.story_state import current_head, state_at

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations


@pytest.mark.parametrize('mode,quick', [('resume_scene',1),('enter_summary',2)])
def test_pace_switch_only_guards_an_estimate_in_its_summary_basis(mode,quick):
    a,b=1,2
    step={'scene':'river','kind':'pace_switch','beat':b,'from_beat':a,'mode':mode}
    for source in ('登记后堂内大约二十人。','执事核实堂内二十人。','他向前走了半步。'):
        guides=[{'scene':'river','narration':{'basis_quote':source}} for _ in (a,b)]
        records={'expression_design':{'products':{'guidance':guides,'effects_plan':[step]}}}
        checks=[{'id':str(i),'narration_order':i,'method_artifact':g,'binding':{'check':'按选择的快慢切换。'}}
                for i,g in enumerate(guides,1)]
        effects.attach(checks,records,'river')
        guarded=[c for c in checks if 'summary_estimates' in c]
        if '大约' in source:
            assert [c['narration_order'] for c in guarded]==[quick]
            assert guarded[0]['summary_estimates']==['大约二十人']
            assert '【概数1】' in effects.review_prompt(guarded)
            for text,good in [('约有20位学子',True),('20位学子',False),('大约二十人，另有三人候补',True)]:
                assert effects._kept_estimate('大约二十人',{'quote':text,'start':0},text)==good
        else:
            assert not guarded and '概数1' not in effects.review_prompt(checks)


def test_opening_fact_and_pending_turn_have_distinct_claims(tmp_path):
    opening = '灯塔的灯灭了'
    future = '她打算明晚换灯芯'
    extraction = draft_operations(
        {'quote': opening, 'entity_id': 'beacon', 'predicate': 'light', 'new_value': '灭'},
        {'quote': future, 'entity_id': 'beacon', 'predicate': 'repair', 'new_value': '换灯芯',
         'claim': 'plan', 'holder': 'ren'},
    )
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies(
        text=f'[FAKE] {opening}。{future}。', extract=extraction,
    )))
    book.start(chapter_count=1)
    book.decide(FINAL_GATE, 'accept')
    book.reopen()
    with book.open() as store:
        rev = current_head(store, 'main').revision
        world = state_at(store, 'main', rev, 1, 'WORLD').facts
        personal = state_at(store, 'main', rev, 1, 'ren').facts
    assert [(f.predicate, f.claim) for f in world] == [('light', 'fact')]
    assert [(f.predicate, f.claim) for f in personal] == [('repair', 'plan')]
