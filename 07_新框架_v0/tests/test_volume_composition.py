"""Use the real planning dispatch and isolated stores to check subplot materialization."""
from copy import deepcopy

import pytest

from nw import workflow_v2 as workflow
from nw.config import Config
from nw.novel_calls import JobCalls
from nw.novel_store import JobRequest, Journal, start_job
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from nw.volume_composition import complete_arc, scheduled_arcs
from story_fixture import baseline
from test_volume_split_handoff import RecordingPlan, book_body, detail, volume_story


def inputs():
    book = book_body()
    book['sub_arcs'] = [
        dict(id='S1', title='失踪的缆绳', volume_indices=[1], trigger_and_person='船厂收回缆绳'),
        dict(id='S3', title='下卷的新船主', volume_indices=[2])]
    plan = volume_story()
    plan.pop('chapter_splits')
    plan['sub_arcs'] = [dict(id='S1'), dict(id='S2', title='货船代渡', trigger_and_person='渡口停运')]
    plan['volume_stages'][0]['protagonist_journey'] = '旧稿修船路径'
    a = dict(id='S1', passages=[
        dict(story='船厂按旧契扣下绳索。', phase='扣绳', pace='展开'),
        dict(story='码头归还蓝绳，船工结清押金。', phase='归还', pace='收束')],
        resolution='蓝绳回到船上', arc_status='收束')
    b = dict(id='S2', passages=[
        dict(story='徒弟以货船代渡，换回旧港的工钱。', phase='代渡', pace='略写')],
        resolution='徒弟交清工钱', arc_status='收束')
    schedule = [
        dict(passage_id='S1.1', chapters=[2]), dict(passage_id='S1.2', chapters=[9]),
        dict(passage_id='S2.1', chapters=[2])]
    arrange = dict(volume_stages=volume_story()['volume_stages'], arc_schedule=schedule,
                   chapter_splits=[dict(chapter_index=n, mission=f'全书第{n}章的原始分配',
                                        phase='两件事交会' if n == 2 else '个人进度',
                                        pace='详写' if n == 2 else '紧凑') for n in range(1, 9)])
    return book, plan, a, b, arrange


@pytest.mark.parametrize('natural', [True, False])
def test_plan_two_arcs_once_interleave_and_resume_after_a_gap(tmp_path, monkeypatch, natural):
    book, plan, a, b, arrange = inputs()
    edit = {'edits': [dict(stage=1, original='旧稿修船路径', replacement='改定的试船经过')]}
    batch = {'detailed_chapters': [detail(n) for n in range(1, 9)]}
    next_split = dict(chapter_splits=[dict(chapter_index=9, mission='结清旧押金', phase='结算', pace='收束'),
                                     dict(chapter_index=10, mission='试船结束', phase='离港', pace='简略')])
    provider = RecordingPlan([plan, edit, a, b, arrange, batch, next_split,
                              dict(detailed_chapters=[detail(9), detail(10)])])
    with Store(tmp_path, create=True, test_mode=True) as store:
        store.init_project('[FAKE] 渡船')
        store.add_brief('[FAKE] 修好旧船。', '接师徒的故事。')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest('design', design_scope='volume', budget=Budget(12, 170000, 16000)))
        cfg = Config(provider.name, '', 'test', '', 3, {}, store.directory)
        cfg.natural_briefing, cfg.substeps_mode = natural, 'on'
        calls = JobCalls(Journal(store, job.id), provider, cfg, False)
        if natural:
            original = workflow._run_json_step

            def pause_before_second(calls, key, *args, **kwargs):
                if key.endswith(':arc:2'):
                    raise InterruptedError('暂停在第二条支线之前')
                return original(calls, key, *args, **kwargs)

            with monkeypatch.context() as pause:
                pause.setattr(workflow, '_run_json_step', pause_before_second)
                with pytest.raises(InterruptedError):
                    workflow.run_volume_outline(calls, {'body': book})
            assert len(provider.calls) == 3
            calls = JobCalls(Journal(store, job.id), provider, cfg, False)
        saved = workflow.run_volume_outline(calls, {'body': book})
        assert len(provider.calls) == 6
        src, review, first, second, combined, ch = [m[-1]['content'] for m in provider.calls]
        assert '逐条制作支线全文' in provider.calls[0][0]['content']
        assert '改定的试船经过' in first and '旧稿修船路径' not in first
        assert '船厂收回缆绳' in first and '下卷的新船主' not in first
        assert '货船代渡' in second and '船厂按旧契扣下绳索' not in second
        for part in a['passages'] + b['passages']:
            assert part['story'] in combined
        assert 'S1.2' in combined and 'S2.1' in combined
        assert '船厂按旧契扣下绳索' in ch and '徒弟以货船代渡' in ch
        assert '码头归还蓝绳' not in ch and '蓝绳回到船上' not in ch
        assert '全书第2章的原始分配' in ch and '两件事交会' in ch
        body = saved['body']
        first_arc, second_arc = body['sub_arcs']
        assert first_arc['chapters'] == [2, 9] and second_arc['chapters'] == [2]
        assert first_arc['story'] == '\n\n'.join(p['story'] for p in a['passages'])
        assert first_arc['resolution'] == a['resolution']
        assert first_arc['status'] == '收束'
        assert '旧稿修船路径' not in body['text']
        for group in (body['chapter_splits'], body['detailed_chapters']):
            assert group[1]['sub_arc_ids'] == ['S1', 'S2']
            assert group[1]['arc_passage_ids'] == ['S1.1', 'S2.1']
            assert group[1]['phase'] == '两件事交会' and group[1]['pace'] == '详写'
            assert not any(row.get('sub_arc_ids') for row in group if row['chapter_index'] != 2)
        assert workflow.run_volume_outline(calls, {'body': book}) == saved and len(provider.calls) == 6

        class AfterRolling(Exception):
            pass

        commit = workflow._commit_cards_to_branch
        def stop_after_commit(*args, **kwargs):
            result = commit(*args, **kwargs)
            assert args[1] == 'volume_rolling_9_10'
            new = result[0][0]['body']
            assert new['chapter_splits'][8]['arc_passage_ids'] == ['S1.2']
            assert new['detailed_chapters'][8]['sub_arc_ids'] == ['S1']
            assert new['detailed_chapters'][8]['phase'] == '结算'
            assert not new['detailed_chapters'][9].get('sub_arc_ids')
            assert new['sub_arcs'] == body['sub_arcs']
            raise AfterRolling
        monkeypatch.setattr(workflow, '_commit_cards_to_branch', stop_after_commit)
        with pytest.raises(AfterRolling):
            workflow.run_chapter_card(calls, chapter_index=7)
        assert len(provider.calls) == 8 and not provider.replies
        for request in provider.calls[6:]:
            assert '码头归还蓝绳' in request[-1]['content']
            assert '徒弟以货船代渡' not in request[-1]['content']
        assert not store.list('draft')


def test_lost_duplicate_and_out_of_range_passages_do_not_replace_the_story():
    _, plan, a, _, arrange = inputs()
    complete = complete_arc(plan['sub_arcs'][0] | {'title':'失踪的缆绳'}, a)
    original = deepcopy(complete)
    rows = arrange['arc_schedule'][:2]
    for broken in (rows[:1], rows + rows[:1], [*rows[:1], dict(passage_id='S1.2', chapters=[11])]):
        with pytest.raises(ValueError):
            scheduled_arcs([complete], broken, 1, 10)
    assert complete == original
    with pytest.raises(ValueError):
        complete_arc(complete, dict(a, id='S2'))


def test_next_volume_carries_only_open_plan_and_uses_the_actual_outcome():
    from nw.story_threads import inherit_arcs
    from nw.substep_pipeline import compile_sub3a_briefing
    from nw.volume_composition import continuing_arcs, include_continuations

    cards = [
        dict(card_id='volume_1', kind='volume', body=dict(sub_arcs=[
            dict(id='S8', title='修船欠款', resolution='预计收回一半', status='跨卷延续', chapters=[9],
                 event_ids=['X-old'], volume_indices=[1]),
            dict(id='S9', title='已结清的船票', resolution='船票已付', status='收束')])),
        dict(card_id='chapter_9', kind='chapter', body=dict(actual_summary='实收三成', sub_arc_ids=['S8'])),
        dict(card_id='chapter_12', kind='chapter', body=dict(actual_summary='未发生的事', sub_arc_ids=['S8']))]
    notes = continuing_arcs(cards, 2, 11)
    preview = compile_sub3a_briefing(dict(volume_index=2, previous_arc_notes=notes, start_chapter=11))
    assert '预计收回一半' in preview and '实收三成' in preview
    assert '未发生的事' not in preview and '已结清的船票' not in preview
    book = include_continuations({}, notes)
    assert not inherit_arcs(book, {}, 2).get('sub_arcs')
    assert inherit_arcs(book, {'sub_arcs': ['S8']}, 2)['sub_arcs'] == [dict(id='S8', title='修船欠款')]


def test_split_a_shared_passage_by_the_chapters_own_progress_and_pace():
    from nw.volume_composition import arrange_volume
    _, plan, _, b, arrange = inputs()
    arc = complete_arc(plan['sub_arcs'][1], b)
    arrange['arc_schedule'] = [dict(passage_id='S2.1', chapters=[1, 2])]
    result = arrange_volume(plan, [arc], arrange, 1)
    assert result['chapter_splits'][0]['phase'] != result['chapter_splits'][1]['phase']
    assert result['chapter_splits'][1]['pace'] == '详写'
    del arrange['chapter_splits'][0]['phase']
    with pytest.raises(ValueError, match='第1章'):
        arrange_volume(plan, [arc], arrange, 1)
