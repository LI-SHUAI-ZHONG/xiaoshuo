"""Author-facing character plans and scoped references used by volume and chapter planners."""
from __future__ import annotations

from typing import Any
from nw.cast_events import event_rows
from nw.cast_event_index import event_kind
from nw.cast_profiles import identity, milestone_text, profile_card, profile_rows, profile_text

Row = dict[str, Any]

EVENT_FORMAT = (
    '用 cast_events 数组把人物安排附在故事里。自己的事用 personal 和 P-人物ID-序号，owner_id 标明本人。'
    '与主角或主线相遇用 encounter 和 X-序号，多人共享同一交集。每人可用 personal_event_ids 引用自己的前因，引用不等于在场。'
    '主角全书大事沿用 M- 编号。阶段、章及交集用 main_event_ids 指向当前主角事件，time_id 沿用 T- 故事时期。'
    '主角独自完成这件事时可直接用 kind=protagonist、event_id=M-编号，有交集时用 X- 回指 M-，同一场只写一次。'
    '独立个人线按自己的时期安排。沿用既有编号，跨章、换卷或改章号不换事件编号。格式为'
    '[{"event_id":"事件编号","kind":"protagonist、personal 或 encounter","title":"事件","participants":'
    '[{"cast_id":"人物卡ID","mode":"在场/场外/提及 三选一","action":"他做了什么或怎样参与",'
    '"basis":"他为什么会卷入","effect":"给谁带来什么","weight":"戏份轻重"}]}]。'
    '有实际需要再标 entry（首登或再入）、departure（暂离或收束）、destination、return_if、knowledge。'
)

STAGE_GUIDE = (
    '沿本卷大事和支线的开端、转折与收束选人。谁在这个地方有理由、有资格或有手段改变进展？'
    '从人物原来的处境和世界里的生计、制度、资源推到这次介入，看它怎样改变事情、判断或关系。'
    '只需后果就安排场外影响。只作履历的已定卷次 P/X 可列入 background_event_ids。'
    '关键人物若要提前铺垫，从后面起作用的地方往前找第一次有意义的痕迹，当前可见的依据分给对应章节，底细和兑现时机留在作者资料里。'
    '复用人物大纲已有的编号，新事另取编号。' + EVENT_FORMAT
)

FORMAL_CAST = (
    '沿用旧人编号。需要持续参与或影响转折的人，交代 id、name（姓名或可辨称谓）、role、appear_stage、'
    'own_errand、story_connection、exit_or_reappear。按事情所需补 world_binding（身份地位与权限）、'
    'resources_held、knowledge_scope、knowledge_source 和 public_persona（此时可见的身份）。'
    '旧人担起关键剧情沿原 id 补 character_tier=core，补真名用 previous_name 记原称谓。'
    '补人物大纲 character_outline 时，写 story、objective、outlook，个人经历 personal_events 和交集 encounters '
    '按 event_id、stage、action、effect 记，交集另写 basis，只有个人经历时交集可空。'
)

CHAPTER_GUIDE = (
    '每章沿用卷内编号，首次介入或离开后再来有其缘由，连续参与同一件事可沿用。'
    '在对应章节落实卷纲已定的在场、场外、提及和离场安排。present_cast_ids 只列在场的正式人物，独处只列本人。'
    '地方见闻可来自当下办事接触的人，依其职业和经历决定他为什么能知道、这次为何会透露。'
    '一次经手就能办完的事可用称谓写进章纲。要交给后续的临时人物随本章记 transient_l3_cast'
    '（id、role、location、function 本次经手的事、knowledge_source、knowledge_scope、disclosure 本次可透露的内容，姓名已定再填 name），'
    '无需单设交集。新增或补全正式人物用本批 new_l2_cast。' + FORMAL_CAST + EVENT_FORMAT
)


def recall_lines(payload: Row) -> list[str]:
    rows = payload.get('prior_transients') or []
    if not rows:
        return []
    lines = ['## 与这段剧情相关的旧人备查（预排与定稿分开，确为同一人才沿用编号）']
    for row in rows:
        items = [row['id'], row['name'], f"第{row['chapter_index']}章 {row['record_status']}"]
        for key, title in (('location', '地点'), ('role', '身份'), ('function', '经手'),
                           ('knowledge_source', '消息来处'), ('knowledge_scope', '所知'),
                           ('disclosure', '原拟透露'), ('actual_excerpt', '定稿摘要')):
            if row.get(key) and row[key] not in items:
                items.append(f'{title} {row[key]}')
        if earlier := row.get('earlier_record'):
            items.append(f"第{earlier['chapter_index']}章定稿摘要 {earlier['actual_excerpt']}")
        lines.append(' · '.join(items))
    return lines


def local_people(detail: Row, *, director: bool) -> list[str]:
    people = detail.get('transient_l3_cast') or []
    if not people:
        return []
    fields = [('role', '身份'), ('location', '地点'), ('function', '经手')]
    if director:
        fields.extend([('knowledge_source', '从何得知'), ('knowledge_scope', '所知范围')])
    fields.append(('disclosure', '本次可透露'))
    use = ('按本次接触确定视角能得知什么，正式出场名单沿用章纲。' if director else
           '在 chapter_script 对应段的 transient_cast_ids 数组引用编号。')
    lines = ['## 本章临时人物　' + use]
    for person in people:
        line = [person['id'], person.get('name') or person.get('role')]
        line.extend(f'{label} {person[k]}' for k, label in fields if person.get(k) and person[k] not in line)
        lines.append(' · '.join(line))
    return lines


def event_lines(row: Row) -> list[str]:
    lines = []
    for ev in event_rows(row):
        category = {'protagonist':'主角事件','personal':'个人事件','encounter':'交集'}.get(event_kind(ev),'事件')
        ids = '、'.join(ev.get('main_event_ids') or ())
        lines.append(f"    {category} {ev['event_id']} {ev.get('title') or ''} {ev.get('time_id') or ''} {ids}".rstrip())
        for p in ev['participants']:
            bits = [f"{p['cast_id']}〔{p['mode']}〕"]
            for key, label in (('weight','戏份'), ('basis','缘由'), ('entry','介入'), ('action','参与'),
                               ('effect','影响'), ('knowledge','知情'), ('departure','离场'),
                               ('destination','去向'), ('return_if','再会条件'), ('personal_event_ids', '个人前因'), ('thread','关联')):
                if p.get(key):
                    bits.append(f'{label} {p[key]}')
            lines.append('      ' + ' · '.join(bits))
    return lines


def cast_roster(cards: list[Row]) -> list[Row]:
    return [profile_card({**c['body'], 'id': c['card_id']}, 'batch') for c in cards if c['kind'] == 'character']


def _window_events(stages: list[Row] | None, start: int | None, end: int | None) -> list[Row]:
    from nw.workflow_v2 import _parse_chapter_bounds
    events = []
    for stage in stages or ():
        if not isinstance(stage, dict):
            continue
        lo, hi = _parse_chapter_bounds(stage, 0)
        if start and lo and (hi < start or (end and lo > end)):
            continue
        events.extend(event_rows(stage))
    return events


def batch_contacts(cards: list[Row], story: Row, allocations: list[Row], start: int, end: int) -> list[Row]:
    """An allocation can reference an event without repeating the names of its participants."""
    from nw.cast_continuity import recall_transients
    from nw.volume_handoff import assigned_events
    events = _window_events(story.get('volume_stages'), start, end)
    if allocations and all(assigned_events(row) for row in allocations):
        relevant = {eid for row in allocations for eid in assigned_events(row)}
        events = [ev for ev in events if ev['event_id'] in relevant]
    participants = [p['cast_id'] for ev in events for p in ev['participants']]
    return recall_transients(cards, [allocations, participants], before=start)


def batch_roster(cards: list[Row], main: list[Row], stages: list[Row] | None, start: int, end: int,
                 *, volume: int | None = None) -> list[Row]:
    from nw.protagonist_schedule import scope_profiles
    events = _window_events(stages, start, end)
    people = cast_roster(cards)
    if not events:
        people = scope_profiles(people, main, volume=volume)
    return profile_rows(people, 'batch', events, chapter=end)


def cast_reference(people: list[Row], stages: list[Row] | None = None, start: int | None = None,
                   end: int | None = None, *, arcs: bool = True) -> str:
    """Keep IDs for the roster. Give the people in this window their actual motives and limits."""
    events = _window_events(stages, start, end)
    stage = 'batch' if arcs else 'volume'
    event_ids = {ev['event_id'] for ev in events}
    linked_ids = {link for ev in events for p in ev['participants'] for link in p.get('personal_event_ids') or ()}
    lines = []
    for c in profile_rows(people, stage, events, chapter=end):
        if not isinstance(c, dict) or not c.get('name'):
            continue
        cid = identity(c)
        outline = c.get('character_outline') or {}
        if not isinstance(outline, dict):
            outline = {}
        parts = [f"{cid}「{c['name']}」{c.get('role') or ''}"]
        if c.get('character_tier'):
            parts.append(str(c['character_tier']))
        if when := c.get('first_appear_stage') or c.get('appear_stage'):
            parts.append('预计介入 ' + str(when))
        if lifecycle := c.get('lifecycle_status'):
            parts.append('状态 ' + str(lifecycle))
        if details := profile_text(c, stage):
            parts.append(details)
        for ms in c.get('arc_milestones') or ():
            if isinstance(ms, dict) and (ms.get('stage') or ms.get('shift') or ms.get('change')):
                parts.append(milestone_text(ms, author=True))
        if outline:
            if not event_ids and outline.get('story'):
                parts.append(str(outline['story']))
            for k, label in [('objective', '自己的目标'), ('outlook', '后续方向')]:
                if outline.get(k) and outline[k] not in (c.get('want'), c.get('arc_direction')):
                    parts.append(f'{label} {outline[k]}')
        lines.append(' · '.join(parts))
        linked = linked_ids | {link for e in outline.get('encounters') or () if e.get('event_id') in event_ids
                               for link in e.get('personal_event_ids') or ()}
        for key, label in (('personal_events', '个人事件'), ('encounters', '交集')):
            for e in outline.get(key) or ():
                if not isinstance(e, dict) or (event_ids and e.get('event_id') not in event_ids | linked):
                    continue
                lines.append('  ' + ' · '.join(f'{title} {e[k]}' for k, title in (
                    ('event_id', label), ('placement', '用途（background 仅作背景）'), ('mode', '参与方式'),
                    ('time_id', '时期'), ('main_event_ids', '主角事件'), ('volume_index', '已定卷次'), ('stage', '阶段'), ('basis', '缘由'),
                    ('action', '行动'), ('effect', '影响'), ('personal_event_ids', '个人前因'), ('thread', '场外线'),
                    ('knowledge', '知情'), ('departure', '离场'), ('destination', '去向'), ('return_if', '再会条件'))
                    if e.get(k)))
    return '## 人物编号与个人故事（计划不代表已发生）\n' + '\n'.join(lines) if lines else ''


def cast_handoff(cards: list[Row], history: Row, *, before: int) -> str:
    """Carry forward open exits even when the character has been absent for many chapters."""
    planned: dict[str, tuple[int, str]] = {}
    onstage: dict[str, tuple[int, str]] = {}
    for c in cards:
        if c['kind'] != 'volume':
            continue
        for row in c['body'].get('detailed_chapters') or ():
            if not isinstance(row, dict) or type(n := row.get('chapter_index')) is not int or n >= before:
                continue
            for ev in event_rows(row):
                for part in ev['participants']:
                    cid = part['cast_id']
                    if part['mode'] == '提及':
                        continue
                    text = ' · '.join(str(part[k]) for k in ('action','effect','departure','destination','return_if') if part.get(k))
                    item = (n, f"第{n}章 {ev['event_id']}〔{part['mode']}〕{text}")
                    if part['mode'] == '在场' and onstage.get(cid, (0,))[0] <= n:
                        onstage[cid] = item
                    if planned.get(cid, (0,))[0] <= n:
                        planned[cid] = item
    lines = []
    for c in cards:
        if c['kind'] != 'character':
            continue
        cid = c['card_id']
        bits = []
        if seen := history.get('onstage', {}).get(cid):
            bits.append(f'已有证据的在场 最早第{seen[0]}章，最近第{seen[-1]}章')
        if mentions := history.get('mentioned', {}).get(cid):
            bits.append(f'曾被提及 最近第{mentions[-1]}章')
        if cid in onstage and onstage[cid] != planned.get(cid):
            bits.append('上次正面戏原排期 ' + onstage[cid][1])
        if cid in planned:
            bits.append('原排期 ' + planned[cid][1])
        if bits:
            lines.append(cid + ' · ' + ' · '.join(bits))
    if history.get('unverified_chapters'):
        lines.append('部分定稿尚无逐人证据，不能从排期推断首登、缺席或知情。')
    return '## 前文交接（原排期仅供核对，以已确认正文为准）\n' + '\n'.join(lines) if lines else ''
