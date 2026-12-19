"""Immutable card versions and a separate log of author decisions."""
from dataclasses import asdict
import json
import sqlite3
from uuid import uuid4

from nw.sources import read_span
from nw.store import Store, now
from nw.story_models import CardLink, CardRef, DecisionRecord, DecisionRef, SourceRef
from nw.task_models import Ref, _ref, canonical, content_sha256


class CardConflict(ValueError):
    pass


_REQUIRED = {
    'brief': ('title', 'goal', 'constraints'),
    'world': ('title', 'rule', 'limits'),
    'character': ('name', 'role', 'want'),
    'style': ('title', 'guidance', 'check'),
    'taboo': ('title', 'constraint', 'check'),
    'plot': ('title', 'conflict', 'consequence'),
    'scene': ('title', 'goal', 'pov'),
    'promise': ('title', 'setup', 'payoff'),
    'rule': ('title', 'role', 'original_meaning', 'applies_when', 'excludes_when', 'operation',
             'counterexample', 'check', 'explanation'),
    'volume': ('title', 'goal', 'turn'),
    'chapter': ('title', 'goal', 'consequence'),
}
_OPTIONAL = {
    'brief': ('pov', 'reader_promise', 'author_words', 'interpretation', 'completion', 'acceptance'),
    'world': ('cost', 'history', 'locations', 'scene_visuals', 'resources', 'permissions', 'structural_tension',
              'factions_and_hierarchy', 'time_and_terminology', 'current_state',
              'professions_and_classes', 'physics_and_power_engine', 'advancement_paths',
              'world_autonomous_events', 'public_crisis', 'world_development', 'opening_and_scene_world_anchors',
              'lifecycle_status', 'travel_and_connections', 'exploration_hooks', 'lore_exposition_seeds'),
    'character': ('need', 'wound', 'strength', 'flaw', 'voice', 'relationship', 'scene_function',
                  'background', 'life_background', 'daily_life_and_routine', 'personal_key_events',
                  'character_depth', 'core_conflict', 'behavior', 'boundaries', 'change_conditions',
                  'ability_cost', 'independent_goal',
                  'identity_and_appearance', 'public_persona', 'fear_and_bottom_line', 'personal_secret',
                  'world_binding', 'story_function',
                  'decision_and_bias', 'moral_stance', 'physical_state', 'character_tier', 'arc_type', 'golden_finger',
                  'situation', 'knowledge_scope', 'ability_limits', 'speech_and_habits',
                  'memory_anchor', 'ooc_redline', 'appellations',
                  'personality', 'emotional_traits',
                  'world_cognition', 'advancement_cognition', 'resource_cognition', 'goal_cognition', 'identity_expertise',
                  'values_and_worldview_scale', 'high_value_pursuit', 'disdained_and_despised', 'obsession_or_distortion',
                  'initial_distance_to_protagonist', 'interaction_etiquette_and_tactics',
                  'cognitive_ceiling', 'cognitive_baseline', 'public_knowledge_scope', 'ongoing_affairs',
                  'operating_code', 'bound_atlas_id',
                  'arc_start', 'arc_direction', 'current_state', 'current_mood', 'resources_held',
                  'lifecycle_status', 'first_appear_stage', 'appear_stage', 'last_known_location', 'attitudes_by_tier'),
    'style': ('reference', 'pov', 'syntax', 'avoid'),
    'taboo': ('reason',),
    'plot': ('choice', 'resistance', 'ending_direction', 'central_question', 'payoff_window',
             'reader_promise', 'protagonist_want', 'protagonist_payoff_dna', 'cost', 'key_turns', 'ending_echo',
             'core_selling_point', 'world_factions_and_stakes', 'protagonist_daily_life_base', 'macro_events_and_schemes',
             'antagonist_force', 'opening_hook', 'world_and_cast_needs', 'golden_finger',
             'golden_finger_tree', 'power_and_world_scale', 'opening_arc_promise', 'paradigm_id',
             'story_drive_mode', 'ending_tone', 'dual_climax_plan', 'combo_design_blueprint',
             'no_easy_exit', 'first_30_payoff_ladder', 'contract_summary', 'project_proposal', 'protagonist_name'),
    'scene': ('function', 'location', 'spatial_anchor', 'story_time', 'time_and_span', 'entering_state', 'conflict', 'choice',
              'planned_result', 'allowed_disclosure', 'disclosure_order', 'length_flexibility', 'narrative_person',
              'chapter_synopsis', 'emotional_arc', 'arc_beat', 'protagonist_arc_shift',
              'arc_id', 'arc_beat_role', 'payoff_type', 'leverage_note',
              'chapter_rhythm_type', 'tension_level', 'beat_role', 'rhythm_gear_plan',
              'chosen_craft', 'camera_plan', 'locked_npc_realms',
              'chapter_payoff', 'reader_gains',
              'chapter_hook', 'target_words_hint', 'track_focus', 'pruned_non_essentials',
              'chapter_causal_spine', 'zoom_mode',
              'obstacle_and_reversal', 'solo_thinking_and_prep', 'value_contrast_and_setup_chain',
              'protagonist_inner_shift', 'causal_order_note',
              'lookahead_note', 'stage_engine', 'paradigm_id'),
    'promise': ('due', 'introduced_at', 'misdirection', 'partial_payoff', 'invalidation_reason'),
    'rule': ('number',),
    'volume': ('ending_direction', 'opening_situation', 'key_choices', 'ending_shift', 'protagonist_arc_stage',
               'chapter_outline_summary', 'volume_antagonist', 'volume_promises', 'paradigm_id', 'chosen_craft'),
    'chapter': ('reader_promise', 'inherits_from', 'pov', 'narrative_person', 'time_and_span', 'location', 'spatial_anchor',
                'core_event', 'key_choice_and_cost',
                'chapter_payoff', 'reader_gains', 'chapter_hook', 'knowledge_boundary', 'disclosure_order', 'cast_notes', 'promise_plan',
                'chapter_synopsis', 'emotional_arc', 'arc_beat', 'protagonist_arc_shift',
                'arc_id', 'arc_beat_role', 'payoff_type', 'leverage_note',
                'chapter_rhythm_type', 'tension_level', 'beat_role', 'rhythm_gear_plan',
                'chosen_craft', 'camera_plan', 'locked_npc_realms',
                'actual_summary', 'target_words_hint',
                'chapter_causal_spine', 'zoom_mode',
                'obstacle_and_reversal', 'solo_thinking_and_prep', 'value_contrast_and_setup_chain',
                'protagonist_inner_shift', 'causal_order_note',
                'track_focus', 'pruned_non_essentials', 'lookahead_note', 'stage_engine', 'paradigm_id'),
}
# Both initial and later cast additions use the same prose fields as the card validator.
CHARACTER_TEXT_FIELDS = (*_REQUIRED['character'], *_OPTIONAL['character'], 'text')
_LISTS = {'brief': ('dependencies',), 'plot': ('choice_chain', 'turning_points', 'flexible_parts'),
          'character': ('bound_attitudes',),
          'scene': ('characters', 'plot_beats', 'skip_fast', 'forbidden_spoiler_terms', 'state_delta_summary'), 'rule': ('effect_notes',),
          'volume': ('chapter_roadmap', 'background_event_ids'),
          'promise': ('cast_ids', 'event_ids'),
          'chapter': ('arc_passage_ids', 'characters', 'scene_splits', 'plot_beats', 'skip_fast', 'forbidden_spoiler_terms', 'state_delta_summary')}
_MAPS = {'scene': ('character_goals', 'character_initial_moods'), 'chapter': ('character_goals', 'character_initial_moods')}
_READABLE_IDENTITIES = {
    'plot': 'title', 'volume': 'title', 'chapter': 'title', 'world': 'title', 'character': 'name',
}
_DECISIONS = frozenset({'trial', 'approved', 'disabled'})
_RELATIONS = frozenset({'interprets', 'corrects', 'contradicts', 'depends_on', 'contains', 'supersedes'})


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _list_of_text(value: object) -> bool:
    return isinstance(value, list) and all(_text(item) for item in value)


def _body(kind: str, value: object) -> dict:
    required = set(_REQUIRED[kind])
    optional = set(_OPTIONAL[kind]) | {'creation_reason'}
    if kind in _READABLE_IDENTITIES:
        optional.add('text')
        if isinstance(value, dict) and _text(value.get('text')):
            identity = _READABLE_IDENTITIES[kind]
            optional.update(required - {identity})
            required = {identity}
    if kind == 'chapter' and isinstance(value, dict) and value.get('chapter_script'):
        from nw.substep_pipeline import validate_chapter_script_valve
        if not validate_chapter_script_valve(value):
            required.discard('consequence')
            optional.add('consequence')
    lists = set(_LISTS.get(kind, ())) | {'holders', 'tags', 'unknowns'}
    maps = set(_MAPS.get(kind, ()))
    structured = {'plot': {'length_plan'}, 'chapter': {'word_budget'}, 'volume': {'word_budget'},
                  'scene': {'word_budget', 'chapter_word_budget', 'length_policy'}}.get(kind, set())
    extra = {
        'character': {'casting', 'asymmetric_relations', 'arc_milestones', 'state_history', 'updated_at_chapter',
                      'first_appear_chapter', 'character_outline', 'character_details'},
        'world': {'state_history', 'updated_at_chapter', 'npc_autonomous_events', 'villain_schemes'},
        'plot': {'opening_design', 'members', 'story_segments', 'single_volume', 'sub_arcs', 'core_mystery_and_symbol', 'volume_roadmap', 'core_cast', 'protagonist_events'},
        'volume': {'reused_from_book', 'chapter_splits', 'pacing_table', 'sub_arcs', 'volume_arcs', 'volume_stages', 'volume_l2_cast', 'detailed_chapters', 'secret_unlock_ledger'},
        'chapter': {'phase', 'pace', 'sub_arc_ids', 'main_event_ids', 'time_id', 'cast_events', 'updated_at_chapter', 'event_closures', 'scene_attitude_plan', 'chapter_script', 'world_cursor_in', 'world_cursor_out', 'transient_l3_cast', 'cast_stakes_and_cognition', 'secondary_pov_beats', 'person_mix_beats'},
        'scene': {'main_event_ids', 'time_id', 'cast_events', 'event_closures', 'scene_attitude_plan', 'chapter_script', 'world_cursor_in', 'world_cursor_out', 'transient_l3_cast', 'cast_stakes_and_cognition', 'secondary_pov_beats', 'person_mix_beats'},
    }.get(kind, set())
    if (not isinstance(value, dict) or
            not required <= value.keys() or
            value.keys() - required - optional - lists - maps - structured - extra - {'visibility'} or
            any(not _text(value[key]) for key in required) or
            any(value[key] is not None and not _text(value[key]) for key in optional & value.keys()) or
            any(not _list_of_text(value[key]) for key in lists & value.keys()) or
            any(not isinstance(value[key], dict) or
                any(not _text(k) or not _text(v) for k, v in value[key].items()) for key in maps & value.keys())):
        raise ValueError(f'Invalid {kind} card body')
    if kind == 'plot' and 'opening_design' in value:
        opening = value['opening_design']
        if not isinstance(opening, dict) or any(
            not isinstance(opening.get(k), list) or not all(isinstance(row, dict) for row in opening[k])
            for k in ('world_cards', 'character_cards', 'character_relations')
        ) or not opening['world_cards'] or not opening['character_cards']:
            raise ValueError('大纲的世界、人物和初始关系资料不完整。')
    if 'updated_at_chapter' in value and (type(value['updated_at_chapter']) is not int or value['updated_at_chapter'] < 0):
        raise ValueError(f'Invalid {kind} updated_at_chapter')
    if 'protagonist_events' in value:
        from nw.cast_outline_design import validate_book_timeline
        validate_book_timeline(value)
    if 'sub_arc_ids' in value and not _list_of_text(value['sub_arc_ids']):
        raise ValueError(f'Invalid {kind} sub_arc_ids')
    if kind == 'chapter' and any(key in value and not _text(value[key]) for key in ('phase', 'pace')):
        raise ValueError('Invalid chapter phase or pace')
    if 'main_event_ids' in value and not _list_of_text(value['main_event_ids']):
        raise ValueError(f'Invalid {kind} main_event_ids')
    if 'time_id' in value and not _text(value['time_id']):
        raise ValueError(f'Invalid {kind} time_id')
    if 'character_outline' in value:
        from nw.cast_outline_design import validate_character_outline
        validate_character_outline(value['character_outline'])
    if 'character_details' in value:
        # These are the structured sources of named prose fields, not extra card properties.
        details = value['character_details']
        if (not isinstance(details, dict)
                or any(k not in (*CHARACTER_TEXT_FIELDS, 'bound_attitudes') or k not in value
                       or not isinstance(v, (dict, list)) for k, v in details.items())):
            raise ValueError('Invalid character character_details')
    for key in ('npc_autonomous_events', 'villain_schemes', 'cast_events'):
        if key in value and (not isinstance(value[key], list) or any(not isinstance(row, dict) for row in value[key])):
            raise ValueError(f'Invalid {kind} {key}')
    if 'single_volume' in value and type(value['single_volume']) is not bool:
        raise ValueError('Invalid plot single_volume flag')
    if 'core_cast' in value:
        from nw.outline_handoff import validate_outline_cast
        cast = value['core_cast']
        if not isinstance(cast, list) or any(
            not isinstance(row, dict) or not _text(row.get('name'))
            or any(key in row and not _text(row[key]) for key in ('id', 'role', 'appear_stage', 'story_function', 'outlook'))
            for row in cast
        ):
            raise ValueError('Invalid plot core_cast')
        validate_outline_cast(value)
    if 'core_mystery_and_symbol' in value:
        cms = value['core_mystery_and_symbol']
        if not (_text(cms) or (isinstance(cms, dict) and cms and all(_text(k) and _text(v) for k, v in cms.items()))):
            raise ValueError('Invalid plot core_mystery_and_symbol')
    if 'reused_from_book' in value and type(value['reused_from_book']) is not bool:
        raise ValueError('Invalid volume reused_from_book flag')
    if 'pacing_table' in value:
        pt = value['pacing_table']
        if not isinstance(pt, list) or any(
            not isinstance(row, dict)
            or not (_text(row.get('chapter_range')) or (type(row.get('chapter_index')) is int and row['chapter_index'] >= 1))
            for row in pt
        ):
            raise ValueError('Invalid volume pacing_table')
    if 'sub_arcs' in value:
        sa = value['sub_arcs']
        if not isinstance(sa, list) or any(not isinstance(row, dict) or not _text(row.get('title')) for row in sa):
            raise ValueError(f'Invalid {kind} sub_arcs')
    if 'volume_arcs' in value:
        va = value['volume_arcs']
        if not isinstance(va, list) or any(not isinstance(row, dict) or not _text(row.get('title')) for row in va):
            raise ValueError(f'Invalid {kind} volume_arcs')
    if 'secondary_pov_beats' in value:
        spb = value['secondary_pov_beats']
        if not isinstance(spb, list) or any(
            not ((isinstance(r, dict) and _text(r.get('pov') or r.get('pov_id'))) or _text(r))
            for r in spb
        ):
            raise ValueError(f'Invalid {kind} secondary_pov_beats')
    if 'person_mix_beats' in value:
        pmb = value['person_mix_beats']
        if not isinstance(pmb, list) or any(
            not ((isinstance(r, dict) and _text(r.get('mode') or r.get('scene_pov_mode'))) or _text(r))
            for r in pmb
        ):
            raise ValueError(f'Invalid {kind} person_mix_beats')
    if 'event_closures' in value:
        ec = value['event_closures']
        if not isinstance(ec, list) or any(not isinstance(row, dict) or not _text(row.get('event')) for row in ec):
            raise ValueError(f'Invalid {kind} event_closures')
    if 'scene_attitude_plan' in value:
        sap = value['scene_attitude_plan']
        if not isinstance(sap, list) or any(
            not isinstance(row, dict) or not _text(row.get('actor') or row.get('character') or row.get('attitude'))
            for row in sap
        ):
            raise ValueError(f'Invalid {kind} scene_attitude_plan')
    if 'asymmetric_relations' in value:
        rels = value['asymmetric_relations']
        if not isinstance(rels, list) or any(not isinstance(r, dict) or not _text(r.get('target_id') or r.get('target_name')) for r in rels):
            raise ValueError('Invalid character asymmetric_relations')
    if 'arc_milestones' in value:
        arcs = value['arc_milestones']
        if not isinstance(arcs, list) or any(not isinstance(a, dict) or not _text(a.get('stage')) for a in arcs):
            raise ValueError('Invalid character arc_milestones')
    if 'state_history' in value:
        hist = value['state_history']
        if not isinstance(hist, list) or any(not isinstance(h, dict) or not _text(h.get('summary') or h.get('change')) for h in hist):
            raise ValueError(f'Invalid {kind} state_history')
    if kind == 'character' and 'casting' in value:
        from nw.materials.cast_design import validate_card
        validate_card(value)
    if included := structured & value.keys():
        from nw.length_plan import check_book, check_budget
        for key in included:
            if key == 'length_policy':
                from nw.length_settings import parse_length_changes
                policy = value[key]
                if (not isinstance(policy, dict) or parse_length_changes(policy) != policy
                        or any(type(v) is not int for k, v in policy.items() if k != 'length_mode')):
                    raise ValueError('场景引用的项目篇幅必须是冻结的篇幅配置')
            elif key == 'length_plan':
                check_book(value[key], allow_estimates='single_volume' in value)
            else:
                check_budget(value[key])
    if kind in ('scene', 'chapter') and 'narrative_person' in value:
        from nw.materials.narration import PERSONS
        if value['narrative_person'] not in PERSONS:
            raise ValueError('场景叙述人称不在可用形式中')
    if 'members' in value and (not isinstance(value['members'], list) or
            any(not _ref(ref) or set(ref) != {'kind', 'id', 'version', 'sha256'} or ref['kind'] != 'card'
                for ref in value['members'])):
        raise ValueError('Plan members require pinned card references')
    result = {'visibility': 'author_only', **value}
    if (result['visibility'] not in ('author_only', 'public', 'holders') or
            bool(result.get('holders')) != (result['visibility'] == 'holders')):
        raise ValueError('Invalid card body visibility or lists')
    if kind == 'rule' and result['role'] not in ('method', 'source_definition', 'rejected_instruction'):
        raise ValueError('Invalid rule body role')
    return result


def _card_values(store: Store, card: dict) -> tuple[str, str, str, str, str]:
    if (not isinstance(card, dict) or
            card.keys() - {'card_id', 'kind', 'origin', 'body', 'source_refs', 'status', 'version'}):
        raise ValueError('Invalid card envelope')
    if card.get('status', 'proposal') != 'proposal':
        raise ValueError('New card versions must be proposal')
    card_id, kind, origin = card.get('card_id'), card.get('kind'), card.get('origin')
    if not _text(card_id) or not _text(kind) or kind not in _REQUIRED or origin not in ('repository', 'author', 'model'):
        raise ValueError('Card requires an ID, known kind and explicit origin')
    refs = card.get('source_refs', [])
    if not isinstance(refs, list) or (origin == 'repository' and not refs):
        raise ValueError('Repository cards require a verified source')
    seen: set[SourceRef] = set()
    for item in refs:
        try:
            ref = SourceRef(**item)
        except TypeError:
            raise ValueError('Invalid card source reference') from None
        read_span(store, ref)
        if ref in seen:
            raise ValueError('Duplicate card source reference')
        seen.add(ref)
    return card_id, kind, origin, canonical(_body(kind, card.get('body'))), canonical(refs)


def _row(store: Store, ref: CardRef) -> sqlite3.Row:
    if not _text(ref.card_id) or type(ref.version) is not int or ref.version < 1:
        raise ValueError('Invalid card reference')
    row = store.connection.execute('SELECT * FROM cards WHERE card_id=? AND version=?',
                                   (ref.card_id, ref.version)).fetchone()
    if row is None:
        raise ValueError('Card version not found')
    return row


def _append(store: Store, card: dict, expected_version: int | None) -> CardRef:
    card_id, kind, origin, body, refs = _card_values(store, card)
    row = store.connection.execute('SELECT version,kind FROM cards WHERE card_id=? ORDER BY version DESC LIMIT 1',
                                   (card_id,)).fetchone()
    actual = row['version'] if row else None
    if (expected_version is not None and (type(expected_version) is not int or expected_version < 1) or
            expected_version != actual or card.get('version', expected_version) != expected_version):
        raise CardConflict(f'Card {card_id} expected version {expected_version}, found {actual}')
    if row and row['kind'] != kind:
        raise CardConflict(f'Card {card_id} cannot change kind')
    version = (actual or 0) + 1
    store.connection.execute('INSERT INTO cards VALUES (?,?,?,?,?,?,?)',
                             (card_id, version, kind, origin, body, refs, now()))
    return CardRef(card_id, version)


def save_card(store: Store, card: dict, expected_version: int | None) -> CardRef:
    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        return _append(store, card, expected_version)


def decision_history(store: Store, ref: CardRef) -> list[DecisionRef]:
    _row(store, ref)
    rows = store.connection.execute(
        'SELECT id,decision FROM card_decisions WHERE card_id=? AND version=? ORDER BY rowid',
        (ref.card_id, ref.version))
    return [DecisionRef(row['id'], ref, row['decision']) for row in rows]


def read_decision(store: Store, decision_id: str) -> DecisionRecord:
    row = store.connection.execute(
        'SELECT * FROM card_decisions WHERE id=?', (decision_id,)).fetchone()
    if row is None:
        raise ValueError('Card decision not found')
    ref = DecisionRef(row['id'], CardRef(row['card_id'], row['version']), row['decision'])
    return DecisionRecord(ref, row['reason'], row['created_at'])


def read_card(store: Store, ref: CardRef) -> dict:
    row = _row(store, ref)
    decision = store.connection.execute(
        'SELECT decision FROM card_decisions WHERE card_id=? AND version=? ORDER BY rowid DESC LIMIT 1',
        (ref.card_id, ref.version)).fetchone()
    return {**asdict(ref), 'kind': row['kind'], 'origin': row['origin'], 'body': json.loads(row['body_json']),
            'source_refs': json.loads(row['source_refs_json']), 'status': decision['decision'] if decision else 'proposal'}


def card_input_ref(card: dict) -> Ref:
    payload = {key: value for key, value in card.items() if key != 'status'}
    return Ref('card', card['card_id'], card['version'], content_sha256(payload))


def decide_card(store: Store, ref: CardRef, decision: str, reason: str, *,
                decision_id: str | None = None) -> DecisionRef:
    if not _text(decision) or decision not in _DECISIONS or not _text(reason):
        raise ValueError('A card decision requires trial, approved or disabled and a reason')
    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        row = _row(store, ref)
        if row['kind'] == 'rule' and decision != 'disabled':
            if json.loads(row['body_json'])['role'] != 'method':
                raise ValueError('A source-only rule cannot be made usable')
            if row['origin'] == 'model' and not json.loads(row['source_refs_json']):
                raise ValueError('A model rule needs a verified source or an explicit author version')
        ident = decision_id or uuid4().hex
        if decision_id and store.connection.execute('SELECT 1 FROM card_decisions WHERE id=?', (ident,)).fetchone():
            saved = read_decision(store, ident)
            if saved.ref != DecisionRef(ident, ref, decision) or saved.reason != reason:
                raise ValueError('Card decision ID already binds a different decision')
            return saved.ref
        store.connection.execute('INSERT INTO card_decisions VALUES (?,?,?,?,?,?)',
                                 (ident, ref.card_id, ref.version, decision, reason, now()))
    return DecisionRef(ident, ref, decision)


def eligible_rule_refs(store: Store) -> list[CardRef]:
    """Use the newest decided version; pending proposals do not remove earlier guidance."""
    return [CardRef(*row) for row in store.connection.execute("""
        SELECT c.card_id,c.version FROM cards c
        WHERE c.kind='rule' AND json_extract(c.body_json,'$.role')='method'
          AND c.version=(SELECT MAX(v.version) FROM card_decisions v WHERE v.card_id=c.card_id)
          AND (SELECT decision FROM card_decisions d WHERE d.card_id=c.card_id AND d.version=c.version
               ORDER BY d.rowid DESC LIMIT 1) IN ('trial','approved')
        ORDER BY c.card_id
    """)]


def _link(store: Store, source: CardRef, target: CardRef, relation: str) -> CardLink:
    if not _text(relation) or relation not in _RELATIONS or source == target:
        raise ValueError('Invalid card relation')
    _row(store, source)
    _row(store, target)
    store.connection.execute(
        'INSERT INTO card_links VALUES (?,?,?,?,?,?) '
        'ON CONFLICT(from_card_id,from_version,to_card_id,to_version,relation) DO NOTHING',
        (uuid4().hex, source.card_id, source.version, target.card_id, target.version, relation))
    return CardLink(source, target, relation)


def link_cards(store: Store, source: CardRef, target: CardRef, relation: str) -> CardLink:
    with store.connection:
        store.connection.execute('BEGIN IMMEDIATE')
        return _link(store, source, target, relation)


def read_links(store: Store, ref: CardRef) -> list[CardLink]:
    _row(store, ref)
    rows = store.connection.execute(
        'SELECT to_card_id,to_version,relation FROM card_links WHERE from_card_id=? AND from_version=? ORDER BY rowid',
        (ref.card_id, ref.version))
    return [CardLink(ref, CardRef(r[0], r[1]), r[2]) for r in rows]
