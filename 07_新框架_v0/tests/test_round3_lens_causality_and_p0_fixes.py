"""Round-3 live-authoring regression tests:
- P0 #1: volume card accepts `chosen_craft`
- P0 #2: story_write_manifest recognizes Step 5B (`novel-step5b-subtract-v2`) drafts
- Step 5B: trailing newline on last paragraph matches `original` cleanly
- Pre-review false positives: currency arithmetic (`两块下品灵石…三块下品灵石`) & multi-location scene shifts
- Blind reader: `BLIND_EXTERNAL_POV_SELF_CAMERA` flags impossible POV self eye-camera
- Step 4B + 5A lens & thought-driven causality: `camera_direction`, `protagonist_inner_shift`,
  `板块46`, `板块53` (wide/medium/close), `119.7_`, and clean tail slicing
"""
from __future__ import annotations

import json
from pathlib import Path

from nw.blind_reader_critic import run_blind_reader_regression_checks
from nw.cards import _body
from nw.context.briefing_compiler import _clean_human_craft_cue, compile_writer_briefing
from nw.first_principles_compiler import apply_blind_editor_changes
from nw.narrative_paradigms import select_5b_specs_for_scene
from nw.pre_review_gate import _find_intra_sentence_repeat, run_pre_review_gate
from nw.story_delta import story_write_manifest
from nw.substep_pipeline import SUB4B_SYNOPSIS_ADDENDUM
from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT


def test_p0_volume_card_allows_chosen_craft() -> None:
    res = _body('volume', {
        'title': '第1卷·南涧磨石',
        'text': '陈墨在磨石棚站稳脚跟。',
        'chosen_craft': '大中小三档镜头切换与顺着人物思想动起来',
    })
    assert res['chosen_craft'] == '大中小三档镜头切换与顺着人物思想动起来'


def test_p0_step5b_manifest_recognized_as_frozen_story_draft(tmp_path: Path) -> None:
    import nw.story_delta as sd

    class _FakeRun:
        kind = 'revise'
        input_snapshot_json = json.dumps({'manifest_id': 'run:step5b_1'})
        context_package_json = json.dumps({'items': []})

    class _FakeDraft:
        run_id = 'r1'

    class _FakeStore:
        def get(self, kind: str, ident: str):
            assert kind == 'run' and ident == 'r1'
            return _FakeRun()

    orig_reader = sd.read_input_manifest
    try:
        sd.read_input_manifest = lambda _s, _id: (
            {'purpose': 'revise', 'settings': {'prompt_version': 'novel-step5b-subtract-v2'}},
            {'items': []},
        )
        manifest = story_write_manifest(_FakeStore(), _FakeDraft())
        assert manifest is not None
        assert manifest['settings']['prompt_version'] == 'novel-step5b-subtract-v2'
    finally:
        sd.read_input_manifest = orig_reader


def test_step5b_last_paragraph_trailing_newline_applies() -> None:
    source = '第一段原文。\n\n窗外秋雨渐密，他闭上眼，心里第一次把往后的日子算得清清楚楚。\n'
    reply = json.dumps({
        'edits': [{
            'paragraph': 1,
            'original': '窗外秋雨渐密，他闭上眼，心里第一次把往后的日子算得清清楚楚。',
            'replacement': '窗外秋雨渐密，他闭上眼很快睡去。',
        }]
    }, ensure_ascii=False)
    updated, handoff = apply_blind_editor_changes(source, reply)
    assert handoff[0]['status'] == 'applied'
    assert '他闭上眼很快睡去。' in updated


def test_pre_review_exempts_currency_arithmetic_and_multi_location_shifts() -> None:
    assert _find_intra_sentence_repeat('两块下品灵石，再加上从怀里数出来的十枚碎灵砂，整整抵足三块下品灵石。') is None
    # Genuine clumsy repeat still caught
    assert _find_intra_sentence_repeat('他心里暗暗盘算着这件事，同时心里暗暗盘算着后路。') is not None

    # Multi-location chapter with 28 quotes should NOT trigger PRE_PROLONGED_SINGLE_SPOT_TALK
    blocks = ['午后他先拐进回春堂问价。']
    for i in range(14):
        blocks.append(f'“第{i}句试石对话。”')
    blocks.append('日头西斜，陈墨快步折返回春堂买了药，又赶去东口驴车坪托货郎捎回家。')
    for i in range(14):
        blocks.append(f'“第{i+14}句坊市对话。”')
    prose = '\n\n'.join(blocks) + '\n\n' + '山风穿过竹林，陈墨沿石阶回山。' * 40
    res = run_pre_review_gate(None, '', prose, genre_ids=['GENRE_XIANXIA'])
    codes = {i['code'] for i in res['issues']}
    assert 'PRE_PROLONGED_SINGLE_SPOT_TALK' not in codes


def test_blind_reader_flags_external_pov_self_camera() -> None:
    bad = '陈墨握着微凉的青云小坯，静静听着棚外雨声，眼里渐渐亮起来。'
    res_bad = run_blind_reader_regression_checks(bad, genre_ids=['GENRE_XIANXIA'], pov_name='陈墨')
    assert any(i['code'] == 'BLIND_EXTERNAL_POV_SELF_CAMERA' for i in res_bad['issues'])

    good = '湿粉刚散白，陈墨顺手拿指甲沿裂口一刮，没掉渣。这石片还能把裂坯吃紧？他反手扒净白泥，转身直奔耳房。'
    res_good = run_blind_reader_regression_checks(good, genre_ids=['GENRE_XIANXIA'], pov_name='陈墨')
    assert not any(i['code'] == 'BLIND_EXTERNAL_POV_SELF_CAMERA' for i in res_good['issues'])


def test_step4b_5a_lens_and_thought_causality_wiring() -> None:
    assert 'action_and_natural_turn' in SUB4B_SYNOPSIS_ADDENDUM
    assert 'protagonist_inner_shift' in SUB4B_SYNOPSIS_ADDENDUM
    assert '绝不全章用同一种写法' not in SUB4B_SYNOPSIS_ADDENDUM
    assert '贴着视角人物当下的处境、念头与眼耳' in CHANNEL2_VALVE_WRITER_PROMPT
    assert '大/中/小三档镜头' not in CHANNEL2_VALVE_WRITER_PROMPT
    assert '像真人说书' not in CHANNEL2_VALVE_WRITER_PROMPT

    specs_wide_close = select_5b_specs_for_scene({
        'chapter_script': [
            {'camera_direction': '大场景远景切入白石坊市，再切小场景近景试石'},
        ]
    }, limit=4)
    keys = [k for k, _ in specs_wide_close]
    assert '板块46 场景结构#场景内部因果链' in keys
    assert '119.7_' in keys

    # `_clean_human_craft_cue` must strip `**` and keep actionable `use_for` for markdown-heavy `119.7_`
    cue = _clean_human_craft_cue({
        'layer': 'pinned_5b',
        'excerpt': '何时拉近、何时拉开。**拉近时机**： - 情感场景 - 关键选择',
        'use_for': '按大/中/小场景自由推拉镜头：全局拉远立大画面，关键一拍切近景顺着人物念头动。',
    }, [])
    assert '**' not in cue
    assert '大/中/小场景' in cue

    # Clean tail slice must not chop mid-word (`盛夏` -> `夏`)
    long_prev = '第一段背景铺垫。' * 80 + '\n\n盛夏把手指浸进深井泉眼，凉丝丝的。\n\n他闭上眼，很快沉沉睡去。'
    scene_payload = {
        'title': '白石坊市',
        'pov': 'char_chenmo',
        'chapter_script': [
            {
                'scene_no': 1,
                'camera_direction': '大场景远景入坊市，谈价切中场景互动',
                'protagonist_inner_shift': '问清硬价→算准缺口→直奔槐树坪试卖',
                'action_and_natural_turn': '进白石坊市卖小坯。',
            }
        ],
    }
    compiled = compile_writer_briefing({
        'items': [
            {'source': 'scene:1', 'text': json.dumps(scene_payload, ensure_ascii=False)},
            {'source': 'previous:1', 'text': long_prev},
        ]
    })
    assert '本场镜头尺度与切换' not in compiled
    assert '场中发生的事：进白石坊市卖小坯。' in compiled
    assert '人物当下念头：问清硬价→算准缺口→直奔槐树坪试卖' in compiled
    # Tail must start cleanly on a paragraph boundary, not chopped mid-character
    tail_block = compiled.split('【紧邻前文尾段（从前文落点续写）】\n', 1)[1]
    assert not tail_block.startswith('夏把手指')
