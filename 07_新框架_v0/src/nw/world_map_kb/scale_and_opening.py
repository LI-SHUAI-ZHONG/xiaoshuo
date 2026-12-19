"""Autonomous length/capacity scale reasoning & protagonist opening-zone design KB.

Never imposes rigid numeric region quotas! Instead, equips the model to weigh:
  1. Planned book length (`micro_short`, 30万, 50万, 100万, 150万, 200万+, or open),
  2. Genre spatial mobility & single-zone story capacity,
  3. Protagonist growth span, golden-finger expansion potential & core selling point,
  4. Author idea / opening conditions (when available before 1A) vs. graceful
     downstream supplementation (when 1A/1B/3A later refines micro-locations or
     unfolds far-horizon reserved scopes).
"""
from __future__ import annotations

from typing import Any

from nw.world_map_kb.hierarchy_kb import get_hierarchy_profile

# Mobility guidance: explains HOW a genre absorbs word count without rigid quotas
_MOBILITY_CAPACITY_GUIDE: dict[str, str] = {
    'tiered_realm': (
        '本题材属“阶梯换图型”：主角实力/权限跃升会自然突破旧域上限。规划区域数量时，须兼顾“开篇小域做深做实（足够支撑前数十章起步与成长）”与“中后期向上跃迁的清晰大域阶梯”；'
        '篇幅越长，中后期可预留的大域阶梯越舒展，但远方大域首图只留高层名称、掌控大势力与通道，绝不提前把所有远方城池铺满造成闲置。'
    ),
    'deep_local': (
        '本题材属“单城/局域深耕型”：单个核心城域或封闭圈层内的故事承载力极高。哪怕篇幅达到百万字以上，也应优先加密核心片区内的机构层级、私域/公域反差与多方利益节点，'
        '靠人物关系、职级/位份/资本跃升与深层矛盾撑起长篇，切忌为了凑篇幅盲目拉出十几个毫无关联的外省城市。'
    ),
    'corridor_network': (
        '本题材属“商路/行旅/战区网状型”：空间扩张沿水陆通道、商路价差或战线推进自然舒展。开篇详绘立足的一州/一府/一战区及其命脉通道，'
        '其余节点按篇幅长短在主干道上留出合理递进驿站与战略枢纽，确保每一次换地都有明确的贸易、行军、查案或避祸动因。'
    ),
    'closed_high_density': (
        '本题材属“封闭/半封闭高密型”：剧情张力来自空间紧迫感、信息隔离与资源/出路受限。篇幅增加应优先体现在“核心场域内部暗角、多层权限与周边有限搜刮/查证节点的纵深”，'
        '而非无节制扩大地理面积稀释压迫感；仅在确需跨阶段迁徙或连环扩展时预留 1–2 个远方目标坐标。'
    ),
    'dual_track': (
        '本题材属“双轨竞技/玩法型”：线下成长圈保持紧凑实用，随篇幅扩展的是更高一级的赛场、公会领地、新版本区域或国际大赛坐标；'
        '切忌平铺大量同质低级地图，每个新区域必须带来新的对手、规则或资源门槛。'
    ),
    'hub_and_world': (
        '本题材属“枢纽/跨界/主题舞台型”：首张地图只需把常驻枢纽（如有）与开篇第一站做透，后续新世界或新篇章随分卷按需再建；'
        '绝不在首张总图里按百万字篇幅提前塞入后续多个独立世界。'
    ),
}

# Tropes that raise single-zone story capacity (prefer deeper core over wide expansion)
_DEEP_CORE_TROPES: frozenset[str] = frozenset({
    'TR_GOUDAO', 'TR_ZHONGTIAN', 'TR_JIJIAN', 'TR_JINGYING', 'TR_ZONGMEN',
    'TR_JIAZU', 'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_TIANCHONG', 'TR_XIANHUN',
    'TR_NAIBA', 'TR_MENGBAO', 'TR_TUNHUO', 'TR_WUDI',
})
# Tropes that widen regional / ecological / route branching
_WIDE_BRANCH_TROPES: frozenset[str] = frozenset({
    'TR_SHENGJI', 'TR_ZHENGBA', 'TR_JINGSHANG', 'TR_YUSHOU', 'TR_QIANDAO',
    'TR_MONI', 'TR_KEJU', 'TR_WUXIAN', 'TR_MAJIA',
})


def parse_book_scale(length_preferences: dict[str, Any] | None) -> dict[str, Any]:
    """Classify the book's planned length cleanly for autonomous spatial scaling."""
    lp = length_preferences if isinstance(length_preferences, dict) else {}
    mode = str(lp.get('length_mode') or '').strip().lower()
    raw_words = lp.get('target_words')
    target_words = int(raw_words) if isinstance(raw_words, (int, float)) and int(raw_words) > 0 else None
    raw_vols = lp.get('volume_count')
    volume_count = int(raw_vols) if isinstance(raw_vols, (int, float)) and int(raw_vols) > 0 else None
    raw_chs = lp.get('chapter_count')
    chapter_count = int(raw_chs) if isinstance(raw_chs, (int, float)) and int(raw_chs) > 0 else None

    if mode == 'micro_short' or (target_words is not None and target_words <= 35_000):
        tier = 'micro_short'
        label = f'{target_words // 10000}万字内（短篇）' if target_words and target_words >= 10_000 else (
            f'{target_words}字（短篇）' if target_words else '短篇（约 0.5–3 万字）'
        )
        guidance = (
            '极短篇体量：全书高度收束在 1 个紧凑主活动区域内，仅保留直接触发主冲突、反转与结局的极少数关键场所，'
            '严禁铺设远方大域、多余中间层级或闲置过渡地点。'
        )
    elif target_words is not None and target_words <= 400_000:
        tier = 'compact_long'
        label = f'约 {target_words // 10000} 万字（紧凑长篇）'
        guidance = (
            '紧凑长篇体量：重点做实 1 个核心总活动域（必要时留 1 个高阶跃迁总域或邻域），层数精简实用，'
            '确保每一块详绘区域都能持续承载多场核心事件，避免画大而空。'
        )
    elif target_words is not None and target_words <= 750_000:
        tier = 'medium_long'
        label = f'约 {target_words // 10000} 万字（中长篇）'
        guidance = (
            '中长篇体量：围绕开篇活动区详绘并向外展开 1–2 档进阶/交互空间；阶梯换图类可预留 2–3 个大阶段活动域，'
            '单城深耕类则以 1 座核心城内的多片区多势力纵深为主，远方只留少量关键出口。'
        )
    elif target_words is not None and target_words <= 1_250_000:
        tier = 'standard_long'
        label = f'约 {target_words // 10000} 万字（标准长篇）'
        guidance = (
            '标准百万字长篇体量：须同时保障“开篇小域足够耐写”与“中后期成长有足够施展空间”。阶梯类可构建完整的近详远略多级骨架'
            '（开篇区细到末级地点，中段大域留关键城/宗与势力，终局高阶域仅留高层名与通道）；深耕类则把主城/主域的各阶层片区、多方机构与外部关联域布置扎实。'
        )
    elif target_words is not None and target_words > 1_250_000:
        tier = 'epic_long'
        label = f'约 {target_words // 10000} 万字（超长篇）'
        guidance = (
            '超长篇体量：须为长周期主角成长、多轮势力洗牌与多篇大事件预留充足的宏观跃迁空间（或极深厚的多圈层制度纵深）。'
            '首张全局地图依然严格遵循近详远略：只把开篇活动区与首篇主战场细化到具体地点，中后期多个总活动域只预留顶层名称、大势力归属与联通通道，'
            '留待进入对应篇/卷后再展开内部细部，彻底避免开篇堆积数十个闲置地名。'
        )
    else:
        tier = 'unspecified'
        label = '未指定固定字数（按题材常规长篇弹性规划）'
        guidance = (
            '篇幅未硬性限定：按本题材最自然的长篇成长跨度自主确定层级深度与区域数量——开篇活动区精细可落戏，'
            '中后期高阶区域按题材需要预留清晰名称、归属与通道接口，宁缺毋滥，确保既不限制后期发展也不产生闲置废地。'
        )

    if volume_count:
        label += f' / 预计 {volume_count} 卷'
    elif chapter_count:
        label += f' / 预计 {chapter_count} 章'

    return {
        'tier': tier,
        'label': label,
        'target_words': target_words,
        'volume_count': volume_count,
        'chapter_count': chapter_count,
        'guidance': guidance,
    }


def render_scale_and_opening_block(
    resolved: dict[str, Any],
    *,
    book_context: dict[str, Any] | None = None,
    business: bool = True,
    heading_scale: str = '### 篇幅与区域规模自主决策法',
    heading_opening: str = '### 主角专属开篇活动区与后续补全机制',
) -> list[str]:
    """Render autonomous scale-judgment rules + opening-zone design craft."""
    ctx = book_context if isinstance(book_context, dict) else {}
    primary = resolved.get('primary_world_type') or ''
    secondaries = resolved.get('secondary_world_types') or []
    tropes = set(resolved.get('tropes') or ())

    profile = get_hierarchy_profile(primary, business=business, secondary_worlds=secondaries) if primary else None
    mobility = profile['spatial_mobility'] if profile else ''
    scale = parse_book_scale(ctx.get('length_preferences'))

    # ── Block A: Autonomous scale & story-capacity judgment ──────────────────
    scale_lines = [heading_scale]
    scale_lines.append(
        '- 拒绝统一数量配额，综合七项因素自主定规模：综合考量本书预计篇幅、题材空间流动性、主角成长跨度、金手指发展潜力、核心卖点所需舞台、区域间实际联系，以及单个区域能承载的故事与人物活动体量，自主决定各级区域数量与细化深度。'
    )
    scale_lines.append(f"- 当前篇幅适配（{scale['label']}）：{scale['guidance']}")
    if mobility and mobility in _MOBILITY_CAPACITY_GUIDE:
        scale_lines.append(f'- 题材承载力规律：{_MOBILITY_CAPACITY_GUIDE[mobility]}')
    if tropes & _DEEP_CORE_TROPES:
        scale_lines.append(
            '- 流派承载修正（深耕型流派）：已选流派在单一核心据点内的剧情承载力强，应把细化篇幅倾注在核心区域内部层级、邻近交互与多方摩擦上，避免频繁无意义换图。'
        )
    if tropes & _WIDE_BRANCH_TROPES:
        scale_lines.append(
            '- 流派承载修正（拓展型流派）：已选流派依赖梯度探索、生态差异或跨区流转，应留足性质鲜明不同的进阶区域、资源/生态分支或联通通道，避免同质重复。'
        )
    scale_lines.append(
        '- 过少与过多双自检：检查两件事——① 主角突破当前瓶颈后，是否已有自然可去、门槛更高的下一阶空间与通道（防过少）；② 每个详绘区域是否都能支撑持续的多场角色事件与势力交互，仅路过一次者合并或降格为通道/远景名（防闲置）。'
    )

    # ── Block B: Protagonist opening activity zone & incremental completion ──
    open_lines = [heading_opening]
    open_lines.append(
        '- 主角专属开篇活动区设计：在地图上明确选定一处适合主角起步的最小自洽活动区域，并在该区域名称后的括号中标明“开篇活动区”。开篇范围可以很小，但必须同时具备四项条件：① 符合本书起步处境的安身与谋生/日常底盘；② 能自然触发人物交集与开篇摩擦的公共或绑定场所；③ 与本题材、核心卖点或金手指方向相称的成长/验证/资源入口；④ 明确连向更高一层区域的通道、选拔或破局出口。'
    )
    if profile and profile.get('opening_zone_archetypes'):
        open_lines.append(f"- 本题材开篇起点参考：{profile['opening_zone_archetypes']}")
    has_author_hints = bool(ctx.get('author_idea') or ctx.get('golden_finger_hint'))
    if has_author_hints:
        open_lines.append(
            '- 紧扣已提供的作者构想与金手指方向：结合用户消息里的作者构想或金手指方向，为开篇活动区和后续跃迁空间留出相称的现实条件与成长潜力，但地图仍只写客观公开地理与归属，不提前写入主角姓名、私有金手指细则或具体剧情经过。'
        )
    else:
        open_lines.append(
            '- 构想/主角未全定时的留白与后续补全：当此时尚未定稿完整主角设定、卖点或金手指时，按已选题材和流派组合设计通用性强、层次清晰的开篇活动区与远方高层留白；后续立项与首卷世界卡可在既有上级区域下局部补全微观具体地点，后续新篇/新卷进入远方大域时再展开其下级细部，避免提前替后续步骤写死剧情。'
        )

    return ['\n'.join(scale_lines), '\n'.join(open_lines)]
