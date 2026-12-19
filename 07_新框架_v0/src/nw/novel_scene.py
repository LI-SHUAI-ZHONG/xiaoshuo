
"""Build, draft, review, and extract one scene within a pinned novel job."""
from dataclasses import asdict, replace
import json
from typing import Callable

from nw.call_budget import BudgetExceeded, prepare_call, read_budget
from nw.call_control import model_settings
from nw.cards import eligible_rule_refs
from nw.context.story import WRITE_PROMPT, StoryScope, build_story_context, scene_scope
from nw.context.world_visibility import writer_inputs
from nw.llm.base import GenResult
from nw.materials.binding import verify_materials
from nw.materials.evidence import review_result as _base_review_result, scene_materials, state_hypotheses
from nw.materials.narration_review import reader_spans
from nw.materials.steps.review import MATERIAL as REVIEW_MATERIAL
from nw.materials.steps.writing import MATERIAL as WRITING_MATERIAL
from nw.length_plan import scene_length_feedback
from nw.models import Draft, Run
from nw.scene_messages import REVIEW_PROMPT, REVISE_PROMPT, draft_messages
from nw.scene_capacity import SceneCapacity
from nw.novel_calls import JobCalls, call_id
from nw.novel_store import JobPaused
from nw.store import now
from nw.story_delta import (candidate_projection_digest, check_delta, draft_ref, manifest_refs, read_delta)
from nw.story_extract import freeze_delta_input, prepare_delta
from nw.story_models import CardRef, StateDelta
from nw.studio.craft_materials import design_genre_ids
from nw.task_models import InputManifest, TaskRequest, TaskResult, canonical, content_sha256
from nw.tasks import freeze_manifest

CORE_PREDICATES = frozenset({'core_goal', 'protagonist_goal', 'world_rule', 'pov', 'ending', 'ending_promise',
                            'alive', 'death', 'life_status', '生死', '核心目标', '世界规则', '终局承诺', '视角'})


def _settings(calls: JobCalls, prompt_version: str, messages: list[dict]) -> dict:
    try:
        params, _ = prepare_call(calls.journal.store, calls.journal.id, calls.provider.name, calls.config.params, messages,
                                 context_window_tokens=getattr(calls.config, 'context_window_tokens', None))
    except BudgetExceeded as exc:
        stage = {'novel-review-v1': '审稿', 'novel-revise-v1': '修订', 'story-write-v1': '写作'}.get(
            prompt_version, prompt_version)
        chars = sum(len(message['content']) for message in messages)
        limit = read_budget(calls.journal.store, calls.journal.id).context_char_limit
        raise BudgetExceeded(f'{exc}。{stage}实际输入 {chars} 字符，任务上限 {limit}，模型 {calls.config.model}。'
                             '请拆分场景或在核对窗口后调整预算。') from exc
    return model_settings(calls.provider, calls.config.model, params, prompt_version)


def _inputs(calls: JobCalls, scene: str, chain: tuple[tuple[str, str], ...]) -> dict:
    j = calls.journal
    key = f'scene:{scene}:select'
    j.check_active(key)
    row = j.latest(key)
    if row is None:
        explicit = j.request['scene_scopes'].get(scene)
        scope = (StoryScope(j.head.branch_id, j.head.revision, **explicit) if explicit
                 else scene_scope(j.store, scene, j.head.branch_id))
        limit = read_budget(j.store, j.id).context_char_limit
        capacity = SceneCapacity(calls, scene, chain)
        work = build_story_context(j.store, scene, scope, limit, candidate_refs=chain, base_prompt=WRITE_PROMPT,
                                   validate_capacity=capacity.check)
        capacity_report = capacity.check(work.prompt, work.package, set(work.writing_source_keys))
        capacity_report['omitted_optional_groups'] = list(work.omitted_optional_groups)
        digest = candidate_projection_digest(j.store, j.head, chain, scene) if chain else None
        write_calls = calls.for_stage('write')
        from nw.context.briefing_compiler import compile_writer_briefing, should_use_natural_briefing
        use_natural = should_use_natural_briefing(write_calls.provider.name, write_calls.config, store=j.store)
        user_content = compile_writer_briefing(work.package, char_limit=limit) if use_natural else canonical(work.package)
        messages = [{'role': 'system', 'content': work.prompt}, {'role': 'user', 'content': user_content}]
        manifest = InputManifest(
            f'{j.id}:{key}', 'write', _settings(write_calls, 'story-write-v1', messages), content_sha256(work.package),
            brief_ref=work.brief_ref, card_refs=work.card_refs, source_refs=work.source_refs,
            branch_id=scope.branch_id, state_revision=scope.revision, story_order=scope.story_order,
            disclosure_order=work.disclosure, predecessor_drafts=work.predecessor_drafts,
            dependency_refs=work.dependency_refs, candidate_delta_refs=chain, candidate_projection_sha256=digest,
            selection=work.selection, novel_job_id=j.id, material_design_sha256=work.material_design_sha256)
        from nw.project_card import project_card_reference, reference_genre_ids
        genre_ids = (
            design_genre_ids(scene_materials(j.store, scene))
            or reference_genre_ids(project_card_reference(j.store) or {})
        )
        material_prompts = {} if j.store.require_project_card else {
            'writing_material': WRITING_MATERIAL, 'review_material': REVIEW_MATERIAL,
        }
        row = j.reserve(key, {'package': work.package, 'manifest': asdict(manifest), 'messages': messages,
                              'natural_briefing': use_natural,
                              **material_prompts,
                              'writing_source_keys': list(work.writing_source_keys), 'capacity_preflight': capacity_report,
                              **({'genre_ids': genre_ids} if genre_ids else {})})
    frozen = row['input']
    manifest = frozen['manifest']
    if manifest['candidate_delta_refs'] != [list(ref) for ref in chain] or (
            chain and candidate_projection_digest(j.store, j.head, chain, scene) != manifest['candidate_projection_sha256']):
        raise JobPaused('STALE', key, 'STALE_CANDIDATE_PROJECTION', scene_id=scene)
    _verify_context(calls, key, scene, manifest)
    if row['status'] != 'DONE':
        j.result(key, 'DONE', {'selection': manifest['selection'], 'candidate_delta_refs': manifest['candidate_delta_refs'],
                               'context_sha256': manifest['context_sha256']})
    return writer_inputs(frozen, read_budget(j.store, j.id).context_char_limit)


def _verify_context(calls: JobCalls, key: str, scene: str, manifest: dict) -> None:
    j = calls.journal
    j.check_active(key)
    design = scene_materials(j.store, scene)
    if design.get('work_session'):
        from nw.production_methods.selection import verify_sources
        verify_sources(j.store,design['work_session'])
    if manifest.get('material_design_sha256') != (content_sha256(design) if design else None):
        raise ValueError('STALE_MATERIAL: approved scene design changed')
    verify_materials(j.store.directory.parent, design.get('materials', ()))
    manifest_refs(j.store, manifest, scene)
    selected = {CardRef(**ref) for ref in manifest['selection']['selected_refs']}
    if selected and not selected <= set(eligible_rule_refs(j.store)):
        raise JobPaused('STALE', key, 'STALE_METHOD_VERSION', scene_id=scene)



def _review_chapter_sources(store, manifest: dict, scene_id: str) -> tuple[list[dict], list[dict]]:
    """Read only this chapter's approved outline, at the revision that supplied the draft."""
    from nw.cards import card_input_ref
    from nw.story_models import StateHead
    from nw.workflow_v2 import _active_cards

    branch = manifest.get('branch_id')
    revision = manifest.get('state_revision')
    if not branch or revision is None:
        return [], []
    from nw.context.chapter_handoff import EDITOR_FIELDS, chapter_scene_indices
    scene = store.get('scene', scene_id)
    chapter = store.get('chapter', scene.chapter_id)
    active = _active_cards(store, StateHead(branch, revision))
    indices = chapter_scene_indices(store, scene, active)
    # In a split chapter the final call alone can be checked against the chapter outcome.
    if scene.index != max(indices):
        return [], []
    outlines, refs = [], []
    for card in active:
        if card['kind'] != 'volume':
            continue
        for row in card['body'].get('detailed_chapters') or ():
            if not isinstance(row, dict) or str(row.get('chapter_index')) != str(chapter.index):
                continue
            fields = {key: row[key] for key, _ in EDITOR_FIELDS if row.get(key)
                      and (len(indices) == 1 or key == 'chapter_gain_or_shift')}
            if fields:
                ref = asdict(card_input_ref(card))
                outlines.append({'volume': ref['id'], 'version': ref['version'],
                                 'chapter_index': chapter.index, **fields})
                if ref not in refs:
                    refs.append(ref)
    return outlines, refs


def _run_prose_reading(calls: JobCalls, step_key: str, scene: str, frozen: dict, draft: Draft,
                       verify: Callable[[], None]) -> dict:
    from nw.prose_reading import read_opinions, reading_messages
    stage = calls.for_stage('review')
    previous = [{'source': it['source'], 'text': it['text']} for it in frozen['package'].get('items', [])
                if str(it.get('source', '')).startswith('previous:') and it.get('text')]
    def prepare() -> dict:
        messages = reading_messages(draft.text, previous)
        package = {'items': previous, 'draft_ref': asdict(draft_ref(draft))}
        manifest = {**frozen['manifest'], 'purpose': 'review', 'context_sha256': content_sha256(package),
                    'settings': _settings(stage, 'novel-prose-reading-v1', messages),
                    'dependency_refs': [*frozen['manifest']['dependency_refs'], asdict(draft_ref(draft))]}
        return {'manifest': manifest, 'package': package, 'messages': messages, 'target_draft': asdict(draft_ref(draft))}
    _, _, reading = stage.run(step_key, scene, prepare, lambda run: read_opinions(run, draft.text, previous), verify=verify)
    return {key: reading[key] for key in ('run_id', 'issues', 'unlocated') if key in reading}


def _draft_input(calls: JobCalls, frozen: dict, purpose: str, draft: Draft, review: dict | None,
                 *, contract: dict | None = None, length_feedback: list[str] | None = None,
                 pre_review_note: str = '', revision_diff_note: str = '', literary_reading: dict | None = None) -> dict:
    from nw.craft_specs import load_all_craft_specs
    from nw.context.chapter_handoff import directed_scene

    package = frozen['package']
    scene = directed_scene(package)
    outline_items, outline_refs = _review_chapter_sources(calls.journal.store, frozen['manifest'], draft.scene_id)
    if outline_items:
        package = {**package, 'approved_review_chapter_outlines': outline_items}
    material = frozen.get('review_material' if purpose == 'review' else 'writing_material', '')
    live_specs = None if scene else load_all_craft_specs(calls.journal.store)
    if purpose == 'review':
        if literary_reading:
            package = {**package, 'literary_reading': literary_reading}
        blind_step = calls.journal.latest(f'scene:{draft.scene_id}:step5b-subtract')
        blind_result = (blind_step or {}).get('output') or {}
        if blind_result.get('draft_id') == draft.id and blind_result.get('editor_handoff'):
            package = {**package, 'blind_editor_handoff': blind_result['editor_handoff']}
    if purpose == 'review':
        from nw.world_handoff import review_sources
        if references := review_sources(calls.journal.store, draft.text):
            pre_review_note = '\n'.join([pre_review_note, '【与本章有关的核对方法，事实依本书原件】', *references]).strip()
    if purpose == 'review' and not scene:
        # The directed scene already brings its own cast, knowledge and result.
        # Generic genre lookups only help older tasks that lack this evidence.
        from nw.step_materials_reader import retrieve_step_materials, step_reading_prompt
        if calls.journal.store.require_project_card:
            pre_review_note += step_reading_prompt('review_and_update')
        from nw.production_methods.sources import step_deconstruct_references, step_method_references
        from nw.project_card import reference_combo_id, reference_combo_playbook, reference_genre_ids
        reference = next((json.loads(item['text']) for item in package['items']
                          if item['source'] == 'project_card_reference'), {})
        rev_genres = reference_genre_ids(reference) or list(frozen.get('genre_ids') or ())
        rev_combo_id = reference_combo_id(reference)
        rev_combo_profile = (reference.get('card') or {}).get('combo_profile') if isinstance(reference, dict) else None
        rev_playbook = reference_combo_playbook(reference)
        if not rev_playbook and (reference or rev_genres):
            from nw.studio.combo_playbooks import resolve_runtime_combo_playbook
            rev_playbook = resolve_runtime_combo_playbook(
                reference if isinstance(reference, dict) and reference else None,
                {'genre_ids': rev_genres} if rev_genres else None,
            )
        if rev_playbook:
            from nw.narrative_paradigms import STAGE_ENGINES
            from nw.studio.combo_playbooks import format_playbook_for_step
            _rev_sc_body = next(
                (json.loads(item['text']) for item in package['items']
                 if str(item.get('source') or '').startswith('scene:') and item.get('text')),
                {},
            )
            _rev_se_id = str((_rev_sc_body if isinstance(_rev_sc_body, dict) else {}).get('stage_engine') or '').strip().upper()
            _rev_np = str((_rev_sc_body if isinstance(_rev_sc_body, dict) else {}).get('narrative_person') or '').strip()
            _rev_se = STAGE_ENGINES.get(_rev_se_id) if _rev_se_id else None
            _rev_ctx = ' '.join(
                str(_rev_sc_body.get(k) or '')[:260]
                for k in ('title', 'chapter_synopsis', 'core_event', 'chapter_hook')
                if isinstance(_rev_sc_body, dict) and _rev_sc_body.get(k)
            )
            pb_qa_txt = format_playbook_for_step(
                rev_playbook,
                'review_and_update',
                stage_engine=_rev_se,
                context_text=_rev_ctx,
                narrative_person=_rev_np,
            )
            if pb_qa_txt:
                pre_review_note = (pb_qa_txt + '\n' + pre_review_note).strip()
        rev_mats = retrieve_step_materials(
            calls.journal.store.directory.parent,
            'review_and_update',
            '生命力 演变必须有过程 铺垫 配角工具化 道德判断认同 禁止他心想 对话潜台词 配角行动来源 角色变化 剧情完成度',
            functional_hint='剧情与人物一致性核查',
            limit=2,
            test_mode=calls.journal.store.test_mode,
            purify=True, for_author=True,
            genre_ids=rev_genres,
            combo_profile=rev_combo_profile if isinstance(rev_combo_profile, dict) else None,
        )
        # L7 fix: also retrieve from `06_审稿与更新/视角与知情边界核查.jsonl` (lean cap to keep Step 6 crisp!)
        pov_rev_mats = retrieve_step_materials(
            calls.journal.store.directory.parent,
            'review_and_update',
            '视角 知情 边界 信息 披露 盲区',
            functional_hint='视角与知情边界核查',
            limit=1,
            test_mode=calls.journal.store.test_mode,
            purify=True, for_author=True,
            genre_ids=rev_genres,
            combo_profile=rev_combo_profile if isinstance(rev_combo_profile, dict) else None,
        )
        seen_rev_keys = {str(x.get('key') or '') for x in rev_mats}
        for pm in pov_rev_mats:
            pk = str(pm.get('key') or '')
            if pk not in seen_rev_keys:
                rev_mats.append(pm)
                seen_rev_keys.add(pk)
        rev_meth = step_method_references(
            calls.journal.store.directory.parent, 'review_and_update',
            rev_genres, combo_id=rev_combo_id or None, limit=1,
        )
        if not rev_meth and rev_combo_id and rev_genres:
            rev_meth = step_method_references(
                calls.journal.store.directory.parent, 'review_and_update',
                rev_genres, combo_id=None, limit=1,
            )
        rev_mats.extend(rev_meth)
        rev_decon = step_deconstruct_references(
            calls.journal.store.directory.parent, 'review_and_update',
            rev_genres, combo_id=rev_combo_id or None, limit=1,
        )
        if not rev_decon and rev_combo_id and rev_genres:
            rev_decon = step_deconstruct_references(
                calls.journal.store.directory.parent, 'review_and_update',
                rev_genres, combo_id=None, limit=1,
            )
        rev_mats.extend(rev_decon)
        if rev_mats:
            lines = ['\n【本步审稿参考资料（按需参考，无需交回执）】']
            for item in rev_mats:
                lines.append(f'- 【{item["key"]}】{item["excerpt"]}')
            pre_review_note = (pre_review_note + '\n' + '\n'.join(lines)).strip()
    from nw.context.briefing_compiler import should_use_natural_briefing
    stage_calls = calls.for_stage(purpose)
    use_natural = should_use_natural_briefing(stage_calls.provider.name, stage_calls.config, store=calls.journal.store)
    messages, version = draft_messages(package, purpose, draft, review, contract, material,
                                       frozen.get('writing_source_keys', ()), length_feedback,
                                       genre_ids=frozen.get('genre_ids'),
                                       craft_specs=live_specs,
                                       pre_review_note=pre_review_note,
                                       revision_diff_note=revision_diff_note,
                                       use_natural_briefing=use_natural)
    if purpose == 'review' and not scene and stage_calls.provider.name != 'fake' and messages and messages[-1].get('role') == 'user':
        cur_rev_u = str(messages[-1].get('content') or '')
        if not cur_rev_u.lstrip().startswith('{'):
            messages = [dict(m) for m in messages]
            messages[-1]['content'] = (
                cur_rev_u.rstrip()
                + '\n\n【严格输出格式要求】你是独立审稿主编，严禁重写、改写、扩写或输出带 [P编号] 的正文段落！'
                + '请直接输出单个合法 JSON 对象（以 `{` 开头、以 `}` 结尾）：'
                + '{"recommendation":"pass或revise","verdict":"PASS_UNTOUCHED或NEEDS_SURGICAL_FIX","notes":"编辑结论","core_changes":[],"repair_scope":"local或structural或chapter_card","target_paragraphs":[0基段落号],"issues":[{"flaw_type":"","excerpt_anchor":"待改正文原句","reader_evidence":"判重复时引用另一处正文，可省略","diagnosis":""}]}。'
                + ('如对独立读者的具体意见主张保留，可另加 reading_responses，按该节列出的格式说明。'
                   if (literary_reading or {}).get('issues') else '')
            )
    dependencies = [*frozen['manifest']['dependency_refs'], asdict(draft_ref(draft))]
    dependencies.extend(ref for ref in outline_refs if ref not in dependencies)
    if contract and 'comparison' in contract and contract['comparison']['ref'] not in dependencies:
        dependencies.append(contract['comparison']['ref'])
    for check in contract['checks'] if contract else ():
        if 'character_card' in check and check['character_card']['ref'] not in dependencies:
            dependencies.append(check['character_card']['ref'])
    manifest = {**frozen['manifest'], 'purpose': purpose, 'context_sha256': content_sha256(package),
                'settings': _settings(stage_calls, version, messages),
                'dependency_refs': dependencies}
    return {'manifest': manifest, 'messages': messages, 'package': package,
            'target_draft': asdict(draft_ref(draft))}


def _spot_fix_revise(calls: JobCalls, step_key: str, scene: str, frozen: dict, draft: Draft,
                     plan: dict, instruction: str, verify: Callable[[], None],
                     *, pre_report: dict | None = None, review: dict | None = None) -> tuple[Draft, dict] | None:
    """Execute host-bounded Spot-Fix local revision and persist a first-class revised Draft.

    Returns `(new_draft, splice_meta)` on success, or `None` if model JSON fails so caller
    cleanly falls back to full-scene revise without breaking the job.
    """
    from nw.call_control import send_model
    from nw.craft_specs import build_review_craft_guards, load_all_craft_specs
    from nw.spot_fix import apply_spot_fix_edits, build_spot_fix_messages, prescribe_spot_fix_remedies
    from nw.context.stage_briefings import editor_chapter_source_text, editor_issue_text, editor_local_source_notes, prose_issues_for_revision

    j = calls.journal
    step = j.latest(step_key)
    if step and step['status'] == 'DONE' and step['output'].get('draft_id'):
        return j.store.get('draft', step['output']['draft_id']), step['output'].get('spot_fix') or {}

    revise_calls = calls.for_stage('revise')
    live_specs = load_all_craft_specs(j.store)
    voice_guard = build_review_craft_guards(frozen['package'], specs=live_specs, max_chars=360)
    remedy_text, remedy_trace = '', []
    try:
        from nw.project_card import project_card_reference, reference_combo_id, reference_genre_ids
        from nw.project_paths import resolve_library_db_path
        _ref_sf = project_card_reference(j.store)
        _sf_genres = reference_genre_ids(_ref_sf) if _ref_sf else []
        _sf_combo = reference_combo_id(_ref_sf) or None
        _sf_lib = resolve_library_db_path(j.store)
        remedy_text, remedy_trace = prescribe_spot_fix_remedies(
            _sf_lib or (j.store.directory.parent / 'library' / 'library.db'),
            _sf_lib.parent.parent if _sf_lib is not None else j.store.directory.parent,
            instruction=instruction,
            pre_report=pre_report,
            genre_ids=_sf_genres,
            combo_id=_sf_combo,
            max_cards=2,
        )
    except Exception:
        remedy_text, remedy_trace = '', []
    outlines, outline_refs = _review_chapter_sources(j.store, frozen['manifest'], scene)
    package = {**frozen['package'], 'approved_review_chapter_outlines': outlines} if outlines else frozen['package']
    from nw.context.chapter_handoff import revision_package
    specific_issues = editor_issue_text({'issues': prose_issues_for_revision(review or {})})
    spot_messages = build_spot_fix_messages(
        draft.text,
        plan,
        instruction='\n\n'.join(filter(None, (instruction, specific_issues, editor_local_source_notes(package),
                                             editor_chapter_source_text(revision_package(package))))),
        mode='spot-fix',
        voice_guidance=voice_guard,
        remedy_cards_text=remedy_text,
    )
    for item in frozen['package']['items']:
        if item['source'] == 'project_card_reference':
            proj_block = ''
            try:
                parsed_proj = json.loads(item['text'])
                if isinstance(parsed_proj, dict):
                    from nw.context.stage_briefings import format_project_card_prose
                    proj_block = format_project_card_prose(
                        parsed_proj, include_instruction=False, compact_concept_guide=True,
                    )
            except (ValueError, TypeError):
                proj_block = ''
            if not proj_block:
                proj_block = '【本书项目卡】\n' + item['text']
            spot_messages[-1]['content'] = proj_block + '\n\n' + spot_messages[-1]['content']
            break
    verify()
    settings = _settings(revise_calls, 'novel-revise-v1', spot_messages)
    params = settings['params']
    live = revise_calls.provider.name != 'fake'
    gen = send_model(
        revise_calls.provider,
        spot_messages,
        revise_calls.config.model,
        params,
        allow_continuation=False,
        max_empty_retries=(2 if live else 0),
    )
    if gen.finish_reason != 'complete' or not gen.text.strip():
        return None
    try:
        spliced = apply_spot_fix_edits(draft.text, plan, gen.text)
    except (ValueError, RuntimeError):
        return None

    if step is None:
        step = j.reserve(step_key, {'source_draft_id': draft.id, 'mode': 'spot-fix', 'ranges': plan['ranges']})
    ident = call_id(j.id, step_key, step['attempt'])
    dependencies = [*frozen['manifest']['dependency_refs'], asdict(draft_ref(draft))]
    dependencies.extend(ref for ref in outline_refs if ref not in dependencies)
    manifest = replace(
        InputManifest(**frozen['manifest']),
        id=f'run:{ident}',
        purpose='revise',
        settings=settings,
        context_sha256=content_sha256(package),
        dependency_refs=tuple(dependencies),
    )
    if manifest.selection is not None:
        manifest = replace(manifest, selection={**manifest.selection, 'manifest_id': manifest.id})
    if not j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (manifest.id,)).fetchone():
        freeze_manifest(j.store, manifest, package)
    if j.store.connection.execute('SELECT id FROM runs WHERE id=?', (ident,)).fetchone() is None:
        j.store.add_run(Run(
            ident, scene, 'revise', revise_calls.provider.name, revise_calls.config.model,
            canonical(settings['params']),
            canonical({
                **settings,
                'messages': spot_messages,
                'manifest_id': manifest.id,
                'spot_fix': {
                    'source_draft_id': draft.id,
                    'applied_ranges': spliced['applied_ranges'],
                    'protected_intact': spliced['protected_intact'],
                },
            }),
            canonical(package), '', 'error', '{}', now(), '',
        ))
        _, new_draft = j.store.finish_run(ident, GenResult(
            text=spliced['text'],
            finish_reason='complete',
            usage=gen.usage,
            request_id=gen.request_id,
            raw={**(gen.raw if isinstance(gen.raw, dict) else {}), 'spot_fix': spliced},
        ))
    else:
        row = j.store.connection.execute('SELECT id FROM drafts WHERE run_id=?', (ident,)).fetchone()
        new_draft = j.store.get('draft', row['id']) if row else None
    if new_draft is None:
        return None
    j.result(step_key, 'DONE', {
        'run_id': ident,
        'draft_id': new_draft.id,
        'manifest_id': manifest.id,
        'spot_fix': {
            'applied_ranges': spliced['applied_ranges'],
            'protected_intact': spliced['protected_intact'],
            'delta_chars': spliced['delta_chars'],
            **({'remedy_trace': remedy_trace} if remedy_trace else {}),
        },
    })
    return new_draft, spliced


def _extract(calls: JobCalls, scene: str, draft: Draft, frozen: dict,
             material_review_run: str | None, hypotheses: list[dict], reader_only: list[dict],
             *, reconciliation_feedback: str = '', attempt_suffix: str = '') -> StateDelta:
    j = calls.journal
    suffix = f':{attempt_suffix}' if attempt_suffix else ''
    key = f'scene:{scene}:delta{suffix}'
    row = j.latest(key)
    if row and row['status'] == 'DONE':
        return read_delta(j.store, row['output']['delta_id'])
    written = frozen['manifest']
    base_ident = f'{j.id}:scene:{scene}:delta'
    scope = {'id': base_ident, 'branch_id': j.head.branch_id, 'base_revision': j.head.revision,
             'story_order': written['story_order'], 'candidate_delta_refs': written['candidate_delta_refs']}
    if row is None:
        row = j.reserve(key, {'draft_id': draft.id, 'scope': scope, 'reconciliation': bool(reconciliation_feedback)})
    elif row['input']['draft_id'] != draft.id:
        raise JobPaused('STALE', key, 'STALE_DRAFT', scene_id=scene)
    scope = row['input']['scope']
    extract_calls = calls.for_stage('state_extract')
    fact_calls = calls.for_stage('fact_review')
    if not j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (base_ident,)).fetchone():
        settings = _settings(extract_calls, 'state-extract-v1', [])
        freeze_delta_input(j.store, draft.id, scope, settings, material_review_run=material_review_run,
                           material_hypotheses=hypotheses, reader_only_spans=reader_only,
                           genre_ids=frozen.get('genre_ids'))

    def invoke(kind: str, request: TaskRequest, validate: Callable[[dict], None]) -> TaskResult:
        task_key = f'{key}:{kind}'
        target_calls = fact_calls if kind == 'fact-review' else extract_calls
        req_to_send = request
        if target_calls.provider.name != 'fake' and isinstance(request.payload, dict) and isinstance(request.payload.get('messages'), list):
            msgs_c = [dict(m) for m in request.payload['messages']]
            if msgs_c and msgs_c[0].get('role') == 'system':
                cur_s = str(msgs_c[0].get('content') or '')
                if '【严格输出格式要求】' not in cur_s:
                    msgs_c[0]['content'] = (
                        cur_s.rstrip()
                        + '\n\n【严格输出格式要求】你是状态与事实账本提取核验器，严禁续写、改写或扩写任何小说正文！'
                        + '请直接输出单个合法 JSON 对象（以 `{` 开头、以 `}` 结尾），严格沿用系统提示中指定的顶层字段名。'
                    )
                    req_to_send = replace(request, payload={**request.payload, 'messages': msgs_c})
        fix_task_key = f'{task_key}:jsonfix'
        existing_fix = j.latest(fix_task_key)
        if existing_fix is not None and existing_fix['status'] == 'DONE':
            return target_calls.task(fix_task_key, lambda: replace(req_to_send, id=f'{req_to_send.id}:jsonfix'), validate,
                                     verify=lambda: _verify_context(calls, fix_task_key, scene, frozen['manifest']))
        try:
            return target_calls.task(task_key, lambda: req_to_send, validate,
                                     verify=lambda: _verify_context(calls, task_key, scene, frozen['manifest']))
        except JobPaused as ext_exc:
            if target_calls.provider.name == 'fake' or 'FINISHED/INVALID' not in str(ext_exc):
                raise
            msgs_fix = [dict(m) for m in (req_to_send.payload.get('messages') or ())]
            if msgs_fix and msgs_fix[-1].get('role') == 'user':
                msgs_fix[-1]['content'] = (
                    str(msgs_fix[-1].get('content') or '')
                    + '\n【JSON 强制纠偏】上次回复误输出了小说续写正文或非 JSON 内容。此次严禁写小说正文，必须仅输出单个合法 JSON 对象（以 `{` 开头、`}` 结尾）！'
                )
            fix_req = replace(req_to_send, id=f'{req_to_send.id}:jsonfix', payload={**req_to_send.payload, 'messages': msgs_fix})
            return target_calls.task(fix_task_key, lambda: fix_req, validate,
                                     verify=lambda: _verify_context(calls, fix_task_key, scene, frozen['manifest']))

    delta = prepare_delta(
        j.store, draft.id, base_ident, calls.provider, calls.config, j.id,
        invoke=invoke,
        reconciliation_feedback=reconciliation_feedback,
        attempt_suffix=attempt_suffix,
    )
    j.result(key, 'DONE', {'delta_id': delta.id, 'sha256': delta.sha256, 'manifest_id': base_ident})
    return delta


def _core_gate(calls: JobCalls, decide: Callable, key: str, target: dict) -> None:
    choice = calls.journal.gate(key, target, decide, {'approve': 'novel_core', 'reject': 'novel_reject'})
    if choice['action'] == 'reject':
        raise JobPaused('REJECTED', key, 'CORE_CHANGE_REJECTED')


def _is_manual_author_draft(calls: JobCalls, draft: Draft | None) -> bool:
    if draft is None:
        return False
    run = calls.journal.store.get('run', draft.run_id)
    if run.provider != 'author':
        return False
    try:
        snap = json.loads(run.input_snapshot_json)
    except ValueError:
        return False
    return isinstance(snap, dict) and snap.get('source') == 'studio_manual_author'


def _pin_manual_draft(calls: JobCalls, scene: str, source_draft: Draft, frozen: dict) -> Draft:
    """Bind an author's manual prose to this job's frozen writing manifest before independent 16 review."""
    j = calls.journal
    key = f'scene:{scene}:manual-pin'
    step = j.latest(key)
    if step and step['status'] == 'DONE':
        return j.store.get('draft', step['output']['draft_id'])
    if step is None:
        step = j.reserve(key, {'source_draft_id': source_draft.id})
    ident = call_id(j.id, key, step['attempt'])
    manifest = replace(InputManifest(**frozen['manifest']), id=f'run:{ident}')
    if manifest.selection is not None:
        manifest = replace(manifest, selection={**manifest.selection, 'manifest_id': manifest.id})
    if not j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (manifest.id,)).fetchone():
        freeze_manifest(j.store, manifest, frozen['package'])
    existing_run = j.store.connection.execute('SELECT id FROM runs WHERE id=?', (ident,)).fetchone()
    if existing_run is None:
        j.store.add_run(Run(
            ident, scene, 'write', 'author', 'manual-studio', '{}',
            canonical({
                'manifest_id': manifest.id,
                'messages': frozen['messages'],
                'source': 'studio_manual_author',
                'source_draft_id': source_draft.id,
                'branch_id': j.head.branch_id,
            }),
            canonical(frozen['package']), '', 'error', '{}', now(), '',
        ))
        _, draft = j.store.finish_run(ident, GenResult(
            text=source_draft.text, finish_reason='complete',
            usage={'source': 'author'}, request_id=f'manual-pin:{ident}',
            raw={'author': True, 'source_draft_id': source_draft.id},
        ))
    else:
        draft_row = j.store.connection.execute('SELECT id FROM drafts WHERE run_id=?', (ident,)).fetchone()
        draft = j.store.get('draft', draft_row['id']) if draft_row else None
    if draft is None:
        raise JobPaused('BLOCKED', key, '无法为手动草稿绑定冻结写作清单')
    j.result(key, 'DONE', {'run_id': ident, 'draft_id': draft.id, 'manifest_id': manifest.id,
                           'source_draft_id': source_draft.id})
    return draft


def _run_sub5a_translation_plan(
    calls: JobCalls,
    step_key: str,
    scene: str,
    frozen: dict,
    verify: Callable[[], None],
) -> str:
    """Step 5A: Translate chapter beats & character state via 板块127 rules into a compact director cue.

    Checkpointed in the job Journal (`scene:{id}:translate_plan`) for durable resume.
    Preserves 100% of 5B's writing craft rules (`PRE_WRITE_CRAFT_GUIDE`, `voice_spec`,
    `expression_craft`, `attitude_matrix`, `kb_references`, `verified_excerpts`).
    Gracefully returns '' on parse/runtime issues so 5B drafting is never blocked.
    """
    from nw.call_control import send_model
    from nw.substep_pipeline import (
        build_sub5a_translation_messages,
        format_translation_plan_for_writer,
        parse_sub5a_translation_plan,
        should_use_substeps,
    )

    j = calls.journal
    write_calls = calls.for_stage('write')
    if not should_use_substeps(write_calls.provider.name, write_calls.config, store=j.store, request=j.request):
        return ''
    # When Step 4 already produced a full executable `chapter_script`, Step 5A translation is redundant — skip cleanly!
    for _pkg_item in (frozen.get('package', {}).get('items') or ()):
        if isinstance(_pkg_item, dict) and str(_pkg_item.get('source') or '').startswith('scene:'):
            try:
                _sc_parsed = json.loads(str(_pkg_item.get('text') or '{}'))
                if isinstance(_sc_parsed, dict) and isinstance(_sc_parsed.get('chapter_script'), list) and _sc_parsed['chapter_script']:
                    return ''
            except ValueError:
                pass
            break
    done = j.latest(step_key)
    if done and done['status'] == 'DONE' and isinstance(done.get('output'), dict):
        # Older 5A notes were generated from the original selection, which can
        # still contain future plans after the writing package was projected.
        source_hash = done['output'].get('context_sha256')
        if not source_hash:
            selection = j.latest(f'scene:{scene}:select')
            if selection:
                source_hash = selection['input']['manifest']['context_sha256']
        if source_hash and source_hash != frozen['manifest']['context_sha256']:
            return ''
        return str(done['output'].get('writer_block') or '')

    verify()
    user_brief = ''
    for m in reversed(frozen.get('messages') or ()):
        if isinstance(m, dict) and m.get('role') == 'user':
            user_brief = str(m.get('content') or '')
            break
    if not user_brief.strip():
        return ''

    plan_msgs = build_sub5a_translation_messages(
        user_brief,
        j.store.directory.parent,
        test_mode=j.store.test_mode,
    )
    row = j.reserve(step_key, {'scene_id': scene, 'messages_chars': sum(len(m['content']) for m in plan_msgs)})
    raw_text = ''
    try:
        base_params = dict(write_calls.config.params or {})
        cap_tok = min(int(base_params.get('max_tokens') or 3200), 3200)
        gen = send_model(
            write_calls.provider,
            plan_msgs,
            write_calls.config.model,
            {**base_params, 'max_tokens': cap_tok},
            allow_continuation=False,
            max_empty_retries=1,
        )
        raw_text = (getattr(gen, 'text', '') or '').strip()
        parsed_plan = parse_sub5a_translation_plan(raw_text)
        writer_block = format_translation_plan_for_writer(parsed_plan)
    except Exception:
        parsed_plan = None
        writer_block = ''
    j.result(step_key, 'DONE', {
        'parsed': parsed_plan,
        'writer_block': writer_block,
        'context_sha256': frozen['manifest']['context_sha256'],
        'sys_chars': len(plan_msgs[0]['content']) if plan_msgs else 0,
        'user_chars': len(plan_msgs[-1]['content']) if plan_msgs else 0,
        'raw_chars': len(raw_text),
        'attempt': row['attempt'],
    })
    return writer_block


def _run_step5b_blind_subtraction_pass(
    calls: JobCalls,
    step_key: str,
    scene: str,
    frozen: dict,
    draft: Draft,
    verify: Callable[[], None],
) -> Draft:
    """Step 5B: Dedicated zero-outline Blind Subtraction & De-Exposition surgical pass.

    Runs only on live providers (or when `config.enable_step5b_subtraction=True` in tests)
    and on complete drafts even when a recurring fault has no lexical signature.
    Anchored edits preserve untouched prose. Each accepted or omitted change is available to the final reader.
    """
    from nw.blind_reader_critic import run_blind_reader_regression_checks
    from nw.call_control import send_model
    from nw.first_principles_compiler import apply_blind_editor_changes, build_step5b_blind_subtraction_messages
    from nw.genre_kb_bridge import get_genre_diction_profile

    j = calls.journal
    revise_calls = calls.for_stage('revise')
    enabled = (
        revise_calls.provider.name != 'fake'
        or bool(getattr(calls.config, 'enable_step5b_subtraction', False))
    )
    if not enabled or not str(draft.text or '').strip():
        return draft

    step = j.latest(step_key)
    if step and step['status'] == 'DONE':
        out_did = (step.get('output') or {}).get('draft_id')
        if out_did:
            return j.store.get('draft', out_did)
        return draft
    next_attempt = 1
    if step and step['status'] == 'FAILED':
        if not revise_calls.retry_failed:
            raise revise_calls._blocked(step_key, str((step.get('output') or {}).get('reason') or 'step5b provider error'))
        next_attempt = int(step.get('attempt') or 1) + 1
        step = None

    # Resolve the actual viewpoint; only spellings already visible in the draft go to the blind editor.
    name_by_id = {}
    pov_ref = ''
    genre_ids = list(frozen.get('genre_ids') or ())
    for it in (frozen.get('package', {}).get('items') or ()):
        if not isinstance(it, dict):
            continue
        src = str(it.get('source') or '')
        if src.startswith('pov:'):
            pov_ref = src.partition(':')[2]
        elif src.startswith(('card:', 'character:', 'scene:')):
            try:
                cb = json.loads(str(it.get('text') or '{}'))
            except ValueError:
                continue
            if not isinstance(cb, dict):
                continue
            body = cb['body'] if isinstance(cb.get('body'), dict) else cb
            if src.startswith('scene:'):
                pov_ref = pov_ref or str(body.get('pov') or '')
            elif name := str(body.get('name') or '').strip():
                name_by_id[src.partition(':')[2]] = name
    pov_name = name_by_id.get(pov_ref, pov_ref if pov_ref and pov_ref in draft.text else '')
    source_names = tuple(dict.fromkeys(n for n in (*name_by_id.values(), pov_name) if n and n in draft.text))

    reg_before = run_blind_reader_regression_checks(
        draft.text, genre_ids=genre_ids or None, pov_name=pov_name, source_names=source_names,
    )
    blocking_issues = [
        it for it in (reg_before.get('issues') or ())
        if isinstance(it, dict) and it.get('severity') == 'review'
    ]
    try:
        dp = get_genre_diction_profile(genre_ids) if genre_ids else None
    except Exception:
        dp = None

    sub_messages = build_step5b_blind_subtraction_messages(
        draft.text,
        pov_name=pov_name,
        source_names=source_names,
        diction_profile=dp,
        detected_issues=blocking_issues,
    )
    verify()
    settings = _settings(revise_calls, 'novel-step5b-subtract-v2', sub_messages)
    live = revise_calls.provider.name != 'fake'
    try:
        gen = send_model(
            revise_calls.provider,
            sub_messages,
            revise_calls.config.model,
            settings['params'],
            allow_continuation=False,
            max_empty_retries=(1 if live else 0),
        )
    except Exception as exc:
        if step is None:
            step = j.reserve(step_key, {'source_draft_id': draft.id, 'mode': 'step5b-subtract', 'messages': sub_messages},
                             attempt=next_attempt)
        reason = f'step5b-subtract provider_error ({type(exc).__name__}): {exc}'
        j.result(step_key, 'FAILED', {'reason': reason, 'error_type': type(exc).__name__,
                                      'draft_id': draft.id, 'editor_handoff': [{'status': 'provider_error'}]})
        raise revise_calls._blocked(step_key, reason) from exc

    finish_reason = str(getattr(gen, 'finish_reason', '') or '')
    if finish_reason == 'error':
        if step is None:
            step = j.reserve(step_key, {'source_draft_id': draft.id, 'mode': 'step5b-subtract', 'messages': sub_messages},
                             attempt=next_attempt)
        raw_err = ''
        if isinstance(getattr(gen, 'raw', None), dict):
            raw_err = str(gen.raw.get('error') or '')[:160]
        reason = f'step5b-subtract provider_error (finish_reason=error{": " + raw_err if raw_err else ""})'
        j.result(step_key, 'FAILED', {'reason': reason, 'finish_reason': finish_reason,
                                      'draft_id': draft.id, 'editor_handoff': [{'status': 'provider_error'}]})
        raise revise_calls._blocked(step_key, reason)

    editor_reply = str(getattr(gen, 'text', '') or '').strip()
    try:
        pruned_text, handoff = apply_blind_editor_changes(draft.text, editor_reply, source_names=source_names)
    except (ValueError, TypeError):
        pruned_text = ''
        handoff = [{'status': 'unreadable_reply'}]
    orig_len = len(draft.text.strip())
    skip_reason = ''
    if finish_reason == 'complete' and pruned_text == draft.text:
        skip_reason = 'unchanged'
    elif (
        finish_reason != 'complete'
        or not pruned_text
        or pruned_text.lstrip().startswith('{')
    ):
        skip_reason = 'length_or_format_guard'
    if skip_reason:
        if step is None:
            step = j.reserve(step_key, {'source_draft_id': draft.id, 'mode': 'step5b-subtract-skipped',
                                        'messages': sub_messages}, attempt=next_attempt)
        if skip_reason != 'unchanged':
            handoff = [{**row, 'status': skip_reason} for row in handoff] or [{'status': skip_reason}]
        j.result(step_key, 'DONE', {'skipped': True, 'reason': skip_reason, 'draft_id': draft.id, 'editor_handoff': handoff,
                                    'candidate_text': editor_reply, 'finish_reason': finish_reason})
        return draft

    if step is None:
        step = j.reserve(step_key, {
            'source_draft_id': draft.id,
            'mode': 'step5b-subtract',
            'issues_count': len(blocking_issues),
        }, attempt=next_attempt)
    ident = call_id(j.id, step_key, step['attempt'])
    dependencies = [*frozen['manifest']['dependency_refs'], asdict(draft_ref(draft))]
    manifest = replace(
        InputManifest(**frozen['manifest']),
        id=f'run:{ident}',
        purpose='revise',
        settings=settings,
        dependency_refs=tuple(dependencies),
    )
    if manifest.selection is not None:
        manifest = replace(manifest, selection={**manifest.selection, 'manifest_id': manifest.id})
    if not j.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (manifest.id,)).fetchone():
        freeze_manifest(j.store, manifest, frozen['package'])
    if j.store.connection.execute('SELECT id FROM runs WHERE id=?', (ident,)).fetchone() is None:
        j.store.add_run(Run(
            ident, scene, 'revise', revise_calls.provider.name, revise_calls.config.model,
            canonical(settings['params']),
            canonical({
                **settings,
                'messages': sub_messages,
                'manifest_id': manifest.id,
                'step5b_subtraction': {
                    'source_draft_id': draft.id,
                    'orig_chars': orig_len,
                    'pruned_chars': len(pruned_text),
                    'issues_targeted': [it.get('code') for it in blocking_issues[:10]],
                },
            }),
            canonical(frozen['package']), '', 'error', '{}', now(), '',
        ))
        _, new_draft = j.store.finish_run(ident, GenResult(
            text=pruned_text,
            finish_reason='complete',
            usage=gen.usage,
            request_id=gen.request_id,
            raw={**(gen.raw if isinstance(gen.raw, dict) else {}), 'step5b_subtraction': True, 'editor_reply': editor_reply},
        ))
    else:
        row = j.store.connection.execute('SELECT id FROM drafts WHERE run_id=?', (ident,)).fetchone()
        new_draft = j.store.get('draft', row['id']) if row else None
    if new_draft is None:
        return draft
    j.result(step_key, 'DONE', {
        'run_id': ident,
        'draft_id': new_draft.id,
        'manifest_id': manifest.id,
        'orig_chars': orig_len,
        'pruned_chars': len(pruned_text),
        'editor_reply': editor_reply,
        'editor_handoff': handoff,
    })
    return new_draft


def _draft_with_kb_lookup(
    calls: JobCalls,
    step_key: str,
    scene: str,
    frozen: dict,
    verify: Callable[[], None],
) -> Draft:
    """Draft a chapter/scene with Step 5A 板块127 translation cue + mid-draft KB lookup (Option 1C).

    If the writer emits prose directly on turn 1, 0 extra KB calls are made.
    If the writer emits `{"kb_query": "..."}`, runs read-only retrieval against
    `05_写正文/` (at most MAX_KB_LOOKUPS rounds) and feeds the readable excerpts back
    without requiring citation paths or usage receipts.
    """
    from nw.writer_kb import MAX_KB_LOOKUPS, format_kb_lookup_reply, parse_kb_query, retrieve_writing_references

    write_calls = calls.for_stage('write')
    messages = [dict(m) for m in (frozen['messages'] or ())]
    # The translation helper checks for a non-empty script on the actual scene.
    # Old cards may have chapter_script=[] or mention that field in narrative text.
    sub5a_block = _run_sub5a_translation_plan(
        calls, f'scene:{scene}:translate_plan', scene, frozen, verify,
    )
    if sub5a_block and messages and messages[-1].get('role') == 'user':
        messages[-1] = {
            **messages[-1],
            'content': str(messages[-1].get('content') or '') + '\n\n' + sub5a_block,
        }
    workspace = calls.journal.store.directory.parent
    test_mode = calls.journal.store.test_mode
    ref_obj = next(
        (json.loads(item['text']) for item in (frozen.get('package', {}).get('items') or ())
         if isinstance(item, dict) and item.get('source') == 'project_card_reference'),
        {},
    )
    combo_prof = (ref_obj.get('card') or {}).get('combo_profile') if isinstance(ref_obj, dict) else None
    draft_genres = frozen.get('genre_ids') or ()

    for lookup_round in range(MAX_KB_LOOKUPS + 1):
        round_key = step_key if lookup_round == 0 else f'{step_key}:kb{lookup_round}'
        payload = (
            {**frozen, 'messages': messages}
            if (lookup_round > 0 or sub5a_block) else frozen
        )
        _, draft, _ = write_calls.run(round_key, scene, lambda p=payload: p, verify=verify)
        kb_req = parse_kb_query(draft.text)
        if kb_req is None or lookup_round >= MAX_KB_LOOKUPS:
            return draft
        items = retrieve_writing_references(
            workspace,
            kb_req['kb_query'],
            category=kb_req.get('category', ''),
            limit=3,
            test_mode=test_mode,
            genre_ids=draft_genres,
            combo_profile=combo_prof if isinstance(combo_prof, dict) else None,
        )
        messages = [
            *messages,
            {'role': 'assistant', 'content': draft.text},
            {'role': 'user', 'content': format_kb_lookup_reply(kb_req['kb_query'], items)},
        ]
    return draft


def scene_delta(calls: JobCalls, scene: str, chain: tuple[tuple[str, str], ...], decide: Callable) -> StateDelta:
    j = calls.journal
    prefix = f'scene:{scene}'
    frozen = _inputs(calls, scene, chain)
    prior = j.request['original_drafts'].get(scene)
    review = None
    prior_draft = j.store.get('draft', prior) if prior else None
    manual_prior = _is_manual_author_draft(calls, prior_draft)
    round_no = 0 if manual_prior else int(prior is not None)
    from nw.chapter_break import chapter_end
    ending = chapter_end(frozen['package'])
    max_revisions = read_budget(j.store, j.id).max_revisions
    draft = prior_draft
    def verify() -> None:
        _verify_context(calls, j.current_step or prefix, scene, frozen['manifest'])

    from nw.pre_review_gate import format_pre_review_rewrite_feedback, run_pre_review_gate
    from nw.spot_fix import compute_revision_diff, route_repair_scope

    pre_rewrote = False
    episode_baseline_draft: Draft | None = prior_draft if round_no > 0 else None
    last_authorized_paragraphs: list[int] | None = None
    last_pre_report: dict | None = None
    while True:
        if round_no == 0:
            if manual_prior and draft is not None:
                draft = _pin_manual_draft(calls, scene, draft, frozen)
            else:
                draft = _draft_with_kb_lookup(calls, f'{prefix}:write', scene, frozen, verify)
                draft = _run_step5b_blind_subtraction_pass(
                    calls, f'{prefix}:step5b-subtract', scene, frozen, draft, verify,
                )
            episode_baseline_draft = draft
            last_authorized_paragraphs = None
        else:
            spot_enabled = (
                calls.for_stage('revise').provider.name != 'fake'
                or getattr(calls.config, 'enable_spot_fix', False)
            )
            route = route_repair_scope(
                review,
                draft_text=draft.text,
                pre_report=last_pre_report,
                length_feedback=(review or {}).get('length_feedback'),
            ) if spot_enabled else {'scope': 'structural', 'plan': None}
            spot_result = None
            if route['scope'] == 'local' and route.get('plan'):
                plan = route['plan']
                instruction = str((review or {}).get('notes') or '请修正指定局部区间的问题并保持上下文无缝衔接。')
                spot_result = _spot_fix_revise(
                    calls, f'{prefix}:spot-fix:{round_no}', scene, frozen, draft, plan, instruction, verify,
                    pre_report=last_pre_report, review=review,
                )
            if spot_result is not None:
                draft, _ = spot_result
                last_authorized_paragraphs = [
                    idx
                    for r in route['plan']['ranges']
                    for idx in range(r['start_paragraph'], r['end_paragraph'] + 1)
                ]
            else:
                last_authorized_paragraphs = None
                _, draft, _ = calls.for_stage('revise').run(
                    f'{prefix}:revise:{round_no}', scene,
                    lambda: _draft_input(calls, frozen, 'revise', draft, review or {},
                                         length_feedback=(review or {}).get('length_feedback')), verify=verify)
        # Resolve unified chapter word cap & Step 4 forbidden spoiler terms (Loopholes L2 & L4)
        _gate_max_words = None
        _gate_spoiler_terms: list[str] = []
        try:
            from nw.length_settings import resolve_chapter_word_budget
            _lp_prefs = j.request.get('wizard_preferences') if isinstance(j.request.get('wizard_preferences'), dict) else {}
            _ref_item = next(
                (json.loads(it['text']) for it in (frozen.get('package', {}).get('items') or ())
                 if isinstance(it, dict) and it.get('source') == 'project_card_reference'),
                {},
            )
            _card_lp = ((_ref_item.get('card') or {}).get('length_preferences') or {}) if isinstance(_ref_item, dict) else {}
            _eff_lp = {**_card_lp, **_lp_prefs}
            _gate_max_words = int(resolve_chapter_word_budget(_eff_lp)['max_words'])
        except Exception:
            _gate_max_words = None
        try:
            for _it in (frozen.get('package', {}).get('items') or ()):
                if isinstance(_it, dict) and str(_it.get('source') or '').startswith('scene:'):
                    _sc_d = json.loads(str(_it.get('text') or '{}'))
                    if isinstance(_sc_d, dict) and isinstance(_sc_d.get('forbidden_spoiler_terms'), list):
                        _gate_spoiler_terms = [str(x).strip() for x in _sc_d['forbidden_spoiler_terms'] if str(x or '').strip()]
                    break
        except Exception:
            _gate_spoiler_terms = []
        # Lens 0: 0-Token deterministic pre-review script gate (Scripts < Model < Author)
        pre_report = run_pre_review_gate(
            j.store, scene, draft.text,
            branch=j.head.branch_id,
            revision=frozen['manifest'].get('state_revision'),
            story_order=frozen['manifest'].get('story_order'),
            disclosure=tuple(frozen['manifest']['disclosure_order']) if frozen['manifest'].get('disclosure_order') else None,
            manifest=frozen['manifest'],
            genre_ids=frozen.get('genre_ids') or None,
            forbidden_spoiler_terms=_gate_spoiler_terms or None,
            **({'max_chapter_words': _gate_max_words} if _gate_max_words else {}),
        )
        last_pre_report = pre_report
        pre_step_key = f'{prefix}:pre-review:{round_no}'
        if j.latest(pre_step_key) is None:
            j.reserve(pre_step_key, {'draft_id': draft.id})
        j.result(pre_step_key, 'DONE', pre_report)
        allow_auto_rewrite = (
            not pre_rewrote
            and round_no == 0
            and not manual_prior
            and pre_report['action'] == 'auto_rewrite'
            and (calls.for_stage('write').provider.name != 'fake' or getattr(calls.config, 'pre_review_auto_rewrite', False))
        )
        if allow_auto_rewrite:
            pre_rewrote = True
            rewrite_note = format_pre_review_rewrite_feedback(pre_report)
            pre_spot_ok = False
            if calls.for_stage('revise').provider.name != 'fake' or getattr(calls.config, 'enable_spot_fix', False):
                pre_route = route_repair_scope(
                    {'notes': rewrite_note, 'repair_scope': 'local'},
                    draft_text=draft.text,
                    pre_report=pre_report,
                )
                if pre_route['scope'] == 'local' and pre_route.get('plan'):
                    res = _spot_fix_revise(
                        calls, f'{prefix}:pre-spot-fix', scene, frozen, draft, pre_route['plan'], rewrite_note, verify,
                        pre_report=pre_report,
                    )
                    if res is not None:
                        draft, _ = res
                        pre_spot_ok = True
                        last_authorized_paragraphs = [
                            idx
                            for r in pre_route['plan']['ranges']
                            for idx in range(r['start_paragraph'], r['end_paragraph'] + 1)
                        ]
            if not pre_spot_ok:
                _, draft, _ = calls.for_stage('revise').run(
                    f'{prefix}:pre-rewrite', scene,
                    lambda: _draft_input(calls, frozen, 'revise', draft, {
                        'recommendation': 'revise',
                        'notes': rewrite_note,
                        'core_changes': [],
                    }), verify=verify)
            pre_report = run_pre_review_gate(
                j.store, scene, draft.text,
                branch=j.head.branch_id,
                revision=frozen['manifest'].get('state_revision'),
                story_order=frozen['manifest'].get('story_order'),
                disclosure=tuple(frozen['manifest']['disclosure_order']) if frozen['manifest'].get('disclosure_order') else None,
                manifest=frozen['manifest'],
                genre_ids=frozen.get('genre_ids') or None,
                forbidden_spoiler_terms=_gate_spoiler_terms or None,
                **({'max_chapter_words': _gate_max_words} if _gate_max_words else {}),
            )
            last_pre_report = pre_report
            j.result(pre_step_key, 'DONE', pre_report)
        length_feedback = scene_length_feedback(j.store, scene, frozen['manifest'], draft.text)
        # Normal 6-step writing path uses 4-point narrative review without action-order or material-usage receipts.
        contract, comparison = None, None
        def assess(run: Run) -> dict:
            result = _base_review_result(run, None, draft, None)
            if ending:
                from nw.chapter_break import break_is_natural, chapter_break_from_notes
                result['chapter_break'] = chapter_break_from_notes(result['notes'])
                if not break_is_natural(result['chapter_break'], draft):
                    result['recommendation'] = 'revise'
            if length_feedback:
                result.update(recommendation='revise', length_feedback=length_feedback)
            # Channel-3 hard gate (live models): Stage-A deterministic defects cannot be silently waved as 'pass'
            # and oversize chapters MUST carry an explicit subtraction/compression directive during revise!
            if calls.for_stage('review').provider.name != 'fake' and pre_report.get('review_required_items'):
                from nw.first_principles_compiler import CANONICAL_BLIND_AND_RING_REVIEW_CODES
                stage_a_codes = {
                    'PRE_CHAPTER_OVERSIZED', 'PRE_PLATFORM_GORE_GUARD', 'PRE_ANACHRONISM_SLANG',
                    'PRE_UNDEFINED_REALM', 'PRE_INTRA_SENTENCE_REPEAT', 'PRE_FEATURE_TRAIT_DRIFT',
                    'PRE_ADJECTIVE_INTENSIFIER_STACK', 'PRE_SPOILER_TERM_LEAK',
                    *CANONICAL_BLIND_AND_RING_REVIEW_CODES,
                }
                blocking_a = [
                    it for it in (pre_report.get('review_required_items') or ())
                    if isinstance(it, dict) and it.get('code') in stage_a_codes
                ]
                # If the live reviewer explicitly inspected `pre_review_note` and ruled PASS_UNTOUCHED,
                # do not forcibly override solely on overridable heuristics (realm whitelist / intra-sentence repeat).
                if (
                    blocking_a
                    and result.get('recommendation') == 'pass'
                    and result.get('verdict') == 'PASS_UNTOUCHED'
                    and all(
                        it.get('code') in ('PRE_UNDEFINED_REALM', 'PRE_INTRA_SENTENCE_REPEAT')
                        and it.get('overridable', True)
                        for it in blocking_a
                    )
                ):
                    blocking_a = []
                if blocking_a:
                    has_oversized = any(it.get('code') == 'PRE_CHAPTER_OVERSIZED' for it in blocking_a)
                    extra_notes = '；'.join(str(it.get('message') or '') for it in blocking_a[:4])
                    cur_notes = str(result.get('notes') or '').strip()
                    if result.get('recommendation') == 'pass':
                        result['recommendation'] = 'revise'
                    if extra_notes and '【机检必修项】' not in cur_notes:
                        cur_notes = (cur_notes + '\n【机检必修项】' + extra_notes).strip()
                    if has_oversized and '【强制字数压缩红线】' not in cur_notes:
                        cur_notes = (
                            cur_notes
                            + '\n【强制字数压缩红线】当前实测字数已超过单章上限 3,800 字！本次修订必须做减法：'
                            + '删并冗余过场、重复动作描写、空洞感叹句与堆砌副词，将全文严格压实至 2,600–3,400 字以内，严禁越改越长！'
                        ).strip()
                        result['repair_scope'] = 'structural'
                    elif not result.get('repair_scope'):
                        result['repair_scope'] = 'local'
                    result['notes'] = cur_notes
            if result['recommendation'] == 'revise' and result.get('verdict') == 'PASS_UNTOUCHED':
                result['verdict'] = 'NEEDS_SURGICAL_FIX'
            return result

        pre_note = pre_report.get('review_handoff_note', '') if calls.for_stage('review').provider.name != 'fake' else ''
        diff_note = ''
        if round_no >= 1 and episode_baseline_draft is not None and episode_baseline_draft.id != draft.id:
            rev_diff = compute_revision_diff(
                episode_baseline_draft.text,
                draft.text,
                authorized_paragraphs=last_authorized_paragraphs,
            )
            diff_step_key = f'{prefix}:revision-diff:{round_no}'
            if j.latest(diff_step_key) is None:
                j.reserve(diff_step_key, {'baseline_draft_id': episode_baseline_draft.id, 'draft_id': draft.id})
            j.result(diff_step_key, 'DONE', rev_diff)
            if calls.for_stage('review').provider.name != 'fake' or getattr(calls.config, 'enable_diff_review', False):
                diff_note = rev_diff['summary_for_review']
        literary_reading = None
        reading_key = f'{prefix}:prose-reading:{round_no}'
        if (calls.for_stage('review').provider.name != 'fake' or getattr(calls.config, 'enable_prose_reading', False)) and (
                not j.latest(f'{prefix}:review:{round_no}') or j.latest(reading_key)):
            literary_reading = _run_prose_reading(calls, reading_key, scene, frozen, draft, verify)
        rev_fix_key = f'{prefix}:review:{round_no}:jsonfix'
        existing_rev_fix = j.latest(rev_fix_key)
        if existing_rev_fix is not None and existing_rev_fix['status'] == 'DONE':
            review_run, _, review = calls.for_stage('review').run(
                rev_fix_key, scene,
                lambda: _draft_input(calls, frozen, 'review', draft, review, contract=contract,
                                     length_feedback=length_feedback, pre_review_note=pre_note,
                                     revision_diff_note=diff_note, literary_reading=literary_reading),
                assess, verify=verify)
        else:
            try:
                review_run, _, review = calls.for_stage('review').run(
                    f'{prefix}:review:{round_no}', scene,
                    lambda: _draft_input(calls, frozen, 'review', draft, review, contract=contract,
                                         length_feedback=length_feedback, pre_review_note=pre_note,
                                         revision_diff_note=diff_note, literary_reading=literary_reading),
                    assess, verify=verify)
            except JobPaused as rev_exc:
                if calls.for_stage('review').provider.name == 'fake' or 'INVALID_REVIEW' not in str(rev_exc):
                    raise
                def _review_jsonfix_input() -> dict:
                    inp = _draft_input(calls, frozen, 'review', draft, review, contract=contract,
                                       length_feedback=length_feedback, pre_review_note=pre_note,
                                       revision_diff_note=diff_note, literary_reading=literary_reading)
                    msgs_fix = [dict(m) for m in inp['messages']]
                    if msgs_fix and msgs_fix[-1].get('role') == 'user':
                        msgs_fix[-1]['content'] = (
                            str(msgs_fix[-1].get('content') or '')
                            + '\n【JSON 格式强制纠偏】上一次回复误输出了非 JSON 正文。此次必须只输出单个 JSON 对象（以 `{` 开头、`}` 结尾），'
                            + '包含 recommendation / notes / core_changes / repair_scope / target_paragraphs。'
                        )
                    inp['messages'] = msgs_fix
                    return inp
                review_run, _, review = calls.for_stage('review').run(
                    rev_fix_key, scene,
                    _review_jsonfix_input, assess, verify=verify)
        if review['core_changes']:
            _core_gate(calls, decide, f'{prefix}:core:{round_no}',
                       {'scene_id': scene, 'draft': asdict(draft_ref(draft)), 'review': review})
        if review['recommendation'] == 'pass':
            break
        if round_no >= max_revisions:
            key = f'{prefix}:review-limit'
            if length_feedback:
                raise JobPaused('BLOCKED', key, '篇幅偏差：' + '；'.join(length_feedback),
                                draft_id=draft.id, length_feedback=length_feedback)
            if ending:
                raise JobPaused('BLOCKED', key, '章末仍需修订以通过本版末段的独立审稿', draft_id=draft.id)
            if contract:
                raise JobPaused('BLOCKED', key, 'MATERIAL_EVIDENCE: the current draft requires a passing review',
                                draft_id=draft.id, material_checks=review['material_checks'])
            choice = j.gate(key, {'scene_id': scene, 'draft': asdict(draft_ref(draft)), 'review': review},
                            decide, {'keep': 'novel_review', 'reject': 'novel_reject'})
            if choice['action'] == 'reject':
                raise JobPaused('REJECTED', key, 'DRAFT_REJECTED')
            break
        round_no += 1
    hypotheses = state_hypotheses(scene_materials(j.store, scene), review.get('material_checks', []), draft.id)
    reader_only = reader_spans(contract['checks'], review['material_checks'], draft) if contract else []
    delta = _extract(calls, scene, draft, frozen, review_run.id if contract or ending else None, hypotheses, reader_only)
    key = f'{prefix}:check'
    j.check_active(key)
    findings = check_delta(j.store, delta)
    # Fusion F1: Automatic 1-shot post-settlement state reconciliation (strictly preserves approved prose!)
    can_reconcile = (
        any(finding.severity == 'hard' for finding in findings)
        and (calls.for_stage('state_extract').provider.name != 'fake' or getattr(calls.config, 'auto_reconcile_state', False))
    )
    if can_reconcile:
        rec_key = f'{prefix}:reconcile'
        hard_obs = [
            f'- [{f.code}] {f.explanation}（建议：{f.suggested_action}）'
            for f in findings if f.severity == 'hard'
        ]
        feedback = '\n'.join(hard_obs[:8])
        if j.latest(rec_key) is None:
            j.reserve(rec_key, {'original_delta_id': delta.id, 'hard_count': len(hard_obs)})
        rec_last_err = ''
        rec_done = False
        for rec_try, rec_suffix in enumerate(('reconcile1', 'reconcile2'), start=1):
            extra_schema_hint = (
                '\n注意：上次提取触发结构化校验失败，请务必确认：'
                '若 context.facts 无既有记录则 expected_old 填 null 且绝不使用 advance_promise（改用 introduce_promise 或 set）。'
                if rec_try > 1 else ''
            )
            try:
                reconciled_delta = _extract(
                    calls, scene, draft, frozen,
                    review_run.id if contract or ending else None,
                    hypotheses, reader_only,
                    reconciliation_feedback=feedback + extra_schema_hint,
                    attempt_suffix=rec_suffix,
                )
                reconciled_findings = check_delta(j.store, reconciled_delta)
                rec_clean = not any(f.severity == 'hard' for f in reconciled_findings)
                j.result(rec_key, 'DONE', {
                    'status': 'reconciled' if rec_clean else 'unresolved',
                    'delta_id': reconciled_delta.id,
                    'remaining_hard': sum(1 for f in reconciled_findings if f.severity == 'hard'),
                    'attempt': rec_try,
                })
                if rec_clean:
                    delta = reconciled_delta
                    findings = reconciled_findings
                rec_done = True
                break
            except Exception as exc:
                rec_last_err = str(exc)[:200]
        if not rec_done:
            j.result(rec_key, 'FAILED', {'status': 'error', 'reason': rec_last_err})
    material_checks = []
    if j.latest(key) is None:
        j.reserve(key, {'delta_id': delta.id, 'sha256': delta.sha256})
    output = {'findings': [asdict(finding) for finding in findings]}
    if material_checks:
        output['material_checks'] = material_checks
    j.result(key, 'DONE', output)
    if any(finding.severity == 'hard' for finding in findings):
        raise JobPaused('BLOCKED', key, 'HARD_FACT_FINDINGS', delta_id=delta.id,
                        findings=[asdict(finding) for finding in findings])
    core = [op for op in delta.operations if op['predicate'].casefold() in CORE_PREDICATES
            and op['expected_old'] != op['new_value']]
    core_findings = [asdict(finding) for finding in findings if finding.code.upper().startswith('CORE_')]
    if core or core_findings:
        _core_gate(calls, decide, f'{prefix}:core-state',
                   {'scene_id': scene, 'delta_id': delta.id, 'sha256': delta.sha256,
                    'operations': core, 'findings': core_findings})
    return delta
