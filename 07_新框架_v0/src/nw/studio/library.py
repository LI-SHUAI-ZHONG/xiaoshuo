"""Independent, stdlib-only library database for Studio v3."""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import threading
from typing import Iterator

from nw.studio import catalog
from nw.studio.kb import KnowledgeMixin
from nw.studio.recommend import RecommendationMixin
from nw.studio.staging import StagingMixin
from nw.studio.library_util import encode, timestamp
from nw.studio.method_migration import SCHEMA as METHOD_SCHEMA, migrate_legacy
from nw.studio.method_store import MethodMixin
from nw.studio.corpus_schema import SCHEMA as CORPUS_SCHEMA
from nw.studio.corpus_store import CorpusMixin
from nw.studio.corpus_jobs import CorpusJobsMixin, recover_corpus_jobs
from nw.craft_specs_base import (
    CRAFT_FINGERPRINT_SCHEMA,
    get_craft_fingerprints_by_ids as _get_craft_fingerprints_by_ids,
    list_craft_fingerprints as _list_craft_fingerprints,
)
from nw.voice_specs import (
    VOICE_FINGERPRINT_SCHEMA,
    get_voice_fingerprints_by_ids,
    list_voice_fingerprints as _list_voice_fingerprints,
)
from nw.author_memory import (
    GLOBAL_AUTHOR_MEMORY_SCHEMA,
    forget_preference as _forget_preference,
    list_global_preferences as _list_global_preferences,
    remember_global_preference as _remember_global_preference,
    replace_preference as _replace_preference,
)
from nw.verified_excerpts import (
    VERIFIED_EXCERPT_SCHEMA,
    build_writer_verified_excerpts_packet as _build_writer_verified_excerpts_packet,
    extract_and_verify_corpus_excerpt as _extract_and_verify_corpus_excerpt,
    list_verified_excerpts as _list_verified_excerpts,
    save_verified_excerpt as _save_verified_excerpt,
)
from nw.studio.chart_radar import (
    CHART_RADAR_SCHEMA,
    PLATFORMS as RADAR_PLATFORMS,
    aggregate_chart_snapshots as _aggregate_chart_snapshots,
    attach_staging_links as _attach_staging_links,
    diff_chart_snapshots as _diff_chart_snapshots,
    fetch_live_chart as _fetch_live_chart,
    fetch_public_book_sample as _fetch_public_book_sample,
    format_radar_book_text as _format_radar_book_text,
    generate_topic_decisions as _generate_topic_decisions,
    get_chart_snapshot as _get_chart_snapshot,
    list_chart_snapshots as _list_chart_snapshots,
    list_topic_decisions as _list_topic_decisions,
    map_platform_genre_to_type_ids as _map_platform_genre_to_type_ids,
    normalize_platform_id as _normalize_platform_id,
    parse_chart_import as _parse_chart_import,
    platform_display_name as _platform_display_name,
    save_chart_snapshot as _save_chart_snapshot,
)
from nw.studio.book_deconstructor import (
    BOOK_DECONSTRUCT_SCHEMA,
    get_book_deconstruct_artifact as _get_book_deconstruct_artifact,
    run_book_deconstruct_pack as _run_book_deconstruct_pack,
)
from nw.studio.type_concepts import (
    TYPE_CONCEPT_SCHEMA,
    extract_concepts_rule_based as _extract_concepts_rule_based,
    extract_concepts_with_llm as _extract_concepts_with_llm,
    merge_concepts_into_types as _merge_concepts_into_types,
)
from nw.studio.corpus_audit import (
    CRAFT_TECHNIQUE_SCHEMA,
    audit_material_coverage as _audit_material_coverage,
    list_craft_technique_cards as _list_craft_technique_cards,
    reclassify_existing_materials as _reclassify_existing_materials,
    upsert_craft_technique_card as _upsert_craft_technique_card,
)
from nw.studio.reverse_probe import (
    REVERSE_PROBE_SCHEMA,
    get_reverse_report as _get_reverse_report,
    list_reverse_reports as _list_reverse_reports,
    promote_reverse_gap_to_technique as _promote_reverse_gap_to_technique,
    run_reverse_probe as _run_reverse_probe,
)
from nw.studio.expression_craft import (
    EXPRESSION_CATEGORIES as _EXPRESSION_CATEGORIES,
    EXPRESSION_CRAFT_SCHEMA,
    PERSONA_TAG_PRESETS as _PERSONA_TAG_PRESETS,
    ensure_builtin_expression_cards as _ensure_builtin_expression_cards,
    list_expression_craft_cards as _list_expression_craft_cards,
    upsert_expression_craft_card as _upsert_expression_craft_card,
)
from nw.studio.character_atlas import (
    ATTITUDE_LINEAGES as _ATTITUDE_LINEAGES,
    CHARACTER_ATLAS_SCHEMA,
    ROLE_FUNCTIONS as _ROLE_FUNCTIONS,
    ensure_builtin_atlas_and_attitudes as _ensure_builtin_atlas_and_attitudes,
    list_atlas_entries as _list_atlas_entries,
    list_attitude_cards as _list_attitude_cards,
    upsert_atlas_entry as _upsert_atlas_entry,
    upsert_attitude_card as _upsert_attitude_card,
)


SCHEMA = '''
CREATE TABLE IF NOT EXISTS staging_books (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, file_path TEXT NOT NULL,
 sha256 TEXT NOT NULL UNIQUE, words INTEGER NOT NULL, filename TEXT NOT NULL,
 detected_types_json TEXT NOT NULL, confirmed_types_json TEXT NOT NULL DEFAULT '[]',
 grade TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0,
 error TEXT NOT NULL DEFAULT '', chapters_json TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS decomp_items (
 id TEXT PRIMARY KEY, book_id TEXT NOT NULL REFERENCES staging_books(id),
 slot TEXT NOT NULL, option_key TEXT NOT NULL, type_tags_json TEXT NOT NULL,
 stages_json TEXT NOT NULL, usage_text TEXT NOT NULL, evidence_json TEXT NOT NULL,
 status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 origin TEXT NOT NULL DEFAULT 'manual');
CREATE INDEX IF NOT EXISTS decomp_slot_status ON decomp_items(slot,status);
CREATE TABLE IF NOT EXISTS type_kb (
 type_id TEXT PRIMARY KEY, definition TEXT NOT NULL DEFAULT '',
 includes TEXT NOT NULL DEFAULT '[]', excludes TEXT NOT NULL DEFAULT '[]',
 features_json TEXT NOT NULL DEFAULT '[]', examples_json TEXT NOT NULL DEFAULT '[]',
 counterexamples_json TEXT NOT NULL DEFAULT '[]', version INTEGER NOT NULL DEFAULT 1,
 updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS upgrade_candidates (
 id TEXT PRIMARY KEY, decomp_item_id TEXT NOT NULL UNIQUE REFERENCES decomp_items(id),
 target_source_key TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
 reason TEXT NOT NULL, created_at TEXT NOT NULL, decided_at TEXT);
CREATE TABLE IF NOT EXISTS upgrade_versions (
 version INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id TEXT NOT NULL UNIQUE,
 snapshot_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviewed_adoptions (
 novel_id TEXT NOT NULL, scene_id TEXT NOT NULL, option_key TEXT NOT NULL,
 reviewed_ref TEXT NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY(novel_id,scene_id,option_key));
CREATE TABLE IF NOT EXISTS usage_stats (
 option_key TEXT NOT NULL, slot TEXT NOT NULL, type_key TEXT NOT NULL,
 corpus_count INTEGER NOT NULL, adopt_count INTEGER NOT NULL, updated_at TEXT NOT NULL,
 PRIMARY KEY(option_key,slot,type_key));
'''


class LibraryService(StagingMixin, KnowledgeMixin, RecommendationMixin, MethodMixin, CorpusMixin, CorpusJobsMixin):
    def __init__(self, workspace_root: Path, *, config_path: Path | None = None,
                 ledger_path: Path | None = None) -> None:
        self.workspace = Path(workspace_root).resolve()
        self.root = self.workspace / 'library'
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / 'library.db'
        self.config_path = config_path
        self.ledger_path = ledger_path
        self._tasks: dict[str, threading.Thread] = {}
        self._task_lock = threading.RLock()
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            columns = {row['name'] for row in conn.execute('PRAGMA table_info(staging_books)')}
            if 'decomposition_requested' not in columns:
                conn.execute('ALTER TABLE staging_books ADD COLUMN decomposition_requested INTEGER NOT NULL DEFAULT 1')
            conn.executescript(METHOD_SCHEMA)
            conn.executescript(CORPUS_SCHEMA)
            conn.executescript(VOICE_FINGERPRINT_SCHEMA)
            conn.executescript(CRAFT_FINGERPRINT_SCHEMA)
            conn.executescript(GLOBAL_AUTHOR_MEMORY_SCHEMA)
            conn.executescript(VERIFIED_EXCERPT_SCHEMA)
            conn.executescript(CHART_RADAR_SCHEMA)
            conn.executescript(BOOK_DECONSTRUCT_SCHEMA)
            conn.executescript(TYPE_CONCEPT_SCHEMA)
            conn.executescript(CRAFT_TECHNIQUE_SCHEMA)
            conn.executescript(REVERSE_PROBE_SCHEMA)
            conn.executescript(EXPRESSION_CRAFT_SCHEMA)
            _ensure_builtin_expression_cards(conn)
            conn.executescript(CHARACTER_ATLAS_SCHEMA)
            _ensure_builtin_atlas_and_attitudes(conn)
        migrate_legacy(self)
        recover_corpus_jobs(self)
        from nw.studio.staging_model import recover_decompositions
        recover_decompositions(self)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=20)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def genres(self) -> dict:
        from nw.studio.corpus_catalog import DOMAINS, SCHEMA_VERSION

        rows = catalog.genres()
        books = []
        with self.connect() as conn:
            versions = conn.execute("""
                SELECT b.id, b.title, b.words, b.confirmed_types_json, v.version
                FROM corpus_structures h JOIN staging_books b ON b.id=h.book_id
                JOIN corpus_structure_versions v ON v.book_id=h.book_id AND v.version=h.approved_version
                WHERE b.status!='rejected' AND json_extract(v.body_json,'$.schema_version')=?
                ORDER BY b.title,b.id""", (SCHEMA_VERSION,))
            for book in versions:
                structure = self._corpus_row(book['id'], book['version'], conn)
                if structure['available']:
                    books.append({'id': book['id'], 'title': book['title'], 'words': book['words'],
                                  'version': book['version'], 'types': json.loads(book['confirmed_types_json']),
                                  'observed_domains': [d['domain'] for d in structure['body']['domains'] if d['status']=='observed'],
                                  'item_count': len(structure['body']['threads'])})
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            kb_versions = {
                r['type_id']: r['version']
                for r in conn.execute('SELECT type_id, version FROM type_kb')
            } if 'type_kb' in tables else {}
            fp_tag_sets: list[set[str]] = []
            if 'craft_fingerprints' in tables:
                for r in conn.execute("SELECT type_tags_json FROM craft_fingerprints WHERE status='approved'"):
                    fp_tag_sets.append(set(json.loads(r['type_tags_json'] or '[]')))
            if 'voice_fingerprints' in tables:
                for r in conn.execute("SELECT type_tags_json FROM voice_fingerprints WHERE status='approved'"):
                    fp_tag_sets.append(set(json.loads(r['type_tags_json'] or '[]')))
            ex_tag_sets: list[set[str]] = []
            if 'verified_corpus_excerpts' in tables:
                for r in conn.execute("SELECT type_tags_json FROM verified_corpus_excerpts WHERE status='approved'"):
                    ex_tag_sets.append(set(json.loads(r['type_tags_json'] or '[]')))
        from nw.production_methods.sources import MethodReader
        method_tag_sets: list[set[str]] = []
        try:
            reader = MethodReader(self.workspace)
            if reader.db_path.is_file():
                for mrow in reader.current_methods():
                    method_tag_sets.append(set(mrow['body'].get('type_tags') or ()))
        except Exception:
            pass
        for parent in rows:
            for row in [parent, *parent['children']]:
                tid = row['id']
                related = [book for book in books if tid in book['types']]
                m_cnt = sum(1 for tags in method_tag_sets if tid in tags)
                f_cnt = sum(1 for tags in fp_tag_sets if tid in tags)
                e_cnt = sum(1 for tags in ex_tag_sets if tid in tags)
                row.update(
                    book_count=len(related),
                    item_count=sum(book['item_count'] for book in related),
                    method_count=m_cnt,
                    fingerprint_count=f_cnt,
                    excerpt_count=e_cnt,
                    type_kb_version=kb_versions.get(tid, 0),
                    has_bound_materials=bool(related or m_cnt or f_cnt or e_cnt),
                    coverage=len({d for book in related for d in book['observed_domains']}),
                    coverage_total=len(DOMAINS),
                )
        return {'genres': rows, 'combinations': catalog.combinations(),
                'approved_books': books, 'analysis_schema': SCHEMA_VERSION, 'analysis_domains': DOMAINS,
                'counts': {'main': len(rows), 'sub': sum(len(r['children']) for r in rows)},
                'slots': list(catalog.SLOTS),
                'notes': ['当前原表有 35 个主类型、33 个子类型分表，共 425 个子类型；层级以原 ID 为准。',
                          '原资料未提供男频、女频、出版频道归属，未推断频道。']}

    def options(self, slot: str, parent: str = '', types: list[str] | None = None) -> dict:
        def current_options(rows: list[dict]) -> list[dict]:
            return [{**{key: value for key, value in row.items()
                        if key not in ('target_stage', 'target_stage_label', 'usage_mode', 'step_use', 'children')},
                     'children': current_options(row.get('children', []))} for row in rows]

        result = {
            'slot': slot,
            'label': catalog.SLOT_LABELS.get(slot, slot),
            'options': current_options(catalog.options(slot, parent, types=types)),
            'slots': list(catalog.SLOTS),
        }
        return result

    def _item(self, row: sqlite3.Row | dict) -> dict:
        result = dict(row)
        for stored, public in [('type_tags_json', 'type_tags'), ('stages_json', 'stages'), ('evidence_json', 'evidence')]:
            result[public] = json.loads(result.pop(stored))
        option = catalog.option_map(result['slot']).get(result['option_key'], {})
        result['name'] = option.get('name', result['option_key'])
        return result

    def _book(self, row: sqlite3.Row | dict) -> dict:
        result = dict(row)
        result['decomposition_requested'] = bool(result.get('decomposition_requested', True))
        for stored, public in [('detected_types_json', 'detected_types'), ('confirmed_types_json', 'confirmed_types'),
                               ('chapters_json', 'chapters')]:
            result[public] = json.loads(result.pop(stored))
        result.pop('file_path', None)
        return result

    def voice_fingerprints(
        self,
        *,
        types: list[str] | tuple[str, ...] | None = None,
        status: str = 'approved',
        include_incompatible: bool = False,
    ) -> list[dict]:
        with self.connect() as conn:
            return _list_voice_fingerprints(
                conn, types=types, status=status, include_incompatible=include_incompatible,
            )

    def voice_fingerprints_by_ids(self, ids: list[str] | tuple[str, ...]) -> list[dict]:
        with self.connect() as conn:
            return get_voice_fingerprints_by_ids(conn, ids)

    def craft_fingerprints(
        self,
        *,
        domain: str | None = None,
        types: list[str] | tuple[str, ...] | None = None,
        status: str = 'approved',
        include_incompatible: bool = False,
    ) -> list[dict]:
        from nw.craft_specs import all_base_name_map
        with self.connect() as conn:
            return _list_craft_fingerprints(
                conn,
                domain=domain,
                types=types,
                status=status,
                include_incompatible=include_incompatible,
                base_names=all_base_name_map(),
            )

    def craft_fingerprints_by_ids(
        self,
        ids: list[str] | tuple[str, ...],
        *,
        domain: str | None = None,
    ) -> list[dict]:
        from nw.craft_specs import all_base_name_map
        with self.connect() as conn:
            return _get_craft_fingerprints_by_ids(conn, ids, domain=domain, base_names=all_base_name_map())

    def list_global_author_memory(self, *, status: str | None = 'active', scope: str | None = None) -> list[dict]:
        with self.connect() as conn:
            return _list_global_preferences(conn, status=status, scope=scope)

    def remember_global_author_memory(self, body: dict) -> dict:
        with self.connect() as conn:
            return _remember_global_preference(
                conn,
                assertion=str(body.get('assertion') or ''),
                kind=str(body.get('kind') or 'prose'),
                scope=str(body.get('scope') or 'global'),
                genre_tags=body.get('genre_tags') if isinstance(body.get('genre_tags'), list) else None,
                workflow_stage=str(body.get('workflow_stage') or ''),
                importance=int(body.get('importance') or 3),
                source=str(body.get('source') or 'author_explicit'),
            )

    def replace_global_author_memory(self, pref_id: str, body: dict) -> dict:
        with self.connect() as conn:
            return _replace_preference(
                pref_id,
                new_assertion=str(body.get('assertion') or body.get('new_assertion') or ''),
                importance=(int(body['importance']) if body.get('importance') is not None else None),
                kind=(str(body['kind']) if body.get('kind') else None),
                library_conn=conn,
            )

    def forget_global_author_memory(self, pref_id: str) -> dict:
        with self.connect() as conn:
            return _forget_preference(pref_id, library_conn=conn)

    def list_verified_excerpts(
        self,
        *,
        types: list[str] | tuple[str, ...] | None = None,
        scene_function: str = '',
        limit: int = 20,
    ) -> list[dict]:
        with self.connect() as conn:
            return _list_verified_excerpts(conn, type_tags=types, scene_function=scene_function, limit=limit)

    def add_verified_excerpt(self, body: dict) -> dict:
        raw_text = str(body.get('raw_chapter_text') or body.get('text') or '')
        start = int(body.get('start', 0))
        end = int(body.get('end', len(raw_text)))
        extracted = _extract_and_verify_corpus_excerpt(
            raw_text, start, end,
            book_id=str(body.get('book_id') or ''),
            chapter_index=int(body.get('chapter_index') or 0),
            type_tags=body.get('type_tags') if isinstance(body.get('type_tags'), list) else None,
            scene_function=str(body.get('scene_function') or 'confrontation'),
            learn_what=str(body.get('learn_what') or ''),
            do_not_copy=str(body.get('do_not_copy') or ''),
            known_names=body.get('known_names'),
        )
        with self.connect() as conn:
            saved = _save_verified_excerpt(conn, extracted)
        return {'excerpt': saved, 'verification': extracted['verification']}

    def verified_excerpts_packet(
        self,
        *,
        types: list[str] | tuple[str, ...] | None = None,
        scene_function: str = 'confrontation',
        limit: int = 2,
    ) -> dict | None:
        with self.connect() as conn:
            return _build_writer_verified_excerpts_packet(conn, type_tags=types, scene_function=scene_function, limit=limit)

    # ---------- Chart Radar & Market Intelligence ----------

    def radar_overview(self, *, platform: str = '') -> dict:
        from nw.platform_playbooks import list_platform_playbooks, recommend_monetization_platforms
        with self.connect() as conn:
            snapshots = _list_chart_snapshots(conn, platform=platform, limit=40)
            aggregation = _aggregate_chart_snapshots(conn, platform=platform) if snapshots else {'snapshot_count': 0, 'skipped_duplicates': [], 'platforms': []}
            topics = _list_topic_decisions(conn, limit=30)
            _attach_staging_links(conn, aggregation=aggregation, topics=topics)
        return {
            'platforms': list(RADAR_PLATFORMS.values()),
            'playbooks': list_platform_playbooks(),
            'beginner_recommendations': recommend_monetization_platforms(scale='long', experience='beginner'),
            'snapshots': snapshots,
            'aggregation': aggregation,
            'topics': topics,
        }

    def radar_playbooks(self, *, scale: str = 'long', experience: str = 'beginner', types: list[str] | None = None) -> dict:
        from nw.platform_playbooks import PLAYBOOK_UPDATED_PERIOD, list_platform_playbooks, recommend_monetization_platforms
        return {
            'updated_period': PLAYBOOK_UPDATED_PERIOD,
            'playbooks': list_platform_playbooks(),
            'recommendations': recommend_monetization_platforms(
                scale=scale or 'long',
                experience=experience or 'beginner',
                genre_ids=types,
            ),
        }

    def radar_snapshot_detail(self, snapshot_id: str) -> dict:
        with self.connect() as conn:
            snap = _get_chart_snapshot(conn, snapshot_id)
            _attach_staging_links(conn, entries=snap.get('entries'))
            return snap

    def radar_send_to_staging(self, body: dict, *, fetcher: object | None = None) -> dict:
        """Download public free trial chapters (or accept pasted/uploaded text) from a Radar book and send directly into Staging for decomposition."""
        import re as _re
        if not isinstance(body, dict):
            raise ValueError('请求体必须是对象')
        title = str(body.get('title') or '').strip()
        if not title:
            raise ValueError('书名不能为空')
        author = str(body.get('author') or '').strip()
        platform = str(body.get('platform') or '').strip()
        pid = _normalize_platform_id(platform) if platform else 'custom'
        pname = _platform_display_name(pid, fallback=platform)
        book_url = str(body.get('book_url') or '').strip()
        desc_text = str(body.get('desc_text') or '').strip()
        genre_raw = str(body.get('genre_raw') or '').strip()
        raw_types = body.get('types') or body.get('mapped_type_ids') or []
        if isinstance(raw_types, str):
            raw_types = [t.strip() for t in raw_types.split(',') if t.strip()]
        valid_type_map = catalog.type_map()
        confirmed_types = [t for t in catalog.canonical_types(list(raw_types)) if t in valid_type_map]
        if not confirmed_types and genre_raw:
            confirmed_types = [t for t in _map_platform_genre_to_type_ids(genre_raw) if t in valid_type_map]

        pasted_text = str(body.get('text') or '').strip()
        mode = str(body.get('mode') or ('text' if pasted_text else 'fetch')).strip().lower()
        max_chapters = int(body.get('max_chapters') or 8)
        grade = str(body.get('grade') or 'A').strip().upper()
        if grade not in ('S', 'A', 'B'):
            grade = 'A'

        chapters_fetched = 0
        stopped_at_vip = False
        source_note = ''
        if mode == 'fetch' and not pasted_text:
            fetched = _fetch_public_book_sample(
                title=title,
                author=author,
                platform=platform,
                book_url=book_url,
                desc_text=desc_text,
                max_chapters=max_chapters,
                fetcher=fetcher,
            )
            if not fetched.get('ok'):
                return {
                    'ok': False,
                    'blocked': bool(fetched.get('blocked')),
                    'needs_manual_text': True,
                    'reason': str(fetched.get('reason') or '未能自动抓取公开试读章节，请改为粘贴正文或上传本地 TXT'),
                    'prefill': {
                        'title': title,
                        'author': author,
                        'platform': pid,
                        'platform_name': pname,
                        'book_url': book_url,
                        'desc_text': str(fetched.get('intro') or desc_text),
                        'mapped_type_ids': confirmed_types,
                    },
                }
            final_text = fetched['text']
            chapters_fetched = int(fetched.get('chapters_fetched') or 0)
            stopped_at_vip = bool(fetched.get('stopped_at_vip'))
            source_note = str(fetched.get('source_note') or f'扫榜雷达公开免费试读抓取（{pname}）')
            extent = 'partial' if (stopped_at_vip or chapters_fetched > 0) else 'complete'
        else:
            if not pasted_text:
                raise ValueError('请提供要导入的小说试读正文或本地文件内容')
            final_text = _format_radar_book_text(
                title=title,
                author=author,
                platform_name=pname,
                book_url=book_url,
                desc_text=desc_text,
                raw_body=pasted_text,
            )
            source_note = f'扫榜雷达联动导入（{pname}）'
            extent = str(body.get('extent') or 'partial')

        safe_stem = _re.sub(r'[\\/:*?"<>|\r\n]+', '_', title)[:80] or '雷达导入小说'
        imported = self.import_book(
            {'title': title, 'filename': f'{safe_stem}.txt', 'text': final_text},
            queue_for_decomposition=True,
        )
        book_id = imported['id']
        duplicate = bool(imported.get('duplicate'))
        auto_typed = False
        if confirmed_types and not imported.get('confirmed_types'):
            try:
                imported = self.review_book(book_id, {
                    'decision': 'approve',
                    'types': confirmed_types,
                    'grade': grade,
                    'decompose': True,
                    'note': source_note,
                })
                auto_typed = True
            except ValueError:
                pass
        else:
            auto_typed = bool(imported.get('confirmed_types'))

        started_job = None
        auto_decompose_error = ''
        if bool(body.get('auto_decompose')) and imported.get('confirmed_types'):
            try:
                started_job = self.decompose_book(book_id, {
                    'mode': 'targeted',
                    'options': {
                        'extent': extent if extent in ('complete', 'partial', 'unknown') else 'partial',
                        'note': source_note,
                        'auto_approve': True,
                    },
                })
            except Exception as exc:
                auto_decompose_error = str(exc)

        book = self.get_staging(book_id, include_text=False)
        return {
            'ok': True,
            'book': book,
            'duplicate': duplicate,
            'chapters_fetched': chapters_fetched,
            'stopped_at_vip': stopped_at_vip,
            'auto_typed': auto_typed,
            'job': started_job,
            'auto_decompose_error': auto_decompose_error,
            'source_note': source_note,
            'next_hash': f'#/staging/{book_id}?view=jobs',
        }

    def radar_fetch_live(self, body: dict) -> dict:
        platform = str(body.get('platform') or 'qidian').strip()
        rank_type = str(body.get('rank_type') or '').strip()
        pages = int(body.get('pages') or 2)
        fetched = _fetch_live_chart(platform, rank_type, pages=pages)
        if not fetched.get('ok'):
            return {'fetched': fetched, 'saved': None}
        with self.connect() as conn:
            saved = _save_chart_snapshot(conn, fetched)
        return {'fetched': {'ok': True, 'entry_count': len(fetched['entries'])}, 'saved': saved}

    def radar_import_chart(self, body: dict) -> dict:
        parsed = _parse_chart_import(
            str(body.get('text') or ''),
            platform=str(body.get('platform') or ''),
            list_name=str(body.get('list_name') or ''),
            fmt=str(body.get('format') or 'auto'),
        )
        with self.connect() as conn:
            saved = _save_chart_snapshot(conn, parsed, captured_date=str(body.get('captured_date') or ''))
        return {'saved': saved}

    def radar_diff_snapshots(self, body: dict) -> dict:
        cur_ids = [str(x) for x in (body.get('current_snapshot_ids') or ()) if str(x).strip()]
        base_ids = [str(x) for x in (body.get('baseline_snapshot_ids') or ()) if str(x).strip()]
        if not cur_ids or not base_ids:
            raise ValueError('趋势对比必须同时指定当前快照与基线快照')
        with self.connect() as conn:
            return _diff_chart_snapshots(conn, current_snapshot_ids=cur_ids, baseline_snapshot_ids=base_ids)

    def radar_generate_topics(self, body: dict, *, provider: object | None = None, model: str = '', params: dict | None = None) -> dict:
        snap_ids = [str(x) for x in (body.get('snapshot_ids') or ()) if str(x).strip()] or None
        with self.connect() as conn:
            return _generate_topic_decisions(
                conn,
                snapshot_ids=snap_ids,
                platform=str(body.get('platform') or ''),
                author_focus=str(body.get('author_focus') or ''),
                provider=provider if bool(body.get('use_llm')) else None,
                model=model,
                params=params,
                max_topics=int(body.get('max_topics') or 3),
            )

    def radar_title_workshop(self, body: dict, *, provider: object | None = None, model: str = '', params: dict | None = None) -> dict:
        from nw.expansion_advisor import generate_title_candidates
        platform = str(body.get('platform') or 'fanqie').strip().lower()
        bigrams: list[str] = []
        try:
            with self.connect() as conn:
                agg = _aggregate_chart_snapshots(conn, platform=platform)
                for p in agg.get('platforms') or ():
                    bigrams.extend(b['gram'] for b in (p.get('title_bigrams') or ())[:10])
        except Exception:
            pass
        return generate_title_candidates(
            genre_name=str(body.get('genre_name') or ''),
            idea=str(body.get('idea') or ''),
            protagonist=str(body.get('protagonist') or ''),
            conflict=str(body.get('conflict') or ''),
            platform=platform,
            radar_bigrams=bigrams,
            provider=(provider if bool(body.get('use_llm')) else None),
            model=model,
            params=params,
        )

    # ---------- Enhanced Book Deconstruction Pack ----------

    def get_book_anatomy(self, book_id: str, *, existing_only: bool = False) -> dict:
        row = self._staging_row(book_id)
        with self.connect() as conn:
            art = _get_book_deconstruct_artifact(conn, book_id)
            if art is None and existing_only:
                return {}
            if art is None:
                text = self._book_text(row)
                art = _run_book_deconstruct_pack(
                    conn,
                    book_id=book_id,
                    book_title=row['title'],
                    raw_text=text,
                    chapters=json.loads(row['chapters_json'] or '[]'),
                    confirmed_types=json.loads(row['confirmed_types_json'] or '[]'),
                    harvest_excerpts=False,
                    backfill_topics=False,
                )
        return art

    def run_book_anatomy(self, book_id: str, body: dict, *, provider: object | None = None, model: str = '', params: dict | None = None) -> dict:
        row = self._staging_row(book_id)
        text = self._book_text(row)
        use_llm = bool(body.get('use_llm', False))
        harvest = bool(body.get('harvest_excerpts', True))
        with self.connect() as conn:
            return _run_book_deconstruct_pack(
                conn,
                book_id=book_id,
                book_title=row['title'],
                raw_text=text,
                chapters=json.loads(row['chapters_json'] or '[]'),
                confirmed_types=json.loads(row['confirmed_types_json'] or '[]'),
                harvest_excerpts=harvest,
                provider=(provider if use_llm else None),
                model=model,
                params=params,
            )

    def extract_book_type_concepts(
        self,
        book_id: str,
        body: dict | None = None,
        *,
        provider: object | None = None,
        model: str = '',
        params: dict | None = None,
    ) -> dict:
        """Distill fuzzy conceptual genre knowledge from a staged book and bind it into `type_concept_knowledge` + `type_kb`."""
        opts = body if isinstance(body, dict) else {}
        row = self._staging_row(book_id)
        text = self._book_text(row)
        chapters = json.loads(row['chapters_json'] or '[]')
        raw_types = opts.get('types') or json.loads(row['confirmed_types_json'] or '[]')
        if isinstance(raw_types, str):
            raw_types = [x.strip() for x in raw_types.split(',') if x.strip()]
        valid_map = catalog.type_map()
        target_types = [t for t in catalog.canonical_types(list(raw_types)) if t in valid_map]
        if not target_types:
            raise ValueError('请先为本书确认至少一个小说类型，再提炼类型概念知识')

        use_llm = bool(opts.get('use_llm', False))
        existing_fps: list[dict] = []
        with self.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'craft_fingerprints' in tables:
                for frow in conn.execute(
                    "SELECT domain, body_json FROM craft_fingerprints WHERE book_id=? AND status='approved'",
                    (book_id,),
                ).fetchall():
                    existing_fps.append({'domain': frow['domain'], 'body': json.loads(frow['body_json'] or '{}')})

        extracted = _extract_concepts_rule_based(
            book_title=row['title'],
            raw_text=text,
            confirmed_types=target_types,
            existing_fingerprints=existing_fps,
        )
        mode_used = 'rule_0token'
        if use_llm and provider is not None and model:
            llm_concepts = _extract_concepts_with_llm(
                book_title=row['title'],
                raw_text=text,
                chapters=chapters,
                confirmed_types=target_types,
                provider=provider,
                model=model,
                params=params,
            )
            # Combine LLM fuzzy conceptual prompts (first priority) with deterministic signals
            for key in ('public_canon_reusables', 'item_mechanics', 'power_factions', 'role_archetypes', 'anti_drift_cues'):
                merged_list = list(dict.fromkeys([*(llm_concepts.get(key) or ()), *(extracted.get(key) or ())]))
                extracted[key] = merged_list[:14]
            mode_used = 'llm_plus_rules'

        with self.connect() as conn:
            saved_concepts = _merge_concepts_into_types(
                conn,
                type_ids=target_types,
                raw_concepts=extracted,
                book_id=book_id,
            )
        synced_types = self.sync_corpus_to_type_kb(target_types)
        return {
            'book_id': book_id,
            'book_title': row['title'],
            'mode': mode_used,
            'target_types': target_types,
            'extracted': extracted,
            'saved_concepts': saved_concepts,
            'synced_type_kb': synced_types,
        }

    # ── Dual-Engine Super Decomposition: Full Coverage Audit + Reverse Replication Probe ──

    def corpus_coverage_audit(self, *, types: list[str] | None = None) -> dict:
        with self.connect() as conn:
            return _audit_material_coverage(conn, self.workspace, genre_ids=types or None)

    def corpus_reclassify_materials(self) -> dict:
        with self.connect() as conn:
            res = _reclassify_existing_materials(conn, self.workspace)
            audit = _audit_material_coverage(conn, self.workspace)
        return {**res, 'audit': audit}

    def corpus_list_techniques(
        self,
        *,
        types: list[str] | None = None,
        step_id: str | None = None,
        craft_dimension: str | None = None,
        scene_slot: str | None = None,
        usage_mode: str | None = None,
        limit: int = 80,
    ) -> dict:
        with self.connect() as conn:
            cards = _list_craft_technique_cards(
                conn,
                genre_ids=types or None,
                step_id=step_id or None,
                craft_dimension=craft_dimension or None,
                scene_slot=scene_slot or None,
                usage_mode=usage_mode or None,
                limit=limit,
            )
        return {'techniques': cards, 'count': len(cards)}

    def corpus_save_technique(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('技法卡片数据必须是 JSON 对象')
        with self.connect() as conn:
            card = _upsert_craft_technique_card(
                conn,
                title=str(body.get('title') or ''),
                pattern_text=str(body.get('pattern_text') or ''),
                genre_tags=body.get('genre_tags') or [],
                excluded_genres=body.get('excluded_genres') or [],
                target_steps=body.get('target_steps') or [],
                craft_dimension=str(body.get('craft_dimension') or ''),
                scene_slot=str(body.get('scene_slot') or ''),
                usage_mode=str(body.get('usage_mode') or ''),
                boundary_text=str(body.get('boundary_text') or ''),
                example_quote=str(body.get('example_quote') or ''),
                source_kind=str(body.get('source_kind') or 'manual'),
                source_id=str(body.get('source_id') or ''),
                card_id=body.get('id') or None,
            )
        return {'technique': card}

    def corpus_list_reverse_probes(self, *, limit: int = 30) -> dict:
        with self.connect() as conn:
            rows = _list_reverse_reports(conn, limit=limit)
        return {'reports': rows, 'count': len(rows)}

    def corpus_get_reverse_probe(self, report_id: str) -> dict:
        with self.connect() as conn:
            return {'report': _get_reverse_report(conn, report_id)}

    def corpus_run_reverse_probe(
        self,
        body: dict,
        *,
        provider: object | None = None,
        model: str = '',
        params: dict | None = None,
    ) -> dict:
        opts = body if isinstance(body, dict) else {}
        excerpt_text = str(opts.get('excerpt_text') or '').strip()
        source_book_id = str(opts.get('book_id') or opts.get('source_book_id') or '').strip()
        source_title = str(opts.get('source_title') or '').strip()
        excerpt_title = str(opts.get('excerpt_title') or '').strip()
        raw_genres = opts.get('genre_ids') or opts.get('types') or []
        if isinstance(raw_genres, str):
            raw_genres = [x.strip() for x in raw_genres.split(',') if x.strip()]

        # If book_id is supplied without pasted excerpt_text, slice the requested chapter (or first story chapter)
        if not excerpt_text and source_book_id:
            row = self._staging_row(source_book_id)
            source_title = source_title or str(row['title'])
            if not raw_genres:
                raw_genres = json.loads(row['confirmed_types_json'] or '[]') or json.loads(row['detected_types_json'] or '[]')
            full_text = self._book_text(row)
            chapters = json.loads(row['chapters_json'] or '[]')
            ch_idx = int(opts.get('chapter_index') or 1)
            if chapters and isinstance(chapters, list):
                pick = chapters[min(max(0, ch_idx - 1), len(chapters) - 1)]
                if isinstance(pick, dict) and isinstance(pick.get('start'), int) and isinstance(pick.get('end'), int):
                    excerpt_text = full_text[pick['start']:pick['end']].strip()[:4000]
                    if not excerpt_title:
                        excerpt_title = f"{source_title} · {pick.get('title') or f'第{ch_idx}章'}"
            if not excerpt_text:
                excerpt_text = full_text[:3500].strip()

        mode = str(opts.get('mode') or 'fast').strip().lower()
        use_llm = bool(opts.get('use_llm', mode == 'deep'))
        scene_slot = str(opts.get('scene_slot') or 'confrontation').strip()
        with self.connect() as conn:
            report = _run_reverse_probe(
                conn,
                excerpt_text=excerpt_text,
                genre_ids=raw_genres,
                scene_slot=scene_slot,
                excerpt_title=excerpt_title,
                source_book_id=source_book_id,
                source_title=source_title,
                mode=mode,
                use_llm=use_llm,
                provider=provider,
                model=model,
                params=params,
                workspace_root=self.workspace,
            )
        return {'report': report}

    def corpus_promote_reverse_gap(self, report_id: str, body: dict | None = None) -> dict:
        opts = body if isinstance(body, dict) else {}
        gap_index = int(opts.get('gap_index', 0))
        overrides = opts.get('overrides') if isinstance(opts.get('overrides'), dict) else None
        with self.connect() as conn:
            res = _promote_reverse_gap_to_technique(conn, report_id, gap_index=gap_index, overrides=overrides)
        return res

    def corpus_list_expression_cards(
        self,
        *,
        category: str | None = None,
        types: list[str] | None = None,
        persona_tag: str | None = None,
        scene_slot: str | None = None,
        limit: int = 100,
    ) -> dict:
        with self.connect() as conn:
            cards = _list_expression_craft_cards(
                conn,
                category=category or None,
                genre_ids=types or None,
                persona_tag=persona_tag or None,
                scene_slot=scene_slot or None,
                limit=limit,
            )
        return {
            'cards': cards,
            'count': len(cards),
            'categories': list(_EXPRESSION_CATEGORIES),
            'persona_presets': list(_PERSONA_TAG_PRESETS),
        }

    def corpus_save_expression_card(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('用词技巧卡数据必须是 JSON 对象')
        with self.connect() as conn:
            card = _upsert_expression_craft_card(
                conn,
                category=str(body.get('category') or 'dialogue_craft'),
                title=str(body.get('title') or ''),
                before_ai=str(body.get('before_ai') or ''),
                after_craft=str(body.get('after_craft') or ''),
                why_better=str(body.get('why_better') or ''),
                persona_tags=body.get('persona_tags') or ['通用'],
                genre_tags=body.get('genre_tags') or [],
                excluded_genres=body.get('excluded_genres') or [],
                scene_slots=body.get('scene_slots') or [],
                source_kind=str(body.get('source_kind') or 'manual'),
                source_id=str(body.get('source_id') or ''),
                priority=int(body.get('priority') or 80),
                card_id=body.get('id') or None,
            )
        return {'card': card}

    def corpus_character_atlas(
        self,
        *,
        role_function: str | None = None,
        types: list[str] | None = None,
        lineage: str | None = None,
    ) -> dict:
        with self.connect() as conn:
            entries = _list_atlas_entries(conn, role_function=role_function or None, genre_ids=types or None, limit=80)
            attitudes = _list_attitude_cards(conn, lineage=lineage or None, limit=80)
        return {
            'entries': entries,
            'attitudes': attitudes,
            'role_functions': list(_ROLE_FUNCTIONS),
            'attitude_lineages': list(_ATTITUDE_LINEAGES),
        }

    def corpus_save_atlas_entry(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('人物图鉴条目必须是 JSON 对象')
        with self.connect() as conn:
            entry = _upsert_atlas_entry(conn, body)
        return {'entry': entry}

    def corpus_save_attitude_card(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('态度表达卡必须是 JSON 对象')
        with self.connect() as conn:
            card = _upsert_attitude_card(conn, body)
        return {'attitude': card}
