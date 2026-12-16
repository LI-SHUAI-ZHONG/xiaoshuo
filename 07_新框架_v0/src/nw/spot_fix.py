"""Host-Bounded Spot-Fix Local Revision & Episode-Baseline Diff-Aware Review.

Solves full-scene rewrite churn during Step 16 revision:
  1. Routes findings into `local` (range-bounded spot-fix) vs `structural` (full scene revise).
  2. Slices prose into exact paragraph ranges preserving original separators byte-for-byte.
  3. Sends ONLY selected edit ranges + +-2 anchor paragraphs + remaining character budget to model.
  4. Splices model replacements back in host memory, cryptographically guaranteeing 100% intact
     preservation of all prose outside the authorized edit ranges.
  5. Computes episode-start baseline vs current version diffs so re-review verifies both fix
     effectiveness AND zero unauthorized scope drift across retry rounds.
"""
from __future__ import annotations

from hashlib import sha256
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from typing import Any

from nw.story_delta import _PARAGRAPH_BREAK

DEFAULT_MAX_RANGES = 3
DEFAULT_MAX_AFFECTED_RATIO = 0.45

_STRUCTURAL_REVIEW_MARKERS = (
    '时间线', '因果', 'POV', '视角泄密', '整场', '结构性', '重构', '核心冲突',
    '人物动机崩', '主线目标', '重写全', '铺垫缺失', '情绪弧线',
)

_JSON_FENCE_RE = re.compile(r'```(?:json)?\s*(\{.*?\})\s*```', re.DOTALL | re.IGNORECASE)


def split_paragraphs(text: str) -> list[dict[str, Any]]:
    """Split prose using the exact paragraph boundary convention of `nw.story_delta`."""
    if not text:
        return []
    breaks = list(_PARAGRAPH_BREAK.finditer(text))
    starts = [0, *(m.end() for m in breaks)]
    ends = [*(m.start() for m in breaks), len(text)]
    seps = [*(m.group(0) for m in breaks), '']
    out: list[dict[str, Any]] = []
    for idx, (s, e, sep) in enumerate(zip(starts, ends, seps)):
        out.append({
            'index': idx,
            'start': s,
            'end': e,
            'text': text[s:e],
            'sep_after': sep,
            'sha256': sha256(text[s:e].encode('utf-8')).hexdigest(),
        })
    return out


def _single_newline_paragraphs(text: str) -> list[dict[str, Any]]:
    """Fallback splitter when prose uses single-newline paragraphs without blank lines."""
    if not text:
        return []
    matches = list(re.finditer(r'\r?\n', text))
    starts = [0, *(m.end() for m in matches)]
    ends = [*(m.start() for m in matches), len(text)]
    seps = [*(m.group(0) for m in matches), '']
    return [
        {
            'index': idx,
            'start': s,
            'end': e,
            'text': text[s:e],
            'sep_after': sep,
            'sha256': sha256(text[s:e].encode('utf-8')).hexdigest(),
        }
        for idx, (s, e, sep) in enumerate(zip(starts, ends, seps))
    ]


def segment_prose(text: str) -> list[dict[str, Any]]:
    """Prefer blank-line paragraphs; fall back to single-newline lines when prose has 1 big block."""
    paras = split_paragraphs(text)
    if len(paras) <= 1 and '\n' in (text or ''):
        return _single_newline_paragraphs(text)
    return paras


def extract_paragraph_indices_from_pre_report(pre_report: dict[str, Any] | None, text: str) -> list[int]:
    """Map `pre_review_gate` issue locations/quotes onto 0-based paragraph indices."""
    if not isinstance(pre_report, dict):
        return []
    paras = segment_prose(text)
    if not paras:
        return []
    indices: set[int] = set()
    issues = [*(pre_report.get('hard_issues') or ()), *(pre_report.get('warnings') or ())]
    for issue in issues:
        loc = str(issue.get('location') or '')
        quote = str(issue.get('quote') or '').strip()
        matched = False
        if quote:
            needle = quote[:24]
            for p in paras:
                if needle and needle in p['text']:
                    indices.add(p['index'])
                    matched = True
                    break
        if not matched:
            m = re.search(r'第(\d+)段', loc)
            if m:
                idx = max(0, min(len(paras) - 1, int(m.group(1)) - 1))
                indices.add(idx)
    return sorted(indices)


def select_spot_fix_ranges(
    text: str,
    target_paragraphs: list[int] | tuple[int, ...],
    *,
    max_ranges: int = DEFAULT_MAX_RANGES,
    max_affected_ratio: float = DEFAULT_MAX_AFFECTED_RATIO,
) -> dict[str, Any]:
    """Validate and merge target paragraph indices into bounded non-overlapping edit ranges."""
    paras = segment_prose(text)
    total_chars = len(text or '')
    if not paras or total_chars == 0:
        return {
            'eligible': False,
            'fallback_reason': '正文为空，无法执行局部 Spot-Fix',
            'paragraphs': paras,
            'ranges': [],
            'affected_chars': 0,
            'protected_chars': 0,
            'affected_ratio': 1.0,
        }
    valid_idxs = sorted({int(i) for i in target_paragraphs if isinstance(i, int) and 0 <= i < len(paras)})
    if not valid_idxs:
        return {
            'eligible': False,
            'fallback_reason': '未提供有效的目标段落索引，升级为整场修订',
            'paragraphs': paras,
            'ranges': [],
            'affected_chars': 0,
            'protected_chars': total_chars,
            'affected_ratio': 0.0,
        }

    # Merge adjacent paragraph indices into contiguous ranges
    spans: list[tuple[int, int]] = []
    start = prev = valid_idxs[0]
    for idx in valid_idxs[1:]:
        if idx == prev + 1:
            prev = idx
        else:
            spans.append((start, prev))
            start = prev = idx
    spans.append((start, prev))

    ranges: list[dict[str, Any]] = []
    affected_chars = 0
    for rank, (lo, hi) in enumerate(spans, 1):
        char_start = paras[lo]['start']
        char_end = paras[hi]['end']
        slice_text = text[char_start:char_end]
        affected_chars += len(slice_text)
        ranges.append({
            'range_id': f'R{rank}',
            'start_paragraph': lo,
            'end_paragraph': hi,
            'char_start': char_start,
            'char_end': char_end,
            'original_text': slice_text,
            'original_chars': len(slice_text),
        })

    protected_chars = max(0, total_chars - affected_chars)
    ratio = round(affected_chars / max(1, total_chars), 4)
    if len(ranges) > max_ranges:
        return {
            'eligible': False,
            'fallback_reason': f'待修区间数（{len(ranges)}）超过上限 {max_ranges}，自动升级为整场修订',
            'paragraphs': paras,
            'ranges': ranges,
            'affected_chars': affected_chars,
            'protected_chars': protected_chars,
            'affected_ratio': ratio,
        }
    if ratio > max_affected_ratio:
        return {
            'eligible': False,
            'fallback_reason': f'待修字符占比 {round(ratio * 100, 1)}% 超过阈值 {round(max_affected_ratio * 100)}%，自动升级为整场修订',
            'paragraphs': paras,
            'ranges': ranges,
            'affected_chars': affected_chars,
            'protected_chars': protected_chars,
            'affected_ratio': ratio,
        }
    return {
        'eligible': True,
        'fallback_reason': None,
        'paragraphs': paras,
        'ranges': ranges,
        'affected_chars': affected_chars,
        'protected_chars': protected_chars,
        'affected_ratio': ratio,
    }


def _extract_paragraph_indices_from_review_issues(issues: Any, text: str) -> list[int]:
    """Resolve Channel 3 `issues[].excerpt_anchor` substrings onto 0-based paragraph indices."""
    if not isinstance(issues, list) or not issues or not text:
        return []
    paras = segment_prose(text)
    if not paras:
        return []
    found: set[int] = set()
    for iss in issues:
        if not isinstance(iss, dict):
            continue
        anchor = str(iss.get('excerpt_anchor') or iss.get('quote') or '').strip()
        if not anchor:
            continue
        matches = [p['index'] for p in paras if anchor in p['text']]
        if len(matches) == 1:
            found.add(matches[0])
    return sorted(found)


def route_repair_scope(
    review: dict[str, Any] | None,
    *,
    draft_text: str,
    pre_report: dict[str, Any] | None = None,
    length_feedback: list[str] | None = None,
    max_ranges: int = DEFAULT_MAX_RANGES,
    max_affected_ratio: float = DEFAULT_MAX_AFFECTED_RATIO,
) -> dict[str, Any]:
    """Deterministically route revision to `local` (Spot-Fix) or `structural` (full rewrite)."""
    rev = review or {}
    if (str(rev.get('verdict') or '').strip().upper() == 'PASS_UNTOUCHED'
            and rev.get('recommendation') != 'revise' and not rev.get('issues')
            and not rev.get('core_changes') and not rev.get('target_paragraphs') and not length_feedback):
        return {'scope': 'pass_untouched', 'reason': '审稿判定健康放行（PASS_UNTOUCHED），保持原稿一字不动', 'plan': None}
    if rev.get('core_changes'):
        return {'scope': 'structural', 'reason': '存在核心设定变更，需整场结构性修订', 'plan': None}
    if length_feedback:
        return {'scope': 'structural', 'reason': '篇幅偏差超标，需整场篇幅重平衡', 'plan': None}

    explicit_scope = str(rev.get('repair_scope') or '').strip().lower()
    if explicit_scope == 'structural':
        return {'scope': 'structural', 'reason': '审稿明确判定为结构性问题', 'plan': None}

    # Check if material checks failed on structural ordering/beats
    for chk in (rev.get('material_checks') or ()):
        if chk.get('status') != 'pass':
            cid = str(chk.get('id') or '')
            if cid.startswith('work:selected:action:') or cid.startswith('work:narration:'):
                return {'scope': 'structural', 'reason': f'结构性行动/叙述节拍未通过（{cid}）', 'plan': None}

    # Check for structural keywords in review notes unless explicitly tagged local
    notes = str(rev.get('notes') or '')
    if explicit_scope != 'local' and any(tok in notes for tok in _STRUCTURAL_REVIEW_MARKERS):
        return {'scope': 'structural', 'reason': '审稿意见涉及时间线/POV/结构级改动', 'plan': None}

    # Gather target paragraphs from explicit review field, structured `issues[].excerpt_anchor`, or pre_review_gate report
    target_paras: list[int] = []
    raw_targets = rev.get('target_paragraphs')
    if isinstance(raw_targets, list):
        target_paras.extend(int(i) for i in raw_targets if isinstance(i, int))
    if isinstance(rev.get('issues'), list):
        target_paras.extend(_extract_paragraph_indices_from_review_issues(rev.get('issues'), draft_text))
    if not target_paras and pre_report:
        target_paras.extend(extract_paragraph_indices_from_pre_report(pre_report, draft_text))

    if not target_paras:
        return {'scope': 'structural', 'reason': '无明确局部段落定位，默认整场修订', 'plan': None}

    eff_max_ranges = max(max_ranges, 4) if (explicit_scope == 'local' or isinstance(rev.get('issues'), list)) else max_ranges
    plan = select_spot_fix_ranges(
        draft_text,
        target_paras,
        max_ranges=eff_max_ranges,
        max_affected_ratio=max_affected_ratio,
    )
    if not plan['eligible']:
        return {'scope': 'structural', 'reason': plan['fallback_reason'], 'plan': plan}
    return {
        'scope': 'local',
        'reason': f'命中局部精准手术条件（{len(plan["ranges"])} 处区间，占全稿 {round(plan["affected_ratio"] * 100, 1)}%）',
        'plan': plan,
    }


def _protected_digest(text: str, ranges: list[dict[str, Any]]) -> str:
    """Hash all bytes OUTSIDE the selected edit ranges."""
    chunks: list[str] = []
    cursor = 0
    for r in ranges:
        chunks.append(text[cursor:r['char_start']])
        cursor = r['char_end']
    chunks.append(text[cursor:])
    return sha256('\x00'.join(chunks).encode('utf-8')).hexdigest()


def prescribe_spot_fix_remedies(
    lib_db_path: Path | None,
    workspace_dir: Path | None,
    *,
    instruction: str = '',
    pre_report: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    max_cards: int = 2,
) -> tuple[str, list[str]]:
    """Channel 3 (Step 6): Dynamically fetch 1-2 targeted remedy cards for diagnosed flaws ONLY.

    Read-only on `library.db` and `materials_by_step/05_写正文/` (zero deletion, zero hardcoding).
    Returns `(formatted_remedy_block, trace_list)`.
    """
    issues = list((pre_report or {}).get('issues') or ())
    categories = {str(i.get('category') or '').strip() for i in issues if isinstance(i, dict)}
    codes = {str(i.get('code') or '').strip() for i in issues if isinstance(i, dict)}
    diag_blob = ' '.join([
        str(instruction or ''),
        ' '.join(str(i.get('message') or '') for i in issues[:4] if isinstance(i, dict)),
    ]).strip()
    if not diag_blob:
        return '', []

    want_genres = [str(g).strip() for g in (genre_ids or ()) if str(g).strip()]
    cards_out: list[str] = []
    trace: list[str] = []

    needs_attitude = bool(
        any(k in diag_blob for k in ('态度', '阶层', '顺从', '客服', '对白', '反派', '尊卑', '语气', '认知', '旧事', '说教', '阴阳怪气', '配角抢戏', '礼貌', '委婉', '尊重', '称呼', '建议', '陌生', '一家人', '渴望', '不屑', '惜才', '上位者欣赏', '神秘感', '不思进取', '普通价值'))
    )
    needs_expression = bool(
        'voice_cliche' in categories
        or 'platform_safety' in categories
        or any(c in codes for c in (
            'PRE_ANACHRONISM_SLANG', 'PRE_INTRA_SENTENCE_REPEAT', 'PRE_PLATFORM_GORE_GUARD',
            'PRE_TONE_SMILE_TELEMETRY', 'PRE_NARRATOR_MOTIVE_RESUME_EXPLAIN', 'PRE_RARE_AWKWARD_OR_DEPRESSING_DICTION',
            'PRE_MUNDANE_CHORE_OR_SKIP_PROCESS', 'PRE_DIALOGUE_PARADE_OR_FORMULA_CLICHE',
            'PRE_PUPPET_CLICHE_AND_EXIT_BLOAT', 'PRE_PAST_TENSE_RETRO_SUMMARY', 'PRE_LONG_BLOATED_SENTENCES',
        ))
        or any(k in diag_blob for k in ('套话', '陈词', '生硬', '平淡', '反应', '描写', '重复', '出戏', '解说', '解释', '简历', '播报', '微笑', '礼貌', '委婉', '共鸣', '眼光', '权衡', '说书', '独处', '高价值', '铺垫', '过程', '生命力', '反差', '琐事', '排班对话', '空洞', '受阻', '反转', '倒叙', '均句'))
    )
    if any(k in diag_blob for k in ('无用动作', '微动作', '动作', '打斗', '搏杀', '猎奇', '招式')):
        kb_cat = 'action'
    elif any(k in diag_blob for k in ('节奏', '字数', '压缩', '超长', '慢段', '注水', '等待', '拖泥带水', '配角交流')):
        kb_cat = 'pacing'
    elif any(k in diag_blob for k in ('对白', '对话', '台词', '语气', '发问', '扯皮', '礼貌', '委婉', '称呼', '建议')):
        kb_cat = 'dialogue'
    elif any(k in diag_blob for k in ('情绪', '反应', '心境', '心理')):
        kb_cat = 'emotion'
    else:
        kb_cat = 'description'

    if lib_db_path is not None and Path(lib_db_path).is_file():
        import sqlite3
        conn = None
        try:
            conn = sqlite3.connect(f'file:{Path(lib_db_path)}?mode=ro', uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
            if needs_attitude and len(cards_out) < max_cards:
                from nw.studio.character_atlas import select_attitudes_for_scene
                atts = select_attitudes_for_scene(
                    conn,
                    genre_ids=want_genres or None,
                    combo_id=combo_id or None,
                    scene_body={'conflict': diag_blob[:180], 'title': diag_blob[:60]},
                    limit_base=1,
                    limit_shift=1,
                )
                for a in atts[:1]:
                    nm = str(a.get('name') or '').strip()
                    if not nm:
                        continue
                    cards_out.append(
                        f'- 【态度参考卡｜{nm}】语言：{str(a.get("dialogue_channel") or "")[:100]}；'
                        f'动作：{str(a.get("action_channel") or "")[:100]}'
                    )
                    trace.append(f'attitude:{nm}')
            if needs_expression and len(cards_out) < max_cards:
                from nw.studio.expression_craft import select_expression_craft_for_scene
                exps = select_expression_craft_for_scene(
                    conn,
                    genre_ids=want_genres or None,
                    combo_id=combo_id or None,
                    scene_body={'conflict': diag_blob[:180], 'summary': diag_blob[:180]},
                    limit=1,
                )
                for e in exps[:1]:
                    ttl = str(e.get('title') or '').strip()
                    if not ttl:
                        continue
                    cards_out.append(
                        f'- 【表达示范卡｜{ttl}】\n'
                        f'  平淡写法：{str(e.get("before_ai") or "")[:110]}\n'
                        f'  灵动写法：{str(e.get("after_craft") or "")[:150]}'
                    )
                    trace.append(f'expression:{ttl}')
        except Exception:
            pass
        finally:
            if conn is not None:
                conn.close()

    if workspace_dir is not None and Path(workspace_dir).is_dir() and len(cards_out) < max_cards:
        try:
            from nw.step_materials_reader import _is_purified_noise
            from nw.writer_kb import retrieve_writing_references
            refs = retrieve_writing_references(
                Path(workspace_dir),
                diag_blob[:160],
                category=kb_cat,
                limit=3,
                max_chars=220,
                genre_ids=want_genres or None,
            )
            if not refs:
                fallback_q = {
                    'action': '动作 关键 推进',
                    'pacing': '节奏 压缩 推进',
                    'dialogue': '对白 潜台词 冲突',
                    'emotion': '情绪 反应 心理',
                    'description': '环境 细节 描写',
                }.get(kb_cat, '推进')
                refs = retrieve_writing_references(
                    Path(workspace_dir),
                    fallback_q,
                    category=kb_cat,
                    limit=2,
                    max_chars=220,
                    genre_ids=want_genres or None,
                )
            for r in refs:
                ex = str(r.get('excerpt') or '').strip()
                if len(ex) < 24 or _is_purified_noise(r, genre_ids=want_genres or None):
                    continue
                k = str(r.get('key') or kb_cat).strip()
                cards_out.append(f'- 【05_写正文/{kb_cat}｜{k}】{ex[:200]}')
                trace.append(f'05_写正文/{kb_cat}:{k}')
                if len(cards_out) >= max_cards:
                    break
        except Exception:
            pass

    if not cards_out:
        return '', []
    block = (
        '## 对症参考卡（仅用于修透上述确诊病症，严禁生搬卡片原词或改动保护段落）\n'
        + '\n'.join(cards_out[:max_cards])
    )
    return block, trace


def build_spot_fix_messages(
    draft_text: str,
    plan: dict[str, Any],
    *,
    instruction: str,
    mode: str = 'spot-fix',
    target_total_chars: int | None = None,
    voice_guidance: str = '',
    context_anchors: int = 2,
    remedy_cards_text: str = '',
) -> list[dict[str, str]]:
    """Build a host-bounded Spot-Fix prompt containing ONLY edit ranges and +-2 anchor paragraphs."""
    paras = plan['paragraphs']
    ranges = plan['ranges']
    protected_chars = plan['protected_chars']
    replacement_budget = (
        max(80, int(target_total_chars) - protected_chars)
        if isinstance(target_total_chars, int) and target_total_chars > 0
        else int(plan['affected_chars'] * 1.25) + 120
    )

    blocks: list[str] = []
    for r in ranges:
        lo, hi = r['start_paragraph'], r['end_paragraph']
        before_paras = [f'[保护上文 P{i}] {paras[i]["text"]}' for i in range(max(0, lo - context_anchors), lo)]
        after_paras = [f'[保护下文 P{i}] {paras[i]["text"]}' for i in range(hi + 1, min(len(paras), hi + 1 + context_anchors))]
        block_lines = [
            f'### 待修区间 {r["range_id"]}（段落 P{lo}..P{hi}，原长 {r["original_chars"]} 字）',
            *before_paras,
            f'<<<EDIT_TARGET {r["range_id"]}>>>',
            r['original_text'],
            f'<<<END_EDIT_TARGET {r["range_id"]}>>>',
            *after_paras,
        ]
        blocks.append('\n'.join(block_lines))

    freeze_clause = (
        '【绝对冻结令（语义润色/去 AI 味模式）】严禁改变任何剧情事实、人物出场、物品归属、时间顺序、因果链与 POV 知情边界；只允许替换空洞情绪标签、套话与生硬句式。'
        if mode in ('polish', 'deslop')
        else '【宿主锁界契约】只调整 EDIT_TARGET 内确需修正的文字，与保护段落衔接。原句有独立叙事作用且符合已批事实，可以保留该区间原文；仅重复释义时，即使结局不变也可以删并。'
    )
    sys_prompt = (
        '你是精准局部修订编辑。'
        + freeze_clause
        + ' 只输出严格 JSON：{"edits":[{"range_id":"R1","replacement":"替换后的纯正文"}]}。'
        '每个 range_id 必须恰好出现一次，replacement 中不得包含 P编号、标签、解释或保护段落内容；'
        '保持小说语流与说话人的分段。如果整段只复述了保护段落已交代的事，可以返回 operation:"delete" 和空 replacement。'
        '若其中有新感受或动作，保留有用的部分即可。'
        + (f'\n\n【语感与防漂移参照】\n{voice_guidance.strip()}' if voice_guidance.strip() else '')
    )
    if mode == 'spot-fix':
        from nw.context.stage_briefings import EDITOR_FACT_RELEVANCE
        sys_prompt += '\n' + EDITOR_FACT_RELEVANCE
    user_prompt = (
        f'## 本次修订指令\n{instruction.strip()}\n\n'
        + (f'{remedy_cards_text.strip()}\n\n' if remedy_cards_text.strip() else '')
        + f'## 宿主预算约束\n'
        f'- 保护正文长度：{protected_chars} 字（宿主锁定，严禁改动）\n'
        f'- 所有待修区间合计建议替换上限：约 {replacement_budget} 字\n\n'
        + '\n\n'.join(blocks)
    )
    return [{'role': 'system', 'content': sys_prompt}, {'role': 'user', 'content': user_prompt}]


def _parse_edits_json(raw_output: str) -> list[dict[str, str]]:
    text = (raw_output or '').strip()
    if not text:
        raise ValueError('Spot-Fix 模型返回为空')
    payload: Any = None
    try:
        payload = json.loads(text)
    except ValueError:
        m = _JSON_FENCE_RE.search(text)
        if m:
            payload = json.loads(m.group(1))
        else:
            start = text.find('{')
            end = text.rfind('}')
            if start >= 0 and end > start:
                payload = json.loads(text[start:end + 1])
            else:
                raise ValueError('Spot-Fix 输出不是合法 JSON') from None
    edits = payload.get('edits') if isinstance(payload, dict) else None
    if not isinstance(edits, list) or not edits:
        raise ValueError('Spot-Fix JSON 缺少非空 edits 数组')
    normalized: list[dict[str, str]] = []
    for item in edits:
        if not isinstance(item, dict) or not isinstance(item.get('range_id'), str) or not isinstance(item.get('replacement'), str):
            raise ValueError('Spot-Fix edit 条目格式错误')
        rep = item['replacement'].strip()
        if not rep and item.get('operation') != 'delete':
            raise ValueError(f'Spot-Fix 区间 {item["range_id"]} 替换文本为空')
        if rep and item.get('operation') == 'delete':
            raise ValueError('Spot-Fix 指定删除时 replacement 必须为空')
        normalized.append({'range_id': item['range_id'].strip(), 'replacement': rep})
    return normalized


def apply_spot_fix_edits(
    original_text: str,
    plan: dict[str, Any],
    raw_output: str,
) -> dict[str, Any]:
    """Splice validated model replacements into original_text while guaranteeing protected bytes stay identical."""
    ranges = plan['ranges']
    if not ranges:
        raise ValueError('Spot-Fix 计划没有可替换区间')
    edits = _parse_edits_json(raw_output)
    by_id = {e['range_id']: e['replacement'] for e in edits}
    expected_ids = [r['range_id'] for r in ranges]
    if len(edits) != len(by_id) or set(by_id) != set(expected_ids):
        raise ValueError(f'Spot-Fix 返回区间集合不匹配：期望 {expected_ids}，实际 {sorted(by_id)}')

    # Whole-paragraph deletion includes a single separator. Surrounding prose stays byte-identical.
    paragraphs = segment_prose(original_text)
    ranges = [dict(r) for r in ranges]
    for r in ranges:
        if not by_id[r['range_id']]:
            after = r['end_paragraph'] + 1
            if after < len(paragraphs):
                r['char_end'] = paragraphs[after]['start']
            elif r['start_paragraph']:
                r['char_start'] = paragraphs[r['start_paragraph'] - 1]['end']

    before_protected_sha = _protected_digest(original_text, ranges)

    rebuilt_parts: list[str] = []
    applied_ranges: list[dict[str, Any]] = []
    cursor = 0
    new_ranges_for_hash: list[dict[str, Any]] = []
    out_cursor = 0

    for r in ranges:
        protected_seg = original_text[cursor:r['char_start']]
        rebuilt_parts.append(protected_seg)
        out_cursor += len(protected_seg)

        replacement = by_id[r['range_id']]
        new_start = out_cursor
        rebuilt_parts.append(replacement)
        out_cursor += len(replacement)
        new_end = out_cursor

        new_ranges_for_hash.append({'char_start': new_start, 'char_end': new_end})
        applied_ranges.append({
            'range_id': r['range_id'],
            'start_paragraph': r['start_paragraph'],
            'end_paragraph': r['end_paragraph'],
            'before_chars': len(r['original_text']),
            'after_chars': len(replacement),
            'before_preview': r['original_text'][:120],
            'after_preview': replacement[:120],
        })
        cursor = r['char_end']

    tail = original_text[cursor:]
    rebuilt_parts.append(tail)
    spliced = ''.join(rebuilt_parts)
    if not spliced.strip():
        raise ValueError('Spot-Fix 不可删除整份正文')
    after_protected_sha = _protected_digest(spliced, new_ranges_for_hash)
    if before_protected_sha != after_protected_sha:
        raise RuntimeError('Spot-Fix 保护区校验失败：未授权段落字节发生变动')

    return {
        'text': spliced,
        'applied_ranges': applied_ranges,
        'protected_sha256_before': before_protected_sha,
        'protected_sha256_after': after_protected_sha,
        'protected_intact': True,
        'delta_chars': len(spliced) - len(original_text),
    }


def _diff_snippet_pair(old_text: str, new_text: str, *, width: int = 64) -> tuple[str, str]:
    """Center diff excerpts around the first actual difference so edits past char 64 stay visible."""
    a = str(old_text or '')
    b = str(new_text or '')
    if not a or not b or (len(a) <= width and len(b) <= width):
        return a[:width], b[:width]
    limit = min(len(a), len(b))
    first_diff = 0
    while first_diff < limit and a[first_diff] == b[first_diff]:
        first_diff += 1
    if first_diff < max(16, width - 20):
        return a[:width], b[:width]
    start = max(0, first_diff - 16)
    a_win = ('…' if start > 0 else '') + a[start:start + width]
    b_win = ('…' if start > 0 else '') + b[start:start + width]
    return a_win, b_win


def compute_revision_diff(
    baseline_text: str,
    current_text: str,
    *,
    authorized_paragraphs: list[int] | set[int] | None = None,
) -> dict[str, Any]:
    """Compare episode-start baseline against current draft and detect scope drift."""
    base_paras = segment_prose(baseline_text)
    curr_paras = segment_prose(current_text)
    auth_set = set(authorized_paragraphs) if authorized_paragraphs is not None else None

    changed: list[dict[str, Any]] = []
    unchanged_count = 0
    scope_drift: list[int] = []

    old = [p['text'] for p in base_paras]
    new = [p['text'] for p in curr_paras]
    for tag, left, right, start, end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == 'equal':
            unchanged_count += right - left
            continue
        for offset in range(max(right - left, end - start)):
            i, j = left + offset, start + offset
            b = old[i] if i < right else None
            c = new[j] if j < end else None
            anchor = i if b is not None else right
            before_snip, after_snip = _diff_snippet_pair(b or '', c or '', width=140)
            changed.append({
                'paragraph': anchor, 'kind': 'added' if b is None else ('removed' if c is None else 'modified'),
                'before': before_snip, 'after': after_snip,
                'summary_before': _diff_snippet_pair(b or '', c or '', width=64)[0],
                'summary_after': _diff_snippet_pair(b or '', c or '', width=64)[1],
            })
            if auth_set is not None and anchor not in auth_set and not (b is None and anchor - 1 in auth_set):
                scope_drift.append(anchor)

    mode_label = (
        f'局部定点修补（授权段落：{sorted(auth_set)[:16]}）'
        if auth_set is not None
        else '常规修订（全篇允许顺带微调，无需质疑未逐段列出的授权范围）'
    )
    lines = [
        f'【版本差异对照（对比本轮基线初稿｜{mode_label}）】总字数变化 {len(current_text) - len(baseline_text):+d} 字，'
        f'未改段落 {unchanged_count} 段，改动段落 {len(changed)} 段。',
    ]
    if scope_drift:
        lines.append(
            f'⚠ 检测到越界改动：段落 {scope_drift[:8]} 不在授权局部修改范围内，请核查是否意外破坏了未授权段落！'
        )
    max_show = 12
    for item in changed[:max_show]:
        sb = item.get('summary_before', item['before'][:64])
        sa = item.get('summary_after', item['after'][:64])
        lines.append(
            f'- P{item["paragraph"]}（{item["kind"]}）：原「{sb}」→ 现「{sa}」'
        )
    if len(changed) > max_show:
        lines.append(f'（另有 {len(changed) - max_show} 个位置未在摘要展示，请以本轮完整正文核验。）')
    return {
        'baseline_paragraphs': len(base_paras),
        'current_paragraphs': len(curr_paras),
        'unchanged_paragraphs': unchanged_count,
        'changed_paragraphs': changed,
        'changed_indices': [c['paragraph'] for c in changed],
        'scope_drift_paragraphs': scope_drift,
        'has_scope_drift': bool(scope_drift),
        'char_delta': len(current_text) - len(baseline_text),
        'summary_for_review': '\n'.join(lines),
    }
