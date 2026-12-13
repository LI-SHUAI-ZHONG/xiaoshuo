import json

from nw.arc_engine import compile_chapter_repair_briefing, compile_reader_stress_test_briefing
from nw.context.stage_briefings import compile_plan_briefing
from nw.production_methods.sources import step_deconstruct_references
from nw.runtime_craft_knowledge import select_situational_craft
from nw.studio.character_atlas import select_attitudes_for_scene
from nw.studio.corpus_audit import upsert_craft_technique_card
from nw.studio.library import LibraryService
from nw.workflow_v2 import _current_chapter_action, _validate_chapter_card_4b
import pytest


def test_director_materials_match_this_event_even_in_an_adversarial_volume(tmp_path):
    library = LibraryService(tmp_path)
    with library.connect() as conn:
        upsert_craft_technique_card(
            conn, title='对价与成交', pattern_text='让出价、让步和抵押担保决定成交时机，最后落实双方实际接受的条件。',
            craft_dimension='diction_cadence', scene_slot='voice', target_steps=['chapter_card'],
            genre_tags=['GENRE_XUANHUAN'], combo_id='cm_test', source_kind='manual', source_id='goods',
        )
        conn.commit()
        caring = {'event_progression': '侄女替伯父送药，他指给她旧证的藏处。',
                  'character_dynamics': '老人先问她打算怎样面对质询，怕她一个人担风险。',
                  'chapter_gain_or_shift': '她知道旧证在哪里，伯父依旧保管。',
                  'offscreen_clock_tick': '商人趁夜谈判，反复出价讨还抵押。'}
        sale = {**caring, 'event_progression': '两位药商在柜台谈判药价，一方出价，另一方让步，押下货票成交。',
                'character_dynamics': '买卖双方谈清价码，承担各自议定的条件。'}
        for chapter, trading in ((caring, False), (sale, True)):
            action = _current_chapter_action(chapter)
            packs = select_situational_craft(context_text=action, stage_engine_id='SE_ANTAGONIST_DUEL',
                                             chapter_index=2)
            attitudes = select_attitudes_for_scene(conn, genre_ids=['GENRE_XUANHUAN'],
                                                   scene_body={'conflict': action}, char_cards=[])
            methods = step_deconstruct_references(tmp_path, 'chapter_card', ['GENRE_XUANHUAN'],
                                                  combo_id='cm_test', query_text=action)
            assert any(p['id'] == 'SIT_TENSE_CONFRONTATION' for p in packs) == trading
            assert any(c['id'] == 'att-transactional' for c in attitudes) == trading
            assert any('对价与成交' in m['key'] for m in methods) == trading
        brief = compile_plan_briefing('chapter_card', {'current_detailed_chapter': caring})
        assert caring['chapter_gain_or_shift'] in brief
        assert caring['character_dynamics'] in brief
        assert caring['offscreen_clock_tick'] in brief


def test_scene_event_alone_survives_validation_normalization_and_storage():
    from nw.cards import _body
    from nw.substep_pipeline import merge_chapter_card_substeps, normalize_chapter_card

    event = '她独自拆开退件，读到更正的门牌，决定改道。'
    card = {'chapter_script': [{'action_and_natural_turn': event}]}
    _validate_chapter_card_4b(card)
    director = {'pov': '她', 'characters': ['她'], 'knowledge_boundary': '寄件人仍未署名。'}
    merged = merge_chapter_card_substeps(director, card)
    assert merged == {**director, 'chapter_script': [{'scene_no': 1, 'action_and_natural_turn': event}]}
    assert normalize_chapter_card(merged) == merged
    saved = {'title':'改道', 'goal':'找到收件人', **merged}
    assert _body('chapter', saved)['chapter_script'] == merged['chapter_script']
    with pytest.raises(ValueError):
        _body('chapter', {'title':'改道', 'goal':'找到收件人', 'chapter_script':[{'scene_header':'街口'}]})
    for blank in ({}, {'pov':'她'}, {'chapter_script':[]}, {'chapter_script':[{}]},
                  {'chapter_script':[{'scene_header':'街口'}], 'state_delta_summary':['将有变化']}):
        with pytest.raises(ValueError):
            _validate_chapter_card_4b(blank)
    old = {'chapter_script':[{'action_and_drama_flow':event, 'dialogue_subtext_anchors':'寄件人没有落款。'}]}
    recovered = normalize_chapter_card(old)['chapter_script'][0]
    assert recovered['action_and_drama_flow'] == recovered['action_and_natural_turn'] == event
    assert recovered['dialogue_register_and_subtext'] == '寄件人没有落款。'
    _validate_chapter_card_4b(old)


def test_existing_bonds_do_not_receive_a_strangers_future_terms():
    source = {'chapter_index': 4, 'present_cast_ids': ['a', 'b'], 'event_progression': '师徒商量明天行程。',
              'character_dynamics': '师父见她独立，终于肯放手。'}
    cast = [{'id': 'a', 'name': '徒弟', 'asymmetric_relations': [
        {'target_name': '姐姐', 'true_attitude': '与姐姐另算股利'},
        {'target_name': '师父', 'shared_history': '师徒已同行五年'}]}, {'id':'b','name':'师父'}]
    raw = {'character_cards': cast, 'active_arc_brief': '跨卷商战筹码', 'book_outline': {'protagonist_payoff_dna':'外商的初见逢场作戏'}}
    local = compile_plan_briefing('chapter_card', {**raw, 'current_detailed_chapter': source})
    assert source['character_dynamics'] in local and '师徒已同行五年' in local
    for unrelated in ('与姐姐另算股利', '跨卷商战筹码', '外商的初见逢场作戏'):
        assert unrelated not in local
        assert unrelated in compile_plan_briefing('chapter_card', raw)


def test_director_cast_uses_named_participants_and_keeps_newcomers():
    from nw.workflow_v2 import _chapter_cast

    cards = [{'card_id':cid, 'body':{'name':name}} for cid, name in (('a','船主'), ('b','伙计'), ('c','税官'))]
    plan = {'pov':'船主', 'characters':['a', {'id':'b'}, 'd'],
            'character_initial_moods':{'税官':'城中等人'},
            'new_character_cards':[{'id':'d','name':'守桥人','role':'守桥','want':'停渡'}]}
    _, scene_cast, additions = _chapter_cast(plan, cards, 2)
    assert scene_cast == ['a', 'b', 'd']
    assert [cid for cid, _ in additions] == ['d']
    old = {'pov':'船主','character_initial_moods':{'伙计':'准备开船'}}
    assert _chapter_cast(old, cards, 2)[1] == ['a', 'b']


def test_title_fallback_preserves_custom_titles_and_scene_numbers():
    from nw.chapter_records import resolve_chapter_title

    assert resolve_chapter_title(None, 3, '失约') == '失约'
    assert resolve_chapter_title('第3章', 3, '失约') == '失约'
    assert resolve_chapter_title('第3章 · 场2', 3, '失约') == '失约 · 场2'
    assert resolve_chapter_title('后定的新标题', 3, '失约') == '后定的新标题'
    assert resolve_chapter_title('库房', 3, '失约') == '库房'
    assert resolve_chapter_title('', 3, None) == '第3章'


def test_named_changes_reach_the_canonical_card_without_cutting_the_last_fact():
    from nw.substep_pipeline import merge_chapter_card_substeps

    changes = {f'项目{i}': '前项待核。' * 50 + f'第{i}组仍未授权。' for i in range(8)}
    parsed = merge_chapter_card_substeps({}, {'state_delta_summary': changes})
    assert parsed['state_delta_summary'] == [f'{k}：{v}' for k, v in changes.items()]
    plain = merge_chapter_card_substeps({}, {'state_delta_summary': '收到了地址。'})
    assert plain['state_delta_summary'] == ['收到了地址。']
    blank = merge_chapter_card_substeps({}, {'state_delta_summary': {'尚未填写':''}})
    assert not blank.get('state_delta_summary')


def test_gate_and_repair_check_old_items_against_authority_without_unlocking_future_events():
    from nw.arc_engine import chapter_review_source_evidence

    source = {'id':'world_registry','permissions':'少于三年工龄不得参加年度竞选。',
              'rule':'孤岛船队约定次年冬季出发。'}
    fact = {'holder':'工人','predicate':'证件','claim':'fact','value':'胸卡印着保管站的半月标记。'}
    candidate = {'chapter_script':[{'action_and_natural_turn':'他看了年度竞选公示，再摸了摸胸卡上的半月标记。'}],
                 'lookahead_note':'孤岛船队约定次年冬季出发。','forbidden_spoiler_terms':['孤岛船队']}
    cast = [{'id':'worker','identity_and_appearance':'左颊有颗痣。'}, {'id':'absent','identity_and_appearance':'红发。'}]
    evidence = chapter_review_source_evidence(candidate, {'present_cast_ids':['worker']}, [source], [fact], '上章他收下胸卡。', cast)
    assert evidence['recorded_facts'][0]['holder'] == '工人'
    args = {'candidate_chapter_card':candidate, 'review_source_evidence':evidence, 'gate_report':{'verdict':'rework_plot'}}
    for compiler in (compile_reader_stress_test_briefing,compile_chapter_repair_briefing):
        brief = compiler(args)
        assert source['permissions'] in brief and fact['value'] in brief and '上章他收下胸卡。' in brief
        assert '左颊有颗痣。' in brief and '红发。' not in brief
    assert all(row['source'] != source['rule'] for row in evidence['world_rules'])


def test_editorial_feedback_only_enters_the_director_repair_and_usual_design_keeps_rule_checks():
    from nw.substep_pipeline import SUB4B_SYNOPSIS_ADDENDUM

    card = {'chapter_script':[{'action_and_natural_turn':'第一次换班发现新情况，次日值守照常。'}]}
    notes = '两个成稿在交接后又逐件报了一遍钥匙。'
    edited = compile_chapter_repair_briefing({'candidate_chapter_card':card, 'editorial_feedback':{'notes':notes}})
    assert notes in edited and '人工读稿' in edited and '本次设计审结果' not in edited
    source = {'card': '岗亭', 'field': 'permissions', 'source': '只有当值者可以领钥匙。'}
    ordinary = compile_reader_stress_test_briefing({'candidate_chapter_card':card, 'review_source_evidence':{'world_rules':[source]}})
    assert notes not in ordinary and source['source'] in ordinary
    assert 'action_and_natural_turn' in SUB4B_SYNOPSIS_ADDENDUM
    assert all(field not in SUB4B_SYNOPSIS_ADDENDUM for field in (
        'camera_direction', 'protagonist_inner_shift', 'key_plot_actions', 'cast_stakes_and_cognition',
    ))


def test_director_selects_decisive_quantities_without_a_running_inventory_or_duplicate_clock():
    from nw.fact_ledger import chapter_cursor_excerpt
    from nw.substep_pipeline import format_director_for_sub4b

    cursor = {'resources_and_inventory':'通行票2张、干粮三日、铜哨1枚',
              'countdowns':{'渡口验票':'还有半个时辰','秋收庆典':'还有三日'}}
    detail = {'event_progression':'三日后姐弟都要上船，渡口验票一人一张。姐姐决定用两张通行票带弟弟走。',
              'character_dynamics':'两人都选择离开。'}
    excerpt = chapter_cursor_excerpt(cursor, detail)
    assert excerpt['resources_and_inventory'] == '通行票2张' and excerpt['countdowns'] == {'渡口验票':'还有半个时辰'}
    assert '干粮三日' in cursor['resources_and_inventory'] and len(cursor['countdowns']) == 2
    design = compile_plan_briefing('chapter_card', {'world_cursor_in':cursor,'current_detailed_chapter':detail})
    handoff = format_director_for_sub4b({'world_cursor_in':cursor},detail)
    card = {'chapter_script':[{'action_and_natural_turn':'拿票上船。'}],'world_cursor_out':cursor,'surgical_upgrade':'清点未使用的旧库存'}
    args = {'candidate_chapter_card':card, 'approved_world_cursor_in':cursor, 'current_detailed_chapter':detail,
            'editorial_feedback':{'notes':'保留登船的选择。'}}
    for text in (design, handoff, compile_reader_stress_test_briefing(args), compile_chapter_repair_briefing(args)):
        assert '通行票2张' in text and '还有半个时辰' in text
        assert all(term not in text for term in ('秋收庆典','干粮三日','铜哨','清点未使用的旧库存'))
    later = {'event_progression':'待渡口起雾，姐弟吹响铜哨。'}
    assert chapter_cursor_excerpt(cursor, later)['resources_and_inventory'] == '铜哨1枚'


def test_reader_and_repair_receive_the_entire_script_and_the_original_chapter_scope():
    scenes = [{'scene_no': n, 'action_and_natural_turn': '他等车。' * 90 + f'第{n}场结尾：只听见脚步。',
               'dialogue_filter_result': {'speaker': '耳房主人', 'intent': f'第{n}场保留未答问题'}}
              for n in range(1, 8)]
    card = {'chapter_script': scenes, 'disclosure_order': ['视角只听见脚步，人数未明。']}
    detail = {'event_progression': '她听见巷口有脚步声。', 'chapter_hook': '另有三人已从巷口进门。'}
    report = {'verdict': 'rework_plot', 'reason': '请核对可知人数。'}
    payload = {'current_detailed_chapter': detail, 'candidate_chapter_card': card,
               'approved_world_cursor_in': {'keys': '只登记过一把钥匙'}, 'gate_report': report,
               'active_arc_brief': '下一章才发现的隐情'}
    gate = compile_reader_stress_test_briefing(payload)
    repair = compile_chapter_repair_briefing(payload)
    for text in (gate, repair):
        for sc in scenes:
            assert sc['action_and_natural_turn'] in text
            assert sc['dialogue_filter_result']['intent'] in text
        assert detail['event_progression'] in text and detail['chapter_hook'] in text
        assert card['disclosure_order'][0] in text and '只登记过一把钥匙' in text
        assert '下一章才发现的隐情' not in text
    assert repair.count(json.dumps(card, ensure_ascii=False)) == 1
    assert report['reason'] in repair

def test_director_and_gate_read_continuing_state_separately_from_a_new_event():
    from nw.arc_engine import should_rework_from_stress_test
    from nw.substep_pipeline import compile_sub4b_briefing

    event = '校长把钥匙交给代理馆长。'
    result = '代理馆长已取得馆门钥匙。'
    detail = {'event_progression': event, 'chapter_gain_or_shift': result}
    director = compile_sub4b_briefing({'current_detailed_chapter': detail})
    witnessed, handoff = director.split('## 下章接续')
    assert event in witnessed and result not in witnessed and result in handoff

    discovery = '代理馆长收拾抽屉时发现第二套钥匙，改口要求换锁。'
    card = {'chapter_script': [{'action_and_natural_turn': event}, {'action_and_natural_turn': discovery}],
            'world_cursor_out': {'summary': result}}
    gate = compile_reader_stress_test_briefing({'current_detailed_chapter': detail, 'candidate_chapter_card': card})
    assert event in gate and discovery in gate and result in gate.split('## 给下章接续的结果')[1]
    scores = dict(cast_authenticity=5, transition_and_turn=5, paradigm_fit_and_pacing=5, continuity_and_spoiler_guard=5)
    assert should_rework_from_stress_test({'verdict': 'rework_plot', 'scores': scores,
                                           'weaknesses': ['第二场重复颁发第一场已交付的钥匙，截断了告别。']})
    assert not should_rework_from_stress_test({'verdict': 'pass', 'scores': scores, 'weaknesses': []})


def test_planning_from_an_approved_event_keeps_the_story_and_author_pov_without_inventory():
    from nw.substep_pipeline import compile_sub4a_briefing, compile_sub4b_briefing

    chapter = {'title': '回乡', 'event_progression': '祖母请我带她回旧宅。', 'character_dynamics': '我这才知道她还认得路。',
               'chapter_gain_or_shift': '祖母决定留下。', 'chosen_craft': '用误会改变人物的选择'}
    package = {
        'current_detailed_chapter': chapter, 'chapter_index': 8,
        'project_card_reference': {'card': {'narrative_pov': {'person': 'first'}}},
        'world_cursor_in': {'resources_and_inventory': {'柜上备用锁': '五把'}},
        'deconstruct_method_references': [
            {'title': '用误会改变人物的选择', 'excerpt': '留着祖母自己要去的地方。'},
            {'title': '朝堂争权范例', 'excerpt': '挨次演出四位官员的反应。'},
        ],
    }
    pov = compile_sub4a_briefing(package)
    card = compile_sub4b_briefing(package)
    assert 'first' in pov
    assert chapter['event_progression'] in pov and chapter['character_dynamics'] in card
    chapter.update(locations=['渡口', '旧宅'], protagonist_active_task='陪祖母乘船回旧宅。',
                   narrative_speed_mix='返程从略，到家后慢写重逢。')
    card = compile_sub4b_briefing(package)
    assert all(text in card for text in ('渡口', '旧宅', chapter['protagonist_active_task'], chapter['narrative_speed_mix']))
    assert '陪祖母乘船回旧宅。' in compile_sub4a_briefing(package)
    del chapter['protagonist_active_task']
    chapter['protagonist_drive'] = '送祖母回家。'
    assert chapter['protagonist_drive'] in compile_sub4b_briefing(package)
    assert '柜上备用锁' not in pov + card
    assert '留着祖母自己要去的地方。' in card
    assert '挨次演出四位官员的反应。' not in card


def test_volume_accepts_chapter_events_and_old_routes_but_not_a_volume_summary_alone():
    from nw.substep_pipeline import validate_sub3b_volume_pacing

    validate_sub3b_volume_pacing({'detailed_chapters': [{'chapter_index': 8, 'event_progression': '祖母在渡口登船回乡。'}]})
    validate_sub3b_volume_pacing({'chapter_roadmap': ['第8章：祖母在渡口登船回乡。']})
    with pytest.raises(ValueError):
        validate_sub3b_volume_pacing({'chapter_outline_summary': '全卷写祖母还乡。'})
    with pytest.raises(ValueError):
        validate_sub3b_volume_pacing({'detailed_chapters': [{'chapter_index': 8, 'title': '返乡'}]})


def test_volume_supporting_cast_saves_without_inventing_a_personal_goal(tmp_path):
    from nw.cards import save_card, read_card
    from nw.store import Store
    from nw.workflow_v2 import _volume_cast_character

    with Store(tmp_path / 'book', create=True, test_mode=True, projects_root=tmp_path) as store:
        store.init_project('渡口故事')
        for i, (row, expected) in enumerate((
            ({'name': '晚娘', 'role': '摆渡人', 'story_connection': '替祖母送一封信。'},
             {'text': '替祖母送一封信。', 'story_function': '替祖母送一封信。'}),
            ({'name': '小满', 'own_errand': '找回被洪水冲走的木船。', 'first_appear_chapter': 3,
              'exit_condition': '水退后离开渡口。', 'surface_and_hidden': '自称不识水，曾任领航。'},
             {'want': '找回被洪水冲走的木船。', 'change_conditions': '水退后离开渡口。',
              'text': '自称不识水，曾任领航。', 'lifecycle_status': 'unintroduced'}),
        )):
            body = _volume_cast_character(row, 1)
            ref = save_card(store, {'card_id': f'cast_{i}', 'kind': 'character', 'origin': 'model', 'body': body}, None)
            saved = read_card(store, ref)['body']
            assert saved['character_tier'] == 'L2' and all(saved[k] == v for k, v in expected.items())
            assert ('want' in saved) == ('own_errand' in row)
            assert 'public_persona' not in saved


def test_same_ferry_location_only_needs_the_permit_when_the_chapter_uses_it():
    from nw.substep_pipeline import compile_sub4b_briefing, lookup_chapter_world_condition, normalize_volume_outline

    world = {'id': 'river', 'name': '青石渡口', 'permissions': '青石渡口只有持引者可以登船。',
             'travel_and_connections': '从渡口到南岸约半盏茶。', 'locations': '候船亭在乌桕树下。',
             'physics_and_power_engine': '逆流行船全凭纤力。', 'advancement_paths': '领航学徒须独掌一次满潮。',
             'resources': '青石渡口常备篙、缆绳、替换船桨。'}
    visit = {'current_detailed_chapter': {'event_progression': '祖母在青石渡口的茶棚等女儿，二人沿岸回家。'},
             'world_cards': [world]}
    trip = {'current_detailed_chapter': {'event_progression': '祖母打算从青石渡口搭船到对岸。', 'narrative_speed_mix': '船行从略。'},
            'world_cards': [world]}
    query = {'kb_query': '能过江吗？', 'world_card': 'river', 'field': 'permissions'}
    assert world['permissions'] not in compile_sub4b_briefing(visit)
    assert world['permissions'] not in compile_sub4b_briefing(trip)
    assert world['permissions'] in lookup_chapter_world_condition(trip, query)
    assert world['resources'] not in lookup_chapter_world_condition(trip, query)
    for field in ('travel_and_connections', 'locations', 'physics_and_power_engine', 'advancement_paths'):
        assert world[field] not in compile_sub4b_briefing(trip)
        answer = lookup_chapter_world_condition(trip, {**query, 'field': field})
        assert world[field] in answer and world['permissions'] not in answer
    assert world['permissions'] not in lookup_chapter_world_condition(trip, {**query, 'world_card': '别处的渡船'})
    trip['current_detailed_chapter']['event_conditions'] = '祖母已有准她渡河的通行引。'
    approved = normalize_volume_outline({'detailed_chapters': [trip['current_detailed_chapter']]})['detailed_chapters'][0]
    brief = compile_sub4b_briefing({**trip, 'current_detailed_chapter': approved})
    assert approved['event_conditions'] in brief and approved['narrative_speed_mix'] in brief
    assert world['resources'] not in brief
