import json
from dataclasses import asdict

import pytest

from nw.cards import decide_card
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import StoryScope, build_story_context
from nw.director_lens import scene_performer_refs
from nw.store import Store
from nw.story_state import adopt_story
from nw.studio.character_atlas import select_attitudes_for_scene, upsert_attitude_card
from nw.studio.genre_kb_seed import GENRE_ATTITUDE_SEEDS
from story_fixture import baseline, seed_book
from test_selection import add_card
from test_stage_a_adaptive_and_guards import _make_memory_atlas_conn


@pytest.mark.parametrize('request_attitude', [False, True])
def test_performing_cast_drives_both_material_selectors_and_keeps_background(tmp_path, monkeypatch, request_attitude):
    seen = {}

    def capture(source):
        def select(conn, *, char_cards, scene_body, **kwargs):
            seen[source] = ([card['card_id'] for card in char_cards], scene_body['character_initial_moods'])
            return []
        return select

    monkeypatch.setattr('nw.studio.expression_craft.select_expression_craft_for_scene', capture('expression'))
    monkeypatch.setattr('nw.studio.character_atlas.select_attitudes_for_scene', capture('attitude'))
    cast = {'p1': '阿林', 'p2': '老江', 'p3': '周伯'}
    scene_body = {'title': '开门', 'goal': '请老江开门', 'pov': 'p1', 'characters': list(cast),
                  'story_time': '1', 'visibility': 'public',
                  'cast_stakes_and_cognition': [{'char_id': 'p1'}, {'name': '老江'}],
                  'character_initial_moods': {'p1': '急切', 'p2': '疲惫', 'p3': '期待'}}
    if request_attitude:
        scene_body['scene_attitude_plan'] = [{'actor': 'p2', 'target': 'p1', 'attitude': '熟客来访'}]
    with Store(tmp_path, create=True, test_mode=True) as store:
        [scene] = seed_book(store, 1)
        store.add_brief('寻找旧街的证人', '保持时序')
        cards = [(cid, 'character', {'name': name, 'role': '证人', 'want': '确认来意', 'visibility': 'public'})
                 for cid, name in cast.items()]
        cards.append(('sc', 'scene', scene_body))
        approvals = []
        for cid, kind, body in cards:
            ref = add_card(store, cid, kind, body)
            decision = decide_card(store, ref, 'approved', '确认')
            approvals.append({**asdict(ref), 'decision_id': decision.id})
        adopt_story(store, baseline(card_refs=approvals), {})
        scope = StoryScope('main', 0, 1, {'card_id': 'sc', 'version': 1})
        work = build_story_context(store, scene.id, scope, 120000, library_conn=object())
    sources = ('expression', 'attitude') if request_attitude else ('expression',)
    assert seen == {name: (['p1', 'p2'], {'p1': '急切', 'p2': '疲惫'}) for name in sources}
    scene_item = next(item for item in work.package['items'] if item['source'].startswith('scene:'))
    assert json.loads(scene_item['text'])['character_initial_moods']['p3'] == '期待'
    assert 'card:p3' in [item['source'] for item in work.package['items']]
    section = compile_writer_briefing(work.package).split('## 三、', 1)[1].split('## 四、', 1)[0]
    assert '人物「老江」' in section and '人物「周伯」' not in section


def test_legacy_cast_and_new_scene_specific_performers():
    assert scene_performer_refs({'pov': 'p1', 'characters': ['p1', 'p2']}) == {'p1', 'p2'}
    assert scene_performer_refs({
        'pov': 'p1', 'characters': ['p1', 'offscreen'],
        'cast_stakes_and_cognition': [{'char_id': 'p2'}],
        'chapter_script': [{'present_cast_ids': ['new_witness']}],
        'transient_l3_cast': [{'name': '路过的医生'}],
        'scene_attitude_plan': [{'actor': '新来客', 'target': 'p2'}],
    }) == {'p1', 'p2', 'new_witness', '路过的医生', '新来客'}


def test_unbound_attitude_shift_needs_current_scene_evidence():
    card = next(c for c in GENRE_ATTITUDE_SEEDS if c['id'] == 'att_seed_xianxia_retract_qi')
    conn = _make_memory_atlas_conn()
    try:
        upsert_attitude_card(conn, {**card, 'status': 'approved', 'source_kind': 'reverse_extracted'})
        scene = {'title': '【仙侠】药棚', 'chapter_payoff': '破境',
                 'chapter_script': [{'action_and_drama_flow': '他撤掉元气引导，包好伤口。'}]}
        chars = [{'body': {'name': '阿林', 'cognitive_ceiling': '有朝一日要识出剑意，学会威压'}}]
        args = dict(genre_ids=['GENRE_XUANHUAN'], char_cards=chars, limit_base=0, limit_shift=1)
        assert select_attitudes_for_scene(conn, scene_body=scene, **args) == []
        scene['chapter_script'] = [{'action_and_drama_flow': '值守弟子认出真传令符，敛了威压，把剑收入鞘中。',
                                   'dialogue_subtext_anchors': '刚才喊小子的那人躬身改称道友。'}]
        assert [c['id'] for c in select_attitudes_for_scene(conn, scene_body=scene, **args)] == [card['id']]
    finally:
        conn.close()
