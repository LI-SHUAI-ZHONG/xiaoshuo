"""Read existing library revisions without migrating or mutating a live library."""
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from typing import Iterator

from nw.production_methods.matching import TYPE_PRIORITY, type_match
from nw.selection import _keywords
from nw.studio import corpus_catalog
from nw.studio.corpus_store import CorpusMixin
from nw.studio.method_store import MethodMixin
from nw.studio.staging import StagingMixin
from nw.studio.method_catalog import CAST_OUTPUTS, PROGRESS_OUTPUTS, TASKS
from nw.task_models import canonical,content_sha256


def story_context(document: dict, instance: dict, citations: list[dict]) -> dict:
    """Resolve the IDs in the selected observation without copying the rest of the book."""
    characters={p['id']:p for p in document['characters']}
    people={person for row in instance['threads']+instance['events'] for person in row['characters']}
    units={u['id']:u for u in document['units']}
    locations={e['unit_id'] for e in instance['events']}
    for selected, records, parent in ((people,characters,'canonical_id'),(locations,units,'parent_id')):
        pending=list(selected)
        while pending:
            target=records.get(pending.pop(),{}).get(parent)
            if target and target not in selected:
                selected.add(target)
                pending.append(target)
    cited_ids={key for part in ('threads','events','links') for row in instance[part] for key in row['evidence_ids']}
    quotes={(e['start'],e['end'],e['quote']) for e in citations if e['book_id']==instance['book_id']}
    return {'participants':[{k:p[k] for k in ('id','name','canonical_id')} for p in characters.values() if p['id'] in people],
            'units':[{k:u[k] for k in ('id','level','title','parent_id')} for u in units.values() if u['id'] in locations],
            'evidence':[{k:e[k] for k in ('id','start','end')} for e in document['evidence']
                        if e['id'] in cited_ids and (e['start'],e['end'],e['quote']) in quotes]}


class MethodReader(MethodMixin,CorpusMixin,StagingMixin):
    def __init__(self,workspace: Path) -> None:
        self.workspace=workspace.resolve();self.root=self.workspace/'library';self.db_path=self.root/'library.db'

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if not self.db_path.is_file():raise ValueError('METHOD_DESIGN_REQUIRED: 请先导入参考作品、完成结构拆解并批准方法')
        db=sqlite3.connect(self.db_path.as_uri()+'?mode=ro',uri=True,timeout=20);db.row_factory=sqlite3.Row
        try:yield db
        finally:db.close()

    def approved(self, *, current_only: bool = False) -> list[dict]:
        with self.connect() as conn:
            tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'production_methods' not in tables:return []
            if current_only:
                if not {'corpus_method_origins','corpus_structures','corpus_structure_versions'} <= tables:
                    return []
                heads=conn.execute("""SELECT m.* FROM production_methods m
                    JOIN corpus_method_origins o ON o.method_id=m.id AND o.method_version=m.approved_version
                    JOIN corpus_structures s ON s.book_id=o.book_id AND s.approved_version=o.structure_version
                    JOIN corpus_structure_versions v ON v.book_id=s.book_id AND v.version=s.approved_version
                    WHERE json_extract(v.body_json,'$.schema_version')=? ORDER BY m.id""",
                    (corpus_catalog.SCHEMA_VERSION,)).fetchall()
            else:
                heads=conn.execute('SELECT * FROM production_methods WHERE approved_version IS NOT NULL ORDER BY id').fetchall()
            books = {}
            return [self._method_row(dict(row),row['approved_version'],conn,books) for row in heads]

    def snapshot(self,row: dict, *, structure: dict | None = None) -> dict:
        origin=row['structure_origin']
        if not origin:raise ValueError('METHOD_DESIGN_REQUIRED: 方法尚无已批准的多层拆解依据')
        if structure is None:
            with self.connect() as conn:structure=self._corpus_row(origin['book_id'],origin['structure_version'],conn)
        body=structure['body'];basis=origin['basis']
        instance={'book_id':origin['book_id'],'version':structure['version'],'body_sha256':structure['body_sha256'],
            'source_sha256':structure['source_sha256'],'source_extent':body['source_extent'],'overview':body['overview'],
            **{section:[r for r in body[section] if r['id'] in basis[key]]
               for section,key in [('threads','thread_ids'),('events','event_ids'),('links','link_ids')]}}
        result={key:deepcopy(row[key]) for key in ('id','version','body_sha256','body','evidence_locations','structure_origin')}
        if origin.get('observation_domains'):
            instance['source_context']=story_context(body, instance, row['body']['evidence'])
        result['instance']=instance;result['snapshot_sha256']=content_sha256(result)
        return result

    def current_methods(self) -> list[dict]:
        return [row for row in self.approved(current_only=True) if row['current_for_production']]

    def world_source(self, row: dict, types: list[str]) -> tuple[dict, dict] | None:
        """Only a corresponding novel and an evidenced rule affecting a real event qualify."""
        origin = row['structure_origin']
        book = self._staging_row(origin['book_id'])
        tags = json.loads(book['confirmed_types_json'])
        source_match = type_match(types, tags)
        if not source_match or source_match['level'] == 'cross_type':
            return None
        with self.connect() as conn:
            structure = self._corpus_row(origin['book_id'], origin['structure_version'], conn)
        # v2 availability includes the library's rule-to-event citation and output checks.
        # Historical v1 methods remain readable, but their tags alone cannot supply new rules.
        if not row['available'] or structure['body'].get('schema_version', 1) < 2:
            return None
        return self.snapshot(row, structure=structure), {**source_match, 'source_type_ids': tags}

    def verify(self,pin: dict, *, require_current: bool = True, world_types: list[str] | None = None,
               source_type_match: dict | None = None) -> None:
        saved={k:v for k,v in pin.items() if k!='snapshot_sha256'}
        if content_sha256(saved)!=pin.get('snapshot_sha256'):raise ValueError('STALE_PROJECT_METHOD: 方法快照已被改写')
        try:
            row=self.get_method(pin['id'],pin['version'])
        except FileNotFoundError as exc:
            raise ValueError('STALE_PROJECT_METHOD: 已选方法版本不存在，请刷新候选') from exc
        if require_current and row['approved_version']!=pin['version']:
            raise ValueError('STALE_PROJECT_METHOD: 方法已有不同的批准版本，请刷新候选后重新确认')
        if not row['available'] or row['body_sha256']!=pin['body_sha256']:
            raise ValueError('STALE_PROJECT_METHOD: 已选方法或原作证据失效，请核对资料后重新确认')
        if world_types is None:
            actual = self.snapshot(row)
        else:
            source = self.world_source(row, world_types)
            if source is None or source[1] != source_type_match:
                raise ValueError('STALE_PROJECT_METHOD: 原作类型、世界规则结构或原文证据已改变')
            actual = source[0]
        if 'source_context' not in pin['instance'] and 'source_context' in actual['instance']:
            # Frozen gates created before source IDs were expanded have a different exact digest.
            del actual['instance']['source_context']
            actual.pop('snapshot_sha256')
            actual['snapshot_sha256']=content_sha256(actual)
        if canonical(actual)!=canonical(pin):raise ValueError('STALE_PROJECT_METHOD: 冻结的拆解实例或原文证据已改变')


def matching_methods(reader: MethodReader, types: list[str]) -> list[tuple[dict, dict]]:
    methods = []
    for row in reader.current_methods():
        match = type_match(types, row['body']['type_tags'])
        if match:
            methods.append((row, match))
    methods.sort(key=lambda item: item[0]['review']['created_at'], reverse=True)
    methods.sort(key=lambda item: TYPE_PRIORITY[item[1]['level']])
    return methods


def step_method_references(
    workspace: Path,
    stage: str,
    types: list[str],
    *,
    combo_id: str | None = None,
    limit: int = 6,
    output_field: str | None = None,
) -> list[dict]:
    """Offer verified methods directly to the step that uses them.

    STRICT EXACT-MATCH ISOLATION: when `combo_id` is non-empty, returns ONLY approved methods bound
    to that exact `combo_id` (zero borrowing from parent genres, sibling combos, or cross-genre pool).
    """
    reader = MethodReader(workspace)
    if not reader.db_path.is_file():
        return []
    from nw.materials.phase_routes import ORDER
    from nw.step_materials_reader import _is_purified_noise
    from nw.studio.method_catalog import FIELDS, method_scope_stages, output_artifacts

    strict_combo = str(combo_id or '').strip()
    result = []
    representatives = []
    covered: set[str] = set()
    seen_titles: set[str] = set()
    try:
        if strict_combo:
            candidates = [
                row for row in sorted(
                    reader.current_methods(),
                    key=lambda r: (r.get('review') or {}).get('created_at', ''),
                    reverse=True,
                )
                if str(row.get('combo_id') or '').strip() == strict_combo
            ]
        else:
            candidates = (
                [row for row, _match in matching_methods(reader, types)]
                if types else
                sorted(reader.current_methods(), key=lambda r: (r.get('review') or {}).get('created_at', ''), reverse=True)
            )
        for row in candidates:
            body = row['body']
            title_norm = str(body.get('title') or '').strip().lower()
            if title_norm in seen_titles:
                continue
            outputs = body['outputs']
            if any(out['stage'] not in ORDER or out['field'] not in FIELDS[out['stage']]
                   or out['artifact_kind'] not in output_artifacts(out['stage'], out['field']) for out in outputs):
                continue
            fields = sorted({out['field'] for out in outputs if out['stage'] == stage})
            if not fields or (output_field and output_field not in fields):
                continue
            if not any(stage in method_scope_stages(scope) for scope in body['scopes']):
                continue
            seen_titles.add(title_norm)
            is_univ = (not strict_combo) and (not body.get('type_tags'))
            scope_tag = '[跨题材通用] ' if is_univ else ('[精准组合专属] ' if strict_combo else '')
            operations = ' '.join(op['instruction'][:240] for op in body['operations'][:3])
            applies = '、'.join(item[:120] for item in body['applicability'][:2])
            boundary = '、'.join(item[:120] for item in body['non_applicability'][:2])
            checks = '；'.join(acc['check'][:120] for acc in (body.get('acceptance') or ())[:2] if acc.get('check'))
            quote = next((e['quote'][:160] for e in body['evidence'] if e.get('quote')), '')
            excerpt = f'{scope_tag}适用范围：{applies}。做法：{operations}。边界：{boundary}。'
            if checks and stage in ('review_and_update', 'draft_chapter'):
                excerpt += f' 验收要点：{checks}。'
            if quote:
                excerpt += f' 原作示例（只看写法）：{quote}'
            item = {'key': body['title'], 'profile': 'corpus_method', 'excerpt': excerpt,
                    'source_file': '已核验的小说拆解方法', 'method_id': row['id'], 'version': row['version'],
                    'scope': 'combo_exact' if strict_combo else ('universal' if is_univ else 'genre_specific')}
            if _is_purified_noise(item, genre_ids=types):
                continue
            if stage == 'story_cards':
                item['output_fields'] = fields
            # For a combined card request, reserve one slot per kind of card before
            # filling spare slots by source rank.
            if stage == 'story_cards' and not output_field and not covered.issuperset(fields):
                representatives.append(item)
                covered.update(fields)
            elif len(result) < limit:
                result.append(item)
            if len(representatives) >= limit or (len(result) + len(representatives) >= limit
                    and (stage != 'story_cards' or output_field or covered == FIELDS[stage])):
                break
    except (OSError, sqlite3.Error, ValueError):
        return []
    return (representatives + result)[:limit]


_STEP_PREFER_SLOTS: dict[str, tuple[str, ...]] = {
    'book_outline': ('map_switch', 'progression', 'dungeon_arc', 'opening', 'faction_web'),
    'story_cards': ('world_rule', 'progression', 'cast_craft', 'faction_web', 'confrontation'),
    'volume_outline': ('dungeon_arc', 'map_switch', 'expectation', 'faction_web', 'climax', 'pacing'),
    'chapter_card': ('hook', 'expectation', 'foreshadow', 'twist', 'dungeon_arc', 'transition'),
    'draft_chapter': ('confrontation', 'dialogue', 'action_reveal', 'emotional_shock', 'payoff', 'voice', 'daily_light', 'open_craft'),
    'review_and_update': ('pacing', 'transition', 'cast_craft', 'voice', 'expectation'),
}


def step_deconstruct_references(
    workspace: Path,
    stage: str,
    types: list[str],
    *,
    combo_id: str | None = None,
    limit: int = 6,
    prefer_slots: list[str] | tuple[str, ...] | None = None,
    query_text: str = '',
) -> list[dict]:
    """Surface plot-free reusable dungeon/emotion modules, Xingyue patterns, and 4D craft technique cards.

    STRICT EXACT-MATCH ISOLATION: when `combo_id` is non-empty, returns ONLY modules & technique cards
    explicitly bound to that exact `combo_id` (NEVER borrows parent genres, sibling combos, or builtin seeds).
    """
    if stage not in ('book_outline', 'story_cards', 'volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'):
        return []
    reader = MethodReader(workspace)
    if not reader.db_path.is_file():
        return []
    strict_combo = str(combo_id or '').strip()
    out: list[dict] = []
    # Reserve room for diverse 4D technique cards so emotion/Xingyue modules never crowd them out!
    chapter_terms = _keywords([query_text]) if stage == 'chapter_card' and query_text.strip() else set()
    module_cap = min(2, max(1, limit // 3)) if limit >= 3 else limit
    try:
        with reader.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if {'book_deconstruct_artifacts', 'staging_books'} <= tables and stage != 'story_cards':
                sb_cols = {c[1] for c in conn.execute('PRAGMA table_info(staging_books)').fetchall()}
                if strict_combo:
                    if 'combo_id' in sb_cols:
                        rows = conn.execute(
                            '''SELECT a.book_id, a.rhythm_registry_json, a.emotion_modules_json,
                                      b.confirmed_types_json, b.status
                               FROM book_deconstruct_artifacts a
                               JOIN staging_books b ON b.id = a.book_id
                               WHERE b.status != 'rejected' AND b.combo_id = ?
                               ORDER BY a.updated_at DESC LIMIT 12''',
                            (strict_combo,),
                        ).fetchall()
                    else:
                        rows = []
                else:
                    rows = conn.execute(
                        '''SELECT a.book_id, a.rhythm_registry_json, a.emotion_modules_json,
                                  b.confirmed_types_json, b.status
                           FROM book_deconstruct_artifacts a
                           JOIN staging_books b ON b.id = a.book_id
                           WHERE b.status != 'rejected'
                           ORDER BY a.updated_at DESC LIMIT 12'''
                    ).fetchall()
                for row in rows:
                    if len(out) >= module_cap:
                        break
                    if not strict_combo:
                        book_types = json.loads(row['confirmed_types_json'] or '[]')
                        if types and book_types and not type_match(types, book_types):
                            continue
                    rhythm = json.loads(row['rhythm_registry_json'] or '{}')
                    modules = json.loads(row['emotion_modules_json'] or '[]')
                    xy = rhythm.get('xingyue_evidence') if isinstance(rhythm.get('xingyue_evidence'), dict) else {}

                    if stage in ('book_outline', 'volume_outline'):
                        for em in modules[:2]:
                            if len(out) >= module_cap:
                                break
                            if not isinstance(em, dict) or not em.get('name'):
                                continue
                            chain = str(em.get('emotion_chain') or '').strip()
                            unit = str(em.get('dramatic_unit') or '').strip()
                            want = str(em.get('reader_want') or '').strip()
                            fail = str(em.get('failure_conditions') or '').strip()
                            excerpt = f'读者期待：{want}。情绪链：{chain}。戏剧单元：{unit}。'
                            if fail:
                                excerpt += f' 失效边界：{fail}。'
                            out.append({'key': f"拆书情绪模块·{em['name']}", 'profile': 'deconstruct_module',
                                        'excerpt': excerpt[:420], 'source_file': '拆解情绪与节奏库'})
                        if stage == 'volume_outline' and xy.get('situation_shifts') and len(out) < module_cap:
                            shifts = [
                                f"局面({s.get('before', '')[:24]})→选择({s.get('trigger_choice', '')[:24]})→后果({s.get('after', '')[:24]})→下步({s.get('next_question', '')[:24]})"
                                for s in xy['situation_shifts'][:2] if isinstance(s, dict)
                            ]
                            if shifts:
                                out.append({'key': '拆书局面位移与后果链参考', 'profile': 'deconstruct_module',
                                            'excerpt': '脱剧情借鉴段间因果递进：' + '；'.join(shifts),
                                            'source_file': '拆解情绪与节奏库'})
                    elif stage == 'chapter_card':
                        if xy.get('info_flows') and len(out) < module_cap:
                            flows = [
                                f"知情差({f.get('asymmetry', '')[:30]})→合法传递({f.get('transfer_event', '')[:35]})→改变决定({f.get('decision_change', '')[:30]})"
                                for f in xy['info_flows'][:2] if isinstance(f, dict)
                            ]
                            if flows:
                                out.append({'key': '拆书信息穿过角色路径参考', 'profile': 'deconstruct_module',
                                            'excerpt': '借鉴信息传递结构（不搬原剧情）：' + '；'.join(flows),
                                            'source_file': '拆解情绪与节奏库'})
                        if xy.get('foreshadow_clues') and len(out) < module_cap:
                            clues = [
                                f"当下功能({c.get('now_function', '')[:28]})→兑现条件({c.get('payoff_condition', '')[:32]})"
                                for c in xy['foreshadow_clues'][:2] if isinstance(c, dict)
                            ]
                            if clues:
                                out.append({'key': '拆书伏笔载体与兑现条件参考', 'profile': 'deconstruct_module',
                                            'excerpt': '让伏笔先在当场有作用再留未来兑现条件：' + '；'.join(clues),
                                            'source_file': '拆解情绪与节奏库'})
                    elif stage == 'draft_chapter':
                        for em in modules[:2]:
                            if len(out) >= module_cap:
                                break
                            if not isinstance(em, dict) or not em.get('name'):
                                continue
                            chain = str(em.get('emotion_chain') or '').strip()
                            unit = str(em.get('dramatic_unit') or '').strip()
                            want = str(em.get('reader_want') or '').strip()
                            fail = str(em.get('failure_conditions') or '').strip()
                            excerpt = f'读者情绪期待：{want}。情绪拉扯链：{chain}。可演出戏剧单元：{unit}。'
                            if fail:
                                excerpt += f' 避免翻车：{fail}。'
                            out.append({'key': f"拆书情绪模块·{em['name']}", 'profile': 'deconstruct_module',
                                        'excerpt': excerpt[:380], 'source_file': '拆解情绪与节奏库'})
                    elif stage == 'review_and_update':
                        if xy.get('pacing_diagnoses') and len(out) < module_cap:
                            notes = [str(p.get('note') or '')[:80] for p in xy['pacing_diagnoses'][:2] if isinstance(p, dict) and p.get('note')]
                            if notes:
                                out.append({'key': '拆书慢段与缓冲任务诊断参考', 'profile': 'deconstruct_module',
                                            'excerpt': '审稿优先排查无变化重复段并核验缓冲段剧情任务：' + '；'.join(notes),
                                            'source_file': '拆解情绪与节奏库'})
    except (OSError, sqlite3.Error, ValueError):
        return []
    # Surface diverse, dual-tier (genre-specific + cross-genre universal) craft technique cards matching (genre_ids x step_id)
    if len(out) < limit:
        try:
            from nw.step_materials_reader import _is_purified_noise
            from nw.studio.corpus_audit import list_craft_technique_cards
            eff_slots = tuple(prefer_slots) if prefer_slots else _STEP_PREFER_SLOTS.get(stage, ())
            with reader.connect() as conn:
                techs = list_craft_technique_cards(
                    conn,
                    genre_ids=None if strict_combo else (types or None),
                    combo_id=strict_combo or None,
                    step_id=stage,
                    status='approved',
                    limit=(limit - len(out)) + 6,
                    include_universal=not strict_combo,
                    diverse=True,
                    prefer_slots=eff_slots,
                    query_text=query_text,
                )
                # Structural promotion: plot_turn_design / opening_hook / transition_craft / payoff_chain
                # are often tagged `draft_chapter` in corpus imports, yet Step 4B (`chapter_card`) and Step 3
                # (`volume_outline`) are where plot turns, hooks, and transitions are actually architected!
                if stage in ('chapter_card', 'volume_outline') and len(techs) < limit:
                    promoted_dims = (
                        ('plot_turn_design', 'opening_hook', 'transition_craft', 'payoff_chain')
                        if stage == 'chapter_card'
                        else ('plot_turn_design', 'payoff_chain', 'expectation_emotion', 'faction_foreshadow', 'arc_dungeon', 'map_switch_macro')
                    )
                    seen_tids = {t['id'] for t in techs}
                    for pdim in promoted_dims:
                        extra = list_craft_technique_cards(
                            conn,
                            genre_ids=None if strict_combo else (types or None),
                            combo_id=strict_combo or None,
                            step_id=None,
                            craft_dimension=pdim,
                            status='approved',
                            limit=3,
                            include_universal=not strict_combo,
                            diverse=False,
                            prefer_slots=eff_slots,
                            query_text=query_text,
                        )
                        for ec in extra:
                            if ec['id'] not in seen_tids and ec.get('usage_mode') != 'verified_excerpt':
                                techs.append(ec)
                                seen_tids.add(ec['id'])
                                break
                        if len(techs) >= limit + 2:
                            break
            seen_card_titles: set[str] = set()
            for card in techs:
                if card.get('usage_mode') == 'verified_excerpt':
                    continue
                ctitle = str(card.get('title') or '').strip()
                ptxt = str(card.get('pattern_text') or '').strip()
                # Skip duplicate/generic placeholder shell cards (e.g., repeated "三检实文范例·高压对峙交锋")
                if not ptxt or len(ptxt) < 22 or ctitle.startswith('三检实文范例') or ctitle in seen_card_titles:
                    continue
                if chapter_terms and not chapter_terms.intersection(_keywords([ptxt])):
                    continue
                seen_card_titles.add(ctitle)
                scope_label = '精准组合专属' if strict_combo else ('跨题材通用' if card.get('scope') == 'universal' else '同题材')
                prefix = f"[{scope_label}·{card['craft_dimension_name']}·{card['scene_slot_name']}] "
                body_txt = prefix + ptxt
                if card.get('boundary_text'):
                    body_txt += f"（边界：{card['boundary_text'][:100]}）"
                tech_item = {
                    'key': f"拆解技法·{ctitle}",
                    'profile': 'craft_technique',
                    'scope': card.get('scope', 'genre_specific'),
                    'craft_dimension': card.get('craft_dimension', ''),
                    'excerpt': body_txt[:400],
                    'source_file': '多维精准技法库',
                }
                if _is_purified_noise(tech_item, genre_ids=types):
                    continue
                out.append(tech_item)
                if len(out) >= limit:
                    break
        except (OSError, sqlite3.Error, ValueError):
            pass
    return out[:limit]


def stage_tasks(body: dict, stage: str, scope: str) -> set[str]:
    scope = 'chapter' if scope == 'replan' else scope
    if scope not in body['scopes'] or not any(output['stage'] == stage for output in body['outputs']):
        return set()
    return {task for task in body['tasks'] if scope in TASKS[task]['scopes'] and stage in TASKS[task]['stages']}


def enabled_outputs(body: dict, stage: str, package: dict) -> bool:
    from nw.materials import cast_demands, chapter_progress
    from nw.materials.planning_hierarchy import incompatible_method

    if incompatible_method(body, stage, package):
        return False
    fields={o['field'] for o in body['outputs'] if o['stage']==stage}
    if fields & CAST_OUTPUTS.get(stage,set()) and package.get('cast_demand_policy')!=cast_demands.POLICY:
        return False
    if fields & PROGRESS_OUTPUTS.get(stage,set()):
        if package.get('chapter_progress_policy') not in chapter_progress.POLICIES:
            return False
        if 'continuations' in fields and not chapter_progress.chapter_openings(
                package.get('chapter_handoff',{}), package['chapter_progress_policy']):
            return False
    return True


def task_routes(reader: MethodReader, package: dict) -> dict:
    """Pin the actual output stage for a task when the library serves it later in the workflow."""
    from nw.materials.phase_routes import phase_order
    policy=package['production_method_policy']
    scope=package['scope']
    tasks=set(policy['tasks'])
    if policy.get('world_selection')=='ai':
        tasks.discard('world_rules')
    if not tasks or not reader.db_path.is_file():
        return {}
    available={}
    preferred=policy.get('preferred_methods',{})
    order=phase_order(scope, planning_hierarchy=package.get('planning_hierarchy', False))
    for row,_ in matching_methods(reader,policy['type_ids']):
        body=row['body']
        for stage in {o['stage'] for o in body['outputs']}.intersection(order):
            covered=stage_tasks(body,stage,scope) & tasks
            if covered and enabled_outputs(body,stage,package):
                for task in covered:
                    available.setdefault(task,{}).setdefault(stage,set()).add((row['id'],row['version']))
    routes={}
    for task, stages in available.items():
        preferred_stages={s for s,versions in stages.items() if any(preferred.get(k)==v for k,v in versions)}
        routes[task]=next(s for s in order if s in (preferred_stages or stages))
    return routes


def relevant(reader: MethodReader, policy: dict, stage: str, scope: str, types: list[str], *, package: dict | None = None) -> list[dict]:
    tasks = set(policy['tasks'])
    production_scope = 'chapter' if scope == 'replan' else scope
    auto = policy.get('recommendation_mode') == 'auto'
    preferred = policy.get('preferred_methods', {})
    if not reader.db_path.is_file():
        return []
    if not auto and (not tasks or not preferred and not any(
            stage in TASKS[task]['stages'] and production_scope in TASKS[task]['scopes'] for task in tasks)):
        return []
    return [reader.snapshot(row) for row, _ in matching_methods(reader, types)
            if (applicable := stage_tasks(row['body'], stage, scope))
            and enabled_outputs(row['body'],stage,package or {})
            and (auto or applicable & tasks or preferred.get(row['id']) == row['version'])]
