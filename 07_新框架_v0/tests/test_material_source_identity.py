import json

import pytest

from nw import step_materials_reader as reader


STUB = '原位置只提供标题或不完整的语义结构。'
END_MARKER = '板块100 节奏与呼吸检查#资料库三 —— 改造完成'
PROFILE = 'prose_review'


def write_rows(path, pairs):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [dict(id=key, key=key, meaning=text, profile=PROFILE, path='原始资料/资料库.txt')
            for key, text in pairs]
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


@pytest.fixture
def material_workspace(tmp_path, monkeypatch):
    raw = tmp_path / '资料库.txt'
    raw.write_text(
        '## 板块75 道德立场\n### 利己\n【定义】以自身利益为先。\n'
        '### 利他\n【定义】以他人利益为先。\n'
        '## 板块56 对话目的\n### 试探\n【定义】探听未知信息。\n### 隐瞒\n【定义】不释放真实信息。\n'
        '## 板块60 镜头类型\n### 全景镜头\n【定义】交代环境全貌。\n### 特写镜头\n【定义】放大局部细节。\n'
        '## 板块91 场景结构检查\n### 场景数量\n【定义】每章是否恰好4个场景。\n'
        '### 场景内部因果\n【定义】每个动作都有前因。\n【指令】回看他为何开门。\n'
        '## 板块50 词汇控制\n### 通用动词限制使用\n【定义】约束通用词。\n'
        '### 精确动词鼓励使用\n【定义】优先使用的精确动词列表。\n【指令】推、抬、攥。\n'
        '## 板块55 语言风格\n### 段中音律\n【定义】语言的音乐感。\n【指令】语言的音乐感。\n'
        '## 124.2 按篇幅划分的小说种类\n【定义】依长度分型。\n'
        '## 7.2 正式条目\n【定义】行动之后：\n【指令】让阻碍改变下一步。\n',
        encoding='utf-8')
    manifest = {'dir_name': '当前步骤', 'functional_files': [
        {'filename': '本步.jsonl', 'profiles': [PROFILE]}]}
    monkeypatch.setattr(reader, 'read_step_manifest', lambda *args, **kwargs: manifest)
    monkeypatch.setattr(reader, '_find_raw_source_file', lambda workspace: str(raw))
    root = tmp_path / 'materials_by_step'
    write_rows(root / '当前步骤' / '本步.jsonl', [
        ('板块75 道德立场', '以自身利益为先。'), ('板块75 道德立场#利他', STUB),
        ('板块75 道德立场#利己', '以自身利益为先。'), ('板块75 道德立场#空壳', STUB),
        ('板块56 对话目的#试探', '探听未知信息。'), ('板块56 对话目的#隐瞒', '不说姓名。'),
        ('板块60 镜头类型#特写镜头', STUB), ('板块91 场景结构检查#场景内部因果', '每个动作都有前因。'),
        ('板块91 场景结构检查#场景数量', STUB), (END_MARKER, '整理完成。'),
        ('板块50 词汇控制#精确动词鼓励使用', STUB), ('板块50 词汇控制#通用动词限制使用', STUB),
        ('板块48 章节结构#掩护', '先问清村里的分水规则。'), ('板块55 语言风格#段中音律', STUB),
        ('7.2_正式条目', '行动之后：'),
        ('112.40_邻条', '仅供查阅。'), ('122.1_推进动力分类', '用欲望驱动。')])
    write_rows(root / reader.GENERAL_POOL_NAME, [
        ('124.2_按题材分类', '依题材分型。'), ('124.2_按篇幅划分的小说种类', '依长度分型。'),
        ('122.1_剧情推进总则', '推进总则。'), ('112.4_同号甲', '甲方案。'), ('112.4_同号乙', '乙方案。')])
    write_rows(root / '兄弟步骤' / '资料.jsonl', [('板块50 词汇控制#精确动词', '去掉笼统动作。')])
    return tmp_path


def explicit(workspace, *keys):
    return {item['key']: item['excerpt'] for item in reader.retrieve_explicit_materials(
        workspace, 'draft_chapter', [(key, key) for key in keys])}


def test_named_children_keep_their_source_and_short_complete_meanings(material_workspace):
    a, b = '板块75 道德立场#利他', '板块75 道德立场#利己'
    hiding, closeup = '板块56 对话目的#隐瞒', '板块60 镜头类型#特写镜头'
    causal, fixed = '板块91 场景结构检查#场景内部因果', '板块91 场景结构检查#场景数量'
    short = '板块48 章节结构#掩护'
    result = explicit(material_workspace, a, b, hiding, closeup, causal, fixed, short,
                      END_MARKER, '板块75 道德立场#空壳', '板块75 道德立场')
    assert result == {
        a: '以他人利益为先。', b: '以自身利益为先。', hiding: '不说姓名。', closeup: '放大局部细节。',
        causal: '每个动作都有前因。；回看他为何开门。', short: '先问清村里的分水规则。',
        '板块75 道德立场': '本板块子项：利己、利他。'}


def test_child_identity_across_pools_and_supported_numbered_shorthand(material_workspace):
    exact = '板块50 词汇控制#精确动词'
    longer = '板块50 词汇控制#精确动词鼓励使用'
    common = '板块50 词汇控制#通用动词限制使用'
    result = explicit(material_workspace, exact, longer, common, '板块50 词汇控制#精确',
                      '124.2', '124.2_按篇幅划分', '122.1_', '112.4', '7.2_正式条目')
    assert result == {exact: '去掉笼统动作。', longer: '优先使用的精确动词列表。；推、抬、攥。',
                      common: '约束通用词。', '124.2_按篇幅划分的小说种类': '依长度分型。',
                      '122.1_推进动力分类': '用欲望驱动。', '7.2_正式条目': '行动之后：；让阻碍改变下一步。'}


def test_purified_search_returns_specific_source_and_skips_machine_rule(material_workspace):
    causal = '板块91 场景结构检查#场景内部因果'
    hits = reader.retrieve_step_materials(material_workspace, 'draft_chapter', causal, limit=16, purify=True)
    excerpts = {item['key']: item['excerpt'] for item in hits}
    assert excerpts[causal] == '每个动作都有前因。；回看他为何开门。'
    assert '板块91 场景结构检查#场景数量' not in excerpts
    assert END_MARKER not in excerpts


def test_archived_definitions_are_for_exact_source_lookups_only(material_workspace):
    archived = {'板块60 镜头类型#特写镜头', '板块91 场景结构检查#场景内部因果'}
    for key in archived:
        hits = reader.retrieve_step_materials(material_workspace, 'draft_chapter', key, limit=1)
        assert hits[0]['key'] == key
        author = reader.retrieve_step_materials(material_workspace, 'draft_chapter', key, limit=16, for_author=True)
        assert not archived.intersection(item['key'] for item in author)
        assert not reader.retrieve_explicit_materials(material_workspace, 'draft_chapter', [(key, '')], for_author=True)
    for query in ('镜头类型 场景内部因果', '特写镜头', ''):
        related = reader.retrieve_step_materials(material_workspace, 'draft_chapter', query,
                                                 functional_hint='本步', limit=30)
        assert not archived.intersection(item['key'] for item in related)
    poisoned = '板块91 场景结构检查#场景内部因果'
    write_rows(material_workspace / 'materials_by_step' / '当前步骤' / '本步.jsonl',
               [(poisoned, '每章是否恰好4个场景。')])
    assert explicit(material_workspace, poisoned) == {}


def test_named_query_prioritizes_eligible_exact_key_in_step_or_general_pool(material_workspace, monkeypatch):
    root = material_workspace / 'materials_by_step'
    named = '板块91 场景结构检查#场景内部因果'
    outside = '板块72 自我约束#承诺'
    numbered = '141_未知性与探索性'
    write_rows(root / '当前步骤' / '近似匹配.jsonl',
               [(named + '的旁例', named), (outside + '的旁例', outside), (numbered + '的旁例', numbered)])
    write_rows(root / reader.GENERAL_POOL_NAME, [(outside, '约束自己的行为。'), (numbered, '寻找未知。')])
    specs = [{'filename': '近似匹配.jsonl', 'profiles': [PROFILE], 'retrieval_order': 1},
             {'filename': '本步.jsonl', 'profiles': [PROFILE], 'retrieval_order': 2}]
    monkeypatch.setattr(reader, 'read_step_manifest', lambda *args, **kwargs:
                        {'dir_name': '当前步骤', 'functional_files': specs})
    for key, stage in ((named, 'step_functional'), (outside, 'general_fallback'), (numbered, 'general_fallback')):
        for size in (1, 4):
            hits = reader.retrieve_step_materials(material_workspace, 'draft_chapter', key, limit=size, purify=True)
            assert (hits[0]['key'], hits[0]['stage']) == (key, stage)
            assert len(hits) <= size and len({item['key'] for item in hits}) == len(hits)
    hits = reader.retrieve_step_materials(material_workspace, 'draft_chapter', named, limit=1, purify=True,
                                         exclude_filenames={'本步.jsonl'})
    assert all(item['key'] != named for item in hits)


def test_named_reference_distinguishes_a_source_definition_from_a_craft_instruction(material_workspace):
    key = '板块55 语言风格#段中音律'
    pinned = reader.retrieve_explicit_materials(material_workspace, 'draft_chapter', [(key, '查原义')])
    by_name = reader.retrieve_step_materials(material_workspace, 'draft_chapter', key, limit=1, purify=True)
    for result in (pinned[0], by_name[0]):
        assert result['excerpt'] == '语言的音乐感。'
        assert result['excerpt_basis'] == 'source_definition_only'
    assert all(row['key'] != key for row in reader.retrieve_step_materials(
        material_workspace, 'draft_chapter', '搬动家里的石磨', limit=12, purify=True))


def test_inexact_colon_lead_in_cannot_modify_an_exact_source(material_workspace):
    key = '板块75 道德立场#利他'
    write_rows(material_workspace / 'materials_by_step' / '当前步骤' / '本步.jsonl',
               [(key, '只考虑自己的利益：')])
    assert explicit(material_workspace, key) == {key: '以他人利益为先。'}



def test_author_projection_keeps_source_queries_and_unrelated_entries(material_workspace):
    from nw.narrative_paradigms import get_explicit_material_specs
    from nw.substep_pipeline import compile_sub4b_briefing

    key = '145_五节点链条'
    raw = '在每个场景中完整展示五个节点，并且必须通过身体信号表现心理。'
    sibling = '板块145 五节点链条#不同用途'
    different = '有其他人在场影响证词时，留下证人的观察。'
    write_rows(material_workspace / 'materials_by_step' / '当前步骤' / '本步.jsonl',
               [(key, raw), (sibling, different)])
    specs = get_explicit_material_specs('4B')
    original = reader.retrieve_explicit_materials(material_workspace, 'chapter_card', specs)
    author = reader.retrieve_explicit_materials(material_workspace, 'chapter_card', specs, for_author=True)
    assert [(r['key'], r['excerpt']) for r in original] == [(key, raw)]
    briefing = compile_sub4b_briefing({'step_materials': author})
    assert author[0]['excerpt_basis'] == 'author_application'
    assert '哪项选择改变了结果' in briefing and '完整展示五个节点' not in briefing
    ordinary = reader.retrieve_step_materials(material_workspace, 'review_and_update', key,
                                               limit=1, purify=True, for_author=True)
    assert ordinary[0]['key'] == key
    assert '行动改变了什么' in ordinary[0]['excerpt']
    other = reader.retrieve_step_materials(material_workspace, 'review_and_update', sibling,
                                            limit=1, purify=True, for_author=True)
    assert other[0]['excerpt'] == different
    assert reader.retrieve_explicit_materials(material_workspace, 'chapter_card', specs) == original


def test_author_style_and_relationship_notes_are_scoped(material_workspace):
    from nw.narrative_paradigms import get_explicit_material_specs

    key = '106.1_全篇语言风格统一'
    game = '150_人性博弈'
    excerpt = '核对全篇叙述的语气一致性，并通过指定身体信号呈现。'
    write_rows(material_workspace / 'materials_by_step' / '当前步骤' / '本步.jsonl',
               [(key, excerpt), (game, '每次相见都要写成利益交换与结盟的博弈。')])
    exact = reader.retrieve_step_materials(material_workspace, 'review_and_update', key,
                                           purify=True, for_author=True, limit=1)[0]
    assert '叙述距离' in exact['excerpt'] and '身体信号' not in exact['excerpt']
    assert reader.retrieve_explicit_materials(material_workspace, 'review_and_update', [(key, '')])[0]['excerpt'] == excerpt
    active = reader.retrieve_explicit_materials(material_workspace, 'story_cards',
                                               get_explicit_material_specs('2C'), for_author=True)
    assert len(active) == 1 and active[0]['key'] == game
    assert '双方确有条件要谈' in active[0]['excerpt']
    assert '每次相见' not in active[0]['excerpt']
