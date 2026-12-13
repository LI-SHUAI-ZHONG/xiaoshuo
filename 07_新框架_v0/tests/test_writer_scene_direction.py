import json

from nw.context.briefing_compiler import compile_writer_briefing
from nw.voice_specs import build_writer_voice_packet, infer_scene_function


def test_directed_scene_preserves_focus_and_continuity_without_an_extra_camera_recipe():
    scene = {
        'scene_header': '旧码头',
        'action_and_natural_turn': '船工先把最后一户送上船，才回去取他自己的包。',
        'focus_and_omission': '等水退的半日略过，留下他折返时才看见的空泊位。',
        'protagonist_inner_shift': '早知水会退，他原想把包留到明天。',
        'key_plot_actions': ['窗口的桅灯仍亮着，救援船靠它找到了渡口。'],
        'rule_in_action': '缆绳未解就不能开船。',
        'state_delta': '守渡人接管了东岸。',
    }
    book = {'chapter_script': [scene], 'target_words_hint': '本章约一千字',
            'chapter_hook': '海面上还有两盏灯。', 'chapter_payoff': scene['state_delta']}
    rendered = compile_writer_briefing({'items': [
        {'source': 'scene:dock', 'text': json.dumps(book, ensure_ascii=False)},
    ]})
    for field in ('action_and_natural_turn', 'focus_and_omission', 'protagonist_inner_shift',
                  'state_delta', 'rule_in_action'):
        assert scene[field] in rendered
    assert scene['key_plot_actions'][0] in rendered
    assert book['target_words_hint'] in rendered
    assert book['chapter_hook'] in rendered
    assert rendered.count(scene['state_delta']) == 1
    assert rendered.count(scene['rule_in_action']) == 1
    assert rendered.index('世界条件备查') > rendered.index('这场的详略')
    assert '场内多镜头流转' not in rendered
    assert '撑满篇幅' not in rendered


def test_multi_scene_chapter_does_not_take_an_unrelated_voice_example():
    spec = {'enabled': True, 'micro_contrasts': [
        {'scene_function': 'confrontation', 'label': '双方谈价'},
    ], 'custom_notes': '祖母说话喜欢留半句。'}
    scenes = [{'scene_header': '车站'}, {'scene_header': '家中'}]
    mode = infer_scene_function({'chapter_script': scenes})
    packet = build_writer_voice_packet(spec, scene_function=mode)
    assert packet['micro_contrasts'] == []
    assert packet['author_voice_notes'] == spec['custom_notes']
    composite = {'action_and_natural_turn': '破晓炼石，黄昏探病。', 'focus_and_omission': '探病处详写。'}
    assert infer_scene_function({'chapter_script': [composite], 'conflict': '明日要面对逼问'}) == ''
    for row in scenes:
        row['scene_function'] = 'confrontation'
    mode = infer_scene_function({'chapter_script': scenes})
    assert build_writer_voice_packet(spec, scene_function=mode)['micro_contrasts'][0]['label'] == '双方谈价'


def test_directed_scene_gets_the_quota_that_changes_the_choice_without_the_inventory():
    scene = {
        'action_and_natural_turn': '水涨起来时，渡娘先把孩子送上船。',
        'focus_and_omission': '写她决定让谁上船。收缆和整理行李带过。',
        'rule_in_action': '渡船余位决定谁必须留在岸上。',
    }
    cursor = {'resources_and_inventory': {'渡船余位': '仅剩一位', '行李箱': '三把锁，一把备用钥匙'}}
    book = {'chapter_script': [scene], 'world_cursor_in': cursor, 'world_cursor_out': cursor}
    package = {'items': [
        {'source': 'scene:river', 'text': json.dumps(book, ensure_ascii=False)},
        {'source': 'fact-ledger', 'text': json.dumps({'lines': [
            '__WORLD_CURSOR__ = 行李箱有三把锁；钥匙来路待核', '河床高度 = 高于镇南小路',
        ]}, ensure_ascii=False)},
    ]}
    rendered = compile_writer_briefing(package)
    assert rendered.count('仅剩一位') == 1
    assert '河床高度' in rendered
    assert '行李箱' not in rendered and '备用钥匙' not in rendered
    assert book['world_cursor_out'] == cursor

    # A sparse, older card may use the opening cursor as its only account of the situation.
    book['chapter_script'] = [{'scene_header': '渡口'}]
    package['items'][0]['text'] = json.dumps(book, ensure_ascii=False)
    assert '仅剩一位' in compile_writer_briefing(package)


def test_event_alone_does_not_turn_into_a_staging_or_inventory_assignment():
    from nw.first_principles_compiler import compile_step4c_script_list

    event = '同意迁村的名单上有母亲的签字。她明明不会写字，阿枝决定去问经手人。'
    scene = {'action_and_natural_turn': event}
    cursor = {'resources_and_inventory': {'公章': '两枚', '纸': '四摞'}}
    card = {'chapter_script': [scene], 'world_cursor_in': cursor}
    assert compile_step4c_script_list([scene]) == [scene]
    brief = compile_writer_briefing({'items': [
        {'source': 'scene:roster', 'text': json.dumps(card, ensure_ascii=False)}
    ]})
    assert brief.count(event) == 1
    for unrelated in ('公章', '四摞', '场内多镜头流转', '段落技法'):
        assert unrelated not in brief
