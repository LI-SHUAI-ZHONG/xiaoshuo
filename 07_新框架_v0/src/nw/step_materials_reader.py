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
from functools import lru_cache
from pathlib import Path
import re
from threading import Lock
from typing import Any

from nw.materials.step_organizer import (
    GENERAL_POOL_NAME,
    MANIFEST_NAME,
    RECONCILIATION_NAME,
    blocked_profiles_from_rules,
    load_rules,
    material_input_stamp,
    organize_workspace_materials,
)
from nw.selection import _keywords
from nw.task_models import content_sha256

_build_lock = Lock()


def _current(root: Path, workspace: Path, rules: dict) -> bool:
    try:
        report = json.loads((root / RECONCILIATION_NAME).read_text(encoding='utf-8'))
        if (report['policy'] != rules['policy'] or report['rules_sha256'] != content_sha256(rules)
                or report.get('material_inputs') != material_input_stamp(workspace)
                or not report['zero_loss_verified'] or not report['purity_audit']['all_passed']
                or not (root / GENERAL_POOL_NAME).is_file()):
            return False
        for step in rules['steps']:
            directory = root / step['dir_name']
            manifest = json.loads((directory / MANIFEST_NAME).read_text(encoding='utf-8'))
            if (manifest.get('step_id') != step['step_id'] or manifest.get('policy') != rules['policy']
                    or manifest.get('usage_rules') != step['usage_rules']
                    or [entry['filename'] for entry in manifest['functional_files']]
                    != [entry['filename'] for entry in step['functional_files']]
                    or not all((directory / entry['filename']).is_file() for entry in step['functional_files'])):
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def ensure_step_materials(workspace: Path, *, test_mode: bool = False) -> Path | None:
    """Return the material files generated from the current rules and input catalog."""
    out_root = workspace / 'materials_by_step'
    rules = load_rules()
    with _build_lock:
        if _current(out_root, workspace, rules):
            return out_root
        if not (workspace / 'materials' / 'catalog.db').is_file():
            return None
        organize_workspace_materials(workspace, out_root, test_mode=test_mode)
        if not _current(out_root, workspace, rules):
            raise ValueError('生成的六步资料清单与当前规则不一致')
        return out_root


def read_step_manifest(workspace: Path, step_id: str, *, test_mode: bool = False) -> dict[str, Any] | None:
    rules = load_rules()
    step = next((step for step in rules['steps'] if step['step_id'] == step_id), None)
    if step is None:
        return None
    root = ensure_step_materials(workspace, test_mode=test_mode)
    return json.loads((root / step['dir_name'] / MANIFEST_NAME).read_text(encoding='utf-8')) if root else None


def step_usage_rules(step_id: str) -> list[str]:
    step = next((row for row in load_rules()['steps'] if row['step_id'] == step_id), None)
    return list(step['usage_rules']) if step else []


def step_reading_prompt(step_id: str) -> str:
    rules = step_usage_rules(step_id)
    return '\n本步资料说明\n' + '\n'.join(rules) if rules else ''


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
    rules = load_rules()
    step = next((step for step in rules['steps'] if step['step_id'] == step_id), None)
    if step is None:
        raise ValueError('未知的六步资料步骤：' + step_id)
    allowed_profiles = {profile for file in step['functional_files'] if file['filename'] not in excluded_fnames
                        for profile in file['profiles']}
    blocked = blocked_profiles_from_rules(rules)
    excluded_profiles = {profile for file in step['functional_files'] if file['filename'] in excluded_fnames
                         for profile in file['profiles']} - allowed_profiles
    known_profiles = {profile for spec in rules['steps'] for file in spec['functional_files']
                      for profile in file['profiles']}

    picked: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    manifest = read_step_manifest(workspace, step_id, test_mode=test_mode)
    root = workspace / 'materials_by_step' if manifest else None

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
                if row.get('profile') not in set(fspec['profiles']) - blocked:
                    continue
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
            if (ident in seen_ids or pr in blocked or pr in excluded_profiles
                    or pr in known_profiles and pr not in allowed_profiles):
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
    if len(picked) < limit and q_clean and root is not None and allowed_profiles and (workspace / 'materials' / 'catalog.db').is_file():
        try:
            from nw.materials.work_catalog import SourceDesk
            desk = SourceDesk(workspace, test_mode=test_mode)
            res = desk.search(q_clean, cursor=0, limit=max(limit * 2, 8), profiles=allowed_profiles - blocked)
            items = res.get('items') or []
            for row in items:
                if len(picked) >= limit:
                    break
                ident = str(row.get('id') or '')
                if (not ident or ident in seen_ids or row.get('profile') not in allowed_profiles - blocked
                        or row.get('state') not in ('design_ready', 'reference')):
                    continue
                try:
                    full = desk.read(ident)
                    excerpt = _clean_text(full.get('original_text') or row.get('meaning') or '', max_chars)
                except ValueError:
                    continue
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
        except (OSError, ValueError):
            pass

    return picked


def material_directory(workspace: Path) -> dict[str, dict]:
    root = ensure_step_materials(workspace)
    if root is None:
        return {}
    return _material_directory(root, (root / RECONCILIATION_NAME).stat().st_mtime_ns)


@lru_cache(maxsize=4)
def _material_directory(root: Path, manifest_generation: int) -> dict[str, dict]:
    rules = load_rules()
    blocked = blocked_profiles_from_rules(rules)
    entries: dict[str, dict] = {}
    for step in rules['steps']:
        for file in step['functional_files']:
            path = root / step['dir_name'] / file['filename']
            for row in _read_jsonl(path):
                if row['profile'] in blocked:
                    continue
                item = entries.setdefault(row['id'], {**row, 'files_by_step': {}})
                item['files_by_step'].setdefault(step['step_id'], []).append(file['title'])
    for row in _read_jsonl(root / GENERAL_POOL_NAME):
        if row['profile'] not in blocked:
            entries.setdefault(row['id'], {**row, 'files_by_step': {}})
    return entries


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
