import pytest

from nw.materials.semantic_handoff import handoffs_for,input_stages,validate_handoffs
from nw.task_models import content_sha256


def upstream():
    value={'members':[{'key':'yan','body':{'want':'[FAKE] 查明封条被谁破坏'}}],
        '_criteria':[{'source_id':'motivation','contract_sha256':'pin','clauses':[{
            'id':'motive-clause','consumer':'event_design','applicability':'applies',
            'output_refs':['/members/0/body/want'],'check':'[FAKE] 核对本步事件有前置动机'}]}]}
    return {'character_design':{'stage':'character_design','task_id':'fake-design',
        'products':value,'sha256':content_sha256(value)}}


def test_actual_chapter_reference_and_upstream_choice_are_delivered_together(tmp_path):
    from six_step_fixture import BOOK_OUTLINE, DesktopBook, RecordingModel, book_replies, chapter_replies, material_row, seed_materials, user_json

    row = material_row('clue', 'knowledge', '交班印章 知情范围', '只让亲眼核过印章的人说出缺角。')
    outline = {**BOOK_OUTLINE, 'choice': '循交班印章找出亲眼核过封条的人。'}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(outline=outline) + chapter_replies()))
    seed_materials(book.studio.workspace, row)
    book.start(chapter_count=1)
    chapter = user_json(book.model.calls[4])
    assert chapter['book_outline']['choice'] == outline['choice']
    assert all(row['meaning'] not in call[-1]['content'] for call in book.model.calls[:4])
    assert row['meaning'] in book.model.calls[4][-1]['content']


def test_handoff_cannot_be_satisfied_by_a_status_or_an_invented_receipt():
    products=upstream();row=handoffs_for('event_design',products)[0]
    value={'status':'pass','_receipts':[{'id':row['id'],'operation':'[FAKE] 根据前置动机执行本项目当前设计',
                                     'output_refs':['/status']}]}
    with pytest.raises(ValueError,match='identity|status|self proof'):
        validate_handoffs('event_design',value,products)
