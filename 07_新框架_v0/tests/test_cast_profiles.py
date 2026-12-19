"""[FAKE] Check what is actually shown to the planner and to each witness."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path

import pytest

from nw.cast_planning import batch_roster
from nw.cast_scene import bind_scene_events, materialize_cast, scope_mainline
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import StoryProvider
from nw.substep_pipeline import (
    compile_sub3a_briefing, compile_sub3b_briefing, compile_sub3c_rolling_briefing,
    compile_sub4a_briefing, compile_sub4b_briefing, volume_story_card_reference,
)


JUDGEMENT = {
    'world_cognition': '行会惯例', 'advancement_cognition': '免试晋升', 'resource_cognition': '估算旧船价',
    'goal_cognition': '以为船户要套现', 'identity_expertise': '认得修船年款', 'cognitive_ceiling': '只能辨认印泥',
    'knowledge_scope': '亲见退票', 'want': '争取复航', 'ongoing_affairs': '替人查账',
    'operating_code': '先算违约代价', 'decision_and_bias': '容易轻信同乡', 'ability_limits': '无权改签',
}


def cards() -> list[dict]:
    relation = {
        'target_id': 'b', 'target_name': '老乔', 'surface_attitude': '客气追问', 'true_attitude': '疑心包庇',
        'trust': 0, 'knows_about_target': '听说他掌账', 'knowledge_source': '船东告知',
        'attitude_evolution_stages': [
            {'event_id': 'X-01', 'time_id': 'T-01', 'trigger': '递交账簿', 'before': '猜疑', 'after': '愿意合作'},
            {'event_id': 'X-09', 'time_id': 'T-09', 'trigger': '后期认亲', 'after': '重归于好'}]}
    a = {'name': '小任', 'role': '核查员', 'character_tier': 'protagonist', **JUDGEMENT,
         'high_value_pursuit': '考取执照', 'daily_life_and_routine': '日常练习一百遍',
         'character_details': {'secret': '归档隐藏全文'}, 'situation': JUDGEMENT['want'],
         'arc_milestones': [{'stage': '上卷', 'shift': '放弃借贷', 'status': 'done'},
                            {'stage': '本卷', 'shift': '开始核账', 'status': 'active'},
                            {'stage': '后期认亲', 'status': 'planned'}],
         'asymmetric_relations': [*({'target_id': f'absent{i}', 'true_attitude': '无关态度'} for i in range(8)), relation]}
    b = {'name': '老乔', 'role': '老船户', 'public_persona': '爱替人说情', 'goal_cognition': '料定对方查不出',
         'character_details': {'secret': '归档隐藏全文'}, 'speech_and_habits': '答得很慢',
         'knowledge_scope': '只有老乔见过密约', 'want': '私下转卖船位', 'personal_secret': '知道对方身世',
         'asymmetric_relations': [{'target_id': 'a', 'target_name': '小任', 'surface_attitude': '答非所问',
                                   'true_attitude': '怕她查到密约', 'knowledge_source': '秘密耳报'}]}
    c = {'name': '老高', 'lifecycle_status': 'unintroduced', 'first_appear_chapter': 88, 'want': '远期目标'}
    return [{'card_id': cid, 'kind': 'character', 'body': {**body, 'visibility': 'public'}}
            for cid, body in (('a', a), ('b', b), ('c', c))]


def event(key='X-01', when='T-01') -> dict:
    return {'event_id': key, 'time_id': when, 'participants': [
        {'cast_id': 'a', 'mode': '在场', 'action': '核查货号'},
        {'cast_id': 'b', 'mode': '在场', 'action': '交出旧账'},
        {'cast_id': 'c', 'mode': '提及'}]}


def check_author(text: str) -> None:
    for value in JUDGEMENT.values():
        assert text.count(value) == 1, value
    assert all(x in text for x in ('疑心包庇', '怕她查到密约', '船东告知', '信任：0', '递交账簿', '愿意合作'))
    assert not any(x in text for x in ('无关态度', '日常练习一百遍', '归档隐藏全文'))


def test_volume_shortlist_preserves_the_pair_after_twenty_minor_actors():
    people = [{'name': f'旁人{i}', 'id': f'old{i}'} for i in range(22)]
    people += [volume_story_card_reference({'id': c['card_id'], **c['body']}, character=True) for c in cards()]
    check_author(compile_sub3a_briefing({'character_cards': people}))


def test_rolling_and_first_batch_share_the_same_current_intersection_not_the_next_one():
    stages = [{'chapter_range': '1-8', 'cast_events': [event()]},
              {'chapter_range': '9-20', 'cast_events': [event('X-09', 'T-09')]}]
    actors = cards()
    before = deepcopy(actors)
    packet = {'start_chapter': 1, 'end_chapter': 8, 'volume_stages': stages,
              'character_arcs': batch_roster(actors, [], stages, 1, 8)}
    for text in (compile_sub3b_briefing(packet, {'volume_stages': stages}), compile_sub3c_rolling_briefing(packet)):
        check_author(text)
        assert '开始核账' in text
        assert not any(x in text for x in ('后期认亲', '远期目标', '重归于好'))
    assert '后期认亲' not in str(packet['character_arcs'])
    assert actors == before
    later = {**packet, 'start_chapter': 9, 'end_chapter': 16, 'character_arcs': batch_roster(actors, [], stages, 9, 16)}
    prompt = compile_sub3c_rolling_briefing(later)
    assert '后期认亲' in prompt and '递交账簿' not in prompt


@pytest.mark.parametrize('director', [True, False])
def test_chapter_plans_only_use_the_partners_in_the_approved_encounter(director):
    people = [{'id': c['card_id'], **c['body']} for c in cards()]
    detail = {'event_progression': '[FAKE] 复核', 'cast_events': [event()]}
    payload = {'chapter_index': 2, 'character_cards': people, 'current_detailed_chapter': detail}
    compiled = (compile_sub4a_briefing if director else compile_sub4b_briefing)(payload)
    check_author(compiled)
    projected = scope_mainline(payload, director=director)
    for text in (compiled, str(projected)):
        assert not any(x in text for x in ('后期认亲', '重归于好', '远期目标', '无关态度', '归档隐藏全文'))
    assert [c['id'] for c in projected['character_cards']] == ['a', 'b']
    detail['cast_events'] = [{**event(), 'participants': [event()['participants'][0]]},
                             {**event('P-b-4'), 'participants': [event()['participants'][1]]}]
    separate = scope_mainline(payload, director=director)
    assert '疑心包庇' not in str(separate) and '怕她查到密约' not in str(separate)


def test_writer_knows_only_the_viewpoints_own_reasons_and_what_the_other_person_shows():
    people = cards()
    people[0]['body']['knowledge_scope'] += '，尚不知暗室账本'
    body = {'title': '[FAKE] 留船', 'goal': '查核', 'characters': ['a', 'b'], 'pov': 'a',
            'chapter_script': [{'action_and_natural_turn': '[FAKE] 老乔交还旧账，谈起老高。'}]}
    groups = bind_scene_events(body, [event()], 'a')
    scene = materialize_cast(body, groups, 1, 1)
    # A stale chapter roster and a mention in the script cannot override scene witnesses.
    scene['characters'].append('c')
    pkg = StoryProvider().build({'brief': None, 'holder': 'a', 'settings': people, 'facts': []},
                                {'card_id': 'sc', 'body': scene})
    packed = {'items': [asdict(it) for it in pkg.items]}
    for text in (json.dumps(packed, ensure_ascii=False), compile_writer_briefing(packed)):
        assert all(value in text for value in JUDGEMENT.values())
        assert all(value in text for value in ('答非所问', '疑心包庇', '交出旧账', '答得很慢', '放弃借贷'))
        for label in ('暗室账本', '料定对方查不出', '只有老乔见过密约', '怕她查到密约', '秘密耳报',
                      '私下转卖船位', '知道对方身世', '无关态度', '归档隐藏全文', '远期目标',
                      '后期认亲', '愿意合作', 'X-01', 'T-01'):
            assert label not in text


def test_registered_power_is_not_a_discovery_but_authorized_use_survives_in_both_writer_formats():
    fixture = Path(__file__).resolve().parents[1] / 'fixtures' / 'character_delivery.json'
    actors = json.loads(fixture.read_text(encoding='utf-8'))['2B']['character_cards']
    hero = actors[0]
    cid = hero['id']
    packet = {
        'brief': None, 'holder': cid, 'facts': [],
        'settings': [{'kind': 'character', 'card_id': c['id'], 'body': c} for c in actors],
        'story_spine': {'chapter_title': '测试', 'golden_finger': hero['golden_finger'],
                        'core_selling_point': '万星同修', 'book_mainline': '完整设计含万星同修'},
        'project_card_reference': {'card': {'author_idea': '保留作者指定的成长方法'}},
    }
    witness = {'cast_id': cid, 'mode': '在场', 'action': '质疑检测'}
    scene = {'title': '[FAKE] 评定', 'pov': cid, 'characters': [cid],
             'cast_events': [{'event_id': 'M-001', 'participants': [witness]}],
             'chapter_script': [{'action_and_natural_turn': '[FAKE] 仪器显示 F 级。'}]}
    detail = {'chapter_index': 1, 'event_progression': '[FAKE] 核实结果', 'cast_events': scene['cast_events']}
    plan = compile_sub4a_briefing({'chapter_index': 1, 'character_cards': actors, 'current_detailed_chapter': detail})
    assert '万星同修' in plan and '尚不知自己的天赋名称' in plan
    for discovered in (False, True):
        if discovered:
            witness.update(knowledge='当面验证了万星同修', action='将两门功夫合练，恢复期仍须照旧')
        pkg = StoryProvider().build(packet, {'card_id': 'sc', 'body': scene})
        packed = {'items': [asdict(item) for item in pkg.items]}
        for text in (json.dumps(packed, ensure_ascii=False), compile_writer_briefing(packed)):
            assert '提高负荷要有恢复期' in text and '身体不能跳过适应期' in text
            assert '不同星球的修炼成果并用' not in text and '唯一神级隐藏天赋' not in text
            assert ('万星同修' in text) == discovered
            assert ('将两门功夫合练' in text) == discovered
        assert '保留作者指定的成长方法' in str(packed)
    assert '万星同修' in hero['golden_finger']


def test_unscheduled_short_book_offers_only_the_current_debut_even_without_a_chapter_number():
    people = [{'id': 'a', 'name': '小任', 'character_tier': 'protagonist'}]
    for i in (1, 2):
        people.append({'id': f'b{i}', 'name': f'船户{i}', 'lifecycle_status': 'unintroduced',
                       'character_outline': {'encounters': [{'event_id': f'X-0{i}', 'time_id': f'T-0{i}',
                                                            'main_event_ids': [f'M-0{i}'], 'basis': f'替船队{i}查账'}]}})
    payload = {'chapter_index': 1, 'character_cards': people,
               'book_outline': {'single_volume': True, 'protagonist_events': [
                   {'event_id': f'M-0{i}', 'time_id': f'T-0{i}', 'encounter_ids': [f'X-0{i}']} for i in (1, 2)]}}
    for text in (compile_sub4a_briefing(payload), str(scope_mainline(payload, director=True))):
        assert '小任' in text and '替船队1查账' in text and '船户2' not in text
        assert '替船队2查账' not in text and 'X-02' not in text
