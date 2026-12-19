"""Follow the current desktop's book, volume and chapter handoffs across branches."""
import pytest

from nw.cards import card_input_ref, read_card
from nw.novel_flow import JobRequest, resume_job, start_job
from nw.store import Store
from nw.story_models import CardRef
from nw.story_state import adopt_story, current_head, fork_story, revision_state
from nw.studio.production_design import design_route, next_design
from nw.task_models import Budget
from six_step_fixture import (
    BOOK_OUTLINE, CHAPTER, STORY_CARDS, VOLUME, DesktopBook, RecordingModel, book_replies,
    chapter_replies, design_scope_in_store, desktop_config, user_json,
)
from story_fixture import baseline


@pytest.fixture
def book(tmp_path):
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('[FAKE] 全书卷章层级')
        store.add_brief('[FAKE] 调查暗井记录', '保持已明示的线索。')
        adopt_story(store, baseline(), {})
        yield store


def test_immediate_parent_cards_reach_the_next_step_with_their_approved_contents(tmp_path):
    desktop = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    desktop.start(chapter_count=1)
    volume = user_json(desktop.model.calls[3])
    chapter = user_json(desktop.model.calls[4])
    assert volume['book_outline']['text'] == BOOK_OUTLINE['text']
    assert chapter['volume_outline']['text'] == VOLUME['text']
    assert [row['id'] for row in chapter['character_cards']] == ['ren', 'qiao']
    with desktop.open() as store:
        head = current_head(store)
        snapshot = revision_state(store, head)
        for ident in ('book_outline', 'volume_1', 'chapter_1'):
            row = next(x for x in snapshot['settings'] if x['card_id'] == ident)
            card = read_card(store, CardRef(ident, row['version']))
            assert card['status'] == 'approved' and card['version'] == 1
            assert len(card_input_ref(card).sha256) == 64


def test_current_route_limits_supported_user_planning_levels(book):
    assert next_design(book, 'main') == {'scope': 'book', 'label': '大纲'}
    with pytest.raises(ValueError, match='大纲.*卷纲.*章节卡'):
        design_route(book, 'main', 'scene')
    model = RecordingModel([BOOK_OUTLINE, STORY_CARDS, VOLUME, CHAPTER])
    job = start_job(book, JobRequest('design', design_scope='chapter', budget=Budget(8, 60000, 4096)))
    result = resume_job(book, job.id, model, desktop_config(book.directory))
    assert result.status == 'DONE', result.reason
    assert user_json(model.calls[-1])['volume_outline']['text'] == VOLUME['text']


def test_only_active_branch_has_access_to_its_newly_approved_volume(book):
    design_scope_in_store(book, 'book', book_replies()[1:])
    fork_story(book, current_head(book), 'alternate')
    result = design_scope_in_store(book, 'volume', [{**VOLUME, 'title': '续卷'}])
    assert result.outputs['volume_outline']['card_id'] == 'volume_2'
    assert design_route(book, 'main') == ('chapter', 'volume_2')
    assert design_route(book, 'alternate') == ('chapter', 'volume_1')


def test_single_volume_book_routes_as_an_approved_volume_without_an_extra_call(book):
    model = RecordingModel([{**BOOK_OUTLINE, 'single_volume': True}, STORY_CARDS, CHAPTER])
    job = start_job(book, JobRequest('design', design_scope='book', budget=Budget(6, 60000, 4096)))
    result = resume_job(book, job.id, model, desktop_config(book.directory))
    assert result.status == 'DONE', result.reason
    assert len(model.calls) == 3 and result.outputs['volume_outline']['body']['reused_from_book']
    assert design_route(book, 'main') == ('chapter', 'volume_1')
    assert user_json(model.calls[-1])['volume_outline']['text'] == BOOK_OUTLINE['text']


def test_model_reads_the_volume_version_active_on_its_own_branch(book):
    from nw.cards import decide_card, save_card
    from nw.story_state import apply_settings

    design_scope_in_store(book, 'book', book_replies()[1:])
    original = current_head(book)
    fork = fork_story(book, original, 'alternate')
    second = save_card(book, {'card_id': 'volume_1', 'kind': 'volume', 'origin': 'author',
                              'body': {'title': '候选卷', 'text': '从票据缺页接出查章任务。'}}, 1)
    approval = decide_card(book, second, 'approved', '仅候选分支采用')
    apply_settings(book, fork, [approval.id], 'alternate-volume')
    model = RecordingModel([CHAPTER])
    job = start_job(book, JobRequest('design', branch_id='alternate', design_scope='chapter',
                                     budget=Budget(6, 60000, 4096)))
    result = resume_job(book, job.id, model, desktop_config(book.directory))
    assert result.status == 'DONE', result.reason
    assert user_json(model.calls[0])['volume_outline']['text'] == '从票据缺页接出查章任务。'
    assert current_head(book) == original
