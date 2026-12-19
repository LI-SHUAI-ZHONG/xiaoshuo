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
    find_local_book_file as _find_local_book_file,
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
from nw.studio.auto_pipeline import (
    AutoPipelineManager as _AutoPipelineManager,
    apply_all_verified_clusters as _apply_all_verified_clusters,
    apply_cluster_fix as _apply_cluster_fix,
    audit_and_clean_reverse_warehouse as _audit_and_clean_reverse_warehouse,
    enqueue_reverse_book as _enqueue_reverse_book,
    ensure_auto_pipeline_tables as _ensure_auto_pipeline_tables,
    extract_representative_excerpts_for_reverse as _extract_representative_excerpts,
    get_kv_setting as _get_kv_setting,
    ingest_probe_report_into_clusters as _ingest_probe_report_into_clusters,
    list_reverse_issue_warehouse as _list_reverse_issue_warehouse,
    list_reverse_queue as _list_reverse_queue,
    optimize_and_verify_clusters as _optimize_and_verify_clusters,
    purge_applied_reverse_clusters as _purge_applied_reverse_clusters,
    rollback_cluster_fix as _rollback_cluster_fix,
    set_kv_setting as _set_kv_setting,
)
from nw.studio.combo_taxonomy import (
    detect_book_combo as _detect_book_combo,
    ensure_combo_tables as _ensure_combo_tables,
    filter_sub_types as _filter_sub_types,
    filter_tropes_and_combos as _filter_tropes_and_combos,
    get_combo_bound_assets as _get_combo_bound_assets,
    get_combo_profile_detail as _get_combo_profile_detail,
    list_combo_catalog as _list_combo_catalog,
    list_combo_profiles as _list_combo_profiles,
    list_main_types_for_channel as _list_main_types_for_channel,
    normalize_combo_spec as _normalize_combo_spec,
    taxonomy_payload as _combo_taxonomy_payload,
    upsert_combo_profile as _upsert_combo_profile,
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
        self._refresh_lock = threading.Lock()
        self._reverse_stop_events: dict[str, threading.Event] = {}
        self._auto_pipeline = _AutoPipelineManager()
        from nw.studio.bg_tasks import BackgroundTaskManager
        self.bg_tasks = BackgroundTaskManager()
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
            _ensure_auto_pipeline_tables(conn)
            _ensure_combo_tables(conn)
            from nw.studio.combo_playbooks import ensure_combo_playbook_table as _ensure_combo_playbook_table
            _ensure_combo_playbook_table(conn)
            # Recover any reverse_queue_items left stuck in 'running' from an interrupted prior process
            conn.execute(
                "UPDATE reverse_queue_items SET status='queued', last_error='上次进程中断，已自动复位可继续反推', updated_at=? WHERE status='running'",
                (timestamp(),),
            )
        migrate_legacy(self)
        recover_corpus_jobs(self)
        from nw.studio.staging_model import recover_decompositions
        recover_decompositions(self)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=20)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA busy_timeout=20000')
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
                for r in conn.execute("SELECT type_tags_json FROM verified_corpus_excerpts WHERE status IN ('verified', 'approved')"):
                    ex_tag_sets.append(set(json.loads(r['type_tags_json'] or '[]')))
            tech_tag_sets: list[set[str]] = []
            if 'craft_technique_cards' in tables:
                for r in conn.execute("SELECT genre_tags_json FROM craft_technique_cards WHERE status='approved' AND source_kind!='builtin_genre_seed'"):
                    tags = set(json.loads(r['genre_tags_json'] or '[]'))
                    if tags:
                        tech_tag_sets.append(tags)
            atlas_tag_sets: list[set[str]] = []
            if 'character_atlas_entries' in tables:
                for r in conn.execute("SELECT genre_tags_json FROM character_atlas_entries WHERE status='approved' AND source_kind NOT IN ('builtin_genre_seed','curated')"):
                    tags = set(json.loads(r['genre_tags_json'] or '[]'))
                    if tags:
                        atlas_tag_sets.append(tags)
            att_tag_sets: list[set[str]] = []
            if 'attitude_expression_cards' in tables:
                for r in conn.execute("SELECT genre_tags_json FROM attitude_expression_cards WHERE status='approved' AND source_kind NOT IN ('builtin_genre_seed','curated')"):
                    tags = set(json.loads(r['genre_tags_json'] or '[]'))
                    if tags:
                        att_tag_sets.append(tags)
            expr_tag_sets: list[set[str]] = []
            if 'expression_craft_cards' in tables:
                for r in conn.execute("SELECT genre_tags_json FROM expression_craft_cards WHERE status='approved' AND source_kind NOT IN ('builtin_genre_seed','curated')"):
                    tags = set(json.loads(r['genre_tags_json'] or '[]'))
                    if tags:
                        expr_tag_sets.append(tags)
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
                t_cnt = sum(1 for tags in tech_tag_sets if tid in tags)
                al_cnt = sum(1 for tags in atlas_tag_sets if tid in tags)
                at_cnt = sum(1 for tags in att_tag_sets if tid in tags)
                ex_card_cnt = sum(1 for tags in expr_tag_sets if tid in tags)
                card_cnt = al_cnt + at_cnt + ex_card_cnt
                row.update(
                    book_count=len(related),
                    item_count=sum(book['item_count'] for book in related),
                    method_count=m_cnt,
                    fingerprint_count=f_cnt,
                    excerpt_count=e_cnt,
                    technique_count=t_cnt,
                    atlas_count=al_cnt,
                    attitude_count=at_cnt,
                    expression_count=ex_card_cnt,
                    card_count=card_cnt,
                    total_asset_count=m_cnt + t_cnt + f_cnt + e_cnt + card_cnt,
                    type_kb_version=kb_versions.get(tid, 0),
                    has_bound_materials=bool(related or m_cnt or f_cnt or e_cnt or t_cnt or card_cnt),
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
        raw_cp = result.pop('combo_profile_json', None)
        try:
            parsed_cp = json.loads(raw_cp) if isinstance(raw_cp, str) and raw_cp.strip() else {}
        except Exception:
            parsed_cp = {}
        result['combo_id'] = str(result.get('combo_id') or '')
        result['combo_profile'] = parsed_cp if isinstance(parsed_cp, dict) and parsed_cp.get('id') else None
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
        combo_id: str | None = None,
        scene_function: str = '',
        limit: int = 20,
    ) -> list[dict]:
        with self.connect() as conn:
            return _list_verified_excerpts(
                conn,
                type_tags=types,
                combo_id=combo_id or None,
                scene_function=scene_function,
                limit=limit,
            )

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
        from nw.studio.radar_search import SEARCH_SOURCES, scan_local_book_library
        with self.connect() as conn:
            snapshots = _list_chart_snapshots(conn, platform=platform, limit=40)
            aggregation = _aggregate_chart_snapshots(conn, platform=platform) if snapshots else {'snapshot_count': 0, 'skipped_duplicates': [], 'platforms': []}
            topics = _list_topic_decisions(conn, limit=30)
            _attach_staging_links(conn, aggregation=aggregation, topics=topics)
            local_txt_dir = _get_kv_setting(conn, 'radar_local_txt_dir', '')
        local_lib = scan_local_book_library(local_txt_dir) if local_txt_dir else {'total': 0}
        return {
            'platforms': list(RADAR_PLATFORMS.values()),
            'search_sources': list(SEARCH_SOURCES),
            'playbooks': list_platform_playbooks(),
            'beginner_recommendations': recommend_monetization_platforms(scale='long', experience='beginner'),
            'snapshots': snapshots,
            'aggregation': aggregation,
            'topics': topics,
            'local_txt_dir': local_txt_dir,
            'local_library_count': int(local_lib.get('total') or 0),
        }

    def radar_search_catalog(self, body: dict, *, fetcher: object | None = None) -> dict:
        """Full-catalog multi-source book search (Local Library + Public-Domain Full + Qimao + Qidian + Snapshots)."""
        from nw.studio.radar_search import search_full_catalog
        opts = body if isinstance(body, dict) else {}
        with self.connect() as conn:
            local_dir = str(opts.get('local_txt_dir') or '').strip() or _get_kv_setting(conn, 'radar_local_txt_dir', '')
            min_w = opts.get('min_words')
            max_w = opts.get('max_words')
            min_words = int(min_w) if str(min_w or '').strip().isdigit() else None
            max_words = int(max_w) if str(max_w or '').strip().isdigit() else None
            full_raw = opts.get('full_only')
            full_only = full_raw is True or str(full_raw or '').strip().lower() in ('1', 'true', 'yes')
            return search_full_catalog(
                conn,
                query=str(opts.get('query') or opts.get('q') or '').strip(),
                source=str(opts.get('source') or 'all').strip(),
                genre=str(opts.get('genre') or '').strip(),
                status_filter=str(opts.get('status') or opts.get('status_filter') or '').strip(),
                full_only=full_only,
                min_words=min_words,
                max_words=max_words,
                sort=str(opts.get('sort') or 'click').strip(),
                page=int(opts.get('page') or 1),
                page_size=int(opts.get('page_size') or 30),
                local_txt_dir=local_dir,
                fetcher=fetcher,
            )

    def radar_download_to_local(self, body: dict, *, fetcher: object | None = None) -> dict:
        """Download a legally free public-domain / direct-link full book directly to `local_txt_dir` (and optionally enqueue)."""
        from nw.studio.radar_search import download_public_full_book, save_book_text_to_local_dir
        if not isinstance(body, dict):
            raise ValueError('请求体必须是对象')
        title = str(body.get('title') or '').strip()
        download_url = str(body.get('download_url') or body.get('book_url') or body.get('url') or '').strip()
        if not download_url:
            raise ValueError('请提供合法的公开免费全本下载链接（支持 .txt / .md / .epub 或维基文库页面）')
        with self.connect() as conn:
            local_dir = str(body.get('local_txt_dir') or '').strip() or _get_kv_setting(conn, 'radar_local_txt_dir', '')
        if not local_dir:
            raise ValueError('请先配置本地整本保存目录（例如 D:\\小说下载）')
        dl = download_public_full_book(
            title=title or '公开免费全本',
            download_url=download_url,
            author=str(body.get('author') or '').strip(),
            platform=str(body.get('platform') or 'public_full').strip(),
            platform_name=str(body.get('platform_name') or '公开免费全本').strip(),
            desc_text=str(body.get('desc_text') or '').strip(),
            max_chapters=int(body.get('max_chapters') or 200),
            fetcher=fetcher,
        )
        if not dl.get('ok'):
            return dl
        final_title = str(dl.get('title') or title or '公开免费全本').strip()
        saved_path = save_book_text_to_local_dir(local_dir, final_title, dl['text'])
        out: dict[str, Any] = {
            'ok': True,
            'title': final_title,
            'words': dl.get('words', 0),
            'chapters_fetched': dl.get('chapters_fetched', 0),
            'saved_local_path': saved_path,
            'local_txt_dir': local_dir,
            'source_note': dl.get('source_note', ''),
        }
        target = str(body.get('target') or '').strip().lower()
        if target in ('decomp', 'reverse', 'both'):
            sent = self.radar_send_to_staging({
                'title': final_title,
                'author': dl.get('author') or str(body.get('author') or ''),
                'platform': dl.get('platform') or str(body.get('platform') or 'public_full'),
                'mapped_type_ids': body.get('mapped_type_ids') or [],
                'mode': 'text',
                'text': dl['text'],
                'target': target,
                'extent': 'complete',
            })
            out['sent'] = sent
            out['book'] = sent.get('book')
        return out

    def get_radar_settings(self) -> dict:
        with self.connect() as conn:
            return {'local_txt_dir': _get_kv_setting(conn, 'radar_local_txt_dir', '')}

    def save_radar_settings(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('配置体必须是 JSON 对象')
        local_dir = str(body.get('local_txt_dir') or '').strip()
        if local_dir:
            p = Path(local_dir)
            if not p.is_dir():
                raise ValueError(f'本地书库文件夹不存在：{local_dir}')
        with self.connect() as conn:
            _set_kv_setting(conn, 'radar_local_txt_dir', local_dir)
        return {'local_txt_dir': local_dir}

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
        target = str(body.get('target') or 'decomp').strip().lower()
        if target not in ('decomp', 'reverse', 'both'):
            target = 'decomp'
        max_chapters = int(body.get('max_chapters') or 500)
        grade = str(body.get('grade') or 'A').strip().upper()
        if grade not in ('S', 'A', 'B'):
            grade = 'A'

        chapters_fetched = 0
        stopped_at_vip = False
        matched_local_file = ''
        saved_local_path = ''
        source_note = ''
        local_dir = str(body.get('local_txt_dir') or '').strip()
        if not local_dir:
            with self.connect() as conn:
                local_dir = _get_kv_setting(conn, 'radar_local_txt_dir', '')
        save_to_local = bool(body.get('save_to_local', True))
        direct_local_path = str(body.get('local_path') or '').strip()
        download_url = str(body.get('download_url') or '').strip()

        if body.get('epub_base64') and not pasted_text:
            from nw.studio.radar_search import decode_uploaded_epub_base64
            ep_text, ep_meta = decode_uploaded_epub_base64(str(body.get('epub_base64') or ''))
            if not ep_text.strip():
                raise ValueError('上传的 EPUB 文件未解析到有效正文')
            final_text = _format_radar_book_text(
                title=title or ep_meta.get('title') or 'EPUB导入小说',
                author=author or ep_meta.get('author') or '',
                platform_name=pname,
                book_url=book_url,
                desc_text=desc_text or ep_meta.get('desc') or '',
                raw_body=ep_text,
            )
            source_note = f'扫榜雷达上传 EPUB 整本导入（{pname}）'
            extent = 'complete'
        elif mode == 'fetch' and not pasted_text:
            from nw.studio.radar_search import (
                download_public_full_book,
                read_local_book_file,
                save_book_text_to_local_dir,
            )
            local_match = None
            if direct_local_path:
                lp = Path(direct_local_path)
                if lp.is_file():
                    info = read_local_book_file(lp)
                    local_match = {'path': info['path'], 'filename': info['filename'], 'text': info['text']}
            if local_match is None and local_dir:
                local_match = _find_local_book_file(local_dir, title)
            if local_match:
                final_text = local_match['text']
                matched_local_file = local_match['filename']
                source_note = f'全量雷达读取本地整本（{matched_local_file}）'
                extent = 'complete'
            elif download_url:
                dl = download_public_full_book(
                    title=title,
                    download_url=download_url,
                    author=author,
                    platform=pid,
                    platform_name=pname,
                    desc_text=desc_text,
                    max_chapters=max_chapters,
                    fetcher=fetcher,
                )
                if not dl.get('ok'):
                    return {
                        'ok': False,
                        'blocked': bool(dl.get('blocked')),
                        'needs_manual_text': True,
                        'reason': str(dl.get('reason') or '下载公开免费全本失败，请手动上传本地 TXT/EPUB'),
                        'prefill': {
                            'title': title, 'author': author, 'platform': pid, 'platform_name': pname,
                            'book_url': book_url or download_url, 'desc_text': desc_text,
                            'mapped_type_ids': confirmed_types, 'target': target,
                        },
                    }
                final_text = dl['text']
                chapters_fetched = int(dl.get('chapters_fetched') or 0)
                source_note = str(dl.get('source_note') or f'全量雷达公开全本直下（{pname}）')
                extent = 'complete'
                if save_to_local and local_dir:
                    saved_local_path = save_book_text_to_local_dir(local_dir, title, final_text)
            else:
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
                        'reason': str(fetched.get('reason') or '未能自动抓取公开试读章节，请配置本地整本目录或手动上传/粘贴正文'),
                        'prefill': {
                            'title': title,
                            'author': author,
                            'platform': pid,
                            'platform_name': pname,
                            'book_url': book_url,
                            'desc_text': str(fetched.get('intro') or desc_text),
                            'mapped_type_ids': confirmed_types,
                            'target': target,
                        },
                    }
                final_text = fetched['text']
                chapters_fetched = int(fetched.get('chapters_fetched') or 0)
                stopped_at_vip = bool(fetched.get('stopped_at_vip'))
                source_note = str(fetched.get('source_note') or f'扫榜雷达公开免费章抓取（{pname}）')
                extent = 'partial' if stopped_at_vip else 'complete'
                if save_to_local and local_dir and not stopped_at_vip:
                    saved_local_path = save_book_text_to_local_dir(local_dir, title, final_text)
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
            extent = str(body.get('extent') or 'complete')

        safe_stem = _re.sub(r'[\\/:*?"<>|\r\n]+', '_', title)[:80] or '雷达导入小说'
        imported = self.import_book(
            {'title': title, 'filename': f'{safe_stem}.txt', 'text': final_text},
            queue_for_decomposition=True,
            target_scope=target,
        )
        book_id = imported['id']
        duplicate = bool(imported.get('duplicate'))
        with self.connect() as conn:
            conn.execute('UPDATE staging_books SET note=?, updated_at=? WHERE id=?',
                         (source_note, timestamp(), book_id))
            reverse_item = None
            if target in ('reverse', 'both'):
                reverse_item = _enqueue_reverse_book(conn, book_id, source_note=source_note)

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
        if target in ('decomp', 'both') and bool(body.get('auto_decompose')) and imported.get('confirmed_types'):
            try:
                started_job = self.decompose_book(book_id, {
                    'mode': 'targeted',
                    'options': {
                        'extent': extent if extent in ('complete', 'partial', 'unknown') else 'complete',
                        'note': source_note,
                        'sample_mode': 'all_chapters',
                        'auto_approve': True,
                    },
                })
            except Exception as exc:
                auto_decompose_error = str(exc)

        book = self.get_staging(book_id, include_text=False)
        return {
            'ok': True,
            'target': target,
            'book': book,
            'reverse_item': reverse_item,
            'duplicate': duplicate,
            'matched_local_file': matched_local_file,
            'saved_local_path': saved_local_path,
            'chapters_fetched': chapters_fetched,
            'stopped_at_vip': stopped_at_vip,
            'auto_typed': auto_typed,
            'job': started_job,
            'auto_decompose_error': auto_decompose_error,
            'source_note': source_note,
            'next_hash': '#/reverse' if target == 'reverse' else '#/staging',
        }

    def radar_batch_send(self, body: dict, *, fetcher: object | None = None) -> dict:
        """Batch-send a list of Radar books into 待拆解仓库 or 待反推仓库."""
        if not isinstance(body, dict):
            raise ValueError('请求体必须是对象')
        items = body.get('items')
        if not isinstance(items, list) or not items:
            raise ValueError('请提供要批量送入仓库的小说列表')
        target = str(body.get('target') or 'decomp').strip().lower()
        if target not in ('decomp', 'reverse', 'both'):
            target = 'decomp'
        max_chapters = int(body.get('max_chapters') or 500)
        imported_cnt = 0
        dup_cnt = 0
        local_cnt = 0
        manual_cnt = 0
        results: list[dict] = []
        for raw_item in items[:60]:
            if not isinstance(raw_item, dict) or not str(raw_item.get('title') or '').strip():
                continue
            item_title = str(raw_item.get('title') or '').strip()
            try:
                res = self.radar_send_to_staging(
                    {**raw_item, 'target': target, 'max_chapters': max_chapters, 'auto_decompose': False},
                    fetcher=fetcher,
                )
                if res.get('ok'):
                    if res.get('duplicate'):
                        dup_cnt += 1
                    else:
                        imported_cnt += 1
                    if res.get('matched_local_file'):
                        local_cnt += 1
                    results.append({
                        'title': item_title,
                        'ok': True,
                        'duplicate': bool(res.get('duplicate')),
                        'matched_local_file': res.get('matched_local_file', ''),
                        'chapters_fetched': int(res.get('chapters_fetched') or 0),
                        'book_id': (res.get('book') or {}).get('id', ''),
                    })
                else:
                    manual_cnt += 1
                    results.append({
                        'title': item_title,
                        'ok': False,
                        'needs_manual_text': True,
                        'reason': res.get('reason', '需手动导入正文'),
                    })
            except Exception as exc:
                manual_cnt += 1
                results.append({'title': item_title, 'ok': False, 'reason': str(exc)})
        return {
            'ok': True,
            'target': target,
            'total': len(results),
            'imported': imported_cnt,
            'duplicates': dup_cnt,
            'matched_local': local_cnt,
            'needs_manual': manual_cnt,
            'results': results,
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
        llm_by_type = None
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
            if isinstance(llm_concepts.get('by_type'), dict):
                llm_by_type = llm_concepts['by_type']
            # Combine LLM fuzzy conceptual prompts (first priority) with deterministic signals
            for key in ('public_canon_reusables', 'item_mechanics', 'power_factions', 'role_archetypes', 'anti_drift_cues'):
                merged_list = list(dict.fromkeys([*(llm_concepts.get(key) or ()), *(extracted.get(key) or ())]))
                extracted[key] = merged_list[:14]
            mode_used = 'llm_plus_rules'

        from nw.studio.genre_router import partition_concepts_by_genre
        from nw.studio.type_concepts import merge_partitioned_concepts, save_type_concepts

        book_combo_id = str(row.get('combo_id') or '').strip()
        main_target_types = [t for t in target_types if str(t).startswith('GENRE_')] or target_types[:1]
        with self.connect() as conn:
            saved_concepts: list[dict] = []
            if book_combo_id and any(extracted.values()):
                saved_concepts.append(save_type_concepts(
                    conn, book_combo_id, extracted, source_book_id=book_id, merge=True,
                ))
            partitioned = partition_concepts_by_genre(
                extracted, main_target_types, conn=conn, explicit_by_type=llm_by_type,
            )
            partitioned = {k: v for k, v in partitioned.items() if str(k).startswith('GENRE_')}
            saved_concepts.extend(merge_partitioned_concepts(
                conn,
                partitioned_by_type=partitioned,
                book_id=book_id,
            ))
        synced_types = self.sync_corpus_to_type_kb(list(partitioned.keys()) or main_target_types)
        return {
            'book_id': book_id,
            'book_title': row['title'],
            'combo_id': book_combo_id,
            'mode': mode_used,
            'target_types': main_target_types,
            'extracted': extracted,
            'routed_by_type': partitioned,
            'saved_concepts': saved_concepts,
            'synced_type_kb': synced_types,
        }

    def seed_all_main_genres(self) -> dict:
        """Idempotently populate all 35 Main Genres (`type_kb`, `type_concept_knowledge`,
        genre-specific atlas/attitudes/expressions/4D techniques) without overwriting user edits.
        """
        from nw.studio.genre_kb_seed import ensure_35_main_genres_seed
        with self.connect() as conn:
            stats = ensure_35_main_genres_seed(conn)
        reclass = self.corpus_reclassify_materials()
        return {'seed_stats': stats, 'reclassify': reclass}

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
        combo_id: str | None = None,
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
                combo_id=combo_id or None,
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
                combo_id=str(body.get('combo_id') or '').strip(),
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
        combo_id = str(opts.get('combo_id') or '').strip()
        combo_profile = opts.get('combo_profile') if isinstance(opts.get('combo_profile'), dict) else None

        # Resolve book metadata & guarantee exact 5-layer combo when probing a staged book!
        if source_book_id:
            row = self._staging_row(source_book_id)
            source_title = source_title or str(row['title'])
            if not combo_id:
                try:
                    combo_id, combo_profile = self.ensure_book_combo(source_book_id)
                    row = self._staging_row(source_book_id)
                except Exception:
                    combo_id = str(row.get('combo_id') or '').strip()
            elif not combo_profile:
                try:
                    raw_cp = json.loads(row.get('combo_profile_json') or '{}')
                    if isinstance(raw_cp, dict) and raw_cp.get('id') == combo_id:
                        combo_profile = raw_cp
                except Exception:
                    pass
            if not raw_genres:
                if combo_profile and combo_profile.get('legacy_type_ids'):
                    raw_genres = list(combo_profile['legacy_type_ids'])
                else:
                    raw_genres = json.loads(row['confirmed_types_json'] or '[]')
            if not excerpt_text:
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

        if combo_id and not combo_profile:
            try:
                with self.connect() as conn:
                    combo_profile = _get_combo_profile_detail(conn, combo_id)
            except Exception:
                combo_profile = None
        if combo_profile and not raw_genres and combo_profile.get('legacy_type_ids'):
            raw_genres = list(combo_profile['legacy_type_ids'])

        mode = str(opts.get('mode') or 'fast').strip().lower()
        use_llm = bool(opts.get('use_llm', mode == 'deep'))
        scene_slot = str(opts.get('scene_slot') or 'confrontation').strip()
        with self.connect() as conn:
            report = _run_reverse_probe(
                conn,
                excerpt_text=excerpt_text,
                genre_ids=raw_genres,
                combo_id=combo_id,
                combo_profile=combo_profile,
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
        combo_id: str | None = None,
        persona_tag: str | None = None,
        scene_slot: str | None = None,
        limit: int = 100,
    ) -> dict:
        with self.connect() as conn:
            cards = _list_expression_craft_cards(
                conn,
                category=category or None,
                genre_ids=types or None,
                combo_id=combo_id or None,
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
                combo_id=str(body.get('combo_id') or '').strip(),
                priority=int(body.get('priority') or 80),
                card_id=body.get('id') or None,
            )
        return {'card': card}

    def corpus_character_atlas(
        self,
        *,
        role_function: str | None = None,
        types: list[str] | None = None,
        combo_id: str | None = None,
        lineage: str | None = None,
    ) -> dict:
        with self.connect() as conn:
            entries = _list_atlas_entries(
                conn,
                role_function=role_function or None,
                genre_ids=types or None,
                combo_id=combo_id or None,
                limit=80,
            )
            attitudes = _list_attitude_cards(
                conn,
                lineage=lineage or None,
                genre_ids=types or None,
                combo_id=combo_id or None,
                limit=80,
            )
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

    def extract_book_knowledge(
        self,
        book_id: str,
        body: dict | None = None,
        *,
        provider: object | None = None,
        model: str = '',
        params: dict | None = None,
    ) -> dict:
        """One-click knowledge extraction for a book:
        1) Distill & bind fuzzy Type Concepts to `type_kb` (0-Token or AI deep)
        2) Run Golden-3 quantitative exam & harvest 3-check verified real-prose excerpts
        3) Reclassify existing materials into 4D micro-craft techniques & sync `type_kb`.
        """
        opts = body if isinstance(body, dict) else {}
        row = self._staging_row(book_id)
        use_llm = bool(opts.get('use_llm', False))
        combo_id, combo_profile = self.ensure_book_combo(book_id)
        row = self._staging_row(book_id)
        raw_types = opts.get('types') or list(combo_profile.get('legacy_type_ids') or ()) or json.loads(row['confirmed_types_json'] or '[]')
        if isinstance(raw_types, str):
            raw_types = [x.strip() for x in raw_types.split(',') if x.strip()]
        valid_map = catalog.type_map()
        target_types = [t for t in catalog.canonical_types(list(raw_types)) if t in valid_map and str(t).startswith('GENRE_')]
        if not target_types:
            target_types = list(combo_profile.get('legacy_type_ids') or ()) or ['GENRE_XUANHUAN']

        concepts_res = self.extract_book_type_concepts(
            book_id,
            {'types': target_types, 'use_llm': use_llm},
            provider=provider,
            model=model,
            params=params,
        )
        anatomy_res = self.run_book_anatomy(
            book_id,
            {'use_llm': use_llm, 'harvest_excerpts': True},
            provider=provider,
            model=model,
            params=params,
        )
        reclass_res = self.corpus_reclassify_materials()
        mark_pushed = bool(opts.get('mark_pushed', False))
        with self.connect() as conn:
            _ensure_auto_pipeline_tables(conn)
            pushed_val = timestamp() if mark_pushed else ''
            conn.execute('UPDATE staging_books SET knowledge_pushed_at=?, updated_at=? WHERE id=?', (pushed_val, timestamp(), book_id))
        auto_cleaned = self.maybe_auto_cleanup_book_txt(book_id)
        ex = concepts_res.get('extracted') or {}
        concept_count = sum(len(ex.get(k) or ()) for k in ('public_canon_reusables', 'item_mechanics', 'power_factions', 'role_archetypes', 'anti_drift_cues'))
        return {
            'book_id': book_id,
            'book_title': row['title'],
            'combo_id': combo_id,
            'combo_profile': combo_profile,
            'mode': 'llm_deep' if (use_llm and provider is not None) else '0token_fast',
            'target_types': target_types,
            'auto_cleaned_txt': auto_cleaned,
            'counts': {
                'type_concepts': concept_count,
                'verified_excerpts': len(anatomy_res.get('harvested_excerpts') or ()),
                'emotion_modules': len(anatomy_res.get('emotion_modules') or ()),
                'reclassified_techniques': int(reclass_res.get('reclassified_count') or reclass_res.get('created') or reclass_res.get('upserted') or 0),
                'synced_types': len(concepts_res.get('synced_type_kb') or ()),
            },
            'concepts': concepts_res,
            'anatomy': anatomy_res,
        }

    def book_deconstruct_breakdown(self, book_id: str) -> dict:
        """Return a clean vertical category breakdown of everything decomposed/extracted for a single book."""
        row = self._staging_row(book_id)
        book = self._book(row)
        corpus = self.get_corpus(book_id)
        anatomy = self.get_book_anatomy(book_id, existing_only=True)
        confirmed_types = list(book.get('confirmed_types') or ())

        with self.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            # 1) Production methods derived from this book (from corpus['derived_methods'])
            methods_items = []
            seen_mids: set[str] = set()
            for dm in (corpus.get('derived_methods') or ()):
                mid = str(dm.get('method_id') or '')
                mver = int(dm.get('method_version') or 1)
                if not mid or mid in seen_mids:
                    continue
                seen_mids.add(mid)
                mr = conn.execute(
                    'SELECT body_json FROM production_method_versions WHERE method_id=? AND version=?',
                    (mid, mver),
                ).fetchone()
                mb = json.loads(mr['body_json'] or '{}') if mr else {}
                methods_items.append({
                    'id': mid,
                    'title': dm.get('title') or mb.get('title') or mid,
                    'tasks': mb.get('tasks') or [],
                    'applicability': mb.get('applicability') or [],
                    'operations': [op.get('instruction', '') for op in (mb.get('operations') or []) if isinstance(op, dict)],
                    'acceptance': [ac.get('check', '') for ac in (mb.get('acceptance') or []) if isinstance(ac, dict)],
                    'quotes': [ev.get('quote', '') for ev in (mb.get('evidence') or []) if isinstance(ev, dict) and ev.get('quote')][:2],
                })

            # 2) Four-pillar craft fingerprints + voice fingerprints
            fp_items = []
            if 'craft_fingerprints' in tables:
                for fr in conn.execute(
                    'SELECT id, domain, title, base_id, body_json FROM craft_fingerprints WHERE book_id=? ORDER BY updated_at DESC',
                    (book_id,),
                ).fetchall():
                    fb = json.loads(fr['body_json'] or '{}')
                    fp_items.append({
                        'id': fr['id'],
                        'domain': fr['domain'],
                        'title': fr['title'],
                        'techniques': fb.get('techniques') or [],
                        'dimensions': fb.get('dimensions') or {},
                        'drift_guards': fb.get('drift_guards') or [],
                    })
            if 'voice_fingerprints' in tables:
                for vr in conn.execute(
                    'SELECT id, title, base_voice_id, body_json FROM voice_fingerprints WHERE book_id=? ORDER BY updated_at DESC',
                    (book_id,),
                ).fetchall():
                    vb = json.loads(vr['body_json'] or '{}')
                    fp_items.append({
                        'id': vr['id'],
                        'domain': 'voice',
                        'title': vr['title'],
                        'techniques': vb.get('techniques') or [],
                        'dimensions': vb.get('dimensions') or {},
                        'drift_guards': vb.get('drift_guards') or [],
                    })

            # 3) 4D Micro/Macro/Open-Discovery craft techniques sourced from this book (scaled for mega-novels)
            tech_items = []
            if 'craft_technique_cards' in tables:
                for tr in conn.execute(
                    'SELECT id, title, craft_dimension, scene_slot, genre_tags_json, target_steps_json, pattern_text, boundary_text, example_quote FROM craft_technique_cards WHERE source_id LIKE ? ORDER BY updated_at DESC LIMIT 600',
                    (f'{book_id}:%',),
                ).fetchall():
                    gtags = json.loads(tr['genre_tags_json'] or '[]')
                    tech_items.append({
                        'id': tr['id'],
                        'title': tr['title'],
                        'craft_dimension': tr['craft_dimension'],
                        'scene_slot': tr['scene_slot'],
                        'scope': 'universal' if not gtags else 'genre_specific',
                        'genre_tags': gtags,
                        'target_steps': json.loads(tr['target_steps_json'] or '[]'),
                        'pattern_text': tr['pattern_text'],
                        'boundary_text': tr['boundary_text'],
                        'example_quote': tr['example_quote'],
                    })

            # 4) Harvested expression craft contrasts sourced from this book
            expr_items = []
            if 'expression_craft_cards' in tables:
                for er in conn.execute(
                    'SELECT id, category, title, before_ai, after_craft, why_better, persona_tags_json FROM expression_craft_cards WHERE source_id LIKE ? ORDER BY updated_at DESC LIMIT 200',
                    (f'{book_id}:%',),
                ).fetchall():
                    expr_items.append({
                        'id': er['id'],
                        'category': er['category'],
                        'title': er['title'],
                        'before_ai': er['before_ai'],
                        'after_craft': er['after_craft'],
                        'why_better': er['why_better'],
                        'persona_tags': json.loads(er['persona_tags_json'] or '[]'),
                    })

            # 5) Character atlas + attitude cards strictly scoped to this book's exact combo_id (ZERO cross-book bleed!)
            book_combo_id = str(book.get('combo_id') or '').strip()
            atlas_items = []
            if 'character_atlas_entries' in tables:
                ae_cols = {c[1] for c in conn.execute('PRAGMA table_info(character_atlas_entries)').fetchall()}
                if book_combo_id and 'combo_id' in ae_cols:
                    for ar in conn.execute(
                        "SELECT id, role_function, title, self_tier, vs_superior, vs_peer, vs_subordinate, leverage_root, shift_trigger_and_action FROM character_atlas_entries WHERE combo_id=? ORDER BY updated_at DESC LIMIT 60",
                        (book_combo_id,),
                    ).fetchall():
                        atlas_items.append(dict(ar))
                else:
                    for ar in conn.execute(
                        "SELECT id, role_function, title, self_tier, vs_superior, vs_peer, vs_subordinate, leverage_root, shift_trigger_and_action, genre_tags_json FROM character_atlas_entries WHERE source_kind='targeted_decomp' ORDER BY updated_at DESC LIMIT 60",
                    ).fetchall():
                        gtags = json.loads(ar['genre_tags_json'] or '[]')
                        if not confirmed_types or not gtags or set(gtags) & set(confirmed_types):
                            atlas_items.append({k: ar[k] for k in ar.keys() if k != 'genre_tags_json'})
            att_items = []
            if 'attitude_expression_cards' in tables:
                at_cols = {c[1] for c in conn.execute('PRAGMA table_info(attitude_expression_cards)').fetchall()}
                if book_combo_id and 'combo_id' in at_cols:
                    for tr in conn.execute(
                        "SELECT id, lineage, name, trigger_cognition, dialogue_channel, action_channel, behavior_channel, inner_channel FROM attitude_expression_cards WHERE combo_id=? ORDER BY updated_at DESC LIMIT 60",
                        (book_combo_id,),
                    ).fetchall():
                        att_items.append(dict(tr))
                else:
                    for tr in conn.execute(
                        "SELECT id, lineage, name, trigger_cognition, dialogue_channel, action_channel, behavior_channel, inner_channel, genre_tags_json FROM attitude_expression_cards WHERE source_kind='targeted_decomp' ORDER BY updated_at DESC LIMIT 60",
                    ).fetchall():
                        gtags = json.loads(tr['genre_tags_json'] or '[]')
                        if not confirmed_types or not gtags or set(gtags) & set(confirmed_types):
                            att_items.append({k: tr[k] for k in tr.keys() if k != 'genre_tags_json'})

            # 6) Verified real-prose excerpts from this book
            excerpt_items = []
            if 'verified_corpus_excerpts' in tables:
                for xr in conn.execute(
                    'SELECT id, scene_function, excerpt_text, learn_what FROM verified_corpus_excerpts WHERE book_id=? ORDER BY created_at DESC LIMIT 40',
                    (book_id,),
                ).fetchall():
                    d_xr = dict(xr)
                    d_xr['word_count'] = len(str(d_xr.get('excerpt_text') or ''))
                    excerpt_items.append(d_xr)

            # 7) Concept knowledge: prefer exact combo-scoped concepts first, falling back to main GENRE_*
            concept_items = []
            if 'type_concept_knowledge' in tables:
                concept_keys = [book_combo_id] if book_combo_id else []
                for tid in concept_keys:
                    cr = conn.execute(
                        'SELECT public_canon_json, item_mechanics_json, power_factions_json, role_archetypes_json, anti_drift_cues_json FROM type_concept_knowledge WHERE type_id=?',
                        (tid,),
                    ).fetchone()
                    if cr:
                        for col_k, label in (
                            ('public_canon_json', '公域可用设定'),
                            ('item_mechanics_json', '道具/资源机制'),
                            ('power_factions_json', '能力体系与势力'),
                            ('role_archetypes_json', '角色功能原型'),
                            ('anti_drift_cues_json', '防跑偏提示'),
                        ):
                            for val in json.loads(cr[col_k] or '[]'):
                                concept_items.append({'type_id': tid, 'group': label, 'text': val})
                if not concept_items and confirmed_types:
                    for tid in [t for t in confirmed_types if str(t).startswith('GENRE_')]:
                        cr = conn.execute(
                            'SELECT public_canon_json, item_mechanics_json, power_factions_json, role_archetypes_json, anti_drift_cues_json FROM type_concept_knowledge WHERE type_id=?',
                            (tid,),
                        ).fetchone()
                        if cr:
                            for col_k, label in (
                                ('public_canon_json', '公域可用设定'),
                                ('item_mechanics_json', '道具/资源机制'),
                                ('power_factions_json', '能力体系与势力'),
                                ('role_archetypes_json', '角色功能原型'),
                                ('anti_drift_cues_json', '防跑偏提示'),
                            ):
                                for val in json.loads(cr[col_k] or '[]'):
                                    concept_items.append({'type_id': tid, 'group': label, 'text': val})

            # Latest job status & chapter coverage
            latest_job = conn.execute(
                'SELECT id, kind, status, phase, error, options_json, state_json, created_at, updated_at FROM corpus_jobs WHERE book_id=? ORDER BY created_at DESC LIMIT 1',
                (book_id,),
            ).fetchone()

        job_info = None
        inferred_combo = None
        if latest_job:
            j_opts = json.loads(latest_job['options_json'] or '{}')
            j_state = json.loads(latest_job['state_json'] or '{}')
            if isinstance(j_state.get('inferred_combo'), dict):
                inferred_combo = j_state['inferred_combo']
            j_spans = j_state.get('spans') or []
            cov_ch = j_state.get('covered_chapters')
            if cov_ch is None and j_spans:
                cov_ch = len({uid for s in j_spans for uid in (s.get('unit_ids') or [s.get('unit_id')]) if uid})
            job_info = {
                'id': latest_job['id'],
                'kind': latest_job['kind'],
                'status': latest_job['status'],
                'phase': latest_job['phase'],
                'error': latest_job['error'] or '',
                'sample_mode': j_opts.get('sample_mode') or ('full_graph' if latest_job['kind'] == 'structure' else ''),
                'extract_cursor': int(j_state.get('extract_cursor') or 0),
                'spans_total': len(j_spans),
                'covered_chapters': int(cov_ch or 0),
                'total_story_chapters': int(j_state.get('total_story_chapters') or len(book.get('chapters') or ())),
                'progress': float(book.get('progress') or 0),
                'updated_at': latest_job['updated_at'],
            }

        body_doc = corpus.get('body') or {}
        events_items = [
            {'title': e.get('goal') or e.get('summary', '')[:40], 'summary': e.get('summary', ''), 'result': e.get('result', '')}
            for e in (body_doc.get('events') or ()) if e.get('granularity') == 'detail'
        ][:80]
        g3_chapters = list(((anatomy.get('golden_three') or {}).get('chapters') or ())) if anatomy else []
        em_modules = list(anatomy.get('emotion_modules') or ()) if anatomy else []

        sections = [
            {'key': 'methods', 'warehouse': 'decomp', 'label': '可复用写作方法', 'unit': '条', 'count': len(methods_items), 'items': methods_items},
            {'key': 'fingerprints', 'warehouse': 'decomp', 'label': '四维基座指纹（世界/人物/剧情/语感）', 'unit': '张', 'count': len(fp_items), 'items': fp_items},
            {'key': 'techniques', 'warehouse': 'decomp', 'label': '多维实战技法卡片（15维/通用+题材）', 'unit': '条', 'count': len(tech_items), 'items': tech_items},
            {'key': 'attitudes', 'warehouse': 'decomp', 'label': '角色态度表达卡（按题材）', 'unit': '张', 'count': len(att_items), 'items': att_items},
            {'key': 'atlas', 'warehouse': 'decomp', 'label': '人物原型图鉴（按题材）', 'unit': '条', 'count': len(atlas_items), 'items': atlas_items},
            {'key': 'expressions', 'warehouse': 'decomp', 'label': '灵动用词技巧对照', 'unit': '条', 'count': len(expr_items), 'items': expr_items},
            {'key': 'events', 'warehouse': 'decomp', 'label': '原书细拆事件观察', 'unit': '条', 'count': len(events_items), 'items': events_items},
            {'key': 'concepts', 'warehouse': 'knowledge', 'label': '类型概念知识提示', 'unit': '条', 'count': len(concept_items), 'items': concept_items},
            {'key': 'anatomy', 'warehouse': 'knowledge', 'label': '黄金三章、量化体检与副本/情绪模块', 'unit': '项', 'count': len(g3_chapters) + len(em_modules), 'items': {'golden_three': g3_chapters, 'emotion_modules': em_modules, 'quantitative': (anatomy or {}).get('quantitative') or {}}},
            {'key': 'excerpts', 'warehouse': 'knowledge', 'label': '三检匿名实文范例', 'unit': '段', 'count': len(excerpt_items), 'items': excerpt_items},
        ]
        decomp_sections = [s for s in sections if s['warehouse'] == 'decomp']
        knowledge_sections = [s for s in sections if s['warehouse'] == 'knowledge']
        return {
            'book': book,
            'combo_profile': book.get('combo_profile'),
            'inferred_combo': inferred_combo,
            'job': job_info,
            'sections': sections,
            'decomp_sections': decomp_sections,
            'knowledge_sections': knowledge_sections,
            'total_items': sum(s['count'] for s in sections),
            'decomp_total_items': sum(s['count'] for s in decomp_sections),
            'knowledge_total_items': sum(s['count'] for s in knowledge_sections),
        }

    # ---------- Independent Reverse Hub & Autonomous Batch Queues ----------

    def reverse_hub_state(self) -> dict:
        with self.connect() as conn:
            queue = _list_reverse_queue(conn)
            warehouse = _list_reverse_issue_warehouse(conn)
            local_dir = _get_kv_setting(conn, 'radar_local_txt_dir', '')
        bg_tasks_now = self.bg_tasks.snapshot(limit=20)['tasks']
        bg_rev_running = any(t['status'] == 'running' and t['kind'] == 'reverse_book' for t in bg_tasks_now)
        bg_opt_running = any(t['status'] == 'running' and t['kind'] == 'reverse_optimize' for t in bg_tasks_now)
        return {
            'queue': queue,
            'warehouse': warehouse,
            'auto': self._auto_pipeline.snapshot(),
            'bg_reverse_running': bg_rev_running,
            'bg_optimize_running': bg_opt_running,
            'local_txt_dir': local_dir,
        }

    def import_book_for_reverse(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('请求体必须是 JSON 对象')
        imported = self.import_book(body, queue_for_decomposition=True, target_scope='reverse')
        book_id = imported['id']
        duplicate = bool(imported.get('duplicate'))
        with self.connect() as conn:
            q_item = _enqueue_reverse_book(conn, book_id, source_note='本地导入反推库')
        return {'book': self.get_staging(book_id, include_text=False), 'reverse_item': q_item, 'duplicate': duplicate}

    def enqueue_book_for_reverse(self, book_id: str, *, source_note: str = '') -> dict:
        self._staging_row(book_id)
        with self.connect() as conn:
            cur_row = conn.execute('SELECT queue_scope FROM staging_books WHERE id=?', (book_id,)).fetchone()
            old_scope = str(cur_row['queue_scope'] or 'decomp') if cur_row else 'decomp'
            new_scope = 'both' if old_scope == 'decomp' else old_scope
            conn.execute('UPDATE staging_books SET queue_scope=?, updated_at=? WHERE id=?', (new_scope, timestamp(), book_id))
            q_item = _enqueue_reverse_book(conn, book_id, source_note=source_note or '手动送入反推库')
        return {'reverse_item': q_item}

    def run_reverse_queue_book(
        self,
        book_id: str,
        *,
        use_llm: bool = False,
        provider: object | None = None,
        model: str = '',
        params: dict | None = None,
        max_excerpts: int = 3,
    ) -> dict:
        combo_id, combo_profile = self.ensure_book_combo(book_id)
        row = self._staging_row(book_id)
        text = self._book_text(row)
        genre_ids = list(combo_profile.get('legacy_type_ids') or ()) or json.loads(row['confirmed_types_json'] or '[]')
        excerpts = _extract_representative_excerpts(text, max_excerpts=max_excerpts)
        if not excerpts:
            raise ValueError('本书正文过短，未抽取到可供反推压测的片段')

        now = timestamp()
        with self.connect() as conn:
            _enqueue_reverse_book(conn, book_id)
            conn.execute(
                "UPDATE reverse_queue_items SET status='running', last_error='', updated_at=? WHERE book_id=?",
                (now, book_id),
            )

        stop_ev = threading.Event()
        with self._task_lock:
            self._reverse_stop_events[book_id] = stop_ev

        report_ids: list[str] = []
        gaps_total = 0
        clusters_touched: list[dict] = []
        try:
            for ex in excerpts:
                if stop_ev.is_set():
                    with self.connect() as conn:
                        conn.execute(
                            "UPDATE reverse_queue_items SET status='queued', report_ids_json=?, gaps_found=?, last_error='已手动暂停，随时可继续反推', updated_at=? WHERE book_id=?",
                            (encode(report_ids), gaps_total, timestamp(), book_id),
                        )
                    return {
                        'book_id': book_id,
                        'book_title': row['title'],
                        'combo_id': combo_id,
                        'combo_profile': combo_profile,
                        'excerpts_tested': len(report_ids),
                        'report_ids': report_ids,
                        'gaps_found': gaps_total,
                        'clusters_touched': len(clusters_touched),
                        'paused': True,
                    }
                res = self.corpus_run_reverse_probe(
                    {
                        'excerpt_text': ex['text'],
                        'genre_ids': genre_ids,
                        'combo_id': combo_id,
                        'combo_profile': combo_profile,
                        'scene_slot': ex['scene_slot'],
                        'book_id': book_id,
                        'mode': 'deep' if (use_llm and provider is not None) else 'fast',
                        'use_llm': bool(use_llm and provider is not None),
                    },
                    provider=provider,
                    model=model,
                    params=params,
                )
                rep = res['report']
                report_ids.append(rep['id'])
                gaps_total += len(rep.get('gaps') or ())
                with self.connect() as conn:
                    touched = _ingest_probe_report_into_clusters(conn, rep, book_id=book_id, book_title=row['title'])
                    clusters_touched.extend(touched)

            with self.connect() as conn:
                conn.execute(
                    "UPDATE reverse_queue_items SET status='done', report_ids_json=?, gaps_found=?, last_error='', updated_at=? WHERE book_id=?",
                    (encode(report_ids), gaps_total, timestamp(), book_id),
                )
            auto_cleaned = self.maybe_auto_cleanup_book_txt(book_id)
            return {
                'book_id': book_id,
                'book_title': row['title'],
                'combo_id': combo_id,
                'combo_profile': combo_profile,
                'excerpts_tested': len(excerpts),
                'report_ids': report_ids,
                'gaps_found': gaps_total,
                'clusters_touched': len(clusters_touched),
                'auto_cleaned_txt': auto_cleaned,
            }
        except Exception as exc:
            with self.connect() as conn:
                conn.execute(
                    "UPDATE reverse_queue_items SET status='failed', last_error=?, updated_at=? WHERE book_id=?",
                    (str(exc)[:600], timestamp(), book_id),
                )
            raise
        finally:
            with self._task_lock:
                if self._reverse_stop_events.get(book_id) is stop_ev:
                    self._reverse_stop_events.pop(book_id, None)

    def control_reverse_book(self, book_id: str, action: str) -> dict:
        """Pause or reset a book in the reverse queue so it can never stay stuck."""
        act = str(action or '').strip().lower()
        if act not in ('pause', 'reset'):
            raise ValueError('仅支持 pause 或 reset 操作')
        with self._task_lock:
            ev = self._reverse_stop_events.get(book_id)
            if ev is not None:
                ev.set()
            elif not book_id:
                for sev in self._reverse_stop_events.values():
                    sev.set()
        if act == 'pause':
            self._auto_pipeline.stop('reverse')
        if book_id:
            with self.connect() as conn:
                if act == 'reset':
                    conn.execute(
                        "UPDATE reverse_queue_items SET status='queued', last_error='', report_ids_json='[]', gaps_found=0, updated_at=? WHERE book_id=?",
                        (timestamp(), book_id),
                    )
                else:
                    conn.execute(
                        "UPDATE reverse_queue_items SET status='queued', last_error='已手动暂停，随时可继续反推', updated_at=? WHERE book_id=? AND status='running'",
                        (timestamp(), book_id),
                    )
        return self.reverse_hub_state()

    def optimize_reverse_warehouse(self, *, require_cross_book: bool = True, cluster_id: str | None = None) -> dict:
        with self.connect() as conn:
            res = _optimize_and_verify_clusters(conn, require_cross_book=require_cross_book, cluster_id=cluster_id)
            wh = _list_reverse_issue_warehouse(conn)
        return {**res, 'warehouse': wh}

    def audit_reverse_warehouse(self, *, dry_run: bool = False) -> dict:
        with self.connect() as conn:
            audit = _audit_and_clean_reverse_warehouse(conn, dry_run=dry_run)
            wh = _list_reverse_issue_warehouse(conn)
        return {**audit, 'warehouse': wh}

    def push_staging_warehouse(self, *, warehouse: str = 'all', book_id: str = '') -> dict:
        """Push unpushed books from 拆解仓库 (`decomp`) and/or 知识仓库 (`knowledge`) into the main libraries
        (`craft_technique_cards` + `type_kb`) and immediately clear them from the warehouse outbox so they
        cannot be pushed repeatedly.
        """
        wh = str(warehouse or 'all').strip().lower()
        if wh not in ('decomp', 'knowledge', 'all'):
            raise ValueError('warehouse 参数仅支持 decomp、knowledge 或 all')
        listed = self.list_staging()['books']
        candidates = [
            b for b in listed
            if b.get('status') != 'rejected'
            and b.get('queue_scope', 'decomp') != 'reverse'
            and (not book_id or b['id'] == book_id)
        ]
        decomp_targets = [
            b for b in candidates
            if wh in ('decomp', 'all')
            and b.get('has_decomposition')
            and not b.get('decomp_pushed_at')
            and b.get('status') != 'decomposing'
            and b.get('job_status') not in ('pending', 'running')
        ]
        kb_targets = [
            b for b in candidates
            if wh in ('knowledge', 'all')
            and (b.get('has_knowledge_extract') or b.get('has_anatomy'))
            and not b.get('knowledge_pushed_at')
        ]
        if not decomp_targets and not kb_targets:
            return {
                'ok': True,
                'warehouse': wh,
                'already_empty': True,
                'pushed_decomp_count': 0,
                'pushed_knowledge_count': 0,
                'pushed_count': 0,
                'pushed_titles': [],
                'reclassified_count': 0,
                'synced_types_count': 0,
                'message': '当前仓库已清空，无待推送资料（全部已入主资料库）。',
            }

        target_types: list[str] = []
        affected_combo_ids: list[str] = []
        seen_push_books: set[str] = set()
        for b in (*decomp_targets, *kb_targets):
            bid = b['id']
            if bid not in seen_push_books:
                seen_push_books.add(bid)
                cid, cp = self.ensure_book_combo(bid)
                # Sweep any newly generated assets from this book onto its exact combo_id (zero orphans!)
                self.set_book_combo(bid, cp)
                if cid and cid not in affected_combo_ids:
                    affected_combo_ids.append(cid)
                for leg in (cp.get('legacy_type_ids') or ()):
                    if leg and str(leg).startswith('GENRE_') and leg not in target_types:
                        target_types.append(leg)
            for tid in (b.get('confirmed_types') or ()):
                if tid and str(tid).startswith('GENRE_') and tid not in target_types:
                    target_types.append(tid)

        reclass = self.corpus_reclassify_materials()
        synced = self.sync_corpus_to_type_kb(target_types) if target_types else []
        now = timestamp()
        affected_combos: list[dict] = []
        compact_stats: dict[str, int] = {}
        with self.connect() as conn:
            _ensure_auto_pipeline_tables(conn)
            for b in decomp_targets:
                conn.execute('UPDATE staging_books SET decomp_pushed_at=?, updated_at=? WHERE id=?', (now, now, b['id']))
            for b in kb_targets:
                conn.execute('UPDATE staging_books SET knowledge_pushed_at=?, updated_at=? WHERE id=?', (now, now, b['id']))
            # Strip dead/intermediate LLM call traces & raw batch blobs for pushed books so only real materials ship
            try:
                from nw.studio.repository_data import compact_library_db
                compact_stats = compact_library_db(
                    conn,
                    drop_radar_cache=False,
                    drop_dead_jobs=True,
                    compact_completed_jobs=True,
                    drop_corpus_calls=True,
                    compact_reverse_reports=False,
                    book_ids=list(seen_push_books),
                    library_root=self.root,
                    vacuum=False,
                )
            except Exception:
                compact_stats = {}
            for cid in affected_combo_ids:
                try:
                    det_c = _get_combo_profile_detail(conn, cid)
                    affected_combos.append({
                        'id': det_c['id'],
                        'label': det_c['label'],
                        'channel': det_c['channel'],
                        'total_assets': det_c['total_assets'],
                        'counts': det_c['counts'],
                    })
                except Exception:
                    pass
        pushed_titles = list(dict.fromkeys(b['title'] for b in (*decomp_targets, *kb_targets)))
        combo_labels_txt = '、'.join(c['label'] for c in affected_combos[:3])
        if len(affected_combos) > 3:
            combo_labels_txt += f' 等 {len(affected_combos)} 套组合'
        return {
            'ok': True,
            'warehouse': wh,
            'already_empty': False,
            'pushed_decomp_count': len(decomp_targets),
            'pushed_knowledge_count': len(kb_targets),
            'pushed_count': len(pushed_titles),
            'pushed_titles': pushed_titles,
            'reclassified_count': int(reclass.get('reclassified_count') or 0),
            'synced_types_count': len(synced),
            'synced_type_kb': synced,
            'affected_combos': affected_combos,
            'compacted': compact_stats,
            'message': (
                f"已安全推送 {len(pushed_titles)} 本书资料入精准方案库并清出仓库"
                f"（命中组合：{combo_labels_txt or '已归档'} · 技法重整 {int(reclass.get('reclassified_count') or 0)} 条）。"
            ),
        }

    def apply_reverse_cluster_fix(self, cluster_id: str, *, purge_after_apply: bool = False) -> dict:
        with self.connect() as conn:
            res = _apply_cluster_fix(conn, cluster_id, purge_after_apply=purge_after_apply)
            wh = _list_reverse_issue_warehouse(conn)
            cl = res.get('cluster') or {}
            cl_cid = str(cl.get('combo_id') or '').strip()
            affected_combos: list[dict] = []
            if cl_cid:
                try:
                    det_c = _get_combo_profile_detail(conn, cl_cid)
                    affected_combos.append({'id': det_c['id'], 'label': det_c['label'], 'total_assets': det_c['total_assets']})
                except Exception:
                    pass
        gtags = [t for t in (cl.get('genre_tags') or ()) if str(t).startswith('GENRE_')]
        synced = self.sync_corpus_to_type_kb(gtags) if gtags else []
        return {**res, 'synced_type_kb': synced, 'affected_combos': affected_combos, 'warehouse': wh}

    def purge_applied_reverse_clusters(self) -> dict:
        with self.connect() as conn:
            res = _purge_applied_reverse_clusters(conn)
            wh = _list_reverse_issue_warehouse(conn)
        return {**res, 'warehouse': wh}

    def apply_all_reverse_clusters(
        self,
        *,
        include_single_book_assets: bool = False,
        purge_applied: bool = True,
    ) -> dict:
        """Audit, verify via Shadow Sandbox, promote all safe reverse fixes into main asset tables,
        delete pushed clusters from the reverse warehouse (when `purge_applied=True`),
        reclassify decomposed production methods, and sync every affected main genre & combo.
        """
        with self.connect() as conn:
            res = _apply_all_verified_clusters(
                conn,
                include_single_book_assets=include_single_book_assets,
                purge_applied=purge_applied,
            )
            active_types: list[str] = [t for t in (res.get('affected_genres') or ()) if str(t).startswith('GENRE_')]
            for row in conn.execute("SELECT confirmed_types_json FROM staging_books WHERE status!='rejected'").fetchall():
                for tid in json.loads(row['confirmed_types_json'] or '[]'):
                    if tid and str(tid).startswith('GENRE_') and tid not in active_types:
                        active_types.append(tid)
        reclass = self.corpus_reclassify_materials()
        synced = self.sync_corpus_to_type_kb(active_types) if active_types else []
        affected_combos: list[dict] = []
        with self.connect() as conn:
            wh = _list_reverse_issue_warehouse(conn)
            for cid in (res.get('affected_combo_ids') or ()):
                try:
                    det_c = _get_combo_profile_detail(conn, cid)
                    affected_combos.append({
                        'id': det_c['id'],
                        'label': det_c['label'],
                        'channel': det_c['channel'],
                        'total_assets': det_c['total_assets'],
                    })
                except Exception:
                    pass
        return {
            **res,
            'reclassified_count': int(reclass.get('reclassified_count') or 0),
            'reclassified_by_source': reclass.get('by_source') or {},
            'synced_type_kb': synced,
            'affected_combos': affected_combos,
            'warehouse': wh,
        }

    def rollback_reverse_cluster_fix(self, cluster_id: str) -> dict:
        with self.connect() as conn:
            res = _rollback_cluster_fix(conn, cluster_id)
            wh = _list_reverse_issue_warehouse(conn)
        return {**res, 'warehouse': wh}

    def auto_pipeline_status(self) -> dict:
        return {'auto': self._auto_pipeline.snapshot()}

    def start_auto_decompose(self, *, fast_12: bool = False) -> dict:
        return {'auto': self._auto_pipeline.start_auto_decompose(self, fast_12=fast_12)}

    def start_auto_update_materials(self, *, use_llm: bool = False) -> dict:
        return {'auto': self._auto_pipeline.start_auto_update_materials(self, use_llm=use_llm)}

    def start_auto_reverse(
        self,
        *,
        use_llm: bool = False,
        provider: object | None = None,
        model: str = '',
        params: dict | None = None,
    ) -> dict:
        return {'auto': self._auto_pipeline.start_auto_reverse(self, use_llm=use_llm, provider=provider, model=model, params=params)}

    def stop_auto_pipeline(self, name: str) -> dict:
        if name == 'reverse':
            with self._task_lock:
                for ev in self._reverse_stop_events.values():
                    ev.set()
        return {'auto': self._auto_pipeline.stop(name)}

    def background_tasks_overview(self, production_app: object | None = None) -> dict:
        """Aggregate ALL active background tasks across novel production, decomposition, reverse hub, and AI craft tools."""
        active_items: list[dict] = []

        # 1. Running novel production jobs (6-step workflow)
        if production_app is not None and hasattr(production_app, 'list_novels'):
            try:
                novels = (production_app.list_novels() or {}).get('novels') or []
                for n in novels:
                    if n.get('running') or n.get('job_status') == 'running' or n.get('runtime_status') == 'RUNNING':
                        active_items.append({
                            'id': f"novel:{n['id']}",
                            'kind': 'novel_production',
                            'title': f"制作《{n.get('title') or n['id']}》",
                            'detail': str(n.get('current_step') or '六步写作推进中'),
                            'route': f"studio/{n['id']}",
                            'status': 'running',
                        })
            except Exception:
                pass

        # 2. Active decomposition jobs (with live extract_cursor / spans_total!)
        try:
            with self.connect() as conn:
                rows = conn.execute(
                    """
                    SELECT j.id, j.book_id, j.phase, j.status, j.state_json, b.title, b.progress
                    FROM corpus_jobs j
                    JOIN staging_books b ON b.id = j.book_id
                    WHERE j.status IN ('pending', 'running')
                    ORDER BY j.updated_at DESC
                    """
                ).fetchall()
            for r in rows:
                try:
                    st = json.loads(r['state_json'] or '{}')
                except Exception:
                    st = {}
                spans_total = len(st.get('spans') or ())
                cursor = int(st.get('extract_cursor') or 0)
                pct = int(round(float(r['progress'] or 0) * 100))
                if spans_total > 0 and r['phase'] == 'extract':
                    detail = f"拆解抽取 {cursor}/{spans_total} 批（{max(pct, int(cursor * 100 / spans_total))}%）"
                elif r['phase'] == 'synthesize':
                    detail = '综合提炼与自动类型定标中（90%）'
                else:
                    detail = f"拆解阶段：{r['phase'] or 'running'}（{pct}%）"
                active_items.append({
                    'id': f"corpus:{r['id']}",
                    'kind': 'decompose',
                    'title': f"拆解《{r['title']}》",
                    'detail': detail,
                    'route': 'staging',
                    'status': 'running',
                })
        except Exception:
            pass

        # 3. Running auto-pipeline queues (decompose / update_materials / reverse)
        auto_snap = self._auto_pipeline.snapshot()
        queue_meta = {
            'decompose': ('自动拆解队列', 'staging'),
            'update_materials': ('自动更新资料队列', 'staging'),
            'reverse': ('自动反推队列', 'reverse'),
        }
        for key, (label, route) in queue_meta.items():
            qst = auto_snap.get(key) or {}
            if qst.get('running'):
                cur_t = qst.get('current_book_title') or ''
                proc = int(qst.get('processed') or 0)
                tot = int(qst.get('total') or 0)
                active_items.append({
                    'id': f'auto:{key}',
                    'kind': f'auto_{key}',
                    'title': label,
                    'detail': f"{f'《{cur_t}》 ' if cur_t else ''}{proc}/{tot}".strip() or '顺序运行中',
                    'route': route,
                    'status': 'running',
                })

        # 4. Ad-hoc BackgroundTaskManager tasks (extract-knowledge, reverse-book, optimize, radar, novel AI tools)
        bg_snap = self.bg_tasks.snapshot(limit=25)
        for t in bg_snap['tasks']:
            if t['status'] == 'running':
                active_items.append({
                    'id': t['id'],
                    'kind': t['kind'],
                    'title': t['title'],
                    'detail': t['summary'],
                    'route': t['route'],
                    'status': 'running',
                })

        return {
            'running_count': len(active_items),
            'active': active_items,
            'recent_tasks': bg_snap['tasks'],
            'auto': auto_snap,
        }

    def pause_all_background_work(self) -> None:
        """Gracefully signal all auto-pipelines, reverse book workers, and running corpus jobs to pause."""
        try:
            for name in ('decompose', 'update_materials', 'reverse'):
                self._auto_pipeline.stop(name)
        except Exception:
            pass
        with self._task_lock:
            for ev in self._reverse_stop_events.values():
                ev.set()
        try:
            now = timestamp()
            with self.connect() as conn:
                conn.execute(
                    "UPDATE corpus_jobs SET control='pause', updated_at=? WHERE status IN ('pending','running')",
                    (now,),
                )
        except Exception:
            pass

    def refresh_all_studio_data(self) -> dict:
        """Idempotently refresh ALL studio data libraries (0-Token, safe on startup or after update):
        1) 35 main genres + 15-dim universal macro craft baseline seeds
        2) Reclassify decomposed methods/fingerprints/modules/excerpts into craft_technique_cards
        3) Sync all active staged/seeded genre insights into `type_kb`
        4) Recover any stale `running` reverse queue items.
        """
        lock = getattr(self, '_refresh_lock', None)
        if lock is not None:
            with lock:
                return self._refresh_all_studio_data_unlocked()
        return self._refresh_all_studio_data_unlocked()

    def _refresh_all_studio_data_unlocked(self) -> dict:
        seed_stats = self.seed_all_main_genres()
        reclass = self.corpus_reclassify_materials()
        now = timestamp()
        active_types: list[str] = []
        with self.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'reverse_queue_items' in tables:
                conn.execute(
                    "UPDATE reverse_queue_items SET status='queued', updated_at=? WHERE status='running'",
                    (now,),
                )
            for row in conn.execute("SELECT confirmed_types_json FROM staging_books WHERE status!='rejected'").fetchall():
                for tid in json.loads(row['confirmed_types_json'] or '[]'):
                    if tid not in active_types:
                        active_types.append(tid)
            if 'reverse_issue_clusters' in tables:
                for row in conn.execute("SELECT genre_tags_json FROM reverse_issue_clusters WHERE status='applied'").fetchall():
                    for tid in json.loads(row['genre_tags_json'] or '[]'):
                        if tid not in active_types:
                            active_types.append(tid)
        synced = self.sync_corpus_to_type_kb(active_types) if active_types else []
        books = self.list_staging()['books']
        with self.connect() as conn:
            wh_audit = _audit_and_clean_reverse_warehouse(conn, dry_run=False)
            wh = _list_reverse_issue_warehouse(conn)
        return {
            'ok': True,
            'seeded': seed_stats,
            'reclassified_count': int(reclass.get('reclassified_count') or 0),
            'synced_types_count': len(synced),
            'books_total': len(books),
            'decomposed_books': sum(1 for b in books if b.get('has_decomposition')),
            'knowledge_books': sum(1 for b in books if b.get('has_knowledge_extract')),
            'reverse_clusters': int(wh.get('total_clusters') or 0),
            'reverse_audit_cleaned': int(wh_audit.get('total_before', 0)) - int(wh_audit.get('total_after', 0)),
            'updated_at': timestamp(),
        }

    # --- Five-layer Cascading Combo Taxonomy & Strict Exact-Match Isolation APIs ---

    def combo_taxonomy(self) -> dict:
        return _combo_taxonomy_payload()

    def filter_combo_options(self, body: dict) -> dict:
        req = body if isinstance(body, dict) else {}
        channel = 'female' if str(req.get('channel') or 'male').strip().lower() == 'female' else 'male'
        main_type = str(req.get('main_type') or '').strip()
        raw_subs = req.get('sub_types') or []
        if isinstance(raw_subs, str):
            raw_subs = [x.strip() for x in raw_subs.split(',') if x.strip()]
        sub_types = [str(s).strip() for s in raw_subs if str(s).strip()][:2]
        raw_tropes = req.get('tropes') or []
        if isinstance(raw_tropes, str):
            raw_tropes = [x.strip() for x in raw_tropes.split(',') if x.strip()]
        tropes = [str(t).strip() for t in raw_tropes if str(t).strip()][:4]

        main_types = _list_main_types_for_channel(channel)
        valid_main_ids = {m['id'] for m in main_types}
        if main_type and main_type not in valid_main_ids:
            main_type = ''
            sub_types = []
            tropes = []

        # Layer 2 & 3 cascading sub-type filtering (auto-prunes mutually exclusive picks)
        sub_types_1 = _filter_sub_types(channel, main_type, []) if main_type else []
        valid_sub1_ids = {s['id'] for s in sub_types_1}
        clean_subs: list[str] = []
        # A saved profile is sorted by id for hashing. Its dependent setting
        # can precede the type that makes it available in the selection list.
        if len(sub_types) == 2 and sub_types[0] not in valid_sub1_ids and sub_types[1] in valid_sub1_ids:
            sub_types.reverse()
        if sub_types and sub_types[0] in valid_sub1_ids:
            clean_subs.append(sub_types[0])
        sub_types_2 = _filter_sub_types(channel, main_type, clean_subs) if (main_type and clean_subs) else []
        valid_sub2_ids = {s['id'] for s in sub_types_2}
        if len(sub_types) >= 2 and sub_types[1] in valid_sub2_ids:
            clean_subs.append(sub_types[1])

        # Layer 4 cascading tropes & curated multi-trope combos
        trope_data = (
            _filter_tropes_and_combos(channel, main_type, clean_subs, selected=tropes)
            if main_type else {'eligible_tropes': [], 'recommended_combos': []}
        )
        eligible_ids = {t['id'] for t in trope_data['eligible_tropes']}
        clean_tropes = [t for t in tropes if t in eligible_ids]

        # Annotate recommended combos with exact-match asset availability (zero borrowing!)
        with self.connect() as conn:
            _ensure_combo_tables(conn)
            for rec in trope_data['recommended_combos']:
                try:
                    spec = _normalize_combo_spec({
                        'channel': channel,
                        'main_type': main_type,
                        'sub_types': clean_subs,
                        'tropes': rec['tropes'],
                    })
                    bound = _get_combo_bound_assets(conn, spec['id'], include_items=False)
                    rec['combo_id'] = spec['id']
                    rec['label'] = spec['label']
                    rec['has_assets'] = bound['has_assets']
                    rec['counts'] = bound['counts']
                    rec['total_assets'] = bound['total_assets']
                except Exception:
                    rec['combo_id'] = ''
                    rec['has_assets'] = False
                    rec['counts'] = {}
                    rec['total_assets'] = 0

            combo_profile = None
            assets = None
            if main_type and (clean_tropes or not tropes):
                combo_profile = _normalize_combo_spec({
                    'channel': channel,
                    'main_type': main_type,
                    'sub_types': clean_subs,
                    'tropes': clean_tropes,
                })
                assets = _get_combo_bound_assets(conn, combo_profile['id'], include_items=True)

        return {
            'channel': channel,
            'main_type': main_type,
            'sub_types': clean_subs,
            'tropes': clean_tropes,
            'main_types': main_types,
            'sub_types_1': sub_types_1,
            'sub_types_2': sub_types_2,
            'eligible_tropes': trope_data['eligible_tropes'],
            'recommended_combos': trope_data['recommended_combos'],
            'combo_profile': combo_profile,
            'assets': assets,
        }

    def list_combos(self, *, channel: str = '', include_catalog: bool = False) -> dict:
        from nw.studio.combo_playbooks import ensure_combo_playbook_table
        with self.connect() as conn:
            _ensure_combo_tables(conn)
            ensure_combo_playbook_table(conn)
            items = _list_combo_catalog(conn, channel=channel) if include_catalog else _list_combo_profiles(conn, channel=channel)
            pb_rows = {
                str(r['combo_id']): {'locked': bool(r['locked']), 'version': int(r['version'] or 1)}
                for r in conn.execute('SELECT combo_id, locked, version FROM combo_playbooks').fetchall()
            }
        for item in items:
            pb = pb_rows.get(str(item.get('id') or ''))
            item['playbook_locked'] = bool(pb['locked']) if pb else False
            item['playbook_version'] = int(pb['version']) if pb else 1
        if include_catalog:
            items.sort(key=lambda x: (
                not bool(x.get('playbook_locked')),
                not bool(x.get('has_assets')),
                -int(x.get('total_assets') or 0),
                not bool(x.get('in_db')),
                int(x.get('_catalog_order', 9999)),
                str(x.get('label') or ''),
            ))
            for item in items:
                item.pop('_catalog_order', None)
        return {
            'channel': channel,
            'include_catalog': bool(include_catalog),
            'combos': items,
            'total': len(items),
            'populated_count': sum(1 for x in items if x.get('has_assets')),
            'locked_count': sum(1 for x in items if x.get('playbook_locked')),
        }

    def get_combo(self, combo_id: str) -> dict:
        with self.connect() as conn:
            _ensure_combo_tables(conn)
            detail = _get_combo_profile_detail(conn, combo_id)
        if detail is None:
            raise FileNotFoundError('未找到该精准流派组合方案')
        return detail

    def get_combo_playbook(self, combo_id: str) -> dict:
        from nw.studio.combo_playbooks import get_combo_playbook
        return get_combo_playbook(self, combo_id)

    def save_combo_playbook(self, combo_id: str, body: dict) -> dict:
        from nw.studio.combo_playbooks import save_combo_playbook
        return save_combo_playbook(self, combo_id, body)

    def refresh_combo_playbook(self, combo_id: str) -> dict:
        from nw.studio.combo_playbooks import refresh_combo_playbook
        return refresh_combo_playbook(self, combo_id)

    def detect_staging_book_combo(self, book_id: str) -> dict:
        """Auto-detect fixed 5-layer `(channel, main_type, sub_types, tropes)` from book title & text."""
        row = self._staging_row(book_id)
        text = ''
        try:
            if self._book_file_path(row).is_file():
                text = self._book_text(row)
        except Exception:
            text = ''
        return _detect_book_combo(row.get('title') or '', text)

    def set_book_combo(self, book_id: str, spec: dict) -> dict:
        """Bind a staged reference book & ALL its extracted/promoted assets strictly to an exact 5-layer combo."""
        row = self._staging_row(book_id)
        now = timestamp()
        with self.connect() as conn:
            _ensure_combo_tables(conn)
            profile = _upsert_combo_profile(conn, spec)
            cid = profile['id']
            legacy_ids = list(profile['legacy_type_ids'])
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            # Preserve any legacy type_tags already pinned inside signed production_method_versions so
            # check_source_types() provenance verification never breaks on existing approved methods.
            existing_confirmed = json.loads(row.get('confirmed_types_json') or '[]')
            has_existing_methods = False
            if 'corpus_method_origins' in tables:
                has_existing_methods = conn.execute(
                    'SELECT 1 FROM corpus_method_origins WHERE book_id=? LIMIT 1', (book_id,),
                ).fetchone() is not None
            if has_existing_methods and existing_confirmed:
                merged_types = list(dict.fromkeys([*legacy_ids, *existing_confirmed]))
            else:
                merged_types = legacy_ids
            next_status = 'queued' if row.get('status') == 'pending_review' else row.get('status')
            conn.execute(
                '''UPDATE staging_books
                   SET combo_id=?, combo_profile_json=?, confirmed_types_json=?, status=?, updated_at=?
                   WHERE id=?''',
                (cid, encode(profile), encode(merged_types), next_status, now, book_id),
            )
            updated_counts: dict[str, int] = {}

            # 1. production_methods linked via corpus_method_origins
            if {'production_methods', 'corpus_method_origins'} <= tables:
                cur = conn.execute(
                    '''UPDATE production_methods SET combo_id=?
                       WHERE id IN (SELECT DISTINCT method_id FROM corpus_method_origins WHERE book_id=?)''',
                    (cid, book_id),
                )
                updated_counts['production_methods'] = int(cur.rowcount or 0)

            # 2. Direct book_id-keyed tables
            for tbl in ('verified_corpus_excerpts', 'craft_fingerprints', 'voice_fingerprints', 'book_deconstruct_artifacts'):
                if tbl in tables:
                    cur = conn.execute(f'UPDATE {tbl} SET combo_id=? WHERE book_id=?', (cid, book_id))
                    updated_counts[tbl] = int(cur.rowcount or 0)

            # 3. craft_technique_cards derived from this book's methods/excerpts/fingerprints/artifacts
            if 'craft_technique_cards' in tables:
                source_ids: set[str] = set()
                if 'corpus_method_origins' in tables:
                    for r in conn.execute('SELECT DISTINCT method_id FROM corpus_method_origins WHERE book_id=?', (book_id,)).fetchall():
                        source_ids.add(str(r['method_id']))
                if 'verified_corpus_excerpts' in tables:
                    for r in conn.execute('SELECT id FROM verified_corpus_excerpts WHERE book_id=?', (book_id,)).fetchall():
                        source_ids.add(str(r['id']))
                cnt_tech = 0
                if source_ids:
                    ph = ','.join('?' for _ in source_ids)
                    cur = conn.execute(
                        f'UPDATE craft_technique_cards SET combo_id=? WHERE source_id IN ({ph})',
                        (cid, *source_ids),
                    )
                    cnt_tech += int(cur.rowcount or 0)
                # Also match `<book_id>:*` (emotion_modules / rhythm_registry) and `<fp_id>:*`
                fp_prefixes = [f'{book_id}:%']
                for ftbl in ('craft_fingerprints', 'voice_fingerprints'):
                    if ftbl in tables:
                        for r in conn.execute(f'SELECT id FROM {ftbl} WHERE book_id=?', (book_id,)).fetchall():
                            fp_prefixes.append(f"{r['id']}:%")
                for pref in fp_prefixes:
                    cur = conn.execute(
                        'UPDATE craft_technique_cards SET combo_id=? WHERE source_id LIKE ?',
                        (cid, pref),
                    )
                    cnt_tech += int(cur.rowcount or 0)
                updated_counts['craft_technique_cards'] = cnt_tech

            # 3b. expression_craft_cards derived via targeted_decomp from this book (`<book_id>:*`)
            if 'expression_craft_cards' in tables:
                cur = conn.execute(
                    'UPDATE expression_craft_cards SET combo_id=? WHERE source_id LIKE ?',
                    (cid, f'{book_id}:%'),
                )
                updated_counts['expression_craft_cards'] = int(cur.rowcount or 0)

            # 4. reverse_issue_clusters & reverse_gap_reports associated with this book
            if 'reverse_issue_clusters' in tables:
                rcnt = 0
                for r in conn.execute('SELECT id, book_ids_json FROM reverse_issue_clusters').fetchall():
                    bids = json.loads(r['book_ids_json'] or '[]')
                    if book_id in bids:
                        conn.execute('UPDATE reverse_issue_clusters SET combo_id=?, updated_at=? WHERE id=?', (cid, now, r['id']))
                        rcnt += 1
                updated_counts['reverse_issue_clusters'] = rcnt
            if 'reverse_gap_reports' in tables:
                rg_cols = {c[1] for c in conn.execute('PRAGMA table_info(reverse_gap_reports)').fetchall()}
                if 'combo_id' in rg_cols:
                    cur = conn.execute('UPDATE reverse_gap_reports SET combo_id=?, updated_at=? WHERE source_book_id=?', (cid, now, book_id))
                    updated_counts['reverse_gap_reports'] = int(cur.rowcount or 0)

            assets = _get_combo_bound_assets(conn, cid, include_items=False)

        return {
            'ok': True,
            'book': self._book(self._staging_row(book_id)),
            'combo_profile': profile,
            'updated_counts': updated_counts,
            'combo_assets': assets,
        }

    def ensure_book_combo(self, book_id: str) -> tuple[str, dict]:
        """Guarantee that a staged book is bound to an exact 5-layer fixed combo.
        If already bound, returns `(combo_id, combo_profile)` immediately.
        Otherwise classifies using any existing decomposed materials (corpus job synthesis/observations,
        craft/voice fingerprints, anatomy artifacts) + book text, and binds via `set_book_combo`.
        """
        from nw.studio.combo_taxonomy import classify_combo_from_decomposition, detect_book_combo

        row = self._staging_row(book_id)
        existing_cid = str(row.get('combo_id') or '').strip()
        try:
            existing_cp = json.loads(row.get('combo_profile_json') or '{}')
        except Exception:
            existing_cp = {}
        if existing_cid and isinstance(existing_cp, dict) and existing_cp.get('id') == existing_cid:
            return existing_cid, existing_cp

        text = self._book_text(row) if self._book_file_path(row).is_file() else ''
        all_obs: list[dict] = []
        synthesis: dict = {}
        extracted_batches: list[dict] = []
        extra_bits: list[str] = []
        with self.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if 'corpus_jobs' in tables:
                jrow = conn.execute(
                    'SELECT state_json FROM corpus_jobs WHERE book_id=? ORDER BY updated_at DESC LIMIT 1',
                    (book_id,),
                ).fetchone()
                if jrow and jrow['state_json']:
                    try:
                        jst = json.loads(jrow['state_json'])
                        if isinstance(jst.get('synthesis'), dict):
                            synthesis = jst['synthesis']
                        if isinstance(jst.get('extracted'), list):
                            extracted_batches = jst['extracted']
                            for rec in extracted_batches:
                                if isinstance(rec, dict) and isinstance(rec.get('observations'), list):
                                    all_obs.extend(o for o in rec['observations'] if isinstance(o, dict))
                    except Exception:
                        pass
            if 'craft_fingerprints' in tables:
                for fr in conn.execute('SELECT title, body_json FROM craft_fingerprints WHERE book_id=?', (book_id,)).fetchall():
                    extra_bits.append(f"{fr['title']} {str(fr['body_json'] or '')[:600]}")
            if 'voice_fingerprints' in tables:
                for vr in conn.execute('SELECT title, body_json FROM voice_fingerprints WHERE book_id=?', (book_id,)).fetchall():
                    extra_bits.append(f"{vr['title']} {str(vr['body_json'] or '')[:400]}")
            if 'book_deconstruct_artifacts' in tables:
                ar = conn.execute('SELECT emotion_modules_json FROM book_deconstruct_artifacts WHERE book_id=?', (book_id,)).fetchone()
                if ar and ar['emotion_modules_json']:
                    extra_bits.append(str(ar['emotion_modules_json'])[:800])

        if all_obs or synthesis:
            cls = classify_combo_from_decomposition(
                title=str(row.get('title') or ''),
                content=f"{text[:40000]}\n{' '.join(extra_bits)}",
                all_obs=all_obs,
                synthesis=synthesis,
                extracted_batches=extracted_batches,
            )
            spec = cls['combo_profile']
        else:
            det = detect_book_combo(
                str(row.get('title') or ''),
                text,
                decomposed_text='\n'.join(extra_bits),
            )
            spec = det['combo_profile']

        bound = self.set_book_combo(book_id, spec)
        profile = bound['combo_profile']
        return profile['id'], profile
