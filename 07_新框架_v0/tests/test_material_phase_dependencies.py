from nw.materials.phase_routes import ORDER, REQUIRES
from nw.materials.step_organizer import load_rules
from nw.step_materials_reader import retrieve_step_materials

from six_step_fixture import material_row, seed_materials


def test_declared_step_dependencies_match_actual_material_blueprint():
    specs = load_rules()['steps']
    assert tuple(step['step_id'] for step in specs) == ORDER
    for index, spec in enumerate(specs):
        step = spec['step_id']
        assert tuple(spec['execution']['depends_on']) == REQUIRES[step]
        assert all(ORDER.index(parent) < index for parent in REQUIRES[step])
        assert spec['execution']['deliverables']


def test_duplicate_function_matches_do_not_displace_a_second_source(tmp_path):
    terms = '对白情绪环境'
    first = material_row('one', 'expression', '动作、对白与情绪', terms)
    second = material_row('two', 'expression', '感官与句式', terms + '写出动作。')
    seed_materials(tmp_path, first, second)

    result = retrieve_step_materials(tmp_path, 'draft_chapter', terms, limit=2, test_mode=True)
    assert {row['id'] for row in result} == {'one', 'two'}
    assert len(result) == 2
