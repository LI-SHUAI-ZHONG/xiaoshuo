"""New-book integration boundaries. No story replies or model endpoints are used."""
from types import SimpleNamespace
import pytest

from nw import project_card, workflow_v2 as flow
from nw.context.stage_briefings import format_project_card_prose, compile_plan_briefing
from nw.substep_pipeline import (
    compile_sub1a_briefing, compile_sub3a_briefing, compile_sub3b_briefing,
    compile_sub3u_unit_briefing, compile_sub4a_briefing, compile_sub4b_briefing,
    validate_sub3b_volume_pacing, _pick_list_field,
)


def test_explicit_combo_and_author_text_take_precedence(monkeypatch):
    ref = {'card': {'author_idea':'借一只旧船。', 'combo_profile':{'main_type':'AT_DUSHI','label':'都市 + 高武'},
                    'genres':[{'name':'旧大类','definition':'股票交易和官场'}],
                    'combo_playbook':{'product_dna':{'core_payoff_formula':'围观配额'}}}}
    monkeypatch.setattr(project_card, 'project_card_reference', lambda store:ref)
    assert project_card.author_idea_text(None) == '借一只旧船。'
    prose = format_project_card_prose(ref)
    assert '都市 + 高武' in prose
    assert not any(t in prose for t in ('旧大类','股票交易','围观配额'))
    monkeypatch.setattr(project_card, 'project_card_reference', lambda store:None)
    store=SimpleNamespace(briefs=lambda:[SimpleNamespace(text='借一只旧船。\n\n立项所选类型：都市、玄幻')])
    assert project_card.author_idea_text(store) == '借一只旧船。'


def test_full_direction_without_audit_record():
    choice = '前情' * 760 + '重要末句'
    payload={'approved_direction': {'task_id':'任务码', 'candidate':{'id':'方向码','text':choice}},
             'substep_1a_contract':{'title':'船'}}
    for text in (compile_sub1a_briefing(payload),compile_plan_briefing('book_outline',payload)):
        assert text.count(choice) == 1
        assert '任务码' not in text and '方向码' not in text


def test_no_arbitrary_list_turned_into_another_kind_of_card():
    obj = {'detailed_chapters':[{'chapter_index':1,'event_progression':'获得过河的船。'}]}
    validate_sub3b_volume_pacing(obj,start_chapter=1,end_chapter=1)
    assert 'pacing_table' not in obj and 'chapter_roadmap' not in obj
    assert _pick_list_field({'villain_schemes':[{'id':'s'}]}, 'character_relations',()) is None


@pytest.mark.parametrize('obj',[
    {'pacing_table':[{'beat_role':'过渡'}]},
    {'detailed_chapters':[{'chapter_index':1,'event_progression':'只交一章'}]},
    {'detailed_chapters':[{'chapter_index':i,'event_progression':'写重章号'} for i in [1,1]]},
    {'detailed_chapters':[{'chapter_index':i,'event_progression':'错位'} for i in [2,3]]},
])
def test_missing_or_unrelated_chapter_cannot_replace_current_batch(obj):
    with pytest.raises(ValueError):
        validate_sub3b_volume_pacing(obj,start_chapter=1,end_chapter=2)


def test_correct_batch_accepts_chapter_chain():
    obj={'detailed_chapters':[{'chapter_index':8,'event_chain':[{'who_and_where':'甲','action':'找人替班','static_change':'换班成功'}]}]}
    validate_sub3b_volume_pacing(obj,start_chapter=8,end_chapter=8)
    assert '替班' in obj['detailed_chapters'][0]['event_progression']


def test_regional_person_keeps_knowledge_and_business_in_first_batch():
    volume={'volume_l2_cast':[{'name':'陈原','first_appear_chapter':2,'knowledge_scope':'只知道换班',
        'own_errand':'送回旧船','ability_limits':'无权放行','story_connection':'同船人'},
        {'name':'晚到的人','first_appear_chapter':11}]}
    for compile_brief in (compile_sub3u_unit_briefing,compile_sub3b_briefing):
        s=compile_brief({'start_chapter':1,'end_chapter':5},volume)
        assert all(t in s for t in ('只知道换班','送回旧船','无权放行','同船人'))
        assert '晚到的人' not in s


@pytest.mark.parametrize('tree',['离地即失效',{'hard_limits_and_risks':'离地即失效'},'hard_limits_and_risks：离地即失效'])
def test_condition_known_before_volume_choices(tree):
    assert '离地即失效' in compile_sub3a_briefing({'book_outline':{'golden_finger_tree':tree}})


@pytest.mark.parametrize('key',['candidate_book_outline','candidate_volume_outline','candidate_detailed_chapters'])
def test_editorial_input_has_draft_and_reasons(key):
    body={key:{'text':'起点'+'甲'*1800+'可见原结局'},'substance_issues':['要核对的问题']}
    assert all(t in flow._revision_source(body) for t in ('起点','可见原结局','要核对的问题'))
    assert not flow._revision_source({'title':'新稿'})


def test_chapter_can_use_current_condition_not_undeclared_secret():
    p={'chapter_index':1,'current_detailed_chapter':{'event_progression':'陆河赶到南站。','event_conditions':'换乘票只在当日有效。','narrative_speed_mix':'候车从略'},
       'world_cards':[{'id':'w1','name':'南站','rule':'需联票','secrets':[{'title':'车夫其实是知情人','visible_signs':'出站口封闭',
       'truth':'消息是假的','initial_knowers':'车夫本人','unlock_chapter':6}]}]}
    for compiler in (compile_sub4a_briefing, compile_sub4b_briefing):
        text=compiler(p)
        assert all(x in text for x in ('换乘票只在当日有效','候车从略','需联票','出站口封闭'))
        assert not any(x in text for x in ('车夫本人','车夫其实是知情人','消息是假的'))


def test_curated_purpose_does_not_inherit_generic_quotas(monkeypatch):
    import nw.step_materials_reader as reader
    ref = {'key':'112.4_开篇承诺','use_for':'找出读者期待。'}
    monkeypatch.setattr(reader,'retrieve_explicit_materials',lambda *a,**kw:[ref])
    j=SimpleNamespace(store=SimpleNamespace(directory=__import__('pathlib').Path('.'),test_mode=True))
    assert flow._merge_explicit_materials(j,'book_outline',[],[{'key':'每章提两个问题'}]) == [ref]



def test_each_ability_stage_arrives_once_in_saved_and_structured_forms():
    raw=[{'stage':'摸索','use':'隔木识振','limit':'隔棉失效'},{'stage':'成型','use':'多人合练','limit':'断触失效'}]
    for tree in (raw, '；'.join(f'{k}：{v}' for row in raw for k,v in row.items())):
        out=compile_sub3a_briefing({'book_outline':{'golden_finger_tree':tree}})
        for item in ('隔木识振','隔棉失效','多人合练','断触失效'):
            assert out.count(item)==1


def test_book_selected_world_topics_are_not_legacy_type_definitions(tmp_path,monkeypatch):
    from nw import genre_kb_bridge as kb
    profile={'main_type':'AT_DUSHI', 'sub_types':['AT_GAOWU','AT_CHONGSHENG'],
             'tropes':['TR_SHENGJI','TR_TIANFU'],'label':'都市 + 重生 + 高武'}
    monkeypatch.setattr(kb, '_load_db_genre_extras',lambda *a,**kw:(['旧大类商战'],['其他类型示范']))
    for stage in ('2A','2B','2C','3A','3B','3U','3C','4A','4B'):
        out=kb.build_step_genre_kb_packet(tmp_path,'story_cards',['GENRE_DUSHI','GENRE_XUANHUAN'],
            combo_profile=profile,substep=stage,use_book_selection=True)['prompt_block']
        assert '旧大类商战' not in out and '其他类型示范' not in out
        if stage=='2A':
            assert '重生' in out and '高武' in out


def test_scene_scope_does_not_backfill_unassigned_townspeople():
    cards=[{'id':'h','name':'乔舟','character_tier':'protagonist'},
           {'id':'a','name':'井叔','own_errand':'修井'},
           {'id':'b','name':'侯三','want':'改造农田'}]
    detail={'chapter_index':1,'event_progression':'乔舟陪井叔去看井。','present_cast_ids':['a','h']}
    payload={'character_cards':cards,'current_detailed_chapter':detail}
    for fn in (compile_sub4a_briefing,compile_sub4b_briefing):
        text=fn(payload)
        assert '侯三' not in text and '改造农田' not in text
        assert '井叔' in text and '乔舟' in text
    text=compile_sub3b_briefing(payload,{'chapter_slots':[{**detail,'plot_mission':detail['event_progression']}]})
    assert '侯三' not in text and '井叔' in text


def test_ordered_macro_changes_match_saved_book_without_flattening_other_updates():
    from nw.outline_calibration import merge_outline_updates
    book={'macro_events_and_schemes':'旧变化','text':'原稿'}
    revised=merge_outline_updates(book,{'macro_events_and_schemes':['停渡','河水涨','复航']})
    assert revised['macro_events_and_schemes']=='停渡；河水涨；复航'
    assert book['macro_events_and_schemes']=='旧变化'
    with pytest.raises(ValueError):
        merge_outline_updates(book,{'macro_events_and_schemes':['停渡',{'unsupported':'遗漏'}]})
    with pytest.raises(ValueError):
        merge_outline_updates(book,{'text':['不完整原稿']})
