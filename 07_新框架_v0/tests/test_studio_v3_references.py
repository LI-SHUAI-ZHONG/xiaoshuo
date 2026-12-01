"""Corpus references reach real design calls with bounded evidence and authority."""
import pytest

from nw.materials.author_references import author_stage_input


def reference():
    return {'id': 'r1', 'book_id': 'b1', 'status': 'approved', 'slot': 'world',
            'option_key': 'world.limits', 'stages': ['world_design'],
            'usage_text': '先展示力量限制，再让人物作出有代价的选择。',
            'evidence': {'quote': '甲' * 800, 'start': 12, 'end': 812},
            'entire_chapter': '绝不传递整章', 'author_approval': True}


def test_reference_is_bounded_and_does_not_acquire_fact_or_gate_authority():
    row = reference()
    package = {'governance_inputs': {'world_design': {'author_references': [row]}}}
    packet = author_stage_input(package, 'world_design')
    delivered = packet['author_references'][0]
    assert delivered['evidence'] == {'start': 12, 'end': 812, 'quote': '甲' * 400}
    assert 'entire_chapter' not in delivered and 'author_approval' not in delivered
    assert packet['method_priority'] == 'design_ready'
    assert len(row['evidence']['quote']) == 800
    assert author_stage_input(package, 'character_design') == {}


@pytest.mark.parametrize('patch', [
    {'status': 'draft'}, {'stages': ['character_design']}, {'evidence': {}}, {'book_id': ''},
])
def test_invalid_or_unapproved_examples_fail_closed(patch):
    row = {**reference(), **patch}
    with pytest.raises(ValueError, match='AUTHOR_REFERENCES'):
        author_stage_input({'governance_inputs': {'world_design': {'author_references': [row]}}}, 'world_design')


def test_upgrade_requires_an_immutable_version():
    raw = {'upgrade_references': [reference()]}
    with pytest.raises(ValueError, match='version'):
        author_stage_input({'governance_inputs': {'world_design': raw}}, 'world_design')
    raw['upgrade_references'][0]['version'] = 2
    assert author_stage_input({'governance_inputs': {'world_design': raw}}, 'world_design')['upgrade_references'][0]['version'] == 2


def test_story_card_request_gets_excerpt_without_copying_whole_reference_chapter(tmp_path, monkeypatch):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, seed_corpus_references, user_json

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    seed_corpus_references(book.library, monkeypatch)
    book.start(chapter_count=1, genre_ids=['GENRE_XUANHUAN'])
    packet = user_json(book.model.calls[2])
    refs = packet['corpus_method_references']
    world = next(ref for ref in refs if '组织铁律' in ref['key'])
    assert '凡入内院者，必以本命灵骨铭刻戒律' in world['excerpt']
    assert '世间生灵体生异骨' not in book.model.calls[2][-1]['content']
    assert world['method_id'] not in book.model.calls[4][-1]['content']
