"""Exercise actual offline handoffs. The assertions concern evidence, not literary quality."""
from copy import deepcopy

import pytest

from cast_design_fixture import ferry_relations
from test_character_delivery import inputs, run_recorded
from nw.cast_outline_design import validate_cast_outlines
from nw.cast_planning import cast_reference
from nw.cast_profiles import chapter_profile_text, chapter_profiles, profile_rows, writer_actor
from nw.cast_specs import build_character_stage_packet, build_relations_stage_packet, compile_cast_spec
from nw.context.stage_briefings import _render_book_outline_prose, _render_villain_and_npc_clock_section
from nw.protagonist_schedule import scope_profiles
from nw.substep_pipeline import merge_story_cards_substeps, validate_sub2c_relations
from nw.world_specs import build_world_stage_packet, compile_world_spec


def test_world_choices_survive_real_prompts_batches_and_approved_format(tmp_path):
    plan, book, world, people, relations = inputs()
    plan['world_factions_and_stakes'] = '联赛理事会掌握直送名额，教练只握推荐权。'
    rule = world['world_cards'][0]
    rule.update(current_state='理事会刚收回各队自行签约的权限。', history='上届曾有两队同时签下冠军。',
                lore_exposition_seeds='旧合同的两枚队印能说明来历。', opening_and_scene_world_anchors='星港赛场')
    hero = people['character_cards'][0]
    hero['resources_held'] = '只能再付一天场租。'
    event = hero['character_outline']['encounters'][0]
    event['knowledge'] = '看过公示，没见过理事会的协议。'
    relations['villain_schemes'] = [dict(id='s1', title='抢先签约', mastermind_id='char_zhuyao',
                                         stages=['先取得授权', '再更换代表名单'])]
    result, saved, calls = run_recorded(tmp_path, [
        plan, book, world, *({'character_cards': [card]} for card in people['character_cards']), relations,
    ], cap=4096)
    assert result.step == 'sixstep:story_cards:confirm', result.reason
    for call in calls[1:]:
        assert plan['world_factions_and_stakes'] in call[-1]['content']
    for key in ('current_state', 'history', 'lore_exposition_seeds'):
        assert saved['quota'][key] == rule[key]
        assert all(rule[key] in call[-1]['content'] for call in calls[3:])
    assert saved[hero['id']]['resources_held'] == hero['resources_held']
    assert hero['resources_held'] in calls[-1][-1]['content']
    assert all(event[key] in calls[4][-1]['content'] for key in ('time_id', 'basis', 'knowledge'))
    outline = '\n'.join(_render_book_outline_prose(saved['book_outline'], focus='volume'))
    assert plan['world_factions_and_stakes'] in outline and book['world_and_cast_needs'] in outline
    clocks = [dict(saved[cid], id=cid) for cid in ('world_independent_subplots', 'world_villain_schemes')]
    assert all(c['visibility'] == 'author_only' for c in clocks)
    notes = _render_villain_and_npc_clock_section(clocks, volume_context=True)
    assert all(x in notes for x in ('npc_zhou_team', 's1', '再更换代表名单'))


@pytest.mark.parametrize('focus', [[], [{'event_id': 'M-21', 'time_id': 'T-15', 'linked_people': {}}]])
def test_personal_story_can_fall_between_hero_periods_without_a_meeting(focus):
    _, book, _, people, _ = inputs()
    teacher = dict(id='chen', name='陈老师', role='校队教练', appear_stage='决赛前',
                   story_function='帮落选者保留复测机会', outlook='继续教书', encounter_ids=[])
    book['core_cast'].append(teacher)
    event = dict(event_id='P-chen-1', stage='决赛前', volume_index=2, time_id='T-14',
                 action='拿历年复测成绩说服校方收自荐生。', effect='落选者也有机会入队。')
    future = dict(event, event_id='P-chen-2', time_id='T-24', volume_index=3, action='另办夜校。')
    plan = dict(story='从破例开考到另办夜校。', objective='留下有潜力的学生', outlook='继续教书',
                personal_events=[event, future], encounters=[])
    actor = dict(teacher, character_tier='core', character_outline=plan)
    validate_cast_outlines(book, [*people['character_cards'], actor], required=True)
    scoped = scope_profiles([actor], focus, volume=2)
    text = cast_reference(profile_rows(scoped, 'volume', []), arcs=False)
    assert 'P-chen-1' in text and 'T-14' in text and event['action'] in text
    assert '另办夜校' not in text and 'P-chen-2' not in text
    assert not scoped[0]['character_outline']['encounters'] and 'main_event_ids' not in event


def _indirect():
    return [dict(id=cid, name=name, character_tier='core', character_outline=dict(
        story='各自去验船。', objective='争取复航', outlook='回原船队', personal_events=[],
        encounters=[dict(event_id='X-01', stage='船检', action='核对船票', basis='接到通知',
                         knowledge=known, effect='旧票作废')]))
        for cid, name, known in [('ren', '小任', '只见错票，不知谁抄的'), ('qiao', '老乔', '只见退票，不知谁退的')]]


def test_2c_checks_merged_event_instead_of_demanding_a_second_copy_of_2b():
    actors = _indirect()
    original = deepcopy(actors)
    event = {'event_id': 'X-01', 'effect': '重新发票'}
    patch = {'character_relations': [], 'character_outline_updates': [
        {'character_id': 'ren', 'character_outline': {'encounters': [event]}}]}
    validate_sub2c_relations(patch, actors)
    saved = merge_story_cards_substeps({}, {'character_cards': actors}, patch)
    actual = saved['character_cards'][0]['character_outline']['encounters'][0]
    assert actual['knowledge'] == '只见错票，不知谁抄的' and actual['effect'] == '重新发票'
    assert actors == original
    event['knowledge'] = ''
    with pytest.raises(ValueError, match='ren'):
        validate_sub2c_relations(patch, actors)
    event.update(knowledge='亲自与老乔交涉', mode='在场')
    with pytest.raises(ValueError, match='ren'):
        validate_sub2c_relations(patch, actors)


def test_2c_can_supply_just_the_missing_direction_of_an_existing_relationship():
    actors = _indirect()
    for person in actors:
        person['character_outline']['encounters'][0].pop('knowledge')
    left, right = ferry_relations()
    actors[0]['asymmetric_relations'] = left['asymmetric_relations']
    with pytest.raises(ValueError, match='角度'):
        validate_sub2c_relations({'character_relations': []}, actors)
    patch = {'character_relations': [right]}
    validate_sub2c_relations(patch, actors)
    merged = merge_story_cards_substeps({}, {'character_cards': actors}, patch)
    assert [c['asymmetric_relations'][0]['target_id'] for c in merged['character_cards']] == ['qiao', 'ren']


def test_two_people_can_share_an_offscreen_story_without_a_protagonist_event():
    actors = _indirect()
    updates = []
    for actor, action in zip(actors, ('替病人联系夜船', '出钱请人轮班')):
        personal = 'P-' + actor['id'] + '-01'
        actor['character_outline'].update(encounters=[], personal_events=[
            dict(event_id=personal, stage='停航期间', action=action, effect='病人能赶上夜诊')])
        updates.append({'character_id': actor['id'], 'character_outline': {
            'personal_events': [{'event_id': personal, 'thread': 'ferry'}]}})
    changes = dict(character_outline_updates=updates, character_relations=ferry_relations(),
                   npc_autonomous_events=[dict(id='ferry', title='临时夜航', actors=['ren', 'qiao'],
                                               offscreen_actions='凑钱请人替班。')])
    validate_sub2c_relations(changes, actors)
    rows = merge_story_cards_substeps({}, {'character_cards': actors}, changes)['character_cards']
    for row in rows:
        [event] = row['character_outline']['personal_events']
        assert event['thread'] == 'ferry' and 'main_event_ids' not in event
        assert row['character_outline']['encounters'] == []


def test_default_cast_packet_and_old_saved_default_leave_room_for_an_independent_story():
    spec = compile_cast_spec([], knobs={'side_cast_autonomy': 'active_subplots'})
    old = deepcopy(spec)
    old['dimensions']['independent_side_ties'] = (
        '【独立支线占 30%+（自主引发转折）】全书至少保留 2 条不经主角的配角间互动关系，30%–40% 的关键剧情转折由配角自主选择触发。')
    before = deepcopy(old)
    for render in (build_character_stage_packet, build_relations_stage_packet):
        natural = render(spec)['prompt_block']
        assert '独立发展' in natural and '30%' not in natural
        assert render(old)['prompt_block'] == natural
    assert old == before
    old['dimensions']['independent_side_ties'] = '作者自定外传占 30%。'
    assert '作者自定外传占 30%。' in build_relations_stage_packet(old)['prompt_block']


def test_genre_defaults_do_not_insert_a_second_unrelated_sample_cast():
    spec = compile_cast_spec([], base_id='CAST_LONE_BREAKER', custom_notes='父亲早已离开校队。')
    assert spec['micro_contrasts'] and spec['anti_drift_redlines']
    for render in (build_character_stage_packet, build_relations_stage_packet):
        prompt = render(spec)['prompt_block']
        assert '父亲早已离开校队' in prompt
        assert all(example not in prompt for example in ('杂役', '丹房', '管事/书吏', '严禁'))


def test_world_design_does_not_send_a_historical_setting_to_a_modern_book():
    spec = compile_world_spec([], base_id='WORLD_TRANSCENDENT_COST', custom_notes='保留星港的学籍制度。')
    old = deepcopy(spec)
    old['dimensions']['background_clock'] = '灵潮枯荣、宗门大比、秘境周期、兽潮/边患与旧债清算按独立时间表运转，不等主角准备好才发生。'
    prompt = build_world_stage_packet(spec)['prompt_block']
    assert prompt == build_world_stage_packet(old)['prompt_block']
    assert '保留星港的学籍制度' in prompt and '实力和资格' in prompt
    assert all(term not in prompt for term in ('古风', '修士寿元', '宗门', '不超过两句', '气海'))
    old['dimensions']['genre_firewall'] = '保留作者指定的现代宗门。'
    assert '保留作者指定的现代宗门' in build_world_stage_packet(old)['prompt_block']


@pytest.mark.parametrize('director', [True, False])
def test_current_choices_use_approved_updates_and_distinguish_the_opening(director):
    hero = dict(id='a', name='小任', first_appear_chapter=1, updated_at_chapter=96,
                want='借钱买票', ongoing_affairs='晚班前借到路费', situation='刚被船厂辞退',
                moral_stance='不抵押别人的船', high_value_pursuit='自己带船跑夜航',
                resources_held='一条旧渡船', knowledge_scope='开篇只见旧票。'*20+'；第96章获知新约已签',
                current_state='一直在等消息。'*20+'；第96章已经拿到复航许可')
    old = deepcopy(hero)
    part = {'cast_id': 'a', 'mode': '在场', 'basis': '许可已到', 'action': '决定接夜班'}
    scene = {'chapter_index': 97, 'cast_events': [{'event_id': 'M-42', 'participants': [part]}]}
    [actor] = chapter_profiles(dict(chapter_index=97, character_cards=[hero], current_detailed_chapter=scene),
                               director=director)
    prompt = chapter_profile_text(actor, director=director)
    pov = writer_actor(hero, 'a', scene, 'a', {})
    for projection in (actor, pov):
        assert projection['opening_context']['ongoing_affairs'] == hero['ongoing_affairs']
        assert all(key not in projection for key in ('want', 'ongoing_affairs', 'situation'))
    for item in ('第96章获知新约已签', '第96章已经拿到复航许可', '自己带船跑夜航', '不抵押别人的船', '一条旧渡船'):
        assert item in prompt and item in str(pov)
    assert '晚班前' not in prompt and '刚被船厂辞退' not in prompt
    stranger = writer_actor(hero, 'a', scene, 'b', {})
    assert 'opening_context' not in stranger and '第96章获知' not in str(stranger)
    assert hero == old
    opening = writer_actor(dict(hero, updated_at_chapter=0), 'a', {'chapter_index': 1}, 'a', {})
    assert opening['want'] == '借钱买票'
