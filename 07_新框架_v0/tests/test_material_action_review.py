from dataclasses import asdict
import json

import pytest

from nw.models import Draft, Run
from nw.story_delta import draft_ref

from six_step_fixture import FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json


@pytest.fixture
def draft() -> Draft:
    return Draft('draft', 'scene', 1, '沈砚把两张封存单平铺并核对编号。陆昭照着编号找出缺失的那页登记。', 'complete', 'write', '')


def span(draft: Draft, start: int, end: int) -> dict:
    return {**asdict(draft_ref(draft)), 'start': start, 'end': end, 'quote': draft.text[start:end]}


def review_run(draft: Draft, rows: list[dict]) -> Run:
    output = json.dumps({'recommendation': 'pass', 'notes': '', 'core_changes': [], 'material_checks': rows})
    return Run('review', draft.scene_id, 'review', 'test', 'test', '{}', '{}', '{}', output,
               'complete', '{}', '', '')


def test_ordinary_actions_are_reviewed_in_the_manuscript_and_accepted_without_an_action_receipt(tmp_path, draft):
    calls = book_replies() + chapter_replies(text=f'[FAKE] {draft.text}')
    book = DesktopBook(tmp_path, RecordingModel(calls))
    result = book.start(chapter_count=1)

    payload = user_json(book.model.calls[6])
    assert draft.text in payload['draft']['text']
    assert 'material_review' not in payload
    assert [g['step'] for g in result['gates']] == [FINAL_GATE]
    assert book.decide(FINAL_GATE, 'accept')['status'] == 'DONE'
