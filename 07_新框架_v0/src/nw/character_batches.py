"""Size complete character deliveries to the configured output, retaining the same book context."""
from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any

from nw.call_budget import output_cap, read_budget
from nw.cast_outline_design import validate_cast_outlines
from nw.character_delivery import character_method, validate_delivery
from nw.novel_calls import JobCalls, call_id
from nw.outline_handoff import inherit_outline_cast_fields, outline_cast_rows, outline_protagonist_name
from nw.tasks import read_input_manifest

Row = dict[str, Any]
STEP = 'sixstep:story_cards:sub2_cast'


def ordered_cast(book: Row) -> list[Row]:
    roster = outline_cast_rows(book)
    hero = outline_protagonist_name(book)
    if not roster or not all(p.get('id') for p in roster) or (hero and not any(p['name'] == hero for p in roster)):
        return []
    return sorted(roster, key=lambda p: p['name'] != hero)


def _capacity(calls: JobCalls) -> int:
    journal = calls.journal
    # A resume must use the exact same groups, even if the author raised the budget.
    mid = f'sixstep:{call_id(journal.id, STEP, 1)}'
    if journal.store.connection.execute('SELECT 1 FROM input_manifests WHERE id=?', (mid,)).fetchone():
        return read_input_manifest(journal.store, mid)[1].get('cast_group_size', 0)
    limit = min(10240, read_budget(journal.store, journal.id).output_limit)
    _, tokens = output_cap(calls.provider.name, calls.config.params or {}, limit)
    # Estimate only for request packing. No target length or quota per person.
    return max(1, tokens // 3000)


def assignment(group: list[Row], earlier: list[Row], last: bool) -> str:
    selected = '、'.join(f"{p['name']}（{p['id']}）" for p in group)
    lines = ['本批只制作 ' + selected + '。其余人物供核对关系，另批交付。']
    if last:
        lines.append('回看世界卡各方立场，大纲外确需常驻或独立展开故事的人可在本批补交。')
    intersections = {eid for p in group for eid in p.get('encounter_ids', [])}
    for p in earlier:
        for ev in p.get('character_outline', {}).get('encounters', []):
            if ev['event_id'] in intersections:
                details = '｜'.join(str(ev[key]) for key in ('event_id', 'time_id', 'stage', 'basis', 'action', 'effect')
                                    if ev.get(key))
                source = f"｜该人物当时所知 {ev['knowledge']}" if ev.get('knowledge') else ''
                lines.append(f"已设计的另一方 {p['name']}｜{details}{source}。"
                             '同一件事请保留事实，本人有自己的来意和判断。')
    return '\n'.join(lines)


def design_characters(calls: JobCalls, payload: Row, *, existing: list[Row], complete: bool,
                      require_outlines: bool, run: Callable[..., Row]) -> Row:
    from nw.substep_pipeline import (SUB2B_CAST_PROMPT, check_story_cards_consistency,
                                    compile_sub2b_briefing, validate_sub2b_cast)

    book, worlds = payload['book_outline'], payload['world_cards_2a']
    roster = ordered_cast(book) if complete else []
    size = _capacity(calls) if roster else 0
    chunks = [roster[i:i+size] for i in range(0, len(roster), size)] if size else [[]]
    prior: list[Row] = []
    result = {}
    for n, group in enumerate(chunks):
        last = n == len(chunks) - 1
        batch = {**payload, 'character_design_method': character_method(payload)}
        if len(chunks) > 1:
            batch.update(cast_group_size=size, cast_assignment=assignment(group, prior, last))
            if prior and any(row.get('name_pending') for row in roster):
                batch['cast_names_2b'] = [{'id': c['id'], 'name': c['name']} for c in prior]
        scope = book if last else {**book, 'core_cast': roster[:(n+1)*size]}

        def validate(data: Row) -> None:
            validate_sub2b_cast(data, complete=complete)
            current = data['character_cards']
            inherit_outline_cast_fields(book, current)
            if len(chunks) > 1:
                allowed = {c['id'] for c in group}
                unexpected = {c['name'] for c in current if c.get('id') not in allowed}
                if last:
                    previous_ids = {c['id'] for c in prior}
                    previous_names = {c['name'] for c in prior}
                    unexpected = {c['name'] for c in current
                                  if c.get('id') in previous_ids or c['name'] in previous_names}
                if unexpected:
                    raise ValueError('请只交本批人物，请核对 ' + '、'.join(sorted(unexpected)))
            if complete:
                validate_delivery(current, book, atlas=batch.get('character_atlas_references') or [])
            # Compare against already delivered people without letting any revision rewrite a past batch.
            together = deepcopy(prior) + current
            validate_cast_outlines(scope, together, required=require_outlines, existing=existing)
            errors = check_story_cards_consistency(scope, worlds, together)
            if errors:
                raise ValueError('、'.join(errors))

        result = run(
            calls, STEP if n == 0 else f'{STEP}:group{n+1}', SUB2B_CAST_PROMPT, batch,
            validate, 'sixstep-story-cards-2b-v5', step_id='story_cards', max_kb_lookups=1, include_stage_handoff=False,
            briefing_compiler=lambda p: compile_sub2b_briefing(p, p['world_cards_2a']),
            include_corpus_refs=False,
        )
        prior.extend(result['character_cards'])
    return {**result, 'character_cards': prior}
