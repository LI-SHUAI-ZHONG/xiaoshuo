"""Regression tests for decomposition speedups: smart chapter packing,
thread-safe concurrent extraction & hierarchical synthesis, pause/resume safety,
and adaptive lean prompt budgets."""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

from nw.llm.base import GenResult
from nw.studio.corpus_direct import (
    DEFAULT_TRACK_IDS,
    _extract_messages,
    _synthesize_messages,
    estimate_targeted_calls,
    select_targeted_spans,
)
from nw.studio.corpus_index import source_units
from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
from nw.studio.library import LibraryService
from nw.studio.library_util import encode


def _wait_job(lib: LibraryService, book_id: str, job_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = lib.get_corpus_job(book_id, job_id)
        if job['status'] not in ('pending', 'running'):
            return job
        time.sleep(0.03)
    raise AssertionError(f'Job {job_id} timed out')


def _make_novel(chapter_count: int, body_repeat: int = 2, *, with_volume_gap: bool = False) -> str:
    parts: list[str] = []
    for i in range(1, chapter_count + 1):
        if with_volume_gap and i == 6:
            # 320-char volume divider / transition block (should NOT shatter packing under gap <= 1500)
            parts.append('\n' + ('第一卷 风云再起——卷首导语与过渡卷标。' * 16) + '\n\n')
        body = (
            f'第{i}章 局势逆转{i}\n'
            f'沈砚按住袖中玉符，冷眼看着廊下趾高气扬的管事：“账册在我手里，你敢当众验吗？”\n'
            + (f'青石院落骤然鸦雀无声，第{i}章的博弈在三息内反转，旁人暗自倒吸凉气却不敢出头。' * body_repeat)
            + '\n\n'
        )
        parts.append(body)
    return ''.join(parts)


class SlowConcurrentProvider:
    name = 'openai_compat'
    supports_concurrency = True
    max_concurrency = 6

    def __init__(
        self,
        *,
        extract_delay: float = 0.20,
        reverse_delay_order: bool = False,
        obs_per_chapter: int = 1,
        synth_batch_delay: float = 0.0,
        on_extract_done: threading.Event | None = None,
    ) -> None:
        self.extract_delay = extract_delay
        self.reverse_delay_order = reverse_delay_order
        self.obs_per_chapter = obs_per_chapter
        self.synth_batch_delay = synth_batch_delay
        self.on_extract_done = on_extract_done
        self._lock = threading.Lock()
        self.active_extract = 0
        self.max_active_extract = 0
        self.active_synth_batch = 0
        self.max_active_synth_batch = 0
        self.extract_chapters: list[int] = []
        self.synth_batch_calls = 0
        self.master_synth_calls = 0
        self.call_count = 0

    def generate(self, messages: list[dict[str, str]], **_params) -> GenResult:
        payload = json.loads(messages[-1]['content'])
        if 'source_text' in payload:
            ch_idx = int(payload.get('chapter_index', 1))
            with self._lock:
                self.call_count += 1
                cid = self.call_count
                self.active_extract += 1
                self.max_active_extract = max(self.max_active_extract, self.active_extract)
            try:
                delay = self.extract_delay
                if self.reverse_delay_order:
                    # Make earlier chapters slightly slower so workers complete OUT OF ORDER!
                    delay = self.extract_delay + max(0, 6 - ch_idx) * 0.03
                time.sleep(delay)
            finally:
                with self._lock:
                    self.active_extract -= 1
                    self.extract_chapters.append(ch_idx)
                if self.on_extract_done is not None:
                    self.on_extract_done.set()

            quote = '沈砚按住袖中玉符，冷眼看着廊下趾高气扬的管事：“账册在我手里，你敢当众验吗？”'
            observations = [
                {
                    'track': 'character_conflict' if k % 2 == 0 else 'opening_plot_hooks',
                    'craft_dimension': 'verbal_duel' if k % 2 == 0 else 'plot_turn_design',
                    'scope': 'universal',
                    'target_steps': ['chapter_card', 'draft_chapter'],
                    'title': f'第{ch_idx}章反证压场法_{k}',
                    'what_happened': f'第{ch_idx}章主角手握物证当众反问，逼退嚣张管事。',
                    'function_effect': '用公开对质反转强弱态势。',
                    'reusable_pattern': '高压压迫时拿出具体物证公开质询，借旁观压力瓦解对手威势。',
                    'boundary': '须前文埋好物证来源。',
                    'quotes': [quote],
                }
                for k in range(self.obs_per_chapter)
            ]
            return GenResult(encode({
                'chapter_summary': f'第{ch_idx}章反证逆转',
                'key_characters': [{'name': '沈砚', 'role': '持证破局主角', 'quote': quote}],
                'observations': observations,
            }), 'complete', {'total_tokens': 120}, f'c-e-{cid}', {})

        # Hierarchical batch synthesis
        if 'observations' in payload and 'tracks_allowed_tasks' not in payload:
            with self._lock:
                self.call_count += 1
                cid = self.call_count
                self.synth_batch_calls += 1
                self.active_synth_batch += 1
                self.max_active_synth_batch = max(self.max_active_synth_batch, self.active_synth_batch)
            try:
                if self.synth_batch_delay:
                    time.sleep(self.synth_batch_delay)
            finally:
                with self._lock:
                    self.active_synth_batch -= 1
            oids = [o['obs_id'] for o in payload['observations'][:8]]
            return GenResult(encode({
                'selected_obs_ids': oids,
                'batch_summary': f'批次汇总 {cid}',
                'genre_concepts': {},
            }), 'complete', {'total_tokens': 90}, f'c-b-{cid}', {})

        # Master synthesis
        with self._lock:
            self.call_count += 1
            cid = self.call_count
            self.master_synth_calls += 1
        oids = [o['obs_id'] for o in payload['observations']]
        return GenResult(encode({
            'book_overview': {
                'central_question': '弱势方如何用公开物证破除权势压迫',
                'mainline': '层层反证步步升级',
                'character_arcs': '克制隐忍转为掌控局面',
                'information_payoffs': '亮证反转留悬念',
                'structure': '蓄压反杀循环',
            },
            'methods': [{
                'track': 'character_conflict',
                'task': 'relationships',
                'scope': 'universal',
                'title': '当众亮证逆转强弱压迫法',
                'obs_ids': [oids[0]],
                'applicability': ['权势不对等的公开对峙场'],
                'non_applicability': ['无利益冲突的轻松日常'],
                'operation': '在对手施压最高点亮出具体可验证物证并公开反问，借旁观者目光倒逼对手失势。',
                'output_desc': '对峙场物证反杀动作链',
                'acceptance_check': '正文出现具体物证出示、当众反问与对手失态反应。',
                'evidence_required': '包含物证细节与对白反问的原文段落。',
            }],
        }), 'complete', {'total_tokens': 110}, f'c-m-{cid}', {})


def test_short_books_pack_into_single_extract_span_and_long_books_keep_golden3() -> None:
    # 1) Micro-book (~600 chars, 4 chapters) -> packs into 1 extract span (2 total calls instead of 5!)
    micro_text = _make_novel(4, body_repeat=1)
    micro_units = source_units(micro_text)
    spans_m, _, total_m = select_targeted_spans(micro_units, micro_text, sample_mode='all_chapters', chunk_chars=14000)
    assert total_m == 4
    assert len(spans_m) == 1
    assert spans_m[0]['packed_chapters'] == 4
    assert spans_m[0]['chapter_indices'] == [1, 2, 3, 4]
    est_m = estimate_targeted_calls(micro_units, micro_text, sample_mode='all_chapters', chunk_chars=14000)
    assert est_m['minimum_targeted_calls'] == 2

    # 2) Short 33-micro-chapter sample (~2,500 chars) -> packs into 1 extract span (2 total calls instead of 9+!)
    short_text = _make_novel(33, body_repeat=1)
    short_units = source_units(short_text)
    spans_s, _, total_s = select_targeted_spans(short_units, short_text, sample_mode='all_chapters', chunk_chars=14000)
    assert total_s == 33
    assert len(spans_s) == 1
    assert spans_s[0]['chapter_indices'] == list(range(1, 34))

    # 3) Real 20-chapter novel (~45k chars) with a 320-char volume divider -> keeps Golden-3 solo & packs Ch 4..20 cleanly
    long_text = _make_novel(20, body_repeat=55, with_volume_gap=True)
    long_units = source_units(long_text)
    spans_l, _, total_l = select_targeted_spans(long_units, long_text, sample_mode='all_chapters', chunk_chars=14000)
    assert total_l == 20
    assert [s['packed_chapters'] for s in spans_l[:3]] == [1, 1, 1]
    assert sorted({ci for s in spans_l for ci in s['chapter_indices']}) == list(range(1, 21))
    # 17 remaining chapters (~38k chars) pack at 18k limit -> 3 batches, so total spans <= 7!
    assert len(spans_l) <= 7


def test_concurrent_extraction_is_faster_threadsafe_and_preserves_chapter_order(tmp_path, monkeypatch) -> None:
    text = _make_novel(8, body_repeat=3)
    cfg = SimpleNamespace(provider='openai_compat', model='gpt-6.2-sol', base_url='https://api.example.test/v1', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)

    # 1) Concurrent run (concurrency=4) with out-of-order completion timing
    lib_fast = LibraryService(tmp_path / 'ws_fast')
    bk_fast = lib_fast.import_book({'title': '并发提速测', 'filename': 'fast.txt', 'text': text})
    lib_fast.review_book(bk_fast['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A', 'decompose': True})
    prov_fast = SlowConcurrentProvider(extract_delay=0.18, reverse_delay_order=True)
    monkeypatch.setattr(lib_fast, '_corpus_runtime', lambda: (cfg, prov_fast))

    t0 = time.perf_counter()
    job_fast = lib_fast.start_corpus_job(bk_fast['id'], {
        'kind': 'targeted',
        'options': {
            'extent': 'complete', 'note': '并发拆解测',
            'sample_mode': 'key_chapters', 'sample_count': 8,
            'concurrency': 4, 'auto_approve': True, 'max_calls': 20,
        },
    })
    done_fast = _wait_job(lib_fast, bk_fast['id'], job_fast['id'])
    elapsed_fast = time.perf_counter() - t0

    assert done_fast['status'] == 'completed', done_fast.get('error')
    assert prov_fast.max_active_extract >= 3, f'Expected parallel execution, got max_active={prov_fast.max_active_extract}'
    assert elapsed_fast < 1.35, f'Concurrent 8-span run took too long: {elapsed_fast:.2f}s'
    assert done_fast['calls_used'] == 9
    assert [c['seq'] for c in done_fast['calls']] == list(range(1, 10))
    assert done_fast['progress']['concurrency'] == 4
    assert done_fast['progress']['spans_total'] == 8

    # Verify extracted records were finalized in EXACT chapter order 1..8 despite out-of-order completion!
    with lib_fast.connect() as conn:
        raw_state = json.loads(conn.execute('SELECT state_json FROM corpus_jobs WHERE id=?', (job_fast['id'],)).fetchone()['state_json'])
    summaries = [rec['chapter_summary'] for rec in raw_state['extracted']]
    assert summaries == [f'第{i}章反证逆转' for i in range(1, 9)]
    assert 'extracted_by_idx' not in raw_state

    # 2) Serial run (concurrency=1) for wall-clock comparison
    lib_ser = LibraryService(tmp_path / 'ws_serial')
    bk_ser = lib_ser.import_book({'title': '串行对照测', 'filename': 'ser.txt', 'text': text})
    lib_ser.review_book(bk_ser['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A', 'decompose': True})
    prov_ser = SlowConcurrentProvider(extract_delay=0.18, reverse_delay_order=False)
    monkeypatch.setattr(lib_ser, '_corpus_runtime', lambda: (cfg, prov_ser))

    t1 = time.perf_counter()
    job_ser = lib_ser.start_corpus_job(bk_ser['id'], {
        'kind': 'targeted',
        'options': {
            'extent': 'complete', 'note': '串行对照测',
            'sample_mode': 'key_chapters', 'sample_count': 8,
            'concurrency': 1, 'auto_approve': True, 'max_calls': 20,
        },
    })
    done_ser = _wait_job(lib_ser, bk_ser['id'], job_ser['id'])
    elapsed_ser = time.perf_counter() - t1

    assert done_ser['status'] == 'completed', done_ser.get('error')
    assert prov_ser.max_active_extract == 1
    assert elapsed_fast < elapsed_ser * 0.65, f'Expected clear speedup: fast={elapsed_fast:.2f}s vs serial={elapsed_ser:.2f}s'


def test_concurrent_pause_and_resume_preserves_completed_spans_without_duplicate_calls(tmp_path, monkeypatch) -> None:
    text = _make_novel(8, body_repeat=3)
    cfg = SimpleNamespace(provider='openai_compat', model='gpt-6.2-sol', base_url='https://api.example.test/v1', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    lib = LibraryService(tmp_path / 'ws_pause')
    bk = lib.import_book({'title': '并发暂停续接测', 'filename': 'pause.txt', 'text': text})
    lib.review_book(bk['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A', 'decompose': True})

    first_done_ev = threading.Event()
    prov = SlowConcurrentProvider(extract_delay=0.22, on_extract_done=first_done_ev)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, prov))

    job = lib.start_corpus_job(bk['id'], {
        'kind': 'targeted',
        'options': {
            'extent': 'complete', 'note': '并发暂停续接测',
            'sample_mode': 'key_chapters', 'sample_count': 8,
            'concurrency': 2, 'auto_approve': True, 'max_calls': 20,
        },
    })
    assert first_done_ev.wait(timeout=5.0)
    lib.control_corpus_job(bk['id'], job['id'], {'action': 'pause'})
    paused = _wait_job(lib, bk['id'], job['id'])
    assert paused['status'] == 'paused', paused
    saved_before_resume = paused['progress']['extract_cursor']
    assert 1 <= saved_before_resume < 8

    # Resume with higher concurrency (4) and ensure NO already-completed span is re-called!
    lib.control_corpus_job(bk['id'], job['id'], {'action': 'resume', 'options': {'concurrency': 4}})
    completed = _wait_job(lib, bk['id'], job['id'])
    assert completed['status'] == 'completed', completed.get('error')
    assert len(prov.extract_chapters) == 8, f'Duplicate extract calls detected: {prov.extract_chapters}'
    assert sorted(prov.extract_chapters) == list(range(1, 9))
    assert completed['calls_used'] == 9


def test_concurrent_hierarchical_synth_batches_and_adaptive_prompts(tmp_path, monkeypatch) -> None:
    # 1) Verify adaptive prompt density scaling
    span_short = {'story_chapter_index': 1, 'title': '第一章'}
    msg_short = _extract_messages(span_short, '短正文' * 100, list(DEFAULT_TRACK_IDS), ['GENRE_XIANXIA'], '')
    msg_long = _extract_messages(span_short, '长正文' * 3500, list(DEFAULT_TRACK_IDS), ['GENRE_XIANXIA'], '')
    assert '2–5 条' in msg_short[0]['content']
    assert '6–10 条' in msg_long[0]['content']
    assert '严禁硬凑' in msg_short[0]['content']

    syn_short = _synthesize_messages(
        [{
            'track': 'character_conflict', 'chapter_index': 1, 'chapter_title': '第一章',
            'title': 't', 'what_happened': 'w', 'function_effect': 'f',
            'reusable_pattern': 'r', 'boundary': 'b', 'quotes': [],
        }] * 4,
        ['GENRE_XIANXIA'], 'complete', list(DEFAULT_TRACK_IDS),
    )
    assert '4–6 条' in syn_short[0]['content']

    # 2) Run a 12-chapter job producing 4 obs/chapter (= 48 obs > 36 -> triggers 2 concurrent synth batches!)
    text = _make_novel(12, body_repeat=3)
    cfg = SimpleNamespace(provider='openai_compat', model='gpt-6.2-sol', base_url='https://api.example.test/v1', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    lib = LibraryService(tmp_path / 'ws_synth_conc')
    bk = lib.import_book({'title': '并发分层合并测', 'filename': 'synth.txt', 'text': text})
    lib.review_book(bk['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A', 'decompose': True})

    prov = SlowConcurrentProvider(extract_delay=0.05, obs_per_chapter=4, synth_batch_delay=0.22)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, prov))

    job = lib.start_corpus_job(bk['id'], {
        'kind': 'targeted',
        'options': {
            'extent': 'complete', 'note': '并发分层合并测',
            'sample_mode': 'key_chapters', 'sample_count': 12,
            'concurrency': 4, 'auto_approve': True, 'max_calls': 30,
        },
    })
    done = _wait_job(lib, bk['id'], job['id'])
    assert done['status'] == 'completed', done.get('error')
    assert prov.synth_batch_calls >= 2
    assert prov.max_active_synth_batch >= 2
    assert prov.master_synth_calls == 1
