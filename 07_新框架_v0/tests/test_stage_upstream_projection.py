from copy import deepcopy

import pytest

from nw.materials.phase_routes import product_ref
from nw.materials.semantic_handoff import handoffs_for
from nw.materials.stage_upstream_projection import project_for_consumer
from nw.task_models import content_sha256


def packet(stage):
    def clause(key,consumer,status):
        return {'id':key,'consumer':consumer,'applicability':status,'input_refs':['brief:/text'],
                'output_refs':['/members/0/body/role'] if status=='applies' else [],
                'reason':'[FAKE] 交班手续限制了核印人','operation':'[FAKE] 根据职责确认经手人',
                'observable':'[FAKE] 当班人递交原件','check':'[FAKE] 查出签收次序'}
    current = clause('a',stage,'applies')
    later = clause('b','writer','applies')
    unresolved = clause('c',stage,'source_unresolved')
    def binding(key):
        return {'clause_id':key,'trigger_ref':'brief:/text','result_ref':'/members/0/body/role'}
    body = {'members':[{'key':'Clerk','body':{'role':'[FAKE] 交班核印人'}}], '_excluded':[],
            '_criteria':[{'source_id':'method','contract_sha256':'contract','clauses':[current,later,unresolved],
                          'layer_application':{'bindings':[binding('a'),binding('b')]}}]}
    record = {'stage':'character_design','task_id':'cast','products':body,'sha256':content_sha256(body)}
    return {'stage':stage,'inputs':{'character_design':{'ref':product_ref(record),'products':body}},
            'semantic_requirements':handoffs_for(stage,{'character_design':record}),
            'source_contracts':[{'source_id':'method','source':'[FAKE] 当前工序原文'}],
            'semantic_requirement_sources':[{'id':'method','original_text':'[FAKE] 交班须由两人核印'}]}


@pytest.mark.parametrize(('stage', 'call'), [('volume_outline', 3), ('chapter_card', 4)])
def test_downstream_planning_receives_actual_cards_from_its_frozen_manifest(tmp_path, stage, call):
    import json

    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1)
    payload = user_json(model.calls[call])
    cast = {card['id']: card for card in payload['character_cards']}
    assert cast['ren']['text'] == book.cards()['ren']['body']['text']
    with book.open() as store:
        rows = store.connection.execute("SELECT package_json FROM input_manifests WHERE id LIKE 'sixstep:%'")
        assert any(json.loads(row[0]) == payload for row in rows), stage
    assert '_criteria' not in payload


@pytest.mark.parametrize('damage',['other_stage','missing_handoff','duplicate_handoff','clause_text','actual_value',
                                   'missing_binding','foreign_origin','new_criterion_field'])
def test_abstains_if_the_consumer_or_any_handoff_cannot_be_reconciled(damage):
    full = packet('static_relations')
    need = full['semantic_requirements'][0]
    if damage=='other_stage': full['stage']='scene_design'
    if damage=='missing_handoff': full['semantic_requirements'].clear()
    if damage=='duplicate_handoff': full['semantic_requirements'].append(need)
    if damage=='clause_text': need['requirement']['operation']='其他操作'
    if damage=='actual_value': need['actual_inputs'][0]['value']='其他人'
    if damage=='missing_binding': need['network_layer_bindings'].clear()
    if damage=='foreign_origin': need['origin']['task_id']='另一上游版本'
    if damage=='new_criterion_field': full['inputs']['character_design']['products']['_criteria'][0]['new_authority']=[]
    assert project_for_consumer(full) is None
