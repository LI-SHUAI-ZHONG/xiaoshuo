"""Material-Driven Sub-Step Production Pipeline for Steps 1–5 (Plan A).

Preserves 100% of static materials (`materials_by_step/` + 板块127), all 4 craft pillars
(`world`, `cast`, `plot_pacing`, `voice`), `PRE_WRITE_CRAFT_GUIDE`, `combo_playbook`, and
all `library.db` dynamic craft assets — routing EACH material bucket to the exact sub-step
where it translates upstream facts into concrete story/card/outline/chapter/prose work:

  Step 1 (`book_outline`):    1A 题材契约与卖点锚定 → 1B 全书主线故事书纲
  Step 2 (`story_cards`):     2A 世界规则与资源权限 → 2B 人物心智动机习惯 → 2C 非对称关系与势力
  Step 3 (`volume_outline`):  3A 本卷纯故事推进与代价 → 3B 分章剧情路线与卷级节奏表
  Step 4 (`chapter_card`):    4A 承接/出场/POV/伏笔统筹 → 4B 单章「章节精简版」与逐拍因果链
  Step 5 (`draft_chapter`):   5A 板块127设计转译导演单 → 5B 沉浸式正文落笔（保留全套写作规则与技法）

Backward-compatibility guarantee:
  - `substeps_mode='auto'` (default): automatically enabled for real production models
    (`provider != 'fake'` and `not store.test_mode`); legacy unit tests using `RecordingModel('fake')`
    keep single-call compatibility with zero breakage.
  - `substeps_mode='on'` / `'off'`: explicit override via `config.substeps_mode` or
    `job.request['governance_inputs']['substeps_mode']`.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from nw.context.briefing_compiler import _format_value
from nw.context.stage_briefings import (
    _render_book_outline_prose,
    _render_character_card,
    _render_craft_packet,
    _render_reference_block,
    _render_villain_and_npc_clock_section,
    _render_world_card,
    _split_world_and_clock_cards,
    format_project_card_prose,
    render_project_type_concepts_block,
)


_SEMANTIC_KEY_RANK: dict[str, int] = {
    k: idx for idx, k in enumerate((
        'core_advantages', '过人亮点', 'signature_edge',
        'payoff_signature', '性格绑定爽感',
        'early_stage', '初段', 'mid_stage', '中段', 'strong_stage', '强盛期',
        'stage_evolution', '多阶段爽感换挡',
        'first_chapter_spark', '首章火花', '条件与上限', '硬代价', '长线演进',
        'forbidden_ooc_payoff', '防跑偏红线',
        'private_obsession', '核心私欲与执念', 'signature_means', '惯用手段与真本事',
        'human_complexity', '人性复杂面与体面', 'defeat_reaction', '失算或绝境时的真实反应',
    ))
}


def _nonempty(val: Any, default: str = '') -> str:
    if val is None:
        return default
    if isinstance(val, str):
        txt = val.strip()
        return txt or default
    if isinstance(val, list):
        parts = [_nonempty(x) for x in val]
        joined = '；'.join(p for p in parts if p)
        return joined or default
    if isinstance(val, dict):
        if not val:
            return default
        nm = _nonempty(val.get('name') or val.get('title'))
        desc = _nonempty(val.get('role') or val.get('desc') or val.get('meaning') or val.get('summary') or val.get('text'))
        if nm and desc and len(val) <= 4:
            return f'「{nm}」（{desc}）'
        ordered = sorted(
            val.items(),
            key=lambda kv: (_SEMANTIC_KEY_RANK.get(str(kv[0]).strip(), 999), str(kv[0]).strip()),
        )
        parts = [f'{str(k).strip()}：{_nonempty(v)}' for k, v in ordered if _nonempty(v)]
        return '；'.join(parts) or default
    txt = str(val).strip()
    return txt or default


def should_use_substeps(
    provider_name: str,
    config: Any | None = None,
    *,
    store: Any | None = None,
    request: dict[str, Any] | None = None,
) -> bool:
    """Decide whether to execute the multi-substep pipeline for Steps 1–5."""
    explicit = getattr(config, 'substeps_mode', None) if config is not None else None
    if explicit is None and isinstance(request, dict):
        gov = request.get('governance_inputs') if isinstance(request.get('governance_inputs'), dict) else {}
        explicit = gov.get('substeps_mode') or request.get('substeps_mode')
    if isinstance(explicit, bool):
        return explicit
    if isinstance(explicit, str):
        val = explicit.strip().lower()
        if val in ('on', 'true', '1', 'yes'):
            return True
        if val in ('off', 'false', '0', 'no'):
            return False
    pname = str(provider_name or '').strip().lower()
    if pname in ('', 'fake', 'mock'):
        return False
    if store is not None and bool(getattr(store, 'test_mode', False)):
        return False
    model_name = str(getattr(config, 'model', '') or '').strip().lower() if config is not None else ''
    if model_name in ('test', 'fake', 'six-step-test'):
        return False
    return True


_RICH_KEY_LABELS: dict[str, str] = {
    'protagonist_constraints': '主角约束',
    'antagonist_constraints': '对手约束',
    'towards_superiors': '对上位者',
    'towards_peers': '对同辈',
    'towards_subordinates': '对下位者',
    'to_superior': '对上位者',
    'to_peer': '对同辈',
    'to_subordinate': '对下位者',
    'surface': '表面',
    'hidden': '暗里',
    'abilities': '能力',
    'hard_constraints': '硬约束',
    'known': '已知',
    'misconceptions': '误判/盲区',
    'unknown': '未知',
    'immediate_cost': '直接代价',
    'systemic_friction': '体系阻力',
    'protagonist_state': '主角处境',
    'immediate_crisis': '眼前危机',
    'available_leverage': '可用筹码',
    'opponent_move': '对手出招',
    'protagonist_counter': '主角破招',
    'evolution_result': '破限结果',
    'resource_consumption': '消耗资源',
    'talent_name': '系统/天赋',
    'trigger_condition': '触发条件',
    'material_gain': '实利收获',
    'realm_state': '境界变化',
    'end_hook': '章尾钩子',
    'next_beat_premise': '下章引子',
    'core_mechanic': '核心机制',
    'operational_rules': '运转规则',
    'system_name': '系统名',
    'inciting_incident': '触发事件',
    'immediate_stakes': '切身赌注',
    'first_turnaround': '首次反制',
    'core_promise': '核心承诺',
    'taboo_and_boundaries': '禁区边界',
    'life_and_physical_costs': '肉身与生存代价',
    'loot_and_estate_carryover': '战利品与资产延续',
    'hook_for_volume_2': '下卷钩子',
    'protagonist_ending_status': '卷末主角状态',
    'world_state_displacement': '卷末格局位移',
    'counter_attack_action': '反击触发',
    'who_and_where': '人物与地点',
    'action': '具体做法与回应',
    'action_and_response': '具体做法与回应',
    'static_change': '发生后的静态改变',
    'opening_static_state': '开章静态起点',
    'ending_static_state': '段末静态结果',
    'where_and_when': '地点时间与视角',
    'skip_before': '段前一句略过',
    'source_and_cast': '起线依据与涉事人物地点',
    'chapter_span': '起止章区间',
    'concrete_steps': '依次具体推进',
    'closure_static_changes': '收口静态改变（主角收获与回流主线）',
    'subplot_step': '支线落章推进',
    'subplot_progress': '支线推进与收口',
    'entry_state': '入章静态状态',
    'unit_title': '单元名',
    'climax_and_setpiece': '本单元高潮与名场面',
    'opponent_concrete_scheme': '对手具体算盘与破绽',
    'pressure_setback_and_counter': '压迫受挫换筹码与翻盘链',
    'unit_subplots': '本单元穿插支线',
    'root_from_cast_or_world': '支线来源（人物私事/主角短板/世界条件）',
    'unexpected_turn': '中段意外转折',
    'closure_gain_and_mainline_key': '支线收口硬收获与主线钥匙',
    'info_gap_ledger': '信息差账本',
    'protagonist_and_reader_know': '主角与读者已知底牌',
    'opponent_misjudgment': '对手误判盲区',
    'reveal_moment': '关键揭破节点',
    'active_cast_and_locations': '本单元核心人物与地点',
}


def _flatten_rich_value(val: Any, max_len: int = 560) -> str:
    """Losslessly flatten nested dicts/lists into clean readable Chinese prose."""
    if val is None:
        return ''
    if isinstance(val, str):
        return val.strip()[:max_len]
    if isinstance(val, bool):
        return '是' if val else '否'
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, list):
        parts = [_flatten_rich_value(x, min(220, max_len)) for x in val[:8]]
        return '；'.join(p for p in parts if p)[:max_len]
    if isinstance(val, dict):
        if not val:
            return ''
        parts: list[str] = []
        for sk, sv in val.items():
            sub_txt = _flatten_rich_value(sv, min(240, max_len))
            if not sub_txt:
                continue
            lbl = _RICH_KEY_LABELS.get(str(sk).strip(), str(sk).strip())
            parts.append(f'{lbl}：{sub_txt}')
        return '；'.join(parts)[:max_len]
    return str(val).strip()[:max_len]


def chapter_event_text(value: Any, *, for_display: bool = False) -> str:
    """Keep the paragraph structure of a chapter outline; older callers consume a string."""
    if isinstance(value, list):
        paragraphs = [item.strip() if isinstance(item, str) else _flatten_rich_value(item, 1200) for item in value]
        return '\n\n'.join(paragraph for paragraph in paragraphs if paragraph)
    if isinstance(value, str):
        return re.sub(r'(?<=[。！？])；', '\n\n', value.strip()) if for_display else value.strip()
    return _flatten_rich_value(value, 1200)


def _strip_json_fences(raw: str) -> str:
    txt = str(raw or '').strip()
    # Strip reasoning model thinking wrappers before extracting JSON
    txt = re.sub(r'<think>[\s\S]*?</think>', '', txt, flags=re.IGNORECASE).strip()
    m = re.search(r'```(?:json)?\s*(\{[\s\S]*\})\s*```', txt)
    if m:
        return m.group(1).strip()
    s, e = txt.find('{'), txt.rfind('}')
    if s != -1 and e > s:
        return txt[s:e + 1]
    return txt


def _has_pre_fed_combo_ref(payload: dict[str, Any] | None) -> bool:
    """True when workflow_v2 already pre-fed combo_playbook_guidance or genre_kb_guidance (prevent 4x stacking)."""
    if not isinstance(payload, dict):
        return False
    return bool(_nonempty(payload.get("combo_playbook_guidance")) or _nonempty(payload.get("genre_kb_guidance")))


def _extract_balanced_json_object(raw: str) -> dict[str, Any] | None:
    """Extract a JSON object robustly from model output, including mild trailing truncation salvage."""
    cleaned = _strip_json_fences(raw)
    if not cleaned:
        return None
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except (ValueError, TypeError):
        pass
    # Try finding a balanced `{...}` starting at the first `{`
    start = cleaned.find('{')
    if start == -1:
        return None
    sub = cleaned[start:]
    depth = 0
    in_str = False
    esc = False
    for idx, ch in enumerate(sub):
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(sub[:idx + 1])
                    if isinstance(obj, dict):
                        return obj
                except (ValueError, TypeError):
                    break
    # Salvage truncated JSON by closing open string/brackets/braces cleanly
    buf = sub.rstrip()
    # Trim trailing incomplete escape/comma/colon
    buf = re.sub(r'[,:\s]+$', '', buf)
    stack: list[str] = []
    in_str = False
    esc = False
    for ch in buf:
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in ('{', '['):
            stack.append('}' if ch == '{' else ']')
        elif ch in ('}', ']') and stack and stack[-1] == ch:
            stack.pop()
    suffix = ('"' if in_str else '') + ''.join(reversed(stack))
    for trim_n in range(0, min(80, len(buf))):
        cand = buf[:len(buf) - trim_n].rstrip().rstrip(',:')
        if not cand:
            break
        # Recompute stack for candidate
        st2: list[str] = []
        ins2 = False
        esc2 = False
        for ch in cand:
            if ins2:
                if esc2:
                    esc2 = False
                elif ch == '\\':
                    esc2 = True
                elif ch == '"':
                    ins2 = False
                continue
            if ch == '"':
                ins2 = True
            elif ch in ('{', '['):
                st2.append('}' if ch == '{' else ']')
            elif ch in ('}', ']') and st2 and st2[-1] == ch:
                st2.pop()
        attempt = cand + ('"' if ins2 else '') + ''.join(reversed(st2))
        try:
            obj = json.loads(attempt)
            if isinstance(obj, dict):
                return obj
        except (ValueError, TypeError):
            if trim_n == 0 and suffix:
                continue
    return None


# ══════════════════════════════════════════════════════════════════════════════
# STEP 1 SUB-STEPS (1A 题材契约与卖点锚定 → 1B 全书主线故事书纲)
# ══════════════════════════════════════════════════════════════════════════════

SUB1A_CONTRACT_PROMPT = (
    '你在做【第 1 步·子步骤 1A：全书立项契约与总引擎定调】。\n'
    '请严格依据作者构想、硬约束与已选题材/流派组合，**死死围绕主角的切身处境、真实短板与三维成长**锚定全书不可跑偏的总设计口径，供 1B 展开成完整全书剧情大纲（不写故事散文，不提前写具体章节或场景细节）：\n'
    '一、核心引擎与不可逆死结：定清核心卖点（`core_selling_point`）、读者长期期待（`reader_promise`）、主角不能轻易绕开的现实两难（`no_easy_exit`），以及全书由小及大的格局跃迁阶梯（`escalation_ladder` / `first_30_payoff_ladder`：写清初期破局如何自然推升到中后期更大格局，不凭空跳级）。\n'
    '二、流派融合与推进主轴：明确推进重心（`story_drive_mode`：`plot_driven` / `emotion_driven` / `romance_driven` / `mystery_rule_driven` / `slice_living_driven`）、结局基调（`ending_tone`：HE/BE/OE）与组合融合蓝图（`combo_design_blueprint`：主类型立世界秩序、副类型/流派提供核心变量，严禁套用作者未选的流派或时代元素）。\n'
    '三、主角中心轴（防主角沦为做任务工具人）：定清主角开局的现实安身处境（`protagonist_daily_life_base`）、核心诉求（`protagonist_want`）、成长与爽感特点（`protagonist_payoff_dna`）、**全书弧光蜕变主轴**（`protagonist_arc_spine`：起点缺什么/信什么 → 中段被迫付什么代价完成哪次蜕变 → 终局活成什么样，并串起实力/资源/社会身份三条不同速进度条），以及**活人情感锚点**（`protagonist_emotional_anchor`：早期身边谁曾替主角扛事或付出、主角真正想护住谁、后期如何完成从被护者到扛事者的身份翻转；如属纯冷血/孤狼题材也须写明主角真正放不下的执念羁绊）；若作者设定特殊能力/金手指（`golden_finger`），写清生效条件、硬代价与成长空间，无则写实本领路线。\n'
    '四、全书总矛盾与核心悬念：定清全书总冲突方向（`core_conflict_direction`）、主要对手与幕后势力梯队（`antagonist_force_direction`）、世界格局简图（`world_factions_and_stakes`）与贯穿全书的核心悬念（`core_mystery_and_symbol`：`{"surface_mystery":"表层切口","hidden_truth":"底层真相与终局回应","core_plot_items":"实用载体，无则留空"}`）。\n'
    '五、交接简案：用 120–220 字写清《立项契约简案》（`contract_summary`）。\n'
    '输出合法 JSON 对象，字段：title、core_selling_point、reader_promise、no_easy_exit、escalation_ladder、first_30_payoff_ladder、'
    'story_drive_mode、ending_tone、dual_climax_plan、combo_design_blueprint、world_factions_and_stakes、protagonist_daily_life_base、'
    'core_mystery_and_symbol、protagonist_want、protagonist_payoff_dna、protagonist_arc_spine、protagonist_emotional_anchor、'
    'core_conflict_direction、antagonist_force_direction、golden_finger、contract_summary。'
)

SUB1W_WORLD_ATLAS_PROMPT = (
    '你在做【第 1 步·子步骤 1W：全书宏观世界沙盘与核心人物总锚定（在写全书大纲与反推大事件之前，一次铺清整本书的实名世界地图、势力分布、社会阶级、资源版图、世界现状与全书核心人物梯队）】。\n'
    '大事件 = 完整世界沙盘 × 核心活人的欲望/立场碰撞，绝不能在没有完整实名世界地图与核心人物的空气里硬编！请严格承接 1A 契约、题材组合与全书体量，'
    '一次建齐两块战略级原材料（全部战略区域、势力与核心人物**必须起真实顺口的名字，严禁写“某帝国/某势力/某反派/神秘强者/待定”占位词**；后期区域与终局反派标明 `appear_stage` 防早章剧透，不提前塞后期小客栈或过场路人）：\n'
    '1. `world_map_tiers`（完整世界地图与疆域层级数组，按全书篇幅由低到高排 2–5 层，每项写清 `region_name` 真实区域名、`tier_level`、`appear_stage`、`core_features_and_entry_threshold`、`connected_routes`）；\n'
    '2. `faction_distribution`（全书势力分布与阵营制衡数组，4–8 股贯穿全书各层级的实名核心势力；每项写清 `faction_name`、`region`、`tier`、`core_interest_and_stance`、`rival_or_ally`）；\n'
    '3. `social_system_and_hierarchy`（社会体系、阶级划分与晋升壁垒：权力/秩序架构、实力或社会阶级梯队、特权职业/身份及向上突破的硬门槛）；\n'
    '4. `scarce_resources_map`（全书核心稀缺资源与力量载体分布：核心资源/秘宝/资本/权限散落在哪几块实名区域、被哪股实名势力把持、获取代价是什么）；\n'
    '5. `world_status_quo_and_crisis`（全书世界现状与历史危机暗流：当下表面秩序为何摇摇欲坠、哪怕主角不管也会自动运转爆发的宏观危机是什么）；\n'
    '6. `power_and_economy_rules`（底层力量/能力体系、经济流通与硬代价铁律）；\n'
    '7. `core_cast_roster`（**全书核心人物与反派梯队实名锚定表**，6–10 位战略级核心人物：主角 + 2–4 位核心盟友/领路人/情感锚点 + 各卷核心大反派与终极 BOSS 梯队；**全部实名且挂靠到上面建好的真实区域与势力**，每项写清 `name`、`camp_role`（如主角/核心盟友/情感锚点/分卷核心反派/终局主谋）、`region_and_faction`、`appear_stage`（预计登场卷，如第1卷/第2卷/终卷）与 `core_motive_and_tension`（站得住脚的执念/私利及与主角的根本碰撞点）；不写 2B 的说话习惯/日常琐事）。\n'
    '返回合法 JSON 对象：{"world_map_tiers":[...],"faction_distribution":[...],"social_system_and_hierarchy":"...",'
    '"scarce_resources_map":"...","world_status_quo_and_crisis":"...","power_and_economy_rules":"...","core_cast_roster":[...]}。'
)


def validate_sub1w_world_atlas(data: dict[str, Any], *, multi_volume: bool = False) -> None:
    if not isinstance(data, dict):
        raise ValueError('1W 全书宏观世界沙盘输出必须是 JSON 对象')
    from nw.major_event_specs import check_world_macro_atlas_substance, normalize_world_macro_atlas

    norm = normalize_world_macro_atlas(data)
    issues = check_world_macro_atlas_substance(norm, multi_volume=multi_volume)
    if issues:
        raise ValueError('；'.join(issues[:5]))


def compile_sub1w_briefing(payload: dict[str, Any]) -> str:
    """Compile Step 1W (Full-Book Macro World Sandbox) briefing right after 1A contract and before 1B outline."""
    from nw.outline_refinement import render_length_scale_block, render_project_intent_block

    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=True):
        sections.append(intent_blk)
    if len_blk := render_length_scale_block(payload, stage='1a'):
        sections.append(len_blk)
    if isinstance(contract := payload.get('substep_1a_contract'), dict) and contract:
        sections.append(format_contract_for_sub1b(contract, payload, include_atlas=False))
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=False):
        sections.append(type_concepts)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if cs := _render_craft_packet(payload.get('craft_specs_summary')):
        sections.append('## 创作基座标尺\n' + cs)
    ref_lines = _render_reference_block(payload, corpus_limit=0, deconstruct_limit=0)
    if ref_lines:
        sections.append('## 世界格局与自动运转事件参考资料\n' + '\n'.join(ref_lines))
    return '\n\n'.join(sections)


SUB1B_OUTLINE_ADDENDUM = (
    '\n【子步骤 1B·基于 1W 全书世界沙盘与核心人物的完整剧情大纲（L0 终局大事件 → 倒推全书大事件链 → L1/L2 分卷骨架 → 六大分类 L3 支线母库，绝不写成故事简介或细节解说）】\n'
    '写小说不是写故事。你手里已经握着上方 **1A 立项契约** 与 **1W 全书宏观世界沙盘和核心人物总锚定**（完整实名世界地图、实名势力分布、社会阶级壁垒、稀缺资源版图、世界现状危机，以及实名主角/核心盟友/各卷与终局大反派梯队 `core_cast_roster`）。'
    '请**直接拿着 1W 的实名世界与实名核心人物，先锁定 L0 终局压轴大事件，再往回倒推出整本书的 3–6 个全书级大事件链（`book_major_events`），并落成各卷 L1/L2 骨架与 L3 支线母库**（严禁改名或另编无名氏；不写单章经过、不写场景道具动作描写、不写抒情散文）：\n'
    '1. **L0 全书终局压轴大事件（`finale_master_event` 七槽对象）+ 倒推全书级大事件链（`book_major_events` 数组，3–6 个）+ 远期地标/反派梯队（`macro_landmarks_and_bosses`）**：\n'
    '   - **`finale_master_event`（L0 终局）**：锚定在 1W 世界沙盘最高层级区域与终极世界危机上，按 7 槽具体写实：`event_title`、`arena_location`（须来自或直连 1W 地图区域）、`participants_and_factions`（实名敌我关键角色与 1W 势力）、`required_chips_and_foreshadows`（必须由前面各大事件与支线攒齐的硬筹码/资源/盟友/伏笔，严禁终局空降）、`trigger_choice_and_turn`（外部逼迫+主动抉择+硬反转与代价）、`protagonist_breakthrough_and_gain`（具体突破与实力/资源/身份登顶）、`irreversible_world_outcome`（不可逆终局新秩序与开篇呼应）。\n'
    '   - **`book_major_events`（全书核心大事件链，3–6 个跨卷大事件里程碑，绝不能全书只有 1 个终局！）**：从 L0 终局所需的筹码/盟友/资源/境界与 1W 世界地图阶梯往回倒推，按全书进程列出每一座重磅大事件——每项必须含七槽字段 + `event_index`（如 `ME1`/`ME2`）+ `volume_span`（归属卷）+ `event_archetype`（五大舞台形态 5 选 1 且相邻两个大事件严禁连撞同形态）+ **`world_atlas_anchor`**（明写源自 1W 沙盘的哪块具体区域、哪股势力对撞、争夺哪类稀缺资源或撞破哪层社会阶级壁垒、由什么世界现状引爆）+ **`feeds_into_finale_chip`**（明写它如何反推服务终局：向下一座大事件或 L0 终局递出哪笔具体筹码/强援/真相/入场券）。\n'
    '   - `macro_landmarks_and_bosses` 提前挂册各卷/终卷核心地标与反派梯队（对齐 1W 地图与势力分布，标明 `appear_stage`，后期地标/反派严禁提前泄底给首卷早章）；另在 `long_lines`（2–4 条）写全书长线、`golden_finger_tree` 写能力演进树。\n'
    '2. **完整分卷剧情骨架（`volume_roadmap` 数组，与上面 `book_major_events` 严密对应，只定 L1 总大事件与 L2 阶段主关口，绝不提前塞入 4–5 章 L4 途中偶遇小副本）**：\n'
    '   每卷写清：`volume_index`、`title`、`chapter_span`、`map_and_tier`（对应 1W 哪块区域与层级）、`world_macro_trigger`（承接 1W 世界现状/自动运转危机，迫使主角**迫不得已**入局）、`volume_master_event`（**L1 本卷总大事件七槽对象**，含 `event_title` / `event_archetype`（五大形态 5 选 1 且相邻两卷错开轮换） / `arena_location` / `participants_and_factions` / `required_chips_and_foreshadows` / `trigger_choice_and_turn` / `protagonist_breakthrough_and_gain` / `irreversible_world_outcome`）、`opening_deadlock`、`core_events_chain`（**L2 阶段主关口链**，3–4 个大事件并落清 6 要素：①关键舞台地点与外部逼迫；②反派/阻力方立场；③主角**主动选择**与真亏/硬代价；④核心转折/认知反转；⑤主角具体收获与三维成长；⑥不可逆结果与下阶段门票）、`core_conflict`、`protagonist_journey`、`protagonist_three_bars`、`volume_subplot_seeds` 与 `volume_climax`。\n'
    '3. **全书 L3 双向共生支线母库（`sub_arcs` 数组，3–6 条，严禁与 L2 抄重、严禁越出六大支线分类白名单随意乱编）**：\n'
    '   每条选定 `subplot_category`（`机缘资源筹码` / `能力副职进阶` / `势力强援博弈` / `恩怨宿敌清算` / `情感羁绊私事` / `身世幕后暗查` 6 选 1）与 `origin_type`（`大事件衍生` 或 `途中人物生发`），锚定到 1W 区域/势力/稀缺资源与实名人物，写清 `id`、`title`、`volume_span`、`root_and_cast`、`protagonist_gain_and_shift` 与 `mainline_handoff`（对 L1 或终局 L0 大事件的反哺筹码或反转）。\n'
    '4. **开篇切入、终局回应与建卡交接**：写清 `opening_arc_promise`、`opening_hook`、`power_and_world_scale`、`macro_events_and_schemes`、`ending_direction`、`ending_echo`；`text` 写 400–800 字全书剧情总脉摘要；`world_and_cast_needs` 清晰列出第 2 步（2A/2B/2C）基于 1W 沙盘需重点细化的首卷地点/规则与核心人物名单——建卡完成后，子步骤 2D 会读取 1W 沙盘 + 2A/2B/2C 实卡对全书大事件链与支线母库做最终实名定盘。'
)

SUB1B_OUTLINE_SYSTEM_PROMPT = (
    '你是小说总编，正在完成【第 1 步·子步骤 1B：基于 1W 全书世界沙盘的完整剧情大纲交付】。\n'
    '严格只交付全书级剧情骨架（不写故事散文、不写场景细节与道具动作）。\n'
    '输出一个完整合法的 JSON 对象（包含 title、text、finale_master_event、book_major_events、macro_landmarks_and_bosses、'
    'long_lines、volume_roadmap、world_and_cast_needs、opening_arc_promise、opening_hook、'
    'power_and_world_scale、macro_events_and_schemes、golden_finger_tree、sub_arcs、ending_direction、ending_echo 等字段；单卷短篇可附 single_volume=true）。'
    + SUB1B_OUTLINE_ADDENDUM
)


def validate_sub1a_contract(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('1A 契约输出必须是 JSON 对象')
    if not any(_nonempty(data.get(k)) for k in ('reader_promise', 'core_selling_point', 'contract_summary', 'protagonist_want')):
        raise ValueError('1A 契约至少需给出 reader_promise / core_selling_point / contract_summary 之一')


def _resolve_platform_guidance(payload: dict[str, Any] | None, step_id: str, substep: str = '') -> str:
    parts: list[str] = []
    try:
        from nw.xingyue_core import format_xingyue_step_guide
        if xy := format_xingyue_step_guide(step_id, substep):
            parts.append(xy)
    except Exception:
        pass
    if isinstance(payload, dict) and (pre := _nonempty(payload.get('platform_step_guidance'))):
        parts.append(pre)
    else:
        try:
            from nw.platform_channels import format_platform_step_guidance, resolve_platform_channel_from_payload
            if pg := format_platform_step_guidance(resolve_platform_channel_from_payload(payload), step_id, substep=substep):
                parts.append(pg)
        except Exception:
            pass
    return '\n'.join(parts)


def _render_operational_section(
    step: str,
    substep: str,
    payload: dict[str, Any],
    *,
    context_text: str = '',
    limit: int = 2,
    compact: bool = False,
    include_combo_block: bool = True,
    heading: str = '',
) -> str:
    """Render step-matched Xingyue operational cards + optional atomic/trope design block."""
    try:
        from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
        rs = extract_routing_signals_from_payload(payload)
        return render_operational_cards_block(
            step,
            substep=substep,
            context_text=context_text[:900],
            limit=limit,
            compact=compact,
            heading=heading or None,
            genre_ids=rs['genre_ids'],
            tropes=rs['tropes'],
            combo_profile=rs.get('combo_profile'),
            paradigm_id=rs.get('paradigm_id', ''),
            rhythm_hint=rs['rhythm_hint'],
            explicit_choice=rs['explicit_choice'],
            include_combo_block=include_combo_block,
        )
    except Exception:
        return ''


def _render_character_atlas_section(
    payload: dict[str, Any],
    *,
    mode: str = '2b',
    limit: int = 4,
) -> str:
    """Render genre-matched character atlas entries tailored to 2B (identity/leverage) or 2C (tiered attitudes/shifts)."""
    atlas_refs = payload.get('character_atlas_references')
    if not isinstance(atlas_refs, list) or not atlas_refs:
        return ''
    if mode == '2c':
        lines = ['## 分题材位阶态度与关系反转参考（2C 关系张力借用，不照搬脸谱）']
        for a in atlas_refs[:limit]:
            if not isinstance(a, dict) or not _nonempty(a.get('title')):
                continue
            rfn = _nonempty(a.get('role_function_name') or a.get('role_function'))
            tier = _nonempty(a.get('self_tier'))
            lines.append(
                f"- 【{rfn}】{a['title']}（位阶:{tier}）｜"
                f"对上:{_nonempty(a.get('vs_superior'))[:75]}｜"
                f"对平:{_nonempty(a.get('vs_peer'))[:75]}｜"
                f"对下:{_nonempty(a.get('vs_subordinate'))[:75]}｜"
                f"态度反转触发:{_nonempty(a.get('shift_trigger_and_action'))[:110]}"
            )
    else:
        lines = ['## 分题材人物图鉴与位阶气度参考（2B 按需取用依仗根源与说话分寸，不照搬脸谱）']
        for a in atlas_refs[:limit]:
            if not isinstance(a, dict) or not _nonempty(a.get('title')):
                continue
            rfn = _nonempty(a.get('role_function_name') or a.get('role_function'))
            tier = _nonempty(a.get('self_tier'))
            lines.append(
                f"- 【{rfn}】{a['title']}（位阶:{tier}）｜"
                f"依仗根源:{_nonempty(a.get('leverage_root'))[:95]}｜"
                f"对上/对平/对下:{_nonempty(a.get('vs_superior'))[:55]} / {_nonempty(a.get('vs_peer'))[:55]} / {_nonempty(a.get('vs_subordinate'))[:55]}"
            )
    return '\n'.join(lines) if len(lines) > 1 else ''


def _render_pacing_method_block(payload: dict[str, Any], *, full: bool = False) -> str:
    """Render author/project plot-pacing method for 3A (full) or 3B/3C (concise)."""
    lines: list[str] = []
    if full:
        if pkt := _render_craft_packet(payload.get('craft_plot_pacing_spec')):
            return '## 本书剧情节奏基座\n' + pkt
    method = chapter_planning_method(payload.get('chapter_planning_method') or payload.get('craft_plot_pacing_spec'))
    if method.get('base_name'):
        lines.append(f"- 本书剧情节奏基座：{method['base_name']}")
    if method.get('custom_notes'):
        lines.append(f"- 作者对本书节奏的补充：{method['custom_notes']}")
    if not lines:
        return ''
    return '## 本书节奏基座与作者补充\n' + '\n'.join(lines)


def _render_diction_terminology_guard(payload: dict[str, Any], *, include_bridges: bool = False) -> str:
    """Render a concise era/terminology consistency guard for 3B/3C/4B (plus bridge compression cue for 4B)."""
    try:
        from nw.genre_kb_bridge import get_genre_diction_profile
        from nw.operational_cards import extract_routing_signals_from_payload
        rs = extract_routing_signals_from_payload(payload)
        brief_hint = _nonempty((payload.get('brief') or {}).get('text') if isinstance(payload.get('brief'), dict) else '')
        dp = get_genre_diction_profile(
            rs['genre_ids'],
            combo_profile=rs.get('combo_profile'),
            brief_text=brief_hint,
        )
        if not isinstance(dp, dict) or not _nonempty(dp.get('label')):
            return ''
        lines = [f"- 本题材时代与术语口径（{dp['label']}）：{_nonempty(dp.get('review_word_guidance'))[:180]}"]
        if include_bridges:
            sb = _nonempty(dp.get('scene_bridge_craft'))[:130]
            tb = _nonempty(dp.get('time_bridge_craft'))[:130]
            if sb or tb:
                lines.append(f"- 过场与时间略写口径（供 `skip_fast`/`compressed_skip` 结构标注，不预写正文句）：{'；'.join(x for x in (sb, tb) if x)}")
        return '## 题材术语与过场口径\n' + '\n'.join(lines)
    except Exception:
        return ''


def compile_sub1a_briefing(payload: dict[str, Any]) -> str:
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_length_scale_block,
        render_project_intent_block,
    )

    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=True):
        sections.append(intent_blk)
    if len_blk := render_length_scale_block(payload, stage='1a'):
        sections.append(len_blk)
    if ad := _nonempty(payload.get('approved_direction')):
        sections.append(f'## 一、作者已确认方向原文\n{ad[:1400]}')
    if bagu_1a := render_bagu_structure_method(payload, stage='1a'):
        sections.append(bagu_1a)
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=False):
        sections.append(type_concepts)

    if plat := _resolve_platform_guidance(payload, 'book_outline', '1A'):
        sections.append(plat)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op1a := _render_operational_section(
        'step1', '1a', payload,
        context_text=_nonempty(payload.get('approved_direction')),
        limit=2, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与组合设计规格（1A 立项契约）',
    ):
        sections.append(op1a)
    if cs := _render_craft_packet(payload.get('craft_specs_summary')):
        sections.append('## 二、创作基座标尺\n' + cs)
    if tb_1a := _render_adaptive_toolbox_section(payload, limit=4, heading='## 同题材全书大事件与长线推进实战技法参考'):
        sections.append(tb_1a)
    ref_lines = _render_reference_block(payload, corpus_limit=0, deconstruct_limit=0)
    if ref_lines:
        sections.append('## 三、本子步骤专属核心转折资料（零删减）\n' + '\n'.join(ref_lines))
    return '\n\n'.join(sections)


def format_contract_for_sub1b(
    contract: dict[str, Any],
    payload: dict[str, Any] | None = None,
    *,
    world_macro_atlas: dict[str, Any] | None = None,
    include_atlas: bool = True,
) -> str:
    """Render locked 1A contract + 1W Full-Book Macro World Sandbox prefix for 1B.

    Platform/Xingyue/combo/genre/operational guidance is rendered ONCE inside
    `compile_plan_briefing('book_outline', user_payload)` AFTER `_run_json_step` enriches `user_payload`.
    """
    if not isinstance(contract, dict) or not contract:
        return ''
    lines = ['## 零、子步骤 1A 已锁定《全书立项契约》（1B 须据此展开完整全书剧情大纲）']
    for k, lbl in (
        ('title', '暂定书名'),
        ('core_selling_point', '核心卖点'),
        ('reader_promise', '读者承诺'),
        ('no_easy_exit', '核心两难死结'),
        ('escalation_ladder', '全书格局跃迁阶梯'),
        ('first_30_payoff_ladder', '初期三拍放大阶梯'),
        ('story_drive_mode', '全书推进主轴'),
        ('ending_tone', '全书结局基调'),
        ('dual_climax_plan', '双线高潮排布'),
        ('combo_design_blueprint', '组合融合蓝图'),
        ('world_factions_and_stakes', '世界势力与利益格局'),
        ('protagonist_daily_life_base', '主角起点处境'),
        ('core_mystery_and_symbol', '全书核心悬念与载体'),
        ('protagonist_want', '主角核心诉求'),
        ('protagonist_payoff_dna', '主角亮点与成长特点'),
        ('protagonist_arc_spine', '主角全书弧光蜕变轴（实力/资源/身份三线与心境变化）'),
        ('protagonist_emotional_anchor', '主角活人情感锚点（付出、守护与身份翻转）'),
        ('core_conflict_direction', '总冲突方向'),
        ('antagonist_force_direction', '主要对手与阻力'),
        ('golden_finger', '特殊能力与硬代价'),
        ('contract_summary', '立项契约简案'),
    ):
        if val := _nonempty(contract.get(k)):
            lines.append(f'- {lbl}：{val[:420]}')
    if include_atlas:
        atlas_src = world_macro_atlas or ((payload or {}).get('world_macro_atlas') if isinstance(payload, dict) else None)
        if atlas_src:
            from nw.major_event_specs import format_world_macro_atlas_prose

            if atlas_lines := format_world_macro_atlas_prose(atlas_src, compact=False):
                lines.append('')
                lines.extend(atlas_lines)
    return '\n'.join(lines)


def merge_book_outline_with_contract(
    contract: dict[str, Any] | None,
    outline: dict[str, Any],
    *,
    world_macro_atlas: dict[str, Any] | None = None,
) -> dict[str, Any]:
    merged = dict(outline) if isinstance(outline, dict) else {}
    if world_macro_atlas and not merged.get('world_macro_atlas'):
        from nw.major_event_specs import normalize_world_macro_atlas

        if norm_atlas := normalize_world_macro_atlas(world_macro_atlas):
            merged['world_macro_atlas'] = norm_atlas
    if not isinstance(contract, dict) or not contract:
        return merged
    if not _nonempty(merged.get('title')) and _nonempty(merged.get('book_title')):
        merged['title'] = _nonempty(merged.get('book_title'))
    for src_k, dst_k in (
        ('title', 'title'),
        ('core_selling_point', 'core_selling_point'),
        ('reader_promise', 'reader_promise'),
        ('no_easy_exit', 'no_easy_exit'),
        ('escalation_ladder', 'escalation_ladder'),
        ('first_30_payoff_ladder', 'first_30_payoff_ladder'),
        ('story_drive_mode', 'story_drive_mode'),
        ('ending_tone', 'ending_tone'),
        ('dual_climax_plan', 'dual_climax_plan'),
        ('combo_design_blueprint', 'combo_design_blueprint'),
        ('world_factions_and_stakes', 'world_factions_and_stakes'),
        ('protagonist_daily_life_base', 'protagonist_daily_life_base'),
        ('core_mystery_and_symbol', 'core_mystery_and_symbol'),
        ('protagonist_want', 'protagonist_want'),
        ('protagonist_payoff_dna', 'protagonist_payoff_dna'),
        ('protagonist_arc_spine', 'protagonist_arc_spine'),
        ('protagonist_emotional_anchor', 'protagonist_emotional_anchor'),
        ('core_conflict_direction', 'conflict'),
        ('antagonist_force_direction', 'antagonist_force'),
        ('golden_finger', 'golden_finger'),
    ):
        raw_v = contract.get(src_k)
        if not merged.get(dst_k):
            if src_k == 'core_mystery_and_symbol' and isinstance(raw_v, dict):
                cms_clean = {}
                for k, v in raw_v.items():
                    if isinstance(v, list):
                        v_txt = '；'.join(_nonempty(x) for x in v if _nonempty(x))
                    elif isinstance(v, dict):
                        v_txt = '；'.join(f'{sk}:{_nonempty(sv)}' for sk, sv in v.items() if _nonempty(sv))
                    else:
                        v_txt = _nonempty(v)
                    if _nonempty(k) and v_txt:
                        cms_clean[str(k).strip()] = v_txt
                if cms_clean:
                    merged[dst_k] = cms_clean
            elif _nonempty(raw_v):
                merged[dst_k] = _nonempty(raw_v)
    # Bridge nested Step 1A contract keys (e.g. Gemini-4's system_and_cheat_design / opening_hook_and_conflict)
    if not _nonempty(merged.get('golden_finger')) and contract.get('system_and_cheat_design'):
        if gf_txt := _flatten_rich_value(contract.get('system_and_cheat_design'), 520):
            merged['golden_finger'] = gf_txt
    if isinstance(ohc := contract.get('opening_hook_and_conflict'), dict):
        if not _nonempty(merged.get('opening_hook')):
            if oh_txt := _flatten_rich_value(ohc, 420):
                merged['opening_hook'] = oh_txt
        if not _nonempty(merged.get('conflict')) and _nonempty(ohc.get('inciting_incident') or ohc.get('immediate_stakes')):
            merged['conflict'] = _flatten_rich_value(
                {k: ohc[k] for k in ('inciting_incident', 'immediate_stakes', 'first_turnaround') if ohc.get(k)}, 420
            )
    if not _nonempty(merged.get('core_selling_point')) and contract.get('core_selling_points'):
        if csp_txt := _flatten_rich_value(contract.get('core_selling_points'), 480):
            merged['core_selling_point'] = csp_txt
    if not _nonempty(merged.get('reader_promise')) and isinstance(gc := contract.get('genre_contract'), dict):
        if rp_txt := _flatten_rich_value(gc.get('core_promise') or gc, 480):
            merged['reader_promise'] = rp_txt
    return merged


# ══════════════════════════════════════════════════════════════════════════════
# STEP 2 SUB-STEPS (2A 世界规则 → 2B 人物心智动机 → 2C 非对称关系与势力)
# ══════════════════════════════════════════════════════════════════════════════

SUB2A_WORLD_PROMPT = (
    '你在做【第 2 步·子步骤 2A：承接 1W 全书世界沙盘的首卷实操规则与作者隐情分层卡】。\n'
    '上方已定 **1W 全书宏观世界沙盘**（完整疆域地图、势力分布、社会阶级、稀缺资源版图与世界现状）——你必须**严格沿用 1W 的大地图区域名、势力名、社会阶级与资源体系（严禁改名或推翻）**，在此基础上把**首卷真正会直接卡住人物选择的细化地点、动线、硬规则、交易代价与隐情层**落实为可写卡片（不重写百科，不提前泄底后卷真相）：\n'
    '一、公开世界条件（`world_cards` 每张卡）：写清会直接改变人物抉择与制造阻力的公开规则（`rule`）、限制与代价（`limits`、`cost`）、稀缺资源与权限（`resources`、`permissions`）、成长/晋升路径（`advancement_paths`）、势力与阶层格局（`factions_and_hierarchy`）、主要地点与联络（`locations`、`travel_and_connections`）、现实结构性矛盾（`structural_tension`）、场外自动运转事件（`world_autonomous_events`）及本书时代/术语口径（`time_and_terminology`）。\n'
    '二、作者隐情独立分层（每张涉及暗线的世界卡可选附 `secrets` 数组）：将“前期不能泄底的底层真相”与公开规则彻底分开，每条隐情写清 `title`、`truth`（底层真相，未到揭晓章不发给下游）、`visible_signs`（当前允许在场者看见的表象征兆）、`initial_knowers`（开篇起初知情方及消息来路）与 `unlock_chapter`（预计揭晓章号，可选）。\n'
    '返回合法 JSON 对象 `{"world_cards": [{"id":"world_1","title":"规则名","rule":"...","limits":"...","cost":"...","secrets":[...]}]}`。'
)


SUB2B_CAST_PROMPT = (
    '你在做【第 2 步·子步骤 2B：承接 1W 核心人物总锚定的首卷活人深档卡】。\n'
    '上方 1W 已定全书核心人物锚定表（`core_cast_roster`），你必须**严格沿用归属首卷（第 1 卷）登场的核心人物真实姓名与定位（严禁改名，也严禁把标明后卷/终卷才登场的远期 BOSS 提前拉到第 1 卷出场）**，并结合 2A 首卷规则卡把他们放大成**直白、实效、能直接下场写戏的首卷活人深档**，按需补足首卷功能配角（一次性过场人物不建卡；严禁堆砌近义心理栏、严禁提前替剧情安排具体桥段）：\n'
    '每张人物卡只填真正影响后续选择与剧情运转的字段（无则留空，不硬凑）：\n'
    '- 基本定位与当下处境：`id`、`name`、`character_tier`（`protagonist` / `core` / `supporting`）、`role`（身份定位，直白写出，如「高三学生」）、`situation`（开卷眼下处境）、`appear_stage`（初登场阶段，不抢写具体章号）；\n'
    '- 独立事务与诉求：`ongoing_affairs`（此人此刻自己正在办的私事——角色可以有自己的事，不必围绕主角转）、`want`（眼下最实在的诉求）；\n'
    '- 筹码、限制与知情边界：`ability_limits`（实力、资源与权限边界）、`golden_finger`（仅主角且仅当本书有设定时填写能力与硬代价，否则留空）、`knowledge_scope`（目前知道什么、不知道什么、消息来路是什么）；\n'
    '- 辨识与底线：`speech_and_habits`（说话腔调与处事做法特点，用具体行为习惯直写，不堆抽象形容词）、`fear_and_bottom_line`（软肋或底线）、`ooc_redline`（此人不会怎样行事）；\n'
    '- 成长方向（仅主角与核心成长人物填写）：`arc_start`、`arc_direction` 及 3–4 阶段 `arc_milestones`（`[{"stage":"阶段变化","trigger":"触发压力","status":"active/planned"}]`）。\n'
    '交付合法 JSON 对象 `{"character_cards": [...]}`。'
)


SUB2C_RELATIONS_PROMPT = (
    '你在做【第 2 步·子步骤 2C：已有关系网与主角视线外暗流】。\n'
    '请沿用 2B 的人物 `id` 与 `name`（不改名、不捏造不存在的 ID），只做两件实事：\n'
    '1. 已有关系（`character_relations`）：只记录**开篇已经存在往来或恩怨**、且确实影响后续抉择的人物关系；**开篇素不相识、尚无往来的角色，直接留空 `asymmetric_relations: []` 或省略该条，严禁硬凑关系**。每条已有关系写清 `target_id`、`target_name`、`initial_status`（`existing_bond` / `existing_grudge` / `strangers_at_ch1`）、`surface_attitude`、`true_attitude`、`shared_history`（具体往事）、`knows_about_target`（对对方知道与误判什么）；仅对师父/上司/核心劲敌/核心情感对象等极少数长线 L1/L2 关键人物，可加填 `attitude_evolution_stages`（按主角实绩或关键事件触发的多阶态度与待遇升级阶梯，普通熟人与过场路人不填）。\n'
    '2. 主角视线外的独立暗流（`npc_autonomous_events` 与可选 `villain_schemes`）：记录主角不在场时，其他人物或势力基于自身利益正在独立推进的事、触发阶段及何时撞进主线；无传统反派时 `villain_schemes` 可留空数组。\n'
    '只输出合法 JSON：{"character_relations": [{"character_id": "char_1", "character_name": "姓名", "asymmetric_relations": [...]}], '
    '"villain_schemes": [...], "npc_autonomous_events": [{"id": "npc_ev_1", "title": "事件名", "actors": ["char_2"], "trigger_window": "触发阶段", "offscreen_actions": "场外独立行动", "convergence_impact": "何时如何撞进主线"}]}。'
)


def _promote_first(d: dict[str, Any], target: str, aliases: tuple[str, ...]) -> None:
    if _nonempty(d.get(target)):
        return
    for alias in aliases:
        v = d.get(alias)
        if isinstance(v, (list, dict)):
            if v:
                d[target] = v
                return
        elif _nonempty(v):
            d[target] = _nonempty(v)
            return


def _pick_list_field(data: dict[str, Any], target: str, aliases: tuple[str, ...]) -> list[Any] | None:
    cur = data.get(target)
    if isinstance(cur, list) and cur:
        return cur
    for alias in aliases:
        cand = data.get(alias)
        if isinstance(cand, list) and cand:
            data[target] = cand
            return cand
    # Fallback: unwrap single nested dict/list container if present
    for v in data.values():
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            data[target] = v
            return v
        if isinstance(v, dict):
            for k2 in (target, *aliases):
                c2 = v.get(k2)
                if isinstance(c2, list) and c2:
                    data[target] = c2
                    return c2
    return None


def normalize_world_card(w: dict[str, Any]) -> dict[str, Any]:
    """Losslessly normalize a Step 2A world card into canonical card fields."""
    if not isinstance(w, dict):
        return {}
    out = dict(w)
    field_aliases: tuple[tuple[str, tuple[str, ...], int], ...] = (
        ('id', ('card_id', 'rule_id', 'world_id'), 80),
        ('title', ('card_name', 'rule_name', 'name', 'heading', 'world_name'), 120),
        ('rule', ('core_mechanism', 'rule_content', 'mechanic_definition', 'core_rule', 'rules', 'mechanic', 'description'), 680),
        ('cost', ('hard_costs', 'cost_and_backlash', 'institutional_and_environmental_cost', 'costs', 'price', 'drawback', 'penalty', 'backlash'), 420),
        ('limits', ('behavioral_constraints', 'character_behavioral_constraints', 'constraints', 'boundaries', 'information_boundary', 'restrictions'), 480),
        ('permissions', ('institutional_enforcement', 'enforcement', 'access_rules', 'authority', 'access_threshold'), 360),
        ('structural_tension', ('narrative_impact', 'conflict_engine', 'tension', 'contradiction', 'story_impact'), 420),
        ('locations', ('governing_scope', 'stage', 'map', 'scope', 'regions', 'key_locations', 'geography', 'places', 'stage_map'), 420),
        ('travel_and_connections', ('travel', 'routes', 'connections', 'travel_routes'), 420),
        ('exploration_hooks', ('hooks', 'adventure_hooks', 'encounters', 'local_hooks'), 420),
        ('professions_and_classes', ('professions', 'occupations', 'classes', 'guilds_and_trades', 'careers'), 420),
        ('physics_and_power_engine', ('physics_engine', 'power_engine', 'energy_rules', 'combat_physics', 'law_of_power'), 480),
        ('advancement_paths', ('upgrade_paths', 'cultivation_paths', 'progression_paths', 'breakthrough_rules'), 440),
        ('world_autonomous_events', ('autonomous_events', 'background_events', 'world_clock', 'macro_events', 'ongoing_world_events'), 560),
        ('opening_and_scene_world_anchors', ('lore_exposition_seeds', 'exposition_seeds', 'world_lore_seeds', 'faction_lore', 'lore_seeds', 'opening_anchors'), 480),
        ('lore_exposition_seeds', ('opening_and_scene_world_anchors', 'exposition_seeds', 'world_lore_seeds', 'faction_lore', 'lore_seeds'), 480),
        ('scene_visuals', ('visuals', 'atmosphere', 'stage_visuals', 'sensory_details', 'environment', 'scene_atmosphere', 'visual_anchor'), 480),
        ('factions_and_hierarchy', ('social_layers', 'factions', 'hierarchy', 'power_structure', 'social_hierarchy', 'organizations', 'class_structure'), 420),
        ('resources', ('resource_circulation', 'economy', 'key_resources', 'cultivation_resources', 'scarce_resources'), 380),
        ('time_and_terminology', ('terminology', 'realm_system', 'power_ladder', 'calendar', 'realm_tiers'), 360),
    )
    for dst, aliases, cap in field_aliases:
        cur = out.get(dst)
        if isinstance(cur, (dict, list)):
            flat = _flatten_rich_value(cur, cap)
            if flat:
                out[dst] = flat
        elif not _nonempty(cur):
            for ak in aliases:
                cand = out.get(ak)
                if cand not in (None, '', [], {}):
                    flat = _flatten_rich_value(cand, cap)
                    if flat:
                        out[dst] = flat
                        break
    if not _nonempty(out.get('text')):
        for ak in ('summary', 'overview', 'details'):
            if flat := _flatten_rich_value(out.get(ak), 680):
                out['text'] = flat
                break
    if not _nonempty(out.get('text')):
        summary_bits = [
            f'{lbl}：{out[k]}'
            for k, lbl in (
                ('rule', '核心机制'), ('locations', '地点方位'), ('scene_visuals', '现场画面'),
                ('factions_and_hierarchy', '势力阶层'), ('limits', '约束边界'), ('cost', '代价'),
                ('permissions', '权限执行'), ('structural_tension', '叙事张力'),
            )
            if _nonempty(out.get(k))
        ]
        if summary_bits:
            out['text'] = '；'.join(summary_bits)[:900]
    return out


def normalize_asymmetric_relations(
    raw_rels: Any,
    *,
    name_by_id: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Normalize asymmetric relation entries from 2B (`relationships`) or 2C (`asymmetric_relations`)."""
    if not isinstance(raw_rels, list):
        return []
    nmap = name_by_id or {}
    cleaned: list[dict[str, Any]] = []
    seen_targets: set[str] = set()
    for r in raw_rels:
        if not isinstance(r, dict):
            continue
        tid = _nonempty(r.get('target_id') or r.get('target_character_id') or r.get('id'))
        tnm = _nonempty(
            r.get('target_name')
            or r.get('target_character')
            or r.get('target')
            or r.get('name')
            or (nmap.get(tid) if tid else '')
        )
        if not tid and not tnm:
            continue
        key = tid or tnm
        if key in seen_targets:
            continue
        seen_targets.add(key)
        rel_type = _nonempty(r.get('relation_type') or r.get('relationship') or r.get('relation') or r.get('dynamic'))
        asym_ctx = _flatten_rich_value(
            r.get('asymmetric_context') or r.get('context') or r.get('description') or r.get('tension'), 260
        )
        surf = _flatten_rich_value(r.get('surface_attitude') or r.get('surface') or r.get('attitude') or rel_type, 180)
        true_att = _flatten_rich_value(r.get('true_attitude') or r.get('hidden_attitude') or r.get('hidden') or asym_ctx, 220)
        perceived = _flatten_rich_value(r.get('perceived_tier') or r.get('tier_gap') or r.get('power_dynamic'), 120)
        trust = _flatten_rich_value(r.get('trust') or r.get('trust_level'), 120)
        shared = _flatten_rich_value(r.get('shared_history') or r.get('history') or (asym_ctx if asym_ctx != true_att else ''), 220)
        knows = _flatten_rich_value(r.get('knows_about_target') or r.get('cognition_gap') or r.get('blind_spot') or asym_ctx, 240)
        init_status = _flatten_rich_value(r.get('initial_status') or r.get('starting_status'), 80)
        conn_event = _flatten_rich_value(r.get('connection_event') or r.get('meeting_event') or r.get('trigger_event'), 220)
        evo_path = _flatten_rich_value(r.get('evolution_path') or r.get('trajectory') or r.get('relation_arc'), 240)
        evo_stages = _flatten_rich_value(r.get('attitude_evolution_stages') or r.get('attitude_stages') or r.get('shift_stages'), 240)
        camp = _flatten_rich_value(r.get('counterparty_camp') or r.get('camp') or r.get('faction_camp'), 40)
        row: dict[str, Any] = {
            'target_id': tid or tnm,
            'target_name': tnm or tid,
            'attitude': surf or rel_type or '待定',
            'trust': trust,
            'knows_about_target': knows,
            'updated_at_chapter': int(r.get('updated_at_chapter') or 0),
        }
        if camp:
            row['counterparty_camp'] = camp
        if init_status:
            row['initial_status'] = init_status
        if conn_event:
            row['connection_event'] = conn_event
        if perceived:
            row['perceived_tier'] = perceived
        if surf:
            row['surface_attitude'] = surf
        if true_att:
            row['true_attitude'] = true_att
        if shared:
            row['shared_history'] = shared
        if evo_path:
            row['evolution_path'] = evo_path
        if evo_stages:
            row['attitude_evolution_stages'] = evo_stages
        cleaned.append(row)
    return cleaned


def normalize_character_card(
    c: dict[str, Any],
    *,
    name_by_id: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Losslessly normalize Step 2B/2C character dicts into canonical character card fields."""
    if not isinstance(c, dict):
        return {}
    out = dict(c)
    _promote_first(out, 'id', ('card_id', 'character_id', 'char_id'))
    _promote_first(out, 'name', ('character_name', 'full_name', 'card_name', 'title'))
    _promote_first(out, 'role', ('identity', 'position', 'archetype', 'character_role', 'faction_role'))
    _promote_first(out, 'character_tier', ('role_type', 'tier'))
    _promote_first(out, 'bound_atlas_id', ('prototype_id', 'atlas_id'))

    # Simple string/nested alias bridges
    str_bridges: tuple[tuple[str, tuple[str, ...], int], ...] = (
        ('want', ('core_motivation', 'core_desire', 'motivation', 'desire', 'goal', 'core_want'), 360),
        ('speech_and_habits', ('tone_and_habits', 'speaking_style', 'speech_style', 'voice_and_habits', 'habits', 'behavioral_anchor'), 420),
        ('fear_and_bottom_line', ('flaw_or_weakness', 'vulnerabilities', 'weakness', 'fear', 'bottom_line', 'blind_spots_and_flaws'), 420),
        ('ability_limits', ('capabilities_and_constraints', 'abilities', 'hard_constraints', 'power_and_limits', 'combat_style'), 520),
        ('knowledge_scope', ('cognition_and_information', 'knowledge', 'information_boundary', 'known_and_unknown'), 520),
        ('public_knowledge_scope', ('observable_knowledge_scope', 'tier_knowledge_domain', 'judging_yardstick'), 360),
        ('cognitive_baseline', ('old_world_baseline', 'experience_baseline'), 360),
        ('moral_stance', ('faction_stance', 'alignment', 'stance'), 260),
        ('attitudes_by_tier', ('relation_register', 'tiered_attitudes', 'speech_by_relation'), 420),
        ('ongoing_affairs', ('current_affairs', 'personal_business', 'daily_business', 'current_errand'), 320),
        ('daily_life_and_routine', ('personal_life', 'daily_routine', 'living_habits', 'home_and_routine', 'daily_life_routine'), 420),
        ('personal_key_events', ('own_key_events', 'personal_events', 'character_key_events', 'personal_plot_line'), 460),
        ('world_cognition', ('world_view', 'cognition_world', 'world_knowledge'), 320),
        ('advancement_cognition', ('upgrade_cognition', 'cultivation_cognition', 'progression_cognition'), 320),
        ('resource_cognition', ('cognition_resource', 'resource_sense', 'treasure_sense'), 320),
        ('goal_cognition', ('purpose_cognition', 'intent_cognition', 'interest_cognition'), 320),
        ('identity_expertise', ('role_expertise', 'professional_cognition', 'domain_expertise', 'status_knowledge'), 380),
        ('initial_distance_to_protagonist', ('initial_distance', 'starting_distance', 'first_meet_attitude'), 260),
        ('interaction_etiquette_and_tactics', ('dialogue_etiquette', 'etiquette_and_tactics', 'consultation_style'), 360),
        ('values_and_worldview_scale', ('values_scale', 'worldview_values', 'value_system', 'three_views'), 320),
        ('high_value_pursuit', ('current_desires', 'desires_and_pursuits', 'value_pursuit', 'aspirations'), 360),
        ('disdained_and_despised', ('dislikes', 'disdain_and_hate', 'despised_things', 'hates_and_disdains'), 320),
        ('obsession_or_distortion', ('obsession', 'core_obsession', 'ideological_distortion', 'inner_obsession', 'fixation'), 360),
        ('ooc_redline', ('ooc_redlines', 'redlines', 'taboos', 'consistency_redline'), 420),
        ('world_binding', ('world_rule_bindings', 'bound_world_rules', 'rule_bindings'), 360),
        ('life_background', ('background', 'life_history', 'daily_life', 'social_circle', 'origin'), 420),
        ('decision_and_bias', ('trigger_conditions', 'decision_style', 'cognitive_bias'), 420),
    )
    for dst, aliases, cap in str_bridges:
        cur = out.get(dst)
        if isinstance(cur, (dict, list)):
            flat = _flatten_rich_value(cur, cap)
            if flat:
                out[dst] = flat
        elif not _nonempty(cur):
            for ak in aliases:
                cand = out.get(ak)
                if cand not in (None, '', [], {}):
                    flat = _flatten_rich_value(cand, cap)
                    if flat:
                        out[dst] = flat
                        break

    # Combine identity + current_tier / identity_tier -> identity_and_appearance
    if not _nonempty(out.get('identity_and_appearance')):
        id_parts = [
            _flatten_rich_value(out.get(k), 180)
            for k in ('identity_tier', 'current_tier', 'identity', 'appearance')
            if out.get(k) not in (None, '', [], {})
        ]
        dedup_id = list(dict.fromkeys(p for p in id_parts if p))
        if dedup_id:
            out['identity_and_appearance'] = '｜'.join(dedup_id)[:380]

    # Combine attitude_matrix / hierarchy_attitudes -> operating_code (preserving tiered social behavior!)
    att_bits = [
        _flatten_rich_value(out.get(k), 420)
        for k in ('operating_code', 'attitude_matrix', 'hierarchy_attitudes')
        if out.get(k) not in (None, '', [], {})
    ]
    if att_bits:
        merged_op = '；'.join(dict.fromkeys(b for b in att_bits if b))
        if merged_op:
            out['operating_code'] = merged_op[:680]

    # Combine behavioral_anchor into speech_and_habits / memory_anchor without losing tone_and_habits!
    if beh := _flatten_rich_value(out.get('behavioral_anchor'), 220):
        if not _nonempty(out.get('memory_anchor')):
            out['memory_anchor'] = beh
        elif beh not in str(out.get('speech_and_habits') or ''):
            out['speech_and_habits'] = (str(out.get('speech_and_habits') or '') + '；标志动作：' + beh).strip('；')[:520]

    # Bridge high_value_pursuit -> want when want was left empty
    if not _nonempty(out.get('want')) and _nonempty(out.get('high_value_pursuit')):
        out['want'] = _flatten_rich_value(out.get('high_value_pursuit'), 360)

    # Synthesize rich character_depth from blind_spots_and_flaws / core_chips / obsession / values if empty
    if not _nonempty(out.get('character_depth')):
        depth_parts: list[str] = []
        if v := _flatten_rich_value(out.get('obsession_or_distortion'), 260):
            depth_parts.append(f'深层执念：{v}')
        if v := _flatten_rich_value(out.get('values_and_worldview_scale'), 240):
            depth_parts.append(f'价值标尺：{v}')
        if v := _flatten_rich_value(out.get('core_chips'), 280):
            depth_parts.append(f'核心筹码：{v}')
        if v := _flatten_rich_value(out.get('blind_spots_and_flaws'), 260):
            depth_parts.append(f'盲区与执念：{v}')
        if v := _flatten_rich_value(out.get('trigger_conditions'), 240):
            depth_parts.append(f'触发与破局反击：{v}')
        if v := _flatten_rich_value(out.get('vulnerabilities'), 240):
            depth_parts.append(f'软肋：{v}')
        if depth_parts:
            out['character_depth'] = '；'.join(depth_parts)[:680]

    # Fill life_background from identity/origin fields only (NEVER copy transient `situation` into `life_background`!)
    if not _nonempty(out.get('life_background')):
        bg_bits = [
            _flatten_rich_value(out.get(k), 180)
            for k in ('identity_tier', 'identity', 'origin', 'family_background')
            if out.get(k) not in (None, '', [], {})
        ]
        if bg_bits:
            out['life_background'] = '｜'.join(dict.fromkeys(b for b in bg_bits if b))[:360]

    # Mirror appear_stage <-> first_appear_stage so Step 2 & Step 3 stay aligned
    if _nonempty(out.get('appear_stage')) and not _nonempty(out.get('first_appear_stage')):
        out['first_appear_stage'] = _nonempty(out.get('appear_stage'))
    elif _nonempty(out.get('first_appear_stage')) and not _nonempty(out.get('appear_stage')):
        out['appear_stage'] = _nonempty(out.get('first_appear_stage'))

    # Mirror speech_and_habits -> voice so both downstream renderers see it
    if _nonempty(out.get('speech_and_habits')) and not _nonempty(out.get('voice')):
        out['voice'] = _nonempty(out.get('speech_and_habits'))

    # Normalize relationships from either `asymmetric_relations` or `relationships` / `relations`
    raw_rels = out.get('asymmetric_relations') or out.get('relationships') or out.get('relations')
    if isinstance(raw_rels, list) and raw_rels:
        norm_rels = normalize_asymmetric_relations(raw_rels, name_by_id=name_by_id)
        if norm_rels:
            out['asymmetric_relations'] = norm_rels

    # Ensure rich `text` fallback summarizes structured fields rather than staying empty
    if not _nonempty(out.get('text')):
        for ak in ('summary', 'profile', 'description', 'overview'):
            if flat := _flatten_rich_value(out.get(ak), 520):
                out['text'] = flat
                break
    if not _nonempty(out.get('text')):
        t_bits = [
            f'{lbl}：{out[k]}'
            for k, lbl in (
                ('role', '定位'), ('want', '核心诉求'), ('situation', '初始处境'),
                ('character_depth', '人物深度'), ('speech_and_habits', '言行习惯'),
            )
            if _nonempty(out.get(k))
        ]
        if t_bits:
            out['text'] = '；'.join(t_bits)[:760]
    return out


def validate_sub2a_world(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('2A 世界卡输出必须是 JSON 对象')
    worlds = _pick_list_field(data, 'world_cards', ('world_rules', 'worlds', 'rules', 'cards', 'world_settings'))
    if not isinstance(worlds, list) or not worlds:
        raise ValueError('2A 必须输出非空的 world_cards 列表')
    normalized: list[dict[str, Any]] = []
    for idx, w in enumerate(worlds, 1):
        if not isinstance(w, dict):
            raise ValueError(f'2A 第 {idx} 张世界卡必须是对象')
        nw_card = normalize_world_card(w)
        if not _nonempty(nw_card.get('title')):
            raise ValueError(f'2A 第 {idx} 张世界卡缺少 title')
        normalized.append(nw_card)
    data['world_cards'] = normalized


def validate_sub2b_cast(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('2B 人物卡输出必须是 JSON 对象')
    chars = _pick_list_field(data, 'character_cards', ('characters', 'cast', 'character_list', 'cards', 'profiles'))
    if not isinstance(chars, list) or not chars:
        raise ValueError('2B 必须输出非空的 character_cards 列表')
    name_by_id = {
        _nonempty(c.get('id') or c.get('card_id') or c.get('character_id')): _nonempty(c.get('name') or c.get('character_name'))
        for c in chars
        if isinstance(c, dict)
    }
    normalized: list[dict[str, Any]] = []
    for idx, c in enumerate(chars, 1):
        if not isinstance(c, dict):
            raise ValueError(f'2B 第 {idx} 张人物卡必须是对象')
        nc = normalize_character_card(c, name_by_id=name_by_id)
        if not _nonempty(nc.get('name')):
            raise ValueError(f'2B 第 {idx} 张人物卡缺少 name')
        normalized.append(nc)
    data['character_cards'] = normalized


def validate_sub2c_relations(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('2C 输出必须是 JSON 对象')
    if not isinstance(data.get('character_relations'), list) and not isinstance(data.get('character_cards'), list):
        _pick_list_field(
            data,
            'character_relations',
            ('relations', 'relationships', 'asymmetric_relations', 'faction_relations', 'cast_relations'),
        )
    if not isinstance(data.get('character_relations'), list) and not isinstance(data.get('character_cards'), list):
        raise ValueError('2C 必须输出 character_relations（或 character_cards）列表')


_CN_SEC_NUMS = ('一', '二', '三', '四', '五', '六', '七', '八')


def _next_cn_sec(idx: int) -> str:
    return _CN_SEC_NUMS[idx] if 0 <= idx < len(_CN_SEC_NUMS) else str(idx + 1)


def compile_sub2a_briefing(payload: dict[str, Any]) -> str:
    from nw.outline_refinement import render_project_intent_block

    sections: list[str] = []
    sec_i = 0
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    s1 = [f'## {_next_cn_sec(sec_i)}、全书大纲与首卷建卡清单（子步骤 2A：建立影响选择的世界公开规则与独立隐情层）']
    sec_i += 1
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards'))
    sections.append('\n'.join(s1))
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=False):
        sections.append(type_concepts)
    if plat2a := _resolve_platform_guidance(payload, 'story_cards', '2A'):
        sections.append(plat2a)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op2a := _render_operational_section(
        'step2', '2a', payload,
        context_text=_nonempty((payload.get('book_outline') or {}).get('world_and_cast_needs')),
        limit=2, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与世界规则规格（2A 世界建卡）',
    ):
        sections.append(op2a)
    if blk := _render_craft_packet(payload.get('craft_world_spec')):
        sections.append(f'## {_next_cn_sec(sec_i)}、世界规则基座\n' + blk)
        sec_i += 1
    existing = [c for c in (payload.get('existing_cards') or ()) if isinstance(c, dict) and c.get('kind') == 'world']
    if existing:
        s_ex = [f'## {_next_cn_sec(sec_i)}、已有世界卡（增量补卡时避免重复冲突）']
        sec_i += 1
        for c in existing[:10]:
            b = c.get('body') if isinstance(c.get('body'), dict) else {}
            s_ex.append(_render_world_card({'id': c.get('card_id'), **b}, compact=True))
        sections.append('\n'.join(s_ex))
    ref_lines = _render_reference_block(payload, corpus_limit=3, deconstruct_limit=3)
    if ref_lines:
        sections.append(f'## {_next_cn_sec(sec_i)}、世界规则核心转折资料与拆书参考\n' + '\n'.join(ref_lines))
    return '\n\n'.join(sections)


def compile_sub2b_briefing(payload: dict[str, Any], world_cards: list[dict[str, Any]]) -> str:
    from nw.outline_refinement import render_core_selling_point_anchor, render_project_intent_block

    sections: list[str] = []
    sec_i = 0
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_2b := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
        sections.append(csp_2b)
    s1 = [f'## {_next_cn_sec(sec_i)}、全书大纲与首卷核心名单（子步骤 2B：沿用大纲既有人名，直白精简建卡）']
    sec_i += 1
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards'))
    sections.append('\n'.join(s1))
    if world_cards:
        s_w = [f'## {_next_cn_sec(sec_i)}、子步骤 2A 已定世界规则卡（人物处境、私事与筹码须落在这些条件内）']
        sec_i += 1
        for w in world_cards[:10]:
            if isinstance(w, dict):
                s_w.append(_render_world_card(w, compact=True))
        sections.append('\n'.join(s_w))
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=True):
        sections.append(type_concepts)
    if plat2b := _resolve_platform_guidance(payload, 'story_cards', '2B'):
        sections.append(plat2b)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op2b := _render_operational_section(
        'step2', '2b', payload,
        context_text=_nonempty((payload.get('book_outline') or {}).get('world_and_cast_needs')),
        limit=3, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与人设规格（2B 人物档案）',
    ):
        sections.append(op2b)
    if blk := _render_craft_packet(payload.get('craft_cast_spec')):
        sections.append(f'## {_next_cn_sec(sec_i)}、人物群像基座\n' + blk)
        sec_i += 1
    if atlas_blk := _render_character_atlas_section(payload, mode='2b', limit=4):
        sections.append(atlas_blk)
    existing = [c for c in (payload.get('existing_cards') or ()) if isinstance(c, dict) and c.get('kind') == 'character']
    if existing:
        s_ex = [f'## {_next_cn_sec(sec_i)}、已有人物卡（增量补卡时避免重复）']
        sec_i += 1
        for c in existing[:12]:
            b = c.get('body') if isinstance(c.get('body'), dict) else {}
            s_ex.append(_render_character_card({'id': c.get('card_id'), **b}, mode='roster'))
        sections.append('\n'.join(s_ex))
    ref_lines = _render_reference_block(payload, corpus_limit=0, deconstruct_limit=0)
    if ref_lines:
        sections.append(f'## {_next_cn_sec(sec_i)}、人物设计核心转折资料（零删减）\n' + '\n'.join(ref_lines))
    return '\n\n'.join(sections)


def compile_sub2c_briefing(
    payload: dict[str, Any],
    world_cards: list[dict[str, Any]],
    character_cards: list[dict[str, Any]],
) -> str:
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_core_selling_point_anchor,
        render_project_intent_block,
        render_scoped_characters_for_stage,
    )

    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_2c := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
        sections.append(csp_2c)
    if bagu_2c := render_bagu_structure_method(payload, stage='2c'):
        sections.append(bagu_2c)
    if isinstance(bo := payload.get('book_outline'), dict) and bo:
        bo_lines = ['## 零、全书大纲核心矛盾、分卷落点与宏观暗流（2C 关系与场外暗流须紧扣此主干）']
        for bk, blbl in (
            ('title', '书名'),
            ('conflict', '全书核心冲突'),
            ('antagonist_force', '主要对手与阻力'),
            ('macro_events_and_schemes', '宏观暗流与外部局势'),
            ('world_factions_and_stakes', '势力与利益格局'),
        ):
            if bv := _nonempty(bo.get(bk)):
                bo_lines.append(f'- {blbl}：{bv[:300]}')
        if isinstance(vr := bo.get('volume_roadmap'), list) and vr:
            bo_lines.append('- 分卷路线落点（供暗线与阴谋对齐触发阶段）：')
            for v in vr[:3]:
                if isinstance(v, dict):
                    vtitle = _nonempty(v.get('title')) or f"第{v.get('volume_index', '?')}卷"
                    vbits = [x for x in (
                        _nonempty(v.get('chapter_span') or v.get('chapter_range')),
                        f"死结:{_nonempty(v.get('opening_deadlock'))[:80]}" if _nonempty(v.get('opening_deadlock')) else '',
                        f"阻力:{_nonempty(v.get('core_conflict'))[:80]}" if _nonempty(v.get('core_conflict')) else '',
                    ) if x]
                    bo_lines.append(f"  · 【{vtitle}】{'｜'.join(vbits)}")
        if isinstance(sa := bo.get('sub_arcs'), list) and sa:
            bo_lines.append('- 全书核心支线（供配角独立事件对齐）：')
            for arc in sa[:5]:
                if isinstance(arc, dict) and _nonempty(arc.get('title')):
                    bo_lines.append(
                        f"  · 【{_nonempty(arc['title'])}】{_nonempty(arc.get('trigger_and_person') or arc.get('main_line_return'))[:110]}"
                    )
        if len(bo_lines) > 1:
            sections.append('\n'.join(bo_lines))
    # Compact world & character summaries only (prevent 26k-34k context blowup!)
    s1 = ['## 一、2A 世界条件简表']
    for w in world_cards[:8]:
        if isinstance(w, dict):
            s1.append(_render_world_card(w, compact=True))
    if len(s1) > 1:
        sections.append('\n'.join(s1))
    char_summary = render_scoped_characters_for_stage(
        [
            {'id': _nonempty(c.get('id'), f'char_{idx}'), **c}
            for idx, c in enumerate(character_cards[:16], 1)
            if isinstance(c, dict)
        ],
        chapter_index=1,
        include_relations=False,
        max_chars=16,
    )
    if char_summary:
        sections.append(char_summary)
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=True):
        sections.append(type_concepts)
    if plat2c := _resolve_platform_guidance(payload, 'story_cards', '2C'):
        sections.append(plat2c)
    if pb2c := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb2c)
    if gkb2c := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb2c)
    if op2c := _render_operational_section(
        'step2', '2c', payload,
        context_text=_nonempty((payload.get('book_outline') or {}).get('macro_events_and_schemes')),
        limit=3, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与关系博弈规格（2C 关系与暗流）',
    ):
        sections.append(op2c)
    if blk := _render_craft_packet(payload.get('craft_relations_spec')):
        sections.append('## 二、人物关系与势力基座\n' + blk)
    if atlas_2c := _render_character_atlas_section(payload, mode='2c', limit=4):
        sections.append(atlas_2c)
    ref_lines = _render_reference_block(payload, corpus_limit=2, deconstruct_limit=2)
    if ref_lines:
        sections.append('## 三、关系与暗流核心转折资料与拆书参考\n' + '\n'.join(ref_lines))
    return '\n\n'.join(sections)


def independent_storylines(cards: dict[str, Any]) -> list[dict]:
    """Recover the event and the planned arc when old and new cards describe the same line."""
    by_title: dict[str, dict] = {}
    for key in ('npc_autonomous_events', 'npc_events', 'independent_subplot_arcs', 'subplot_arcs'):
        rows = cards.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = _nonempty(row.get('title') or row.get('name'))
            if not title:
                continue
            event = by_title.setdefault(title, {'title': title})
            for field, value in row.items():
                if value and not event.get(field):
                    event[field] = value
    return list(by_title.values())


def merge_story_cards_substeps(
    sub2a: dict[str, Any],
    sub2b: dict[str, Any],
    sub2c: dict[str, Any],
) -> dict[str, Any]:
    worlds = [normalize_world_card(w) for w in (sub2a.get('world_cards') or []) if isinstance(w, dict)]
    raw_chars = [c for c in (sub2b.get('character_cards') or []) if isinstance(c, dict)]
    name_by_id: dict[str, str] = {}
    for idx, c in enumerate(raw_chars, 1):
        cid = _nonempty(c.get('id') or c.get('card_id') or c.get('character_id'), f'char_{idx}')
        nm = _nonempty(c.get('name') or c.get('character_name'))
        if nm:
            name_by_id[cid] = nm

    chars: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    for idx, c in enumerate(raw_chars, 1):
        item = normalize_character_card(c, name_by_id=name_by_id)
        cid = _nonempty(item.get('id'), f'char_{idx}')
        item['id'] = cid
        chars.append(item)
        by_id[cid] = item
        if nm := _nonempty(item.get('name')):
            by_name[nm] = item

    # Merge 2C character_relations (both asymmetric_relations AND per-character enrichment fields!)
    rel_entries = sub2c.get('character_relations') or sub2c.get('character_cards') or []
    if isinstance(rel_entries, list):
        for row in rel_entries:
            if not isinstance(row, dict):
                continue
            cid = _nonempty(row.get('character_id') or row.get('id'))
            cname = _nonempty(row.get('character_name') or row.get('name'))
            target_card = by_id.get(cid) or by_name.get(cname)
            if target_card is None:
                continue
            # 1) Merge asymmetric_relations / relationships / relations
            raw_rels = row.get('asymmetric_relations') or row.get('relationships') or row.get('relations')
            norm_rels = normalize_asymmetric_relations(raw_rels, name_by_id=name_by_id) if isinstance(raw_rels, list) else []
            if norm_rels:
                existing_rels = list(target_card.get('asymmetric_relations') or [])
                seen_tgts = {
                    _nonempty(r.get('target_id') or r.get('target_name'))
                    for r in existing_rels if isinstance(r, dict)
                }
                for r in norm_rels:
                    tk = _nonempty(r.get('target_id') or r.get('target_name'))
                    if tk and tk not in seen_tgts:
                        existing_rels.append(r)
                        seen_tgts.add(tk)
                if existing_rels:
                    target_card['asymmetric_relations'] = existing_rels

            # 2) Losslessly fold 2C per-character depth / attitudes / chips / vulnerabilities / ooc_redlines
            norm_2c = normalize_character_card(row, name_by_id=name_by_id)
            for fk in (
                'identity_and_appearance', 'want', 'fear_and_bottom_line', 'ooc_redline',
                'world_binding', 'memory_anchor', 'life_background',
                'moral_stance', 'attitudes_by_tier', 'public_knowledge_scope', 'ongoing_affairs',
            ):
                if _nonempty(norm_2c.get(fk)) and not _nonempty(target_card.get(fk)):
                    target_card[fk] = norm_2c[fk]
            # Append complementary operating_code / character_depth / speech_and_habits instead of dropping!
            for fk, sep, cap in (
                ('operating_code', '；', 780),
                ('character_depth', '；', 780),
                ('speech_and_habits', '；', 560),
            ):
                v2c = _nonempty(norm_2c.get(fk))
                if v2c:
                    cur = _nonempty(target_card.get(fk))
                    if not cur:
                        target_card[fk] = v2c[:cap]
                    elif v2c[:32] not in cur:
                        target_card[fk] = f'{cur}{sep}{v2c}'[:cap]
            if _nonempty(target_card.get('speech_and_habits')):
                target_card['voice'] = target_card['speech_and_habits']

    # 3) Preserve 2C independent_subplot_arcs + npc_autonomous_events + villain_schemes!
    raw_schemes = list(sub2c.get('villain_schemes') or sub2c.get('antagonist_schemes') or [])
    clean_subplots: list[dict[str, Any]] = []
    for sp in independent_storylines(sub2c):
        sp_title = sp['title']
        sp_trig = _flatten_rich_value(sp.get('trigger_window') or sp.get('trigger_event') or sp.get('trigger'), 180)
        sp_impact = _flatten_rich_value(sp.get('convergence_impact') or sp.get('plot_turning_impact') or sp.get('impact'), 220)
        sp_actions = _flatten_rich_value(sp.get('offscreen_actions') or sp.get('autonomous_actions'), 260)
        progression = _flatten_rich_value(sp.get('progression'), 700)
        sp_world_imp = _flatten_rich_value(sp.get('world_impact') or sp.get('macro_impact'), 200)
        sp_camp = _nonempty(sp.get('faction_stance') or sp.get('camp'))
        raw_actors = sp.get('actors') or sp.get('participating_characters') or ()
        sp_chars = [str(x).strip() for x in (raw_actors if isinstance(raw_actors, (list, tuple)) else [raw_actors]) if str(x or '').strip()]
        clean_subplots.append({
            'id': _nonempty(sp.get('subplot_id') or sp.get('id'), f'subplot_{len(clean_subplots) + 1}'),
            'title': sp_title,
            'actors': sp_chars,
            'participating_characters': sp_chars,
            **({'faction_stance': sp_camp} if sp_camp else {}),
            'trigger_window': sp_trig,
            'trigger_event': sp_trig,
            **({'progression': progression} if progression else {}),
            'offscreen_actions': sp_actions,
            'autonomous_actions': sp_actions,
            **({'world_impact': sp_world_imp} if sp_world_imp else {}),
            'convergence_impact': sp_impact,
            'plot_turning_impact': sp_impact,
        })
        for pc in sp_chars:
            tc = by_id.get(pc) or by_name.get(pc)
            if tc is None:
                continue
            ms = list(tc.get('arc_milestones') or [])
            ms.append({
                'stage': f'独立暗线·{sp_title}：{sp_impact or sp_actions or progression}'[:180],
                'trigger': sp_trig[:120],
                'status': 'planned',
            })
            tc['arc_milestones'] = ms

    clean_schemes: list[dict[str, Any]] = []
    seen_sch_titles: set[str] = set()
    for sc in raw_schemes[:6]:
        if not isinstance(sc, dict):
            continue
        sc_title = _nonempty(sc.get('title') or sc.get('name'))
        if not sc_title or sc_title in seen_sch_titles:
            continue
        seen_sch_titles.add(sc_title)
        mid = _nonempty(sc.get('mastermind_id') or sc.get('actor_id'))
        mnm = _nonempty(sc.get('mastermind_name') or (name_by_id.get(mid) if mid else '') or sc.get('mastermind'))
        motive = _flatten_rich_value(sc.get('motive_and_obsession') or sc.get('motive'), 220)
        target = _flatten_rich_value(sc.get('target_and_stakes') or sc.get('target'), 220)
        stages = _flatten_rich_value(sc.get('stages') or sc.get('plan_steps'), 280)
        weakness = _flatten_rich_value(sc.get('exposure_weakness') or sc.get('weakness'), 220)
        trig = _flatten_rich_value(sc.get('trigger_window') or sc.get('trigger'), 160)
        clean_schemes.append({
            'id': _nonempty(sc.get('id'), f'scheme_{len(clean_schemes) + 1}'),
            'title': sc_title,
            'mastermind_id': mid,
            'mastermind_name': mnm,
            'motive_and_obsession': motive,
            'target_and_stakes': target,
            'stages': stages,
            'exposure_weakness': weakness,
            'trigger_window': trig,
        })
        tc = (by_id.get(mid) if mid else None) or (by_name.get(mnm) if mnm else None)
        if tc is not None:
            ms = list(tc.get('arc_milestones') or [])
            ms.append({
                'stage': f'暗线阴谋·{sc_title}：{stages or target}'[:180],
                'trigger': trig[:120],
                'status': 'planned',
            })
            tc['arc_milestones'] = ms

    # Also enforce L1/L2 relational focus without breaking legacy cards: keep L3 clean if empty
    result: dict[str, Any] = {'world_cards': worlds, 'character_cards': chars}
    if clean_subplots:
        result['independent_subplot_arcs'] = clean_subplots
        result['npc_autonomous_events'] = clean_subplots
    if clean_schemes:
        result['villain_schemes'] = clean_schemes
    return result


def check_story_cards_richness(
    world_cards: list[dict[str, Any]] | None,
    character_cards: list[dict[str, Any]] | None,
) -> list[str]:
    """Audit Step 2 card richness before persistence so empty-shell regressions are caught immediately."""
    warnings: list[str] = []
    worlds = [w for w in (world_cards or ()) if isinstance(w, dict)]
    chars = [c for c in (character_cards or ()) if isinstance(c, dict)]
    if len(worlds) >= 2:
        has_map_or_visual = any(
            _nonempty(w.get('locations')) or _nonempty(w.get('scene_visuals')) or _nonempty(w.get('factions_and_hierarchy'))
            for w in worlds
        )
        if not has_map_or_visual:
            warnings.append('世界卡缺少地点方位（locations）、舞台画面（scene_visuals）或势力阶层（factions_and_hierarchy）')
    if len(chars) >= 2:
        voiced = sum(1 for c in chars if _nonempty(c.get('speech_and_habits') or c.get('voice')))
        deep = sum(1 for c in chars if _nonempty(c.get('character_depth') or c.get('operating_code') or c.get('want')))
        with_rels = sum(1 for c in chars if isinstance(c.get('asymmetric_relations'), list) and c['asymmetric_relations'])
        if voiced == 0:
            warnings.append('人物卡全部缺少说话腔调与处事习惯（speech_and_habits/voice）')
        if deep == 0:
            warnings.append('人物卡全部缺少人物深度/处世铁律/核心诉求（character_depth/operating_code/want）')
        if with_rels == 0:
            warnings.append('人物卡全部缺少非对称人物关系（asymmetric_relations）')
    return warnings


# ══════════════════════════════════════════════════════════════════════════════
# STEP 2D (Real-Card Major-Event & Subplot Matrix Calibration onto book_outline)
# ══════════════════════════════════════════════════════════════════════════════

SUB2D_MAJOR_EVENTS_PROMPT = (
    '你在做【第 2 步·子步骤 2D：基于 1W 全书世界沙盘 + 2A/2B/2C 真实卡片的全书大事件链与支线母库定盘】。\n'
    '现在 **1W 全书宏观世界沙盘**（完整地图、势力分布、社会阶级、稀缺资源版图、世界现状）与第 2 步实卡（2A 首卷规则/地点/隐情层 + 2B 主角/关键反派/核心配角档案 + 2C 已有关系/反派阴谋/场外暗流）全部齐备。'
    '请你拿着完整沙盘与真实卡片，对 `finale_master_event`（L0 终局）、`book_major_events`（从 L0 终局往回倒推的 3–6 个全书级大事件链）、`macro_landmarks_and_bosses`、`volume_roadmap`（各卷 L1/L2）和 `sub_arcs`（六大分类 L3 支线母库）做最终实名实卡定盘：\n'
    '1. **L0 终局压轴大事件（`finale_master_event`）+ 倒推全书大事件链（`book_major_events`）定盘**：\n'
    '   逐条校验全书 3–6 个核心大事件是否都长在 1W 真实区域、势力、稀缺资源/阶级壁垒与世界现状上（填实 `world_atlas_anchor`），且一环扣一环把筹码/盟友/真相递给终局 L0（填实 `feeds_into_finale_chip`），每条写齐七槽字段与错开轮换的 `event_archetype`，并与 2A 隐情层和 `macro_landmarks_and_bosses` 严丝合缝咬合。\n'
    '2. **首卷（第 1 卷）全面实名实卡化（严守 L1/L2/L3 分层，不把 4–5 章 L4 途中偶遇小反派塞进全书大纲）**：\n'
    '   `world_macro_trigger` 锚定 1W 世界现状与 2A 真实外部变局；`volume_master_event` 输出完整的 **L1 本卷总大事件七槽对象**（并标注 `event_archetype` 从五大舞台形态 5 选 1 且相邻两卷错开轮换，实名锚定 2A 具体地点、2B 关键反派与盟友、2C 阴谋链与暗流、前文筹码伏笔、逼迫选择与反转代价、主角具体突破收获、不可逆卷末新局及下卷入口）；\n'
    '   `core_events_chain`（3–4 个 **L2 阶段主关口**）落清 6 要素：① 外部逼迫（迫不得已）与真实地点舞台；② 真实反派/阻力方及其动机算盘；③ 主角主动选择与先吃到的真亏/硬代价；④ 中段打破预期的认知/局势反转；⑤ 主角三维进度条与关键关系的实质改变；⑥ 不可逆结果与下阶段/下卷门票。\n'
    '3. **后续各卷（第 2 卷起）紧扣 1W 疆域阶梯与远期名录**：依据 1W 区域层级、势力分布、稀缺资源版图、2A 作者隐情层揭晓窗口与 `macro_landmarks_and_bosses`，把每卷 `volume_master_event`（七槽对象）、`opening_deadlock`、`core_events_chain`、`protagonist_three_bars`、`volume_subplot_seeds` 与 `volume_climax` 全部写实（严禁出现“某神秘强者/某未知地点”空壳）。\n'
    '4. **全书六大分类 L3 双向共生支线母库（`sub_arcs`）实卡校准（严禁与 L2 抄重、严禁越出六大分类白名单随意乱编）**：\n'
    '   每条必须填准 `subplot_category`（`机缘资源筹码` / `能力副职进阶` / `势力强援博弈` / `恩怨宿敌清算` / `情感羁绊私事` / `身世幕后暗查` 6 选 1）+ `origin_type`（`大事件衍生` 或 `途中人物生发`），第 1 卷支线必须实名挂靠 2A/2B/2C 已有角色与地点，写清 `id`、`title`、`volume_span`、`root_and_cast`、`protagonist_gain_and_shift` 与 `mainline_handoff`。\n'
    '5. **严守 1A/1W 锁定契约**：严禁擅自篡改书名、核心卖点、读者承诺、结局基调、主角姓名或推翻 1W 既定世界地图。\n'
    '返回合法 JSON：{"finale_master_event":{...},"book_major_events":[...],"macro_landmarks_and_bosses":{"landmarks":[...],"boss_ladder":[...]},"volume_roadmap":[...],"sub_arcs":[...],"key_turns":"全书核心大转折链（实卡定盘版）",'
    '"antagonist_force":"全书与首卷关键反派及势力梯队（对齐1W/2B/2C）","macro_events_and_schemes":"世界大事件与2C暗流总览",'
    '"consequence":"全书终局不可逆格局","calibration_notes":"本步基于1W沙盘与2A/2B/2C实卡校准的关键补强说明"}。'
)


def validate_sub2d_major_events(
    data: dict[str, Any],
    *,
    known_entities: set[str] | None = None,
    world_macro_atlas: dict[str, Any] | None = None,
) -> None:
    if not isinstance(data, dict):
        raise ValueError('2D 实卡大事件定盘输出必须是 JSON 对象')
    vr = data.get('volume_roadmap')
    sa = data.get('sub_arcs')
    if not (
        (isinstance(vr, list) and vr and any(isinstance(x, dict) for x in vr))
        or (isinstance(sa, list) and sa)
        or _nonempty(data.get('key_turns'))
    ):
        raise ValueError('2D 实卡大事件定盘必须输出校准后的 volume_roadmap（或 sub_arcs / key_turns）')

    from nw.major_event_specs import (
        check_book_major_events_chain,
        check_major_event_blueprint,
        check_subplots_governance,
        check_volume_event_archetype_rotation,
        collect_known_story_entities,
    )

    errs: list[str] = []
    strict_runtime = known_entities is not None
    atlas_for_check = data.get('world_macro_atlas') or world_macro_atlas
    if fme := data.get('finale_master_event'):
        errs.extend(check_major_event_blueprint(fme, scope_label='全书终局压轴大事件(L0)', require_chips=True))
    elif strict_runtime and isinstance(vr, list) and len(vr) >= 2:
        errs.append('多卷长篇 2D 定盘缺少全书终局压轴大事件七槽蓝图（finale_master_event）。')

    if bme := data.get('book_major_events'):
        min_cnt = 2 if (isinstance(vr, list) and len(vr) >= 2) else 1
        errs.extend(check_book_major_events_chain(bme, atlas=atlas_for_check, min_count=min_cnt))
    elif strict_runtime and atlas_for_check and isinstance(vr, list) and len(vr) >= 2:
        errs.append('多卷长篇已建 1W 世界沙盘，2D 定盘须输出从终局倒推的全书大事件链（book_major_events）。')

    stage_titles: list[str] = []
    if isinstance(vr, list):
        for idx, row in enumerate(vr, 1):
            if not isinstance(row, dict):
                continue
            vidx = row.get('volume_index') or idx
            if vme := row.get('volume_master_event'):
                errs.extend(check_major_event_blueprint(vme, scope_label=f'第{vidx}卷总大事件(L1)', require_chips=False))
            elif strict_runtime:
                errs.append(f'第{vidx}卷缺少本卷总大事件七槽蓝图（volume_master_event）。')
            chain = row.get('core_events_chain')
            if isinstance(chain, list):
                for ev in chain:
                    if m := re.search(r'【([^】]{2,30})】', _nonempty(ev)):
                        stage_titles.append(m.group(1))
        errs.extend(check_volume_event_archetype_rotation(vr))

    if isinstance(sa, list) and sa:
        ents = set(known_entities or ())
        if data.get('macro_landmarks_and_bosses') or atlas_for_check:
            ents |= collect_known_story_entities(
                macro_landmarks_and_bosses=data.get('macro_landmarks_and_bosses'),
                world_macro_atlas=atlas_for_check,
            )
        errs.extend(
            check_subplots_governance(
                sa,
                stage_titles=stage_titles,
                known_entities=ents or None,
                max_count=6,
                require_whitelist=strict_runtime,
                require_origin_type=strict_runtime,
                require_handoff=True,
                grounding_volume_index=1,
            )
        )
    if errs:
        raise ValueError('；'.join(errs[:6]))


def compile_sub2d_briefing(
    payload: dict[str, Any],
    world_cards: list[dict[str, Any]],
    character_cards: list[dict[str, Any]],
    sub2c: dict[str, Any] | None = None,
) -> str:
    """Compile Step 2D briefing: 1B draft book outline + real 2A worlds/secrets + 2B cast + 2C schemes/clocks."""
    from nw.outline_refinement import (
        render_core_selling_point_anchor,
        render_length_scale_block,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        split_world_public_and_secrets,
    )

    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_2d := render_core_selling_point_anchor(payload.get('book_outline'), compact=False):
        sections.append(csp_2d)
    if len_2d := render_length_scale_block(payload, stage='1b'):
        sections.append(len_2d)

    s1 = ['## 一、1B 全书大纲初稿（请保留锁定卖点与终局基调，基于下方真实卡片将各卷 6 要素大事件与支线母库定盘升级）']
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='book'))
    sections.append('\n'.join(s1))

    public_worlds, _, secrets = split_world_public_and_secrets(world_cards)
    if w_blk := render_scoped_worlds_for_stage(public_worlds, chapter_index=None, max_worlds=10):
        sections.append('## 二、2A 真实世界卡（大事件的舞台、硬规则、稀缺资源与世界自动运转事件）\n' + w_blk)
    if secrets:
        sec_lines = ['### 2A 作者隐情层（全书长线大事件与认知反转的底层真相，未到揭晓窗口不泄底给前期章节）']
        for s in secrets[:8]:
            ttl = _nonempty(s.get('title') or s.get('world_title'), '暗线')
            bits = [x for x in (
                f"底层真相:{_nonempty(s.get('truth'))[:200]}" if _nonempty(s.get('truth')) else '',
                f"前期表象:{_nonempty(s.get('visible_signs'))[:140]}" if _nonempty(s.get('visible_signs')) else '',
                f"初始知情方:{_nonempty(s.get('initial_knowers'))[:100]}" if _nonempty(s.get('initial_knowers')) else '',
                f"预计揭晓:第{s.get('unlock_chapter')}章" if s.get('unlock_chapter') else '',
            ) if x]
            if bits:
                sec_lines.append(f'- 【{ttl}】' + '｜'.join(bits))
        if len(sec_lines) > 1:
            sections.append('\n'.join(sec_lines))

    if c_blk := render_scoped_characters_for_stage(
        character_cards, chapter_index=1, include_relations=True, max_chars=16
    ):
        sections.append('## 三、2B/2C 真实核心人物档案与已有关系（主角、关键反派与重要配角）\n' + c_blk)

    c2 = sub2c if isinstance(sub2c, dict) else {}
    clk_lines: list[str] = ['## 四、2C 反派阴谋链与场外配角暗流（首卷与跨卷大事件必须直接咬合这些真实算盘）']
    for sc in (c2.get('villain_schemes') or c2.get('antagonist_schemes') or [])[:6]:
        if isinstance(sc, dict) and _nonempty(sc.get('title') or sc.get('name')):
            ttl = _nonempty(sc.get('title') or sc.get('name'))
            bits = [x for x in (
                f"主谋:{_nonempty(sc.get('mastermind_name') or sc.get('mastermind_id'))}" if _nonempty(sc.get('mastermind_name') or sc.get('mastermind_id')) else '',
                f"动机:{_nonempty(sc.get('motive_and_obsession'))[:140]}" if _nonempty(sc.get('motive_and_obsession')) else '',
                f"图谋:{_nonempty(sc.get('target_and_stakes'))[:140]}" if _nonempty(sc.get('target_and_stakes')) else '',
                f"步骤:{_nonempty(sc.get('stages'))[:180]}" if _nonempty(sc.get('stages')) else '',
                f"破绽:{_nonempty(sc.get('exposure_weakness'))[:140]}" if _nonempty(sc.get('exposure_weakness')) else '',
                f"触发窗口:{_nonempty(sc.get('trigger_window'))[:80]}" if _nonempty(sc.get('trigger_window')) else '',
            ) if x]
            clk_lines.append(f"- 【反派阴谋·{ttl}】{'｜'.join(bits)}")
    for sp in independent_storylines(c2)[:8]:
        if isinstance(sp, dict) and _nonempty(sp.get('title')):
            bits = [x for x in (
                f"人物:{_format_value(sp.get('actors'), 80)}" if sp.get('actors') else '',
                f"触发:{_nonempty(sp.get('trigger_window') or sp.get('trigger_event'))[:80]}" if _nonempty(sp.get('trigger_window') or sp.get('trigger_event')) else '',
                f"场外行动:{_nonempty(sp.get('offscreen_actions') or sp.get('autonomous_actions'))[:160]}" if _nonempty(sp.get('offscreen_actions') or sp.get('autonomous_actions')) else '',
                f"撞入主线:{_nonempty(sp.get('convergence_impact') or sp.get('plot_turning_impact'))[:160]}" if _nonempty(sp.get('convergence_impact') or sp.get('plot_turning_impact')) else '',
            ) if x]
            clk_lines.append(f"- 【场外暗流·{sp['title']}】{'｜'.join(bits)}")
    if len(clk_lines) > 1:
        sections.append('\n'.join(clk_lines))

    if pb2d := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb2d)
    if gkb2d := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb2d)
    from nw.major_event_specs import render_major_event_and_subplot_craft_block
    if me_2d := render_major_event_and_subplot_craft_block(payload, stage='2d'):
        sections.append(me_2d)
    if tb_2d := _render_adaptive_toolbox_section(payload, limit=4, heading='## 同题材全书大事件与长线推进实战技法参考'):
        sections.append(tb_2d)
    if ref_lines_2d := _render_reference_block(payload, corpus_limit=0, deconstruct_limit=2):
        sections.append('## 大事件 6 要素与反派/代价/反转核心资料\n' + '\n'.join(ref_lines_2d))
    return '\n\n'.join(sections)


def apply_sub2d_book_outline_calibration(
    book_body: dict[str, Any],
    sub2d: dict[str, Any] | None,
    *,
    normalize_sub_arcs_fn: Any = None,
) -> dict[str, Any]:
    """Merge Step 2D real-card major-event & subplot calibrations cleanly onto book_outline without losing 1A/1W/1B locks."""
    from nw.major_event_specs import (
        normalize_book_major_events,
        normalize_macro_landmarks_and_bosses,
        normalize_major_event_blueprint,
        normalize_subplot_category,
        normalize_world_macro_atlas,
    )

    calibrated = dict(book_body or {})
    if not isinstance(sub2d, dict) or not sub2d:
        return calibrated
    if wma := normalize_world_macro_atlas(sub2d.get('world_macro_atlas')):
        calibrated['world_macro_atlas'] = wma
    if fme := normalize_major_event_blueprint(sub2d.get('finale_master_event')):
        calibrated['finale_master_event'] = fme
    if bme := normalize_book_major_events(sub2d.get('book_major_events')):
        calibrated['book_major_events'] = bme
    if mlb := normalize_macro_landmarks_and_bosses(sub2d.get('macro_landmarks_and_bosses')):
        calibrated['macro_landmarks_and_bosses'] = mlb
    if isinstance(raw_vr := sub2d.get('volume_roadmap'), list) and raw_vr:
        clean_vr = []
        for row in raw_vr:
            if isinstance(row, dict) and (_nonempty(row.get('title')) or row.get('volume_index')):
                r_copy = dict(row)
                if 'volume_master_event' in r_copy:
                    norm_vme = normalize_major_event_blueprint(r_copy.get('volume_master_event'))
                    if norm_vme:
                        r_copy['volume_master_event'] = norm_vme
                clean_vr.append(r_copy)
        if clean_vr:
            calibrated['volume_roadmap'] = clean_vr
    if isinstance(raw_sa := sub2d.get('sub_arcs'), list) and raw_sa:
        if callable(normalize_sub_arcs_fn):
            norm_sa = normalize_sub_arcs_fn(raw_sa)
        else:
            norm_sa = []
            for r in raw_sa:
                if isinstance(r, dict) and _nonempty(r.get('title') or r.get('name')):
                    rc = dict(r)
                    if cat := normalize_subplot_category(rc.get('subplot_category'), rc.get('axis_type')):
                        rc['subplot_category'] = cat
                    norm_sa.append(rc)
        if norm_sa:
            calibrated['sub_arcs'] = norm_sa
    for fk, cap in (
        ('key_turns', 1200),
        ('antagonist_force', 900),
        ('macro_events_and_schemes', 1200),
        ('consequence', 800),
        ('calibration_notes', 600),
    ):
        if val := _nonempty(sub2d.get(fk)):
            calibrated[fk] = val[:cap]
    return calibrated


# ══════════════════════════════════════════════════════════════════════════════
# STEP 2V: 跨卷按需增量解锁（第 2 卷起进入 3A 前自动对照 1W 沙盘解锁新区域与完整人物卡）
# ══════════════════════════════════════════════════════════════════════════════

SUB2V_VOLUME_UNLOCK_PROMPT = (
    '你在做【第 2 步·跨卷按需解锁 2V：对照 1W 全书沙盘与上卷结局，解锁本卷新区域世界卡、升级本卷完整人物卡，并将旧地图不随行老人物切入休眠】。\n'
    '请严格遵守四条硬规则（严禁把后卷/终局远期 BOSS 提前拉进本卷，严禁对旧人物改名或抹除历史状态）：\n'
    '一、解锁新区域战术世界卡（`new_world_cards`）：对照上方【本卷需展开的 1W 新区域与势力】，只把主角本卷真正踏入的新区域、新势力、新规矩、资源代价、地点动线与该域隐情（可选 `secrets`）细化为可写戏的世界卡；若本卷仍在已建卡的旧区域展开，可留空数组 `[]`；\n'
    '二、升级与补建本卷完整活人人物卡（`unlocked_character_cards`，与 2B 同深度，绝不写薄纸片名字条）：\n'
    '   1. 凡上方【必须实名解锁的 1W 本卷核心人物】清单中的每一位人物，必须**严格沿用原实名**升级为完整活人深卡，写清 `id`、`name`、`character_tier`（`core`/`supporting`）、`role`、`situation`、`ongoing_affairs`（眼下自己正在办的私事）、`want`、`ability_limits`、`knowledge_scope`、`speech_and_habits`（具体说话与处事习惯）、`fear_and_bottom_line`、`ooc_redline`、已有 `asymmetric_relations` 与（核心人物可选）`arc_milestones`；\n'
    '   2. 按本卷 1W 势力生态与本卷大事件需要，可按需补建 1–4 位本卷核心新人物/卷级对手（一次性过场路人不建卡）；\n'
    '   3. 严禁解锁上方【后卷/终局锁定人物】中的任何远期角色；\n'
    '三、旧地图休眠与唤醒管理（`dormant_character_ids` 与 `reactivated_character_ids`）：\n'
    '   1. 上一卷留在旧地图、本卷暂不随行的非主角人物，将其卡 ID 列入 `dormant_character_ids`（系统保留他们截至上卷末的全部最新状态与关系，平时不塞入新图上下文，后续重逢/传信随时自动唤醒；**主角绝不可列入休眠**）；\n'
    '   2. 若本卷重回旧地图或与此前休眠人物产生直接交集，将其卡 ID 列入 `reactivated_character_ids`；\n'
    '四、本卷新势力场外暗流（可选 `villain_schemes` 与 `npc_autonomous_events`）：记录本卷新登场对手/势力在主角视线外独立推进的算盘与事件钟。\n'
    '返回合法 JSON：{"new_world_cards":[...],"unlocked_character_cards":[...],"dormant_character_ids":[...],'
    '"reactivated_character_ids":[...],"villain_schemes":[...],"npc_autonomous_events":[...]}。'
)


def validate_sub2v_unlock(
    data: dict[str, Any],
    *,
    required_unlock_cast_names: tuple[str, ...] | list[str] = (),
    forbidden_future_cast_names: tuple[str, ...] | list[str] = (),
    protagonist_id: str = 'char_1',
    require_any_unlock: bool = False,
) -> None:
    """Validate Step 2V cross-volume incremental unlock payload."""
    if not isinstance(data, dict):
        raise ValueError('2V 跨卷按需解锁输出必须是 JSON 对象')
    from nw.major_event_specs import _is_placeholder_entity_name

    # Alias normalization in-place so downstream persistence reads canonical keys cleanly.
    if not isinstance(data.get('unlocked_character_cards'), list):
        for ak in ('character_cards', 'new_character_cards', 'unlock_characters'):
            if isinstance(data.get(ak), list):
                data['unlocked_character_cards'] = data[ak]
                break
        else:
            data.setdefault('unlocked_character_cards', [])
    if not isinstance(data.get('new_world_cards'), list):
        for ak in ('world_cards', 'unlocked_world_cards'):
            if isinstance(data.get(ak), list):
                data['new_world_cards'] = data[ak]
                break
        else:
            data.setdefault('new_world_cards', [])
    if not isinstance(data.get('dormant_character_ids'), list):
        for ak in ('dormant_ids', 'sleep_character_ids'):
            if isinstance(data.get(ak), list):
                data['dormant_character_ids'] = data[ak]
                break
        else:
            data.setdefault('dormant_character_ids', [])
    if not isinstance(data.get('reactivated_character_ids'), list):
        for ak in ('wake_character_ids', 'reactivate_ids'):
            if isinstance(data.get(ak), list):
                data['reactivated_character_ids'] = data[ak]
                break
        else:
            data.setdefault('reactivated_character_ids', [])

    unlocked_chars = [c for c in data['unlocked_character_cards'] if isinstance(c, dict)]
    new_worlds = [w for w in data['new_world_cards'] if isinstance(w, dict)]
    dormant_ids = [str(x).strip() for x in data['dormant_character_ids'] if str(x or '').strip()]
    react_ids = [str(x).strip() for x in data['reactivated_character_ids'] if str(x or '').strip()]

    if protagonist_id and protagonist_id in dormant_ids:
        raise ValueError(f'2V 不可将主角卡（{protagonist_id}）设为休眠 dormant')

    unlocked_names: set[str] = set()
    for idx, w in enumerate(new_worlds, 1):
        ttl = _nonempty(w.get('title') or w.get('name'))
        if not ttl:
            raise ValueError(f'2V 第 {idx} 张新世界卡缺少标题 title')
        if _is_placeholder_entity_name(ttl):
            raise ValueError(f'2V 新世界卡名称「{ttl}」含占位虚词，请沿用 1W 真实区域或势力名')
        if not any(_nonempty(w.get(k)) for k in ('rule', 'limits', 'locations', 'resources', 'factions_and_hierarchy', 'text')):
            raise ValueError(f'2V 新世界卡「{ttl}」缺少具体规则、地点或势力实质内容')

    living_keys = (
        'speech_and_habits', 'voice', 'knowledge_scope', 'ability_limits',
        'ongoing_affairs', 'situation', 'fear_and_bottom_line', 'ooc_redline', 'text',
    )
    for idx, c in enumerate(unlocked_chars, 1):
        nm = _nonempty(c.get('name') or c.get('character_name'))
        if not nm:
            raise ValueError(f'2V 第 {idx} 张解锁人物卡缺少姓名 name')
        if _is_placeholder_entity_name(nm):
            raise ValueError(f'2V 解锁人物名「{nm}」含占位虚词，请使用 1W 真实姓名或正式命名')
        unlocked_names.add(nm)
        if not (_nonempty(c.get('role')) or _nonempty(c.get('want'))):
            raise ValueError(f'2V 解锁人物「{nm}」缺少基本定位 role 或核心诉求 want')
        filled_living = sum(1 for k in living_keys if _nonempty(c.get(k)))
        if filled_living < 2:
            raise ValueError(
                f'2V 解锁人物「{nm}」档案过薄（仅填 {filled_living} 项活人维度），请补齐说话习惯、知情范围、能力边界、眼下私事或处境等至少 2 项'
            )

    req_names = [str(x).strip() for x in (required_unlock_cast_names or ()) if str(x or '').strip()]
    missing_req = [nm for nm in req_names if nm not in unlocked_names]
    if missing_req:
        raise ValueError(
            f'2V 漏解锁本卷归属的 1W 战略核心人物：{"、".join(missing_req)}。请严格沿用原实名升级为完整人物卡'
        )

    forb_names = {str(x).strip() for x in (forbidden_future_cast_names or ()) if str(x or '').strip()}
    leaked_future = [nm for nm in unlocked_names if nm in forb_names]
    if leaked_future:
        raise ValueError(
            f'2V 严禁提前解锁后卷/终局远期人物：{"、".join(leaked_future)}。请将其留在 1W 等待所属卷再解锁'
        )

    if require_any_unlock and not (unlocked_chars or new_worlds or dormant_ids or react_ids):
        raise ValueError('2V 跨卷按需解锁未产出任何新世界卡、解锁人物卡或休眠/唤醒状态变更')


def compile_sub2v_briefing(payload: dict[str, Any]) -> str:
    """Compile a focused briefing for Step 2V cross-volume incremental world & cast unlocking."""
    from nw.outline_refinement import (
        render_core_selling_point_anchor,
        render_project_intent_block,
    )

    vidx = int(payload.get('volume_index') or 2)
    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
        sections.append(csp)

    # 1. Book outline handoff scoped to volume_index (includes 1W macro atlas + current L1 master event)
    s1 = [f'## 一、第 {vidx} 卷大纲交接包与 1W 全书沙盘坐标']
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='volume', volume_index=vidx))
    sections.append('\n'.join(s1))

    # 2. Deterministic 1W unlock targets computed by extract_volume_unlock_targets
    targets = payload.get('unlock_targets') if isinstance(payload.get('unlock_targets'), dict) else {}
    s2 = [f'## 二、★ 第 {vidx} 卷从 1W 沙盘自动筛选的按需解锁与防剧透清单']
    u_regs = targets.get('unlock_regions') or []
    if u_regs:
        s2.append('- 待细化为本卷战术世界卡的 1W 新区域：')
        for r in u_regs:
            if isinstance(r, dict):
                s2.append(
                    f"  · 【区域·{_nonempty(r.get('region_name'))}】层级:{_nonempty(r.get('tier_level'))}"
                    f"｜登场:{_nonempty(r.get('appear_stage'))}｜特征:{_nonempty(r.get('core_features_and_entry_threshold'))[:160]}"
                )
    else:
        s2.append('- 本卷无未展开的新 1W 区域（如本卷开辟细分场景可按需补卡，否则 `new_world_cards` 可留空）。')

    u_facs = targets.get('unlock_factions') or []
    if u_facs:
        s2.append('- 本卷新涉入的 1W 势力：')
        for f in u_facs:
            if isinstance(f, dict):
                s2.append(
                    f"  · 【势力·{_nonempty(f.get('faction_name'))}】盘踞:{_nonempty(f.get('region'))}"
                    f"｜诉求:{_nonempty(f.get('core_interest_and_stance'))[:140]}"
                )

    u_cast = targets.get('unlock_cast') or []
    if u_cast:
        s2.append('- ★ 必须沿用实名升级为完整人物卡的 1W 本卷核心人物：')
        for c in u_cast:
            if isinstance(c, dict):
                s2.append(
                    f"  · 【必解锁·{_nonempty(c.get('name'))}】定位:{_nonempty(c.get('camp_role'))}"
                    f"｜所属:{_nonempty(c.get('region_and_faction'))}｜登场:{_nonempty(c.get('appear_stage'))}"
                    f"｜核心执念:{_nonempty(c.get('core_motive_and_tension'))[:160]}"
                )
    else:
        s2.append('- 1W 中归属本卷的战略核心人物已全部建卡（仍可按本卷 1W 势力生态补建 1–4 位本卷重量级新人物）。')

    f_cast = targets.get('future_locked_cast') or []
    if f_cast:
        s2.append(
            '- ⛔ 严格锁定留给后卷/终局的远期人物（本步严禁提前建卡）：'
            + '、'.join(
                f"{_nonempty(c.get('name'))}（{_nonempty(c.get('appear_stage'))}）"
                for c in f_cast if isinstance(c, dict) and _nonempty(c.get('name'))
            )
        )
    sections.append('\n'.join(s2))

    # 3. Previous volume outcome & current world/cast state (to decide who goes dormant vs accompanies)
    s3 = ['## 三、上卷卷末静态新局与现有卡片台账（决定谁随行、谁切入旧地图休眠 dormant、谁重新唤醒）']
    if prev_mu := payload.get('prev_volume_map_unlock'):
        from nw.major_event_specs import format_map_unlock_trigger_prose

        if mu_txt := format_map_unlock_trigger_prose(prev_mu):
            s3.append(f'- ★ 上卷卷末跨卷换图因果接口（新图软重置压力与继承资产）：{mu_txt}')
    for vs in (payload.get('volume_summaries') or ())[-3:]:
        if isinstance(vs, dict):
            s3.append(
                f"- 前卷《{_nonempty(vs.get('title'))}》（第{vs.get('chapter_start', '?')}-{vs.get('chapter_end', '?')}章）："
                f"{_nonempty(vs.get('summary_text'))[:320]}"
            )
    if existing_worlds := payload.get('existing_world_summaries'):
        s3.append('- 已有世界卡（勿重复建卡）：' + '、'.join(str(x) for x in existing_worlds[:14]))
    if existing_chars := payload.get('existing_character_roster'):
        s3.append('- 已有全部人物卡台账：')
        for row in existing_chars[:24]:
            if isinstance(row, dict):
                s3.append(
                    f"  · {row.get('id', '')}「{row.get('name', '')}」"
                    f"[{row.get('character_tier', '') or 'cast'}｜状态:{row.get('lifecycle_status', 'active')}]"
                    f"｜身份:{_nonempty(row.get('role'))[:40]}"
                    + (f"｜当前所在:{_nonempty(row.get('last_known_location'))[:60]}" if _nonempty(row.get('last_known_location')) else '')
                    + (f"｜最新实况:{_nonempty(row.get('current_state') or row.get('situation'))[:100]}" if _nonempty(row.get('current_state') or row.get('situation')) else '')
                )
    sections.append('\n'.join(s3))

    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    return '\n\n'.join(sections)


# ══════════════════════════════════════════════════════════════════════════════
# STEP 3 SUB-STEPS (3A 整卷大盘倒推 → 3U 当前 4–5 章单元主支线做局 → 3B/3C 逐章落章)
# ══════════════════════════════════════════════════════════════════════════════

SUB3A_VOLUME_STORY_PROMPT = (
    '你在做【第 3 步·子步骤 3A：整卷大盘与自主支线排布（从卷末大高潮倒推整卷阶段与支线骨架）】。\n'
    '请直接读入上方已定全书大纲（含本卷 6 要素大事件骨架与世界大变局）、世界卡（具体地点/动线/资源/势力/世界自动运转事件）、人物卡（真实身份/日常事务/正在办的私事/关系）、2C 反派阴谋与场外暗流，以及（第2卷起的）前卷未完续接支线、未了伏笔与静态事实，'
    '把**整卷大事件与支线骨架彻底实名实体化**——**先锁定卷末大高潮与 1–2 个令人难忘的名场面，再往回倒推前面各阶段必须埋下的外部逼迫（迫不得已）、主角主动选择与真吃亏/硬代价、筹码积累、中段认知反转与支线交汇**（本步不急着硬拆前 8 章槽位，具体 4–5 章做局留给下一步 3U 专心构思）：\n'
    '一、整卷 L2 阶段主路径架构（`volume_stages` 数组，通常 4–6 段，每段约 8–15 章，**必须连续覆盖本卷全部章区间**）：\n'
    '   把上方 2D 定好的**本卷 L1 总大事件与阶段主关口**倒推拆实成主角一步步必须闯过的阶段主路径（不把 4–5 章 L4 途中偶遇小副本提前写死在此）。每段写清 `title`、`chapter_range`、`event_archetype`（从五大事件舞台形态 5 选 1 且相邻两段严禁连撞同形态）、`propulsion_mode`（从七大推进触发方式 7 选 1 且相邻两段错开轮换，全卷至少 30% 转折由配角私事或世界自动运转/暗线发起）、`caused_by_prev`（承接上段哪项静态结果；首段写本卷起点局面）、`protagonist_journey`（本段由哪些具体人物在哪些具体地点办成哪几件大事、遇到哪位具体对手阻挠、如何破局）、`clock_convergence`（哪条 L3 平行支线/2C暗线在此撞进主线，无则留空）、`cost_and_shift`（本段结束后的具体静态改变：主角实力/资源/物件/身份/处境与关键人物、势力格局实际变成什么，直接推入下段）及可选 `map_unlock_trigger`（当本段撬开卷内新子区域，或卷末阶段撬开下一卷大地图时必填，写清 `target_region_or_area`、`unlock_scope`、`propulsion_mode`、`entry_threshold_and_chip` 及跨卷时的 `soft_reset_and_kept_assets`）。\n'
    '二、全卷 L3 双向共生支线排布（`sub_arcs` 数组，2–4 条，**严禁与上面 `volume_stages` 主路径重复抄写，严禁越出六大支线分类白名单随意乱编**，遵循“先承接大纲本卷支线母体 + 允许在引力内有限自主生长”双原则）：\n'
    '   - **强制承接与白名单分类**：凡上方【本卷大纲硬交接包】分给本卷的 `volume_subplot_seeds` / 大纲 `sub_arcs`，本卷必须全部承接并落到真实人物与地点上（不可丢失，也不可提前消耗留给后卷的支线）；每条支线必须落入六大白名单 `subplot_category`（`机缘资源筹码` / `能力副职进阶` / `势力强援博弈` / `恩怨宿敌清算` / `情感羁绊私事` / `身世幕后暗查` 6 选 1）；\n'
    '   - **两类共生来源与双出口规则**：每条支线明确标注 `origin_type`（`大事件衍生` 或 `途中人物生发`）与 `exit_mode`（**`当段收口换筹码`**——本段/本卷闭环拿钱财、资源、盟友或新地图通行令反哺主线；或 **`途中留痕埋伏笔`**——推进主线/换图途中自然相遇留物理载体或人情梁子，写清后段或下卷新地图回收窗口）；所有人物与地点必须挂靠 1W/2A/2B 实卡或登记进 `volume_l2_cast`，绝不沦为游离闲笔；\n'
    '   每条写清：`id`、`title`、`subplot_category`（六大白名单 6 选 1）、`origin_type`（`大事件衍生` 或 `途中人物生发`）、`exit_mode`（`当段收口换筹码` 或 `途中留痕埋伏笔`）、`source_and_cast`（承接大纲哪条支线母体，或从哪段途中人物私事/世界条件长出，涉及哪几位实名人物与具体地点）、`chapter_span`（起止章区间，如“第3-9章”）、`concrete_steps`（从起线、中途变数到撞进主线的依次具体做法与变化）、`closure_static_changes`（收口或埋线后落定的具体静态改变：① 主角落袋的实物/资源/本领/盟友/情报/通行令或伏笔载体；② 涉事配角处境与关系实际变成什么；③ 如何反哺本卷 L1 总大事件或撬开后续新地图/下卷伏笔）。\n'
    '三、卷末定调与实体补充：写清 `opening_situation`、`goal`、`turn`（卷中核心大转折与名场面）、`ending_shift`（卷末大高潮后落定的不可逆静态新局、各方余波与下卷接口）、`volume_promises`（本卷伏笔埋设、休眠期与揭示窗口）与本卷按需新增的 T2 阶段功能人物 `volume_l2_cast`（可选，仅登记挂靠本卷 1W/2A 真实势力且跨 3–10 章起作用的人物，一次性路人不登记；每项写实 `name`、`role`、`first_appear_chapter`、`want`、`own_errand`、`speech_and_habits`、`ability_limits`、`knowledge_scope`、`story_connection`、`exit_condition`，严禁只写空壳名字条）；`chapter_slots` 可留空或只给极简边界。\n'
    '严禁写空洞汇报腔（如“能力落地见效”“核心冲突打破平静”“营造压迫感”），不抢写正文对白和散文描写。\n'
    '返回合法 JSON：{"title":"本卷标题","opening_situation":"卷首静态局面","goal":"本卷核心目标","turn":"卷中核心大转折与名场面","ending_shift":"卷末不可逆新局、余波与下卷接口",'
    '"volume_stages":[...],"sub_arcs":[...],"volume_l2_cast":[],"volume_promises":[],"chosen_craft":""}。'
)

SUB3U_UNIT_CRAFT_PROMPT = (
    '你在做【第 3 步·子步骤 3U：当前单元（4–5 章）L4 中途遭遇事件与主支线做局】。\n'
    '【核心任务：先不要切章号！不要分第1章第2章！严禁把本单元写成“直奔目标打卡完成任务”的平推流程！】\n'
    '请站在四层事件结构的 **L4 单元中途遭遇层**：主角此刻正走在上方 3A 定好的某段 **L2 阶段主路径**（冲向本卷 L1 总大事件）或 **L3 活跃支线**途中；你要拿着上方**具体地点的规矩与动线**、**当地小势力/临时对手或核心人物的真实私事/弱点/利益**、**前文已定静态事实**，为这 4–5 章做透 **1 场抓人、有中途截胡/意外岔子、有反转、有记忆点的单元闭环故事局**——打完这场 L4 遭遇局，既实质推进 L2 阶段主路径迈进一大步，又顺手拉动、埋下或收口 1–2 条 L3 活跃支线：\n'
    '1. `unit_title`、`chapter_range`（如“第1-5章”）、`dominant_conflict_type`（从上方板块43八类冲突中选 1–2 个主导冲突，刻意与上一单元错开轮换，不给单场琐碎小事硬套分类）、`propulsion_mode`（从七大推进触发方式 7 选 1 并与上一单元错开）与 `info_source_and_entry`（按 116.6/121.11 写清触发消息源或功能 NPC 凭什么真实身份、自身利益与场所动线在此刻自然出现，绝不站街发任务）；\n'
    '2. `climax_and_setpiece`（**先倒推终点**：本单元高潮名场面具体在哪个地点发生、主角靠什么真本事/信息差/规则漏洞完成翻盘、为什么让读者拍案解气，以及高潮同时叠合的处境/关系变化）；\n'
    '3. `opponent_concrete_scheme`（本单元核心对手或阻力方基于自身真实利益、规矩与信息范围，具体下的 1–2 步硬招或算计——绝不降智送人头，并写清他的真实破绽藏在哪块盲区或软肋上）；\n'
    '4. `pressure_setback_and_counter`（按“外部压迫与时间期限 → 主角初次试探或应对真吃一次亏/被逼进死角并留下实际代价 → 主角被迫去换什么关键筹码 → 借这笔筹码与信息差完成翻盘 → 翻盘后立刻滚出的下一波新余波”写出实打实的因果经过，全写具体人物、具体地点、具体做法与静态改变）；\n'
    '5. `unit_subplots`（本单元穿插展开、收口或埋伏笔的 1–2 条具体支线数组，每项含：`arc_id_or_title`、`exit_mode`（`当段收口换筹码` 或 `途中留痕埋伏笔`）、`root_from_cast_or_world`（长自哪位具体配角私事、主角短板或世界条件）、`unexpected_turn`（中段意料之外的岔子或由配角主动发起的转折）、`closure_gain_and_mainline_key`（若本单元闭合则明写主角落袋的硬收获及它如何正好成为本单元主线破局钥匙；若为途中埋伏笔则写清留下的物理载体/人情与后续新地图/后单元回收窗口））；\n'
    '6. `info_gap_ledger`（本单元信息差账本对象：`protagonist_and_reader_know` 主角与读者握有哪些底牌或实情、`opponent_misjudgment` 对手与在场旁人误判了什么、`reveal_moment` 在哪一具体实事节点当场揭破哪一层）；\n'
    '7. `active_cast_and_locations`（本单元真正起作用的具体人物与具体地点，不塞无关闲人；配角或对手影响主线不必次次亲自碰面，允许通过消息、物件、断供渠道或场外行动构成间接交集，区分「在场 / 场外 / 提及」）及可选 `map_unlock_trigger`（若本单元通过筹码、引荐或追杀撬开卷内新子区域时填写）。\n'
    '严禁写空洞汇报腔（如“核心冲突打破平静”“营造压迫感”“展开激烈交锋”），也不要抢写正文对白和散文描写。\n'
    '返回合法 JSON：{"unit_title":"","chapter_range":"","dominant_conflict_type":"","propulsion_mode":"","info_source_and_entry":"","climax_and_setpiece":"","opponent_concrete_scheme":"",'
    '"pressure_setback_and_counter":"","unit_subplots":[...],"info_gap_ledger":{...},"active_cast_and_locations":"","map_unlock_trigger":""}。'
)

_CHAPTER_OUTLINE_GUIDE = (
    '严格依据上方 **3U 已做透的当前单元主支线故事局**、3A 本卷阶段与支线排布、前置世界具体地点与规则、具体人物档案（含正在办的私事与生活习惯）及前文已落定的静态事实，**把做好的单元局逐章切进 4–5 章的静态因果《章纲》**（每章开头的 `entry_state` 必须严丝合缝接住上一章的 `chapter_gain_or_shift`）：\n'
    '【硬要求：3B/3C 只写静态前因后果骨架，绝不抢写 4B 细纲的现场动态细节和第 5 步正文】\n'
    '- **落透单元局里的精彩设计**：把 3U 里定好的对手算计、主角真吃亏、支线意外转折、信息差揭破与高潮名场面自然切分到各章，保持“蓄压 → 小兑现/反转 → 抬压 → 单元收口中爽点与余波”的呼吸感，每章章尾都从刚成立的静态改变里长出具体追读钩子；\n'
    '- **章型与多线弹性**：允许主角独处修炼、查证、试错或筹划单独占章（不必为凑对话硬塞配角）；允许同一条支线跨章中断、隔章接续或与主线同章交会，绝不要求每条支线每章机械打卡；配角可通过消息、物件或场外行动间接影响主线，不必次次亲自到场；\n'
    '- **严禁空洞汇报套话**：禁止写“核心冲突打破平静”“能力落地见效”“展开激烈交锋”“营造压迫感”“深入调查发现线索”“暗暗发誓”这类空标签，必须落到具体是谁、在哪个具体地点、办成了什么关键事、导致了什么结果；\n'
    '- **严守静/动边界**：章纲只交代静态前因后果、关键做法、转折结果与人物关系/资源/位置变化；**把现场空间布置、具体动作回合、你来我往的语言交锋、主角当场心理起落与收获验证实感留给第 4B 步动态细纲展开**。\n'
    '每章交付字段：\n'
    '① 定位与开章静态起点：`chapter_index`、`title`、`tension_level`（重章/中章/轻章/空章，保持张弛呼吸）、`dominant_conflict_type`（从上方板块43八类冲突标注本章主导冲突，相邻两章错开轮换，纯缓冲章可留空，不给章内单个小事件硬设分类）、`propulsion_mode`（从七大推进触发方式 7 选 1，遵循 122.4 严禁连续 3 章同一种推进入口）、`present_cast_ids`（只列本章真正起作用的具体人物）、`locations`（具体地点名）、`story_time_and_span`、`entry_state`（紧接上章结尾：具体人物各自在哪、手里有什么物件/资源/伤势、眼下处于什么状态）；\n'
    '② 主角正事与阻力：`protagonist_active_task`（主角本章主动去办的具体实事）、`protagonist_solo_space`（主角独立行动/修炼/查证/筹划时段，无则留空）、`obstacle_and_info_gap`（眼前卡住主角的具体人或事，以及在场各方各自知道与不知道什么）；\n'
    '③ 按发生顺序的静态事件链：`event_chain`（2–4 个按先后顺序推进的关键事件节点数组，每项含：`{"who_and_where":"具体人物与具体地点","action":"关键做法、遇到的阻力与核心结果（静态概括，不展开对话回合与心理细节）","static_change":"这一件大事办完后，人物位置/物件/资金/实力/伤势/信息/关系/局面实际变成了什么"}`）及同步凝练的 `event_progression`（同内容连贯实事文字）；\n'
    '④ 支线推进与章末静态变化：`subplot_progress`（若本章推进、闭合或途中顺手埋下某条支线/伏笔，明写支线名、具体人物在哪做到哪一步、当章是「当段收口换筹码」还是「途中留痕埋伏笔」及落袋的静态收获/载体；无则留空）、`offscreen_clock_tick`（不在场具体人物/势力本章实际办成的一步，无则留空）、`chapter_gain_or_shift`（章末落定的最终静态改变，直接作为下章 `entry_state`）、`chapter_hook`（由已成立静态改变自然留出的下章具体未了之事）。'
)

SUB3B_VOLUME_PACING_PROMPT = (
    '你在做【第 3 步·子步骤 3B：本卷首单元逐章《章纲》落章】（按上方标明的起止章号覆盖首 5 章单元，如第 1–5 章或第 41–45 章；若本卷不足 5 章则覆盖全卷）。\n'
    '严格承接 3U 已做透的首单元主支线故事局、3A 本卷骨架与前一章出口状态，把单元局切分落成逐章 `detailed_chapters`。\n'
    + _CHAPTER_OUTLINE_GUIDE +
    '\n返回合法 JSON：`detailed_chapters`（数组，含上述字段）、`chapter_outline_summary`、`chapter_roadmap`、'
    '`pacing_table`（每项含 `chapter_range`、`tension_level`、`beat_role`、`promise_slot`、`hook_direction`），'
    '以及未到揭晓章的底层暗线登记表 `secret_unlock_ledger`（`[{"secret":"底层真相","unlock_chapter":15,"forbidden_terms":["禁提前泄底词"]}]`）。'
)

SUB3C_ROLLING_CHAPTERS_PROMPT = (
    '你在做【第 3 步·子步骤 3C：滚动续批单元逐章《章纲》落章】（覆盖指定的 4–5 章区间）。\n'
    '严格承接本批 3U 已做透的当前单元故事局、前文已定稿实况、《世界游标》、当前活跃人物与 3A 本卷阶段安排，把本单元局切分落成指定章号范围的《章纲》（延续未完事件、尊重已退场/已故人物）。\n'
    + _CHAPTER_OUTLINE_GUIDE +
    '\n返回合法 JSON：`detailed_chapters`（只含指定章号）、按需附 `new_secret_locks`、`new_l2_cast`（本单元按世界沙盘新长出且跨多章复用的 T2 功能配角，每项补齐 `name`/`role`/`first_appear_chapter`/`want`/`own_errand`/`speech_and_habits`/`ability_limits`/`knowledge_scope`/`story_connection`，一次性路人不登记）、`closed_sub_arc_ids`（本批已彻底收束的支线ID数组）、`pacing_table_additions`。'
)


_EMPTY_TRAILER_MARKERS = (
    '预告以后', '以后要招徒', '听人讲述', '听完介绍后回屋睡觉', '整章回忆',
    '没有实际冲突', '只是商量', '闲聊家常', '等待发车', '等待通知', '原地等待',
    '大人们替主角', '找路人打听半天',
)

_HOLLOW_CHAPTER_SUMMARY_MARKERS = (
    '展开激烈交锋', '激烈交锋一番', '一番试探后', '略占上风', '唇枪舌剑一番',
    '深入调查发现线索', '发现关键线索', '展开激烈战斗', '大打出手后',
    '暗暗发誓', '风暴才刚刚开始', '好戏才刚刚开始', '命运的齿轮开始转动',
    '核心冲突打破平静', '能力落地见效', '营造压迫感',
)

_GENERIC_PITCH_CLICHE_MARKERS = (
    '一路逆袭成为绝世强者', '凭借智慧与努力逆袭', '凭借自身努力一步步变强',
    '开启一段波澜壮阔的传奇', '命运的齿轮开始转动', '书写属于自己的传奇',
)


def check_book_outline_substance(
    outline: dict[str, Any] | None,
    *,
    substep_mode: bool = True,
) -> list[str]:
    """Step 1A/1W/1B zero-token substance gate: catch generic pitches, missing deadlocks, missing world atlas/reverse event chain, hollow L0/L1 major events, and rogue subplots."""
    from nw.major_event_specs import (
        check_book_major_events_chain,
        check_major_event_blueprint,
        check_subplots_governance,
        check_volume_event_archetype_rotation,
        check_world_macro_atlas_substance,
    )

    issues: list[str] = []
    if not isinstance(outline, dict) or not outline:
        return ['书纲对象为空']
    csp = _nonempty(outline.get('core_selling_point'))
    rp = _nonempty(outline.get('reader_promise'))
    pitch_blob = f'{csp} {rp}'
    for cliché in _GENERIC_PITCH_CLICHE_MARKERS:
        if cliché in pitch_blob:
            issues.append(f'书纲核心卖点含万金油套话「{cliché}」，请改写成“[切身绝境/反差身份]+[独门筹码]+[迫近赌注]+[爽点循环]”。')
            break
    if substep_mode:
        if not _nonempty(outline.get('no_easy_exit')):
            issues.append('书纲缺少核心两难死结（no_easy_exit），未说明主角为何不能直接逃避、求援或平推。')
        if not _nonempty(outline.get('first_30_payoff_ladder')) and not _nonempty(outline.get('escalation_ladder')):
            issues.append('书纲缺少格局跃迁阶梯（escalation_ladder / first_30_payoff_ladder），易导致前期平淡或中后期跳级断层。')
        if not _nonempty(outline.get('world_and_cast_needs')):
            issues.append('书纲缺少第2步建卡交接清单（world_and_cast_needs），易导致第2步漏人或改名。')
        if outline.get('single_volume') is not True:
            vr = outline.get('volume_roadmap')
            stage_titles: list[str] = []
            wma = outline.get('world_macro_atlas')
            if wma:
                issues.extend(check_world_macro_atlas_substance(wma, multi_volume=(isinstance(vr, list) and len(vr) >= 2)))
            if not isinstance(vr, list) or not vr:
                issues.append('长篇书纲缺少结构化分卷路线（volume_roadmap），请写清每卷死局、核心大事件链与不可逆卷末位移。')
            else:
                if fme := outline.get('finale_master_event'):
                    issues.extend(check_major_event_blueprint(fme, scope_label='全书终局压轴大事件(L0)', require_chips=True))
                elif len(vr) >= 2:
                    issues.append('多卷长篇书纲缺少全书终局压轴大事件七槽蓝图（finale_master_event），请提前锚定终局舞台、实名敌我、筹码汇总、突破收获与不可逆新局。')
                if bme := outline.get('book_major_events'):
                    issues.extend(check_book_major_events_chain(bme, atlas=wma, min_count=2 if len(vr) >= 2 else 1))
                elif wma and len(vr) >= 2:
                    issues.append('多卷长篇已建 1W 世界沙盘，书纲缺少基于沙盘从终局倒推的全书大事件链（book_major_events）。')
                flat_vols = []
                for i, v in enumerate(vr, 1):
                    if not isinstance(v, dict):
                        continue
                    vidx = str(v.get('volume_index') or i)
                    if not (
                        _nonempty(v.get('volume_climax'))
                        and (_nonempty(v.get('core_events_chain')) or _nonempty(v.get('core_conflict')) or _nonempty(v.get('protagonist_journey')))
                    ):
                        flat_vols.append(vidx)
                    if vme := v.get('volume_master_event'):
                        issues.extend(check_major_event_blueprint(vme, scope_label=f'第{vidx}卷总大事件(L1)', require_chips=False))
                    else:
                        issues.append(f'第{vidx}卷缺少本卷总大事件（volume_master_event），请用七槽结构定清舞台、敌我、逼迫反转、收获与不可逆新局。')
                    chain = v.get('core_events_chain')
                    if isinstance(chain, list):
                        for ev in chain:
                            if m := re.search(r'【([^】]{2,30})】', _nonempty(ev)):
                                stage_titles.append(m.group(1))
                if flat_vols:
                    issues.append(f"分卷路线第 {'/'.join(flat_vols[:3])} 卷缺少核心大事件链或卷末不可逆结果（volume_climax），严禁后几卷一句话敷衍。")
                issues.extend(check_volume_event_archetype_rotation(vr))
            if isinstance(sa := outline.get('sub_arcs'), list) and sa:
                issues.extend(
                    check_subplots_governance(
                        sa,
                        stage_titles=stage_titles,
                        max_count=6,
                        require_whitelist=True,
                        require_origin_type=True,
                        require_handoff=True,
                    )
                )
    return issues


def _chapter_state_changes(raw: Any) -> list[str]:
    if isinstance(raw, dict):
        return [f'{key}：{text}' for key, value in raw.items() if (text := _nonempty(value))]
    values = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
    return [text for value in values if (text := _nonempty(value))]


def validate_chapter_script_valve(card: dict[str, Any]) -> list[str]:
    """Require event content in each supplied scene; its treatment belongs to the writer."""
    script = card.get('chapter_script') if isinstance(card, dict) else None
    if not isinstance(script, list) or not script:
        return ['chapter_script 需要至少一个有事件内容的分场']
    return [
        f'第{index}场缺少事件内容（action_and_natural_turn）'
        for index, scene in enumerate(script, 1)
        if not isinstance(scene, dict) or not any(
            _nonempty(scene.get(field)) for field in (
                'steps', 'sequence', 'scene_beats', 'beats',
                'action_and_natural_turn', 'action_and_drama_flow', 'drama_flow', 'events',
                'action_flow', 'story_flow', 'plot', 'key_plot_actions', 'key_actions',
                'plot_actions', 'ending_static_state', 'state_delta', 'result_delta', 'irreversible_delta',
            )
        )
    ]


def check_volume_chapters_substance(detailed_chapters: list[dict[str, Any]] | None) -> list[str]:
    """Step 3B/3C deterministic substance gate: reject empty-plot, hollow-summary, or monotone-tension chapter blueprints."""
    issues: list[str] = []
    if not isinstance(detailed_chapters, list):
        return issues
    tension_buckets: list[tuple[Any, str]] = []
    for row in detailed_chapters:
        if not isinstance(row, dict):
            continue
        cidx = row.get('chapter_index', '?')
        ev = _nonempty(row.get('event_progression'))
        shift = _nonempty(row.get('chapter_gain_or_shift'))
        spine = _nonempty(row.get('chapter_causal_spine'))
        task = _nonempty(row.get('protagonist_active_task') or row.get('protagonist_drive'))
        hook = _nonempty(row.get('chapter_hook'))
        if ev and len(ev) < 40 and not spine:
            issues.append(f'第{cidx}章详纲过薄（event_progression 不足 40 字且缺 chapter_causal_spine），请补足当场实事经过。')
        if ev and not shift and not spine:
            issues.append(f'第{cidx}章缺少不可逆状态变化（chapter_gain_or_shift / chapter_causal_spine），疑似空剧情章。')
        if ev and not task:
            issues.append(f'第{cidx}章未写明主角正在办理的实事（protagonist_active_task / protagonist_drive），易把主角晾在一边。')
        if any(m in (ev + ' ' + shift) for m in _EMPTY_TRAILER_MARKERS):
            issues.append(f'第{cidx}章疑似空预告/回忆水章，请改为当场真实发生并改写局势的实事节点。')
        for hm in _HOLLOW_CHAPTER_SUMMARY_MARKERS:
            if hm in (ev + ' ' + hook):
                issues.append(f'第{cidx}章出现空心抽象总结词「{hm}」，请改写成具体物件、招式、筹码或谈话实质结果。')
                break
        tl_raw = _nonempty(row.get('tension_level') or row.get('chapter_rhythm_type') or row.get('pacing_role'))
        if tl_raw:
            if any(k in tl_raw for k in ('重章', '高潮', '极高', '高', '紧', '爆发', 'climax')):
                tension_buckets.append((cidx, 'high'))
            elif any(k in tl_raw for k in ('轻章', '空章', '低', '缓冲', '松', '日常', 'buffer', 'daily')):
                tension_buckets.append((cidx, 'low'))
            else:
                tension_buckets.append((cidx, 'mid'))
    # Guard against 4+ consecutive monotone high/low tension chapters with zero breathing!
    if len(tension_buckets) >= 4:
        run_kind = ''
        run_chs: list[Any] = []
        for cidx, kind in tension_buckets:
            if kind in ('high', 'low') and kind == run_kind:
                run_chs.append(cidx)
            else:
                run_kind = kind
                run_chs = [cidx]
            if len(run_chs) == 4:
                lbl = '高压紧戏' if kind == 'high' else '低张力缓冲'
                issues.append(f'第{run_chs[0]}–{run_chs[-1]}章连续 4 章同为{lbl}，缺乏张弛呼吸，请在第 3–4 章间插入节奏换挡。')
                break
    from nw.major_event_specs import check_chapter_conflict_rotation, check_chapter_propulsion_rotation
    issues.extend(check_chapter_conflict_rotation(detailed_chapters))
    issues.extend(check_chapter_propulsion_rotation(detailed_chapters))
    return issues


_UNIQUE_OFFICE_TITLE_RE = re.compile(
    r'([\u4e00-\u9fff]{2,8}(?:统领|总管|副总管|宗主|掌门|校长|院长|家主|城主|关主|县令|知府|堂主|执事长|司马|督军|首领|魁首))'
)
_TOOLBOX_AUDIT_BLOCK_RE = re.compile(r'(?:验收指标|项目评审|复盘闭环|原账核对|台账验收|财务核销)')


def check_story_cards_consistency(
    book_outline: dict[str, Any] | None,
    world_cards: list[dict[str, Any]] | None,
    character_cards: list[dict[str, Any]] | None,
) -> list[str]:
    """Deterministic full-cast & faction consistency check for Step 2 (`story_cards`).

    Catches:
      1. Protagonist name drift when `book_outline` explicitly declared a protagonist name.
      2. Faction-leader / unique office title surname contradiction between `world_cards` and `character_cards`
         (e.g., world card says '天戮营统领裴屠' while character card says '公孙狂' is '天戮营统领').
    """
    issues: list[str] = []
    chars = [c for c in (character_cards or ()) if isinstance(c, dict)]
    worlds = [w for w in (world_cards or ()) if isinstance(w, dict)]
    char_names = {str(c.get('name') or '').strip() for c in chars if str(c.get('name') or '').strip()}

    # 1. Explicit protagonist name lock & all existing book_outline character names
    locked_outline_names: set[str] = set()
    outline_blob = ''
    if isinstance(book_outline, dict):
        outline_blob = json.dumps(book_outline, ensure_ascii=False)
        for list_key in ('core_cast', 'characters', 'key_cast', 'antagonists', 'supporting_cast'):
            for row in (book_outline.get(list_key) or ()):
                if isinstance(row, dict):
                    nm_r = str(row.get('name') or row.get('character_name') or '').strip()
                    if nm_r:
                        locked_outline_names.add(nm_r)
                elif isinstance(row, str) and row.strip():
                    locked_outline_names.add(row.strip())
        if isinstance(wma := book_outline.get('world_macro_atlas'), dict):
            for row in (wma.get('core_cast_roster') or ()):
                if isinstance(row, dict):
                    nm_r = str(row.get('name') or '').strip()
                    if nm_r:
                        locked_outline_names.add(nm_r)
                        if not str(book_outline.get('protagonist_name') or '').strip() and '主角' in str(row.get('camp_role') or ''):
                            book_outline = {**book_outline, 'protagonist_name': nm_r}
    if isinstance(book_outline, dict) and char_names:
        expected_protag = ''
        if isinstance(book_outline.get('protagonist'), dict):
            expected_protag = str(book_outline['protagonist'].get('name') or '').strip()
        if not expected_protag:
            expected_protag = str(book_outline.get('protagonist_name') or '').strip()
        if expected_protag:
            locked_outline_names.add(expected_protag)
        if expected_protag and len(expected_protag) >= 2 and expected_protag not in char_names:
            issues.append(
                f'主角命名串台：书纲已锁定主角为「{expected_protag}」，但人物卡中未见该姓名（当前名单：{sorted(char_names)[:6]}）。'
            )

    # 1b. Level-1 everyday fluent character guard on newly coined character names (V8)
    # Never reject names already locked in `book_outline` (which would force 2B to break 1B name lock).
    try:
        from nw.genre_kb_bridge import detect_rare_obscure_chars
        for c in chars:
            cname = str(c.get('name') or '').strip()
            if not cname or cname in locked_outline_names or (len(cname) >= 2 and outline_blob and cname in outline_blob):
                continue
            rare_rep = detect_rare_obscure_chars(cname)
            if rare_rep.get('rare_chars'):
                issues.append(
                    f"角色命名含生僻/二级冷门字：人物「{cname}」含「{'、'.join(rare_rep['rare_chars'])}」，请改用清亮顺口的一级常用汉字。"
                )
    except Exception:
        pass

    # 2. Unique office/leadership title contradiction between character_cards and world_cards
    if chars and worlds:
        world_blob = '\n'.join(
            ' '.join(str(w.get(k) or '') for k in ('title', 'rule', 'factions_and_hierarchy', 'locations', 'text'))
            for w in worlds
        )
        # Map each unique office title held by exactly one character card
        title_owners: dict[str, set[str]] = {}
        for c in chars:
            cname = str(c.get('name') or '').strip()
            if not cname:
                continue
            role_txt = ' '.join(str(c.get(k) or '') for k in ('role', 'identity_and_appearance', 'public_persona'))
            for m in _UNIQUE_OFFICE_TITLE_RE.finditer(role_txt):
                office = m.group(1)
                title_owners.setdefault(office, set()).add(cname)

        for office, owners in title_owners.items():
            if len(owners) != 1:
                continue
            owner = next(iter(owners))
            # Check if world_blob writes `<office><2-3 Han name>` with a DIFFERENT person's name
            pat = re.compile(re.escape(office) + r'[·•\s]?([\u4e00-\u9fff]{2,3})(?=[为的与和及、，。；：）\)])')
            for m in pat.finditer(world_blob):
                cand = m.group(1)
                if cand == owner or cand in char_names:
                    continue
                if cand in ('为首', '所部', '直辖', '亲卫', '名下', '府中', '手下', '麾下', '坐镇', '统御', '大人', '之位', '职务'):
                    continue
                issues.append(
                    f'角色势力串名：世界卡写「{office}{cand}」，但人物卡该职务对应「{owner}」，请统一人物姓名。'
                )
    return issues


def build_adaptive_craft_toolbox(
    lib_db_path: Path | None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    *,
    limit: int = 6,
    dimensions: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    paradigm_id: str | None = None,
    target_step: str = 'volume_outline',
) -> list[dict[str, str]]:
    """Dynamically assemble a per-paradigm & per-genre real craft technique toolbox (read-only on library.db).

    Supports both Step 1 (`book_outline` macro-event/map-switch/payoff cards) and Step 3 (`volume_outline`).
    Fixes `craft_dimension` column lookup so dimension scoring is actually active!
    """
    tstep = str(target_step or 'volume_outline').strip().lower()
    is_book_step = (tstep == 'book_outline')
    pid = str(paradigm_id or '').strip().upper()
    if pid in ('P1', 'P6'):
        universal_lead = {
            'code': 'T1',
            'title': '拿手上的活跨过时距 + 借本地小人物定场',
            'use_when': '适合日常过渡、离家入派、跨日/跨月历练与初入新城镇',
            'pattern': (
                '前段尾交代下一时段要做的具体小活或牵挂之人→直接跳过重复过程→下段第一拍亮出新成果并让来客/新消息改写轨道；'
                '进入新地界时短暂借门丁、掌柜或路人之眼三五句立住风貌，直接省掉漫长赶路。'
            ),
        }
    else:
        universal_lead = {
            'code': 'T1',
            'title': '广视角多机位反应与标尺烘托',
            'use_when': '适合高能爆发、公开亮相、觉醒、大比或名场面',
            'pattern': (
                '围绕正在发生的核心高能事件，利落切出上位大人物察觉/动容/下场、与本事件有利害或身份关联的在场者（对手阵营、上位者随从、当事人）用具体事例对比立标尺、'
                '对手震骇嫉妒或暗中落子、再切回主角主场完成承压与核心兑现，有始有终，自然透出世界观与实力含金量。'
            ),
        }
    universal_tail = {
        'code': f'T{max(2, int(limit))}',
        'title': '概要快切与五档叙事速度裁剪',
        'use_when': '全书通用详略把控手段（对齐 113.2）',
        'pattern': (
            '凡属常规赶路、同类重复劳作、排队等待与无增量过场，一律用 1–2 句概要或省略果断滑过，'
            '把笔墨留给真正发生人物碰撞、情绪落差、发现新物或局面转折的实时场景。'
        ),
    }

    want_genres = {str(g).strip() for g in (genre_ids or ()) if str(g).strip()}
    want_dims = {str(d).strip() for d in (dimensions or ()) if str(d).strip()}
    if is_book_step and not want_dims:
        want_dims = {'faction_foreshadow', 'map_switch_macro', 'payoff_chain', 'plot_turn_design', 'opening_hook', 'progression_economy', 'expectation_emotion'}
    want_combo = str(combo_id or '').strip()
    dynamic_cards: list[dict[str, str]] = []
    if lib_db_path is not None and Path(lib_db_path).is_file():
        import sqlite3
        conn = None
        try:
            conn = sqlite3.connect(f'file:{Path(lib_db_path)}?mode=ro', uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
            cols = {r[1] for r in conn.execute("PRAGMA table_info(craft_technique_cards)").fetchall()}
            dim_col = 'craft_dimension AS dimension' if 'craft_dimension' in cols else ('dimension' if 'dimension' in cols else "'' AS dimension")
            combo_col = 'combo_id' if 'combo_id' in cols else "'' AS combo_id"
            rows = conn.execute(
                f"SELECT id, title, {dim_col}, {combo_col}, genre_tags_json, target_steps_json, pattern_text "
                "FROM craft_technique_cards WHERE status='approved'"
            ).fetchall()
            allowed_steps = {'book_outline', 'volume_outline'} if is_book_step else {'volume_outline', 'chapter_card', 'draft_chapter'}
            scored: list[tuple[int, dict[str, str]]] = []
            for r in rows:
                title = str(r['title'] or '').strip()
                pat = str(r['pattern_text'] or '').strip()
                if (
                    not title
                    or len(pat) < 25
                    or title.startswith('三检实文范例')
                    or '三检实文范例' in title
                    or _TOOLBOX_AUDIT_BLOCK_RE.search(f'{title} {pat}')
                ):
                    continue
                try:
                    gtags = set(json.loads(r['genre_tags_json'] or '[]'))
                except Exception:
                    gtags = set()
                try:
                    steps = set(json.loads(r['target_steps_json'] or '[]'))
                except Exception:
                    steps = set()
                if steps and not (steps & allowed_steps):
                    continue
                if '高危 AI 套话' in title or '慢段定位' in title or '视角锚定镜头法' in title:
                    continue
                dim = str(r['dimension'] or '').strip()
                r_combo = str(r['combo_id'] or '').strip()
                sc = 0
                if is_book_step and 'book_outline' in steps:
                    sc += 24
                if want_combo and r_combo and r_combo == want_combo:
                    sc += 40
                if want_genres and gtags:
                    if not (want_genres & gtags):
                        continue
                    sc += 30
                elif not gtags:
                    sc += 15
                else:
                    sc += 5
                if want_dims and dim in want_dims:
                    sc += 28
                if is_book_step and dim in ('faction_foreshadow', 'map_switch_macro', 'payoff_chain', 'plot_turn_design'):
                    sc += 18
                if any(k in title for k in ('跨过时距', '转机', '转折', '切', '凭证', '落差', '轻喜', '悬念', '伏笔', '反杀', '拆招', '烟火', '拉扯', '门槛', '换地图', '意外因果', '竞争条件', '入局资格', '代价法则', '格局跃迁')):
                    sc += 12
                scored.append((sc, {'title': title, 'dimension': dim, 'use_when': f'[{dim or "叙事技法"}] 按本步剧情需要选用', 'pattern': pat[:240]}))
            scored.sort(key=lambda kv: (-kv[0], kv[1]['title']))
            max_dyn = max(1, int(limit)) if is_book_step else max(0, int(limit) - 2)
            seen_titles: set[str] = set()
            seen_dims: dict[str, int] = {}
            for _sc, item in scored:
                tk = re.sub(r'\s+', '', item['title'])
                if tk in seen_titles:
                    continue
                dkey = item.get('dimension') or ''
                if dkey and seen_dims.get(dkey, 0) >= 2 and len(scored) > max_dyn * 2:
                    continue
                seen_titles.add(tk)
                if dkey:
                    seen_dims[dkey] = seen_dims.get(dkey, 0) + 1
                code_idx = len(dynamic_cards) + (1 if is_book_step else 2)
                dynamic_cards.append({
                    'code': f'T{code_idx}',
                    'title': item['title'],
                    'use_when': item['use_when'],
                    'pattern': item['pattern'],
                })
                if len(dynamic_cards) >= max_dyn:
                    break
        except Exception:
            dynamic_cards = []
        finally:
            if conn is not None:
                conn.close()

    if is_book_step:
        return dynamic_cards[: max(1, int(limit))]
    return [universal_lead, *dynamic_cards, universal_tail][: max(2, int(limit))]


def _has_stage_events(stages: Any) -> bool:
    return isinstance(stages, list) and any(
        isinstance(stage, dict) and (_nonempty(stage.get('protagonist_journey')) or _nonempty(stage.get('key_encounters_and_turns')))
        for stage in stages
    )


def volume_stage_display_text(stages: Any) -> str:
    """A readable card body for clients that display text, derived from the stored stages."""
    if not isinstance(stages, list):
        return ''
    paragraphs = []
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        events = [_nonempty(stage.get(key)) for key in ('protagonist_journey', 'key_encounters_and_turns')]
        if story := '\n'.join(dict.fromkeys(value for value in events if value)):
            heading = _nonempty(stage.get('title') or stage.get('chapter_range'))
            paragraphs.append((heading + '\n' if heading else '') + story)
    return '\n\n'.join(paragraphs)


def normalize_volume_outline(data: dict[str, Any]) -> dict[str, Any]:
    """Losslessly normalize Step 3A/3B volume outline dicts into canonical volume card fields."""
    if not isinstance(data, dict):
        return {}
    out = dict(data)
    _promote_first(out, 'title', ('volume_title', 'name', 'arc_title'))
    _promote_first(out, 'goal', ('core_pitch', 'volume_goal', 'core_goal', 'main_goal', 'objective'))
    _promote_first(out, 'turn', ('core_turn', 'climax', 'turning_point', 'volume_climax'))
    _promote_first(out, 'opening_situation', ('opening', 'start_state', 'starting_situation'))
    _promote_first(out, 'text', ('summary', 'volume_summary', 'story_overview', 'overview', 'synopsis'))

    # Flatten dict opening_situation cleanly
    if isinstance(out.get('opening_situation'), dict):
        out['opening_situation'] = _flatten_rich_value(out['opening_situation'], 680)

    # Convert dict/list `plot_progression` -> structured `volume_arcs` when `volume_arcs` is absent!
    if not (isinstance(out.get('volume_arcs'), list) and out['volume_arcs']):
        prog = out.get('plot_progression') or out.get('stages') or out.get('arcs') or out.get('story_arcs')
        converted_arcs: list[dict[str, Any]] = []
        if isinstance(prog, dict):
            for idx, (sk, sv) in enumerate(prog.items(), 1):
                if isinstance(sv, dict):
                    ch_rng = _nonempty(sv.get('chapter_range') or sv.get('chapters'))
                    title_raw = _nonempty(sv.get('title') or sv.get('stage_title') or sv.get('name'))
                    if not title_raw:
                        # Clean stage key like `stage_1_foundation_and_reprisal` -> `第1阶段`
                        title_raw = f'第{idx}阶段'
                    core_ev = _flatten_rich_value(
                        sv.get('core_events') or sv.get('events') or sv.get('summary') or sv.get('description') or sv,
                        320,
                    )
                    converted_arcs.append({
                        'id': _nonempty(sv.get('id'), f'arc_{idx}'),
                        'title': title_raw[:80],
                        'chapter_range': ch_rng,
                        'growth_incentive': _flatten_rich_value(sv.get('growth_incentive') or sv.get('incentive') or core_ev, 280),
                        'key_opponent': _flatten_rich_value(sv.get('key_opponent') or sv.get('opponent') or sv.get('antagonist'), 140),
                        'opponent_depth_and_moves': _flatten_rich_value(sv.get('opponent_depth_and_moves') or sv.get('antagonist_moves'), 260),
                        'protagonist_advantage_and_counter': _flatten_rich_value(sv.get('protagonist_advantage_and_counter') or sv.get('protagonist_moves'), 260),
                        'payoff_tier_and_flavor': _flatten_rich_value(sv.get('payoff_tier_and_flavor') or sv.get('payoff') or sv.get('climax'), 240),
                        'leverage_evolution': _flatten_rich_value(sv.get('leverage_evolution') or sv.get('cheat_evolution'), 220),
                        'harvest_and_shift': _flatten_rich_value(sv.get('harvest_and_shift') or sv.get('outcome') or sv.get('harvest'), 260),
                        'status': 'active' if idx == 1 else 'planned',
                    })
                    if not _nonempty(out.get('turn')) and any(tok in str(sk).lower() for tok in ('midterm', 'turn', 'climax', 'stage_3', 'stage_4')):
                        out['turn'] = core_ev[:360]
                elif _nonempty(sv):
                    converted_arcs.append({
                        'id': f'arc_{idx}',
                        'title': f'第{idx}阶段',
                        'chapter_range': '',
                        'growth_incentive': _nonempty(sv)[:280],
                        'status': 'active' if idx == 1 else 'planned',
                    })
        elif isinstance(prog, list):
            for idx, sv in enumerate(prog[:6], 1):
                if isinstance(sv, dict):
                    converted_arcs.append({
                        'id': _nonempty(sv.get('id'), f'arc_{idx}'),
                        'title': _nonempty(sv.get('title') or sv.get('stage_title') or sv.get('name'), f'第{idx}阶段')[:80],
                        'chapter_range': _nonempty(sv.get('chapter_range') or sv.get('chapters')),
                        'growth_incentive': _flatten_rich_value(sv.get('growth_incentive') or sv.get('core_events') or sv.get('summary'), 280),
                        'key_opponent': _flatten_rich_value(sv.get('key_opponent') or sv.get('opponent'), 140),
                        'protagonist_advantage_and_counter': _flatten_rich_value(sv.get('protagonist_advantage_and_counter') or sv.get('protagonist_moves'), 260),
                        'payoff_tier_and_flavor': _flatten_rich_value(sv.get('payoff_tier_and_flavor') or sv.get('payoff'), 240),
                        'harvest_and_shift': _flatten_rich_value(sv.get('harvest_and_shift') or sv.get('outcome'), 260),
                        'status': 'active' if idx == 1 else 'planned',
                    })
        if converted_arcs:
            out['volume_arcs'] = converted_arcs

    # Extract ending_shift / protagonist_arc_stage / volume_promises from `ending_status_and_transition`
    est = out.get('ending_status_and_transition')
    if isinstance(est, dict):
        if not _nonempty(out.get('ending_shift')):
            es_parts = [
                _flatten_rich_value(est.get(k), 280)
                for k in ('world_state_displacement', 'protagonist_ending_status')
                if est.get(k)
            ]
            if es_parts:
                out['ending_shift'] = '；'.join(es_parts)[:520]
        if not _nonempty(out.get('protagonist_arc_stage')) and est.get('protagonist_ending_status'):
            out['protagonist_arc_stage'] = _flatten_rich_value(est.get('protagonist_ending_status'), 360)
        if not _nonempty(out.get('volume_promises')) and est.get('hook_for_volume_2'):
            out['volume_promises'] = _flatten_rich_value(est.get('hook_for_volume_2'), 420)

    # Extract key_choices / volume_promises supplement from `cost_and_resource_ledger`
    crl = out.get('cost_and_resource_ledger')
    if isinstance(crl, dict):
        if not _nonempty(out.get('key_choices')):
            out['key_choices'] = _flatten_rich_value(crl.get('life_and_physical_costs') or crl, 520)
        if loot_txt := _flatten_rich_value(crl.get('loot_and_estate_carryover'), 380):
            if not _nonempty(out.get('protagonist_arc_stage')):
                out['protagonist_arc_stage'] = f'资产与底牌延续：{loot_txt}'
            elif '资产' not in str(out.get('protagonist_arc_stage') or ''):
                out['protagonist_arc_stage'] = (str(out['protagonist_arc_stage']) + f'；关键战果延续：{loot_txt}')[:620]

    # Ensure `turn` is non-empty if we have >=2 volume_arcs
    staged_story = _has_stage_events(out.get('volume_stages'))
    if not staged_story and not _nonempty(out.get('turn')) and isinstance(out.get('volume_arcs'), list) and len(out['volume_arcs']) >= 2:
        mid_arc = out['volume_arcs'][len(out['volume_arcs']) // 2]
        if isinstance(mid_arc, dict):
            out['turn'] = _flatten_rich_value(
                mid_arc.get('growth_incentive') or mid_arc.get('payoff_tier_and_flavor') or mid_arc.get('title'), 320
            )

    # Synthesize rich `text` prose summary if absent or trivially duplicating opening_situation
    cur_text = _nonempty(out.get('text'))
    open_s = _nonempty(out.get('opening_situation'))
    if not staged_story and (not cur_text or (open_s and cur_text == open_s)):
        t_parts: list[str] = []
        if g := _nonempty(out.get('goal')):
            t_parts.append(f'【本卷主旨】{g}')
        if open_s:
            t_parts.append(f'【开局处境】{open_s}')
        if isinstance(va := out.get('volume_arcs'), list) and va:
            arc_lines = []
            for a in va[:6]:
                if isinstance(a, dict):
                    rng = f"（{a['chapter_range']}）" if _nonempty(a.get('chapter_range')) else ''
                    body_a = _nonempty(a.get('growth_incentive') or a.get('payoff_tier_and_flavor') or a.get('harvest_and_shift'))
                    arc_lines.append(f"{_nonempty(a.get('title'))}{rng}：{body_a[:180]}")
            if arc_lines:
                t_parts.append('【卷内递进大局】' + ' → '.join(arc_lines))
        if kc := _nonempty(out.get('key_choices')):
            t_parts.append(f'【关键代价与抉择】{kc[:260]}')
        if es := _nonempty(out.get('ending_shift')):
            t_parts.append(f'【卷末格局跃迁】{es[:260]}')
        if vp := _nonempty(out.get('volume_promises')):
            t_parts.append(f'【下卷伏笔与钩子】{vp[:240]}')
        if t_parts:
            out['text'] = '\n'.join(t_parts)[:2200]

    # Format dict items inside `chapter_roadmap` into clean human-readable strings (never raw Python dict repr!)
    if isinstance(rm := out.get('chapter_roadmap'), list) and rm:
        clean_rm: list[str] = []
        for idx, item in enumerate(rm, 1):
            if isinstance(item, str) and item.strip():
                clean_rm.append(item.strip())
            elif isinstance(item, dict):
                ch_n = item.get('chapter_number') or item.get('chapter_range') or item.get('chapter') or idx
                ch_tag = f'第{ch_n}章' if str(ch_n).isdigit() else str(ch_n)
                ttl = _nonempty(item.get('chapter_title') or item.get('title'))
                act = _nonempty(item.get('main_action') or item.get('beat_role') or item.get('summary') or item.get('event'))
                hk = _nonempty(item.get('hook_and_payoff') or item.get('hook_direction') or item.get('hook'))
                tech = _nonempty(item.get('technique_applied') or item.get('chosen_craft'))
                pt = _nonempty(item.get('pacing_type') or item.get('chapter_rhythm_type'))
                head = f'{ch_tag}《{ttl}》' if ttl else ch_tag
                if pt:
                    head += f'[{pt}]'
                bits = [head + (f'：{act}' if act else '')]
                if hk:
                    bits.append(f'爽点与钩子：{hk}')
                if tech:
                    bits.append(f'手法：{tech}')
                clean_rm.append('｜'.join(bits))
        if clean_rm:
            out['chapter_roadmap'] = clean_rm

    # Preserve volume_stages -> volume_arcs cross-compatibility & rich detailed_chapters / secret_unlock_ledger
    if isinstance(vs := out.get('volume_stages'), list) and vs and not (isinstance(out.get('volume_arcs'), list) and out['volume_arcs']):
        derived_arcs = []
        for idx, st in enumerate(vs, 1):
            if isinstance(st, dict):
                derived_arcs.append({
                    'id': _nonempty(st.get('id'), f'arc_{idx}'),
                    'title': _nonempty(st.get('title'), f'第{idx}阶段')[:100],
                    'chapter_range': _nonempty(st.get('chapter_range')),
                    'stage_engine': _nonempty(st.get('stage_engine')),
                    'growth_incentive': _flatten_rich_value(st.get('protagonist_journey') or st.get('locations_route'), 480),
                    'key_opponent': _flatten_rich_value(st.get('key_opponent'), 180),
                    'opponent_depth_and_moves': _flatten_rich_value(st.get('key_encounters_and_turns'), 480),
                    'payoff_tier_and_flavor': _flatten_rich_value(st.get('payoff_tier_and_flavor'), 320),
                    'harvest_and_shift': _flatten_rich_value(st.get('cost_and_shift'), 420),
                    'status': 'active' if idx == 1 else 'planned',
                })
        if derived_arcs:
            out['volume_arcs'] = derived_arcs

    if isinstance(dc := out.get('detailed_chapters'), list) and dc:
        clean_dc: list[dict[str, Any]] = []
        for idx, row in enumerate(dc, 1):
            if not isinstance(row, dict):
                continue
            try:
                cidx = int(row.get('chapter_index') or idx)
            except (TypeError, ValueError):
                cidx = idx
            raw_locs = row.get('locations') if row.get('locations') not in (None, '', []) else row.get('location')
            if isinstance(raw_locs, str):
                norm_locs = [s.strip() for s in re.split(r'[、,，；;|｜/]+', raw_locs) if s.strip()]
            elif isinstance(raw_locs, (list, tuple)):
                norm_locs = [str(x).strip() for x in raw_locs if str(x or '').strip()]
            else:
                norm_locs = []
            raw_cast = row.get('present_cast_ids') or row.get('characters') or ()
            if isinstance(raw_cast, str):
                norm_cast = [s.strip() for s in re.split(r'[、,，；;|｜]+', raw_cast) if s.strip()]
            elif isinstance(raw_cast, (list, tuple)):
                norm_cast = [str(x).strip() for x in raw_cast if str(x or '').strip()]
            else:
                norm_cast = []
            raw_ev_chain = row.get('event_chain')
            clean_ev_chain: list[dict[str, str]] = []
            if isinstance(raw_ev_chain, list):
                for ev in raw_ev_chain[:8]:
                    if isinstance(ev, dict):
                        ev_clean = {
                            ek: _flatten_rich_value(ev.get(ek), 360)
                            for ek in (
                                'who_and_where', 'action', 'action_and_response', 'static_change',
                                'event', 'title', 'trigger', 'action_and_obstacle', 'turn', 'outcome',
                            )
                            if _flatten_rich_value(ev.get(ek), 360)
                        }
                        if ev_clean:
                            clean_ev_chain.append(ev_clean)
            ev_prog_txt = chapter_event_text(row.get('event_progression') or row.get('core_event') or row.get('summary'))
            if not ev_prog_txt and clean_ev_chain:
                chain_parts: list[str] = []
                for i, e in enumerate(clean_ev_chain, 1):
                    if e.get('who_and_where') or e.get('static_change') or e.get('action') or e.get('action_and_response'):
                        head_e = e.get('who_and_where') or e.get('event') or e.get('title') or f'实事{i}'
                        body_e = ' → '.join(
                            x for x in (
                                e.get('action') or e.get('action_and_response') or e.get('action_and_obstacle'),
                                (f"静态改变：{e['static_change']}" if e.get('static_change') else ''),
                            )
                            if x
                        )
                        chain_parts.append(f'【{head_e}】{body_e}' if body_e else f'【{head_e}】')
                    else:
                        chain_parts.append(
                            f"【{e.get('event') or e.get('title') or f'事件{i}'}】"
                            + ' → '.join(x for x in (e.get('trigger'), e.get('action_and_obstacle'), e.get('turn'), e.get('outcome')) if x)
                        )
                ev_prog_txt = '；'.join(chain_parts)
            dc_item: dict[str, Any] = {
                'chapter_index': cidx,
                'title': _nonempty(row.get('title') or row.get('chapter_title'), f'第{cidx}章'),
                'story_time_and_span': _nonempty(row.get('story_time_and_span') or row.get('time_and_span')),
                'locations': norm_locs,
                'present_cast_ids': norm_cast,
                'pacing_role': _nonempty(row.get('pacing_role') or row.get('beat_role')),
                'chosen_craft': _nonempty(row.get('chosen_craft')),
                'protagonist_drive': _flatten_rich_value(row.get('protagonist_drive'), 420),
                'event_progression': ev_prog_txt,
                'character_dynamics': _flatten_rich_value(row.get('character_dynamics'), 600),
                'chapter_gain_or_shift': _flatten_rich_value(row.get('chapter_gain_or_shift') or row.get('gain'), 480),
                'chapter_hook': _flatten_rich_value(row.get('chapter_hook') or row.get('hook'), 360),
            }
            if clean_ev_chain:
                dc_item['event_chain'] = clean_ev_chain
            for extra_k in (
                'entry_state', 'entry_context', 'subplot_progress', 'dominant_conflict_type', 'propulsion_mode',
                'tension_level', 'beat_role', 'chapter_rhythm_type', 'obstacle_and_info_gap',
                'chapter_causal_spine', 'protagonist_active_task', 'protagonist_solo_space', 'event_conditions', 'stage_engine', 'zoom_mode',
                'state_delta_summary', 'offscreen_clock_tick',
                'narrative_speed_mix', 'turn_and_bridge_craft', 'exposition_and_hook_type',
            ):
                if val := _flatten_rich_value(row.get(extra_k), 480):
                    if extra_k == 'propulsion_mode':
                        from nw.major_event_specs import normalize_propulsion_mode
                        val = normalize_propulsion_mode(val) or val
                    dc_item[extra_k] = val
            if dc_item.get('entry_state') and not dc_item.get('entry_context'):
                dc_item['entry_context'] = dc_item['entry_state']
            clean_dc.append(dc_item)
        if clean_dc:
            # Auto-backfill tension_level / beat_role / stage_engine / chosen_craft from pacing_table into
            # matching detailed_chapters so Step 4A/4B dynamic routing NEVER loses chapter rhythm!
            pt_rows = out.get('pacing_table') if isinstance(out.get('pacing_table'), list) else []
            pt_by_ch: dict[int, dict[str, Any]] = {}
            for p_row in pt_rows:
                if not isinstance(p_row, dict):
                    continue
                raw_cn = p_row.get('chapter_index') or p_row.get('chapter') or p_row.get('chapter_number')
                try:
                    cn_i = int(str(raw_cn).replace('第', '').replace('章', '').strip())
                    pt_by_ch[cn_i] = p_row
                except (TypeError, ValueError):
                    continue
            for dc_item in clean_dc:
                pm = pt_by_ch.get(int(dc_item['chapter_index']))
                if not pm:
                    continue
                for pk in ('tension_level', 'beat_role', 'chapter_rhythm_type', 'stage_engine', 'chosen_craft'):
                    if not dc_item.get(pk) and _nonempty(pm.get(pk)):
                        dc_item[pk] = _nonempty(pm.get(pk))
            out['detailed_chapters'] = clean_dc
            if not (isinstance(out.get('chapter_roadmap'), list) and out['chapter_roadmap']):
                out['chapter_roadmap'] = [
                    f"第{r['chapter_index']}章《{r['title']}》[{r['pacing_role'] or '推进'}]：{r['event_progression'][:240]}"
                    for r in clean_dc
                ]

    # Preserve pacing_framework into chapter_outline_summary if missing
    if not _nonempty(out.get('chapter_outline_summary')) and isinstance(pf := out.get('pacing_framework'), dict):
        if pf_txt := _flatten_rich_value(pf, 520):
            out['chapter_outline_summary'] = pf_txt

    return out


def validate_sub3a_volume_story(
    data: dict[str, Any],
    *,
    known_entities: set[str] | None = None,
) -> None:
    if not isinstance(data, dict):
        raise ValueError('3A 卷故事输出必须是 JSON 对象')
    norm = normalize_volume_outline(data)
    data.update(norm)

    from nw.major_event_specs import (
        check_stage_archetype_rotation,
        check_stage_propulsion_rotation,
        check_subplots_governance,
        collect_known_story_entities,
    )

    stage_arch_errs = check_stage_archetype_rotation(data.get('volume_stages'))
    stage_arch_errs.extend(check_stage_propulsion_rotation(data.get('volume_stages')))
    if stage_arch_errs:
        raise ValueError('；'.join(stage_arch_errs[:4]))

    if isinstance(sa := data.get('sub_arcs'), list) and sa:
        stage_titles = [
            _nonempty(st.get('title'))
            for st in (data.get('volume_stages') or ())
            if isinstance(st, dict) and _nonempty(st.get('title'))
        ]
        ents = set(known_entities or ())
        if data.get('volume_l2_cast'):
            ents |= collect_known_story_entities(volume_l2_cast=data.get('volume_l2_cast'))
        strict_runtime = known_entities is not None
        sub_errs = check_subplots_governance(
            sa,
            stage_titles=stage_titles,
            known_entities=ents or None,
            max_count=6,
            require_whitelist=strict_runtime,
            require_origin_type=strict_runtime,
            require_handoff=True,
        )
        if sub_errs:
            raise ValueError('；'.join(sub_errs[:5]))

    if _has_stage_events(data.get('volume_stages')):
        return
    if not any(_nonempty(data.get(k)) for k in ('text', 'goal', 'turn', 'opening_situation')):
        nested_parts = [
            _format_value(v, 360) for v in data.values()
            if isinstance(v, (dict, list)) and _format_value(v, 360)
        ]
        if nested_parts:
            data['text'] = '；'.join(nested_parts[:4])
    if not any(_nonempty(data.get(k)) for k in ('text', 'goal', 'turn', 'opening_situation')):
        raise ValueError('3A 卷故事至少需给出 text / goal / turn / opening_situation')


def validate_sub3b_volume_pacing(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('3B 分章与节奏表输出必须是 JSON 对象')
    _pick_list_field(data, 'pacing_table', ('pacing', 'rhythm_table', 'chapter_pacing', 'pacing_plan', 'chapters'))
    _pick_list_field(data, 'chapter_roadmap', ('chapters', 'roadmap', 'chapter_list', 'chapter_plan'))
    _promote_first(data, 'chapter_outline_summary', ('summary', 'volume_pacing_summary', 'outline_summary', 'overview'))
    details = data.get('detailed_chapters')
    if isinstance(details, list) and details:
        for row in details:
            if not isinstance(row, dict):
                raise ValueError('3B 每份逐章详纲必须是对象')
            if not any(_nonempty(row.get(key)) for key in ('event_progression', 'core_event', 'summary')):
                ev_chain = row.get('event_chain')
                if isinstance(ev_chain, list) and ev_chain:
                    row['event_progression'] = chapter_event_text(ev_chain)
                else:
                    raise ValueError('3B 每份章纲需要相应的剧情事件链（event_chain / event_progression）')
        return
    if not (isinstance(data.get('chapter_roadmap'), list) and data['chapter_roadmap']):
        pt = data.get('pacing_table')
        if isinstance(pt, list) and pt:
            derived = []
            for idx, row in enumerate(pt, 1):
                if isinstance(row, dict):
                    cr = _nonempty(row.get('chapter_range') or row.get('chapter') or row.get('chapter_number'), f'第{idx}章')
                    br = _nonempty(row.get('beat_role') or row.get('main_action') or row.get('chapter_title') or row.get('event') or row.get('summary') or row.get('goal'))
                    if br:
                        derived.append(f'{cr}：{br}')
                elif isinstance(row, str) and row.strip():
                    derived.append(row.strip())
            if derived:
                data['chapter_roadmap'] = derived
    if not (isinstance(data.get('chapter_roadmap'), list) and data['chapter_roadmap']):
        raise ValueError('3B 需要逐章经过，可使用 detailed_chapters 或旧版 chapter_roadmap')


def volume_story_card_reference(card: dict[str, Any], *, character: bool) -> dict[str, Any]:
    """Project an approved card to the concrete story-planning fields (preserving living errands, habits & locations)."""
    identity = ('id', 'card_id', 'title', 'name', 'role', 'character_tier', 'lifecycle_status', 'appear_stage', 'first_appear_chapter')
    fields = (
        ('identity_and_appearance', 'life_background', 'daily_life_and_routine', 'ongoing_affairs',
         'want', 'situation', 'current_state', 'physical_state', 'current_mood', 'last_known_location',
         'personal_key_events', 'ability_limits', 'golden_finger', 'world_binding', 'story_function',
         'speech_and_habits', 'memory_anchor',
         'values_and_worldview_scale', 'moral_stance', 'decision_and_bias', 'obsession_or_distortion',
         'knowledge_scope', 'initial_distance_to_protagonist', 'asymmetric_relations',
         'arc_type', 'arc_start', 'arc_direction', 'arc_milestones',
         'fear_and_bottom_line', 'ooc_redline')
        if character else
        ('rule', 'cost', 'limits', 'locations', 'travel_and_connections', 'permissions', 'current_state',
         'factions_and_hierarchy', 'professions_and_classes', 'advancement_paths', 'resources',
         'time_and_terminology', 'scene_visuals', 'structural_tension', 'world_autonomous_events',
         'exploration_hooks', 'secrets')
    )
    result = {key: card[key] for key in (*identity, *fields) if card.get(key)}
    if card.get('text') and (character or not card.get('rule')):
        result['text'] = card['text']
    return result


def _volume_ability_tree(tree: Any) -> dict:
    if isinstance(tree, dict):
        return tree
    if isinstance(tree, str):
        # Older book cards flattened named properties as "field：value；field：value".
        parts = re.split(r'(?:^|；)([a-z][a-z_0-9]*)[：:]', tree)
        if len(parts) > 1 and not parts[0].strip():
            return dict(zip(parts[1::2], parts[2::2]))
    return {}


def _render_adaptive_toolbox_section(payload: dict[str, Any], *, limit: int = 4, heading: str = '## 同题材实战做局与反转技法参考（按需取用，不照抄桥段）') -> str:
    tb = payload.get('adaptive_craft_toolbox')
    if not isinstance(tb, list) or not tb:
        return ''
    lines = [heading]
    for card in tb[:limit]:
        if not isinstance(card, dict):
            continue
        ttl = _nonempty(card.get('title'))
        pat = _nonempty(card.get('pattern'))
        if ttl and pat:
            uw = _nonempty(card.get('use_when'))
            lines.append(f"- 【{ttl}】" + (f'（{uw}）' if uw else '') + f'：{pat[:260]}')
    return '\n'.join(lines) if len(lines) > 1 else ''


def normalize_unit_blueprint(
    data: dict[str, Any],
    *,
    start_chapter: int = 1,
    end_chapter: int = 5,
) -> dict[str, Any]:
    """Normalize Step 3U (Unit Plot & Subplot Craft) blueprint cleanly without losing concrete plot ideas."""
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {
        'unit_title': _nonempty(data.get('unit_title') or data.get('title'), f'第{start_chapter}-{end_chapter}章单元'),
        'chapter_range': _nonempty(data.get('chapter_range'), f'第{start_chapter}-{end_chapter}章'),
        'start_chapter': int(start_chapter),
        'end_chapter': int(end_chapter),
    }
    for k, cap in (
        ('dominant_conflict_type', 120),
        ('propulsion_mode', 100),
        ('info_source_and_entry', 420),
        ('climax_and_setpiece', 900),
        ('opponent_concrete_scheme', 900),
        ('pressure_setback_and_counter', 1400),
        ('active_cast_and_locations', 480),
    ):
        if val := _flatten_rich_value(data.get(k), cap):
            if k == 'propulsion_mode':
                from nw.major_event_specs import normalize_propulsion_mode
                val = normalize_propulsion_mode(val) or val
            out[k] = val
    if raw_mu := data.get('map_unlock_trigger'):
        from nw.major_event_specs import normalize_map_unlock_trigger
        if norm_mu := normalize_map_unlock_trigger(raw_mu):
            out['map_unlock_trigger'] = norm_mu
    raw_subs = data.get('unit_subplots') or data.get('subplots')
    if isinstance(raw_subs, list) and raw_subs:
        clean_subs: list[dict[str, str]] = []
        for s in raw_subs[:4]:
            if isinstance(s, dict):
                row = {
                    sk: _flatten_rich_value(s.get(sk), 480)
                    for sk in ('arc_id_or_title', 'title', 'exit_mode', 'root_from_cast_or_world', 'unexpected_turn', 'closure_gain_and_mainline_key')
                    if _flatten_rich_value(s.get(sk), 480)
                }
                if row:
                    clean_subs.append(row)
            elif txt := _nonempty(s):
                clean_subs.append({'arc_id_or_title': txt[:120], 'closure_gain_and_mainline_key': txt[:480]})
        if clean_subs:
            out['unit_subplots'] = clean_subs
    ig = data.get('info_gap_ledger')
    if isinstance(ig, dict) and ig:
        clean_ig = {
            ik: _flatten_rich_value(ig.get(ik), 360)
            for ik in ('protagonist_and_reader_know', 'opponent_misjudgment', 'reveal_moment')
            if _flatten_rich_value(ig.get(ik), 360)
        }
        if clean_ig:
            out['info_gap_ledger'] = clean_ig
    elif ig_txt := _nonempty(ig):
        out['info_gap_ledger'] = {'protagonist_and_reader_know': ig_txt[:500]}
    return out


def validate_sub3u_unit_craft(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('3U 单元做局输出必须是 JSON 对象')
    if not any(_nonempty(data.get(k)) for k in ('climax_and_setpiece', 'pressure_setback_and_counter', 'opponent_concrete_scheme')):
        raise ValueError('3U 单元做局至少需写出高潮名场面、对手算盘或压迫翻盘经过')


def format_unit_blueprint_for_chapters(blueprint: dict[str, Any] | None) -> str:
    """Render a crafted 3U unit story blueprint cleanly at the top of 3B/3C chapter-splitting briefings."""
    if not isinstance(blueprint, dict) or not blueprint:
        return ''
    ttl = _nonempty(blueprint.get('unit_title') or blueprint.get('title'), '当前单元')
    rng = _nonempty(blueprint.get('chapter_range'))
    lines = [f'## 零、子步骤 3U 已做透的本单元主支线故事局《{ttl}》' + (f'（{rng}｜请直接按此局切进各章，不平铺、不丢反转与支线收获）' if rng else '')]
    for k, lbl in (
        ('dominant_conflict_type', '本单元主导冲突类型（请逐章错开轮换）'),
        ('propulsion_mode', '本单元主推进触发方式（按世界沙盘与身份撬动）'),
        ('info_source_and_entry', '信息来源与功能人物自然入场依据'),
        ('climax_and_setpiece', '本单元高潮与名场面（倒推终点）'),
        ('opponent_concrete_scheme', '对手/反派具体招数与破绽'),
        ('pressure_setback_and_counter', '压迫 → 真吃亏 → 换筹码 → 翻盘与新余波'),
        ('active_cast_and_locations', '本单元核心人物与地点'),
    ):
        if val := _nonempty(blueprint.get(k)):
            lines.append(f'- {lbl}：{val}')
    if mu_bp := blueprint.get('map_unlock_trigger'):
        from nw.major_event_specs import format_map_unlock_trigger_prose
        if mu_txt := format_map_unlock_trigger_prose(mu_bp):
            lines.append(f'- 新区域解锁口：{mu_txt}')
    if isinstance(usubs := blueprint.get('unit_subplots'), list) and usubs:
        lines.append('- 本单元穿插支线与双出口（收口换筹码 / 途中留痕埋伏笔）：')
        for s in usubs[:4]:
            if isinstance(s, dict):
                sttl = _nonempty(s.get('arc_id_or_title') or s.get('title'), '单元支线')
                parts = [p for p in (
                    f"出口:{_nonempty(s.get('exit_mode'))}" if _nonempty(s.get('exit_mode')) else '',
                    f"来源:{_nonempty(s.get('root_from_cast_or_world'))}" if _nonempty(s.get('root_from_cast_or_world')) else '',
                    f"意外转折:{_nonempty(s.get('unexpected_turn'))}" if _nonempty(s.get('unexpected_turn')) else '',
                    f"收口收获或伏笔载体:{_nonempty(s.get('closure_gain_and_mainline_key'))}" if _nonempty(s.get('closure_gain_and_mainline_key')) else '',
                ) if p]
                lines.append(f'  · 【{sttl}】' + ('｜'.join(parts) if parts else _format_value(s, 300)))
    if isinstance(ig := blueprint.get('info_gap_ledger'), dict) and ig:
        ig_parts = [p for p in (
            f"主角与读者底牌:{_nonempty(ig.get('protagonist_and_reader_know'))}" if _nonempty(ig.get('protagonist_and_reader_know')) else '',
            f"对手误判盲区:{_nonempty(ig.get('opponent_misjudgment'))}" if _nonempty(ig.get('opponent_misjudgment')) else '',
            f"揭破节点:{_nonempty(ig.get('reveal_moment'))}" if _nonempty(ig.get('reveal_moment')) else '',
        ) if p]
        if ig_parts:
            lines.append('- 信息差账本：' + '｜'.join(ig_parts))
    return '\n'.join(lines) if len(lines) > 1 else ''


def _resolve_volume_master_event(book_outline: dict[str, Any] | None, volume_index: int) -> str:
    """Resolve the active volume's L1 master event anchor (7-slot blueprint or legacy string) into readable prose."""
    if not isinstance(book_outline, dict):
        return ''
    from nw.major_event_specs import format_major_event_blueprint_prose

    raw_vme: Any = book_outline.get('current_volume_master_event')
    if not raw_vme:
        vr = book_outline.get('volume_roadmap')
        if isinstance(vr, list):
            for idx, row in enumerate(vr, 1):
                if not isinstance(row, dict):
                    continue
                try:
                    vi = int(row.get('volume_index') or idx)
                except (TypeError, ValueError):
                    vi = idx
                if vi == int(volume_index or 1):
                    raw_vme = row.get('volume_master_event')
                    break
    if not raw_vme:
        return ''
    if isinstance(raw_vme, str):
        return raw_vme.strip()
    rendered = format_major_event_blueprint_prose(raw_vme, label='', compact=False)
    return rendered.lstrip(':：').strip()


def compile_sub3u_unit_briefing(payload: dict[str, Any], vol_story: dict[str, Any] | None = None) -> str:
    """Compile focused Step 3U (4-5 chapter Unit Plot & Subplot Craft) briefing."""
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_core_selling_point_anchor,
        render_length_scale_block,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        render_static_facts_and_subplots_block,
        split_world_public_and_secrets,
    )

    vol = vol_story if isinstance(vol_story, dict) else {}
    start_ch = int(payload.get('start_chapter') or 1)
    end_ch = int(payload.get('end_chapter') or (start_ch + 4))
    vidx = int(payload.get('volume_index') or 1)
    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_3u := render_core_selling_point_anchor(payload.get('book_outline'), compact=False):
        sections.append(csp_3u)
    if len_3u := render_length_scale_block(
        payload, stage='3u', volume_index=vidx, start_chapter=start_ch, end_chapter=end_ch,
    ):
        sections.append(len_3u)
    if bagu_3u := render_bagu_structure_method(payload, stage='3u', volume_index=vidx, start_chapter=start_ch):
        sections.append(bagu_3u)

    s1 = [f'## 一、当前要做局的单元范围：第 {vidx} 卷 · 第 {start_ch}–{end_ch} 章（先专心把这 1 个单元做精彩，不切章号）']
    if vme_3u := _resolve_volume_master_event(payload.get('book_outline'), vidx):
        s1.append(f'- 本卷总大事件（L1 倒计时锚，当前单元推进须朝此蓄势）：{vme_3u[:520]}')
    for k, lbl in (
        ('title', '本卷标题'),
        ('opening_situation', '卷起点局面'),
        ('goal', '本卷核心目标'),
        ('turn', '卷中大转折与名场面'),
        ('ending_shift', '卷末抵达新局'),
        ('volume_promises', '本卷伏笔窗口'),
    ):
        if val := _nonempty(vol.get(k) or payload.get(f'volume_{k}')):
            s1.append(f'- {lbl}：{val[:420]}')
    stages = vol.get('volume_stages') or payload.get('volume_stages')
    if isinstance(stages, list) and stages:
        if st_lines := _batch_stage_lines(stages, start_ch, end_ch):
            s1.extend(st_lines)
    if isinstance(l2_3u := (vol.get('volume_l2_cast') or payload.get('volume_l2_cast')), list) and l2_3u:
        s1.append('- 本卷新增阶段人物（3A 已定，本单元可直接启用）：')
        for ch in l2_3u[:10]:
            if isinstance(ch, dict) and _nonempty(ch.get('name')):
                s1.append(
                    f"  · {ch.get('id', '')}「{ch['name']}」（{_nonempty(ch.get('role'))}｜首登场:{ch.get('first_appear_chapter') or _nonempty(ch.get('appear_stage'), '?')}）"
                )
    if isinstance(prev_ups := payload.get('previous_unit_blueprints'), list) and prev_ups:
        s1.append('- 前一单元已演过的套路与落点（本单元请换冲突形态、避免重复）：')
        for pu in prev_ups[-2:]:
            if isinstance(pu, dict):
                dct = _nonempty(pu.get('dominant_conflict_type'))
                pm_u = _nonempty(pu.get('propulsion_mode'))
                s1.append(
                    f"  · 《{_nonempty(pu.get('unit_title'))}》（{_nonempty(pu.get('chapter_range'))}"
                    + (f'｜主导冲突:{dct}' if dct else '')
                    + (f'｜推进触发:{pm_u}' if pm_u else '')
                    + f"）：高潮:{_nonempty(pu.get('climax_and_setpiece'))[:140]}"
                )
    sections.append('\n'.join(s1))

    # Concrete upstream chess pieces: public worlds + chapter-safe visible signs + real characters (with ongoing_affairs!) + clocks + facts/subplots
    _, clock_worlds, _ = split_world_public_and_secrets(payload.get('world_cards'))
    if w_blk := render_scoped_worlds_for_stage(payload.get('world_cards'), chapter_index=start_ch, max_worlds=8):
        sections.append(w_blk)
    if c_blk := render_scoped_characters_for_stage(
        payload.get('character_cards'), chapter_index=start_ch, include_relations=True, max_chars=14
    ):
        sections.append(c_blk)
    if clk_sec := _render_villain_and_npc_clock_section(clock_worlds, volume_context=True):
        sections.append(clk_sec)
    if facts_3u := render_static_facts_and_subplots_block(payload, chapter_index=start_ch, end_chapter=end_ch):
        sections.append(facts_3u)
    if wc := _nonempty(payload.get('world_cursor_prose')):
        sections.append('## 最新跨章《世界游标》（本单元必须紧接此处静态状态起局）\n' + wc)
    if recent := payload.get('recent_chapter_summaries'):
        sections.append('## 近期已写章节实绩\n' + '\n'.join(f'- {x}' for x in recent[-5:]))
    if active_pr := payload.get('active_promises'):
        pr_lines = [
            f"- 「{_nonempty(pr.get('title') or pr.get('id'))}」：已埋:{_nonempty(pr.get('setup') or pr.get('description'))[:120]}"
            + (f"｜预期窗口:{pr['due']}" if pr.get('due') else '')
            for pr in active_pr[:8] if isinstance(pr, dict)
        ]
        if pr_lines:
            sections.append('## 待展开伏笔与未了线索\n' + '\n'.join(pr_lines))
    if npc_plans := payload.get('active_npc_plans'):
        sections.append('## 场外人物与势力已落定去向\n' + '\n'.join(f'- {x}' for x in npc_plans[-8:]))

    # Lean craft guidance: combo/genre + 3U operational contract + adaptive toolbox + targeted materials
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op3u := _render_operational_section(
        'step3', '3u', payload,
        context_text=_nonempty(vol.get('goal') or payload.get('volume_goal') or vol.get('title')),
        limit=2, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与单元做局规格（3U 单元做局）',
    ):
        sections.append(op3u)
    if tb_blk := _render_adaptive_toolbox_section(payload, limit=4):
        sections.append(tb_blk)
    from nw.major_event_specs import render_conflict_rotation_and_pacing_block, render_propulsion_and_map_unlock_block
    if cr_3u := render_conflict_rotation_and_pacing_block(payload, stage='3u'):
        sections.append(cr_3u)
    if prop_3u := render_propulsion_and_map_unlock_block(payload, stage='3u'):
        sections.append(prop_3u)
    if ref_lines_3u := _render_reference_block(payload, corpus_limit=2, deconstruct_limit=2):
        sections.append('## 单元做局与支线转折核心资料（精简对口）\n' + '\n'.join(ref_lines_3u))
    return '\n\n'.join(sections)


def compile_sub3a_briefing(payload: dict[str, Any]) -> str:
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_continuing_volume_sub_arcs,
        render_length_scale_block,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        render_static_facts_and_subplots_block,
        split_world_public_and_secrets,
    )

    sections: list[str] = []
    vidx = int(payload.get('volume_index') or 1)
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if len_3a := render_length_scale_block(payload, stage='3a', volume_index=vidx):
        sections.append(len_3a)
    if bagu_3a := render_bagu_structure_method(payload, stage='3a', volume_index=vidx):
        sections.append(bagu_3a)
    s1 = [f'## 第 {vidx} 卷的全书定位与上下卷接口（已定全书大纲）']
    book = payload.get('book_outline') or {}
    raw_tree = book.get('golden_finger_tree')
    tree = _volume_ability_tree(raw_tree)
    kb_refs: list[str] = []
    if raw_tree:
        if tree.get('hard_limits_and_risks'):
            kb_refs.append('book_outline：golden_finger_tree.hard_limits_and_risks')
        elif isinstance(raw_tree, str):
            kb_refs.append('book_outline：golden_finger_tree')
        book = {**book, 'golden_finger_tree': {k: v for k, v in tree.items() if k != 'hard_limits_and_risks'}}
    s1.extend(_render_book_outline_prose(book, focus='volume', volume_index=vidx))
    sections.append('\n'.join(s1))
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=True):
        sections.append(type_concepts)
    if plat3a := _resolve_platform_guidance(payload, 'volume_outline', '3A'):
        sections.append(plat3a)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op3a := _render_operational_section(
        'step3', '3a', payload,
        context_text=_nonempty(book.get('conflict') or book.get('core_selling_point')),
        limit=3, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与分卷推进规格（3A 整卷卷纲）',
    ):
        sections.append(op3a)
    if pace_blk := _render_pacing_method_block(payload, full=True):
        sections.append(pace_blk)
    foreshadow_lines: list[str] = []
    if opp := _nonempty(payload.get('foreshadowing_opportunities')):
        foreshadow_lines.append(f'- 伏笔回收/推进机会：{opp[:380]}')
    if guard := _nonempty(payload.get('signal_vs_spoiler_guard')):
        foreshadow_lines.append(f'- 信号与剧透边界：{guard[:340]}')
    if kb_refs:
        foreshadow_lines.append(
            '- 设定原件备查（确需核对书纲中未展开的能力风险/硬限制时，可先输出单条查询 JSON：'
            '{"kb_query":"要核对的事件","world_card":"book_outline","field":"栏目"}；可选栏目：'
            + '、'.join(kb_refs) + '）'
        )
    if foreshadow_lines:
        sections.append('## 卷级伏笔、信号边界与原件备查\n' + '\n'.join(foreshadow_lines))

    public_worlds, clock_worlds, secrets = split_world_public_and_secrets(payload.get('world_cards'))
    if w_blk := render_scoped_worlds_for_stage(public_worlds, chapter_index=None, max_worlds=10):
        sections.append(w_blk)
    if secrets:
        sec_lines = ['## 本卷作者隐情层（卷纲统筹埋线与揭晓窗口，未到章勿提前在早期槽位泄底）']
        for s in secrets[:6]:
            ttl = _nonempty(s.get('title') or s.get('world_title'), '暗线')
            bits = [x for x in (
                f"真相:{_nonempty(s.get('truth'))[:180]}" if _nonempty(s.get('truth')) else '',
                f"早期可见表象:{_nonempty(s.get('visible_signs'))[:140]}" if _nonempty(s.get('visible_signs')) else '',
                f"初始知情方:{_nonempty(s.get('initial_knowers'))[:100]}" if _nonempty(s.get('initial_knowers')) else '',
                f"预计揭晓:第{s.get('unlock_chapter')}章" if s.get('unlock_chapter') else '',
            ) if x]
            if bits:
                sec_lines.append(f'- 【{ttl}】' + '｜'.join(bits))
        if len(sec_lines) > 1:
            sections.append('\n'.join(sec_lines))
    if c_blk := render_scoped_characters_for_stage(
        payload.get('character_cards'), chapter_index=1, include_relations=True, max_chars=16
    ):
        sections.append(c_blk)
    if isinstance(dorm_3a := payload.get('dormant_cast_guard'), list) and dorm_3a:
        sections.append(
            '## 异地暂离休眠老人物（留在旧地图保留最新状态，本卷不硬拉瞬移出场；若安排传信或重访可按需唤醒）\n'
            + '\n'.join(f'- {x}' for x in dorm_3a[:14])
        )
    if clk_sec := _render_villain_and_npc_clock_section(clock_worlds, volume_context=True):
        sections.append(clk_sec)
    if facts_3a := render_static_facts_and_subplots_block(payload, chapter_index=None):
        sections.append(facts_3a)
    if cont_subs_3a := render_continuing_volume_sub_arcs(payload.get('continuing_prev_volume_sub_arcs')):
        sections.append(cont_subs_3a)
    if active_pr_3a := payload.get('active_promises'):
        pr_lines_3a = [
            f"- 「{_nonempty(pr.get('title') or pr.get('id'))}」：已埋:{_nonempty(pr.get('setup') or pr.get('description'))[:120]}"
            + (f"｜预期窗口:{pr['due']}" if pr.get('due') else '')
            for pr in active_pr_3a[:10] if isinstance(pr, dict)
        ]
        if pr_lines_3a:
            sections.append('## 前卷遗留未回收伏笔与跨卷线索（本卷按需收束或推进）\n' + '\n'.join(pr_lines_3a))
    if isinstance(mom := payload.get('momentum_advisory'), dict) and mom.get('recent_history'):
        sections.append('## 前卷/前文已发生的变化\n' + _format_value(mom['recent_history'], 900))
    if tb_3a := _render_adaptive_toolbox_section(payload, limit=4, heading='## 同题材卷级结构与名场面实战技法参考'):
        sections.append(tb_3a)
    from nw.major_event_specs import render_major_event_and_subplot_craft_block, render_propulsion_and_map_unlock_block
    if me_3a := render_major_event_and_subplot_craft_block(payload, stage='3a'):
        sections.append(me_3a)
    if prop_3a := render_propulsion_and_map_unlock_block(payload, stage='3a'):
        sections.append(prop_3a)
    ref_lines = _render_reference_block(payload, corpus_limit=3, deconstruct_limit=3)
    if ref_lines:
        sections.append('## 卷级剧情编排核心转折资料与拆书参考（零删减）\n' + '\n'.join(ref_lines))
    return '\n\n'.join(sections)


def chapter_planning_method(spec: dict[str, Any] | None) -> dict[str, str]:
    if not isinstance(spec, dict) or not spec.get('enabled', True):
        return {}
    return {key: value for key in ('base_name', 'custom_notes') if (value := _nonempty(spec.get(key)))}


def chapter_outline_project_reference(ref: dict[str, Any]) -> dict[str, Any]:
    card = ref.get('card') if isinstance(ref.get('card'), dict) else ref
    project = {key: card[key] for key in (
        'title', 'platform_channel', 'author_idea', 'author_constraints', 'preferences', 'length_preferences',
    ) if key in card}
    if isinstance(profile := card.get('combo_profile'), dict):
        project['combo_profile'] = {
            key: profile[key]
            for key in ('id', 'label', 'channel', 'channel_name', 'main_type', 'sub_types', 'tropes')
            if key in profile
        }
    if isinstance(genres := card.get('genres'), list):
        project['genres'] = [{key: genre[key] for key in ('id', 'name') if key in genre} for genre in genres if isinstance(genre, dict)]
    return {'card': project} if project else {}


def _outline_project_guidance(payload: dict[str, Any]) -> str:
    project = chapter_outline_project_reference(payload.get('project_card_reference') or {})
    lines = [format_project_card_prose(project, include_instruction=False, include_concept_guide=False)] if project else []
    method = chapter_planning_method(payload.get('chapter_planning_method') or payload.get('craft_plot_pacing_spec'))
    if method.get('base_name'):
        lines.append('本书的剧情节奏基座：' + method['base_name'])
    if method.get('custom_notes'):
        lines.append('作者对本书节奏的补充：' + method['custom_notes'])
    return '\n'.join(lines)


def _batch_stage_lines(stages: list, start: int | None = None, end: int | None = None) -> list[str]:
    from nw.workflow_v2 import _parse_chapter_bounds

    rows = [stage for stage in stages if isinstance(stage, dict)]
    bounds = [_parse_chapter_bounds(stage, 0) for stage in rows]
    if start is None:  # The first batch covers five to eight chapters.
        start = min((lo for lo, _ in bounds if lo > 0), default=1)
        end = start + 7
    scheduled, unplaced = [], []
    for index, (stage, (lo, hi)) in enumerate(zip(rows, bounds), 1):
        if lo and ((end is not None and lo > end) or hi < start):
            continue
        lines = scheduled if lo else unplaced
        heading = _nonempty(stage.get('title'), f'阶段{index}')
        if chapter_range := _nonempty(stage.get('chapter_range')):
            if re.fullmatch(r'\d+(?:\s*[-—–~～至到]\s*\d+)?', chapter_range):
                chapter_range = f'第{chapter_range}章'
            heading += f'（{chapter_range}）'
        elif lo:
            heading += f'（第{lo}章）' if lo == hi else f'（第{lo}至{hi}章）'
        lines.append('  · ' + heading)
        for key, label in (
            ('event_archetype', '大事件舞台形态'),
            ('propulsion_mode', '推进触发方式'),
            ('caused_by_prev', '上段因果承接'),
            ('stage_engine', '阶段推进重心'),
            ('conflict_type', '冲突母题'),
            ('pacing_tone', '节奏档位'),
            ('protagonist_journey', '阶段经过'),
            ('clock_convergence', '2C暗线撞入主线'),
            ('locations_route', '相关地点'),
            ('key_encounters_and_turns', '已定转折'),
            ('cost_and_shift', '后果与下段引线'),
            ('time_span_in_story', '书内跨度'),
            ('pacing_and_compression_plan', '原定详略'),
            ('chosen_craft', '已选写法'),
            ('growth_incentive', '经历'),
            ('opponent_depth_and_moves', '对方行动'),
            ('harvest_and_shift', '局势变化'),
        ):
            if value := _nonempty(stage.get(key)):
                lines.append(f'    {label}：{value}')
        if raw_mu_st := stage.get('map_unlock_trigger'):
            from nw.major_event_specs import format_map_unlock_trigger_prose
            if mu_st_txt := format_map_unlock_trigger_prose(raw_mu_st):
                lines.append(f'    新区域/新地图解锁口：{mu_st_txt}')
    return (['### 已定在本批的章段', *scheduled] if scheduled else []) + (
        ['### 尚未定章的全卷走向（分章时再定落点）', *unplaced] if unplaced else []
    )


def compile_sub3b_briefing(payload: dict[str, Any], vol_story: dict[str, Any]) -> str:
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_core_selling_point_anchor,
        render_length_scale_block,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        render_static_facts_and_subplots_block,
        render_volume_slots_for_batch,
        split_world_public_and_secrets,
    )

    sections: list[str] = []
    vidx = int(payload.get('volume_index') or 1)
    start_ch = int(payload.get('start_chapter') or 1)
    end_ch = int(payload.get('end_chapter') or (start_ch + 4))
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_3b := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
        sections.append(csp_3b)
    if len_3b := render_length_scale_block(payload, stage='3b', volume_index=vidx, start_chapter=start_ch, end_chapter=end_ch):
        sections.append(len_3b)
    if bagu_3b := render_bagu_structure_method(payload, stage='3b', volume_index=vidx, start_chapter=start_ch):
        sections.append(bagu_3b)
    if unit_blk_3b := format_unit_blueprint_for_chapters(payload.get('current_unit_blueprint')):
        sections.append(unit_blk_3b)
    # Compact book-outline long-line hooks & golden-finger progression so 3B aligns chapter hooks with long-term payoff!
    if isinstance(bo_3b := payload.get('book_outline'), dict) and bo_3b:
        bo_lines: list[str] = ['## 全书长线期待与核心杠杆对照（逐章铺垫时不偏离长线）']
        for bk, blbl in (
            ('golden_finger', '核心优势/金手指'),
            ('golden_finger_tree', '能力成长路线'),
            ('escalation_ladder', '全书格局跃迁阶梯'),
            ('long_lines', '全书长线主脉'),
            ('core_mystery_and_symbol', '全书核心悬念与信物'),
        ):
            if bval := _nonempty(bo_3b.get(bk)):
                bo_lines.append(f'- {blbl}：{bval[:360]}')
        if len(bo_lines) > 1:
            sections.append('\n'.join(bo_lines))
    s1 = [f'## 一、子步骤 3A 已定第 {vidx} 卷《卷纲》骨架（请将上方 3U 单元局切分落成第 {start_ch}–{end_ch} 章逐章《章纲》）']
    if vme_3b := _resolve_volume_master_event(payload.get('book_outline'), vidx):
        s1.append(f'- 本卷总大事件（L1 倒计时锚，逐章推进与钩子须朝此蓄势）：{vme_3b[:520]}')
    for k, lbl in (
        ('title', '本卷标题'),
        ('opening_situation', '卷起点局面'),
        ('goal', '本卷核心目标'),
        ('protagonist_arc_stage', '主角本卷弧光阶段'),
        ('volume_antagonist', '主要对手与阻力'),
        ('key_choices', '关键抉择与代价'),
        ('turn', '核心转折'),
        ('ending_shift', '卷末抵达变化'),
        ('volume_promises', '本卷伏笔窗口'),
        ('chosen_craft', '本卷已选写法'),
    ):
        if val := _nonempty(vol_story.get(k)):
            s1.append(f'- {lbl}：{val[:520]}')
    if isinstance(vs := vol_story.get('volume_stages'), list) and vs:
        s1.extend(_batch_stage_lines(vs, start_ch, end_ch))
    elif isinstance(va := vol_story.get('volume_arcs'), list) and va:
        s1.append('- 本卷已定大事件段：')
        for arc in va[:8]:
            if isinstance(arc, dict) and _nonempty(arc.get('title')):
                s1.append(
                    f"  · 【{_nonempty(arc['title'])}（{_nonempty(arc.get('chapter_range'))}）】"
                    f"推进:{_nonempty(arc.get('growth_incentive'))[:220]}"
                    f"｜结果:{_nonempty(arc.get('harvest_and_shift'))[:180]}"
                )
    old_text = _nonempty(vol_story.get('text'))
    if old_text and old_text != volume_stage_display_text(vol_story.get('volume_stages')):
        s1.append('- 既有卷纲文字：\n' + old_text)
    if slots_blk := render_volume_slots_for_batch(vol_story, start_chapter=start_ch, end_chapter=end_ch):
        s1.append(slots_blk)
    if isinstance(l2 := vol_story.get('volume_l2_cast'), list) and l2:
        s1.append('- 本卷新增阶段人物：')
        for ch in l2[:10]:
            if isinstance(ch, dict) and _nonempty(ch.get('name')):
                s1.append(
                    f"  · {ch.get('id', '')}「{ch['name']}」（{_nonempty(ch.get('role'))}｜首登场:{ch.get('first_appear_chapter') or _nonempty(ch.get('appear_stage'), '?')}）"
                )
    sections.append('\n'.join(s1))

    # Restore BOTH public world rules (with chapter-safe visible signs) AND scoped character profiles + relations (previously dropped in 3B!).
    _, clock_worlds_3b, _ = split_world_public_and_secrets(payload.get('world_cards'))
    if w_blk_3b := render_scoped_worlds_for_stage(payload.get('world_cards'), chapter_index=start_ch, max_worlds=8):
        sections.append(w_blk_3b)
    if c_blk_3b := render_scoped_characters_for_stage(
        payload.get('character_cards'), chapter_index=start_ch, include_relations=True, max_chars=14
    ):
        sections.append(c_blk_3b)
    elif isinstance(carcs := payload.get('character_arcs'), list) and carcs:
        sa_lines = ['## 相关人物诉求与变化方向']
        for c in carcs[:8]:
            if isinstance(c, dict) and _nonempty(c.get('name')):
                bits = [x for x in (
                    f"诉求:{_nonempty(c.get('want'))[:80]}" if _nonempty(c.get('want')) else '',
                    f"走向:{_nonempty(c.get('arc_direction'))[:90]}" if _nonempty(c.get('arc_direction')) else '',
                ) if x]
                if bits:
                    sa_lines.append(f"- {c['name']}（{_nonempty(c.get('role'))[:24]}）：" + '；'.join(bits))
        if len(sa_lines) > 1:
            sections.append('\n'.join(sa_lines))
    if clk_sec_3b := _render_villain_and_npc_clock_section(clock_worlds_3b, volume_context=True):
        sections.append(clk_sec_3b)
    facts_payload_3b = payload
    if not payload.get('volume_sub_arcs') and isinstance(vol_story.get('sub_arcs'), list) and vol_story['sub_arcs']:
        facts_payload_3b = {**payload, 'volume_sub_arcs': vol_story['sub_arcs']}
    if facts_3b := render_static_facts_and_subplots_block(facts_payload_3b, chapter_index=start_ch, end_chapter=end_ch):
        sections.append(facts_3b)
    if active_pr_3b := payload.get('active_promises'):
        pr_lines_3b = [
            f"- 「{_nonempty(pr.get('title') or pr.get('id'))}」：已埋:{_nonempty(pr.get('setup') or pr.get('description'))[:110]}"
            + (f"｜预期窗口:{pr['due']}" if pr.get('due') else '')
            for pr in active_pr_3b[:8] if isinstance(pr, dict)
        ]
        if pr_lines_3b:
            sections.append('## 前文待展开伏笔与未了线索（本批按需推进或回收）\n' + '\n'.join(pr_lines_3b))
    if plat3b := _resolve_platform_guidance(payload, 'volume_outline', '3B'):
        sections.append(plat3b)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op3b := _render_operational_section(
        'step3', '3b', payload,
        context_text=_nonempty(vol_story.get('goal') or vol_story.get('title')),
        limit=2, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与逐章细化规格（3B 章纲）',
    ):
        sections.append(op3b)
    if pace_3b := _render_pacing_method_block(payload, full=False):
        sections.append(pace_3b)
    from nw.major_event_specs import render_conflict_rotation_and_pacing_block, render_propulsion_and_map_unlock_block
    if cr_3b := render_conflict_rotation_and_pacing_block(payload, stage='3b'):
        sections.append(cr_3b)
    if prop_3b := render_propulsion_and_map_unlock_block(payload, stage='3b'):
        sections.append(prop_3b)
    if dict_3b := _render_diction_terminology_guard(payload, include_bridges=False):
        sections.append(dict_3b)
    if tb_3b := _render_adaptive_toolbox_section(payload, limit=3, heading='## 同题材单章反转与追读钩实战技法参考'):
        sections.append(tb_3b)
    if ref_lines_3b := _render_reference_block(payload, corpus_limit=0, deconstruct_limit=2):
        sections.append('## 章纲节奏与追读钩核心转折资料（零删减）\n' + '\n'.join(ref_lines_3b))
    return '\n\n'.join(sections)


def merge_volume_outline_substeps(
    sub3a: dict[str, Any],
    sub3b: dict[str, Any],
    unit_blueprint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    merged = normalize_volume_outline(sub3a)
    if isinstance(sub3a.get('chapter_slots'), list) and sub3a['chapter_slots']:
        merged['chapter_slots'] = list(sub3a['chapter_slots'])
    if isinstance(unit_blueprint, dict) and unit_blueprint:
        ups = list(merged.get('unit_blueprints') or ())
        ups.append(unit_blueprint)
        merged['unit_blueprints'] = ups
    norm_3b = normalize_volume_outline(sub3b)
    for k in (
        'chapter_outline_summary', 'chapter_roadmap', 'pacing_table', 'pacing_framework',
        'detailed_chapters', 'secret_unlock_ledger',
    ):
        if norm_3b.get(k):
            merged[k] = norm_3b[k]
    if not merged.get('pacing_table') and isinstance(sub3b.get('chapters'), list) and sub3b['chapters']:
        merged['pacing_table'] = sub3b['chapters']
    out = normalize_volume_outline(merged)
    if merged.get('chapter_slots') and not out.get('chapter_slots'):
        out['chapter_slots'] = merged['chapter_slots']
    if merged.get('unit_blueprints') and not out.get('unit_blueprints'):
        out['unit_blueprints'] = merged['unit_blueprints']
    return out


def validate_sub3c_rolling_chapters(
    data: dict[str, Any], *, start_chapter: int | None = None, end_chapter: int | None = None,
) -> None:
    if not isinstance(data, dict):
        raise ValueError('3C 滚动续批输出必须是 JSON 对象')
    chapters = data.get('detailed_chapters')
    if not isinstance(chapters, list) or not chapters:
        raise ValueError('3C 滚动续批必须输出非空 detailed_chapters 列表')
    seen: set[int] = set()
    for chapter in chapters:
        if not isinstance(chapter, dict):
            raise ValueError('逐章章纲需要章号与事件链')
        index = chapter.get('chapter_index')
        if type(index) is not int or index < 1 or index in seen:
            raise ValueError('逐章章纲的章号应当为不重复的正整数')
        if not _nonempty(chapter.get('event_progression')):
            ev_chain = chapter.get('event_chain')
            if isinstance(ev_chain, list) and ev_chain:
                chapter['event_progression'] = chapter_event_text(ev_chain)
            else:
                raise ValueError(f'第{index}章缺少剧情事件链（event_chain / event_progression）')
        chapter['event_progression'] = chapter_event_text(chapter['event_progression'])
        seen.add(index)
    if start_chapter is not None and end_chapter is not None and seen != set(range(start_chapter, end_chapter + 1)):
        raise ValueError(f'续批须覆盖指定的第{start_chapter}至{end_chapter}章')


def compile_sub3c_rolling_briefing(payload: dict[str, Any]) -> str:
    from nw.outline_refinement import (
        render_bagu_structure_method,
        render_core_selling_point_anchor,
        render_length_scale_block,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        render_static_facts_and_subplots_block,
        render_volume_slots_for_batch,
        split_world_public_and_secrets,
    )

    sections: list[str] = []
    sec_i = 0
    vidx_3c = int(payload.get('volume_index') or 1)
    start_ch = int(payload.get('start_chapter') or 1)
    end_ch = int(payload.get('end_chapter') or (start_ch + 4))
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_3c := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
        sections.append(csp_3c)
    if len_3c := render_length_scale_block(
        payload, stage='3c', volume_index=vidx_3c, start_chapter=start_ch, end_chapter=end_ch,
    ):
        sections.append(len_3c)
    if bagu_3c := render_bagu_structure_method(payload, stage='3c', volume_index=vidx_3c, start_chapter=start_ch):
        sections.append(bagu_3c)
    if unit_blk_3c := format_unit_blueprint_for_chapters(payload.get('current_unit_blueprint')):
        sections.append(unit_blk_3c)
    vme_3c = _resolve_volume_master_event(payload.get('book_outline'), vidx_3c)
    sections.append(
        f'## {_next_cn_sec(sec_i)}、滚动续批任务：请将上方 3U 单元局切分落成第 {start_ch} 章至第 {end_ch} 章的《章纲》（`detailed_chapters`）\n'
        f"- 卷名：{_nonempty(payload.get('volume_title'))}\n"
        f"- 卷核心目标：{_nonempty(payload.get('volume_goal'))}"
        + (f'\n- 本卷总大事件（L1 倒计时锚，本批续章须朝此蓄势）：{vme_3c[:520]}' if vme_3c else '')
    )
    sec_i += 1
    if plat3c := _resolve_platform_guidance(payload, 'volume_outline', '3C'):
        sections.append(plat3c)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if op3c := _render_operational_section(
        'step3', '3c', payload,
        context_text=_nonempty(payload.get('volume_goal') or payload.get('volume_title')),
        limit=2, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与滚动续批规格（3C 续批章纲）',
    ):
        sections.append(op3c)
    if pace_3c := _render_pacing_method_block(payload, full=False):
        sections.append(pace_3c)
    from nw.major_event_specs import render_conflict_rotation_and_pacing_block, render_propulsion_and_map_unlock_block
    if cr_3c := render_conflict_rotation_and_pacing_block(payload, stage='3c'):
        sections.append(cr_3c)
    if prop_3c := render_propulsion_and_map_unlock_block(payload, stage='3c'):
        sections.append(prop_3c)
    if dict_3c := _render_diction_terminology_guard(payload, include_bridges=False):
        sections.append(dict_3c)
    if chosen := _nonempty(payload.get('chosen_craft')):
        sections.append('本卷已选写法：' + chosen)
    if isinstance(stages := payload.get('volume_stages'), list):
        if lines := _batch_stage_lines(stages, start_ch, end_ch):
            sections.append(f'## {_next_cn_sec(sec_i)}、本卷阶段架构\n' + '\n'.join(lines))
            sec_i += 1
    if slots_blk := render_volume_slots_for_batch(
        {'chapter_slots': payload.get('chapter_slots')}, start_chapter=int(start_ch), end_chapter=int(end_ch)
    ):
        sections.append(slots_blk)
    _, clock_worlds_3c, _ = split_world_public_and_secrets(payload.get('world_cards'))
    if w_blk_3c := render_scoped_worlds_for_stage(payload.get('world_cards'), chapter_index=int(start_ch), max_worlds=6):
        sections.append(w_blk_3c)
    if c_blk_3c := render_scoped_characters_for_stage(
        payload.get('character_cards'), chapter_index=int(start_ch), include_relations=True, max_chars=12
    ):
        sections.append(c_blk_3c)
    if clk_3c := _render_villain_and_npc_clock_section(clock_worlds_3c, volume_context=True):
        sections.append(clk_3c)
    if facts_3c := render_static_facts_and_subplots_block(payload, chapter_index=int(start_ch), end_chapter=int(end_ch)):
        sections.append(facts_3c)
    if wc := _nonempty(payload.get('world_cursor_prose')):
        sections.append(f'## {_next_cn_sec(sec_i)}、最新跨章《世界游标》\n' + wc)
        sec_i += 1
    if prev_tail := payload.get('recent_chapter_summaries'):
        sections.append(f'## {_next_cn_sec(sec_i)}、近期已写章节实绩\n' + '\n'.join(f'- {x}' for x in prev_tail[-6:]))
        sec_i += 1
    if active_pr := payload.get('active_promises'):
        pr_lines = []
        for pr in active_pr[:10]:
            if isinstance(pr, dict):
                pr_lines.append(
                    f"- 待展开后续/伏笔「{_nonempty(pr.get('title') or pr.get('id'))}」："
                    f"前文依据:{_nonempty(pr.get('setup') or pr.get('description'))[:100]}"
                    f"｜待展开方向:{_nonempty(pr.get('payoff') or pr.get('next_step'))[:100]}"
                    + (f"｜预期窗口:{pr['due']}" if pr.get('due') else '')
                )
        if pr_lines:
            sections.append(f'## {_next_cn_sec(sec_i)}、待展开事件后续与未回收伏笔\n' + '\n'.join(pr_lines))
            sec_i += 1
    if npc_plans := payload.get('active_npc_plans'):
        sections.append(f'## {_next_cn_sec(sec_i)}、前文人物与势力已落定的新去向\n' + '\n'.join(f'- {x}' for x in npc_plans[-8:]))
        sec_i += 1
    if planned := payload.get('remaining_planned_chapters'):
        lines = [f'## {_next_cn_sec(sec_i)}、已排好、尚未写成的衔接章纲']
        sec_i += 1
        for chapter in planned:
            lines.append(f"第{chapter['chapter_index']}章《{_nonempty(chapter.get('title'))}》："
                         + (chapter_event_text(chapter['event_progression'], for_display=True) if chapter.get('event_progression')
                            else _nonempty(chapter.get('chapter_causal_spine'))))
            if change := _nonempty(chapter.get('chapter_gain_or_shift')):
                lines.append('该章预定出口：' + change)
        sections.append('\n'.join(lines))
    if active_cast := payload.get('active_cast_lines'):
        sections.append(f'## {_next_cn_sec(sec_i)}、当前活跃人物与已故离场名单\n' + '\n'.join(active_cast))
    if tb_3c := _render_adaptive_toolbox_section(payload, limit=3, heading='## 同题材单章反转与追读钩实战技法参考'):
        sections.append(tb_3c)
    if ref_lines_3c := _render_reference_block(payload, corpus_limit=0, deconstruct_limit=2):
        sections.append('## 章纲节奏与追读钩核心转折资料（零删减）\n' + '\n'.join(ref_lines_3c))
    return '\n\n'.join(sections)


def select_relevant_cards_for_chapter(
    cards: list[dict[str, Any]],
    *,
    chapter_index: int,
    chapter_cast_ids: list[str] | tuple[str, ...] = (),
    chapter_locations: list[str] | tuple[str, ...] = (),
    query_blob: str = '',
    max_chars: int = 16,
    max_worlds: int = 8,
) -> dict[str, Any]:
    """Lifecycle-aware, relevance-based selector eliminating static `[:10]/[:12]` long-run amnesia.

    Supports 5-state character lifecycle:
      `active` | `unintroduced` | `dormant` (old-map parked, auto-wakes on mention/presence) | `retired` | `dead`.

    Returns `{
      'character_cards': [...],     # Active/relevant cast (protagonist + chapter cast + auto-woken dormant + recently active)
      'world_cards': [...],         # Relevant location/rule/system cards for this chapter
      'dead_or_retired_names': [...],  # Archived deceased/retired NPCs (never summoned alive!)
      'upcoming_unintroduced': [...],  # Future characters not yet at first_appear_chapter
      'dormant_names': [...],          # Old-map parked characters (latest state preserved; auto-wake on revisit/letter)
    }`.
    """
    want_ids = {str(x).strip() for x in (chapter_cast_ids or ()) if str(x or '').strip()}
    loc_tokens = {str(x).strip() for x in (chapter_locations or ()) if str(x or '').strip()}
    q_blob = f"{query_blob} {' '.join(loc_tokens)}"

    dead_or_retired: list[str] = []
    unintroduced: list[str] = []
    dormant_names: list[str] = []
    scored_chars: list[tuple[int, int, dict[str, Any]]] = []
    scored_worlds: list[tuple[int, int, dict[str, Any]]] = []

    for idx, c in enumerate(cards or ()):
        if not isinstance(c, dict):
            continue
        kind = c.get('kind')
        cid = str(c.get('card_id') or c.get('id') or '')
        body = c.get('body') if isinstance(c.get('body'), dict) else c
        if kind == 'character':
            lc = str(body.get('lifecycle_status') or 'active').strip().lower()
            nm = str(body.get('name') or cid).strip()
            raw_fa = body.get('first_appear_chapter')
            try:
                fa_ch = int(raw_fa) if raw_fa not in (None, '') else 0
            except (TypeError, ValueError):
                fa_ch = 0
            if lc in ('dead', 'retired'):
                dead_or_retired.append(f'{nm}（{cid}，已{"故" if lc == "dead" else "退场"}）')
                continue
            if lc == 'unintroduced' and fa_ch > int(chapter_index) + 1 and cid not in want_ids:
                unintroduced.append(f'{nm}（预计第{fa_ch}章登场）')
                continue
            is_mentioned_or_cast = (cid in want_ids) or (nm in want_ids) or (bool(nm) and len(nm) >= 2 and nm in q_blob)
            if lc == 'dormant':
                if not is_mentioned_or_cast:
                    last_loc = str(body.get('last_known_location') or '').strip()[:40]
                    loc_tag = f'·留在{last_loc}' if last_loc else ''
                    dormant_names.append(f'{nm}（{cid}，暂离休眠{loc_tag}，重逢/传信时自动唤醒）')
                    continue
                # Auto-wake dormant character cleanly when mentioned or cast in this chapter!
                scored_chars.append((65, -idx, {'id': cid, **body}))
                continue
            score = 0
            if str(body.get('character_tier') or '').lower() == 'protagonist' or cid == 'char_1':
                score += 100
            if is_mentioned_or_cast:
                score += 60
            if str(body.get('character_tier') or '').lower() == 'core':
                score += 20
            if fa_ch == int(chapter_index):
                score += 40
            if body.get('updated_at_chapter') and int(body['updated_at_chapter']) >= max(1, int(chapter_index) - 3):
                score += 15
            scored_chars.append((score, -idx, {'id': cid, **body}))
        elif kind == 'world':
            lc = str(body.get('lifecycle_status') or 'active').strip().lower()
            if lc == 'retired':
                continue
            score = 0
            ttl = str(body.get('title') or '')
            w_text = ' '.join(str(body.get(k) or '') for k in ('title', 'locations', 'rule', 'resources', 'factions_and_hierarchy', 'world_autonomous_events'))
            if any(kw in ttl for kw in ('地图', '格局', '势力', '职业', '物理', '体系', '境界', '面板', '系统', '规则', '奇物', '阴谋', '暗线', '时钟', '自主事件')):
                score += 35
            if any(loc and loc in w_text for loc in loc_tokens):
                score += 55
            if ttl and ttl in q_blob:
                score += 30
            scored_worlds.append((score, -idx, {'id': cid, **body}))

    scored_chars.sort(key=lambda t: (t[0], t[1]), reverse=True)
    scored_worlds.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return {
        'character_cards': [x[2] for x in scored_chars[:max_chars]],
        'world_cards': [x[2] for x in scored_worlds[:max_worlds]],
        'dead_or_retired_names': dead_or_retired,
        'upcoming_unintroduced': unintroduced,
        'dormant_names': dormant_names,
    }


# ══════════════════════════════════════════════════════════════════════════════
# STEP 4 SUB-STEPS (4A 承接/出场/POV/伏笔统筹 → 4B 单章「章节精简版」与因果拍)
# ══════════════════════════════════════════════════════════════════════════════

SUB4A_DIRECTOR_PROMPT = (
    '你在做【第 4 步·子步骤 4A：单章视角、在场分工与知情边界核对】（为 4B 制作《细纲》锁定硬边界）。\n'
    '请严格依据已确认的本章《章纲》、前章出口状态、相关人物档案与世界公开条件，核对三件事（不改写章纲剧情，不写正文细节）：\n'
    '一、承接与在场名单：核对本章从上章哪项已定结果进入，确认谁真正**在场**（`characters` 只列实际在场人物）及其本章实际剧情作用（`cast_notes`）；仅在**场外**行动或被**提及**/通过消息物件间接影响本章的人物不列入 `characters`，而是在 `cast_notes` 或 `knowledge_boundary` 注明「场外/提及」，绝不把不在场或已退场人物强拉进现场。出场人物按三级控戏：背景人只作环境一句带过不给台词不列入；功能人必须制造真实信息、阻碍或改变主角选择；重要配角带自身私事互动但不得抢走主角本场核心焦点。入场前做删去检验：删掉此人若本场事件与主角选择仍完全成立，则不列入名单；\n'
    '二、视角与人称：锁定本章主视角人物（`pov`）与叙述人称（`narrative_person`）；\n'
    '三、知情边界与信息源（`knowledge_boundary`）：逐一标清主视角人物与在场各方各自知道什么、消息来源是什么、对哪些信息仍处盲区，严守未到揭晓章的隐情红线。\n'
    '返回合法 JSON：{"pov":"视角人物ID","characters":["本章在场人物ID"],"narrative_person":"third_limited 或 third_omniscient 或 first 或 second",'
    '"inherits_from":"承接上章的具体状态","knowledge_boundary":"各方已知、消息来路与盲区说明","cast_notes":{"人物ID":"本章实际作用"}}；'
    '确需在主角离场后安排独立 `***` 副视角余波短场时，附可选 `secondary_pov_beats`（不需要则省略）。'
)

SUB4B_SYNOPSIS_ADDENDUM = (
    '\n【子步骤 4B·单章动态《细纲》（把静态《章纲》翻译成可直接落笔正文的现场动态排演序列）】\n'
    '请读入上方已定本章静态《章纲》、前章出口状态、前文已确认静态事实、具体人物档案（含私事、说话习惯与当前状态）、具体世界地点空间格局与 4A 视角/知情边界，'
    '把章纲里的每件静态大事拆演成**现场动态推进回合**，直接交给第 5 步正文写活。\n'
    '【硬边界：从“静态因果”真正升级到“动态现场排演”，严禁抄长版章纲，严禁汇报腔，严禁硬凑场数】\n'
    '1. **不设固定场数**：整章在一个地点连续演透，就只写 **1 段**从头顺推到底，严禁为了凑数硬拆成“三场”；只有剧情真的换地点、跨时间，或 4A 授权章尾切 `***` 副视角余波时，才自然另起一段。\n'
    '2. **补足动态现场血肉，但绝不写死正文**：每段先落实**现场空间布局与真会用到的关键物件**（`stage_snapshot`，不写无关抒情风景）；把章纲里 1 件静态大事拆成 2–4 个连续动态回合，按在场实况自然写出**具体实操动作**、**语言交锋回合与话锋意图**（有人对峙或商议时写清你来我往的试探、挡回、拒绝、提价或反制，**独处步不硬凑对话**）、**主视角当场心理判断与情绪起落**、**他人在场可观测表现**（严守 POV 边界，绝不偷写他人脑内旁白），以及到收获/代价节点时的**现场验证实感**（铺垫步不硬塞升级）。严禁代写整段逐字台词、修辞散文、无意义 AI 假微动作（端茶/敲桌/瞳孔骤缩）和汇报评语（“营造压迫感”“详写40%”）。\n'
    '3. **每一步动态结束后必须锚定静态改变**：写清这一回合结束后，人物位置、物件、资金、实力、伤势、信息、关系或局面实际定格成了什么（`static_change`），下一步紧接这个新状态继续演；严禁擅自增删章纲已定大事、抢演下章内容或泄露未到揭晓章的隐情。\n'
    '返回合法 JSON：\n'
    '- `title`：章名；\n'
    '- `opening_static_state`：紧接上章结尾的静态起点（本章出场具体人物此刻各自在哪、手里有什么物件/资源/伤势、来意是什么、各自知道与不知道什么）；\n'
    '- `skip_fast`：本章可直接一句略过的无变数赶路或常规过渡数组（无则 `[]`）；\n'
    '- `chapter_script`（1–N 段，按地点/时间/视角自然分段，不凑数）：每段只写纯内容：\n'
    '  · `where_and_when`：具体地点、时间与视角（若为 4A 授权独立 `***` 副视角余波短段，标明 `*** 副视角·具体人物名` 并填 `scene_pov` 与 `scene_pov_mode:"secondary_pov_cut"`）；\n'
    '  · `stage_snapshot`：本段**现场舞台与关键物件实况**（出入口/相对位置、光线气候等现实约束、桌上或手头真会参与动作和阻碍的物件，1–3 句写实，不写风景散文）；\n'
    '  · `skip_before`：进本段前一句略过的无变数赶路或过渡（无则留空）；\n'
    '  · `steps`：按发生先后顺序排列的动态排演数组（整章单场可连续写 4–10 步，多段每段按实际需要写 2–6 步），每项含 4 项：\n'
    '    `{"who":"本步直接行动或开口的在场人物","action_and_dialogue":"具体实操动作 + 语言交锋回合与话锋意图（功能人物按自身利益回应，可拒绝、推诿或提价；独处步只写实操试错不硬凑对话）+ 若涉及能力使用/收获提升/代价负荷则在现场如何验证感受到","pov_mind_and_reactions":"主视角此刻看到的线索、当场心理判断/盘算与情绪起落；其他在场人物只写可被主视角看见/听见的言行神色表现（绝不越界写他人脑内旁白）","static_change":"这一动态回合结束后，人物位置/物件/资金/实力/伤势/信息/关系/局面实际定格成了什么"}`；\n'
    '  · `ending_static_state`：本段结束时各人物位置、持有物、知情变化、关系变动与下一步去向的静态结果；\n'
    '- 交接字段：`knowledge_boundary`、`chapter_hook`（由已成立静态改变自然留出的下章具体未了之事）、`world_cursor_out`（含时间、主角位置、资源/伤势/关系变化与 `summary`，供下章继承）及可选 `new_promises`；\n'
    '- 按需建卡红线（严防卡片爆炸）：一次性过场路人/背景人（小二、守卫、围观群众）现场带过即可，**严禁建卡**；仅当本章按世界沙盘新引入了一位后续多章还会复用的功能配角或新细化关键地点时，才按需附可选 `new_character_cards`（写清 `name`、`role`、`want`、`speech_and_habits`、`knowledge_scope`、`ability_limits`、`ongoing_affairs`）或 `new_world_cards`。'
)


def validate_sub4a_director(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('4A 导演统筹输出必须是 JSON 对象')
    if isinstance(data.get('pov'), dict):
        pov_d = data['pov']
        for pk in ('pov_character', 'character', 'character_id', 'id', 'pov_id', 'name'):
            if _nonempty(pov_d.get(pk)):
                data['pov'] = _nonempty(pov_d[pk])
                if not _nonempty(data.get('knowledge_boundary')) and _nonempty(pov_d.get('pov_boundary') or pov_d.get('boundary')):
                    data['knowledge_boundary'] = _nonempty(pov_d.get('pov_boundary') or pov_d.get('boundary'))
                break
    _promote_first(data, 'pov', ('pov_id', 'pov_character', 'viewpoint', 'main_pov'))
    if not (isinstance(data.get('characters'), list) and data['characters']):
        for alias in ('character_roster', 'roster', 'cast', 'active_characters', 'character_ids', 'participants', 'appearances'):
            cand = data.get(alias)
            if isinstance(cand, list) and cand:
                data['characters'] = cand
                break
    if not _nonempty(data.get('pov')) and isinstance(data.get('characters'), list) and data['characters']:
        first_c = data['characters'][0]
        if isinstance(first_c, dict):
            for ck in ('character_id', 'id', 'card_id', 'name'):
                if _nonempty(first_c.get(ck)):
                    data['pov'] = _nonempty(first_c[ck])
                    break
        elif _nonempty(first_c):
            data['pov'] = _nonempty(first_c)
    if not _nonempty(data.get('pov')) and not (isinstance(data.get('characters'), list) and data['characters']):
        raise ValueError('4A 必须明确本章 pov 或 characters 出场名单')


def compile_sub4a_briefing(payload: dict[str, Any]) -> str:
    """Resolve cast, POV and epistemic boundaries from the approved Chapter Outline (章纲) + real cards."""
    from nw.context.stage_briefings import compile_plan_briefing
    from nw.director_lens import format_4a_pov_plan_block, infer_chapter_pov_plan
    from nw.operational_cards import extract_routing_signals_from_payload
    from nw.outline_refinement import (
        format_previous_chapter_handoff,
        render_chapter_outline_for_fine_script,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        render_static_facts_and_subplots_block,
    )

    ch_idx = int(payload.get('chapter_index') or 1)
    detail = payload.get('current_detailed_chapter') or {}
    reference = payload.get('project_card_reference') or {}
    card = reference.get('card') or reference
    wiz_pref = payload.get('wizard_preferences') if isinstance(payload.get('wizard_preferences'), dict) else {}
    book_person = str(card.get('narrative_person') or card.get('narrative_pov') or wiz_pref.get('narrative_person') or '').strip()
    rs4a = extract_routing_signals_from_payload(payload)
    pov_plan_blk = format_4a_pov_plan_block(infer_chapter_pov_plan(
        detail if isinstance(detail, dict) else {},
        combo_profile=rs4a.get('combo_profile'),
        genre_ids=rs4a.get('genre_ids'),
        book_narrative_person=book_person,
        chapter_index=ch_idx,
        paradigm_id=rs4a.get('paradigm_id', ''),
    ))

    if not isinstance(detail, dict) or not (detail.get('event_progression') or detail.get('event_chain')):
        base_4a = compile_plan_briefing('chapter_card', payload)
        parts_fb: list[str] = [base_4a]
        if intent_fb := render_project_intent_block(payload, include_idea=False):
            parts_fb.insert(0, intent_fb)
        if pov_plan_blk:
            parts_fb.append(pov_plan_blk)
        if op4a_fb := _render_operational_section(
            'step4', '4a', payload, limit=3, compact=False, include_combo_block=False,
            heading='## 本步星月动态操作卡（4A 视角与信息边界）',
        ):
            parts_fb.append(op4a_fb)
        return '\n\n'.join(parts_fb)

    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)

    # 1. Approved Chapter Outline (章纲) + next-chapter boundary + optional active arc brief
    sections.append(render_chapter_outline_for_fine_script(
        detail, chapter_index=ch_idx, lookahead=payload.get('lookahead_chapters') or (),
    ))
    if arc_brief := _nonempty(payload.get('active_arc_brief')):
        sections.append('## 当前单元弧推进位置\n' + arc_brief)

    # 2. Prior chapter real handoff (fixes Ch2+ continuity drop!)
    wc_prose = str(payload.get('world_cursor_prose') or '').strip()
    if not wc_prose and isinstance(payload.get('world_cursor_in'), dict) and payload['world_cursor_in']:
        from nw.fact_ledger import format_world_cursor_prose
        wc_prose = format_world_cursor_prose(payload['world_cursor_in'])
    if prev_blk := format_previous_chapter_handoff(
        payload.get('previous_chapters'),
        world_cursor_prose=wc_prose,
        prev_prose_tail=str(payload.get('previous_prose_tail') or ''),
        current_chapter=ch_idx,
    ):
        sections.append(prev_blk)

    # 3. Real scoped character profiles WITH knowledge_scope, ongoing_affairs & relations (replaces bare ID roster!)
    focus_text = (
        f"{detail.get('entry_state', '')} {detail.get('event_progression', '')} "
        f"{detail.get('subplot_progress', '')} {detail.get('locations', '')} {detail.get('obstacle_and_info_gap', '')}"
    )
    focus_ids = list(detail.get('present_cast_ids') or ())
    if char_blk := render_scoped_characters_for_stage(
        payload.get('character_cards'),
        chapter_index=ch_idx,
        focus_ids=focus_ids,
        focus_text=focus_text,
        include_relations=True,
        max_chars=12,
    ):
        sections.append(char_blk)

    # 4. Scoped public world conditions + confirmed static facts & active subplots (no locked secrets!)
    if world_blk := render_scoped_worlds_for_stage(
        payload.get('world_cards'),
        chapter_index=ch_idx,
        focus_text=focus_text,
        max_worlds=6,
    ):
        sections.append(world_blk)
    if facts_4a := render_static_facts_and_subplots_block(payload, chapter_index=ch_idx, end_chapter=ch_idx):
        sections.append(facts_4a)

    # 5. Guards, locked POV/person, director_lens auto-plan & epistemic reminder
    guard_lines: list[str] = []
    for key, label in (
        ('dead_or_retired_guard', '已退场或离场人物名单（禁止重新出场）'),
        ('upcoming_unintroduced', '尚未到登场章的人物'),
        ('dormant_cast_guard', '异地暂离休眠人物（保留最新状态，涉及重逢或传信时自动唤醒）'),
    ):
        if value := payload.get(key):
            guard_lines.append(f'- {label}：{_format_value(value, 600)}')
    if lock := (payload.get('secret_locks') or {}).get('prompt_block'):
        guard_lines.append(str(lock))
    if book_person:
        guard_lines.append(f'- 本书已选叙述人称与视角：{_format_value(book_person, 260)}')
    elif previous := payload.get('previous_chapters'):
        prev_body = previous[-1].get('body') if isinstance(previous[-1].get('body'), dict) else previous[-1]
        if person := prev_body.get('narrative_person'):
            guard_lines.append(f'- 上章人称：{str(person).strip()}')
    if guard_lines:
        sections.append('## 视角与边界核对清单\n' + '\n'.join(guard_lines))
    if pov_plan_blk:
        sections.append(pov_plan_blk)

    # 6. Step-matched type concepts, platform, combo/genre KB, operational cards & full pinned 4A materials
    if type_concepts := render_project_type_concepts_block(reference, compact=True):
        sections.append(type_concepts)
    if plat4a := _resolve_platform_guidance(payload, 'chapter_card', '4A'):
        sections.append(plat4a)
    if pb4a := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb4a)
    if gkb4a := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb4a)
    if op4a := _render_operational_section(
        'step4', '4a', payload,
        context_text=focus_text,
        limit=3, compact=False, include_combo_block=False,
        heading='## 本步星月动态操作卡（4A 视角、信息流向与配角入场）',
    ):
        sections.append(op4a)
    if ref_lines_4a := _render_reference_block(payload, corpus_limit=0, deconstruct_limit=0):
        sections.append('## 视角与知情边界核心转折资料（零删减）\n' + '\n'.join(ref_lines_4a))
    return '\n\n'.join(sections)


def lookup_volume_book_condition(payload: dict[str, Any], query: dict[str, Any]) -> str:
    raw = (payload.get('book_outline') or {}).get('golden_finger_tree')
    if query.get('field') == 'golden_finger_tree' and isinstance(raw, str):
        return '书纲原定的能力设定：\n' + raw
    if query.get('field') == 'golden_finger_tree.hard_limits_and_risks' and (value := _nonempty(_volume_ability_tree(raw).get('hard_limits_and_risks'))):
        return '书纲原定的使用条件与风险：\n' + value
    return '该书纲栏目没有可供核对的原文。'


def lookup_chapter_world_condition(payload: dict[str, Any], query: dict[str, Any]) -> str:
    """Read one field from a named, in-scope world card without adding events."""
    event = str(query.get('kb_query') or '').strip()
    subject = str(query.get('world_card') or '').strip()
    field = str(query.get('field') or '').strip()
    if not event or not subject or not field:
        return '请指定要核对的事、世界卡及栏目。'
    if field in ('secrets', 'world_secrets', 'hidden_truth'):
        return '该栏目属于作者隐情层，未到揭晓窗口不可在单章查询，请按当场可见表象编排。'
    cards = [
        c for c in payload.get('world_cards') or ()
        if isinstance(c, dict) and str(c.get('visibility') or '').strip().lower() != 'author_only'
    ]
    matched = [c for c in cards if subject in (c.get('id'), c.get('card_id'), c.get('name'), c.get('title'))]
    if not matched:
        matched = [c for c in cards if subject in str(c.get('name') or c.get('title') or '')]
    if len(matched) != 1 or not (value := matched[0].get(field)):
        return '未能确定所指世界卡的该项条件。依已批经过编排，保留未定之处。'
    card = matched[0]
    return (f"关于「{event}」，查得《{card.get('name') or card.get('title') or subject}》{field} 原文：\n"
            + (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
            + '\n据此判断这项行动能否成立，并保留卷纲为它选定的详略。')


def compile_sub4b_briefing(payload: dict[str, Any]) -> str:
    """Compile Step 4B Fine Outline (细纲) briefing with full scoped characters, public worlds, prior handoff & zero spoiler leaks."""
    from nw.arc_engine import chapter_review_source_evidence
    from nw.context.stage_briefings import compile_plan_briefing
    from nw.outline_refinement import (
        filter_promises_for_chapter,
        format_previous_chapter_handoff,
        render_chapter_outline_for_fine_script,
        render_core_selling_point_anchor,
        render_project_intent_block,
        render_scoped_characters_for_stage,
        render_scoped_worlds_for_stage,
        render_static_facts_and_subplots_block,
    )

    ch_idx = int(payload.get('chapter_index') or 1)
    detail = payload.get('current_detailed_chapter') or {}
    if not isinstance(detail, dict) or not (detail.get('event_progression') or detail.get('event_chain')):
        base_4b = compile_plan_briefing('chapter_card', payload)
        parts_fb: list[str] = [base_4b]
        if csp_fb := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
            parts_fb.insert(0, csp_fb)
        if intent_fb := render_project_intent_block(payload, include_idea=False):
            parts_fb.insert(0, intent_fb)
        if op4b_fb := _render_operational_section(
            'step4', '4b', payload, limit=3, compact=False, include_combo_block=True,
            heading='## 本步星月动态操作卡与分场拍法规格（4B 细纲）',
        ):
            parts_fb.append(op4b_fb)
        return '\n\n'.join(parts_fb)

    sections: list[str] = []
    if intent_blk := render_project_intent_block(payload, include_idea=False):
        sections.append(intent_blk)
    if csp_4b := render_core_selling_point_anchor(payload.get('book_outline'), compact=True):
        sections.append(csp_4b)

    # 1. Approved Chapter Outline (章纲) + next-chapter boundary + chapter scale/craft/pattern cues
    sections.append(render_chapter_outline_for_fine_script(
        detail, chapter_index=ch_idx, lookahead=payload.get('lookahead_chapters') or (),
    ))
    meta_4b: list[str] = []
    if wh := _nonempty(payload.get('target_words_hint')):
        meta_4b.append(f'- 本章参考篇幅（不硬凑场数，按事件自然展开）：{wh}')
    if chosen := _nonempty(detail.get('chosen_craft') or payload.get('step3_chosen_craft')):
        meta_4b.append(f'- 卷纲指定本章写法参考：{chosen}')
    if isinstance(rcp := payload.get('recent_chapter_patterns'), list) and rcp:
        meta_4b.append('- 近几章剧情形态（注意节奏与分场形态轮换）：' + '；'.join(_nonempty(x)[:80] for x in rcp[-4:] if _nonempty(x)))
    if meta_4b:
        sections.append('## 本章篇幅标尺与节奏轮换参考\n' + '\n'.join(meta_4b))
    if arc_brief := _nonempty(payload.get('active_arc_brief')):
        sections.append('## 当前单元弧推进位置\n' + arc_brief)

    # 2. Prior chapter real handoff (fixes Ch2+ continuity drop!)
    wc_prose_4b = str(payload.get('world_cursor_prose') or '').strip()
    if not wc_prose_4b and isinstance(payload.get('world_cursor_in'), dict) and payload['world_cursor_in']:
        from nw.fact_ledger import format_world_cursor_prose
        wc_prose_4b = format_world_cursor_prose(payload['world_cursor_in'])
    if prev_blk := format_previous_chapter_handoff(
        payload.get('previous_chapters'),
        world_cursor_prose=wc_prose_4b,
        prev_prose_tail=str(payload.get('previous_prose_tail') or ''),
        current_chapter=ch_idx,
    ):
        sections.append(prev_blk)

    # 3. RESTORE scoped character cards + relations (previously completely dropped in 4B!)
    focus_text = (
        f"{detail.get('entry_state', '')} {detail.get('event_progression', '')} "
        f"{detail.get('subplot_progress', '')} {detail.get('locations', '')} {detail.get('obstacle_and_info_gap', '')}"
    )
    director = payload.get('substep_4a_director') or {}
    focus_ids = list((director.get('characters') if isinstance(director, dict) else None) or detail.get('present_cast_ids') or ())
    if char_blk := render_scoped_characters_for_stage(
        payload.get('character_cards'),
        chapter_index=ch_idx,
        focus_ids=focus_ids,
        focus_text=focus_text,
        include_relations=True,
        max_chars=12,
    ):
        sections.append(char_blk)

    # 4. RESTORE scoped public world rules + chapter-safe visible signs + optional kb_query lookup hint
    if world_blk := render_scoped_worlds_for_stage(
        payload.get('world_cards'),
        chapter_index=ch_idx,
        focus_text=focus_text,
        max_worlds=6,
    ):
        world_blk += (
            '\n- 公开设定原文核对（若需核对某张世界卡的公开字段原文，可先输出单条查询 JSON：'
            '{"kb_query":"要核对的事项","world_card":"卡ID或标题","field":"公开栏目"}；未解锁隐情不可查）'
        )
        sections.append(world_blk)
    if facts_4b := render_static_facts_and_subplots_block(payload, chapter_index=ch_idx, end_chapter=ch_idx):
        sections.append(facts_4b)

    # 5. Chapter-safe active promises & fallback facts (avoid duplicating accepted_facts already rendered above)
    extra_lines: list[str] = []
    if not facts_4b:
        sources = chapter_review_source_evidence(director, detail, [], payload.get('accepted_facts') or [], '', [])
        if facts := sources['recorded_facts']:
            extra_lines.append('### 前文已发生事实')
            extra_lines.extend(f'- {_format_value(row, 240)}' for row in facts[:8])
    safe_promises = filter_promises_for_chapter(payload.get('active_promises'), ch_idx)
    if safe_promises:
        extra_lines.append('### 前文已埋线索与待展开后续（未到期伏笔的结果已隔离防剧透）')
        for pr in safe_promises[:8]:
            line = f"- 「{pr['title'] or pr['id']}」：已埋:{pr['setup'][:110]}"
            if pr.get('payoff'):
                line += f"｜本章可推进/兑现:{pr['payoff'][:100]}"
            if pr.get('due'):
                line += f"（预期窗口:{pr['due']}）"
            extra_lines.append(line)
    if lock := (payload.get('secret_locks') or {}).get('prompt_block'):
        extra_lines.append(str(lock))
    if forecast := payload.get('adopted_forecast_plan'):
        extra_lines.append('- 作者已采纳后续安排：' + _format_value(forecast, 420))
    if extra_lines:
        sections.append('\n'.join(extra_lines))

    # 6. Step-matched type concepts, platform, combo/genre KB, rhythm-adaptive operational cards, diction guard & full 4B materials
    if type_concepts := render_project_type_concepts_block(payload.get('project_card_reference'), compact=True):
        sections.append(type_concepts)
    if plat4b := _resolve_platform_guidance(payload, 'chapter_card', '4B'):
        sections.append(plat4b)
    if pb4b := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb4b)
    if gkb4b := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb4b)
    if op4b := _render_operational_section(
        'step4', '4b', payload,
        context_text=focus_text,
        limit=3, compact=False, include_combo_block=True,
        heading='## 本步星月动态操作卡与单章拍法规格（4B 细纲）',
    ):
        sections.append(op4b)
    if dict_4b := _render_diction_terminology_guard(payload, include_bridges=True):
        sections.append(dict_4b)
    c1_lines: list[str] = []
    if isinstance(c1_atlas := payload.get('channel1_atlas_refs'), list) and c1_atlas:
        for a in c1_atlas[:3]:
            if isinstance(a, dict) and _nonempty(a.get('title')):
                c1_lines.append(
                    f"- 人物分寸参考「{_nonempty(a['title'])}」（{_nonempty(a.get('role'))}｜{_nonempty(a.get('self_tier'))}）："
                    f"对上:{_nonempty(a.get('vs_superior'))[:70]}｜对平:{_nonempty(a.get('vs_peer'))[:70]}｜对下:{_nonempty(a.get('vs_subordinate'))[:70]}"
                )
    if isinstance(c1_atts := payload.get('channel1_attitude_refs'), list) and c1_atts:
        for att in c1_atts[:2]:
            if isinstance(att, dict) and _nonempty(att.get('name')):
                bits_att = [x for x in (
                    f"话锋:{_nonempty(att.get('dialogue_channel'))[:90]}" if _nonempty(att.get('dialogue_channel')) else '',
                    f"举止:{_nonempty(att.get('action_channel'))[:90]}" if _nonempty(att.get('action_channel')) else '',
                ) if x]
                if bits_att:
                    c1_lines.append(f"- 在场态度外化参考「{att['name']}」" + (f"（{att['bound_pair']}）" if att.get('bound_pair') else '') + '：' + '｜'.join(bits_att))
    if c1_lines:
        sections.append('## 在场人物位阶分寸与态度外化参考（按需借用，不脸谱化）\n' + '\n'.join(c1_lines))
    if ref_lines_4b := _render_reference_block(payload, corpus_limit=2, deconstruct_limit=2):
        sections.append('## 分场节拍核心转折资料与拆书参考（零删减）\n' + '\n'.join(ref_lines_4b))
    return '\n\n'.join(sections)


def format_director_for_sub4b(director: dict[str, Any], chapter: dict[str, Any] | None = None) -> str:
    if not isinstance(director, dict) or not director:
        return ''
    lines = ['## 零、子步骤 4A《本章导演统筹、游标与防剧透边界》',
             '4B 依据已确认的本章详纲确定事件结果与人物关系。4A 提供视角、时序和调度；4A 对人物意图的推测，须与详纲的行动和知情范围相符。']
    for k, lbl in (
        ('title', '暂定章名'),
        ('inherits_from', '前情承接'),
        ('world_cursor_in', '本章起始《世界游标》'),
        ('lookahead_note', '邻章前瞻衔接边界（自然接住下章、不抢演下章戏）'),
        ('time_and_span', '时间与跨度'),
        ('location', '场景地点'),
        ('spatial_anchor', '空间氛围与动线'),
        ('pov', '视角人物 (POV)'),
        ('narrative_person', '锁定叙述人称'),
        ('secondary_pov_beats', '4A 已授权副视角短场（独立 *** 分场、严守其知情边界）'),
        ('person_mix_beats', '4A 已授权显式人称切换独立节点（*** 分场、不同段混用）'),
        ('arc_id', '所属阶段/单元弧'),
        ('arc_beat_role', '本章戏位'),
        ('payoff_type', '本章看点/情绪落点类型'),
        ('leverage_note', '本章核心杠杆/奇物动向'),
        ('chapter_rhythm_type', '本章节奏档位（重/中/轻/空章）'),
        ('tension_level', '本章张力等级'),
        ('rhythm_gear_plan', '本场节拍变速曲线'),
        ('chosen_craft', '本章自选写作与镜头手法'),
        ('camera_plan', '本章视角与镜头调度'),
        ('locked_npc_realms', '出场NPC锁定境界与系统口径'),
        ('skip_fast', '一笔带过的无关过渡'),
        ('protagonist_arc_shift', '主角本章主动意图与位移'),
        ('track_focus', '主线/支线节点定位'),
        ('characters', '出场人物 ID'),
        ('transient_l3_cast', '本章临时 L3 角色'),
        ('new_character_cards', '本章新增配角/信息源卡'),
        ('cast_notes', '配角分工'),
        ('arc_beat', '人物变化落点'),
        ('knowledge_boundary', 'POV 知情边界'),
        ('forbidden_spoiler_terms', '本章尚未解锁的底层机密词'),
        ('disclosure_order', '信息逐层释放顺序'),
        ('promise_plan', '伏笔回收与新埋计划'),
        ('scene_splits', '分场安排（空数组表示单场记录，分场剧本写入 chapter_script）'),
    ):
        value = director.get(k)
        if k == 'secondary_pov_beats' and str(director.get('narrative_person') or '').strip().lower() == 'first':
            continue
        if k == 'world_cursor_in' and isinstance(value, dict):
            from nw.fact_ledger import chapter_cursor_excerpt
            value = chapter_cursor_excerpt(value, chapter)
        val = _format_value(value, 480)
        if val:
            lines.append(f'- {lbl}：{val}')
    if isinstance(moods := director.get('character_initial_moods'), dict) and moods:
        lines.append('- 人物入场初始心情：' + '；'.join(f'{k}:{_nonempty(v)[:140]}' for k, v in moods.items() if _nonempty(v)))
    return '\n'.join(lines)


def normalize_chapter_card(data: dict[str, Any]) -> dict[str, Any]:
    """Losslessly normalize Step 4A/4B chapter card dicts so ZERO beats, moods, hooks, or anchors drop."""
    if not isinstance(data, dict):
        return {}
    out = dict(data)
    for cursor_key in ('world_cursor_in', 'world_cursor_out'):
        cursor = out.get(cursor_key)
        if isinstance(cursor, str) and cursor.strip():
            out[cursor_key] = {'summary': cursor.strip()}
    if 'state_delta_summary' in out:
        out['state_delta_summary'] = _chapter_state_changes(out['state_delta_summary'])

    # 1) Title (prefer explicit non-generic title / chapter_title over empty or "第N章")
    raw_ttl = _nonempty(out.get('title'))
    alt_ttl = _nonempty(out.get('chapter_title') or out.get('name'))
    if alt_ttl and (not raw_ttl or re.fullmatch(r'第\d+章', raw_ttl)):
        out['title'] = alt_ttl

    # 2) Extract character_initial_moods, character_goals & cast_notes from rich 4A character objects
    raw_roster = out.get('characters') or out.get('character_roster') or out.get('cast')
    if isinstance(raw_roster, list) and any(isinstance(x, dict) for x in raw_roster):
        moods = dict(out.get('character_initial_moods') or {}) if isinstance(out.get('character_initial_moods'), dict) else {}
        goals = dict(out.get('character_goals') or {}) if isinstance(out.get('character_goals'), dict) else {}
        cast_lines: list[str] = []
        for item in raw_roster:
            if not isinstance(item, dict):
                continue
            cid = _nonempty(item.get('character_id') or item.get('id') or item.get('name'))
            cname = _nonempty(item.get('name') or cid)
            if not cid:
                continue
            im = _flatten_rich_value(item.get('initial_mood') or item.get('mood'), 180)
            if im and cid not in moods and cname not in moods:
                moods[cid] = im
            ig = _flatten_rich_value(item.get('immediate_goal') or item.get('goal') or item.get('leverage_and_stakes'), 220)
            if ig and cid not in goals and cname not in goals:
                goals[cid] = ig
            bits = [x for x in (
                f"入场:{_nonempty(item.get('entry_timing') or item.get('spatial_position'))[:70]}" if _nonempty(item.get('entry_timing') or item.get('spatial_position')) else '',
                f"状态:{_nonempty(item.get('physical_state'))[:80]}" if _nonempty(item.get('physical_state')) else '',
                f"诉求/筹码:{ig[:90]}" if ig else '',
            ) if x]
            if bits:
                cast_lines.append(f'{cname}（' + '；'.join(bits) + '）')
        if moods:
            out['character_initial_moods'] = moods
        if goals:
            out['character_goals'] = goals
        if cast_lines and not _nonempty(out.get('cast_notes')):
            out['cast_notes'] = '；'.join(cast_lines)[:680]

    # 3) Spatiotemporal anchors (4A uses either `spatiotemporal_anchors` or `time_space_positioning`)
    for st_k in ('spatiotemporal_anchors', 'time_space_positioning'):
        sta = out.get(st_k)
        if isinstance(sta, dict):
            if not _nonempty(out.get('location')):
                loc = _flatten_rich_value(sta.get('location') or sta.get('primary_location'), 220)
                if loc:
                    out['location'] = loc
            if not _nonempty(out.get('time_and_span')):
                tm = _flatten_rich_value(sta.get('timeline') or sta.get('time_and_span'), 220)
                if tm:
                    out['time_and_span'] = tm
            if not _nonempty(out.get('spatial_anchor')):
                sp_bits = [
                    _flatten_rich_value(sta.get(k), 180)
                    for k in ('spatial_layout', 'atmosphere', 'environmental_conditions')
                    if sta.get(k)
                ]
                if sp_bits:
                    out['spatial_anchor'] = '；'.join(sp_bits)[:360]

    # 4) POV boundaries & disclosure order
    if isinstance(pov_d := out.get('pov'), dict):
        if not _nonempty(out.get('knowledge_boundary')) and _nonempty(pov_d.get('boundary') or pov_d.get('pov_boundary')):
            out['knowledge_boundary'] = _flatten_rich_value(pov_d.get('boundary') or pov_d.get('pov_boundary'), 300)
        if not _nonempty(out.get('disclosure_order')) and pov_d.get('information_disclosure_sequence'):
            out['disclosure_order'] = _flatten_rich_value(pov_d.get('information_disclosure_sequence'), 320)
    if isinstance(pbr := out.get('pov_boundaries_and_revelation'), dict):
        if not _nonempty(out.get('knowledge_boundary')) and pbr.get('perceptual_limits'):
            out['knowledge_boundary'] = _flatten_rich_value(pbr.get('perceptual_limits'), 300)
        if not _nonempty(out.get('disclosure_order')) and pbr.get('revelation_order'):
            out['disclosure_order'] = _flatten_rich_value(pbr.get('revelation_order'), 320)

    # 5) Continuity & foreshadowing plans
    if opening_ss := _flatten_rich_value(out.get('opening_static_state'), 800):
        out['opening_static_state'] = opening_ss
        if not _nonempty(out.get('inherits_from')):
            out['inherits_from'] = opening_ss
    if isinstance(cm := out.get('continuity_management'), dict) and not _nonempty(out.get('inherits_from')):
        if inh := _flatten_rich_value(cm, 360):
            out['inherits_from'] = inh
    for fp_k in ('foreshadowing_plan', 'foreshadowing_and_scene_planning'):
        if isinstance(fp := out.get(fp_k), dict) and not _nonempty(out.get('promise_plan')):
            if pp := _flatten_rich_value(fp, 420):
                out['promise_plan'] = pp

    # 6) Synopsis / core_event / payoff / hook / cost / leverage nested bridges
    for dst_k, aliases in (
        ('chapter_synopsis', ('chapter_outline', 'synopsis', 'chapter_summary', 'summary', 'story_blueprint')),
        ('chosen_craft', ('technique_applied', 'craft_technique', 'writing_technique', 'lens_technique', 'narrative_method')),
        ('camera_plan', ('camera_schedule', 'viewpoint_plan', 'lens_plan', 'pov_switches')),
        ('locked_npc_realms', ('npc_realms', 'power_locks', 'combat_scale_lock', 'realm_locks')),
        ('chapter_payoff', ('payoff', 'payoff_point', 'core_payoff')),
        ('chapter_hook', ('ending_hook', 'hook')),
        ('obstacle_and_reversal', ('core_obstacle', 'setback_and_reversal', 'conflict_and_turn', 'crisis_and_reversal')),
        ('solo_thinking_and_prep', ('protagonist_solo_space', 'solo_research_and_thinking', 'protagonist_solo_thinking', 'solo_prep_process')),
        ('value_contrast_and_setup_chain', ('value_mirror_contrast', 'setup_and_process_chain', 'value_contrast_plan')),
    ):
        if not _nonempty(out.get(dst_k)):
            for ak in aliases:
                if val := _flatten_rich_value(out.get(ak), 1200 if dst_k == 'chapter_synopsis' else 420):
                    out[dst_k] = val
                    break

    if isinstance(ph := out.get('payoff_and_hook'), dict):
        if not _nonempty(out.get('chapter_payoff')) and ph.get('payoff'):
            out['chapter_payoff'] = _flatten_rich_value(ph.get('payoff'), 360)
        if not _nonempty(out.get('chapter_hook')) and ph.get('hook'):
            out['chapter_hook'] = _flatten_rich_value(ph.get('hook'), 360)
    if isinstance(ht := out.get('hook_and_transition'), dict):
        if not _nonempty(out.get('chapter_hook')) and ht.get('end_hook'):
            out['chapter_hook'] = _flatten_rich_value(ht.get('end_hook'), 360)
        if not _nonempty(out.get('consequence')) and ht.get('next_beat_premise'):
            out['consequence'] = _flatten_rich_value(ht.get('next_beat_premise'), 320)
    if isinstance(plg := out.get('power_level_and_gain'), dict):
        if not _nonempty(out.get('reader_gains')):
            out['reader_gains'] = _flatten_rich_value(plg, 360)
        if not _nonempty(out.get('chapter_payoff')):
            out['chapter_payoff'] = _flatten_rich_value(plg, 360)
    if isinstance(cc := out.get('cost_and_compensation'), dict) and not _nonempty(out.get('key_choice_and_cost')):
        out['key_choice_and_cost'] = _flatten_rich_value(cc, 380)
    if isinstance(cg := out.get('conflict_and_gameplay'), dict):
        if not _nonempty(out.get('key_choice_and_cost')):
            out['key_choice_and_cost'] = _flatten_rich_value(cg, 420)
        if not _nonempty(out.get('core_event')):
            out['core_event'] = _flatten_rich_value(cg, 380)
    if isinstance(gfs := out.get('golden_finger_state'), dict) and not _nonempty(out.get('leverage_note')):
        out['leverage_note'] = _flatten_rich_value(gfs, 380)

    # 7) Convert structured `scene_progression` / `scene_beats` / dict `plot_beats` into BOTH `event_closures` AND string `plot_beats`!
    raw_beats_src = out.get('plot_beats') or out.get('scene_beats') or out.get('scene_progression')
    if not (isinstance(out.get('event_closures'), list) and out['event_closures']) and isinstance(raw_beats_src, list):
        derived_ec: list[dict[str, str]] = []
        for idx, b in enumerate(raw_beats_src[:6], 1):
            if not isinstance(b, dict):
                continue
            ev_name = _nonempty(
                b.get('event') or b.get('name') or b.get('beat_type') or b.get('scene_goal') or b.get('title'),
                f'第{idx}拍',
            )
            row: dict[str, str] = {'event': ev_name[:140]}
            if tr := _nonempty(b.get('track') or b.get('scene_type')):
                row['track'] = tr[:60]
            if cs := _flatten_rich_value(b.get('cause') or b.get('scene_goal'), 220):
                row['cause'] = cs
            if cl := _flatten_rich_value(b.get('clash_and_emotion') or b.get('conflict') or b.get('summary') or b.get('action'), 240):
                row['clash_and_emotion'] = cl
            if ea := _flatten_rich_value(b.get('ending_action') or b.get('outcome') or b.get('action'), 240):
                row['ending_action'] = ea
            if len(row) > 1:
                derived_ec.append(row)
        if derived_ec:
            out['event_closures'] = derived_ec

    if isinstance(raw_beats_src, list) and raw_beats_src:
        str_beats: list[str] = []
        for idx, b in enumerate(raw_beats_src[:8], 1):
            if isinstance(b, str) and b.strip():
                str_beats.append(b.strip())
            elif isinstance(b, dict):
                lbl = _nonempty(b.get('beat_type') or b.get('name') or b.get('title') or b.get('scene_type'), f'第{idx}拍')
                desc = _flatten_rich_value(
                    b.get('summary') or b.get('action') or (
                        {k: b[k] for k in ('scene_goal', 'conflict', 'outcome') if b.get(k)}
                        if any(b.get(k) for k in ('scene_goal', 'conflict', 'outcome'))
                        else b
                    ),
                    240,
                )
                if desc:
                    str_beats.append(f'{lbl}：{desc}')
        if str_beats:
            out['plot_beats'] = str_beats

    # 8) Losslessly normalize `chapter_script` (v5 10-field Director Shooting Script + full legacy alias compat) & `world_cursor_in/out`
    raw_script = out.get('chapter_script') or out.get('scenes') or out.get('scene_script')
    if isinstance(raw_script, list) and raw_script:
        clean_script: list[dict[str, Any]] = []
        for idx, sc in enumerate(raw_script, 1):
            if not isinstance(sc, dict):
                continue
            row_sc = {key: value for key, value in sc.items() if value not in (None, '', [], {})}
            if not row_sc:
                continue
            row_sc['scene_no'] = sc.get('scene_no') or idx
            for fk, aliases in (
                ('narrative_mode', ('speed_mode', 'mode', 'pacing_mode')),
                ('pacing_weight', ('detail_weight', 'weight', 'scene_weight')),
                ('compressed_skip', ('skip_before', 'offscreen_skip')),
                ('state_delta', ('result_delta', 'irreversible_delta')),
                ('bridge_in', ('transition_in', 'time_and_scene_bridge', 'opening_bridge')),
                ('scene_header', ('where_and_when', 'header', 'time_and_location', 'location_and_atmosphere')),
                ('scene_pov', ('pov_char', 'viewpoint_char', 'scene_pov_id')),
                ('scene_pov_mode', ('pov_mode', 'perspective_mode', 'scene_narrative_person')),
                ('scene_craft', ('craft', 'scene_technique', 'writing_craft', 'beat_craft')),
                ('camera_direction', ('camera_notes', 'lens_direction', 'shot_plan')),
                ('cast_alive_state', ('present_and_intent', 'cast_and_intent', 'characters_and_intent', 'present_characters')),
                ('action_and_natural_turn', ('action_and_drama_flow', 'drama_flow', 'events', 'action_flow', 'story_flow', 'plot')),
                ('protagonist_inner_shift', ('inner_shift', 'pov_inner_shift')),
                ('causal_order_note', ('causal_order', 'sensory_causal_order', 'info_disclosure_order')),
                ('turn_lens_and_foreshadow', ('lens_and_foreshadow',)),
                ('rule_in_action', ('world_exposition_slot', 'exposition_slot', 'lore_exposition', 'background_slot')),
                ('key_plot_actions', ('key_actions', 'plot_actions')),
                ('concrete_anchors', ('scene_anchors', 'sensory_anchors', 'anchors')),
                ('focus_and_omission', ('pacing_and_skip_notes', 'pacing_notes', 'rhythm_and_skip', 'skip_notes')),
                ('dialogue_filter_result', ('dialogue_filter', 'dialogue_pruning')),
                ('dialogue_register_and_subtext', ('dialogue_subtext_anchors', 'dialogue_anchors', 'subtext', 'dialogue_focus', 'key_dialogues')),
                ('exit_momentum', ('ending_static_state', 'scene_exit_state', 'exit_state', 'ending_state', 'aftermath')),
            ):
                val = sc.get(fk)
                if val in (None, '', [], {}):
                    for ak in aliases:
                        if sc.get(ak) not in (None, '', [], {}):
                            val = sc[ak]
                            break
                if val not in (None, '', [], {}):
                    if fk in ('concrete_anchors', 'key_plot_actions') and isinstance(val, list):
                        row_sc[fk] = [str(x).strip() for x in val if str(x or '').strip()]
                    elif isinstance(val, str):
                        row_sc[fk] = val.strip()
                    else:
                        row_sc[fk] = _nonempty(val)
                    if fk == 'scene_pov_mode' and row_sc.get(fk):
                        from nw.director_lens import normalize_scene_pov_mode
                        row_sc[fk] = normalize_scene_pov_mode(row_sc[fk])
            if stg_snap := _flatten_rich_value(sc.get('stage_snapshot') or sc.get('stage_and_props') or sc.get('scene_stage'), 520):
                row_sc['stage_snapshot'] = stg_snap
            # Preserve direct-to-prose dynamic `steps` (4B dynamic rehearsal + backward-compat legacy keys) without truncation!
            raw_steps = sc.get('steps') or sc.get('sequence')
            if isinstance(raw_steps, list):
                clean_steps: list[dict[str, str]] = []
                for st in raw_steps[:16]:
                    if isinstance(st, dict):
                        st_row: dict[str, str] = {}
                        if who_v := _flatten_rich_value(st.get('who'), 200):
                            st_row['who'] = who_v
                        if ww := _flatten_rich_value(st.get('who_and_where') or st.get('where_and_who') or st.get('actors_and_place'), 220):
                            st_row['who_and_where'] = ww
                        if ad := _flatten_rich_value(st.get('action_and_dialogue') or st.get('actions_and_dialogue_turns'), 900):
                            st_row['action_and_dialogue'] = ad
                        if ar := _flatten_rich_value(st.get('action_and_response') or st.get('action') or st.get('what_happens'), 700):
                            st_row['action_and_response'] = ar
                        if pm := _flatten_rich_value(st.get('pov_mind_and_reactions') or st.get('pov_thoughts_and_others_behavior') or st.get('inner_and_reactions'), 600):
                            st_row['pov_mind_and_reactions'] = pm
                        if sc_chg := _flatten_rich_value(st.get('static_change') or st.get('after_state') or st.get('outcome'), 420):
                            st_row['static_change'] = sc_chg
                        if st_row:
                            clean_steps.append(st_row)
                    elif isinstance(st, str) and st.strip():
                        clean_steps.append({'action_and_response': st.strip()[:700]})
                if clean_steps:
                    row_sc['steps'] = clean_steps
                    if not row_sc.get('action_and_natural_turn'):
                        row_sc['action_and_natural_turn'] = '；'.join(
                            (f"【{s.get('who') or s.get('who_and_where')}】" if (s.get('who') or s.get('who_and_where')) else '')
                            + (s.get('action_and_dialogue') or s.get('action_and_response') or '')
                            + (f"（心理与表现：{s['pov_mind_and_reactions']}）" if s.get('pov_mind_and_reactions') else '')
                            + (f" → 静态改变：{s['static_change']}" if s.get('static_change') else '')
                            for s in clean_steps
                        )
            if end_ss := _flatten_rich_value(sc.get('ending_static_state'), 600):
                row_sc['ending_static_state'] = end_ss
                if not row_sc.get('exit_momentum'):
                    row_sc['exit_momentum'] = end_ss
            # Preserve structured `scene_beats` (legacy 细纲节拍数组) and synthesize `action_and_natural_turn` if omitted.
            raw_sb = sc.get('scene_beats') or sc.get('beats')
            if isinstance(raw_sb, list):
                clean_sb = [_flatten_rich_value(b, 320) for b in raw_sb[:8] if _flatten_rich_value(b, 320)]
                if clean_sb:
                    row_sc['scene_beats'] = clean_sb
                    if not row_sc.get('action_and_natural_turn'):
                        row_sc['action_and_natural_turn'] = ' → '.join(clean_sb)
            # Strip legacy injected live-camera choreography fields so saved 细纲 never overreaches into Step 5 prose.
            for cam_key in ('camera_sequence', 'passage_25_ops', 'step4c_editorial_contract', 'risk_continuity_level'):
                row_sc.pop(cam_key, None)
            if len(row_sc) > 1:
                clean_script.append(row_sc)
        out['chapter_script'] = clean_script

    if isinstance(fst := out.get('forbidden_spoiler_terms'), list):
        out['forbidden_spoiler_terms'] = [str(x).strip() for x in fst if str(x or '').strip()]

    # Synthesize chapter_synopsis from core_event + plot_beats if still absent
    if not out.get('chapter_script') and not _nonempty(out.get('chapter_synopsis')):
        syn_bits = [
            _nonempty(out.get('core_event')),
            '；'.join(out['plot_beats']) if isinstance(out.get('plot_beats'), list) else '',
        ]
        syn_txt = '。'.join(s for s in syn_bits if s)
        if syn_txt:
            out['chapter_synopsis'] = syn_txt[:1200]

    return out


def merge_chapter_card_substeps(sub4a: dict[str, Any], sub4b: dict[str, Any]) -> dict[str, Any]:
    norm_4a = normalize_chapter_card(sub4a)
    norm_4b = normalize_chapter_card(sub4b)
    merged = dict(norm_4a)
    for k, v in norm_4b.items():
        if v not in (None, '', [], {}):
            # Never overwrite a real non-generic title with a placeholder "第N章"
            if k == 'title' and re.fullmatch(r'第\d+章', str(v).strip()) and _nonempty(merged.get('title')):
                continue
            merged[k] = v
    # Preserve 4A's authoritative director boundaries if 4B omitted them
    for keep_k in (
        'pov', 'secondary_pov_beats', 'person_mix_beats', 'narrative_person', 'arc_id', 'arc_beat_role', 'payoff_type', 'leverage_note',
        'chapter_rhythm_type', 'tension_level', 'rhythm_gear_plan', 'chosen_craft', 'camera_plan',
        'locked_npc_realms', 'skip_fast', 'protagonist_arc_shift',
        'track_focus', 'pruned_non_essentials', 'characters', 'opening_static_state', 'inherits_from', 'time_and_span', 'location',
        'spatial_anchor', 'knowledge_boundary', 'disclosure_order', 'cast_notes', 'character_goals', 'promise_plan',
        'character_initial_moods', 'scene_attitude_plan', 'new_world_cards', 'new_character_cards', 'new_promises',
        'world_cursor_in', 'lookahead_note', 'forbidden_spoiler_terms', 'transient_l3_cast',
        'chapter_causal_spine', 'zoom_mode', 'state_delta_summary', 'cast_stakes_and_cognition', 'cast_stakes_and_hierarchy',
    ):
        if not merged.get(keep_k) and norm_4a.get(keep_k):
            merged[keep_k] = norm_4a[keep_k]
    # Union forbidden_spoiler_terms from 4A and 4B so spoilers never drop
    if norm_4a.get('forbidden_spoiler_terms') and norm_4b.get('forbidden_spoiler_terms'):
        merged['forbidden_spoiler_terms'] = list(dict.fromkeys(
            list(norm_4a['forbidden_spoiler_terms']) + list(norm_4b['forbidden_spoiler_terms'])
        ))
    # Keep 4A's scene_splits decision (default empty single scene) unless 4B explicitly provided >1 splits
    if 'scene_splits' not in sub4b and 'scene_splits' in sub4a:
        merged['scene_splits'] = sub4a['scene_splits']
    return normalize_chapter_card(merged)


# ══════════════════════════════════════════════════════════════════════════════
# STEP 5 SUB-STEP 5A (板块127 场景设计转译导演单 → 交给 5B 全规则正文落笔)
# ══════════════════════════════════════════════════════════════════════════════

SUB5A_TRANSLATE_PROMPT = (
    '你是小说事件节奏与转场统筹导演，正在执行【第5步·子步骤5A：事件推进步幅、自然留白与人物交锋梳理（仅在旧章节卡未提供 `chapter_script` 时启用）】。\n'
    '你的任务是把本场章节卡的剧情与出场人物（含各自身份地位与生活前置），结合距离控制、动作审美、场景结构、对话技术与设计转译原则，'
    '梳理成一份精炼、重活人画面与真实冲突、省去多余废动作的【事件节奏与转场调度单】（避免写成三维房间坐标表或字数配额表）。\n'
    '核心原则（软性适配所有题材）：\n'
    '1. 【自然画面感与干净推进】\n'
    '   - 景物与地点自然服务于人物当下的感官和氛围，不反复堆砌无用地形修饰，也不给每句对白硬配机械微动作；\n'
    '   - 紧盯人物在真实处境中的推进、遇人、试探、交锋与结果；允许长事件按剧情呼吸自然展开，无关赶路与重复琐事干净留白略过。\n'
    '2. 【活在人物里面去经历，写出活人语流与温度】贴着主角感官、念头与当下目的推进，自然交替「他/她」与承前省主语，避免句句复读主角全名；把对手/配角的独特人性、生活前置与城府手段演进有来有往的台面拉扯里。\n'
    '3. 【动作直白有力（法 18）】按「状态条件 → 意图判断 → 直接出手 → 干脆结果」推进，只挑一两个主角注意到并真正影响动作或判断的局部细节（省去反复摸物、生硬微秒计时与注水慢动作）；守住主角戏内的 POV 知情边界与题材纯洁度。\n'
    '4. 高度凝练（总字数约 320–560 字，不替 5B 写正文段落），只输出一个合法 JSON 对象：\n'
    '{\n'
    '  "narrative_person_and_lens": "人称、活人语流与视角切换说明（含是否安排简短他方切场）（<=85字）",\n'
    '  "protagonist_arc_shift": "主角本场做了什么大事 → 拿到什么收获/提升 → 下一步要去做什么（<=110字）",\n'
    '  "rhythm_gear_plan": "事件推进与张弛节奏（如：硬仗结算 → 跳时间休整盘点提升 → 切场开新事）（<=110字）",\n'
    '  "camera_and_scene_plan": "全章核心地点精简切换路线（只写地点与事件用途，少堆墙壁地形细节）（<=110字）",\n'
    '  "scene_focus": "一句话锁定本章最抓人的核心事件与爽感落点（<=85字）",\n'
    '  "hard_cut_transitions": "哪些过程直接跳过/跨时间转场，哪些地方用“极简地点定场直入大事”干脆切场（<=120字）",\n'
    '  "compression_and_bans": "省去无用布景修饰、慢动作僵持、反复查物、抠手脚微距、全名复读与旁观解说（<=105字）",\n'
    '  "info_layer_plan": "本章高价值新信息、收获提升与后续悬念如何随事件自然落袋（<=85字）",\n'
    '  "beat_translations": [\n'
    '    {\n'
    '      "beat": "本段要干完的实质事件名（<=50字）",\n'
    '      "camera_shot": "极简地点定场（一句话点明在何处与核心对立，不堆砌环境布景）（<=70字）",\n'
    '      "cause_and_stance": "主角此刻要办什么事 + 对方带着什么身份与生活前置入局（<=90字）",\n'
    '      "causal_trigger_and_mind": "视角人物亲身触动、机锋盘算与果断抉择（非旁观总结）（<=90字）",\n'
    '      "observable_craft": "硬碰硬交锋/实干动作与干脆直接结果 + 跳过哪些无用过程（<=100字）",\n'
    '      "ending_action_and_thought": "本事件结算结果、收获提升或利落切场转机（<=95字）",\n'
    '      "weight_and_pacing": "详略重心与时间跨度（<=40字）"\n'
    '    }\n'
    '  ],\n'
    '  "chapter_close_landing": "章尾落在事件落定后的收获/下一步行动或切场新风暴（自然有力、不旁白总结）（<=85字）"\n'
    '}'
)


def load_block127_conversion_rules(workspace: Path, *, test_mode: bool = False) -> list[dict[str, str]]:
    """Load core spatial/camera/action/dialogue craft rules (`115.1`, `119.7`, `156.2`, `156.5`, `板块46`, `127.8/127.9`)."""
    from nw.step_materials_reader import retrieve_step_materials
    try:
        items = retrieve_step_materials(
            workspace,
            'draft_chapter',
            '115.4 空间转换规则 156.5 动作审美 板块46 场景内部因果链 127.14 节奏控制',
            limit=4,
            max_chars=220,
            test_mode=test_mode,
            purify=True, for_author=True,
        )
        cam_items = retrieve_step_materials(
            workspace,
            'draft_chapter',
            '119.7 读者与角色的距离控制 121.8 配角对话风格区分 121.23 配角的标志性特征 156.1 用词审美',
            functional_hint='对白与潜台词',
            limit=3,
            max_chars=220,
            test_mode=test_mode,
            purify=True, for_author=True,
        )
        dlg_items = retrieve_step_materials(
            workspace,
            'draft_chapter',
            '板块57 潜台词设计 对话关系信息 121.12 配角与配角的对话功能',
            functional_hint='对白与潜台词',
            limit=2,
            max_chars=220,
            test_mode=test_mode,
            purify=True, for_author=True,
        )
        conv: list[dict[str, str]] = []
        seen: set[str] = set()
        for group, cap in ((items, 3), (cam_items, 5), (dlg_items, 6)):
            for ci in group:
                k = str(ci.get('key') or '')
                if k and k not in seen:
                    conv.append(ci)
                    seen.add(k)
                if len(conv) >= cap:
                    break
        return conv
    except Exception:
        return []


def build_sub5a_translation_messages(
    writer_user_briefing: str,
    workspace: Path,
    *,
    test_mode: bool = False,
) -> list[dict[str, str]]:
    conv_rules = load_block127_conversion_rules(workspace, test_mode=test_mode)
    rule_block = ''
    if conv_rules:
        lines = ['【本子步骤专属依据 · 板块127 设计到正文转译法则】']
        for it in conv_rules:
            lines.append(f"- 【{it.get('key', '')}】{it.get('excerpt', '')}")
        rule_block = '\n'.join(lines) + '\n\n'
    # Trim the prose-last excerpt section (Section 6) from 5A input so 5A focuses purely on translating plot/cards/attitudes!
    trimmed_brief = re.split(r'\n## 六、', writer_user_briefing, maxsplit=1)[0].strip()
    # Pin the track-specific Combo Playbook block (POV / camera / scene / transition DNA) right below the camera/127
    # craft rules so 5A ALWAYS sees this exact novel genre's staging rules even when Sections 1-3 are long!
    pb_pin = ''
    pb_m = re.search(r'(【本产品专属风味与看点落点[\s\S]*?)(?=\n- 本书语感基座：|\n- 本场精选|\n## |\Z)', trimmed_brief)
    if pb_m:
        pb_pin = pb_m.group(1).strip()[:1400] + '\n\n'
    return [
        {'role': 'system', 'content': SUB5A_TRANSLATE_PROMPT},
        {'role': 'user', 'content': rule_block + pb_pin + trimmed_brief[:9000]},
    ]


def parse_sub5a_translation_plan(raw_text: str) -> dict[str, Any] | None:
    parsed = _extract_balanced_json_object(raw_text)
    if not isinstance(parsed, dict):
        return None
    beats = (
        parsed.get('beat_translations')
        or parsed.get('beats')
        or parsed.get('scene_beats')
        or parsed.get('beat_plan')
        or parsed.get('translations')
        or parsed.get('stage_beats')
        or parsed.get('scenes')
    )
    clean_beats = []
    if isinstance(beats, list):
        for b in beats[:6]:
            if isinstance(b, str) and b.strip():
                clean_beats.append({'beat': b.strip()[:120]})
                continue
            if not isinstance(b, dict):
                continue
            row = {
                'beat': _flatten_rich_value(b.get('beat') or b.get('title') or b.get('name') or b.get('stage'), 90),
                'camera_shot': _flatten_rich_value(b.get('camera_shot') or b.get('shot') or b.get('location') or b.get('setting'), 130),
                'cause_and_stance': _flatten_rich_value(b.get('cause_and_stance') or b.get('stance') or b.get('motivation') or b.get('setup'), 140),
                'causal_trigger_and_mind': _flatten_rich_value(b.get('causal_trigger_and_mind') or b.get('trigger') or b.get('inner_turn'), 140),
                'observable_craft': _flatten_rich_value(b.get('observable_craft') or b.get('action') or b.get('craft') or b.get('clash'), 150),
                'ending_action_and_thought': _flatten_rich_value(b.get('ending_action_and_thought') or b.get('ending') or b.get('outcome') or b.get('result') or b.get('transition'), 150),
                'weight_and_pacing': _flatten_rich_value(b.get('weight_and_pacing') or b.get('pacing') or b.get('weight'), 60),
            }
            if any(row.values()):
                clean_beats.append(row)
    top = {
        'narrative_person_and_lens': _flatten_rich_value(parsed.get('narrative_person_and_lens') or parsed.get('lens'), 140),
        'protagonist_arc_shift': _flatten_rich_value(parsed.get('protagonist_arc_shift') or parsed.get('arc_shift'), 180),
        'rhythm_gear_plan': _flatten_rich_value(parsed.get('rhythm_gear_plan') or parsed.get('rhythm'), 180),
        'camera_and_scene_plan': _flatten_rich_value(parsed.get('camera_and_scene_plan') or parsed.get('camera_plan'), 200),
        'scene_focus': _flatten_rich_value(parsed.get('scene_focus') or parsed.get('focus'), 120),
        'hard_cut_transitions': _flatten_rich_value(parsed.get('hard_cut_transitions') or parsed.get('transitions'), 170),
        'compression_and_bans': _flatten_rich_value(parsed.get('compression_and_bans') or parsed.get('pruning'), 160),
        'info_layer_plan': _flatten_rich_value(parsed.get('info_layer_plan') or parsed.get('info_plan'), 150),
        'beat_translations': clean_beats,
        'chapter_close_landing': _flatten_rich_value(parsed.get('chapter_close_landing') or parsed.get('ending_hook') or parsed.get('chapter_hook'), 130),
    }
    if not clean_beats and not any(v for k, v in top.items() if k != 'beat_translations'):
        return None
    return top


def format_translation_plan_for_writer(plan: dict[str, Any] | None) -> str:
    if not isinstance(plan, dict) or (not plan.get('beat_translations') and not plan.get('scene_focus') and not plan.get('rhythm_gear_plan')):
        return ''
    lines = ['## 附、子步骤 5A 事件节奏、过程精缩与转场调度单（重事件推进与收获提升，无阻力准备半句带过，地点两三笔点到即止）']
    if plan.get('narrative_person_and_lens'):
        lines.append(f"- 视角代入与亲历感：{plan['narrative_person_and_lens']}")
    if plan.get('protagonist_arc_shift'):
        lines.append(f"- 主角本场事件链与收获去向：{plan['protagonist_arc_shift']}")
    if plan.get('rhythm_gear_plan'):
        lines.append(f"- 全章事件张弛与跨时节奏：{plan['rhythm_gear_plan']}")
    if plan.get('camera_and_scene_plan'):
        lines.append(f"- 全章地点切换脉络（点到即止，忌堆布景）：{plan['camera_and_scene_plan']}")
    if plan.get('scene_focus'):
        lines.append(f"- 本场核心事件与看点落点：{plan['scene_focus']}")
    if plan.get('hard_cut_transitions'):
        lines.append(f"- 场景衔接与自然转场（含时间精缩与地点直切）：{plan['hard_cut_transitions']}")
    if plan.get('compression_and_bans'):
        lines.append(f"- 废片裁剪提醒：{plan['compression_and_bans']}")
    if plan.get('info_layer_plan'):
        lines.append(f"- 信息与收获落袋节奏：{plan['info_layer_plan']}")
    for idx, b in enumerate(plan['beat_translations'], 1):
        lines.append(f"- 第 {idx} 场/拍｜{b.get('beat') or f'事件拍{idx}'}")
        if b.get('camera_shot'):
            lines.append(f"  · 地点定场与事件切口（一两笔即可）：{b['camera_shot']}")
        if b.get('cause_and_stance'):
            lines.append(f"  · 主角当下目的与对手生活前置：{b['cause_and_stance']}")
        if b.get('causal_trigger_and_mind'):
            lines.append(f"  · 人物亲历触动与抉择：{b['causal_trigger_and_mind']}")
        if b.get('observable_craft'):
            lines.append(f"  · 核心交锋与直白动作结果：{b['observable_craft']}")
        if b.get('ending_action_and_thought'):
            lines.append(f"  · 本拍结算、收获或切场转机：{b['ending_action_and_thought']}")
        if b.get('weight_and_pacing'):
            lines.append(f"  · 详略与时间跨度：{b['weight_and_pacing']}")
    if plan.get('chapter_close_landing'):
        lines.append(f"- 章尾落点与钩子：{plan['chapter_close_landing']}")
    return '\n'.join(lines)
