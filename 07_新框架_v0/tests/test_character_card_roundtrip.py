"""Regression fixtures use original 2B shapes from historical scratch runs, never a live book."""
from copy import deepcopy

import pytest

from nw.cards import read_card, save_card
from nw.character_delivery import CAST_CARD_SPEC
from nw.materials.cast_appearances import review_candidates
from nw.store import Store
from nw.substep_pipeline import normalize_character_card
from nw.workflow_v2 import _active_character_arcs, _character_card_body
from six_step_fixture import (
    CHAPTER, FINAL_GATE, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json,
)


# Numbers refer to the archived scratch index in 反重力旧请求与产物核对.md.
# 32/8 includes all 56 original fields, including two old "pending" entries.
FULL_CARD = {'id': 'char_1',
 'name': '林烬',
 'role': '林氏三房偏支守矿少年（主角）',
 'character_tier': 'protagonist',
 'appear_stage': '卷一开篇',
 'first_appear_stage': '卷一开篇',
 'first_appear_chapter': 1,
 'lifecycle_status': 'active',
 'last_known_location': '黑鸦废矿外坡土石棚屋',
 'identity_and_appearance': '十七岁少年，眉眼冷清、瘦削而肩背笔直，洗得发白的灰布短打袖口总缠着半圈防滑粗麻布，右臂虎口留着三年前护矿震裂的旧白疤。',
 'public_persona': '外坊管事眼中沉默寡言、修为停滞三年的废矿偏支小子。',
 'initial_distance_to_protagonist': '主角自身',
 'interaction_etiquette_and_tactics': '对族中长辈与外人面子上守礼叫称呼、说话留三分余地，绝不逞口舌之快；动真格前先摸清对方软肋与矿道退路，出手狠准且绝不留活口隐患。',
 'life_background': '林氏三房偏支孤子，十岁护矿时右臂经脉遭阴寒石煞震损，三年前被本家划往城西三十里外黑鸦废矿守旧井。',
 'daily_life_and_routine': '独居黑鸦废矿坡下土石棚屋；白日核点赤铁矿渣、修补老井松木撑架、照着残缺两层的《赤阳锻脉经》练基础拳架；入夜用粗盐水擦拭右臂淤脉，把每月两块劣质青元石省着磨粉引气。',
 'personal_key_events': '三年来停在聚元三重不得寸进，眼看秋末族比只剩四十五日、外坊管事林虎又要在三日后借矿耗扣光三房月例，正四处查验旧矿坍塌处寻找高纯精矿或冷铁苔筹药钱。',
 'obsession_or_distortion': '绝不再把性命与前程寄托在本家施舍或旁人怜悯上，任何想吞掉他与三房活路的人，都必须拿真筹码和硬实力迎头撞回去。',
 'character_depth': '骨子里韧劲极狠，受委屈从不发牢骚而只在心里记明账；盲点在于长年困守废矿，对青崖郡高阶势力与十年前封井真相所知甚少，须凭实证一步步摸清。',
 'attitudes_by_tier': '对上：守礼垂眼、暗查漏洞；对平：公道记账、不吃暗亏；对下与三房老矿丁：寡言护短、实利照应。',
 'appellations': '称本家执事为执事大人/林执事，称外坊管事为虎管事，称三房长辈为林大伯，称敌族直呼姓氏或少主。',
 'want': '冲破卡死三年的聚元三重瓶颈，筹够药钱稳住林大伯寒咳，赶在三日后核账与秋末族比前攥住翻盘筹码。',
 'fear_and_bottom_line': '最忌经脉彻底废死沦为任人宰割的矿奴，底线是绝不任由外人动三房偏支最后一口活路。',
 'values_and_worldview_scale': '实力与硬筹码胜过虚名面子；普通月例与安稳闲差救不了命，唯有高三至五倍价值的稀缺火属灵材与族比核心名额才值得拿命去争。',
 'high_value_pursuit': '高纯火属矿晶/破境灵材、完整版《赤阳锻脉经》、黑鸦矿话语权与秋末族比前十名额。',
 'disdained_and_despised': '不屑靠讨好管事换一碗安稳残羹，厌恶虚报矿耗盘剥同族的蛀虫。',
 'world_cognition': '熟知青崖城三族明面格局与黑鸦矿三十里山道每一条暗巷，对青崖郡黑煞帮、赤霄宗内情及十年前老家主重伤真相仅听过零星风声。',
 'advancement_cognition': '深知杂质青元石只会加重寒煞淤堵，必须先以高纯阳火灵材化开右臂寒淤、再凭实战冲关，绝不迷信吃粗石硬熬。',
 'resource_cognition': '一眼能辨赤铁矿渣含铁成色、下品青元石含杂多少以及冷铁苔真假；懂得高纯火属矿晶足以招来杀身之祸。',
 'goal_cognition': '清楚林虎借矿耗卡脖子是为了吃回扣和交差，却尚未摸透周家夜潜旧井背后牵涉的郡城地火图谋。',
 'identity_expertise': '三年守矿练就极强的矿道听风辨步、识石辨脉与窄巷借木桩/碎石设伏的实战本领。',
 'cognitive_ceiling': '聚元境底层实战派，见识限于青崖城与矿务实操，对通玄境以上高阶法则尚存盲区。',
 'public_knowledge_scope': '知晓黑鸦矿封井旧禁、林虎克扣月例、秋末族比门槛为聚元四重。',
 'ongoing_affairs': '连日秋雨后正巡查黑鸦矿东岔道塌方隐患并留心寻找冷铁苔替林大伯换药。',
 'operating_code': '先看退路再动手，拿了重宝必洗痕藏锋，未成势前绝不当众露底。',
 'bound_atlas_id': 'atlas-protagonist-underdog',
 'bound_attitudes': ['隐忍记账', '审时度势', '出手狠准'],
 'personality': '冷硬克制、观察入微、务实护短、遇险不乱。',
 'emotional_traits': '情绪藏得深，唯有触及三房底线或绝境反击时才显露锐利锋芒。',
 'decision_and_bias': '习惯把风险、时间与收益算清再落子，宁肯带伤保秘也绝不赌对手仁慈。',
 'moral_stance': '恩怨分明，守底线但不迂腐，对夜潜杀手绝不手软。',
 'physical_state': '聚元三重，右臂经脉淤堵阴寒石煞，遇阴雨天隐隐酸麻无力。',
 'world_binding': '绑定林氏三房偏支户籍、黑鸦废矿守矿差事与《赤阳锻脉经》前两层残篇。',
 'story_function': '全书唯一主视角核心与破局引擎。',
 'situation': '秋雨第三夜，刚用两块劣质青元石试冲第四重再度遭右臂寒煞反震失败。',
 'current_mood': '清醒压抑中透着不甘，正盘算着三日后林虎查账前必须另寻出路。',
 'knowledge_scope': '仅知青崖城矿务与黑鸦废矿地形，不知黑鸦矿深层封镇着上古地火源核，亦不知周烈背后受郡城黑煞帮指使。',
 'ability_limits': '聚元三重，熟练运用《赤阳锻脉经》前两层基础沉拳与矿镐短棍近身格斗；正面硬拼绝打不过聚元五重，但凭矿道地形、视线暗角与突发设伏可制造翻盘窗口。',
 'golden_finger': '第1章尚未拥有，将于旧矿塌方暗隙中涉险夺得赤炎残晶。',
 'speech_and_habits': '话少切要害，开口前先停手看人眼神；进棚必反插门闩。',
 'memory_anchor': '三年前护矿被石煞震伤、本家大房见其修为停滞便一纸调令发配黑鸦废矿的冷眼。',
 'ooc_redline': '绝不写成嘴炮嚣张的傻白甜，也不写成无感情面瘫或开局全知老怪。',
 'arc_type': 'positive',
 'arc_start': '困守废矿、右臂带煞的聚元三重偏支少年',
 'arc_direction': '由隐秘求生破境成长为撑起林氏矿脉与北境大局的铁血支柱',
 'arc_milestones': [{'stage': '废矿夺晶压煞破聚元四重', 'status': 'active', 'trigger': '旧矿暗隙反杀周家探子夺赤炎残晶'},
                    {'stage': '拆穿外坊矿耗实账立稳偏支脚跟', 'status': 'pending', 'trigger': '三日后林虎核账发难'},
                    {'stage': '秋末族比夺魁保住黑鸦矿地契', 'status': 'pending', 'trigger': '四十五日后林氏秋末族比'}],
 'text': '林氏三房偏支守矿少年，聚元三重带寒煞暗伤，极熟矿道地形与精矿成色，隐忍狠准、靠实打实筹码破局。'}

# Keep just the actor references and growth passages from 33/11 and 35/8.
SHIFT_CARDS = [{'id': 'char_linchen',
  'name': '林尘',
  'arc_milestones': [{'stage': '卷一前段', 'trigger': '测脉大比当众破境凝气四层震裂石碑', 'shift': '夺得甲等份例与矿队护运资格，不再任大房拿捏'},
                     {'stage': '卷一中后段',
                      'trigger': '查明三号老矿洞邪阵与大房密约',
                      'shift': '主动布局引城主府与家主入局，完成从自保到执局的跃迁'}]},
 {'id': 'char_linbai',
  'name': '林柏',
  'arc_milestones': [{'stage': '卷一中段',
                      'trigger': '林尘测脉入甲等并随矿队查出邪阵端倪',
                      'shift': '从被动挨压转为全力配合林尘暗查三号老矿洞'}]},
 {'id': 'char_zhoutieshan',
  'name': '周铁山',
  'arc_milestones': [{'stage': '卷一中后段', 'trigger': '林尘亮出过人锻器眼力与铸脉潜质', 'shift': '正式暗中指点炼器秘诀并托付百炼峰旧信物'}]},
 {'id': 'char_linhao',
  'name': '林豪',
  'arc_milestones': [{'stage': '卷一前段',
                      'trigger': '演武场被林尘当众震裂石碑抢走风头并硬接一招',
                      'shift': '从轻蔑无视转为真正视林尘为死敌，筹谋在矿区与实战中压垮对方'}]},
 {'id': 'char_linyuan',
  'name': '林渊',
  'arc_milestones': [{'stage': '卷一高潮',
                      'trigger': '三号老矿洞邪阵证据当众曝光',
                      'shift': '彻底撕破体面与赤砂帮联手反扑，最终败露伏法或重伤远遁'}]},
 {'id': 'char_linyue',
  'name': '林岳',
  'arc_milestones': [{'stage': '卷一前段',
                      'trigger': '亲见林尘测脉大比当众破境立威',
                      'shift': '打破大房垄断，当场赐予林尘甲等份例与矿队护运权'}]},
 {'id': 'char_shenqingyi',
  'name': '沈清秋',
  'arc_milestones': [{'stage': '卷一中段',
                      'trigger': '坊市灵矿交易中见林尘一眼识破掺假矿石并反制赤砂帮探子',
                      'shift': '从冷眼试探转为建立互信合作盟约'}]},
 {'id': 'char_liqianshan',
  'name': '厉千山',
  'arc_milestones': [{'stage': '卷一高潮',
                      'trigger': '林尘破坏三号老矿洞邪阵并引动地脉反噬',
                      'shift': '筑基功败垂成遭重创，彻底与林尘结下不死血仇'}]}]
CHANGE_CARDS = [{'id': 'char_chenmo',
  'name': '陈墨',
  'arc_milestones': [{'trigger': '第1章雨夜在废石坡试出灰白旧石片遇湿灵石粉析出石髓灵气',
                      'change': '明白废石粉对自己的真正价值，开始不动声色收集棚后湿石粉，悄悄借石片助修与润养小块裂坯'},
                     {'trigger': '赴白石坊市购续骨灵膏并结识林婉清，归途察觉生面孔尾随',
                      'change': '收起农家少年对宗门规矩的天真指望，懂得买敛息符与留退路，逐步以识石手艺打开阵堂通道'}]},
 {'id': 'char_hulaosan',
  'name': '胡老三',
  'arc_milestones': [{'trigger': '陈墨在雨后磨石棚听出青云石原坯内裂，替棚里免了一场重赔',
                      'change': '真正看重陈墨的听石眼力，私下把外门石场旧人情与白石坊市避坑门道倾囊相告'}]},
 {'id': 'char_zhengtao',
  'name': '郑涛',
  'arc_milestones': [{'trigger': '第1章发现陈墨一眼听破暗裂原坯、坏了自己借裂石拿捏磨石棚的算盘',
                      'change': '表面赔笑揭过，背地把陈墨记上心头，留意陈墨私下动向与下山去处'}]},
 {'id': 'char_zhengping',
  'name': '郑平',
  'arc_milestones': [{'trigger': '发觉南涧磨石棚连避几批暗裂次坯、甚至有好料流向阵堂学徒', 'change': '生出灭口或发配深矿之心，转而亲自设局试探陈墨'}]},
 {'id': 'char_linwanqing',
  'name': '林婉清',
  'arc_milestones': [{'trigger': '第2章在白石坊市试出陈墨所售青云石小坯切口顺脉、灵纹不炸',
                      'change': '与陈墨约下长期私下换石之约，成为陈墨日后递话进阵堂的关键桥梁'}]},
 {'id': 'char_shitieshan',
  'name': '石铁山',
  'arc_milestones': [{'trigger': '第2章见陈墨沉得住气、懂石纹且不贪小便宜', 'change': '对陈墨高看半眼，暗中提点陈墨傍晚回山小心山道上的黑水坊生面孔'}]}]
APPELLATIONS = {'林柏': '三叔', '周铁山': '周叔', '林岳': '家主', '林渊': '大长老', '林豪': '林豪堂兄/林豪', '沈清秋': '沈姑娘'}


def _roundtrip(store, raw):
    normalized = normalize_character_card(raw)
    assert normalize_character_card(normalized) == normalized
    ref = save_card(store, {
        'card_id': normalized['id'], 'origin': 'model', 'kind': 'character',
        'body': _character_card_body(normalized, 0),
    }, None)
    return read_card(store, ref)


def test_original_56_fields_including_id_roundtrip_in_initial_and_later_cast(tmp_path):
    assert len(FULL_CARD) == 56
    assert set(FULL_CARD) | {'personal_secret', 'character_outline'} == set(CAST_CARD_SPEC)
    with Store(tmp_path / 'archive', create=True, test_mode=True) as store:
        original = _roundtrip(store, FULL_CARD)
    assert original['card_id'] == FULL_CARD['id'] and original['body']['name'] == FULL_CARD['name']
    # The current naming gate rejects 烬. Exercise both workflow entry points with accepted names.
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'].append({**FULL_CARD, 'name': '林成'})
    chapter = {**CHAPTER, 'new_character_cards': [{**FULL_CARD, 'id': 'late', 'name': '林照'}]}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards, chapter=chapter) + chapter_replies()))
    book.start(chapter_count=1)
    saved = book.cards()
    for cid, name, chapter_index in ((FULL_CARD['id'], '林成', 0), ('late', '林照', 1)):
        body = saved[cid]['body']
        assert body['name'] == name and body['updated_at_chapter'] == chapter_index
        for field, value in FULL_CARD.items():
            if field not in ('id', 'name', 'arc_milestones'):
                assert body[field] == value, field
        assert body['arc_milestones'] == [
            {**m, 'status': 'planned'} if m['status'] == 'pending' else m for m in FULL_CARD['arc_milestones']
        ]


@pytest.mark.parametrize(('raw_cards', 'content_key', 'expected'), [
    (SHIFT_CARDS, 'shift', 9), (CHANGE_CARDS, 'change', 7),
])
def test_original_growth_text_and_trigger_survive_for_every_actor(tmp_path, raw_cards, content_key, expected):
    count = 0
    with Store(tmp_path, create=True, test_mode=True) as store:
        for row in raw_cards:
            saved = _roundtrip(store, {**row, 'text': row['name']})
            arcs = saved['body']['arc_milestones']
            for raw, restored in zip(row['arc_milestones'], arcs, strict=True):
                assert restored['stage'] == raw.get('stage', raw[content_key])
                assert raw.items() <= restored.items()
                count += 1
            assert arcs[0]['status'] == 'active'
            assert all(m['status'] == 'planned' for m in arcs[1:])
            review = review_candidates([saved], None, row['name'])[row['id']]
            planning = _active_character_arcs([saved])[0]
            for item, stage in ((review, 'stage'), (planning, 'current_stage')):
                assert item['trigger'] == arcs[0]['trigger']
                assert item.get(content_key, item[stage]) == arcs[0][content_key]
                assert all(m[content_key] not in str(item) for m in arcs[1:])
    assert count == expected


def test_nested_sources_and_long_lists_survive_repeated_normalization_and_acceptance(tmp_path):
    cards = deepcopy(STORY_CARDS)
    attitudes = ['图鉴态度' + str(i) + '很长' * 50 for i in range(11)]
    knowledge = {'已知': ['只知道其一'] * 8 + ['最后一项不能截断'], '误判': {'原因': '误认' * 160 + '尾部证据'}}
    milestones = [
        {'stage': '卷一前段', 'trigger': '有人请她签字', 'shift': '拒绝替人签字',
         'note': '最初打算交给船主', 'event_id': 'P-ren-01', 'time_id': 'T-01'},
        {'trigger': '复查', 'change': '当众作证'},
    ]
    cards['character_cards'][0].update(
        bound_atlas_id='atlas_ren', bound_attitudes=attitudes, appellations=APPELLATIONS,
        knowledge_scope=knowledge, arc_milestones=milestones, personal_secret='她已退股。',
    )
    quote = '小任推开印泥：“我不替人签字。”'
    replies = chapter_replies(text='[FAKE] ' + quote)
    replies[-1] = {'findings': [], 'cast_presence': [
        {'actor': 'ren', 'mode': 'speech', 'quote': quote, 'reason': '本人当面拒签', 'completed_stage': '卷一前段'},
    ]}
    model = RecordingModel(book_replies(cards=cards) + replies + [CHAPTER] + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=2)
    assert user_json(model.calls[8])['cast_to_check']['ren']['shift'] == '拒绝替人签字'
    book.decide(FINAL_GATE, 'accept')
    body = book.cards()['ren']['body']
    assert body['bound_atlas_id'] == 'atlas_ren'
    assert body['bound_attitudes'] == attitudes
    assert body['personal_secret'] == '她已退股。'
    assert body['character_details'] == {'knowledge_scope': knowledge, 'appellations': APPELLATIONS}
    assert '尾部证据' in body['knowledge_scope'] and '最后一项不能截断' in body['knowledge_scope']
    assert '林柏：三叔' in body['appellations']
    done, upcoming = body['arc_milestones']
    assert milestones[0].items() <= done.items()
    assert done['status'] == 'done' and done['chapter'] == 1 and done['completion_quote'] == quote
    assert upcoming == {**milestones[1], 'stage': '当众作证', 'status': 'active'}


def test_legacy_plain_text_and_arc_strings_remain_readable(tmp_path):
    raw = {'id': 'lin', 'name': '林柏', 'text': '三叔在矿队当差。', 'arc_milestones': ['动摇', '站出来作证']}
    with Store(tmp_path, create=True, test_mode=True) as store:
        restored = _roundtrip(store, raw)['body']
    assert restored['text'] == raw['text'] and 'want' not in restored
    assert [(r['stage'], r['status']) for r in restored['arc_milestones']] == [('动摇', 'active'), ('站出来作证', 'planned')]


def test_explicit_future_plans_are_not_promoted_to_current_or_reviewed_as_completed(tmp_path):
    raw = {'id': 'lin', 'name': '林柏', 'text': '三叔在矿队当差。', 'arc_milestones': [
        {'stage': '卷三', 'shift': '替矿工说话', 'trigger': '矿难', 'status': 'planned'},
        {'stage': '卷四', 'shift': '独立办矿', 'trigger': '矿主离开', 'status': 'pending'},
    ]}
    with Store(tmp_path, create=True, test_mode=True) as store:
        restored = _roundtrip(store, raw)
    assert [a['status'] for a in restored['body']['arc_milestones']] == ['planned', 'planned']
    assert _active_character_arcs([restored]) == []
    assert review_candidates([restored], None, '林柏回家了。')['lin'] == {'name': '林柏'}
