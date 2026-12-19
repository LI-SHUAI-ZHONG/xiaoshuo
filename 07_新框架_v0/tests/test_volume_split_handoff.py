"""[FAKE] Isolated dispatch, revision and rolling tests. Never opens the library."""
from copy import deepcopy
from pathlib import Path

import pytest

from nw import substep_pipeline as steps
from nw import workflow_v2 as workflow
from nw.chapter_planning import CHAPTER_ALLOCATION, CHAPTER_OUTLINE_FIELDS, CHAPTER_OUTLINE_WRITING
from nw.config import Config
from nw.llm.base import GenResult
from nw.novel_calls import JobCalls
from nw.novel_store import JobRequest, Journal, start_job
from nw.plot_review import select_book_basis
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget, canonical, content_sha256
from nw.volume_editing import apply_author_volume_revision, apply_volume_edits
from story_fixture import baseline


def book_body() -> dict:
    return {
        'title': '[FAKE] 渡船', 'text': '另一卷的全部剧情不在本次范围。',
        'core_cast': [{'id': 'ferry', 'name': '老船工', 'name_pending': True}],
        'story_segments': [
            {'title': '修船', 'story': '师徒翻修旧船，直到发现破洞才明白搁浅的原因。',
             'event_ids': ['M-1'], 'volume_indices': [1, 2]},
            {'title': '解约', 'story': '到新港解约。', 'volume_indices': [2]},
        ],
        'volume_roadmap': [
            {'volume_index': 1, 'story': '老船工把船修好，试出是船底漏水。', 'volume_climax': '找到漏处'},
            {'volume_index': 2, 'story': '新港才能看见的来人。', 'volume_climax': '已解约'},
        ],
        'golden_finger_tree': 'core_mechanism：隔板听水；hard_limits_and_risks：暴雨中听不清；late_unlock：日后能隔岸听声',
    }


def volume_story() -> dict:
    return {
        'title': '[FAKE] 修船', 'goal': '重开旧渡', 'ending_shift': '船修好了，师父要查搁浅的原因。',
        'volume_stages': [
            {'chapter_range': '1-8', 'protagonist_journey': '老船工决定独自试船。'},
            {'chapter_range': '9-10', 'protagonist_journey': '老船工把船拖上岸，师徒终于找到漏处。'},
        ],
        'chapter_splits': [
            {'chapter_index': 1, 'mission': '徒弟劝他等雨停，老人偏要今天去，终于发现船底漏水。'},
            {'chapter_index': 9, 'mission': '师父借了缆绳，两个徒弟答应帮他拖船。'},
        ],
    }


def test_one_book_assignment_with_pending_names_and_matching_world_evidence() -> None:
    book = book_body()
    payload = {'book_outline': book, 'volume_index': 1, 'previous_volume_summary': '旧船还在岸边。',
               'character_cards': [{'id': 'ferry', 'name': '梁安', 'role': '老船工'}]}
    original = deepcopy(payload)
    text = steps.compile_sub3a_briefing(payload)
    for value in (book['volume_roadmap'][0]['story'], book['story_segments'][0]['story'], '找到漏处',
                  '人物卡定名「梁安」，与大纲称呼指同一人', '旧船还在岸边。', '暴雨中听不清'):
        assert text.count(value) == 1
    for value in (book['text'], book['volume_roadmap'][1]['story'], book['story_segments'][1]['story']):
        assert value not in text
    assert payload == original


def test_batch_only_receives_current_splits_including_old_fields_and_world_sources() -> None:
    story = volume_story()
    story['chapter_splits'].append({
        'chapter_index': 10, 'entering_state': '旧船刚搁上岸', 'key_turn': '徒弟在船底找到了旧钉子',
        'ending_change': '师父看见缺口', 'handoff_to_next': '师徒决定追查是谁拔的钉',
        'world_refs': [{'world_card': 'dock', 'field': 'resources'}],
    })
    payload = {'book_outline': select_book_basis(book_body()), 'start_chapter': 9, 'end_chapter': 10,
               'world_cards': [{'id': 'dock', 'title': '船坞', 'rule': '过午才开', 'resources': '有三根旧缆绳'}]}
    original = deepcopy(story)
    for text in (steps.compile_sub3b_briefing(payload, story), steps.compile_sub3c_rolling_briefing({**payload, **story})):
        for value in ('旧船刚搁上岸', '答应帮他拖船', '找到了旧钉子', '师父看见缺口', '追查是谁拔的钉',
                      '有三根旧缆绳', '隔板听水', '暴雨中听不清'):
            assert text.count(value) == 1
        assert '徒弟劝他等雨停' not in text and '日后能隔岸听声' not in text
    assert story == original


@pytest.mark.parametrize('author', [False, True])
def test_edits_refresh_display_and_only_retain_allocations_before_the_change(author: bool) -> None:
    story = steps.normalize_volume_outline(volume_story())
    story['text'] = steps.volume_stage_display_text(story['volume_stages'])
    revision = {'volume_index': 1, 'base_sha256': content_sha256(story), 'reason': '上岸时间有误',
                'edits': [{'stage': 2, 'original': '把船拖上岸', 'replacement': '等到退潮'}]}
    edited = apply_author_volume_revision(story, revision, 1) if author else apply_volume_edits(story, revision)
    assert edited['chapter_splits'] == story['chapter_splits'][:1]
    assert '退潮' in edited['text'] and '把船拖上岸' in story['text']
    brief = steps.compile_sub3c_rolling_briefing({**edited, 'start_chapter': 9, 'end_chapter': 10})
    assert '退潮' in brief and '把船拖上岸' not in brief and '帮他拖船' not in brief


def test_new_assignment_requires_a_volume_story_and_an_opening_allocation() -> None:
    story = volume_story()
    steps.validate_sub3a_volume_story(story, require_allocations=True)
    for field in ('chapter_splits', 'volume_stages', 'ending_shift'):
        with pytest.raises(ValueError, match=field):
            steps.validate_sub3a_volume_story({k: v for k, v in story.items() if k != field}, require_allocations=True)
    for bad in ([story['chapter_splits'][0]] * 2, [{'chapter_index': 11, 'mission': '另一卷'}],
                [{'chapter_index': 1, 'title': '只有标题'}]):
        with pytest.raises(ValueError):
            steps.validate_sub3a_volume_story({**story, 'chapter_splits': bad})
    steps.validate_sub3a_volume_story({'text': '旧版卷纲原文。'})


def test_chapter_assignments_avoid_duplicate_stories_and_keep_conditions_for_the_batch() -> None:
    story = volume_story()
    stage = story['volume_stages'][1]
    stage['event_conditions'] = '退潮前不能靠岸。'
    assigned = {'start_chapter': 9, 'end_chapter': 9}
    for text in (steps.compile_sub3b_briefing(assigned, story),
                 steps.compile_sub3c_rolling_briefing({**assigned, **story})):
        assert '师父借了缆绳' in text and '退潮前不能靠岸' in text
        assert '师徒终于找到漏处' not in text
    gap = {'start_chapter': 10, 'end_chapter': 10}
    text = steps.compile_sub3c_rolling_briefing({**gap, **story})
    assert '师徒终于找到漏处' in text and '师父借了缆绳' not in text
    with pytest.raises(ValueError, match='超出本批章纲范围'):
        steps.validate_sub3c_rolling_chapters({'detailed_chapters': [detail(10)],
                                              'chapter_splits': story['chapter_splits']})


def test_volume_assigns_plot_and_chapter_authors_develop_it() -> None:
    assert CHAPTER_ALLOCATION in steps.SUB3A_VOLUME_STORY_PROMPT
    assert CHAPTER_OUTLINE_WRITING not in steps.SUB3A_VOLUME_STORY_PROMPT
    assert CHAPTER_ALLOCATION in workflow.VOLUME_OUTLINE_PROMPT
    for prompt in (workflow.VOLUME_OUTLINE_PROMPT, steps.SUB3B_VOLUME_PACING_PROMPT,
                   steps.SUB3C_ROLLING_CHAPTERS_PROMPT):
        assert prompt.count(CHAPTER_OUTLINE_WRITING) == 1
        assert CHAPTER_OUTLINE_FIELDS in prompt
        assert '卷纲分给本章的剧情' in prompt and '前因后果' in prompt
        assert '受影响的人' in prompt and '后续打算' in prompt
        assert '每到一处' not in prompt and '谁跟谁吃什么' not in prompt
        assert '时间、地点和在场人物领起' not in prompt


def test_chapter_story_reaches_director_and_scene_planner_separately_from_allocation() -> None:
    volume = volume_story()
    text = ('渡船搁浅，徒弟借货船代渡，保住了赶集的生意。'
            '船主见回程也能载货，答应下月合开一条新渡线。')
    chapter = dict(detail(1), event_progression=text, chapter_gain_or_shift='船主答应合开渡线。')
    merged = steps.merge_volume_outline_substeps(volume, {'detailed_chapters': [chapter]})
    row = merged['detailed_chapters'][0]
    assert row['event_progression'] == text and row['locations'] == chapter['locations']
    for compile_step in (steps.compile_sub4a_briefing, steps.compile_sub4b_briefing):
        message = compile_step({'chapter_index': 1, 'current_detailed_chapter': row,
                                'volume_outline': merged})
        assert text in message
        assert volume['chapter_splits'][0]['mission'] not in message


class RecordingPlan:
    name = 'offline-plan'

    def __init__(self, replies: list[dict]) -> None:
        self.calls: list[list[dict]] = []
        self.replies = replies

    def generate(self, messages: list[dict], **kwargs: object) -> GenResult:
        self.calls.append(messages)
        return GenResult(canonical(self.replies.pop(0)), 'complete', {}, 'response', {'test': True})


def detail(n: int) -> dict:
    return {'chapter_index': n, 'title': f'[FAKE] 试船{n}', 'story_time_and_span': '清早', 'locations': ['渡口'],
            'event_progression': f'清早，渡口，老船工独自试了第{n}条船。', 'chapter_gain_or_shift': '找到了漏处。'}


def test_batch_looks_up_a_world_field_without_losing_plain_text_ability_terms(tmp_path: Path) -> None:
    model = RecordingPlan([{'kb_query': '借缆绳的押金', 'world_card': 'dock', 'field': 'cost'},
                           {'detailed_chapters': [detail(1)]}])
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('[FAKE] 渡船')
        store.add_brief('[FAKE] 试船。', '沿用渡口原设。')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest('design', design_scope='volume', budget=Budget(3, 100000, 15000)))
        cfg = Config(model.name, '', 'test', '', 3, {}, store.directory)
        cfg.natural_briefing = True
        calls = JobCalls(Journal(store, job.id), model, cfg, False)
        payload = {'volume_story_3a': volume_story(), 'start_chapter': 1, 'end_chapter': 1,
                   'book_outline': select_book_basis({'golden_finger': '能听水声', 'golden_finger_tree': '只能隔一层木板。'}),
                   'world_cards': [{'id': 'dock', 'title': '渡口', 'rule': '凭船契借绳。', 'cost': '押金五十文。'}]}
        workflow._run_json_step(
            calls, 'sixstep:volume_outline:1', steps.SUB3B_VOLUME_PACING_PROMPT, payload,
            steps.validate_sub3b_volume_pacing, 'sixstep-volume-outline-3b-v2', step_id='volume_outline',
            briefing_compiler=lambda p: steps.compile_sub3b_briefing(p, p['volume_story_3a']), max_kb_lookups=1,
            include_corpus_refs=False,
        )
        assert len(model.calls) == 2
        first = model.calls[0][-1]['content']
        assert '能听水声' in first and '只能隔一层木板' in first and '押金五十文' not in first
        assert '押金五十文' in model.calls[1][-1]['content'] and model.calls[1][1]['content'] == first


@pytest.mark.parametrize('natural', [False, True])
def test_sent_messages_and_saved_volume_use_the_same_draft(tmp_path: Path, natural: bool, monkeypatch) -> None:
    story = volume_story()
    story['text'] = '另一个版本的过时卷纲。'
    story['chapter_splits'][1:1] = [
        {'chapter_index': i, 'mission': f'[FAKE] 已核定的试船经历{i}'} for i in range(2, 9)
    ]
    first = {'detailed_chapters': [detail(n) for n in range(1, 9)],
             'chapter_splits': [{'chapter_index': 1, 'mission': '擅自改掉原分配'},
                                {'chapter_index': 2, 'mission': '试船前去借缆绳。'}]}
    rolling = {'detailed_chapters': [detail(9), detail(10)],
               'chapter_splits': [{'chapter_index': 10, 'mission': '他们在旧钉下找到了洞。'}]}
    continuation = {'chapter_splits': rolling.pop('chapter_splits')}
    model = RecordingPlan([story, {'edits': []}, first, continuation, rolling])
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('[FAKE] 渡船')
        store.add_brief('[FAKE] 修好旧船。', '接师徒的故事。')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest('design', design_scope='volume', budget=Budget(6, 100000, 12000)))
        cfg = Config(model.name, '', 'test', '', 3, {}, store.directory)
        cfg.natural_briefing, cfg.substeps_mode = natural, 'on'
        calls = JobCalls(Journal(store, job.id), model, cfg, False)
        book = book_body()
        saved = workflow.run_volume_outline(calls, {'body': book})
        assert len(model.calls) == 3
        a, edit, b = [messages[-1]['content'] for messages in model.calls]
        assert book['volume_roadmap'][0]['story'] in a and book['story_segments'][0]['story'] in edit
        assert book['volume_roadmap'][1]['story'] not in edit
        assert '徒弟劝他等雨停' in b and '师父借了缆绳' not in b and '过时卷纲' not in b
        assert '暴雨中听不清' in b and '日后能隔岸听声' not in b
        assert '时间、地点和在场人物' in model.calls[2][0]['content']
        assert CHAPTER_ALLOCATION in model.calls[0][0]['content']
        assert CHAPTER_OUTLINE_WRITING in model.calls[2][0]['content']
        body = saved['body']
        assert body['chapter_splits'] == story['chapter_splits']
        assert '已核定的试船经历2' in b and '试船前去借缆绳' not in b
        assert '把船拖上岸' in body['text'] and '过时卷纲' not in body['text']
        assert body['detailed_chapters'][0]['event_progression'] == detail(1)['event_progression']
        assert workflow.run_volume_outline(calls, {'body': book}) == saved

        class AfterRolling(Exception):
            pass

        commit = workflow._commit_cards_to_branch

        def stop_after_commit(*args, **kwargs):
            result = commit(*args, **kwargs)
            assert args[1] == 'volume_rolling_9_10'
            assert result[0][0]['body']['chapter_splits'] == [*body['chapter_splits'], *continuation['chapter_splits']]
            assert result[0][0]['body']['detailed_chapters'][-1]['chapter_index'] == 10
            raise AfterRolling

        monkeypatch.setattr(workflow, '_commit_cards_to_branch', stop_after_commit)
        with pytest.raises(AfterRolling):
            workflow.run_chapter_card(calls, chapter_index=7)
        assert CHAPTER_ALLOCATION in model.calls[3][0]['content']
        assert CHAPTER_OUTLINE_WRITING not in model.calls[3][0]['content']
        assert '师徒终于找到漏处' in model.calls[3][-1]['content']
        c = model.calls[4][-1]['content']
        assert CHAPTER_OUTLINE_WRITING in model.calls[4][0]['content']
        assert '他们在旧钉下找到了洞' in c and '师徒终于找到漏处' not in c
        assert c.count('师父借了缆绳') == 1 and '徒弟劝他等雨停' not in c
        assert not model.replies and store.list('draft') == []
