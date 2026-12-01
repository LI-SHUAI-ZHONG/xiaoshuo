"""Resolve directed plot requirements against the products in their frozen stage."""
from collections import Counter
from copy import deepcopy
import re

from nw.task_models import canonical


_EVENT = re.compile(r'/event_nodes/(0|[1-9][0-9]*)')
_LEDGER = re.compile(r'/members/(0|[1-9][0-9]*)/body/candidate_ledger')


def _products(stage):
    if isinstance(stage, dict) and stage.get('stage') == 'plot_design':
        products = stage.get('products')
        if isinstance(products, dict):
            return products
    return {}


def _rows(value):
    return value if isinstance(value, list) else []


def _requirement_rows(products):
    for row in _rows(products.get('_requirements')):
        if isinstance(row, dict) and isinstance(row.get('output_refs'), list):
            yield row


def _index(match, rows):
    digits = match[1]
    if len(digits) <= len(str(len(rows))) and int(digits) < len(rows):
        row = rows[int(digits)]
        if isinstance(row, dict):
            return row
    return {}


def _key(row, field):
    value = row.get(field) if isinstance(row, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def plot_requirement_legacy_owner(stage):
    products = _products(stage)
    members = _rows(products.get('members'))
    keys = Counter(_key(row, 'key') for row in members)
    owners = {_key(_index(match, members), 'key')
              for row in _requirement_rows(products) for ref in row['output_refs']
              if isinstance(ref, str) and (match := _LEDGER.fullmatch(ref))}
    if len(owners) == 1:
        owner = owners.pop()
        if owner and keys[owner] == 1:
            return owner
    return None


def _contains(value, expected):
    if isinstance(value, dict):
        return ((value == expected and canonical(value) == canonical(expected))
                or any(_contains(item, expected) for item in value.values()))
    return isinstance(value, list) and any(_contains(item, expected) for item in value)


def _ledger_carrier(products, prior, owner, match, requirement):
    old_requirements = [row for row in _requirement_rows(prior) if row.get('id') == requirement.get('id')]
    if (not _key(requirement, 'id') or len(old_requirements) != 1
            or match[0] not in old_requirements[0]['output_refs']):
        return None
    old_rows = _rows(prior.get('members'))
    source = _index(match, old_rows)
    if (not owner or _key(source, 'key') != owner or not isinstance(source.get('body'), dict)
            or sum(_key(item, 'key') == owner for item in old_rows) != 1):
        return None
    ledger = source['body'].get('candidate_ledger')
    if not isinstance(ledger, dict) or not ledger:
        return None
    # Only search addressable plot products. A quotation in another receipt is not a delivery.
    carriers = []
    for collection, field, prefix in (('members', 'key', 'member'), ('event_nodes', 'id', 'event_node'),
                                      ('static_bindings', 'id', 'relation')):
        rows = _rows(products.get(collection))
        keys = Counter(_key(item, field) for item in rows)
        for row in rows:
            key = _key(row, field)
            if key and _contains(row, ledger):
                if keys[key] != 1:
                    return None
                carriers.append(f'{prefix}:{key}')
    for i, row in enumerate(_rows(products.get('directions'))):
        if _contains(row, ledger):
            carriers.append(f'direction:{i}')
    for field in ('promise_plan', 'reader_plan'):
        if _contains(products.get(field), ledger):
            carriers.append(field)
    return carriers[0] if len(carriers) == 1 else None


def project_plot_requirement_refs(stage, prior_stage=None):
    """Change only provable requirement references. Leave unsupported claims visible to validation."""
    products = _products(stage)
    result = deepcopy(stage)
    nodes = _rows(products.get('event_nodes'))
    ids = Counter(_key(row, 'id') for row in nodes)
    owner = plot_requirement_legacy_owner(stage)
    prior = _products(prior_stage)
    changed = False
    for row in _requirement_rows(_products(result)):
        for i, ref in enumerate(row['output_refs']):
            if not isinstance(ref, str):
                continue
            target = None
            if match := _EVENT.fullmatch(ref):
                node_id = _key(_index(match, nodes), 'id')
                if node_id and ids[node_id] == 1:
                    target = 'event_node:' + node_id
            elif match := _LEDGER.fullmatch(ref):
                target = _ledger_carrier(products, prior, owner, match, row)
            if target:
                row['output_refs'][i] = target
                changed = True
    return result if changed else None


def plot_requirement_ref_problem(stage):
    for row in _requirement_rows(_products(stage)):
        for ref in row['output_refs']:
            if not isinstance(ref, str):
                continue
            if _LEDGER.fullmatch(ref):
                return f"要求 {row.get('id')} 的引用 {ref} 尚未对应到能核实的现有产物"
            if _EVENT.fullmatch(ref):
                return f"要求 {row.get('id')} 的事件引用 {ref} 尚未转换成有效的事件 ID"
    return None
