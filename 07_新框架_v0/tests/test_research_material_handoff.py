"""Protect original work between generation, normalization and reader-facing input."""
from nw.context.stage_briefings import _render_reference_block
from nw.major_event_specs import collect_known_story_entities, normalize_book_major_events
from nw.outline_refinement import render_chapter_outline_for_fine_script, render_volume_slots_for_batch
from nw.substep_pipeline import card_method_reference, normalize_volume_outline
from nw.workflow_v2 import _normalize_sub_arcs
from nw.story_extract import _compact_delta_context
from nw.genre_kb_bridge import build_step_genre_kb_packet
from nw.substep_pipeline import compile_sub3a_briefing


def test_specific_application_overrides_generic_reference():
    key = '42.5_余波链'
    note = '选择对后面真有影响的结果。'
    lines = _render_reference_block({'step_materials': [
        {'key': key, 'excerpt': '不该重复的旧说明', 'use_for': note},
        {'key': key, 'excerpt': '错误的重复说明'},
    ]})
    text = '\n'.join(lines)
    assert text.count(note) == 1 and '重复' not in text


def test_volume_can_use_an_offstage_actor_or_an_already_established_thread():
    from nw.substep_pipeline import validate_sub3a_volume_story
    known = collect_known_story_entities(
        character_cards=[{'name': '张云'}],
        book_major_events=[{'participants_and_factions': '齐明、罗娟、协会', 'arena_location': '东港、码头'}],
        book_sub_arcs=[{'id': 'S2', 'title': '谁能开价'}],
    )
    assert {'张云', '齐明', '罗娟', '东港', '谁能开价'} <= known
    validate_sub3a_volume_story({'title': '借船', 'turn': '改走陆路', 'sub_arcs': [
        {'id': 'S2', 'title': '谁能开价', 'closure_static_changes': '提前收船。'},
        {'title': '修堤', 'source_and_cast': '罗娟牵头', 'closure_static_changes': '沿岸封路。'},
    ]}, known_entities=known)


def test_selected_combination_uses_the_book_instead_of_unrelated_genre_plot_templates():
    label = '都市 + 重生 + 高武 › 升级流 / 天赋觉醒'
    profile = {'label': label, 'main_type': '都市', 'sub_types': ['重生', '高武']}
    for tag in ('2A', '2B', '2C', '3A', '3B', '3C'):
        packet = build_step_genre_kb_packet(None, 'story_cards' if tag.startswith('2') else 'volume_outline',
                                            ['GENRE_DUSHI', 'GENRE_XUANHUAN'], combo_profile=profile, substep=tag,
                                            use_book_selection=True)
        assert '商业合同' not in packet['prompt_block']
        assert '资本处境' not in packet['prompt_block']
    text = compile_sub3a_briefing({'volume_index': 1, 'project_card_reference': {'card': {'combo_profile': profile}},
                                  'book_outline': {'combo_design_blueprint': '重打实际输过的仗。'}})
    assert '重打实际输过的仗' in text
    assert '第一桶金' not in text and '副本探索' not in text and '3–8 章' not in text


def test_card_method_preserves_author_and_references_without_preset_plot_ratios():
    spec = {'custom_notes': '两人曾经是同事。' * 50, 'dimensions': {'supporting_roster': '最少十人'},
            'fingerprints': [{'techniques': ['用过去的往来体现熟识程度。']}],
            'anti_drift_redlines': ['配角推动40%的转折']}
    assert card_method_reference(spec) == '作者补充\n' + spec['custom_notes'] + '\n用过去的往来体现熟识程度。'
    assert not card_method_reference({**spec, 'enabled': False})


def test_extract_uses_current_milestones_and_arc_ids_without_planned_outcomes():
    arcs = [{'id': f'S{i}', 'status': 'active', 'closure_static_changes': '计划结局'} for i in range(10)]
    milestones = [{'stage': '手术恢复中', 'status': 'active'}, {'stage': '计划复出', 'status': 'planned'}]
    context = {'settings': [
        {'kind': 'volume', 'card_id': 'vol', 'body': {'sub_arcs': arcs, 'ending_shift': '计划夺冠'}},
        {'kind': 'character', 'card_id': 'c', 'body': {'name': '齐芳', 'arc_milestones': milestones}},
    ]}
    compact = _compact_delta_context(context, draft_text='齐芳已办出院。', chapter_index=1,
                                     chapter_title='', scene_card_id=None)
    volume, person = [s['body'] for s in compact['settings']]
    assert volume['sub_arcs'][-1]['id'] == 'S9'
    assert person['arc_milestones'] == milestones[:1]
    assert '计划' not in str(compact)
    assert '计划' in str(context)


def test_long_plot_and_arc_assignments_retain_their_independent_endings():
    body = '从旧港开始。' * 150 + '最后一艘船回来了。'
    events = [{'event_index': f'e{i}', 'event_title': str(i),
               'trigger_choice_and_turn': body, 'feeds_into_finale_chip': body} for i in range(10)]
    assert normalize_book_major_events(events) == events
    arcs = [{'id': f's{i}', 'title': str(i), 'concrete_steps': body} for i in range(10)]
    assert _normalize_sub_arcs(arcs) == arcs
    slot = {'chapter_index': 5, 'plot_mission': body, 'exit_shift': '结清夜班工钱',
            'sub_arc_ids': ['S7', 'S9'], 'subplot_step': '夜航线恢复'}
    txt = render_volume_slots_for_batch({'chapter_slots': [slot]}, start_chapter=5, end_chapter=5)
    for term in (body, 'S7', 'S9', '夜航线恢复', '结清夜班工钱'):
        assert term in txt


def test_chapter_paragraph_and_distinct_event_details_reach_fine_outline():
    paragraph = '这个选择改变了后面的安排。' * 180 + '原稿最后一句。'
    chain = [{'who_and_where': '旧港', 'action_and_response': f'经过{i}。' + '改用备用船。' * 68,
              'static_change': f'第{i}艘离港。'} for i in range(1, 9)]
    chapter = {'chapter_index': 1, 'event_progression': paragraph,
               'event_chain': chain, 'chapter_gain_or_shift': '补齐。' * 201 + '盈余归还。'}
    raw = normalize_volume_outline({'detailed_chapters': [chapter]})['detailed_chapters'][0]
    txt = render_chapter_outline_for_fine_script(raw)
    assert paragraph in txt and '盈余归还。' in txt
    for row in chain:
        assert row['action_and_response'] in txt and row['static_change'] in txt
