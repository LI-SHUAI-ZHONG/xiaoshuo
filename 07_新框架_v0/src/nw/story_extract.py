"""Construct the versioned input shared by standalone and scheduled extraction."""
from dataclasses import asdict, replace
import json
from typing import Any, Callable

from nw.call_budget import create_budget, prepare_call, read_budget
from nw.call_control import model_settings
from nw.config import Config, resolve_stage_runtime
from nw.llm.base import LLMProvider
from nw.materials.steps.state_extract import MATERIAL as STATE_EXTRACT_MATERIAL
from nw.materials.phase_routes import NON_PROSE_BOUNDARY, REFERENCE_READING
from nw.step_materials_reader import step_reading_prompt
from nw.materials.narration_review import check_state_audience

from nw.store import Store
from nw.story_delta import (_findings, _manifest, _operations, candidate_projection_digest, candidate_snapshot,
                            draft_digest, draft_ref, save_delta, story_write_manifest)
from nw.story_models import StateDelta, StateHead
from nw.story_state import baseline_for, position, replay, selected_operations, state_at
from nw.task_models import Budget, InputManifest, TaskRequest, TaskResult, canonical, content_sha256
from nw.tasks import freeze_manifest, read_input_manifest, run_task


def freeze_delta_input(store: Store, draft_id: str, scope: dict, settings: dict, *,
                       material_review_run: str | None = None,
                       material_hypotheses: list[dict] | None = None, reader_only_spans: list[dict] | None = None,
                       genre_ids: list[str] | tuple[str, ...] | None = None) -> str:
    required = {'id', 'branch_id', 'base_revision', 'story_order'}
    if not isinstance(scope, dict) or not required <= scope.keys() or scope.keys() - required - {
            'candidate_delta_refs', 'predecessor_drafts', 'brief_ref', 'dependency_refs'}:
        raise ValueError('Invalid delta manifest fields')
    for field in ('candidate_delta_refs', 'predecessor_drafts', 'dependency_refs'):
        if not isinstance(scope.get(field, []), list):
            raise ValueError(f'{field} must be a list')
    if any(not isinstance(raw, dict) or not isinstance(raw.get('id'), str)
           for raw in scope.get('predecessor_drafts', [])):
        raise ValueError('Invalid predecessor draft reference')
    head = StateHead(scope['branch_id'], scope['base_revision'])
    draft = store.get('draft', draft_id)
    scene = store.get('scene', draft.scene_id)
    chapter = store.get('chapter', scene.chapter_id)
    disclosure = (chapter.index, scene.index, 0)
    view = state_at(store, head.branch_id, head.revision, scope['story_order'], 'AUTHOR', disclosure)
    deps = scope.get('candidate_delta_refs', [])
    digest = candidate_projection_digest(store, head, deps, scene.id) if deps else None
    snapshot = candidate_snapshot(store, head, deps, scene.id)
    facts = replay(baseline_for(store, head.branch_id), selected_operations(store, snapshot),
                   story_order=scope['story_order'], disclosure=disclosure)
    changed_ids = {ident for ident, _ in deps}
    written = story_write_manifest(store, draft)
    same_scope = written is not None and (written['branch_id'], written['state_revision']) == (
        head.branch_id, head.revision)
    job_id = written.get('novel_job_id') if same_scope else None
    if job_id:
        projected = candidate_snapshot(store, head, deps, scene.id, include_later=True)
        view = state_at(store, head.branch_id, head.revision, scope['story_order'], 'AUTHOR', disclosure,
                        before_scene=scene.id, snapshot=projected)
        facts = view.facts
    if written is not None and written['story_order'] != scope['story_order']:
        raise ValueError('Delta story time must match the frozen work package')
    predecessors = {raw['id']: raw for raw in scope.get('predecessor_drafts', [])}
    for slot in snapshot['slots'].values():
        if slot['delta_id'] not in changed_ids:
            ref = draft_ref(store.get('draft', slot['draft_id']))
            predecessors.setdefault(ref.id, asdict(ref))
    brief_ref = scope.get('brief_ref')
    dependency_refs = scope.get('dependency_refs', []).copy()
    if same_scope:
        if brief_ref is not None and brief_ref != written['brief_ref']:
            raise ValueError('Delta Brief must match the frozen work package')
        brief_ref = written['brief_ref']
        for ref in written['predecessor_drafts']:
            predecessors.setdefault(ref['id'], ref)
        dependency_refs.extend(ref for ref in written['dependency_refs'] if ref not in dependency_refs and
                               (ref['kind'] != 'draft' or store.get('draft', ref['id']).scene_id != draft.scene_id))
    if job_id:
        known_drafts = {*predecessors, *(ref['id'] for ref in dependency_refs if ref['kind'] == 'draft')}
        evidence_ids = {evidence['draft_id'] for fact in facts for evidence in fact.evidence if 'draft_id' in evidence}
        for evidence_id in sorted(evidence_ids - known_drafts):
            source = store.get('draft', evidence_id)
            if source.scene_id != scene.id:
                dependency_refs.append(asdict(draft_ref(source)))
    package = {'draft_id': draft.id, 'draft_sha256': draft_digest(draft),
               'facts': [asdict(fact) for fact in facts], 'settings': view.settings}
    existing = store.connection.execute(
        'SELECT 1 FROM input_manifests WHERE id=?', (scope['id'],)).fetchone()
    if existing:
        _, previous = read_input_manifest(store, scope['id'])
        if 'project_card_reference' in previous:
            package['project_card_reference'] = previous['project_card_reference']
    else:
        from nw.project_card import project_card_reference
        if reference := project_card_reference(store):
            package['project_card_reference'] = reference
    if settings.get('prompt_version') == 'state-extract-v1':
        if existing:
            if 'state_extract_material' in previous:
                package['state_extract_material'] = previous['state_extract_material']
        elif not store.require_project_card:
            package['state_extract_material'] = STATE_EXTRACT_MATERIAL
    if material_review_run is not None:
        package['material_review_run'] = material_review_run
    if material_hypotheses:
        package['material_hypotheses'] = material_hypotheses
    if reader_only_spans:
        package['reader_only_spans'] = reader_only_spans
    if genre_ids:
        package['genre_ids'] = list(genre_ids)
    return freeze_manifest(store, InputManifest(
        scope['id'], 'state_extract', settings, content_sha256(package),
        brief_ref=brief_ref,
        card_refs=tuple({'card_id': card['card_id'], 'version': card['version']} for card in view.settings),
        branch_id=head.branch_id, state_revision=head.revision, story_order=scope['story_order'],
        disclosure_order=disclosure, predecessor_drafts=tuple(predecessors.values()),
        candidate_delta_refs=tuple(deps), candidate_projection_sha256=digest,
        dependency_refs=tuple(dependency_refs), novel_job_id=job_id,
        material_design_sha256=written.get('material_design_sha256') if same_scope else None), package)


def _budget(store: Store, manifest_id: str, budget: Budget | str) -> str:
    if isinstance(budget, str):
        return budget
    ident = f'delta-budget:{manifest_id}'
    row = store.connection.execute('SELECT 1 FROM budgets WHERE id=?', (ident,)).fetchone()
    if row is None:
        create_budget(store, ident, budget)
    else:
        previous = replace(read_budget(store, ident), used_calls=0, reserved_calls=0)
        if previous != budget:
            raise ValueError('Delta retry must use its original budget')
    return ident


def _clip_str(value: Any, limit: int) -> Any:
    if isinstance(value, str) and len(value) > limit:
        return value[:limit].rstrip() + '…'
    return value


def _compact_project_card_ref(ref: Any) -> Any:
    if not isinstance(ref, dict):
        return ref
    card = ref.get('card')
    if not isinstance(card, dict):
        return ref
    compact_genres = []
    for row in card.get('genres') or []:
        if isinstance(row, dict):
            compact_genres.append({k: row[k] for k in ('id', 'name') if k in row})
    compact_card = {
        k: card[k]
        for k in ('project_id', 'title', 'brief_version', 'author_idea',
                  'author_constraints', 'combo_id', 'preferences', 'length_preferences')
        if k in card
    }
    if compact_genres:
        compact_card['genres'] = compact_genres
    out = dict(ref)
    out['card'] = compact_card
    return out


def _compact_delta_context(
    context: dict[str, Any],
    *,
    draft_text: str,
    chapter_index: int,
    chapter_title: str,
    scene_card_id: str | None,
) -> dict[str, Any]:
    """Keep state-extraction & fact-review prompts bounded as chapters & casts grow.

    Strips non-factual bulk (16k-char combo_profile, future 45-chapter roadmaps,
    past chapter/scene cards, and off-screen character biographies) while preserving
    every entity_id, active fact, on-screen character state, world rule, and current
    chapter/scene scope so `state_extract` never overflows MODEL_CONTEXT_WINDOW.
    """
    from nw.context.transient_cast import mentioned_transients
    from nw.context.world_visibility import writer_design, writer_world

    compacted = dict(context)
    if 'project_card_reference' in compacted:
        compacted['project_card_reference'] = _compact_project_card_ref(compacted['project_card_reference'])

    raw_settings = compacted.get('settings')
    if not isinstance(raw_settings, list) or not raw_settings:
        return compacted

    # Identify active scene & chapter cards first so we know which characters are on-screen.
    scene_cards = [s for s in raw_settings if isinstance(s, dict) and s.get('kind') == 'scene']
    active_scene = None
    if scene_card_id:
        active_scene = next((s for s in scene_cards if s.get('card_id') == scene_card_id), None)
    if active_scene is None and scene_cards:
        active_scene = scene_cards[-1]

    chapter_cards = [s for s in raw_settings if isinstance(s, dict) and s.get('kind') == 'chapter']
    active_chapter = next(
        (
            s for s in chapter_cards
            if s.get('card_id') == f'chapter_{chapter_index}'
            or (isinstance(s.get('body'), dict) and (
                s['body'].get('chapter_index') == chapter_index
                or (chapter_title and s['body'].get('title') == chapter_title)
            ))
        ),
        chapter_cards[-1] if chapter_cards else None,
    )

    on_screen_ids: set[str] = set()
    on_screen_names: set[str] = set()
    for card in (active_scene, active_chapter):
        body = card.get('body') if isinstance(card, dict) else None
        if not isinstance(body, dict):
            continue
        pov = body.get('pov')
        if isinstance(pov, str) and pov.strip():
            on_screen_ids.add(pov.strip())
            on_screen_names.add(pov.strip())
        for ch_ref in body.get('characters') or []:
            if isinstance(ch_ref, str) and ch_ref.strip():
                on_screen_ids.add(ch_ref.strip())
                on_screen_names.add(ch_ref.strip())
            elif isinstance(ch_ref, dict):
                for k in ('id', 'card_id', 'entity_id', 'name'):
                    val = ch_ref.get(k)
                    if isinstance(val, str) and val.strip():
                        on_screen_ids.add(val.strip())
                        on_screen_names.add(val.strip())

    # Second pass: also mark any character whose name appears directly in draft_text.
    for s in raw_settings:
        if not isinstance(s, dict) or s.get('kind') != 'character':
            continue
        body = s.get('body') if isinstance(s.get('body'), dict) else {}
        cid = str(s.get('card_id') or '').strip()
        name = str(body.get('name') or '').strip()
        if (name and name in draft_text) or (cid and cid in on_screen_ids) or (name and name in on_screen_names):
            if cid:
                on_screen_ids.add(cid)
            if name:
                on_screen_names.add(name)

    volume_cards = [s for s in raw_settings if isinstance(s, dict) and s.get('kind') == 'volume']
    active_volume = next((s for s in volume_cards if any(
        isinstance(ch, dict) and str(ch.get('chapter_index')) == str(chapter_index)
        for ch in (s.get('body') or {}).get('detailed_chapters') or ()
    )), volume_cards[-1] if volume_cards else None)

    compact_settings: list[dict[str, Any]] = []
    for s in raw_settings:
        if not isinstance(s, dict):
            continue
        kind = s.get('kind')
        body = s.get('body') if isinstance(s.get('body'), dict) else {}
        base = {k: v for k, v in s.items() if k != 'body'}

        if kind == 'scene':
            if active_scene is not None and s is not active_scene:
                continue
            compact_body = {
                k: _clip_str(body[k], 500) if isinstance(body[k], str) else body[k]
                for k in ('title', 'pov', 'characters', 'location', 'story_time', 'time_and_span',
                          'entering_state', 'character_initial_moods', 'world_cursor_in')
                if k in body
            }
            if (not scene_card_id or s.get('card_id') == scene_card_id) and body.get('transient_l3_cast'):
                if names := mentioned_transients(body, draft_text):
                    compact_body['transient_mentions'] = names
            compact_settings.append({**base, 'body': compact_body})

        elif kind == 'chapter':
            if active_chapter is not None and s is not active_chapter:
                continue
            compact_body = {
                k: _clip_str(body[k], 500)
                for k in ('title', 'pov', 'characters', 'location', 'time_and_span', 'character_initial_moods')
                if k in body
            }
            if not active_scene and body.get('transient_l3_cast'):
                if names := mentioned_transients(body, draft_text):
                    compact_body['transient_mentions'] = names
            compact_settings.append({**base, 'body': compact_body})

        elif kind == 'volume':
            if active_volume is not None and s is not active_volume:
                continue
            # Never feed future chapter_roadmap / pacing_table into state_extract (avoids token bloat & spoilers).
            compact_body = {
                k: _clip_str(body[k], 320)
                for k in ('title', 'opening_situation')
                if k in body
            }
            compact_settings.append({**base, 'body': compact_body or {}})

        elif kind == 'plot':
            compact_body = {
                k: _clip_str(body[k], 240)
                for k in ('title', 'core_selling_point', 'protagonist_want', 'conflict',
                          'antagonist_force', 'opening_hook')
                if k in body
            }
            compact_settings.append({**base, 'body': compact_body})

        elif kind == 'character':
            cid = str(s.get('card_id') or '').strip()
            name = str(body.get('name') or '').strip()
            is_on_screen = (cid in on_screen_ids) or (name in on_screen_names)
            if is_on_screen:
                compact_body = {
                    k: body[k] if k in ('current_state', 'knowledge_scope', 'ongoing_affairs')
                    else _clip_str(body[k], 260)
                    for k in ('name', 'role', 'character_tier', 'situation', 'current_mood',
                              'physical_state', 'knowledge_scope', 'want', 'secret', 'resources',
                              'current_state', 'ongoing_affairs', 'high_value_pursuit', 'resources_held',
                              'assets', 'ability_limits', 'world_binding', 'updated_at_chapter')
                    if k in body
                }
                rels = body.get('asymmetric_relations')
                if isinstance(rels, list) and rels:
                    compact_rels = []
                    for rel in rels:
                        if not isinstance(rel, dict):
                            continue
                        tid = str(rel.get('target_id') or '').strip()
                        tname = str(rel.get('target_name') or '').strip()
                        if tid in on_screen_ids or tname in on_screen_names:
                            entry = {
                                k: _clip_str(rel[k], 140)
                                for k in ('target_id', 'target_name', 'trust', 'surface_attitude',
                                          'true_attitude', 'knows_about_target', 'updated_at_chapter')
                                if k in rel
                            }
                        else:
                            entry = {
                                k: _clip_str(rel[k], 80)
                                for k in ('target_id', 'target_name', 'trust', 'updated_at_chapter')
                                if k in rel
                            }
                        if entry:
                            compact_rels.append(entry)
                    if compact_rels:
                        compact_body['asymmetric_relations'] = compact_rels
                compact_settings.append({**base, 'body': compact_body})
            else:
                compact_body = {
                    k: _clip_str(body[k], 120)
                    for k in ('name', 'role', 'situation', 'current_mood', 'updated_at_chapter')
                    if k in body
                }
                compact_settings.append({**base, 'body': compact_body})

        elif kind == 'world':
            body = writer_world(s.get('card_id', ''), body, opening=False)
            if not body:
                continue
            compact_body = {k: _clip_str(v, 220) for k, v in body.items() if k != 'text'}
            if not compact_body and body.get('text'):
                compact_body = {'text': _clip_str(body['text'], 260)}
            compact_settings.append({**base, 'body': compact_body})

        else:
            compact_body = {k: _clip_str(v, 240) for k, v in body.items()} if isinstance(body, dict) else body
            compact_settings.append({**base, 'body': compact_body})

    compacted['settings'] = writer_design(compact_settings)
    return compacted


def prepare_delta(store: Store, draft_id: str, manifest_id: str, provider: LLMProvider,
                  config: Config, budget: Budget | str, *,
                  invoke: Callable[[str, TaskRequest, Callable[[dict], None]], TaskResult] | None = None,
                  reconciliation_feedback: str = '',
                  attempt_suffix: str = '') -> StateDelta:
    draft = store.get('draft', draft_id)
    if draft.status != 'complete':
        raise ValueError('State extraction requires a complete draft')
    manifest, package = _manifest(store, draft, manifest_id)
    budget_id = _budget(store, manifest_id, budget)
    project_id = store.project().id
    evidence_format = {'draft_id': draft.id, 'text_sha256': draft_digest(draft), 'start': 0, 'end': len(draft.text)}
    step_material = package.get('state_extract_material')
    material_prompt = '\n\n' + step_material if step_material else ''
    # The frozen extraction material and 6B evidence cards apply here. General
    # writing examples about inventing costs belong to design, not fact extraction.
    from nw.operational_cards import render_operational_cards_block
    if _op6b := render_operational_cards_block(
        'step6',
        substep='6b',
        context_text='状态更新 StateDelta 证据区间 说辞隔离',
        limit=2,
        compact=True,
        heading='\n【定稿事实与状态交接】',
        include_library_cards=False,
    ):
        material_prompt += '\n' + _op6b
    genre_note = ''
    if package.get('genre_ids'):
        from nw.studio.craft_materials import acceptance_genre_guidance
        if g := acceptance_genre_guidance(package['genre_ids']):
            genre_note = ' ' + g
    context = {key: value for key, value in package.items() if key not in ('state_extract_material', 'genre_ids')}
    scene = store.get('scene', draft.scene_id)
    scene_card_id: str | None = None
    try:
        raw_card = json.loads(scene.card_json or '{}')
        if isinstance(raw_card, dict):
            story_meta = raw_card.get('story') if isinstance(raw_card.get('story'), dict) else {}
            sref = story_meta.get('scene_ref') if isinstance(story_meta.get('scene_ref'), dict) else {}
            if isinstance(sref.get('card_id'), str) and sref['card_id'].strip():
                scene_card_id = sref['card_id'].strip()
    except ValueError:
        scene_card_id = None
    chapter = store.get('chapter', scene.chapter_id)
    context = _compact_delta_context(
        context,
        draft_text=draft.text,
        chapter_index=chapter.index,
        chapter_title=chapter.title,
        scene_card_id=scene_card_id,
    )
    if store.test_mode and 'project_card_reference' in package:
        # The offline project-card audit compares its exact frozen reference.
        # Scene, volume and character scope is identical in both paths.
        context['project_card_reference'] = package['project_card_reference']
    frozen_input = {'draft': asdict(draft), 'target_ref': asdict(draft_ref(draft)), 'context': context,
                    'evidence_format': evidence_format,
                    'story_order': manifest['story_order'], 'disclosure_order': manifest['disclosure_order']}
    material_note = (' material_hypotheses 是待核对的设计目标。仅提取正文确实支持的变化，'
                     '用目标中的实体 ID、predicate、holder 和前后值定位，缺乏支持时省略。'
                     if package.get('material_hypotheses') else '')
    if any(s.get('body', {}).get('transient_mentions') for s in context.get('settings') or ()):
        material_note += ' 临时称谓只供核对原文。按证据记录事情的实际结果、谁听到了什么，建卡由后续人物设计处理。'
    if any('cast_subject' in span for span in package.get('reader_only_spans', [])):
        material_note += (' 身份揭晓有独立凭据且本稿予以证实时，用 cast_subject 作 entity_id，'
                          'identity_status:加本书身份范围作 predicate，各获知者的值为 {"identity":"已确证的身份"}。'
                          '仅听见自报或介绍时保留说法或信念；即使公开了真实身份，也无需另造 WORLD 身份变化。')
    if any(span.get('reported_only') for span in package.get('reader_only_spans', [])):
        material_note += ' reported_only 只证明有人说过、想过或作过判断。确证其内容须另引该获知者可接触的独立证据。'
    if any(span.get('passage_status') for span in package.get('reader_only_spans', [])):
        material_note += ' passage_status 为 pending 的原句只提出选项或后续安排，inference 是尚待证实的推断。要登记其结果已经兑现，另引实际发生的原句。'
    if any('judgment_owner' in span for span in package.get('reader_only_spans', [])):
        material_note += ' judgment_owner 为空表示原文没有点明判断者。旁听的解释只支持转述；要登记被解释者自己的信念或计划须另引其反应。'
    reconcile_note = (
        f'\n\n【状态结算自动对账反馈】上次状态提取与正文存在以下硬性差异，请严格以已过审正文原句为准重新投影，修正下列偏差：\n{reconciliation_feedback.strip()}'
        if reconciliation_feedback and reconciliation_feedback.strip() else ''
    )
    promise_law_note = (
        ' op 仅允许 "set"、"unset"、"add_relation"、"remove_relation"、"introduce_promise"、"advance_promise"（严禁用 "update"）。'
        ' expected_old 必须严格等于 context.facts 中同 (entity_id, predicate, holder) 的现有 value；'
        '若 context.facts 中尚无该条记录（即便 settings 人物卡里写有 current_mood、situation 等），expected_old 必须填 null，'
        '且此时严禁使用 "advance_promise"（尚无旧记录的伏笔只能用 "introduce_promise" 或 "set"）！'
        ' evidence 须使用输入 evidence_format 的完整对象（含 draft_id、text_sha256、start、end）；'
        ' disclosure_order 须为三元数组且前两位与输入 disclosure_order 一致。'
        ' 伏笔/承诺与事件后续铺垫须遵守（星月法 17）：顺口提及不等于实质推进（可写 action_kind="mention"）；'
        '仅新增线索、升级风险或改变结论才算实质推进（action_kind="advance"），并在 new_value 中标明状态（已兑现 / 只答一半 / 待兑现）及正文载体证据；'
        '事已办完，记录实际结果和有关人物的去向。仅有计划记作对应人物的 plan，已经动身再按证据记 location。'
        '正文确实给读者留下待兑现的约定或疑问时，才按是否已有记录引入或推进伏笔。'
        '主角独处时学会的本领、改变的判断，同样按正文证据和本人所知记录。'
        '数值资源变更须确保期初+正文增减=期末平账。'
        ' 定稿交接概要（星月法 21）：若正文推动了关键决定、局面变化或信息知情变动，请顺手提取一条 entity_id="__CHAPTER_SUMMARY__"、predicate="chapter_summary"、holder="WORLD"、claim="fact"、expected_old=null 的简明连续事实概要（含本章实际决定、改变后的局面、被谁获知的新事实及待接续后续动向），供下一章直接承接。'
        ' 若正文明确写出主要人物经历事件后的情绪/心境显著转变或章末情绪余波，请额外提取一条 '
        'predicate="mood"、entity_id 与 holder 均为该人物 ID、claim="fact" 的操作'
        '（若 context.facts 尚无该人物 mood 记录，expected_old 必须为 null），'
        '用简短中文概括其章末心情并附正文证据区间，供下一章继承初始心情。'
        ' 正文确证死亡或全书永久退场时，才用 predicate="lifecycle_status"、holder="WORLD"、claim="fact"、new_value="dead" 或 "retired"。'
        '暂离、失踪、传闻与回忆保留各自的去向或认知。实际跨地点移动用 predicate="location"。'
        ' 若正文改变了 world_cursor_in 的条件，或发生明显时间推移、地点转换、期限倒计时扣减、重要资源/伤势变更，请额外输出一条 '
        'entity_id="__WORLD_CURSOR__"、predicate="world_cursor"、holder="WORLD"、claim="fact"、expected_old=null、'
        'new_value 为结构化对象 {"time_cursor":"章末书内时间","protagonist_location":"主角章末位置","location_cursors":{},"countdowns":[],"resources_and_inventory":"","injuries_and_marks":"","domain_trackers":{}} 的操作，严格以正文实写为准，供下一章精确承接《世界游标》。'
    )
    extract_cfg, extract_prov = resolve_stage_runtime(config, provider, 'state_extract')
    fact_cfg, fact_prov = resolve_stage_runtime(config, provider, 'fact_review')
    live_extract_tail = (
        '\n\n【严格输出格式要求】你是状态与事实账本提取器，严禁续写、改写或输出小说正文！'
        '请严格根据 `draft.text` 已发生的事实，提取有后续影响的变化，无变化时 operations 为空数组，直接输出单个合法 JSON 对象（以 `{` 开头、以 `}` 结尾），扁平结构示例如下：\n'
        f'{{"operations":[{{"op":"set","entity_id":"实体ID","predicate":"状态或关系键","holder":"WORLD","claim":"fact",'
        f'"story_order":{manifest["story_order"]},"disclosure_order":{json.dumps(list(manifest["disclosure_order"]))},'
        f'"expected_old":null,"new_value":"简短明确事实","evidence":{json.dumps(evidence_format, ensure_ascii=False)}}}]}}'
        if (not store.test_mode and extract_prov.name != 'fake') else ''
    )
    messages = [{'role': 'system', 'content': (
        '只输出 JSON {"operations":[]}。逐项提供 op、entity_id、predicate、holder、claim、story_order、'
        'disclosure_order、expected_old、new_value、evidence。证据用正文 Unicode 半开区间。'
        '未发生的计划、人物说辞和误信不得写成 WORLD 事实。' + promise_law_note + '\n'
        + NON_PROSE_BOUNDARY + '\n' + REFERENCE_READING +
        ('按 reader_only_spans 给定的受众核对正文原句。听见某人的说法只证明听到了这句话。'
         '私人判断、听者所信与已经证实的事实分别记录。'
         if any('holders' in span for span in package.get('reader_only_spans', [])) else '') +
        material_note + genre_note + material_prompt + reconcile_note
        + (step_reading_prompt('review_and_update') if store.require_project_card else '')
        + live_extract_tail)},
        {'role': 'user', 'content': canonical(frozen_input)}]
    suffix = f':{attempt_suffix}' if attempt_suffix else ''
    extraction_id = f'delta-extract:{manifest_id}{suffix}'

    def dispatch(kind: str, request: TaskRequest, validate: Callable[[dict], None]) -> TaskResult:
        if invoke:
            return invoke(kind, request, validate)
        if kind == 'fact-review':
            return run_task(store, request, fact_prov, fact_cfg, validate=validate)
        return run_task(store, request, extract_prov, extract_cfg, validate=validate)

    existing_fact_keys = {
        (f.get('entity_id'), f.get('predicate'), f.get('holder'))
        for f in (package.get('facts') or ())
        if isinstance(f, dict)
    }
    setting_entity_ids = {
        s.get('card_id')
        for s in (package.get('settings') or ())
        if isinstance(s, dict) and s.get('card_id')
    }
    from nw.context.transient_cast import unregistered_cast_ids
    local_ids = unregistered_cast_ids(package.get('settings') or ())

    def checked_operations(output: dict) -> list[dict]:
        raw_ops = output.get('operations') if isinstance(output, dict) else None
        if not store.test_mode and extract_prov.name != 'fake' and not isinstance(raw_ops, list) and isinstance(output, dict):
            for alt_k in ('facts', 'changes', 'updates', 'deltas'):
                if isinstance(output.get(alt_k), list):
                    raw_ops = output[alt_k]
                    break
        if not store.test_mode and extract_prov.name != 'fake' and isinstance(raw_ops, list):
            op_map = {'add': 'set', 'create': 'set', 'update': 'set', 'upsert': 'set', 'modify': 'set', 'delete': 'unset', 'remove': 'unset'}
            coerced_ops = []
            max_end = max(1, len(draft.text))
            for item in raw_ops:
                if not isinstance(item, dict):
                    continue
                op_d = dict(item)
                if isinstance(op_d.get('fact'), dict):
                    f = op_d.pop('fact')
                    op_d.setdefault('entity_id', f.get('entity_id') or f.get('subject') or f.get('character_id'))
                    op_d.setdefault('predicate', f.get('predicate') or f.get('category') or 'status')
                    op_d.setdefault('new_value', f.get('new_value') or f.get('object') or f.get('statement') or f.get('value'))
                    if isinstance(f.get('evidence'), dict) and not op_d.get('evidence'):
                        op_d['evidence'] = f['evidence']
                raw_op = str(op_d.get('op') or 'set').strip().lower()
                op_d['op'] = op_map.get(raw_op, raw_op)
                op_d.setdefault('entity_id', op_d.get('subject') or (next(iter(setting_entity_ids), 'world_1')))
                op_d.setdefault('predicate', 'status')
                op_d.setdefault('holder', 'WORLD')
                op_d.setdefault('claim', 'fact')
                op_d.setdefault('story_order', manifest['story_order'])
                op_d.setdefault('disclosure_order', list(manifest['disclosure_order']))
                if 'expected_old' not in op_d:
                    op_d['expected_old'] = None
                if 'new_value' not in op_d and op_d['op'] != 'unset':
                    op_d['new_value'] = op_d.get('value') or op_d.get('statement') or ''
                raw_ev = op_d.get('evidence')
                if isinstance(raw_ev, list) and raw_ev and isinstance(raw_ev[0], dict):
                    raw_ev = raw_ev[0]
                ev = dict(raw_ev) if isinstance(raw_ev, dict) else dict(evidence_format)
                ev['draft_id'] = evidence_format['draft_id']
                ev['text_sha256'] = evidence_format['text_sha256']
                s_pos = int(ev.get('start', 0)) if isinstance(ev.get('start'), int) else 0
                e_pos = int(ev.get('end', min(120, max_end))) if isinstance(ev.get('end'), int) else min(120, max_end)
                s_pos = max(0, min(s_pos, max_end - 1))
                e_pos = max(s_pos + 1, min(e_pos, max_end))
                ev['start'], ev['end'] = s_pos, e_pos
                clean_op = {
                    'op': op_d['op'],
                    'entity_id': op_d['entity_id'],
                    'predicate': op_d['predicate'],
                    'holder': op_d['holder'],
                    'claim': op_d['claim'],
                    'story_order': op_d['story_order'],
                    'disclosure_order': op_d['disclosure_order'],
                    'expected_old': op_d['expected_old'],
                    'new_value': None if op_d['op'] in ('unset', 'remove_relation') else op_d['new_value'],
                    'evidence': ev,
                }
                coerced_ops.append(clean_op)
            raw_ops = coerced_ops
        operations = _operations(raw_ops, draft, manifest)
        if any(op['entity_id'] in local_ids or op['holder'] in local_ids for op in operations):
            raise ValueError('临时编号未关联人物卡，请按正文证据核对实际结果及获知者。')
        if not store.test_mode:
            normalized = []
            for op in operations:
                key = (op.get('entity_id'), op.get('predicate'), op.get('holder'))
                if (
                    op.get('op') == 'set'
                    and key not in existing_fact_keys
                    and op.get('expected_old') is not None
                    and op.get('entity_id') in setting_entity_ids
                ):
                    op = {**op, 'expected_old': None}
                normalized.append(op)
            operations = normalized
        check_state_audience(operations, package.get('reader_only_spans', []))
        return operations

    result = dispatch('extract', TaskRequest(extraction_id, project_id, 'state_extract', manifest_id,
                                            {'messages': messages}, budget_id), checked_operations)
    if result.validation != 'VALID':
        raise ValueError(f'State extraction {result.status}/{result.validation}: {result.id}')
    operations = checked_operations(result.parsed)
    review_package = {**frozen_input, 'candidate_operations': operations, 'extraction_task_id': result.id}
    from nw.materials.cast_appearances import FACT_REVIEW_PROMPT, review_candidates
    candidates = review_candidates(package.get('settings') or [], scene_card_id, draft.text)
    if candidates:
        review_package['cast_to_check'] = candidates
    fact_format = FACT_REVIEW_PROMPT if candidates else '只输出 JSON {"findings":[]}。'
    review_messages = [{'role': 'system', 'content': (
        '独立核对正文与候选变更。无问题时 findings 为空数组。'
        '每条问题必须严格包含字段：code、severity（hard/soft/info）、target_ref、evidence、explanation、suggested_action、status。'
        '格式铁律：target_ref 必须原样复制输入中的 target_ref 对象（含 kind、id、version、sha256，严禁写成字符串）；'
        'evidence 必须为非空数组且每项遵循输入 evidence_format（含 draft_id、text_sha256、start、end 正文半开区间，严禁写成字符串）；'
        'status 用 "OPEN"；正文未支持的事实用 severity="hard"。'
        '口径铁律：若 context.facts 中尚无同 (entity_id, predicate, holder) 记录，则候选操作填写 expected_old=null 是完全合规的首次建账（即使 settings 卡片已有初始描写，也不得因 expected_old=null 报错）。\n'
        + NON_PROSE_BOUNDARY + '\n' + REFERENCE_READING
        + (' 独立核对 material_hypotheses 中的目标和引用。方案、前次意见或标签均不能证明变化发生。'
           if material_note else '') + genre_note + material_prompt + '\n' + fact_format)},
        {'role': 'user', 'content': canonical(review_package)}]
    review_manifest_id = f'delta-review-manifest:{manifest_id}{suffix}'
    if invoke is None or not store.connection.execute(
            'SELECT 1 FROM input_manifests WHERE id=?', (review_manifest_id,)).fetchone():
        params, _ = prepare_call(store, budget_id, fact_prov.name, fact_cfg.params, review_messages)
        freeze_manifest(store, InputManifest(review_manifest_id, 'fact_review',
            model_settings(fact_prov, fact_cfg.model, params, 'fact-review-v1'), content_sha256(review_package),
            branch_id=manifest['branch_id'], state_revision=manifest['state_revision'],
            story_order=manifest['story_order'], disclosure_order=position(manifest['disclosure_order'])), review_package)
    review_id = f'delta-review:{manifest_id}{suffix}'
    review = dispatch('fact-review', TaskRequest(review_id, project_id, 'fact_review', review_manifest_id,
                                                  {'messages': review_messages}, budget_id),
                      lambda output: _findings(output['findings'], draft))
    if review.validation != 'VALID':
        raise ValueError(f'Fact review {review.status}/{review.validation}: {review.id}')
    delta_id = f'delta:{manifest_id}{suffix}'
    return save_delta(store, delta_id, draft.id, manifest_id, operations,
                      findings=review.parsed['findings'], extraction_task_id=result.id, review_task_id=review.id)
