"""Time, story ownership and appearance are independent views of a single plan."""
import json
from copy import deepcopy
from pathlib import Path

import pytest

from nw.cast_events import event_schedule, validate_chapter_events, validate_stages
from nw.cast_planning import cast_reference, cast_roster
from nw.protagonist_schedule import MainSchedule, main_lines, scope_profiles, volume_book


@pytest.fixture
def book():
    path = Path(__file__).parents[1] / 'fixtures' / 'character_event_schedule.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    cards = [{'kind':'plot', 'card_id':'book_outline', 'body':data}]
    cards.extend({'kind':'character', 'card_id':p['id'], 'body':p} for p in data['characters'])
    return data, cards, MainSchedule(cards)


@pytest.mark.parametrize(('change','error'), [
    ('foreign_volume', '已排范围'), ('wrong_chapter_clock', 'time_id'),
    ('wrong_stage_clock', 'time_id'), ('wrong_encounter', '不对应'),
    ('wrong_owner', '主角亲自参与'), ('missing_main', '漏排'),
    ('unresolved', '未落实'), ('duplicate', '不重复'), ('unregistered', '已排范围'),
])
def test_wrong_assignment_rejected(book, change, error):
    data, cards, schedule = book
    volume = data['volumes'][0]
    stage = volume['volume_stages'][1]
    chapter = volume['detailed_chapters'][3]
    with pytest.raises(ValueError, match=error):
        if change == 'foreign_volume':
            schedule.assign(data['volumes'][1]['volume_stages'][0], volume=2)
        elif change == 'wrong_chapter_clock':
            chapter['time_id'] = 'T-17'
            validate_chapter_events(volume, volume, cards)
        elif change == 'wrong_stage_clock':
            stage['time_id'] = 'T-15'
            validate_stages(volume, cards, volume_index=2)
        elif change == 'wrong_encounter':
            chapter['cast_events'][0]['main_event_ids'] = ['M-021']
            validate_chapter_events(volume, volume, cards)
        elif change == 'wrong_owner':
            solo = volume['detailed_chapters'][-1]
            solo['cast_events'][0]['participants'][0]['cast_id'] = 'char_zhuyao'
            schedule.assign(solo)
        elif change == 'missing_main':
            volume['volume_stages'].pop()
            validate_stages(volume, cards, volume_index=2)
        elif change == 'unresolved':
            schedule.assign({'main_event_ids':['M-022']})
        else:
            chapter['main_event_ids'] = ['M-022','M-022'] if change == 'duplicate' else ['M-404']
            schedule.assign(chapter)


def test_read_current_event_with_personal_cause_but_no_future_return(book):
    data, cards, schedule = book
    stages = data['volumes'][0]['volume_stages']
    main = schedule.brief(2, stages, start=99, end=100)
    assert [e['event_id'] for e in main] == ['M-022']
    lookup = event_schedule(cards, 'M-022')
    assert lookup['linked_people'] == main[0]['linked_people']
    assert {p['name'] for p in lookup['people']} == {'林川','祝遥'}
    assert not lookup['chapters'] and not lookup['scenes']
    assert event_schedule(cards[:1], 'X-02')['related_event_ids'] == ['M-022']
    assert main[0]['linked_people']['X-02'] == ['char_linchuan','char_zhuyao']
    profiles = scope_profiles(cast_roster(cards), main, volume=2)
    brief = main_lines(main) + cast_reference(profiles, stages, start=99, end=100)
    for part in ('M-022', 'T-16', 'X-02', 'P-ZY-01', 'T-14', '祝遥', main[0]['goal']):
        assert part in brief
    for part in ('M-024', 'T-18', 'X-03', 'P-ZY-02'):
        assert part not in brief
    scoped = volume_book(data, main)
    assert all('X-03' not in c['encounter_ids'] for c in scoped['core_cast'])
    assert len(data['protagonist_events']) == 4


def test_same_period_does_not_make_actors_meet_and_earlier_cause_keeps_time(book):
    data, cards, schedule = book
    for vol in data['volumes']:
        validate_stages(vol, cards, volume_index=vol['volume_index'])
        validate_chapter_events(vol, vol, cards)
        cards.append({'kind':'volume', 'card_id':str(vol['volume_index']), 'body':vol})
    period = event_schedule(cards, 'T-18')
    assert {c['event_id'] for c in period['chapters']} == {'P-LC-04', 'P-ZY-02', 'X-03'}
    own = next(c for c in period['chapters'] if c['event_id'] == 'P-ZY-02')
    assert not own.get('main_event_ids')
    assert [c['event_id'] for c in event_schedule(cards, 'M-024')['chapters']] == ['P-LC-04','X-03']
    assert [c['position'] for c in event_schedule(cards, 'T-14')['chapters']] == [96]
    earlier = deepcopy(data['volumes'][0]['detailed_chapters'][0])
    earlier['cast_events'][1]['main_event_ids'] = ['M-021']
    schedule.assign(earlier)
    assert earlier['time_id'] == 'T-15' and earlier['cast_events'][1]['time_id'] == 'T-14'
    with pytest.raises(ValueError, match='暂无'):
        event_schedule(cards, 'T-999')


def test_two_main_events_same_epoch_require_explicit_link(book):
    data, cards, _ = book
    records = data['protagonist_events']
    records.append(dict(records[1], event_id='M-025'))
    schedule = MainSchedule(cards)
    part = data['volumes'][0]['detailed_chapters'][3]['cast_events'][0]
    part.pop('main_event_ids')
    row = {'cast_events':[part]}
    with pytest.raises(ValueError, match='多段主线'):
        schedule.assign(row, volume=2)
    part['main_event_ids'] = ['M-022']
    schedule.assign(row, volume=2)
    assert row['main_event_ids'] == ['M-022']


def test_two_scenes_same_encounter_retain_individual_address_and_cast(book):
    _, cards, _ = book
    rows = [{'event_id':'X-02', 'scene_no':n, 'main_event_ids':['M-022'], 'time_id':'T-16',
             'participants':[{'cast_id':person, 'mode':'在场'}]}
            for n, person in enumerate(('char_linchuan','char_zhuyao'), 1)]
    cards.append({'kind':'scene', 'card_id':'scene_ch99_1', 'body':{'cast_events':rows}})
    events = event_schedule(cards, 'M-022')
    assert [(r['source'], r['scene_no']) for r in events['scenes']] == [('scene_ch99_1',1), ('scene_ch99_1',2)]
    assert events['scenes'][0]['present_cast_ids'] == ['char_linchuan']
    assert events['scenes'][1]['present_cast_ids'] == ['char_zhuyao']


def test_single_volume_rejects_real_future_ids_but_allows_independent_cast(book):
    data, _, schedule = book
    future = data['volumes'][1]['detailed_chapters'][-1]
    with pytest.raises(ValueError, match='已排范围'):
        schedule.assign(future, candidates={'M-021'})
    with pytest.raises(ValueError, match='不对应'):
        schedule.assign({'cast_events':future['cast_events']}, candidates={'M-021'})
    private = {'cast_events':[data['volumes'][0]['detailed_chapters'][0]['cast_events'][1]]}
    schedule.assign(private, candidates={'M-021'})
    assert private['main_event_ids'] == []


def test_linking_a_teammates_errand_is_not_enough_to_cover_a_main_event(book):
    data, cards, _ = book
    volume = data['volumes'][0]
    ev = deepcopy(volume['volume_stages'][0]['cast_events'][1])
    ev.update(main_event_ids=['M-023'])
    volume['volume_stages'][-1]['cast_events'] = [ev]
    with pytest.raises(ValueError, match='主角本人'):
        validate_stages(volume, cards, volume_index=2)
