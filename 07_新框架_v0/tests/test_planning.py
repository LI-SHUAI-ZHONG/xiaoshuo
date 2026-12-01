
import json

import pytest

from nw.context.story import build_story_context, scene_scope
from nw.llm.base import GenResult
from nw.llm.fake import FakeProvider
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from story_fixture import baseline


class Planner(FakeProvider):
    def __init__(self, scope, *, chapter=1, open_rule=False):
        super().__init__()
        self.output = {'scope': scope, 'candidate_cards': []}
        for i, choice in enumerate(('追查封条', '结盟换证'), start=1):
            self.output['candidate_cards'].append({
                'kind': 'plot', 'body': {
                    'title': choice, 'reader_promise': '制度谜团', 'protagonist_want': '查明暗井真相',
                    'conflict': '守井人阻挠', 'resistance': '禁止接近井底', 'choice': choice,
                    'cost': f'放弃一份证据{i}', 'consequence': f'卷入调查{i}', 'ending_direction': '查明真相',
                },
                'members': [
                    {'key': 'yan', 'kind': 'character', 'body': {
                        'name': '沈砚', 'role': '主角', 'want': '查封条', 'visibility': 'public'}},
                    {'key': 'ch', 'kind': 'chapter', 'body': {'title': choice, 'goal': '入井', 'consequence': '受阻'}},
                    {'key': 'scene', 'kind': 'scene', 'body': {
                        'title': '暗井', 'goal': '调查证物', 'pov': 'yan', 'characters': ['yan'],
                        'conflict': '封条限制进出', 'choice': choice, 'planned_result': '发现旧封条',
                        'entering_state': '沈砚独自入井', 'allowed_disclosure': '可展示封条',
                        'character_goals': {'yan': '查封条'}}},
                ] if scope != 'book' else [],
                'chapters': [{'index': chapter, 'card': 'ch', 'scenes': [
                    {'index': 1, 'card': 'scene', 'story_order': 1}]}] if scope != 'book' else [],
                'open_world_rules': ['封条开启的代价未定'] if open_rule else [],
            })

    def generate(self, messages, **kwargs):
        self.calls.append(messages)
        return GenResult(json.dumps(self.output, ensure_ascii=False), 'complete', {}, 'test-plan', {'isolated_test': True})


@pytest.fixture
def book(tmp_path):
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('暗井')
        store.add_brief('制度谜团，主角调查暗井', '受限第三人称')
        adopt_story(store, baseline(), {})
        yield store


def test_brief_generates_distinct_proposals_without_scene_input(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel

    alternatives = ['追查封条，放弃一份旁证。', '和管井人结盟，先去追回旧账。']
    book = DesktopBook(tmp_path, RecordingModel(['\n---\n'.join(alternatives)]))
    book.create(idea='制度谜团，主角调查暗井。')
    paused = book.confirm_card()
    [gate] = paused['gates']
    assert [row['text'] for row in gate['target']['candidates']] == alternatives
    assert len({row['id'] for row in gate['target']['candidates']}) == 2
    assert '制度谜团，主角调查暗井。' in book.model.calls[0][-1]['content']
    with book.open() as store:
        assert not store.list('scene')
    book.reopen()
    assert book.progress()['gates'] == paused['gates']
    assert len(book.model.calls) == 1


def test_direction_candidates_do_not_mutate_canon(tmp_path):
    from nw.story_state import current_head
    from six_step_fixture import DIRECTION, DesktopBook, RecordingModel

    book = DesktopBook(tmp_path, RecordingModel([DIRECTION]))
    book.create()
    with book.open() as store:
        before = current_head(store)
    assert book.confirm_card()['status'] == 'WAITING'
    with book.open() as store:
        assert current_head(store) == before
        assert not store.list('chapter') and not store.list('scene')
    assert not book.cards()


def test_book_outline_passes_story_choice_cost_and_consequences_to_world_and_cast(tmp_path):
    from six_step_fixture import BOOK_OUTLINE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    choices = {'choice': '闯入库房', 'cost': '失去钥匙', 'consequence': '封锁开始'}
    outline = {**BOOK_OUTLINE, 'conflict': '守井人阻挠', **choices}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(outline=outline) + chapter_replies()))
    book.start(chapter_count=1)
    received = user_json(book.model.calls[2])['book_outline']
    assert all(received[key] == value for key, value in choices.items())


def test_direction_confirmation_requires_an_id_from_this_job(tmp_path):
    from six_step_fixture import DIRECTION_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.create()
    book.confirm_card()
    with pytest.raises(ValueError, match='本次生成'):
        book.decide(DIRECTION_GATE, 'approve', root='direction-from-another-book')
    assert book.progress()['status'] == 'WAITING' and len(book.model.calls) == 1
    assert not book.cards()
    assert book.choose_direction()['status'] == 'WAITING'


def test_resuming_after_persisting_book_design_reuses_its_chapter_scene_ids(book, monkeypatch):
    from nw.novel_flow import JobRequest, resume_job, start_job
    from nw.novel_store import Journal
    from nw.story_state import current_head
    from six_step_fixture import RecordingModel, book_replies, desktop_config

    model = RecordingModel(book_replies()[1:])
    request = JobRequest('design', design_scope='book', budget=Budget(8, 60000, 4096))
    ident = start_job(book, request).id
    cfg = desktop_config(book.directory)
    original_move = Journal.move

    def interrupt_final_status(journal, status, key, *args, **kwargs):
        if status == 'DONE':
            raise OSError('job status was not saved')
        return original_move(journal, status, key, *args, **kwargs)

    with monkeypatch.context() as interruption:
        interruption.setattr(Journal, 'move', interrupt_final_status)
        with pytest.raises(OSError, match='job status was not saved'):
            resume_job(book, ident, model, cfg)
    [scene] = book.list('scene')
    committed = current_head(book)

    finished = resume_job(book, ident, model, cfg)
    assert finished.status == 'DONE', finished.reason
    assert current_head(book) == committed
    assert finished.outputs['chapters'][0]['scenes'][0]['scene_id'] == scene.id
    assert finished == resume_job(book, ident, model, cfg)
    assert len(model.calls) == 4 and len(book.list('chapter')) == 1 and book.list('scene') == [scene]
    assert build_story_context(book, scene.id, scene_scope(book, scene.id), 10000).card_refs


def test_a_required_world_rule_needs_readable_content_and_retains_the_approved_outline(tmp_path):
    from six_step_fixture import BOOK_OUTLINE, DesktopBook, RecordingModel, book_replies

    outline = {**BOOK_OUTLINE, 'world_and_cast_needs': '写清开启旧封条须付的代价。'}
    replies = book_replies(outline=outline, cards={'character_cards': [
        {'id': 'ren', 'name': '小任', 'text': '追查封条。'}], 'world_cards': [{'title': '封条代价'}]})
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.create()
    book.confirm_card()
    failed = book.choose_direction()
    assert failed['status'] == 'BLOCKED' and failed['job']['step'] == 'sixstep:story_cards'
    assert '可保存的设定卡' in failed['reason']
    assert book.cards()['book_outline']['body']['world_and_cast_needs'] == outline['world_and_cast_needs']
    with book.open() as store:
        assert not store.list('scene')


def test_candidate_chapter_does_not_replace_the_main_branch_design(book):
    from nw.story_state import current_head, fork_story, revision_state
    from six_step_fixture import CHAPTER, book_replies, design_scope_in_store

    design_scope_in_store(book, 'book', book_replies()[1:])
    original = current_head(book)
    fork_story(book, original, 'alternate')
    result = design_scope_in_store(book, 'chapter', [{**CHAPTER, 'title': '候选续章'}], branch='alternate')
    [scene] = result.outputs['chapters'][0]['scenes']
    assert current_head(book) == original
    main_ids = {row['card_id'] for row in revision_state(book, original)['settings']}
    candidate = revision_state(book, current_head(book, 'alternate'))
    assert scene['scene_ref']['card_id'] not in main_ids
    assert scene['scene_ref']['card_id'] in {row['card_id'] for row in candidate['settings']}


def test_current_chapter_cards_and_scene_coordinates_commit_together(book):
    import sqlite3

    from nw.novel_flow import JobRequest, resume_job, start_job
    from nw.story_state import current_head, revision_state
    from six_step_fixture import CHAPTER, RecordingModel, book_replies, design_scope_in_store, desktop_config

    design_scope_in_store(book, 'book', book_replies()[1:])
    before = current_head(book)
    existing = book.list('scene')
    ident = start_job(book, JobRequest('design', design_scope='chapter', budget=Budget(6, 60000, 4096))).id
    model = RecordingModel([CHAPTER])
    cfg = desktop_config(book.directory)
    book.connection.execute("""CREATE TRIGGER reject_scene BEFORE INSERT ON scenes
                                BEGIN SELECT RAISE(ABORT, 'scene write failed'); END""")
    with pytest.raises(sqlite3.IntegrityError, match='scene write failed'):
        resume_job(book, ident, model, cfg)
    assert current_head(book) == before and book.list('scene') == existing
    assert not book.connection.execute("SELECT 1 FROM cards WHERE card_id='chapter_2'").fetchone()
    book.connection.execute('DROP TRIGGER reject_scene')
    assert resume_job(book, ident, model, cfg).status == 'DONE'
    assert len(model.calls) == 1 and len(book.list('scene')) == 2


def test_story_cards_retry_keeps_frozen_messages_and_does_not_resave_outline(tmp_path):
    from nw.call_budget import read_budget
    from nw.story_state import current_head
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies

    good = book_replies()
    book = DesktopBook(tmp_path, RecordingModel(good[:2] + [{'character_cards': []}] + good[2:] + chapter_replies()))
    book.create(chapter_count=1)
    book.confirm_card()
    failed = book.choose_direction()
    assert failed['status'] == 'BLOCKED' and failed['job']['step'] == 'sixstep:story_cards'
    design = failed['job']['id']
    original = book.cards()['book_outline']
    book.reopen()
    book.app.run(book.ident, {}, retry=True)
    assert book.progress()['status'] == 'WAITING'
    assert book.cards()['book_outline'] == original
    assert book.model.calls[2] == book.model.calls[3]
    with book.open() as store:
        assert read_budget(store, design).used_calls == 6
        assert current_head(store).revision == 4


def test_story_and_chapter_design_preserve_foundation_rules_in_current_packets(tmp_path):
    from six_step_fixture import BOOK_OUTLINE, CHAPTER, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    unresolved = '卷初尚未查到是谁给停航告示盖过章。'
    outline = {**BOOK_OUTLINE, 'world_and_cast_needs': unresolved}
    card = {'id': 'notice', 'name': '告示', 'title': '告示经手', 'text': unresolved}
    cards = {**STORY_CARDS, 'world_cards': [card]}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(outline=outline, cards=cards,
                                               chapter={**CHAPTER, 'knowledge_boundary': unresolved}) + chapter_replies()))
    book.start(chapter_count=1)
    assert user_json(book.model.calls[4])['world_cards'][0]['text'] == unresolved
    assert book.cards()['scene_ch1_1']['body']['allowed_disclosure'] == unresolved


def test_continuation_preserves_the_accepted_first_chapter(tmp_path):
    from nw.story_state import current_head, revision_state
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies() + [CHAPTER] + chapter_replies()))
    first_pending = book.start(chapter_count=2)
    first = first_pending['gates'][0]['target']['scenes'][0]['draft']
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'WAITING'
    with book.open() as store:
        included = revision_state(store, current_head(store))
        assert included['slots'][first['scene_id']]['draft_id'] == first['id']
        assert len(store.list('accepted')) == 1
    assert user_json(book.model.calls[9])['chapter_index'] == 2
    assert book.cards()['chapter_1']['body']['text'] == CHAPTER['text']
