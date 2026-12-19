"""Exercise the Studio story handoff with isolated, recorded model replies."""
import json

import pytest

from nw.studio.combo_taxonomy import TROPE_MAP
from nw.studio.production import ProductionService

import six_step_fixture
from cast_design_fixture import opening_inputs
from six_step_fixture import DIRECTION_GATE, PROPOSAL_HEADINGS, DesktopBook, RecordingModel, desktop_config, proposal


IDEA = '修瓷铺学徒想在旧货市场拆迁前找回母亲寄卖的白瓷盏。'
OTHER = proposal(
    '都市收藏圈的行业群像。', '名家瓷和民窑日用瓷的审美差异。',
    '鉴宝侧重窑口辨识，逆袭侧重收藏眼界和市场影响力。',
    '草根藏家欣赏民窑，资深买家推崇名家。', '三十万字的空间来自各地窑口与不同收藏群体。',
)
SELECTED = proposal(
    '都市手艺人题材，面向喜欢鉴宝和小人物成长的读者。',
    '瓷器旧伤里的独家记忆，残缺之物也有完整的身世。',
    '鉴宝提供辨别新旧修补的乐趣，逆袭聚焦手艺人独立谋生的底气。',
    '修瓷学徒渴望凭本事立足，师门人情与器物原主的利益难以两全。',
    '三十万字，以器物来历的丰富性、手艺精进及师徒观念分歧支撑长篇。',
)
TROPES = ['TR_JIANBAO', 'TR_NIXI']
CONTRACT = {
    'title': '仓底单',
    # A design longer than the old 420-character cutoff, independent of the approved proposal.
    'contract_summary': (
        '[FAKE] 这是一部面向城市手艺爱好者的鉴宝成长小说。全书的趣味在于同一件器物的三种价值。'
        '买家的眼里有品相和行情，修瓷人的眼里有修复成本与手法，原主的眼里有家传旧物的独特记忆。'
        '残瓷上不起眼的锔钉、磨损和旧补色，既是判断工艺的依据，也能保留几代人的生活习惯。\n'
        '学徒许安的长处是手感和耐心，熟悉日用粗瓷的磨痕，欠缺名窑的知识和独立议价的经验。'
        '眼力的边界在于旧痕只能说明器物经历过怎样的修补，无法替人判断旧物真正的归属。'
        '作为儿子，他在意母亲对白瓷盏的感情。作为学徒，他渴望有自己的客源，也珍惜师门的声誉。'
        '他与掌柜林和之间的主要分歧，在于修补痕迹究竟是压低价格的瑕疵，还是每只老盏独有的身份。\n'
        '全书的成长尺度既有手艺上的眼界、判断与表达，也有社会关系中的信用与选择权。'
        '旧市场里寄卖行、修瓷铺和各家摊主对彼此的依赖，给个人成长留下足够复杂的空间。'
        '普通家庭的日用瓷、行家眼中的孤品和修补过数次的家传瓷，分别承载生活、审美和亲情。'
        '贯穿全书的核心悬念是，手艺人有没有能力在保全一件器物的同时，也保全它与旧主之间的联系。'
    ),
    'protagonist_daily_life_base': '按件计酬的修瓷铺学徒，家中拮据。',
    'protagonist_want': '渴望凭真本事拥有自己的铺面。',
    'protagonist_payoff_dna': '熟悉粗瓷的磨痕，对名窑与行情了解有限。',
    'story_drive_mode': '从靠师门接活到凭辨物本领赢得自己的客源，能独立定价、承担退赔。',
    'no_easy_exit': '全家的生计和师门信用紧紧相连。',
    'core_conflict_direction': '旧主的权益与师门的声誉时有冲突。',
    'core_selling_point': '金缮接缝里藏着一只盏独有的身世。',
    'reader_promise': '独立开铺的底气来自真实的辨物本领与口碑。',
    'combo_design_blueprint': '鉴宝聚焦旧修手法，逆袭重在学徒对自身手艺的定价权。',
}
OUTLINE = {
    'title': '仓底单',
    'text': '[FAKE] 许安从两片异样的盏底找出一批重号旧单。他押上工钱替失主配对，赢得客人，却不得不将家中最后一只盏物归原主。',
    'opening_hook': '许安抱着一袋碎瓷从清仓队里挤出来，认出了第二个盏底。',
    'ending_direction': '许安退费还盏，独自开铺。',
    'key_turns': '许安追出重号旧单，失主指认最后一只盏。', 'choice': '许安把家中最后一只盏归还失主。',
    'protagonist_name': '许安',
    'protagonist_events': [dict(event_id='M-01', time_id='T-01', stage='清仓', goal='找回白瓷盏',
                                action='拿工钱作保查重号单', effect='查出真正的失主', encounter_ids=[])],
    'core_cast': [
        {'id': 'char_xu', 'name': '许安', 'role': '修瓷学徒', 'appear_stage': '开篇',
         'story_function': '发现重号的寄卖单。'},
        {'id': 'char_lin', 'name': '林和', 'role': '寄卖行掌柜', 'appear_stage': '卷一中段',
         'story_function': '交出旧账，指认提货人。'},
    ],
    'world_and_cast_needs': '寄卖行凭单提货，掌柜要在拆迁前结清欠账。',
    'story_segments': [
        {'title': '清仓与认领', 'volume_indices': [1, 2], 'event_ids': ['M-01'],
         'story': '许安找出重号旧单，逐家找回失主，最后认出自家收藏的盏也该归还。'},
    ],
    'volume_roadmap': [
        {'volume_index': 1, 'story': '清仓时认出重号单，许安拿工钱作保，换来查旧账的机会。', 'title': '清仓', 'chapter_span': '1-20', 'opening_deadlock': '封仓在即。',
         'protagonist_journey': '重新拼合碎瓷。', 'core_conflict': '师父劝退。',
         'volume_climax': '许安查到重号旧单。'},
        {'volume_index': 2, 'story': '寻访各家后，他把自家那只盏也交还了旧主。', 'title': '还盏', 'chapter_span': '21-40', 'opening_deadlock': '失主难寻。',
         'protagonist_journey': '逐一为失主配对。', 'core_conflict': '母亲坚持留盏。',
         'volume_climax': '许安归还最后一只盏。'},
    ],
}


def _outline_book(tmp_path, monkeypatch, replies, *, review=False, direction_review=True):
    def natural_config(workspace):
        cfg = desktop_config(workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        object.__setattr__(cfg, 'substeps_mode', 'on')
        return cfg

    design_inputs = ProductionService._design_inputs

    def stop_at_outline(*args, **kwargs):
        inputs = design_inputs(*args, **kwargs)
        if review:
            inputs['enable_outline_gate'] = {'enabled': True}
        return {**inputs, 'confirm_steps': {'book_outline': True}}

    monkeypatch.setattr(six_step_fixture, 'desktop_config', natural_config)
    monkeypatch.setattr(ProductionService, '_design_inputs', staticmethod(stop_at_outline))
    book = DesktopBook(tmp_path, RecordingModel([*replies[:2], *opening_inputs(), *replies[2:]]))
    book.create(title='仓底单', idea=IDEA, direction_review=direction_review, length_mode='tiered',
                target_words=300000, combo={
                    'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': [], 'tropes': TROPES,
                })
    assert not book.model.calls
    return book


def _user_text(call):
    return '\n'.join(m['content'] for m in call if m['role'] == 'user')


def _snapshots(book):
    with book.open() as store:
        return [json.loads(row[0]) for row in store.connection.execute(
            'SELECT package_json FROM input_manifests'
        )]


def test_studio_without_direction_review_writes_proposal_then_design_then_story(tmp_path, monkeypatch):
    book = _outline_book(tmp_path, monkeypatch, [SELECTED, CONTRACT, OUTLINE], direction_review=False)
    result = book.confirm_card()
    assert result['job']['step'] == 'sixstep:book_outline:confirm', result.get('reason')
    proposal, design, world, cast, relations, story = book.model.calls
    assert '失单须由经手人具保' not in _user_text(world)
    assert '能认出补过两次的旧釉' not in _user_text(cast)
    for call in (world, cast, relations):
        assert SELECTED in _user_text(call) and CONTRACT['contract_summary'] in _user_text(call)
        assert OUTLINE['text'] not in _user_text(call)
    for call in (cast, relations, story):
        assert '失单须由经手人具保' in _user_text(call)
    for call in (relations, story):
        assert '能认出补过两次的旧釉' in _user_text(call)
    assert all(key in proposal[0]['content'] for key in PROPOSAL_HEADINGS)
    assert 'contract_summary' not in proposal[0]['content']
    assert 'contract_summary' in design[0]['content'] and 'no_easy_exit' in design[0]['content']
    assert 'opening_hook' not in design[0]['content'] and 'opening_hook' in story[0]['content']
    assert '分节报告' not in _user_text(proposal)
    assert _user_text(proposal).count(IDEA) == 1 and SELECTED not in _user_text(proposal)
    assert _user_text(design).count(SELECTED) == _user_text(story).count(SELECTED) == 1
    assert all(value in _user_text(story) for value in CONTRACT.values())
    book.reopen()
    saved = book.cards()['book_outline']['body']
    assert saved['opening_design']['character_cards'][0]['id'] == 'char_xu'
    assert saved['opening_design']['character_relations'] == []
    assert saved['project_proposal'] == SELECTED and saved['contract_summary'] == CONTRACT['contract_summary']
    assert saved['text'] == OUTLINE['text'] and saved['story_segments'] == OUTLINE['story_segments']
    snapshots = _snapshots(book)
    assert any(s.get('substep_1a_contract') == CONTRACT and s.get('project_proposal') == SELECTED for s in snapshots)
    assert all(not s.get('approved_direction') for s in snapshots)


def test_studio_without_direction_review_requires_complete_proposal_before_outline(tmp_path, monkeypatch):
    # An unselected project still requires a readable proposal before its design can start.
    book = _outline_book(tmp_path, monkeypatch, [CONTRACT], direction_review=False)
    result = book.confirm_card()
    assert result['status'] == 'BLOCKED', result.get('reason')
    assert result['job']['step'] == 'direction:book:auto_proposal'
    assert len(book.model.calls) == 1 and 'book_outline' not in book.cards()


@pytest.mark.parametrize('case', ['direct', 'editorial', 'incomplete', 'still-incomplete'])
def test_studio_natural_direction_contract_outline_survive_reopen(tmp_path, monkeypatch, case):
    repair = case != 'direct'
    review = case == 'editorial'
    replies = [OTHER + '\n---\n' + SELECTED, CONTRACT]
    if repair:
        original = {**OUTLINE, 'text': '[FAKE] 初稿中许安拼出第二只盏，掌柜随即改口，许安得以开铺。'}
        del original['world_and_cast_needs']
        feedback = {
            'verdict': 'rework_outline',
            'weaknesses': ['初稿没有交代白瓷盏的归属。'],
            'surgical_upgrade': '写出最后一位失主如何改变许安的决定。',
        }
        replies.append(original)
        if review:
            replies.append(feedback)
    replies.append(original if case == 'still-incomplete' else OUTLINE)
    book = _outline_book(tmp_path, monkeypatch, replies, review=review)
    model = book.model
    direction = book.confirm_card()
    assert direction['job']['step'] == DIRECTION_GATE, direction.get('reason')
    assert [row['text'] for row in direction['gates'][0]['target']['candidates']] == [OTHER, SELECTED]
    book.reopen()
    result = book.choose_direction(index=1)
    if case == 'still-incomplete':
        assert result['status'] == 'BLOCKED', result.get('reason')
        assert result['job']['step'] == 'sixstep:book_outline:upgrade1'
        assert original['text'] in model.calls[-1][-1]['content']
        assert 'book_outline' not in book.cards()
        return
    assert result['job']['step'] == 'sixstep:book_outline:confirm', result.get('reason')
    assert len(model.calls) == len(replies) + 3
    outline_calls = model.calls[:2] + model.calls[5:]
    tasks = [call[0]['content'] for call in outline_calls]
    assert '小说立项书' in tasks[0]
    assert '全书设计纲要' in tasks[1] and 'contract_summary' in tasks[1]
    for key in ('opening_hook', 'key_turns', 'volume_roadmap', 'macro_events_and_schemes'):
        assert key not in tasks[0] and key not in tasks[1] and key in tasks[2]
    if review:
        assert '中段' in tasks[3] and '原稿' in tasks[3]
    prompts = [_user_text(call) for call in outline_calls]
    for call in model.calls[2:]:
        assert SELECTED in _user_text(call) and OTHER not in _user_text(call)
    for prompt in prompts[2:]:
        assert '能认出补过两次的旧釉' in prompt and '失单须由经手人具保' in prompt
    for prompt in prompts:
        assert not prompt.lstrip().startswith('{')
        assert prompt.count(IDEA) == 1
        assert '300,000' in prompt and '立项参数' not in prompt
        assert all(term not in prompt for term in ('功法武技', '丹药', '前30章三拍', '150–200万字', '修为境界'))
        for trope in TROPES:
            assert TROPE_MAP[trope]['desc'] in prompt
    for prompt in prompts[1:]:
        assert prompt.count(SELECTED) == 1 and OTHER not in prompt
    assert CONTRACT['contract_summary'] not in prompts[1]
    assert prompts[2].count(CONTRACT['contract_summary']) == 1
    for key, value in CONTRACT.items():
        assert value in prompts[2], key
    if repair:
        for prompt in prompts[3:]:
            assert prompt.count(CONTRACT['contract_summary']) == 1
            assert original['text'] in prompt
            assert original['core_cast'][1]['story_function'] in prompt
            assert original['volume_roadmap'][1]['volume_climax'] in prompt
            assert 'world_and_cast_needs' in prompt
    if review:
        assert feedback['weaknesses'][0] in prompts[4]
        assert feedback['surgical_upgrade'] in prompts[4]

    book.reopen()
    saved = book.cards()['book_outline']['body']
    assert saved['project_proposal'] == SELECTED
    for key, value in OUTLINE.items():
        assert saved[key] == value
    for key in ('contract_summary', 'combo_design_blueprint', 'reader_promise'):
        assert saved[key] == CONTRACT[key]
    snapshots = _snapshots(book)
    handoff = next(s for s in snapshots if s.get('substep_1a_contract') == CONTRACT)
    assert handoff['approved_direction']['candidate']['text'] == SELECTED
    if repair:
        revision = next(s for s in snapshots if s.get('outline_upgrade_issues'))
        assert revision['candidate_book_outline'] == original
        if review:
            assert feedback['surgical_upgrade'] in revision['outline_upgrade_issues']


def test_selected_world_determines_context_for_same_rise_in_status():
    from nw.studio.combo_playbooks import compile_product_dna, format_playbook_for_step

    city, fantasy = [
        compile_product_dna({'channel': 'male', 'main_type': world, 'tropes': ['TR_NIXI']})[0]
        for world in ('AT_DUSHI', 'AT_XIANXIA')
    ]
    assert '职业身份' in str(city['ledger_slots'])
    assert '丹药' not in str(city['ledger_slots'])
    assert '修为境界' in str(fantasy['ledger_slots'])
    # A custom locked playbook must remain useful without injecting chapter quotas.
    chosen = {'combo_id': 'custom', 'locked': True, 'product_dna': {
        'reader_promise': '看学徒能否赢得失主的信任', 'core_payoff_formula': '靠接缝复原器物',
        'ledger_slots': ['仅供后期跟踪'], 'scale_and_pacing_matrix': {'estimated_chapters': '旧预算'},
    }}
    for stage in ('1A', '1B'):
        advice = format_playbook_for_step(chosen, 'book_outline', substep=stage)
        assert '看学徒能否赢得失主的信任' in advice and '靠接缝复原器物' in advice
        assert '旧预算' not in advice and '仅供后期跟踪' not in advice


def test_no_direction_review_keeps_unabridged_idea_constraints_and_nested_facts():
    from nw.context.stage_briefings import compile_plan_briefing
    from nw.substep_pipeline import compile_sub1a_briefing

    idea = '旧城' * 700 + '最后一只盏在舅舅家。'
    constraints = '作者的要求' * 150 + '舅舅没有撒谎。'
    packet = {
        'brief': {'text': idea, 'constraints': constraints},
        'project_card_reference': {'card': {'author_idea': idea, 'author_constraints': constraints}},
        'platform_step_guidance': '平台仅此一份', 'combo_playbook_guidance': '组合选择原文',
        'genre_kb_guidance': '本书类型资料原文',
    }
    first = compile_sub1a_briefing(packet)
    extra = {'name': '白瓷盏', 'text': '小时候摔碎过', 'owner': '舅舅替邻居保管'}
    contract = {**CONTRACT, 'previous_repair': extra}
    second = compile_plan_briefing('book_outline', {**packet, 'substep_1a_contract': contract})
    for prompt in (first, second):
        for source in (idea, constraints, '平台仅此一份', '组合选择原文', '本书类型资料原文'):
            assert prompt.count(source) == 1
    assert all(value in second for value in extra.values())
    assert '舅舅替邻居保管' not in first
    assert compile_plan_briefing('book_outline', {**packet, 'book_contract': contract}) == second


def test_story_handoff_requires_a_story_and_named_people_but_no_fixed_chapter_pattern():
    from nw.substep_pipeline import check_book_outline_substance, merge_book_outline_with_contract, validate_sub1a_contract

    with pytest.raises(ValueError, match='contract_summary'):
        validate_sub1a_contract({'core_selling_point': '靠手艺逆袭'})
    single = merge_book_outline_with_contract(CONTRACT, {**OUTLINE, 'single_volume': True})
    del single['volume_roadmap']
    assert not check_book_outline_substance(single, require_handoff=True)
    assert not check_book_outline_substance({**single, 'text': ''}, require_handoff=True)
    missing = {**single, 'text': '', 'story_segments': []}
    assert any('story' in s for s in check_book_outline_substance(missing, require_handoff=True))
    for key in ('core_cast', 'protagonist_name', 'world_and_cast_needs', 'ending_direction'):
        broken = {**single, key: ''}
        assert any(key in error for error in check_book_outline_substance(broken, require_handoff=True))
    duplicate = {**single, 'core_cast': [OUTLINE['core_cast'][0]] * 2}
    assert any('ID' in error for error in check_book_outline_substance(duplicate, require_handoff=True))


def test_example_preserves_selected_pair_without_importing_unselected_trope():
    from nw.project_intent import combination_example

    city = {'main_type': 'AT_DUSHI', 'channel': 'male', 'tropes': ['TR_JIANBAO', 'TR_NIXI']}
    assert '神医' not in combination_example(city)
    assert '神医' in combination_example({**city, 'tropes': ['TR_JIANBAO', 'TR_SHENYI']})
    palace = {'main_type': 'AT_GUDAI', 'channel': 'female', 'tropes': ['TR_JINGSHANG', 'TR_ZHAIDOU']}
    assert '私产' in combination_example(palace)
    assert not combination_example({**palace, 'main_type': 'AT_KEHUAN'})


def test_only_story_outline_uses_event_material_and_keeps_full_author_and_proposal_text():
    from nw.substep_pipeline import compile_sub1a_briefing, compile_sub1b_briefing
    from nw.context.stage_briefings import compile_plan_briefing

    long_proposal = SELECTED + '\n' + '沿江各镇的收藏偏好。' * 155 + '最远的小镇只认青花。'
    packet = {
        'brief': {'text': '旧街最后一个窑工。' * 145 + '他想让全城来点第一窑火。'},
        'approved_direction': {'candidate': {'text': long_proposal}},
        'step_materials': [
            {'key': '112.4_开篇承诺', 'excerpt': '只写第一场的切口。'},
            {'key': '112.8_结尾与开篇呼应', 'excerpt': '末尾再拍一次开头的东西。'},
            {'key': '101.3_生命力', 'excerpt': '同伴离开主角以后也会为自己的愿望去闯。'},
            {'key': '122.1_推进动力分类', 'excerpt': '一个人的决定让另一个人有机会改变整个航程。 写作规则：重章至少使用2种动力叠加。'},
        ],
    }
    first = compile_sub1a_briefing(packet)
    second = compile_sub1b_briefing({**packet, 'substep_1a_contract': CONTRACT})
    direct = compile_plan_briefing('book_outline', packet)
    for output in (first, second, direct):
        assert output.count(packet['brief']['text']) == 1
        assert output.count(long_proposal) == 1
    for material in packet['step_materials']:
        assert material['key'] not in first and material['excerpt'].split(' 写作规则')[0] not in first
    for output in (second, direct):
        assert '改变整个航程' in output and '重章至少使用' not in output
        assert '只写第一场' not in output and '再拍一次开头' not in output
    assert CONTRACT['contract_summary'] in second and CONTRACT['contract_summary'] not in direct


@pytest.mark.parametrize(('source', 'field'), [
    ('deconstruct_method_references', 'operation'),
    ('corpus_method_references', 'summary'),
])
def test_reference_examples_are_reserved_for_1b(source, field):
    from nw.substep_pipeline import compile_sub1a_briefing, compile_sub1b_briefing

    example = '竞价开始后主角才认出碗底的暗款。'
    packet = {'brief': {'text': IDEA}, source: [{field: example}]}
    assert example not in compile_sub1a_briefing(packet)
    assert example in compile_sub1b_briefing({**packet, 'substep_1a_contract': CONTRACT})


def test_combination_meanings_remain_visible_without_injecting_example_events_into_1a():
    from nw.project_intent import combination_example
    from nw.substep_pipeline import compile_sub1a_briefing

    combo = {'main_type': 'AT_DUSHI', 'channel': 'male', 'tropes': ['TR_JIANBAO', 'TR_SHENYI']}
    example = combination_example(combo)
    packet = {'project_card_reference': {'card': {'combo_profile': combo, 'author_idea': IDEA}}}
    design = compile_sub1a_briefing(packet)
    assert example and example not in design
    assert all(TROPE_MAP[key]['desc'] in design for key in combo['tropes'])


@pytest.mark.parametrize('prefs', [
    {'length_preferences': {'length_mode': 'micro_short'}},
    {'story_drive_mode': 'slice_living_driven'},
    {'story_drive_mode': 'romance_driven'},
])
def test_small_scale_outline_does_not_receive_stock_multivolume_advice(prefs):
    from nw.substep_pipeline import compile_sub1a_briefing, compile_sub1b_briefing
    packet = {
        'project_card_reference': {'card': {'author_idea': '她想留住母亲的裁缝店。', **prefs}},
        'platform_step_guidance': '多卷递进主线',
        'genre_kb_guidance': '更大阶层博弈',
    }
    design = compile_sub1a_briefing(packet)
    outline = compile_sub1b_briefing({**packet, 'substep_1a_contract': CONTRACT})
    assert '想留住母亲' in design and '想留住母亲' in outline
    for field in ('platform_step_guidance', 'genre_kb_guidance'):
        assert packet[field] not in design and packet[field] not in outline


@pytest.mark.parametrize('missing', ['reader_promise', 'combo_design_blueprint'])
def test_full_design_requires_the_reader_promise_and_trope_roles(missing):
    from nw.substep_pipeline import validate_sub1a_design
    validate_sub1a_design(CONTRACT)
    with pytest.raises(ValueError, match=missing):
        validate_sub1a_design({key: value for key, value in CONTRACT.items() if key != missing})


@pytest.mark.parametrize('change', ['renamed', 'rekeyed', 'timeline'])
def test_new_outline_cannot_drop_established_people_or_main_timeline(tmp_path, monkeypatch, change):
    from copy import deepcopy
    draft = deepcopy(OUTLINE)
    if change == 'renamed':
        draft['core_cast'][1]['name'] = '新掌柜'
    elif change == 'rekeyed':
        draft['core_cast'][0]['id'] = 'new_id'
    else:
        draft.pop('protagonist_events')
    book = _outline_book(tmp_path, monkeypatch, [SELECTED, CONTRACT, draft], direction_review=False)
    status = book.confirm_card()
    assert status['status'] == 'BLOCKED' and status['job']['step'] == 'sixstep:book_outline'
    assert 'book_outline' not in book.cards() and len(book.model.calls) == 6
    assert ('protagonist_events' if change == 'timeline' else 'char_') in status['reason']
