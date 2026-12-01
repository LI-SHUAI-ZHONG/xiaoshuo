"""Scope material checks use complete chapter versions and gate atomic acceptance."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from nw.llm.base import GenResult
from nw.materials.adjudication import build_adjudications
from nw.materials.catalog import build_catalog, list_catalog
from nw.materials import library_adjudication
from nw.materials.route_catalog import route
from nw.materials.unit_catalog import index_units
from nw.novel_flow import JobRequest, resume_job, start_job
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from story_fixture import baseline
from test_material_catalog import _manifest
from test_material_workflow import choose
from test_novel_flow import Model, author, config


def source_pin(tmp_path, monkeypatch, kind='chapter', *, scene_length=False):
    text = ('### 91.1_整章场景检查\n【定义】每章包含两个目标清楚的场景。\n'
            '【指令】全章必须从进入调查推进到取得证据。\n'
            '【判定标准】整章有两个场景，各场目标与章末后果相连。\n')
    if kind != 'chapter':
        target = '不同章节' if kind == 'cross_chapter' else '全书各章'
        text = f'### 91.1_范围语言检查\n【定义】叙述保持贴近人物的语言。\n【指令】{target}必须保持贴近观察者。\n【判定标准】对照{target}的句式与叙述距离。\n'
    if scene_length:
        text = ('### 91.1_整章场景检查\n【定义】第三场长于前两场。\n'
                '【指令】第三场须分别大于第一、二场篇幅的1.2倍。\n'
                '【判定标准】用同一口径统计前三场字数。\n')
    data = text.encode()
    monkeypatch.setitem(library_adjudication._PINNED, 'library', sha256(data).hexdigest())
    mf = _manifest(tmp_path / 'sources', tmp_path, [('library.txt', 'library', data)])
    build_catalog(tmp_path, tmp_path / 'sources', mf)
    index_units(tmp_path, None)
    key = '91.1_整章场景检查' if kind == 'chapter' else '91.1_范围语言检查'
    root = list_catalog(tmp_path, None, key)['fragments'][0]
    if scene_length:
        monkeypatch.setitem(library_adjudication._SCOPED_LIBRARY_CHECKS, (key, root['sha256']),
                            {'kind': 'chapter', 'scene_indices': [1, 2, 3], 'metric': 'third_scene_length'})
    build_adjudications(tmp_path)
    from fake_binding_reviews import install_review_fixtures
    install_review_fixtures(tmp_path)
    result = route(tmp_path, root['fragment_id'])
    assert result['profile'] == 'scope_review'
    return {**{key: result['source'][key] for key in ('id', 'sha256', 'file_sha256')},
            'disposition': 'required', 'reason': '检查真实整章而不是单场'}


def test_explicit_chapter_statistics_and_original_checklist_require_full_chapters(tmp_path, monkeypatch):
    from nw.materials.work_catalog import SourceDesk

    text = ('### 157.1_对话字数占比上限\n【定义】每章对话字数占总字数的比例上限。\n'
            '【调用条件】每章写作完成后统计。\n【指令】单章对话字数占比 ≤ 45%\n\n'
            '## 板块162 审美与板块的映射关系\n\n'
            '**162.2 审美检查清单**\n\n每章编辑模式检查：\n\n'
            '- [ ] 场景是否有空间结构和光线来源？\n- [ ] 关键动作是否有蓄力和结果？\n')
    data = text.encode('utf-8')
    monkeypatch.setitem(library_adjudication._PINNED, 'library', sha256(data).hexdigest())
    root = tmp_path / 'sources'
    build_catalog(tmp_path, root, _manifest(root, tmp_path, [('library.txt', 'library', data)]))
    index_units(tmp_path, None)
    build_adjudications(tmp_path)
    desk = SourceDesk(tmp_path)
    for key in ('157.1_对话字数占比上限', '162.2_审美检查清单'):
        ident, = [row['id'] for row in desk.rows if row['key'] == key]
        review = route(tmp_path, ident)['adjudication']
        assert review['profile'] == 'scope_review' and review['state'] == 'design_ready'
        assert review['contract']['evidence_scope'] == {'kind': 'chapter', 'complete_chapters_required': True,
                                                         'author_scope_required': True}
    checks = [row for row in review['contract']['obligations'] if row['kind'] == 'check']
    assert [row['text'] for row in checks] == ['场景是否有空间结构和光线来源？', '关键动作是否有蓄力和结果？']


class ScopeModel(Model):
    def __init__(self, failure='', kind='chapter', *, third_scene_chars=None):
        super().__init__()
        self.failure = failure
        self.kind = kind
        self.third_scene_chars = third_scene_chars
        self.written = 0

    def generate(self, messages, **params):
        prompt, data = messages[0]['content'], json.loads(messages[-1]['content'])
        if 'material_scope_review' in data:
            self.calls.append(messages)
            contract = data['material_scope_review']
            if self.third_scene_chars is None:
                assert len(contract['drafts']) == 2
            else:
                assert [entry['scene_index'] for entry in contract['drafts']] == [1, 2, 3]
                assert contract['checks'][0]['stage_metrics'] == {
                    'scene_character_counts': [15, 20, self.third_scene_chars]}
            spans = [{**entry['ref'], 'start': 7, 'end': len(entry['text']), 'quote': entry['text'][7:]}
                     for entry in contract['drafts']]
            if self.failure == 'one_chapter':
                spans = spans[:1]
            checks = []
            for check in contract['checks']:
                fields = [{'id': field['id'], 'status': 'pass', 'reason': '两场各有明确目标，并以行动取得印记证据',
                           'evidence': spans} for field in check['source_contract']['obligations']]
                if self.failure == 'omit':
                    fields.pop()
                if self.failure == 'old_hash':
                    fields[0]['evidence'] = [{**spans[0], 'sha256': 'a' * 64}]
                checks.append({'id': check['id'], 'status': 'failed' if self.failure == 'failed' else 'pass',
                               'reason': '比较两场目标和章末证据，因果顺序与原检查一致',
                               'evidence': spans, 'source_checks': fields})
            return GenResult(json.dumps({'recommendation': 'pass', 'notes': '逐稿检查整章',
                                         'material_checks': checks}, ensure_ascii=False), 'complete', {}, 'fake', {})
        if 'candidate_cards' in prompt:
            output = super().generate(messages, **params)
            raw = json.loads(output.text)
            if data['scope'] != 'book':
                row = data['materials'][0]
                ident = row['source']['id']
                fields = row['review']['contract']['obligations']
                for candidate in raw['candidate_cards']:
                    other = deepcopy(next(member for member in candidate['members'] if member['kind'] == 'scene'))
                    other['key'] = 'scene2'
                    other['body']['title'] = '辨认旧印'
                    candidate['members'].append(other)
                    if self.kind == 'chapter':
                        candidate['chapters'][0]['scenes'].append({'index': 2, 'card': 'scene2', 'story_order': 2})
                    else:
                        candidate['members'].extend([
                            {'key': 'ch2', 'kind': 'chapter', 'body': {'title': '确认旧印', 'goal': '查证', 'consequence': '得到线索'}},
                            {'key': 'vol', 'kind': 'volume', 'body': {'title': '查井', 'goal': '求证', 'turn': '获得线索'}}])
                        candidate['chapters'].append({'index': 2, 'card': 'ch2', 'scenes': [
                            {'index': 1, 'card': 'scene2', 'story_order': 2}]})
                    scope = {'kind': self.kind, 'chapters': [1] if self.kind == 'chapter' else [1, 2]}
                    if self.kind == 'book':
                        scope['expected_chapters'] = 2
                    candidate['material_bindings'] = {
                        'scene': {ident: {'disposition': 'deferred', 'reason': '整章完成后统一核验'}},
                        'scene2': {ident: {
                            'function': '核验整章两场的因果', 'parameter': '进入调查与取得证据',
                            'observable': '两场行动推进到辨认旧印', 'check': '两个目标对应章末后果',
                            'review_scope': scope,
                            'source_scope': {field['id']: {'disposition': 'required', 'reason': '整章核查该原判据'}
                                             for field in fields}}}}
                    if self.third_scene_chars is not None:
                        bindings = candidate['material_bindings']
                        bindings['scene3'] = bindings['scene2']
                        for index in (3, 4):
                            extra = deepcopy(other)
                            extra['key'] = f'scene{index}'
                            extra['body']['title'] = f'旧印查证第{index}场'
                            candidate['members'].append(extra)
                            candidate['chapters'][0]['scenes'].append({
                                'index': index, 'card': extra['key'], 'story_order': index})
                        for key in ('scene2', 'scene4'):
                            bindings[key] = {ident: {'disposition': 'deferred', 'reason': '指定第三场核验前三场的篇幅'}}
            output.text = json.dumps(raw, ensure_ascii=False)
            return output
        if '{"operations"' in prompt:
            self.calls.append(messages)
            return GenResult('{"operations":[]}', 'complete', {}, 'fake', {})
        if '只输出正文' in prompt:
            self.calls.append(messages)
            assert all('scope_review' not in item['text'] for item in data['items'])
            if self.third_scene_chars is not None:
                count = (15, 20, self.third_scene_chars)[self.written]
                self.written += 1
                return GenResult('[FAKE] ' + '沈' * (count - 6), 'complete', {}, 'fake', {})
            return GenResult('[FAKE] 沈砚举灯查看井壁的旧印，封条的痕迹在光下显出。他记下证据继续调查。',
                             'complete', {}, 'fake', {})
        return super().generate(messages, **params)


def designed_story(tmp_path, pin, provider):
    store = Store(tmp_path / 'test_scope', create=True, test_mode=True)
    store.init_project('隔离范围审稿')
    store.add_brief('两场完成暗井调查')
    adopt_story(store, baseline(), {})
    detail = 'chapter' if provider.kind == 'chapter' else 'volume'
    job = start_job(store, JobRequest('design', budget=Budget(32, 90000, 4000), materials=[pin], design_scope=detail)).id
    assert resume_job(store, job, provider, config(store)).step == 'plan:book:confirm'
    proposed = resume_job(store, job, provider, config(store), choose)
    assert proposed.step == f'plan:{detail}:confirm', proposed.reason
    result = resume_job(store, job, provider, config(store), choose)
    assert result.status == 'DONE', result.reason
    scenes = [row['scene_id'] for chapter in result.outputs['application']['chapters'] for row in chapter['scenes']]
    return store, scenes


@pytest.mark.parametrize('finish_reason', ['truncated', 'refused', 'error'])
def test_second_scene_model_failure_prevents_partial_chapter_acceptance(tmp_path, finish_reason):
    from six_step_fixture import CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies

    split = {**CHAPTER, 'scene_splits': ['在岸边问清收条。', '到值班室核对签名。']}
    reply = GenResult('', finish_reason, {}, None, {})
    model = RecordingModel(book_replies(chapter=split) + chapter_replies() + [reply])
    book = DesktopBook(tmp_path, model)
    book.create(chapter_count=1)
    book.confirm_card()
    result = book.choose_direction()

    assert result['status'] == 'BLOCKED' and not result['gates']
    with book.open() as store:
        assert len(store.list('scene')) == 2
        assert not store.list('accepted')


def test_each_scene_review_receives_its_exact_draft_before_chapter_confirmation(tmp_path):
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    split = {**CHAPTER, 'scene_splits': ['在岸边问清收条。', '到值班室核对签名。']}
    first = '[FAKE] 小任借到了收条。'
    last = '[FAKE] 她辨认过签字，这才把收条还回去。'
    replies = book_replies(chapter=split) + chapter_replies(text=first) + chapter_replies(text=last)
    book = DesktopBook(tmp_path, RecordingModel(replies))
    result = book.start(chapter_count=1)
    assert [user_json(book.model.calls[index])['draft']['text'] for index in (6, 10)] == [first, last]
    assert result['job']['step'] == FINAL_GATE
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
    with book.open() as store:
        assert len(store.list('accepted')) == 2


def test_sensory_guidance_is_optional_reading_in_the_request_for_that_scene(tmp_path):
    from six_step_fixture import CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials

    term = '听见钥匙落地'
    chapter = {**CHAPTER, 'title': term, 'text': '小任听见钥匙落地，然后停下手。'}
    first = material_row('sense', 'anchor', term, '听觉只保留撞击声和与视角的距离。')
    model = RecordingModel(book_replies(chapter=chapter) + chapter_replies())
    book = DesktopBook(tmp_path, model)
    seed_materials(book.studio.workspace, first)
    book.start(chapter_count=1)
    assert first['meaning'] in model.calls[5][-1]['content']
    assert first['meaning'] not in model.calls[1][-1]['content']


def test_a_passing_scene_does_not_mark_unwritten_second_scene_accepted(tmp_path):
    from six_step_fixture import CHAPTER, DesktopBook, RecordingModel, book_replies, chapter_replies

    split = {**CHAPTER, 'scene_splits': ['先对照收条。', '转去查值班记录。']}
    replies = book_replies(chapter=split) + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies + [GenResult('', 'truncated', {}, None, {})]))
    book.create(chapter_count=1)
    book.confirm_card()
    assert book.choose_direction()['status'] == 'BLOCKED'
    with pytest.raises(ValueError, match='场景通过审稿'):
        book.app.finish(book.ident)


@pytest.mark.parametrize('second_choice', ['accept', 'reject'])
def test_full_book_finish_requires_acceptance_of_every_planned_chapter(tmp_path, second_choice):
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies

    replies = book_replies() + chapter_replies() + [{**CHAPTER, 'title': '再验一次印'}] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=2)
    assert book.decide(FINAL_GATE, 'accept')['job']['step'] == FINAL_GATE
    book.decide(FINAL_GATE, second_choice)

    if second_choice == 'accept':
        assert book.app.finish(book.ident)['status'] == 'DONE'
    else:
        with pytest.raises(ValueError, match='场景通过审稿'):
            book.app.finish(book.ident)


def test_acceptance_rechecks_the_independent_fact_review_record(tmp_path):
    from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.start(chapter_count=1)
    with book.open() as store, store.connection:
        store.connection.execute("UPDATE task_calls SET result_json=? WHERE kind='fact_review'", (
            json.dumps({'findings': [{'code': 'changed'}]}, ensure_ascii=False),
        ))
    page = book.decide(FINAL_GATE, 'accept')
    assert page['status'] == 'BLOCKED', page.get('reason')
    with book.open() as store:
        assert not store.list('accepted')


@pytest.mark.parametrize(('text', 'valid'), [('[FAKE] 甲' * 25, False), ('[FAKE] 甲' * 30, True)])
def test_finish_uses_written_and_accepted_text_for_explicit_word_target(tmp_path, text, valid):
    from nw.length_plan import count_words
    from nw.studio.production_length import verify_finish_length

    actual = count_words(text)
    expected = count_words('[FAKE] 甲' * 30)
    summary = {'accepted_words': actual, 'minimum_words': expected, 'effective_target_words': expected,
               'chapters': []}
    if valid:
        verify_finish_length(summary)
    else:
        with pytest.raises(ValueError, match='全书篇幅未达标'):
            verify_finish_length(summary)


@pytest.mark.parametrize('title,bad,good', [
    ('连续节奏检查', [[1, 3], [1, 2, 4], [1, 2, 3, 4]], [2, 3, 4]),
    ('重章间隔', [[1, 3, 4]], [1, 2, 3, 4]),
    ('情绪承接', [[1, 4], [2, 3, 4]], [3, 4]),
])
def test_source_scope_window_must_match_required_contiguous_chapters(title, bad, good):
    from nw.materials.binding import _validate_review_scope

    scope, = [scope for (key, _), scope in library_adjudication._SCOPED_LIBRARY_CHECKS.items()
              if key.endswith('#' + title)]
    row = {'review': {'contract': {'evidence_scope': scope}}}
    candidate = {'chapters': [{'index': 4, 'scenes': [{'card': 's'}]}]}
    for chapters in bad:
        with pytest.raises(ValueError, match='MATERIAL_DESIGN'):
            _validate_review_scope({'kind': 'cross_chapter', 'chapters': chapters}, row, candidate, 's')
    _validate_review_scope({'kind': 'cross_chapter', 'chapters': good}, row, candidate, 's')


def test_chapter_emotion_uses_previous_last_and_next_first_sentence():
    from nw.materials.scoped import _covers_scope

    check = {'binding': {'review_scope': {'chapters': [3, 4]}},
             'source_contract': {'evidence_scope': {'chapter_boundary_sentences': True}}}
    text = '  她终于把手收回袖中。闭上眼睛却不见天光。 \n'
    visible = {ident: {'ref': {'id': ident}, 'chapter_index': chapter, 'scene_index': index, 'text': text}
               for ident, chapter, index in [('a', 3, 1), ('b', 3, 2), ('c', 4, 1), ('d', 4, 2)]}
    early = {'id': 'c', 'start': 2, 'end': 12, 'quote': text[2:12]}
    late = {'id': 'b', 'start': 12, 'end': len(text.rstrip()), 'quote': text[12:].rstrip()}
    assert _covers_scope([late, early], visible, check)
    assert not _covers_scope([{**late, 'id': 'a'}, early], visible, check)
    assert not _covers_scope([late, {**early, 'start': 3}], visible, check)
