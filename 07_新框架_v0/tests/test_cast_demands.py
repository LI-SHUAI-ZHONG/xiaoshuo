from copy import deepcopy

import pytest

from nw.materials import cast_demands as casting


def duty(**overrides):
    return {'id': 'handoff', 'slot': 'archive_keeper', 'need_ref': 'direction:choice',
            'need_quote': '核验被调换的旧册', 'event': '天亮前核验被调换的旧册',
            'obstacle': '密封账簿只有保管者可启封', 'action': '启封旧册交给监印员',
            'result': '监印员拿到带封记的原册', 'reuse_actor': None,
            'reason': '持有库房两份凭据的人才能完成这次交接', 'assessments': [], **overrides}


@pytest.mark.parametrize('include_relation', [True, False])
def test_current_character_cards_record_plot_roles_and_optional_relations(tmp_path, include_relation):
    from copy import deepcopy
    from six_step_fixture import STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['story_function'] = '唯一亲手收到撤航告示的人。'
    relation = {'target_id': 'qiao', 'target_name': '老乔', 'attitude': '等待他交证。'}
    if include_relation:
        cards['character_cards'][0]['asymmetric_relations'] = [relation]
    desktop = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards) + chapter_replies()))
    desktop.start(chapter_count=1)
    setting = desktop.cards()['ren']['body']
    assert setting['story_function'] == cards['character_cards'][0]['story_function']
    assert bool(setting.get('asymmetric_relations')) == include_relation
    if include_relation:
        assert setting['asymmetric_relations'][0]['target_id'] == 'qiao'
    delivered = user_json(desktop.model.calls[4])['character_cards'][0]
    assert delivered['story_function'] == setting['story_function']
    assert 'cast_assignments' not in delivered


def test_duties_derive_only_from_the_chosen_current_plot_and_handoff():
    cards = [{'card_id': key, 'kind': 'chapter', 'body': {'goal': key}} for key in ('old', 'next', 'third', 'elsewhere')]
    parent = {'root': {'card_id': 'root'}, 'approvals': [{'card_id': k} for k in ('root', 'old', 'next', 'third')],
              'chapters': [{'index': i} for i in (1, 2, 3)],
              'material_design': {'process_context': {'chapters': [{'index': i, 'card': k}
                  for i, k in enumerate(('old', 'next', 'third'), 1)], 'ids': {r['card_id']: r['card_id'] for r in cards}}}}
    ids = casting.source_card_ids(parent, cards, {'chapter': {'index': 1}})
    assert casting.source_card_ids(parent, cards, {'chapter': {'index': 1}}, 'volume') == ['next', 'third']
    context = {'scope': 'chapter', 'brief': {'text': '探索废墟'}, 'approved_cards': cards,
               'cast_source_cards': ids, 'cast_parent': {'choice': '核验被调换的旧册'},
               'chapter_openings': {'open:0': {'possible_next_pressure': '正本谁能启封？'}}}
    assert casting.source_options(context) == {'direction:choice': '核验被调换的旧册',
                                              'approved:next:goal': 'next', 'open:0:pressure': '正本谁能启封？'}
    assert casting.source_card_ids(parent, cards, {'chapter': {'index': 3}}) == []
    handoff = {'cast_prior_work': [{'evidence': [{'quote': '她交出了两把钥匙。'}],
                                    'designed_result': '另一人已经看懂钥匙刻痕'}],
               'chapter_changes': {'prior:1': {'holder': '监印员', 'claim': 'belief', 'entity_id': '账房',
                                                'predicate': '印是谁盖的', 'text': '保管者盖了印'}}}
    sources = casting.source_options({**context, **handoff})
    assert sources['prior-cast:0:span:0'] == '她交出了两把钥匙。'
    assert '监印员（belief）' in sources['prior:1:change']
    assert '另一人已经看懂钥匙刻痕' not in sources.values()


def test_reuse_or_new_is_decided_on_real_actor_evidence_before_assigning():
    sources = {'direction:choice': '须在天亮前核验被调换的旧册'}
    roster = {'clerk': {'want': '拿到原册解开误会'}, 'witness': {'boundaries': '不得触碰密封账簿'}}
    clerk = {'actor': 'clerk', 'field': 'want', 'quote': '拿到原册', 'reason': '有动机但仍无权启封'}
    witness = {'actor': 'witness', 'field': 'boundaries', 'quote': '不得触碰密封账簿', 'reason': '不可替保管人启封'}
    casting.validate_demands([duty(assessments=[clerk, witness])], sources, roster)
    casting.validate_demands([duty(reuse_actor='clerk', assessments=[clerk])], sources, roster)
    with pytest.raises(ValueError, match='须核对'):
        casting.validate_demands([duty(assessments=[clerk])], sources, roster)
    with pytest.raises(ValueError, match='真实人物卡'):
        casting.validate_demands([duty(assessments=[clerk, {**witness, 'quote': '账簿已公开'}])], sources, roster)
    with pytest.raises(ValueError, match='剧情前置'):
        casting.validate_demands([duty(need_ref='world:vault:rule', assessments=[clerk, witness])], sources, roster)


def test_assignments_tie_card_action_and_evidence_to_its_own_duty_and_keep_shared_slots():
    original = duty()
    second = duty(id='verify', event='验册后还原封签', action='交回封签两联', result='库内留存副联')
    products = {'world_design': {'products': {'cast_demands': [original, second]}}}
    body = {'scene_function': original['action'], 'casting': {k: original[k] for k in ('need_ref', 'need_quote')}}
    value = {'members': [{'key': 'keeper', 'body': body}], 'cast_assignments': [
        {'demand': 'handoff', 'actor': 'keeper'}, {'demand': 'verify', 'actor': 'keeper'}]}
    casting.validate_assignments(value, products, {})
    wrong = deepcopy(value)
    wrong['members'][0]['body']['scene_function'] = '向行人报糕点的价钱'
    with pytest.raises(ValueError, match='被分派的具体行动'):
        casting.validate_assignments(wrong, products, {})
    wrong = deepcopy(value)
    wrong['members'].append({'key': 'bystander', 'body': body})
    with pytest.raises(ValueError, match='分派'):
        casting.validate_assignments(wrong, products, {})
    wrong['cast_assignments'][1]['actor'] = 'bystander'
    with pytest.raises(ValueError, match='兼任'):
        casting.validate_assignments(wrong, products, {})
    prior = duty(reuse_actor='keeper')
    casting.validate_assignments({'members': [], 'cast_assignments': [{'demand': 'handoff', 'actor': 'keeper'}]},
                                 {'world_design': {'products': {'cast_demands': [prior]}}}, {})
    casting.validate_assignments({'members': [], 'cast_assignments': []},
                                 {'world_design': {'products': {'cast_demands': []}}}, {})


def test_existing_character_id_is_reused_end_to_end_for_later_chapters(tmp_path):
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    next_card = {**CHAPTER, 'pov': '老乔', 'characters': ['qiao', 'ren']}
    replies = book_replies() + chapter_replies() + [next_card] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=2)
    before = book.cards()['qiao']
    book.decide(FINAL_GATE, 'accept')
    incoming = user_json(book.model.calls[9])['character_cards']

    assert [row['id'] for row in incoming if row['name'] == '老乔'] == ['qiao']
    assert book.cards()['scene_ch2_1']['body']['pov'] == 'qiao'
    assert book.cards()['qiao']['version'] == before['version']
