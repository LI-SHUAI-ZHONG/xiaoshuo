"""Tests for Steps 0-4 & Step 6 Natural-Language Stage Briefing Compilers."""
from __future__ import annotations

import json
from pathlib import Path

from nw.context.stage_briefings import (
    compile_direction_briefing,
    compile_plan_briefing,
    compile_review_or_revise_briefing,
)
from nw.models import Draft
from nw.scene_messages import draft_messages
from nw.studio.type_concepts import save_type_concepts
from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies


def test_step4_plan_briefing_separates_facts_from_suspicions_and_formats_pacing_window() -> None:
    payload = {
        'chapter_index': 4,
        'target_words_hint': '约 2200–2800 字',
        'book_outline': {'protagonist_want': '查明沉船真相', 'conflict': '商会封锁港口', 'ending_direction': '公审幕后主使'},
        'volume_outline': {'title': '第一卷 · 雾港旧账', 'goal': '拿到船坞密账', 'turn': '老乔身份反转'},
        'volume_pacing_window': {
            'previous': [{'chapter_range': '第3章', 'tension_level': '高', 'beat_role': '首轮破局'}],
            'current': [{'chapter_range': '第4章', 'tension_level': '中', 'beat_role': '余波承接与暗线渗入', 'promise_slot': '旧铜钥来历', 'hook_direction': '新债主登门'}],
            'next': [{'chapter_range': '第5章', 'tension_level': '高', 'beat_role': '码头对峙'}],
        },
        'previous_prose_tail': '油灯忽地一暗，门缝里滑进半张浸了盐水的货单。',
        'accepted_facts': [
            {'holder': 'WORLD', 'entity_id': 'ferry', 'predicate': 'night_rule', 'claim': 'fact', 'value': '子时后禁航'},
            {'holder': 'ren', 'entity_id': 'qiao', 'predicate': 'motive', 'claim': 'suspicion', 'value': '怀疑老乔私藏货单'},
            {'holder': 'ren', 'entity_id': 'ren', 'predicate': 'next_move', 'claim': 'plan', 'value': '天亮前查船坞'},
        ],
        'character_cards': [
            {'id': 'ren', 'name': '小任', 'role': '主角', 'want': '找回父亲旧账', 'knowledge_scope': '尚不知老乔与商会旧约'},
        ],
        'cast_appearance_recency': [{'id': 'ren', 'chapters_since_last': 3}],
        'active_character_arcs': [{'id': 'ren', 'progress': '1/3', 'current_stage': '试探与动摇'}],
        'world_cards': [{'id': 'ferry', 'title': '码头夜航令', 'rule': '子时后禁航', 'limits': '违者扣船封号'}],
        'craft_pacing_spec': {'domain': 'plot_pacing', 'sha256': 'deadbeef', 'prompt_block': '【剧情与钩子标尺】\n- 推进：先兑现再抛新钩'},
        'craft_world_gate_spec': {'domain': 'world', 'sha256': 'cafebabe', 'prompt_block': '【行动门槛与代价标尺】\n- 代价：每步行动必留账痕'},
    }
    briefing = compile_plan_briefing('chapter_card', payload)
    assert '## 一、第 4 章定位与卷节奏坐标' in briefing
    assert '【本章当前定位】 第4章' in briefing
    assert '已确立世界/剧情事实' in briefing
    assert '人物猜疑或误判（未证实，绝不可当既定真相写死）' in briefing
    assert '怀疑老乔私藏货单' in briefing
    assert '已隔 3 章未出场' in briefing
    assert '弧光进度 1/3' in briefing
    assert '【行动门槛与代价标尺】' in briefing
    # Zero machine metadata leaks or JSON escapes
    assert 'deadbeef' not in briefing
    assert 'cafebabe' not in briefing
    assert '\\n' not in briefing


def test_step6_review_and_revise_briefings_eliminate_double_encoded_json() -> None:
    package = {
        'items': [
            {'source': 'scene:sc1', 'text': json.dumps({
                'title': '雾夜查账', 'pov': 'ren', 'goal': '迫使老乔交出货单',
                'conflict': '老乔拿码头戒律反压', 'allowed_disclosure': '仅限小任眼前所见',
            }, ensure_ascii=False)},
            {'source': 'card:ren', 'text': json.dumps({'name': '小任', 'role': '主角', 'want': '核查失踪货物'}, ensure_ascii=False)},
            {'source': 'pov:ren', 'text': json.dumps([
                {'entity_id': 'ferry', 'predicate': 'closed', 'claim': 'fact', 'value': True},
            ], ensure_ascii=False)},
        ],
    }
    draft = Draft(
        id='d1', scene_id='sc1', version=1,
        text='雾色压在码头栈桥上。\n\n老乔捋了捋绳头，把旧账本推过桌面：“明早再问船户。”',
        status='complete', run_id='r1',
        created_at='2026-01-01T00:00:00Z',
    )
    rev_msgs, _ = draft_messages(package, 'review', draft, None, None, '', (), use_natural_briefing=True)
    rev_user = rev_msgs[-1]['content']
    assert '## 一、本场核验基准' in rev_user
    assert '[P0] 雾色压在码头栈桥上。' in rev_user
    assert '[P1] 老乔捋了捋绳头' in rev_user
    assert '\\"' not in rev_user
    assert '\\n' not in rev_user

    fix_msgs, _ = draft_messages(
        package, 'revise', draft,
        {'recommendation': 'revise', 'notes': '补足小任核对印泥细节的动作'},
        None, '', (), use_natural_briefing=True,
    )
    fix_user = fix_msgs[-1]['content']
    assert '## 一、本次修订指令' in fix_user
    assert '补足小任核对印泥细节的动作' in fix_user
    assert '## 三、待修订旧稿' in fix_user
    assert '老乔捋了捋绳头' in fix_user
    assert '[P0]' not in fix_user
    assert '\\"' not in fix_user


def test_full_six_step_workflow_with_natural_briefing_enabled(tmp_path: Path) -> None:
    from nw.studio.production import ProductionService
    from six_step_fixture import BOOK_OUTLINE, CHAPTER, DRAFT, STORY_CARDS, VOLUME, desktop_config

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path / 'nat', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)

    with book.library.connect() as conn:
        save_type_concepts(conn, 'GENRE_XIANXIA', {
            'item_mechanics': ['符箓与法宝须耗灵石与神识催动，严禁零代价万能道具。'],
            'anti_drift_cues': ['守住修行代价与宗门阶层质感。'],
        })

    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    # Call 0: Direction (text mode) receives clean prose project card
    call0_text = '\n'.join(m['content'] for m in model.calls[0])
    assert '【本书项目卡】' in call0_text
    assert '符箓与法宝须耗灵石与神识催动' in call0_text
    assert '{"project_card_reference"' not in call0_text

    # Calls 1..4: Steps 1-4 receive structured Markdown briefings (not minified JSON!)
    step1 = model.calls[1][-1]['content']
    step2 = model.calls[2][-1]['content']
    step3 = model.calls[3][-1]['content']
    step4 = model.calls[4][-1]['content']
    for txt in (step1, step2, step3, step4):
        assert txt.startswith('## ')
        assert '符箓与法宝须耗灵石与神识催动' in txt
        assert '\\n' not in txt
    for txt in (step1, step2):
        assert '年轻的值夜员在意公平，老船户更看重一家人的生计。' in txt
    for txt in (step2, step3):
        assert BOOK_OUTLINE['title'] in txt
        assert BOOK_OUTLINE['text'] in txt
    world_rule = STORY_CARDS['world_cards'][0]['text']
    ren, qiao = STORY_CARDS['character_cards']
    for txt in (step3, step4):
        assert world_rule in txt
        assert ren['knowledge_scope'] in txt
        assert qiao['text'] in txt
    assert '第 1 卷' in step3
    assert '第 1 章' in step4
    assert VOLUME['text'] in step4
    assert '2,000–2,500 字' in step4 and '2,200–3,500 字' not in step4

    # Call 5: Step 5 writer briefing receives readable project card prose (zero raw JSON card!)
    step5 = model.calls[5][-1]['content']
    assert '【本书项目卡】' in step5
    assert '符箓与法宝须耗灵石与神识催动' in step5
    assert '{"author_constraints"' not in step5

    # Call 6: Step 6 review receives numbered prose paragraphs without double-encoded JSON
    step6 = model.calls[6][-1]['content']
    assert f'[P0] {DRAFT}' in step6
    assert '\\"' not in step6
    for txt in (step5, step6):
        assert CHAPTER['text'] in txt
        assert world_rule in txt
        assert ren['knowledge_scope'] in txt
        assert '未公开的远湾口令' not in txt


def test_direction_structured_briefing_renderer() -> None:
    briefing = compile_direction_briefing({
        'brief': {'text': '废柴杂役借旧账破局', 'constraints': '单POV不后宫'},
        'craft_specs_summary': '世界：超凡代价底座',
        'contract': {'premise': {'name': '核心前提', 'max_chars': 160}},
        'previous_rejection': {'reason': '开篇钩子偏弱', 'candidates': [{'title': '旧案', 'premise': '旧前提'}]},
    })
    assert '## 一、立项核心与作者硬约束' in briefing
    assert '## 二、本书创作基座参考' in briefing
    assert '## 三、方向短案字段与字数要求' in briefing
    assert '## 四、上一轮退回理由' in briefing


def test_step5_and_step6_receive_verified_excerpts_emotion_modules_and_genre_guidance(tmp_path: Path) -> None:
    from nw.studio.production import ProductionService
    from nw.verified_excerpts import extract_and_verify_corpus_excerpt, save_verified_excerpt
    from six_step_fixture import desktop_config

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path / 'step5_full', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)

    # Seed decomposed reference book artifacts in library.db: verified excerpt + emotion module!
    snippet = (
        '青石阶在暴雨里发滑，外门杂役攥紧浸透雨水的旧账册，抬头盯着堂上执事慢慢开口：'
        '“这三百灵石的亏空，执事打算拿谁填？今日若不把账目核清，外门三十号弟子的月例都得断档。”'
        '执事端着茶盏的手顿了顿，面上仍旧挂着和气笑意，却已把袖口往里收了半寸。'
    )
    ref_text = f'第一章 暴雨山门\n{snippet}\n'
    ref = book.library.import_book({
        'title': '仙门旧账',
        'filename': 'xianmen.txt',
        'text': ref_text,
    })
    book.library.review_book(ref['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A'})
    start = ref_text.index(snippet)
    extracted = extract_and_verify_corpus_excerpt(
        ref_text,
        start,
        start + len(snippet),
        book_id=ref['id'],
        chapter_index=1,
        type_tags=['GENRE_XIANXIA'],
        scene_function='opening_hook',
        learn_what='冷雨实景起手与利害反问立冲突',
        do_not_copy='严禁照搬原书人物与宗门名',
        min_chars=60,
    )
    assert extracted['passed'] is True, extracted['verification']
    with book.library.connect() as conn:
        save_verified_excerpt(conn, extracted)
        conn.execute(
            '''INSERT OR REPLACE INTO book_deconstruct_artifacts
               (book_id, book_scale, quantitative_json, golden_three_json, rhythm_registry_json,
                emotion_modules_json, harvested_excerpts_json, backfilled_topic_ids_json, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)''',
            (
                ref['id'], 'long', '{}', '{}', '{}',
                json.dumps([{
                    'id': 'EM-01',
                    'name': '当堂反咬憋屈反杀',
                    'reader_want': '看底层主角拿实证当场掀翻体面反派',
                    'emotion_chain': '栽赃压迫→冷静取证→当众亮底牌→反派失态',
                    'dramatic_unit': '公开对质反转',
                    'failure_conditions': '反派降智自爆或证据空降',
                }], ensure_ascii=False),
                '[]', '[]', '2026-01-01T00:00:00Z',
            ),
        )

    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    step5_sys = model.calls[5][0]['content']
    step5_user = model.calls[5][-1]['content']
    step6_sys = model.calls[6][0]['content']

    # 1. Six-step genre writing guidance & upgraded soft craft guide reach Step 5
    assert '15正文写作·仙侠约束' in step5_sys
    assert '活在人物里面去经历' in step5_sys
    # 2. Decomposed verified excerpt (via auto library_conn) reaches Step 5 Prose-Last section!
    assert '三检实文匿名范例' in step5_user
    assert '这三百灵石的亏空' in step5_user
    # 3. Decomposed emotion module (EM-01) reaches Step 5 kb_references!
    assert '拆书情绪模块·当堂反咬憋屈反杀' in step5_user
    # 4. Six-step genre review guidance reaches Step 6!
    assert '16独立审稿·仙侠红线' in step6_sys


def test_chapter_payoff_initial_mood_and_cross_chapter_mood_inheritance(tmp_path: Path) -> None:
    """Verify end-to-end Step 4 -> Step 5 -> Step 6 -> Chapter 2 mood & payoff loop."""
    from nw.card_updater import card_context_at
    from nw.cards import read_card
    from nw.story_models import CardRef
    from nw.story_state import current_head, revision_state
    from nw.studio.production import ProductionService
    from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE, build_situation_card
    from six_step_fixture import CHAPTER, FINAL_GATE, desktop_config, draft_operations

    ch1_card = {
        **CHAPTER,
        'chapter_payoff': '小任当众亮出旧账底单，反将老乔一军，老乔手抖差点打翻灯盏',
        'reader_gains': '小任反客为主拿到账簿，并确认停航背后另有内情',
        'chapter_hook': '老乔仓皇退场时掉出半块刻着远湾暗记的铜牌',
        'character_initial_moods': {
            '小任': '连日吃闭门羹，强压怒火、高度戒备并暗自盘算反击',
            'qiao': '表面稳如老狗，实则心虚忌惮旧账外泄',
        },
    }
    ch1_extract = draft_operations({
        'entity_id': 'ren',
        'holder': 'ren',
        'predicate': 'mood',
        'new_value': '拿到账簿后短暂解气，但见告示起疑更添冷冽警惕',
        'quote': '老乔把账簿交给小任',
    })
    ch2_card = {
        'title': '暗记铜牌',
        'pov': 'ren',
        'characters': ['ren', 'qiao'],
        'text': '小任循着铜牌上的暗记追问老乔，逼出幕后传话人。',
        'chapter_payoff': '小任借暗记拆穿老乔托辞，逼其松口吐出幕后姓名',
        'chapter_hook': '远湾方向深夜亮起两盏禁航红灯',
        'character_initial_moods': {
            'ren': '延续上章拿到账簿后的冷冽警惕，决心今晚撕开口子',
        },
    }

    replies = (
        book_replies(chapter=ch1_card)
        + chapter_replies(extract=ch1_extract)
        + [ch2_card]
        + chapter_replies()
    )
    model = RecordingModel(replies)
    book = DesktopBook(tmp_path / 'mood_payoff_loop', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    # Inspect Chapter 1 Step 5 & Step 6 briefings
    step5_user = model.calls[5][-1]['content']
    step6_sys = model.calls[6][0]['content']
    step6_user = model.calls[6][-1]['content']
    extract_sys = model.calls[7][0]['content']

    # 1. Step 4 -> Step 5 carries chapter_payoff, reader_gains, chapter_hook, character_initial_moods
    assert '16 步' not in PRE_WRITE_CRAFT_GUIDE
    assert PRE_WRITE_CRAFT_GUIDE in model.calls[5][0]['content']
    for key in ('chapter_payoff', 'reader_gains', 'chapter_hook'):
        assert ch1_card[key] in step5_user
        assert ch1_card[key] in step6_user
    for cid, name, key in [('ren', '小任', '小任'), ('qiao', '老乔', 'qiao')]:
        mood = ch1_card['character_initial_moods'][key]
        assert any(name in line and mood in line for line in step5_user.splitlines())
        assert f'{cid}={mood}' in step6_user

    # 2. Step 6 review checks chapter_payoff & interactive emotional reactivity
    assert 'chapter_payoff' in step6_sys
    assert 'chapter_hook' in step6_sys
    assert 'protagonist_inner_shift' in step6_sys

    # 3. Approve Chapter 1 -> Step 6 state_extract mood op updates character card current_mood
    #    and auto-advances into Chapter 2!
    assert 'predicate="mood"' in extract_sys
    ch2_start_idx = len(model.calls)
    approved = book.decide(FINAL_GATE, 'accept')
    assert approved['status'] == 'WAITING' and approved['job']['step'] == FINAL_GATE, approved

    with book.open() as store:
        snap = revision_state(store, current_head(store, 'main'))
        ren_ref = next(s for s in snap['settings'] if s['card_id'] == 'ren')
        ren_card = read_card(store, CardRef(ren_ref['card_id'], ren_ref['version']))
        assert ren_card['body'].get('current_mood', '').startswith('第1章末：')
        assert '拿到账簿后短暂解气' in ren_card['body']['current_mood']

        # Time-isolation: card_context_at before/at Chapter 1 masks Chapter 1's mood update
        masked = card_context_at(store, [ren_card], snap, 0, (0, 0, 0))
        assert 'current_mood' not in masked[0]['body']
        # At Chapter 2 (story_order=2), Chapter 1's end mood IS visible!
        visible_ch2 = card_context_at(store, [ren_card], snap, 2, (2, 1, 1))
        assert '拿到账簿后短暂解气' in visible_ch2[0]['body']['current_mood']

    # 4. Verify Chapter 1's carried-over mood reached Chapter 2's Step 4 planning briefing!
    ch2_step4_user = model.calls[ch2_start_idx][-1]['content']
    assert any(
        'ren「小任」' in line and ren_card['body']['current_mood'] in line
        for line in ch2_step4_user.splitlines()
    )
    assert ch2_card['character_initial_moods']['ren'] in model.calls[ch2_start_idx + 1][-1]['content']

    # 5. Also verify build_situation_card carries initial_mood, chapter_payoff, chapter_hook
    sit = build_situation_card(
        {
            'title': '对质',
            'goal': '逼出账册',
            'conflict': '老乔反咬一口',
            'chapter_payoff': '当场打脸反杀',
            'chapter_hook': '暗记铜牌落地',
            'characters': ['ren', 'qiao'],
            'character_initial_moods': {'ren': '冷冽警惕'},
        },
        'ren',
        [
            {'card_id': 'ren', 'kind': 'character', 'body': {'name': '小任', 'want': '查明真相', 'emotional_traits': '越受压越冷静'}},
            {'card_id': 'qiao', 'kind': 'character', 'body': {'name': '老乔', 'role': '对手', 'current_mood': '心虚强装镇定', 'decision_and_bias': '轻视新人'}},
        ],
        [],
    )
    assert sit is not None
    assert sit['pov_stance']['initial_mood'] == '冷冽警惕'
    assert sit['present_characters'][0]['initial_mood'] == '心虚强装镇定'
    assert sit['present_characters'][0]['cognition_bias'] == '轻视新人'
    assert sit['chapter_payoff'] == '当场打脸反杀'
    assert sit['chapter_hook'] == '暗记铜牌落地'


def test_character_memory_anchor_ooc_redline_and_non_pov_preservation(tmp_path: Path) -> None:
    """Verify natural memory_anchor + ooc_redline + non-POV public trait preservation without catchphrase gimmicks."""
    from copy import deepcopy
    from nw.context.story import _filter_settings_for_pov
    from nw.studio.production import ProductionService
    from nw.writing_craft import build_situation_card
    from six_step_fixture import STORY_CARDS, desktop_config

    # 1. Verify _filter_settings_for_pov preserves observable memory_anchor/ooc_redline/current_mood
    #    for non-POV characters while still stripping private text/want/knowledge_scope.
    filtered = _filter_settings_for_pov(
        [
            {
                'card_id': 'qiao',
                'kind': 'character',
                'body': {
                    'name': '老乔',
                    'role': '老船户',
                    'visibility': 'public',
                    'public_persona': '和气怕事的老码头人',
                    'speech_and_habits': '开口慢半拍、先问银子再谈交情，进屋习惯先扫门闩',
                    'memory_anchor': '表面最怕惹事，真被踩到底线反而笑得越和气越狠',
                    'ooc_redline': '绝不当众慷慨激昂讲大道理，也不替陌生人白白冒死',
                    'current_mood': '第1章末：心虚忌惮旧账外泄',
                    'want': '私有欲望不应泄给POV',
                    'knowledge_scope': '私有秘密知情范围',
                    'text': '含私有剧透的整段说明',
                },
            }
        ],
        {'pov': 'ren', 'characters': ['ren', 'qiao']},
        'ren',
    )
    qiao_body = filtered[0]['body']
    assert qiao_body['memory_anchor'].startswith('表面最怕惹事')
    assert qiao_body['ooc_redline'].startswith('绝不当众慷慨激昂')
    assert qiao_body['current_mood'].startswith('第1章末：')
    assert qiao_body['speech_and_habits'].startswith('开口慢半拍')
    # Private fields remain strictly isolated from POV!
    assert 'want' not in qiao_body
    assert 'knowledge_scope' not in qiao_body
    assert 'text' not in qiao_body

    # 2. build_situation_card propagates speech_and_habits (even without `voice`), public_persona, memory_anchor, ooc_redline
    sit = build_situation_card(
        {'title': '码头夜谈', 'goal': '套话', 'conflict': '互相试探', 'characters': ['ren', 'qiao']},
        'ren',
        [
            {
                'card_id': 'ren',
                'kind': 'character',
                'body': {
                    'name': '小任',
                    'want': '查账',
                    'memory_anchor': '看似冷淡，记账本上却留着每个船工家小名字',
                    'ooc_redline': '绝不轻信口头承诺，必见白纸黑字',
                },
            },
            {'card_id': 'qiao', 'kind': 'character', 'body': qiao_body},
        ],
        [],
    )
    assert sit is not None
    assert '记账本' in sit['pov_stance']['memory_anchor']
    assert '绝不轻信' in sit['pov_stance']['ooc_redline']
    p_qiao = sit['present_characters'][0]
    assert '开口慢半拍' in p_qiao['voice']
    assert '和气怕事' in p_qiao['public_persona']
    assert '笑得越和气越狠' in p_qiao['memory_anchor']
    assert '绝不当众慷慨激昂' in p_qiao['ooc_redline']
    assert '心虚忌惮旧账外泄' in p_qiao['initial_mood']

    # 3. End-to-end Step 2 -> Step 5 -> Step 6 propagation for BOTH POV and non-POV characters!
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['memory_anchor'] = '看似冷淡，暗地记下每个受损船工的去向'
    cards['character_cards'][0]['ooc_redline'] = '绝不轻信空口保证，必拿实证才肯收手'
    cards['character_cards'][1]['memory_anchor'] = '平时笑眯眯怕担责，一提旧账就眼神发冷'
    cards['character_cards'][1]['ooc_redline'] = '绝不主动撕破脸硬碰硬，总先留一条退路'
    cards['character_cards'][1]['current_mood'] = '心虚试探、随时准备推责'

    model = RecordingModel(book_replies(cards=cards) + chapter_replies())
    book = DesktopBook(tmp_path / 'memory_ooc_flow', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    step5_user = model.calls[5][-1]['content']
    step6_sys = model.calls[6][0]['content']
    step6_user = model.calls[6][-1]['content']

    # Both POV ('ren') and non-POV ('qiao') memory_anchor & ooc_redline reach Step 5 & Step 6!
    for person in cards['character_cards']:
        for txt in (step5_user, step6_user):
            section = txt.split(f"人物「{person['name']}」", 1)[1].split('\n- ', 1)[0]
            assert person['memory_anchor'] in section
            assert person['ooc_redline'] in section
            if person['id'] == 'qiao':
                assert person['speech_and_habits'] in section
                assert person['current_mood'] in section
                assert '未公开的远湾口令' not in txt
    assert 'ooc_redline' in step6_sys
    assert 'pov_or_sensory_leak' in step6_sys


def test_protagonist_agency_visible_growth_and_pov_arc_milestone_progression(tmp_path: Path) -> None:
    """Verify protagonist identification/agency craft rules and cross-chapter arc_milestones progression."""
    from copy import deepcopy
    from nw.cards import read_card
    from nw.scene_messages import REVIEW_PROMPT
    from nw.story_models import CardRef
    from nw.story_state import current_head, revision_state
    from nw.studio.production import ProductionService
    from nw.substep_pipeline import SUB4B_SYNOPSIS_ADDENDUM
    from nw.workflow_v2 import STORY_CARDS_PROMPT
    from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE
    from six_step_fixture import CHAPTER, FINAL_GATE, STORY_CARDS, desktop_config

    # 1. Prompts & craft rules cover protagonist agency, grounded scene experience, and visible growth
    assert '16 步' not in PRE_WRITE_CRAFT_GUIDE
    assert '主线紧跟主角' in PRE_WRITE_CRAFT_GUIDE
    assert '活在人物里面去经历' in PRE_WRITE_CRAFT_GUIDE
    assert 'arc_milestones' in STORY_CARDS_PROMPT
    assert 'arc_beat' in SUB4B_SYNOPSIS_ADDENDUM
    assert '主角推进线' in REVIEW_PROMPT
    assert '亲身经历感' in REVIEW_PROMPT

    # 2. Seed protagonist with 3 growth arc stages; Chapter 1 arc_beat intentionally omits character name/id
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['arc_type'] = 'positive'
    cards['character_cards'][0]['arc_milestones'] = [
        {'stage': '被动挨打的码头小吏→第一次敢凭账目硬顶老油条', 'trigger': '停航栽赃逼迫'},
        {'stage': '看清暗线布局→主动设局反夺码头话语权', 'trigger': '铜牌暗记浮出水面'},
        {'stage': '独当一面掌局立规矩', 'trigger': '全码头利益重构'},
    ]
    ch1_card = {
        **CHAPTER,
        'chapter_payoff': '当场反拿账簿逼得老乔松口改称呼，拿回主动权',
        'arc_beat': '第一次顶住当众施压不退让，凭账目底单反客为主',
    }
    ch2_card = {
        'title': '暗记铜牌',
        'pov': 'ren',
        'characters': ['ren', 'qiao'],
        'text': '小任顺着铜牌暗记设局试探老乔。',
        'chapter_payoff': '一语拆穿假口谕，老乔彻底收起轻视',
        'arc_beat': '从被动核账升级为主动设局拿捏对手软肋',
    }

    quote = '小任把账目底单推到老乔面前：“明明是你签的停航令，凭什么要我认？”'
    first = chapter_replies(text='[FAKE] ' + quote)
    first[-1] = {'findings': [], 'cast_presence': [
        {'actor': 'ren', 'mode': 'speech', 'quote': quote,
         'reason': '小任拿出证据当面反驳', 'completed_stage': cards['character_cards'][0]['arc_milestones'][0]['stage']},
        {'actor': 'qiao', 'mode': 'visible', 'quote': quote, 'reason': '老乔就在小任面前'},
    ]}
    model = RecordingModel(
        book_replies(cards=cards, chapter=ch1_card)
        + first
        + [ch2_card]
        + chapter_replies()
    )
    book = DesktopBook(tmp_path / 'protagonist_growth_arc', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    # The independently checked sentence supports this step even though the plan omitted the actor ID.
    ch2_start_idx = len(model.calls)
    res = book.decide(FINAL_GATE, 'accept')
    assert res['status'] == 'WAITING' and res['job']['step'] == FINAL_GATE, res

    with book.open() as store:
        snap = revision_state(store, current_head(store, 'main'))
        ren_ref = next(s for s in snap['settings'] if s['card_id'] == 'ren')
        ren_card = read_card(store, CardRef(ren_ref['card_id'], ren_ref['version']))
        arcs = ren_card['body']['arc_milestones']
        assert arcs[0]['status'] == 'done' and arcs[0]['chapter'] == 1
        assert arcs[1]['status'] == 'active'

    # Chapter 2 Step 5 writing briefing shows BOTH completed milestone (old-self contrast) AND current active stage!
    ch2_step5_user = model.calls[ch2_start_idx + 1][-1]['content']
    assert '已跨过成长里程碑（可作旧我 vs 新我对照）' in ch2_step5_user
    assert '第一次敢凭账目硬顶老油条(第1章)' in ch2_step5_user
    assert '当前弧光阶段：[正向成长弧] 看清暗线布局→主动设局反夺码头话语权' in ch2_step5_user


def test_camera_imagery_rules_and_multi_scene_transition_anchoring(tmp_path: Path) -> None:
    """Verify visual framing/transition rules and multi-scene split continuity in Step 4 -> Step 5 -> Step 6."""
    from nw.studio.production import ProductionService
    from six_step_fixture import CHAPTER, DRAFT, desktop_config

    ch_multi = {
        **CHAPTER,
        'chapter_hook': '客栈窗外骤然亮起两盏禁航红灯',
        'scene_splits': [
            '清晨码头账房：小任当众摊开旧账簿，与老乔对质逼出停航真相',
            '当夜客栈偏房：小任借油灯摩挲铜牌暗记，识破幕后传话人落款',
        ],
    }
    # 2 scenes inside chapter 1 -> 2x chapter_replies()!
    second_draft = '[FAKE] 小任将铜牌翻了个面。窗纸被两盏禁航红灯照亮了。'
    model = RecordingModel(book_replies(chapter=ch_multi) + chapter_replies() + chapter_replies(text=second_draft))
    book = DesktopBook(tmp_path / 'multi_scene_transition', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    # Call indices: 0=dir, 1=outline, 2=cards, 3=vol, 4=chapter_card,
    # 5=scene1_draft, 6=scene1_review, 7=scene1_extract, 8=scene1_fact_review,
    # 9=scene2_draft, 10=scene2_review, ...
    sc1_user = model.calls[5][-1]['content']
    sc2_user = model.calls[9][-1]['content']

    first, second = ch_multi['scene_splits']
    for n, prompt, review_index, plan, draft in (
        (1, sc1_user, 6, first, DRAFT),
        (2, sc2_user, 10, second, second_draft),
    ):
        assert f'第 {n}/2 场' in prompt
        assert f'本场目标：{plan}' in prompt
        review_sys = model.calls[review_index][0]['content']
        assert 'scene_pov_mode' in review_sys
        assert 'camera_direction' in review_sys
        assert '空间瞬移' in review_sys
        review = model.calls[review_index][-1]['content']
        assert f'[P0] {draft}' in review
        assert f'本场目标：{plan}' in review
        for txt in (prompt, review):
            if n == 1:
                assert second not in txt
                assert ch_multi['chapter_hook'] not in txt
            else:
                assert ch_multi['chapter_hook'] in txt

    # The new location follows both the previous plan and what was actually written.
    assert sc2_user.index(first) < sc2_user.index(second)
    assert DRAFT in sc2_user
    assert '前两句自然落稳' not in sc2_user





