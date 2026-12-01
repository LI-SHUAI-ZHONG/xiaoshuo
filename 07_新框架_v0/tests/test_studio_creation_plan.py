import pytest

from nw.materials.phase_routes import ORDER
from nw.studio.catalog import SIX_STEP_SLOT_STAGES

from six_step_fixture import DesktopBook, RecordingModel, book_replies, user_json


def test_wizard_saves_defined_choices_with_current_routes_and_sends_them_as_reference(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies()[:1]))
    initial = book.create(
        genre_ids=['GENRE_XUANYI', 'GENRE_XUANHUAN'], constraints='明示线索不得事后改写。',
        tone_ids=['TONE_SERIOUS'], style_ids=['STYLE_GRITTY'], narration_ids=['109.2'],
        world_ids=['31.1'], character_ids=['1.1'], structure_ids=['NARRATIVE_STRUCTURE_LINEAR'],
        mechanism_ids=['PLOT_MECHANISM_UPGRADE'],
    )
    plan = initial['novel']['wizard']['creation_plan']
    assert [row['id'] for row in plan['types']] == ['GENRE_XUANYI', 'GENRE_XUANHUAN']
    assert len(plan['preferences']) == 7
    for row in plan['preferences']:
        assert row['meaning'] and row['source_ref']['material_sha256']
        assert tuple(row['stages']) == tuple(SIX_STEP_SLOT_STAGES[row['slot']])
        assert set(row['stages']) <= set(ORDER)
    book.confirm_card()
    saved = user_json(book.model.calls[0][:-1])['project_card_reference']
    assert '参考' in saved['instruction']
    assert len(saved['card']['preferences']) == 7
    assert saved['card']['author_constraints'] == '明示线索不得事后改写。'


def test_incompatible_global_viewpoint_choices_fail_at_intake(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel([]))
    with pytest.raises(ValueError, match='单视角叙事.*多视角叙事'):
        book.create(structure_ids=['NARRATIVE_STRUCTURE_MULTI_POV', 'NARRATIVE_STRUCTURE_SINGLE_POV'])
    assert not book.model.calls


def test_distinct_style_preferences_are_guidance_without_output_resolutions(tmp_path):
    book = DesktopBook(tmp_path, RecordingModel(book_replies()[:1]))
    initial = book.create(style_ids=['STYLE_LIGHT', 'STYLE_GRITTY'])
    interactions = initial['novel']['wizard']['creation_plan']['preference_interactions']
    interaction, = interactions
    assert interaction['stages'] == ['draft_chapter']
    assert set(interaction['keys']) == {'style.STYLE_LIGHT', 'style.STYLE_GRITTY'}
    book.confirm_card()
    assert 'preference_resolutions' not in book.model.calls[0][0]['content']
