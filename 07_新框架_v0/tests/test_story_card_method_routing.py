"""Approved craft references follow the card they teach, independent of catalog order."""
from copy import deepcopy

from nw.production_methods.sources import MethodReader, step_method_references
from nw.story_material_selection import select_story_materials
from nw.substep_pipeline import compile_sub2a_briefing, compile_sub2b_briefing
from six_step_fixture import DesktopBook, RecordingModel, seed_corpus_references


def test_world_and_cast_reference_order_does_not_change_combined_or_individual_briefs(tmp_path, monkeypatch):
    book = DesktopBook(tmp_path, RecordingModel([]))
    seed_corpus_references(book.library, monkeypatch)
    workspace = book.library.workspace
    genre = ['GENRE_XUANHUAN']
    refs = step_method_references(workspace, 'story_cards', genre)
    by_field = {row['output_fields'][0]: row for row in refs}
    world, cast = by_field['world_cards'], by_field['character_cards']
    assert '本命灵骨' in world['excerpt'] and '暗红朱砂' in cast['excerpt']
    for order in ([world, cast], [cast, world]):
        payload = {'corpus_method_references': order,
                   'step_materials': [{'key': str(i), 'use_for': '资料'} for i in range(4)],
                   'deconstruct_method_references': [{'key': '技法', 'excerpt': '留意前后差别。'}]}
        before = deepcopy(payload)
        combined = select_story_materials(payload, 'story_cards', profile=None)
        assert combined['corpus_method_references'] == [world, cast]
        assert sum(len(combined[key]) for key in payload) == 4
        a = select_story_materials(payload, '2A', profile=None)
        b = select_story_materials(payload, '2B', profile=None)
        assert a['corpus_method_references'] == [world]
        assert b['corpus_method_references'] == [cast]
        assert 'corpus_method_references' not in select_story_materials(payload, '2C', profile=None)
        world_brief, cast_brief = compile_sub2a_briefing(a), compile_sub2b_briefing(b, [])
        assert world['key'] in world_brief and cast['key'] not in world_brief
        assert cast['key'] in cast_brief and world['key'] not in cast_brief
        assert payload == before

    # Repeated recent methods for one card must not consume the retrieval window first.
    records = MethodReader(workspace).current_methods()
    source = next(row for row in records if row['id'] == cast['method_id'])
    many = [deepcopy(source) for _ in range(7)]
    for i, row in enumerate(many):
        row['body']['title'] += str(i)
    monkeypatch.setattr(MethodReader, 'current_methods', lambda self: [*many, *records])
    assert world in step_method_references(workspace, 'story_cards', genre, limit=2)
    assert step_method_references(workspace, 'story_cards', genre, limit=1, output_field='world_cards') == [world]
