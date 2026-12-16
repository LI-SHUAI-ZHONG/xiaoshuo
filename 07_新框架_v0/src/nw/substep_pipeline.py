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
    '你在做【第 1 步·子步骤 1A：立项契约与全书骨架锚定】。\n'
    '请承接作者构想、已选方向与本流派组合的底层概念参考，按以下先后顺序把整本书的头、身、尾定清，供 1B 展开成完整故事书纲：\n'
    '一、核心问题与开篇因果链：先定全书总问题、读者长期期待（`reader_promise`）与具体核心卖点（`core_selling_point`——说明主角切身处境、凭什么破局、眼前的实在赌注），再交代为什么主角不能轻易绕开（`no_easy_exit`），以及前 30 章如何由小及大层层放大局面（`first_30_payoff_ladder`：按星月法 01/05/07 写清三级因果桥——眼前一桩破坏日常的具体麻烦如何逼出周围人际/行业试探，上一级结果又如何直接撞出外部秩序介入，不留凭空跳级断层）。\n'
    '二、流派组合与推进主轴：明确全书主要推进重心（`story_drive_mode`：剧情推进 `plot_driven`、情绪成长 `emotion_driven`、感情拉扯 `romance_driven`、谜题推演 `mystery_rule_driven` 或生活经营 `slice_living_driven`）与结局基调（`ending_tone`：HE / BE / OE，有明确感情副线时写 `dual_climax_plan`）；在 `combo_design_blueprint` 与 `genre_fusion_plan` 中说清主类型如何立世界秩序、副类型如何提供变量、流派机制如何持续驱动选择。\n'
    '三、主角起点、优势与成本链：在大世界格局（`world_factions_and_stakes`）里落定主角的安身生活起点（`protagonist_daily_life_base`）、想要什么（`protagonist_want`）和起步性格成长基因（`protagonist_payoff_dna`——起初能做什么、还做不到什么、什么经历会改变他）；若有特殊能力或奇物（`golden_finger`），写清它凭主角什么经验起效、受什么条件或代价制约、解决眼前问题后如何自然引出更大的局面，以及契合本流派组合的自然登场时机（无则留空）。\n'
    '四、全书阻力、长线悬念与终局回应：写清总冲突方向（`core_conflict_direction`）、主要阻力为何站在自身立场上挡住主角（`antagonist_force_direction`），以及贯穿全书的核心悬念与实用载体（`core_mystery_and_symbol`：`{"surface_mystery":"开篇表层疑问","hidden_truth":"底层真相与终局如何回应开篇期待","core_plot_items":"开篇即有实在用途、中后期随境遇深入显现新分量的载体；无则留空"}`）。\n'
    '五、交接简案：写一段 150–260 字的中文《立项契约简案》（`contract_summary`），交由 1B 落成完整书纲。\n'
    '输出一个合法 JSON 对象，字段：title、core_selling_point、reader_promise、no_easy_exit、first_30_payoff_ladder、'
    'story_drive_mode、ending_tone、dual_climax_plan、'
    'combo_design_blueprint、genre_fusion_plan、'
    'world_factions_and_stakes、protagonist_daily_life_base、'
    'core_mystery_and_symbol、protagonist_want、protagonist_payoff_dna、core_conflict_direction、antagonist_force_direction、'
    'golden_finger、contract_summary。'
)

SUB1B_OUTLINE_ADDENDUM = (
    '\n【子步骤 1B·全书故事书纲与分卷覆盖路线】承接 1A 已定契约（含 `protagonist_daily_life_base` 主角日常生活底座）与本流派组合及篇幅概念参考，按“全书总脉 → 开篇放大 → 分卷因果责任 → 终局回应开篇 → 第 2 步建卡清单”的顺序交付有头有尾的完整书纲：\n'
    '1. 开篇承诺与钩子（`opening_arc_promise`、`opening_hook`）：顺着本流派组合的原生看点落笔，交代开篇第一件能让读者直接看见卖点的具体事，以及如何由小及大把主角推入主线。\n'
    '2. 世界棋盘与长线动力（`power_and_world_scale`、`macro_events_and_schemes`、`golden_finger_tree`）：写清影响主角选择的地域组织、行业分工、运行规则与资源流向；记录主角视线外持续运转的外部局势；若有特殊能力/奇物，写清初态、自然发现契机、早期实效、使用限制与中后期演化。\n'
    '3. 分卷路线与因果交接（`volume_roadmap` 数组，卷数与单卷跨度贴合全书总字数档位）：每卷按星月法 07 顺序写清 `volume_index`、`title`、`chapter_span`、`map_and_tier`（本卷舞台与阶段）、`opening_deadlock`（本卷进入死结，后卷须明确标出由上卷哪笔不可逆后果直接逼出）、`protagonist_journey`（主角去了哪里、主动办了哪几件改变命运的大事、经历怎样的试错/奇遇/成长，处境与心境如何变化）、`core_conflict`（挡在面前迫使他改变做法的具体人或事）与 `volume_climax`（本卷抵达的不可逆结果，以及它如何直接长出下一卷的起点新局或隐患），确保卷与卷首尾紧扣、全书主线节点与结局回应都有明确卷级落点。\n'
    '4. 支线与故事书纲正文（`sub_arcs`、`text`、`ending_direction`）：规划与主线交汇或映照人物生活的支线；`text`（约 1,000–2,000 字）用连贯故事叙述写出大世界完整、人物各有生活与牵挂、主角从起点到终局的完整人生经历、关键抉择、代价与结局怎样回应开篇期待，定好主要人物姓名与身份。\n'
    '5. 第 2 步建卡交接清单（`world_and_cast_needs`）：列出本卷需要建立的世界活规则、主要舞台，以及已定名核心人物清单和初登场阶段（`appear_stage`，如“卷一开篇 / 卷一中段 / 卷二”，不抢写具体章号），供第 2 步沿用人名零遗漏。'
)

SUB1B_OUTLINE_SYSTEM_PROMPT = (
    '你是小说总编，正在完成【第 1 步·子步骤 1B：全书故事书纲交付】。\n'
    '输出一个完整合法的 JSON 对象（包含 title、text、volume_roadmap、world_and_cast_needs、opening_arc_promise、'
    'opening_hook、power_and_world_scale、macro_events_and_schemes、golden_finger_tree、sub_arcs、ending_direction 等字段；'
    '单卷短篇可附 single_volume=true）。'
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


def compile_sub1a_briefing(payload: dict[str, Any]) -> str:
    sections: list[str] = []
    brief = payload.get('brief') if isinstance(payload.get('brief'), dict) else {}
    s1 = ['## 一、立项核心与已选方向（子步骤 1A：先锚定题材契约与核心卖点）']
    if txt := _nonempty(brief.get('text')):
        s1.append(f'- 本书构想：{txt[:1200]}')
    if cons := _nonempty(brief.get('constraints')):
        s1.append(f'- 作者硬约束：{cons[:600]}')
    if ad := _nonempty(payload.get('approved_direction')):
        s1.append(f'- 作者已确认方向原文：\n{ad[:1400]}')
    sections.append('\n'.join(s1))

    if plat := _resolve_platform_guidance(payload, 'book_outline', '1A'):
        sections.append(plat)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if proj := format_project_card_prose(payload.get('project_card_reference')):
        sections.append('## 二、本书项目卡与类型概念知识\n' + proj)
    if cs := _render_craft_packet(payload.get('craft_specs_summary')):
        sections.append('## 三、四维创作基座总览\n' + cs)
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append('## 四、本子步骤专属参考资料（题材承诺与多类型张力）\n' + '\n'.join(ref_lines))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig1 = extract_routing_signals_from_payload(payload)
    if op_block := render_operational_cards_block(
        'step1',
        substep='1a',
        context_text=' '.join(sections)[:1200],
        limit=3,
        heading='## 五、星月式开篇与主线操作卡（按题材与立项动态选用）',
        genre_ids=_sig1['genre_ids'],
        tropes=_sig1['tropes'],
        combo_profile=_sig1['combo_profile'],
        paradigm_id=_sig1['paradigm_id'],
        rhythm_hint='开篇 ' + _sig1['rhythm_hint'],
        explicit_choice=_sig1['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(op_block)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _gs1, _ = render_genre_skill_block(
            'step1', combo_profile=_sig1['combo_profile'], genre_ids=_sig1['genre_ids'],
            paradigm_id=_sig1['paradigm_id'], brief_text=str(payload.get('idea') or ''), compact=True,
        )
        if _gs1:
            sections.append(_gs1)
    return '\n\n'.join(sections)


def format_contract_for_sub1b(contract: dict[str, Any], payload: dict[str, Any] | None = None) -> str:
    if not isinstance(contract, dict) or not contract:
        return ''
    lines = ['## 零、子步骤 1A 已锁定《题材契约与核心卖点》（1B 须据此转译成完整全书故事书纲）']
    for k, lbl in (
        ('title', '暂定书名'),
        ('core_selling_point', '核心卖点'),
        ('reader_promise', '读者承诺'),
        ('no_easy_exit', '核心两难死结（防逃逸）'),
        ('first_30_payoff_ladder', '前30章三拍兑现阶梯'),
        ('story_drive_mode', '全书推进主轴'),
        ('ending_tone', '全书结局基调（HE/BE/OE）'),
        ('dual_climax_plan', '主线与感情线高潮排布'),
        ('combo_design_blueprint', '本书专属组合融合蓝图'),
        ('genre_fusion_plan', '多类型张力融合'),
        ('world_factions_and_stakes', '大世界多方势力与资源格局'),
        ('protagonist_daily_life_base', '主角安身生活起点'),
        ('core_mystery_and_symbol', '全书核心悬念与象征物'),
        ('protagonist_want', '主角核心执念'),
        ('protagonist_payoff_dna', '主角亮点与性格绑定爽感基因'),
        ('core_conflict_direction', '总冲突方向'),
        ('antagonist_force_direction', '主要对手、阻力与反派图谋种子'),
        ('golden_finger', '特殊能力/金手指与硬代价'),
        ('contract_summary', '立项契约简案'),
    ):
        if val := _nonempty(contract.get(k)):
            lines.append(f'- {lbl}：{val[:420]}')
    if plat1b := _resolve_platform_guidance(payload, 'book_outline', '1B'):
        lines.append('\n' + plat1b)
    if isinstance(payload, dict):
        if pb1b := _nonempty(payload.get('combo_playbook_guidance')):
            lines.append('\n' + pb1b)
        if gkb1b := _nonempty(payload.get('genre_kb_guidance')):
            lines.append('\n' + gkb1b)
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig1b = extract_routing_signals_from_payload(payload or {})
    _has_fusion = bool(_nonempty(contract.get('genre_fusion_plan')) or _nonempty(contract.get('combo_design_blueprint')))
    _b1_limit = 2 if _has_fusion else 1
    if _op1b := render_operational_cards_block(
        'step1',
        substep='1b',
        context_text=('书纲 交接 建卡清单 ' + ('多类型 融合 主次边界 ' if _has_fusion else '') + _nonempty(contract.get('genre_fusion_plan'))),
        limit=_b1_limit,
        compact=True,
        heading='\n### 星月式书纲产物交接卡（1B → 第2步）',
        genre_ids=_sig1b['genre_ids'],
        tropes=_sig1b['tropes'],
        combo_profile=_sig1b['combo_profile'],
        paradigm_id=_sig1b['paradigm_id'],
        include_library_cards=False,
    ):
        lines.append(_op1b)
    return '\n'.join(lines)


def merge_book_outline_with_contract(contract: dict[str, Any] | None, outline: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(contract, dict) or not contract:
        return outline
    merged = dict(outline)
    if not _nonempty(merged.get('title')) and _nonempty(merged.get('book_title')):
        merged['title'] = _nonempty(merged.get('book_title'))
    for src_k, dst_k in (
        ('title', 'title'),
        ('core_selling_point', 'core_selling_point'),
        ('reader_promise', 'reader_promise'),
        ('no_easy_exit', 'no_easy_exit'),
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
    '你在做【第 2 步·子步骤 2A：世界活规则与舞台格局卡】。\n'
    '请沿用项目卡与书纲，为后续编剧和写手立清主角生活在怎样的世界、这里的人如何办事，以及哪些规矩、地理、资源、权限或结构性矛盾确实会左右人物选择。\n'
    '一、立清活规则与硬代价：修行、奇物、制度或职业成长须交代本领与资源从何而来、在何种条件下能用、付出什么代价；同时写清无主角时仍在自行运转的制度或利益矛盾（`structural_tension`），让世界本身有自己的惯性。\n'
    '二、立清舞台质感与口径：把主要地点的方位联络（`locations`、`travel_and_connections`）、核心舞台画面与空间肌理（`scene_visuals`）、开篇读者必需的世界常识坐标（`opening_and_scene_world_anchors`，供前几章顺着行动自然落进正文）、势力与阶层格局（`factions_and_hierarchy`），以及本书的时代历法、昼夜节律与专有术语口径（`time_and_terminology`）定清楚，避免后文串味；普通物件按剧情需要记录。\n'
    '三、承接外部动向：沿书纲已定格局，记录主角不在时外部势力或规则会推进什么变动（`world_autonomous_events`），以及何时才撞进主角处境。\n'
    '用 `world_cards` 数组返回 JSON。每张卡写 `id`、`title` 与具体设定，按内容选用 `rule`、`limits`、`cost`、`structural_tension`、`locations`、`travel_and_connections`、`scene_visuals`、`time_and_terminology`、`professions_and_classes`、`resources`、`permissions`、`physics_and_power_engine`、`advancement_paths`、`factions_and_hierarchy`、`world_autonomous_events` 等字段。'
)


SUB2B_CAST_PROMPT = (
    '你在做【第 2 步·子步骤 2B：主角卡与核心群像人物卡】。\n'
    '请沿用书纲里的姓名、原有关系、登场安排与 2A 世界规则，按人物在故事里的分量分层建卡：主角（`protagonist`）与核心人物（`core`，通常 2–5 人）做全量立体塑造；常驻配角（`supporting`，按星月法 09 围绕开篇及主线事件自然配齐会做出不同反应的身边人、熟人、师长/同行或阻力位）聚焦鲜明立场、记忆点与利益位置；一次性过场人物留到当章处理，不单独建卡。每个建卡人物按配角资料（121.1/121.2/121.10）在 `story_function` 写清他实际承担的作用与挂靠的核心人物或势力。按星月法 03/08 区分“当下已成立状态”与“后期才解锁的远期演化”：`role`、`situation` 与 `want` 紧扣开卷眼下真实身份与诉求，中后期才出现的外号、身份反转或终极结局目标写入 `arc_direction` / `arc_milestones`，避免提前向第 1 章剧透。\n'
    '一、立体心理与行为底座（主角与核心人物全量写实，不用扁平性格标签敷衍）：\n'
    '- 外在形象与表里对照：`identity_and_appearance`（年龄、身份、辨识度外貌或挂钩经历的贴身物件）、`public_persona`（外在公开面具，别人眼里的他是什么样）、`memory_anchor`（人味反差或过目不忘的真实细节）；\n'
    '- 驱动力、软肋与三观底线：`want`（核心驱动力/最想得到什么）、`fear_and_bottom_line`（内在软肋/最怕失去什么）、`personal_secret`（自我隐衷或把柄，无则留空）、`values_and_worldview_scale`（三观标尺）、`obsession_or_distortion`（执念或性格暗伤）、`disdained_and_despised`（最不屑或厌恶之物）；\n'
    '- 决策惯性与一致性：`decision_and_bias`（认知偏差与惯性决策风格）、`moral_stance`（道德立场与妥协破戒条件）、`emotional_traits`（情绪应激特征）、`ooc_redline`（人物一致性底线：此人不会怎样说话、不会怎样行事）；\n'
    '- 动作与态度立人：`speech_and_habits`（记录此人说话腔调、行事的快慢轻重顺序与对象习惯，以及变故当下的第一反应先后与言行错位倾向，让正文靠具体做法与反应显出性情，无需旁白贴标签）、`appellations`（不同关系与场合下的称呼体系与改口落差）。\n'
    '二、现实处境、世界绑定与筹码边界：\n'
    '- 区分开卷当下状态与未来打算：写清 `situation`（开卷处境）、`current_mood`（入场心境）、`physical_state`（身体/精力/伤病状态）、`daily_life_and_routine`（平日安身营生与操心的事）、`personal_key_events`（影响此后选择的关键往事）、`world_binding`（受哪条世界规则、权限或资源位置制约）、`story_function`（承担哪条冲突、阻力、信息或镜像作用）、`golden_finger`（主角独有优势/特殊能力与硬代价，无则留空）、`ability_limits`（实力与权限上限）、`world_cognition`、`identity_expertise`、`knowledge_scope`、`initial_distance_to_protagonist`、`last_known_location`、`first_appear_chapter`、`first_appear_stage`、`lifecycle_status`。\n'
    '三、完整成长弧光体系（主角与核心人物必填）：\n'
    '- 选定 `arc_type`：`positive`（正向成长弧：初始信念遭遇封死退路的递进压力，历经旧法受挫后在两难中改选并承担不可逆代价，长出新信念）、`negative`（负向堕落弧：合理苦衷与诱惑下底线逐步失守）、或 `flat`（平坦坚守弧：信念已成型，高压诱惑下宁付不可逆代价也不背叛原则，并反向改变他人与规则）；\n'
    '- 写清 `arc_start`（弧光起点与内在矛盾）、`arc_direction`（演变方向）及 3–5 阶段递进的 `arc_milestones`（每项含 `stage` 阶段状态、`trigger` 触发此次变化的压力或两难条件、`status` 首项 `active` 其余 `planned`）。\n'
    '交付合法 JSON 对象 `{"character_cards": [...]}`，保留图鉴引用（如有）并说明在本书中如何长成具体活人。'
)


SUB2C_RELATIONS_PROMPT = (
    '你在做【第 2 步·子步骤 2C：核心人物关系网与主角视线外暗流】。\n'
    '请承接 2A 世界卡与 2B 人物卡，沿用 2B 的人物 `id` 与 `name`（不改名、不编造不存在的 ID），按实际剧情需要织出立体的人物牵扯与外部动向：\n'
    '1. 只给牵动主线的核心角色（`protagonist` L1 与 `core` L2）建立双向关系网，普通过场角色不必建网；记录确实有往来、会影响抉择的人，亲疏、立场与利益可以各不相同。\n'
    '2. 从书中既有的关系写起（`initial_status`、`shared_history`）：两人此前一起经历过什么、当下愿为对方做什么和不肯做什么；新相识写清 `connection_event`；若日后会变化，在 `evolution_path` 写明促成变化的事和生效时点。\n'
    '3. 在 `villain_schemes` 记录确有对手布局的动机、动作与可被查到的破绽（若无传统反派可留空）；在 `npc_autonomous_events`（兼容 `independent_subplot_arcs`）记录主角不在场时其他人物或势力自行推进的事，以及它们何时改变主角的处境。\n'
    '只输出合法 JSON：{"character_relations": [{"character_id": "char_1", "character_name": "姓名", '
    '"asymmetric_relations": [{"target_id": "char_2", "target_name": "对方姓名", "counterparty_camp": "正派|反派|中立NPC", '
    '"initial_status": "strangers_at_ch1|existing_bond|existing_grudge", "connection_event": "何时因何事件建联或爆发转折", '
    '"perceived_tier": "我眼中对方的位阶", "surface_attitude": "当面态度与礼数", "true_attitude": "他怎么看对方，和当面态度可以一致", '
    '"trust": "信任程度", "shared_history": "开篇前已有实证往事（若陌生填无）", '
    '"knows_about_target": "我知道与误判/低估对方什么", "evolution_path": "本卷及后续关系演变轨迹"}]}], '
    '"villain_schemes": [{"id": "scheme_1", "title": "暗线名", "mastermind_id": "char_x", "mastermind_name": "主谋名", '
    '"motive_and_obsession": "利益诉求与前因", "target_and_stakes": "涉及的资源/名额/对象", '
    '"stages": "分步暗中推进阶段", "exposure_weakness": "最怕暴露的破绽与关键物证", "trigger_window": "触发与撞线阶段"}], '
    '"npc_autonomous_events": [{"id": "npc_ev_1", "title": "NPC/势力自主事件名", "actors": ["char_2"], "faction_stance": "正派|反派|中立", '
    '"trigger_window": "触发阶段", "offscreen_actions": "主角不在场时各方自主推进的行动", '
    '"world_impact": "对势力/资源格局造成的变动", "convergence_impact": "何时如何撞进主角生活/视野或主线"}], '
    '"independent_subplot_arcs": []}。'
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
    sections: list[str] = []
    sec_i = 0
    s1 = [f'## {_next_cn_sec(sec_i)}、书纲摘要（子步骤 2A：先落实会限制人物选择的世界规则卡）']
    sec_i += 1
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards'))
    brief = payload.get('brief') if isinstance(payload.get('brief'), dict) else {}
    if cons := _nonempty(brief.get('constraints')):
        s1.append(f'- 作者硬约束：{cons[:600]}')
    sections.append('\n'.join(s1))
    if plat2a := _resolve_platform_guidance(payload, 'story_cards', '2A'):
        sections.append(plat2a)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if proj := format_project_card_prose(payload.get('project_card_reference')):
        sections.append(f'## {_next_cn_sec(sec_i)}、项目卡与类型世界/道具概念参考\n' + proj)
        sec_i += 1
    if blk := _render_craft_packet(payload.get('craft_world_spec')):
        sections.append(f'## {_next_cn_sec(sec_i)}、世界规则创作基座\n' + blk)
        sec_i += 1
    existing = [c for c in (payload.get('existing_cards') or ()) if isinstance(c, dict) and c.get('kind') == 'world']
    if existing:
        s_ex = [f'## {_next_cn_sec(sec_i)}、已有世界卡（增量补卡时避免重复冲突）']
        sec_i += 1
        for c in existing[:10]:
            b = c.get('body') if isinstance(c.get('body'), dict) else {}
            s_ex.append(_render_world_card({'id': c.get('card_id'), **b}, compact=True))
        sections.append('\n'.join(s_ex))
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append(f'## {_next_cn_sec(sec_i)}、本子步骤专属参考资料（世界规则与资源权限）\n' + '\n'.join(ref_lines))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig2a = extract_routing_signals_from_payload(payload)
    if op_block := render_operational_cards_block(
        'step2',
        substep='2a',
        context_text='世界规则 资源 能量 代价 ' + ' '.join(sections)[:800],
        limit=2,
        heading='### 星月式世界规则操作卡（按题材动态选用）',
        genre_ids=_sig2a['genre_ids'],
        tropes=_sig2a['tropes'],
        combo_profile=_sig2a['combo_profile'],
        paradigm_id=_sig2a['paradigm_id'],
        rhythm_hint=_sig2a['rhythm_hint'],
        explicit_choice=_sig2a['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(op_block)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _gs2a, _ = render_genre_skill_block(
            'step2', combo_profile=_sig2a['combo_profile'], genre_ids=_sig2a['genre_ids'],
            paradigm_id=_sig2a['paradigm_id'], compact=True,
        )
        if _gs2a:
            sections.append(_gs2a)
    return '\n\n'.join(sections)


def compile_sub2b_briefing(payload: dict[str, Any], world_cards: list[dict[str, Any]]) -> str:
    sections: list[str] = []
    sec_i = 0
    s1 = [f'## {_next_cn_sec(sec_i)}、书纲原文与角色名单（子步骤 2B：沿用书纲既有角色姓名，不改名）']
    sec_i += 1
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards'))
    brief = payload.get('brief') if isinstance(payload.get('brief'), dict) else {}
    if cons := _nonempty(brief.get('constraints')):
        s1.append(f'- 作者硬约束：{cons[:600]}')
    sections.append('\n'.join(s1))
    if world_cards:
        s_w = [f'## {_next_cn_sec(sec_i)}、子步骤 2A 已定稿世界规则卡（人物动机、能力与处境须落在这些硬边界内）']
        sec_i += 1
        for w in world_cards[:10]:
            if isinstance(w, dict):
                s_w.append(_render_world_card(w, compact=False))
        sections.append('\n'.join(s_w))
    if plat2b := _resolve_platform_guidance(payload, 'story_cards', '2B'):
        sections.append(plat2b)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if blk := _render_craft_packet(payload.get('craft_cast_spec')):
        sections.append(f'## {_next_cn_sec(sec_i)}、人物群像立体度基座\n' + blk)
        sec_i += 1
    atlas_refs = payload.get('character_atlas_references') if isinstance(payload.get('character_atlas_references'), list) else []
    if atlas_refs:
        sa = [f'## {_next_cn_sec(sec_i)}、分题材人物图鉴与位阶态度原型参考（请为每个主要角色绑定原型、认知上限与处世铁律，避免脸谱化）']
        sec_i += 1
        for a in atlas_refs[:5]:
            if isinstance(a, dict) and a.get('title'):
                sa.append(
                    f"- 【{a.get('role_function_name', a.get('role_function', ''))}｜ID:{a.get('id', '')}】{a['title']}（自身位阶:{a.get('self_tier', '')}）\n"
                    f"  对上:{str(a.get('vs_superior') or '')[:90]}｜对平:{str(a.get('vs_peer') or '')[:90]}｜对下:{str(a.get('vs_subordinate') or '')[:90]}\n"
                    f"  依仗根源:{str(a.get('leverage_root') or '')[:100]}；态度反转动作:{str(a.get('shift_trigger_and_action') or '')[:110]}"
                )
        sections.append('\n'.join(sa))
    existing = [c for c in (payload.get('existing_cards') or ()) if isinstance(c, dict) and c.get('kind') == 'character']
    if existing:
        s_ex = [f'## {_next_cn_sec(sec_i)}、已有人物卡（增量补卡时避免重复）']
        sec_i += 1
        for c in existing[:12]:
            b = c.get('body') if isinstance(c.get('body'), dict) else {}
            s_ex.append(_render_character_card({'id': c.get('card_id'), **b}, mode='roster'))
        sections.append('\n'.join(s_ex))
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append(f'## {_next_cn_sec(sec_i)}、本子步骤专属参考资料（人物动机能力与习惯）\n' + '\n'.join(ref_lines))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig2b = extract_routing_signals_from_payload(payload)
    if op_block := render_operational_cards_block(
        'step2',
        substep='2b',
        context_text='主角 动机 底线 配角 关系 ' + ' '.join(sections)[:800],
        limit=3,
        heading='### 星月式人物建卡操作卡（按题材动态选用）',
        genre_ids=_sig2b['genre_ids'],
        tropes=_sig2b['tropes'],
        combo_profile=_sig2b['combo_profile'],
        paradigm_id=_sig2b['paradigm_id'],
        rhythm_hint=_sig2b['rhythm_hint'],
        explicit_choice=_sig2b['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(op_block)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _gs2b, _ = render_genre_skill_block(
            'step2', combo_profile=_sig2b['combo_profile'], genre_ids=_sig2b['genre_ids'],
            paradigm_id=_sig2b['paradigm_id'], compact=True,
        )
        if _gs2b:
            sections.append(_gs2b)
    return '\n\n'.join(sections)


def compile_sub2c_briefing(
    payload: dict[str, Any],
    world_cards: list[dict[str, Any]],
    character_cards: list[dict[str, Any]],
) -> str:
    sections: list[str] = []
    # Bridge 1B book_outline main conflict, macro schemes & volume roadmap directly into 2C so
    # villain_schemes and npc_autonomous_events lock onto the approved book spine (zero detachment!).
    if isinstance(bo := payload.get('book_outline'), dict) and bo:
        bo_lines = ['## 零、子步骤 1B 已定书纲主线与宏观暗流（2C 关系网、阴谋链与外部时钟须紧扣此主干）']
        for bk, blbl in (
            ('title', '书名'),
            ('conflict', '全书核心冲突'),
            ('antagonist_force', '主要对手与阻力'),
            ('macro_events_and_schemes', '全书宏观暗流与外部局势'),
            ('world_factions_and_stakes', '大世界多方势力与利益格局'),
        ):
            if bv := _nonempty(bo.get(bk)):
                bo_lines.append(f'- {blbl}：{bv[:360]}')
        if isinstance(vr := bo.get('volume_roadmap'), list) and vr:
            for v in vr[:3]:
                if isinstance(v, dict):
                    v_t = _nonempty(v.get('title')) or f"第{v.get('volume_index', '')}卷"
                    v_dl = _nonempty(v.get('opening_deadlock'))
                    v_cf = _nonempty(v.get('core_conflict'))
                    v_cl = _nonempty(v.get('volume_climax'))
                    bits = [x for x in (
                        f"起点:{v_dl[:100]}" if v_dl else '',
                        f"阻力:{v_cf[:100]}" if v_cf else '',
                        f"卷末结果:{v_cl[:100]}" if v_cl else '',
                    ) if x]
                    if bits:
                        bo_lines.append(f"  · 【{v_t}】{'｜'.join(bits)}")
        if isinstance(sa := bo.get('sub_arcs'), list) and sa:
            for arc in sa[:4]:
                if isinstance(arc, dict) and _nonempty(arc.get('title')):
                    bo_lines.append(f"  · 【支线·{_nonempty(arc['title'])}】{_nonempty(arc.get('trigger_and_person') or arc.get('summary'))[:120]}")
        if len(bo_lines) > 1:
            sections.append('\n'.join(bo_lines))
    s1 = ['## 一、子步骤 2A/2B 已定稿世界规则与人物名单（子步骤 2C：为这些角色编织非对称关系网，沿用既有人名）']
    for w in world_cards[:8]:
        if isinstance(w, dict):
            s1.append(_render_world_card(w, compact=True))
    for idx, c in enumerate(character_cards[:16], 1):
        if isinstance(c, dict):
            cid = _nonempty(c.get('id'), f'char_{idx}')
            s1.append(_render_character_card({'id': cid, **c}, mode='roster'))
    sections.append('\n'.join(s1))
    if plat2c := _resolve_platform_guidance(payload, 'story_cards', '2C'):
        sections.append(plat2c)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if blk := _render_craft_packet(payload.get('craft_relations_spec')):
        sections.append('## 二、人物关系张力与势力基座\n' + blk)
    atlas_refs = payload.get('character_atlas_references') if isinstance(payload.get('character_atlas_references'), list) else []
    if atlas_refs:
        sa = ['## 二（续）、分题材位阶态度链参考（对上 / 对平 / 对下）']
        for a in atlas_refs[:4]:
            if isinstance(a, dict) and a.get('title'):
                sa.append(
                    f"- 【{a.get('role_function_name', a.get('role_function', ''))}】{a['title']}（位阶:{a.get('self_tier', '')}）\n"
                    f"  对上:{str(a.get('vs_superior') or '')[:90]}｜对平:{str(a.get('vs_peer') or '')[:90]}｜对下:{str(a.get('vs_subordinate') or '')[:90]}"
                )
        sections.append('\n'.join(sa))
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append('## 三、本子步骤专属参考资料（人物非对称关系与势力）\n' + '\n'.join(ref_lines))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig2c = extract_routing_signals_from_payload(payload)
    if op_block := render_operational_cards_block(
        'step2',
        substep='2c',
        context_text='关系网 不对称 阴谋链 自主事件 势力张力 ' + ' '.join(sections)[:800],
        limit=3,
        heading='### 星月式关系网与自主时钟操作卡（2C 产物契约）',
        genre_ids=_sig2c['genre_ids'],
        tropes=_sig2c['tropes'],
        combo_profile=_sig2c['combo_profile'],
        paradigm_id=_sig2c['paradigm_id'],
        rhythm_hint=_sig2c['rhythm_hint'],
        explicit_choice=_sig2c['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(op_block)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _gs2c, _ = render_genre_skill_block(
            'step2', combo_profile=_sig2c['combo_profile'], genre_ids=_sig2c['genre_ids'],
            paradigm_id=_sig2c['paradigm_id'], compact=True,
        )
        if _gs2c:
            sections.append(_gs2c)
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
# STEP 3 SUB-STEPS (3A 本卷纯故事推进与代价 → 3B 分章路线与卷级节奏表)
# ══════════════════════════════════════════════════════════════════════════════

SUB3A_VOLUME_STORY_PROMPT = (
    '你在做【第 3 步·子步骤 3A：本卷完整弧线、多波次大事件排布与节奏结构】。\n'
    '请承接已定书纲、本流派组合的篇幅与节奏参考、世界活规则、核心人物卡与 2C 外部暗流，按以下底层创作逻辑把本卷排成扎实饱满、波浪递进的卷内结构（`volume_stages`）：\n'
    '一、先定体量与单元密度：对照本卷预计篇幅划分各有起承转合的递进单元，让每段跨度都有实打实的冲突推进、筹码变化与阶段结果撑住，并在重戏之间按需留出带剧情任务的短转折或缓冲，避免把三两章就能讲完的小片段硬抻成十几章空壳，也避免单段内走马观花堆事件。\n'
    '二、明确头尾与多线交织：先定清本卷进入状态、核心目标、主要阻力与卷末不可逆的新局（`ending_shift`）及留给下卷的任务（`volume_promises`）；同时让主线任务、人物关系/成长支线（`sub_arcs`）与 2C 场外暗线三条脉络并行运转，在不同单元里交汇碰撞。\n'
    '三、轮换冲突与排布呼吸波浪：每个单元尽量自然走完“入局目标 → 试探遇阻 → 意外升级或反转 → 阶段兑现与代价 → 牵出下一单元”的完整曲线；各单元在生存危机、悬疑查证、资源争夺、阵营/人情博弈、秘境历练与带任务的缓冲（验证所得、深化关系、盘清隐患）间交替轮换，同时自然穿插主角自己主动推进的个人正事（实验开发底牌用法、自修破境、筹措资粮与炼制保命暗手、独立查证推演与主动做局），避免用吃喝洗漱类生活流水账凑独处戏，保留书中人的个人生活与情感牵挂。\n'
    '四、写实每单元字段：每项写清 `title`、`chapter_range`、`stage_engine`（本单元推进重心）、`conflict_type`（冲突母题）、`pacing_tone`（蓄势/抬压/高潮/缓冲）、`caused_by_prev`（由上一单元哪笔后果引出；首单元写进入状态）、`protagonist_journey`（主角主动办的实事、具体阻力、破局选择与局面推演）、`clock_convergence`（哪条 2C 外部暗线在此撞进主线，无则留空）与 `cost_and_shift`（收获、代价与后续隐患）。\n'
    '五、伏笔与分工：标清本卷关键伏笔的载体与埋设/提示/回收窗口；世界规则在卡住选择或改写代价时排入故事；逐章拆解留给 3B，现场台词留给第 4、5 步。\n'
    '返回 JSON：{"title":"本卷标题","goal":"本卷核心目标","volume_stages":[...],"ending_shift":"卷末不可逆新局与下卷隐患",'
    '"chosen_craft":"本卷已选特殊写法（可选）","volume_l2_cast":[{"id":"l2_v1_1","name":"姓名","role":"身份","appear_stage":"首登场阶段"}],'
    '"sub_arcs":[],"volume_promises":[]}。'
)

_CHAPTER_OUTLINE_GUIDE = (
    '按“承接前态 → 本章核心大事与因果 → 信息穿人 → 伏笔/问题接力 → 交接下章”的明确顺序排清每章经过，保留书中人的个人生活、主动选择和长短线推进，不用空泛总结词：\n'
    '① 节奏定位、单章容量与紧松呼吸：结合本流派呼吸配比与情绪波浪，为每章定准 `tension_level`（轻章缓冲/中章推进/重章高潮）与 `stage_engine`，让紧张与短暂缓气交替形成拉力；按星月法 01/15 守住单章容量边界——每章聚焦把眼前 1 件核心大事（最多 2 个紧密咬合的小场）的现场、群像与节拍写饱满，避免把本该分属两三章的大事件硬塞进一章压缩成干瘪流水账；重要兑现尽量走实“受阻蓄势 → 主动破局 → 落袋收尾并抛新悬念”，且前后收获与阻力呈量级递进；\n'
    '② 主角扛事与独写归位：`protagonist_active_task`（主角此刻主动推进的具体正事、变强奔头或破局谋划）——逐章核对推动局面、拿主意或解难题的关键行动是否落在主角身上，避免配角替主角扛戏；`present_cast_ids` 按配角资料（121.10/121.13）只列对本章事件真正起作用的人物；开篇首场按星月法 05/12 直接切入正在破坏日常的真实冲突，不在冲突立起前插大段零阻力独角戏；后续章里主角独自实验底牌、破境、查证或做局按星月法 02/14 放在重场之间或带着真实风险与抉择推进，有此类独立推进时段时可填入可选 `protagonist_solo_space`（零阻力的取物、手工准备、收拾与吃喝流水账不单列成戏）；\n'
    '③ 阻力与信息差：`obstacle_and_info_gap`（眼前卡住主角的具体人、规则或处境阻力，以及同一条关键信息在主角、配角、对手与读者间各自知晓与误判的边界）；\n'
    '④ 事件经过、前后端收尾与选择后果：`event_progression`（按顺序写出人物在哪遇上什么事、作出什么选择、付出什么代价、收在读者能感到的现实变化上；长事件可以在本章停在半途的完整阶段节点，但单场核心交锋不半句悬空腰斩，交待清楚主角的收尾应对与去向选择，以及同场各方基于刚发生的变化如何更新判断、商议并开启下一步动向——无论是定调上报、转赴某地还是暗中布局；寻常赶路与重复筹备可略写带过，谈话只交代所谈之事及谁因此改变决定，具体台词与动作留给正文写手）；\n'
    '⑤ 落袋变化与下章交接：`chapter_gain_or_shift`（留给下一章核对的处境、知情、关系、持有或感受变化）与 `chapter_hook`（回应前章问题后，顺着本章已成立的变化留出下章可接的具体问题、实据或决定）。\n'
    '主角未亲历但影响后文的变动记入 `offscreen_clock_tick`；地点、详略与已选手法可记入 `locations`、`narrative_speed_mix`、`chosen_craft`。'
)

SUB3B_VOLUME_PACING_PROMPT = (
    '把本卷已确认的 3A 阶段故事拆成首批逐章详纲（覆盖第 1–8 章，或本卷全部章节若不足 8 章）。'
    '保留书中人的个人生活、实际选择和长短线推进，事件在哪里起落、哪些过程值得展开或带过，依据本卷计划和人物处境来定。\n'
    + _CHAPTER_OUTLINE_GUIDE +
    '\n返回 JSON：`detailed_chapters` 每项包含 `chapter_index`、`title`、`present_cast_ids`、`tension_level`、`stage_engine`、'
    '`protagonist_active_task`、`obstacle_and_info_gap`、`event_progression`、`chapter_gain_or_shift`、`chapter_hook`（有主角独写时段时附可选 `protagonist_solo_space`）。'
    '附 `chapter_outline_summary`、`chapter_roadmap`，以及结构化《卷级节奏表》`pacing_table`（每项含 `chapter_range`、`tension_level`[轻/中/重/爆发]、`beat_role`[破局/蓄势/升级/代价反转/缓冲埋钩/高潮等]、`promise_slot` 伏笔埋收位、`hook_direction` 章末钩子方向）；'
    '需要推迟揭晓的底层真相写入 `secret_unlock_ledger`（`secret`、`unlock_chapter`、`forbidden_terms`）。'
)

SUB3C_ROLLING_CHAPTERS_PROMPT = (
    '接着已定稿章节编制指定范围的新一批逐章详纲。以上一批的结尾、前文定稿、《世界游标》和本卷阶段安排为依据，延续未完的事情、留意已离场的人物，不召回已故角色。\n'
    + _CHAPTER_OUTLINE_GUIDE +
    '\n返回 JSON：`detailed_chapters` 只含指定章号，每项包含 `chapter_index`、`title`、`present_cast_ids`、`tension_level`、`stage_engine`、'
    '`protagonist_active_task`、`obstacle_and_info_gap`、`event_progression`、`chapter_gain_or_shift`、`chapter_hook`。'
    '新增秘密、重要人物或节奏安排可视需要附 `new_secret_locks`、`new_l2_cast`、`pacing_table_additions`。'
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
    """Step 1A/1B zero-token substance gate: catch generic pitches, missing deadlocks, and flat roadmaps."""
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
        if not _nonempty(outline.get('first_30_payoff_ladder')):
            issues.append('书纲缺少前30章三拍兑现阶梯（first_30_payoff_ladder），易导致前十章平淡无看点。')
        if not _nonempty(outline.get('world_and_cast_needs')):
            issues.append('书纲缺少第2步建卡交接清单（world_and_cast_needs），易导致第2步漏人或改名。')
        if outline.get('single_volume') is not True:
            vr = outline.get('volume_roadmap')
            if not isinstance(vr, list) or not vr:
                issues.append('长篇书纲缺少结构化分卷路线（volume_roadmap），请写清每卷死局、经历与不可逆卷末位移。')
            else:
                flat_vols = [
                    str(v.get('volume_index') or i)
                    for i, v in enumerate(vr, 1)
                    if isinstance(v, dict) and not (_nonempty(v.get('volume_climax')) and _nonempty(v.get('core_conflict') or v.get('protagonist_journey')))
                ]
                if flat_vols:
                    issues.append(f"分卷路线第 {'/'.join(flat_vols[:3])} 卷缺少核心冲突或卷末不可逆结果（volume_climax），易流于流水账。")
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
                'action_and_natural_turn', 'action_and_drama_flow', 'drama_flow', 'events',
                'action_flow', 'story_flow', 'plot', 'key_plot_actions', 'key_actions',
                'plot_actions', 'state_delta', 'result_delta', 'irreversible_delta',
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
) -> list[dict[str, str]]:
    """Dynamically assemble a per-paradigm & per-genre real craft technique toolbox (read-only on library.db).

    Fixes Bug 4: excludes duplicate empty-shell `三检实文范例` cards, deduplicates by title,
    and prioritizes genuine deconstructed techniques matching the active paradigm's craft modules!
    """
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
    want_combo = str(combo_id or '').strip()
    dynamic_cards: list[dict[str, str]] = []
    if lib_db_path is not None and Path(lib_db_path).is_file():
        import sqlite3
        conn = None
        try:
            conn = sqlite3.connect(f'file:{Path(lib_db_path)}?mode=ro', uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
            cols = {r[1] for r in conn.execute("PRAGMA table_info(craft_technique_cards)").fetchall()}
            dim_col = 'dimension' if 'dimension' in cols else "'' AS dimension"
            combo_col = 'combo_id' if 'combo_id' in cols else "'' AS combo_id"
            rows = conn.execute(
                f"SELECT id, title, {dim_col}, {combo_col}, genre_tags_json, target_steps_json, pattern_text "
                "FROM craft_technique_cards WHERE status='approved'"
            ).fetchall()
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
                if steps and not (steps & {'volume_outline', 'chapter_card', 'draft_chapter'}):
                    continue
                if '高危 AI 套话' in title or '慢段定位' in title or '视角锚定镜头法' in title:
                    continue
                dim = str(r['dimension'] or '').strip()
                r_combo = str(r['combo_id'] or '').strip()
                sc = 0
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
                if any(k in title for k in ('跨过时距', '转机', '转折', '切', '凭证', '落差', '轻喜', '悬念', '伏笔', '反杀', '拆招', '烟火', '拉扯', '门槛')):
                    sc += 12
                scored.append((sc, {'title': title, 'dimension': dim, 'use_when': f'[{dim or "叙事技法"}] 按本章剧情需要选用', 'pattern': pat[:240]}))
            scored.sort(key=lambda kv: (-kv[0], kv[1]['title']))
            max_dyn = max(0, int(limit) - 2)
            seen_titles: set[str] = set()
            seen_dims: dict[str, int] = {}
            for _sc, item in scored:
                tk = re.sub(r'\s+', '', item['title'])
                if tk in seen_titles:
                    continue
                dkey = item.get('dimension') or ''
                # Encourage dimension diversity across the toolbox (max 2 per dimension)
                if dkey and seen_dims.get(dkey, 0) >= 2 and len(scored) > max_dyn * 2:
                    continue
                seen_titles.add(tk)
                if dkey:
                    seen_dims[dkey] = seen_dims.get(dkey, 0) + 1
                dynamic_cards.append({
                    'code': f'T{len(dynamic_cards) + 2}',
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
            dc_item: dict[str, Any] = {
                'chapter_index': cidx,
                'title': _nonempty(row.get('title') or row.get('chapter_title'), f'第{cidx}章'),
                'story_time_and_span': _nonempty(row.get('story_time_and_span') or row.get('time_and_span')),
                'locations': norm_locs,
                'present_cast_ids': norm_cast,
                'pacing_role': _nonempty(row.get('pacing_role') or row.get('beat_role')),
                'chosen_craft': _nonempty(row.get('chosen_craft')),
                'protagonist_drive': _flatten_rich_value(row.get('protagonist_drive'), 420),
                'event_progression': chapter_event_text(row.get('event_progression') or row.get('core_event') or row.get('summary')),
                'character_dynamics': _flatten_rich_value(row.get('character_dynamics'), 600),
                'chapter_gain_or_shift': _flatten_rich_value(row.get('chapter_gain_or_shift') or row.get('gain'), 420),
                'chapter_hook': _flatten_rich_value(row.get('chapter_hook') or row.get('hook'), 360),
            }
            for extra_k in (
                'tension_level', 'beat_role', 'chapter_rhythm_type', 'obstacle_and_info_gap',
                'chapter_causal_spine', 'protagonist_active_task', 'protagonist_solo_space', 'event_conditions', 'stage_engine', 'zoom_mode',
                'state_delta_summary', 'offscreen_clock_tick',
                'narrative_speed_mix', 'turn_and_bridge_craft', 'exposition_and_hook_type',
            ):
                if val := _flatten_rich_value(row.get(extra_k), 420):
                    dc_item[extra_k] = val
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


def validate_sub3a_volume_story(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('3A 卷故事输出必须是 JSON 对象')
    norm = normalize_volume_outline(data)
    data.update(norm)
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
        if any(not isinstance(row, dict) or not any(_nonempty(row.get(key)) for key in (
            'event_progression', 'core_event', 'summary',
        )) for row in details):
            raise ValueError('3B 每份逐章详纲需要相应的本章经过')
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
    """Project an approved card to the story-planning fields, retaining text-only legacy cards."""
    identity = ('id', 'card_id', 'title', 'name', 'role', 'character_tier', 'lifecycle_status', 'appear_stage', 'first_appear_chapter')
    fields = (
        ('want', 'situation', 'current_state', 'last_known_location', 'personal_key_events', 'ability_limits',
         'golden_finger', 'world_binding', 'story_function',
         'values_and_worldview_scale', 'moral_stance', 'decision_and_bias', 'obsession_or_distortion',
         'knowledge_scope', 'initial_distance_to_protagonist', 'asymmetric_relations',
         'arc_type', 'arc_start', 'arc_direction', 'arc_milestones',
         'fear_and_bottom_line', 'ooc_redline')
        if character else
        ('rule', 'cost', 'limits', 'locations', 'travel_and_connections', 'permissions', 'current_state',
         'factions_and_hierarchy', 'advancement_paths', 'resources', 'time_and_terminology', 'scene_visuals',
         'structural_tension', 'world_autonomous_events', 'exploration_hooks')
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


def compile_sub3a_briefing(payload: dict[str, Any]) -> str:
    sections: list[str] = []
    vidx = payload.get('volume_index', 1)
    s1 = [f'## 第 {vidx} 卷的起点与去向（已定书纲）']
    book = payload.get('book_outline') or {}
    raw_tree = book.get('golden_finger_tree')
    tree = _volume_ability_tree(raw_tree)
    if raw_tree:
        book = {**book, 'golden_finger_tree': {k: v for k, v in tree.items() if k != 'hard_limits_and_risks'}}
    s1.extend(_render_book_outline_prose(book, focus='volume'))
    sections.append('\n'.join(s1))
    if project := _outline_project_guidance(payload):
        sections.append(project)
    if plat3a := _resolve_platform_guidance(payload, 'volume_outline', '3A'):
        sections.append(plat3a)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    s2 = ['## 已定的地方、人物处境与影响行动的条件']
    normal_worlds, clock_worlds = _split_world_and_clock_cards(payload.get('world_cards'))
    for w in normal_worlds[:12]:
        s2.append(_render_world_card(volume_story_card_reference(w, character=False)))
    for c in (payload.get('character_cards') or ())[:20]:
        if isinstance(c, dict):
            s2.append(_render_character_card(volume_story_card_reference(c, character=True)))
    if len(s2) > 1:
        sections.append('\n'.join(s2))
    references = []
    for w in normal_worlds:
        columns = [k for k in ('limits', 'cost', 'physics_and_power_engine', 'resources', 'advancement_paths') if w.get(k)]
        if columns:
            references.append(f"{w.get('id') or w.get('title')}：{'、'.join(columns)}")
    if tree.get('hard_limits_and_risks'):
        references.append('book_outline：golden_finger_tree.hard_limits_and_risks')
    elif raw_tree and not tree:
        references.append('book_outline：golden_finger_tree')
    if references:
        sections.append('## 设定原件备查\n' + '\n'.join(references)
                        + '\n卷中具体选择取决于尚未确认的条件时，可查该栏目原文：'
                        '{"kb_query":"要核对的事件","world_card":"卡ID或全名","field":"栏目"}')
    if clk_sec := _render_villain_and_npc_clock_section(clock_worlds, volume_context=True):
        sections.append(clk_sec)
    if isinstance(mom := payload.get('momentum_advisory'), dict) and mom.get('recent_history'):
        sections.append('## 前文已发生的人物变化\n' + _format_value(mom['recent_history'], 1000))
    s3 = ['## 三、伏笔机会与信号边界']
    if opp := _nonempty(payload.get('foreshadowing_opportunities')):
        s3.append(f'- 伏笔回收/推进提示：{opp[:420]}')
    if guard := _nonempty(payload.get('signal_vs_spoiler_guard')):
        s3.append(f'- 信号与剧透边界：{guard[:360]}')
    if len(s3) > 1:
        sections.append('\n'.join(s3))
    ref_lines = _render_reference_block({'step_materials': payload.get('step_materials')})
    if ref_lines:
        sections.append('## 卷级规划参考\n' + '\n'.join(ref_lines))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig3a = extract_routing_signals_from_payload(payload)
    if op_block := render_operational_cards_block(
        'step3',
        substep='3a',
        context_text=' '.join(sections)[:1200],
        limit=3,
        heading='## 四、星月式卷级推进与节奏操作卡（按题材与格局动态选用）',
        genre_ids=_sig3a['genre_ids'],
        tropes=_sig3a['tropes'],
        combo_profile=_sig3a['combo_profile'],
        paradigm_id=_sig3a['paradigm_id'],
        rhythm_hint=_sig3a['rhythm_hint'],
        explicit_choice=_sig3a['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(op_block)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _gs3a, _ = render_genre_skill_block(
            'step3', combo_profile=_sig3a['combo_profile'], genre_ids=_sig3a['genre_ids'],
            paradigm_id=_sig3a['paradigm_id'], compact=True,
        )
        if _gs3a:
            sections.append(_gs3a)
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
    return (['### 已定在本批的章段', *scheduled] if scheduled else []) + (
        ['### 尚未定章的全卷走向（分章时再定落点）', *unplaced] if unplaced else []
    )


def compile_sub3b_briefing(payload: dict[str, Any], vol_story: dict[str, Any]) -> str:
    sections: list[str] = []
    vidx = payload.get('volume_index', 1)
    s1 = [f'## 一、子步骤 3A 已定稿的第 {vidx} 卷经历与转折，供编排首批逐章详纲']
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
        ('chosen_craft', '本卷已选的写法，交接下步'),
    ):
        if val := _nonempty(vol_story.get(k)):
            s1.append(f'- {lbl}：{val[:600]}')
    if isinstance(vs := vol_story.get('volume_stages'), list) and vs:
        s1.extend(_batch_stage_lines(vs))
    elif isinstance(va := vol_story.get('volume_arcs'), list) and va:
        s1.append('- 本卷已定递进式核心经历与博弈大事件：')
        for arc in va[:8]:
            if isinstance(arc, dict) and _nonempty(arc.get('title')):
                s1.append(
                    f"  · 【大事件·{_nonempty(arc['title'])}（{_nonempty(arc.get('chapter_range'))}）】"
                    f"对手:{_nonempty(arc.get('key_opponent'))}"
                    f"｜经历/红利:{_nonempty(arc.get('growth_incentive'))}"
                    f"｜主角破局:{_nonempty(arc.get('protagonist_advantage_and_counter'))}"
                    f"｜收束:{_nonempty(arc.get('harvest_and_shift'))}"
                )
    old_text = _nonempty(vol_story.get('text'))
    if old_text and old_text != volume_stage_display_text(vol_story.get('volume_stages')):
        s1.append('- 既有卷纲文字（供核对原定经过）：\n' + old_text)
    if isinstance(l2 := vol_story.get('volume_l2_cast'), list) and l2:
        s1.append('- 本卷 L2 阶段重要新人物（分章详纲按其首登场章自然引入）：')
        for ch in l2[:10]:
            if isinstance(ch, dict) and _nonempty(ch.get('name')):
                s1.append(
                    f"  · {ch.get('id', '')}「{ch['name']}」（预计第{ch.get('first_appear_chapter', '?')}章登场｜{_nonempty(ch.get('role'))}）："
                    f"明暗:{_nonempty(ch.get('surface_and_hidden'))}｜建联:{_nonempty(ch.get('connection_event'))}"
                )
    if isinstance(sa := vol_story.get('sub_arcs'), list) and sa:
        sa_bullets: list[str] = []
        for arc in sa[:6]:
            if isinstance(arc, dict):
                arc_ttl = _nonempty(arc.get('title') or arc.get('arc_title') or arc.get('name'))
                if arc_ttl:
                    trig = _nonempty(arc.get('trigger_and_person') or arc.get('trigger') or arc.get('lead'))
                    ben = _nonempty(arc.get('protagonist_benefit') or arc.get('benefit') or arc.get('stake'))
                    ret = _nonempty(arc.get('main_line_return') or arc.get('payoff') or arc.get('summary'))
                    parts = [p for p in (
                        f'起线:{trig}' if trig else '',
                        f'牵动利益:{ben}' if ben else '',
                        f'汇回主线:{ret}' if ret else '',
                    ) if p]
                    sa_bullets.append(f"  · 【支线·{arc_ttl}】" + ('｜'.join(parts) if parts else _format_value(arc, 180)))
            elif isinstance(arc, str) and arc.strip():
                sa_bullets.append(f'  · {arc.strip()[:220]}')
        if sa_bullets:
            s1.append('- 本卷已定支线群：')
            s1.extend(sa_bullets)
    _gids_3b = list(((payload.get('wizard_preferences') or {}).get('genre_ids') or ()))
    if not _gids_3b and isinstance(payload.get('project_card_reference'), dict):
        from nw.project_card import reference_genre_ids
        _gids_3b = reference_genre_ids(payload['project_card_reference'])
    if _gids_3b:
        from nw.genre_kb_bridge import get_genre_diction_profile
        if get_genre_diction_profile(_gids_3b).get('id') not in ('historical_court', 'xianxia_xuanhuan', 'xuanhuan_fantasy'):
            s1.append('- 时间口径提醒：现代或科幻题材，时间表达请用「清晨/午后/傍晚/入夜/子夜」等自然表述，避免生硬套用古代地支时辰词。')
    sections.append('\n'.join(s1))
    _, clock_worlds_3b = _split_world_and_clock_cards(payload.get('world_cards'))
    if clk_sec_3b := _render_villain_and_npc_clock_section(clock_worlds_3b, volume_context=True):
        sections.append(clk_sec_3b)
    if isinstance(carcs := payload.get('character_arcs'), list) and carcs:
        sa_lines = ['## 一（续）、已定的人物诉求与变化方向']
        for c in carcs[:6]:
            if not isinstance(c, dict) or not _nonempty(c.get('name')):
                continue
            tier = f"[{c['character_tier']}]" if _nonempty(c.get('character_tier')) else ''
            bits = [x for x in (
                f"诉求:{_nonempty(c.get('want'))[:70]}" if _nonempty(c.get('want')) else '',
                f"弧光起点:{_nonempty(c.get('arc_start'))[:70]}" if _nonempty(c.get('arc_start')) else '',
                f"弧光走向:{_nonempty(c.get('arc_direction'))[:80]}" if _nonempty(c.get('arc_direction')) else '',
            ) if x]
            ms = [str(m.get('stage') or '')[:55] for m in (c.get('arc_milestones') or ()) if isinstance(m, dict) and m.get('stage')][:3]
            if ms:
                bits.append('阶段阶梯:' + ' → '.join(ms))
            if bits:
                sa_lines.append(f"- {tier}{c['name']}（{_nonempty(c.get('role'))[:24]}）：" + '；'.join(bits))
        if len(sa_lines) > 1:
            sections.append('\n'.join(sa_lines))
    if project := _outline_project_guidance(payload):
        sections.append(project)
    if plat3b := _resolve_platform_guidance(payload, 'volume_outline', '3B'):
        sections.append(plat3b)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if ref_lines_3b := _render_reference_block(payload):
        sections.append('## 补充参考资料（卷纲节奏与反转，按需取用）\n' + '\n'.join(ref_lines_3b))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig3b = extract_routing_signals_from_payload(payload)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _g3b_txt, _ = render_genre_skill_block(
            'step3',
            combo_profile=_sig3b['combo_profile'],
            genre_ids=_sig3b['genre_ids'],
            paradigm_id=_sig3b['paradigm_id'],
            brief_text='\n'.join(sections)[:360],
            compact=True,
        )
        if _g3b_txt:
            sections.append(_g3b_txt)
    if _op3b := render_operational_cards_block(
        'step3',
        substep='3b',
        context_text='逐章详纲 3B 位移 节奏 呼吸曲线',
        limit=1,
        compact=True,
        heading='### 星月式逐章详纲交接卡（3B → 第4步）',
        genre_ids=_sig3b['genre_ids'],
        tropes=_sig3b['tropes'],
        combo_profile=_sig3b['combo_profile'],
        paradigm_id=_sig3b['paradigm_id'],
        include_library_cards=False,
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(_op3b)
    return '\n\n'.join(sections)


def merge_volume_outline_substeps(sub3a: dict[str, Any], sub3b: dict[str, Any]) -> dict[str, Any]:
    merged = normalize_volume_outline(sub3a)
    norm_3b = normalize_volume_outline(sub3b)
    for k in (
        'chapter_outline_summary', 'chapter_roadmap', 'pacing_table', 'pacing_framework',
        'detailed_chapters', 'secret_unlock_ledger',
    ):
        if norm_3b.get(k):
            merged[k] = norm_3b[k]
    if not merged.get('pacing_table') and isinstance(sub3b.get('chapters'), list) and sub3b['chapters']:
        merged['pacing_table'] = sub3b['chapters']
    return normalize_volume_outline(merged)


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
            raise ValueError('逐章详纲需要章号与本章经过')
        index = chapter.get('chapter_index')
        if type(index) is not int or index < 1 or index in seen:
            raise ValueError('逐章详纲的章号应当为不重复的正整数')
        if not _nonempty(chapter.get('event_progression')):
            raise ValueError(f'第{index}章缺少本章经过（event_progression）')
        chapter['event_progression'] = chapter_event_text(chapter['event_progression'])
        seen.add(index)
    if start_chapter is not None and end_chapter is not None and seen != set(range(start_chapter, end_chapter + 1)):
        raise ValueError(f'续批须覆盖指定的第{start_chapter}至{end_chapter}章')


def compile_sub3c_rolling_briefing(payload: dict[str, Any]) -> str:
    sections: list[str] = []
    sec_i = 0
    start_ch = payload.get('start_chapter', 1)
    end_ch = payload.get('end_chapter', start_ch + 5)
    sections.append(
        f'## {_next_cn_sec(sec_i)}、滚动续批任务：请生成第 {start_ch} 章至第 {end_ch} 章的《逐章详纲》（`detailed_chapters`）\n'
        f"- 卷名：{_nonempty(payload.get('volume_title'))}\n"
        f"- 卷核心目标：{_nonempty(payload.get('volume_goal'))}"
    )
    sec_i += 1
    if project := _outline_project_guidance(payload):
        sections.append(project)
    if plat3c := _resolve_platform_guidance(payload, 'volume_outline', '3C'):
        sections.append(plat3c)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if chosen := _nonempty(payload.get('chosen_craft')):
        sections.append('本卷已选的写法，交接下步：' + chosen)
    if isinstance(stages := payload.get('volume_stages'), list):
        if lines := _batch_stage_lines(stages, start_ch, end_ch):
            sections.append(f'## {_next_cn_sec(sec_i)}、本卷阶段安排\n' + '\n'.join(lines))
            sec_i += 1
    if wc := _nonempty(payload.get('world_cursor_prose')):
        sections.append(f'## {_next_cn_sec(sec_i)}、最新跨章《世界游标》（续批顺畅承接前文状态）\n' + wc)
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
            sections.append(f'## {_next_cn_sec(sec_i)}、已登记待展开的事件后续与未回收伏笔（续排时自然接茬展开）\n' + '\n'.join(pr_lines))
            sec_i += 1
    if npc_plans := payload.get('active_npc_plans'):
        sections.append(f'## {_next_cn_sec(sec_i)}、前文人物与势力已落定的新去向或计划\n' + '\n'.join(f'- {x}' for x in npc_plans[-8:]))
        sec_i += 1
    if planned := payload.get('remaining_planned_chapters'):
        lines = [f'## {_next_cn_sec(sec_i)}、已排好、尚未写成的衔接章节']
        sec_i += 1
        for chapter in planned:
            lines.append(f"第{chapter['chapter_index']}章《{_nonempty(chapter.get('title'))}》："
                         + (chapter_event_text(chapter['event_progression'], for_display=True) if chapter.get('event_progression')
                            else _nonempty(chapter.get('chapter_causal_spine'))))
            if change := _nonempty(chapter.get('chapter_gain_or_shift')):
                lines.append('该章预定结果：' + change)
        sections.append('\n'.join(lines))
    if active_cast := payload.get('active_cast_lines'):
        sections.append(f'## {_next_cn_sec(sec_i)}、当前活跃人物与已故离场名单（已故或离场角色不再重新出场）\n' + '\n'.join(active_cast))
    if ref_lines_3c := _render_reference_block(payload):
        sections.append('## 补充参考资料（滚动续排与节奏，按需取用）\n' + '\n'.join(ref_lines_3c))
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig3c = extract_routing_signals_from_payload(payload)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _g3c_txt, _ = render_genre_skill_block(
            'step3',
            combo_profile=_sig3c['combo_profile'],
            genre_ids=_sig3c['genre_ids'],
            paradigm_id=_sig3c['paradigm_id'],
            brief_text='\n'.join(sections)[:360],
            compact=True,
        )
        if _g3c_txt:
            sections.append(_g3c_txt)
    if _op3c := render_operational_cards_block(
        'step3',
        substep='3c',
        context_text='滚动续排 3C 世界游标 离场人物 节奏',
        limit=1,
        compact=True,
        heading='### 星月式滚动续排交接卡（3C 滚动衔接要点）',
        genre_ids=_sig3c['genre_ids'],
        tropes=_sig3c['tropes'],
        combo_profile=_sig3c['combo_profile'],
        paradigm_id=_sig3c['paradigm_id'],
        include_library_cards=False,
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        sections.append(_op3c)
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

    Returns `{
      'character_cards': [...],     # Active/relevant cast (protagonist + chapter cast + recently active)
      'world_cards': [...],         # Relevant location/rule/system cards for this chapter
      'dead_or_retired_names': [...],  # Archived deceased/retired NPCs (never summoned alive!)
      'upcoming_unintroduced': [...],  # Future characters not yet at first_appear_chapter
    }`.
    """
    want_ids = {str(x).strip() for x in (chapter_cast_ids or ()) if str(x or '').strip()}
    loc_tokens = {str(x).strip() for x in (chapter_locations or ()) if str(x or '').strip()}
    q_blob = f"{query_blob} {' '.join(loc_tokens)}"

    dead_or_retired: list[str] = []
    unintroduced: list[str] = []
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
            score = 0
            if str(body.get('character_tier') or '').lower() == 'protagonist' or cid == 'char_1':
                score += 100
            if cid in want_ids or (nm and nm in q_blob):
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
    }


# ══════════════════════════════════════════════════════════════════════════════
# STEP 4 SUB-STEPS (4A 承接/出场/POV/伏笔统筹 → 4B 单章「章节精简版」与因果拍)
# ══════════════════════════════════════════════════════════════════════════════

SUB4A_DIRECTOR_PROMPT = (
    '你在做【第 4 步·子步骤 4A：单章进入状态、视角与信息边界核对】。\n'
    '按顺序核对三件事：一、本章从上章哪项已定结果进入，谁确实在场且各有在场由来；二、本章由谁作为叙述视角、沿用本书人称；三、同一条关键信息在视角人物、在场配角与对手之间各自知道什么、误判什么（写入 `knowledge_boundary`）。\n'
    '核对在场名单时，按配角资料（121.1/121.10/121.15）判定每人本章实际作用，写入 `cast_notes`；无作用的在场者只作环境背景。\n'
    '返回 JSON：{"pov":"视角人物ID","characters":["本章在场人物ID"],"narrative_person":"third_limited 或 third_omniscient 或 first 或 second","knowledge_boundary":"各方所知与盲区说明","cast_notes":{"人物ID":"本场实际作用（无作用者不列）"}}；'
    '当主角离场后现场人物的交流商议、改判、新去向（如定论、上报、转赴某地、追踪布局等）或外部连锁反应能立住人物身份性格、展示世界广度或为后文埋铺垫时，主动用可选字段 `secondary_pov_beats` 授权一段简短独立 `***` 副视角余波短场；确需显式人称切换时按需附 `person_mix_beats`（均无需要则省略）。'
)

SUB4B_SYNOPSIS_ADDENDUM = (
    '承接已定章纲与 4A 视角核对，按星月法 01/02/08/09/12/15 聚焦把本章核心事件的「局势递进节拍」写全、写透——既避免写成“先做A、再做B、接着做C”的单线物理动作打卡或困在无关龙套里原地打转，也避免把跨多张大地图的两三件大事硬塞进一章压成干瘪梗概。'
    '每场围绕当前核心事件推进新信息、新阻碍、新选择或触发时的情绪变化（四者按需成立，不强行每段硬塞情绪），写清本场现场氛围大概格局与同场各方（主角、对手、身边人/熟人/旁观者）基于各自立场的真实反应，并在开篇或踏入新舞台时顺着行动自然标出读者此刻用得着的前提、世界常识或触景旧事，未到本场的远期设定留在卡里不提前剧透；凡没有阻力的取物、准备、收拾、善后、赶路流程直接记入 `skip_fast` 或略过，不单列成戏。'
    '规则、旧案与人物算盘尽量通过活人面对面的利益碰撞、对白与砸在桌上的实据直接呈现，不靠旁白替读者翻译局势或反派心思；主角事件收尾时的简短独自念头、低语或去向选择（决定回哪、先办何事）自然写实，独立成场的长段独处按星月法 14 结合风险、悬念或抉择安排；把具体动作、感官与对白措辞留给第 5 步写手按正文需要发挥。'
    '`action_and_natural_turn` 写这场值得让读者经历的事，确保核心事件前后端完整（不半句问话悬空腰斩）：收在真正改变了人物处境、关系或感受的成立结果上——按本流派组合原生看点展开主角的主动行动、破局、试错或交锋，写清在场各人各自目标、信息怎么通过观察/物证/角色自身理由传递出来，谈话只概写事项与决定，具体词句、感官与临场动作留给第 5 步写手自然落地。'
    '人物戏份按配角资料（121.1/121.10/121.15）分配：重心在主角，配角按其实际作用占笔墨。'
    '写实全章核心交接字段：`chapter_payoff`（本章对齐本书看点的核心兑现落点，由主角主动抉择挣得）、`emotional_arc`（本章整体情绪紧松起伏走向）、`character_initial_moods`（主要出场人物承接前文后的入场心境对象映射）、`chapter_hook`（章尾留给下章的具体悬念、实据或决定）；'
    '按需可选字段（本章无对应需要时可留空）：`arc_beat`（本章推进主角或核心人物弧光的具体变化与触发压力）、`solo_thinking_and_prep`（本章主角独写正事与私下盘算筹备，直通第 5 步）、`disclosure_order`（悬念逐层揭示顺序）、`spatial_anchor`（强依赖遮挡或距离时的空间站位边界）、`cast_notes`（本章人物分工）、`new_promises`（本章新埋伏笔或配角/势力商议后新启动的待展开后续线），以及分场级 `protagonist_inner_shift`、`event_closure_and_aftermath`、`scene_craft`、`scene_pov`、`scene_pov_mode`。'
    '事件收尾后若同场人物（含下属、同伴、对手或第三方势力）基于刚发生的变化展开交流商议并作出新的去向或后续方案（无论是拍板定论、上报请示、立刻动身去往某地、暗中追踪还是改换立场），可在 `event_closure_and_aftermath` 或 4A 授权的独立 `***` 副视角短场中写清并同步记入 `new_promises`，供后续章节自然展开；人物只听说的事仍是听说，真去办了才往下记那一步。'
    '返回 {"chapter_script":[{"scene_header":"时间与地点","one_line_entry":"无阻力位移/穿戴/准备的半句切入（不单开段，无则留空）","daily_task":"若含日常缓冲，只写承担关系/规则/条件任务的那一下互动（无则留空）","action_and_natural_turn":"现场气氛与进入处境、同场各方反应与具体阻碍/私事推进、主角选择与可见变化","key_turn_focus":"本场真正有不确定性、决定结果且须放慢写透的1-2个关键转折拍点（主要篇幅集中此处）","event_closure_and_aftermath":"核心事件如何收尾落定、主角的自主去向选择/独自念头，以及必要时在场各方交流改判后开启的新去向或后续铺垫（无额外余波可简写收尾）"}],"skip_fast":["可一句带过的无变化过场"],"chapter_payoff":"本章核心兑现落点","emotional_arc":"本章情绪起伏走势","character_initial_moods":{"人物ID":"入场心境"},"chapter_hook":"章尾钩子","arc_beat":"本章弧光落点（可选）","solo_thinking_and_prep":"本章主角独写正事与念头（可选）","new_promises":[{"title":"新埋伏笔或后续动向","setup":"本章触发依据","payoff":"后续待展开方向"}]}。'
    '下章另需知道的持续状态记 world_cursor_out；关键知情限制记 knowledge_boundary；卷纲指定的特殊拍法保留在 chosen_craft。'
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
    """Resolve cast and POV from the actual chapter, before the chapter writer plans events."""
    from nw.context.stage_briefings import compile_plan_briefing
    detail = payload.get('current_detailed_chapter') or {}
    if not isinstance(detail, dict) or not detail.get('event_progression'):
        base_4a = compile_plan_briefing('chapter_card', payload)
        from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
        _sig4_fb = extract_routing_signals_from_payload(payload)
        _ref_fb = payload.get('project_card_reference') or {}
        _card_fb = _ref_fb.get('card') or _ref_fb
        _wiz_fb = payload.get('wizard_preferences') if isinstance(payload.get('wizard_preferences'), dict) else {}
        _bp_fb = str(_card_fb.get('narrative_person') or _card_fb.get('narrative_pov') or _wiz_fb.get('narrative_person') or '').strip()
        _extra_fb: list[str] = [base_4a]
        if _bp_fb:
            _extra_fb.append('本书已选叙述人称与视角：' + _format_value(_bp_fb, 500))
        try:
            from nw.director_lens import format_4a_pov_plan_block, infer_chapter_pov_plan
            _pov_fb = infer_chapter_pov_plan(
                detail if isinstance(detail, dict) else {},
                combo_profile=_sig4_fb.get('combo_profile'),
                genre_ids=_sig4_fb.get('genre_ids'),
                book_narrative_person=_bp_fb,
                chapter_index=int(payload.get('chapter_index') or 1),
                paradigm_id=str(_sig4_fb.get('paradigm_id') or ''),
            )
            if _pov_fb_blk := format_4a_pov_plan_block(_pov_fb):
                _extra_fb.append(_pov_fb_blk)
        except Exception:
            pass
        op4a = render_operational_cards_block(
            'step4',
            substep='4a',
            context_text=base_4a[:900],
            limit=3,
            heading='\n### 本章动态操作卡（4A 视角、信息差与知情边界）',
            genre_ids=_sig4_fb['genre_ids'],
            tropes=_sig4_fb['tropes'],
            combo_profile=_sig4_fb['combo_profile'],
            paradigm_id=_sig4_fb['paradigm_id'],
            rhythm_hint=_sig4_fb['rhythm_hint'],
            explicit_choice=_sig4_fb['explicit_choice'],
        )
        if op4a:
            _extra_fb.append(op4a)
        from nw.xingyue_core import format_xingyue_step_guide
        if _xy4a_fb := format_xingyue_step_guide('chapter_card', '4A'):
            _extra_fb.append('\n' + _xy4a_fb)
        return '\n'.join(_extra_fb)
    lines = [f"第{payload.get('chapter_index', '')}章《{detail.get('title', '')}》",
             chapter_event_text(detail['event_progression'], for_display=True)]
    for key, label in (
        ('locations', '本章地点'),
        ('protagonist_active_task', '主角在办的事'),
        ('protagonist_solo_space', '主角自己的时间与独写片段'),
        ('character_dynamics', '人物交情与动态'),
        ('chapter_gain_or_shift', '本章成立的结果'),
        ('present_cast_ids', '拟出场人物ID'),
    ):
        if value := detail.get(key):
            lines.append(f'{label}：{_format_value(value, 1200)}')
    cast = [f"{c.get('id', '')}：{c.get('name', '')}" for c in payload.get('character_cards') or ()
            if isinstance(c, dict) and c.get('name')]
    if cast:
        lines.append('人物名册：' + '、'.join(cast))
    # Carry forward post-acceptance v2 character live state (physical_state/current_state/mood/resources) for Ch2+
    live_state_lines: list[str] = []
    for c in payload.get('character_cards') or ():
        if not isinstance(c, dict) or not c.get('name'):
            continue
        state_bits = [
            f'{lbl}:{_format_value(c.get(k), 120)}'
            for k, lbl in (
                ('current_state', '最新状态'),
                ('physical_state', '身体/修为状态'),
                ('current_mood', '当前心境'),
                ('resources_held', '持有资源'),
                ('last_known_location', '所在位置'),
            )
            if _nonempty(c.get(k))
        ]
        if state_bits and (c.get('updated_at_chapter') or int(payload.get('chapter_index') or 1) > 1):
            live_state_lines.append(f"  · {c['name']}（{c.get('id', '')}）：" + '；'.join(state_bits))
    if live_state_lines:
        lines.append('人物最新动态状态（承接上章已验收事实）：')
        lines.extend(live_state_lines[:8])
    wc_prose = str(payload.get('world_cursor_prose') or '').strip()
    if not wc_prose and isinstance(payload.get('world_cursor_in'), dict) and payload['world_cursor_in']:
        from nw.fact_ledger import format_world_cursor_prose
        wc_prose = format_world_cursor_prose(payload['world_cursor_in'])
    if wc_prose:
        lines.append('上章延续《世界游标》：\n' + wc_prose[:900])
    for key, label in (
        ('previous_prose_tail', '上章定稿尾段'),
        ('dead_or_retired_guard', '已退场或离场人物名单'),
        ('upcoming_unintroduced', '尚未到登场章的人物'),
    ):
        if value := payload.get(key):
            lines.append(f'{label}：{_format_value(value, 1000)}')
    if arc_brief := str(payload.get('active_arc_brief') or '').strip():
        lines.append(arc_brief)
    if lock := (payload.get('secret_locks') or {}).get('prompt_block'):
        lines.append(str(lock))
    reference = payload.get('project_card_reference') or {}
    card = reference.get('card') or reference
    wiz_pref = payload.get('wizard_preferences') if isinstance(payload.get('wizard_preferences'), dict) else {}
    book_person = str(card.get('narrative_person') or card.get('narrative_pov') or wiz_pref.get('narrative_person') or '').strip()
    if book_person:
        lines.append('本书已选叙述人称与视角：' + _format_value(book_person, 500))
    elif previous := payload.get('previous_chapters'):
        if person := previous[-1].get('narrative_person'):
            book_person = str(person).strip()
            lines.append('上章人称：' + book_person)
    if project := format_project_card_prose(payload.get('project_card_reference'), compact_concept_guide=True):
        lines.append(project)
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig4a = extract_routing_signals_from_payload(payload)
    try:
        from nw.director_lens import format_4a_pov_plan_block, infer_chapter_pov_plan
        _pov_plan = infer_chapter_pov_plan(
            detail,
            combo_profile=_sig4a.get('combo_profile'),
            genre_ids=_sig4a.get('genre_ids'),
            book_narrative_person=book_person,
            chapter_index=int(payload.get('chapter_index') or 1),
            paradigm_id=str(_sig4a.get('paradigm_id') or ''),
        )
        if _pov_blk := format_4a_pov_plan_block(_pov_plan):
            lines.append(_pov_blk)
    except Exception:
        pass
    if ref_lines_4a := _render_reference_block(payload):
        lines.append('\n## 本章视角、信息差与伏笔参考资料（04_写章节卡，按需取用）\n' + '\n'.join(ref_lines_4a))
    if pb4a := _nonempty(payload.get('combo_playbook_guidance')):
        lines.append('\n' + pb4a)
    if gkb4a := _nonempty(payload.get('genre_kb_guidance')):
        lines.append('\n' + gkb4a)
    if op_block := render_operational_cards_block(
        'step4',
        substep='4a',
        context_text='\n'.join(lines)[:900],
        limit=3,
        heading='\n## 本章动态操作卡（4A 视角、信息差与知情边界）',
        genre_ids=_sig4a['genre_ids'],
        tropes=_sig4a['tropes'],
        combo_profile=_sig4a['combo_profile'],
        paradigm_id=_sig4a['paradigm_id'],
        rhythm_hint=_sig4a['rhythm_hint'],
        explicit_choice=_sig4a['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        lines.append(op_block)
    if plat4a := _resolve_platform_guidance(payload, 'chapter_card', '4A'):
        lines.append('\n' + plat4a)
    return '\n'.join(lines)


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
    cards = [c for c in payload.get('world_cards') or () if isinstance(c, dict)]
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
    """Give the chapter writer the approved story and the sources that bear on it."""
    from nw.arc_engine import chapter_review_source_evidence
    from nw.context.stage_briefings import compile_plan_briefing

    detail = payload.get('current_detailed_chapter') or {}
    if not isinstance(detail, dict) or not detail.get('event_progression'):
        base_4b = compile_plan_briefing('chapter_card', payload)
        from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
        _sig4_fb = extract_routing_signals_from_payload(payload)
        op4b = render_operational_cards_block(
            'step4',
            substep='4b',
            context_text=base_4b[:900],
            limit=3,
            heading='\n### 本章动态剧本与玩法操作卡（4B 场景因果与节奏）',
            genre_ids=_sig4_fb['genre_ids'],
            tropes=_sig4_fb['tropes'],
            combo_profile=_sig4_fb['combo_profile'],
            paradigm_id=_sig4_fb['paradigm_id'],
            rhythm_hint=_sig4_fb['rhythm_hint'],
            explicit_choice=_sig4_fb['explicit_choice'],
        )
        from nw.xingyue_core import format_xingyue_step_guide
        _xy4b_fb = format_xingyue_step_guide('chapter_card', '4B')
        _parts_4b_fb = [base_4b]
        if op4b:
            _parts_4b_fb.append(op4b)
        if _xy4b_fb:
            _parts_4b_fb.append(_xy4b_fb)
        return '\n'.join(_parts_4b_fb)
    lines = [f"## 本卷已确认的第{payload.get('chapter_index', '')}章《{detail.get('title', '')}》"]
    for key, label in (
        ('event_progression', '本章经过'), ('locations', '卷纲涉及的地点'), ('protagonist_active_task', '主角在办的事'),
        ('protagonist_solo_space', '主角自己的时间与独写片段（可独立成场或自然展开，勿硬塞配角打断）'),
        ('obstacle_and_info_gap', '本章核心阻力与信息差'),
        ('chapter_causal_spine', '卷纲定下的主线'),
        ('narrative_speed_mix', '卷纲已定的详略'), ('event_conditions', '本章行动实际依赖的条件'),
        ('character_dynamics', '校对人物相处时参照的交情'),
        ('chapter_hook', '作者掌握的章尾形势，人物能认出什么以亲历为准'),
        ('offscreen_clock_tick', '同时发生的幕后事'), ('story_time_and_span', '时间'),
        ('stage_engine', '卷纲指定的章型'), ('chosen_craft', '本章选用的手法'),
    ):
        value = detail.get(key)
        if key == 'protagonist_active_task' and not value:
            value = detail.get('protagonist_drive')
        if value:
            rendered = chapter_event_text(value, for_display=True) if key == 'event_progression' else _format_value(value, 1600)
            lines.append(f'{label}：{rendered}')
    if carry := detail.get('chapter_gain_or_shift'):
        lines.extend(['## 下章接续时已经成立的结果（章卡会保存）', _format_value(carry, 1600)])
    director = payload.get('substep_4a_director') or {}
    if isinstance(director, dict) and isinstance(director.get('secondary_pov_beats'), list) and director['secondary_pov_beats']:
        if str(director.get('narrative_person') or '').strip().lower() != 'first':
            sp_txt = '；'.join(
                f"{b.get('pov', '')}（{b.get('beat', '')}）" if isinstance(b, dict) else str(b)
                for b in director['secondary_pov_beats'][:2] if b
            )
            if sp_txt:
                lines.append(f'4A 已授权副视角短场（独立短场，守住该副视角知情边界）：{sp_txt}')
    if isinstance(director, dict) and isinstance(director.get('person_mix_beats'), list) and director['person_mix_beats']:
        pm_txt = '；'.join(
            f"{b.get('mode', '')}（{b.get('beat', '')}）" if isinstance(b, dict) else str(b)
            for b in director['person_mix_beats'][:2] if b
        )
        if pm_txt:
            lines.append(f'4A 已授权显式人称混用独立节点（以 *** 分隔独立分场，不同段混用）：{pm_txt}')
    # Independent review retrieves possible contradictions. A planning request
    # starts with events already approved; coincident terms do not select rules.
    sources = chapter_review_source_evidence(director, detail, [], payload.get('accepted_facts') or [], '', [])
    if facts := sources['recorded_facts']:
        lines.extend(['## 前文已经发生的事实', *(_format_value(row, 300) for row in facts)])
    if active_pr_4b := payload.get('active_promises'):
        pr_lines_4b = [
            f"- 「{_nonempty(pr.get('title') or pr.get('id'))}」：已埋:{_nonempty(pr.get('setup') or pr.get('description'))[:90]}｜待展:{_nonempty(pr.get('payoff') or pr.get('next_step'))[:90]}"
            for pr in active_pr_4b[:8] if isinstance(pr, dict)
        ]
        if pr_lines_4b:
            lines.extend(['## 前文待展开的事件后续与未回收伏笔（本章相关时顺势推进或呼应）', *pr_lines_4b])
    if payload.get('world_cards'):
        lines.append('若需要查某项设定，可先返回 '
                     '{"kb_query":"用自己的话说明要核对什么","world_card":"涉及的设定名称或卡ID","field":"待查栏目"}'
                     '。填世界卡上要查的栏目名，例如 locations（地点）、travel_and_connections（路程）、'
                     'permissions（权限）、physics_and_power_engine（力量法则）、advancement_paths（提升途径）。')
    if tail := payload.get('previous_prose_tail'):
        lines.extend(['## 上章定稿尾段', str(tail)])
    if not (isinstance(director, dict) and director.get('world_cursor_in')):
        wc_prose_4b = str(payload.get('world_cursor_prose') or '').strip()
        if not wc_prose_4b and isinstance(payload.get('world_cursor_in'), dict) and payload['world_cursor_in']:
            from nw.fact_ledger import format_world_cursor_prose
            wc_prose_4b = format_world_cursor_prose(payload['world_cursor_in'])
        if wc_prose_4b:
            lines.extend(['## 上章延续《世界游标》', wc_prose_4b[:900]])
    _gids_4b = list(((payload.get('wizard_preferences') or {}).get('genre_ids') or ()))
    if not _gids_4b and isinstance(payload.get('project_card_reference'), dict):
        from nw.project_card import reference_genre_ids
        _gids_4b = reference_genre_ids(payload['project_card_reference'])
    if _gids_4b:
        from nw.genre_kb_bridge import get_genre_diction_profile
        if get_genre_diction_profile(_gids_4b).get('id') not in ('historical_court', 'xianxia_xuanhuan', 'xuanhuan_fantasy'):
            lines.append('- 时间口径提醒：现代或科幻题材，场景时间请用「清晨/午后/傍晚/入夜/子夜」等自然表述，避免生硬套用古代地支时辰词。')
    if arc_brief := str(payload.get('active_arc_brief') or '').strip():
        lines.append(arc_brief)
    if lock := (payload.get('secret_locks') or {}).get('prompt_block'):
        lines.append(str(lock))
    if forecast := payload.get('adopted_forecast_plan'):
        lines.append('作者已采纳的后续安排：' + _format_value(forecast, 600))
    if project := format_project_card_prose(payload.get('project_card_reference'), compact_concept_guide=True):
        lines.append(project)
    # The volume chose the craft; carry that choice to this chapter. Unselected
    # library examples are available for lookup and do not add events to the book.
    chosen = str(detail.get('chosen_craft') or payload.get('step3_chosen_craft') or '')
    methods = [name.strip() for name in re.split(r'[+＋、；;|]', chosen) if name.strip()]
    refs = dict(payload)
    for key in ('corpus_method_references', 'deconstruct_method_references'):
        refs[key] = [
            item for item in payload.get(key) or () if isinstance(item, dict)
            and any(name in str(item.get('key') or item.get('title') or '') for name in methods)
        ]
    lines.extend(_render_reference_block(refs))
    if pb4b := _nonempty(payload.get('combo_playbook_guidance')):
        lines.append('\n' + pb4b)
    if gkb4b := _nonempty(payload.get('genre_kb_guidance')):
        lines.append('\n' + gkb4b)
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    _sig4b = extract_routing_signals_from_payload(payload)
    if op_block := render_operational_cards_block(
        'step4',
        substep='4b',
        context_text='\n'.join(lines)[:900],
        limit=3,
        heading='\n## 本章动态剧本与玩法操作卡（4B 场景因果与节奏）',
        genre_ids=_sig4b['genre_ids'],
        tropes=_sig4b['tropes'],
        combo_profile=_sig4b['combo_profile'],
        paradigm_id=_sig4b['paradigm_id'],
        rhythm_hint=_sig4b['rhythm_hint'],
        explicit_choice=_sig4b['explicit_choice'],
        include_combo_block=not _has_pre_fed_combo_ref(payload),
    ):
        lines.append(op_block)
    if not _has_pre_fed_combo_ref(payload):
        from nw.skill_loader import render_genre_skill_block
        _gs4b, _ = render_genre_skill_block(
            'step4', combo_profile=_sig4b['combo_profile'], genre_ids=_sig4b['genre_ids'],
            paradigm_id=_sig4b['paradigm_id'], compact=True,
        )
        if _gs4b:
            lines.append(_gs4b)
    if plat4b := _resolve_platform_guidance(payload, 'chapter_card', '4B'):
        lines.append('\n' + plat4b)
    return '\n'.join(lines)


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
                ('compressed_skip', ('skip_before', 'offscreen_skip')),
                ('state_delta', ('result_delta', 'irreversible_delta')),
                ('bridge_in', ('transition_in', 'time_and_scene_bridge', 'opening_bridge')),
                ('scene_header', ('header', 'time_and_location', 'location_and_atmosphere')),
                ('scene_pov', ('pov_char', 'viewpoint_char', 'scene_pov_id')),
                ('scene_pov_mode', ('pov_mode', 'perspective_mode', 'scene_narrative_person')),
                ('scene_craft', ('craft', 'scene_technique', 'writing_craft', 'beat_craft')),
                ('camera_direction', ('camera_notes', 'lens_direction', 'shot_plan')),
                ('cast_alive_state', ('present_and_intent', 'cast_and_intent', 'characters_and_intent', 'present_characters')),
                ('action_and_natural_turn', ('action_and_drama_flow', 'drama_flow', 'events', 'action_flow', 'story_flow', 'plot')),
                ('protagonist_inner_shift', ('inner_shift', 'pov_inner_shift')),
                ('causal_order_note', ('causal_order', 'sensory_causal_order')),
                ('turn_lens_and_foreshadow', ('lens_and_foreshadow',)),
                ('rule_in_action', ('world_exposition_slot', 'exposition_slot', 'lore_exposition', 'background_slot')),
                ('key_plot_actions', ('key_actions', 'plot_actions')),
                ('concrete_anchors', ('scene_anchors', 'sensory_anchors', 'anchors')),
                ('focus_and_omission', ('pacing_and_skip_notes', 'pacing_notes', 'rhythm_and_skip', 'skip_notes')),
                ('dialogue_filter_result', ('dialogue_filter', 'dialogue_pruning')),
                ('dialogue_register_and_subtext', ('dialogue_subtext_anchors', 'dialogue_anchors', 'subtext', 'dialogue_focus', 'key_dialogues')),
                ('exit_momentum', ('scene_exit_state', 'exit_state', 'ending_state', 'aftermath')),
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
            if len(row_sc) > 1:
                clean_script.append(row_sc)
        from nw.first_principles_compiler import compile_step4c_script_list
        out['chapter_script'] = compile_step4c_script_list(
            clean_script,
            narrative_person=str(out.get('narrative_person') or 'third_limited'),
            is_opening_chapter=(int(out.get('chapter_index') or 0) == 1),
            forbidden_terms=(
                out.get('forbidden_spoiler_terms')
                if isinstance(out.get('forbidden_spoiler_terms'), list)
                else None
            ),
        )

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
        'track_focus', 'pruned_non_essentials', 'characters', 'inherits_from', 'time_and_span', 'location',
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
