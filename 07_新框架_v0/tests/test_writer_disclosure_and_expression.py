import json

from nw.blind_reader_critic import run_blind_reader_regression_checks
from nw.context.briefing_compiler import compile_writer_briefing
from nw.fact_ledger import build_writer_fact_ledger_packet, upsert_fact_entry
from nw.store import Store


def test_previous_opening_plan_does_not_become_current_reader_knowledge(tmp_path):
    with Store(tmp_path / 'book', create=True, test_mode=True) as store:
        store.init_project('试书')
        upsert_fact_entry(store, name='信', category='term', first_chapter=1,
                          reader_known='第1章尚未收到，将于夜里送到。')
        upsert_fact_entry(store, name='信上的印', category='term', first_chapter=1,
                          reader_known='第1章查明印泥是蓝色。')
        upsert_fact_entry(store, name='渡口', category='term', first_chapter=3,
                          reader_known='北岸旧码头。')
        first = '\n'.join(build_writer_fact_ledger_packet(store, chapter_index=1)['lines'])
        second = '\n'.join(build_writer_fact_ledger_packet(store, chapter_index=2)['lines'])
        assert '尚未收到' in first
        assert '尚未收到' not in second
        assert '印泥是蓝色' in second
        assert '北岸旧码头' not in second


def test_writer_can_read_third_selected_craft_excerpt_without_duplicate_directive():
    refs = [{'layer': 'pinned_5b', 'key': str(i), 'use_for': '读书时的选用理由',
             'excerpt': excerpt} for i, excerpt in enumerate(['长短句随节奏', '手上动作看得清', '不同人物各有口吻'])]
    scene = {'pov': '小李', 'chapter_script': [{'action_and_natural_turn': '小李进门。'}]}
    package = {'items': [
        {'source': 'scene:1', 'text': json.dumps(scene, ensure_ascii=False)},
        {'source': 'kb-references', 'text': json.dumps(refs, ensure_ascii=False)},
    ]}
    result = compile_writer_briefing(package)
    assert all(ref['excerpt'] in result for ref in refs)
    assert '读书时的选用理由' not in result


def test_direct_emotion_and_change_of_plan_are_not_automatic_editorial_errors():
    report = run_blind_reader_regression_checks('她有些错愕。她原打算赶末班车，见孩子还在门口，就坐下等了一会儿。')
    assert report['blocking_count'] == 0
    assert not any(issue['code'] in {'BLIND_NARRATOR_EXPOSITION', 'BLIND_EMOTION_LABEL_OR_TELEMETRY'}
                   for issue in report['issues'])


def test_directed_chapter_supplies_its_own_pacing_and_legacy_card_can_use_book_context():
    pace = '返程从略，重逢详写。'
    arc = '起初不敢开口，到最后能为旁人出面。'
    scene = {'pov': '阿远', 'narrative_speed_mix': pace, 'planned_result': '二人终于见面。'}
    spine = {'source': 'story-spine', 'text': json.dumps({'protagonist_payoff_dna': arc}, ensure_ascii=False)}

    def briefing(scene_body):
        return compile_writer_briefing({'items': [
            {'source': 'scene:1', 'text': json.dumps(scene_body, ensure_ascii=False)}, spine,
        ]})

    directed = briefing({**scene, 'chapter_script': [{'action_and_natural_turn': '阿远上路探亲。'}]})
    assert directed.count(pace) == 1
    assert arc not in directed
    assert '二人终于见面。' in directed
    assert arc in briefing(scene)
