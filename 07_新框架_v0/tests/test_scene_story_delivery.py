"""[FAKE] Verify actual planner/writer/editor requests in a temporary desktop project."""
from copy import deepcopy
from dataclasses import asdict
import json

import pytest

from nw import substep_pipeline as sub
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.chapter_handoff import approved_experience, revision_package
from nw.context.stage_briefings import compile_review_or_revise_briefing
from nw.context.story import StoryProvider
from nw.director_handoff import align_chapter_delivery
from nw.models import Draft
from nw.scene_messages import draft_messages
from six_step_fixture import DesktopBook, FINAL_GATE, RecordingModel, VOLUME, book_replies, chapter_replies, draft_operations


ORIGINAL = '老乔接到收条，折好油纸，把纸上的名字指给小任看。'
RESULT = '小任认出了代签人的笔迹。'
DIRECTOR = {'pov': 'ren', 'characters': ['ren', 'qiao'], 'narrative_person': 'third_limited',
            'knowledge_boundary': '小任只看见收条正面。' * 56 + '她还不知道钱去了哪里。',
            'disclosure_order': '先见签字，才认出笔迹。'}
BEATS = [{'action_and_natural_turn': '小任找到老乔，问起收条。', 'knowledge_boundary': '小任只听说有张收条。'},
         {'action_and_natural_turn': '老乔指给她看签字，末笔往上挑。'}]


def _run_book(tmp_path, monkeypatch, *, split: bool, natural: bool, person: str = '') -> DesktopBook:
    detail = {'chapter_index': 1, 'event_progression': ORIGINAL, 'chapter_gain_or_shift': RESULT,
              'cast_events': [{'event_id': 'dock', 'participants': [
                  {'cast_id': 'ren', 'mode': '在场', 'basis': '当班值夜', 'action': '在纸上核对名字'},
                  {'cast_id': 'qiao', 'mode': '在场', 'basis': '代人收款', 'action': '出示收条'}]}]}
    volume = {**VOLUME, 'chapter_splits': [{'chapter_index': 1, 'mission': '早期分章记号'},
                                            {'chapter_index': 2, 'mission': '次日才揭开账款去向'}],
              'detailed_chapters': [detail]}
    chapter = {'chapter_script': BEATS, 'chapter_synopsis': '旧梗概重新折好油纸。', 'consequence': '错误结果'}
    director = deepcopy(DIRECTOR)
    if person:
        director.update(narrative_person='third_omniscient', secondary_pov_beats=[{'pov': 'qiao', 'beat': '老乔的内心独白'}])
    replies = book_replies(volume=volume)[:-1] + [director, chapter]
    if split:
        chapter['scene_splits'] = ['问起收条', '辨认签字']
        replies += chapter_replies(text='[FAKE] 小任问老乔借收条。')
    replies += chapter_replies(text='[FAKE] 她认得那一挑。')
    model = RecordingModel(replies)
    monkeypatch.setattr(sub, 'should_use_substeps', lambda *a, **kw: len(model.calls) == 4)
    monkeypatch.setattr('nw.context.briefing_compiler.should_use_natural_briefing', lambda *a, **kw: natural)
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1, narrative_person=person)
    assert not model.replies
    return book


@pytest.mark.parametrize('natural', [False, True])
def test_whole_chapter_reads_current_script_and_editor_can_check_original(tmp_path, monkeypatch, natural):
    book = _run_book(tmp_path, monkeypatch, split=False, natural=natural)
    view, script, writer, editor, extract, _ = [call[-1]['content'] for call in book.model.calls[4:]]
    for request in (view, script):
        assert ORIGINAL in request and RESULT in request
        assert '早期分章记号' not in request and '次日才揭开账款去向' not in request
    assert DIRECTOR['knowledge_boundary'] in script and DIRECTOR['knowledge_boundary'] in writer
    assert DIRECTOR['disclosure_order'] in writer
    assert '折好油纸' not in writer and '本章原定经过' not in writer and '错误结果' not in writer
    assert RESULT in writer and all(beat['action_and_natural_turn'] in writer for beat in BEATS)
    assert ORIGINAL in editor and RESULT in editor and BEATS[-1]['action_and_natural_turn'] in editor
    assert RESULT not in extract and '折好油纸' not in extract
    assert '她认得那一挑' in extract
    assert ORIGINAL in str(book.cards()['volume_1']['body'])
    with book.open() as store:
        assert not store.list('accepted')


@pytest.mark.parametrize('natural', [False, True])
def test_split_chapter_with_cast_only_last_call_receives_the_chapter_result(tmp_path, monkeypatch, natural):
    book = _run_book(tmp_path, monkeypatch, split=True, natural=natural)
    first, review1, _, _, last, review2, _, _ = [call[-1]['content'] for call in book.model.calls[6:]]
    for request in (first, review1):
        assert RESULT not in request and BEATS[1]['action_and_natural_turn'] not in request
        assert BEATS[0]['action_and_natural_turn'] in request
    for request in (last, review2):
        assert RESULT in request and '折好油纸' not in request
        assert BEATS[1]['action_and_natural_turn'] in request and BEATS[0]['action_and_natural_turn'] not in request
    assert BEATS[0]['knowledge_boundary'] in first and '还不知道钱去了哪里' not in first
    assert '小任问老乔借收条' in last
    for index in (6, 7, 10, 11):
        request = '\n'.join(message['content'] for message in book.model.calls[index])
        for unrelated in ('商战', '工位', '会议室', '开篇落点', '本场节拍档位', '筹码到手', '爽点预告', '简短收口切场',
                          '星月审稿手术刀卡', '私货打脸', '都市红线', '资金/积分平账', '禁止他心想', '防挑刺报账流水账'):
            assert unrelated not in request
    if natural:
        assert '本场参考字数' in last and '第 2/2 场' in last
        assert '本场分工' in book.model.calls[11][0]['content']
    cards = book.cards()
    assert 'planned_result' not in cards['scene_ch1_1']['body']
    assert cards['scene_ch1_2']['body']['planned_result'] == RESULT


@pytest.mark.parametrize('natural', [False, True])
def test_deleted_action_cannot_return_via_outline_synopsis_or_legacy_roadmap(natural):
    scene = sub.normalize_chapter_card({'scenes': [{'events': ORIGINAL}]})
    assert '折好油纸' not in str(scene['chapter_script'][0]['action_and_natural_turn'])
    scene.update(pov='ren', chapter_synopsis=ORIGINAL, plot_beats=[ORIGINAL])
    row = {'chapter_index': 1, 'version': 2, 'volume': 'volume_1', 'event_progression': ORIGINAL,
           'chapter_gain_or_shift': RESULT + '【作者】他明天会失踪。', 'event_conditions': '收条还在老乔手里。'}
    project = {'holder': 'ren', 'settings': [], 'facts': [], 'brief': None,
               'story_spine': {'chapter_roadmap_slot': ORIGINAL}, 'approved_chapter_fields': approved_experience(scene, row)}
    package = asdict(StoryProvider().build(project, {'card_id': 'scene', 'body': scene}))
    writer = compile_writer_briefing(package)
    review_pack = {**package, 'approved_review_chapter_outlines': [row]}
    original = deepcopy(review_pack)
    revision = compile_review_or_revise_briefing(review_pack, 'revise', '[FAKE] 这个字她认识。')
    draft = Draft('d', 'scene', 1, '[FAKE] 这个字她认识。', 'complete', 'r', 'now')
    messages, _ = draft_messages(review_pack, 'revise', draft, {}, None, '', (), use_natural_briefing=natural)
    for request in (writer, revision, json.dumps(revision_package(review_pack), ensure_ascii=False), messages[-1]['content']):
        assert '折好油纸' not in request and '明天会失踪' not in request
        assert RESULT in request and row['event_conditions'] in request
    assert review_pack == original


def test_author_person_and_director_knowledge_survive_a_conflicting_answer(tmp_path, monkeypatch):
    book = _run_book(tmp_path, monkeypatch, split=False, natural=True, person='第一人称')
    view, script, writer = [call[-1]['content'] for call in book.model.calls[4:7]]
    assert '本书已选叙述人称与视角：first' in view
    assert 'first' in script and '第一人称' in writer
    assert '老乔的内心独白' not in script and '老乔的内心独白' not in writer
    assert DIRECTOR['knowledge_boundary'] in script and DIRECTOR['knowledge_boundary'] in writer
    assert book.cards()['chapter_1']['body']['narrative_person'] == 'first'
    assert book.cards()['scene_ch1_1']['body']['narrative_person'] == 'first'


def test_other_characters_private_plans_in_the_outline_dont_change_a_limited_book():
    payload = {'current_detailed_chapter': {'chapter_index': 1, 'event_progression': '大比开场。老乔暗中改了名单。'},
               'project_card_reference': {'card': {'narrative_pov': {'person': '第三人称限知'}}}}
    view = sub.compile_sub4a_briefing(payload)
    assert '老乔暗中改了名单' in view
    assert 'third_limited' in view and 'third_omniscient' not in view and 'secondary_pov_cut' not in view
    card = sub.merge_chapter_card_substeps(DIRECTOR, {'chapter_script': BEATS, 'secondary_pov_beats': [{'pov': 'qiao'}]})
    assert not card.get('secondary_pov_beats')


@pytest.mark.parametrize('person, cue', [('third_limited', '亲见、听说和猜测'), ('third_omniscient', '不同人的心思')])
def test_review_follows_this_scene_and_preserves_source_notes_and_specific_findings(person, cue):
    scene = {'pov': 'ren', 'narrative_person': person, 'chapter_script': BEATS}
    voice = {'author_voice_notes': '本书对白用船户的口气。', 'drift_redlines': ['无关的套话禁令']}
    package = {'items': [
        {'source': 'scene:s', 'text': json.dumps(scene)},
        {'source': 'voice-spec', 'text': json.dumps(voice)},
        {'source': 'scene-beat', 'text': json.dumps({'beat_hint': '临时开篇预告', 'review_redlines': ['虚构节拍禁令']})},
    ]}
    draft = Draft('d', 's', 1, '[FAKE] 她认得那一挑。', 'complete', 'r', 'now')
    messages, _ = draft_messages(package, 'review', draft, None, None, '', (),
                                 pre_review_note='核对笔迹归属', revision_diff_note='前稿漏了名字。',
                                 genre_ids=['GENRE_DUSHI'], use_natural_briefing=True)
    system, body = (msg['content'] for msg in messages)
    assert all(text in system for text in (cue, '核对笔迹归属', '前稿漏了名字。', 'PASS_UNTOUCHED', 'excerpt_anchor'))
    assert draft.text in body and voice['author_voice_notes'] in body
    assert '禁令' not in system + body and '临时开篇预告' not in body
    revision = compile_review_or_revise_briefing(package, 'revise', draft.text)
    assert '禁令' not in revision and '临时开篇预告' not in revision and voice['author_voice_notes'] in revision


def test_second_chapter_follows_the_accepted_first_chapter_in_both_planners(tmp_path, monkeypatch):
    quote = '小任把钥匙挂到东门的钩子上'
    action = {'quote': quote, 'entity_id': 'key', 'predicate': 'location', 'new_value': '东门的钩子'}
    first = chapter_replies(text=f'[FAKE] {quote}。', extract=draft_operations(action))
    volume = {**VOLUME, 'detailed_chapters': [
        {'chapter_index': 1, 'event_progression': '小任得到了大门钥匙。', 'chapter_gain_or_shift': '她把钥匙还给老乔。'},
        {'chapter_index': 2, 'event_progression': ORIGINAL, 'chapter_gain_or_shift': RESULT},
    ]}
    chapter = {'chapter_script': BEATS}
    model = RecordingModel(book_replies(volume=volume) + first + [DIRECTOR, chapter] + chapter_replies())
    # Resuming also reopens chapter 1's writer before the author's acceptance is applied.
    monkeypatch.setattr(sub, 'should_use_substeps',
                        lambda *a, **kw: len(model.calls) == 9 and bool(kw['store'].list('accepted')))
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=2)
    book.decide(FINAL_GATE, 'accept')
    assert not model.replies
    for call in model.calls[9:11]:
        content = call[-1]['content']
        assert content.count(quote) == 1
        assert 'location' in content and '东门的钩子' in content
        assert '她把钥匙还给老乔' not in content and ORIGINAL in content


def test_missing_optional_tail_does_not_make_a_final_scene_an_opening():
    scene = {'pov': 'ren', 'narrative_person': 'third_limited', 'chapter_index': 1, 'function': '本章第 2/2 场',
             'chapter_script': [{**BEATS[-1], 'scene_no': 2}], 'planned_result': RESULT}
    items = {
        'scene:s': scene,
        'project_card_reference': {'card': {'combo_profile': {'main_type': 'AT_DUSHI', 'tropes': ['TR_SHENHAO']}}},
        'card:ferry': {'title': '码头', 'text': '签过字才开船。', 'opening_and_scene_world_anchors': '开头点明旗杆位置'},
        'combo-playbook': {'combo_id': 'auto:urban', 'guidance': '- 现场画面：工位和办公室'},
        'scene-beat': {'beat_hint': '筹码到手与爽点预告'},
    }
    writer = compile_writer_briefing({'items': [{'source': k, 'text': json.dumps(v)} for k, v in items.items()]})
    assert RESULT in writer and BEATS[-1]['action_and_natural_turn'] in writer
    for text in ('开篇', '开头点明旗杆位置', '工位和办公室', '筹码到手', '都市职场 / 商战'):
        assert text not in writer


def test_unscripted_cards_keep_visible_story_and_explicit_scene_outcome_can_supply_a_missing_result():
    row = {'event_progression': ORIGINAL + '【作者】不可见。', 'chapter_gain_or_shift': RESULT}
    assert approved_experience({}, row) == {'approved_event': ORIGINAL, 'planned_result': RESULT}
    card = {'chapter_script': [*BEATS[:-1], {**BEATS[-1], 'exit_momentum': RESULT}]}
    assert align_chapter_delivery(card, approved_result='')['consequence'] == RESULT
    assert align_chapter_delivery(card, approved_result='另一个确认结果。')['consequence'] == '另一个确认结果。'
    assert 'consequence' not in card


def test_planners_read_accepted_history_and_the_whole_knowledge_boundary():
    result = '经过。' * 550 + RESULT
    row = {'chapter_index': 2, 'event_progression': ORIGINAL, 'chapter_gain_or_shift': result}
    payload = {'chapter_index': 2, 'current_detailed_chapter': row,
               'previous_chapters': [{'actual_summary': '老乔还没借到船。', 'consequence': '老乔借到了船。'}],
               'previous_prose_tail': '[FAKE] 老乔站在岸上。',
               'accepted_facts': [{'holder': 'ren', 'claim': 'belief', 'value': '老乔接到收条'}]}
    for compiler in (sub.compile_sub4a_briefing, sub.compile_sub4b_briefing):
        content = compiler(payload)
        assert result in content and '老乔还没借到船' in content and '老乔借到了船' not in content
        assert '老乔站在岸上' in content and 'belief' in content
    assert DIRECTOR['knowledge_boundary'] in sub.format_director_for_sub4b(DIRECTOR, row)


def test_legacy_translation_keeps_the_ending_and_all_parts_of_a_long_outline(tmp_path):
    import json
    from nw.substep_pipeline import (
        build_sub5a_translation_messages, parse_sub5a_translation_plan, format_translation_plan_for_writer,
    )

    ending = '她认出了代签人的笔迹，当面撤回申诉。'
    brief = ('## 一、本章经过\n' + '经过。' * 3200 + ending
             + '\n## 四、流派执笔手法与语感锚点\n写手语感示例'
             + '\n## 五、前文紧邻承接与近期脉络\n前章核实了欠款数额。\n## 六、紧邻前文\n前页语气示例')
    request = build_sub5a_translation_messages(brief, tmp_path, test_mode=True)
    assert ending in request[-1]['content'] and '前页语气示例' not in request[-1]['content']
    assert '前章核实了欠款数额。' in request[-1]['content'] and '写手语感示例' not in request[-1]['content']
    beats = [{'beat': str(n), 'observable_craft': '辨认一页字迹。'} for n in range(6)]
    beats.append({'beat': '最后一页', 'observable_craft': '证词。' * 60 + ending})
    plan = parse_sub5a_translation_plan(json.dumps({'beat_translations': beats}))
    assert plan['beat_translations'][-1]['observable_craft'] == beats[-1]['observable_craft']
    assert ending in format_translation_plan_for_writer(plan)
    assert ending in format_translation_plan_for_writer({'chapter_close_landing': ending})
