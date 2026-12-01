"""End-to-end tests for Character Archetype Atlas, 26-Card Attitude Expression Matrix, and Cognition-Driven Perceived Tier."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from nw.cards import read_card
from nw.context.story import _filter_settings_for_pov
from nw.story_models import CardRef
from nw.story_state import current_head, revision_state
from nw.studio.character_atlas import ATTITUDE_LINEAGES, ROLE_FUNCTIONS, select_attitudes_for_scene
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE
from nw.scene_messages import REVIEW_PROMPT
from six_step_fixture import (
    CHAPTER,
    FINAL_GATE,
    STORY_CARDS,
    DesktopBook,
    RecordingModel,
    book_replies,
    chapter_replies,
    desktop_config,
    draft_operations,
)


def test_atlas_and_26_attitude_cards_seeding_and_genre_firewall(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_atlas')
    data = lib.corpus_character_atlas()
    # All 26 attitude cards (20 core + 6 attitude-shift physical-action templates) and all 6 role functions seeded!
    assert len(data['attitudes']) == 26
    assert len(data['attitude_lineages']) == len(ATTITUDE_LINEAGES) == 5
    assert len(data['role_functions']) == len(ROLE_FUNCTIONS) == 6
    assert any('架在脖子上的剑' in a['action_channel'] for a in data['attitudes'])

    # Cross-genre firewall on atlas entries
    xianxia_entries = lib.corpus_character_atlas(types=['GENRE_XIANXIA'])['entries']
    dushi_entries = lib.corpus_character_atlas(types=['GENRE_DUSHI'])['entries']
    assert any(e['id'] == 'atlas-xianxia-low-antagonist' for e in xianxia_entries)
    assert not any(e['id'] == 'atlas-urban-low-antagonist' for e in xianxia_entries)
    assert any(e['id'] == 'atlas-urban-low-antagonist' for e in dushi_entries)
    assert not any(e['id'] == 'atlas-xianxia-low-antagonist' for e in dushi_entries)

    # Custom save for both atlas entry & attitude card
    saved_a = lib.corpus_save_atlas_entry({
        'role_function': 'low_tier_antagonist',
        'title': '势利内门管事师姐',
        'self_tier': '下位靠山型',
        'vs_subordinate': '表面轻蔑克扣，背地怕跌回底层',
        'leverage_root': '背靠丹房管事',
        'shift_trigger_and_action': '看见内门金令后茶盏脱手改口称师兄',
    })
    assert saved_a['entry']['title'] == '势利内门管事师姐'
    saved_att = lib.corpus_save_attitude_card({
        'lineage': 'attitude_shift',
        'name': '【态度骤转】收起折扇起身相迎',
        'keywords': ['折扇', '起身相迎'],
        'trigger_cognition': '确认对方手握实权',
        'action_channel': '啪地合拢折扇，快步绕出案后迎了两步。',
    })
    assert saved_att['attitude']['name'] == '【态度骤转】收起折扇起身相迎'


def test_cognition_driven_perceived_tier_isolation_and_full_pipeline_integration(tmp_path: Path) -> None:
    """Verify:
    1. Non-POV filter exposes observable `perceived_tier` & `surface_attitude` while stripping private `true_attitude`.
    2. Step 2 receives Character Atlas references; Step 5 receives matched Attitude Expression Matrix + Shift Action.
    3. When observer `qiao` witnesses protagonist's strength in Ch1, ONLY `qiao`'s perceived_tier & surface_attitude
       update — uninformed observer `lin` preserves old cognition & old disdain!
    """
    assert 'perceived_tier' in PRE_WRITE_CRAFT_GUIDE
    assert '架在脖子上的剑挪开' in PRE_WRITE_CRAFT_GUIDE
    assert '不知情者不越界提前敬畏主角' in REVIEW_PROMPT

    # 1. POV-safe filtering of non-POV asymmetric_relations
    filtered = _filter_settings_for_pov(
        [{
            'card_id': 'qiao',
            'kind': 'character',
            'body': {
                'name': '老乔',
                'role': '掌事',
                'visibility': 'public',
                'asymmetric_relations': [{
                    'target_id': 'ren',
                    'target_name': '小任',
                    'perceived_tier': '视对方低于自己（上对下）',
                    'surface_attitude': '轻蔑看低',
                    'true_attitude': '背地阴谋灭口（严禁泄给POV）',
                    'knows_about_target': '私密情报不应泄露',
                }],
            },
        }],
        {'pov': 'ren', 'characters': ['ren', 'qiao']},
        'ren',
    )
    rel_vis = filtered[0]['body']['asymmetric_relations'][0]
    assert rel_vis['perceived_tier'] == '视对方低于自己（上对下）'
    assert rel_vis['surface_attitude'] == '轻蔑看低'
    assert 'true_attitude' not in rel_vis
    assert 'knows_about_target' not in rel_vis

    # 2. Attitude matrix selector matches contempt + attitude-shift physical-action card
    selected_att = select_attitudes_for_scene(
        None,
        scene_body={'title': '当众对质', 'conflict': '轻蔑刁难', 'chapter_payoff': '亮出底牌反杀改口敬畏'},
        char_cards=filtered,
        limit_base=2,
        limit_shift=1,
    )
    assert any(a['attitude_key'] == 'contempt' for a in selected_att)
    assert any(a['lineage'] == 'attitude_shift' for a in selected_att)

    # 3. Full six-step end-to-end run with 2 observers (`qiao` witnesses Ch1 shift; `lin` is uninformed!)
    cards = deepcopy(STORY_CARDS)
    cards['character_cards'][1]['asymmetric_relations'] = [{
        'target_id': 'ren',
        'target_name': '小任',
        'perceived_tier': '视对方低于自己（上对下）',
        'surface_attitude': '轻蔑看低、借规矩刁难',
        'true_attitude': '以为小任无靠山可随意拿捏',
        'knows_about_target': '以为只是普通新丁',
    }]
    cards['character_cards'].append({
        'id': 'lin',
        'name': '林师姐',
        'role': '外门势利女弟子',
        'text': '欺下媚上的低阶反派。',
        'asymmetric_relations': [{
            'target_id': 'ren',
            'target_name': '小任',
            'perceived_tier': '视对方低于自己（上对下）',
            'surface_attitude': '鄙夷轻蔑',
            'true_attitude': '看不起底层杂役',
            'knows_about_target': '尚未见过小任真正实力',
        }],
    })
    ch1 = {
        **CHAPTER,
        'chapter_payoff': '小任亮出底牌逼得老乔脸色骤变改口敬畏',
    }
    # Only `qiao` updates perceived_tier and surface_attitude toward `ren` in Ch1; `lin` was absent/uninformed!
    ch1_extract = draft_operations(
        {
            'entity_id': 'ren',
            'holder': 'qiao',
            'predicate': 'perceived_tier',
            'new_value': '视对方高于自己（不可轻慢的掌局者）',
            'quote': '老乔把账簿交给小任',
        },
        {
            'entity_id': 'ren',
            'holder': 'qiao',
            'predicate': 'surface_attitude',
            'new_value': '收敛傲慢、改口敬称',
            'quote': '老乔把账簿交给小任',
        },
    )

    model = RecordingModel(book_replies(cards=cards, chapter=ch1) + chapter_replies(extract=ch1_extract) + [CHAPTER] + chapter_replies())
    book = DesktopBook(tmp_path / 'atlas_attitude_flow', model)

    def nat_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=nat_runtime)
    book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=500000)

    # Step 2 received Character Atlas references!
    step2_user = model.calls[2][-1]['content']
    assert '分题材人物图鉴与位阶态度关系链设计参考' in step2_user
    assert '欺下媚上的外门势利女弟子' in step2_user

    # Step 5 received `perceived_tier` + `surface_attitude` AND matched 4-channel Attitude Expression Matrix!
    step5_user = model.calls[5][-1]['content']
    assert '眼中位阶:视对方低于自己（上对下）' in step5_user
    assert '本场精准角色态度表达组合' in step5_user
    assert '轻蔑与看低' in step5_user

    # Approve Chapter 1 -> ONLY `qiao`'s subjective cognition of `ren` updates; uninformed `lin` stays contemptuous!
    ch2_start_idx = len(model.calls)
    res = book.decide(FINAL_GATE, 'accept')
    assert res['status'] == 'WAITING' and res['job']['step'] == FINAL_GATE, res

    with book.open() as store:
        snap = revision_state(store, current_head(store, 'main'))
        by_id = {s['card_id']: read_card(store, CardRef(s['card_id'], s['version'])) for s in snap['settings']}
        qiao_rel = next(r for r in by_id['qiao']['body']['asymmetric_relations'] if r['target_id'] == 'ren')
        lin_rel = next(r for r in by_id['lin']['body']['asymmetric_relations'] if r['target_id'] == 'ren')
        assert qiao_rel['perceived_tier'] == '视对方高于自己（不可轻慢的掌局者）'
        assert qiao_rel['surface_attitude'] == '收敛傲慢、改口敬称'
        # Uninformed `lin` keeps old perceived_tier & disdain!
        assert lin_rel['perceived_tier'] == '视对方低于自己（上对下）'
        assert lin_rel['surface_attitude'] == '鄙夷轻蔑'

    # Chapter 2 Step 4 briefing reflects BOTH updated `qiao` AND still-contemptuous uninformed `lin`!
    ch2_step4_user = model.calls[ch2_start_idx][-1]['content']
    assert '眼中位阶:视对方高于自己（不可轻慢的掌局者）' in ch2_step4_user
    assert '眼中位阶:视对方低于自己（上对下）｜表:鄙夷轻蔑' in ch2_step4_user
