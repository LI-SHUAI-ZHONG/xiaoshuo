"""Freeze static prerequisites before admitting a same-stage derived method."""
from copy import deepcopy

from nw.materials.phase_routes import phase_order, product_ref
from nw.task_models import content_sha256


POLICY = 'network-static-followup-v1'
BASIS_STAGE = 'static_relations_basis'
STAGE = 'static_relations'
DELTA_FIELDS = {'requirements', '_uses', '_excluded', '_criteria'}
RELATION_FIELDS = {'source', 'target', 'relation', 'condition'}


def basis_inputs(products: dict, basis: dict) -> dict:
    from nw.materials.semantic_application import require

    require(basis.get('stage') == STAGE and BASIS_STAGE not in products, 'invalid static relation basis stage')
    product_ref(basis)
    return {**products, BASIS_STAGE: {**basis, 'stage': BASIS_STAGE}}


def _source_rows(rows: list[dict], permitted: set[str]) -> dict[str, dict]:
    from nw.materials.semantic_application import require

    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get('source_id'), str)
                and row['source_id'] in permitted - result.keys(), 'static follow-up has an unoffered or duplicate source')
        result[row['source_id']] = row
    return result


def _related_requirements(use: dict, requirements: dict[str, tuple[int, dict]], ident: str) -> set[str]:
    from nw.materials.semantic_application import require

    refs = use.get('output_refs')
    require(isinstance(refs, list) and bool(refs) and all(isinstance(ref, str) for ref in refs)
            and len(set(refs)) == len(refs), 'static follow-up use needs exact new requirement references')
    claimed = set(refs)
    owned = {ref for ref, (_, row) in requirements.items() if row['source_id'] == ident}
    require(claimed == owned, 'static follow-up use must claim only its own actual requirements')
    return claimed


def _validate_applications(criterion: dict, own: set[str], requirements: dict[str, tuple[int, dict]],
                           relations: dict[str, dict]) -> None:
    raise RuntimeError('LEGACY_14_STEP_RETIRED: 旧版同阶段静态网二次跟进校验已退役，请使用新版六步工作流')


def merge_followup(basis: dict, delta: dict, sources: list[dict], products: dict, context: dict) -> dict:
    """Retired 14-step same-stage network follow-up merger."""
    raise RuntimeError('LEGACY_14_STEP_RETIRED: 旧版同阶段静态网二次跟进合入已退役，请使用新版六步工作流')


def verify_followup(record: dict, products: dict, sources: dict, context: dict, calls: list[dict]) -> dict:
    """Retired 14-step same-stage network follow-up verifier."""
    if 'static_relations_basis' not in record and 'static_relations_followup' not in record:
        return products
    raise RuntimeError('LEGACY_14_STEP_RETIRED: 旧版同阶段静态网二次跟进复核已退役，请使用新版六步工作流')
