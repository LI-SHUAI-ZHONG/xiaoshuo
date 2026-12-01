"""Read prior clauses at their named consumer, retaining the complete versions in the input manifest."""
from nw.materials.phase_routes import ORDER
from nw.materials.semantic_application import output_value
from nw.task_models import content_sha256


POLICY = 'stage-upstream-named-consumer-v1'
INSTRUCTION = ('本次 inputs 内各上游 products._criteria 只展示指名本步的条款。读其实际产物、原值、'
               '运用层及 semantic_requirements 逐项承接。其他接收者的条款保存在原阶段冻结记录中。'
               '本步新产物仍须逐项核对本步的全部来源合同。')
_CONSUMERS = {*ORDER,'writer','review','acceptance'}
_PROSE = {'trigger','operation','result','verification'}


def project_for_consumer(packet: dict) -> tuple[dict,dict] | None:
    """Works with full or wire IDs. Decline to project when even one covered handoff cannot be checked."""
    stage = packet.get('stage')
    if stage not in ('static_relations','plot_design') or not isinstance(packet.get('inputs'),dict):
        return None
    requirements = packet.get('semantic_requirements')
    if not isinstance(requirements,list):
        return None
    try:
        expected = {(r['origin']['stage'],r['source_id'],r['clause_id']):r for r in requirements}
        if len(expected) != len(requirements):
            return None
        matched, counts, inputs = set(), {}, {}
        for origin, upstream in packet['inputs'].items():
            inputs[origin] = upstream
            body = upstream['products']
            before = body.get('_criteria',[])
            if not before:
                continue
            ref = upstream['ref']
            if not isinstance(before,list) or ref['stage'] != origin:
                return None
            retained, omitted = [], 0
            for criterion in before:
                source = criterion['source_id']
                clauses = criterion['clauses']
                if (not isinstance(clauses,list) or set(criterion)!={'source_id','contract_sha256','clauses','layer_application'}
                        or any(c['consumer'] not in _CONSUMERS or c['applicability'] not in
                               ('applies','not_applicable','source_unresolved') for c in clauses)):
                    return None
                clause_ids = {c['id'] for c in clauses}
                if len(clause_ids)!=len(clauses):
                    return None
                current = [c for c in clauses if c['consumer']==stage]
                omitted += len(clauses)-len(current)
                layer = criterion['layer_application']
                if not isinstance(layer,dict) or set(layer) not in (set(),_PROSE,{'bindings'}):
                    return None
                links = layer.get('bindings',[])
                if not isinstance(links,list) or any(link['clause_id'] not in clause_ids for link in links):
                    return None
                for clause in current:
                    if clause['applicability'] != 'applies':
                        continue
                    key = (origin,source,clause['id'])
                    need = expected.get(key)
                    if (not need or key in matched or need['origin']!=ref or need['requirement']!=clause
                            or need['contract_sha256']!=criterion['contract_sha256']):
                        return None
                    values = [{'path':p,'value':output_value(p,body)} for p in clause['output_refs']]
                    bindings = [link for link in links if link['clause_id']==clause['id']]
                    if need['actual_inputs']!=values or need.get('network_layer_bindings',[])!=bindings:
                        return None
                    matched.add(key)
                if current:
                    ids = {c['id'] for c in current}
                    selected = {'bindings':[link for link in links if link['clause_id'] in ids]} if 'bindings' in layer else layer
                    retained.append({**criterion,'clauses':current,'layer_application':selected})
            if omitted:
                inputs[origin] = {**upstream,'products':{**body,'_criteria':retained}}
                counts[origin] = {'omitted_other_consumers':omitted,'retained_clauses':sum(len(r['clauses']) for r in retained)}
        if not counts or matched!=expected.keys():
            return None
        result = {**packet,'inputs':inputs}
        return result,{'policy':POLICY,'stage':stage,'origins':counts,
                       'full_input_sha256':content_sha256(packet),'view_sha256':content_sha256(result)}
    except (KeyError,IndexError,TypeError,ValueError,AttributeError,RecursionError):
        return None
