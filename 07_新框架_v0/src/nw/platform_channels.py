"""Four-platform writing-step channel registry (Fanqie / Qidian / Jinjiang / Qimao).

Universal novel craft (living character depth, action-and-attitude voice,
tension-release breathing, protagonist agency, payoff closure) lives inside
Steps 1-6 themselves and is shared by all platforms.

This module carries ONLY pure platform-differentiating editorial weights,
pacing posture, reader expectations, and packaging focus — zero concrete
anecdotes, zero explanation labels, zero prescriptive bans, zero fixed
templates. Default channel: ``fanqie`` (番茄小说).
"""
from __future__ import annotations

from typing import Any

DEFAULT_PLATFORM_CHANNEL = 'fanqie'

_PLATFORM_ALIASES: dict[str, str] = {
    'fanqie': 'fanqie',
    'tomato': 'fanqie',
    'fq': 'fanqie',
    '番茄': 'fanqie',
    '番茄小说': 'fanqie',
    'qidian': 'qidian',
    'qd': 'qidian',
    '起点': 'qidian',
    '起点中文网': 'qidian',
    '起点读书': 'qidian',
    'jinjiang': 'jinjiang',
    'jjwxc': 'jinjiang',
    'jj': 'jinjiang',
    '晋江': 'jinjiang',
    '晋江文学城': 'jinjiang',
    'qimao': 'qimao',
    'qm': 'qimao',
    '七猫': 'qimao',
    '七猫小说': 'qimao',
    '七猫免费小说': 'qimao',
}

PLATFORM_CHANNELS: dict[str, dict[str, Any]] = {
    'fanqie': {
        'id': 'fanqie',
        'name': '番茄小说',
        'badge': '默认通道 · 平台差异层',
        'status': 'ready',
        'title_max_chars': 15,
        'synopsis_max_chars': 300,
        'summary': '外层强抓核、开篇低门槛快入戏、明快追读节奏、商业化付费节点与移动端顺畅阅读。',
        'steps': {
            'draft_prose_compact': '平台通道（番茄小说）：段落疏朗，说话人清楚。人物的第一反应已显出性情，读者就能自己会意。',
            'direction': '【番茄通道 · 立项】用通俗易懂的核心设定说明读者会期待什么，什么能让这种期待持续。',
            'book_outline': {
                '1A': (
                    '【番茄通道 · 1A】读者为什么容易代入主角的追求？这份期待怎样随主角成长而变化？'
                ),
                '1B': (
                    '【番茄通道 · 1B】设计读者期待的重大转折，写清主角以什么办法改变局势，各方的应对又怎样影响了结果。'
                ),
            },
            'story_cards': {
                '2A': '【番茄通道 · 2A 世界卡侧重】规则紧贴选择制约、资源竞争与升级阶梯，精简正文用不上的静态百科。',
                '2B': '【番茄通道 · 2B 人物卡侧重】强化核心人物辨识度、清晰成长轨迹与行为逻辑反差，避免完美无瑕的工具人或面目模糊的配角。',
                '2C': '【番茄通道 · 2C 关系网侧重】从一次实际来往写出双方的亲疏、信任和不同立场。',
            },
            'volume_outline': {
                '3A': '【番茄通道 · 3A 卷纲侧重】让读者看得见主角一路争取的东西，在值得期待的地方给足篇幅。',
                '3B': '【番茄通道 · 3B 章纲侧重】相邻章节接着前章的结果往下发展，交代本章发生了哪些事、哪次行动改变了进程。',
                '3C': '【番茄通道 · 3C 续排侧重】从前一批最后写到的地方接起，读者已看明白的过程可以跳过。',
            },
            'chapter_card': {
                '4A': '【番茄通道 · 4A 视角侧重】标明开场的视角人物、时空位置和此时已知的事实。',
                '4B': '【番茄通道 · 4B 分场侧重】按章纲安排各场承接哪件事，哪里发生转折，后果如何引出下一场。',
            },
            'draft_prose': (
                '【番茄通道 · 正文阅读侧重】\n'
                '- 适配移动端阅读：段落疏朗清爽、对白利落，少用密闭说明文长段；从活人现场直接起笔，背景随行动自然渗出。'
            ),
            'review': (
                '【番茄通道 · 第 6 步审稿底层体检】\n'
                '1. 本章最值得读的经历写到了吗？主次难辨时再逐场清点谁在扛事，看主角自己的判断和做法是否被旁人代讲。\n'
                '2. 查滞点与呼吸感：定位读着慢或平的段落，区分有效蓄压与原地重复，读到结尾能否看出事情办到了哪里。\n'
                '3. 查动作态度立人：核对人物是否靠具体做法与第一反应先后显出性情，挑出多余的旁白性格标签与事后解释。\n'
                '4. 查移动端流畅度：指出拖慢阅读的大段静态科普或过密长段。'
            ),
        },
    },
    'qidian': {
        'id': 'qidian',
        'name': '起点中文网',
        'badge': '大世界强主线通道（基础版）',
        'status': 'baseline',
        'title_max_chars': 15,
        'synopsis_max_chars': 400,
        'summary': '大世界观纵深、强主线推演、体系严谨与长中短伏笔并行。',
        'steps': {
            'draft_prose_compact': '平台通道（起点中文网）：白描清亮、世界质感扎实；规则在行动与交易中自然显露，靠做法与反应顺序立分寸，省去空泛旁白。',
            'direction': '【起点通道 · 立项差异重心】重世界格局纵深、体系严密与清晰的长线追求。',
            'book_outline': '【起点通道 · 大纲差异重心】搭建自洽的世界阶梯、多方势力棋盘与多卷递进主线，确保前中后期天花板与力量体系严密不崩。',
            'story_cards': '【起点通道 · 建卡差异重心】世界规则讲清成本、边界与运行秩序；人物各有独立立场与长线弧光，群像立体不脸谱。',
            'volume_outline': '【起点通道 · 卷章差异重心】允许核心事件与历练蓄势厚积跨多章层层发酵，长中短线伏笔交织，靠格局推进与扎实破局撑起追读。',
            'chapter_card': '【起点通道 · 分场差异重心】兼顾大场景格局与扎实行动因果，主角稳步扛起主线推进并保有独立推演、修行与布局空间。',
            'draft_prose': '【起点通道 · 正文阅读侧重】白描清亮、世界质感扎实，规则在行动与交易中自然显露，动作做法与反应顺序立住人物分寸。',
            'review': '【起点通道 · 审稿体检侧重】核对世界规则一致性、主角主动推进度、伏笔回收连贯性与长线战力/资源自洽。',
        },
    },
    'jinjiang': {
        'id': 'jinjiang',
        'name': '晋江文学城',
        'badge': '强人设细腻情感通道（基础版）',
        'status': 'baseline',
        'title_max_chars': 14,
        'synopsis_max_chars': 350,
        'summary': '人设鲜明讨喜、情感细腻拉扯、关系演变与情绪价值到位。',
        'steps': {
            'draft_prose_compact': '平台通道（晋江文学城）：笔触细腻自然；借动作做法、停顿与言行错位透出情绪拉扯与人设魅力，不贴直白心理标签。',
            'direction': '【晋江通道 · 立项差异重心】重鲜明讨喜的人设张力、核心情感关系牵扯与清晰结局基调。',
            'book_outline': '【晋江通道 · 大纲差异重心】主线经历与情感推进双轨并重，排清关键情感节点、双向拉扯与人物自我成长弧光。',
            'story_cards': '【晋江通道 · 建卡差异重心】深挖人物表里反差、第一反应习惯与非对称关系中的试探、克制与心动落点。',
            'volume_outline': '【晋江通道 · 卷章差异重心】事件推进与情绪起伏紧密咬合，每一阶段既推进外部境遇，也真实改写核心人物之间的距离与认知。',
            'chapter_card': '【晋江通道 · 分场差异重心】设计双方对同一件事的不同理解，交代哪段经历改变了信任、立场或后续相处方式。',
            'draft_prose': '【晋江通道 · 正文阅读侧重】笔触细腻自然，用做法细节、停顿与动作态度错位透出情绪拉扯，不贴直白心理标签。',
            'review': '【晋江通道 · 审稿体检侧重】核对人设魅力是否稳定、情感递进是否有前因铺垫、主角主体性是否扎实且不沦为工具人。',
        },
    },
    'qimao': {
        'id': 'qimao',
        'name': '七猫小说',
        'badge': '强脑洞高反转通道（基础版）',
        'status': 'baseline',
        'title_max_chars': 15,
        'synopsis_max_chars': 300,
        'summary': '强脑洞切口、高密度悬念反转、明快起势与大众可读性。',
        'steps': {
            'draft_prose_compact': '平台通道（七猫小说）：语言直白利落、段落清爽；写到悬念和反转时，让读者能回想起先前见过的异常。',
            'direction': '【七猫通道 · 立项差异重心】重一眼抓人的强脑洞设定、直白好懂的核心悬念与连续反转潜力。',
            'book_outline': '【七猫通道 · 大纲差异重心】围绕核心脑洞与层层反转搭建主线，早期亮出反常设定与强悬念，中后期保持反转不断层。',
            'story_cards': '【七猫通道 · 建卡差异重心】把脑洞规则的看点与制约写透，人物目标直白鲜明、善用信息差制造反转。',
            'volume_outline': '【七猫通道 · 卷章差异重心】明快推进、反转节奏紧凑，善用预期建立与意外反转揭出更深一层悬念。',
            'chapter_card': '【七猫通道 · 分场差异重心】聚焦信息差、悬念伏笔与场内松紧呼吸，让读者看清人物凭什么改变了对局面的看法。',
            'draft_prose': '【七猫通道 · 正文阅读侧重】语言直白利落、段落清爽，靠具体动作与异常细节把悬念和反转演出来，不拖泥带水。',
            'review': '【七猫通道 · 审稿体检侧重】核对脑洞卖点是否持续兑现、反转逻辑是否自洽、人物反应是否可信以及阅读节奏是否明快。',
        },
    },
}


def normalize_platform_channel(raw: Any, *, default: str = DEFAULT_PLATFORM_CHANNEL) -> str:
    """Normalize user/UI/legacy platform identifiers to one of the 4 canonical channels."""
    text = str(raw or '').strip()
    if not text:
        return default
    low = text.lower()
    if low in _PLATFORM_ALIASES:
        return _PLATFORM_ALIASES[low]
    if text in _PLATFORM_ALIASES:
        return _PLATFORM_ALIASES[text]
    for alias, canon in _PLATFORM_ALIASES.items():
        if alias in low or alias in text:
            return canon
    return default


def list_platform_channels() -> list[dict[str, Any]]:
    """Return metadata for the 4 selectable entry channels (Fanqie first as default)."""
    order = ('fanqie', 'qidian', 'jinjiang', 'qimao')
    return [
        {
            'id': PLATFORM_CHANNELS[pid]['id'],
            'name': PLATFORM_CHANNELS[pid]['name'],
            'badge': PLATFORM_CHANNELS[pid]['badge'],
            'status': PLATFORM_CHANNELS[pid]['status'],
            'default': pid == DEFAULT_PLATFORM_CHANNEL,
            'title_max_chars': PLATFORM_CHANNELS[pid]['title_max_chars'],
            'synopsis_max_chars': PLATFORM_CHANNELS[pid]['synopsis_max_chars'],
            'summary': PLATFORM_CHANNELS[pid]['summary'],
        }
        for pid in order
    ]


def get_platform_channel_profile(channel: Any = None) -> dict[str, Any]:
    cid = normalize_platform_channel(channel)
    return PLATFORM_CHANNELS[cid]


def format_platform_step_guidance(
    channel: Any,
    step_id: str,
    *,
    substep: str = '',
    compact: bool = False,
) -> str:
    """Return calm Xingyue-style platform writing-step guidance for a given step/substep."""
    prof = get_platform_channel_profile(channel)
    steps = prof.get('steps') or {}
    if compact and f'{step_id}_compact' in steps:
        return str(steps[f'{step_id}_compact']).strip()
    raw = steps.get(step_id)
    if step_id == 'book_outline' and substep == '1A' and isinstance(raw, str):
        return str(steps.get('direction') or '').strip()
    if isinstance(raw, dict):
        sub_key = str(substep or '').strip().upper()
        if sub_key and sub_key in raw:
            return str(raw[sub_key]).strip()
        return '\n'.join(str(v).strip() for v in raw.values() if str(v or '').strip())
    return str(raw or '').strip()


def resolve_platform_channel_from_payload(payload: dict[str, Any] | None) -> str:
    """Resolve active platform channel from any step payload (defaulting to Fanqie)."""
    if not isinstance(payload, dict):
        return DEFAULT_PLATFORM_CHANNEL
    for k in ('platform_channel', 'platform', 'target_platform'):
        if payload.get(k):
            return normalize_platform_channel(payload.get(k))
    wiz = payload.get('wizard_preferences')
    if isinstance(wiz, dict):
        for k in ('platform_channel', 'platform', 'target_platform'):
            if wiz.get(k):
                return normalize_platform_channel(wiz.get(k))
    ref = payload.get('project_card_reference')
    if isinstance(ref, dict):
        card = ref.get('card') if isinstance(ref.get('card'), dict) else ref
        for k in ('platform_channel', 'platform', 'target_platform'):
            if card.get(k):
                return normalize_platform_channel(card.get(k))
    return DEFAULT_PLATFORM_CHANNEL
