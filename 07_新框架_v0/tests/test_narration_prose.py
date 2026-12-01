from dataclasses import asdict
import json

from nw.cards import decide_card
from nw.context.story import StoryScope, build_story_context
from nw.store import Store
from nw.story_state import adopt_story, current_head, revision_state
from story_fixture import baseline, seed_book
from test_selection import add_card

from six_step_fixture import DRAFT, FINAL_GATE, REVIEW, DesktopBook, RecordingModel, book_replies, user_json


def test_switching_pov_switches_interiority_but_preserves_visible_speech(tmp_path):
    with Store(tmp_path, create=True, test_mode=True) as store:
        scenes = seed_book(store, 2)
        approved = []
        for ident in ('lin', 'mo'):
            character = {'name': ident, 'role': '同事', 'visibility': 'public',
                         'want': f'私下目的-{ident}', 'wound': f'私人旧事-{ident}', 'voice': f'口头习惯-{ident}'}
            scene = {'title': '核对公函', 'goal': '确认交接', 'pov': ident, 'characters': ['lin', 'mo'],
                     'character_goals': {key: f'本场隐情-{key}' for key in ('lin', 'mo')}}
            for key, kind, body in ((ident, 'character', character), ('scene-' + ident, 'scene', scene)):
                ref = add_card(store, key, kind, body)
                approval = decide_card(store, ref, 'approved', '测试')
                approved.append({**asdict(ref), 'decision_id': approval.id})
        facts = [{'entity_id': 'letter', 'predicate': 'sender', 'holder': key, 'claim': 'belief',
                  'value': f'我的猜测-{key}', 'story_order': 0, 'disclosure_order': [0, 0, 0]}
                 for key in ('lin', 'mo')]
        adopt_story(store, baseline(card_refs=approved, facts=facts), {})
        for index, (pov, other) in enumerate((('lin', 'mo'), ('mo', 'lin'))):
            scope = StoryScope('main', 0, index + 1, {'card_id': 'scene-' + pov, 'version': 1})
            work = build_story_context(store, scenes[index].id, scope, 20000)
            visible = json.dumps(work.package, ensure_ascii=False)
            assert f'口头习惯-{other}' in visible
            for category in ('我的猜测', '私人旧事', '私下目的', '本场隐情'):
                assert f'{category}-{pov}' in visible and f'{category}-{other}' not in visible
            assert '前史可以只改变' in work.prompt


def test_reviewer_note_reaches_reviser_and_keeps_the_first_version(tmp_path):
    final = '[FAKE] 老乔把账簿朝小任推过去。她这才看清印泥还没干。'
    notes = '删掉旁人未公开的内心判断。保留本视角能看到的印泥。'
    replies = book_replies() + [DRAFT, {**REVIEW, 'recommendation': 'revise', 'notes': notes},
                                final, REVIEW, {'operations': []}, {'findings': []}]
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=1)

    revising = user_json(book.model.calls[7])
    assert revising['draft']['text'] == DRAFT
    assert notes in revising['review']['notes']
    assert user_json(book.model.calls[8])['draft']['text'] == final

    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
    book.reopen()
    with book.open() as store:
        old, new = store.list('draft')
        assert (old.version, old.text, new.version, new.text) == (1, DRAFT, 2, final)
        accepted, = revision_state(store, current_head(store, 'main'))['slots'].values()
        assert accepted['draft_id'] == new.id
