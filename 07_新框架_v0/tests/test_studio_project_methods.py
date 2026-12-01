"""The desktop HTTP paths used to open a book and authorize its first two gates."""
import http.client
import json
from pathlib import Path
from threading import Thread

import pytest

from nw.studio.server import create_studio_server

from six_step_fixture import (
    DIRECTION_GATE, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, desktop_config, user_json,
)


@pytest.fixture
def desktop_api(tmp_path):
    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    server = create_studio_server(book.studio, port=0)
    book.app = server.production
    book.app.test_mode = True
    book.app.runtime_factory = lambda: (desktop_config(book.studio.workspace), model)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def request(method, path, body=None, origin=None):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        headers = {'Content-Type': 'application/json'}
        if origin:
            headers['Origin'] = origin
        try:
            conn.request(method, path, json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None,
                         headers=headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    try:
        yield request, book
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def test_http_saves_and_validates_project_card_before_direction_then_advances_to_chapter(desktop_api):
    request, book = desktop_api
    data = {'title': '隔离 HTTP 交接', 'idea': '核查两份互相冲突的收据。', 'chapter_count': 1,
            'design_mode': 'auto', 'genre_ids': ['GENRE_DUSHI'], 'direction_review': True}
    status, created = request('POST', '/api/novels', data)
    assert status == 201, created
    book.ident = created['novel']['id']
    prefix = f'/api/novels/{book.ident}'
    receipt = created['project_card']
    assert created['run']['status'] == 'PROJECT_CARD_SAVED'
    assert Path(receipt['path']).is_file()
    assert request('POST', f'{prefix}/run', {})[1]['status'] == 'PROJECT_CARD_REQUIRED'
    assert request('POST', f'{prefix}/confirm-project-card', {'sha256': 'wrong'})[0] == 400
    assert not book.model.calls

    status, started = request('POST', f'{prefix}/confirm-project-card', {'sha256': receipt['sha256']})
    assert status == 200 and started['status'] == 'RUNNING'
    direction = book.progress()
    page_status, page = request('GET', f'{prefix}/progress')
    gate, = page['gates']
    assert page_status == 200 and direction['job']['step'] == gate['step'] == DIRECTION_GATE
    chosen = gate['target']['candidates'][0]
    decision = {'token': gate['token'], 'action': 'approve', 'root': chosen['id'], 'reason': '确认隔离测试方向'}
    assert request('POST', f"{prefix}/gates/{gate['id']}", decision)[0] == 200

    assert book.progress()['job']['step'] == FINAL_GATE
    assert user_json(book.model.calls[1])['approved_direction']['candidate'] == chosen
    assert len(book.model.calls) == 9


def test_http_rejects_an_untrusted_creation_request(desktop_api):
    request, book = desktop_api
    status, _reply = request('POST', '/api/novels', {'title': '无授权创建'}, origin='https://foreign.example.test')
    assert status == 403
    assert not book.model.calls
