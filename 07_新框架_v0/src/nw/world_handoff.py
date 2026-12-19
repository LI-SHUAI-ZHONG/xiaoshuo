"""World facts, private author knowledge and what each chapter can actually use."""
from __future__ import annotations

from typing import Any

Row = dict[str, Any]


def _rows(data: Row, key: str) -> list[Row]:
    rows = data.get(key, [])
    if not isinstance(rows, list) or any(not isinstance(item, dict) for item in rows):
        raise ValueError(f'{key} 应为对象数组。')
    return rows


def _present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def public_worlds(cards: list[Row], *, holder: str | None = None) -> list[Row]:
    """Readable facts for planning. Preserve public history when the chapter needs it."""
    from nw.context.world_visibility import public_design
    result = []
    for card in cards:
        if not isinstance(card, dict) or card.get('visibility') == 'author_only' or card.get('author_only') is True:
            continue
        if card.get('visibility') == 'holders' and holder not in (card.get('holders') or ()):
            continue
        public = public_design(card)
        public.pop('truth', None)
        public.pop('secret', None)
        if card.get('opening_and_scene_world_anchors') == card.get('lore_exposition_seeds'):
            public.pop('opening_and_scene_world_anchors', None)
        result.append(public)
    return result


def cast_sources(opening: Row) -> Row:
    """The cast designer gets roles and their knowledge, not the answer to every mystery."""
    result = {'world_cards_2a': public_worlds(opening['world_cards'])}
    if overview := opening.get('world_outline'):
        result['world_outline'] = overview
    if secrets := opening.get('world_secrets'):
        result['knowledge_basis'] = [
            {k: row[k] for k in ('id', 'world_id', 'signs', 'known_by') if row.get(k)}
            for row in secrets
        ]
    return result


def cast_notes(payload: Row) -> list[str]:
    from nw.opening_design import design_document
    lines = []
    if overview := payload.get('world_outline'):
        lines.append('## 世界背景和运行体系\n' + overview)
    if basis := payload.get('knowledge_basis'):
        lines.append('## 按身份和亲历确定谁能知道什么\n' + '\n'.join(map(design_document, basis))
                     + '\n有实际知情人时，在人物卡外另交 secret_knowledge 数组。每条写 secret_id（上列 id）、'
                     'character_id、knowledge（此人知道或误信的部分）、source（凭什么知道）。'
                     '隐情单存，普通知识仍写入人物卡。无人知情时交空数组。')
    if known := payload.get('secret_knowledge'):
        lines.append('## 双方各自掌握的消息（未传递的内容只属于本人）\n' + '\n'.join(map(design_document, known)))
    return lines


def _check_knowledge(rows: list[Row], secrets: set[str], actors: set[str]) -> None:
    for item in rows:
        if not all(_present(item.get(key)) for key in ('secret_id', 'character_id', 'knowledge', 'source')):
            raise ValueError('知情记录请交代 secret_id、character_id、knowledge 与 source。')
        if item['secret_id'] not in secrets or item['character_id'] not in actors:
            raise ValueError(f"请核对知情记录的危机编号 {item['secret_id']} 与人物编号 {item['character_id']}。")


def validate_knowledge(data: Row, opening: Row) -> None:
    actors = {person['id'] for person in data['character_cards']}
    secrets = {secret['id'] for secret in opening.get('world_secrets', [])}
    if secrets and 'secret_knowledge' not in data:
        raise ValueError('请另交 secret_knowledge，开篇无人知情可填 []。')
    _check_knowledge(_rows(data, 'secret_knowledge'), secrets, actors)


def author_world(data: Row) -> list[str]:
    from nw.opening_design import design_document
    lines = []
    if text := data.get('world_outline'):
        lines.append('## 世界总纲\n' + text)
    for key, label in (('world_secrets', '作者掌握的隐情与成立条件'), ('secret_knowledge', '各人起初知道的部分与来源')):
        if rows := data.get(key):
            lines.append('## ' + label + '\n' + '\n\n'.join(map(design_document, rows)))
    return lines


def relevant_development(worlds: list[Row], focus: list[Row], author: Row) -> list[str]:
    """A world may keep changing outside this volume. Resolve the book's own references first."""
    from nw.chapter_planning import _identities, _references
    linked = {name for name, _ in _references(focus)}
    linked.update(s['world_id'] for s in author.get('world_secrets') or [])
    text = ' '.join(str(row.get(k) or '') for row in focus
                    for k in ('story', 'stage', 'action', 'effect', 'protagonist_journey', 'event_conditions'))
    plans = []
    for world in worlds:
        if not (change := world.get('world_development')):
            continue
        names = _identities(world)
        if linked.intersection(names) or any(name in text for name in names if len(name) > 1):
            plans.append(f"{world.get('title') or world.get('id')}　{change}")
    if plans:
        return ['## 相关世界变化的预定走向（按本卷大事决定进展）', *plans]
    return []


def outline_task(opening: Row) -> str:
    if not opening.get('world_outline'):
        return ''
    task = ('\n从当前格局推演哪种变化会改变机会、代价或各方关系。大事依赖某项设定时，'
            '在对应 story_segments 或主角事件附 world_refs，如 [{"world_card":"设定编号","field":"resources"}]，供卷纲读取原文。')
    if opening.get('world_secrets'):
        task += ('幕后原因会影响哪段大事，就在该段用 secret_ids 数组关联原编号。'
                 '根据人物当时已有的消息决定其反应，线索如何被发现、何时成为证据，由后续事件展开。')
    return task


def check_outline(book: Row, opening: Row) -> None:
    if not opening.get('world_outline'):
        return
    secrets = {s['id'] for s in opening.get('world_secrets', [])}
    for row in (*(book.get('story_segments') or []), *(book.get('protagonist_events') or [])):
        if not isinstance(row, dict):
            continue
        _check_links(row, secrets)
        check_refs(row, opening['world_cards'])


def _check_links(row: Row, secrets: set[str]) -> None:
    refs = row.get('secret_ids', [])
    if not isinstance(refs, list) or any(not _present(s) or s not in secrets for s in refs):
        raise ValueError('secret_ids 请引用已有的世界隐情编号。')


def check_refs(row: Row, cards: list[Row]) -> None:
    from nw.chapter_planning import _CONDITIONS, _identities
    for ref in _rows(row, 'world_refs'):
        cid, key = ref.get('world_card'), ref.get('field')
        matches = [c for c in cards if _present(cid) and cid in _identities(c)]
        if (not _present(key) or key not in _CONDITIONS or len(matches) != 1 or not matches[0].get(key)
                or key in ('lore_exposition_seeds', 'world_development')):
            raise ValueError(f'请用 world_refs 指向实际提供的公开世界设定及栏目，核对 {cid} 的 {key}。')


def for_volume(book: Row, index: int, events: list[Row]) -> Row:
    from nw.volume_handoff import volume_sources
    opening = book.get('opening_design') or {}
    if not opening.get('world_outline'):
        return {}
    routes, stages = volume_sources(book, index)
    links = {s for row in [*routes, *stages, *events] for s in row.get('secret_ids') or []}
    picked = [r for r in opening.get('world_secrets', []) if r['id'] in links]
    return {'world_outline': opening['world_outline'], 'world_secrets': picked,
            'secret_knowledge': [r for r in opening.get('secret_knowledge', []) if r['secret_id'] in links]}


REVEAL_TASK = (
    '\n隐情真正影响本段时，在阶段标出对应 secret_ids。把实际得知消息的经过分配到发生的那章。'
    '仅在该章 chapter_splits 附 world_reveals 数组，每项写 secret_id、character_id、'
    'knowledge（新获知的部分）、source（经由谁或什么证据）。读者单独获悉时 character_id 用 reader。'
    '隐情可以只改变局势，人物和读者都不必知道原因。'
)


def check_chapter_refs(rows: list[Row], book: Row, cards: list[Row]) -> None:
    if (book.get('opening_design') or {}).get('world_outline'):
        worlds = public_worlds([{'id': c['card_id'], **c['body']} for c in cards if c.get('kind') == 'world'])
        for row in rows:
            check_refs(row, worlds)


def validate_splits(story: Row, author: Row, cards: list[Row], *, extra: list[Row] | None = None) -> None:
    if not author.get('world_outline'):
        return
    secrets = {s['id'] for s in author.get('world_secrets', [])}
    actors = {c['card_id'] for c in cards if c.get('kind') == 'character'} | {'reader'}
    actors.update(c['id'] for c in story.get('volume_l2_cast') or () if isinstance(c, dict) and _present(c.get('id')))
    worlds = public_worlds([{'id': c['card_id'], **c['body']} for c in cards if c.get('kind') == 'world'])
    for row in (extra if extra is not None else [*story.get('volume_stages', []), *story.get('chapter_splits', [])]):
        _check_links(row, secrets)
        check_refs(row, worlds)
        _check_knowledge(_rows(row, 'world_reveals'), secrets, actors)


def _participants(row: Row) -> set[str]:
    ids = set()
    for key in ('cast_ids', 'present_cast_ids'):
        if isinstance(row.get(key), list):
            ids.update(i for i in row[key] if _present(i))
    for event in row.get('cast_events') or []:
        if isinstance(event, dict):
            ids.update(p['cast_id'] for p in event.get('participants') or ()
                       if isinstance(p, dict) and _present(p.get('cast_id')) and p.get('mode') != '场外')
    return ids


def knowledge_window(book: Row, cards: list[Row], story: Row, rows: list[Row], *, chapter: bool = False) -> list[str]:
    """Project only named recipients. Earlier allocations stay plans, not evidence of actual knowledge."""
    opening = book.get('opening_design') or {}
    if not opening.get('world_secrets') or not rows:
        return []
    from nw.story_threads import chapter_number
    # A finished chapter has its own record. A discarded reveal must not come
    # back as somebody's knowledge when the next chapter reads its allocation.
    finished = {chapter_number(c) for c in cards if c.get('kind') == 'chapter' and c['body'].get('actual_summary')}
    previous = {c['card_id']: c['body'] for c in cards if c.get('kind') == 'volume'}
    previous['current'] = story
    splits = {s['chapter_index']: s for vol in previous.values() for s in vol.get('chapter_splits') or ()
              if isinstance(s, dict) and isinstance(s.get('chapter_index'), int)}
    lines = []
    for row in rows:
        n = row.get('chapter_index')
        if not isinstance(n, int):
            continue
        own = splits.get(n, row)
        if chapter:
            # A subplot may point to offstage actors and people who are only mentioned.
            # Only actual participants can supply a viewpoint at the chapter stage.
            from nw.cast_events import chapter_cast_ids
            actors = set(chapter_cast_ids(row))
        else:
            actors = _participants(row)
            actors.update(_participants(own))
            actors.update(r['character_id'] for r in own.get('world_reveals') or ())
        linked = set(row.get('secret_ids') or ()) | set(own.get('secret_ids') or ())
        for stage in _linked_stages(story, own):
            if not own.get('secret_ids'):
                linked.update(stage.get('secret_ids') or ())
            if not chapter:
                for ev in stage.get('cast_events') or ():
                    if ev.get('event_id') in (own.get('event_ids') or ()):
                        actors.update(_participants({'cast_events': [ev]}))
        linked.update(r['secret_id'] for r in own.get('world_reveals') or ())
        refs = {ref.get('world_card') for ref in (row.get('world_refs') or own.get('world_refs') or [])
                if isinstance(ref, dict)}
        linked.update(s['id'] for s in opening['world_secrets'] if s['world_id'] in refs)
        if not linked:
            continue

        def add(when: str, item: Row) -> None:
            cid = item['character_id']
            if item['secret_id'] in linked and (cid in actors or cid == 'reader'):
                lines.append(f"第{n}章 {item['secret_id']} {cid} {when}　{item['knowledge']}（来源：{item['source']}）")

        for item in opening.get('secret_knowledge') or ():
            add('起初所知', item)
        for earlier in sorted(i for i in splits if i <= n and i not in finished):
            for item in splits[earlier].get('world_reveals') or ():
                add('本章经此事才得知' if earlier == n else f'第{earlier}章原定获悉，核对前情', item)
    return list(dict.fromkeys(lines))


def knowledge_lines(payload: Row) -> list[str]:
    if lines := payload.get('world_knowledge'):
        return ['## 消息的来路与知情人（以已发生的前情为准，读者获悉不等于人物获悉）', *lines]
    return []


def carry_refs(story: Row, events: list[Row]) -> None:
    """Resolve stage references through linked M events, keeping more specific choices."""
    by_id = {m['event_id']: m for m in events if m.get('event_id')}
    for stage in story.get('volume_stages') or ():
        if not isinstance(stage, dict):
            continue
        for key in ('world_refs', 'secret_ids'):
            if stage.get(key):
                continue
            refs = []
            for eid in stage.get('main_event_ids') or ():
                for ref in by_id.get(eid, {}).get(key) or ():
                    if ref not in refs:
                        refs.append(ref)
            if refs:
                stage[key] = refs


def _linked_stages(story: Row, split: Row):
    from nw.volume_handoff import assigned_events
    from nw.workflow_v2 import _parse_chapter_bounds
    n = split.get('chapter_index')
    linked = set(assigned_events(split)) | set(split.get('main_event_ids') or ())
    for stage in story.get('volume_stages') or ():
        if not isinstance(stage, dict):
            continue
        lo, hi = _parse_chapter_bounds(stage, 0)
        if lo and not lo <= n <= hi:
            continue
        if (not linked and lo) or linked.intersection(stage.get('main_event_ids') or ()) or any(
                ev.get('event_id') in linked for ev in stage.get('cast_events') or () if isinstance(ev, dict)):
            yield stage


def inherit_conditions(story: Row, chapters: list[Row]) -> None:
    """Chapter allocations are the source of field references, even if the next model omits them."""
    splits = {s['chapter_index']: s for s in story.get('chapter_splits') or () if isinstance(s, dict)}
    for row in chapters:
        split = splits.get(row['chapter_index'], row)
        refs = list(split.get('world_refs') or [])
        if not refs and not row.get('world_refs'):
            for stage in _linked_stages(story, split):
                for ref in stage.get('world_refs') or ():
                    if ref not in refs:
                        refs.append(ref)
        for ref in row.get('world_refs') or ():
            if ref not in refs:
                refs.append(ref)
        if refs:
            row['world_refs'] = refs


def review_sources(store: Any, draft: str) -> list[str]:
    """Resolve an existing subject in the draft. An editorial reference is never a book fact."""
    from nw.materials.world_prerequisites import SPECS, relevant
    from nw.step_materials_reader import retrieve_step_materials
    notes = []
    for key in SPECS:
        if not relevant(key, draft):
            continue
        matches = retrieve_step_materials(store.directory.parent, 'review_and_update', key, limit=1,
                                          test_mode=store.test_mode)
        for row in matches:
            if row.get('key') == key and (note := row.get('excerpt')) and note not in notes:
                notes.append(note)
    return notes
