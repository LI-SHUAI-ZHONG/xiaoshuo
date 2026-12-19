"""Zero-token deterministic Natural-Language Stage Briefing Compilers for Steps 0-4 & Step 6.

Mirrors `briefing_compiler.py` (Step 5) across the rest of the 6-step workflow:
  - Internal `input_manifests` continue to freeze exact structured JSON + SHA256 for audit,
    UI editing, hard validation, and deterministic state replay.
  - Real LLM calls (`should_use_natural_briefing(...) == True`) receive priority-ordered,
    zero-JSON-jargon Chinese Markdown prompt briefings tailored to each downstream step:
      * Step 0 (`book_directions`): `compile_direction_briefing`
      * Step 1 (`book_outline`):    `compile_plan_briefing('book_outline', payload)`
      * Step 2 (`story_cards`):     `compile_plan_briefing('story_cards', payload)`
      * Step 3 (`volume_outline`):  `compile_plan_briefing('volume_outline', payload)`
      * Step 4 (`chapter_card`):    `compile_plan_briefing('chapter_card', payload)`
      * Step 6 (`review`/`revise`): `compile_review_or_revise_briefing(...)`
"""
from __future__ import annotations

import json
import re
from typing import Any

from nw.context.briefing_compiler import _format_value, _safe_json
from nw.director_lens import clip_clean_sentence


def _nonempty(val: Any) -> str:
    return str(val).strip() if val is not None and str(val).strip() else ''


_BOILERPLATE_CONCEPT_MARKERS = (
    '晋阶辅材', '受测者', '长期使用待验项', '副作用阈值', '改良型修行耗材',
    '分别设定总剂量', '限额防护器', '封存型传承资源', '分别建模',
    '在转换仪式中消耗', '用于稳定过程或降低失败风险', '通过吸收或外用发挥用途',
    '满足触发条件时消耗储量', '超出负荷会破损', '失去下一阶段的保障',
    '购得或以资格换取', '以同类原料经专业加工取得', '经交换、继承或委托取得',
)


def _clean_concept_guide_lines(cg: str, *, max_lines: int = 8, line_cap: int = 240) -> list[str]:
    """Filter out FDA/clinical-trial concept boilerplate while keeping genuine world/genre lore."""
    kept: list[str] = []
    for raw_ln in str(cg or '').splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if any(m in ln for m in _BOILERPLATE_CONCEPT_MARKERS):
            # Keep only sub-sentences that don't contain the boilerplate wall
            clean_subs = [
                s.strip()
                for s in re.split(r'[；;。]', ln)
                if s.strip() and not any(m in s for m in _BOILERPLATE_CONCEPT_MARKERS)
            ]
            if not clean_subs:
                continue
            ln = '；'.join(clean_subs)
            # Drop lone bare prefixes like "道具/器物/资源概念与用法："
            if len(ln) <= 18 and ln.endswith(('：', ':')):
                continue
        kept.append(clip_clean_sentence(ln, line_cap))
        if len(kept) >= max_lines:
            break
    # Drop orphan section-header-only lines when no substantive body lines survived
    if kept and all(ln.startswith('【') and ln.endswith('】') for ln in kept):
        return []
    return kept


def format_project_card_prose(
    reference: dict[str, Any] | None,
    *,
    include_instruction: bool = True,
    include_concept_guide: bool = True,
    compact_concept_guide: bool = False,
) -> str:
    """Render `project_card_reference` into clean readable Chinese prose (zero escaped JSON)."""
    if not isinstance(reference, dict):
        return ''
    card = reference.get('card') if isinstance(reference.get('card'), dict) else reference
    if not isinstance(card, dict) or not card:
        return ''
    lines: list[str] = ['【本书项目卡】']
    if include_instruction and _nonempty(reference.get('instruction')):
        lines.append(_nonempty(reference['instruction']))
    if title := _nonempty(card.get('title')):
        lines.append(f'- 书名：{title}')
    from nw.platform_channels import get_platform_channel_profile, normalize_platform_channel
    _pc_id = normalize_platform_channel(card.get('platform_channel') or card.get('platform') or card.get('target_platform'))
    _pc_prof = get_platform_channel_profile(_pc_id)
    lines.append(f"- 目标平台写作通道：{_pc_prof['name']}（{_pc_prof['id']} · {_pc_prof['badge']}）")
    if isinstance(cp := card.get('combo_profile'), dict) and _nonempty(cp.get('label')):
        lines.append(f'- 精准产品组合：{cp["label"]}（频道隔离：{cp.get("channel_name") or cp.get("channel") or ""}）')
    if isinstance(pb := card.get('combo_playbook'), dict) and isinstance(pb.get('product_dna'), dict):
        dna = pb['product_dna']
        from nw.studio.combo_playbooks import LEGACY_MARTIAL_FORMULA
        if (_nonempty(dna.get('core_payoff_formula')) and dna.get('core_payoff_formula') != LEGACY_MARTIAL_FORMULA
                and (not cp or pb.get('locked') or pb.get('version', 1) != 1)):
            lines.append(f'- 本产品专属看点公式：{dna["core_payoff_formula"]}')
    if idea := _nonempty(card.get('author_idea')):
        lines.append(f'- 作者构想：{idea[:500]}')
    if cons := _nonempty(card.get('author_constraints')):
        lines.append(f'- 作者硬约束：{cons[:420]}')
    _anchor_bits = [
        f'{lbl}：{_nonempty(card.get(k))[:120]}'
        for k, lbl in (
            ('narrative_person', '叙述人称'),
            ('story_drive_mode', '主驱动轴'),
            ('ending_tone', '结局基调'),
            ('golden_finger_hint', '金手指设定'),
        )
        if _nonempty(card.get(k))
    ]
    if _anchor_bits:
        lines.append('- 作者立项锚点：' + ' ｜ '.join(_anchor_bits))
    lp = card.get('length_preferences') if isinstance(card.get('length_preferences'), dict) else {}
    from nw.length_settings import format_length_preferences
    if length := format_length_preferences(lp, estimate_chapters=not compact_concept_guide):
        lines.append('- 篇幅规划：' + length)

    genres = card.get('genres') if isinstance(card.get('genres'), list) else []
    if genres:
        seen_cg: set[str] = set()
        seen_ch: set[str] = set()
        if include_concept_guide and not compact_concept_guide:
            lines.append('- 所属类型与概念知识（防跑偏参考）：')
            for g in genres[:4]:
                if not isinstance(g, dict):
                    continue
                gname = _nonempty(g.get('name')) or _nonempty(g.get('id'))
                gdef = _nonempty(g.get('definition'))[:260]
                lines.append(f'  · 类型「{gname}」' + (f'：{gdef}' if gdef else ''))
                if cg := _nonempty(g.get('concept_guide')):
                    cleaned_cg = _clean_concept_guide_lines(cg, max_lines=6, line_cap=240)
                    # Strip genre-prefix tag when deduplicating inherited child concept_guide
                    body_sig = '|'.join(
                        re.sub(r'^【[^】]+】', '', cln).strip() for cln in cleaned_cg
                    ).strip()
                    if cleaned_cg and body_sig and body_sig not in seen_cg:
                        seen_cg.add(body_sig)
                        for cln in cleaned_cg:
                            lines.append(f'    {cln}')
                inc = [
                    str(x).strip()
                    for x in (g.get('includes') or ())[:6]
                    if str(x).strip() and not any(m in str(x) for m in _BOILERPLATE_CONCEPT_MARKERS)
                ]
                exc = [str(x).strip() for x in (g.get('excludes') or ())[:6] if str(x).strip()]
                if inc:
                    lines.append('    包含要点：' + '；'.join(x[:120] for x in inc))
                if exc:
                    lines.append('    排除红线：' + '；'.join(x[:120] for x in exc))
                cb = g.get('corpus_binding') if isinstance(g.get('corpus_binding'), dict) else {}
                ch = []
                for x in (cb.get('craft_highlights') or ())[:5]:
                    xs = str(x).strip()
                    if xs and xs not in seen_ch:
                        seen_ch.add(xs)
                        ch.append(xs)
                if ch:
                    lines.append('    该类型实战拆解写法要点：' + '；'.join(x[:150] for x in ch))
        elif include_concept_guide and compact_concept_guide:
            # Lean Step 5/6 mode: preserve concise genre cues (<= 220 chars) while skipping multi-KB textbook walls!
            gnames = [_nonempty(g.get('name')) or _nonempty(g.get('id')) for g in genres[:4] if isinstance(g, dict)]
            gnames = [gn for gn in gnames if gn]
            if gnames:
                lines.append('- 所属类型：' + ' / '.join(gnames))
            for g in genres[:2]:
                if not isinstance(g, dict):
                    continue
                if cg := _nonempty(g.get('concept_guide')):
                    all_clns = _clean_concept_guide_lines(cg, max_lines=6, line_cap=160)
                    # L8 fix: prioritize concrete genre mechanics/hierarchy/anti-drift rules over generic header/public-canon lines!
                    body_clns = [ln for ln in all_clns if not (ln.startswith('【') and ln.endswith('】'))]
                    substantive = [
                        ln for ln in body_clns
                        if not any(tok in ln[:24] for tok in ('公域可直接沿用', '可自然借鉴的公域', '公域与类型常识', '公域典故'))
                    ]
                    kept_clns = (substantive[:2] if substantive else body_clns[:2]) or all_clns[:2]
                    body_sig = '|'.join(
                        re.sub(r'^【[^】]+】', '', cln).strip() for cln in kept_clns
                    ).strip()
                    if kept_clns and body_sig and body_sig not in seen_cg:
                        seen_cg.add(body_sig)
                        lines.append('  · 类型要点：' + '；'.join(kept_clns)[:300])
        else:
            gnames = [_nonempty(g.get('name')) or _nonempty(g.get('id')) for g in genres[:4] if isinstance(g, dict)]
            gnames = [gn for gn in gnames if gn]
            if gnames:
                lines.append('- 所属类型：' + ' / '.join(gnames))

    prefs = card.get('preferences') if isinstance(card.get('preferences'), list) else []
    if prefs:
        pref_strs = [
            f"{_nonempty(p.get('name')) or _nonempty(p.get('id'))}"
            + (f"（{_nonempty(p.get('meaning'))[:80]}）" if _nonempty(p.get('meaning')) else '')
            for p in prefs[:8] if isinstance(p, dict)
        ]
        if pref_strs:
            lines.append('- 立项偏好：' + '；'.join(pref_strs))
    return '\n'.join(lines)


def _render_book_outline_prose(
    body: dict[str, Any] | None, *, focus: str = 'general', volume_index: int | None = None,
    character_cards: list[dict[str, Any]] | None = None,
) -> list[str]:
    if not isinstance(body, dict) or not body:
        return []
    lines: list[str] = []
    if title := _nonempty(body.get('title')):
        lines.append(f'- 书名：{title}')
    assigned = False
    if focus == 'story_cards':
        from nw.book_design import outline_for_reader
        body = outline_for_reader(body)
    if focus == 'volume':
        from nw.volume_handoff import volume_passages

        if volume_index is not None and (passages := volume_passages(body, volume_index)):
            assigned = True
            lines.extend(passages)
    if focus in ('story_cards', 'volume'):
        from nw.outline_handoff import outline_cast_rows, outline_protagonist_name
        names = {str(c.get('id') or c.get('card_id')): c['name'] for c in character_cards or ()
                 if isinstance(c, dict) and (c.get('id') or c.get('card_id')) and c.get('name')}
        if contract := _nonempty(body.get('contract_summary')):
            lines.append(f'- 1A 全书设计纲要：{contract}')
        if protagonist := outline_protagonist_name(body):
            lines.append(f'- 主角：{protagonist}')
        if cast := outline_cast_rows(body):
            lines.append('- 大纲已定人物与首次需要的阶段：')
            for row in cast:
                details = [row['name']]
                if (name := names.get(row.get('id', ''))) and name != row['name']:
                    details.append(f'人物卡定名「{name}」，与大纲称呼指同一人')
                elif focus == 'story_cards' and row.get('name_pending'):
                    details.append('身份称呼，待定名（name_pending）')
                for field, label in (('id', 'ID'), ('role', '身份'), ('appear_stage', '首次需要'),
                                     ('story_function', '剧情作用'), ('outlook', '去向或未决问题')):
                    if value := row.get(field):
                        details.append(f'{label}：{value}')
                if ids := row.get('encounter_ids'):
                    details.append('已定交集编号：' + '、'.join(ids))
                lines.append('  · ' + '｜'.join(details))
    if focus == 'story_cards':
        if events := body.get('protagonist_events'):
            lines.append('- 主角事件表（按故事时间，交集编号供各人对照）')
            for event in events:
                parts = [event['event_id'], event['time_id'], event['stage']]
                if volume := event.get('volume_index'):
                    parts.append(f'第{volume}卷')
                parts.extend((f"所求：{event['goal']}", f"所做：{event['action']}", f"后果：{event['effect']}"))
                if links := event.get('encounter_ids'):
                    parts.append('交集：' + '、'.join(links))
                lines.append('  · ' + '｜'.join(parts))
        order = (
            ('text', '大纲原文'),
            ('opening_hook', '开篇发生的事'),
            ('world_and_cast_needs', '需落实的世界规则、核心剧情道具与人物位'),
            ('core_selling_point', '核心卖点'),
            ('no_easy_exit', '核心两难死结（防逃逸）'),
            ('story_drive_mode', '全书主驱动轴'),
            ('ending_tone', '全书结局基调（HE/BE/OE）'),
            ('combo_design_blueprint', '本书专属组合融合蓝图'),
            ('protagonist_payoff_dna', '主角的特点与读者期待'),
            ('core_mystery_and_symbol', '全书核心悬念与核心剧情道具/象征物'),
            ('protagonist_want', '主角核心诉求与切身处境'),
            ('conflict', '核心冲突'),
            ('antagonist_force', '主要对手与阻力'),
            ('world_factions_and_stakes', '大世界多方势力与资源格局'),
            ('protagonist_daily_life_base', '主角安身生活起点'),
            ('macro_events_and_schemes', '全书宏观暗流、反派阴谋与自主大事件'),
            ('power_and_world_scale', '力量体系与世界地理疆域层级'),
            ('golden_finger', '特殊能力/金手指与代价'),
            ('golden_finger_tree', '金手指/核心手段分阶段演进树'),
            ('opening_arc_promise', '开篇首段读者承诺与体验蓝图'),
            ('choice', '关键抉择'),
            ('cost', '核心代价'),
            ('key_turns', '关键局势转折'),
            ('ending_direction', '结局走向'),
        )
    elif focus == 'volume':
        order = (
            ('reader_promise', '读者承诺'),
            ('no_easy_exit', '核心两难死结（防逃逸）'),
            ('first_30_payoff_ladder', '前30章三拍兑现阶梯'),
            ('story_drive_mode', '全书主驱动轴'),
            ('ending_tone', '全书结局基调（HE/BE/OE）'),
            ('dual_climax_plan', '主线与感情线高潮排布'),
            ('combo_design_blueprint', '本书专属组合融合蓝图'),
            ('protagonist_payoff_dna', '主角的特点与读者期待'),
            ('protagonist_daily_life_base', '主角安身生活起点'),
            ('core_mystery_and_symbol', '全书核心悬念与重要物件'),
            ('protagonist_want', '主角核心诉求与切身处境'),
            ('world_factions_and_stakes', '各方立场与掌握的资源'),
            ('world_and_cast_needs', '大纲里影响选择的人与世界条件'),
            ('power_and_world_scale', '力量体系与世界地理疆域层级'),
            ('macro_events_and_schemes', '全书宏观暗流、反派阴谋与自主大事件'),
            ('golden_finger', '特殊能力及其代价'),
            ('golden_finger_tree', '金手指/核心手段分阶段演进树'),
            ('opening_arc_promise', '开篇首段体验蓝图'),
            ('conflict', '全书核心冲突'),
            ('antagonist_force', '主要对手与阻力'),
            ('opening_hook', '开篇切入钩'),
            ('key_turns', '全书阶段转折'),
            ('choice', '关键抉择'),
            ('cost', '代价与后果'),
            ('consequence', '局势后果'),
            ('ending_direction', '终局方向'),
            ('ending_echo', '结尾呼应'),
            ('text', '大纲原文'),
        )
    else:
        order = (
            ('protagonist_payoff_dna', '主角过人亮点与性格绑定爽感基因'),
            ('core_mystery_and_symbol', '全书核心悬念与核心剧情道具/象征物'),
            ('protagonist_want', '主角核心诉求与切身处境'),
            ('power_and_world_scale', '力量体系与世界疆域'),
            ('golden_finger_tree', '金手指/核心手段演进树'),
            ('conflict', '全书核心冲突'),
            ('key_turns', '关键转折'),
            ('cost', '核心代价'),
            ('ending_direction', '终局方向'),
            ('text', '大纲摘要'),
        )
    for key, label in order:
        if assigned and key == 'text':
            continue
        raw_v = body.get(key)
        if not raw_v and key == 'antagonist_force':
            raw_v = body.get('antagonist_force_direction')
        elif not raw_v and key == 'conflict':
            raw_v = body.get('core_conflict_direction')
        if key == 'core_mystery_and_symbol' and isinstance(raw_v, dict):
            val = '；'.join(f'{k}:{_nonempty(v)}' for k, v in raw_v.items() if _nonempty(v))
        else:
            val = _nonempty(raw_v)
        if val:
            cap = 3200 if key == 'text' else (1000 if key in ('core_mystery_and_symbol', 'golden_finger_tree', 'power_and_world_scale', 'opening_arc_promise', 'key_turns') else 720)
            story_fields = ('text', 'world_and_cast_needs', 'macro_events_and_schemes', 'key_turns', 'choice',
                            'ending_direction', 'golden_finger', 'golden_finger_tree', 'power_and_world_scale',
                            'opening_arc_promise', 'world_factions_and_stakes', 'core_mystery_and_symbol')
            clipped = val if focus == 'story_cards' or (focus == 'volume' and key in story_fields) else val[:cap]
            if key == 'text' and '\n' in clipped:
                lines.append(f'- {label}：\n{clipped}')
            else:
                lines.append(f'- {label}：{clipped}')
    if focus == 'story_cards':
        for segment in body.get('story_segments') or ():
            if not isinstance(segment, dict) or not (story := _nonempty(segment.get('story'))):
                continue
            header = '### 全书大纲 · ' + (_nonempty(segment.get('title')) or '阶段故事')
            if span := segment.get('volume_indices'):
                header += '（第' + '、'.join(map(str, span)) + '卷）'
            if ids := segment.get('event_ids'):
                header += ' ' + '、'.join(map(str, ids))
            lines.append(header + '\n' + story)
    if isinstance(vr := body.get('volume_roadmap'), list) and vr:
        lines.append('- 本卷在全书中的起讫：' if assigned else '- 全书分卷路线图：')
        for position, v in enumerate(vr, 1):
            if not isinstance(v, dict):
                continue
            vidx_r = v.get('volume_index') or position
            current = volume_index is not None and str(vidx_r) == str(volume_index)
            if assigned and not current:
                continue
            vtitle = _nonempty(v.get('title')) or f'第{vidx_r}卷'
            vrange = _nonempty(v.get('chapter_span') or v.get('chapter_range') or v.get('approx_words'))
            if focus == 'volume' and current:
                from nw.length_settings import declared_chapter_span
                if (span := declared_chapter_span(v)) and 0 < span[0] <= span[1]:
                    vrange += f'（预计 {span[1] - span[0] + 1} 章）'
            vstage = _nonempty(v.get('map_and_tier') or v.get('stage_map'))
            vdeadlock = _nonempty(v.get('opening_deadlock'))
            vjourney = _nonempty(v.get('protagonist_journey') or v.get('core_arc') or v.get('plot_progression'))
            if (assigned or focus == 'story_cards') and vjourney == _nonempty(v.get('story')):
                vjourney = ''
            vconf = _nonempty(v.get('core_conflict'))
            vcli = _nonempty(v.get('volume_climax'))
            bits = [x for x in (
                f"区间:{vrange}" if vrange else '',
                f"舞台:{vstage}" if vstage else '',
                f"起点死结:{vdeadlock}" if vdeadlock else '',
                f"经历:{vjourney}" if vjourney else '',
                f"核心阻力:{vconf}" if vconf else '',
                f"卷末不可逆结果:{vcli}" if vcli else '',
            ) if x]
            prefix = '本卷' if current else ''
            lines.append(f"  · {prefix}【第{vidx_r}卷·{vtitle}】" + '｜'.join(bits))
            if focus == 'story_cards' and (story := _nonempty(v.get('story'))):
                lines.append(story)
    if isinstance(lp := body.get('length_plan'), dict) and lp.get('target_words'):
        from nw.length_settings import format_length_plan
        scale = format_length_plan(lp)
        lines.append('- 已定篇幅计划：' + scale + (f"（{lp['reason']}）" if lp.get('reason') else ''))
    if focus in ('story_cards', 'volume'):
        from nw.story_threads import arc_lines
        lines.extend(arc_lines(body.get('sub_arcs'), volume=volume_index))
    return lines


def _render_world_card(card: dict[str, Any], *, compact: bool = False, complete: bool = False) -> str:
    def full_text(value: Any) -> str:
        if isinstance(value, list):
            return '、'.join(part for item in value if (part := full_text(item)))
        if isinstance(value, dict):
            return '；'.join(f'{key}：{part}' for key, item in value.items() if (part := full_text(item)))
        return _nonempty(value)

    cid = _nonempty(card.get('id') or card.get('card_id'))
    title = _nonempty(card.get('title')) or cid or '世界规则'
    head = f'- 世界规则「{title}」' + (f'（ID: {cid}）' if cid else '')
    fields = (
        (('rule', '铁律'), ('limits', '限制与代价'), ('locations', '方位与地点'),
         ('factions_and_hierarchy', '势力帮派与立场'), ('professions_and_classes', '职业分工'),
         ('physics_and_power_engine', '物理/力量引擎'), ('advancement_paths', '提升途径'),
         ('resources', '稀缺资源'), ('public_crisis', '已显现的危机'), ('world_autonomous_events', '自主运转事件'),
         ('travel_and_connections', '路程动线'), ('exploration_hooks', '可探索钩子'),
         ('opening_and_scene_world_anchors', '开场/跨地图格局坐标'),
         ('current_state', '近期格局变化'), ('permissions', '权限'), ('structural_tension', '结构张力'), ('text', '说明'))
        if compact else
        (('rule', '铁律'), ('limits', '限制'), ('cost', '代价'), ('locations', '大世界方位与地点'),
         ('factions_and_hierarchy', '多方势力/帮派/立场与阶层'), ('professions_and_classes', '职业分工与门道'),
         ('physics_and_power_engine', '物理/力量运转引擎'), ('advancement_paths', '真实提升途径与门槛'),
         ('travel_and_connections', '交通路程与动线'), ('exploration_hooks', '可探索/可遇人的地方钩子'),
          ('public_crisis', '已显现的危机'), ('world_autonomous_events', '世界自主运转事件与冲突时钟'),
          ('history', '来历与过往'), ('lore_exposition_seeds', '可逐渐揭示的设定'),
         ('opening_and_scene_world_anchors', '开场/跨大地图定坐标锚点（现场自然显露）'),
         ('scene_visuals', '现场画面与空间格局'), ('current_state', '近期格局最新变化'), ('resources', '稀缺资源'), ('permissions', '权限'),
         ('time_and_terminology', '时间与术语'), ('structural_tension', '结构张力'), ('text', '说明'))
    )
    cap = 220 if compact else 420
    parts: list[str] = []
    seen_norms: set[str] = set()
    has_structured = False
    for k, lbl in fields:
        if k == 'text' and has_structured and not complete:
            continue
        raw_v = card.get(k)
        if raw_v in (None, '', [], {}):
            continue
        val = full_text(raw_v) if complete else clip_clean_sentence(_format_value(raw_v, cap + 80), cap)
        if not val:
            continue
        norm_v = re.sub(r'[\s；;。\n]+', '', val)
        if not complete:
            norm_v = norm_v[:120]
        if norm_v and norm_v in seen_norms:
            continue
        if norm_v:
            seen_norms.add(norm_v)
        if k != 'text':
            has_structured = True
        parts.append(f'{lbl}：{val}')
    return head + ('｜' + '；'.join(parts) if parts else '')


_CLOCK_WORLD_IDS = frozenset({'world_villain_schemes', 'world_independent_subplots'})


def _split_world_and_clock_cards(
    world_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Separate normal world-rule cards from 2C villain-scheme & NPC autonomous-event clock cards."""
    normal: list[dict[str, Any]] = []
    clocks: list[dict[str, Any]] = []
    for w in (world_cards or ()):
        if not isinstance(w, dict):
            continue
        cid = _nonempty(w.get('id') or w.get('card_id'))
        ttl = _nonempty(w.get('title'))
        if cid in _CLOCK_WORLD_IDS or any(tok in ttl for tok in ('反派阴谋', '幕后自主事件', 'NPC自主事件', '势力暗线', '独立支线暗流')):
            clocks.append(w)
        else:
            normal.append(w)
    return normal, clocks


def _volume_clock_details(card: dict[str, Any]) -> list[str]:
    """Keep the IDs used in character encounters and print each canonical 2C fact once."""
    labels = (
        ('actors', '人物'), ('faction_stance', '立场'), ('mastermind_id', '主谋编号'), ('mastermind_name', '主谋'),
        ('motive_and_obsession', '动机'), ('target_and_stakes', '所求'), ('stages', '计划'),
        ('exposure_weakness', '破绽'), ('trigger_window', '时机'), ('offscreen_actions', '场外行动'),
        ('progression', '后续'), ('world_impact', '局势变化'), ('convergence_impact', '与主线交汇'),
    )
    lines = []
    for key in ('npc_autonomous_events', 'villain_schemes'):
        for event in card.get(key) or ():
            if not isinstance(event, dict) or not event.get('id'):
                continue
            parts = [str(event['id']), _nonempty(event.get('title'))]
            seen = set()
            for field, label in labels:
                value = event.get(field)
                if not value:
                    continue
                text = '、'.join(map(str, value)) if isinstance(value, list) else _nonempty(value)
                if text not in seen:
                    parts.append(f'{label}：{text}')
                    seen.add(text)
            lines.append('  · ' + '｜'.join(parts))
    return lines


def _render_villain_and_npc_clock_section(clock_cards: list[dict[str, Any]], *, volume_context: bool = False) -> str:
    """Render 2C villain schemes and NPC autonomous events as an explicit offscreen-clock section."""
    if not clock_cards:
        return ''
    lines = ['## 幕后人物在做什么，何时影响本卷' if volume_context else
             '## 幕后人物的打算（确有进展时再记入 offscreen_clock_tick，有人获知时交代消息来路）']
    for card in clock_cards:
        cid = _nonempty(card.get('id') or card.get('card_id'))
        title = _nonempty(card.get('title')) or cid or '幕后事件钟'
        tag = '【反派阴谋链】' if ('villain' in cid or '阴谋' in title) else '【NPC/势力自主事件钟】'
        if volume_context and (details := _volume_clock_details(card)):
            lines.extend([f'- {tag}{title}', *details])
            continue
        body_bits = []
        seen_norms: set[str] = set()
        for k, lbl in (('rule', '暗线内容'), ('limits', '破绽与触发窗口'), ('cost', '利益筹码'), ('world_autonomous_events', '自主推进'), ('text', '详述')):
            if k == 'text' and body_bits:
                continue
            if v := clip_clean_sentence(_format_value(card.get(k), 720), 680):
                norm_v = re.sub(r'[\s；;。\n]+', '', v)[:120]
                if norm_v and norm_v in seen_norms:
                    continue
                if norm_v:
                    seen_norms.add(norm_v)
                body_bits.append(f'{lbl}：{v}')
        lines.append(f'- {tag}{title}｜' + ('；'.join(body_bits) if body_bits else ''))
    return '\n'.join(lines)


def _render_character_card(card: dict[str, Any], *, mode: str = 'full') -> str:
    cid = _nonempty(card.get('id') or card.get('card_id'))
    name = _nonempty(card.get('name')) or cid or '人物'
    role = _nonempty(card.get('role'))
    lc = _nonempty(card.get('lifecycle_status'))
    fa_ch = card.get('first_appear_chapter')
    meta_bits = [x for x in (
        f'ID: {cid}' if cid else '',
        role,
        f'状态:{lc}' if lc and lc != 'active' else '',
        f'首登场:第{fa_ch}章' if fa_ch not in (None, '', 0) else (_nonempty(card.get('appear_stage')) or _nonempty(card.get('first_appear_stage'))),
    ) if x]
    head = f'- 人物「{name}」' + (f'（{" · ".join(meta_bits)}）' if meta_bits else '')
    if mode == 'roster':
        fields = (
            ('character_tier', '人物分量'),
            ('identity_and_appearance', '主角视角辨识外貌'),
            ('initial_distance_to_protagonist', '相识之初或故事开场时的交情'),
            ('interaction_etiquette_and_tactics', '称呼礼数与双向问策风格'),
            ('appellations', '称呼体系'),
            ('life_background', '出身门第'),
            ('daily_life_and_routine', '个人日常生活'),
            ('personal_key_events', '自有关键事件'),
            ('obsession_or_distortion', '深层执念/扭曲'),
            ('character_depth', '执念/扭曲与真手段'),
            ('want', '核心利益目的'), ('fear_and_bottom_line', '软肋与底线'), ('personal_secret', '自我秘密/隐衷'), ('situation', '处境'),
            ('values_and_worldview_scale', '三观与价值标尺'),
            ('high_value_pursuit', '当下最渴望的高价值追求'),
            ('disdained_and_despised', '不屑的普通价值与讨厌之物'),
            ('world_cognition', '世界认知'), ('advancement_cognition', '提升途径认知'),
            ('resource_cognition', '资源认知'), ('goal_cognition', '目的认知'),
            ('identity_expertise', '身份专业认知'),
            ('last_known_location', '当前所在位置'),
            ('attitudes_by_tier', '礼貌与位阶分寸'),
            ('speech_and_habits', '语言艺术与习惯'), ('memory_anchor', '辨识反差'), ('ooc_redline', '人物一致性底线'),
            ('current_state', '当前状态'), ('current_mood', '当前心情'),
            ('arc_direction', '弧光方向'), ('knowledge_scope', '知情边界'), ('text', '概述'),
        )
        max_len = 220
    else:
        fields = (
            ('character_tier', '人物分量'),
            ('identity_and_appearance', '主角视角辨识外貌气度'), ('public_persona', '公开人设'),
            ('initial_distance_to_protagonist', '故事开场时的交情与看法'),
            ('interaction_etiquette_and_tactics', '本流派称呼礼数与双向问策/利己建议风格'),
            ('life_background', '原生出身与门第'),
            ('world_binding', '世界规则绑定'),
            ('story_function', '故事职能'),
            ('daily_life_and_routine', '角色个人日常生活与修炼习惯'),
            ('personal_key_events', '自身背负的关键剧情事件'),
            ('obsession_or_distortion', '深层执念、坚守或思想扭曲'),
            ('character_depth', '独特人性、私欲执念、思想扭曲与真手段'),
            ('appellations', '称呼体系与场合礼数'),
            ('want', '当下核心利益目的'), ('fear_and_bottom_line', '软肋与底线'), ('personal_secret', '自我秘密/隐衷'), ('personality', '鲜明性格'),
            ('values_and_worldview_scale', '三观底色与价值标尺（普通价值 vs 高价值）'),
            ('moral_stance', '处事原则与道德边界'),
            ('high_value_pursuit', '按身份/地位/年龄/性别/性格当下最渴望的高价值追求'),
            ('disdained_and_despised', '不屑的普通价值与讨厌之物'),
            ('world_cognition', '世界认知'), ('advancement_cognition', '提升途径认知'),
            ('resource_cognition', '资源认知'), ('goal_cognition', '目的认知'),
            ('identity_expertise', '身份专业认知（本身份该懂/该认识的人事物）'),
            ('emotional_traits', '情绪特点'), ('decision_and_bias', '决策偏差'),
            ('attitudes_by_tier', '对上/对平/对下礼貌分寸'),
            ('situation', '当前处境'), ('last_known_location', '当前所在位置'),
            ('physical_state', '身体与持有状态'),
            ('current_state', '当前状态'), ('current_mood', '最新心情/情绪余波'),
            ('knowledge_scope', '知情范围'), ('ability_limits', '实力进度、底牌与限制'),
            ('golden_finger', '特殊能力/金手指'), ('speech_and_habits', '语言艺术与处事习惯'),
            ('memory_anchor', '核心辨识与反差'), ('ooc_redline', '人物一致性底线'),
            ('arc_type', '弧光类型'), ('arc_start', '弧光起点'), ('arc_direction', '弧光走向'), ('text', '设定说明'),
        )
        max_len = 320
    parts: list[str] = []
    seen_char_norms: set[str] = set()
    has_structured_char = False
    sit_val = _nonempty(card.get('situation'))
    for k, lbl in fields:
        if k == 'text' and has_structured_char:
            continue
        raw_v = card.get(k)
        if raw_v in (None, '', [], {}):
            continue
        # Guard against legacy cards where `situation` was accidentally mirrored into `life_background`
        if k == 'life_background' and sit_val and _nonempty(raw_v) == sit_val:
            continue
        if k == 'character_depth' and (card.get('obsession_or_distortion') or card.get('values_and_worldview_scale')):
            raw_cd = _nonempty(raw_v)
            if raw_cd.startswith('深层执念：') or raw_cd.startswith('价值标尺：'):
                continue
        val = clip_clean_sentence(_format_value(raw_v, max_len + 80), max_len)
        if not val:
            continue
        norm_v = re.sub(r'[\s；;。\n]+', '', val)[:120]
        if norm_v and norm_v in seen_char_norms:
            continue
        if norm_v:
            seen_char_norms.add(norm_v)
        if k != 'text':
            has_structured_char = True
        parts.append(f'{lbl}：{val}')
    rels = card.get('asymmetric_relations') if isinstance(card.get('asymmetric_relations'), list) else []
    if rels:
        rel_strs = []
        for r in rels[:6 if mode == 'full' else 3]:
            if not isinstance(r, dict):
                continue
            tgt = _nonempty(r.get('target_name') or r.get('target_id'))
            camp = _nonempty(r.get('counterparty_camp'))
            tier = _nonempty(r.get('perceived_tier'))
            init_st = _nonempty(r.get('initial_status'))
            conn_ev = _nonempty(r.get('connection_event'))
            surf = _nonempty(r.get('surface_attitude') or r.get('attitude'))
            true_att = _nonempty(r.get('true_attitude'))
            hist = _nonempty(r.get('shared_history'))
            kn = _nonempty(r.get('knows_about_target'))
            evo = _nonempty(r.get('evolution_path'))
            evo_st = _nonempty(r.get('attitude_evolution_stages'))
            if tgt:
                bits = [x for x in (
                    f"阵营:{camp}" if camp else '',
                    f"初期:{init_st}" if init_st else '',
                    f"态度阶段转变:{evo_st[:90]}" if evo_st else '',
                    f"建联事件:{conn_ev[:80]}" if conn_ev else '',
                    f"眼中位阶:{tier}" if tier else '',
                    f"表:{surf}" if surf else '',
                    f"里:{true_att}" if true_att else '',
                    f"实证往事:{hist[:80]}" if hist else '',
                    f"知情:{kn[:80]}" if kn else '',
                    f"走向:{evo[:80]}" if evo else '',
                ) if x]
                rel_strs.append(f"对{tgt}[{'｜'.join(bits) or '关系未注'}]")
        if rel_strs:
            parts.append('人物关系：' + '、'.join(rel_strs))
    return head + ('\n  ' + '；'.join(parts) if parts else '')


def _render_craft_packet(pkt: Any) -> str:
    if isinstance(pkt, str) and pkt.strip():
        return pkt.strip()
    if isinstance(pkt, dict) and _nonempty(pkt.get('prompt_block')):
        return _nonempty(pkt['prompt_block'])
    return ''


_RIGID_QUOTA_RE = re.compile(
    r'(?:不能|不得|至少|最多|不超过|间隔|连续|每章|完成|释放|满足)[^。；\n]{0,8}?\d+\s*(?:[-–~～]\s*\d+\s*)?(?:章|件|条|场|项|处|次|个|句|行|字)'
    r'|\d+\s*[-–~～]\s*\d+\s*(?:章|件|条|场|项|处|句|行)'
    r'|\d+\s*%\s*\+?'
)
_CHECKLIST_HEAD_RE = re.compile(r'^(?:写作)?(?:标准|规则|要求|检查|检验|设计方式|承诺类型|检查方法)[:：]?\s*$')
_ENUM_ITEM_RE = re.compile(r'(?:^|\s)\d+\.\s+')


def _clean_material_excerpt(ex: str, limit: int = 480) -> str:
    """Keep conceptual insight from a read-only excerpt; drop rigid numeric checklist fragments, broken markdown, and raw numbered textbook dumps; never cut mid-word."""
    s = str(ex or '').replace('\r', '').replace('**', '').replace('__', '')
    # Drop trailing truncated ellipsis stubs like "6. …。" or "……"
    s = re.sub(r'(?:^|\s)\d+\.\s*[…\.。；\s]*$', '', s).strip()
    # If an excerpt is a dense raw numbered textbook outline (>=4 numbered items like "1. ... 2. ... 3. ... 4. ..."),
    # keep only the first 2 self-contained items so it doesn't dump an unedited checklist ending mid-list.
    if len(_ENUM_ITEM_RE.findall(s)) >= 4:
        chunks = [c.strip() for c in re.split(r'(?=(?:^|\s)\d+\.\s+)', s) if c.strip()]
        kept_chunks: list[str] = []
        for ch in chunks:
            ch_clean = re.sub(r'^\d+\.\s*', '', ch).strip()
            if not ch_clean or ch_clean.endswith(('…', '...')) or _RIGID_QUOTA_RE.search(ch_clean):
                continue
            kept_chunks.append(ch_clean)
            if len(kept_chunks) >= 2:
                break
        s = '；'.join(kept_chunks)
    # split bullets / lines first, then sentences
    raw_parts = re.split(r'\n+|\s+-\s+|(?<=[。；！？])', s)
    kept: list[str] = []
    for part in raw_parts:
        p = part.strip().lstrip('-·•*').strip()
        if not p:
            continue
        if _CHECKLIST_HEAD_RE.match(p):
            continue
        # strip broken markdown / dangling textbook subheadings like "承诺类型：" / "写作规则：" / "设计方式："
        p = re.sub(r'(?:写作)?(?:标准|规则|要求|检查方法|设计方式|承诺类型)[:：]\s*$', '', p).strip()
        p = re.sub(r'^(?:写作)?(?:标准|规则|要求|检查方法|设计方式|承诺类型)[:：]\s*', '', p).strip()
        p = re.sub(r'(?<=[。；\s])(?:写作)?(?:标准|规则|要求|检查方法|设计方式|承诺类型)[:：]\s*', '', p).strip()
        if not p or _RIGID_QUOTA_RE.search(p):
            continue
        if len(p.rstrip('。；！？')) <= 6 and not re.search(r'[，,]', p):  # truncated stub like "中" / "轻章到重章"
            continue
        kept.append(p if p[-1] in '。；！？：' else p + '；')
    out = ''.join(kept).strip()
    if len(out) > limit:
        cut = out[:limit]
        idx = max(cut.rfind('。'), cut.rfind('；'), cut.rfind('！'), cut.rfind('？'))
        out = cut[: idx + 1] if idx >= limit // 3 else ''
    out = out.rstrip('；，、： ')
    if out and out[-1] not in '。！？':
        out += '。'
    return out if len(out) >= 8 else ''


# Lossless Xingyue key-turnpoint compiler for read-only self-developed static materials:
# Preserves 100% of every pinned material's core craft meaning while converting textbook definitions /
# rigid numeric rules into actionable Xingyue turn-point judgments (zero deletions, zero redundancy).
_XINGYUE_TURNPOINT_MATERIAL_MAP: dict[str, str] = {
    '112.4_开篇承诺': '开篇首场就用具体事件兑现本书类型体验与情感预期，让读者立刻看懂“这是什么故事、后面能爽/能揪心什么”，不靠背景介绍空许愿。',
    '101.3_生命力': '检验故事“活不活”只看三点：角色各有呼吸与私事、主角不在场时世界仍在运转、每步转折的因果让读者感到“本该如此”。',
    '124.2_按篇幅划分的小说种类': '按本书总字数与本卷章数校准大事件密度：长篇由多个各有起承转合的递进单元拼成，避免三两章小事硬抻成十几章，也不提前透支全书上限。',
    '112.3_开篇场景选择': '从“原有平衡刚被打破”或“即将打破前一刻”切入，开场就带出真实阻力或反常变数，让读者随主角的行动自然进入世界。',
    '122.1_推进动力分类': '推进转折只在三种动力间交替咬合：角色迫切想得/想保的欲望、外部突发逼近的事件、或一条改写判断的新信息，避免无动力平推。',
    '31.2_地理结构': '地点远近、路程与通行限制只在真实影响逃生、赶赴或情报传递时起作用；新地界随角色探索与亲眼感知逐层展开，不一次倒百科。',
    '22.2_势力间张力': '已设势力之间标清那条“尚未爆发但随时会炸”的利益或旧怨张力线，以及会波及哪些角色，作为后续随时可引爆的升级燃料。',
    '125.19_资源冲突设计': '资源确实稀缺时，看谁与谁需要同一件东西、为何难以兼得。',
    '3.1_角色欲望_马斯洛层级': '按各人出身、年纪、位置与眼下最缺之物，分化从活命、安稳、体面到野心的不同欲望层级，让人物面对同一局势时自然做出不同选择。',
    '3.7_角色喜好': '记清每人当下真正在意什么、最看不上什么，让这份偏好与厌恶直接决定他进场先盯什么、遇事怎么站队，拉开人物反差。',
    '2.7_角色价值': '当两件在乎的事难以兼得时，凭此人既有经历定清他的价值排序（看重结果、规矩还是人情），让两难抉择顺着本性长出来。',
    '121.2_配角功能分类': '按配角在主线里实际扛的事定其作用（引路、搭档、对手、镜像、催化等，一人可兼多面），绝不为凑人数塞无作用角色。',
    '121.2_配角的核心功能': '每个进场配角至少承担一项真实作用：推动主线、揭示主角、制造冲突、提供关键信息、创造情感锚点或承载主题；什么都不承担的人只作环境背景，不给台词与戏份。',
    '121.1_配角定义': '配角服务于主角弧光：章节的戏份重心与情绪重心始终落在主角的抉择、破局与成长上；配角只在推高主角处境、制造阻力或带来信息差时占据篇幅，偶尔给出的短片段副视角也服务于主线。',
    '121.1_配角功能分类': '按配角此刻实际承担的作用分配笔墨：推动型、阻碍型、信息型配角在转折处给足言行；情感型亲友只承担牵挂时一两笔点实即收；工具型完成作用即退场；氛围型只作环境背景、不单独开口。',
    '121.10_配角行动与主线关系': '配角每次出场都要让读者感到“这个出现有意义”——要么推动或阻碍主线，要么透露真实信息、留下钩子，要么挂靠核心人物或势力承担其意志；与主线和核心人物都无关的人不拉进对话，两人能讲透的戏只写两人。',
    '121.13_配角的不可替代性': '判断一个配角是否值得进场：把他从这场戏里拿掉，局面、信息或关系是否会因此不同；拿掉无影响的人，只作背景或直接省去。',
    '121.15_配角的工具化风险与规避': '挂靠核心人物或势力的配角（关键人物的随行手下、对手的跟班耳目、握有内情的当事人）要带着自己的立场、顾虑与判断入场：在转折或余波处按身份交流、请示、提出异议或激化冲突，衬托上位者拍板，不只当“倒抽冷气”的背景板；主角不在场时也可留下他们行动的痕迹。',
    '121.4_配角的登场时机': '配角按他在故事里的作用决定何时登场：开篇先立情感锚点、主要对手与信息源，支线推动者、次级对手与世界展示者随局面扩展陆续登场，后期反转与终局人物等到其作用成立时再进场，不为热闹提前拉人。',
    '121.8_配角对主角成长的贡献': '重要配角的戏份落在他给主角带来的实际变化上：一条信息、一份资源、一个必须做的选择、一笔代价，或一面照见另一种可能的镜子；写出主角因此真的改变了什么。',
    '121.15_配角工具化检查': '凡配角做出影响主角局面的行动，先核对“从他自己的处境和利益出发是否说得通”，确保他有独立意图而非专为主角送经验的工具人。',
    '151_背景身份运用': '出身、阶层、行当与人脉不是静态简历，只在真正提供筹码、卡住权限、或引发身份伪装与阶层摩擦的转折点上落进剧情。',
    '41.6_多线并行结构': '有独立行动线时，找出两人的打算何处相遇，一方怎样影响另一方。',
    '43.10_冲突类型轮换': '同一种阻力可以持续多章。若对手与主角只是在重复招数，检查前一次交手有没有让人学到什么。',
    '123.16_连载节奏设计': '长线故事可以从一次实在的阶段结果，接到人物有理由继续争取的事情。',
    '板块155 情节缓冲与节奏过渡': '若人物需要时间消化刚经历的事，可让读者看到这件事对他有多重。',
    '122.8_推进单位：章节推进量': '依事情的分量决定本章写到哪里。一次重要决定值得展开，重复的准备过程可以略去。',
    '板块62 节奏控制#呼吸曲线': '依读者此时在意的事决定详略，一场重要的戏可以自然跨章。',
    '板块62 节奏控制#章节节奏轮换': '若读来重复，比较前后两章的人物打算和读者期待，删去重演同一效果的部分。',
    '122.3_推进速度控制': '寻常赶路、重复筹备与无变数流程一句带过，把章节篇幅集中留给真正改变局势、认知或关系的关键转折。',
    '板块62 节奏控制#情绪承接': '上章的事还在影响人物时，看他眼下最放不下什么。',
    '44.3_爽点-代价同步': '先让人物享受挣来的成果。确有先前的付出仍在影响选择时再承接。',
    '116.5_永远不会揭示的信息': '有意识保留少量远大于当前剧情的未知留白（更早旧史、力量终极源头或边界之外），让读者感到世界比眼前更大，不为解释而强行说破。',
    '120.12_多视角盲点设计': '不同人物的盲点须与自身性格、站位或知情范围保持一致；靠各方掌握的局部实情互相对撞，让读者自己拼出完整悬念。',
    '122.25_推进与伏笔的关系': '伏笔在埋设时先于当下场景起实际作用，休眠期仍在暗处累积局势变化，揭示转折时把隐性累积变成显性冲击，让读者回看恍然大悟。',
    '123.4_黄金三章爆款规则': '开篇前三章紧扣「立清主角处境与核心矛盾 → 深化冲突并验证核心优势/卖点 → 兑现首轮可见回报并抛更大悬念」的递增链条，不倒退、不散焦。',
    '122.24_长线推进与短线推进的关系': '若眼前一事影响了长远打算，看人物为什么改变了原来的办法。',
    '154_主线支线与任务目标': '支线和主线相遇时，谁的决定改变了别人的处境？',
    '122.23_推进恢复期设计': '高潮过后，可以让读者多看一眼人物终于过上的生活。',
    '板块48 章节结构#开篇规则': '选定从哪件事开始以及理解这件事需要的已知条件，注明尚待揭开的信息。',
    '42.7_配角发起转折': '主线抉择与破局由主角扛起，同时允许配角基于自身独立利益与立场触发意外变数或外部冲击，避免世界只围着主角单向打转。',
    '112.5_终章设计': '看开头最在乎的事，最后有了怎样的答案。',
    '112.9_结尾的不可逆性': '检验阶段收口或结局是否成立：人物处境、关系与世界格局须发生不可逆转的变化，不能兜一圈回到起点一切照旧。',
    '130_核心悬念与核心谜题': '全书总悬念在开篇埋下可感切口，中段随每一次破局揭示一层真相并牵出更深疑问，最终直接决定主角命运与结局。',
    '121.11_配角之间的互动关系': '重要配角之间保留不经过主角的独立交情、旧怨或利益往来，让群像对话与后台暗流自己活起来。',
    '39.8_职业与价值积累关系': '人物的行当、营生与长期积累不是静态标签，在关键转折点上直接转化为他的眼力、筹码或破局门道。',
    '板块73 决策规则#决策责任冲突': '当人物肩上的两重责任无法兼顾时，他的取舍顺序就是展现人物本性与价值排序的最佳转折点。',
    '5.3_情感关系': '谁在什么事上维护或舍弃了谁的利益，这如何改变双方的关系与后续合作？',
    '122.26_推进与场景转换的关系': '切入下一个场景时承接上一场留下的后果、情绪或未解问题，避免每次换场都像推进归零重新开始。',
    '123.7_爆款的情绪波形': '情绪节奏随剧情真冲突自然形成“蓄压 → 小峰值 → 短缓气 → 更大高潮”的起伏波浪，并在爽、惊、暖、虐等体验间自然交替。',
    '板块62 节奏控制#场景内快慢交替': '单场内部随局势变化自然变速：入场定稳、试探加压、关键转折与出手干脆利落，不全程匀速平铺。',
    '122.9_推进单位：场景推进量': '一场戏的分量也可以在人物关系或感受中体现。',
    '118.2_代价不消失原则': '角色付出的损伤、消耗或人情债不会凭空清零，只会持续影响后续处境，或在关键节点被置换成新的压力与牵制。',
    '113.4_叙事时间与故事时间的关系': '真正改变命运、认知或关系的关键瞬间放慢写实；重复流程与无变数时间跨度大胆压缩略过。',
    '111.8_象征的揭示节奏': '贯穿全书的核心信物或意象先在开篇起眼前实效，中段随境遇变化显出新分量，高潮处完成呼应与反转。',
    '120.23_视角切换与伏笔关系': '同一条线索在不同知情者眼里呈现不同侧面，靠多方局部实情拼接出超出单一视角的悬念张力。',
    '116.8_遗漏信息与伏笔的关系': '刻意留白的未解释细节与明面伏笔须在前文留有真实痕迹，揭示时让读者回看确认“早有端倪”。',
    '115.2_地理空间与剧情关系': '空间距离、出入口与地形遮挡只在真实限制行动、触发遭遇或改变攻防局势时落进剧情。',
    '122.13_推进器设计二：场景尾部作为微型推进器': '这场戏的意思已经清楚时就可以停下。',
    '板块46 场景结构#场景情绪标记': '一场结束时让读者记住这幕戏留下的鲜明余味（紧迫、痛快、暖意、寒意或悬而未决），便于下一场自然承接。',
    '110.1_场景氛围元素': '注明影响事件的环境条件和氛围变化，感官描写由正文作者完成。',
    '115.1_场景空间结构': '注明影响判断、到场和行动可行性的空间关系及限制。',
    '121.12_配角与配角的对话功能': '记录交谈缘由、交换的消息和谈成的条件，以及消息如何传到当事人那里。',
    '7.2_情感在对话中的呈现': '交代谈话中哪项事实改变了当事人的态度，怎样影响答复与后续决定。',
    '7.3_情感在冲突中的使用': '情绪不脱离具体处境空发感慨，在冲突、取舍或触及旧事痛点时顺着局势自然涌现并反推选择。',
    '146_人格外化表现': '人物性格通过平日习惯、言行分寸与高压下的本能反应自然外化，表里反差只在真实压力逼出时显露。',
    '148_观察·细节·做法': '某个细节改变人物判断时，看他凭什么注意到。',
    '板块91 场景结构检查#场景篇幅': '审稿时看篇幅是否真正倾注在核心转折与高潮冲突上，若铺垫过长或高潮过短导致虎头蛇尾，再做局部调配。',
    '105.2_伏笔回收有距离': '核对伏笔埋设与回收之间是否留出足够发酵空间，既不刚埋就立刻拆穿，也不拖到读者彻底遗忘且无前文呼应。',
    '105.1_伏笔回收不改变意义': '核对伏笔揭示时的解释是否与前文埋设的原始证据严丝合缝，避免后期强行改写原意。',
    '105.3_伏笔网络同时绽放': '重要节点核查相关联的多条前文线索能否汇合彼此印证，形成水到渠成的爆发感。',
    '101.7_悬念维持': '若有未解之事，确认读者知道人物为什么在意它。',
    '103.3_规则变化必须有铺垫': '若本章出现世界规则、能力上限或局势铁律的突破与反转，核对前文是否已有可追溯的伏笔或迹象。',
    '板块100 节奏与呼吸检查#情绪承接': '对照上一章尾段与本章开段，核对情绪余波与现实处境是否顺畅承接或自然转化，避免凭空断档。',
}


def _render_reference_block(payload: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if gs := payload.get('genre_scope'):
        if isinstance(gs, dict):
            lines.append('- 本步题材防串味提醒：' + _format_value(gs, 260))
        elif _nonempty(gs):
            lines.append(f'- 本步题材防串味提醒：{_nonempty(gs)[:260]}')
    from nw.operational_cards import _soften_xingyue_voice
    if raw_ur := payload.get('step_usage_rules'):
        ur = (
            '；'.join(str(x).strip() for x in raw_ur if str(x or '').strip())
            if isinstance(raw_ur, (list, tuple))
            else _nonempty(raw_ur)
        )
        if ur:
            lines.append(f'- 本步资料取用参考：{_soften_xingyue_voice(clip_clean_sentence(ur, 320))}')
    for key, label in (
        ('step_materials', '【本步创作参考】'),
        ('corpus_method_references', '【同组合拆书结构法 · 生产方法库】拆解参考方法'),
        ('deconstruct_method_references', '【同组合实战技法与情绪模块 · 多维拆书库】多维实战技法与副本/节奏参考'),
    ):
        items = payload.get(key)
        if not isinstance(items, list) or not items:
            continue
        lines.append(f'- {label}（按当下转折需要取用，以上游已定稿事实为准）：')
        seen_tags: set[str] = set()
        for item in items[:14]:
            if isinstance(item, dict):
                k = _nonempty(item.get('key') or item.get('title'))
                sf = _nonempty(item.get('source_file'))
                uf = _nonempty(item.get('use_for'))
                ex = _nonempty(item.get('excerpt') or item.get('operation') or item.get('summary'))
                tag = _soften_xingyue_voice(f'{sf}｜{k}' if (sf and k and sf not in k) else (k or sf))
                if tag and tag in seen_tags:
                    continue
                if tag:
                    seen_tags.add(tag)
                head = f'【{tag}】' if tag else ''
                # An explicit application belongs to this substep. The same source can
                # answer a different question when used again by a later writer.
                if uf:
                    lines.append(f'  · {head}{_soften_xingyue_voice(uf)}')
                    if item.get('excerpt_basis') == 'story_card_definition' and ex and ex != uf:
                        lines.append('    资料原文节选　' + ex)
                    continue
                xy_tp = _XINGYUE_TURNPOINT_MATERIAL_MAP.get(k)
                if not xy_tp and k:
                    # Match when prefix matches (e.g. "102.2_演变必须有过程" vs "102.2_演变需要有过程")
                    k_norm = k.replace('需要', '必须')
                    xy_tp = _XINGYUE_TURNPOINT_MATERIAL_MAP.get(k_norm)
                if xy_tp:
                    lines.append(f'  · {head}{xy_tp}')
                    continue
                if ex and (excerpt := _clean_material_excerpt(_soften_xingyue_voice(ex))):
                    lines.append(f'  · {head}{excerpt}')
            elif _nonempty(item):
                lines.append(f'  · {_soften_xingyue_voice(_nonempty(item))[:320]}')
    return lines


def compile_direction_briefing(package: dict[str, Any]) -> str:
    """Compile Step 0 (`book_directions`) input into a clean natural-language briefing."""
    from nw.platform_channels import format_platform_step_guidance, resolve_platform_channel_from_payload
    from nw.substep_pipeline import _outline_author_input

    sections = [_outline_author_input(package)]
    platform = _nonempty(package.get('platform_step_guidance')) or format_platform_step_guidance(
        resolve_platform_channel_from_payload(package), 'direction',
    )
    if platform:
        sections.append(platform)
    if summary := _nonempty(package.get('craft_specs_summary')):
        sections.append('## 二、本书创作基座参考\n' + summary)
    if methods := (package.get('production_methods') or {}).get('method_summaries'):
        sections.append('作者选择的参考方法\n' + _nonempty(methods))

    if isinstance(contract := package.get('contract'), dict) and contract:
        s3 = ['## 三、方向短案字段与字数要求']
        for field, spec in contract.items():
            if isinstance(spec, dict):
                s3.append(f"- `{field}`（{spec.get('name', field)}）：不超过 {spec.get('max_chars', 300)} 字")
        sections.append('\n'.join(s3))

    if isinstance(rej := package.get('previous_rejection'), dict) and rej:
        s4 = ['## 四、上一轮退回理由（本次针对调整）']
        if reason := _nonempty(rej.get('reason')):
            s4.append(f'- 退回原因：{reason[:800]}')
        for c in (rej.get('candidates') or ())[:3]:
            if isinstance(c, dict):
                s4.append(f"- 旧案参考：《{_nonempty(c.get('title'))}》{_nonempty(c.get('premise') or c.get('text'))[:180]}")
        sections.append('\n'.join(s4))

    return '\n\n'.join(sections)


def compile_plan_briefing(step_id: str, payload: dict[str, Any]) -> str:
    """Compile Steps 1-4 (`book_outline`, `story_cards`, `volume_outline`, `chapter_card`) into a clear Markdown briefing."""
    from nw.substep_pipeline import chapter_event_text, compile_sub1b_briefing
    if step_id == 'book_outline':
        return compile_sub1b_briefing(payload)
    sections: list[str] = []
    proj_ref = payload.get('project_card_reference') if isinstance(payload.get('project_card_reference'), dict) else None
    pb_guidance = _nonempty(payload.get('combo_playbook_guidance'))
    gkb_guidance = _nonempty(payload.get('genre_kb_guidance'))
    from nw.platform_channels import format_platform_step_guidance, resolve_platform_channel_from_payload
    plat_guidance = _nonempty(payload.get('platform_step_guidance')) or format_platform_step_guidance(
        resolve_platform_channel_from_payload(payload), step_id,
    )

    if step_id == 'story_cards':
        from nw.substep_pipeline import _cast_atlas_lines, _cast_author_basis, _cast_for_relations
        s1 = ['## 一、建卡依据（大纲与人物名单）']
        if method := payload.get('character_design_method'):
            s1.append(method)
        s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards'))
        sections.append('\n'.join(s1))
        if basis := _cast_author_basis(payload):
            sections.append('## 二、作者构想与已确认的立项依据\n' + '\n'.join(basis))
        if pb_guidance:
            sections.append(pb_guidance)
        if gkb_guidance:
            sections.append(gkb_guidance)

        s3 = ['## 三、世界规则、人物群像与关系张力基座']
        for k in ('craft_world_spec', 'craft_cast_spec', 'craft_relations_spec'):
            if blk := _render_craft_packet(payload.get(k)):
                s3.append(blk)
        if len(s3) > 1:
            sections.append('\n\n'.join(s3))

        if atlas := _cast_atlas_lines(payload):
            sections.append('## 三（续）、分题材人物图鉴与位阶态度关系链设计参考（按需借用，避免脸谱化）\n' + '\n'.join(atlas))

        existing = payload.get('existing_cards') if isinstance(payload.get('existing_cards'), list) else []
        non_plot = [c for c in existing if isinstance(c, dict) and c.get('kind') in ('world', 'character')]
        if non_plot:
            s4 = ['## 四、已有设定卡（避免重复或冲突）']
            for c in non_plot:
                b = c.get('body') if isinstance(c.get('body'), dict) else {}
                b_with_id = {'id': c.get('card_id'), **b}
                s4.append(_render_world_card(b_with_id, complete=True) if c['kind'] == 'world' else _cast_for_relations(b_with_id))
            sections.append('\n'.join(s4))

        ref_lines = _render_reference_block(payload)
        if ref_lines:
            sections.append('## 五、本步按需参考资料\n' + '\n'.join(ref_lines))
        return '\n\n'.join(sections)

    if step_id == 'volume_outline':
        vidx = payload.get('volume_index', 1)
        from nw.cast_planning import cast_reference
        from nw.protagonist_schedule import main_lines
        s1 = [f'## 一、第 {vidx} 卷规划任务与全书主线承诺']
        if main := main_lines(payload.get('protagonist_events') or []):
            s1.append(main)
        if opening := payload.get('start_chapter'):
            s1.append(f'从全书第{opening}章开始安排。')
        if ref := cast_reference(payload.get('character_cards') or [], arcs=False):
            s1.append(ref)
        if payload.get('cast_handoff'):
            s1.append(payload['cast_handoff'])
        if previous := payload.get('previous_volume_summary'):
            s1.append('上卷交接（以定稿为准）\n' + _nonempty(previous))
        s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='volume', volume_index=vidx,
                                              character_cards=payload.get('character_cards')))
        sections.append('\n'.join(s1))
        if pb_guidance:
            sections.append(pb_guidance)
        if gkb_guidance:
            sections.append(gkb_guidance)

        s2 = ['## 二、已定稿世界规则与人物动力棋盘']
        normal_worlds, clock_worlds = _split_world_and_clock_cards(payload.get('world_cards'))
        for w in normal_worlds[:10]:
            s2.append(_render_world_card(w, compact=True))
        if len(s2) > 1:
            sections.append('\n'.join(s2))
        if clk_sec := _render_villain_and_npc_clock_section(clock_worlds, volume_context=True):
            sections.append(clk_sec)

        s3 = ['## 三、卷级节奏标尺与伏笔/信号纪律']
        if cp := _render_craft_packet(payload.get('craft_plot_pacing_spec')):
            s3.append(cp)
        if opp := _nonempty(payload.get('foreshadowing_opportunities')):
            s3.append(f'- 伏笔回收/推进提示：{opp[:360]}')
        if guard := _nonempty(payload.get('signal_vs_spoiler_guard')):
            s3.append(f'- 信号与剧透边界：{guard[:320]}')
        if len(s3) > 1:
            sections.append('\n\n'.join(s3))

        s4: list[str] = []
        if proj_prose := format_project_card_prose(proj_ref):
            s4.append(proj_prose)
        s4.extend(_render_reference_block(payload))
        if s4:
            sections.append('## 四、项目卡类型概念与本步按需参考资料\n' + '\n'.join(s4))
        return '\n\n'.join(sections)

    if step_id == 'chapter_card':
        ch_idx = payload.get('chapter_index', 1)
        detail = payload.get('current_detailed_chapter') or {}
        chapter_planned = isinstance(detail, dict) and bool(detail.get('event_progression'))
        s1 = [f'## 一、第 {ch_idx} 章定位与卷节奏坐标']
        if wh := _nonempty(payload.get('target_words_hint')):
            s1.append(f'- 本章参考篇幅：{wh}')
        if isinstance(cur_dc := payload.get('current_detailed_chapter'), dict) and cur_dc:
            s1.append(
                f"### ★ 本章上游《逐章详纲》（第 {cur_dc.get('chapter_index', ch_idx)} 章《{_nonempty(cur_dc.get('title'))}》，已由作者确认）："
            )
            for dk, dlbl in (
                ('zoom_mode', '本章镜头挡位'),
                ('chapter_causal_spine', '本章一句话因果主轴'),
                ('state_delta_summary', '本章不可逆状态位移链'),
                ('protagonist_active_task', '主角当下亲手在办的实事'),
                ('story_time_and_span', '书内时间与跨度'),
                ('locations', '本章涉及地点'),
                ('present_cast_ids', '预定在场人物 ID'),
                ('pacing_role', '节奏档位与戏剧功能'),
                ('narrative_speed_mix', '本章节奏五档速度组合'),
                ('turn_and_bridge_craft', '文字转折与时间/场景带过招式'),
                ('exposition_and_hook_type', '当场生效规矩与钩子类型'),
                ('chosen_craft', '建议写作与镜头手法'),
                ('protagonist_drive', '主角当下盘算与主动意图'),
                ('event_progression', '详尽剧情经过'),
                ('character_dynamics', '本章人物原有关系、开口缘由与关系变化'),
                ('offscreen_clock_tick', '本章幕后反派阴谋/NPC自主事件与大事余波'),
                ('chapter_gain_or_shift', '本章结束时已发生的结果与知情范围'),
                ('chapter_hook', '尾钩与下章形势（导演掌握；本章视角能确认的部分以实际见闻为准）'),
            ):
                if cur_dc.get(dk) not in (None, '', [], {}):
                    value = chapter_event_text(cur_dc[dk], for_display=True) if dk == 'event_progression' else _format_value(cur_dc[dk], 1200)
                    s1.append(f'  - {dlbl}：{value}')
            s1.append('  - 章末的关系变化是这一来一往造成的结果。写人物开口前的目的时，请回到当时处境和双方已有的关系。章末已知、许可、已履行的程度以本章详纲为准；后章确有其事，也未必在本章就已约好。')
        if isinstance(la_list := payload.get('lookahead_chapters'), list) and la_list:
            s1.append('### 🔭 邻章前瞻预告（仅供第 4 步埋线与尾钩自然衔接，不提前抢演下章剧情，也不传入第 5 步正文）：')
            for la in la_list[:2]:
                if isinstance(la, dict):
                    s1.append(
                        f"  · 【第{la.get('chapter_index', '?')}章《{_nonempty(la.get('title'))}》】"
                        f"地点:{_format_value(la.get('locations'), 80)}｜"
                        f"经过预告:{chapter_event_text(la.get('event_progression'), for_display=True)[:240]}｜"
                        f"牵引:{_nonempty(la.get('chapter_hook'))[:100]}"
                    )
        if (s3_craft := _nonempty(payload.get('step3_chosen_craft'))) and (
            not isinstance(payload.get('current_detailed_chapter'), dict)
            or not _nonempty(payload['current_detailed_chapter'].get('chosen_craft'))
        ):
            s1.append(f'- 建议写作与镜头手法（卷纲指定）：{s3_craft}')
        if isinstance(rcp := payload.get('recent_chapter_patterns'), list) and rcp:
            s1.append('- 近 5 章剧情形态与手法记录（注意轮换冲突与节奏档位，避免连续重复同一套路）：')
            for pat in rcp[-5:]:
                s1.append(f'  · {pat}')
        if isinstance(vb := payload.get('volume_outline'), dict) and vb:
            vtitle = _nonempty(vb.get('title'))
            if vtitle:
                s1.append(f'- 所属分卷：{vtitle}')
            for k, lbl in (('opening_situation', '卷起点局面'), ('goal', '本卷核心目标'),
                           ('turn', '本卷关键转折'), ('ending_shift', '卷末抵达变化'),
                           ('chapter_outline_summary', '分章脉络'), ('text', '卷纲正文')):
                if chapter_planned and k not in ('opening_situation', 'goal'):
                    continue
                if val := _nonempty(vb.get(k)):
                    cap = 1800 if k == 'text' else (600 if k == 'chapter_outline_summary' else 360)
                    clipped = val[:cap]
                    if k == 'text' and '\n' in clipped:
                        s1.append(f'- {lbl}：\n{clipped}')
                    else:
                        s1.append(f'- {lbl}：{clipped}')
            if not chapter_planned:
                from nw.story_threads import arc_lines
                s1.extend(arc_lines(vb.get('sub_arcs'), start=payload.get('chapter_index'),
                                    end=payload.get('chapter_index')))
            if not chapter_planned and isinstance(rm := vb.get('chapter_roadmap'), list) and rm:
                start_i = max(0, int(ch_idx or 1) - 2)
                window_rm = rm[start_i:start_i + 6]
                s1.append('- 卷内分章剧情路线（重点对齐当前章）：')
                for offset, item in enumerate(window_rm):
                    txt_rm = str(item).strip()[:160]
                    if not txt_rm:
                        continue
                    slot_no = start_i + offset + 1
                    mark = ' 【★本章】' if slot_no == int(ch_idx or 1) else ''
                    s1.append(f'  · {txt_rm}{mark}')
        if isinstance(pw := payload.get('volume_pacing_window'), dict) and pw:
            s1.append('- 本卷节奏表窗口（严格对齐本章坐标）：')
            for slot_key, slot_lbl in (('previous', '前一拍'), ('current', '【本章当前定位】'), ('next', '下一拍衔接')):
                for row in (pw.get(slot_key) or ())[:2]:
                    if isinstance(row, dict):
                        s1.append(
                            f"  · {slot_lbl} {row.get('chapter_range', '')}"
                            + (f"｜节奏档位:{row['chapter_rhythm_type']}" if row.get('chapter_rhythm_type') else '')
                            + f"｜张力:{row.get('tension_level', '')}"
                            f"｜定位:{row.get('beat_role', '')}"
                            + (f"｜伏笔槽:{row['promise_slot']}" if row.get('promise_slot') else '')
                            + (f"｜钩子方向:{row['hook_direction']}" if row.get('hook_direction') else '')
                        )
        if corr := payload.get('serial_health_corrections'):
            s1.append('- 连载健康度纠偏提醒：' + _format_value(corr, 280))
        if fc := payload.get('adopted_forecast_plan'):
            s1.append('- 作者已采纳的后续走势推演：' + _format_value(fc, 320))
        bo = payload.get('book_outline') if isinstance(payload.get('book_outline'), dict) else {}
        if bo:
            s1.append('- 全书主线锚点：' + '；'.join(
                f"{lbl}:{_nonempty(bo.get(k))[:160]}"
                for k, lbl in (
                    ('protagonist_want', '主角诉求'),
                    ('protagonist_payoff_dna', '性格绑定爽感基因'),
                    ('conflict', '主冲突'),
                    ('golden_finger', '金手指/核心底牌'),
                    ('ending_direction', '终局方向'),
                )
                if _nonempty(bo.get(k)) and (not chapter_planned or k not in ('protagonist_payoff_dna', 'ending_direction'))
            ))
            cms = bo.get('core_mystery_and_symbol')
            if isinstance(cms, dict) and _nonempty(cms.get('surface_mystery')):
                s1.append(f"- 大纲锁定表层大谜题（第1章合法开篇强钩子，保留不误删）：{_nonempty(cms.get('surface_mystery'))[:220]}")
        if not chapter_planned and isinstance(mom := payload.get('momentum_advisory'), dict) and mom.get('prompt_block'):
            s1.append(str(mom['prompt_block']))
        if not chapter_planned and (arc_brief := _nonempty(payload.get('active_arc_brief'))):
            s1.append(arc_brief)
        sections.append('\n'.join(s1))
        if pb_guidance:
            sections.append(pb_guidance)
        if gkb_guidance:
            sections.append(gkb_guidance)

        # Section 2: Continuity (world cursor + previous chapters + volume summaries + prose tail)
        s2 = ['## 二、本章用到的前情与前文尾段']
        from nw.fact_ledger import chapter_cursor_excerpt, format_world_cursor_prose
        wc_prose = (format_world_cursor_prose(chapter_cursor_excerpt(payload['world_cursor_in'], detail))
                    if isinstance(payload.get('world_cursor_in'), dict) else _nonempty(payload.get('world_cursor_prose')))
        if wc_prose:
            s2.append(wc_prose)
        for vs in (payload.get('volume_summaries') or ())[:4]:
            if isinstance(vs, dict):
                s2.append(f"- 前卷摘要 第{vs.get('volume_index')}卷《{vs.get('title', '')}》：{_nonempty(vs.get('summary'))[:240]}")
        for pc in (payload.get('previous_chapters') or ())[-3:]:
            if isinstance(pc, dict):
                s2.append(
                    f"- 前章「{_nonempty(pc.get('title') or pc.get('id'))}」："
                    + _nonempty(pc.get('actual_summary') or pc.get('chapter_synopsis') or pc.get('consequence') or pc.get('core_event') or pc.get('text'))[:240]
                )
        if tail := _nonempty(payload.get('previous_prose_tail')):
            s2.append(f'- 上章定稿尾段（本章动作与氛围直接顺接）：\n{tail[-700:]}')
        if len(s2) > 1:
            sections.append('\n'.join(s2))

        # Section 3: Confirmed facts vs unconfirmed beliefs + fact ledger + secret locks + active promises
        s3 = ['## 三、已确认事实、未解锁秘密禁词与未回收伏笔（防穿帮、防剧透红线）']
        if isinstance(sl := payload.get('secret_locks'), dict) and _nonempty(sl.get('prompt_block')):
            s3.append(str(sl['prompt_block']))
        facts = payload.get('accepted_facts') if isinstance(payload.get('accepted_facts'), list) else []
        confirmed_f, belief_f, plan_f = [], [], []
        for f in facts[:36]:
            if not isinstance(f, dict):
                continue
            if f.get('predicate') == 'world_cursor' and wc_prose:
                continue  # The current cursor has already been rendered against this chapter's events.
            line = f"{f.get('holder', '')}·{f.get('entity_id', '')}·{f.get('predicate', '')} = {_format_value(f.get('value'), 110)}"
            claim = str(f.get('claim') or 'fact')
            if claim in ('belief', 'suspicion'):
                belief_f.append(line)
            elif claim in ('plan', 'utterance'):
                plan_f.append(line)
            else:
                confirmed_f.append(line)
        if confirmed_f:
            s3.append('- 已确立世界/剧情事实：')
            for ln in confirmed_f[:18]:
                s3.append(f'  · {ln}')
        if belief_f:
            s3.append('- 人物猜疑或误判（未证实，绝不可当既定真相写死）：')
            for ln in belief_f[:10]:
                s3.append(f'  · {ln}')
        if plan_f:
            s3.append('- 人物近期计划或口头承诺：')
            for ln in plan_f[:8]:
                s3.append(f'  · {ln}')
        if isinstance(fl := payload.get('fact_ledger'), dict) and fl.get('lines'):
            facts_for_chapter = [line for line in fl['lines'] if not _nonempty(line).startswith('__WORLD_CURSOR__')]
            if facts_for_chapter:
                s3.append('- 已确认的相关事实：')
                for line in facts_for_chapter[:10]:
                    s3.append(f'  · {_nonempty(line)[:200]}')
        for pr in (payload.get('active_promises') or ())[:10]:
            if isinstance(pr, dict):
                s3.append(
                    f"- 未回收伏笔「{_nonempty(pr.get('title') or pr.get('id'))}」："
                    f"已埋:{_nonempty(pr.get('setup'))[:110]}｜待兑:{_nonempty(pr.get('payoff'))[:110]}"
                    + (f"｜预期:{pr['due']}" if pr.get('due') else '')
                )
        if len(s3) > 1:
            sections.append('\n'.join(s3))

        # Section 4: Available characters + lifecycle guards + appearance recency + active arcs + world cards
        s4 = ['## 四、本章可用人物、生命周期防线与世界硬规则']
        if isinstance(drg := payload.get('dead_or_retired_guard'), list) and drg:
            s4.append('- 已故或已退场人物档案（不再作为活人出场）：' + '、'.join(str(x) for x in drg[:12]))
        if isinstance(up_u := payload.get('upcoming_unintroduced'), list) and up_u:
            s4.append('- ⏳ 尚未到登场章号的远期人物（本章勿提前拉入现场）：' + '、'.join(str(x) for x in up_u[:12]))
        recency_map = {
            r['id']: r for r in (payload.get('cast_appearance_recency') or ())
            if isinstance(r, dict) and r.get('id')
        }
        arc_map = {
            a['id']: a for a in (payload.get('active_character_arcs') or ())
            if isinstance(a, dict) and a.get('id')
        }
        from nw.cast_profiles import chapter_profiles, chapter_profile_text
        director = not payload.get('substep_4a_director')
        char_list = chapter_profiles(payload, director=director)
        for c in char_list:
            cid = _nonempty(c.get('id'))
            extra_notes: list[str] = []
            if rec := recency_map.get(cid):
                gap = rec.get('chapters_since_last')
                if gap is None:
                    extra_notes.append('尚未出场')
                elif isinstance(gap, int) and gap >= 3:
                    extra_notes.append(f'已隔 {gap} 章未出场')
            if arc := arc_map.get(cid):
                extra_notes.append(f"弧光进度 {arc.get('progress', '')} · 当前阶段:{arc.get('current_stage', '')}")
            rendered = chapter_profile_text(c, director=director)
            if extra_notes:
                rendered += '\n  [动态状态] ' + '；'.join(extra_notes)
            s4.append(rendered)
        normal_worlds, clock_worlds = _split_world_and_clock_cards(payload.get('world_cards'))
        world_list = normal_worlds[:10]
        world_compact = len(world_list) > 3
        for w in world_list:
            s4.append(_render_world_card(w, compact=world_compact))
        sections.append('\n'.join(s4))
        if not chapter_planned and (clk_sec := _render_villain_and_npc_clock_section(clock_worlds)):
            sections.append(clk_sec)

        # The chapter already has the author's cast and relationships. Generic
        # status/gesture illustrations would give those people a new part to play.
        s5 = ['## 五、本章知情边界']
        if not chapter_planned:
            # Legacy direct planning has no approved event conditions. Restore the world's own
            # short constraint excerpt without giving the writer a second plot prescription.
            if limits := _render_craft_packet(payload.get('craft_world_gate_spec')):
                s5 = ['## 五、本章行动条件与知情边界', limits]
        if guard := _nonempty(payload.get('signal_vs_spoiler_guard')):
            s5.append(f'- 信号与剧透纪律：{guard[:300]}')
        if len(s5) > 1:
            sections.append('\n\n'.join(s5))

        # Section 6: Project card & optional references
        s6: list[str] = []
        if proj_prose := format_project_card_prose(proj_ref):
            s6.append(proj_prose)
        s6.extend(_render_reference_block(payload))
        if s6:
            sections.append('## 六、项目卡类型概念与本步按需参考资料\n' + '\n'.join(s6))
        return '\n\n'.join(sections)

    # Generic fallback for any future step_id
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _format_numbered_paragraphs(prose: str, *, numbered: bool = True) -> str:
    """Number paragraphs using `spot_fix.segment_prose` so Review `[P#]` indices match
    Spot-Fix `target_paragraphs` 1-to-1 even when prose contains single-newline blocks."""
    from nw.spot_fix import segment_prose
    segs = segment_prose(prose or '')
    if not segs:
        return (prose or '').strip()
    if numbered:
        return '\n\n'.join(
            f'[P{seg["index"]}] {seg["text"].strip()}'
            for seg in segs if seg['text'].strip()
        )
    return '\n\n'.join(seg['text'].strip() for seg in segs if seg['text'].strip())


EDITOR_FACT_RELEVANCE = (
    '正文演出了获准的行动，使用某物不需要再证明它从哪来。台账少列一件、来历待核，都不能推定人物拿不到。'
    '只有故事本身另有根据，表明这个差异破坏了既定的取舍、可行性、举证或结果，才是正文问题。'
    '若争议影响后续行动权限，交代过的信息只算知情；须有独立依据才认定某人已同意或已行动，修法只恢复已证实的最小变化。'
    '指出那条故事依据以及哪个结果随之改变；说“做这件事需要这个物件”不构成依据。'
    '其余数量、来路和源表差异在审评中略去，旧意见即使提过也不列入 notes 或 issues，不退稿，修订原样保留。'
)


def editor_local_source_notes(package: dict) -> str:
    """Expose the same frozen scene evidence to the editor of a limited paragraph range."""
    for item in package.get('items', ()):
        if not str(item.get('source', '')).startswith('scene:'):
            continue
        scene = _safe_json(item.get('text', ''))
        if not isinstance(scene, dict):
            continue
        cursor = scene.get('world_cursor_in')
        fields = [('入场资源记录', cursor.get('resources') if isinstance(cursor, dict) else None),
                  ('时间依据', scene.get('time_and_span')), ('本场资源与使用依据', scene.get('leverage_note'))]
        return '\n'.join(f'- {label}：{value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)}'
                         for label, value in fields if value)
    return ''


def editor_chapter_source_text(package: dict) -> str:
    from nw.context.chapter_handoff import EDITOR_FIELDS
    from nw.substep_pipeline import chapter_event_text
    blocks = []
    for outline in package.get('approved_review_chapter_outlines', ()):
        lines = [f"【已批准的卷内逐章详纲原文｜{outline['volume']} v{outline['version']}，第{outline['chapter_index']}章】"]
        for field, label in EDITOR_FIELDS:
            if value := outline.get(field):
                if field == 'event_progression':
                    original = chapter_event_text(value, for_display=True)
                else:
                    original = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                lines.append(f'- {label}：{original}')
        lines.append('用章纲核对动机、关系、实际结果和各方知情。分场可以合并、略过过程。'
                     '若事实抵触或关键因果断了，指出最早出错的原文和它对本场的影响。')
        blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks)


def editor_issue_text(review: dict | None) -> str:
    lines = []
    for issue in (review or {}).get('issues', ()):
        if isinstance(issue, dict) and issue.get('diagnosis'):
            if earlier := issue.get('reader_evidence'):
                lines.append(f'- 读者此前或随后实际读到的正文「{earlier}」（对照用，保留其中原有信息）。')
            lines.append(f"- 旧稿原句「{issue.get('excerpt_anchor', '')}」：{issue['diagnosis']}")
    return '\n'.join(lines)


def prose_issues_for_revision(review: dict) -> list[dict]:
    """Contract reports can contain backstage facts. Relay only their separately quoted prose issues."""
    if not review.get('material_checks'):
        return review.get('issues', [])
    return [{'flaw_type': 'reader_restatement', 'excerpt_anchor': issue['excerpt_anchor'],
             'reader_evidence': issue['reader_evidence'], 'diagnosis': '对照两处原句，保留各自有作用的部分。'}
            for issue in review.get('issues', []) if isinstance(issue, dict)
            and issue.get('flaw_type') == 'reader_restatement' and issue.get('excerpt_anchor') and issue.get('reader_evidence')]


def compile_review_or_revise_briefing(
    package: dict[str, Any],
    purpose: str,
    draft_text: str,
    review: dict[str, Any] | None = None,
    *,
    length_feedback: list[str] | None = None,
    chapter_break_revision: str = '',
    material_review: dict[str, Any] | None = None,
) -> str:
    """Compile Step 6 (`review` / `revise`) input into clean Markdown + unescaped prose (zero double-encoded JSON)."""
    from nw.context.world_visibility import writer_package
    package = writer_package(package)
    items = package.get('items') if isinstance(package, dict) else ()
    scene_data: dict[str, Any] | None = None
    story_spine_data: dict[str, Any] | None = None
    brief_data: dict[str, Any] | None = None
    proj_ref: dict[str, Any] | None = None
    voice_data: dict[str, Any] | None = None
    scene_beat: dict[str, Any] | None = None
    fact_ledger: dict[str, Any] | None = None
    pov_holder = ''
    pov_facts: list[dict[str, Any]] = []
    char_cards: list[tuple[str, dict[str, Any]]] = []
    world_cards: list[tuple[str, dict[str, Any]]] = []
    taboo_cards: list[tuple[str, dict[str, Any]]] = []
    prev_prose = ''

    for item in (items or ()):
        if not isinstance(item, dict):
            continue
        src = str(item.get('source') or '')
        raw_txt = str(item.get('text') or '')
        parsed = _safe_json(raw_txt)
        if src.startswith('scene:') and isinstance(parsed, dict):
            scene_data = parsed
        elif src == 'story-spine' and isinstance(parsed, dict):
            story_spine_data = parsed
        elif src == 'brief' and isinstance(parsed, dict):
            brief_data = parsed
        elif src == 'project_card_reference' and isinstance(parsed, dict):
            proj_ref = parsed
        elif src == 'voice-spec' and isinstance(parsed, dict):
            voice_data = parsed
        elif src == 'scene-beat' and isinstance(parsed, dict):
            scene_beat = parsed
        elif src == 'fact-ledger' and isinstance(parsed, dict):
            fact_ledger = parsed
        elif src.startswith('pov:') and isinstance(parsed, list):
            pov_holder = src[4:]
            pov_facts = [r for r in parsed if isinstance(r, dict)]
        elif src.startswith('previous:'):
            prev_prose = raw_txt.strip()
        elif src.startswith('card:') and isinstance(parsed, dict):
            cid = src[5:]
            if 'name' in parsed or 'role' in parsed or 'want' in parsed:
                char_cards.append((cid, parsed))
            elif 'taboo' in cid.lower() or 'prohibitions' in parsed:
                taboo_cards.append((cid, parsed))
            else:
                world_cards.append((cid, parsed))

    # Build concise benchmark reference block shared by both review and revise
    from nw.context.chapter_handoff import has_scene_story
    directed = has_scene_story(scene_data or {})
    bench_lines: list[str] = []
    if voice_data and (voice_notes := _nonempty(voice_data.get('author_voice_notes') or voice_data.get('custom_notes'))):
        bench_lines.append('- 作者语感补充：' + voice_notes)
    if story_spine_data:
        if dna := _nonempty(story_spine_data.get('protagonist_payoff_dna')):
            bench_lines.append(f'- 全书主角亮点与性格绑定爽感基因（防写扁成小喽喽，也防OOC装逼）：{dna[:240]}')
        if mh := _nonempty(story_spine_data.get('core_mystery_hook')):
            bench_lines.append(f'- 合法表层大谜题与核心道具（属已获准开篇钩子，保留不误删）：{mh[:260]}')
    if scene_data:
        if title := _nonempty(scene_data.get('title')):
            bench_lines.append(f'- 本场标题：{title}')
        from nw.context.transient_cast import transient_lines_by_beat
        local_people = transient_lines_by_beat(scene_data)
        bench_lines.extend(local_people.get(0, ()))
        if pov := _nonempty(scene_data.get('pov') or pov_holder):
            np_lbl = _nonempty(scene_data.get('narrative_person'))
            bench_lines.append(f'- 视角人物（POV）与模式：{pov}' + (f'｜{np_lbl}' if np_lbl else ''))
        if cam_p := _nonempty(scene_data.get('camera_plan')):
            bench_lines.append(f'- 本章授权视角与多机位镜头调度：{cam_p[:300]}')
        for k, lbl in (
            ('chapter_causal_spine', '本章一句话因果主轴'),
            ('obstacle_and_reversal', '本章核心阻力、代价与应变'),
            ('solo_thinking_and_prep', '主角个人生活、独处思考与筹备'),
            ('value_contrast_and_setup_chain', '前置铺垫与自然反差'),
            ('protagonist_inner_shift', '主角心境起伏'),
            ('causal_order_note', '关键因果触发先后'),
            ('goal', '本场目标'), ('conflict', '核心冲突'), ('choice', '关键选择与代价'),
            ('planned_result', '预期后果'), ('chapter_synopsis', '本章梗概'),
            ('arc_beat_role', '本弧戏位'), ('payoff_type', '预期性格绑定爽感类型'), ('leverage_note', '金手指/核心王牌动向'),
            ('chapter_payoff', '本章爽点落点'), ('reader_gains', '读者收获'), ('chapter_hook', '章尾追读钩子'),
            ('emotional_arc', '情绪走向'), ('arc_beat', '核心弧光落点'),
            ('allowed_disclosure', '允许披露与知情边界'),
            ('disclosure_order', '信息逐层释放与悬置顺序'),
            ('spatial_anchor', '空间站位与感知边界'),
        ):
            if val := _nonempty(scene_data.get(k)):
                text = val if k in ('planned_result', 'allowed_disclosure', 'disclosure_order') else val[:320]
                bench_lines.append(f'- {lbl}：{text}')
        if isinstance(csc_r := scene_data.get('cast_stakes_and_cognition'), list) and csc_r:
            csc_parts = []
            for item_c in csc_r[:6]:
                if isinstance(item_c, dict) and _nonempty(item_c.get('name')):
                    bit = f"{_nonempty(item_c['name'])}"
                    st_v = _nonempty(item_c.get('current_pursuit_and_disdain') or item_c.get('scene_stake_and_resistance'))
                    sp_v = _nonempty(item_c.get('speech_purpose_and_art') or item_c.get('address_and_initial_distance'))
                    if st_v:
                        bit += f"({st_v[:80]})"
                    if sp_v:
                        bit += f"[{sp_v[:60]}]"
                    csc_parts.append(bit)
            if csc_parts:
                bench_lines.append('- 本场出场人物立场与算盘基准：' + '；'.join(csc_parts))
        if isinstance(scene_data.get('character_initial_moods'), dict) and scene_data['character_initial_moods']:
            mood_parts = [
                f'{str(actor).strip()}={str(mood).strip()[:80]}'
                for actor, mood in scene_data['character_initial_moods'].items()
                if str(actor or '').strip() and str(mood or '').strip()
            ]
            if mood_parts:
                bench_lines.append('- 人物本场入场初始心情：' + '；'.join(mood_parts))
        if isinstance(cs_rev := scene_data.get('chapter_script'), list) and cs_rev:
            bench_lines.append('- 本次分场原稿（核对视角、经过和结果）')
            for idx_r, sc_r in enumerate(cs_rev, 1):
                if not isinstance(sc_r, dict):
                    continue
                nm_r = _nonempty(sc_r.get('narrative_mode'))
                hd_r = _nonempty(sc_r.get('scene_header'))
                cm_r = _nonempty(sc_r.get('camera_direction'))
                sk_r = _nonempty(sc_r.get('compressed_skip'))
                ac_r = _nonempty(sc_r.get('action_and_natural_turn') or sc_r.get('action_and_drama_flow'))
                in_r = _nonempty(sc_r.get('protagonist_inner_shift'))
                co_r = _nonempty(sc_r.get('causal_order_note'))
                df_r = _nonempty(sc_r.get('dialogue_filter_result') or sc_r.get('dialogue_subtext_anchors'))
                ex_r = _nonempty(sc_r.get('rule_in_action') or sc_r.get('world_exposition_slot'))
                bench_lines.append(
                    f"  · 场{sc_r.get('scene_no', idx_r)}[{nm_r or '场景'}] {hd_r}"
                    + (f"｜镜头:{cm_r}" if cm_r else '')
                    + (f"｜略过:{sk_r}" if sk_r and sk_r not in ('无', '无。') else '')
                    + f"｜推进:{ac_r}"
                    + ''.join(f'｜{label}:{sc_r[key]}' for key, label in (
                        ('scene_pov', '视角'), ('knowledge_boundary', '本场知情'), ('bridge_in', '承接'),
                        ('key_turn_focus', '详写处'), ('solo_thinking_and_prep', '独处'),
                        ('focus_and_omission', '详略'), ('event_closure_and_aftermath', '了结与余波'),
                        ('exit_momentum', '离场与后果'),
                        ('state_delta', '实际变化'),
                    ) if sc_r.get(key))
                    + (f"｜主角心境:{in_r}" if in_r else '')
                    + (f"｜因果先后:{co_r}" if co_r else '')
                    + (f"｜对白重心:{df_r}" if df_r else '')
                    + (f"｜当场生效规矩（授权自然背景交代）:{ex_r}" if ex_r and ex_r not in ('无', '无。', 'none', 'None') else '')
                )
                bench_lines.extend(local_people.get(idx_r, ()))
        if isinstance(wco_r := scene_data.get('world_cursor_out'), dict) and wco_r:
            from nw.fact_ledger import format_world_cursor_prose
            if wco_s := format_world_cursor_prose(wco_r):
                bench_lines.append(f'- 本章出口《世界游标》核验：{wco_s}')
        if isinstance(fst_r := scene_data.get('forbidden_spoiler_terms'), list) and fst_r:
            clean_fst_r = [str(x).strip() for x in fst_r if str(x or '').strip()]
            if clean_fst_r:
                bench_lines.append('- 🔒 本章绝对禁词（零泄底检查）：' + '、'.join(clean_fst_r))
    if brief_data and _nonempty(brief_data.get('constraints')):
        bench_lines.append(f"- 作者硬约束：{_nonempty(brief_data['constraints'])[:320]}")
    for cid, tb in taboo_cards[:4]:
        bench_lines.append(f"- 本书禁忌：{_format_value(tb.get('rules') or tb.get('text') or tb, 180)}")
    if proj_ref:
        bench_lines.append(format_project_card_prose(proj_ref, include_instruction=False, compact_concept_guide=True))

    cast_world_lines: list[str] = []
    if pov_facts:
        known = [f"{f.get('entity_id')}·{f.get('predicate')}={_format_value(f.get('value'), 90)}" for f in pov_facts if f.get('claim') == 'fact'][:12]
        beliefs = [f"{f.get('entity_id')}·{f.get('predicate')}→{_format_value(f.get('value'), 90)}" for f in pov_facts if f.get('claim') in ('belief', 'suspicion')][:6]
        if known:
            cast_world_lines.append('- POV 此刻确知事实：' + '；'.join(known))
        if beliefs:
            cast_world_lines.append('- POV 未证实猜疑（不可当真相写死）：' + '；'.join(beliefs))
    if fact_ledger and fact_ledger.get('lines'):
        cast_world_lines.append('- 设定术语与数字台账：' + '；'.join(str(x)[:120] for x in fact_ledger['lines'][:8]))
    if purpose == 'review' and package.get('approved_review_chapter_outlines'):
        from nw.arc_engine import chapter_review_source_evidence
        detail = package['approved_review_chapter_outlines'][-1]
        present = {str(value) for value in (detail.get('present_cast_ids') or (scene_data or {}).get('characters') or ())
                   if isinstance(value, str)}
        for cid, body in char_cards:
            name = _nonempty(body.get('name'))
            if cid not in present and not (name and (name in present or name in draft_text)):
                continue
            profile = [f'{label}：{_format_value(body[key], 200)}' for key, label in (
                ('role', '身份'), ('identity_and_appearance', '相貌'), ('physical_state', '身体状态'),
                ('speech_and_habits', '说话习惯'), ('appellations', '称呼'), ('knowledge_scope', '知情范围')
            ) if body.get(key)]
            cast_world_lines.append(f'- 人物「{name or cid}」' + '｜' + '；'.join(profile))
        evidence = chapter_review_source_evidence({'core_event': draft_text}, detail,
                                                [{'id': cid, **body} for cid, body in world_cards], [], '')
        seen_rules = set()
        for rule in evidence['world_rules']:
            if rule['source'] not in seen_rules:
                seen_rules.add(rule['source'])
                cast_world_lines.append(f"- 世界原卡 {rule['card']} · {rule['field']}：{rule['source']}")
    else:
        for cid, body in char_cards[:10]:
            cast_world_lines.append(_render_character_card({'id': cid, **body}, mode='roster'))
        for cid, body in world_cards[:6]:
            cast_world_lines.append(_render_world_card({'id': cid, **body}, compact=True))
    if prev_prose and purpose == 'revise':
        cast_world_lines.append(f'- 紧邻前文尾段：\n{prev_prose[-500:]}')

    sections: list[str] = []
    if purpose == 'revise':
        s_rev = ['## 一、本次修订指令（结合现稿核实上轮审稿意见）']
        if isinstance(review, dict):
            if notes := _nonempty(review.get('notes')):
                s_rev.append(f'- 审稿修改意见：{notes}')
            if issues := editor_issue_text(review):
                s_rev.append(issues)
            if cc := review.get('core_changes'):
                s_rev.append('- 涉及核心变动提醒：' + _format_value(cc, 240))
            if mcs := review.get('material_checks'):
                for chk in mcs[:8]:
                    if isinstance(chk, dict) and chk.get('status') != 'pass':
                        s_rev.append(f"- 未过核查[{chk.get('id', '')}]：{_nonempty(chk.get('fix') or chk.get('reason') or chk.get('status'))[:200]}")
        if length_feedback:
            s_rev.append('- 篇幅反馈：' + '；'.join(str(x) for x in length_feedback))
        if chapter_break_revision:
            s_rev.append(f'- 换章收束要求：{chapter_break_revision}')
        sections.append('\n'.join(s_rev))
        from nw.context.chapter_handoff import revision_package
        if original := editor_chapter_source_text(revision_package(package)):
            sections.append(original)

        s_bench = ['## 二、本场目标、已建立的事实和语感参照']
        s_bench.extend(bench_lines)
        s_bench.extend(cast_world_lines)
        if voice_data and not directed:
            vname = _nonempty(voice_data.get('voice_name'))
            rls = [str(x).strip() for x in (voice_data.get('drift_redlines') or ())[:4] if str(x).strip()]
            s_bench.append(f'- 语感规范（{vname}）：' + ('；'.join(rls) if rls else _format_value(voice_data.get('six_dimensions'), 220)))
        if not directed and scene_beat and _nonempty(scene_beat.get('beat_hint')):
            s_bench.append(f"- 本场节拍提示：{_nonempty(scene_beat['beat_hint'])}")
        sections.append('\n'.join(s_bench))

        sections.append(
            '## 三、待修订旧稿（请在保留自然小说语流的基础上直接输出完整修订正文）\n\n'
            + _format_numbered_paragraphs(draft_text, numbered=False)
        )
        return '\n\n'.join(sections)

    # purpose == 'review'
    if prev_prose:
        sections.append('【紧邻前文尾段，仅作承接对照】\n' + prev_prose)
    sections.append('【本次待审正文】段号只用于定位需要改动的原句。\n\n'
                    + _format_numbered_paragraphs(draft_text, numbered=True))
    sections.append(
        '【正文读感】哪两处让读者得到同一个意思？后写的一处还改变了理解、选择、情感或语气吗？'
        '确有重复才记 reader_restatement，用 excerpt_anchor 定位待改处，reader_evidence 引另一处小说原句。')
    if original := editor_chapter_source_text(package):
        sections.append(original)
    if opinions := (package.get('literary_reading') or {}).get('issues'):
        notes = ['【独立读者的逐句意见】这位读者只见前文与现稿。与章纲相符不能回答他的读感。认可的意见照常交给修订；'
                 '如果建议删并的原句确有独立作用，在 reading_responses 填 {"issue":意见编号,"decision":"keep",'
                 '"reader_gain":"读者具体多得到了什么","evidence":"支持保留的现稿原句"}；多处原句可用字符串数组。']
        for i, issue in enumerate(opinions):
            notes.append(f"- [{i}] 待改「{issue['excerpt_anchor']}」；对照「{issue['reader_evidence']}」。{issue['diagnosis']}")
        sections.append('\n'.join(notes))
    if unlocated := (package.get('literary_reading') or {}).get('unlocated'):
        marked = '、'.join(f'「{s}」' for s in unlocated if s)
        sections.append('【独立读者有未定位的意见】有建议未能引到两处正文，尚不构成修订依据。'
                        + (f'现稿可找到的原句为{marked}。' if marked else '') + '请独立核读。')
    if handoff := package.get('blind_editor_handoff'):
        lines = ['【盲编对照】独立读过本稿后，只在这里核实删并有无改变原意、人物、否定、信息或情绪。'
                 '有未采用的建议，从当前正文重新判断；记录异常本身不构成正文问题。段号指盲编前。']
        for row in handoff:
            if row.get('status') == 'applied':
                lines.append(f"- 原P{row['paragraph']}「{row['original']}」 → " +
                             (f"现「{row['replacement']}」" if row['replacement'] else '该段已删。'))
            elif 'original' in row:
                lines.append(f"- 原P{row['paragraph']}的建议未能核实。原稿「{row['original']}」")
            else:
                lines.append('- 有一项盲读结果未能核实到正文，请独立核读。')
        sections.append('\n'.join(lines))
    if prior_issues := editor_issue_text(review):
        sections.append('【上一轮审稿意见】重新判断现稿是否有实际叙事问题，只保留仍然成立的诊断并定位现稿原句。\n' + prior_issues)
    sections.append('## 一、本场核验基准（章节卡的目标与参考资料）\n'
                    '这部分供核事实与授权。简报写清楚了用途，并不要求正文再解释一次；这里的材料也不能代替小说原句作为文学重复的证据。\n'
                    + ('\n'.join(bench_lines) or '- 按现有上下文核验。'))
    if cast_world_lines:
        sections.append(
            '## 二、后台防穿帮核对（仅核验正文有无违背或剧透，不要求正文把这些世界规则、功法限制或“看不清/不知情”写成旁白解释）\n'
            + '\n'.join(cast_world_lines)
        )
    extra_lines: list[str] = []
    if length_feedback:
        extra_lines.append('- 篇幅核验提示：' + '；'.join(str(x) for x in length_feedback))
    if isinstance(material_review, dict) and material_review.get('checks'):
        extra_lines.append('- 专项合同检查点：' + '；'.join(
            f"{c.get('id', '')}({c.get('profile', '')})"
            for c in material_review['checks'][:10] if isinstance(c, dict)
        ))
    if extra_lines:
        sections.append('## 三、补充机检与合同核查项\n' + '\n'.join(extra_lines))
    return '\n\n'.join(sections)
