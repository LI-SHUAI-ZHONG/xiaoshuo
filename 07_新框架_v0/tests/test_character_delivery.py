"""[FAKE] Character deliveries over the real job, prompt, versioned store and repair path."""
import json
from pathlib import Path
import re

import pytest

from nw.character_delivery import CAST_CARD_SPEC, COGNITION, CORE, SUPPORT, apply_supplements, validate_delivery
from nw.novel_flow import resume_job
from nw.novel_store import JobRequest, start_job
from nw.store import Store
from nw.story_state import adopt_story, current_head
from nw.substep_pipeline import SUB2B_CAST_PROMPT, compile_sub2b_briefing, validate_sub2a_world, validate_sub2b_cast
from nw.task_models import Budget
from nw.workflow_v2 import _active_cards
from six_step_fixture import RecordingModel, desktop_config, proposal
from story_fixture import baseline

FIX = Path(__file__).parents[1] / 'fixtures'


def inputs():
    example = json.loads((FIX/'character_delivery.json').read_text(encoding='utf8'))
    book = json.loads((FIX/'character_event_schedule.json').read_text(encoding='utf8'))
    book.pop('characters')
    book.pop('volumes')
    book.update(title='[FAKE] 星港', text='林川替母校夺回资格，祝遥选择自己带队参赛。', opening_hook='评级不识他的天赋',
                world_and_cast_needs='代表资格要求双方选定成绩归属', ending_direction='把排阵权交给学生', choice='以本名替原校报名', key_turns='决赛拒签',
                story_segments=[
                    dict(title='争回参赛权', volume_indices=[1, 2], event_ids=['M-021', 'M-022'],
                         story='林川从合租的训练场走进决赛。得知直送要让出成绩，他赢到择校权才敢拒签。'),
                    dict(title='让学生上场', volume_indices=[2, 3], event_ids=['M-023', 'M-024'],
                         story='林川想靠教课挣学费，学生却练不了他那一套。两人改过练法，学生终于能自己参赛。'),
                ],
                volume_roadmap=[
                    dict(volume_index=1, title='比赛1', opening_deadlock='个人租不起训练场', core_conflict='场地紧缺',
                         protagonist_journey='合租训练场', volume_climax='进入决赛',
                         story='林川与祝遥合租训练场，在那里练成两种武道，一路打到决赛。'),
                    dict(volume_index=2, title='比赛2', opening_deadlock='直送要让出成绩', core_conflict='成绩的归属',
                         protagonist_journey='夺回比赛资格', volume_climax='拒签后自筹学费',
                         story='林川拿下冠军，把成绩留给母校。没了资助，他要靠教课挣学费。'),
                    dict(volume_index=3, title='比赛3', opening_deadlock='学生没法兼练', core_conflict='谁决定排阵',
                         protagonist_journey='带队参赛', volume_climax='队员做主',
                         story='学生试出自己的练法。在分区赛上再遇祝遥，林川决定让学生自己排阵。'),
                ])
    direction = proposal('都市高武，竞技成长。', '评级只看单项，只有他能兼容不同星球的练法。',
                         '竞技决定代表资格，高武决定他的选择空间。','学费和故乡的比赛资格不能兼得。',
                         '从争取训练场到带出能独立参赛的学生。')
    plan = dict(contract_summary=direction, reader_promise='从误判到自主选择',core_selling_point='在不同星球学武',
                protagonist_daily_life_base='靠自费参赛的穷学生', protagonist_payoff_dna='肯试新练法却付不起场地费',
                story_drive_mode='从争取一块练习场到让母校培养的学生自己取得参赛资格',
                protagonist_want='保住母校的参赛权',combo_design_blueprint='高武、竞技', no_easy_exit='资助要求让渡成绩',
                core_conflict_direction='资助和本校参赛资格相斥', golden_finger='兼容两种星球的练法')
    world = {'world_cards':[dict(id='quota',title='代表资格',rule='比赛成绩只归一个星球',limits='冠军才能自主指定')]}
    return plan, book, world, example['2B'], example['2C']


def run_recorded(tmp_path, replies, *, cap=8192, natural=True, repair=False, mode='on'):
    model = RecordingModel(replies)
    config = desktop_config(tmp_path)
    if repair:
        model.name = 'offline_recording'
        object.__setattr__(config, 'provider', model.name)
    object.__setattr__(config,'substeps_mode',mode)
    object.__setattr__(config,'natural_briefing',natural)
    with Store(tmp_path/'trial',create=True,test_mode=True) as store:
        store.init_project('[FAKE] 星港')
        store.add_brief('[FAKE] 高武。林川在星港赛场选择自己的学校。','选择权在选手手里')
        adopt_story(store,baseline(),{})
        job = start_job(store,JobRequest('design',design_scope='book',budget=Budget(16,200000,cap),
                                         governance_inputs={'confirm_steps':{'story_cards':True}}))
        from cast_design_fixture import freeze_legacy_design
        if mode == 'on':
            freeze_legacy_design(store, job, model, config)
        result = resume_job(store,job.id,model,config)
        saved={row['card_id']:row['body'] for row in _active_cards(store,current_head(store,'main'))}
    return result, saved, model.calls


@pytest.mark.parametrize('cap,natural', [(8192,True),(4096,True),(4096,False)])
def test_original_columns_reach_real_requests_batches_and_cards(tmp_path,cap,natural):
    plan, book, world, people, relations = inputs()
    replies = [people] if cap > 4096 else [{'character_cards':[p]} for p in people['character_cards']]
    result, saved, calls = run_recorded(tmp_path, [plan,book,world,*replies,relations],cap=cap,natural=natural)
    assert result.step == 'sixstep:story_cards:confirm', result.reason
    assert len(calls) == 4+len(replies)
    for call in calls[3:-1]:
        assert all(re.search(r'\b' + k + r'\b',call[0]['content']) for k in CAST_CARD_SPEC)
        assert '带队的人' in call[-1]['content'] and '比赛成绩只归一个星球' in call[-1]['content']
    if len(replies)==2:
        assert '本批只制作 林川' in calls[3][-1]['content'] and '本批只制作 祝遥' in calls[4][-1]['content']
        assert people['character_cards'][0]['character_outline']['encounters'][0]['action'] in calls[4][-1]['content']
    for person in people['character_cards']:
        actor = saved[person['id']]
        for key, value in person.items():
            if value and key not in ('id', 'character_outline'):
                assert actor[key] == value, key
        for key in COGNITION:
            assert person[key] in calls[-1][-1]['content']
            assert actor[key]==person[key]
        assert actor['asymmetric_relations'][0]['knowledge_source']
        assert actor['arc_milestones'][-1]['stage'] == person['arc_milestones'][-1]['stage']
        assert actor['character_outline']['encounters'][1]['main_event_ids']==['M-022']
    assert saved['char_zhuyao']['character_outline']['encounters'][0]['thread']=='npc_zhou_team'
    from nw.cast_planning import batch_roster
    from nw.protagonist_schedule import MainSchedule
    from nw.substep_pipeline import compile_sub3c_rolling_briefing
    cards = [dict(kind='plot',card_id='book_outline',body=saved['book_outline'])]
    cards.extend(dict(kind='character',card_id=p['id'],body=saved[p['id']]) for p in people['character_cards'])
    stages = json.loads((FIX/'character_event_schedule.json').read_text(encoding='utf8'))['volumes'][0]['volume_stages']
    main = MainSchedule(cards).brief(2, stages, start=99, end=101)
    brief = compile_sub3c_rolling_briefing(dict(protagonist_events=main, volume_stages=stages,
                 character_arcs=batch_roster(cards,main,stages,99,101), start_chapter=99,end_chapter=101))
    assert all(p[k] in brief for p in people['character_cards'] for k in COGNITION)
    assert all(part in brief for part in ('M-022','X-02','P-ZY-01','T-14'))
    assert all(part not in brief for part in ('M-024','X-03','P-ZY-02','T-18'))


def test_combined_flow_accepts_same_cards_and_single_list_of_relations(tmp_path):
    _,book,world,people,relations = inputs()
    result, saved, calls = run_recorded(tmp_path,[book,{**world,**people,**relations}],mode='off')
    assert result.step == 'sixstep:story_cards:confirm', result.reason
    assert len(calls)==2 and 'resource_cognition' in calls[-1][0]['content']
    assert saved['char_linchuan']['asymmetric_relations'][0]['target_id']=='char_zhuyao'


@pytest.mark.parametrize('bad', ['names','lost_resource','empty_relations','identity_only'])
def test_incomplete_design_never_reaches_volume_or_confirmation(tmp_path,bad):
    plan, book, world, people, relations = inputs()
    if bad == 'empty_relations':
        relations={'character_relations':[]}
    elif bad == 'lost_resource':
        people['character_cards'][1].pop('resource_cognition')
    else:
        for row in people['character_cards']:
            for k in list(row):
                if k not in (('id','name','role') if bad=='identity_only' else ('id','name')):
                    row.pop(k)
    result, saved, calls=run_recorded(tmp_path,[plan,book,world,people,relations])
    assert result.status=='BLOCKED'
    assert result.step == ('sixstep:story_cards' if bad=='empty_relations' else 'sixstep:story_cards:sub2_cast')
    if bad=='lost_resource':
        assert '祝遥' in result.reason and 'resource_cognition' in result.reason
    assert len(calls)==(5 if bad=='empty_relations' else 4)
    assert 'char_linchuan' not in saved and 'char_zhuyao' not in saved


def test_one_missing_dimension_repairs_only_that_person(tmp_path):
    plan, book, world, people, relations=inputs()
    resource=people['character_cards'][1].pop('resource_cognition')
    extra={'character_supplements':[{'id':'char_zhuyao','resource_cognition':resource}]}
    result, saved, calls=run_recorded(tmp_path,[plan,book,world,people,extra,relations],repair=True)
    assert result.step=='sixstep:story_cards:confirm',result.reason
    assert len(calls)==6
    assert 'resource_cognition' in calls[4][-1]['content'] and 'character_supplements' in calls[4][-1]['content']
    assert saved['char_zhuyao']['resource_cognition']==resource
    assert saved['char_linchuan']['personal_key_events']==people['character_cards'][0]['personal_key_events']
    assert saved['char_zhuyao']['character_outline']['personal_events']==people['character_cards'][1]['character_outline']['personal_events']


def test_only_missing_fields_can_be_supplemented():
    rows=inputs()[3]['character_cards']
    for patch in ({'id':'char_linchuan','name':'旁人'}, {'id':'char_linchuan','want':'别的事'}, {'id':'unknown'}):
        with pytest.raises(ValueError):
            apply_supplements(rows,{'character_supplements':[patch]})


def test_cognition_is_more_than_placeholders_and_core_cannot_be_demoted():
    _, book, _, people, _ = inputs()
    hero, peer = people['character_cards']
    validate_delivery([hero,peer],book)
    for changes, message in [
        ({'resource_cognition':'待定'},'resource_cognition'),
        ({'goal_cognition':CAST_CARD_SPEC['goal_cognition']},'goal_cognition'),
        ({'character_tier':'supporting'},'分量'),
        ({'bound_atlas_id':'invented'},'图鉴'),
        ({k:'能看出对方的情况' for k in COGNITION},'五类认知'),
        ({'arc_milestones':[{'stage':'赛后'}]},'trigger'),
    ]:
        with pytest.raises(ValueError,match=message):
            validate_delivery([hero,dict(peer,**changes)],book,atlas=[])
    extra={k:peer[k] for k in SUPPORT}
    extra.update(id='tech',name='考务员',character_tier='supporting')
    validate_delivery([hero,peer,extra],book)
    assert len(set(CAST_CARD_SPEC)-{'personal_secret','character_outline'})==56
    assert set(CORE) < set(CAST_CARD_SPEC)


def test_more_than_one_genre_and_no_title_only_world():
    assert '值班员' in compile_sub2b_briefing({'brief':{'text':'职业推理悬疑'}},[])
    assert '星港' not in SUB2B_CAST_PROMPT
    with pytest.raises(ValueError,match='仅有标题'):
        validate_sub2a_world({'world_cards':[{'title':'修炼体系','id':'system'}]})
    tail = '只有冠军才可以自行决定成绩归属。'
    world = {'world_cards':[{'title':'资格','advancement_paths':['分区赛']*180+[tail]}]}
    validate_sub2a_world(world)
    assert tail in world['world_cards'][0]['advancement_paths']
    with pytest.raises(ValueError):
        validate_sub2b_cast({'character_cards':[{'id':'a','name':'甲','role':'执事'}]})


def test_ability_and_side_stories_beyond_old_truncation_reach_the_designer(tmp_path):
    plan, book,world,people,relations=inputs()
    plan.update(story_drive_mode='先自己练成，再让学生学会',ending_tone='各自带出一支队',
                core_mystery_and_symbol={'真相':'评级只能测单项'})
    book.update(golden_finger_tree={'paths':[f'练习{i}' for i in range(9)]+['最后一条须两人配合']},
                opening_arc_promise='先从误判中发现兼容的可能',
                sub_arcs=[{'title':f'学生{i}','trigger_and_person':f'第{i}个孩子',
                           'foreshadow_and_conflict':'他一直没能站稳。'*82+f'保留学生{i}的选择'} for i in range(10)])
    result, saved, calls=run_recorded(tmp_path,[plan,book,world,people,relations])
    assert result.step == 'sixstep:story_cards:confirm', result.reason
    outline=saved['book_outline']
    assert len(outline['sub_arcs']) == 10
    for fact in ('最后一条须两人配合','保留学生9的选择','先从误判中发现兼容的可能','评级只能测单项'):
        assert fact in str(outline)
        assert fact in calls[3][-1]['content']


def test_reader_discovery_is_not_assumed_from_ability_growth():
    from nw.substep_pipeline import normalize_chapter_card, SUB4B_SYNOPSIS_ADDENDUM
    growth={'gain':'能在重力场站稳'}
    assert 'reader_gains' not in normalize_chapter_card({'power_level_and_gain':growth})
    result=normalize_chapter_card({'power_level_and_gain':dict(growth,reader_gains='读者认出教练是旧队长')})
    assert result['reader_gains']=='读者认出教练是旧队长'
    assert '旧队长' not in result['chapter_payoff']
    assert 'reader_gains' in SUB4B_SYNOPSIS_ADDENDUM


def test_long_term_ambition_cannot_replace_the_persons_actual_current_goal():
    _,book,_,people,_=inputs()
    peer=people['character_cards'][1]
    assert peer.pop('want') and peer['high_value_pursuit']
    validate_sub2b_cast(people, complete=True)
    with pytest.raises(ValueError,match='want'):
        validate_delivery(people['character_cards'],book)
