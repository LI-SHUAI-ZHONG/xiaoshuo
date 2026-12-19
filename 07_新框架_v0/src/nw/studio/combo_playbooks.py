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
import re
import sqlite3
from typing import Any

from nw.studio.library_util import encode, timestamp
from nw.studio.plot_materials import combination_plot_method, modern_martial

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
    ('book_outline', '1. 大纲'),
    ('story_cards', '2. 人物大纲与世界发展'),
    ('volume_outline', '3. 卷纲与逐章详纲'),
    ('chapter_card', '4. 单章分场剧本'),
    ('draft_chapter', '5. 正文纯演出写作'),
    ('review_and_update', '6. 审稿与游标账本回写'),
)

# ── 全链路 6 步协作分工地图（每步提示词顶部精准定位，杜绝越权与瞎设计） ────────────
PIPELINE_STEP_COLLAB_MAP: dict[str, dict[str, str]] = {
    'book_outline': {
        'role': '第 1 步 / 共 6 步 · 全书总纲架构师',
        'inherits': '作者构想、立项书和全书设计，按本步提供的流派与篇幅资料创作',
        'produces': '先建立世界、核心人物和初始关系，再据此写大纲，安排重大事件、转折、结局与分卷',
        'handoff': '交由第 2 步依照大纲细化人物经历和世界发展',
        'boundary': '只定全书战略经历、分卷跨度与核心悬念，不写单章流水细节，不提前透支后卷天花板。',
    },
    'story_cards': {
        'role': '第 2 步 / 共 6 步 · 人物大纲与世界发展',
        'inherits': '大纲和建立大纲时使用的世界、人物与初始关系',
        'produces': '以开篇处境为起点，写各方的经历、与主线的交集、关系变化和去向，以及世界如何随大事发展',
        'handoff': '交由第 3 步安排本卷事件及人物参与的经过',
        'boundary': '保留人物最初的处境和认知，把后来的变化记在相应阶段。',
    },
    'volume_outline': {
        'role': '第 3 步 / 共 6 步 · 分卷经历链与逐章详纲总编剧',
        'inherits': '完整《全书总纲》、全套世界/地点/人物/关系卡与《流派 × 篇幅总控蓝图》',
        'produces': '本卷跨章大事件经历链（长事件可自然跨多章/数月探索）、卷级 L2 新人物生态、首批/滚动批次《逐章详纲》及《秘密解锁与禁词台账》',
        'handoff': '交由第 4 步逐章细化为可执行《单章分场剧本》，并向第 5/6 步提供防剧透禁词账本',
        'boundary': '根据卷纲分给各章的剧情创作章纲。设计并写清本章事件如何发生、人物采取的办法遇到什么变化、各方怎样应对和事情如何发展到本章结果。具体台词留给正文写手。',
    },
    'chapter_card': {
        'role': '第 4 步 / 共 6 步 · 单章连续性统筹与《分场剧本》导演',
        'inherits': '本卷《逐章详纲》（含前 1 章实绩尾段 + 本章详纲 + 后 1–2 章前瞻预告）、出场人物/地点完整卡与上章《世界游标》',
        'produces': '按章纲安排各场的时空、人物、知情范围和事件经过，标出关键转折、阶段结果和场次之间的衔接。',
        'handoff': '直接交给第 5 步纯文学演出落笔，并作为第 6 步审稿对照基准',
        'boundary': '承接卷纲已定的详略与结果，分清人物经历和幕后进展。谈话只记所谈的事与结果，台词、动作细节与现场节奏由正文写手决定。',
    },
    'draft_chapter': {
        'role': '第 5 步 / 共 6 步 · 纯文学演出主笔',
        'inherits': '完整无截断《单章分场剧本》、仅本场出场人物小卡、关联硬事实、上章尾段与 1–2 段同流派真人原文语感样本',
        'produces': '有画面感、活人呼吸感、对白克制鲜活、叙述干净的连贯小说正文',
        'handoff': '交由第 6 步独立审校与状态游标回写',
        'boundary': '严格演出剧本事件与知情边界，不提前泄底禁词；避开每句台词前堆机械微动作、避开角色当背景广播器背设定、避开旁白替读者总结解释。',
    },
    'review_and_update': {
        'role': '第 6 步 / 共 6 步 · 独立主编审校与《世界游标》账本回写员',
        'inherits': '冻结正文、《单章分场剧本》、《秘密禁词台账》与 0-Token 机检线索',
        'produces': '审稿结论（有确诊病灶时局部精准修补）+ 按正文实证提取的新一轮《世界游标》、状态/关系/伏笔/生命周期更新',
        'handoff': '确认定稿后持久化回库，无缝供下一章第 4 步读取',
        'boundary': '与第 5 步审美严格同源：抓穿帮、抓微动作木偶戏、抓背景广播与流水账，不逼写手往干净好稿里塞废动作或科普解释；只把正文真实发生的事实写入账本。',
    },
}



def _soften_conceptual_prose(text: str) -> str:
    """Ensure combo playbook output reads as calm Xingyue-style underlying concepts, never ban lists."""
    s = str(text or '')
    if not s:
        return ''
    for old, new in (
        ('防跑偏红线', '风味把握要点'),
        ('建卡防跑偏红线', '建卡风味要点'),
        ('防跑偏底线', '风味把握要点'),
        ('法律红线', '法律边界'),
        ('红线', '边界'),
        ('严禁', '避开'),
        ('严防', '留意避开'),
        ('切忌', '避开'),
        ('绝不', '不'),
        ('必须', '需要'),
        ('禁止', '避开'),
        ('装逼打脸', '反差兑现'),
        ('打脸爽点', '反差兑现感'),
        ('反击打脸', '干脆反制'),
        ('借势打脸', '借势翻盘'),
        ('暴力打脸公式', '机械碾压套路'),
        ('本产品建卡与生态模具', '本流派组合底层概念 · 建卡参考'),
        ('本产品分卷经历与节奏总控', '本流派组合底层概念 · 分卷与节奏参考'),
        ('本产品专属风味与看点落点', '本流派组合底层概念 · 叙事风味参考'),
        ('流派 × 总字数篇幅总控蓝图', '流派组合与篇幅底层概念参考'),
    ):
        s = s.replace(old, new)
    return s

def format_pipeline_collab_header(step_id: str) -> str:
    """Return a crisp ~160-char workflow positioning & handoff header for any of the 6 steps."""
    meta = PIPELINE_STEP_COLLAB_MAP.get(step_id)
    if not meta:
        return ''
    return _soften_conceptual_prose(
        f"【全链路协作定位｜{meta['role']}】\n"
        f"- 你承接上游：{meta['inherits']}\n"
        f"- 你本步须交付：{meta['produces']}\n"
        f"- 交接给下游：{meta['handoff']}\n"
        f"- 本步分工边界：{meta['boundary']}"
    )

# ── Trope / Atomic-Type Product DNA Rules (Zero Cross-Genre Bias) ────────────

_ROMANCE_TROPES = frozenset({
    'TR_TIANCHONG', 'TR_XIANHUN', 'TR_HUOZANG', 'TR_POJING', 'TR_MENGBAO', 'TR_TUANCHONG',
})
_COURT_SCHEME_TROPES = frozenset({
    'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_QUANMOU', 'TR_QIANJIN', 'TR_NUEZHA', 'TR_DANVZHU',
})
# A rise in status, a powerful lead or a family enterprise can belong to any setting.
# Use the selected world for those combinations. Only setting-specific tropes imply one.
_CULTIVATION_TROPES = frozenset({'TR_FANREN', 'TR_ZONGMEN'})
_MYSTERY_TROPES = frozenset({'TR_TANAN', 'TR_GUITAN', 'TR_WUXIAN'})
_SLICE_BUILD_TROPES = frozenset({
    'TR_ZHONGTIAN', 'TR_JIJIAN', 'TR_JINGSHANG', 'TR_JINGYING', 'TR_TUNHUO', 'TR_KEJU', 'TR_NAIBA',
})
_URBAN_CAREER_TROPES = frozenset({
    'TR_SHENHAO', 'TR_ZHUIXU', 'TR_SHENYI', 'TR_JIANBAO', 'TR_SHANGZHAN',
})
_SYSTEM_TROPES = frozenset({'TR_XITONG', 'TR_QIANDAO', 'TR_MONI'})
# Older studio cards stored this default even when the author chose no such mechanism.
LEGACY_MARTIAL_FORMULA = '清晰境界/阶层标尺与强敌压迫 → 系统/破限高上限正反馈即时兑现 → 肉身/兵器/环境三层具象震爆破防 → 围观者与上位者认知颠覆 → 实利落袋与阶层跃迁'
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


def _infer_genre_pacing_and_ledger(
    channel: str,
    main_type: str,
    atoms: set[str],
    trope_set: set[str],
    label: str,
) -> tuple[str, list[str], str]:
    """Return `(pacing_speed, ledger_slots, prose_breath_profile)` tailored to this exact combo."""
    _mystery_primary = (
        (main_type in _MYSTERY_ATOMS)
        or bool(trope_set & _MYSTERY_TROPES)
        or (not (main_type and main_type not in _MYSTERY_ATOMS) and bool(atoms & _MYSTERY_ATOMS))
    )
    if (channel == 'female' and (trope_set & _ROMANCE_TROPES or main_type == 'AT_YANQING')) and not (trope_set & _MYSTERY_TROPES):
        speed = 'layered_build' if (trope_set & {'TR_HUOZANG', 'TR_POJING'}) else 'steady_wave'
        slots = ['关系阶段与称呼变化', '信任度/误会与未说破心事', '关键信物与共同记忆节点', '外部阻力与身份处境']
        if atoms & _MYSTERY_ATOMS:
            slots.append('关键疑点、各方知情差与暗线线索')
        breath = '克制自然的情感呼吸感：靠眼神错开、言不由衷的潜台词与真实处境推进拉扯，避开油腻套词与每句前挂机械微动作。'
        return speed, slots, breath
    if _mystery_primary:
        slots = ['已核实关键线索', '说法矛盾与疑点清单', '相关人动向与时空边界', '关键时间线与规则忌讳']
        breath = '冷峻克制的现场观测感：用平实准确的感官细节和逻辑矛盾制造寒意，不替读者喊抽象惊悚标签。'
        return 'layered_build', slots, breath
    if trope_set & _COURT_SCHEME_TROPES or 'AT_GONGTING' in atoms or 'TR_SHANGZHAN' in trope_set:
        slots = ['官职/股权与真实话语权', '资金/粮草/筹码账本', '盟友与政敌利益站队', '核心把柄与期限死线']
        if atoms & _MYSTERY_ATOMS:
            slots.append('关键疑点、各方知情差与暗线线索')
        breath = '沉稳有锋芒的对话张力：礼数周全却句句带钩，靠利益权衡与话外之音见高低，少写多余动作标签和旁白解读。'
        return 'layered_build', slots, breath
    if (atoms & _FANTASY_ATOMS) or (trope_set & _CULTIVATION_TROPES):
        if 'TR_FANREN' in trope_set or 'TR_GOUDAO' in trope_set:
            speed = 'layered_build'
            breath = '平实鲜活的现场白描：把商议、摩擦与心思落在当下具体场面里，规矩在生效卡人时顺手显露，行文紧凑自然、留有生活呼吸。'
        elif 'TR_WUDI' in trope_set:
            speed = 'fast_punchy'
            breath = '举重若轻的从容笔法：语言干净洗练，反差靠局面与旁人真实失态自然显出，忌大段口号吹捧。'
        elif 'AT_GAOWU' in atoms or '高武' in label or (trope_set & _SYSTEM_TROPES or 'AT_XITONG' in atoms or '系统' in label):
            speed = 'steady_wave'
            breath = '利落有临场感的高武叙事：探索与摸爬滚打沉得住气、交手与破限爆发干脆狠辣；避开每句台词前挂机械微动作、避开配角一口气背背景、避开廉价震惊体。'
        else:
            speed = 'steady_wave'
            breath = '张弛有度的东方幻想叙事：有画面感地推进人物在活世界里的历练与博弈，对话鲜活克制，忌套话堆砌与旁白说教。'
        slots = ['修为境界与肉身/伤势状态', '功法武技与核心奇物/底牌余量', '随身稀缺资源/银钱/丹药', '当前地域位置、同行关系与期限死线']
        if atoms & _MYSTERY_ATOMS:
            slots.append('关键疑点、各方知情差与暗线线索')
        return speed, slots, breath
    if trope_set & _SLICE_BUILD_TROPES:
        slots = ['田产/工坊与资金结余', '已改良技术/配方/作物进度', '口碑客源与邻里伙伴关系', '农时/季节与外部盘剥风险']
        breath = '热乎踏实的市井田园语流：写活劳作与人情烟火，产出实感清楚可触，忌流水账报数。'
        return 'steady_wave', slots, breath
    if atoms & _SCIFI_ATOMS:
        slots = ['装备/能源/物资精确余量', '环境威胁与倒计时', '据点/舰船位置与小队伤势', '已探明技术或规则边界']
        breath = '冷硬精准的临场叙事：动作与环境反馈直白可信，忌中二口号与生硬微秒计时。'
        return 'steady_wave', slots, breath
    if atoms & _ANCIENT_ATOMS or (trope_set & _WAR_CONQUEST_TROPES):
        slots = ['官职爵位与兵马/后勤实数', '地理路线与行军时日', '派系人物立场与信任', '朝局/战局倒计时']
        breath = '合乎时代分寸的清健古风叙事：少用现代网络口语与翻译腔，把笔墨留给人物抉择、人情世态与实务博弈。'
        return 'layered_build', slots, breath
    slots = ['职业身份与核心资产/资源', '行业项目与期限节点', '人脉盟友与对手博弈筹码', '当前关键信息差']
    breath = '贴地气、干净利落的现代白话语流：对话有生活味和行业分寸，不悬浮口嗨或堆砌无效微动作。'
    return 'steady_wave', slots, breath


def _chapter_count_estimate(total: int | None, low: int, high: int, count: int | None) -> str:
    if count:
        return f'作者预计 {count} 章'
    if not total or not low or not high:
        return ''
    return f'约 {(total + high - 1) // high}–{(total + low - 1) // low} 章'


def _scale_and_pacing_matrix(target_words: int | None, pacing_speed: str, length_mode: str,
                             length_preferences: dict[str, Any] | None = None) -> dict[str, Any]:
    from nw.length_settings import resolve_chapter_word_budget
    from nw.plot_pacing_specs import compute_scale_profile

    prefs = length_preferences or {}
    scale = compute_scale_profile(target_words, pacing_speed=pacing_speed)
    budget = resolve_chapter_word_budget(prefs, target_words=target_words, length_mode=length_mode)
    lo, hi = int(budget['target_min']), int(budget['target_max'])
    count = prefs.get('chapter_count') or prefs.get('target_chapters')
    count = count if type(count) is int and count > 0 else None
    volumes = prefs.get('volume_count')
    matrix = {key: scale[key] for key in (
        'tier_label', 'recommended_volumes', 'small_climax_every_chapters', 'chapter_weight_ratio',
        'event_span_guidance', 'speed_adjustment', 'stage_escalation_rule',
    )}
    if type(volumes) is int and volumes > 0:
        matrix['recommended_volumes'] = f'作者预计 {volumes} 卷'
    elif count:
        matrix['recommended_volumes'] = ''
    return {
        **matrix, 'target_words': target_words, 'pacing_speed': pacing_speed,
        'estimated_chapters': _chapter_count_estimate(target_words, lo, hi, count),
        'chapter_word_budget': budget['label'], 'chapter_min_words': lo, 'chapter_max_words': hi,
        'chapter_hard_max': int(budget['max_words']), **({'chapter_count': count} if count else {}),
    }


def compile_product_dna(
    combo_profile: dict[str, Any],
    assets: dict[str, Any] | None = None,
    *,
    target_words: int | None = None,
    length_mode: str = '',
    length_preferences: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Deterministically compile `(product_dna, qa_rubric)` from a 5-layer combo profile,
    length tier (`target_words` / `length_mode`), and its own assets."""
    channel = str(combo_profile.get('channel') or 'male')
    main_type = str(combo_profile.get('main_type') or '')
    sub_types = list(combo_profile.get('sub_types') or ())
    tropes = list(combo_profile.get('tropes') or ())
    atoms = {main_type, *sub_types}
    trope_set = set(tropes)
    label = str(combo_profile.get('label') or combo_profile.get('id') or '')
    trope_names = [str(x) for x in (combo_profile.get('trope_names') or ()) if x]
    pacing_speed, ledger_slots, prose_breath_profile = _infer_genre_pacing_and_ledger(
        channel, main_type, atoms, trope_set, label,
    )
    if str(length_mode or '').strip().lower() == 'micro_short' or (isinstance(target_words, int) and 0 < target_words <= 35_000):
        pacing_speed = 'fast_punchy'

    redlines: list[str] = []
    qa_checks: list[str] = []

    if channel == 'female':
        channel_pos = '女频独立赛道：以情感张力、人物关系拉扯、大女主主体判断与高情绪价值为核心驱动。'
        redlines.append('避开生搬男频数值升级或机械碾压套路，冲淡女频情感张力与人物关系质感。')
    else:
        channel_pos = '男频独立赛道：以主角主动破局、清晰目标与因果推演、实力/格局跃升与爽点兑现为核心驱动。'
        redlines.append('关键决定要有来由。若这次取舍影响后文，记住它的后果。')

    # Pick primary payoff formula, emotion engine, protagonist/cast DNA + POV/camera/transition craft DNA strictly matching this combo!
    protagonist_craft_dna = ''
    cast_charm_dna = ''
    pov_and_distance_dna = ''
    camera_and_scene_dna = ''
    transition_and_pacing_dna = ''
    if (channel == 'female' and (trope_set & _ROMANCE_TROPES or main_type == 'AT_YANQING')) and not (trope_set & _MYSTERY_TROPES):
        if 'TR_HUOZANG' in trope_set or 'TR_POJING' in trope_set:
            payoff_formula = '前情执念与误解张力 → 女主清醒抽身与对方后悔失控反差 → 诚意代价偿还与情感重燃名场面'
            emotion_engine = '拉扯虐甜交替：清醒克制 → 戳心试探 → 追悔破防 → 关系重建'
            pov_and_distance_dna = '【女主为主 + 关键破防点双视角短切】默认女主贴身第三人称（主语明确时自然交替「她」与姓名、不机械复读全名），活在情绪亲历里；在男主发现失去实证、追悔失控的名场面允许短切男主视角补齐情绪落差。'
            camera_and_scene_dna = '【空间记忆回响 + 人物与全局关系焦点】善用昔日共同场所的今昔对比（同一条街/同一间屋，灯影已冷人已疏离），镜头稳在双方气场距离与对话拉扯，不乱抠零碎微距。'
            transition_and_pacing_dna = '【今昔空间对照切镜】前场以女主冷静转身或归还信物落句，后场自然切至对方面对空屋/旧物破防，轻重张弛留足情绪余韵。'
        elif 'TR_TIANCHONG' in trope_set or 'TR_XIANHUN' in trope_set or 'TR_TUANCHONG' in trope_set or 'TR_MENGBAO' in trope_set:
            payoff_formula = '身份/性格反差碰撞 → 细节偏爱、护短拉扯与心动名场面 → 关系实质升温与高甜情绪落袋'
            emotion_engine = '轻甜高张力：误会/反差撩拨 → 护短破冰 → 偏爱兑现 → 余韵钩子'
            pov_and_distance_dna = '【女主贴身第三人称 + 心动瞬间男主短侧写】主线紧贴女主细腻感知亲身经历，关键护短或暗恋醋意瞬间允许拉出男主行动侧写，不油腻不抢戏。'
            camera_and_scene_dna = '【暖调私密空间 + 距离变化画面感】营造雨夜车厢、暖灯窗台、茶室烟火等有温度的活现场，用自然站位拉近、神态气场与带分寸的对话拉满暧昧呼吸感，不堆砌油腻手眼特写。'
            transition_and_pacing_dna = '【情绪余韵淡出 + 次日反差再遇】甜度峰值留一拍含蓄停顿，转场切至次日新空间制造反差再遇。'
        else:
            payoff_formula = '关系位阶与秘密张力 → 双向试探与情绪拉扯交锋 → 心意推进或立场反转名场面'
            emotion_engine = '情感与剧情双线并进：蓄势试探 → 情感击穿 → 关系位移 → 新悬念'
            pov_and_distance_dna = '【贴身第三人称为主、情感博弈处可短切对手视角】严守情感边界与信息差，不提前剧透双方真心。'
            camera_and_scene_dna = '【光影氛围映衬心境 + 整体拉扯空间感】借晴雨明暗与空间格局衬托关系远近，镜头稳锁人物情绪交锋与立场地势。'
            transition_and_pacing_dna = '【留白停顿 + 关系位移转场】每次交锋留一个未说破的心意或悬念，自然切入下一处迫使双方再照面的场合。'
        protagonist_craft_dna = '【清醒主体·自带锋芒与魅力型主角】人格独立、界限清晰、眼光通透，凭独特脾性与清醒手段掌握关系与事业主动权，爽感贴合清醒克制底色，该干脆反制或抽身时干脆利落不憋屈。'
        cast_charm_dna = '【各有风骨与执念的立体群像】男主及关键配角各自拥有真实生活前置、独立立场、私心软肋与高光人性，在克制拉扯与态度反转中显露魅力，不油腻降智。'
        reader_promise = f"围绕「{label}」兑现高辨识度人设化学反应、自然不油腻的情感拉扯与主角独立主体性。"
        redlines.append('避开油腻霸总说教、强行雌竞降智或让女主沦为等待拯救的被动工具人。')
        qa_checks.extend([
            '核验核心人物之间的互动拉扯、心动/护短或反差名场面是否当场演实，情绪递进是否自然不生硬。',
            '核验女主主体判断力与人设辨识度，杜绝套用男频打脸模板或油腻台词。',
        ])
    elif (
        (main_type in _MYSTERY_ATOMS)
        or bool(trope_set & _MYSTERY_TROPES)
        or (not (main_type and main_type not in _MYSTERY_ATOMS) and bool(atoms & _MYSTERY_ATOMS))
    ):
        payoff_formula = '异常疑点/规则禁区前置 → 线索公平投放与试探排雷 → 逻辑收口反转真相并抛更深谜团'
        emotion_engine = '悬疑压迫波浪：诡异兆头 → 推理试错与危险逼近 → 破局证伪 → 细思极恐余波'
        protagonist_craft_dna = '【有限线索·毒辣眼界排雷型主角】立足有限线索做精准试探与反常推演，凭冷静过人的观察力与果断决断屡屡识破杀局，爽感来自步步逼近真相与智商碾压，不开上帝视角也不显窝囊。'
        cast_charm_dna = '【各怀隐情与求生执念群像】每个在场人物都有独立生活前置、隐秘执念与真实算计（反派真有城府与后手），靠人性博弈拉满悬疑张力。'
        pov_and_distance_dna = '【严格限知第三人称或第一人称】活在主角感官与推理里，死守信息盲区与未知压迫感，不提前泄底。'
        camera_and_scene_dna = '【空间压迫全貌 + 违和实证清晰落地】用雾夜站台、封闭走廊、异响与空间死角建立真实在场感，镜头先稳住整体空间与人员站位，再干脆点出违和实证，不乱切零碎手脚微距。'
        transition_and_pacing_dna = '【异常线索留白硬切 + 死线逼近】前场停在刚发现的致命违和或反转节点，利落切至下一处危机现场。'
        reader_promise = f"围绕「{label}」兑现严密因果推理、规则压迫感与合乎前文伏笔的反转惊喜。"
        redlines.append('避开凭空机械降神破案或隐藏关键推理前提，需要保持线索公平与规则自洽。')
        qa_checks.extend([
            '核验异常规则、作案/事件逻辑与线索链条是否严密自洽，反转是否在前文有合理伏笔。',
            '核验紧张压迫感与信息逐层揭晓节奏，杜绝强行降智或凭空开天眼。',
        ])
    elif trope_set & _COURT_SCHEME_TROPES or 'AT_GONGTING' in atoms:
        _is_household = (
            channel == 'female'
            or bool(trope_set & {'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_QIANJIN', 'TR_DANVZHU'})
        )
        _court_lbl = '权谋/宅斗' if _is_household else '朝堂权谋'
        payoff_formula = '礼法位阶与多方利益设局 → 暗线借力、话语机锋与信息差试探 → 当场破局翻盘并改写格局'
        emotion_engine = '隐忍博弈波浪：暗流试探 → 借势反制 → 撕破伪装/夺回体面与实权 → 新一轮暗线'
        protagonist_craft_dna = '【礼法借势·藏锋制衡型主角】深谙阶层规矩与多方利益牵制，眼光毒辣、落子极稳，表面礼数周全、骨子里有狠劲与破局锋芒；爽感来自借势翻盘、当堂翻盘与令强敌无话可说地认输，不憋屈忍气也不无脑掀桌。'
        cast_charm_dna = '【墨大夫级城府与体面群像】上位掌权者、政敌与世家配角各有家族利益、执念私欲与高明手段，靠真城府交锋立住权谋质感，败局时亦有真实人性与体面。'
        pov_and_distance_dna = '【弹性第三人称】朝堂宴席大场面拉开看清各方阵营格局，内室密谋与礼数交锋收贴主角亲身经历。'
        camera_and_scene_dna = '【活实景氛围 + 全局众生相】写出殿堂院落的时代质感与座次气场，稳锁堂上交锋、众人神态变化与实证落地，不乱堆与剧情无关的雕梁画栋。'
        transition_and_pacing_dna = '【张弛有度、顺剧情推进】权谋布局可跨多章层层落子、蓄势待发，摊牌交锋时沉下来写透机锋，无聊过场干净留白过渡。'
        reader_promise = f"围绕「{label}」兑现高智商{_court_lbl}交锋、身份礼法质感与步步为营的翻盘爽感。"
        redlines.append(f'{_court_lbl}需要讲礼法分寸、证据链与利益制衡，避开反派无脑当众自爆。')
        qa_checks.extend([
            '核验礼法分寸、各方利益算计与证据闭环是否立得住，反派智商是否在线。',
            '核验话语机锋与反制爽感是否当场演实，避免空喊权谋口号。',
        ])
    elif modern_martial(combo_profile):
        payoff_formula = '现实中受制于人的事，主角凭练出来的本事能否争取到自己选择的余地？'
        emotion_engine = '让读者看懂旧处境为何难以改变，再看到人物亲自抓住的机会。'
        protagonist_craft_dna = '从本人的生活目标看他为何习武，哪种判断和练法最能体现他的长处。'
        cast_charm_dna = '家人、同行或对手依据各自的经历判断他的实力；各人要办的事可以不同。'
        pov_and_distance_dna = '紧随视角人物已见的表现和当下判断。'
        camera_and_scene_dna = '实力相差悬殊时，从人物能否完成眼前的事看出差距。'
        transition_and_pacing_dna = '重复训练可略写，把篇幅留给真正改变应对办法的发现。'
        reader_promise = f'围绕「{label}」写武道本事和现实选择如何彼此影响。'
        ledger_slots = ['当前能做到的事', '已经取得的资格', '人物知情范围']
        qa_checks.append('人物能做到的事和他已经有的本事相符吗？')
    elif (atoms & _FANTASY_ATOMS) or (trope_set & _CULTIVATION_TROPES):
        if 'TR_FANREN' in trope_set or 'TR_GOUDAO' in trope_set:
            payoff_formula = '凡俗处境、资源稀缺与朴素奔头入局 → 借入派/历练/奇物踏实积累筹码 → 识破暗算、虎口夺食或实力到位后干脆收割跃升'
            emotion_engine = '烟火呼吸波浪：常态温度 → 旧经验撞上大世界落差与独处沉淀 → 实干破局释放 → 消化筹码步入新天地'
            protagonist_craft_dna = (
                '【古典凡人历练成长型主角（《凡人修仙传》韩立范式）】贴身第三人称（自然交替「他」与姓名）：'
                '①起步贴合真实年纪与旧世界经验（有普通人的私心、眼馋、舍不得与似懂非懂），沉稳与狠绝在后续风霜里长成；'
                '②弱势时凭踏实、韧劲与留心观察求生，积累到位后干脆定局；'
                '③奇物或机缘按全书篇幅与所选平台节奏顺势撞见，高上限且重藏锋。'
            )
            cast_charm_dna = (
                '【真实烟火与墨大夫式立体群像】亲戚乡邻、门丁掌柜、执事同门与核心强敌各有营生、私心、身段差与真本事；'
                '日常场立住阶层生态，对手戏见真实城府与体面顾忌。'
            )
            pov_and_distance_dna = '【平实贴身弹性第三人称】活在主角此刻的眼睛、听觉与当下判断里直接演现场；大场面自然拉出全局站位。'
            camera_and_scene_dna = '【人景合一的世态山川、乡土与坊市现场】点出地点即落进人物动作与眼前景物，景挂人眼、物随手出。'
            transition_and_pacing_dna = '【从容历练与真实场次推进】纯时间跨度一句利落滑过，改变处境、人情或认知的戏落在活生生的实时场面里，节奏张弛自然。'
            redlines.append('不写说书人式旁白总结与大段背景百科，不塞无关过场路人或抽象情绪标签词。')
        elif 'TR_WUDI' in trope_set:
            payoff_formula = '世俗轻视或危机压顶 → 举重若轻亮出降维底牌 → 旁人认知颠覆与格局震撼兑现'
            emotion_engine = '反差降维波浪：平静铺垫 → 旁人误判 → 干脆利落碾压破局 → 震动余波'
            protagonist_craft_dna = '【降维从容·反差立威型主角】手握绝对实力与通透眼界，不屑于口舌争辩，遇挑衅以举重若轻的一步落子直接定局，爽感稳在从容气度与震撼反差。'
            cast_charm_dna = '【各有执念与体面的反差映衬群像】不知情者基于自身有限见识与傲气维持判断，亲历底牌后借真实行为外化震撼、改观或认命。'
            pov_and_distance_dna = '【弹性第三人称·善切旁观震撼视角】主角保持举重若轻的从容视点，爆发前后适度切入对手/强者的错愕观察，放大降维反差。'
            camera_and_scene_dna = '【开阔大殿/演武场全景 + 全局定格与众人失态】先立宏阔场域与站位气势，出手瞬间干脆利落定局，再扫视全场震动反应。'
            transition_and_pacing_dna = '【轻快蓄势 → 爆发定格 → 余波切场】冲突前短促铺垫误判，出手一击定格，借余波自然切往更大舞台。'
            redlines.append('无敌流重在反差张力与旁人视角映衬，避开写成毫无情绪起伏的流水账秒杀。')
        elif (
            (trope_set & _SYSTEM_TROPES or 'AT_XITONG' in atoms) and (atoms & _FANTASY_ATOMS)
        ):
            payoff_formula = '系统提供的机会由主角自行权衡。检验一次突破的分量，看它能否解开先前的困境。'
            emotion_engine = '高武破限爽感波浪：强敌轻视与压阶蓄压 → 系统触发质变突破 → 硬碰硬破防震场 → 围观/高层震撼 + 战果落袋与新舞台钩子'
            protagonist_craft_dna = (
                '【杀伐果断·破限跃迁型高武主角】有清晰野心、铁血决断与精准筹码算计，面对压迫不憋屈委屈；'
                '系统/破限天赋是令人心惊的**高上限改命杠杆**（触发条件、资源门槛或暴露风险制造博弈张力，不削成“每打一拳就经脉寸断、皮开肉绽”的苦情自残 debuff！），'
                '每次突破都带来脱胎换骨的实战质变与痛快反馈，打完当场拿走实利并迈向更高阶舞台。'
            )
            cast_charm_dna = (
                '【境界分明、各有野心与傲气的武道群像】执事、世家天骄、宗门长老与同辈竞争者皆有清晰的修为位阶、利益诉求与真手段；'
                '他们最初基于常规九重/境界经验做出合理轻视或算计，当主角亮出破限质变实力时，借具体神态失控、兵器颤鸣、改口让位自然外化震撼，不无脑降智。'
            )
            pov_and_distance_dna = (
                '【主角亲历主线 + 高潮/亮相多机位反应切镜】日常博弈与出手紧贴主角感官判断；'
                '但在破限爆发、大比亮相、越阶反杀或敌方密谋的关键拍点，主动切入围观弟子、上位长老或对手内心的震撼与误判反应，拉满爽感放大效应，不锁死单人视角。'
            )
            camera_and_scene_dna = (
                '【活现场压迫感 + 具象实战反馈】自然写出边城、矿区、荒野或演武场的真实气息与危机感；'
                '破限与高武交手靠利落动作、真实受阻回合与可见物理反馈立住力量标尺，避开空洞大词与廉价震惊体。'
            )
            transition_and_pacing_dna = (
                '【随总字数与剧情自然伸缩的推进节奏】允许长线历练、猎煞远行或势力暗战自然跨多章铺开、一路遇人遇事摸爬滚打；'
                '蓄势探索与破限爆发交替呼吸，每章把真正精彩的 1–3 段戏演活演透，不硬塞十件事赶场报幕。'
            )
            redlines.append('避开把系统/破限写成每招自残半条命的苦情 debuff，避开无代价平推导致境界标尺崩塌，避开生搬“划名夺药/群众齐喊卧槽”等发霉套壳桥段，也避开混入非本体系的跨题材境界词。')
        else:
            payoff_formula = '硬门槛受阻或强敌压迫 → 主角凭过人眼光、充实历练成长与底牌破局 → 合理反制/实力镇场 + 实利落袋'
            emotion_engine = '升级破局波浪：利益诱惑与压力蓄势 → 行走历练与筹谋博弈 → 亮眼反制/实力展露兑现 → 战果落袋与新地图钩子'
            protagonist_craft_dna = '【锐气果决·成长破局型主角】有明确野心、过人悟性与敢拼敢算的手腕，每次晋升与反制既有真实代价更有痛快爽感，不窝囊憋屈。'
            cast_charm_dna = '【有重量、有独特手段与人性的修仙/玄幻群像】对手和伙伴皆有独立修为威压、私欲执念与高光表现，靠真博弈烘托主角锋芒。'
            pov_and_distance_dna = '【弹性第三人称】以主角亲历破局为主线，大场面演武、宗门试炼与势力角力拉开全景看清全局站位与招式因果。'
            camera_and_scene_dna = '【活现场氛围 + 全局战斗焦点】自然立住山门、荒野、坊市或秘境的画面质感；打斗与破境直白有力看全局，不堆砌无用地形修饰，也不乱切零碎微距。'
            transition_and_pacing_dna = '【长短线交织的自然节奏】允许历练探索跨多章展开、一路结识人物与触发变故，重/中/轻章交替呼吸，不硬塞固定单章点数或强行每章结算。'
            redlines.append('避开战力崩坏或未铺垫机械降神，也避开拖成无成长、无亮点的打工流水账。')
        reader_promise = f"围绕「{label}」兑现清晰的体系进阶感、充实成长事件、立体对手博弈与主角亲手挣得的性格绑定爽感。"
        qa_checks.extend([
            '核验力量体系上限、资源消耗与代价守恒是否严格自洽，无凭空拔高或战力崩坏。',
            '核验核心破局是否由主角凭过人性格优点、成长或底牌亲手挣得，战利品、爽感与认知差反馈是否落袋。',
        ])
    elif trope_set & _SLICE_BUILD_TROPES:
        payoff_formula = '具体生存/经营缺口 → 主角凭独到眼光与实操巧思破题 → 产出暴涨、打脸看轻者、口碑发酵与家业肉眼可见做大'
        emotion_engine = '养成爽感波浪：现实痛点 → 巧思改良小试牛刀 → 丰收盈利与众人惊叹 → 下阶段扩张期待'
        protagonist_craft_dna = '【眼界超前·务实能干型主角】立足当下生活痛点却有远超旁人的见识与实操手腕，凭扎实改良与精明账本让看轻者刮目相看、一步步攒起大基业。'
        cast_charm_dna = '【鲜活烟火气与各自算盘的邻里/商行群像】街坊、伙伴与同行对手各怀真实生计算盘与人情冷暖，随实打实的收益与诚信逐步改观汇聚。'
        pov_and_distance_dna = '【贴身第三人称 + 偶切街坊客商口碑视角】以主角实操经营为主线，新品出炉或收成翻倍时自然带出邻里/买家的惊叹与算账。'
        camera_and_scene_dna = '【市井田园烟火全景 + 扎实产出实感】晨雾集市、灶火工坊、田垄作坊的色彩与香气扑面而来，镜头兼顾热闹场面与成品实效。'
        transition_and_pacing_dna = '【手头实务跨时距 + 产出节拍】前场落在新法试做或落子，跳过重复机械劳作，后场直接呈现熟果出炉、客流盈门的可见变化。'
        reader_promise = f"围绕「{label}」兑现扎实的种田/经营/基建实操细节、口碑打脸与一步步做大家业的获得感。"
        redlines.append('避开空喊经营口号跳过实操细节，避开脱离时代与现实约束凭空变出超时代产物。')
        qa_checks.extend([
            '核验经营/基建/种田的实操细节、成本产出与阶段性收获是否扎实可感。',
            '核验日常烟火气与邻里/伙伴口碑反馈是否自然，避免流水账记账。',
        ])
    elif atoms & _SCIFI_ATOMS:
        payoff_formula = '硬核生存/技术规则高压约束 → 主角凭过人智谋推演与极限操作破局 → 生存筹码扩张、强敌失算与宏大世界观展开'
        emotion_engine = '高压推演波浪：危机逼近 → 规则利用与搏命反制 → 险胜落袋与格局震撼 → 更大尺度悬念'
        protagonist_craft_dna = '【高压推演·冷静狠辣破局型主角】在硬核技术与生存绝境下凭超凡洞察拆解规则漏洞、拿有限资源打出令人拍案的翻盘操作，爽在理性碾压与极限破局。'
        cast_charm_dna = '【极端环境下的专业与人性群像】各方在生存压力下各有信仰、算盘与硬实力，冲突源于资源与路线分歧，不降智。'
        pov_and_distance_dna = '【限知第三人称为主 + 宏观灾变/舰队远景定场】个体求生与技术排障严守亲历感，灾变爆发或星际尺度拉开宏大格局。'
        camera_and_scene_dna = '【冷峻工业/废土宏大空间 + 清晰行动结果】酸雨废土、金属舱壁、全息冷光构成高压现场，镜头稳锁全局局势、关键操作与干脆结果，不堆砌机械秒表。'
        transition_and_pacing_dna = '【危机节点利落转场 + 据点推进】以关键变故或资源拐点切入下一危机现场，节奏紧凑冷硬。'
        reader_promise = f"围绕「{label}」兑现硬核规则一致性、危机压迫感与理性推演破局的震撼感。"
        redlines.append('避开科幻/末世规则前后矛盾或偷换为玄幻修仙逻辑。')
        qa_checks.extend([
            '核验科技/末世/规则设定是否前后一致，危机解法是否合乎硬约束。',
        ])
    elif atoms & _ANCIENT_ATOMS or (trope_set & _WAR_CONQUEST_TROPES):
        payoff_formula = '时代制度与势力格局约束 → 主角凭过人谋略、实务手腕或战局筹算破题 → 声望、实权与对手改观/认命实质推进'
        emotion_engine = '格局推演波浪：困境入局 → 借势破冰 → 实绩震动各方/对手失算 → 更高层博弈展开'
        protagonist_craft_dna = '【知势借力·胸有丘壑型主角】懂时代制度、后勤与人心向背，眼光长远、落子果断，靠实打实的谋略与战绩立威夺权，爽在格局碾压与众望所归。'
        cast_charm_dna = '【自带风骨、私心与立场的时代群像】士大夫、将领与豪商各有家国/派系执念、高明手段与说话气象，不现代口水化。'
        pov_and_distance_dna = '【弹性第三人称】战局沙盘、朝堂政局允许高空全景俯瞰各方阵营，核心谋断回归主角贴身亲历视角。'
        camera_and_scene_dna = '【活实景质感 + 全局交锋】自然写出城郭、边关、驿道或军帐的时代风貌与肃杀气氛，镜头稳锁军情、人情与决断，忌无关堆景。'
        transition_and_pacing_dna = '【随局势自然跨时推进】军政谋划与行军可按史实/地理自然铺展数章，无聊重复筹备干净留白跳过，关键战局与朝堂交锋写透分量。'
        reader_promise = f"围绕「{label}」兑现古风/历史制度质感、严谨权谋战局与时代风云推进感。"
        redlines.append('避开现代网络热词出戏，避开无视古代官制礼法、交通通讯与后勤约束。')
        qa_checks.extend([
            '核验古代语体、官制礼法与后勤/信息传递约束是否可信，杜绝现代口语出戏。',
        ])
    else:
        # Urban / Workplace / Career / Entertainment / Youth / General
        payoff_formula = '现实困境或行业信息差 → 主角凭过人专业眼界、人情洞察与锋利手腕破题 → 合理打脸、口碑/实利与关系实质跃升'
        emotion_engine = '现实张力波浪：职场/生活施压 → 精准反制与实力证明 → 轻视者改观吃瘪与实利落袋 → 新目标钩子'
        protagonist_craft_dna = '【专业眼界·锋利博弈型主角】靠远超常人的行业判断、信息差与人情练达在现实规则内漂亮破题立身，该展现实力与反击时干脆痛快，不窝囊受气也不悬浮口嗨。'
        cast_charm_dna = '【立得住、各有算盘的现实行业群像】上司、合伙人、同行对手与客户各有现实利益账、体面软肋与真手段，交锋真切耐品。'
        pov_and_distance_dna = '【贴身第三人称 + 关键场合群像扫视】日常博弈紧跟主角亲身经历，谈判桌/发布会/评审现场自然扫视对手与全场反应放大爽感。'
        camera_and_scene_dna = '【真实都市生活气 + 现场气场交锋】自然写出会议室、工位、街头或后台的生活细节，忌堆砌无关装潢，镜头稳锁实证与人物反应。'
        transition_and_pacing_dna = '【随项目与关系自然推进】长线商战/职场布局可跨多章层层推进，日常无效通勤寒暄干净略过，关键博弈与人情碰撞写活写透。'
        reader_promise = f"围绕「{label}」兑现贴地气的现实质感、专业破局爽感与鲜活人物关系推进。"
        redlines.append('避开引入超自然修仙术语或悬浮失真的伪行业逻辑。')
        qa_checks.extend([
            '核验现实行业/生活细节质感与破局手段的可信度，杜绝悬浮爽文与套路降智。',
        ])

    # Add system / trope-specific refinements cleanly
    if trope_set & _SYSTEM_TROPES or 'AT_XITONG' in atoms:
        qa_checks.append('核验系统/签到/模拟规则是否清晰克制，系统只做杠杆不抢主角自主思考高光。')
        redlines.append('系统面板需要简洁有代价边界，避开让系统替主角包办一切剥夺主角主体性。')
    if 'TR_MAJIA' in trope_set:
        qa_checks.append('核验马甲/暗身份知情隔离是否严密，掉马前奏与反差反馈是否给足悬念。')

    # Never leak supernatural terms into pure realistic/modern/ancient non-fantasy books
    if not (atoms & _FANTASY_ATOMS) and not (atoms & _SCIFI_ATOMS) and 'AT_LINGYI' not in atoms and 'AT_YOUXI' not in atoms:
        redlines.append('本题材属非超凡世界观，避开混入灵气、筑基、法宝、阵法等异类词汇。')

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

    from nw.narrative_paradigms import resolve_narrative_paradigm

    paradigm = resolve_narrative_paradigm(
        combo_profile=combo_profile,
        target_words=target_words,
        length_mode=length_mode,
    )
    scale_and_pacing_matrix = _scale_and_pacing_matrix(
        target_words, pacing_speed, length_mode, length_preferences,
    )

    product_dna = {
        'selection': {'main_type': main_type, 'sub_types': sub_types, 'tropes': tropes},
        'combo_id': str(combo_profile.get('id') or ''),
        'combo_label': label,
        'channel': channel,
        'paradigm_id': paradigm['id'],
        'paradigm_name': paradigm['name'],
        'overlay_plugins': list(paradigm.get('overlay_plugins') or ()),
        'default_stage_engine_ch1': paradigm.get('default_stage_engine_ch1', 'SE_LIFE_ENTRY'),
        'opening_engine': paradigm.get('opening_engine', ''),
        'exposition_style': paradigm.get('exposition_style', ''),
        'dialogue_ratio_hint': paradigm.get('dialogue_ratio_hint', ''),
        'channel_positioning': channel_pos,
        'tropes_focus': ' / '.join(trope_names) if trope_names else label,
        'reader_promise': reader_promise,
        'core_payoff_formula': payoff_formula,
        'emotion_engine': emotion_engine,
        'pacing_speed': pacing_speed,
        'scale_and_pacing_matrix': scale_and_pacing_matrix,
        'ledger_slots': ledger_slots,
        'prose_breath_profile': prose_breath_profile,
        'protagonist_craft_dna': protagonist_craft_dna,
        'cast_charm_dna': cast_charm_dna,
        'pov_and_distance_dna': pov_and_distance_dna,
        'camera_and_scene_dna': camera_and_scene_dna,
        'transition_and_pacing_dna': transition_and_pacing_dna,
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


def combo_pillar_overrides(combo_profile: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Map exact `(channel, main_type, sub_types, tropes)` to trope-aware 4-pillar base_id & knob defaults.

    Fixes legacy_type_ids collapse (e.g. 女频甜宠 ≠ 追妻火葬场, 都市商战 ≠ 市井日常, 凡人流 ≠ 无敌流).
    """
    if not isinstance(combo_profile, dict):
        return {}
    channel = str(combo_profile.get('channel') or 'male')
    main_type = str(combo_profile.get('main_type') or '')
    sub_types = list(combo_profile.get('sub_types') or ())
    atoms = {main_type, *sub_types}
    tropes = set(combo_profile.get('tropes') or ())
    if not atoms and not tropes:
        return {}

    out: dict[str, dict[str, Any]] = {}

    if (channel == 'female' and (tropes & _ROMANCE_TROPES or main_type == 'AT_YANQING')) and not (tropes & _MYSTERY_TROPES):
        world_id = 'WORLD_GEOPOLITICAL_POWER' if (atoms & _ANCIENT_ATOMS) else 'WORLD_REALISTIC_INSTITUTION'
        out['world'] = {'base_id': world_id}
        if 'TR_HUOZANG' in tropes or 'TR_POJING' in tropes:
            out['cast'] = {'base_id': 'CAST_DUAL_TENSION', 'knobs': {'antagonist_style': 'rival_duel'}}
            out['plot_pacing'] = {
                'base_id': 'PLOT_EMOTION_ESCALATION',
                'knobs': {'pacing_speed': 'layered_build', 'hook_style': 'relation_shift', 'payoff_ratio': 'deep_foreshadow'},
            }
            out['voice'] = {
                'base_id': 'VOICE_EMOTION_TENSION',
                'knobs': {'cadence': 'measured_layered', 'dialogue_mind': 'restrained_subtext'},
            }
        elif tropes & {'TR_TIANCHONG', 'TR_XIANHUN', 'TR_TUANCHONG', 'TR_MENGBAO'}:
            out['cast'] = {'base_id': 'CAST_DUAL_TENSION'}
            out['plot_pacing'] = {
                'base_id': 'PLOT_EMOTION_ESCALATION',
                'knobs': {'pacing_speed': 'fast_punchy', 'hook_style': 'relation_shift', 'payoff_ratio': 'frequent_payoff'},
            }
            out['voice'] = {
                'base_id': 'VOICE_EMOTION_TENSION',
                'knobs': {'cadence': 'smooth_flow', 'dialogue_mind': 'vivid_thought_sharp_talk'},
            }
        else:
            out['cast'] = {'base_id': 'CAST_DUAL_TENSION'}
            out['plot_pacing'] = {'base_id': 'PLOT_EMOTION_ESCALATION'}
            out['voice'] = {'base_id': 'VOICE_EMOTION_TENSION'}
    elif tropes & _MYSTERY_TROPES or (atoms & _MYSTERY_ATOMS):
        is_weird = bool((tropes & {'TR_GUITAN', 'TR_WUXIAN'}) or (atoms & {'AT_LINGYI', 'AT_KONGBU'}))
        out['world'] = {'base_id': 'WORLD_RULE_ANOMALY' if is_weird else 'WORLD_REALISTIC_INSTITUTION'}
        out['cast'] = {'base_id': 'CAST_MYSTERY_SUSPECTS'}
        out['plot_pacing'] = {
            'base_id': 'PLOT_CLUE_REVELATION',
            'knobs': {
                'pacing_speed': 'steady_wave',
                'hook_style': 'crisis_cliff' if is_weird else 'reveal_twist',
                'payoff_ratio': 'deep_foreshadow',
            },
        }
        out['voice'] = {
            'base_id': 'VOICE_EPIC_ATMOSPHERE' if is_weird else 'VOICE_HARD_REALISM',
            'knobs': {'cadence': 'measured_layered', 'dialogue_mind': 'restrained_subtext'},
        }
    elif tropes & _COURT_SCHEME_TROPES or 'AT_GONGTING' in atoms:
        is_ancient = bool(atoms & _ANCIENT_ATOMS)
        out['world'] = {'base_id': 'WORLD_GEOPOLITICAL_POWER' if is_ancient else 'WORLD_REALISTIC_INSTITUTION'}
        out['cast'] = {'base_id': 'CAST_POWER_ENSEMBLE'}
        out['plot_pacing'] = {
            'base_id': 'PLOT_FACTION_CHESS',
            'knobs': {'pacing_speed': 'layered_build', 'hook_style': 'crisis_cliff', 'payoff_ratio': 'balanced_arc'},
        }
        out['voice'] = {
            'base_id': 'VOICE_CLASSICAL_EDGE' if is_ancient else 'VOICE_STRATEGIC_GROUP',
            'knobs': {'cadence': 'measured_layered', 'dialogue_mind': 'restrained_subtext'},
        }
    elif 'TR_SHANGZHAN' in tropes:
        out['world'] = {'base_id': 'WORLD_REALISTIC_INSTITUTION'}
        out['cast'] = {'base_id': 'CAST_POWER_ENSEMBLE'}
        out['plot_pacing'] = {
            'base_id': 'PLOT_FACTION_CHESS',
            'knobs': {'pacing_speed': 'steady_wave', 'hook_style': 'payoff_anticipation', 'payoff_ratio': 'balanced_arc'},
        }
        out['voice'] = {
            'base_id': 'VOICE_STRATEGIC_GROUP',
            'knobs': {'cadence': 'smooth_flow', 'dialogue_mind': 'restrained_subtext'},
        }
    elif modern_martial(combo_profile):
        out['world'] = {'base_id': 'WORLD_REALISTIC_INSTITUTION'}
        out['cast'] = {'base_id': 'CAST_SLICE_COMMUNITY'}
        out['plot_pacing'] = {'base_id': 'PLOT_HYBRID_BALANCED'}
        out['voice'] = {'base_id': 'VOICE_HIGH_KINETIC'}
    elif (atoms & _FANTASY_ATOMS) or (tropes & _CULTIVATION_TROPES):
        out['world'] = {'base_id': 'WORLD_TRANSCENDENT_COST'}
        if (tropes & _SLICE_BUILD_TROPES) and not (tropes & {'TR_SHENGJI', 'TR_NIXI', 'TR_FEICHAI'}):
            out['cast'] = {'base_id': 'CAST_SLICE_COMMUNITY'}
            out['plot_pacing'] = {
                'base_id': 'PLOT_RESOURCE_GROWTH',
                'knobs': {'pacing_speed': 'steady_wave', 'hook_style': 'payoff_anticipation', 'payoff_ratio': 'frequent_payoff'},
            }
        elif 'TR_WUDI' in tropes:
            out['cast'] = {'base_id': 'CAST_LONE_BREAKER'}
            out['plot_pacing'] = {
                'base_id': 'PLOT_HYBRID_BALANCED',
                'knobs': {'pacing_speed': 'fast_punchy', 'hook_style': 'payoff_anticipation', 'payoff_ratio': 'frequent_payoff'},
            }
            out['voice'] = {
                'base_id': 'VOICE_HIGH_KINETIC',
                'knobs': {'cadence': 'kinetic_sharp', 'dialogue_mind': 'vivid_thought_sharp_talk'},
            }
        elif 'TR_FANREN' in tropes or 'TR_GOUDAO' in tropes:
            out['cast'] = {'base_id': 'CAST_LONE_BREAKER'}
            out['plot_pacing'] = {
                'base_id': 'PLOT_PRESSURE_BREAKTHROUGH',
                'knobs': {'pacing_speed': 'layered_build', 'hook_style': 'crisis_cliff', 'payoff_ratio': 'balanced_arc'},
            }
            out['voice'] = {
                'base_id': 'VOICE_CLASSICAL_EDGE',
                'knobs': {'cadence': 'measured_layered', 'dialogue_mind': 'restrained_subtext'},
            }
        elif 'AT_GAOWU' in atoms:
            out['cast'] = {'base_id': 'CAST_LONE_BREAKER'}
            out['plot_pacing'] = {
                'base_id': 'PLOT_PRESSURE_BREAKTHROUGH',
                'knobs': {'pacing_speed': 'fast_punchy', 'hook_style': 'payoff_anticipation', 'payoff_ratio': 'frequent_payoff'},
            }
            out['voice'] = {
                'base_id': 'VOICE_HIGH_KINETIC',
                'knobs': {'cadence': 'kinetic_sharp', 'dialogue_mind': 'vivid_thought_sharp_talk'},
            }
        else:
            out['cast'] = {'base_id': 'CAST_LONE_BREAKER'}
            out['plot_pacing'] = {'base_id': 'PLOT_PRESSURE_BREAKTHROUGH'}
    elif tropes & _SLICE_BUILD_TROPES:
        out['world'] = {'base_id': 'WORLD_GEOPOLITICAL_POWER' if (atoms & _ANCIENT_ATOMS) else 'WORLD_REALISTIC_INSTITUTION'}
        out['cast'] = {'base_id': 'CAST_SLICE_COMMUNITY'}
        out['plot_pacing'] = {
            'base_id': 'PLOT_RESOURCE_GROWTH',
            'knobs': {'pacing_speed': 'steady_wave', 'hook_style': 'payoff_anticipation', 'payoff_ratio': 'frequent_payoff'},
        }
        out['voice'] = {
            'base_id': 'VOICE_CLASSICAL_EDGE' if (atoms & _ANCIENT_ATOMS) else 'VOICE_NET_VERNACULAR',
            'knobs': {'cadence': 'smooth_flow', 'dialogue_mind': 'vivid_thought_sharp_talk'},
        }
    elif atoms & _SCIFI_ATOMS or (tropes & _SYSTEM_TROPES) or 'AT_YOUXI' in atoms:
        is_sandbox = bool((tropes & _SYSTEM_TROPES) or 'AT_YOUXI' in atoms or 'AT_XITONG' in atoms)
        out['world'] = {'base_id': 'WORLD_SYSTEM_SANDBOX' if is_sandbox else 'WORLD_SPECULATIVE_ECOLOGY'}
        out['cast'] = {'base_id': 'CAST_SQUAD_COMPLEMENT' if ('AT_MOSHI' in atoms or 'AT_KEHUAN' in atoms) else 'CAST_LONE_BREAKER'}
        out['plot_pacing'] = {
            'base_id': 'PLOT_GOAL_MISSION_LOOP',
            'knobs': {'pacing_speed': 'fast_punchy', 'hook_style': 'crisis_cliff', 'payoff_ratio': 'frequent_payoff'},
        }
    elif atoms & _ANCIENT_ATOMS or (tropes & _WAR_CONQUEST_TROPES):
        out['world'] = {'base_id': 'WORLD_GEOPOLITICAL_POWER'}
        out['cast'] = {'base_id': 'CAST_POWER_ENSEMBLE'}
        out['plot_pacing'] = {'base_id': 'PLOT_FACTION_CHESS'}
        out['voice'] = {'base_id': 'VOICE_CLASSICAL_EDGE'}

    return out


def compile_pillar_mold(library: Any, combo_profile: dict[str, Any], assets: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compile combo-strict 4-pillar mold (`world`, `cast`, `plot_pacing`, `voice`) aware of channel & tropes."""
    from nw.craft_specs import auto_select_craft_profiles
    legacy_types = list(combo_profile.get('legacy_type_ids') or ())
    cid = str(combo_profile.get('id') or '')
    profiles = auto_select_craft_profiles(
        legacy_types, library=library, combo_id=cid or None, combo_profile=combo_profile,
    )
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
        raise ValueError('专属写作模板参数需要是对象')
    current = get_combo_playbook(library, combo_id)
    cid = current['combo_id']
    dna = deepcopy(current['product_dna'])
    qa = deepcopy(current['qa_rubric'])
    mold = deepcopy(current['pillar_mold'])
    slots = deepcopy(current['step_slots'])

    if isinstance(raw_dna := body.get('product_dna'), dict):
        for k in (
            'channel_positioning', 'reader_promise', 'core_payoff_formula', 'emotion_engine', 'tropes_focus',
            'protagonist_craft_dna', 'cast_charm_dna', 'pov_and_distance_dna', 'camera_and_scene_dna', 'transition_and_pacing_dna',
        ):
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
            **({'selection': deepcopy(dna['selection'])} if isinstance(dna.get('selection'), dict) else {}),
            'combo_label': str(dna.get('combo_label') or ''),
            'channel': str(dna.get('channel') or ''),
            'channel_positioning': str(dna.get('channel_positioning') or ''),
            'reader_promise': str(dna.get('reader_promise') or ''),
            'core_payoff_formula': str(dna.get('core_payoff_formula') or ''),
            'emotion_engine': str(dna.get('emotion_engine') or ''),
            'pacing_speed': str(dna.get('pacing_speed') or 'steady_wave'),
            'scale_and_pacing_matrix': dict(dna.get('scale_and_pacing_matrix') or {}),
            'ledger_slots': list(dna.get('ledger_slots') or ()),
            'prose_breath_profile': str(dna.get('prose_breath_profile') or ''),
            'protagonist_craft_dna': str(dna.get('protagonist_craft_dna') or ''),
            'cast_charm_dna': str(dna.get('cast_charm_dna') or ''),
            'pov_and_distance_dna': str(dna.get('pov_and_distance_dna') or ''),
            'camera_and_scene_dna': str(dna.get('camera_and_scene_dna') or ''),
            'transition_and_pacing_dna': str(dna.get('transition_and_pacing_dna') or ''),
            'anti_drift_redlines': list(dna.get('anti_drift_redlines') or ())[:5],
        },
        'qa_rubric': {
            'rubric_title': str(qa.get('rubric_title') or ''),
            'checks': list(qa.get('checks') or ())[:5],
            'forbidden_drift': list(qa.get('forbidden_drift') or ())[:5],
        },
        'step_slots': compact_slots,
    }


def _format_scale_matrix_lines(dna: dict[str, Any], *, detailed: bool = True) -> list[str]:
    mat = dna.get('scale_and_pacing_matrix') if isinstance(dna.get('scale_and_pacing_matrix'), dict) else {}
    if not mat:
        return []
    out: list[str] = []
    tier = str(mat.get('tier_label') or '').strip()
    vols = str(mat.get('recommended_volumes') or '').strip()
    ch_est = _chapter_count_estimate(mat.get('target_words'), mat.get('chapter_min_words'),
                                     mat.get('chapter_max_words'), mat.get('chapter_count'))
    ch_bud = str(mat.get('chapter_word_budget') or '').strip()
    ratio = str(mat.get('chapter_weight_ratio') or '').strip()
    span = str(mat.get('event_span_guidance') or '').strip()
    speed_adj = str(mat.get('speed_adjustment') or '').strip()
    esc = str(mat.get('stage_escalation_rule') or '').strip()
    head_bits = [b for b in (tier, vols, ch_est) if b]
    if head_bits:
        out.append('- 【篇幅 × 流派总控】：' + '｜'.join(head_bits))
    if ch_bud or ratio:
        out.append('- 单章体量与呼吸配比：' + '｜'.join(b for b in (f'单章 {ch_bud}' if ch_bud else '', f'重中轻配比 {ratio}' if ratio else '') if b))
    if span:
        out.append(f'- 本篇幅单事件弹性跨度：{span}')
    if detailed and speed_adj:
        out.append(f'- 本流派节奏哲学：{speed_adj}')
    if detailed and esc:
        out.append(f'- 跨卷梯度与天花板控制：{esc}')
    return out


def format_playbook_for_step(
    playbook: dict[str, Any] | None,
    step_id: str,
    *,
    stage_engine: dict[str, Any] | None = None,
    context_text: str = '',
    chapter_index: int = 1,
    narrative_person: str = '',
    substep: str = '',
) -> str:
    """Render a crisp, deduplicated step-scoped block from Combo Playbook × Length Matrix × Paradigm × Runtime Craft."""
    if not isinstance(playbook, dict) or not playbook.get('combo_id'):
        return ''
    dna = playbook.get('product_dna') if isinstance(playbook.get('product_dna'), dict) else {}
    qa = playbook.get('qa_rubric') if isinstance(playbook.get('qa_rubric'), dict) else {}
    lbl = str(dna.get('combo_label') or playbook.get('combo_id') or '')
    lock_tag = f"（已锁定 v{playbook.get('version', 1)}）" if playbook.get('locked') else f"（配方 v{playbook.get('version', 1)}）"
    if step_id == 'book_outline' and substep.upper() in ('1A', '1B'):
        # The project card supplies the actual genre/trope definitions and chosen length.
        # Keep the author's saved playbook choices without sending the default chapter
        # formula, future tracking fields or a second, inferred length to the outline writer.
        if playbook.get('locked') or playbook.get('version', 1) != 1:
            selected = [str(dna[key]) for key in ('reader_promise', 'core_payoff_formula') if dna.get(key)]
            if selected:
                return '\n'.join([f'【{lbl} · 本书选用的创作参考】', *selected])
        return ''
    redlines = [str(x).strip() for x in (dna.get('anti_drift_redlines') or ()) if str(x).strip()]
    ledger_slots = [str(x).strip() for x in (dna.get('ledger_slots') or ()) if str(x).strip()]

    paradigm_slot = ''
    try:
        from nw.narrative_paradigms import PARADIGMS, format_paradigm_slot_for_step, resolve_narrative_paradigm
        pid = str(dna.get('paradigm_id') or '').strip().upper()
        if pid in PARADIGMS:
            p_obj = dict(PARADIGMS[pid])
            p_obj['overlay_plugins'] = tuple(dna.get('overlay_plugins') or ())
        else:
            p_obj = resolve_narrative_paradigm(
                combo_profile={'channel': dna.get('channel') or 'male', 'label': lbl},
                brief_text=lbl,
            )
        paradigm_slot = format_paradigm_slot_for_step(
            p_obj,
            substep or step_id,
            stage_engine=stage_engine,
            context_text=context_text,
            chapter_index=chapter_index,
            narrative_person=narrative_person,
        )
    except Exception:
        paradigm_slot = ''

    def _with_slot(lines_list: list[str]) -> str:
        base_txt = '\n'.join(lines_list)
        out = (base_txt + '\n\n' + paradigm_slot) if paradigm_slot else base_txt
        return _soften_conceptual_prose(out)

    selection = dna.get('selection')
    if step_id in ('volume_outline', 'chapter_card') and substep:
        method = combination_plot_method(selection, substep.upper())
        if method:
            chosen = ''
            if playbook.get('locked') or playbook.get('version', 1) != 1:
                chosen = str(dna.get('core_payoff_formula') or '')
            return '\n'.join(filter(None, (method, chosen)))

    if step_id == 'story_cards' and modern_martial(selection):
        by_task = {
            'STORY_CARDS': '从已有世界规则看谁能认定人物的本事，以及旁人如何据此决定是否信任他。',
            '2A': '谁能认定一个人的实际本事？若公开评价和他的真本事有出入，哪些机会会受影响？',
            '2B': '同样的实力可能意味着出路、责任或竞争。人物自己的生活里，哪件事值得他去争取？',
            '2C': '分开亲眼见过主角实力的人和只听说过评价的人，看他们各自敢把什么事托付给他。',
        }
        task = (substep or step_id).upper()
        if task in by_task:
            return f'【{lbl} · 建卡参考】\n' + by_task[task]

    if step_id == 'book_outline':
        lines = [f'【流派 × 总字数篇幅总控蓝图 · {lbl}{lock_tag}】']
        lines.extend(_format_scale_matrix_lines(dna, detailed=True))
        if dna.get('channel_positioning'):
            lines.append(f"- 频道定位：{dna['channel_positioning']}")
        if dna.get('reader_promise'):
            lines.append(f"- 核心读者承诺：{dna['reader_promise']}")
        if dna.get('core_payoff_formula'):
            lines.append(f"- 核心看点引擎：{dna['core_payoff_formula']}")
        if dna.get('protagonist_craft_dna'):
            lines.append(f"- 本赛道主角塑造 DNA：{dna['protagonist_craft_dna']}")
        if redlines and not paradigm_slot:
            lines.append('- 风味把握要点：' + '；'.join(redlines[:2]))
        return _with_slot(lines)

    if step_id == 'story_cards':
        _sub_u = str(substep or '').strip().upper()
        lines = [f'【本流派组合 · 建卡参考 · {lbl}{lock_tag}】']
        if _sub_u == '2A':
            if ledger_slots:
                lines.append('- 本题材世界与资源必追踪状态项：' + ' / '.join(ledger_slots))
            if dna.get('exposition_style'):
                lines.append('- 标明规则在哪些条件下生效，谁有权执行，对资源、资格与选择有什么影响。')
        elif _sub_u == '2B':
            if dna.get('protagonist_craft_dna'):
                lines.append(f"- 主角塑造基调：{dna['protagonist_craft_dna']}")
            if dna.get('cast_charm_dna'):
                lines.append(f"- 配角群像基调：{dna['cast_charm_dna']}")
        elif _sub_u == '2C':
            if dna.get('cast_charm_dna'):
                lines.append(f"- 群像立场与关系基调：{dna['cast_charm_dna']}")
            if ledger_slots:
                lines.append('- 关系与信息差追踪项：' + ' / '.join(ledger_slots))
        else:
            lines.extend(_format_scale_matrix_lines(dna, detailed=False))
            if dna.get('channel_positioning'):
                lines.append(f"- 频道隔离定位：{dna['channel_positioning']}")
            if dna.get('protagonist_craft_dna'):
                lines.append(f"- 主角认知与处世 DNA：{dna['protagonist_craft_dna']}")
            if dna.get('cast_charm_dna'):
                lines.append(f"- 配角人格魅力 DNA：{dna['cast_charm_dna']}")
            if ledger_slots:
                lines.append('- 本题材世界与角色必追踪账本项：' + ' / '.join(ledger_slots))
        if redlines and not paradigm_slot:
            lines.append('- 建卡风味把握要点：' + '；'.join(redlines[:2]))
        return _with_slot(lines)

    if step_id == 'volume_outline':
        _sub_u = str(substep or '').strip().upper()
        lines = [f'【本流派组合 · 分卷与节奏参考 · {lbl}{lock_tag}】']
        if _sub_u == '3B':
            lines.extend(_format_scale_matrix_lines(dna, detailed=False))
            if dna.get('emotion_engine'):
                lines.append(f"- 本类型情绪波浪：{dna['emotion_engine']}")
            if dna.get('transition_and_pacing_dna'):
                lines.append('- 分章保留事件实际经历的时间和改变其进程的环节，重复过程可合并。')
        elif _sub_u == '3C':
            if dna.get('emotion_engine'):
                lines.append(f"- 本批次情绪呼吸参考：{dna['emotion_engine']}")
            if ledger_slots:
                lines.append('- 本批次持续追踪状态槽位：' + ' / '.join(ledger_slots))
        else:
            lines.extend(_format_scale_matrix_lines(dna, detailed=True))
            if dna.get('core_payoff_formula'):
                lines.append(f"- 阶段高潮兑现引擎：{dna['core_payoff_formula']}")
            if dna.get('emotion_engine'):
                lines.append(f"- 本类型情绪波浪：{dna['emotion_engine']}")
            if ledger_slots:
                lines.append('- 本卷持续追踪状态槽位：' + ' / '.join(ledger_slots))
        return _with_slot(lines)

    if step_id == 'chapter_card':
        _sub_u = str(substep or '').strip().upper()
        lines = [f'【本书流派组合卡 · {lbl}{lock_tag}】']
        # Keep prose treatments in draft_chapter. A chapter card plans what
        # happens, through whose perspective, and which facts can be disclosed.
        # Retain the selected approach as a label without forwarding the writer's instructions.
        design_keys = {
            '4A': ('pov_and_distance_dna',),
            '4B': ('camera_and_scene_dna', 'transition_and_pacing_dna'),
        }.get(_sub_u, ('pov_and_distance_dna', 'camera_and_scene_dna', 'transition_and_pacing_dna'))
        labels = [m[1] for key in design_keys
                  if (m := re.match(r'【([^】]+)】', str(dna.get(key) or '').strip()))]
        if labels:
            lines.append('- 视角与分场参考（以本书已定人称为准）　' + ' / '.join(labels))
        if _sub_u != '4B':
            if narrative_person:
                lines.append(f'- 本书人称：{narrative_person}')
            lines.append('- 视角安排依据每场谁在场、谁知道什么以及消息传递到哪一步。')
        if _sub_u != '4A':
            if dna.get('core_payoff_formula'):
                lines.append(f"- 本组合爽点与看点闭环：{dna['core_payoff_formula']}")
            if dna.get('emotion_engine'):
                lines.append(f"- 情绪呼吸走向：{dna['emotion_engine']}")
            lines.append('- 按章纲划分事件段落，标出哪件事改变了进程、结果如何引出下一场。')
        if ledger_slots:
            lines.append('- 本章留心承接的状态项：' + ' / '.join(ledger_slots))
        return _with_slot(lines)

    if step_id == 'draft_chapter':
        # Ultra-lean Step 5 drafting guide (v6.0): design-layer DNA stays in Steps 1–4;
        # the writer receives ONLY concise prose feel, POV/scene lens, and pacing breath.
        from nw.director_lens import clip_clean_sentence
        lines = [f'【本产品专属风味与看点落点 · {lbl}{lock_tag}】']
        if dna.get('prose_breath_profile'):
            lines.append(f"- 正文呼吸：{dna['prose_breath_profile']}")
        if dna.get('protagonist_craft_dna'):
            lines.append(f"- 本赛道主角写法 DNA：{clip_clean_sentence(str(dna['protagonist_craft_dna']).strip(), 200)}")
        if dna.get('pov_and_distance_dna'):
            lines.append(f"- 视角距离：{dna['pov_and_distance_dna']}")
        if dna.get('camera_and_scene_dna'):
            lines.append(f"- 现场画面：{dna['camera_and_scene_dna']}")
        if dna.get('transition_and_pacing_dna'):
            lines.append(f"- 推进节奏：{dna['transition_and_pacing_dna']}")
        return _with_slot(lines)

    if step_id == 'review_and_update':
        lines = [f'【{qa.get("rubric_title") or (lbl + " · 专属审稿质检尺")}{lock_tag}】']
        if dna.get('prose_breath_profile'):
            lines.append(f"- 语感与呼吸基准：{dna['prose_breath_profile']}")
        if ledger_slots:
            lines.append('- 状态与游标回写重点槽位：' + ' / '.join(ledger_slots))
        for chk in (qa.get('checks') or ())[:3]:
            if str(chk).strip():
                lines.append(f'- 专属验收：{str(chk).strip()}')
        return _with_slot(lines)

    return ''


def _playbook_step_techniques(playbook: dict[str, Any], step_id: str) -> list[dict[str, str]]:
    raw = playbook.get('genre_techniques')
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for t in raw:
        if not isinstance(t, dict):
            continue
        tsteps = t.get('target_steps') or ()
        if step_id in tsteps or not tsteps:
            ttl = str(t.get('title') or '').strip()
            pat = str(t.get('pattern_text') or '').strip()
            if ttl and pat:
                out.append({'title': ttl, 'pattern_text': pat})
    return out


_LEGACY_GENRE_TO_ATOM: dict[str, str] = {
    'GENRE_XUANHUAN': 'AT_XUANHUAN',
    'GENRE_XIANXIA': 'AT_XIANXIA',
    'GENRE_QIHUAN': 'AT_QIHUAN',
    'GENRE_WUXIA': 'AT_WUXIA',
    'GENRE_DUSHI': 'AT_DUSHI',
    'GENRE_LISHI': 'AT_LISHI',
    'GENRE_JUNSHI': 'AT_JUNSHI',
    'GENRE_KEHUAN': 'AT_KEHUAN',
    'GENRE_MOSHI': 'AT_MOSHI',
    'GENRE_SAIBO': 'AT_SAIBO',
    'GENRE_XUANYI': 'AT_XUANYI',
    'GENRE_TUILI': 'AT_TUILI',
    'GENRE_LINGYI': 'AT_LINGYI',
    'GENRE_KONGBU': 'AT_KONGBU',
    'GENRE_YANQING': 'AT_YANQING',
    'GENRE_GONGTING': 'AT_GONGTING',
    'GENRE_YOUXI': 'AT_YOUXI',
    'GENRE_DIANJING': 'AT_DIANJING',
    'GENRE_TIYU': 'AT_TIYU',
    'GENRE_ZHICHANG': 'AT_ZHICHANG',
}

_KEYWORD_ATOM_TROPE_HINTS: tuple[tuple[str, str, str], ...] = (
    ('高武', 'AT_GAOWU', ''),
    ('系统', 'AT_XITONG', 'TR_XITONG'),
    ('面板', 'AT_XITONG', 'TR_XITONG'),
    ('破限', 'AT_GAOWU', 'TR_SHENGJI'),
    ('签到', '', 'TR_QIANDAO'),
    ('模拟', '', 'TR_MONI'),
    ('凡人流', 'AT_GUDIAN_XX', 'TR_FANREN'),
    ('苟道', '', 'TR_GOUDAO'),
    ('无敌流', '', 'TR_WUDI'),
    ('升级流', '', 'TR_SHENGJI'),
    ('逆袭', '', 'TR_NIXI'),
    ('宗门', '', 'TR_ZONGMEN'),
    ('家族', '', 'TR_JIAZU'),
    ('权谋', '', 'TR_QUANMOU'),
    ('宅斗', '', 'TR_ZHAIDOU'),
    ('宫斗', 'AT_GONGTING', 'TR_GONGDOU'),
    ('甜宠', 'AT_YANQING', 'TR_TIANCHONG'),
    ('先婚后爱', 'AT_YANQING', 'TR_XIANHUN'),
    ('火葬场', 'AT_YANQING', 'TR_HUOZANG'),
    ('种田', '', 'TR_ZHONGTIAN'),
    ('基建', '', 'TR_JIJIAN'),
    ('悬疑', 'AT_XUANYI', 'TR_TANAN'),
    ('诡谈', 'AT_LINGYI', 'TR_GUITAN'),
    ('无限流', '', 'TR_WUXIAN'),
    ('马甲', '', 'TR_MAJIA'),
)


def resolve_runtime_combo_playbook(
    reference: dict[str, Any] | None = None,
    prefs: dict[str, Any] | None = None,
    *,
    brief_text: str = '',
) -> dict[str, Any] | None:
    """Return a frozen combo playbook if stored, or dynamically compile one from genres/combo/brief.

    Guarantees Steps 1–6 ALWAYS receive vivid, genre-native product DNA, payoff formula,
    POV/camera strategy, and 35-genre micro-craft techniques even when `library.db` has no
    pre-saved row in `combo_playbooks`!
    """
    card = (reference.get('card') if isinstance(reference, dict) and isinstance(reference.get('card'), dict) else {})
    prefs_d = prefs if isinstance(prefs, dict) else {}
    lp = card.get('length_preferences') if isinstance(card.get('length_preferences'), dict) else {}
    tw_raw = prefs_d.get('target_words') or lp.get('target_words') or prefs_d.get('total_words') or lp.get('total_words')
    target_words = int(tw_raw) if isinstance(tw_raw, (int, float)) and int(tw_raw) > 0 else None
    length_mode = str(prefs_d.get('length_mode') or lp.get('length_mode') or '').strip()

    length_prefs = {**lp, **{k: v for k, v in prefs_d.items() if v is not None}}

    # 1) Reuse explicit frozen playbook when available — enrich dynamically with length matrix if absent
    stored_pb = card.get('combo_playbook') if isinstance(card.get('combo_playbook'), dict) else None
    if not stored_pb and isinstance(prefs_d.get('combo_playbook'), dict):
        stored_pb = prefs_d['combo_playbook']
    if stored_pb and stored_pb.get('combo_id') and isinstance(stored_pb.get('product_dna'), dict):
        pb_copy = deepcopy(stored_pb)
        sdna = pb_copy['product_dna']
        selected = card.get('combo_profile') or prefs_d.get('combo_profile')
        if isinstance(selected, dict) and selected.get('main_type'):
            sdna['selection'] = {k: selected[k] for k in ('main_type', 'sub_types', 'tropes') if k in selected}
            if sdna.get('core_payoff_formula') == LEGACY_MARTIAL_FORMULA:
                current_dna, _ = compile_product_dna(selected)
                sdna['core_payoff_formula'] = current_dna['core_payoff_formula']
        existing_mat = sdna.get('scale_and_pacing_matrix') if isinstance(sdna.get('scale_and_pacing_matrix'), dict) else {}
        selected_total = target_words or existing_mat.get('target_words')
        speed = str(sdna.get('pacing_speed') or existing_mat.get('pacing_speed') or 'steady_wave')
        if length_mode == 'micro_short' or (selected_total and selected_total <= 35_000):
            speed = 'fast_punchy'
        current = _scale_and_pacing_matrix(selected_total, speed, length_mode, length_prefs)
        if not existing_mat or selected_total != existing_mat.get('target_words'):
            sdna['scale_and_pacing_matrix'] = current
        else:
            # Refresh derived length fields even when only the author's chapter
            # length/count changed. The frozen playbook and its craft choices stay intact.
            for key in ('estimated_chapters', 'chapter_word_budget', 'chapter_min_words',
                        'chapter_max_words', 'chapter_hard_max'):
                existing_mat[key] = current[key]
            if current.get('chapter_count'):
                existing_mat['chapter_count'] = current['chapter_count']
            else:
                existing_mat.pop('chapter_count', None)
            if length_prefs.get('volume_count') or current.get('chapter_count'):
                existing_mat['recommended_volumes'] = current['recommended_volumes']
        return pb_copy

    # 2) Infer combo_profile from card.combo_profile, prefs.combo_profile, card.genres, prefs & brief_text
    _raw_cp = card.get('combo_profile') if isinstance(card.get('combo_profile'), dict) and card.get('combo_profile') else prefs_d.get('combo_profile')
    cp = dict(_raw_cp) if isinstance(_raw_cp, dict) else {}
    genres_list = card.get('genres') if isinstance(card.get('genres'), list) else []
    genre_ids: list[str] = [
        str(g.get('id') or '').strip() for g in genres_list if isinstance(g, dict) and str(g.get('id') or '').strip()
    ]
    for gid in (prefs_d.get('genre_ids') or ()):
        gs = str(gid or '').strip()
        if gs and gs not in genre_ids:
            genre_ids.append(gs)
    genre_names: list[str] = [
        str(g.get('name') or '').strip() for g in genres_list if isinstance(g, dict) and str(g.get('name') or '').strip()
    ]
    idea_blob = ' '.join(filter(None, (
        str(card.get('title') or ''),
        str(card.get('author_idea') or ''),
        str(cp.get('label') or ''),
        ' '.join(genre_names),
        str(brief_text or '')[:600],
    )))

    if not cp and not genre_ids and not idea_blob.strip():
        return None

    channel = str(cp.get('channel') or prefs_d.get('channel') or '').strip().lower()
    if channel not in ('male', 'female'):
        if any(tok in idea_blob for tok in ('女频', '言情', '甜宠', '大女主', '先婚后爱', '宫斗', '宅斗', '团宠')):
            channel = 'female'
        else:
            channel = 'male'

    main_type = str(cp.get('main_type') or '').strip()
    sub_types = [str(x).strip() for x in (cp.get('sub_types') or ()) if str(x or '').strip()]
    tropes = [str(x).strip() for x in (cp.get('tropes') or ()) if str(x or '').strip()]
    trope_names = [str(x).strip() for x in (cp.get('trope_names') or ()) if str(x or '').strip()]

    for gid in (() if main_type else genre_ids):
        atom = _LEGACY_GENRE_TO_ATOM.get(gid)
        if atom:
            if not main_type:
                main_type = atom
            elif atom != main_type and atom not in sub_types:
                sub_types.append(atom)

    _explicit_combo_locked = bool(cp.get('main_type') and cp.get('tropes'))
    _neg_prefix_re = re.compile(r'(?:不靠|不用|不要|没有|无|非|拒绝|别用|禁)\s*$')
    for kw, atom_hint, trope_hint in (() if _explicit_combo_locked else _KEYWORD_ATOM_TROPE_HINTS):
        if kw in idea_blob:
            # Skip negated mentions such as "不靠系统白送" or "无系统"
            positive_hit = False
            start_pos = 0
            while True:
                idx_kw = idea_blob.find(kw, start_pos)
                if idx_kw < 0:
                    break
                left_ctx = idea_blob[max(0, idx_kw - 4):idx_kw]
                if not _neg_prefix_re.search(left_ctx):
                    positive_hit = True
                    break
                start_pos = idx_kw + len(kw)
            if not positive_hit:
                continue
            if atom_hint:
                if not main_type:
                    main_type = atom_hint
                elif atom_hint != main_type and atom_hint not in sub_types:
                    sub_types.append(atom_hint)
            if trope_hint and trope_hint not in tropes:
                tropes.append(trope_hint)
                if kw not in trope_names:
                    trope_names.append(kw)

    if not main_type and not tropes and not genre_ids:
        return None

    label = str(cp.get('label') or '').strip()
    if not label:
        from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, TROPE_MAP
        _atom_alias = {
            'AT_JINGYING': '经营', 'AT_SHANGZHAN': '商战', 'AT_ZHONGTIAN': '种田',
            'AT_JIJIAN': '基建', 'AT_XIANSHI': '现实', 'AT_GUDAI': '古代',
        }
        ch_lbl = '女频' if channel == 'female' else '男频'
        atom_names = [
            str((ATOMIC_TYPE_MAP.get(a) or {}).get('name') or _atom_alias.get(a) or a)
            for a in ([main_type, *sub_types] if main_type else sub_types)
            if a
        ]
        if atom_names:
            g_lbl = ' + '.join(dict.fromkeys(atom_names[:3]))
        elif genre_names:
            g_lbl = ' · '.join(genre_names[:3])
        else:
            g_lbl = '综合'
        resolved_trope_names = [
            str((TROPE_MAP.get(t) or {}).get('name') or t)
            for t in tropes
            if t
        ]
        for tn in trope_names:
            if tn and not any(tn in x or x in tn for x in resolved_trope_names):
                resolved_trope_names.append(tn)
        t_lbl = ' / '.join(dict.fromkeys(resolved_trope_names[:4]))
        label = f'{ch_lbl} › {g_lbl}' + (f' › {t_lbl}' if t_lbl else '')

    synth_profile = {
        'id': str(cp.get('id') or card.get('combo_id') or prefs_d.get('combo_id') or f'auto:{channel}:{main_type or "general"}'),
        'label': label,
        'channel': channel,
        'main_type': main_type,
        'sub_types': sub_types,
        'tropes': tropes,
        'trope_names': trope_names,
    }
    dna, qa = compile_product_dna(synth_profile, target_words=target_words, length_mode=length_mode,
                                  length_preferences=length_prefs)

    # Attach matching 35-main-genre concrete craft technique packs directly so every step sees vivid genre craft!
    matched_techs: list[dict[str, Any]] = []
    try:
        from nw.studio.genre_craft_packs_35 import ALL_35_GENRE_TECHNIQUE_PACKS
        want_gtags = set(genre_ids)
        atom_to_genre = {v: k for k, v in _LEGACY_GENRE_TO_ATOM.items()}
        for a in (main_type, *sub_types):
            if g := atom_to_genre.get(a):
                want_gtags.add(g)
        if modern_martial(synth_profile):
            want_gtags.discard('GENRE_XUANHUAN')
            want_gtags.add('GENRE_DUSHI')
        for pack in ALL_35_GENRE_TECHNIQUE_PACKS:
            ptags = set(pack.get('genre_tags') or ())
            if want_gtags & ptags:
                matched_techs.append({
                    'id': pack.get('id', ''),
                    'title': pack.get('title', ''),
                    'target_steps': list(pack.get('target_steps') or ()),
                    'pattern_text': pack.get('pattern_text', ''),
                    'boundary_text': pack.get('boundary_text', ''),
                })
    except Exception:
        matched_techs = []

    return {
        'combo_id': synth_profile['id'],
        'version': 1,
        'locked': False,
        'product_dna': dna,
        'qa_rubric': qa,
        'genre_techniques': matched_techs[:4],
    }
