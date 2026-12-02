"""HTTP routes for structured production methods."""
from typing import Any


def get(library: Any, segs: list[str], query: dict) -> dict | None:
    def value(key: str, default: str = '') -> str:
        return query.get(key, [default])[0]

    if segs == ['kb', 'method-catalog']:
        return library.method_catalog()
    if segs == ['kb', 'step-blueprint']:
        from nw.studio.step_material_blueprint import build_step_blueprint
        return build_step_blueprint(library)
    if segs == ['kb', 'handoff-audit']:
        from nw.studio.downstream_handoff import audit_downstream_handoff
        return audit_downstream_handoff(library, types=[part for part in value('types').split(',') if part],
                                        book_id=value('book_id'))
    if segs == ['kb', 'approved-structures']:
        from nw.studio.corpus_methods import approved_structures_summary
        return {'structures': approved_structures_summary(library)}
    if segs == ['kb', 'methods']:
        return library.list_methods(task=value('task'), scope=value('scope'), stage=value('stage'),
            types=value('types').split(',') if value('types') else [], combo_id=value('combo_id'),
            status=value('status'), q=value('q'), limit=int(value('limit', '40')), offset=int(value('offset', '0')))
    if len(segs) == 3 and segs[:2] == ['kb', 'methods']:
        return library.get_method(segs[2], int(value('version')) if value('version') else None)
    return None


def post(library: Any, segs: list[str], body: dict) -> dict | None:
    if segs == ['kb', 'method-evidence']:
        return library.locate_method_evidence(body)
    if segs == ['kb', 'methods']:
        return library.save_method(body)
    if len(segs) == 3 and segs[:2] == ['kb', 'methods']:
        return library.save_method(body, segs[2])
    if len(segs) == 4 and segs[:2] == ['kb', 'methods'] and segs[3] == 'review':
        return library.review_method(segs[2], body)
    if len(segs) == 4 and segs[:2] == ['kb', 'methods'] and segs[3] == 'origin':
        return library.bind_method_origin(segs[2], body)
    return None
