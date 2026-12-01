from nw.step_materials_reader import retrieve_step_materials

from six_step_fixture import material_row, seed_materials


def test_plot_reference_lookup_keeps_current_matches_and_excludes_workflow_instructions(tmp_path):
    plot = material_row('plot', 'plot', '主线转折', '主线转折要使之前的选择变得有代价。')
    old = material_row('old', 'material_selection', '主线转折', '先走第二轮强制资料匹配。')
    prose = material_row('prose', 'expression', '主线转折', '换长短句来降低信息密度。')
    seed_materials(tmp_path, old, prose, plot)

    result = retrieve_step_materials(tmp_path, 'book_outline', '主线转折', test_mode=True)
    assert [(row['id'], row['excerpt']) for row in result] == [('plot', plot['meaning'])]
