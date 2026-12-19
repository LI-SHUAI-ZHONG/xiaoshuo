"""Material-Driven Sub-Step Production Pipeline for Steps 1–5 (Plan A).

Preserves 100% of static materials (`materials_by_step/` + 板块127), all 4 craft pillars
(`world`, `cast`, `plot_pacing`, `voice`), `PRE_WRITE_CRAFT_GUIDE`, `combo_playbook`, and
all `library.db` dynamic craft assets — routing EACH material bucket to the exact sub-step
where it translates upstream facts into concrete story/card/outline/chapter/prose work:

  Step 1 (`book_outline`):    1A 全书设计纲要 → 世界 → 核心人物 → 初始关系 → 1B 大纲
  Step 2 (`story_cards`):     人物大纲、关系演进、世界变化与新增资料（旧任务保留 2A/2B/2C）
  Step 3 (`volume_outline`):  3A 完整卷纲和近期分章 → 3B 首批章纲 → 3C 滚动章纲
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

from nw import chapter_planning, world_handoff
from nw.chapter_sources import local_cast_lines, select_sources
from nw.book_design import DESIGN_OWNED, design_values, outline_view, story_delivery_issues, validate_design_decisions
from nw.book_proposal import AUTHOR_ROLE, DESIGN_SCOPE, PROPOSAL_SPEC, has_content, validate_proposal
from nw.cards import CHARACTER_TEXT_FIELDS
from nw.cast_outline_design import BOOK_CAST_FORMAT, OUTLINE_FORMAT, OUTLINE_TASK, outline_revisions
from nw.cast_relations import canonical_relations, offscreen_rows, relation_entries, supplement_relations, validate_relation_plan
from nw.character_delivery import card_format, character_method, substantive
from nw.context.briefing_compiler import _format_value
from nw.story_threads import arc_lines, ids as subplot_ids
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


def _flatten_rich_value(val: Any, max_len: int | None = 560) -> str:
    """Render nested values. Only briefings impose excerpt limits, never card storage."""
    if val is None:
        return ''
    if isinstance(val, str):
        return val.strip()[:max_len]
    if isinstance(val, bool):
        return '是' if val else '否'
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, list):
        parts = [_flatten_rich_value(x, min(220, max_len) if max_len is not None else None)
                 for x in (val[:8] if max_len is not None else val)]
        return '；'.join(p for p in parts if p)[:max_len]
    if isinstance(val, dict):
        if not val:
            return ''
        parts: list[str] = []
        for sk, sv in val.items():
            sub_txt = _flatten_rich_value(sv, min(240, max_len) if max_len is not None else None)
            if not sub_txt:
                continue
            lbl = _RICH_KEY_LABELS.get(str(sk).strip(), str(sk).strip())
            parts.append(f'{lbl}：{sub_txt}')
        return '；'.join(parts)[:max_len]
    return str(val).strip()[:max_len]


def chapter_event_text(value: Any, *, for_display: bool = False) -> str:
    """Keep the paragraph structure of a chapter outline; older callers consume a string."""
    if isinstance(value, list):
        paragraphs = [item.strip() if isinstance(item, str) else _flatten_rich_value(item, None) for item in value]
        return '\n\n'.join(paragraph for paragraph in paragraphs if paragraph)
    if isinstance(value, str):
        return re.sub(r'(?<=[。！？])；', '\n\n', value.strip()) if for_display else value.strip()
    return _flatten_rich_value(value, None)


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
# STEP 1 SUB-STEPS (1A 全书设计纲要 → 世界、核心人物、初始关系 → 1B 大纲)
# ══════════════════════════════════════════════════════════════════════════════

_DESIGN_FIELDS = (
    '返回 JSON。title 填书名，contract_summary 放完整可读的全书设计纲要。下面各项从设计稿中提取，供后续按需查阅。\n'
    'reader_promise 读者期待，core_selling_point 核心卖点，combo_design_blueprint 按项目卡原名说清所选流派的配合。\n'
    'protagonist_daily_life_base 故事起点的生活处境，protagonist_want 主线要争取的结果，'
    'protagonist_payoff_dna 可依靠的本领、成长余地与局限，core_conflict_direction 长期矛盾，no_easy_exit 尚且不能解决的难处。'
    '已选金手指时，golden_finger 写实际用途、使用条件和边界。无外挂时将真正的优势写入 protagonist_payoff_dna。\n'
    'story_drive_mode 贯穿全书的发展方向，ending_tone 结局基调。按书的需要补充 world_factions_and_stakes（力量、机会与资源归谁掌握）、'
    'antagonist_force_direction（相反立场的根据）、core_mystery_and_symbol（作者掌握的真相与可被发现的线索）。'
)

SUB1A_CONTRACT_PROMPT = (
    '你是这部小说的作者，负责把立项书扩写成全书设计纲要。作者已定的内容和立项中的看点是起点，'
    '其余创意由你决定。用设定说明交代本书的独特条件，交给世界与人物设计。\n'
    '挑最有意思、又最难同时写好的几处想透。设想这里的人平日怎样生活，凭什么得到机会。'
    '书里独特的优势究竟给人什么不同的可能？有特殊本领时，设计其原理、适用条件、实际用途、开发潜力、代价和局限。'
    '把几种玩法放在同一条路上试，选最能让它们互相成就的构想。\n'
    '按本书的需要自拟小标题。沿着主线写出起初能争到什么，实力、关系或世道变了以后又有什么新的可能，'
    '最初的期待兑现后，这本书凭什么还能一路写到结局。把本书的条件写透，留给世界和人物设计确定具体环境与身世，大纲再创作实际遭遇和转折。\n'
    + _DESIGN_FIELDS
)

# Retained for existing combined requests. Studio creates a separate proposal for new books.
SUB1A_PROPOSAL_PROMPT = (
    AUTHOR_ROLE + '本次由 1A 一并完成立项和全书设计，供世界、人物和大纲设计使用。\n'
    + DESIGN_SCOPE + PROPOSAL_SPEC + '\n将五节标题和立项内容完整写入 contract_summary 字符串。\n' + _DESIGN_FIELDS
)

BOOK_STAGE_FORMAT = (
    '大纲原文只写一份，放入 story_segments 数组。依发生顺序分段，每段用 title 标明阶段，story 写连贯的这段大纲，'
    'volume_indices 标明交给第几卷，例如 [1]，event_ids 引用本段已有的主角事件编号。'
    '一卷可接多段。同一件大事跨卷时，在交给下一卷的地方分段，沿用同一事件编号。单卷也从第 1 卷开始。'
    '有卷名或预估章数时可附 volume_roadmap 索引，填 volume_index、title、chapter_span（预计占用的全书起止章号）。程序从各段原文读取全文和分卷内容。\n'
)

SUB1B_OUTLINE_ADDENDUM = (
    '接过立项和全书设计，创作一份从开端到结局的大纲。'
    '从主角起初的生活处境（protagonist_daily_life_base）和本书最值得期待的变化出发。'
    + chapter_planning.BOOK_STORY + '\n'
    '沿着大事的发生及其影响划分阶段。人物各有生活与牵挂，哪些经历在这里开始，'
    '何时改变了主角或世界的走向，最终怎样结束？把关键转折、主要得失和节奏安排写进相应阶段，'
    '各段连读能看清全书的前因后果。具体开场事件与中间波折留给卷纲创作。\n'
    '【交付】返回 JSON。title 是书名。'
    + BOOK_STAGE_FORMAT
    + '以下是从成稿中提取的交接资料。opening_hook 写开端，key_turns 关键转折，choice 影响结果的选择，'
    'ending_direction 最终结果。有人在视野外行动时，可用 macro_events_and_schemes 保存其影响。\n'
    + BOOK_CAST_FORMAT
    + 'world_and_cast_needs 按这些大事写出需要的场所、人物和立场、可用的资源或力量以及谁能调动它们。'
    'opening_arc_promise 写开篇用哪段经历兑现本书看点。按需交代 power_and_world_scale（能力与世界层级）。'
    '已有特殊手段用 golden_finger_tree 写何时可用、代价、上限和拓展条件，沿用全书设计。\n'
    '需要长期跟踪时，可从同一稿提取 sub_arcs 索引，保留 id、title、kind、trigger_and_person（缘起）、'
    'foreshadow_and_conflict（关键变化）、protagonist_benefit（主角的实际得失或所受影响）、main_line_return（归宿），'
    'volume_indices、main_event_ids、event_ids、cast_ids、thread_ids 引用已有卷次、主角事件、人物事件、人物和场外线。'
    '主线和感情线的关键选择彼此牵动时，可用 dual_climax_plan 说明。'
)


SUB1B_OUTLINE_SYSTEM_PROMPT = '你是本书作者，正在制作 1B 大纲。\n' + SUB1B_OUTLINE_ADDENDUM


def validate_sub1a_contract(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('1A 全书设计纲要必须是 JSON 对象')
    summary = data.get('contract_summary')
    if not isinstance(summary, str) or not has_content(summary):
        raise ValueError('请用 contract_summary 交付完整的立项或全书设计文本。')
    values = design_values(data)
    missing = [key for key in ('protagonist_want', 'core_conflict_direction', 'core_selling_point', 'no_easy_exit')
               if not has_content(values.get(key))]
    if missing:
        raise ValueError('请从全书设计中补齐缺少的内容　' + '、'.join(missing))


def validate_sub1a_design(
    data: dict[str, Any], *, reference: dict | None = None, complete: bool = True,
) -> None:
    validate_sub1a_contract(data)
    validate_design_decisions(data, reference, complete=complete)
    if _nonempty(design_values(data)['core_selling_point']).strip('。！') in _GENERIC_PITCH_CLICHE_MARKERS:
        raise ValueError('请用 core_selling_point 说明本书独有的吸引力。')


def validate_sub1a_proposal(
    data: dict[str, Any], *, reference: dict | None = None, complete: bool = True,
) -> None:
    from nw.project_intent import selected_tropes
    validate_sub1a_design(data, reference=reference, complete=complete)
    validate_proposal(data['contract_summary'], trope_names=tuple(name for _, name in selected_tropes(reference)))


def _resolve_platform_guidance(payload: dict[str, Any] | None, step_id: str, substep: str = '') -> str:
    parts: list[str] = []
    try:
        from nw.xingyue_core import format_xingyue_step_guide
        if xy := format_xingyue_step_guide(step_id, substep):
            parts.append(xy)
    except Exception:
        pass
    try:
        from nw.plot_pacing_specs import format_bagu_step_guidance
        if bg := format_bagu_step_guidance(payload, step_id, substep):
            parts.append(bg)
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


def _story_value(value: Any) -> str:
    """A design artifact can contain nested facts with the same title and different effects."""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False) if value else ''
    return _nonempty(value)


def _outline_author_input(payload: dict[str, Any], *, stage: str = 'proposal') -> str:
    from nw.project_intent import author_brief_text, render_project_intent

    brief = payload.get('brief') if isinstance(payload.get('brief'), dict) else {}
    reference = payload.get('project_card_reference')
    if not reference and isinstance(prefs := payload.get('wizard_preferences'), dict):
        reference = {'combo_profile': prefs.get('combo_profile') or prefs.get('combo'), 'length_preferences': prefs,
                     'genres': [{'id': gid} for gid in prefs.get('genre_ids') or ()]}
    idea = author_brief_text(reference, _nonempty(brief.get('text')))
    constraints = _nonempty(brief.get('constraints'))
    sections = ['## 一、立项核心与已选定方向' if payload.get('approved_direction') else '## 一、立项核心与作者硬约束']
    if project := render_project_intent(reference, supplied_text=idea + '\n' + constraints, stage=stage):
        sections.append(project)
    if idea:
        sections.append('本书构想\n' + idea)
    if constraints:
        sections.append('作者硬约束\n' + constraints)
    direction = payload.get('approved_direction')
    if isinstance(direction, dict):
        direction = direction.get('candidate', direction)
    if isinstance(direction, dict):
        direction = {k: v for k, v in direction.items() if k not in ('id', 'candidate_id', 'sha256')}
        if set(direction) == {'text'}:
            direction = direction['text']
    if chosen := _story_value(direction):
        sections.append('作者已确认的立项书原文\n' + chosen)
    elif (proposal := payload.get('project_proposal')) and isinstance(proposal, str):
        sections.append('上一步交付的立项书原文\n' + proposal)
    if isinstance(lc := payload.get('length_context'), dict) and lc.get('available_tiers'):
        sections.append('可选篇幅档位（供 length_plan 选定一档）\n' + _story_value(lc))
    return '\n'.join(sections)


def _story_scale(payload: dict[str, Any]) -> tuple[bool, bool]:
    """Short and relationship-driven books have their own sense of scale."""
    reference = payload.get('project_card_reference') or {}
    card = reference.get('card', reference)
    prefs = payload.get('wizard_preferences') or {}
    length = card.get('length_preferences') or prefs
    mode = card.get('story_drive_mode') or prefs.get('story_drive_mode')
    return ((length.get('length_mode') or prefs.get('length_mode')) == 'micro_short',
            mode in ('romance_driven', 'emotion_driven', 'slice_living_driven'))


def _outline_references(payload: dict[str, Any], context: str, *, fusion: bool = False) -> list[str]:
    """Story examples and writing techniques belong to the plot outline alone."""
    substep = '1B'
    from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
    from nw.project_intent import combination_example

    sections = []
    signals = extract_routing_signals_from_payload(payload)
    short, intimate = _story_scale(payload)
    has_design = payload.get('approved_direction') or payload.get('substep_1a_contract') or payload.get('book_contract')
    example = '' if has_design or payload.get('combo_playbook_guidance') else combination_example(signals['combo_profile'])
    if example:
        sections.append(example)
    for key in ('combo_playbook_guidance', 'genre_kb_guidance'):
        if key == 'genre_kb_guidance' and (short or intimate):
            continue
        if (guidance := _nonempty(payload.get(key))) and guidance not in sections:
            sections.append(guidance)
    from nw.xingyue_core import format_xingyue_step_guide
    from nw.platform_channels import format_platform_step_guidance, resolve_platform_channel_from_payload

    if short:
        sections.append('本书是短篇。集中写一件能改变人物去留、关系或生活的事，写透结果，单卷交付。')
        return sections
    if intimate:
        sections.append('这段故事的分量在于人物想和谁过怎样的生活。概述各自为此做了什么，哪件事改变了关系，又影响了谁后来的选择。')
        return sections
    sections.append(format_xingyue_step_guide('book_outline', substep))
    platform = _nonempty(payload.get('platform_step_guidance')) or format_platform_step_guidance(
        resolve_platform_channel_from_payload(payload), 'book_outline', substep=substep,
    )
    if platform:
        sections.append(platform)
    if payload.get('candidate_book_outline'):
        return sections
    from nw.book_methods import outline_reading
    selected = outline_reading(payload)
    sections.extend(selected)
    if selected or example or _has_pre_fed_combo_ref(payload):
        return sections
    if cards := render_operational_cards_block(
        'step1', substep=substep.lower(), context_text=context,
        limit=2 if fusion else 1, compact=True, include_library_cards=False,
        heading='### 本步可参考的写法',
        genre_ids=signals['genre_ids'], tropes=signals['tropes'],
        combo_profile=signals['combo_profile'], paradigm_id=signals['paradigm_id'],
        rhythm_hint=signals['rhythm_hint'], explicit_choice=signals['explicit_choice'],
        include_combo_block=False,
    ):
        sections.append(cards)
    return sections


def compile_sub1a_briefing(payload: dict[str, Any]) -> str:
    from nw.platform_channels import format_platform_step_guidance, resolve_platform_channel_from_payload

    sections = [_outline_author_input(payload, stage='1A')]
    short, intimate = _story_scale(payload)
    if short or intimate:
        if note := _nonempty(payload.get('combo_playbook_guidance')):
            sections.append(note)
        return '\n\n'.join(sections)
    platform = _nonempty(payload.get('platform_step_guidance')) or format_platform_step_guidance(
        resolve_platform_channel_from_payload(payload), 'book_outline', substep='1A',
    )
    # Explicit notes on frozen requests remain readable. New requests draw
    # genre and playbook choices from the project card, without scene templates.
    for note in (platform, payload.get('combo_playbook_guidance'), payload.get('genre_kb_guidance')):
        if (value := _nonempty(note)) and value not in sections:
            sections.append(value)
    return '\n\n'.join(sections)


def format_contract_for_sub1b(contract: dict[str, Any], payload: dict[str, Any] | None = None) -> str:
    if not isinstance(contract, dict) or not contract:
        return ''
    labels = {
        'contract_summary': '全书设计纲要', 'title': '暂定书名',
        'core_selling_point': '核心卖点', 'reader_promise': '读者期待',
        'protagonist_daily_life_base': '主角的生活', 'protagonist_want': '贯穿全书的追求',
        'opening_hook': '开篇发生的事', 'no_easy_exit': '主角为何要亲自面对',
        'golden_finger': '特殊能力及局限', 'protagonist_payoff_dna': '性格与本领',
        'core_conflict_direction': '贯穿全书的矛盾', 'antagonist_force_direction': '主要阻力',
        'combo_design_blueprint': '流派组合在故事中的作用', 'genre_fusion_plan': '多类型融合',
        'story_drive_mode': '故事主驱动', 'ending_tone': '结局基调',
        'dual_climax_plan': '主线与感情线的交汇', 'world_factions_and_stakes': '世界与各方利益',
        'core_mystery_and_symbol': '核心悬念与载体', 'first_30_payoff_ladder': '原定开篇进程',
    }
    lines = ['## 子步骤 1A 全书设计纲要与创作选择']
    for key in dict.fromkeys([*labels, *contract]):
        if value := _story_value(contract.get(key)):
            lines.append(f'{labels.get(key, key)}\n{value}')
    combination = contract.get('genre_fusion_plan') or contract.get('combo_design_blueprint')
    context = '大纲 交接 建卡清单 ' + ('多类型 融合 主次边界 ' + _story_value(combination) if combination else '')
    lines.extend(_outline_references(payload or {}, context, fusion=bool(combination)))
    return '\n\n'.join(lines)


def compile_sub1b_briefing(payload: dict[str, Any]) -> str:
    """Compile only after project, platform and genre routing, including on a resumed call."""
    sections = [_outline_author_input(payload, stage='1B')]
    if contract := payload.get('substep_1a_contract') or payload.get('book_contract'):
        sections.append(format_contract_for_sub1b(contract, payload))
    else:
        sections.extend(_outline_references(payload, '全书主线 ' + sections[0]))
    if opening := payload.get('opening_design'):
        from nw.story_order import opening_for_outline
        sections.append(opening_for_outline(opening))
    if isinstance(candidate := payload.get('candidate_book_outline'), dict):
        sections.append('## 待核对的完整大纲原稿\n' + _story_value(candidate))
        repair = 'outline_upgrade_issues' in payload
        issues = payload.get('outline_upgrade_issues' if repair else 'substance_issues') or []
        if issues:
            sections.append('## 本稿需要核对的问题\n' + '\n'.join('- ' + str(issue) for issue in issues))
        if repair:
            sections.append('保留原稿中成立的故事和人物身份，修复上述问题及受影响的前后情节，交付修订后的完整大纲。')
    return '\n\n'.join(sections)


def merge_book_outline_with_contract(contract: dict[str, Any] | None, outline: dict[str, Any]) -> dict[str, Any]:
    outline = outline_view(outline)
    if not isinstance(contract, dict) or not contract:
        return outline
    contract = design_values(contract)
    merged = dict(outline)
    if summary := _nonempty(contract.get('contract_summary')):
        merged['contract_summary'] = summary
    if not _nonempty(merged.get('title')) and _nonempty(merged.get('book_title')):
        merged['title'] = _nonempty(merged.get('book_title'))
    for src_k, dst_k in (
        ('title', 'title'),
        ('core_selling_point', 'core_selling_point'),
        ('reader_promise', 'reader_promise'),
        ('no_easy_exit', 'no_easy_exit'),
        ('opening_hook', 'opening_hook'),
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
        if not merged.get(dst_k) or (src_k in DESIGN_OWNED and has_content(raw_v)):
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
                merged[dst_k] = _story_value(raw_v)
    # Bridge nested Step 1A contract keys (e.g. Gemini-4's system_and_cheat_design / opening_hook_and_conflict)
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
    '你是本书作者，正在做子步骤 2A。读完整篇剧情、全书各阶段的故事和各卷范围，设计一个主角还没到场也会自己运转的世界。'
    '从开端到结局，哪些地方、制度、行业、力量和往来方式使这些大事成为可能？人们靠什么过日子，谁掌握资源和机会，各方会为自己做些什么？'
    '同一件事，为什么有人办得到，有人连门路都不知道？随着局势和能力的变化，后来的人又有哪些新选择？'
    '沿用作者和 1A 的设定，对照 world_and_cast_needs，自行创造缺少的条件。眼前要用的地方再写实办事需要的资格、路程或价钱。'
    '人物沿用大纲已有姓名或身份称呼与编号，未定名者留给 2B。\n'
    '交付 JSON 的 world_cards 数组，每张卡有 id、title。用 text 连贯讲清本书世界怎样运转、在大事前后怎样变化，'
    '相关资料按实际需要分卡，选用下列栏目。\n'
    '规则与资源　rule、limits、cost、resources、permissions 写明实际可行的条件和代价。'
    '涉及职业、特殊能力与成长时，用 professions_and_classes、physics_and_power_engine、advancement_paths 写明来历、使用与进阶。\n'
    '人物所处的世界　locations、travel_and_connections、scene_visuals、opening_and_scene_world_anchors 分别记录地点、可达性、可辨认的地貌与建筑特征、开篇所需常识。'
    'time_and_terminology、history、lore_exposition_seeds、exploration_hooks 可保留术语、过往、待揭示的来历和探索线索。\n'
    '各方利益　factions_and_hierarchy、structural_tension 写各方靠什么立足、彼此怎样牵制。current_state 记开篇已经形成的局面，'
    'world_autonomous_events 写主角不在时谁还会做什么，何时会影响他人的机会或生活。'
)


SUB2B_CAST_PROMPT = (
    '你是本书作者，正在做子步骤 2B，给大纲中的人物写人物卡和人物大纲。\n'
    + OUTLINE_TASK
    + '读完大纲及分卷安排和 2A 世界卡。把大纲里一句带过的经历发展为人物大纲中的事件。'
    '检查各方背后真正作决定的人，依各人从开篇到远期实际经历的事决定分量。'
    '按本次指定名单交稿。未分批时为 core_cast 逐人建卡，按故事需要补常驻配角。沿用大纲编号、已定姓名和首次介入阶段。'
    '标为待定名的人沿用原 id，在 name 给出正式姓名。身份称呼与正式姓名指同一人，不要另建一张卡。\n'
    + OUTLINE_FORMAT
    + card_format()
)


SUB2C_RELATIONS_PROMPT = (
    '你在做【第 2 步·子步骤 2C：核心人物关系网与主角视线外暗流】（cast-relations-v2）。\n'
    '把同一时期的世界条件、各人的大纲与全书大纲对照。概述双方原本各自所求、介入同一件事的缘由、掌握的消息及各自采取的行动。'
    '补出双方做法如何相互影响、事情如何收场。写清由此形成的关系、仍有的信息差和这层交情后来改变了哪次选择。'
    '同一件事沿用同一 event_id 和客观结果，区分事情发生、各人得知和后果进入主线的时间。'
    '若有人凭当时的能力或所知做不出那个选择，找到最早说不通之处，在保留已定事实的前提下修正这段经历。\n'
    '按 2A 世界卡和 2B 人物卡写，沿用人物 id 与 name。\n'
    '逐个核对核心人物共同的交集，含以后各卷才登场的人。双方有往来，保留 2B 已写的方向，补齐甲看乙、乙看甲两条关系，按开局已有的交情、消息来源和误判写各自的态度，'
    '说清信到哪一步、愿替对方做什么。将来才认识的写 strangers_at_ch1 和相识契机。'
    '若只是各自在场外影响同一件事，沿用 2B 交集中的 knowledge 区分所知，缺什么再补什么。单人、无关者及过场人物无需凑对。\n'
    '若判断会改变，在 evolution_path 交代缘由，分阶段变化用 attitude_evolution_stages 写出触发事件与生效时间。'
    '需要后续跟进的场外行动写在 npc_autonomous_events，交代谁为自己的目的做了什么、改变谁的处境。'
    '几个人在别处共同办事，可以只影响他们自己的生活，留在同一条场外经过里。消息传回或影响主线时再写来路。'
    '确有对手布局才写 villain_schemes，交代图谋、行动与破绽。没有相应内容的数组留空。\n'
    '需要补充时，在 character_outline_updates 逐人写 character_id 和 character_outline 内有变化的字段。'
    'personal_events 与 encounters 分别按原 event_id 补写。个人事件使用全书唯一的 P-人物id-序号，'
    '同一交集各人共用 X-编号。只在确有牵连时用 personal_event_ids 引用本人的个人事件。'
    '有主角事件表时，按当时的事核对 main_event_ids、time_id 和每人的 knowledge。'
    '同时行动、被提及或事后才知道结果，都不能直接当作已相识、亲历或当时已知。'
    '新增事件写全 event_id、stage、action、effect，交集另写 basis。'
    '相关场外行动用 thread 指向 npc_autonomous_events 或 villain_schemes 的 id。几个人一起办自己的事，可以各用自己的 P 引用同一条 thread。'
    '可补知识范围 knowledge、去向 destination 和再入条件 return_if。保留大纲已定的事，无需补充时交空数组。\n'
    '只输出合法 JSON：{"character_relations": [{"character_id": "char_1", "character_name": "甲", '
    '"asymmetric_relations": [{"target_id": "char_2", "target_name": "乙", "counterparty_camp": "乙的立场", '
    '"initial_status": "strangers_at_ch1|existing_bond|existing_grudge", "connection_event": "何时因何事件建联或爆发转折", '
    '"perceived_tier": "我眼中对方的位阶", "surface_attitude": "当面态度与礼数", "true_attitude": "他怎么看对方，和当面态度可以一致", '
    '"trust": "信任程度", "shared_history": "开篇前已有实证往事（若陌生填无）", '
    '"knows_about_target": "我知道什么、误判了什么", "knowledge_source":"亲历、谁告知或尚未获知", '
    '"evolution_path": "什么使我改变看法", "attitude_evolution_stages":[{"event_id":"X-01","time_id":"T-01",'
    '"trigger":"何事改变判断","before":"之前的态度","after":"之后愿意做到哪一步"}]}]}, '
    '{"character_id":"char_2","character_name":"乙","asymmetric_relations":[{"target_id":"char_1","target_name":"甲",'
    '"initial_status":"开局关系","shared_history":"乙记得的往事","connection_event":"双方相遇或转折",'
    '"perceived_tier":"乙眼中的甲","surface_attitude":"乙当面如何","true_attitude":"乙内心如何","trust":"乙愿托付什么",'
    '"knows_about_target":"乙知道和误判了什么","knowledge_source":"乙从何得知"}]}], '
    '"villain_schemes": [{"id": "scheme_1", "title": "暗线名", "mastermind_id": "char_x", "mastermind_name": "主谋名", '
    '"motive_and_obsession": "利益诉求与前因", "target_and_stakes": "涉及的资源/名额/对象", '
    '"stages": "暗中有哪些进展", "exposure_weakness": "从哪里可能看出破绽", "trigger_window": "什么情况下会行动"}], '
    '"npc_autonomous_events": [{"id": "npc_ev_1", "title": "自主事件名", "actors": ["char_2"], "faction_stance": "各自立场", '
    '"trigger_window": "触发阶段", "offscreen_actions": "主角不在场时各方自主推进的行动", '
    '"world_impact": "对他人生活或局势的影响", "convergence_impact": "与主线确有交集时才写影响如何传到"}], '
    '"independent_subplot_arcs": [], "character_outline_updates": [{"character_id":"char_2","character_outline":'
    '{"personal_events":[{"event_id":"P-char_2-01","thread":"npc_ev_1","effect":"个人事务的结果"}],'
    '"encounters":[{"event_id":"X-01","effect":"此人的行动如何影响这件事"}]}}]}。'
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
        ('opening_and_scene_world_anchors', ('opening_anchors',), 480),
        ('lore_exposition_seeds', ('exposition_seeds', 'world_lore_seeds', 'faction_lore', 'lore_seeds'), 480),
        ('scene_visuals', ('visuals', 'atmosphere', 'stage_visuals', 'sensory_details', 'environment', 'scene_atmosphere', 'visual_anchor'), 480),
        ('factions_and_hierarchy', ('social_layers', 'factions', 'hierarchy', 'power_structure', 'social_hierarchy', 'organizations', 'class_structure'), 420),
        ('resources', ('resource_circulation', 'economy', 'key_resources', 'cultivation_resources', 'scarce_resources'), 380),
        ('history', ('world_history',), 420),
        ('current_state', ('opening_state', 'world_state'), 420),
        ('time_and_terminology', ('terminology', 'realm_system', 'power_ladder', 'calendar', 'realm_tiers'), 360),
    )
    for dst, aliases, cap in field_aliases:
        if dst not in ('id', 'title'):
            cap = None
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
            if flat := _flatten_rich_value(out.get(ak), None):
                out['text'] = flat
                break
    if not _nonempty(out.get('text')):
        summary_bits = [
            f'{lbl}：{out[k]}'
            for k, lbl in (
                ('rule', '核心机制'), ('locations', '地点方位'), ('scene_visuals', '环境辨识特征'),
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
    return canonical_relations(raw_rels, name_by_id)


def normalize_arc_milestones(raw: Any) -> list[dict[str, Any]]:
    """Accept both historical growth formats and retain each change and its evidence."""
    if not isinstance(raw, list):
        return []
    milestones = []
    has_status = False
    for item in raw:
        row = {'stage': item} if isinstance(item, str) else item
        if not isinstance(row, dict):
            continue
        stage = next((text for key in ('stage', 'change', 'shift')
                      if (text := _flatten_rich_value(row.get(key), None))), '')
        if not stage:
            continue
        status = row.get('status')
        if status in ('planned', 'pending', 'active', 'done'):
            has_status = True
        if status not in ('planned', 'active', 'done'):
            status = 'planned'
        milestones.append({**row, 'stage': stage, 'trigger': _flatten_rich_value(row.get('trigger'), None),
                           'status': status})
    if milestones and not has_status:
        milestones[0]['status'] = 'active'
    return milestones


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

    # Preserve a nested source alongside its readable value for text-only consumers.
    str_bridges: tuple[tuple[str, tuple[str, ...]], ...] = (
        ('want', ('core_motivation', 'core_desire', 'motivation', 'desire', 'goal', 'core_want')),
        ('speech_and_habits', ('tone_and_habits', 'speaking_style', 'speech_style', 'voice_and_habits', 'habits', 'behavioral_anchor')),
        ('fear_and_bottom_line', ('flaw_or_weakness', 'vulnerabilities', 'weakness', 'fear', 'bottom_line', 'blind_spots_and_flaws')),
        ('ability_limits', ('capabilities_and_constraints', 'abilities', 'hard_constraints', 'power_and_limits', 'combat_style')),
        ('knowledge_scope', ('cognition_and_information', 'knowledge', 'information_boundary', 'known_and_unknown')),
        ('public_knowledge_scope', ('observable_knowledge_scope', 'tier_knowledge_domain', 'judging_yardstick')),
        ('cognitive_baseline', ('old_world_baseline', 'experience_baseline')),
        ('moral_stance', ('faction_stance', 'alignment', 'stance')),
        ('attitudes_by_tier', ('relation_register', 'tiered_attitudes', 'speech_by_relation')),
        ('ongoing_affairs', ('current_affairs', 'personal_business', 'daily_business', 'current_errand')),
        ('daily_life_and_routine', ('personal_life', 'daily_routine', 'living_habits', 'home_and_routine', 'daily_life_routine')),
        ('personal_key_events', ('own_key_events', 'personal_events', 'character_key_events', 'personal_plot_line')),
        ('world_cognition', ('world_view', 'cognition_world', 'world_knowledge')),
        ('advancement_cognition', ('upgrade_cognition', 'cultivation_cognition', 'progression_cognition')),
        ('resource_cognition', ('cognition_resource', 'resource_sense', 'treasure_sense')),
        ('goal_cognition', ('purpose_cognition', 'intent_cognition', 'interest_cognition')),
        ('identity_expertise', ('role_expertise', 'professional_cognition', 'domain_expertise', 'status_knowledge')),
        ('initial_distance_to_protagonist', ('initial_distance', 'starting_distance', 'first_meet_attitude')),
        ('interaction_etiquette_and_tactics', ('dialogue_etiquette', 'etiquette_and_tactics', 'consultation_style')),
        ('values_and_worldview_scale', ('values_scale', 'worldview_values', 'value_system', 'three_views')),
        ('high_value_pursuit', ('current_desires', 'desires_and_pursuits', 'value_pursuit', 'aspirations')),
        ('disdained_and_despised', ('dislikes', 'disdain_and_hate', 'despised_things', 'hates_and_disdains')),
        ('obsession_or_distortion', ('obsession', 'core_obsession', 'ideological_distortion', 'inner_obsession', 'fixation')),
        ('ooc_redline', ('ooc_redlines', 'redlines', 'taboos', 'consistency_redline')),
        ('world_binding', ('world_rule_bindings', 'bound_world_rules', 'rule_bindings')),
        ('life_background', ('background', 'life_history', 'daily_life', 'social_circle', 'origin')),
        ('decision_and_bias', ('trigger_conditions', 'decision_style', 'cognitive_bias')),
    )
    for dst, aliases in str_bridges:
        _promote_first(out, dst, aliases)
    details = dict(out['character_details']) if isinstance(out.get('character_details'), dict) else {}
    for key in CHARACTER_TEXT_FIELDS:
        value = out.get(key)
        if isinstance(value, (dict, list)) and value:
            details[key] = value
            out[key] = _flatten_rich_value(value, None)
    attitudes = out.get('bound_attitudes')
    if attitudes:
        entries = attitudes if isinstance(attitudes, list) else [attitudes]
        if isinstance(attitudes, dict) or any(isinstance(entry, (dict, list)) for entry in entries):
            details['bound_attitudes'] = attitudes
        out['bound_attitudes'] = [s for entry in entries if (s := _flatten_rich_value(entry, None))]
    if details:
        out['character_details'] = details
    if 'arc_milestones' in out:
        out['arc_milestones'] = normalize_arc_milestones(out['arc_milestones'])

    # Combine identity + current_tier / identity_tier -> identity_and_appearance
    if not _nonempty(out.get('identity_and_appearance')):
        id_parts = [
            _flatten_rich_value(out.get(k), None)
            for k in ('identity_tier', 'current_tier', 'identity', 'appearance')
            if out.get(k) not in (None, '', [], {})
        ]
        dedup_id = list(dict.fromkeys(p for p in id_parts if p))
        if dedup_id:
            out['identity_and_appearance'] = '｜'.join(dedup_id)

    # Combine attitude_matrix / hierarchy_attitudes -> operating_code (preserving tiered social behavior!)
    att_bits = [
        _flatten_rich_value(out.get(k), None)
        for k in ('operating_code', 'attitude_matrix', 'hierarchy_attitudes')
        if out.get(k) not in (None, '', [], {})
    ]
    if att_bits:
        operating = att_bits[0]
        for bit in att_bits[1:]:
            if bit and bit not in operating:
                operating = '；'.join(filter(None, (operating, bit)))
        out['operating_code'] = operating

    # Combine behavioral_anchor into speech_and_habits / memory_anchor without losing tone_and_habits!
    if beh := _flatten_rich_value(out.get('behavioral_anchor'), None):
        if not _nonempty(out.get('memory_anchor')):
            out['memory_anchor'] = beh
        elif beh != out.get('memory_anchor') and beh not in str(out.get('speech_and_habits') or ''):
            out['speech_and_habits'] = (str(out.get('speech_and_habits') or '') + '；标志动作：' + beh).strip('；')

    # Bridge high_value_pursuit -> want when want was left empty
    if not _nonempty(out.get('want')) and _nonempty(out.get('high_value_pursuit')):
        out['want'] = _flatten_rich_value(out.get('high_value_pursuit'), None)

    # Synthesize rich character_depth from blind_spots_and_flaws / core_chips / obsession / values if empty
    if not _nonempty(out.get('character_depth')):
        depth_parts: list[str] = []
        if v := _flatten_rich_value(out.get('obsession_or_distortion'), None):
            depth_parts.append(f'深层执念：{v}')
        if v := _flatten_rich_value(out.get('values_and_worldview_scale'), None):
            depth_parts.append(f'价值标尺：{v}')
        if v := _flatten_rich_value(out.get('core_chips'), None):
            depth_parts.append(f'核心筹码：{v}')
        if v := _flatten_rich_value(out.get('blind_spots_and_flaws'), None):
            depth_parts.append(f'盲区与执念：{v}')
        if v := _flatten_rich_value(out.get('trigger_conditions'), None):
            depth_parts.append(f'触发与破局反击：{v}')
        if v := _flatten_rich_value(out.get('vulnerabilities'), None):
            depth_parts.append(f'软肋：{v}')
        if depth_parts:
            out['character_depth'] = '；'.join(depth_parts)

    # Fill life_background from identity/origin fields only (NEVER copy transient `situation` into `life_background`!)
    if not _nonempty(out.get('life_background')):
        bg_bits = [
            _flatten_rich_value(out.get(k), None)
            for k in ('identity_tier', 'identity', 'origin', 'family_background')
            if out.get(k) not in (None, '', [], {})
        ]
        if bg_bits:
            out['life_background'] = '｜'.join(dict.fromkeys(b for b in bg_bits if b))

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
            if flat := _flatten_rich_value(out.get(ak), None):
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


def validate_sub2a_world(data: dict[str, Any], *, complete: bool = True) -> None:
    if not isinstance(data, dict):
        raise ValueError('2A 世界卡输出必须是 JSON 对象')
    aliases = ('world_rules', 'worlds', 'rules', 'cards', 'world_settings')
    if complete:
        worlds = next((data[k] for k in ('world_cards', *aliases) if isinstance(data.get(k), list)), None)
    else:
        worlds = _pick_list_field(data, 'world_cards', aliases)
    if not isinstance(worlds, list) or not worlds:
        raise ValueError('2A 必须输出非空的 world_cards 列表')
    normalized: list[dict[str, Any]] = []
    usable = False
    for idx, w in enumerate(worlds, 1):
        if not isinstance(w, dict):
            raise ValueError(f'2A 第 {idx} 张世界卡必须是对象')
        nw_card = normalize_world_card(w)
        if not has_content(nw_card.get('title')):
            raise ValueError(f'2A 第 {idx} 张世界卡缺少 title')
        if not any(has_content(nw_card.get(key)) for key in (
            'text', 'rule', 'limits', 'cost', 'resources', 'permissions', 'locations', 'structural_tension',
            'factions_and_hierarchy', 'time_and_terminology', 'world_autonomous_events', 'scene_visuals',
            'physics_and_power_engine', 'advancement_paths', 'professions_and_classes', 'opening_and_scene_world_anchors',
            'travel_and_connections', 'exploration_hooks', 'history', 'current_state', 'public_crisis', 'lore_exposition_seeds',
        )):
            raise ValueError(f"2A「{nw_card['title']}」仅有标题，请交付会影响人物判断的世界设定。")
        # An additional visual/location card is welcome. The collection as a whole
        # has to explain what the people can actually do. Ignore auto-built summaries.
        usable |= any(has_content(nw_card.get(key)) for key in (
            'rule', 'limits', 'cost', 'resources', 'permissions', 'structural_tension', 'travel_and_connections',
            'professions_and_classes', 'factions_and_hierarchy', 'physics_and_power_engine', 'advancement_paths',
            'world_autonomous_events', 'public_crisis',
        )) or any(has_content(w.get(key)) for key in ('text', 'summary', 'overview', 'details'))
        normalized.append(nw_card)
    if complete and not usable:
        raise ValueError('2A 请从大纲关键抉择倒推至少一项能影响行动的规则、权限或资源条件。')
    data['world_cards'] = normalized


def validate_sub2b_cast(data: dict[str, Any], *, complete: bool = False) -> None:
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
        if not isinstance(nc.get('name'), str) or not nc['name'].strip():
            raise ValueError(f'2B 第 {idx} 张人物卡缺少 name')
        if 'id' in nc and not isinstance(nc['id'], str):
            raise ValueError(f'2B 第 {idx} 张人物卡的 id 应为人物编号字符串')
        if not substantive(c):
            raise ValueError(f"2B「{nc['name']}」只有姓名、身份或编号，请交代本人所求、处境、认知与做法。")
        if complete and not any(_nonempty(c.get(k)) for k in (
                'want','core_motivation','core_desire','motivation','desire','goal','core_want')):
            # The legacy reading bridge for a distant ambition cannot supply today's goal.
            nc.pop('want', None)
        normalized.append(nc)
    data['character_cards'] = normalized


def validate_sub2c_relations(
    data: dict[str, Any], character_cards: list[dict[str, Any]] | None = None, *, strict: bool = True,
) -> None:
    if not isinstance(data, dict):
        raise ValueError('2C 输出必须是 JSON 对象')
    if not isinstance(data.get('character_relations'), list) and not isinstance(data.get('character_cards'), list):
        # An unrelated list (schemes, NPC actions) cannot stand in for a relationship plan.
        for key in ('relations', 'relationships', 'asymmetric_relations', 'faction_relations', 'cast_relations'):
            if isinstance(data.get(key), list):
                data['character_relations'] = data[key]
                break
    if not isinstance(data.get('character_relations'), list) and not isinstance(data.get('character_cards'), list):
        raise ValueError('2C 必须输出 character_relations（或 character_cards）列表')
    if strict and character_cards is not None:
        validate_relation_plan(data, character_cards)
        offscreen_rows(data, strict=True)
        offscreen_rows(data, scheme=True, strict=True)


def apply_combined_relations(
    data: dict[str, Any], *, book: dict, existing: list[dict], strict: bool,
) -> None:
    """A combined step may supply one direction on a card and the other in a separate list."""
    cards = data['character_cards']
    by_id = {_nonempty(c.get('id'), f'char_{i}'): c for i, c in enumerate(cards, 1)}
    names = {cid: c['name'] for cid, c in by_id.items()}
    if strict:
        validate_sub2c_relations(data, cards)
    separate = {key: value for key, value in data.items() if key != 'character_cards'}
    for row in relation_entries(separate, names, strict=True):
        owner = by_id[row['character_id']]
        if not row['asymmetric_relations']:
            continue
        supplement_relations(owner, row['asymmetric_relations'], names)
    if 'character_outline_updates' in separate:
        for cid, outline in outline_revisions(by_id, separate, existing=existing, book=book).items():
            by_id[cid]['character_outline'] = outline


_CN_SEC_NUMS = ('一', '二', '三', '四', '五', '六', '七', '八')


def _next_cn_sec(idx: int) -> str:
    return _CN_SEC_NUMS[idx] if 0 <= idx < len(_CN_SEC_NUMS) else str(idx + 1)


def _has_step_material(payload: dict[str, Any]) -> bool:
    return any(payload.get(k) for k in ('combo_playbook_guidance', 'genre_kb_guidance', 'step_materials'))


def compile_sub2a_briefing(payload: dict[str, Any]) -> str:
    sections = _cast_author_basis(payload)
    sec_i = 0
    outline = payload.get('book_outline')
    source = '大纲原文' if isinstance(outline, dict) and outline.get('text') else '大纲摘要'
    s1 = [f'## {_next_cn_sec(sec_i)}、{source}与建卡需求（子步骤 2A：落实会限制人物选择的世界条件）']
    sec_i += 1
    s1.extend(_render_book_outline_prose(outline, focus='story_cards'))
    sections.append('\n'.join(s1))
    if plat2a := _resolve_platform_guidance(payload, 'story_cards', '2A'):
        sections.append(plat2a)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if blk := _render_craft_packet(payload.get('craft_world_spec')):
        sections.append(f'## {_next_cn_sec(sec_i)}、本书的世界设计\n' + blk)
        sec_i += 1
    existing = [c for c in (payload.get('existing_cards') or ()) if isinstance(c, dict) and c.get('kind') == 'world']
    if existing:
        s_ex = [f'## {_next_cn_sec(sec_i)}、已有世界卡（增量补卡时避免重复冲突）']
        sec_i += 1
        for c in existing:
            b = c.get('body') if isinstance(c.get('body'), dict) else {}
            s_ex.append(_render_world_card({'id': c.get('card_id'), **b}, complete=True))
        sections.append('\n'.join(s_ex))
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append(f'## {_next_cn_sec(sec_i)}、本子步骤专属参考资料（世界规则与资源权限）\n' + '\n'.join(ref_lines))
    if _has_step_material(payload):
        return '\n\n'.join(sections)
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


def _cast_author_basis(payload: dict[str, Any]) -> list[str]:
    """Keep the author's actual brief and chosen proposal available for character choices."""
    sections = []
    if basis := _outline_author_input(payload, stage='2B').partition('\n')[2]:
        sections.append(basis)
    book = payload.get('book_outline')
    if isinstance(book, dict):
        proposal = _nonempty(book.get('project_proposal'))
        if proposal and proposal != _nonempty(book.get('contract_summary')) and proposal not in '\n'.join(sections):
            sections.append('作者已确认的立项书原文\n' + proposal)
        if (promise := _nonempty(book.get('reader_promise'))) and promise not in '\n'.join(sections):
            sections.append('1A 读者期待\n' + promise)
    return sections


def _cast_atlas_lines(payload: dict[str, Any]) -> list[str]:
    """Show the selected entries with their original IDs and complete attitude changes."""
    lines = []
    for row in payload.get('character_atlas_references') or ():
        if not isinstance(row, dict) or not row.get('title'):
            continue
        role = _nonempty(row.get('role_function_name') or row.get('role_function'))
        lines.append(f"- 【{role}｜ID:{row.get('id', '')}】{row['title']}")
        for key, label in (
            ('self_tier', '自身位阶'), ('vs_superior', '对上'), ('vs_peer', '对平'), ('vs_subordinate', '对下'),
            ('leverage_root', '依仗'), ('shift_trigger_and_action', '态度转变的缘由与表现'),
            ('relation_chain_hint', '关系变化参考'),
        ):
            if value := _nonempty(row.get(key)):
                lines.append(f'  {label}　{value}')
    return lines


def _cast_for_relations(card: dict[str, Any]) -> str:
    outline = card.get('character_outline')
    if not isinstance(outline, dict):
        # Older and incidental characters still have their own knowledge boundaries.
        return '- 人物卡 ' + _story_value(card)
    # Keep the original prose readable, including paragraphs. The other fields
    # retain their exact names and event references for the 2C patch.
    profile = {key: val for key, val in card.items() if key != 'character_outline'}
    plan = {key: val for key, val in outline.items() if key != 'story'}
    return '\n'.join((
        '- 人物卡 ' + _story_value(profile),
        '  人物大纲原文（计划，尚未发生的事不计入当下见闻）',
        str(outline.get('story') or ''),
        '  character_outline ' + _story_value(plan),
    ))


def compile_sub2b_briefing(payload: dict[str, Any], world_cards: list[dict[str, Any]]) -> str:
    sections: list[str] = []
    sec_i = 0
    s1 = [f'## {_next_cn_sec(sec_i)}、大纲原文与角色名单（2B 沿用既定姓名，待定名者保留原编号）']
    sec_i += 1
    s1.extend(_cast_author_basis(payload))
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='story_cards',
                                         character_cards=payload.get('cast_names_2b')))
    sections.append('\n'.join(s1))
    if world_cards:
        s_w = [f'## {_next_cn_sec(sec_i)}、子步骤 2A 已定稿世界规则卡（人物动机、能力与处境须落在这些硬边界内）']
        sec_i += 1
        for w in world_cards:
            if isinstance(w, dict):
                s_w.append(_render_world_card(w, complete=True))
        sections.append('\n'.join(s_w))
    sections.append(payload.get('character_design_method') or character_method({**payload, 'world_cards_2a': world_cards}))
    if assignment := payload.get('cast_assignment'):
        sections.insert(0, assignment)
    if plat2b := _resolve_platform_guidance(payload, 'story_cards', '2B'):
        sections.append(plat2b)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if blk := _render_craft_packet(payload.get('craft_cast_spec')):
        sections.append(f'## {_next_cn_sec(sec_i)}、本书的人物写法\n' + blk)
        sec_i += 1
    if atlas := _cast_atlas_lines(payload):
        sections.append(f'## {_next_cn_sec(sec_i)}、分题材人物图鉴与态度参考（按人物经历选用，保留所选编号）\n' + '\n'.join(atlas))
        sec_i += 1
    existing = [c for c in (payload.get('existing_cards') or ()) if isinstance(c, dict) and c.get('kind') == 'character']
    if existing:
        s_ex = [f'## {_next_cn_sec(sec_i)}、已有人物卡（增量补卡时避免重复）']
        sec_i += 1
        for c in existing:
            b = c.get('body') if isinstance(c.get('body'), dict) else {}
            s_ex.append(_cast_for_relations({'id': c.get('card_id'), **b}))
        sections.append('\n'.join(s_ex))
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append(f'## {_next_cn_sec(sec_i)}、本子步骤专属参考资料（人物动机能力与习惯）\n' + '\n'.join(ref_lines))
    if _has_step_material(payload):
        return '\n\n'.join(sections)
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
    sections = _cast_author_basis(payload)
    if isinstance(bo := payload.get('book_outline'), dict) and bo:
        bo_lines = _render_book_outline_prose(bo, focus='story_cards', character_cards=character_cards)
        sections.append('## 大纲与各方已经展开的行动\n' + '\n'.join(bo_lines))
    s1 = ['## 一、子步骤 2A/2B 已定稿世界规则与人物名单（子步骤 2C：为这些角色编织非对称关系网，沿用既有人名）']
    for w in world_cards:
        if isinstance(w, dict):
            s1.append(_render_world_card(w, complete=True))
    for idx, c in enumerate(character_cards, 1):
        if isinstance(c, dict):
            cid = _nonempty(c.get('id'), f'char_{idx}')
            s1.append(_cast_for_relations({**c, 'id': cid}))
    sections.append('\n'.join(s1))
    if plat2c := _resolve_platform_guidance(payload, 'story_cards', '2C'):
        sections.append(plat2c)
    if pb := _nonempty(payload.get('combo_playbook_guidance')):
        sections.append(pb)
    if gkb := _nonempty(payload.get('genre_kb_guidance')):
        sections.append(gkb)
    if blk := _render_craft_packet(payload.get('craft_relations_spec')):
        sections.append('## 二、人物关系与各方立场\n' + blk)
    if atlas := _cast_atlas_lines(payload):
        sections.append('## 二（续）、态度变化举例（据双方经历选用，以本书已定关系为准）\n' + '\n'.join(atlas))
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append('## 三、本子步骤专属参考资料（人物非对称关系与势力）\n' + '\n'.join(ref_lines))
    if _has_step_material(payload):
        return '\n\n'.join(sections)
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
    return offscreen_rows(cards)


def merge_story_cards_substeps(
    sub2a: dict[str, Any],
    sub2b: dict[str, Any],
    sub2c: dict[str, Any],
    *,
    book_outline: dict[str, Any] | None = None,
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

    for cid, outline in outline_revisions(by_id, sub2c, book=book_outline).items():
        by_id[cid]['character_outline'] = outline

    # Merge 2C character_relations (both asymmetric_relations AND per-character enrichment fields!)
    rel_entries = relation_entries(sub2c, name_by_id)
    if isinstance(rel_entries, list):
        for row in rel_entries:
            if not isinstance(row, dict):
                continue
            cid = _nonempty(row.get('character_id') or row.get('id'))
            cname = _nonempty(row.get('character_name') or row.get('name'))
            target_card = by_id.get(cid) or by_name.get(cname)
            if target_card is None:
                continue
            if row['asymmetric_relations']:
                supplement_relations(target_card, row['asymmetric_relations'], name_by_id)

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
    raw_schemes = offscreen_rows(sub2c, scheme=True)
    clean_subplots: list[dict[str, Any]] = []
    for sp in independent_storylines(sub2c):
        sp_title = sp['title']
        sp_trig = _story_value(sp.get('trigger_window') or sp.get('trigger_event') or sp.get('trigger'))
        sp_impact = _story_value(sp.get('convergence_impact') or sp.get('plot_turning_impact') or sp.get('impact'))
        sp_actions = _story_value(sp.get('offscreen_actions') or sp.get('autonomous_actions'))
        progression = _story_value(sp.get('progression'))
        sp_world_imp = _story_value(sp.get('world_impact') or sp.get('macro_impact'))
        sp_camp = _nonempty(sp.get('faction_stance') or sp.get('camp'))
        raw_actors = sp.get('actors') or sp.get('participating_characters') or ()
        sp_chars = [str(x).strip() for x in (raw_actors if isinstance(raw_actors, (list, tuple)) else [raw_actors]) if str(x or '').strip()]
        clean_subplots.append({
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
            **sp,
            'id': _nonempty(sp.get('id') or sp.get('subplot_id'), f'subplot_{len(clean_subplots) + 1}'),
        })
        for pc in sp_chars:
            tc = by_id.get(pc) or by_name.get(pc)
            if tc is None or 'character_outline' in tc:
                continue
            # Only older cards use planned milestones as the carrier for subplot hints.
            ms = list(tc.get('arc_milestones') or [])
            ms.append({
                'stage': f'独立暗线·{sp_title}：{sp_impact or sp_actions or progression}'[:180],
                'trigger': sp_trig[:120],
                'status': 'planned',
            })
            tc['arc_milestones'] = ms

    clean_schemes: list[dict[str, Any]] = []
    for sc in raw_schemes:
        sc_title = _nonempty(sc.get('title') or sc.get('name'))
        mid = _nonempty(sc.get('mastermind_id') or sc.get('actor_id'))
        mnm = _nonempty(sc.get('mastermind_name') or (name_by_id.get(mid) if mid else '') or sc.get('mastermind'))
        motive = _story_value(sc.get('motive_and_obsession') or sc.get('motive'))
        target = _story_value(sc.get('target_and_stakes') or sc.get('target'))
        stages = _story_value(sc.get('stages') or sc.get('plan_steps'))
        weakness = _story_value(sc.get('exposure_weakness') or sc.get('weakness'))
        trig = _story_value(sc.get('trigger_window') or sc.get('trigger'))
        clean_schemes.append({
            'title': sc_title,
            'mastermind_id': mid,
            'mastermind_name': mnm,
            'motive_and_obsession': motive,
            'target_and_stakes': target,
            'stages': stages,
            'exposure_weakness': weakness,
            'trigger_window': trig,
            **sc,
            'id': _nonempty(sc.get('id'), f'scheme_{len(clean_schemes) + 1}'),
        })
        tc = (by_id.get(mid) if mid else None) or (by_name.get(mnm) if mnm else None)
        if tc is not None and 'character_outline' not in tc:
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
# STEP 3 SUB-STEPS (3A 完整卷纲和近期分章 → 3B 首批章纲 → 3C 滚动章纲)
# ══════════════════════════════════════════════════════════════════════════════

from nw.materials.phase_routes import NON_PROSE_BOUNDARY
from nw.cast_events import attach_events, event_rows
from nw.protagonist_schedule import main_lines
from nw.cast_planning import (
    CHAPTER_GUIDE, FORMAL_CAST, STAGE_GUIDE, cast_reference, event_lines, local_people, recall_lines,
)


from nw.volume_handoff import (
    ability_tree as _volume_ability_tree, add_allocations, allocation_lines, chapter_allocations, last_chapter,
    validate_allocations, volume_sources,
)


SUB3A_VOLUME_STORY_PROMPT = (
    chapter_planning.VOLUME_STORY + '\n'
    '先写完整卷纲 volume_stages，按故事的自然阶段分段。每段的 protagonist_journey 写该段实际的事件经过，'
    '各段连读能看清整卷的起因、发展、重要转折、收获或失去，直到卷末与下卷起点。\n'
    '先交本卷主角经历与整体进展。独自修炼等个人成长直接安排在主角经历中。'
    '有需要展开的支线时，在 sub_arcs 交本卷支线目录，每项写 id、title、与本卷的联系 trigger_and_person 及相关 main_event_ids、event_ids、cast_ids、thread_ids。'
    '沿用大纲编号，本卷新增的支线另取编号。下一步逐条制作支线全文后再统筹分章，此时阶段章号为预计范围。'
    '没有支线时直接从同一稿分出近期各章 chapter_splits。从本卷起始章按全书章号顺排，首批至多八章，卷末即止。'
    + chapter_planning.CHAPTER_ALLOCATION + '\n'
    '返回 JSON。title 写卷名，goal 写主角所求，ending_shift 写卷末实际结果和接下来的打算。'
    'volume_stages 每段写 title、protagonist_journey、chapter_range（全书章号）、stage_engine（看点）、'
    'caused_by_prev（起因）、cost_and_shift（得失）。chapter_splits 可附 title。\n'
    + STAGE_GUIDE + '\n'
    '按需附 key_encounters_and_turns、consequence_ripples、conflict_type、pacing_tone、clock_convergence、'
    'event_conditions 和 world_refs:[{"world_card":"卡ID","field":"所用栏目"}]。'
    '本卷新增或补全人物用 volume_l2_cast。' + FORMAL_CAST +
    '把随剧情确定的详略与节奏按段记在 pacing_table（chapter_range、tension_level、beat_role），已有伏笔可附 promise_slot、hook_direction，'
    '有伏笔或特别写法时用 volume_promises、chosen_craft。'
)

_CHAPTER_OUTLINE_GUIDE = (
    chapter_planning.CHAPTER_OUTLINE_WRITING
    + '返回 JSON。' + chapter_planning.CHAPTER_OUTLINE_FIELDS + '\n'
    + CHAPTER_GUIDE + '\n'
    '按需保留 protagonist_active_task、obstacle_and_info_gap、protagonist_solo_space、character_dynamics、'
    'chapter_hook、narrative_speed_mix、chosen_craft、sub_arc_ids。场外动向记在 offscreen_clock_tick。'
    '行动所需条件可附 event_conditions 和 world_refs:[{"world_card":"卡ID","field":"所用栏目"}]。'
)

SUB3B_VOLUME_PACING_PROMPT = (
    '依照卷纲中长短线推进的先后，逐章展开本批分到的剧情，沿用全书章号与起止。\n'
    + _CHAPTER_OUTLINE_GUIDE +
    '\n延后揭晓的真相可记入 secret_unlock_ledger（secret、unlock_chapter、forbidden_terms）。'
)

SUB3C_ROLLING_CHAPTERS_PROMPT = (
    '按照本批收到的卷内分章，逐章展开指定范围的章纲。用定稿和《世界游标》确认已发生的结果，接上前面已排章节。'
    '依现有卷纲和分章接着写上回停下的地方，已解决的事照结果往后走。\n'
    + _CHAPTER_OUTLINE_GUIDE +
    '\n新增秘密或节奏安排可附 new_secret_locks、pacing_table_additions。'
)


_GENERIC_PITCH_CLICHE_MARKERS = (
    '一路逆袭成为绝世强者', '凭借智慧与努力逆袭', '凭借自身努力一步步变强',
    '开启一段波澜壮阔的传奇', '命运的齿轮开始转动', '书写属于自己的传奇',
)


def check_book_outline_substance(
    outline: dict[str, Any] | None,
    *,
    substep_mode: bool = True,
    require_handoff: bool = False,
    complete: bool = False,
    reference: dict | None = None,
) -> list[str]:
    """Old outlines can still be read. A new 1B must be usable as input to casting."""
    if not isinstance(outline, dict) or not outline:
        return ['大纲对象为空']
    issues: list[str] = []
    if not require_handoff:
        pitch = _nonempty(outline.get('core_selling_point')) + _nonempty(outline.get('reader_promise'))
        for phrase in _GENERIC_PITCH_CLICHE_MARKERS:
            if phrase in pitch:
                issues.append(f'卖点含万金油套话「{phrase}」，请指出本书中哪件事能体现这个看点。')
                break
    if not substep_mode:
        return issues
    if not has_content(outline.get('no_easy_exit')):
        issues.append('请说明主角为什么得亲自面对这个问题（no_easy_exit）。')
    if not has_content(outline.get('opening_hook') or outline.get('first_30_payoff_ladder')):
        alias = '' if require_handoff else '，旧稿也可沿用 first_30_payoff_ladder'
        issues.append(f'缺少 opening_hook，请写出开篇实际发生的事{alias}。')
    if not has_content(outline.get('world_and_cast_needs')):
        issues.append('缺少 world_and_cast_needs，请交代哪些世界条件影响人物的选择。')
    if require_handoff:
        from nw.outline_handoff import outline_cast_rows, outline_protagonist_name, validate_outline_cast

        issues.extend(story_delivery_issues(outline, complete=complete, reference=reference))
        if not has_content(outline.get('ending_direction') or outline.get('consequence')):
            issues.append('请从故事中提取最后的选择与结果（ending_direction）。')
        cast = outline_cast_rows(outline)
        if outline_protagonist_name(outline) not in {row['name'] for row in cast}:
            issues.append('请让 protagonist_name 与 core_cast 的主角姓名或未定名时的称呼一致。')
        if (not isinstance(outline.get('core_cast'), list) or len(cast) != len(outline['core_cast']) or
                any(not all(row.get(k) for k in ('id', 'role', 'appear_stage', 'story_function')) for row in cast)):
            issues.append('请从故事中补齐 core_cast 的 id、姓名或身份称呼、角色、首次介入阶段和影响的事件。')
        try:
            validate_outline_cast(outline)
        except ValueError as exc:
            issues.append(str(exc))
    if outline.get('story_segments'):
        # Volume selection is already encoded in the authored paragraphs.
        from nw.book_design import stage_delivery_issues
        return issues + stage_delivery_issues(outline)
    volumes = outline.get('volume_roadmap')
    if not isinstance(volumes, list) or not volumes:
        if outline.get('single_volume') is not True:
            issues.append('多卷大纲缺少分卷路线（volume_roadmap）。')
    else:
        gaps = []
        for index, vol in enumerate(volumes, 1):
            if (not isinstance(vol, dict) or not has_content(vol.get('volume_climax'))
                    or not has_content(vol.get('core_conflict') or vol.get('protagonist_journey'))
                    or (require_handoff and not (has_content(vol.get('opening_deadlock')) and has_content(vol.get('protagonist_journey'))))
                    or (complete and not has_content(vol.get('core_conflict')))):
                gaps.append(str(index))
        if gaps:
            issues.append(f"请补全第 {'、'.join(gaps)} 卷的起因、主角经历和卷末结果（volume_climax）。")
    return issues


def _chapter_state_changes(raw: Any) -> list[str]:
    if isinstance(raw, dict):
        return [f'{key}：{text}' for key, value in raw.items() if (text := _nonempty(value))]
    values = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
    return [text for value in values if (text := _nonempty(value))]


def validate_chapter_script_valve(card: dict[str, Any]) -> list[str]:
    """Require event content in each supplied scene. Its treatment belongs to the writer."""
    script = card.get('chapter_script') if isinstance(card, dict) else None
    if not isinstance(script, list) or not script:
        return ['chapter_script 需要至少一个有事件内容的分场']
    return [
        f'第{index}场缺少事件内容（action_and_natural_turn）'
        for index, scene in enumerate(script, 1)
        if not isinstance(scene, dict) or not chapter_planning.sequence(scene)
    ]


def check_volume_chapters_substance(detailed_chapters: list[dict[str, Any]] | None) -> list[str]:
    return chapter_planning.outline_issues(detailed_chapters)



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
      1. Missing opening cast or identity drift from an explicitly named book outline.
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
        from nw.outline_handoff import bind_cast_names, needed_for_opening, outline_cast_rows, outline_protagonist_name
        outline_blob = json.dumps(book_outline, ensure_ascii=False)
        for list_key in ('core_cast', 'characters', 'key_cast', 'antagonists', 'supporting_cast'):
            for row in (book_outline.get(list_key) or ()):
                if isinstance(row, dict):
                    nm_r = str(row.get('name') or row.get('character_name') or '').strip()
                    if nm_r:
                        locked_outline_names.add(nm_r)
                elif isinstance(row, str) and row.strip():
                    locked_outline_names.add(row.strip())
        if locked := outline_protagonist_name(book_outline):
            locked_outline_names.add(locked)
        try:
            book_outline = bind_cast_names(book_outline, chars)
        except ValueError as error:
            return [str(error)]
        expected_protag = outline_protagonist_name(book_outline)
        if expected_protag and expected_protag not in char_names:
            issues.append(
                f'主角命名串台：大纲已锁定主角为「{expected_protag}」，但人物卡中未见该姓名（当前名单：{sorted(char_names)[:6]}）。'
            )
        cast = outline_cast_rows(book_outline)
        for row in cast:
            if needed_for_opening(row) and row['name'] != expected_protag and row['name'] not in char_names:
                issues.append(f"大纲开篇需要「{row['name']}」，请补建人物卡。")
        ids = {row['name']: row['id'] for row in cast if 'id' in row}
        if ids:
            owners = {cid: name for name, cid in ids.items()}
            for card in chars:
                name = _nonempty(card.get('name'))
                cid = _nonempty(card.get('id') or card.get('card_id') or card.get('character_id') or card.get('char_id'))
                if name in ids and cid != ids[name]:
                    issues.append(f'请为「{name}」沿用大纲 ID「{ids[name]}」。')
                elif cid in owners and owners[cid] != name:
                    issues.append(f'大纲 ID「{cid}」已属于「{owners[cid]}」，不能改为「{name}」。')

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


def apply_chapter_rhythm(chapters: list[dict[str, Any]], pacing_table: list[dict[str, Any]]) -> None:
    """Prefer chapter choices, then the narrowest matching part of the volume plan."""
    from nw.workflow_v2 import _parse_chapter_bounds

    ranges = []
    for row in pacing_table:
        if not isinstance(row, dict):
            continue
        lo, hi = _parse_chapter_bounds(row, 0)
        if not lo:
            single = row.get('chapter_index') or row.get('chapter') or row.get('chapter_number')
            lo, hi = _parse_chapter_bounds({'chapter_range': single}, 0)
        if lo:
            ranges.append((lo, hi, row))
    # An addition for exactly the same span supersedes the original.
    for lo, hi, row in sorted(reversed(ranges), key=lambda span: span[1] - span[0]):
        for chapter in chapters:
            if lo <= chapter['chapter_index'] <= hi:
                for key in ('tension_level', 'beat_role', 'chapter_rhythm_type', 'stage_engine', 'chosen_craft'):
                    if not chapter.get(key) and (value := _nonempty(row.get(key))):
                        chapter[key] = value


def normalize_volume_outline(data: dict[str, Any]) -> dict[str, Any]:
    """Losslessly normalize Step 3A/3B volume outline dicts into canonical volume card fields."""
    if not isinstance(data, dict):
        return {}
    out = dict(data)
    if isinstance(out.get('volume_stages'), list):
        stages = []
        for source in out['volume_stages']:
            if not isinstance(source, dict):
                stages.append(source)
                continue
            stage = dict(source)
            if not _nonempty(stage.get('protagonist_journey')):
                for key in ('event_progression', 'core_events', 'events', 'growth_incentive'):
                    if _nonempty(stage.get(key)):
                        stage['protagonist_journey'] = chapter_event_text(stage[key])
                        break
            if not _nonempty(stage.get('cost_and_shift')):
                for key in ('consequence_ripples', 'harvest_and_shift'):
                    if _nonempty(stage.get(key)):
                        stage['cost_and_shift'] = stage[key]
                        break
            stages.append(stage)
        out['volume_stages'] = stages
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
                cidx = int(row.get('chapter_index') or row.get('chapter_number') or row.get('chapter') or idx)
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
                **{k: row[k] for k in ('event_ids', 'thread_ids', 'cast_ids', 'handoff_to_next', 'transient_l3_cast') if row.get(k)},
                'chapter_index': cidx,
                'title': _nonempty(row.get('title') or row.get('chapter_title'), f'第{cidx}章'),
                'story_time_and_span': _nonempty(row.get('story_time_and_span') or row.get('time_and_span')),
                'locations': norm_locs,
                'present_cast_ids': norm_cast,
                'pacing_role': _nonempty(row.get('pacing_role') or row.get('beat_role')),
                'chosen_craft': _nonempty(row.get('chosen_craft')),
                'protagonist_drive': _flatten_rich_value(row.get('protagonist_drive'), None),
                'event_progression': chapter_event_text(row.get('event_progression') or row.get('core_event') or row.get('summary')),
                'character_dynamics': _flatten_rich_value(row.get('character_dynamics'), None),
                'chapter_gain_or_shift': _flatten_rich_value(row.get('chapter_gain_or_shift') or row.get('gain'), None),
                'chapter_hook': _flatten_rich_value(row.get('chapter_hook') or row.get('hook'), None),
            }
            for extra_k in (
                'tension_level', 'beat_role', 'chapter_rhythm_type', 'obstacle_and_info_gap',
                'chapter_causal_spine', 'protagonist_active_task', 'protagonist_solo_space', 'stage_engine', 'zoom_mode',
                'state_delta_summary', 'offscreen_clock_tick',
                'narrative_speed_mix', 'turn_and_bridge_craft', 'exposition_and_hook_type',
            ):
                if val := _flatten_rich_value(row.get(extra_k), None):
                    dc_item[extra_k] = val
            if row.get('event_conditions'):
                dc_item['event_conditions'] = row['event_conditions']
            if row.get('world_refs'):
                dc_item['world_refs'] = row['world_refs']
            if not dc_item.get('protagonist_active_task') and dc_item.get('protagonist_drive'):
                dc_item['protagonist_active_task'] = dc_item['protagonist_drive']
            for key in ('sub_arc_ids', 'arc_passage_ids'):
                if links := subplot_ids(row.get(key)):
                    dc_item[key] = links
            for key in ('phase', 'pace'):
                if isinstance(row.get(key), str) and row[key].strip():
                    dc_item[key] = row[key].strip()
            attach_events(dc_item, row)
            clean_dc.append(dc_item)
        if clean_dc:
            if isinstance(out.get('pacing_table'), list):
                apply_chapter_rhythm(clean_dc, out['pacing_table'])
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
    data: dict[str, Any], *, start_chapter: int = 1, require_allocations: bool = False,
) -> None:
    if not isinstance(data, dict):
        raise ValueError('3A 卷故事输出必须是 JSON 对象')
    norm = normalize_volume_outline(data)
    data.update(norm)
    if 'chapter_splits' in data:
        validate_allocations(data['chapter_splits'], start=start_chapter, end=last_chapter(data.get('volume_stages')))
    if require_allocations or data.get('chapter_splits'):
        stages = data.get('volume_stages')
        if not isinstance(stages, list) or not stages or any(
            not isinstance(s, dict) or not _nonempty(s.get('protagonist_journey')) for s in stages
        ):
            raise ValueError('3A 先交从卷首写到卷末的 volume_stages，每段用 protagonist_journey 写完整经过。')
        if require_allocations:
            if not _nonempty(data.get('ending_shift')):
                raise ValueError('3A 请写出本卷走到的实际结果 ending_shift。')
            if not chapter_allocations(data, start_chapter, start_chapter):
                raise ValueError(f'3A 请从全书第{start_chapter}章起补交近期 chapter_splits。')
    if _has_stage_events(data.get('volume_stages')):
        return
    if any(event_rows(s) for s in data.get('volume_stages') or [] if isinstance(s, dict)):
        return
    if not any(_nonempty(data.get(k)) for k in ('text', 'goal', 'turn', 'opening_situation')):
        raise ValueError('3A 需要本卷阶段经过或旧版卷故事，人物、伏笔和节奏表不能代替卷纲。')


def _detail_rows(data: dict[str, Any]) -> Any:
    rows = data.get('detailed_chapters')
    legacy = data.get('chapters')
    if not rows and isinstance(legacy, list) and any(
        isinstance(row, dict) and (row.get('event_progression') or row.get('core_event') or
            (row.get('summary') and (row.get('chapter_index') or row.get('chapter_number'))))
        for row in legacy
    ):
        rows = data['detailed_chapters'] = legacy
    return rows


def _legacy_pacing(rows: Any) -> bool:
    return isinstance(rows, list) and any(
        isinstance(row, dict) and any(row.get(k) for k in (
            'tension_level', 'beat_role', 'promise_slot', 'hook_direction',
            'pacing_type', 'chapter_rhythm_type', 'rhythm_type', 'hook_and_payoff',
        ))
        for row in rows
    )


def _normalize_detail_rows(data: dict[str, Any]) -> None:
    rows = data['detailed_chapters']
    normalized = normalize_volume_outline({
        'detailed_chapters': rows,
        'pacing_table': data.get('pacing_table') or data.get('pacing_table_additions'),
    })['detailed_chapters']
    for row, item in zip(rows, normalized):
        for key, value in item.items():
            # Keep explicit cast lists until validate_chapter_events has compared them.
            if key == 'present_cast_ids' and row.get(key):
                continue
            if value not in ('', None, [], {}):
                row[key] = value


def validate_sub3b_volume_pacing(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('3B 分章与节奏表输出必须是 JSON 对象')
    details = _detail_rows(data)
    # The generic list picker can return any list of objects, including a secret ledger,
    # cast or detailed chapters. Here each list has a different consumer.
    old_chapters = ('chapters',) if not details else ()
    for target, aliases in (
        ('pacing_table', ('pacing', 'rhythm_table', 'chapter_pacing', 'pacing_plan',
                          *(old_chapters if _legacy_pacing(data.get('chapters')) else ()))),
        ('chapter_roadmap', ('roadmap', 'chapter_list', 'chapter_plan', *old_chapters)),
    ):
        for key in (target, *aliases):
            if isinstance(data.get(key), list) and data[key]:
                data[target] = data[key]
                break
    _promote_first(data, 'chapter_outline_summary', ('summary', 'volume_pacing_summary', 'outline_summary', 'overview'))
    if isinstance(details, list) and details:
        if any(not isinstance(row, dict) or not any(_nonempty(row.get(key)) for key in (
            'event_progression', 'core_event', 'summary',
        )) for row in details):
            raise ValueError('3B 每份逐章详纲需要相应的本章经过')
        _normalize_detail_rows(data)
        add_allocations({}, data)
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
    if character:
        from nw.cast_profiles import profile_card
        return profile_card(card, 'volume')
    identity = ('id', 'card_id', 'title', 'name', 'role', 'character_tier', 'lifecycle_status', 'appear_stage', 'first_appear_chapter')
    fields = ('rule', 'cost', 'limits', 'locations', 'travel_and_connections', 'permissions', 'current_state',
              'factions_and_hierarchy', 'advancement_paths', 'resources', 'time_and_terminology', 'scene_visuals',
              'structural_tension', 'public_crisis', 'world_autonomous_events', 'exploration_hooks', 'physics_and_power_engine',
              'professions_and_classes', 'history', 'opening_and_scene_world_anchors', 'lore_exposition_seeds')
    result = {key: card[key] for key in (*identity, *fields) if card.get(key)}
    if card.get('text') and not card.get('rule'):
        result['text'] = card['text']
    return result


def _has_planning_refs(payload: dict[str, Any]) -> bool:
    return _has_pre_fed_combo_ref(payload) or bool(payload.get('step_materials'))


def _volume_guidance(payload: dict[str, Any]) -> list[str]:
    """Keep stage-selected methods. A legacy project without a selection can carry stray examples."""
    reference = payload.get('project_card_reference') or {}
    project = reference.get('card') or reference
    wizard = payload.get('wizard_preferences') or {}
    if reference and not (payload.get('selected_plot_method') or payload.get('step_materials')
                          or any(source.get(k) for source in (project, wizard, payload)
                                 for k in ('combo_profile', 'genre_ids', 'combo_id'))):
        return []
    return list(dict.fromkeys(value for key in ('combo_playbook_guidance', 'genre_kb_guidance')
                             if (value := _nonempty(payload.get(key)))))


def compile_sub3a_briefing(payload: dict[str, Any]) -> str:
    sections: list[str] = []
    vidx = payload.get('volume_index', 1)
    s1 = [f'## 第 {vidx} 卷的起点与去向（已定大纲）']
    book = design_values(payload.get('book_outline') or {})
    if opening := payload.get('start_chapter'):
        s1.append(f'本卷从全书第{opening}章开始，chapter_range 沿用全书章号。')
    if previous := payload.get('previous_volume_summary'):
        s1.append('上卷交接（计划与定稿有出入时依定稿）\n' + _nonempty(previous))
    if notes := payload.get('previous_arc_notes'):
        s1.append('上卷未完支线（以定稿为准，本卷接续时沿用原编号）\n' + _nonempty(notes))
    if selling := _nonempty(book.get('core_selling_point')):
        s1.append('本书核心卖点：' + selling)
    raw_tree = book.get('golden_finger_tree')
    tree = _volume_ability_tree(raw_tree)
    routes, segments = volume_sources(book, vidx)
    assigned = any(row.get('story') for row in [*routes, *segments])
    if raw_tree and not assigned:
        book = {**book, 'golden_finger_tree': _nonempty({k: v for k, v in tree.items() if k != 'hard_limits_and_risks'})}
    s1.extend(_render_book_outline_prose(book, focus='volume', volume_index=vidx,
                                         character_cards=payload.get('character_cards')))
    if guide := main_lines(payload.get('protagonist_events') or []):
        s1.append(guide)
    sections.append('\n'.join(s1))
    if project := _outline_project_guidance(payload):
        sections.append(project)
    if plat3a := _resolve_platform_guidance(payload, 'volume_outline', '3A'):
        sections.append(plat3a)
    sections.extend(_volume_guidance(payload))
    normal_worlds, clock_worlds = _split_world_and_clock_cards(payload.get('world_cards'))
    focus = [m for m in payload.get('protagonist_events') or [] if isinstance(m, dict)]
    focus.extend({**row, 'event_progression': row.get('story')} for row in [*routes, *segments])
    author_world = payload.get('author_world') or {}
    sections.extend(world_handoff.author_world(author_world))
    sections.extend(recall_lines(payload))
    sections.extend(world_handoff.relevant_development(normal_worlds, focus, author_world))
    if s2 := chapter_planning.world_context(normal_worlds, focus, level='volume'):
        sections.append('\n'.join(s2))
    if reference := cast_reference(payload.get('character_cards') or [], arcs=False):
        sections.append(reference)
    if payload.get('cast_handoff'):
        sections.append(payload['cast_handoff'])
    references = []
    for w in normal_worlds:
        columns = [k for k in ('limits', 'cost', 'physics_and_power_engine', 'resources', 'advancement_paths',
                                'permissions', 'locations', 'travel_and_connections', 'factions_and_hierarchy',
                                'world_autonomous_events', 'time_and_terminology', 'current_state', 'public_crisis',
                                'professions_and_classes', 'history', 'opening_and_scene_world_anchors',
                                'scene_visuals', 'exploration_hooks') if w.get(k)]
        if columns:
            references.append(f"{w.get('id') or w.get('card_id') or w.get('title') or w.get('name')}：{'、'.join(columns)}")
    if not assigned and tree.get('hard_limits_and_risks'):
        references.append('book_outline：golden_finger_tree.hard_limits_and_risks')
    elif not assigned and raw_tree and not tree:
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
    ref_lines = _render_reference_block(payload)
    if ref_lines:
        sections.append('## 卷级规划参考\n' + '\n'.join(ref_lines))
    if _has_planning_refs(payload):
        return '\n\n'.join(sections)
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
    if not project.get('card', {}).get('length_preferences') and payload.get('wizard_preferences'):
        from nw.length_settings import length_fields
        prefs = payload['wizard_preferences']
        length = length_fields(prefs)
        if prefs.get('target_chapters') and length.get('length_mode') != 'tiered':
            length.setdefault('chapter_count', prefs['target_chapters'])
        if length:
            project.setdefault('card', {})['length_preferences'] = length
    lines = [format_project_card_prose(project, include_instruction=False, include_concept_guide=False)] if project else []
    if hint := payload.get('volume_length_hint'):
        lines.append(hint)
    method = chapter_planning_method(payload.get('chapter_planning_method') or payload.get('craft_plot_pacing_spec'))
    if method.get('base_name'):
        lines.append('本书的剧情节奏基座：' + method['base_name'])
    if method.get('custom_notes'):
        lines.append('作者对本书节奏的补充：' + method['custom_notes'])
    return '\n'.join(lines)


def _batch_stage_rows(stages: list, start: int | None, end: int | None) -> list[tuple[int, dict, int, int]]:
    from nw.workflow_v2 import _parse_chapter_bounds

    rows = [stage for stage in stages if isinstance(stage, dict)]
    bounds = [_parse_chapter_bounds(stage, 0) for stage in rows]
    if start is None:
        start = min((lo for lo, _ in bounds if lo > 0), default=1)
    if end is None:
        end = start + 7
    return [(i, stage, lo, hi) for i, (stage, (lo, hi)) in enumerate(zip(rows, bounds), 1)
            if not lo or (lo <= end and hi >= start)]


def _batch_stage_lines(stages: list, start: int, end: int, allocations: list[dict[str, Any]]) -> list[str]:
    scheduled, unplaced = [], []
    missing = set(range(start, end + 1)) - {row['chapter_index'] for row in allocations}
    for index, stage, lo, hi in _batch_stage_rows(stages, start, end):
        # Keep event IDs, participants and conditions. Send the phase narrative
        # for chapters which still need to be allocated from that phase.
        need_story = any(not lo or lo <= n <= hi for n in missing)
        lines = scheduled if lo else unplaced
        heading = _nonempty(stage.get('title'), f'阶段{index}')
        if chapter_range := _nonempty(stage.get('chapter_range')):
            if re.fullmatch(r'\d+(?:\s*[-—–~～至到]\s*\d+)?', chapter_range):
                chapter_range = f'第{chapter_range}章'
            heading += f'（{chapter_range}）'
        elif lo:
            heading += f'（第{lo}章）' if lo == hi else f'（第{lo}至{hi}章）'
        lines.append('  · ' + heading)
        if stage.get('main_event_ids'):
            lines.append(f"    主角事件 {'、'.join(stage['main_event_ids'])} {stage.get('time_id', '')}")
        rendered = set()
        for key, label in (
            ('caused_by_prev', '上段因果承接'),
            ('event_conditions', '行动依赖的条件'),
            ('stage_engine', '阶段重心'),
            ('conflict_type', '冲突母题'),
            ('pacing_tone', '节奏档位'),
            ('protagonist_journey', '阶段经过'),
            ('clock_convergence', '相关场外动向'),
            ('locations_route', '相关地点'),
            ('key_encounters_and_turns', '已定转折'),
            ('cost_and_shift', '落定的结果与变化'),
            ('consequence_ripples', '后续影响'),
            ('time_span_in_story', '书内跨度'),
            ('pacing_and_compression_plan', '原定详略'),
            ('chosen_craft', '已选写法'),
            ('growth_incentive', '经历'),
            ('opponent_depth_and_moves', '对方行动'),
            ('harvest_and_shift', '局势变化'),
        ):
            if not need_story and key in ('protagonist_journey', 'key_encounters_and_turns', 'cost_and_shift',
                                          'consequence_ripples', 'growth_incentive', 'harvest_and_shift'):
                continue
            if (value := _nonempty(stage.get(key))) and value not in rendered:
                lines.append(f'    {label}：{value}')
                rendered.add(value)
        lines.extend(event_lines(stage))
    return (['### 已定在本批的章段', *scheduled] if scheduled else []) + (
        ['### 尚未定章的全卷走向（分章时再定落点）', *unplaced] if unplaced else []
    )


def _append_batch_sources(sections: list[str], payload: dict[str, Any], stages: list,
                          allocations: list[dict[str, Any]]) -> None:
    book = payload.get('book_outline') or {}
    if isinstance(book, dict):
        raw_tree = book.get('golden_finger_tree')
        tree = _volume_ability_tree(raw_tree)
        direction = chapter_planning.book_direction(design_values(book), tree)
        if direction:
            sections.append(direction)
        if isinstance(raw_tree, str) and raw_tree.strip() and not tree and raw_tree.strip() not in direction:
            sections.append('能力原设（当前能用到哪一步，按已发生的经历判断）\n' + raw_tree)
    selected = [row for _, row, _, _ in _batch_stage_rows(
        stages or [], payload.get('start_chapter'), payload.get('end_chapter'))]
    selected.extend({**row, 'event_progression': row.get('mission') or row.get('story')} for row in allocations)
    ordinary, clocks = _split_world_and_clock_cards(payload.get('world_cards'))
    sections.extend(world_handoff.knowledge_lines(payload))
    sections.extend(recall_lines(payload))
    if facts := chapter_planning.world_context(ordinary, selected, level='batch'):
        sections.append('\n'.join(facts))
        if 'volume_story_3a' in payload and any('其他栏目' in line for line in facts):
            sections.append('本批选择还取决于哪一项具体条件，可查原文 {"kb_query":"待核对的事","world_card":"卡ID","field":"栏目"}。')
    if shell := _render_villain_and_npc_clock_section(clocks, volume_context=True):
        sections.append(shell)
    if candidate := payload.get('candidate_detailed_chapters'):
        sections.append('## 本次待修的逐章详纲（保留已成立的事件和人物安排）\n'
                        + json.dumps(candidate, ensure_ascii=False))
    if issues := payload.get('volume_upgrade_issues'):
        sections.append('## 本批需要修订的具体问题\n' + _nonempty(issues))


def _batch_rhythm(payload: dict, start_ch: int, end_ch: int) -> list[str]:
    rhythm = []
    for _, row, lo, hi in _batch_stage_rows(payload.get('pacing_table') or [], start_ch, end_ch):
        parts = [_nonempty(row.get(k)) for k in ('tension_level', 'beat_role', 'chosen_craft', 'promise_slot')]
        if hook := _nonempty(row.get('hook_direction')):
            parts.append('原定牵挂 ' + hook)
        if lo and any(parts):
            rhythm.append(f'第{lo}至{hi}章 ' + ' · '.join(filter(None, parts)))
    return ['本批原定详略与伏笔窗口（依定稿调整）\n' + '\n'.join(rhythm)] if rhythm else []


def compile_sub3b_briefing(payload: dict[str, Any], vol_story: dict[str, Any]) -> str:
    from nw.workflow_v2 import _parse_chapter_bounds

    sections: list[str] = []
    vidx = payload.get('volume_index', 1)
    s1 = [f'## 一、子步骤 3A 已定稿的第 {vidx} 卷经历与转折，供编排首批逐章详纲']
    vs = vol_story.get('volume_stages') or []
    bounds = [(_parse_chapter_bounds(s, 0), s) for s in vs if isinstance(s, dict)]
    first = int(payload.get('start_chapter') or min((lo for (lo, _), _stage in bounds if lo), default=1))
    end = min(payload.get('end_chapter') or first + 7, last_chapter(vs) or first + 7, first + 7)
    if payload.get('start_chapter'):
        s1.append(f'从全书第{first}章起连续安排至第{end}章，按本卷实际阶段范围收束。')
    if previous := _nonempty(payload.get('previous_volume_summary')):
        s1.append('上卷交接（以定稿为准）\n' + previous)
    payload, vol_story = select_sources(payload, vol_story, first, end)
    vs = vol_story.get('volume_stages') or []
    allocations = chapter_allocations(vol_story, first, end)
    s1.extend(allocation_lines(allocations))
    if guide := main_lines(payload.get('protagonist_events') or []):
        s1.append(guide)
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
        if allocations and k in ('key_choices', 'turn', 'ending_shift', 'protagonist_arc_stage'):
            continue
        if val := _nonempty(vol_story.get(k)):
            s1.append(f'- {lbl}：{val[:600]}')
    if vs:
        s1.extend(_batch_stage_lines(vs, first, end, allocations))
        if not allocations:
            # Older volumes have no chapter boundaries, show the boundary of the next stage only.
            if after := [(lo, hi) for (lo, hi), _ in bounds if lo > end]:
                lo, hi = min(after)
                s1.append(f'下一段范围 第{lo}至{hi}章')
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
    if old_text and 'chapter_splits' not in vol_story and old_text != volume_stage_display_text(vol_story.get('volume_stages')):
        s1.append('- 既有卷纲文字（供核对原定经过）：\n' + old_text)
    s1.extend(local_cast_lines(vol_story, end))
    s1.extend(_batch_rhythm(vol_story, first, end))
    s1.extend(arc_lines(vol_story.get('sub_arcs'), volume=vidx, start=first, end=end))
    _gids_3b = list(((payload.get('wizard_preferences') or {}).get('genre_ids') or ()))
    if not _gids_3b and isinstance(payload.get('project_card_reference'), dict):
        from nw.project_card import reference_genre_ids
        _gids_3b = reference_genre_ids(payload['project_card_reference'])
    if _gids_3b:
        from nw.genre_kb_bridge import get_genre_diction_profile
        if get_genre_diction_profile(_gids_3b).get('id') not in ('historical_court', 'xianxia_xuanhuan', 'xuanhuan_fantasy'):
            s1.append('- 时间口径提醒：现代或科幻题材，时间表达请用「清晨/午后/傍晚/入夜/子夜」等自然表述，避免生硬套用古代地支时辰词。')
    sections.append('\n'.join(s1))
    _append_batch_sources(sections, {**payload, 'start_chapter': first, 'end_chapter': end},
                          vs or vol_story.get('volume_arcs'), allocations)
    if ref := cast_reference(payload.get('character_arcs') or [], vs, first, end):
        sections.append(ref)
    if payload.get('cast_handoff'):
        sections.append(payload['cast_handoff'])
    if project := _outline_project_guidance(payload):
        sections.append(project)
    if plat3b := _resolve_platform_guidance(payload, 'volume_outline', '3B'):
        sections.append(plat3b)
    sections.extend(_volume_guidance(payload))
    if ref_lines_3b := _render_reference_block(payload):
        sections.append('## 补充参考资料（卷纲节奏与反转，按需取用）\n' + '\n'.join(ref_lines_3b))
    if _has_planning_refs(payload):
        return '\n\n'.join(sections)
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
    raw = dict(sub3b)
    _detail_rows(raw)
    norm_3b = normalize_volume_outline(raw)
    if norm_3b.get('new_l2_cast'):
        merged['volume_l2_cast'] = [*(merged.get('volume_l2_cast') or []), *norm_3b['new_l2_cast']]
    if splits := add_allocations(merged, norm_3b):
        merged['chapter_splits'] = splits
    for k in (
        'chapter_outline_summary', 'chapter_roadmap', 'pacing_table', 'pacing_framework',
        'detailed_chapters', 'secret_unlock_ledger',
    ):
        if norm_3b.get(k) and not (k in ('pacing_table', 'pacing_framework') and merged.get(k)):
            merged[k] = norm_3b[k]
    if not merged.get('pacing_table') and not norm_3b.get('detailed_chapters') and _legacy_pacing(sub3b.get('chapters')):
        merged['pacing_table'] = sub3b['chapters']
    return normalize_volume_outline(merged)


def validate_sub3c_rolling_chapters(
    data: dict[str, Any], *, start_chapter: int | None = None, end_chapter: int | None = None,
) -> None:
    if not isinstance(data, dict):
        raise ValueError('3C 滚动续批输出必须是 JSON 对象')
    chapters = _detail_rows(data)
    if not isinstance(chapters, list) or not chapters:
        raise ValueError('3C 滚动续批必须输出非空 detailed_chapters 列表')
    seen: set[int] = set()
    for chapter in chapters:
        if not isinstance(chapter, dict):
            raise ValueError('逐章详纲需要章号与本章经过')
        index = chapter.get('chapter_index', chapter.get('chapter_number', chapter.get('chapter')))
        if type(index) is not int or index < 1 or index in seen:
            raise ValueError('逐章详纲的章号应当为不重复的正整数')
        if not any(_nonempty(chapter.get(k)) for k in ('event_progression', 'core_event', 'summary')):
            raise ValueError(f'第{index}章缺少本章经过（event_progression）')
        seen.add(index)
    if start_chapter is not None and end_chapter is not None and seen != set(range(start_chapter, end_chapter + 1)):
        raise ValueError(f'续批须覆盖指定的第{start_chapter}至{end_chapter}章')
    _normalize_detail_rows(data)
    add_allocations({}, data)
    if [row['chapter_index'] for row in chapters] != sorted(seen):
        raise ValueError('续批的逐章详纲请按章号顺序交付')


def _planned_chapter_lines(chapter: dict[str, Any]) -> list[str]:
    """Keep unwritten choices distinct from accepted facts and offstage knowledge."""
    event = chapter_event_text(chapter.get('event_progression') or chapter.get('core_event')
                               or chapter.get('summary') or chapter.get('chapter_causal_spine'), for_display=True)
    lines = [f"第{chapter['chapter_index']}章《{_nonempty(chapter.get('title'))}》：{event}"]
    for key, label in (
        ('sub_arc_ids', '关联支线'), ('chapter_gain_or_shift', '该章预定结果'), ('protagonist_solo_space', '主角独处与想法'),
        ('protagonist_active_task', '当时所求'), ('character_dynamics', '人物关系'),
        ('state_delta_summary', '预期变化'), ('offscreen_clock_tick', '场外动向，主角未亲历'),
    ):
        text = _flatten_rich_value(chapter.get(key), None)
        if text and not any(text in line for line in lines):
            lines.append(f'{label}：{text}')
    lines.extend(event_lines(chapter))
    return lines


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
    payload, _ = select_sources(payload, payload, start_ch, end_ch)
    allocations = chapter_allocations(payload, start_ch, end_ch)
    if allocations:
        sections.append('\n'.join(allocation_lines(allocations)))
    if project := _outline_project_guidance(payload):
        sections.append(project)
    if plat3c := _resolve_platform_guidance(payload, 'volume_outline', '3C'):
        sections.append(plat3c)
    sections.extend(_volume_guidance(payload))
    if chosen := _nonempty(payload.get('chosen_craft')):
        sections.append('本卷已选的写法，交接下步：' + chosen)
    if isinstance(stages := payload.get('volume_stages'), list):
        if lines := _batch_stage_lines(stages, start_ch, end_ch, allocations):
            sections.append(f'## {_next_cn_sec(sec_i)}、本卷阶段安排\n' + '\n'.join(lines))
            sec_i += 1
    sections.extend(local_cast_lines(payload, end_ch))
    sections.extend(_batch_rhythm(payload, start_ch, end_ch))
    if guide := main_lines(payload.get('protagonist_events') or []):
        sections.append(guide)
    _append_batch_sources(sections, payload, stages, allocations)
    if ref := cast_reference(payload.get('character_arcs') or [], stages, start_ch, end_ch):
        sections.append(ref)
    if payload.get('cast_handoff'):
        sections.append(payload['cast_handoff'])
    if wc := _nonempty(payload.get('world_cursor_prose')):
        sections.append(f'## {_next_cn_sec(sec_i)}、最新跨章《世界游标》（续批顺畅承接前文状态）\n' + wc)
        sec_i += 1
    if prev_tail := payload.get('recent_chapter_summaries'):
        sections.append(f'## {_next_cn_sec(sec_i)}、近期章节（注意区分实绩与章卡预期）\n' + '\n'.join(f'- {x}' for x in prev_tail[-6:]))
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
            sections.append(f'## {_next_cn_sec(sec_i)}、未回收伏笔（按原定窗口备查）\n' + '\n'.join(pr_lines))
            sec_i += 1
    sections.extend(arc_lines(payload.get('sub_arcs'), volume=payload.get('volume_index'), start=start_ch, end=end_ch))
    if history := payload.get('sub_arc_history'):
        sections.append('\n'.join(history))
    if npc_plans := payload.get('active_npc_plans'):
        sections.append(f'## {_next_cn_sec(sec_i)}、人物与势力的计划（作者备查，执行情况以定稿为准）\n' + '\n'.join(f'- {x}' for x in npc_plans[-8:]))
        sec_i += 1
    if planned := payload.get('remaining_planned_chapters'):
        lines = [f'## {_next_cn_sec(sec_i)}、已排好、尚未写成的衔接章节']
        sec_i += 1
        for chapter in sorted(planned, key=lambda row: row['chapter_index']):
            lines.extend(_planned_chapter_lines(chapter))
        sections.append('\n'.join(lines))
    if following := payload.get('next_planned_chapter'):
        sections.append('## 缺口之后已排好的下一章（供衔接，保留原章）\n' + '\n'.join(_planned_chapter_lines(following)))
    if active_cast := payload.get('active_cast_lines'):
        sections.append(f'## {_next_cn_sec(sec_i)}、人物近况（暂离后依事件再会，已故或永久退场者不安排当下出场）\n' + '\n'.join(active_cast))
    if ref_lines_3c := _render_reference_block(payload):
        sections.append('## 补充参考资料（滚动续排与节奏，按需取用）\n' + '\n'.join(ref_lines_3c))
    if _has_planning_refs(payload):
        return '\n\n'.join(sections)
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
            if lc == 'unintroduced' and fa_ch > int(chapter_index):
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

    # Never evict a planned participant in favour of an unrelated high-scoring card.
    scored_chars.sort(key=lambda t: (t[2]['id'] in want_ids, t[0], t[1]), reverse=True)
    scored_worlds.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return {
        'character_cards': [x[2] for x in scored_chars[:max(max_chars, len(want_ids))]],
        'world_cards': [x[2] for x in scored_worlds[:max_worlds]],
        'dead_or_retired_names': dead_or_retired,
        'upcoming_unintroduced': unintroduced,
    }


# ══════════════════════════════════════════════════════════════════════════════
# STEP 4 SUB-STEPS (4A 视角与知情 → 4B 分场细纲)
# ══════════════════════════════════════════════════════════════════════════════

SUB4A_DIRECTOR_PROMPT = (
    '为这一章设计视角与信息披露。接着上章定稿和 world_cursor_in 读本章章纲，沿用本书人称，选择视角人物。'
    '区分章纲里的幕后事实和视角人物掌握的线索，注明信息来路、推断范围和可能的误会。'
    '用 knowledge_boundary 分清各人所知与实际经过。若读者先于人物明白某件事，在 disclosure_order 写明从哪里得知、何时回到当事人。'
    '尚未揭开的答案可记 forbidden_spoiler_terms。\n'
    '若主角改变判断，用 protagonist_inner_shift 记录原判断、促成转变的事实与新判断。先后次序影响理解时再记 causal_order_note。\n'
    '返回 JSON：{"pov":"视角人物ID","characters":["本章在场人物ID"],"narrative_person":"third_limited 或 third_omniscient 或 first 或 second","knowledge_boundary":"各方所知与盲区说明","cast_notes":{"人物ID":"本场实际作用（无作用者不列）"}}；'
    '若本章涉及主角金手指、核心奇物或关键底牌，用 leverage_note 交代本人此刻知道、能用和实际用到的部分，未来机制留在作者资料里。'
    '本书视角允许且确有另一场戏值得亲历时，用 secondary_pov_beats 授权独立副视角。人称切换按需记 person_mix_beats。'
)

SUB4B_SYNOPSIS_ADDENDUM = (
    '依据已定章纲和视角安排分场。把值得让读者经历的事分配到相应场次，标明时空、在场人、起止事件和信息揭示顺序。'
    '在每场的事件设计中，交代人物依据什么采取哪种办法，出现什么阻力或新情况，处置结果怎样改变了人物处境、关系或感受。'
    '独自摸索时保留发现的根据、试验与改法。涉及谈判时交代条件、让步及协议结果。'
    '标明场与场之间经过的时间和衔接事实，最后一场写清章纲中已定的实际落点。\n'
    '交付 JSON 对象。分场数随故事需要。按事件分场时，cast_event_ids 沿用本章安排，'
    'present_cast_ids 只列这一场在场者。提及一个人、听说他的事和亲自见到他分开。'
    'chapter_payoff 写本章真正实现的看点，reader_gains 写读者新看懂的事，人物各自所知另记 knowledge_boundary。'
    '已能从经过体会的含义留给读者，不给写手追加一段解释。\n'
    '{"chapter_script":[{"scene_header":"本场时间地点与处境","cast_event_ids":["本章事件编号"],'
    '"present_cast_ids":["人物卡编号"],"action_and_natural_turn":"事件因由、实际做法、转折怎样发生及导致的结果",'
    '"key_turn_focus":"值得展开的较量、发现或抉择"}],'
    '"chapter_payoff":"本章的阅读满足","reader_gains":"有新发现时写明依据与边界",'
    '"emotional_arc":"情绪和关系的变化","character_initial_moods":{"在场人物ID":"进场心境"},'
    '"chapter_hook":"有余意时写本章已显露的处境或疑问，事情已收住可省略"}。\n'
    '4A 的转念、独处筹谋 solo_thinking_and_prep、事后感受 event_closure_and_aftermath 按需放进发生的那一场，经过已写清即可。'
    '需要单记场末结果用 exit_momentum，跨场略去的过程可记 skip_fast。'
    '成长的触发和变化写 arc_beat，揭示顺序用 disclosure_order，空间限制用 spatial_anchor，人物分工用 cast_notes，持续状态用 world_cursor_out。'
    '确有待兑现的约定或伏笔才记 new_promises，title 是名称，setup 只写已露出的线索，payoff 留给作者，due 记已定的回收章或条件。'
    '指向特定人物或事件的线索，可用 cast_ids、event_ids 关联原编号。'
    '卷纲选定写法沿用 chosen_craft，特殊需要可用 selected_skills。分场按需保留 scene_craft、scene_pov、'
    'scene_pov_mode、bridge_in、bagu_beat_anchor。副视角遵循 4A 既有授权。'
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


def _chapter_continuity(payload: dict[str, Any], detail: dict[str, Any], director: dict[str, Any]) -> list[str]:
    """Keep the accepted outcome and each witness's account distinct from this chapter's plan."""
    from nw.arc_engine import chapter_review_source_evidence
    lines = []
    previous = payload.get('previous_chapters') or []
    tail = str(payload.get('previous_prose_tail') or '').strip()
    if previous and isinstance(previous[-1], dict) and (summary := previous[-1].get('actual_summary')):
        note, _, excerpt = _nonempty(summary).partition('｜章末实写：')
        if excerpt and excerpt in tail.replace('\n', ' '):
            summary = note
        if not re.fullmatch(r'定稿正文约\d+字', _nonempty(summary)):
            lines.append('上章定稿实况：' + _nonempty(summary))
    if tail:
        lines.extend(['## 上章定稿尾段', tail])
    sources = chapter_review_source_evidence(director, detail, [], payload.get('accepted_facts') or [], '', [])
    if facts := sources['recorded_facts']:
        lines.append('## 前文记录（按持有人区分已知、相信和猜测）')
        lines.extend(_flatten_rich_value(row, None) for row in facts)
    return lines


def compile_sub4a_briefing(payload: dict[str, Any]) -> str:
    """Resolve cast and POV from the actual chapter, before the chapter writer plans events."""
    from nw.context.stage_briefings import compile_plan_briefing
    from nw.cast_scene import chapter_cast_brief, scope_mainline
    from nw.director_handoff import chapter_promise_scope, promise_brief
    from nw.director_lens import project_narrative_person
    payload = scope_mainline(chapter_promise_scope(payload), director=True)
    book_person = project_narrative_person(payload.get('project_card_reference') or {}, payload.get('wizard_preferences') or {})
    promises = promise_brief(payload)
    cast_brief = chapter_cast_brief(payload, director=True)
    detail = payload.get('current_detailed_chapter') or {}
    if not isinstance(detail, dict) or not detail.get('event_progression'):
        base_4a = compile_plan_briefing('chapter_card', {**payload, 'active_promises': []})
        from nw.operational_cards import extract_routing_signals_from_payload, render_operational_cards_block
        _sig4_fb = extract_routing_signals_from_payload(payload)
        _extra_fb: list[str] = [base_4a]
        if promises:
            _extra_fb.append(promises)
        if cast_brief:
            _extra_fb.append(cast_brief)
        if book_person:
            _extra_fb.append('本书已选叙述人称与视角：' + book_person)
        try:
            from nw.director_lens import format_4a_pov_plan_block, infer_chapter_pov_plan
            _pov_fb = infer_chapter_pov_plan(
                detail if isinstance(detail, dict) else {},
                combo_profile=_sig4_fb.get('combo_profile'),
                genre_ids=_sig4_fb.get('genre_ids'),
                book_narrative_person=book_person,
                chapter_index=int(payload.get('chapter_index') or 1),
                paradigm_id=str(_sig4_fb.get('paradigm_id') or ''),
            )
            if _pov_fb_blk := format_4a_pov_plan_block(_pov_fb):
                _extra_fb.append(_pov_fb_blk)
        except Exception:
            pass
        if _has_planning_refs(payload):
            return '\n'.join(_extra_fb)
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
    if cast_brief:
        lines.append(cast_brief)
    if isinstance(_bo4a := payload.get('book_outline'), dict) and _bo4a:
        _bo4a_bits = [
            f'{lbl}：{_format_value(_bo4a.get(k) or (_bo4a.get("core_conflict_direction") if k == "conflict" else None), 140)}'
            for k, lbl in (
                ('core_selling_point', '核心卖点'),
                ('conflict', '全书主线冲突'),
                ('golden_finger', '核心金手指与代价'),
            )
            if _nonempty(_bo4a.get(k) or (_bo4a.get('core_conflict_direction') if k == 'conflict' else None))
        ]
        if _bo4a_bits:
            lines.append('全书核心锚点：' + '；'.join(_bo4a_bits))
    for key, label in (
        ('locations', '本章地点'),
        ('protagonist_active_task', '主角在办的事'),
        ('protagonist_solo_space', '主角自己的时间与独写片段'),
        ('narrative_speed_mix', '卷纲已定的详略'),
        ('phase', '本章进展'), ('pace', '本章节奏与详略'),
        ('sub_arc_ids', '关联支线（排期索引，按本章经过取用）'),
        ('obstacle_and_info_gap', '本章核心阻力与信息差'),
        ('event_conditions', '本章行动实际依赖的条件'),
        ('story_time_and_span', '书内时间'),
        ('offscreen_clock_tick', '场外同时推进'),
        ('tension_level', '本章张力等级'),
        ('character_dynamics', '人物交情与动态'),
        ('chapter_gain_or_shift', '本章预期留下的结果，开场时尚未发生'),
        ('present_cast_ids', '拟出场人物ID'),
    ):
        value = detail.get(key) or (detail.get('protagonist_drive') if key == 'protagonist_active_task' else None)
        if value:
            rendered = _nonempty(value) if key in ('chapter_gain_or_shift', 'character_dynamics') else _format_value(value, 1200)
            lines.append(f'{label}：{rendered}')
    if promises:
        lines.append(promises)
    if people := payload.get('character_cards'):
        from nw.cast_profiles import chapter_profile_text
        lines.append('## 本章人物各自所求和判断依据（同一件事，各人只凭自己的见闻做决定）')
        lines.extend(chapter_profile_text(c, director=True) for c in people)
    lines.extend(local_people(detail, director=True))
    ordinary, _clock_worlds_4a = _split_world_and_clock_cards(payload.get('world_cards'))
    lines.extend(world_handoff.knowledge_lines(payload))
    lines.extend(chapter_planning.world_context(ordinary, [detail], level='chapter'))
    if _clk_4a := _render_villain_and_npc_clock_section(_clock_worlds_4a):
        lines.append(_clk_4a)
    wc_prose = _chapter_cursor_text(payload, detail)
    if wc_prose:
        lines.append('上章延续《世界游标》：\n' + wc_prose[:900])
    lines.extend(_chapter_continuity(payload, detail, {}))
    for key, label in (
        ('dead_or_retired_guard', '已退场或离场人物名单'),
        ('upcoming_unintroduced', '尚未到登场章的人物'),
    ):
        if value := payload.get(key):
            lines.append(f'{label}：{_format_value(value, 1000)}')
    if arc_brief := str(payload.get('active_arc_brief') or '').strip():
        lines.append(arc_brief)
    if lock := (payload.get('secret_locks') or {}).get('prompt_block'):
        lines.append(str(lock))
    if book_person:
        lines.append('本书已选叙述人称与视角：' + book_person)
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
    if plat4a := _resolve_platform_guidance(payload, 'chapter_card', '4A'):
        lines.append('\n' + plat4a)
    if _has_planning_refs(payload):
        return '\n'.join(lines)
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
    return '\n'.join(lines)


def lookup_volume_book_condition(payload: dict[str, Any], query: dict[str, Any]) -> str:
    raw = (payload.get('book_outline') or {}).get('golden_finger_tree')
    if query.get('field') == 'golden_finger_tree' and isinstance(raw, str):
        return '大纲原定的能力设定：\n' + raw
    if query.get('field') == 'golden_finger_tree.hard_limits_and_risks' and (value := _nonempty(_volume_ability_tree(raw).get('hard_limits_and_risks'))):
        return '大纲原定的使用条件与风险：\n' + value
    return '该大纲栏目没有可供核对的原文。'


def lookup_chapter_world_condition(payload: dict[str, Any], query: dict[str, Any]) -> str:
    """Read one field from a named, in-scope world card without adding events."""
    event = str(query.get('kb_query') or '').strip()
    subject = str(query.get('world_card') or '').strip()
    field = str(query.get('field') or '').strip()
    if not event or not subject or not field:
        return '请指定要核对的事、世界卡及栏目。'
    cards = world_handoff.public_worlds(payload.get('world_cards') or []) if field in chapter_planning._CONDITIONS else []
    matched = [c for c in cards if subject in (c.get('id'), c.get('card_id'), c.get('name'), c.get('title'))]
    if not matched:
        matched = [c for c in cards if subject in str(c.get('name') or c.get('title') or '')]
    if len(matched) != 1 or not (value := matched[0].get(field)):
        return '未能确定所指世界卡的该项条件。依已批经过编排，保留未定之处。'
    card = matched[0]
    return (f"关于「{event}」，查得《{card.get('name') or card.get('title') or subject}》{field} 原文：\n"
            + (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
            + '\n据此判断这项行动能否成立，并保留卷纲为它选定的详略。')


def _chapter_cursor_text(payload: dict[str, Any], detail: dict[str, Any]) -> str:
    from nw.fact_ledger import chapter_cursor_excerpt, format_world_cursor_prose
    cursor = payload.get('world_cursor_in')
    if isinstance(cursor, dict) and cursor:
        return format_world_cursor_prose(chapter_cursor_excerpt(cursor, detail))
    return str(payload.get('world_cursor_prose') or '').strip()


def compile_sub4b_briefing(payload: dict[str, Any]) -> str:
    """Give the chapter writer the approved story and the sources that bear on it."""
    from nw.context.stage_briefings import compile_plan_briefing

    from nw.cast_scene import chapter_cast_brief, scope_mainline
    from nw.director_handoff import chapter_promise_scope, promise_brief
    payload = scope_mainline(chapter_promise_scope(payload), director=False)
    promises = promise_brief(payload)
    cast_brief = chapter_cast_brief(payload, director=False)
    detail = payload.get('current_detailed_chapter') or {}
    if not isinstance(detail, dict) or not detail.get('event_progression'):
        base_4b = compile_plan_briefing('chapter_card', {**payload, 'active_promises': []})
        if promises:
            base_4b += '\n' + promises
        if _has_planning_refs(payload):
            return '\n'.join(s for s in (base_4b, cast_brief) if s)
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
        from nw.plot_pacing_specs import format_bagu_step_guidance
        _xy4b_fb = format_xingyue_step_guide('chapter_card', '4B')
        _bg4b_fb = format_bagu_step_guidance(payload, 'chapter_card', '4B')
        _parts_4b_fb = [base_4b]
        if cast_brief:
            _parts_4b_fb.append(cast_brief)
        if op4b:
            _parts_4b_fb.append(op4b)
        if _xy4b_fb:
            _parts_4b_fb.append(_xy4b_fb)
        if _bg4b_fb:
            _parts_4b_fb.append(_bg4b_fb)
        return '\n'.join(_parts_4b_fb)
    lines = [f"## 本卷已确认的第{payload.get('chapter_index', '')}章《{detail.get('title', '')}》"]
    if cast_brief:
        lines.append(cast_brief)
    if isinstance(_bo4b := payload.get('book_outline'), dict) and _bo4b:
        _bo4b_bits = [
            f'{lbl}：{_format_value(_bo4b.get(k) or (_bo4b.get("core_conflict_direction") if k == "conflict" else None), 150)}'
            for k, lbl in (
                ('core_selling_point', '核心卖点'),
                ('conflict', '全书主线冲突'),
                ('golden_finger', '核心金手指与代价'),
            )
            if _nonempty(_bo4b.get(k) or (_bo4b.get('core_conflict_direction') if k == 'conflict' else None))
        ]
        if _bo4b_bits:
            lines.append('全书核心锚点：' + '；'.join(_bo4b_bits))
    for key, label in (
        ('event_progression', '本章经过'), ('locations', '卷纲涉及的地点'), ('protagonist_active_task', '主角在办的事'),
        ('protagonist_solo_space', '主角自己的时间与独写片段（可独立成场或自然展开，勿硬塞配角打断）'),
        ('phase', '本章进展'), ('pace', '本章节奏与详略'),
        ('sub_arc_ids', '关联支线（排期索引，按本章经过取用）'),
        ('obstacle_and_info_gap', '本章核心阻力与信息差'),
        ('chapter_causal_spine', '卷纲定下的主线'),
        ('narrative_speed_mix', '卷纲已定的详略'), ('event_conditions', '本章行动实际依赖的条件'),
        ('character_dynamics', '校对人物相处时参照的交情'),
        ('chapter_hook', '作者掌握的章尾形势，分场只取视角人物能觉察的部分'),
        ('offscreen_clock_tick', '同时发生的幕后事'), ('story_time_and_span', '时间'),
        ('stage_engine', '卷纲指定的章型'), ('chosen_craft', '本章选用的手法'),
    ):
        value = detail.get(key)
        if key == 'protagonist_active_task' and not value:
            value = detail.get('protagonist_drive')
        if value:
            rendered = chapter_event_text(value, for_display=True) if key == 'event_progression' else _nonempty(value)
            lines.append(f'{label}：{rendered}')
    if carry := detail.get('chapter_gain_or_shift'):
        lines.extend(['## 下章接续的预定结果（本章经过成立之后才可据此行动）', _nonempty(carry)])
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
    lines.extend(_chapter_continuity(payload, detail, director))
    if promises:
        lines.append(promises)
    if payload.get('character_cards'):
        from nw.cast_profiles import chapter_profile_text
        lines.append('## 本章人物的处事与交锋（各人私下盘算只影响自己的选择，视角人物依可见表现判断）')
        lines.extend(chapter_profile_text(c, director=False) for c in payload['character_cards'])
    lines.extend(local_people(detail, director=False))
    ordinary, _clk_w4b = _split_world_and_clock_cards(payload.get('world_cards'))
    lines.extend(world_handoff.knowledge_lines(payload))
    lines.extend(chapter_planning.world_context(ordinary, [detail], level='chapter'))
    if _clk_4b_txt := _render_villain_and_npc_clock_section(_clk_w4b):
        lines.append(_clk_4b_txt)
    if ordinary:
        lines.append('如选择取决于未知条件，可先核对原文 '
                     '{"kb_query":"要确认的事","world_card":"卡ID或全名","field":"所需栏目"}。')
    if not (isinstance(director, dict) and director.get('world_cursor_in')):
        wc_prose_4b = _chapter_cursor_text(payload, detail)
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
    if plat4b := _resolve_platform_guidance(payload, 'chapter_card', '4B'):
        lines.append('\n' + plat4b)
    if _has_planning_refs(payload):
        return '\n'.join(lines)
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
        ('new_character_cards', '本章新增配角/信息源卡'),
        ('cast_notes', '配角分工'),
        ('arc_beat', '人物变化落点'),
        ('knowledge_boundary', 'POV 知情边界'),
        ('forbidden_spoiler_terms', '本章尚未解锁的底层机密词'),
        ('protagonist_inner_shift', '主角原来的想法和促使他改念的经历（本场可用 protagonist_inner_shift）'),
        ('solo_thinking_and_prep', '独处时他要想清或试出的事'),
        ('causal_order_note', '先经历什么才有后来的判断（本场可用 causal_order_note）'),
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
        val = _nonempty(value) if k in (
            'knowledge_boundary', 'disclosure_order', 'causal_order_note', 'secondary_pov_beats',
            'person_mix_beats', 'protagonist_inner_shift', 'characters', 'cast_notes',
        ) else _format_value(value, 480)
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
        if not _nonempty(out.get('reader_gains')) and plg.get('reader_gains'):
            out['reader_gains'] = _flatten_rich_value(plg['reader_gains'], None)
        if not _nonempty(out.get('chapter_payoff')):
            gains = {key: value for key, value in plg.items() if key != 'reader_gains'}
            if gains:
                out['chapter_payoff'] = _flatten_rich_value(gains, None)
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
            if action := chapter_planning.sequence(sc):
                row_sc['action_and_natural_turn'] = action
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
    # The scene planner can elaborate the story but cannot change who knows what.
    for key in ('pov', 'narrative_person', 'knowledge_boundary', 'disclosure_order', 'secondary_pov_beats',
                'person_mix_beats', 'leverage_note', 'world_cursor_in'):
        if norm_4a.get(key):
            merged[key] = norm_4a[key]
        elif key in ('secondary_pov_beats', 'person_mix_beats') and (key in sub4a or sub4a.get('pov') or sub4a.get('cast_events')):
            # The replacement script cannot grant itself a new viewpoint during repair.
            merged.pop(key, None)
    # Preserve other 4A decisions if 4B omitted them.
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
    if sub4a.get('cast_events'):
        merged['cast_events'] = sub4a['cast_events']
    for k in ('time_id', 'main_event_ids'):
        if k in sub4a:
            merged[k] = sub4a[k]
    return normalize_chapter_card(merged)


# ══════════════════════════════════════════════════════════════════════════════
# STEP 5 SUB-STEP 5A (板块127 场景设计转译导演单 → 交给 5B 全规则正文落笔)
# ══════════════════════════════════════════════════════════════════════════════

SUB5A_TRANSLATE_PROMPT = (
    NON_PROSE_BOUNDARY + '\n'
    '设计转译原则　为缺少分场细纲的旧版章纲整理事件节奏和转场。按既定人称、经过和结果安排详略，标明前情、信息来源、'
    '决定转折的事件和本场实际落点。机械微动作不列入事件设计。\n'
    '交付 JSON。scene_focus 写本场最值得经历的事，narrative_person_and_lens 写人称和视角，'
    'beat_translations 按事件分段。每项用 beat 写这一段的事，observable_craft 写本段要交代的事实和依据，'
    'ending_action_and_thought 写处置结果和认识变化。按需补 camera_shot（地点与切入处）、cause_and_stance（各人缘由）、'
    'causal_trigger_and_mind（触动与取舍）、weight_and_pacing（详略）。chapter_close_landing 写本次落点。\n'
    '如有需要，保留 protagonist_arc_shift（人物的变化）、rhythm_gear_plan（节奏）、camera_and_scene_plan（场面）、'
    'hard_cut_transitions（转场）、compression_and_bans（略写处）、info_layer_plan（读者能得知的事）。'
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
        lines = ['【板块127 写作参考】供判断哪些信息应留给正文作者。这里只安排事件、详略和转场。']
        for it in conv_rules:
            lines.append(f"- 【{it.get('key', '')}】{it.get('excerpt', '')}")
        rule_block = '\n'.join(lines) + '\n\n'
    # Keep history (V), but leave voice samples (IV) and prose continuation (VI) to 5B.
    trimmed_brief = re.split(r'(?m)^## 六、', writer_user_briefing, maxsplit=1)[0].strip()
    trimmed_brief = re.sub(
        r'(?ms)^## 四、(?:流派执笔手法与语感锚点|本书语感规范与具象软示范).*?(?=^## 五、|\Z)',
        '', trimmed_brief,
    ).strip()
    return [
        {'role': 'system', 'content': SUB5A_TRANSLATE_PROMPT},
        {'role': 'user', 'content': rule_block + trimmed_brief},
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
        for b in beats:
            if isinstance(b, str) and b.strip():
                clean_beats.append({'beat': b.strip()})
                continue
            if not isinstance(b, dict):
                continue
            row = {
                'beat': _flatten_rich_value(b.get('beat') or b.get('title') or b.get('name') or b.get('stage'), None),
                'camera_shot': _flatten_rich_value(b.get('camera_shot') or b.get('shot') or b.get('location') or b.get('setting'), None),
                'cause_and_stance': _flatten_rich_value(b.get('cause_and_stance') or b.get('stance') or b.get('motivation') or b.get('setup'), None),
                'causal_trigger_and_mind': _flatten_rich_value(b.get('causal_trigger_and_mind') or b.get('trigger') or b.get('inner_turn'), None),
                'observable_craft': _flatten_rich_value(b.get('observable_craft') or b.get('action') or b.get('craft') or b.get('clash'), None),
                'ending_action_and_thought': _flatten_rich_value(b.get('ending_action_and_thought') or b.get('ending') or b.get('outcome') or b.get('result') or b.get('transition'), None),
                'weight_and_pacing': _flatten_rich_value(b.get('weight_and_pacing') or b.get('pacing') or b.get('weight'), None),
            }
            if any(row.values()):
                clean_beats.append(row)
    top = {
        'narrative_person_and_lens': _flatten_rich_value(parsed.get('narrative_person_and_lens') or parsed.get('lens'), None),
        'protagonist_arc_shift': _flatten_rich_value(parsed.get('protagonist_arc_shift') or parsed.get('arc_shift'), None),
        'rhythm_gear_plan': _flatten_rich_value(parsed.get('rhythm_gear_plan') or parsed.get('rhythm'), None),
        'camera_and_scene_plan': _flatten_rich_value(parsed.get('camera_and_scene_plan') or parsed.get('camera_plan'), None),
        'scene_focus': _flatten_rich_value(parsed.get('scene_focus') or parsed.get('focus'), None),
        'hard_cut_transitions': _flatten_rich_value(parsed.get('hard_cut_transitions') or parsed.get('transitions'), None),
        'compression_and_bans': _flatten_rich_value(parsed.get('compression_and_bans') or parsed.get('pruning'), None),
        'info_layer_plan': _flatten_rich_value(parsed.get('info_layer_plan') or parsed.get('info_plan'), None),
        'beat_translations': clean_beats,
        'chapter_close_landing': _flatten_rich_value(parsed.get('chapter_close_landing') or parsed.get('ending_hook') or parsed.get('chapter_hook'), None),
    }
    if not clean_beats and not any(v for k, v in top.items() if k != 'beat_translations'):
        return None
    return top


def format_translation_plan_for_writer(plan: dict[str, Any] | None) -> str:
    if not isinstance(plan, dict) or not any(plan.values()):
        return ''
    lines = ['## 附、子步骤 5A 事件节奏、过程精缩与转场调度单']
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
    for idx, b in enumerate(plan.get('beat_translations') or (), 1):
        lines.append(f"- 第 {idx} 场/拍｜{b.get('beat') or f'事件拍{idx}'}")
        if b.get('camera_shot'):
            lines.append(f"  · 地点定场与事件切口（一两笔即可）：{b['camera_shot']}")
        if b.get('cause_and_stance'):
            lines.append(f"  · 人物当时的处境：{b['cause_and_stance']}")
        if b.get('causal_trigger_and_mind'):
            lines.append(f"  · 人物亲历触动与抉择：{b['causal_trigger_and_mind']}")
        if b.get('observable_craft'):
            lines.append(f"  · 当事人的做法：{b['observable_craft']}")
        if b.get('ending_action_and_thought'):
            lines.append(f"  · 本段收场：{b['ending_action_and_thought']}")
        if b.get('weight_and_pacing'):
            lines.append(f"  · 详略与时间跨度：{b['weight_and_pacing']}")
    if plan.get('chapter_close_landing'):
        lines.append(f"- 本次写到：{plan['chapter_close_landing']}")
    return '\n'.join(lines)
