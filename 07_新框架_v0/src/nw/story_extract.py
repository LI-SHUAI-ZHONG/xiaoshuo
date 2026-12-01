"""Construct the versioned input shared by standalone and scheduled extraction."""
from dataclasses import asdict, replace
from typing import Callable

from nw.call_budget import create_budget, prepare_call, read_budget
from nw.call_control import model_settings
from nw.config import Config, resolve_stage_runtime
from nw.llm.base import LLMProvider
from nw.materials.steps.state_extract import MATERIAL as STATE_EXTRACT_MATERIAL
from nw.materials.phase_routes import REFERENCE_READING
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
    from nw.step_materials_reader import retrieve_step_materials
    update_mats = retrieve_step_materials(
        store.directory.parent,
        'review_and_update',
        '状态 关系 知情 更新 后果',
        functional_hint='状态与关系更新规则',
        limit=3,
        test_mode=store.test_mode,
    )
    if update_mats:
        mat_lines = ['\n【本步状态与关系更新参考资料（按需参考）】']
        for item in update_mats:
            mat_lines.append(f'- 【{item["key"]}】{item["excerpt"]}')
        material_prompt += '\n' + '\n'.join(mat_lines)
    genre_note = ''
    if package.get('genre_ids'):
        from nw.studio.craft_materials import acceptance_genre_guidance
        if g := acceptance_genre_guidance(package['genre_ids']):
            genre_note = ' ' + g
    context = {key: value for key, value in package.items() if key not in ('state_extract_material', 'genre_ids')}
    frozen_input = {'draft': asdict(draft), 'target_ref': asdict(draft_ref(draft)), 'context': context,
                    'evidence_format': evidence_format,
                    'story_order': manifest['story_order'], 'disclosure_order': manifest['disclosure_order']}
    material_note = (' material_hypotheses 是待核对的设计目标。仅提取正文确实支持的变化，'
                     '用目标中的实体 ID、predicate、holder 和前后值定位，缺乏支持时省略。'
                     if package.get('material_hypotheses') else '')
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
        ' 伏笔/承诺变更须遵守：顺口提及不等于实质推进（可写 action_kind="mention"）；'
        '仅新增线索、升级风险或改变结论才算实质推进（action_kind="advance"）；'
        '数值资源变更须确保期初+正文增减=期末平账。'
        ' 若正文明确写出主要人物经历事件后的情绪/心境显著转变或章末情绪余波，请额外提取一条 '
        'predicate="mood"、entity_id 与 holder 均为该人物 ID、claim="fact" 的操作，'
        '用简短中文概括其章末心情并附正文证据区间，供下一章继承初始心情。'
    )
    messages = [{'role': 'system', 'content': (
        '只输出 JSON {"operations":[]}。逐项提供 op、entity_id、predicate、holder、claim、story_order、'
        'disclosure_order、expected_old、new_value、evidence。证据用正文 Unicode 半开区间。'
        '未发生的计划、人物说辞和误信不得写成 WORLD 事实。' + promise_law_note + '\n' + REFERENCE_READING +
        ('按 reader_only_spans 给定的受众核对正文原句。听见某人的说法只证明听到了这句话。'
         '私人判断、听者所信与已经证实的事实分别记录。'
         if any('holders' in span for span in package.get('reader_only_spans', [])) else '') +
        material_note + genre_note + material_prompt + reconcile_note
        + (step_reading_prompt('review_and_update') if store.require_project_card else ''))},
        {'role': 'user', 'content': canonical(frozen_input)}]
    suffix = f':{attempt_suffix}' if attempt_suffix else ''
    extraction_id = f'delta-extract:{manifest_id}{suffix}'
    extract_cfg, extract_prov = resolve_stage_runtime(config, provider, 'state_extract')
    fact_cfg, fact_prov = resolve_stage_runtime(config, provider, 'fact_review')

    def dispatch(kind: str, request: TaskRequest, validate: Callable[[dict], None]) -> TaskResult:
        if invoke:
            return invoke(kind, request, validate)
        if kind == 'fact-review':
            return run_task(store, request, fact_prov, fact_cfg, validate=validate)
        return run_task(store, request, extract_prov, extract_cfg, validate=validate)

    def checked_operations(output: dict) -> list[dict]:
        operations = _operations(output['operations'], draft, manifest)
        check_state_audience(operations, package.get('reader_only_spans', []))
        return operations

    result = dispatch('extract', TaskRequest(extraction_id, project_id, 'state_extract', manifest_id,
                                            {'messages': messages}, budget_id), checked_operations)
    if result.validation != 'VALID':
        raise ValueError(f'State extraction {result.status}/{result.validation}: {result.id}')
    operations = checked_operations(result.parsed)
    review_package = {**frozen_input, 'candidate_operations': operations, 'extraction_task_id': result.id}
    review_messages = [{'role': 'system', 'content': (
        '独立核对正文与候选变更。只输出 JSON {"findings":[]}。问题需含 code、severity（hard/soft/info）、'
        'target_ref、evidence、explanation、suggested_action、status。问题用 OPEN，正文未支持的事实用 hard。\n'
        + REFERENCE_READING
        + (' 独立核对 material_hypotheses 中的目标和引用。方案、前次意见或标签均不能证明变化发生。'
           if material_note else '') + genre_note + material_prompt)},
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
