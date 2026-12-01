"""Ground a relation-clause exclusion in the author's cited inputs and its own frozen endpoint pair."""
import re

from nw.materials.phase_routes import product_ref


_GENERIC={'关系','对立','冲突','条件','人物','角色','目标','本案','本作','本书','故事','来源','之间','因此','通过',
          '已经','没有','事实','产生','存在','影响','构成','实际','不能','使用','需要','内容','可以','说明','项目'}


def _terms(text,reference,width):
    terms=set()
    for run in re.findall(r'[\u3400-\u9fff]+',text):
        for start in range(len(run)-width+1):
            for size in range(min(12,len(run)-start),width-1,-1):
                term=run[start:start+size]
                if term not in _GENERIC and term in reference:
                    terms.add(term)
                    break
    return {term for term in terms if not any(term!=other and term in other for other in terms)}


def _distinct(terms):
    return any(a not in b and b not in a for a in terms for b in terms)


def grounded(reason,source,obligation,value,upstream,context,input_refs):
    from nw.materials.semantic_application import _clause_text, input_value
    if not input_refs or not _clause_text(source,obligation):
        return False
    # Keep the affirmative story conflict separate from the explicitly disclaimed source device.
    split=re.search(r'(?:故事|情节|双方|本案)?(?:没有(?:人物|关于|出现)|并无|未发生|不存在)',reason)
    if not split:
        return False
    actual,absent=reason[:split.start()],reason[split.start():]
    if not _distinct(_terms(absent,obligation['value'],4)):
        return False
    try:
        cited=[input_value(ref,'static_relations',upstream,context) for ref in input_refs]
        frozen='\n'.join(x for x in cited if isinstance(x,str))
        if not _distinct(_terms(actual,frozen,3)):
            return False
        members={}
        for stage in ('world_design','character_design'):
            if stage in upstream:
                product_ref(upstream[stage])
                for m in upstream[stage]['products'].get('members',[]):
                    if isinstance(m,dict) and isinstance(m.get('body'),dict):
                        members[m['key']]=m['body']
        sid=source['source']['id']
        owned={ref.removeprefix('relation:') for use in value.get('_uses',[]) if use['source_id']==sid
               for ref in use.get('output_refs',[]) if isinstance(ref,str) and ref.startswith('relation:')}
        for rel in value.get('relations',[]):
            left,right=rel['source'],rel['target']
            if rel['id'] not in owned or left==right or left not in members or right not in members:continue
            # Independently require project-specific facts in the relation and its condition.
            relation={s for s in _terms(actual,rel['relation'],2) if s in frozen}
            condition={s for s in _terms(actual,rel['condition'],2) if s in frozen}
            if not relation or not condition or not _distinct(relation|condition):continue
            # Inspect story fields, never status tags, source metadata, or the clause's own testimony.
            body='\n'.join(x for actor in (members[left],members[right]) for k,x in actor.items()
                           if isinstance(x,str) and k in ('name','role','want','behavior','background','boundaries',
                                                          'independent_goal','scene_function','title','rule','limits'))
            for actor in (members[left],members[right]):
                casting=actor.get('casting') or {}
                quote=casting.get('need_quote')
                ref=casting.get('need_ref','')
                if isinstance(quote,str) and quote and ref.startswith('confirmed-direction:'):
                    from nw.materials.book_direction import stage_input as _direction_stage_input
                    _dir = _direction_stage_input(context, 'static_relations')
                    _cand = _dir.get('candidate', {}) if isinstance(_dir, dict) else {}
                    origin = _cand.get(ref.split(':', 1)[1], '') if isinstance(_cand, dict) else ''
                    if isinstance(origin, str) and quote in origin:
                        body += '\n' + quote
            if _terms(actual,body,4):
                return True
    except (ValueError,KeyError,TypeError):
        return False
    return False
