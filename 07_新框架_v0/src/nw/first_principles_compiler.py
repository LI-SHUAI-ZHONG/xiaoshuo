"""First-Principles Narrative Compiler (Step 4C Epistemic Strip & Causal-Entropy Collapse + Step 5B Subtraction Contract).

Implements the physical representation firewall between upstream director design (Steps 1–4B)
and downstream prose performance / verification (Steps 5A–6B):

1. Epistemic & Static-Badge Physical Isolation (Law 3 / 段落25项 #9, #21, #24):
   - Strips `author_only` secrets and non-POV hidden motives so the writer cannot explain them.
   - Strips uncontested zero-entropy storage containers (`油纸`, `贴身衣袋`, `门闩`, `窗布`) and
     untouched static scar/prop badges (`虎口旧烫疤`) from writer-facing anchors so the LLM
     is not baited into CCTV prop-stuffing or eye-scan card-checking (`视线扫过旧烫疤`).
   - Scrubs abstract crowd-baiting evaluation phrases (`成色过七成`, `震惊全场`) from writer
     cues so the LLM does not invent nameless crowd mouthpieces (`有人脱口低呼`).

2. Risk-Adaptive Causal-Entropy Collapse W(b) (Law 1 / 段落25项 #13, #14, #16, #25):
   - `high_risk_continuous`: Protects life-or-death stealth/pursuit/escape continuity (`死里逃生`
     real-time sensory chain — strictly forbids 1-line teleport jumps).
   - `vector_transition` / zero-risk exits: Collapses spatial travel & exiting into a crisp
     directional vector (`便向某处赶去` or direct location entry).
   - `courtesy_handoff_cue`: Shifts pill/token/gift handoffs from pocket-stuffing mechanics
     to human courtesy, form of address, and social footing (`收到丹药重要的是客气`).
   - `decisive_step_cue`: Lands static-object / strike outcomes in one decisive threshold step.

3. Dormant `07` 25-Passage-Craft & Multi-Camera Relay Bridge (Law 5):
   - Connects `nw.passage_catalog.OBSERVATIONS` & `nw.materials.passage_sequence.ROLES`
     into a 2–4 beat flowing `camera_sequence` per scene (never locking a chapter/scene to one shot).

4. Canonical Unified Review Error-Code Registry (Axiom 8):
   - Single source of truth linking `blind_reader_critic.py`, `five_ring_engine.py`,
     `pre_review_gate.py`, and `novel_scene.py` with zero dead/mismatched codes.
"""
from __future__ import annotations

from copy import deepcopy
import json
import re
from typing import Any

from nw.materials.passage_sequence import ROLES as PASSAGE_SEQUENCE_ROLES
from nw.passage_catalog import OBSERVATIONS as PASSAGE_25_OBSERVATIONS

# ══════════════════════════════════════════════════════════════════════════════
# AXIOM 8: SINGLE SOURCE OF TRUTH FOR ALL V1–V8 DETERMINISTIC REVIEW CODES
# ══════════════════════════════════════════════════════════════════════════════

CANONICAL_BLIND_AND_RING_REVIEW_CODES: frozenset[str] = frozenset({
    # V1: Five shells of disguised narrator/mind/eye-scan/crowd/tail explanation
    'BLIND_DISGUISED_EYE_SCAN_EXPLANATION',
    'BLIND_NAMELESS_CROWD_COMMENTARY',
    'RING4_POST_FACT_EXPLANATION_TAIL',
    # V2: Risk-speed conservation (zero-risk prop/travel bloat vs skipped high-risk survival)
    'RING4_ZERO_RISK_CHORE_BLOAT',
    'RING4_ZERO_RISK_PROP_STORAGE_BLOAT',
    'RING4_TRAVEL_PROCESS_PADDING',
    'RING4_HIGH_RISK_ESCAPE_SKIPPED',
    # V3: Direct location-into-person & pure real-time immediacy
    'BLIND_EMPTY_SCENERY_OPENING',
    # V4: Social courtesy, functional dialogue aftereffect & etiquette
    'BLIND_MECHANICAL_POLITE_CLICHE',
    # V5: Action-speech-perception closed loop
    'RING4_HOLLOW_ADJECTIVE_OR_DRAGGED_RESULT',
    'BLIND_OMNISCIENT_POV_LEAK',
    'BLIND_SAME_PARAGRAPH_PERSON_DRIFT',
    # V6: Micro-expression fraction telemetry & flat emotion adjective labels
    # V7: Multi-camera, 7-method paragraph separation & combat POV purity
    'BLIND_COMBAT_OPPONENT_MIND_HOP',
    'RING4_STICKY_OR_CONJOINED_PARAGRAPH',
})

SEVEN_PARAGRAPH_CRAFT_CUE: str = (
    '七法自然段呼吸，可随这场戏取用：'
    '①开篇或换场地点可用精炼短段独立定场；'
    '②视线转向别处时可另起一段；'
    '③人物的行动与对方的反应可连写也可分开；'
    '④对话一人一轮独立成段；'
    '⑤结果需要重音时，可以让事情落定的那句动作或对白独立成段；'
    '⑥独处时可跟着一个念头往下写；'
    '⑦普通转场可以直接从新地点写起。'
)

CANONICAL_BLIND_AND_RING_ADVISORY_CODES: frozenset[str] = frozenset({
    'BLIND_NARRATOR_EXPOSITION',
    'BLIND_PRESENT_TENSE_CLUTTER',
    'BLIND_EMOTION_LABEL_OR_TELEMETRY',
    'RING4_HANDOFF_MISSING_COURTESY',
    'RING4_STANDUP_WITHOUT_SPEECH',
    'RING4_TALK_WHILE_ACTING',
    'BLIND_RARE_OBSCURE_CHARS',
    'BLIND_GLOOMY_RARE_DICTION_CLUSTER',
    'RING4_PASSIVE_LOOK_NO_RESPONSE',
})

# ══════════════════════════════════════════════════════════════════════════════
# STEP 4C REGEXES: ZERO-ENTROPY CONTAINERS, STATIC BADGES & RISK SIGNALS
# ══════════════════════════════════════════════════════════════════════════════

_HIGH_RISK_SURVIVAL_RE = re.compile(
    r'(?:死里逃生|潜行|追兵|追杀|暗沟|屏息|避险|铁钟|火把逼近|脚步声逼近|伏击|设伏|突围|绝境|'
    r'带伤潜|隐蔽撤|生死一线|致命|反噬|密室勘验|拆弹|狙击)'
)
_THEFT_OR_SEARCH_CONTEST_RE = re.compile(r'(?:搜身|掉包|摸走|偷换|割破衣袋|翻查包袱|渗血露底|破洞)')
_ZERO_ENTROPY_CONTAINER_ANCHOR_RE = re.compile(
    r'^(?:干净)?(?:油纸|油纸包|贴身衣袋|衣袋|袖袋|口袋|包袱皮|门闩|窗布|茶碗盖|册子封皮|抹布|竹竿)$'
)
_ZERO_ENTROPY_STORAGE_CLAUSE_RE = re.compile(
    r'(?:把[^，。；\n]{1,12}放回油纸|扯过[^，。；\n]{0,8}油纸[^，。；\n]{0,14}包好|'
    r'揣进贴身衣袋|压进衣袋最里层|塞进衣袋深处|合上半页册子|折好油纸)'
)
_STATIC_SCAR_OR_BADGE_RE = re.compile(r'(?:虎口[^，。；\n]{0,6}(?:旧)?烫疤|旧烫疤|旧伤疤|陈年旧疤|胎记)')
_EYE_SCAN_SCAR_CLAUSE_RE = re.compile(
    r'(?:多看了[他她][一两]眼[，,]?\s*)?(?:视线|目光)(?:特意)?(?:扫过|落在|掠过)[他她]?[^，。；\n]{0,14}(?:旧烫疤|伤疤|旧疤|胎记)[，,]?'
)
_CROWD_BAIT_EVAL_RE = re.compile(
    r'(?:成色(?:怕是)?过[一二三四五六七八九十\d]+成|震惊全场|全场倒吸凉气|引得众人惊呼)'
)
_HANDOFF_ACTION_RE = re.compile(
    r'(?:递给|接过|发给|赐予|交到[^，。；\n]{1,6}手里|领到|领了[^，。；\n]{0,8}(?:牌|丹|令|契|帖)|双手奉上|收下[^，。；\n]{0,8}(?:丹|牌|礼|药|卷))'
)
_DECISIVE_APPARATUS_RE = re.compile(
    r'(?:测力碑|石碑|验丹|丹炉|炸炉|法器崩|阵盘裂|一拳轰|一剑劈|当场崩裂|承受不住)'
)


def select_passage_25_operations_for_scene(
    sc: dict[str, Any],
    *,
    is_wide_stage: bool = False,
    is_high_risk: bool = False,
    is_solo: bool = False,
    has_handoff: bool = False,
    has_inquiry: bool = False,
) -> list[str]:
    """Select 2–4 concrete operations from `07`'s 25 Passage Craft catalog for this scene."""
    ops: list[str] = []
    # Always ground entry in ongoing human activity (#2 ongoing_activity)
    if 'ongoing_activity' in PASSAGE_25_OBSERVATIONS:
        ops.append(f"点地入人（{PASSAGE_25_OBSERVATIONS['ongoing_activity'][0]}）")
    if is_wide_stage:
        if 'procedure_branch' in PASSAGE_SEQUENCE_ROLES:
            ops.append('先示范后分岔（旁人测试从快、配角立标尺，到主角放缓作转折）')
        if 'focus_relay' in PASSAGE_SEQUENCE_ROLES:
            ops.append('循细节转焦（顺主角视线扫关键人物抓眼站位，再转焦收台上/他方眼神反应）')
        if 'authority_response' in PASSAGE_25_OBSERVATIONS:
            ops.append(f"借反应显地位（{PASSAGE_25_OBSERVATIONS['authority_response'][0]}）")
    elif is_high_risk:
        if 'sensory_evidence' in PASSAGE_25_OBSERVATIONS:
            ops.append(f"感官确证（{PASSAGE_25_OBSERVATIONS['sensory_evidence'][0]}，敌退与安全凭眼耳痕迹确认）")
        if 'action_completion' in PASSAGE_25_OBSERVATIONS:
            ops.append(f"一步到位（{PASSAGE_25_OBSERVATIONS['action_completion'][0]}）")
    elif is_solo:
        if 'expectation_reveal' in PASSAGE_25_OBSERVATIONS:
            ops.append(f"旧经验引新判断（{PASSAGE_25_OBSERVATIONS['expectation_reveal'][0]}，围绕手头实物推演下一步破局）")
    else:
        if has_inquiry and 'professional_voice' in PASSAGE_25_OBSERVATIONS:
            ops.append(f"职业认知台词（{PASSAGE_25_OBSERVATIONS['professional_voice'][0]}）")
        if 'dialogue_turn' in PASSAGE_25_OBSERVATIONS:
            ops.append(f"对白当场成事（{PASSAGE_25_OBSERVATIONS['dialogue_turn'][0]}）")
        if 'focus_relay' in PASSAGE_SEQUENCE_ROLES:
            ops.append('目光凝视转场（借关键人物眼光落点带出紧扣后文的思想伏笔）')
    if has_handoff and 'object_transfer' in PASSAGE_25_OBSERVATIONS:
        ops.append(f"交接重人情（{PASSAGE_25_OBSERVATIONS['object_transfer'][0]}，突出称呼礼数与客气分寸，省去装袋收纳碎步）")
    if 'paragraph_turn' in PASSAGE_25_OBSERVATIONS:
        ops.append(f"七法分段停顿（{PASSAGE_25_OBSERVATIONS['paragraph_turn'][0]}：随地点、人物与叙述重心分段）")
    elif 'local_handoff' in PASSAGE_25_OBSERVATIONS:
        ops.append(f"落定即收笔（{PASSAGE_25_OBSERVATIONS['local_handoff'][0]}，关键结果成立即止）")
    return ops[:4]


def build_multi_camera_sequence(
    sc: dict[str, Any],
    *,
    narrative_person: str = 'third_limited',
    allow_l2_closeup: bool = False,
    is_wide_stage: bool = False,
    is_high_risk: bool = False,
    is_solo: bool = False,
) -> list[str]:
    """Build an explicit 2–4 shot flowing camera vector sequence within a single scene (Law 5)."""
    seq: list[str] = []
    if is_wide_stage:
        seq.append('镜头1[地点短段定场＋群像活气]：新场地可用精炼短段独立定场，下一段切入已在运转的人群秩序')
        seq.append('镜头2[变速对比推进]：他人流程概要快进＋有分量的配角先亮标尺，轮到主角自然降速放大')
        seq.append('镜头3[视线转焦分段]：顺主角目光抓关键人物站位特征，视线转向另一方反应时自然换段')
        if allow_l2_closeup and narrative_person == 'third_omniscient':
            seq.append('镜头4[受权L2短贴身＋独句结果]：给核心复现角色一拍克制反差，关键结果独句落定后换段接人物开口')
        else:
            seq.append('镜头4[独句结果＋换人互动]：关键动作独句落出硬结果，他人反应与开口另起新段，离场单句方向矢量成桥')
    elif is_high_risk:
        seq.append('镜头1[环境警觉短段]：短段锚定险地方位与异常声响，紧贴视角人物眼耳触觉')
        seq.append('镜头2[跟随连续避险慢镜]：保持时间连续完整，逐拍分镜演实潜行/拆招/死里逃生的应对过程')
        seq.append('镜头3[痕迹确证＋单句撤离]：凭亲眼所见痕迹确认危机退去，脱离险境后单句方向矢量转场')
    elif is_solo:
        seq.append('人物独处时，叙述可以停在一件牵动他的事上，也可以简短带过。')
    else:
        seq.append('镜头1[地点短段定场→活人正事]：开场或换场先用精炼短段锚定新地点，再落入场内人物正在忙的实务')
        seq.append('镜头2[主观看向→换段回应]：主角看向对方或递交器物，对方回应与动作切换另起自然段')
        if allow_l2_closeup and narrative_person == 'third_omniscient':
            seq.append('镜头3[L2一拍表里反差]：对核心关键人物可给一笔表面客套与暗中心思的微反差，对手意图全靠现场言行自然流露')
    return seq


def compile_step4c_scene_projection(
    sc: dict[str, Any],
    *,
    narrative_person: str = 'third_limited',
    is_opening_scene: bool = False,
    forbidden_terms: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Step 4C Deterministic Compiler: transform one Step 4B scene dict into a clean, leak-free,
    entropy-pruned writer projection dict (0 LLM calls)."""
    out = deepcopy(sc) if isinstance(sc, dict) else {}
    forbid = [str(x).strip() for x in (forbidden_terms or ()) if len(str(x or '').strip()) >= 2]

    stage_blob = ' '.join(
        str(out.get(k) or '')
        for k in ('scene_header', 'camera_direction', 'cast_alive_state', 'present_and_intent')
    )
    act_key = 'action_and_natural_turn' if out.get('action_and_natural_turn') else 'action_and_drama_flow'
    act_txt = str(out.get(act_key) or '')
    dlg_txt = ' '.join(
        str(out.get(k) or '')
        for k in ('dialogue_filter_result', 'dialogue_register_and_subtext', 'dialogue_subtext_anchors')
    )
    full_blob = f'{stage_blob} {act_txt} {dlg_txt}'
    contest_storage = bool(_THEFT_OR_SEARCH_CONTEST_RE.search(full_blob))

    # 1. Classify Risk-Continuity Level (Law 1 & Law 5)
    mode_raw = str(out.get('narrative_mode') or '').strip()
    is_bridge = any(k in mode_raw for k in ('极简过门', '概要', '省略', '掠过', '快进'))
    is_high_risk = bool(_HIGH_RISK_SURVIVAL_RE.search(full_blob)) and not is_bridge
    has_active_crowd = any(
        k in stage_blob for k in ('演武', '大坪', '广场', '议事大堂', '族会', '大比', '百人', '众人', '全场', '围观', '闹市', '拍卖', '竞标会')
    ) or any(k in act_txt for k in ('全场议论', '众人围观', '台下众人', '轮番上台'))
    is_solo_setting = any(
        k in stage_blob for k in ('独处', '独自', '一人', '闭门', '分离后', '回院', '炭棚', '柴棚', '出租屋', '单人房')
    ) and not any(k in stage_blob for k in ('众人', '百人', '全场', '围观', '多人'))
    is_wide_stage = has_active_crowd and not is_solo_setting
    is_solo = (is_solo_setting or any(k in full_blob for k in ('独处', '独自', '回院清点', '回院修炼'))) and not is_high_risk and not is_wide_stage

    if is_bridge:
        risk_level = 'vector_transition'
    elif is_high_risk:
        risk_level = 'high_risk_continuous'
    else:
        risk_level = 'standard_live'
    out['risk_continuity_level'] = risk_level

    # 2. Strip zero-entropy storage clauses, unmentioned eye-scan scar badges & crowd-baiting evaluation phrases
    scar_explicitly_spoken = bool(_STATIC_SCAR_OR_BADGE_RE.search(dlg_txt))
    if act_txt:
        cleaned_act = act_txt
        if not contest_storage:
            cleaned_act = _ZERO_ENTROPY_STORAGE_CLAUSE_RE.sub('', cleaned_act)
        if not scar_explicitly_spoken:
            cleaned_act = _EYE_SCAN_SCAR_CLAUSE_RE.sub('', cleaned_act)
        cleaned_act = _CROWD_BAIT_EVAL_RE.sub('显出真章', cleaned_act)
        cleaned_act = re.sub(r'显出真章(?:[、，,]显出真章)+', '显出真章', cleaned_act)
        cleaned_act = re.sub(r'[，、；]{2,}', '，', cleaned_act).strip(' ，、；')
        out[act_key] = cleaned_act
        if act_key == 'action_and_natural_turn' and out.get('action_and_drama_flow'):
            out['action_and_drama_flow'] = cleaned_act

    if sdelta := str(out.get('state_delta') or '').strip():
        sdelta_clean = _CROWD_BAIT_EVAL_RE.sub('验出真本事', sdelta)
        if not contest_storage:
            sdelta_clean = _ZERO_ENTROPY_STORAGE_CLAUSE_RE.sub('', sdelta_clean)
        if not scar_explicitly_spoken:
            sdelta_clean = _EYE_SCAN_SCAR_CLAUSE_RE.sub('', sdelta_clean)
        out['state_delta'] = sdelta_clean.strip(' ，、；')

    # 3. Physically strip zero-entropy container props & unmentioned static scar badges from anchors
    for list_key in ('concrete_anchors', 'key_plot_actions'):
        raw_val = out.get(list_key)
        if isinstance(raw_val, list):
            items = [str(x).strip() for x in raw_val if str(x or '').strip()]
        elif isinstance(raw_val, str) and raw_val.strip():
            items = [x.strip() for x in re.split(r'[；;、｜|]', raw_val) if x.strip()]
        else:
            continue
        kept_items: list[str] = []
        for it in items:
            if not contest_storage and (
                _ZERO_ENTROPY_CONTAINER_ANCHOR_RE.match(it)
                or bool(_ZERO_ENTROPY_STORAGE_CLAUSE_RE.search(it))
                or any(tok == it for tok in ('油纸', '贴身衣袋', '衣袋', '名册', '半页册子'))
            ):
                continue
            if not scar_explicitly_spoken and _STATIC_SCAR_OR_BADGE_RE.search(it):
                continue
            if forbid and any(ft in it for ft in forbid):
                continue
            kept_items.append(it)
        out[list_key] = kept_items

    # 4. Attach Social Courtesy Handoff Slot & Decisive One-Step Landing Slot & Travel Vector Slot
    has_handoff = bool(_HANDOFF_ACTION_RE.search(full_blob))
    has_inquiry = any(k in full_blob for k in ('询问', '打听', '探问', '请教', '发问', '问起'))
    has_apparatus = bool(_DECISIVE_APPARATUS_RE.search(full_blob))

    editorial_directives: list[str] = []
    if risk_level == 'high_risk_continuous':
        editorial_directives.append('高危连续慢镜：紧贴视角人物眼耳感官连续写透避险与脱身全过程，保持时空连贯完整，安全与敌退凭现场观察痕迹确认')
    elif risk_level == 'vector_transition':
        editorial_directives.append('零熵过门：仅用 1 句方向矢量（如“便向某处赶去”）或手头活计跨过时空，省去沿路行走细节')
    else:
        editorial_directives.append('移动零废步：入场直给地点与活人正事，离场与赶路仅写“便向某处赶去”，省去穿人群与走到出口的中间步骤')

    if has_handoff:
        out['courtesy_handoff_cue'] = '物件交接重在人情客气、得体称呼与双方位阶分寸反应，省去放回油纸、包好揣进衣袋等收纳动作'
        editorial_directives.append(out['courtesy_handoff_cue'])
    if has_apparatus:
        out['decisive_step_cue'] = '关键爆发一步落出承受不住或当场成立的最终结果，把留白气口直接交给场内关键人物开口'
        editorial_directives.append(out['decisive_step_cue'])

    allow_l2 = (
        narrative_person == 'third_omniscient'
        and any(k in full_blob for k in ('授权', 'L2', '贴身', '爱人', '女主', '长老', '家主', '宿敌', '表里反差'))
        and not (is_high_risk and '亲自' in full_blob)
    )
    out['camera_sequence'] = build_multi_camera_sequence(
        out,
        narrative_person=narrative_person,
        allow_l2_closeup=allow_l2,
        is_wide_stage=is_wide_stage,
        is_high_risk=is_high_risk,
        is_solo=is_solo,
    )
    out['passage_25_ops'] = select_passage_25_operations_for_scene(
        out,
        is_wide_stage=is_wide_stage,
        is_high_risk=is_high_risk,
        is_solo=is_solo,
        has_handoff=has_handoff,
        has_inquiry=has_inquiry,
    )
    out['step4c_editorial_contract'] = '；'.join(editorial_directives)
    return out


def _needs_step4c_epistemic_strip(sc: dict[str, Any]) -> bool:
    """Return True when a directed scene carries zero-entropy prop clutter, eye-scan scar badges, or crowd-bait phrases."""
    act = str(sc.get('action_and_natural_turn') or sc.get('action_and_drama_flow') or '')
    sdelta = str(sc.get('state_delta') or '')
    blob = f'{act} {sdelta}'
    if _ZERO_ENTROPY_STORAGE_CLAUSE_RE.search(blob) or _EYE_SCAN_SCAR_CLAUSE_RE.search(blob) or _CROWD_BAIT_EVAL_RE.search(blob):
        return True
    for list_key in ('concrete_anchors', 'key_plot_actions'):
        raw_val = sc.get(list_key)
        items = raw_val if isinstance(raw_val, list) else ([raw_val] if isinstance(raw_val, str) and raw_val.strip() else [])
        for it in items:
            s = str(it or '').strip()
            if not s:
                continue
            if (
                _ZERO_ENTROPY_CONTAINER_ANCHOR_RE.match(s)
                or _ZERO_ENTROPY_STORAGE_CLAUSE_RE.search(s)
                or _STATIC_SCAR_OR_BADGE_RE.search(s)
                or s in ('油纸', '贴身衣袋', '衣袋', '名册', '半页册子')
            ):
                return True
    return False


def compile_step4c_script_list(
    script: list[dict[str, Any]],
    *,
    narrative_person: str = 'third_limited',
    is_opening_chapter: bool = False,
    forbidden_terms: list[str] | tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Run Step 4C deterministic projection across all scenes in `chapter_script`."""
    projected: list[dict[str, Any]] = []
    for idx, sc in enumerate(script or (), 1):
        if not isinstance(sc, dict):
            continue
        if sc.get('action_and_natural_turn') and not _needs_step4c_epistemic_strip(sc):
            # Clean director-authored events stay minimal without injecting extra staging keys.
            projected.append(deepcopy(sc))
            continue
        sc_mode = str(sc.get('scene_pov_mode') or '').strip().lower()
        eff_person = sc_mode if sc_mode in ('first', 'second', 'third_limited', 'third_omniscient') else narrative_person
        projected.append(
            compile_step4c_scene_projection(
                sc,
                narrative_person=eff_person,
                is_opening_scene=(is_opening_chapter and idx == 1),
                forbidden_terms=forbidden_terms,
            )
        )
    return projected


def scrub_static_badge_from_char_text(
    val: str,
    *,
    active_dialogue_blob: str = '',
) -> str:
    """Withhold static scar/container props from character card snippets unless spoken/contested in this scene."""
    txt = str(val or '').strip()
    if not txt:
        return ''
    if not _STATIC_SCAR_OR_BADGE_RE.search(active_dialogue_blob):
        # Remove scar clause segments so the writer isn't baited into '视线扫过他虎口那道旧烫疤'
        clauses = [c.strip() for c in re.split(r'([；;，,。])', txt) if c]
        kept: list[str] = []
        i = 0
        while i < len(clauses):
            seg = clauses[i]
            p = clauses[i + 1] if (i + 1 < len(clauses) and clauses[i + 1] in '；;，,。') else ''
            i += 2 if p else 1
            if _STATIC_SCAR_OR_BADGE_RE.search(seg):
                continue
            kept.append(seg + p)
        txt = ''.join(kept).strip(' ；;，,')
    return txt


# ══════════════════════════════════════════════════════════════════════════════
# STEP 5B: DEDICATED ZERO-OUTLINE BLIND SUBTRACTION & DE-EXPOSITION SURGICAL KNIFE
# ══════════════════════════════════════════════════════════════════════════════

STEP5B_BLIND_SUBTRACTION_SYSTEM_PROMPT = (
    '你是小说【第5B步·专职盲读减法与去解释主编】。你故意不看作者大纲，只站在“角色当下注意力焦点”与“挑剔付费读者”视角，'
    '对初稿执行**纯减法与凝练手术（严禁扩写新剧情，修改后总字数只减不增）**：\n'
    '动作、对白或内心已把一件事演清，后面只向读者再讲一次，可以删并。相同动作这次改变了危险、取舍或关系，就把变化留下。'
    '即使没有新的决定，一句平常话、一段回忆或一个动作也可能让人读懂当下的感情。保留第一次交代的事实和这样的变化。\n'
    '人物可以直说，可以独自想一会儿。保留原稿叙述口吻和不同人物的声音。认得说话人、读得清动作时，保留原有分段与呼吸。'
    '不补动作前置、感官步骤或物资账目。删句不要改写人名、称呼、地名、物名、数量、否定与先后关系。\n'
    '先决定这句话在小说里要不要留，然后再作文字编辑。仅把一条已经表达清楚的意思换成短句，会把重复本身留在原处。\n'
    '只交编辑改动：{"edits":[{"paragraph":0,"original":"该段全文","replacement":"删并后保留的文字，整段可删时为空串",'
    '"reader_evidence":"（可选）仅在删除重复意思时逐字摘录正文另一处原句；单纯删繁、去套话或修正外置旁观句务必直接省略此键，严禁在此填写编辑理由"}]}。'
    '段号从0开始，引用须来自这份正文。以删并为主，可为接句调整措辞，保住原意、说话人、主客体、否定和先后。原稿已妥则只回 PASS_UNTOUCHED。'
)


def apply_blind_editor_changes(source: str, reply: str, *, source_names: tuple[str, ...] = ()) -> tuple[str, list[dict]]:
    """Apply each anchored edit independently; retain an audit for the factual and literary review."""
    from nw.spot_fix import segment_prose

    if reply == 'PASS_UNTOUCHED':
        return source, []
    parsed = json.loads(reply)
    edits = parsed.get('edits') if isinstance(parsed, dict) else None
    if not isinstance(edits, list):
        raise ValueError('blind edits must be a list')
    paragraphs = segment_prose(source)
    changes, handoff = {}, []
    for edit in edits:
        if not isinstance(edit, dict):
            handoff.append({'status': 'unmatched'})
            continue
        index = edit.get('paragraph')
        replacement = edit.get('replacement')
        if type(index) is not int or not 0 <= index < len(paragraphs):
            handoff.append({'status': 'unmatched'})
            continue
        p = paragraphs[index]
        before = p['text']
        record = {'paragraph': index, 'original': before}
        raw_orig = edit.get('original')
        if (index in changes or not isinstance(replacement, str)
                or not isinstance(raw_orig, str) or before.strip() != raw_orig.strip()):
            handoff.append({**record, 'status': 'unmatched'})
            continue
        evidence = edit.get('reader_evidence')
        if evidence and (not isinstance(evidence, str) or not any(
                evidence in part for part in (source[:p['start']], replacement, source[p['end']:]))):
            handoff.append({**record, 'status': 'unmatched_evidence'})
            continue
        after = replacement.strip()
        if blind_edit_changes_name(before, after, source_names):
            handoff.append({**record, 'status': 'changed_source_name'})
            continue
        if after != before:
            changes[index] = after
            handoff.append({**record, 'replacement': after, 'status': 'applied'})
    if not changes:
        return source, handoff
    def visible_length(text: str) -> int:
        return sum(not ch.isspace() for ch in text)
    original_size = visible_length(source)
    deltas = {i: visible_length(after) - visible_length(paragraphs[i]['text']) for i, after in changes.items()}
    total = original_size + sum(deltas.values())
    while deltas and not (max(1, int(original_size * 0.55)) <= total <= original_size + 15):
        # Preserve unrelated anchored corrections when one proposed edit would replace most of the draft.
        candidate = (max if total > original_size + 15 else min)(deltas, key=deltas.get)
        total -= deltas.pop(candidate)
        del changes[candidate]
        for row in handoff:
            if row.get('status') == 'applied' and row['paragraph'] == candidate:
                row['status'] = 'length_guard'
                break
    if not changes:
        return source, handoff
    kept = [(p, changes.get(p['index'], p['text'])) for p in paragraphs if changes.get(p['index'], p['text'])]
    if not kept:
        raise ValueError('blind edit would remove the entire draft')
    pieces = []
    for p, text in kept:
        # Keep the original separator in front of each surviving paragraph.
        if pieces:
            pieces.append(source[paragraphs[p['index'] - 1]['end']:p['start']])
        pieces.append(text)
    return ''.join(pieces), handoff


def blind_edit_changes_name(original: str, edited: str, names: tuple[str, ...]) -> bool:
    """Detect local respelling of an attested name; deleting a whole mention is valid editing."""
    from difflib import SequenceMatcher

    reduced = [name for name in names if len(name) > 1 and edited.count(name) < original.count(name)]
    if not reduced:
        return False
    changes = SequenceMatcher(None, original, edited, autojunk=False).get_opcodes()
    for name in reduced:
        start = original.find(name)
        while start >= 0:
            end = start + len(name)
            for op, left, right, new_left, new_right in changes:
                if left >= end:
                    break
                if op == 'insert' and start < left < end and edited[new_left:new_right].isalnum():
                    return True
                if op != 'replace' or left < start or right > end:
                    continue
                replacement = edited[new_left:new_right]
                if (left != start or right != end) and replacement.isalnum():
                    variant = original[start:left] + replacement + original[right:end]
                    if variant not in original or variant in names:
                        return True
                if left == start and right == end and replacement in names and replacement != name:
                    return True
            start = original.find(name, end)
    return False


def build_step5b_blind_subtraction_messages(
    draft_text: str,
    *,
    pov_name: str = '',
    source_names: tuple[str, ...] = (),
    diction_profile: dict[str, Any] | None = None,
    detected_issues: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Build zero-outline Step 5B Blind Subtraction Editor messages."""
    parts: list[str] = []
    if pov_name:
        parts.append(f'【当前视角人物】{pov_name}（严格贴合其当下感官与注意力焦点，不越界解说他人内心）')
    if present_names := [name for name in source_names if name and name in draft_text]:
        parts.append('【原稿已出现的专名写法】' + '、'.join(present_names))
    if isinstance(diction_profile, dict) and diction_profile:
        cue = str(diction_profile.get('cue') or '').strip()
        if reviewer_words := str(diction_profile.get('review_word_guidance') or '').strip():
            cue = cue.removesuffix(reviewer_words).rstrip('；; ')
        if cue:
            parts.append(f'【本流派普通措辞参考】{cue}')
    if detected_issues:
        lines = [
            f"- 第{it.get('paragraph_index', 0)}段 [{it.get('code', '')}] 「{str(it.get('excerpt') or '')[:60]}」"
            for it in detected_issues[:10]
            if isinstance(it, dict)
        ]
        if lines:
            parts.append('【机检提供的位置线索】逐处回到上下文判断；保留叙事上起作用的段落。\n' + '\n'.join(lines))
    from nw.spot_fix import segment_prose
    numbered = '\n\n'.join(f"[P{p['index']}] {p['text']}" for p in segment_prose(draft_text))
    parts.append('【待做减法削赘的初稿正文】段号只用于定位，original 引段落文字，不含段号。\n' + numbered)
    return [
        {'role': 'system', 'content': STEP5B_BLIND_SUBTRACTION_SYSTEM_PROMPT},
        {'role': 'user', 'content': '\n\n'.join(parts)},
    ]
