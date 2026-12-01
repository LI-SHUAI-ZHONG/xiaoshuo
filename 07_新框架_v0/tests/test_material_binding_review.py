import pytest

from nw.materials.semantic_application import validate_semantic_applications
from test_material_semantic_clauses import fixture


def test_profile_and_nonempty_paths_cannot_substitute_for_original_workflow_binding_review():
    source,contract,before,value,context=fixture()
    context.update(binding_policy='workflow-source-binding-v1',binding_reviews={})
    with pytest.raises(ValueError,match='BINDING|binding'):
        validate_semantic_applications('action_design',value,before,[source],context)


def test_a_model_cannot_add_its_own_route_approval_to_the_criteria():
    source,contract,before,value,context=fixture()
    context.update(binding_policy='workflow-source-binding-v1',binding_reviews={})
    value['_criteria'][0]['binding_review']={'approved':True,'stage':'action_design'}
    with pytest.raises(ValueError,match='binding|criteria'):
        validate_semantic_applications('action_design',value,before,[source],context)


def test_exact_reviewed_use_is_admitted_but_other_step_or_production_fixture_is_not():
    from fake_binding_reviews import review_fixture
    from nw.materials.binding_reviews import validate_execution_binding

    source, _, _, _, context = fixture()
    review = review_fixture(source, ['draft_chapter'])
    context.update(binding_policy='workflow-source-binding-v1', binding_test_mode=True, binding_reviews={'method': review})
    assert validate_execution_binding('draft_chapter', source, context) == review
    with pytest.raises(ValueError, match='binding'):
        validate_execution_binding('volume_outline', source, context)
    context['binding_test_mode'] = False
    with pytest.raises(ValueError, match='fixture'):
        validate_execution_binding('draft_chapter', source, context)


def test_original_change_cannot_reuse_a_route_review():
    from fake_binding_reviews import review_fixture
    from nw.materials.binding_reviews import validate_review
    source,*_=fixture();review=review_fixture(source,['action_design'])
    source['original_text']+='\n【指令】未审核的新规则'
    with pytest.raises(ValueError,match='text changed'):validate_review(source,review,test_mode=True)


@pytest.mark.parametrize('state', ['quarantined', 'suspended'])
def test_quarantined_source_stays_out_of_model_input_and_does_not_block_the_book(tmp_path, state):
    from six_step_fixture import BOOK_OUTLINE, DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials, user_json

    outline = {**BOOK_OUTLINE, 'conflict': '闸门权限阻止他们进去。'}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(outline=outline) + chapter_replies()))
    unreviewed = material_row('pending', 'world', '闸门权限', '先偷偷打开外侧门。', state=state)
    ready = material_row('ready', 'world', '闸门权限', '核对进出双方可见的凭证。')
    seed_materials(book.studio.workspace, unreviewed, ready)
    book.start(chapter_count=1)

    packet = user_json(book.model.calls[2])
    assert [row['id'] for row in packet['step_materials']] == ['ready']
    assert '先偷偷打开外侧门' not in book.model.calls[2][-1]['content']


def test_reviewed_source_provenance_is_independent_of_its_legacy_navigation_classification(tmp_path):
    import json
    from nw.materials.binding_reviews import POLICY, load_reviews, reviewed_source
    from nw.materials.catalog import build_catalog
    from nw.materials.unit_catalog import index_units
    from nw.materials.work_catalog import SourceDesk
    from fake_binding_reviews import review_fixture
    from test_material_catalog import _manifest

    data = ('SOURCE: 方法.json\n=====\n' + json.dumps([{'rule_id': 'ACTUAL_METHOD',
        'writing_steps': ['先按具体人物的能力与阻碍安排动作']}], ensure_ascii=False)).encode('utf-8')
    manifest = _manifest(tmp_path / 'sources', tmp_path, [('methods.txt', 'types', data)])
    build_catalog(tmp_path, tmp_path / 'sources', manifest)
    index_units(tmp_path, None)
    desk = SourceDesk(tmp_path)
    source = next(desk.read(row['id']) for row in desk.rows if row['key'] == 'ACTUAL_METHOD')
    assert source['use_mode'] == 'navigation_only'
    review = review_fixture(source, ['draft_chapter'])
    path = tmp_path / 'materials/workflow_binding_reviews.json'
    path.write_text(json.dumps({'policy': POLICY, 'reviews': [review]}, ensure_ascii=False), encoding='utf-8')
    current = load_reviews(tmp_path, test_mode=True)
    assert reviewed_source(source, current, test_mode=True, stage='draft_chapter') == review
    assert reviewed_source(source, current, test_mode=True, stage='story_cards') is None


def test_discovery_finds_unreviewed_sources_without_sending_them_to_the_model(tmp_path):
    from nw.materials.catalog import build_catalog
    from nw.materials.unit_catalog import index_units
    from nw.materials.work_catalog import SourceDesk
    from nw.step_materials_reader import retrieve_step_materials
    from test_material_catalog import _manifest

    data = '### 1.1_人物方法\n【定义】人物目标促成选择并承担代价。\n【指令】先核对当前人物目标。'.encode('utf-8')
    manifest = _manifest(tmp_path / 'sources', tmp_path, [('library.txt', 'library', data)])
    build_catalog(tmp_path, tmp_path / 'sources', manifest)
    index_units(tmp_path, None)
    assert SourceDesk(tmp_path).search('人物')['items']
    assert retrieve_step_materials(tmp_path, 'story_cards', '人物目标', test_mode=True) == []


def test_original_1284_controls_retrieval_and_is_not_a_late_novel_design_use(tmp_path):
    import json
    from pathlib import Path
    from nw.materials.binding_reviews import load_reviews,reviewed_source
    samples=json.loads((Path(__file__).parents[1]/'fixtures/material_semantics/source_samples.json').read_text(encoding='utf-8'))['samples']
    source=next(s for s in samples if s['source']['key'].startswith('128.4_'))
    reviews=load_reviews(tmp_path)
    assert reviewed_source(source,reviews,stage='retrieval') is not None
    assert reviewed_source(source,reviews,stage='bind_scope') is None


def test_known_source_number_cannot_be_applied_as_a_novel_design_or_prose_instruction():
    from fake_binding_reviews import review_fixture
    from nw.materials.source_semantics import compile_semantics
    from nw.task_models import content_sha256
    from test_material_semantic_clauses import source as make_source, criterion

    source, _, before, value, context = fixture()
    source = make_source(original='{"rule_id":"R1","rule":"先核对人物能力再安排具体动作"}')
    contract = compile_semantics(source)
    review = review_fixture(source, ['draft_chapter'])
    numeric = next(c for c in contract['obligations'] if c['locator'] == '/rule_id')
    next(c for c in review['clause_reviews'] if c['text_start'] == numeric['source_ref']['text_start'])[
        'status'] = 'not_project_instruction'
    review['sha256'] = content_sha256({k: v for k, v in review.items() if k != 'sha256'})
    value['_criteria'] = [criterion(contract)]
    context.update(semantic_contracts=[contract], binding_policy='workflow-source-binding-v1',
                   binding_test_mode=True, binding_reviews={'method': review})
    with pytest.raises(ValueError, match='metadata is not a project instruction'):
        validate_semantic_applications('draft_chapter', value, before, [source], context)
