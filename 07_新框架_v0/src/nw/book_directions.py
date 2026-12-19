"""Generate and freeze short, comparable directions before designing the book."""
from dataclasses import asdict
from difflib import SequenceMatcher
from itertools import combinations
import re
from unicodedata import normalize

from nw.call_budget import prepare_call
from nw.call_control import model_settings
from nw.models import Brief
from nw.novel_calls import JobCalls, call_id
from nw.novel_store import JobPaused, Journal, job_row
from nw.story_dependencies import legacy_ref
from nw.task_models import BOOK_DIRECTION_TEXT_VERSION, InputManifest, Ref, TaskRequest, canonical, content_sha256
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
    '[BOOK_DIRECTIONS] 你在小说立项后提出供作者比较的全书故事短案。返回两个或三个相互独立的原创候选，'
    '每个自成一体，约 200 到 350 字。每个候选都从同一份立项构想、类型主次和硬约束出发。'
    '普通偏好按候选的实际需要使用。每案让主角的起始处境产生明确目标，说明哪些人或力量阻止他，'
    '首轮行动会引发什么变化，以及这些后果怎样积累成后续长篇推进。让候选在目标、对抗方式或推进路径上有实质差异。'
    '所有世界前提和人物处境都是各自独立的提案。选定一个方向后，制作步骤再核证规则、设计具体卡片和细化剧情。'
    '若 production_methods.method_summaries 给出了作者已选或系统冻结的拆解方法抽象摘要，请让候选方向与这些方法的目标步骤和适用条件相容，但严禁照搬任何参考作品的人名、设定或情节。'
    '已发生的故事事实与作者约束以 Brief 为准。若有 previous_rejection，回应作者退回理由并提出新的方向。'
    '严格返回一个 JSON 对象，唯一字段为 candidates。每个候选的字段和字数上限由 contract 给出，'
    '全部填写短文本。禁止输出正文、世界规则卡、卷章纲或制作步骤的完成结论。'
)

TEXT_PROMPT = (
    '根据收到的内容写供作者挑选的小说方向短案。结合其中的设定和作者要求，'
    '自行判断适合的构思和写法，直接返回短案原文。若给出多个短案，可以用单独一行的 --- 分开。'
)

SHORT_PROMPT = (
    '立项前，结合作者构想和所选类型与流派，提出两到三个可供作者挑选的原创方向。'
    '遵守作者硬约束，保留作者指定的金手指或无金手指要求，其他偏好按需取用。'
    '每案用几句简短的话说清本书独有的卖点和主线前景。主角的处境和追求有什么特别，'
    '会遇到什么阻力，读者会期待故事怎样发展？让各案在核心看点或主线走向上有实质区别。'
    '只写到足以供作者选择为止。不展开详细剧情、卷章纲或现场描写，不预定具体胜负和结局，不设计地图。'
)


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
    parts = re.split(r'\r?\n[ \t]*---[ \t]*\r?\n', text)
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


def _short_direction_messages(j: Journal, brief: Brief, source: str | None) -> tuple[dict, list[dict]]:
    from nw.project_card import author_idea_text, project_card_reference
    from nw.world_map_materials import render_world_map_selection, world_map_selection

    reference = project_card_reference(j.store)
    card = (reference or {}).get('card') or {}
    idea = card.get('author_idea') or author_idea_text(j.store)
    constraints = brief.constraints or card.get('author_constraints', '')
    package = {'short_direction': True, 'branch_head': asdict(j.head), **_creation_input(j),
               'brief': {**asdict(brief), 'text': idea, 'constraints': constraints}}
    if reference:
        package['project_card_reference'] = reference
    prefs = package.get('wizard_preferences') or {}
    selection = world_map_selection({'genres': package.get('types'), **card}, prefs)
    lines = [f'作者构想：{idea}']
    if constraints:
        lines.append(f'作者硬约束：{constraints}')
    if genres := render_world_map_selection(selection):
        lines.append(f'类型与流派：{genres}')
    for key, label in (('title', '暂定书名'), ('golden_finger_hint', '金手指设定'),
                       ('story_drive_mode', '故事主轴'), ('ending_tone', '结局基调'), ('narrative_person', '叙述人称')):
        if value := card.get(key) or prefs.get(key):
            lines.append(f'{label}：{value}')
    if words := (card.get('length_preferences') or {}).get('target_words') or prefs.get('target_words'):
        lines.append(f'全书目标篇幅：{words} 字')
    for row in card.get('preferences') or prefs.get('chosen_options') or package.get('preferences') or ():
        if isinstance(row, dict) and (name := row.get('name') or row.get('id')):
            lines.append(f'作者偏好：{name}' + (f"（{row['meaning']}）" if row.get('meaning') else ''))

    prompt = SHORT_PROMPT
    if source is not None:
        # Studio's default direction request contains catalog labels and serialized length settings.
        if source in (brief.text, f'{brief.text}\n\n作者硬约束\n{brief.constraints}'):
            source = idea + source[len(brief.text):]
        package['text'] = source
        if source not in (idea, f'{idea}\n\n作者硬约束\n{constraints}'):
            lines.append(f'作者补充要求：{source}')
        prompt += '每案一小段，方案之间用单独一行 --- 分隔。只返回短案原文。'
    else:
        # Keep the structured API's keys and limits without commissioning an outline.
        labels = {'premise': '独有卖点', 'long_term_drive': '主线前景', 'opening_hook': '开篇吸引力',
                  'story_arcs': '可能的发展方向', 'protagonist_arc': '成长潜力', 'design_needs': '必要前提'}
        creative = bool(j.request.get('creative_workflow'))
        if creative:
            package['creative_workflow'] = True
        fields = _fields_for(creative)
        package['contract'] = {k: {'name': labels.get(k, name), 'max_chars': limit}
                               for k, (name, limit) in fields.items()}
        prompt += '严格返回一个 JSON 对象，唯一字段 candidates 为短案数组。每案按下列字段各填一个短语或短句。'
        lines.extend(f"{k}（{v['name']}，最多 {v['max_chars']} 字）" for k, v in package['contract'].items())
    if feedback := _previous_rejection(j):
        package['previous_rejection'] = feedback
        lines.append('请根据作者退回上一轮短案的理由重新构思。\n' + canonical(feedback))
    return package, [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': '\n'.join(lines)}]


def prepare_direction_task(calls: JobCalls, key: str, *, world: dict | None = None) -> TaskRequest:
    from nw.substep_pipeline import should_use_substeps

    j = calls.journal
    j.check_active(key)
    store = j.store
    brief = store.briefs()[-1]
    project = store.project().id
    pin = Ref(**j.request['brief_ref'])
    if pin != legacy_ref('brief', project, brief):
        raise ValueError('STALE_BRIEF: 方向短案所需的立项版本已经改变')
    source = None
    if uses_direction_text(j):
        source = j.request['governance_inputs']['direction_input'].get('text')
        if not isinstance(source, str) or not source.strip():
            raise JobPaused('BLOCKED', key, 'DIRECTION_INPUT_REQUIRED: 尚未收到方向制作内容')
    prompt_version = BOOK_DIRECTION_TEXT_VERSION if source is not None else 'book-direction-shortlist-v1'
    if not world and should_use_substeps(calls.provider.name, calls.config, store=store, request=j.request):
        package, messages = _short_direction_messages(j, brief, source)
    else:
        package, messages = _legacy_direction_messages(calls, brief, source, world)
    params, _ = prepare_call(store, j.id, calls.provider.name, calls.config.params, messages,
                             context_window_tokens=calls.config.context_window_tokens)
    ident = call_id(j.id, key, 1)
    manifest_id = f'{KIND}:{ident}'
    freeze_manifest(store, InputManifest(
        manifest_id, KIND, model_settings(calls.provider, calls.config.model, params, prompt_version),
        content_sha256(package), brief_ref=pin, novel_job_id=j.id), package)
    return TaskRequest(ident, project, KIND, manifest_id, {'messages': messages}, j.id)


def _legacy_direction_messages(calls: JobCalls, brief: Brief, source: str | None,
                               world: dict | None) -> tuple[dict, list[dict]]:
    from nw.project_card import project_card_reference

    j = calls.journal
    store = j.store
    if source is not None:
        # Existing jobs may carry a wizard-generated search brief. Respect custom
        # direction requests, including any author-supplied constraints.
        if world and source in (brief.text, f'{brief.text}\n\n作者硬约束\n{brief.constraints}'):
            from nw.project_card import author_idea_text
            source = author_idea_text(store) + source[len(brief.text):]
        package = {'text': source, 'branch_head': asdict(j.head)}
        messages = [{'role': 'system', 'content': TEXT_PROMPT}, {'role': 'user', 'content': source}]
        if feedback := _previous_rejection(j):
            package['previous_rejection'] = feedback
            messages.append({'role': 'user', 'content': '请参考作者退回上一轮短案的理由。\n' + canonical(feedback)})
    else:
        package, messages = _structured_direction_messages(j, asdict(brief))
    from nw.context.briefing_compiler import should_use_natural_briefing
    from nw.context.stage_briefings import compile_direction_briefing, format_project_card_prose
    use_natural = should_use_natural_briefing(calls.provider.name, calls.config, store=store)
    if reference := project_card_reference(store):
        package['project_card_reference'] = reference
        if source is not None:
            from nw.step_materials_reader import step_reading_prompt
            messages[0]['content'] += step_reading_prompt('book_outline')
            ref_msg = format_project_card_prose(reference) if (use_natural or world) else canonical({'project_card_reference': reference})
            if world and source.strip() == reference['card'].get('author_idea'):
                messages[1]['content'] = ref_msg
            else:
                messages.insert(1, {'role': 'user', 'content': ref_msg})
        else:
            messages[-1]['content'] = compile_direction_briefing(package) if use_natural else canonical(package)
    elif source is None and use_natural:
        messages[-1]['content'] = compile_direction_briefing(package)
    if world:
        from nw.world_design import author_world_sections
        established = '\n'.join(author_world_sections(world, with_map=True))
        if established:
            package['established_world'] = world
            if source is not None:
                messages[0]['content'] = (
                    '你要为同一本书提出可供作者比较的故事方向。保留一句话构想、类型流派和已经设计好的世界。'
                    '每案设想一件牵动总区域和主人公前途的大事。把故事当作已经发生过，用一段连贯的中文追述。'
                    '先前谁做了什么才有了开篇的遭遇，主角怎样靠本书独有的长处和成长改变了结果，哪些人因此另作选择，后来又发生了什么，最后这件大事怎样结束。'
                    '各案写出不同的经过和归宿，地方上的具体办事过程留给卷章。方案之间用单独一行 --- 分隔。'
                )
            else:
                messages[0]['content'] = messages[0]['content'].replace(
                    '所有世界前提和人物处境都是各自独立的提案。', '已有世界和人物处境由各方案共同沿用。')
            messages.append({'role': 'user', 'content': established})
    return package, messages


def _structured_direction_messages(j: Journal, brief: dict) -> tuple[dict, list[dict]]:
    from nw.craft_specs import build_direction_specs_summary, load_all_craft_specs

    creative = bool(j.request.get('creative_workflow'))
    active_fields = _fields_for(creative)
    package = {'brief': brief, 'branch_head': asdict(j.head), **_creation_input(j),
               'contract': {field: {'name': label, 'max_chars': limit} for field, (label, limit) in active_fields.items()}}
    if creative:
        package['creative_workflow'] = True
    specs_summary = build_direction_specs_summary(load_all_craft_specs(j.store))
    if specs_summary:
        package['craft_specs_summary'] = specs_summary
    if feedback := _previous_rejection(j):
        package['previous_rejection'] = feedback
    prompt = PROMPT + (
        '\n[CREATIVE_WORKFLOW] 本次采用实际创作工作流：每个方向大纲除核心矛盾外，须一并写清'
        '开篇切入瞬间与黄金三章钩子（opening_hook）、从开端到结局的阶段因果路线（story_arcs）、'
        '主角起点盲点→选择→代价→蜕变弧光（protagonist_arc），以及后续世界与人物步骤必须落实的设计条件（design_needs）。'
        if creative else ''
    ) + ('\n' + specs_summary if specs_summary else '')
    return package, [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': canonical(package)}]
