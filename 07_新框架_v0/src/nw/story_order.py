"""Create the world and its people before the outline; develop their future after it."""
from __future__ import annotations

from typing import Any

Row = dict[str, Any]
SYNOPSIS = 'sixstep:book_outline:world_outline'
WORLD = 'sixstep:book_outline:opening_world'
CAST = 'sixstep:book_outline:opening_cast'
RELATIONS = 'sixstep:book_outline:opening_relations'
DEVELOPMENT = 'sixstep:story_cards:development'
DESIGN = 'sixstep:book_outline:sub1_contract'
STAGES = {SYNOPSIS: '2A', WORLD: '2A', CAST: '2B', RELATIONS: '2C', DEVELOPMENT: '2C'}
ORDER = 'world_cast_before_outline'


def starts_with_world(journal: Any) -> bool:
    """Resume an existing plan in the protocol with which it started."""
    if journal.latest(SYNOPSIS) or journal.latest(WORLD):
        return True
    if journal.latest('sixstep:book_outline'):
        return False
    previous = journal.latest(DESIGN)
    if not previous:
        return True
    from nw.tasks import read_input_manifest
    _, payload = read_input_manifest(journal.store, previous['input']['request']['manifest_id'])
    return payload.get('story_order') == ORDER


def _frozen_inputs(journal: Any, key: str) -> Row:
    """Use exactly the filtered references and cards the authoring call received, including on retry."""
    from nw.novel_calls import call_id
    from nw.tasks import read_input_manifest
    _, payload = read_input_manifest(journal.store, f'sixstep:{call_id(journal.id, key, 1)}')
    return payload


def cast_atlas(j: Any, prefs: Row, basis: Row) -> list[Row]:
    atlas_refs: list[dict[str, Any]] = []
    try:
        from nw.project_paths import resolve_library_db_path
        from nw.studio.character_atlas import select_atlas_for_planning
        lib_db = resolve_library_db_path(j.store)
        aconn = None
        if lib_db is not None and lib_db.is_file():
            import sqlite3
            aconn = sqlite3.connect(f'file:{lib_db}?mode=ro', uri=True, timeout=5)
            aconn.row_factory = sqlite3.Row
        try:
            from nw.project_card import project_card_reference, reference_combo_id
            _ref_sc = project_card_reference(j.store)
            _sc_combo = reference_combo_id(_ref_sc) or str(prefs.get('combo_id') or '').strip()
            _protag_ctx = ' '.join(
                str(basis.get(k) or '')
                for k in ('protagonist_want', 'opening_hook', 'conflict', 'core_selling_point', 'contract_summary', 'text')
            )[:400]
            atlas_refs = select_atlas_for_planning(
                aconn,
                prefs.get('genre_ids') or (),
                combo_id=_sc_combo or None,
                limit=5,
                protagonist_context=_protag_ctx,
            )
        finally:
            if aconn is not None:
                aconn.close()
    except Exception:
        atlas_refs = []
    return atlas_refs


def _sources(j: Any, step: str, topic: str, hint: str, count: int) -> list[Row]:
    from nw.workflow_v2 import _merge_explicit_materials, _step_materials
    from nw.narrative_paradigms import get_explicit_material_specs
    if step == DEVELOPMENT:
        # These questions become meaningful once the major events are known.
        specs = (*get_explicit_material_specs('2C'), *(
            pair for pair in get_explicit_material_specs('2B')
            if pair[0].startswith(('1.1_', '121.2_', '144_', '121.15_'))
        ))
    else:
        specs = get_explicit_material_specs(step)
    return _merge_explicit_materials(
        j, 'story_cards', specs,
        _step_materials(j, 'story_cards', topic + ' ' + hint, limit=5, functional_hint=hint),
        limit=count,
    )


def design_opening(calls: Any, base: Row, design: Row, craft_specs: Row, topic: str) -> Row:
    from nw.opening_design import (
        WORLD_PROMPT, CAST_PROMPT, RELATIONS_PROMPT, world_brief, cast_brief, relations_brief,
        validate_world, validate_cast, validate_relations,
    )
    from nw.world_creation import (
        SYNOPSIS_PROMPT, synopsis_brief, validate_synopsis, needs_expansion, validate_delivery,
    )
    from nw.world_handoff import cast_sources, validate_knowledge
    from nw.project_card import project_card_reference
    from nw.workflow_v2 import _run_json_step
    from nw.craft_specs import build_stage_craft_spec_packet

    j = calls.journal
    craft = build_stage_craft_spec_packet('story_cards', 'book', craft_specs) or {}
    shared = {**base, 'substep_1a_contract': design}
    shared.pop('story_order', None)

    def plan(key: str, task: str, compiler: Any, check: Any, inputs: Row, hint: str, spec: str) -> Row:
        world_step = key in (SYNOPSIS, WORLD)
        sources = _sources(j, '2W' if world_step else STAGES[key], topic, hint,
                           16 if world_step else 11 if key == CAST else 7)
        payload = {**shared, **inputs, 'step_materials': sources}
        if craft.get(spec):
            label = 'relations' if spec == 'relationships' else spec
            payload[f'craft_{label}_spec'] = craft[spec]
        return _run_json_step(calls, key, task, payload, check, key.rsplit(':', 1)[1] + '-v1',
                              step_id='story_cards', briefing_compiler=compiler, max_kb_lookups=0,
                              include_stage_handoff=False, include_corpus_refs=False)

    # Preserve the call boundaries and response shape of an interrupted book.
    prior = j.latest(WORLD)
    prior_payload = _frozen_inputs(j, WORLD) if prior and (prior.get('input') or {}).get('request') else None
    old_format = prior_payload is not None and not prior_payload.get('world_format')
    split = j.latest(SYNOPSIS) or not prior and needs_expansion({
        **shared, 'project_card_reference': project_card_reference(j.store) or {},
    })
    outline = None
    inputs = {} if old_format else {'world_format': 'world-design-v2'}
    if split:
        overview = plan(SYNOPSIS, SYNOPSIS_PROMPT, synopsis_brief, validate_synopsis, inputs,
                        '世界背景 历史演变 文明 社会生态 世界体系 世界根本冲突', 'world')
        outline = overview['world_outline']
        inputs['world_outline'] = outline
    world = plan(WORLD, WORLD_PROMPT, world_brief,
                 validate_world if old_format else lambda data: validate_delivery(data, outline=outline),
                 inputs, '世界运转 势力 资源 权限 力量体系 地域 生态 核心矛盾 公开危机 隐蔽流 暗流期', 'world')
    worlds = world['world_cards']
    opening = {'world_cards': worlds}
    if not old_format:
        opening.update(world_outline=outline or world['world_outline'], world_secrets=world.get('world_secrets', []))
    from nw.context.world_visibility import public_design
    shared['substep_1a_contract'] = public_design(design)
    people_input = cast_sources(opening)
    atlas = cast_atlas(j, base.get('wizard_preferences') or {}, design)
    if atlas:
        people_input['character_atlas_references'] = atlas

    def check_people(data: Row) -> None:
        source = _frozen_inputs(j, CAST)
        validate_cast(data, atlas=source.get('character_atlas_references') or [])
        validate_knowledge(data, opening)
        if {w['id'] for w in source['world_cards_2a']} & {c['id'] for c in data['character_cards']}:
            raise ValueError('人物编号与世界卡编号重合，请为人物另取编号。')

    cast = plan(CAST, CAST_PROMPT, cast_brief, check_people, people_input,
                '主角 重要配角 对立人物 身份 生活经历 认知 能力限制 资源 立场', 'cast')
    people = cast['character_cards']
    opening['character_cards'] = people
    if opening.get('world_secrets'):
        opening['secret_knowledge'] = cast.get('secret_knowledge') or []
    relations = plan(RELATIONS, RELATIONS_PROMPT, relations_brief, lambda data: validate_relations(data, people),
                     {'world_cards_2a': people_input['world_cards_2a'], 'character_cards_2b': people,
                      **{k: opening[k] for k in ('world_outline', 'secret_knowledge') if opening.get(k)}},
                     '既有关系 双向态度 权力差 信任 情感债务 信息差', 'relationships')
    return {**opening, 'character_relations': relations['character_relations']}


def opening_for_outline(opening: Row) -> str:
    from nw.opening_design import design_document
    from nw.world_handoff import author_world
    blocks = author_world(opening)
    for field, label in (('world_cards', '世界的运转和发展条件'), ('character_cards', '核心人物的起点'),
                         ('character_relations', '故事开始时已存在的关系')):
        blocks.append('## ' + label)
        values = opening.get(field) or []
        blocks.extend(design_document(v) for v in values)
        if not values:
            blocks.append('尚无已确定的关系。')
    return '\n'.join(blocks)


def match_opening_cast(outline: Row, opening: Row) -> None:
    from nw.outline_handoff import outline_cast_rows, outline_protagonist_name
    by_id = {c['id']: c['name'] for c in opening['character_cards']}
    by_name = {name: key for key, name in by_id.items()}
    hero = next(c for c in opening['character_cards'] if c.get('character_tier') == 'protagonist')
    if outline_protagonist_name(outline) != hero['name']:
        raise ValueError(f"请沿用核心人物卡中的主角 {hero['id']} {hero['name']}。")
    cast = outline_cast_rows(outline)
    if not any(c.get('id') == hero['id'] and c['name'] == hero['name'] for c in cast):
        raise ValueError(f"大纲 core_cast 请收录主角 {hero['id']} {hero['name']}。")
    for item in cast:
        cid, name = item.get('id'), item['name']
        if (cid in by_id and (by_id[cid] != name or item.get('name_pending'))
                or name in by_name and by_name[name] != cid):
            raise ValueError(f'请核对大纲中的人物 {cid} {name} 与已有姓名和编号。')


def current_outline(book: Row) -> Row:
    # The initial snapshot belongs to the outline approval. Later stages have live cards.
    return {k: v for k, v in book.items() if k != 'opening_design'}


def develop_story(calls: Any, book: Row, base: Row, topic: str) -> Row:
    from nw.story_development import DEVELOPMENT_PROMPT, development_brief, merge_development
    from nw.workflow_v2 import _run_json_step, _validate_story_cards
    from nw.book_design import outline_for_reader

    opening = book['opening_design']
    outline = current_outline(book)
    payload = {**base, 'book_outline': outline_for_reader(outline),
               **{k: opening[k] for k in ('world_outline','world_secrets','secret_knowledge') if opening.get(k)},
               'world_cards_2a': opening['world_cards'], 'character_cards_2b': opening['character_cards'],
               'opening_relations': {'character_relations': opening['character_relations']},
               'step_materials': _sources(calls.journal, DEVELOPMENT, topic,
                                          '个人经历 成长弧光 交集 退场 关系变化 势力与世界发展', 10)}

    def validate(data: Row) -> None:
        _validate_story_cards(merge_development(_frozen_inputs(calls.journal, DEVELOPMENT), data))

    result = _run_json_step(calls, DEVELOPMENT, DEVELOPMENT_PROMPT, payload, validate,
                            'story-development-v1', step_id='story_cards', max_kb_lookups=0,
                            briefing_compiler=development_brief, include_stage_handoff=False,
                            include_corpus_refs=False)
    return merge_development(_frozen_inputs(calls.journal, DEVELOPMENT), result)
