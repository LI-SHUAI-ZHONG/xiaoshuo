"""HTTP translation for the production client, keeping the original API compatible."""
from contextlib import nullcontext
import json
from dataclasses import asdict
from typing import Any
from urllib.parse import quote
from nw.studio import catalog, method_routes, corpus_routes


def first(query: dict, key: str, default: str = '') -> str:
    return query.get(key, [default])[0]


class ProductionRoutes:
    def __init__(self, production: Any, library: Any, *, data_lock: Any = None) -> None:
        self.production, self.library, self.data_lock = production, library, data_lock

    def get(self, handler: Any, segs: list[str], query: dict) -> bool:
        lib, app = self.library, self.production
        data = corpus_routes.get(lib, segs, query)
        if data is None:
            data = method_routes.get(lib, segs, query)
        if data is not None:
            handler._send_json(200, data)
            return True
        if segs == ['genres']:
            data = {**lib.genres(), 'selection_limits': catalog.wizard_selection_limits(),
                    'book_design_output_default': app.BOOK_DESIGN_OUTPUT_DEFAULT,
                    'default_budget': asdict(app.budget())}
        elif segs == ['combos', 'taxonomy']:
            data = lib.combo_taxonomy()
        elif segs == ['combos']:
            inc_cat = first(query, 'include_catalog').strip().lower() in ('1', 'true', 'yes')
            data = lib.list_combos(channel=first(query, 'channel'), include_catalog=inc_cat)
        elif len(segs) == 2 and segs[0] == 'combos':
            data = lib.get_combo(segs[1])
        elif len(segs) == 3 and segs[0] == 'combos' and segs[2] == 'playbook':
            data = lib.get_combo_playbook(segs[1])
        elif segs == ['kb', 'review-queue']:
            from nw.studio.review_queue import review_queue
            data = review_queue(lib)
        elif segs == ['recommend']:
            data = lib.recommend(first(query, 'slot', 'genre'), first(query, 'types').split(',') if first(query, 'types') else [])
        elif segs == ['recommendations', 'length']:
            data = lib.recommend_length(first(query, 'types').split(',') if first(query, 'types') else [])
        elif segs == ['recommendations', 'cast']:
            from nw.studio.cast_samples import genre_cast_samples
            data = genre_cast_samples(lib, first(query, 'types').split(',') if first(query, 'types') else [])
        elif segs == ['options']:
            types = [t for t in first(query, 'types').split(',') if t]
            data = lib.options(first(query, 'slot', 'world'), first(query, 'parent'), types=types or None)
        elif segs == ['wizard', 'setup-profile']:
            from nw.studio.wizard_setup import setup_profile_for_types
            types = [t for t in first(query, 'types').split(',') if t]
            tw_raw = first(query, 'target_words')
            tw_val = int(tw_raw) if tw_raw.isdigit() else None
            combo_id = first(query, 'combo_id').strip() or None
            data = setup_profile_for_types(types or None, library=lib, target_words=tw_val, combo_id=combo_id)
        elif segs == ['wizard', 'preferences']:
            data = app.wizard_preferences()
        elif segs == ['novel-cache']:
            data = app.novel_cache()
        elif segs == ['novels']:
            data = app.list(first(query, 'status'))
        elif len(segs) >= 2 and segs[0] == 'novels':
            ident = segs[1]
            if len(segs) == 2:
                data = app.detail(ident)
            elif len(segs) == 3:
                action = segs[2]
                if action == 'methods':
                    data = app.method_usage(ident)
                elif action == 'progress':
                    data = app.progress(ident)
                elif action == 'branches':
                    data = app.branch_status(ident)
                elif action == 'gates':
                    data = app.gates(ident)
                elif action == 'timeline':
                    data = app.timeline(ident)
                elif action == 'quality':
                    data = app.quality(ident, first(query, 'scene'))
                elif action == 'voice-spec':
                    data = app.voice_spec(ident)
                elif action == 'craft-specs':
                    data = app.craft_specs(ident)
                elif action == 'style-reference':
                    data = app.style_reference(ident)
                elif action == 'cold-reads':
                    data = app.cold_reads(ident, first(query, 'scene'))
                elif action == 'serial-health':
                    data = app.serial_health(ident)
                elif action == 'overrides':
                    data = app.overrides(ident, first(query, 'scene'), first(query, 'status', 'active'))
                elif action == 'craft-evolution':
                    data = app.craft_evolution(ident, first(query, 'scene'))
                elif action == 'doctor':
                    data = app.doctor(ident, repair_cache=first(query, 'repair_cache') in ('1', 'true'))
                elif action == 'briefing':
                    data = app.scene_briefing(ident, first(query, 'scene'))
                elif action == 'forecasts':
                    data = app.forecasts(ident)
                elif action == 'deslop':
                    data = app.analyze_deslop(ident, first(query, 'scene'), first(query, 'draft'))
                elif action == 'manuscript-imports':
                    data = app.manuscript_imports(ident)
                elif action == 'author-memory':
                    data = app.author_memory(ident, first(query, 'stage'))
                elif action == 'publish-preflight':
                    data = app.publish_preflight(ident, {
                        'platform': first(query, 'platform', 'fanqie'),
                        'quote_mode': first(query, 'quote_mode', 'keep'),
                    })
                elif action == 'book-audit':
                    mw = first(query, 'min_words')
                    data = app.book_audit(ident, min_words=(int(mw) if mw.isdigit() else 1800))
                elif action == 'fact-ledger':
                    data = app.fact_ledger(ident, category=first(query, 'category'), status=first(query, 'status'))
                elif action == 'calibration-anchor':
                    data = app.calibration_anchor(ident)
                elif action == 'continuation':
                    data = app.continuation(ident)
                elif action == 'finish-check':
                    data = app.finish_check(ident)
                elif action == 'export':
                    text, filename = app.export(ident, first(query, 'fmt', 'txt'), first(query, 'scope', 'book'))
                    raw = text.encode('utf-8')
                    handler.send_response(200)
                    handler.send_header('Content-Type', 'text/plain; charset=utf-8')
                    handler.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{quote(filename)}")
                    handler.send_header('Content-Length', str(len(raw)))
                    handler.end_headers()
                    handler.wfile.write(raw)
                    return True
                elif action == 'events':
                    self.events(handler, ident)
                    return True
        elif segs == ['staging']:
            data = lib.list_staging(first(query, 'status'))
        elif segs == ['staging', 'storage']:
            data = lib.staging_storage_status()
        elif len(segs) == 2 and segs[0] == 'staging':
            data = lib.get_staging(segs[1], include_text=first(query, 'include_text') != '0')
        elif len(segs) == 3 and segs[0] == 'staging' and segs[2] == 'anatomy':
            data = lib.get_book_anatomy(segs[1], existing_only=first(query, 'existing_only') == '1')
        elif len(segs) == 3 and segs[0] == 'staging' and segs[2] == 'breakdown':
            data = lib.book_deconstruct_breakdown(segs[1])
        elif len(segs) == 3 and segs[0] == 'staging' and segs[2] == 'detect-combo':
            data = lib.detect_staging_book_combo(segs[1])
        elif segs == ['radar']:
            data = lib.radar_overview(platform=first(query, 'platform'))
        elif segs == ['radar', 'search']:
            data = lib.radar_search_catalog({
                'query': first(query, 'q') or first(query, 'query'),
                'source': first(query, 'source', 'all'),
                'genre': first(query, 'genre'),
                'status': first(query, 'status'),
                'full_only': first(query, 'full_only'),
                'min_words': first(query, 'min_words'),
                'max_words': first(query, 'max_words'),
                'sort': first(query, 'sort', 'click'),
                'page': first(query, 'page', '1'),
                'page_size': first(query, 'page_size', '30'),
            })
        elif segs == ['radar', 'settings']:
            data = lib.get_radar_settings()
        elif segs == ['reverse-hub']:
            data = lib.reverse_hub_state()
        elif segs == ['auto-pipeline', 'status']:
            data = lib.auto_pipeline_status()
        elif segs == ['background-tasks']:
            data = lib.background_tasks_overview(app)
        elif len(segs) == 2 and segs[0] == 'background-tasks':
            data = lib.bg_tasks.get(segs[1])
        elif segs == ['radar', 'playbooks']:
            types = [t for t in first(query, 'types').split(',') if t]
            data = lib.radar_playbooks(
                scale=first(query, 'scale', 'long'),
                experience=first(query, 'experience', 'beginner'),
                types=types or None,
            )
        elif len(segs) == 3 and segs[:2] == ['radar', 'snapshots']:
            data = lib.radar_snapshot_detail(segs[2])
        elif len(segs) == 3 and segs[:2] == ['kb', 'types']:
            data = lib.get_type(segs[2])
        elif segs == ['kb', 'items']:
            data = lib.items(first(query, 'slot'), first(query, 'types').split(',') if first(query, 'types') else [])
        elif segs == ['kb', 'upgrades']:
            data = lib.upgrades(first(query, 'status'))
        elif segs == ['kb', 'voice-fingerprints']:
            from nw.voice_specs import VOICE_KNOBS, recommend_voice_bases
            types = [t for t in first(query, 'types').split(',') if t]
            data = {
                'fingerprints': lib.voice_fingerprints(
                    types=types or None,
                    status=first(query, 'status', 'approved'),
                    include_incompatible=first(query, 'all') in ('1', 'true'),
                ),
                'voice_bases': recommend_voice_bases(types or None),
                'knobs': VOICE_KNOBS,
            }
        elif segs == ['kb', 'craft-fingerprints']:
            from nw.craft_specs import recommend_all_craft_setup
            types = [t for t in first(query, 'types').split(',') if t]
            dom = first(query, 'domain') or None
            tw_raw = first(query, 'target_words')
            tw_val = int(tw_raw) if tw_raw.isdigit() else None
            data = {
                'domain': dom,
                'fingerprints': lib.craft_fingerprints(
                    domain=dom,
                    types=types or None,
                    status=first(query, 'status', 'approved'),
                    include_incompatible=first(query, 'all') in ('1', 'true'),
                ),
                'setup': recommend_all_craft_setup(types or None, target_words=tw_val, library=lib),
            }
        elif segs == ['kb', 'verified-excerpts']:
            types = [t for t in first(query, 'types').split(',') if t]
            data = {
                'excerpts': lib.list_verified_excerpts(
                    types=types or None,
                    combo_id=first(query, 'combo_id') or None,
                    scene_function=first(query, 'scene_function'),
                ),
            }
        elif segs == ['corpus', 'coverage-audit']:
            types = [t for t in first(query, 'types').split(',') if t]
            data = lib.corpus_coverage_audit(types=types or None)
        elif segs == ['corpus', 'techniques']:
            types = [t for t in first(query, 'types').split(',') if t]
            lim_raw = first(query, 'limit')
            data = lib.corpus_list_techniques(
                types=types or None,
                combo_id=first(query, 'combo_id') or None,
                step_id=first(query, 'step') or None,
                craft_dimension=first(query, 'dimension') or None,
                scene_slot=first(query, 'slot') or None,
                usage_mode=first(query, 'usage_mode') or None,
                limit=int(lim_raw) if lim_raw.isdigit() else 80,
            )
        elif segs == ['corpus', 'reverse-probes']:
            lim_raw = first(query, 'limit')
            data = lib.corpus_list_reverse_probes(limit=int(lim_raw) if lim_raw.isdigit() else 30)
        elif len(segs) == 3 and segs[:2] == ['corpus', 'reverse-probes']:
            data = lib.corpus_get_reverse_probe(segs[2])
        elif segs == ['corpus', 'expression-craft']:
            types = [t for t in first(query, 'types').split(',') if t]
            lim_raw = first(query, 'limit')
            data = lib.corpus_list_expression_cards(
                category=first(query, 'category') or None,
                types=types or None,
                combo_id=first(query, 'combo_id') or None,
                persona_tag=first(query, 'persona') or None,
                scene_slot=first(query, 'slot') or None,
                limit=int(lim_raw) if lim_raw.isdigit() else 100,
            )
        elif segs == ['corpus', 'character-atlas']:
            types = [t for t in first(query, 'types').split(',') if t]
            data = lib.corpus_character_atlas(
                role_function=first(query, 'role_function') or None,
                types=types or None,
                combo_id=first(query, 'combo_id') or None,
                lineage=first(query, 'lineage') or None,
            )
        if data is None:
            return False
        handler._send_json(200, data)
        return True

    def post(self, handler: Any, segs: list[str], body: dict) -> bool:
        lib, app = self.library, self.production
        data, status = corpus_routes.post(lib, segs, body), 200
        if data is None:
            data = method_routes.post(lib, segs, body)
        if data is not None:
            handler._send_json(201 if segs == ['kb', 'methods'] else 200, data)
            return True
        if segs == ['novels']:
            data, status = app.create(body), 201
        elif segs == ['novel-cache', 'clear']:
            data = app.clear_novel_cache()
        elif len(segs) >= 3 and segs[0] == 'novels':
            ident, action = segs[1:3]
            if len(segs) == 3:
                if action == 'trash':
                    data = app.trash_novel(ident)
                elif action == 'length':
                    data = app.configure_length(ident, body)
                elif action == 'methods':
                    data = app.configure_methods(ident,body)
                elif action == 'voice-spec':
                    data = app.save_voice_spec(ident, body)
                elif action == 'craft-specs':
                    dom = str(body.get('domain') or '').strip() if isinstance(body, dict) else ''
                    data = app.save_craft_spec(ident, dom, body)
                elif action == 'style-reference':
                    data = app.save_style_reference(ident, body)
                elif action == 'cold-reads':
                    if body.get('background'):
                        task = lib.bg_tasks.submit(
                            kind='novel_cold_read',
                            title='读者冷读评测',
                            route=f'studio/{ident}',
                            dedup_key=f'cold_read:{ident}:{body.get("scene_id") or ""}',
                            fn=lambda _i=ident, _b=dict(body): app.run_cold_read(_i, _b),
                            summary_fn=lambda r: '读者冷读评测完成，可返回制作台查看反馈',
                        )
                        data, status = {'async': True, 'task': task}, 202
                    else:
                        data = app.run_cold_read(ident, body)
                elif action == 'overrides':
                    data = app.record_soft_override(ident, body)
                elif action == 'volume-summaries':
                    data = app.save_volume_summary_record(ident, body)
                elif action == 'forecasts':
                    if body.get('background'):
                        task = lib.bg_tasks.submit(
                            kind='novel_forecast',
                            title='多路剧情推演',
                            route=f'studio/{ident}',
                            dedup_key=f'forecast:{ident}',
                            fn=lambda _i=ident, _b=dict(body): app.create_forecast(_i, _b),
                            summary_fn=lambda r: '多路剧情推演完成，可返回制作台择优采用',
                        )
                        data, status = {'async': True, 'task': task}, 202
                    else:
                        data = app.create_forecast(ident, body)
                elif action == 'deslop':
                    if body.get('background'):
                        task = lib.bg_tasks.submit(
                            kind='novel_deslop',
                            title='去 AI 味精修',
                            route=f'studio/{ident}',
                            dedup_key=f'deslop:{ident}:{body.get("scene_id") or ""}',
                            fn=lambda _i=ident, _b=dict(body): app.run_deslop(_i, _b),
                            summary_fn=lambda r: '去 AI 味精修完成，可返回制作台查看对照',
                        )
                        data, status = {'async': True, 'task': task}, 202
                    else:
                        data = app.run_deslop(ident, body)
                elif action == 'manuscript-imports':
                    data = app.analyze_manuscript_import(ident, body)
                elif action == 'author-memory':
                    data = app.save_author_memory(ident, body)
                elif action == 'style-whitelist':
                    data = app.save_style_whitelist(ident, body)
                elif action == 'publish-preflight':
                    data = app.publish_preflight(ident, body)
                elif action == 'ab-judge':
                    if body.get('background'):
                        task = lib.bg_tasks.submit(
                            kind='novel_ab_judge',
                            title='AB 双稿盲评',
                            route=f'studio/{ident}',
                            dedup_key=f'ab_judge:{ident}:{body.get("scene_id") or ""}',
                            fn=lambda _i=ident, _b=dict(body): app.run_ab_blind_judge(_i, _b),
                            summary_fn=lambda r: 'AB 双稿盲评完成，可返回制作台查看胜出方案',
                        )
                        data, status = {'async': True, 'task': task}, 202
                    else:
                        data = app.run_ab_blind_judge(ident, body)
                elif action == 'fact-ledger':
                    data = app.save_fact_ledger_entry(ident, body)
                elif action == 'calibration-anchor':
                    data = app.save_calibration_anchor(ident, body)
                elif action == 'run':
                    data = app.run(ident, body)
                elif action == 'save-project-card':
                    data = app.save_pending_project_card(ident)
                elif action == 'confirm-project-card':
                    data = app.confirm_project_card(ident, body)
                elif action == 'retry':
                    data = app.run(ident, body, retry=True)
                elif action == 'pause':
                    data = app.pause(ident)
                elif action == 'cancel':
                    data = app.cancel(ident)
                elif action == 'finish':
                    data = app.finish(ident)
            elif len(segs) == 4 and action == 'craft-specs':
                if segs[3] == 'sync-corpus':
                    data = app.sync_craft_specs_from_corpus(ident, body)
                else:
                    data = app.save_craft_spec(ident, segs[3], body)
            elif len(segs) == 4 and action == 'serial-health' and segs[3] == 'telemetry':
                data = app.save_chapter_telemetry(ident, body)
            elif len(segs) == 4 and action == 'craft-evolution':
                evo_actions = {
                    'accept-contrast': app.accept_evolution_contrast,
                    'remove-contrast': app.remove_evolution_contrast,
                    'promote': app.promote_evolution_rule,
                    'pin-baseline': app.pin_evolution_baseline,
                }
                if segs[3] in evo_actions:
                    data = evo_actions[segs[3]](ident, body)
            elif len(segs) == 5 and action == 'overrides' and segs[4] == 'revoke':
                data = app.revoke_soft_override(ident, segs[3])
            elif len(segs) == 5 and action == 'forecasts' and segs[4] == 'select':
                data = app.select_forecast(ident, segs[3], body)
            elif len(segs) == 5 and action == 'manuscript-imports' and segs[4] == 'apply':
                data = app.apply_manuscript_import(ident, segs[3], body)
            elif len(segs) == 5 and action == 'fact-ledger' and segs[4] == 'delete':
                data = app.delete_fact_ledger_entry(ident, segs[3])
            elif len(segs) == 4 and action == 'gates':
                data = app.decide(ident, segs[3], body)
            elif len(segs) == 5 and action == 'gates' and segs[4] == 'refresh':
                data = app.refresh_methods(ident, segs[3], body)
            elif len(segs) == 4 and action == 'branches':
                branch_actions = {'fork': app.fork_branch, 'select': app.select_branch, 'promote': app.promote_branch}
                if segs[3] in branch_actions:
                    data = branch_actions[segs[3]](ident, body)
            elif len(segs) == 5 and action == 'scenes' and segs[4] == 'accept':
                data = app.accept_scene(ident, segs[3], body)
            elif len(segs) == 5 and action == 'chapters' and segs[4] == 'summary':
                data = app.save_chapter_summary(ident, int(segs[3]), body)
            elif len(segs) == 6 and action == 'chapters' and segs[4] == 'reviews':
                data = app.save_chapter_review(ident, int(segs[3]), segs[5], body)
        elif segs == ['staging']:
            data, status = lib.import_book(body, queue_for_decomposition=True), 201
        elif segs == ['staging', 'storage', 'cleanup']:
            data = lib.cleanup_staging_storage(body)
        elif segs == ['staging', 'push-warehouse']:
            data = lib.push_staging_warehouse(
                warehouse=str(body.get('warehouse') or 'all'),
                book_id=str(body.get('book_id') or ''),
            )
        elif len(segs) == 3 and segs[0] == 'staging':
            if segs[2] == 'anatomy':
                if body.get('use_llm'):
                    from dataclasses import replace as _dc_replace
                    from nw.config import make_provider as _make_provider
                    from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
                    cfg, prov = app._runtime()
                    if getattr(cfg, 'timeout', 0) < DECOMPOSE_MIN_TIMEOUT and prov.name != 'fake':
                        cfg = _dc_replace(cfg, timeout=DECOMPOSE_MIN_TIMEOUT)
                        prov = _make_provider(cfg)
                    data = lib.run_book_anatomy(segs[1], body, provider=prov, model=cfg.model, params=dict(cfg.params))
                else:
                    data = lib.run_book_anatomy(segs[1], body)
            elif segs[2] == 'extract-type-concepts':
                if body.get('use_llm'):
                    from dataclasses import replace as _dc_replace
                    from nw.config import make_provider as _make_provider
                    from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
                    cfg, prov = app._runtime()
                    if getattr(cfg, 'timeout', 0) < DECOMPOSE_MIN_TIMEOUT and prov.name != 'fake':
                        cfg = _dc_replace(cfg, timeout=DECOMPOSE_MIN_TIMEOUT)
                        prov = _make_provider(cfg)
                    data = lib.extract_book_type_concepts(segs[1], body, provider=prov, model=cfg.model, params=dict(cfg.params))
                else:
                    data = lib.extract_book_type_concepts(segs[1], body)
            elif segs[2] == 'extract-knowledge':
                def _do_extract(_bid=segs[1], _b=dict(body)):
                    if _b.get('use_llm'):
                        from dataclasses import replace as _dc_replace
                        from nw.config import make_provider as _make_provider
                        from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
                        cfg, prov = app._runtime()
                        if getattr(cfg, 'timeout', 0) < DECOMPOSE_MIN_TIMEOUT and prov.name != 'fake':
                            cfg = _dc_replace(cfg, timeout=DECOMPOSE_MIN_TIMEOUT)
                            prov = _make_provider(cfg)
                        return lib.extract_book_knowledge(_bid, _b, provider=prov, model=cfg.model, params=dict(cfg.params))
                    return lib.extract_book_knowledge(_bid, _b)

                if body.get('background'):
                    b_title = lib._staging_row(segs[1])['title']
                    task = lib.bg_tasks.submit(
                        kind='extract_knowledge',
                        title=f'提取知识《{b_title}》',
                        route='staging',
                        dedup_key=f'extract_knowledge:{segs[1]}',
                        fn=_do_extract,
                        summary_fn=lambda r: f"《{r.get('book_title', b_title)}》知识提取完成：概念 {(r.get('counts') or {}).get('type_concepts', 0)} 条 · 实文 {(r.get('counts') or {}).get('verified_excerpts', 0)} 段",
                    )
                    data, status = {'async': True, 'task': task}, 202
                else:
                    data = _do_extract()
            elif segs[2]=='verify' or (segs[2]=='decompose' and 'items' in body):
                raise ValueError('历史局部条目只读。新分析和复核请打开本书的多层结构拆解。')
            else:
                actions = {
                    'review': lib.review_book,
                    'decompose': lib.decompose_book,
                    'reclassify': lib.reclassify_book,
                    'combo': lib.set_book_combo,
                }
                if segs[2] in actions:
                    data = actions[segs[2]](segs[1], body)
        elif segs == ['combos', 'filter']:
            data = lib.filter_combo_options(body)
        elif len(segs) == 3 and segs[0] == 'combos' and segs[2] == 'playbook':
            data = lib.save_combo_playbook(segs[1], body)
        elif len(segs) == 4 and segs[0] == 'combos' and segs[2] == 'playbook' and segs[3] == 'refresh':
            data = lib.refresh_combo_playbook(segs[1])
        elif len(segs) == 2 and segs[0] == 'radar':
            if segs[1] == 'fetch':
                if body.get('background'):
                    task = lib.bg_tasks.submit(
                        kind='radar_fetch',
                        title='扫榜公开采集',
                        route='radar',
                        dedup_key=f"radar_fetch:{body.get('platform')}:{body.get('rank_type')}",
                        fn=lambda _b=dict(body): lib.radar_fetch_live(_b),
                        summary_fn=lambda r: f"扫榜采集完成：入库 {r.get('entry_count', 0)} 条榜单记录",
                    )
                    data, status = {'async': True, 'task': task}, 202
                else:
                    data = lib.radar_fetch_live(body)
            elif segs[1] == 'import':
                data, status = lib.radar_import_chart(body), 201
            elif segs[1] == 'diff':
                data = lib.radar_diff_snapshots(body)
            elif segs[1] == 'topics':
                if body.get('use_llm'):
                    cfg, prov = app._runtime()
                    data = lib.radar_generate_topics(body, provider=prov, model=cfg.model, params=dict(cfg.params))
                else:
                    data = lib.radar_generate_topics(body)
            elif segs[1] == 'title-workshop':
                if body.get('use_llm'):
                    cfg, prov = app._runtime()
                    data = lib.radar_title_workshop(body, provider=prov, model=cfg.model, params=dict(cfg.params))
                else:
                    data = lib.radar_title_workshop(body)
            elif segs[1] == 'send-to-staging':
                data = lib.radar_send_to_staging(body)
            elif segs[1] == 'search':
                data = lib.radar_search_catalog(body)
            elif segs[1] == 'download-local':
                data = lib.radar_download_to_local(body)
            elif segs[1] == 'batch-send':
                if body.get('background'):
                    tgt = str(body.get('target') or 'decomp')
                    cnt = len(body.get('items') or ())
                    task = lib.bg_tasks.submit(
                        kind='radar_batch_send',
                        title=f"批量送书至{'待反推仓库' if tgt == 'reverse' else '待拆解仓库'}（{cnt}本）",
                        route='reverse' if tgt == 'reverse' else 'staging',
                        dedup_key=f'radar_batch:{tgt}',
                        fn=lambda _b=dict(body): lib.radar_batch_send(_b),
                        summary_fn=lambda r: f"批量送书完成：成功入库 {r.get('imported', 0)} 本 · 本地匹配 {r.get('matched_local', 0)} 本",
                    )
                    data, status = {'async': True, 'task': task}, 202
                else:
                    data = lib.radar_batch_send(body)
            elif segs[1] == 'settings':
                data = lib.save_radar_settings(body)
        elif segs == ['reverse-hub', 'import']:
            data, status = lib.import_book_for_reverse(body), 201
        elif segs == ['reverse-hub', 'enqueue']:
            data = lib.enqueue_book_for_reverse(str(body.get('book_id') or ''), source_note=str(body.get('source_note') or ''))
        elif segs == ['reverse-hub', 'control']:
            data = lib.control_reverse_book(str(body.get('book_id') or ''), str(body.get('action') or 'pause'))
        elif segs == ['reverse-hub', 'run-book']:
            def _do_rev_book(_bid=str(body.get('book_id') or ''), _use_llm=bool(body.get('use_llm', False))):
                if _use_llm:
                    from dataclasses import replace as _dc_replace
                    from nw.config import make_provider as _make_provider
                    from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
                    cfg, prov = app._runtime()
                    if getattr(cfg, 'timeout', 0) < DECOMPOSE_MIN_TIMEOUT and prov.name != 'fake':
                        cfg = _dc_replace(cfg, timeout=DECOMPOSE_MIN_TIMEOUT)
                        prov = _make_provider(cfg)
                    return lib.run_reverse_queue_book(_bid, use_llm=True, provider=prov, model=cfg.model, params=dict(cfg.params))
                return lib.run_reverse_queue_book(_bid, use_llm=False)

            if body.get('background'):
                bid = str(body.get('book_id') or '')
                b_title = lib._staging_row(bid)['title'] if bid else '指定书籍'
                task = lib.bg_tasks.submit(
                    kind='reverse_book',
                    title=f'反推《{b_title}》',
                    route='reverse',
                    dedup_key=f'reverse_book:{bid}',
                    fn=_do_rev_book,
                    summary_fn=lambda r: f"《{r.get('book_title', b_title)}》反推完成：压测 {r.get('excerpts_tested', 0)} 段 · 检出 {r.get('gaps_found', 0)} 项缺口",
                )
                data, status = {'async': True, 'task': task}, 202
            else:
                data = _do_rev_book()
        elif segs == ['reverse-hub', 'optimize']:
            def _do_opt(_rcb=bool(body.get('require_cross_book', True)), _cid=body.get('cluster_id') or None):
                return lib.optimize_reverse_warehouse(require_cross_book=_rcb, cluster_id=_cid)

            if body.get('background'):
                task = lib.bg_tasks.submit(
                    kind='reverse_optimize',
                    title='反推仓库沙盒寻优修复',
                    route='reverse',
                    dedup_key=f"reverse_opt:{body.get('cluster_id') or 'all'}",
                    fn=_do_opt,
                    summary_fn=lambda r: f"沙盒寻优完成：验证最佳方案 {r.get('verified_count', 0)} 项 · 冲突拦截 {r.get('blocked_count', 0)} 项",
                )
                data, status = {'async': True, 'task': task}, 202
            else:
                data = _do_opt()
        elif segs == ['reverse-hub', 'apply-all']:
            data = lib.apply_all_reverse_clusters(
                include_single_book_assets=bool(body.get('include_single_book_assets', False)),
                purge_applied=bool(body.get('purge_applied', True)),
            )
        elif segs == ['reverse-hub', 'purge-applied']:
            data = lib.purge_applied_reverse_clusters()
        elif len(segs) == 4 and segs[:2] == ['reverse-hub', 'clusters']:
            if segs[3] == 'apply':
                data = lib.apply_reverse_cluster_fix(
                    segs[2],
                    purge_after_apply=bool(body.get('purge_after_apply', True)),
                )
            elif segs[3] == 'rollback':
                data = lib.rollback_reverse_cluster_fix(segs[2])
        elif len(segs) == 2 and segs[0] == 'auto-pipeline':
            if segs[1] == 'decompose':
                data = lib.start_auto_decompose(fast_12=bool(body.get('fast_12', False)))
            elif segs[1] == 'update-materials':
                data = lib.start_auto_update_materials(use_llm=bool(body.get('use_llm', False)))
            elif segs[1] == 'reverse':
                use_llm = bool(body.get('use_llm', False))
                if use_llm:
                    from dataclasses import replace as _dc_replace
                    from nw.config import make_provider as _make_provider
                    from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
                    cfg, prov = app._runtime()
                    if getattr(cfg, 'timeout', 0) < DECOMPOSE_MIN_TIMEOUT and prov.name != 'fake':
                        cfg = _dc_replace(cfg, timeout=DECOMPOSE_MIN_TIMEOUT)
                        prov = _make_provider(cfg)
                    data = lib.start_auto_reverse(use_llm=True, provider=prov, model=cfg.model, params=dict(cfg.params))
                else:
                    data = lib.start_auto_reverse(use_llm=False)
            elif segs[1] == 'stop':
                data = lib.stop_auto_pipeline(str(body.get('name') or ''))
        elif len(segs) == 3 and segs[:2] == ['kb', 'types']:
            if segs[2] == 'seed-all-35':
                data = lib.seed_all_main_genres()
            else:
                data = lib.save_type(segs[2], body)
        elif len(segs) == 4 and segs[:2] == ['kb', 'types'] and segs[3] == 'sync-corpus':
            synced = lib.sync_corpus_to_type_kb([segs[2]])
            data = {'type': lib.get_type(segs[2]), 'synced': synced}
        elif len(segs) == 3 and segs[:2] == ['kb', 'upgrades']:
            raise ValueError('历史升级记录只读。新方法请从本书已批准的现行结构提炼并审核。')
        elif segs == ['kb', 'verified-excerpts']:
            data, status = lib.add_verified_excerpt(body), 201
        elif segs == ['corpus', 'reclassify-materials']:
            data = lib.corpus_reclassify_materials()
        elif segs == ['corpus', 'techniques']:
            data, status = lib.corpus_save_technique(body), 201
        elif segs == ['corpus', 'reverse-probes']:
            mode = str(body.get('mode') or 'fast').strip().lower() if isinstance(body, dict) else 'fast'
            use_llm = bool(body.get('use_llm', mode == 'deep')) if isinstance(body, dict) else False
            if use_llm:
                from dataclasses import replace as _dc_replace
                from nw.config import make_provider as _make_provider
                from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
                cfg, prov = app._runtime()
                if getattr(cfg, 'timeout', 0) < DECOMPOSE_MIN_TIMEOUT and prov.name != 'fake':
                    cfg = _dc_replace(cfg, timeout=DECOMPOSE_MIN_TIMEOUT)
                    prov = _make_provider(cfg)
                data, status = lib.corpus_run_reverse_probe(body, provider=prov, model=cfg.model, params=dict(cfg.params)), 201
            else:
                data, status = lib.corpus_run_reverse_probe(body), 201
        elif len(segs) == 4 and segs[:2] == ['corpus', 'reverse-probes'] and segs[3] == 'promote':
            data = lib.corpus_promote_reverse_gap(segs[2], body)
        elif segs == ['corpus', 'expression-craft']:
            data, status = lib.corpus_save_expression_card(body), 201
        elif segs == ['corpus', 'character-atlas']:
            data, status = lib.corpus_save_atlas_entry(body), 201
        elif segs == ['corpus', 'attitudes']:
            data, status = lib.corpus_save_attitude_card(body), 201
        if data is None:
            return False
        handler._send_json(status, data)
        return True

    def events(self, handler: Any, ident: str) -> None:
        def read_progress() -> dict:
            with (self.data_lock or nullcontext()):
                return self.production.progress(ident)

        initial = read_progress()
        handler.send_response(200)
        handler.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        handler.send_header('Cache-Control', 'no-cache')
        handler.send_header('Connection', 'close')
        handler.send_header('X-Accel-Buffering', 'no')
        handler.end_headers()
        previous = None
        ticks = 0
        try:
            while not handler.server.studio_shutdown.is_set():
                progress = initial if previous is None else read_progress()
                raw = json.dumps(progress, ensure_ascii=False, separators=(',', ':'))
                if raw != previous:
                    handler.wfile.write(f'event: progress\ndata: {raw}\n\n'.encode('utf-8'))
                    handler.wfile.flush()
                    previous = raw
                elif ticks % 30 == 0:
                    handler.wfile.write(b': keep-alive\n\n')
                    handler.wfile.flush()
                ticks += 1
                handler.server.studio_shutdown.wait(0.35)
        except Exception:
            pass
        finally:
            handler.close_connection = True
