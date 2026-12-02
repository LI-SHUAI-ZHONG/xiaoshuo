"""On-demand writing KB retrieval for Step 5 (draft_chapter).

Supports Option 1C (hybrid) + Two-Stage Recall over `materials_by_step/05_写正文/`:
  1. Pre-draft lightweight reference pack: retrieves 3-5 relevant writing-craft
     items from `05_写正文/` functional files (falling back to `_通用与跨步资料.jsonl`
     and profile-filtered `SourceDesk` so nothing is missed). Optional reference only,
     no usage receipts required.
  2. Mid-draft on-demand lookup: if the writer emits `{"kb_query": "...", "category": "..."}`,
     executes a bounded (max 3 rounds) two-stage search and returns readable excerpts.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from nw.step_materials_reader import retrieve_step_materials

MAX_KB_LOOKUPS = 3

WRITING_PROFILES = frozenset({
    'expression', 'anchor', 'scene', 'character', 'plot',
    'type_expression', 'prose_review', 'opening', 'knowledge',
})

CATEGORY_TO_FILE_HINT: dict[str, str] = {
    'action': '动作与肢体描写',
    'dialogue': '对白与潜台词',
    'emotion': '情绪与心理表现',
    'pacing': '句式节奏与叙述距离',
    'description': '感官与环境细节',
}

CATEGORY_HINTS: dict[str, str] = {
    'action': '动作 行动 肢体 停顿',
    'dialogue': '对白 话语 潜台词 语气',
    'emotion': '情绪 心理 反应 压抑',
    'pacing': '节奏 停顿 快慢 转折',
    'description': '描写 感官 环境 细节',
}

_JSON_BLOCK_RE = re.compile(r'```(?:json)?\s*(\{.*?\})\s*```', re.DOTALL)


def retrieve_writing_references(
    workspace: Path,
    query_text: str,
    *,
    category: str = '',
    limit: int = 4,
    max_chars: int = 360,
    test_mode: bool = False,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Return concise, optional writing-craft excerpts via purified two-stage recall."""
    cat = (category or '').strip().lower()
    hint = CATEGORY_HINTS.get(cat, '')
    file_hint = CATEGORY_TO_FILE_HINT.get(cat, '')
    combined = f'{query_text} {hint}'.strip()
    if not combined:
        return []
    return retrieve_step_materials(
        workspace,
        'draft_chapter',
        combined,
        functional_hint=file_hint,
        limit=limit,
        max_chars=max_chars,
        test_mode=test_mode,
        purify=True,
        genre_ids=genre_ids,
        combo_profile=combo_profile,
    )


def pre_draft_reference_pack(
    workspace: Path,
    scene_body: dict[str, Any],
    *,
    limit: int = 2,
    test_mode: bool = False,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Build a lean, purified universal craft reference pack from `资料库.txt`."""
    terms = ' '.join(
        str(scene_body.get(k) or '').strip()
        for k in ('title', 'goal', 'conflict', 'choice', 'core_event')
        if scene_body.get(k)
    )
    return retrieve_writing_references(
        workspace,
        terms,
        limit=limit,
        test_mode=test_mode,
        genre_ids=genre_ids,
        combo_profile=combo_profile,
    )


def parse_kb_query(model_text: str) -> dict[str, str] | None:
    """Detect whether the writer model issued an on-demand KB lookup request."""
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
        src = item.get('source_file') or item.get('profile') or ''
        tag = f'【{item["key"]} · {src}】' if src else f'【{item["key"]}】'
        lines.append(f'{idx}. {tag}{item["excerpt"]}')
    lines.append('\n如仍需查阅可继续发 {"kb_query": "..."}，否则请直接输出本章完整小说正文。')
    return '\n'.join(lines)
