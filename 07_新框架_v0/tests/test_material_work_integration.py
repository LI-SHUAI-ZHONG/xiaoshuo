import json

import pytest

from nw.llm.base import GenResult
from nw.materials.phase_routes import phase_order
from nw.novel_flow import JobRequest,start_job,resume_job
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from story_fixture import baseline
from test_material_adjudication import AdjudicatedModel
from test_material_stage_integration import pins_for
from test_material_workflow import choose
from test_novel_flow import config,author
from fake_material_work import study_output,apply_work


class Worker(AdjudicatedModel):
    def __init__(self,*,missing=False,failed=False):
        super().__init__();self.missing=missing;self.failed=failed

    def generate(self,messages,**params):
        payload=json.loads(messages[-1]['content']);prompt=messages[0]['content']
        if '[MATERIAL_STEP]' in prompt:
            result=super().generate(messages,**params)
            if self.missing and payload['stage']=='character_design':
                output=json.loads(result.text);output['products'].pop('_uses')
                result.text=json.dumps(output,ensure_ascii=False)
            return result
        if '[MATERIAL_WORK]' in prompt:
            self.calls.append(messages)
            return GenResult(json.dumps(study_output(payload),ensure_ascii=False),'complete',{},'test',{})
        result=super().generate(messages,**params)
        if 'candidate_cards' in prompt and payload.get('material_work') and not self.missing:
            output=json.loads(result.text)
            output['candidate_cards']=[apply_work(row,payload['material_work']) for row in output['candidate_cards']]
            result.text=json.dumps(output,ensure_ascii=False)
        elif 'candidate_cards' in prompt and self.missing:
            output=json.loads(result.text)
            for row in output['candidate_cards']:row.pop('material_work',None)
            result.text=json.dumps(output,ensure_ascii=False)
        if '{"recommendation"' in prompt and self.failed:
            output=json.loads(result.text)
            for row in output['material_checks']:
                if row['id'].startswith('work:'):row['status']='failed';row['reason']='实际正文没有方法要求的应对过程'
            result.text=json.dumps(output,ensure_ascii=False)
        return result


def setup(store):
    store.init_project('资料干活');store.add_brief('调查封条');adopt_story(store,baseline(),{})


def design(store,provider,pin):
    job=start_job(store,JobRequest('design',materials=[pin],budget=Budget(32,90000,5000))).id
    assert resume_job(store,job,provider,config(store)).step=='plan:book:confirm'
    assert resume_job(store,job,provider,config(store),choose).step=='plan:chapter:confirm'
    result=resume_job(store,job,provider,config(store),choose)
    assert result.status=='DONE',result.reason
    return result.outputs['application']['chapters'][0]['scenes'][0]['scene_id']


def _stage_calls(scope):
    stages = phase_order(scope)
    stages.insert(stages.index('character_design'), 'casting_editor')
    return stages


def _step(row):
    if row['kind'] == 'plan':
        return 'plan'
    messages = json.loads(row['messages_json'])
    if '[CASTING_EDITOR]' in messages[0]['content']:
        return 'casting_editor'
    return json.loads(messages[-1]['content'])['stage']


def test_six_step_job_keeps_ordered_artifacts_and_review_after_restart(tmp_path):
    from nw.novel_store import show_job
    from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.create(chapter_count=1)
    planning = book.confirm_card()['job']['id']
    book.choose_direction()
    book.reopen()
    with book.open() as store:
        job = show_job(store, planning)
    steps = [row['step_key'] for row in job.outputs['steps'] if row['step_key'].startswith('sixstep:')]
    assert steps == ['sixstep:book_outline', 'sixstep:story_cards', 'sixstep:volume_outline:1', 'sixstep:chapter_card:1']
    assert book.progress()['job']['step'] == FINAL_GATE
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'


def test_no_story_card_names_stops_current_model_at_story_cards(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies

    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards={'character_cards': [{'text': '未具名的人'}]})))
    book.create(chapter_count=1)
    book.confirm_card()
    result = book.choose_direction()
    assert result['job']['step'] == 'sixstep:story_cards'
    assert result['status'] == 'BLOCKED'
    assert '人物卡' in result['reason']
    assert set(book.cards()) == {'book_outline'}


@pytest.mark.parametrize('defect', ['replace_card', 'wrong_receipt'])
def test_first_step_rechecks_persisted_project_card_before_model_dispatch(tmp_path, defect):
    from pathlib import Path
    from six_step_fixture import DesktopBook, RecordingModel, book_replies

    model = RecordingModel(book_replies()[:1])
    book = DesktopBook(tmp_path, model)
    book.create()
    initial = book.receipt['sha256']
    if defect == 'replace_card':
        path = Path(book.receipt['path'])
        original = json.loads(path.read_text(encoding='utf-8'))
        original['author_constraints'] = '被替换的作者要求。'
        path.write_text(json.dumps(original, ensure_ascii=False), encoding='utf-8')
    else:
        book.receipt['sha256'] = '0' * 64
    book.reopen()
    with pytest.raises(ValueError, match='PROJECT_CARD_REQUIRED'):
        book.confirm_card()
    assert not model.calls and initial


@pytest.mark.parametrize('outcome', ['invalid', 'timeout'])
def test_explicit_retry_at_same_step_reuses_frozen_model_input(tmp_path, outcome):
    from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies

    fault = 'not JSON' if outcome == 'invalid' else GenResult('', 'error', {}, None, {'error':'isolated timeout'})
    replies = book_replies()
    replies.insert(3, fault)
    book = DesktopBook(tmp_path, RecordingModel(replies + chapter_replies()))
    book.create(chapter_count=1)
    book.confirm_card()
    blocked = book.choose_direction()

    assert blocked['job']['step'] == 'sixstep:volume_outline:1'
    assert blocked['status'] == 'BLOCKED'
    book.app.run(book.ident, {}, retry=True)
    assert book.progress()['job']['step'] == FINAL_GATE
    assert book.model.calls[3] == book.model.calls[4]


def test_empty_reference_library_is_not_a_gate_after_project_card_confirmation(tmp_path):
    from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies()))
    book.start(chapter_count=1)
    for call in book.model.calls[1:5]:
        packet = user_json(call)
        assert packet['project_card_reference']['card']['title'] == '隔离六步测试'
        assert packet['step_usage_rules']
        assert not packet.get('step_materials')
