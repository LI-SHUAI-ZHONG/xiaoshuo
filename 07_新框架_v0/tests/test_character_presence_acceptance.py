"""Accepted scene evidence is distinct from the planned roster and the state delta."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from nw.card_updater import _infer_lifecycle_update
from nw.materials.cast_appearances import (
    _fact_review_people, accepted_presence_history, accepted_scene, planning_history,
)
from nw.story_state import current_head, revision_state
from six_step_fixture import (
    CHAPTER, FINAL_GATE, STORY_CARDS, DesktopBook, RecordingModel,
    book_replies, chapter_replies, draft_operations, user_json,
)


def test_only_confirmed_appearances_activate_cast_and_prove_growth(tmp_path):
    cards = deepcopy(STORY_CARDS)
    ren, qiao = cards['character_cards']
    for card in (ren, qiao):
        card.update(lifecycle_status='unintroduced', arc_milestones=[
            {'stage': '拒绝替人签字', 'trigger': '有人要求代签', 'status': 'active'},
            {'stage': '当众作证', 'trigger': '复查', 'status': 'planned'},
        ])
    chapter = {**CHAPTER, 'arc_beat': '小任和老乔拒绝替人签字'}
    prose = '[FAKE] 小任推开印泥：“我不替人签字。”名册的末行写着老乔已调往北港。'
    replies = chapter_replies(text=prose, extract=draft_operations(
        {'entity_id': 'qiao', 'predicate': 'location', 'new_value': '北港', 'quote': '老乔已调往北港'}))
    replies[-1] = {'findings': [], 'cast_presence': [
        {'actor': 'ren', 'mode': 'speech', 'quote': '小任推开印泥：“我不替人签字。”',
         'reason': '本人当面拒签', 'completed_stage': '拒绝替人签字'},
        {'actor': 'qiao', 'mode': 'mentioned', 'quote': '名册的末行写着老乔已调往北港。',
         'reason': '只在名册中提及', 'completed_stage': '拒绝替人签字'},
    ]}
    model = RecordingModel(book_replies(cards=cards, chapter=chapter) + replies + [CHAPTER] + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=2)
    assert user_json(model.calls[8])['cast_to_check']['ren']['stage'] == '拒绝替人签字'
    with book.open() as store:
        before = current_head(store)
        assert not accepted_presence_history(store, before)['onstage']
    book.decide(FINAL_GATE, 'accept')
    with book.open() as store:
        head = current_head(store)
        state = revision_state(store, head)
        assert accepted_presence_history(store, head) == {
            'onstage': {'ren': [1]}, 'mentioned': {'qiao': [1]}, 'unverified_chapters': [],
        }
        assert not accepted_presence_history(store, before)['onstage']
        scene_id, slot = next(iter(state['slots'].items()))
        assert slot['reviewed_cast']['onstage'] == ['ren']
        for person in accepted_scene(store, scene_id, slot)['people']:
            assert prose[person['start']:person['end']] == person['quote']
        assert planning_history(store, state, head=head)['first_positions'] == {'ren': [1, 1]}
    saved = book.cards()
    assert saved['qiao']['body']['last_known_location'] == '北港'
    assert saved['qiao']['body']['lifecycle_status'] == 'unintroduced'
    assert saved['qiao']['body']['arc_milestones'][0]['status'] == 'active'
    assert saved['ren']['body']['lifecycle_status'] == 'active'
    assert [m['status'] for m in saved['ren']['body']['arc_milestones']] == ['done', 'active']


def test_no_review_rows_is_not_evidence_of_appearance_or_growth(tmp_path):
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['arc_milestones'] = [{'stage': '主动担下赔偿', 'status': 'active'}]
    chapter = {**CHAPTER, 'arc_beat': '小任主动担下赔偿'}
    replies = book_replies(cards=cards, chapter=chapter) + chapter_replies() + [CHAPTER] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=2)
    book.decide(FINAL_GATE, 'accept')
    with book.open() as store:
        assert accepted_presence_history(store, current_head(store)) == {
            'onstage': {}, 'mentioned': {}, 'unverified_chapters': [1],
        }
    assert book.cards()['ren']['body']['arc_milestones'][0]['status'] == 'active'


def test_uncertain_missing_duplicate_or_unlocated_claims_do_not_count():
    draft = SimpleNamespace(text='老乔吹了声哨。小任没来。老乔吹了声哨。阿周端来一碗汤。')
    candidates = {name: {'name': name} for name in ('小任', '老乔', '阿周', '阿宁', '阿三')}
    rows = [
        {'actor': '老乔', 'mode': 'action', 'quote': '老乔吹了声哨。', 'reason': '重复的短句'},
        {'actor': '小任', 'mode': 'visible', 'quote': '小任', 'reason': '只有名字'},
        {'actor': '阿宁', 'mode': 'speech', 'quote': '我到了。', 'reason': '正文里找不到'},
        {'actor': '阿三', 'mode': 'unknown', 'quote': '', 'reason': '未知'},
        {'actor': '阿周', 'mode': 'action', 'quote': '阿周端来一碗汤。', 'reason': '本人送汤'},
    ]
    review = _fact_review_people(draft, candidates, rows)
    assert not review['complete'] and [row['actor'] for row in review['people']] == ['阿周']
    assert not _fact_review_people(draft, candidates, [*rows, rows[-1]])['people']


@pytest.mark.parametrize('predicate, value, expected', [
    ('lifecycle_status', '离去三日后回来', None), ('lifecycle_status', '失踪，疑似死亡', None),
    ('physical_state', '并未被杀', None), ('lifecycle_status', '暂时退场', None),
    ('lifecycle_status', 'dead', 'dead'), ('lifecycle_status', 'retired', 'retired'),
])
def test_temporary_or_unconfirmed_absence_is_not_permanent(predicate, value, expected):
    assert _infer_lifecycle_update(predicate, value) == expected
