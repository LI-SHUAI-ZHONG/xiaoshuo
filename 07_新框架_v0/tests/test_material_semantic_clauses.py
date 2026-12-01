"""Stage provenance and per-clause checks do not substitute for prose review."""
from copy import deepcopy
import importlib

import pytest

from nw.materials.source_semantics import compile_semantics
from nw.task_models import content_sha256


def module():
    try:
        return importlib.import_module('nw.materials.semantic_application')
    except ModuleNotFoundError:
        pytest.fail('Per-clause semantic application validation is not implemented')


def source(ident='method', original='【指令】主要动作前应有可信动因\n【判定标准】动作序列必须完整'):
    return {'source': {'id': ident, 'key': '2.3_角色动作', 'profile': 'character',
                       'sha256': 'original-owner-pin', 'file_sha256': 'original-file-pin'},
            'source_state': 'reference', 'original_text': original,
            'original_text_sha256': content_sha256(original), 'application_layers': [],
            'source_issues': {'missing': [], 'conflicts': []}, 'related_sources': []}


def record(stage, value):
    return {'stage': stage, 'task_id': 'isolated-'+stage, 'products': value,
            'sha256': content_sha256(value)}


def criterion(contract, output='/candidates/0/steps/0/action'):
    return {'source_id': contract['source_id'], 'contract_sha256': contract['sha256'],
            'clauses': [{'id': item['id'], 'applicability': 'applies',
                         'reason': '[FAKE] 本场调查需要完整动作链以解释人物选择',
                         'input_refs': ['brief:/text', 'input:character_design:/capabilities/0/can_act'],
                         'output_refs': [output], 'operation': '[FAKE] 依人物调查目标设计绕开铜丝的具体动作',
                         'observable': '[FAKE] 借灯看见铜丝后压低木片绕行',
                         'check': '[FAKE] 核对观察阻碍和改变动作之间的因果顺序',
                         'consumer': 'scene_design'} for item in contract['obligations']],
            'layer_application': {}}


def fixture():
    s = source(); contract = compile_semantics(s)
    upstream = {'character_design': record('character_design', {'capabilities': [
        {'entity': 'yan', 'can_act': True, 'abilities': ['移动木片']}], '_uses': []})}
    value = {'candidates': [{'id': 'action-a', 'actor': 'yan',
                            'action': '[FAKE] 压低木片绕过铜丝托起纸角',
                            'steps': [{'action': '[FAKE] 压低木片绕过铜丝托起纸角'}]}],
             '_uses': [{'source_id': 'method', 'operation': '[FAKE] 按原义形成实际动作链',
                        'output_refs': ['action:action-a']}], '_criteria': [criterion(contract)]}
    context = {'require_semantics': True, 'brief': {'text': '[FAKE] 调查封条且不可凭空获得能力'},
               'approved_cards': [], 'accepted_state': [],
               'allowed_input_stages': ['character_design'], 'semantic_contracts': [contract]}
    return s, contract, upstream, value, context


def validate(data):
    s, _, upstream, value, context = data
    return module().validate_semantic_applications('action_design', value, upstream, [s], context)


def test_legacy_without_criteria_is_not_forced_but_explicit_or_required_criteria_are():
    s, _, upstream, value, context = fixture()
    value.pop('_criteria'); context['require_semantics'] = False
    module().validate_semantic_applications('action_design', value, upstream, [s], context)
    context['require_semantics'] = True
    with pytest.raises(ValueError, match='semantic'):
        module().validate_semantic_applications('action_design', value, upstream, [s], context)
    context['require_semantics'] = False; value['_criteria'] = []
    with pytest.raises(ValueError, match='semantic'):
        module().validate_semantic_applications('action_design', value, upstream, [s], context)


@pytest.mark.parametrize('defect', ['missing_clause', 'duplicate_clause', 'unknown_clause',
                                  'missing_source', 'duplicate_source', 'stale_contract', 'edited_contract'])
def test_missing_duplicated_or_changed_semantic_coverage_is_rejected(defect):
    data = fixture(); _, contract, _, value, _ = data; current = value['_criteria'][0]
    if defect == 'missing_clause': current['clauses'].pop()
    elif defect == 'duplicate_clause': current['clauses'].append(deepcopy(current['clauses'][0]))
    elif defect == 'unknown_clause': current['clauses'][0]['id'] = 'invented'
    elif defect == 'missing_source': value['_criteria'] = []
    elif defect == 'duplicate_source': value['_criteria'].append(deepcopy(current))
    elif defect == 'stale_contract': current['contract_sha256'] = 'old-hash'
    else: contract['obligations'][0]['value'] = 'silently changed original'
    with pytest.raises(ValueError, match='semantic'):
        validate(data)


@pytest.mark.parametrize('reference', ['input:absent:/capabilities',
                                     'input:character_design:/capabilities/8',
                                     'input:character_design:/ref/sha256', 'brief:/missing'])
def test_input_refs_must_resolve_to_real_sent_values(reference):
    data = fixture(); data[3]['_criteria'][0]['clauses'][0]['input_refs'] = [reference]
    with pytest.raises(ValueError, match='semantic'):
        validate(data)


def test_input_products_are_hash_checked_and_respect_actual_sent_stage_boundary():
    for defect in ('changed_product', 'undelivered_stage'):
        data = fixture()
        if defect == 'changed_product': data[2]['character_design']['products']['capabilities'][0]['can_act'] = False
        else: data[4]['allowed_input_stages'] = []
        with pytest.raises(ValueError, match='semantic'):
            validate(data)


@pytest.mark.parametrize('pointer', ['/_criteria/0/clauses/0/operation', '/_uses/0/operation',
                                   '/candidates/0/id', '/candidates/99', '/empty', '/label_only'])
def test_output_refs_cannot_be_missing_empty_identity_or_self_proof(pointer):
    data = fixture(); value = data[3]; value['empty'] = []; value['label_only'] = {'id': 'x', 'status': 'done'}
    value['_criteria'][0]['clauses'][0]['output_refs'] = [pointer]
    with pytest.raises(ValueError, match='semantic'):
        validate(data)


@pytest.mark.parametrize('operation', ['read_original_source', '读取原文来源哈希并记录状态',
                                     '按原文要求逐条执行', '已应用已应用已应用'])
def test_metadata_readouts_and_generic_execution_labels_are_not_method_operations(operation):
    data = fixture(); data[3]['_criteria'][0]['clauses'][0]['operation'] = operation
    with pytest.raises(ValueError, match='semantic'):
        validate(data)


def test_consumer_must_be_a_real_downstream_stage_or_independent_review():
    data = fixture(); data[3]['_criteria'][0]['clauses'][0]['consumer'] = 'character_design'
    with pytest.raises(ValueError, match='semantic'):
        validate(data)


def test_original_clause_spans_remain_exact_without_an_execution_receipt():
    original = source()
    frozen = deepcopy(original)
    contract = compile_semantics(original)
    assert original == frozen
    text = original['original_text']
    for obligation in contract['obligations']:
        ref = obligation['source_ref']
        assert text[ref['text_start']:ref['text_end']] == obligation['value']
        assert ref['source_text_sha256'] == original['original_text_sha256']


@pytest.mark.parametrize(('profile', 'stage', 'topic'), [
    ('scene', 'chapter_card', '场景转折和人物选择'),
    ('expression', 'draft_chapter', '对白交接'),
    ('anchor', 'draft_chapter', '动作线索'),
    ('editor', 'review_and_update', '剧情核查'),
    ('world', 'story_cards', '世界规则'),
    ('static_relation', 'story_cards', '人物关系与信任'),
    ('dynamic_binding', 'review_and_update', '关系和状态更新'),
    ('knowledge', 'chapter_card', '本章知情边界'),
    ('opening', 'book_outline', '开篇动作与决定'),
])
def test_readable_reference_keeps_its_text_and_has_no_authority_to_create_facts(tmp_path, profile, stage, topic):
    from nw.step_materials_reader import retrieve_step_materials
    from six_step_fixture import material_row, seed_materials

    excerpt = topic + '：先留住模型应该读到的实际文本。'
    ready = material_row('ready', profile, topic, excerpt)
    legacy = material_row('legacy', 'metadata', topic, '已应用，执行标识 verified。')
    seed_materials(tmp_path, ready, legacy)
    [reference] = retrieve_step_materials(tmp_path, stage, topic, test_mode=True)
    assert reference['id'] == 'ready' and reference['excerpt'] == excerpt
    assert {'claim', 'output_refs', 'holder'}.isdisjoint(reference)


def test_selected_pov_keeps_belief_and_sees_the_current_character_in_the_write_request(tmp_path):
    from nw.story_state import current_head, state_at
    from six_step_fixture import (
        CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations, user_json,
        work_items,
    )

    quote = '小任总觉得封条是重贴过的'
    op = {'quote': quote, 'holder': 'ren', 'claim': 'belief', 'entity_id': 'seal',
          'predicate': 'changed', 'new_value': '也许重贴过'}
    replies = book_replies() + chapter_replies(text=f'[FAKE] {quote}。', extract=draft_operations(op))
    replies += [{**CHAPTER, 'title': '再看封条'}] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=2)
    book.decide(FINAL_GATE, 'accept')
    writer = work_items(user_json(book.model.calls[10]))
    assert '也许重贴过' in writer['pov:ren']
    with book.open() as store:
        assert not state_at(store, 'main', current_head(store).revision, 1, 'WORLD').facts
