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


_DEATH_HINT_RE = re.compile(r'(?:身死|死亡|毙命|气绝|殒落|伏诛|斩杀|格杀|被杀|断气|丧命|dead|killed)', re.IGNORECASE)
_RETIRED_HINT_RE = re.compile(r'(?:离去|远遁|隐退|退场|离开本域|调离|流放|retired|departed)', re.IGNORECASE)
_DORMANT_HINT_RE = re.compile(r'(?:dormant|暂离休眠|异地休眠|留守旧域|留在旧地|暂居旧域)', re.IGNORECASE)
_LOCATION_PRED_RE = re.compile(r'(?:location|地点|位置|身处|前往|抵达|落脚)', re.IGNORECASE)


def _infer_lifecycle_update(predicate: str, new_val: str) -> str | None:
    low_p = (predicate or '').casefold()
    blob = f'{predicate} {new_val}'
    if any(k in low_p for k in ('lifecycle', 'life_status', 'death', '生死', '存活')):
        if _DEATH_HINT_RE.search(blob):
            return 'dead'
        if _DORMANT_HINT_RE.search(blob):
            return 'dormant'
        if _RETIRED_HINT_RE.search(blob):
            return 'retired'
        if any(k in new_val.casefold() for k in ('active', '唤醒', '回归', '重逢')):
            return 'active'
    if _DEATH_HINT_RE.search(new_val) and any(k in low_p for k in ('physical', 'status', 'state', 'fate', '结局', '状态')):
        return 'dead'
    return None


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
            # 0c. Advance core character arc_milestones ONLY when this chapter genuinely hits that milestone's
            #     stage/trigger (preventing full-book milestones from all being marked done by Chapter 4!).
            arc_beat_txt = str(ch_body.get('arc_beat') or '').strip()
            if arc_beat_txt:
                _arc_stop = frozenset({
                    '主角', '开始', '完成', '阶段', '变化', '成长', '选择', '决定', '通过', '进入', '获得',
                    '成为', '面对', '解决', '发现', '必须', '能够', '自己', '他人', '对手', '局面', '处境',
                    '之后', '以后', '随后', '彻底', '最终', '逐步', '真正', '重新',
                })
                # Match strictly against chapter arc_beat + actual completed outcomes (exclude speculative chapter_payoff).
                evidence_blob = ' '.join(
                    x for x in (
                        arc_beat_txt,
                        str(ch_body.get('protagonist_arc_shift') or ''),
                        str(ch_body.get('consequence') or ''),
                        ' '.join(op_notes),
                    ) if x
                )

                def _milestone_reached(ms: dict[str, Any]) -> bool:
                    ms_txt = f"{ms.get('stage', '')} {ms.get('trigger', '')}".strip()
                    if not ms_txt or not evidence_blob:
                        return False
                    raw_words = re.findall(r'[\u4e00-\u9fff]{2,6}', ms_txt)
                    bigrams: set[str] = set()
                    for w in raw_words:
                        if w in _arc_stop:
                            continue
                        if len(w) <= 3:
                            bigrams.add(w)
                        else:
                            for bi in range(len(w) - 1):
                                tok = w[bi:bi + 2]
                                if tok not in _arc_stop:
                                    bigrams.add(tok)
                    if not bigrams:
                        return False
                    hits = sum(1 for tok in bigrams if tok in evidence_blob)
                    # Require at least 3 distinct domain tokens (or 2 for ultra-short milestones)
                    need = min(3, max(2, (len(bigrams) + 2) // 3))
                    if hits < need:
                        return False
                    # If the milestone names a concrete major completion verb (e.g. 夺得/反杀/筑基/败亡),
                    # require that verb (or an explicit completion synonym) to actually occur in the chapter outcome!
                    major_done_verbs = ('夺得', '反杀', '败亡', '筑基', '突破', '夺回', '夺魁', '复核', '清算', '撤旗', '破阵')
                    req_verbs = [v for v in major_done_verbs if v in ms_txt]
                    if req_verbs and not any(v in evidence_blob for v in req_verbs):
                        return False
                    return True

                matched_arc_cids: list[str] = []
                for cid in char_ids:
                    c_orig = active_by_id[cid]['body']
                    raw_arcs = c_orig.get('arc_milestones')
                    if not isinstance(raw_arcs, list) or not raw_arcs:
                        continue
                    cname = char_names.get(cid, '')
                    if cid in arc_beat_txt or (cname and cname in arc_beat_txt):
                        matched_arc_cids.append(cid)
                if not matched_arc_cids:
                    pov_cid = str(ch_body.get('pov') or '').strip()
                    if pov_cid in char_ids:
                        pov_arcs = active_by_id[pov_cid]['body'].get('arc_milestones')
                        if isinstance(pov_arcs, list) and pov_arcs:
                            matched_arc_cids.append(pov_cid)
                for cid in matched_arc_cids:
                    c_orig = active_by_id[cid]['body']
                    raw_arcs = c_orig.get('arc_milestones')
                    c_body = get_mut_body(cid, ch_idx)
                    c_body['updated_at_chapter'] = ch_idx
                    arcs = [dict(a) for a in (c_body.get('arc_milestones') or raw_arcs) if isinstance(a, dict)]
                    active_pos = next((i for i, a in enumerate(arcs) if a.get('status') == 'active'), None)
                    if active_pos is None:
                        active_pos = next((i for i, a in enumerate(arcs) if a.get('status') != 'done'), None)
                    hist = list(c_body.get('state_history') or [])
                    if active_pos is not None and _milestone_reached(arcs[active_pos]):
                        arcs[active_pos]['status'] = 'done'
                        arcs[active_pos]['chapter'] = ch_idx
                        arcs[active_pos]['note'] = arc_beat_txt[:180]
                        if active_pos + 1 < len(arcs) and arcs[active_pos + 1].get('status') != 'done':
                            arcs[active_pos + 1]['status'] = 'active'
                        c_body['arc_milestones'] = arcs
                        hist.append({
                            'chapter': ch_idx,
                            'summary': f"第{ch_idx}章达成弧光里程碑「{arcs[active_pos].get('stage', '')}」：{arc_beat_txt[:140]}",
                            'change': f"arc_milestone={arcs[active_pos].get('stage', '')}",
                        })
                    else:
                        hist.append({
                            'chapter': ch_idx,
                            'summary': f"第{ch_idx}章弧光进展：{arc_beat_txt[:140]}",
                            'change': 'arc_progress',
                        })
                    c_body['state_history'] = hist[-30:]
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
                if body.get('lifecycle_status') in ('unintroduced', 'dormant'):
                    body['lifecycle_status'] = 'active'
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
                elif any(tok in predicate.lower() for tok in ('ongoing_affairs', 'affair', '私事', '事务')):
                    body['ongoing_affairs'] = clip_clean_sentence(new_val, 300)
                else:
                    body['current_state'] = _append_note(body.get('current_state'), note)
                if _LOCATION_PRED_RE.search(predicate):
                    body['last_known_location'] = new_val[:160]
                lc = _infer_lifecycle_update(predicate, new_val)
                if lc:
                    body['lifecycle_status'] = lc
                elif body.get('lifecycle_status') in ('unintroduced', 'dormant'):
                    body['lifecycle_status'] = 'active'
                hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                body['state_history'] = hist[-30:]

            # 3. World card update when entity_id matches an active world card (update live current_state too!).
            if entity_id in world_ids:
                body = get_mut_body(entity_id, ch_idx)
                body['updated_at_chapter'] = ch_idx
                hist = list(body.get('state_history') or [])
                note = f'第{ch_idx}章（{predicate}）：{new_val}'
                body['current_state'] = _append_note(body.get('current_state'), note, max_len=500)
                hist.append({'chapter': ch_idx, 'summary': note, 'change': f'{predicate}={new_val}'})
                body['state_history'] = hist[-30:]

            # 4. Promise / foreshadow card progression on accepted chapters.
            if entity_id in promise_ids or str(op.get('op') or '') in ('advance_promise', 'introduce_promise'):
                if entity_id in promise_ids:
                    body = get_mut_body(entity_id, ch_idx)
                    note = f'第{ch_idx}章进展：{new_val}'
                    body['partial_payoff'] = _append_note(body.get('partial_payoff'), note)

        # 5. Track volume `sub_arcs` closure on accepted chapters so rolling 3U/3C never replay finished subplots!
        if volume_ids:
            latest_vid = sorted(volume_ids)[-1]
            v_orig = active_by_id.get(latest_vid, {}).get('body') or {}
            if isinstance(v_orig.get('sub_arcs'), list) and v_orig['sub_arcs']:
                closure_blob = ' '.join(
                    x for x in (
                        chapter_summary_note,
                        str((active_by_id.get(ch_cid, {}).get('body') or {}).get('subplot_progress') or '') if ch_cid else '',
                        ' '.join(op_notes),
                    ) if x
                )
                explicit_sub_ops = [
                    op for op in (delta.operations or [])
                    if any(tok in str(op.get('predicate') or '').lower() for tok in ('sub_arc', 'subplot', '支线'))
                ]
                _close_cues = ('已收束', '收束', '收口', '闭合', '完结', '落幕', '已了结', '结束', 'closed', 'completed')
                _cont_cues = ('跨卷', '延续', '未完', '待续', '尚未收束', '未收口')
                closure_clauses = [
                    cl.strip() for cl in re.split(r'[。；;！？!\n]+', closure_blob) if cl.strip()
                ]
                mutated_subs: list[dict[str, Any]] | None = None
                for idx_sa, sa in enumerate(v_orig['sub_arcs']):
                    if not isinstance(sa, dict):
                        continue
                    sa_id = str(sa.get('id') or '').strip()
                    sa_ttl = str(sa.get('title') or sa.get('name') or '').strip()
                    cur_st = str(sa.get('status') or '').strip()
                    if any(tok in cur_st for tok in ('已收束', '完结', 'closed', 'completed')):
                        continue
                    matched_close = False
                    matched_note = ''
                    for sop in explicit_sub_ops:
                        sent = str(sop.get('entity_id') or '').strip()
                        sval = _fmt(sop.get('new_value'))
                        if (sa_id and sent == sa_id) or (sa_ttl and (sa_ttl in sent or sa_ttl in sval)):
                            if any(c in sval.lower() for c in _close_cues) and not any(c in sval for c in _cont_cues):
                                matched_close = True
                                matched_note = sval
                                break
                    if not matched_close and closure_clauses:
                        for cl in closure_clauses:
                            hit_sa = (
                                (sa_ttl and len(sa_ttl) >= 2 and sa_ttl in cl)
                                or (sa_id and len(sa_id) >= 2 and re.search(rf'(?<![A-Za-z0-9_]){re.escape(sa_id)}(?![A-Za-z0-9_])', cl))
                            )
                            if hit_sa and any(c in cl.lower() for c in _close_cues) and not any(c in cl for c in _cont_cues):
                                matched_close = True
                                matched_note = cl
                                break
                    if matched_close:
                        if mutated_subs is None:
                            mutated_subs = [dict(x) if isinstance(x, dict) else x for x in v_orig['sub_arcs']]
                        mutated_subs[idx_sa]['status'] = f'已收束（第{ch_idx}章）'
                        mutated_subs[idx_sa]['closed_at_chapter'] = ch_idx
                        if matched_note:
                            mutated_subs[idx_sa]['actual_outcome'] = clip_clean_sentence(matched_note, 240)
                if mutated_subs is not None:
                    v_mut = get_mut_body(latest_vid, ch_idx)
                    v_mut['sub_arcs'] = mutated_subs

        # 6. Auto-advance 2C villain/NPC offscreen clock cards from accepted chapter `offscreen_clock_tick`
        # so offscreen clocks stay live across chapters even when strict POV prose did not witness them directly!
        clock_ids = [cid for cid in ('world_villain_schemes', 'world_independent_subplots') if cid in world_ids]
        if clock_ids:
            explicitly_ticked_clocks = {
                str(op.get('entity_id') or '').strip()
                for op in (delta.operations or [])
                if str(op.get('entity_id') or '').strip() in clock_ids
            }
            tick_txt = ''
            if ch_cid and ch_cid in active_by_id:
                tick_txt = str((active_by_id[ch_cid].get('body') or {}).get('offscreen_clock_tick') or '').strip()
            if not tick_txt and volume_ids:
                v_body_tick = active_by_id.get(sorted(volume_ids)[-1], {}).get('body') or {}
                for drow in (v_body_tick.get('detailed_chapters') or ()):
                    if isinstance(drow, dict) and str(drow.get('chapter_index') or '') == str(ch_idx):
                        tick_txt = str(drow.get('offscreen_clock_tick') or '').strip()
                        if tick_txt:
                            break
            if tick_txt and tick_txt not in ('无', '无。', '暂无', 'none', 'None'):
                villain_cues = ('反派', '阴谋', '暗算', '截杀', '施压', '灭口', '构陷', '勾结', '黑幕', '私货', '追查', '主谋')
                prefer_villain = any(tok in tick_txt for tok in villain_cues)
                target_clock = (
                    'world_villain_schemes'
                    if (prefer_villain and 'world_villain_schemes' in clock_ids)
                    else ('world_independent_subplots' if 'world_independent_subplots' in clock_ids else clock_ids[0])
                )
                if target_clock not in explicitly_ticked_clocks:
                    ck_body = get_mut_body(target_clock, ch_idx)
                    ck_body['updated_at_chapter'] = ch_idx
                    ck_note = f'第{ch_idx}章暗流推进：{clip_clean_sentence(tick_txt, 220)}'
                    ck_body['current_state'] = _append_note(ck_body.get('current_state'), ck_note, max_len=600)
                    ck_hist = list(ck_body.get('state_history') or [])
                    ck_hist.append({'chapter': ch_idx, 'summary': ck_note, 'change': f'offscreen_clock_tick={tick_txt[:120]}'})
                    ck_body['state_history'] = ck_hist[-30:]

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
