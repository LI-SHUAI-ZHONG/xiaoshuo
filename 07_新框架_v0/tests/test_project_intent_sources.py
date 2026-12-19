"""Verify Studio's frozen type, trope and saved template sources without live calls."""
from copy import deepcopy

from nw.atomic_trope_playbooks import ATOMIC_TYPE_PLAYBOOKS, TROPE_PLAYBOOKS
from nw.project_card import project_card_reference
from nw.project_intent import _TROPE_INTEREST, render_project_intent
from nw.studio.combo_playbooks import compile_product_dna, freeze_playbook_snapshot
from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, TROPE_MAP, normalize_combo_spec, upsert_combo_profile
from nw.studio.production import ProductionService
from nw.substep_pipeline import compile_sub1a_briefing
from six_step_fixture import DIRECTION_GATE, DesktopBook, RecordingModel, desktop_config, proposal


SPEC = {
    'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_ZHICHANG', 'AT_CHONGSHENG'],
    'tropes': ['TR_JIANBAO', 'TR_NIXI', 'TR_SHANGZHAN', 'TR_JINGSHANG'],
}


def test_studio_direction_and_1a_read_every_selection_and_first_unlocked_edit(tmp_path):
    reply = proposal('都市职业成长。', '鉴藏眼光与商业信誉。', '鉴宝见专业，逆袭见地位，经商看经营，商战看竞争。',
                     '重来者想靠自己的判断立足。', '篇幅取决于专业和经营的深度。')
    book = DesktopBook(tmp_path, RecordingModel([reply]))
    cfg = desktop_config(book.studio.workspace)
    object.__setattr__(cfg, 'natural_briefing', True)
    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=lambda: (cfg, book.model))
    with book.library.connect() as conn:
        profile = upsert_combo_profile(conn, SPEC)
    promise = '看夹在行规与生意之间的普通人能否建立自己的信誉。'
    payoff = '专业判断如何成为独立立足的底气。'
    saved = book.library.save_combo_playbook(profile['id'], {
        'locked': False,
        'product_dna': {'reader_promise': promise, 'core_payoff_formula': payoff, 'emotion_engine': '后续排章用'},
    })
    assert saved['version'] == 1 and not saved['locked']
    book.create(idea='我想看鉴藏的门道。', combo=SPEC, genre_ids=[], constraints='不靠透视。')
    result = book.confirm_card()
    assert result['job']['step'] == DIRECTION_GATE, result.get('reason')
    with book.open() as store:
        reference = project_card_reference(store)
        brief = store.briefs()[-1]
    direction = '\n'.join(m['content'] for m in book.model.calls[0] if m['role'] == 'user')
    first = compile_sub1a_briefing({'project_card_reference': reference,
                                   'brief': {'text': brief.text, 'constraints': brief.constraints}})
    for text in (direction, first):
        for value in ('我想看鉴藏的门道。', '不靠透视。', promise, payoff, profile['label']):
            assert text.count(value) == 1
        for key in (profile['main_type'], *profile['sub_types']):
            assert ATOMIC_TYPE_PLAYBOOKS[key]['world_rule'] in text
        for key in profile['tropes']:
            assert TROPE_MAP[key]['desc'] in text
            assert _TROPE_INTEREST[key] in text
            assert TROPE_PLAYBOOKS[key]['core_loop'] not in text
        assert all(x not in text for x in ('后续排章用', '世家旧案', '十倍百倍真价', '所选流派可以怎样配合（例）'))


def test_automatic_template_and_unrelated_combo_never_supply_the_premise():
    profile = normalize_combo_spec(SPEC)
    auto_dna, _ = compile_product_dna(profile)
    playbook = freeze_playbook_snapshot({'combo_id': profile['id'], 'product_dna': auto_dna})
    card = {'combo_id': profile['id'], 'combo_profile': profile, 'combo_playbook': playbook}
    original = deepcopy(card)
    text = render_project_intent({'card': card})
    assert card == original
    assert auto_dna['reader_promise'] not in text
    assert auto_dna['core_payoff_formula'] not in text
    playbook.update(locked=True, version=3)
    playbook['product_dna']['reader_promise'] = '同组合作者亲自保存的读者承诺。'
    assert '同组合作者亲自保存' in render_project_intent(card)
    playbook['combo_id'] = 'different'
    assert '同组合作者亲自保存' not in render_project_intent(card)


def test_each_trope_uses_its_own_card_without_the_story_example():
    assert set(_TROPE_INTEREST) == set(TROPE_MAP)
    for key, selection in TROPE_MAP.items():
        detail = TROPE_PLAYBOOKS[key]
        assert _TROPE_INTEREST[key] in detail['payoff_formula']
        text = render_project_intent({'combo_profile': {'tropes': [key]}})
        assert selection['desc'] in text and _TROPE_INTEREST[key] in text
        assert detail['core_loop'] not in text and detail['poison_redline'] not in text
    for key, selection in ATOMIC_TYPE_MAP.items():
        text = render_project_intent({'combo_profile': {'main_type': key}})
        assert selection['name'] in text
        assert '15–30 章' not in text and '远期地图留锚点' not in text
        assert ATOMIC_TYPE_PLAYBOOKS[key]['opening_entry'] not in text


def test_names_only_and_legacy_cards_do_not_guess_additional_tropes():
    profile = {'main_type_name': '古代', 'sub_type_names': ['宫廷'], 'trope_names': ['宅斗流']}
    text = render_project_intent({'combo_profile': profile})
    assert '宗法礼制' in text and '圣意莫测' in text
    assert TROPE_MAP['TR_ZHAIDOU']['desc'] in text
    assert '经商流' not in text and '私产' not in text
    legacy = render_project_intent({'genres': [{'id': 'GENRE_DUSHI'}], 'author_idea': '他在城里工作。'})
    assert '都市' in legacy and '他在城里工作。' in legacy and '流派' not in legacy
    assert not render_project_intent(None) and not render_project_intent({'card': {}})


def test_id_only_creation_recovers_verified_label_and_ignores_legacy_validator_default():
    profile = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_CHONGSHENG', 'tropes': ['TR_NIXI']})
    dna, _ = compile_product_dna(profile)
    playbook = freeze_playbook_snapshot({'combo_id': profile['id'], 'product_dna': dna})
    card = {'combo_id': profile['id'], 'combo_playbook': playbook, 'genre_ids': profile['legacy_type_ids']}
    text = render_project_intent(card)
    assert '重生' in text and '翻盘崛起' in text and '玄幻' not in text
    playbook['product_dna']['combo_label'] = normalize_combo_spec(SPEC)['label']
    assert '鉴宝流' not in render_project_intent(card)


def test_studio_auto_idea_leaves_the_card_in_charge_of_the_proposal(tmp_path):
    reply = proposal('都市职场。', '凭二次人生重建商业信誉。', '鉴宝作专业依据，经商给出路，商战见取舍，逆袭靠商誉。',
                     '鉴藏师想独立开铺，东家只求快卖。', '从伙计到独立掌柜，以客源的变化支撑长篇。')
    book = DesktopBook(tmp_path, RecordingModel([reply]))
    cfg = desktop_config(book.studio.workspace)
    object.__setattr__(cfg, 'natural_briefing', True)
    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=lambda: (cfg, book.model))
    book.create(design_mode='auto', idea='', title='', combo=SPEC, genre_ids=[], constraints='以专业能力为主。')
    result = book.confirm_card()
    assert result['job']['step'] == DIRECTION_GATE, result.get('reason')
    with book.open() as store:
        reference = project_card_reference(store)
        brief = store.briefs()[-1]
    assert reference['card']['idea_origin'] == 'auto_brief'
    assert reference['card']['title_origin'] == 'auto_title'
    auto_choices = [item for item in reference['card']['preferences'] if item.get('source') == 'auto']
    assert auto_choices
    proposal_input = '\n'.join(m['content'] for m in book.model.calls[0] if m['role'] == 'user')
    design_input = compile_sub1a_briefing({'project_card_reference': reference,
                                          'brief': {'text': brief.text, 'constraints': brief.constraints}})
    for content in (proposal_input, design_input):
        assert content.count(normalize_combo_spec(SPEC)['label']) == 1
        assert content.count('以专业能力为主。') == 1
        assert '未命名·' not in content and '核心死结' not in content
        assert all(f"偏好「{item['name']}」" not in content for item in auto_choices)
        assert reference['card']['author_idea'] not in content
        assert '立项参数' not in content


def test_author_selected_preferences_are_distinct_from_generated_defaults():
    card = {'preferences': [
        {'name': '偏好甲', 'meaning': '作者选择的冷幽默'},
        {'name': '偏好乙', 'meaning': '系统默认的语气', 'source': 'auto'},
    ]}
    text = render_project_intent(card)
    assert '作者选择的冷幽默' in text
    assert '系统默认的语气' not in text
