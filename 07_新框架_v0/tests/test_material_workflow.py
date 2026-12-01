from hashlib import sha256
import json

import pytest

from nw.acceptance import accept_batch
from nw.chapter_state import chapter_state
from nw.context.story import StoryScope, build_story_context, scene_scope
from nw.experiments.ab import Experiment
from nw.materials.catalog import build_catalog, list_catalog
from nw.materials.reviews import Review, _REVIEWS
from nw.materials.unit_catalog import index_units
from nw.novel_flow import JobRequest, resume_job, start_job
from nw.store import Store
from nw.story_state import adopt_story, current_head
from nw.task_models import Budget
from story_fixture import baseline, draft_for, proposal
from test_material_catalog import _manifest
from test_novel_flow import Model, author, config
from test_selection import method


def anchor_pin(tmp_path, monkeypatch):
    root = tmp_path / 'source'
    data = '| M1.1 | 道具_完整 | 道具处于完整状态 | 道具未被损坏 | 物质 |\n'.encode()
    mf = _manifest(root, tmp_path, [('anchor.txt', 'anchors', data)])
    build_catalog(tmp_path, root, mf)
    index_units(tmp_path, None)
    row = list_catalog(tmp_path, None, 'M1.1')['fragments'][0]
    source = list_catalog(tmp_path, None, None)['sources'][0]
    ident = row['fragment_id']
    monkeypatch.setitem(_REVIEWS, ident, Review(source['file_sha256'], row['sha256'], 'anchor',
                         '物件的完整状态', '仅本场可见的未损物件', '本场物件与观察动作'))
    from fake_binding_reviews import install_review_fixtures
    install_review_fixtures(tmp_path)
    return {'id': ident, 'file_sha256': source['file_sha256'], 'sha256': row['sha256'],
            'disposition': 'required', 'reason': '首场检验封条原样'}


class MaterialModel(Model):
    def __init__(self, *, failure=''):
        super().__init__()
        self.failure = failure

    def generate(self, messages, **params):
        result = super().generate(messages, **params)
        prompt, payload = messages[0]['content'], json.loads(messages[1]['content'])
        if 'candidate_cards' in prompt:
            parsed = json.loads(result.text)
            if payload['scope'] != 'book':
                ident = payload['materials'][0]['source']['id']
                for item in parsed['candidate_cards']:
                    item['material_bindings'] = {'scene': {ident: {
                        'function': '检查封条', 'parameter': '完好', 'observable': '入井时看到封条边角完整',
                        'check': '观察在接触前发生', 'observer': 'yan',
                        'object': '封条', 'beat': '入井', 'timing': '接触前', 'condition': '未损坏'}}}
                    if self.failure == 'defer-all':
                        item['material_bindings']['scene'][ident] = {'disposition': 'deferred', 'reason': '以后再写'}
            result.text = json.dumps(parsed, ensure_ascii=False)
        elif '{"recommendation"' in prompt:
            parsed = json.loads(result.text)
            target = payload['draft']
            text = target['text']
            contract = payload['material_review']
            start = text.index('沈')
            end = start + 2 if self.failure == 'keyword' else len(text)
            if self.failure == 'old-draft':
                contract['draft']['version'] -= 1
            parsed['material_checks'] = [
                {'id': check['id'], 'status': 'failed' if self.failure == 'failed' else 'pass',
                 'reason': '进门时先看边角，再伸手检查', 'evidence': [{
                     **contract['draft'], 'start': start, 'end': end,
                     'quote': text[start:end] if self.failure != 'quote' else '错误引用'}]}
                for check in contract['checks']]
            for row,check in zip(parsed['material_checks'],contract['checks']):
                if check.get('source_contract'):
                    row['source_checks']=[{'id':field['id'],'status':'pass','reason':'[FAKE] 原义要求在当前实际段落中得到执行',
                        'evidence':row['evidence']} for field in check['source_contract'].get('obligations',[])]
            result.text = json.dumps(parsed, ensure_ascii=False)
        elif '只输出正文' in prompt and '修订' not in prompt:
            assert any(item['source'].startswith('material:') for item in payload['items'])
            result.text = '[FAKE] 沈砚借灯先看封条，四角齐全。他这才伸手。'
        return result


def choose(step, data):
    return {'action': 'approve', 'root': data['candidates'][0]['root']['card_id'], 'reason': '核对资料与场景'}


def design(store, pin, provider):
    from fake_binding_reviews import install_review_fixtures
    install_review_fixtures(store.directory.parent)
    ident = start_job(store, JobRequest('design', budget=Budget(32, 45000, 2000), materials=[pin])).id
    first=resume_job(store, ident, provider, config(store))
    assert first.step == 'plan:book:confirm',first.reason
    second = resume_job(store, ident, provider, config(store), choose)
    assert second.step == 'plan:chapter:confirm', second.reason
    result = resume_job(store, ident, provider, config(store), choose)
    assert result.status == 'DONE', result.reason
    return result.outputs['application']['chapters'][0]['scenes'][0]['scene_id']


def test_saved_chapter_card_and_review_survive_desktop_reopen(tmp_path):
    from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    waiting = book.start(chapter_count=1)
    chapter = book.cards()['chapter_1']
    reviewed = user_json(model.calls[6])['draft']
    book.reopen()
    assert book.progress()['job']['id'] == waiting['job']['id']
    assert book.cards()['chapter_1'] == chapter
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
    with book.open() as store:
        assert store.accepted(reviewed['scene_id']).draft_id == reviewed['id']


def test_accepted_identity_fact_can_be_traced_to_its_exact_line_after_reopen(tmp_path):
    from nw.story_delta import read_delta
    from nw.story_state import revision_state
    from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations

    quote = '两页交接册都盖了老乔的印'
    text = '[FAKE] ' + quote + '。'
    op = {'quote': quote, 'entity_id': 'qiao', 'predicate': 'identity', 'holder': 'ren', 'new_value': '接班船户'}
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies(text=text, extract=draft_operations(op))))
    book.start(chapter_count=1)
    book.decide(FINAL_GATE, 'accept')
    book.reopen()
    with book.open() as store:
        [slot] = revision_state(store, current_head(store))['slots'].values()
        delta = read_delta(store, slot['delta_id'])
        [proof] = delta.operations[0]['evidence']
        draft = store.get('draft', proof['draft_id'])
        assert draft.id == slot['draft_id']
        assert draft.text[proof['start']:proof['end']] == quote


@pytest.mark.parametrize(('key', 'category', 'method'), [
    ('词汇控制', 'dialogue', '按人物语气决定是否用短句。'),
    ('道具表现', 'action', '由碰不到的机关表现道具的使用边界。'),
    ('配角披露', 'dialogue', '让配角只交代亲历过的部分。'),
    ('两难选择', 'emotion', '让人物在两个都要付代价的办法之间停顿。'),
    ('支线反转', 'pacing', '在动作末尾留下一次可以复查的反转。'),
    ('身体信号', 'action', '用手背的紧绷取代直接说紧张。'),
    ('伏笔显露', 'description', '先写目光看到的新物件。'),
    ('场面转换', 'description', '用相邻两处共有的物件衔接空间。'),
    ('冲突升级', 'pacing', '让对话之间的短停顿放大压力。'),
    ('对白接力', 'dialogue', '允许对方只回答真正听见的问题。'),
    ('认知挑战', 'emotion', '先留住被事实冲撞后迟疑的反应。'),
    ('勘察环境', 'description', '依视线顺序交代走廊能看清多少。'),
    ('双方协作', 'action', '用接过同一个物件推进人物间的协作。'),
    ('记忆触发', 'emotion', '由熟悉的声音触发人物原有的担心。'),
    ('制作结果', 'action', '通过试用让读者看清修补的结果。'),
    ('选择代价', 'pacing', '把节奏加快放在真正付出代价的一刻。'),
])
def test_writer_can_lookup_a_specific_prose_method_without_receipts(tmp_path, key, category, method):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials

    lookup = json.dumps({'kb_query': key, 'category': category}, ensure_ascii=False)
    model = RecordingModel(book_replies() + [lookup] + chapter_replies())
    book = DesktopBook(tmp_path, model)
    current = material_row('craft', 'expression', key, method)
    unrelated = material_row('internal', 'usage_process', key, '要求逐项反馈状态、用途及完成人。')
    seed_materials(book.studio.workspace, current, unrelated)
    book.start(chapter_count=1)
    query_reply = model.calls[6][-1]['content']
    assert key in query_reply and method in query_reply
    assert unrelated['meaning'] not in query_reply


@pytest.mark.parametrize('defect', ['draft', 'hash', 'start', 'end'])
def test_invalid_extracted_evidence_cannot_reach_the_acceptance_gate(tmp_path, defect):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, draft_operations

    draft = '[FAKE] 小任从门旁找到了封箱用的钥匙。'
    good = draft_operations({'quote': '找到了封箱用的钥匙', 'entity_id': 'box', 'predicate': 'key', 'new_value': '已找到'})

    def invalid(messages):
        result = good(messages)
        proof = result['operations'][0]['evidence'][0]
        key, value = {'draft': ('draft_id', 'wrong'), 'hash': ('text_sha256', '0' * 64),
                      'start': ('start', -1), 'end': ('end', len(draft) + 1)}[defect]
        proof[key] = value
        return result

    model = RecordingModel(book_replies() + chapter_replies(text=draft, extract=invalid))
    book = DesktopBook(tmp_path, model)
    book.create(chapter_count=1)
    book.confirm_card()
    page = book.choose_direction()
    assert page['status'] == 'BLOCKED', page.get('reason')
    assert page['job']['step'].endswith(':delta:extract')
    assert not page['gates']
    with book.open() as store:
        assert not store.list('accepted')
        row = store.connection.execute("SELECT validation,reason FROM task_calls WHERE kind='state_extract'").fetchone()
        assert tuple(row) == ('INVALID', 'INVALID_STRUCTURED_OUTPUT')


def test_pending_review_gate_requires_its_exact_version_token(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    progress = book.start(chapter_count=1)
    gate, = progress['gates']
    with pytest.raises(ValueError, match='确认节点已变化'):
        book.app.decide(book.ident, gate['id'], {'token': 'stale', 'action': 'accept', 'reason': '核对版本'})
    with book.open() as store:
        assert not store.list('accepted')


def test_reviewed_source_requires_exact_version_and_explicit_scope(tmp_path, monkeypatch):
    pin = anchor_pin(tmp_path, monkeypatch)
    with Store(tmp_path / 'demo', create=True, test_mode=True) as store:
        store.init_project('暗井')
        store.add_brief('追查封条')
        adopt_story(store, baseline(), {})
        budget = Budget(3, 45000, 2000)
        with pytest.raises(ValueError, match='STALE_MATERIAL'):
            start_job(store, JobRequest('design', budget=budget, materials=[{**pin, 'sha256': '0' * 64}]))
        monkeypatch.delitem(_REVIEWS, pin['id'])
        with pytest.raises(ValueError, match='MATERIAL_UNQUALIFIED'):
            start_job(store, JobRequest('design', budget=budget, materials=[pin]))
        result = start_job(store, JobRequest('design', budget=budget,
                                            materials=[{**pin, 'disposition': 'deferred'}]))
        assert result.id


def test_independent_review_reads_the_same_frozen_material_and_exact_draft_as_writer(tmp_path):
    from six_step_fixture import DRAFT, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1, constraints='维持已经确定的平台位置。')
    written = work_items(user_json(model.calls[5]))
    reviewed = user_json(model.calls[6])
    assert reviewed['draft']['text'] == DRAFT
    assert work_items(reviewed)['project_card_reference'] == written['project_card_reference']
    assert work_items(reviewed)['scene:scene_ch1_1'] == written['scene:scene_ch1_1']


def test_required_chapter_content_stops_at_its_own_step(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies

    model = RecordingModel(book_replies(chapter={'title': '缺实际章节情节'}))
    book = DesktopBook(tmp_path, model)
    book.create(chapter_count=1)
    book.confirm_card()
    result = book.choose_direction()
    assert result['status'] == 'BLOCKED'
    assert result['job']['step'] == 'sixstep:chapter_card:1'
    assert '章节' in result['reason'] or '本章' in result['reason']
    assert len(model.calls) == 5


def test_retry_keeps_approved_chapter_and_uses_only_the_current_manuscript(tmp_path):
    from nw.llm.base import GenResult
    from six_step_fixture import FINAL_GATE, REVIEW, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    replies = book_replies() + chapter_replies()
    replies.insert(6, GenResult('', 'error', {}, None, {'error': 'test timeout'}))
    model = RecordingModel(replies)
    book = DesktopBook(tmp_path, model)
    book.create(chapter_count=1)
    book.confirm_card()
    assert book.choose_direction()['status'] == 'BLOCKED'
    chapter = book.cards()['chapter_1']
    book.reopen()
    book.app.run(book.ident, {}, retry=True)
    assert book.progress()['job']['step'] == FINAL_GATE
    assert book.cards()['chapter_1'] == chapter
    assert user_json(model.calls[6])['draft'] == user_json(model.calls[7])['draft']
    assert model.calls[6] == model.calls[7]


def test_first_scene_receives_the_confirmed_character_and_its_public_trait(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items

    model = RecordingModel(book_replies() + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1)
    writer = work_items(user_json(model.calls[5]))
    assert book.cards()['ren']['body']['text'] in writer['card:ren']
    assert '开口前捋一下绳头' in writer['card:qiao']
    assert '远湾口令' not in writer['card:qiao']

