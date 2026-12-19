"""The two directions of a relationship are independently authored 2C records."""
from __future__ import annotations

from typing import Any


_RELATION_ALIASES = {
    'counterparty_camp': ('camp', 'faction_camp'),
    'initial_status': ('starting_status',),
    'connection_event': ('meeting_event', 'trigger_event'),
    'perceived_tier': ('tier_gap', 'power_dynamic'),
    # The older attitude often records a private judgement, even for an ally.
    'surface_attitude': ('surface',),
    'true_attitude': ('hidden_attitude', 'hidden'),
    'trust': ('trust_level',),
    'shared_history': ('history',),
    'knows_about_target': ('cognition_gap', 'blind_spot'),
    'knowledge_source': ('information_source', 'knows_from'),
    'evolution_path': ('trajectory', 'relation_arc'),
    'attitude_evolution_stages': ('attitude_stages', 'shift_stages'),
}
_SOURCE_KEYS = ('character_id', 'source_id', 'from_id', 'card_id', 'id')
_RELATIONS = ('asymmetric_relations', 'relationships', 'relations')
_GROUPS = ('character_relations', *_RELATIONS, 'faction_relations', 'cast_relations')
_SUBPLOTS = ('npc_autonomous_events', 'npc_events', 'independent_subplot_arcs', 'independent_subplots', 'subplot_arcs')


def _present(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None and value != [] and value != {}


def _first(row: dict, *fields: str) -> Any:
    return next((row[k] for k in fields if _present(row.get(k))), '')


def _name(row: dict, *fields: str) -> str:
    return str(_first(row, *fields)).strip()


def _merge_details(dest: dict, src: dict) -> None:
    """An empty partial update cannot erase the other step's evidence."""
    for key, value in src.items():
        if not _present(value):
            continue
        previous = dest.get(key)
        if isinstance(previous, list) and isinstance(value, list):
            dest[key] = previous + [item for item in value if item not in previous]
        elif isinstance(previous, dict) and isinstance(value, dict):
            dest[key] = dict(previous)
            _merge_details(dest[key], value)
        else:
            dest[key] = value


def _conflicting_views(first: dict, second: dict) -> bool:
    return any(
        _present(first.get(k)) and _present(second.get(k)) and first[k] != second[k]
        and not (isinstance(first[k], list) and isinstance(second[k], list))
        for k in (*_RELATION_ALIASES, 'target_name')
    )


def canonical_relations(rows: Any, names: dict[str, str] | None = None) -> list[dict]:
    """Keep long text, structured changes, evidence and unknown historical fields intact."""
    names = names or {}
    ids = {name: cid for cid, name in names.items() if name}
    targets: dict[str, dict] = {}
    records = []
    for raw in rows if isinstance(rows, list) else ():
        if not isinstance(raw, dict):
            continue
        tid = _name(raw, 'target_id', 'target_character_id', 'related_to', 'to_id', 'id')
        name = _name(raw, 'target_name', 'target_character', 'target', 'name')
        if not tid and not name:
            continue
        tid = ids.get(tid, tid) if tid and tid not in names else tid
        tid = tid or ids.get(name, name)
        row = dict(raw)
        row['target_id'] = tid
        row['target_name'] = name or names.get(tid) or tid
        for canonical, aliases in _RELATION_ALIASES.items():
            value = _first(raw, canonical, *aliases)
            if _present(value):
                row[canonical] = value
        attitude = _first(row, 'attitude', 'surface_attitude', 'relation_type', 'relationship', 'relation', 'dynamic')
        if _present(attitude):
            row['attitude'] = attitude
        context = _first(row, 'asymmetric_context', 'context', 'description', 'tension')
        if _present(context):
            row.setdefault('true_attitude', context)
            row.setdefault('knows_about_target', context)
        target = targets.get(tid)
        # Some historical calls repeat an ID with two different accounts. Do not
        # silently replace either account or combine them into a fictitious one.
        if target is None or _conflicting_views(target, row):
            target = targets[tid] = {}
            records.append(target)
        _merge_details(target, row)
    return records


def supplement_relations(card: dict, additions: list[dict], names: dict[str, str]) -> None:
    """2C revises a draft direction from 2B, retaining any unsuperseded evidence."""
    current = canonical_relations(_first(card, *_RELATIONS), names)
    drafts = {item['target_id']: item for item in current}
    for item in additions:
        if (draft := drafts.pop(item['target_id'], None)) is not None:
            _merge_details(draft, item)
        else:
            current.append(dict(item))
    if current:
        card['asymmetric_relations'] = current


def relation_entries(data: dict, names: dict[str, str], *, strict: bool = False) -> list[dict]:
    """Read nested lists and the old source_id/target_id and character_id/related_to forms."""
    ids = {name: cid for cid, name in names.items() if name}
    entries = []
    rows = []
    for key in ('character_cards', *_GROUPS):
        if key not in data:
            continue
        if isinstance(data[key], list):
            rows.extend(data[key])
        elif strict:
            raise ValueError(f'2C {key} 应为数组。')
    for raw in rows:
        if not isinstance(raw, dict):
            if strict:
                raise ValueError('2C 每份人物关系都应为对象。')
            continue
        cid = _name(raw, *_SOURCE_KEYS)
        name = _name(raw, 'character_name', 'source_name', 'name')
        cid = cid or ids.get(name, '')
        if strict and (cid not in names or (name and names[cid] != name)):
            raise ValueError(f'2C 请核对关系发起人的姓名和编号 {name} {cid}。')
        nested = _first(raw, *_RELATIONS)
        if not nested and any(raw.get(key) for key in ('target_id', 'target_name', 'related_to', 'to_id')):
            nested = [{k: v for k, v in raw.items() if k not in (*_SOURCE_KEYS, 'name', 'character_name', 'source_name')}]
        if strict and nested and not isinstance(nested, list):
            raise ValueError(f'2C 请用 asymmetric_relations 数组交付 {cid} 的关系。')
        if strict and isinstance(nested, list):
            for item in nested:
                if not isinstance(item, dict) or not canonical_relations([item], names):
                    raise ValueError(f'2C 请指明 {cid} 的关系对象。')
        rels = canonical_relations(nested, names)
        for rel in rels:
            tid = rel['target_id']
            if strict and (tid not in names or rel['target_name'] != names[tid] or tid == cid):
                raise ValueError(f'2C 请核对 {cid} 指向的关系对象 {tid}，应为 2B 中另一位人物。')
        entries.append({**raw, 'character_id': cid, 'asymmetric_relations': rels})
    return entries


def validate_relation_plan(data: dict, cards: list[dict]) -> None:
    """Require plans for shared events, never infer acquaintances from time or roster size."""
    names = {_name(c, 'id', 'card_id', 'character_id'): _name(c, 'name', 'character_name') for c in cards}
    edges: dict[tuple[str, str], dict] = {}
    for row in relation_entries(data, names, strict=True):
        for rel in row['asymmetric_relations']:
            edge = row['character_id'], rel['target_id']
            if edge in edges and _conflicting_views(edges[edge], rel):
                raise ValueError(f'2C 请核对 {edge[0]} 对 {edge[1]} 的重复关系，分别写开局判断和日后的变化。')
            _merge_details(edges.setdefault(edge, {}), rel)
    if data.get('character_cards') is not cards:
        # A split delivery may already contain one or both directions in 2B.
        # Validate the actual result of supplement_relations without changing either input.
        for row in relation_entries({'character_cards': cards}, names):
            for draft in row['asymmetric_relations']:
                edge = row['character_id'], draft['target_id']
                if edge[1] not in names or edge[0] == edge[1]:
                    continue
                result = dict(draft)
                _merge_details(result, edges.get(edge, {}))
                edges[edge] = result
    for (cid, tid), rel in edges.items():
        status = rel.get('initial_status')
        if not status or not _present(rel.get('knows_about_target')):
            raise ValueError(f'2C {cid} 对 {tid} 缺少开局关系 initial_status 或本人认知 knows_about_target。')
        if not _first(rel, 'shared_history', 'connection_event'):
            raise ValueError(f'2C 请写出 {cid} 对 {tid} 已有的往事或计划中的交集。')
        if status == 'strangers_at_ch1' and not _present(rel.get('connection_event')):
            raise ValueError(f'2C 请写出 {cid} 和 {tid} 将来何时因何事相识 connection_event。')
        if status != 'strangers_at_ch1':
            missing = [k for k in ('surface_attitude', 'true_attitude', 'trust') if not _present(rel.get(k))]
            if missing:
                raise ValueError(f'2C {cid} 对 {tid} 请补 {"、".join(missing)}。')
        if (tid, cid) not in edges:
            raise ValueError(f'2C 请另从 {tid} 自己的角度写对 {cid} 的判断，未相识须区分当下和以后。')

    # A participant can affect the same outcome offstage without knowing the others.
    # Read the same event-level overlay as outline_revisions, including a partial
    # update that changes a consequence but leaves the original knowledge intact.
    updates = data.get('character_outline_updates', [])
    if not isinstance(updates, list):
        raise ValueError('2C 的 character_outline_updates 应为数组。')
    changes = {_name(item, 'character_id'): item for item in updates if isinstance(item, dict)}
    shared: dict[str, dict[str, dict]] = {}
    for card in cards:
        cid = _name(card, 'id', 'card_id', 'character_id')
        if card.get('character_tier') in ('supporting', 'ordinary', 'L3', 'transient'):
            continue
        encounters: dict[str, dict] = {}
        for source in (card, changes.get(cid, {})):
            outline = source.get('character_outline')
            if not isinstance(outline, dict):
                continue
            events = outline.get('encounters', [])
            if not isinstance(events, list):
                raise ValueError(f'2C 请核对 {cid} 的交集数组 encounters。')
            for event in events:
                if isinstance(event, dict) and (eid := _name(event, 'event_id')):
                    encounters.setdefault(eid, {}).update(event)
        for eid, event in encounters.items():
            # An old index retained only as biography does not establish acquaintance.
            if event.get('placement') == 'background':
                continue
            shared.setdefault(eid, {})[cid] = event
    for eid, participants in shared.items():
        if len(participants) < 2:
            continue
        local = {cid for cid, event in participants.items() if event.get('mode') not in ('场外', '提及')}
        for cid, event in sorted(participants.items()):
            # A sole on-site recipient can discover a result without meeting its originator.
            # Older plans use knowledge alone for an indirect intersection.
            if _present(event.get('knowledge')) and (event.get('mode') != '在场' or local == {cid}):
                continue
            if not any((cid, other) in edges for other in participants):
                raise ValueError(f'2C 交集 {eid} 缺少 {cid} 的关系安排。请按双方立场写实际往来，'
                                 '若只在场外影响同一件事，请在交集补写 knowledge 说明各人当时所知。')


def _offscreen_item(raw: dict, *, scheme: bool) -> dict:
    event = dict(raw)
    if scheme:
        aliases = {
            'mastermind_id': ('actor_id',), 'mastermind_name': ('mastermind', 'actor'),
            'motive_and_obsession': ('motive',), 'target_and_stakes': ('target', 'goal'),
            'stages': ('plan_steps', 'event'), 'exposure_weakness': ('weakness',), 'trigger_window': ('trigger',),
        }
    else:
        aliases = {
            'id': ('subplot_id',), 'actors': ('participating_characters', 'character_id', 'actor_id', 'actor'),
            'trigger_window': ('trigger_event', 'trigger'), 'faction_stance': ('camp',),
            'offscreen_actions': ('autonomous_actions', 'autonomous_action', 'event'),
            'world_impact': ('macro_impact',), 'convergence_impact': ('plot_turning_impact', 'impact', 'collision_point'),
        }
    for field, old in aliases.items():
        val = _first(raw, field, *old)
        if _present(val):
            event[field] = val
    if not scheme and event.get('actors') and not isinstance(event['actors'], list):
        event['actors'] = [event['actors']]
    title = _name(event, 'title', 'name', 'id', 'actor', 'mastermind_name', 'character_id')
    if not title and event.get('actors'):
        title = '、'.join(map(str, event['actors']))
    if title:
        event['title'] = title
    return event


def offscreen_rows(data: dict, *, scheme: bool = False, strict: bool = False) -> list[dict]:
    """Older calls could split a single thread's action and progression across two keys."""
    records: list[dict] = []
    by_id: dict[str, dict] = {}
    by_title: dict[str, dict] = {}
    for key in ('villain_schemes', 'antagonist_schemes') if scheme else _SUBPLOTS:
        if key in data and not isinstance(data[key], list):
            if strict:
                raise ValueError(f'2C {key} 应为数组。')
            continue
        titles_in_group = set()
        for raw in data.get(key) or ():
            item = _offscreen_item(raw, scheme=scheme) if isinstance(raw, dict) else {}
            title = item.get('title')
            if not title:
                if strict:
                    raise ValueError(f'2C {key} 的每一项请写明事件名称和行动者。')
                continue
            eid = _name(item, 'id')
            # A repeated actor is not a thread identity; join by title only across legacy lists.
            record = by_id.get(eid) or (by_title.get(title) if title not in titles_in_group else None)
            titles_in_group.add(title)
            if record is None or (eid and eid not in by_id and record.get('id')):
                record = {}
                records.append(record)
                by_title[title] = record
            if eid:
                by_id[eid] = record
            _merge_details(record, item)
    if strict:
        for item in records:
            actor = _first(item, 'mastermind_id', 'mastermind_name') if scheme else item.get('actors')
            action = _first(item, 'target_and_stakes', 'stages') if scheme else _first(item, 'offscreen_actions', 'progression')
            if not actor or not action:
                raise ValueError(f'2C 请交代「{item["title"]}」的行动者和实际打算。')
    return records
