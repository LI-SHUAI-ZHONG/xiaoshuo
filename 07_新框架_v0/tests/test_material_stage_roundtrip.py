"""Procedural artifacts traverse real plan, write, review, state and reopen paths."""
import json

import pytest

from nw.llm.base import GenResult
from nw.novel_flow import JobRequest, resume_job, start_job
from nw.store import Store
from nw.story_state import adopt_story, baseline_for, current_head, replay, revision_state, selected_operations
from nw.task_models import Budget
from story_fixture import baseline
from test_material_stage_integration import pins_for
from test_material_stage_procedures import output
from test_material_workflow import choose
from test_novel_flow import Model, author, config

KEYS = {'timeline_process':'126.9_时间线模板调用', 'promise_process':'126.10_伏笔网络模板调用',
        'pov_process':'126.11_多视角切换模板调用', 'preflight_process':'126.12_创作前一次性模板调用',
        'usage_process':'126.16_模板版本管理'}


class StageModel(Model):
    def __init__(self, profile, *, fail_scope=False):
        super().__init__(); self.profile=profile; self.fail_scope=fail_scope

    def generate(self,messages,**params):
        prompt=messages[0]['content']; data=json.loads(messages[-1]['content'])
        if any(marker in prompt for marker in ('[MATERIAL_WORK]','[MATERIAL_STEP]','[MATERIAL_ASSEMBLY]','[CASTING_EDITOR]')):
            return super().generate(messages,**params)
        if 'candidate_cards' in prompt:
            generated=super().generate(messages,**params); raw=json.loads(generated.text)
            if data['scope']!='book' or self.profile=='preflight_process':
                material=data['materials'][0]; ident=material['source']['id']
                for candidate in raw['candidate_cards']:
                    if self.profile=='promise_process':
                        candidate['members'].append({'key':'secret','kind':'promise','body':{
                            'title':'旧印来历','setup':'封条上出现旧印','payoff':'识破替换'}})
                    artifact=output(self.profile)
                    if self.profile=='preflight_process':
                        artifact['checks']=[{'kind':'character_creation' if row['kind']=='character' else 'world_creation',
                            'target':row['key'],'artifact':row['body']} for row in candidate['members']
                            if row['kind'] in {'character','world'}]
                        artifact['checks'] += [{'kind':'opening','target':row['key'],'artifact':row['body']}
                            for row in candidate['members'] if row['kind']=='scene']
                    artifact['source_scope']={f['id']:{'disposition':'required','reason':'核对当前触发阶段的完整产物和正文'}
                        for f in material['review']['contract']['obligations']}
                    candidate['process_bindings']={ident:artifact}
            generated.text=json.dumps(raw,ensure_ascii=False); return generated
        self.calls.append(messages)
        if 'material_scope_review' in data:
            contract=data['material_scope_review']; spans=[{**row['ref'],'start':0,'end':len(row['text']),
                'quote':row['text']} for row in contract['drafts']]
            checks=[self.check(check,[span for span in spans if any(row['ref']['id']==span['id']
                    and row['chapter_index'] in check['binding']['review_scope']['chapters'] for row in contract['drafts'])],
                    status='unverified' if self.fail_scope else 'pass') for check in contract['checks']]
            raw={'recommendation':'pass','notes':'独立核对阶段产物与整章实际正文','material_checks':checks}
        elif 'material_review' in data:
            contract=data['material_review']; text=data['draft']['text']
            spans=[{**contract['draft'],'start':0,'end':len(text),'quote':text}]
            raw={'recommendation':'pass','notes':'逐项核对当前正文','core_changes':[],
                 'material_checks':[self.check(check,spans) for check in contract['checks']]}
        elif '{"recommendation"' in prompt:
            raw={'recommendation':'pass','notes':'核对场景与事实','core_changes':[]}
        elif '{"operations"' in prompt:
            raw={'operations':[{**transition,'op':'set','claim':'fact','story_order':data['story_order'],
                'disclosure_order':data['disclosure_order'],'evidence':[data['evidence_format']]}
                for item in data['context'].get('material_hypotheses',[]) for transition in item['transitions']]}
        elif '{"findings"' in prompt:
            raw={'findings':[]}
        else:
            return GenResult('[FAKE] 入井已过一小时，沈砚迎着秋风借灯查看封条，认出了印记的轮廓。',
                             'complete',{},'isolated-procedure-test',{})
        return GenResult(json.dumps(raw,ensure_ascii=False),'complete',{},'isolated-procedure-test',{})

    @staticmethod
    def check(check,spans,status='pass'):
        row={'id':check['id'],'status':status,'reason':'阶段对象与条件相符，操作和结果在本稿有可定位依据','evidence':spans,
             'source_checks':[{'id':field['id'],'status':status,'reason':'对照原始字段和当前触发阶段的实际稿件',
                               'evidence':spans} for field in check.get('source_contract',{}).get('obligations',[])]}
        if 'source_contract' not in check:row.pop('source_checks')
        if 'layer_contract' in check:
            row['layer_check']={'status':status,'reason':'原义与当前阶段效果相符','evidence':spans}
        return row


@pytest.mark.parametrize(('profile', 'stage', 'words'), [
    ('timeline_process', 'chapter_card', '知情范围 时间线'),
    ('promise_process', 'chapter_card', '伏笔 收束'),
    ('pov_process', 'chapter_card', '视角 知情范围'),
    ('preflight_process', 'review_and_update', '审稿检查文字一致性'),
    ('continuity', 'volume_outline', '分卷 节奏 推进'),
])
def test_process_material_is_looked_up_for_current_use_without_a_procedure_gate(tmp_path, profile, stage, words):
    from nw.step_materials_reader import retrieve_step_materials
    from six_step_fixture import material_row, seed_materials

    row = material_row('process-example', profile, words, f'{words}：基于实际章节内容判断。')
    seed_materials(tmp_path, row)
    [matched] = retrieve_step_materials(tmp_path, stage, words, test_mode=True)
    assert matched['excerpt'] == row['meaning'] and matched['profile'] == profile


def test_missing_review_output_never_enters_the_batch_gate(tmp_path):
    from six_step_fixture import DRAFT, DesktopBook, RecordingModel, book_replies

    book = DesktopBook(tmp_path, RecordingModel(book_replies() + [DRAFT, {}]))
    book.create(chapter_count=1)
    book.confirm_card()
    result = book.choose_direction()
    assert result['status'] == 'BLOCKED'
    assert ':review:' in result['job']['step']
    with book.open() as store:
        assert not store.list('accepted')


@pytest.mark.parametrize('second_pov', ['ren', 'qiao'])
def test_same_pov_receives_predecessor_excerpt_while_other_pov_only_gets_own_context(tmp_path, second_pov):
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items

    marker = '藏在窗格后面的那行小字'
    first = f'[FAKE] 小任回头看清{marker}，没有同老乔说。'
    replies = book_replies() + chapter_replies(text=first) + [{**CHAPTER, 'pov': second_pov}] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=2)
    book.decide(FINAL_GATE, 'accept')
    writer = work_items(user_json(book.model.calls[10]))
    assert f'pov:{second_pov}' in writer
    excerpts = [text for name, text in writer.items() if name.startswith('previous:')]
    assert any(marker in text for text in excerpts) == (second_pov == 'ren')
