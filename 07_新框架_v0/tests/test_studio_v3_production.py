"""Production v3 regressions: real HTTP, persistent author choices and workflow gates."""
import http.client
import json
import threading
import time

import pytest

from nw.config import Config
from nw.llm.base import GenResult
from nw.project_card import project_card_reference, save_project_card
from nw.studio.api import StudioService
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.studio.production_inputs import freeze_wizard
from nw.studio.server import create_studio_server


@pytest.fixture
def app(tmp_path):
    studio = StudioService(tmp_path / 'data', config_path=tmp_path / 'missing.toml')
    library = LibraryService(studio.workspace)
    return ProductionService(studio, library)


def wizard(app):
    genre = app.library.genres()['genres'][0]
    return {'title': '回声', 'idea': '一个抄书员发现昨日的档案被改写。',
            'genre_ids': [genre['id'], genre['children'][0]['id']],
            'tone_ids': ['tone.TONE_SERIOUS'],
            'choices': [{'slot': 'tone', 'option_key': 'tone.TONE_SERIOUS'}]}


def test_wizard_saves_brief_and_project_card_before_any_job(app):
    created = app.create(wizard(app))
    assert created['run']['status'] == 'PROJECT_CARD_SAVED'
    novel = app.db.get(created['novel']['id'])
    assert novel['status'] == 'paused'
    assert novel['wizard']['tone_ids'] == ['TONE_SERIOUS']
    assert novel['wizard']['upgrade_snapshot']['version'] == 0
    with app.open_store(novel) as store:
        assert '抄书员' in store.briefs()[0].text
        assert not store.list('draft')
        assert store.connection.execute('SELECT COUNT(*) FROM novel_jobs').fetchone()[0] == 0
        reference = project_card_reference(store)['card']
        assert [row['id'] for row in reference['genres']] == wizard(app)['genre_ids']
        assert reference['preferences'][0]['id'] == 'TONE_SERIOUS'
    assert app.confirm_project_card(novel['id'], {'sha256': created['project_card']['sha256']})['status'] == 'CONFIG_REQUIRED'
    progress = app.progress(novel['id'])
    assert progress['status'] == 'CONFIG_REQUIRED'
    assert progress['current_stage'] == 'book_outline' and progress['job'] is None
    assert app.timeline(novel['id'])['events']
    with pytest.raises(ValueError, match='接受'):
        app.export(novel['id'])


def test_workbench_reports_the_current_gateway_timeout(app):
    class GatewayTimeout:
        name = 'fake'

        def generate(self, messages, **params):
            return GenResult('', 'error', {}, None, {'http_status': 504})

    config = Config('fake', '', 'test-gateway', '', 3, {}, app.studio.workspace)
    app = ProductionService(app.studio, app.library, test_mode=True,
                            runtime_factory=lambda: (config, GatewayTimeout()))
    created = app.create({**wizard(app), 'direction_review': True})
    ident = created['novel']['id']
    app.confirm_project_card(ident, {'sha256': created['project_card']['sha256']})
    app._workers[ident].join(timeout=5)
    progress = app.progress(ident)
    assert progress['status'] == 'BLOCKED'
    assert progress['current_stage'] == 'book_outline'
    assert progress['author_reason']['code'] == 'MODEL_GATEWAY_TIMEOUT'
    assert progress['next_action']['kind'] == 'retry'
    assert len(progress['job']['outputs']['steps']) == 1


@pytest.mark.parametrize('change', [
    {'idea': ''}, {'genre_ids': ['UNKNOWN']}, {'tone_ids': ['invented.tone']},
    {'choices': [{'slot': 'tone', 'option_key': 'tone.TONE_COMIC'}]},
    {'choices': [{'slot': 'tone', 'option_key': 'tone.TONE_SERIOUS', 'recommended': True}]},
])
def test_invalid_wizard_does_not_create_projects(app, change):
    with pytest.raises(ValueError):
        app.create({**wizard(app), **change})
    assert app.studio.list_projects() == []


def test_wrong_parent_and_three_secondary_types_are_rejected(app):
    genres = app.library.genres()['genres']
    for ids in ([genres[0]['id'], genres[1]['children'][0]['id']], [row['id'] for row in genres[:4]]):
        with pytest.raises(ValueError):
            freeze_wizard({**wizard(app), 'genre_ids': ids}, app.library)


@pytest.mark.parametrize('change,limit', [
    ({'tone_ids': ['TONE_SERIOUS', 'TONE_LIGHT', 'TONE_HUMOROUS'], 'choices': []}, '最多选 2 项'),
    ({'genre_ids': ['GENRE_XUANYI', 'SUB_XUANYI_02', 'GENRE_DUSHI', 'GENRE_XUANHUAN']}, '最多选 3 项'),
])
def test_wizard_enforces_the_same_selection_limits_before_creating(app, change, limit):
    with pytest.raises(ValueError, match=limit):
        app.create({**wizard(app), **change, 'design_mode':'manual'})
    assert not app.studio.list_projects()


@pytest.mark.parametrize('mode',['manual','auto'])
def test_wizard_keeps_its_saved_mode_and_default_budget(app, mode):
    created = app.create({**wizard(app), 'design_mode':mode})
    novel = app.db.get(created['novel']['id'])
    assert novel['wizard']['design_mode'] == mode
    assert novel['wizard']['tone_ids'] == ['TONE_SERIOUS']
    assert app.budget(novel['wizard'].get('call_budget')).context_char_limit == 150000
    assert novel['job_id'] is None
    assert novel['wizard']['workflow_policy'] == 'readable-six-step-v1'


def test_creation_and_concurrent_shelf_discovery_preserve_one_identity(app, monkeypatch):
    def discover_during_creation(store, wizard):
        # This is after nw.db becomes readable, before create() returns.
        listing = app.list()['novels']
        assert len(listing) == 1
        assert listing[0]['wizard']['tone_ids'] == ['TONE_SERIOUS']
        project = app.studio.list_projects()[0]
        # Another process may have captured an older list of registered dirs.
        assert app.db.add(project['id'], project['dir_name'], '旧快照的导入标题', {'imported': True}) is False
        return save_project_card(store, wizard)
    monkeypatch.setattr('nw.studio.production.save_project_card', discover_during_creation)
    created = app.create(wizard(app))
    novels = app.list()['novels']
    assert len(novels) == 1 and novels[0]['id'] == created['novel']['id']
    assert novels[0]['wizard']['idea'] == wizard(app)['idea']
    assert novels[0]['wizard']['tone_ids'] == ['TONE_SERIOUS']


def test_desktop_pause_keeps_finished_direction_checkpoint_without_starting_outline(tmp_path):
    from six_step_fixture import DIRECTION_GATE, DesktopBook, RecordingModel, book_replies

    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create()
    waiting = book.confirm_card()
    assert waiting['job']['step'] == DIRECTION_GATE
    result = book.app.pause(book.ident)

    assert result == {'job_id': waiting['job']['id'], 'status': 'PAUSED'}
    book.reopen()
    paused = book.progress()
    assert paused['job']['id'] == waiting['job']['id']
    assert paused['reason'] == 'AUTHOR_PAUSED'
    assert not book.cards()
    assert len(model.calls) == 1


def test_optional_sources_can_be_absent_but_project_card_still_gates_offline_run(tmp_path):
    from six_step_fixture import DIRECTION_GATE, DesktopBook, RecordingModel, book_replies

    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create()
    assert book.app.run(book.ident, {})['status'] == 'PROJECT_CARD_REQUIRED'
    assert not model.calls
    assert book.confirm_card()['job']['step'] == DIRECTION_GATE
    assert len(model.calls) == 1


def test_existing_project_is_visible_and_manual_drafts_are_archived(app):
    project = app.studio.create_project('existing', '旧书', brief_text='旧立项\n\n立项参数：\n{"target_words":120000}')
    chapter = app.studio.create_chapter('existing', 1, '初章')
    scene = app.studio.create_scene('existing', chapter['id'], 1, {'title': '开场'})
    draft = app.studio.save_manual_draft('existing', scene['id'], '作者手工正文。')
    listing = app.list()['novels']
    assert len(listing) == 1 and listing[0]['title'] == '旧书'
    assert listing[0]['words'] == 7
    assert app.detail(listing[0]['id'])['length_plan']['effective_target_words'] == 120000
    events = app.timeline(listing[0]['id'])['events']
    assert any(row['ref'].get('draft_id') == draft['draft']['id'] for row in events)
    assert len(app.list()['novels']) == 1
    other = app.studio.create_scene('existing', chapter['id'], 2, {'title': '另一场'})
    with pytest.raises(ValueError, match='不属于'):
        app.studio.get_draft('existing', other['id'], draft['draft']['id'])


def test_source_backed_current_book_accepts_and_exports_manuscript_beside_the_project_card(tmp_path, monkeypatch):
    from six_step_fixture import DRAFT, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, seed_corpus_references, user_json

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    seed_corpus_references(book.library, monkeypatch)
    book.start(chapter_count=1, genre_ids=['GENRE_XUANHUAN'])
    fields = user_json(book.model.calls[2])
    assert fields['corpus_method_references']
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
    book.reopen()

    txt, _ = book.app.export(book.ident, 'txt')
    md, _ = book.app.export(book.ident, 'md')
    with book.open() as store:
        card_file = store.data_file('成品', 'project_card.json')
        identity = json.loads(card_file.read_text(encoding='utf-8'))['project_id']
        assert identity == store.project().id
        assert DRAFT in txt and DRAFT in md
        assert card_file.with_name('全书.txt').read_text(encoding='utf-8') == txt
        assert card_file.with_name('全书.md').read_text(encoding='utf-8') == md
    assert book.app.finish(book.ident)['status'] == 'DONE'


def test_quality_does_not_apply_previous_review_to_new_manual_draft(app):
    from nw.models import Run
    from nw.store import now
    from nw.llm.base import GenResult
    app.studio.create_project('manual', '人工版本', brief_text='作者稿')
    chapter = app.studio.create_chapter('manual', 1, '第一章')
    scene = app.studio.create_scene('manual', chapter['id'], 1, {'title': '试稿'})
    old = app.studio.save_manual_draft('manual', scene['id'], '第一版作者稿')['draft']
    with app.studio._open_store('manual') as store:
        run = Run('review-fixture', scene['id'], 'review', 'author', 'manual-review-fixture', '{}',
                  json.dumps({'messages': [{'content': json.dumps({'draft': old})}]}), '{}', '', 'error', '{}', now(), '')
        store.add_run(run)
        store.finish_run(run.id, GenResult(json.dumps({'recommendation': 'pass', 'notes': '[FAKE] fixture'}),
                                          'complete', {}, 'isolated-review-fixture', {}))
    novel = app.list()['novels'][0]
    assert app.quality(novel['id'], scene['id'])['review']['draft_id'] == old['id']
    new = app.studio.save_manual_draft('manual', scene['id'], '第二版，尚未审稿')['draft']
    quality = app.quality(novel['id'], scene['id'])
    assert quality['draft_id'] == new['id'] and quality['review'] is None


def test_http_wizard_sse_and_mutation_origin(app):
    server = create_studio_server(app.studio, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_port
    def call(method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        connection.request(method, path, json.dumps(body) if body is not None else None,
                           headers or {'Content-Type': 'application/json'})
        response = connection.getresponse()
        result = response.status, json.loads(response.read())
        connection.close()
        return result
    stream = None
    try:
        status, genres = call('GET', '/api/genres')
        assert status == 200 and genres['counts']['sub'] == 425
        assert genres['selection_limits'] == dict(genre=3, tone=2, style=3, narration=30, world=30,
                                                   character=30, structure=2, hook=5)
        assert genres['default_budget']['context_char_limit'] == 150000
        status, profile = call('GET', '/api/wizard/setup-profile?types=GENRE_DUSHI')
        assert status == 200, profile
        assert profile['sections']['tones'] and profile['sections']['viewpoint_choices']
        assert all(row['stages'] == ['draft_chapter'] for row in profile['sections']['tones'])
        status, blueprint = call('GET', '/api/kb/step-blueprint')
        assert status == 200 and blueprint['summary']['total_steps'] == 6
        status, created = call('POST', '/api/novels', wizard(app))
        assert status == 201, created
        ident = created['novel']['id']
        progress = call('GET', f'/api/novels/{ident}/progress')[1]
        assert progress['status'] == 'PROJECT_CARD_SAVED'
        assert progress['current_stage'] is None and progress['job'] is None
        assert call('POST', f'/api/novels/{ident}/run', {})[1]['status'] == 'PROJECT_CARD_REQUIRED'
        legacy = created['novel']['project_dir']
        status, response = call('POST', f'/api/projects/{legacy}/jobs', {'mode': 'design'})
        assert status == 400 and 'PROJECT_CARD_REQUIRED' in response['error']
        status, response = call('POST', f'/api/novels/{ident}/confirm-project-card',
                                {'sha256': created['project_card']['sha256']})
        assert status == 200 and response['status'] == 'CONFIG_REQUIRED'
        progress = call('GET', f'/api/novels/{ident}/progress')[1]
        assert progress['status'] == 'CONFIG_REQUIRED'
        assert progress['current_stage'] == 'book_outline'
        assert progress['next_action']['kind'] == 'configure'
        bad = {'Content-Type': 'application/json', 'Origin': 'https://untrusted.example'}
        assert call('POST', f'/api/novels/{ident}/cancel', {}, bad)[0] == 403
        assert call('POST', f'/api/novels/{ident}/cancel', {}, {'Content-Type': 'text/plain'})[0] == 415
        stream = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        stream.request('GET', f'/api/novels/{ident}/events')
        response = stream.getresponse()
        assert response.getheader('Content-Type').startswith('text/event-stream')
        assert response.readline().strip() == b'event: progress'
        first = json.loads(response.readline().decode().removeprefix('data: '))
        assert first['novel_id'] == ident
        response.readline()
        started = time.monotonic()
        call('POST', f'/api/novels/{ident}/pause', {})
        assert response.readline().strip() == b'event: progress'
        changed = json.loads(response.readline().decode().removeprefix('data: '))
        assert changed['status'] == 'PAUSED'
        assert time.monotonic() - started < 1
    finally:
        if stream:
            stream.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
