"""Two-stage recall reader over `materials_by_step/` with zero-omission fallback.

Stage 1 (Precision): Searches the current step's functional `.jsonl` files listed
in `<step_dir>/步骤读取清单.json`.
Stage 2 (Anti-omission fallback): If Stage 1 yields fewer than `limit` hits,
automatically falls back to `materials_by_step/_通用与跨步资料.jsonl` and (when
present) `SourceDesk` filtered by step profiles so ambiguous/cross-step items
are never missed.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from nw.materials.step_organizer import (
    DEFAULT_BLOCKED_PROFILES,
    GENERAL_POOL_NAME,
    MANIFEST_NAME,
    RECONCILIATION_NAME,
    load_rules,
    organize_workspace_materials,
)
from nw.selection import _keywords

STEP_DIR_BY_ID: dict[str, str] = {
    'book_outline': '01_定方向写书纲',
    'story_cards': '02_建世界卡和人物卡',
    'volume_outline': '03_写卷纲',
    'chapter_card': '04_写章节卡',
    'draft_chapter': '05_写正文',
    'review_and_update': '06_审稿与更新',
}

STEP_PROFILES: dict[str, frozenset[str]] = {
    'book_outline': frozenset({'type_identity', 'type_combination', 'type_link', 'brief', 'plot', 'opening', 'promise_process', 'type_expression'}),
    'story_cards': frozenset({'world', 'character', 'static_relation', 'static_binding', 'character_editor'}),
    'volume_outline': frozenset({'plot', 'promise_process', 'continuity', 'type_transition'}),
    'chapter_card': frozenset({'plot', 'scene', 'opening', 'knowledge', 'pov_process', 'timeline_process', 'promise_process', 'preflight_process', 'continuity', 'character'}),
    'draft_chapter': frozenset({'anchor', 'expression', 'type_expression', 'scene', 'character', 'prose_review', 'preflight'}),
    'review_and_update': frozenset({'editor', 'character_editor', 'prose_review', 'scope_review', 'continuity', 'pov_process', 'knowledge', 'dynamic_relation', 'dynamic_binding', 'type_transition', 'preflight', 'preflight_process'}),
}


def ensure_step_materials(workspace: Path, *, test_mode: bool = False) -> Path | None:
    """Return `workspace/materials_by_step` (auto-building it once from catalog.db if needed)."""
    out_root = workspace / 'materials_by_step'
    if (out_root / RECONCILIATION_NAME).is_file():
        return out_root
    if (workspace / 'materials' / 'catalog.db').is_file():
        try:
            organize_workspace_materials(workspace, out_root, test_mode=test_mode)
            return out_root
        except Exception:
            return None
    return out_root if out_root.is_dir() else None


def read_step_manifest(workspace: Path, step_id: str, *, test_mode: bool = False) -> dict[str, Any] | None:
    root = ensure_step_materials(workspace, test_mode=test_mode)
    if root is None:
        return None
    dir_name = STEP_DIR_BY_ID.get(step_id)
    if not dir_name:
        return None
    mpath = root / dir_name / MANIFEST_NAME
    if not mpath.is_file():
        return None
    return json.loads(mpath.read_text(encoding='utf-8'))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except ValueError:
            continue
    return rows


def _score_row(row: dict[str, Any], q_fold: str, words: set[str], *, boost: int = 0) -> int:
    key = str(row.get('key') or '')
    excerpt = str(row.get('excerpt') or row.get('meaning') or '')
    score = boost
    if q_fold and q_fold in key.casefold():
        score += 50
    elif q_fold and len(q_fold) <= 40 and q_fold in excerpt.casefold():
        score += 20
    if words:
        score += len(words & _keywords([key])) * 8
        score += len(words & _keywords([excerpt])) * 3
    return score


def _clean_text(text: str, max_chars: int = 360) -> str:
    cleaned = re.sub(r'\s+', ' ', str(text or '')).strip()
    return cleaned[:max_chars] + ('…' if len(cleaned) > max_chars else '')


def retrieve_step_materials(
    workspace: Path,
    step_id: str,
    query_text: str,
    *,
    functional_hint: str = '',
    exclude_filenames: set[str] | frozenset[str] | tuple[str, ...] = (),
    limit: int = 4,
    max_chars: int = 360,
    test_mode: bool = False,
) -> list[dict[str, str]]:
    """Two-stage recall: Step functional files -> General fallback pool -> SourceDesk."""
    q_clean = str(query_text or '').strip()
    q_fold = q_clean.casefold()
    words = _keywords([q_clean, functional_hint]) if (q_clean or functional_hint) else set()
    hint_fold = (functional_hint or '').strip().casefold()
    excluded_fnames = set(exclude_filenames or ())

    picked: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    root = ensure_step_materials(workspace, test_mode=test_mode)
    manifest = read_step_manifest(workspace, step_id, test_mode=test_mode) if root else None

    # ── Stage 1: Current step's functional files (respecting retrieval_order) ──
    if root is not None and manifest is not None:
        step_dir = root / manifest['dir_name']
        scored: list[tuple[int, int, str, str, dict[str, Any]]] = []
        ordered_files = sorted(
            manifest.get('functional_files') or [],
            key=lambda f: int(f.get('retrieval_order', 99)),
        )
        for fspec in ordered_files:
            fname = fspec['filename']
            if fname in excluded_fnames:
                continue
            ftitle = str(fspec.get('title') or fname)
            r_order = int(fspec.get('retrieval_order', 99))
            hint_boost = 15 if (hint_fold and (hint_fold in fname.casefold() or hint_fold in ftitle.casefold())) else 0
            for row in _read_jsonl(step_dir / fname):
                sc = _score_row(row, q_fold, words, boost=hint_boost)
                if sc > 0 or (not q_clean and hint_boost > 0):
                    scored.append((-sc, r_order, str(row.get('id') or row.get('key') or ''), ftitle, row))
        scored.sort(key=lambda item: (item[0], item[1], item[2]))
        for _, _, ident, ftitle, row in scored:
            if len(picked) >= limit:
                break
            key = str(row.get('key') or ident).strip()
            if not key or ident in seen_ids:
                continue
            excerpt = _clean_text(row.get('excerpt') or '', max_chars)
            if not excerpt:
                continue
            seen_ids.add(ident)
            picked.append({
                'id': ident,
                'key': key,
                'profile': str(row.get('profile') or ''),
                'source_file': f'{manifest["dir_name"]}/{ftitle}',
                'stage': 'step_functional',
                'excerpt': excerpt,
            })

    # ── Stage 2A: General cross-step fallback pool (anti-omission, never leaks blocked profiles) ──
    if len(picked) < limit and root is not None:
        pool_path = root / GENERAL_POOL_NAME
        scored_pool: list[tuple[int, str, dict[str, Any]]] = []
        for row in _read_jsonl(pool_path):
            ident = str(row.get('id') or row.get('key') or '')
            pr = str(row.get('profile') or '')
            if ident in seen_ids or pr in DEFAULT_BLOCKED_PROFILES:
                continue
            sc = _score_row(row, q_fold, words)
            if sc > 0:
                scored_pool.append((-sc, ident, row))
        scored_pool.sort(key=lambda item: (item[0], item[1]))
        for _, ident, row in scored_pool:
            if len(picked) >= limit:
                break
            excerpt = _clean_text(row.get('excerpt') or '', max_chars)
            if not excerpt:
                continue
            seen_ids.add(ident)
            picked.append({
                'id': ident,
                'key': str(row.get('key') or ident),
                'profile': str(row.get('profile') or ''),
                'source_file': GENERAL_POOL_NAME,
                'stage': 'general_fallback',
                'excerpt': excerpt,
            })

    # ── Stage 2B: Direct SourceDesk fallback with step profile filtering ──
    if len(picked) < limit and q_clean and (workspace / 'materials' / 'catalog.db').is_file():
        try:
            from nw.materials.work_catalog import SourceDesk
            desk = SourceDesk(workspace, test_mode=test_mode)
            profiles = set(STEP_PROFILES.get(step_id, ())) or None
            res = desk.search(q_clean, cursor=0, limit=max(limit * 2, 8), profiles=profiles)
            items = res.get('items') or []
            if len(items) < limit and profiles is not None:
                broad = desk.search(q_clean, cursor=0, limit=max(limit * 2, 8))
                items = [*items, *(broad.get('items') or [])]
            for row in items:
                if len(picked) >= limit:
                    break
                ident = str(row.get('id') or '')
                if not ident or ident in seen_ids:
                    continue
                try:
                    full = desk.read(ident)
                    excerpt = _clean_text(full.get('original_text') or row.get('meaning') or '', max_chars)
                except Exception:
                    excerpt = _clean_text(row.get('meaning') or row.get('function_text') or '', max_chars)
                if not excerpt:
                    continue
                seen_ids.add(ident)
                picked.append({
                    'id': ident,
                    'key': str(row.get('key') or ident),
                    'profile': str(row.get('profile') or ''),
                    'source_file': 'catalog.db',
                    'stage': 'desk_fallback',
                    'excerpt': excerpt,
                })
        except Exception:
            pass

    return picked


def step_reading_summary(workspace: Path, step_id: str, *, test_mode: bool = False) -> list[dict[str, Any]]:
    """Return the readable list of functional files available to this step."""
    manifest = read_step_manifest(workspace, step_id, test_mode=test_mode)
    if manifest:
        return [
            {'filename': f['filename'], 'title': f['title'], 'description': f['description'], 'item_count': f['item_count']}
            for f in manifest.get('functional_files') or []
        ]
    try:
        rules = load_rules()
        step = next((s for s in rules['steps'] if s['step_id'] == step_id), None)
        if step:
            return [
                {'filename': f['filename'], 'title': f['title'], 'description': f['description'], 'item_count': 0}
                for f in step.get('functional_files') or []
            ]
    except Exception:
        pass
    return []
