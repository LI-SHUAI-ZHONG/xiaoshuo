"""Generate and freeze short, comparable directions before designing the book."""
from dataclasses import asdict
from difflib import SequenceMatcher
from itertools import combinations
from unicodedata import normalize

from nw.book_proposal import PROPOSAL_PROMPT, SINGLE_PROPOSAL_PROMPT, proposal_parts
from nw.call_budget import prepare_call
from nw.call_control import model_settings
from nw.materials.phase_routes import NON_PROSE_ONLY
from nw.novel_calls import JobCalls, call_id
from nw.novel_store import JobPaused, Journal, job_row
from nw.story_dependencies import legacy_ref
from nw.task_models import BOOK_DIRECTION_TEXT_VERSION, BOOK_PROPOSAL_TEXT_VERSION, InputManifest, Ref, TaskRequest, canonical, content_sha256
from nw.tasks import freeze_manifest

KIND = 'book_directions'
CONFIRM_STEP = 'direction:book:confirm'
FIELDS = {
    'title': ('短标题', 50),
    'premise': ('故事前提', 180),
    'world_premise': ('世界前提', 180),
    'protagonist': ('主角的现有处境', 160),
    'goal': ('可追求的主角目标', 160),
    'conflict': ('核心矛盾与对抗力量', 180),
    'long_term_drive': ('长篇推进方式与累积后果', 300),
    'type_fit': ('同一类型组合怎样体现在故事里', 150),
    'author_fit': ('与构想和硬约束的具体对应', 150),
}
DRIVING_FIELDS = ('goal', 'conflict', 'long_term_drive')
PLACEHOLDERS = frozenset({'待定', '未知', '略', '空', '同上', '见前案', '照前案', '沿用上案', '占位', '无', 'tbd', 'placeholder'})

PROMPT = (
    '[BOOK_DIRECTIONS] 你是小说作者。为同一份作者构想和类型组合设计两到三个可供选择的全书立项方案。'
    '各案自行说明题材和流派分工、核心设定及其局限、主角身份与长远追求、利益冲突和与篇幅相称的主线。'
    '让各案的阅读乐趣和长期矛盾有实质差异。人物具体行动和剧情经过留给大纲。'
    '若 production_methods.method_summaries 给出了作者已选或系统冻结的拆解方法抽象摘要，请让候选方向与这些方法的目标步骤和适用条件相容，但严禁照搬任何参考作品的人名、设定或情节。'
    '已发生的故事事实与作者约束以 Brief 为准。若有 previous_rejection，回应作者退回理由并提出新的方向。'
    '严格返回一个 JSON 对象，唯一字段为 candidates。每个候选的字段和字数上限由 contract 给出，'
    '全部填写短文本。禁止输出正文、世界规则卡、卷章纲或制作步骤的完成结论。'
)

TEXT_PROMPT = (
    '你是小说作者。根据收到的资料拟定小说立项方向，写清作品定位、核心设定、所选流派分工、人物需求、长期矛盾与篇幅依据。'
    '具体事件留给大纲。直接返回原文，多个方案用单独一行的 --- 分开。'
)

STORY_DIRECTION_PROMPT = PROPOSAL_PROMPT


def _comparison_key(value: str) -> str:
    return ''.join(ch for ch in normalize('NFKC', value).casefold() if ch.isalnum())


def _fields_for(creative: bool = False) -> dict[str, tuple[str, int]]:
    if not creative:
        return FIELDS
    from nw.materials.creative_workflow import CREATIVE_DIRECTION_FIELDS
    return {**FIELDS, **CREATIVE_DIRECTION_FIELDS}


def validate_direction_options(raw: dict, *, creative: bool = False) -> None:
    if (not isinstance(raw, dict) or set(raw) != {'candidates'}
            or not isinstance(raw['candidates'], list) or not 2 <= len(raw['candidates']) <= 3):
        raise ValueError('BOOK_DIRECTION: 请提交两到三个独立方向短案')

    expected = _fields_for(creative)
    titles = set()
    drives = []
    for index, row in enumerate(raw['candidates'], start=1):
        if not isinstance(row, dict) or row.keys() != expected.keys():
            raise ValueError(f'BOOK_DIRECTION: 第 {index} 个短案须完整使用方向字段')
        for field, (label, limit) in expected.items():
            value = row[field]
            key = _comparison_key(value) if isinstance(value, str) else ''
            if not key or key in PLACEHOLDERS or len(value) > limit:
                raise ValueError(f'BOOK_DIRECTION: 第 {index} 个短案的「{label}」须为 {limit} 字内的具体文本')
        title = _comparison_key(row['title'])
        if title in titles:
            raise ValueError('BOOK_DIRECTION: 请为每个短案提供清晰可区分的标题')
        titles.add(title)
        drives.append('\n'.join(_comparison_key(row[field]) for field in DRIVING_FIELDS))

    for first, second in combinations(drives, 2):
        if SequenceMatcher(None, first, second, autojunk=False).ratio() >= 0.92:
            raise ValueError('BOOK_DIRECTION: 请让候选在主角目标、核心矛盾或长篇推进上有实质差异')


def direction_options(raw: dict, *, creative: bool = False) -> list[dict]:
    validate_direction_options(raw, creative=creative)
    return [{'id': 'direction-' + content_sha256(row)[:20], **row} for row in raw['candidates']]


def uses_direction_text(journal: Journal) -> bool:
    return 'direction_input' in (journal.request.get('governance_inputs') or {})


def text_direction_options(text: str) -> list[dict]:
    parts = proposal_parts(text)
    if any(not part.strip() for part in parts):
        parts = [text]
    return [{'id': 'direction-' + content_sha256([index, part])[:20], 'text': part}
            for index, part in enumerate(parts)]


def _creation_input(journal: Journal) -> dict:
    governance = journal.request.get('governance_inputs') or {}
    if preferences := governance.get('wizard_preferences'):
        return {'wizard_preferences': preferences}
    if isinstance(governance.get('book'), dict):
        governance = governance['book']
    types = governance.get('type_selection', {}).get('creation_plan', {}).get('types', [])
    prefs = {}
    for stage in governance.values():
        for row in stage.get('creation_plan', {}).get('preferences', []):
            prefs.setdefault(row['key'], row)
    result: dict = {'types': types, 'preferences': list(prefs.values())}
    plot_gov = governance.get('plot_design') or {}
    if plot_gov.get('length_policy'):
        result['length_policy'] = plot_gov['length_policy']
    if plot_gov.get('length_recommendation'):
        result['length_recommendation'] = plot_gov['length_recommendation']
    world_gov = governance.get('world_design') or {}
    if world_gov.get('cast_sample_reference'):
        result['cast_sample_reference'] = world_gov['cast_sample_reference']
    if world_gov.get('passage_references'):
        kinds: dict[str, str] = {}
        for ref in world_gov['passage_references']:
            if isinstance(ref, dict) and ref.get('kind'):
                kinds.setdefault(ref['kind'], str(ref.get('condition', ''))[:160])
        if kinds:
            result['passage_technique_kinds'] = [{'kind': k, 'condition': v} for k, v in kinds.items()]
    if method_policy := journal.request.get('production_method_policy'):
        summary = {k: method_policy[k] for k in ('tasks', 'preferred_methods', 'recommended_slots')
                   if method_policy.get(k)}
        method_summaries = _resolve_method_summaries(journal, method_policy)
        if method_summaries:
            summary['method_summaries'] = method_summaries
        if summary:
            result['production_methods'] = summary
    if journal.request.get('planning_hierarchy'):
        result['planning_hierarchy'] = True
    return result


def _resolve_method_summaries(journal: Journal, policy: dict) -> list[dict]:
    """Resolve pinned method IDs into abstract, non-copying summaries for direction planning."""
    pinned: dict[tuple[str, int], list[str]] = {}
    for ident, version in (policy.get('preferred_methods') or {}).items():
        if isinstance(ident, str) and type(version) is int:
            pinned.setdefault((ident, version), []).append('author_preferred')
    for slot, route in (policy.get('recommended_slots') or {}).items():
        if isinstance(route, dict):
            for ident, version in (route.get('versions') or {}).items():
                if isinstance(ident, str) and type(version) is int:
                    pinned.setdefault((ident, version), []).append(
                        f"auto:{slot}@{route.get('scope', '')}.{route.get('stage', '')}"
                    )
    if not pinned:
        return []
    try:
        from nw.production_methods.sources import MethodReader
        reader = MethodReader(journal.store.directory.parent)
        if not reader.db_path.is_file():
            return []
    except Exception:
        return []
    summaries = []
    for (ident, version), roles in pinned.items():
        try:
            row = reader.get_method(ident, version)
        except Exception:
            continue
        body = row.get('body') or {}
        summaries.append({
            'id': ident,
            'version': version,
            'title': body.get('title', ''),
            'roles': roles,
            'tasks': list(body.get('tasks', ())),
            'scopes': list(body.get('scopes', ())),
            'target_stages': sorted({o['stage'] for o in body.get('outputs', ()) if o.get('stage')}),
            'applicability': [str(x)[:160] for x in body.get('applicability', ())[:3]],
            'non_applicability': [str(x)[:160] for x in body.get('non_applicability', ())[:2]],
            'output_targets': [
                f"{o.get('stage', '')}.{o.get('field', '')}:{str(o.get('description', ''))[:100]}"
                for o in body.get('outputs', ())[:4]
            ],
        })
    return summaries


def _previous_rejection(journal: Journal) -> dict | None:
    if not (old_id := journal.request.get('direction_retry_of')):
        return None
    row = job_row(journal.store, old_id)
    previous = Journal(journal.store, old_id)
    record = previous.latest(CONFIRM_STEP)
    if (row['status'] != 'REJECTED' or row['step_key'] != CONFIRM_STEP
            or previous.head.branch_id != journal.head.branch_id
            or previous.request['brief_ref'] != journal.request['brief_ref']
            or not record or record['status'] != 'DONE' or record['output']['choice']['action'] != 'reject'):
        raise ValueError('BOOK_DIRECTION: 重新生成须依据同一分支和立项版本已退回的方向短案')
    reason = record['output']['choice']['reason']
    result = {'job_id': old_id, 'reason': reason[:1600],
              'candidates': [{k: c[k] for k in ('title', 'premise', 'text') if k in c}
                             for c in record['input']['candidates']]}
    if len(reason) > 1600:
        result['reason_chars_omitted'] = len(reason) - 1600
    return result


def validate_studio_proposal(calls: JobCalls, key: str, reply: dict) -> None:
    """Check the selection in the frozen request, even if the project card has since changed."""
    from nw.book_proposal import validate_proposal
    from nw.project_intent import selected_tropes
    from nw.tasks import read_input_manifest

    request = calls.journal.latest(key)['input']['request']
    manifest, package = read_input_manifest(calls.journal.store, request['manifest_id'])
    if manifest['settings']['prompt_version'] != BOOK_PROPOSAL_TEXT_VERSION:
        return  # Shortlist or earlier plain-text protocol.
    reference = package.get('project_card_reference')
    names = tuple(name for _, name in selected_tropes(reference))
    if not names:
        return
    for index, part in enumerate(proposal_parts(reply['text']), 1):
        try:
            validate_proposal(part, trope_names=names)
        except ValueError as exc:
            raise ValueError(f'BOOK_DIRECTION: 第{index}份立项书，{exc}') from exc


def _studio_direction_messages(package: dict, brief_text: str, constraints: str) -> list[dict]:
    from nw.project_intent import author_brief_text, render_project_intent

    reference = package['project_card_reference']
    source = package['text']
    # Studio appends the wizard choices and serialized length fields to the stored brief.
    # Keep that exact input in the manifest. The card already holds the author's original.
    suffix = f'\n\n作者硬约束\n{constraints}' if constraints.strip() else ''
    if source == brief_text + suffix:
        source = author_brief_text(reference, brief_text) + suffix
    messages = [{'role': 'system', 'content': STORY_DIRECTION_PROMPT}]
    if intent := render_project_intent(reference, supplied_text=source, stage='proposal'):
        messages.append({'role': 'user', 'content': intent})
    if source.strip():
        messages.append({'role': 'user', 'content': source})
    if feedback := package.get('previous_rejection'):
        old = [candidate.get('text') or '\n'.join(filter(None, (candidate.get('title'), candidate.get('premise'))))
               for candidate in feedback['candidates']]
        note = '作者已退回以下方案，请按退回意见重新立项。\n' + '\n---\n'.join(old)
        if feedback['reason']:
            note += '\n\n作者退回意见\n' + feedback['reason']
        messages.append({'role': 'user', 'content': note})
    return messages


AUTO_PROPOSAL = 'direction:book:auto_proposal'


def automatic_proposal(calls: JobCalls) -> str:
    """Use the same five-section proposal in unattended Studio jobs, with no author decision."""
    def validate_one(reply: dict) -> None:
        validate_studio_proposal(calls, AUTO_PROPOSAL, reply)
        if len(proposal_parts(reply['text'])) != 1:
            raise ValueError('BOOK_DIRECTION: 自动立项需要一份完整的立项书。')

    task = calls.task(AUTO_PROPOSAL, lambda: prepare_direction_task(calls, AUTO_PROPOSAL), validate_one)
    return task.parsed['text']


def prepare_direction_task(calls: JobCalls, key: str) -> TaskRequest:
    from nw.project_card import project_card_reference

    j = calls.journal
    j.check_active(key)
    store = j.store
    brief = store.briefs()[-1]
    project = store.project().id
    pin = Ref(**j.request['brief_ref'])
    if pin != legacy_ref('brief', project, brief):
        raise ValueError('STALE_BRIEF: 方向短案所需的立项版本已经改变')
    auto = key == AUTO_PROPOSAL
    if auto or uses_direction_text(j):
        if auto:
            source = brief.text + (f'\n\n作者硬约束\n{brief.constraints}' if brief.constraints.strip() else '')
        else:
            source = j.request['governance_inputs']['direction_input'].get('text')
            if not isinstance(source, str) or not source.strip():
                raise JobPaused('BLOCKED', key, 'DIRECTION_INPUT_REQUIRED: 尚未收到方向制作内容')
        package = {'text': source, 'branch_head': asdict(j.head)}
        messages = [{'role': 'system', 'content': TEXT_PROMPT}, {'role': 'user', 'content': source}]
        if not auto and (feedback := _previous_rejection(j)):
            package['previous_rejection'] = feedback
            messages.append({'role': 'user', 'content': '请参考作者退回上一轮短案的理由。\n' + canonical(feedback)})
        prompt_version = BOOK_DIRECTION_TEXT_VERSION
    else:
        package, messages = _structured_direction_messages(j, asdict(brief))
        prompt_version = 'book-direction-shortlist-v1'
    from nw.context.briefing_compiler import should_use_natural_briefing
    from nw.context.stage_briefings import compile_direction_briefing, format_project_card_prose
    use_natural = should_use_natural_briefing(calls.provider.name, calls.config, store=store)
    reference = project_card_reference(store)
    if auto and not reference:
        raise ValueError('BOOK_DIRECTION: 自动立项未读取到项目卡。')
    if reference:
        package['project_card_reference'] = reference
        from nw.substep_pipeline import should_use_substeps
        staged = should_use_substeps(calls.provider.name, calls.config, store=store, request=j.request)
        if prompt_version == BOOK_DIRECTION_TEXT_VERSION and (use_natural or staged or auto) and store.require_project_card:
            prompt_version = BOOK_PROPOSAL_TEXT_VERSION
            messages = _studio_direction_messages(package, brief.text, brief.constraints)
            if auto:
                messages[0]['content'] = SINGLE_PROPOSAL_PROMPT
        elif prompt_version == BOOK_DIRECTION_TEXT_VERSION:
            from nw.step_materials_reader import step_reading_prompt
            messages[0]['content'] += step_reading_prompt('book_outline')
            ref_msg = format_project_card_prose(reference) if use_natural else canonical({'project_card_reference': reference})
            messages.insert(1, {'role': 'user', 'content': ref_msg})
        else:
            messages[-1]['content'] = compile_direction_briefing(package) if use_natural else canonical(package)
    elif prompt_version != BOOK_DIRECTION_TEXT_VERSION and use_natural:
        messages[-1]['content'] = compile_direction_briefing(package)
    messages[0]['content'] += '\n' + NON_PROSE_ONLY
    params, _ = prepare_call(store, j.id, calls.provider.name, calls.config.params, messages,
                             context_window_tokens=calls.config.context_window_tokens)
    ident = call_id(j.id, key, 1)
    manifest_id = f'{KIND}:{ident}'
    freeze_manifest(store, InputManifest(
        manifest_id, KIND, model_settings(calls.provider, calls.config.model, params, prompt_version),
        content_sha256(package), brief_ref=pin, novel_job_id=j.id), package)
    return TaskRequest(ident, project, KIND, manifest_id, {'messages': messages}, j.id)


def _structured_direction_messages(j: Journal, brief: dict) -> tuple[dict, list[dict]]:
    creative = bool(j.request.get('creative_workflow'))
    active_fields = _fields_for(creative)
    package = {'brief': brief, 'branch_head': asdict(j.head), **_creation_input(j),
               'contract': {field: {'name': label, 'max_chars': limit} for field, (label, limit) in active_fields.items()}}
    if creative:
        package['creative_workflow'] = True
    if feedback := _previous_rejection(j):
        package['previous_rejection'] = feedback
    prompt = PROMPT + (
        '\n[CREATIVE_WORKFLOW] 本次采用实际创作工作流：每个立项方向除核心矛盾外，须一并写清'
        '开篇切入瞬间与黄金三章钩子（opening_hook）、从开端到结局的阶段因果路线（story_arcs）、'
        '主角起点盲点→选择→代价→蜕变弧光（protagonist_arc），以及后续世界与人物步骤必须落实的设计条件（design_needs）。'
        if creative else ''
    )
    return package, [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': canonical(package)}]
