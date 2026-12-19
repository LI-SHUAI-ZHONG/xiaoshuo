"""Check the post-outline handoff without writing a project or calling a model."""
from copy import deepcopy

import pytest

from cast_design_fixture import enrich_cast, ferry_relations
from nw.story_development import DEVELOPMENT_PROMPT, development_brief, merge_development


@pytest.fixture
def material():
    cast, roster, updates = [], [], []
    for cid, name, tier, goal, place, action in (
        ('ren', '小任', 'protagonist', '撤回假票', '开篇', '承认替人签字，申请重查'),
        ('qiao', '老乔', 'core', '拿回投票权', '重查', '持老船契联署作证'),
    ):
        card = enrich_cast(dict(id=cid, name=name, character_tier=tier, want=goal, resources_held='一份旧契'))
        roster.append(dict(id=cid, name=name, appear_stage=place, story_function=card.pop('story_function'),
                           encounter_ids=['X-01']))
        updates.append(dict(
            character_id=cid,
            arc_type=card.pop('arc_type'), arc_direction=card.pop('arc_direction'),
            arc_milestones=card.pop('arc_milestones')[1:],
            character_outline=dict(
                story=action + '，船户得以重投。', objective=goal, outlook='转办夜学',
                personal_events=[], encounters=[dict(event_id='X-01', time_id='T-01', main_event_ids=['M-01'],
                    stage='重查', basis='原签字人必须出席', action=action, effect='票数作废，船户重投')],
            ),
        ))
        cast.append(card)
    p = dict(event_id='P-qiao-01', time_id='T-00', stage='春汛前', action='借钱赎契', effect='有了原件', thread='boat')
    updates[1]['character_outline']['personal_events'].append(p)
    updates[1]['character_outline']['encounters'][0]['personal_event_ids'] = [p['event_id']]
    relations = ferry_relations()
    for row in relations:
        edge = row['asymmetric_relations'][0]
        edge.pop('connection_event')
        edge.pop('evolution_path')
    payload = dict(
        brief={'text': '船户重开夜航'},
        step_materials=[dict(key='关系演变', use_for='考虑重新联署的代价')],
        book_outline=dict(
            title='船契', protagonist_name='小任', text='签字作废，重选夜航班次。', core_cast=roster,
            protagonist_events=[dict(event_id='M-01', time_id='T-01', stage='重查', goal='撤回假票',
                                     action='公开认错', effect='船户重投', encounter_ids=['X-01'])]),
        world_cards_2a=[dict(id='port', title='渡口', rule='船契跟船走', current_state='夜航停开',
                             world_autonomous_events='船户催还旧债')],
        character_cards_2b=cast, opening_relations={'character_relations': relations},
    )
    data = dict(
        character_outline_updates=updates,
        character_relations=[dict(character_id='qiao', asymmetric_relations=[
            dict(target_id='ren', evolution_path='小任愿意自证作假，老乔才敢让她办夜学')])],
        world_updates=[dict(world_id='port', world_development='重投后船户决定夜航班次')],
        npc_autonomous_events=[dict(id='boat', title='赎契', actors=['qiao'], offscreen_actions='借钱还债')],
    )
    return payload, data


def test_model_receives_full_opening_outline_and_methods(material):
    payload, _ = material
    payload['craft_relations_spec'] = {'prompt_block': '先查谁有权重开表决'}
    brief = development_brief(payload)
    for term in ('船户重开夜航', '重新联署的代价', '船契跟船走', '凭钉眼能认出自己修过的船', '签字作废，重选夜航班次', '谁有权重开表决',
                 'M-01', 'X-01', 'T-01', '一份旧契', '曾一起验船', '感激她肯冒险'):
        assert term in brief
    for term in ('开篇事实沿用原卡', 'character_outline_updates', 'personal_event_ids', 'main_event_ids', 'new_world_cards',
                 'new_character_cards', 'world_updates', 'evolution_path', 'arc_milestones'):
        assert term in DEVELOPMENT_PROMPT


def test_incremental_data_preserves_opening_and_binds_events(material):
    payload, data = material
    data['character_outline_updates'][0].update(want='改写诉求', knowledge_scope='知道结果', name='别人')
    data['world_updates'][0]['current_state'] = '复航'
    data['character_relations'][0]['speech_and_habits'] = '另写口音'
    originals = deepcopy(material)
    result = merge_development(payload, data)
    assert material == originals
    hero, qiao = result['character_cards']
    assert hero['name'] == '小任' and hero['want'] == '撤回假票'
    assert hero['knowledge_scope'] == payload['character_cards_2b'][0]['knowledge_scope']
    assert qiao['resources_held'] == '一份旧契' and qiao['first_appear_stage'] == '重查'
    assert qiao['story_function'] == '旧契能证实船籍'
    assert qiao['speech_and_habits'] == payload['character_cards_2b'][1]['speech_and_habits']
    assert qiao['character_outline'] == data['character_outline_updates'][1]['character_outline']
    assert qiao['arc_milestones'] == data['character_outline_updates'][1]['arc_milestones']
    assert result['npc_autonomous_events'][0]['id'] == 'boat'
    rel = qiao['asymmetric_relations'][0]
    assert rel['true_attitude'] == '感激她肯冒险' and '夜学' in rel['evolution_path']
    world = result['world_cards'][0]
    assert world['current_state'] == '夜航停开'
    assert world['world_autonomous_events'] == '船户催还旧债'
    assert '重投后' in world['world_development']


def test_later_cast_can_enter_through_an_encounter(material):
    payload, data = material
    payload['opening_relations']['character_relations'] = []
    payload['book_outline']['core_cast'][1].update(name='老船户', name_pending=True)
    new_card = payload['character_cards_2b'].pop()
    brief = development_brief(payload)
    assert '【大纲中需要补卡的人物】qiao 老船户' in brief
    assert '"new_character_cards"' in brief and '"character_outline_updates"' in brief
    new_card['character_outline'] = data['character_outline_updates'][1].pop('character_outline')
    data['new_character_cards'] = [new_card]
    data['character_relations'] = [
        dict(character_id=source, asymmetric_relations=[
            dict(target_id=target, initial_status='strangers_at_ch1', knows_about_target='没有见过',
                 connection_event='复核船契时初识')])
        for source, target in [('ren', 'qiao'), ('qiao', 'ren')]]
    data['new_world_cards'] = [dict(id='county', title='县学', permissions='允许船户旁听')]
    result = merge_development(payload, data)
    assert result['world_cards'][1]['permissions'] == '允许船户旁听'
    qiao = result['character_cards'][1]
    assert qiao['name'] == '老乔' and qiao['lifecycle_status'] == 'unintroduced'
    assert qiao['asymmetric_relations'][0]['initial_status'] == 'strangers_at_ch1'
    assert qiao['character_outline']['personal_events'][0]['thread'] == 'boat'


def test_initial_and_future_progress_stay_separate_even_if_references_change(material):
    payload, data = material
    payload['character_cards_2b'][0]['bound_atlas_id'] = 'selected-before-outline'
    payload['character_atlas_references'] = [{'id': 'selected-after-outline', 'title': '船户'}]
    data['character_outline_updates'][0]['arc_milestones'][0].pop('status')
    data['character_outline_updates'][1]['arc_milestones'][0]['status'] = 'done'
    hero, qiao = merge_development(payload, data)['character_cards']
    assert hero['bound_atlas_id'] == 'selected-before-outline'
    assert hero['arc_milestones'][0]['status'] == qiao['arc_milestones'][0]['status'] == 'planned'
    assert hero['lifecycle_status'] == 'active' and qiao['lifecycle_status'] == 'unintroduced'


def test_new_cast_cannot_claim_an_unseen_reference(material):
    payload, data = material
    new_card = payload['character_cards_2b'].pop()
    new_card['bound_atlas_id'] = 'absent'
    data['new_character_cards'] = [new_card]
    with pytest.raises(ValueError, match='bound_atlas_id'):
        merge_development(payload, data)


def test_solitary_progress_without_a_forced_meeting_or_subplot(material):
    payload, data = material
    payload['opening_relations']['character_relations'].clear()
    payload['character_cards_2b'].pop()
    book = payload['book_outline']
    book['core_cast'].pop()
    book['core_cast'][0]['encounter_ids'].clear()
    book['protagonist_events'][0]['encounter_ids'].clear()
    hero = data['character_outline_updates'][0]
    outline = hero['character_outline']
    outline['encounters'].clear()
    outline['personal_events'].append(
        dict(event_id='P-ren-01', stage='重查', time_id='T-01', main_event_ids=['M-01'],
             action='对照旧底册自学辨认代签笔迹', effect='找出同一人代签的三份船契'))
    result = merge_development(payload, {'character_outline_updates': [hero]})
    assert set(result) == {'world_cards', 'character_cards'}
    assert result['character_cards'][0]['character_outline']['personal_events'] == outline['personal_events']


@pytest.mark.parametrize('issue,error', [
    ('world', '世界卡编号'), ('relation', '开篇'), ('missing', '人物大纲'), ('thread', '场外线编号'),
    ('date', 'time_id'), ('actor', '人物编号'), ('reused', '重复'), ('missing_reverse', '角度'),
    ('world_matches_cast', '共用编号'), ('scheme', '人物编号'),
])
def test_broken_handoffs_are_reported(material, issue, error):
    payload, data = material
    changes = data['character_outline_updates']
    if issue == 'world':
        data['world_updates'][0]['world_id'] = 'absent'
    if issue == 'relation':
        data['character_relations'][0]['asymmetric_relations'][0]['trust'] = '完全陌生'
    if issue == 'missing':
        changes[0].pop('character_outline')
    if issue == 'thread':
        data['npc_autonomous_events'] = []
    if issue == 'date':
        changes[0]['character_outline']['encounters'][0]['time_id'] = 'T-99'
    if issue == 'actor':
        data['npc_autonomous_events'][0]['actors'] = ['missing']
    if issue == 'reused':
        data['new_character_cards'] = [payload['character_cards_2b'][0]]
    if issue == 'missing_reverse':
        payload['opening_relations']['character_relations'].pop(0)
    if issue == 'world_matches_cast':
        data['new_world_cards'] = [dict(id='ren', title='船户夜校', rule='学费按船籍减免')]
    if issue == 'scheme':
        data['villain_schemes'] = [dict(id='vote', mastermind_id='absent', title='改票', stages='伪造签名')]
    with pytest.raises(ValueError, match=error):
        merge_development(payload, data)


def test_outline_can_promote_a_supporting_character_and_complete_only_missing_fields(material):
    payload, data = material
    cast = payload['character_cards_2b']
    cast[1]['character_tier'] = 'supporting'
    ability = cast[1].pop('identity_expertise')
    payload['book_outline']['golden_finger'] = '能辨认旧约上的原印'
    brief = development_brief(payload)
    assert 'identity_expertise' in brief and 'golden_finger' in brief
    data['character_outline_updates'][0]['golden_finger'] = '仅能辨认经手的原印'
    data['character_outline_updates'][1].update(identity_expertise=ability, role='另一个人')
    hero, owner = merge_development(payload, data)['character_cards']
    assert hero['golden_finger'] == '仅能辨认经手的原印'
    assert owner['character_tier'] == 'core' and owner['identity_expertise'] == ability
    assert owner['role'] == cast[1]['role'] and cast[1]['character_tier'] == 'supporting'
    assert 'identity_expertise' not in cast[1]


def test_full_story_paragraphs_and_opening_sources_survive_the_request(material):
    payload, _ = material
    passage = '船户签下联名状。\n夜航是否复开，交由持契者重议。'
    payload['book_outline']['story_segments'] = [dict(title='夜航表决', volume_indices=[1], story=passage)]
    payload['book_outline']['text'] = passage
    payload['book_outline']['project_proposal'] = '夜航的去留\n谁替船户签字？'
    prompt = development_brief(payload)
    assert prompt.count(passage) == 1
    assert payload['book_outline']['project_proposal'] in prompt
