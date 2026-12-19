"""[FAKE] Volume schedule → 3B / 3C → accepted chapter history, with no model connection."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from nw import substep_pipeline as steps
from nw.story_threads import actual_arc_history, for_window, inherit_arcs, normalize_sub_arcs
from nw.volume_handoff import allocate_window, bind_arc_allocations, check_chapter_links


@pytest.fixture
def volume():
    arcs = [
        dict(id='A', title='回潮线', story='全卷原文', resolution='卷尾真相', event_ids=['M-1'],
             main_line_return='全书归宿', chapter_range='1-8', passages=[
                 dict(id='A.1', story='首段独有', phase='介入', pace='展开', chapters=[1]),
                 dict(id='A.2', story='共用段结局', phase='结尾预告', chapters=[3, 4]),
                 dict(id='A.3', story='收尾独有', chapters=[8])]),
        dict(id='B', title='另一条线', passages=[dict(id='B.1', story='合流独有', chapters=[8])])]
    rows = [dict(chapter_index=n, mission=f'[FAKE] 本章进展{n}', event_ids=['M-1']) for n in range(1, 9)]
    rows[2].update(phase='试探', pace='略写')
    return dict(title='[FAKE] 卷', sub_arcs=arcs, chapter_splits=rows,
                volume_stages=[dict(chapter_range='1-8', title='阶段')])


def briefings(story, n):
    data = dict(volume_index=1, start_chapter=n, end_chapter=n)
    return steps.compile_sub3b_briefing(data, story), steps.compile_sub3c_rolling_briefing({**data, **story})


def test_nonconsecutive_windows_no_other_portions_or_shared_ending(volume):
    original = deepcopy(volume)
    arcs = normalize_sub_arcs(volume['sub_arcs'])
    assert arcs[0]['chapters'] == [1, 3, 4, 8]
    assert for_window(arcs, start=2, end=2) == []
    assert for_window(arcs, start=4, end=6)[0]['passages'][0]['chapters'] == [3, 4]
    for n in (1, 2, 3, 4, 8):
        for message in briefings(volume, n):
            assert message.count(f'本章进展{n}') == 1
            assert all(term not in message for term in ('全卷原文', '卷尾真相', '全书归宿', '共用段结局', '结尾预告'))
            assert ('回潮线' in message) == (n != 2)
            assert ('首段独有' in message) == (n == 1)
            assert ('A.2' in message) == (n in (3, 4))
            assert ('进展：试探' in message and '详略：略写' in message) == (n == 3)
            for term in ('收尾独有', '另一条线', '合流独有'):
                assert (term in message) == (n == 8)
    assert volume == original


def test_schedule_binds_chapter_labels_and_rejects_unassigned_parts(volume):
    rows = bind_arc_allocations(volume, volume['chapter_splits'], strict=True)
    assert rows[0]['phase'] == '介入' and rows[0]['pace'] == '展开'
    assert not rows[1].get('sub_arc_ids')
    assert rows[-1]['sub_arc_ids'] == ['A', 'B']
    assert rows[-1]['arc_passage_ids'] == ['A.3', 'B.1']
    chapters = [dict(chapter_index=n, phase='另写', pace='另写') for n in (1, 3)]
    check_chapter_links(volume, chapters)
    assert [(r['phase'], r['pace'], r['arc_passage_ids']) for r in chapters] == [
        ('介入', '展开', ['A.1']), ('试探', '略写', ['A.2'])]
    with pytest.raises(ValueError, match='A.2'):
        bind_arc_allocations(volume, [dict(chapter_index=1, arc_passage_ids=['A.2'])], strict=True)
    with pytest.raises(ValueError, match='sub_arc_ids'):
        check_chapter_links(volume, [dict(chapter_index=8, sub_arc_ids=['A'])])
    with pytest.raises(ValueError, match='不存在'):
        bind_arc_allocations(volume, [dict(chapter_index=2, sub_arc_ids=['A'])], strict=True)


@pytest.mark.parametrize('event', ['X-1', 'P-1'])
def test_legacy_main_event_link_and_accepted_history(event):
    arc = dict(id='A', title='回潮线', event_ids=['M-1'], main_line_return='尚未发生')
    book = dict(sub_arcs=[arc])
    story = dict(sub_arcs=[arc], chapter_splits=[dict(
        chapter_index=1, mission='[FAKE] 已分章', event_ids=[event], main_event_ids=['M-1'])])
    for message in briefings(story, 1):
        assert '回潮线' in message and '尚未发生' not in message
    merged = inherit_arcs(book, {'sub_arcs': [dict(id='A', event_ids=[event])]}, 1)
    assert merged['sub_arcs'][0]['event_ids'] == ['M-1', event]
    detail = dict(chapter_index=1)
    check_chapter_links(story, [detail])
    assert detail['sub_arc_ids'] == ['A']
    actual = dict(kind='chapter', card_id='chapter_1', body=dict(actual_summary='定稿实绩'))
    cards = [dict(kind='volume', body=story), actual]
    assert '定稿实绩' in str(actual_arc_history(cards, [arc]))
    actual['body'].update(event_ids=[event], main_event_ids=['M-1'])
    assert '定稿实绩' in str(actual_arc_history([actual], [arc]))
    actual['body']['sub_arc_ids'] = []
    assert not actual_arc_history(cards, [arc])
    story['sub_arcs'].append(dict(id='B', title='另一条线', event_ids=['M-1']))
    for message in briefings(story, 1):
        assert '回潮线' not in message and '另一条线' not in message


def test_legacy_plain_assignment_does_not_expose_plan_or_payoff():
    story = dict(sub_arcs=[dict(id='S', title='未来支线', progression='未来经过', main_line_return='未来收场')],
                 chapter_splits=[dict(chapter_index=1, mission='[FAKE] 独自提升')])
    for message in briefings(story, 1):
        assert '独自提升' in message and '未来' not in message


def test_rolling_allocation_requests_only_missing_scheduled_portions(monkeypatch, volume):
    volume['chapter_splits'].pop()
    calls = SimpleNamespace(journal=SimpleNamespace(latest=lambda key: None))

    def step(calls, key, prompt, payload, validate, *args, **kwargs):
        message = kwargs['briefing_compiler'](payload)
        assert '收尾独有' in message and '合流独有' in message
        assert '首段独有' not in message and '共用段结局' not in message
        data = dict(chapter_splits=[dict(chapter_index=8, mission='[FAKE] 已续分')])
        validate(data)
        return data

    monkeypatch.setattr('nw.workflow_v2._run_json_step', step)
    result = allocate_window(calls, volume, 1, 7, 8, downstream='[FAKE]', cards=[])
    assert result['chapter_splits'][-1]['arc_passage_ids'] == ['A.3', 'B.1']
    assert result['chapter_splits'][:-1] == volume['chapter_splits']


def test_sparse_chapters_retain_only_their_own_event_cast_and_thread_links(volume):
    local, shared, future = volume['sub_arcs'][0]['passages']
    links = dict(event_ids=['P-1', 'X-1'], main_event_ids=['M-1'], cast_ids=['guest'], thread_ids=['route'])
    local.update(links)
    shared.update(event_ids=['P-2'], cast_ids=['later'])
    future.update(event_ids=['P-2'], cast_ids=['later'])
    for row in volume['chapter_splits']:
        row.pop('event_ids')
    volume['volume_stages'][0]['cast_events'] = [
        dict(event_id=key, kind='personal', owner_id=person,
             participants=[dict(cast_id=person, mode='在场', action=text)])
        for key, person, text in (('P-1', 'guest', '本次人物事件'), ('P-2', 'later', '后文人物事件'))]
    volume['volume_l2_cast'] = [dict(id='later', name='后文人物', role='旧识')]
    for n in (1, 2, 3):
        for message in briefings(volume, n):
            for term in ('本次人物事件', 'P-1', 'X-1', 'M-1', 'guest', 'route'):
                assert (term in message) == (n == 1)
            assert '后文人物' not in message and 'P-2' not in message
    chapter = dict(chapter_index=1)
    check_chapter_links(volume, [chapter])
    assert {k: chapter[k] for k in links} == links
    assert 'present_cast_ids' not in chapter and '_assigned_passages' not in chapter


def test_sparse_roster_links_only_the_current_character_outline(volume):
    from nw.chapter_sources import select_sources

    volume['sub_arcs'][0]['passages'][0]['event_ids'] = ['X-2']
    contacts = [
        dict(id='hero', character_tier='protagonist'),
        dict(id='relevant', character_outline=dict(story='隐藏后续', outlook='隐藏去向',
             encounters=[dict(event_id='X-2', action='本次交集', personal_event_ids=['P-1']),
                         dict(event_id='X-3', action='隐藏交集')],
             personal_events=[dict(event_id='P-1', action='本次前因'), dict(event_id='P-2', action='隐藏原因')])),
        dict(id='later', name='隐藏人物')]
    first, _ = select_sources(dict(character_arcs=contacts), volume, 1, 1)
    assert [c['id'] for c in first['character_arcs']] == ['hero', 'relevant']
    assert '本次前因' in str(first) and '本次交集' in str(first) and '隐藏' not in str(first)
    solo, _ = select_sources(dict(character_arcs=contacts), volume, 2, 2)
    assert [c['id'] for c in solo['character_arcs']] == ['hero']
