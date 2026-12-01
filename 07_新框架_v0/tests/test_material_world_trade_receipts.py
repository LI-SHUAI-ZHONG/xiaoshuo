"""Verify the fees and accepted tender in the cited downstream transaction."""
import pytest

from nw.materials.world_trade_receipts import check_trade_claims
from six_step_fixture import DesktopBook, RecordingModel, user_json, work_items, world_replies
from test_material_world_trade import CASH, CASH_LIMIT, CONSIGN, CONSIGN_LIMIT, SPOT, SPOT_LIMIT


FEE = '每笔由买方支付两枚青钱作为手续费'
SCOPE = '北港盐市的现货买卖，'
RATE = '买方按本笔成交额的2.5%支付手续费'


def check(key, clause, fee=FEE):
    rule = SPOT.replace(FEE, fee)
    if key == 'C00550':
        rule += CONSIGN
    check_trade_claims(key, rule, SPOT_LIMIT + CONSIGN_LIMIT, [clause])


@pytest.mark.parametrize('key', ('C00550', 'C00555'))
@pytest.mark.parametrize('claim', (
    FEE.replace('两枚', '九枚'), FEE.replace('买方', '卖方'), '买方免缴手续费',
    FEE.replace('青钱', '白银'), FEE.replace('两枚', '两锭'),
))
def test_explicit_same_transaction_conflict(key, claim):
    with pytest.raises(ValueError, match=key + ' 下游交易费用'):
        check(key, SCOPE + claim)


@pytest.mark.parametrize('claim', (
    SCOPE + FEE.replace('两枚', '2枚'), SCOPE.replace('北港', '西港') + FEE.replace('两枚', '九枚'),
    SCOPE.replace('现货买卖', '寄售') + FEE.replace('两枚', '九枚'),
    SCOPE + FEE.replace('两枚', '九枚').replace('手续费', '鉴定费'),
    '船工听说，' + SCOPE + FEE.replace('两枚', '九枚'), SCOPE + FEE.replace('两枚', '九枚') + '？',
    '特批期间，' + SCOPE + FEE.replace('两枚', '九枚'),
    '封航期，' + SCOPE + FEE.replace('两枚', '九枚'),
    SCOPE + '夜市开放时，' + FEE.replace('两枚', '九枚'),
    SCOPE + '卖方免缴手续费', SCOPE + '买方实际支付两枚青钱作为手续费',
    SCOPE + '买方不必支付九枚青钱作为手续费',
))
def test_quantity_equivalent_or_different_context(claim):
    check('C00550', claim)


@pytest.mark.parametrize('claim', (
    '船工听说佣金有变，但账册证实' + SCOPE + FEE.replace('两枚', '九枚'),
    '开市钟响后，' + SCOPE + FEE.replace('两枚', '九枚'),
    SCOPE + '开市钟响后，' + FEE.replace('两枚', '九枚'),
    SCOPE + '买方实际支付九枚青钱作为手续费',
    SCOPE.rstrip('，') + '每笔手续费由买方实际支付九枚青钱',
    SPOT.replace('两枚', '九枚'),
))
def test_confirmed_payment_or_approved_condition_remains_binding(claim):
    with pytest.raises(ValueError, match='C00555 下游交易费用'):
        check('C00555', claim)


def test_percentage_amounts_and_waivers():
    check('C00555', SCOPE + RATE.replace('成交额的2.5%', '成交金额的2.50％'), fee=RATE)
    check('C00555', SCOPE + '买方支付九枚青钱作为手续费', fee=RATE)
    for fee, claim in ((RATE, RATE.replace('2.5%', '5%')), (RATE, RATE.replace('成交额', '货值')),
                       (RATE, '买方免付手续费'), (RATE, FEE), ('买方免付手续费', FEE)):
        with pytest.raises(ValueError, match='C00555 下游交易费用'):
            check('C00555', SCOPE + claim, fee=fee)
    check('C00555', SCOPE + FEE.replace('两枚', '零枚'), fee='买方免缴手续费')
    check('C00555', SCOPE + FEE.replace('买方', '卖方'), fee='买方免缴手续费')


def test_tender_refusal_and_exclusive_exchange_terms():
    changed = '青盐商号接受买方用白银币支付盐款'
    exclusive = CASH.replace('接受', '仅接受')
    for rule, claim in ((CASH, '青盐商号拒收青铜钱'), (exclusive, changed),
                        (exclusive, '青盐商号接受卖方用青铜钱支付盐款')):
        with pytest.raises(ValueError, match='C00544 下游'):
            check_trade_claims('C00544', rule, CASH_LIMIT, [SCOPE + claim])
    for rule, claim in ((CASH, changed), (exclusive, changed.replace('青盐商号', '黄盐商号')),
                        (exclusive, changed.replace('盐款', '船款')), (CASH, '黄盐商号拒收青铜钱')):
        check_trade_claims('C00544', rule, CASH_LIMIT, [SCOPE + claim])


def test_confirmed_fee_keeps_its_amount_payer_and_scope_after_reopen(tmp_path):
    text = SCOPE + FEE + '。'
    book = DesktopBook(tmp_path, RecordingModel(world_replies({'rule': SPOT, 'limits': SPOT_LIMIT, 'text': text})))
    book.start(chapter_count=1)
    book.reopen()

    assert book.cards()['ferry']['body']['text'] == text
    packet = user_json(book.model.calls[5])
    source = work_items(packet)['card:ferry']
    assert FEE in source and SCOPE in source and SPOT_LIMIT in source
