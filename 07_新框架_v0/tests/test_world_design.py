from types import SimpleNamespace
import json

from nw import world_design
from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, TROPE_MAP
from nw.substep_pipeline import compile_sub2v_briefing
from nw.world_design import genre_topics, local_world_sections, without_world_documents, world_references


def test_every_wizard_type_and_trope_has_its_own_topics():
    for field, table in (('main_type', ATOMIC_TYPE_MAP), ('tropes', TROPE_MAP)):
        for item, row in table.items():
            topics = genre_topics({'combo': {field: item}})
            assert list(topics) == [row['name']]
            assert topics[row['name']]


def test_specialties_use_real_choice_and_optional_curated_materials(tmp_path, monkeypatch):
    name = '02_世界'
    material_dir = tmp_path / 'materials_by_step' / name
    material_dir.mkdir(parents=True)
    store = SimpleNamespace(directory=tmp_path / 'new', test_mode=True)
    docs = [('125.9_资源分布设计', '供应地及控制方'), ('28.2_道具功能边界', '用途边界'),
            ('99_无关条目', '本书不宜采用'), ('125.9_资源分布设计', '重复')]
    (material_dir / '世界规则与资源权限.jsonl').write_text(
        '\n'.join(json.dumps({'key': k, 'excerpt': v}) for k, v in docs), encoding='utf-8')
    monkeypatch.setattr(world_design.reader, 'read_step_manifest', lambda *a, **k: {'dir_name': name})
    urban = world_references(store, {'label': '男频 › 都市 + 重生 + 高武 › 升级流 / 天赋觉醒'})
    assert all(word in urban for word in ('异兽', '天材地宝', '功法', '兵器', '天赋类型', '检测盲区',
                                      '供应地及控制方', '用途边界'))
    assert not any(word in urban for word in ('本书不宜采用', '重复', '御兽流', '宗门流'))
    romance = world_references(store, {'label': '女频 › 都市 + 职场 + 言情 › 先婚后爱'})
    assert '婚约' in romance and '职级权限' in romance and '供应地及控制方' in romance
    assert not any(word in romance for word in ('妖兽', '功法', '用途边界', '法宝', '等级'))
    monkeypatch.setattr(world_design.reader, 'read_step_manifest', lambda *a, **k: None)
    fantasy = world_references(store, {'label': '男频 › 仙侠 › 御兽流'})
    assert all(word in fantasy for word in ('妖兽等级', '契约', '培育材料', '法宝品阶', '进化分支'))


def test_world_methods_are_selected_by_genre_and_keep_authors_free_to_choose(tmp_path, monkeypatch):
    directory = tmp_path / 'materials_by_step' / '02'
    directory.mkdir(parents=True)
    store = SimpleNamespace(directory=tmp_path / 'draft', test_mode=True)
    docs = {
        '125.15_资源获取方式': '获取渠道。每项标注：重复格式要求',
        '27.2_资源获取方式': '旧提要',
        '125.22_资源库与力量体系一致性': '进阶消耗。不可出现数字例子',
        '125.9_资源转化路径': '原料转化。写作规则：额外任务',
        '125.23_资源库与生态系统的联动': '地方产出。联动方式：指定世界事件',
        '40.6_制作-新旧-好坏关系': '品质判定',
        '39.7_职业与资源获取关系': '职业渠道',
        '26.2_交易规则': '交易条件',
        '38.2_能力上限定义与突破条件': '突破条件',
    }
    path = directory / '世界规则与资源权限.jsonl'
    path.write_text('\n'.join(json.dumps({'key': k, 'excerpt': v}) for k, v in docs.items()), encoding='utf-8')
    monkeypatch.setattr(world_design.reader, 'read_step_manifest', lambda *a, **k: {'dir_name': '02'})

    martial = world_references(store, {'label': '男频 › 都市 + 高武 › 升级流'})
    assert all(k in martial for k in ('获取渠道', '进阶消耗', '原料转化', '地方产出', '品质判定', '职业渠道', '交易条件', '突破条件'))
    assert not any(k in martial for k in ('重复格式要求', '旧提要', '数字例子', '额外任务', '指定世界事件'))
    trade = world_references(store, {'label': '女频 › 古代 › 经商流'})
    assert all(k in trade for k in ('交易条件', '品质判定', '职业渠道'))
    assert all(k not in trade for k in ('进阶消耗', '突破条件', '妖兽', '武者'))
    romance = world_references(store, {'label': '女频 › 言情 › 破镜重圆'})
    assert all(k not in romance for k in ('原料转化', '品质判定', '进阶消耗', '交易条件', '突破条件'))
    assert '共有过往' in romance
    path.write_text(json.dumps({'key': '27.2_资源获取方式', 'excerpt': '旧提要'}), encoding='utf-8')
    assert '旧提要' in world_references(store, {'label': '男频 › 高武'})


def test_local_world_reference_scope_and_hidden_truth():
    book = {
        'protagonist_daily_life_base': '澜江一中',
        'volume_roadmap': [{'volume_index': 1, 'title': '澜江市校考'},
                           {'volume_index': 2, 'title': '天衡星航站停运，远空军接管'}],
        'initial_world': {'text': '区域：澜江市\n当前状况：公费训练\n区域：天衡星\n当前状况：限航\n【作者隐情】\n实情：寄生'},
        'world_systems': {'text': '武技：短打\n【作者隐情】\n实情：军方特供'},
        'world_roster': {'text': '区域：澜江市\n势力：澜江一中\n人物：刘衡\n身份：校长\n区域：天衡星\n势力：远空军\n人物：余恒\n身份：统领\n【作者隐情】\n知情者：目击袭击'},
    }
    current = '\n'.join(local_world_sections(book, 1))
    assert '刘衡' in current and '余恒' not in current and '短打' in current
    nxt = compile_sub2v_briefing({'book_outline': book, 'volume_index': 2})
    assert '余恒' in nxt and '刘衡' not in nxt and '短打' in nxt
    assert '限航' in nxt and '公费训练' not in nxt
    for text in (current, nxt, str(without_world_documents({'cards': [{'body': book}]}))):
        assert not any(v in text for v in ('寄生', '军方特供', '目击袭击', '作者隐情'))
    assert '作者隐情' in book['world_roster']['text']


def test_character_receives_current_sources_and_materials_without_remote_or_secret_facts():
    book = {
        'protagonist_daily_life_base': '澜江市的学生，在澜江一中上学',
        'world_systems': {'text': '【功法】\n《养元功》：澜江一中教材\n《引星篇》：天衡星藏本\n'
                                  '【药材】\n青筋藕：横江出产\n【用品】\n护脉散：青筋藕制成\n'
                                  '【作者隐情】\n禁方：星舟失事原因'},
        'world_roster': {'text': '区域：澜江市\n势力：澜江一中\n人物：郑良\n'
                                  '势力：海运社\n驻地：澜江市\n人物：李九\n'
                                  '区域：天衡星\n势力：远空军\n人物：余恒'},
    }
    cards = [{'resources': '护脉散', 'secrets': [{'truth': '远空军以《引星篇》为饵'}]}]
    scoped = '\n'.join(local_world_sections(book, 1, local_cards=cards))
    assert all(k in scoped for k in ('郑良', '《养元功》', '护脉散', '青筋藕'))
    assert not any(k in scoped for k in ('引星篇', '李九', '余恒', '星舟失事原因'))
