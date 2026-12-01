from dataclasses import asdict, replace
import json

import pytest

from nw.context.prior_prose import _reviewed_paragraphs
from nw.materials import narration_review, passage_craft
from nw.passage_catalog import OBSERVATIONS
from nw.story_delta import draft_ref
from nw.studio.corpus_catalog import corpus_catalog
from test_material_action_review import draft, span

from six_step_fixture import DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


def test_every_decomposable_craft_has_one_production_owner():
    kinds = [k for m in passage_craft.MODULES for k in m.KINDS]
    assert len(kinds)==len(set(kinds))
    assert set(kinds)==set(OBSERVATIONS)
    assert set(corpus_catalog()['passage_sequences'])==set(kinds)|{'procedure_branch','focus_relay'}
    assert set(corpus_catalog()['passage_sequences'])==set(passage_craft.EVENT_KINDS)


def test_method_can_land_on_the_earlier_half_of_a_pacing_change(draft):
    draft = replace(draft,text='其他人依次照办。轮到掌柜，他却把笔搁下了。')
    early = '其他人依次照办。'
    first = {'id':'before','craft_sources':[{'kind':'pace_switch','scene':'desk','beat':1,'operation':'概括重复办理',
                                             'boundary_check':'只有照章办理的人可以合写'}]}
    later = {'id':'after','paragraph_effects':[{'scene':'desk','from_beat':1,'kind':'pace_switch'}]}
    reason = '【来源1落点】依次照办\n【来源1适用】先前的几人照章办完，掌柜搁笔后才需要详看。'
    rows = {'before':{'status':'pass','reason':reason,'evidence':[span(draft,0,len(early))]},
            'after':{'status':'pass','reason':'【详略前】依次照办\n【详略后】把笔搁下','evidence':[span(draft,len(early),len(draft.text))]}}
    passage_craft.assess_sources([first,later],rows,draft.id)
    assert rows['before']['status']=='pass'
    rows['after']['reason'] = '【详略前】府上另有规矩'
    passage_craft.assess_sources([first,later],rows,draft.id)
    assert rows['before']['status']=='failed'


def test_shared_beat_keeps_the_receipt_factual_and_the_next_step_pending(draft):
    receipt, promise = '他把领件单收入袋中。','明早才轮到他领卷。'
    draft = replace(draft,text=receipt+promise)
    check = {'id':'work:narration:s:1','method_artifact':{'narration':{'owner':'clerk','mode':'action','time':'present'}},
             'binding':{'observable':json.dumps({'owner':'clerk','witnesses':['buyer']})},'reported_only':False,
             'passage_step':{'status':'pending'},'paragraph_pending':True,
             'paragraph_effects':[{'kind':'local_handoff','status':'eligible'}]}
    row = {'id':check['id'],'status':'pass','evidence':[span(draft,0,len(draft.text))],
           'reason':f'“{promise}”留下明早才能进行的手续。\n【已获条件】{receipt}\n【尚待兑现】{promise}'}
    limits = narration_review.reader_spans([check],[row],draft)
    first, second = sorted(limits,key=lambda r:r['start'])
    assert first['end']==len(receipt) and not first['reported_only']
    assert second['start']==len(receipt) and second['passage_status']=='pending'
    def claim(holder, bounds):
        op = {'claim':'fact','predicate':'receipt','holder':holder,'evidence':[bounds]}
        narration_review.check_state_audience([op],limits)
    claim('buyer',first)
    with pytest.raises(ValueError,match='MATERIAL_EVIDENCE'):
        claim('buyer',second)
    with pytest.raises(ValueError,match='MATERIAL_EVIDENCE'):
        claim('absent',first)


def test_prior_chapter_hides_private_paragraphs_without_hiding_public_corroboration(draft):
    public, private = '柜前的人都听见了报号。','直到那天，他仍未告诉旁人自己认出了旧签。'
    draft = replace(draft,text=public+'\n'+private)
    ident = 'work:narration:desk:1'
    visible = {'audience':'reader_only','owner':None}
    check = {'id':ident,'method_artifact':{'narration':{'owner':None,'time':'past'}},
             'binding':{'observable':json.dumps(visible)},'people_design':[{'role':'judgment'}]}
    row = {'id':ident,'status':'pass','evidence':[span(draft,0,len(draft.text))],
           'reason':'这一段向读者交代了没有说出口的认识。\n【判断原句】自己认出了旧签'}
    assert _reviewed_paragraphs(draft,{ident:visible},{'recommendation':'pass','material_checks':[row]},
                                {'draft':asdict(draft_ref(draft)),'checks':[check]})==[(len(public)+1,len(draft.text))]


def test_review_and_extraction_receive_the_same_ordered_passage(tmp_path):
    text = '[FAKE] 窗边有风声。众人停笔。小任先拢好散纸，再走过去合上窗。'
    book = DesktopBook(tmp_path, RecordingModel(book_replies() + chapter_replies(text=text)))
    book.start(chapter_count=1)
    review = user_json(book.model.calls[6])
    extraction = user_json(book.model.calls[7])
    assert review['draft']['text'] == extraction['draft']['text'] == text
    assert review['draft']['id'] == extraction['draft']['id']
