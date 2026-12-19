"""创作资料完整性、单项读取与分类证据回归。"""
import json
import re
from pathlib import Path

import pytest

from nw.creation_knowledge import EXTRA_METHODS, STAGES, method_for_step, topic_for
from nw.studio.combo_taxonomy import (
    ATOMIC_TYPES, TROPES, classify_combo_from_decomposition, detect_book_combo,
    filter_tropes_and_combos, normalize_combo_spec, taxonomy_payload,
)
from nw.studio.library import LibraryService
from nw.studio.production_inputs import freeze_wizard
from nw.world_map_materials import world_map_selection


def test_each_item_is_independently_retrievable() -> None:
    catalog = taxonomy_payload()
    json.dumps(catalog, ensure_ascii=False)
    rows = [*ATOMIC_TYPES, *TROPES, *catalog['supplementary_methods']]
    assert len(rows) == len({row['name'] for row in rows})
    assert {row['id'] for row in catalog['supplementary_methods']} == set(EXTRA_METHODS)
    assert len({row['desc'] for row in rows}) == len(rows)
    for row in rows:
        topic = topic_for(row['id'])
        assert topic is topic_for(row['name'])
        assert topic.essence == row['desc']
        assert topic.purpose == row['creative_role']
        assert {'立项', '大纲'} <= set(topic.methods)
        assert re.search(r'\]\(https?://[^)]+\)', topic.sources)
        for step in STAGES:
            result = method_for_step([row['id'], row['name']], step)
            expected = topic.methods.get(step)
            assert result == (f'【{topic.name}】{expected}' if expected else '')
            assert 'http' not in result


def test_related_terms_do_different_work() -> None:
    assert topic_for('系统').purpose != topic_for('系统流').purpose
    assert topic_for('诸天无限').purpose != topic_for('无限流').purpose
    assert topic_for('悬疑').purpose != topic_for('推理').purpose != topic_for('探案流').purpose
    assert method_for_step(['系统', '系统流'], '2A') == method_for_step('系统', '2A')
    assert method_for_step('系统流', '3A') and not method_for_step('系统', '3A')
    assert method_for_step('KM_PRACTICE', '5B') == method_for_step('自主修炼', '正文')
    assert '利己' not in topic_for('凡人流').essence
    with pytest.raises(KeyError):
        topic_for('未登记的类型')
    with pytest.raises(ValueError):
        method_for_step('都市', '取材')


def test_specific_stage_omits_unrelated_material() -> None:
    keys = ['AT_DUSHI', 'AT_CHONGSHENG', 'AT_GAOWU', 'TR_SHENGJI']
    assert method_for_step(keys, '世界地图设计') == method_for_step(['都市', '高武'], '地图')
    assert method_for_step(keys, '3U') == method_for_step('升级流', '分章')
    assert method_for_step(keys, '3B') == method_for_step(keys, '3c') != method_for_step(keys, '3A')
    assert method_for_step('重生', '4A') != method_for_step('重生', '4B')
    assert '【重生】' in method_for_step(keys, '1a')
    assert '天赋觉醒' not in method_for_step(keys, '1B')
    assert '【自主修炼】' not in method_for_step(keys, '正文')
    assert method_for_step(['凡人流', '升级流'], '地图') == ''


@pytest.mark.parametrize('channel', ['male', 'female'])
def test_fanren_is_a_method_not_an_automatic_assignment(channel: str) -> None:
    def available(main: str, *sub: str) -> set[str]:
        options = filter_tropes_and_combos(channel, main, sub)
        return {row['id'] for row in options['eligible_tropes']}

    assert 'TR_FANREN' in available('AT_XIANXIA')
    assert 'TR_FANREN' in available('AT_DUSHI', 'AT_GAOWU')
    assert 'TR_FANREN' not in available('AT_DUSHI')
    assert detect_book_combo('修仙', '', force_channel=channel)['tropes'] == []
    assert 'TR_FANREN' not in detect_book_combo('修仙', '法器和灵石很常见，谨慎保命。', force_channel=channel)['tropes']


def test_no_default_tropes_when_evidence_is_missing(tmp_path: Path) -> None:
    idea = '重回武考前一个月，上一世连武者都没考上的穷学生，决定去争姐姐失踪那趟夜车的随车武者名额。'
    detected = detect_book_combo('都市高武', idea)
    assert detected['tropes'] == [] and detected['evidence']['trope_hits'] == {}
    spec = {'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_CHONGSHENG', 'AT_GAOWU'], 'tropes': []}
    lib = LibraryService(tmp_path)
    profile = lib.filter_combo_options(spec)['combo_profile']
    assert profile['label'] == '男频 › 都市 + 重生 + 高武'
    assert profile == normalize_combo_spec(spec)
    frozen = freeze_wizard({'title': '夜车', 'idea': idea, 'design_mode': 'manual', 'combo': spec}, lib, six_step=True)
    assert frozen['combo_id'] == profile['id']
    assert frozen['combo_id'] != normalize_combo_spec(dict(spec, tropes=['TR_SHENGJI']))['id']
    assert lib.filter_combo_options(profile)['combo_profile'] == profile
    for explicit in ([], ['TR_SHENGJI']):
        result = classify_combo_from_decomposition(
            '凡人修仙', '一位修仙者', synthesis={'inferred_combo': {
                'main_type': 'AT_XIANXIA', 'channel': 'male', 'tropes': explicit,
            }},
        )
        assert result['tropes'] == explicit
        assert '凡人流' not in result['evidence']['trope_hits']


def test_restoring_an_existing_selection_retains_the_authors_choices(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path)
    spec = {'channel': 'male', 'main_type': 'AT_YANQING', 'sub_types': ['AT_KEHUAN', 'AT_GAOWU'], 'tropes': []}
    profile = lib.filter_combo_options(spec)['combo_profile']
    restored = lib.filter_combo_options(profile)
    assert restored['sub_types'] == spec['sub_types']
    assert profile == restored['combo_profile']
    assert world_map_selection({'combo': spec, 'combo_profile': profile}, {})['label'] == '男频 › 言情 + 科幻 + 高武'
    legacy = {'channel': 'male', 'main_type': 'AT_WUXIA', 'tropes': ['TR_FANREN']}
    assert lib.filter_combo_options(legacy)['combo_profile'] == normalize_combo_spec(legacy)
