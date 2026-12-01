"""Keep world formula text and its scope verifiable in the six-step flow."""

import pytest

from nw.materials.world_network import RULES, _approved_formula, _validate_formula_output

from six_step_fixture import DesktopBook, RecordingModel, user_json, work_items, world_replies


LIMITS = '仅限验标后的衡灵装置，不适用于治疗术。'
RULE = ('本作力量公式 P=E×Q×T。总量 E 以灵值计，范围为 0 至 100 灵值。'
        '纯度 Q 以百分比计，只比较同批材料。技巧 T 按四级标准计分。')



def _world(rule: str = RULE, limits: str = LIMITS, **override) -> dict:
    return {'kind': 'world', 'card_id': 'power', 'version': 2, 'status': 'approved',
            'body': {'title': '衡灵力量公式', 'rule': rule, 'limits': limits}, **override}


@pytest.mark.parametrize(('key', 'symbol'), [('C00029', 'E'), ('C00034', 'Q'), ('C00039', 'T')])
def test_formula_variable_proof_keeps_the_scale_and_boundary_in_one_card(key: str, symbol: str) -> None:
    proof = _approved_formula(_world(), RULES[key][1])
    assert (proof['formula'], proof['variable'], proof['version']) == ('P=E×Q×T', symbol, 2)
    assert proof['definition'] in RULE and proof['limits'] == LIMITS


@pytest.mark.parametrize('rule', [
    '本作力量公式 P=E。总量 E，单位为灵值。',
    '力量评分 = 能量总量 × 纯度。能量总量按灵值计量。',
    '本作力量公式：P＝(Ｅ＋Q) ÷ 2.5。总量 E 以灵值计。',
])
def test_explicit_arithmetic_and_a_local_variable_measure_are_enough(rule: str) -> None:
    assert _approved_formula(_world(rule), RULES['C00029'][1]) is not None


@pytest.mark.parametrize('rule', [
    '本作力量公式 P=这是 E 的替代设计。总量 E 以灵值计。',
    '本作力量公式 P=这是E的替代设计。总量 E 以灵值计。',
    '本作力量公式 P=round(E×Q)。总量 E 以灵值计。',
    '本作力量公式 P=E×Q。总量 E 由装置显示，纯度 Q 以百分比计。',
    '本作力量公式 P=E×Q。总量 E 和纯度 Q 分别显示，单位为百分比。',
    '本作力量公式 P=Q×T。总量 E 以灵值计。',
    '本作且暂未采用力量公式 P=E×Q。总量 E 以灵值计。',
    '本作力量公式 P=E×Q。另有力量公式 P=E×T。总量 E 以灵值计。',
])
def test_fragment_does_not_supply_a_formula_proof_without_its_own_scale(rule: str) -> None:
    assert _approved_formula(_world(rule), RULES['C00029'][1]) is None


def test_formula_proof_does_not_combine_unapproved_or_partial_cards():
    candidates = [_world('力量公式 P=E×Q。'), _world('总量 E 以灵值计。', card_id='second'),
                  _world(status='proposal', card_id='draft')]
    assert all(_approved_formula(card, RULES['C00029'][1]) is None for card in candidates)


def test_confirmed_formula_and_limit_are_read_together_in_chapter_and_review(tmp_path):
    limits = '只用于验标后的衡灵装置，治疗术不采用本公式。'
    model = RecordingModel(world_replies({'rule': RULE, 'limits': limits}))
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1, genre_ids=['GENRE_XUANYI'])

    [delivered] = user_json(model.calls[4])['world_cards']
    assert (delivered['rule'], delivered['limits']) == (RULE, limits)
    assert delivered['id'] == 'ferry'
    review = work_items(user_json(model.calls[6]))['card:ferry']
    assert RULE in review and limits in review


@pytest.mark.parametrize(('updated', 'error'), [
    ({'rule': RULE.replace('P=E×Q×T', 'P=2×E×Q×T')}, 'approved formula'),
    ({'rule': RULE + '调整后 P=2×E×Q×T。'}, 'approved formula'),
    ({'rule': RULE.replace('100 灵值', '200 灵值')}, 'approved variable definition'),
    ({'limits': LIMITS + '此后也能用于治疗。'}, 'approved variable definition'),
], ids=['coefficient', 'second-formula', 'scale', 'limits'])
def test_compare_formula_text_detects_changed_value_or_scope(updated, error):
    proof = _approved_formula(_world(), RULES['C00029'][1])
    with pytest.raises(ValueError, match=error):
        _validate_formula_output({'rule': RULE, 'limits': LIMITS, **updated}, proof)
