"""Resolve personal events and shared encounters without inferring attendance from a link."""
from __future__ import annotations

from typing import Any

Row = dict[str, Any]


def event_kind(event: Row) -> str:
    prefix = str(event.get('event_id') or '').split('-', 1)[0]
    return event.get('kind') or {'P': 'personal', 'M': 'protagonist'}.get(prefix, 'encounter')


class EventIndex:
    """Temporary index of IDs on this branch. Event descriptions remain with their authors."""

    def __init__(self, roster: dict[str, Row], cards: list[Row]) -> None:
        self.kinds: dict[str, str] = {}
        self.owners: dict[str, str] = {}
        self.links: dict[tuple[str, str], list[str]] = {}
        for cid, body in roster.items():
            outline = body.get('character_outline') or {}
            for row in outline.get('personal_events') or ():
                self._record(row['event_id'].strip(), 'personal', cid)
            for row in outline.get('encounters') or ():
                eid = row['event_id'].strip()
                self._record(eid, 'encounter')
                if references := row.get('personal_event_ids'):
                    self.links[eid, cid] = list(references)
        for card in cards:
            if card.get('kind') != 'volume':
                continue
            for field in ('volume_stages', 'detailed_chapters'):
                self.remember(card['body'].get(field) or ())

    def _record(self, eid: str, kind: str, owner: str = '') -> None:
        if kind not in ('personal', 'encounter', 'protagonist'):
            raise ValueError(f'{eid} 请标明 personal（个人事件）、protagonist（主角事件）或 encounter（交集）')
        if (kind != self.kinds.setdefault(eid, kind) or
                (eid.startswith('P-') and kind != 'personal') or
                (eid.startswith('M-') != (kind == 'protagonist')) or
                (eid.startswith('X-') and kind != 'encounter')):
            raise ValueError(f'{eid} 个人事件和交集不可混用同一个编号')
        if kind == 'personal':
            if not owner or owner != self.owners.setdefault(eid, owner):
                raise ValueError(f'个人事件 {eid} 需要唯一的归属人物 owner_id')

    def remember(self, rows: list[Row]) -> None:
        """Learn a volume's own assignments without mutating approved cards."""
        for row in rows:
            if not isinstance(row, dict):
                continue
            for ev in row.get('cast_events') or ():
                if not isinstance(ev, dict) or not ev.get('event_id'):
                    continue
                eid = ev['event_id']
                kind = ev.get('kind') or self.kinds.get(eid) or event_kind(ev)
                participants = ev.get('participants') or []
                owner = ev.get('owner_id') or self.owners.get(eid)
                if not owner and len(participants) == 1:
                    owner = participants[0]['cast_id']
                self._record(eid, kind, owner or '')
                for p in participants:
                    if references := p.get('personal_event_ids'):
                        self.links.setdefault((eid, p['cast_id']), list(references))

    def resolve(self, ev: Row) -> None:
        """Copy only identifiers, never move the owner's private scene into a shared scene."""
        eid = ev['event_id'] = ev['event_id'].strip()
        kind = ev.get('kind') or self.kinds.get(eid) or event_kind(ev)
        people = {p['cast_id'].strip() for p in ev['participants']}
        owner = ev.get('owner_id') or self.owners.get(eid)
        if kind == 'personal':
            if not owner and len(people) == 1:
                owner = next(iter(people))
            if not isinstance(owner, str) or owner not in people:
                raise ValueError(f'个人事件 {eid} 需要注明本人 owner_id 和他的参与方式')
            ev['owner_id'] = owner
        self._record(eid, kind, owner or '')
        ev['kind'] = kind
        for p in ev['participants']:
            cid = p['cast_id'].strip()
            links = p.get('personal_event_ids', [])
            if not isinstance(links, list) or any(not isinstance(link, str) or not link.strip() for link in links):
                raise ValueError(f'{eid}/{cid} 的 personal_event_ids 应为本人个人事件编号数组')
            known = self.links.get((eid, cid), [])
            refs = list(dict.fromkeys([*known, *(link.strip() for link in links)]))
            if refs:
                if kind != 'encounter' or any(self.owners.get(link) != cid for link in refs):
                    raise ValueError(f'{eid}/{cid} 只能从交集引用本人的个人事件，请核对 {refs}')
                self.links[eid, cid] = p['personal_event_ids'] = refs
