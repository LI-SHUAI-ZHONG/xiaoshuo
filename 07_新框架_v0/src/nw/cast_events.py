"""Joint character/plot planning. A single encounter can span multiple chapters."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Iterable

from nw.cast_event_index import EventIndex, event_kind
from nw.cast_continuity import can_rename, normalize_transients, volume_actors
from nw.protagonist_schedule import MainSchedule, scene_positions

Row = dict[str, Any]


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ''


def _ids(values: Any) -> list[str]:
    if isinstance(values, str):
        values = re.split(r'[、,，；;|｜]+', values)
    return list(dict.fromkeys(x.strip() for x in values if _text(x))) if isinstance(values, (list, tuple)) else []


def event_rows(row: Row) -> list[Row]:
    """Read nested events, or one event per chapter as in the early authoring sample."""
    events = row.get('cast_events')
    if events is None and row.get('event_id') and row.get('participants'):
        events = [{k: row[k] for k in ('event_id', 'title', 'kind', 'owner_id', 'participants') if k in row}]
    if events is None:
        return []
    if not isinstance(events, list) or any(not isinstance(ev, dict) for ev in events):
        raise ValueError('cast_events 应按事件列出参与人物')
    seen: set[str] = set()
    for ev in events:
        parts = ev.get('participants')
        if not _text(ev.get('event_id')) or not isinstance(parts, list) or not parts:
            raise ValueError('每次人物交集要有 event_id 与 participants')
        if ev['event_id'].strip() in seen:
            raise ValueError(f"同一章或阶段中 {ev['event_id']} 重复，请把同一事件合并")
        seen.add(ev['event_id'].strip())
        for p in parts:
            if (not isinstance(p, dict) or not _text(p.get('cast_id'))
                    or p.get('mode') not in ('在场', '场外', '提及')):
                raise ValueError(f"{ev['event_id']} 请按 cast_id 标明人物是在场、场外还是提及")
    return events


def chapter_cast_ids(row: Row) -> list[str]:
    events = event_rows(row)
    if events or 'cast_events' in row:
        return _ids([p['cast_id'] for ev in events for p in ev['participants'] if p['mode'] == '在场'])
    return _ids(row.get('present_cast_ids') or row.get('characters'))


def attach_events(target: Row, source: Row) -> None:
    """Keep lossless events with the outline. Flattened text is never the master copy."""
    events = event_rows(source)
    for key in ('time_id', 'main_event_ids'):
        if key in source:
            target[key] = deepcopy(source[key])
    if events:
        target['cast_events'] = deepcopy(events)
        target['present_cast_ids'] = chapter_cast_ids(source)


def _roster(cards: list[Row], newcomers: Iterable[Row]) -> dict[str, Row]:
    known = {c['card_id']: c['body'] for c in cards if c.get('kind') == 'character'}
    for person in newcomers:
        if not isinstance(person, dict) or not _text(person.get('id')) or not _text(person.get('name')):
            raise ValueError('本卷新增人物请写明 id 和姓名，已有角色沿用原卡编号')
        cid = person['id'].strip()
        if 'character_outline' in person:
            from nw.cast_outline_design import validate_character_outline
            validate_character_outline(person['character_outline'])
        if cid in known and not can_rename(known[cid], person):
            raise ValueError(f'{cid} 与原人物卡冲突')
        if any(other != cid and b.get('name') == person['name'] for other, b in known.items()):
            raise ValueError(f"{person['name']} 已有对应角色，请核对人物编号或区分同名人物")
        old = known.get(cid, {})
        known[cid] = {**person, **old}
        if old and person.get('previous_name') == old.get('name'):
            known[cid]['name'] = person['name']
    return known


def _onstage(rows: Iterable[Row]) -> Iterable[tuple[str, Row]]:
    for row in rows:
        for ev in event_rows(row):
            for p in ev['participants']:
                if p['mode'] == '在场':
                    yield ev['event_id'], p


def _outline_basis(body: Row, eid: str) -> str:
    outline = body.get('character_outline') or {}
    if isinstance(outline, dict):
        for encounter in outline.get('encounters') or ():
            if isinstance(encounter, dict) and encounter.get('event_id') == eid:
                return _text(encounter.get('basis'))
    return ''


def _has_outline(cards: list[Row]) -> bool:
    return any(c.get('kind') == 'character' and c['body'].get('character_outline') for c in cards)


def _validate_event(ev: Row, roster: dict[str, Row], previous: dict[str, tuple[str, Row]],
                    inherited: dict[tuple[str, str], Row], where: str, index: EventIndex) -> None:
    """Validate provenance once per involvement, without converting a recurring cast to new arrivals."""
    index.resolve(ev)
    eid = ev['event_id']
    for p in ev['participants']:
        cid = p['cast_id'].strip()
        body = roster.get(cid)
        if body is None:
            raise ValueError(f'{where}的 {eid} 引用了未知人物 {cid}，请沿用原卡或先声明新增人物')
        p['cast_id'] = cid
        if not _text(p.get('action')) and not _text(p.get('effect')):
            raise ValueError(f'{where}的 {eid} 只列了 {cid}，请写出他在这件事中的作用或影响')
        if p['mode'] != '在场':
            continue
        if body.get('lifecycle_status') in ('dead', 'retired'):
            raise ValueError(f'{where}的 {cid} 已故或永久退场，回忆或消息应与当前在场分开')
        old_eid, prior = previous.get(cid, ('', {}))
        leaving = bool(prior.get('departure') or prior.get('destination'))
        returning = p.get('entry') in ('再入', '再登场', '回归', '返场')
        parent = inherited.get((eid, cid), {})
        if not _text(p.get('basis')):
            # An encounter's original basis cannot justify coming back after walking away.
            if old_eid == eid and (leaving or returning):
                raise ValueError(f'{where}的 {cid} 重新参与 {eid} 需要本次回来的依据')
            if not (old_eid == eid and prior):
                basis = _text(parent.get('basis')) or _outline_basis(body, eid)
                if basis:
                    p['basis'] = basis
                elif (leaving or returning or (ev.get('owner_id') != cid
                      and body.get('character_tier') != 'protagonist' and (body.get('character_tier') or cid != 'char_1'))):
                    raise ValueError(f'{where}的 {cid} 因何参与 {eid}？请补 basis，连续出场沿用同一事件编号')
        previous[cid] = (eid, p)


def validate_stages(story: Row, cards: list[Row], *, volume_index: int | None = None) -> None:
    stages = [s for s in story.get('volume_stages') or () if isinstance(s, dict)]
    if not _has_outline(cards) and not any('cast_events' in s or event_rows(s) for s in stages):
        return
    if not stages:
        raise ValueError('请把人物大纲中与本卷有关的交集排进 volume_stages')
    roster = _roster(cards, story.get('volume_l2_cast') or ())
    index = EventIndex(roster, cards)
    schedule = MainSchedule(cards)
    previous: dict[str, tuple[str, Row]] = {}
    for i, stage in enumerate(stages, 1):
        events = event_rows(stage)
        if not events:
            raise ValueError(f'卷内阶段{i}还没交代谁在做这件事，请补 cast_events，独自行动只写本人')
        for ev in events:
            _validate_event(ev, roster, previous, {}, f'阶段{i}', index)
        stage['cast_events'] = events
        schedule.assign(stage, volume=volume_index)
    used = {ev['event_id'] for s in stages for ev in event_rows(s)}
    if used & schedule.background:
        raise ValueError('只作背景的人物经历可作前因引用，请勿重复安排到阶段')
    if volume_index is not None:
        background = set(_ids(story.get('background_event_ids')))
        if background:
            available = {e['event_id'] for b in roster.values()
                         for key in ('personal_events', 'encounters')
                         for e in (b.get('character_outline') or {}).get(key) or ()
                         if e.get('volume_index') == volume_index}
            if background - available or background & used:
                raise ValueError('background_event_ids 只收本卷留作背景、未排入阶段的人物事件编号')
            story['background_event_ids'] = sorted(background)
        assigned = {m for s in stages for m in s.get('main_event_ids') or ()}
        required = {m for m, e in schedule.events.items() if e.get('volume_index') == volume_index}
        if required - assigned:
            raise ValueError(f'本卷漏排大纲已定的主角事件 {sorted(required - assigned)}')
        schedule.check_protagonist(stages, required)
        scheduled = {(ev['event_id'], p['cast_id']) for s in stages for ev in event_rows(s)
                     for p in ev['participants'] if p['mode'] != '提及'}
        for cid, body in roster.items():
            outline = body.get('character_outline') or {}
            for e in [*(outline.get('encounters') or ()), *(outline.get('personal_events') or ())]:
                if e.get('placement') == 'background' or e['event_id'] in background:
                    continue
                if e.get('volume_index') == volume_index and (e['event_id'], cid) not in scheduled:
                    raise ValueError(f"本卷漏排人物大纲已确定的事件 {cid}/{e['event_id']}，请核对本人或场外安排")


def _local_people(rows: list[Row], cards: list[Row]) -> None:
    for row in rows:
        if isinstance(row, dict) and 'transient_l3_cast' in row:
            row['transient_l3_cast'] = normalize_transients(
                row['transient_l3_cast'], row.get('chapter_index'), cards)


def validate_chapter_events(packet: Row, story: Row, cards: list[Row], *, rolling: bool = False) -> None:
    """Check a batch against its volume and the unwritten handoff without reassigning old chapters."""
    stages = [s for s in story.get('volume_stages') or () if isinstance(s, dict)]
    rows = [c for c in packet.get('detailed_chapters') or () if isinstance(c, dict)]
    from nw.volume_handoff import check_chapter_links
    _local_people(rows, cards)
    schedule = MainSchedule(cards)
    background = schedule.background | set(_ids(story.get('background_event_ids')))
    if background and any(ev['event_id'] in background for row in rows for ev in event_rows(row)):
        raise ValueError('本卷只作背景的人物事件不在本批章纲展开，请核对卷内分配')
    existing = [c for c in story.get('detailed_chapters') or () if isinstance(c, dict)] if rolling else []
    if not any('cast_events' in c or event_rows(c) for c in stages + existing + rows) and not _has_outline(cards):
        check_chapter_links(story, rows)
        return
    if not rows:
        raise ValueError('请把本段人物交集分配给每一章的 detailed_chapters')
    roster = _roster(cards, [*(story.get('volume_l2_cast') or ()), *(packet.get('new_l2_cast') or ())])
    if any(type(c.get('chapter_index')) is not int or c['chapter_index'] < 1 for c in rows):
        raise ValueError('人物分章需要明确的正整数章号')
    numbers = [c['chapter_index'] for c in rows]
    if any(n != numbers[0] + i for i, n in enumerate(numbers)):
        raise ValueError('逐章详纲需按章号连续排列，不能漏章或重复')
    index = EventIndex(roster, cards)
    index.remember(stages)
    index.remember(existing)
    previous = {p['cast_id']: (eid, p) for eid, p in _onstage(existing)}
    from nw.workflow_v2 import _parse_chapter_bounds
    windows = [(_parse_chapter_bounds(s, 0), s) for s in stages]
    for c in rows:
        n = c['chapter_index']
        current = [s for (lo, hi), s in windows if not lo or lo <= n <= hi]
        if windows and not current:
            raise ValueError(f'第{n}章超出本卷各阶段的章号范围，请核对卷纲和本批的全书章号')
        inherited = {(eid, p['cast_id']): p for eid, p in _onstage(current)}
        outside = {ev['event_id'] for _, s in windows for ev in event_rows(s)} - {
            ev['event_id'] for s in current for ev in event_rows(s)}
        events = event_rows(c)
        if not events or not chapter_cast_ids(c):
            raise ValueError(f'第{n}章缺 cast_events 中的在场人物，独处时只列本人')
        for ev in events:
            if ev['event_id'] in outside:
                raise ValueError(f"第{n}章不是事件 {ev['event_id']} 所在的阶段，请核对卷纲的实际交会时机")
            _validate_event(ev, roster, previous, inherited, f'第{n}章', index)
        ids = chapter_cast_ids(c)
        if c.get('present_cast_ids') and set(_ids(c['present_cast_ids'])) != set(ids):
            raise ValueError(f'第{n}章出场名单与事件不符，请核对仅提及、场外与在场的区分，实际安排为 {ids}')
        c.update(cast_events=events, present_cast_ids=ids)
        schedule.assign(c, stages=current)
    check_chapter_links(story, rows)
    # Check only stages that finish in this batch. Never force everyone into every chapter.
    for (lo, hi), stage in windows:
        if not lo or not numbers[0] <= hi <= numbers[-1]:
            continue
        written = [c for c in existing + rows if lo <= c['chapter_index'] <= hi]
        assignments = {(ev['event_id'], p['cast_id'], p['mode']): p
                       for c in written for ev in event_rows(c) for p in ev['participants']}
        covered = {mid for c in written for mid in c.get('main_event_ids') or ()}
        missing = sorted(set(stage.get('main_event_ids') or ()) - covered)
        for ev in event_rows(stage):
            for p in ev['participants']:
                key = (ev['event_id'], p['cast_id'], p['mode'])
                if key not in assignments:
                    missing.append('/'.join(key))
                elif p.get('departure') and not assignments[key].get('departure'):
                    missing.append('/'.join(key) + '的离场安排')
        if missing:
            raise ValueError(f"第{lo}至{hi}章漏排卷纲里的人物交集：{'、'.join(missing)}，请核对原事件与实际参与章")


def first_planned(volume: Row) -> dict[str, int]:
    found: dict[str, int] = {}
    for row in volume.get('detailed_chapters') or ():
        if isinstance(row, dict) and type(n := row.get('chapter_index')) is int and n > 0:
            locals_here = [p['id'] for p in row.get('transient_l3_cast') or ()
                           if isinstance(p, dict) and _text(p.get('id'))]
            for cid in [*chapter_cast_ids(row), *locals_here]:
                found[cid] = min(found.get(cid, n), n)
    return found


def volume_card_specs(cards: list[Row], volume_id: str, volume: Row, volume_index: int) -> list[tuple[str, str, Row]]:
    """Create new volume actors and publish the schedule in the same branch revision."""
    _local_people(volume.get('detailed_chapters') or [], cards)
    existing = {c['card_id']: c['body'] for c in cards if c['kind'] == 'character'}
    # Replacing this volume's draft must also replace its planned local appearances.
    current = [c for c in cards if c.get('card_id') != volume_id]
    current.append({'kind': 'volume', 'card_id': volume_id, 'body': volume})
    changes = volume_actors(current, volume.get('volume_l2_cast') or (), volume_index)
    known = {**existing, **changes}
    prior = [first_planned(c['body']) for c in cards if c['kind'] == 'volume' and c['card_id'] != volume_id]
    scheduled = first_planned(volume)
    specs = [(volume_id, 'volume', volume)]
    for cid, body in known.items():
        name = body.get('name')
        first = scheduled.get(cid) or scheduled.get(name)
        if first:
            # Keep the earliest actual schedule from other volumes, not the latest batch's first match.
            older = [ch for schedule in prior if (ch := schedule.get(cid) or schedule.get(name))]
            if prior and cid in existing and type(old := body.get('first_appear_chapter')) is int and old > 0:
                older.append(old)
            body = dict(body, first_appear_chapter=min(first, *older) if older else first)
        if existing.get(cid) != body:
            specs.append((cid, 'character', body))
    return specs


def character_timeline(cards: list[Row], cid: str, history: Row | None = None) -> Row:
    """Read through the active cards only. A planned appearance is never proof of an actual one."""
    history = history or {}
    profile = next((c['body'] for c in cards if c['kind'] == 'character' and c['card_id'] == cid), {})
    result: Row = {'cast_id': cid, 'name': profile.get('name'), 'outline': profile.get('character_outline'),
                   'stages': [], 'chapters': [], 'scenes': scene_positions(cards, actor=cid), 'first_in_volume': {},
                   'onstage': history.get('onstage', {}).get(cid, []),
                   'mentioned': history.get('mentioned', {}).get(cid, []),
                   'unverified_chapters': history.get('unverified_chapters', [])}
    for card in cards:
        if card['kind'] != 'volume':
            continue
        vid, body = card['card_id'], card['body']
        first = first_planned(body)
        if n := first.get(cid) or first.get(profile.get('name')):
            result['first_in_volume'][vid] = n
        for kind, key in [('stages', 'volume_stages'), ('chapters', 'detailed_chapters')]:
            for row in body.get(key) or ():
                if not isinstance(row, dict):
                    continue
                for ev in event_rows(row):
                    for p in ev['participants']:
                        if p['cast_id'] == cid:
                            result[kind].append({**p, 'volume': vid, 'event_id': ev['event_id'], 'kind': event_kind(ev),
                                                 'main_event_ids':ev.get('main_event_ids', []), 'time_id':ev.get('time_id'),
                                                 'title': ev.get('title') or row.get('title'),
                                                 'position': row.get('chapter_index') or row.get('chapter_range')})
    # Short books can place encounters directly in their chapter cards. Do not count
    # a normal volume assignment twice when the same chapter has already been staged.
    assigned = {(r['position'], r['event_id']) for r in result['chapters']}
    for card in cards:
        if card['kind'] != 'chapter':
            continue
        body = card['body']
        key = re.search(r'(\d+)$', card['card_id'])
        n = int(key[1]) if key else body.get('updated_at_chapter')
        for ev in event_rows(body):
            if (n, ev['event_id']) in assigned:
                continue
            for p in ev['participants']:
                if p['cast_id'] == cid:
                    result['chapters'].append({**p, 'kind':event_kind(ev), 'event_id':ev['event_id'], 'title':ev.get('title') or body.get('title'),
                                               'main_event_ids':ev.get('main_event_ids', []), 'time_id':ev.get('time_id'),
                                               'position':n, 'source':'chapter'})
    result['chapters'].sort(key=lambda row: int(row['position'] or 0))
    return deepcopy(result)


def event_schedule(cards: list[Row], eid: str) -> Row:
    """Author's view of an event from its first outline to the chapters and related causes."""
    result: Row = {'event_id': eid, 'people': [], 'stages': [], 'chapters': []}
    linked: set[str] = set()
    result['scenes'] = scene_positions(cards, key=eid)
    by_time = eid.startswith('T-')
    schedule = MainSchedule(cards)
    if by_time:
        result['protagonist_events'] = [e for e in schedule.events.values() if e['time_id'] == eid]
        linked.update(e['event_id'] for e in result['protagonist_events'])
    if main := schedule.events.get(eid):
        matches = {key:sorted(schedule.people.get(key, set())) for key, mids in schedule.links.items() if eid in mids}
        result.update(kind='protagonist', protagonist_event=main, linked_people=matches)
        linked.update(matches)
    elif eid.startswith('X-') and eid in schedule.links:
        result['kind'] = 'encounter'
        linked.update(schedule.links[eid])
    assigned: set[tuple[int, str]] = set()
    for c in cards:
        if c['kind'] != 'character':
            continue
        body = c['body']
        outline = body.get('character_outline') or {}
        for key, kind in [('personal_events', 'personal'), ('encounters', 'encounter')]:
            for e in outline.get(key) or ():
                if (e.get('event_id') == eid or by_time and e.get('time_id') == eid
                        or eid in (e.get('main_event_ids') or ())):
                    result.setdefault('kind', kind)
                    linked.add(e['event_id'])
                    linked.update(e.get('main_event_ids') or ())
                    result['people'].append({**e, 'cast_id':c['card_id'], 'name':body.get('name')})
                    linked.update(e.get('personal_event_ids') or ())
                if eid in (e.get('personal_event_ids') or ()):
                    linked.add(e['event_id'])
    for c in sorted(cards, key=lambda c: c['kind'] == 'chapter'):
        if c['kind'] not in ('volume', 'chapter'):
            continue
        body = c['body']
        if c['kind'] == 'chapter':
            key = re.search(r'(\d+)$', c['card_id'])
            n = int(key[1]) if key else body.get('updated_at_chapter')
            groups = [('chapters', [dict(body, chapter_index=n)])]
        else:
            groups = [('stages',body.get('volume_stages') or []), ('chapters',body.get('detailed_chapters') or [])]
        for group, rows in groups:
            for row in rows:
                if not isinstance(row, dict):
                    continue
                for ev in event_rows(row):
                    if by_time and ev.get('time_id') != eid:
                        continue
                    for p in ev['participants']:
                        if eid in (p.get('personal_event_ids') or ()):
                            linked.add(ev['event_id'])
                    if ev['event_id'] != eid:
                        if not by_time and eid not in (ev.get('main_event_ids') or ()):
                            continue
                        linked.add(ev['event_id'])
                    else:
                        result['kind'] = event_kind(ev)
                        linked.update(ev.get('main_event_ids') or ())
                    for p in ev['participants']:
                        linked.update(p.get('personal_event_ids') or ())
                    position = row.get('chapter_index') or row.get('chapter_range')
                    slot = position, ev['event_id']
                    if c['kind'] == 'chapter' and slot in assigned:
                        continue
                    if group == 'chapters':
                        assigned.add(slot)
                    result[group].append({'source':c['card_id'], 'position':position, **ev})
    if by_time and (linked or result['scenes']):
        result.update(kind='period', time_id=eid)
    if 'kind' not in result:
        raise ValueError(f'本分支暂无编号 {eid} 的人物事件或时期')
    result['chapters'].sort(key=lambda row: int(row['position'] or 0))
    result['related_event_ids'] = sorted(linked - {eid})
    return deepcopy(result)
