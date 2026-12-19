"""Exercise the real Studio direction route using only isolated, recorded replies."""
import json

import pytest

from nw.project_intent import author_brief_text, render_project_intent
from nw.studio.production import ProductionService
from nw.studio.type_concepts import save_type_concepts
from six_step_fixture import DIRECTION_GATE, PROPOSAL_HEADINGS, DesktopBook, RecordingModel, desktop_config, proposal

COMBO = {'channel': 'male', 'main_type': 'AT_DUSHI', 'tropes': ['TR_JIANBAO', 'TR_NIXI']}
SHOP = proposal(
    '都市鉴宝，面向喜欢行家眼力和市井人情的读者。',
    '旧物的使用痕迹也有收藏价值，市价和失主的珍惜程度可能相差悬殊。',
    '鉴宝提供辨物乐趣，逆袭侧重小店的口碑与开价权。',
    '旧货店学徒看重物件的来历，店主更在乎周转。',
    '五十万字的容量来自不同品类的收藏趣味和小店的生存空间。',
)
WORKSHOP = proposal(
    '面向手工艺爱好者的都市成长小说。',
    '新作与古物同台，修复技艺的价值独立于器物年代。',
    '鉴宝以材质和工艺见长，逆袭以个人风格和同行声望为主。',
    '无名修复师渴望署名，老店奉行无痕修补。',
    '五十万字可容纳多种修复流派的审美分歧。\n  核心始终是手艺人的创造力。',
)


def _book(tmp_path, *replies):
    model = RecordingModel(list(replies))
    book = DesktopBook(tmp_path, model)
    cfg = desktop_config(book.studio.workspace)
    object.__setattr__(cfg, 'natural_briefing', True)
    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=lambda: (cfg, model))
    return book


def test_direction_keeps_author_and_selected_tropes_without_wizard_json(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('Direction should not load the book-outline reading prompt')

    monkeypatch.setattr('nw.step_materials_reader.step_reading_prompt', unexpected)
    first, second = SHOP, WORKSHOP.replace('\n', '\r\n')
    book = _book(tmp_path, first + '\n---\n' + second)
    idea = '店铺打烊，最后一位客人拿来了老物件。' * 34 + '\n她只想找回旧收据。'
    constraint = '保留这家店。' * 78 + '\n母亲始终不知情。'
    book.create(idea=idea, constraints=constraint, combo=COMBO, length_mode='tiered', target_words=500000)
    assert not book.model.calls
    result = book.confirm_card()
    assert result['job']['step'] == DIRECTION_GATE, result.get('reason')
    candidates = result['gates'][0]['target']['candidates']
    assert [c['text'] for c in candidates] == [first, second]
    book.reopen()
    assert book.progress()['gates'][0]['target']['candidates'] == candidates
    assert len(book.model.calls) == 1
    system, card, author = [m['content'] for m in book.model.calls[0]]
    assert '小说立项书' in system and '---' in system
    assert all(heading in system for heading in PROPOSAL_HEADINGS)
    assert author == f'{idea}\n\n作者硬约束\n{constraint}'
    assert idea not in card and constraint not in card
    assert '男频 › 都市 › 鉴宝流 / 逆袭流' in card and '500,000' in card
    assert '过人学识' in card and '翻盘崛起' in card
    assert all(token not in card for token in ('立项参数', 'TR_JIANBAO', 'target_words', 'qa_rubric', 'step_slots'))
    with book.open() as store:
        frozen = json.loads(store.connection.execute('SELECT package_json FROM input_manifests').fetchone()[0])
    assert '立项参数' in frozen['text'] and idea in frozen['text']
    assert frozen['project_card_reference']['card']['author_constraints'] == constraint


def test_retry_keeps_rejection_and_old_shortlist_as_prose(tmp_path):
    old, new = SHOP, WORKSHOP
    reason = '想突出修复师的个人风格，少写店铺经营。'
    book = _book(tmp_path, old, new)
    book.create(idea='都市旧物与修复手艺。', combo=COMBO)
    book.confirm_card()
    book.decide(DIRECTION_GATE, 'reject', reason=reason)
    assert not book.cards()
    book.app.run(book.ident, {})
    result = book.progress()
    assert result['job']['step'] == DIRECTION_GATE, result.get('reason')
    assert result['gates'][0]['target']['candidates'][0]['text'] == new
    feedback = book.model.calls[1][-1]['content']
    assert reason in feedback and old in feedback and 'job_id' not in feedback


@pytest.mark.parametrize('incomplete', [
    WORKSHOP.partition('【长线与篇幅】')[0],
    WORKSHOP.replace('无名修复师渴望署名，老店奉行无痕修补。', '  '),
], ids=['missing-last-section', 'empty-middle-section'])
def test_incomplete_second_proposal_cannot_be_offered_for_confirmation(tmp_path, incomplete):
    book = _book(tmp_path, SHOP + '\n---\n' + incomplete)
    book.create(idea='旧货店里的手艺。', combo=COMBO)
    result = book.confirm_card()
    assert result['status'] == 'BLOCKED', result.get('reason')
    assert not result['gates'] and len(book.model.calls) == 1
    assert not book.cards()


def test_current_genre_facts_can_inform_the_story_without_extra_guidelines(tmp_path):
    book = _book(tmp_path, proposal(
        '面向喜爱凡人修仙的读者。', '灵石既是货币也是符箓的消耗品。', '修炼和经营共享稀缺资源。',
        '散修在长生愿望和日常生计之间两难。', '各境界的资粮差距提供长篇空间。',
    ))
    with book.library.connect() as conn:
        save_type_concepts(conn, 'GENRE_XIANXIA', {
            'item_mechanics': ['符箓须耗灵石。'], 'anti_drift_cues': ['勿植入的指导语。'],
        })
    book.create(idea='散修的修行与生计。', genre_ids=['GENRE_XIANXIA'])
    assert book.confirm_card()['job']['step'] == DIRECTION_GATE
    prompt = '\n'.join(m['content'] for m in book.model.calls[0])
    assert '符箓须耗灵石' in prompt and '勿植入的指导语' not in prompt


def test_intent_resolves_ids_and_keeps_explicit_author_choices():
    anchor = '只能分辨裂隙。' * 25 + '不能估价。'
    card = {
        'combo_profile': {**COMBO, 'sub_types': ['AT_ZHICHANG']},
        'genres': [{'id': 'GENRE_DUSHI'}],
        'author_idea': '他在老店打工。', 'author_constraints': '不可改行。',
        'golden_finger_hint': anchor, 'ending_tone': '有希望', 'narrative_person': '第一人称',
        'story_drive_mode': '守店', 'preferences': [{'name': '群像', 'meaning': '店员各有心思'}],
        'length_preferences': {'length_mode': 'micro_short', 'target_words': 15000, 'chapter_count': 6},
    }
    text = render_project_intent({'card': card}, supplied_text=card['author_idea'])
    assert card['author_idea'] not in text and card['author_constraints'] in text
    assert all(x in text for x in (
        '都市', '职场', '鉴宝流', '逆袭流', anchor, '有希望', '第一人称', '守店', '群像', '店员各有心思',
        '短篇', '15,000', '6 节',
    ))
    assert 'TR_NIXI' not in text and 'AT_ZHICHANG' not in text
    assert render_project_intent(None) == ''


def test_normalize_only_studio_appendix_never_authored_text():
    idea = '作者保留的提纲\n\n立项参数：\n押金不能变。'
    card = {'author_idea': idea}
    assert author_brief_text(card, idea) == idea
    assert author_brief_text({'author_idea': '作者保留的提纲'}, idea) == idea
    assert author_brief_text(card, idea + '\n\n立项所选类型：都市\n\n立项参数：\n{}') == idea
    changed = idea + '\n改过的结局\n\n立项参数：\n只记账。'
    assert author_brief_text(card, changed) == changed
    assert author_brief_text(None, changed) == changed


def test_previous_direction_text_and_frozen_candidate_ids_remain_unchanged():
    from nw.book_directions import text_direction_options
    from nw.task_models import BOOK_DIRECTION_TEXT_VERSION, BOOK_PROPOSAL_TEXT_VERSION, content_sha256, validate_task_output

    old = '  [FAKE] 旧版未分节的方向原文。  '
    assert validate_task_output('book_directions', old, prompt_version=BOOK_DIRECTION_TEXT_VERSION) == {'text': old}
    assert text_direction_options(old) == [{'id': 'direction-' + content_sha256([0, old])[:20], 'text': old}]
    with pytest.raises(ValueError, match='立项书'):
        validate_task_output('book_directions', old, prompt_version=BOOK_PROPOSAL_TEXT_VERSION)
