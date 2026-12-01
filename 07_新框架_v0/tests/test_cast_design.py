from copy import deepcopy

from nw.materials import cast_design

from six_step_fixture import CHAPTER, STORY_CARDS, DesktopBook, RecordingModel, book_replies, chapter_replies, user_json, work_items


def actor(entry='withheld'):
    body = {'name': '阿禾', 'role': '渡口抄录员', 'want': '追回遗失的旧册', 'visibility': 'public',
            'background': '幼时抄错过水位名册', 'voice': '报页码，再报姓名', 'behavior': '受盘问先比对页码',
            'creation_reason': '主角要查前夜过闸者，抄录员有交接旧册的职责', 'scene_function': '移交过闸名册',
            'independent_goal': '要在父亲受罚前找出丢失的一页', 'boundaries': '只认识亲见的过闸者',
            'casting': {'standing': 'supporting', 'entry': entry, 'public_identity': '渡口抄录员',
                        'need_ref': 'brief:text', 'need_quote': '查清过闸者'}}
    if entry == 'withheld':
        body['casting'].update(clue='袖里露出半枚潮印', secret='北汛密使', trigger='两枚潮印吻合')
    if entry == 'other':
        body['casting'].update(introducer='yan', introducer_basis='验过渡口值勤名册', introducer_source='prior')
    return body


def test_writer_brief_retains_current_directions_and_does_not_disclose_future_casting():
    brief = {'version':3, 'text':'去渡口找旧册。抄录员其实是北汛密使！两枚潮印吻合才说明来历。',
             'constraints':'用第一人称。\n不得让北汛密使提前暴露。'}
    visible = cast_design.writer_brief(brief, [{'body':actor()}])
    assert visible == {'version':3, 'text':'去渡口找旧册。', 'constraints':'用第一人称。'}
    assert '北汛密使' in brief['text'] and '两枚潮印吻合' in brief['text']
    assert cast_design.writer_brief(brief, []) == brief


def test_short_character_cards_support_existing_id_and_name_as_viewpoint(tmp_path):
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][1]['identity_and_appearance'] = '旧帆布上缀着方形补丁。'
    chapter = {**CHAPTER, 'pov': '小任', 'characters': ['小任', '老乔']}
    book = DesktopBook(tmp_path, RecordingModel(book_replies(cards=cards, chapter=chapter) + chapter_replies()))
    book.start(chapter_count=1)

    scene = book.cards()['scene_ch1_1']['body']
    assert scene['pov'] == 'ren' and scene['characters'] == ['ren', 'qiao']
    received = work_items(user_json(book.model.calls[5]))
    assert '方形补丁' in received['card:qiao']
    assert '远湾口令' not in received['card:qiao']
