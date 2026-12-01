"""Recover redundant event-node links without changing the stage's usable references."""
from collections import Counter
import re

from nw.materials.template_support import strings, text
from nw.task_models import canonical


def _names_node(condition: str, node_id: str, node_ids: set[str]) -> bool:
    # Match complete identifiers in the model's statement, including lists in Chinese prose.
    # A longer real identifier takes precedence (e.g. e10, or two IDs in Chinese).
    ids = '|'.join(re.escape(key) for key in sorted(node_ids, key=len, reverse=True))
    pattern = rf'(?<![A-Za-z0-9_.:-])(?:event_node:)?({ids})(?![A-Za-z0-9_:-]|\.[A-Za-z0-9_])'
    # Accept explicit affirmative enumerations. Merely mentioning alternatives in the
    # same sentence cannot prove membership. Other prose remains intact for review.
    node_list = r'@(?:\s*(?:、|，|,|和|及|与|&|and)\s*@)*'
    listed_first = node_list + r'\s*(?:都|均|共同|分别)?(?:跟踪|追踪|承接|关联|绑定)(?:同一问题|同一悬念|这条关系|该关系|此绑定)?'
    label_first = r'(?:仅关联|关联事件|关联节点|适用节点|本关系适用于|linked events|applies to)\s*[:：]?\s*' + node_list
    for clause in re.split(r'[。；;\n]', condition):
        if '@' in clause or node_id not in re.findall(pattern, clause):
            continue
        statement = re.sub(pattern, '@', clause).strip().removesuffix('.')
        if re.fullmatch(listed_first + '|' + label_first, statement, re.IGNORECASE):
            return True
    return False


def without_redundant_binding_refs(stage: dict, delivered_ids: set[str]) -> dict | None:
    """Return a projection only if every displaced link already has an evidenced home."""
    if not isinstance(stage, dict) or stage.get('stage') != 'plot_design':
        return None
    products = stage.get('products')
    if not isinstance(products, dict):
        return None
    nodes = products.get('event_nodes')
    bindings = products.get('static_bindings', [])
    uses = products.get('_uses', [])
    if not all(isinstance(rows, list) for rows in (nodes, bindings, uses)):
        return None
    if not all(isinstance(row, dict) and text(row.get('id')) for row in [*nodes, *bindings]):
        return None
    node_ids = {row['id'] for row in nodes}
    by_id = {row['id']: row for row in bindings}
    if len(node_ids) != len(nodes) or len(by_id) != len(bindings):
        return None
    if not all(text(row.get('source_id')) and text(row.get('condition')) for row in bindings):
        return None
    refs_by_source = {}
    for use in uses:
        if not isinstance(use, dict) or not text(use.get('source_id')) or not strings(use.get('output_refs')):
            return None
        if use['source_id'] in refs_by_source:
            return None
        refs_by_source[use['source_id']] = set(use['output_refs'])
    binding_count = Counter(row['source_id'] for row in bindings)
    affected = [(i, row) for i, row in enumerate(nodes) if 'binding_refs' in row]
    if not affected:
        return None
    original = canonical(products)
    for index, node in affected:
        refs = node['binding_refs']
        if (not strings(refs) or len(set(refs)) != len(refs)
                or f'/event_nodes/{index}/binding_refs' in original):
            return None
        for ref in refs:
            binding = by_id.get(ref)
            if binding is None or binding['source_id'] not in delivered_ids:
                return None
            source_id = binding['source_id']
            outputs = refs_by_source.get(source_id, set())
            if 'relation:' + ref not in outputs:
                return None
            unique_event_use = (binding_count[source_id] == 1 and 'event_node:' + node['id'] in outputs
                                and {r for r in outputs if r.startswith('relation:')} == {'relation:' + ref})
            if not unique_event_use and not _names_node(binding['condition'], node['id'], node_ids):
                return None
    cleaned = [{k: v for k, v in row.items() if k != 'binding_refs'} for row in nodes]
    return {**stage, 'products': {**products, 'event_nodes': cleaned}}
