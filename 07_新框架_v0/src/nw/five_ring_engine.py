"""Five-Ring Narrative Engine (五环创作引擎 · Ring 2 / Ring 3 / Ring 4 Runtime Core).

Solves the two historical dead-ends structurally:
  - Avoids Dead-End A (piling negative ban-word walls & chore checklists into one 15k prompt).
  - Avoids Dead-End B (leaving Step 5 unguided for a raw LLM to write average fluff).

Implements:
  - Ring 2 (`audit_event_convergence_cast`, `prune_chapter_script_chores`, `classify_narrative_unit`):
      1. Event-convergence cast gate (every entering character brings active business + shared event + exit;
         offscreen supporting processes enter ONLY as collision results).
      2. Editorial chore pruner (protects immediate-danger survival & protagonist solo high-value thinking,
         collapses zero-risk aftermath chores/laundry/door-bolting/walking/pleasantries into 0 words or 1-line bridge).
      3. Static/Dynamic/Anchor 3-Network slicing into 5 isolated Narrative Unit types × 6 Role-Tiered Camera Modes.
  - Ring 3 (`compile_unit_positive_recipe`):
      Assembles per-unit POSITIVE craft recipes (including the 4 Fine-Grained Functional Dialogue Recipes,
      6 Camera Modes, and genre bridge/artistry cues) with zero cross-unit contamination.
  - Ring 4 (`audit_ring4_crispness_and_dialogue`, `build_ring4_refiner_messages`):
      Deterministic detector + positive refiner for L1/L2 dialogue artistry, 1-2 sentence crisp outcome landing,
      stand-up-must-speak, '看向' mandatory response, anti-talking-while-acting, and zero post-fact explanation tail.
"""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from nw.runtime_craft_knowledge import SIX_CAMERA_MODES

# ══════════════════════════════════════════════════════════════════════════════
# RING 2A & 2B: EVENT-CONVERGENCE GATE & ZERO-RISK CHORE PRUNER
# ══════════════════════════════════════════════════════════════════════════════

_IMMEDIATE_DANGER_RE = re.compile(
    r'(?:追杀|追兵|伏击|设伏|死斗|搏杀|厮杀|围杀|突围|火把逼近|铁钟急响|屏息避|生死|绝境|反杀|暗中偷看|窥战|破境试错|炸炉|反噬)'
)
_SOLO_HIGH_VALUE_RE = re.compile(
    r'(?:清点|推演|钻研|复盘|盘算|权衡|高价值|破局|瓶颈|异晶|灵髓|功法|神通|底牌|药力|账目|分离后|独自思索|暗下定计)'
)
# Zero-risk aftermath housework / laundry / door-bolting / step-by-step walking chores
_ZERO_RISK_CHORE_CLAUSE_RE = re.compile(
    r'(?:洗净?(?:铁镐|工具|血迹|泥污)|用竹竿取下[^，。；\n]{1,12}|裹上石块沉入[^，。；\n]{1,12}|'
    r'换下血衣[^，。；\n]{0,10}|站(?:在)?墙角静立听风|插(?:好|上)门闩[^，。；\n]{0,12}|拉(?:上|紧)窗布|'
    r'吹灭油灯|挑亮油灯|拨开石屑|绕好麻绳|洗漱更衣|叠好被褥|打招呼寒暄天气)'
)


def audit_event_convergence_cast(card: dict[str, Any]) -> list[str]:
    """Ring 2A: Verify entering non-POV characters converge via concrete events/errands and have exit trajectories."""
    advisories: list[str] = []
    if not isinstance(card, dict):
        return advisories
    pov_id = str(card.get('pov') or '').strip()
    stakes = card.get('cast_stakes_and_cognition') or card.get('cast_stakes_and_hierarchy') or ()
    if not isinstance(stakes, list):
        return advisories
    for row in stakes:
        if not isinstance(row, dict):
            continue
        cid = str(row.get('char_id') or '').strip()
        nm = str(row.get('name') or cid).strip()
        tier = str(row.get('tier_and_stance') or row.get('tier_role') or '')
        if not nm or cid == pov_id or '主角' in tier:
            continue
        errand = str(
            row.get('own_errand_converging_here')
            or row.get('ongoing_affair_and_stake')
            or row.get('interest_and_goal')
            or row.get('scene_stake_and_resistance')
            or ''
        ).strip()
        exit_dest = str(
            row.get('shared_history_or_exit')
            or row.get('exit_choice')
            or row.get('perceived_other_and_history')
            or ''
        ).strip()
        if not errand:
            advisories.append(f'角色「{nm}」缺少自身正事与事件交汇起因（own_errand_converging_here），防凭空冒出站桩。')
        if not exit_dest:
            advisories.append(f'角色「{nm}」缺少共有旧事或办完事后的离场去向（shared_history_or_exit）。')
    return advisories


def prune_scene_zero_risk_chores(sc: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Ring 2B: Strip zero-risk housework/chore clauses from a scene while strictly protecting
    true immediate-danger survival processes and protagonist autonomous solo thinking."""
    out = deepcopy(sc)
    pruned_items: list[str] = []
    act_key = 'action_and_natural_turn' if out.get('action_and_natural_turn') else 'action_and_drama_flow'
    raw_act = str(out.get(act_key) or '').strip()
    if not raw_act:
        return out, pruned_items

    clauses = [c.strip() for c in re.split(r'([。；！？])', raw_act) if c]
    rebuilt: list[str] = []
    idx = 0
    while idx < len(clauses):
        seg = clauses[idx]
        punct = clauses[idx + 1] if (idx + 1 < len(clauses) and clauses[idx + 1] in '。；！？') else ''
        idx += 2 if punct else 1
        sub_clauses = [s.strip() for s in seg.split('，') if s.strip()]
        kept_subs: list[str] = []
        for sub in sub_clauses:
            has_chore = bool(_ZERO_RISK_CHORE_CLAUSE_RE.search(sub))
            has_danger = bool(_IMMEDIATE_DANGER_RE.search(sub))
            has_solo_mind = bool(_SOLO_HIGH_VALUE_RE.search(sub))
            if has_chore and not has_danger and not has_solo_mind:
                pruned_items.append(sub)
            else:
                kept_subs.append(sub)
        if kept_subs:
            rebuilt.append('，'.join(kept_subs) + (punct or '。'))

    cleaned_act = ''.join(rebuilt).strip()
    if pruned_items:
        if cleaned_act:
            out[act_key] = cleaned_act
            if act_key == 'action_and_natural_turn' and out.get('action_and_drama_flow'):
                out['action_and_drama_flow'] = cleaned_act
        else:
            # Entire scene was pure zero-risk housework -> collapse into a 1-sentence bridge!
            out['narrative_mode'] = '极简过门'
            out[act_key] = '零风险善后琐事一句带过，直接切入下一处正事现场。'
        prev_skip = str(out.get('compressed_skip') or '').strip()
        skip_note = '零风险善后杂务从略（' + '、'.join(pruned_items[:3]) + '）'
        out['compressed_skip'] = skip_note if prev_skip in ('', '无', '无。') else f'{prev_skip}；{skip_note}'
    return out, pruned_items


def prune_chapter_script_chores(script: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Apply Ring 2B zero-risk chore pruning across a full `chapter_script`."""
    cleaned: list[dict[str, Any]] = []
    all_pruned: list[str] = []
    for sc in (script or ()):
        if not isinstance(sc, dict):
            continue
        new_sc, p_list = prune_scene_zero_risk_chores(sc)
        cleaned.append(new_sc)
        all_pruned.extend(p_list)
    return cleaned, all_pruned


# ══════════════════════════════════════════════════════════════════════════════
# RING 2C & RING 3: 5 NARRATIVE UNITS × 6 CAMERA MODES × 4 DIALOGUE RECIPES
# ══════════════════════════════════════════════════════════════════════════════

FOUR_DIALOGUE_RECIPES: dict[str, str] = {
    'DLG_A_FAMILIAR_KIN': (
        '【对话配方A·自己人/亲友故交】开口自带以前共有旧事与亲疏温度；若配角从幕后携受挫/成败结果撞入，'
        '直奔结果不说教，配角当场定下自己的后续选择（如上山采药/另寻门路）利落离场，把主线决断交回主角。'
    ),
    'DLG_B_RESPECT_VS_SELFISH': (
        '【对话配方B·体面探底与利害交锋（仅真正博弈/试探节点使用）】仅在面对陌生利害方或确需探底时使用：'
        '点出关键事留出余地，或借客套话暗扣自身立场；日常与熟人交流切勿套用此谈判模式。'
    ),
    'DLG_C_NPC_FOUR_STEP': (
        '【对话配方C·剧情NPC四步认知询问链】①主角视角先看到场内异常生出认知好奇 → ②向提前铺垫过（或先搜寻找到）的NPC发问 '
        '→ ③NPC先凭自身认知与身份眼界判断主角是什么人 → ④NPC结合自己在这场事件里的亲历直答（留实用人物/道具/规矩介绍，去无故阴阳怪气）。'
    ),
    'DLG_D_VETERAN_DIRECT': (
        '【对话配方D·上位老手预判与干脆决断】家主/长老/老手凭经验一眼看透来意，不装瞎盘问，两三句大白话直断行止；'
        '省去“面上仍维持微笑/语声沉了几分”等播报。'
    ),
}

LIVING_DIALOGUE_RECIPES: dict[str, str] = {
    'DLG_E_CASUAL_HUMAN_BANTER': (
        '【对话配方E·非交易家常与活人性情话】熟人、师徒、同门或同伴相处直接说顺口大白话——可随口打趣互损、嘴硬心软数落两句或直脾气抢白，'
        '有真实人情体温，绝不句句算筹码讨价还价。'
    ),
    'DLG_F_ZERO_ACTION_PING_PONG': (
        '【对话配方F·纯对白零微动作快拍（Ping-Pong）】话赶话交锋、拌嘴或紧急拍板时连续三五句单行只写台词，'
        '严禁每句话硬塞“抿茶/叩桌/掸袖/淡淡道”等手部广播体操。'
    ),
}

ALL_DIALOGUE_RECIPES: dict[str, str] = {**FOUR_DIALOGUE_RECIPES, **LIVING_DIALOGUE_RECIPES}


def _select_dialogue_subrecipes(blob: str) -> list[str]:
    picks: list[str] = []
    if any(k in blob for k in ('打趣', '闲聊', '家常', '喝酒', '烤火', '师兄', '师姐', '师父', '同门', '笑骂', '同伴')):
        picks.append(ALL_DIALOGUE_RECIPES['DLG_E_CASUAL_HUMAN_BANTER'])
    if any(k in blob for k in ('快拍', '争执', '拌嘴', '抢白', '追问', '紧急', '急问', '对峙', '交锋')):
        picks.append(ALL_DIALOGUE_RECIPES['DLG_F_ZERO_ACTION_PING_PONG'])
    if any(k in blob for k in ('打听', '询问', '探问', '茶摊', '掌柜', '伙计', '杂役', '好奇', '问起')):
        picks.append(ALL_DIALOGUE_RECIPES['DLG_C_NPC_FOUR_STEP'])
    if any(k in blob for k in ('叔', '伯', '爹', '娘', '兄', '姐', '挚友', '故友', '旧事', '撞入', '闯入', '被拒', '自己人')):
        picks.append(ALL_DIALOGUE_RECIPES['DLG_A_FAMILIAR_KIN'])
    if any(k in blob for k in ('谈判', '价码', '筹码', '试探', '套话', '拉拢', '交易', '条件')):
        picks.append(ALL_DIALOGUE_RECIPES['DLG_B_RESPECT_VS_SELFISH'])
    if any(k in blob for k in ('长老', '家主', '族老', '堂主', '宗主', '大人', '前辈', '贵女', '宗室', '威仪', '主事')):
        picks.append(ALL_DIALOGUE_RECIPES['DLG_D_VETERAN_DIRECT'])
    if not picks:
        picks.extend((ALL_DIALOGUE_RECIPES['DLG_E_CASUAL_HUMAN_BANTER'], ALL_DIALOGUE_RECIPES['DLG_F_ZERO_ACTION_PING_PONG']))
    return picks[:2]


def classify_narrative_unit(
    sc: dict[str, Any],
    *,
    narrative_person: str = 'third_limited',
    is_opening_scene: bool = False,
) -> dict[str, Any]:
    """Slice a scene into one of the 5 isolated Narrative Units bound to exact 6-Camera Mode(s)."""
    blob = ' '.join(
        str(sc.get(k) or '')
        for k in (
            'narrative_mode', 'scene_header', 'camera_direction',
            'action_and_natural_turn', 'action_and_drama_flow',
            'cast_alive_state', 'present_and_intent',
            'protagonist_inner_shift', 'dialogue_filter_result',
            'dialogue_register_and_subtext', 'focus_and_omission', 'bridge_in',
        )
    )
    mode_raw = str(sc.get('narrative_mode') or '').strip()
    cam_raw = str(sc.get('camera_direction') or '').strip()
    stage_blob = ' '.join(
        str(sc.get(k) or '')
        for k in ('scene_header', 'camera_direction', 'cast_alive_state', 'present_and_intent')
    )
    action_blob = ' '.join(
        str(sc.get(k) or '')
        for k in ('action_and_natural_turn', 'action_and_drama_flow', 'dialogue_filter_result', 'dialogue_register_and_subtext')
    )

    is_bridge = any(k in mode_raw for k in ('极简过门', '概要', '省略', '掠过', '快进'))
    is_combat_or_danger = bool(_IMMEDIATE_DANGER_RE.search(stage_blob + ' ' + action_blob)) or any(
        k in (stage_blob + ' ' + action_blob) for k in ('潜行', '交手', '对决', '伏击', '脱险', '比武过招')
    )
    has_active_crowd = any(
        k in stage_blob for k in ('演武', '大坪', '广场', '议事大堂', '族会', '大比', '百人', '众人', '全场', '围观', '闹市', '拍卖', '竞标会', '发布会', '座无虚席')
    ) or any(
        k in action_blob for k in ('全场议论', '众人哗然', '众人围观', '台下众人', '轮番上台')
    )
    is_solo_setting = any(
        k in stage_blob for k in ('独处', '独自', '一人', '闭门', '分离后', '回院', '炭棚', '柴棚', '出租屋', '单人房')
    ) and not any(k in stage_blob for k in ('众人', '百人', '全场', '围观', '多人'))
    is_wide_stage = has_active_crowd and not is_solo_setting
    is_solo = (
        (is_solo_setting or any(k in blob for k in ('独处', '独自', '一人', '闭门', '推演', '钻研', '复盘', '分离后', '回院修炼')))
        and not is_combat_or_danger
        and not is_wide_stage
    )
    allow_l2_closeup = (
        narrative_person == 'third_omniscient'
        and any(k in (cam_raw + ' ' + blob) for k in ('授权', 'L2', '贴身', '爱人', '女主', '长老', '家主', '宿敌', '仇人', '内外反差', '表里反差'))
        and not (is_combat_or_danger and '亲自' in (cam_raw + ' ' + blob))
    )

    if is_bridge:
        unit_type = 'UNIT_BRIDGE'
        unit_label = '时空过渡·多镜头轻切'
        cameras = [SIX_CAMERA_MODES['CAM_3_TRACKING_MOVE']['label']]
        shot_type = 'SKIP_GLIDE'
    elif is_wide_stage:
        unit_type = 'UNIT_WIDE_SPOTLIGHT'
        unit_label = '多人公开场面·多镜头配合'
        cameras = [
            SIX_CAMERA_MODES['CAM_1_PANORAMA']['label'],
            SIX_CAMERA_MODES['CAM_2_FAST_SLOW_CONTRAST']['label'],
            SIX_CAMERA_MODES['CAM_4_PROTAG_MACRO_SCAN']['label'],
        ]
        if allow_l2_closeup:
            cameras.append(SIX_CAMERA_MODES['CAM_5_TIERED_CLOSEUP']['label'])
        shot_type = 'WIDE_SCAN'
    elif is_combat_or_danger:
        unit_type = 'UNIT_HIGH_STAKES_CLASH'
        unit_label = '高危交锋与试错·近远景配合'
        cameras = [SIX_CAMERA_MODES['CAM_6_COMBAT_THREE_MODES']['label']]
        shot_type = 'TENSION_PLAY'
    elif is_solo:
        unit_type = 'UNIT_SOLO_MIND'
        unit_label = '独处实干与盘算·贴身观察'
        cameras = [SIX_CAMERA_MODES['CAM_5_TIERED_CLOSEUP']['label']]
        shot_type = 'SOLO_MIND'
    else:
        unit_type = 'UNIT_COGNITIVE_DIALOGUE'
        unit_label = '人物交汇与对话·多镜头切换'
        cameras = [SIX_CAMERA_MODES['CAM_3_TRACKING_MOVE']['label']]
        if any(k in blob for k in ('初见', '扎眼', '扫视', '打量', '风姿', '气度')):
            cameras.append(SIX_CAMERA_MODES['CAM_4_PROTAG_MACRO_SCAN']['label'])
        if allow_l2_closeup:
            cameras.append(SIX_CAMERA_MODES['CAM_5_TIERED_CLOSEUP']['label'])
        shot_type = 'INTERACT_ROUND'

    return {
        'unit_type': unit_type,
        'unit_label': unit_label,
        'shot_type': shot_type,
        'cameras': cameras,
        'allow_l2_closeup': allow_l2_closeup,
        'is_opening_scene': is_opening_scene,
        'blob': blob,
    }


def compile_unit_positive_recipe(
    sc: dict[str, Any],
    *,
    narrative_person: str = 'third_limited',
    is_opening_scene: bool = False,
    diction_profile: dict[str, Any] | None = None,
    compact_for_writer: bool = False,
) -> dict[str, str]:
    """Ring 3: Assemble a neutral, multi-camera positive craft hint for this scene.

    Supports flexible multi-camera combinations within any chapter/scene and matches
    each scene type to its real excerpt function (never forcing every scene into 'confrontation').
    """
    meta = classify_narrative_unit(sc, narrative_person=narrative_person, is_opening_scene=is_opening_scene)
    utype = meta['unit_type']
    blob = meta['blob']
    cam_str = ' ＋ '.join(meta['cameras'])
    dp = diction_profile or {}

    excerpt_fn_map = {
        'UNIT_BRIDGE': 'transition_bridge',
        'UNIT_SOLO_MIND': 'inner_monologue_shift',
        'UNIT_WIDE_SPOTLIGHT': 'payoff_climax',
        'UNIT_HIGH_STAKES_CLASH': 'action_clash',
        'UNIT_COGNITIVE_DIALOGUE': 'dialogue_duel',
    }
    excerpt_fn = excerpt_fn_map.get(utype, 'dialogue_duel')

    if compact_for_writer:
        compact_map = {
            'UNIT_BRIDGE': '一两句顺着人物动静滑过时间或空间，点出新地点直接切入正事。',
            'UNIT_SOLO_MIND': '紧贴视角人物眼前实物与手头难题自然展开盘算，按需远近切换，不写长段背景说明。',
            'UNIT_WIDE_SPOTLIGHT': '场内按需自由组合多镜头：先简要带出空间与人群动静，旁人简略、关键节点拉近写实，结果落定后切回周围人物反应。',
            'UNIT_HIGH_STAKES_CLASH': '紧要脱险、试错与交锋写清精准动作、必要停顿与直接结果，异样与对手撤退均由视角人物眼耳确认。',
            'UNIT_COGNITIVE_DIALOGUE': '点地即入正事，按需在环境、移步与近景细节间自然切换；人物按亲疏礼数与立场说话，关键事落定即收笔。',
        }
        c_dir = compact_map.get(utype, compact_map['UNIT_COGNITIVE_DIALOGUE'])
        if meta['allow_l2_closeup'] and utype in ('UNIT_WIDE_SPOTLIGHT', 'UNIT_COGNITIVE_DIALOGUE'):
            c_dir += ' 剧本授权的核心复现人物可给一笔克制的内外反差。'
        return {
            'unit_type': utype,
            'unit_label': meta['unit_label'],
            'shot_type': meta['shot_type'],
            'shot_label': meta['unit_label'],
            'directive': c_dir,
            'recommended_excerpt_function': excerpt_fn,
        }

    if utype == 'UNIT_BRIDGE':
        bridge_tip = str(dp.get('scene_bridge_craft') or '一两句顺着动静跨过空间或时距，点出新地点同句写人正在做什么').strip()
        recipe = f'用 1–2 句干净带过：{bridge_tip}；省去无关走路推门与零风险杂务。'
    elif utype == 'UNIT_SOLO_MIND':
        recipe = (
            '紧贴主角独处或分离后的观察与实干：顺着手边具体物件、资源缺口与眼前难题自然盘算下一步'
            '（只写牵动后续选择的关键物与念头，动身前留两三笔贴着细节的利弊掂量，不记无关流水账也不替读者做旁白科普）。'
        )
    elif utype == 'UNIT_WIDE_SPOTLIGHT':
        recipe = (
            '场内按剧情需要自由组合多种镜头，不限单一机位：点地即入先简要带出空间层次与人群动静；'
            '旁人过场简略，先借有分量的对手或同辈立起当场标尺，关键节点拉近放缓写实转折；'
            '结果干净落定后切回周围人物反应与议论；点名起身即接言行，目光投向有回应。'
        )
        if meta['allow_l2_closeup']:
            recipe += ' 剧本授权的核心复现人物可给一拍贴身微镜呈现内外反差，无关路人不给内心戏。'
        recipe += ' ' + _select_dialogue_subrecipes(blob)[0]
    elif utype == 'UNIT_HIGH_STAKES_CLASH':
        recipe = (
            '紧要脱险、潜行避险与关键试错连贯演实不跳断（脱离险境后无关琐事一笔带过）；'
            '主角亲自对阵锁死主角视角不切对手内心，暗中旁观他人交手跟主角观察位；'
            '用准确动词写清蓄力、关键动作、必要停顿与直接结果，行动与说话错开节奏，敌退与破绽均由视角人物眼耳痕迹确认。'
        )
    else:
        dlg_tips = ' '.join(_select_dialogue_subrecipes(blob))
        recipe = (
            '点地即入写清人物当下在办的正事，按需在环境全景、移步扫视与近景细节间自然切换；'
            '目光投向紧接实质回应，点名起身随即开口，写清关键事实即收笔，不替后续做旁白解释。'
            + dlg_tips
        )
        if meta['allow_l2_closeup']:
            recipe += ' 剧本授权的核心复现人物可带一拍贴身微镜写出言行背后的真实算盘。'

    if is_opening_scene:
        recipe += ' 开篇如需交代大背景坐标，至多一两句顺人物当下处境自然带过，立刻切入活人实事。'

    return {
        'unit_type': utype,
        'unit_label': meta['unit_label'],
        'shot_type': meta['shot_type'],
        'shot_label': f"{meta['unit_label']}｜{cam_str}",
        'directive': recipe,
        'recommended_excerpt_function': excerpt_fn,
    }


# ══════════════════════════════════════════════════════════════════════════════
# RING 4: DIALOGUE ARTISTRY & PROSE CRISPNESS / DE-FLUFF UNIFYING KNIFE
# ══════════════════════════════════════════════════════════════════════════════

_STANDUP_ACTION_RE = re.compile(
    r'([\u4e00-\u9fff]{2,6}(?:长老|家主|族老|堂主|执事|宗主|掌柜|师兄|师姐|先生|大人)?)'
    r'[^。！？\n]{0,10}(?:霍然起身|猛地站起|蓦地起身|拍案而起|拂袖而起|陡然起身)'
)
_SPEECH_QUOTE_RE = re.compile(r'[“「『]')
_PASSIVE_KANSHE_TURN_RE = re.compile(r'(?:静静看着|默默看着|怔怔看着|只是看着)[\u4e00-\u9fff]{1,8}[。！？]')
_HOLLOW_EXAGGERATED_ADJ_RE = re.compile(
    r'(?:闷雷般(?:的)?巨响|震耳欲聋的巨响|惊天动地的巨响|恐怖到极点的气息|令人窒息的威压)'
)
_DRAGGED_MULTI_SENTENCE_IMPACT_RE = re.compile(
    r'(?:一口气窜过[^。！？]{2,24}[。！？]\s*紧接着[^。！？]{2,24}[。！？]\s*[^。！？]{2,20}(?:飞出去|滚出)[一二三四五六七八九十两百]+丈)'
)
_TALK_WHILE_ACTING_RE = re.compile(
    r'(?:一边(?:挥刀|出剑|搏杀|包扎|藏起|塞进|擦血|闪避)[^，。！？]{0,16}一边(?:说道|喝道|笑道|开口|解释))'
)
_POST_FACT_TAIL_EXPLAIN_RE = re.compile(
    r'(?:经此一事[，,]?[^。！？]{4,35}(?:必将|定会|再不敢)|'
    r'他很清楚[，,]?接下来[^。！？]{4,35}(?:一定会|必会|绝不会善罢甘休)|'
    r'一旦(?:刚才|刚刚|方才)[^。！？]{2,26}[，,][^。！？]{2,24}(?:就已经|已经被|早就|便已|就会)|'
    r'(?:这说明|也就是说|由此可见|换句话说)[，,]?[^。！？]{4,36}[。！])'
)
_ZERO_RISK_PROP_STORAGE_RE = re.compile(
    r'(?:把半[粒颗枚][^，。！？]{1,8}放回油纸|扯过[^，。！？]{0,8}油纸[，,]?\s*(?:把|将)[^，。！？]{1,16}包好[，,]?\s*揣进(?:贴身)?衣袋|'
    r'把[^，。！？]{1,16}压进衣袋最里层|塞进贴身衣袋深处|合上半页(?:名册|册子))'
)
_TRAVEL_PROCESS_PADDING_RE = re.compile(
    r'(?:穿过人群(?:走到|顺着)[^。！？\n]{1,18}出口|顺着[^，。！？\n]{2,12}边缘往回走|'
    r'一路穿过[^，。！？\n]{2,14}走到[^，。！？\n]{2,14}门口)'
)
_HIGH_RISK_THREAT_IMMINENT_RE = re.compile(
    r'(?:脚步声(?:杂乱)?逼近|追兵(?:火把)?逼近|铁钟急响[^。！？]{0,20}搜山|杀机逼近)'
)
_HIGH_RISK_TELEPORT_SKIP_RE = re.compile(
    r'(?:径直回(?:院|屋|房|住处|洞府)|直接回(?:到|了)(?:院|屋|住处|客栈)|一路无话回(?:到|了))'
)
_HANDOFF_STUFF_NO_COURTESY_RE = re.compile(
    r'接过[^，。！？\n]{1,14}(?:丹|药|牌|令|玉简|银票|礼盒)[，,]\s*(?:直接|随手|一言不发地)?(?:揣进|塞进|收入|放进)(?:怀里|衣袋|袖中|包袱)'
)
_COURTESY_SIGNAL_RE = re.compile(r'(?:谢|礼|拱手|抱拳|欠身|致意|厚爱|有劳|师姐|师兄|长老|执事|前辈)')
_CONJOINED_TWO_SPEAKERS_RE = re.compile(
    r'(?:[“「][^”」]{1,120}[”」][^“”「」\n]{0,36}[。！？]\s*[\u4e00-\u9fff]{2,18}[^。！？“”「」\n]{0,28}[：:]\s*[“「][^”」]{1,120}[”」]|'
    r'[\u4e00-\u9fff]{2,10}(?:说道|问道|喝道|笑道|开口道)[：:]\s*[“「][^”」]+[”」][^“”「」\n]{0,24}[\u4e00-\u9fff]{2,10}(?:答道|回道|反问道|冷笑道|摇头道|点头道)[：:]\s*[“「][^”」]+[”」])'
)
_GLUED_VECTOR_SCENE_CUT_RE = re.compile(
    r'便向[^，。！？\n]{2,16}赶去[。；]\s*[^。！？\n]{12,}'
)
_DIALOGUE_POLICY_LECTURE_RE = re.compile(
    r'按[^，。！？]{1,12}(?:学制|族规|规矩|律法|条例|制度)[，,][^。！？]{8,80}(?:不得|须|凡持|违者|一律)'
)


def audit_ring4_crispness_and_dialogue(text: str) -> list[dict[str, Any]]:
    """Ring 4 deterministic check for the subtle camera, dialogue, and result-first syntax rules."""
    raw = str(text or '').strip()
    paras = [p.strip() for p in re.split(r'\n\s*\n|\n', raw) if p.strip()]
    issues: list[dict[str, Any]] = []

    for idx, p in enumerate(paras):
        # 1. Character stands up abruptly with action description, but says nothing in this or next paragraph
        if m := _STANDUP_ACTION_RE.search(p):
            actor = m.group(1)
            same_p_after = p[m.end():]
            next_p = paras[idx + 1] if idx + 1 < len(paras) else ''
            has_actor_speech = bool(_SPEECH_QUOTE_RE.search(same_p_after))
            if not has_actor_speech and next_p:
                if next_p.startswith(('“', '「', '『')) or (actor and actor in next_p and _SPEECH_QUOTE_RE.search(next_p)):
                    has_actor_speech = True
            if not has_actor_speech:
                issues.append({
                    'code': 'RING4_STANDUP_WITHOUT_SPEECH',
                    'severity': 'advisory',
                    'paragraph_index': idx,
                    'excerpt': p[max(0, m.start() - 4): min(len(p), m.end() + 26)],
                    'diagnosis': f'人物「{actor}」起身后没有开口。只有后文依赖他在此说过的话，才需核对是否漏写。',
                })

        # 2. Hollow exaggerated adjectives or 3-sentence dragged simple outcome
        if m := _HOLLOW_EXAGGERATED_ADJ_RE.search(p):
            issues.append({
                'code': 'RING4_HOLLOW_ADJECTIVE_OR_DRAGGED_RESULT',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': p[max(0, m.start() - 6): min(len(p), m.end() + 20)],
                'diagnosis': '出现空泛夸张形容词（如“闷雷般巨响”），应删去形容词，一两句直指最终做到了什么并留给众人开口讨论。',
            })
        elif m := _DRAGGED_MULTI_SENTENCE_IMPACT_RE.search(p):
            issues.append({
                'code': 'RING4_HOLLOW_ADJECTIVE_OR_DRAGGED_RESULT',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': m.group(0)[:72],
                'diagnosis': '简单爆发结果拆成三句慢放写刻度/飞出多远，挤占周围人开口反应空当；宜合并为一两句硬结果（如承受不住当场裂开）。',
            })

        # 3. Low-IQ talking while acting
        if m := _TALK_WHILE_ACTING_RE.search(p):
            issues.append({
                'code': 'RING4_TALK_WHILE_ACTING',
                'severity': 'advisory',
                'paragraph_index': idx,
                'excerpt': m.group(0)[:64],
                'diagnosis': '动作与说话同时发生。结合实际距离、危险和人物是否会泄密，判断两件事能否同时做。',
            })

        # 4. Passive '看着' dead-end instead of '看向' + concrete response
        if m := _PASSIVE_KANSHE_TURN_RE.search(p):
            issues.append({
                'code': 'RING4_PASSIVE_LOOK_NO_RESPONSE',
                'severity': 'advisory',
                'paragraph_index': idx,
                'excerpt': m.group(0)[:48],
                'diagnosis': '旁观式“看着”收尾悬空，宜改为贴身视角“看向”并紧接对方实质回应。',
            })

        # 5. Post-fact narrator explanation tail (ignore text inside dialogue quotes)
        _narr_only = re.sub(r'[“「『][^”」』]*[”」』]', '', p)
        if m := _POST_FACT_TAIL_EXPLAIN_RE.search(_narr_only):
            issues.append({
                'code': 'RING4_POST_FACT_EXPLANATION_TAIL',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': m.group(0)[:68],
                'diagnosis': '写出关键事实后又由旁白翻译或解释后果，应果断删去解释尾巴、事实落地即止。',
            })

        # 6. Zero-risk housework chore chain leaking into prose
        chore_hits = _ZERO_RISK_CHORE_CLAUSE_RE.findall(p)
        if len(chore_hits) >= 2:
            issues.append({
                'code': 'RING4_ZERO_RISK_CHORE_BLOAT',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': ' / '.join(chore_hits[:3])[:72],
                'diagnosis': '出现零风险善后家务流水账（洗工具/换衣沉石/插门闩拉窗布等），只有改写局面的关键动作才算动作，此处应整段压缩为零或半句桥。',
            })

        # 7. Zero-entropy prop packaging / pocket-stuffing CCTV mechanics (V2-A)
        if m := _ZERO_RISK_PROP_STORAGE_RE.search(p):
            issues.append({
                'code': 'RING4_ZERO_RISK_PROP_STORAGE_BLOAT',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': p[max(0, m.start() - 6): min(len(p), m.end() + 18)],
                'diagnosis': '出现无关因果的道具收纳碎动作（如放回油纸/包好揣进贴身衣袋/压进衣袋最里层/合上半页册子）；收到丹药或令牌重点在人情客气与分寸，此类零熵收纳动作应直接删净。',
            })

        # 8. Zero-risk multi-step walking / crowd-threading exit padding (V2-B)
        if m := _TRAVEL_PROCESS_PADDING_RE.search(p):
            issues.append({
                'code': 'RING4_TRAVEL_PROCESS_PADDING',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': p[max(0, m.start() - 6): min(len(p), m.end() + 18)],
                'diagnosis': '无风险赶路或离场写了多余移动过程（如顺边缘往回走/穿过人群走到出口）；角色赶路或离场只写一句方向矢量（如“便向某处赶去”）即可。',
            })

        # 9. High-risk pursuit/escape skipped in one teleport sentence (V2-C)
        if _HIGH_RISK_THREAT_IMMINENT_RE.search(p) and (m_skip := _HIGH_RISK_TELEPORT_SKIP_RE.search(p)):
            issues.append({
                'code': 'RING4_HIGH_RISK_ESCAPE_SKIPPED',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': p[max(0, m_skip.start() - 18): min(len(p), m_skip.end() + 10)],
                'diagnosis': '追兵/高危威胁近在咫尺却用“径直回院/直接回到住处”一句跳断死里逃生过程；高危潜行脱险必须紧贴视角感官把连续避险写透。',
            })

        # 10. Receiving valuable pill/token/gift and stuffing away with zero human courtesy (V4-A)
        if (m_ho := _HANDOFF_STUFF_NO_COURTESY_RE.search(p)) and not _SPEECH_QUOTE_RE.search(p) and not _COURTESY_SIGNAL_RE.search(p):
            issues.append({
                'code': 'RING4_HANDOFF_MISSING_COURTESY',
                'severity': 'advisory',
                'paragraph_index': idx,
                'excerpt': m_ho.group(0)[:64],
                'diagnosis': '此处略去收礼后的客套。看双方关系与后续反应；熟人间的默契、有意失礼和一句带过都可能成立。',
            })

        # 11. Long quoted speech reciting institutional rules like a policy manual (no fixed dialogue quota!)
        for _q in re.findall(r'[“「『]([^”」』]+)[”」』]', p):
            if len(_q) >= 55 and _DIALOGUE_POLICY_LECTURE_RE.search(_q):
                issues.append({
                    'code': 'RING4_DIALOGUE_POLICY_LECTURE',
                    'severity': 'advisory',
                    'paragraph_index': idx,
                    'excerpt': _q[:64],
                    'diagnosis': '单句长台词像在替作者背诵制度法条说明书，建议拆短或让规矩借现场阻拦与后果显露。',
                })
                break

        # 11. Sticky / conjoined paragraph violating 7-method paragraph separation (V7-B: anti-drift across Ch 1..N)
        p_cjk_len = len(re.findall(r'[\u4e00-\u9fff]', p))
        if m_sp := _CONJOINED_TWO_SPEAKERS_RE.search(p):
            issues.append({
                'code': 'RING4_STICKY_OR_CONJOINED_PARAGRAPH',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': m_sp.group(0)[:72],
                'diagnosis': '同一自然段内粘连了两个不同角色的动作与开口台词（换人未换段），须按“一人一轮、换主体即换段”切开空行。',
            })
        elif m_gl := _GLUED_VECTOR_SCENE_CUT_RE.search(p):
            issues.append({
                'code': 'RING4_STICKY_OR_CONJOINED_PARAGRAPH',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': m_gl.group(0)[:72],
                'diagnosis': '方向矢量过门句（“便向某处赶去。”）与新地点现场粘连在同一段，须让过门句独立成桥，下一段单立新地点短段定场。',
            })
        elif p_cjk_len >= 220:
            issues.append({
                'code': 'RING4_STICKY_OR_CONJOINED_PARAGRAPH',
                'severity': 'review',
                'paragraph_index': idx,
                'excerpt': p[:72],
                'diagnosis': f'单段长达 {p_cjk_len} 字挤压成粘连文字墙，须按七法分段（地点短段定场、换镜头焦点换段、换主体换段、关键硬结果独句成段）切开呼吸。',
            })

    return issues


RING4_REFINER_SYSTEM_PROMPT = (
    '你是小说第 4 环「关键台词艺术提纯与句法削赘统合编辑」。在不改变任何剧情事实、人名境界与主角独处自主思考的前提下，对初稿做一次清亮提纯：\n'
    '1. 【提纯关键台词语言艺术】让主角与 L1/L2 关键人物（尊长、女主、强敌）的台词好听、有水平、有礼数分寸与潜台词魅力，删掉一切“面上仍维持微笑/语声沉了几分”神态语气播报；\n'
    '2. 【句法直指最终结果】把拆成三句慢放的简单爆发、空泛夸张形容词（如“闷雷般巨响”）和零风险家务碎动作，合并削净为一两句干脆硬结果，立刻留出气口让场内人开口反应；\n'
    '3. 【焊紧镜头互动闭环与全篇零生僻字】把一切生僻字、冷门字、拗口书面字（如篾/钎/摩挲/嘈/黯及子丑寅卯辰巳等冷僻时辰词）全部替换成清亮顺口的一级常用白话字词；点地即入（去“刚踏进”与实时时间词、去“叹了叹气”与“错愕”标签），人物起身动作后补齐其贴合身份的开口台词，“看着”改为“看向”并落出实质回应，写出最终关键事即收笔，删掉替后续人物做解释的尾巴。\n'
    '直接输出打磨后的完整小说正文。'
)


def build_ring4_refiner_messages(
    draft_text: str,
    *,
    diction_profile: dict[str, Any] | None = None,
    ring4_issues: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Construct positive Ring 4 Dialogue Artistry + Crispness Refiner messages."""
    parts: list[str] = []
    if isinstance(diction_profile, dict) and diction_profile:
        if diction_profile.get('cue'):
            parts.append(f"【本流派清亮控字基准】{diction_profile['cue']}")
        if diction_profile.get('dialogue_artistry_cue'):
            parts.append(f"【本流派人物语言艺术】{diction_profile['dialogue_artistry_cue']}")
    if ring4_issues:
        lines = [
            f"- P{it['paragraph_index']} [{it['code']}] 「{it['excerpt']}」→ {it['diagnosis']}"
            for it in ring4_issues[:8]
        ]
        parts.append('【定点削赘与台词提纯锚点】\n' + '\n'.join(lines))
    parts.append('【待提纯初稿（完整保留主角独处自主思考与全部关键事件事实）】\n' + str(draft_text or '').strip())
    return [
        {'role': 'system', 'content': RING4_REFINER_SYSTEM_PROMPT},
        {'role': 'user', 'content': '\n\n'.join(parts)},
    ]
