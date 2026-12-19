"""Read the actual selected combination and chapter references, without a production book."""
import json
from copy import deepcopy

import pytest

from nw.context.stage_briefings import (
    _render_book_outline_prose, _render_reference_block, compile_plan_briefing, format_project_card_prose,
)
from nw.genre_kb_bridge import build_step_genre_kb_packet, resolve_precise_genre_ids
from nw.narrative_paradigms import get_explicit_material_specs
from nw.operational_cards import load_operational_cards
from nw.skill_loader import resolve_genre_skills
from nw.story_material_selection import select_story_materials
from nw.studio.combo_playbooks import (
    LEGACY_MARTIAL_FORMULA, compile_product_dna, format_playbook_for_step, freeze_playbook_snapshot,
    resolve_runtime_combo_playbook,
)
from nw.studio.plot_materials import combination_plot_method
from nw.substep_pipeline import (
    compile_sub2a_briefing, compile_sub2b_briefing, compile_sub2c_briefing,
    compile_sub3a_briefing, compile_sub3b_briefing, compile_sub3c_rolling_briefing,
    compile_sub4a_briefing, compile_sub4b_briefing,
)


def _profile(*tropes):
    return dict(channel='male', main_type='AT_DUSHI', sub_types=['AT_GAOWU'], tropes=list(tropes))


def _brief(stage, *tropes):
    combo = _profile(*tropes)
    reference = {'card': {'combo_profile': combo, 'author_constraints': '没有系统，也没有宗门。'}}
    pb = resolve_runtime_combo_playbook(reference)
    step = {'2': 'story_cards', '3': 'volume_outline', '4': 'chapter_card'}[stage[0]]
    guide = format_playbook_for_step(pb, step, substep=stage)
    kb = build_step_genre_kb_packet(None, step, ['GENRE_DUSHI', 'GENRE_XUANHUAN'],
                                    combo_profile=combo, substep=stage)
    assert 'GENRE_XUANHUAN' not in kb['resolved_genre_ids']
    return select_story_materials({
        'volume_index': 1, 'chapter_index': 1,
        'project_card_reference': reference, 'genre_scope': {'arc_pattern': '旧模板'},
        'combo_playbook_guidance': guide, 'genre_kb_guidance': kb['prompt_block'],
        'step_materials': [{'key': k, 'use_for': app, 'excerpt': '每章至少制造一件不可逆变化'}
                           for k, app in get_explicit_material_specs(stage)],
    }, stage, profile=combo, constraints=reference['card']['author_constraints'])


@pytest.mark.parametrize('stage', ['3A', '3B', '3C', '4A', '4B'])
def test_choices_change_the_actual_method_and_leave_room_for_real_events(stage):
    a = _brief(stage, 'TR_NIXI', 'TR_SHENGJI')
    b = _brief(stage, 'TR_TIANFU', 'TR_SHENGJI')
    c = _brief(stage, 'TR_TIANFU', 'TR_MAJIA')
    for data in (a, b, c):
        assert 'genre_scope' not in data
        assert len(data.get('step_materials', [])) <= 3
        combined = data['combo_playbook_guidance'] + data['genre_kb_guidance'] + str(data.get('step_materials'))
        assert all(w not in combined for w in ('系统', '宗门', '玄幻', '每章至少', '不可逆', '轮换'))
    assert '原先的本事' in a['combo_playbook_guidance'] if stage == '3A' else '前后的应对' in a['combo_playbook_guidance']
    assert '用法' in b['combo_playbook_guidance'] and '身份' not in b['combo_playbook_guidance']
    assert '用法' in c['combo_playbook_guidance'] and '身份' in c['combo_playbook_guidance']
    c['current_detailed_chapter'] = {'event_progression': '小任在码头认出失散的妹妹。'}
    compiled = {'3A': compile_sub3a_briefing, '3B': lambda d: compile_sub3b_briefing(d, {}),
                '3C': compile_sub3c_rolling_briefing, '4A': compile_sub4a_briefing,
                '4B': compile_sub4b_briefing}[stage](c)
    assert '用法' in compiled and '身份' in compiled
    assert not any(t in compiled for t in ('宗门长老', '系统触发', '每章须交付', '走足三拍'))


@pytest.mark.parametrize('stage', ['2A', '2B', '2C'])
def test_existing_fantasy_examples_do_not_override_an_urban_book(stage):
    profile = _profile('TR_NIXI', 'TR_SHENGJI')
    ref = _brief(stage, *profile['tropes'])
    raw = {**ref, 'craft_world_spec': {'prompt_block': '宗门戒律\n- 作者补充：沿用原案'},
           'craft_cast_spec': {'prompt_block': '宗族破局与强敌环伺型'},
           'character_atlas_references': [{'id': 'modern', 'self_tier': '学员'}, {'id': 'stale', 'self_tier': '宗门长老'}],
           'corpus_method_references': [{'key': 'old', 'excerpt': '系统发奖励'}]}
    old = deepcopy(raw)
    out = select_story_materials(raw, stage, profile=profile, constraints='没有系统，也没有宗门。')
    assert raw == old
    assert out['character_atlas_references'] == [raw['character_atlas_references'][0]]
    assert '作者补充' in out['craft_world_spec']['prompt_block']
    assert '没有系统，也没有宗门' in format_project_card_prose(out['project_card_reference'])
    snapshot = json.dumps({k: v for k, v in out.items() if k != 'project_card_reference'}, ensure_ascii=False)
    assert all(t not in snapshot for t in ('系统', '宗门', '宗族破局'))
    compiled = {'2A': compile_sub2a_briefing, '2B': lambda d: compile_sub2b_briefing(d, []),
                '2C': lambda d: compile_sub2c_briefing(d, [], [])}[stage](out)
    assert all(t not in compiled for t in ('宗门长老', '宗门戒律', '系统触发', '系统发奖励'))
    assert '建卡参考' in compiled


def test_matching_skill_aliases_and_explicit_system_still_available():
    profile = _profile('TR_TIANFU', 'TR_MAJIA')
    assert resolve_genre_skills(combo_profile=profile, brief_text='没有宗门') == ('urban_superpower', ())
    assert resolve_genre_skills(genre_ids=['GENRE_XIANDAI_YANQING'])[0] == 'modern_romance'
    assert resolve_genre_skills(genre_ids=['GENRE_DIANJING'])[0] == 'scifi_game_esports'
    assert resolve_precise_genre_ids(brief_text='都市高武。没有系统，也没有宗门。') == ['GENRE_DUSHI']
    profile = _profile('TR_XITONG')
    dna, _ = compile_product_dna(profile)
    frozen = freeze_playbook_snapshot({'combo_id': 'sample', 'product_dna': dna})
    assert '系统' in format_playbook_for_step(frozen, 'chapter_card', substep='4B')


def test_legacy_default_is_not_an_author_choice_and_custom_formula_remains():
    raw = {'card': {'combo_profile': _profile('TR_TIANFU', 'TR_MAJIA'),
                    'combo_playbook': {'combo_id': 'selected', 'version': 2, 'locked': True,
                                       'product_dna': {'core_payoff_formula': LEGACY_MARTIAL_FORMULA}}}}
    before = deepcopy(raw)
    restored = resolve_runtime_combo_playbook(raw)
    assert raw == before
    assert '系统' not in format_playbook_for_step(restored, 'chapter_card', substep='4B')
    assert LEGACY_MARTIAL_FORMULA not in format_project_card_prose(raw)
    raw['card']['combo_playbook']['product_dna']['core_payoff_formula'] = '曾被撤销的资格失而复得。'
    custom = resolve_runtime_combo_playbook(raw)
    assert '资格失而复得' in format_playbook_for_step(custom, 'volume_outline', substep='3A')


def test_world_and_secondary_genre_are_more_than_labels_and_book_design_is_preserved():
    selected = _profile('TR_NIXI')
    plain = {**selected, 'sub_types': []}
    mystery = {**plain, 'sub_types': ['AT_XUANYI']}
    immortal = {**plain, 'main_type': 'AT_XIANXIA'}
    def method(p):
        return combination_plot_method(p, '3A').split('\n')[1]
    assert '武力' in method(selected) and '武力' not in method(plain)
    assert '解释' in method(mystery) and '解释' not in method(plain)
    assert '求道' in method(immortal) and '求道' not in method(selected)
    text = '很长的书纲' * 300 + '末尾依据'
    assert '末尾依据' in '\n'.join(_render_book_outline_prose({'core_selling_point': text}, focus='story_cards'))
    brief = compile_plan_briefing('story_cards', {
        'brief': {'constraints': '很长的原案' * 300 + '原案尾部'},
        'book_outline': {'core_selling_point': text, 'project_proposal': '立项全文', 'reader_promise': '长期追读理由'},
    })
    for required in ('末尾依据', '原案尾部', '立项全文', '长期追读理由'):
        assert required in brief


def test_optional_plot_references_follow_approved_events_not_their_own_examples():
    payload = {
        'step_materials': [
            {'key': '41.6_多线并行结构', 'use_for': '例子里有暗线'},
            {'key': '124.2_按篇幅划分', 'use_for': '检查事件分量'},
            {'key': '113.2_叙事速度', 'use_for': '省略重复过程'},
            {'key': '现场证言', 'excerpt': '从目击者的所在位置检查证词。'},
        ],
        'corpus_method_references': [{'key': '旧案', 'excerpt': '比照前后说法。'}],
        'deconstruct_method_references': [{'key': '对照', 'excerpt': '区分猜测与所见。'}],
    }
    chosen = select_story_materials(payload, '3A', profile=None, context='小任看过现场证言，开始怀疑搭档。')
    assert [m['key'] for m in chosen['step_materials']] == ['现场证言', '124.2_按篇幅划分']
    assert chosen['corpus_method_references'] and chosen['deconstruct_method_references']
    parallel = select_story_materials(payload, '3A', profile=None, context='两条暗线在码头交汇。')
    assert parallel['step_materials'][0]['key'] == '41.6_多线并行结构'


def test_same_number_different_sources_and_soft_rendering():
    app = dict(get_explicit_material_specs('3B'))['122.8_推进单位：章节推进量']
    rows = [{'key': '122.8_推进单位：章节推进量', 'excerpt': '每章至少有两项变化', 'use_for': app},
            {'key': '122.8_推进与冲突的绑定', 'use_for': '已有阻力是否真的改变了人物计划？'}]
    rendered = '\n'.join(_render_reference_block({'step_materials': rows}))
    assert app in rendered and '已有阻力' in rendered
    assert '每章' not in rendered and '不可逆' not in rendered
    volume_cards = [c for c in load_operational_cards() if c['step'] == 'step3']
    assert len(volume_cards) == 7
    assert '紧戏必配' not in str(volume_cards) and '每章 `event_progression`' not in str(volume_cards)
