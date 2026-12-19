"""[FAKE] One authored story can cross chapters and involve multiple people without a branch quota."""
from copy import deepcopy

import pytest

from nw import substep_pipeline as steps
from nw.story_threads import inherit_arcs, for_window
from nw.volume_handoff import check_chapter_links, planned_end


def test_same_story_is_scoped_to_its_assigned_portion_in_both_batches():
    def personal(key, person, text):
        return dict(event_id=key, kind='personal', owner_id=person, participants=[
            dict(cast_id=person, mode='在场', action=text)])
    assignments = [
        dict(chapter_index=11, mission='[FAKE] 船主修好漏水的舱底后试航。', event_ids=['P-A'],
             main_event_ids=['M-1'], cast_ids=['a'], time_id='T-4'),
        dict(chapter_index=12, mission='[FAKE] 承运人改派大船。', event_ids=['P-B'], thread_ids=['off'],
             sub_arc_ids=['route'], cast_ids=['b']),
    ]
    stage = dict(chapter_range='11-12', main_event_ids=['M-1'], cast_events=[
        personal('P-A', 'a', '修补旧船'), personal('P-B', 'b', '运费翻倍')])
    volume = dict(volume_stages=[stage], chapter_splits=assignments,
                  volume_l2_cast=[dict(id='b', name='罗姐', role='商户', own_errand='接手新航线')],
                  sub_arcs=[dict(id='route', title='改道', event_ids=['P-B'],main_line_return='承运人退休')],
                  pacing_table=[dict(chapter_range='11', beat_role='第一次试航'),
                                dict(chapter_range='12', beat_role='商户联营')])
    base = dict(volume_index=2, protagonist_events=[dict(event_id='M-1', effect='年底夺标',
                    linked_people={'X-99':['b']})], world_cards=[dict(id='world_independent_subplots',
                    npc_autonomous_events=[dict(id='off',title='改运海货'),dict(id='future',title='船队解散')])])
    original = deepcopy(volume)
    for i, split in enumerate(assignments):
        data = dict(base, start_chapter=i+11, end_chapter=i+11)
        for message in (steps.compile_sub3b_briefing(data, volume),
                        steps.compile_sub3c_rolling_briefing({**data, **volume})):
            assert message.count(split['mission']) == 1
            assert assignments[1-i]['mission'] not in message
            assert all(term not in message for term in ('年底夺标', 'X-99', '承运人退休', '船队解散'))
            for term in ('T-4', '第一次试航', '修补旧船'):
                assert (term in message) == (i == 0)
            for term in ('商户联营', '运费翻倍', '改运海货', '接手新航线', '改道'):
                assert (term in message) == (i == 1)
    assert volume == original


def test_legacy_index_follows_same_event_not_the_whole_cast():
    arc = dict(id='a', title='[FAKE] 还船', event_ids=['X-2'], actors=['c'])
    book = dict(sub_arcs=[arc, dict(id='b', title='轮休', actors=['c'])])
    volume = dict(chapter_splits=[dict(chapter_index=17,mission='协商归还',event_ids=['X-2'])],
                  volume_stages=[dict(chapter_range='第11至23章')])
    assert planned_end(volume) == 23
    result = inherit_arcs(book, volume, 2)
    assert [a['id'] for a in result['sub_arcs']] == ['a']
    for s in ('第13至14章', '第13章', '13', '13—14章'):
        assert not for_window([{**arc, 'chapter_range':s}], start=11, end=12)


def test_existing_indices_follow_the_chapter_and_cannot_reassign_the_encounter():
    split = dict(chapter_index=6, mission='[FAKE] 商会垫款', event_ids=['X-2'], sub_arc_ids=['fund'])
    story = dict(chapter_splits=[split], sub_arcs=[dict(id='fund', title='垫款')])
    good = dict(chapter_index=6, cast_events=[dict(event_id='X-2')])
    check_chapter_links(story, [good])
    assert good['sub_arc_ids'] == ['fund']
    with pytest.raises(ValueError, match='X-2'):
        check_chapter_links(story, [dict(chapter_index=6, cast_events=[dict(event_id='X-3')])])
    with pytest.raises(ValueError, match='missing'):
        check_chapter_links(story, [{**good, 'sub_arc_ids':['missing']}])


def test_chapter_keeps_the_full_passage_and_volume_keeps_its_own_rhythm():
    long = '[FAKE] ' + '旧约' * 1050 + '终点'
    volume = dict(pacing_table=[dict(chapter_range='1-9', beat_role='卷纲原定节奏')])
    detail = dict(chapter_index=1, event_progression=[dict(event=long)], event_ids=['P-A'],
                  thread_ids=['ferry'], handoff_to_next='原承接')
    combined = steps.merge_volume_outline_substeps(volume, dict(detailed_chapters=[detail],
                         pacing_table=[dict(chapter_range='1-9', beat_role='被替换')]))
    result = combined['detailed_chapters'][0]
    assert long in result['event_progression']
    assert result['event_ids'] == ['P-A'] and result['thread_ids'] == ['ferry']
    assert result['handoff_to_next'] == '原承接'
    assert '卷纲原定节奏' in str(combined['pacing_table'])
