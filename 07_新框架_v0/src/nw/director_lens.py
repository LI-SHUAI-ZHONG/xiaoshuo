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
            refs.update(value.strip() for value in (row.get('id'), row.get('cast_id'), row.get('char_id'),
                                                     row.get('name') or row.get('role'))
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


# ══════════════════════════════════════════════════════════════════════════════
# DYNAMIC POV & NARRATIVE-PERSON PLANNER (4A Auto-Plan -> 4B Per-Scene -> 5A -> 6A)
# ══════════════════════════════════════════════════════════════════════════════

SCENE_POV_MODES: frozenset[str] = frozenset({
    'third_omniscient',
    'third_limited',
    'secondary_pov_cut',
    'first_insert',
    'second_insert',
})

_NARRATOR_FIRST_RE = re.compile(
    r'(?:^|[，。！？；\s])我(?:们)?(?:看着|望|盯|听见|听到|听得|心头|心里|心中|心底|不由|不禁|深吸|抬头|低头|转身|推开|走|冲|咬|握|伸手|抬手|开口|问道|冷笑|苦笑|叹|想|觉得|知道|明白|没|正|刚|才|猛地|缓缓|轻轻)'
)
_NARRATOR_THIRD_MIND_RE = re.compile(
    r'(?:^|[，。！？；\s])[他她](?:心里|心中|心底|心头|暗想|暗道|明白|知道|觉得|看着|抬头|低头|转身|推开|走|伸手|抬手|冷笑|叹)'
)
_DIALOGUE_STRIP_RE = re.compile(r'“[^”\n]*”|「[^」\n]*」|"[^"\n]*"|『[^』\n]*』')


def normalize_scene_pov_mode(raw: Any) -> str:
    """Normalize per-scene POV mode aliases into canonical tokens (or preserve custom Chinese directive)."""
    txt = str(raw or '').strip()
    if not txt:
        return ''
    low = txt.lower()
    if low in SCENE_POV_MODES:
        return low
    if any(k in txt for k in ('第一人称', '切我视角', '我视角独白', 'first_insert')):
        return 'first_insert'
    if any(k in txt for k in ('第二人称', '你视角', 'second_insert')):
        return 'second_insert'
    if any(k in txt for k in ('副视角', '切反派', '切配角', '独立短切', 'secondary_pov')):
        return 'secondary_pov_cut'
    if any(k in txt for k in ('全知', '上帝视角', '弹性', '群像多方', 'third_omniscient')):
        return 'third_omniscient'
    if any(k in txt for k in ('限知', '单视角', '贴身第三人称', 'third_limited')):
        return 'third_limited'
    return txt


def build_person_step5_label(narrative_person: str, pov_name: str) -> str:
    """Xingyue-style concise Step 5A person & POV cue (positive, natural, never induces mind-dump lectures)."""
    np = str(narrative_person or '').strip().lower()
    if np == 'first':
        return (
            '第一人称「我」亲历（全程以「我」的感官、念头与情绪直接推进；'
            '未知之事借「我」的探索、听闻与物证自然拉出悬念，不切入他人内心）'
        )
    if np == 'second':
        return (
            '第二人称「你」沉浸视角（直接以「你」自然唤起共鸣，保持人称连贯克制）'
        )
    if np == 'third_omniscient':
        return (
            f'第三人称全知 / 弹性视角（以「{pov_name}」为主轴，自然交替「他/她」与省主语；'
            '对手与配角的算盘优先借话锋、停顿与实事动作透出，仅在确需制造局势反差时极简点破一两句，不逐人播报心理）'
        )
    if np == 'third_limited':
        return (
            f'第三人称限知视角（紧跟「{pov_name}」的眼耳与所知，自然交替「他/她」与省主语；'
            '他人心思凭可见言行揣摩，仅在明确标出的独立 *** 分场切换视角）'
        )
    return f'贴身亲历（以「{pov_name}」为主视角，自然推进剧情）'


def normalize_narrative_person(raw: Any) -> str:
    if isinstance(raw, dict):
        raw = raw.get('person') or raw.get('narrative_person') or raw.get('name') or raw.get('id')
    text = str(raw or '').strip().lower()
    if text in ('first', 'second', 'third_limited', 'third_omniscient'):
        return text
    if any(tok in text for tok in ('第一人称', '我视角', '主视角「我」')):
        return 'first'
    if '第二人称' in text:
        return 'second'
    if any(tok in text for tok in ('弹性', '多机位', '全知', '上帝视角')):
        return 'third_omniscient'
    if '第三人称' in text or '限知' in text or '有限视角' in text:
        return 'third_limited'
    return ''


def project_narrative_person(reference: dict, prefs: dict) -> str:
    """Read the same author choice for the director, the script and the persisted chapter."""
    card = reference.get('card') or reference
    for source in (card, prefs):
        if person := normalize_narrative_person(source.get('narrative_person') or source.get('narrative_pov')):
            return person
    for source in (card, prefs):
        for key in ('preferences', 'narration_ids'):
            for item in source.get(key) or ():
                if isinstance(item, dict) and item.get('slot') not in (None, 'narration'):
                    continue
                if person := normalize_narrative_person(item):
                    return person
    return ''


def infer_chapter_pov_plan(
    detail: dict[str, Any] | None,
    *,
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    book_narrative_person: str = '',
    chapter_index: int = 1,
    paradigm_id: str = '',
) -> dict[str, Any]:
    """Zero-token Stage 4A POV & narrative-person auto-planner driven by book person + genre + chapter plot signals."""
    d = detail if isinstance(detail, dict) else {}
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    book_np = normalize_narrative_person(book_narrative_person)
    pid = str(paradigm_id or '').strip().upper()
    se = str(d.get('stage_engine') or '').strip().upper()
    ev = ' '.join(
        str(d.get(k) or '')
        for k in ('title', 'event_progression', 'obstacle_and_info_gap', 'offscreen_clock_tick', 'chapter_hook', 'character_dynamics')
    )
    atoms = {str(cp.get('main_type') or '').strip(), *(str(x).strip() for x in (cp.get('sub_types') or ()))}
    tropes = {str(x).strip() for x in (cp.get('tropes') or ())}
    gset = {str(g).strip() for g in (genre_ids or ())}

    has_offscreen = bool(str(d.get('offscreen_clock_tick') or '').strip()) or any(
        k in ev for k in ('暗中', '幕后', '另一边', '与此同时', '暗线', '密令', '盯上', '提审')
    )
    is_mystery_or_stealth = (
        se == 'SE_MYSTERY_CASE'
        or pid == 'P5'
        or bool({'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'}.intersection(atoms))
        or bool({'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_LINGYI', 'GENRE_KONGBU'}.intersection(gset))
        or bool({'TR_TANAN', 'TR_GUITAN', 'TR_WUXIAN'}.intersection(tropes))
        or any(k in ev for k in ('潜行', '追杀', '密室', '勘验', '查案', '搜证', '推理', '怪谈', '凶手', '死里逃生', '暗哨', '下井', '验尸', '见尸'))
    )
    is_grand_crowd_or_ensemble = (
        se in ('SE_ANTAGONIST_DUEL', 'SE_FACTION_CHESS')
        or any(k in ev for k in ('大比', '族会', '朝堂', '议事', '评标', '拍卖', '群像', '各方势力', '大堂', '正厅', '测力', '武考', '战局'))
        or bool({'TR_QUNXIANG', 'TR_ZHENGBA', 'TR_QUANMOU', 'TR_GONGDOU'}.intersection(tropes))
    )
    is_emotional_pull = (
        se == 'SE_RELATIONSHIP_PULL'
        or pid in ('P7', 'P8')
        or any(k in ev for k in ('虐恋', '独白', '决裂', '重逢', '表白', '心碎', '执念'))
        or bool({'TR_NUEZHA', 'TR_HUOZANG', 'TR_POJING'}.intersection(tropes))
    )

    guardrails = (
        '视角或人称切换放在换章、换场或 `***` 明确分隔节点，不在同一段落内混切；'
        '切到新视角后尽快交代谁、在哪、正遇上什么，全书主线仍以主角视角为主。'
    )

    # Case 1: Book locked to first-person (`first`)
    if book_np == 'first':
        return {
            'recommended_person': 'first',
            'mode_label': '全书第一人称「我」限知锁死',
            'rationale': '本书锁定第一人称：全程紧贴「我」的感官与情绪冲击，靠「我」的未知探索造悬念。',
            'scene_switching_hint': '严禁正文内硬切反派/配角内心；信息差通过「我」亲眼撞见的反常细节、他人露馅对白或物证自然释放。',
            'allow_secondary_pov': False,
            'allow_explicit_person_mix': False,
            'guardrails': guardrails,
        }

    # Case 2: Book locked to second-person (`second`)
    if book_np == 'second':
        return {
            'recommended_person': 'second',
            'mode_label': '第二人称「你」沉浸视角',
            'rationale': '本书采用第二人称：直接以「你」唤起沉浸共鸣，适合短篇情绪张力。',
            'scene_switching_hint': '保持连贯克制，避免同段滑回「我/他」。',
            'allow_secondary_pov': False,
            'allow_explicit_person_mix': False,
            'guardrails': guardrails,
        }

    # A plot beat about a private motive does not authorize showing that person's thoughts.
    if book_np == 'third_limited':
        return {
            'recommended_person': book_np,
            'mode_label': '第三人称限知',
            'rationale': '从这一场的见证人出发，分清亲见、听说、推测和仍不了解的事。',
            'scene_switching_hint': '章纲中他人的盘算可以影响言行。视角人物当场凭什么看出多少，读者就跟他看到多少。',
            'allow_secondary_pov': True,
            'allow_explicit_person_mix': False,
            'guardrails': '确有独立副视角时，在另一场跟随那个人的见闻，双方各自保留盲区。',
        }
    if book_np == 'third_omniscient':
        rec_person = 'third_omniscient'
        mode_lbl = '第三人称全知 / 弹性视角为主'
        rationale = '本书定调第三人称弹性视角：以主角为主轴铺开多方交锋，对手算盘借话锋与实事透出，仅关键反差处极简点破。'
    elif is_mystery_or_stealth:
        rec_person = 'third_limited'
        mode_lbl = '第三人称限知（悬疑查案 / 潜行紧迫感）'
        rationale = '本章涉查案、潜行或强悬念探索，主戏紧跟主角限知，靠未知与逐步取证拉悬念。'
    elif is_grand_crowd_or_ensemble:
        rec_person = 'third_omniscient'
        mode_lbl = '第三人称全知 / 弹性视角（群像大场面 / 多方博弈）'
        rationale = '本章含大场面或多方利益交锋，以主角为主轴铺开并行局面，他人算盘借对话与动作自然呈现，不逐人播报内心。'
    else:
        rec_person = 'third_limited'
        mode_lbl = '第三人称限知（成长代入 / 单线聚焦）'
        rationale = '本章以主角单线行动与成长推进为主，用第三人称限知兼顾代入感与叙事空间。'

    switch_bits: list[str] = []
    if is_mystery_or_stealth and rec_person == 'third_omniscient':
        switch_bits.append('本章查案/潜行/贴身搏杀场可在 4B 标 `scene_pov_mode:"third_limited"` 收束回主角单视角')
    elif is_grand_crowd_or_ensemble and rec_person == 'third_limited':
        switch_bits.append('若本章有公开群像/正厅多方博弈主戏，可按需标 `scene_pov_mode:"third_omniscient"` 兼顾多方局势（仍以话锋与动作演出来）')
    if has_offscreen and chapter_index >= 1:
        switch_bits.append('本章含幕后暗线/强信息差，可在独立 `***` 短场用 `secondary_pov_beats` + `scene_pov_mode:"secondary_pov_cut"` 切核心配角/他方')
    if is_emotional_pull:
        switch_bits.append('仅当本章确有极强情绪爆发/回忆独白独立节点时，可在独立 `***` 分场显式标 `scene_pov_mode:"first_insert"` 切第一人称')
    if not switch_bits:
        switch_bits.append('无特殊暗线、信息差或离场余波铺垫需求时，保持单一主视角顺畅演透即可，不为切而切。')

    return {
        'recommended_person': rec_person,
        'mode_label': mode_lbl,
        'rationale': rationale,
        'scene_switching_hint': '；'.join(switch_bits),
        'allow_secondary_pov': True,
        'allow_explicit_person_mix': is_emotional_pull,
        'guardrails': guardrails,
    }


def format_4a_pov_plan_block(plan: dict[str, Any] | None) -> str:
    """Compact (~160-240 chars) Step 4A director POV recommendation block."""
    if not isinstance(plan, dict) or not plan.get('recommended_person'):
        return ''
    return (
        f"## 本章人称与视角自动预判（4A 导演决策参考）\n"
        f"- 建议本章主视角模式：`{plan['recommended_person']}`（{plan.get('mode_label', '')}）——{plan.get('rationale', '')}\n"
        f"- 逐场/节点切换建议：{plan.get('scene_switching_hint', '')}\n"
        f"- 视角切换边界：{plan.get('guardrails', '')}"
    )


def format_scene_pov_directive(
    scene_pov_mode: Any,
    *,
    scene_pov: str = '',
    main_pov_name: str = '',
) -> str:
    """Compile a single scene's `scene_pov_mode` + `scene_pov` into one crystal-clear Step 5A line."""
    mode = normalize_scene_pov_mode(scene_pov_mode)
    target = str(scene_pov or '').strip() or main_pov_name or '主角'
    if not mode:
        return ''
    if mode == 'third_omniscient':
        return f'第三人称全知 / 弹性视角（以「{target}」为主轴，他人心思优先借话锋与实事透出，仅关键反差处极简点一两句，不逐人播报心理）'
    if mode == 'third_limited':
        return f'第三人称限知视角（紧跟「{target}」眼耳与所知，他人心思凭言行揣摩）'
    if mode == 'secondary_pov_cut':
        return f'独立副视角短切【{target}】（以 `***` 另起短场，前 3 句定清「{target}」在哪、正做什么，只写其所知，不复述主视角已演内容）'
    if mode == 'first_insert':
        return f'显式人称混用·独立第一人称「我」强情绪节点【{target}】（以 `***` 独立分场，本场全程用「我」直接推进，不与第三人称同段混写）'
    if mode == 'second_insert':
        return '显式人称混用·独立第二人称「你」短沉浸节点（以 `***` 独立分场，本场用「你」推进，写完即回主线）'
    return f'{mode}（视角：{target}）' if scene_pov else mode


def check_same_paragraph_person_drift(
    text: str,
    *,
    narrative_person: str = '',
    pov_name: str = '',
) -> list[dict[str, Any]]:
    """Zero-token deterministic detector for unmarked same-paragraph person drift (`我` vs `他/她` outside quotes).

    Legal cross-person switches across explicit `***` / blank-line scene breaks (`first_insert` / `second_insert`)
    are NEVER flagged; ONLY mixing narrator `我` and third-person protagonist inside the SAME paragraph is flagged!
    """
    issues: list[dict[str, Any]] = []
    np = str(narrative_person or '').strip().lower()
    paras = [p.strip() for p in re.split(r'\n\s*\n', str(text or '').strip()) if p.strip()]
    for idx, p in enumerate(paras, 1):
        if p in ('***', '---', '———') or len(p) < 12:
            continue
        narr = _DIALOGUE_STRIP_RE.sub('', p)
        if len(narr.strip()) < 10:
            continue
        has_first = bool(_NARRATOR_FIRST_RE.search(narr))
        has_third_self = bool(pov_name and pov_name in narr and _NARRATOR_THIRD_MIND_RE.search(narr))
        if has_first and has_third_self:
            issues.append({
                'code': 'BLIND_SAME_PARAGRAPH_PERSON_DRIFT',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': narr[:60],
                'diagnosis': '同一自然段的叙述语中同时混用了第一人称「我」与第三人称主角视角；人称切换须放在明确分场或 `***` 节点，严禁同段混漂。',
            })
        elif np == 'first' and has_third_self and not has_first:
            issues.append({
                'code': 'BLIND_SAME_PARAGRAPH_PERSON_DRIFT',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': narr[:60],
                'diagnosis': f'全书锁定第一人称「我」，本段叙述却漂移为第三人称写「{pov_name}」，请统一回第一人称「我」。',
            })
    return issues
