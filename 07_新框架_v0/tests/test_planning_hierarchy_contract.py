import pytest

from six_step_fixture import (
    BOOK_OUTLINE, CHAPTER, FINAL_GATE, VOLUME, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json,
)


@pytest.mark.parametrize('single_volume', [True, False])
def test_outline_hierarchy_uses_the_saved_parent_at_each_scope(tmp_path, single_volume):
    outline = {**BOOK_OUTLINE, 'single_volume': single_volume}
    responses = book_replies(outline=outline)
    book = DesktopBook(tmp_path, RecordingModel(responses + chapter_replies()))
    page = book.start(chapter_count=1)

    chapter_input = user_json(book.model.calls[len(responses) - 1])
    assert chapter_input['chapter_index'] == 1
    assert chapter_input['book_outline']['text'] == outline['text']
    assert chapter_input['volume_outline']['text'] == (outline if single_volume else VOLUME)['text']
    assert chapter_input['volume_outline'].get('reused_from_book', False) is single_volume
    assert page['job']['step'] == FINAL_GATE
    active = book.cards()
    assert active['chapter_1']['body']['text'] == CHAPTER['text']
    assert active['scene_ch1_1']['body']['pov'] == 'ren'
    assert set(active) == {'book_outline', 'volume_1', 'chapter_1', 'scene_ch1_1', 'ferry', 'ren', 'qiao'}
