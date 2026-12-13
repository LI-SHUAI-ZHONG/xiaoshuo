import json
import sqlite3
from types import SimpleNamespace

import pytest

from nw.substep_pipeline import compile_sub3b_briefing, normalize_volume_outline, volume_stage_display_text
from nw.task_models import content_sha256
from nw.volume_editing import apply_author_volume_revision, apply_volume_edits, read_volume_revision_source
from test_studio_v3_production import app, wizard


def test_stage_edit_keeps_causal_action_later_stages_and_derived_display_in_sync():
    story = normalize_volume_outline({'title':'失物', 'volume_stages':[
        {'protagonist_journey':'冬梅回村去找母亲。她挂好衣服，摆好雨鞋。看见门口那双旧靴，她才知道哥哥回来了。'},
        {'protagonist_journey':'冬梅留下来等哥哥。'},
    ]})
    edited = apply_volume_edits(story, {'edits':[{'stage':1, 'original':'她挂好衣服，摆好雨鞋。', 'replacement':''}]})
    assert edited['volume_stages'][0]['protagonist_journey'] == '冬梅回村去找母亲。看见门口那双旧靴，她才知道哥哥回来了。'
    assert edited['volume_arcs'][0]['growth_incentive'] == edited['volume_stages'][0]['protagonist_journey']
    assert edited['volume_stages'][1] == story['volume_stages'][1]
    assert '摆好雨鞋' in story['volume_stages'][0]['protagonist_journey']
    assert apply_volume_edits(story, {'edits':[]}) == story


def test_edit_preserves_author_written_arc_and_requires_an_actual_stage_passage():
    story = {'volume_stages':[{'protagonist_journey':'他拿到车票，决定返乡。'}],
             'volume_arcs':[{'title':'作者指定的另一条线'}], 'text':'作者批注留在这里。'}
    edited = apply_volume_edits(story, {'edits':[{'stage':1, 'original':'拿到车票，决定', 'replacement':'决定'}]})
    assert edited['volume_arcs'] == story['volume_arcs'] and edited['text'] == story['text']
    with pytest.raises(ValueError, match='唯一定位'):
        apply_volume_edits(story, {'edits':[{'stage':1, 'original':'车票过期了', 'replacement':''}]})


def test_author_revision_reaches_chapter_planning_and_pins_exact_volume():
    story = normalize_volume_outline({'volume_stages': [
        {'protagonist_journey': '见到车票上的名字，她决定返乡。她把车票收进夹层。'}]})
    story['text'] = volume_stage_display_text(story['volume_stages'])
    change = {'volume_index': 2, 'base_sha256': content_sha256(story), 'reason': '停在返乡的决定',
              'edits': [{'stage': 1, 'original': '她把车票收进夹层。', 'replacement': ''}]}
    adopted = apply_author_volume_revision(story, change, 2)
    assert apply_author_volume_revision(story, {**change, 'edits': []}, 2) is story
    briefing = compile_sub3b_briefing({'volume_index': 2}, adopted)
    assert '见到车票上的名字，她决定返乡。' in briefing and '夹层' not in briefing
    assert '夹层' in story['volume_stages'][0]['protagonist_journey']
    assert adopted['text'] == volume_stage_display_text(adopted['volume_stages'])
    for stale in ({**change, 'volume_index': 1}, {**change, 'base_sha256': content_sha256(adopted)}):
        with pytest.raises(ValueError, match='原候选指纹'):
            apply_author_volume_revision(story, stale, 2)


def test_revision_source_only_reads_completed_steps_from_nominated_job_at_same_head():
    request = {'head': {'branch_id': 'main', 'revision': 3}, 'brief_ref': {'version': 1}}
    source = {'job_id': 'original', 'story_task_id': 'story', 'edit_task_id': 'edit'}
    story = {'volume_stages': [{'protagonist_journey': '她决定返乡。'}]}
    results = {'story': story, 'edit': {'edits': []}}
    with sqlite3.connect(':memory:') as db:
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE novel_jobs(id, request_json)')
        db.execute('CREATE TABLE novel_steps(job_id, status, step_key, output_json)')
        db.execute('CREATE TABLE task_calls(id, budget_id, finish_reason, validation, result_json)')
        db.execute('INSERT INTO novel_jobs VALUES (?,?)', ('original', json.dumps(request)))
        for stage, task_id in [('sub1_story:kb1:jsonfix', 'story'), ('stage_edit', 'edit')]:
            db.execute('INSERT INTO novel_steps VALUES (?,?,?,?)', (
                'original', 'DONE', f'sixstep:volume_outline:1:{stage}', json.dumps({'task_id': task_id})))
            db.execute('INSERT INTO task_calls VALUES (?,?,?,?,?)',
                       (task_id, 'original', 'complete', 'VALID', json.dumps(results[task_id])))
        journal = SimpleNamespace(store=SimpleNamespace(connection=db), request=request)
        assert read_volume_revision_source(journal, 1, source) == story
        for wrong_source in ({**source, 'story_task_id': 'edit'}, {**source, 'edit_task_id': 'missing'}):
            with pytest.raises(ValueError, match='不属于指定卷'):
                read_volume_revision_source(journal, 1, wrong_source)
        db.execute("UPDATE task_calls SET budget_id='other-job' WHERE id='story'")
        with pytest.raises(ValueError, match='不属于指定卷'):
            read_volume_revision_source(journal, 1, source)
        for head in ({'branch_id': 'candidate', 'revision': 3}, {'branch_id': 'main', 'revision': 4}):
            journal.request = {**request, 'head': head}
            with pytest.raises(ValueError, match='分支修订'):
                read_volume_revision_source(journal, 1, source)


def test_studio_freezes_author_selection_only_on_requested_volume_job(app):
    created = app.create(wizard(app))
    book = created['novel']
    app.confirm_project_card(book['id'], {'sha256': created['project_card']['sha256']})
    revision = {'volume_index': 1, 'base_sha256': 'a' * 64, 'reason': '采用当前阶段', 'edits': []}
    with app.open_store(book) as store:
        def frozen(scope, **fields):
            job = app._new_job(app.db.get(book['id']), {'mode': 'design', 'scope': scope, **fields}, store)
            return json.loads(store.connection.execute(
                'SELECT request_json FROM novel_jobs WHERE id=?', (job,)).fetchone()[0])

        assert frozen('volume', author_volume_stage_revision=revision)['governance_inputs']['author_volume_stage_revision'] == revision
        assert 'author_volume_stage_revision' not in frozen('volume')['governance_inputs']
        with pytest.raises(ValueError, match='卷级设计任务'):
            frozen('chapter', author_volume_stage_revision=revision)
