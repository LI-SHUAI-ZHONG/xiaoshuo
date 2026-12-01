import pytest

from nw.materials.phase_routes import ORDER, REQUIRES, phase_order, readiness, route_method
from nw.materials.step_organizer import load_rules
from nw.step_materials_reader import retrieve_step_materials

from six_step_fixture import material_row, seed_materials


def test_planning_scheduler_and_source_manifest_use_the_current_step_order():
    rules = load_rules()
    assert tuple(rules['workflow_execution_order']) == ORDER
    assert phase_order('book') == ['book_outline', 'story_cards', 'volume_outline', 'chapter_card']
    assert phase_order('volume') == ['volume_outline']
    assert phase_order('chapter') == ['chapter_card']
    assert tuple(phase_order('novel')) == ORDER


@pytest.mark.parametrize('step', ORDER[1:])
def test_readiness_tracks_actual_upstream_products(step):
    upstream = REQUIRES[step]
    assert readiness(step, {})['missing'] == list(upstream)
    products = {parent: {'text': '已定稿的上游内容。'} for parent in upstream}
    assert readiness(step, products)['state'] == 'ready'
    products[upstream[0]] = '缺少交付对象'
    assert readiness(step, products)['missing'] == [upstream[0]]


@pytest.mark.parametrize(('profile', 'stage', 'out_of_scope', 'key', 'text'), [
    ('world', 'story_cards', 'draft_chapter', '28.2_道具功能边界', '世界道具只凭盖过印的收据开锁。'),
    ('anchor', 'draft_chapter', 'story_cards', 'ID3.13', '用已撤回的许可造成动作停顿。'),
    ('anchor', 'draft_chapter', 'chapter_card', 'U3.17', '首次察觉的线索用可见细节落地。'),
    ('expression', 'draft_chapter', 'story_cards', '对白潜台词', '说半句并给同场人物实际回应空间。'),
    ('plot', 'chapter_card', 'story_cards', '板块48 章节结构#章节连续性', '章节用前章后果引出当前冲突。'),
    ('knowledge', 'chapter_card', 'draft_chapter', '板块59 视角规则', '只写当前人物经查证能知道的事。'),
    ('dynamic_relation', 'review_and_update', 'chapter_card', '关系回写', '定稿后对照具体人物选择核对关系变化。'),
    ('editor', 'review_and_update', 'book_outline', '剧情与人物一致性', '把结论核对到当前正文中的实际选择。'),
])
def test_reference_profiles_deliver_exact_text_only_where_enabled(tmp_path, profile, stage, out_of_scope, key, text):
    row = material_row('original', profile, key, text)
    seed_materials(tmp_path, row)

    [found] = retrieve_step_materials(tmp_path, stage, key, test_mode=True)
    assert (found['id'], found['key'], found['excerpt']) == ('original', key, text)
    assert not retrieve_step_materials(tmp_path, out_of_scope, key, test_mode=True)


@pytest.mark.parametrize('key', ['U1.1', 'U1.11', 'U2.1', 'U3.1', 'U3.17'])
def test_lookup_distinguishes_original_keys_with_a_common_writing_use(tmp_path, key):
    expected = material_row('specific', 'anchor', key, '写到动作或物件时，先用本场有用的可见变化。')
    other = material_row('other', 'anchor', 'U9.9', '行动描写使用另一个选项。')
    seed_materials(tmp_path, expected, other)
    found = retrieve_step_materials(tmp_path, 'draft_chapter', key, limit=1, test_mode=True)
    assert [row['id'] for row in found] == ['specific']


@pytest.mark.parametrize('profile', ['world', 'plot', 'anchor', 'type_transition'])
def test_method_routes_record_reference_authority_without_old_step_ids(profile):
    route = route_method({'source': {'profile': profile}, 'source_state': 'reference'})
    assert set(route['stages']) <= set(ORDER)
    assert route['source_state'] == 'reference'
    assert route['authority'] == 'optional_on_demand_reference'
    assert route['requires_by_stage'] == {step: list(REQUIRES[step]) for step in route['stages']}
