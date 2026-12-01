"""Chapter handoff from accepted prose through the normal planning entry."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from nw.acceptance import accept_batch
from nw.call_budget import create_budget
from nw.config import Config
from nw.planning import prepare_plan_task, propose_plan
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from nw.tasks import read_input_manifest
from story_fixture import baseline, draft_for, operation, proposal


def prepare_story(store: Store) -> tuple[str, list[str]]:
    from six_step_fixture import CHAPTER, book_replies, design_scope_in_store

    store.init_project('井下账册')
    store.add_brief('按证据安排后续调查')
    adopt_story(store, baseline(facts=[{'entity_id': 'purse', 'predicate': 'coins',
        'holder': 'WORLD', 'claim': 'fact', 'story_order': 0, 'disclosure_order': [0, 0, 0],
        'value': 10}]), {})
    cards = {'character_cards': [{'id': 'yan', 'name': '沈砚', 'role': '调查者', 'want': '追回账册'}]}
    chapter = {**CHAPTER, 'pov': 'yan', 'characters': ['yan'], 'scene_splits': ['查看井室。', '回到井口。']}
    result = design_scope_in_store(store, 'book', book_replies(cards=cards, chapter=chapter)[1:])
    return result.outputs['book_outline']['card_id'], [scene.id for scene in store.list('scene')]


def test_completed_chapter_facts_are_frozen_for_continuation(tmp_path: Path) -> None:
    from nw.chapter_state import chapter_state, continuation_chapter_state
    from nw.story_state import current_head, revision_state
    from six_step_fixture import CHAPTER, design_scope_in_store
    from test_cli import invoke

    with Store(tmp_path / 'story', create=True, test_mode=True) as store:
        _, (first, second) = prepare_story(store)
        before = current_head(store)
        draft = draft_for(store, first, '沈砚花掉六枚铜钱，换取井口的通行。')
        change = operation(draft, predicate='coins', entity='purse', old=10, new=4)
        plan = operation(draft, holder='yan', claim='plan', predicate='return',
                         entity='yan', new='打算明日返还铜钱')
        partial_head = accept_batch(store, [proposal(store, before, draft, [change, plan])], before, 'part')
        assert continuation_chapter_state(store, partial_head, revision_state(store, partial_head)) is None

        last = draft_for(store, second, '沈砚在井口停下脚步。')
        head = accept_batch(store, [proposal(store, partial_head, last, [])], partial_head, 'finish')
        handoff = chapter_state(store, head, 1)
        design_scope_in_store(store, 'chapter', [{**CHAPTER, 'pov': 'yan', 'characters': ['yan']}])
        frozen = store.connection.execute(
            "SELECT package_json FROM input_manifests WHERE json_extract(package_json,'$.chapter_index')=2"
        ).fetchone()
        facts = json.loads(frozen[0])['accepted_facts']
        [fact] = [row for row in facts if row['predicate'] == 'coins']
        assert (fact['entity_id'], fact['predicate'], fact['value']) == ('purse', 'coins', 4)
        [planned] = [row for row in facts if row['predicate'] == 'return']
        assert planned['holder'] == 'yan' and planned['claim'] == 'plan'
        assert handoff['scope_complete'] and not handoff['pending_scene_ids']
        assert [r['scene_id'] for r in handoff['drafts']] == [first, second]
        [paid_change] = handoff['changes']
        assert paid_change['evidence'] == change['evidence']
        assert (paid_change['story_order'], paid_change['disclosure_order']) == (1, [1, 1, 0])
        [intention] = handoff['character_changes']
        assert (intention['holder'], intention['claim'], intention['evidence']) == ('yan', 'plan', plan['evidence'])

    with Store(tmp_path / 'story') as store:
        assert chapter_state(store, head, 1) == handoff
        historical = chapter_state(store, partial_head, 1)
        assert not historical['scope_complete']
        assert historical['pending_scene_ids'] == [second]
    result = invoke(tmp_path, '--project', 'story', 'story', 'chapter-state', '--chapter', '1',
                    '--revision', str(head.revision))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == handoff


def test_first_accepted_fact_is_absent_before_writing_and_enters_the_next_chapter_card(tmp_path):
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations, user_json

    quote = '小任把钥匙挂到东门的钩子上'
    operation = {'quote': quote, 'entity_id': 'key', 'predicate': 'location', 'new_value': '东门的钩子'}
    first = chapter_replies(text=f'[FAKE] {quote}。', extract=draft_operations(operation))
    model = RecordingModel(book_replies() + first + [{**CHAPTER, 'title': '开东门'}] + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=2)
    assert not user_json(model.calls[4])['accepted_facts']
    assert 'accepted_facts' not in user_json(model.calls[1])

    book.decide(FINAL_GATE, 'accept')
    facts = user_json(model.calls[9])['accepted_facts']
    fact, = facts
    assert (fact['entity_id'], fact['predicate'], fact['value']) == ('key', 'location', '东门的钩子')


def test_accepted_removal_reaches_continuation_and_requires_same_prose_at_writing(tmp_path: Path) -> None:
    from nw.chapter_state import continuation_chapter_state
    from nw.materials.chapter_progress import chapter_changes, verify_current
    from nw.story_models import Fact
    from nw.story_state import current_head, revision_state, selected_operations, state_at

    with Store(tmp_path / 'story', create=True, test_mode=True) as store:
        _, (first, second) = prepare_story(store)
        before = current_head(store)
        draft = draft_for(store, first, '[FAKE] 守门人当众撤销了那笔十枚铜钱的寄存登记。')
        removal = {**operation(draft, entity='purse', predicate='coins', old=10, new=None), 'op': 'unset'}
        end = draft_for(store, second, '[FAKE] 河埂上没有旁人。')
        head = accept_batch(store, [proposal(store, before, draft, [removal]),
                                    proposal(store, before, end, [])], before, 'accept-removal')
        snapshot = revision_state(store, head)
        [change] = chapter_changes(continuation_chapter_state(store, head, snapshot)).values()
        assert change['text'] == '已移除的原状态为 10'
        assert change['removal_source']['draft_id'] == draft.id
        facts = state_at(store, head.branch_id, head.revision, 2, 'AUTHOR').facts
        checks = [{'chapter_progress_prior': change}]
        operations = selected_operations(store, snapshot)
        verify_current(checks, facts, snapshot['slots'], (2, 1, 0), operations=operations, story_order=2)
        with pytest.raises(ValueError, match='MATERIAL_PRECONDITION'):
            verify_current(checks, facts, {key: value for key, value in snapshot['slots'].items()
                                            if key != first}, (2, 1, 0), operations=operations, story_order=2)
        restored = Fact('purse', 'coins', 10, 'WORLD', 'fact', 2, (1, 2, 0), ())
        with pytest.raises(ValueError, match='MATERIAL_PRECONDITION'):
            verify_current(checks, [restored], snapshot['slots'], (2, 1, 0), operations=operations, story_order=2)
        later_removal = {**removal, 'story_order': 2, 'disclosure_order': [1, 2, 0]}
        with pytest.raises(ValueError, match='MATERIAL_PRECONDITION'):
            verify_current(checks, facts, snapshot['slots'], (2, 1, 0),
                           operations=[*operations, later_removal], story_order=2)


def test_same_statement_accepted_as_fact_replaces_the_old_suspicion(tmp_path: Path) -> None:
    from nw.chapter_state import continuation_chapter_state
    from nw.materials.chapter_progress import chapter_changes, verify_current
    from nw.story_state import current_head, revision_state, state_at

    with Store(tmp_path / 'story', create=True, test_mode=True) as store:
        _, (first, second) = prepare_story(store)
        before = current_head(store)
        hunch = draft_for(store, first, '[FAKE] 井下还有通路？沈砚没有证据。')
        confirm = draft_for(store, second, '[FAKE] 沈砚走到井底，确认井下还有通路。')
        suspicion = operation(hunch, holder='yan', claim='suspicion', entity='well', predicate='passage',
                              new='井下还有通路')
        known = operation(confirm, time=2, order=(1, 2, 0), holder='yan', claim='fact',
                          entity='well', predicate='passage', old='井下还有通路', new='井下还有通路')
        head = accept_batch(store, [proposal(store, before, hunch, [suspicion]),
                                    proposal(store, before, confirm, [known])], before, 'confirm-passage')
        snap = revision_state(store, head)
        old, current = chapter_changes(continuation_chapter_state(store, head, snap)).values()
        assert [old['claim'], current['claim']] == ['suspicion', 'fact']
        assert current['value_unchanged'] is True
        facts = state_at(store, head.branch_id, head.revision, 2, 'AUTHOR').facts
        verify_current([{'chapter_progress_prior': current}], facts, snap['slots'])
        with pytest.raises(ValueError, match='MATERIAL_PRECONDITION'):
            verify_current([{'chapter_progress_prior': old}], facts, snap['slots'])
