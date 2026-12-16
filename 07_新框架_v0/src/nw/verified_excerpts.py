"""Machine-Verified Anonymized Real-Corpus Excerpts (Fusion K).

Ensures that style/craft excerpts fed to Step 15 writers are:
  1. 100% verbatim contiguous slices extracted from real human corpus text
     (`raw_chapter[start:end] == slice`, never LLM-paraphrased or fabricated)
  2. Anonymized cleanly (book/author/character metadata stripped or replaced)
     and annotated with `learn_what` + `do_not_copy` guardrails
  3. Gated by a strict 3-check zero-alert verification before entering `library.db`:
       - Check 1: Degeneration & punctuation cleanliness (0 blocking degeneration issues)
       - Check 2: 0-token Pre-Review AI pattern gate (`hard_count == 0` AND `review_required_count == 0`)
       - Check 3: Contiguous slice length & density bounds (default 120–420 chars, <= 1 cliché)
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any
from uuid import uuid4

from nw.pre_review_gate import run_pre_review_gate
from nw.prose_normalizer import normalize_prose_punctuation
from nw.store import now
from nw.studio.catalog import canonical_types
from nw.task_models import content_sha256
from nw.voice_specs import SCENE_FUNCTION_LABELS

DEFAULT_EXCERPT_MIN_CHARS = 120
DEFAULT_EXCERPT_MAX_CHARS = 420
_NEUTRAL_ROLES = ('那人', '少年', '来客', '中年人', '同伴', '长者')
_PLACE_ORG_SUFFIX_RE = re.compile(r'(?:宗|门|派|阁|馆|宫|殿|帮|会|府|院|楼|谷|山|城|镇|村|岭|寨)$')

VERIFIED_EXCERPT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS verified_corpus_excerpts (
 id TEXT PRIMARY KEY,
 book_id TEXT NOT NULL DEFAULT '',
 chapter_index INTEGER NOT NULL DEFAULT 0,
 start_offset INTEGER NOT NULL DEFAULT 0,
 end_offset INTEGER NOT NULL DEFAULT 0,
 source_sha256 TEXT NOT NULL,
 excerpt_text TEXT NOT NULL,
 anonymized_text TEXT NOT NULL,
 type_tags_json TEXT NOT NULL DEFAULT '[]',
 scene_function TEXT NOT NULL DEFAULT 'confrontation',
 learn_what TEXT NOT NULL DEFAULT '',
 do_not_copy TEXT NOT NULL DEFAULT '',
 verification_json TEXT NOT NULL DEFAULT '{}',
 status TEXT NOT NULL DEFAULT 'verified' CHECK(status IN ('verified','rejected','disabled')),
 created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS verified_excerpts_fn ON verified_corpus_excerpts(status,scene_function);
'''


def ensure_verified_excerpt_table(conn: sqlite3.Connection) -> None:
    conn.executescript(VERIFIED_EXCERPT_SCHEMA)


def anonymize_excerpt_text(
    text: str,
    known_names: list[str] | tuple[str, ...] | dict[str, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Replace source character/book proper names with neutral labels while preserving prose rhythm."""
    if not text or not known_names:
        return text, {}
    mapping: dict[str, str] = {}
    if isinstance(known_names, dict):
        for k, v in known_names.items():
            src = str(k or '').strip()
            dst = str(v or '').strip()
            if len(src) >= 2 and dst:
                mapping[src] = dst
    else:
        clean_names = [str(n or '').strip() for n in known_names if len(str(n or '').strip()) >= 2]
        # Replace longest names first to avoid partial collisions; keep org/place names distinct from people.
        person_idx = 0
        for nm in sorted(dict.fromkeys(clean_names), key=len, reverse=True):
            if _PLACE_ORG_SUFFIX_RE.search(nm):
                mapping[nm] = '此地' if nm[-1] in '山城镇村岭谷' else '该派'
            else:
                mapping[nm] = _NEUTRAL_ROLES[person_idx % len(_NEUTRAL_ROLES)]
                person_idx += 1

    out = text
    applied: dict[str, str] = {}
    for src in sorted(mapping.keys(), key=len, reverse=True):
        if src in out:
            out = out.replace(src, mapping[src])
            applied[src] = mapping[src]
    return out, applied


def verify_excerpt_three_checks(
    excerpt_text: str,
    *,
    min_chars: int = DEFAULT_EXCERPT_MIN_CHARS,
    max_chars: int = DEFAULT_EXCERPT_MAX_CHARS,
) -> dict[str, Any]:
    """Run strict 3-check zero-alert gate before a real-corpus excerpt can enter the library."""
    clean = (excerpt_text or '').strip()
    blocking_reasons: list[str] = []
    review_required_reasons: list[str] = []

    # Check 1: Length & non-empty integrity
    if len(clean) < min_chars:
        blocking_reasons.append(f'样段字数过短（{len(clean)} 字，须不少于 {min_chars} 字以体现真实语流）')
    if len(clean) > max_chars:
        blocking_reasons.append(f'样段字数过长（{len(clean)} 字，须不超过 {max_chars} 字以防撑爆写前预算）')

    # Check 2: Punctuation & degeneration cleanliness
    norm = normalize_prose_punctuation(clean, quote_mode='keep')
    if norm['stats']['zero_width_removed'] > 0:
        blocking_reasons.append('样段包含不可见零宽字符，请先清洗原文')
    if norm['stats']['hr_removed'] > 0:
        blocking_reasons.append('样段包含 Markdown 分隔线，非纯正小说片段')

    # Check 3: Zero-alert AI pattern & degeneration gate (0 blocking + 0 review_required)
    gate = run_pre_review_gate(None, '', clean)
    for item in gate['issues']:
        if item.get('severity') == 'hard' or item.get('tier') == 'blocking':
            blocking_reasons.append(f'[{item["code"]}] {item["message"]}')
        elif item.get('tier') == 'review_required':
            review_required_reasons.append(f'[{item["code"]}] {item["message"]}')
    if gate['metrics']['cliche_hits'] > 1:
        review_required_reasons.append(f'样段自身命中 {gate["metrics"]["cliche_hits"]} 处 AI 套句，不适合作为示范')

    passed = (len(blocking_reasons) == 0 and len(review_required_reasons) == 0)
    return {
        'passed': passed,
        'blocking_reasons': blocking_reasons,
        'review_required_reasons': review_required_reasons,
        'normalizer_changed': norm['changed'],
        'metrics': gate['metrics'],
        'gate_action': gate['action'],
    }


def extract_and_verify_corpus_excerpt(
    raw_chapter_text: str,
    start: int,
    end: int,
    *,
    book_id: str = '',
    chapter_index: int = 0,
    type_tags: list[str] | tuple[str, ...] | None = None,
    scene_function: str = 'confrontation',
    learn_what: str = '',
    do_not_copy: str = '',
    known_names: list[str] | tuple[str, ...] | dict[str, str] | None = None,
    min_chars: int = DEFAULT_EXCERPT_MIN_CHARS,
    max_chars: int = DEFAULT_EXCERPT_MAX_CHARS,
) -> dict[str, Any]:
    """Extract a verbatim contiguous slice from raw corpus text, anonymize it, and run 3-check gate."""
    raw = raw_chapter_text or ''
    if not isinstance(start, int) or not isinstance(end, int) or not (0 <= start < end <= len(raw)):
        raise ValueError(f'切片偏移量越界（start={start}, end={end}, 文本长度={len(raw)}）')

    slice_text = raw[start:end]
    # Hard verbatim continuity verification: exact substring match at exact offset
    exact_match = (raw[start:end] == slice_text) and (slice_text in raw)
    anon_text, replacements = anonymize_excerpt_text(slice_text, known_names=known_names)
    verification = verify_excerpt_three_checks(anon_text, min_chars=min_chars, max_chars=max_chars)
    verification['substr_match'] = exact_match
    verification['anonymized_replacements'] = replacements

    sf = str(scene_function or 'confrontation').strip()
    if sf not in SCENE_FUNCTION_LABELS:
        sf = 'confrontation'
    norm_types = canonical_types(list(type_tags)) if type_tags else []

    record = {
        'id': f'vex-{uuid4().hex[:12]}',
        'book_id': str(book_id or '').strip()[:80],
        'chapter_index': int(chapter_index or 0),
        'start_offset': start,
        'end_offset': end,
        'source_sha256': content_sha256({'text': slice_text}),
        'excerpt_text': slice_text,
        'anonymized_text': anon_text.strip(),
        'type_tags': norm_types,
        'scene_function': sf,
        'scene_function_label': SCENE_FUNCTION_LABELS.get(sf, sf),
        'learn_what': str(learn_what or '学习该段句式呼吸、口语因果推进与场面节奏').strip()[:220],
        'do_not_copy': str(do_not_copy or '严禁照搬原段具体事件、物件与人物动作组合').strip()[:220],
        'verification': verification,
        'status': 'verified' if (exact_match and verification['passed']) else 'rejected',
    }
    return {
        'passed': exact_match and verification['passed'],
        'record': record,
        'verification': verification,
    }


def save_verified_excerpt(
    conn: sqlite3.Connection,
    extracted: dict[str, Any],
    *,
    combo_id: str = '',
) -> dict[str, Any]:
    """Persist a 3-check-verified excerpt into `library.db::verified_corpus_excerpts`.

    Refuses unverified / rejected excerpts so AI-polluted snippets NEVER contaminate the library!
    """
    ensure_verified_excerpt_table(conn)
    if not extracted.get('passed'):
        ver = extracted.get('verification') or {}
        reasons = [*(ver.get('blocking_reasons') or ()), *(ver.get('review_required_reasons') or ())]
        raise ValueError('EXCERPT_VERIFICATION_FAILED: 样段未通过三检零预警准入 —— ' + '；'.join(reasons[:4]))

    rec = extracted['record']
    ts = now()
    eff_combo = str(combo_id or rec.get('combo_id') or '').strip()[:40]
    if not eff_combo and rec.get('book_id'):
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if 'staging_books' in tables:
            sb_cols = {c[1] for c in conn.execute('PRAGMA table_info(staging_books)').fetchall()}
            if 'combo_id' in sb_cols:
                brow = conn.execute('SELECT combo_id FROM staging_books WHERE id=?', (rec['book_id'],)).fetchone()
                if brow and brow['combo_id']:
                    eff_combo = str(brow['combo_id'])
    cols = {c[1] for c in conn.execute('PRAGMA table_info(verified_corpus_excerpts)').fetchall()}
    if 'combo_id' in cols:
        conn.execute(
            '''INSERT OR REPLACE INTO verified_corpus_excerpts
               (id, book_id, chapter_index, start_offset, end_offset, source_sha256,
                excerpt_text, anonymized_text, type_tags_json, scene_function,
                learn_what, do_not_copy, verification_json, status, created_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'verified',?,?)''',
            (
                rec['id'], rec['book_id'], rec['chapter_index'], rec['start_offset'], rec['end_offset'],
                rec['source_sha256'], rec['excerpt_text'], rec['anonymized_text'],
                json.dumps(rec['type_tags'], ensure_ascii=False), rec['scene_function'],
                rec['learn_what'], rec['do_not_copy'],
                json.dumps(rec['verification'], ensure_ascii=False), ts, eff_combo,
            ),
        )
    else:
        conn.execute(
            '''INSERT OR REPLACE INTO verified_corpus_excerpts
               (id, book_id, chapter_index, start_offset, end_offset, source_sha256,
                excerpt_text, anonymized_text, type_tags_json, scene_function,
                learn_what, do_not_copy, verification_json, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'verified',?)''',
            (
                rec['id'], rec['book_id'], rec['chapter_index'], rec['start_offset'], rec['end_offset'],
                rec['source_sha256'], rec['excerpt_text'], rec['anonymized_text'],
                json.dumps(rec['type_tags'], ensure_ascii=False), rec['scene_function'],
                rec['learn_what'], rec['do_not_copy'],
                json.dumps(rec['verification'], ensure_ascii=False), ts,
            ),
        )
    return {**rec, 'combo_id': eff_combo, 'created_at': ts}


def _row_to_excerpt(row: sqlite3.Row) -> dict[str, Any]:
    sf = row['scene_function']
    keys = set(row.keys())
    return {
        'id': row['id'],
        'book_id': row['book_id'],
        'chapter_index': int(row['chapter_index']),
        'start_offset': int(row['start_offset']),
        'end_offset': int(row['end_offset']),
        'source_sha256': row['source_sha256'],
        'anonymized_text': row['anonymized_text'],
        'type_tags': json.loads(row['type_tags_json'] or '[]'),
        'scene_function': sf,
        'scene_function_label': SCENE_FUNCTION_LABELS.get(sf, sf),
        'learn_what': row['learn_what'],
        'do_not_copy': row['do_not_copy'],
        'verification': json.loads(row['verification_json'] or '{}'),
        'combo_id': str(row['combo_id'] or '') if 'combo_id' in keys else '',
        'status': row['status'],
        'created_at': row['created_at'],
    }


def _excerpt_dedup_sig(text: str) -> str:
    """Canonical dedup signature collapsing anonymization pronoun swaps (`青年`/`来客`/`少年`)."""
    norm = re.sub(r'\s+', '', str(text or ''))
    norm = re.sub(r'(?:青年|来客|少年|男子|中年人|老者|女子|少女)', 'X', norm)
    return norm[:80]


def list_verified_excerpts(
    conn: sqlite3.Connection,
    *,
    type_tags: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    scene_function: str = '',
    status: str = 'verified',
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Retrieve verified anonymized real-corpus excerpts ranked by combo/genre + scene_function match.

    STRICT EXACT-MATCH ISOLATION: when `combo_id` is non-empty, returns ONLY excerpts bound to that exact
    `combo_id` (NEVER borrows from other genres/combos; returns `[]` if 0 exact rows exist).
    """
    strict_combo = str(combo_id or '').strip()
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if 'verified_corpus_excerpts' not in tables:
        if strict_combo:
            return []
        ensure_verified_excerpt_table(conn)
    clauses = ['status = ?']
    params: list[Any] = [status]
    ordering: list[str] = []
    if strict_combo:
        cols = {c[1] for c in conn.execute('PRAGMA table_info(verified_corpus_excerpts)')}
        if 'combo_id' not in cols:
            return []
        clauses.append('combo_id = ?')
        params.append(strict_combo)
    else:
        tags = "COALESCE(NULLIF(type_tags_json, ''), '[]')"
        tag_count = f'json_array_length({tags})'
        norm_types = canonical_types(list(type_tags)) if type_tags else []
        if norm_types:
            slots = ','.join('?' for _ in norm_types)
            clauses.append(
                f'({tag_count} = 0 OR EXISTS '
                f'(SELECT 1 FROM json_each({tags}) WHERE value IN ({slots})))'
            )
            params.extend(norm_types)
            ordering.append(f'({tag_count} > 0) DESC')
        else:
            ordering.append(f'({tag_count} = 0) DESC')

    ordering.extend(['(scene_function = ?) DESC', 'created_at DESC', 'id'])
    params.append(str(scene_function or '').strip())
    rows = conn.execute(
        f"SELECT * FROM verified_corpus_excerpts WHERE {' AND '.join(clauses)} "
        f"ORDER BY {', '.join(ordering)}",
        params,
    )
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        sig = _excerpt_dedup_sig(row['anonymized_text'])
        if sig and sig in seen:
            continue
        seen.add(sig)
        results.append(_row_to_excerpt(row))
        if len(results) >= max(1, int(limit)):
            break
    return results


_CHAPTER_HEAD_LINE_RE = re.compile(r'^\s*(?:第[一二三四五六七八九十百千万零两\d]+[卷部篇]\s*[^\n]*\s*)?第[一二三四五六七八九十百千万零两\d]+[章回节][^\n]*\n+', re.MULTILINE)
_HEAVY_BATTLE_EXCERPT_RE = re.compile(r'傀儡大军|魔兽虚影|一斩两截|青色剑光|青色光柱|赤红巨手|剑气纵横|法宝轰鸣|鲜血四溅|尸横遍野')
_OCR_GARBLE_EXCERPT_RE = re.compile(r'激吖射|\ufffd')
_SPOKEN_LINE_RE = re.compile(r'(?:(?:^|[\n。！？：:，,])\s*[“「"][^”」“"\n]{6,}[”」“"])')
# Runtime KB Quality Water-Valve (v8.0): reject broken anonymization garbles & mislabeled monster-horror
# passages at retrieval time WITHOUT modifying read-only library.db!
_BROKEN_ANON_EXCERPT_RE = re.compile(
    r'(?:青年[^。\n]{0,10}，中年人问道|中年人[^。\n]{0,10}，青年问道|老大那人|对手所创建|雷火馆|陆檬檬|陆惊雷)'
)
_HORROR_MONSTER_DAILY_RE = re.compile(
    r'(?:青皮恶鬼|死尸|怪胎|尸气|腐尸|血盆大口|恶鬼扑|鬼爪|白骨森森|如死人般的青灰|诡异的面庞)'
)
# Reject un-anonymized external IP technique names, empty narrator-exposition snippets & depressing-slop excerpts
_LOW_QUALITY_OR_IP_EXCERPT_RE = re.compile(
    r'(?:佛怒火莲|佛怒之下|这是一道神秘的神通|流淌着无数玄奥不可辨认|好像名为\.\.\.|气氛依旧沉寂而压抑)'
)


def _clean_excerpt_for_writer(text: str) -> str:
    cleaned = _CHAPTER_HEAD_LINE_RE.sub('', str(text or '').replace('\r\n', '\n')).strip()
    return cleaned[:360]


def _excerpt_matches_slot(item: dict[str, Any], target_slot: str) -> bool:
    """Reject corrupted OCR/broken-anonymization/IP-leak snippets or mislabeled horror passages."""
    raw = str(item.get('anonymized_text') or '')
    cleaned = _CHAPTER_HEAD_LINE_RE.sub('', raw.replace('\r\n', '\n')).strip()
    if (
        len(cleaned) < 16
        or _OCR_GARBLE_EXCERPT_RE.search(cleaned)
        or _BROKEN_ANON_EXCERPT_RE.search(cleaned)
        or _LOW_QUALITY_OR_IP_EXCERPT_RE.search(cleaned)
    ):
        return False
    slot = str(target_slot or item.get('scene_function') or '').strip()
    item_fn = str(item.get('scene_function') or '').strip()
    if _HORROR_MONSTER_DAILY_RE.search(cleaned) and (
        slot in ('dialogue_daily', 'opening_hook', 'daily_light', 'emotional_shock', 'confrontation')
        or item_fn in ('dialogue_daily', 'opening_hook', 'daily_light')
    ):
        return False
    if slot in ('confrontation', 'dialogue_daily'):
        # Require at least one real spoken dialogue utterance (>=6 chars), not inline 3-char nicknames like “青牛城”!
        if not _SPOKEN_LINE_RE.search(cleaned):
            return False
    return True


def build_writer_verified_excerpts_packet(
    conn: sqlite3.Connection | None,
    *,
    type_tags: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    scene_function: str = 'confrontation',
    limit: int = 2,
    allow_heavy_battle: bool = False,
    forbidden_terms: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any] | None:
    """Compile a compact 1–2 excerpt packet safe for Step 15 writer injection (even under tight budgets)."""
    if conn is None:
        return None
    picked = list_verified_excerpts(
        conn,
        type_tags=None if combo_id else type_tags,
        combo_id=combo_id,
        scene_function=scene_function,
        limit=max(6, limit * 4),
    )
    if not picked:
        return None
    clean_forb = [str(t).strip() for t in (forbidden_terms or ()) if len(str(t or '').strip()) >= 2]
    if clean_forb:
        picked = [
            item for item in picked
            if not any(ft in str(item.get('anonymized_text') or '') for ft in clean_forb)
        ]
        if not picked:
            return None
    if not allow_heavy_battle and str(scene_function or '') not in ('combat', 'battle', 'action'):
        calm = [item for item in picked if not _HEAVY_BATTLE_EXCERPT_RE.search(str(item.get('anonymized_text') or ''))]
        if calm:
            picked = calm
    slot_clean = [item for item in picked if _excerpt_matches_slot(item, scene_function)]
    if slot_clean:
        picked = slot_clean
    else:
        # Prefer spoken-dialogue excerpts for confrontation/dialogue_daily, but if spoiler filtering
        # removed all dialogue snippets, gracefully fall back to clean non-OCR-garbled same-genre prose
        # rather than starving Step 5 of real-novel voice anchors.
        clean_base = [
            item for item in picked
            if not _OCR_GARBLE_EXCERPT_RE.search(str(item.get('anonymized_text') or ''))
            and not _BROKEN_ANON_EXCERPT_RE.search(str(item.get('anonymized_text') or ''))
            and not _HORROR_MONSTER_DAILY_RE.search(str(item.get('anonymized_text') or ''))
            and not _LOW_QUALITY_OR_IP_EXCERPT_RE.search(str(item.get('anonymized_text') or ''))
        ]
        if str(scene_function or '') in ('confrontation', 'dialogue_daily'):
            spoken_only = [item for item in clean_base if _SPOKEN_LINE_RE.search(str(item.get('anonymized_text') or ''))]
            clean_any = spoken_only if spoken_only else clean_base
        else:
            clean_any = clean_base
        if not clean_any:
            return None
        picked = clean_any
    return {
        'usage_rule': '以下为机检三检零预警的真人实文匿名节选，仅参考其行文呼吸、对白质地与推进节奏，情节与句式完全按本作自然展开。',
        'excerpts': [
            {
                'id': item['id'],
                'scene_function': item['scene_function_label'],
                'learn_what': item['learn_what'],
                'do_not_copy': item['do_not_copy'],
                'text': _clean_excerpt_for_writer(item['anonymized_text']),
            }
            for item in picked[:limit]
        ],
    }
