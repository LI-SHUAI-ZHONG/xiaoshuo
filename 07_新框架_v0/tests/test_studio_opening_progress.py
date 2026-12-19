"""Exercise the production client with isolated cards, job histories and recorded test replies."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from nw.studio.production import ProductionService
from nw.studio.production_plans import opening_nodes
from cast_design_fixture import enrich_cast, opening_inputs
from test_studio_outline_chain import SELECTED, OTHER, CONTRACT, OUTLINE, _outline_book


def _development(result):
    updates = []
    for person in opening_inputs()[1]['character_cards']:
        card = enrich_cast(person)
        event = dict(event_id='P-' + card['id'] + '-01', time_id='T-01', stage='认领',
                     action=result, effect='旧账已清')
        updates.append(dict(character_id=card['id'], arc_type=card['arc_type'],
                            arc_milestones=card['arc_milestones'], arc_direction=card['arc_direction'],
                            character_outline=dict(story=result, objective=card['want'], outlook='开铺',
                                                   personal_events=[event], encounters=[])))
    return {'character_outline_updates': updates}


def _book(tmp_path, monkeypatch, *extra, review=False):
    proposal = OTHER + '\n---\n' + SELECTED if review else SELECTED
    book = _outline_book(tmp_path, monkeypatch, [proposal, CONTRACT, OUTLINE, *extra], direction_review=review)
    original = ProductionService._design_inputs

    def confirm_both(*args, **kwargs):
        return {**original(*args, **kwargs), 'confirm_steps': {'book_outline': True, 'story_cards': True}}

    monkeypatch.setattr(ProductionService, '_design_inputs', staticmethod(confirm_both))
    return book


def test_opening_cards_have_separate_outputs_and_one_outline_gate(tmp_path, monkeypatch):
    book = _book(tmp_path, monkeypatch)
    result = book.confirm_card()
    assert result['status'] == 'WAITING', result['reason']
    assert result['job']['outputs']['budget']['output_limit'] == 16384
    nodes = result['tree'][0]['children']
    assert [n['label'] for n in nodes[:5]] == ['小说立项书', '全书设计', '世界设计', '人物设计', '初始人物关系']
    assert [n['status'] for n in nodes[:6]] == ['done'] * 5 + ['waiting']
    assert nodes[0]['output']['proposal'] == SELECTED
    assert nodes[1]['output']['contract']['contract_summary'] == CONTRACT['contract_summary']
    gate, = result['gates']
    assert gate['summary'] == '开篇设定与大纲待确认'
    assert result['next_action']['label'] == '确认开篇设定与大纲'
    saved = gate['target']['book_outline']['body']
    assert nodes[5]['output']['members'][0]['body'] == saved
    assert saved['text'] == OUTLINE['text']
    for node, field in zip(nodes[2:5], ['world_cards', 'character_cards', 'character_relations']):
        assert node['output']['opening_design'][field] == saved['opening_design'][field]
    assert any(log['summary'].startswith('人物设计 · ') for log in result['logs'])
    book.reopen()
    assert book.progress()['gates'][0]['token'] == gate['token']
    rejected = book.decide('sixstep:book_outline:confirm', 'reject')
    assert rejected['tree'][0]['children'][5]['status'] == 'rejected'
    assert rejected['next_design']['scope'] == 'book'
    assert 'book_outline' not in book.cards()
    assert not rejected['gates']


def test_repeated_development_rejection_keeps_approved_opening_and_each_card_version(tmp_path, monkeypatch):
    revisions = ['[FAKE] 初次核对', '[FAKE] 归还旧单', '[FAKE] 复核重号']
    book = _book(tmp_path, monkeypatch, *map(_development, revisions), review=True)
    direction = book.confirm_card()
    assert [n['status'] for n in direction['tree'][0]['children']].count('waiting') == 1
    first = book.choose_direction(1)
    initial = first['gates'][0]['target']['book_outline']['body']
    calls = len(book.model.calls)
    result = book.decide('sixstep:book_outline:confirm', 'approve')
    for index, expected in enumerate(revisions):
        assert result['status'] == 'WAITING', result['reason']
        assert len(book.model.calls) == calls + index + 1
        assert result['next_action']['label'] == '确认人物大纲与世界发展'
        gate, = result['gates']
        assert gate['step'] == 'sixstep:story_cards:confirm'
        assert 'artifacts' not in gate['target']
        cards = gate['artifacts']['members']
        assert any(c['kind'] == 'world' for c in cards)
        assert any(c['body'].get('character_outline', {}).get('story') == expected for c in cards)
        assert book.cards()['book_outline']['body'] == initial
        if index + 1 < len(revisions):
            rejected = book.decide(gate['step'], 'reject')
            assert rejected['next_design']['scope'] == 'book'
            assert rejected['next_action']['label'] == '重新制作人物大纲与世界发展'
            assert rejected['current_stage'] == 'story_cards'
            assert book.cards()['book_outline']['body'] == initial
            assert not any(c['kind'] in ('character', 'world') for c in book.cards().values())
            assert not rejected['gates']
            book.reopen()
            book.app.run(book.ident, {})
            result = book.progress()
    for group, expected in zip(result['tree'], reversed(revisions), strict=True):
        node = next(n for n in group['children'] if n.get('stage') == 'story_cards')
        assert any(c['body'].get('character_outline', {}).get('story') == expected
                   for c in node['output']['members'])


def test_book_and_volume_budget_isolated_from_chapter_jobs_and_custom_limits(tmp_path, monkeypatch):
    book = _book(tmp_path, monkeypatch)
    wizard = book.app.db.get(book.ident)['wizard']
    budget = book.app._job_budget
    for mode in ('design', 'write', 'revise'):
        assert budget(wizard, mode, 'chapter').output_limit == 4096
    custom = {**wizard, 'call_budget': {'output_limit': 2000, 'max_calls': 28}}
    for scope in ('book', 'volume'):
        assert budget(wizard, 'design', scope).output_limit == 16384
        assert budget({}, 'design', scope).output_limit == 4096
        assert budget(custom, 'design', scope).output_limit == 2000
        assert budget(custom, 'design', scope, {'output_limit': 3000}).output_limit == 3000
        assert budget(custom, 'design', scope).max_calls == 28
        assert budget(custom, 'design', scope, {'max_calls': 12}).max_calls == 12


def test_legacy_outline_does_not_claim_opening_design():
    steps = [{'step_key': 'sixstep:book_outline:sub1_contract', 'status': 'DONE', 'output': {}},
             {'step_key': 'sixstep:book_outline', 'status': 'DONE', 'output': {}}]
    nodes = opening_nodes({'id': 'legacy', 'status': 'DONE'}, steps, {'body': CONTRACT}, {})
    assert [node['label'] for node in nodes] == ['全书设计']


@pytest.mark.skipif(not shutil.which('node'), reason='Node unavailable')
def test_outline_in_browser_keeps_initial_design_separate_and_escaped():
    script = Path(__file__).resolve().parents[1] / 'src/nw/studio/static/js/components/PlanArtifacts.js'
    module = json.dumps(script.as_uri())
    js = """
        const {planArtifacts} = await import(MODULE);
        const opening_design = {
          world_cards:[{title:'规则',text:'只认原始单据'}],
          character_cards:[{id:'a',name:'许安'}, {id:'b',name:'林和'}],
          character_relations:[{character_id:'a',asymmetric_relations:[{target_id:'b',true_attitude:'<认真>'}]}]
        };
        const story = '重查旧账';
        const body = {title:'旧账', text:story, story_segments:[{story}], opening_design};
        const html = planArtifacts({members:[{kind:'plot',body}]});
        for (const text of ['只认原始单据','许安 对 林和','&lt;认真&gt;',story]) {
          if (html.split(text).length !== 2) throw new Error(text + ' in ' + html);
        }
        if (html.includes('<认真>') || html.includes('opening_design') || !body.opening_design) throw new Error(html);
        const character_outline = {story:'重查旧账', encounters:[{event_id:'X-1', main_event_ids:['M-1']}]};
        const card = planArtifacts({members:[{kind:'character',body:{name:'许安', character_outline}}]});
        for (const text of ['人物大纲','重查旧账','X-1','M-1']) if (!card.includes(text)) throw new Error(card);
    """.replace('MODULE', module)
    subprocess.run(['node', '--input-type=module', '-e', js], check=True, capture_output=True)
