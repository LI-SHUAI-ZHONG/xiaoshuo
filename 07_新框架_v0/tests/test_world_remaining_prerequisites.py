"""World relationships as scoped references and separate project cards."""

import pytest

from nw.materials.world_prerequisites import SPECS


def dynamic_example(key: str, text: str) -> dict:
    from six_step_fixture import material_row

    return material_row(key, 'dynamic_relation', key, text)


BASIC_EXAMPLES = [
    ('C00035', '船坞用同批原料试烧时，转化效率决定了输出雾晶的纯度。'),
    ('C00103', '北堤磁雾异常时，平时有效的定向罗盘会失灵。'),
    ('C00104', '夜班可见蓝火异常，渡吏无法解释它为何只在退潮出现。'),
    ('C00121', '雾晶浓度在每日夜半持续升高，浓度时间变化导致闸区出现能量潮汐。'),
    ('C00427', '同一井口持续三旬的浓度下降会导致井源枯竭，井底矿线由绿转灰。'),
    ('C00469', '北崖地势隔断暖流，使崖背的栖息层只能容纳耐冻物种。'),
    ('C00154', '古城得名镜井，因当地独有双月倒映的异象，旧称记在港史。'),
    ('C00574', '雾灯经旧主改造后，只有旧灯芯能使夜行功能生效。'),
    ('C00585', '船员反复使用暖雾灯缓解疼痛后，会逐渐依赖灯火才能入睡。'),
    ('C00676', '火种器具只准持证人开启，北港职业权限据此比照，守井岗位另由行会核定。'),
    ('C00748', '本地公设只允许观察者看见潮面反光，潮下回响的来源对他不可知。'),
    ('C00738', '港务官签发双印令后，守档人按号验印才能开卷。'),
    ('C00789', '鱼骨族天生鳃孔畏灰，遇矿尘时只能潜游，失去鸣声定位能力。'),
    ('C00812', '瓷偶腕上接口只与同纹器械兼容，接合后才能稳定提灯。'),
    ('C01754', '港民须持许可证才可在东崖采集雾草，凭刻刀获取可入库的原料。'),
    ('C01808', '渡工用书中设定的解毒仪式后，手上的毒斑会消退，只有这项症状可作解毒征兆。'),
]


ADDITIONAL_EXAMPLES = [
    ('C00098', '雾井跌破六格临界值后，水面以下的剩余储量封存，船工只可动用井沿的一格。'),
    ('C00107', '港闸验算以封闭水轮为界，守恒账把船工收回的余热也按实际去向记入总量。'),
    ('C00410', '石窑密闭后窑芯矿火守恒，转移到水缸的热量须计入封闭窑室的总账。'),
    ('C00051', '井口的游离能量在内湾汇集，形成的浓度比潮沟出口高一个刻度。'),
    ('C00109', '峡口的灵雾流经内湾后会使湾内浓度升高，放下阻隔闸时峰值回落。'),
    ('C00112', '港堤更换导能矿脉后，铁灰介质的低传导会降低下游井水的浓度。'),
    ('C00113', '同材矿脉的传导系数升高时，井口到闸楼的传输时间缩短半息。'),
    ('C00115', '北港井场的浓度降低后，原本可吸收的游离能量只剩井栏以内的一圈。'),
    ('C00126', '双月牵引雾湾潮汐，以两次退潮为一个周期，覆盖范围止于庙前浅滩。'),
    ('C00135', '巡楼铜锣的扰动会让石英介质的传导延迟，影响范围到石阶第三级为止。'),
    ('C00412', '北港沿岸流向以实测浮屑为准，流经石屏障时会出现贴岸回流。'),
    ('C00413', '峡口改道后灵雾的流向决定湾内富集的分布，两侧地形将支流隔开。'),
    ('C00416', '北堤两段矿脉的传导差异使来雾在西侧富集，同一来源的东侧岩层仅存薄霜。'),
    ('C00418', '岸站按同日三个测点的读数画出浓度分布，用同地等浓线给封港区域划界。'),
    ('C00421', '井吏按每日夜半的测点记录浓度的时间变化，同一根井绳上才可对照峰谷。'),
    ('C00424', '北港能量潮汐按双月牵引划定周期，覆盖旧闸流域的同一组峰谷由两岸轮值员共同登记。'),
    ('C00426', '东井三旬浓度下降后，每日能够收存的游离能量减少一半。'),
    ('C00435', '本季潮汐减弱时，岸线按与上次实测相同的刻尺登记，峰谷幅度只剩两格。'),
    ('C00438', '渡工记录锣响后水面出现的异常，只看见逆行的浮屑，无法解释其来处。'),
    ('C00439', '北堤例外只在重雾逆行时生效，每次发动须由守闸人支付一枚旧堤印作为代价。'),
    ('C00441', '行井护符作为封闸例外仅可开启一扇侧门，每次功能生效便磨去一道锁纹。'),
    ('C00487', '湾内轮捕维持岸滩的生态均衡，鲜鱼每日按时供应，使旧街仍保持原有秩序。'),
    ('C00496', '东北雾井每夜熵增，导致同一测点在闭闸后的时段持续出现浓度下降。'),
    ('C00817', '旧镜的镀层部件老化时，倒影周围的灵雾浓度下降，记录须对照同日未换镜的邻井。'),
    ('C00746', '北港公设规定封闭水轮中的潮能守恒，渗到轴心的热量也须计入系统。'),
    ('C00751', '旧港公设规定境内各井在封闭时盐印总数恒定，过闸时须另计移交的印。'),
    ('C00776', '两处井室实测的盐印总数始终不变，验证了闸内总印量封闭的世界公设。'),
    ('C00155', '镜浪异象只在退潮留下可见的重影，渡工只能看到石阶上水痕，须待下次涨潮才能验证来处。'),
    ('C00691', '港史记下殉堤者的名录，旧闸因此得名守灵坞，现今渡祭仍保有肃穆的基调。'),
    ('C00692', '北港浮市的名称取自该地独有的潮汐奇观，史载潮退后整条街会随旧船回湾。'),
    ('C00693', '县志把港湾正式名定为月箕，官文登记须用正名，本地方言却按潮形俗称弯筐。'),
    ('C00196', '行会按登记的天赋档发放见习潜工的准入资格，仍须下井考核才能领工具。'),
    ('C00210', '港务署按本季各档占比分配培训名额，再经考核发放见习资格，名额按全湾登记人数核算。'),
    ('C00212', '三港资质分布不均时，旧条令据此调整各族待遇，族内仍须分别核准参与资格。'),
    ('C00346', '县库登记的家籍身份决定本地户册的阶层，家籍未经核验就不能享受免税待遇。'),
    ('C00730', '北港按户别分别开放升迁渠道，渔户须通过潮汛考试才有报名资格。'),
    ('C00731', '北港按户别征收夜航税，巡吏执行禁令时对无担保的下户强征一日劳役。'),
    ('C00780', '苇湾族群在沼泽环境中靠鳃维持水下听力，离开湿地后这项能力只能维持一刻。'),
    ('C00783', '北港族群申请潜工岗位时按实际潜游能力核准资格，无法久潜者须改报岸巡。'),
    ('C00785', '南湾族人的鳃遇矿尘堵塞时其水下行动受限，须返回净井才能恢复听力。'),
    ('C00791', '迁入北港的外港族群须按盐务条例登记户籍，取得同等待遇前须完成值闸义务。'),
    ('C00794', '迁居的螺港族群按行会制度申请北港职业，持证后才可任职于井场。'),
    ('C00839', '渡吏升任闸长须先通过三季考核，这项升迁是盐务署认可的晋升通道。'),
    ('C00842', '封闸岗位的职权只准负责检验持印人的签文，超出验印任务须请港署核准。'),
    ('C00847', '账房认可的护航工分须满六十才可报考升任闸长，累计工分还须并列通过识潮考核。'),
    ('C00945', '北港强征船担的法令只对下户阶层执行，税吏征收时须在负担人名下登记。'),
    ('C00965', '远籍盐吏的双重身份触发渡口条例中的户别裁定，只能按临时资格通行。'),
    ('C00579', '使用旧港钥匙每次开启潮门，都会从持有人交存的盐印中扣除一枚作为代价。'),
    ('C00580', '旧井钥匙只能由登记持有者本人使用一次，第二次入锁时锁齿便收紧。'),
    ('C00613', '潮灯升级后才可照见井底，灯匠须记录触发改造时该器物原有的暖光范围。'),
    ('C00674', '雾灯的用途仅供照路，这件器物只对盐苔石阶生效，干石阶上的灯影不显形。'),
    ('C00684', '铸师按旧工艺制造的那把钥匙只能开启一口井，其铸记是持有人交接账的第一笔。'),
    ('C00803', '岸亭吊臂的构造只容许两排卡齿受力，载重上限为三桶，过载时铁舌会脱扣。'),
    ('C00825', '潜工的能力边界可比照护耳器具的使用边界，器具只能保温，潜工也无法靠它延长闭气时限。'),
    ('C00826', '雾语听辨的能力边界决定其作用对象，只对仍在敲击岸壁的舟工手铃生效。'),
    ('C00872', '井港工匠制成的引潮法器须标明工坊和第一位持有者，后主换手时沿用同一枚铸记。'),
    ('C00045', '北港潜工的天赋档位决定战力核算中的灵力纯度折算上限。'),
    ('C00062', '寒井凝成的晶化灵能可嵌作夜航雾灯的照明器物，燃尽三刻后晶核碎裂。'),
    ('C00110', '内湾灵雾流动在闸门开启时遵循梯度散逸的流动规律，遇矿核屏障才转为局部回流。'),
    ('C00116', '内湾两岸的浓度分布决定浅滩产出的盐晶资源品级，低浓潮沟只结粗盐。'),
    ('C00415', '堤下铜脉的传导系数决定潮能沿矿脉传导时的衰减速率。'),
    ('C00419', '北港实测的空间浓度分布决定海底晶矿资源的富集界线，测点三格以下无伴生矿线。'),
    ('C00881', '井港技能树的深水节点比照资质档设两级修习门槛，仍须先修辨流才能解锁。'),
    ('C00882', '守闸技能树的验印节点是升任闸吏的门槛，只有掌握真蜡辨识后才可参加升职考核。'),
]


@pytest.mark.parametrize(('key', 'rule'), BASIC_EXAMPLES + ADDITIONAL_EXAMPLES, ids=[key for key, _ in BASIC_EXAMPLES + ADDITIONAL_EXAMPLES])
def test_specialist_reference_reaches_six_step_review_as_unaltered_text(tmp_path, key, rule):
    from nw.step_materials_reader import retrieve_step_materials
    from six_step_fixture import seed_materials

    seed_materials(tmp_path, dynamic_example(key, rule))
    reference, = retrieve_step_materials(tmp_path, 'review_and_update', key, test_mode=True)
    assert (reference['id'], reference['profile'], reference['excerpt']) == (key, 'dynamic_relation', rule)
    assert not retrieve_step_materials(tmp_path, 'story_cards', key, test_mode=True)


def test_distinct_world_rules_with_overlapping_vocabulary_keep_separate_card_ids(tmp_path):
    from copy import deepcopy
    from six_step_fixture import STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    cards = deepcopy(STORY_CARDS)
    rules = {
        'jobs': '北港按门第决定可以任职的岗位，只有登记商户才有仓吏准入资格。',
        'class': '邻港仓吏任职后由巡署授予阶层地位，按其官职列入上户待遇。',
    }
    cards['world_cards'] = [{'id': ident, 'title': ident, 'text': text} for ident, text in rules.items()]
    model = RecordingModel(book_replies(cards=cards) + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1)
    delivered = {c['id']: c['text'] for c in user_json(model.calls[4])['world_cards']}
    assert delivered == rules


@pytest.mark.parametrize(('forward', 'reverse', 'statement'), [
    ('C00051', 'C00115', '东井口的游离能量汇集后决定湾内浓度，渡工每日采集一管作比。'),
    ('C00115', 'C00051', '同井浓度从三格升到五格后，可吸收的游离能量才可以在封闭渠内汇集。'),
    ('C00751', 'C00776', '北港公设规定同一封闭井内盐印总数恒定，每夜须观测一次。'),
    ('C00776', 'C00751', '各地点实测的盐印总量始终不变，这项观察印证了北港公设。'),
], ids=['accumulation', 'concentration', 'world-rule', 'observation'])
def test_each_direction_of_relationship_keeps_its_own_source(tmp_path, forward, reverse, statement):
    from nw.step_materials_reader import retrieve_step_materials
    from six_step_fixture import seed_materials

    other = dict(BASIC_EXAMPLES + ADDITIONAL_EXAMPLES)[reverse]
    assert other != statement
    seed_materials(tmp_path, dynamic_example(forward, statement), dynamic_example(reverse, other))
    [result] = retrieve_step_materials(tmp_path, 'review_and_update', forward, limit=1, test_mode=True)
    assert result['id'] == forward
    assert result['excerpt'] == statement


@pytest.mark.parametrize('applicable', [True, False])
def test_retrieved_dynamic_rules_do_not_become_approved_world_facts(tmp_path, applicable):
    from nw.story_state import current_head, state_at
    from six_step_fixture import (
        FINAL_GATE, DesktopBook, RecordingModel, book_replies, chapter_replies, seed_materials,
    )

    text = '剧情完成度与状态更新参考：天赋档位只约束纯度折算上限。'
    # The specialist reference is relevant to power calculations, not a ferry signature.
    chapter = chapter_replies(text='[FAKE] 北港潜工的天赋档位决定战力核算中的灵力纯度折算上限。') if applicable else chapter_replies()
    model = RecordingModel(book_replies() + chapter)
    book = DesktopBook(tmp_path, model)
    seed_materials(book.studio.workspace, dynamic_example('C00045', text))
    book.start(chapter_count=1)
    if applicable:
        assert text in model.calls[6][0]['content']
    else:
        assert text not in model.calls[6][0]['content']
    book.decide(FINAL_GATE, 'accept')
    assert '天赋档位' not in book.cards()['ferry']['body']['text']
    with book.open() as store:
        assert not state_at(store, 'main', current_head(store).revision, 1, 'WORLD').facts


@pytest.mark.parametrize(('ability_limit', 'rule'), [
    ('回声术每息耗两格灵力。', '回声术能量总量不足六格时，每息耗两格，只能维持两息。'),
    ('回声术的纯度会限制同招的回响时间。', '回声术使用同招时纯度越高，术式效果的回响延迟越久。'),
], ids=['consumption', 'purity'])
def test_writer_receives_actual_actor_and_world_ability_limits_in_separate_cards(tmp_path, ability_limit, rule):
    from copy import deepcopy
    from six_step_fixture import STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items

    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][0]['ability_limits'] = ability_limit
    cards['world_cards'][0]['rule'] = rule
    model = RecordingModel(book_replies(cards=cards) + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1)
    visible = work_items(user_json(model.calls[5]))
    assert ability_limit in visible['card:ren']
    assert rule in visible['card:ferry']
    assert ability_limit not in visible['card:qiao']


@pytest.mark.parametrize('promise', [
    '灰港冷峻的基调呼应本书悬疑类型的读者承诺，镜面线索只能由渡工观察。',
    '苇湾族群在夜汛中的回声感知呼应已选悬疑类型的读者承诺，只有触水的证人能辨别假铃声。',
], ids=['tone', 'witness'])
def test_book_outline_delivers_reader_promise_with_confirmed_genre(tmp_path, promise):
    from six_step_fixture import BOOK_OUTLINE, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json

    outline = {**BOOK_OUTLINE, 'reader_promise': promise}
    model = RecordingModel(book_replies(outline=outline) + chapter_replies())
    book = DesktopBook(tmp_path, model)
    book.start(chapter_count=1, genre_ids=['GENRE_XUANYI'])
    packet = user_json(model.calls[2])
    assert packet['project_card_reference']['card']['genres'][0]['id'] == 'GENRE_XUANYI'
    assert packet['book_outline']['reader_promise'] == promise


def test_review_reference_inventory_reconciles_all_retained_world_relationship_ids(tmp_path):
    from nw.materials.step_organizer import GENERAL_POOL_NAME, audit_step_materials
    from nw.step_materials_reader import read_step_manifest
    from six_step_fixture import seed_materials
    import json

    examples = dict(BASIC_EXAMPLES + ADDITIONAL_EXAMPLES)
    originals = [dynamic_example(key, examples.get(key, spec['condition'])) for key, spec in SPECS.items()]
    report = seed_materials(tmp_path, *originals)
    root = tmp_path / 'materials_by_step'
    review = read_step_manifest(tmp_path, 'review_and_update', test_mode=True)
    files = [root / review['dir_name'] / file['filename'] for file in review['functional_files']]
    files.append(root / GENERAL_POOL_NAME)
    indexed = {json.loads(line)['id'] for file in files if file.is_file()
               for line in file.read_text(encoding='utf-8').splitlines() if line.strip()}
    assert indexed == set(SPECS)
    assert report['total_source_rows'] == len(SPECS) and report['zero_loss_verified']
    assert audit_step_materials(root)['all_passed']
