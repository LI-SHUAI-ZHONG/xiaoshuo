"""Regression tests for audited Reverse Issue Warehouse fixes:
1. Genre-aware PRE_DRY_NARRATION calibration in `pre_review_gate.py`
2. Verified universal schema additions (`appellations`, `shared_history`, `disclosure_order`, `spatial_anchor`)
   and full plumbing through `cards.py`, `story.py`, `writing_craft.py`, `briefing_compiler.py`, `stage_briefings.py`
3. Reverse probe deep-mode `model` forwarding, existing-schema dedup, and synthetic-name/cross-era sanitization
4. Auto-pipeline `classify_gap_bucket`, `start_auto_reverse` `use_llm_eff` fix, sandbox drift firewall,
   and `audit_and_clean_reverse_warehouse`
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import time

from nw.cards import _body
from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import _render_character_card, compile_review_or_revise_briefing
from nw.context.story import _filter_settings_for_pov
from nw.pre_review_gate import run_pre_review_gate
from nw.studio.auto_pipeline import (
    AutoPipelineManager,
    audit_and_clean_reverse_warehouse,
    classify_gap_bucket,
    ingest_probe_report_into_clusters,
    optimize_and_verify_clusters,
)
from nw.studio.library import LibraryService
from nw.studio.reverse_probe import probe_excerpt_against_gate, run_reverse_probe
from nw.task_models import canonical
from nw.voice_specs import compile_book_voice_spec
from nw.writing_craft import build_situation_card


def test_pre_dry_narration_calibrated_for_classical_xianxia_without_weakening_dry_ai_guard() -> None:
    # Authentic classical Xianxia prose (~28-31 char median sentences with classical flow words like 便/随即/当下)
    classical_xianxia = (
        '“师兄闭关这许多年，连外门换了规矩都不晓得么？”那瘦削弟子笑道，眼底却闪过一丝试探。\n'
        '韩青听了二话不说，抬手从腰间摸出一块青铜令牌递了过去，神色依旧淡然如常。\n'
        '瘦削弟子目光迅速在令牌正面掠过，见印记确是真的，脸色随即一变，连忙换上满脸堆笑。\n'
        '当下便将茶盏双手奉上，一面赔笑说方才只是一时眼拙，一面又将近三年宗门内外的变故细细道来。\n'
        '原来三年前北麓灵脉争执闹得极凶，几大世家折损了不少好手，后来长老会索性改立新规。\n'
        '凡是外门弟子下山采办灵药，皆须先到执事堂验明令牌，省得再叫外人混进山门生出事端。\n'
        '两人正说到紧要处，演武场那头忽然传来一声脆响，紧接着便是一片嘈杂喝彩声浪。\n'
        '韩青顺势转头望去，只见石台上一名青衫青年长剑回鞘，身形微晃便已稳稳落在数丈开外。\n'
        '台下围观弟子纷纷赞叹此人剑法精进神速，那青衫青年却忽然眉梢一皱，随即收起佩剑匆匆离场。\n'
        '韩青见他神色仓促，心知必是接到了什么急信，当下也不多问，只将杯中残茶一饮而尽起身告辞。\n'
    ) * 2
    xianxia_voice = compile_book_voice_spec(['GENRE_XIANXIA'])
    res = run_pre_review_gate(None, 'xx-good', classical_xianxia, voice_spec=xianxia_voice)
    assert 'PRE_DRY_NARRATION' not in [i['code'] for i in res['issues']]

    gate_probe = probe_excerpt_against_gate(classical_xianxia, ['GENRE_XIANXIA'])
    assert gate_probe['voice_base_id'] == 'VOICE_CLASSICAL_EDGE'
    assert gate_probe['voice_base_name']
    assert 'PRE_DRY_NARRATION' not in [i['code'] for i in gate_probe['issues']]

    # Genuinely dry, stiff AI prose (long 45+ char median sentences, 0 connectives) MUST STILL trigger!
    dry_ai = (
        '林尘站在青石广场中央，目光平静地注视着前方那座高达十丈的测灵碑，周围数百名外门弟子屏息凝神地等待着最终测试结果的公布。'
        '执事长老缓缓走到高台边缘，手持青铜法印轻点虚空，测灵碑表面立刻浮现出三道清晰的淡蓝色光纹，沿着碑身古老的符文沟槽向上蔓延。'
        '高台下方的看客们彼此交换着意味深长的眼神，青云宗内门长老坐在红木太师椅上微微颔首，手指轻轻敲击着光滑的扶手表面。'
        '演武场四周旌旗猎猎作响，微风卷起地面残留的些许浮尘，在午后略显刺眼的阳光下缓缓飘散开来，映照着众人神色各异的脸庞。'
        '三名负责记录成绩的杂役弟子低头翻开厚重的玄铁名册，提笔蘸满特制朱砂墨汁，工整地将这一轮考核的灵力数值登记在册页之中。'
        '广场北侧的钟楼适时传来一声沉闷悠长的铜钟回响，宣告着上半场外门小比正式告一段落，晋级名单将在半个时辰之后张贴在功德殿外墙。'
        '林尘收回停留在石碑表面的视线，转身沿着青石铺就的宽阔石阶缓缓走下高台，准备前往西侧偏殿领取今日份的下品灵石与聚气丹。'
    )
    dry_modern = run_pre_review_gate(None, 'dry-modern', dry_ai)
    dry_classical = run_pre_review_gate(None, 'dry-classical', dry_ai, voice_spec=xianxia_voice)
    assert 'PRE_DRY_NARRATION' in [i['code'] for i in dry_modern['issues']]
    assert 'PRE_DRY_NARRATION' in [i['code'] for i in dry_classical['issues']]


def test_verified_schema_fields_validate_and_plumb_across_briefings_safely() -> None:
    char_pov = _body('character', {
        'name': '韩青',
        'role': '主角',
        'want': '查明旧卷来源并稳住宗门立足点',
        'visibility': 'public',
        'appellations': '族里唤作小青，同门称韩师兄，散修敬称韩前辈；被外人直呼小名时会暗自戒备',
        'asymmetric_relations': [{
            'target_id': 'char_elder',
            'target_name': '沈长老',
            'perceived_tier': '对方明面高一阶但暗有求于我',
            'surface_attitude': '执礼甚恭',
            'true_attitude': '暗防其借旧约试探底牌',
            'trust': '低',
            'shared_history': '三年前外门药田失窃案中曾暗中保下主角一次，但账目去向至今存疑',
            'knows_about_target': '知道对方掌管外堂灵石账册',
        }],
    })
    char_npc = _body('character', {
        'name': '沈长老',
        'role': '外堂长老',
        'want': '探清来客是否见过祠堂秘卷',
        'visibility': 'public',
        'appellations': '外门弟子尊称沈长老，族中平辈称沈兄',
        'asymmetric_relations': [{
            'target_id': 'char_pov',
            'target_name': '韩青',
            'perceived_tier': '视作背景不明的同阶散修',
            'surface_attitude': '客套试探',
            'true_attitude': '怀疑其偷窥秘卷准备灭口',
            'shared_history': '仅凭族谱画像认出眉眼相似',
        }],
    })
    ch_body = _body('chapter', {
        'title': '祠堂试探',
        'goal': '借旧事核验来客真伪',
        'consequence': '双方达成暂时妥协但秘卷疑云浮现',
        'spatial_anchor': '祠堂门槛外可闻廊下脚步声，供桌后半丈隔着帷幔只能见烛影晃动',
        'disclosure_order': '先亮实力留手→再以容貌误认切入旧事→结尾仅让长老视线掠过供桌暗格不点破',
    })
    sc_body = _body('scene', {
        'title': '祠堂试探',
        'goal': '借旧事核验来客真伪',
        'pov': 'char_pov',
        'characters': ['char_pov', 'char_elder'],
        'location': '沈氏祠堂正厅',
        'spatial_anchor': ch_body['spatial_anchor'],
        'disclosure_order': ch_body['disclosure_order'],
        'allowed_disclosure': '严禁提前点破供桌暗格里的秘卷内容',
        'conflict': '长老借旧事盘问来客身份',
    })

    # Non-POV filtering preserves observable `appellations` while hiding private `true_attitude`/`shared_history`!
    filtered = _filter_settings_for_pov(
        [
            {'card_id': 'char_pov', 'kind': 'character', 'body': char_pov},
            {'card_id': 'char_elder', 'kind': 'character', 'body': char_npc},
        ],
        sc_body,
        'char_pov',
    )
    by_id = {c['card_id']: c['body'] for c in filtered}
    assert by_id['char_elder']['appellations'] == char_npc['appellations']
    assert 'true_attitude' not in by_id['char_elder']['asymmetric_relations'][0]
    assert 'shared_history' not in by_id['char_elder']['asymmetric_relations'][0]
    assert by_id['char_pov']['asymmetric_relations'][0]['shared_history'] == char_pov['asymmetric_relations'][0]['shared_history']

    # Situation card + Step 5 writer briefing + Step 2/4/6 stage briefings all carry the new fields!
    sit = build_situation_card(sc_body, 'char_pov', filtered, [], has_design=True)
    assert sit is not None
    assert '族里唤作小青' in sit['pov_stance']['appellations']
    assert '尊称沈长老' in sit['present_characters'][0]['appellations']
    assert '帷幔' in sit['setting']['spatial_anchor']
    assert '先亮实力留手' in sit['disclosure_order']

    pkg = {
        'items': [
            {'source': 'scene:sc_1', 'text': canonical(sc_body)},
            {'source': 'situation:sc_1', 'text': canonical(sit)},
            {'source': 'card:char_pov', 'text': canonical(by_id['char_pov'])},
            {'source': 'card:char_elder', 'text': canonical(by_id['char_elder'])},
        ]
    }
    writer_brief = compile_writer_briefing(pkg)
    assert '称呼体系与场合落差' in writer_brief and '族里唤作小青' in writer_brief
    assert '实证往事:三年前外门药田失窃案' in writer_brief
    assert '信息逐层释放与悬置顺序' in writer_brief and '先亮实力留手' in writer_brief
    assert '空间站位、遮挡与感官感知边界' in writer_brief and '供桌后半丈隔着帷幔' in writer_brief

    rendered_char = _render_character_card({'id': 'char_pov', **char_pov}, mode='full')
    assert '称呼体系与场合落差' in rendered_char
    assert '实证往事:三年前外门药田失窃案' in rendered_char

    review_brief = compile_review_or_revise_briefing(pkg, 'review', '第一段测试正文。')
    assert '信息逐层释放与悬置顺序' in review_brief
    assert '空间站位与感知边界' in review_brief


def test_reverse_probe_deep_forwards_model_dedups_covered_schema_and_blocks_polluted_cards(tmp_path: Path) -> None:
    lib = LibraryService(tmp_path / 'ws_probe')
    seen_calls: list[dict] = []

    class CapturingProvider:
        name = 'openai_compat'

        def generate(self, messages: list[dict], **kwargs):
            seen_calls.append({'sys': messages[0]['content'], 'kwargs': dict(kwargs)})
            idx = len(seen_calls)
            if idx == 1:
                # Step 1: Reverse blueprint with covered fields, one genuinely new field,
                # one polluted expression leaking synthetic name, one cross-era drifted card, and one clean card.
                bp = {
                    'pov': 'char_lead',
                    'character_cards': [
                        {'id': 'char_lead', 'name': '岑小满', 'role': '主角', 'visibility': 'public', 'want': '稳住阵脚'},
                        {'id': 'char_other', 'name': '庄晚汀', 'role': '执事', 'visibility': 'public', 'want': '核验来客'},
                    ],
                    'chapter_card': {
                        'title': '宗门核验', 'pov': 'char_lead', 'characters': ['char_lead', 'char_other'],
                        'goal': '通过核验', 'consequence': '暂获信任',
                    },
                    'scene_card': {
                        'title': '宗门核验', 'pov': 'char_lead', 'characters': ['char_lead', 'char_other'],
                        'location': '外堂门廊', 'goal': '通过核验', 'conflict': '执事起疑',
                        'allowed_disclosure': '不点破底牌', 'disclosure_order': '先递令牌再问旧事',
                        'spatial_anchor': '门廊隔着竹帘能听清院中脚步声',
                    },
                    'pov_facts': [],
                    'required_extra_fields': [
                        {'card_kind': 'character', 'field_name': 'appellation_by_context', 'why': '区分称呼与场合'},
                        {'card_kind': 'character', 'field_name': '信息边界与情报来源', 'why': '控制知情范围'},
                        {'card_kind': 'chapter', 'field_name': 'payoff_checkpoints', 'why': '标注读者与主角回报'},
                        {'card_kind': 'scene', 'field_name': 'sensory_access_map', 'why': '空间遮挡与感官上限'},
                        {'card_kind': 'scene', 'field_name': 'truly_novel_unmapped_mechanic', 'why': '全新未覆盖结构测试'},
                    ],
                    'distilled_techniques': [
                        {
                            'title': '凭证替代口舌',
                            'craft_dimension': 'payoff_chain',
                            'scene_slot': 'confrontation',
                            'pattern_text': '质疑方提出核验点后，主角少作辩白直接交出可验证腰牌，借对方目光停顿外化态度转向。',
                        },
                    ],
                    'expression_contrasts': [
                        {
                            'category': 'dialogue_craft',
                            'title': '泄漏人名的坏卡',
                            'before_ai': '她鼓起勇气问执事。',
                            'after_craft': '“第七日。”庄晚汀说。小满拇指微动。',
                            'why_better': '应被蓝图人名过滤器拦截',
                        },
                        {
                            'category': 'scene_rendering',
                            'title': '仙侠跨语域串味坏卡',
                            'before_ai': '码头很热闹。',
                            'after_craft': '渡棚后有人报数，三枚班筹推到外埠船舱口。',
                            'why_better': '应被古风现代渡口串味过滤器拦截',
                        },
                        {
                            'category': 'dialogue_craft',
                            'title': '干净可复用仙侠卡',
                            'before_ai': '他很怀疑对方，直接质问身份。',
                            'after_craft': '“师兄闭关这许多年，偏连这桩事也没听过？”语气带着笑，视线却已扫向腰间令牌。',
                            'why_better': '笑里藏锋且零人名绑定',
                        },
                    ],
                }
                return SimpleNamespace(text=json.dumps(bp, ensure_ascii=False), finish_reason='complete')
            if idx == 2:
                # Step 3: Live sandbox replication MUST receive `model='gpt-test-real'`!
                assert kwargs.get('model') == 'gpt-test-real'
                return SimpleNamespace(text='外堂灯影微晃，来客抬手递过青铜腰牌，执事神色一滞，语气立时放缓三分。' * 4, finish_reason='complete')
            # Step 4: 8-dimension blind judge
            judge = {
                'overall_verdict': '复刻稿整体贴合仙侠语感与节奏。',
                'readiness_score': 88,
                'dimension_scores': [],
                'gaps': [],
                'expression_contrasts': [],
                'attitude_expressions': [],
            }
            return SimpleNamespace(text=json.dumps(judge, ensure_ascii=False), finish_reason='complete')

    excerpt = (
        '“师兄闭关多年，竟连外门新规也不晓得么？”那执事面上挂笑，话锋却暗藏试探。\n'
        '来客也不多言，反手自袖中取出一块青铜令牌搁在案上。执事眼角一扫，见印记不假，当下神色一敛，连忙赔笑换了称呼。\n'
    )
    with lib.connect() as conn:
        rep = run_reverse_probe(
            conn,
            excerpt_text=excerpt,
            genre_ids=['GENRE_XIANXIA'],
            scene_slot='confrontation',
            mode='deep',
            use_llm=True,
            provider=CapturingProvider(),
            model='gpt-test-real',
            params={'temperature': 0.3},
        )

    # 1) Deep mode actually invoked all 3 calls and passed `model` on replication call #2!
    assert len(seen_calls) == 3
    assert seen_calls[1]['kwargs'].get('model') == 'gpt-test-real'
    assert rep['replication_draft']
    assert rep['readiness_score'] == 88

    # 2) Already-covered fields filtered into `covered_extra_fields`, only genuinely unknown field kept in `schema_gaps`
    schema_gaps = rep['plumbing_audit']['schema_gaps']
    assert len(schema_gaps) == 1
    assert schema_gaps[0]['unsupported_fields'] == ['truly_novel_unmapped_mechanic']
    covered_names = {c['field_name'] for c in rep['plumbing_audit']['covered_extra_fields']}
    assert {'appellation_by_context', '信息边界与情报来源', 'payoff_checkpoints', 'sensory_access_map'} <= covered_names

    # 3) Polluted cards (leaked sandbox names & modern ferry-dock drift in Xianxia) were intercepted!
    gap_titles = [g['title'] for g in rep['gaps']]
    assert any('干净可复用仙侠卡' in t for t in gap_titles)
    assert not any('泄漏人名的坏卡' in t for t in gap_titles)
    assert not any('仙侠跨语域串味坏卡' in t for t in gap_titles)
    assert len(rep['plumbing_audit']['filtered_polluted_cards']) == 2


def test_auto_pipeline_bucket_routing_use_llm_eff_sandbox_drift_and_warehouse_audit(tmp_path: Path) -> None:
    # 1) classify_gap_bucket routes schema_or_plumbing_gap -> pipeline_gap (never pacing_hook_weak!)
    assert classify_gap_bucket({
        'bucket': 'schema_or_plumbing_gap',
        'title': 'character 卡片缺少反推所需字段：relationship_receipts',
        'detail': '列出关系往事',
    }) == 'pipeline_gap'
    assert classify_gap_bucket({
        'title': 'scene 卡片缺少反推所需字段：某全新字段',
        'detail': '缺少必要字段',
    }) == 'pipeline_gap'

    # 2) AutoPipelineManager.start_auto_reverse resolves _corpus_runtime() without UnboundLocalError
    called_flags: list[bool] = []

    class FakeSvc:
        def __init__(self, lib: LibraryService) -> None:
            self.lib = lib

        def connect(self):
            return self.lib.connect()

        def _corpus_runtime(self):
            return SimpleNamespace(model='fake-m', params={}), SimpleNamespace(name='fake')

        def run_reverse_queue_book(self, book_id: str, *, use_llm: bool = False, provider=None, model='', params=None):
            called_flags.append(bool(use_llm and provider is not None))
            with self.lib.connect() as conn:
                conn.execute("UPDATE reverse_queue_items SET status='done' WHERE book_id=?", (book_id,))
            return {'excerpts_tested': 1, 'gaps_found': 0}

    lib = LibraryService(tmp_path / 'ws_auto')
    lib.import_book_for_reverse({
        'title': '测试书',
        'filename': 'a.txt',
        'text': '第1章 起风\n' + ('青石山道微雨初歇，外门弟子缓步前行。\n' * 30),
    })
    mgr = AutoPipelineManager()
    mgr.start_auto_reverse(FakeSvc(lib), use_llm=True)
    deadline = time.time() + 10
    while time.time() < deadline and mgr.snapshot()['reverse']['running']:
        time.sleep(0.05)
    assert mgr.snapshot()['reverse']['failed'] == 0
    assert mgr.snapshot()['reverse']['succeeded'] == 1
    assert called_flags == [True]

    # 3) Layer 3 sandbox firewall blocks cross-era modern/port drift in Xianxia
    drift_rep = {
        'id': 'rp_drift',
        'genre_ids': ['GENRE_XIANXIA'],
        'excerpt_text': '修仙宗门片段',
        'gaps': [{
            'bucket': 'kb_or_craft_missing',
            'title': '凡人流·问炭价问到船钱',
            'detail': '把外埠船票根摊平',
            'promotable_attitude': {
                'lineage': 'affinity_tension',
                'name': '凡人流·问炭价问到船钱',
                'dialogue_channel': '先问炭价再问外埠船船钱',
                'action_channel': '把票根摊平',
            },
        }],
    }
    with lib.connect() as conn:
        t1 = ingest_probe_report_into_clusters(conn, drift_rep, book_id='b1', book_title='书一')
        ingest_probe_report_into_clusters(conn, {**drift_rep, 'id': 'rp_drift2'}, book_id='b2', book_title='书二')
        opt = optimize_and_verify_clusters(conn, require_cross_book=True, cluster_id=t1[0]['id'])
    assert opt['blocked_count'] == 1
    assert opt['clusters'][0]['status'] == 'conflict_blocked'

    # 4) audit_and_clean_reverse_warehouse removes covered schema noise & polluted cards while keeping clean craft
    clean_rep = {
        'id': 'rp_mix',
        'genre_ids': ['GENRE_XIANXIA'],
        'excerpt_text': '宗门核验片段',
        'gaps': [
            {
                'bucket': 'schema_or_plumbing_gap',
                'title': 'character 卡片缺少反推所需字段：appellation_by_context',
                'detail': '称呼落差',
            },
            {
                'bucket': 'schema_or_plumbing_gap',
                'title': 'chapter 卡片缺少反推所需字段：survival_ledger',
                'detail': '穷村口粮账本',
            },
            {
                'bucket': 'kb_or_craft_missing',
                'title': '反推提炼技法：凭证替代口舌',
                'detail': '让质疑方提出具体核验点，主角少作辩白直接出示腰牌。',
            },
        ],
    }
    with lib.connect() as conn:
        ingest_probe_report_into_clusters(conn, clean_rep, book_id='b3', book_title='书三')
        audit = audit_and_clean_reverse_warehouse(conn, dry_run=False)
    assert len(audit['removed_schema_covered']) >= 1
    assert len(audit['removed_schema_overfit']) >= 1
    assert len(audit['removed_polluted_cards']) >= 1
    assert audit['kept_count'] == 1
