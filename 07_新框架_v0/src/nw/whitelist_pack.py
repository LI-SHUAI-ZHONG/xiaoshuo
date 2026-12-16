# -*- coding: utf-8 -*-
"""Constructive Digested Writing Methods Library (Xingyue-Style Peer Edition).

Implements the 16 user-approved constructive writing methods (`docs/外部创作方法参考/自研小说创作方法精华.md`),
completely digested out of raw catalog terms, bureaucratic restrictions, and negative ban lists:
  - Teaches constructive storytelling craft (how to build scenes, transitions, world rules,
    character depth, dilemmas, information asymmetry, sensory contrast, and dialogue-action relay).
  - Zero single-book plot or proper-noun contamination.
  - Zero rigid numerical/percentage quotas or legalistic prohibitions (`严禁/绝不/禁止/必须`).
  - Retains full Python API compatibility (`NATIVE_ADVANCED_MODULES`, `CORE_HARD_CONSTRAINTS`,
    `WHITELIST_ITEMS`, `ROLE_TIER_LAW`, `is_cold_storage_material_key`, etc.).
"""
from __future__ import annotations

import re
from typing import Any

# ══════════════════════════════════════════════════════════════════════════════
# 0. CHARACTER WEIGHT & SCENE FOCUS (Constructive Natural Language)
# ══════════════════════════════════════════════════════════════════════════════

ROLE_TIER_LAW: str = (
    '根据人物在这一局里承担的作用调配笔墨：牵动主线走向的核心角色留出他的当场诉求、反应与去向；'
    '只负责传话、交接或维持秩序的过场角色（L3 剧情功能人物）顺着职业本分把当场那件事利落办妥即可。'
)

# ══════════════════════════════════════════════════════════════════════════════
# 1. COLD-STORAGE ISOLATION (Retires legacy mechanical-quota & template entries)
# ══════════════════════════════════════════════════════════════════════════════

COLD_STORAGE_KEY_PREFIXES: tuple[str, ...] = (
    '板块91 ', '板块92 ', '板块93 ', '板块94 ', '板块95 ',
    '板块96 ', '板块97 ', '板块98 ', '板块99 ',
    '板块51 ',
    '板块52 感官描写#五感规则',
    '板块53 叙述距离#距离变化规则',
    '板块60 镜头类型',
    '7.4_情感与身体反应',
    '120.22_配角POV强制性门槛',
    '122.10_', '122.11_',
    '126.1_', '126.2_', '126.3_', '126.4_', '126.5_', '126.6_',
    '126.7_', '126.8_', '126.9_', '126.10_', '126.11_', '126.12_',
    '126.13_', '126.14_', '126.15_', '126.16_', '126.17_', '126.18_',
    '126.19_', '126.20_', '126.21_', '126.22_', '126.23_', '126.24_',
    '126.25_', '126.26_', '126.27_', '126.28_', '126.29_', '126.30_',
    '126.31_', '126.32_', '126.33_', '126.34_', '126.35_', '126.36_',
)


def is_cold_storage_material_key(key: str) -> bool:
    """Return True if a raw material key belongs to cold storage."""
    k = str(key or '').strip()
    if not k:
        return False
    return any(k.startswith(p) for p in COLD_STORAGE_KEY_PREFIXES)


# ══════════════════════════════════════════════════════════════════════════════
# 2. CONSTRUCTIVE STAGE & SCENE ANCHORS (API-compatible `CORE_HARD_CONSTRAINTS`)
#    Pure constructive storytelling methods — zero prohibitions or rigid bans.
# ══════════════════════════════════════════════════════════════════════════════

CORE_HARD_CONSTRAINTS: tuple[dict[str, Any], ...] = (
    {
        'id': 'X1',
        'title': '用角色自己的理由展开互动与去向',
        'steps': ('step2', 'step4', 'step5', 'step6'),
        'xingyue_origin': '方法 06 / 星月法 11',
        'rule': (
            '先想清楚角色在当场想达到什么、为什么要说这件事、能说到哪一步；核心角色说完做完后，'
            '顺着当时的利害自然带出他的反应和下一步去向，普通交接事务的角色顺着身份把事办妥即可。'
        ),
        'violation_signal': '关键角色缺乏自身立场或传完话便失去下落。',
    },
    {
        'id': 'X2',
        'title': '让能力、既有条件与代价共同推动破局',
        'steps': ('step1', 'step3', 'step4', 'step5', 'step6'),
        'xingyue_origin': '方法 02 / 08 / 星月法 06',
        'rule': (
            '顺着主角已有的经验、器物、人脉或场内规则寻找破局办法，同时写清这次出手留下的消耗、痕迹或新牵连，'
            '使解决眼前难题的过程自然成为下一场风波的起因。'
        ),
        'violation_signal': '破局办法脱离人物既有条件与前文线索。',
    },
    {
        'id': 'X3',
        'title': '演透一场硬仗，段段有新筹码与新变化',
        'steps': ('step3', 'step4', 'step5', 'step6'),
        'xingyue_origin': '方法 11 / 星月法 01 / 02',
        'rule': (
            '一章围绕一两场核心硬戏把局面演到骨头里，推进靠同场内每一段的新信息、新阻碍、新选择或新反制，'
            '而非把多场戏压缩成走马灯梗概；无变化过场顺手略过，相邻几段停在重复感受里时果断压短或补入新阻力。'
        ),
        'violation_signal': '整章在原地重复相同感受，或把多场戏压成流水账梗概未演透。',
    },
    {
        'id': 'X4',
        'title': '人称视角未知与双向信息差跨卡联动',
        'steps': ('step1', 'step2', 'step4', 'step6'),
        'xingyue_origin': '方法 10 / 12 / 星月法 03',
        'rule': (
            '书纲定清人称未知基调，章卡标明当前视角人物看见了什么、漏看了什么、误以为是什么；写正文时把视角外暗线'
            '自然隔在视野之外，切副视角只为补全另一半真相，定稿后把各方新知与盲区回写进知情差台账。'
        ),
        'violation_signal': '视角知情边界模糊、信息来路不明，或跨章未更新双向信息差台账。',
    },
    {
        'id': 'X5',
        'title': '章尾先兑现阶段变化，再留出下章可接的事',
        'steps': ('step3', 'step4', 'step5', 'step6'),
        'xingyue_origin': '方法 11 / 星月法 13',
        'rule': (
            '章尾先确认读者在本章实际拿到了什么变化，再从该变化中留下下一步：可以用新发现改写前文含义，'
            '可以使渺茫的机会显出实据，也可以把人物推到明确的决定面前，让后续章节有具体的依据、行动或后果可接。'
        ),
        'violation_signal': '章尾缺少本章实际变化支撑，下一章难以顺势接续。',
    },
    {
        'id': 'X6',
        'title': '配角生态权重、三层人格落差与关系实变',
        'steps': ('step2', 'step4', 'step6'),
        'xingyue_origin': '方法 06 / 07 / 星月法 09 / 10',
        'rule': (
            '核心人物建卡记清对外面具、常态习惯与踩底线绝境底色三层落差及独立诉求，过场人仅在章卡带身份来意、'
            '背景传闻人物挂在旧事里撑厚度；章卡标明场合压力类型，一旦面具在对手面前撕破立刻回写进关系卡。'
        ),
        'violation_signal': '人物流于单层标签、过场人喧宾夺主，或面具撕破后未回写关系变化。',
    },
    {
        'id': 'X7',
        'title': '静态场面借悬而未决的环节拉出起伏',
        'steps': ('step4', 'step5', 'step6'),
        'xingyue_origin': '方法 14 / 星月法 15',
        'rule': (
            '写问答、谈判、核验或等待时，找出流程里真正有不确定性的环节，利用角色每次选择的反馈、'
            '旁人的细微神色与尚未揭晓的结果形成自然起伏。'
        ),
        'violation_signal': '静态交涉平铺直叙，缺少程序节点与反馈起伏。',
    },
    {
        'id': 'X8',
        'title': '微观技巧退作写后诊改，定稿完成四项跨卡回写',
        'steps': ('step3', 'step6'),
        'xingyue_origin': '方法 15 / 16 / 星月法 20 / 21',
        'rule': (
            '审读只针对发慢、发假或旁白总结的具体句段按症做最小疏通，保留活人烟火气；定稿后客观提炼概要，'
            '同步回写关系卡（面具与判断更新）、知情差台账、代价与时限台账、伏笔与配角升格去向。'
        ),
        'violation_signal': '拿教条改坏顺畅文气，或定稿未完成四项跨卡事实回写。',
    },
)

_HARD_BY_ID: dict[str, dict[str, Any]] = {h['id']: h for h in CORE_HARD_CONSTRAINTS}

# ══════════════════════════════════════════════════════════════════════════════
# 3. THE 16 APPROVED CONSTRUCTIVE WRITING METHODS (`N1–N16`)
#    Pure constructive prose + cross-genre transfer notes.
# ══════════════════════════════════════════════════════════════════════════════

NATIVE_ADVANCED_MODULES: tuple[dict[str, Any], ...] = (
    {
        'id': 'N1',
        'title': '用一件有实际用途的事物串起长线变化',
        'steps': ('step1', 'step3'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法03', '111', '28.1'),
        'when_helpful': '构思长篇脉络，希望有一条贯穿前后的具体依托来映照主角境遇变化时取用。',
        'optional_approaches': (
            '在开篇选一件当下就有实在用途的器物、凭证、旧账或场所，先让它在眼前的事件里真正帮上忙或制造麻烦。',
            '随着主角走出新手处境、卷入更深的格局，让同一件东西在中期承担更重的责任或牵连，到后期成为人物表明最终立场的依托。',
        ),
        'cross_genre_tips': '历史题材可借一纸旧契或信物牵出不同层级的故人；悬疑可让早期解围的卷宗在中后期显出另一重来历；市井与言情可借老铺或旧约见证关系变化。',
        'check_effect': '这件东西在当前场景里发挥了实在作用，到了后文再出现时读者能自然感到人物走过了很远的路。',
        'avoid_when': '篇幅较短或快节奏闯关故事直接围绕主线目标推进即可。',
        'good_example': '一件开篇用来应急交差的旧凭证，中期牵出多年未结的旧账，后期成为主角定夺去留的筹码。',
        'bad_example': '器物脱离具体事件，只在段尾反复拿来抒情点题。',
        'brief_example': '让一件开篇有实际用途的器物或场所，随主角境遇深入自然承载不同阶段的利害。',
        'true_intent': '借有实际功能的具体事物自然串起长线弧光。',
        'advanced_usage': '在关键转折阶段让同一载体承担新的现实利害。',
        'rigid_shell_removed': '消化掉生硬的阶段百分比与概念口号。',
    },
    {
        'id': 'N2',
        'title': '从日常失衡的一刻切入故事',
        'steps': ('step1',),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法01', '112', '114'),
        'when_helpful': '确定开篇落点与全书期待，希望第一场戏就自然立住人物处境和作品看点时取用。',
        'optional_approaches': (
            '找主角原本熟悉的生活刚开始松动或出岔子的节点开场，先写他眼下不得不应付的一件具体事，让读者顺着处理过程看出他想守住什么、阻力在哪、本书独特之处怎样改变了局面。',
            '开篇立下的悬念与情感期待留作全书收束时回应的落点，过往背景随故事展开逐步补足。',
        ),
        'cross_genre_tips': '悬疑常从熟悉环境里的一处反常落笔，现实职场常从临门生变的交涉切入，奇幻修仙常把压力放在迫在眉睫的测验或生计上，慢热题材可缩小为一件立刻影响日常心情的小变故。',
        'check_effect': '读者顺着第一场事件就能看懂主角要争取什么、阻力从哪来，以及这本书最吸引人的地方。',
        'avoid_when': '开篇尚无具体事件承载时，先往下找到第一次真正受核心设定影响的冲突落笔。',
        'good_example': '从一桩刚送到手头、处理不好便会危及饭碗或安危的异常差事写起，当场展现主角的看家本领。',
        'bad_example': '尚未进入具体处境便先铺陈大段世界编年史与人物履历。',
        'brief_example': '从熟悉生活刚出岔子的具体事件开场，让核心看点在应对麻烦时自然显露。',
        'true_intent': '把题材卖点与读者期待融进开篇正在发生的事里。',
        'advanced_usage': '立项时同步想好开篇切口与终局的呼应关系。',
        'rigid_shell_removed': '消化掉生硬的开篇模板限制。',
    },
    {
        'id': 'N3',
        'title': '让能力、代价与下一步麻烦彼此咬合',
        'steps': ('step1', 'step3', 'step6'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法02', '118', '146'),
        'when_helpful': '设计主角专长、底牌或阶段转折，希望每次破局都扎实可信并自然推开下一局时取用。',
        'optional_approaches': (
            '顺着能力或依仗第一次起作用的场面写清：主角凭什么经验或判断用好它、什么条件会让它受限、用完在体力、资源、人情或处境上留下了什么消耗。',
            '解决眼前难题的同时，让这次出手留下的痕迹或代价在后续章节继续发酵，自然引出下一场风波。',
        ),
        'cross_genre_tips': '奇幻修仙可把消耗与寿元或门规盘查相连；历史团队题材可用难补的物资或期限推动选择；现实题材可从资格、留痕或人情往来建立因果。',
        'check_effect': '主角破局有凭有据，同时留下的消耗或波澜自然长成了下一阶段的看点。',
        'avoid_when': '轻松过渡的小事顺手解决即可，重点放在真正改变局面的关键出手上。',
        'good_example': '凭独门经验化解当场危机，却也因此露出手路或耗去关键储备，引来更高一层的试探。',
        'bad_example': '每次出手都毫无消耗与后续波澜，赢下一局后故事失去下一步推力。',
        'brief_example': '写清依仗如何靠自身经验起效、受何条件限制，并让留下的代价推开新局。',
        'true_intent': '用能力与代价的连续因果保持长线张力。',
        'advanced_usage': '在卷纲规划与定稿交接中持续追踪已付出的代价。',
        'rigid_shell_removed': '消化掉机械代价分类名词。',
    },
    {
        'id': 'N4',
        'title': '用可见变化检验推进，分阶段兑现大悬念',
        'steps': ('step1', 'step3', 'step6'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法04', '122', '130', '143'),
        'when_helpful': '梳理大纲与卷纲脉络，希望每个区间都有扎实进展、长线谜团层层有回报时取用。',
        'optional_approaches': (
            '依次看每一段结束时书里的现实变了哪一样——可以是筹码增减、位置迁移、关系改写，或是主角对局势的判断升了一级。',
            '把贯穿全书的大谜团拆成几个阶段，每次借排除一种错误猜想、证实半截线索或揭开外围内情给读者一次阶段回报，同时带出更深一层的疑问。',
        ),
        'cross_genre_tips': '探案权谋常先落锤表层案情再借余下疑点牵出幕后主线；升级冒险常在打通当前小地图后借新收获亮出更高门槛。',
        'check_effect': '两段之间能看清清楚楚的因果递进，读者每隔一段都能拿到实在的阶段结果。',
        'avoid_when': '高压之后的休整段可以把变化落在关系微调或规则验证上，顺其自然即可。',
        'good_example': '先查实眼前一桩小异样拿到立足筹码，同时排除了原先的猜测，把视线引向更深处的操盘者。',
        'bad_example': '连续数章经历相似摩擦，人物的处境、筹码与判断仍停在原地。',
        'brief_example': '看每段改变了书中哪样现实，把长线悬念拆成有阶段回报的递进链条。',
        'true_intent': '确保长篇脉络步步有实变、悬念有阶段兑现。',
        'advanced_usage': '写卷纲与卷末复盘时核对各阶段的现实变化。',
        'rigid_shell_removed': '消化掉固定事件数与机械换速公式。',
    },
    {
        'id': 'N5',
        'title': '调配章内快慢，给紧绷之后的缓冲留余韵与轻任务',
        'steps': ('step3', 'step4', 'step6'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法11', '123.15', '155'),
        'when_helpful': '安排卷内张弛轮换、新章开篇承接或设计章尾落点时取用。',
        'optional_approaches': (
            '连番高压或大高潮落定后可以把步子放缓，写角色清点收获、休整独处或与亲友相处，顺手放进一件验证新规矩、拉近关系或听见远方风声的轻任务。',
            '章尾先确认读者在本章实际拿到了什么变化，再顺势留出下一步——可以用新发现改写前文意思，可以使渺茫机会显出实据，也可以把人物推到新的决定面前，让下一章开头顺手接住。',
        ),
        'cross_genre_tips': '悬疑紧凑章常用新发现重塑前文认知，升级与职业题材常用阶段结果引出新条件，日常与言情常用一个新约定或轻悬念留住念想。',
        'check_effect': '紧戏与缓戏各有值得带走的内容，章与章之间接得自然顺畅。',
        'avoid_when': '缓冲章已有真实人情与轻量收获时，顺势收在温和期待上即可。',
        'good_example': '风波落定后两人围炉清点所得、关系近了一分，闲谈间无意提起的一处旧地名正好接上下一章的去向。',
        'bad_example': '前章留下的紧迫变故在下章开头失去着落，或章尾缺少本章变化支撑。',
        'brief_example': '重场后用带轻任务的缓冲段调匀呼吸，章尾顺着已兑现的变化留出下章可接的事。',
        'true_intent': '让连载节奏张弛有度、首尾自然咬合。',
        'advanced_usage': '排卷纲节奏表与单章首尾衔接时按需参考。',
        'rigid_shell_removed': '消化掉单一章尾反转套路与硬性间隔公式。',
    },
    {
        'id': 'N6',
        'title': '借角色碰到的门槛和现场细节带出世界',
        'steps': ('step2',),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'WORLD',
        'native_sources': ('方法05', '20-35', '10-19', '36-40'),
        'when_helpful': '建立世界卡、行规制度或超凡体系，希望设定自然融入事件而非大段单独讲解时取用。',
        'optional_approaches': (
            '挑当前事件真正会撞上的一条规则、资源稀缺或行业门槛写进剧情，先让读者看到它允许、阻止或迫使角色做什么，再借当地人的反应、器物特征或必要的打听补足来由。',
            '主角视线之外的势力消长可通过物价涨落、盘查收紧或熟人传来的动向透进场内；涉及力量、种族或器物体系时，只取影响本卷行动的那一截限制与突破条件。',
        ),
        'cross_genre_tips': '奇幻修仙取灵材限制与突破代价，历史与职场取制度权责与生计成本，言情与市井取家规人情与现实门槛。',
        'check_effect': '读者能从角色碰到的实际阻力和便利里直接读懂这个世界的规矩。',
        'avoid_when': '与当前主线事件尚无交集的远期背景，留在设定底稿备查即可。',
        'good_example': '借一次过关核验的严苛手续和差役的忌惮神色，几笔就把边城戒严的局势与规矩立在读者眼前。',
        'bad_example': '离开人物正在处理的事，单独停下来讲解大段机构沿革或抽象公式。',
        'brief_example': '先写规则在事件里允许或阻止角色做什么，再借现场细节与人物反应带出世界动向。',
        'true_intent': '用事件中的真实门槛展现活的世界。',
        'advanced_usage': '建世界卡时优先梳理本卷人物会亲手碰到的规则与后果。',
        'rigid_shell_removed': '消化掉跨题材混用的固定能量公式与百科铺陈。',
    },
    {
        'id': 'N7',
        'title': '配角生态权重：按在局里的分量决定建卡厚薄',
        'steps': ('step2', 'step4', 'step5', 'step6'),
        'mount_mode': 'core',
        'role_tier_scope': 'ALL',
        'native_sources': ('方法06', '121', '144'),
        'when_helpful': '安排场内多位人物建卡与出场，希望卡片天然一厚一薄、核心人物越写越立体时取用。',
        'optional_approaches': (
            '建人物卡只给牵动主线的核心对手与同伴立完整档案（独立诉求、利益交点与立场）；只负责传话、守门或交接的过场人只记在章卡里一句身份与来意，不占常驻人物表。',
            '从未出场的背景传闻人物可挂在旧事或线索里撑起环境历史厚度；写正文无需用条框管字数，卡片厚薄自然引出笔墨轻重；定稿回写若过场人意外立住，可顺势升格建卡。',
        ),
        'cross_genre_tips': '悬疑、历史、仙侠与职场皆可借“核心建厚卡、过场入章卡、背景挂旧事”让群像自然分出主次与厚度。',
        'check_effect': '场内主次一眼分明，核心角色有独立死局与延续感，过场交接干净利落，背景传闻撑起世界重量。',
        'avoid_when': '角色仅顺路完成单一事务交接时，保持章卡一句身份来意即可。',
        'good_example': '核心对手拥有独立死局建厚卡，随行差役只在章卡留一句守门递物，未出场的旧行尊借传闻与物证撑起全章冷意。',
        'bad_example': '过场差役建厚卡硬塞心理戏，或核心对手空有反派标签却无自身死局。',
        'brief_example': '核心人物建厚卡立独立诉求，过场人仅入章卡带身份来意，背景传闻挂旧事撑厚度。',
        'true_intent': '通过建卡厚薄与跨卡回写联动自然拉开人物权重，替代写前字数限制。',
        'advanced_usage': 'Step 2 区分核心卡与背景旧事，Step 4 挂过场人，Step 6 追踪核心立场变化与升格。',
        'rigid_shell_removed': '消化掉机械出场百分比与台词字数配额。',
    },
    {
        'id': 'N8',
        'title': '三层人格落差与无法兼容的利害关系',
        'steps': ('step2',),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法07', '146', '147', '153'),
        'when_helpful': '塑造主角、重要对手或关键同行者，希望人物脱掉单层标签、在不同压力下自然演出真实反差时取用。',
        'optional_approaches': (
            '人物卡废除空洞形容词，改记三件活事实：对外示人的表层面具、放松常态下的中层习惯、踩到底线绝境时的深层底色，同时写清双方在利益、职责或信念上无法同时退让的死结。',
            '章卡标明本场对角色属于外人社交场、放松日常还是踩底线逼迫，让模型看到真实落差自然发挥；一旦某人的面具在对手面前撕破，定稿立刻回写进关系卡。',
        ),
        'cross_genre_tips': '朝堂职场、仙侠坊市、悬疑与言情皆可借“对外和善面具 × 私下算计常态 × 绝境冷酷或护短底色”让人物立起来。',
        'check_effect': '同一人物面对不同处境与对象呈现出有说服力的前后反差，每次阻拦或退让都站得住脚。',
        'avoid_when': '仅承担传话跑腿的过场角色无需展开三层人格设计。',
        'good_example': '平日笑语讲体面的体面人，被踩到自身死期时笑意像揭纸般落净，转头面对更高阶施压者又瞬间放低姿态。',
        'bad_example': '角色从头到尾只会用同一种固定表情和语气说话，全靠单层标签撑场。',
        'brief_example': '人物卡记清对外面具、常态习惯与踩底线绝境底色，章卡标场合压力，面具撕破即回写关系卡。',
        'true_intent': '用上游三层活事实与场合压力联动激发模型自然演出立体人物。',
        'advanced_usage': 'Step 2 建三层人格卡，Step 4 标场合压力类型，Step 6 回写面具撕破与关系改写。',
        'rigid_shell_removed': '消化掉外貌对话比例公式与定时换衣规定。',
    },
    {
        'id': 'N9',
        'title': '把过往渊源挂在旧物与默契上，借实事推进关系',
        'steps': ('step2',),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法07', '5.4', '147'),
        'when_helpful': '在人物卡与关系卡中梳理熟人旧怨、搭档磨合或长期关系演变时取用。',
        'optional_approaches': (
            '把两人之间的过往渊源挂在具体的旧物、称呼分寸或共事默契上，记清双方起初的距离与成见。',
            '规划关系推进时，找一件亲眼所见或共同经历的实事令其中一方修正判断，等相似处境再出现时借不同的应对显出变化。',
        ),
        'cross_genre_tips': '搭档与团队戏可从戒备写到放心交付后背，言情可从客套疏离写到下意识护短，宿敌可从轻视写到郑重以待。',
        'check_effect': '关系冷暖有具体事件作依据，旧交情顺着日常细节便能自然透出。',
        'avoid_when': '初次照面且无前史交集的角色直接从当场事件建立第一印象即可。',
        'good_example': '起初对主角心存戒备的本地向导，在亲眼见他涉险替众人断后之后，夜里主动把真正的近路图推了过去。',
        'bad_example': '未经历任何具体共事或考验，两人态度便凭空大变。',
        'brief_example': '旧渊源挂在具体旧物或称呼分寸上，新关系在亲眼所见的实事后自然更新。',
        'true_intent': '让人物关系有来处、有可感知的行动变化。',
        'advanced_usage': '建关系卡与定稿更新时记录促成态度改变的具体事件。',
        'rigid_shell_removed': '消化掉脸谱化的固定态度模板。',
    },
    {
        'id': 'N10',
        'title': '人称视角未知与双向信息差博弈',
        'steps': ('step4',),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法10', '58', '116', '117', '142', '150'),
        'when_helpful': '设计多方试探、局中局、人称盲区悬念或双向信息差场面时取用。',
        'optional_approaches': (
            '书纲定清人称未知基调后，章卡直接联动知情差表：标明当前视角人物看见了什么、漏看了什么、误以为是什么，以及新线索通过哪件实事传进来。',
            '写正文时只向写手递交当前视角人物合法知道的那一截事实，把视角外暗线自然隔在视野之外；写完把各方最新知情与盲区回写进知情差台账，供后文引爆。',
        ),
        'cross_genre_tips': '第一人称靠主角自身盲区与误判造高密悬念，第三人称有限兼顾贴身代入与戏剧反讽，全知靠叙述者选择性亮牌。',
        'check_effect': '视角盲区真实自然，翻牌时读者能回想起前文线索并看懂各方为何如此误判。',
        'avoid_when': '单线直推的实干场面顺着行动阻力写透即可，无需强加多层误导。',
        'good_example': '主角从残物笔癖看穿对手杀心并暗埋反制，却不知对手背后另有催命债主；章尾短切补出债主，双向信息差瞬间拉满。',
        'bad_example': '把主角看不见的暗线全塞进写手提示词，导致正文频频替对手解说心理。',
        'brief_example': '章卡标清视角人物看见、漏看与误判之处，写手仅看本视角情报，定稿回写知情差台账。',
        'true_intent': '用物理信息过滤与跨卡知情差台账替代写前禁令，释放人称视角的悬念引擎。',
        'advanced_usage': 'Step 1 定未知基调，Step 4 填知情差表，Step 5 隔离盲区，Step 6 回写台账。',
        'rigid_shell_removed': '消化掉每章未知数量下限与机械核查周期。',
    },
    {
        'id': 'N11',
        'title': '借顺手动作微露打算，遇阻当场换招、见效再点破原理',
        'steps': ('step4', 'step5'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法08', '星月法02/08', '145', '148', '152', '159'),
        'when_helpful': '写查证、潜入、炼制、抢修、交涉或脱险等破局场面，希望节奏利落且暗手有后劲时取用。',
        'optional_approaches': (
            '直接从迎面事态与动手写起，原打算只借一个顺手动作微露方向；半途遇阻时顺着手头器物、环境条件或规矩缝隙当场换招，几笔落出行动结果。',
            '埋下的暗手或巧招先留在动作里，等到后续现场真正生效那一刻再用一两笔点透来由，既保持阅读速度又留足翻盘爽感。',
        ),
        'cross_genre_tips': '奇幻炼器遇阻当场改火候，悬疑查案遇阻借现场痕迹另辟蹊径，历史险境借地形与暗手反制，都是先见行动、生效时再点破妙处。',
        'check_effect': '行动利落连贯、没有停下来讲原理的拖沓，暗手在后面真正起效那一刻让人眼前一亮。',
        'avoid_when': '出手当下刚埋好暗手时，留给后面的生效现场去揭晓，比立刻由旁白讲解更有拉扯感。',
        'good_example': '交涉受阻时顺手换了另一种看似寻常的处置，直到三里外对手真的栽在暗手里，才一笔点出其中的门道。',
        'bad_example': '刚动手便暂停情节写一大段计划原理，事后又写一大段旁白提前剧透机关如何生效。',
        'brief_example': '直接从动手与受阻写起，当场借手头条件变招，暗手原理留到现场生效那一刻再一笔点透。',
        'true_intent': '兼顾破局的扎实感与小说的畅快推进速度，杜绝事前事后写原理说明文。',
        'advanced_usage': '写实操、查案或险境破局戏时按需取用。',
        'rigid_shell_removed': '消化掉五节点术语，并修正了提前科普计划与事后剧透原理的拖沓毛病。',
    },
    {
        'id': 'N12',
        'title': '把两难抉择落在可见的代价与定局动作上',
        'steps': ('step4', 'step5'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法09', '47', '76', '149'),
        'when_helpful': '写人物走到两害相权的重大拐点、正面摊牌或决定命运走向的高潮场面时取用。',
        'optional_approaches': (
            '先把选哪一边各自会失去什么具体摆进眼前处境里：外部压力越急，犹豫与权衡越短促；局势尚有余地时，可借试探、停顿或核实显出顾虑。',
            '拿定主意的那一刻，用一个改变现场局面的举动或明确表态把选择落定，并让受影响的人或环境紧接着给出反应与余波。',
        ),
        'cross_genre_tips': '悬疑里保真相还是护同伴，历史里守孤城还是存兵力，言情里顾体面还是当众相护，奇幻里保根基还是搏一线生机，皆可借此写出分量。',
        'check_effect': '两头的代价清晰可感，定局那一下动作干脆有力，场内局势随之发生不可退回的改变。',
        'avoid_when': '普通日常事务顺手决断即可，把蓄力留给真正牵动命运的岔路口。',
        'good_example': '明知画押便要背下黑锅、拒签则会得罪上官，他沉默两息后当众把印信推回案心，解下腰牌放在旁边。',
        'bad_example': '面临重大抉择时只有长篇空泛感慨，最后却未落到任何改变局面的具体行动上。',
        'brief_example': '先摆实两头可见的得失，随压力急缓调节权衡长短，最后用干脆的定局动作落下结果与余波。',
        'true_intent': '让关键抉择与高潮摊牌兼具心理真实感与行动穿透力。',
        'advanced_usage': '在重大抉择章或正面摊牌高潮戏按需取用。',
        'rigid_shell_removed': '消化掉每章权衡次数与固定对抗回合配额。',
    },
    {
        'id': 'N13',
        'title': '在需要拼出关键盲区时切换视角',
        'steps': ('step4', 'step5'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法12', '120'),
        'when_helpful': '当对手的暗处落子、远方变故或多方群像能为读者补上主角看不见的关键拼图时取用。',
        'optional_approaches': (
            '单视角足以撑起悬念时稳稳贴住主角；确需补充盲区时另起清晰的分场切换视角，开头两三句自然点明此刻是谁、在什么地方、正处理什么事。',
            '围绕这步改写局势的关键动向写透即收回主线，同时守住该视角人物自己当时的知情范围。',
        ),
        'cross_genre_tips': '权谋与悬疑常在章末短切暗处对手的一步落子拉高悬念，群像战役或双主角故事则按场景自然轮换交接。',
        'check_effect': '切场坐标清晰不迷路，且切过去的一段确实提供了主视角无法直接看到的有效信息差。',
        'avoid_when': '主视角内即可自然得知或推演清楚的事，直接留在主视角内一气呵成更有代入感。',
        'good_example': '前场主角刚封存证物离开，另起分场切至城楼暗室，三句定清主官身份与急信，写完他下令截断渡口便收笔。',
        'bad_example': '在同一段落里频繁横跳进不同人物脑海播报心理，令读者难以分辨立足点。',
        'brief_example': '另起分场后前两三句定清人、地、事，演完主角盲区里的关键落子即稳稳收束。',
        'true_intent': '保持视角清晰纯净，让必要的视角切换真正产出悬念与信息价值。',
        'advanced_usage': '仅在多视角章节或章尾暗线分场按需取用。',
        'rigid_shell_removed': '消化掉配角视角场次下限与字数死框。',
    },
    {
        'id': 'N14',
        'title': '演透一场硬仗，段段有新筹码与新变化',
        'steps': ('step4', 'step5', 'step6'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法11', '星月法01/02', '113.2', '113.4'),
        'when_helpful': '把握单章推进节奏与详略，希望把核心局面演到骨头里且读着始终紧凑不拖沓时取用。',
        'optional_approaches': (
            '一章围绕一两场核心硬戏把局面演透，推进靠同场内每一段的新信息、新阻碍、新筹码或新反制，而不是把四五场戏压成走马灯梗概。',
            '无变化的赶路与例行寒暄顺手略过，把充裕篇幅留给主角亲历的僵持、试错与翻盘，普通换场直接从新地点写起。',
        ),
        'cross_genre_tips': '悬疑、历史、仙侠与职场都讲究“一场硬戏打透、段段加压改局”，让读者真正坐进场子里替主角捏汗。',
        'check_effect': '既有沉进现场的扎实代入感，又每段都在改写局势，既不原地磨叽也不流于流水账梗概。',
        'avoid_when': '高压之后的专门缓冲章可以放缓呼吸，但仍保持实在的轻任务收获。',
        'good_example': '整章聚焦深夜一次上门交易与当场试探，从推拒、摸出异样、撕破脸逼压到不动声色埋下反制，每轮都在改写生死筹码。',
        'bad_example': '整章在原地重复描写同一物件，或把五场大戏塞进两千字里一句话跳一个结果。',
        'brief_example': '围绕一两场核心硬戏演透局面，靠同场内段段新筹码与新阻碍推进，无变化过场顺手略去。',
        'true_intent': '回到星月法 01/02 真意：单场演透与段段推进兼得，杜绝原地磨叽与走马灯梗概两头跑偏。',
        'advanced_usage': '排单章核心硬戏与审读慢段/赶场段时重点对照。',
        'rigid_shell_removed': '消化掉速度档位表格，并纠正了“硬塞多场赶进度”的偏颇。',
    },
    {
        'id': 'N15',
        'title': '借影响判断的感官细节与对比带出临场感和触动',
        'steps': ('step5',),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1',
        'native_sources': ('方法13', '52-54', '110', '119', '160-161'),
        'when_helpful': '写现场动作、环境压迫或重场落定后的余味，希望画面鲜活可感、情绪自然触动读者时取用。',
        'optional_approaches': (
            '挑一两个主角在当下处境里真会注意到、并且会影响下一步判断或动作的感官细节，从局部动作的受阻、迟疑与应对里带出紧张感，句式随事态急缓自然收紧或舒展。',
            '到了重场落定、初见奇景或历尽波折的节点，可借明暗、新旧、喧嚣与寂静、险境与安稳的自然对比，或角色一个真实吃力、护短的微小选择，留出半拍停顿让余味散出来。',
        ),
        'cross_genre_tips': '险境与打斗重在声响、冷热、阻力与痛感的变化；日常、历史与言情重在风物明暗落差、烟火温度与细微举动后的留白。',
        'check_effect': '细节既能透露现场处境与风险变化，又能在关键节点让读者心头一动。',
        'avoid_when': '叙事正处在快速交代过渡阶段时，点到即走即可。',
        'good_example': '风雪扑进门缝压暗油灯，刀鞘抵上肩头透出寒气，只两笔触感便把驿站夜审的压迫立了起来。',
        'bad_example': '脱离人物当时的注意力焦点，罗列一大段与处境和判断无关的静止景物。',
        'brief_example': '选一两个影响判断的现场感官细节呈现受阻与变化，在情感落点借明暗动静对比留出半拍余味。',
        'true_intent': '让感官、节奏与对比自然服务于临场代入和情感共鸣。',
        'advanced_usage': '写现场险境、技艺展现或情感余韵段时按需取用。',
        'rigid_shell_removed': '消化掉感官种类数量与句长百分比配额。',
    },
    {
        'id': 'N16',
        'title': '让对白贴合当场意图，与行动自然接力',
        'steps': ('step5', 'step6'),
        'mount_mode': 'on_demand',
        'role_tier_scope': 'L1/L2',
        'native_sources': ('方法14', '56-57', '7.2', '157'),
        'when_helpful': '写试探交锋、静态谈判或日常互动对白，希望人物口气鲜活、说话与做事紧凑咬合时取用。',
        'optional_approaches': (
            '先看说话人此刻想打听虚实、施压、遮掩还是熟络：各有顾忌时让角色顺着平时口吻轻轻偏开话头，使知情不同的人听出各自的分寸；情势急迫或普通交接时直截了当把话说清。',
            '在问答、谈判或等待结果的静态场面里盯住尚未揭晓的环节和旁人反应拉出起伏；话推到关键处，交由具体的查证、交接、起身或决断动作接过去。',
        ),
        'cross_genre_tips': '朝堂商战重在客气分寸里的试探与动作落点，悬疑探案重在问话破绽与现场查验接力，言情日常重在嘴上轻偏开而手上见真章。',
        'check_effect': '人物开口贴合各自身份与当场算盘，对话与现场动作彼此推动、读来紧凑有味。',
        'avoid_when': '单纯的事务通报或急迫逃生中保持短促直白即可。',
        'good_example': '账房嘴上笑着应承早晚誊清，手却不动声色将底簿往袖边挪了半寸，主角便顺势伸手按住了册角。',
        'bad_example': '无论谁开口都是同一种腔调，或脱离现场动作空谈大段已知背景。',
        'brief_example': '顺着人物当场意图定话头分寸，在关键节点用具体动作、反应或查证接过话音往前推。',
        'true_intent': '让对白见人物、见分寸，并与现场行动无缝接力。',
        'advanced_usage': '写对手试探、静态议事或重头互动戏时按需取用。',
        'rigid_shell_removed': '消化掉全员潜台词与机械穿插小动作的配额。',
    },
)

_NATIVE_BY_ID: dict[str, dict[str, Any]] = {m['id']: m for m in NATIVE_ADVANCED_MODULES}

# ══════════════════════════════════════════════════════════════════════════════
# 4. 24-ITEM STEP SUMMARY (`W1-01..W6-04`) — Backward-compatible Step Index
# ══════════════════════════════════════════════════════════════════════════════

WHITELIST_ITEMS: tuple[dict[str, Any], ...] = (
    # Step 1
    {'id': 'W1-01', 'step': 'step1', 'native_modules': ('N2',), 'title': '从日常失衡的一刻切入故事', 'sources': ('方法01', '星月法05/12'), 'plot_value': '从熟悉生活刚出岔子的具体事件开场，让核心看点直接改变当场局面。', 'guard': '过往背景随事件展开逐步补足，开篇期待与终局遥相呼应。'},
    {'id': 'W1-02', 'step': 'step1', 'native_modules': ('N3',), 'title': '让能力、代价与下一步麻烦彼此咬合', 'sources': ('方法02', '星月法06'), 'plot_value': '写清主角依仗如何靠自身经验起效、受何条件限制，并让消耗自然引出新风波。', 'guard': '阶段收获与留下的痕迹共同成为下一局的起点。'},
    {'id': 'W1-03', 'step': 'step1', 'native_modules': ('N4', 'N1'), 'title': '用可见变化检验推进，按需设长线载体', 'sources': ('方法03/04', '星月法07'), 'plot_value': '每个阶段改变书中一项具体现实，长篇可选一件有实际用途的事物串起前后变化。', 'guard': '大谜团分阶段给读者实在回报并引出更深疑问。'},
    {'id': 'W1-04', 'step': 'step1', 'native_modules': ('N7',), 'title': '明确题材风味与核心人物清单', 'sources': ('方法06', 'type_kb'), 'plot_value': '立清本题材的核心看点，按局里分量梳理主角、核心角色与普通职责角色。', 'guard': '贴合本书自身题材逻辑与世界规则。'},
    # Step 2
    {'id': 'W2-01', 'step': 'step2', 'native_modules': ('N6',), 'title': '借角色碰到的门槛和现场细节带出世界', 'sources': ('方法05', '星月法08'), 'plot_value': '记下当前主线会撞上的规则、稀缺资源、违背后果及视线外的势力动向。', 'guard': '正文只取当前场景看得见、用得着的那一截规则。'},
    {'id': 'W2-02', 'step': 'step2', 'native_modules': ('N7',), 'title': '按角色在局里的分量展开印象与层次', 'sources': ('方法06', '星月法09/11'), 'plot_value': '核心角色初见抓剪影、随事件逐层显露诉求，普通办事角色记清身份与当场职能。', 'guard': '沿用书纲姓名，让笔墨轻重贴合人物作用。'},
    {'id': 'W2-03', 'step': 'step2', 'native_modules': ('N8',), 'title': '从无法兼容的利害里塑造对手与核心角色', 'sources': ('方法07',), 'plot_value': '写清关键人物最输不起的诉求与两难取舍，让对手站在自身位置算得合情合理。', 'guard': '场景里的动作和语气由人物利害与情境自然引出。'},
    {'id': 'W2-04', 'step': 'step2', 'native_modules': ('N9',), 'title': '把过往渊源挂在旧物上，借实事推进关系', 'sources': ('方法07', '星月法10'), 'plot_value': '记录关系起初的距离、知情范围与共有旧事，通过亲眼所见的实事更新判断。', 'guard': '让行动习惯与旧事自然合在相应人物卡里。'},
    # Step 3
    {'id': 'W3-01', 'step': 'step3', 'native_modules': ('N4',), 'title': '排成建立期待、试探、兑现与后果的因果链', 'sources': ('方法04', '星月法01/07'), 'plot_value': '明确本卷起点到卷末的现实变化，让每一段的收获和代价长出下一段变化。', 'guard': '核对每段是否带来新的筹码、关系或认知变化。'},
    {'id': 'W3-02', 'step': 'step3', 'native_modules': ('N3',), 'title': '延续前文代价与小考验阶段兑现', 'sources': ('方法02', '星月法16'), 'plot_value': '重大能力或秘密引出后先借可控事件产生可见效果，已付代价在后续持续发挥影响。', 'guard': '为更大的远期兑现留出上升空间。'},
    {'id': 'W3-03', 'step': 'step3', 'native_modules': ('N5',), 'title': '紧绷之后留出带轻任务的缓冲与余韵', 'sources': ('方法11', '星月法14'), 'plot_value': '重场之后放缓步子写收获与休整，顺手完成验证规则、拉近关系或听取风声的轻任务。', 'guard': '保持轻重交替的阅读呼吸。'},
    {'id': 'W3-04', 'step': 'step3', 'native_modules': ('N1',), 'title': '接稳已定稿实况并做好卷末因果收口', 'sources': ('方法03/16', '星月法21/22'), 'plot_value': '续排紧接已定稿的时间位置、状态与人物去向，卷末核对开卷承诺与遗留后果。', 'guard': '以已发生的正文事实作为续排依据。'},
    # Step 4
    {'id': 'W4-01', 'step': 'step4', 'native_modules': ('N11', 'N14'), 'title': '规划核心事件、前期打算与受阻变招', 'sources': ('方法08/11', '星月法02/12'), 'plot_value': '记清前情接到哪、本章处理哪件事、主角原本如何打算及遇阻后借何条件变招。', 'guard': '只规划影响走向的转折与结果，留出正文发挥空间。'},
    {'id': 'W4-02', 'step': 'step4', 'native_modules': ('N7', 'N12'), 'title': '安排场内角色反应与关键抉择落点', 'sources': ('方法06/09', '星月法09/11'), 'plot_value': '理清在场角色各自的理由与反应，两难时摆实得失并用定局动作落下变化。', 'guard': '按本章实际戏型取用方法，普通章轻装上阵。'},
    {'id': 'W4-03', 'step': 'step4', 'native_modules': ('N10', 'N5'), 'title': '画出信息差传递，顺着章内变化留出章尾', 'sources': ('方法10/11', '星月法03/13'), 'plot_value': '标明各人知情范围与传递事件，章尾顺着已兑现的变化留出下章可接的问题或决定。', 'guard': '伏笔达到设计需要时自然启用已有线索。'},
    {'id': 'W4-04', 'step': 'step4', 'native_modules': ('N13', 'N14'), 'title': '定清视角坐标与章内详略分布', 'sources': ('方法11/12', '星月法15'), 'plot_value': '把实时篇幅留给亲手攻坚与关键交涉，确需补充主角盲区时另起分场定清人地事。', 'guard': '常规路途与例行手续顺手压缩带过。'},
    # Step 5
    {'id': 'W5-01', 'step': 'step5', 'native_modules': ('N11', 'N14'), 'title': '在视角人物感知范围内展开行动与变招', 'sources': ('方法08/11', '星月法18'), 'plot_value': '贴着人物当下的眼耳、器物与处境推进，把独自试错、受阻与临场应对写实。', 'guard': '延续本书前文口吻，尊重知情边界与已定剧情。'},
    {'id': 'W5-02', 'step': 'step5', 'native_modules': ('N7', 'N16'), 'title': '让对白贴合当场意图，与行动自然接力', 'sources': ('方法06/14', '星月法11/19'), 'plot_value': '顺着说话人意图组织话头与轻偏开的分寸，推到关键处交由具体动作或查证接力。', 'guard': '具体动作、语言和节奏由实际句段自然落地。'},
    {'id': 'W5-03', 'step': 'step5', 'native_modules': ('N15',), 'title': '借影响判断的感官细节与对比带出临场感', 'sources': ('方法13', '星月法18'), 'plot_value': '挑一两个影响判断的感官细节呈现受阻与风险，在情感落点借对比与停顿浮出余味。', 'guard': '句式呼吸随事态急缓自然收紧或舒展。'},
    {'id': 'W5-04', 'step': 'step5', 'native_modules': ('N12', 'N13'), 'title': '落出章卡约定的抉择与章尾效果', 'sources': ('方法09/11/12', '星月法13'), 'plot_value': '把关键决定落在可见举动与现场反应上，在章尾实现章卡承诺的变化与下一步悬念。', 'guard': '换焦点大方分段，多视角分场先定清坐标。'},
    # Step 6
    {'id': 'W6-01', 'step': 'step6', 'native_modules': ('N14',), 'title': '按阅读体感定位慢段与卡点', 'sources': ('方法15', '星月法02/20'), 'plot_value': '区分蓄力与重复感受，对发慢或发虚的具体句段选择压短、补新阻力或转入行动。', 'guard': '保留原段承担的剧情作用，做最小可行改动。'},
    {'id': 'W6-02', 'step': 'step6', 'native_modules': ('N7', 'N16'), 'title': '核对人物意图、信息由来与前后接续', 'sources': ('方法14/15', '星月法11/20'), 'plot_value': '看消息怎么来、角色为何说、主角听完做了什么，核对修改后的段落是否接得上前后文。', 'guard': '保护原本顺畅传神的动作、心里话与生活烟火气。'},
    {'id': 'W6-03', 'step': 'step6', 'native_modules': ('N3', 'N4'), 'title': '核对知情边界、器物规则与因果一致', 'sources': ('方法04/15', '星月法17/22'), 'plot_value': '核对视角知情范围、人物口吻、器物状态与世界规则前后一致，从有证据处核验伏笔进展。', 'guard': '以正文实际呈现的证据为准。'},
    {'id': 'W6-04', 'step': 'step6', 'native_modules': ('N5',), 'title': '提炼定稿概要，向下一章交接已发事实', 'sources': ('方法16', '星月法21/22'), 'plot_value': '记下本章实际发生的决定、处境变化、代价、新获知的事实、人物去向与伏笔状态。', 'guard': '供下一章排卡与续写时按需读取。'},
)


# ══════════════════════════════════════════════════════════════════════════════
# 4B. UNIFIED SIX-STEP XINGYUE-STANDARD WRITING SPEC (`S1-01..S6-02`)
#     Single canonical source unifying:
#       - 星月写作 22 法 & 07 新框架取用对照
#       - 82e994b 五环总账精华（去解释尾巴 / 去零风险过场 / 开阔舞台 / 主角独处）
#       - 段落制作 25 项核验（世界先运转 / 制度生效再讲 / 解释归解释者 / 每句占篇幅）
#       - 用户自研核心资产（配角生态权重 / 三层人格落差 / 人称视角未知 / 长线载体与代价）
# ══════════════════════════════════════════════════════════════════════════════

UNIFIED_SIX_STEP_SPEC: tuple[dict[str, Any], ...] = (
    # Step 1
    {
        'id': 'S1-01', 'step': 'step1', 'title': '卖点首场入戏、开阔舞台与主角生活底座',
        'what_to_write': '确定开篇第一件能让读者直接看见核心卖点的具体事件，立清主角真实生活底座、向往牵挂与运转中的大舞台，让不同题材长出各自原生戏肉。',
        'what_not_to_write': '略去脱离事件的世界编年史开局，避开窄小孤岛罐头套路与把所有题材压成单一屋里谈判模板。',
        'sources': ('星月法05/12', '五环总账#2/#4', '82e994b书纲底座'),
    },
    {
        'id': 'S1-02', 'step': 'step1', 'title': '金手指与优势绑定经验、代价和下一步',
        'what_to_write': '写清主角核心优势或金手指如何靠自身经验起效、受何条件制约并留下消耗，解决眼前事后自然长出下一阶段风波。',
        'what_not_to_write': '避开无成本万能外挂与爽完即断线的孤立事件。',
        'sources': ('星月法06/07', '自研法02'),
    },
    {
        'id': 'S1-03', 'step': 'step1', 'title': '人称未知基调、长线载体与流派边界',
        'what_to_write': '同步定清本书流派组合、主要依靠哪种人称未知结构制造追读感，按需设一件有实用功能的长线载体并让结局回应开篇期待。',
        'what_not_to_write': '守住本题材边界、不跨流派混塞设定，远期背景留待后文展开。',
        'sources': ('自研法01/03', '星月法04/22'),
    },
    # Step 2
    {
        'id': 'S2-01', 'step': 'step2', 'title': '世界卡只记会卡住选择的活规则与暗流',
        'what_to_write': '只记录本卷主线会亲手撞上的制度门槛、资源稀缺、违背后果及主角视线外的势力动向（按题材激活对应体系）。',
        'what_not_to_write': '略去正文用不上的静态百科与抽象公式，制度留到生效时再借现场显露。',
        'sources': ('星月法08', '自研法05', '段落25项#8'),
    },
    {
        'id': 'S2-02', 'step': 'step2', 'title': '配角生态权重与合理反派起因',
        'what_to_write': '只给牵动主线的核心人物建厚卡，写清其真实利益死局、合理起因与个人日程；过场人仅入章卡带身份来意，背景传闻挂旧事撑厚度。',
        'what_not_to_write': '避开无缘无故的降智反派、给过场跑腿角色建常驻厚卡或无前置铺垫凭空冒出关键人物。',
        'sources': ('自研法06', '星月法09', '五环总账#4-#6'),
    },
    {
        'id': 'S2-03', 'step': 'step2', 'title': '三层人格落差与可验证的关系变化',
        'what_to_write': '核心人物卡改记对外面具、常态习惯与踩底线绝境底色三件活事实，以及经历、眼界和知情范围；关系卡记共有旧事与更新判断的实事。',
        'what_not_to_write': '避开干瘪性格标签与千人一面脸谱模板，身世履历随事件分次透露。',
        'sources': ('自研法07', '星月法10/11', '段落25项#9/#12'),
    },
    # Step 3
    {
        'id': 'S3-01', 'step': 'step3', 'title': '期待、试探、兑现与后果的不可逆因果链',
        'what_to_write': '写清本卷起点到卷末的现实变化，每段区间改变至少一项现实（筹码、位置、关系或认知），让阶段小胜利长出下一个更大局面。',
        'what_not_to_write': '避开连续数章原地摩擦的水日常与固定数字换速公式。',
        'sources': ('星月法01/07/16', '自研法04'),
    },
    {
        'id': 'S3-02', 'step': 'step3', 'title': '主角自主生活线与带轻任务的缓冲',
        'what_to_write': '紧戏之后留出主角独处沉淀、清点收获、研究升级或熟人相处的空间，顺手完成验证规矩、推近关系或听见风声的轻任务。',
        'what_not_to_write': '避开让主角沦为被剧情人物连环敲门支配的被动工具人，也避开无任务空转水日常。',
        'sources': ('五环总账#3/#15', '星月法14', '自研法11'),
    },
    {
        'id': 'S3-03', 'step': 'step3', 'title': '代价延续、滚动衔接与卷末收口',
        'what_to_write': '延续前文消耗、时限与伏笔载体，滚动续排紧接定稿实况，卷末核对开卷承诺与遗留后果是否落到实处。',
        'what_not_to_write': '避开刚付代价下章莫名清零或脱离已定稿事实凭空续排。',
        'sources': ('自研法02/16', '星月法21/22'),
    },
    # Step 4
    {
        'id': 'S4-01', 'step': 'step4', 'title': '演透值得经历的硬戏，聚焦之前世界已在运转',
        'what_to_write': '记清前情接到哪、焦点到来前场内正在发生什么、本章值得让读者亲历的核心行动/奇遇/冲突，收在真正改变人物处境、关系或感受的那一步。',
        'what_not_to_write': '避开四五场走马灯梗概、避开连庄屋里对账谈判，也避开将零风险家务与凑数拍门过场独立建场。',
        'sources': ('星月法02/12', '自研法11', '段落25项#2/#15/#16', '82e994b分场'),
    },
    {
        'id': 'S4-02', 'step': 'step4', 'title': '三问信息链、场合压力与视角边界联动',
        'what_to_write': '标清本场压力场合及星月三问（消息怎么来、配角因何愿说、主角听完做什么）与视角看见/漏看/误判之处，补全另一半真相才单列副视角。',
        'what_not_to_write': '避开无来路信息、过场人说完就走凑废戏与展开演配角幕后过程，章卡留出具体句式给正文发挥。',
        'sources': ('星月法03/11', '自研法10/12', '五环总账#7'),
    },
    {
        'id': 'S4-03', 'step': 'step4', 'title': '章内落袋变化与章尾可接入口',
        'what_to_write': '确认本章实际兑现的变化与启用的伏笔证据，顺着该变化在章尾留下下一章具体可接的问题、实据或决定。',
        'what_not_to_write': '避开提前剧透未解锁机密与章尾抒情总结。',
        'sources': ('星月法13/17', '段落25项#24'),
    },
    # Step 5
    {
        'id': 'S5-01', 'step': 'step5', 'title': '钻进视角现场演实事，事实落定即收笔',
        'what_to_write': '稳稳站在视角人物眼耳与处境里写，点地即入、关键动作写到成立的一步，借感官证据与三层人格落差显张力，留住主角独处思考与活人烟火气。',
        'what_not_to_write': '省去事后解释尾巴与旁白翻译、省去空景风声读秒垫句、静态物品展览与零风险家务碎步，守住视角知情边界。',
        'sources': ('星月法18', '五环总账#9/#10/#15', '段落25项#5/#13/#21/#25'),
    },
    {
        'id': 'S5-02', 'step': 'step5', 'title': '对白贴合职业意图，结果干脆落定留气口',
        'what_to_write': '对白从说话人当场意图、身份礼数与三层底色自然生发并与行动接力，关键爆发结果一两句干脆落定留给旁人反应，起身或看向自然接出回应。',
        'what_not_to_write': '省去借角色长台词背诵制度或背景说明书、省去语气微笑低级播报与无后续寒暄过场，避开嘶吼套词堆砌与旁白解说破折号。',
        'sources': ('星月法11/19', '五环总账#16-#18', '段落25项#10-#12'),
    },
    {
        'id': 'S5-03', 'step': 'step5', 'title': '守住流派语感与自然段落呼吸',
        'what_to_write': '延续前文尾段或同题材真书原文气息，详略随人物当下在意的事自然流动，普通转场直接从新地点写起，换焦点大方分段，写到章尾承诺即收。',
        'what_not_to_write': '避开跨流派串词与连续机械人名报幕，也避开为躲人名造无主语怪句。',
        'sources': ('星月法13/15', '五环总账#19', '段落25项#18/#23'),
    },
    # Step 6
    {
        'id': 'S6-01', 'step': 'step6', 'title': '逐句查真病灶，按症做最小疏通',
        'what_to_write': '核对事后解释尾巴、无用过场与重复慢段、星月三问闭环、三层人格及视角事实一致，每条意见给具体句段、问题、原段作用与最小改法。',
        'what_not_to_write': '避开机械数字配额挑刺，完整保留原稿传神的主角独处思考、克制停顿与生活烟火气。',
        'sources': ('星月法02/20', '段落25项#25', '五环总账#15/#18'),
    },
    {
        'id': 'S6-02', 'step': 'step6', 'title': '定稿概要与四项跨卡事实回写',
        'what_to_write': '提炼客观概要并同步回写关系卡（面具与判断更新）、知情差台账、代价与时限台账、伏笔与配角台账（分清已办/可办/待揭示原句证据与升格去向）。',
        'what_not_to_write': '避开脑补正文未写内容，也避开漏记已经改变的现实与人物去向。',
        'sources': ('星月法17/21/22', '段落25项#24'),
    },
)


def get_unified_step_spec(step_or_alias: str) -> tuple[dict[str, Any], ...]:
    """Return canonical Xingyue-standard writing spec items for a step."""
    sid = normalize_step_id(step_or_alias)
    return tuple(it for it in UNIFIED_SIX_STEP_SPEC if it['step'] == sid)


def render_unified_step_spec(step_or_alias: str, *, compact: bool = False) -> str:
    """Render the unified Xingyue-standard spec (what to write / what to avoid / sources)."""
    sid = normalize_step_id(step_or_alias)
    items = get_unified_step_spec(sid)
    if not items:
        return ''
    if compact:
        bits = [
            f"[{it['id']} {it['title']}（{'·'.join(it['sources'])}）] 写：{it['what_to_write']} 避：{it['what_not_to_write']}"
            for it in items
        ]
        return '【本步统一星月式规范】' + ' '.join(bits)
    lines = ['【本步统一星月式规范（该写 / 避开 / 出处）】']
    for it in items:
        src = ' / '.join(it['sources'])
        lines.append(
            f"- **{it['id']} {it['title']}**（出处：{src}）：{it['what_to_write']} 避开：{it['what_not_to_write']}"
        )
    return '\n'.join(lines)


def normalize_step_id(step_or_alias: str) -> str:
    raw = str(step_or_alias or '').strip().lower()
    if raw in ('step1', 'step01', 'step01_outline', '1', '1a', '1b'):
        return 'step1'
    if raw in ('step2', 'step02', 'step02_world_cast', '2', '2a', '2b', '2c'):
        return 'step2'
    if raw in ('step3', 'step03', 'step03_volume', '3', '3a', '3b', '3c'):
        return 'step3'
    if raw in ('step4', 'step04', 'step04_chapter_card', '4', '4a', '4b'):
        return 'step4'
    if raw in ('step5', 'step05', 'step05_draft_prose', '5', '5a', '5b'):
        return 'step5'
    if raw in ('step6', 'step06', 'step06_review_update', '6', '6a', '6b'):
        return 'step6'
    return raw


def get_hard_constraints_for_step(step_or_alias: str) -> tuple[dict[str, Any], ...]:
    """Return constructive stage method anchors bound to a step."""
    sid = normalize_step_id(step_or_alias)
    return tuple(h for h in CORE_HARD_CONSTRAINTS if sid in h['steps'])


def render_hard_constraints_block(step_or_alias: str, *, compact: bool = False) -> str:
    """Render constructive stage methods in natural Xingyue voice."""
    sid = normalize_step_id(step_or_alias)
    items = get_hard_constraints_for_step(sid)
    if not items:
        return ''
    if compact:
        return '【本步写作方法提示】' + '；'.join(f"{h['title']}：{h['rule']}" for h in items)
    lines = ['【本步常用构造方法参考】']
    for h in items:
        lines.append(f"- **{h['title']}**：{h['rule']}")
    return '\n'.join(lines)


def get_native_modules_for_step(
    step_or_alias: str,
    *,
    include_on_demand: bool = False,
    active_triggers: tuple[str, ...] | list[str] = (),
) -> tuple[dict[str, Any], ...]:
    """Return digested constructive writing methods (`N1–N16`) for a step."""
    sid = normalize_step_id(step_or_alias)
    trig_set = {str(t).strip().upper() for t in (active_triggers or ()) if str(t).strip()}
    out: list[dict[str, Any]] = []
    for mod in NATIVE_ADVANCED_MODULES:
        if sid not in mod['steps']:
            continue
        if mod['mount_mode'] == 'core' or include_on_demand or mod['id'] in trig_set:
            out.append(mod)
    return tuple(out)


def render_native_reference_catalog(step_or_alias: str) -> str:
    """Render constructive scene-specific writing methods catalog."""
    sid = normalize_step_id(step_or_alias)
    cards = [m for m in NATIVE_ADVANCED_MODULES if sid in m['steps']]
    if not cards:
        return ''
    header = (
        '【按场景选用的创作方法（本章遇到对应戏型时可取用，也可将 0–2 项代号记入 `selected_native_cards` 随章卡带给写手；常规顺推章留空即可）】'
        if sid == 'step4'
        else '【按需取用的创作方法参考】'
    )
    lines = [header]
    for m in cards:
        lines.append(f"- `{m['id']}` {m['title']}：{m['brief_example']}")
    return '\n'.join(lines)


def resolve_selected_native_cards(scene_data: dict[str, Any] | None = None) -> list[str]:
    """Return ONLY the `N1–N16` method IDs explicitly selected for this chapter (default empty)."""
    if not isinstance(scene_data, dict):
        return []
    raw = scene_data.get('selected_native_cards') or scene_data.get('selected_cards') or ()
    if isinstance(raw, str):
        raw = [x.strip() for x in re.split(r'[,，、\s]+', raw) if x.strip()]
    out: list[str] = []
    for item in raw:
        nid = str(item or '').strip().upper()
        if nid in _NATIVE_BY_ID and nid not in out:
            out.append(nid)
    return out[:2]


def render_selected_native_cards(
    selected_ids: list[str] | tuple[str, ...],
    *,
    compact: bool = True,
) -> str:
    """Render explicitly chosen writing methods in clean constructive prose."""
    picked = [_NATIVE_BY_ID[str(x).strip().upper()] for x in (selected_ids or ()) if str(x).strip().upper() in _NATIVE_BY_ID]
    if not picked:
        return ''
    if compact:
        lines: list[str] = []
        for m in picked[:2]:
            tip = str(m.get('brief_example') or m['optional_approaches'][0]).split('，', 1)[0].split('；', 1)[0].strip().rstrip('。')
            if len(tip) > 22:
                tip = tip[:21].rstrip('，、；：') + '…'
            lines.append(f"【方法参考·{m['title']}】{tip}。")
        return '\n'.join(lines)
    blocks: list[str] = []
    for m in picked[:2]:
        opts = ''.join(m.get('optional_approaches') or ())
        blocks.append(
            f"### {m['title']}\n"
            f"{opts}\n"
            f"迁移参考：{m.get('cross_genre_tips', '')}"
        )
    return '\n\n'.join(blocks)


def render_native_step_block(
    step_or_alias: str,
    *,
    compact: bool = False,
    include_on_demand: bool = False,
    active_triggers: tuple[str, ...] | list[str] = (),
) -> str:
    """Render constructive writing methods for a step."""
    sid = normalize_step_id(step_or_alias)
    mods = get_native_modules_for_step(
        sid,
        include_on_demand=include_on_demand,
        active_triggers=active_triggers,
    )
    if not mods:
        return ''
    if compact:
        return '【创作方法参考】' + '；'.join(f"{m['title']}：{m['brief_example']}" for m in mods)
    lines = ['### 创作方法参考']
    for m in mods:
        lines.append(f"- **{m['title']}**：{m['optional_approaches'][0]}")
    return '\n'.join(lines)


def get_step_whitelist(step_or_alias: str) -> tuple[dict[str, Any], ...]:
    sid = normalize_step_id(step_or_alias)
    return tuple(item for item in WHITELIST_ITEMS if item['step'] == sid)


def render_step_whitelist_block(
    step_or_alias: str,
    *,
    compact: bool = False,
    include_tier_law: bool = False,
) -> str:
    """Render concise constructive step summary."""
    sid = normalize_step_id(step_or_alias)
    items = get_step_whitelist(sid)
    if not items:
        return ''
    if compact:
        bits = [f"{it['title']}：{it['plot_value']}" for it in items]
        return '【本步方法】' + ' '.join(bits)
    lines = [f'### 本步创作方法（{sid.upper()}）']
    if include_tier_law:
        lines.append(f'- {ROLE_TIER_LAW}')
    for it in items:
        lines.append(f"- **{it['id']}｜{it['title']}**：{it['plot_value']}（{it['guard']}）")
    return '\n'.join(lines)


def audit_whitelist_pack() -> dict[str, Any]:
    """Integrity audit for the digested constructive writing methods library:
    1) Zero single-book plot or proper-noun contamination (both names AND plot props like 放行联单/焊死假管/蓝章原单/改派令);
    2) Zero prohibitions, rigid commands, or raw catalog jargon (`严禁/绝不/切忌/禁止/不准/必须/必守/硬限制/铁律/五维代价/三阶演化/五节点/五类手段/认知阶梯`);
    3) Zero mechanical percentage/count quotas;
    4) Complete 16 constructive methods (`N1–N16`), 8 stage anchors (`X1–X8`), and 24 step entries (`W1-01..W6-04`).
    """
    issues: list[str] = []
    _single_book_re = re.compile(
        r'林叙|赵明远|三号桩|三号主桩|周明浩|江北高架|放行联单|焊死假管|蓝章原单|改派令|姜茶|'
        r'沈砚|陆知行|钱万贯|顾崇山|周长顺|林老栓|裴青|韩有德|周焕|白狼驿|'
        r'谢安|钱满堂|阿福|前巷老周|青石坊|聚灵阁|借寿符|'
        r'江临|严世忠|装卸工老马|断指老郑|零号车|青峰隧道|末班冷链车|'
        r'顾昭|顾成山|顾长海|沈衡|许明轩|青阳城|云麓书院|'
        r'陈泊|陈三爷|老水鬼赵五|白袍采办|鬼愁湾|白沙江|潜江捞玉'
    )
    _ban_or_jargon_re = re.compile(
        r'严禁|绝不|切忌|禁止|不准|必须|必守|硬限制|铁律|五维代价|三阶演化|五节点|五类手段|认知五阶梯|认知阶梯'
    )
    _quota_re = re.compile(r'每章至少\d|短句20|短句比例|每场至少\d|每句.*潜台词|配角POV至少')

    if len(CORE_HARD_CONSTRAINTS) != 8:
        issues.append(f'Expected 8 stage anchors (X1-X8), got {len(CORE_HARD_CONSTRAINTS)}')
    seen_xids: set[str] = set()
    for hc in CORE_HARD_CONSTRAINTS:
        xid = str(hc.get('id') or '')
        if xid in seen_xids:
            issues.append(f'Duplicate anchor id: {xid}')
        seen_xids.add(xid)
        blob_x = f"{hc.get('title', '')} {hc.get('rule', '')}"
        if _single_book_re.search(blob_x):
            issues.append(f'Stage anchor {xid} leaked single-book plot/name')
        if _ban_or_jargon_re.search(blob_x):
            issues.append(f'Stage anchor {xid} leaked prohibition/jargon wording')

    if len(NATIVE_ADVANCED_MODULES) != 16:
        issues.append(f'Expected 16 constructive methods (N1-N16), got {len(NATIVE_ADVANCED_MODULES)}')
    seen_nids: set[str] = set()
    for mod in NATIVE_ADVANCED_MODULES:
        nid = str(mod.get('id') or '')
        if nid in seen_nids:
            issues.append(f'Duplicate method id: {nid}')
        seen_nids.add(nid)
        for req_f in ('title', 'when_helpful', 'optional_approaches', 'cross_genre_tips', 'check_effect', 'brief_example'):
            if not mod.get(req_f):
                issues.append(f'Method {nid} missing field: {req_f}')
        blob = ' '.join([
            str(mod.get('title') or ''),
            str(mod.get('when_helpful') or ''),
            ' '.join(mod.get('optional_approaches') or ()),
            str(mod.get('cross_genre_tips') or ''),
            str(mod.get('check_effect') or ''),
            str(mod.get('good_example') or ''),
            str(mod.get('bad_example') or ''),
            str(mod.get('brief_example') or ''),
        ])
        if _quota_re.search(blob):
            issues.append(f'Method {nid} leaked mechanical quota')
        if _single_book_re.search(blob):
            issues.append(f'Method {nid} leaked single-book plot/name: {_single_book_re.findall(blob)}')
        if _ban_or_jargon_re.search(blob):
            issues.append(f'Method {nid} leaked prohibition/jargon: {_ban_or_jargon_re.findall(blob)}')

    if len(WHITELIST_ITEMS) != 24:
        issues.append(f'Expected 24 step items, got {len(WHITELIST_ITEMS)}')
    by_step: dict[str, int] = {}
    for it in WHITELIST_ITEMS:
        st = str(it.get('step') or '')
        by_step[st] = by_step.get(st, 0) + 1
        blob_w = f"{it.get('title', '')} {it.get('plot_value', '')} {it.get('guard', '')}"
        if _single_book_re.search(blob_w):
            issues.append(f"Whitelist item {it.get('id')} leaked single-book plot/name")
        if _ban_or_jargon_re.search(blob_w):
            issues.append(f"Whitelist item {it.get('id')} leaked prohibition/jargon")
    for st in ('step1', 'step2', 'step3', 'step4', 'step5', 'step6'):
        if by_step.get(st) != 4:
            issues.append(f'Step {st} expected 4 items, got {by_step.get(st, 0)}')

    _raw_block_ref_re = re.compile(r'原库|原资料|板块\d')
    if len(UNIFIED_SIX_STEP_SPEC) != 17:
        issues.append(f'Expected 17 unified spec items (S1-01..S6-02), got {len(UNIFIED_SIX_STEP_SPEC)}')
    for sp in UNIFIED_SIX_STEP_SPEC:
        blob_sp = f"{sp.get('title', '')} {sp.get('what_to_write', '')} {sp.get('what_not_to_write', '')} {' '.join(sp.get('sources') or ())}"
        if not sp.get('sources'):
            issues.append(f"Unified spec {sp.get('id')} missing sources")
        if _single_book_re.search(blob_sp):
            issues.append(f"Unified spec {sp.get('id')} leaked single-book plot/name")
        if _ban_or_jargon_re.search(blob_sp):
            issues.append(f"Unified spec {sp.get('id')} leaked prohibition/jargon")
        if _raw_block_ref_re.search(blob_sp):
            issues.append(f"Unified spec {sp.get('id')} referenced raw unconverted block id")

    return {
        'passed': not issues,
        'hard_constraints_count': len(CORE_HARD_CONSTRAINTS),
        'native_modules_count': len(NATIVE_ADVANCED_MODULES),
        'unified_spec_count': len(UNIFIED_SIX_STEP_SPEC),
        'total_items': len(WHITELIST_ITEMS),
        'by_step': by_step,
        'cold_storage_prefixes': len(COLD_STORAGE_KEY_PREFIXES),
        'issues': issues,
    }
