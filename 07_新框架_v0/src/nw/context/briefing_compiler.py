"""Zero-token deterministic 5-section Natural-Language Writer Briefing Compiler.

Compiles the frozen structured `StoryProvider` context package (plus optional tiered
long-term memory layers) into a clean, zero-JSON-jargon Chinese writing briefing for
Step 15 drafting:
  1. 本场硬约束与眼前处境
  2. 此人此刻所知与认知边界
  3. 本场出场人物与世界规则印象
  4. 本书语感规范与本场微对照
  5. 前文紧邻承接与近期脉络

Internal audit manifests (`input_manifests`) continue to freeze the exact structured
JSON package & SHA256; real writer LLMs receive distraction-free natural Chinese prose
with 0 extra LLM calls and 0 secondary summarization hallucination.
"""
from __future__ import annotations

import json
from typing import Any


def _safe_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return text


def _format_value(value: Any, max_len: int = 180) -> str:
    if value is None:
        return ''
    if isinstance(value, bool):
        return '是' if value else '否'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.strip()[:max_len]
    if isinstance(value, list):
        parts = [_format_value(v, 60) for v in value[:6] if v is not None]
        return '、'.join(p for p in parts if p)[:max_len]
    if isinstance(value, dict):
        if 'identity' in value:
            ident = value.get('identity') or '已解除'
            perms = _format_value(value.get('permissions') or [], 80)
            return f'{ident}' + (f'（权限/后果：{perms}）' if perms else '')
        parts = [f'{k}:{_format_value(v, 50)}' for k, v in list(value.items())[:5]
                 if k not in ('card_id', 'version', 'sha256', 'decision_id', 'source_refs') and v not in (None, '', [], {})]
        return '；'.join(parts)[:max_len]
    return str(value)[:max_len]


def _human_entity_label(entity_id: str, name_map: dict[str, str]) -> str:
    return name_map.get(entity_id, entity_id)


def should_use_natural_briefing(provider_name: str, config: Any | None = None, *, store: Any | None = None) -> bool:
    """Enable zero-token natural Chinese briefing for real production LLM providers by default.

    Isolated test doubles (`provider='fake'`, `store.test_mode=True`, or mock `model='test'`)
    continue to receive raw JSON `canonical(work.package)` unless explicitly opted in via
    `config.natural_briefing = True`.
    """
    explicit = getattr(config, 'natural_briefing', None) if config is not None else None
    if explicit is True:
        return True
    if explicit is False:
        return False
    if str(provider_name or '').strip().lower() == 'fake':
        return False
    if store is not None and bool(getattr(store, 'test_mode', False)):
        return False
    model_name = str(getattr(config, 'model', '') or '').strip().lower()
    if model_name == 'test':
        return False
    return True


def compile_writer_briefing(
    package: dict[str, Any],
    *,
    memory_layers: dict[str, Any] | None = None,
    char_limit: int | None = None,
) -> str:
    """Deterministically compile a frozen StoryProvider package into a 5-section Chinese briefing."""
    items = package.get('items') if isinstance(package, dict) else ()
    if not isinstance(items, list):
        items = []

    brief_data: dict[str, Any] | None = None
    project_card_data: dict[str, Any] | None = None
    scene_data: dict[str, Any] | None = None
    length_data: dict[str, Any] | None = None
    situation_data: dict[str, Any] | None = None
    combo_playbook_data: dict[str, Any] | None = None
    voice_data: dict[str, Any] | None = None
    expression_craft_cards: list[dict[str, Any]] = []
    attitude_matrix_cards: list[dict[str, Any]] = []
    scene_beat_data: dict[str, Any] | None = None
    style_ref_data: dict[str, Any] | None = None
    calibration_anchor_data: dict[str, Any] | None = None
    fact_ledger_data: dict[str, Any] | None = None
    author_memory_data: dict[str, Any] | None = None
    verified_excerpts_data: dict[str, Any] | None = None
    previous_prose = ''
    pov_holder = ''
    pov_facts: list[dict[str, Any]] = []
    reader_facts: list[dict[str, Any]] = []
    prior_evidence: list[dict[str, Any]] = []
    char_cards: list[tuple[str, dict[str, Any]]] = []
    world_cards: list[tuple[str, dict[str, Any]]] = []
    taboo_cards: list[tuple[str, dict[str, Any]]] = []
    other_cards: list[tuple[str, dict[str, Any]]] = []
    kb_references: list[dict[str, Any]] = []
    material_checks: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []
    tiered_memory_data: dict[str, Any] | None = dict(memory_layers) if isinstance(memory_layers, dict) else None

    name_map: dict[str, str] = {}

    for item in items:
        if not isinstance(item, dict):
            continue
        src = str(item.get('source') or '')
        raw_text = str(item.get('text') or '')
        parsed = _safe_json(raw_text)
        if src == 'brief' and isinstance(parsed, dict):
            brief_data = parsed
        elif src == 'project_card_reference' and isinstance(parsed, dict):
            project_card_data = parsed
        elif src.startswith('scene:') and isinstance(parsed, dict):
            scene_data = parsed
        elif src == 'chapter:length' and isinstance(parsed, dict):
            length_data = parsed
        elif src.startswith('situation:') and isinstance(parsed, dict):
            situation_data = parsed
        elif src == 'combo-playbook' and isinstance(parsed, dict):
            combo_playbook_data = parsed
        elif src == 'voice-spec' and isinstance(parsed, dict):
            voice_data = parsed
        elif src == 'expression-craft' and isinstance(parsed, list):
            expression_craft_cards = [row for row in parsed if isinstance(row, dict)]
        elif src == 'attitude-matrix' and isinstance(parsed, list):
            attitude_matrix_cards = [row for row in parsed if isinstance(row, dict)]
        elif src == 'scene-beat' and isinstance(parsed, dict):
            scene_beat_data = parsed
        elif src == 'style-reference' and isinstance(parsed, dict):
            style_ref_data = parsed
        elif src == 'calibration-anchor' and isinstance(parsed, dict):
            calibration_anchor_data = parsed
        elif src == 'fact-ledger' and isinstance(parsed, dict):
            fact_ledger_data = parsed
        elif src == 'author-memory' and isinstance(parsed, dict):
            author_memory_data = parsed
        elif src == 'verified-excerpts' and isinstance(parsed, dict):
            verified_excerpts_data = parsed
        elif src.startswith('previous:'):
            previous_prose = raw_text.strip()
        elif src.startswith('pov:'):
            pov_holder = src[4:]
            if isinstance(parsed, list):
                pov_facts = [row for row in parsed if isinstance(row, dict)]
        elif src == 'reader' and isinstance(parsed, list):
            reader_facts = [row for row in parsed if isinstance(row, dict)]
        elif src == 'prior-evidence' and isinstance(parsed, list):
            prior_evidence = [row for row in parsed if isinstance(row, dict)]
        elif src == 'memory-layers' and isinstance(parsed, dict):
            tiered_memory_data = parsed
        elif src.startswith('card:') and isinstance(parsed, dict):
            cid = src[5:]
            nm = str(parsed.get('name') or parsed.get('title') or '').strip()
            if nm:
                name_map[cid] = nm
            if 'name' in parsed or 'role' in parsed or 'voice' in parsed or 'casting' in parsed:
                char_cards.append((cid, parsed))
            elif 'taboo' in cid.lower() or 'forbidden' in parsed or 'prohibitions' in parsed:
                taboo_cards.append((cid, parsed))
            elif (item.get('reason') == '本场确认世界设定' or 'rule' in parsed or 'rules' in parsed
                  or 'limits' in parsed or 'setting' in parsed or 'premise' in parsed or 'world' in cid.lower()):
                world_cards.append((cid, parsed))
            else:
                other_cards.append((cid, parsed))
        elif src == 'kb-references' and isinstance(parsed, list):
            kb_references = [row for row in parsed if isinstance(row, dict)]
        elif src.startswith('material:') and isinstance(parsed, dict):
            material_checks.append(parsed)
        elif src.startswith('rule:') and isinstance(parsed, dict):
            rules.append(parsed)

    pov_name = _human_entity_label(pov_holder, name_map) if pov_holder else '当前视角人物'

    # ── Section 1: 本场硬约束与眼前处境 ──
    s1: list[str] = ['## 一、本场硬约束与眼前处境']
    if scene_data:
        title = str(scene_data.get('title') or '').strip()
        if title:
            s1.append(f'- 本场标题：{title}')
        s1.append(f'- 叙述视角（POV）：{pov_name}' + (f'（{scene_data["narrative_person"]}）' if scene_data.get('narrative_person') else ''))
        for key, label in (
            ('function', '本场在章内定位'),
            ('time_and_span', '故事时间与跨度'),
            ('location', '场景地点'),
            ('spatial_anchor', '空间站位、遮挡与感官感知边界'),
            ('entering_state', '开场承接与转场锚点'),
            ('goal', '本场目标'),
            ('conflict', '核心阻力与冲突'),
            ('choice', '关键抉择与代价'),
            ('planned_result', '预期推进后果'),
            ('chapter_synopsis', '本章模糊剧情梗概'),
            ('chapter_payoff', '本章爽点与看点兑现（务必借对手反应、筹码落袋或局势反转当场演实）'),
            ('reader_gains', '读者本场收获'),
            ('chapter_hook', '章尾追读钩子目标'),
            ('emotional_arc', '本章情绪节奏走向'),
            ('arc_beat', '本章核心人物成长/弧光落点（用旧我对照、更稳/更狠的选择、实打实的新本事或他人态度变化当场演出，禁旁白说教）'),
            ('allowed_disclosure', '允许披露边界'),
            ('disclosure_order', '信息逐层释放与悬置顺序'),
            ('outcome', '本场候选推进落点'),
            ('target_words_hint', '本章参考字数'),
        ):
            val = _format_value(scene_data.get(key), 280)
            if val:
                s1.append(f'- {label}：{val}')
        if isinstance(scene_data.get('plot_beats'), list) and scene_data['plot_beats']:
            s1.append('- 本章细纲推进脉络（只定因果走势，具体动作对白由你落笔发挥）：')
            for b in scene_data['plot_beats'][:6]:
                if str(b or '').strip():
                    s1.append(f'  · {str(b).strip()[:180]}')
        director_parts = [
            f"把「{_format_value(scene_data.get('conflict'), 90)}」当场演透" if scene_data.get('conflict') else '',
            f"落到「{_format_value(scene_data.get('choice'), 90)}」的真实代价上" if scene_data.get('choice') else '',
            f"兑现「{_format_value(scene_data.get('chapter_payoff'), 90)}」的爽点落点" if scene_data.get('chapter_payoff') else '',
            f"情绪按「{_format_value(scene_data.get('emotional_arc'), 70)}」递进" if scene_data.get('emotional_arc') else '',
        ]
        director_cue = '，'.join(p for p in director_parts if p)
        if director_cue:
            s1.append(f'- 本场导演提示：{director_cue}；人物须带着入场初始心情与自身认知入戏，对他人的言行刺激产生即时的情绪波动、活人内心戏与抉择转向，具体动作与对白在现场自然生长，不提前剧透未揭底牌。')
        if isinstance(scene_data.get('character_goals'), dict) and scene_data['character_goals']:
            for actor, goal in scene_data['character_goals'].items():
                s1.append(f'- {_human_entity_label(actor, name_map)}当下意图：{_format_value(goal, 180)}')
        if isinstance(scene_data.get('character_initial_moods'), dict) and scene_data['character_initial_moods']:
            for actor, mood in scene_data['character_initial_moods'].items():
                s1.append(f'- {_human_entity_label(actor, name_map)}本场入场初始心情：{_format_value(mood, 180)}')
        wb = scene_data.get('word_budget') or scene_data.get('scene_length_estimate')
        if isinstance(wb, dict):
            lo, hi = wb.get('min_words'), wb.get('max_words')
            est = wb.get('target_words') or wb.get('estimated_words')
            if lo and hi:
                s1.append(f'- 本场篇幅预算：{lo}–{hi} 字' + (f'（参考 {est} 字）' if est else ''))
            elif est:
                s1.append(f'- 本场建议篇幅：约 {est} 字')
    if length_data:
        fmin, fmax = length_data.get('feasible_min_words'), length_data.get('feasible_max_words')
        if fmin and fmax:
            s1.append(f'- 按本章已写与余场动态换算的可写区间：{fmin}–{fmax} 字' + ('（本场为章末收束场）' if length_data.get('chapter_end') else ''))
    if situation_data:
        for key, label in (
            ('scene_frame', '眼前现场处境'),
            ('entering_state', '开场承接处境'),
            ('immediate_pressure', '当下逼近的压力'),
            ('spotlight_to_expand', '最值得展开的核心场面'),
            ('target_outcome_and_stop', '本场推进落点'),
            ('playable_beats', '自然推进节拍'),
            ('anti_checklist_note', '写前提醒'),
        ):
            if key == 'entering_state' and scene_data and scene_data.get('entering_state'):
                continue
            if key == 'target_outcome_and_stop' and scene_data and scene_data.get('planned_result'):
                continue
            val = _format_value(situation_data.get(key), 240)
            if val:
                s1.append(f'- {label}：{val}')
    if brief_data:
        constraints = str(brief_data.get('constraints') or '').strip()
        if constraints:
            s1.append(f'- 作者硬约束：{constraints[:360]}')
    for cid, body in taboo_cards:
        txt = _format_value(body.get('rules') or body.get('prohibitions') or body.get('text') or body, 220)
        if txt:
            s1.append(f'- 本书禁忌：{txt}')

    # ── Section 2: 此人此刻所知与认知边界 ──
    s2: list[str] = ['## 二、此人此刻所知与认知边界']
    known_facts = [f for f in pov_facts if f.get('claim') == 'fact']
    beliefs = [f for f in pov_facts if f.get('claim') in ('belief', 'suspicion')]
    plans = [f for f in pov_facts if f.get('claim') in ('plan', 'utterance')]
    if known_facts:
        s2.append(f'- {pov_name}此刻确知事实：')
        for f in known_facts[:18]:
            ent = _human_entity_label(str(f.get('entity_id') or ''), name_map)
            pred = str(f.get('predicate') or '').replace('identity_status:', '身份:')
            s2.append(f'  · {ent} · {pred} = {_format_value(f.get("value"), 140)}')
    if beliefs:
        s2.append(f'- {pov_name}当前的判断与猜疑（可能有误，写作时不可当既定真相写死）：')
        for f in beliefs[:10]:
            ent = _human_entity_label(str(f.get('entity_id') or ''), name_map)
            tag = '怀疑' if f.get('claim') == 'suspicion' else '误信/认为'
            s2.append(f'  · [{tag}] {ent} · {f.get("predicate")} → {_format_value(f.get("value"), 140)}')
    if plans:
        s2.append(f'- {pov_name}近期计划或已说出口的话：')
        for f in plans[:8]:
            ent = _human_entity_label(str(f.get('entity_id') or ''), name_map)
            s2.append(f'  · {ent} · {f.get("predicate")} → {_format_value(f.get("value"), 140)}')
    if reader_facts:
        s2.append('- 读者此前也已得知（无需重复科普，自然承接即可）：')
        for f in reader_facts[:10]:
            ent = _human_entity_label(str(f.get('entity_id') or ''), name_map)
            s2.append(f'  · {ent} · {f.get("predicate")} = {_format_value(f.get("value"), 120)}')
    if fact_ledger_data and fact_ledger_data.get('lines'):
        s2.append('- 设定名词与硬数字事实词典（先登记后引用，严禁现场改数或提前剧透）：')
        for fln in (fact_ledger_data.get('lines') or ())[:12]:
            if str(fln or '').strip():
                s2.append(f'  · {str(fln).strip()[:220]}')
    if len(s2) == 1:
        s2.append(f'- 本场严格坚守 {pov_name} 当前视角可见范围，不越界写出他尚未获知的幕后真相。')

    # ── Section 3: 本场出场人物与世界规则 ──
    s3: list[str] = ['## 三、本场出场人物与世界规则']
    scene_init_moods = (
        scene_data.get('character_initial_moods')
        if isinstance(scene_data, dict) and isinstance(scene_data.get('character_initial_moods'), dict)
        else {}
    )
    for cid, body in char_cards[:12]:
        nm = str(body.get('name') or cid)
        role = str(body.get('role') or '').strip()
        line = f'- 人物「{nm}」' + (f'（{role}）' if role else '')
        details = []
        init_mood_val = _format_value(scene_init_moods.get(cid) or scene_init_moods.get(nm), 140)
        if init_mood_val:
            details.append(f'本场入场初始心情：{init_mood_val}')
        for field, lbl in (
            ('identity_and_appearance', '身份与外貌'),
            ('public_persona', '外在人设'),
            ('appellations', '称呼体系与场合落差'),
            ('want', '欲望'),
            ('fear_and_bottom_line', '软肋与底线'),
            ('personality', '性格特点'),
            ('emotional_traits', '情绪特点与应激反应'),
            ('decision_and_bias', '认知偏差与决策风格'),
            ('moral_stance', '道德立场与破戒条件'),
            ('physical_state', '身体与精力状态'),
            ('world_binding', '世界观绑定'),
            ('story_function', '剧情功能'),
            ('situation', '当前处境'),
            ('current_state', '当前状态'),
            ('current_mood', '当前心情/情绪余波'),
            ('speech_and_habits', '说话腔调与处事习惯'),
            ('voice', '声线口吻'),
            ('memory_anchor', '核心辨识与内外反差'),
            ('ooc_redline', '绝不OOC红线'),
            ('ability_limits', '能力与权限限制'),
            ('golden_finger', '金手指与硬限制'),
            ('knowledge_scope', '知情范围'),
            ('arc_start', '弧光起点'),
            ('arc_direction', '可能走向'),
        ):
            if field == 'voice' and body.get('speech_and_habits'):
                continue
            val = _format_value(body.get(field), 140)
            if field == 'current_mood' and val and val == init_mood_val:
                continue
            if val:
                details.append(f'{lbl}：{val}')
        if details:
            line += '：' + '；'.join(details)
        s3.append(line)
        if text := _format_value(body.get('text'), 900):
            s3.append('  · 人物设定：' + text)
        arcs = body.get('arc_milestones')
        if isinstance(arcs, list) and arcs:
            arc_lbl = {'positive': '正向成长弧', 'negative': '负向堕落弧', 'flat': '平坦坚守弧'}.get(str(body.get('arc_type') or ''), '')
            prefix = f'[{arc_lbl}] ' if arc_lbl else ''
            done_arcs = [a for a in arcs if isinstance(a, dict) and a.get('status') == 'done']
            if done_arcs:
                done_txt = ' → '.join(
                    f"{a.get('stage', '')}" + (f"(第{a['chapter']}章)" if a.get('chapter') else '')
                    for a in done_arcs[-2:]
                )
                s3.append(f"  · 已跨过成长里程碑（可作旧我 vs 新我对照）：{done_txt}")
            active_arc = next((a for a in arcs if isinstance(a, dict) and a.get('status') == 'active'), None)
            if active_arc is None:
                active_arc = next((a for a in arcs if isinstance(a, dict) and a.get('status') != 'done'), None)
            if active_arc:
                trig = f"（触发：{active_arc['trigger']}）" if active_arc.get('trigger') else ''
                s3.append(f"  · 当前弧光阶段：{prefix}{active_arc.get('stage', '')}{trig}")
        rels = body.get('asymmetric_relations')
        if isinstance(rels, list) and rels:
            for rel in rels[:6]:
                if not isinstance(rel, dict):
                    continue
                target = str(rel.get('target_name') or rel.get('target_id') or '').strip()
                if not target:
                    continue
                rel_parts = [
                    f'眼中位阶:{rel["perceived_tier"]}' if rel.get('perceived_tier') else '',
                    f'表面态度:{rel["surface_attitude"]}' if rel.get('surface_attitude') else '',
                    f'背地态度:{rel["true_attitude"]}' if rel.get('true_attitude') else '',
                    f'态度:{rel["attitude"]}' if (rel.get('attitude') and rel.get('attitude') != rel.get('surface_attitude')) else '',
                    f'信任:{rel["trust"]}' if rel.get('trust') else '',
                    f'实证往事:{rel["shared_history"]}' if rel.get('shared_history') else '',
                    f'对其认知:{rel["knows_about_target"]}' if rel.get('knows_about_target') else '',
                ]
                rel_txt = '，'.join(p for p in rel_parts if p)
                if rel_txt:
                    s3.append(f'  · 对「{target}」单向认知：{rel_txt}')
    for cid, body in world_cards[:6]:
        title = str(body.get('name') or body.get('title') or '世界规则')
        wparts = []
        for field, lbl in (
            ('rule', '规则'),
            ('limits', '限制'),
            ('locations', '地点'),
            ('resources', '资源'),
            ('permissions', '权限'),
            ('factions_and_hierarchy', '势力与阶层'),
            ('time_and_terminology', '时代历法与术语'),
            ('structural_tension', '结构性矛盾'),
        ):
            val = _format_value(body.get(field), 160)
            if val:
                wparts.append(f'{lbl}：{val}')
        if text := _format_value(body.get('text'), 700):
            wparts.append(text)
        summary = '；'.join(wparts) if wparts else _format_value(body.get('rules') or body.get('summary') or body.get('setting') or body, 220)
        if summary:
            s3.append(f'- 世界卡「{title}」：{summary}')
    for cid, body in other_cards[:4]:
        title = str(body.get('name') or body.get('title') or '')
        summary = _format_value(body, 160)
        if summary:
            s3.append(f'- 补充设定{("「" + title + "」") if title else ""}：{summary}')

    # ── Section 4: 本产品专属模板与本书语感规范 ──
    s4: list[str] = ['## 四、本书语感规范与本场微对照']
    if combo_playbook_data and str(combo_playbook_data.get('guidance') or '').strip():
        s4.append(str(combo_playbook_data['guidance']).strip())
    if voice_data:
        vname = str(voice_data.get('voice_name') or voice_data.get('base_voice_name') or '').strip()
        if vname:
            s4.append(f'- 本书语感基座：{vname}')
        dims = voice_data.get('six_dimensions') or voice_data.get('dimensions')
        if isinstance(dims, dict):
            dim_labels = {
                'register': '语体用词', 'cadence': '句式呼吸', 'psychic_distance': '内心距离',
                'dialogue_texture': '对白质地', 'imagery_budget': '意象克制', 'pacing_payoff': '节奏落点',
            }
            for dk, dv in dims.items():
                if dv:
                    s4.append(f'  · {dim_labels.get(dk, dk)}：{str(dv).strip()[:160]}')
        for red in (voice_data.get('drift_redlines') or ())[:8]:
            if red:
                s4.append(f'  · 防漂移红线：{str(red).strip()[:160]}')
        contrasts_list = list(voice_data.get('micro_contrasts') or ())
        if not contrasts_list and isinstance(voice_data.get('scene_micro_contrast'), dict):
            contrasts_list = [voice_data['scene_micro_contrast']]
        for contrast in contrasts_list[:2]:
            if not isinstance(contrast, dict):
                continue
            bad = str(contrast.get('avoid_ai') or contrast.get('bad_ai') or '').strip()
            good = str(contrast.get('target_voice') or '').strip()
            if bad or good:
                lbl = contrast.get('label') or '本场正反微对照'
                src_tag = '（作者亲改示范）' if contrast.get('source') == 'author_edit' else ''
                s4.append(f'- {lbl}{src_tag}：')
                if bad:
                    s4.append(f'  ❌ 避免写法：{bad[:200]}')
                if good:
                    s4.append(f'  ✅ 目标语感：{good[:200]}')
                if contrast.get('why'):
                    s4.append(f'  💡 要领：{str(contrast["why"]).strip()[:140]}')
        notes = voice_data.get('author_voice_notes') or voice_data.get('custom_notes')
        if notes:
            s4.append(f'- 作者语感补充：{str(notes).strip()[:200]}')
    if expression_craft_cards:
        s4.append('- 本场精选灵动用词与表达技巧包（按题材、出场人物身份地位与本场冲突精选；只学遣词力度、动作切口与反差手法，严禁照搬示例原句）：')
        for ec in expression_craft_cards[:3]:
            cat_name = str(ec.get('category_name') or ec.get('category') or '表达技巧').strip()
            ttl = str(ec.get('title') or '').strip()
            ptags = '、'.join(str(x) for x in (ec.get('persona_tags') or ())[:3] if str(x).strip())
            head = f'  · 【{cat_name}｜{ttl}】' + (f'（适用：{ptags}）' if ptags else '')
            s4.append(head)
            if ec.get('before_ai'):
                s4.append(f"    ❌ 原本平庸写法：{str(ec['before_ai']).strip()[:180]}")
            if ec.get('after_craft'):
                s4.append(f"    ✅ 灵动巧妙写法：{str(ec['after_craft']).strip()[:220]}")
            if ec.get('why_better'):
                s4.append(f"    💡 巧处：{str(ec['why_better']).strip()[:150]}")
    if attitude_matrix_cards:
        s4.append('- 本场精准角色态度表达组合（态度严格由各角色自身认知位阶触发；主角变强后不知情者仍维持旧轻蔑，亲历者则借具体物理动作外化态度骤转）：')
        for ac in attitude_matrix_cards[:3]:
            s4.append(f"  · 【{ac.get('name', '')}】（认知触发：{str(ac.get('trigger_cognition') or '')[:90]}）")
            if ac.get('dialogue_channel'):
                s4.append(f"    语言：{str(ac['dialogue_channel'])[:120]}")
            if ac.get('action_channel'):
                s4.append(f"    动作/距离：{str(ac['action_channel'])[:140]}")
            if ac.get('behavior_channel'):
                s4.append(f"    行为：{str(ac['behavior_channel'])[:120]}")
            if ac.get('inner_channel'):
                s4.append(f"    内心/破绽：{str(ac['inner_channel'])[:120]}")
    if scene_beat_data:
        for k, lbl in (
            ('beat_hint', '本场节拍与收束提示'),
            ('pacing_hint', '本场节拍提示'),
            ('hook_hint', '本场收束与钩子提示'),
            ('aftermath_hint', '承上启下提醒'),
            ('beat_summary', '节拍要点'),
        ):
            if scene_beat_data.get(k):
                s4.append(f'- {lbl}：{str(scene_beat_data[k]).strip()[:180]}')
    if author_memory_data and author_memory_data.get('lines'):
        s4.append('- 作者显式创作偏好（2KB 预算内最高优先级规则）：')
        for ln in (author_memory_data.get('lines') or ())[:16]:
            cleaned_ln = str(ln or '').strip()
            if cleaned_ln:
                s4.append(f'  {cleaned_ln}')
        if author_memory_data.get('omission_notice'):
            s4.append(f'  （注：{str(author_memory_data["omission_notice"]).strip()[:240]}）')

    # ── Section 5: 前文紧邻承接与近期脉络（摘要与绑定演出要求；实文语态锚定置放第六节末尾） ──
    s5: list[str] = ['## 五、前文紧邻承接与近期脉络']
    if tiered_memory_data:
        rec_sum = tiered_memory_data.get('recent_chapter_summaries') or []
        if rec_sum:
            s5.append('- 近章剧情脉络（工作记忆）：')
            for row in rec_sum[:3]:
                s5.append(f'  · 第{row.get("chapter_index")}章：{str(row.get("summary") or "").strip()[:200]}')
        vol_sum = tiered_memory_data.get('volume_summaries') or []
        if vol_sum:
            s5.append('- 前卷脉络压缩（情节记忆）：')
            for row in vol_sum[:4]:
                s5.append(f'  · 第{row.get("volume_index")}卷《{row.get("title") or ""}》：{str(row.get("summary") or "").strip()[:240]}')
        archived_count = int(tiered_memory_data.get('omitted_distant_facts_count') or 0)
        if archived_count > 0:
            s5.append(f'- （其余 {archived_count} 条与本场无直接交集的远期背景事实已折叠存档，不影响本场冲突）')
    if prior_evidence:
        quotes = [
            str(sp.get('quote') or '').strip()
            for row in prior_evidence[:6]
            for sp in (row.get('spans') or ())
            if isinstance(sp, dict) and sp.get('quote')
        ]
        if quotes:
            s5.append('- 前文支撑本场人物认知的关键原文片段：')
            for q in quotes[:4]:
                s5.append(f'  · “{q[:160]}”')
    if kb_references:
        s5.append('- 按需参考资料（动作/对白/句式/情绪/节奏与范例，自由取用，无需回执）：')
        for ref in kb_references[:5]:
            key = str(ref.get('key') or '').strip()
            ex = str(ref.get('excerpt') or '').strip()
            if ex:
                s5.append(f'  · {("【" + key + "】") if key else ""}{ex[:260]}')
    s5.append('- 写中按需查库提示：如落笔时需要补充技法或范例，可发 {"kb_query": "关键词", "category": "action|dialogue|emotion|pacing|description"}（分别对应 05_写正文 下的动作/对白/情绪/节奏/感官 5 类功能文件，最多 3 次，无需回执）。')
    if rules:
        s5.append('- 本场适用的写法检验要点：')
        for r in rules[:6]:
            txt = _format_value(r.get('guidance') or r.get('problem') or r.get('rule') or r, 160)
            if txt:
                s5.append(f'  · {txt}')

    # ── Section 6 (Fusion N: Prose-Last Priming — ALWAYS ends with live narrative prose!) ──
    s6: list[str] = ['## 六、动笔前语态锚定与紧邻正文衔接（最后阅读）']
    if calibration_anchor_data and calibration_anchor_data.get('excerpt'):
        s6.append(
            f'【本书第{calibration_anchor_data.get("chapter_index", 1)}章文风自校准锚段（延续本作自身叙事声线与节奏）】\n'
            + str(calibration_anchor_data['excerpt']).strip()[:900]
        )
    elif style_ref_data and style_ref_data.get('excerpt'):
        s6.append(
            '【写前语感参照（只学呼吸与口吻，严禁照搬设定/人名）】\n'
            + str(style_ref_data['excerpt']).strip()[:500]
        )
    if verified_excerpts_data and verified_excerpts_data.get('excerpts'):
        for ex in (verified_excerpts_data.get('excerpts') or ())[:2]:
            if not isinstance(ex, dict) or not ex.get('text'):
                continue
            learn = str(ex.get('learn_what') or '').strip()
            s6.append(f'【三检实文匿名范例·{ex.get("scene_function") or "实文示范"}（{learn}）】\n{str(ex["text"]).strip()[:360]}')
    if previous_prose:
        s6.append(f'【紧邻前文尾段（请直接顺着这段的语态、呼吸与情绪落点往下续写）】\n{previous_prose[-900:]}')

    reference = ''
    if project_card_data:
        from nw.context.stage_briefings import format_project_card_prose
        reference = format_project_card_prose(project_card_data) + '\n\n'
    sections = [s1, s2, s3, s4, s5, s6]
    rendered = '\n\n'.join('\n'.join(sec) for sec in sections if len(sec) > 1 or sec is s1)
    if char_limit and len(reference) + len(rendered) > char_limit:
        char_limit -= len(reference)
        if char_limit <= 0:
            from nw.call_budget import BudgetExceeded
            raise BudgetExceeded('CONTEXT_TOO_LARGE: 本书项目卡超过写作输入上限')
        # Preserve the prose-last tail block even under tight char_limit truncation!
        prose_tail = '\n'.join(s6) if len(s6) > 1 else ''
        if prose_tail and len(prose_tail) < char_limit // 2:
            head_budget = max(0, char_limit - len(prose_tail) - 36)
            head_text = '\n\n'.join('\n'.join(sec) for sec in sections[:-1] if len(sec) > 1 or sec is s1)
            rendered = head_text[:head_budget].rstrip() + '\n（部分次要说明已按预算省略）\n\n' + prose_tail
        else:
            notice = '\n（后续次要参考已按预算截断）'
            if char_limit > len(notice):
                rendered = rendered[:char_limit - len(notice)].rstrip() + notice
            else:
                rendered = rendered[:char_limit].rstrip()
    return reference + rendered
