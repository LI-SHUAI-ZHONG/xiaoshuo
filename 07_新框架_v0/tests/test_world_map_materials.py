"""World map design gets the author's prompt and the selected genre label only."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nw import project_card
from nw.llm import openai_compat
from nw.task_models import INITIAL_WORLD_TEXT_VERSION, validate_task_output
from nw.world_map import (
    INITIAL_WORLD_PROMPT, WORLD_MAP_PROMPT, compile_initial_world_briefing,
    compile_world_map_briefing, world_map_payload, world_map_selection,
)


def test_world_map_frozen_package_contains_only_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = {'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU'], 'tropes': ['TR_SHENGJI']}
    label = '男频 › 都市 + 高武 › 升级流'
    card = {'combo': raw, 'combo_profile': {'label': label}, 'author_idea': '构想',
            'golden_finger_hint': '金手指', 'length_preferences': {'length_mode': 'tiered', 'target_words': 1_000_000},
            'combo_playbook': {'rules': ['额外说明']}}
    monkeypatch.setattr(project_card, 'project_card_reference', lambda store: {'card': card})
    payload = world_map_payload(SimpleNamespace(store=object()), {'genre_ids': ['GENRE_XUANHUAN']})
    assert payload == {
        'selection': {'combo': raw, 'label': label},
        'book_context': {
            'length_preferences': {'length_mode': 'tiered', 'target_words': 1_000_000},
            'author_idea': '构想',
            'golden_finger_hint': '金手指',
        },
    }
    briefing = compile_world_map_briefing(payload)
    assert briefing.splitlines() == [
        label,
        '预计篇幅：约 100 万字（标准长篇）',
        '作者构想：构想',
        '金手指方向：金手指',
    ]
    assert '额外说明' not in briefing and 'GENRE_XUANHUAN' not in briefing


def test_old_packages_ignore_attached_references() -> None:
    payload = {'step_materials': [{'key': '31.2_地理结构', 'excerpt': '额外条目'}],
               'project_card_reference': {'card': {'genres': [{'id': 'GENRE_DUSHI', 'name': '都市'}]}}}
    assert compile_world_map_briefing(payload) == '都市'
    payload['selection'] = {'label': '男频 › 都市 + 高武 › 升级流'}
    assert compile_world_map_briefing(payload) == payload['selection']['label']


def test_original_selection_without_direction_or_contract() -> None:
    combo = {'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_GAOWU', 'AT_CHONGSHENG'],
             'tropes': ['TR_TIANFU', 'TR_SHENGJI']}
    card = {'combo': combo, 'author_idea': '构想', 'combo_profile': {
        'channel_name': '男频', 'main_type_name': '都市', 'label': '男频 › 都市 + 重生 + 高武 › 升级流 / 天赋觉醒',
        'sub_types': ['AT_CHONGSHENG', 'AT_GAOWU'], 'sub_type_names': ['重生', '高武'],
        'tropes': ['TR_SHENGJI', 'TR_TIANFU'], 'trope_names': ['升级流', '天赋觉醒'],
        'legacy_type_ids': ['GENRE_DUSHI', 'GENRE_XUANHUAN'],
    }}
    selection = world_map_selection(card, {})
    assert selection == {'combo': combo, 'label': '男频 › 都市 + 高武 + 重生 › 天赋觉醒 / 升级流'}
    content = compile_world_map_briefing({
        'selection': selection, 'substep_1a_contract': {'title': '立项'}, 'approved_direction': '方向短案',
        'brief': {'text': '构想'}, 'project_card_reference': {'card': card},
    })
    assert content == selection['label']


def test_initial_world_verbatim_input_and_output() -> None:
    selection = '男频 › 都市 + 高武 › 升级流'
    atlas = '世界设定：高武世界\r\n\r\n区域：海岛\n地点：海港  \n'
    payload = {'selection_text': selection, 'map_text': atlas, 'brief': {'text': '作者构想'},
               'step_materials': ['其他资料'], 'approved_direction': '方向短案'}
    assert compile_initial_world_briefing(payload) == selection + '\n\n' + atlas
    raw = '区域：海岛\n\n地点：海港  \n'
    assert validate_task_output('material_work', raw, prompt_version=INITIAL_WORLD_TEXT_VERSION) == {'text': raw}
    with pytest.raises(ValueError, match='世界初始设定'):
        validate_task_output('material_work', '   \n', prompt_version=INITIAL_WORLD_TEXT_VERSION)


@pytest.mark.parametrize('prompt', [WORLD_MAP_PROMPT, INITIAL_WORLD_PROMPT])
def test_relay_does_not_add_hints_even_on_retry(monkeypatch: pytest.MonkeyPatch, prompt: str) -> None:
    user = '男频 › 都市 + 高武 › 升级流'
    if prompt == INITIAL_WORLD_PROMPT:
        user += '\n\n' + '地点：测试场地\n' * 1600
    messages = [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': user}]
    relay = openai_compat.OpenAICompatProvider('http://localhost/v1', 'unused')
    tool = {'choices': [{'finish_reason': 'tool_calls', 'message': {'content': ''}}]}
    stop = {'choices': [{'finish_reason': 'stop', 'message': {'content': 'ok'}}]}
    post = Mock(side_effect=[(tool, None), (stop, None), (stop, None)])
    monkeypatch.setattr(openai_compat, 'post', post)
    monkeypatch.setattr(openai_compat, 'is_leaked_english_thinking_only', Mock(side_effect=[True, False]))
    result = relay.generate(messages, model='gemini-4-local', _preserve_messages=True)
    assert result.text == 'ok'
    assert post.call_count == 3
    for call in post.call_args_list:
        assert '_preserve_messages' not in call.args[1]
        assert call.args[1]['messages'] == messages
