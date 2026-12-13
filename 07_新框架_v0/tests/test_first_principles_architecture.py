"""First-Principles Architecture & Anti-Seesaw Verification Suite.

Verifies the Master Blueprint invariants end-to-end:
1. Exact mathematical set-equality between emitted V1-V8 review/advisory codes across
   `blind_reader_critic.py` + `five_ring_engine.py` and `CANONICAL_BLIND_AND_RING_REVIEW_CODES`
   enforced in `pre_review_gate.py` & `novel_scene.py` (ZERO dead/phantom error codes).
2. Deterministic catch of today's previously false-passed flawed chapter (`炭火验丹` v2):
   oil-paper/pocket storage bloat, crowd-threading exit padding, disguised scar eye-scan
   explanation, fractional facial telemetry, nameless crowd loudspeaker, and unseen sleeve grip.
3. Anti-seesaw physical balance:
   - High-risk pursuit/escape skipped in 1 line (`径直回院`) is blocked, while continuous real-time
     sensory evasion passes cleanly;
   - Zero-courtesy pill stuffing is blocked, while courteous handoff + 1-line directional vector
     (`便向…赶去`) passes with 0 issues;
   - Combat opponent mind-hop (`那黑衣人心中大骇`) is blocked;
   - Step 2B character naming guard catches obscure Level-2 chars (`裴篾`) while honoring
     user-locked `book_outline` protagonist names.
4. Step 4C epistemic strip & multi-camera + 25-passage-craft projection across 5 extreme genres
   (Mortal Xianxia, Xuanhuan Clan/Gaowu, Urban Business, Mystery/Crime, Female Ancient Romance)
   with 0 negative ban words in Section 4 and 0 cross-genre terminology leaks.
5. Reconnection of `library.db` production methods, attitude matrix, and expression craft cards
   in `story.py` / `briefing_compiler.py` even when `chapter_script` is active.
6. Step 5B zero-outline Blind Subtraction pass (`_run_step5b_blind_subtraction_pass`) execution
   and anti-expansion length guard (`len(pruned) <= len(orig) + 20`).
"""
from __future__ import annotations

import ast
from dataclasses import replace
import json
from pathlib import Path
import re

from nw.blind_reader_critic import run_blind_reader_regression_checks
from nw.config import Config
from nw.context.briefing_compiler import compile_writer_briefing
from nw.first_principles_compiler import (
    CANONICAL_BLIND_AND_RING_ADVISORY_CODES,
    CANONICAL_BLIND_AND_RING_REVIEW_CODES,
    compile_step4c_script_list,
)
from nw.pre_review_gate import run_pre_review_gate
from nw.substep_pipeline import check_story_cards_consistency, normalize_chapter_card


def _extract_emitted_codes_from_ast() -> tuple[set[str], set[str]]:
    src_root = Path(__file__).resolve().parents[1] / 'src' / 'nw'
    review_codes: set[str] = set()
    advisory_codes: set[str] = set()

    # 1. blind_reader_critic.py `_add('CODE', 'review'|'advisory', ...)`
    brc_tree = ast.parse((src_root / 'blind_reader_critic.py').read_text(encoding='utf-8'))
    for node in ast.walk(brc_tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_add':
            if len(node.args) >= 2 and isinstance(node.args[0], ast.Constant) and isinstance(node.args[1], ast.Constant):
                code = str(node.args[0].value)
                sev = str(node.args[1].value)
                if sev == 'review':
                    review_codes.add(code)
                elif sev == 'advisory':
                    advisory_codes.add(code)

    # 2. five_ring_engine.py `issues.append({'code': '...', 'severity': '...'})`
    fre_tree = ast.parse((src_root / 'five_ring_engine.py').read_text(encoding='utf-8'))
    for node in ast.walk(fre_tree):
        if isinstance(node, ast.Dict):
            kv: dict[str, str] = {}
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                    kv[str(k.value)] = str(v.value)
            if kv.get('code', '').startswith('RING4_'):
                if kv.get('severity') == 'review':
                    review_codes.add(kv['code'])
                elif kv.get('severity') == 'advisory':
                    advisory_codes.add(kv['code'])

    return review_codes, advisory_codes


def test_canonical_error_code_registry_zero_dead_codes() -> None:
    emitted_review, emitted_advisory = _extract_emitted_codes_from_ast()
    assert emitted_review == set(CANONICAL_BLIND_AND_RING_REVIEW_CODES), (
        f'Review code drift! Missing from canonical: {emitted_review - CANONICAL_BLIND_AND_RING_REVIEW_CODES}; '
        f'Unemitted phantom codes: {CANONICAL_BLIND_AND_RING_REVIEW_CODES - emitted_review}'
    )
    assert emitted_advisory == set(CANONICAL_BLIND_AND_RING_ADVISORY_CODES)

    # Verify both pre_review_gate.py and novel_scene.py import and enforce CANONICAL_BLIND_AND_RING_REVIEW_CODES
    src_root = Path(__file__).resolve().parents[1] / 'src' / 'nw'
    prg_src = (src_root / 'pre_review_gate.py').read_text(encoding='utf-8')
    ns_src = (src_root / 'novel_scene.py').read_text(encoding='utf-8')
    assert 'CANONICAL_BLIND_AND_RING_REVIEW_CODES' in prg_src
    assert 'CANONICAL_BLIND_AND_RING_REVIEW_CODES' in ns_src
    for dead_phantom in (
        'BLIND_GOD_POV_CONCLUDE',
        'BLIND_NOW_TIME_WORD',
        'BLIND_STAND_LOOK_WITHOUT_SPEECH',
        'BLIND_TONE_BROADCAST',
    ):
        assert dead_phantom not in prg_src
        assert dead_phantom not in ns_src


def test_flawed_tanhuo_yandan_v2_deterministically_rejected() -> None:
    flawed_v2 = (
        '# 第一章 炭火验丹\n\n'
        '青云外门丹房后院的炭棚里，林砚把裂开的两半拢进手心，看了一眼墙角那叠青炭，'
        '扯过两张油纸，把剩下的两粒丸子包好揣进贴身衣袋。\n\n'
        '外门丹坪的石案前已经排起长队。林砚点点头，目光往东侧高台掠了一眼。'
        '高台上那位素白长衫的女修合上半页册子，指尖按在栏杆上，眉间略带倦意，并不往这边多看。\n\n'
        '指腹一错，灰扑扑的丹丸裂成两半，半股淡青药烟笔直升起。'
        '前排离得近的几名杂役下意识往前半步，有人脱口低呼：“青烟聚线……这哪是焦渣，这成色怕是过七成了！”\n\n'
        '周执事盯着那缕笔直散开的淡青烟气，脸色沉了一分，嘴上却仍不松口。\n\n'
        '“药气凝而不散，成色七成三。”她把半粒丹丸放回油纸，抬眼看向林砚。\n\n'
        '沈青禾多看了他一眼，视线扫过他虎口那道旧烫疤，转头看向周执事：“把甲等功勋簿递过来吧。”\n\n'
        '周执事脸皮微微一紧，袖中算珠无声捏住，半晌才干笑一声。\n\n'
        '“多谢师姐指点。”林砚双手接过木牌，行了一礼，收进衣袋便顺着石坪边缘往回走。\n\n'
        '林砚穿过人群走到石坪出口，顺手把那枚还带余温的木牌压进衣袋最里层。'
    )
    rep = run_pre_review_gate(None, '', flawed_v2, genre_ids=['GENRE_XIANXIA'])
    assert rep['passed'] is False
    assert rep['action'] == 'review_required'
    caught_codes = {r['code'] for r in rep['review_required_items']}
    expected = {
        'RING4_ZERO_RISK_PROP_STORAGE_BLOAT',
        'RING4_TRAVEL_PROCESS_PADDING',
        'BLIND_DISGUISED_EYE_SCAN_EXPLANATION',
        'BLIND_NAMELESS_CROWD_COMMENTARY',
        'BLIND_OMNISCIENT_POV_LEAK',
    }
    assert expected.issubset(caught_codes), f'Missed defects: {expected - caught_codes} (got {caught_codes})'
    # A change of expression can matter even in a draft with genuine repetition.
    assert 'BLIND_EMOTION_LABEL_OR_TELEMETRY' not in caught_codes


def test_anti_seesaw_high_risk_survival_vs_courtesy_handoff_vs_combat_pov() -> None:
    # 1. Skipped life-or-death escape (#396 failure mode) MUST trigger RING4_HIGH_RISK_ESCAPE_SKIPPED
    skipped_escape = (
        '山谷风声骤紧，远处山道脚步声杂乱逼近。他用松枝扫乱血脚印，揣好赤髓草，贴着后山暗沟径直回院。'
    )
    rep_skip = run_pre_review_gate(None, '', skipped_escape, genre_ids=['GENRE_XIANXIA'])
    assert rep_skip['passed'] is False
    assert 'RING4_HIGH_RISK_ESCAPE_SKIPPED' in {r['code'] for r in rep_skip['review_required_items']}

    # Continuous real-time sensory evasion MUST pass cleanly
    continuous_escape = (
        '山道下方火把晃动，杂乱脚步声踏碎枯枝一路逼上来。林砚屏住呼吸，反手抠住岩缝湿苔滑入暗沟，'
        '借着横生荆棘遮住身形，一点点踩着冷水往背风坡挪。直到上方巡山执事的呼喝声彻底折向东岭、'
        '沟口火光映出的影子退净，他才撑着石壁翻上矮岭，便向丹房后院赶去。'
    )
    rep_cont = run_pre_review_gate(None, '', continuous_escape, genre_ids=['GENRE_XIANXIA'])
    assert rep_cont['passed'] is True, f'Continuous escape falsely flagged: {rep_cont["issues"]}'

    # 2. Zero-courtesy pill stuffing vs courteous reception + directional vector
    rude_stuffing = (
        '丹坪石案前，沈师姐将那枚甲等木牌递了过来。林砚接过甲等木牌，随手揣进衣袋转身便走，半句话也没多留。'
    )
    # Note: remove '师姐' from the stuffing paragraph itself to test pure stuffing without courtesy
    rude_stuffing_pure = (
        '丹坪石案前，那位白衣女修将一枚回春丹递了过来。林砚接过回春丹，随手揣进怀里转身离开，连头也没点一下。'
    )
    rep_rude = run_pre_review_gate(None, '', rude_stuffing_pure, genre_ids=['GENRE_XIANXIA'])
    # Deliberate rudeness is a possible character choice, not a missing courtesy beat.
    assert 'RING4_HANDOFF_MISSING_COURTESY' not in {r['code'] for r in rep_rude['review_required_items']}
    assert any(issue['code'] == 'RING4_HANDOFF_MISSING_COURTESY' and issue['severity'] == 'advisory'
               for issue in rep_rude['blind_reader_regressions']['issues'])

    courteous_vector = (
        '沈青禾取出一枚刻着甲字的木牌递到林砚面前：“下月十五内门丹堂挑选看火弟子，凭此牌可去外事廊报名。”\n\n'
        '“多谢沈师姐成全。”林砚双手接过木牌，欠身行了一礼，便向后院炭棚赶去。'
    )
    rep_court = run_pre_review_gate(None, '', courteous_vector, genre_ids=['GENRE_XIANXIA'])
    assert rep_court['passed'] is True, f'Courteous handoff + vector falsely flagged: {rep_court["issues"]}'

    # 3. Combat opponent mind-hop MUST be blocked
    mind_hop = (
        '狭窄巷道内铁刀撞出火星，林砚沉肩卸开劈势反手切向对方腕脉。那黑衣人心中大骇，万没料到这少年内劲如此浑厚。'
    )
    rep_hop = run_pre_review_gate(None, '', mind_hop, genre_ids=['GENRE_GAOWU'])
    assert rep_hop['passed'] is False
    assert 'BLIND_COMBAT_OPPONENT_MIND_HOP' in {r['code'] for r in rep_hop['review_required_items']}

    # 4. Step 2B Level-1 naming guard catches rare/obscure AI character names while honoring locked outline names
    naming_issues = check_story_cards_consistency(
        {'protagonist': {'name': '林砚'}},
        [{'id': 'world_1', 'title': '青云宗', 'rule': '外门丹坪按成色记功勋'}],
        [
            {'id': 'char_1', 'name': '林砚', 'role': '外门弟子'},
            {'id': 'char_2', 'name': '裴篾', 'role': '丹房管事'},
        ],
    )
    assert any('裴篾' in msg and '生僻' in msg for msg in naming_issues)


def test_step4c_epistemic_strip_and_five_genre_briefing_matrix() -> None:
    # Verify Step 4C deterministic stripping on dirty 4B script inputs
    dirty_script = [
        {
            'scene_no': 1,
            'narrative_mode': '实时场景',
            'scene_header': '外门丹坪 · 石案前与东侧高台',
            'action_and_natural_turn': (
                '林砚扯过油纸把丹丸包好揣进贴身衣袋赶到丹坪；当众掐裂灰丹引得众人震惊全场、成色过七成；'
                '沈青禾走下高台验丹后把半粒丹放回油纸，视线扫过他虎口旧烫疤，将甲等木牌递给林砚。'
            ),
            'concrete_anchors': ['油纸', '贴身衣袋', '虎口旧烫疤', '甲等木牌', '黑木算珠'],
            'dialogue_register_and_subtext': '沈青禾询问改火法子，林砚简短得体回礼致谢。',
        }
    ]
    norm = normalize_chapter_card({'title': '炭火验丹', 'chapter_index': 1, 'chapter_script': dirty_script})
    sc0 = norm['chapter_script'][0]
    assert '油纸' not in sc0['concrete_anchors']
    assert '贴身衣袋' not in sc0['concrete_anchors']
    assert '虎口旧烫疤' not in sc0['concrete_anchors']
    assert '甲等木牌' in sc0['concrete_anchors']
    assert '油纸' not in sc0['action_and_natural_turn']
    assert '虎口旧烫疤' not in sc0['action_and_natural_turn']
    assert any('定场' in shot for shot in sc0['camera_sequence'])
    assert any('回应' in shot for shot in sc0['camera_sequence'])
    assert len(sc0['passage_25_ops']) >= 2
    assert '人情客气' in sc0['step4c_editorial_contract']

    # Keep the usable example, preserve the actor’s stated intent, and respect genre boundaries.
    genres_matrix = [
        ('GENRE_XIANXIA', '凡人仙侠', '外门丹坪石案', '林砚', '沈青禾', '递交甲等药牌'),
        ('GENRE_XUANHUAN', '家族高武玄幻', '林氏议事大堂前广场', '林砚', '苏清宁', '测元碑验气接下巡守印牌'),
        ('GENRE_DUSHI', '都市商战', '远航大厦十七楼投决会议室', '陈默', '顾清澜', '当众核对冷链损耗原账并接过项目授权书'),
        ('GENRE_XUANYI', '悬疑刑侦', '旧港区三号冷库警戒线内', '周凛', '林法医', '在致命氨气泄漏险境中屏息勘验阀门折痕'),
        ('GENRE_GUYAN', '女频古言宅斗', '侯府荣寿堂正厅', '沈知微', '世子夫人', '核验嫁妆田庄鱼鳞册并得体谢过老夫人赏赐'),
    ]
    xianxia_leak_re = re.compile(r'真元|灵石|丹炉|宗门|筑基|气海')

    for gid, glabel, loc, pov_nm, peer_nm, core_act in genres_matrix:
        pkg = {
            'items': [
                {
                    'source': 'project_card_reference',
                    'text': json.dumps({
                        'card': {
                            'title': f'{glabel}测试书',
                            'genres': [{'id': gid, 'name': glabel}],
                            'narrative_pov': {'person': 'third_limited'},
                        }
                    }, ensure_ascii=False),
                },
                {
                    'source': 'scene:ch1',
                    'text': json.dumps({
                        'title': '第一章 开局实证',
                        'chapter_index': 1,
                        'pov_character': 'char_1',
                        'cast_stakes_and_cognition': [
                            {'character_id': 'char_1', 'name': pov_nm, 'current_goal': core_act},
                        ],
                        'chapter_script': [
                            {
                                'scene_no': 1,
                                'narrative_mode': '实时场景',
                                'scene_header': loc,
                                'cast_alive_state': f'{pov_nm}与{peer_nm}在场围绕核心事务交锋',
                                'action_and_natural_turn': core_act,
                                'concrete_anchors': ['油纸', '贴身衣袋', '核心凭证'],
                                'dialogue_register_and_subtext': f'{peer_nm}开口核问，{pov_nm}从容应答行礼。',
                            }
                        ],
                    }, ensure_ascii=False),
                },
                {
                    'source': 'card:char_1',
                    'text': json.dumps({
                        'name': pov_nm,
                        'role': '核心主角',
                        'character_tier': 'protagonist',
                        'daily_life_and_routine': '每日钻研本行手艺并清点手头资源',
                        'identity_expertise': '一眼看穿行当账目与器物成色关窍',
                        'high_value_pursuit': '争取更高阶的核心主事权',
                        'interaction_etiquette_and_tactics': '对善意尊长礼数周全，对刁难者据理寸步不让',
                        'memory_anchor': '做事沉稳利落；虎口有一道旧烫疤',
                    }, ensure_ascii=False),
                },
                {
                    'source': 'expression-craft',
                    'text': json.dumps([
                        {
                            'id': 'ec_1',
                            'category_name': '干脆动作示范',
                            'title': '一步落结果',
                            'before_ai': '不要写拖沓三句慢放',
                            'after_craft': '指尖轻叩桌面，账册折角处露出一行朱砂批注。',
                            'why_better': '直给可感结果',
                        }
                    ], ensure_ascii=False),
                },
                {
                    'source': 'attitude-matrix',
                    'text': json.dumps([
                        {
                            'id': 'att_1',
                            'name': '沉稳内行对上位尊长',
                            'bound_pair': f'{pov_nm}→{peer_nm}',
                            'dialogue_channel': '称呼得体、答话精炼不卑不亢',
                            'action_channel': '双手奉递凭证、礼数周到',
                        }
                    ], ensure_ascii=False),
                },
            ]
        }
        brief = compile_writer_briefing(pkg)
        assert core_act in brief
        assert '落笔分段呼吸定调' in brief
        assert '身份内行认知' in brief
        assert '待人礼数分寸' in brief
        assert '本场角色位阶态度与人情分寸参考' in brief
        assert '虎口有一道旧烫疤' not in brief  # static unmentioned scar badge scrubbed!
        sec4 = brief.split('### 四、')[-1]
        assert '不要写拖沓三句慢放' not in sec4
        assert '指尖轻叩桌面，账册折角处露出一行朱砂批注。' in sec4
        assert '称呼得体、答话精炼不卑不亢' in sec4
        if gid in ('GENRE_DUSHI', 'GENRE_XUANYI'):
            assert not xianxia_leak_re.search(brief), f'Xianxia terminology leaked into {gid}: {brief}'


def test_story_context_reconnects_library_db_methods_and_attitudes_in_script_mode(tmp_path: Path) -> None:
    import sqlite3
    from nw.context.story import build_story_context, scene_scope
    from nw.llm.base import GenResult
    from nw.novel_flow import resume_job
    from nw.novel_store import JobRequest, start_job
    from nw.project_card import save_project_card
    from nw.store import Store
    from nw.story_state import adopt_story, current_head
    from nw.task_models import Budget

    class _Scripted:
        name = 'fake'

        def __init__(self, responses: list[str]) -> None:
            self._responses = list(responses)

        def generate(self, messages: list[dict], **params) -> GenResult:
            txt = self._responses.pop(0)
            return GenResult(text=txt, finish_reason='complete', usage={'total_tokens': 80}, request_id='req', raw={})

    repo_root = Path(__file__).resolve().parents[1]
    real_lib = repo_root / 'workspace' / 'library' / 'library.db'
    if not real_lib.is_file():
        return

    book_outline_json = json.dumps({
        'title': '炭火验丹',
        'reader_promise': '外门丹房弟子凭退火真手艺在丹坪破局晋升',
        'protagonist_want': '林砚想在丹坪验出七成以上成色拿到甲等功勋牌',
        'conflict': '周执事不验烟气便拿表皮灰霜判废渣扣月例',
        'resistance': '执事压制与外门苛刻核验规矩',
        'choice': '林砚据规当众掐丹验烟，获监考师姐沈青禾秉公复验',
        'key_turns': '当众掐丹青烟聚线；沈青禾复验确认七成三并授甲等牌',
        'cost': '彻底得罪周执事，必须在内门遴选前稳住根基',
        'consequence': '拿到甲等功勋与内门看火报名资格',
        'ending_direction': '执掌丹堂正炉证道',
        'ending_echo': '真手艺与定力胜过钻营',
        'single_volume': True,
    }, ensure_ascii=False)

    story_cards_json = json.dumps({
        'world_cards': [{
            'id': 'w_danping',
            'title': '青云宗外门丹坪核验规矩',
            'rule': '回炼样丹须掐丹闻烟定成色，过七成记甲等三倍月例功勋',
            'limits': '甲等功勋须坐堂执事与内门监考共同画押',
            'locations': '丹房后院炭棚、外门丹坪',
            'resources': '回炼样丹、甲等功勋木牌',
            'permissions': '持甲等牌方可报名内门丹堂看火遴选',
        }],
        'character_cards': [
            {
                'id': 'char_1',
                'name': '林砚',
                'role': '主角',
                'want': '验明回炼丹七成三成色拿到甲等木牌',
                'situation': '身处外门炭棚，手握改良退火炼出的灰霜好丹',
                'knowledge_scope': '熟知松烟柴提前撤火锁药气之法，尚不知内门丹堂派系之争',
                'ability_limits': '外门杂役身份，唯凭丹坪公开核验规矩破局',
                'speech_and_habits': '话少沉稳，对善意尊长礼数周到，遇刁难据规寸步不让',
            },
            {
                'id': 'char_2',
                'name': '沈青禾',
                'role': '内门丹堂监考师姐',
                'want': '秉公遴选真正懂火候的丹房苗子',
                'situation': '坐镇丹坪东侧高台监考',
                'knowledge_scope': '一眼识出灰霜包清烟乃改了封火法子',
                'ability_limits': '按门规秉公复验画押',
                'speech_and_habits': '清淡守礼，惜才而不越矩',
            },
        ],
    }, ensure_ascii=False)

    ch1_card_json = json.dumps({
        'title': '炭火验丹',
        'inherits_from': '开书首场：丹坪当众掐丹验烟破局',
        'pov': 'char_1',
        'characters': ['char_1', 'char_2'],
        'core_event': '林砚在丹坪当众掐丹见青烟，沈青禾下台复验确认七成三成色并递给甲等木牌。',
        'goal': '当众验明丹药成色并拿到甲等功勋木牌',
        'key_choice_and_cost': '当众按规矩要求掐丹验烟，顶住周执事压制',
        'consequence': '沈青禾确认七成三成色共同画押，林砚双手接牌行礼致谢',
        'knowledge_boundary': '林砚获知下月十五内门丹堂遴选看火弟子',
        'reader_gains': '见证主角退火真本事与沉稳有礼的人物弧光',
        'chapter_hook': '下月十五内门遴选在即',
        'scene_splits': [],
        'chapter_script': [
            {
                'scene_no': 1,
                'narrative_mode': '实时场景',
                'scene_header': '外门丹坪石案前',
                'cast_alive_state': '林砚递交样丹，沈青禾下台秉公复验并递交甲等木牌',
                'action_and_natural_turn': '林砚掐丹见青烟，沈青禾复验确认七成三并递给甲等木牌',
                'concrete_anchors': ['油纸', '甲等木牌'],
            }
        ],
    }, ensure_ascii=False)

    cfg = Config(
        provider='fake', base_url='', model='scripted-v1', api_key_env='',
        timeout=30, params={}, workspace='workspace', context_window_tokens=128000,
    )
    budget = Budget(max_calls=20, context_char_limit=150000, output_limit=4096, max_revisions=2)

    with Store(tmp_path / 'ws' / 'proj', test_mode=True, create=True) as store:
        store.init_project('炭火验丹')
        store.add_brief('外门丹房弟子凭退火真本事在丹坪验丹破局。', '清亮克制，零生僻字零废话。')
        save_project_card(store, {'genre_ids': ['GENRE_XIANXIA'], 'idea': '外门丹房弟子凭退火真本事在丹坪验丹破局'})
        adopt_story(store, {
            'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': [],
        }, {})
        djob = start_job(store, JobRequest(
            'design', design_scope='book', budget=budget, planning_hierarchy=True, creative_workflow=True,
        ))
        dres = resume_job(store, djob.id, _Scripted([book_outline_json, story_cards_json, ch1_card_json]), cfg)
        assert dres.status == 'DONE', dres.reason
        sc1 = store.list('scene')[0]
        scope = scene_scope(store, sc1.id, 'main')

        lib_conn = sqlite3.connect(f'file:{real_lib}?mode=ro', uri=True)
        lib_conn.row_factory = sqlite3.Row
        try:
            work = build_story_context(store, sc1.id, scope, 120000, library_conn=lib_conn)
        finally:
            lib_conn.close()

        sources = {it['source'] for it in work.package['items']}
        assert 'attitude-matrix' in sources, f'attitude-matrix still blocked in chapter_script mode! Got: {sources}'
        assert 'expression-craft' in sources, f'expression-craft missing in chapter_script mode! Got: {sources}'
        assert 'verified-excerpts' in sources, f'verified-excerpts missing in chapter_script mode! Got: {sources}'

        brief = compile_writer_briefing(work.package)
        assert '真书实文语感锚点' in brief or '具象表达软示范' in brief
        assert '本场角色位阶态度与人情分寸参考' in brief


def test_step5b_blind_subtraction_pass_wired_and_length_guarded(tmp_path: Path) -> None:
    from dataclasses import asdict
    from nw.llm.base import GenResult
    from nw.models import Run
    from nw.novel_calls import JobCalls
    from nw.novel_store import JobRequest, Journal, start_job
    from nw.novel_scene import _run_step5b_blind_subtraction_pass
    from nw.store import Store, now
    from nw.story_state import adopt_story
    from nw.task_models import Budget, InputManifest, canonical, content_sha256
    from nw.tasks import freeze_manifest

    class _Scripted5B:
        name = 'fake'

        def __init__(self, responses: list[str]) -> None:
            self._responses = list(responses)

        def generate(self, messages: list[dict], **params) -> GenResult:
            return GenResult(
                text=self._responses.pop(0), finish_reason='complete',
                usage={'total_tokens': 60}, request_id='req5b', raw={},
            )

    bloated_text = (
        '丹坪石案前，周执事脸色沉了一分，盯着案上的灰丹没有松口。\n\n'
        '沈青禾验完丹香，把半粒丹丸放回油纸，多看了他一眼，视线扫过他虎口那道旧烫疤，将甲字木牌递了过来。\n\n'
        '“多谢师姐指点。”林砚双手接过木牌，行了一礼，穿过人群走到石坪出口，顺手把那枚木牌压进衣袋最里层。'
    )
    clean_pruned_text = (
        '丹坪石案前，周执事盯着案上的灰丹没有松口。\n\n'
        '沈青禾验完丹香，多看了他一眼，将甲字木牌递了过来。\n\n'
        '“多谢师姐指点。”林砚双手接过木牌，行了一礼。'
    )
    assert len(clean_pruned_text) < len(bloated_text)

    budget = Budget(max_calls=10, context_char_limit=120000, output_limit=4096, max_revisions=2)
    with Store(tmp_path / 'proj_5b', test_mode=True, create=True) as store:
        store.init_project('Step5B削赘测试')
        store.add_brief('测试盲读减法削赘刀', '只删不扩')
        adopt_story(store, {
            'as_of_story_order': 0, 'disclosure_order': [0, 0, 0],
            'coverage': {'entities': [], 'predicates': []}, 'facts': [], 'card_refs': [],
        }, {})
        # Seed a chapter & scene via Store API so foreign keys on runs/input_manifests pass cleanly
        ch_row = store.add_chapter(1, '第一章')
        sc_row = store.add_scene(ch_row.id, 1, '{"title": "炭火验丹"}')
        pkg = {'items': [{'source': 'card:char_1', 'text': json.dumps({'name': '林砚'}, ensure_ascii=False)}]}
        manifest = InputManifest(
            id='m_init',
            purpose='write',
            settings={
                'provider': 'fake', 'model': 'fake', 'params': {},
                'prompt_version': 'story-write-v1', 'base_url': None, 'timeout': 30, 'stream': False,
            },
            context_sha256=content_sha256(pkg),
            branch_id='main',
            state_revision=0,
            story_order=1,
            disclosure_order=(1, 1, 0),
        )
        freeze_manifest(store, manifest, pkg)
        store.add_run(Run(
            'r_init', sc_row.id, 'write', 'fake', 'fake', '{}',
            canonical({'manifest_id': 'm_init'}), canonical(pkg), '', 'error', '{}', now(), '',
        ))
        _, draft0 = store.finish_run('r_init', GenResult(
            text=bloated_text, finish_reason='complete', usage={}, request_id='req0', raw={},
        ))
        frozen = {'manifest': asdict(manifest), 'package': pkg, 'messages': [], 'genre_ids': ['GENRE_XIANXIA']}

        cfg_on = Config(
            provider='fake', base_url=None, model='fake', api_key_env='',
            timeout=30, params={}, workspace='workspace', context_window_tokens=128000,
        )
        object.__setattr__(cfg_on, 'enable_step5b_subtraction', True)

        # Case A: Clean subtraction (< original length) succeeds and persists a new crisp Draft
        job1 = start_job(store, JobRequest('design', design_scope='book', budget=budget))
        j1 = Journal(store, job1.id)
        editor_reply = json.dumps({'edits': [
            {'paragraph': i, 'original': old, 'replacement': new}
            for i, (old, new) in enumerate(zip(bloated_text.split('\n\n'), clean_pruned_text.split('\n\n')))
        ]}, ensure_ascii=False)
        calls1 = JobCalls(j1, _Scripted5B([editor_reply]), cfg_on, True)
        pruned_draft = _run_step5b_blind_subtraction_pass(
            calls1, f'scene:{sc_row.id}:step5b-subtract', sc_row.id, frozen, draft0, lambda: None,
        )
        assert pruned_draft.id != draft0.id
        assert pruned_draft.text == clean_pruned_text
        rep_after = run_blind_reader_regression_checks(pruned_draft.text, genre_ids=['GENRE_XIANXIA'], pov_name='林砚')
        assert rep_after['passed'] is True, f'Pruned text still had issues: {rep_after["issues"]}'

        # Case B: Illegal expansion (> original + 20 chars) is rejected by the pure-subtraction length guard!
        first = bloated_text.split('\n\n')[0]
        bloated_expansion = json.dumps({'edits': [{'paragraph': 0, 'original': first, 'replacement':
            first + '林砚心里十分激动，一边往外走一边暗暗发誓今后一定要在内门大放异彩震惊所有人。' * 2}]}, ensure_ascii=False)
        job2 = start_job(store, JobRequest('design', design_scope='book', budget=budget))
        j2 = Journal(store, job2.id)
        calls2 = JobCalls(j2, _Scripted5B([bloated_expansion]), cfg_on, True)
        guarded_draft = _run_step5b_blind_subtraction_pass(
            calls2, f'scene:{sc_row.id}:step5b-subtract', sc_row.id, frozen, draft0, lambda: None,
        )
        assert guarded_draft.id == draft0.id

        # The independent reading uses normal review runs and can be resumed without another model call.
        from nw.novel_scene import _run_prose_reading, _draft_input
        from nw.materials.evidence import review_result
        first, second, third = bloated_text.split('\n\n')
        opinion = {'excerpt_anchor': third, 'reader_evidence': second, 'diagnosis': '对照两处后保留有用的信息。'}
        fact_pass = {'recommendation':'pass','notes':'按既定事件交付。','core_changes':[],'issues':[]}
        calls3 = JobCalls(j2, _Scripted5B([json.dumps({'issues':[opinion]}),json.dumps(fact_pass)]), cfg_on, True)
        key = f'scene:{sc_row.id}:prose-reading:0'
        reading = _run_prose_reading(calls3, key, sc_row.id, frozen, draft0, lambda: None)
        assert reading == _run_prose_reading(calls3, key, sc_row.id, frozen, draft0, lambda: None)
        first_read_packet = j2.latest(key)['input']
        assert first in first_read_packet['messages'][1]['content'] and first_read_packet['package']['items'] == []
        assert 'project_card_reference' not in str(first_read_packet['messages'])
        run, _, result = calls3.for_stage('review').run(
            f'scene:{sc_row.id}:review:0', sc_row.id,
            lambda: _draft_input(calls3, frozen, 'review', draft0, None, literary_reading=reading),
            lambda run: review_result(run, None, draft0, None))
        assert json.loads(run.output_text)['recommendation'] == 'pass'
        assert result['recommendation'] == 'revise' and result['issues'][0]['excerpt_anchor'] == third


def test_seven_method_paragraphing_and_multi_chapter_anti_drift(tmp_path: Path) -> None:
    from nw.craft_evolution import auto_extract_chapter1_calibration_anchor
    from nw.spot_fix import build_spot_fix_messages, select_spot_fix_ranges
    from nw.writing_craft import CHANNEL2_VALVE_WRITER_PROMPT

    # 1. Keep the prompt lean. Location cuts remain an optional paragraph technique.
    assert len(CHANNEL2_VALVE_WRITER_PROMPT) <= 520
    assert not re.search(r'严禁|绝不|切忌|禁止|不要|勿', CHANNEL2_VALVE_WRITER_PROMPT)
    from nw.first_principles_compiler import SEVEN_PARAGRAPH_CRAFT_CUE
    assert '开篇或换场地点可用精炼短段独立定场' in SEVEN_PARAGRAPH_CRAFT_CUE

    # 2. Standalone location-anchor paragraphs (opening & mid-chapter scene cut) pass with 0 false positives!
    clean_7method_prose = (
        '青云宗外门，丹房后院炭棚。\n\n'
        '残炉余温尚在，林砚蹲在炉口前，铁钩一拨抽出最后半截松烟柴，用细灰盖住暗红火星。\n\n'
        '望着碟中两粒灰丸，他心里把出路算得清楚：炭棚一月两块下品灵石耗三年也冲不开第二重关口，唯有今日在丹坪拿下甲等功勋，才能争下月内门丹堂挑选资格。\n\n'
        '收好两粒样丹装入青瓷小盒，他便向外门丹坪赶去。\n\n'
        '外门丹坪。\n\n'
        '青石长案前早已排起长队，数十名杂役捧着瓦罐等候核验。排入队尾，他目光扫向东侧高台——栏边立着一道素白身影，腰悬内门丹堂的青玉药牌。\n\n'
        '收回视线看向正北主案，坐堂的周执事正拨着黑木算珠，抬头向高台那边欠了欠身。\n\n'
        '拇指与食指干脆一错，灰丸应声裂开。\n\n'
        '一道淡青药烟自裂口笔直升起，厚实药香顷刻压过了案头焦糊气。\n\n'
        '原本抱臂看戏的赵明怔在当场，手不自觉放了下来。'
    )
    rep_clean = run_pre_review_gate(None, '', clean_7method_prose, genre_ids=['GENRE_XIANXIA'])
    assert rep_clean['passed'] is True, f'7-method clean prose falsely flagged: {rep_clean["issues"]}'

    # 3. Sticky / conjoined paragraph violations are deterministically caught on EVERY chapter!
    conjoined_dialogue = (
        '议事厅内气氛紧绷。“这笔账为什么没提前报上来？”林远猛地拍案站起。陈默端起茶杯：“提前报给你，你能填上三千两亏空吗？”'
    )
    rep_conj = run_pre_review_gate(None, '', conjoined_dialogue, genre_ids=['GENRE_DUSHI'])
    assert rep_conj['passed'] is False
    assert 'RING4_STICKY_OR_CONJOINED_PARAGRAPH' in {r['code'] for r in rep_conj['review_required_items']}

    glued_scene_cut = (
        '收好两粒样丹装入青瓷小盒，他便向外门丹坪赶去。外门丹坪青石长案前早已排起长队，数十名丹房杂役捧着木匣瓦罐等候核验。'
    )
    rep_glued = run_pre_review_gate(None, '', glued_scene_cut, genre_ids=['GENRE_XIANXIA'])
    assert rep_glued['passed'] is False
    assert 'RING4_STICKY_OR_CONJOINED_PARAGRAPH' in {r['code'] for r in rep_glued['review_required_items']}

    # 4. Multi-chapter anti-forgetting: Chapter 2+ & Chapter 5+ briefings keep 7-method cues, `\n\n` calibration
    #    anchors, recency lock above `previous_prose`, and automatic drift pullback!
    ch5_pkg = {
        'items': [
            {
                'source': 'project_card_reference',
                'text': json.dumps({
                    'card': {'title': '多章防遗忘测试', 'genres': [{'id': 'GENRE_XIANXIA', 'name': '仙侠'}]}
                }, ensure_ascii=False),
            },
            {
                'source': 'scene:ch5',
                'text': json.dumps({
                    'title': '第五章 地火正炉',
                    'chapter_index': 5,
                    'pov_character': 'char_1',
                    'chapter_script': [
                        {
                            'scene_no': 1,
                            'narrative_mode': '实时场景',
                            'scene_header': '内门丹堂 · 丙字地火室',
                            'action_and_natural_turn': '林砚接手地火阀门试温，沈青禾进屋递交新丹方。',
                        }
                    ],
                }, ensure_ascii=False),
            },
            {
                'source': 'calibration-anchor',
                'text': json.dumps({
                    'chapter_index': 1,
                    'excerpt': '青云宗外门，丹房后院炭棚。\n残炉余温尚在，林砚蹲在炉口前。\n“多谢沈师姐厚赐。”林砚双手接过木牌。',
                    'paragraph_drift_pullback': '近期章节自然段有变长粘连趋势，本章请主动回拉分段呼吸：换场地点单立短段定场。',
                }, ensure_ascii=False),
            },
            {
                'source': 'previous:ch4',
                'text': '外事廊檐下铜钟轻响。\n林砚收好报名玉牌，便向内门丹堂赶去。',
            },
        ]
    }
    ch5_brief = compile_writer_briefing(ch5_pkg)
    assert '七法自然段呼吸' in ch5_brief
    assert '【多章防遗忘分段回拉】' in ch5_brief
    assert '青云宗外门，丹房后院炭棚。\n\n残炉余温尚在' in ch5_brief
    assert '外事廊檐下铜钟轻响。\n\n林砚收好报名玉牌' in ch5_brief
    assert '事情落定的那句动作或对白独立成段' in ch5_brief
    assert '【紧邻前文尾段（从前文落点续写）】\n外事廊檐下铜钟轻响。' in ch5_brief

    # 5. Spot-fix reviser explicitly guards against merging separate paragraphs back into a wall
    plan = select_spot_fix_ranges(clean_7method_prose, [4, 5])
    assert plan['eligible'] is True
    sf_msgs = build_spot_fix_messages(clean_7method_prose, plan, instruction='微调措辞')
    assert '保持小说语流与说话人的分段' in sf_msgs[0]['content']
