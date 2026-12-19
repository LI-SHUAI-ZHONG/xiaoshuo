"""Book setup artifacts shown in the existing Studio tree."""
from html import escape
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from nw.book_direction_flow import CONFIRM, PROPOSE
from nw.novel_store import Journal
from nw.studio.api import StudioService
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.studio.production_views import _book_nodes
from nw.task_models import content_sha256
from nw.world_map import DESIGN_STEP, INITIAL_WORLD_STEP, MAP_STEP, WORLD_ROSTER_STEP, WORLD_SYSTEMS_STEP, save_world_map


OUTLINE = 'sixstep:book_outline'
CONTRACT = f'{OUTLINE}:sub1_contract'
BRIEF = {'contract_summary': '[FAKE] 立项简案'}
CONCEPT = {**BRIEF, 'positioning': '海岛悬疑', 'world_concept': '潮汐决定通行时间',
           'growth_route': '由见习水手成长为引航员', 'ending_concept': '查明失船原因'}
MAP_TEXT = {'text': '[FAKE] 海湾\n区域：北岛'}
INITIAL_WORLD = {'text': '[FAKE] 海湾\n\n  北岛 <潮祭> & 船社\n东港'}
WORLD_TEXTS = [
    (INITIAL_WORLD_STEP, 'initial_world', '世界初始设定', INITIAL_WORLD),
    (WORLD_SYSTEMS_STEP, 'world_systems', '题材专属设定', {'text': '[FAKE] 潮术\n\n  潮汐 & 潮位'}),
    (WORLD_ROSTER_STEP, 'world_roster', '势力与人物分布', {'text': '[FAKE] 船社\n  <船长>\n\n东港'}),
]
ATLAS = {
    'world_setting': '[FAKE] 海湾',
    'world_boundary': '外海',
    'world_map_tiers': [{'region_name': '北岛', 'parent_region': '海湾', 'position_and_neighbors': '隔海相望',
                         'boundary': '防波堤', 'connected_routes': '渡轮', 'core_features_and_entry_threshold': '查验船票'}],
    'locations': [{'location_name': '东港', 'region': '北岛', 'features': '客运', 'opening_hours': '日出开港'}],
    'faction_distribution': [{'faction_name': '北岛·商会', 'region': '北岛', 'core_interest_and_stance': '控制航线',
                              'rival_or_ally': '船社'}],
    'power_and_economy_rules': '港币结算',
    'social_system_and_hierarchy': '港务自治',
    'scarce_resources_map': '淡水井',
    'world_status_quo_and_crisis': '风暴将至',
    'local_customs': ['<潮祭>'],
}


def _start_book(tmp_path: Path, *, direction_review: bool = False) -> tuple[ProductionService, dict, str]:
    studio = StudioService(tmp_path / 'ws', config_path=tmp_path / 'missing.toml')
    app = ProductionService(studio, LibraryService(studio.workspace), test_mode=True)
    created = app.create({'title': '海湾', 'idea': '海岛调查', 'genre_ids': ['GENRE_XUANYI'],
                          'design_mode': 'manual', 'direction_review': direction_review})
    ident = created['novel']['id']
    app.confirm_project_card(ident, {'sha256': created['project_card']['sha256']})
    with app.open_store(created['novel']) as store:
        job = app._new_job(app.db.get(ident), {}, store)
    return app, created['novel'], job


@pytest.mark.parametrize('direction_review', [False, True])
def test_new_book_shows_contract_then_all_world_steps_and_outline(tmp_path: Path, direction_review: bool) -> None:
    app, novel, job = _start_book(tmp_path, direction_review=direction_review)
    candidate = {'id': 'island', 'text': '[FAKE] 一艘消失的船'}
    if direction_review:
        with app.open_store(novel) as store:
            journal = Journal(store, job)
            journal.reserve(PROPOSE, {})
            journal.move('RUNNING', PROPOSE)
        progress = app.progress(novel['id'], include_logs=False)
        assert progress['current_step'] == '1. 选定全书方向'
        with app.open_store(novel) as store:
            journal = Journal(store, job)
            journal.result(PROPOSE, 'DONE', {'parsed': candidate})
            journal.gate(CONFIRM, {'candidates': [candidate]},
                         lambda *_: {'action': 'approve', 'root': candidate['id'], 'reason': '确认'},
                         {'approve': 'novel_confirm'})

    with app.open_store(novel) as store:
        journal = Journal(store, job)
        journal.reserve(CONTRACT, {})
        journal.result(CONTRACT, 'DONE', {'parsed': CONCEPT})
        journal.reserve(DESIGN_STEP, {})
        journal.move('RUNNING', DESIGN_STEP)
    progress = app.progress(novel['id'], include_logs=False)
    parts = progress['tree'][0]['children']
    if direction_review:
        direction, *parts = parts
        assert direction['status'] == 'done'
        assert direction['output'] == {'candidates': [candidate], 'selected_id': candidate['id']}
    assert progress['current_step'] == '世界地图设计'
    expected = ['1A 全书立项', '世界地图设计', '世界地图', '世界初始设定', '题材专属设定', '势力与人物分布', '大纲']
    assert [node['label'] for node in parts[:7]] == expected
    assert [node['status'] for node in parts[:7]] == ['done', 'running'] + ['pending'] * 5
    assert parts[0]['output'] == {'members': [{'kind': 'book_contract', 'body': CONCEPT}]}

    with app.open_store(novel) as store:
        journal = Journal(store, job)
        journal.result(DESIGN_STEP, 'DONE', {'parsed': MAP_TEXT})
        save_world_map(journal, MAP_TEXT)
        journal.reserve(INITIAL_WORLD_STEP, {})
        journal.move('RUNNING', INITIAL_WORLD_STEP)
    progress = app.progress(novel['id'], include_logs=False)
    parts = progress['tree'][0]['children'][int(direction_review):]
    assert progress['current_step'] == '世界初始设定'
    assert [node['label'] for node in parts[:7]] == expected
    assert [node['status'] for node in parts[:7]] == ['done'] * 3 + ['running'] + ['pending'] * 3
    assert parts[2]['execution_mode'] == 'programmatic_save'

    with app.open_store(novel) as store:
        journal = Journal(store, job)
        for key, _, _, body in WORLD_TEXTS:
            if key != INITIAL_WORLD_STEP:
                journal.reserve(key, {})
            journal.result(key, 'DONE', {'parsed': body})
        journal.reserve(OUTLINE, {})
        journal.move('RUNNING', OUTLINE)
    progress = app.progress(novel['id'], include_logs=False)
    parts = progress['tree'][0]['children'][int(direction_review):]
    assert progress['current_step'] == '大纲'
    assert [node['label'] for node in parts[:7]] == expected
    assert [node['status'] for node in parts[:7]] == ['done'] * 6 + ['running']
    assert [node['output']['members'][0]['body'] for node in parts[3:6]] == [row[3] for row in WORLD_TEXTS]


@pytest.mark.parametrize('direction_review', [False, True])
def test_legacy_world_texts_follow_saved_map_before_direction_and_contract(tmp_path: Path, direction_review: bool) -> None:
    app, novel, job = _start_book(tmp_path, direction_review=direction_review)
    expected = ['世界地图设计', '世界地图', '世界初始设定', '题材专属设定', '势力与人物分布']
    if direction_review:
        expected.append('1. 选定全书方向')
    expected.extend(['1A 全书立项', '大纲'])
    with app.open_store(novel) as store:
        journal = Journal(store, job)
        journal.reserve(DESIGN_STEP, {})
        journal.result(DESIGN_STEP, 'DONE', {'parsed': MAP_TEXT})
        save_world_map(journal, MAP_TEXT)
        journal.move('RUNNING', MAP_STEP)
    parts = app.progress(novel['id'], include_logs=False)['tree'][0]['children']
    assert [part['label'] for part in parts[:len(expected)]] == expected
    assert [part['status'] for part in parts[:6]] == ['done', 'done'] + ['pending'] * 4
    for index, (key, stage, label, body) in enumerate(WORLD_TEXTS, 2):
        with app.open_store(novel) as store:
            journal = Journal(store, job)
            journal.reserve(key, {})
            journal.move('RUNNING', key)
        progress = app.progress(novel['id'], include_logs=False)
        parts = progress['tree'][0]['children']
        assert progress['current_step'] == label and progress['current_stage'] == 'book_outline'
        assert parts[index]['stage'] == stage
        assert [part['status'] for part in parts[:6]] == ['done'] * index + ['running'] + ['pending'] * (5 - index)
        with app.open_store(novel) as store:
            Journal(store, job).result(key, 'DONE', {'parsed': body})
    with app.open_store(novel) as store:
        journal = Journal(store, job)
        next_step = PROPOSE if direction_review else CONTRACT
        journal.reserve(next_step, {})
        journal.move('RUNNING', next_step)
    parts = app.progress(novel['id'], include_logs=False)['tree'][0]['children']
    assert [part['status'] for part in parts[2:6]] == ['done', 'done', 'done', 'running']
    for part, (_, stage, _, body) in zip(parts[2:5], WORLD_TEXTS, strict=True):
        assert part['output'] == {'members': [{'kind': stage, 'body': body}]}
        assert 'execution_mode' not in part


@pytest.mark.parametrize('atlas,step,has_initial', [
    (ATLAS, MAP_STEP, False), (MAP_TEXT, PROPOSE, False), (MAP_TEXT, PROPOSE, True),
    (MAP_TEXT, CONTRACT, False), (MAP_TEXT, CONTRACT, True),
])
def test_older_map_first_jobs_do_not_gain_pending_world_steps(atlas: dict, step: str, has_initial: bool) -> None:
    steps = [
        {'step_key': DESIGN_STEP, 'status': 'DONE', 'output': {'parsed': atlas}},
        {'step_key': MAP_STEP, 'status': 'DONE', 'output': {'world_macro_atlas': atlas}},
    ]
    if has_initial:
        steps.append({'step_key': INITIAL_WORLD_STEP, 'status': 'DONE', 'output': {'parsed': INITIAL_WORLD}})
    if step == CONTRACT:
        steps.append({'step_key': CONTRACT, 'status': 'STARTED', 'output': {}})
    parts = _book_nodes({'id': 'old', 'status': 'RUNNING', 'step': step}, steps, {})
    expected = ['world_map_design', 'world_map']
    if has_initial:
        expected.append('initial_world')
    assert [part['stage'] for part in parts] == expected + ['book_contract', 'book_outline']


def test_studio_shows_saved_map_before_outline_and_separate_from_design(tmp_path: Path) -> None:
    app, novel, job = _start_book(tmp_path)
    ident = novel['id']
    with app.open_store(novel) as store:
        journal = Journal(store, job)
        for key, body in [(CONTRACT, BRIEF), (DESIGN_STEP, ATLAS)]:
            journal.reserve(key, {})
            journal.result(key, 'DONE', {'parsed': body})
        journal.reserve(MAP_STEP, {'source_step': DESIGN_STEP, 'sha256': content_sha256(ATLAS)})
        journal.move('RUNNING', MAP_STEP)
    progress = app.progress(ident, include_logs=False)
    assert progress['current_stage'] == 'book_outline' and progress['current_step'] == '世界地图'
    children = progress['tree'][0]['children']
    assert [row['label'] for row in children[:4]] == ['1A 全书立项', '世界地图设计', '世界地图', '大纲']
    assert [row['status'] for row in children[:4]] == ['done', 'done', 'running', 'pending']
    assert children[2]['output'] is None and children[3]['output'] is None
    with app.open_store(novel) as store:
        journal = Journal(store, job)
        save_world_map(journal, ATLAS)
        journal.reserve(OUTLINE, {})
        journal.move('RUNNING', OUTLINE)
    progress = app.progress(ident, include_logs=False)
    assert len(progress['workflow_overview']['steps']) == 6
    contract, design, saved, outline, *rest = progress['tree'][0]['children']
    assert len({part['id'] for part in (contract, design, saved, outline)}) == 4
    assert contract['output']['members'][0]['body'] == BRIEF
    assert design['output']['members'][0]['body'] == ATLAS
    assert saved['status'] == 'done' and saved['execution_mode'] == 'programmatic_save'
    assert saved['output'] == {'title': '世界地图', 'world_macro_atlas': ATLAS}
    assert outline['status'] == 'running' and outline['output'] is None
    assert [part['stage'] for part in rest] == ['story_cards', 'volume_outline', 'chapter_card']


def test_only_valid_artifacts_render_after_repairs_and_queries() -> None:
    job = {'id': 'job', 'status': 'DONE'}
    steps = [
        {'step_key': key, 'status': 'DONE', 'output': {'task_id': task}}
        for key, task in [(CONTRACT, 'lookup'), (CONTRACT + ':kb1:jsonfix', 'contract'),
                          (DESIGN_STEP + ':jsonfix', 'design'), (OUTLINE, 'initial'),
                          (OUTLINE + ':upgrade1:jsonfix', 'upgrade'), (OUTLINE + ':stress_gate:v1', 'gate')]
    ]
    assert not _book_nodes(job, steps[3:4], {})
    results = {'lookup': {'kb_query': '材料'}, 'contract': CONCEPT, 'design': ATLAS, 'initial': {'text': '旧稿'},
               'upgrade': {'text': '[FAKE] 大纲修订稿'}, 'gate': {'verdict': 'pass'}}
    contract, design, outline = _book_nodes(job, steps, results)
    assert [part['output']['members'][0]['body'] for part in (contract, design, outline)] == [
        CONCEPT, ATLAS, results['upgrade']]
    waiting = _book_nodes({**job, 'status': 'BLOCKED', 'step': CONTRACT + ':kb1'}, steps[:1], results)
    assert waiting[0]['status'] == 'blocked' and waiting[0]['output'] is None
    assert all(node['status'] == 'pending' and node['output'] is None for node in waiting[1:])


@pytest.mark.skipif(not shutil.which('node'), reason='Node.js is only used to check the Studio component')
def test_map_component_preserves_legacy_fields_and_renders_world_texts_in_order() -> None:
    script = """
        import {planArtifacts} from './PlanArtifacts.js';
        import {readFileSync} from 'node:fs';
        const [atlas, texts] = JSON.parse(readFileSync(0, 'utf8'));
        console.log(JSON.stringify([
          planArtifacts({members:[{kind:'world_map_design', body:atlas}]}),
          planArtifacts({title:'世界地图', world_macro_atlas:atlas}),
          Object.entries(texts).map(([kind, body]) => planArtifacts({members:[{kind, body}]}, {stage:kind})),
          planArtifacts({members:[{kind:'plot', body: Object.fromEntries(Object.entries(texts).reverse())}]}, {stage:'book_outline'})
        ]));
    """
    texts = {stage: body for _, stage, _, body in WORLD_TEXTS}
    rendered = subprocess.run(
        ['node', '--input-type=module', '-e', script], input=json.dumps([ATLAS, texts]), capture_output=True,
        cwd=Path(__file__).resolve().parents[1] / 'src/nw/studio/static/js/components',
        check=True, encoding='utf-8',
    )
    design, saved, standalone, outline = json.loads(rendered.stdout)
    for html in (design, saved):
        for text in ('世界边界', '外海', '北岛', '方位与相邻区域', '渡轮', '客运', '东港', '日出开港', '北岛·商会',
                     '船社', '港币结算', '港务自治', '淡水井', '风暴将至', '&lt;潮祭&gt;'):
            assert text in html
        assert '<潮祭>' not in html
    assert outline.index('世界初始设定') < outline.index('题材专属设定') < outline.index('势力与人物分布')
    for html, (_, stage, label, body) in zip(standalone, WORLD_TEXTS, strict=True):
        assert html.count('[FAKE]') == 1
        for rendered_text in (html, outline):
            assert label in rendered_text and stage not in rendered_text
            assert rendered_text.count(f'<div class="prose">{escape(body["text"])}</div>') == 1
