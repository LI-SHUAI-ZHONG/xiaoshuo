"""Report which verified methods the six-step client can read."""
from typing import Any

from nw.materials.phase_routes import ORDER, POLICY
from nw.production_methods.matching import type_match
from nw.production_methods.sources import MethodReader
from nw.studio.catalog import canonical_types
from nw.studio.method_catalog import STAGES


def audit_downstream_handoff(
    library: Any, *, types: list[str] | tuple[str, ...] = (), book_id: str = '',
    planning_hierarchy: bool = False, active_tasks: list[str] | None = None,
) -> dict:
    type_ids = canonical_types(list(types))
    reader = MethodReader(library.workspace)
    by_step: dict[str, list[dict]] = {stage: [] for stage in ORDER}
    verified = reader.current_methods() if reader.db_path.is_file() else []
    count = 0
    world_ready = False
    for row in verified:
        body = row['body']
        if book_id and row['structure_origin']['book_id'] != book_id:
            continue
        if type_ids and not type_match(type_ids, body['type_tags']):
            continue
        if active_tasks is not None and not set(active_tasks).intersection(body['tasks']):
            continue
        stages = {out['stage'] for out in body['outputs']}
        if not stages or not stages <= set(ORDER):
            continue
        count += 1
        world_ready |= 'book' in body['scopes'] and any(
            out['stage'] == 'story_cards' and out['field'] == 'world_cards' for out in body['outputs']
        )
        entry = {'id': row['id'], 'version': row['version'], 'title': body['title']}
        for stage in stages:
            by_step[stage].append(entry)
    return {
        'policy': POLICY, 'type_ids': type_ids,
        'summary': {'receivable_methods': count, 'book_world_ready': world_ready,
                    'ready_steps': sum(bool(rows) for rows in by_step.values()), 'total_steps': len(ORDER)},
        'steps': [
            {'step_id': stage, 'name': STAGES[stage], 'receivable_count': len(methods),
             'receivable_methods': methods}
            for stage, methods in by_step.items()
        ],
    }
