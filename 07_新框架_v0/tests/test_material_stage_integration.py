"""Real design/store/review/acceptance paths; fake prose is isolated to tests."""
from hashlib import sha256
import json

import pytest

from nw.materials.adjudication import build_adjudications
from nw.materials import library_adjudication
from nw.materials.catalog import build_catalog,list_catalog
from nw.materials.route_catalog import route
from nw.materials.unit_catalog import index_units
from nw.novel_flow import JobRequest,start_job,resume_job
from nw.store import Store
from nw.story_state import adopt_story
from nw.task_models import Budget
from story_fixture import baseline
from test_material_adjudication import AdjudicatedModel
from test_material_catalog import _manifest
from test_material_scope import ScopeModel,designed_story
from test_material_workflow import choose
from test_novel_flow import author,config


def pins_for(tmp_path,monkeypatch,text,keys):
    data=text.encode()
    monkeypatch.setitem(library_adjudication._PINNED,'library',sha256(data).hexdigest())
    manifest=_manifest(tmp_path/'source',tmp_path,[('library.txt','library',data)])
    build_catalog(tmp_path,tmp_path/'source',manifest); index_units(tmp_path,None); build_adjudications(tmp_path)
    from fake_binding_reviews import install_review_fixtures
    install_review_fixtures(tmp_path)
    pins=[]
    for key in keys:
        found=list_catalog(tmp_path,None,key)['fragments'][0]
        source=route(tmp_path,found['fragment_id'])['source']
        pins.append({**{k:source[k] for k in ('id','file_sha256','sha256')},
                     'disposition':'required','reason':'核对真实阶段执行'})
    return pins


def test_chapter_card_and_accepted_prose_form_a_restartable_handoff(tmp_path):
    from six_step_fixture import CHAPTER, FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    first = '[FAKE] 小任在闸门后找到第二份账簿，最后把它留给老乔。'
    next_card = {**CHAPTER, 'text': '老乔把小任留的账簿交给值班员核对。'}
    replies = book_replies() + chapter_replies(text=first) + [next_card] + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(replies))
    book.start(chapter_count=2)
    book.reopen()
    book.decide(FINAL_GATE, 'accept')
    packet = user_json(book.model.calls[9])
    assert first in packet['previous_prose_tail']
    assert packet['chapter_index'] == 2
    assert book.cards()['chapter_2']['body']['text'] == next_card['text']


@pytest.mark.parametrize('verdict', ['pass', 'revise', 'reject'])
def test_six_step_review_uses_the_actual_draft_and_author_controls_acceptance(tmp_path, verdict):
    from six_step_fixture import DRAFT, FINAL_GATE, REVIEW, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    corrected = '[FAKE] 小任把两张日期不一致的收条摆到灯下。'
    if verdict == 'revise':
        model_replies = book_replies() + [DRAFT, {**REVIEW, 'recommendation': 'revise', 'notes': '把日期写清楚。'}]
        model_replies += chapter_replies(text=corrected)
    else:
        model_replies = book_replies() + chapter_replies()
    book = DesktopBook(tmp_path, RecordingModel(model_replies))
    book.start(chapter_count=1)
    assert user_json(book.model.calls[6])['draft']['text'] == DRAFT
    book.decide(FINAL_GATE, 'reject' if verdict == 'reject' else 'accept')
    with book.open() as store:
        rows = store.list('accepted')
        if verdict == 'reject':
            assert not rows
        else:
            [accepted] = rows
            assert store.get('draft', accepted.draft_id).text == (corrected if verdict == 'revise' else DRAFT)
