"""Studio keeps the volume plan, each authored subplot and the approved schedule distinct."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from nw.studio.production_plans import design_label, volume_nodes, volume_part


def _arc():
    return dict(id='S2', title='[FAKE] 旧单', resolution='旧单归还', arc_status='收束',
                passages=[dict(story='[FAKE] 复核甲单。', phase='核对', pace='简写'),
                          dict(story='[FAKE] 找回乙单。', phase='归还', pace='展开')])


def test_retry_lookup_and_incomplete_volume_are_distinct():
    key = 'sixstep:volume_outline:3:'
    assert design_label(key + 'arc:2:kb1:jsonfix') == '第 3 卷 · 支线 2'
    assert volume_part(key + '9_16:allocate') == ('3', '9_16:allocate')
    assert volume_part('sixstep:volume_outline:3') is None
    steps = [dict(step_key=key + name, output={'task_id':name}, status='DONE') for name in
             ('sub1_story', 'stage_edit', 'arc:1', 'arc:1:kb1:jsonfix', 'arc:2')]
    results = {'sub1_story': {'title':'[FAKE] 旧铺'}, 'stage_edit': {'changes':[]},
               'arc:1': {'kb_query':'核对旧单'}, 'arc:1:kb1:jsonfix': _arc(), 'arc:2': {'kb_query':'核对'}}
    original = deepcopy(results)
    assert volume_nodes(dict(id='j', status='DONE'), steps[:2], results) == []
    job = dict(id='j', status='BLOCKED', step=key + 'arc:2:kb1')
    nodes = volume_nodes(job, steps, results)
    assert [n['substep'] for n in nodes] == ['sub1_story', 'stage_edit', 'arc:1', 'arc:2']
    assert [n['status'] for n in nodes] == ['done', 'done', 'done', 'blocked']
    assert nodes[-1]['output'] is None
    arc, = nodes[2]['output']['members'][0]['body']['sub_arcs']
    assert arc['story'] == '[FAKE] 复核甲单。\n\n[FAKE] 找回乙单。'
    assert [p['id'] for p in arc['passages']] == ['S2.1', 'S2.2']
    assert arc['status'] == '收束' and 'arc_status' not in arc
    assert results == original


@pytest.mark.parametrize('interrupt', [False, True])
def test_saved_volume_and_each_request_survive_reopen(tmp_path, monkeypatch, interrupt):
    import test_studio_opening_progress as studio
    from six_step_fixture import GenResult
    from test_studio_world_design import _volume
    from nw.studio.production import ProductionService

    book = studio._book(tmp_path, monkeypatch, studio._development('[FAKE] 核单'))
    original = ProductionService._design_inputs

    def confirm_volume(*args, **kwargs):
        inputs = original(*args, **kwargs)
        inputs['confirm_steps']['volume_outline'] = True
        return inputs

    monkeypatch.setattr(ProductionService, '_design_inputs', staticmethod(confirm_volume))
    volume, chapters = _volume()
    volume['volume_stages'][0].pop('secret_ids')
    volume['chapter_splits'][0].pop('world_reveals')
    overview = {k:v for k,v in volume.items() if k != 'chapter_splits'}
    overview['sub_arcs'] = [{'id':'S2', 'title':'[FAKE] 旧单'}]
    volume['arc_schedule'] = [dict(passage_id='S2.1', chapters=[2]), dict(passage_id='S2.2', chapters=[5])]
    book.model.replies.extend([overview, _arc()])
    if interrupt:
        book.model.replies.append(GenResult('', 'error', {}, None, {'http_status':504}))
    book.model.replies.extend([volume, chapters])
    result = book.confirm_card()
    for _ in range(2):
        assert result['status'] == 'WAITING', result['reason']
        result = book.decide(result['gates'][0]['step'], 'approve')
    if interrupt:
        assert result['status'] == 'BLOCKED', result['reason']
        partial = [n for n in result['tree'][0]['children'] if n.get('stage') == 'volume_outline']
        assert [n['status'] for n in partial] == ['done', 'done', 'blocked', 'pending']
        assert partial[-1]['output'] is None and partial[-2]['output'] is None
        calls = len(book.model.calls)
        book.reopen()
        book.app.run(book.ident, {}, retry=True)
        result = book.progress()
        assert len(book.model.calls) == calls + 2
    assert result['status'] == 'WAITING', result['reason']
    book.reopen()
    snapshot = book.progress()
    nodes = [n for n in snapshot['tree'][0]['children'] if n.get('stage') == 'volume_outline']
    assert [n.get('substep') for n in nodes] == ['sub1_story', 'arc:1', 'arrange', None]
    assert [n['status'] for n in nodes] == ['done', 'done', 'done', 'waiting']
    _, arc, schedule, saved = (node['output']['members'][0]['body'] for node in nodes)
    assert 'chapters' not in arc['sub_arcs'][0]
    assert schedule['arc_schedule'] == volume['arc_schedule']
    assert saved == snapshot['gates'][0]['target']['volume_outline']['body']
    assert saved['sub_arcs'][0]['story'] == arc['sub_arcs'][0]['story']
    assert saved['sub_arcs'][0]['status'] == '收束'
    assert saved['sub_arcs'][0]['chapters'] == [2, 5]
    assert saved['chapter_splits'][4]['arc_passage_ids'] == ['S2.2']
    assert any(row['summary'].startswith('第 1 卷 · 支线 1') for row in snapshot['logs'])


@pytest.mark.skipif(not shutil.which('node'), reason='Node unavailable')
def test_author_export_keeps_original_text_ids_and_labels_without_secrets():
    script = Path(__file__).resolve().parents[1] / 'src/nw/studio/static/js/components/PlanArtifacts.js'
    js = r"""
      import assert from 'node:assert/strict';
      const {planArtifacts} = await import(ARTIFACTS);
      const arc = ARC;
      arc.chapters = [17, 19];
      arc.passages.forEach((p,i) => Object.assign(p, {id:arc.id+'.'+(i+1), chapters:[arc.chapters[i]]}));
      arc.story = arc.passages.map(p => p.story).join('\n\n');
      const volume = {kind:'volume', body:{title:'旧单<复核>', sub_arcs:[arc], chapter_splits:[
        {chapter_index:17, mission:'许安<复核>旧单', phase:'重核', pace:'详写', arc_passage_ids:['S2.1'],
         sub_arc_ids:['S2'], world_reveals:[{secret_id:'H1',character_id:'reader',knowledge:'幕后真相'}]},
        {chapter_index:18, mission:'许安自行修复旧盏'},
        {chapter_index:19, mission:'交还旧单', phase:'解决', pace:'略写', arc_passage_ids:['S2.2']}
      ]}};
      volume.body.detailed_chapters = [{chapter_index:17, present_cast_ids:['C1'], main_event_ids:['M-7'], time_id:'T-5'}];
      const before = JSON.stringify(volume);
      const preview = planArtifacts({members:[volume]}, {authorReview:true});
      assert.ok(preview.includes('幕后真相') && preview.includes('许安&lt;复核&gt;旧单'));
      assert.equal(preview.split('复核甲单。').length, 2);
      const content = decodeURIComponent(preview.match(/href="data:text\/plain;charset=utf-8,([^"]+)"/)[1]);
      assert.ok(content.includes(arc.story));
      assert.ok(content.includes('章纲在场人物　C1') && content.includes('章纲主角事件　M-7') && content.includes('章纲时期　T-5'));
      for (const text of ['S2.1', 'S2.2', '17、19', '复核甲单。', '找回乙单。', '旧单归还', '重核',
                          '详写', '第18章', '许安自行修复旧盏', '第19章', '解决', '略写']) {
        assert.ok(content.includes(text), text);
      }
      assert.ok(!content.includes('幕后真相'));
      const general = planArtifacts({members:[volume]});
      assert.ok(!general.includes('幕后真相') && !general.includes('download='));
      assert.equal(JSON.stringify(volume), before);
      const schedule = {kind:'volume', body:{arc_schedule:[{passage_id:'S2.2', chapters:[19,21]}]}};
      const raw = planArtifacts({members:[schedule]});
      assert.ok(raw.includes('支线段落分配') && raw.includes('19、21') && raw.includes('S2.2'));
      const detail = planArtifacts({members:[{kind:'chapter', body:volume.body.chapter_splits[2]}]});
      assert.ok(detail.includes('支线段落') && detail.includes('S2.2') && detail.includes('节奏与详略'));
    """
    js = js.replace('ARTIFACTS', json.dumps(script.as_uri())).replace('ARC', json.dumps(_arc()))
    proc = subprocess.run(['node', '--input-type=module', '-'], input=js, encoding='utf-8', capture_output=True)
    assert proc.returncode == 0, proc.stderr
