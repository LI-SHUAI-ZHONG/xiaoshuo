import pytest

from six_step_fixture import DesktopBook, RecordingModel, user_json, world_replies


@pytest.mark.parametrize('history', [
    '港历12年，港议会开通东栈航路，北港由创始期转入扩张期。',
    '东栈航路开通后，北港由创始期转入扩张期。具体纪年待查。',
], ids=['dated', 'relative'])
def test_history_passes_through_the_actual_outline_without_inventing_precision(tmp_path, history):
    rule = '白沙航道在扩张期从封闭改为通航。'
    book = DesktopBook(tmp_path, RecordingModel(world_replies({'history': history, 'rule': rule})))
    book.start(chapter_count=1)

    for call in book.model.calls[3:5]:
        world = user_json(call)['world_cards'][0]
        assert world['history'] == history
        assert world['rule'] == rule
    assert book.cards()['ferry']['body']['history'] == history
