"""Prose and fact extraction share only the world conditions usable at this time."""
from copy import deepcopy
from dataclasses import asdict
import json
from types import SimpleNamespace

import pytest

from nw.cards import decide_card, save_card
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.story import StoryProvider
from nw.context.world_visibility import writer_inputs, writer_package, writer_world
from nw.models import Draft
from nw.novel_scene import _inputs, _run_sub5a_translation_plan
from nw.scene_messages import draft_messages
from nw.store import Store
from nw.story_extract import _compact_delta_context
from nw.story_state import adopt_story, state_at
from nw.task_models import canonical, content_sha256
from story_fixture import baseline, seed_book


PRIVATE = (
    '卷末桥毁', '河工调包', '主官知情', '原始船契副本', '未出场的人', '明年船厂撤资', '内河结冰',
    '港主是失踪皇子', '收买守卫', '安排火船', '准备冒名', '某年沉港', '藏在账本', '多年后验明',
)
PUBLIC = ('凭票过河', '运气可行水上', '三次评定', '失力后必须上岸', '潮位下降', '一文船费', '浅滩阻断航路')
DISCLOSED = '船工这才认出失了效的旧票'


def source():
    secret = {'truth': '河工调包'}
    opening = dict(world_outline='卷末桥毁', world_secrets=[secret], secret_knowledge={'chief': '主官知情'},
                   world_cards=[{'text': '原始船契副本'}], character_cards=[{'name': '未出场的人'}])
    plan = dict(world_reveals=[dict(stage='多年后验明', secret_id='S-1')])
    cards = [
        dict(card_id='book_outline', kind='plot', body=dict(title='船契', opening_design=opening,
             core_mystery_and_symbol={'hidden_truth': '藏在账本'})),
        dict(card_id='volume_1', kind='volume', body=dict(title='春汛', chapter_splits=[plan])),
        dict(card_id='port', kind='world', body=dict(title='港口', visibility='public',
             rule=PUBLIC[0], physics_and_power_engine=PUBLIC[1], advancement_paths=PUBLIC[2],
             limits=PUBLIC[3], cost=PUBLIC[5], public_crisis=PUBLIC[6], current_state='停航', history='某年沉港',
             world_autonomous_events=PUBLIC[4] + '\n【预定发展，尚未发生】明年船厂撤资',
             world_development=[{'time_id': 'T-03', 'result': '内河结冰'}],
             lore_exposition_seeds='港主是失踪皇子', opening_and_scene_world_anchors='港主是失踪皇子')),
        dict(card_id='world_villain_schemes', kind='world', body={'title': '旧案', 'structural_tension': '收买守卫'}),
        dict(card_id='world_independent_subplots', kind='world', body={'title': '暗线', 'rule': '安排火船'}),
        dict(card_id='old', kind='world', body={'title': '幕后', 'visibility': 'author_only', 'text': '准备冒名'}),
    ]
    scene = dict(chapter_index=1, title='试航', characters=['ren'], pov='ren', narrative_person='third_limited',
                 allowed_disclosure='只知停航', chapter_script=[dict(scene_header='港口', action_and_natural_turn=DISCLOSED)])
    return cards, scene


def test_raw_context_and_briefing_keep_authorized_conditions_only():
    cards, scene = source()
    project = dict(brief=None, holder='ren', settings=cards, facts=[{'claim': '渡口新发了船票'}],
                   fact_ledger={'lines': ['【第1章到期必兑】线索：当前读者已知「旧票作废」（到期揭示要点：藏在账本）', '船票定价一文']})
    before = deepcopy(project)
    context = asdict(StoryProvider().build(project, {'card_id': 's', 'body': scene}))
    assert project == before
    assert context == writer_package(context)
    for text in (canonical(context), compile_writer_briefing(context)):
        for token in PRIVATE:
            assert token not in text
        for token in (*PUBLIC, DISCLOSED, '旧票作废', '船票定价一文'):
            assert token in text
    assert '渡口新发了船票' in canonical(context)


@pytest.mark.parametrize('natural', [False, True])
def test_legacy_context_filtered_when_compiling_a_revision(natural):
    cards, scene = source()
    old = {'items': [
        {'source': 'scene:s', 'text': canonical(scene)},
        *[{'source': 'card:' + c['card_id'], 'text': json.dumps(c['body'], ensure_ascii=False)} for c in cards],
        {'source': 'fact-ledger', 'text': canonical({'lines': ['【第1章到期必兑】线索（到期揭示要点：藏在账本）']})},
    ]}
    before = deepcopy(old)
    frozen = {'package': old, 'manifest': {'context_sha256': content_sha256(old)},
              'messages': [{'role': 'system', 'content': '正文'}, {'role': 'user', 'content': canonical(old)}],
              'natural_briefing': natural}
    projected = writer_inputs(frozen, 100000)
    assert projected['manifest']['context_sha256'] == content_sha256(projected['package'])
    assert frozen['manifest']['context_sha256'] == content_sha256(before)
    assert writer_inputs(projected, 100000) is projected
    draft = Draft('d', 's', 1, '[FAKE] 港口停航了。', 'complete', 'r', 'now')
    messages, _ = draft_messages(old, 'revise', draft, {}, None, '', (), use_natural_briefing=natural)
    assert old == before
    for text in (messages[-1]['content'], compile_writer_briefing(old), projected['messages'][-1]['content']):
        for token in PRIVATE:
            assert token not in text
        assert DISCLOSED in text


def test_unknown_revision_format_needs_rebuilding_only_when_private_data_would_be_sent():
    frozen = {'manifest': {'purpose': 'revise'}, 'package': {'items': []},
              'messages': [{'role': 'user', 'content': '自定义修订请求（包括旧稿与审稿意见）'}]}
    assert writer_inputs(frozen, 100000) is frozen
    frozen['package']['items'].append({'source': 'card:world_port', 'text': canonical({
        'rule': '凭票过河', 'world_development': '明年船厂撤资'})})
    before = deepcopy(frozen)
    with pytest.raises(ValueError, match='重建修订请求'):
        writer_inputs(frozen, 100000)
    assert frozen == before
    frozen['manifest']['purpose'] = 'review'
    assert writer_inputs(frozen, 100000) is frozen


def test_old_translation_notes_only_reused_with_their_original_context(monkeypatch):
    monkeypatch.setattr('nw.substep_pipeline.should_use_substeps', lambda *args, **kwargs: True)
    frozen = {'manifest': {'context_sha256': 'public'}, 'package': {'items': []}}
    cached = {'writer_block': '明年船厂撤资'}
    steps = {'scene:s:select': {'input': {'manifest': {'context_sha256': 'old'}}},
             'scene:s:translate_plan': {'status': 'DONE', 'output': cached}}
    journal = SimpleNamespace(store=None, request={}, latest=steps.get)
    calls = SimpleNamespace(journal=journal, for_stage=lambda _: SimpleNamespace(
        provider=SimpleNamespace(name='fake'), config=None))

    def read_notes():
        return _run_sub5a_translation_plan(calls, 'scene:s:translate_plan', 's', frozen,
                                           lambda: pytest.fail('读取已完成记录无需额外调用模型'))

    assert read_notes() == ''
    cached.update(writer_block='渡口停航', context_sha256='public')
    assert read_notes() == '渡口停航'
    del cached['context_sha256']
    steps['scene:s:select']['input'] = frozen
    assert read_notes() == '渡口停航'


def test_opening_fact_remains_distinct_from_the_later_reveal():
    world = dict(opening_and_scene_world_anchors='江上只有一班渡船', lore_exposition_seeds='港主是失踪皇子',
                 rule='持票者可过河', world_autonomous_events='【预定发展，尚未发生】内河结冰')
    assert writer_world('port', world, opening=True) == {
        'rule': '持票者可过河', 'opening_and_scene_world_anchors': '江上只有一班渡船',
    }
    assert writer_world('port', world, opening=False) == {'rule': '持票者可过河'}


def test_world_snapshot_does_not_become_fact_extraction_evidence():
    cards, scene = source()
    facts = [{'entity_id': 'port', 'predicate': 'price', 'value': '旧船票两文'}]
    original = {'settings': cards + [dict(kind='scene', card_id='s', body=scene)], 'facts': facts}
    before = deepcopy(original)
    sent = _compact_delta_context(original, draft_text=DISCLOSED, chapter_index=1, chapter_title='试航', scene_card_id='s')
    assert original == before
    assert sent['facts'] == facts
    text = canonical(sent)
    for token in PRIVATE:
        assert token not in text
    for token in PUBLIC:
        assert token in text


def test_only_author_sees_the_world_plan_and_fact_ownership_is_unchanged(tmp_path):
    opening = dict(world_outline='隐情脉络', world_secrets=[dict(id='S-1', truth='桥墩藏银')],
                   secret_knowledge=[dict(character_id='lin', secret_id='S-1', knowledge='有人查银')],
                   world_cards=[{'id': 'port', 'text': '最早的港口卡'}],
                   character_cards=[{'id': 'lin', 'name': '旧姓名'}], character_relations=[])
    world = source()[0][2]['body']
    world['world_development'] = '内河结冰'
    volume = dict(title='春汛', goal='复航', turn='船契作废', visibility='public',
                  chapter_splits=[dict(chapter_index=2, mission='重办船票', secret_ids=['S-1'],
                                       world_reveals=[dict(secret_id='S-1', knowledge='第二章才查到')])])
    people = {'ren': '只知道桥坏了', 'lin': '亲历过水灾', 'READER': '船工并未离城', 'WORLD': '船工在北岸'}
    facts = [dict(entity_id='port', predicate='history', holder=holder, claim='fact', value=value,
                  story_order=0, disclosure_order=[0, 0, 0]) for holder, value in people.items()]
    with Store(tmp_path / 'projection', create=True, test_mode=True) as store:
        seed_book(store, 1)
        approvals = []
        for cid, kind, body in (
            ('book_outline', 'plot', dict(title='船契', conflict='过河', consequence='复航', visibility='public',
                                         opening_design=opening)),
            ('port', 'world', world),
            ('volume_1', 'volume', volume),
            ('office', 'world', dict(title='登记所', rule='仅船户可查', limits='本人在场', visibility='holders', holders=['lin'])),
        ):
            ref = save_card(store, dict(card_id=cid, kind=kind, origin='author', body=body), None)
            approvals.append({**asdict(ref), 'decision_id': decide_card(store, ref, 'approved', '已核对').id})
        adopt_story(store, baseline(card_refs=approvals, facts=facts), {})
        for holder, value in people.items():
            view = state_at(store, 'main', 0, 1, holder, (1, 1, 0))
            assert [(fact.holder, fact.value) for fact in view.facts] == [(holder, value)]
            cards = {card['card_id']: card['body'] for card in view.settings}
            assert ('office' in cards) == (holder == 'lin')
            assert 'opening_design' not in cards['book_outline']
            assert cards['volume_1']['chapter_splits'] == [dict(chapter_index=2, mission='重办船票')]
            assert cards['port']['world_autonomous_events'] == '潮位下降'
            for term in ('内河结冰', '港主是失踪皇子', '桥墩藏银', '第二章才查到', '最早的港口卡', '旧姓名'):
                assert term not in canonical(cards)
            assert all(term in canonical(cards['port']) for term in PUBLIC)
        author = state_at(store, 'main', 0, 1, 'AUTHOR', (1, 1, 0))
        full = {card['card_id']: card['body'] for card in author.settings}
        assert full['book_outline']['opening_design'] == opening
        assert full['port'] == world and full['volume_1'] == volume
        assert {fact.holder: fact.value for fact in author.facts} == people


@pytest.mark.parametrize('purpose', ['write', 'revise'])
@pytest.mark.parametrize('natural', [False, True])
@pytest.mark.parametrize('legacy', [False, True])
def test_retry_projects_only_the_new_attempt_and_keeps_feedback(tmp_path, purpose, natural, legacy):
    from nw.llm.base import GenResult
    from nw.novel_calls import JobCalls
    from nw.novel_store import Journal
    from test_novel_flow import Model, config, job, setup_story

    class Capture(Model):
        def generate(self, messages, **params):
            self.calls.append(messages)
            return GenResult('[FAKE] 渡船已经开走。', 'complete', {}, 'test', {})

    with Store(tmp_path / 'retry', create=True, test_mode=True) as store:
        scenes = setup_story(store, 1)
        journal = Journal(store, job(store, scenes))
        provider = Capture()
        calls = JobCalls(journal, provider, config(store), retry_failed=True)
        frozen = _inputs(calls, scenes[0], ())
        package = frozen['package']
        body = {'title': '港口', 'rule': '凭票过河'}
        if legacy:
            body['world_development'] = '明年船厂撤资'
        package['items'].append({'source': 'card:port', 'reason': '本场确认世界设定', 'text': canonical(body)})
        frozen['manifest'].update(purpose=purpose, context_sha256=content_sha256(package))
        prompt = '保留冻结的系统提示'
        feedback = '末段的渡船必须留在原处。'
        draft = Draft('d', scenes[0], 1, '[FAKE] 岸上还有船。\n\n旧票没有作废。', 'complete', 'r', 'now')
        review = {'notes': feedback, 'core_changes': [], 'recommendation': 'revise'}
        if purpose == 'revise':
            frozen.pop('natural_briefing', None)
            if natural:
                messages, _ = draft_messages(package, purpose, draft, review, None, '', (), use_natural_briefing=True)
                content = messages[-1]['content']
                if legacy:
                    content = content.replace('## 三、待修订旧稿', '明年船厂撤资\n\n## 三、待修订旧稿')
            else:
                content = canonical({'context': package, 'draft': asdict(draft), 'review': review})
        else:
            frozen['natural_briefing'] = natural
            content = compile_writer_briefing(package) if natural else canonical(package)
            if legacy and natural:
                content += '\n明年船厂撤资'
        frozen['messages'] = [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': content}]
        if purpose == 'write':
            frozen['messages'].extend([{'role': 'assistant', 'content': '{"kb_query":"节奏"}'},
                                       {'role': 'user', 'content': '上次已查到的节奏资料'}])
        key = f'scene:{scenes[0]}:{purpose}'
        journal.reserve(key, frozen)
        journal.result(key, 'FAILED', {'reason': 'timeout', 'run_id': 'old-run'})
        first = journal.latest(key)
        calls.run(key, scenes[0], lambda: pytest.fail('不得从当前资料重做旧请求'))
        attempt = journal.latest(key)
        assert attempt['attempt'] == 2 and attempt['status'] == 'DONE'
        old_row = store.connection.execute(
            'SELECT input_json FROM novel_steps WHERE job_id=? AND step_key=? AND attempt=1',
            (journal.id, key)).fetchone()
        assert json.loads(old_row[0]) == first['input']
        new = attempt['input']
        assert (new != first['input']) == legacy
        assert new['manifest']['context_sha256'] == content_sha256(new['package'])
        assert new['messages'] == provider.calls[0]
        assert new['messages'][0] == first['input']['messages'][0]
        assert new['messages'][2:] == first['input']['messages'][2:]
        assert '明年船厂撤资' not in canonical(new)
        assert '凭票过河' in canonical(new['package'])
        if purpose == 'revise':
            revised = new['messages'][1]['content']
            if natural:
                assert revised.partition('\n\n## 二、')[0] == content.partition('\n\n## 二、')[0]
                assert revised.partition('## 三、待修订旧稿')[2] == content.partition('## 三、待修订旧稿')[2]
                assert feedback in revised and '旧票没有作废。' in revised
            else:
                assert json.loads(revised)['draft'] == asdict(draft)
                assert json.loads(revised)['review'] == review
