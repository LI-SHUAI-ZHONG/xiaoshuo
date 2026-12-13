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
import re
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


_SCENE_HEADER_TIME_RE = re.compile(
    r'^(?:第[一二三四五六七八九十百千0-9]+[日天夜章]|'
    r'(?:初[一二三四五六七八九十]|十[一二三四五六七八九]|廿[一二三四五六七八九]|三[十]?)|'
    r'(?:春|夏|秋|冬|深秋|早春|初冬|仲夏|腊月|冬月|次日|当夜|翌日|同日|傍晚|清晨|午后|黄昏|深夜|半夜|拂晓|黎明|'
    r'五更|四更|三更|二更|一更|子时|丑时|寅时|卯时|辰时|巳时|午时|未时|申时|酉时|戌时|亥时))'
)


def _clean_scene_header_location(header: str) -> str:
    """U1 fix: strip leading time-stamp prefixes from `scene_header` so the writer sees pure locations."""
    raw = str(header or '').strip()
    if not raw:
        return ''
    parts = [p.strip() for p in re.split(r'[｜|]+', raw) if p.strip()]
    if len(parts) <= 1:
        return raw
    kept = [p for p in parts if not _SCENE_HEADER_TIME_RE.match(p)]
    if not kept:
        return parts[-1]
    # Keep concise location (first non-time segment; avoid dumping detached scenery props after second pipe)
    return kept[0]


def _scrub_spoiler_text(text: str, forbidden_terms: list[str]) -> str:
    """U4 fix: drop clauses colliding with locked `forbidden_spoiler_terms` while preserving safe mortal clauses."""
    raw = str(text or '').strip()
    if not raw or not forbidden_terms:
        return raw
    if not any(ft in raw for ft in forbidden_terms):
        return raw
    kept: list[str] = []
    for seg in re.split(r'[；;。！？\n]+', raw):
        s = seg.strip(' ；;，,。')
        if not s or any(ft in s for ft in forbidden_terms):
            continue
        kept.append(s)
    if kept:
        return '；'.join(kept)
    kept_c = [
        c.strip(' ，,。')
        for c in re.split(r'[，,]+', raw)
        if c.strip() and not any(ft in c for ft in forbidden_terms)
    ]
    return '，'.join(kept_c)


def _writer_cursor_text(cursor: dict[str, Any], constraints: str | None) -> str:
    """Use the scene's actual constraints to select details from the continuity record."""
    from nw.fact_ledger import format_world_cursor_prose

    if constraints is None:
        return format_world_cursor_prose(cursor)
    selected = {}
    for key in ('resources_and_inventory', 'key_resources_and_wounds', 'resources',
                'countdowns', 'active_countdowns', 'injuries_and_marks'):
        entries = cursor.get(key)
        if isinstance(entries, dict):
            for name, value in entries.items():
                if name and name in constraints and value:
                    selected[name] = value
    return '；'.join(f'{name}：{value}' for name, value in selected.items())


_CRAFT_RULE_CODE_RE = re.compile(
    r'(?:\[[^\]]{1,24}\]\s*|板块\d+[^\s：:，。]*\s*|\b\d{1,3}\.\d{1,2}_[^\s：:，。]*\s*|【(?:指令|写作指令|设计指令|参考示例|通用规则)】\s*)'
)


def _clean_human_craft_cue(ref: dict[str, Any], forbidden_terms: list[str], max_len: int = 155) -> str:
    """L1/L5 fix: convert pinned_5b / corpus_library refs into clean writer cues with zero textbook IDs."""
    ex = str(ref.get('excerpt') or '').strip()
    uf = str(ref.get('use_for') or '').strip()
    ex = _CRAFT_RULE_CODE_RE.sub('', ex).strip(' ：:；;。')
    ex = re.sub(r'\s+', ' ', ex)
    if forbidden_terms:
        ex = _scrub_spoiler_text(ex, forbidden_terms)
        uf = _scrub_spoiler_text(uf, forbidden_terms)
    if not ex and not uf:
        return ''
    if ref.get('layer') == 'pinned_5b' and ex:
        # use_for describes why the selector chose the entry; its imperative is not a second writing task.
        merged = ex
    elif uf and ex and uf[:10] not in ex:
        merged = f'{uf}：{ex}'
    else:
        merged = ex or uf
    return merged[:max_len]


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
    story_spine_data: dict[str, Any] | None = None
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
        elif src == 'story-spine' and isinstance(parsed, dict):
            story_spine_data = parsed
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

    if not pov_holder and isinstance(scene_data, dict):
        pov_holder = str(scene_data.get('pov') or '').strip()
    pov_name = _human_entity_label(pov_holder, name_map) if pov_holder else '当前视角人物'

    # ── Section 1: 本场故事与《视角亲历剧本》（v8.0 信息拆轨：剥离全知大纲解说，保留动静分镜与硬因果） ──
    from nw.director_lens import (
        NON_HOSTILE_L2_ACTOR_FIELDS,
        NON_POV_ACTOR_VISIBLE_FIELDS,
        POV_ACTOR_INNER_FIELDS,
        clip_clean_sentence,
        filter_cast_stakes_for_actor,
        infer_scene_camera_shot,
        is_hostile_character,
        is_pov_character,
        sanitize_script_prose_for_actor,
        scene_performer_refs,
    )

    s1: list[str] = ['## 一、本场硬约束与眼前处境']
    has_script = isinstance(scene_data, dict) and isinstance(scene_data.get('chapter_script'), list) and bool(scene_data['chapter_script'])
    script = scene_data['chapter_script'] if has_script else []
    all_scenes_directed = bool(script) and all(
        isinstance(sc, dict) and sc.get('action_and_natural_turn')
        for sc in script
    )
    constraints = None
    if all_scenes_directed:
        constraints = ' '.join(
            str(sc.get(k) or '') for sc in script
            for k in ('action_and_natural_turn', 'rule_in_action', 'world_exposition_slot', 'protagonist_inner_shift')
        )
    has_valve_digestion = bool(
        has_script and (
            all_scenes_directed or scene_data.get('cast_stakes_and_cognition')
            or scene_data.get('cast_stakes_and_hierarchy')
            or scene_data.get('state_delta_summary')
            or scene_data.get('zoom_mode')
        )
    )
    _brief_forbid = [
        str(x).strip()
        for x in ((scene_data or {}).get('forbidden_spoiler_terms') or ())
        if len(str(x or '').strip()) >= 2
    ]
    if story_spine_data:
        if not has_valve_digestion:
            if bm := _scrub_spoiler_text(str(story_spine_data.get('book_mainline') or '').strip()[:420], _brief_forbid):
                s1.append(f'- 全书主线：{bm}')
            if not has_script:
                if pp := _scrub_spoiler_text(str(story_spine_data.get('protagonist_predicament') or '').strip()[:320], _brief_forbid):
                    s1.append(f'- 主角切身处境与命运赌注：{pp}')
        if not has_valve_digestion:
            if cmh := _scrub_spoiler_text(str(story_spine_data.get('core_mystery_hook') or '').strip()[:420], _brief_forbid):
                s1.append(f'- 全书核心悬念与核心剧情道具/象征物（只借现场可见异常呈现）：{cmh}')
            vol_ttl = str(story_spine_data.get('volume_title') or '').strip()
            vol_st = _scrub_spoiler_text(str(story_spine_data.get('volume_stage') or '').strip()[:360], _brief_forbid)
            if vol_st:
                s1.append(f"- 本卷局面{('（' + vol_ttl + '）') if vol_ttl else ''}：{vol_st}")
            if story_spine_data.get('chapter_roadmap_slot') and not (isinstance(scene_data, dict) and (scene_data.get('chapter_synopsis') or has_script)):
                s1.append(f"- 本章在卷纲里的推进定位：{str(story_spine_data['chapter_roadmap_slot']).strip()[:280]}")
    _csc_merged_map: dict[str, dict[str, Any]] = {}
    if scene_data:
        title = str(scene_data.get('title') or '').strip()
        if title:
            s1.append(f'- 本场标题：{title}')
        _person_labels = {
            'first': '第一人称「我」零距离亲历',
            'third_limited': f'贴身第三人称（以「{pov_name}」为主视角，自然交替「他/她」、省主语与姓名；顺着剧本呼吸推进，戏内严守限知）',
            'second': '第二人称「你」强代入视角',
            'third_omniscient': f'弹性第三人称（以「{pov_name}」为主轴；顺着本场镜头走法推进，只在剧本点名授权的关键瞬间短暂切入核心重要人物的贴身反应或表里反差，切完即回归主线，不给无关路人开内心戏）',
        }
        raw_person = str(scene_data.get('narrative_person') or '').strip()
        person_desc = _person_labels.get(raw_person, raw_person)
        s1.append(
            f'- 本场叙述视角与人称：{pov_name}'
            + (f'｜{person_desc}' if person_desc else '（贴身亲历，自然推进剧情）')
        )
        opening_cursor_text = ''
        if isinstance(wci := scene_data.get('world_cursor_in'), dict) and wci:
            opening_cursor_text = _scrub_spoiler_text(_writer_cursor_text(wci, constraints), _brief_forbid)
            if opening_cursor_text:
                s1.append(f'- 开场时的处境：{opening_cursor_text}')
        if _brief_forbid:
            s1.append('- 🔒 本章暂未解锁机密词（未到解锁章，本章不提前点破或借角色口说出）：' + '、'.join(_brief_forbid))
        if isinstance(tl3 := scene_data.get('transient_l3_cast'), list) and tl3:
            l3_bits = [
                f"{x.get('name', '')}（{x.get('role', '')}：{x.get('function', '')}）"
                for x in tl3 if isinstance(x, dict) and x.get('name')
            ]
            if l3_bits:
                s1.append('- 本章自然出场的临时 L3 角色：' + '；'.join(l3_bits))
        has_synopsis = bool(scene_data.get('chapter_synopsis'))
        has_closures = isinstance(scene_data.get('event_closures'), list) and bool(scene_data['event_closures'])
        for key, label, suffix in (
            ('function', '本场在章内定位', ''),
            ('track_focus', '本章主线/支线重要节点定位', ''),
            ('time_and_span', '故事时间与跨度', ''),
            ('location', '主要地点', ''),
            ('spatial_anchor', '空间站位、遮挡与感官感知边界', ''),
            ('pruned_non_essentials', '本场明确砍掉的无关物品/路人NPC/琐事噪音', ''),
            ('entering_state', '开场承接与转场锚点', ''),
            ('chapter_synopsis', '本章故事梗概（请化成活现场与亲身经历演出来，不要照梗概当旁观解说）', ''),
        ):
            # U1 & v6.1 fix: when full `chapter_script` is present, suppress `time_and_span` (kept in background
            # `world_cursor` only so the writer stops inserting live time-stamps!), `chapter_synopsis`, and `spatial_anchor`.
            if key in ('chapter_synopsis', 'spatial_anchor', 'time_and_span') and has_script:
                continue
            if key == 'entering_state' and (has_synopsis or has_script) and '承接前一场' not in str(scene_data.get('entering_state') or ''):
                continue
            val = _format_value(scene_data.get(key), 1400 if key == 'chapter_synopsis' else 420)
            if val:
                s1.append(f'- {label}：{val}{suffix}')
        if has_script:
            from nw.first_principles_compiler import compile_step4c_script_list
            from nw.five_ring_engine import prune_chapter_script_chores
            _pruned_script = scene_data['chapter_script']
            if not any(isinstance(scene, dict) and scene.get('action_and_natural_turn') for scene in _pruned_script):
                _pruned_script, _ = prune_chapter_script_chores(_pruned_script)
            _is_ch1_open_4c = bool(not previous_prose and (int(scene_data.get('chapter_index') or 1) <= 1))
            _pruned_script = compile_step4c_script_list(
                _pruned_script,
                narrative_person=raw_person or 'third_limited',
                is_opening_chapter=_is_ch1_open_4c,
                forbidden_terms=_brief_forbid,
            )
            if not all_scenes_directed and (zm := str(scene_data.get('zoom_mode') or '').strip()):
                zm_lbl = '大步幅闯关推进（跳过零位移碎步与杂务）' if zm == 'macro_advance' else ('单一空间近身交锋' if zm == 'micro_ignition' else zm)
                s1.append(f'- 本章镜头节奏：{zm}｜{zm_lbl}')
            if spine_v := str(scene_data.get('chapter_causal_spine') or '').strip():
                s1.append(f'- 本章一句话因果主轴：{clip_clean_sentence(spine_v, 140 if has_valve_digestion else 180)}')
            # The director's whole-chapter analysis has already been turned into
            # choices in a directed scene, even when one entry spans several days.
            needs_outline = not has_valve_digestion or (len(_pruned_script) < 2 and not all_scenes_directed)
            if needs_outline:
                if solo_v := _scrub_spoiler_text(str(scene_data.get('solo_thinking_and_prep') or '').strip(), _brief_forbid):
                    s1.append(f'- 主角独处心思与准备：{clip_clean_sentence(solo_v, 180)}')
                if vcon_v := _scrub_spoiler_text(str(scene_data.get('value_contrast_and_setup_chain') or '').strip(), _brief_forbid):
                    s1.append(f'- 前置因果与人物取舍落差：{clip_clean_sentence(vcon_v, 180)}')
            if needs_outline and isinstance(sds_v := scene_data.get('state_delta_summary'), list) and sds_v:
                s1.append('- 本章不可逆状态位移链：' + ' → '.join(str(x).strip() for x in sds_v[:6] if str(x or '').strip()))
            if not has_valve_digestion:
                if obs_v := _scrub_spoiler_text(str(scene_data.get('obstacle_and_reversal') or '').strip(), _brief_forbid):
                    s1.append(f'- 本章硬阻力、真实受阻/代价与临场反转：{clip_clean_sentence(obs_v, 280)}')
            raw_csc = scene_data.get('cast_stakes_and_cognition') or scene_data.get('cast_stakes_and_hierarchy')
            if isinstance(raw_csc, list) and raw_csc:
                _card_keys = {cid_c for cid_c, _ in char_cards} | {
                    str(b_c.get('name') or '').strip() for _, b_c in char_cards if str(b_c.get('name') or '').strip()
                }
                _unmatched_csc: list[dict[str, Any]] = []
                for _row in raw_csc:
                    if not isinstance(_row, dict):
                        continue
                    _rk_id = str(_row.get('char_id') or '').strip()
                    _rk_nm = str(_row.get('name') or '').strip()
                    if has_valve_digestion and char_cards and ((_rk_id and _rk_id in _card_keys) or (_rk_nm and _rk_nm in _card_keys)):
                        if _rk_id:
                            _csc_merged_map[_rk_id] = _row
                        if _rk_nm:
                            _csc_merged_map[_rk_nm] = _row
                    else:
                        _unmatched_csc.append(_row)
                if _unmatched_csc:
                    s1.append('\n### 本场人物立场、算盘与认知错位')
                    s1.extend(
                        filter_cast_stakes_for_actor(
                            _unmatched_csc,
                            pov_holder=pov_holder,
                            pov_name=pov_name,
                            scrub_fn=_scrub_spoiler_text,
                            forbid_terms=_brief_forbid,
                        )
                    )
            s1.append('\n### 本章《视角亲历剧本》')
            _scene_has_order_note = False
            _is_ch1_open = bool(not previous_prose and (int(scene_data.get('chapter_index') or 1) <= 1))
            try:
                from nw.genre_kb_bridge import get_genre_diction_profile as _get_gdp
                _pc_s1 = (project_card_data.get('card') if isinstance(project_card_data, dict) and isinstance(project_card_data.get('card'), dict) else project_card_data) or {}
                _g_s1 = [r.get('id') for r in (_pc_s1.get('genres') or ()) if isinstance(r, dict) and r.get('id')]
                _cp_s1 = _pc_s1.get('combo_profile') if isinstance(_pc_s1.get('combo_profile'), dict) else None
                _b_s1 = str((brief_data or {}).get('text') or _pc_s1.get('author_idea') or '')[:300]
                _dp_s1 = _get_gdp(_g_s1, combo_profile=_cp_s1, brief_text=_b_s1)
            except Exception:
                _dp_s1 = None
            for idx_sc, sc in enumerate(_pruned_script, 1):
                if not isinstance(sc, dict):
                    continue
                sno = sc.get('scene_no', idx_sc)
                nmode = str(sc.get('narrative_mode') or '').strip()
                hdr = _clean_scene_header_location(str(sc.get('scene_header') or ''))
                mode_tag = f'［{nmode}］' if nmode else ''
                s1.append(f'#### 场 {sno}{mode_tag}' + (f'｜{hdr}' if hdr else ''))
                if sc.get('action_and_natural_turn'):
                    # This scene has its own direction. Do not overlay generated
                    # camera moves, paragraph recipes and a second set of beats.
                    fields = (
                        ('action_and_natural_turn', '场中发生的事'),
                        ('focus_and_omission', '这场的详略'),
                        ('camera_direction', '观察位置与可见范围'),
                        ('bridge_in', '承接前场的处境'),
                        ('protagonist_inner_shift', '视角人物的想法，供理解其选择'),
                        ('dialogue_filter_result', '各人开口的用意'),
                        ('causal_order_note', '知情先后'),
                        ('turn_lens_and_foreshadow', '后文需要的线索'),
                        ('exit_momentum', '场末的变化'),
                    )
                    seen_field_text: set[str] = set()
                    for field, label in fields:
                        raw = sc.get(field)
                        if field == 'dialogue_filter_result' and not raw:
                            raw = sc.get('dialogue_register_and_subtext') or sc.get('dialogue_subtext_anchors')
                        if field == 'exit_momentum' and not raw:
                            raw = sc.get('scene_exit_state') or sc.get('state_delta')
                        value = raw.strip() if isinstance(raw, str) else _format_value(raw, 600)
                        value = _scrub_spoiler_text(value, _brief_forbid)
                        if value and value not in ('无', '无。') and value not in seen_field_text:
                            s1.append(f'  - {label}：{value}')
                            seen_field_text.add(value)
                            if field == 'causal_order_note':
                                _scene_has_order_note = True
                    # A card can record an indispensable prop or consequence
                    # outside the action field. Keep these as continuity notes.
                    notes = []
                    for field in ('key_plot_actions', 'concrete_anchors', 'state_delta', 'compressed_skip'):
                        raw = sc.get(field)
                        for note in raw if isinstance(raw, list) else [raw]:
                            if isinstance(note, str):
                                note = _scrub_spoiler_text(note.strip(), _brief_forbid)
                                if note and note not in ('无', '无。') and not any(note in s for s in seen_field_text):
                                    notes.append(note)
                                    seen_field_text.add(note)
                    if notes:
                        s1.append('  - 连续性备查（无需逐项写成句子）：' + '；'.join(notes))
                    rule = _scrub_spoiler_text(str(
                        sc.get('rule_in_action') or sc.get('world_exposition_slot') or ''
                    ).strip(), _brief_forbid)
                    if rule and rule not in ('无', '无。') and not any(rule in s for s in seen_field_text):
                        s1.append(f'  - 世界条件备查（动作造成的变化按本场详略写）：{rule}')
                    continue
                shot = infer_scene_camera_shot(
                    sc,
                    narrative_person=raw_person or 'third_limited',
                    is_opening_scene=(_is_ch1_open and idx_sc == 1),
                    diction_profile=_dp_s1,
                    compact_for_writer=True,
                )
                if cam_v := _scrub_spoiler_text(str(sc.get('camera_direction') or '').strip(), _brief_forbid):
                    s1.append(f'  - 本场镜头走法与权限：{clip_clean_sentence(cam_v, 150)}')
                s1.append(f"  - 动静分镜与速度［{shot['shot_label']}］：{shot['directive']}")
                cam_seq = sc.get('camera_sequence')
                if isinstance(cam_seq, list) and cam_seq:
                    s1.append('  - 场内多镜头流转：' + ' → '.join(str(x).strip() for x in cam_seq[:4] if str(x or '').strip()))
                p25_ops = sc.get('passage_25_ops')
                if isinstance(p25_ops, list) and p25_ops:
                    s1.append('  - 段落推进支点：' + '；'.join(str(x).strip() for x in p25_ops[:4] if str(x or '').strip()))
                if s4c_ed := str(sc.get('step4c_editorial_contract') or '').strip():
                    s1.append(f'  - 交接与剪辑重心：{s4c_ed}')
                if cskip_v := str(sc.get('compressed_skip') or '').strip():
                    if cskip_v not in ('无', '无。', 'none', 'None') and not cskip_v.startswith('无（'):
                        s1.append(f'  - 幕后略过项（直接跳过不细演）：{clip_clean_sentence(cskip_v, 120)}')
                if sdelta_v := str(sc.get('state_delta') or '').strip():
                    s1.append(f'  - 本场不可逆结果位移：{clip_clean_sentence(sdelta_v, 150)}')
                bridge_v = str(sc.get('bridge_in') or '').strip()
                if bridge_v:
                    s1.append(f'  - 切入点：{clip_clean_sentence(bridge_v, 110)}')
                act_v = str(sc.get('action_and_natural_turn') or sc.get('action_and_drama_flow') or '').strip()
                if act_v:
                    s1.append(f'  - 现场核心事件与转折：{sanitize_script_prose_for_actor(act_v, max_len=360)}')
                kpa_v = sc.get('key_plot_actions')
                if isinstance(kpa_v, list) and kpa_v:
                    kpa_str = '；'.join(str(x).strip() for x in kpa_v if str(x or '').strip())
                    if kpa_str:
                        s1.append(f'  - 本场剧情关键动作/决定性物证：{clip_clean_sentence(kpa_str, 180)}')
                elif isinstance(kpa_v, str) and kpa_v.strip():
                    s1.append(f'  - 本场剧情关键动作/决定性物证：{clip_clean_sentence(kpa_v, 180)}')
                else:
                    anc_v = sc.get('concrete_anchors')
                    if isinstance(anc_v, list) and anc_v:
                        anc_str = '；'.join(str(x).strip() for x in anc_v if str(x or '').strip())
                        if anc_str:
                            s1.append(f'  - 随动作/目光带出的现场物件：{clip_clean_sentence(anc_str, 160)}')
                    elif isinstance(anc_v, str) and anc_v.strip():
                        s1.append(f'  - 随动作/目光带出的现场物件：{clip_clean_sentence(anc_v, 160)}')
                if inner_v := str(sc.get('protagonist_inner_shift') or '').strip():
                    s1.append(f'  - 视角人物此刻念头与反应：{clip_clean_sentence(inner_v, 150)}')
                if order_v := str(sc.get('causal_order_note') or '').strip():
                    _scene_has_order_note = True
                    s1.append(f'  - 眼耳发现先后顺序：{clip_clean_sentence(order_v, 140)}')
                lens_v = str(sc.get('turn_lens_and_foreshadow') or '').strip()
                exit_v = str(sc.get('exit_momentum') or sc.get('scene_exit_state') or '').strip()
                if lens_v and lens_v != exit_v:
                    s1.append(f'  - 转折与后文牵引：{clip_clean_sentence(lens_v, 130)}')
                rule_act_v = str(sc.get('rule_in_action') or sc.get('world_exposition_slot') or '').strip()
                if rule_act_v and rule_act_v not in ('无', '无。', 'none', 'None') and not rule_act_v.startswith('无（'):
                    rule_act_clean = _scrub_spoiler_text(rule_act_v, _brief_forbid) if _brief_forbid else rule_act_v
                    if rule_act_clean:
                        s1.append(f'  - 当场生效规矩/物件（融进现场言行，不单开旁白科普）：{clip_clean_sentence(rule_act_clean, 150)}')
                dlg_v = str(
                    sc.get('dialogue_filter_result')
                    or sc.get('dialogue_register_and_subtext')
                    or sc.get('dialogue_subtext_anchors')
                    or ''
                ).strip()
                if dlg_v:
                    s1.append(f'  - 本场对话要义与态度：{clip_clean_sentence(dlg_v, 140)}')
                if exit_v:
                    s1.append(f'  - 本场落点：{clip_clean_sentence(exit_v, 130)}')
            if isinstance(wco := scene_data.get('world_cursor_out'), dict) and wco:
                if wco_txt := _scrub_spoiler_text(_writer_cursor_text(wco, constraints), _brief_forbid):
                    if wco_txt != opening_cursor_text:
                        s1.append(f'- 场末仍影响后续选择的条件：{wco_txt}')
        elif has_closures:
            s1.append('- 本章人物事件闭环清单（请自然演成活现场与人物拉扯）：')
            for idx_ec, ec in enumerate(scene_data['event_closures'][:6], 1):
                if not isinstance(ec, dict) or not str(ec.get('event') or '').strip():
                    continue
                track_tag = f"[{str(ec['track']).strip()}] " if str(ec.get('track') or '').strip() else ''
                s1.append(f"  · 场{idx_ec}：{track_tag}{str(ec['event']).strip()[:220]}")
                for fk, flbl in (
                    ('cause', '现场切口与主角当下意图'),
                    ('clash_and_emotion', '人物拉扯与交锋重心'),
                    ('ending_action', '关键行动与直接结果'),
                    ('ending_thought_hook', '转场或收束钩子'),
                    ('foreshadow_followup', '自然带出的新信息与后续牵连'),
                ):
                    fv = str(ec.get(fk) or '').strip()
                    if fv:
                        s1.append(f'    - {flbl}：{fv[:320]}')
        elif isinstance(scene_data.get('plot_beats'), list) and scene_data['plot_beats']:
            s1.append('- 本章推进脉络：')
            for b in scene_data['plot_beats'][:8]:
                if str(b or '').strip():
                    s1.append(f'  · {str(b).strip()[:320]}')
        for key, label in (
            ('goal', '本场目标'),
            ('conflict', '核心阻力与冲突'),
            ('choice', '关键抉择与代价'),
            ('planned_result', '预期推进后果'),
            ('chosen_craft', '本章自选镜头与推进手法（按本场实际戏型执行，绝不生搬僵化套路）'),
            ('camera_plan', '本章视角与多机位镜头调度'),
            ('locked_npc_realms', '出场人物锁定境界与系统口径'),
            ('skip_fast', '一笔带过清单（过渡与杂物简笔滑过）'),
            ('arc_beat_role', '本场在当前博弈弧中的戏位'),
            ('payoff_type', '本场性格绑定爽感/亮眼类型'),
            ('leverage_note', '本场金手指/核心王牌动向'),
            ('chapter_payoff', '本章爽点与看点兑现'),
            ('reader_gains', '读者本场收获'),
            ('chapter_hook', '章尾追读钩子目标'),
            ('chapter_rhythm_type', '本章节奏档位'),
            ('tension_level', '张力等级'),
            ('rhythm_gear_plan', '自然快慢起伏'),
            ('emotional_arc', '情绪走向'),
            ('protagonist_arc_shift', '主角本章真实位移'),
            ('arc_beat', '人物成长/变化落点'),
            ('allowed_disclosure', 'POV 知情与披露边界'),
            ('disclosure_order', '信息逐层释放与悬置顺序'),
            ('target_words_hint', '本章参考字数'),
        ):
            if all_scenes_directed and key == 'planned_result':
                # This is the approved end state. An event summary can use a
                # broader verb and inadvertently grant a promise or possession.
                outcome = _scrub_spoiler_text(str(scene_data.get(key) or '').strip(), _brief_forbid)
                if outcome and not any(outcome in line for line in s1):
                    s1.append(f'- 本章写到的结果（写手在此收住）：{outcome}')
                continue
            if all_scenes_directed and key in ('camera_plan', 'chapter_payoff', 'chapter_hook'):
                # A chapter-level note can carry a fact absent from the scene.
                # Keep it available without making it another closing beat.
                if key == 'camera_plan' and all(sc.get('camera_direction') for sc in _pruned_script):
                    continue
                if key in ('chapter_hook', 'chapter_payoff'):
                    if key == 'chapter_payoff' and not has_valve_digestion:
                        continue
                    note = _scrub_spoiler_text(str(scene_data.get(key) or '').strip(), _brief_forbid)
                    if note and not any(note in line for line in s1):
                        s1.append(f'- 章纲备查（供核对已有情节）：{note}')
                    continue
            # v6.0/v6.6 Step 5 slimming (L2/L3): when `chapter_script` is present, suppress redundant
            # outline scaffolding (`goal/conflict/choice/planned_result/...`), while PRESERVING protagonist
            # spotlight (`chapter_payoff`, `payoff_type`, `leverage_note`, `reader_gains`) and wide-space
            # `camera_plan` in valve-digested scripts so Step 5B stays crisp AND high-spotlight!
            if has_script and key in (
                'goal', 'conflict', 'choice', 'planned_result',
                'chosen_craft', 'rhythm_gear_plan', 'arc_beat_role',
                'chapter_rhythm_type', 'tension_level', 'emotional_arc',
                'protagonist_arc_shift', 'arc_beat',
            ):
                continue
            if has_valve_digestion and key in (
                'reader_gains', 'payoff_type', 'leverage_note',
                'disclosure_order',
            ):
                continue
            if has_script and not has_valve_digestion and key in ('chapter_payoff', 'reader_gains'):
                continue
            if key in ('goal', 'conflict', 'planned_result') and has_synopsis and has_closures:
                continue
            if key == 'goal' and has_synopsis and len(str(scene_data.get('goal') or '')) > 70:
                continue
            val = _format_value(scene_data.get(key), 220)
            if val and _brief_forbid and key in (
                'allowed_disclosure', 'disclosure_order', 'chapter_payoff',
                'reader_gains', 'payoff_type', 'leverage_note', 'camera_plan',
            ):
                val = _scrub_spoiler_text(val, _brief_forbid)
            if val:
                s1.append(f'- {label}：{val}')
        if not has_valve_digestion:
            if isinstance(scene_data.get('character_goals'), dict) and scene_data['character_goals']:
                for actor, goal in scene_data['character_goals'].items():
                    s1.append(f'- {_human_entity_label(actor, name_map)}当下意图：{_format_value(goal, 160)}')
            if isinstance(scene_data.get('character_initial_moods'), dict) and scene_data['character_initial_moods']:
                for actor, mood in scene_data['character_initial_moods'].items():
                    s1.append(f'- {_human_entity_label(actor, name_map)}入场心境：{_format_value(mood, 160)}')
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
            s1.append(f'- 可写字数区间：{fmin}–{fmax} 字' + ('（章末收束场）' if length_data.get('chapter_end') else ''))
    if situation_data and not (scene_data and (scene_data.get('chapter_synopsis') or has_script)):
        for key, label in (
            ('scene_frame', '眼前现场处境'),
            ('entering_state', '开场承接处境'),
            ('immediate_pressure', '当下逼近的压力'),
            ('spotlight_to_expand', '最值得展开的核心场面'),
            ('target_outcome_and_stop', '本场推进落点'),
        ):
            if key == 'entering_state' and scene_data and scene_data.get('entering_state'):
                continue
            if key == 'target_outcome_and_stop' and scene_data and scene_data.get('planned_result'):
                continue
            val = _format_value(situation_data.get(key), 220)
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

    if isinstance(scene_data, dict) and (pace := scene_data.get('narrative_speed_mix')):
        tempo = _scrub_spoiler_text(pace.strip() if isinstance(pace, str) else _format_value(pace, 600), _brief_forbid)
        if tempo and not any(tempo in line for line in s1):
            s1.append(f'- 本章详略：{tempo}')
    if story_spine_data and not all_scenes_directed:
        character_arc = _scrub_spoiler_text(clip_clean_sentence(
            str(story_spine_data.get('protagonist_payoff_dna') or '').strip(),
            150 if has_valve_digestion else 280), _brief_forbid)
        if character_arc:
            s1.append(f'- 全书人物长线参考，本章写到章卡约定的进展：{character_arc}')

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
        from nw.fact_ledger import WORLD_CURSOR_ENTRY_NAME
        current_fact_names = {
            f'「{_human_entity_label(str(f.get("entity_id") or ""), name_map)}·{f["predicate"]}」'
            for f in known_facts if f.get('predicate')
        }
        s2.append('- 设定与往章披露记录（当前状态以上章定稿及本场确知事实为准）：')
        for fln in (fact_ledger_data.get('lines') or ())[:12]:
            if all_scenes_directed and str(fln).partition(' = ')[0].strip() == WORLD_CURSOR_ENTRY_NAME:
                continue
            if any(str(fln).startswith(name) for name in current_fact_names):
                continue
            clean_fln = _scrub_spoiler_text(str(fln or '').strip(), _brief_forbid)
            if clean_fln:
                s2.append(f'  · {clean_fln[:220]}')
    if isinstance(scene_data, dict) and not (has_script and _scene_has_order_note):
        if co_s2 := clip_clean_sentence(_format_value(scene_data.get('causal_order_note'), 200), 180):
            s2.append(f'- 本场感官发现与因果触发顺序：{co_s2}')
    pov_card_body = next(
        (b for cid_p, b in char_cards if cid_p == pov_holder or str(b.get('name') or '').strip() == pov_name),
        None,
    )
    if isinstance(pov_card_body, dict):
        if ks_s2 := _format_value(pov_card_body.get('knowledge_scope'), 180):
            if _brief_forbid:
                ks_s2 = _scrub_spoiler_text(ks_s2, _brief_forbid)
            if ks_s2:
                s2.append(f'- {pov_name}此刻的认知边界与盲区：{ks_s2}')
    s2.append('- 按本场授权的视角叙述，区分人物当时所知与读者已知。')

    # ── Section 3: 本场出场人物与世界规则（仅保留本场实际在场角色，不塞无关远期人物传记） ──
    s3: list[str] = ['## 三、本场出场人物与世界规则']
    scene_init_moods = (
        scene_data.get('character_initial_moods')
        if isinstance(scene_data, dict) and isinstance(scene_data.get('character_initial_moods'), dict)
        else {}
    )
    explicit_present_ids = scene_performer_refs(scene_data) if isinstance(scene_data, dict) else set()
    if pov_holder:
        explicit_present_ids.add(pov_holder)
    render_chars = list(char_cards)
    if explicit_present_ids:
        render_chars = [
            (cid, b) for cid, b in render_chars
            if cid in explicit_present_ids or str(b.get('name') or '').strip() in explicit_present_ids
        ]
    else:
        render_chars = [
            (cid, b) for cid, b in render_chars
            if str(b.get('lifecycle_status') or 'active').strip().lower() not in ('dead', 'retired')
        ] or render_chars
    lean_char_fields = (
        ('public_persona', '外在气度'),
        ('moral_stance', '阵营与立场底色'),
        ('attitudes_by_tier', '对不同关系人的态度与话术'),
        ('cognitive_ceiling', '旧世界经验与认知边界'),
        ('cognitive_baseline', '旧世界经验与认知边界'),
        ('public_knowledge_scope', '阶层信息域与判人尺度'),
        ('ongoing_affairs', '眼下在忙的活儿与去处'),
        ('appellations', '称呼体系'),
        ('want', '当下诉求'),
        ('speech_and_habits', '说话腔调与用词风格'),
        ('voice', '声线口吻'),
        ('memory_anchor', '辨识反差'),
        ('ability_limits', '能力边界'),
        ('current_state', '当前状态'),
        ('current_mood', '当前心境'),
        ('knowledge_scope', '知情边界'),
    )
    full_char_fields = (
        ('identity_and_appearance', '身份与外貌'),
        ('life_background', '身份地位与生活前置'),
        ('character_depth', '独特人性、执念与手段'),
        ('public_persona', '外在人设'),
        ('moral_stance', '道德立场与破戒条件'),
        ('attitudes_by_tier', '对不同关系人的态度与话术'),
        ('cognitive_ceiling', '有限认知上限'),
        ('cognitive_baseline', '旧世界经验与认知边界'),
        ('public_knowledge_scope', '阶层信息域与判人尺度'),
        ('ongoing_affairs', '眼下在忙的活儿与去处'),
        ('operating_code', '处世铁律'),
        ('appellations', '称呼体系与场合落差'),
        ('want', '欲望'),
        ('fear_and_bottom_line', '软肋与底线'),
        ('personality', '性格特点'),
        ('emotional_traits', '情绪与应激'),
        ('decision_and_bias', '认知偏差与决策风格'),
        ('physical_state', '身体与精力状态'),
        ('situation', '当前处境'),
        ('current_state', '当前状态'),
        ('current_mood', '当前心境'),
        ('speech_and_habits', '说话腔调与习惯'),
        ('voice', '声线口吻'),
        ('memory_anchor', '核心辨识与内外反差'),
        ('ooc_redline', '绝不OOC红线'),
        ('ability_limits', '能力与权限限制'),
        ('golden_finger', '特殊能力与代价'),
        ('knowledge_scope', '知情范围'),
    )
    # Material Valve (v7.2): keep character soul, lived routine, values, obsession & acting cues intact without bloat.
    valve_char_fields = (
        ('identity_and_appearance', '主角视角辨识外貌气度'),
        ('daily_life_and_routine', '个人生活'),
        ('values_and_worldview_scale', '三观标尺'),
        ('high_value_pursuit', '当下渴望'),
        ('disdained_and_despised', '不屑厌恶'),
        ('obsession_or_distortion', '执念/底线'),
        ('initial_distance_to_protagonist', '初见距离'),
        ('interaction_etiquette_and_tactics', '称呼礼数与分寸'),
        ('identity_expertise', '身份专业认知'),
        ('attitudes_by_tier', '礼貌与位阶分寸'),
        ('speech_and_habits', '语言艺术与腔调'),
        ('voice', '声线口吻'),
        ('ability_limits', '实力与底牌边界'),
    )
    active_char_fields = valve_char_fields if has_valve_digestion else (lean_char_fields if has_script else full_char_fields)
    if has_valve_digestion and render_chars:
        s3.append('- （视角边界：主角保留出身经验、当下诉求、心境底线与真实底牌；其余人物仅保留外貌气度、称呼分寸、在忙营生与公开实力，不替对手写幕后动机解说。）')
    from nw.first_principles_compiler import scrub_static_badge_from_char_text
    _active_dlg_blob = ''
    if isinstance(scene_data, dict) and isinstance(scene_data.get('chapter_script'), list):
        _active_dlg_blob = ' '.join(
            str(_sr.get(k) or '')
            for _sr in scene_data['chapter_script'] if isinstance(_sr, dict)
            for k in ('dialogue_filter_result', 'dialogue_register_and_subtext', 'dialogue_subtext_anchors')
        )
    for cid, body in render_chars[:12]:
        nm = str(body.get('name') or cid)
        role = str(body.get('role') or '').strip()
        if role and _brief_forbid:
            role = re.sub(
                r'（[^（）]*）|\([^()]*\)',
                lambda m: '' if any(ft in m.group(0) for ft in _brief_forbid) else m.group(0),
                role,
            ).strip()
            role = _scrub_spoiler_text(role, _brief_forbid)
        char_is_pov = is_pov_character(cid, body, pov_holder, pov_name)
        char_is_hostile = (not char_is_pov) and is_hostile_character(body)
        _has_csc_in_s1 = bool(isinstance(scene_data, dict) and (scene_data.get('cast_stakes_and_cognition') or scene_data.get('cast_stakes_and_hierarchy')))
        if has_valve_digestion and _has_csc_in_s1:
            fields_for_this_char = (
                (
                    ('life_background', '出身与背景'),
                    ('daily_life_and_routine', '个人生活'),
                    ('values_and_worldview_scale', '价值天平'),
                    ('world_cognition', '旧经验与认知边界'),
                    ('identity_expertise', '身份内行认知'),
                    ('high_value_pursuit', '当下高价值追求'),
                    ('disdained_and_despised', '不屑选择'),
                    ('obsession_or_distortion', '深层执念'),
                    ('want', '当下切身诉求'),
                    ('current_mood', '当下心境'),
                    ('physical_state', '身体状态'),
                    ('interaction_etiquette_and_tactics', '待人礼数分寸'),
                    ('appellations', '称呼习惯'),
                    ('memory_anchor', '辨识特点'),
                    ('ooc_redline', '人物底线'),
                    ('speech_and_habits', '语言风格'),
                    ('ability_limits', '真实实力与底牌'),
                )
                if char_is_pov
                else (
                    (
                        ('identity_and_appearance', '主角视角外貌气度'),
                        ('interaction_etiquette_and_tactics', '表面礼数分寸'),
                        ('appellations', '称呼习惯'),
                        ('speech_and_habits', '语言腔调'),
                        ('voice', '声线口吻'),
                        ('ability_limits', '公开实力'),
                    )
                    if char_is_hostile
                    else (
                        ('identity_and_appearance', '主角视角外貌气度'),
                        ('life_background', '出身背景'),
                        ('interaction_etiquette_and_tactics', '礼数与分寸'),
                        ('appellations', '称呼习惯'),
                        ('current_mood', '当下心境'),
                        ('identity_expertise', '身份专业认知'),
                        ('speech_and_habits', '语言腔调'),
                        ('voice', '声线口吻'),
                        ('ooc_redline', '人物底线'),
                        ('ability_limits', '公开实力'),
                    )
                )
            )
        else:
            fields_for_this_char = (
                (
                    POV_ACTOR_INNER_FIELDS
                    if char_is_pov
                    else (NON_POV_ACTOR_VISIBLE_FIELDS if char_is_hostile else NON_HOSTILE_L2_ACTOR_FIELDS)
                )
                if has_valve_digestion
                else active_char_fields
            )
        line = f'- 人物「{nm}」' + (f'（{role}）' if role else '')
        details = []
        init_mood_val = _format_value(scene_init_moods.get(cid) or scene_init_moods.get(nm), 140)
        if init_mood_val and not has_valve_digestion:
            details.append(f'本场入场初始心情：{init_mood_val}')
        _csc_row = (_csc_merged_map.get(cid) or _csc_merged_map.get(nm)) if has_valve_digestion else None
        _csc_has_speech = bool(isinstance(_csc_row, dict) and str(_csc_row.get('speech_purpose_and_art') or '').strip())
        for field, lbl in fields_for_this_char:
            if field == 'voice' and _csc_has_speech:
                continue
            if field == 'voice' and body.get('speech_and_habits'):
                continue
            if field == 'cognitive_baseline' and body.get('cognitive_ceiling'):
                continue
            if field == 'public_knowledge_scope' and body.get('knowledge_scope'):
                continue
            if field == 'want' and body.get('high_value_pursuit') and str(body.get('want')) == str(body.get('high_value_pursuit')):
                continue
            if field == 'attitudes_by_tier' and body.get('interaction_etiquette_and_tactics') and has_valve_digestion:
                continue
            if field == 'ongoing_affairs' and body.get('daily_life_and_routine') and has_valve_digestion:
                continue
            cap_f = 104 if (has_valve_digestion and _has_csc_in_s1) else (112 if has_valve_digestion else (150 if field in ('speech_and_habits', 'life_background', 'ooc_redline', 'attitudes_by_tier') else 110))
            val = clip_clean_sentence(_format_value(body.get(field), cap_f + 30), cap_f)
            if val and field in ('identity_and_appearance', 'memory_anchor', 'physical_state') and has_script:
                val = scrub_static_badge_from_char_text(val, active_dialogue_blob=_active_dlg_blob)
            if val and _brief_forbid:
                val = _scrub_spoiler_text(val, _brief_forbid)
            if field == 'current_mood' and val and val == init_mood_val:
                continue
            if val:
                details.append(f'{lbl}：{val}')
        if isinstance(_csc_row, dict):
            _csc_fields = (
                (
                    ('own_errand_converging_here', '本场在忙'),
                    ('address_and_initial_distance', '待人称呼'),
                    ('identity_cognition_reads', '经验看懂/盲区'),
                    ('speech_purpose_and_art', '言行分寸'),
                    ('exit_after_scene', '收束去向'),
                )
                if char_is_pov
                else (
                    (
                        ('own_errand_converging_here', '现场所做之事'),
                        ('address_and_initial_distance', '外部距离'),
                        ('speech_purpose_and_art', '外在话术'),
                        ('exit_after_scene', '离场去向'),
                    )
                    if char_is_hostile
                    else (
                        ('own_errand_converging_here', '本场在忙与汇入起因'),
                        ('address_and_initial_distance', '关系与称呼距离'),
                        ('speech_purpose_and_art', '本场礼数与话术'),
                        ('exit_after_scene', '离场去向'),
                    )
                )
            )
            _existing_blob = '；'.join(details)
            for _ck, _clbl in _csc_fields:
                _cv = clip_clean_sentence(str(_csc_row.get(_ck) or '').strip(), 64)
                if _cv and _brief_forbid:
                    _cv = _scrub_spoiler_text(_cv, _brief_forbid)
                if _cv and _cv not in _existing_blob:
                    details.append(f'{_clbl}：{sanitize_script_prose_for_actor(_cv, max_len=64) if char_is_hostile else _cv}')
        if details:
            line += '：' + '；'.join(details)
        s3.append(line)
        if not has_valve_digestion:
            text_cap = 260 if details else 700
            if text := _format_value(body.get('text'), text_cap):
                if _brief_forbid:
                    text = _scrub_spoiler_text(text, _brief_forbid)
                if text:
                    s3.append('  · 人物设定：' + text)
        arcs = body.get('arc_milestones')
        if isinstance(arcs, list) and arcs and (char_is_pov or not has_valve_digestion):
            arc_lbl = {'positive': '正向成长弧', 'negative': '负向堕落弧', 'flat': '平坦坚守弧'}.get(str(body.get('arc_type') or ''), '')
            prefix = f'[{arc_lbl}] ' if arc_lbl else ''
            if not has_valve_digestion:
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
                arc_line = f"  · 当前弧光阶段：{prefix}{str(active_arc.get('stage') or '')[:90]}{trig[:60]}"
                if _brief_forbid:
                    arc_line = _scrub_spoiler_text(arc_line, _brief_forbid)
                s3.append(arc_line)
        rels = body.get('asymmetric_relations')
        if isinstance(rels, list) and rels:
            present_tokens = {cid_p for cid_p, _ in render_chars} | {
                str(b_p.get('name') or '').strip() for _, b_p in render_chars if str(b_p.get('name') or '').strip()
            }
            beats_s = ' '.join(str(b) for b in ((scene_data or {}).get('plot_beats') or ()) if b) if isinstance((scene_data or {}).get('plot_beats'), list) else ''
            scene_blob_s3 = ' '.join(
                str((scene_data or {}).get(k) or '')
                for k in ('title', 'chapter_synopsis', 'goal', 'conflict', 'choice', 'entering_state', 'planned_result', 'chapter_payoff', 'chapter_hook')
            ) + ' ' + beats_s
            rel_cap = 3 if has_valve_digestion else 6
            shown_rels = 0
            for rel in rels:
                if shown_rels >= rel_cap:
                    break
                if not isinstance(rel, dict):
                    continue
                target_id = str(rel.get('target_id') or '').strip()
                target_name = str(rel.get('target_name') or '').strip()
                target = target_name or target_id
                if not target:
                    continue
                if has_valve_digestion and target_id not in present_tokens and target_name not in present_tokens:
                    continue
                shown_rels += 1
                if scene_blob_s3.strip() or len(char_cards) >= 2:
                    if not (
                        (target_id and target_id in present_tokens)
                        or (target_name and target_name in present_tokens)
                        or (target_name and len(target_name) >= 2 and target_name in scene_blob_s3)
                    ):
                        continue
                rel_parts = [
                    f'眼中位阶:{rel["perceived_tier"]}' if rel.get('perceived_tier') else '',
                    f'表面态度:{rel["surface_attitude"]}' if rel.get('surface_attitude') else '',
                    # Hide non-POV secret true_attitude in valve Blind-POV mode so writer doesn't explain opponent motives!
                    f'背地态度:{rel["true_attitude"]}' if (rel.get('true_attitude') and (char_is_pov or not has_valve_digestion)) else '',
                    f'态度:{rel["attitude"]}' if (rel.get('attitude') and rel.get('attitude') != rel.get('surface_attitude')) else '',
                    f'信任:{rel["trust"]}' if rel.get('trust') else '',
                    f'实证往事:{rel["shared_history"]}' if rel.get('shared_history') else '',
                    f'牵扯起因:{rel["connection_event"]}' if rel.get('connection_event') else '',
                    f'对其认知:{rel["knows_about_target"]}' if rel.get('knows_about_target') else '',
                ]
                rel_txt = '，'.join(p for p in rel_parts if p)
                if rel_txt and _brief_forbid:
                    rel_txt = _scrub_spoiler_text(rel_txt, _brief_forbid)
                if rel_txt:
                    s3.append(f'  · 对「{target}」单向认知：{rel_txt}')
    # Filter world cards: (1) ALWAYS exclude locked future-spoiler item/lore cards colliding with
    # `forbidden_spoiler_terms` so the prompt never feeds a secret with one hand and bans it with the other;
    # (2) rank by relevance when >3 exist so unrelated late-book rules never pollute drafting.
    forbidden_terms_w = [
        str(x).strip()
        for x in ((scene_data or {}).get('forbidden_spoiler_terms') or ())
        if len(str(x or '').strip()) >= 2
    ]
    selected_worlds: list[tuple[str, dict[str, Any]]] = []
    for cid_w, body_w in world_cards:
        if forbidden_terms_w:
            ttl_w = str(body_w.get('name') or body_w.get('title') or '')
            # If the card's own title names a locked spoiler term (e.g. `青石药臼`), hide the card completely!
            if any(ft in ttl_w for ft in forbidden_terms_w):
                continue
            is_item_w = any(k in ttl_w for k in ('道具', '信物', '象征', '奇物', '旧痕', '密令', '残卷', '玉简', '秘宝', '遗物'))
            if is_item_w:
                w_txt_chk = ' '.join(str(body_w.get(k) or '') for k in ('rule', 'locations', 'resources', 'text'))
                if sum(1 for ft in forbidden_terms_w if ft in w_txt_chk) >= 2:
                    continue
        selected_worlds.append((cid_w, body_w))
    if len(selected_worlds) > 3 and isinstance(scene_data, dict):
        scene_ref_blob = ' '.join(
            str(scene_data.get(k) or '')
            for k in ('title', 'location', 'spatial_anchor', 'chapter_synopsis', 'goal', 'conflict', 'choice', 'chapter_payoff', 'chapter_hook', 'plot_beats', 'event_closures')
        )
        if scene_ref_blob.strip():
            scored_w = []
            for idx_w, (cid, body) in enumerate(selected_worlds):
                ttl = str(body.get('name') or body.get('title') or '')
                w_blob = ' '.join(str(body.get(k) or '') for k in ('title', 'name', 'rule', 'locations', 'resources', 'permissions'))
                toks = [t for t in re.findall(r'[\u4e00-\u9fff]{2,4}', ttl + ' ' + w_blob[:120]) if t not in ('规则', '限制', '权限', '地点', '世界', '资源', '外门', '宗门')]
                hits = sum(2 if t in ttl else 1 for t in set(toks) if t in scene_ref_blob)
                is_plot_item_card = any(k in ttl for k in ('道具', '信物', '象征', '奇物', '旧痕', '密令', '残卷', '玉简', '秘宝', '遗物'))
                is_map_card = any(k in ttl for k in ('地图', '舞台', '格局', '地势', '版图')) or bool(body.get('scene_visuals'))
                if is_plot_item_card and hits >= 1:
                    hits += 3
                if is_map_card:
                    hits += 4
                scored_w.append((hits, -idx_w, cid, body))
            scored_w.sort(reverse=True)
            relevant_w = [(cid, body) for hits, _, cid, body in scored_w if hits >= 2][:4]
            selected_worlds = relevant_w if relevant_w else [(cid, body) for _, _, cid, body in scored_w[:3]]
    if selected_worlds:
        s3.append('- 相关世界设定，供理解人物为什么这样做。')
    _is_opening_ch = bool(not previous_prose and (not isinstance(scene_data, dict) or int(scene_data.get('chapter_index') or 1) <= 1))
    _world_active_blob = ''
    if has_valve_digestion and isinstance(scene_data, dict):
        _wb_bits = [
            str(scene_data.get(k) or '')
            for k in ('title', 'chapter_causal_spine', 'solo_thinking_and_prep', 'value_contrast_and_setup_chain', 'chapter_payoff')
        ]
        for _sc_w in (scene_data.get('chapter_script') or ())[:6]:
            if isinstance(_sc_w, dict):
                _wb_bits.extend(str(_sc_w.get(fk) or '') for fk in ('scene_header', 'action_and_natural_turn', 'rule_in_action', 'protagonist_inner_shift'))
        _wb_bits.extend(str(b_c.get('name') or '') + ' ' + str(b_c.get('role') or '') for _, b_c in render_chars[:12])
        _world_active_blob = ' '.join(_wb_bits)

    def _filter_world_clauses_for_scene(raw_txt: str, *, always_keep: bool = False, catalog: bool = False) -> str:
        if always_keep or not has_valve_digestion or not _world_active_blob:
            return raw_txt
        clauses = [c.strip() for c in re.split(r'[；;｜|、]' if catalog else r'[；;｜|]', raw_txt) if c.strip()]
        if len(clauses) <= 1 and not catalog:
            return raw_txt
        matched: list[str] = []
        for cl in clauses:
            toks = [t for t in re.findall(r'[\u4e00-\u9fff]{2,4}', cl) if t not in ('规则', '限制', '资源', '势力', '职业', '格局', '普通', '核心', '上层', '中立')]
            if any(t in _world_active_blob for t in toks):
                matched.append(cl)
        return '；'.join(matched) if matched else ''

    for cid, body in selected_worlds[:2 if has_valve_digestion else 4]:
        title = str(body.get('name') or body.get('title') or '世界规则')
        is_plot_item_card = any(k in title for k in ('道具', '信物', '象征', '奇物', '旧痕', '密令', '残卷', '玉简', '秘宝', '遗物'))
        is_map_card = any(k in title for k in ('地图', '舞台', '格局', '地势', '版图', '势力'))
        wparts = []
        world_fields = (
            (
                ('factions_and_hierarchy', '本场相关势力'),
                ('professions_and_classes', '本场相关职业'),
                ('physics_and_power_engine', '本场力量法则'),
                ('resources', '本场关键资源'),
                ('rule', '硬规则'),
                *( (('opening_and_scene_world_anchors', '开篇大格局定坐标（仅开篇可用1-2句）'),) if _is_opening_ch else () ),
            )
            if has_valve_digestion
            else (
                ('scene_visuals', '地点速写（仅供参考，勿照搬堆砌）'),
                ('locations', '大世界地点与方位'),
                ('factions_and_hierarchy', '势力与阶层'),
                ('professions_and_classes', '职业分工'),
                ('physics_and_power_engine', '物理/力量法则'),
                ('advancement_paths', '提升途径'),
                ('current_state', '近期格局最新变化'),
                ('world_autonomous_events', '世界自主运转事件'),
                *( (('opening_and_scene_world_anchors', '开篇大格局定坐标（仅开篇可用1-2句）'),) if _is_opening_ch else () ),
                ('rule', '规则'),
                ('limits', '限制'),
                ('cost', '代价'),
                ('resources', '资源'),
                ('permissions', '权限'),
                ('time_and_terminology', '时代历法与术语'),
            )
        )
        for field, lbl in world_fields:
            if has_script and field in ('lore_exposition_seeds', 'scene_visuals'):
                continue
            cap_w = 88 if has_valve_digestion else (100 if field == 'scene_visuals' else 110)
            raw_full = _format_value(body.get(field), 260)
            if has_valve_digestion and raw_full:
                raw_full = _filter_world_clauses_for_scene(
                    raw_full,
                    always_keep=(field in ('rule', 'opening_and_scene_world_anchors')),
                    catalog=all_scenes_directed and field == 'resources',
                )
            raw_val = clip_clean_sentence(raw_full, cap_w) if raw_full else ''
            val = _scrub_spoiler_text(raw_val, forbidden_terms_w) if forbidden_terms_w else raw_val
            if val:
                wparts.append(f'{lbl}：{val}')
        if not wparts and (text := _scrub_spoiler_text(_format_value(body.get('text'), 260), forbidden_terms_w)):
            wparts.append(text)
        fallback_body = {k: v for k, v in body.items() if not (has_script and k in ('lore_exposition_seeds', 'scene_visuals'))}
        summary = '；'.join(wparts) if wparts else _scrub_spoiler_text(
            _format_value(
                fallback_body.get('rules') or fallback_body.get('summary') or fallback_body.get('setting') or fallback_body, 200,
            ),
            forbidden_terms_w,
        )
        if forbidden_terms_w and any(ft in summary for ft in forbidden_terms_w):
            continue
        if summary:
            tag_w = '世界地图/舞台卡' if is_map_card else ('核心剧情道具/规则卡' if is_plot_item_card else '世界卡')
            s3.append(f'- {tag_w}「{title}」：{summary}')
    for cid, body in other_cards[:4]:
        title = str(body.get('name') or body.get('title') or '')
        summary = _scrub_spoiler_text(_format_value(body, 160), forbidden_terms_w)
        if summary:
            s3.append(f'- 补充设定{("「" + title + "」") if title else ""}：{summary}')

    # ── Section 4: 本产品专属模板与本书语感规范 ──
    s4: list[str] = ['## 四、本书语感规范与具象软示范']
    if not has_valve_digestion and combo_playbook_data and str(combo_playbook_data.get('guidance') or '').strip():
        s4.append(str(combo_playbook_data['guidance']).strip())
    has_explicit_cadence = False
    if voice_data:
        vname = str(voice_data.get('voice_name') or voice_data.get('base_voice_name') or '').strip()
        p_id_cur = str((scene_data or {}).get('paradigm_id') or '').strip().upper()
        # Prevent P1 (Live-Scene Fanren) from clashing with legacy VOICE_CLASSICAL_EDGE ("半文半白/冷笑道"),
        # while STILL preserving safe cadence/imagery/pacing dimensions & author voice notes (L1/L11)!
        if p_id_cur == 'P1' and (vname == '古典清雅机锋流' or str(voice_data.get('base_voice_id') or '') == 'VOICE_CLASSICAL_EDGE'):
            s4.append('- 本书语感主基调：以【P1 平实鲜活现场流】为准（平实自然、贴着人物当下现场直接演出来，保持现代流畅白话呼吸）。')
            dims = voice_data.get('six_dimensions') or voice_data.get('dimensions')
            if isinstance(dims, dict):
                _safe_dim_labels = {
                    'cadence': '句式呼吸', 'psychic_distance': '内心距离',
                    'imagery_budget': '意象克制', 'pacing_payoff': '节奏落点',
                }
                for dk, dlbl in _safe_dim_labels.items():
                    dv = str(dims.get(dk) or '').strip()
                    if dv and not any(bad in dv for bad in ('半文半白', '冷笑道', '文言', '说书')):
                        s4.append(f'  · {dlbl}：{dv[:150]}')
                        if dk == 'cadence':
                            has_explicit_cadence = True
            notes = voice_data.get('author_voice_notes') or voice_data.get('custom_notes')
            if notes:
                s4.append(f'- 作者语感补充：{str(notes).strip()[:200]}')
        else:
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
                        if dk == 'cadence':
                            has_explicit_cadence = True
            for red in list(dict.fromkeys(str(r).strip()[:140] for r in (voice_data.get('drift_redlines') or ()) if str(r or '').strip()))[:4]:
                s4.append(f'  · 防漂移提示：{red}')
            contrasts_list = list(voice_data.get('micro_contrasts') or ())
            if not contrasts_list and isinstance(voice_data.get('scene_micro_contrast'), dict):
                contrasts_list = [voice_data['scene_micro_contrast']]
            for contrast in contrasts_list[:1]:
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
    # v7.2/v8.1 Light Prose & 7-Method Paragraph Breathing Anchor: present on EVERY chapter (Ch 1..N) to prevent drift!
    from nw.first_principles_compiler import SEVEN_PARAGRAPH_CRAFT_CUE
    if has_script or not has_explicit_cadence:
        s4.append(
            f'- 清亮短句与画面呼吸：{SEVEN_PARAGRAPH_CRAFT_CUE}'
            if has_valve_digestion
            else (
                '- 清亮短句与画面呼吸（随戏型自然流淌）：句式长短与对白比重完全随当前戏型自然流淌；'
                f'{SEVEN_PARAGRAPH_CRAFT_CUE}'
            )
        )
    try:
        from nw.genre_kb_bridge import (
            format_genre_bridge_and_artistry_cue,
            format_positive_writer_diction_and_artistry_cue,
            get_genre_diction_profile,
            get_genre_interaction_profile,
            get_human_nature_value_profile,
        )
        _pc_card = (project_card_data.get('card') if isinstance(project_card_data, dict) and isinstance(project_card_data.get('card'), dict) else project_card_data) or {}
        _g_ids = [r.get('id') for r in (_pc_card.get('genres') or ()) if isinstance(r, dict) and r.get('id')]
        _cp_d = _pc_card.get('combo_profile') if isinstance(_pc_card.get('combo_profile'), dict) else None
        _b_txt = str((brief_data or {}).get('text') or _pc_card.get('author_idea') or '')[:300]
        _dp = get_genre_diction_profile(_g_ids, combo_profile=_cp_d, brief_text=_b_txt)
        if has_valve_digestion:
            # Zero-ban / zero-pink-elephant positive diction + bridge + dialogue artistry cue for Step 5B!
            if _pos_cue := format_positive_writer_diction_and_artistry_cue(_dp):
                s4.append(_pos_cue)
        else:
            if _dp and _dp.get('cue'):
                s4.append(f"- 本题材用字调性（{_dp['label']}）：{_dp['cue']}")
            if _bridge_art := format_genre_bridge_and_artistry_cue(_dp):
                s4.append(_bridge_art)
        _hnp = get_human_nature_value_profile(_g_ids, combo_profile=_cp_d, brief_text=_b_txt)
        _ip = get_genre_interaction_profile(_g_ids, combo_profile=_cp_d, brief_text=_b_txt)
        if _hnp and _hnp.get('step5_human_nature_cue'):
            _addr_tip = str((_ip or {}).get('address_and_etiquette') or '').strip()
            _merged_cue = _hnp['step5_human_nature_cue']
            if _addr_tip:
                _merged_cue += f"（称呼分寸参考：{_addr_tip}）"
            s4.append(f"- {_merged_cue}")
        elif _ip and _ip.get('step5_writer_cue'):
            s4.append(f"- {_ip['step5_writer_cue']}")
    except Exception:
        pass

    if expression_craft_cards:
        # Channel 2 (material_valve): ALWAYS allow 1-2 clean concrete soft samples (scrubbed of micro-clichés & spoiler terms).
        clean_ec = [
            ec for ec in expression_craft_cards
            if not any(tok in str(ec.get('after_craft') or '') for tok in ('脚尖触地时却没有伤口', '目光却在凭证上停了一瞬', '沉了一分'))
            and not (forbidden_terms_w and any(ft in f"{ec.get('title', '')} {ec.get('before_ai', '')} {ec.get('after_craft', '')}" for ft in forbidden_terms_w))
        ]
        if clean_ec:
            s4.append('- 具象表达软示范（仅作语感质地参考，顺着故事自然流淌即可）：')
            for ec in clean_ec[:2]:
                cat_name = str(ec.get('category_name') or ec.get('category') or '表达技巧').strip()
                ttl = str(ec.get('title') or '').strip()
                ptags = '、'.join(str(x) for x in (ec.get('persona_tags') or ())[:3] if str(x).strip())
                head = f'  · 【{cat_name}｜{ttl}】' + (f'（适用：{ptags}）' if ptags else '')
                s4.append(head)
                if ec.get('before_ai') and not has_valve_digestion:
                    s4.append(f"    ❌ 平淡写法：{str(ec['before_ai']).strip()[:150]}")
                if ec.get('after_craft'):
                    s4.append(f"    ✅ 灵动写法：{str(ec['after_craft']).strip()}")
                if ec.get('why_better') and not has_script:
                    s4.append(f"    💡 巧处：{str(ec['why_better']).strip()[:140]}")
    if attitude_matrix_cards:
        s4.append('- 本场角色位阶态度与人情分寸参考（自然融进人物称呼、对话与行为选择）：')
        for ac in attitude_matrix_cards[:2]:
            pair_prefix = f"【执行角色：{ac['bound_pair']}】" if ac.get('bound_pair') else ''
            trig_extra = f"｜触发：{str(ac['bound_trigger']).strip()}" if ac.get('bound_trigger') else ''
            s4.append(f"  · {pair_prefix}【{str(ac.get('name') or '').strip()}】（{str(ac.get('trigger_cognition') or '').strip()}{trig_extra}）")
            if ac.get('dialogue_channel'):
                s4.append(f"    语言：{str(ac['dialogue_channel']).strip()}")
            if ac.get('behavior_channel'):
                s4.append(f"    行为：{str(ac['behavior_channel']).strip()}")
    if scene_beat_data and not has_valve_digestion:
        for k, lbl in (
            ('beat_hint', '本场节拍与收束提示'),
            ('pacing_hint', '本场节拍提示'),
            ('hook_hint', '本场收束与钩子提示'),
            ('aftermath_hint', '承上启下提醒'),
            ('beat_summary', '节拍要点'),
        ):
            if scene_beat_data.get(k):
                s4.append(f'- {lbl}：{str(scene_beat_data[k]).strip()[:300]}')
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
    if kb_references and not has_script:
        pinned_5b = [r for r in kb_references if r.get('layer') == 'pinned_5b']
        if pinned_5b:
            s5.append('- 【第 5 步精选法则（5B 实操微法则，按需自然化用）】')
            for ref in pinned_5b[:4]:
                key = str(ref.get('key') or '').strip()
                uf = str(ref.get('use_for') or '').strip()
                ex = str(ref.get('excerpt') or '').strip()
                if ex:
                    uf_tag = f'（用途：{uf}）' if uf else ''
                    s5.append(f'  · 【{key}】{uf_tag}{ex[:200]}')
        if True:
            static_items = [r for r in kb_references if r.get('layer') == 'static_craft']
            dynamic_items = [r for r in kb_references if r.get('layer') == 'corpus_library']
            other_items = [r for r in kb_references if r.get('layer') not in ('static_craft', 'corpus_library', 'pinned_5b')]
            if static_items or dynamic_items:
                if static_items:
                    s5.append('- 【通用底层写法与镜头/距离/对白规则 · 05_写正文分步资料】（按需取用，无需回执）：')
                    for ref in static_items[:5]:
                        key = str(ref.get('key') or '').strip()
                        sf = str(ref.get('source_file') or '').strip()
                        ex = str(ref.get('excerpt') or '').strip()
                        if ex:
                            tag = f'{sf}｜{key}' if (sf and key and sf not in key) else (key or sf)
                            s5.append(f'  · {("【" + tag + "】") if tag else ""}{ex[:260]}')
                if dynamic_items:
                    s5.append('- 【同组合拆书实战技法与情绪模块 · library.db】（自由取用，与本场无关可略过）：')
                    for ref in dynamic_items[:3]:
                        key = str(ref.get('key') or '').strip()
                        ex = str(ref.get('excerpt') or '').strip()
                        if ex:
                            s5.append(f'  · {("【" + key + "】") if key else ""}{ex[:260]}')
            if other_items:
                s5.append('- 按需参考资料（动作/对白/句式/情绪/节奏与范例，自由取用，无需回执）：')
                for ref in other_items[:5]:
                    key = str(ref.get('key') or '').strip()
                    ex = str(ref.get('excerpt') or '').strip()
                    if ex:
                        s5.append(f'  · {("【" + key + "】") if key else ""}{ex[:260]}')
    elif kb_references and has_script:
        # In v8.0 decoupled valve mode, filter out raw markdown textbook fragments (`**拉近时机**：- ...`)
        # while retaining clean concise 1-line craft tips and same-genre inspiration!
        pinned_5b_clean = [
            clip_clean_sentence(cue, 120) for ref in kb_references if ref.get('layer') == 'pinned_5b'
            if (cue := _clean_human_craft_cue(ref, _brief_forbid, max_len=145))
            and '**' not in cue
        ]
        if pinned_5b_clean:
            s5.append('- 行文节奏、距离与动作手感微提示（按本场戏份顺势化用）：')
            for cue in pinned_5b_clean[:4]:
                s5.append(f'  · {cue}')
        corpus_5b_clean = [
            clip_clean_sentence(cue, 140) for ref in kb_references if ref.get('layer') == 'corpus_library'
            if (cue := _clean_human_craft_cue(ref, _brief_forbid, max_len=155))
        ]
        if corpus_5b_clean:
            s5.append('- 同题材实战技法灵感（与本场契合时顺手化用）：')
            for cue in corpus_5b_clean[:2]:
                s5.append(f'  · {cue}')
    if not has_script:
        s5.append('- 写中按需查库提示：如落笔时需要补充技法或范例，可发 {"kb_query": "关键词", "category": "action|dialogue|emotion|pacing|description"}（分别对应 05_写正文 下的动作/对白/情绪/节奏/感官 5 类功能文件，最多 3 次，无需回执）。')
    if rules:
        s5.append('- 本场适用的写法检验要点：')
        for r in rules[:6]:
            txt = _format_value(r.get('guidance') or r.get('problem') or r.get('rule') or r, 160)
            if txt:
                s5.append(f'  · {txt}')

    def _ensure_blank_line_paragraphs(prose_chunk: str) -> str:
        raw_c = str(prose_chunk or '').replace('\r\n', '\n').strip()
        if not raw_c or '\n\n' in raw_c:
            return raw_c
        lines = [ln.strip() for ln in raw_c.split('\n') if ln.strip()]
        return '\n\n'.join(lines) if len(lines) > 1 else raw_c

    # ── Section 6 (Fusion N: Prose-Last Priming — ALWAYS ends with live narrative prose & anti-drift paragraph anchor!) ──
    s6: list[str] = ['## 六、动笔前语态锚定与紧邻正文衔接（最后阅读）']
    if calibration_anchor_data and calibration_anchor_data.get('excerpt'):
        s6.append(
            f'【本书第{calibration_anchor_data.get("chapter_index", 1)}章文风与分段自校准锚段（延续本作声线与空行分段呼吸）】\n'
            + _ensure_blank_line_paragraphs(str(calibration_anchor_data['excerpt']))[:900]
        )
        if pb_cue := str(calibration_anchor_data.get('paragraph_drift_pullback') or '').strip():
            s6.append(f'【多章防遗忘分段回拉】{pb_cue}')
    elif style_ref_data and style_ref_data.get('excerpt'):
        s6.append(
            '【写前语感参照（只学呼吸与分段口吻，严禁照搬设定/人名）】\n'
            + _ensure_blank_line_paragraphs(str(style_ref_data['excerpt']))[:500]
        )
    if verified_excerpts_data and verified_excerpts_data.get('excerpts'):
        seen_vex: set[str] = set()
        for ex in (verified_excerpts_data.get('excerpts') or ()):
            if not isinstance(ex, dict) or not ex.get('text'):
                continue
            ex_txt = str(ex['text']).strip()
            sig = re.sub(r'\s+', '', ex_txt)[:120]
            if not sig or sig in seen_vex:
                continue
            seen_vex.add(sig)
            if len(seen_vex) > 2:
                break
            learn = str(ex.get('learn_what') or '').strip()
            s6.append(f'【三检实文匿名范例·{ex.get("scene_function") or "实文示范"}（{learn}）】\n{_ensure_blank_line_paragraphs(str(ex["text"]))[:360]}')
    if previous_prose:
        s6.append(
            '【紧邻前文尾段（从前文落点续写）】\n'
            + _ensure_blank_line_paragraphs(previous_prose[-900:])
        )
    else:
        s6.append(
            '【落笔分段呼吸定调】开篇或换场地点可用精炼短段独立定场。对话换说话人时另起一段，动作与回应按叙事需要分合。'
        )

    reference = ''
    if project_card_data:
        from nw.context.stage_briefings import format_project_card_prose
        reference = format_project_card_prose(project_card_data, compact_concept_guide=True) + '\n\n'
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
