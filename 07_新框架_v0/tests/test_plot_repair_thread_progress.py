"""A scheduled subplot locates its latest accepted chapter, never a guessed payoff."""
from copy import deepcopy

from nw.chapter_planning import recent_chapter_history
from nw.plot_review import previous_volume_basis
from nw.story_threads import actual_arc_history
from nw.substep_pipeline import compile_sub3a_briefing, compile_sub3c_rolling_briefing


def chapter(n, actual='', **fields):
    return {'kind': 'chapter', 'card_id': f'chapter_{n}',
            'body': {'updated_at_chapter': n, 'actual_summary': actual, **fields}}


def test_rolling_reaches_an_old_chapter_only_for_current_arcs():
    arcs = [{'id': 'boat', 'title': '渡船', 'chapter_range': '15-20'},
            {'id': 'mill', 'title': '磨坊', 'chapter_range': '25-30'}]
    volume = {'kind': 'volume', 'card_id': 'volume_1', 'body': {
        'sub_arcs': arcs,
        'detailed_chapters': [
            {'chapter_index': 1, 'sub_arc_ids': 'boat'},
            {'chapter_index': 3, 'sub_arc_ids': ['boat'], 'chapter_gain_or_shift': '计划收回船只'},
            {'chapter_index': 4, 'sub_arc_ids': ['mill']},
            {'chapter_index': 5, 'sub_arc_ids': ['boat']},
            {'chapter_index': 6, 'sub_arc_ids': ['boat']},
            {'chapter_index': 15, 'sub_arc_ids': ['boat']},
        ]}}
    cards = [volume, chapter(3, '船主拒绝交船，双方只谈定了租期。'), chapter(1, '渡口来了客人。'),
             chapter(4, '磨坊旧事'), chapter(5, consequence='尚未写成'), chapter(6, '定稿正文约71字'),
             *[chapter(n, f'近况{n}') for n in range(7, 15)], chapter(15, '未来章节')]
    old = deepcopy(cards)
    recent = recent_chapter_history([c for c in cards if c['kind'] == 'chapter'], before=15)
    history = actual_arc_history(cards, arcs, before=15, start=16, end=20, shown=recent)
    text = compile_sub3c_rolling_briefing({'start_chapter': 16, 'end_chapter': 20, 'sub_arcs': arcs,
                                          'recent_chapter_summaries': recent, 'sub_arc_history': history})
    assert old == cards
    assert 'boat 渡船｜第3章定稿实况' in text
    assert text.count('船主拒绝交船，双方只谈定了租期。') == 1
    for wrong in ('计划收回船只', '渡口来了客人', '磨坊旧事', '尚未写成', '未来章节', '支线已兑现'):
        assert wrong not in text


def test_next_volume_carries_only_relevant_older_progress_and_does_not_duplicate_recent_text():
    arcs = [{'id': 'A', 'title': '修桥', 'volume_indices': [1, 3]},
            {'id': 'B', 'title': '赎船', 'volume_indices': [1, 2]},
            {'id': 'C', 'title': '组队', 'volume_indices': [2, 3]}]
    book = {'kind': 'plot', 'card_id': 'book_outline', 'body': {'sub_arcs': arcs}}
    first = {'kind': 'volume', 'card_id': 'volume_1', 'body': {'detailed_chapters': [
        {'chapter_index': 1, 'sub_arc_ids': ['A']}, {'chapter_index': 2, 'sub_arc_ids': ['B']}]}}
    second = {'kind': 'volume', 'card_id': 'volume_2', 'body': {
        'ending_shift': '原拟选定队长',
        'detailed_chapters': [{'chapter_index': n} for n in range(3, 9)]}}
    cards = [book, first, second, chapter(1, '桥只修好了一半。'), chapter(2, '不相关的船只。'),
             *[chapter(n, f'比赛{n}') for n in range(3, 8)],
             chapter(8, '队长人选仍未定。', sub_arc_ids=['C']), chapter(9, '未来实绩', sub_arc_ids=['A'])]
    basis = previous_volume_basis(cards, 2, before=9)
    text = compile_sub3a_briefing({'book_outline': book['body'], 'volume_index': 3,
                                   'previous_volume_summary': basis})
    assert 'A 修桥｜第1章定稿实况' in text and '桥只修好了一半。' in text
    assert 'C 组队｜第8章定稿实况' in text and text.count('队长人选仍未定。') == 1
    assert '不相关的船只。' not in text and '未来实绩' not in text


def test_group_same_chapter_and_skip_colliding_volume_local_ids_and_missing_evidence():
    arcs = [{'id': 'A', 'title': '修桥'}, {'id': 'B', 'title': '找人'},
            {'id': 'sub_arc_1', 'title': '修船'}]
    volume = {'kind': 'volume', 'body': {
        'sub_arcs': [{'id': 'sub_arc_1', 'title': '另一卷局部编号'}],
        'detailed_chapters': [{'chapter_index': 5, 'sub_arc_ids': ['sub_arc_1']},
                              {'chapter_index': 7, 'sub_arc_ids': ['A']}]}}
    cards = [volume, chapter(4, '在桥边遇见失踪的工匠。', sub_arc_ids=['A', 'B']),
             chapter(5, '旧卷同号'), chapter(7, '无关内容', sub_arc_ids=[])]
    text = '\n'.join(actual_arc_history(cards, arcs, before=8))
    assert text.count('在桥边遇见失踪的工匠。') == 1 and 'A 修桥、B 找人' in text
    assert '旧卷同号' not in text and '无关内容' not in text
    assert actual_arc_history([volume, chapter(7, consequence='尚未定稿')], arcs) == []
    assert actual_arc_history([volume, chapter(7, '隔壁故事')], []) == []
