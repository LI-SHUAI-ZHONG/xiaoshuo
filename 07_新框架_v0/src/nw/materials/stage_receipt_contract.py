"""Show the exact receipt IDs delivered to this stage, without duplicating source documents."""

_INPUTS = {'_receipts':'semantic_requirements', '_requirements':'method_requirements'}
# The first entry is a pointer into the new product. The second is a production reference.
_EXAMPLES = {
    'type_selection':('/selection/0/basis','selection'),
    'type_adaptation':('/adaptations/0/parameters/<参数名>','adaptation:<id>'),
    'world_design':('/members/0/body/rule','member:<卡key>'),
    'character_design':('/members/0/body/want','member:<卡key>'),
    'static_relations':('/relations/0/condition','relation:<关系id>'),
    'plot_design':('/event_nodes/0/completion_condition','event_node:<事件id>'),
    'event_design':('/candidates/0/event','event_candidate:<候选id>'),
    'action_design':('/candidates/0/action','action:<候选id>'),
    'scene_design':('/members/0/body/choice','scene:<场景key>'),
    'state_transition':('/transitions/0/action','scene:<场景key>'),
    'state_propagation':('/candidates/0/proposed_effect/<变化字段>','propagation:<候选id>'),
    'anchor_design':('/beats/0/observable','scene:<场景key>'),
    'expression_design':('/guidance/0/observable','scene:<场景key>'),
    'bind_scope':('/method_guidance/0/observable','guidance:<场景key>'),
}


def add_examples(products: dict, payload: dict) -> None:
    for field,input_key in _INPUTS.items():
        rows = payload.get(input_key)
        if rows:
            products[field] = [{'id':r['id'],'operation':'<填写本步的具体执行>',
                                'output_refs':['<填写本步的实际字段路径>' if field=='_receipts'
                                               else '<填写本步的实际成果编号>']} for r in rows]


def instructions(payload: dict) -> str:
    pointer,product = _EXAMPLES[payload['stage']]
    lines = []
    if payload.get('semantic_requirements'):
        lines.append(f'semantic_requirements 每个 id 原样写入一条 _receipts，勿抄 clause_id、source_id 或 origin。'
                     f'根据该项 requirement 及 actual_inputs 写本步执行；output_refs 从本步 products 根指到实质字段，'
                     f'如 {pointer}，序号、字段须与本次产物对应。')
    if payload.get('method_requirements'):
        lines.append(f'method_requirements 每个 id 原样写入一条 _requirements，operation 具体说明本步如何落实 constraint，'
                     f'output_refs 填本步生产成果编号，如 {product}，使用本次实际编号。')
    if lines:
        lines.append('每种回执只回 id、operation、output_refs。原件和整段上游产物已冻结，无需重抄。')
    return '\n'.join(lines)


def constrain_schema(products: dict, obligations: dict) -> None:
    """Original product validators still verify the chosen operation and its exact resulting field."""
    for name,rows in obligations.items():
        if rows is None:
            continue
        ids = [r['id'] for r in rows]
        field = products['properties'][name]
        field.update(minItems=len(ids),maxItems=len(ids))
        if ids:
            field['items']['properties']['id']={'type':'string','enum':ids}
            if name not in products['required']:
                products['required'].append(name)
