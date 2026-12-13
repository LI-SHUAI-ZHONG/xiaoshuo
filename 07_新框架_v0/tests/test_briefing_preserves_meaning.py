import json

import pytest

from nw.context.briefing_compiler import compile_writer_briefing
from nw.genre_kb_bridge import format_positive_writer_diction_and_artistry_cue, get_genre_diction_profile


@pytest.mark.parametrize('scripted', [False, True])
def test_writer_briefing_preserves_negation_in_selected_sources(scripted):
    scene = {'pov': '阿慈'}
    action = '阿慈写下借据（绝不代父认债），将印章递给管事（严禁第三人代签）。'
    if scripted:
        scene.update(chapter_script=[{'scene_header': '石阶', 'action_and_natural_turn': action}], zoom_mode='近景')
    attitude = {
        'name': '不认命的人',
        'bound_trigger': '未收信，不得提前认亲',
        'trigger_cognition': '对强敌示弱，但绝不认命',
        'dialogue_channel': '他说话很轻，绝不卑微讨饶。切忌把礼让当作臣服。',
        'behavior_channel': '不要交出信物，避开哨兵；勿惊动病人，未走过石桥。',
    }
    example = {'category_name': '未出口的称呼', 'title': '不要回头', 'after_craft': '他避开她的眼睛，说：“严禁揭封。”'}
    facts = ['木匣共有三层，禁止现场改数。', '未读到末页，严禁越界提前剧透未揭示真相。']
    source_items = {
        'scene:test': scene, 'attitude-matrix': [attitude],
        'expression-craft': [example], 'fact-ledger': {'lines': facts},
    }
    package = {'items': [{'source': key, 'text': json.dumps(value, ensure_ascii=False)}
                         for key, value in source_items.items()]}
    briefing = compile_writer_briefing(package)
    for text in [*attitude.values(), *example.values(), *facts]:
        assert text in briefing
    if scripted:
        assert action in briefing


def test_writer_keeps_etiquette_conditions_and_custom_diction(monkeypatch):
    from nw import genre_kb_bridge as genre

    etiquette = '来客先自报姓名，绝不代同行者作答；没有答应便不能通传。'
    monkeypatch.setattr(genre, 'get_genre_interaction_profile', lambda *args, **kwargs: {'address_and_etiquette': etiquette})
    monkeypatch.setattr(genre, 'get_human_nature_value_profile', lambda *args, **kwargs: {'step5_human_nature_cue': '让对方先开口。'})
    assert etiquette in compile_writer_briefing({'items': []})

    profile = get_genre_diction_profile(['GENRE_XUANHUAN'])
    assert profile['review_word_guidance'] in profile['cue']
    assert profile['review_word_guidance'] not in format_positive_writer_diction_and_artistry_cue(profile)
    custom = '她顾忌兄长，避开西门；严禁动火时，绝不点灯。'
    assert custom in format_positive_writer_diction_and_artistry_cue({**profile, 'cue': custom})
