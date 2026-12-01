import json

import pytest

from nw.materials.semantic_application import unresolved_issues
from nw.materials.source_semantics import compile_semantics
from nw.step_materials_reader import retrieve_step_materials

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials, user_json
from test_material_semantic_clauses import source


@pytest.mark.parametrize('original', [
    '{"rule":"先核对人物能力再安排动作","unknown_native_field":"未核定原义的原始字段"}',
    '【未核定用途】本字段的创作用途尚未确认\n【指令】先核对人物能力再安排动作',
    '本段原义角色尚未解释\n【指令】先核对人物能力再安排动作',
])
def test_unresolved_original_has_exact_text_and_issues_without_guessing_a_definition(original):
    item = source(original=original)
    contract = compile_semantics(item)
    obligations = contract['obligations']
    assert any(unresolved_issues(contract, o['id']) for o in obligations)
    assert any(o['value'] == '先核对人物能力再安排动作' and not unresolved_issues(contract, o['id'])
               for o in obligations)
    for o in obligations:
        ref = o['source_ref']
        quoted = original[ref['text_start']:ref['text_end']]
        assert (json.loads(quoted) if original.startswith('{') else quoted) == o['value']


@pytest.mark.parametrize('other_state', ['quarantined', 'suspended', 'blocked'])
def test_unconfirmed_source_cannot_become_a_current_reading_reference(tmp_path, other_state):
    title = '动作先查边界'
    ready = material_row('ready', 'expression', title, '先看场景中的人物能做什么。')
    pending = material_row('pending', 'expression', title, '一个未核定的例外。', state=other_state)
    report = seed_materials(tmp_path, ready, pending)
    assert report['unenabled_rows'] == 1 and report['zero_loss_verified']
    [reference] = retrieve_step_materials(tmp_path, 'draft_chapter', title, test_mode=True)
    assert reference['id'] == 'ready' and reference['excerpt'] == ready['meaning']


def test_empty_reference_read_does_not_request_a_not_applicable_receipt(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    row = material_row('unknown', 'plot', '开篇', '该条用途尚未核准。', state='quarantined')
    seed_materials(book.studio.workspace, row)
    book.start(chapter_count=1)
    for call in book.model.calls[1:5]:
        request = user_json(call)
        assert '_criteria' not in request
        assert not any(ref['id'] == 'unknown' for ref in request.get('step_materials', []))
