"""Organize runtime materials (catalog.db + adjudication.db) into 6-step × functional files.

Design guarantees:
  1. Zero loss: original catalog.db / adjudication.db are read-only; every indexed
     row is accounted for in either one or more step/functional files, the shared
     `_通用与跨步资料.jsonl` fallback pool, or `_未启用_待核查/待核查条目.jsonl`.
  2. Multi-assignment: cross-step items (e.g. POV / knowledge boundaries, dialogue
     with subtext) may appear in every step/functional file where they apply.
  3. Ambiguity safety: items that do not clearly match any functional bucket are
     never forced into the wrong step — they go into `_通用与跨步资料.jsonl` and
     are automatically searched by the two-stage recall reader.
  4. Full reconciliation: writes `分类对账单.json` and per-step `步骤读取清单.json`.
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

from nw.task_models import content_sha256

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[3] / 'step_material_rules.json'
GENERAL_POOL_NAME = '_通用与跨步资料.jsonl'
UNENABLED_DIR = '_未启用_待核查'
UNENABLED_FILE = '待核查条目.jsonl'
MANIFEST_NAME = '步骤读取清单.json'
RECONCILIATION_NAME = '分类对账单.json'

_UNENABLED_STATES = frozenset({'quarantined', 'missing', 'suspended', 'blocked'})
DEFAULT_BLOCKED_PROFILES = frozenset({
    'material_selection', 'material_conversion', 'usage_process',
    'metadata', 'upgrade_review', 'legacy', 'example',
})
DEFAULT_WRITING_CONVERSION_ALLOWLIST = (
    '127.8_', '127.9_', '127.10_', '127.11_',
    '127.12_', '127.13_', '127.14_', '127.15_', '127.17_',
)
_WRITING_CONVERSION_FILE_ROUTING: dict[str, tuple[str, ...]] = {
    '动作与肢体描写.jsonl': ('127.8_', '127.10_', '127.15_'),
    '对白与潜台词.jsonl': ('127.9_',),
    '感官与环境细节.jsonl': ('127.11_',),
    '句式节奏与叙述距离.jsonl': ('127.12_', '127.13_', '127.14_', '127.15_', '127.17_'),
}
_STORY_CARDS_BLOCKED_KEYS = ('黄金三章', '123.4_', '终章', '112.5_', '112.7_', '112.8_', '112.9_', '112.10_')
_CHAR_RELATION_HINTS = (
    '人物', '主角', '配角', '反派', '角色', '关系', '信任', '不对称', '权力',
    '势力', '阵营', '情感', '债务', '立场', '师徒', '亲情', '爱情', '友情',
    '宿敌', '背叛', '盟友', '对手', '家族', '人际', '社交',
)
_RELATION_FACTION_KEY_PREFIXES = (
    '5.', '板块5 ', '22.', '板块22 ', '33.', '板块33 ', '86.', '板块86 ',
    '121.11_', '147_', '板块147 ', '150_', '板块150 ', '153_', '板块153 ',
)
_RELATION_FACTION_PHRASE_HINTS = (
    '非对称', '势力互动', '势力间张力', '权力结构', '阶层划分', '情感债务',
    '对立关系', '人性博弈', '距离-亲密', '立场与关系', '社会关系', '亲缘关系',
)
_META_STRUCTURE_RELATION_EXCLUDES = (
    '完读率', '黄金三章', '收尾设计', '终章', '三幕结构', '开篇吸引力', '合上书体验', '闭环结构',
)
_CHAPTER_CHAR_DIST_KEYS = (
    '121.4_配角的登场时机', '121.5_配角的退场方式', '121.10_配角支线与主线交汇',
    '121.15_配角的工具化风险', '121.25_配角死亡', '144', '板块144',
)
_CHAPTER_CHAR_DIST_HINTS = ('出场时机', '退场方式', '角色分布', '登场时机')
_STRUCTURE_TYPE_EXPR_PREFIXES = ('STRUCTURE_', 'NARRATIVE_STRUCTURE_')
_DIALOGUE_CHAR_KEY_PREFIXES = ('2.2_', '7.2_', '121.8_配角对话', '121.12_配角与配角的对话', '121.23_', '146_', '板块146 ')
_DIALOGUE_CHAR_EXCLUDES = ('1.4_', '121.11_', '121.8_配角对主角', '121.9_', '121.12_配角的情感', '121.25_')
_DIALOGUE_CHAR_HINTS = ('对话', '对白', '嗓音', '说话', '口吻', '语气', '言语', '潜台词', '语言特征')
_DIALOGUE_EXPR_KEY_PREFIXES = ('板块56', '板块57', '156.1_')
_ACTION_CHAR_KEY_PREFIXES = ('2.3_', '7.4_', '121.23_', '板块83', '板块84', '板块85', '板块86', '146_', '板块146 ', '152_', '板块152 ')
_ACTION_CHAR_HINTS = ('动作', '肢体', '身体反应', '行为特征', '手部', '姿态', '交互')
_ACTION_EXCLUDED_KEYS = ('板块88 ', '115.', '119.7_', '板块54 ', '板块57 ', '板块150 ')
_EMOTION_EXCLUDED_KEYS = ('121.', '110.', '5.3_', '5.5_', '5.8_', '156.3_', '板块56 ', '板块153 ')
_PACING_EXPR_KEY_PREFIXES = ('板块49', '板块50', '板块51', '板块53', '板块54', '板块55', '板块100')
_PACING_EXCLUDED_KEYS = ('114.', '124.', '板块57 ', '板块91 ', '板块95 ')
_SENSORY_EXPR_KEY_PREFIXES = ('板块52', '板块60', '110.', '板块110', '115.', '板块115', '148_', '板块148', '156.4_')
_SENSORY_EXCLUDED_KEYS = ('119.7_', '板块53 ', '板块59 ')


def blocked_profiles_from_rules(rules: dict[str, Any]) -> frozenset[str]:
    cfg = (rules.get('legacy_process_profiles') or {}).get('profiles')
    if isinstance(cfg, list) and cfg:
        return frozenset(str(p).strip() for p in cfg if str(p).strip())
    return DEFAULT_BLOCKED_PROFILES


def writing_conversion_allowlist_from_rules(rules: dict[str, Any]) -> tuple[str, ...]:
    cfg = (rules.get('legacy_process_profiles') or {}).get('writing_conversion_allowlist')
    if isinstance(cfg, list) and cfg:
        return tuple(str(p).strip() for p in cfg if str(p).strip())
    return DEFAULT_WRITING_CONVERSION_ALLOWLIST


def is_allowed_writing_conversion(
    step_id: str,
    profile: str,
    key: str,
    allowlist: tuple[str, ...] = DEFAULT_WRITING_CONVERSION_ALLOWLIST,
) -> bool:
    return (
        step_id == 'draft_chapter'
        and profile == 'material_conversion'
        and bool(key)
        and any(key.startswith(pfx) for pfx in allowlist)
    )


def load_rules(rules_path: Path | None = None) -> dict[str, Any]:
    path = rules_path or DEFAULT_RULES_PATH
    if not path.is_file():
        raise FileNotFoundError(f'Material rules file not found: {path}')
    return json.loads(path.read_text(encoding='utf-8'))


def material_input_stamp(workspace: Path) -> dict[str, list[int]]:
    folder = workspace / 'materials'
    stamp = {}
    for name in ('catalog.db', 'adjudication.db', 'active_source_set.json'):
        path = folder / name
        if path.is_file():
            info = path.stat()
            stamp[name] = [info.st_size, info.st_mtime_ns]
    return stamp


def reference_snapshot_matches(workspace: Path) -> bool:
    """Check the source inputs of an archived classification ledger."""
    from nw.materials.adjudication import _fingerprint
    from nw.materials.catalog import _connect

    path = workspace / 'materials' / 'adjudication.db'
    if not path.is_file():
        return False
    with closing(_connect(workspace, write=False)) as catalog, closing(
            sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as snapshot:
        actual = dict(snapshot.execute("SELECT key,value FROM metadata WHERE key != 'summary'"))
        expected = _fingerprint(catalog, workspace)
    return all(key in actual and json.loads(actual[key]) == value
               for key, value in expected.items() if key != 'code_sha256')


def _clean_excerpt(raw: Any, limit: int = 800) -> str:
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


def classify_item(row: dict[str, Any], rules: dict[str, Any]) -> tuple[list[tuple[str, str, str]], str]:
    """Return `(assignments, status)` for one SourceDesk row.

    Each assignment is `(dir_name, filename, basis)`.
    `status` is one of `'assigned'`, `'general_pool'`, `'unenabled'`.
    """
    overrides = rules.get('overrides') or {}
    ident = str(row.get('id') or '')
    if ident in set(overrides.get('exclude_ids') or ()):
        return [], 'unenabled'

    state = str(row.get('state') or '').strip().lower()
    if state in _UNENABLED_STATES:
        return [], 'unenabled'

    key = str(row.get('key') or '')
    meaning = str(row.get('meaning') or '')
    func_text = str(row.get('function_text') or '')
    profile = str(row.get('profile') or '').strip()
    searchable = f'{key} {meaning} {func_text}'.casefold()

    if not key.strip() and not meaning.strip() and not func_text.strip():
        return [], 'unenabled'

    if ident in (overrides.get('by_id') or {}):
        manual = overrides['by_id'][ident]
        return [(str(pair[0]), str(pair[1]), 'manual_override') for pair in manual], 'assigned'

    blocked = blocked_profiles_from_rules(rules)
    conv_allow = writing_conversion_allowlist_from_rules(rules)
    is_promoted_conv = (
        profile == 'material_conversion'
        and any(key.startswith(pfx) for pfx in conv_allow)
    )
    if profile in blocked and not is_promoted_conv:
        return [], 'general_pool'

    assignments: list[tuple[str, str, str]] = []
    seen_targets: set[tuple[str, str]] = set()

    for step in rules.get('steps') or []:
        step_id = str(step.get('step_id') or '')
        dir_name = step['dir_name']
        for fspec in step.get('functional_files') or []:
            fname = fspec['filename']
            target = (dir_name, fname)
            if target in seen_targets:
                continue
            allowed_profiles = set(fspec.get('profiles') or ())
            if profile not in allowed_profiles:
                continue
            if profile in blocked:
                if not is_allowed_writing_conversion(step_id, profile, key, conv_allow):
                    continue
                routed_prefixes = _WRITING_CONVERSION_FILE_ROUTING.get(fname, ())
                if not routed_prefixes or not any(key.startswith(pfx) for pfx in routed_prefixes):
                    continue
                assignments.append((dir_name, fname, 'profile:material_conversion+writing_allowlist'))
                seen_targets.add(target)
                continue
            kw_hits = [kw for kw in (fspec.get('keywords') or ()) if kw.casefold() in searchable]

            # Scoped precision rules within allowed profiles:
            if step_id == 'story_cards' and any(tok in key for tok in _STORY_CARDS_BLOCKED_KEYS):
                continue
            if (
                step_id == 'book_outline'
                and fname == '主线结构与开篇承诺.jsonl'
                and profile == 'type_expression'
                and not any(key.startswith(pfx) for pfx in _STRUCTURE_TYPE_EXPR_PREFIXES)
            ):
                continue
            if step_id == 'story_cards' and fname == '人物非对称关系与势力.jsonl':
                if profile == 'static_relation':
                    if any(ex in key for ex in _META_STRUCTURE_RELATION_EXCLUDES):
                        continue
                    if not any(h in searchable for h in _CHAR_RELATION_HINTS):
                        continue
                elif profile in ('character', 'world'):
                    if not (
                        any(key.startswith(pfx) for pfx in _RELATION_FACTION_KEY_PREFIXES)
                        or any(h in searchable for h in _RELATION_FACTION_PHRASE_HINTS)
                    ):
                        continue
            if (
                step_id == 'chapter_card'
                and fname == '伏笔埋设与回收.jsonl'
                and key.startswith(('123.4_', '123.2_', '123.8_', '123.17_'))
            ):
                continue
            if (
                step_id == 'chapter_card'
                and fname == '章节推进与转折.jsonl'
                and profile == 'character'
                and not (
                    any(key.startswith(pfx) for pfx in _CHAPTER_CHAR_DIST_KEYS)
                    or any(h in searchable for h in _CHAPTER_CHAR_DIST_HINTS)
                )
            ):
                continue
            if step_id == 'draft_chapter':
                if fname == '对白与潜台词.jsonl':
                    if any(key.startswith(ex) for ex in _DIALOGUE_CHAR_EXCLUDES):
                        continue
                    if profile == 'character' and not (
                        any(key.startswith(pfx) for pfx in _DIALOGUE_CHAR_KEY_PREFIXES)
                        or any(h in searchable for h in _DIALOGUE_CHAR_HINTS)
                    ):
                        continue
                    if profile == 'expression' and not (
                        kw_hits or any(key.startswith(pfx) for pfx in _DIALOGUE_EXPR_KEY_PREFIXES)
                    ):
                        continue
                elif fname == '动作与肢体描写.jsonl':
                    if any(key.startswith(ex) for ex in _ACTION_EXCLUDED_KEYS):
                        continue
                    if profile == 'character' and not (
                        any(key.startswith(pfx) for pfx in _ACTION_CHAR_KEY_PREFIXES)
                        or any(h in searchable for h in _ACTION_CHAR_HINTS)
                    ):
                        continue
                elif fname == '情绪与心理表现.jsonl':
                    if any(key.startswith(ex) for ex in _EMOTION_EXCLUDED_KEYS):
                        continue
                    if profile == 'scene':
                        if not key.startswith('119.5_'):
                            continue
                        kw_hits = kw_hits or ['共情']
                elif fname == '句式节奏与叙述距离.jsonl':
                    if any(key.startswith(ex) for ex in _PACING_EXCLUDED_KEYS):
                        continue
                    if profile == 'scene':
                        if not key.startswith('119.7_'):
                            continue
                        kw_hits = kw_hits or ['叙述距离']
                    if profile == 'expression' and any(key.startswith(pfx) for pfx in _PACING_EXPR_KEY_PREFIXES):
                        kw_hits = kw_hits or ['句式节奏']
                elif fname == '感官与环境细节.jsonl':
                    if any(key.startswith(ex) for ex in _SENSORY_EXCLUDED_KEYS):
                        continue
                    if profile == 'expression' and any(key.startswith(pfx) for pfx in _SENSORY_EXPR_KEY_PREFIXES):
                        kw_hits = kw_hits or ['感官镜头']

            # Strict whitelist match: profile MUST be declared for this functional file.
            # Note: Step 5 dialogue/action/relation buckets already enforce scoped precision above.
            scoped_exact = (
                (step_id == 'story_cards' and fname == '人物非对称关系与势力.jsonl' and profile in ('character', 'world'))
                or (step_id == 'draft_chapter' and fname == '对白与潜台词.jsonl')
                or (step_id == 'draft_chapter' and fname == '动作与肢体描写.jsonl' and profile == 'character')
            )
            if kw_hits or scoped_exact or len(allowed_profiles) <= 2 or (step_id == 'book_outline' and profile == 'type_expression'):
                basis = f'profile:{profile}' + (f'+kw:{",".join(kw_hits[:2])}' if kw_hits else '')
                assignments.append((dir_name, fname, basis))
                seen_targets.add(target)

    if assignments:
        return assignments, 'assigned'
    return [], 'general_pool'


def organize_workspace_materials(
    workspace: Path,
    output_dir: Path | None = None,
    *,
    rules_path: Path | None = None,
    include_full_excerpt: bool = False,
    test_mode: bool = False,
    rows_override: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build `materials_by_step/` from `SourceDesk` (or `rows_override` in tests).

    Returns the reconciliation report dict (also written to `分类对账单.json`).
    """
    rules = load_rules(rules_path)
    inputs = material_input_stamp(workspace)
    out_root = output_dir or (workspace / 'materials_by_step')
    out_root.mkdir(parents=True, exist_ok=True)

    desk = None
    if rows_override is not None:
        rows = list(rows_override)
    else:
        try:
            from nw.materials.work_catalog import SourceDesk
            desk = SourceDesk(workspace, test_mode=test_mode)
            rows = list(desk.rows)
        except ValueError as exc:
            if 'STALE_MATERIAL' not in str(exc):
                raise
            # The six-step engine uses this as a source classification snapshot.
            # SourceDesk keeps its current-code requirement for execution contracts.
            if not reference_snapshot_matches(workspace):
                raise ValueError('旧资料索引与当前 GitHub 原件不一致，无法构建六步资料') from exc
            adj_path = workspace / 'materials' / 'adjudication.db'
            with closing(sqlite3.connect(adj_path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
                db.row_factory = sqlite3.Row
                rows = [dict(row) for row in db.execute('''
                    SELECT p.id,p.key,p.profile,p.state,p.sha256,p.file_sha256,p.path,
                           json_extract(c.payload_json,'$.meaning') AS meaning,
                           json_extract(c.payload_json,'$.contract.guidance') AS function_text
                    FROM positions p JOIN contracts c ON c.owner_id=p.owner_id
                    WHERE p.id=p.owner_id ORDER BY p.path,p.key,p.id
                ''')]
            from nw.materials.work_knowledge import work_knowledge_only
            rows = [row for row in rows if not work_knowledge_only(row['key'])]

    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for step in rules['steps']:
        step_dir = out_root / step['dir_name']
        step_dir.mkdir(parents=True, exist_ok=True)
        for fspec in step['functional_files']:
            buckets[(step['dir_name'], fspec['filename'])] = []

    general_pool: list[dict[str, Any]] = []
    unenabled_pool: list[dict[str, Any]] = []
    assigned_unique_ids: set[str] = set()
    multi_assigned_count = 0
    profile_counts: Counter[str] = Counter()

    for row in rows:
        ident = str(row.get('id') or '')
        profile = str(row.get('profile') or 'unknown')
        profile_counts[profile] += 1
        assignments, status = classify_item(row, rules)

        excerpt = ''
        if include_full_excerpt and desk is not None and status != 'unenabled':
            try:
                full = desk.read(ident)
                excerpt = _clean_excerpt(full.get('original_text') or full.get('function_text') or row.get('meaning'))
            except Exception:
                excerpt = _clean_excerpt(row.get('meaning') or row.get('function_text'))
        else:
            excerpt = _clean_excerpt(row.get('excerpt') or row.get('meaning') or row.get('function_text'))

        record = {
            'id': ident,
            'key': str(row.get('key') or ''),
            'profile': profile,
            'state': str(row.get('state') or ''),
            'sha256': str(row.get('sha256') or ''),
            'path': str(row.get('path') or ''),
            'excerpt': excerpt,
        }

        if status == 'unenabled':
            unenabled_pool.append({**record, 'reason': 'state_or_empty_or_excluded'})
        elif status == 'general_pool':
            general_pool.append({**record, 'basis': 'ambiguous_or_cross_step_fallback'})
        else:
            assigned_unique_ids.add(ident)
            if len(assignments) > 1:
                multi_assigned_count += 1
            for dir_name, fname, basis in assignments:
                if (dir_name, fname) in buckets:
                    buckets[(dir_name, fname)].append({**record, 'basis': basis})

    # Write per-step functional files & per-step 步骤读取清单.json
    step_reports: list[dict[str, Any]] = []
    for step in rules['steps']:
        dir_name = step['dir_name']
        step_dir = out_root / dir_name
        file_entries: list[dict[str, Any]] = []
        for idx, fspec in enumerate(step['functional_files'], 1):
            fname = fspec['filename']
            items = buckets[(dir_name, fname)]
            fpath = step_dir / fname
            fpath.write_text(
                '\n'.join(json.dumps(it, ensure_ascii=False) for it in items) + ('\n' if items else ''),
                encoding='utf-8',
            )
            file_entries.append({
                'retrieval_order': int(fspec.get('retrieval_order', idx)),
                'filename': fname,
                'title': fspec['title'],
                'when_to_read': fspec.get('when_to_read', ''),
                'description': fspec['description'],
                'profiles': fspec.get('profiles', []),
                'keywords': fspec.get('keywords', []),
                'item_count': len(items),
            })
        file_entries.sort(key=lambda item: item['retrieval_order'])

        manifest = {
            'schema_version': rules.get('schema_version', 2),
            'policy': rules['policy'],
            'step_id': step['step_id'],
            'step_order': step.get('step_order'),
            'dir_name': dir_name,
            'title': step['title'],
            'execution': step.get('execution', {}),
            'craft_specs_binding': step.get('craft_specs_binding', {}),
            'card_binding': step.get('card_binding', {}),
            'timing_and_scope_gates': step.get('timing_and_scope_gates', []),
            'usage_policy': step['usage_policy'],
            'usage_rules': step.get('usage_rules', []),
            'global_retrieval_rules': rules.get('global_retrieval_rules', []),
            'fallback_pool': f'../{GENERAL_POOL_NAME}',
            'functional_files': file_entries,
        }
        (step_dir / MANIFEST_NAME).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        step_reports.append({
            'step_id': step['step_id'],
            'dir_name': dir_name,
            'title': step['title'],
            'files': [{k: v for k, v in fe.items() if k in ('filename', 'title', 'item_count')} for fe in file_entries],
        })

    # Write general fallback pool & unenabled archive
    (out_root / GENERAL_POOL_NAME).write_text(
        '\n'.join(json.dumps(it, ensure_ascii=False) for it in general_pool) + ('\n' if general_pool else ''),
        encoding='utf-8',
    )
    unenabled_dir = out_root / UNENABLED_DIR
    unenabled_dir.mkdir(parents=True, exist_ok=True)
    (unenabled_dir / UNENABLED_FILE).write_text(
        '\n'.join(json.dumps(it, ensure_ascii=False) for it in unenabled_pool) + ('\n' if unenabled_pool else ''),
        encoding='utf-8',
    )

    purity = audit_step_materials(out_root, rules)
    if material_input_stamp(workspace) != inputs:
        raise ValueError('资料目录在生成六步清单时发生变化，请重试')
    accounted = len(assigned_unique_ids) + len(general_pool) + len(unenabled_pool)
    report = {
        'schema_version': 1,
        'policy': rules['policy'],
        'rules_sha256': content_sha256(rules),
        'material_inputs': inputs,
        'total_source_rows': len(rows),
        'assigned_unique_rows': len(assigned_unique_ids),
        'multi_assigned_rows': multi_assigned_count,
        'general_pool_rows': len(general_pool),
        'unenabled_rows': len(unenabled_pool),
        'zero_loss_verified': accounted == len(rows),
        'purity_audit': purity,
        'profile_distribution': dict(profile_counts.most_common()),
        'steps': step_reports,
    }
    (out_root / RECONCILIATION_NAME).write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    return report


def audit_step_materials(out_root: Path, rules: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verify every step file against its declared profile whitelist and phase boundaries."""
    cfg = rules or load_rules()
    blocked = blocked_profiles_from_rules(cfg)
    conv_allow = writing_conversion_allowlist_from_rules(cfg)
    stray_profile_count = 0
    legacy_meta_leak_count = 0
    phase_leak_count = 0
    issues: list[str] = []

    for step in cfg.get('steps') or []:
        sid = str(step.get('step_id') or '')
        sdir = out_root / step['dir_name']
        for fspec in step.get('functional_files') or []:
            fname = fspec['filename']
            allowed = set(fspec.get('profiles') or ())
            fpath = sdir / fname
            if not fpath.is_file():
                continue
            for line in fpath.read_text(encoding='utf-8').splitlines():
                if not line.strip():
                    continue
                d = json.loads(line)
                pr = str(d.get('profile') or '')
                key = str(d.get('key') or '')
                if pr in blocked and not is_allowed_writing_conversion(sid, pr, key, conv_allow):
                    legacy_meta_leak_count += 1
                    if len(issues) < 10:
                        issues.append(f'legacy_meta_leak:{sid}/{fname}:{pr}:{key[:32]}')
                if pr not in allowed:
                    stray_profile_count += 1
                    if len(issues) < 10:
                        issues.append(f'stray_profile:{sid}/{fname}:{pr}:{key[:32]}')
                if sid == 'story_cards' and (pr == 'opening' or any(tok in key for tok in _STORY_CARDS_BLOCKED_KEYS)):
                    phase_leak_count += 1
                    if len(issues) < 10:
                        issues.append(f'phase_leak:{sid}/{fname}:{key[:32]}')
                if sid == 'review_and_update' and pr == 'opening':
                    phase_leak_count += 1
                    if len(issues) < 10:
                        issues.append(f'phase_leak:{sid}/{fname}:{key[:32]}')

    return {
        'stray_profile_count': stray_profile_count,
        'legacy_meta_leak_count': legacy_meta_leak_count,
        'phase_leak_count': phase_leak_count,
        'all_passed': (stray_profile_count == 0 and legacy_meta_leak_count == 0 and phase_leak_count == 0),
        'sample_issues': issues,
    }
