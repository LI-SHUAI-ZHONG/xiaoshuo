"""SQLite v15 Epistemic & Numeric Fact Ledger (Fusion O).

Tracks custom world terminology, hard numeric facts (ages, timelines, money, headcounts),
and planned foreshadow reveals with strict epistemic separation:
  - `first_chapter`: when a term/fact first appears (triggers inline clue rule!)
  - `reader_known`: what the reader is currently allowed to know
  - `full_truth`: author-side complete truth (NEVER leaked before `planned_reveal_chapter`)
  - `planned_reveal_chapter`: chapter where the reveal MUST pay off (`到期必兑`)
"""
from __future__ import annotations

import json
import re
from typing import Any
from uuid import uuid4

from nw.store import Store, now

FACT_CATEGORIES = ('term', 'number', 'timeline', 'foreshadow', 'world_cursor')
FACT_STATUSES = ('active', 'revealed', 'retired')
CATEGORY_LABELS = {
    'term': '设定名词',
    'number': '硬数字事实',
    'timeline': '时间线锚点',
    'foreshadow': '伏笔/母题',
    'world_cursor': '世界游标',
}
WORLD_CURSOR_ENTRY_NAME = '__WORLD_CURSOR__'


def _row_to_entry(row: Any) -> dict[str, Any]:
    return {
        'id': row['id'],
        'branch_id': row['branch_id'],
        'category': row['category'],
        'category_label': CATEGORY_LABELS.get(row['category'], row['category']),
        'name': row['name'],
        'first_chapter': int(row['first_chapter']),
        'reader_known': row['reader_known'],
        'full_truth': row['full_truth'],
        'planned_reveal_chapter': row['planned_reveal_chapter'],
        'status': row['status'],
        'source_scene_id': row['source_scene_id'],
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def upsert_fact_entry(
    store: Store,
    *,
    name: str,
    category: str = 'term',
    first_chapter: int = 1,
    reader_known: str = '',
    full_truth: str = '',
    planned_reveal_chapter: int | None = None,
    status: str = 'active',
    branch_id: str = 'main',
    source_scene_id: str = '',
    entry_id: str = '',
) -> dict[str, Any]:
    clean_name = str(name or '').strip()[:120]
    if not clean_name:
        raise ValueError('词典条目名称不能为空')
    cat = str(category or 'term').strip().lower()
    if cat not in FACT_CATEGORIES:
        raise ValueError(f'无效的事实类别: {category}（允许 term / number / timeline / foreshadow）')
    st = str(status or 'active').strip().lower()
    if st not in FACT_STATUSES:
        raise ValueError(f'无效的状态: {status}')
    fc = max(0, int(first_chapter or 0))
    prc = int(planned_reveal_chapter) if planned_reveal_chapter not in (None, '') else None
    ts = now()

    is_cursor = (cat == 'world_cursor' or clean_name == WORLD_CURSOR_ENTRY_NAME)
    db_cat = 'timeline' if is_cursor else cat
    truth_cap = 3200 if is_cursor else 400
    rk_cap = 600 if is_cursor else 300

    def _write_row() -> str:
        if entry_id:
            existing = store.connection.execute('SELECT id FROM fact_ledger WHERE id=?', (entry_id,)).fetchone()
        else:
            existing = store.connection.execute(
                'SELECT id FROM fact_ledger WHERE branch_id=? AND name=? AND category=?',
                (branch_id, clean_name, db_cat),
            ).fetchone()
        if existing:
            eid_local = existing['id']
            store.connection.execute(
                '''UPDATE fact_ledger
                   SET category=?, name=?, first_chapter=?, reader_known=?, full_truth=?,
                       planned_reveal_chapter=?, status=?, source_scene_id=?, updated_at=?
                   WHERE id=?''',
                (
                    db_cat, clean_name, fc, str(reader_known or '').strip()[:rk_cap],
                    str(full_truth or '').strip()[:truth_cap], prc, st, str(source_scene_id or ''), ts, eid_local,
                ),
            )
            return eid_local
        eid_local = entry_id or f'fl-{uuid4().hex[:12]}'
        store.connection.execute(
            '''INSERT INTO fact_ledger
               (id, branch_id, category, name, first_chapter, reader_known, full_truth,
                planned_reveal_chapter, status, source_scene_id, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                eid_local, branch_id, db_cat, clean_name, fc, str(reader_known or '').strip()[:rk_cap],
                str(full_truth or '').strip()[:truth_cap], prc, st, str(source_scene_id or ''), ts, ts,
            ),
        )
        return eid_local

    if store.connection.in_transaction:
        eid = _write_row()
    else:
        with store.connection:
            eid = _write_row()
    row = store.connection.execute('SELECT * FROM fact_ledger WHERE id=?', (eid,)).fetchone()
    return _row_to_entry(row)


def list_fact_entries(
    store: Store,
    *,
    branch_id: str = 'main',
    category: str = '',
    status: str = '',
) -> list[dict[str, Any]]:
    clauses = ['branch_id=?']
    params: list[Any] = [branch_id]
    if category:
        clauses.append('category=?')
        params.append(category)
    if status:
        clauses.append('status=?')
        params.append(status)
    rows = store.connection.execute(
        f'SELECT * FROM fact_ledger WHERE {" AND ".join(clauses)} ORDER BY first_chapter ASC, updated_at DESC',
        tuple(params),
    ).fetchall()
    return [_row_to_entry(r) for r in rows]


def delete_fact_entry(store: Store, entry_id: str) -> dict[str, Any]:
    with store.connection:
        cur = store.connection.execute('DELETE FROM fact_ledger WHERE id=?', (entry_id,))
    return {'deleted': cur.rowcount > 0, 'id': entry_id}


def build_writer_fact_ledger_packet(
    store: Store,
    *,
    branch_id: str = 'main',
    chapter_index: int = 1,
    max_chars: int = 900,
    scene_text: str = '',
    forbidden_terms: list[str] | tuple[str, ...] | None = None,
    directed_scene: bool = False,
) -> dict[str, Any] | None:
    """Build POV-safe writer packet of hard numbers, first-appearance terms & due reveals.

    Critically: NEVER exposes `full_truth` before `planned_reveal_chapter`, NEVER leaks
    entries matching `forbidden_terms` (locked future secrets/golden fingers/realms), and
    only surfaces unscheduled global world-rule terms (`first_chapter == 0`) when the
    current scene/chapter actually touches them (preventing late-book terms from polluting Chapter 1!).
    """
    try:
        entries = list_fact_entries(store, branch_id=branch_id, status='active')
    except Exception:
        return None
    if not entries:
        return None

    hard_numbers: list[str] = []
    first_terms: list[str] = []
    known_terms: list[str] = []
    due_reveals: list[str] = []
    scene_blob = str(scene_text or '')
    clean_forbid = [str(ft).strip() for ft in (forbidden_terms or ()) if len(str(ft or '').strip()) >= 2]

    def _hits_forbidden(entry: dict[str, Any]) -> bool:
        if not clean_forbid:
            return False
        blob = f"{entry.get('name') or ''} {entry.get('reader_known') or ''}"
        return any(ft in blob for ft in clean_forbid)

    def _is_locked_future_entry(entry: dict[str, Any]) -> bool:
        fc_v = int(entry.get('first_chapter') or 0)
        prc_v = entry.get('planned_reveal_chapter')
        if fc_v > chapter_index:
            return True
        if prc_v is not None and int(prc_v) > chapter_index:
            return True
        rk_v = str(entry.get('reader_known') or '')
        if any(tok in rk_v for tok in ('当前完全未知', '暂未出场', '完全不出场', '未解锁', '才偶得')):
            m_ch = re.search(r'第\s*(\d{1,3})\s*(?:[-–—至到]\s*\d{1,3}\s*)?章', rk_v)
            if not m_ch or int(m_ch.group(1)) > chapter_index:
                return True
        return False

    def _entry_relevant_to_scene(entry: dict[str, Any]) -> bool:
        if not scene_blob:
            return False
        nm = str(entry.get('name') or '').strip()
        if nm and nm in scene_blob:
            return True
        rk_txt = str(entry.get('reader_known') or '')
        for tok in re.split(r'[、，,；;：:\s。/（）()]+', f'{nm} {rk_txt}'):
            tok = tok.strip()
            if len(tok) >= 2 and tok in scene_blob:
                return True
        return False

    for e in entries:
        if directed_scene and e['name'] == WORLD_CURSOR_ENTRY_NAME:
            continue
        fc = e['first_chapter']
        prc = e['planned_reveal_chapter']
        rk = e['reader_known'] or '按正文自然呈现'
        if _hits_forbidden(e) or _is_locked_future_entry(e):
            continue
        # Old generated character cards defaulted to chapter 1. They describe
        # possible abilities, not facts already experienced by the reader.
        if (e['category'] == 'term' and e['name'].endswith('金手指')
                and not e.get('source_scene_id') and prc is None and fc in (0, 1)):
            if _entry_relevant_to_scene(e):
                known_terms.append(f'「{e["name"]}」（能力设定备查，进度以本章经过为准）：{rk}')
            continue
        if prc is not None and prc == chapter_index:
            truth_hint = f'（到期揭示要点：{e["full_truth"][:120]}）' if e['full_truth'] else ''
            due_reveals.append(f'【第{chapter_index}章到期必兑】{e["name"]}：当前读者已知「{rk}」{truth_hint}')
        elif e['category'] in ('number', 'timeline') and 1 <= fc <= chapter_index:
            if not directed_scene or _entry_relevant_to_scene(e):
                hard_numbers.append(f'{e["name"]} = {rk}（第{fc}章确立，禁止现场改数）')
        elif e['category'] == 'term':
            if fc == 0:
                if _entry_relevant_to_scene(e):
                    known_terms.append(f'「{e["name"]}」（本书设定备查，涉及时须保持口径一致）：{rk}')
            elif fc == chapter_index:
                first_terms.append(f'【本章首现】「{e["name"]}」可从本次用途理解：{rk}')
            elif fc < chapter_index:
                # A chapter-bound planning note has no scene that witnessed its outcome.
                # Its opening state cannot override the subsequent accepted scene.
                date = re.match(r'^\s*第\s*(\d+)\s*章', rk)
                if (not e.get('source_scene_id') and date and int(date.group(1)) < chapter_index
                        and re.search(r'尚未|暂未|暂时|此时|开篇时|预计|即将|将于|将会|将要', rk)):
                    continue
                known_terms.append(f'「{e["name"]}」（第{fc}章已披露）：{rk}')

    lines: list[str] = []
    for grp in (due_reveals[:4], first_terms[:4], hard_numbers[:8], known_terms[:6]):
        for item in grp:
            if sum(len(x) for x in lines) + len(item) + 4 <= max_chars:
                lines.append(item)
    if not lines:
        return None
    return {
        'chapter_index': chapter_index,
        'due_reveals_count': len(due_reveals),
        'first_terms_count': len(first_terms),
        'hard_numbers_count': len(hard_numbers),
        'lines': lines,
    }


def save_world_cursor(
    store: Store,
    cursor: dict[str, Any],
    *,
    chapter_index: int,
    branch_id: str = 'main',
    source_scene_id: str = '',
) -> dict[str, Any]:
    """Persist structured cross-chapter World Cursor (time, locations, countdowns, resources, injuries)."""
    if not isinstance(cursor, dict) or not cursor:
        return {}
    clean = {k: v for k, v in cursor.items() if v not in (None, '', [], {})}
    clean['chapter_index'] = int(chapter_index)
    summary = format_world_cursor_prose(clean)
    upsert_fact_entry(
        store,
        name=WORLD_CURSOR_ENTRY_NAME,
        category='world_cursor',
        first_chapter=int(chapter_index),
        reader_known=summary[:600],
        full_truth=json.dumps(clean, ensure_ascii=False)[:3200],
        status='active',
        branch_id=branch_id,
        source_scene_id=source_scene_id,
    )
    return clean


def load_latest_world_cursor(
    store: Store,
    *,
    branch_id: str = 'main',
    before_chapter: int | None = None,
) -> dict[str, Any] | None:
    """Load the latest persisted World Cursor for this branch (optionally strictly before `before_chapter`)."""
    try:
        all_rows = list_fact_entries(store, branch_id=branch_id, category='timeline', status='active')
        rows = [r for r in all_rows if r.get('name') == WORLD_CURSOR_ENTRY_NAME]
    except Exception:
        return None
    if not rows:
        return None
    if before_chapter is not None:
        rows = [r for r in rows if int(r.get('first_chapter') or 0) < int(before_chapter)]
        if not rows:
            return None
    raw = str(rows[-1].get('full_truth') or '').strip()
    if raw.startswith('{'):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    rk = str(rows[-1].get('reader_known') or '').strip()
    return {'summary': rk, 'chapter_index': int(rows[-1].get('first_chapter') or 0)} if rk else None


def chapter_cursor_excerpt(cursor: dict[str, Any] | None, chapter: dict[str, Any] | None) -> dict[str, Any]:
    """Project named inventory and deadlines for this chapter without changing the archived cursor."""
    if not isinstance(cursor, dict):
        return {}
    chapter = chapter if isinstance(chapter, dict) else {}
    story = '\n'.join(str(chapter.get(k) or '') for k in ('event_progression', 'character_dynamics', 'chapter_gain_or_shift',
                                                           'protagonist_active_task', 'chapter_causal_spine')).strip()
    if not story:
        return dict(cursor)

    def relates(label: str) -> bool:
        if label and label in story:
            return True
        words = re.findall(r'[^\W\d_零〇一二两三四五六七八九十百千万]+', label)
        return any(word[i:i+2] in story for word in words for i in range(len(word)-1))

    result = dict(cursor)
    for key in ('resources_and_inventory', 'key_resources_and_wounds', 'resources', 'countdowns', 'active_countdowns'):
        raw = cursor.get(key)
        if isinstance(raw, dict):
            matched = {k: v for k, v in raw.items() if relates(str(k))}
        elif isinstance(raw, list):
            matched = [v for v in raw if relates(str((v.get('name') or v.get('title') or v) if isinstance(v, dict) else v))]
        elif isinstance(raw, str):
            # Old inventories also used the Chinese list separator in place of named JSON entries.
            entries = re.split(r'、', raw) if re.fullmatch(r'[^，。！？；;\n]+', raw) else [raw]
            matched = '、'.join(entry for entry in entries if relates(entry))
        else:
            continue
        if matched:
            result[key] = matched
        else:
            result.pop(key, None)
    return result


def format_world_cursor_prose(cursor: dict[str, Any] | None) -> str:
    """Format a structured World Cursor dict into concise, unambiguous Chinese prose."""
    if not isinstance(cursor, dict) or not cursor:
        return ''
    labels = (
        (('time_cursor', 'story_time'), '当前书内时间'),
        (('protagonist_location',), '主角当前位置'),
        (('location_cursors', 'present_cast_locations'), '人物位置游标'),
        (('countdowns', 'active_countdowns'), '进行中期限/倒计时'),
        (('resources_and_inventory', 'key_resources_and_wounds'), '关键资源与随身物品'),
        (('injuries_and_marks',), '持续伤势与印记'),
        (('domain_trackers',), '本题材状态追踪'),
        (('summary',), '交接概要'),
    )
    parts: list[str] = []
    used_keys: set[str] = {'chapter_index'}
    for keys, lbl in labels:
        v = None
        for k in keys:
            used_keys.add(k)
            cand = cursor.get(k)
            if cand not in (None, '', [], {}):
                v = cand
                break
        if v in (None, '', [], {}):
            continue
        if isinstance(v, dict):
            sub = '；'.join(f'{sk}:{sv}' for sk, sv in v.items() if str(sv or '').strip())
            if sub:
                parts.append(f'{lbl}：{sub}')
        elif isinstance(v, list):
            sub = '；'.join(str(x).strip() for x in v if str(x or '').strip())
            if sub:
                parts.append(f'{lbl}：{sub}')
        else:
            parts.append(f'{lbl}：{str(v).strip()}')
    # Preserve any custom non-empty keys emitted by chapter cards so Ch2+ continuity never drops to empty.
    for extra_k, extra_v in cursor.items():
        if extra_k in used_keys or extra_v in (None, '', [], {}):
            continue
        if isinstance(extra_v, dict):
            sub = '；'.join(f'{sk}:{sv}' for sk, sv in extra_v.items() if str(sv or '').strip())
            if sub:
                parts.append(f'{extra_k}：{sub}')
        elif isinstance(extra_v, list):
            sub = '；'.join(str(x).strip() for x in extra_v if str(x or '').strip())
            if sub:
                parts.append(f'{extra_k}：{sub}')
        else:
            parts.append(f'{extra_k}：{str(extra_v).strip()}')
    return '｜'.join(parts)


def collect_active_secret_locks(
    volume_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    chapter_index: int,
) -> dict[str, Any]:
    """Collect locked secrets (`unlock_chapter > chapter_index`) & forbidden spoiler terms from volume cards."""
    locked_items: list[dict[str, Any]] = []
    forbidden_terms: list[str] = []
    seen_terms: set[str] = set()
    for vc in (volume_cards or ()):
        body = vc.get('body') if isinstance(vc, dict) and isinstance(vc.get('body'), dict) else (vc if isinstance(vc, dict) else {})
        ledger = body.get('secret_unlock_ledger')
        if not isinstance(ledger, list):
            continue
        for row in ledger:
            if not isinstance(row, dict):
                continue
            raw_u = row.get('unlock_chapter')
            try:
                unlock_ch = int(raw_u) if raw_u not in (None, '') else 9999
            except (TypeError, ValueError):
                unlock_ch = 9999
            if unlock_ch > int(chapter_index):
                secret = str(row.get('secret') or row.get('content') or row.get('topic') or '').strip()
                terms = [str(t).strip() for t in (row.get('forbidden_terms') or row.get('forbidden_before_unlock') or ()) if str(t or '').strip()]
                if secret or terms:
                    locked_items.append({
                        'secret': secret,
                        'unlock_chapter': unlock_ch,
                        'forbidden_terms': terms,
                    })
                    for t in terms:
                        if t not in seen_terms:
                            seen_terms.add(t)
                            forbidden_terms.append(t)
    prompt_lines: list[str] = []
    if locked_items:
        # Epistemic safety: do NOT echo raw future secret truth verbatim into early chapters (pink-elephant spoiler leak).
        # Surface only locked-window boundaries; keep `forbidden_terms` in the returned dict for scrubbing.
        unlock_windows = sorted({int(it['unlock_chapter']) for it in locked_items if it.get('unlock_chapter')})
        win_hint = f'（最早解锁于第{unlock_windows[0]}章）' if unlock_windows else ''
        prompt_lines.append(
            f'- 🔒 未到期暗线隔离提醒{win_hint}：尚有 {len(locked_items)} 条后文底层真相未到揭晓窗口，'
            '本章严禁提前泄底、严禁让未知情角色道出真相或用旁白解释幕后全貌，只按在场者当前可见线索推进。'
        )
    return {
        'locked_secrets': locked_items,
        'active_locks': locked_items,
        'forbidden_terms': forbidden_terms,
        'prompt_block': '\n'.join(prompt_lines),
    }
