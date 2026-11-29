"""On-demand writing KB retrieval for Step 5 (draft_chapter).

Supports Option 1C (hybrid):
  1. Pre-draft lightweight reference pack: retrieves 3-5 relevant writing-craft
     items (action, dialogue, emotion, pacing, description) from catalog.db /
     adjudication.db via SourceDesk as optional reference (no receipts required).
  2. Mid-draft on-demand lookup: if the writer emits `{"kb_query": "..."}`,
     executes a bounded (max 3 rounds) read-only search against SourceDesk and
     returns concise readable excerpts so the writer can organize prose freely.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

MAX_KB_LOOKUPS = 3

WRITING_PROFILES = frozenset({
    'expression', 'anchor', 'scene', 'character', 'plot',
    'type_expression', 'prose_review', 'opening', 'knowledge',
})

CATEGORY_HINTS: dict[str, str] = {
    'action': '动作 行动 肢体 停顿',
    'dialogue': '对白 话语 潜台词 语气',
    'emotion': '情绪 心理 反应 压抑',
    'pacing': '节奏 停顿 快慢 转折',
    'description': '描写 感官 环境 细节',
}

_JSON_BLOCK_RE = re.compile(r'```(?:json)?\s*(\{.*?\})\s*```', re.DOTALL)


def _clean_snippet(raw: Any, limit: int = 360) -> str:
    if isinstance(raw, dict):
        parts = []
        for k in ('definition', 'description', 'guidance', 'rule', 'method', 'example', 'text'):
            v = raw.get(k)
            if isinstance(v, str) and v.strip():
                parts.append(v.strip())
        text = '；'.join(parts) if parts else json.dumps(raw, ensure_ascii=False)
    else:
        text = str(raw or '').strip()
    text = re.sub(r'\s+', ' ', text)
    return text[:limit] + ('…' if len(text) > limit else '')


def _open_desk(workspace: Path, *, test_mode: bool = False):
    if not (workspace / 'materials' / 'catalog.db').is_file():
        return None
    try:
        from nw.materials.work_catalog import SourceDesk
        return SourceDesk(workspace, test_mode=test_mode)
    except Exception:
        return None


def retrieve_writing_references(
    workspace: Path,
    query_text: str,
    *,
    category: str = '',
    limit: int = 4,
    max_chars: int = 360,
    test_mode: bool = False,
) -> list[dict[str, str]]:
    """Return concise, optional writing-craft excerpts from the runtime KB."""
    desk = _open_desk(workspace, test_mode=test_mode)
    if desk is None:
        return []
    hint = CATEGORY_HINTS.get((category or '').strip().lower(), '')
    combined = f'{query_text} {hint}'.strip()
    if not combined:
        return []
    try:
        search_res = desk.search(combined, cursor=0)
    except Exception:
        return []
    hits = search_res.get('results') or search_res.get('items') or []
    picked: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    # Prefer writing-oriented profiles first, then fall back to any hit.
    ordered = sorted(
        hits,
        key=lambda row: (0 if row.get('profile') in WRITING_PROFILES else 1),
    )
    for row in ordered:
        if len(picked) >= limit:
            break
        ident = row.get('id')
        key = str(row.get('key') or ident or '').strip()
        if not ident or key in seen_keys:
            continue
        seen_keys.add(key)
        snippet = ''
        try:
            full = desk.read(ident)
            snippet = _clean_snippet(full.get('original_text') or full.get('function_text') or row.get('meaning'), max_chars)
        except Exception:
            snippet = _clean_snippet(row.get('meaning') or row.get('function_text') or '', max_chars)
        if not snippet:
            continue
        picked.append({
            'key': key,
            'profile': str(row.get('profile') or 'craft'),
            'excerpt': snippet,
        })
    return picked


def pre_draft_reference_pack(
    workspace: Path,
    scene_body: dict[str, Any],
    *,
    limit: int = 4,
    test_mode: bool = False,
) -> list[dict[str, str]]:
    """Build a lightweight optional reference pack from the chapter/scene card."""
    terms = ' '.join(
        str(scene_body.get(k) or '').strip()
        for k in ('title', 'goal', 'conflict', 'choice', 'core_event')
        if scene_body.get(k)
    )
    return retrieve_writing_references(workspace, terms, limit=limit, test_mode=test_mode)


def parse_kb_query(model_text: str) -> dict[str, str] | None:
    """Detect whether the writer model issued an on-demand KB lookup request.

    Only triggers when the entire reply is a short JSON lookup object (not prose
    that merely mentions JSON).
    """
    stripped = (model_text or '').strip()
    if not stripped or len(stripped) > 600:
        return None
    candidate = stripped
    m = _JSON_BLOCK_RE.fullmatch(stripped)
    if m:
        candidate = m.group(1).strip()
    if not (candidate.startswith('{') and candidate.endswith('}')):
        return None
    try:
        parsed = json.loads(candidate)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    q = str(parsed.get('kb_query') or '').strip()
    if not q:
        return None
    return {
        'kb_query': q,
        'category': str(parsed.get('category') or '').strip(),
    }


def format_kb_lookup_reply(query: str, items: list[dict[str, str]]) -> str:
    if not items:
        return (
            f'资料库未检出与「{query}」直接相关的条目。'
            '请直接依据章节卡、人物卡和世界卡自行组织叙事，输出本章完整正文。'
        )
    lines = [f'以下是资料库中与「{query}」相关的参考条目（自由取用，不强制引用，无需交回执）：']
    for idx, item in enumerate(items, 1):
        lines.append(f'{idx}. 【{item["key"]}】{item["excerpt"]}')
    lines.append('\n如仍需查阅可继续发 {"kb_query": "..."}，否则请直接输出本章完整小说正文。')
    return '\n'.join(lines)
