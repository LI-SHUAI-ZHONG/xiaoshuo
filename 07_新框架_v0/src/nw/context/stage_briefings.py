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


def _nonempty(val: Any) -> str:
    return str(val).strip() if val is not None and str(val).strip() else ''


def format_project_card_prose(reference: dict[str, Any] | None, *, include_instruction: bool = True) -> str:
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
    if isinstance(cp := card.get('combo_profile'), dict) and _nonempty(cp.get('label')):
        lines.append(f'- 精准产品组合：{cp["label"]}（频道隔离：{cp.get("channel_name") or cp.get("channel") or ""}）')
    if isinstance(pb := card.get('combo_playbook'), dict) and isinstance(pb.get('product_dna'), dict):
        dna = pb['product_dna']
        if _nonempty(dna.get('core_payoff_formula')):
            lines.append(f'- 本产品专属看点公式：{dna["core_payoff_formula"]}')
    if idea := _nonempty(card.get('author_idea')):
        lines.append(f'- 作者构想：{idea[:500]}')
    if cons := _nonempty(card.get('author_constraints')):
        lines.append(f'- 作者硬约束：{cons[:420]}')
    lp = card.get('length_preferences') if isinstance(card.get('length_preferences'), dict) else {}
    lp_parts: list[str] = []
    if lp.get('target_words'):
        lp_parts.append(f"目标字数 {int(lp['target_words']):,} 字")
    if lp.get('target_chapters'):
        lp_parts.append(f"预计 {lp['target_chapters']} 章")
    if lp.get('length_mode'):
        lp_parts.append(f"篇幅模式 {lp['length_mode']}")
    if lp_parts:
        lines.append('- 篇幅规划：' + ' · '.join(lp_parts))

    genres = card.get('genres') if isinstance(card.get('genres'), list) else []
    if genres:
        lines.append('- 所属类型与概念知识（防跑偏参考）：')
        for g in genres[:4]:
            if not isinstance(g, dict):
                continue
            gname = _nonempty(g.get('name')) or _nonempty(g.get('id'))
            gdef = _nonempty(g.get('definition'))[:260]
            lines.append(f'  · 类型「{gname}」' + (f'：{gdef}' if gdef else ''))
            if cg := _nonempty(g.get('concept_guide')):
                for cln in cg.splitlines():
                    if cln.strip():
                        lines.append(f'    {cln.strip()}')
            inc = [str(x).strip() for x in (g.get('includes') or ())[:6] if str(x).strip()]
            exc = [str(x).strip() for x in (g.get('excludes') or ())[:6] if str(x).strip()]
            if inc:
                lines.append('    包含要点：' + '；'.join(x[:120] for x in inc))
            if exc:
                lines.append('    排除红线：' + '；'.join(x[:120] for x in exc))
            cb = g.get('corpus_binding') if isinstance(g.get('corpus_binding'), dict) else {}
            ch = [str(x).strip() for x in (cb.get('craft_highlights') or ())[:5] if str(x).strip()]
            if ch:
                lines.append('    该类型实战拆解写法要点：' + '；'.join(x[:150] for x in ch))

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


def _render_book_outline_prose(body: dict[str, Any] | None, *, focus: str = 'general') -> list[str]:
    if not isinstance(body, dict) or not body:
        return []
    lines: list[str] = []
    if title := _nonempty(body.get('title')):
        lines.append(f'- 书名：{title}')
    if focus == 'story_cards':
        order = (
            ('core_selling_point', '核心卖点'),
            ('protagonist_want', '主角核心诉求'),
            ('conflict', '核心冲突'),
            ('antagonist_force', '主要对手与阻力'),
            ('world_and_cast_needs', '需落实的世界规则与人物位'),
            ('golden_finger', '特殊能力/金手指与代价'),
            ('choice', '关键抉择'),
            ('cost', '核心代价'),
            ('key_turns', '关键局势转折'),
            ('ending_direction', '结局走向'),
            ('text', '书纲正文'),
        )
    elif focus == 'volume':
        order = (
            ('reader_promise', '读者承诺'),
            ('protagonist_want', '主角核心诉求'),
            ('conflict', '全书核心冲突'),
            ('opening_hook', '开篇切入钩'),
            ('key_turns', '全书阶段转折'),
            ('choice', '关键抉择'),
            ('cost', '代价与后果'),
            ('consequence', '局势后果'),
            ('ending_direction', '终局方向'),
            ('ending_echo', '结尾呼应'),
            ('text', '书纲正文'),
        )
    else:
        order = (
            ('protagonist_want', '主角核心诉求'),
            ('conflict', '全书核心冲突'),
            ('key_turns', '关键转折'),
            ('cost', '核心代价'),
            ('ending_direction', '终局方向'),
            ('text', '书纲摘要'),
        )
    for key, label in order:
        if val := _nonempty(body.get(key)):
            lines.append(f'- {label}：{val[:480]}')
    if isinstance(lp := body.get('length_plan'), dict) and lp.get('target_words'):
        lines.append(
            f"- 已定篇幅计划：目标 {int(lp['target_words']):,} 字"
            + (f" / 约 {lp['chapter_count']} 章" if lp.get('chapter_count') else '')
            + (f"（{lp['reason']}）" if lp.get('reason') else '')
        )
    return lines


def _render_world_card(card: dict[str, Any], *, compact: bool = False) -> str:
    cid = _nonempty(card.get('id') or card.get('card_id'))
    title = _nonempty(card.get('title')) or cid or '世界规则'
    head = f'- 世界规则「{title}」' + (f'（ID: {cid}）' if cid else '')
    fields = (
        (('rule', '铁律'), ('limits', '限制与代价'), ('permissions', '权限'), ('structural_tension', '结构张力'), ('text', '说明'))
        if compact else
        (('rule', '铁律'), ('limits', '限制'), ('cost', '代价'), ('locations', '地点'),
         ('resources', '稀缺资源'), ('permissions', '权限'), ('factions_and_hierarchy', '势力阶层'),
         ('time_and_terminology', '时间与术语'), ('structural_tension', '结构张力'), ('text', '说明'))
    )
    parts = [f"{lbl}：{_nonempty(card.get(k))[:220 if not compact else 140]}" for k, lbl in fields if _nonempty(card.get(k))]
    return head + ('｜' + '；'.join(parts) if parts else '')


def _render_character_card(card: dict[str, Any], *, mode: str = 'full') -> str:
    cid = _nonempty(card.get('id') or card.get('card_id'))
    name = _nonempty(card.get('name')) or cid or '人物'
    role = _nonempty(card.get('role'))
    head = f'- 人物「{name}」' + (f'（ID: {cid}' + (f' · {role}' if role else '') + '）' if cid else (f'（{role}）' if role else ''))
    if mode == 'roster':
        fields = (
            ('appellations', '称呼体系'),
            ('want', '欲望'), ('fear_and_bottom_line', '底线'), ('situation', '处境'),
            ('speech_and_habits', '腔调习惯'), ('memory_anchor', '辨识反差'), ('ooc_redline', 'OOC红线'),
            ('current_state', '当前状态'), ('current_mood', '当前心情'),
            ('arc_direction', '弧光方向'), ('knowledge_scope', '知情边界'), ('text', '概述'),
        )
        max_len = 130
    else:
        fields = (
            ('identity_and_appearance', '身份外貌'), ('public_persona', '公开人设'),
            ('appellations', '称呼体系与场合落差'),
            ('want', '欲望'), ('fear_and_bottom_line', '软肋与底线'), ('personality', '性格'),
            ('emotional_traits', '情绪特点'), ('decision_and_bias', '决策偏差'),
            ('situation', '当前处境'), ('current_state', '当前状态'), ('current_mood', '最新心情/情绪余波'),
            ('knowledge_scope', '知情范围'), ('ability_limits', '能力与限制'),
            ('golden_finger', '特殊能力/金手指'), ('speech_and_habits', '腔调与处事习惯'),
            ('memory_anchor', '核心辨识与反差'), ('ooc_redline', '绝不OOC红线'),
            ('arc_start', '弧光起点'), ('arc_direction', '弧光走向'), ('text', '设定说明'),
        )
        max_len = 190
    parts = [f"{lbl}：{_nonempty(card.get(k))[:max_len]}" for k, lbl in fields if _nonempty(card.get(k))]
    rels = card.get('asymmetric_relations') if isinstance(card.get('asymmetric_relations'), list) else []
    if rels:
        rel_strs = []
        for r in rels[:4 if mode == 'full' else 2]:
            if not isinstance(r, dict):
                continue
            tgt = _nonempty(r.get('target_name') or r.get('target_id'))
            tier = _nonempty(r.get('perceived_tier'))
            surf = _nonempty(r.get('surface_attitude') or r.get('attitude'))
            true_att = _nonempty(r.get('true_attitude'))
            hist = _nonempty(r.get('shared_history'))
            kn = _nonempty(r.get('knows_about_target'))
            if tgt:
                bits = [x for x in (
                    f"眼中位阶:{tier}" if tier else '',
                    f"表:{surf}" if surf else '',
                    f"里:{true_att}" if true_att else '',
                    f"实证往事:{hist[:60]}" if hist else '',
                    f"知情:{kn[:60]}" if kn else '',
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


def _render_reference_block(payload: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if gs := payload.get('genre_scope'):
        if isinstance(gs, dict):
            lines.append('- 本步题材防串味提醒：' + _format_value(gs, 260))
        elif _nonempty(gs):
            lines.append(f'- 本步题材防串味提醒：{_nonempty(gs)[:260]}')
    if ur := _nonempty(payload.get('step_usage_rules')):
        lines.append(f'- 本步资料使用纪律：{ur[:320]}')
    for key, label in (
        ('step_materials', '本步写作方法资料'),
        ('corpus_method_references', '拆解参考方法（含同题材与跨题材通用）'),
        ('deconstruct_method_references', '多维实战技法与副本/节奏参考'),
    ):
        items = payload.get(key)
        if not isinstance(items, list) or not items:
            continue
        lines.append(f'- {label}（按需取用，绝不覆盖上游已定稿事实）：')
        for item in items[:8]:
            if isinstance(item, dict):
                k = _nonempty(item.get('key') or item.get('title'))
                ex = _nonempty(item.get('excerpt') or item.get('operation') or item.get('summary'))
                if ex:
                    lines.append(f'  · {("【" + k + "】") if k else ""}{ex[:320]}')
            elif _nonempty(item):
                lines.append(f'  · {_nonempty(item)[:260]}')
    return lines


def compile_direction_briefing(package: dict[str, Any]) -> str:
    """Compile Step 0 (`book_directions`) input into a clean natural-language briefing."""
    sections: list[str] = []
    s1 = ['## 一、立项核心与作者硬约束']
    brief = package.get('brief') if isinstance(package.get('brief'), dict) else {}
    if txt := _nonempty(brief.get('text')):
        s1.append(f'- 本书构想：{txt[:1400]}')
    if cons := _nonempty(brief.get('constraints')):
        s1.append(f'- 作者硬约束：{cons[:600]}')
    if ref := package.get('project_card_reference'):
        s1.append(format_project_card_prose(ref, include_instruction=False))
    sections.append('\n'.join(s1))

    if summary := _nonempty(package.get('craft_specs_summary')):
        sections.append('## 二、本书创作基座参考\n' + summary)

    if isinstance(contract := package.get('contract'), dict) and contract:
        s3 = ['## 三、方向短案字段与字数要求']
        for field, spec in contract.items():
            if isinstance(spec, dict):
                s3.append(f"- `{field}`（{spec.get('name', field)}）：不超过 {spec.get('max_chars', 300)} 字")
        sections.append('\n'.join(s3))

    if isinstance(rej := package.get('previous_rejection'), dict) and rej:
        s4 = ['## 四、上一轮退回理由（本次务必纠偏）']
        if reason := _nonempty(rej.get('reason')):
            s4.append(f'- 退回原因：{reason[:800]}')
        for c in (rej.get('candidates') or ())[:3]:
            if isinstance(c, dict):
                s4.append(f"- 旧案参考：《{_nonempty(c.get('title'))}》{_nonempty(c.get('premise') or c.get('text'))[:180]}")
        sections.append('\n'.join(s4))

    return '\n\n'.join(sections)


def compile_plan_briefing(step_id: str, payload: dict[str, Any]) -> str:
    """Compile Steps 1-4 (`book_outline`, `story_cards`, `volume_outline`, `chapter_card`) into a clear Markdown briefing."""
    sections: list[str] = []
    brief = payload.get('brief') if isinstance(payload.get('brief'), dict) else {}
    proj_ref = payload.get('project_card_reference') if isinstance(payload.get('project_card_reference'), dict) else None
    pb_guidance = _nonempty(payload.get('combo_playbook_guidance'))

    if step_id == 'book_outline':
        s1 = ['## 一、立项核心与已选定方向']
        if txt := _nonempty(brief.get('text')):
            s1.append(f'- 本书构想：{txt[:1200]}')
        if cons := _nonempty(brief.get('constraints')):
            s1.append(f'- 作者硬约束：{cons[:600]}')
        if ad := _nonempty(payload.get('approved_direction')):
            s1.append(f'- 作者已确认方向原文：\n{ad[:1400]}')
        if isinstance(lc := payload.get('length_context'), dict) and lc.get('available_tiers'):
            tiers = ' / '.join(f"{int(t['target_words']) // 10000}万字" for t in lc['available_tiers'] if isinstance(t, dict) and t.get('target_words'))
            s1.append(f'- 可选篇幅档位（供 length_plan 选定一档）：{tiers}')
            if rec := lc.get('reference_recommendation'):
                s1.append(f'- 参考篇幅建议：{_format_value(rec, 200)}')
        sections.append('\n'.join(s1))
        if pb_guidance:
            sections.append(pb_guidance)

        if proj_prose := format_project_card_prose(proj_ref):
            sections.append('## 二、本书项目卡与类型概念知识\n' + proj_prose)

        s3 = ['## 三、剧情引擎与创作基座标尺']
        if cs := _render_craft_packet(payload.get('craft_specs_summary')):
            s3.append(cs)
        if cp := _render_craft_packet(payload.get('craft_plot_pacing_spec')):
            s3.append(cp)
        if len(s3) > 1:
            sections.append('\n\n'.join(s3))

        ref_lines = _render_reference_block(payload)
        if ref_lines:
            sections.append('## 四、本步按需参考资料\n' + '\n'.join(ref_lines))
        return '\n\n'.join(sections)

    if step_id == 'story_cards':
        s1 = ['## 一、书纲建卡指令摘要（请据此落盘世界规则卡与人物卡）']
        s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards'))
        if cons := _nonempty(brief.get('constraints')):
            s1.append(f'- 作者硬约束：{cons[:600]}')
        sections.append('\n'.join(s1))
        if pb_guidance:
            sections.append(pb_guidance)

        if proj_prose := format_project_card_prose(proj_ref):
            sections.append('## 二、项目卡与类型概念知识（公域角色与道具概念参考）\n' + proj_prose)

        s3 = ['## 三、世界规则、人物群像与关系张力基座']
        for k in ('craft_world_spec', 'craft_cast_spec', 'craft_relations_spec'):
            if blk := _render_craft_packet(payload.get(k)):
                s3.append(blk)
        if len(s3) > 1:
            sections.append('\n\n'.join(s3))

        atlas_refs = payload.get('character_atlas_references') if isinstance(payload.get('character_atlas_references'), list) else []
        if atlas_refs:
            s_atlas = ['## 三（续）、分题材人物图鉴与位阶态度关系链设计参考（按需借用，避免脸谱化）']
            for a in atlas_refs[:4]:
                if not isinstance(a, dict) or not a.get('title'):
                    continue
                s_atlas.append(
                    f"- 【{a.get('role_function_name', a.get('role_function', ''))}】{a['title']}（自身位阶:{a.get('self_tier', '')}）\n"
                    f"  对上:{str(a.get('vs_superior') or '')[:90]}｜对平:{str(a.get('vs_peer') or '')[:90]}｜对下:{str(a.get('vs_subordinate') or '')[:90]}\n"
                    f"  依仗根源:{str(a.get('leverage_root') or '')[:100]}；态度反转动作:{str(a.get('shift_trigger_and_action') or '')[:110]}"
                )
            sections.append('\n'.join(s_atlas))

        existing = payload.get('existing_cards') if isinstance(payload.get('existing_cards'), list) else []
        non_plot = [c for c in existing if isinstance(c, dict) and c.get('kind') in ('world', 'character')]
        if non_plot:
            s4 = ['## 四、已有设定卡（避免重复或冲突）']
            for c in non_plot[:12]:
                b = c.get('body') if isinstance(c.get('body'), dict) else {}
                b_with_id = {'id': c.get('card_id'), **b}
                s4.append(_render_world_card(b_with_id, compact=True) if c['kind'] == 'world' else _render_character_card(b_with_id, mode='roster'))
            sections.append('\n'.join(s4))

        ref_lines = _render_reference_block(payload)
        if ref_lines:
            sections.append('## 五、本步按需参考资料\n' + '\n'.join(ref_lines))
        return '\n\n'.join(sections)

    if step_id == 'volume_outline':
        vidx = payload.get('volume_index', 1)
        s1 = [f'## 一、第 {vidx} 卷规划任务与全书主线承诺']
        s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='volume'))
        sections.append('\n'.join(s1))
        if pb_guidance:
            sections.append(pb_guidance)

        s2 = ['## 二、已定稿世界规则与人物动力棋盘']
        for w in (payload.get('world_cards') or ())[:10]:
            if isinstance(w, dict):
                s2.append(_render_world_card(w, compact=True))
        for c in (payload.get('character_cards') or ())[:16]:
            if isinstance(c, dict):
                s2.append(_render_character_card(c, mode='roster'))
        if len(s2) > 1:
            sections.append('\n'.join(s2))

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
        s1 = [f'## 一、第 {ch_idx} 章定位与卷节奏坐标']
        if wh := _nonempty(payload.get('target_words_hint')):
            s1.append(f'- 本章参考篇幅：{wh}')
        if isinstance(vb := payload.get('volume_outline'), dict) and vb:
            vtitle = _nonempty(vb.get('title'))
            if vtitle:
                s1.append(f'- 所属分卷：{vtitle}')
            for k, lbl in (('opening_situation', '卷起点局面'), ('goal', '本卷核心目标'),
                           ('turn', '本卷关键转折'), ('ending_shift', '卷末抵达变化'),
                           ('chapter_outline_summary', '分章脉络'), ('text', '卷纲正文')):
                if val := _nonempty(vb.get(k)):
                    s1.append(f'- {lbl}：{val[:360]}')
            if isinstance(rm := vb.get('chapter_roadmap'), list) and rm:
                s1.append('- 卷内章节路线：' + ' → '.join(str(x).strip()[:90] for x in rm[:6] if str(x).strip()))
        if isinstance(pw := payload.get('volume_pacing_window'), dict) and pw:
            s1.append('- 本卷节奏表窗口（严格对齐本章坐标）：')
            for slot_key, slot_lbl in (('previous', '前一拍'), ('current', '【本章当前定位】'), ('next', '下一拍衔接')):
                for row in (pw.get(slot_key) or ())[:2]:
                    if isinstance(row, dict):
                        s1.append(
                            f"  · {slot_lbl} {row.get('chapter_range', '')}｜张力:{row.get('tension_level', '')}"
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
                f"{lbl}:{_nonempty(bo.get(k))[:120]}"
                for k, lbl in (('protagonist_want', '主角诉求'), ('conflict', '主冲突'), ('ending_direction', '终局方向'))
                if _nonempty(bo.get(k))
            ))
        sections.append('\n'.join(s1))
        if pb_guidance:
            sections.append(pb_guidance)

        # Section 2: Continuity (previous chapters + volume summaries + prose tail)
        s2 = ['## 二、紧邻前章承接与前文尾段']
        for vs in (payload.get('volume_summaries') or ())[:4]:
            if isinstance(vs, dict):
                s2.append(f"- 前卷摘要 第{vs.get('volume_index')}卷《{vs.get('title', '')}》：{_nonempty(vs.get('summary'))[:240]}")
        for pc in (payload.get('previous_chapters') or ())[-3:]:
            if isinstance(pc, dict):
                s2.append(
                    f"- 前章「{_nonempty(pc.get('title') or pc.get('id'))}」："
                    + _nonempty(pc.get('chapter_synopsis') or pc.get('consequence') or pc.get('core_event') or pc.get('text'))[:240]
                )
        if tail := _nonempty(payload.get('previous_prose_tail')):
            s2.append(f'- 上章定稿尾段（本章动作与氛围直接顺接）：\n{tail[-700:]}')
        if len(s2) > 1:
            sections.append('\n'.join(s2))

        # Section 3: Confirmed facts vs unconfirmed beliefs + fact ledger + active promises
        s3 = ['## 三、已确认事实、未证实猜疑与未回收伏笔（防穿帮红线）']
        facts = payload.get('accepted_facts') if isinstance(payload.get('accepted_facts'), list) else []
        confirmed_f, belief_f, plan_f = [], [], []
        for f in facts[:36]:
            if not isinstance(f, dict):
                continue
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
            s3.append('- 设定术语与硬数字台账（严禁现场篡改）：')
            for ln in fl['lines'][:10]:
                s3.append(f'  · {_nonempty(ln)[:200]}')
        for pr in (payload.get('active_promises') or ())[:10]:
            if isinstance(pr, dict):
                s3.append(
                    f"- 未回收伏笔「{_nonempty(pr.get('title') or pr.get('id'))}」："
                    f"已埋:{_nonempty(pr.get('setup'))[:110]}｜待兑:{_nonempty(pr.get('payoff'))[:110]}"
                    + (f"｜预期:{pr['due']}" if pr.get('due') else '')
                )
        if len(s3) > 1:
            sections.append('\n'.join(s3))

        # Section 4: Available characters + appearance recency + active arcs + world cards
        s4 = ['## 四、本章可用人物、出场频次与世界硬规则']
        recency_map = {
            r['id']: r for r in (payload.get('cast_appearance_recency') or ())
            if isinstance(r, dict) and r.get('id')
        }
        arc_map = {
            a['id']: a for a in (payload.get('active_character_arcs') or ())
            if isinstance(a, dict) and a.get('id')
        }
        for c in (payload.get('character_cards') or ())[:16]:
            if not isinstance(c, dict):
                continue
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
            rendered = _render_character_card(c, mode='full')
            if extra_notes:
                rendered += '\n  [动态状态] ' + '；'.join(extra_notes)
            s4.append(rendered)
        for w in (payload.get('world_cards') or ())[:10]:
            if isinstance(w, dict):
                s4.append(_render_world_card(w, compact=False))
        sections.append('\n'.join(s4))

        # Section 5: Pacing & world cost gate specs
        s5 = ['## 五、本章节奏标尺、世界代价门槛与信号边界']
        for k in ('craft_pacing_spec', 'craft_world_gate_spec'):
            if blk := _render_craft_packet(payload.get(k)):
                s5.append(blk)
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
    paras = [p.strip() for p in re.split(r'\n\s*\n|\n', (prose or '').strip()) if p.strip()]
    if not paras:
        return (prose or '').strip()
    if numbered:
        return '\n\n'.join(f'[P{idx}] {p}' for idx, p in enumerate(paras))
    return '\n\n'.join(paras)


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
    items = package.get('items') if isinstance(package, dict) else ()
    scene_data: dict[str, Any] | None = None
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
    bench_lines: list[str] = []
    if scene_data:
        if title := _nonempty(scene_data.get('title')):
            bench_lines.append(f'- 本场标题：{title}')
        if pov := _nonempty(scene_data.get('pov') or pov_holder):
            bench_lines.append(f'- 视角人物（POV）：{pov}')
        for k, lbl in (
            ('goal', '本场目标'), ('conflict', '核心冲突'), ('choice', '关键选择与代价'),
            ('planned_result', '预期后果'), ('chapter_synopsis', '本章梗概'),
            ('chapter_payoff', '本章爽点落点'), ('reader_gains', '读者收获'), ('chapter_hook', '章尾追读钩子'),
            ('emotional_arc', '情绪走向'), ('arc_beat', '核心弧光落点'),
            ('allowed_disclosure', '允许披露与知情边界'),
            ('disclosure_order', '信息逐层释放与悬置顺序'),
            ('spatial_anchor', '空间站位与感知边界'),
        ):
            if val := _nonempty(scene_data.get(k)):
                bench_lines.append(f'- {lbl}：{val[:260]}')
        if isinstance(scene_data.get('character_initial_moods'), dict) and scene_data['character_initial_moods']:
            mood_parts = [
                f'{str(actor).strip()}={str(mood).strip()[:80]}'
                for actor, mood in scene_data['character_initial_moods'].items()
                if str(actor or '').strip() and str(mood or '').strip()
            ]
            if mood_parts:
                bench_lines.append('- 人物本场入场初始心情：' + '；'.join(mood_parts))
    if brief_data and _nonempty(brief_data.get('constraints')):
        bench_lines.append(f"- 作者硬约束：{_nonempty(brief_data['constraints'])[:320]}")
    for cid, tb in taboo_cards[:4]:
        bench_lines.append(f"- 本书禁忌：{_format_value(tb.get('rules') or tb.get('text') or tb, 180)}")
    if proj_ref:
        bench_lines.append(format_project_card_prose(proj_ref, include_instruction=False))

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
    for cid, body in char_cards[:10]:
        cast_world_lines.append(_render_character_card({'id': cid, **body}, mode='roster'))
    for cid, body in world_cards[:6]:
        cast_world_lines.append(_render_world_card({'id': cid, **body}, compact=True))
    if prev_prose:
        cast_world_lines.append(f'- 紧邻前文尾段：\n{prev_prose[-500:]}')

    sections: list[str] = []
    if purpose == 'revise':
        s_rev = ['## 一、本次修订指令（请逐条落实，其余无问题段落尽量保持流畅与原意）']
        if isinstance(review, dict):
            if notes := _nonempty(review.get('notes')):
                s_rev.append(f'- 审稿修改意见：{notes}')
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

        s_bench = ['## 二、本场必须守住的目标、设定与语感红线']
        s_bench.extend(bench_lines)
        s_bench.extend(cast_world_lines)
        if voice_data:
            vname = _nonempty(voice_data.get('voice_name'))
            rls = [str(x).strip() for x in (voice_data.get('drift_redlines') or ())[:4] if str(x).strip()]
            s_bench.append(f'- 语感规范（{vname}）：' + ('；'.join(rls) if rls else _format_value(voice_data.get('six_dimensions'), 220)))
        if scene_beat and _nonempty(scene_beat.get('beat_hint')):
            s_bench.append(f"- 本场节拍提示：{_nonempty(scene_beat['beat_hint'])}")
        sections.append('\n'.join(s_bench))

        sections.append(
            '## 三、待修订旧稿（请在保留自然小说语流的基础上直接输出完整修订正文）\n\n'
            + _format_numbered_paragraphs(draft_text, numbered=False)
        )
        return '\n\n'.join(sections)

    # purpose == 'review'
    sections.append('## 一、本场核验基准（章节卡目标与硬约束）\n' + ('\n'.join(bench_lines) or '- 按现有上下文核验。'))
    if cast_world_lines:
        sections.append('## 二、POV 知情边界、出场人物与世界规则\n' + '\n'.join(cast_world_lines))
    sections.append(
        '## 三、待审正文（已按 0 基自然段编号 `[P0]`、`[P1]`…，如需局部修订请在 `target_paragraphs` 中填入对应编号）\n\n'
        + _format_numbered_paragraphs(draft_text, numbered=True)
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
        sections.append('## 四、补充机检与合同核查项\n' + '\n'.join(extra_lines))
    return '\n\n'.join(sections)
