"""Verify the production Studio messages and the two distinct book texts, offline."""
from copy import deepcopy

import pytest

import six_step_fixture
from six_step_fixture import DesktopBook, RecordingModel, desktop_config, proposal
from nw.atomic_trope_playbooks import CURATED_COMBO_SYNERGY, TROPE_PLAYBOOKS
from nw.book_design import stage_delivery_issues
from nw.book_methods import DEVELOPMENT
from nw.project_intent import render_project_intent
from nw.substep_pipeline import compile_sub1b_briefing
from nw.workflow_v2 import _validate_book_outline
from test_studio_outline_chain import CONTRACT, OUTLINE, SELECTED, _outline_book, _user_text

COMBO = {'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU', 'AT_CHONGSHENG'],
         'tropes': ['TR_SHENGJI', 'TR_TIANFU']}
CARD = proposal('都市高武，重生。', '评级很低的学生有独一份的天赋。', '升级流与天赋觉醒彼此补足。',
                '学校看不起他，外面却在打听他来自哪里。', '从自己变强到让故乡变强。')
DESIGN = {**CONTRACT, 'title': '无名客', 'contract_summary': '[FAKE] 本领在独练时才能显出用处。',
          'golden_finger': '练成一种本领才能保留，在此之前失效。',
          'combo_design_blueprint': '升级流打开新的学习机会，天赋觉醒使一次练成的本领得以保存。'}


def staged_calls(tmp_path, monkeypatch, *, natural, review):
    def config(workspace):
        cfg = desktop_config(workspace)
        object.__setattr__(cfg, 'natural_briefing', natural)
        object.__setattr__(cfg, 'substeps_mode', 'on')
        return cfg

    monkeypatch.setattr(six_step_fixture, 'desktop_config', config)
    from cast_design_fixture import opening_inputs
    book = DesktopBook(tmp_path, RecordingModel([CARD, DESIGN, *opening_inputs(), {}]))
    book.create(idea='[FAKE] 外人以为他来自一颗强星。', combo=COMBO, genre_ids=[],
                direction_review=review, golden_finger_hint='唯一隐藏天赋')
    status = book.confirm_card()
    if review:
        book.reopen()
        status = book.choose_direction()
    # No complete 1B response was provided. Stop at exactly this request.
    assert status['job']['step']=='sixstep:book_outline',status.get('reason')
    assert len(book.model.calls)==6
    for call in book.model.calls[2:5]:
        assert DESIGN['contract_summary'] in _user_text(call)
    return book.model.calls[:2] + book.model.calls[5:]


@pytest.mark.parametrize('review', [True,False])
@pytest.mark.parametrize('natural', [True,False])
def test_selected_sources_reach_each_call(tmp_path, monkeypatch, natural, review):
    calls = staged_calls(tmp_path, monkeypatch, natural=natural,review=review)
    proposal_input,design_input,story_input = map(_user_text,calls)
    assert CURATED_COMBO_SYNERGY['P_M_XH_09']['synergy'] in proposal_input
    if not review:
        assert '只交付一份立项书' in calls[0][0]['content']
        assert '---' not in calls[0][0]['content']
    assert '题材资料举例' in proposal_input
    assert all(term in proposal_input for term in ('都市','高武','重生','升级流','天赋觉醒','唯一隐藏天赋'))
    assert 'story_segments' not in calls[0][0]['content'] + calls[1][0]['content']
    assert 'story_segments' in calls[2][0]['content']
    assert '可先单独返回 JSON' not in calls[1][0]['content']
    assert '最多2次' in calls[2][0]['content']
    assert DEVELOPMENT['TR_SHENGJI'] in design_input and DEVELOPMENT['TR_TIANFU'] in design_input
    assert DEVELOPMENT['TR_WUDI'] not in design_input
    if natural:
        assert design_input.count(CARD) == story_input.count(CARD) == 1
        assert story_input.count(DESIGN['contract_summary']) == 1
    else:
        import json
        for text in (design_input,story_input):
            packet = json.loads(text)
            assert (packet['approved_direction']['candidate']['text'] if review else packet['project_proposal']) == CARD
        assert json.loads(story_input)['substep_1a_contract']==DESIGN


def test_custom_combinations_use_only_their_own_sources():
    assert DEVELOPMENT.keys() == TROPE_PLAYBOOKS.keys()
    combo = {**COMBO, 'tropes': ['TR_MAJIA','TR_SHENGJI','TR_TIANFU']}
    custom = render_project_intent({'combo_profile':combo},stage='proposal')
    assert '马甲流' in custom and CURATED_COMBO_SYNERGY['P_M_XH_09']['synergy'] not in custom
    ref = {'combo_profile': COMBO,'combo_playbook':{'saved':True,'product_dna':{'reader_promise':'只在家乡公开。'}}}
    edited = render_project_intent(ref,stage='proposal')
    assert '只在家乡公开。' in edited and CURATED_COMBO_SYNERGY['P_M_XH_09']['synergy'] not in edited


def test_story_can_receive_chosen_methods_together_without_the_old_quotas():
    packet={'substep_1a_contract': CONTRACT, 'step_materials':[
        {'key':'122.1_推进动力分类','excerpt':'一件事使角色改变打算。 写作规则：每章至少三处。'},
        {'key':'154_主线支线与任务目标','excerpt':'要紧的是事件的结果。；1. 强制比例。',
         'use_for':'一次得手，打开什么机会？'},
        {'key':'153_对立关系设计','excerpt':'立场变化会改变选择。'},
    ],'corpus_method_references':[{'operation':'从当事人各自知道的事实想起。'}]}
    text=compile_sub1b_briefing(packet)
    assert all(x in text for x in ('改变打算','打开什么机会','事件的结果','立场变化','各自知道的事实'))
    assert '强制比例' not in text and '每章至少' not in text


def test_multivolume_story_must_deliver_real_passages_not_just_volume_titles(tmp_path, monkeypatch):
    partial=deepcopy(OUTLINE)
    del partial['story_segments']
    book=_outline_book(tmp_path,monkeypatch,[SELECTED,CONTRACT,partial,OUTLINE])
    book.confirm_card()
    page=book.choose_direction()
    assert page['job']['step']=='sixstep:book_outline:confirm',page.get('reason')
    assert 'story_segments' in _user_text(book.model.calls[-1])
    assert partial['text'] in _user_text(book.model.calls[-1])
    book.reopen()
    saved=book.cards()['book_outline']['body']
    assert saved['story_segments']==OUTLINE['story_segments'] and saved['text']==OUTLINE['text']
    assert saved['volume_roadmap']==OUTLINE['volume_roadmap']


def test_segments_must_be_locatable_by_their_assigned_volume():
    assert not stage_delivery_issues(OUTLINE)
    for invalid in ([],[{'story':'阶段', 'volume_indices':[1,3]}],[{'story':'', 'volume_indices':[1,2]}]):
        assert stage_delivery_issues({**OUTLINE,'story_segments':invalid})
    missing=deepcopy(OUTLINE)
    del missing['volume_roadmap'][0]['story']
    # Volume text is optional. Authored passages live in the single outline.
    assert not stage_delivery_issues(missing)
    missing['story_segments'][0]['volume_indices'] = [2]
    assert stage_delivery_issues(missing)


def test_pending_identity_is_not_a_personal_name(monkeypatch):
    import nw.genre_kb_bridge as kb
    seen=[]
    monkeypatch.setattr(kb,'detect_rare_obscure_chars',lambda n: seen.append(n) or {})
    _validate_book_outline({**OUTLINE,'protagonist_name':'代班人','protagonist':{'name':'代班人'},
                            'core_cast':[{'name':'代班人','name_pending':True}, {'name':'林和'}]})
    assert seen==['林和']


def test_one_outline_delivers_original_paragraphs_to_cast_and_only_its_own_volume(tmp_path, monkeypatch):
    from nw import substep_pipeline as steps
    from nw.book_design import outline_for_reader
    from nw.volume_handoff import volume_passages

    single = {k: deepcopy(v) for k,v in OUTLINE.items() if k not in ('text', 'volume_roadmap')}
    a, b, c = ('清仓队发现两份寄卖单共用一个编号。', '铺主准许许安查账。', '矮柜中的最后一只盏另有失主。')
    single['story_segments'] = [
        dict(title='重号', story=a, volume_indices=[1],event_ids=['M-01']),
        dict(title='查账', story=b, volume_indices=[1]),
        dict(title='归还', story=c, volume_indices=[2]),
    ]
    book = _outline_book(tmp_path, monkeypatch, [SELECTED,CONTRACT,single])
    book.confirm_card()
    page = book.choose_direction()
    assert page['job']['step'] == 'sixstep:book_outline:confirm', page.get('reason')
    assert len(book.model.calls)==6
    task = book.model.calls[-1][0]['content']
    assert '1B 大纲' in task and 'story_segments' in task
    assert '全书剧情' not in task and '书纲' not in task
    book.reopen()
    saved=book.cards()['book_outline']['body']
    assert saved['story_segments']==single['story_segments']
    assert saved['text']=='\n\n'.join((a,b,c))
    assert 'text' not in outline_for_reader(saved)
    assert [row['volume_index'] for row in saved['volume_roadmap']]==[1,2]
    packet = {'book_outline': saved}
    for msg in (steps.compile_sub2a_briefing(packet), steps.compile_sub2b_briefing(packet, []),
                steps.compile_sub2c_briefing(packet, [], [])):
        assert all(msg.count(fragment)==1 for fragment in (a,b,c))
    msg=steps.compile_sub3a_briefing({**packet,'volume_index':1})
    assert msg.count(a)==1 and msg.count(b)==1 and c not in msg and 'M-01' in msg
    assert c in str(volume_passages(saved,2)) and a not in str(volume_passages(saved,2))
    assert 'text' not in single and 'volume_roadmap' not in single
