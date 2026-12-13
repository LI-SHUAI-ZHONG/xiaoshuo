"""Apply author-reviewed prose and state in one SQLite transaction."""
from dataclasses import asdict
import json
import logging
from uuid import uuid4

from nw.call_control import execution_lock
from nw.materials.scoped import check_scope_acceptance
from nw.store import Store, now
from nw.story_delta import check_delta, draft_ref, manifest_refs, prepare_delta, read_delta
from nw.story_dependencies import add_dependency
from nw.story_models import AcceptanceRequest, CardRef, StateDelta, StateHead
from nw.story_state import (baseline_for, branch_row, current_head, existing_commit, replay,
                            revision_state, selected_operations, text, write_revision)
from nw.task_models import Ref, canonical, content_sha256
from nw.tasks import read_input_manifest

__all__ = ['accept_batch', 'check_delta', 'prepare_delta', 'promote_branch', 'record_story_decision']


def record_story_decision(store: Store, action: str, targets: dict, reason: str) -> str:
    if action not in ('accept', 'promote', 'abandon') or not isinstance(targets, dict) or not text(reason):
        raise ValueError('A story decision requires an action, exact target and reason')
    ident = uuid4().hex
    if action == 'abandon':
        if len(targets) != 1 or not (set(targets) <= {'scene_id', 'run_id'} and all(map(text, targets.values()))):
            raise ValueError('Abandonment requires one legacy scene or run ID')
        key, value = next(iter(targets.items()))
        store.get(key[:-3], value)
        lock = f'run:{value}' if key == 'run_id' else f'flow:{value}:N5'
        with execution_lock(store, lock) as acquired:
            if not acquired:
                raise ValueError('Legacy operation is still running')
            _write_decision(store, ident, action, targets, reason)
    else:
        _write_decision(store, ident, action, targets, reason)
    return ident


def _write_decision(store: Store, ident: str, action: str, targets: dict, reason: str) -> None:
    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        if action == 'abandon' and store.managed_story():
            raise ValueError('Abandon legacy work before adopting the story')
        store.connection.execute('INSERT INTO story_decisions VALUES (?,?,?,?,?)',
                                 (ident, action, canonical(targets), reason, now()))


def _require_decision(store: Store, ident: str, action: str, targets: dict) -> None:
    row = store.connection.execute('SELECT action,targets_json FROM story_decisions WHERE id=?', (ident,)).fetchone()
    if row is None or row['action'] != action or row['targets_json'] != canonical(targets):
        raise ValueError('Author decision does not match these exact versions')


def _require_reviewed_delta(store: Store, delta: StateDelta) -> None:
    blockers = [item.explanation for item in check_delta(store, delta, project=False) if item.severity == 'hard']
    if blockers:
        raise ValueError('Unresolved state review: ' + '; '.join(blockers))


def _checked_deltas(store: Store, requests: list[AcceptanceRequest], expected_head: StateHead,
                    cast_index: dict) -> dict[str, StateDelta]:
    deltas = {}
    for request in requests:
        if request.scene_id in deltas or request.branch_id != expected_head.branch_id:
            raise ValueError('Batch must contain distinct scenes on the expected branch')
        draft = store._check_acceptable(request.draft_id)
        if draft.scene_id != request.scene_id:
            raise ValueError('Draft belongs to a different scene')
        delta = read_delta(store, request.delta_id)
        if ((delta.branch_id, delta.base_revision) != (expected_head.branch_id, expected_head.revision) or
                (delta.draft_id, delta.manifest_id) != (draft.id, request.manifest_id)):
            raise ValueError('Delta, manifest, draft and batch base must match')
        targets = {k: v for k, v in asdict(request).items() if k != 'decision_id'}
        _require_decision(store, request.decision_id, 'accept', targets)
        _require_reviewed_delta(store, delta)
        checks = []
        from nw.materials.cast_appearances import ONSTAGE, PREFIX
        for check in checks:
            if check['id'].startswith(PREFIX):
                cast_index[request.scene_id] = {'complete': True, 'onstage': sorted(
                    p['actor'] for p in check['people'] if p['mode'] in ONSTAGE)}
        deltas[request.scene_id] = delta
    check_scope_acceptance(store, list(deltas.values()), expected_head)
    return deltas


def _snapshot_dependencies(store: Store, snapshot: dict) -> dict[str, set[str]]:
    slots = snapshot['slots']
    edges = {scene_id: set() for scene_id in slots}
    for scene_id, slot in slots.items():
        if slot['delta_id'] is None:
            continue
        delta = read_delta(store, slot['delta_id'])
        manifest, _ = read_input_manifest(store, delta.manifest_id)
        for ref in manifest_refs(store, manifest, scene_id, current=False):
            if ref.kind == 'draft':
                source = store.get('draft', ref.id)
                other = slots.get(source.scene_id)
                matches = other is not None and other['draft_id'] == source.id
            elif ref.kind == 'delta':
                source = store.get('draft', read_delta(store, ref.id).draft_id)
                other = slots.get(source.scene_id)
                matches = other is not None and other['delta_id'] == ref.id
            else:
                continue
            if not matches:
                raise ValueError(f'Stale or missing scene dependency for {scene_id}')
            edges[scene_id].add(source.scene_id)
    return edges


def _topological(edges: dict[str, set[str]]) -> list[str]:
    pending = {scene_id: parents.copy() for scene_id, parents in edges.items()}
    result = []
    while pending:
        ready = sorted(scene_id for scene_id, parents in pending.items() if not parents)
        if not ready:
            raise ValueError('Cyclic scene dependencies')
        result.extend(ready)
        for scene_id in ready:
            del pending[scene_id]
        for parents in pending.values():
            parents.difference_update(ready)
    return result


def _write_events(store: Store, commit_id: str, scene_id: str, delta: StateDelta) -> None:
    for index, operation in enumerate(delta.operations):
        store.connection.execute('INSERT INTO story_events VALUES (?,?,?,?,?)',
                                 (f'{commit_id}:{scene_id}:{index}', commit_id, scene_id, delta.draft_id,
                                  canonical({'delta_id': delta.id, 'operation': operation})))


def _check_settings_for_delta(store: Store, snapshot: dict, delta: StateDelta,
                              *, later_card_updates: list[tuple[int, tuple[int, int] | None]] | None = None) -> None:
    draft = store.get('draft', delta.draft_id)
    if draft.scene_id in snapshot.get('stale_plan_scenes', []):
        raise ValueError('STALE_PLAN: retired design cannot be accepted on this branch')
    manifest, _ = read_input_manifest(store, delta.manifest_id)
    baseline = revision_state(store, StateHead(delta.branch_id, delta.base_revision))
    settings = {(card['card_id'], card['version']) for card in baseline['settings']}
    if settings != {(card['card_id'], card['version']) for card in snapshot['settings']}:
        position = _scene_position(store, draft.scene_id)
        later = [earliest for revision, earliest in (later_card_updates or ()) if revision > delta.base_revision]
        if not later or any(earliest is None or earliest < position for earliest in later):
            raise ValueError('Scene must be revalidated against the changed branch settings')
    for ref in manifest['card_refs']:
        if not isinstance(ref, dict) or (ref.get('card_id'), ref.get('version')) not in settings:
            raise ValueError('Frozen setting card is not pinned on this branch')


def _accept_in_transaction(store: Store, requests: list[AcceptanceRequest], head: StateHead,
                           commit_id: str, digest: str) -> tuple[StateHead, list[str]]:
    cast_index = {}
    deltas = _checked_deltas(store, requests, head, cast_index)
    before = revision_state(store, head)
    snapshot = {**before, 'slots': before['slots'].copy()}
    for scene_id, delta in deltas.items():
        _check_settings_for_delta(store, snapshot, delta)
        snapshot['slots'][scene_id] = {'draft_id': delta.draft_id, 'delta_id': delta.id}
        if scene_id in cast_index:
            snapshot['slots'][scene_id]['reviewed_cast'] = cast_index[scene_id]
    from nw.length_plan import approved_length_budgets, chapter_progress, draft_feedback
    budgets = approved_length_budgets(store, snapshot)
    for scene_id, delta in deltas.items():
        if budgets['scenes'] or budgets['chapters']:
            draft = store.get('draft', delta.draft_id)
            issues = draft_feedback(store, scene_id, snapshot, draft.text, budgets)
            if issues:
                raise ValueError('WORD_BUDGET: ' + '；'.join(issues))
            if scene_id in budgets['tiered_scenes'] and chapter_progress(store, scene_id, snapshot, budgets)['chapter_end']:
                from nw.chapter_break import require_break_review
                require_break_review(store, draft, delta.manifest_id)
    order = _topological(_snapshot_dependencies(store, snapshot))
    if head.branch_id == 'main':
        affected = promotion_impacts(store, before, snapshot)
        if affected:
            raise ValueError(f"Earlier changes require downstream dependency revalidation: {', '.join(affected)}")
        for scene_id, delta in deltas.items():
            if scene_id not in before['slots']:
                continue
            manifest, _ = read_input_manifest(store, delta.manifest_id)
            checked = {ident for ident, _ in manifest['candidate_delta_refs']}
            for earlier_id, earlier in deltas.items():
                if (_scene_position(store, earlier_id) < _scene_position(store, scene_id) and
                        earlier.id not in checked):
                    raise ValueError('Downstream dependency review must freeze the replacement delta')
    replay(baseline_for(store, head.branch_id), selected_operations(store, snapshot))
    from nw.card_updater import apply_post_acceptance_card_updates
    card_updates = apply_post_acceptance_card_updates(store, snapshot, deltas)
    if card_updates:
        snapshot['last_card_updates'] = card_updates
    # Auto-record zero-token long-range momentum, payoff rotation, golden-finger stage & cast attitude shifts
    try:
        from nw.cards import read_card
        from nw.momentum_ledger import record_chapter_momentum_in_tx
        active_by_id = {
            row['card_id']: read_card(store, CardRef(row['card_id'], row['version']))
            for row in snapshot.get('settings', [])
        }
        ch_deltas: dict[int, dict] = {}
        for sc_id, d in deltas.items():
            sc_obj = store.get('scene', sc_id)
            ch_obj = store.get('chapter', sc_obj.chapter_id)
            ch_deltas.setdefault(ch_obj.index, {})[sc_id] = d
        for ch_idx_m, sub_d in sorted(ch_deltas.items()):
            ch_card_m = active_by_id.get(f'chapter_{ch_idx_m}')
            record_chapter_momentum_in_tx(
                store,
                branch_id=head.branch_id,
                chapter_index=ch_idx_m,
                ch_body=(ch_card_m or {}).get('body'),
                deltas=sub_d,
                active_by_id=active_by_id,
            )
    except Exception as exc:
        logging.getLogger(__name__).warning('momentum_ledger update failed during accept_batch: %s', exc)
    result = StateHead(head.branch_id, head.revision + 1)
    write_revision(store, result, head.revision, commit_id, digest, snapshot)
    updated = [scene_id for scene_id in order if scene_id in deltas]
    for scene_id in updated:
        delta = deltas[scene_id]
        _write_events(store, commit_id, scene_id, delta)
        consumer = Ref('story_commit', commit_id, result.revision, digest)
        add_dependency(store, consumer, Ref('delta', delta.id, 1, delta.sha256))
        if head.branch_id == 'main':
            store._accept_in_transaction(delta.draft_id)
    return result, updated if head.branch_id == 'main' else []


def accept_batch(store: Store, requests: list[AcceptanceRequest], expected_head: StateHead,
                 commit_id: str, checkpoint: tuple[str, str, int] | None = None) -> StateHead:
    if not requests or not text(commit_id):
        raise ValueError('A nonempty batch and commit ID are required')
    if checkpoint is not None:
        from nw.novel_store import acceptance_checkpoint, checkpoint_input
        expected = checkpoint_input(requests, expected_head, commit_id)
    records = sorted((asdict(r) for r in requests), key=canonical)
    digest = content_sha256({'action': 'accept', 'head': asdict(expected_head), 'requests': records})
    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        existing = existing_commit(store, commit_id, digest)
        if existing:
            if checkpoint is not None:
                acceptance_checkpoint(store, checkpoint, expected, existing, existing=True)
            return existing
        if checkpoint is not None:
            acceptance_checkpoint(store, checkpoint, expected, None)
        if current_head(store, expected_head.branch_id) != expected_head:
            raise ValueError('STALE_HEAD')
        result, export = _accept_in_transaction(store, requests, expected_head, commit_id, digest)
        if checkpoint is not None:
            acceptance_checkpoint(store, checkpoint, expected, result)
    store._export_accepted(export)
    # L10 fix: automatically extract Chapter 1 calibration anchor upon core acceptance (not only via Studio UI)
    try:
        from nw.craft_evolution import auto_extract_chapter1_calibration_anchor
        auto_extract_chapter1_calibration_anchor(store, branch=expected_head.branch_id, force=False)
    except Exception as exc:
        logging.getLogger(__name__).warning('auto_extract_chapter1_calibration_anchor failed: %r', exc)
    return result


def _scene_position(store: Store, scene_id: str) -> tuple[int, int]:
    scene = store.get('scene', scene_id)
    return store.get('chapter', scene.chapter_id).index, scene.index


def promotion_impacts(store: Store, main: dict, candidate: dict) -> list[str]:
    earlier = main['slots']
    later = candidate['slots']
    changed = [key for key in set(earlier) | set(later) if earlier.get(key) != later.get(key)]
    settings_changed = main['settings'] != candidate['settings']
    first = min((_scene_position(store, key) for key in changed), default=None)
    stale_plan = set(candidate.get('stale_plan_scenes', []))
    return [key for key in earlier if key in stale_plan or key not in later or (
        earlier[key] == later[key] and (settings_changed or first is not None and _scene_position(store, key) > first))]


def _promotion_card_history(store: Store, head: StateHead) -> list[tuple[int, tuple[int, int] | None]]:
    """Identify version changes caused by accepting scenes in the same commit."""
    result = []
    previous = revision_state(store, StateHead(head.branch_id, 0))
    for revision, state in store.connection.execute("""SELECT revision,state_json FROM story_commits
            WHERE branch_id=? AND revision BETWEEN 1 AND ? ORDER BY revision""", (head.branch_id, head.revision)):
        current = json.loads(state)
        before = {row['card_id']: row['version'] for row in previous['settings']}
        after = {row['card_id']: row['version'] for row in current['settings']}
        if before != after:
            changed = {(ident, before.get(ident), after.get(ident))
                       for ident in before.keys() | after.keys() if before.get(ident) != after.get(ident)}
            accepted = [_scene_position(store, scene_id) for scene_id, slot in current['slots'].items()
                        if slot != previous['slots'].get(scene_id)]
            accepted_chapters = {chapter for chapter, _ in accepted}
            recorded = {(row['card_id'], row['old_version'], row['new_version'])
                        for row in current.get('last_card_updates', [])
                        if row['chapter_index'] in accepted_chapters}
            # A saved report can be copied into later snapshots. Requiring the
            # changed versions and newly accepted slots in this commit ties it
            # to the actual acceptance, including for older candidate books.
            earliest = min(accepted) if accepted and changed == recorded else None
            result.append((revision, earliest))
        previous = current
    return result


def _require_promotion_reviews(store: Store, head: StateHead, main: dict, candidate: dict,
                               updates: list[str], *,
                               card_history: list[tuple[int, tuple[int, int] | None]] | None = None) -> None:
    revisions = dict(store.connection.execute("""
        SELECT s.scene_id,c.revision FROM story_slots s JOIN story_commits c ON c.id=s.commit_id
        WHERE s.branch_id=?
    """, (head.branch_id,)))
    if card_history is None:
        card_history = _promotion_card_history(store, head)
    changed = {}
    for scene_id in updates:
        slot = candidate['slots'][scene_id]
        delta = read_delta(store, slot['delta_id']) if slot['delta_id'] else None
        if delta is None or delta.branch_id != head.branch_id:
            raise ValueError(f'Promotion needs revalidated state on this branch for {scene_id}')
        _check_settings_for_delta(store, candidate, delta, later_card_updates=card_history)
        changed[scene_id] = delta
    for scene_id, delta in changed.items():
        if scene_id not in main['slots']:
            continue
        manifest, _ = read_input_manifest(store, delta.manifest_id)
        frozen = {ident for ident, _ in manifest['candidate_delta_refs']}
        for prior_id, earlier in changed.items():
            if _scene_position(store, prior_id) >= _scene_position(store, scene_id):
                continue
            if (delta.base_revision < revisions[prior_id] and
                    (revisions[prior_id] != revisions[scene_id] or earlier.id not in frozen)):
                raise ValueError(f'Promotion needs revalidated downstream scene {scene_id}')


def promote_branch(store: Store, branch_id: str, expected_main: StateHead,
                   decision_id: str, commit_id: str) -> StateHead:
    if expected_main.branch_id != 'main' or not text(commit_id):
        raise ValueError('Promotion requires the main head and a commit ID')
    # Decision contents are immutable, so a retry can reproduce the original promotion hash.
    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        record = store.connection.execute('SELECT targets_json FROM story_decisions WHERE id=?', (decision_id,)).fetchone()
        if record is None:
            raise ValueError('Missing promotion decision')
        targets = json.loads(record[0])
        digest = content_sha256({'action': 'promote', 'branch': branch_id, 'main': asdict(expected_main),
                                 'decision': decision_id, 'targets': targets})
        previous = existing_commit(store, commit_id, digest)
        if previous:
            return previous
        candidate = current_head(store, branch_id)
        _require_decision(store, decision_id, 'promote',
                          {'candidate': asdict(candidate), 'expected_main': asdict(expected_main)})
        branch = branch_row(store, branch_id)
        if (current_head(store) != expected_main or branch['parent_branch_id'] != 'main' or
                branch['parent_at_fork'] != expected_main.revision):
            raise ValueError('STALE_HEAD: branch promotion requires the unchanged main head at fork')
        old, new = revision_state(store, expected_main), revision_state(store, candidate)
        impacts = promotion_impacts(store, old, new)
        if impacts:
            raise ValueError(f"Promotion needs revalidated scenes: {', '.join(impacts)}")
        _topological(_snapshot_dependencies(store, new))
        replay(baseline_for(store, branch_id), selected_operations(store, new))
        updates = [key for key, slot in new['slots'].items() if old['slots'].get(key) != slot]
        _require_promotion_reviews(store, candidate, old, new, updates)
        for key in updates:
            slot = new['slots'][key]
            store._check_acceptable(slot['draft_id'])
            _require_reviewed_delta(store, read_delta(store, slot['delta_id']))
        result = StateHead('main', expected_main.revision + 1)
        write_revision(store, result, expected_main.revision, commit_id, digest, new)
        for key in updates:
            slot = new['slots'][key]
            _write_events(store, commit_id, key, read_delta(store, slot['delta_id']))
            store._accept_in_transaction(slot['draft_id'])
    store._export_accepted(updates)
    return result
