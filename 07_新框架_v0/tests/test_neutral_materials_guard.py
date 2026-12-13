"""Permanent anti-regression guard tests for the 12-item Neutral Materials & Zero-Omission Audit.

Locks in every user-approved invariant so mis-translations, hardcoded clichés, raw machine codes,
cross-genre leaks, single-camera misclassifications, and field drop-offs NEVER regress:
  1. Authentic 资料库.txt rules (板块50/57/60/148/149/156.5 + 2.7/7.2/7.4 + 板块91 good sub-rules) preserved;
  2. Zero hardcoded 4-person gender/peer cliché templates across genre KB, prompts, atlas & expression craft;
  3. Zero hardcoded single-story case plots in universal prompts (三叔求管事/洗铁镐/石碑承受不住/黑衣重伤);
  4. Zero 修仙 terminology leaking into Urban (`GENRE_DUSHI`) or Mystery (`GENRE_XUANYI`) dynamic packets;
  5. Zero raw machine-graph IDs (`C1.2`, `ID1-ID140`, `69.1`, `119.7`, `板块67`) in runtime craft & writer prompts;
  6. Zero contradictions (`删净一切礼貌` removed; `NON_POV_DIRECTOR_ONLY_KEYS & NON_HOSTILE_L2_ACTOR_FIELDS == set()`);
  7. Multi-camera flexibility preserved; solo scenes & quiet 2-person scenes NEVER misclassified as crowd scenes,
     and `compact_for_writer=True` returns each scene's real `recommended_excerpt_function` (not hardcoded 'confrontation');
  8. Concrete living-human traits (`life_background`, `appellations`, `memory_anchor`, `ooc_redline`, `current_mood`)
     flow cleanly from Step 2B into Step 5B, while Step 5B stays 0-ban and concise.
"""
from __future__ import annotations

import json
import pathlib
import re

from nw.context.briefing_compiler import compile_writer_briefing
from nw.director_lens import (
    NON_HOSTILE_L2_ACTOR_FIELDS,
    NON_POV_DIRECTOR_ONLY_KEYS,
    POV_ACTOR_INNER_FIELDS,
)
from nw.five_ring_engine import classify_narrative_unit, compile_unit_positive_recipe
from nw.genre_kb_bridge import (
    ARCHIVE_SYNERGY_CHAINS,
    _HUMAN_NATURE_VALUE_FAMILIES,
    build_step_genre_kb_packet,
    get_genre_diction_profile,
    get_genre_interaction_profile,
)
from nw.narrative_paradigms import CRAFT_MODULES, STEP_EXPLICIT_MATERIAL_SPECS
from nw.runtime_craft_knowledge import (
    SITUATIONAL_CRAFT_PACKS,
    STEP_RUNTIME_PHYSICS,
    THREE_NETWORKS_CAMERA_BINDING,
    format_runtime_craft_for_step,
)
from nw.step_materials_reader import (
    _COLON_STUB_SYNTHESIS_MAP,
    _is_purified_noise,
)
from nw.studio.character_atlas import EXTENDED_ETIQUETTE_ATTITUDE_CARDS
from nw.studio.expression_craft import BUILTIN_EXPRESSION_CARDS
from nw.substep_pipeline import (
    SUB1A_CONTRACT_PROMPT,
    SUB1B_OUTLINE_ADDENDUM,
    SUB2A_WORLD_PROMPT,
    SUB2B_CAST_PROMPT,
    SUB3A_VOLUME_STORY_PROMPT,
    SUB3B_VOLUME_PACING_PROMPT,
    SUB4B_SYNOPSIS_ADDENDUM,
    SUB5A_TRANSLATE_PROMPT,
)
from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT, PRE_WRITE_CRAFT_GUIDE, build_situation_card

REPO_WS = pathlib.Path(__file__).resolve().parents[1] / 'workspace'


def test_archive_integrity_and_no_overwritten_plates() -> None:
    # 1. Authentic plates are NOT overwritten in _COLON_STUB_SYNTHESIS_MAP
    for wrong_key in (
        '板块50 场景空间与静物镜头',
        '板块57 对话技术与人物语言艺术',
        '板块60 视角与六类分角色镜头',
        '板块148 观察·细节·做法',
        '板块149 权衡·判断·立场',
        '156.5_动作审美',
    ):
        assert wrong_key not in _COLON_STUB_SYNTHESIS_MAP

    # 2. Good sub-rules inside 板块91 are preserved while rigid 4-scene quotas stay blocked
    assert _is_purified_noise({'key': '板块91 场景结构检查#场景数量', 'excerpt': '每章是否恰好4个场景。'}) is True
    assert _is_purified_noise({'key': '板块91 场景结构检查#场景篇幅', 'excerpt': '场景3篇幅大于1.2倍。'}) is True
    assert _is_purified_noise({'key': '板块91 场景结构检查#场景内部因果', 'excerpt': '场景中的每个动作是否有前因。'}) is False
    assert _is_purified_noise({'key': '板块91 场景结构检查#场景结局不可逆', 'excerpt': '每个场景结束时是否有不可逆的变化。'}) is False

    # 3. No raw machine IDs inside _COLON_STUB_SYNTHESIS_MAP
    raw_id_re = re.compile(r'\b\d{1,3}\.\d{1,2}_?[\u4e00-\u9fff]+')
    for k, val in _COLON_STUB_SYNTHESIS_MAP.items():
        assert not raw_id_re.search(val), f'Raw ID leaked in _COLON_STUB_SYNTHESIS_MAP[{k}]: {val}'


def test_zero_hardcoded_cliches_and_zero_cross_genre_leaks() -> None:
    cliche_re = re.compile(
        r'(?:出众漂亮女性|出众女性|漂亮女性|看不透的神秘感男性|看库闲差|洗铁镐|竹竿换衣|裹石沉衣|拨石屑|三叔求管事|石碑承受不住|嘴上一套心里一套|黑衣重伤|删净一切礼貌)'
    )
    raw_code_re = re.compile(r'(?:C\d+\.\d+|E\d+\.\d+|ID\d+[–\-]ID\d+|\b119\.7\b|\b102\.2\b|\b124\.2\b|\b69\.1\b|\b73\.1\b)')

    # Check all universal prompts & runtime craft modules
    for name, text in (
        ('SUB1A', SUB1A_CONTRACT_PROMPT),
        ('SUB1B', SUB1B_OUTLINE_ADDENDUM),
        ('SUB2A', SUB2A_WORLD_PROMPT),
        ('SUB2B', SUB2B_CAST_PROMPT),
        ('SUB3A', SUB3A_VOLUME_STORY_PROMPT),
        ('SUB3B', SUB3B_VOLUME_PACING_PROMPT),
        ('SUB4B', SUB4B_SYNOPSIS_ADDENDUM),
        ('SUB5A', SUB5A_TRANSLATE_PROMPT),
        ('5B_VALVE', CHANNEL2_VALVE_WRITER_PROMPT),
        ('5B_GUIDE', PRE_WRITE_CRAFT_GUIDE),
        ('M9', json.dumps(CRAFT_MODULES['M9'], ensure_ascii=False)),
        ('3NET_CAM', json.dumps(THREE_NETWORKS_CAMERA_BINDING, ensure_ascii=False)),
        ('STEP_PHYS', json.dumps(STEP_RUNTIME_PHYSICS, ensure_ascii=False)),
        ('SIT_PACKS', json.dumps(SITUATIONAL_CRAFT_PACKS, ensure_ascii=False)),
        ('HUMAN_FAM', json.dumps(_HUMAN_NATURE_VALUE_FAMILIES, ensure_ascii=False)),
        ('SYNERGY', json.dumps(ARCHIVE_SYNERGY_CHAINS, ensure_ascii=False)),
        ('ATLAS_EXT', json.dumps(EXTENDED_ETIQUETTE_ATTITUDE_CARDS, ensure_ascii=False)),
        ('SPEC_2B', json.dumps(STEP_EXPLICIT_MATERIAL_SPECS['2B'], ensure_ascii=False)),
    ):
        assert not cliche_re.search(text), f'Hardcoded cliché leaked in {name}: {cliche_re.findall(text)}'
        assert not raw_code_re.search(text), f'Raw machine code leaked in {name}: {raw_code_re.findall(text)}'

    # Expression craft card #401 neutralized
    card_401 = next(c for c in BUILTIN_EXPRESSION_CARDS if c['id'] == 'exp-builtin-stratified-desires-cast')
    assert '出众女性' not in card_401['title']

    # Universal prompts must NOT leak xianxia-specific vocabulary
    xianxia_re = re.compile(r'(?:宗门|丹师|剑修|灵气|功法)')
    for uname, utext in (('SUB1A', SUB1A_CONTRACT_PROMPT), ('SUB1B', SUB1B_OUTLINE_ADDENDUM), ('SUB2A', SUB2A_WORLD_PROMPT), ('SUB2B', SUB2B_CAST_PROMPT)):
        assert not xianxia_re.search(utext), f'Xianxia term leaked in universal prompt {uname}: {xianxia_re.findall(utext)}'

    # Dynamic genre packets for Urban & Mystery across Steps 1A-5B must have ZERO xianxia terms & ZERO clichés
    for gids in (['GENRE_DUSHI'], ['GENRE_XUANYI']):
        for st, plan_st in (('1A', 'book_outline'), ('2B', 'story_cards'), ('3A', 'volume_outline'), ('4B', 'chapter_card'), ('5B', 'draft_chapter')):
            pkt = build_step_genre_kb_packet(REPO_WS, plan_st, gids, substep=st)
            blob = json.dumps(pkt, ensure_ascii=False)
            assert not cliche_re.search(blob), f'Cliché in {gids} {st}'
            assert not xianxia_re.search(blob), f'Xianxia term in {gids} {st}: {xianxia_re.findall(blob)}'
            rc_txt = format_runtime_craft_for_step(st)
            assert not raw_code_re.search(rc_txt), f'Raw code in runtime_craft {st}'


def test_multi_camera_classification_and_excerpt_routing() -> None:
    # 1. Solo scene mentioning "大坪考核" in thought MUST stay UNIT_SOLO_MIND (NOT UNIT_WIDE_SPOTLIGHT!)
    solo_sc = {
        'scene_header': '青云外门丹房后院炭棚',
        'cast_alive_state': '林砚一人独处炭棚，准备明早赴大坪考核交验样丹。',
        'action_and_natural_turn': '指背试温撤掉松烟柴，捏碎丹丸闻出药香。',
    }
    meta_solo = classify_narrative_unit(solo_sc)
    assert meta_solo['unit_type'] == 'UNIT_SOLO_MIND'
    rec_solo = compile_unit_positive_recipe(solo_sc, compact_for_writer=True)
    assert rec_solo['recommended_excerpt_function'] == 'inner_monologue_shift'

    # 2. Quiet 2-person autopsy room using "冷白全景" in camera_direction MUST stay dialogue (NOT crowd!)
    morgue_sc = {
        'scene_header': '市局地下一层解剖室',
        'camera_direction': '从解剖室冷白全景切入无影灯下的铁链与封条微距细节，对话时切双人近景',
        'cast_alive_state': '顾深正在刮取铁链样本，周正海推门进来等初检结果。',
    }
    meta_morgue = classify_narrative_unit(morgue_sc)
    assert meta_morgue['unit_type'] == 'UNIT_COGNITIVE_DIALOGUE'
    rec_morgue = compile_unit_positive_recipe(morgue_sc, compact_for_writer=True)
    assert rec_morgue['recommended_excerpt_function'] == 'dialogue_duel'

    # 3. Genuine crowd scene stays UNIT_WIDE_SPOTLIGHT with multi-camera directive & payoff_climax excerpt
    crowd_sc = {
        'scene_header': '外门丹坪核验台',
        'cast_alive_state': '众人围在台下交验，周执事唱名评级，沈青禾立在东侧高台翻看名册。',
        'action_and_natural_turn': '当众掐开半粒样丹升起青烟，全场议论纷纷。',
    }
    rec_crowd = compile_unit_positive_recipe(crowd_sc, compact_for_writer=True)
    assert rec_crowd['unit_type'] == 'UNIT_WIDE_SPOTLIGHT'
    assert '自由组合多镜头' in rec_crowd['directive']
    assert rec_crowd['recommended_excerpt_function'] == 'payoff_climax'


def test_director_lens_consistency_and_living_human_5b_handoff() -> None:
    # 1. Zero contradiction between NON_POV_DIRECTOR_ONLY_KEYS and NON_HOSTILE_L2_ACTOR_FIELDS
    l2_keys = {k for k, _ in NON_HOSTILE_L2_ACTOR_FIELDS}
    assert (NON_POV_DIRECTOR_ONLY_KEYS & l2_keys) == set()

    # 2. Concrete living-human traits reach Step 5B for POV & L2
    pov_keys = {k for k, _ in POV_ACTOR_INNER_FIELDS}
    assert {'life_background', 'world_cognition', 'want', 'current_mood', 'appellations', 'memory_anchor', 'ooc_redline'} <= pov_keys
    assert {'life_background', 'appellations', 'memory_anchor', 'current_mood', 'ooc_redline'} <= l2_keys

    # 3. Keep reviewer word lists separate while retaining each genre's etiquette.
    sit_card = build_situation_card({'title': '验丹', 'goal': '过关'}, 'c1', [], [], has_design=True)
    assert '不在正文清点' not in sit_card['craft_reminder']

    for gid in ('GENRE_XIANXIA', 'GENRE_DUSHI', 'GENRE_XUANYI'):
        brief = compile_writer_briefing({
            'pov': 'c1',
            'items': [
                {'source': 'project_card_reference', 'text': json.dumps({'genres': [{'id': gid}]}, ensure_ascii=False)},
                {'source': 'card:c1', 'text': json.dumps({'name': '主角', 'role': '主角', 'appellations': '直呼师兄', 'memory_anchor': '指背试温'}, ensure_ascii=False)},
                {'source': 'scene:ch1', 'text': json.dumps({
                    'title': '测试章', 'pov': 'c1', 'zoom_mode': 'micro_ignition',
                    'chapter_causal_spine': '查出异常后当场反制',
                    'chapter_script': [{'scene_no': 1, 'scene_header': '出租屋', 'cast_alive_state': '主角独处核账', 'action_and_natural_turn': '核出账目漏洞'}],
                }, ensure_ascii=False)},
            ],
        })
        sec4 = brief.split('## 四、', 1)[1].split('\n## ', 1)[0]
        assert get_genre_diction_profile([gid])['review_word_guidance'] not in sec4
        assert get_genre_interaction_profile([gid])['address_and_etiquette'] in sec4
        assert '指背试温' in brief and '直呼师兄' in brief
