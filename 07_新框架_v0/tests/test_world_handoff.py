"""Offline handoffs from author notes to actor knowledge and chapter references."""
import pytest

from nw import world_handoff as handoff
from nw.arc_engine import chapter_review_source_evidence
from nw.chapter_planning import world_context
from nw.substep_pipeline import lookup_chapter_world_condition, normalize_world_card
from nw.world_creation import validate_delivery


def message(actor, text='潮标的高度变了'):
    return dict(secret_id='S1', character_id=actor, knowledge=text, source='对照旧图')


def project():
    world = dict(id='bay', title='东湾', text='验潮人负责通航。', history='旧潮标原由渔行管理。',
                 public_crisis='船队滞留。', resources='海图归测绘局。')
    opening = dict(world_outline='东湾因潮汛限航，船行代管潮标。', world_cards=[world],
                   world_secrets=[dict(id='S1', world_id='bay', truth='改动潮标是为了让深水港的竞争者失去船队。',
                                       signs='潮标旁出现新凿痕', known_by='保管人见过旧图', condition='账册公开')],
                   secret_knowledge=[message('keeper', '保管人记得旧图')])
    return dict(opening_design=opening, story_segments=[dict(volume_indices=[1], secret_ids=['S1'])])


def test_starting_cast_knows_only_the_role_basis_and_must_name_a_source():
    opening = project()['opening_design']
    supplied = handoff.cast_sources(opening)
    assert supplied['knowledge_basis'] == [dict(id='S1', world_id='bay', signs='潮标旁出现新凿痕', known_by='保管人见过旧图')]
    assert '竞争者' not in str(supplied) and '账册公开' not in str(supplied)
    people = dict(character_cards=[dict(id='keeper')])
    for value in (None, [message('visitor')], [dict(message('keeper'), secret_id='not-set')], [message('keeper', '')]):
        with pytest.raises(ValueError):
            handoff.validate_knowledge({**people, 'secret_knowledge': value}, opening)
    handoff.validate_knowledge({**people, 'secret_knowledge': []}, opening)
    handoff.validate_knowledge({**people, 'secret_knowledge': [message('keeper')]}, opening)


def test_author_is_scoped_to_the_right_volume_and_public_fields():
    book = project()
    author = handoff.for_volume(book, 1, [])
    assert '竞争者' in str(author) and '竞争者' not in str(handoff.for_volume(book, 2, []))
    cards = [dict(card_id='keeper', kind='character', body={}),
             dict(card_id='bay', kind='world', body=book['opening_design']['world_cards'][0])]
    handoff.validate_splits({}, author, cards, extra=[{'world_reveals': [message('reader')]}])
    for item in (dict(world_reveals=[message('visitor')]), dict(secret_ids=['S2']),
                 dict(world_refs=[dict(world_card='bay', field='world_secrets')])):
        with pytest.raises(ValueError):
            handoff.validate_splits({}, author, cards, extra=[item])
    with pytest.raises(ValueError):
        handoff.validate_splits({}, handoff.for_volume(book, 2, []), cards, extra=[dict(world_reveals=[message('keeper')])])
    with pytest.raises(ValueError):
        handoff.check_outline({'protagonist_events': [{'secret_ids': ['S2']}]}, book['opening_design'])


def test_reader_and_two_actors_do_not_share_reveals_or_revive_abandoned_plans():
    book = project()
    splits = [dict(chapter_index=1, event_ids=['M1']), dict(chapter_index=2, event_ids=['M1'],
              world_reveals=[message('reader', '另一张图出自同一人'), message('pilot', '潮标高度不符')])]
    story = dict(chapter_splits=splits, volume_stages=[dict(chapter_range='1-2', main_event_ids=['M1'])])
    handoff.carry_refs(story, [dict(event_id='M1', secret_ids=['S1'])])

    def read(n, actor, cards=None):
        return '\n'.join(handoff.knowledge_window(
            book, cards or [], story, [dict(chapter_index=n, present_cast_ids=[actor])], chapter=True))

    assert read(1, 'pilot') == ''
    assert '保管人记得旧图' in read(1, 'keeper') and '同一人' not in read(1, 'keeper')
    assert '同一人' in read(2, 'keeper') and '潮标高度不符' not in read(2, 'keeper')
    assert '同一人' in read(2, 'pilot') and '保管人' not in read(2, 'pilot')
    assert '第2章 S1 pilot 本章经此事才得知' in read(2, 'pilot')
    assert '竞争者' not in read(2, 'pilot')
    earlier = [dict(card_id='volume_1', kind='volume', body=story)]
    following = dict(chapter_splits=[dict(chapter_index=3, secret_ids=['S1'], cast_ids=['pilot'])])
    plan = handoff.knowledge_window(book, earlier, following, following['chapter_splits'])
    assert '原定获悉' in str(plan)
    earlier.append(dict(kind='chapter', card_id='chapter_2', body=dict(actual_summary='领航员没有拿到图。')))
    assert handoff.knowledge_window(book, earlier, following, following['chapter_splits']) == []


def test_world_reference_retains_the_original_and_can_be_narrowed_per_chapter():
    world = project()['opening_design']['world_cards'][0]
    history = dict(world_card='bay', field='history')
    resource = dict(world_card='bay', field='resources')
    stage = dict(main_event_ids=['M1'], chapter_range='4-5')
    story = dict(volume_stages=[stage], chapter_splits=[
        dict(chapter_index=4, main_event_ids=['M1']), dict(chapter_index=5, world_refs=[resource])])
    handoff.carry_refs(story, [dict(event_id='M1', world_refs=[history])])
    chapters = [dict(chapter_index=n) for n in (4, 5, 6)]
    handoff.inherit_conditions(story, chapters)
    assert chapters == [dict(chapter_index=4, world_refs=[history]), dict(chapter_index=5, world_refs=[resource]),
                        dict(chapter_index=6)]
    world['history'] *= 80
    assert world['history'] in str(world_context([world], chapters[:1], level='chapter'))
    assert world['history'] not in str(world_context([world], chapters[1:2], level='chapter'))
    assert '旧潮标原由渔行管理' in str(chapter_review_source_evidence({}, chapters[0], [world], [], ''))


def test_legacy_hints_and_scheduled_development_stay_out_of_chapter_lookups():
    world = normalize_world_card(dict(id='bay', title='东湾', lore_exposition_seeds='幕后抬价',
        world_development='封港计划', public_crisis='船队滞留', world_autonomous_events='潮水上涨\n【预定发展，尚未发生】第三年结冰'))
    assert 'opening_and_scene_world_anchors' not in world
    old = dict(world, opening_and_scene_world_anchors='幕后抬价')
    payload = dict(world_cards=[old])
    def lookup(key):
        return lookup_chapter_world_condition(payload, dict(kb_query='核对船期', world_card='bay', field=key))
    assert '船队滞留' in lookup('public_crisis')
    assert '潮水上涨' in lookup('world_autonomous_events')
    for text in [*map(lookup, old), *world_context([old], [], level='batch')]:
        assert all(s not in text for s in ('第三年结冰', '幕后抬价', '封港计划'))
    assert handoff.relevant_development([world], [{'action':'造船'}], {}) == []
    assert '封港计划' in str(handoff.relevant_development([world], [], handoff.for_volume(project(), 1, [])))


def test_new_world_cards_keep_the_authors_own_setting_document():
    opening = project()['opening_design']
    del opening['world_cards'][0]['text']
    with pytest.raises(ValueError, match='text'):
        validate_delivery(opening)


def test_public_term_remains_usable_without_releasing_the_private_explanation_when_due(tmp_path):
    from nw.context.world_visibility import writer_ledger
    from nw.fact_ledger import build_writer_fact_ledger_packet, upsert_fact_entry
    from nw.store import Store
    with Store(tmp_path / 'novel', create=True, test_mode=True) as store:
        store.init_project('验潮')
        upsert_fact_entry(store, name='潮标', category='term', first_chapter=2, planned_reveal_chapter=8,
                          reader_known='东湾验潮依据', full_truth='潮标在退潮前曾被偷换')
        upsert_fact_entry(store, name='未露面的幕后人', category='term', first_chapter=7, planned_reveal_chapter=9,
                          reader_known='', full_truth='此人原是保管人')
        assert not build_writer_fact_ledger_packet(store, chapter_index=1)
        for n in (2, 8):
            raw = build_writer_fact_ledger_packet(store, chapter_index=n)
            safe = str(writer_ledger(raw))
            assert '东湾验潮依据' in safe
            assert '偷换' not in safe and '未露面' not in safe


def test_holder_only_card_cannot_be_read_as_a_public_world_fact():
    from nw.context.world_visibility import writer_world
    card = dict(id='registry', title='密册', visibility='holders', holders=['keeper'], rule='只收旧票')
    assert not handoff.public_worlds([card])
    assert not writer_world('registry', card, opening=True, holder='pilot')
    assert writer_world('registry', card, opening=True, holder='keeper')['rule'] == card['rule']
    assert handoff.public_worlds([card], holder='keeper') == [card]
    assert card['rule'] not in lookup_chapter_world_condition(
        {'world_cards': [card]}, dict(kb_query='凭据', world_card='registry', field='rule'))
