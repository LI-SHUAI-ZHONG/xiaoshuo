"""Character stories are plans. Keep them separate from opening facts and earned growth."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from nw.outline_handoff import bind_cast_names, outline_cast_rows, outline_protagonist_name, validate_outline_cast


BOOK_CAST_FORMAT = (
    '从完成的大纲里按故事发生的先后提取 protagonist_events 数组，保留主角真正改变方向的大事。'
    '每项写 event_id（全书唯一的 M-001 等）、time_id（同一时期共用 T-01 等）、stage（实际时期或处境）、'
    'goal（在知道结果以前，他当时想争到什么）、action（据当时所知采取了什么做法）、effect（实际得失，后来有什么不同）、'
    'encounter_ids（这时的交集编号，没有填空数组），已定卷次可附 volume_index。'
    '编号留在结构化栏目，story 写可直接阅读的大纲原文。'
    '从这些大事中提取 protagonist_name 和含主角的 core_cast 数组。谁靠自己的身份、本领、资源或决定改变了事情的走向？'
    '包括后来才介入、远在别处也能左右局面、或有重要独立经历的人。普通往来由卷章按需安排。'
    '每人写稳定唯一的 id、name、role、appear_stage（首次介入阶段）、story_function（为自己的什么目的改变了哪件事）、outlook（后来去向或未决问题）。'
    '作者或原稿已定姓名的照录。尚无姓名时，name 沿用故事里能唯一指认此人的身份称呼，另标 name_pending 为 true，交后续人物设计按同一 id 定名。'
    'protagonist_name 与主角这一项的 name 相同。一个人从头到尾只列一次。'
    '若后来的转折有赖于此人，先在有关阶段的 story 里留下当时能解释局势的影响或线索，到转折处写清如何起作用。'
    '人物的做法确实改变了主角当时的选择、关系、得失或主线走向，才把这件事记为交集 X-01、X-02 等。'
    '在 story_function 中说明影响，encounter_ids 列出对应编号。'
    '同一件事各人共用一个编号，没有交集填空数组。'
)


OUTLINE_TASK = (
    '把大纲中的经历从本人这一边推演一遍。照世界卡看他在哪里立足，凭身份、能力和关系能取得哪些资源与消息。'
    '从他的起点、原有打算和当时所知出发，概述他因何去哪里办什么事，遇到变化后怎样应对，结果怎样影响下一次选择，最后如何收场。'
    '即使主角不来，他自己会怎么办？只影响本人的事留在个人经历。'
    '若双方碰面，写明何时何地、各自为何而来，彼此的做法改变了什么，事情了结后各自的去向。'
    '去掉这次会面后，谁的判断、决定或结果会不同？若真正起作用的是传来的消息、物件或局势变化，写清它怎样传到，双方可以一直互不相识。'
    '后面才起关键作用的人，交代早先哪件事给了他那时的资格、手段或消息，以及当初旁人能看出多少。'
    '人物卡记开篇处境，人物大纲写后续经历提要。\n'
)

OUTLINE_FORMAT = (
    '主角、大纲核心人物和其他重要人物在各自卡内另交 character_outline 对象。'
    'story 用连贯的经历提要写清个人事件与交集的前因后果，objective 写他自己的追求，outlook 写去向或悬而未决的事。'
    '按故事分别提取两个数组。个人事件 personal_events 记他自己要办的事，写 event_id（P-人物id-01 等，全书唯一）、'
    'stage（时期）、action（本人采取的做法）、effect（实际结果和后续影响）。人物之间自己的事可以各写各的 P，没有时填空数组。'
    '交集事件 encounters 记他切实影响主角或主线的事，写 event_id（沿用大纲 encounter_ids，新增用 X-编号，同一件事各人共用）、'
    'stage、basis（为何在此时卷入）、action（各自选择的办法）、effect（传给哪件事、改变了什么）。'
    '由本人的个人事件引出时，用 personal_event_ids 数组引用对应编号，其余可省。'
    '有主角事件表时，交集写 main_event_ids（主角此时正在经历的 M 编号数组）和 time_id。'
    '个人事件用 time_id 标出它实际发生的时期，只有确实牵连主角的事才回指。与主线无交集时保留本人的 P 事件，encounters 填空数组。'
    '人物据当时亲历或获得的消息作判断，同处一个时期也可能互不相识。'
    '个人事件和交集已定卷次的附 volume_index，远期未定保留时期。间接交集用 knowledge 分写各自从何得知什么，场外一方可标 mode 为场外。'
    '只需留在履历备查的前因或交集，沿用原编号并在该事件标 placement 为 background，供卷纲参考。'
    '按需附 destination（离开后的去处）、return_if（再卷入的条件）。\n'
)


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _require_text(data: dict, keys: tuple[str, ...], label: str) -> None:
    missing = [key for key in keys if not _text(data.get(key))]
    if missing:
        raise ValueError(f"{label} 请写清 {'、'.join(missing)}。")


def _has_prefix(value: Any, prefix: str) -> bool:
    return _text(value) and value.startswith(prefix) and value == value.strip() and bool(value[len(prefix):].strip())


def _check_ids(value: Any, prefix: str, label: str) -> None:
    if (not isinstance(value, list) or any(not _has_prefix(ref, prefix) for ref in value)
            or len(value) != len(set(value))):
        raise ValueError(f'{label} 请用数组列出不重复的 {prefix} 编号。')


def _check_event_time(item: dict, eid: str) -> None:
    if 'volume_index' in item and (type(item['volume_index']) is not int or item['volume_index'] < 1):
        raise ValueError(f'事件 {eid} 的卷号应为正整数，未定卷次时省略。')
    if 'time_id' in item and not _has_prefix(item['time_id'], 'T-'):
        raise ValueError(f'事件 {eid} 的故事时间 time_id 请用 T- 编号。')


def validate_protagonist_events(value: Any) -> None:
    """The protagonist has one event per ID. Multiple events may share a story time."""
    if not isinstance(value, list) or not value:
        raise ValueError('大纲请用 protagonist_events 数组交付主角从开端到结局的重要经历。')
    seen = set()
    for item in value:
        if not isinstance(item, dict) or not _has_prefix(item.get('event_id'), 'M-'):
            raise ValueError('主角事件 event_id 使用 M- 编号，如 M-001。')
        eid = item['event_id']
        if eid in seen:
            raise ValueError(f'大纲主角事件编号 {eid} 重复。')
        seen.add(eid)
        _require_text(item, ('time_id', 'stage', 'goal', 'action', 'effect'), f'主角事件 {eid}')
        _check_event_time(item, eid)
        _check_ids(item.get('encounter_ids'), 'X-', f'主角事件 {eid} 的 encounter_ids')


def validate_book_timeline(book: dict, *, required: bool = False) -> None:
    if not required and 'protagonist_events' not in book:
        return
    validate_protagonist_events(book.get('protagonist_events'))
    validate_outline_cast(book)
    known = {x for event in book['protagonist_events'] for x in event['encounter_ids']}
    for row in outline_cast_rows(book):
        missing = set(row.get('encounter_ids', [])) - known
        if missing:
            raise ValueError(f"请在主角事件表中标出「{row['name']}」的交集 {'、'.join(sorted(missing))}。")


def bind_character_timeline(book: dict, cards: Iterable[dict]) -> None:
    """Bind explicit references on copied plans. A shared time is no evidence of a meeting."""
    if 'protagonist_events' not in book:
        return
    validate_book_timeline(book)
    main = {item['event_id']: item for item in book['protagonist_events']}
    by_encounter: dict[str, list[str]] = {}
    for mid, event in main.items():
        for eid in event['encounter_ids']:
            by_encounter.setdefault(eid, []).append(mid)

    def bind(item: dict, *, personal: bool) -> dict:
        eid = item['event_id']
        refs = item.get('main_event_ids', [])
        _check_ids(refs, 'M-', f'事件 {eid} 的 main_event_ids')
        if personal and not refs:
            return item
        known = by_encounter.get(eid, [])
        time = item.get('time_id')
        if not refs:
            candidates = [mid for mid in known if not time or main[mid]['time_id'] == time]
            if len(candidates) != 1:
                raise ValueError(f'请核对交集 {eid} 的 main_event_ids 和 time_id，明确主角当时在办哪件事。')
            refs = candidates
        if any(mid not in main or (known and mid not in known) for mid in refs):
            raise ValueError(f'事件 {eid} 回指的 main_event_ids 与大纲主角事件不符，请核对 {"、".join(refs)}。')
        times = {main[mid]['time_id'] for mid in refs}
        if not time and len(times) == 1:
            time = next(iter(times))
        # A personal cause can precede the meeting. Keep its own time if supplied.
        if not time or (not personal and time not in times):
            raise ValueError(f'请核对事件 {eid} 的故事时间 time_id 与主角事件 {"、".join(refs)}。')
        return {**item, 'main_event_ids': refs, 'time_id': time}

    for card in cards:
        body = card.get('body') if isinstance(card.get('body'), dict) else card
        plan = body.get('character_outline')
        if not isinstance(plan, dict):
            continue
        linked = dict(plan)
        for field in ('personal_events', 'encounters'):
            if field in plan:
                linked[field] = [bind(item, personal=field == 'personal_events') for item in plan[field]]
        body['character_outline'] = linked


def _events(value: Any, field: str) -> dict[str, dict]:
    if not isinstance(value, list):
        raise ValueError(f'人物大纲 {field} 应为事件数组。')
    result = {}
    for item in value:
        if not isinstance(item, dict) or not _text(item.get('event_id')):
            raise ValueError(f'人物大纲 {field} 每项都需要 event_id。')
        event_id = item['event_id'].strip()
        if field == 'personal_events' and (not event_id.startswith('P-') or not event_id[2:]):
            raise ValueError(f'人物大纲个人事件 {event_id} 请用 P-人物id-序号 编号。')
        if field == 'encounters' and event_id.startswith(('P-', 'M-', 'T-')):
            raise ValueError(f'人物大纲交集事件不能占用个人事件、主角事件或故事时间编号 {event_id}。')
        if event_id in result:
            raise ValueError(f'同一人物的事件编号 {event_id} 重复，请合并同一件事或区分不同事件。')
        result[event_id] = item
    return result


def validate_character_outline(value: Any) -> None:
    """Validate a supplied plan. Existing cards without a plan stay readable."""
    if not isinstance(value, dict):
        raise ValueError('人物大纲 character_outline 应为对象。')
    _require_text(value, ('story', 'objective', 'outlook'), '人物大纲')
    personal = _events(value.get('personal_events', []), 'personal_events')
    encounters = _events(value.get('encounters'), 'encounters')
    if not (personal or encounters):
        raise ValueError('人物大纲需要写明个人经历或与主角、主线的交集。')
    for eid, item in encounters.items():
        _require_text(item, ('basis',), f'人物大纲的交集事件 {eid}')
        refs = item.get('personal_event_ids', [])
        if (not isinstance(refs, list) or any(not _text(ref) or ref not in personal for ref in refs)
                or len(refs) != len(set(refs))):
            raise ValueError(f'交集 {eid} 的 personal_event_ids 只能列出本人已有的个人事件编号，各列一次。')
    for eid, item in (*personal.items(), *encounters.items()):
        _require_text(item, ('stage', 'action', 'effect'), f'人物大纲的事件 {eid}')
        _check_event_time(item, eid)
        if 'main_event_ids' in item:
            _check_ids(item['main_event_ids'], 'M-', f'事件 {eid} 的 main_event_ids')
        if 'thread' in item and not _text(item['thread']):
            raise ValueError(f'事件 {eid} 的 thread 应为所关联的场外线编号。')


def validate_character_event_ids(cards: Iterable[dict]) -> None:
    """A personal ID has one owner across the book. Encounter IDs may be shared."""
    owners: dict[str, str] = {}
    for card in cards:
        body = card.get('body') if isinstance(card.get('body'), dict) else card
        outline = body.get('character_outline')
        if not isinstance(outline, dict):
            continue
        cid = card.get('card_id') or body.get('id') or body.get('name')
        for eid in _events(outline.get('personal_events', []), 'personal_events'):
            if not _text(cid):
                raise ValueError(f'请为个人事件 {eid} 明确归属人物。')
            owner = owners.setdefault(eid, cid)
            if owner != cid:
                raise ValueError(f'个人事件 {eid} 同时给了 {owner} 和 {cid}，请分开编号。')
        _events(outline.get('encounters', []), 'encounters')


def validate_cast_outlines(
    book: dict, cards: list[dict], *, required: bool = False, existing: Iterable[dict] = (),
) -> None:
    """Require complete new assignments, while preserving old unstructured rosters."""
    existing = tuple(existing)
    book = bind_cast_names(book, cards, existing=existing)
    roster = outline_cast_rows(book)
    if not (required or 'protagonist_events' in book or any('outlook' in row or 'encounter_ids' in row for row in roster)
            or any('character_outline' in c for c in cards)):
        return
    validate_outline_cast(book)
    core = {row['name'] for row in roster if row.get('id')}
    if name := outline_protagonist_name(book):
        core.add(name)
    if required and not core and not any('character_outline' in c for c in cards):
        raise ValueError('请在主角卡内交付人物大纲 character_outline。')
    missing = core - {c.get('name') for c in cards}
    if missing:
        raise ValueError('请补交大纲核心人物的卡和人物大纲 ' + '、'.join(sorted(missing)))
    seen = set()
    assigned = {row['name']: row['encounter_ids'] for row in roster if 'encounter_ids' in row}
    for card in cards:
        name, cid = card.get('name'), card.get('id')
        if isinstance(cid, str):
            cid = cid.strip()
        if not _text(cid) or cid in seen:
            raise ValueError(f'请为「{name}」填写唯一的人物 id。')
        seen.add(cid)
        if name in core or card.get('character_tier') in ('protagonist', 'core', 'L1', 'L2'):
            if 'character_outline' not in card:
                raise ValueError(f'请在「{name}」的卡内补齐人物大纲 character_outline。')
        if 'character_outline' in card:
            try:
                outline = card['character_outline']
                validate_character_outline(outline)
                if name in assigned:
                    absent = set(assigned[name]) - {event['event_id'] for event in outline['encounters']}
                    if absent:
                        raise ValueError('请沿用大纲交集编号 ' + '、'.join(sorted(absent)))
                    if 'personal_events' not in outline:
                        raise ValueError('请分列个人事件 personal_events，没有独立事务时填空数组。')
            except ValueError as error:
                raise ValueError(f'「{name}」{error}') from error
    validate_character_event_ids([*existing, *cards])
    bind_character_timeline(book, cards)


def outline_revisions(
    by_id: dict[str, dict], relations: dict, *, existing: Iterable[dict] = (), book: dict | None = None,
) -> dict[str, dict]:
    """Apply only named 2C changes to copies. Never replace an event list with a partial update."""
    updates = relations.get('character_outline_updates', [])
    if not isinstance(updates, list):
        raise ValueError('2C 的 character_outline_updates 应为数组。')
    from nw.cast_relations import offscreen_rows
    threads = {
        item['id'] for scheme in (False, True)
        for item in offscreen_rows(relations, scheme=scheme) if _text(item.get('id'))
    }
    revised = {}
    for row in updates:
        cid = row.get('character_id') if isinstance(row, dict) else None
        if not _text(cid) or cid not in by_id or cid in revised:
            raise ValueError(f'2C 人物大纲更新需使用 2B 已有编号且每人只列一次，请核对 {cid}。')
        patch = row.get('character_outline')
        if not isinstance(patch, dict) or not patch:
            raise ValueError(f'2C 请给出 {cid} 的 character_outline 补充内容。')
        before = by_id[cid].get('character_outline', {})
        after = {**before, **patch}
        for field in ('personal_events', 'encounters'):
            if field not in patch:
                continue
            events = _events(before.get(field, []), field)
            for eid, change in _events(patch[field], field).items():
                if 'thread' in change and (not _text(change['thread']) or change['thread'] not in threads):
                    raise ValueError(f'请核对 {cid} 的事件 {eid} 引用的场外线编号 thread。')
                events[eid] = {**events.get(eid, {}), **change}
            after[field] = list(events.values())
        validate_character_outline(after)
        revised[cid] = after
    revised_cards = [
        {'id': cid, 'character_outline': revised.get(cid, card.get('character_outline'))}
        for cid, card in by_id.items()
    ]
    validate_character_event_ids([*existing, *revised_cards])
    if book and 'protagonist_events' in book:
        bind_character_timeline(book, revised_cards)
        return {card['id']: card['character_outline'] for card in revised_cards if card['character_outline']}
    return revised
