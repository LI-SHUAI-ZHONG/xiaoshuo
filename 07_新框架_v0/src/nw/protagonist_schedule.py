"""Resolve the protagonist's global events independently of chapter numbers and scene presence."""
from __future__ import annotations

from typing import Any

Row = dict[str, Any]


def _ids(row: Row) -> list[str]:
    supplied = row.get('main_event_ids', [])
    if (not isinstance(supplied, list) or any(not isinstance(i, str) or not i.strip() for i in supplied)
            or len(set(supplied)) != len(supplied)):
        raise ValueError('main_event_ids 需列出不重复的主角事件编号')
    return supplied


class MainSchedule:
    def __init__(self, cards: list[Row]) -> None:
        book = next((c['body'] for c in reversed(cards) if c.get('kind') == 'plot'), {})
        self.events = {e['event_id']: e for e in book.get('protagonist_events') or ()}
        self.links: dict[str, set[str]] = {}
        self.people: dict[str, set[str]] = {}
        self.background: set[str] = set()
        self.times: dict[str, set[str]] = {}
        self.protagonists: set[str] = set()
        for mid, m in self.events.items():
            for eid in m.get('encounter_ids') or ():
                self.links.setdefault(eid, set()).add(mid)
        for c in cards:
            if c.get('kind') != 'character':
                continue
            actor, body = c['card_id'], c['body']
            if body.get('character_tier') == 'protagonist' or (body.get('name') and body.get('name') == book.get('protagonist_name')):
                self.protagonists.add(actor)
            plan = body.get('character_outline') or {}
            for e in [*(plan.get('encounters') or ()), *(plan.get('personal_events') or ())]:
                eid = e['event_id']
                if e.get('placement') == 'background':
                    self.background.add(eid)
                    continue
                self.people.setdefault(eid, set()).add(actor)
                if e.get('time_id'):
                    self.times.setdefault(eid, set()).add(e['time_id'])
                if e.get('main_event_ids'):
                    self.links.setdefault(eid, set()).update(e['main_event_ids'])
        # A shared event can still matter to one participant while another only recalls it.
        self.background.difference_update(self.people)
        for eid in self.background:
            self.links.pop(eid, None)

    def assign(self, row: Row, *, stages: list[Row] | None = None, volume: int | None = None,
               candidates: set[str] | None = None) -> None:
        """Bind a chapter or stage once. Links locate the story, participants decide who actually appears."""
        if not self.events:
            return
        allowed = {mid for mid, e in self.events.items() if not volume or e.get('volume_index') in (None, volume)}
        if candidates is not None:
            allowed &= candidates
        scheduled = {mid for stage in stages or () for mid in _ids(stage)}
        if scheduled:
            allowed &= scheduled
        named = _ids(row)
        if set(named) - allowed:
            raise ValueError(f"本段主角事件 {named} 不在当前已排范围，请核对原卷及全书编号")
        clock = row.get('time_id')
        if clock is not None and (not isinstance(clock, str) or not clock.startswith('T-') or not clock[2:].strip()):
            raise ValueError('故事时期 time_id 请沿用 T- 编号')
        available = set(named) or allowed
        resolved: set[str] = set()
        for event in row.get('cast_events') or ():
            eid = event['event_id']
            actual = {p['cast_id'] for p in event['participants'] if p['mode'] == '在场'}
            direct = eid.startswith('M-')
            if direct and self.protagonists and not actual & self.protagonists:
                raise ValueError(f'{eid} 是主角亲自参与的事，只有别人在场时应使用其个人事件或另有依据的交集')
            parent = {mid for s in stages or () for ev in s.get('cast_events') or ()
                      if ev.get('event_id') == eid for mid in _ids(ev)}
            fixed = {eid} if direct else parent or self.links.get(eid, set())
            possible = available & fixed if fixed else available
            chosen = set(_ids(event))
            epoch = event.get('time_id')
            if epoch is not None and (not isinstance(epoch, str) or not epoch.startswith('T-') or not epoch[2:].strip()):
                raise ValueError(f'{eid} 的 time_id 请沿用 T- 编号')
            personal = eid.startswith('P-') or event.get('kind') == 'personal'
            # Personal business may predate its eventual impact. A link is not a synchronization order.
            if personal and fixed and not chosen and not parent:
                periods = self.times.get(eid, set())
                if not possible or (periods and not any(self.events[m]['time_id'] in periods for m in possible)):
                    fixed = possible = set()
            if not personal and (epoch or clock) and len(possible) > 1:
                possible = {mid for mid in possible if self.events[mid]['time_id'] == (epoch or clock)}
            if chosen - possible or (fixed and not possible):
                raise ValueError(f'{eid} 与当前主角事件不对应，请核对 main_event_ids、卷次及相遇时期')
            if not chosen and (fixed or (self.protagonists & actual and possible) or (named and not personal)):
                if len(possible) != 1:
                    raise ValueError(f'{eid} 同时可能对应多段主线，请用 main_event_ids 指出实际相关的那一段')
                chosen = possible
            if chosen:
                event['main_event_ids'] = [m for m in self.events if m in chosen]
                resolved.update(chosen)
            known_times = self.times.get(eid, set())
            if epoch and known_times and epoch not in known_times:
                raise ValueError(f'{eid} 的时间与人物大纲不一致')
            times = {self.events[m]['time_id'] for m in chosen}
            if not personal and times and ((epoch and epoch not in times) or (clock and clock not in times and not epoch)):
                raise ValueError(f'{eid} 时间与主角对应的阶段不一致，请核对 time_id')
            if not epoch:
                candidate = (known_times or times) if personal else (times or known_times)
                if len(candidate) == 1:
                    event['time_id'] = next(iter(candidate))
                elif clock and (not personal or actual):
                    event['time_id'] = clock
        if set(named) - resolved:
            raise ValueError(f"主角事件 {sorted(set(named) - resolved)} 未落实到实际事件，独立支线可单列个人事件")
        row['main_event_ids'] = [mid for mid in self.events if mid in resolved]
        times = {self.events[m]['time_id'] for m in resolved}
        if clock and times and clock not in times:
            raise ValueError(f'当前时期 {clock} 与已排主角事件的时间不一致，请核对 time_id')
        if len(times) == 1 and not clock:
            row['time_id'] = next(iter(times))

    def check_protagonist(self, stages: list[Row], required: set[str]) -> None:
        """A linked personal cause cannot by itself fulfill the protagonist's promise."""
        if not self.protagonists or not required:
            return
        involved = {mid for stage in stages for ev in stage.get('cast_events') or ()
                    if any(p['cast_id'] in self.protagonists and p['mode'] != '提及' for p in ev['participants'])
                    for mid in _ids(ev)}
        if missing := required - involved:
            raise ValueError(f'主角事件 {sorted(missing)} 只排了别人的事或提及，请安排主角本人在场或场外做的事')

    def brief(self, volume: int | None, stages: list[Row] | None = None, *,
              start: int | None = None, end: int | None = None,
              background: list[str] | None = None) -> list[Row]:
        from nw.workflow_v2 import _parse_chapter_bounds
        if not self.events:
            return []
        focus = set()
        placed = set()
        for stage in stages or ():
            if not isinstance(stage, dict):
                continue
            lo, hi = _parse_chapter_bounds(stage, 0)
            if lo and start and (hi < start or (end and lo > end)):
                continue
            focus.update(_ids(stage))
            placed.update(e['event_id'] for e in stage.get('cast_events') or () if isinstance(e, dict) and e.get('event_id'))
        rows = []
        for mid, event in self.events.items():
            if volume and event.get('volume_index') not in (volume, None):
                continue
            if stages and mid not in focus:
                continue
            links = {eid: sorted(self.people.get(eid, set())) for eid, mids in self.links.items()
                     if mid in mids and eid not in (background or ())
                     and (not placed or eid in placed or eid.startswith('P-'))}
            record = {**event, 'linked_people': links}
            if 'encounter_ids' in event:
                record['encounter_ids'] = [eid for eid in event['encounter_ids'] if eid in links]
            rows.append(record)
        return rows


def main_lines(records: list[Row]) -> str:
    if not records:
        return ''
    result = ['## 本段主角事件与交集索引（出场以当章为准）']
    for m in records:
        result.append(' · '.join(str(m[k]) for k in ('event_id','time_id','stage','goal','action','effect') if m.get(k)))
        for eid, people in (m.get('linked_people') or {}).items():
            label = '关联的个人经历（依原时期）' if eid.startswith('P-') else ''
            result.append('  ' + label + eid + '　' + ('、'.join(people) or '参与人待安排'))
    return '\n'.join(result)


def scope_profiles(people: list[Row], focused: list[Row], *, volume: int | None = None) -> list[Row]:
    """Limit author plans to relevant events. Preserve actor IDs even for a not-yet-scheduled character."""
    if not focused and not volume:
        return people
    main = {m['event_id'] for m in focused}
    relevant = {eid for m in focused for eid in m['linked_people']}
    periods = {m['time_id'] for m in focused}
    result = []
    for card in people:
        outline = card.get('character_outline')
        if not outline:
            result.append(card)
            continue
        def applies(e: Row, *, personal: bool = False) -> bool:
            if volume and e.get('volume_index') not in (None, volume):
                return bool(personal and e['event_id'] in relevant and type(e.get('volume_index')) is int
                            and e['volume_index'] < volume)
            if not focused:
                return True
            if personal and volume and e.get('volume_index') == volume:
                return True
            if e.get('main_event_ids'):
                return bool(main.intersection(e['main_event_ids']))
            if e['event_id'] in relevant:
                return True
            # An independent line is available in its own period. Earlier causes
            # are selected explicitly through personal_event_ids below.
            return not e.get('time_id') or e['time_id'] in periods
        encounters = [e for e in outline.get('encounters') or () if applies(e)]
        links = {key for e in encounters for key in e.get('personal_event_ids') or ()}
        personal = [e for e in outline.get('personal_events') or () if applies(e, personal=True) or e['event_id'] in links]
        if not encounters and not personal and card.get('character_tier') != 'protagonist':
            result.append({k:card[k] for k in ('name','id','role','lifecycle_status','character_tier') if k in card})
            continue
        plan = dict(outline, encounters=encounters, personal_events=personal)
        if len(encounters) < len(outline.get('encounters') or ()) or len(personal) < len(outline.get('personal_events') or ()):
            plan.pop('story', None)
            plan.pop('outlook', None)
        result.append(dict(card, character_outline=plan))
    return result


def scene_positions(cards: list[Row], *, actor: str = '', key: str = '') -> list[Row]:
    """Use persisted scene-card IDs and script positions. Never manufacture a scene from a plan."""
    import re

    rows = []
    for card in cards:
        if card.get('kind') != 'scene':
            continue
        match = re.fullmatch(r'scene_ch(\d+)_(\d+)', card['card_id'])
        if not match:
            continue
        for event in card['body'].get('cast_events') or ():
            if key and key not in (event.get('event_id'), event.get('time_id'), *(event.get('main_event_ids') or ())):
                continue
            present = [p['cast_id'] for p in event.get('participants') or () if p.get('mode') == '在场']
            if not present or actor and actor not in present:
                continue
            rows.append({'chapter_index': int(match[1]), 'source': card['card_id'],
                         'scene_no': event.get('scene_no') or int(match[2]), 'event_id': event['event_id'],
                         'time_id': event.get('time_id'), 'main_event_ids': event.get('main_event_ids', []),
                         'present_cast_ids': present})
    return sorted(rows, key=lambda row: (row['chapter_index'], int(row['scene_no'])))


def volume_book(book: Row, focused: list[Row]) -> Row:
    """Keep the author's book text but only list this volume's indexed encounters."""
    if not book.get('protagonist_events'):
        return book
    scoped = {**book, 'protagonist_events': focused}
    cast = book.get('core_cast')
    if isinstance(cast, list) and all(isinstance(c, dict) for c in cast):
        active = {eid for m in focused for eid in m.get('encounter_ids') or ()}
        scoped['core_cast'] = [
            {**c, 'encounter_ids': [x for x in c['encounter_ids'] if x in active]}
            if c.get('encounter_ids') else c for c in cast
        ]
    return scoped
