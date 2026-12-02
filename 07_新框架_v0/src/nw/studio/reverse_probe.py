"""Reverse-Engineering & Live Client Replication Gap-Finder (`reverse_probe.py`).

Given any high-quality benchmark novel excerpt (pasted directly or selected from a staging book),
this engine diagnoses what our current six-step writing client CANNOT yet produce or accidentally
chokes via overly strict gates:

  1. Deterministic Gate False-Positive Probe: runs the benchmark excerpt through our REAL
     `nw.pre_review_gate.run_pre_review_gate` to catch `PRE_*` rules that misclassify great prose.
  2. Reverse Blueprinting (0-Token heuristic OR LLM anonymized blueprint): infers the upstream
     character/chapter/scene cards and POV facts needed to write that quality level without copying
     source names or plot.
  3. Deterministic Client Plumbing Audit: runs that blueprint through our REAL `nw.cards` schema,
     `nw.context.story._filter_settings_for_pov`, `nw.writing_craft.build_situation_card`, and
     `nw.context.briefing_compiler.compile_writer_briefing` to detect dropped fields, unsupported
     schema concepts, and KB/technique coverage gaps.
  4. Optional Live Sandbox Replication + 8-Dimension Blind Judge (deep mode): invokes the real
     Step 5 writer prompt on the anonymized blueprint, then scores benchmark vs client replica
     across all 8 micro-craft dimensions and attributes gaps into 4 actionable buckets:
       - `schema_or_plumbing_gap`
       - `gate_false_positive`
       - `kb_or_craft_missing` (one-click promotable into `craft_technique_cards`)
       - `prompt_guidance_gap` (human-reviewed proposal; never auto-mutates system prompts)
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

from nw.cards import _LISTS, _MAPS, _OPTIONAL, _REQUIRED
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import WRITE_PROMPT, _filter_settings_for_pov
from nw.pre_review_gate import run_pre_review_gate
from nw.studio.catalog import canonical_types, type_map
from nw.studio.corpus_audit import (
    MICRO_CRAFT_DIMENSIONS,
    MICRO_CRAFT_MAP,
    SCENE_SLOT_LABELS,
    SIX_STEP_LABELS,
    USAGE_MODES,
    audit_material_coverage,
    infer_craft_dimension,
    infer_scene_slot,
    list_craft_technique_cards,
    upsert_craft_technique_card,
)
from nw.studio.library_util import encode, timestamp
from nw.task_models import canonical
from nw.voice_specs import compile_book_voice_spec
from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE, build_situation_card


def _call_json_llm(
    provider: Any,
    model: str,
    params: dict[str, Any] | None,
    messages: list[dict[str, str]],
    label: str,
) -> dict[str, Any]:
    call_params = dict(params or {})
    if model and 'model' not in call_params and getattr(provider, 'name', '') != 'fake':
        call_params['model'] = model
    res = provider.generate(messages, **call_params)
    raw_txt = str(getattr(res, 'text', '') or '').strip()
    if raw_txt.startswith('```'):
        raw_txt = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw_txt, flags=re.S).strip()
    try:
        parsed = json.loads(raw_txt)
    except Exception:
        m = re.search(r'\{.*\}', raw_txt, flags=re.S)
        if not m:
            raise ValueError(f'{label}未返回合法 JSON 对象')
        parsed = json.loads(m.group(0))
    if not isinstance(parsed, dict):
        raise ValueError(f'{label}必须返回 JSON 对象')
    return parsed

REVERSE_PROBE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS reverse_gap_reports (
 id TEXT PRIMARY KEY,
 source_book_id TEXT NOT NULL DEFAULT '',
 source_title TEXT NOT NULL DEFAULT '',
 excerpt_title TEXT NOT NULL DEFAULT '',
 excerpt_sha256 TEXT NOT NULL,
 excerpt_text TEXT NOT NULL,
 genre_ids_json TEXT NOT NULL DEFAULT '[]',
 scene_slot TEXT NOT NULL DEFAULT 'confrontation',
 mode TEXT NOT NULL DEFAULT 'fast',
 metrics_json TEXT NOT NULL DEFAULT '{}',
 blueprint_json TEXT NOT NULL DEFAULT '{}',
 plumbing_audit_json TEXT NOT NULL DEFAULT '{}',
 gate_audit_json TEXT NOT NULL DEFAULT '{}',
 replication_draft TEXT NOT NULL DEFAULT '',
 comparison_json TEXT NOT NULL DEFAULT '{}',
 gaps_json TEXT NOT NULL DEFAULT '[]',
 promoted_ids_json TEXT NOT NULL DEFAULT '[]',
 summary TEXT NOT NULL DEFAULT '',
 readiness_score INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reverse_gap_created ON reverse_gap_reports(created_at DESC);
'''

GAP_BUCKET_LABELS: dict[str, str] = {
    'schema_or_plumbing_gap': '架构/字段/透传缺口（需改代码）',
    'gate_false_positive': '机检/规则误伤好文（需调宽或豁免）',
    'kb_or_craft_missing': '题材/步骤技法库缺口（可一键入库）',
    'prompt_guidance_gap': '写作指引盲区（供人工审核迭代）',
}

_CJK_RE = re.compile(r'[\u4e00-\u9fff]')
_QUOTE_RE = re.compile(r'[“「『][^”」』]{2,400}[”」』]')
_INNER_CUE_RE = re.compile(r'(?:心想|暗道|心底|心头|念头|盘算|暗骂|忍不住|分明|莫非|难道|可笑|不对劲|糟了|稳住|冷笑|咬牙)')
_SPATIAL_CUE_RE = re.compile(r'(?:门框|台阶|柜台|桌案|檐下|窗外|廊下|墙角|灯影|茶盏|袖口|掌心|转身|抬眼|跨步|退半步|俯身|侧身|光影|雨丝|风声)')
_TRANSITION_CUE_RE = re.compile(r'(?:半炷香|次日|入夜|转眼|不多时|片刻后|天色|推门|走出|回到|当夜|翌日|一盏茶|三日后)')
_PAYOFF_CUE_RE = re.compile(r'(?:脸色骤变|脸色一白|失态|倒吸|僵住|手一抖|哑口无言|落袋|到手|翻盘|改口|忌惮|骇然|彻底服了|底牌)')

_EXTRA_ALLOWED: dict[str, set[str]] = {
    'character': {'casting', 'asymmetric_relations', 'arc_milestones', 'state_history', 'updated_at_chapter', 'visibility', 'text', 'creation_reason'},
    'chapter': {'updated_at_chapter', 'word_budget', 'visibility', 'text', 'creation_reason'},
    'scene': {'word_budget', 'chapter_word_budget', 'length_policy', 'visibility', 'creation_reason'},
}

# Semantic aliases for fields ALREADY supported by our real card schemas / state machine.
# Prevents LLM reverse-probes from reporting already-implemented capabilities as schema gaps.
_COVERED_SCHEMA_CONCEPTS: dict[str, tuple[tuple[tuple[str, ...], str], ...]] = {
    'character': (
        (('appellation', '称呼', '俗称', '绰号', '尊称'), 'character.appellations'),
        (('relationship_receipt', 'shared_history', '关系往事', '实证往事', '跨代关系', '旧日记录'), 'character.asymmetric_relations[].shared_history + memory_anchor'),
        (('信息边界', '情报来源', '知情范围', '知情边界', 'knowledge_scope', 'knowledge_boundary', 'info_scope'), 'character.knowledge_scope + pov_facts'),
        (('未公开', '隐藏身份', '身份真相', 'secret_identity', '真实身份'), 'card.visibility + casting.secret_identity + story_state'),
        (('态度', '位阶', '认知', 'perceived_tier', 'surface_attitude'), 'character.asymmetric_relations'),
    ),
    'chapter': (
        (('payoff_checkpoint', '回报节点', '兑现节点', '爽点节点'), 'chapter.chapter_payoff + reader_gains + chapter_hook + promise'),
        (('信息释放顺序', '揭示顺序', 'disclosure_order', 'reveal_order'), 'chapter.disclosure_order'),
        (('背景变化因果链', '因果链', '前情承接'), 'chapter.inherits_from + plot_beats + world.history'),
        (('知情边界', '信息边界', 'knowledge_boundary'), 'chapter.knowledge_boundary'),
        (('空间', '遮挡', '感官', 'spatial_anchor', 'sensory_access'), 'chapter.spatial_anchor + location'),
    ),
    'scene': (
        (('sensory_access', 'spatial_anchor', '感官', '感知上限', '遮挡物', '空间位置', '镜头位置'), 'scene.spatial_anchor + location'),
        (('悬置边界', '未解释事件', '信息释放顺序', '揭示顺序', 'disclosure_order', 'handoff_and_knowledge_gap'), 'scene.allowed_disclosure + disclosure_order + entering_state'),
        (('并行焦点', '切换触发', '围观者反馈', '情绪证据', 'emotional_evidence_sequence'), 'scene.plot_beats + emotional_arc + character_initial_moods'),
    ),
}

_ANCIENT_OR_XIANXIA_GENRES = frozenset({
    'GENRE_XIANXIA', 'GENRE_WUXIA', 'GENRE_LISHI', 'GENRE_GUDAI_YANQING',
    'GENRE_QUANMOU', 'GENRE_GONGTING', 'GENRE_XUANHUAN', 'GENRE_QIHUAN',
})
_MODERN_DRIFT_IN_ANCIENT_RE = re.compile(
    r'(?:外埠船|渡棚|班筹|潮口|炭买少了|收错的油|漏发的工钱|试工名额|退掉的班|票根|那张票|船钱|工时|去程一个戳|外婆|'
    r'手机|微信|地铁|电梯|写字楼|工位|物业监控|PPT|KPI|打卡|公司前台|空调外机)'
)
_GENERIC_SANDBOX_NAMES = frozenset({
    '甲主角', '乙对手', '丙配角', '主角', '对手', '配角', '长辈', '执事', '来客', '师兄', '师弟', '掌柜', '路人',
})


def _covered_by_existing_schema(kind: str, field_name: str, reason: str = '') -> str:
    """Return the existing schema capability name if `field_name` is already supported, else ''."""
    clean_kind = str(kind or 'scene').strip().lower()
    raw_name = str(field_name or '').strip()
    if not raw_name:
        return ''
    allowed = _allowed_fields_for_kind(clean_kind)
    if raw_name in allowed:
        return f'{clean_kind}.{raw_name}'
    name_low = raw_name.lower()
    for keywords, covered_by in _COVERED_SCHEMA_CONCEPTS.get(clean_kind, ()):
        if any(kw.lower() in name_low for kw in keywords):
            return covered_by
    probe = f'{raw_name} {reason}'.lower()
    for keywords, covered_by in _COVERED_SCHEMA_CONCEPTS.get(clean_kind, ()):
        if any(kw.lower() in probe for kw in keywords):
            return covered_by
    return ''


def _extract_sandbox_proper_names(blueprint: dict[str, Any]) -> list[str]:
    """Collect fictional proper names invented in the anonymized blueprint so they never leak into reusable KB cards."""
    names: list[str] = []
    seen: set[str] = set()
    for c in (blueprint.get('character_cards') or ()):
        if not isinstance(c, dict):
            continue
        nm = str(c.get('name') or '').strip()
        if not nm or nm in _GENERIC_SANDBOX_NAMES or len(nm) < 2 or len(nm) > 5:
            continue
        if nm not in seen:
            seen.add(nm)
            names.append(nm)
        # 3-char Chinese names (e.g. 岑小满) frequently appear by 2-char given name (小满) in dialogue!
        if len(nm) == 3 and re.fullmatch(r'[\u4e00-\u9fff]{3}', nm):
            short_nm = nm[1:]
            if short_nm not in seen and short_nm not in _GENERIC_SANDBOX_NAMES:
                seen.add(short_nm)
                names.append(short_nm)
    return names


def _detect_reusable_card_pollution(
    text_blob: str,
    *,
    sandbox_names: list[str],
    genre_ids: list[str],
) -> str:
    """Return a non-empty pollution reason if a reusable card leaks synthetic blueprint names or cross-era drift."""
    blob = str(text_blob or '').strip()
    if not blob:
        return ''
    leaked_names = [nm for nm in sandbox_names if nm in blob]
    if leaked_names:
        return f"卡片泄漏了测试蓝图虚构人名（{'、'.join(leaked_names[:3])}），不可直接作为通用素材入库"
    if any(g in _ANCIENT_OR_XIANXIA_GENRES for g in genre_ids):
        if m := _MODERN_DRIFT_IN_ANCIENT_RE.search(blob):
            return f"古风/仙侠题材卡片混入了跨时代/渡口职场串味词「{m.group(0)}」"
    return ''


def _allowed_fields_for_kind(kind: str) -> set[str]:
    return (
        set(_REQUIRED.get(kind, ()))
        | set(_OPTIONAL.get(kind, ()))
        | set(_LISTS.get(kind, ()))
        | set(_MAPS.get(kind, ()))
        | {'holders', 'tags', 'unknowns'}
        | _EXTRA_ALLOWED.get(kind, set())
    )


def analyze_excerpt_metrics(text: str) -> dict[str, Any]:
    """Compute deterministic prose craftsmanship metrics and active micro-craft signals."""
    raw = str(text or '').strip()
    cjk_chars = len(_CJK_RE.findall(raw))
    paras = [p.strip() for p in re.split(r'\n\s*\n|\n', raw) if p.strip()]
    sentences = [s.strip() for s in re.split(r'[。！？!?]+', raw) if len(_CJK_RE.findall(s)) >= 2]
    avg_sentence = round(sum(len(_CJK_RE.findall(s)) for s in sentences) / max(1, len(sentences)), 1)
    quote_chars = sum(len(_CJK_RE.findall(m.group(0))) for m in _QUOTE_RE.finditer(raw))
    dialogue_ratio = round(quote_chars / max(1, cjk_chars), 3)
    inner_hits = len(_INNER_CUE_RE.findall(raw))
    spatial_hits = len(_SPATIAL_CUE_RE.findall(raw))
    transition_hits = len(_TRANSITION_CUE_RE.findall(raw))
    payoff_hits = len(_PAYOFF_CUE_RE.findall(raw))
    em_dash_count = raw.count('——')
    excl_count = raw.count('！') + raw.count('!')

    active_dimensions: list[str] = []
    if dialogue_ratio >= 0.22:
        active_dimensions.append('verbal_duel')
    if inner_hits >= 2:
        active_dimensions.append('inner_monologue_shift')
    if spatial_hits >= 2:
        active_dimensions.append('spatial_camera')
    if transition_hits >= 1:
        active_dimensions.append('transition_craft')
    if payoff_hits >= 1:
        active_dimensions.append('payoff_chain')
    if not active_dimensions:
        active_dimensions.append('diction_cadence')

    return {
        'cjk_chars': cjk_chars,
        'paragraphs': len(paras),
        'sentences': len(sentences),
        'avg_sentence_cjk': avg_sentence,
        'dialogue_ratio': dialogue_ratio,
        'inner_cue_hits': inner_hits,
        'spatial_cue_hits': spatial_hits,
        'transition_cue_hits': transition_hits,
        'payoff_cue_hits': payoff_hits,
        'em_dash_count': em_dash_count,
        'exclamation_count': excl_count,
        'detected_dimensions': active_dimensions,
    }


def probe_excerpt_against_gate(
    excerpt_text: str,
    genre_ids: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run a high-quality benchmark excerpt through our REAL `pre_review_gate` to catch false positives."""
    norm_genres = canonical_types(list(genre_ids)) if genre_ids else ['GENRE_XIANXIA']
    voice_spec = compile_book_voice_spec(norm_genres)
    gate_res = run_pre_review_gate(
        None,
        'reverse_probe',
        excerpt_text,
        voice_spec=voice_spec,
    )
    issues = list(gate_res.get('issues') or ())
    fp_gaps: list[dict[str, Any]] = []
    for iss in issues:
        code = str(iss.get('code') or '')
        sev = str(iss.get('severity') or 'warning')
        tier = str(iss.get('tier') or '')
        # Ignore trivial short-excerpt word-budget / broken-tail false alarms if excerpt is a mid-chapter snippet
        if code in ('PRE_WORD_BUDGET',):
            continue
        fp_gaps.append({
            'bucket': 'gate_false_positive',
            'bucket_label': GAP_BUCKET_LABELS['gate_false_positive'],
            'severity': 'high' if sev == 'hard' or tier == 'review_required' else 'medium',
            'code': code,
            'dimension': 'diction_cadence',
            'title': f'机检规则 {code} 误伤高质量标杆片段',
            'detail': f"高质量标杆文本触发了 {code}（severity={sev}, tier={tier}）：{iss.get('message', '')}",
            'quote': str(iss.get('quote') or '')[:160],
            'suggested_fix': f"复核 pre_review_gate.py 中 {code} 的阈值或语境豁免条件（如对白/高张力动作/心理停顿豁免），避免把真人好文误改平。",
        })
    return {
        'passed': bool(gate_res.get('passed', True)),
        'voice_base_id': voice_spec.get('base_voice_id') or voice_spec.get('base_id', ''),
        'voice_base_name': voice_spec.get('base_voice_name') or voice_spec.get('base_name', ''),
        'triggered_count': len(issues),
        'hard_count': int(gate_res.get('hard_count') or 0),
        'review_required_count': int(gate_res.get('review_required_count') or 0),
        'warning_count': int(gate_res.get('warning_count') or 0),
        'issues': issues,
        'false_positive_gaps': fp_gaps,
    }


def _distill_heuristic_techniques(
    excerpt_text: str,
    *,
    genre_ids: list[str],
    scene_slot: str,
    metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministic 0-Token writing-technique distillation from a benchmark excerpt (plot-free)."""
    gmap = type_map()
    primary_gid = genre_ids[0] if genre_ids else 'GENRE_XIANXIA'
    primary_name = gmap.get(primary_gid, {}).get('name', primary_gid)
    slot_name = SCENE_SLOT_LABELS.get(scene_slot, scene_slot)
    dims = list(metrics.get('detected_dimensions') or ('diction_cadence',))
    dialogue_ratio = float(metrics.get('dialogue_ratio') or 0.0)
    avg_sent = float(metrics.get('avg_sentence_cjk') or 24.0)
    inner_hits = int(metrics.get('inner_cue_hits') or 0)
    spatial_hits = int(metrics.get('spatial_cue_hits') or 0)
    trans_hits = int(metrics.get('transition_cue_hits') or 0)
    payoff_hits = int(metrics.get('payoff_cue_hits') or 0)

    dim_recipes: dict[str, tuple[str, str, str, list[str]]] = {
        'verbal_duel': (
            f'{primary_name}·对白潜台词交锋法',
            f'对白占比 {int(dialogue_ratio * 100)}%，靠问答错位与条件交换推高冲突',
            f'在「{slot_name}」中保持高密度对白交锋：角色不顺着对方问题老实作答，而是用具体利害、时间死限或反问夺回主动权，每两轮对白穿插一次极短神态/停顿反打。',
            ['draft_chapter', 'review_and_update'],
        ),
        'inner_monologue_shift': (
            f'{primary_name}·表里反差与心理急转法',
            f'检出 {inner_hits} 处内心算账/情绪转折锚点，外松内紧',
            f'面对「{slot_name}」压力时，先给一句克制的外在回应，再切入 1–2 句贴合角色利益盘算的短促内心判断，最后用细小动作泄出态度转变，严禁直接堆砌抽象情绪标签。',
            ['story_cards', 'draft_chapter'],
        ),
        'spatial_camera': (
            f'{primary_name}·空间物件定锚与微动作呼应法',
            f'检出 {spatial_hits} 处空间站位/道具镜头锚点，画面感强',
            f'开场前两句先交代站位、出入口或一件可交互随身物件，交锋升级时让人物手部动作/视线与该物件互动，关键破防瞬间借物件异响或停顿外化情绪冲击。',
            ['chapter_card', 'draft_chapter'],
        ),
        'transition_craft': (
            f'{primary_name}·感官锚点无缝转场法',
            f'检出 {trans_hits} 处时间/空间切镜衔接，推进丝滑',
            '切场时不写机械报时或总结过场，直接用时间气候变化、推门动作或上一段遗留的未解悬念/物件作为新场景第一句锚点，迅速把读者拉进下一拍冲突。',
            ['chapter_card', 'draft_chapter'],
        ),
        'payoff_chain': (
            f'{primary_name}·压迫蓄势→亮牌失态→实利落袋闭环',
            f'检出 {payoff_hits} 处反杀/失态/筹码兑现节点，爽点闭环完整',
            '反杀或翻盘不能停在嘴炮占优：先铺足对方依仗与轻视，再抛出前文埋下的实证/实力底牌，紧跟对手具体失态反应，并当场兑现实际筹码或局势改写。',
            ['chapter_card', 'draft_chapter'],
        ),
        'opening_hook': (
            f'{primary_name}·三句入戏强钩开篇法',
            '开篇直抛具体压力/异常局面，无冗余背景铺垫',
            '前 150 字内直接落稳主角当下处境、眼前障碍与紧迫利害，把世界观与前史拆碎藏进动作和对话里，严禁开篇大段说明书式设定灌水。',
            ['chapter_card', 'draft_chapter'],
        ),
        'plot_turn_design': (
            f'{primary_name}·信息差错位反转法',
            '靠双方认知不对称制造意外转折，逻辑自洽不降智',
            '反转前必须在 POV 视野内埋下可回溯的微小伏笔，翻盘时只揭示信息差而非临时改规则或让反派降智自爆，结尾留出牵引下章的新异常线索。',
            ['volume_outline', 'chapter_card'],
        ),
        'diction_cadence': (
            f'{primary_name}·长短句呼吸与手机端节奏控制',
            f'平均句长 {avg_sent:.1f} 字，叙述与短句停顿形成明显节奏差',
            f'在「{slot_name}」中按手机阅读节奏交替使用 18–26 字推进句与 6–12 字关键短句定格，高潮瞬间切短句并独立分段，杜绝连续长难说明句与空泛四字套词堆砌。',
            ['draft_chapter', 'review_and_update'],
        ),
    }

    # Always include at least 2 concrete craft dimensions (detected + cadence/slot fallback)
    chosen_dims: list[str] = []
    for d in dims:
        if d in dim_recipes and d not in chosen_dims:
            chosen_dims.append(d)
    slot_dim = infer_craft_dimension('', scene_function=scene_slot)
    if slot_dim in dim_recipes and slot_dim not in chosen_dims:
        chosen_dims.append(slot_dim)
    if 'diction_cadence' not in chosen_dims:
        chosen_dims.append('diction_cadence')

    breakdown: list[dict[str, Any]] = []
    techniques: list[dict[str, Any]] = []
    for dim in chosen_dims[:4]:
        title, signal, pattern, steps = dim_recipes[dim]
        dim_name = MICRO_CRAFT_MAP.get(dim, {}).get('name', dim)
        breakdown.append({
            'dimension': dim,
            'dimension_name': dim_name,
            'signal': signal,
            'why_it_works': pattern[:120],
        })
        techniques.append({
            'title': title,
            'craft_dimension': dim,
            'scene_slot': scene_slot,
            'target_steps': steps,
            'usage_mode': 'write_technique',
            'genre_tags': list(genre_ids),
            'pattern_text': pattern,
            'boundary_text': f'仅复用「{primary_name}」的脱敏结构与表达手法，严禁照搬原作人名、设定或原句。',
        })
    return breakdown, techniques


def _heuristic_blueprint_from_excerpt(
    excerpt_text: str,
    *,
    genre_ids: list[str],
    scene_slot: str,
    metrics: dict[str, Any],
) -> dict[str, Any]:
    """Build a plot-free synthetic upstream blueprint + deterministic writing-technique distillation."""
    slot_name = SCENE_SLOT_LABELS.get(scene_slot, scene_slot)
    craft_breakdown, distilled_techniques = _distill_heuristic_techniques(
        excerpt_text,
        genre_ids=genre_ids,
        scene_slot=scene_slot,
        metrics=metrics,
    )
    return {
        'source': 'heuristic_0token',
        'scene_slot': scene_slot,
        'pov': 'probe_pov',
        'character_cards': [
            {
                'id': 'probe_pov',
                'name': '甲主角',
                'role': '主角',
                'visibility': 'public',
                'want': f'在「{slot_name}」局面中掌握主动权并守住底线',
                'public_persona': '表面克制沉稳、暗自观察细节',
                'speech_and_habits': '说话直指利害、不接无意义客套，遇事先扫现场站位与筹码',
                'memory_anchor': '外冷内狠、看似退让实则留后手',
                'ooc_redline': '绝不轻信空口许诺，也不当众长篇说教',
                'current_mood': '戒备隐忍、伺机反制',
                'arc_milestones': [
                    {'stage': '被动承压→首次靠眼界与筹码反客为主', 'trigger': '对手当场施压试探', 'status': 'active'},
                ],
            },
            {
                'id': 'probe_rival',
                'name': '乙对手',
                'role': '关键对手',
                'visibility': 'public',
                'want': '维持自身既得利益与体面，压住主角试探',
                'public_persona': '笑容客气、话里带刺的掌局者',
                'speech_and_habits': '习惯打太极留余地，被戳到软肋才露锋芒',
                'memory_anchor': '越是心虚越端茶装镇定',
                'ooc_redline': '绝不降智自爆底牌',
                'current_mood': '表面从容、暗自戒备旧账外泄',
                'decision_and_bias': '轻视资历浅的对手',
            },
        ],
        'chapter_card': {
            'title': f'反推复刻测试·{slot_name}',
            'pov': 'probe_pov',
            'characters': ['probe_pov', 'probe_rival'],
            'goal': f'复刻标杆片段在「{slot_name}」中的核心张力、节奏与画面推进',
            'core_event': '主角在受压局面下凭观察与筹码当场反制对手试探',
            'key_choice_and_cost': '选择亮出部分底牌逼对手失态，代价是彻底暴露己方意图',
            'consequence': '主角拿回实质筹码，对手态度被迫改观并留下更大暗线',
            'chapter_payoff': '主角当场反将一军，实利落袋且对手失态收手',
            'chapter_hook': '对手仓皇退场时留下指向幕后更高势力的具体异常物证',
            'arc_beat': '从隐忍试探迈向主动设局拿捏对手软肋',
            'character_initial_moods': {
                'probe_pov': '连日受压后强压怒意、冷静蓄势',
                'probe_rival': '自恃占优、暗中防备被翻旧账',
            },
        },
        'scene_card': {
            'title': f'反推复刻测试·{slot_name}',
            'pov': 'probe_pov',
            'characters': ['probe_pov', 'probe_rival'],
            'location': '半封闭的对峙室内空间（门、桌案、光源与退路明确）',
            'time_and_span': '傍晚微雨，一炷香内的紧绷交锋',
            'entering_state': '承接前情压迫直接入戏，前两句先落稳空间站位与当下压力',
            'goal': f'完成「{slot_name}」高水准场内交锋与情绪起伏',
            'conflict': '对手借规则与体面施压，试图把主角挡在门外',
            'choice': '主角不按对方节奏辩解，改用实证与具体利害直接反问逼宫',
            'planned_result': '局势逆转、实利落袋并抛出新悬念',
            'chapter_payoff': '主角当场反将一军，实利落袋且对手失态收手',
            'chapter_hook': '对手仓皇退场时留下指向幕后更高势力的具体异常物证',
            'arc_beat': '从隐忍试探迈向主动设局拿捏对手软肋',
            'character_initial_moods': {
                'probe_pov': '连日受压后强压怒意、冷静蓄势',
                'probe_rival': '自恃占优、暗中防备被翻旧账',
            },
            'allowed_disclosure': '严守主角当下所见所知，不得提前剧透幕后黑手身份',
        },
        'pov_facts': [
            {'holder': 'probe_pov', 'entity_id': 'probe_rival', 'predicate': '掌握旧账关键签字', 'value': '确认属实', 'claim': 'fact'},
            {'holder': 'probe_pov', 'entity_id': 'probe_rival', 'predicate': '背后另有指使者', 'value': '尚未证实的怀疑', 'claim': 'suspicion'},
        ],
        'required_extra_fields': [],
        'craft_breakdown': craft_breakdown,
        'distilled_techniques': distilled_techniques,
    }


def audit_blueprint_against_client(
    blueprint: dict[str, Any],
    *,
    genre_ids: list[str],
    scene_slot: str,
    conn: sqlite3.Connection | None = None,
    workspace_root: Path | None = None,
    combo_id: str = '',
    combo_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a reverse-engineered blueprint through REAL client schema, POV filter, situation card & writer briefing."""
    gaps: list[dict[str, Any]] = []
    schema_gaps: list[dict[str, Any]] = []
    pov_drops: list[dict[str, Any]] = []
    briefing_drops: list[str] = []

    pov_id = str(blueprint.get('pov') or 'probe_pov').strip()
    raw_chars = [c for c in (blueprint.get('character_cards') or ()) if isinstance(c, dict)]
    chapter_card = dict(blueprint.get('chapter_card') or {})
    scene_card = dict(blueprint.get('scene_card') or {})
    pov_facts = [f for f in (blueprint.get('pov_facts') or ()) if isinstance(f, dict)]

    # 1. Schema support check against nw.cards
    char_allowed = _allowed_fields_for_kind('character') | {'id'}
    ch_allowed = _allowed_fields_for_kind('chapter')
    sc_allowed = _allowed_fields_for_kind('scene')

    for c in raw_chars:
        unsupported = sorted(k for k in c.keys() if k not in char_allowed)
        if unsupported:
            schema_gaps.append({'kind': 'character', 'card': c.get('name') or c.get('id'), 'unsupported_fields': unsupported})
    ch_unsupported = sorted(k for k in chapter_card.keys() if k not in ch_allowed)
    if ch_unsupported:
        schema_gaps.append({'kind': 'chapter', 'card': chapter_card.get('title', 'chapter'), 'unsupported_fields': ch_unsupported})
    sc_unsupported = sorted(k for k in scene_card.keys() if k not in sc_allowed)
    if sc_unsupported:
        schema_gaps.append({'kind': 'scene', 'card': scene_card.get('title', 'scene'), 'unsupported_fields': sc_unsupported})

    # Also capture any extra capabilities the LLM explicitly reported as missing from client cards,
    # filtering out false positives that are ALREADY covered by our real cards.py schema / state machine.
    covered_extra_fields: list[dict[str, str]] = []
    for extra in (blueprint.get('required_extra_fields') or ())[:6]:
        if isinstance(extra, dict) and extra.get('field_name'):
            ekind = str(extra.get('card_kind') or 'scene').strip().lower()
            ename = str(extra['field_name']).strip()
            ewhy = str(extra.get('why') or '').strip()
            covered_by = _covered_by_existing_schema(ekind, ename, ewhy)
            if covered_by:
                covered_extra_fields.append({
                    'kind': ekind,
                    'field_name': ename,
                    'covered_by': covered_by,
                })
                continue
            schema_gaps.append({
                'kind': ekind,
                'card': 'LLM反推需求',
                'unsupported_fields': [ename],
                'reason': ewhy,
            })

    for sg in schema_gaps:
        gaps.append({
            'bucket': 'schema_or_plumbing_gap',
            'bucket_label': GAP_BUCKET_LABELS['schema_or_plumbing_gap'],
            'severity': 'high',
            'dimension': infer_craft_dimension(f"{sg.get('unsupported_fields')} {sg.get('reason', '')}"),
            'title': f"{sg['kind']} 卡片缺少反推所需字段：{', '.join(sg['unsupported_fields'])}",
            'detail': str(sg.get('reason') or f"标杆片段需要 {sg['kind']} 卡片承载 {sg['unsupported_fields']}，但当前 cards.py 白名单不支持。"),
            'suggested_fix': f"评估是否在 cards.py 的 _OPTIONAL/{sg['kind']} 及对应简报编译器中增补该字段。",
        })

    # 2. Run REAL `_filter_settings_for_pov` on sanitized settings
    settings_cards: list[dict[str, Any]] = []
    for idx, c in enumerate(raw_chars, 1):
        cid = str(c.get('id') or f'char_{idx}')
        body = {k: v for k, v in c.items() if k != 'id' and k in char_allowed}
        body.setdefault('name', cid)
        body.setdefault('visibility', 'public')
        settings_cards.append({'card_id': cid, 'kind': 'character', 'body': body})
    filtered_settings = _filter_settings_for_pov(settings_cards, scene_card, pov_id)

    # Check if any observable non-POV fields (other than intentionally private want/fear/knowledge/text) were stripped
    intentional_private = {'want', 'need', 'wound', 'flaw', 'fear_and_bottom_line', 'boundaries', 'knowledge_scope',
                           'text', 'asymmetric_relations', 'arc_milestones', 'state_history', 'updated_at_chapter',
                           'visibility', 'story_function', 'character_tier', 'arc_type', 'arc_start', 'arc_direction',
                           'golden_finger', 'moral_stance', 'creation_reason'}
    filtered_by_id = {c['card_id']: c['body'] for c in filtered_settings}
    for orig in settings_cards:
        cid = orig['card_id']
        if cid == pov_id:
            continue
        fbody = filtered_by_id.get(cid, {})
        dropped = sorted(k for k in orig['body'] if k not in fbody and k not in intentional_private)
        if dropped:
            pov_drops.append({'card_id': cid, 'name': orig['body'].get('name', cid), 'dropped_fields': dropped})
            gaps.append({
                'bucket': 'schema_or_plumbing_gap',
                'bucket_label': GAP_BUCKET_LABELS['schema_or_plumbing_gap'],
                'severity': 'medium',
                'dimension': 'verbal_duel',
                'title': f"非 POV 配角「{orig['body'].get('name', cid)}」可观察字段被裁掉：{', '.join(dropped)}",
                'detail': f"nw/context/story.py 的 _filter_settings_for_pov 裁掉了非 POV 角色字段 {dropped}，导致写手看不到这些外在特征。",
                'suggested_fix': '核实这些字段是否属于公开可观察特征，若是则加入 story.py 非 POV 白名单。',
            })

    # 3. Compile REAL situation_card + REAL Step 5 writer briefing
    clean_scene = {k: v for k, v in scene_card.items() if k in sc_allowed}
    clean_scene.setdefault('title', '反推复刻场')
    clean_scene.setdefault('pov', pov_id)
    clean_scene.setdefault('goal', '推进核心冲突')
    sit_card = build_situation_card(clean_scene, pov_id, filtered_settings, pov_facts, has_design=True)

    norm_genres = canonical_types(list(genre_ids)) if genre_ids else ['GENRE_XIANXIA']
    strict_combo = str(combo_id or '').strip()
    combo_label = str((combo_profile or {}).get('label') or strict_combo)
    voice_spec = compile_book_voice_spec(norm_genres)

    kb_items: list[dict[str, Any]] = []
    if conn is not None:
        matched_cards = list_craft_technique_cards(
            conn,
            genre_ids=norm_genres,
            combo_id=strict_combo or None,
            step_id='draft_chapter',
            status='approved',
            limit=4,
        )
        for mc in matched_cards:
            kb_items.append({
                'key': f"拆解技法·{mc['title']}",
                'excerpt': f"[{mc['craft_dimension_name']}·{mc['scene_slot_name']}] {mc['pattern_text']}",
            })

    pkg_items: list[dict[str, Any]] = [
        {'source': 'scene:probe_scene_1', 'text': canonical(clean_scene)},
        {'source': f'pov:{pov_id}', 'text': canonical(pov_facts)},
        {'source': 'voice-spec', 'text': canonical(voice_spec)},
    ]
    from nw.studio.expression_craft import select_expression_craft_for_scene
    expr_cards = select_expression_craft_for_scene(
        conn,
        genre_ids=norm_genres,
        combo_id=strict_combo or None,
        scene_body=clean_scene,
        char_cards=filtered_settings,
        limit=3,
    )
    if expr_cards:
        pkg_items.append({'source': 'expression-craft', 'text': canonical(expr_cards)})
    from nw.studio.character_atlas import select_attitudes_for_scene
    att_cards = select_attitudes_for_scene(
        conn,
        genre_ids=norm_genres,
        combo_id=strict_combo or None,
        scene_body=clean_scene,
        char_cards=filtered_settings,
        limit_base=2,
        limit_shift=1,
    )
    if att_cards:
        pkg_items.append({'source': 'attitude-matrix', 'text': canonical(att_cards)})
    if sit_card:
        pkg_items.append({'source': 'situation:probe_scene_1', 'text': canonical(sit_card)})
    for fc in filtered_settings:
        pkg_items.append({'source': f"card:{fc['card_id']}", 'text': canonical(fc['body'])})
    if kb_items:
        pkg_items.append({'source': 'kb:craft_techniques', 'text': canonical(kb_items)})

    compiled_briefing = compile_writer_briefing({'items': pkg_items})

    # Verify key blueprint signals survived into compiled Step 5 briefing
    for check_key, label in (
        ('chapter_payoff', '本章爽点落点'),
        ('chapter_hook', '章尾钩子'),
        ('arc_beat', '主角成长弧光落点'),
        ('entering_state', '开场承接与转场锚点'),
        ('disclosure_order', '信息逐层释放与悬置顺序'),
        ('spatial_anchor', '空间站位与感知边界'),
    ):
        raw_v = str(clean_scene.get(check_key) or '').strip()
        if raw_v and raw_v[:14] not in compiled_briefing:
            briefing_drops.append(f'{label}({check_key})')
            gaps.append({
                'bucket': 'schema_or_plumbing_gap',
                'bucket_label': GAP_BUCKET_LABELS['schema_or_plumbing_gap'],
                'severity': 'high',
                'dimension': infer_craft_dimension(label),
                'title': f'第5步写前简报未透传 {label}（{check_key}）',
                'detail': f'场景卡中设置了 {check_key}，但 compile_writer_briefing 输出中未出现对应内容。',
                'suggested_fix': f'检查 briefing_compiler.py 对 {check_key} 的渲染逻辑。',
            })

    # 4. Strict Combo-Scoped (or Genre-Scoped fallback) 4-Pillar Replicability Audit ("能否写出同等水准")
    gmap = type_map()
    pillar_coverage: dict[str, dict[str, Any]] = {}
    extracted_techniques = [
        t for t in (blueprint.get('distilled_techniques') or ())
        if isinstance(t, dict) and str(t.get('pattern_text') or '').strip()
    ]
    if conn is not None:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        target_dim = infer_craft_dimension('', scene_function=scene_slot)
        matched_tech = next(
            (t for t in extracted_techniques if t.get('craft_dimension') == target_dim),
            extracted_techniques[0] if extracted_techniques else None,
        )
        if strict_combo:
            # STRICT EXACT-MATCH COMBO AUDIT (zero borrowing from parent genres or sibling combos!)
            c_techs = (
                [str(r[0] or '') for r in conn.execute(
                    "SELECT craft_dimension FROM craft_technique_cards WHERE status='approved' AND combo_id=? AND source_kind NOT IN ('builtin_genre_seed','verified_excerpt')",
                    (strict_combo,),
                ).fetchall()]
                if 'craft_technique_cards' in tables and 'combo_id' in {c[1] for c in conn.execute('PRAGMA table_info(craft_technique_cards)').fetchall()}
                else []
            )
            c_dims = sorted(set(d for d in c_techs if d))
            c_expr = (
                int(conn.execute("SELECT count(*) FROM expression_craft_cards WHERE status='approved' AND combo_id=?", (strict_combo,)).fetchone()[0])
                if 'expression_craft_cards' in tables and 'combo_id' in {c[1] for c in conn.execute('PRAGMA table_info(expression_craft_cards)').fetchall()}
                else 0
            )
            c_atlas = (
                int(conn.execute("SELECT count(*) FROM character_atlas_entries WHERE status='approved' AND combo_id=?", (strict_combo,)).fetchone()[0])
                if 'character_atlas_entries' in tables and 'combo_id' in {c[1] for c in conn.execute('PRAGMA table_info(character_atlas_entries)').fetchall()}
                else 0
            )
            c_atti = (
                int(conn.execute("SELECT count(*) FROM attitude_expression_cards WHERE status='approved' AND combo_id=?", (strict_combo,)).fetchone()[0])
                if 'attitude_expression_cards' in tables and 'combo_id' in {c[1] for c in conn.execute('PRAGMA table_info(attitude_expression_cards)').fetchall()}
                else 0
            )
            ckb_ok = (
                conn.execute('SELECT 1 FROM type_concept_knowledge WHERE type_id=?', (strict_combo,)).fetchone() is not None
                if 'type_concept_knowledge' in tables else False
            )
            pillar_coverage[strict_combo] = {
                'combo_id': strict_combo,
                'genre_id': strict_combo,
                'genre_name': combo_label,
                'craft_4d_count': len(c_techs),
                'craft_4d_dims': c_dims,
                'expression_count': c_expr,
                'atlas_count': c_atlas,
                'attitude_count': c_atti,
                'type_kb_ok': True,
                'concept_kb_ok': ckb_ok,
                'pillars_ready': sum(1 for ok in (len(c_techs) > 0, c_expr > 0, c_atlas > 0, c_atti > 0) if ok),
            }
            if len(c_techs) == 0:
                pt = dict(matched_tech) if matched_tech else {
                    'title': f'{combo_label[:24]}·{MICRO_CRAFT_MAP[target_dim]["name"]}反推技法',
                    'genre_tags': norm_genres,
                    'combo_id': strict_combo,
                    'target_steps': MICRO_CRAFT_MAP[target_dim]['default_steps'],
                    'craft_dimension': target_dim,
                    'scene_slot': scene_slot,
                    'usage_mode': 'write_technique',
                    'pattern_text': f'面向「{combo_label}·{SCENE_SLOT_LABELS.get(scene_slot, scene_slot)}」场景，落实空间定锚、即时情绪反应与实利兑现闭环。',
                    'boundary_text': '仅提炼抽象结构与节奏做法，严禁照搬原作人名、设定或原句。',
                }
                pt['genre_tags'] = norm_genres
                pt['combo_id'] = strict_combo
                gaps.append({
                    'bucket': 'kb_or_craft_missing',
                    'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                    'severity': 'high',
                    'dimension': str(pt.get('craft_dimension') or target_dim),
                    'title': f'「{combo_label}」缺少专属四维写作技法卡（当前 0 张）',
                    'detail': f'严格隔离模式下，精准流派组合「{combo_label}」尚无专属 4D 写作手法卡片（绝不跨组合借用）。',
                    'suggested_fix': '可直接将本次反推提炼出的脱敏写法一键入库至本精准流派组合 4D 技法库。',
                    'promotable_technique': pt,
                })
            if c_expr == 0:
                gaps.append({
                    'bucket': 'kb_or_craft_missing',
                    'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                    'severity': 'medium',
                    'dimension': 'diction_cadence',
                    'title': f'「{combo_label}」缺少专属灵动用词/句级表达对照卡',
                    'detail': f'精准流派组合「{combo_label}」在表达技巧库中尚无专属“平庸AI写法→灵动网文写法”对照卡。',
                    'suggested_fix': f'为「{combo_label}」补充贴合该频道与流派语域的句级灵动用词对照卡。',
                })
            if c_atlas == 0:
                gaps.append({
                    'bucket': 'kb_or_craft_missing',
                    'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                    'severity': 'medium',
                    'dimension': 'inner_monologue_shift',
                    'title': f'「{combo_label}」缺少专属人物图鉴生态位原型',
                    'detail': f'精准流派组合「{combo_label}」在第 2 步建卡阶段尚无专属人物图鉴参考。',
                    'suggested_fix': f'为「{combo_label}」补充核心主角/对手/盟友的脱敏人物图鉴原型。',
                })
            if c_atti == 0:
                gaps.append({
                    'bucket': 'kb_or_craft_missing',
                    'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                    'severity': 'medium',
                    'dimension': 'verbal_duel',
                    'title': f'「{combo_label}」缺少专属态度表达与反转动作卡',
                    'detail': f'精准流派组合「{combo_label}」在第 5 步正文阶段缺少专属态度压迫/拉扯/骤转动作卡。',
                    'suggested_fix': f'为「{combo_label}」补充贴合本频道与流派语境的态度表达卡。',
                })
        else:
            tech_rows = (
                [(json.loads(r[0] or '[]'), str(r[1] or '')) for r in conn.execute('SELECT genre_tags_json, craft_dimension FROM craft_technique_cards').fetchall()]
                if 'craft_technique_cards' in tables else []
            )
            expr_rows = (
                [json.loads(r[0] or '[]') for r in conn.execute('SELECT genre_tags_json FROM expression_craft_cards').fetchall()]
                if 'expression_craft_cards' in tables else []
            )
            atlas_rows = (
                [json.loads(r[0] or '[]') for r in conn.execute('SELECT genre_tags_json FROM character_atlas_entries').fetchall()]
                if 'character_atlas_entries' in tables else []
            )
            atti_rows = (
                [json.loads(r[0] or '[]') for r in conn.execute('SELECT genre_tags_json FROM attitude_expression_cards').fetchall()]
                if 'attitude_expression_cards' in tables else []
            )
            type_kb_ids = (
                {r[0] for r in conn.execute('SELECT type_id FROM type_kb').fetchall()}
                if 'type_kb' in tables else set()
            )
            concept_ids = (
                {r[0] for r in conn.execute('SELECT type_id FROM type_concept_knowledge').fetchall()}
                if 'type_concept_knowledge' in tables else set()
            )

            audited_gids: list[str] = []
            for g in norm_genres:
                if g.startswith('GENRE_') and g not in audited_gids:
                    audited_gids.append(g)
            if not audited_gids and norm_genres:
                audited_gids.append(norm_genres[0])

            for gid in audited_gids[:3]:
                gname = gmap.get(gid, {}).get('name', gid)
                g_techs = [dim for gtags, dim in tech_rows if gid in gtags]
                g_dims = sorted(set(d for d in g_techs if d))
                g_expr = sum(1 for gtags in expr_rows if gid in gtags)
                g_atlas = sum(1 for gtags in atlas_rows if gid in gtags)
                g_atti = sum(1 for gtags in atti_rows if gid in gtags)
                tkb_ok = gid in type_kb_ids
                ckb_ok = gid in concept_ids
                pillar_coverage[gid] = {
                    'genre_id': gid,
                    'genre_name': gname,
                    'craft_4d_count': len(g_techs),
                    'craft_4d_dims': g_dims,
                    'expression_count': g_expr,
                    'atlas_count': g_atlas,
                    'attitude_count': g_atti,
                    'type_kb_ok': tkb_ok,
                    'concept_kb_ok': ckb_ok,
                    'pillars_ready': sum(1 for ok in (len(g_techs) > 0, g_expr > 0, g_atlas > 0, g_atti > 0) if ok),
                }
                if len(g_techs) == 0:
                    pt = dict(matched_tech) if matched_tech else {
                        'title': f'{gname}·{MICRO_CRAFT_MAP[target_dim]["name"]}反推技法',
                        'genre_tags': [gid],
                        'target_steps': MICRO_CRAFT_MAP[target_dim]['default_steps'],
                        'craft_dimension': target_dim,
                        'scene_slot': scene_slot,
                        'usage_mode': 'write_technique',
                        'pattern_text': f'面向「{gname}·{SCENE_SLOT_LABELS.get(scene_slot, scene_slot)}」场景，落实空间定锚、即时情绪反应与实利兑现闭环。',
                        'boundary_text': '仅提炼抽象结构与节奏做法，严禁照搬原作人名、设定或原句。',
                    }
                    pt['genre_tags'] = [gid]
                    gaps.append({
                        'bucket': 'kb_or_craft_missing',
                        'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                        'severity': 'high',
                        'dimension': str(pt.get('craft_dimension') or target_dim),
                        'title': f'「{gname}」缺少专属四维写作技法卡（当前 0 张）',
                        'detail': f'当前 4D 技法库中，「{gname}」尚无专属写作手法卡片（仅靠通用兜底无法复刻该题材核心质感）。',
                        'suggested_fix': '可直接将本次反推提炼出的脱敏写法一键入库至该题材 4D 技法库。',
                        'promotable_technique': pt,
                    })
                if g_expr == 0:
                    gaps.append({
                        'bucket': 'kb_or_craft_missing',
                        'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                        'severity': 'medium',
                        'dimension': 'diction_cadence',
                        'title': f'「{gname}」缺少专属灵动用词/句级表达对照卡',
                        'detail': f'「{gname}」在表达技巧库中尚无专属“平庸AI写法→灵动网文写法”对照卡，易写出通用套话。',
                        'suggested_fix': f'为「{gname}」补充贴合该题材语域的句级灵动用词对照卡。',
                    })
                if g_atlas == 0:
                    gaps.append({
                        'bucket': 'kb_or_craft_missing',
                        'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                        'severity': 'medium',
                        'dimension': 'inner_monologue_shift',
                        'title': f'「{gname}」缺少专属人物图鉴生态位原型',
                        'detail': f'「{gname}」在第 2 步建卡阶段尚无专属人物图鉴参考，配角与对手易趋同脸谱化。',
                        'suggested_fix': f'为「{gname}」补充核心主角/对手/盟友的脱敏人物图鉴原型。',
                    })
                if g_atti == 0:
                    gaps.append({
                        'bucket': 'kb_or_craft_missing',
                        'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                        'severity': 'medium',
                        'dimension': 'verbal_duel',
                        'title': f'「{gname}」缺少专属态度表达与反转动作卡',
                        'detail': f'「{gname}」在第 5 步正文阶段缺少分题材态度压迫/拉扯/骤转动作卡，易退化为“冷笑/瞳孔地震”。',
                        'suggested_fix': f'为「{gname}」补充贴合世界观与人物阶层的态度表达卡。',
                    })

    all_pillars_ok = bool(pillar_coverage) and all(v['pillars_ready'] == 4 for v in pillar_coverage.values())
    hard_plumbing_ok = not schema_gaps and not briefing_drops and (sit_card is not None)
    if all_pillars_ok and hard_plumbing_ok:
        can_replicate = 'ready'
        verdict = (
            f'当前客户端具备写出同等水准的基础条件（四大手法支柱 4/4 齐全、透传无丢失，本次共反推出 {len(extracted_techniques)} 条可复用写作手法）。'
        )
    elif hard_plumbing_ok and pillar_coverage and any(v['pillars_ready'] >= 2 for v in pillar_coverage.values()):
        can_replicate = 'partial'
        verdict = (
            f'当前客户端仅具备部分复刻能力（管线透传正常，但目标题材在四大手法库仍有缺口，已反推出 {len(extracted_techniques)} 条写作手法待补齐入库）。'
        )
    else:
        can_replicate = 'not_ready'
        verdict = (
            f'当前客户端尚不足以稳定写出同等水准（目标题材专属手法资料严重不足或存在管线缺口，已反推出 {len(extracted_techniques)} 条基础写作手法供补库）。'
        )

    replicability_audit = {
        'can_replicate_level': can_replicate,
        'verdict': verdict,
        'pillar_coverage': pillar_coverage,
        'extracted_techniques_count': len(extracted_techniques),
        'extracted_techniques': extracted_techniques,
        'craft_breakdown': list(blueprint.get('craft_breakdown') or ()),
    }

    return {
        'schema_gaps': schema_gaps,
        'covered_extra_fields': covered_extra_fields,
        'pov_filter_drops': pov_drops,
        'briefing_drops': briefing_drops,
        'situation_card_ok': sit_card is not None,
        'briefing_chars': len(compiled_briefing),
        'compiled_writer_briefing': compiled_briefing,
        'voice_spec': voice_spec,
        'replicability_audit': replicability_audit,
        'gaps': gaps,
    }


def _llm_reverse_blueprint_messages(
    excerpt_text: str,
    genre_ids: list[str],
    scene_slot: str,
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    gmap = type_map()
    genre_names = [gmap.get(g, {}).get('name', g) for g in genre_ids] or ['通用网文']
    slot_name = SCENE_SLOT_LABELS.get(scene_slot, scene_slot)
    combo_hint = ''
    if isinstance(combo_profile, dict) and combo_profile.get('label'):
        combo_hint = (
            f"\n0. 【五层精准组合隔离】本书精准定位为「{combo_profile['label']}」"
            f"（频道：{combo_profile.get('channel_name', '')}；流派：{' / '.join(combo_profile.get('trope_names') or ())}）。"
            '男频与女频写法完全独立，反推蓝图、人物原型、态度动作与用词对照必须严格贴合此精准组合的频道语域与流派爽点，严禁跨频道串味！\n'
        )
    system = (
        '你是顶级网文总编兼写作系统架构师。只返回一个合法 JSON 对象，不要额外解释。\n'
        '任务：对输入的高质量标杆小说片段进行【逆向反推】——' + combo_hint + '\n'
        '1. 同题材严格脱敏：严禁照搬原作人名、地名、门派、书名或原句剧情！反推生成的上游测试蓝图必须换用全新原创人名与同构冲突，'
        '且【必须保持与 target_genres 一致的世界观时代与语域】（例如仙侠保持山村/宗门/坊市/腰牌/灵石语境，严禁把古风仙侠改写成现代公司或民国渡口码头！）。\n'
        '2. 深度拆解这段标杆文本为何好看（覆盖开场、语言交锋、情绪内心戏、空间镜头、转场、爽点兑现、剧情信息差、用词呼吸等实际体现的维度）。\n'
        '3. 反推上游卡片：本客户端当前【已完整支持】以下字段，请优先直接填入，切勿重复上报为缺失：\n'
        '   - character_cards：id, name, role, visibility(public|holders|author_only), identity_and_appearance, public_persona, appellations(不同圈子称呼与场合落差), want, fear_and_bottom_line, personality, emotional_traits, decision_and_bias, situation, knowledge_scope(知情边界与情报范围), ability_limits, speech_and_habits, memory_anchor, ooc_redline, current_state, current_mood, arc_milestones, asymmetric_relations([{target_id, target_name, perceived_tier, surface_attitude, true_attitude, trust, knows_about_target, shared_history(亲历/听闻实证往事)}])\n'
        '   - chapter_card：title, pov, characters, goal, inherits_from, time_and_span, location, spatial_anchor(空间站位与遮挡感知边界), core_event, key_choice_and_cost, consequence, chapter_payoff, reader_gains, chapter_hook, knowledge_boundary, disclosure_order(信息逐层释放与悬置顺序), emotional_arc, arc_beat, plot_beats, character_initial_moods\n'
        '   - scene_card：title, pov, characters, location, spatial_anchor, time_and_span, entering_state, goal, conflict, choice, planned_result, chapter_payoff, reader_gains, chapter_hook, emotional_arc, arc_beat, plot_beats, character_initial_moods, allowed_disclosure, disclosure_order\n'
        '   - 外加独立模块：pov_facts(fact|suspicion|belief 区分真相与误判)、promise 伏笔卡、fact_ledger 设定与道具台账。\n'
        '   【严格限制】只有在上述已有字段和模块均无法承载、且属于【跨题材跨书通用】的结构性缺口时，才允许写入 required_extra_fields；'
        '单场具体道具/单书桥段（如腰牌、供桌暗格、口粮账本等）严禁造字段；无真实缺口必须返回空数组 []。\n'
        '4. 提炼可跨书复用的技法/图鉴/态度/灵动用词卡时，【严禁在卡片正文或例句中出现本次测试蓝图里虚构的人名】（统一用“主角/执事/长辈/对手/来客/他/她”等泛称），并严格契合 target_genres 语域。\n'
        '返回 JSON 格式：\n'
        '{\n'
        '  "pov": "char_lead",\n'
        '  "character_cards": [{"id":"char_lead","name":"全新原创名","role":"主角","visibility":"public","appellations":"俗称/同门称呼与反应","want":"...","public_persona":"...","knowledge_scope":"...","speech_and_habits":"...","memory_anchor":"...","ooc_redline":"...","current_mood":"...","asymmetric_relations":[{"target_id":"char_other","target_name":"...","perceived_tier":"...","surface_attitude":"...","true_attitude":"...","trust":"...","knows_about_target":"...","shared_history":"..."}]}],\n'
        '  "chapter_card": {"title":"...","pov":"char_lead","characters":["char_lead","char_other"],"goal":"...","core_event":"...","key_choice_and_cost":"...","consequence":"...","chapter_payoff":"...","reader_gains":"...","chapter_hook":"...","arc_beat":"...","disclosure_order":"...","spatial_anchor":"...","character_initial_moods":{"char_lead":"..."}},\n'
        '  "scene_card": {"title":"...","pov":"char_lead","characters":["char_lead","char_other"],"location":"...","spatial_anchor":"...","time_and_span":"...","entering_state":"...","goal":"...","conflict":"...","choice":"...","planned_result":"...","chapter_payoff":"...","reader_gains":"...","chapter_hook":"...","arc_beat":"...","character_initial_moods":{"char_lead":"..."},"allowed_disclosure":"...","disclosure_order":"..."},\n'
        '  "pov_facts": [{"holder":"char_lead","entity_id":"char_other","predicate":"...","value":"...","claim":"fact | suspicion | belief"}],\n'
        '  "required_extra_fields": [],\n'
        '  "craft_breakdown": [{"dimension":"opening_hook|verbal_duel|inner_monologue_shift|spatial_camera|transition_craft|payoff_chain|plot_turn_design|diction_cadence","why_it_works":"标杆片段高明之处（<=120字）"}],\n'
        '  "distilled_techniques": [{"title":"技法名（<=30字，无任何具体人名）","craft_dimension":"8维之一","scene_slot":"场景槽位","target_steps":["draft_chapter"],"usage_mode":"write_technique|hard_guardrail|review_check","pattern_text":"可执行写法（<=180字，无具体人名）","boundary_text":"适用与禁用边界（<=100字）"}],\n'
        '  "atlas_archetypes": [{"role_function":"protagonist|low_tier_antagonist|core_antagonist|key_ally|power_broker|authority_figure","title":"脱敏生态位原型名","self_tier":"自身位阶","gender_profile":"性别/气质","vs_superior":"对上位表里态度","vs_peer":"对平级表里态度","vs_subordinate":"对下位表里态度","leverage_root":"态度依仗根源","shift_trigger_and_action":"态度反转动作","relation_chain_hint":"关系链参考"}],\n'
        '  "attitude_expressions": [{"lineage":"cold_pressure|probing_game|deference_pressure|affinity_tension|attitude_shift","name":"分题材态度写法名","trigger_cognition":"主观认知触发条件","perceived_tier_scope":"适用眼中位阶","keywords":["关键词1","关键词2"],"dialogue_channel":"语言写法（无具体人名）","action_channel":"细小动作与物件距离","behavior_channel":"行为写法","inner_channel":"真实内心与破绽"}],\n'
        '  "expression_contrasts": [{"category":"persona_register|scene_rendering|dialogue_craft|action_precision|twist_surprise|emotion_evocation|inner_vs_outer","title":"灵动用词手法名","persona_tags":["适用身份/性别"],"before_ai":"常见平庸AI写法（无具体人名）","after_craft":"脱敏灵动巧妙写法（禁抄原句、无蓝图人名、契合题材语域）","why_better":"为何更好"}]\n'
        '}'
    )
    user: dict[str, Any] = {
        'target_genres': genre_names,
        'scene_slot': slot_name,
        'benchmark_excerpt': excerpt_text[:4500],
    }
    if isinstance(combo_profile, dict) and combo_profile.get('label'):
        user['target_combo'] = {
            'id': combo_profile.get('id', ''),
            'label': combo_profile.get('label', ''),
            'channel': combo_profile.get('channel_name', combo_profile.get('channel', '')),
            'types': [combo_profile.get('main_type_name', ''), *(combo_profile.get('sub_type_names') or ())],
            'tropes': combo_profile.get('trope_names') or [],
        }
    return [{'role': 'system', 'content': system}, {'role': 'user', 'content': encode(user)}]


def _llm_judge_messages(
    benchmark_excerpt: str,
    replica_draft: str,
    genre_ids: list[str],
    scene_slot: str,
    plumbing_summary: dict[str, Any],
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    system = (
        '你是客观毒舌的网文终审主编兼客户端架构诊断官。只返回一个合法 JSON 对象。\n'
        '你将对比【标杆高质量原文（A）】与【当前客户端按脱敏同构蓝图真实试写的复刻稿（B）】。\n'
        '注意：A 与 B 人名和具体情节不同是正常的（已脱敏防抄袭），请只比较【写作功力、画面感、对白张力、内心戏、转场、爽点兑现、用词呼吸与人物立体度】。\n'
        '对每个差距，必须精准归因到 4 个修复桶之一（绝不泛泛而谈）：\n'
        '- schema_or_plumbing_gap：上游卡片/上下文没传够信息导致写不出来\n'
        '- gate_false_positive：规则过严束缚了表达\n'
        '- kb_or_craft_missing：缺该题材/该场景的具象技法或范例（附 promotable_technique 供一键入库）\n'
        '- prompt_guidance_gap：第5步写前指引确实缺少某种通用写法原则（仅提最小修改建议）\n'
        '返回 JSON：\n'
        '{\n'
        '  "overall_verdict": "一句话总结客户端当前能否复刻该水准以及最大差距（<=140字）",\n'
        '  "readiness_score": 0到100整数,\n'
        '  "dimension_scores": [\n'
        '    {"dimension":"opening_hook|verbal_duel|inner_monologue_shift|spatial_camera|transition_craft|payoff_chain|plot_turn_design|diction_cadence","benchmark_score":1到10,"replica_score":1到10,"gap_note":"具体差在哪里（<=100字）"}\n'
        '  ],\n'
        '  "gaps": [\n'
        '    {\n'
        '      "bucket": "schema_or_plumbing_gap | gate_false_positive | kb_or_craft_missing | prompt_guidance_gap",\n'
        '      "severity": "high | medium | low",\n'
        '      "dimension": "8维之一",\n'
        '      "title": "问题标题（<=40字）",\n'
        '      "detail": "具体对照差距与根因分析（<=160字）",\n'
        '      "suggested_fix": "精准可落地的改进方案（<=140字）",\n'
        '      "promotable_technique": {"title":"...","craft_dimension":"...","scene_slot":"...","target_steps":["draft_chapter"],"usage_mode":"write_technique","pattern_text":"...","boundary_text":"..."}\n'
        '    }\n'
        '  ],\n'
        '  "expression_contrasts": [\n'
        '    {\n'
        '      "category": "persona_register | scene_rendering | dialogue_craft | action_precision | twist_surprise | emotion_evocation | inner_vs_outer",\n'
        '      "title": "用词/表达手法标题（<=30字）",\n'
        '      "persona_tags": ["适用性别/年龄/身份地位，如女性角色/上位掌权者/底层市井/老成老江湖/通用"],\n'
        '      "before_ai": "客户端复刻稿中较平庸或直白的一句话（<=140字）",\n'
        '      "after_craft": "参照标杆手法脱敏重写后的灵动巧妙一句话（严禁照搬原作原句，<=180字）",\n'
        '      "why_better": "分析为何这样写更灵动、精准或贴合人物身份（<=120字）"\n'
        '    }\n'
        '  ],\n'
        '  "attitude_expressions": [\n'
        '    {\n'
        '      "lineage": "cold_pressure | probing_game | deference_pressure | affinity_tension | attitude_shift",\n'
        '      "name": "本题材精准态度或态度骤转动作写法名（<=30字）",\n'
        '      "trigger_cognition": "触发该态度的角色主观认知",\n'
        '      "perceived_tier_scope": "适用眼中位阶",\n'
        '      "keywords": ["触发关键词1", "触发关键词2"],\n'
        '      "dialogue_channel": "语言写法",\n'
        '      "action_channel": "细小动作与物件距离（如收剑/茶盏磕响/改座）",\n'
        '      "behavior_channel": "行为压迫或让步",\n'
        '      "inner_channel": "真实内心独白与破绽"\n'
        '    }\n'
        '  ]\n'
        '}'
    )
    user: dict[str, Any] = {
        'genre_ids': genre_ids,
        'scene_slot': scene_slot,
        'benchmark_excerpt_A': benchmark_excerpt[:3500],
        'client_replica_draft_B': replica_draft[:3500],
        'plumbing_checks': {
            'schema_gaps': plumbing_summary.get('schema_gaps', []),
            'pov_filter_drops': plumbing_summary.get('pov_filter_drops', []),
            'briefing_drops': plumbing_summary.get('briefing_drops', []),
        },
    }
    if isinstance(combo_profile, dict) and combo_profile.get('label'):
        user['target_combo'] = {
            'id': combo_profile.get('id', ''),
            'label': combo_profile.get('label', ''),
            'channel': combo_profile.get('channel_name', combo_profile.get('channel', '')),
            'tropes': combo_profile.get('trope_names') or [],
        }
    return [{'role': 'system', 'content': system}, {'role': 'user', 'content': encode(user)}]


def run_reverse_probe(
    conn: sqlite3.Connection,
    *,
    excerpt_text: str,
    genre_ids: list[str] | tuple[str, ...] = (),
    combo_id: str = '',
    combo_profile: dict[str, Any] | None = None,
    scene_slot: str = 'confrontation',
    excerpt_title: str = '',
    source_book_id: str = '',
    source_title: str = '',
    mode: str = 'fast',
    use_llm: bool = False,
    provider: Any = None,
    model: str = '',
    params: dict[str, Any] | None = None,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """Execute a full or fast reverse-engineering gap probe and persist the report to `library.db`."""
    from nw.studio.combo_taxonomy import detect_book_combo, ensure_combo_tables, get_combo_profile_detail

    ensure_combo_tables(conn)
    raw_text = str(excerpt_text or '').strip()
    if len(raw_text) < 40:
        raise ValueError('反推样本正文过短（至少需要 40 字以上完整片段）')

    strict_combo = str(combo_id or '').strip()
    eff_combo_profile = combo_profile if isinstance(combo_profile, dict) and combo_profile.get('id') else None
    if not strict_combo and source_book_id:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'staging_books' in tables:
            sb_cols = {c[1] for c in conn.execute('PRAGMA table_info(staging_books)').fetchall()}
            if 'combo_id' in sb_cols:
                sb = conn.execute('SELECT combo_id, combo_profile_json FROM staging_books WHERE id=?', (source_book_id,)).fetchone()
                if sb and sb['combo_id']:
                    strict_combo = str(sb['combo_id']).strip()
                    if not eff_combo_profile:
                        try:
                            eff_combo_profile = json.loads(sb['combo_profile_json'] or '{}')
                        except Exception:
                            eff_combo_profile = None
    if strict_combo and not eff_combo_profile:
        try:
            eff_combo_profile = get_combo_profile_detail(conn, strict_combo)
        except Exception:
            eff_combo_profile = None

    if not genre_ids and eff_combo_profile and eff_combo_profile.get('legacy_type_ids'):
        genre_ids = list(eff_combo_profile['legacy_type_ids'])
    norm_genres = canonical_types(list(genre_ids)) if genre_ids else ['GENRE_XIANXIA']
    slot = scene_slot if scene_slot in SCENE_SLOT_LABELS else infer_scene_slot(infer_craft_dimension(raw_text), raw_text)
    eff_mode = 'deep' if (mode == 'deep' and use_llm and provider is not None) else ('llm_fast' if (use_llm and provider is not None) else 'fast')

    metrics = analyze_excerpt_metrics(raw_text)
    gate_audit = probe_excerpt_against_gate(raw_text, norm_genres)

    # Step 1: Reverse blueprint (LLM or 0-Token heuristic)
    blueprint: dict[str, Any]
    if use_llm and provider is not None:
        bp_msgs = _llm_reverse_blueprint_messages(raw_text, norm_genres, slot, combo_profile=eff_combo_profile)
        blueprint = _call_json_llm(provider, model, params, bp_msgs, '反推上游蓝图')
        blueprint['source'] = 'llm_reverse'
    else:
        blueprint = _heuristic_blueprint_from_excerpt(raw_text, genre_ids=norm_genres, scene_slot=slot, metrics=metrics)

    # Step 2: Deterministic real client plumbing audit (Schema + POV filter + Situation card + Writer Briefing + KB coverage)
    plumbing = audit_blueprint_against_client(
        blueprint,
        genre_ids=norm_genres,
        scene_slot=slot,
        conn=conn,
        workspace_root=workspace_root,
        combo_id=strict_combo,
        combo_profile=eff_combo_profile,
    )

    all_gaps: list[dict[str, Any]] = []
    all_gaps.extend(gate_audit.get('false_positive_gaps') or ())
    all_gaps.extend(plumbing.get('gaps') or ())

    sandbox_names = _extract_sandbox_proper_names(blueprint)
    filtered_polluted_cards: list[dict[str, str]] = []

    def _is_polluted(kind: str, label: str, blob: str) -> bool:
        reason = _detect_reusable_card_pollution(blob, sandbox_names=sandbox_names, genre_ids=norm_genres)
        if reason:
            filtered_polluted_cards.append({'kind': kind, 'title': str(label or '')[:60], 'reason': reason})
            return True
        return False

    # Attach any LLM-distilled techniques from reverse blueprint as promotable KB cards.
    # (In heuristic_0token mode, distilled techniques are already exposed in `blueprint['distilled_techniques']`
    # and `plumbing_audit['replicability_audit']['extracted_techniques']`, and attached to missing-pillar gaps.)
    if blueprint.get('source') == 'llm_reverse':
        for tech in (blueprint.get('distilled_techniques') or ())[:4]:
            if not isinstance(tech, dict) or not str(tech.get('pattern_text') or '').strip():
                continue
            if _is_polluted('technique', str(tech.get('title') or ''), f"{tech.get('title', '')} {tech.get('pattern_text', '')}"):
                continue
            dim = str(tech.get('craft_dimension') or '')
            if dim not in MICRO_CRAFT_MAP:
                dim = infer_craft_dimension(f"{tech.get('title', '')} {tech.get('pattern_text', '')}")
            all_gaps.append({
                'bucket': 'kb_or_craft_missing',
                'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                'severity': 'medium',
                'dimension': dim,
                'title': f"反推提炼技法：{str(tech.get('title') or MICRO_CRAFT_MAP[dim]['name'])[:36]}",
                'detail': str(tech.get('pattern_text') or '')[:220],
                'suggested_fix': '可一键入库至对应题材与制作步骤，供后续写正文自动调用。',
                'promotable_technique': {
                    'title': str(tech.get('title') or f'{MICRO_CRAFT_MAP[dim]["name"]}技法')[:60],
                    'genre_tags': norm_genres,
                    'combo_id': strict_combo,
                    'target_steps': tech.get('target_steps') or MICRO_CRAFT_MAP[dim]['default_steps'],
                    'craft_dimension': dim,
                    'scene_slot': str(tech.get('scene_slot') or slot),
                    'usage_mode': str(tech.get('usage_mode') or 'write_technique'),
                    'pattern_text': str(tech.get('pattern_text') or '')[:500],
                    'boundary_text': str(tech.get('boundary_text') or '脱敏抽象技法，严禁照搬原作人名、设定或原句')[:240],
                },
            })

    # Attach blueprint-extracted Character Atlas prototypes, Attitude Expression cards, and Expression Contrasts!
    from nw.studio.character_atlas import ATTITUDE_LINEAGE_MAP, ROLE_FUNCTION_MAP
    from nw.studio.expression_craft import EXPRESSION_CATEGORY_MAP

    def _append_attitude_gaps(raw_list: Any) -> None:
        for att in (raw_list or ())[:4]:
            if not isinstance(att, dict) or not str(att.get('name') or '').strip():
                continue
            att_blob = ' '.join(
                str(att.get(k) or '')
                for k in ('name', 'trigger_cognition', 'dialogue_channel', 'action_channel', 'behavior_channel', 'inner_channel')
            )
            if _is_polluted('attitude', str(att.get('name') or ''), att_blob):
                continue
            lin = str(att.get('lineage') or 'probing_game')
            if lin not in ATTITUDE_LINEAGE_MAP:
                lin = 'probing_game'
            all_gaps.append({
                'bucket': 'kb_or_craft_missing',
                'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                'severity': 'medium',
                'dimension': 'verbal_duel' if lin != 'attitude_shift' else 'inner_monologue_shift',
                'title': f"分题材态度表达[{ATTITUDE_LINEAGE_MAP[lin]['name']}]：{str(att['name'])[:30]}",
                'detail': f"语言：{str(att.get('dialogue_channel') or '')[:80]}｜动作：{str(att.get('action_channel') or '')[:90]}",
                'suggested_fix': '可一键入库至分题材态度表达库，写正文时按角色主观认知位阶自动调用。',
                'promotable_attitude': {
                    **att,
                    'lineage': lin,
                    'genre_tags': norm_genres,
                    'combo_id': strict_combo,
                },
            })

    for ae in (blueprint.get('atlas_archetypes') or ())[:3]:
        if not isinstance(ae, dict) or not str(ae.get('title') or '').strip():
            continue
        ae_blob = ' '.join(
            str(ae.get(k) or '')
            for k in ('title', 'leverage_root', 'shift_trigger_and_action', 'vs_superior', 'vs_peer', 'vs_subordinate')
        )
        if _is_polluted('atlas', str(ae.get('title') or ''), ae_blob):
            continue
        rf = str(ae.get('role_function') or 'key_ally')
        if rf not in ROLE_FUNCTION_MAP:
            rf = 'key_ally'
        all_gaps.append({
            'bucket': 'kb_or_craft_missing',
            'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
            'severity': 'medium',
            'dimension': 'inner_monologue_shift',
            'title': f"反推人物图鉴[{ROLE_FUNCTION_MAP[rf]['name']}]：{str(ae['title'])[:30]}",
            'detail': f"依仗根源：{str(ae.get('leverage_root') or '')[:100]}；反转动作：{str(ae.get('shift_trigger_and_action') or '')[:100]}",
            'suggested_fix': '可一键入库至分题材人物图鉴，第2步建卡自动参考。',
            'promotable_atlas': {
                **ae,
                'role_function': rf,
                'genre_tags': norm_genres,
                'combo_id': strict_combo,
            },
        })
    _append_attitude_gaps(blueprint.get('attitude_expressions'))
    for ec in (blueprint.get('expression_contrasts') or ())[:4]:
        if not isinstance(ec, dict) or not ec.get('before_ai') or not ec.get('after_craft'):
            continue
        ec_blob = f"{ec.get('title', '')} {ec.get('before_ai', '')} {ec.get('after_craft', '')} {ec.get('why_better', '')}"
        if _is_polluted('expression', str(ec.get('title') or ''), ec_blob):
            continue
        cat = str(ec.get('category') or 'dialogue_craft')
        if cat not in EXPRESSION_CATEGORY_MAP:
            cat = 'dialogue_craft'
        cat_name = EXPRESSION_CATEGORY_MAP[cat]['name']
        all_gaps.append({
            'bucket': 'kb_or_craft_missing',
            'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
            'severity': 'medium',
            'dimension': 'diction_cadence',
            'title': f"反推灵动用词[{cat_name}]：{str(ec.get('title') or cat_name)[:30]}",
            'detail': f"❌ 原写法：{str(ec['before_ai'])[:100]} → ✅ 灵动写法：{str(ec['after_craft'])[:120]}",
            'suggested_fix': str(ec.get('why_better') or '一键入库至灵动用词技巧包。')[:200],
            'promotable_expression': {
                'category': cat,
                'title': str(ec.get('title') or f'{cat_name}反推对照')[:80],
                'persona_tags': ec.get('persona_tags') if isinstance(ec.get('persona_tags'), list) and ec['persona_tags'] else ['通用'],
                'genre_tags': norm_genres,
                'combo_id': strict_combo,
                'scene_slots': [slot],
                'before_ai': str(ec['before_ai'])[:340],
                'after_craft': str(ec['after_craft'])[:400],
                'why_better': str(ec.get('why_better') or '')[:260],
            },
        })

    # Step 3 & 4 (Deep Mode): Live Sandbox Replication using REAL Step 5 prompt + 8-Dimension Blind Judge!
    replication_draft = ''
    comparison: dict[str, Any] = {}
    if eff_mode == 'deep' and provider is not None:
        from nw.studio.craft_materials import writing_genre_guidance
        genre_prompt = writing_genre_guidance(norm_genres)
        sys_parts = [WRITE_PROMPT, PRE_WRITE_CRAFT_GUIDE]
        if genre_prompt:
            sys_parts.append(genre_prompt)
        rep_msgs = [
            {'role': 'system', 'content': '\n\n'.join(sys_parts)},
            {'role': 'user', 'content': plumbing['compiled_writer_briefing']},
        ]
        rep_params = dict(params or {})
        if model and 'model' not in rep_params and getattr(provider, 'name', '') != 'fake':
            rep_params['model'] = model
        rep_res = provider.generate(rep_msgs, **rep_params)
        replication_draft = str(getattr(rep_res, 'text', '') or '').strip()
        if not replication_draft:
            comparison = {
                'replication_error': f"沙盒复刻调用未返回有效正文（finish_reason={getattr(rep_res, 'finish_reason', 'unknown')}）",
            }

        if replication_draft:
            judge_msgs = _llm_judge_messages(raw_text, replication_draft, norm_genres, slot, plumbing, combo_profile=eff_combo_profile)
            judge_raw = _call_json_llm(provider, model, params, judge_msgs, '8维盲评对比与缺口归因')
            if isinstance(judge_raw, dict):
                comparison = judge_raw
                for g in (judge_raw.get('gaps') or ())[:8]:
                    if not isinstance(g, dict) or not g.get('title'):
                        continue
                    bkt = str(g.get('bucket') or 'prompt_guidance_gap')
                    if bkt not in GAP_BUCKET_LABELS:
                        bkt = 'prompt_guidance_gap'
                    dim = str(g.get('dimension') or '')
                    if dim not in MICRO_CRAFT_MAP:
                        dim = infer_craft_dimension(f"{g.get('title', '')} {g.get('detail', '')}")
                    item: dict[str, Any] = {
                        'bucket': bkt,
                        'bucket_label': GAP_BUCKET_LABELS[bkt],
                        'severity': str(g.get('severity') or 'medium'),
                        'dimension': dim,
                        'title': str(g.get('title') or '')[:80],
                        'detail': str(g.get('detail') or '')[:300],
                        'suggested_fix': str(g.get('suggested_fix') or '')[:240],
                    }
                    if isinstance(g.get('promotable_technique'), dict) and g['promotable_technique'].get('pattern_text'):
                        pt = dict(g['promotable_technique'])
                        pt.setdefault('genre_tags', norm_genres)
                        pt.setdefault('combo_id', strict_combo)
                        pt.setdefault('craft_dimension', dim)
                        pt.setdefault('scene_slot', slot)
                        item['promotable_technique'] = pt
                    all_gaps.append(item)
                # Also convert judge sentence-level expression contrasts into promotable expression pack cards!
                from nw.studio.expression_craft import EXPRESSION_CATEGORY_MAP
                for ec in (judge_raw.get('expression_contrasts') or ())[:5]:
                    if not isinstance(ec, dict) or not ec.get('before_ai') or not ec.get('after_craft'):
                        continue
                    ec_blob = f"{ec.get('title', '')} {ec.get('before_ai', '')} {ec.get('after_craft', '')} {ec.get('why_better', '')}"
                    if _is_polluted('judge_expression', str(ec.get('title') or ''), ec_blob):
                        continue
                    cat = str(ec.get('category') or 'dialogue_craft')
                    if cat not in EXPRESSION_CATEGORY_MAP:
                        cat = 'dialogue_craft'
                    cat_name = EXPRESSION_CATEGORY_MAP[cat]['name']
                    all_gaps.append({
                        'bucket': 'kb_or_craft_missing',
                        'bucket_label': GAP_BUCKET_LABELS['kb_or_craft_missing'],
                        'severity': 'medium',
                        'dimension': 'diction_cadence',
                        'title': f"句级灵动用词对照[{cat_name}]：{str(ec.get('title') or cat_name)[:32]}",
                        'detail': f"❌ 原写法：{str(ec['before_ai'])[:110]} → ✅ 灵动写法：{str(ec['after_craft'])[:130]}",
                        'suggested_fix': str(ec.get('why_better') or '一键入库至灵动用词技巧包，写正文时按身份与场景自动参考。')[:200],
                        'promotable_expression': {
                            'category': cat,
                            'title': str(ec.get('title') or f'{cat_name}对照技巧')[:80],
                            'persona_tags': ec.get('persona_tags') if isinstance(ec.get('persona_tags'), list) and ec['persona_tags'] else ['通用'],
                            'genre_tags': norm_genres,
                            'combo_id': strict_combo,
                            'scene_slots': [slot],
                            'before_ai': str(ec['before_ai'])[:340],
                            'after_craft': str(ec['after_craft'])[:400],
                            'why_better': str(ec.get('why_better') or '')[:260],
                        },
                    })
                _append_attitude_gaps(judge_raw.get('attitude_expressions'))

    plumbing['filtered_polluted_cards'] = filtered_polluted_cards

    # Deduplicate gaps by (bucket, title)
    dedup_gaps: list[dict[str, Any]] = []
    seen_gt: set[tuple[str, str]] = set()
    for idx, g in enumerate(all_gaps):
        key = (str(g.get('bucket') or ''), str(g.get('title') or ''))
        if key in seen_gt:
            continue
        seen_gt.add(key)
        dedup_gaps.append({'index': len(dedup_gaps), **g})

    # Compute readiness score (0-100)
    if isinstance(comparison.get('readiness_score'), int):
        readiness = max(0, min(100, int(comparison['readiness_score'])))
    else:
        penalty = 0
        for g in dedup_gaps:
            if g['bucket'] == 'gate_false_positive':
                penalty += 14 if g.get('severity') == 'high' else 7
            elif g['bucket'] == 'schema_or_plumbing_gap':
                penalty += 16 if g.get('severity') == 'high' else 8
            elif g['bucket'] == 'kb_or_craft_missing':
                penalty += 5
        readiness = max(15, 100 - penalty)

    bucket_counts = {b: sum(1 for g in dedup_gaps if g['bucket'] == b) for b in GAP_BUCKET_LABELS}
    rep_audit = plumbing.get('replicability_audit') or {}
    rep_verdict = str(rep_audit.get('verdict') or '').strip()
    summary = str(comparison.get('overall_verdict') or '').strip() or (
        f"模式[{eff_mode}]完成反推压测（就绪度 {readiness}/100）："
        f"架构/透传缺口 {bucket_counts['schema_or_plumbing_gap']} 项、"
        f"机检误伤 {bucket_counts['gate_false_positive']} 项、"
        f"技法库可补充 {bucket_counts['kb_or_craft_missing']} 项、"
        f"指引盲区 {bucket_counts['prompt_guidance_gap']} 项。"
        + (f" {rep_verdict}" if rep_verdict else '')
    )

    rep_id = f'rvp-{uuid4().hex[:12]}'
    now = timestamp()
    sha = hashlib.sha256(raw_text.encode('utf-8')).hexdigest()
    title_clean = str(excerpt_title or '').strip() or f"{source_title or '标杆片段'}·{SCENE_SLOT_LABELS.get(slot, slot)}"

    # Strip large compiled briefing from stored JSON while keeping preview
    stored_plumbing = {
        k: v for k, v in plumbing.items() if k not in ('compiled_writer_briefing', 'voice_spec', 'gaps')
    }
    stored_plumbing['compiled_briefing_preview'] = plumbing['compiled_writer_briefing'][:1200]
    stored_gate = {k: v for k, v in gate_audit.items() if k != 'false_positive_gaps'}

    rg_cols = {c[1] for c in conn.execute('PRAGMA table_info(reverse_gap_reports)').fetchall()}
    if 'combo_id' in rg_cols:
        conn.execute(
            '''INSERT INTO reverse_gap_reports
               (id, source_book_id, source_title, excerpt_title, excerpt_sha256, excerpt_text,
                genre_ids_json, scene_slot, mode, metrics_json, blueprint_json,
                plumbing_audit_json, gate_audit_json, replication_draft, comparison_json,
                gaps_json, promoted_ids_json, summary, readiness_score, created_at, updated_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                rep_id,
                str(source_book_id or ''),
                str(source_title or ''),
                title_clean[:120],
                sha,
                raw_text[:8000],
                encode(norm_genres),
                slot,
                eff_mode,
                encode(metrics),
                encode(blueprint),
                encode(stored_plumbing),
                encode(stored_gate),
                replication_draft[:8000],
                encode(comparison),
                encode(dedup_gaps),
                '[]',
                summary[:400],
                readiness,
                now,
                now,
                strict_combo,
            ),
        )
    else:
        conn.execute(
            '''INSERT INTO reverse_gap_reports
               (id, source_book_id, source_title, excerpt_title, excerpt_sha256, excerpt_text,
                genre_ids_json, scene_slot, mode, metrics_json, blueprint_json,
                plumbing_audit_json, gate_audit_json, replication_draft, comparison_json,
                gaps_json, promoted_ids_json, summary, readiness_score, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                rep_id,
                str(source_book_id or ''),
                str(source_title or ''),
                title_clean[:120],
                sha,
                raw_text[:8000],
                encode(norm_genres),
                slot,
                eff_mode,
                encode(metrics),
                encode(blueprint),
                encode(stored_plumbing),
                encode(stored_gate),
                replication_draft[:8000],
                encode(comparison),
                encode(dedup_gaps),
                '[]',
                summary[:400],
                readiness,
                now,
                now,
            ),
        )
    return get_reverse_report(conn, rep_id)


def _format_report_row(row: sqlite3.Row, combo_labels: dict[str, str] | None = None) -> dict[str, Any]:
    rkeys = set(row.keys())
    cid = str(row['combo_id'] or '').strip() if 'combo_id' in rkeys else ''
    return {
        'id': row['id'],
        'source_book_id': row['source_book_id'],
        'source_title': row['source_title'],
        'excerpt_title': row['excerpt_title'],
        'excerpt_sha256': row['excerpt_sha256'],
        'excerpt_text': row['excerpt_text'],
        'genre_ids': json.loads(row['genre_ids_json'] or '[]'),
        'combo_id': cid,
        'combo_label': (combo_labels or {}).get(cid, ''),
        'scene_slot': row['scene_slot'],
        'scene_slot_name': SCENE_SLOT_LABELS.get(row['scene_slot'], row['scene_slot']),
        'mode': row['mode'],
        'metrics': json.loads(row['metrics_json'] or '{}'),
        'blueprint': json.loads(row['blueprint_json'] or '{}'),
        'plumbing_audit': json.loads(row['plumbing_audit_json'] or '{}'),
        'gate_audit': json.loads(row['gate_audit_json'] or '{}'),
        'replication_draft': row['replication_draft'],
        'comparison': json.loads(row['comparison_json'] or '{}'),
        'gaps': json.loads(row['gaps_json'] or '[]'),
        'promoted_ids': json.loads(row['promoted_ids_json'] or '[]'),
        'summary': row['summary'],
        'readiness_score': int(row['readiness_score'] or 0),
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def _combo_label_map(conn: sqlite3.Connection) -> dict[str, str]:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'combo_profiles' not in tables:
        return {}
    return {str(r['id']): str(r['label']) for r in conn.execute('SELECT id, label FROM combo_profiles').fetchall()}


def get_reverse_report(conn: sqlite3.Connection, report_id: str) -> dict[str, Any]:
    row = conn.execute('SELECT * FROM reverse_gap_reports WHERE id=?', (report_id,)).fetchone()
    if row is None:
        raise FileNotFoundError('反推诊断报告不存在')
    return _format_report_row(row, combo_labels=_combo_label_map(conn))


def list_reverse_reports(conn: sqlite3.Connection, *, limit: int = 30) -> list[dict[str, Any]]:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'reverse_gap_reports' not in tables:
        return []
    clabels = _combo_label_map(conn)
    rows = conn.execute(
        'SELECT * FROM reverse_gap_reports ORDER BY created_at DESC LIMIT ?',
        (max(1, min(100, int(limit))),),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        cid = str(r['combo_id'] or '').strip() if 'combo_id' in set(r.keys()) else ''
        out.append({
            'id': r['id'],
            'source_book_id': r['source_book_id'],
            'source_title': r['source_title'],
            'excerpt_title': r['excerpt_title'],
            'genre_ids': json.loads(r['genre_ids_json'] or '[]'),
            'combo_id': cid,
            'combo_label': clabels.get(cid, ''),
            'scene_slot': r['scene_slot'],
            'scene_slot_name': SCENE_SLOT_LABELS.get(r['scene_slot'], r['scene_slot']),
            'mode': r['mode'],
            'summary': r['summary'],
            'readiness_score': int(r['readiness_score'] or 0),
            'gaps_count': len(json.loads(r['gaps_json'] or '[]')),
            'promoted_count': len(json.loads(r['promoted_ids_json'] or '[]')),
            'created_at': r['created_at'],
        })
    return out


def promote_reverse_gap_to_technique(
    conn: sqlite3.Connection,
    report_id: str,
    *,
    gap_index: int = 0,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Promote a reverse-engineered gap/technique from a report into its strictly combo-scoped asset table."""
    rep = get_reverse_report(conn, report_id)
    gaps = rep.get('gaps') or []
    if gap_index < 0 or gap_index >= len(gaps):
        raise ValueError('指定的缺口条目序号无效')
    gap = gaps[gap_index]
    ov = overrides if isinstance(overrides, dict) else {}
    rep_combo_id = str(rep.get('combo_id') or '').strip()
    # 1. Promote Character Atlas prototype into `character_atlas_entries`
    if isinstance(gap.get('promotable_atlas'), dict) and gap['promotable_atlas'].get('title'):
        from nw.studio.character_atlas import upsert_atlas_entry
        pa = {**gap['promotable_atlas'], **ov, 'source_kind': 'reverse_probe'}
        pa.setdefault('genre_tags', rep.get('genre_ids') or [])
        pa['combo_id'] = str(ov.get('combo_id') or pa.get('combo_id') or rep_combo_id).strip()
        saved_atlas = upsert_atlas_entry(conn, pa)
        promoted = list(rep.get('promoted_ids') or [])
        if saved_atlas['id'] not in promoted:
            promoted.append(saved_atlas['id'])
            conn.execute('UPDATE reverse_gap_reports SET promoted_ids_json=?, updated_at=? WHERE id=?', (encode(promoted), timestamp(), report_id))
        return {'atlas_entry': saved_atlas, 'technique': saved_atlas, 'promoted_kind': 'atlas', 'report_id': report_id, 'promoted_ids': promoted}

    # 2. Promote genre/combo-specific Attitude Expression card into `attitude_expression_cards`
    if isinstance(gap.get('promotable_attitude'), dict) and gap['promotable_attitude'].get('name'):
        from nw.studio.character_atlas import upsert_attitude_card
        patt = {**gap['promotable_attitude'], **ov, 'source_kind': 'reverse_probe'}
        patt.setdefault('genre_tags', rep.get('genre_ids') or [])
        patt['combo_id'] = str(ov.get('combo_id') or patt.get('combo_id') or rep_combo_id).strip()
        saved_att = upsert_attitude_card(conn, patt)
        promoted = list(rep.get('promoted_ids') or [])
        if saved_att['id'] not in promoted:
            promoted.append(saved_att['id'])
            conn.execute('UPDATE reverse_gap_reports SET promoted_ids_json=?, updated_at=? WHERE id=?', (encode(promoted), timestamp(), report_id))
        return {'attitude_card': saved_att, 'technique': saved_att, 'promoted_kind': 'attitude', 'report_id': report_id, 'promoted_ids': promoted}

    # 3. If this gap carries a sentence-level contrastive expression card, promote into `expression_craft_cards`!
    if isinstance(gap.get('promotable_expression'), dict) and gap['promotable_expression'].get('after_craft'):
        from nw.studio.expression_craft import upsert_expression_craft_card
        pe = dict(gap['promotable_expression'])
        expr_combo_id = str(ov.get('combo_id') or pe.get('combo_id') or rep_combo_id).strip()
        saved_expr = upsert_expression_craft_card(
            conn,
            category=str(ov.get('category') or pe.get('category') or 'dialogue_craft'),
            title=str(ov.get('title') or pe.get('title') or gap.get('title') or '反推灵动用词卡'),
            before_ai=str(ov.get('before_ai') or pe.get('before_ai') or ''),
            after_craft=str(ov.get('after_craft') or pe.get('after_craft') or ''),
            why_better=str(ov.get('why_better') or pe.get('why_better') or gap.get('suggested_fix') or ''),
            persona_tags=ov.get('persona_tags') or pe.get('persona_tags') or ['通用'],
            genre_tags=ov.get('genre_tags') if ov.get('genre_tags') is not None else (pe.get('genre_tags') or rep.get('genre_ids') or []),
            scene_slots=ov.get('scene_slots') or pe.get('scene_slots') or [rep.get('scene_slot') or 'confrontation'],
            source_kind='reverse_probe',
            source_id=f'{report_id}:g{gap_index}',
            combo_id=expr_combo_id,
            priority=85,
        )
        promoted = list(rep.get('promoted_ids') or [])
        if saved_expr['id'] not in promoted:
            promoted.append(saved_expr['id'])
            conn.execute(
                'UPDATE reverse_gap_reports SET promoted_ids_json=?, updated_at=? WHERE id=?',
                (encode(promoted), timestamp(), report_id),
            )
        return {'expression_card': saved_expr, 'technique': saved_expr, 'promoted_kind': 'expression', 'report_id': report_id, 'promoted_ids': promoted}

    pt = dict(gap.get('promotable_technique') or {})
    title = str(ov.get('title') or pt.get('title') or gap.get('title') or '反推技法').strip()
    pattern = str(ov.get('pattern_text') or pt.get('pattern_text') or gap.get('detail') or '').strip()
    boundary = str(ov.get('boundary_text') or pt.get('boundary_text') or gap.get('suggested_fix') or '').strip()
    gtags = ov.get('genre_tags') if ov.get('genre_tags') is not None else (pt.get('genre_tags') or rep.get('genre_ids') or [])
    tech_combo_id = str(ov.get('combo_id') or pt.get('combo_id') or rep_combo_id).strip()
    dim = str(ov.get('craft_dimension') or pt.get('craft_dimension') or gap.get('dimension') or '')
    slot = str(ov.get('scene_slot') or pt.get('scene_slot') or rep.get('scene_slot') or '')
    steps = ov.get('target_steps') or pt.get('target_steps') or []
    usage = str(ov.get('usage_mode') or pt.get('usage_mode') or 'write_technique')

    saved = upsert_craft_technique_card(
        conn,
        title=title,
        pattern_text=pattern,
        genre_tags=gtags,
        target_steps=steps,
        craft_dimension=dim,
        scene_slot=slot,
        usage_mode=usage,
        boundary_text=boundary,
        source_kind='reverse_probe',
        source_id=f'{report_id}:g{gap_index}',
        combo_id=tech_combo_id,
    )
    promoted = list(rep.get('promoted_ids') or [])
    if saved['id'] not in promoted:
        promoted.append(saved['id'])
        conn.execute(
            'UPDATE reverse_gap_reports SET promoted_ids_json=?, updated_at=? WHERE id=?',
            (encode(promoted), timestamp(), report_id),
        )
    return {'technique': saved, 'report_id': report_id, 'promoted_ids': promoted}
