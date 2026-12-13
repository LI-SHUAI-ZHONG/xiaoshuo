import json
from types import SimpleNamespace

import pytest

from nw.context.stage_briefings import compile_review_or_revise_briefing, editor_issue_text
from nw.first_principles_compiler import apply_blind_editor_changes, build_step5b_blind_subtraction_messages
from nw.materials.evidence import review_result
from nw.prose_reading import read_opinions, reading_messages
from nw.spot_fix import apply_spot_fix_edits, compute_revision_diff, route_repair_scope, select_spot_fix_ranges


PROSE = [
    '“旧桥断了，得走北渡。”',
    '她听明白了，旧桥已经走不通了。',
    '“那我去叫还在桥边等的阿婆。”',
    '一提到阿婆，她就想起留在炕上的那顶小帽。',
]


def reply(edits):
    return json.dumps({'edits': edits}, ensure_ascii=False)


def test_blind_subtraction_keeps_choice_and_emotional_echo_verbatim():
    source = '\r\n\r\n'.join(PROSE)
    edit = {'paragraph': 1, 'original': PROSE[1], 'replacement': '', 'reader_evidence': PROSE[0]}
    assert apply_blind_editor_changes(source, reply([edit]))[0] == '\r\n\r\n'.join([PROSE[0], *PROSE[2:]])
    assert apply_blind_editor_changes(source, 'PASS_UNTOUCHED') == (source, [])
    assert apply_blind_editor_changes(source, reply([])) == (source, [])
    for key, value in [('reader_evidence', PROSE[1]), ('reader_evidence', '计划绕路'), ('original', '似乎记得是这句'),
                       ('paragraph', 2)]:
        text, audit = apply_blind_editor_changes(source, reply([{**edit, key: value}]))
        assert text == source and audit[0]['status'].startswith('unmatched')
    text, audit = apply_blind_editor_changes(source, reply([edit, edit]))
    assert PROSE[1] not in text and [x['status'] for x in audit] == ['applied', 'unmatched']
    joined, audit = apply_blind_editor_changes(source, reply([{**edit, 'replacement': '这里过不去了。'}]))
    assert '这里过不去了。' in joined and audit[0]['original'] == PROSE[1]
    oversized = {'paragraph':3, 'original':PROSE[3], 'replacement':'天气变了。'*100}
    mixed, audit = apply_blind_editor_changes(source, reply([edit, oversized]))
    assert PROSE[1] not in mixed and PROSE[3] in mixed and [row['status'] for row in audit] == ['applied','length_guard']
    joined, audit = apply_blind_editor_changes(source, reply([{**edit, 'replacement': '这里过不去了。'}]))
    review = compile_review_or_revise_briefing({'items':[], 'blind_editor_handoff':audit}, 'review', joined)
    assert review.index('【盲编对照】') > review.index('【正文读感】')
    assert PROSE[1] in review and '否定' in review
    messages = build_step5b_blind_subtraction_messages(source)
    assert '[P1]' in messages[1]['content'] and PROSE[1] in messages[1]['content']
    assert '感情' in messages[0]['content'] and 'PASS_UNTOUCHED' in messages[0]['content']


def test_terminal_editor_requires_prose_source_and_can_revise_on_style_alone():
    draft = SimpleNamespace(text='\n\n'.join(PROSE))
    issue = {'flaw_type': 'reader_restatement', 'excerpt_anchor': PROSE[1],
             'reader_evidence': PROSE[0], 'diagnosis': '对白已经交代断桥，后一句自行决定去叫人。'}
    review = {'recommendation': 'pass', 'verdict': 'PASS_UNTOUCHED', 'notes': '核验', 'core_changes': [], 'issues': [issue]}
    packet = {'items': [{'source': 'scene:2', 'text': '计划绕路'}, {'source': 'previous:1', 'text': '上回只看见桥墩还在。'}]}
    run = SimpleNamespace(output_text=json.dumps(review), context_package_json=json.dumps(packet))
    assert review_result(run, None, draft, None)['recommendation'] == 'revise'
    assert PROSE[0] in editor_issue_text(review) and PROSE[1] in editor_issue_text(review)
    for invalid in (PROSE[1], '计划绕路'):
        issue['reader_evidence'] = invalid
        run.output_text = json.dumps(review)
        with pytest.raises(ValueError):
            review_result(run, None, draft, None)
    issue['reader_evidence'] = '上回只看见桥墩还在。'
    run.output_text = json.dumps(review)
    assert review_result(run, None, draft, None)['verdict'] == 'NEEDS_SURGICAL_FIX'


def test_local_delete_does_not_rewrite_or_renumber_surviving_paragraphs_as_changes():
    source = '\n\n'.join(PROSE)
    plan = select_spot_fix_ranges(source, [1], max_affected_ratio=1.0)
    rid = plan['ranges'][0]['range_id']
    delete = {'range_id': rid, 'replacement': '', 'operation': 'delete'}
    result = apply_spot_fix_edits(source, plan, reply([delete]))
    assert result['protected_intact']
    assert result['text'] == '\n\n'.join([PROSE[0], *PROSE[2:]])
    diff = compute_revision_diff(source, result['text'], authorized_paragraphs=[1])
    assert diff['unchanged_paragraphs'] == 3 and diff['changed_indices'] == [1] and not diff['has_scope_drift']
    with pytest.raises(ValueError):
        apply_spot_fix_edits(source, plan, reply([{'range_id': rid, 'replacement': ''}]))
    plan_all = select_spot_fix_ranges(source, list(range(len(PROSE))), max_affected_ratio=1.0)
    with pytest.raises(ValueError):
        apply_spot_fix_edits(source, plan_all, reply([{**delete, 'range_id': plan_all['ranges'][0]['range_id']}]))


def test_local_route_includes_unique_prose_anchor_without_authorizing_comparison():
    source = '\n\n'.join(PROSE)
    review = {'repair_scope': 'local', 'target_paragraphs': [3], 'issues': [{
        'excerpt_anchor': PROSE[1], 'reader_evidence': PROSE[0], 'diagnosis': '这一句重述桥断。'}]}
    result = route_repair_scope(review, draft_text=source, max_affected_ratio=1.0)
    intervals = result['plan']['ranges']
    assert result['scope'] == 'local'
    assert [(r['start_paragraph'], r['end_paragraph']) for r in intervals] == [(1, 1), (3, 3)]
    brief = compile_review_or_revise_briefing({'items': []}, 'review', source, review)
    assert brief.index(PROSE[1]) < brief.index('【正文读感】') < brief.index('本场核验基准')
    assert 'reader_evidence' in brief and '情感或语气' in brief


def test_literary_reader_is_unprimed_and_formal_editor_can_defend_a_real_effect():
    text = '\n\n'.join(PROSE)
    previous = [{'source':'previous:abc', 'text':'上回只看见桥墩还在。'}]
    brief = reading_messages(text, previous)
    assert previous[0]['text'] in brief[1]['content'] and PROSE[-1] in brief[1]['content']
    assert '章纲' not in brief[1]['content'] and '修订意见' not in brief[1]['content']
    issue = {'excerpt_anchor':PROSE[1], 'reader_evidence':PROSE[0], 'diagnosis':'断桥的意思读者已经知道。'}
    reading = read_opinions(SimpleNamespace(output_text=json.dumps({'issues':[issue]})), text, previous)
    packet = {'items': previous, 'literary_reading': reading}
    summary = {'recommendation':'pass','verdict':'PASS_UNTOUCHED','core_changes':[],'notes':'本章按计划到达渡口。'}
    run = SimpleNamespace(output_text=json.dumps(summary),context_package_json=json.dumps(packet))
    draft = SimpleNamespace(text=text)
    decided = review_result(run, None, draft, None)
    assert decided['recommendation'] == 'revise' and decided['issues'][0]['excerpt_anchor'] == PROSE[1]
    disposition = {'issue':0,'decision':'keep','evidence':'章纲说了她会改走北渡。','reader_gain':'角色自我安慰的声音。'}
    run.output_text = json.dumps({**summary, 'reading_responses':[disposition]})
    assert review_result(run, None, draft, None)['recommendation'] == 'revise'
    disposition['evidence'] = PROSE[1]
    run.output_text = json.dumps({**summary, 'reading_responses':[disposition]})
    assert review_result(run, None, draft, None)['recommendation'] == 'pass'
    for citation, expected in [('“旧桥断了，得走北渡。”与“她听明白了，旧桥已经走不通了。”', 'pass'),
                               ('旧桥断了，得走北渡。／她听明白了，旧桥已经走不通了。', 'pass'),
                               (['旧桥断了，得走北渡。','她听明白了，旧桥已经走不通了。'], 'pass'),
                               ('旧桥断了，得走北渡。／今天改走南渡。', 'revise'),
                               ('“旧桥断了，得走北渡。”与“她走上南渡。”', 'revise'),
                               ('“旧桥断了，得走北渡。”另有传言“她听明白了，旧桥已经走不通了。”', 'revise')]:
        run.output_text = json.dumps({**summary, 'reading_responses':[{**disposition, 'evidence':citation}]})
        assert review_result(run, None, draft, None)['recommendation'] == expected
    mixed = read_opinions(SimpleNamespace(output_text=json.dumps({'issues':[
        issue, {**issue, 'reader_evidence':'计划绕路'}]})), text, previous)
    assert mixed['issues'] == reading['issues'] and mixed['unlocated'] == [PROSE[1]]


def test_formal_compound_citations_are_each_checked_and_merge_shared_reader_opinion():
    text = '\n\n'.join(PROSE)
    draft = SimpleNamespace(text=text)
    before = [{'source':'previous:1', 'text':'渡船昨夜就靠在岸边。'}]
    local = {'flaw_type':'reader_restatement','excerpt_anchor':PROSE[1],
             'reader_evidence':'旧桥断了，得走北渡。','diagnosis':'独立读者可核实的意见。'}
    issue = {**local, 'reader_evidence':'「旧桥断了，得走北渡。」「渡船昨夜就靠在岸边。」','diagnosis':'两句已交代。'}
    raw = {'recommendation':'revise','core_changes':[],'issues':[issue],'notes':'局部修。'}
    package = {'items':before,'literary_reading':{'issues':[local]}}
    run = SimpleNamespace(output_text=json.dumps(raw),context_package_json=json.dumps(package))
    result = review_result(run, None, draft, None)
    assert result['issues'] == [issue]
    issue['reader_evidence'] = '「旧桥断了，得走北渡。」「渡船不肯靠岸。」'
    run.output_text = json.dumps(raw)
    recovered = review_result(run, None, draft, None)['issues']
    assert recovered == [{**local, 'evidence_source':'independent_reading'}]
    run.context_package_json = json.dumps({'items': before})
    with pytest.raises(ValueError):
        review_result(run, None, draft, None)
