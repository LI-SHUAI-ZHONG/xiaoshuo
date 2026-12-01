from copy import deepcopy

import pytest

from nw.materials.governance_contracts import compile_governance
from test_material_governance_execution import DOCUMENTS


def runtime():
    return {'contract':compile_governance(deepcopy(DOCUMENTS)),
            'status':'ready','pins':[],'dependency_checks':[]}


def test_source_and_author_rules_have_separate_fields_in_the_real_model_input(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials, user_json

    hard = '全书必须保留作者已确认的开场地点。'
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    reference = material_row('opening', 'opening', '开篇', '开篇也可以从敲门的声音切入。')
    seed_materials(book.studio.workspace, reference)
    book.start(chapter_count=1, constraints=hard)
    packet = user_json(book.model.calls[1])
    assert packet['brief']['constraints'] == hard
    assert packet['step_materials'][0]['excerpt'] == reference['meaning']
    assert packet['project_card_reference']['card']['author_constraints'] == hard


def test_current_type_preferences_are_frozen_references_for_model_after_reopen(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.create(genre_ids=['GENRE_DUSHI', 'GENRE_XUANYI'], mechanism_ids=['PLOT_MECHANISM_UPGRADE'])
    book.confirm_card()
    book.reopen()
    book.choose_direction()
    outline, cast = map(user_json, book.model.calls[1:3])

    assert outline['project_card_reference'] == cast['project_card_reference']
    persisted = outline['project_card_reference']['card']
    assert [row['id'] for row in persisted['genres']] == ['GENRE_DUSHI', 'GENRE_XUANYI']
    assert any(option['id'] == 'PLOT_MECHANISM_UPGRADE' for option in persisted['preferences'])


@pytest.mark.parametrize('options', [
    {'genre_ids': [None]}, {'genre_ids': 'GENRE_DUSHI'}, {'genre_ids': ['GENRE_MISSING']},
    {'genre_ids': ['GENRE_DUSHI', 'GENRE_XUANYI', 'GENRE_WUXIA', 'GENRE_YANQING']},
])
def test_invalid_wizard_choices_are_rejected_before_project_or_model_creation(tmp_path, options):
    from six_step_fixture import DesktopBook, RecordingModel

    book = DesktopBook(tmp_path, RecordingModel([]))
    with pytest.raises(ValueError):
        book.create(**options)
    assert not book.model.calls


def test_new_preference_does_not_rewrite_a_historical_project_card(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, user_json

    model = RecordingModel(book_replies()[:1] * 2)
    book = DesktopBook(tmp_path, model)
    book.create(constraints='开篇保留两个互相冲突的日期。')
    book.confirm_card()
    first = user_json(model.calls[0][:-1])['project_card_reference']
    book.create(constraints='开篇先写验印。')
    book.confirm_card()
    second = user_json(model.calls[1][:-1])['project_card_reference']
    assert first['card']['author_constraints'] == '开篇保留两个互相冲突的日期。'
    assert second['card']['author_constraints'] == '开篇先写验印。'
    assert first['card']['project_id'] != second['card']['project_id']
