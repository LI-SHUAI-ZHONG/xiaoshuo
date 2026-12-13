"""Production LLM resilience: safe leading <think> stripping, exact-overlap continuation,
empty/thinking-only retry, and provider parameter sanitization.

Design invariants:
  - Never swallows real HTTP/network/transport failures (network errors stay hard).
  - Never strips mid-prose <think> tags or unclosed leading <think> blocks (no silent data loss).
  - Never fabricates 'complete' status when output remains truncated after continuation passes.
  - Accumulates token usage across continuation passes so budget accounting remains accurate.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from nw.llm.base import GenResult

_LEADING_THINK_BLOCK_RE = re.compile(r'^\s*<think>(.*?)</think>\s*', re.IGNORECASE | re.DOTALL)
_UNCLOSED_LEADING_THINK_RE = re.compile(r'^\s*<think>', re.IGNORECASE)

DEFAULT_CONTINUATION_PROMPT = (
    '上文因输出长度限制中断。请从已写正文的末尾直接无缝续写剩余内容，'
    '不要重复前面已写好的段落，不要输出解释或元信息，自然完成本场收尾。'
)


def strip_leading_think_blocks(text: str) -> tuple[str, str]:
    """Strip ONLY complete leading <think>...</think> blocks.

    Returns `(cleaned_text, stripped_thinking)`.
    Mid-prose `<think>` tags and unclosed leading `<think>` blocks are preserved untouched.
    """
    if not isinstance(text, str) or not text:
        return '', ''
    remaining = text
    stripped_parts: list[str] = []
    while True:
        match = _LEADING_THINK_BLOCK_RE.match(remaining)
        if match is None:
            break
        thought = match.group(1).strip()
        if thought:
            stripped_parts.append(thought)
        remaining = remaining[match.end():]
    if not stripped_parts:
        return text, ''
    return remaining, '\n\n'.join(stripped_parts)


def has_unclosed_leading_think(text: str) -> bool:
    if not isinstance(text, str) or not text:
        return False
    return bool(_UNCLOSED_LEADING_THINK_RE.match(text)) and _LEADING_THINK_BLOCK_RE.match(text) is None


def is_leaked_english_thinking_only(text: str, messages: list[dict[str, Any]] | None = None) -> bool:
    """Detect untagged English internal CoT leaked as the entire response to a Chinese prompt."""
    if not isinstance(text, str):
        return False
    s = text.strip()
    if len(s) < 120 or s.startswith(('{', '[', '```json')):
        return False
    if messages is not None:
        prompt_cjk = sum(
            1 for m in messages if isinstance(m, dict)
            for ch in str(m.get('content') or '') if '\u4e00' <= ch <= '\u9fff'
        )
        if prompt_cjk < 80:
            return False
    cjk_cnt = sum(1 for ch in s if '\u4e00' <= ch <= '\u9fff')
    ascii_alpha = sum(1 for ch in s if ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'))
    return (cjk_cnt / len(s)) < 0.08 and (ascii_alpha / len(s)) > 0.60


def merge_exact_continuation(prefix: str, suffix: str, *, max_overlap: int = 2048) -> str:
    """Stitch continuation suffix onto prefix using exact suffix/prefix overlap deduplication."""
    if not prefix:
        return suffix or ''
    if not suffix:
        return prefix
    cleaned_suffix = suffix.lstrip('\r\n')
    if not cleaned_suffix:
        return prefix

    # 1. Exact character suffix/prefix overlap (longest overlap wins, up to max_overlap)
    limit = min(len(prefix), len(cleaned_suffix), max(1, int(max_overlap)))
    best = 0
    for n in range(limit, 0, -1):
        if prefix.endswith(cleaned_suffix[:n]):
            best = n
            break
    if best > 0:
        return prefix + cleaned_suffix[best:]

    # 2. Trailing-whitespace-tolerant overlap (when model repeats the last sentence with a newline)
    trimmed_prefix = prefix.rstrip()
    if trimmed_prefix and len(trimmed_prefix) != len(prefix):
        t_limit = min(len(trimmed_prefix), len(cleaned_suffix), max(1, int(max_overlap)))
        for n in range(t_limit, 5, -1):
            if trimmed_prefix.endswith(cleaned_suffix[:n]):
                return trimmed_prefix + cleaned_suffix[n:]

    # 3. Direct stitch: preserve natural join without injecting extra breaks mid-sentence
    return prefix + suffix


def merge_usage(base: dict[str, Any] | None, extra: dict[str, Any] | None) -> dict[str, Any]:
    """Sum numeric token counters across multi-pass continuation calls."""
    merged: dict[str, Any] = dict(base or {})
    for key, val in (extra or {}).items():
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            prev = merged.get(key)
            if isinstance(prev, (int, float)) and not isinstance(prev, bool):
                merged[key] = prev + val
            else:
                merged[key] = val
        elif key not in merged:
            merged[key] = val
    return merged


def sanitize_provider_params(base_url: str, params: dict[str, Any]) -> dict[str, Any]:
    """Strip known upstream-incompatible params for specific OpenAI-compatible gateways."""
    clean = dict(params)
    url_low = (base_url or '').lower()
    if 'generativelanguage.googleapis.com' in url_low or 'aiplatform.googleapis.com' in url_low:
        clean.pop('store', None)
    model_low = str(clean.get('model') or '').strip().lower()
    # Gemini-4 thinking models on OpenAI-compatible relays reject `reasoning_effort`/`thinking`
    # and starve visible text or trigger relay HTTP 400 when `max_tokens` is passed.
    if model_low.startswith('gemini-4-') or '/gemini-4-' in model_low:
        clean.pop('reasoning_effort', None)
        clean.pop('thinking', None)
        clean.pop('store', None)
        if 'generativelanguage.googleapis.com' not in url_low and 'aiplatform.googleapis.com' not in url_low:
            clean.pop('max_tokens', None)
        else:
            mt = clean.get('max_tokens')
            if isinstance(mt, int) and not isinstance(mt, bool) and mt < 16384:
                clean.pop('max_tokens', None)
    return clean


def is_gemini4_relay(base_url: str, model: str | None) -> bool:
    """Return True when targeting a `gemini-4-*` model through a third-party OpenAI-compatible relay."""
    model_low = str(model or '').strip().lower()
    if not (model_low.startswith('gemini-4-') or '/gemini-4-' in model_low):
        return False
    url_low = (base_url or '').lower()
    if 'generativelanguage.googleapis.com' in url_low or 'aiplatform.googleapis.com' in url_low:
        return False
    return True


_SECTION_BOUNDARY_RE = re.compile(r'(\n(?:##\s+[^\n]*|【[^】\n]{2,28}】[^\n]*|-\s*所属类型与概念知识[^\n]*))')
_LOW_PRIORITY_HEADER_RE = re.compile(
    r'(?:'
    r'##\s*(?:三、(?:世界规则创作基座|伏笔机会|项目卡参考)|'
    r'四、(?:本书语感规范|本子步骤专属参考资料|已有世界卡)|'
    r'五、(?:本子步骤专属参考资料)|'
    r'六、(?:项目卡类型概念))|'
    r'【(?:世界规则基座|本步资料参考|写作参考资料|多维精准技法库|人物底座|同组合实战技法|本步审稿参考资料)|'
    r'-\s*所属类型与概念知识)'
)
_CLOSING_DIRECTIVE_MARKERS = (
    '\n\n【严格输出格式要求】',
    '\n【严格输出格式要求】',
    '\n\n【按需查库权限】',
    '\n【输出要求】',
)


_PROTECTED_DRAFT_ANCHOR_RE = re.compile(
    r'(\n##\s*[^\n]*(?:待审正文|待修订正文|当前正文|本场正文|待提取正文|原稿正文)[^\n]*\n|\n\[P0\]\s)'
)


def _trim_user_text_preserve_core(text: str, target_len: int) -> str:
    """Shrink an oversized user prompt while preserving protected draft bodies, head facts, and closing directives."""
    if len(text) <= target_len or target_len < 400:
        return text
    closing = ''
    body = text
    for marker in _CLOSING_DIRECTIVE_MARKERS:
        idx = body.rfind(marker)
        if idx > 0 and (len(body) - idx) <= 600:
            closing = body[idx:]
            body = body[:idx]
            break
    avail = max(300, target_len - len(closing))
    if len(body) <= avail:
        return body + closing

    # Phase 0a (Step 6 state_extract / fact_review JSON payload protection):
    # Never slice a minified JSON object mid-string! Compact verbose `context` fields cleanly in JSON.
    if body.lstrip().startswith('{') and '"draft"' in body and '"context"' in body:
        try:
            obj = json.loads(body)
            if isinstance(obj, dict) and isinstance(obj.get('context'), dict):
                ctx = dict(obj['context'])
                if isinstance(ctx.get('project_card_reference'), dict):
                    pcr = ctx['project_card_reference']
                    card = pcr.get('card') if isinstance(pcr.get('card'), dict) else {}
                    ctx['project_card_reference'] = {
                        'title': card.get('title') or pcr.get('title', ''),
                        'genres': [g.get('name') or g.get('id') for g in (card.get('genres') or ()) if isinstance(g, dict)][:4],
                    }
                if isinstance(ctx.get('settings'), list):
                    slim_settings = []
                    for s in ctx['settings']:
                        if not isinstance(s, dict):
                            continue
                        sb = s.get('body') if isinstance(s.get('body'), dict) else {}
                        keep_b: dict[str, Any] = {}
                        for k in ('name', 'title', 'role', 'pov', 'status', 'current_state', 'current_mood', 'goal'):
                            v = sb.get(k)
                            if isinstance(v, str) and v.strip():
                                keep_b[k] = v.strip()[:90]
                        slim_settings.append({'card_id': s.get('card_id'), 'kind': s.get('kind'), 'body': keep_b})
                    ctx['settings'] = slim_settings
                obj['context'] = ctx
                rebuilt_json = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
                if len(rebuilt_json) <= avail:
                    return rebuilt_json + closing
                # Still slightly over? Clip non-essential draft metadata while keeping draft.text 100% intact.
                if isinstance(obj.get('context'), dict):
                    obj['context'].pop('project_card_reference', None)
                    rebuilt_json = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
                    if len(rebuilt_json) <= avail:
                        return rebuilt_json + closing
                body = rebuilt_json
        except Exception:
            pass

    # Phase 0 (Step 6 review/revise/extract protection): NEVER chop a numbered/tagged chapter draft!
    # Shrink ONLY the upstream reference preamble before the draft anchor so 100% of [P0]..[Pn] stays intact.
    m_draft = _PROTECTED_DRAFT_ANCHOR_RE.search(body)
    if m_draft is not None:
        preamble = body[:m_draft.start()]
        draft_block = body[m_draft.start():]
        if len(preamble) > 400 and len(draft_block) < avail - 300:
            pre_budget = max(300, avail - len(draft_block))
            note = '\n[...上游背景卡已按模型输入上限精简，完整待审正文保留如下...]\n'
            pre_keep = max(200, pre_budget - len(note))
            pre_h = int(pre_keep * 0.65)
            pre_t = max(0, pre_keep - pre_h)
            shrunk_pre = (
                preamble[:pre_h].rstrip() + note + preamble[-pre_t:].lstrip()
                if pre_t > 60 else preamble[:pre_keep].rstrip() + note
            )
            return shrunk_pre + draft_block + closing

    # Phase 1: split on ALL section boundaries so low-priority reference blocks NEVER swallow
    # adjacent protected sections like `## 三、本场出场人物与世界规则` or `## 五、前文紧邻承接`!
    parts = _SECTION_BOUNDARY_RE.split(body)
    if len(parts) >= 3:
        rebuilt: list[str] = [parts[0]]
        sections: list[tuple[str, str]] = []
        for i in range(1, len(parts), 2):
            hdr = parts[i]
            sec = parts[i + 1] if i + 1 < len(parts) else ''
            sections.append((hdr, sec))
        excess = len(body) - avail
        # Trim ONLY low-priority reference/boilerplate sections first, longest first.
        low_indices = [
            idx for idx, (hdr, _) in enumerate(sections)
            if _LOW_PRIORITY_HEADER_RE.search(hdr)
        ]
        low_indices.sort(key=lambda idx: len(sections[idx][1]), reverse=True)
        trimmed_secs = [sec for _, sec in sections]
        for idx in low_indices:
            if excess <= 0:
                break
            sec = trimmed_secs[idx]
            if len(sec) <= 220:
                continue
            cut = min(excess + 48, len(sec) - 180)
            keep = max(140, len(sec) - cut)
            trimmed_secs[idx] = sec[:keep].rstrip() + '\n  [...已按模型输入上限精简参考条目...]'
            excess -= max(0, len(sec) - len(trimmed_secs[idx]))
        for (hdr, _), sec in zip(sections, trimmed_secs):
            rebuilt.append(hdr + sec)
        candidate = ''.join(rebuilt)
        if len(candidate) <= avail:
            return candidate + closing
        body = candidate

    # Phase 2: head + tail preserve (keeps project/story card head & immediate scene/task tail).
    omitted_note = '\n\n[...中间超长参考内容已按网关输入上限自动精简...]\n\n'
    budget_body = max(200, avail - len(omitted_note))
    head_len = int(budget_body * 0.65)
    tail_len = max(0, budget_body - head_len)
    if tail_len > 80:
        return body[:head_len].rstrip() + omitted_note + body[-tail_len:].lstrip() + closing
    return body[:budget_body].rstrip() + omitted_note + closing


def strip_pseudo_tool_hints_for_relay(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prevent agent-wrapped Gemini-4 relays from emitting hallucinated `tool_calls` instead of text."""
    out: list[dict[str, Any]] = []
    injected = False
    for m in messages:
        if not isinstance(m, dict):
            out.append(m)
            continue
        item = dict(m)
        if item.get('role') == 'system' and isinstance(item.get('content'), str):
            txt = item['content']
            if '【按需查库权限】' in txt:
                txt = txt.split('【按需查库权限】', 1)[0].rstrip()
            if '严禁调用任何外部函数' not in txt:
                txt = txt.rstrip() + '\n【纯文本直出】当前为纯文本模式，严禁调用任何外部工具、函数或命令，请直接输出最终结果。'
            item['content'] = txt
            injected = True
        out.append(item)
    if not injected and out:
        out.insert(0, {
            'role': 'system',
            'content': '【纯文本直出】当前为纯文本模式，严禁调用任何外部工具、函数或命令，请直接输出最终结果。',
        })
    return out


def compact_messages_to_budget(messages: list[dict[str, Any]], max_chars: int = 9000) -> list[dict[str, Any]]:
    """Compact oversized message payloads to fit strict relay input token ceilings cleanly.

    Never mutates input list/dicts; no-op when total content length <= `max_chars`.
    Preserves `system` prompts and closing format instructions intact whenever possible.
    """
    if not messages or max_chars <= 0:
        return list(messages)
    total = sum(len(str(m.get('content') or '')) for m in messages if isinstance(m, dict))
    if total <= max_chars:
        return list(messages)

    out = [dict(m) if isinstance(m, dict) else m for m in messages]
    excess = total - max_chars
    has_protected_draft = any(
        isinstance(m, dict) and isinstance(m.get('content'), str) and _PROTECTED_DRAFT_ANCHOR_RE.search(m['content'])
        for m in out
    )
    sys_cap = 1650 if has_protected_draft else 2600
    # If system prompt itself is oversized, compact its middle first so user draft stays 100% intact!
    for idx, m in enumerate(out):
        if excess <= 0:
            break
        if isinstance(m, dict) and m.get('role') == 'system' and isinstance(m.get('content'), str):
            scur = m['content']
            if len(scur) > sys_cap:
                starget = max(sys_cap - 150, len(scur) - excess)
                keep_h = int((starget - 60) * 0.55)
                keep_t = max(350, starget - 60 - keep_h)
                sshrunk = scur[:keep_h].rstrip() + '\n[...中间细则已按输入上限精简，请严格遵守首尾要求与 JSON 格式...]\n' + scur[-keep_t:].lstrip()
                out[idx]['content'] = sshrunk
                excess -= max(0, len(scur) - len(sshrunk))
    # Shrink user/assistant messages starting from the longest user message.
    user_indices = [
        i for i, m in enumerate(out)
        if isinstance(m, dict) and m.get('role') in ('user', 'assistant') and isinstance(m.get('content'), str)
    ]
    user_indices.sort(key=lambda i: len(out[i]['content']), reverse=True)
    for idx in user_indices:
        if excess <= 0:
            break
        cur = out[idx]['content']
        if len(cur) <= 500:
            continue
        target = max(450, len(cur) - excess)
        shrunk = _trim_user_text_preserve_core(cur, target)
        out[idx]['content'] = shrunk
        excess -= max(0, len(cur) - len(shrunk))
    return out


def _is_hard_transport_failure(res: GenResult) -> bool:
    raw = res.raw if isinstance(res.raw, dict) else {}
    return bool(
        raw.get('http_status') is not None
        or raw.get('network_failure') is not None
        or raw.get('error_type') is not None
    )


def apply_think_stripping(res: GenResult) -> tuple[GenResult, bool]:
    """Strip complete leading <think> blocks from a GenResult.

    Returns `(updated_result, empty_after_think)`.
    """
    cleaned, thinking = strip_leading_think_blocks(res.text)
    raw = dict(res.raw) if isinstance(res.raw, dict) else {}
    if thinking:
        raw['_stripped_thinking'] = thinking
    empty_after_think = bool(thinking) and not cleaned.strip()
    reason = res.finish_reason
    if empty_after_think and reason == 'complete':
        reason = 'error'
        raw['_resilience_reason'] = 'MODEL_EMPTY_AFTER_THINK'
    elif reason == 'complete' and not cleaned.strip():
        reason = 'error'
        raw['_resilience_reason'] = 'MODEL_EMPTY_RESPONSE'
    return GenResult(cleaned, reason, res.usage, res.request_id, raw), empty_after_think


def resilient_generate(
    call_once: Callable[[list[dict[str, Any]]], GenResult],
    messages: list[dict[str, Any]],
    *,
    allow_continuation: bool = False,
    max_empty_retries: int = 2,
    max_continuation_passes: int = 3,
    continuation_prompt: str = DEFAULT_CONTINUATION_PROMPT,
    max_overlap: int = 2048,
) -> GenResult:
    """Wrap a single-turn LLM call with think stripping, empty retry, and exact-overlap continuation."""
    attempt = 0
    total_usage: dict[str, Any] = {}
    last_result: GenResult | None = None
    empty_retries = 0

    # Phase 1: initial generation with retry ONLY on blank / thinking-only empty outputs
    while True:
        res = call_once(messages)
        res, _ = apply_think_stripping(res)
        total_usage = merge_usage(total_usage, res.usage)
        last_result = res

        raw = res.raw if isinstance(res.raw, dict) else {}
        is_retryable_empty = (
            res.finish_reason == 'error'
            and not res.text.strip()
            and not _is_hard_transport_failure(res)
            and raw.get('_resilience_reason') in ('MODEL_EMPTY_RESPONSE', 'MODEL_EMPTY_AFTER_THINK', None)
        )
        if is_retryable_empty and attempt < max(0, int(max_empty_retries)):
            attempt += 1
            empty_retries += 1
            continue
        break

    assert last_result is not None
    raw_out = dict(last_result.raw) if isinstance(last_result.raw, dict) else {}
    if empty_retries:
        raw_out['_empty_retries'] = empty_retries

    # Phase 2: long-form exact-overlap continuation ONLY when explicitly enabled and truncated
    if (
        not allow_continuation
        or last_result.finish_reason != 'truncated'
        or not last_result.text.strip()
        or max_continuation_passes <= 0
    ):
        return GenResult(last_result.text, last_result.finish_reason, total_usage, last_result.request_id, raw_out)

    accumulated = last_result.text
    request_id = last_result.request_id
    final_reason = last_result.finish_reason
    cont_passes = 0

    for _ in range(int(max_continuation_passes)):
        cont_messages = [
            *messages,
            {'role': 'assistant', 'content': accumulated},
            {'role': 'user', 'content': continuation_prompt},
        ]
        cont_raw = call_once(cont_messages)
        cont_res, _ = apply_think_stripping(cont_raw)
        total_usage = merge_usage(total_usage, cont_res.usage)
        if cont_res.request_id:
            request_id = cont_res.request_id
        if cont_res.finish_reason in ('error', 'refused') or not cont_res.text.strip():
            # Never pretend truncation succeeded if continuation failed or yielded empty output.
            raw_out['_continuation_aborted'] = cont_res.finish_reason
            final_reason = 'truncated'
            break
        merged = merge_exact_continuation(accumulated, cont_res.text, max_overlap=max_overlap)
        if len(merged) <= len(accumulated):
            # Model made zero forward progress; stop safely as truncated.
            raw_out['_continuation_aborted'] = 'no_progress'
            final_reason = 'truncated'
            break
        accumulated = merged
        cont_passes += 1
        final_reason = cont_res.finish_reason
        if final_reason == 'complete':
            break

    raw_out['_continuation_passes'] = cont_passes
    return GenResult(accumulated, final_reason, total_usage, request_id, raw_out)
