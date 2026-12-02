"""Per-Combo Lockable Production Playbook Engine (Product Mold × 6-Step BOM × QA Rubric).

Every 5-layer precise combo (`combo_id`: channel + up to 3 pure atomic types + fixed tropes)
is treated as an independent novel product with its own lockable production template:
  1. `product_dna`   — channel positioning, core reader promise, genre-specific payoff formula,
                       emotion/tension engine, and anti-drift redlines (zero male/female conflict!).
  2. `pillar_mold`   — combo-strict 4-pillar craft mold (`world`, `cast`, `plot_pacing`, `voice`)
                       with exact-combo fingerprint bindings.
  3. `step_slots`    — 6-step assembly-line BOM (`book_outline`, `story_cards`, `volume_outline`,
                       `chapter_card`, `draft_chapter`, `review_and_update`) showing exactly which
                       methods, techniques, atlas, attitudes, expressions, excerpts & modules belong
                       to each station for this exact `combo_id`.
  4. `qa_rubric`     — Step-6 independent reviewer checklist tailored to this product type.
  5. `locked`        — When locked (`locked=1`), new novels of this combo reliably reuse the exact
                       frozen template; subsequent decomposed/reverse books NEVER silently overwrite
                       a locked template — instead the UI flags `has_newer_materials=True` so the
                       author can inspect & explicitly merge into `vN+1`.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import sqlite3
from typing import Any

from nw.studio.library_util import encode, timestamp

COMBO_PLAYBOOK_SCHEMA = '''
CREATE TABLE IF NOT EXISTS combo_playbooks (
 combo_id TEXT PRIMARY KEY,
 version INTEGER NOT NULL DEFAULT 1,
 locked INTEGER NOT NULL DEFAULT 0,
 locked_at TEXT NOT NULL DEFAULT '',
 product_dna_json TEXT NOT NULL DEFAULT '{}',
 pillar_mold_json TEXT NOT NULL DEFAULT '{}',
 step_slots_json TEXT NOT NULL DEFAULT '{}',
 qa_rubric_json TEXT NOT NULL DEFAULT '{}',
 source_stamp TEXT NOT NULL DEFAULT '',
 updated_at TEXT NOT NULL);
'''

SIX_STEP_ORDER: tuple[tuple[str, str], ...] = (
    ('book_outline', '1. 定方向与书纲'),
    ('story_cards', '2. 世界卡与人物卡'),
    ('volume_outline', '3. 卷纲与节奏表'),
    ('chapter_card', '4. 章节卡施工图'),
    ('draft_chapter', '5. 正文写作'),
    ('review_and_update', '6. 审稿与卡片回写'),
)

# ── Trope / Atomic-Type Product DNA Rules (Zero Cross-Genre Bias) ────────────

_ROMANCE_TROPES = frozenset({
    'TR_TIANCHONG', 'TR_XIANHUN', 'TR_HUOZANG', 'TR_POJING', 'TR_MENGBAO', 'TR_TUANCHONG',
})
_COURT_SCHEME_TROPES = frozenset({
    'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_QUANMOU', 'TR_QIANJIN', 'TR_NUEZHA', 'TR_DANVZHU', 'TR_MAJIA',
})
_CULTIVATION_TROPES = frozenset({
    'TR_FANREN', 'TR_SHENGJI', 'TR_GOUDAO', 'TR_WUDI', 'TR_FEICHAI', 'TR_NIXI',
    'TR_ZONGMEN', 'TR_JIAZU', 'TR_YUSHOU', 'TR_XUEYUAN',
})
_MYSTERY_TROPES = frozenset({'TR_TANAN', 'TR_GUITAN', 'TR_WUXIAN'})
_SLICE_BUILD_TROPES = frozenset({
    'TR_ZHONGTIAN', 'TR_JIJIAN', 'TR_JINGSHANG', 'TR_JINGYING', 'TR_TUNHUO', 'TR_KEJU', 'TR_NAIBA',
})
_URBAN_CAREER_TROPES = frozenset({
    'TR_SHENHAO', 'TR_ZHUIXU', 'TR_SHENYI', 'TR_JIANBAO', 'TR_SHANGZHAN',
})
_SYSTEM_TROPES = frozenset({'TR_XITONG', 'TR_QIANDAO', 'TR_MONI'})
_WAR_CONQUEST_TROPES = frozenset({'TR_ZHENGBA'})

_FANTASY_ATOMS = frozenset({
    'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_WUXIA', 'AT_GUDIAN_XX', 'AT_YISHI', 'AT_DONGFANG_XH', 'AT_GAOWU',
})
_ROMANCE_ATOMS = frozenset({'AT_YANQING', 'AT_XIAOYUAN', 'AT_HAOMEN', 'AT_YULEQUAN'})
_MYSTERY_ATOMS = frozenset({'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'})
_ANCIENT_ATOMS = frozenset({'AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_GONGTING', 'AT_WUXIA'})
_MODERN_ATOMS = frozenset({'AT_DUSHI', 'AT_ZHICHANG', 'AT_NIANDAI', 'AT_XIAOYUAN', 'AT_HAOMEN', 'AT_YULEQUAN', 'AT_DIANJING', 'AT_TIYU'})
_SCIFI_ATOMS = frozenset({'AT_KEHUAN', 'AT_MOSHI', 'AT_SAIBO', 'AT_XINGJI'})


def ensure_combo_playbook_table(conn: sqlite3.Connection) -> None:
    conn.executescript(COMBO_PLAYBOOK_SCHEMA)


def compute_combo_source_stamp(assets: dict[str, Any] | None) -> str:
    """Stable digest of a combo's current approved assets to detect newer material arrivals."""
    if not isinstance(assets, dict):
        return ''
    sig = {
        'books': sorted(str(b.get('id') or '') for b in (assets.get('books') or ()) if isinstance(b, dict)),
        'methods': sorted(f"{m.get('id')}:{m.get('version')}" for m in (assets.get('methods') or ()) if isinstance(m, dict)),
        'techniques': sorted(str(t.get('id') or '') for t in (assets.get('techniques') or ()) if isinstance(t, dict)),
        'fingerprints': sorted(str(f.get('id') or '') for f in (assets.get('fingerprints') or ()) if isinstance(f, dict)),
        'atlas': sorted(str(a.get('id') or '') for a in (assets.get('atlas') or ()) if isinstance(a, dict)),
        'attitudes': sorted(str(a.get('id') or '') for a in (assets.get('attitudes') or ()) if isinstance(a, dict)),
        'expressions': sorted(str(e.get('id') or '') for e in (assets.get('expressions') or ()) if isinstance(e, dict)),
        'excerpts': sorted(str(x.get('id') or '') for x in (assets.get('excerpts') or ()) if isinstance(x, dict)),
        'concepts_count': int((assets.get('counts') or {}).get('concepts') or 0),
    }
    return hashlib.sha256(encode(sig).encode('utf-8')).hexdigest()[:16]


def compile_product_dna(combo_profile: dict[str, Any], assets: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Deterministically compile `(product_dna, qa_rubric)` from a 5-layer combo profile and its own assets."""
    channel = str(combo_profile.get('channel') or 'male')
    main_type = str(combo_profile.get('main_type') or '')
    sub_types = list(combo_profile.get('sub_types') or ())
    tropes = list(combo_profile.get('tropes') or ())
    atoms = {main_type, *sub_types}
    trope_set = set(tropes)
    label = str(combo_profile.get('label') or combo_profile.get('id') or '')
    trope_names = [str(x) for x in (combo_profile.get('trope_names') or ()) if x]

    redlines: list[str] = []
    qa_checks: list[str] = []

    if channel == 'female':
        channel_pos = '女频独立赛道：以情感张力、人物关系拉扯、大女主主体判断与高情绪价值为核心驱动。'
        redlines.append('严禁生搬男频数值升级或暴力打脸公式，冲淡女频情感张力与人物关系质感。')
    else:
        channel_pos = '男频独立赛道：以主角主动破局、清晰目标与因果推演、实力/格局跃升与爽点兑现为核心驱动。'
        redlines.append('严禁拖沓水字数或让主角丧失主体决断力，所有破局须立在清晰因果与代价之上。')

    # Pick primary payoff formula & emotion engine strictly matching this combo!
    if (channel == 'female' and (trope_set & _ROMANCE_TROPES or main_type == 'AT_YANQING')) and not (trope_set & _MYSTERY_TROPES):
        if 'TR_HUOZANG' in trope_set or 'TR_POJING' in trope_set:
            payoff_formula = '前情执念与误解张力 → 女主清醒抽身与对方后悔失控反差 → 诚意代价偿还与情感重燃名场面'
            emotion_engine = '拉扯虐甜交替：清醒克制 → 戳心试探 → 追悔破防 → 关系重建'
        elif 'TR_TIANCHONG' in trope_set or 'TR_XIANHUN' in trope_set or 'TR_TUANCHONG' in trope_set or 'TR_MENGBAO' in trope_set:
            payoff_formula = '身份/性格反差碰撞 → 细节偏爱、护短拉扯与心动名场面 → 关系实质升温与高甜情绪落袋'
            emotion_engine = '轻甜高张力：误会/反差撩拨 → 眼神与微动作心动 → 偏爱兑现 → 余韵钩子'
        else:
            payoff_formula = '关系位阶与秘密张力 → 双向试探与情绪拉扯交锋 → 心意推进或立场反转名场面'
            emotion_engine = '情感与剧情双线并进：蓄势试探 → 情感击穿 → 关系位移 → 新悬念'
        reader_promise = f"围绕「{label}」兑现高辨识度人设化学反应、自然不油腻的情感拉扯与主角独立主体性。"
        redlines.append('严禁油腻霸总说教、强行雌竞降智或让女主沦为等待拯救的被动工具人。')
        qa_checks.extend([
            '核验核心人物之间的互动拉扯、心动/护短或反差名场面是否当场演实，情绪递进是否自然不生硬。',
            '核验女主主体判断力与人设辨识度，杜绝套用男频打脸模板或油腻台词。',
        ])
    elif trope_set & _MYSTERY_TROPES or (atoms & _MYSTERY_ATOMS):
        payoff_formula = '异常疑点/规则禁区前置 → 线索公平投放与试探排雷 → 逻辑收口反转真相并抛更深谜团'
        emotion_engine = '悬疑压迫波浪：诡异兆头 → 推理试错与危险逼近 → 破局证伪 → 细思极恐余波'
        reader_promise = f"围绕「{label}」兑现严密因果推理、规则压迫感与合乎前文伏笔的反转惊喜。"
        redlines.append('严禁凭空机械降神破案或隐藏关键推理前提，必须保持线索公平与规则自洽。')
        qa_checks.extend([
            '核验异常规则、作案/事件逻辑与线索链条是否严密自洽，反转是否在前文有合理伏笔。',
            '核验紧张压迫感与信息逐层揭晓节奏，杜绝强行降智或凭空开天眼。',
        ])
    elif trope_set & _COURT_SCHEME_TROPES or 'AT_GONGTING' in atoms:
        payoff_formula = '礼法位阶与多方利益设局 → 暗线借力、话语机锋与信息差试探 → 当场破局翻盘并改写格局'
        emotion_engine = '隐忍博弈波浪：暗流试探 → 借势反制 → 撕破伪装/夺回体面与实权 → 新一轮暗线'
        reader_promise = f"围绕「{label}」兑现高智商权谋/宅斗交锋、身份礼法质感与步步为营的翻盘爽感。"
        redlines.append('权谋/宅斗必须讲礼法分寸、证据链与利益制衡，严禁反派无脑当众自爆。')
        qa_checks.extend([
            '核验礼法分寸、各方利益算计与证据闭环是否立得住，反派智商是否在线。',
            '核验话语机锋与反制爽感是否当场演实，避免空喊权谋口号。',
        ])
    elif (atoms & _FANTASY_ATOMS) or (trope_set & _CULTIVATION_TROPES):
        if 'TR_FANREN' in trope_set or 'TR_GOUDAO' in trope_set:
            payoff_formula = '资源稀缺/位阶受压 → 稳健隐忍布局与信息差算计 → 破局获利落袋 + 实力/认知差外化'
            emotion_engine = '稳健蓄压波浪：风险评估 → 低调设伏 → 精准反杀收割 → 藏锋冷却与新格局'
            redlines.append('严禁无成本白送突破或让稳健主角无脑高调挑衅，必须守住资源稀缺与境界硬代价。')
        elif 'TR_WUDI' in trope_set:
            payoff_formula = '世俗轻视或危机压顶 → 轻描淡写亮出降维底牌 → 旁人认知颠覆与格局震撼兑现'
            emotion_engine = '反差降维波浪：平静铺垫 → 旁人误判 → 干脆利落碾压破局 → 震动余波'
            redlines.append('无敌流重在反差张力与旁人视角映衬，严禁写成毫无情绪起伏的流水账秒杀。')
        else:
            payoff_formula = '硬门槛受阻或对手压迫 → 主角凭眼界、筹码或代价突破破局 → 实力/资源/话语权实利落袋'
            emotion_engine = '升级破局波浪：压力蓄势 → 筹谋博弈 → 爆发兑现 → 战后盘点与新地图钩子'
            redlines.append('严禁战力崩坏或未铺垫外挂机械降神，每次晋升与破局须体现清晰规则边界。')
        reader_promise = f"围绕「{label}」兑现清晰的体系进阶感、资源博弈真实度与主角亲手挣得的破局爽感。"
        qa_checks.extend([
            '核验力量体系上限、资源消耗与代价守恒是否严格自洽，无凭空拔高或战力崩坏。',
            '核验核心破局是否由主角凭谋划/代价亲手挣得，战利品与认知差反馈是否落袋。',
        ])
    elif trope_set & _SLICE_BUILD_TROPES:
        payoff_formula = '具体生存/经营缺口 → 巧思实操与细节落地 → 产出增长、口碑发酵与生活/领地肉眼可见变好'
        emotion_engine = '养成治愈波浪：现实痛点 → 动手改良与小试牛刀 → 丰收/盈利实感 → 下阶段扩张期待'
        reader_promise = f"围绕「{label}」兑现扎实的种田/经营/基建实操细节与一步步攒起家业的获得感。"
        redlines.append('严禁空喊经营口号跳过实操细节，严禁脱离时代与现实约束凭空变出超时代产物。')
        qa_checks.extend([
            '核验经营/基建/种田的实操细节、成本产出与阶段性收获是否扎实可感。',
            '核验日常烟火气与邻里/伙伴口碑反馈是否自然，避免流水账记账。',
        ])
    elif atoms & _SCIFI_ATOMS:
        payoff_formula = '硬核生存/技术规则高压约束 → 智谋推演与极限操作破局 → 生存筹码扩张与宏大世界观展开'
        emotion_engine = '高压推演波浪：危机倒计时 → 规则利用与搏命决策 → 险胜落袋 → 更大尺度悬念'
        reader_promise = f"围绕「{label}」兑现硬核规则一致性、危机压迫感与理性推演破局的震撼感。"
        redlines.append('严禁科幻/末世规则前后矛盾或偷换为玄幻修仙逻辑。')
        qa_checks.extend([
            '核验科技/末世/规则设定是否前后一致，危机解法是否合乎硬约束。',
        ])
    elif atoms & _ANCIENT_ATOMS or (trope_set & _WAR_CONQUEST_TROPES):
        payoff_formula = '时代制度与势力格局约束 → 谋略布局、实务破题或战局筹算 → 声望、实权或局势实质推进'
        emotion_engine = '格局推演波浪：困境入局 → 借势破冰 → 实绩震动各方 → 更高层博弈展开'
        reader_promise = f"围绕「{label}」兑现古风/历史制度质感、严谨权谋战局与时代风云推进感。"
        redlines.append('严禁现代网络热词出戏，严禁无视古代官制礼法、交通通讯与后勤约束。')
        qa_checks.extend([
            '核验古代语体、官制礼法与后勤/信息传递约束是否可信，杜绝现代口语出戏。',
        ])
    else:
        # Urban / Workplace / Career / Entertainment / Youth / General
        payoff_formula = '现实困境或行业信息差 → 主角凭专业眼界、人情洞察或巧妙布局破题 → 口碑/实利/关系实质跃升'
        emotion_engine = '现实张力波浪：职场/生活压力 → 精准反制与实力证明 → 众人改观与实利落袋 → 新目标钩子'
        reader_promise = f"围绕「{label}」兑现贴地气的现实质感、专业爽点与鲜活人物关系推进。"
        redlines.append('严禁引入超自然修仙术语或悬浮失真的伪行业逻辑。')
        qa_checks.extend([
            '核验现实行业/生活细节质感与破局手段的可信度，杜绝悬浮爽文与套路降智。',
        ])

    # Add system / trope-specific refinements cleanly
    if trope_set & _SYSTEM_TROPES or 'AT_XITONG' in atoms:
        qa_checks.append('核验系统/签到/模拟规则是否清晰克制，系统只做杠杆不抢主角自主思考高光。')
        redlines.append('系统面板必须简洁有代价边界，严禁让系统替主角包办一切剥夺主角主体性。')
    if 'TR_MAJIA' in trope_set:
        qa_checks.append('核验马甲/暗身份知情隔离是否严密，掉马前奏与反差反馈是否给足悬念。')

    # Never leak supernatural terms into pure realistic/modern/ancient non-fantasy books
    if not (atoms & _FANTASY_ATOMS) and not (atoms & _SCIFI_ATOMS) and 'AT_LINGYI' not in atoms and 'AT_YOUXI' not in atoms:
        redlines.append('本题材属非超凡世界观，严禁混入灵气、筑基、法宝、阵法等异类词汇。')

    # Fold this exact combo's own decomposed concept & technique anti-drift cues if available
    if isinstance(assets, dict):
        ck = assets.get('concept_knowledge') if isinstance(assets.get('concept_knowledge'), dict) else {}
        for cue in (ck.get('anti_drift_cues') or ())[:2]:
            ctxt = str(cue or '').strip()[:110]
            if ctxt and len(redlines) < 6 and ctxt not in redlines:
                redlines.append(ctxt)
        for tc in (assets.get('techniques') or ())[:3]:
            if isinstance(tc, dict) and tc.get('boundary_text'):
                btxt = str(tc['boundary_text']).strip()[:110]
                if btxt and len(redlines) < 6 and btxt not in redlines:
                    redlines.append(btxt)

    product_dna = {
        'combo_id': str(combo_profile.get('id') or ''),
        'combo_label': label,
        'channel': channel,
        'channel_positioning': channel_pos,
        'tropes_focus': ' / '.join(trope_names) if trope_names else label,
        'reader_promise': reader_promise,
        'core_payoff_formula': payoff_formula,
        'emotion_engine': emotion_engine,
        'anti_drift_redlines': list(dict.fromkeys(redlines))[:6],
    }
    qa_rubric = {
        'rubric_title': f'{label} · 专属审稿质检尺',
        'checks': list(dict.fromkeys(qa_checks))[:5],
        'forbidden_drift': list(dict.fromkeys(redlines))[:5],
    }
    return product_dna, qa_rubric


def compile_step_slots(assets: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Assemble this exact combo's assets into 6 assembly-line station BOM slots."""
    a = assets if isinstance(assets, dict) else {}
    methods = [m for m in (a.get('methods') or ()) if isinstance(m, dict)]
    techniques = [t for t in (a.get('techniques') or ()) if isinstance(t, dict)]
    fingerprints = [f for f in (a.get('fingerprints') or ()) if isinstance(f, dict)]
    atlas = [x for x in (a.get('atlas') or ()) if isinstance(x, dict)]
    attitudes = [x for x in (a.get('attitudes') or ()) if isinstance(x, dict)]
    expressions = [x for x in (a.get('expressions') or ()) if isinstance(x, dict)]
    excerpts = [x for x in (a.get('excerpts') or ()) if isinstance(x, dict)]

    slots: dict[str, dict[str, Any]] = {}
    for step_id, step_title in SIX_STEP_ORDER:
        st_methods = [m for m in methods if step_id in (m.get('stages') or ())]
        st_techs = [t for t in techniques if step_id in (t.get('target_steps') or ())]
        items: list[dict[str, str]] = []
        counts: dict[str, int] = {}

        if st_methods:
            counts['methods'] = len(st_methods)
            for m in st_methods[:4]:
                items.append({'kind': 'method', 'id': str(m.get('id') or ''), 'title': str(m.get('title') or ''), 'summary': ''})
        if st_techs:
            counts['techniques'] = len(st_techs)
            for t in st_techs[:5]:
                items.append({
                    'kind': 'technique',
                    'id': str(t.get('id') or ''),
                    'title': str(t.get('title') or ''),
                    'summary': str(t.get('pattern_text') or '')[:120],
                })

        if step_id == 'book_outline':
            plot_fps = [f for f in fingerprints if f.get('domain') == 'plot_pacing']
            if plot_fps:
                counts['fingerprints'] = len(plot_fps)
                for fp in plot_fps[:2]:
                    items.append({'kind': 'fingerprint', 'id': str(fp.get('id') or ''), 'title': str(fp.get('title') or ''), 'summary': '剧情节奏基座指纹'})
        elif step_id == 'story_cards':
            wc_fps = [f for f in fingerprints if f.get('domain') in ('world', 'cast')]
            if wc_fps:
                counts['fingerprints'] = len(wc_fps)
                for fp in wc_fps[:2]:
                    items.append({'kind': 'fingerprint', 'id': str(fp.get('id') or ''), 'title': str(fp.get('title') or ''), 'summary': f"{fp.get('domain')}基座指纹"})
            if atlas:
                counts['atlas'] = len(atlas)
                for al in atlas[:4]:
                    items.append({'kind': 'atlas', 'id': str(al.get('id') or ''), 'title': str(al.get('title') or ''), 'summary': str(al.get('leverage_root') or '')[:90]})
            ck = a.get('concept_knowledge') if isinstance(a.get('concept_knowledge'), dict) else {}
            if ck.get('has_concepts'):
                c_total = sum(len(ck.get(k) or ()) for k in ('public_canon_reusables', 'item_mechanics', 'power_factions', 'role_archetypes', 'anti_drift_cues'))
                if c_total:
                    counts['concepts'] = c_total
                    items.append({'kind': 'concept', 'id': 'type_concepts', 'title': f'类型概念知识（{c_total}条）', 'summary': str(ck.get('prompt_summary') or '')[:90]})
        elif step_id == 'volume_outline':
            plot_fps = [f for f in fingerprints if f.get('domain') == 'plot_pacing']
            if plot_fps:
                counts['fingerprints'] = len(plot_fps)
        elif step_id == 'chapter_card':
            plot_fps = [f for f in fingerprints if f.get('domain') == 'plot_pacing']
            if plot_fps:
                counts['fingerprints'] = len(plot_fps)
        elif step_id == 'draft_chapter':
            v_fps = [f for f in fingerprints if f.get('domain') == 'voice']
            if v_fps:
                counts['fingerprints'] = len(v_fps)
                for fp in v_fps[:2]:
                    items.append({'kind': 'fingerprint', 'id': str(fp.get('id') or ''), 'title': str(fp.get('title') or ''), 'summary': '语感规范指纹'})
            if expressions:
                counts['expressions'] = len(expressions)
                for ex in expressions[:4]:
                    items.append({'kind': 'expression', 'id': str(ex.get('id') or ''), 'title': str(ex.get('title') or ''), 'summary': str(ex.get('after_craft') or '')[:90]})
            if attitudes:
                counts['attitudes'] = len(attitudes)
                for at in attitudes[:4]:
                    items.append({'kind': 'attitude', 'id': str(at.get('id') or ''), 'title': str(at.get('name') or ''), 'summary': str(at.get('trigger_cognition') or at.get('dialogue_channel') or at.get('action_channel') or '')[:80]})
            if excerpts:
                counts['excerpts'] = len(excerpts)
                for xv in excerpts[:2]:
                    items.append({'kind': 'excerpt', 'id': str(xv.get('id') or ''), 'title': str(xv.get('scene_function') or '三检实文'), 'summary': str(xv.get('excerpt_text') or xv.get('preview') or xv.get('learn_what') or '')[:90]})
        elif step_id == 'review_and_update':
            if fingerprints:
                counts['fingerprints'] = len(fingerprints)

        slots[step_id] = {
            'step_id': step_id,
            'title': step_title,
            'ready': bool(items or counts),
            'counts': counts,
            'items': items[:8],
        }
    return slots


def compile_pillar_mold(library: Any, combo_profile: dict[str, Any], assets: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compile combo-strict 4-pillar mold (`world`, `cast`, `plot_pacing`, `voice`)."""
    from nw.craft_specs import auto_select_craft_profiles
    legacy_types = list(combo_profile.get('legacy_type_ids') or ())
    cid = str(combo_profile.get('id') or '')
    profiles = auto_select_craft_profiles(legacy_types, library=library, combo_id=cid or None)
    # Attach exact-combo fingerprint IDs from assets if present
    fps = [f for f in ((assets or {}).get('fingerprints') or ()) if isinstance(f, dict)]
    for dom in ('world', 'cast', 'plot_pacing', 'voice'):
        dom_fps = [str(f['id']) for f in fps if f.get('domain') == dom and f.get('id')][:2]
        if dom in profiles:
            profiles[dom]['fingerprint_ids'] = dom_fps
    return profiles


def _load_combo_and_assets(library: Any, combo_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    detail = library.get_combo(combo_id)
    assets = detail.get('assets') if isinstance(detail.get('assets'), dict) else {}
    profile = {k: v for k, v in detail.items() if k != 'assets'}
    return profile, assets


def get_combo_playbook(library: Any, combo_id: str) -> dict[str, Any]:
    """Read or dynamically compile the Playbook for an exact `combo_id`.

    - Locked playbooks (`locked=1`) return the exact frozen snapshot untouched and report
      `has_newer_materials=True` when newer combo assets have arrived since locking.
    - Unlocked playbooks stay synced with live combo assets while preserving any saved DNA/QA edits.
    """
    cid = str(combo_id or '').strip()
    if not cid:
        raise ValueError('请提供有效的精准组合 ID')
    profile, assets = _load_combo_and_assets(library, cid)
    live_stamp = compute_combo_source_stamp(assets)
    auto_dna, auto_qa = compile_product_dna(profile, assets)
    auto_slots = compile_step_slots(assets)
    auto_mold = compile_pillar_mold(library, profile, assets)

    with library.connect() as conn:
        ensure_combo_playbook_table(conn)
        row = conn.execute('SELECT * FROM combo_playbooks WHERE combo_id=?', (cid,)).fetchone()

    if row is None:
        ready_steps = sum(1 for s in auto_slots.values() if s.get('ready'))
        return {
            'combo_id': cid,
            'combo_profile': profile,
            'version': 1,
            'saved': False,
            'locked': False,
            'locked_at': '',
            'product_dna': auto_dna,
            'pillar_mold': auto_mold,
            'step_slots': auto_slots,
            'qa_rubric': auto_qa,
            'ready_steps': ready_steps,
            'total_steps': len(SIX_STEP_ORDER),
            'source_stamp': live_stamp,
            'live_source_stamp': live_stamp,
            'has_newer_materials': False,
            'asset_counts': dict(assets.get('counts') or {}),
            'updated_at': '',
        }

    saved_locked = bool(row['locked'])
    saved_dna = json.loads(row['product_dna_json'] or '{}') or auto_dna
    saved_mold = json.loads(row['pillar_mold_json'] or '{}') or auto_mold
    saved_slots = json.loads(row['step_slots_json'] or '{}') or auto_slots
    saved_qa = json.loads(row['qa_rubric_json'] or '{}') or auto_qa
    saved_stamp = str(row['source_stamp'] or '')

    if saved_locked:
        # Strict immutability guarantee: NEVER overwrite a locked template automatically!
        eff_slots = saved_slots
        eff_mold = saved_mold
        has_newer = bool(live_stamp and saved_stamp and live_stamp != saved_stamp)
    else:
        eff_slots = auto_slots
        eff_mold = {**auto_mold, **{k: v for k, v in saved_mold.items() if isinstance(v, dict)}}
        has_newer = False

    ready_steps = sum(1 for s in eff_slots.values() if isinstance(s, dict) and s.get('ready'))
    return {
        'combo_id': cid,
        'combo_profile': profile,
        'version': int(row['version'] or 1),
        'saved': True,
        'locked': saved_locked,
        'locked_at': str(row['locked_at'] or ''),
        'product_dna': {**auto_dna, **saved_dna},
        'pillar_mold': eff_mold,
        'step_slots': eff_slots,
        'qa_rubric': {**auto_qa, **saved_qa},
        'ready_steps': ready_steps,
        'total_steps': len(SIX_STEP_ORDER),
        'source_stamp': saved_stamp or live_stamp,
        'live_source_stamp': live_stamp,
        'has_newer_materials': has_newer,
        'asset_counts': dict(assets.get('counts') or {}),
        'updated_at': str(row['updated_at'] or ''),
    }


def _clean_str_list(val: Any, *, max_items: int = 8, max_len: int = 240) -> list[str]:
    if isinstance(val, str):
        val = [ln.strip() for ln in val.splitlines() if ln.strip()]
    if not isinstance(val, list):
        return []
    out: list[str] = []
    for item in val:
        txt = str(item or '').strip()[:max_len]
        if txt and txt not in out:
            out.append(txt)
        if len(out) >= max_items:
            break
    return out


def save_combo_playbook(library: Any, combo_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Save author customizations and/or toggle lock state on a combo's exclusive Playbook."""
    if not isinstance(body, dict):
        raise ValueError('专属写作模板参数必须是对象')
    current = get_combo_playbook(library, combo_id)
    cid = current['combo_id']
    dna = deepcopy(current['product_dna'])
    qa = deepcopy(current['qa_rubric'])
    mold = deepcopy(current['pillar_mold'])
    slots = deepcopy(current['step_slots'])

    if isinstance(raw_dna := body.get('product_dna'), dict):
        for k in ('channel_positioning', 'reader_promise', 'core_payoff_formula', 'emotion_engine', 'tropes_focus'):
            if k in raw_dna and isinstance(raw_dna[k], str):
                dna[k] = raw_dna[k].strip()[:360]
        if 'anti_drift_redlines' in raw_dna:
            dna['anti_drift_redlines'] = _clean_str_list(raw_dna['anti_drift_redlines'], max_items=8, max_len=200)

    if isinstance(raw_qa := body.get('qa_rubric'), dict):
        if 'rubric_title' in raw_qa and isinstance(raw_qa['rubric_title'], str):
            qa['rubric_title'] = raw_qa['rubric_title'].strip()[:120]
        if 'checks' in raw_qa:
            qa['checks'] = _clean_str_list(raw_qa['checks'], max_items=8, max_len=220)
        if 'forbidden_drift' in raw_qa:
            qa['forbidden_drift'] = _clean_str_list(raw_qa['forbidden_drift'], max_items=8, max_len=200)

    if isinstance(raw_mold := body.get('pillar_mold'), dict):
        for dom in ('world', 'cast', 'plot_pacing', 'voice'):
            if isinstance(raw_mold.get(dom), dict):
                mold[dom] = {**(mold.get(dom) or {}), **raw_mold[dom]}

    next_locked = bool(body['locked']) if 'locked' in body else current['locked']
    now = timestamp()
    next_version = (int(current['version']) + 1) if current['saved'] else 1
    locked_at = now if (next_locked and not current['locked']) else (current['locked_at'] if next_locked else '')
    stamp = current['live_source_stamp'] if (not current['locked'] or body.get('sync_materials')) else current['source_stamp']

    with library.connect() as conn:
        ensure_combo_playbook_table(conn)
        conn.execute(
            '''INSERT INTO combo_playbooks
               (combo_id, version, locked, locked_at, product_dna_json, pillar_mold_json, step_slots_json, qa_rubric_json, source_stamp, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(combo_id) DO UPDATE SET
                 version=excluded.version,
                 locked=excluded.locked,
                 locked_at=excluded.locked_at,
                 product_dna_json=excluded.product_dna_json,
                 pillar_mold_json=excluded.pillar_mold_json,
                 step_slots_json=excluded.step_slots_json,
                 qa_rubric_json=excluded.qa_rubric_json,
                 source_stamp=excluded.source_stamp,
                 updated_at=excluded.updated_at''',
            (
                cid, next_version, 1 if next_locked else 0, locked_at,
                encode(dna), encode(mold), encode(slots), encode(qa),
                stamp, now,
            ),
        )
    return get_combo_playbook(library, cid)


def refresh_combo_playbook(library: Any, combo_id: str) -> dict[str, Any]:
    """Explicitly merge newly arrived combo assets into a Playbook (bumping version to vN+1,
    preserving author custom DNA/QA edits and lock state)."""
    current = get_combo_playbook(library, combo_id)
    cid = current['combo_id']
    profile, assets = _load_combo_and_assets(library, cid)
    live_stamp = compute_combo_source_stamp(assets)
    fresh_slots = compile_step_slots(assets)
    fresh_mold = compile_pillar_mold(library, profile, assets)
    # Keep custom base_id/knobs if author locked them, refresh exact-combo fingerprint_ids
    merged_mold = deepcopy(current['pillar_mold'])
    for dom in ('world', 'cast', 'plot_pacing', 'voice'):
        if dom not in merged_mold or not isinstance(merged_mold[dom], dict):
            merged_mold[dom] = fresh_mold.get(dom, {})
        elif dom in fresh_mold:
            merged_mold[dom]['fingerprint_ids'] = fresh_mold[dom].get('fingerprint_ids', [])

    now = timestamp()
    next_version = (int(current['version']) + 1) if current['saved'] else 1
    with library.connect() as conn:
        ensure_combo_playbook_table(conn)
        conn.execute(
            '''INSERT INTO combo_playbooks
               (combo_id, version, locked, locked_at, product_dna_json, pillar_mold_json, step_slots_json, qa_rubric_json, source_stamp, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(combo_id) DO UPDATE SET
                 version=excluded.version,
                 pillar_mold_json=excluded.pillar_mold_json,
                 step_slots_json=excluded.step_slots_json,
                 source_stamp=excluded.source_stamp,
                 updated_at=excluded.updated_at''',
            (
                cid, next_version, 1 if current['locked'] else 0, current['locked_at'] or (now if current['locked'] else ''),
                encode(current['product_dna']), encode(merged_mold), encode(fresh_slots), encode(current['qa_rubric']),
                live_stamp, now,
            ),
        )
    return get_combo_playbook(library, cid)


def freeze_playbook_snapshot(playbook: dict[str, Any] | None) -> dict[str, Any] | None:
    """Produce a compact, project-card-ready snapshot of a Combo Playbook."""
    if not isinstance(playbook, dict) or not playbook.get('combo_id'):
        return None
    dna = playbook.get('product_dna') if isinstance(playbook.get('product_dna'), dict) else {}
    qa = playbook.get('qa_rubric') if isinstance(playbook.get('qa_rubric'), dict) else {}
    slots = playbook.get('step_slots') if isinstance(playbook.get('step_slots'), dict) else {}
    compact_slots = {}
    for st_id, _ in SIX_STEP_ORDER:
        st = slots.get(st_id) if isinstance(slots.get(st_id), dict) else {}
        compact_slots[st_id] = {
            'ready': bool(st.get('ready')),
            'counts': dict(st.get('counts') or {}),
            'top_titles': [str(it.get('title') or '') for it in (st.get('items') or ())[:4] if isinstance(it, dict) and it.get('title')],
        }
    return {
        'combo_id': str(playbook['combo_id']),
        'version': int(playbook.get('version') or 1),
        'locked': bool(playbook.get('locked')),
        'product_dna': {
            'combo_label': str(dna.get('combo_label') or ''),
            'channel': str(dna.get('channel') or ''),
            'channel_positioning': str(dna.get('channel_positioning') or ''),
            'reader_promise': str(dna.get('reader_promise') or ''),
            'core_payoff_formula': str(dna.get('core_payoff_formula') or ''),
            'emotion_engine': str(dna.get('emotion_engine') or ''),
            'anti_drift_redlines': list(dna.get('anti_drift_redlines') or ())[:5],
        },
        'qa_rubric': {
            'rubric_title': str(qa.get('rubric_title') or ''),
            'checks': list(qa.get('checks') or ())[:5],
            'forbidden_drift': list(qa.get('forbidden_drift') or ())[:5],
        },
        'step_slots': compact_slots,
    }


def format_playbook_for_step(playbook: dict[str, Any] | None, step_id: str) -> str:
    """Render a crisp, step-scoped Chinese instruction block from a frozen Combo Playbook."""
    if not isinstance(playbook, dict) or not playbook.get('combo_id'):
        return ''
    dna = playbook.get('product_dna') if isinstance(playbook.get('product_dna'), dict) else {}
    qa = playbook.get('qa_rubric') if isinstance(playbook.get('qa_rubric'), dict) else {}
    lbl = str(dna.get('combo_label') or playbook.get('combo_id') or '')
    lock_tag = f"（已锁定 v{playbook.get('version', 1)}）" if playbook.get('locked') else f"（配方 v{playbook.get('version', 1)}）"
    redlines = [str(x).strip() for x in (dna.get('anti_drift_redlines') or ()) if str(x).strip()]

    if step_id == 'book_outline':
        lines = [f'【本产品专属写作模板 · {lbl}{lock_tag}】']
        if dna.get('channel_positioning'):
            lines.append(f"- 频道定位：{dna['channel_positioning']}")
        if dna.get('reader_promise'):
            lines.append(f"- 核心读者承诺：{dna['reader_promise']}")
        if dna.get('core_payoff_formula'):
            lines.append(f"- 核心看点公式：{dna['core_payoff_formula']}")
        if redlines:
            lines.append('- 防跑偏红线：' + '；'.join(redlines[:3]))
        return '\n'.join(lines)

    if step_id == 'story_cards':
        lines = [f'【本产品建卡模具 · {lbl}{lock_tag}】']
        if dna.get('channel_positioning'):
            lines.append(f"- 频道隔离定位：{dna['channel_positioning']}")
        if dna.get('core_payoff_formula'):
            lines.append(f"- 人物与规则须服务于本产品看点：{dna['core_payoff_formula']}")
        if redlines:
            lines.append('- 建卡防跑偏红线：' + '；'.join(redlines[:3]))
        return '\n'.join(lines)

    if step_id == 'volume_outline':
        lines = [f'【本产品分卷节奏模具 · {lbl}{lock_tag}】']
        if dna.get('emotion_engine'):
            lines.append(f"- 本类型情绪波浪引擎：{dna['emotion_engine']}")
        if dna.get('core_payoff_formula'):
            lines.append(f"- 阶段高潮兑现公式：{dna['core_payoff_formula']}")
        if redlines:
            lines.append('- 分卷红线：' + '；'.join(redlines[:2]))
        return '\n'.join(lines)

    if step_id == 'chapter_card':
        lines = [f'【本产品单章看点公式 · {lbl}{lock_tag}】']
        if dna.get('core_payoff_formula'):
            lines.append(f"- 本章 chapter_payoff 严格对齐：{dna['core_payoff_formula']}")
        if dna.get('emotion_engine'):
            lines.append(f"- 本章情绪递进参考：{dna['emotion_engine']}")
        if redlines:
            lines.append('- 禁区防偏：' + '；'.join(redlines[:2]))
        return '\n'.join(lines)

    if step_id == 'draft_chapter':
        lines = [f'【本产品专属风味与看点落点 · {lbl}{lock_tag}】']
        if dna.get('core_payoff_formula'):
            lines.append(f"- 本产品看点兑现：{dna['core_payoff_formula']}")
        if redlines:
            lines.append('- 防跑偏红线：' + '；'.join(redlines[:2]))
        return '\n'.join(lines)

    if step_id == 'review_and_update':
        lines = [f'【{qa.get("rubric_title") or (lbl + " · 专属审稿质检尺")}{lock_tag}】']
        for chk in (qa.get('checks') or ())[:4]:
            if str(chk).strip():
                lines.append(f'- 专属验收：{str(chk).strip()}')
        for red in (qa.get('forbidden_drift') or redlines)[:3]:
            if str(red).strip():
                lines.append(f'- 跑偏红线：{str(red).strip()}')
        return '\n'.join(lines)

    return ''
