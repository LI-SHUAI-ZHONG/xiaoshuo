"""Isolated production views of single- and multi-call world design."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from nw import story_order
from nw.studio.production_plans import design_label, opening_nodes


def _world():
    return {
        'world_outline': '[FAKE] 旧市的寄卖行共用一册总账。',
        'world_cards': [{'id':'market', 'title':'寄卖行', 'text':'寄卖铺代管旧货。',
                         'public_crisis':'月底停收，尚有旧单未清。'}],
        'world_secrets': [{'id':'S-1', 'world_id':'market', 'truth':'押印被<调换>',
                           'signs':'两张提单重号', 'condition':'比对两本旧册', 'known_by':'总行账房'}],
        'character_cards': [{'id':'clerk', 'name':'林和', 'role':'分行掌柜'}],
        'secret_knowledge': [{'secret_id':'S-1', 'character_id':'clerk',
                              'knowledge':'单号重复，原因不明', 'source':'上月回执'}],
        'character_relations': [],
    }


@pytest.mark.parametrize('split', [False, True])
@pytest.mark.parametrize('saved', [False, True])
def test_design_steps_keep_author_notes_away_from_character_cards(split, saved):
    source = _world()
    world = {key: source[key] for key in ('world_cards', 'world_secrets', 'world_outline')}
    results = {story_order.WORLD: world, story_order.CAST: {
        key: source[key] for key in ('character_cards', 'secret_knowledge')}}
    if split:
        results[story_order.SYNOPSIS] = {'world_outline': world.pop('world_outline')}
    steps = [dict(step_key=key, output={'task_id':key}, status='DONE') for key in results]
    if saved:
        # The frozen, approved version takes precedence over a raw response.
        results[story_order.WORLD] = {'world_cards': [{'text':'旧版'}]}
    book = {'body': {'opening_design': source}} if saved else None
    nodes = opening_nodes({'id':'book', 'status':'RUNNING'}, steps, book, results)
    complete = [node for node in nodes if node['status'] == 'done' and node['substep'] != 'opening_relations']
    if split:
        assert [n['label'] for n in complete] == ['世界总纲', '世界专项卡', '人物设计']
        assert complete[0]['output']['opening_design'] == {'world_outline':source['world_outline']}
    else:
        assert [n['label'] for n in complete] == ['世界设计', '人物设计']
        assert complete[0]['output']['opening_design']['world_outline'] == source['world_outline']
    data = complete[-2]['output']['opening_design']
    assert data['world_cards'] == source['world_cards']
    assert data['world_secrets'] == source['world_secrets']
    assert data['secret_knowledge'] == source['secret_knowledge']
    assert data['names'] == {'clerk':'林和'}
    assert complete[-1]['output']['opening_design'] == {'character_cards': source['character_cards']}
    assert source == _world()


def test_blocked_world_synopsis_cannot_complete_world_cards():
    key = story_order.SYNOPSIS + ':jsonfix'
    assert design_label(key) == '世界总纲'
    job = {'id':'book', 'status':'BLOCKED', 'step':key}
    nodes = opening_nodes(job, [], None, {})
    assert [n['label'] for n in nodes if n['status'] == 'blocked'] == ['世界总纲']
    assert all(n['output'] is None for n in nodes)


@pytest.mark.parametrize('split', [False, True])
def test_studio_records_world_calls_and_later_development(tmp_path, monkeypatch, split):
    import test_studio_opening_progress as studio
    import test_studio_outline_chain as chain
    from cast_design_fixture import opening_inputs
    from nw.studio.production import ProductionService

    source = _world()
    overview = source['world_outline']
    world, cast, relations = opening_inputs()
    world['world_cards'][0]['public_crisis'] = source['world_cards'][0]['public_crisis']
    world['world_secrets'] = source['world_secrets']
    cast['secret_knowledge'] = [dict(source['secret_knowledge'][0], character_id='char_lin')]
    segments = [{**item, 'secret_ids': ['S-1']} for item in studio.OUTLINE['story_segments']]
    monkeypatch.setattr(studio, 'OUTLINE', {**studio.OUTLINE, 'story_segments': segments})
    replies = [world, cast, relations]
    if split:
        extra = '多国势力约定的贸易体系允许异地寄卖。'
        monkeypatch.setattr(studio, 'CONTRACT', {**studio.CONTRACT,
                            'contract_summary': studio.CONTRACT['contract_summary'] + extra})
        world.pop('world_outline', None)
        replies.insert(0, {'world_outline': overview})
    else:
        world['world_outline'] = overview
    monkeypatch.setattr(chain, 'opening_inputs', lambda: replies)
    future = '旧单查清后，各行合并账册。'
    development = studio._development('[FAKE] 核清旧单')
    development['world_updates'] = [{'world_id':'market', 'world_autonomous_events':future}]
    book = studio._book(tmp_path, monkeypatch, development)
    if split:
        original = ProductionService._design_inputs

        def confirm_volume(*args, **kwargs):
            inputs = original(*args, **kwargs)
            inputs['confirm_steps']['volume_outline'] = True
            return inputs

        monkeypatch.setattr(ProductionService, '_design_inputs', staticmethod(confirm_volume))
        volume, chapters = _volume()
        book.model.replies.extend([volume, chapters])
    progress = book.confirm_card()
    assert progress['status'] == 'WAITING', progress['reason']
    gate, = progress['gates']
    opening = gate['target']['book_outline']['body']['opening_design']
    assert gate['target']['book_outline']['body']['story_segments'][0]['secret_ids'] == ['S-1']
    assert opening['world_outline'] == overview
    assert opening['world_secrets'] == world['world_secrets']
    assert opening['secret_knowledge'] == cast['secret_knowledge']
    assert 'world_development' not in opening['world_cards'][0]
    nodes = {n['substep']:n for n in progress['tree'][0]['children'] if n.get('substep')}
    assert ('world_outline' in nodes) == split
    world_data = nodes['opening_world']['output']['opening_design']
    assert world_data['names']['char_lin'] == '林和'
    assert world_data['secret_knowledge'] == opening['secret_knowledge']
    assert 'world_secrets' not in nodes['opening_cast']['output']['opening_design']
    with book.open() as store:
        limits = dict(store.connection.execute("""
            SELECT s.step_key, json_extract(t.manifest_json,'$.settings.params.max_tokens')
            FROM novel_steps s JOIN task_calls t ON t.id=json_extract(s.output_json,'$.task_id')
            WHERE s.step_key IN (?, ?)
        """, (story_order.WORLD, story_order.SYNOPSIS)))
    expected = [story_order.WORLD, story_order.SYNOPSIS] if split else [story_order.WORLD]
    assert limits == {key: 16384 for key in expected}
    book.reopen()
    assert book.progress()['gates'][0]['token'] == gate['token']
    result = book.decide(gate['step'], 'approve')
    assert result['status'] == 'WAITING', result['reason']
    cards = result['gates'][0]['artifacts']['members']
    market = next(c for c in cards if c['card_id'] == 'market')
    assert market['body']['world_development'] == future
    assert not {'world_secrets','secret_knowledge'}.intersection(market['body'])
    budget = result['job']['outputs']['budget']
    assert budget['used_calls'] == (8 if split else 7)
    assert (budget['max_calls'], budget['output_limit'], budget['context_char_limit']) == (40, 16384, 150000)
    if split:
        volume_gate = book.decide(result['gates'][0]['step'], 'approve')
        assert volume_gate['status'] == 'WAITING', volume_gate['reason']
        assert volume_gate['job']['outputs']['budget']['used_calls'] == 10
        book.reopen()
        snapshot = book.progress()
        node = next(n for n in snapshot['tree'][0]['children'] if n.get('stage') == 'volume_outline')
        rendered = node['output']['members'][0]['body']['chapter_splits']
        assert rendered == snapshot['gates'][0]['target']['volume_outline']['body']['chapter_splits']
        assert rendered[0]['world_reveals'][0]['character_id'] == 'reader'


def _volume():
    event = dict(event_id='P-char_xu-01', title='核单',
                 participants=[dict(cast_id='char_xu', mode='在场', action='核对寄卖单')])
    story = dict(title='[FAKE] 清仓', goal='找到失主', ending_shift='两份回执重号',
                 volume_stages=[dict(chapter_range='1-8', protagonist_journey='核对旧单',
                                     cast_events=[event], secret_ids=['S-1'])],
                 chapter_splits=[dict(chapter_index=n, mission=f'[FAKE] 重查寄卖单{n}') for n in range(1, 9)])
    story['chapter_splits'][0]['world_reveals'] = [dict(
        secret_id='S-1', character_id='reader', knowledge='回执有两份', source='原件与副本')]
    chapters = [dict(chapter_index=n, title=f'[FAKE] 核对{n}', story_time_and_span='清早', locations=['旧货铺'],
                     event_progression=f'[FAKE] 许安复核第{n}张收据。', chapter_gain_or_shift='发现重号',
                     cast_events=[event]) for n in range(1, 9)]
    return story, {'detailed_chapters': chapters}


@pytest.mark.skipif(not shutil.which('node'), reason='Node unavailable')
def test_review_drawer_separates_author_notes_and_later_world_development():
    scripts = Path(__file__).resolve().parents[1] / 'src/nw/studio/static/js'
    js = r"""
      import assert from 'node:assert/strict';
      const {showGate} = await import(DECISIONS);
      const {planArtifacts} = await import(ARTIFACTS);
      const opening_design = OPENING;
      const initial = JSON.stringify(opening_design);
      const book_outline = {kind:'plot', body:{text:'大纲原文', opening_design}};
      const output = {members:[book_outline]};
      const visible = planArtifacts(output);
      const author = planArtifacts(output, {authorReview:true});
      const notes = author.match(/<details class="details" data-author-world-notes>([\s\S]*?)<\/details>/)[1];
      for (const phrase of ['世界总纲','世界专项卡','月底停收','大纲原文']) {
        assert.ok(visible.includes(phrase));
        assert.equal(author.split(phrase).length, 2);
      }
      for (const phrase of ['押印被&lt;调换&gt;', '两张提单重号', '比对两本旧册', '总行账房',
                            '林和的知情范围', '单号重复，原因不明', '上月回执']) {
        assert.ok(!visible.includes(phrase));
        assert.ok(notes.includes(phrase));
        assert.equal(author.split(phrase).length, 2);
      }
      assert.ok(!author.includes('<调换>'));
      const body = {};
      globalThis.document = {querySelector: key => key === '#drawerBody' ? body : {open:true}, querySelectorAll:()=>[]};
      showGate({target:{kind:'book_outline_approval', book_outline}}, {});
      assert.ok(body.innerHTML.includes('data-author-world-notes'));
      assert.ok(body.innerHTML.includes('林和的知情范围'));
      const world = {...opening_design.world_cards[0], world_development:'归还失单后合并账册'};
      showGate({target:{kind:'story_cards_approval'}, artifacts:{members:[{kind:'world',body:world}]}}, {});
      assert.ok(body.innerHTML.includes('后续世界发展'));
      assert.ok(body.innerHTML.includes('归还失单后合并账册'));
      assert.ok(!body.innerHTML.includes('押印被'));
      assert.ok(!planArtifacts({members:[{kind:'world',body:world}]}).includes('归还失单后合并账册'));
      const volume_outline = {kind:'volume',body:{title:'清仓',chapter_splits:[
        {chapter_index:3, mission:'核对原件', world_reveals:[
          {secret_id:'S-1',character_id:'reader',knowledge:'回执有两份',source:'原件与副本'}
        ]},
        {chapter_index:4, mission:'清点寄卖品'},
        {chapter_index:5, mission:'追回押印', world_reveals:[
          {secret_id:'S-1',character_id:'clerk',knowledge:'押印被换过',source:'缺了一角的印泥'}
        ]}
      ]}};
      const original = JSON.stringify(volume_outline);
      const cards = [{kind:'character', card_id:'clerk', body:opening_design.character_cards[0]}];
      showGate({target:{kind:'volume_outline_approval',volume_outline}}, {project:{cards}});
      const preview = body.innerHTML.split('高级 · 节点原始记录')[0];
      for (const text of ['第 3 章', '仅读者获知', '回执有两份', '原件与副本', '第 5 章',
                          '林和获知', '押印被换过', '缺了一角的印泥']) {
        assert.equal(preview.split(text).length, 2);
      }
      const general = planArtifacts({members:[volume_outline]});
      assert.ok(general.includes('核对原件') && !general.includes('押印被换过'));
      assert.ok(!general.includes('world_reveals'));
      assert.equal(JSON.stringify(volume_outline), original);
      assert.equal(JSON.stringify(opening_design), initial);
    """
    js = js.replace('OPENING', json.dumps(_world(), ensure_ascii=False))
    js = js.replace('ARTIFACTS', json.dumps((scripts/'components/PlanArtifacts.js').as_uri()))
    js = js.replace('DECISIONS', json.dumps((scripts/'pages/studio-decisions.js').as_uri()))
    proc = subprocess.run(['node', '--input-type=module', '-'], input=js, encoding='utf-8', capture_output=True)
    assert proc.returncode == 0, proc.stderr
