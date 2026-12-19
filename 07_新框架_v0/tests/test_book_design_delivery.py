"""Offline regression of author decisions, older field names, and new handoffs."""
import pytest
import six_step_fixture

from nw.book_design import design_values
from nw.book_proposal import validate_proposal
from nw.project_card import project_card_reference
from nw.project_intent import _saved_combo_choices
from nw.studio.combo_playbooks import LEGACY_MARTIAL_FORMULA
from nw.substep_pipeline import (
    check_book_outline_substance, compile_sub1b_briefing, compile_sub2a_briefing, format_contract_for_sub1b,
    merge_book_outline_with_contract, validate_sub1a_contract, validate_sub1a_design,
    validate_sub2a_world,
)
from six_step_fixture import DesktopBook, RecordingModel
from test_studio_outline_chain import CONTRACT, OUTLINE, SELECTED, _outline_book


def test_proposal_mentions_each_selected_trope_and_has_real_sections():
    names = ('鉴宝流', '逆袭流')
    validate_proposal(SELECTED, trope_names=names)
    with pytest.raises(ValueError, match='逆袭'):
        validate_proposal(SELECTED.replace('逆袭聚焦', '成长聚焦'), trope_names=names)
    with pytest.raises(ValueError, match='核心构想'):
        validate_proposal(SELECTED.replace('瓷器旧伤里的独家记忆，残缺之物也有完整的身世。', '待补'))


def test_legacy_template_default_is_not_author_intent():
    card = {'product_dna': {'core_payoff_formula': LEGACY_MARTIAL_FORMULA}, 'saved': True}
    assert _saved_combo_choices({}, {}, card) == []
    card['product_dna']['core_payoff_formula'] = '对残瓷身世的重新判断改变许安的处境'
    assert card['product_dna']['core_payoff_formula'] in _saved_combo_choices({}, {}, card)[0]


def test_worked_case_does_not_suppress_the_selected_plot_method():
    prompt = compile_sub1b_briefing({
        'substep_1a_contract': CONTRACT,
        'deconstruct_method_references': [{'title': '例', 'excerpt': '村民修桥只为保住自己的渡口。'}],
        'step_materials': [{'key': '122.1_推进动力分类', 'excerpt': '旁人的抉择会改变主角的机会。 写作规则：每章叠两种。'}],
    })
    assert '保住自己的渡口' in prompt and '旁人的抉择' in prompt and '每章叠两种' not in prompt


def test_unsplit_story_keeps_design_aliases_and_full_nested_limits(tmp_path, monkeypatch):
    tool = {'name': '听器', 'text': '触碰器物能听到一段往事。' * 60, 'limit': '只有第一位主人能听见', 'uses': 2}
    draft = {**CONTRACT, **OUTLINE, 'system_and_cheat_design': tool}
    draft['mainline'] = draft.pop('story_drive_mode')
    draft['core_selling_points'] = [draft.pop('core_selling_point')]
    book = _outline_book(tmp_path, monkeypatch, [SELECTED, draft])
    original_config = six_step_fixture.desktop_config

    def combined(workspace):
        config = original_config(workspace)
        object.__setattr__(config, 'substeps_mode', 'off')
        return config

    monkeypatch.setattr(six_step_fixture, 'desktop_config', combined)
    book.confirm_card()
    result = book.choose_direction()
    assert result['job']['step'] == 'sixstep:book_outline:confirm', result.get('reason')
    assert len(book.model.calls) == 2
    book.reopen()
    saved = book.cards()['book_outline']['body']
    assert saved['project_proposal'] == SELECTED
    assert saved['story_drive_mode'] == CONTRACT['story_drive_mode']
    assert CONTRACT['core_selling_point'] in saved['core_selling_point']
    assert tool['limit'] in saved['golden_finger'] and 'uses：2' in saved['golden_finger']


@pytest.mark.parametrize('field', ['story_drive_mode', 'protagonist_daily_life_base', 'protagonist_payoff_dna'])
def test_legacy_contract_remains_readable_but_new_design_needs_a_basis(field):
    draft = {**CONTRACT, field: '待定'}
    validate_sub1a_contract(draft)
    with pytest.raises(ValueError, match=field):
        validate_sub1a_design(draft)


@pytest.mark.parametrize('power', [None, '无金手指', '有系统', {'name': '鉴瓷系统'}])
def test_only_require_power_when_selected_and_reject_name_only(power):
    validate_sub1a_design(CONTRACT)
    with pytest.raises(ValueError, match='golden_finger'):
        validate_sub1a_design({**CONTRACT, 'golden_finger': power},
                              reference={'card': {'combo_profile': {'main_type': 'AT_XITONG'}}})
    with pytest.raises(ValueError, match='作者已定'):
        validate_sub1a_design({**CONTRACT, 'golden_finger': '触碰器物能听到上任主人的声音'},
                              reference={'author_constraints': '无金手指'})


def test_special_tool_history_and_author_constraints_are_not_cut_off(tmp_path):
    limit = '只能知道最后一次修补经过，无法断定所有权。'
    hint = '听见器物记忆。' + '原主可以拒绝透露记忆。' * 60 + limit
    book = DesktopBook(tmp_path, RecordingModel([]))
    book.create(golden_finger_hint=hint)
    with book.open() as store:
        reference = project_card_reference(store)
    assert reference['card']['golden_finger_hint'] == hint
    design = {**CONTRACT, 'golden_finger_core': {'name': '听瓷', 'text': hint, 'limit': '一天一次'}}
    design['mainline'] = design.pop('story_drive_mode')
    design['core_selling_points'] = [design.pop('core_selling_point')]
    validate_sub1a_design(design, reference=reference)
    assert 'golden_finger' not in design and design_values(design)['golden_finger']['text'] == hint
    assert limit in format_contract_for_sub1b(design)
    merged = merge_book_outline_with_contract(design, {**OUTLINE, 'golden_finger': '任意鉴定'})
    assert limit in merged['golden_finger'] and '任意鉴定' not in merged['golden_finger']
    assert merged['story_drive_mode'] == CONTRACT['story_drive_mode']
    assert CONTRACT['core_selling_point'] in merged['core_selling_point']
    issues = check_book_outline_substance(merged, require_handoff=True, complete=True, reference=reference)
    assert any('golden_finger_tree' in issue for issue in issues)
    merged['golden_finger_tree'] = '能力始终只能听到一次修补经过，失主身份须另查。'
    merged['project_proposal'] = SELECTED
    existing = [{'kind': 'world', 'body': {'title': f'窑口{i}', 'rule': f'窑口第{i}版押单'}} for i in range(11)]
    world = compile_sub2a_briefing({'book_outline': merged, 'existing_cards': existing,
                                  'combo_playbook_guidance': '以旧窑口来历辨器。'})
    for item in (SELECTED, limit, CONTRACT['reader_promise'], CONTRACT['story_drive_mode'], '窑口第10版押单'):
        assert item in world


def test_new_story_requests_a_decision_before_saving_but_old_stories_still_load(tmp_path, monkeypatch):
    draft = dict(OUTLINE)
    del draft['choice']
    merged = merge_book_outline_with_contract(CONTRACT, draft)
    assert not check_book_outline_substance(merged, require_handoff=True)
    book = _outline_book(tmp_path, monkeypatch, [SELECTED, CONTRACT, draft, OUTLINE])
    book.confirm_card()
    result = book.choose_direction()
    assert result['job']['step'] == 'sixstep:book_outline:confirm', result.get('reason')
    prompt = book.model.calls[-1][-1]['content']
    assert 'choice' in prompt and OUTLINE['text'] in prompt
    assert book.cards()['book_outline']['body']['choice'] == OUTLINE['choice']


def test_world_can_include_a_visual_card_but_needs_a_decision_basis():
    visual = {'title': '清仓前的旧货市场', 'scene_visuals': '蓝布棚连成一片。'}
    with pytest.raises(ValueError, match='world_cards'):
        validate_sub2a_world({'character_cards': [{'title': '老周', 'text': '窑主'}]})
    with pytest.raises(ValueError, match='规则'):
        validate_sub2a_world({'world_cards': [visual]})
    validate_sub2a_world({'world_cards': [visual]}, complete=False)
    pair = {'world_rules': [visual, {'title': '寄卖票据', 'rule': '原主凭寄卖单可以中止交易。'}]}
    validate_sub2a_world(pair)
    assert len(pair['world_cards']) == 2
