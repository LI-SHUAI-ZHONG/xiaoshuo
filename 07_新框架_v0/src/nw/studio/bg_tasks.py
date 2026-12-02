"""Thread-safe Background Task Manager for all long-running Studio operations (`bg_tasks.py`).

Decouples long-running LLM / I/O operations (single-book reverse probe, warehouse optimization,
knowledge extraction, radar batch send, novel AI craft tools like cold-read/deslop/ab-judge/forecast)
from synchronous HTTP `do_POST` handlers so switching pages or navigating across tabs NEVER blocks
the global repository lock or interrupts in-flight work.
"""
from __future__ import annotations

import threading
from typing import Any, Callable
from uuid import uuid4

from nw.studio.library_util import timestamp


class BackgroundTaskManager:
    """In-process daemon task runner with bounded history and deduplication by optional `dedup_key`."""

    def __init__(self, max_history: int = 40) -> None:
        self._lock = threading.RLock()
        self._tasks: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._threads: dict[str, threading.Thread] = {}
        self._max_history = max(10, int(max_history))

    def has_running(self) -> bool:
        with self._lock:
            return any(t['status'] == 'running' for t in self._tasks.values())

    def submit(
        self,
        *,
        kind: str,
        title: str,
        route: str,
        fn: Callable[[], Any],
        dedup_key: str = '',
        summary_fn: Callable[[Any], str] | None = None,
    ) -> dict[str, Any]:
        """Launch `fn` on an independent daemon thread and return the task handle immediately."""
        with self._lock:
            if dedup_key:
                for existing in self._tasks.values():
                    if existing.get('dedup_key') == dedup_key and existing['status'] == 'running':
                        return {**self._public(existing), 'already_running': True}

            tid = f'bg_{uuid4().hex[:12]}'
            now = timestamp()
            rec: dict[str, Any] = {
                'id': tid,
                'kind': str(kind or 'task'),
                'title': str(title or '后台任务')[:120],
                'route': str(route or 'home'),
                'dedup_key': str(dedup_key or ''),
                'status': 'running',
                'summary': f'正在后台执行：{title}',
                'error': '',
                'result': None,
                'started_at': now,
                'updated_at': now,
                'finished_at': '',
            }
            self._tasks[tid] = rec
            self._order.insert(0, tid)
            self._trim_locked()

        def worker() -> None:
            try:
                res = fn()
                summary = ''
                if summary_fn is not None:
                    try:
                        summary = str(summary_fn(res) or '').strip()
                    except Exception:
                        summary = ''
                if not summary:
                    summary = f'已完成：{title}'
                done_ts = timestamp()
                with self._lock:
                    cur = self._tasks.get(tid)
                    if cur is not None:
                        cur['status'] = 'done'
                        cur['summary'] = summary[:240]
                        cur['result'] = res
                        cur['updated_at'] = done_ts
                        cur['finished_at'] = done_ts
            except Exception as exc:
                err_ts = timestamp()
                with self._lock:
                    cur = self._tasks.get(tid)
                    if cur is not None:
                        cur['status'] = 'failed'
                        cur['error'] = str(exc)[:600]
                        cur['summary'] = f'执行失败：{str(exc)[:180]}'
                        cur['updated_at'] = err_ts
                        cur['finished_at'] = err_ts
            finally:
                with self._lock:
                    self._threads.pop(tid, None)

        th = threading.Thread(target=worker, daemon=True, name=f'bg-{kind[:12]}-{tid[-4:]}')
        with self._lock:
            self._threads[tid] = th
        th.start()
        return self._public(rec)

    def _trim_locked(self) -> None:
        while len(self._order) > self._max_history:
            drop_id = self._order[-1]
            rec = self._tasks.get(drop_id)
            if rec and rec['status'] == 'running':
                break
            self._order.pop()
            self._tasks.pop(drop_id, None)

    @staticmethod
    def _public(rec: dict[str, Any], *, include_result: bool = False) -> dict[str, Any]:
        out = {
            'id': rec['id'],
            'kind': rec['kind'],
            'title': rec['title'],
            'route': rec['route'],
            'status': rec['status'],
            'summary': rec['summary'],
            'error': rec['error'],
            'started_at': rec['started_at'],
            'updated_at': rec['updated_at'],
            'finished_at': rec['finished_at'],
        }
        if include_result:
            out['result'] = rec.get('result')
        return out

    def get(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            rec = self._tasks.get(task_id)
            if rec is None:
                raise FileNotFoundError('后台任务不存在')
            return self._public(rec, include_result=True)

    def snapshot(self, *, limit: int = 20) -> dict[str, Any]:
        with self._lock:
            items = [
                self._public(self._tasks[tid], include_result=False)
                for tid in self._order[: max(1, int(limit))]
                if tid in self._tasks
            ]
        running = [x for x in items if x['status'] == 'running']
        return {
            'running_count': len(running),
            'tasks': items,
        }
