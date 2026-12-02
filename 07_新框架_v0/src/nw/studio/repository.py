"""Bind the real client workspace to a GitHub checkout and synchronize it."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import threading
from tempfile import TemporaryDirectory
import tomllib
from typing import Any, Iterator

from nw.studio import repository_data as data
from nw.studio.project_migration import migrate_legacy_projects
from nw.studio.repository_git import GitRepository, SyncError
from nw.studio.runtime import source_digest

PROJECT = Path(__file__).resolve().parents[3]


class RepositorySync:
    def __init__(self, service: Any, *, project: Path = PROJECT,
                 git: GitRepository | None = None) -> None:
        self.service, self.project = service, project.resolve()
        self.loaded_source = source_digest(self.project)
        self._draining = False
        self.workspace = service.workspace.resolve()
        self.projects_root = service.projects_root
        self.folder = self.project / 'studio_data/runtime'
        self.marker = self.workspace / '_git_sync/state.json'
        self.data_lock = threading.RLock()
        self._lock, self._cycle = threading.RLock(), threading.Lock()
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None
        self.production, self.library = None, None
        self.git, self.enabled, self.restore_required = git, False, False
        self.interval = 60
        self._state = {'state': 'disabled', 'message': '此启动配置未启用 GitHub 同步',
                       'error': '', 'error_code': '', 'last_synced_at': '',
                       'local_commit': '', 'remote_commit': '', 'restart_required': False}
        self.saved = json.loads(self.marker.read_text(encoding='utf-8')) if self.marker.is_file() else {}
        settings = self.project / 'studio.repository.toml'
        if (service.config_path != self.project / 'studio.config.toml'
                or self.workspace != self.project / 'workspace' or not settings.is_file()):
            return
        try:
            self.settings = tomllib.loads(settings.read_text(encoding='utf-8'))
            self.enabled = self.settings.get('sync', {}).get('enabled', False) is True
            if not self.enabled:
                return
            cfg = self.settings['sync']
            self.interval = max(5, min(3600, int(cfg.get('interval_seconds', 60))))
            self.git = git or GitRepository(self.project, cfg.get('remote', 'origin'), cfg.get('branch', 'master'))
            self._state.update(state='pending', message='正在准备仓库资料',
                               last_synced_at=self.saved.get('last_synced_at', ''))
        except (OSError, ValueError, KeyError) as exc:
            self._fail(exc)

    def _set(self, state: str, message: str, **extra: Any) -> None:
        with self._lock:
            self._state.update(state=state, message=message, error='', error_code='', **extra)

    def _fail(self, exc: Exception) -> None:
        with self._lock:
            self._state.update(state='error', message='GitHub 同步尚未完成',
                               error=str(exc), error_code=getattr(exc, 'code', 'DATA'))

    def status(self) -> dict:
        with self._lock:
            result = dict(self._state)
        result.update(enabled=self.enabled, interval_seconds=self.interval,
                      repository=str(self.git.root) if self.git else '',
                      github_url=self.git.url if self.git else '', branch=self.git.branch if self.git else '',
                      config_path=str(self.service.config_path),
                      original_materials=str(self.git.root / '02_原版资料') if self.git else '',
                      runtime_materials=str(self.workspace / 'materials'),
                      runtime_workspace=str(self.workspace), novel_storage_path=str(self.projects_root),
                      git_runtime_snapshot=str(self.folder),
                      runtime_snapshot=self.saved.get('runtime_sha', ''),
                      materials_snapshot=self.saved.get('materials_sha', ''))
        return result

    def _save_marker(self) -> None:
        data.atomic_json(self.marker, self.saved)

    def _materials(self) -> None:
        relative = self.settings.get('data', {}).get('materials_baseline', '')
        if not relative and self.git and self.git.local_transport:
            return  # Only injected, isolated local Git integration tests.
        baseline = data.inside(self.project, relative)
        tool_path = self.project / 'tools/materials_baseline.py'
        spec = importlib.util.spec_from_file_location('_studio_material_restore', tool_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # The six-step reader compiles its own routes from the pinned sources.
        manifest = module.verify(baseline, require_current_core=False)
        signature = manifest['archive']['sha256']
        existing = all((self.workspace / 'materials' / name).is_file()
                       for name in ('catalog.db', 'adjudication.db'))
        if not existing or (self.saved.get('materials_sha') and self.saved['materials_sha'] != signature):
            if not existing or not module.matches_snapshot(self.workspace, manifest):
                scratch = self.workspace / '_git_sync' / 'material-restore'
                scratch.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=scratch) as folder:
                    stage = Path(folder)
                    module.restore(baseline, stage, require_current_core=False)
                    data.apply_files(stage, self.workspace, manifest['entries'])
        from nw.materials.source_set import selection_status
        from nw.materials.step_organizer import reference_snapshot_matches
        from nw.step_materials_reader import ensure_step_materials

        selection = next(entry for entry in manifest['entries'] if entry['path'] == 'materials/active_source_set.json')
        selected = module.contained(self.workspace, selection['path'])
        if not selected.is_file() or module.record(selected, selection['path']) != selection or not selection_status(self.workspace):
            raise SyncError('MATERIALS', '本地运行资料与仓库固定的资料版本不一致')
        if not reference_snapshot_matches(self.workspace) or ensure_step_materials(self.workspace) is None:
            raise SyncError('MATERIALS', '新版六步资料尚未构建完成')
        self.saved['materials_sha'] = signature

    def prepare(self) -> None:
        migrate_legacy_projects(self.workspace, self.projects_root)
        if not self.enabled or self.git is None:
            return
        try:
            with self.data_lock:
                self._materials()
                stored = data.load_manifest(self.folder)
                if stored:
                    if (self.workspace / '_git_sync/snapshot-cache').is_dir():
                        data.verify_parts(self.folder, stored)
                        data.cleanup_legacy_snapshot(self.workspace, stored)
                    files = data.runtime_files(self.workspace, self.projects_root)
                    previous = self.saved.get('runtime_sha')
                    recovery = self.workspace / '_git_sync/restore_pending.json'
                    interrupted = json.loads(recovery.read_text(encoding='utf-8')) if recovery.is_file() else {}
                    resuming = (not interrupted.get('complete', True)
                                and interrupted.get('content_sha256') == stored['content_sha256'])
                    if not files or resuming:
                        data.restore(self.folder, self.workspace, self.projects_root)
                    elif previous and previous != stored['content_sha256']:
                        local = data.snapshot(self.workspace, self.folder, projects_root=self.projects_root, persist=False)
                        if local['content_sha256'] == previous:
                            data.restore(self.folder, self.workspace, self.projects_root)
                        elif local['content_sha256'] != stored['content_sha256']:
                            raise SyncError('LOCAL_DATA_CONFLICT', 'Git 与本机作品资料都已改变，已保留双方版本；请先处理资料冲突')
                    self.saved['runtime_sha'] = stored['content_sha256']
                self._save_marker()
                self.restore_required = False
                self._set('pending', '仓库资料已就绪，等待与 GitHub 同步')
        except Exception as exc:
            self.restore_required = True
            self._fail(exc)

    def attach(self, production: Any, library: Any) -> None:
        self.production, self.library = production, library

    def _idle(self) -> bool:
        if self.production is not None:
            with self.production._lock:
                if any(worker.is_alive() for worker in self.production._workers.values()):
                    return False
        if self.library is not None:
            with self.library._task_lock:
                if any(worker.is_alive() for worker in self.library._tasks.values()):
                    return False
            if hasattr(self.library, 'bg_tasks') and self.library.bg_tasks.has_running():
                return False
            if hasattr(self.library, '_auto_pipeline'):
                snap = self.library._auto_pipeline.snapshot()
                if any(v.get('running') for v in snap.values() if isinstance(v, dict)):
                    return False
        return True

    def check_running_source(self) -> bool:
        current = source_digest(self.project)
        with self._lock:
            if current != self.loaded_source:
                self._state.update(restart_required=True, message='仓库程序已更新，请从桌面快捷方式重新打开客户端')
            return self._state['restart_required']

    def prepare_for_restart(self, *, pull_git: bool = True, force: bool = False) -> dict:
        """Safely sync/pull latest GitHub code & data (best-effort) and drain this process for clean in-place restart."""
        acquired = self._cycle.acquire(timeout=1.5 if force else 3.0)
        if not acquired:
            if not force:
                raise SyncError(
                    'BUSY',
                    'GitHub 正在后台推送精简资料快照（仅同步拆解、知识库与反推成果）。可稍候自动完成，或点击下方按钮立即重启客户端。',
                )
            if self.library is not None and hasattr(self.library, 'pause_all_background_work'):
                self.library.pause_all_background_work()
            self._draining = True
            self._stop.set()
            self._wake.set()
            return {
                'ok': True,
                'pulled': False,
                'git_note': '后台 GitHub 快照推送进行中，已跳过等待并立即重载最新程序（重启后会继续自动同步）',
                'previous_source': self.loaded_source,
                'target_source': source_digest(self.project),
            }
        pulled = False
        git_note = ''
        try:
            with self.data_lock:
                if not self._idle():
                    if not force:
                        raise SyncError('BUSY', '当前有拆解、反推或小说制作任务正在运行；可等待完成，或选择「暂停后台任务并立即重启」。')
                    if self.library is not None and hasattr(self.library, 'pause_all_background_work'):
                        self.library.pause_all_background_work()
                if pull_git and self.enabled and self.git is not None:
                    try:
                        with self.git.exclusive(self.workspace):
                            if self._idle():
                                try:
                                    self._capture()
                                except Exception:
                                    pass
                            remote = self.git.fetch()
                            changed = self.git.integrate(remote)
                            if changed:
                                pulled = True
                                self.restore_required = True
                                self._materials()
                                stored = data.load_manifest(self.folder)
                                if stored:
                                    data.restore(self.folder, self.workspace, self.projects_root)
                                    self.saved['runtime_sha'] = stored['content_sha256']
                                    self._save_marker()
                                self.restore_required = False
                                git_note = '已从 GitHub 拉取最新代码与资料快照'
                            else:
                                git_note = '代码与远端一致，将重新加载本地最新代码并刷新全量资料'
                    except Exception as exc:
                        git_note = f'已跳过远端拉取（{exc}），继续重载本地最新代码与全量资料'
                else:
                    git_note = '重新加载本地最新代码并刷新全部拆解/知识库/反推资料'
                self._draining = True
                self._stop.set()
                self._wake.set()
        finally:
            self._cycle.release()
        return {
            'ok': True,
            'pulled': pulled,
            'git_note': git_note,
            'previous_source': self.loaded_source,
            'target_source': source_digest(self.project),
        }

    def release_for_reload(self, body: dict) -> None:
        if not self._cycle.acquire(blocking=False):
            raise SyncError('BUSY', 'GitHub 正在同步，请在同步完成后重新打开客户端。')
        try:
            with self.data_lock:
                if not self._idle():
                    raise SyncError('BUSY', '制作或拆解正在运行，请在任务完成后重新打开客户端。')
                if (not self.check_running_source() or body.get('loaded') != self.loaded_source
                        or body.get('target') != source_digest(self.project)):
                    raise SyncError('VERSION', '请求的后台版本与本仓库不一致，请重新打开快捷方式。')
                self._draining = True
                self._stop.set()
                self._wake.set()
        finally:
            self._cycle.release()

    @contextmanager
    def mutation(self) -> Iterator[None]:
        with self.data_lock:
            if self._draining or self.check_running_source() or (self.enabled and (self.restore_required or self.git is None)):
                raise SyncError('RESTART', '仓库资料尚未就绪或程序已更新，请查看 GitHub 同步状态并重启客户端')
            try:
                yield
            finally:
                if self.enabled:
                    self._wake.set()

    def trigger(self) -> dict:
        if self.enabled:
            self._wake.set()
        return self.status()

    def _capture(self) -> None:
        self.git.check_workspace()
        current = data.snapshot(self.workspace, self.folder, projects_root=self.projects_root)
        self.git.commit_data()
        self.saved['runtime_sha'] = current['content_sha256']
        self._save_marker()

    def sync_once(self) -> dict:
        if not self.enabled or self.git is None or not self._cycle.acquire(blocking=False):
            return self.status()
        try:
            if self._draining or self.check_running_source():
                return self.status()
            with self.git.exclusive(self.workspace):
                if self.restore_required:
                    self.prepare()
                    if self.restore_required:
                        return self.status()
                with self.data_lock:
                    if not self._idle():
                        self._set('pending', '正在制作或拆解，完成后自动同步')
                        return self.status()
                    self._set('syncing', '正在保存本机配置与作品资料')
                    self._capture()
                self._set('syncing', '正在检查 GitHub 更新')
                remote = self.git.fetch()
                with self.data_lock:
                    if self.check_running_source():
                        return self.status()
                    if not self._idle():
                        self._set('pending', '正在制作或拆解，完成后自动同步')
                        return self.status()
                    self._capture()  # Also preserves edits made during the network request.
                    self._wake.clear()
                    changed = self.git.integrate(remote)
                    if changed:
                        self.restore_required = True
                        if self.check_running_source():
                            self._set('pending', '已取得 GitHub 新版，请重新打开客户端以加载程序和配套资料',
                                      local_commit=remote, remote_commit=remote)
                            return self.status()
                        self._materials()
                        stored = data.restore(self.folder, self.workspace, self.projects_root)
                        if stored:
                            self.saved['runtime_sha'] = stored['content_sha256']
                        self.restore_required = False
                        self._save_marker()
                self._set('syncing', '正在后台向 GitHub 推送精简资料快照（仅同步拆解、知识库与反推成果，不含原书正文与调试日志）')
                self.git.push()
                head = self.git.run('rev-parse', 'HEAD')
                now = datetime.now(timezone.utc).isoformat()
                self.saved['last_synced_at'] = now
                self._save_marker()
                pending = self._wake.is_set()
                self._set('pending' if pending else 'synced',
                          '上一版已同步，本机还有更新等待保存' if pending else '已与 GitHub 同步',
                          local_commit=head, remote_commit=head,
                          last_synced_at=now)
        except Exception as exc:
            self._fail(exc)
        finally:
            self._cycle.release()
        return self.status()

    def start(self) -> None:
        if not self.enabled or self._thread is not None:
            return
        def loop() -> None:
            while not self._stop.is_set():
                self._wake.wait(self.interval)
                self._wake.clear()
                if self._stop.wait(2):
                    break
                self.sync_once()
        self._thread = threading.Thread(target=loop, name='studio-github-sync', daemon=True)
        self._thread.start()
        self._wake.set()

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
