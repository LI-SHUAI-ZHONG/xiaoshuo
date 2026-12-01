import pytest

from nw.materials.phase_routes import ORDER
from nw.materials.step_organizer import audit_step_materials, load_rules
from nw.step_materials_reader import read_step_manifest, retrieve_step_materials, step_usage_rules

from six_step_fixture import material_row, seed_materials


@pytest.mark.parametrize(('step', 'profile', 'query'), [
    ('book_outline', 'type_identity', '题材与读者承诺'),
    ('story_cards', 'static_relation', '人物信任与信息差'),
    ('volume_outline', 'type_transition', '分卷节奏推进'),
    ('chapter_card', 'knowledge', '本章的视角与知情边界'),
    ('draft_chapter', 'expression', '对白潜台词'),
    ('review_and_update', 'dynamic_relation', '状态与关系变化'),
])
def test_current_step_manifest_delivers_its_reference_text(tmp_path, step, profile, query):
    row = material_row('source', profile, query, query + '：只采用能改变场上处境的细节。')
    seed_materials(tmp_path, row)

    manifest = read_step_manifest(tmp_path, step, test_mode=True)
    assert manifest['step_id'] == step
    assert step_usage_rules(step)
    result = retrieve_step_materials(tmp_path, step, query, test_mode=True)
    assert [item['excerpt'] for item in result] == [row['meaning']]
    assert result[0]['stage'] == 'step_functional'


def test_organizer_counts_multi_target_material_only_once_in_coverage(tmp_path):
    line = material_row('shared', 'plot', '主线开篇、分卷推进与章节转折', '交代每卷代价如何引向下一章。')
    legacy = material_row('legacy', 'material_selection', line['key'], '旧资料挑选流程说明。')
    coverage = seed_materials(tmp_path, line, legacy)

    rules = load_rules()
    assert tuple(rules['workflow_execution_order']) == ORDER
    assert coverage['assigned_unique_rows'] == coverage['multi_assigned_rows'] == 1
    assert coverage['general_pool_rows'] == 1
    assert coverage['zero_loss_verified']
    report = audit_step_materials(tmp_path / 'materials_by_step', rules)
    assert report['all_passed'], report
    for stage in ('book_outline', 'volume_outline', 'chapter_card'):
        assert [r['id'] for r in retrieve_step_materials(tmp_path, stage, '分卷推进', test_mode=True)] == ['shared']
