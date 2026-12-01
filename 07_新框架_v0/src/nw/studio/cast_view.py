"""Accepted character appearances in the workbench scene."""
from nw.store import Store


def scene_cast_view(store: Store, scene: dict) -> dict:
    if not scene['in_branch_workbench'] or not scene['accepted_draft_id']:
        return {}
    from nw.materials.cast_appearances import accepted_scene
    slot = {'draft_id': scene['accepted_draft_id'], 'delta_id': scene['accepted_delta_id']}
    return {'accepted': accepted_scene(store, scene['id'], slot)}
