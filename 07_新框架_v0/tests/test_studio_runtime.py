from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event, Thread
import venv

import pytest

from nw.studio import runtime
from nw.studio.api import StudioService
from nw.studio.repository import RepositorySync
from nw.studio.server import create_studio_server


def test_open_page_assets_and_writes_match_its_backend(tmp_path, monkeypatch):
    static = tmp_path / 'static'
    static.mkdir()
    (static / 'index.html').write_text('version=__STUDIO_SOURCE_SHA256__', encoding='ascii')
    script = static / 'client.js'
    script.write_text('first page', encoding='ascii')
    monkeypatch.setattr('nw.studio.server.STATIC_DIR', static)
    server = create_studio_server(StudioService(tmp_path / 'workspace'), port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    conn = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
    try:
        script.write_text('changed on disk', encoding='ascii')
        conn.request('GET', '/')
        assert conn.getresponse().read().decode() == 'version=' + server.repository.loaded_source
        conn.request('GET', '/client.js')
        assert conn.getresponse().read() == b'first page'
        conn.request('POST', '/api/kb/methods', '{}', {'Content-Type':'application/json','X-Studio-Source':'old-page'})
        response = conn.getresponse()
        assert response.status == 409 and '重新载入页面' in json.loads(response.read())['error']
    finally:
        conn.close()
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_workbench_javascript_modules_link(tmp_path):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js is needed to check browser module imports')
    scripts = tmp_path / 'js'
    shutil.copytree(runtime.PROJECT / 'src/nw/studio/static/js', scripts)
    (tmp_path / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
    workbench = (scripts / 'pages/studio.js').as_uri()
    program = ('globalThis.innerWidth = 1024;'
               f'const page = await import({json.dumps(workbench)});'
               "if (typeof page.render !== 'function') process.exitCode = 1;")
    result = subprocess.run([node, '--input-type=module', '--eval', program],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(os.name != 'nt', reason='Windows desktop shortcut')
@pytest.mark.parametrize('use_venv', [False, True])
def test_shortcut_batch_passes_its_checkout_to_the_client(tmp_path, use_venv):
    launcher = runtime.PROJECT / '启动写作客户端.bat'
    project = tmp_path / '含空格 的仓库'
    module = project / 'src/nw'
    module.mkdir(parents=True)
    (module / '__init__.py').touch()
    (project / launcher.name).write_bytes(launcher.read_bytes())
    (module / '__main__.py').write_text(
        'import json, sys\nfrom pathlib import Path\n'
        'Path("argv.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")\n', encoding='utf-8')
    if use_venv:
        venv.EnvBuilder(with_pip=False).create(project / '.venv')
    env = {**os.environ, 'PATH': str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH']}
    result = subprocess.run(['cmd.exe', '/d', '/c', launcher.name], cwd=project, env=env,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    assert result.returncode == 0 and not result.stderr, result.stderr
    assert json.loads((project / 'argv.json').read_text(encoding='utf-8')) == [
        '--config', str(project / 'studio.config.toml'), 'studio', '--host', '127.0.0.1', '--port', '8767', '--open-browser']
    (module / '__main__.py').write_text('raise SystemExit(7)\n', encoding='utf-8')
    assert subprocess.run(result.args, cwd=project, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=20).returncode == 7


def test_desktop_reuses_matching_source_and_releases_only_an_idle_stale_backend(tmp_path, monkeypatch):
    project = tmp_path / 'client'
    source = project / 'src/nw/story.py'
    source.parent.mkdir(parents=True)
    source.write_text('# first', encoding='utf-8')
    service = StudioService(tmp_path / 'workspace')
    monkeypatch.setattr('nw.studio.repository.RepositorySync', lambda svc: RepositorySync(svc, project=project))
    server = create_studio_server(service, port=0)
    host, port = server.server_address
    closed = Event()

    def serve():
        try:
            server.serve_forever(poll_interval=.05)
        finally:
            server.server_close()
            closed.set()

    thread = Thread(target=serve, daemon=True)
    thread.start()
    try:
        old = runtime.identity(project, service, runtime.source_digest(project))
        assert runtime.reuse_desktop(host, port, old)
        with monkeypatch.context() as patch:
            patch.setattr(RepositorySync, 'prepare', lambda *_: pytest.fail('occupied port touched the workspace'))
            with pytest.raises(OSError):
                create_studio_server(service, host, port)
        with pytest.raises(ValueError, match='其他仓库'):
            runtime.reuse_desktop(host, port, {**old, 'workspace': str(tmp_path)})
        with pytest.raises(ValueError, match='拆解能力'):
            runtime.reuse_desktop(host, port, {**old, 'corpus_schema': 1})
        source.write_text('# second', encoding='utf-8')
        current = runtime.identity(project, service, runtime.source_digest(project))
        assert current['source_sha256'] != old['source_sha256']
        assert runtime._request(host, port, '/api/repository')[1]['restart_required']
        assert runtime._request(host, port, '/api/pipeline/simulate', {})[0] == 409
        server.production._workers['isolated-test'] = thread
        with pytest.raises(ValueError, match='正在运行'):
            runtime.reuse_desktop(host, port, current)
        del server.production._workers['isolated-test']
        assert not runtime.reuse_desktop(host, port, current)
        assert closed.wait(3)
        replacement = create_studio_server(service, host, port)
        worker = Thread(target=replacement.serve_forever, daemon=True)
        worker.start()
        try:
            assert runtime.reuse_desktop(host, port, current)
            catalog = runtime._request(host, port, '/api/corpus/catalog')[1]
            assert catalog['schema_version'] == current['corpus_schema']
            assert sorted(catalog['domains']) == current['domains']
        finally:
            replacement.shutdown()
            replacement.server_close()
            worker.join(3)
    finally:
        server.shutdown()
        thread.join(3)


def test_shortcut_refuses_the_shared_legacy_server_label():
    class Legacy(BaseHTTPRequestHandler):
        server_version = 'NovelWorkflowStudio/3.0'

        def do_GET(self):
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error":"legacy"}')

    server = ThreadingHTTPServer(('127.0.0.1', 0), Legacy)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(ValueError, match='已有服务缺少新版'):
            runtime.reuse_desktop(*server.server_address, {})
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


def test_desktop_update_and_restart_endpoint_and_post_update_full_refresh(tmp_path, monkeypatch):
    project = tmp_path / 'client_restart'
    source = project / 'src/nw/story.py'
    source.parent.mkdir(parents=True)
    source.write_text('# v1', encoding='utf-8')
    service = StudioService(tmp_path / 'ws_restart')
    monkeypatch.setattr('nw.studio.repository.RepositorySync', lambda svc: RepositorySync(svc, project=project))
    monkeypatch.setenv('NW_STUDIO_POST_UPDATE_SYNC', '1')
    server = create_studio_server(service, port=0)
    host, port = server.server_address
    closed = Event()

    def serve():
        try:
            server.serve_forever(poll_interval=.05)
        finally:
            server.server_close()
            closed.set()

    thread = Thread(target=serve, daemon=True)
    thread.start()
    try:
        # Startup with NW_STUDIO_POST_UPDATE_SYNC=1 ran full refresh across 35 genres/decomp/knowledge/reverse!
        st, rt = runtime._request(host, port, '/api/runtime')
        assert st == 200 and rt.get('boot_id')
        assert isinstance(rt.get('post_update_summary'), dict) and rt['post_update_summary']['ok'] is True

        # Pure on-demand full refresh endpoint works too
        st_ref, ref_body = runtime._request(host, port, '/api/runtime/refresh-all', {})
        assert st_ref == 200 and ref_body['ok'] is True
        assert 'books_total' in ref_body and 'reverse_clusters' in ref_body

        # Busy guard rejects non-forced restart with 409 + busy=True
        server.production._workers['busy-test'] = thread
        st_busy, busy_body = runtime._request(host, port, '/api/runtime/update-and-restart', {'pull_git': False, 'force': False})
        assert st_busy == 409 and busy_body.get('busy') is True
        del server.production._workers['busy-test']

        # Stale page source header is STILL allowed to trigger update-and-restart so stale tabs can self-recover!
        conn = HTTPConnection(host, port, timeout=5)
        try:
            conn.request(
                'POST',
                '/api/runtime/update-and-restart',
                json.dumps({'pull_git': False, 'force': False}).encode('utf-8'),
                {'Content-Type': 'application/json', 'X-Studio-Source': 'stale-old-source'},
            )
            resp = conn.getresponse()
            body = json.loads(resp.read().decode('utf-8'))
            assert resp.status == 200 and body['restarting'] is True and body['boot_id'] == rt['boot_id']
        finally:
            conn.close()
        assert server._restart_requested is True
        assert closed.wait(4)
    finally:
        server.shutdown()
        thread.join(3)


def test_force_restart_succeeds_during_busy_github_sync_and_pause_all_background_work_safe(tmp_path, monkeypatch):
    project = tmp_path / 'client_force_restart'
    source = project / 'src/nw/story.py'
    source.parent.mkdir(parents=True)
    source.write_text('# v1', encoding='utf-8')
    service = StudioService(tmp_path / 'ws_force_restart')
    monkeypatch.setattr('nw.studio.repository.RepositorySync', lambda svc: RepositorySync(svc, project=project))
    server = create_studio_server(service, port=0)
    host, port = server.server_address
    closed = Event()

    def serve():
        try:
            server.serve_forever(poll_interval=.05)
        finally:
            server.server_close()
            closed.set()

    thread = Thread(target=serve, daemon=True)
    thread.start()
    try:
        # Verify pause_all_background_work does not crash with missing _reverse_stop_lock!
        ev = Event()
        server.library._reverse_stop_events['test_book'] = ev
        server.library.pause_all_background_work()
        assert ev.is_set()

        # Simulate an active 2-minute GitHub push holding repository._cycle!
        assert server.repository._cycle.acquire(blocking=False)
        try:
            # Non-forced restart gets 409 busy=True
            st1, body1 = runtime._request(host, port, '/api/runtime/update-and-restart', {'pull_git': True, 'force': False})
            assert st1 == 409 and body1.get('busy') is True

            # Forced restart MUST succeed immediately without deadlocking on _cycle!
            st2, body2 = runtime._request(host, port, '/api/runtime/update-and-restart', {'pull_git': False, 'force': True})
            assert st2 == 200 and body2.get('restarting') is True
        finally:
            server.repository._cycle.release()
        assert server._restart_requested is True
        assert closed.wait(4)
    finally:
        server.shutdown()
        thread.join(3)

