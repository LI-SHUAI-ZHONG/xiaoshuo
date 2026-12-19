"""Regression tests for 4-platform writing-step channels (default: Fanqie / 番茄小说)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import (
    compile_direction_briefing,
    compile_plan_briefing,
    format_project_card_prose,
)
from nw.models import Draft
from nw.platform_channels import (
    DEFAULT_PLATFORM_CHANNEL,
    PLATFORM_CHANNELS,
    list_platform_channels,
    normalize_platform_channel,
)
from nw.project_card import project_card_reference, reference_platform_channel, save_project_card
from nw.scene_messages import draft_messages
from nw.store import Store
from nw.studio.production_inputs import freeze_wizard
from nw.substep_pipeline import (
    compile_sub1a_briefing,
    compile_sub2a_briefing,
    compile_sub2b_briefing,
    compile_sub2c_briefing,
    compile_sub3a_briefing,
    compile_sub3b_briefing,
    compile_sub3c_rolling_briefing,
    compile_sub4a_briefing,
    compile_sub4b_briefing,
)


class _StubLib:
    def get_type(self, ident: str) -> dict:
        return {
            'id': ident, 'name': ident, 'definition': '', 'includes': [], 'excludes': [],
            'features': [], 'examples': [], 'counterexamples': [], 'version': 0,
        }


def test_four_platform_channels_default_fanqie_and_clean_voice() -> None:
    chs = list_platform_channels()
    assert [c['id'] for c in chs] == ['fanqie', 'qidian', 'jinjiang', 'qimao']
    assert chs[0]['default'] is True and DEFAULT_PLATFORM_CHANNEL == 'fanqie'
    assert normalize_platform_channel('') == 'fanqie'
    assert normalize_platform_channel('番茄小说') == 'fanqie'
    assert normalize_platform_channel('起点') == 'qidian'
    assert normalize_platform_channel('jjwxc') == 'jinjiang'
    assert normalize_platform_channel('七猫免费小说') == 'qimao'

    ban_re = re.compile(r'红线|严禁|严防|切忌|绝不|必须|禁止')
    slap_re = re.compile(r'装逼打脸|倒吸凉气|停杯|泼妇反派')
    for pid, prof in PLATFORM_CHANNELS.items():
        for sk, sv in prof['steps'].items():
            blobs = sv.values() if isinstance(sv, dict) else [sv]
            for b in blobs:
                assert not ban_re.findall(str(b)), f'{pid}.{sk} leaked ban: {ban_re.findall(str(b))}'
                assert not slap_re.findall(str(b)), f'{pid}.{sk} leaked slapface: {slap_re.findall(str(b))}'


def test_entry_default_fanqie_propagates_across_steps_0_to_6_and_switches(tmp_path: Path) -> None:
    wiz_default = freeze_wizard(
        {
            'design_mode': 'auto',
            'creative_workflow': True,
            'combo': {'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_XUANYI'], 'tropes': ['TR_FANREN']},
        },
        library=_StubLib(),
        six_step=True,
    )
    assert wiz_default['platform_channel'] == 'fanqie'

    wiz_jj = freeze_wizard(
        {
            'design_mode': 'auto',
            'platform_channel': '晋江',
            'creative_workflow': True,
            'combo': {'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_XIANHUN']},
        },
        library=_StubLib(),
        six_step=True,
    )
    assert wiz_jj['platform_channel'] == 'jinjiang'

    store = Store(tmp_path / 'fq_book', create=True, test_mode=True)
    store.init_project('井底青灯')
    try:
        save_project_card(store, wiz_default)
        ref = project_card_reference(store)
        assert reference_platform_channel(ref) == 'fanqie'
        assert '番茄小说' in format_project_card_prose(ref)
    finally:
        store.connection.close()

    base_p = {'project_card_reference': ref, 'brief': {'text': '药徒凭残灯剥毒破局'}}
    step_outputs = {
        'Step0': compile_direction_briefing(base_p),
        '1A': compile_sub1a_briefing(base_p),
        '1B': compile_plan_briefing('book_outline', {**base_p, 'book_contract': {'title': '青灯借道'}}),
        '2A': compile_sub2a_briefing({**base_p, 'book_outline': {'title': '青灯借道'}}),
        '2B': compile_sub2b_briefing({**base_p, 'book_outline': {'title': '青灯借道'}}, [{'id': 'w1', 'title': '灵脉'}]),
        '2C': compile_sub2c_briefing(base_p, [{'id': 'w1', 'title': '灵脉'}], [{'id': 'c1', 'name': '沈青'}]),
        '3A': compile_sub3a_briefing({**base_p, 'volume_index': 1, 'book_outline': {'title': '青灯借道'}}),
        '3B': compile_sub3b_briefing({**base_p, 'volume_index': 1}, {'title': '第一卷', 'goal': '破局'}),
        '3C': compile_sub3c_rolling_briefing({**base_p, 'start_chapter': 9, 'end_chapter': 16, 'volume_title': '第一卷'}),
        '4A': compile_sub4a_briefing({**base_p, 'chapter_index': 1, 'current_detailed_chapter': {'title': '井底青灯', 'event_progression': '夜下塌井照尸反杀赵三'}}),
        '4B': compile_sub4b_briefing({**base_p, 'chapter_index': 1, 'current_detailed_chapter': {'title': '井底青灯', 'event_progression': '夜下塌井照尸反杀赵三'}}),
    }
    for tag, txt in step_outputs.items():
        assert '番茄通道' in txt, f'{tag} missing Fanqie channel guidance'

    pkg5 = {
        'items': [
            {'source': 'project_card_reference', 'text': json.dumps(ref, ensure_ascii=False)},
            {
                'source': 'scene:sc_1',
                'text': json.dumps(
                    {'title': '井底青灯', 'pov': 'c1', 'chapter_script': [{'scene_header': '子夜·老井', 'action_and_natural_turn': '探井取筹'}]},
                    ensure_ascii=False,
                ),
            },
            {'source': 'card:c1', 'text': json.dumps({'name': '沈青', 'role': '主角'}, ensure_ascii=False)},
        ]
    }
    b5 = compile_writer_briefing(pkg5)
    assert '平台通道（番茄小说）' in b5

    msgs6, _ = draft_messages(
        pkg5,
        'review',
        Draft(id='d1', scene_id='sc_1', version=1, text='正文试写', status='draft', run_id='r1', created_at='2026-12-14T00:00:00Z'),
        None, None, '', (),
    )
    # Review the directed scene against the same platform brief that reached its writer.
    cue = next(line for line in b5.splitlines() if '平台通道（番茄小说）' in line).lstrip('- ')
    assert cue in msgs6[0]['content']
    assert '逐场清点谁在扛事' not in msgs6[0]['content']
    # Ensure no rigid single-template / numeric-quota lock-ins slipped into Fanqie channel
    fq_blob = json.dumps(PLATFORM_CHANNELS['fanqie'], ensure_ascii=False)
    for rigid in ('1–3 行', '不超过一两章', '十章左右', '新手破局 → 进阶放大', '第 1 章直接抛出', '第 2 章借底牌'):
        assert rigid not in fq_blob, f'Rigid formula leaked into fanqie channel: {rigid}'

    for pid, marker in (('qidian', '起点通道'), ('jinjiang', '晋江通道'), ('qimao', '七猫通道')):
        out = compile_sub3b_briefing({'platform_channel': pid, 'volume_index': 1}, {'title': '卷一', 'goal': '目标'})
        assert marker in out


def test_restored_historical_depth_fields_in_steps_2_to_4_with_zero_bans() -> None:
    from nw.substep_pipeline import (
        SUB2A_WORLD_PROMPT,
        SUB2B_CAST_PROMPT,
        SUB3A_VOLUME_STORY_PROMPT,
        SUB3B_VOLUME_PACING_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
    )
    from nw.narrative_paradigms import get_explicit_material_specs

    for tok in ('structural_tension', 'time_and_terminology', 'scene_visuals'):
        assert tok in SUB2A_WORLD_PROMPT
    for tok in (
        'public_persona', 'values_and_worldview_scale', 'decision_and_bias', 'moral_stance',
        'emotional_traits', 'current_mood', 'ooc_redline', 'world_binding', 'story_function',
        'golden_finger', 'arc_type', 'arc_start', 'arc_direction', 'arc_milestones',
    ):
        assert tok in SUB2B_CAST_PROMPT
    for tok in ('chapter_range', 'beat_role', 'promise_slot', 'hook_direction'):
        assert tok in SUB3A_VOLUME_STORY_PROMPT
    assert 'pacing_table' not in SUB3B_VOLUME_PACING_PROMPT
    for tok in ('chapter_payoff', 'emotional_arc', 'character_initial_moods', 'chapter_hook', 'arc_beat', 'disclosure_order', 'spatial_anchor'):
        assert tok in SUB4B_SYNOPSIS_ADDENDUM

    s3a_keys = {k for k, _ in get_explicit_material_specs('3A')}
    s3b_keys = {k for k, _ in get_explicit_material_specs('3B')}
    assert {'43.1_资源争夺', '102.2_', '118.1_系统化记录每个行动累积的代价'} <= s3a_keys
    assert {'121.21_配角的密度控制', '102.2_', '122.3_推进速度控制', '板块62 节奏控制#情绪承接'} <= s3b_keys

    ban_re = re.compile(r'红线|严禁|严防|切忌|绝不|必须|禁止')
    for name, txt in (('2A', SUB2A_WORLD_PROMPT), ('2B', SUB2B_CAST_PROMPT), ('3B', SUB3B_VOLUME_PACING_PROMPT), ('4B', SUB4B_SYNOPSIS_ADDENDUM)):
        assert not ban_re.findall(txt), f'{name} leaked ban words: {ban_re.findall(txt)}'
