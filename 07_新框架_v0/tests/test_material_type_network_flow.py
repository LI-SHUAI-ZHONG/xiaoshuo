import pytest

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials, user_json


@pytest.mark.parametrize('types', [['GENRE_DUSHI'], ['GENRE_DUSHI', 'GENRE_XUANYI']])
def test_type_combination_reference_is_only_delivered_to_multiple_genres(tmp_path, types):
    key = 'GENRE_DUSHI 类型组合'
    combo = material_row('mix', 'type_combination', key, '融合时由主要题材承担读者承诺。')
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    seed_materials(book.studio.workspace, combo)
    book.start(chapter_count=1, genre_ids=types)

    packet = user_json(book.model.calls[1])
    assert [genre['id'] for genre in packet['project_card_reference']['card']['genres']] == types
    assert ('mix' in [row['id'] for row in packet.get('step_materials', [])]) == (len(types) > 1)
