"""Verify prompt handoffs and cast choices with in-memory plans only."""
import json

import pytest

from nw.cast_outline_design import BOOK_CAST_FORMAT, OUTLINE_TASK
from nw.story_development import DEVELOPMENT_PROMPT, development_brief, merge_development
from test_story_development import material  # noqa: F401


@pytest.fixture
def strangers(material):
    payload, data = material
    payload['opening_relations']['character_relations'] = []
    data['character_relations'] = []
    return payload, data


def test_author_can_reason_from_world_card_and_personal_history(material):
    payload, _ = material
    payload['secret_knowledge'] = [dict(character_id='qiao', secret_id='S1', knowledge='仅知旧契曾过手', source='亲自具保')]
    brief = development_brief(payload)
    for detail in ('船契跟船走', '一份旧契', '仅知旧契曾过手', '船户重投'):
        assert detail in brief
    assert OUTLINE_TASK in DEVELOPMENT_PROMPT
    for method in ('即使主角不来', '去掉这次会面', '身份、职业', '伏笔', 'placement', 'convergence_impact'):
        assert method in DEVELOPMENT_PROMPT
    assert '互不相识' in DEVELOPMENT_PROMPT
    assert '普通往来' in BOOK_CAST_FORMAT and '没有交集填空数组' in BOOK_CAST_FORMAT


def test_template_uses_current_outline_ids_and_does_not_invent_meetings(strangers):
    payload, _ = strangers
    book = payload['book_outline']
    event = book['protagonist_events'][0]
    event.update(event_id='M-21', time_id='T-3', encounter_ids=['X-42'])
    for actor in book['core_cast']:
        actor['encounter_ids'] = ['X-42']
    example = json.loads(development_brief(payload).splitlines()[-1])
    assert example['character_relations'] == []
    link = example['character_outline_updates'][0]['character_outline']['encounters'][0]
    assert (link['event_id'], link['main_event_ids'], link['time_id']) == ('X-42', ['M-21'], 'T-3')
    event['encounter_ids'].clear()
    for actor in book['core_cast']:
        actor['encounter_ids'].clear()
    independent = json.loads(development_brief(payload).splitlines()[-1])
    assert independent['character_outline_updates'][0]['character_outline']['encounters'] == []
    assert independent['character_relations'] == []
    assert link['event_id'] == 'X-42'
    del book['protagonist_events']
    legacy = json.loads(development_brief(payload).splitlines()[-1])
    assert legacy['character_outline_updates'][0]['character_outline']['encounters'] == []


def test_offscreen_thread_can_remain_independent(strangers):
    payload, data = strangers
    book = payload['book_outline']
    book['protagonist_events'][0]['encounter_ids'].clear()
    for actor in book['core_cast']:
        actor['encounter_ids'].clear()
    ren, qiao = [row['character_outline'] for row in data['character_outline_updates']]
    ren['encounters'].clear()
    qiao['encounters'].clear()
    ren['personal_events'].append(dict(event_id='P-ren-1', time_id='T-01', stage='重查', action='自证错票', effect='船户重投'))
    qiao['personal_events'][0]['placement'] = 'background'
    data['npc_autonomous_events'][0].update(trigger_window='春汛前', world_impact='乔家的船脱离抵押')
    merged = merge_development(payload, data)
    plan = merged['character_cards'][1]['character_outline']
    assert plan['personal_events'][0]['thread'] == 'boat'
    assert plan['personal_events'][0]['placement'] == 'background'
    assert not plan['encounters']
    event = merged['npc_autonomous_events'][0]
    assert event['world_impact'] == '乔家的船脱离抵押'
    assert not event.get('convergence_impact')


def test_background_keeps_original_outline_id_without_demanding_relationship(strangers):
    payload, data = strangers
    for row in data['character_outline_updates']:
        row['character_outline']['encounters'][0]['placement'] = 'background'
    merged = merge_development(payload, data)
    for card in merged['character_cards']:
        event = card['character_outline']['encounters'][0]
        assert (event['event_id'], event['placement']) == ('X-01', 'background')
    data['character_outline_updates'][1]['character_outline']['encounters'].clear()
    with pytest.raises(ValueError, match='交集编号'):
        merge_development(payload, data)


def test_one_receives_indirect_effect_without_meeting_source(strangers):
    payload, data = strangers
    ren, qiao = [row['character_outline']['encounters'][0] for row in data['character_outline_updates']]
    ren.update(mode='在场', knowledge='只见验契后发布的废票公示')
    qiao.update(mode='场外', knowledge='只知自己提交了船契原件')
    merged = merge_development(payload, data)
    assert [card['character_outline']['encounters'][0]['mode'] for card in merged['character_cards']] == ['在场', '场外']
    qiao['mode'] = '在场'
    with pytest.raises(ValueError, match='交集 X-01'):
        merge_development(payload, data)
