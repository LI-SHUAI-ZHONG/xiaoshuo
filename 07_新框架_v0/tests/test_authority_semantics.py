"""C00738 keeps the grant, the working procedure and the actual decision in the same system."""
import pytest

from nw.materials.authority_semantics import check_conflict, eligible, validate_use
from six_step_fixture import DesktopBook, RecordingModel, user_json, work_items, world_replies


SOURCE = '档官签发借卷令后，守档人比对两枚印章和库房回执才能开卷'
LIMIT = '两枚印章少一枚或者库房回执未送达，守档人就退件，拒绝开卷'
EXEMPT = '持有署长紧急特许令时可先开卷并事后登记，本项调阅需在当日留痕'
KEY = 'C00738'


def decision(limit=LIMIT, extra=''):
    return {'key': KEY, 'excerpts': [SOURCE, limit], 'evidence': [
        {'ref': 'input:world_design:/members/0/body/rule', 'value': SOURCE},
        {'ref': 'input:world_design:/members/0/body/limits', 'value': limit + ('。' + extra if extra else '')}]}


@pytest.mark.parametrize('limit', ['缺少第二枚印不得开卷', '少一枚印就退件', '没有库房回执的借阅申请须退回'])
def test_qualification_follows_the_same_procurement(limit):
    assert eligible(KEY, SOURCE, limit)
    assert not eligible(KEY, SOURCE, limit, full_rule=SOURCE, full_limits='仅限客堂递水。')


@pytest.mark.parametrize('rule, limit', [
    (SOURCE, '码头食堂的青瓷饭碗仅供厨师盛汤'),
    (SOURCE, '档官签发外卖用的青瓷饭碗仅供厨师盛汤'),
    ('档官每周签发借卷令', LIMIT),
    ('档官无权签发借卷令，守档人比对两枚印章和库房回执再开卷', LIMIT),
    ('档官签发食堂饭票，守档人比对两枚印章和库房回执才能开卷', LIMIT),
    ('据说档官可以签发借卷令，并由守档人比对双印核验', LIMIT),
    (SOURCE, '缺少印章后的制度决定仍然待定'),
])
def test_rule_identity_and_program_condition_must_be_confirmed_together(rule, limit):
    assert not eligible(KEY, rule, limit)


@pytest.mark.parametrize('outcome', [
    '两枚印章齐备且已收到库房回执，守档人核验无误后开卷。',
    '少一枚印就退件，守档人将借卷申请退给来人。',
    '回执未送达，守档人依规拒绝开卷。',
    '库房回执尚未送达，守档人擅自开卷，事后因此停职受查。',
    '库房回执未到，守档人违背库规擅自开卷，此举导致他被问责。',
    '回执未送达，守档人先退件。库房回执送达后，守档人重新核对印章再开卷。',
])
def test_allowed_outcomes_include_explicit_violations_with_actual_consequences(outcome):
    validate_use(decision(), outcome, operation=outcome, stage='scene_design')


@pytest.mark.parametrize('outcome', [
    '库房回执未送达且少一枚印，守档人根据库规仍无条件开卷。',
    '档官收回借卷令、库房回执也未送达，守档人依规决定照常开卷。',
    '少一枚印，守档人擅自开卷；借阅就此顺利办结。',
    '库房回执未到，守档人依据船工临时签的证明开卷。',
    '库房回执未到，守档人依规开卷，而渠道中另有一名违规者已被停职。',
    '即便少一枚印也仍然可以开卷，守档人一律照办。',
    '库房回执尚未送达，守档人等候库房回执送达，但他此刻仍依规开卷。',
    '库房回执未到，守档人擅自开卷。外地茶商因自行定价受罚。',
])
def test_project_terms_do_not_let_a_reversed_decision_through(outcome):
    with pytest.raises(ValueError, match='制度授权'):
        validate_use(decision(), outcome, operation='少一枚印就退件。', stage='scene_design')
    with pytest.raises(ValueError, match='制度授权'):
        check_conflict(decision(), outcome, stage='scene_design')


def test_exception_must_be_in_the_actual_source_and_the_local_event():
    text = '库房回执未到，守档人收到署长紧急特许令，依规开卷并记入当日簿册。'
    validate_use(decision(extra=EXEMPT), text, operation=text, stage='scene_design')
    in_rule = decision()
    in_rule['evidence'].append({'ref': 'input:world_design:/members/0/body/rule', 'value': SOURCE + '。' + EXEMPT})
    validate_use(in_rule, text, operation=text, stage='scene_design')
    with pytest.raises(ValueError, match='制度授权'):
        validate_use(decision(), text, operation=text, stage='scene_design')
    with pytest.raises(ValueError, match='例外'):
        check_conflict(decision(extra=EXEMPT), text.replace('并记入当日簿册', '并声明无需事后登记'), stage='scene_design')
    with pytest.raises(ValueError, match='制度授权'):
        check_conflict(decision(extra=EXEMPT), text.replace('收到署长紧急特许令', '没有紧急特许令'), stage='scene_design')


@pytest.mark.parametrize('penalty', ['船工因此被停职。', '因此船工被问责。', '守档人因上月迟到被停职。', '守档人因此险些被停职。'])
def test_cross_field_penalty_belongs_to_the_breaching_executor(penalty):
    wrong = '库房回执未送达，守档人仍擅自开卷。'
    with pytest.raises(ValueError, match='制度授权'):
        validate_use({**decision(), 'authority_aftermath': penalty}, wrong, operation=wrong, stage='scene_design')
    validate_use({**decision(), 'authority_aftermath': '守档人因此被停职。'}, wrong, operation=wrong, stage='scene_design')


def test_partial_waiver_cannot_excuse_another_missing_credential():
    rule = decision(extra='持有署长紧急特许令时可免验第二枚印，借阅者仍须提交库房回执。')
    good = '少一枚印，库房回执已送达；守档人收到署长紧急特许令后依规开卷。'
    validate_use(rule, good, operation=good, stage='scene_design')
    wrong = '少一枚印，库房回执也未送达；守档人收到署长紧急特许令后依规开卷。'
    with pytest.raises(ValueError, match='制度授权'):
        validate_use(rule, wrong, operation=wrong, stage='scene_design')


def test_generic_bureaucratic_decision_is_not_a_project_specific_use():
    text = '办事人员根据规定和审批程序，决定依法拒绝开卷。'
    with pytest.raises(ValueError, match='落点未保留'):
        validate_use(decision(), text, operation=text, stage='plot_design')


def test_unrelated_action_is_not_a_governed_decision():
    check_conflict(decision(), '灶房尚未收到青菜，厨师仍将白饭端上桌。', stage='scene_design')


def test_confirmed_program_exception_reaches_writer_and_reviewer(tmp_path):
    limits = LIMIT + '。' + EXEMPT
    book = DesktopBook(tmp_path, RecordingModel(world_replies({'rule': SOURCE, 'limits': limits})))
    book.start(chapter_count=1)
    for call in book.model.calls[5:7]:
        context = work_items(user_json(call))['card:ferry']
        assert SOURCE in context and limits in context
