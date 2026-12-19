"""End-to-end tests for Character Archetype Atlas, 26-Card Attitude Expression Matrix, and Cognition-Driven Perceived Tier."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from nw.cards import read_card
from nw.context.story import _filter_settings_for_pov
from nw.story_models import CardRef
from nw.story_state import current_head, revision_state
from nw.studio.character_atlas import ATTITUDE_LINEAGES, ROLE_FUNCTIONS, select_attitudes_for_scene
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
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


@pytest.mark.parametrize('private_judgment', [None, '认定小任在替别人试探口风'])
def test_cognition_driven_perceived_tier_isolation_and_full_pipeline_integration(
    tmp_path: Path, private_judgment: str | None,
) -> None:
    """Verify:
    1. Non-POV filter exposes observable `perceived_tier` & `surface_attitude` while stripping private `true_attitude`.
    2. Step 2 receives Character Atlas references; Step 5 receives matched Attitude Expression Matrix + Shift Action.
    3. When observer `qiao` witnesses protagonist's strength in Ch1, ONLY `qiao`'s perceived_tier & surface_attitude
       update — uninformed observer `lin` preserves old cognition & old disdain!
    """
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
    cards['character_cards'][0]['asymmetric_relations'] = [{
        'target_id': 'qiao',
        'target_name': '老乔',
        'surface_attitude': '礼貌相询',
        'true_attitude': '仍然怀疑老乔扣下了船契',
    }]
    cards['character_cards'][1]['asymmetric_relations'] = [{
        'target_id': 'ren',
        'target_name': '小任',
        'perceived_tier': '视对方低于自己（上对下）',
        'surface_attitude': '轻蔑看低、借规矩刁难',
        'true_attitude': '以为小任无靠山可随意拿捏',
        'knows_about_target': '以为只是普通新丁',
    }]
    original = cards['character_cards'][1]['asymmetric_relations'][0]
    if private_judgment:
        original['attitude'] = private_judgment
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
        'scene_attitude_plan': [{
            'actor': '老乔', 'target': '小任', 'attitude': 'att-contempt',
            'shift_to': 'att-shift-respect-flip', 'trigger': '小任出示亲笔签字的旧账页',
        }],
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
    assert 'atlas-xianxia-low-antagonist' in step2_user
    assert 'atlas-urban-low-antagonist' not in step2_user
    assert '欺下媚上的外门势利女弟子' in step2_user

    # Both roles are bound to the explicitly requested attitude and its change.
    step5_user = model.calls[5][-1]['content']
    assert original['perceived_tier'] in step5_user
    assert original['surface_attitude'] in step5_user
    assert 'pov_or_sensory_leak' in model.calls[6][0]['content']
    plan = ch1['scene_attitude_plan'][0]
    references = {r['id']: r for r in select_attitudes_for_scene(None, scene_body=ch1)}
    for ref in (plan['attitude'], plan['shift_to']):
        card = references[ref]
        assert any('老乔 → 小任' in line and card['name'] in line for line in step5_user.splitlines())
        assert card['dialogue_channel'] in step5_user
        assert card['behavior_channel'] in step5_user
    assert plan['trigger'] in step5_user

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
        assert qiao_rel['attitude'] == (private_judgment or qiao_rel['surface_attitude'])
        assert qiao_rel['true_attitude'] == original['true_attitude']
        assert qiao_rel['knows_about_target'] == original['knows_about_target']
        reverse = next(r for r in by_id['ren']['body']['asymmetric_relations'] if r['target_id'] == 'qiao')
        assert reverse['true_attitude'] == '仍然怀疑老乔扣下了船契'
        assert reverse['surface_attitude'] == '礼貌相询'
        # Uninformed `lin` keeps old perceived_tier & disdain!
        assert lin_rel['perceived_tier'] == '视对方低于自己（上对下）'
        assert lin_rel['surface_attitude'] == '鄙夷轻蔑'

    # Chapter 2 Step 4 briefing reflects BOTH updated `qiao` AND still-contemptuous uninformed `lin`!
    ch2_step4_user = model.calls[ch2_start_idx][-1]['content']
    for cid, relation in [('qiao', qiao_rel), ('lin', lin_rel)]:
        profile = ch2_step4_user.split(f'- {cid}「', 1)[1].split('\n- ', 1)[0]
        assert any(
            '对小任' in line and relation['perceived_tier'] in line and relation['surface_attitude'] in line
            for line in profile.splitlines()
        )
        assert relation['true_attitude'] in profile
        if cid == 'qiao':
            assert original['surface_attitude'] not in profile
            if private_judgment:
                assert private_judgment in profile

    # No performance card was selected for Chapter 2. Keep the changed relationship only.
    ch2_writer = model.calls[ch2_start_idx + 1][-1]['content']
    assert qiao_rel['perceived_tier'] in ch2_writer
    assert qiao_rel['surface_attitude'] in ch2_writer
    assert original['surface_attitude'] not in ch2_writer
    assert plan['trigger'] not in ch2_writer
    for ref in (plan['attitude'], plan['shift_to']):
        assert references[ref]['name'] not in ch2_writer
    for writer in (step5_user, ch2_writer):
        assert original['true_attitude'] not in writer
        assert original['knows_about_target'] not in writer
        if private_judgment:
            assert private_judgment not in writer


def test_forward_decomp_and_reverse_probe_harvest_genre_attitudes_atlas_and_expressions(
    tmp_path: Path, monkeypatch,
) -> None:
    """Verify BOTH forward decomposition (0 extra calls) and reverse probe harvest & promote
    genre-isolated Attitude Expression cards, Character Atlas entries, and Expression Craft contrasts."""
    import json
    from threading import Event
    from types import SimpleNamespace
    from nw.llm.base import GenResult
    from nw.studio import character_atlas
    from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
    from test_targeted_decomp_and_wizard import WEB_NOVEL_WITH_BLURB, _wait_corpus_job

    lib = LibraryService(tmp_path / 'ws_flywheel')
    book = lib.import_book({'title': '仙门试剑录', 'filename': 'shijian.txt', 'text': WEB_NOVEL_WITH_BLURB})
    lib.review_book(book['id'], {'decision': 'approve', 'types': ['GENRE_XIANXIA'], 'grade': 'A', 'decompose': True})

    class HarvestProvider:
        name = 'fake'

        def generate(self, messages, **_params):
            sys_txt = messages[0]['content']
            user_txt = messages[-1]['content']
            if '参考书精准拆解员' in sys_txt:
                payload = json.loads(user_txt)
                src = payload['source_text']
                quote = src.strip().splitlines()[-1][:40]
                return GenResult(json.dumps({
                    'chapter_summary': '外门对峙亮底牌反压',
                    'key_characters': [{'name': '陆远', 'role': '主角', 'quote': quote}],
                    'observations': [{
                        'track': 'character_conflict',
                        'title': '威压骤收显露态度松动',
                        'what_happened': '高阶执事见令牌后收回威压',
                        'function_effect': '用动作直接写出敬畏转变',
                        'reusable_pattern': '先写威压迫近，再写看见关键信物后灵压瞬间敛去半寸',
                        'boundary': '限仙侠玄幻宗门场景',
                        'quotes': [quote],
                    }],
                    'atlas_archetypes': [{
                        'role_function': 'authority_figure',
                        'title': '惜字如金·凭令牌定生死的宗门戒律长老',
                        'self_tier': '高位掌权者',
                        'gender_profile': '冷峻老辈',
                        'vs_superior': '守宗规不卑不亢',
                        'vs_peer': '点到为止',
                        'vs_subordinate': '表面漠视威压，背地只认实力与铁证',
                        'leverage_root': '执掌戒律堂刑罚权',
                        'shift_trigger_and_action': '见到真传令符后袖中灵压瞬间收敛、改口称师侄请坐',
                        'relation_chain_hint': '充当外门向内门跃迁的格局裁判',
                    }],
                    'attitude_expressions': [{
                        'lineage': 'attitude_shift',
                        'name': '【仙侠态度骤转】敛去灵压收剑改称前辈',
                        'trigger_cognition': '识破对方藏着高阶剑意或真传令符',
                        'perceived_tier_scope': '视对方从下位骤升为高位',
                        'keywords': ['灵压', '收剑', '剑意', '令牌', '改称前辈'],
                        'dialogue_channel': '训斥截断在半空，喉头滚动改称“前辈/师叔”。',
                        'action_channel': '原本压在肩头的威压骤然敛去，悬在半空的飞剑嗡鸣归鞘。',
                        'behavior_channel': '立刻退后三步躬身让开山门主道。',
                        'inner_channel': '背后冷汗浸透道袍，暗叫幸亏刚才没下死手。',
                    }],
                    'expression_contrasts': [{
                        'category': 'action_precision',
                        'title': '仙侠收剑威压外化法',
                        'persona_tags': ['上位掌权者', '通用'],
                        'before_ai': '长老看到令牌后十分震惊，立刻收回了强大的灵力威压，态度变得恭敬起来。',
                        'after_craft': '悬在眉心三寸的飞剑骤然发出一声轻颤，倒飞归鞘；方才压得青砖咯吱作响的灵压一扫而空，连堂前被风按弯的竹枝都猛地弹直了回来。',
                        'why_better': '不写“十分震惊/变得恭敬”，借飞剑倒飞归鞘与被压弯的竹枝弹直，让读者亲眼看见威压骤撤。',
                    }],
                }, ensure_ascii=False), 'complete', {'total_tokens': 120}, 'hv-1', {})
            # Synthesis step
            return GenResult(json.dumps({
                'methods': [],
                'genre_concepts': {'item_mechanics': ['令符凭据：出示高阶身份令符可即时逆转宗门权限']},
            }, ensure_ascii=False), 'complete', {'total_tokens': 80}, 'hv-2', {})

    cfg = SimpleNamespace(provider='fake', model='test-harvest', base_url='', params={}, timeout=DECOMPOSE_MIN_TIMEOUT)
    monkeypatch.setattr(lib, '_corpus_runtime', lambda: (cfg, HarvestProvider()))
    # Hold the worker just before the first real atlas insert. Observe publication
    # through a separate connection, regardless of how fast the machine runs.
    before_atlas, release_atlas = Event(), Event()
    insert_atlas = character_atlas.upsert_atlas_entry
    sync_types = lib.sync_corpus_to_type_kb
    sync_statuses = []

    def gated_insert(conn, body):
        before_atlas.set()
        if not release_atlas.wait(15):
            raise TimeoutError('Atlas insert was never released')
        return insert_atlas(conn, body)

    def observed_sync(type_ids):
        sync_statuses.append(lib.get_corpus_job(book['id'], job['id'])['status'])
        return sync_types(type_ids)

    monkeypatch.setattr(character_atlas, 'upsert_atlas_entry', gated_insert)
    monkeypatch.setattr(lib, 'sync_corpus_to_type_kb', observed_sync)
    job = lib.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {'extent': 'complete', 'note': '测试飞轮三类资料收割', 'sample_count': 1, 'auto_approve': True, 'max_calls': 8},
    })
    try:
        assert before_atlas.wait(15)
        during_insert = lib.get_corpus_job(book['id'], job['id'])
        assert during_insert['status'] == 'running', during_insert
    finally:
        release_atlas.set()
    res = _wait_corpus_job(lib, book['id'], job['id'])
    assert res['status'] == 'completed', res
    assert sync_statuses == ['running']
    for counter in ('published_atlas_count', 'published_attitude_count', 'published_expression_count'):
        assert res['progress'][counter] == 1

    # Verify all 3 asset libraries harvested with 0 extra LLM calls AND strict genre isolation!
    atlas_xianxia = lib.corpus_character_atlas(types=['GENRE_XIANXIA'])
    assert any('宗门戒律长老' in e['title'] for e in atlas_xianxia['entries'])
    assert any('敛去灵压收剑改称前辈' in a['name'] for a in atlas_xianxia['attitudes'])
    expr_xianxia = lib.corpus_list_expression_cards(types=['GENRE_XIANXIA'])['cards']
    assert any('仙侠收剑威压外化法' in c['title'] for c in expr_xianxia)

    # Genre firewall check: GENRE_XIANXIA attitude card must NOT appear in GENRE_DUSHI!
    with lib.connect() as conn:
        picked_xianxia = select_attitudes_for_scene(
            conn,
            genre_ids=['GENRE_XIANXIA'],
            scene_body={'title': '亮令牌', 'chapter_payoff': '剑意逼得执事收剑敛去灵压'},
            char_cards=[],
            limit_base=1,
            limit_shift=1,
        )
        picked_dushi = select_attitudes_for_scene(
            conn,
            genre_ids=['GENRE_DUSHI'],
            scene_body={'title': '亮令牌', 'chapter_payoff': '剑意逼得执事收剑敛去灵压'},
            char_cards=[],
            limit_base=1,
            limit_shift=1,
        )
    assert any('敛去灵压收剑改称前辈' in a['name'] for a in picked_xianxia)
    assert not any('敛去灵压收剑改称前辈' in a['name'] for a in picked_dushi)

    # Reverse probe 1-call LLM fast mode also harvests & promotes atlas + attitude + expression!
    class ReverseHarvestProvider:
        name = 'fake'

        def generate(self, messages, **_params):
            return GenResult(json.dumps({
                'pov': 'p1',
                'character_cards': [{'id': 'p1', 'name': '陆远', 'role': '主角', 'visibility': 'public'}],
                'chapter_card': {'title': '会议室反杀', 'pov': 'p1', 'characters': ['p1'], 'goal': '拿回主导权'},
                'scene_card': {'title': '会议室反杀', 'pov': 'p1', 'characters': ['p1'], 'goal': '拿回主导权'},
                'pov_facts': [],
                'atlas_archetypes': [{
                    'role_function': 'core_antagonist',
                    'title': '都市资本局笑面合伙人',
                    'self_tier': '高位',
                    'leverage_root': '控股权',
                    'shift_trigger_and_action': '合上笔记本让秘书改约',
                }],
                'attitude_expressions': [{
                    'lineage': 'attitude_shift',
                    'name': '【都市态度骤转】合上电脑让秘书改约',
                    'trigger_cognition': '发现对方握有关键收购否决权',
                    'keywords': ['合上电脑', '改约', '收购'],
                    'dialogue_channel': '“把下午的会往后推，这位先生我亲自谈。”',
                    'action_channel': '啪地合上笔记本电脑，亲自起身倒了一杯现磨美式推过去。',
                }],
                'expression_contrasts': [{
                    'category': 'persona_register',
                    'title': '都市高管态度反转措辞法',
                    'persona_tags': ['上位掌权者', '职场/专业人士'],
                    'before_ai': '总裁发现他很重要，立刻变得客气起来说要亲自谈。',
                    'after_craft': '他啪地合上电脑，冲门外抬了下下巴：“三点的并购会推半小时，先把陈先生那份补充协议拿进来。”',
                    'why_better': '用推迟重要会议的具体安排直接体现对方身价骤升。',
                }],
            }, ensure_ascii=False), 'complete', {'total_tokens': 100}, 'rvp-hv-1', {})

    rvp = lib.corpus_run_reverse_probe(
        {
            'excerpt_text': '会议室里空调嗡嗡作响，总监翻着报表连头都没抬：“这方案预算超了三成，回去重写。”直到陈野把另一份签好字的独家授权书推过桌面，总监翻页的手指瞬间停住，啪地合上电脑，冲门外秘书道：“三点的会推半小时。”',
            'genre_ids': ['GENRE_DUSHI'],
            'scene_slot': 'confrontation',
            'mode': 'fast',
            'use_llm': True,
        },
        provider=ReverseHarvestProvider(),
        model='fake',
    )['report']

    atlas_gap = next(g for g in rvp['gaps'] if g.get('promotable_atlas'))
    att_gap = next(g for g in rvp['gaps'] if g.get('promotable_attitude'))
    expr_gap = next(g for g in rvp['gaps'] if g.get('promotable_expression'))

    p_atlas = lib.corpus_promote_reverse_gap(rvp['id'], {'gap_index': atlas_gap['index']})
    p_att = lib.corpus_promote_reverse_gap(rvp['id'], {'gap_index': att_gap['index']})
    p_expr = lib.corpus_promote_reverse_gap(rvp['id'], {'gap_index': expr_gap['index']})
    assert p_atlas['promoted_kind'] == 'atlas'
    assert p_att['promoted_kind'] == 'attitude'
    assert p_expr['promoted_kind'] == 'expression'

    # Coverage audit reflects all 3 libraries!
    cov = lib.corpus_coverage_audit(types=['GENRE_DUSHI'])
    assert cov['raw_counts']['character_atlas_entries'] >= 8
    assert cov['raw_counts']['attitude_expression_cards'] >= 28
    assert cov['raw_counts']['expression_craft_cards'] >= 12

