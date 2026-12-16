"""Regression tests for all empirically verified P1 handoff, prompt hygiene, and Studio quality fixes."""
from __future__ import annotations

import json
from pathlib import Path

from nw.arc_engine import compile_antagonist_sim_briefing
from nw.context.stage_briefings import (
    _render_character_card,
    _render_reference_block,
    _render_villain_and_npc_clock_section,
    _render_world_card,
)
from nw.craft_specs_base import truncate_lines_to_budget
from nw.llm.base import GenResult
from nw.models import Run
from nw.store import Store, now
from nw.story_state import adopt_story
from nw.studio.production_views import ProductionViews
from nw.substep_pipeline import (
    compile_sub3b_briefing,
    compile_sub4a_briefing,
    compile_sub4b_briefing,
    normalize_character_card,
)
from nw.task_models import InputManifest, canonical, content_sha256
from nw.tasks import freeze_manifest


def test_p1_1_antagonist_sim_strips_spoilers_and_arc_blueprint_reaches_step4() -> None:
    """Antagonist sim must not leak protagonist spoilers/clocks, and active_arc_brief must reach Step 4A & 4B."""
    protag_journey = '当夜林尘在旧器房修补青铜残碑觉醒铸脉灵纹，次日震裂测脉石碑一角拿下甲等。'
    ant_brief = compile_antagonist_sim_briefing({
        'antagonist_card': {
            'id': 'char_linhao',
            'name': '林豪',
            'role': '林氏大房嫡子',
            'situation': '刚稳固凝气六层巅峰',
            'knowledge_scope': '知晓父亲借矿枯削弱旁系，尚不知林渊暗通赤砂帮的卖族底细',
            'asymmetric_relations': [{
                'target_name': '林尘',
                'surface_attitude': '居高临下',
                'knows_about_target': '严重低估林尘的实战狠劲与铸脉灵纹底牌',
            }],
        },
        'arc_seed': {
            'title': '测脉大比',
            'chapter_range': '第1-10章',
            'protagonist_journey': protag_journey,
            'growth_incentive': protag_journey,
            'opponent_depth_and_moves': '在大比上借规矩压制旁系，稳夺玄霄宗举荐令',
        },
        'world_cards': [
            {
                'id': 'world_black_iron_mine_and_stele',
                'title': '黑铁矿与残碑',
                'rule': '黑铁灵矿近三年减产；实则地底埋有地髓炉心并布设吸灵邪阵。',
            },
            {
                'id': 'world_independent_subplots',
                'title': 'NPC自主事件与势力暗线时钟',
                'world_autonomous_events': '沈清秋暗查黑市精矿外流',
            },
        ],
        'forbidden_spoiler_terms': ['地髓炉心', '吸灵邪阵'],
    })
    assert '震裂测脉石碑' not in ant_brief
    assert '地髓炉心' not in ant_brief
    assert '吸灵邪阵' not in ant_brief
    assert '铸脉灵纹底牌' not in ant_brief
    assert '沈清秋暗查黑市精矿外流' not in ant_brief
    assert '稳夺玄霄宗举荐令' in ant_brief

    arc_brief = '## 当前单元博弈弧棋谱（vol1_arc1｜「测脉破局」｜第1–5章）\n- 核心对手「林豪」真实棋路：先手[当众立标尺]'
    payload_4 = {
        'chapter_index': 1,
        'current_detailed_chapter': {'title': '旧器房残碑鸣', 'event_progression': '林尘修炉脚起开残碑。'},
        'active_arc_brief': arc_brief,
    }
    assert 'vol1_arc1' in compile_sub4a_briefing(payload_4)
    assert 'vol1_arc1' in compile_sub4b_briefing(payload_4)


def test_p1_2_life_background_not_situation_ch2_cursor_v2_state_and_diction() -> None:
    """`life_background` never copies `situation`; Ch2 Step 4A carries world_cursor + v2 state; non-historical warns on earthly hours."""
    nc = normalize_character_card({
        'id': 'char_linhao',
        'name': '林豪',
        'role': '大房嫡子',
        'situation': '测脉大比前夕刚稳固凝气六层巅峰',
    })
    assert nc.get('life_background', '') != '测脉大比前夕刚稳固凝气六层巅峰'

    b4a = compile_sub4a_briefing({
        'chapter_index': 2,
        'current_detailed_chapter': {'title': '演武场裂碑', 'event_progression': '林尘登台测脉。'},
        'character_cards': [{
            'id': 'char_linchen',
            'name': '林尘',
            'updated_at_chapter': 1,
            'current_state': '已确认残碑可提纯灵石',
            'physical_state': '凝气四层关窍已松动',
            'current_mood': '冷静笃定',
            'resources_held': '半块精铁料',
        }],
        'world_cursor_in': {'countdowns': {'测脉大比': '次日清晨开启'}},
    })
    assert '凝气四层关窍已松动' in b4a
    assert '半块精铁料' in b4a
    assert '次日清晨开启' in b4a

    # Step 3B sub_arcs & non-historical time wording
    b3b_xh = compile_sub3b_briefing(
        {'volume_index': 1, 'wizard_preferences': {'genre_ids': ['GENRE_XUANHUAN']}},
        {'title': '第一卷', 'sub_arcs': [{'arc_title': '城主府查矿线', 'trigger': '黑市精矿外流'}]},
    )
    assert '城主府查矿线' in b3b_xh
    assert '地支时辰词' in b3b_xh

    b3b_hist = compile_sub3b_briefing(
        {'volume_index': 1, 'wizard_preferences': {'genre_ids': ['GENRE_LISHI']}},
        {'title': '第一卷'},
    )
    assert '地支时辰词' not in b3b_hist


def test_p1_3_zero_card_clock_duplication_no_raw_repr_and_sentence_safe_clipping() -> None:
    """World/character/clock cards must not duplicate text, leak Python dict/list reprs, or chop mid-sentence."""
    w_rendered = _render_world_card({
        'id': 'world_power',
        'title': '修炼体系',
        'rule': '修炼分凝气、开脉、筑基六大境。每进一层灵力厚重三成。',
        'text': '核心机制：修炼分凝气、开脉、筑基六大境。每进一层灵力厚重三成。',
    }, compact=True)
    assert w_rendered.count('凝气、开脉、筑基') == 1

    clk_rendered = _render_villain_and_npc_clock_section([{
        'id': 'world_independent_subplots',
        'title': 'NPC自主事件与势力暗线时钟',
        'world_autonomous_events': '沈清秋截获黑市玄铁；玄霄宗使者定下贡额核验期',
        'text': '沈清秋截获黑市玄铁\n玄霄宗使者定下贡额核验期',
    }])
    assert clk_rendered.count('沈清秋截获黑市玄铁') == 1

    c_rendered = _render_character_card({
        'id': 'char_linchen',
        'name': '林尘',
        'role': '主角',
        'situation': '居于旧器房偏院',
        'life_background': '居于旧器房偏院',
        'appellations': {'周铁山': '周叔', '林柏': '三叔'},
        'want': '突破凝气四层',
        'text': '定位：主角；核心诉求：突破凝气四层；初始处境：居于旧器房偏院',
    }, mode='full')
    assert c_rendered.count('居于旧器房偏院') == 1
    assert c_rendered.count('突破凝气四层') == 1
    assert "{'周铁山'" not in c_rendered
    assert '周铁山:周叔' in c_rendered

    refs = '\n'.join(_render_reference_block({'step_usage_rules': ['守住上游事实', '按需取用技法']}))
    assert "['守住上游事实'" not in refs
    assert '守住上游事实；按需取用技法' in refs

    clipped = truncate_lines_to_budget(
        ['第一条短规则。', '第二条很长很长的规则说明，前半句完整落地，后半句故意超出预算截断测试用字。'],
        max_chars=36,
    )
    assert clipped.endswith(('。', '…'))
    assert '故意超' not in clipped


def test_p1_4_review_for_draft_resolves_natural_briefing_and_ignores_prose_reading(tmp_path: Path) -> None:
    """`review_for_draft` must resolve natural-briefing reviews via input_manifests and ignore prose-reading runs."""
    with Store(tmp_path / 'proj_q', create=True, test_mode=True) as store:
        store.init_project('P14质量面板测试')
        store.add_brief('测试审稿读取', '无')
        adopt_story(store, {
            'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': [],
        }, {})
        ch = store.add_chapter(1, '第一章')
        sc = store.add_scene(ch.id, 1, '{"title": "旧器房"}')

        # Create draft v1
        w_pkg = {'items': []}
        w_m = InputManifest(
            id='run:w1', purpose='write',
            settings={'provider': 'openai_compat', 'model': 'm', 'params': {},
                      'prompt_version': 'story-write-v1', 'base_url': None, 'timeout': 30, 'stream': False},
            context_sha256=content_sha256(w_pkg), branch_id='main', state_revision=0,
            story_order=1, disclosure_order=(1, 1, 0),
        )
        freeze_manifest(store, w_m, w_pkg)
        store.add_run(Run('w1', sc.id, 'write', 'openai_compat', 'm', '{}',
                          canonical({'manifest_id': 'run:w1'}), canonical(w_pkg), '', 'error', '{}', now(), ''))
        _, draft = store.finish_run('w1', GenResult(text='正文初稿内容。', finish_reason='complete', usage={}, request_id='w1', raw={}))

        # Create natural-briefing main review (non-JSON user prompt!)
        r_m = InputManifest(
            id='run:rev1', purpose='review',
            settings={'provider': 'openai_compat', 'model': 'm', 'params': {},
                      'prompt_version': 'novel-review-v1', 'base_url': None, 'timeout': 30, 'stream': False},
            context_sha256=content_sha256(w_pkg), branch_id='main', state_revision=0,
            story_order=1, disclosure_order=(1, 1, 0),
            dependency_refs=({'id': draft.id, 'kind': 'draft', 'sha256': content_sha256(draft.text), 'version': 1},),
        )
        freeze_manifest(store, r_m, w_pkg)
        r_snap = {
            'provider': 'openai_compat', 'model': 'm', 'params': {},
            'prompt_version': 'novel-review-v1', 'manifest_id': 'run:rev1',
            'messages': [{'role': 'user', 'content': '## 一、待审正文\n正文初稿内容。'}],
        }
        store.add_run(Run('rev1', sc.id, 'review', 'openai_compat', 'm', '{}',
                          canonical(r_snap), canonical(w_pkg), '', 'error', '{}', now(), ''))
        store.finish_run('rev1', GenResult(
            text=json.dumps({'recommendation': 'pass', 'verdict': 'PASS_UNTOUCHED', 'notes': '全绿通过', 'core_changes': []}, ensure_ascii=False),
            finish_reason='complete', usage={}, request_id='rev1', raw={},
        ))

        # Also insert a later prose-reading run (kind='review') that MUST be ignored by review_for_draft
        pr_snap = {
            'provider': 'openai_compat', 'model': 'm', 'params': {},
            'prompt_version': 'novel-prose-reading-v1', 'manifest_id': 'run:pr1',
            'messages': [{'role': 'user', 'content': '## 待盲读正文\n正文初稿内容。'}],
        }
        store.add_run(Run('pr1', sc.id, 'review', 'openai_compat', 'm', '{}',
                          canonical(pr_snap), canonical(w_pkg), '', 'error', '{}', now(), ''))
        store.finish_run('pr1', GenResult(
            text='{"issues": []}', finish_reason='complete', usage={}, request_id='pr1', raw={},
        ))

        found = ProductionViews.review_for_draft(store, sc.id, draft.id)
        assert found is not None
        assert found['run_id'] == 'rev1'
        assert found['result']['recommendation'] == 'pass'
        assert found['result']['notes'] == '全绿通过'
