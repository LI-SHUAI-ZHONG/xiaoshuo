"""v8.0 Decoupled Middle Layer: Information-Role Separation, Static/Dynamic Camera Lens,
and Blind-POV Actor Briefing Compiler.

Design philosophy (solving the 25+ recurring regressions structurally instead of piling rules):
1. Upstream Steps 1A-4B remain rich and thorough (total-word pacing, full world ecology,
   layered cast lives/desires/values/cognition, villain clocks, NPC autonomous lines).
2. This middle layer cleanly SEPARATES "Director/World Omniscience" from "Blind-POV Actor View":
   - Strips author-level selling-point blurbs, volume synopses, villain internal-motive essays,
     and triple-duplicated micro-action checklists before they reach the prose writer.
   - Preserves the POV protagonist's rich inner mind (lived routine, real bottlenecks, high-value
     pursuit vs disdain, shared memories with familiar characters, strict knowledge boundaries)
     so solo thinking & post-separation reflection happen naturally from INSIDE the character.
   - Compiles each scene into concrete Static/Dynamic Network Camera & Speed Shots (wide panorama,
     protagonist macro scan, solo inner mind, live tension process, authorized L1/L2 echo) with
     clean sentence-boundary clipping and zero rigid percentage quotas.
"""
from __future__ import annotations

import re
from typing import Any

# Sentence-safe clipping (eliminates ugly mid-word truncation in prompts)
_SENTENCE_SPLIT_RE = re.compile(r'[。！？；\n]')


def clip_clean_sentence(text: Any, max_len: int) -> str:
    """Clip text at a clean clause/sentence boundary when possible, never chopping mid-phrase awkwardly."""
    raw = str(text or '').strip()
    if not raw:
        return ''
    if len(raw) <= max_len:
        return raw
    window = raw[:max_len]
    # Prefer cutting at the last sentence boundary in the back half of the window
    matches = list(_SENTENCE_SPLIT_RE.finditer(window))
    if matches and matches[-1].end() >= max(6, max_len // 2):
        return window[:matches[-1].end()].rstrip()
    # Otherwise try comma/colon boundary
    for sep in ('，', '、', '：', ',', ';'):
        pos = window.rfind(sep)
        if pos >= max(6, int(max_len * 0.6)):
            return window[:pos].rstrip() + '…'
    return window[:max_len - 1].rstrip() + '…'


# Non-POV internal/omniscient keys that MUST stay in the Director World Engine and NEVER leak
# as narrator-explanations into the Blind-POV Actor prompt for opponents/non-POV characters.
NON_POV_DIRECTOR_ONLY_KEYS: frozenset[str] = frozenset({
    'obsession_or_distortion',
    'values_and_worldview_scale',
    'high_value_pursuit',
    'disdained_and_despised',
    'fear_and_bottom_line',
    'decision_and_bias',
    'operating_code',
    'true_attitude',
    'arc_milestones',
})

# External-observable & interaction-surface fields allowed for hostile/opponent non-POV characters
NON_POV_ACTOR_VISIBLE_FIELDS: tuple[tuple[str, str], ...] = (
    ('identity_and_appearance', '主角视角外貌气度'),
    ('memory_anchor', '辨识特征'),
    ('initial_distance_to_protagonist', '关系与初始距离'),
    ('appellations', '称呼习惯'),
    ('daily_life_and_routine', '原本在忙/日常营生'),
    ('ongoing_affairs', '当下在忙的事与去向'),
    ('identity_expertise', '身份专业认知'),
    ('interaction_etiquette_and_tactics', '称呼礼数与互动分寸'),
    ('attitudes_by_tier', '对不同关系人的说话分寸'),
    ('speech_and_habits', '语言风格与腔调'),
    ('voice', '声线口吻'),
    ('physical_state', '外显状态'),
    ('ability_limits', '公开实力边界'),
)

# Non-hostile recurring allies / neutral L1-L2 cast retain concrete living-human traits
# (zero overlap with NON_POV_DIRECTOR_ONLY_KEYS — abstract value essays stay in Step 4B!)
NON_HOSTILE_L2_ACTOR_FIELDS: tuple[tuple[str, str], ...] = (
    ('identity_and_appearance', '主角视角外貌气度'),
    ('life_background', '出身与生活背景'),
    ('memory_anchor', '辨识特征'),
    ('initial_distance_to_protagonist', '关系与初始距离'),
    ('appellations', '称呼习惯'),
    ('daily_life_and_routine', '原本在忙/日常营生'),
    ('ongoing_affairs', '当下在忙的事与去向'),
    ('current_mood', '当下心境'),
    ('physical_state', '身体与状态'),
    ('identity_expertise', '身份专业认知'),
    ('interaction_etiquette_and_tactics', '称呼礼数与互动分寸'),
    ('attitudes_by_tier', '对不同关系人的说话分寸'),
    ('speech_and_habits', '语言风格与腔调'),
    ('voice', '声线口吻'),
    ('ooc_redline', '人物底线'),
    ('ability_limits', '公开实力边界'),
)


def is_hostile_character(body: dict[str, Any]) -> bool:
    """Detect whether a non-POV character is an active opponent/antagonist whose internal motives stay locked."""
    blob = ' '.join(str(body.get(k) or '') for k in ('role', 'tier', 'initial_distance_to_protagonist', 'moral_stance'))
    return any(k in blob for k in ('反派', '对手', '死敌', '暗手', '敌人', '杀手', '探子', '仇人', '宿敌'))

# Concrete living-human POV-protagonist fields (replaces abstract essay labels with grounded lived detail)
POV_ACTOR_INNER_FIELDS: tuple[tuple[str, str], ...] = (
    ('identity_and_appearance', '外貌与状态标记'),
    ('life_background', '出身与生活背景'),
    ('daily_life_and_routine', '个人生活与日常实操'),
    ('world_cognition', '旧经验与认知边界'),
    ('want', '当下切身诉求'),
    ('current_mood', '当下心境'),
    ('physical_state', '身体与精力状态'),
    ('memory_anchor', '辨识特点'),
    ('ooc_redline', '人物底线'),
    ('identity_expertise', '出身经验与专业眼光'),
    ('appellations', '称呼习惯'),
    ('interaction_etiquette_and_tactics', '待人称呼与处事分寸'),
    ('speech_and_habits', '语言风格'),
    ('ability_limits', '真实实力与底牌边界'),
)


def is_pov_character(cid: str, body: dict[str, Any], pov_holder: str, pov_name: str) -> bool:
    """Identify whether a character card belongs to the current POV protagonist."""
    c_clean = str(cid or '').strip()
    nm = str(body.get('name') or '').strip()
    if pov_holder and (c_clean == pov_holder or nm == pov_holder):
        return True
    if pov_name and pov_name != '当前视角人物' and nm == pov_name:
        return True
    role_txt = str(body.get('role') or '')
    if '主角' in role_txt and not pov_holder:
        return True
    return False


def infer_scene_camera_shot(
    sc: dict[str, Any],
    *,
    narrative_person: str = 'third_limited',
    is_opening_scene: bool = False,
    diction_profile: dict[str, Any] | None = None,
    compact_for_writer: bool = False,
) -> dict[str, str]:
    """Compile a scene dict into a Five-Ring Narrative Unit + 6-Camera Positive Craft Recipe."""
    from nw.five_ring_engine import compile_unit_positive_recipe

    return compile_unit_positive_recipe(
        sc,
        narrative_person=narrative_person,
        is_opening_scene=is_opening_scene,
        diction_profile=diction_profile,
        compact_for_writer=compact_for_writer,
    )


def sanitize_script_prose_for_actor(text: str, *, max_len: int = 380) -> str:
    """Fit the source action to its space in the writer briefing, preserving parenthetical conditions."""
    raw = str(text or '').strip()
    if not raw:
        return ''
    cleaned = re.sub(r'\s{2,}', ' ', raw)
    return clip_clean_sentence(cleaned, max_len)


def scene_performer_refs(scene: dict[str, Any]) -> set[str]:
    """IDs or names explicitly taking part, with the broad cast for older scene cards."""
    refs = set()
    for row in (scene, *(scene.get('chapter_script') or ())):
        if isinstance(row, dict) and isinstance(row.get('present_cast_ids'), list):
            refs.update(value.strip() for value in row['present_cast_ids'] if isinstance(value, str) and value.strip())
    stakes = scene.get('cast_stakes_and_cognition') or scene.get('cast_stakes_and_hierarchy') or ()
    for row in stakes:
        if isinstance(row, dict):
            refs.update(value.strip() for value in (row.get('char_id'), row.get('name'))
                        if isinstance(value, str) and value.strip())
    if not refs:
        refs.update(value.strip() for value in (scene.get('characters') or ()) if isinstance(value, str) and value.strip())
    # The latest scene may explicitly introduce a new participant or a speaking pair.
    for row in (scene.get('transient_l3_cast') or ()):
        if isinstance(row, dict):
            refs.update(value.strip() for value in (row.get('char_id'), row.get('name'))
                        if isinstance(value, str) and value.strip())
    for entry in (scene.get('scene_attitude_plan') or ()):
        if isinstance(entry, dict):
            refs.update(value.strip() for value in (entry.get('actor') or entry.get('character'), entry.get('target'))
                        if isinstance(value, str) and value.strip())
    if isinstance(scene.get('pov'), str) and scene['pov'].strip():
        refs.add(scene['pov'].strip())
    return refs


def filter_cast_stakes_for_actor(
    raw_csc: list[dict[str, Any]],
    *,
    pov_holder: str,
    pov_name: str,
    scrub_fn: Any,
    forbid_terms: list[str],
) -> list[str]:
    """Render cast stakes with STRICT Information-Role Separation:

    - POV protagonist: keeps pursuit/disdain, own errand, expertise/blindspots, speech/etiquette, exit.
    - Non-POV characters (especially antagonists/opponents): exposes ONLY observable tier/distance,
      surface errand converging here, visible speech/etiquette & exit — locking away internal villain
      motive lectures so the writer never explains antagonist motives in prose!
    """
    lines: list[str] = []
    for item in raw_csc[:8]:
        if not isinstance(item, dict):
            continue
        cid_c = str(item.get('char_id') or '').strip()
        nm_c = str(item.get('name') or cid_c).strip()
        if not nm_c:
            continue
        tier_c = str(item.get('tier_and_stance') or item.get('tier_role') or '').strip()
        is_pov = (
            (pov_holder and (cid_c == pov_holder or nm_c == pov_holder))
            or (pov_name and pov_name != '当前视角人物' and nm_c == pov_name)
            or ('主角' in tier_c)
        )
        is_hostile = any(k in tier_c for k in ('反派', '对手', '死敌', '暗手', '敌人', '杀手', '探子'))

        def _get(*keys: str, cap: int = 110) -> str:
            for k in keys:
                val = str(item.get(k) or '').strip()
                if val:
                    val = scrub_fn(val, forbid_terms) if forbid_terms else val
                    return clip_clean_sentence(val, cap)
            return ''

        bits_c: list[str] = []
        if is_pov:
            if v := _get('current_pursuit_and_disdain', cap=120):
                bits_c.append(f'内心标尺与追求：{v}')
            if v := _get('own_errand_converging_here', 'interest_and_goal', 'ongoing_affair_and_stake', 'scene_stake_and_resistance', cap=120):
                bits_c.append(f'当下所忙与起因：{v}')
            if v := _get('identity_cognition_reads', 'knows_and_blindspot', 'boundary_rule', cap=120):
                bits_c.append(f'经验看懂/盲区：{v}')
            if v := _get('address_and_initial_distance', cap=90):
                bits_c.append(f'待人称呼与距离：{v}')
            if v := _get('speech_purpose_and_art', cap=100):
                bits_c.append(f'言行分寸：{v}')
            if v := _get('shared_history_or_exit', 'perceived_other_and_history', 'exit_choice', cap=90):
                bits_c.append(f'收束去向：{v}')
        elif is_hostile:
            # STRICT BLIND-ACTOR ISOLATION for opponents: expose ONLY external demeanor, converging action,
            # observable speech/action register, and exit — lock internal motive essay in Director layer!
            if v := _get('address_and_initial_distance', cap=90):
                bits_c.append(f'关系与外部距离：{v}')
            if v := _get('own_errand_converging_here', 'scene_stake_and_resistance', cap=100):
                bits_c.append(f'现场所做之事：{v}')
            if v := _get('speech_purpose_and_art', cap=100):
                bits_c.append(f'外在言行与话术（不替其解释动机）：{v}')
            if v := _get('shared_history_or_exit', 'exit_choice', cap=90):
                bits_c.append(f'离场去向：{v}')
        else:
            # Allies / neutral / recurring L1-L2 NPCs: observable stance, relationship & shared history,
            # surface errand, polite ask-then-advise register, and own exit.
            if v := _get('address_and_initial_distance', cap=90):
                bits_c.append(f'关系与称呼距离：{v}')
            if v := _get('own_errand_converging_here', 'ongoing_affair_and_stake', 'interest_and_goal', cap=100):
                bits_c.append(f'原本在忙与汇入起因：{v}')
            if v := _get('identity_cognition_reads', 'knows_and_blindspot', cap=100):
                bits_c.append(f'身份判人尺度：{v}')
            if v := _get('speech_purpose_and_art', cap=100):
                bits_c.append(f'礼数与话术特征：{v}')
            if v := _get('shared_history_or_exit', 'perceived_other_and_history', 'exit_choice', cap=100):
                bits_c.append(f'旧事/去向：{v}')

        if bits_c:
            lines.append(f"- {nm_c}{('（' + tier_c + '）') if tier_c else ''}：{'；'.join(bits_c)}")
    return lines
