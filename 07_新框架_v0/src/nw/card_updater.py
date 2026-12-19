"""Post-acceptance card updater for the 6-step workflow.

Pending changes extracted from a draft stay on `StateDelta` only.
ONLY after a chapter/scene is approved and accepted (`accept_batch`), this module
writes the actual changes (asymmetric relations, knowledge scope, character/world
current state, and chapter-stamped history) into new immutable card versions and
pins them into the branch's active `snapshot['settings']`.

If a draft is rejected or rewritten, this never runs — so subsequent chapters
never inherit deleted events.
"""
from __future__ import annotations

import json
import re
from typing import Any
from uuid import uuid4

from nw.cards import _append, _body, read_card
from nw.store import Store, now
from nw.story_models import CardRef, StateDelta

_RELATION_KEYS = (
    'relation', 'relationship', 'trust', 'attitude', 'perceived_tier', 'surface_attitude', 'true_attitude',
    '关系', '信任', '态度', '立场', '位阶', '表面态度', '真实态度', '改观', '敬畏', '看低',
)
_KNOWLEDGE_KEYS = ('know', 'knowledge', 'discover', 'suspect', 'belief', '知情', '知道', '发现', '怀疑', '察觉')
_MOOD_KEYS = ('mood', 'emotion', 'mindset', '心情', '情绪', '心态', '心境')
_PHYSICAL_KEYS = ('physical', 'injury', 'wound', 'health', 'fatigue', 'stamina', '伤', '体力', '精力', '身体', '中毒', '疲惫', '虚弱')


def _fmt(val: Any) -> str:
    if val is None:
        return ''
    if isinstance(val, str):
        return val.strip()
    try:
        return json.dumps(val, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(val)


def _append_note(existing: str | None, addition: str, *, max_len: int = 1200) -> str:
    base = (existing or '').strip()
    if not addition:
        return base
    if addition in base:
        return base
    # If the new chapter-stamped note already supersedes/contains the full old base text,
    # replace rather than duplicating the same prefix twice.
    payload = addition.split('：', 1)[1].strip() if '：' in addition else addition.strip()
    if base and len(base) >= 4 and (base in payload or payload == base):
        return addition[-max_len:] if len(addition) > max_len else addition
    merged = f'{base}；{addition}' if base else addition
    return merged[-max_len:] if len(merged) > max_len else merged


def _is_relation_op(predicate: str) -> bool:
    low = predicate.casefold()
    return any(k in low for k in _RELATION_KEYS)


def _is_knowledge_op(predicate: str, claim: str) -> bool:
    if claim in ('belief', 'suspicion'):
        return True
    low = predicate.casefold()
    return any(k in low for k in _KNOWLEDGE_KEYS)


_LOCATION_PRED_RE = re.compile(r'(?:location|地点|位置|身处|前往|抵达|落脚)', re.IGNORECASE)


def _infer_lifecycle_update(predicate: str, new_val: str) -> str | None:
    """Only an explicit, unambiguous lifecycle fact can permanently remove a character."""
    if predicate.casefold() not in {'lifecycle_status', 'life_status', 'death', '生死'}:
        return None
    return {'dead': 'dead', '死亡': 'dead', '身亡': 'dead', 'retired': 'retired',
            '永久退场': 'retired'}.get(new_val.strip().casefold())



def _is_mood_op(predicate: str) -> bool:
    low = predicate.casefold()
    return any(k in low for k in _MOOD_KEYS)


def _is_physical_op(predicate: str) -> bool:
    low = predicate.casefold()
    return any(k in low for k in _PHYSICAL_KEYS)


def card_context_at(store: Store, cards: list[dict], snapshot: dict,
                    story_order: int, disclosure: tuple[int, int, int]) -> list[dict]:
    """Keep accepted card summaries within the story time of the current scene."""
    from nw.story_state import position, selected_operations

    by_id = {card['card_id']: card for card in cards if card['body'].get('state_history')}
    if not by_id:
        return cards
    restricted: dict[str, set[str]] = {}
    for op in selected_operations(store, snapshot):
        if (op['story_order'], *position(op['disclosure_order'])) < (story_order, *disclosure):
            continue
        actor, entity, predicate = op['holder'], op['entity_id'], op['predicate']
        if not _fmt(op.get('new_value')):
            continue
        actor_card, entity_card = by_id.get(actor, {}), by_id.get(entity, {})
        if actor_card.get('kind') == 'character':
            relations = actor_card['body'].get('asymmetric_relations', ())
            if _is_relation_op(predicate) and any(row.get('target_id') == entity for row in relations):
                field = 'asymmetric_relations'
            elif _is_knowledge_op(predicate, op['claim']):
                field = 'knowledge_scope'
            elif _is_mood_op(predicate):
                field = 'current_mood'
            else:
                field = 'physical_state' if _is_physical_op(predicate) else 'current_state'
            restricted.setdefault(actor, {'state_history'}).add(field)
        if entity_card.get('kind') == 'character' and actor == 'WORLD':
            if _is_mood_op(predicate):
                field = 'current_mood'
            else:
                field = 'physical_state' if _is_physical_op(predicate) else 'current_state'
            restricted.setdefault(entity, {'state_history'}).add(field)
        if entity_card.get('kind') == 'world':
            restricted.setdefault(entity, {'state_history'}).add('current_state')

    # These fields contain cumulative free text. The separate POV facts supply
    # the permitted state when a summary includes a change from a later scene.
    return [
        {**card, 'body': {field: value for field, value in card['body'].items()
                         if field not in restricted[card['card_id']]}}
        if card['card_id'] in restricted else card
        for card in cards
    ]


def apply_post_acceptance_card_updates(
    store: Store,
    snapshot: dict[str, Any],
    deltas: dict[str, StateDelta],
    *,
    reviews: dict[str, dict] | None = None,
) -> list[dict[str, Any]]:
    """Update active character & world cards in-transaction from accepted deltas.

    Returns a list of `{card_id, old_version, new_version, chapter_index}` records.
    """
    active_by_id: dict[str, dict[str, Any]] = {}
    for row in snapshot.get('settings', []):
        card = read_card(store, CardRef(row['card_id'], row['version']))
        active_by_id[row['card_id']] = card

    char_ids = {cid for cid, c in active_by_id.items() if c['kind'] == 'character'}
    world_ids = {cid for cid, c in active_by_id.items() if c['kind'] == 'world'}
    promise_ids = {cid for cid, c in active_by_id.items() if c['kind'] == 'promise'}
    volume_ids = [cid for cid, c in active_by_id.items() if c['kind'] == 'volume']
    chapter_cards_by_idx = {
        c['body'].get('updated_at_chapter'): cid
        for cid, c in active_by_id.items()
        if c['kind'] == 'chapter' and isinstance(c['body'].get('updated_at_chapter'), int)
    }
    char_names = {cid: str(active_by_id[cid]['body'].get('name') or cid) for cid in char_ids}

    dirty: dict[str, tuple[dict[str, Any], int]] = {}  # card_id -> (mutated_body, chapter_index)

    def get_mut_body(cid: str, ch_idx: int) -> dict[str, Any]:
        if cid not in dirty:
            dirty[cid] = (dict(active_by_id[cid]['body']), ch_idx)
        else:
            dirty[cid] = (dirty[cid][0], max(dirty[cid][1], ch_idx))
        return dirty[cid][0]

    for scene_id, delta in deltas.items():
        scene = store.get('scene', scene_id)
        chapter = store.get('chapter', scene.chapter_id)
        ch_idx = chapter.index
        # Presence is observed in the accepted prose. A changed location or a
        # milestone named by the outline is not evidence that the actor appeared.
        for person in (reviews or {}).get(scene_id, {}).get('people', ()):
            cid = person['actor']
            if cid not in char_ids or person['presence'] != 'onstage':
                continue
            original = dirty[cid][0] if cid in dirty else active_by_id[cid]['body']
            if original.get('lifecycle_status') == 'unintroduced':
                body = get_mut_body(cid, ch_idx)
                body['lifecycle_status'] = 'active'
                body['updated_at_chapter'] = ch_idx
            stage = person.get('completed_stage')
            if not stage:
                continue
            arcs = [dict(a) for a in (original.get('arc_milestones') or ()) if isinstance(a, dict)]
            pos = next((i for i, a in enumerate(arcs) if a.get('status') == 'active'), None)
            if pos is None or arcs[pos].get('stage') != stage:
                continue
            note = person['quote'][:180]
            arcs[pos].update(status='done', chapter=ch_idx)
            # A planning note and the published evidence may describe very different things.
            if arcs[pos].get('note'):
                arcs[pos]['completion_quote'] = person['quote']
            else:
                arcs[pos]['note'] = person['quote']
            if pos + 1 < len(arcs) and arcs[pos + 1].get('status') == 'planned':
                arcs[pos + 1]['status'] = 'active'
            body = get_mut_body(cid, ch_idx)
            body['updated_at_chapter'] = ch_idx
            body['arc_milestones'] = arcs
            history = list(body.get('state_history') or ())
            history.append({'chapter': ch_idx, 'summary': f'第{ch_idx}章达成弧光里程碑「{stage}」：{note}',
                            'change': f'arc_milestone={stage}'})
            body['state_history'] = history[-30:]

        # 0. Record concise actual_summary on the accepted chapter card for Chapter N+1 handoff.
        try:
            prose = store.get('draft', delta.draft_id).text.strip()
        except Exception:
            prose = ''
        from nw.director_lens import clip_clean_sentence
        from nw.fact_ledger import format_world_cursor_prose

        chapter_summary_note = ''
        op_notes: list[str] = []
        for op in (delta.operations or []):
            pred = str(op.get('predicate') or '').strip()
            ent = str(op.get('entity_id') or '').strip()
            raw_v = op.get('new_value')
            if not pred or raw_v in (None, '', [], {}):
                continue
            if pred == 'chapter_summary' or ent == '__CHAPTER_SUMMARY__':
                fmt_cs = _fmt(raw_v)
                if fmt_cs:
                    chapter_summary_note = clip_clean_sentence(fmt_cs, 280)
                continue
            if len(op_notes) >= 8 and op.get('op') not in ('introduce_promise', 'advance_promise') and op.get('claim') != 'plan':
                continue
            if (pred == 'world_cursor' or ent == '__WORLD_CURSOR__') and isinstance(raw_v, dict):
                wc_txt = format_world_cursor_prose(raw_v).replace('\n', '；')
                if wc_txt:
                    op_notes.append(f'世界游标={clip_clean_sentence(wc_txt, 220)}')
                continue
            fmt_v = _fmt(raw_v)
            if fmt_v:
                op_notes.append(f'{pred}={clip_clean_sentence(fmt_v, 180)}')
        ch_cid = chapter_cards_by_idx.get(ch_idx) or (f'chapter_{ch_idx}' if f'chapter_{ch_idx}' in active_by_id else None)
        if ch_cid and ch_cid in active_by_id:
            tail_excerpt = prose[-180:] if len(prose) > 180 else prose
            summary_parts = [f'定稿正文约{len(prose)}字']
            if chapter_summary_note:
                summary_parts.append('定稿概要：' + chapter_summary_note)
            if op_notes:
                summary_parts.append('实际变化：' + '；'.join(op_notes[:8]))
            if tail_excerpt:
                summary_parts.append('章末实写：' + tail_excerpt.replace('\n', ' '))
            ch_body = get_mut_body(ch_cid, ch_idx)
            ch_body['actual_summary'] = clip_clean_sentence('｜'.join(summary_parts), 900)

            # Auto-record accepted chapter timeline anchor into fact_ledger inside the same transaction.
            time_span = str(ch_body.get('time_and_span') or '').strip()
            if time_span:
                try:
                    t_name = f'第{ch_idx}章时间线'
                    ts_now = now()
                    existing_tl = store.connection.execute(
                        "SELECT id FROM fact_ledger WHERE branch_id='main' AND name=? AND category='timeline'",
                        (t_name,),
                    ).fetchone()
                    if existing_tl:
                        store.connection.execute(
                            'UPDATE fact_ledger SET reader_known=?, updated_at=? WHERE id=?',
                            (time_span[:260], ts_now, existing_tl['id']),
                        )
                    else:
                        store.connection.execute(
                            '''INSERT INTO fact_ledger
                               (id, branch_id, category, name, first_chapter, reader_known, full_truth,
                                planned_reveal_chapter, status, source_scene_id, created_at, updated_at)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                            (f'fl-{uuid4().hex[:12]}', 'main', 'timeline', t_name, ch_idx,
                             time_span[:260], '', None, 'active', scene_id, ts_now, ts_now),
                        )
                except Exception:
                    pass

        # 0b. Calibrate the volume card's persisted pacing_table row(s) covering ch_idx.
        for vid in volume_ids:
            v_orig = active_by_id[vid]['body']
            raw_pt = v_orig.get('pacing_table')
            if not isinstance(raw_pt, list) or not raw_pt:
                continue
            v_body = get_mut_body(vid, ch_idx)
            pt_rows = [dict(r) for r in (v_body.get('pacing_table') or raw_pt) if isinstance(r, dict)]
            touched = False
            for r_idx, row in enumerate(pt_rows, 1):
                cs = row.get('chapter_start')
                ce = row.get('chapter_end')
                if type(cs) is not int or cs < 1:
                    nums = [int(m) for m in re.findall(r'\d+', str(row.get('chapter_range') or ''))]
                    if len(nums) >= 2:
                        cs, ce = nums[0], max(nums[0], nums[1])
                    elif len(nums) == 1:
                        cs, ce = nums[0], nums[0]
                    else:
                        cs, ce = r_idx, r_idx
                elif type(ce) is not int or ce < cs:
                    ce = cs
                if cs <= ch_idx <= ce:
                    row['status'] = 'done' if ch_idx >= ce else 'in_progress'
                    brief_note = f'第{ch_idx}章定稿（约{len(prose)}字）'
                    if op_notes:
                        brief_note += '：' + '；'.join(op_notes[:2])
                    row['actual_note'] = _append_note(row.get('actual_note'), brief_note, max_len=400)
                    touched = True
            if touched:
                v_body['pacing_table'] = pt_rows

        if not delta.operations:
            continue

        for op in delta.operations:
            entity_id = str(op.get('entity_id') or '').strip()
            holder = str(op.get('holder') or '').strip()
            predicate = str(op.get('predicate') or '').strip()
            claim = str(op.get('claim') or 'fact').strip()
            new_val = _fmt(op.get('new_value'))
            if not predicate or not new_val:
                continue

            # 0. World Cursor persistence when Step 6 emits a structured world_cursor update
            if entity_id == '__WORLD_CURSOR__' or predicate.casefold() == 'world_cursor':
                try:
                    from nw.fact_ledger import save_world_cursor
                    raw_c = op.get('new_value')
                    if isinstance(raw_c, str) and raw_c.strip().startswith('{'):
                        raw_c = json.loads(raw_c)
                    if isinstance(raw_c, dict):
                        save_world_cursor(
                            store, raw_c, chapter_index=ch_idx,
                            branch_id=str(snapshot.get('branch_id') or 'main'),
                            source_scene_id=scene_id,
                        )
                except Exception:
                    pass
                continue

            # 1. Holder-scoped knowledge or asymmetric relationship change on a character card.
            if holder in char_ids:
                body = get_mut_body(holder, ch_idx)
                body['updated_at_chapter'] = ch_idx
                hist = list(body.get('state_history') or [])

                if _is_relation_op(predicate) and entity_id in char_ids and entity_id != holder:
                    rels = [dict(r) for r in (body.get('asymmetric_relations') or []) if isinstance(r, dict)]
                    existing_rel = next((r for r in rels if r.get('target_id') == entity_id), None)
                    if existing_rel is None:
                        existing_rel = {
                            'target_id': entity_id,
                            'target_name': char_names.get(entity_id, entity_id),
                            'perceived_tier': '',
                            'surface_attitude': '',
                            'true_attitude': '',
                            'attitude': '',
                            'trust': '',
                            'knows_about_target': '',
                            'updated_at_chapter': ch_idx,
                        }
                        rels.append(existing_rel)
                    low_pred = predicate.casefold()
                    if 'tier' in low_pred or '位阶' in low_pred:
                        existing_rel['perceived_tier'] = new_val
                    elif 'surface' in low_pred or '表面' in low_pred:
                        # canonical_relations mirrors a missing legacy attitude from the surface.
                        # Keep that mirror current without changing an independent judgment.
                        if existing_rel.get('attitude') and existing_rel['attitude'] == existing_rel.get('surface_attitude'):
                            existing_rel['attitude'] = new_val
                        existing_rel['surface_attitude'] = new_val
                    elif 'true' in low_pred or '背地' in low_pred or '真实' in low_pred:
                        existing_rel['true_attitude'] = new_val
                    elif 'trust' in low_pred or '信任' in low_pred:
                        existing_rel['trust'] = new_val
                    elif 'know' in low_pred or '知' in low_pred:
                        existing_rel['knows_about_target'] = _append_note(existing_rel.get('knows_about_target'), new_val, max_len=400)
                    else:
                        existing_rel['attitude'] = new_val
                        existing_rel['surface_attitude'] = new_val
                    existing_rel['updated_at_chapter'] = ch_idx
                    body['asymmetric_relations'] = rels
                    hist.append({
                        'chapter': ch_idx,
                        'summary': f'第{ch_idx}章对{char_names.get(entity_id, entity_id)}的关系变化（{predicate}）：{new_val}',
                        'change': f'{predicate}={new_val}',
                    })
                elif _is_knowledge_op(predicate, claim):
                    prefix = '怀疑' if claim == 'suspicion' else ('以为' if claim == 'belief' else '获知')
                    target_lbl = char_names.get(entity_id, entity_id) if entity_id and entity_id != holder else ''
                    note = f'第{ch_idx}章{prefix}{("关于" + target_lbl + "的") if target_lbl else ""}{predicate}：{new_val}'
                    body['knowledge_scope'] = _append_note(body.get('knowledge_scope'), note)
                    hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                elif _is_mood_op(predicate):
                    note = f'第{ch_idx}章章末心情（{predicate}）：{new_val}'
                    body['current_mood'] = f'第{ch_idx}章末：{new_val}'[:240]
                    hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                elif _is_physical_op(predicate):
                    note = f'第{ch_idx}章（{predicate}）：{new_val}'
                    body['physical_state'] = _append_note(body.get('physical_state'), note)
                    hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                else:
                    note = f'第{ch_idx}章（{predicate}）：{new_val}'
                    body['current_state'] = _append_note(body.get('current_state'), note)
                    hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                body['state_history'] = hist[-30:]

            # 4b. Auto-sync durable continuity anchors (marks, realms, traits, artifacts, deaths, promotions) to fact_ledger
            _ledger_pred_re = re.compile(
                r'(?:mark|印记|烙印|纹路|伤势|realm|境界|气血|特质|外貌|体貌|特征|weapon|artifact|'
                r'法宝|宝物|物品|身份|职位|possession|life_status|sect_status|legal_status|'
                r'physical_condition|death|rank|生死|持有|战利品|道具|令牌|功法)',
                re.IGNORECASE,
            )
            if predicate and new_val and _ledger_pred_re.search(predicate):
                try:
                    from nw.fact_ledger import upsert_fact_entry
                    ent_label = char_names.get(entity_id) or str(entity_id or '').strip()
                    entry_name = f'{ent_label}·{predicate}'[:48] if ent_label else str(predicate)[:48]
                    cat = (
                        'number'
                        if any(k in predicate.lower() for k in ('气血', '数值', '煞晶', '寿元', 'count', 'level'))
                        else 'term'
                    )
                    upsert_fact_entry(
                        store,
                        name=entry_name,
                        category=cat,
                        first_chapter=ch_idx,
                        reader_known=f'第{ch_idx}章锁定状态：{new_val}'[:260],
                        full_truth=f'{ent_label}（{predicate}）：{new_val}'[:360],
                        branch_id=str(snapshot.get('branch_id') or 'main'),
                        source_scene_id=scene_id,
                    )
                except Exception:
                    pass

            # 2. Objective / entity-level state change on a character card (ONLY when holder == WORLD or unspecified).
            if entity_id in char_ids and (holder == 'WORLD' or not holder):
                body = get_mut_body(entity_id, ch_idx)
                body['updated_at_chapter'] = ch_idx
                hist = list(body.get('state_history') or [])
                note = f'第{ch_idx}章（{predicate}）：{new_val}'
                if _is_mood_op(predicate):
                    body['current_mood'] = f'第{ch_idx}章末：{new_val}'[:240]
                elif _is_physical_op(predicate):
                    body['physical_state'] = _append_note(body.get('physical_state'), note)
                else:
                    body['current_state'] = _append_note(body.get('current_state'), note)
                if _LOCATION_PRED_RE.search(predicate):
                    body['last_known_location'] = new_val[:160]
                lc = _infer_lifecycle_update(predicate, new_val) if claim == 'fact' and holder == 'WORLD' else None
                if lc:
                    body['lifecycle_status'] = lc
                hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                body['state_history'] = hist[-30:]

            # 3. World card update when entity_id matches an active world card (update live current_state too!).
            if entity_id in world_ids:
                body = get_mut_body(entity_id, ch_idx)
                body['updated_at_chapter'] = ch_idx
                hist = list(body.get('state_history') or [])
                note = f'第{ch_idx}章（{predicate}）：{new_val}'
                body['current_state'] = _append_note(body.get('current_state'), note, max_len=500)
                if body.get('world_autonomous_events') is not None:
                    body['world_autonomous_events'] = _append_note(body.get('world_autonomous_events'), note, max_len=1600)
                hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                body['state_history'] = hist[-30:]

            # 4. Promise / foreshadow card progression on accepted chapters.
            if entity_id in promise_ids or str(op.get('op') or '') in ('advance_promise', 'introduce_promise'):
                if entity_id in promise_ids:
                    body = get_mut_body(entity_id, ch_idx)
                    note = f'第{ch_idx}章进展：{new_val}'
                    body['partial_payoff'] = _append_note(body.get('partial_payoff'), note)

    updates: list[dict[str, Any]] = []
    if not dirty:
        return updates

    settings = list(snapshot.get('settings', []))
    for cid, (raw_body, ch_idx) in sorted(dirty.items()):
        old_card = active_by_id[cid]
        validated = _body(old_card['kind'], raw_body)
        if validated == old_card['body']:
            continue
        new_ref = _append(store, {
            'card_id': cid,
            'kind': old_card['kind'],
            'origin': 'model',
            'body': validated,
            'source_refs': old_card.get('source_refs', []),
        }, old_card['version'])
        dec_id = uuid4().hex
        store.connection.execute(
            'INSERT INTO card_decisions VALUES (?,?,?,?,?,?)',
            (dec_id, new_ref.card_id, new_ref.version, 'approved',
             f'第{ch_idx}章定稿后自动更新卡片', now()),
        )
        settings = [row for row in settings if row['card_id'] != cid]
        settings.append({'card_id': new_ref.card_id, 'version': new_ref.version, 'decision_id': dec_id})
        updates.append({
            'card_id': cid,
            'kind': old_card['kind'],
            'old_version': old_card['version'],
            'new_version': new_ref.version,
            'chapter_index': ch_idx,
        })

    snapshot['settings'] = settings
    return updates
