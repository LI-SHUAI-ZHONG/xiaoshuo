"""Universal professional world-map design principles and channel lenses.

This module encodes domain-agnostic spatial authoring craft learned from real
long-form novel writing, keeping the map strictly focused on its own step:
an opening-state, publicly-knowable spatial skeleton that empowers downstream
world-rules, cast, and plot steps without encroaching on their responsibilities.
"""
from __future__ import annotations

from typing import Any

from nw.world_map_kb.types_kb import PREMISE_MAP_KB

# Core universal spatial authoring axioms (distilled so every genre obeys sound map craft
# while preserving complete freedom over topology, categories, scale, and naming).
WORLD_MAP_CORE_PRINCIPLES: tuple[tuple[str, str], ...] = (
    (
        '空间构型服从题材',
        '不同题材的世界地图结构、层级划分与要素构成截然不同，必须严格依据下文题材骨架与组合规律自主确立构型，绝不套用单一万能模板或他类题材结构。',
    ),
    (
        '服务主线与角色事件的地点取舍',
        '按题材需要思考：人物靠什么地方安身谋生？在哪里会与同伴或对手反复碰面？何处适合私下相处或休整？哪些事需要公开见证或交锋？哪里容易出现阻力、求助或争夺？处境变化后能去哪里？这些问题只帮助判断地点的用途。已有地点能兼顾就复用，无关的省略，另有需要的自行补充。',
    ),
    (
        '小说级命名规范（短实可入对白，禁 AI 假名与说明词）',
        '所有区域、机构与地点名必须能直接写进小说正文和人物对白，以 2–5 字为主（机构简称至多 6–7 字），具备真实生活感或时代质感。严禁拿功能说明书拼地名（如把“XX旧货与民用补给集市”“XX独立插画与装帧工作室”“XX门诊与急诊楼”写成地名）——名称只保留简短专名，用途、归属与准入全部放进括号；严禁整张图扎堆使用“栖/青/云/镜/晚风/梧桐/苍穹/星辰/宁州/铁山”等空泛高频套字，同图内注意错开字头与声调。',
    ),
    (
        '近详远略与尺度节制',
        '开篇直接展开的核心生活/行动圈写到可落戏的实用粒度；相邻交互区保留交通咽喉、关键机构与边界；远方大域或高阶疆域仅留影响全书格局的少量坐标名称与连通口，避免开篇铺满几十个用不上的地名。',
    ),
    (
        '一地多用、合并去重',
        '现实与架空世界里，一处空间常同时承担生计、交易、社交、风险或权限博弈。同一物理地点只列一次，严禁为了不同剧情功能硬造单功能重复建筑。',
    ),
    (
        '三权分离（宜居≠准入≠常驻）',
        '区分“物理环境能否长住/存活”“制度或身份是否允许进入”以及“平时实际由谁在此活动”三件事；需要区分时在名称后的同一对括号内用极简短词点明，无需长篇解释。',
    ),
    (
        '实体组织锚点与群体区分',
        '依照所选题材，辨明哪些组织有权分配资源、考核成员、批准准入、决定合作或裁决争端。列出这些势力与其实际管辖范围，方便后续“势力与人物分布”安排角色。仅仅共同居住或执业的松散人群不硬凑势力，非战斗题材绝不硬造武装帮派。',
    ),
    (
        '开篇公开口径与防剧透红线',
        '地图只记录开篇时已客观存在且当地公开可知的称谓与状态；未知地带按公开认知标明“已封闭/勘测中断/传闻/外界未接触”；秘密据点、隐藏真相、未建成设施、未来记忆和主角私有机制严禁写进公开地图。',
    ),
    (
        '清晰衔接后续步骤',
        '后续初始设定、题材体系、势力人物、大纲与正文都会严格沿用本图原名；地图只交出好念好用的空间骨架、实体组织与极简区分词，不提前替后续步骤写物价数值、升级公式、人物经历或剧情安排。',
    ),
)

CHANNEL_SPATIAL_LENSES: dict[str, dict[str, Any]] = {
    'male': {
        'name': '男频',
        'focus': '突出成长跃迁梯度、竞争与准入门槛、资源/利益流转节点、势力疆界与风险回报落差，让主角每升一档都有可踏入的新空间或新权限。',
        'caution': '避免只堆进阶或对抗场地而缺少普通人生活底盘与合理交易/补给节点；非战斗类题材严禁生套高危禁区或超大疆域层级。',
    },
    'female': {
        'name': '女频',
        'focus': '关注人物为何反复相遇、私下与公开场合各有何限制、谁能见证或影响局面。按所处时代选择实际影响人物的组织，保留女主独立立足、掌权或谋生的去处。',
        'caution': '情感与日常类题材不强塞高危禁区或武装对抗组织，但绝不能把地图画成毫无戏剧冲突和机构归属的散步打卡表；须留足推动事业、社交、误会、照料与公开护短的真实场景与现实单位。',
    },
}

# Genre-family isolated naming craft (selected strictly by active types; ZERO cross-genre leakage)
ERA_NAMING_CRAFT: dict[str, str] = {
    'modern_life': (
        '当代现实命名语感：贴近真实中国城市的日常称呼，短促顺口（2–5 字），多用真实生活后缀（路/街/巷/里/新村/公馆/花园/大厦/广场/医院/中学/设计院/酒店/茶楼/面馆/集团/事务所），'
        '如“南坪路”“建工三村”“市三院”“明德中学”“恒远大厦”“老陈面馆”这类自然落地感；严禁文艺腔假词（如栖/镜/晚风/云溪），严禁用“A与B功能合称”造长地名。'
    ),
    'modern_supernatural': (
        '现代超凡命名语感：城市生活底盘保持真实当代短地名（街道/社区/学校/医院/大厦），超凡机构、防线与险地采用硬朗简短的实务或地理专名（如某城武协、某号防线、某哨口、某矿坑/旧码头/裂谷风格，2–5 字），'
        '绝不写“某某外围旧工业废墟”“某某旧货与民用补给集市”这类笨重说明书式长名，也不混用古风诗意词。'
    ),
    'era_realistic': (
        '年代写实命名语感：还原特定年代质朴带烟火气的真实称呼（公社/大队/生产队/国营机械厂/纺织厂/供销社/国营饭店/知青点/县招待所/东风路/红旗大院风格，2–6 字），严禁现代网红商圈词或文艺假名。'
    ),
    'ancient_realistic': (
        '古代写实命名语感：贴合古代方志、官制、坊市与宅院实感（州/府/县/镇/坊/巷/桥/渡/驿/铺/庄/堂/署/阁/宫/殿，2–4 字短促古朴），字面朴实有历史质感，严禁网游腔或现代商业词汇。'
    ),
    'eastern_fantasy': (
        '东方幻想命名语感：采用 2–4 字有地貌实感、宗族源流或山海气象的简洁专名，全图刻意错开字头与韵母，严禁满屏堆砌“青/云/玄/苍/灵/天/星辰”等廉价高频套字，确保人物对白念出不拗口。'
    ),
    'western_fantasy': (
        '异界奇幻命名语感：区隔清晰、朗朗上口的 2–5 字地貌/城邦/商港/领地专名，保持同一文明圈命名风格统一，不杂糅现代工业词汇，也不堆冗长音译拗口长名。'
    ),
    'scifi_cyber': (
        '科幻/星际/赛博命名语感：采用硬朗克制的工程编号、星港/轨道站/港区代号、企业简称与天文地标短名（2–6 字，如“4号船坞”“深港B区”“泰和重工”“天枢中继站”风格），利落干脆、可直接入对白。'
    ),
}


def select_naming_craft(ordered_types: list[str] | tuple[str, ...]) -> str:
    """Pick the single best genre-isolated naming craft guideline for the author's exact selection."""
    # Premises do not set an era. A source world or a sequence of worlds can
    # also carry its own naming conventions until a specific setting is chosen.
    tset = set(ordered_types).difference(PREMISE_MAP_KB, {'AT_TONGREN', 'AT_ZHUTIAN'})
    if not tset:
        return ''
    if tset & {'AT_KEHUAN', 'AT_XINGJI', 'AT_SAIBO'}:
        return ERA_NAMING_CRAFT['scifi_cyber']
    if 'AT_NIANDAI' in tset and not (tset & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_MOSHI', 'AT_GAOWU'}):
        return ERA_NAMING_CRAFT['era_realistic']
    if tset & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_DONGFANG_XH', 'AT_GUDIAN_XX'}:
        return ERA_NAMING_CRAFT['eastern_fantasy']
    if tset & {'AT_QIHUAN', 'AT_YISHI'}:
        return ERA_NAMING_CRAFT['western_fantasy']
    if tset & {'AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_GONGTING', 'AT_WUXIA'}:
        return ERA_NAMING_CRAFT['ancient_realistic']
    if tset & {'AT_GAOWU', 'AT_MOSHI', 'AT_LINGYI', 'AT_KONGBU'}:
        return ERA_NAMING_CRAFT['modern_supernatural']
    return ERA_NAMING_CRAFT['modern_life']


def render_core_principles(
    channel: str = '',
    heading: str = '### 一、世界地图造图通则',
    ordered_types: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """Render concise universal authoring axioms, channel lens, and genre-matched naming craft."""
    lines = [heading]
    for title, rule in WORLD_MAP_CORE_PRINCIPLES:
        lines.append(f'- {title}：{rule}')
    if naming := select_naming_craft(ordered_types):
        lines.append(f'- {naming}')
    if lens := CHANNEL_SPATIAL_LENSES.get(channel):
        lines.append(f"- {lens['name']}空间重心：{lens['focus']}")
        lines.append(f"- {lens['name']}避坑提醒：{lens['caution']}")
    return lines
