"""End-to-end regression tests for Plan B (material buckets + 板块127 + dual-layer KB)
and Plan A (11-substep material-driven production pipeline across Steps 1-5).
"""
from __future__ import annotations

import json
import pytest
from pathlib import Path

from nw.cards import read_card
from nw.materials.step_organizer import audit_step_materials, load_rules, organize_workspace_materials
from nw.step_materials_reader import retrieve_step_materials
from nw.story_models import CardRef
from nw.story_state import current_head, revision_state
from nw.studio.production import ProductionService
from nw.substep_pipeline import should_use_substeps
from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE
from six_step_fixture import (
    DIRECTION,
    DRAFT,
    FINAL_GATE,
    REVIEW,
    DesktopBook,
    RecordingModel,
    desktop_config,
)


def test_plan_b_repaired_buckets_block127_allowlist_and_stub_filtering(tmp_path: Path) -> None:
    rows = [
        # Step 2 relationship rule from 资料库.txt (must enter 人物非对称关系与势力.jsonl!)
        {
            'id': 'r_rel_1', 'key': '5.6_权力不对称', 'profile': 'character', 'state': 'approved',
            'sha256': 's1', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '关系中谁拥有更多的决定权、资源、话语权或信息权。',
        },
        {
            'id': 'r_fac_1', 'key': '22.1_势力自动互动', 'profile': 'world', 'state': 'approved',
            'sha256': 's2', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '不依赖主角触发的势力间关系变化。',
        },
        # Step 2 pure character-creation spec (must NOT flood Step 5 对白与潜台词.jsonl!)
        {
            'id': 'r_char_only', 'key': '4.1_弧光五阶段', 'profile': 'character', 'state': 'approved',
            'sha256': 's3', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '角色从旧我到新我的五个阶段变化轨迹。',
        },
        # Step 5 genuine character dialogue/voice rule (MUST enter 对白与潜台词.jsonl)
        {
            'id': 'r_voice_dlg', 'key': '7.2_情感在对话中的呈现', 'profile': 'character', 'state': 'approved',
            'sha256': 's4', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '情感通过停顿、语气与潜台词在对话中传递给读者。',
        },
        # Promoted 板块127 prose-conversion rules (ONLY Step 5, NEVER Steps 1-4!)
        {
            'id': 'r_127_act', 'key': '127.10_设计转化为动作描写的操作规则', 'profile': 'material_conversion',
            'state': 'approved', 'sha256': 's5', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '将设计参数中的角色状态转化为标志性动作或身体反应。',
        },
        {
            'id': 'r_127_dlg', 'key': '127.9_设计转化为对话的操作规则', 'profile': 'material_conversion',
            'state': 'approved', 'sha256': 's6', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '将角色目标与隐瞒信息转化为对话潜台词与权力动态。',
        },
        {
            'id': 'r_127_env', 'key': '127.11_设计转化为环境描写的操作规则', 'profile': 'material_conversion',
            'state': 'approved', 'sha256': 's7', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '将氛围转化为光线温度声音气味，将空间转化为结构边界。',
        },
        {
            'id': 'r_127_pace', 'key': '127.13_设计转化中的信息释放层级控制', 'profile': 'material_conversion',
            'state': 'approved', 'sha256': 's8', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '表层直接呈现40%，中层对话动作暗示30%，深层象征隐喻30%。',
        },
        # Legacy meta-process 127.5 MUST stay blocked everywhere!
        {
            'id': 'r_127_meta', 'key': '127.5_各板块设计应用对应表', 'profile': 'material_conversion',
            'state': 'approved', 'sha256': 's9', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '旧流程各板块设计应用对应表，动作对话环境与权力规则汇总。',
        },
        # Empty placeholder stub MUST be filtered under purify=True!
        {
            'id': 'r_stub', 'key': '板块56 对话目的', 'profile': 'expression', 'state': 'approved',
            'sha256': 's10', 'path': '02_原版资料/原始资料/资料库.txt',
            'meaning': '原位置只提供标题或不完整的语义结构。',
        },
    ]

    rep = organize_workspace_materials(tmp_path, rows_override=rows, test_mode=True)
    assert rep['zero_loss_verified'] is True
    assert rep['purity_audit']['all_passed'] is True, rep['purity_audit']

    # 1. Step 2 relationship bucket gets 5.6 + 22.1
    rel_file = (tmp_path / 'materials_by_step' / '02_建世界卡和人物卡' / '人物非对称关系与势力.jsonl').read_text(encoding='utf-8')
    assert '5.6_权力不对称' in rel_file
    assert '22.1_势力自动互动' in rel_file
    assert '127.10_' not in rel_file and '127.5_' not in rel_file

    # 2. Step 5 dialogue bucket excludes 4.1_弧光五阶段, includes 7.2 + 127.9
    dlg_file = (tmp_path / 'materials_by_step' / '05_写正文' / '对白与潜台词.jsonl').read_text(encoding='utf-8')
    assert '4.1_弧光五阶段' not in dlg_file
    assert '7.2_情感在对话中的呈现' in dlg_file
    assert '127.9_设计转化为对话的操作规则' in dlg_file
    assert '127.5_' not in dlg_file

    # 3. Step 5 purified recall retrieves 板块127 rules and skips stub + 127.5 meta
    hits_act = retrieve_step_materials(tmp_path, 'draft_chapter', '设计转化为动作 身体反应', functional_hint='动作与肢体描写', limit=4, test_mode=True, purify=True)
    assert any('127.10_' in h['key'] for h in hits_act)
    assert not any('127.5_' in h['key'] for h in hits_act)

    hits_dlg = retrieve_step_materials(tmp_path, 'draft_chapter', '对话 潜台词 权力动态', functional_hint='对白与潜台词', limit=4, test_mode=True, purify=True)
    assert any('127.9_' in h['key'] for h in hits_dlg)
    assert not any('原位置只提供标题' in h['excerpt'] for h in hits_dlg)

    hits_s2 = retrieve_step_materials(tmp_path, 'story_cards', '权力不对称 势力 关系 动作', limit=4, test_mode=True, purify=True)
    assert any('5.6_权力不对称' in h['key'] for h in hits_s2)
    assert not any(h['key'].startswith('127.') for h in hits_s2)


def test_should_use_substeps_auto_vs_explicit() -> None:
    class _Cfg:
        def __init__(self, model='gpt-test', substeps_mode=None):
            self.model = model
            self.substeps_mode = substeps_mode

    class _Store:
        def __init__(self, test_mode=False):
            self.test_mode = test_mode

    assert should_use_substeps('fake', _Cfg(), store=_Store(False)) is False
    assert should_use_substeps('openai_compat', _Cfg(), store=_Store(True)) is False
    assert should_use_substeps('openai_compat', _Cfg(), store=_Store(False)) is True
    assert should_use_substeps('fake', _Cfg(substeps_mode='on'), store=_Store(True)) is True
    assert should_use_substeps('openai_compat', _Cfg(substeps_mode='off'), store=_Store(False)) is False


@pytest.mark.parametrize('legacy', [False, True])
def test_full_11_substep_pipeline_preserves_all_writing_rules_and_checkpoints(tmp_path: Path, monkeypatch, legacy) -> None:
    # Older books still use the separate 5A translation pass. Current scripts go straight to prose.
    sub1a_contract = {
        'title': '青灰灵根求生录',
        'core_selling_point': '四灵根底层杂役靠水路账本与稳健布局反杀盘剥执事',
        'reader_promise': '每一步生路与境界突破都靠真实眼力与硬代价换来',
        'combo_design_blueprint': '凡人修仙的修行门槛与种田经营的积累相辅相成。',
        'core_mystery_and_symbol': '旧溢水槽与铜盆落秤',
        'protagonist_want': '保住种药的手并攒够筑基资粮',
        'protagonist_daily_life_base': '在下坡药园当杂役', 'protagonist_payoff_dna': '懂根痕却没有分水权',
        'story_drive_mode': '由欠药受制到争得尾泉租契，积攒独立修行所需资粮。',
        'core_conflict_direction': '下坡药园被压回潮导致连年欠产，执事借欠账逼人去洗脉沟顶差',
        'no_easy_exit': '陈默的租契抵在执事手里，不核清欠账就得去洗脉沟顶差。',
        'contract_summary': '陈默以四灵根守青岚宗下坡药园，面对罗槐克扣欠账，借根痕验水打开生路。',
    }
    sub1b_outline = {
        'title': '青灰灵根求生录',
        'opening_hook': '收药过秤，罗槐刮掉一斤七两余数改报两斤欠账，限次日午前交齐。',
        'key_turns': '溢水槽反水暴露改阵痕迹。', 'choice': '陈默争取独立的尾泉租契。',
        'conflict': '上坡改分水阵把回潮压进下坡，陈默必须查清水路保住药畦与性命。',
        'consequence': '陈默守住尾泉租契并靠稳健筹谋筑基。',
        'world_and_cast_needs': '世界：青岚宗药园收药与分水规则；主要人物：陈默、罗槐。',
        'protagonist_name': '陈默',
        'core_cast': [
            {'id': 'char_1', 'name': '陈默', 'role': '药园杂役', 'appear_stage': '开篇', 'story_function': '要求复核收药余数'},
            {'id': 'char_2', 'name': '罗槐', 'role': '执事', 'appear_stage': '开篇', 'story_function': '改报欠账'},
        ],
        'story_segments': [
            {'title': '从欠药到自立', 'volume_indices': [1],
             'story': '陈默舍不得拔幼苗，发现同畦两道水痕。他查明废渠返水，免去欠药，靠试种废畦进了外门。'},
            {'title': '争水', 'volume_indices': [2],
             'story': '进外门才有资格上山查阵。陈默找到改阵的人，争得尾泉长租，靠种药积攒的资粮筑基。'},
        ],
        'volume_roadmap': [
            {'volume_index': 1, 'title': '下坡药园', 'story': '罗槐改秤逼赔，陈默查出返水，接下废畦考入外门。', 'opening_deadlock': '罗槐改报欠账。',
             'protagonist_journey': '陈默借根痕查水路。', 'core_conflict': '罗槐拒绝复称。', 'volume_climax': '发现溢水槽返水。'},
            {'volume_index': 2, 'title': '尾泉租契', 'story': '陈默进山查阵，向执事争得水源，靠种药筑基。', 'opening_deadlock': '返水的源头还在上坡。',
             'protagonist_journey': '陈默找出改动的分水阵。', 'core_conflict': '执事阻挠。', 'volume_climax': '陈默换得尾泉租契。'},
        ],
        'text': '陈默在青岚宗药园做了三年杂役。罗槐刮掉他的收药木牌，陈默没有硬顶，而是查出旧溢水槽返水真相，一步步换取外门名牌与尾泉长租。',
        'single_volume': False,
    }
    sub2a_world = {
        'world_cards': [
            {
                'id': 'world_1',
                'title': '青岚收药与验水规矩',
                'rule': '药草欠产须在次日午前补齐，否则罚去洗脉沟顶三夜差；同夜多畦返水则先免赔再查水路。',
                'limits': '单畦根痕无法定责，且复称须保留原草未混筐。',
                'cost': '去洗脉沟顶差常伤双手经脉。',
                'time_and_terminology': '青露草、洗脉沟、收药木牌',
            }
        ],
    }
    sub2b_cast = {
        'character_cards': [
            {
                'id': 'char_1',
                'name': '陈默',
                'role': '青岚宗下坡药园四灵根杂役',
                'want': '保住双手与药畦，攒够炼气三层灵石',
                'fear_and_bottom_line': '最怕进洗脉沟废手断了种药活计',
                'speech_and_habits': '少喊冤，先看秤盘与交期再开口',
                'knowledge_scope': '只见过自家畦边草根与浇水牌',
                'current_mood': '过秤前隐隐不安，盘算保住两株幼苗',
                'arc_milestones': [{'stage': '以验水免赔站稳脚跟', 'status': 'active', 'trigger': '查实双痕返水'}],
                'text': '冷静隐忍的四灵根杂役。',
            },
            {
                'id': 'char_2',
                'name': '罗槐',
                'role': '青岚宗外门药园管事执事',
                'want': '尽快填平上坡压下来的欠产账',
                'speech_and_habits': '报数冷淡，爱用指甲刮木牌原数',
                'knowledge_scope': '知道上坡催药紧，不把杂役放在眼里',
                'text': '圆滑精明的管园执事。',
            },
        ],
    }
    sub2c_relations = {
        'character_relations': [
            {
                'character_id': 'char_1',
                'character_name': '陈默',
                'asymmetric_relations': [
                    {
                        'target_id': 'char_2',
                        'target_name': '罗槐',
                        'perceived_tier': '掌管收药与派差的顶头执事',
                        'surface_attitude': '低声问交期不争执',
                        'true_attitude': '记账防备，绝不拿手赌气',
                        'trust': '极低',
                        'shared_history': '三年来见惯其顺手抹零',
                        'knows_about_target': '知道他只认账数与交期',
                    }
                ],
            },
            {
                'character_id': 'char_2',
                'character_name': '罗槐',
                'asymmetric_relations': [
                    {
                        'target_id': 'char_1',
                        'target_name': '陈默',
                        'perceived_tier': '任凭拿捏的底层杂役',
                        'surface_attitude': '公事公办报欠数',
                        'true_attitude': '笃定他只能认栽补草',
                        'trust': '无',
                        'shared_history': '三年从未顶撞过一句',
                        'knows_about_target': '不知陈默会查旧槽根痕',
                    }
                ],
            },
        ],
    }
    sub3a_vol_story = {
        'title': '第一卷·欠收的人',
        'volume_stages': [
            {'chapter_range': '1-3', 'title':'验水', 'protagonist_journey':'陈默查出三畦同夜返水，免赔。'},
            {'chapter_range': '4-30', 'title':'试种', 'protagonist_journey':'陈默改种废畦，凭两季成药考入外门。'},
        ],
        'chapter_splits': [
            {'chapter_index': 1, 'mission':'罗槐改账，陈默要拔幼苗补账，却发现草根的双白痕。'},
            {'chapter_index': 2, 'mission':'陈默联合下游两畦留根待验。'},
            {'chapter_index': 3, 'mission':'陈默验明返水，免赔。'},
        ],
        'opening_situation': '收药日罗槐刮掉陈默一斤七两余数改报两斤。',
        'goal': '免除欠账与洗脉沟顶差，凭废畦种药攒够外门入门试成药。',
        'turn': '陈默验实三畦同夜返水翻掉欠账，拒绝罗槐换渠荐书，改以成药自考外门。',
        'ending_shift': '陈默拿到外门名牌，却发现废渠正是上坡回潮出口。',
        'text': '陈默在收药日被罗槐改账逼到绝路，临拔换药幼苗时发现草根双白痕，借下游两畦联验免赔并接下废畦，两季磨进炼气三层考入外门。',
    }
    sub3b_vol_pacing = {
        'chapter_outline_summary': '第1-3章验水翻账；第4-20章废畦养药；第21-30章以药换试入外门。',
        'detailed_chapters': [
            {'chapter_index': 1, 'title': '两道白痕', 'locations': ['收药棚', '药畦'],
             'present_cast_ids': ['char_1', 'char_2'], 'story_time_and_span': '收药日傍晚',
             'event_progression': '收药棚里罗槐改账。陈默回畦要用幼苗填账，却在草根看见两道白痕。',
             'chapter_gain_or_shift': '他决定先验水。'},
            {'chapter_index': 2, 'title': '留根', 'locations': ['下游药畦'], 'story_time_and_span': '当夜',
             'event_progression': '陈默到下游比对草根，与两畦杂役商定一同留根待验。',
             'chapter_gain_or_shift': '三畦都留下了证据。'},
            {'chapter_index': 3, 'title': '验水', 'locations': ['旧槽'], 'story_time_and_span': '次日',
             'event_progression': '陈默拿出最后一枚灵石请人验水，查明三畦同夜返水，领回扣钱。',
             'chapter_gain_or_shift': '免赔。'},
        ],
        'chapter_roadmap': [
            '第1章：罗槐刮牌报两斤欠账，陈默回畦欲拔幼苗却发现旧槽旁草根有两道白痕。',
            '第2章：陈默试水并联合下游两畦留根待验。',
            '第3章：陈默花最后一枚灵石跟验免赔，领回扣钱。',
        ],
        'pacing_table': [
            {'chapter_range': '1-3', 'tension_level': '高', 'beat_role': '开局破局', 'promise_slot': '旧溢水槽返水', 'hook_direction': '双白痕来处'},
        ],
    }
    sub4a_director = {
        'title': '第一章 两道白痕',
        'inherits_from': '开卷即逢青岚宗外门药园收药过秤日。',
        'time_and_span': '收药日傍晚至入夜前',
        'location': '青岚宗下坡药园收药棚至陈默药畦旧溢水槽',
        'spatial_anchor': '收药秤旁人声嘈杂，药草入大筐即难复称；药畦边石槽半埋泥中。',
        'pov': 'char_1',
        'characters': ['char_1', 'char_2'],
        'character_initial_moods': {
            'char_1': '过秤前紧张怕分量不够，想尽量保住两株幼苗',
            'char_2': '笃定改完数陈默就会乖乖补草',
        },
        'arc_beat': '陈默从被动盘算填账转向主动查证欠收来由',
        'knowledge_boundary': '陈默此时不知道上坡分水阵的幕后真相，只能看到草根双痕与浇水牌只记一次',
        'disclosure_order': '先亮秤盘改账压力 → 再现洗脉沟伤手旧事 → 结尾揭出草根双白痕异常而不点破幕后水路',
        'promise_plan': '埋设旧溢水槽返水伏笔',
        'scene_splits': [],
    }
    sub4b_synopsis = {
        'title': '第一章 两道白痕',
        'chapter_script': [
            {'scene_header':'收药棚', 'action_and_natural_turn':'罗槐改报欠收，陈默无法复称，只能回去补药。'},
            {'scene_header':'药畦', 'action_and_natural_turn':'陈默发现双白痕和浇水记录不符，暂缓拔苗准备验水。'},
        ],
        'core_event': '罗槐刮掉木牌欠数改报两斤，陈默准备舍幼苗保手时在旧槽旁发现草根双白痕。',
        'chapter_synopsis': (
            '收药过秤时陈默的木牌原记欠一斤七两青露草，罗槐当面用指甲刮去改报整两斤，限次日午前补齐否则去洗脉沟顶三夜差。'
            '陈默看见草已并入大筐无法复称，压下怒意只问交期。回畦路上他想起上个顶差回来连筷子都捏不住的杂役，决心舍掉两株换药幼苗保住双手。'
            '临下手拔苗时，他见旧溢水槽塌泥处草根上有两道齐平白痕，顺排扒开几株皆如此，却与只记过一次水的浇水牌对不上。'
            '陈默权衡拖延换草的代价，决定留半个时辰先查旧槽，把松土虚掩回去按住未拔。'
        ),
        'plot_beats': [
            '罗槐当面刮掉一斤七两改记两斤，限次日午前交齐否则罚去洗脉沟顶差。',
            '陈默见草已混筐无法复称只问交期，回畦想起顶差废手旧事，决心舍两株幼苗保手。',
            '临拔发现旧槽旁整排草根有两道齐平白痕，对照只记一次的浇水牌后留半个时辰先查旧槽。',
        ],
        'key_choice_and_cost': '不当场争三两，也不急拔幼苗，拿紧迫的换草时间换一次查证机会。',
        'consequence': '两株幼苗与带痕活根保留，两斤欠账与午前期限依旧。',
        'chapter_payoff': '罗槐以为拿捏死账，陈默却在舍苗前凭双白痕抓住翻盘线头。',
        'reader_gains': '立住陈默隐忍重实据的性格并抛出旧槽返水悬念。',
        'emotional_arc': '受压隐忍 → 割舍自保 → 发现异常起疑定计',
        'chapter_hook': '干涸旧槽若曾漫水，究竟涨到多高才够得着第二道白痕？',
    }
    sub5a_plan = {
        'scene_focus': '秤前受压隐忍与畦边发现双白痕的心理转向',
        'info_layer_plan': '表层40%写改账与双痕；中层30%借混筐眼神与松手停顿暗示权衡；深层30%留旧槽水路悬念',
        'beat_translations': [
            {
                'beat': '罗槐刮牌改两斤',
                'causal_trigger_and_mind': '陈默见草已入大筐无从复称，强压心堵改问交期',
                'observable_craft': '写罗槐指甲刮过未干墨迹与秤盘碎叶特写',
                'weight_and_pacing': '中重拍350字，短句收紧压迫感',
            },
            {
                'beat': '畦边发现双白痕停手',
                'causal_trigger_and_mind': '先疑石碴擦痕再核整排高度，从认栽转向起疑追查',
                'observable_craft': '指腹停在塌泥草根，对照桩上单痕浇水牌后虚掩松土',
                'weight_and_pacing': '核心重拍450字，慢镜放细微观察',
            },
        ],
        'chapter_close_landing': '蹲在旧槽缺口旁留可检验水痕悬问',
    }
    ch1_prose = (
        '秤杆还在晃，罗槐拇指一刮便将一斤七两抹成两斤。陈默看了一眼混进大筐的青露草，只低声问明交期。'
        '回畦本欲起苗保手，指尖却停在塌泥露出的两道齐平白痕上——浇水牌明明只刻了一道，他捻回松土，决定先查旧槽。'
    )

    if legacy:
        # A stored pre-migration 1A selects this route, covered separately by freeze_legacy_design.
        monkeypatch.setattr('nw.story_order.starts_with_world', lambda journal: False)
        sub4b_synopsis.pop('chapter_script')
        replies = [DIRECTION, sub1a_contract, sub1b_outline, sub2a_world, sub2b_cast, sub2c_relations,
                   sub3a_vol_story, sub3b_vol_pacing, sub4a_director, sub4b_synopsis,
                   sub5a_plan, ch1_prose, REVIEW, {'operations': []}, {'findings': []}]
    else:
        from cast_design_fixture import enrich_cast, split_cast
        sub2a_world.update(world_outline='青岚药园按畦收药，水路共用导致各畦互相影响。', world_secrets=[])
        sub2a_world['world_cards'][0]['text'] = '欠收要先分清灌水责任。'
        sub1b_outline['protagonist_events'] = [dict(
            event_id='M-001', time_id='T-01', stage='欠收', goal='保住双手', action='要求复核收药余数',
            effect='免赔', encounter_ids=['X-01'])]
        actors = []
        for index, actor in enumerate(sub2b_cast['character_cards']):
            sub1b_outline['core_cast'][index]['encounter_ids'] = ['X-01']
            turn = sub1b_outline['core_cast'][index]['story_function']
            experience = dict(objective=actor['want'], story=turn, outlook='留在青岚药园', personal_events=[],
                              encounters=[dict(event_id='X-01', stage='欠收', basis='药园收药', action=turn,
                                               effect='复核欠收')])
            actors.append(enrich_cast(dict(actor, character_tier='core' if index else 'protagonist',
                                          story_function=turn, character_outline=experience)))
        crossing = dict(event_id='X-01', title='验水免赔', participants=[
            dict(cast_id='char_1', mode='在场', action='复查水痕'),
            dict(cast_id='char_2', mode='在场', action='改报欠数', basis='负责药园收药')])
        solo = dict(event_id='P-char_1-01', title='试种废畦', participants=[
            dict(cast_id='char_1', mode='在场', action='改种废畦')])
        actors[0]['character_outline']['personal_events'].append(
            dict(event_id='P-char_1-01', stage='试种', action='改种废畦', effect='考入外门'))
        for stage, event in zip(sub3a_vol_story['volume_stages'], [crossing, solo]):
            stage['cast_events'] = [event]
        for i, (split, chapter) in enumerate(zip(sub3a_vol_story['chapter_splits'],sub3b_vol_pacing['detailed_chapters'])):
            split['event_ids'] = ['X-01']
            chapter['cast_events'] = [crossing if i == 0 else dict(crossing, participants=crossing['participants'][:1])]
        for row in sub2c_relations['character_relations']:
            row['asymmetric_relations'][0]['initial_status'] = '药园管事与辖下杂役'
        initial, ties, changes = split_cast(actors, sub2c_relations['character_relations'])
        for row in changes['character_outline_updates']:
            if len(row['arc_milestones']) == 1:
                row['arc_milestones'].append(dict(stage='考入外门', trigger='药田试种', status='planned'))
        replies = [
            DIRECTION,
            sub1a_contract, sub2a_world, initial, ties, sub1b_outline, changes,
            sub3a_vol_story, sub3b_vol_pacing,
            sub4a_director, sub4b_synopsis,
            ch1_prose,
            REVIEW, {'operations': []}, {'findings': []},
        ]
    model = RecordingModel(replies)
    book = DesktopBook(tmp_path / 'substeps_e2e', model)

    def substep_runtime():
        cfg = desktop_config(book.studio.workspace)
        object.__setattr__(cfg, 'natural_briefing', True)
        object.__setattr__(cfg, 'substeps_mode', 'on')
        return cfg, model

    book.app = ProductionService(book.studio, book.library, test_mode=True, runtime_factory=substep_runtime)
    res = book.start(genre_ids=['GENRE_XIANXIA'], length_mode='tiered', target_words=300000)
    assert res['status'] == 'WAITING' and res['job']['step'] == FINAL_GATE, res
    assert not model.replies, f'Unused replies remaining: {len(model.replies)}'
    assert len(model.calls) == 15
    from nw.materials.phase_routes import NON_PROSE_BOUNDARY, NON_PROSE_ONLY
    for index, request in enumerate(model.calls):
        instructions = request[0]['content']
        assert instructions.count(NON_PROSE_ONLY) == (0 if index == 11 else 1), index
        if index < (2 if legacy else 5):
            assert NON_PROSE_BOUNDARY not in instructions and '事情实际如何发生' not in instructions
        elif index < 11:
            assert NON_PROSE_BOUNDARY in instructions
    offset = 0 if legacy else 1
    assert '事情实际如何发生' in model.calls[7+offset][0]['content']
    assert '从哪个动作或发现进入' not in model.calls[9+offset][0]['content']
    call_1b = model.calls[2 if legacy else 5][-1]['content']
    call_2b = model.calls[4-offset][-1]['content']
    call_2c = model.calls[5-offset][-1]['content']
    call_3b = model.calls[7+offset][-1]['content']
    call_4b = model.calls[9+offset][-1]['content']
    call_5b_sys = model.calls[11][0]['content']
    call_5b_usr = model.calls[11][-1]['content']

    assert all(sub1a_contract[key] in call_1b for key in ('contract_summary', 'core_mystery_and_symbol', 'core_selling_point'))
    assert sub1b_outline['volume_roadmap'][0]['story'] in model.calls[6+offset][-1]['content']
    assert sub1b_outline['volume_roadmap'][1]['story'] not in model.calls[6+offset][-1]['content']
    assert sub3a_vol_story['chapter_splits'][0]['mission'] in call_3b
    assert sub3b_vol_pacing['detailed_chapters'][0]['event_progression'] in call_4b
    assert '青岚收药与验水规矩' in call_2b and '陈默' in call_2c and '罗槐' in call_2c
    if legacy:
        assert '子步骤 2A 已定稿世界规则卡' in call_2b and '子步骤 2A/2B 已定稿世界规则与人物名单' in call_2c
    else:
        assert '已定世界卡' in call_2b and '已定人物卡' in call_2c
        assert '青岚收药与验水规矩' in call_1b and '三年来见惯其顺手抹零' in call_1b
        assert 'M-001' in model.calls[6][-1]['content']
    assert '子步骤 3A 已定稿' in call_3b and '第一卷·欠收的人' in call_3b
    assert '4B 依据已确认的本章详纲确定事件结果与人物关系' in call_4b
    assert '先亮秤盘改账压力' in call_4b
    if legacy:
        assert '设计转译原则' in model.calls[10][0]['content']
        assert '子步骤 5A 事件节奏、过程精缩与转场调度单' in call_5b_usr
        assert '指腹停在塌泥草根' in call_5b_usr
        assert '本章故事梗概' in call_5b_usr and '陈默权衡拖延换草的代价' in call_5b_usr
    else:
        assert '陈默发现双白痕和浇水记录不符' in call_5b_usr
        assert 'opening_design' not in call_5b_usr
    for rule_anchor in (
        '小说叙事软性心法',
        '活在人物里面去经历',
        '真实画面感与生活前置',
        '多镜头配合',
        '让详略跟着人物此刻在意的事走',
        '普通过场可以直接从新地点写起',
    ):
        assert rule_anchor in PRE_WRITE_CRAFT_GUIDE
        if legacy:
            assert rule_anchor in call_5b_sys
    if not legacy:
        assert '把这次交来的分场写成小说' in call_5b_sys and '独自试错' in call_5b_sys

    # Verify merged cards & durable journal checkpoints in SQLite!
    with book.open() as store:
        head = current_head(store, 'main')
        snap = revision_state(store, head)
        by_id = {r['card_id']: read_card(store, CardRef(r['card_id'], r['version'])) for r in snap['settings']}
        # 2B + 2C merged asymmetric_relations cleanly onto 陈默 & 罗槐!
        assert by_id['char_1']['body']['name'] == '陈默'
        assert by_id['char_1']['body']['asymmetric_relations'][0]['target_name'] == '罗槐'
        assert by_id['char_2']['body']['asymmetric_relations'][0]['target_name'] == '陈默'
        # 3A + 3B merged volume story + roadmap + pacing_table!
        vol = next(c for c in by_id.values() if c['kind'] == 'volume')
        assert len(vol['body']['chapter_roadmap']) == 3
        assert len(vol['body']['pacing_table']) == 1
        # 4A + 4B materialized single scene with full chapter_synopsis intact!
        sc_card = next(c for c in by_id.values() if c['kind'] == 'scene')
        assert len(sc_card['body'].get('chapter_synopsis') or '') >= 150
        # All sub-step journal checkpoints persisted as DONE!
        done_steps = {
            r[0] for r in store.connection.execute(
                "SELECT step_key FROM novel_steps WHERE status='DONE'"
            ).fetchall()
        }
        for expected_cp in (
            'sixstep:book_outline:sub1_contract',
            *(('sixstep:story_cards:sub1_world', 'sixstep:story_cards:sub2_cast') if legacy else
              ('sixstep:book_outline:opening_world', 'sixstep:book_outline:opening_cast',
               'sixstep:book_outline:opening_relations', 'sixstep:story_cards:development')),
            'sixstep:book_outline',
            'sixstep:volume_outline:1:sub1_story',
            'sixstep:chapter_card:1:sub1_director',
        ):
            assert expected_cp in done_steps, f'Missing checkpoint {expected_cp} in {sorted(done_steps)}'
        assert any(s.endswith(':translate_plan') for s in done_steps) == legacy, sorted(done_steps)


def test_compact_delta_context_prevents_window_overflow_and_strips_spoilers() -> None:
    """Production state_extract/fact_review compaction must strip combo_profile,
    future volume chapter_roadmap, past chapters/scenes, and off-screen char bloat
    while preserving every entity_id, active fact, on-screen char state, and world rule.
    """
    from nw.call_budget import message_size
    from nw.story_extract import _compact_delta_context
    from nw.task_models import canonical

    big_context = {
        'draft_id': 'd1',
        'draft_sha256': 'abc',
        'facts': [{'entity_id': 'char_1', 'predicate': 'mood', 'value': '紧张'}],
        'project_card_reference': {
            'instruction': '参考项目卡',
            'card': {
                'project_id': 'p1',
                'title': '测试修仙',
                'author_idea': '四灵根杂役求生',
                'genres': [{'id': 'GENRE_XIANXIA', 'name': '仙侠', 'examples': ['超长示例' * 500]}],
                'combo_profile': {'stats': '统计表' * 6000},
                'combo_playbook': {'rules': '写法包' * 500},
            },
        },
        'settings': [
            {'card_id': 'book_outline', 'kind': 'plot', 'version': 1,
             'body': {'core_selling_point': '稳健求生', 'text': '超长书纲' * 1000}},
            {'card_id': 'world_1', 'kind': 'world', 'version': 1,
             'body': {'title': '逐畦交割', 'rule': '欠药三日补齐否则抵役'}},
            {'card_id': 'char_1', 'kind': 'character', 'version': 1,
             'body': {
                 'name': '陈默', 'role': '杂役', 'situation': '刚按认赔状', 'current_mood': '发紧',
                 'arc_milestones': [{'stage': '后期筑基剧透', 'status': 'planned'}],
                 'asymmetric_relations': [
                     {'target_id': 'char_2', 'target_name': '罗秉川', 'trust': '低',
                      'surface_attitude': '克制', 'true_attitude': '防备',
                      'knows_about_target': '知道他掌秤', 'shared_history': '超长历史' * 300},
                     {'target_id': 'char_6', 'target_name': '魏崇岳', 'trust': '未知',
                      'shared_history': '长老背景' * 300},
                 ],
             }},
            {'card_id': 'char_2', 'kind': 'character', 'version': 1,
             'body': {'name': '罗秉川', 'role': '执事', 'situation': '掌药园验收'}},
            {'card_id': 'char_6', 'kind': 'character', 'version': 1,
             'body': {'name': '魏崇岳', 'role': '长老', 'situation': '掌总阵', 'backstory': '超长传记' * 500}},
            {'card_id': 'volume_1', 'kind': 'volume', 'version': 1,
             'body': {
                 'title': '第一卷', 'goal': '拿到外门木牌',
                 'chapter_roadmap': [f'第{i}章：未来剧透' * 50 for i in range(1, 46)],
             }},
            {'card_id': 'chapter_1', 'kind': 'chapter', 'version': 1,
             'body': {'title': '第1章 认赔', 'pov': 'char_1', 'characters': ['char_1', 'char_2'], 'goal': '按手印'}},
            {'card_id': 'chapter_2', 'kind': 'chapter', 'version': 1,
             'body': {'title': '第2章 起药', 'pov': 'char_1', 'characters': ['char_1'], 'goal': '起三篓药'}},
            {'card_id': 'scene_ch1_1', 'kind': 'scene', 'version': 1,
             'body': {'title': '认赔', 'pov': 'char_1', 'characters': ['char_1', 'char_2'], 'goal': '核空押'}},
            {'card_id': 'scene_ch2_1', 'kind': 'scene', 'version': 1,
             'body': {'title': '起药', 'pov': 'char_1', 'characters': ['char_1'], 'goal': '去西畦'}},
        ],
    }

    raw_chars, raw_bytes = message_size([{'role': 'user', 'content': canonical(big_context)}])
    compacted = _compact_delta_context(
        big_context,
        draft_text='陈默隔案站着，听罗秉川报出欠药二十四斤。',
        chapter_index=1,
        chapter_title='第1章 认赔',
        scene_card_id='scene_ch1_1',
    )
    cmp_chars, cmp_bytes = message_size([{'role': 'user', 'content': canonical(compacted)}])
    assert raw_bytes > 100000
    assert cmp_bytes < 15000, f'Expected compact payload < 15k bytes, got {cmp_bytes}'
    assert cmp_chars < raw_chars // 5

    # Stripped non-factual bulk & spoilers
    pcr_card = compacted['project_card_reference']['card']
    assert 'combo_profile' not in pcr_card
    assert 'combo_playbook' not in pcr_card
    assert pcr_card['genres'] == [{'id': 'GENRE_XIANXIA', 'name': '仙侠'}]

    by_id = {s['card_id']: s for s in compacted['settings']}
    assert 'chapter_1' in by_id and 'chapter_2' not in by_id
    assert 'scene_ch1_1' in by_id and 'scene_ch2_1' not in by_id
    assert 'chapter_roadmap' not in by_id['volume_1']['body']
    assert 'arc_milestones' not in by_id['char_1']['body']
    assert 'backstory' not in by_id['char_6']['body']
    # Preserved on-screen state, off-screen entity stub, world rule, and facts
    assert compacted['facts'] == big_context['facts']
    assert by_id['world_1']['body']['title'] == '逐畦交割'
    assert by_id['char_1']['body']['current_mood'] == '发紧'
    assert by_id['char_1']['body']['asymmetric_relations'][0]['target_id'] == 'char_2'
    assert by_id['char_1']['body']['asymmetric_relations'][0]['knows_about_target'] == '知道他掌秤'
    assert by_id['char_6']['body']['name'] == '魏崇岳'


def test_hard_writing_rules_pov_camera_compression_and_gate_fixes() -> None:
    """Verify the user-driven hard writing rule overhaul:
    1. narrative_person resolution & persistence across chapter/scene cards + 5B briefing rendering.
    2. tiered target_words_hint default + 4B override.
    3. Multi-bucket writer_kb.pre_draft_reference_pack() hits distance/camera/dialogue craft in 05_写正文/.
    4. pre_review_gate no longer instructs stuffing explanation words, and flags explanation clutter & transit bloat.
    5. 5A director plan carries narrative_person_and_lens, hard_cut_transitions, compression_and_bans.
    """
    from pathlib import Path
    from nw.cards import _body
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.pre_review_gate import run_pre_review_gate
    from nw.substep_pipeline import format_translation_plan_for_writer, parse_sub5a_translation_plan
    from nw.workflow_v2 import _resolve_narrative_person, _target_words_hint
    from nw.writer_kb import pre_draft_reference_pack
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, PRE_WRITE_CRAFT_GUIDE

    # 1. Soft writing principles present in PRE_WRITE_CRAFT_GUIDE & ANTI_AI_REVIEW_GUIDE
    for must_have in (
        '活在人物里面去经历', '读者已从行动领会他的意思，便接下件事',
        '真实画面感与生活前置', '多镜头配合', '让详略跟着人物此刻在意的事走',
        '人物的行动和回应可以写在同一段', '更换说话人时另起一段',
    ):
        assert must_have in PRE_WRITE_CRAFT_GUIDE
    assert '视角人物合法感知范围内呈现信息' in ANTI_AI_REVIEW_GUIDE
    assert '核心对手立得住、过场角色利落不抢戏' in ANTI_AI_REVIEW_GUIDE
    assert '相邻几段是否原地重复' in ANTI_AI_REVIEW_GUIDE
    assert '硬戏压成了走马灯梗概' in ANTI_AI_REVIEW_GUIDE

    # 2. narrative_person normalization + chapter/scene card schema + briefing rendering
    assert _resolve_narrative_person({'narrative_person': '第一人称'}, {}) == 'first'
    assert _resolve_narrative_person({}, {'narration_ids': ['narration.block.58.第一人称']}) == 'first'
    assert _resolve_narrative_person({'narrative_person': 'third_limited'}, {}) == 'third_limited'
    ch_card = _body('chapter', {'title': '第1章', 'goal': '破局', 'consequence': '当场拿回筹码', 'narrative_person': 'first', 'visibility': 'public'})
    assert ch_card['narrative_person'] == 'first'
    sc_card = _body('scene', {'title': '第1章', 'goal': '破局', 'pov': 'char_1', 'narrative_person': 'first', 'visibility': 'public'})
    assert sc_card['narrative_person'] == 'first'

    briefing = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'card:char_1', 'text': json.dumps({'name': '陈砚', 'role': '杂役'}, ensure_ascii=False)},
            {'source': 'scene:scene_ch1_1', 'text': json.dumps({
                'title': '第1章 死芝反咬',
                'pov': 'char_1',
                'narrative_person': 'first',
                'plot_beats': ['事件1：周焕摔死芝栽赃 → 我借搓霜当众揭穿 → 反咬拿证'],
                'target_words_hint': '约 2200–2800 字',
            }, ensure_ascii=False)},
        ],
    })
    assert '第一人称「我」亲历' in briefing and '不切入他人内心' in briefing
    assert '周焕摔死芝栽赃' in briefing and '我借搓霜当众揭穿' in briefing and '反咬拿证' in briefing

    # 3. The tier's manuscript limits apply even if 4B supplied a different estimate.
    assert '2,000–2,500' in _target_words_hint({'length_mode': 'tiered'})
    assert '2,000–2,500' in _target_words_hint({'length_mode': 'tiered'}, parsed_hint='约 3500 字')
    assert _target_words_hint({}, parsed_hint='约 2400 字') == '约 2400 字'

    # 4. pre_review_gate fixes: no longer tells writer to add 因为/所以/省得/免得; catches explanation clutter & transit bloat
    expl_bloat = (
        '我盯着桌上的死芝，心里立刻明白周焕之所以选在今天发难，是因为月底交割册子还没封口，所以他才敢动这手脚。'
        '怪不得他昨天故意把我调去北角，原来如此，这分明是早就串通好赵管事，省得我提前查出药泥里的毒霜，免得耽误他吞灵石。'
        '也就是说，他现在手里根本没有真账本，说白了就是想靠吓唬人逼我签字，换句话说只要我不认，他就得自己露馅。'
        '正因如此，我压根不用急着跟他吵，由此可见他比我还心虚，难怪他手一直按在账册上不肯松开，想必是怕我翻到第三页。'
    ) * 2
    expl_res = run_pre_review_gate(None, 'expl-test', expl_bloat)
    expl_codes = [i['code'] for i in expl_res['issues']]
    assert 'PRE_OVER_EXPLANATION_CLUTTER' in expl_codes

    transit_bloat = (
        '我收好木牌转身走出库房大门，沿着青石坡路慢慢往北边走去，脚底踩得碎石沙沙作响，风吹得衣角直晃，四周药畦静悄悄的。\n'
        '顺着药田泥路拐过两道弯，我又迈步走向西头的杂役棚，一路走到竹篱笆前才停住脚步喘了口气，回头望了一眼远处亮着灯火的执事堂。\n'
        '跟赵老瘸说完两句话，我转身走出院子，沿着小路一步步走回自己的草屋，推门进去坐在床边发呆了半柱香，听着窗外虫鸣一点点安静下来。\n'
        '等天彻底擦黑，我又起身推门走出草屋，顺着后山土坡往回走了一小段，穿过竹林小径绕到暗沟旁边蹲了下来，仔细打量四周动静。\n'
        '拿完东西我不敢耽搁，再次转身走出暗沟，沿着渠边石阶一路走到西角门，慢慢往回走才总算回到棚屋门口停住喘气。\n'
        '歇了一刻钟我重新整理包袱，推门走出院门沿着石板巷继续往南走，顺着长长的回廊拐进外门账房外头的青砖空地。\n'
        '交完木牌我不敢停留，又迈步走向山腰水渠，沿着湿漉漉的土埂一路走到旧库房后墙根下站稳脚跟，听着水声喘了半晌。\n'
        '最后我绕开巡夜灯笼，再次顺着外墙石阶慢慢往回走，一路走到东角小院门口才松开衣袖推门进去歇气。\n'
    )
    transit_res = run_pre_review_gate(None, 'transit-test', transit_bloat)
    transit_codes = [i['code'] for i in transit_res['issues']]
    assert 'PRE_TRANSIT_FILLER_RISK' in transit_codes

    dry_ai = (
        '林尘站在青石广场中央，目光平静地注视着前方那座高达十丈的测灵碑，周围数百名外门弟子屏息凝神地等待着最终测试结果的公布。'
        '执事长老缓缓走到高台边缘，手持青铜法印轻点虚空，测灵碑表面立刻浮现出三道清晰的淡蓝色光纹，沿着碑身古老的符文沟槽向上蔓延。'
        '高台下方的看客们彼此交换着意味深长的眼神，青云宗内门长老坐在红木太师椅上微微颔首，手指轻轻敲击着光滑的扶手表面。'
        '演武场四周旌旗猎猎作响，微风卷起地面残留的些许浮尘，在午后略显刺眼的阳光下缓缓飘散开来，映照着众人神色各异的脸庞。'
        '三名负责记录成绩的杂役弟子低头翻开厚重的玄铁名册，提笔蘸满特制朱砂墨汁，工整地将这一轮考核的灵力数值登记在册页之中。'
        '广场北侧的钟楼适时传来一声沉闷悠长的铜钟回响，宣告着上半场外门小比正式告一段落，晋级名单将在半个时辰之后张贴在功德殿外墙。'
        '林尘收回停留在石碑表面的视线，转身沿着青石铺就的宽阔石阶缓缓走下高台，准备前往西侧偏殿领取今日份的下品灵石与聚气丹。'
    )
    dry_res = run_pre_review_gate(None, 'dry-hint-check', dry_ai)
    dry_issues = [i for i in dry_res['issues'] if i['code'] == 'PRE_DRY_NARRATION']
    assert dry_issues
    assert '切勿靠硬塞“因为/所以/省得/免得”' in dry_issues[0]['fix_hint']

    # 5. 5A director plan new fields survive parse + format
    plan = parse_sub5a_translation_plan(json.dumps({
        'narrative_person_and_lens': '第一人称「我」零距离代入，全程主观视线，禁旁观解说',
        'scene_focus': '三件事紧扣反咬周焕并借雾坑巡夜心腹',
        'hard_cut_transitions': '事件1结束直接硬切杂役棚，整段删掉下坡回屋和赶路',
        'compression_and_bans': '搓霜、取雾只留开头/转折/结尾处理，禁报时辰天气与解释词',
        'info_layer_plan': '表层交锋40%，中层对白动作暗示30%，深层留白30%',
        'beat_translations': [
            {
                'beat': '周焕摔死芝栽赃→我当场搓霜逼他露马脚→反手拍走底单',
                'causal_trigger_and_mind': '烂芝砸在脚背，我一眼认出根部毒霜，趁势顶回去',
                'observable_craft': '主观特写黑霜沾袖；对白带刺不解释',
                'weight_and_pacing': '40%，开篇直接冲突',
            },
        ],
        'chapter_close_landing': '我揣着毒雾与底单反客为主，天亮账房见',
    }, ensure_ascii=False))
    assert plan is not None
    rendered_5a = format_translation_plan_for_writer(plan)
    assert '视角代入与亲历感' in rendered_5a
    assert '场景衔接与自然转场' in rendered_5a
    assert '废片裁剪提醒' in rendered_5a

    # 6. Real workspace 05_写正文/ multi-bucket craft pack hits distance/camera/dialogue materials
    real_ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    if (real_ws / 'materials_by_step' / '05_写正文').is_dir():
        pack = pre_draft_reference_pack(
            real_ws,
            {'title': '死芝反咬', 'conflict': '周焕栽赃死芝', 'plot_beats': ['搓霜揭穿', '暗沟反杀']},
            limit=4,
            test_mode=False,
        )
        assert len(pack) == 4
        files_hit = ' | '.join(str(it.get('source_file') or '') for it in pack)
        assert '句式节奏与叙述距离' in files_hit
        assert '感官与环境细节' in files_hit
        assert '对白与潜台词' in files_hit


def test_event_closures_sub_arcs_and_noise_pruning_plumbing() -> None:
    """Verify full plumbing for character event closures (cause -> clash/emotion -> ending action & thought hook),
    multi-track main + protagonist-benefit sub-arcs (with mainline return), and non-essential noise pruning.
    """
    from nw.cards import _body
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.stage_briefings import _render_book_outline_prose, compile_plan_briefing
    from nw.plot_pacing_specs import compute_scale_profile
    from nw.scene_messages import REVIEW_PROMPT
    from nw.substep_pipeline import format_translation_plan_for_writer, parse_sub5a_translation_plan
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, PRE_WRITE_CRAFT_GUIDE

    # 1. Core soft craft & review prompts enforce lived-in experience, scene presence, grounded cast & waste trimming
    for tok in (
        '活在人物里面去经历', '读者已从行动领会他的意思，便接下件事', '真实画面感与生活前置', '两三笔点活',
        '对话带立场与礼数', '多镜头配合', '让详略跟着人物此刻在意的事走', '环境与关键物件顺着人物动作', '更换说话人时另起一段',
    ):
        assert tok in PRE_WRITE_CRAFT_GUIDE
    assert '相邻几段是否原地重复' in ANTI_AI_REVIEW_GUIDE and '保留原段承担的剧情作用' in ANTI_AI_REVIEW_GUIDE
    assert '主角推进线和亲身经历感' in REVIEW_PROMPT and '旁人替主角完成了原定属于他的判断' in REVIEW_PROMPT and 'chapter_payoff' in REVIEW_PROMPT

    scale_30w = compute_scale_profile(300_000)
    assert '同一章交会' in scale_30w['stage_escalation_rule']
    assert '双轨推进' not in scale_30w['stage_escalation_rule']
    assert '2–4 条' not in compute_scale_profile(500_000)['stage_escalation_rule']

    # 1b. Machine gate catches excessive non-plot micro-actions, intensifier stacking, and bloated dialogue lead-ins
    from nw.pre_review_gate import run_pre_review_gate
    filler_action_prose = (
        '周焕抖了抖青缎袖口，下巴抬得老高，眼珠子在桌上滚了两圈，喉结一滚又皱了皱眉。\n'
        '他抬起浑浊眼皮瞄了一眼，缩回脖子叹了口气，手指叩在桌边，嘴里哼了一声便点点头。\n'
        '孙二在门口扬了扬下巴，搓了搓手又摇摇头，直起身居高临下盯了半天，脸颊抽动两下。\n'
        '陈默深吸一口气，指节捏得咯吱作响，晃了晃手里的木牌，转身拂案而起，甩着衣袖走了出去。\n'
        '屋里几个人互相看了看，又纷纷皱了皱眉，深吸一口气点点头，搓了搓手各自缩回脖子不敢作声。\n'
        '过了一会儿周焕又抖了抖衣袖，喉结重重一滚，叹了口气摇摇头，下巴抬得老高盯着门外发呆。\n'
        '外面风吹过树梢，孙二晃了晃脑袋又扬了扬下巴，指节捏得咯吱响，居高临下盯完院子才点点头。\n'
        '账房门口的小厮见状缩回脖子，抬起昏沉眼皮扫过空地，搓了搓手摇摇头，又皱了皱眉叹了口气。\n'
        '棚里的杂役们同样深吸一口气，喉结一滚不敢吱声，只见执事甩着长袖拂案而起，手指叩在木栏边冷哼一声。\n'
        '远处钟声落下，周焕再次抖了抖青缎袖口，眼珠子左右滚了两圈，直起身居高临下盯了门廊片刻才摇摇头。\n'
    )
    act_res = run_pre_review_gate(None, 'micro-action-bloat', filler_action_prose)
    assert 'PRE_NON_PLOT_MICRO_ACTION_BLOAT' in [i['code'] for i in act_res['issues']]

    intens_prose = (
        '他狠狠拍案而起，恼羞成怒地死死盯住我，脸涨成猪肝色，狂躁的灵压轰然砸下来，硬生生逼退众人。\n'
        '对方恶毒地骤然出手，凶狠一脚猛地踹过来，刺骨的寒风彻底灌进屋子，生生撕裂了衣襟。\n'
        '他气急败坏地狰狞狂笑，狠狠甩出令牌，猛地扑向前方，硬生生把桌案震得骤然开裂，杀意滔天。\n'
        '周围人彻底吓傻，他死死扣住剑柄，凶狠眼神再次骤然一凝，狂躁气息轰然炸开，狠狠压向院门。\n'
        '黑雾猛地翻涌，刺骨腥气生生灌入喉咙，他恶毒咒骂着气急败坏地再次扑来，彻底撕破脸皮。\n'
    ) * 2
    intens_res = run_pre_review_gate(None, 'intensifier-bloat', intens_prose)
    assert 'PRE_ADJECTIVE_INTENSIFIER_STACK' in [i['code'] for i in intens_res['issues']]

    tag_bloat_prose = (
        '周焕把手里那本蓝色封皮的交割账册重重按在桌上，同时偏过头用眼角余光扫了一圈门口的杂役，故意压低嗓音带着威胁说道：“画押吧。”\n'
        '陈默没有立刻回答，而是慢吞吞地把脚边那株发黑的灵芝捡起来凑近闻了闻，又看了看案角墨迹未干的认赔状，冷笑着开口：“凭什么？”\n'
        '孙二靠在棚门口的木柱子旁边抱着胳膊嗤笑两声，顺手把腰间那把短柴刀抽出来半寸晃了晃，满脸不屑地接过话头帮腔道：“你认了吧。”\n'
        '赵老瘸坐在破草席上把刚递过来的半块灵石翻来覆去摸了两遍，眼珠子转了半晌才装出一副糊涂模样，慢悠悠地把灵石推回来说道：“我不知道。”\n'
        '陈默蹲在草席对面一动不动盯着老家伙脸上细微的神情变化，随后慢条斯理地从怀里抽出半截带着红字的底单摊开在地上，淡淡问道：“真不知道？”\n'
        '赵老瘸一看见底单上那几笔鲜红的涂改痕迹，整个人愣在原地喘了两口粗气，犹豫片刻终于压低声音往前面凑了半尺说道：“行，我告诉你。”\n'
        '周焕听见棚外传来脚步声连忙把桌上的账册合起来塞回袖里，又抬眼冷冷扫过门口站着的杂役，故作镇定地清了清嗓子喝道：“都散了吧。”\n'
    )
    tag_res = run_pre_review_gate(None, 'dialogue-tag-bloat', tag_bloat_prose)
    assert 'PRE_DIALOGUE_TAG_BLOAT' in [i['code'] for i in tag_res['issues']]

    expr_tag_prose = (
        '周焕把账本合上，语气平缓，像长辈劝人一样说：“月底人手紧，你先签了吧，回头给你记着。”\n'
        '我把黑芝往桌上一放，他脸上的笑意收住了，脸色一沉说道：“你这是怀疑执事堂做假账？”\n'
        '老赵坐在门坎边听完，声音压得很低，语气放软地说：“这事我真沾不得，你去别处问问吧。”\n'
        '孙二被我按在泥水里，喘着粗气，嘴还硬：“你敢动我一根指头，明早周管事剥了你的皮！”\n'
        '周焕又把木牌按回案角，语气温和地道：“大家都在药园共事，何必闹到账房让人看笑话？”\n'
        '旁边看秤的小厮见状不敢出声，低着头往墙根退了一步，棚外风把帘子吹得啪啪直响，众人都在等这单账怎么收尾。\n'
        '我盯着桌上的朱砂改字没再多废话，把底单塞回贴身衣袋里，转身盯着账房门口亮起来的灯笼，心里把明早对质的每一步都顺了一遍。\n'
        '夜里水渠边风潮，青苔滑脚，手里的泥罐凉得透骨，只要把今夜这批黑雾的原样装满带回执事堂，谁也别想再往我头上扣烂芝的锅。\n'
        '棚子外头的更鼓敲过两下，药畦边上的铁闸门在夜风里吱呀轻响，我拎稳泥罐顺着渠沿蹲下来，静静等着水口那头亮起灯笼。\n'
    )
    expr_res = run_pre_review_gate(None, 'expr-tag-bloat', expr_tag_prose)
    assert 'PRE_DIALOGUE_EXPRESSION_TAG_BLOAT' in [i['code'] for i in expr_res['issues']]

    flashback_prose = (
        '周焕把三株发黑的灵芝倒在桌上，前两个月他刚扣了我两成月例，今天又想故技重施把我往死里逼，这笔旧账我一直记在心里。\n'
        '我伸手去翻册子，其实今早交药的时候我早留了个心眼，趁着屋里人多特意把页码记在了心里，就防着他月底翻脸不认人。\n'
        '转到水闸棚找老赵，三年前他断腿躺在地上求他赊一贴膏药，结果被周焕一脚踹出门外，这股恨老赵憋到今天都没咽下去。\n'
        '暗沟里撞见孙二，我看向地上的柴刀。宗门禁私杀同门，为了他搭上自己不值当；放他走今晚又要坏事，我知道他在怕什么。\n'
        '屋子外面传来更夫敲梆子的声音，我正想着接下来怎么办，忽然想起前两天去外门采买时掌柜提过的那句话，一切这才串联起来。\n'
        '同住药园三年，平时见面他总爱端着架子数落人，如今落到我手里反倒一句软话都不肯说，我也懒得再跟他绕弯子，只等天亮算账。\n'
        '水渠底下的积水慢慢退下去，砖缝里还沾着一层发暗的灰泥，我把绳头重新勒紧一圈，确认他挣脱不开，这才起身拍掉裤腿上的泥点。\n'
        '天边透出一点发白的亮光，我将沾满湿泥的木印与半张收条仔细收进衣袋，转身顺着青苔石阶往东角账房方向快步走去。\n'
    )
    fb_res = run_pre_review_gate(None, 'flashback-pre-explain', flashback_prose)
    assert 'PRE_SUDDEN_MEMORY_EXPLAIN' in [i['code'] for i in fb_res['issues']]

    unclosed_prose = (
        '我把竹篓放上木台，里面的三株青灵芝还带着潮湿新泥，旁边排着队的杂役都在等着过秤记账领月例灵石。\n'
        '周焕拎走竹篓转到木架后头过了一遍秤，很快又端出来两株发黑干瘪的烂芝，把一张扣三个月配额的认赔状推到我面前。\n'
        '我捏起一株黑芝翻看根部，黑霜黏在指腹上擦不掉，直接摊出复写底单给棚里众人看清刚改过的朱砂字迹。\n'
        '他转头对孙二说：“天擦黑就把药园东门锁死，过了戌时不许任何人进出药园。”\n'
        '我把底单折好揣进怀里：“明早辰时见。”\n'
        '说完我离开交割棚。\n'
        '……\n'
        '到了西水闸棚，赵叔正蹲在案板边上油，我放下半块灵石跟他商量借水闸钥匙进后山暗沟接毒雾。\n'
        '……\n'
        '到了药草房，我又顺手拿了一个粗陶罐和一包干草，准备去后山排毒口接雾。\n'
        '……\n'
        '到了后山暗沟，砖缝里正冒着黑雾，我蹲下来刚把陶罐凑过去，沟口就亮起了一道昏黄的灯笼光。\n'
        '沟里的积水顺着青苔砖壁往下淌，黑雾沉甸甸往陶罐里灌，远处踩水的声响正一步步朝排毒口靠过来，空气里全是铁锈腥味。\n'
        '我拎稳陶罐往砖壁阴影里贴紧了半步，看着那道昏黄的灯笼光越来越近，手里已经把石台角那只粗泥坛的位置盯实了。\n'
    )
    uc_res = run_pre_review_gate(None, 'unclosed-and-choppy', unclosed_prose)
    uc_codes = [i['code'] for i in uc_res['issues']]
    assert 'PRE_UNCLOSED_ORDER_OR_CUT' in uc_codes
    assert 'PRE_FRAGMENTED_TASK_CHOP' in uc_codes

    proc_q_prose = (
        '周焕提笔蘸墨在账册上写了一行，绕到铜秤盘后头弯下腰，篓底传来一阵枯叶摩擦的沙沙声，紧接着铜秤盘轻磕了一下。\n'
        '到了西水闸棚，赵叔正拿棉布擦铁轴，放下东西后又凑到油灯边照了照底单，还捏起灵芝凑近闻了一下，翻来覆去查看半天才收进袋里。\n'
        '“那水闸钥匙能借吗？”我问。\n'
        '“水闸底下晚上有人守吗？”我问。\n'
        '“孙二带周焕的私印木牌去吗？”我问。\n'
        '屋子里的油灯火苗晃了晃，外面起了一阵潮风，吹得门板吱呀响了两声，案板上的工具摆了一排，铁链搭在木桩旁边一动不动。\n'
        '我在门口站了一会儿，把纸包揣进怀里，又回头看了一眼墙钉上挂着的那串铁钥匙，琢磨着今晚什么时候出发才最稳妥不会碰见巡夜的人。\n'
        '夜里的药园静悄悄的，石阶上落了一层湿露水，远处丹房的烟囱还在往外冒淡青色烟气，风一吹就散进了后山竹林里不见踪影。\n'
        '我把手里装药的布袋重新系紧了两道活扣，又低头确认了一遍腰间挂着的身份木牌没有松动，这才顺着墙根的阴影往西边小门慢慢挪过去。\n'
        '水渠里的水声在夜里格外清晰，石板桥下泛着几层发白的浮沫，巡夜弟子的灯笼刚从东坡转角晃过去，留下一条长长的斜影拖在土路上。\n'
    )
    pq_res = run_pre_review_gate(None, 'proc-and-passive-q', proc_q_prose)
    pq_codes = [i['code'] for i in pq_res['issues']]
    assert 'PRE_USELESS_PROCESS_INSPECTION' in pq_codes
    assert 'PRE_PASSIVE_QUESTION_CHAIN' in pq_codes

    # 2. Plot & Volume cards validate & render sub_arcs cleanly
    sub_arcs = [{
        'id': 'sub_arc_1',
        'title': '赵老瘸旧药方与暗沟眼线线',
        'trigger_and_person': '陈默拿复写底单与半块灵石找赵老瘸换暗沟口风',
        'protagonist_benefit': '换取丑时暗沟破局情报与药园长期暗眼线，撬动反杀周焕筹码',
        'main_line_return': '直接把孙二丑时销赃窗口和周焕私印送回主线账房翻盘局',
        'drift_check': '全程服务掀翻周焕与跨入外门主线，零偏移',
    }]
    plot_card = _body('plot', {
        'title': '青灰灵根求生录',
        'conflict': '底层杂役对抗贪墨执事',
        'consequence': '掀翻药园黑账',
        'sub_arcs': sub_arcs,
        'visibility': 'public',
    })
    assert plot_card['sub_arcs'][0]['title'] == '赵老瘸旧药方与暗沟眼线线'
    rendered_outline = '\n'.join(_render_book_outline_prose(plot_card, focus='volume'))
    assert all(sub_arcs[0][k] in rendered_outline for k in ('id', 'title', 'trigger_and_person', 'protagonist_benefit', 'main_line_return'))

    vol_card = _body('volume', {
        'title': '第一卷·烂芝账',
        'goal': '掀翻周焕进外门',
        'turn': '追出内门柏字暗印',
        'sub_arcs': sub_arcs,
        'visibility': 'public',
    })
    ch_plan_brief = compile_plan_briefing('chapter_card', {
        'chapter_index': 1,
        'volume_outline': vol_card,
        'character_cards': [],
        'world_cards': [],
    })
    assert all(sub_arcs[0][k] in ch_plan_brief for k in ('id', 'title', 'trigger_and_person', 'protagonist_benefit', 'main_line_return')), ch_plan_brief

    # 3. Chapter & Scene cards validate & render event_closures + track_focus + pruned_non_essentials into 5B
    closures = [{
        'event': '交割棚烂芝栽赃反咬',
        'track': '主线',
        'cause': '周焕月底欠内门回扣急需替罪羊；我早防着他扣月例且掌心青灰痕辨出暗沟黑霜',
        'clash_and_emotion': '我冷怒压火搓霜抹脏他青缎袖、反手抽走朱砂改痕底单，当众立下明早账房对质伏笔',
        'ending_action': '我把认赔状拍回他案上、盯他顾忌众目收手后收好底单离开，周焕被逼急转身传唤孙二',
        'ending_thought_hook': '我知道周焕今晚必派人连夜毁掉暗沟原雾，决定抢在他心腹前抄他后路；周焕铁了心今夜做绝',
        'foreshadow_followup': '直接触发事件2买口风与事件3暗沟撞上孙二，同时铺垫明日辰时账房终极对质',
    }]
    ch_card = _body('chapter', {
        'title': '第1章', 'goal': '主支线双推反咬', 'consequence': '三证齐全',
        'narrative_person': 'first',
        'track_focus': '主线(交割棚反咬+暗沟夺印) + 支线(拉拢赵老瘸做眼线，撬动情报利益并反哺主线)',
        'pruned_non_essentials': '砍净药棚木架摆设、无名围观杂役姓名、出棚下坡走路与等天黑过程',
        'event_closures': closures,
        'visibility': 'public',
    })
    sc_card = _body('scene', {
        'title': '第1章', 'goal': '主支线双推反咬', 'pov': 'char_1',
        'narrative_person': 'first',
        'track_focus': ch_card['track_focus'],
        'pruned_non_essentials': ch_card['pruned_non_essentials'],
        'event_closures': closures,
        'visibility': 'public',
    })
    briefing = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'card:char_1', 'text': json.dumps({'name': '陈默', 'role': '杂役'}, ensure_ascii=False)},
            {'source': 'scene:scene_ch1_1', 'text': json.dumps(sc_card, ensure_ascii=False)},
        ],
    })
    assert '本章主线/支线重要节点定位' in briefing
    assert '本场明确砍掉的无关物品/路人NPC/琐事噪音' in briefing
    assert '本章人物事件闭环清单' in briefing
    assert '现场切口与主角当下意图' in briefing
    assert '关键行动与直接结果' in briefing
    assert '转场或收束钩子' in briefing

    # 4. 5A director plan carries cause_and_stance + ending_action_and_thought
    plan_5a = parse_sub5a_translation_plan(json.dumps({
        'narrative_person_and_lens': '第一人称「我」零距离代入',
        'scene_focus': '主线反咬 + 赵老瘸眼线支线',
        'beat_translations': [{
            'beat': '交割棚反咬',
            'cause_and_stance': '周焕缺回扣扣锅，我保灵石反击',
            'causal_trigger_and_mind': '烂芝砸脚背引发冷怒，埋下账房验霜伏笔',
            'observable_craft': '黑霜抹青缎袖特写；砍光无名杂役闲笔',
            'ending_action_and_thought': '甩回认赔状收口，内心算准周焕今夜必灭口毁证作钩子',
            'weight_and_pacing': '35%，紧冲',
        }],
    }, ensure_ascii=False))
    assert plan_5a is not None
    rendered_5a = format_translation_plan_for_writer(plan_5a)
    assert '人物当时的处境：周焕缺回扣扣锅，我保灵石反击' in rendered_5a
    assert '本段收场：甩回认赔状收口，内心算准周焕今夜必灭口毁证作钩子' in rendered_5a



def test_layered_retrieval_role_bound_attitudes_4b_promotion_and_genre_dna() -> None:
    """Verify the 4 architectural upgrades:
    1. Layered retrieval in select_atlas_for_planning / select_attitudes_for_scene / select_expression_craft_for_scene
       never silently returns [] under combo_id while keeping strict cross-genre firewalls.
    2. Character cards carry cognitive_ceiling / operating_code / bound_atlas_id / bound_attitudes,
       chapter/scene cards carry scene_attitude_plan, and 5B renders role-bound 【执行角色：A → B】 blocks.
    3. step_deconstruct_references promotes plot_turn_design / opening_hook / transition_craft / payoff_chain into Step 4B.
    4. combo_playbooks compiles distinct protagonist_craft_dna & cast_charm_dna per genre archetype.
    """
    import sqlite3
    from pathlib import Path
    from nw.cards import _body
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.production_methods.sources import step_deconstruct_references
    from nw.studio.character_atlas import select_atlas_for_planning, select_attitudes_for_scene
    from nw.studio.combo_playbooks import compile_product_dna, format_playbook_for_step, freeze_playbook_snapshot
    from nw.studio.combo_taxonomy import normalize_combo_spec

    # 1. Per-genre protagonist_craft_dna & cast_charm_dna (Han Li vs Sweet Romance vs Mystery)
    fanren_prof = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN', 'TR_SHENGJI']})
    sweet_prof = normalize_combo_spec({'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG']})
    myst_prof = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': [], 'tropes': ['TR_TANAN']})
    fr_dna, _ = compile_product_dna(fanren_prof)
    sw_dna, _ = compile_product_dna(sweet_prof)
    my_dna, _ = compile_product_dna(myst_prof)
    assert '韩立范式' in fr_dna['protagonist_craft_dna'] and '藏锋' in fr_dna['protagonist_craft_dna']
    assert '清醒主体' in sw_dna['protagonist_craft_dna'] and '韩立' not in sw_dna['protagonist_craft_dna']
    assert '有限线索' in my_dna['protagonist_craft_dna']
    snap = freeze_playbook_snapshot({'combo_id': 'cm_test', 'version': 1, 'locked': True, 'product_dna': fr_dna, 'qa_rubric': {}, 'step_slots': {}})
    assert '主角认知与处世 DNA' in format_playbook_for_step(snap, 'story_cards')
    assert '本赛道主角写法 DNA' in format_playbook_for_step(snap, 'draft_chapter')

    # 2. Schema validation & 5B rendering of cognitive_ceiling, operating_code, bound_attitudes & scene_attitude_plan
    char_card = _body('character', {
        'name': '陈默', 'role': '杂役', 'want': '破境入外门',
        'cognitive_ceiling': '只懂底层药草与炼气基础，绝不懂高阶内门暗流，遇未知先小试探',
        'operating_code': '上位者面前藏锋示弱；机缘先验后吞；底牌死也不露',
        'bound_atlas_id': 'atlas-protagonist-underdog',
        'bound_attitudes': ['警惕与防备', '试探与套话'],
        'visibility': 'public',
    })
    assert char_card['cognitive_ceiling'] and char_card['operating_code']
    assert char_card['bound_attitudes'] == ['警惕与防备', '试探与套话']

    sap = [
        {'actor': '陈默', 'target': '周焕', 'attitude': '警惕与防备'},
        {'actor': '周焕', 'target': '陈默', 'attitude': '居高施恩与俯视怜悯', 'shift_to': '冷压', 'trigger': '察觉反常时'},
    ]
    sc_card = _body('scene', {
        'title': '第1章', 'goal': '借毒破境', 'pov': 'char_1',
        'scene_attitude_plan': sap,
        'visibility': 'public',
    })
    assert len(sc_card['scene_attitude_plan']) == 2

    picked_att = select_attitudes_for_scene(
        None,
        genre_ids=['GENRE_XIANXIA'],
        combo_id='cm_nonexistent_combo',
        scene_body=sc_card,
        char_cards=[{'card_id': 'char_1', 'body': char_card}],
    )
    assert len(picked_att) >= 2
    assert any(a.get('bound_pair') == '陈默 → 周焕' for a in picked_att)
    assert any(a.get('bound_pair') == '周焕 → 陈默' for a in picked_att)

    brief = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'card:char_1', 'text': json.dumps(char_card, ensure_ascii=False)},
            {'source': 'scene:scene_ch1_1', 'text': json.dumps(sc_card, ensure_ascii=False)},
            {'source': 'attitude-matrix', 'text': json.dumps(picked_att, ensure_ascii=False)},
        ],
    })
    assert '有限认知上限' in brief
    assert '处世铁律' in brief
    assert '【执行角色：陈默 → 周焕】' in brief

    # 3. Read-only live library.db check (when present): cm_dab0883bd273 gets non-empty attitudes, underdog atlas, and Step 4B plot/hook/transition cards!
    real_ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    real_db = real_ws / 'library' / 'library.db'
    if real_db.is_file():
        conn = sqlite3.connect(f'file:{real_db}?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            atl = select_atlas_for_planning(conn, ['GENRE_XIANXIA'], combo_id='cm_dab0883bd273', limit=5)
            assert len(atl) >= 4
            assert any(a['role_function'] == 'protagonist' for a in atl)
            att = select_attitudes_for_scene(conn, genre_ids=['GENRE_XIANXIA'], combo_id='cm_dab0883bd273', scene_body=sc_card, char_cards=[{'card_id': 'char_1', 'body': char_card}])
            assert len(att) >= 2
        finally:
            conn.close()
        refs_4b = step_deconstruct_references(real_ws, 'chapter_card', ['GENRE_XIANXIA'], combo_id='cm_dab0883bd273', limit=5)
        dims_4b = {r.get('craft_dimension') for r in refs_4b}
        assert dims_4b & {'plot_turn_design', 'opening_hook', 'transition_craft', 'payoff_chain'}, refs_4b


def test_project_card_strips_combo_profile_assets_bloat(tmp_path: Path) -> None:
    """Saving project_card must strip heavy `combo_profile.assets` listings so Step 5 never starves attitude_matrix."""
    from nw.project_card import project_card_reference, save_project_card
    from nw.store import Store

    with Store(tmp_path / 'book', create=True, test_mode=True) as store:
        store.init_project('瘦身测试')
        store.add_brief('四灵根凡人求生', '不准水字')
        card = save_project_card(store, {
            'idea': '四灵根凡人求生',
            'constraints': '不准水字',
            'combo_id': 'cm_demo',
            'combo_profile': {
                'id': 'cm_demo',
                'label': '男频 › 仙侠 › 凡人流',
                'main_type': 'AT_XIANXIA',
                'assets': {'books': [{'title': '大块头' * 2000}]},
            },
        })
        assert 'assets' not in card['combo_profile']
        assert card['combo_profile']['label'] == '男频 › 仙侠 › 凡人流'
        ref = project_card_reference(store)
        assert 'assets' not in ref['card']['combo_profile']


def test_discovery_first_concrete_actions_and_third_person_default_gates() -> None:
    """Verify new deterministic gates catch narrator commentary/summary action compression while
    passing clean concrete third-person action chains & discovery-before-reaction dialogue."""
    from nw.pre_review_gate import run_pre_review_gate
    from nw.substep_pipeline import SUB4A_DIRECTOR_PROMPT
    from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE

    # 1. Default third-person named protagonist, soft in-character experience & zero-Xianxia-bleed laws present in guides
    assert '贴身第三人称' in PRE_WRITE_CRAFT_GUIDE
    assert '自然交替「他/她」与省主语' in PRE_WRITE_CRAFT_GUIDE
    assert '活在人物里面去经历' in PRE_WRITE_CRAFT_GUIDE
    assert '对话带立场与礼数' in PRE_WRITE_CRAFT_GUIDE and '情绪借实事、动作与话里分寸自然透出' in PRE_WRITE_CRAFT_GUIDE
    assert '炼气三层' not in PRE_WRITE_CRAFT_GUIDE
    assert '一道法诀' not in PRE_WRITE_CRAFT_GUIDE
    assert '追踪禁制' not in PRE_WRITE_CRAFT_GUIDE
    assert '默认贴身第三人称' in PRE_WRITE_CRAFT_GUIDE and '沿用本书人称' in SUB4A_DIRECTOR_PROMPT and '"narrative_person":"third_limited' in SUB4A_DIRECTOR_PROMPT

    # 2. Bad V9-style bare narrator commentary & compressed summary actions MUST trigger
    bad_commentary = (
        '离测灵只剩三天，进了矿坑灵气断绝，这辈子仙途也就到头了。'
        '废丹窟漏毒毁了十株上品药，干系这么大，若是毒窟干干净净一点雾不剩，明天谁进来看见都会起疑。'
        '内门长老的秘令沾在手里，以炼气三层的修为，只配招来灭顶之灾。'
        '退回玄铁门边，探头确认药谷小径无人，迈步走出铁门，反手将玄铁门虚掩，停了一息，喘匀两口气，迅速摸遍衣襟。'
        '修为已稳破炼气三层，怀里揣着凭条和三块灵石。至于横死的孙二和青铜令，天亮后周焕自己会头疼。'
    ) * 2
    bad_res = run_pre_review_gate(None, 'bad-v9-commentary', bad_commentary)
    bad_codes = {i['code'] for i in bad_res['issues']}
    assert 'PRE_NARRATOR_COMMENTARY_SUMMARY' in bad_codes, bad_codes
    assert 'PRE_SUMMARY_ACTION_COMPRESSION' in bad_codes, bad_codes

    # 3. Good V10-style third-person concrete action chain + discovery-before-reaction MUST pass cleanly
    good_concrete = (
        '石槽阵眼裂口正不断往外涌出浓黑毒雾。\n'
        '陈默没有靠近裂口，先在两步外蹲下身，伸出左手，只将一根食指指尖探进最外缘那层极薄的黑雾。\n'
        '掌心青灰痕微微发烫，那一缕薄雾顺着指尖被吸了进去，指缝间剥落一点腐朽黑灰。\n'
        '陈默收回左手，借着阵眼幽光看了一眼发红却未腐烂的指皮，低声道：“能炼。但劲太猛，得借灵石护脉。”\n'
        '他将十株黑灵芝倒在身前，取出两块下品灵石捏碎，引清凉灵气绕心脉转了两圈，这才盘膝按掌吸炼。\n'
        '天快亮时，门外铁栓哗啦抽开。巡守头领孙二拎着裹尸袋走进来，脚步停在三步之外。\n'
        '“陈默？”孙二站着没动，“居然还喘着气。”\n'
        '陈默扶着木箱连咳了两声：“孙头领，周执事给的灵石掉在箱边了，劳烦拉弟子一把。”\n'
        '孙二抽出厚背短刀迈步走近，陈默右脚一勾掀翻箱盖，浓黑毒雾正糊满孙二双眼，陈默顺势折腕夺刀横抹封喉。\n'
        '陈默伸手在孙二衣襟里摸索，取出三块下品灵石、一只装有解毒丹的白瓷小瓶，又从贴身暗袋掏出内门长老的青铜密令。\n'
        '陈默将一缕灵力探入密令，指尖刚触到令牌内壁，一丝极隐晦的血红灵纹从丹炉纹底一闪而过——上面竟被下了追踪禁制。\n'
        '“以我炼气三层的修为，只会招来灭顶之灾。”陈默低声道。\n'
        '他收起灵石与白瓷小瓶，将青铜密令原封塞回孙二怀中，拽着衣领把尸身拖到阵眼裂口旁。\n'
        '做完这些，陈默退回玄铁门边，将炼气三层的气息压回二层模样，探出头，确认药谷小路无人，走出铁门，一道法诀打入出口将玄铁门虚掩，确认无误后向外门入籍台走去。\n'
    )
    good_res = run_pre_review_gate(None, 'good-v10-concrete', good_concrete)
    good_codes = {i['code'] for i in good_res['issues']}
    assert 'PRE_NARRATOR_COMMENTARY_SUMMARY' not in good_codes, good_codes
    assert 'PRE_SUMMARY_ACTION_COMPRESSION' not in good_codes, good_codes
    assert 'PRE_DRY_NARRATION' not in good_codes, good_codes
    assert 'PRE_ACTION_LIST_CAMERA' not in good_codes, good_codes
    assert 'PRE_FLAT_STAGE_NO_SCENE' not in good_codes, good_codes


def test_camera_scene_materials_flexible_pov_and_shell_card_dedupe() -> None:
    """Verify:
    1. `writer_kb.pre_draft_reference_pack(..., limit=5)` retrieves real 板块60 camera + 110/115 scene/transition rules.
    2. `SUB5A` parses & formats `camera_and_scene_plan` and per-beat `camera_shot`.
    3. `PRE_FLAT_STAGE_NO_SCENE` catches white-room stage-less prose.
    4. Live `cm_dab0883bd273` craft recall filters out duplicate `三检实文范例` shell cards.
    """
    from nw.pre_review_gate import run_pre_review_gate
    from nw.production_methods.sources import step_deconstruct_references
    from nw.substep_pipeline import format_translation_plan_for_writer, parse_sub5a_translation_plan
    from nw.writer_kb import pre_draft_reference_pack
    from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE

    assert '贴身第三人称' in PRE_WRITE_CRAFT_GUIDE
    assert '两三笔点活' in PRE_WRITE_CRAFT_GUIDE
    assert '多镜头配合' in PRE_WRITE_CRAFT_GUIDE and '119.7' not in PRE_WRITE_CRAFT_GUIDE

    plan = parse_sub5a_translation_plan(json.dumps({
        'narrative_person_and_lens': '弹性第三人称，主线紧跟陈默并允许远景定场与孙二短切',
        'camera_and_scene_plan': '残阳药坪远景定场 → 漆黑滴水石窟近景试毒 → 晨雾散开山道拉镜见外门高台',
        'scene_focus': '三空间递进与破境反杀',
        'beat_translations': [{
            'beat': '暮雾崖壁讨资源',
            'camera_shot': '药坪暮雾，周焕逼签死差',
            'cause_and_stance': '三日测灵死限压头，陈默低头讨两灵石',
            'observable_craft': '高阶石阶俯视构图',
            'ending_action_and_thought': '门缝斜光特写三道干黑血槽，陈默低声识破灭口',
            'weight_and_pacing': '35%',
        }],
    }, ensure_ascii=False))
    assert plan is not None
    rendered = format_translation_plan_for_writer(plan)
    assert '全章地点切换脉络' in rendered
    assert '地点定场与事件切口' in rendered

    white_room = (
        '陈默看着周焕。周焕开口交代任务。陈默抱拳答应并接过木箱。'
        '孙二走过来把门关上。陈默开始修炼。过了很久他突破了炼气三层。'
        '陈默把东西放进木箱里躲起来。孙二开门进来准备动手。'
        '陈默掀开盖子反击并制服对方。陈默拿走物品离开现场去办手续。'
    ) * 14
    flat_res = run_pre_review_gate(None, 'white-room', white_room)
    assert 'PRE_FLAT_STAGE_NO_SCENE' in {i['code'] for i in flat_res['issues']}

    real_ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    if (real_ws / 'materials_by_step' / '05_写正文').is_dir():
        pack = pre_draft_reference_pack(
            real_ws,
            {'title': '废丹窟夜试', 'conflict': '毒窟试毒与空间转场', 'plot_beats': ['药坪石阶', '漆黑石窟', '晨雾山道']},
            limit=5,
            test_mode=False,
        )
        assert len(pack) == 5
        joined_keys = ' | '.join(str(it.get('key') or '') for it in pack)
        assert ('板块60' in joined_keys) or ('156.4' in joined_keys) or ('110.' in joined_keys) or ('115.' in joined_keys), joined_keys
    if (real_ws / 'library' / 'library.db').is_file():
        refs_5 = step_deconstruct_references(real_ws, 'draft_chapter', ['GENRE_XIANXIA'], combo_id='cm_dab0883bd273', limit=5)
        assert all('三检实文范例' not in str(r.get('key') or '') for r in refs_5), refs_5


def test_nine_track_playbook_pov_camera_transition_routing_and_5a_pinning(tmp_path: Path) -> None:
    """Verify all 9 novel tracks compile distinct POV, camera/scene, and transition DNAs with zero
    cross-genre bleed, survive freeze/format into Steps 4A/4B/5A/5B, and get pinned into Step 5A even
    when Sections 1-3 are large."""
    from nw.studio.combo_playbooks import compile_product_dna, format_playbook_for_step, freeze_playbook_snapshot
    from nw.substep_pipeline import build_sub5a_translation_messages

    tracks = [
        ('fanren', {'id': 'cm_fr', 'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN'], 'label': '男频 › 仙侠 › 凡人流'}, '弹性第三人称', '世态山川', '从容历练'),
        ('wudi', {'id': 'cm_wd', 'channel': 'male', 'main_type': 'AT_XUANHUAN', 'sub_types': ['AT_GAOWU'], 'tropes': ['TR_WUDI'], 'label': '男频 › 玄幻 › 无敌流'}, '旁观震撼', '开阔大殿', '定格'),
        ('sweet', {'id': 'cm_sw', 'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG'], 'label': '女频 › 言情 › 甜宠'}, '女主贴身第三人称', '暖调私密', '反差再遇'),
        ('huozang', {'id': 'cm_hz', 'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_HAOMEN'], 'tropes': ['TR_HUOZANG'], 'label': '女频 › 言情 › 追妻火葬场'}, '双视角短切', '空间记忆回响', '今昔空间'),
        ('mystery', {'id': 'cm_my', 'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': ['AT_TUILI'], 'tropes': ['TR_TANAN'], 'label': '男频 › 悬疑 › 探案'}, '严格限知', '空间压迫', '死线逼近'),
        ('court', {'id': 'cm_ct', 'channel': 'female', 'main_type': 'AT_GUDAI', 'sub_types': ['AT_GONGTING'], 'tropes': ['TR_GONGDOU'], 'label': '女频 › 古代 › 宫斗'}, '弹性第三人称', '活实景氛围', '张弛有度'),
        ('farm', {'id': 'cm_fm', 'channel': 'male', 'main_type': 'AT_NIANDAI', 'sub_types': [], 'tropes': ['TR_ZHONGTIAN'], 'label': '男频 › 年代 › 种田'}, '街坊客商', '烟火全景', '手头实务'),
        ('scifi', {'id': 'cm_sf', 'channel': 'male', 'main_type': 'AT_KEHUAN', 'sub_types': ['AT_MOSHI'], 'tropes': ['TR_XITONG'], 'label': '男频 › 科幻 › 末世'}, '宏观灾变', '冷峻工业', '利落转场'),
        ('urban', {'id': 'cm_ub', 'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_ZHICHANG'], 'tropes': ['TR_SHANGZHAN'], 'label': '男频 › 都市 › 商战'}, '贴身第三人称', '真实都市生活气', '随项目与关系自然推进'),
    ]

    seen_camera_dnas: set[str] = set()
    for tag, prof, exp_pov, exp_cam, exp_trans in tracks:
        dna, _qa = compile_product_dna(prof)
        assert exp_pov in dna['pov_and_distance_dna'], (tag, dna['pov_and_distance_dna'])
        assert exp_cam in dna['camera_and_scene_dna'], (tag, dna['camera_and_scene_dna'])
        assert exp_trans in dna['transition_and_pacing_dna'], (tag, dna['transition_and_pacing_dna'])
        seen_camera_dnas.add(dna['camera_and_scene_dna'])

        # Zero cross-genre Xianxia bleed into non-fantasy tracks
        if tag in ('sweet', 'huozang', 'mystery', 'court', 'farm', 'scifi', 'urban'):
            blob = dna['protagonist_craft_dna'] + dna['pov_and_distance_dna'] + dna['camera_and_scene_dna']
            assert '韩立' not in blob and '法诀' not in blob and '灵力' not in blob, (tag, blob)

        snap = freeze_playbook_snapshot({'combo_id': prof['id'], 'version': 1, 'locked': True, 'product_dna': dna, 'qa_rubric': {}, 'step_slots': {}})
        ch_txt = format_playbook_for_step(snap, 'chapter_card')
        dr_txt = format_playbook_for_step(snap, 'draft_chapter')
        assert exp_pov in ch_txt and exp_cam in ch_txt and exp_trans in ch_txt
        assert exp_pov in dr_txt and exp_cam in dr_txt and exp_trans in dr_txt

    assert len(seen_camera_dnas) == len(tracks)

    # Verify Step 5A pins the track Playbook DNA block even when Sections 1-3 exceed 7500 chars!
    my_dna, _ = compile_product_dna(tracks[4][1])
    my_snap = freeze_playbook_snapshot({'combo_id': 'cm_my', 'version': 1, 'locked': True, 'product_dna': my_dna, 'qa_rubric': {}, 'step_slots': {}})
    my_pb_block = format_playbook_for_step(my_snap, 'draft_chapter')
    huge_briefing = '## 一、本场硬约束\n' + ('场景详情占位。' * 1100) + '\n\n## 四、本书语感规范\n' + my_pb_block + '\n- 本书语感基座：冷峻悬疑\n## 六、实文\n测试'
    msgs_5a = build_sub5a_translation_messages(huge_briefing, tmp_path, test_mode=True)
    usr_5a = msgs_5a[-1]['content']
    assert '严格限知' in usr_5a and '空间压迫全貌' in usr_5a and '死线逼近' in usr_5a

    # Verify PRE_FLAT_STAGE_NO_SCENE is cross-genre aware: modern suspense/urban sensory prose passes cleanly!
    from nw.pre_review_gate import run_pre_review_gate
    modern_scene = (
        '深夜冷雾压着城郊站台，三盏老旧日光灯管滋滋发响，惨白灯光照在铁轨旁的灰砖上，风里夹着铁锈与机油味。'
        '陆沉走上楼梯推开绿色铁门，十平米调度室闷热发黏，六块监控屏泛着幽蓝微光，窗外浓雾传来低沉鸣笛与车轮轰鸣。'
    ) * 14
    mod_res = run_pre_review_gate(None, 'modern-vivid', modern_scene)
    assert 'PRE_FLAT_STAGE_NO_SCENE' not in {i['code'] for i in mod_res['issues']}, mod_res['issues']


def test_trope_pillar_routing_dynamic_pacing_kb_and_arc_chain() -> None:
    """Verify the 4 systemic root-cause fixes:
    1) Trope/channel-aware 4-pillar routing (甜宠≠火葬场, 都市商战≠市井, 凡人流≠无敌流, 年代种田→经营增长)
    2) Step 3->4->5 dynamic pacing & KB card switching (heavy climax vs light breathing scenes get DIFFERENT craft cards!)
    3) Protagonist arc shift & >=70% spotlight chain through Step 5A
    4) Zero Xianxia hardcoding in universal Step 4B/5A/5B guides.
    """
    from nw.craft_specs import auto_select_craft_profiles, compile_craft_spec
    from nw.plot_pacing_specs import build_writer_scene_beat_hint
    from nw.studio.combo_taxonomy import normalize_combo_spec
    from nw.substep_pipeline import (
        SUB4B_SYNOPSIS_ADDENDUM,
        SUB5A_TRANSLATE_PROMPT,
        format_translation_plan_for_writer,
        parse_sub5a_translation_plan,
    )
    from nw.writer_kb import pre_draft_reference_pack
    from nw.writing_craft import PRE_WRITE_CRAFT_GUIDE

    # 1. Trope-aware 4-pillar differentiation (no legacy_type_ids collapse!)
    sweet = normalize_combo_spec({'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_TIANCHONG']})
    huozang = normalize_combo_spec({'channel': 'female', 'main_type': 'AT_YANQING', 'sub_types': ['AT_DUSHI'], 'tropes': ['TR_HUOZANG']})
    biz = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_DUSHI', 'sub_types': ['AT_ZHICHANG'], 'tropes': ['TR_SHANGZHAN']})
    farm = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_NIANDAI', 'sub_types': [], 'tropes': ['TR_ZHONGTIAN']})
    fanren = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_FANREN']})
    wudi = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XIANXIA', 'sub_types': ['AT_GUDIAN_XX'], 'tropes': ['TR_WUDI']})

    p_sweet = auto_select_craft_profiles(sweet['legacy_type_ids'], combo_profile=sweet)
    p_huozang = auto_select_craft_profiles(huozang['legacy_type_ids'], combo_profile=huozang)
    assert p_sweet['plot_pacing']['knobs']['pacing_speed'] == 'fast_punchy'
    assert p_huozang['plot_pacing']['knobs']['pacing_speed'] == 'layered_build'
    assert p_sweet['voice']['knobs']['dialogue_mind'] != p_huozang['voice']['knobs']['dialogue_mind']

    p_biz = auto_select_craft_profiles(biz['legacy_type_ids'], combo_profile=biz)
    assert p_biz['plot_pacing']['base_id'] == 'PLOT_FACTION_CHESS'
    assert p_biz['cast']['base_id'] == 'CAST_POWER_ENSEMBLE'
    assert p_biz['voice']['base_id'] == 'VOICE_STRATEGIC_GROUP'

    p_farm = auto_select_craft_profiles(farm['legacy_type_ids'], combo_profile=farm)
    assert p_farm['plot_pacing']['base_id'] == 'PLOT_RESOURCE_GROWTH'

    p_fanren = auto_select_craft_profiles(fanren['legacy_type_ids'], combo_profile=fanren)
    p_wudi = auto_select_craft_profiles(wudi['legacy_type_ids'], combo_profile=wudi)
    assert p_fanren['plot_pacing']['knobs']['pacing_speed'] == 'layered_build'
    assert p_wudi['plot_pacing']['knobs']['pacing_speed'] == 'fast_punchy'
    assert p_fanren['voice']['base_id'] == 'VOICE_CLASSICAL_EDGE'
    assert p_wudi['voice']['base_id'] == 'VOICE_HIGH_KINETIC'

    # 2. Dynamic pacing beat hint reads Step 3/4 chapter_rhythm_type + rhythm_gear_plan directly
    susp = normalize_combo_spec({'channel': 'male', 'main_type': 'AT_XUANYI', 'sub_types': ['AT_TUILI'], 'tropes': ['TR_TANAN']})
    plot_spec = compile_craft_spec('plot_pacing', susp['legacy_type_ids'], target_words=300000)
    heavy_hint = build_writer_scene_beat_hint(
        plot_spec,
        {'title': '零点零七分', 'chapter_rhythm_type': '重章', 'tension_level': '高', 'rhythm_gear_plan': '慢长句压雾→中拍潜台词→静默半拍→快短句反制'},
        chapter_index=1, scene_index=1, is_chapter_end=True,
    )
    light_hint = build_writer_scene_beat_hint(
        plot_spec,
        {'title': '雨后余波', 'chapter_rhythm_type': '轻章', 'tension_level': '低', 'rhythm_gear_plan': '长句氛围沉淀→人物权衡→新暗线抬头'},
        chapter_index=2, scene_index=1, is_chapter_end=True,
    )
    assert '重章/高张力' in heavy_hint['beat_hint'] and '慢长句压雾' in heavy_hint['beat_hint']
    assert '轻章/张弛缓冲' in light_hint['beat_hint'] and '长句氛围沉淀' in light_hint['beat_hint']

    # 3. Dynamic Step 5 KB pack adapts across heavy vs light scenes when real materials exist
    real_ws = Path(r'D:\搭建\07_新框架_v0\workspace')
    if (real_ws / 'materials_by_step' / '05_写正文').is_dir():
        pack_heavy = pre_draft_reference_pack(
            real_ws,
            {'title': '午夜反杀', 'chapter_rhythm_type': '重章', 'tension_level': '高', 'conflict': '倒计时生死对峙反设局'},
            limit=5, genre_ids=susp['legacy_type_ids'], combo_profile=susp,
        )
        pack_light = pre_draft_reference_pack(
            real_ws,
            {'title': '晨雾余波', 'chapter_rhythm_type': '轻章', 'tension_level': '低', 'conflict': '雨后复盘独处权衡'},
            limit=5, genre_ids=susp['legacy_type_ids'], combo_profile=susp,
        )
        keys_h = [r.get('key', '') for r in pack_heavy]
        keys_l = [r.get('key', '') for r in pack_light]
        assert len(set(keys_h) - set(keys_l)) >= 2, (keys_h, keys_l)

    # 4. Step 5A parses & renders protagonist_arc_shift + rhythm_gear_plan; zero Xianxia hardcoding in universal prompts
    plan = parse_sub5a_translation_plan(json.dumps({
        'narrative_person_and_lens': '严格限知第三人称，主角主动戏份 ≥ 75%',
        'protagonist_arc_shift': '从按规矩忍让避事 → 主动反锁布防逼老周露底牌的不可逆转向',
        'rhythm_gear_plan': '慢长句冷雾蓄压 → 中句潜台词顶撞 → 剪断铜线静默顿挫 → 列车进站快短句爆发',
        'camera_and_scene_plan': '冷雾站台远景 → 值班亭中景过肩 → 调度室蓝光特写 → 三号车厢慢推定格',
        'beat_translations': [{'beat': '反扣清站单试探', 'camera_shot': '中景过肩', 'weight_and_pacing': '35%·中节奏'}],
    }, ensure_ascii=False))
    assert plan is not None
    rendered = format_translation_plan_for_writer(plan)
    assert '主角本场事件链与收获去向' in rendered
    assert '全章事件张弛与跨时节奏' in rendered
    for universal in (PRE_WRITE_CRAFT_GUIDE, SUB4B_SYNOPSIS_ADDENDUM, SUB5A_TRANSLATE_PROMPT):
        for xianxia_tok in ('炼气三层', '一道法诀', '追踪禁制', '玄铁门', '药谷小路'):
            assert xianxia_tok not in universal, (xianxia_tok, universal[:80])


def test_dialogue_proportionality_scene_progression_and_split_word_scaling() -> None:
    """Verify the 4-point anti-drag fix:
    1. Split-scene word-count hints scale proportionally instead of inflating each sub-scene to full chapter length.
    2. PRE_PROLONGED_SINGLE_SPOT_TALK catches 18+ quotes trapped in one room with zero scene transitions,
       while passing multi-scene chapters cleanly.
    3. Core writing / planning / review prompts enforce tiered dialogue length, action-based closure,
       2-3 causal scene progression beats, and ban opening static rule-manual recitation.
    """
    from nw.pre_review_gate import run_pre_review_gate
    from nw.scene_messages import REVIEW_PROMPT
    from nw.substep_pipeline import (
        SUB3A_VOLUME_STORY_PROMPT,
        SUB3B_VOLUME_PACING_PROMPT,
        SUB4A_DIRECTOR_PROMPT,
        SUB4B_SYNOPSIS_ADDENDUM,
        SUB5A_TRANSLATE_PROMPT,
    )
    from nw.workflow_v2 import _scale_words_hint_for_scene
    from nw.writing_craft import ANTI_AI_REVIEW_GUIDE, PRE_WRITE_CRAFT_GUIDE

    # 1. Word-budget scaling across split scenes
    assert _scale_words_hint_for_scene('约 2200–2800 字（快节奏事件驱动单章）', 1) == '约 2200–2800 字（快节奏事件驱动单章）'
    scaled_2 = _scale_words_hint_for_scene('约 2200–2800 字（快节奏事件驱动单章）', 2)
    assert '1100–1400' in scaled_2 and '共 2 场' in scaled_2
    scaled_single_num = _scale_words_hint_for_scene('约 2400 字', 2)
    assert '1200' in scaled_single_num

    # 2. Single-spot prolonged dialogue stall detector vs healthy multi-scene chapter
    stall_block = '\n'.join(
        f'陈默盯着案上的木牌与竹签，把回执边角按平。周绍敲了敲簿子：“第{i}栏缺号，你签还是不签？”\n'
        f'“弟子只认牌号，不认烂根。”陈默把工钱簿往前一推，值事低头翻页记账。'
        for i in range(1, 20)
    )
    stall_res = run_pre_review_gate(None, 'counter-stall', stall_block)
    assert 'PRE_PROLONGED_SINGLE_SPOT_TALK' in [i['code'] for i in stall_res['issues']]

    progressed_block = (
        '\n'.join(
            f'陈默把牌拍在柜案上。“牌号在这儿，第{i}项签完我就走。”\n“拿好你的回执。”周绍签字推过木牌。'
            for i in range(1, 10)
        )
        + '\n……\n'
        + '夜色沉进废丹窟外的黑岩崖壁，寒雾顺着铁门缝往外淌。陈默推开锈门，借着微弱荧光一步步摸进深处，'
        + '刚绕过碎石堆便撞见一道提灯巡查的黑影。' * 16
    )
    prog_res = run_pre_review_gate(None, 'multi-scene-ok', progressed_block)
    assert 'PRE_PROLONGED_SINGLE_SPOT_TALK' not in [i['code'] for i in prog_res['issues']]

    # 3. Soft, organic guardrails across 3A / 3B / 4A / 4B / 5B / Step 6 (zero rigid word/quote/scene quotas!)
    assert 'volume_stages' in SUB3A_VOLUME_STORY_PROMPT and 'volume_l2_cast' in SUB3A_VOLUME_STORY_PROMPT
    assert 'detailed_chapters' in SUB3B_VOLUME_PACING_PROMPT and 'secret_unlock_ledger' in SUB3B_VOLUME_PACING_PROMPT
    assert '长短线推进' in SUB3B_VOLUME_PACING_PROMPT and '122.24' not in SUB3B_VOLUME_PACING_PROMPT
    assert 'world_cursor_in' in SUB4A_DIRECTOR_PROMPT and 'forbidden_spoiler_terms' in SUB4A_DIRECTOR_PROMPT
    assert 'chapter_script' in SUB4B_SYNOPSIS_ADDENDUM and 'world_cursor_out' in SUB4B_SYNOPSIS_ADDENDUM
    # Confirm rigid old quotas are GONE from universal prompts!
    for prompt_blob in (PRE_WRITE_CRAFT_GUIDE, SUB4B_SYNOPSIS_ADDENDUM, REVIEW_PROMPT):
        assert '100–200' not in prompt_blob and '120–250' not in prompt_blob and '1–3 句' not in prompt_blob

    # 4. Material cleanup: M/P/S micro-tags & hollow shells filtered; mislabeled pure-scenery excerpt rejected for confrontation
    from nw.step_materials_reader import _is_purified_noise
    from nw.verified_excerpts import _excerpt_matches_slot
    assert _is_purified_noise({'key': 'M4.1', 'excerpt': '环境_障碍_阻挡'}) is True
    assert _is_purified_noise({'key': '板块50 词汇控制#精确动词鼓励使用', 'excerpt': '优先使用的精确动词列表。'}) is True
    assert _is_purified_noise({'key': '127.12_设计转化的篇幅控制', 'excerpt': '不同设计参数对应的篇幅。核心剧情转折：300-500字，氛围营造：100-200字。'}) is False
    assert _excerpt_matches_slot(
        {'scene_function': 'confrontation', 'anonymized_text': '这是一个小城，名字叫青牛镇，土人都“青牛城”叫个不停。春香酒楼不算大。'},
        'confrontation',
    ) is False
    assert _excerpt_matches_slot(
        {'scene_function': 'confrontation', 'anonymized_text': '周绍敲了敲簿子：“今夜进窟抵差，少废话。”\n“缺了原号，请照牌待验。”陈默递上牌。'},
        'confrontation',
    ) is True

    # 5. Implicit narrator explanation detector & Step 6 anti-explanation + waste-trimming guardrails
    assert 'PASS_UNTOUCHED' in REVIEW_PROMPT and '保护已获准的 `surface_mystery`' in REVIEW_PROMPT and '健康段落一字不动' in REVIEW_PROMPT
    assert '读者已从行动领会他的意思，便接下件事' in PRE_WRITE_CRAFT_GUIDE and '若后文重复解说，引用读者早已读懂的前文和可删并的后文' in REVIEW_PROMPT

    impl_prose = (
        '半月工钱，原够他在大比前换一小包养气散。残本只够他把四路灵息养到三层末，最弱那一路原就差一线才能过关。'
        '换了地方，雾再薄也得重试。隔着这段坡，他认得封条的式样，看不清上头的小字。要赶到正口，得先穿过这片雾。'
    ) * 4
    ie_res = run_pre_review_gate(None, 'implicit-explain', impl_prose)
    assert 'PRE_IMPLICIT_NARRATOR_EXPLAIN' in [i['code'] for i in ie_res['issues']]

    # 5b. New micro-body camera drift & evasive death / stopwatch timer checks
    evasive_sample = (
        '许照转身便退。陈默胸口发痛，仍抢在雾散之前送出一掌。灵光穿过残符，许照倒在路口，手指在石面划了一下，便再没动静。'
        '密令写着头道门定在三十息落锁，第二重门只多给七十息。'
    )
    ev_res = run_pre_review_gate(None, 'evasive-check', evasive_sample)
    assert 'PRE_EVASIVE_OR_MICRO_TIMER_CLICHE' in [i['code'] for i in ev_res['issues']]

    # 6. Cross-step coherent rules: protagonist shine, payoff DNA, living world map, cast lifecycle & script discipline
    from nw.cast_specs import CAST_BASE_MAP
    from nw.substep_pipeline import SUB1A_CONTRACT_PROMPT, SUB1B_OUTLINE_ADDENDUM, SUB2A_WORLD_PROMPT, SUB2B_CAST_PROMPT
    from nw.substep_pipeline import merge_book_outline_with_contract, normalize_chapter_card
    assert 'protagonist_payoff_dna' in SUB1A_CONTRACT_PROMPT
    outline = merge_book_outline_with_contract({'protagonist_payoff_dna': '自主选校'}, {'text': '申请。'})
    assert outline['protagonist_payoff_dna'] == '自主选校'
    assert 'world_cursor_in' in SUB4A_DIRECTOR_PROMPT and 'chapter_script' in SUB4B_SYNOPSIS_ADDENDUM
    chapter = normalize_chapter_card({'chapter_script': [
        {'action_and_natural_turn': '退礼。', 'dialogue_subtext_anchors': '记得旧日恩情'},
    ]})
    assert chapter['chapter_script'][0]['dialogue_register_and_subtext'] == '记得旧日恩情'

    assert 'travel_and_connections' in SUB2A_WORLD_PROMPT and 'scene_visuals' in SUB2A_WORLD_PROMPT
    assert 'life_background' in SUB2B_CAST_PROMPT and 'character_depth' in SUB2B_CAST_PROMPT and 'lifecycle_status' in SUB2B_CAST_PROMPT

    # 7. Step 1-2 living-world & anti-bureaucracy root fixes + EXPRESSION_COMBO_ noise filtering
    assert _is_purified_noise({'key': 'EXPRESSION_COMBO_GENRE_DUSHI_0422', 'excerpt': '都市中世界观的语言表达适配组合'}) is True
    assert CAST_BASE_MAP['CAST_LONE_BREAKER']['default_knobs']['cast_density'] == 'layered_standard'
    assert '外门记账杂役' not in str(CAST_BASE_MAP['CAST_LONE_BREAKER'])
    assert 'volume_roadmap' in SUB1B_OUTLINE_ADDENDUM
    assert 'exploration_hooks' in SUB2A_WORLD_PROMPT
    assert 'first_appear_chapter' in SUB2B_CAST_PROMPT

    # 8. Core mystery, plot-item, world_map scene_visuals & supporting-cast life_background continuity across Steps 1->5
    from nw.context.briefing_compiler import compile_writer_briefing
    from nw.context.stage_briefings import _render_book_outline_prose
    from nw.substep_pipeline import merge_book_outline_with_contract
    merged_bo = merge_book_outline_with_contract(
        {
            'core_mystery_and_symbol': {
                'surface_mystery': '为何废丹毒窟仍有丹房密令定期收渣？',
                'hidden_truth': '终卷真相：此地原为上古灵脉旧工场。',
                'core_plot_items': '青灰旧痕与丹房收渣密令',
            },
        },
        {'title': '测试书', 'conflict': '底层求生争道'},
    )
    assert isinstance(merged_bo.get('core_mystery_and_symbol'), dict)
    bo_lines = '\n'.join(_render_book_outline_prose(merged_bo, focus='story_cards'))
    assert '全书核心悬念与核心剧情道具/象征物' in bo_lines and '青灰旧痕与丹房收渣密令' in bo_lines
    briefing_items = compile_writer_briefing({
        'pov': 'char_1',
        'items': [
            {'source': 'story-spine', 'text': json.dumps({
                'book_mainline': '底层求生争道',
                'protagonist_predicament': '四灵根杂役断药停修，须在大比杀出外门活路',
                'core_mystery_hook': '表层主线谜题：为何废丹毒窟仍有丹房密令定期收渣？；核心剧情道具/象征物：青灰旧痕与丹房收渣密令',
            }, ensure_ascii=False)},
            {'source': 'card:char_2', 'text': json.dumps({
                'name': '陆禾',
                'role': '山脚挑脚杂役',
                'life_background': '家中两亩薄田靠他挑药船脚钱贴补，每日卯时上码头抢脚活',
            }, ensure_ascii=False)},
            {'source': 'card:world_map_1', 'reason': '本场确认世界设定', 'text': json.dumps({
                'title': '世界地图与前期舞台',
                'rule': '青岚宗外门依山而建，山脚连药船坊市，后山为废丹毒窟',
                'limits': '无差牌不得入后山禁道',
                'scene_visuals': '差务廊西接领丹坪、东通山道石阶，清晨药炉青烟混着人群喧哗',
            }, ensure_ascii=False)},
            {'source': 'card:world_item_1', 'reason': '本场确认世界设定', 'text': json.dumps({
                'title': '核心剧情道具·青灰旧痕与丹房密令',
                'rule': '旧痕只对毒窟尾雾起异常反应；丹房密令牵扯沉渣暗线',
                'limits': '过量引雾反噬掌脉',
            }, ensure_ascii=False)},
            {'source': 'scene:scene_ch1_1', 'text': json.dumps({'title': '第1章', 'chapter_synopsis': '陈默在毒窟见旧痕异动并缴获密令'}, ensure_ascii=False)},
        ],
    })
    assert '主角切身处境与命运赌注' in briefing_items
    assert '全书核心悬念与核心剧情道具/象征物' in briefing_items
    assert '身份地位与生活前置：家中两亩薄田靠他挑药船脚钱贴补' in briefing_items
    assert '世界地图/舞台卡「世界地图与前期舞台」' in briefing_items
    assert '地点速写（仅供参考，勿照搬堆砌）：差务廊西接领丹坪' in briefing_items
    assert '核心剧情道具/规则卡「核心剧情道具·青灰旧痕与丹房密令」' in briefing_items
    assert '关键物件' in PRE_WRITE_CRAFT_GUIDE and '核心剧情道具' in REVIEW_PROMPT











