"""Read the design as it was delivered by each job, including intermediate steps."""
import json
import re

from nw import story_order
from nw.book_directions import AUTO_PROPOSAL
from nw.volume_composition import complete_arc


OPENING = {
    story_order.DESIGN: ('全书设计', 'contract_summary'),
    story_order.SYNOPSIS: ('世界总纲', 'world_outline'),
    story_order.WORLD: ('世界设计', 'world_cards'),
    story_order.CAST: ('人物设计', 'character_cards'),
    story_order.RELATIONS: ('初始人物关系', 'character_relations'),
}


def opening_step(key: str | None) -> str | None:
    # Retry, lookup and batched requests still belong to their original step.
    if key and key.startswith('sixstep:book_outline:'):
        name = ':'.join(key.split(':')[:3])
        if name in OPENING:
            return name
    return None


_VOLUME_PART = re.compile(
    r'^sixstep:volume_outline:(\d+):(sub1_story|stage_edit|arc:\d+|arrange|\d+_\d+:allocate)'
    r'(?::kb\d+)?(?::jsonfix)?$'
)


def volume_part(key: str | None) -> tuple[str, str] | None:
    """Name one logical request, including its optional lookup or formatting repair."""
    if match := _VOLUME_PART.fullmatch(key or ''):
        return match[1], match[2]
    return None


def _volume_label(number: str, part: str) -> str:
    if part.startswith('arc:'):
        name = '支线 ' + part.split(':')[1]
    elif part.endswith(':allocate'):
        name = '分配第 ' + part.split(':')[0].replace('_', '–') + ' 章'
    else:
        name = {'sub1_story': '整体卷纲', 'stage_edit': '卷纲复核', 'arrange': '统筹剧情与分章'}[part]
    return f'第 {number} 卷 · {name}'


def design_label(key: str | None) -> str | None:
    if name := opening_step(key):
        return OPENING[name][0]
    if part := volume_part(key):
        return _volume_label(*part)
    if key and key.startswith(story_order.DEVELOPMENT):
        return '人物大纲与世界发展'
    if key == AUTO_PROPOSAL:
        return '小说立项书'
    return None


def volume_nodes(job: dict, steps: list[dict], results: dict) -> list[dict]:
    """Use this job's recorded candidates. Only the committed card represents the whole volume."""
    grouped = {}
    for step in steps:
        if part := volume_part(step['step_key']):
            grouped[part] = step
    current = volume_part(job.get('step'))
    if current:
        grouped.setdefault(current, {})
    multipart = any(key == 'arrange' or key.startswith('arc:') or key.endswith(':allocate') for _, key in grouped)
    nodes = []
    for (number, key), step in grouped.items():
        label = _volume_label(number, key)
        task = step.get('output', {}).get('task_id')
        value = results.get(task)
        if not isinstance(value, dict) or 'kb_query' in value or step.get('status') != 'DONE':
            value = None
        if value and key == 'sub1_story' and value.get('sub_arcs') and job['status'] == 'RUNNING':
            multipart = True
        active = current == (number, key)
        state = 'done' if value else 'pending'
        if active and job['status'] in ('BLOCKED', 'REJECTED', 'WAITING'):
            state = job['status'].lower()
            value = None
        elif job['status'] == 'RUNNING' and (step.get('status') == 'STARTED' or (active and not value)):
            state = 'running'
        if value and key.startswith('arc:'):
            if title := value.get('title'):
                label += f' · {title}'
            # The workflow assigns IDs to passages after the model call. Show those same IDs
            # before approval, even when the job has not reached the scheduling step yet.
            if isinstance(value.get('id'), str) and value.get('passages'):
                try:
                    arc = complete_arc({'id': value['id'], 'title': title or value['id']}, value)
                except ValueError:
                    pass  # Still show the historical raw result, if its schema predates this one.
                else:
                    value = {**value, **arc}
                    value.pop('arc_status', None)
            value = {'title': label, 'sub_arcs': [value]}
        output = {'members': [{'kind': 'volume', 'body': value}]} if value else None
        nodes.append({'id': f"{job['id']}:volume_outline:{number}:{key}", 'stage': 'volume_outline',
                      'scope': 'volume', 'substep': key, 'label': label, 'status': state,
                      'output': output, 'children': []})
    # An old complete volume, or one without a separate storyline, keeps its single existing node.
    return nodes if multipart or current or any(n['status'] == 'running' for n in nodes) else []


def saved_cards(store, job_id: str, stage: str) -> list[dict]:
    # A later volume or revision may already have altered the same card IDs.
    rows = store.connection.execute('''
        SELECT c.card_id, c.version, c.kind, c.body_json
        FROM novel_steps s JOIN json_each(s.output_json, '$.cards') AS ref
        JOIN cards c ON c.card_id=json_extract(ref.value,'$.card_id')
                    AND c.version=json_extract(ref.value,'$.version')
        WHERE s.job_id=? AND s.step_key=? AND s.status='DONE'
        ORDER BY ref.key
    ''', (job_id, f'sixstep_saved:{stage}'))
    return [{'card_id': r['card_id'], 'version': r['version'], 'kind': r['kind'],
             'body': json.loads(r['body_json'])} for r in rows]


def design_gate_name(gate: dict, steps: list[dict]) -> str | None:
    if gate.get('kind') == 'book_outline_approval':
        body = (gate.get('book_outline') or {}).get('body', {})
        return '开篇设定与大纲' if body.get('opening_design') else '大纲'
    if gate.get('kind') == 'story_cards_approval':
        if any(row['step_key'].startswith(story_order.DEVELOPMENT) for row in steps):
            return '人物大纲与世界发展'
        return '世界卡和人物卡'
    if gate.get('kind') == 'volume_outline_approval':
        return '卷纲'
    return None


def opening_nodes(job: dict, steps: list[dict], book: dict | None, results: dict) -> list[dict]:
    """Show the book's initial design separately from the post-outline cards."""
    body = (book or {}).get('body', {})
    opening = body.get('opening_design') or {}
    by_step = {name: [row for row in steps if opening_step(row['step_key']) == name] for name in OPENING}
    if not opening and not any(by_step.values()) and not opening_step(job.get('step')):
        return []
    # Older books go directly from the contract to the outline.
    legacy = not opening and not any(by_step[name] for name in OPENING if name != story_order.DESIGN) and (
        book or any(row['step_key'] == 'sixstep:book_outline' for row in steps))
    split_world = bool(by_step[story_order.SYNOPSIS]) or opening_step(job.get('step')) == story_order.SYNOPSIS
    parts = {name: [part for row in rows if isinstance(part := results.get(row['output'].get('task_id')), dict)
                    and 'kb_query' not in part] for name, rows in by_step.items()}

    def field_value(step: str, field: str) -> list | str | None:
        if opening:
            return opening.get(field)
        values = [part[field] for part in parts[step] if field in part]
        if not values or field == 'world_outline':
            return values[-1] if values else None
        return [item for group in values for item in group]

    nodes = []
    people = field_value(story_order.CAST, 'character_cards') or []
    names = {c['id']: c['name'] for c in people if c.get('id') and c.get('name')}
    for name, (label, field) in OPENING.items():
        if legacy and name != story_order.DESIGN:
            continue
        if name == story_order.SYNOPSIS and not split_world:
            continue
        if name == story_order.WORLD and split_world:
            label = '世界专项卡'
        rows = by_step[name]
        if name == story_order.DESIGN:
            value = parts[name][-1] if parts[name] else body.get(field)
            output = {'contract': value} if value else None
        else:
            value = field_value(name, field)
            output = {'opening_design': {field: value}} if value is not None else None
            if name == story_order.WORLD and output:
                world = output['opening_design']
                if not split_world and (text := field_value(name, 'world_outline')):
                    world['world_outline'] = text
                if secrets := field_value(name, 'world_secrets'):
                    world['world_secrets'] = secrets
                # The author can compare the truth with each person's knowledge in one place.
                if known := field_value(story_order.CAST, 'secret_knowledge'):
                    world.update(secret_knowledge=known, names=names)
            if name == story_order.RELATIONS and output and value:
                output['opening_design']['names'] = names
        state = 'done' if output else 'pending'
        if job['status'] == 'BLOCKED' and opening_step(job.get('step')) == name:
            state = 'blocked'
        elif rows and rows[-1]['status'] == 'STARTED' and job['status'] == 'RUNNING':
            state = 'running'
        nodes.append({'id': f"{job['id']}:{name}", 'stage': 'book_outline', 'substep': name.rsplit(':', 1)[1],
                      'scope': 'book', 'label': label, 'status': state, 'output': output, 'children': []})
    return nodes
