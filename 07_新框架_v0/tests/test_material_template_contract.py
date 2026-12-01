"""Minimum editable deliverables and stable identities in the live planning steps."""
import json

import pytest

from nw.workflow_v2 import (
    _chapter_cast, _validate_book_outline, _validate_chapter_card, _validate_story_cards, _validate_volume_outline,
)
from six_step_fixture import (
    BOOK_OUTLINE, CHAPTER, STORY_CARDS, VOLUME, DesktopBook, RecordingModel, book_replies, chapter_replies,
    user_json, work_items,
)


@pytest.mark.parametrize(('validate', 'output'), [
    (_validate_book_outline, BOOK_OUTLINE),
    (_validate_volume_outline, VOLUME),
    (_validate_story_cards, STORY_CARDS),
    (_validate_story_cards, {'character_cards': [{'name': '严婶', 'text': '先认印再认字。'}]}),
    (_validate_chapter_card, CHAPTER),
    (_validate_chapter_card, {'text': '等收到信再决定要不要出门。'}),
])
def test_readable_deliverables_are_sufficient_for_current_planning(validate, output):
    validate(output)


@pytest.mark.parametrize('validate', [_validate_book_outline, _validate_volume_outline, _validate_chapter_card])
@pytest.mark.parametrize('output', [{}, {'title': '只有标题'}, {'text': '  '}, {'text': {'placeholder': '未完成'}}])
def test_outline_and_chapter_require_actual_content(validate, output):
    with pytest.raises(ValueError):
        validate(output)


@pytest.mark.parametrize(('edit', 'error'), [
    ({'character_cards': []}, '人物卡'),
    ({'character_cards': {'name': '小任'}}, '人物卡'),
    ({'character_cards': [{'text': '有故事但无姓名。'}]}, '人物卡'),
    ({'character_cards': [{'name': '小任'}]}, '人物卡'),
    ({'world_cards': '世界规则'}, '设定卡'),
    ({'world_cards': [{'title': '仅名称'}]}, '设定卡'),
    ({'world_cards': [{'title': '权限', 'limits': [None]}]}, '设定卡'),
])
def test_story_card_validation_checks_real_identity_and_readable_settings(edit, error):
    with pytest.raises(ValueError, match=error):
        _validate_story_cards({**STORY_CARDS, **edit})


@pytest.mark.parametrize('choice', ['ren', '小任'])
def test_chapter_resolves_its_viewpoint_by_existing_id_or_unique_name(choice):
    characters = [{'card_id': 'ren', 'body': {'name': '小任'}}, {'card_id': 'qiao', 'body': {'name': '老乔'}}]
    pov, cast, new = _chapter_cast({'pov': choice, 'characters': ['老乔', '不存在', '老乔']}, characters, 1)
    assert (pov, cast, new) == ('ren', ['ren', 'qiao'], [])


@pytest.mark.parametrize('pov', ['未知', '小任', ''])
def test_chapter_does_not_guess_an_unknown_or_ambiguous_viewpoint(pov):
    characters = [{'card_id': ident, 'body': {'name': '小任'}} for ident in ('first', 'second')]
    with pytest.raises(ValueError, match='视角'):
        _chapter_cast({'pov': pov}, characters, 1)


def test_new_character_cannot_replace_an_existing_id():
    characters = [{'card_id': 'ren', 'body': {'name': '小任'}}]
    candidate = {'pov': 'ren', 'new_character_cards': [{'id': 'ren', 'name': '另一个人', 'text': '过来递信。'}]}
    with pytest.raises(ValueError, match='重复'):
        _chapter_cast(candidate, characters, 1)


def test_chapter_story_beats_keep_order_in_writer_without_action_sequence_gate(tmp_path):
    beats = ['小任询问第一份收条。', '老乔才拿出第二张签名。']
    chapter = {**CHAPTER, 'plot_beats': beats}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(chapter=chapter) + chapter_replies()))
    book.start(chapter_count=1)
    scene = json.loads(work_items(user_json(book.model.calls[5]))['scene:scene_ch1_1'])

    assert scene['plot_beats'] == beats
    assert 'action_choices' not in scene
    assert all('action_design' not in card for card in book.cards())
