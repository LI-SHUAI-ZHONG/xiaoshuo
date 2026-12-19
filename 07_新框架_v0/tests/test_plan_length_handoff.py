"""Book length decisions in the compiled briefs, chapter writer and completion checks."""
from copy import deepcopy

import pytest

from nw.book_design import stage_delivery_issues
from nw.book_methods import outline_reading
from nw.length_settings import (
    WORD_TIERS, book_word_range, format_length_preferences, resolve_chapter_word_budget, volume_length_hint,
)
from nw.narrative_paradigms import get_explicit_material_specs
from nw.studio.combo_playbooks import resolve_runtime_combo_playbook
from nw.studio.production_length import verify_finish_length
from nw.substep_pipeline import (
    compile_sub1b_briefing, compile_sub3a_briefing, compile_sub3b_briefing, compile_sub3c_rolling_briefing,
)
from nw.workflow_v2 import _target_words_hint


@pytest.mark.parametrize('target', WORD_TIERS)
def test_tier_estimate_matches_writer_and_completed_manuscript(target):
    length = dict(length_mode='tiered', target_words=target)
    before = deepcopy(length)
    budget = resolve_chapter_word_budget({'length_preferences': length})
    assert budget['target_min'] == budget['min_words'] == 2000
    assert budget['target_max'] == budget['max_words'] == 2500
    assert _target_words_hint(length, parsed_hint='旧版 2800 字') == budget['label']
    low, high = book_word_range(target)
    for words in (budget['target_min'], budget['avg_words'], budget['target_max']):
        count = round(target / words)
        verify_finish_length(dict(length_mode='tiered', minimum_words=low, maximum_words=high,
                                  accepted_words=count * words,
                                  chapters=[dict(index=i + 1, accepted_words=words) for i in range(count)]))
    form = format_length_preferences(length, estimate_chapters=True)
    assert f'{target // 2500}–{target // 2000} 章' in form
    assert length == before


def test_keep_author_estimate_with_custom_word_targets_and_old_aliases():
    custom = {'chapter_count': 280, 'volume_count': 2, 'target_words': 840000,
              'word_tolerance_pct': 10, 'chapter_target_words': 3000}
    book = {'volume_roadmap': [{'volume_index': 1, 'chapter_span': '第1–130章'},
                               {'volume_index': 2, 'chapter_span': '第131章至第280章'}]}
    base = {'project_card_reference': {'card': {'length_preferences': custom}},
            'volume_index': 2, 'start_chapter': 131, 'end_chapter': 131}
    scope = volume_length_hint(book, 2)
    batch = {**base, 'volume_length_hint': scope}
    text = compile_sub1b_briefing(base)
    calls = [compile_sub3a_briefing({**base, 'book_outline': book}),
             compile_sub3b_briefing(batch, {}), compile_sub3c_rolling_briefing(batch)]
    for brief in [text, *calls]:
        for term in ('840,000', '280 章', '2 卷', '3000 字', '10%'):
            assert term in brief
        assert '2,000–2,500' not in brief
    for brief in calls:
        assert '150 章' in brief
    assert '第 131–280 章' in scope and '第 1–130 章' not in scope
    assert resolve_chapter_word_budget(custom)['avg_words'] == 3000
    assert '7 节' in format_length_preferences(dict(target_chapters=7, length_mode='micro_short'))
    assert '2,000–2,500' not in format_length_preferences(dict(length_mode='micro_short'), estimate_chapters=True)


def test_without_project_reference_keep_old_wizard_count_and_author_word_target():
    prefs = dict(target_chapters=60, target_words=180000)
    packet = dict(wizard_preferences=prefs, volume_index=1, start_chapter=1, end_chapter=8)
    briefs = [compile_sub1b_briefing(packet), compile_sub3a_briefing(packet),
              compile_sub3b_briefing(packet, {}), compile_sub3c_rolling_briefing(packet)]
    for brief in briefs:
        assert '180,000 字' in brief and '60 章' in brief
    assert 'chapter_count' not in prefs
    target = dict(chapter_target_words=3200)
    assert _target_words_hint(target) == _target_words_hint(target, parsed_hint='旧版 2100 字')
    assert '3200 字' in _target_words_hint(target)


def test_length_method_uses_selected_124_2_guidance_without_importing_legacy_quotas():
    use = next(note for key, note in get_explicit_material_specs('1B') if key == '124.2_')
    packet = dict(step_materials=[dict(key='124.2_按篇幅划分', use_for=use, excerpt='旧比例强行规定每卷长度')],
                  project_card_reference={'card': {'length_preferences': {'length_mode': 'tiered',
                                                                            'target_words': 300000}}})
    refs = '\n'.join(outline_reading(packet))
    assert use in refs and '旧比例' not in refs
    compiled = compile_sub1b_briefing(packet)
    assert use in compiled and '120–150 章' in compiled
    assert '旧比例' not in compiled


def test_approved_plan_follows_automatic_length_choice_without_future_material():
    book = {'length_plan': {'target_words': 500000, 'chapter_count': 216, 'reason': '未来的身份秘密'},
            'volume_roadmap': [{'volume_index': 1, 'chapter_span': '1—38章', 'story': '本卷内容'},
                               {'volume_index': 2, 'chapter_span': '39至80章', 'story': '下一卷真相'}]}
    hint = volume_length_hint(book, 1)
    assert '500,000' in hint and '216 章' in hint and '38 章' in hint
    assert '未来的身份秘密' not in hint and '下一卷真相' not in hint and '80 章' not in hint
    assert volume_length_hint({}, 1) == ''


def test_legacy_approved_custom_plan_does_not_get_tier_limits():
    plan = dict(target_words=160000, chapter_count=80, reason='全书规模')
    book = dict(length_plan=plan)
    for text in [volume_length_hint(book, 1), compile_sub3a_briefing(dict(book_outline=book, volume_index=1))]:
        assert '160,000 字' in text and '80 章' in text
        assert '字档' not in text and '2,000–2,500' not in text
    assert '120–150 章' in volume_length_hint(dict(length_plan={'target_words': 300000}), 1)


@pytest.mark.parametrize('ranges,invalid', [
    (['1–12', '12–30'], True),
    (['1–12', '14–30'], True),
    (['1–12', '30–13'], True),
    (['第1—12章', '第13章至第30章'], False),
    (['约12章', '第20章至30章'], False),
    ([None, None], False),
])
def test_only_validate_declared_global_ranges(ranges, invalid):
    outline = dict(story_segments=[dict(story='旧账清结', volume_indices=[1, 2])],
                   volume_roadmap=[dict(volume_index=i, chapter_span=span) for i, span in enumerate(ranges, 1)])
    issues = stage_delivery_issues(outline)
    assert bool(issues) is invalid
    if invalid:
        assert 'chapter_span' in issues[0]


def test_frozen_playbook_uses_current_tier_without_rewriting_saved_design():
    card = dict(combo_profile=dict(id='male:AT_XUANHUAN', main_type='AT_XUANHUAN', channel='male'),
                length_preferences=dict(target_words=300000))
    old = resolve_runtime_combo_playbook({'card': card})
    prior = deepcopy(old)
    active = resolve_runtime_combo_playbook({'card': {**card, 'combo_playbook': old}},
                                           {'length_mode': 'tiered', 'target_words': 300000})
    matrix = active['product_dna']['scale_and_pacing_matrix']
    assert matrix['estimated_chapters'] == '约 120–150 章'
    assert matrix['chapter_word_budget'] == '2,000–2,500 字'
    assert old == prior
