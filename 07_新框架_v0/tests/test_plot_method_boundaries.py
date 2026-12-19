"""Check the actual chapter guidance alongside each selected planning method."""
import pytest

from nw.atomic_trope_playbooks import TROPE_PLAYBOOKS, TROPE_WRITING_CRAFT
from nw.book_methods import DEVELOPMENT
from nw.plot_pacing_specs import format_bagu_step_guidance
from nw.studio.combo_playbooks import format_playbook_for_step
from nw.studio.plot_materials import combination_plot_method
from nw.substep_pipeline import (
    compile_sub3a_briefing, compile_sub3b_briefing, compile_sub3c_rolling_briefing,
)


@pytest.mark.parametrize('stage', ['3A', '3B', '3C', '4A', '4B'])
def test_planning_keeps_selected_trope_without_forwarding_prose_or_a_stock_plot(stage):
    for tid, trope in TROPE_PLAYBOOKS.items():
        profile = {'main_type': 'AT_DUSHI', 'tropes': [tid]}
        method = combination_plot_method(profile, stage)
        assert trope['name'] in method
        assert TROPE_WRITING_CRAFT[tid] not in method
        assert trope['core_loop'] not in method
    assert not combination_plot_method(profile, '5B')


@pytest.mark.parametrize('growth', ['TR_SHENGJI', 'TR_GOUDAO'])
def test_volume_and_both_chapter_compilers_keep_growth_in_assigned_events(growth):
    profile = {'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU'], 'tropes': [growth, 'TR_XUEYUAN']}
    playbook = {'combo_id': 'campus', 'product_dna': {'selection': profile}}
    assignment = '校队取消合练，选手靠旧测力记录找出独练时承重不足的原因。'
    volume = {'chapter_splits': [{'chapter_index': 96, 'mission': assignment}]}
    for stage in ('3A', '3B', '3C'):
        data = {
            'project_card_reference': {'card': {'combo_profile': profile}},
            'combo_playbook_guidance': format_playbook_for_step(playbook, 'volume_outline', substep=stage),
            'volume_index': 2, 'start_chapter': 96, 'end_chapter': 96,
        }
        if stage == '3A':
            text = compile_sub3a_briefing(data)
        elif stage == '3B':
            text = compile_sub3b_briefing(data, volume)
        else:
            text = compile_sub3c_rolling_briefing({**data, **volume})
        guide = format_bagu_step_guidance(data, 'volume_outline', stage)
        assert guide and guide in text
        assert DEVELOPMENT['TR_XUEYUAN'] in text
        assert TROPE_WRITING_CRAFT['TR_XUEYUAN'] not in text
        assert all(word not in guide for word in ('前三章', '藏锋观察', '藏拙观察', '→'))
        if stage == '3A':
            assert all(word in guide for word in ('转折', '收场', '篇幅'))
        else:
            assert assignment in text
            assert '本章' in guide and '分到' in guide
