"""[FAKE] A visitor, two local businesses and an eventual identity disclosure."""
from copy import deepcopy

import pytest

from nw.cards import _body
from nw.cast_continuity import can_rename, normalize_transients, recall_transients, volume_actors, volume_character


def stall(**overrides):
    return {
        'name': '裁缝', 'role': '裁缝', 'location': '东埠小店', 'function': '按城里衣色惯例改换衣料',
        'world_binding': '军仓留用青布', 'knowledge_scope': '认得军仓布印，不清楚军需去向',
        'knowledge_source': '为军仓缝补', 'disclosure': '青布不准外卖', **overrides,
    }


def chapter(n, rows, **extra):
    return {'kind': 'chapter', 'card_id': f'chapter_{n}',
            'body': {'transient_l3_cast': rows, **extra}}


def actor(cid, body):
    return {'kind': 'character', 'card_id': cid, 'body': body}


def test_normalize_transients_retains_occupation_without_making_up_a_name():
    rows = [dict(role='秤手', function='核算损耗'), stall(id='tailor')]
    original = deepcopy(rows)
    saved = normalize_transients(rows, 17)
    assert rows == original
    assert saved[0]['id'] == 'l3_ch17_1' and saved[0]['name'] == '秤手'
    assert saved == normalize_transients(saved, 17)
    assert saved[1] == rows[1]
    assert normalize_transients(rows, 18)[0]['id'] != saved[0]['id']
    with pytest.raises(ValueError):
        normalize_transients([saved[1], saved[1]], 17)
    with pytest.raises(ValueError):
        normalize_transients([stall(id='chapter_1')], 17, [chapter(1, [])])


def test_recall_distinguishes_same_role_by_location_and_exact_id_only():
    cards = [chapter(4, [stall(id='tailor')]), chapter(6, [stall(id='tailor2', location='西门商铺')]),
             chapter(7, [stall(id='famous', name='钱先生')])]
    assert not recall_transients(cards, '找个裁缝')
    assert not recall_transients(cards, '外海船队出发')
    assert not recall_transients(cards, '钱先生', before=7)
    assert not recall_transients(cards, 'tailor22')
    assert recall_transients(cards, '钱先生', before=8)[0]['id'] == 'famous'
    assert recall_transients(cards, '找西门商铺的裁缝')[0]['id'] == 'tailor2'
    assert recall_transients(cards, ['tailor', '西门商铺的裁缝'], limit=1)[0]['id'] == 'tailor'
    assert [r['id'] for r in recall_transients(cards, ['tailor2'])] == ['tailor2']
    assert not recall_transients([*cards, actor('tailor', {'name': '程诚'})], 'tailor')


def test_accepted_summary_takes_precedence_over_planned_disclosure_and_removed_roles():
    detail = {'chapter_index': 4, 'transient_l3_cast': [stall(id='tailor')]}
    volume = {'kind': 'volume', 'card_id': 'volume_1', 'body': {'detailed_chapters': [detail]}}
    assert recall_transients([volume], 'tailor')[0]['record_status'] == '章纲预排'
    assert not recall_transients([chapter(4, []), volume], 'tailor')
    cards = [volume, chapter(4, [stall(id='tailor', personal_secret='叛军联络员')],
                             actual_summary='裁缝只收了定金。另有探子看见军团调动。')]
    note, = recall_transients(cards, 'tailor')
    assert note['actual_excerpt'] == '裁缝只收了定金。'
    assert '联络员' not in str(note) and '军团' not in str(note)
    assert 'disclosure' not in note and 'function' not in note
    cards.append(chapter(6, [stall(id='tailor')], actual_summary='主角折返营地。'))
    latest, = recall_transients(cards, 'tailor')
    assert 'actual_excerpt' not in latest and latest['first_appear_chapter'] == 4
    assert latest['earlier_record'] == {'chapter_index': 4, 'actual_excerpt': '裁缝只收了定金。'}
    assert not recall_transients(cards, 'tailor', before=4)


def test_a_planned_visit_is_not_authority_for_activating_or_unlocking_a_character():
    row = stall(id='tailor', personal_secret='驸马的旧部', hidden_truth='幕后指使人', world_secrets=['S1'],
                resources_held='旧布票', public_knowledge_scope='熟悉本地染色规矩')
    cards = [chapter(4, [row])]
    original = deepcopy(cards)
    formal = dict(id='tailor', name='程诚', role='坊正', own_errand='追查失踪的货主',
                  story_connection='衣铺的定金与失主有关', exit_or_reappear='认领后回乡',
                  social_status='东埠坊正', faction='织行', permissions='可核销布票', first_appear_chapter=9)
    saved = volume_actors(cards, [formal], 2)['tailor']
    assert saved == _body('character', saved) and saved['visibility'] == 'public'
    assert saved['name'] == '程诚' and '裁缝' in saved['appellations']
    assert saved['first_appear_chapter'] == 4 and saved['lifecycle_status'] == 'unintroduced'
    assert saved['character_tier'] == 'L2' and saved['change_conditions'] == '认领后回乡'
    assert saved['resources_held'] == '旧布票' and saved['public_knowledge_scope'] == '熟悉本地染色规矩'
    assert '军仓布印' in saved['knowledge_scope'] and '为军仓缝补' in saved['knowledge_scope']
    for key in ('军仓留用青布', '东埠坊正', '织行', '可核销布票'):
        assert key in saved['world_binding']
    assert not {'state_history', 'actual_summary', 'personal_key_events'} & saved.keys()
    assert all(secret not in str(saved) for secret in ('驸马的旧部', '幕后指使人', 'S1', '青布不准外卖'))
    assert cards == original


def test_same_volume_rename_then_replay_keeps_new_name_and_prior_state():
    old = dict(id='keeper', name='衣铺掌柜', role='衣商', own_errand='收旧账', knowledge_scope='了解进货路线')
    full = dict(id='keeper', previous_name='衣铺掌柜', name='钱二', character_tier='core',
                story_connection='追查冒领的货单', world_binding='织行查验权', knowledge_source='曾经手货单',
                identity_expertise='辨生绢与熟绢', character_outline=dict(
                    story='掌柜因旧账卷入货单案', objective='寻回货物', outlook='收回铺契',
                    personal_events=[dict(event_id='P-keeper-01', stage='查账', action='停发货单', effect='有人索赔')],
                    encounters=[]))
    saved = volume_actors([], [old, full], 1)['keeper']
    assert saved['character_tier'] == 'core' and saved['name'] == '钱二'
    assert '衣铺掌柜' in saved['appellations'] and saved['world_binding'] == '织行查验权'
    assert '了解进货路线' in saved['knowledge_scope'] and '曾经手货单' in saved['knowledge_scope']
    assert saved['character_outline'] == full['character_outline']
    assert can_rename(saved, old)
    assert not volume_actors([actor('keeper', saved)], [old, full], 1)
    saved.update(updated_at_chapter=11, lifecycle_status='retired', knowledge_scope='已查清冒领者',
                 current_state='已交出铺契', state_history=[{'chapter': 11, 'summary': '离开东埠'}])
    cards = [actor('keeper', saved)]
    assert not volume_actors(cards, [old, full], 1)
    assert not volume_actors(cards, [old], 1)
    patch = dict(id='keeper', name='钱二', role='新任铺主', lifecycle_status='active',
                 knowledge_scope='之前的推测', personality='谨慎')
    updated = volume_actors(cards, [patch], 2)['keeper']
    assert updated == dict(saved, personality='谨慎')
    assert 'personality' not in saved
    with pytest.raises(ValueError, match='previous_name'):
        volume_actors(cards, [dict(id='keeper', name='别人')], 2)


def test_full_volume_replay_keeps_earliest_local_assignment_and_updated_identity():
    from nw.cast_events import volume_card_specs
    old = dict(id='keeper', name='掌柜', role='衣商', world_binding='东埠铺主')
    full = dict(id='keeper', previous_name='掌柜', name='钱二', character_tier='core', faction='织行')
    volume = dict(volume_l2_cast=[old, full], detailed_chapters=[
        dict(chapter_index=2, transient_l3_cast=[dict(id='keeper', role='掌柜')]),
        dict(chapter_index=4, present_cast_ids=['keeper'])])
    first = volume_card_specs([], 'volume_1', volume, 1)
    _, (cid, kind, saved) = first
    assert (cid, kind, saved['name'], saved['first_appear_chapter']) == ('keeper', 'character', '钱二', 2)
    assert '织行' in saved['world_binding'] and '东埠铺主' in saved['world_binding']
    cards = [{'card_id': key, 'kind': category, 'body': model} for key, category, model in first]
    assert volume_card_specs(cards, 'volume_1', volume, 1) == [first[0]]


def test_future_assignment_cannot_supply_present_knowledge_or_identity():
    cards = [chapter(8, [stall(id='tailor', name='新掌柜')])]
    saved = volume_actors(cards, [dict(id='tailor', name='小程', role='学徒', first_appear_chapter=5)], 1)['tailor']
    assert saved['first_appear_chapter'] == 5 and '新掌柜' not in str(saved)
    assert not ({'knowledge_scope', 'world_binding'} & saved.keys())


def test_world_and_character_identifiers_cannot_silently_replace_each_other():
    owner = volume_character({'name': '管事', 'role': '行商'}, 1)
    cards = [actor('shop', owner), {'card_id': 'city', 'kind': 'world', 'body': {}}]
    for proposal in (dict(name='赵三', id='city'), dict(name='管事', id='shop2')):
        with pytest.raises(ValueError):
            volume_actors(cards, [proposal], 1)
