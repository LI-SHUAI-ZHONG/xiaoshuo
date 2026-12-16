"""Regression tests for all 6 newly uncovered Round-2 quality & pipeline defects."""
from __future__ import annotations

import json

from nw.arc_engine import chapter_review_source_evidence
from nw.context.briefing_compiler import compile_writer_briefing
from nw.pre_review_gate import _find_intra_sentence_repeat
from nw.substep_pipeline import compile_sub3c_rolling_briefing, normalize_volume_outline
from nw.verified_excerpts import anonymize_excerpt_text


def test_r2_1_world_card_covert_conspiracy_stripped_in_step5() -> None:
    """World card covert villain plots ('暗中勾结/栽赃') must not leak into Step 5 writer briefing."""
    pkg = {
        'items': [
            {
                'source': 'scene:ch1',
                'text': json.dumps({
                    'title': '西坡残盂', 'pov': 'char_shenan', 'characters': ['char_shenan'],
                    'narrative_person': 'third_limited',
                    'chapter_script': [{'scene_no': 1, 'scene_header': '旧药庐', 'action_and_natural_turn': '沈安以碎灵砂试青玉露盂。'}],
                }, ensure_ascii=False),
            },
            {
                'source': 'card:char_shenan',
                'text': json.dumps({'kind': 'character', 'name': '沈安', 'role': '主角'}, ensure_ascii=False),
            },
            {
                'source': 'card:world_jade_basin_and_theft',
                'text': json.dumps({
                    'kind': 'world',
                    'title': '青玉露盂与外门盗药暗流',
                    'rule': '残缺青玉露盂可耗碎灵砂或下品灵石凝出翠青灵露，短时催熟低阶灵草。另赵守诚暗中勾结黑风岭散修，利用废丹房残账向外偷卖宗门高阶灵草，欲借季末核验把亏空栽赃到西坡杂役头上。',
                }, ensure_ascii=False),
            },
        ],
    }
    briefing = compile_writer_briefing(pkg)
    assert '残缺青玉露盂' in briefing
    assert '暗中勾结' not in briefing
    assert '栽赃' not in briefing


def test_r2_2_intra_sentence_repeat_allows_cost_comparison_still_catches_stutter() -> None:
    """Cost-comparison repetition across long clause must pass; nearby clumsy AI stutter must still fail."""
    natural_sent = (
        '两枚碎灵砂换一滴灵露，本钱不算小，可如果这滴灵露真能把一株刚抽芽的二年生青叶草直接催成五年年份，'
        '拿到青松坊市或是交回药坪，价值便不止两枚碎灵砂，而是整整一块下品灵石，还能顶三功。'
    )
    assert _find_intra_sentence_repeat(natural_sent) is None
    assert _find_intra_sentence_repeat('冰冷腥臭的污水倒灌入气管，冰冷腥臭的暗渠黑水封死口鼻。') == '冰冷腥臭的'
    assert _find_intra_sentence_repeat('碑面如蛛网般的裂痕已如蛛网般爬满石身。') == '如蛛网般'


def test_r2_3_and_r2_4_locations_split_cleanly_and_world_rules_not_duplicated() -> None:
    """String `locations` must split by delimiters (never char-by-char), and source evidence must not duplicate rule+text."""
    norm = normalize_volume_outline({
        'title': '西坡灵露',
        'detailed_chapters': [{
            'chapter_index': 1,
            'title': '西坡残盂',
            'locations': '西药坪木栅、西坡旧药庐、屋后菜畦',
            'present_cast_ids': 'char_shenan、char_zhaohao',
            'event_progression': '沈安在西药坪领两功。',
        }],
    })
    dc = norm['detailed_chapters'][0]
    assert dc['locations'] == ['西药坪木栅', '西坡旧药庐', '屋后菜畦']
    assert dc['present_cast_ids'] == ['char_shenan', 'char_zhaohao']

    ev = chapter_review_source_evidence(
        {'chapter_script': [{'action_and_natural_turn': '沈安以碎灵砂催熟青叶草。'}]},
        {'event_progression': '残缺青玉露盂可耗碎灵砂催熟青叶草。'},
        [{
            'id': 'w1',
            'rule': '残缺青玉露盂可耗碎灵砂催熟青叶草。',
            'text': '核心机制：残缺青玉露盂可耗碎灵砂催熟青叶草。',
        }],
        [],
        '',
    )
    assert len(ev['world_rules']) == 1


def test_r2_5_and_r2_6_excerpt_anonymization_and_rolling_sections() -> None:
    """Anonymizer must not turn protagonist into '对手' or sect into '青年'; rolling briefing uses sequential sections."""
    anon, mapping = anonymize_excerpt_text('韩立偷偷溜进七玄门后山，叫来张铁。', ['韩立', '七玄门', '张铁'])
    assert '对手' not in anon
    assert mapping['七玄门'] == '该派'
    assert mapping['韩立'] != '对手'

    b3c = compile_sub3c_rolling_briefing({
        'start_chapter': 4, 'end_chapter': 9,
        'volume_title': '西坡灵露', 'volume_goal': '稳过十功',
        'volume_stages': [{'title': '暗查反制', 'chapter_range': '第4-8章', 'protagonist_journey': '反制赵昊'}],
        'world_cursor_prose': '季末十功核验剩余7天',
        'recent_chapter_summaries': ['第1章《西坡残盂》[中章]：试药成功'],
        'active_cast_lines': ['- char_shenan「沈安」[active]：主角｜当前处境:西坡旧药庐'],
    })
    assert '## 一、滚动续批任务' in b3c
    assert '## 二、本卷阶段安排' in b3c
    assert '## 三、最新跨章《世界游标》' in b3c
    assert '[中章/]' not in b3c
