"""Editable type knowledge and independently versioned, approved upgrades."""
from __future__ import annotations

from copy import deepcopy
import json
import re
from uuid import uuid4

from nw.studio import catalog
from nw.studio.library_util import encode, timestamp
from nw.task_models import content_sha256


def freeze_type_knowledge(library: KnowledgeMixin, types: list[str], *, combo_id: str | None = None) -> list[dict]:
    """Copy the selected type records so later knowledge edits cannot change a project.

    When `combo_id` is supplied, strictly isolates `concept_guide` and `corpus_binding` to that
    exact combo_id (zero cross-channel or parent-genre borrowing!).
    """
    originals = catalog.type_map()
    cid = str(combo_id or '').strip()
    combo_concept_summary = ''
    combo_binding_payload: dict | None = None
    if cid and library is not None:
        try:
            with library.connect() as conn:
                from nw.studio.type_concepts import get_type_concepts
                cc = get_type_concepts(conn, cid, type_name=cid)
                if isinstance(cc, dict) and cc.get('has_concepts') and cc.get('prompt_summary'):
                    combo_concept_summary = str(cc['prompt_summary'])[:700]
        except Exception:
            combo_concept_summary = ''
        try:
            if hasattr(library, 'get_combo'):
                cd = library.get_combo(cid)
                ca = (cd or {}).get('assets') if isinstance(cd, dict) else None
                if isinstance(ca, dict) and ca.get('has_assets'):
                    counts = ca.get('counts') or {}
                    hl: list[str] = []
                    for m in (ca.get('methods') or ())[:6]:
                        if isinstance(m, dict) and m.get('title'):
                            hl.append(f"「{m['title']}」")
                    for tc in (ca.get('techniques') or ())[:6]:
                        if isinstance(tc, dict) and tc.get('title'):
                            hl.append(f"[{tc.get('craft_dimension_name') or tc.get('craft_dimension') or '技法'}] {tc['title']}")
                    combo_binding_payload = {
                        'combo_id': cid,
                        'book_count': int(counts.get('books') or 0),
                        'method_count': int(counts.get('methods') or 0),
                        'technique_count': int(counts.get('techniques') or 0),
                        'fingerprint_count': int(counts.get('fingerprints') or 0),
                        'excerpt_count': int(counts.get('excerpts') or 0),
                        'ready_steps': len({s for m in (ca.get('methods') or ()) for s in (m.get('stages') or ())}),
                        'method_titles': [m['title'] for m in (ca.get('methods') or ())[:10] if isinstance(m, dict) and m.get('title')],
                        'fingerprint_titles': [f['title'] for f in (ca.get('fingerprints') or ())[:6] if isinstance(f, dict) and f.get('title')],
                        'craft_highlights': hl[:8],
                    }
        except Exception:
            combo_binding_payload = None

    rows = []
    for idx, ident in enumerate(dict.fromkeys(types)):
        knowledge = deepcopy(library.get_type(ident))
        bound = knowledge.pop('bound_corpus', None)
        concept = knowledge.pop('concept_knowledge', None)
        original = originals[ident]
        knowledge['origin'] = 'editorial' if knowledge['version'] else 'workflow'
        if knowledge['origin'] == 'editorial':
            # The file citation identifies the base definition. The local revision
            # identifies the editorial wording saved in the snapshot.
            knowledge['original_definition'] = original.get('definition', '')
        if parent := original.get('parent_id'):
            knowledge['parent_id'] = parent
        if cid:
            # Strict combo isolation: only attach this exact combo's own concepts/bindings on the primary entry,
            # NEVER borrow parent/cross-channel GENRE_* concepts or bindings!
            if idx == 0:
                if combo_concept_summary:
                    knowledge['concept_guide'] = combo_concept_summary
                if combo_binding_payload is not None:
                    knowledge['corpus_binding'] = combo_binding_payload
        else:
            if isinstance(concept, dict) and concept.get('has_concepts') and concept.get('prompt_summary'):
                knowledge['concept_guide'] = str(concept['prompt_summary'])[:700]
            if isinstance(bound, dict) and bound.get('has_bound_materials'):
                knowledge['corpus_binding'] = {
                    'book_count': bound.get('book_count', 0),
                    'method_count': bound.get('method_count', 0),
                    'technique_count': bound.get('technique_count', 0),
                    'fingerprint_count': bound.get('fingerprint_count', 0),
                    'excerpt_count': bound.get('excerpt_count', 0),
                    'ready_steps': bound.get('ready_steps', 0),
                    'method_titles': [m['title'] for m in (bound.get('methods') or ())[:10]],
                    'fingerprint_titles': [f['title'] for f in (bound.get('fingerprints') or ())[:6]],
                    'craft_highlights': list(bound.get('craft_highlights') or ())[:8],
                }
        knowledge['sha256'] = content_sha256(knowledge)
        rows.append(knowledge)
    return rows


_PROMPT_ARRAY_LIMITS = {
    'includes': (10, 260), 'excludes': (10, 260), 'features': (10, 260),
    'examples': (4, 200), 'counterexamples': (4, 200),
}


def project_type_knowledge(rows: list[dict]) -> list[dict]:
    """Send a bounded excerpt with a fingerprint of the complete stored record."""
    projected = []
    for row in rows:
        packet = deepcopy(row)
        limits = {}
        if len(row['definition']) > 1600:
            packet['definition'] = row['definition'][:1600]
            limits['definition'] = {'chars_omitted': len(row['definition']) - 1600}
        for field, (max_items, max_chars) in _PROMPT_ARRAY_LIMITS.items():
            items = row[field]
            visible = items[:max_items]
            packet[field] = [item[:max_chars] for item in visible]
            omitted = len(items) - len(visible)
            shortened = sum(len(item) > max_chars for item in visible)
            if omitted or shortened:
                limits[field] = {'items_omitted': omitted, 'items_shortened': shortened}
        if limits:
            packet['excerpt_limits'] = limits
        projected.append(packet)
    return projected


class KnowledgeMixin:
    def get_type(self, ident: str) -> dict:
        original = catalog.type_map().get(ident)
        if not original:
            raise FileNotFoundError('类型不存在')
        with self.connect() as conn:
            stored = conn.execute('SELECT * FROM type_kb WHERE type_id=?', (ident,)).fetchone()
            from nw.studio.type_concepts import get_type_concepts
            concept = get_type_concepts(conn, ident, type_name=original['name'])
        result = {'type_id': ident, 'id': ident, 'name': original['name'],
                  'definition': original.get('definition', ''), 'includes': [], 'excludes': [],
                  'features': [], 'examples': [], 'counterexamples': [], 'version': 0,
                  'source_ref': original['source_ref'], 'concept_knowledge': concept}
        if stored:
            result.update(definition=stored['definition'], version=stored['version'], updated_at=stored['updated_at'])
            for field, column in [('includes', 'includes'), ('excludes', 'excludes'), ('features', 'features_json'),
                                   ('examples', 'examples_json'), ('counterexamples', 'counterexamples_json')]:
                result[field] = json.loads(stored[column])
        bound = self.type_corpus_bindings(ident)
        if bound.get('has_bound_materials'):
            result['bound_corpus'] = bound
        return result

    def type_corpus_bindings(self, ident: str) -> dict:
        """Aggregate verified decomposed novel materials bound to a single genre/subgenre option."""
        from nw.materials.phase_routes import ORDER
        from nw.production_methods.matching import type_match
        from nw.production_methods.sources import MethodReader

        canonical_id = catalog.canonical_types([ident])[0] if ident in catalog.type_map() else ident
        is_subgenre = canonical_id.startswith('SUB_')

        def _matches_type(tags: list[str]) -> bool:
            if not tags:
                return False
            if canonical_id in tags:
                return True
            # Never copy parent GENRE_* assets down into a SUB_* subgenre!
            if is_subgenre:
                return False
            return bool(type_match([canonical_id], tags))
        books: list[dict] = []
        methods: list[dict] = []
        fingerprints: list[dict] = []
        excerpt_count = 0
        deconstruct_modules: list[dict] = []
        suggested_includes: list[str] = []
        suggested_features: list[str] = []
        suggested_excludes: list[str] = []
        suggested_examples: list[str] = []
        suggested_counterexamples: list[str] = []
        ready_step_ids: set[str] = set()

        try:
            with self.connect() as conn:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if {'staging_books', 'corpus_structures'} <= tables:
                    for row in conn.execute(
                        '''SELECT b.id, b.title, b.confirmed_types_json, s.approved_version
                           FROM staging_books b
                           JOIN corpus_structures s ON s.book_id = b.id AND s.approved_version IS NOT NULL
                           WHERE b.status != 'rejected'
                           ORDER BY b.updated_at DESC'''
                    ).fetchall():
                        btypes = json.loads(row['confirmed_types_json'] or '[]')
                        if canonical_id in btypes:
                            books.append({'id': row['id'], 'title': row['title'], 'version': row['approved_version']})

                if 'craft_fingerprints' in tables:
                    for row in conn.execute(
                        "SELECT id, domain, title, base_id, type_tags_json, body_json FROM craft_fingerprints WHERE status='approved' ORDER BY updated_at DESC"
                    ).fetchall():
                        ftags = json.loads(row['type_tags_json'] or '[]')
                        if _matches_type(ftags):
                            body = json.loads(row['body_json'] or '{}')
                            fingerprints.append({
                                'id': row['id'], 'domain': row['domain'], 'title': row['title'],
                                'base_id': row['base_id'],
                                'techniques_count': len(body.get('techniques') or ()),
                            })
                            for tech in (body.get('techniques') or ())[:3]:
                                txt = str(tech).strip()[:200]
                                if txt and txt not in suggested_features:
                                    suggested_features.append(txt)
                            for guard in (body.get('drift_guards') or ())[:2]:
                                txt = str(guard).strip()[:200]
                                if txt and txt not in suggested_excludes:
                                    suggested_excludes.append(txt)
                            for bad in (body.get('do_not_copy') or ())[:2]:
                                txt = str(bad).strip()[:200]
                                if txt and txt not in suggested_counterexamples:
                                    suggested_counterexamples.append(txt)

                if 'voice_fingerprints' in tables:
                    seen_fp_ids = {f['id'] for f in fingerprints}
                    for row in conn.execute(
                        "SELECT id, title, base_voice_id, type_tags_json, body_json FROM voice_fingerprints WHERE status='approved' ORDER BY updated_at DESC"
                    ).fetchall():
                        if row['id'] in seen_fp_ids:
                            continue
                        ftags = json.loads(row['type_tags_json'] or '[]')
                        if _matches_type(ftags):
                            body = json.loads(row['body_json'] or '{}')
                            fingerprints.append({
                                'id': row['id'], 'domain': 'voice', 'title': row['title'],
                                'base_id': row['base_voice_id'],
                                'techniques_count': len(body.get('techniques') or ()),
                            })
                            for tech in (body.get('techniques') or ())[:2]:
                                txt = str(tech).strip()[:200]
                                if txt and txt not in suggested_features:
                                    suggested_features.append(txt)
                            for guard in (body.get('drift_guards') or ())[:2]:
                                txt = str(guard).strip()[:200]
                                if txt and txt not in suggested_excludes:
                                    suggested_excludes.append(txt)
                            for bad in (body.get('do_not_copy') or ())[:2]:
                                txt = str(bad).strip()[:200]
                                if txt and txt not in suggested_counterexamples:
                                    suggested_counterexamples.append(txt)

                if 'type_concept_knowledge' in tables:
                    from nw.studio.type_concepts import get_type_concepts
                    ck = get_type_concepts(conn, canonical_id)
                    if ck.get('has_concepts'):
                        for item in (ck.get('public_canon_reusables') or ())[:3]:
                            if item not in suggested_includes:
                                suggested_includes.append(item[:200])
                        for item in (ck.get('item_mechanics') or ())[:4]:
                            if item not in suggested_includes:
                                suggested_includes.append(item[:200])
                        for item in (*(ck.get('power_factions') or ()), *(ck.get('role_archetypes') or ()))[:4]:
                            if item not in suggested_features:
                                suggested_features.append(item[:200])
                        for item in (ck.get('anti_drift_cues') or ())[:3]:
                            if item not in suggested_excludes:
                                suggested_excludes.append(item[:200])

                if 'verified_corpus_excerpts' in tables:
                    for row in conn.execute(
                        "SELECT type_tags_json FROM verified_corpus_excerpts WHERE status IN ('verified', 'approved')"
                    ).fetchall():
                        etags = json.loads(row['type_tags_json'] or '[]')
                        if _matches_type(etags):
                            excerpt_count += 1

                if {'book_deconstruct_artifacts', 'staging_books'} <= tables:
                    for row in conn.execute(
                        '''SELECT a.emotion_modules_json, a.rhythm_registry_json, b.confirmed_types_json
                           FROM book_deconstruct_artifacts a
                           JOIN staging_books b ON b.id = a.book_id
                           WHERE b.status != 'rejected'
                           ORDER BY a.updated_at DESC'''
                    ).fetchall():
                        btypes = json.loads(row['confirmed_types_json'] or '[]')
                        if _matches_type(btypes):
                            for em in json.loads(row['emotion_modules_json'] or '[]')[:4]:
                                if isinstance(em, dict) and em.get('name'):
                                    deconstruct_modules.append({
                                        'id': em.get('id', ''), 'name': em['name'],
                                        'reader_want': str(em.get('reader_want') or '')[:120],
                                    })
                                    ex = f"情绪模块「{em['name']}」：{str(em.get('reader_want') or '')[:100]}"
                                    if ex not in suggested_examples:
                                        suggested_examples.append(ex)
                                    raw_fails: list[Any] = []
                                    for fkey in ('failure_conditions', 'do_not_copy'):
                                        fval = em.get(fkey)
                                        if isinstance(fval, str) and fval.strip():
                                            raw_fails.append(fval)
                                        elif isinstance(fval, (list, tuple)):
                                            raw_fails.extend(fval)
                                    for fail_item in raw_fails[:2]:
                                        ftxt = str(fail_item).strip()[:180]
                                        if ftxt:
                                            ce = f"情绪模块「{em['name']}」失效反例：{ftxt}"
                                            if ce not in suggested_counterexamples:
                                                suggested_counterexamples.append(ce)
                            rhythm = json.loads(row['rhythm_registry_json'] or '{}')
                            xy = rhythm.get('xingyue_evidence') if isinstance(rhythm.get('xingyue_evidence'), dict) else {}
                            if xy.get('info_flows'):
                                for fl in xy['info_flows'][:2]:
                                    if isinstance(fl, dict) and fl.get('transfer_event'):
                                        ex = f"信息传递：{str(fl['transfer_event'])[:120]}"
                                        if ex not in suggested_examples:
                                            suggested_examples.append(ex)

            reader = MethodReader(self.workspace)
            craft_highlights: list[str] = []
            technique_count = 0
            if reader.db_path.is_file():
                for mrow in reader.current_methods():
                    body = mrow['body']
                    mtags = body.get('type_tags') or []
                    if not _matches_type(mtags):
                        continue
                    stages = sorted({o['stage'] for o in body.get('outputs', ()) if o.get('stage') in ORDER})
                    ready_step_ids.update(stages)
                    methods.append({
                        'id': mrow['id'], 'version': mrow['version'], 'title': body['title'],
                        'tasks': list(body.get('tasks') or ()), 'stages': stages,
                    })
                    ops_preview = ' '.join(op.get('instruction', '')[:120] for op in (body.get('operations') or ())[:1] if isinstance(op, dict)).strip()
                    if ops_preview and len(craft_highlights) < 8:
                        hl = f"「{body['title']}」：{ops_preview}"
                        if hl not in craft_highlights:
                            craft_highlights.append(hl)
                    for app_item in (body.get('applicability') or ())[:2]:
                        txt = str(app_item).strip()[:180]
                        if txt and txt not in suggested_includes:
                            suggested_includes.append(txt)
                    for non_item in (body.get('non_applicability') or ())[:2]:
                        txt = str(non_item).strip()[:180]
                        if txt and txt not in suggested_excludes:
                            suggested_excludes.append(txt)
                    m_ex = f"拆解方法「{body['title']}」"
                    if m_ex not in suggested_examples:
                        suggested_examples.append(m_ex)
                # Also aggregate 4D craft_technique_cards bound to this type (diverse across dimensions!)
                technique_items: list[dict[str, Any]] = []
                atlas_items: list[dict[str, Any]] = []
                attitude_items: list[dict[str, Any]] = []
                expression_items: list[dict[str, Any]] = []
                try:
                    from nw.studio.corpus_audit import list_craft_technique_cards
                    with self.connect() as conn_t:
                        all_non_seed = [
                            r for r in conn_t.execute(
                                "SELECT genre_tags_json FROM craft_technique_cards WHERE status='approved' AND source_kind!='builtin_genre_seed'"
                            ).fetchall()
                            if _matches_type(json.loads(r['genre_tags_json'] or '[]'))
                        ]
                        type_techs = (
                            [
                                tc for tc in list_craft_technique_cards(
                                    conn_t, genre_ids=[canonical_id], status='approved', limit=16,
                                    include_universal=False, diverse=True,
                                )
                                if _matches_type(tc.get('genre_tags') or [])
                            ]
                            if is_subgenre else
                            list_craft_technique_cards(
                                conn_t, genre_ids=[canonical_id], status='approved', limit=16,
                                include_universal=False, diverse=True,
                            )
                        )
                    technique_count = max(len(all_non_seed), len([t for t in type_techs if t.get('source_kind') != 'builtin_genre_seed']))
                    for tc in type_techs:
                        ready_step_ids.update(s for s in (tc.get('target_steps') or ()) if s in ORDER)
                        is_real_craft = tc.get('source_kind') not in ('builtin_genre_seed', 'verified_excerpt') and tc.get('usage_mode') != 'verified_excerpt'
                        if is_real_craft and len(technique_items) < 12:
                            technique_items.append({
                                'id': tc['id'],
                                'title': tc['title'],
                                'dimension': tc.get('craft_dimension_name') or tc.get('craft_dimension') or '',
                                'source_kind': tc.get('source_kind') or '',
                                'pattern_text': str(tc.get('pattern_text') or '')[:140],
                            })
                        if is_real_craft:
                            hl = f"[{tc.get('craft_dimension_name', '')}] {tc['title']}：{str(tc.get('pattern_text') or '')[:120]}"
                            if len(craft_highlights) < 12 and hl not in craft_highlights:
                                craft_highlights.append(hl)
                        if len(suggested_features) < 16:
                            feat = f"{tc['title']}：{str(tc.get('pattern_text') or '')[:140]}"
                            if feat not in suggested_features:
                                suggested_features.append(feat)
                except Exception:
                    pass

                # Also fold verified reverse-warehouse & targeted-decomp Atlas / Attitude / Expression cards into type_kb!
                try:
                    with self.connect() as conn_r:
                        rtables = {r[0] for r in conn_r.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                        if 'character_atlas_entries' in rtables:
                            for row in conn_r.execute(
                                "SELECT id, title, role_function, leverage_root, shift_trigger_and_action, genre_tags_json FROM character_atlas_entries "
                                "WHERE status='approved' AND source_kind IN ('reverse_verified_fix', 'reverse_probe', 'targeted_decomp') "
                                "ORDER BY updated_at DESC LIMIT 60"
                            ).fetchall():
                                gts = json.loads(row['genre_tags_json'] or '[]')
                                if _matches_type(gts):
                                    atlas_items.append({
                                        'id': row['id'],
                                        'title': row['title'],
                                        'role_function': row['role_function'] or '',
                                        'leverage_root': str(row['leverage_root'] or '')[:90],
                                    })
                                    feat = f"人物原型「{row['title']}」：依仗={str(row['leverage_root'] or '')[:70]}；反转={str(row['shift_trigger_and_action'] or '')[:70]}"
                                    if len(suggested_features) < 24 and feat not in suggested_features:
                                        suggested_features.append(feat)
                                    hl = f"[人物原型] {row['title']}：{str(row['leverage_root'] or '')[:90]}"
                                    if len(craft_highlights) < 16 and hl not in craft_highlights:
                                        craft_highlights.append(hl)
                                    ready_step_ids.add('story_cards')
                        if 'attitude_expression_cards' in rtables:
                            for row in conn_r.execute(
                                "SELECT id, name, lineage, dialogue_channel, action_channel, genre_tags_json FROM attitude_expression_cards "
                                "WHERE status='approved' AND source_kind IN ('reverse_verified_fix', 'reverse_probe', 'targeted_decomp') "
                                "ORDER BY updated_at DESC LIMIT 60"
                            ).fetchall():
                                gts = json.loads(row['genre_tags_json'] or '[]')
                                if _matches_type(gts):
                                    attitude_items.append({
                                        'id': row['id'],
                                        'name': row['name'],
                                        'lineage': row['lineage'] or '',
                                        'dialogue_channel': str(row['dialogue_channel'] or '')[:90],
                                    })
                                    ex = f"态度表达「{row['name']}」：{str(row['dialogue_channel'] or '')[:70]}｜动作：{str(row['action_channel'] or '')[:70]}"
                                    if len(suggested_examples) < 24 and ex not in suggested_examples:
                                        suggested_examples.append(ex)
                                    hl = f"[角色态度] {row['name']}：{str(row['dialogue_channel'] or '')[:90]}"
                                    if len(craft_highlights) < 16 and hl not in craft_highlights:
                                        craft_highlights.append(hl)
                                    ready_step_ids.add('draft_chapter')
                        if 'expression_craft_cards' in rtables:
                            for row in conn_r.execute(
                                "SELECT id, title, category, after_craft, why_better, genre_tags_json FROM expression_craft_cards "
                                "WHERE status='approved' AND source_kind IN ('reverse_verified_fix', 'reverse_probe', 'targeted_decomp') "
                                "ORDER BY updated_at DESC LIMIT 60"
                            ).fetchall():
                                gts = json.loads(row['genre_tags_json'] or '[]')
                                if _matches_type(gts):
                                    expression_items.append({
                                        'id': row['id'],
                                        'title': row['title'],
                                        'category': row['category'] or '',
                                        'after_craft': str(row['after_craft'] or '')[:110],
                                    })
                                    ex = f"灵动用词「{row['title']}」：{str(row['after_craft'] or '')[:110]}"
                                    if len(suggested_examples) < 24 and ex not in suggested_examples:
                                        suggested_examples.append(ex)
                                    hl = f"[灵动用词] {row['title']}：{str(row['after_craft'] or '')[:90]}"
                                    if len(craft_highlights) < 16 and hl not in craft_highlights:
                                        craft_highlights.append(hl)
                                    ready_step_ids.add('draft_chapter')
                except Exception:
                    pass
        except Exception:
            technique_items = []
            atlas_items = []
            attitude_items = []
            expression_items = []

        atlas_count = len(atlas_items)
        attitude_count = len(attitude_items)
        expression_count = len(expression_items)
        card_count = atlas_count + attitude_count + expression_count
        has_any = bool(
            books or methods or technique_count or fingerprints or excerpt_count or deconstruct_modules
            or card_count or suggested_includes or suggested_features or suggested_excludes
        )
        return {
            'type_id': canonical_id,
            'has_bound_materials': has_any,
            'book_count': len(books),
            'method_count': len(methods),
            'technique_count': technique_count,
            'fingerprint_count': len(fingerprints),
            'excerpt_count': excerpt_count,
            'module_count': len(deconstruct_modules),
            'atlas_count': atlas_count,
            'attitude_count': attitude_count,
            'expression_count': expression_count,
            'card_count': card_count,
            'ready_steps': len(ready_step_ids),
            'total_steps': len(ORDER),
            'books': books[:10],
            'methods': methods[:24],
            'techniques': technique_items[:12],
            'atlas_cards': atlas_items[:8],
            'attitude_cards': attitude_items[:8],
            'expression_cards': expression_items[:8],
            'fingerprints': fingerprints[:8],
            'modules': deconstruct_modules[:12],
            'craft_highlights': craft_highlights[:14],
            'distilled': {
                'includes': suggested_includes[:24],
                'features': suggested_features[:24],
                'excludes': suggested_excludes[:24],
                'examples': suggested_examples[:24],
                'counterexamples': suggested_counterexamples[:24],
            },
        }

    def sync_corpus_to_type_kb(self, type_ids: list[str] | tuple[str, ...]) -> list[dict]:
        """Merge plot-free distilled corpus bindings into `type_kb` for each specified main `GENRE_*` option
        without overwriting manual edits. Never creates/pollutes legacy `SUB_*` rows (those live under exact combos)."""
        updated: list[dict] = []
        mapping = catalog.type_map()
        valid: list[str] = []
        for raw in type_ids:
            if not isinstance(raw, str):
                continue
            ident = raw.strip().removeprefix('genre.')
            if ident not in mapping:
                continue
            parent = mapping[ident].get('parent_id')
            # Strictly map legacy SUB_* up to its parent GENRE_* only — never write SUB_* rows into type_kb!
            target = parent if (parent and ident.startswith('SUB_')) else ident
            if target and target in mapping and target.startswith('GENRE_') and target not in valid:
                valid.append(target)
        for tid in valid:
            bound = self.type_corpus_bindings(tid)
            dist = bound.get('distilled') or {}
            if not any(dist.get(k) for k in ('includes', 'features', 'excludes', 'examples', 'counterexamples')):
                continue
            for _attempt in range(2):
                current = self.get_type(tid)
                merged_body: dict = {'version': current['version'], 'definition': current['definition']}
                changed = False
                for field in ('includes', 'excludes', 'features', 'examples', 'counterexamples'):
                    existing_list = list(current.get(field) or ())
                    additions = [item for item in (dist.get(field) or ()) if item and item not in existing_list]
                    combined = (existing_list + additions)[:100]
                    if combined != existing_list:
                        changed = True
                    merged_body[field] = combined
                if not changed:
                    break
                try:
                    saved = self.save_type(tid, merged_body)
                    updated.append({'type_id': tid, 'name': saved['name'], 'version': saved['version']})
                    break
                except ValueError as exc:
                    if '类型知识已更新' in str(exc) and _attempt == 0:
                        continue
                    raise
        return updated

    def save_type(self, ident: str, body: dict) -> dict:
        current = self.get_type(ident)
        definition = body.get('definition', current['definition'])
        if not isinstance(definition, str) or len(definition) > 10000:
            raise ValueError('类型定义须为不超过 10000 字的文本')
        fields = {}
        for name in ('includes', 'excludes', 'features', 'examples', 'counterexamples'):
            value = body.get(name, current[name])
            if isinstance(value, str):
                value = [part.strip() for part in value.splitlines() if part.strip()]
            if not isinstance(value, list) or len(value) > 100 or any(not isinstance(v, str) or len(v) > 1000 for v in value):
                raise ValueError(f'{name} 必须是最多 100 条短文本的列表')
            fields[name] = list(dict.fromkeys(v.strip() for v in value if v.strip()))
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT version FROM type_kb WHERE type_id=?', (ident,)).fetchone()
            version = row['version'] if row else 0
            if body.get('version', current['version']) != version:
                raise ValueError('类型知识已更新，请刷新后再保存')
            conn.execute('INSERT INTO type_kb VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(type_id) DO UPDATE SET '
                         'definition=excluded.definition,includes=excluded.includes,excludes=excluded.excludes,'
                         'features_json=excluded.features_json,examples_json=excluded.examples_json,'
                         'counterexamples_json=excluded.counterexamples_json,version=excluded.version,updated_at=excluded.updated_at',
                         (ident, definition.strip(), encode(fields['includes']), encode(fields['excludes']),
                          encode(fields['features']), encode(fields['examples']), encode(fields['counterexamples']),
                          version + 1, timestamp()))
            if isinstance(body.get('concept_knowledge'), dict):
                from nw.studio.type_concepts import save_type_concepts
                save_type_concepts(conn, ident, body['concept_knowledge'], merge=False)
        return self.get_type(ident)

    def _open_gaps(self) -> list[dict]:
        if self.ledger_path is None or not self.ledger_path.is_file():
            return []
        rows = []
        for line in self.ledger_path.read_text(encoding='utf-8').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('status') == 'open' and re.search(r'missing|truncat|缺义|截断|缺失', encode(row)):
                rows.append(row)
        return rows

    def _create_upgrades(self, book_id: str) -> None:
        rows = [r for r in self._approved_items() if r['book_id'] == book_id]
        options = catalog.option_map()
        gaps = self._open_gaps()
        with self.connect() as conn:
            for item in rows:
                option = options[item['option_key']]
                ref = option.get('source_ref', {})
                target = f'{ref.get("file", "")}#{ref.get("section", ref.get("original_line", ""))}'
                matching = [g for g in gaps if option['name'] in encode(g.get('source_locator', {}))]
                if matching:
                    kind = 'fill'
                    reason = '对应开放缺口 ' + ', '.join(str(g.get('issue_id', '')) for g in matching[:3]) + '；按台账关联初筛，候选待人工语义核对'
                elif option.get('description'):
                    kind = 'enhance'
                    reason = '同一选项已有定义；按同选项关联初筛，候选待人工语义核对，尚未判定是否同义增强'
                else:
                    kind = 'new'
                    reason = '当前选项没有可用定义，提议新增独立用法；候选待人工语义核对，不宣称已修复原件'
                conn.execute('INSERT OR IGNORE INTO upgrade_candidates VALUES(?,?,?,?,?,?,?,?)',
                             (uuid4().hex, item['id'], target, kind, 'pending', reason, timestamp(), None))

    def upgrades(self, status: str = '') -> dict:
        if status and status not in ('pending', 'approved', 'rejected'):
            raise ValueError('升级候选状态无效')
        with self.connect() as conn:
            rows = conn.execute('SELECT u.*,d.usage_text,d.option_key,d.slot,d.evidence_json,b.title AS book_title,'
                                'b.status AS book_status FROM upgrade_candidates u JOIN decomp_items d ON d.id=u.decomp_item_id '
                                'JOIN staging_books b ON b.id=d.book_id WHERE (?="" OR u.status=?) ORDER BY u.created_at DESC',
                                (status, status)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item['evidence'] = json.loads(item.pop('evidence_json'))
            item['available'] = item['book_status'] == 'archived'
            result.append(item)
        return {'upgrades': result, 'scope': 'legacy_decomp_items'}

    def review_upgrade(self, ident: str, body: dict) -> dict:
        decision = body.get('decision')
        if decision not in ('approve', 'reject'):
            raise ValueError('升级决定必须为 approve 或 reject')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            candidate = conn.execute('SELECT * FROM upgrade_candidates WHERE id=?', (ident,)).fetchone()
            if not candidate:
                raise FileNotFoundError('升级候选不存在')
            if candidate['status'] != 'pending':
                raise ValueError('该升级候选已处理')
            source = conn.execute('SELECT d.*,b.status AS book_status FROM decomp_items d JOIN staging_books b ON b.id=d.book_id '
                                  'WHERE d.id=?', (candidate['decomp_item_id'],)).fetchone()
            if decision == 'approve' and (source['status'] != 'approved' or source['book_status'] != 'archived'):
                raise ValueError('只有已入库、已批准的拆解可以升级')
            now = timestamp()
            conn.execute('UPDATE upgrade_candidates SET status=?,decided_at=? WHERE id=?',
                         ('approved' if decision == 'approve' else 'rejected', now, ident))
            if decision == 'approve':
                item = self._item(source)
                snapshot = {k: item[k] for k in ('id', 'book_id', 'slot', 'option_key', 'stages', 'usage_text', 'evidence', 'status', 'type_tags')}
                snapshot.update(target_source_key=candidate['target_source_key'], kind=candidate['kind'])
                conn.execute('INSERT INTO upgrade_versions(candidate_id,snapshot_json,created_at) VALUES(?,?,?)',
                             (ident, encode(snapshot), now))
        return next(r for r in self.upgrades()['upgrades'] if r['id'] == ident)

    def approved_upgrades(self, types: list[str] | None = None) -> dict:
        """Snapshot valid upgrades only. Existing books keep their frozen version."""
        with self.connect() as conn:
            rows = conn.execute("SELECT v.* FROM upgrade_versions v JOIN upgrade_candidates u ON u.id=v.candidate_id "
                                "JOIN decomp_items d ON d.id=u.decomp_item_id JOIN staging_books b ON b.id=d.book_id "
                                "WHERE u.status='approved' AND d.status='approved' AND b.status='archived' ORDER BY v.version").fetchall()
            version = conn.execute('SELECT COALESCE(MAX(version),0) FROM upgrade_versions').fetchone()[0]
        all_items = [{**json.loads(row['snapshot_json']), 'version': row['version']} for row in rows]
        items = all_items
        if types is not None:
            selected = catalog.canonical_types(types)
            primary = selected[0] if selected else None
            items = [item for item in items if primary and primary in item['type_tags']]
        # An upgrade collection is a source layer, not an unlimited prompt appendix.
        selected_items = []
        per_option: dict[str, set[str]] = {}
        for item in reversed(items):
            books = per_option.setdefault(item['option_key'], set())
            if len(books) >= 3 or item['book_id'] in books:
                continue
            books.add(item['book_id'])
            evidence = item['evidence']
            quote = evidence['quote'][:400]
            selected_items.append({**item, 'usage_text': item['usage_text'][:2000],
                                   'evidence': {**evidence, 'quote': quote, 'end': evidence['start'] + len(quote)}})
            if len(selected_items) >= 64:
                break
        return {'version': version, 'items': selected_items, 'scope': 'legacy_decomp_items',
                'index': [{'id': item['id'], 'version': item['version'], 'slot': item['slot'],
                           'option_key': item['option_key'], 'type_tags': item['type_tags']} for item in all_items],
                'available_count': len(all_items), 'applicable_count': len(items),
                'selection_policy': 'same_primary_type; latest; max_3_books_per_option; max_64_items'}

    upgrade_snapshot = approved_upgrades
