from six_step_fixture import DesktopBook, RecordingModel, seed_corpus_references, user_json, work_items, world_replies


def test_world_reference_behaves_as_optional_method_and_model_world_is_carried_forward(tmp_path, monkeypatch):
    rule = '码头闸门只有当班抄录员和舵手同来才能开启。'
    book = DesktopBook(tmp_path, RecordingModel(world_replies({'rule': rule})))
    seed_corpus_references(book.library, monkeypatch)
    book.start(chapter_count=1, genre_ids=['GENRE_XUANHUAN'])

    model_input = user_json(book.model.calls[2])
    assert any('组织铁律' in row['key'] and '本命灵骨' in row['excerpt']
               for row in model_input['corpus_method_references'])
    for call in book.model.calls[5:7]:
        world = work_items(user_json(call))['card:ferry']
        assert rule in world
        assert '本命灵骨' not in world
