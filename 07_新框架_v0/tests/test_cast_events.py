"""[FAKE] Joint outline -> staged encounter -> real 3B, 4A/4B, chapter and volume card persistence."""
from copy import deepcopy

import pytest

from nw.cast_events import (
    chapter_cast_ids, character_timeline, validate_chapter_events, validate_stages, volume_card_specs,
)
from nw.cast_planning import cast_handoff
from nw.novel_flow import resume_job
from nw.novel_store import JobRequest, start_job
from nw.store import Store
from nw.story_state import adopt_story, current_head
from nw.substep_pipeline import (
    compile_sub3b_briefing, compile_sub3c_rolling_briefing,
    merge_volume_outline_substeps, normalize_volume_outline,
)
from nw.task_models import Budget
from nw.workflow_v2 import _active_cards, _volume_cast_character
from six_step_fixture import DIRECTION, RecordingModel, desktop_config
from story_fixture import baseline


def role(cid: str, action: str, mode: str = '在场', **extra: str) -> dict:
    return {'cast_id': cid, 'action': action, 'mode': mode, **extra}


def event(*people: dict, key: str = 'vote') -> dict:
    return {'event_id': key, 'title': '联署表决', 'participants': list(people)}


def chapter(n: int, *events: dict) -> dict:
    return {'chapter_index': n, 'title': f'[FAKE] 表决{n}', 'cast_events': list(events),
            'event_progression': '小任承认自己替不识字的船户签了字，码头决定重审原先不许申辩的夜航禁令。老船户能不能投票，要看契约还算不算数。',
            'protagonist_active_task': '为船户争取表决权', 'chapter_gain_or_shift': '旧契可以认领'}


def fixture() -> tuple[list[dict], dict, dict]:
    cards = []
    for cid, name, tier, goal, basis, choice in (
        ('ren', '小任', 'protagonist', '让船户自己签字', '冒签的经手人需到场说明', '承认是自己冒签'),
        ('qiao', '老乔', 'core', '追回旧船', '只有他的旧船契还在', '拿出自己的旧契作证'),
    ):
        encounter = dict(event_id='vote', stage='夜航封禁', basis=basis, action=choice, effect='按船次重核')
        outline = dict(story=goal + '。' + choice, objective=goal, encounters=[encounter], outlook='留在船厂教徒弟')
        cards.append({'card_id': cid, 'kind': 'character', 'body': {
            'name': name, 'role': '值夜员' if cid == 'ren' else '船户',
            'character_tier': tier, 'want': goal, 'character_outline': outline}})
    stage = {'title': '夜航表决', 'chapter_range': '1-3', 'protagonist_journey': '船户追认被取消的表决权。',
             'cast_events': [event(role('ren', '承认代签'), role('qiao', '取回船契投票'))]}
    volume = {'title': '[FAKE] 第1卷', 'goal': '恢复夜航', 'ending_shift': '给船户发新契', 'volume_stages': [stage]}
    rows = [
        chapter(1, event(role('ren', '争取延期表决'), role('qiao', '在船厂找到存根', '场外'))),
        chapter(2, event(role('ren', '请求核验'), role('qiao', '只替亲历的事作证', entry='首次'))),
        chapter(3, event(role('ren', '重查票权'), role('qiao', '投票后回船厂', departure='暂离',
                                                         destination='去北岸造新船', return_if='徒弟试航'))),
    ]
    return cards, volume, {'detailed_chapters': rows}


@pytest.mark.parametrize("rolling,with_arc", [(False, False), (True, False), (False, True), (True, True)])
def test_design_requests_and_saved_chapter_keep_the_same_encounter_across_volumes(
        tmp_path, rolling: bool, with_arc: bool) -> None:
    cards, v, batch = fixture()
    # One private event can be offstage now and cause an encounter later.
    for c in cards:
        oid = 'P-' + c['card_id'] + '-01'
        outline = c['body']['character_outline']
        task = '拿回失传的黄契' if c['card_id'] == 'qiao' else '向码头争取陈情机会'
        outline['personal_events'] = [dict(event_id=oid, stage='联署前', action=task, effect='有了表决资格')]
        outline['encounters'][0].update(event_id='X-01', personal_event_ids=[oid], volume_index=1)
    main = v['volume_stages'][0]
    main['cast_events'][0]['event_id'] = 'X-01'
    works = [dict(event_id='P-ren-01', kind='personal', participants=[role('ren','请求陈情')]),
             dict(event_id='P-qiao-01', kind='personal', participants=[role('qiao','在船厂找到存根','场外')])]
    main['cast_events'] = [*deepcopy(works), *main['cast_events']]
    batch['detailed_chapters'][0]['cast_events'] = works
    contact = dict(id='pier', role='渡口司秤', location='渡口', function='查对过磅联',
                   knowledge_source='留存的称量副联', knowledge_scope='手里还有一张未入册的底单',
                   disclosure='当天有两船过磅')
    batch['detailed_chapters'][0]['transient_l3_cast'] = [contact]
    batch['new_l2_cast'] = [dict(id='weigh', name='关师傅', role='过磅行东家',
                                 knowledge_scope='代验人名单', knowledge_source='行内留档',
                                 world_binding='受雇船行', resources_held='船行钥匙')]
    for dc in batch['detailed_chapters'][1:]:
        dc['cast_events'][0]['event_id'] = 'X-01'
    contract = {'contract_summary': DIRECTION, 'reader_promise': '船户自己决定归路',
                'protagonist_daily_life_base': '靠码头值夜费过日子', 'protagonist_payoff_dna': '熟悉旧契却从未亲自行船',
                'story_drive_mode': '从替船户签字到让船户自己取得表决权',
                'combo_design_blueprint': '码头群像与职业悬疑', 'protagonist_want': '为船户争取签字权',
                'core_conflict_direction': '谁有权签字', 'core_selling_point': '船户自证清白',
                'no_easy_exit': '小任是唯一在假票上签了字的人'}
    book = {'title': '[FAKE] 码头记事', 'text': '小任替船户冒签，老乔最后拿船契作证。',
            'key_turns': '老乔找回签过字的旧契', 'choice': '小任承认代签，接受重新表决',
            'opening_hook': '小任被撤职', 'ending_direction': '夜航由船户联署',
            'story_segments': [{'title': '重开夜航', 'story': '老乔交出旧契，船户联署后小任才有机会试航。',
                                'volume_indices': [1, 2], 'event_ids': ['M-001', 'M-002']}],
            'volume_roadmap': [{'volume_index': i, 'title': f'卷{i}', 'opening_deadlock':'码头封禁',
                                'story': '小任替船户争回签字权。' if i == 1 else '小任与渡口司秤复核船重，陪徒弟验船，赶在春汛前试航。',
                                 'core_conflict':'代签能否作数', 'protagonist_journey':'重开夜航', 'volume_climax':'船户联名取得夜航权'} for i in (1, 2)],
            'world_and_cast_needs': '投票资格随船走', 'protagonist_name': '小任',
            'core_cast': [{'id': c['card_id'], 'name': c['body']['name'], 'role': c['body']['role'],
                           'appear_stage': '第一卷', 'story_function': c['body']['want'], 'encounter_ids':['X-01']} for c in cards]}
    book['protagonist_events'] = [
        dict(event_id='M-001',time_id='T-01',volume_index=1,stage='停航期',goal='恢复表决权',
             action='替不能签字的船户申辩',effect='旧契能作证',encounter_ids=['X-01']),
        dict(event_id='M-002',time_id='T-02',volume_index=2,stage='春汛前',goal='让徒弟安全试航',
             action='检验船身密封',effect='同意开航',encounter_ids=['X-02'])]
    v['volume_stages'][0].update(main_event_ids=['M-001'],time_id='T-01')
    third_assignment = {'chapter_index': 3, 'mission': '码头凭船次重核，老乔回船厂。', 'event_ids': ['X-01']}
    v['chapter_splits'] = [
        {'chapter_index': 1, 'mission': '小任请码头暂缓表决，老乔赶去船厂找存根。', 'event_ids': ['P-ren-01', 'P-qiao-01']},
        {'chapter_index': 2, 'mission': '老乔凭黄契出面作证。', 'event_ids': ['X-01']},
    ]
    if not rolling:
        v['chapter_splits'].append(third_assignment)
    world = {'world_outline':'船行由船户依契推举，夜航权归各家表决。', 'world_secrets':[],
             'world_cards': [{'id': 'rule', 'title': '表决', 'rule': '船户实名', 'text': '旧契也有表决权。'}]}
    from cast_design_fixture import enrich_cast, ferry_relations
    cast = {'character_cards': [enrich_cast({'id': c['card_id'], **c['body']}) for c in cards]}
    from cast_design_fixture import split_cast
    initial, ties, development = split_cast(cast['character_cards'], ferry_relations())
    truth = '船东暗中收买了封港令的签发人'
    private = '老乔知道存根由提调借走'
    disclosed = '存根调阅单上有提调的私印'
    public_history = '表决权原属渡口修堤出资人'
    world['world_cards'][0].update(history=public_history, public_crisis='夜航停运三个月')
    world['world_secrets'] = [dict(id='S1', world_id='rule', signs='调阅簿缺页', known_by='保管人只知道谁借走存根',
                                   condition='取得付款凭据', truth=truth)]
    initial['secret_knowledge'] = [dict(secret_id='S1', character_id='qiao', knowledge=private, source='亲自经手')]
    refs = [dict(world_card='rule', field='history')]
    book['protagonist_events'][0].update(secret_ids=['S1'], world_refs=refs)
    v['volume_stages'][0]['secret_ids'] = ['S1']
    v['chapter_splits'][1]['world_reveals'] = [
        dict(secret_id='S1', character_id='ren', knowledge=disclosed, source='老乔出示副本')]

    development['character_outline_updates'][1]['character_outline']['encounters'][0]['basis'] = '联署人中只有他能拿出失传的黄契'
    direct = {'pov': 'ren', 'characters': ['ren'], 'knowledge_boundary': '小任没有去船厂'}
    script = {'pov': 'ren', 'title': '旧契', 'chapter_synopsis':'小任请延迟投票。',
              'chapter_script':[{'scene_header':'渡口','action_and_natural_turn':'小任独自承担了冒签的责任。'}]}
    script['chapter_script'][0]['transient_cast_ids'] = ['pier']
    script['new_promises'] = [dict(id='missing_copy', title='渡口底单', setup='渡口只记了两条船',
                                    payoff='船行漏记了第三船', due='第4章', cast_ids=['pier'], event_ids=['X-02'])]
    config = desktop_config(tmp_path)
    object.__setattr__(config, 'natural_briefing', rolling)
    object.__setattr__(config, 'substeps_mode', 'on')
    if rolling:
        third = batch['detailed_chapters'].pop()
    plans = [v]
    if with_arc:
        book['sub_arcs'] = [dict(id='A1', title='联署旧契', volume_indices=[1], cast_ids=['qiao', 'ren'],
                                  event_ids=['X-01'], main_event_ids=['M-001'])]
        overview = {k: val for k, val in v.items() if k != 'chapter_splits'}
        branch = dict(id='A1', title='联署旧契', arc_status='收束', resolution='旧契复核已经办结',
                      passages=[dict(story='老乔独自查找旧船存根。', phase='查契', pace='略述',
                                     cast_ids=['qiao'], event_ids=['P-qiao-01']),
                                dict(story='老乔凭旧契作证，船户恢复表决权。', phase='作证', pace='重点',
                                     event_ids=['X-01'], main_event_ids=['M-001'], cast_ids=['ren', 'qiao'])])
        v['chapter_splits'][1].update(phase='出证', pace='重点展开')
        third_assignment.update(phase='复核', pace='收尾')
        arranged = dict(v, arc_schedule=[dict(passage_id='A1.1', chapters=[1]),
                                         dict(passage_id='A1.2', chapters=[2, 3])])
        plans = [overview, branch, arranged]
    provider = RecordingModel([contract, world, initial, ties, book, development, *plans, batch, direct, script])
    with Store(tmp_path/'book', create=True, test_mode=True) as store:
        store.init_project('[FAKE] 码头记事')
        store.add_brief('[FAKE] 船户的表决权', '第三人称')
        adopt_story(store, baseline(), {})
        job = start_job(store, JobRequest('design', design_scope='book', budget=Budget(16, 220000, 8192)))
        result = resume_job(store, job.id, provider, config)
        assert result.status == 'DONE', (result.step, result.reason, len(provider.calls))
        active = _active_cards(store, current_head(store, 'main'))
        saved = {c['card_id']: c['body'] for c in active}
        if with_arc:
            assert len(provider.calls) == 12
            for call in provider.calls[7:9]:
                packet = call[-1]['content']
                assert 'M-001' in packet and 'X-01' in packet and truth in packet and public_history in packet
            assert '老乔独自查找旧船存根。' in provider.calls[9][-1]['content']
            assert '旧契复核已经办结' not in provider.calls[9][-1]['content']
            assert saved['chapter_1']['arc_passage_ids'] == ['A1.1']
            assert saved['chapter_1']['sub_arc_ids'] == ['A1'] and saved['chapter_1']['phase'] == '查契'
            assert saved['volume_1']['detailed_chapters'][0]['cast_ids'] == ['qiao']
            assert saved['volume_1']['detailed_chapters'][1]['arc_passage_ids'] == ['A1.2']
            assert saved['volume_1']['detailed_chapters'][1]['phase'] == '出证'
            # Apply all original assertions to the same stages, excluding the two new 3A requests.
            design_calls = provider.calls[:7] + provider.calls[9:]
        else:
            design_calls = provider.calls
        assert saved['qiao']['first_appear_chapter'] == 2
        assert saved['book_outline']['protagonist_events'][0]['event_id']=='M-001'
        assert saved['qiao']['character_outline']['encounters'][0]['main_event_ids']==['M-001']
        assert saved['chapter_1']['main_event_ids']==['M-001'] and saved['chapter_1']['time_id']=='T-01'
        assert 'M-001' in design_calls[6][-1]['content'] and '检验船身密封' not in design_calls[6][-1]['content']
        assert saved['chapter_1']['characters'] == ['ren']
        assert saved['volume_1']['detailed_chapters'][0]['transient_l3_cast'][0]['id'] == 'pier'
        assert 'pier' not in saved
        assert saved['missing_copy']['cast_ids'] == ['pier'] and saved['missing_copy']['event_ids'] == ['X-02']
        assert saved['chapter_1']['transient_l3_cast'][0]['name'] == '渡口司秤'
        assert saved['scene_ch1_1']['transient_l3_cast'][0]['disclosure'] == '当天有两船过磅'
        assert saved['weigh']['world_binding'] == '受雇船行' and saved['weigh']['resources_held'] == '船行钥匙'
        assert '行内留档' in saved['weigh']['knowledge_scope']
        assert saved['chapter_1']['cast_events'][1]['participants'][0]['mode'] == '场外'
        assert saved['book_outline']['core_cast'][1]['encounter_ids'] == ['X-01']
        shared = saved['volume_1']['detailed_chapters'][1]['cast_events'][0]
        assert shared['event_id'] == 'X-01' and shared['kind'] == 'encounter'
        assert [p['personal_event_ids'] for p in shared['participants']] == [['P-ren-01'], ['P-qiao-01']]
        assert 'P-qiao-01' in design_calls[6][-1]['content']
        assert saved['volume_1']['detailed_chapters'][1]['cast_events'][0]['participants'][1]['basis'] == '联署人中只有他能拿出失传的黄契'
        assert len(design_calls) == 10
        opening = saved['book_outline']['opening_design']
        requests = ['\n'.join(m['content'] for m in call) for call in design_calls]
        assert [i for i, request in enumerate(requests) if truth in request] == [4, 5, 6]
        assert '留存的称量副联' in requests[8] and '手里还有一张未入册的底单' in requests[8]
        assert '当天有两船过磅' in requests[9] and 'transient_cast_ids' in requests[9]
        assert '手里还有一张未入册的底单' not in requests[9]
        assert '调阅簿缺页' in requests[2] and 'secret_knowledge' in requests[2]
        assert private in requests[3] and private in requests[7]
        assert disclosed in requests[7] and '第2章 S1 ren' in requests[7]
        assert saved['rule']['public_crisis'] == '夜航停运三个月'
        assert saved['volume_1']['detailed_chapters'][0]['world_refs'] == refs
        for i in (6, 7, 8, 9):
            assert public_history in requests[i], i
        for i in (8, 9):
            assert private not in requests[i] and disclosed not in requests[i]

        assert 'character_outline' not in opening['character_cards'][1]
        assert '担心害他丢船' in design_calls[4][-1]['content']
        assert 'M-001' in design_calls[5][-1]['content']
        for index in (6, 7):
            assert '联署人中只有他能拿出失传的黄契' in design_calls[index][-1]['content']
            assert 'cast_events' in design_calls[index][0]['content']
        assert '在船厂找到存根' in design_calls[8][-1]['content']
        if rolling:
            # The ordinary fake provider intentionally skips 3C. This offline recording
            # replays the same design calls including the automatic continuation.
            third['cast_events'][0]['participants'].append(
                role('trainee','替父申诉',basis='父亲旧契属于本次联署范围'))
            replay = RecordingModel([{'chapter_splits': [third_assignment]}, {'detailed_chapters':[third], 'new_l2_cast':[
                {'id':'trainee','name':'小石','role':'学徒','appear_stage':'表决结束前'}]},
                dict(direct, characters=['ren','qiao']),
                dict(script, title='联署', chapter_script=[{'action_and_natural_turn':'老乔替自己亲历的事作证。'}])])
            replay.name = 'offline_recording'
            job = start_job(store, JobRequest('design', design_scope='chapter', budget=Budget(10,180000,8192)))
            replay_config = deepcopy(config)
            replay_config.provider = replay.name
            result = resume_job(store, job.id, replay, replay_config)
            assert result.status == 'DONE', (result.step, result.reason, len(replay.calls))
            assert len(replay.calls) == 4 and '只替亲历的事作证' in replay.calls[0][-1]['content']
            assert '只替亲历的事作证' in replay.calls[1][-1]['content']
            assert third_assignment['mission'] in replay.calls[1][-1]['content']
            assert truth in replay.calls[0][-1]['content']
            for call in replay.calls[1:]:
                assert truth not in call[-1]['content']
                assert disclosed in call[-1]['content'] and public_history in call[-1]['content']
            active = _active_cards(store, current_head(store, 'main'))
            rolled = {c['card_id']:c['body'] for c in active}
            assert rolled['trainee']['first_appear_chapter'] == 3
            for call in replay.calls[-2:]:
                assert '船行漏记了第三船' not in call[-1]['content']
            assert rolled['volume_1']['detailed_chapters'][2]['present_cast_ids']==['ren','qiao','trainee']
            assert rolled['chapter_2']['characters']==['ren','qiao']
            assert 'M-001' in replay.calls[1][-1]['content'] and 'M-002' not in replay.calls[1][-1]['content']
            assert rolled['chapter_2']['main_event_ids']==['M-001']
            assert rolled['chapter_2']['cast_events'][0]['participants'][1]['personal_event_ids']==['P-qiao-01']
            assert rolled['volume_1']['detailed_chapters'][:2] == saved['volume_1']['detailed_chapters']
        # Separate volume job, same branch. Retain first global appearance, derive latest volume's opening.
        ev = event(role('ren', '验船'), role('qiao','带徒弟过江', entry='再入', basis='徒弟试航需检验'), key='X-02')
        stage = {'chapter_range':'4-4', 'title':'试航', 'protagonist_journey':'小任查验新船。', 'cast_events':[ev]}
        promoted = dict(id='pier', name='刘秤', previous_name='渡口司秤', character_tier='core',
                        role='渡口司秤', resources_held='原始磅单', story_connection='旧联可以核定试航载重')
        ev['participants'].append(role('pier', '交付原始磅单', basis='司秤须在开航前核准载重'))
        other = RecordingModel([dict(v, volume_stages=[stage], volume_l2_cast=[promoted], chapter_splits=[
            {'chapter_index':4, 'mission':'小任验船后同意老乔带徒弟试航。'}]), {'detailed_chapters':[chapter(4, ev)]}])
        job = start_job(store, JobRequest('design', design_scope='volume', budget=Budget(6, 120000, 8192)))
        result = resume_job(store, job.id, other, config)
        assert result.status == 'DONE', (result.step, result.reason)
        assert all(truth not in call[-1]['content'] for call in other.calls)
        assert '去北岸造新船' in other.calls[0][-1]['content'] and '徒弟试航' in other.calls[1][-1]['content']
        active = _active_cards(store, current_head(store, 'main'))
        assert next(c['body'] for c in active if c['card_id']=='qiao')['first_appear_chapter'] == 2
        assert '渡口司秤' in other.calls[0][-1]['content'] and 'pier' in other.calls[0][-1]['content']
        assert '原始磅单' in other.calls[1][-1]['content']
        assert '留存的称量副联' in other.calls[1][-1]['content']
        later = {c['card_id']: c['body'] for c in active}
        assert later['pier']['character_tier'] == 'core' and later['pier']['name'] == '刘秤'
        assert '渡口司秤' in later['pier']['appellations'] and later['pier']['first_appear_chapter'] == 1
        assert later['chapter_1'] == saved['chapter_1'] and '刘秤' not in str(later['chapter_1'])
        from argparse import Namespace
        from nw.novel_cli import dispatch
        timeline = dispatch(store, Namespace(command='cards', action='timeline', id='老乔', branch='main'))
        assert timeline['cast_id'] == 'qiao' and timeline['head']['branch_id']=='main'
        shared_event = dispatch(store, Namespace(command='cards', action='event', id='X-01', branch='main'))
        assert shared_event['related_event_ids'] == ['M-001','P-qiao-01','P-ren-01']
        main_event = dispatch(store, Namespace(command='cards', action='event', id='M-001', branch='main'))
        assert main_event['kind']=='protagonist' and 'X-01' in main_event['related_event_ids']
        assert {x['position'] for x in main_event['chapters']} == {1,2,3}
        assert main_event['scenes'][0]['source'] == 'scene_ch1_1'
        assert main_event['scenes'][0]['present_cast_ids'] == ['ren']
        assert [s['chapter_index'] for s in timeline['scenes']] == ([2] if rolling else [])
        period = dispatch(store, Namespace(command='cards', action='event', id='T-01', branch='main'))
        assert period['kind'] == 'period' and period['scenes'] == main_event['scenes']
        assert [row['position'] for row in shared_event['chapters']] == [2, 3]
        personal = dispatch(store, Namespace(command='cards', action='event', id='P-qiao-01', branch='main'))
        assert personal['related_event_ids'] == ['X-01'] and personal['chapters'][0]['position'] == 1
        assert personal['chapters'][0]['participants'][0]['mode'] == '场外'
        assert timeline['first_in_volume'] == {'volume_1':2, 'volume_2':4}
        assert [p['kind'] for p in timeline['chapters']] == ['personal','encounter','encounter','encounter']
        assert timeline['chapters'][1]['personal_event_ids'] == ['P-qiao-01']
        assert not timeline['onstage'] and [row['position'] for row in timeline['chapters']] == [1,2,3,4]


def test_ongoing_cast_from_2b_across_3b_and_3c() -> None:
    cards, story, batch = fixture()
    validate_stages(story, cards)
    rows = batch['detailed_chapters']
    validate_chapter_events({'detailed_chapters': rows[:2]}, story, cards)
    assert rows[0]['present_cast_ids'] == ['ren'] and rows[1]['present_cast_ids'] == ['ren','qiao']
    assert rows[1]['cast_events'][0]['participants'][1]['basis'] == '只有他的旧船契还在'
    merged = merge_volume_outline_substeps(story, {'detailed_chapters': rows[:2]})
    validate_chapter_events({'detailed_chapters': rows[2:]}, merged, cards, rolling=True)
    assert 'basis' not in rows[2]['cast_events'][0]['participants'][1]
    msg = compile_sub3c_rolling_briefing(dict(merged, start_chapter=3, end_chapter=3,
                                             remaining_planned_chapters=rows[1:2]))
    assert '只替亲历的事作证' in msg and '只有他的旧船契还在' in msg
    assert 'vote' in msg and '取回船契投票' in msg
    assert chapter_cast_ids(rows[-1]) == ['ren','qiao']


def test_one_chapter_many_events_and_flat_example() -> None:
    first = event(role('ren','等投票'), role('qiao','联名人', '提及'))
    second = event(role('qiao','回船厂','场外'), role('ren','主持表决'), key='ship')
    rows = [chapter(1, first, second), {**chapter(2), **first}]
    del rows[1]['cast_events']
    normalized = normalize_volume_outline({'detailed_chapters':rows})['detailed_chapters']
    assert [c['present_cast_ids'] for c in normalized] == [['ren'], ['ren']]
    assert normalized[0]['cast_events'] == [first,second]
    assert normalized[1]['cast_events'][0]['participants'][1]['mode'] == '提及'
    assert chapter_cast_ids({'present_cast_ids': 'ren、qiao'}) == ['ren', 'qiao']


@pytest.mark.parametrize(('case','message'), [
    ('no_actor','未知人物'), ('no_basis','basis'), ('retired','永久退场'), ('dead','已故'),
    ('silent_drop','漏排'), ('no_assignment','缺 cast_events'), ('skip','连续排列'),
    ('mention','出场名单与事件不符'), ('again','本次回来的依据'), ('duplicate', '重复')])
def test_unexplained_entry_or_lost_assignment_is_identified(case: str, message: str) -> None:
    cards, story, packet = fixture()
    validate_stages(story,cards)
    rows = packet['detailed_chapters']
    actors = rows[1]['cast_events'][0]['participants']
    if case in ('dead', 'retired'):
        cards[1]['body']['lifecycle_status'] = case
    if case == 'no_actor':
        actors[1]['cast_id'] = 'ghost'
    if case == 'no_basis':
        rows[1]['cast_events'][0]['event_id'] = 'unrelated'
    if case == 'silent_drop':
        for r in rows[1:]:
            r['cast_events'][0]['participants'][1]['mode'] = '提及'
    if case == 'no_assignment':
        rows[0].pop('cast_events')
    if case == 'skip':
        rows.pop(1)
    if case == 'mention':
        rows[0]['present_cast_ids'] = ['ren','qiao']
    if case == 'again':
        actors[1]['departure'] = '暂离'
    if case == 'duplicate':
        rows[1]['cast_events'].append(deepcopy(rows[1]['cast_events'][0]))
    with pytest.raises(ValueError, match=message):
        validate_chapter_events(packet, story, cards)


def test_new_actor_not_active_until_introduced_and_rolling_spec_persisted() -> None:
    cards, story, packet = fixture()
    validate_stages(story,cards)
    person = {'id':'trainee', 'name':'石头', 'role':'学徒', 'appear_stage':'试航', 'own_errand':'接回自家的船'}
    pending = _volume_cast_character(person, 2)
    assert 'first_appear_chapter' not in pending and pending['lifecycle_status']=='unintroduced'
    assert pending['first_appear_stage'] == '试航'
    packet['new_l2_cast'] = [person]
    packet['detailed_chapters'][2]['cast_events'][0]['participants'].append(
        role('trainee','代父投票',basis='他接手的旧船也在被查之列'))
    validate_chapter_events(packet, story, cards, rolling=True)
    vol = {**story, **packet, 'volume_l2_cast':[person]}
    specs = volume_card_specs(cards, 'volume_1', vol, 1)
    saved = {cid:b for cid, kind, b in specs if kind=='character'}
    assert saved['trainee']['first_appear_chapter']==3 and saved['qiao']['first_appear_chapter']==2
    msg = compile_sub3b_briefing({'character_arcs':[dict(c['body'], id=c['card_id']) for c in cards]}, vol)
    assert '试航' in msg and '第?章' not in msg and 'qiao' in msg


def test_handoff_distinguishes_actual_mentions_from_planned_action() -> None:
    cards, story, packet = fixture()
    cards.append({'card_id':'volume_1','kind':'volume','body':{**story,**packet}})
    hist = {'onstage':{'qiao':[2]}, 'mentioned':{'qiao':[3]}, 'unverified_chapters':[1]}
    ref = cast_handoff(cards,hist,before=4)
    assert '最早第2章' in ref and '曾被提及 最近第3章' in ref
    assert '原排期 第3章' in ref and '徒弟试航' in ref
    assert '去北岸造新船' not in cast_handoff(cards,hist,before=3)
    assert character_timeline(cards,'qiao',hist)['onstage'] == [2]


@pytest.mark.parametrize('case', ['wrong_owner', 'unknown', 'confusion', 'early', 'missing', 'reused'])
def test_two_series_do_not_introduce_someone_by_accident(case: str) -> None:
    cards, story, packet = fixture()
    person = cards[1]['body']['character_outline']
    person['personal_events'] = [{'event_id':'P-qiao-01', 'stage':'联署之前', 'action':'找回旧船契',
                                  'effect':'可以申诉', 'volume_index':1}]
    person['encounters'][0]['personal_event_ids'] = ['P-qiao-01']
    phase = story['volume_stages'][0]
    if case == 'missing':
        with pytest.raises(ValueError, match='漏排'):
            validate_stages(story, cards, volume_index=1)
        return
    personal = event(role('qiao','回乡找契', '场外'), key='P-qiao-01')
    phase['cast_events'].append(personal)
    validate_stages(story, cards, volume_index=1)
    rows = packet['detailed_chapters']
    rows[0]['cast_events'].append(deepcopy(personal))
    shared = rows[1]['cast_events'][0]
    if case == 'wrong_owner':
        shared['participants'][0]['personal_event_ids'] = ['P-qiao-01']
    if case == 'unknown':
        shared['participants'][1]['personal_event_ids'] = ['P-qiao-02']
    if case == 'confusion':
        rows[0]['cast_events'][1]['kind'] = 'encounter'
    if case == 'early':
        phase['cast_events'].pop()
        story['volume_stages'].append({'chapter_range': '4-5', 'cast_events':[personal]})
    if case == 'reused':
        rows[0]['cast_events'][1]['participants'][0]['cast_id'] = 'ren'
    with pytest.raises(ValueError, match='个人事件|交会时机'):
        validate_chapter_events(packet, story, cards)


def test_edit_stays_on_the_selected_event_and_chapter_keeps_exit() -> None:
    from nw.volume_editing import apply_volume_edits
    cards, story, packet = fixture()
    old = story['volume_stages'][0]
    revised = deepcopy(old['cast_events'])
    revised[0]['participants'][1].update(departure='暂离', destination='回乡修船')
    changed = apply_volume_edits(story, {'edits':[dict(stage=1, original='船户', replacement='老乔',
                                                       cast_events=revised)]})
    assert 'departure' not in old['cast_events'][0]['participants'][1]
    validate_stages(changed, cards)
    broken = deepcopy(packet)
    broken['detailed_chapters'][2]['cast_events'][0]['participants'][1].pop('departure')
    with pytest.raises(ValueError, match='离场'):
        validate_chapter_events(broken, changed, cards)
    validate_chapter_events(packet, changed, cards)


def test_stargate_example_validates_personal_events_and_cross_volume_return() -> None:
    import json
    from pathlib import Path
    from nw.cast_outline_design import validate_cast_outlines
    from nw.cast_events import event_schedule
    sample = json.loads((Path(__file__).parents[1] / 'fixtures' / 'character_event_schedule.json').read_text(encoding='utf8'))
    validate_cast_outlines(sample, sample['characters'], required=True)
    cards = [{'card_id':c['id'], 'kind':'character','body':c} for c in sample['characters']]
    cards.insert(0, {'card_id':'book_outline','kind':'plot','body':sample})
    for volume in sample['volumes']:
        index = volume['volume_index']
        validate_stages(volume, cards, volume_index=index)
        validate_chapter_events(volume, volume, cards)
        saved = normalize_volume_outline(volume)
        assert [r['cast_events'] for r in saved['detailed_chapters']] == [
            r['cast_events'] for r in volume['detailed_chapters']]
        cards.append({'kind':'volume','card_id':f'volume_{index}','body':saved})
    z = character_timeline(cards,'char_zhuyao')
    assert [r['position'] for r in z['chapters'] if r['mode']=='在场'] == [97,99,100,101,104]
    assert [r['position'] for r in z['chapters'] if r['mode']=='场外'] == [96,103]
    assert [r['position'] for r in z['chapters'] if r['mode']=='提及'] == [98]
    main = event_schedule(cards,'M-022')
    assert [row['position'] for row in main['chapters']] == [98,99,100,101]
    assert main['protagonist_event']['time_id'] == 'T-16'
    assert 'X-02' in main['related_event_ids']
    assert [row['position'] for row in event_schedule(cards,'M-023')['chapters']] == [102]
    final = event_schedule(cards,'X-02')
    assert [row['position'] for row in final['chapters']] == [99,100,101]
    assert final['chapters'][-1]['participants'][1]['departure']=='暂离'
    comeback = event_schedule(cards,'X-03')
    assert 'P-ZY-02' in comeback['related_event_ids']
    assert comeback['chapters'][0]['participants'][1]['entry']=='再入'


@pytest.mark.parametrize('where', ['biography', 'volume'])
def test_keep_backstory_without_scheduling_a_visit(where: str) -> None:
    cards, story, packet = fixture()
    previous = dict(event_id='P-qiao-02', volume_index=1, stage='封禁前', action='替东家修船', effect='获准保管副联')
    cards[1]['body']['character_outline']['personal_events'] = [previous]
    if where == 'biography':
        previous['placement'] = 'background'
    else:
        story['background_event_ids'] = ['P-qiao-02']
    validate_stages(story, cards, volume_index=1)
    validate_chapter_events(packet, story, cards)
    assert previous['action'] == '替东家修船'
    assert all(ev['event_id'] != 'P-qiao-02' for row in packet['detailed_chapters'] for ev in row['cast_events'])
    story['background_event_ids'] = ['M-001']
    with pytest.raises(ValueError, match='background_event_ids'):
        validate_stages(story, cards, volume_index=1)
    story['background_event_ids'] = ['P-qiao-02']
    packet['detailed_chapters'][0]['cast_events'].append(event(role('qiao', '修船'), key='P-qiao-02'))
    with pytest.raises(ValueError, match='只作背景'):
        validate_chapter_events(packet, story, cards)


def test_clue_follows_the_contact_or_the_event_without_revealing_her_answer() -> None:
    from nw.director_handoff import chapter_promise_scope, promise_brief
    clue = dict(id='slip', cast_ids=['keeper'], event_ids=['X-05'], title='供衣人名册',
                setup='只收本地布票', payoff='掌柜替王府代购', due='第9章')
    def brief(ch, **step):
        data = dict(chapter_index=ch, active_promises=[clue], current_detailed_chapter=step)
        return promise_brief(chapter_promise_scope(data))
    assert not brief(3, present_cast_ids=['traveller'])
    for text in (brief(4, transient_l3_cast=[dict(id='keeper')]),
                 brief(5, cast_events=[dict(event_id='X-05')]),
                 brief(6, present_cast_ids=['keeper'])):
        assert clue['setup'] in text and clue['payoff'] not in text and clue['title'] not in text
    assert clue['payoff'] in brief(9, present_cast_ids=['keeper'])


def test_same_volume_promotion_does_not_move_original_plan_on_replay() -> None:
    volume = dict(volume_l2_cast=[dict(id='porter', name='石青', character_tier='core')],
                  detailed_chapters=[dict(chapter_index=1, transient_l3_cast=[dict(id='porter', role='脚夫')]),
                                     chapter(3, event(role('porter', '验货')))])
    specs = volume_card_specs([], 'volume_1', volume, 1)
    cards = [dict(card_id=cid, kind=kind, body=body) for cid, kind, body in specs]
    assert cards[1]['body']['first_appear_chapter'] == 1
    assert len(volume_card_specs(cards, 'volume_1', volume, 1)) == 1


def test_an_earlier_private_cause_can_matter_to_a_different_volume_without_an_early_encounter() -> None:
    from nw.protagonist_schedule import MainSchedule, scope_profiles
    cards, story, packet = fixture()
    cards.append(dict(kind='plot', card_id='book_outline', body=dict(protagonist_events=[
        dict(event_id='M-001', time_id='T-1', volume_index=1, encounter_ids=['vote', 'X-old']),
        dict(event_id='M-002', time_id='T-2', volume_index=2, encounter_ids=['X-02'])])))
    earlier = dict(event_id='P-qiao-01', volume_index=1, time_id='T-1', main_event_ids=['M-002'],
                   stage='封禁前', action='补交试航船税', effect='旧税票能佐证船籍')
    old = dict(event_id='X-old', placement='background', volume_index=1, main_event_ids=['M-001'])
    cards[1]['body']['character_outline']['personal_events'] = [earlier]
    for card in cards[:2]:
        card['body']['character_outline']['encounters'].append(deepcopy(old))
    s = MainSchedule(cards)
    current = s.brief(1)
    assert current[0]['encounter_ids'] == ['vote'] and 'X-old' not in current[0]['linked_people']
    later = scope_profiles([cards[1]['body']], s.brief(2), volume=2)
    assert later[0]['character_outline']['personal_events'] == [earlier]
    selected = scope_profiles([cards[1]['body']], current, volume=1)
    assert selected[0]['character_outline']['personal_events'] == [earlier]
    private = dict(kind='personal', event_id='P-qiao-01', owner_id='qiao',
                   participants=[role('qiao', '补交试航船税', '场外')])
    stage = story['volume_stages'][0]
    stage['cast_events'].append(private)
    validate_stages(story, cards, volume_index=1)
    assert private['time_id'] == 'T-1' and not private.get('main_event_ids')
    assert stage['main_event_ids'] == ['M-001']
    packet['detailed_chapters'][0]['cast_events'].append(deepcopy(private))
    validate_chapter_events(packet, story, cards)
    assert packet['detailed_chapters'][0]['main_event_ids'] == ['M-001']
    assert earlier['main_event_ids'] == ['M-002']
    archived = event(role('ren', '旧事'), role('qiao', '旧事', basis='旧交'), key='X-old')
    packet['detailed_chapters'][1]['cast_events'].append(archived)
    with pytest.raises(ValueError, match='背景'):
        validate_chapter_events(packet, story, cards)
    stage['cast_events'].append(archived)
    with pytest.raises(ValueError, match='背景'):
        validate_stages(story, cards, volume_index=1)


def test_chapter_allocation_receives_only_the_prior_contact_linked_to_its_event() -> None:
    from nw.cast_planning import batch_contacts
    details = [dict(chapter_index=1, transient_l3_cast=[
        dict(id='tailor', role='裁缝', location='西市', knowledge_source='缝制官服的订单'),
        dict(id='porter', role='脚夫', location='城门', knowledge_source='驮运名册')])]
    cards = [dict(card_id='volume_1', kind='volume', body=dict(detailed_chapters=details))]
    stages = [dict(chapter_range='5-6', cast_events=[
        event(role('tailor', '验明订货日期'), key='X-07'),
        event(role('porter', '查验提货人'), key='X-08')])]
    allocation = [dict(chapter_index=5, mission='核实日期', event_ids=['X-07'])]
    selected = batch_contacts(cards, dict(volume_stages=stages), allocation, 5, 5)
    assert [row['id'] for row in selected] == ['tailor']
    assert selected[0]['knowledge_source'] == '缝制官服的订单'
    assert '驮运名册' not in str(selected)


def test_promotion_inherits_personal_cause_and_joins_the_selected_encounter() -> None:
    cards, story, packet = fixture()
    extra = dict(id='copyist', name='江平', character_tier='core', role='抄契人',
                 knowledge_source='保管誊本', resources_held='存档副本',
                 character_outline=dict(story='抄契人受托验契后交回誊本', objective='澄清误签', outlook='回行署归档',
                     personal_events=[dict(event_id='P-copyist-1', stage='复核前', action='接收存档副本',
                                           effect='能对照旧印', placement='background')],
                     encounters=[dict(event_id='vote', stage='复核时', action='比对旧印', effect='错印得到纠正',
                                      basis='轮值抄契人负责核印', personal_event_ids=['P-copyist-1'])]))
    packet['new_l2_cast'] = [extra]
    packet['detailed_chapters'][1]['cast_events'][0]['participants'].append(role('copyist', '比对旧印'))
    validate_chapter_events(packet, story, cards)
    participant = packet['detailed_chapters'][1]['cast_events'][0]['participants'][-1]
    assert participant['basis'] == '轮值抄契人负责核印' and participant['personal_event_ids'] == ['P-copyist-1']
    volume = merge_volume_outline_substeps(story, packet)
    people = {k: b for k, kind, b in volume_card_specs(cards, 'volume_1', volume, 1) if kind == 'character'}
    assert people['copyist']['character_outline'] == extra['character_outline']
    assert people['copyist']['character_tier'] == 'core' and people['copyist']['first_appear_chapter'] == 2
