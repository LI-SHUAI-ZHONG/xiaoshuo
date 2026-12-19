"""Clean Runtime Craft Knowledge Layer (v5.2).

Compiles the genuine human-authored causal mechanics hidden inside the previously
blacklisted / truncated material sources into lean, non-restrictive, situation-aware
runtime guidance for Steps 1–6:

  1. Static Network (1,341 structural bindings) -> Steps 1–2 structural gravity,
     character old-world cognitive baseline, absentee-character foreshadowing,
     and interest-driven relationship architecture.
  2. Dynamic Network (483 original causal trigger chains, stripped of 1,341
     machine-derived duplicate edges) -> Steps 3–4 & Step 6 plot causality,
     anti-filler pruning ruler, emotion-to-foreshadowing chain, and review diagnostics.
  3. Anchor Network (all 12 dimensions M/S/P/B/E/C/T/D/A/L/ID/U, including the
     repaired inline-details `ID` Identity dimension, stripped of robotic micro-action
     codes like `B3.27`) -> Steps 4–5 living-human perception -> old-experience
     comparison -> internal processing -> choice/action loop.
  4. Cleaned `资料库.txt` substantive directives (recovered from the 78%–94% colon-stub
     truncations in `materials_by_step/`, stripped of 666 circular machine templates)
     + `星月写作精华` segment-level causality diagnostics.

Design invariants (anti-freeze & anti-pollution):
  - ZERO emotion-adjective labeling prescriptions (never tell the model to "write
    astonished/sad"; always model the concrete sensory/experience mismatch and inner
    processing).
  - ZERO mandatory per-chapter rigid slots; situational craft activates strictly on
    demand from the current chapter's actual dramatic content.
  - ZERO negative-ban spam; states positive causal mechanics concisely so the model
    writes organically across every genre and chapter type.
"""
from __future__ import annotations

import re
from typing import Any


# ══════════════════════════════════════════════════════════════════════════════
# 1. ALL 12 DISTILLED ANCHOR DIMENSIONS (M/S/P/B/E/C/T/D/A/L/ID/U)
#    Stripped of robotic atomic codes (e.g. B3.27) & inline <details> noise.
# ══════════════════════════════════════════════════════════════════════════════

ANCHOR_12_DIMENSIONS: dict[str, dict[str, str]] = {
    'M': {
        'name': '物质',
        'role': '物件完整、损耗、旧物余温与凭证分量——让物件承载真实处境与牵挂，而非闲置摆设。',
    },
    'S': {
        'name': '空间',
        'role': '封闭/开阔、拥挤/疏离、座次与动线——借空间格局和人群站位自然立出压迫、安全或归属感。',
    },
    'P': {
        'name': '感知',
        'role': '角色最在意的事物决定其感官焦点（动态网 3.7→52.1）：先写眼前最先抓住他注意力的声色冷暖与异常局部。',
    },
    'B': {
        'name': '身体',
        'role': '饥饿、疲惫、受冻、受阻、动作停顿——只写真实生理状态与受阻反馈，拒绝机械摆拍微动作。',
    },
    'E': {
        'name': '情绪',
        'role': '情绪由具体触发事件生出，经压抑/滞留/缓冲逐步转化，绝不凭空贴形容词，也不靠台词直报心情。',
    },
    'C': {
        'name': '认知',
        'role': '拿自己过往熟悉的生活经验比对眼前新事物：对得上便寻常，对不上便产生疑惑、卡顿、重估与眼界改写。',
    },
    'T': {
        'name': '想法',
        'role': '分外显想法（开口表达）与内隐想法（独处时的自我安慰、私心算账、回避、回味与暗下决心）。',
    },
    'D': {
        'name': '决策',
        'role': '内部权衡（利弊/情感/权威压力）→ 形成判断 → 明确立场或暂且搁置，并在事后检验后果。',
    },
    'A': {
        'name': '行动',
        'role': '行动必带明确动因与可见结果，推进局面并付出可感知的时间、资源或关系代价。',
    },
    'L': {
        'name': '语言',
        'role': '开口只在交换信息、试探、施压、掩饰或改变关系立场时发生；无增量的例行寒暄直接概要带过。',
    },
    'ID': {
        'name': '身份',
        'role': '表层职业/出身/阶层与实权落差（修复自 ID1–ID140 身份锚点）：通过称呼变化、礼数身段与准入门槛自然呈现。',
    },
    'U': {
        'name': '意外',
        'role': '消息突降、预期落差、不确定性升高或命运岔路口——先冲击角色的原有预期，再逼出新观察或新选择。',
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 2. CLEANED SUBSTANTIVE DIRECTIVES RECOVERED FROM 资料库.txt (ZERO TEMPLATES)
# ══════════════════════════════════════════════════════════════════════════════

CLEAN_ZK_DIRECTIVES: dict[str, dict[str, str]] = {
    '1.4_背景角色': {
        'step': 'step5',
        'rule': '背景路人融入环境或动作背景，不占单独段落；若需开口不超过一两句，绝不展开无情节增量的闲聊寒暄。',
    },
    '1.5_缺席者': {
        'step': 'step2',
        'rule': '不在场或已分离的关键亲友/旧人可通过随身旧物、书信或独处回忆持续牵动主角心境与后续重大决定。',
    },
    '22.3_势力的自动变化': {
        'step': 'step2',
        'rule': '势力与地方格局不是静止背景板，应随时间收缩、扩张或收紧规矩，让角色从旁人风声与门槛变化中察觉“最近变了”。',
    },
    '31.4_世界基调': {
        'step': 'step1',
        'rule': '开篇前三章通过环境气息、人物身段与眼前异常/门槛立住世界基调，让读者清楚这是一个什么走向的故事。',
    },
    '33.2_晋升通道': {
        'step': 'step2',
        'rule': '明确底层向上攀爬的现实通道与准入门槛，让读者看得见主角想改变处境必须跨过什么、付出什么代价。',
    },
    '42.3_密度设计': {
        'step': 'step3',
        'rule': '信息与事件密度随章型自然伸缩：重章高密度紧推，轻章放低外部事件密度、把呼吸留给人物消化与心境沉淀。',
    },
    '43.2_信息博弈': {
        'step': 'step4',
        'rule': '有戏的对话本质是“给多少信息”与“藏多少心思”的拉扯；既不给新信息也不变关系的客套话一律压缩略过。',
    },
    '7.1_7.5_7.7_情感因果链': {
        'step': 'step5',
        'rule': '情绪必有可看见的触发一刻；大情绪释放前须在日常与独处里逐步蓄力，且铺垫与释放后的缓冲须匹配，最终沉淀为后续选择的底因。',
    },
    '7.2_情感在对话中的呈现': {
        'step': 'step5',
        'rule': '不贴“生气/伤心/惊讶”类标签词，而是借说话长短、改口、停顿、顾左右而言他或沉默呈现真实心绪。',
    },
    '112.3_112.4_开篇缺口与承诺': {
        'step': 'step1',
        'rule': '开篇既立住角色真实生活底盘，也须尽早露出一个让读者隐约觉得“前路不寻常/这里不太对劲”的缺口与类型命运承诺，不剧透中后期谜底。',
    },
    '119.5_脆弱时刻认同': {
        'step': 'step5',
        'rule': '角色面对超出自己掌控的局势时流露出的怕生、犹豫、舍不得或拿不准，是最容易拉近读者距离的真实时刻。',
    },
    '121.9_配角独立行动线': {
        'step': 'step3',
        'rule': '配角在主角不在场时同样按自身利益行事，其独立行动通过消息、规矩变化或撞场自然改写主线。',
    },
    '122.19_122.21_推进动力与停滞诊断': {
        'step': 'step6',
        'rule': '从信息、冲突、动机、认知四个维度检视章节是否空转；每章收束应自然带出读者想追问的下一步去向或悬而未决的疑问。',
    },
    '158_角色认知阶梯': {
        'step': 'step2',
        'rule': '角色认人按「第一印象（三句内抓表层锚点）→ 表层特征 → 中层逻辑 → 深度认知」逐层展开；熟人重逢顺着当下触发自然唤起共有旧事，并实质影响此刻应对。',
    },
    '147_他人视角与观察者滤镜': {
        'step': 'step2',
        'rule': '每个角色评价他人与事件都带着自身阵营底色（正/反/路人）、阶层词汇与关系标尺（自己人/亲友/爱人/陌生人/敌人/仇人），话里透出对这个人的真实态度而非冷漠传话。',
    },
    '148_149_观察权衡与立场': {
        'step': 'step4',
        'rule': '重大动身或抉择走活人因果链「观察眼前细节 → 对照旧经验 → 权衡利弊筹码 → 形成判断并确立立场 → 付诸利落做法」，立场靠当下行为与取舍立住。',
    },
    '117_认知错位': {
        'step': 'step4',
        'rule': '双方各据自身信息域说出真话，因前提与眼界错位自然生出试探、误判或锋芒碰撞，让对手戏鲜活真实而不依赖生硬的全知预判。',
    },
    '121.11_配角信息承载功能': {
        'step': 'step2',
        'rule': '配角只承载与其身份阶层匹配的局部实情与营生见闻（底层只知本层门道，不越级科普顶层机密），并始终保有自己正在办的活儿与去处。',
    },
    '120.14_主角视角与行动主脊': {
        'step': 'step3',
        'rule': '叙事始终紧跟主角当下正在推进的事与主视角；与主角无关的配角长戏留在幕后跑完，只把关键结果撞进主角所在节点，配角说完定下后续去向即离场。',
    },
    '17类功能对话筛选': {
        'step': 'step4',
        'rule': '只保留有后续的功能对话（获取信息、对应角色对人物/道具/科普的实用介绍、语言博弈、主动询问、关键人物搭话埋伏笔、正反交锋、朋友叙旧带以前共有旧事、主角偷听NPC关键情报、对事件看法与主角明智藏锋选择、中途入场关键人物提前开场白、反派简短谋划铺垫、各方利落开场与离场话术）；砍掉说教、无后续闲话与管事无故阴阳怪气，区分自己人/陌生人/敌人/仇人/爱人5类态度，老手凭身份经验预判来意、开门见山办事快。',
    },
    '57_人物语言艺术与去神态播报': {
        'step': 'step5',
        'rule': '关键人物与主角各有语言艺术：说话好听、有水平、有内涵、带潜台词，突出性格、特殊风姿气度与地位，心思藏在语言魅力里，省去“语气怎么变化、面上仍维持微笑”等低级神态播报。',
    },
    '156.5_关键动作与结果直落': {
        'step': 'step5',
        'rule': '把笔墨留给真正推动剧情或改写局面的关键动作：紧要的试错、脱险或交锋用准确动词写清蓄力、动作、必要停顿与直接结果，无关紧要的日常过场一笔带过；关键事实写清即收笔，不再用旁白替读者总结人物接下来会怎么做。',
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 2B. THREE NETWORKS × MULTI-CAMERA CHOREOGRAPHY (STATIC / DYNAMIC / ANCHOR)
#     Genuine runtime conversion of 静态网络 + 动态网络 + 锚点网络 into neutral camera logic.
# ══════════════════════════════════════════════════════════════════════════════

THREE_NETWORKS_CAMERA_BINDING: dict[str, dict[str, str]] = {
    'static_network_camera': {
        'title': '空间与人合一（立地点即见人事与结果）',
        'directive': (
            '开场或切场点出地点即落到里面正在发生的事，不单列空景摆设；'
            '关键物件与环境变化顺着人物的举动与视线带出、直指实际结果；关键人物的辨识特征与站位随当下互动自然呈现，不写成静态简历。'
        ),
    },
    'dynamic_network_camera': {
        'title': '行动详略与互动闭环（快慢变速、自然承接）',
        'directive': (
            '无变化的赶路与重复过场一笔带过，紧要的试错、脱险与交锋写清前因、动作与直接结果；'
            '多人博弈或公开场面按重要度调节详略，人物移动顺着沿途变化自然带出；场上点到的人物随即接上言行与回应，让对话和行动顺势往前推。'
        ),
    },
    'anchor_network_camera': {
        'title': '独处推演与感官确认（贴着实事见心念）',
        'directive': (
            '主角独处时顺着眼前具体难题与筹码自然盘算下一步，只留牵动后续选择的念头与动作；'
            '遇到超出过往见识的异常事物时，拿自身旧经验比对出落差而不贴抽象情绪标签；'
            '关键抉择前留出简练的利弊权衡，局势变化与线索均由视角人物亲眼亲耳确认。'
        ),
    },
}

SIX_CAMERA_MODES: dict[str, dict[str, str]] = {
    'CAM_1_PANORAMA': {
        'id': 'CAM_1_PANORAMA',
        'label': '① 全景带活气（静态网空间群像）',
        'when': '多人聚集的开阔场面、公开竞争、集会或会议开场与高潮回落时',
        'how': '一两句带出空间层次与人群动静，点地即入、人景合一，让大场面显出真实人气而不是几个人干站。',
    },
    'CAM_2_FAST_SLOW_CONTRAST': {
        'id': 'CAM_2_FAST_SLOW_CONTRAST',
        'label': '② 快慢对比与标尺（动态网节奏变速）',
        'when': '考核比试、公开竞标、轮番交锋或多人博弈推进时',
        'how': '无关旁人简要带过，先借有分量的对手或同辈立起当场标尺，轮到主角或关键节点时放缓节奏写实转折，结果落定后留出众人反应空间。',
    },
    'CAM_3_TRACKING_MOVE': {
        'id': 'CAM_3_TRACKING_MOVE',
        'label': '③ 跟随移镜头（动态网位移扫视）',
        'when': '角色穿过院落、街市、走廊或在场内换位时',
        'how': '镜头顺着角色移动扫过沿途人事与场面变化，自然完成空间过渡，不写迈腿、跨槛、推门等机械走路碎动作。',
    },
    'CAM_4_PROTAG_MACRO_SCAN': {
        'id': 'CAM_4_PROTAG_MACRO_SCAN',
        'label': '④ 主角视角宏观立人（静态网特征×位置 + 情报捕获）',
        'when': '前文已有铺垫、且主角此刻需要辨识关键人物或判断场内局势时',
        'how': '顺着主角扫视或感知，一两笔连贯带出对方抓眼风姿、场内站位以及他方视线联动，不写静止的外貌简历。',
    },
    'CAM_5_TIERED_CLOSEUP': {
        'id': 'CAM_5_TIERED_CLOSEUP',
        'label': '⑤ 分角色贴身近景（锚点网内隐想法与言行反差）',
        'when': '主角独处、分离后、特殊处境，或关键节点获得授权的重要复现剧情人物（核心爱人、尊长、对手）',
        'how': '主角独处时贴着具体物件与当下难题自然展开思索；重要复现角色仅在确有前后因果时给一拍短贴身视角写清内外反差，无关路人不给内心戏。',
    },
    'CAM_6_COMBAT_THREE_MODES': {
        'id': 'CAM_6_COMBAT_THREE_MODES',
        'label': '⑥ 三类交手视角（动态网硬碰撞直落结果）',
        'when': '正面交锋、暗中窥视或远方关键人物冲突时',
        'how': '(a)主角亲自对阵全程锁死主角视角，不中途切入对手内心；(b)主角暗中旁观他人或异兽交手时跟主角观察位，凭自身眼力看破门道；(c)主角不在场的远方关键交手锁单一主导视角。结果干净落地，敌退或异常均由视角人物眼耳痕迹确认。',
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 3. STEP-SCOPED DISTILLED RUNTIME PHYSICS (STATIC + DYNAMIC + ANCHOR + ZK)
#    Concise, neutral, causal — ZERO raw machine IDs, ZERO rigid templates!
# ══════════════════════════════════════════════════════════════════════════════

STEP_RUNTIME_PHYSICS: dict[str, dict[str, Any]] = {
    'step1': {
        'title': '运行层结构因果（主线引力、多元野生剧情母题与成长代价）',
        'principles': (
            '【主线引力挂钩与主角实底牌】主角眼前最贴身的私心、软肋或困境，须与全书核心悬念及故事命运方向自然扣上，并明确主角清晰可见的实力基线与底牌升级路径，让读者随时懂主角凭什么破局。',
            '【破除“办事大厅考核八股”的多元野生剧情母题】开篇与主线冲突切忌千篇一律写成“排队考核/柜台交货被小管事刁难→背规矩当众验货→高层下台发牌子”的工整样板戏；灵活运用山野奇遇异变、计划半途失控、师友夜话漏出惊天破绽、无道理可讲的生死追逃、怪人技艺试心或情义两难抉择，写出有意外毛边感的活故事。',
            '【阶梯通道与代价】清楚给出向上攀爬的现实通道与每一步跃升的真实代价，让长篇有远景拉力而不透支后期天花板。',
        ),
    },
    'step2': {
        'title': '运行层人物与世界骨架（旧经验底本、内心笔墨分层与活势力）',
        'principles': (
            '【旧世界经验底本与人物内心笔墨分层】为每个核心角色立清“迄今见过什么、没见过什么、笃信什么日常常识”及各自知道的那一小块局部信息；内心笔墨随人物分量分层：主角的所见所想可以完整展开，与主角有前因后果的核心人物在关键处偶尔透出一点心念或表里反差，功能配角只凭当面的言行立住；并为关键人物留一个抓眼特征，让主角一眼就能认出。',
            '【阵营关系滤镜与内外反差底本】立明每位角色的阵营底色、当面与背地的立场反差，以及眼下自己正在忙的活儿与去处；不在场的亲友或牵挂之人同样持续影响主角抉择。',
            '【活势力演变】各方势力与地界规则会随外部压力暗自收紧或异动，让世界在主角踏入前就已有温度与暗流。',
        ),
    },
    'step3': {
        'title': '卷纲中的主角经历、多元冲突母题与同时发生的事',
        'principles': (
            '【主角驱动与多元野生剧情轮换】同是一次出行，人物可能为谋生、求证、探秘、见人或避险而动；各章交替安排探索奇遇、日常师友烟火、突发变故失控与硬战破局，避免连续多章套用“窗口交差→管事刁难→验货打脸”的重复模板。',
            '【公开场面详略变速与自然群像】多人同处一地时，选那些确实改变主角处境的人的行动；与本事件有利害或身份关联的人（对手阵营、上位者随从、当事人）才给台词与反应。',
            '【配角幕后推进与情绪伏笔】场外的人可以继续办事；结果何时进入主角生活，由消息或人物实际抵达的时刻决定。',
            '【开篇方向】从人物当下的事起步，保留尚未揭晓的来由。',
        ),
    },


    'step4': {
        'title': '运行层单章调度因果（多镜头自然配合 × 角色权限 × 活人对话光谱）',
        'principles': (
            '【多镜头自然配合 × 角色分级权限】一章或一场内按剧情需要自然切换镜头，不限单一机位：进入新空间或多人场面时一两笔带出环境与人群动静（人群只作背景，无关路人不给单独台词）；人物移动或观察时顺着视线推进；遇到关键物件、异常细节或情绪节点时拉近写实；发生结果后切回周围人物反应。贴身近景用于主角独处与关键情绪，或在弹性第三人称下由本步点名授权核心复现人物开 1 拍短贴身视角呈现内外反差；镜头点名起身的人物随即接上言行。',
            '【非交易活人对话光谱与纯对白快拍】人物按真性情与亲疏说话：熟人师友间有家常闲聊、顺口打趣、嘴硬护短或直脾气抢白；话赶话时连续走零微动作纯对白快拍；仅在面对陌生利害方或确需探底时才留半句机锋，避免把所有对话都编成讨价还价或公堂验货。',
            '【主角底牌可见与实效规矩】把主角当前实力、底牌进度与当场生效规矩融进实事推进，告别无缘无故硬造反派、说书人旁白总结与脱离现场的百科直述。',
            '【动身前权衡与转折回应】主角赴关键地点或做重大抉择前，标出贴着细节的简短观察与利弊权衡；真正事件转折处明确由谁的目光切入、触发什么实质回应，只保留紧扣后续剧情的念头伏笔。',
        ),
    },
    'step5': {
        'title': '运行层活人落笔原理（自然活人语感、平实白描与纯对白快拍）',
        'principles': (
            '【平实白描与顺口语流】行文干净顺口：点出地点即落进角色正在做的事，日常动作放心用“走、看、说、拿、放”等平实常用动词，一句说清一件事，不拆成造作慢动作，也不跨题材串入异界公文或刑侦腔。',
            '【活人性情对话与零动作快拍】角色按各自脾气、亲疏与心境自然说话（有家常、打趣、火气与干脆拍板，不全员算账讨价还价）；话赶话时连续三五句单行纯对白快拍，不给每句话硬塞端茶摸袖等手部微动作。',
            '【主角为轴，轻重有度】无关过门一句滑过，真正好玩、惊险或动人的瞬间才放慢给特写；重大转折处顺着目光落到具体回应与后续念头。',
        ),
    },
    'step6': {
        'title': '运行层审稿因果诊断尺（主角驱动、多镜头边界与活人呼吸）',
        'principles': (
            '【诊断 1·主角驱动、合理阻力与视角权限】核查主角是否始终有清晰主线、真实底牌与实事推进；查杀无缘无故硬设反派、大段无关配角扯皮或路人抢特写；区分弹性第三人称（保护剧本授权的核心人物短贴身反应）与严格单视角限知。',
            '【诊断 2·镜头切换、动作详略与互动闭环】核查多人场面是否写出真实人群层次、关键动作是否写出精准动词与有效停顿而不水零风险家务、镜头点名起身的重要人物是否随即开口、人物出场描写是否自然服务于局势观察而非静态外貌简历。',
            '【诊断 3·反说书腔与现在发生时】核查有无抽离旁白总结、空景开篇、脱离现场的百科直述、空泛形容词堆砌或说教客套；遇反常事是否自然显出旧经验落差。',
            '【诊断 4·拉力与主编保护红线】确认章末有具体新处境与下章悬念；同时明确保护合理的过渡时间语、亲友真实温情与舒展句式呼吸，不做字词警察。',
        ),
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 4. SEVEN ON-DEMAND SITUATIONAL CRAFT PACKS (ANTI-FREEZE ROUTING)
#    Activated ONLY when the current chapter/scene genuinely triggers them!
# ══════════════════════════════════════════════════════════════════════════════

SITUATIONAL_CRAFT_PACKS: dict[str, dict[str, Any]] = {
    'SIT_SOLITARY_AFTERMATH': {
        'id': 'SIT_SOLITARY_AFTERMATH',
        'label': '主角独处钻研 / 离别余波 / 自主盘算情境',
        'anchor_dims': ('E', 'T', 'M', 'S'),
        'triggers': (
            '离家', '离村', '告别', '话别', '分别', '送别', '辞别', '远行', '独处', '分离',
            '夜宿', '睡不着', '回房', '回院', '独自', '一人', '人散', '背影', '想家', '失落', '受挫', '落选',
            '清点', '闭门', '推演', '钻研', '复盘', '试错', '盘膝', '打磨',
        ),
        'guidance': (
            '【情境参考·离别余波与独处自主盘算】\n'
            '- 主角独处或与人分开后，顺着眼前的具体物件与手头难题自然盘算下一步（只写牵动后续选择的关键物、资源缺口与念头，不记与剧情无关的琐碎流水账）。\n'
            '- 借旧物余温、眼前实情与自身卡点，让无人打扰时的思考、惦记或下一步定计自然沉淀成后续伏笔，不靠旁白说教或情绪标签。'
        ),
    },
    'SIT_UNFAMILIAR_MISMATCH': {
        'id': 'SIT_UNFAMILIAR_MISMATCH',
        'label': '初遇超常 / 新地界 / 阶层落差情境',
        'anchor_dims': ('U', 'P', 'C', 'ID', 'E'),
        'triggers': (
            '头一回', '第一次', '初见', '初入', '大派', '门派', '飞檐走壁', '奇异', '异象', '诡异',
            '反常', '盘问', '赔笑', '弯腰', '阶层', '冷淡', '差距', '震惊', '蹊跷', '异常',
            '新城市', '新公司', '新部门', '主星', '星域', '空间站', '裂隙', '禁区', '高阶', '圈层', '陌生', '未知',
        ),
        'guidance': (
            '【情境参考·遇超常或反常事件的活人反应】\n'
            '- 角色撞见超出自身过往见识的事物、人物身段骤变或暗藏隐患的反常细节时，不靠抽象情绪词交差，也不像早已习惯一样平淡接话。\n'
            '- 顺着活人反应推进：感官先卡在一个具体细节上 → 拿自己熟悉的生活常识一比发现对不上号 → 当下短暂顿住或按旧习惯试探落空 → 事后心里挥之不去、反复回味，自然把不对劲的拉力传给读者。'
        ),
    },
    'SIT_OPENING_DIRECTION': {
        'id': 'SIT_OPENING_DIRECTION',
        'label': '开篇立方向与缺口情境（前 3 章）',
        'anchor_dims': ('U', 'C', 'T', 'ID'),
        'triggers': (),  # Triggered cleanly when chapter_index <= 3
        'guidance': (
            '【情境参考·开篇方向感与眼前缺口】\n'
            '- 开篇需要捂住的是“中后期核心机密谜底”，而不是故事方向。无论慢热还是快节奏，前几章都要让读者看清：①主角眼下真实想挣什么、怕什么；②眼前这扇新大门或这桩异事究竟哪里不寻常、正把他引向怎样的更广阔局势。\n'
            '- 在合适收束处用贴合本流派语感的一两笔带出命运岔路的分量或眼前反常缺口，避免读完两章仍像平淡流水账。'
        ),
    },
    'SIT_TENSE_CONFRONTATION': {
        'id': 'SIT_TENSE_CONFRONTATION',
        'label': '高压交锋 / 谈判 / 博弈情境',
        'anchor_dims': ('D', 'L', 'ID', 'A'),
        'triggers': (
            '对峙', '摊牌', '交锋', '谈判', '质问', '审讯', '试探', '博弈', '反杀', '设局',
            '赔笑', '施压', '威胁', '造册', '考核', '选拔', '打脸', '翻盘',
        ),
        'guidance': (
            '【情境参考·高压交锋与台面博弈】\n'
            '- 进入剑拔弩张的直接交锋或紧急关头时，加快对白博弈节奏，话语直切要害、不绕虚套，每句话要么试探底牌、要么亮出条件规矩、要么迫使对方让步或露怯。\n'
            '- 各方站在各自身份与利益账本上行动，上位者少解释道理、直接给规矩与期限，弱势方靠实绩、凭证或察言观色寻生路。'
        ),
    },
    'SIT_MYSTERY_CLUE': {
        'id': 'SIT_MYSTERY_CLUE',
        'label': '悬疑勘验 / 证物错位情境',
        'anchor_dims': ('P', 'C', 'U', 'D'),
        'triggers': (
            '停尸间', '尸体', '尸检', '案发现场', '物证', '证词', '法医', '凶手', '嫌疑',
            '规则怪谈', '线索', '推理', '谜案', '时间差', '勘验', '口供', '密室',
        ),
        'guidance': (
            '【情境参考·悬疑勘验与线索错位】\n'
            '- 节奏利落紧凑，直接切入现场具体违和物证（时间差、多出的物件、互相打架的口供），让读者与视角人物同步撞上矛盾点。\n'
            '- 保留各方信息盲区，兑现眼前一步验证的同时抛出更深一层未解疑点，不拖泥带水抒情。'
        ),
    },
    'SIT_ACTION_COST': {
        'id': 'SIT_ACTION_COST',
        'label': '实战交手 / 追逃突围 / 硬仗情境',
        'anchor_dims': ('A', 'B', 'M', 'S'),
        'triggers': (
            '斗法', '厮杀', '袭杀', '追杀', '比武', '试炼', '闯关', '突围', '夜袭', '围攻', '逃亡', '激战', '搏杀',
            '格斗', '枪战', '猎杀', '变异兽', '兽潮', '交手', '切磋', '擂台', '伏击', '脱险', '破防', '反杀',
        ),
        'guidance': (
            '【情境参考·实战与闯关硬推】\n'
            '- 紧盯空间距离、重心与体力或资源承受阈值，用准确动词写清蓄力、关键招式、必要停顿与直接结果及代价；句式干脆有力，不插无关闲谈与抒情慢放。'
        ),
    },
    'SIT_RELATIONSHIP_SHIFT': {
        'id': 'SIT_RELATIONSHIP_SHIFT',
        'label': '情感拉扯 / 关系移位情境',
        'anchor_dims': ('E', 'L', 'D', 'T'),
        'triggers': (
            '心动', '拉扯', '婚约', '试探', '和离', '醋意', '误会', '破冰', '宅斗', '宫斗',
            '信任', '背叛', '暗恋', '重逢', '反目',
        ),
        'guidance': (
            '【情境参考·关系移位与试探】\n'
            '- 让称呼、距离与可拒绝边界随具体事件发生可见移位；双方各有独立顾虑与防线，通过一次具体取舍更新彼此判断，不靠旁白直呼情绪标签。'
        ),
    },
    'SIT_SUPPORTING_COLLISION': {
        'id': 'SIT_SUPPORTING_COLLISION',
        'label': '配角幕后结果撞入主角节点情境',
        'anchor_dims': ('ID', 'A', 'L', 'D'),
        'triggers': (
            '闯入', '被拒', '碰壁', '退礼', '退回', '拒收', '押下', '推门进来',
            '带回消息', '来报', '寻来', '打断修炼', '挖药', '采药',
            '分头', '各自去', '撞入', '告急', '赶来告知', '求见被拒',
        ),
        'guidance': (
            '【情境参考·配角幕后结果撞入主角节点】\n'
            '- 先稳住主角眼下正在干的事；与主角无关的配角长戏放幕后跑完，直接切配角携结果撞入主角所在节点。\n'
            '- 配角开口带着自身的阵营底色、亲疏态度与共有旧事直奔主题，说完做出自己接下来的独立选择离场，把局面与决断稳稳交回主角手里。'
        ),
    },
    'SIT_STORY_NPC_INQUIRY': {
        'id': 'SIT_STORY_NPC_INQUIRY',
        'label': '剧情人物认知询问链情境',
        'anchor_dims': ('P', 'C', 'ID', 'L'),
        'triggers': (
            '打听', '问路', '探问', '杂役', '管事', '掌柜', '伙计', '茶摊', '熟面孔', '问起', '寻到',
            '药铺', '铁匠铺', '客栈', '前台', '保安', '同事', '医生', '老板', '中介', '技师', '调度员', '摊主', '店员',
        ),
        'guidance': (
            '【情境参考·剧情 NPC 认知询问链】\n'
            '- 顺着四步自然因果推进：①主角视角先看到场内异常细节生出好奇 → ②向场内已铺垫（或先寻到）的 NPC 开口询问 → ③对方先凭自身身份与经验判断主角是什么人 → ④对方结合亲历与立场给出回应（保留实用信息，去掉无故阴阳怪气与说教），问完各忙各事。'
        ),
    },
    'SIT_LENS_DECISION_TURN': {
        'id': 'SIT_LENS_DECISION_TURN',
        'label': '动身前权衡与贴身眼光转场情境',
        'anchor_dims': ('P', 'D', 'T', 'A'),
        'triggers': (
            '动身', '决定去', '赴约', '转折', '看向', '权衡', '筹码', '改主意', '应对',
            '掂量', '盘算', '赴镇', '进院', '抉择',
        ),
        'guidance': (
            '【情境参考·动身前权衡与转折回应】\n'
            '- 主角去往关键地点或拍板重大决定前，顺着眼前细节留两三笔真实的利弊掂量，想清楚再动；\n'
            '- 遇真正事件转折时，顺着贴身目光自然落到关键人物的实质回应动作与紧扣后续剧情的念头伏笔上，无关杂念自然留白。'
        ),
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 5. SITUATIONAL ROUTER & STEP FORMATTER
# ══════════════════════════════════════════════════════════════════════════════

def select_situational_craft(
    *,
    context_text: str = '',
    stage_engine_id: str = '',
    paradigm_id: str = '',
    chapter_index: int = 1,
    max_packs: int = 2,
) -> list[dict[str, Any]]:
    """Select ONLY the situational craft packs genuinely relevant to this chapter/scene.

    Prevents cross-chapter freezing: a fast mystery/combat chapter gets mystery/action
    packs and NEVER gets forced into separation monologues; a slow home-leaving chapter
    gets solitary aftermath + unfamiliar mismatch + opening direction cleanly.
    """
    blob = str(context_text or '')
    se = str(stage_engine_id or '').strip().upper()
    pid = str(paradigm_id or '').strip().upper()

    scored: list[tuple[int, str, dict[str, Any]]] = []
    for pack_id, pack in SITUATIONAL_CRAFT_PACKS.items():
        if pack_id == 'SIT_OPENING_DIRECTION':
            # Only fires on early chapters (Ch 1–3); keep modest base score so genuinely triggered
            # dramatic packs win primary slots first (while Ch 1-2 SE_LIFE_ENTRY still retains it below).
            if 1 <= int(chapter_index or 1) <= 3:
                score = 12 if se == 'SE_LIFE_ENTRY' else 10
                scored.append((score, pack_id, pack))
            continue

        hits = sum(1 for kw in (pack.get('triggers') or ()) if kw and kw in blob)
        score = hits * 10
        # Gentle stage-engine affinity boost (never forces an unrelated pack if hits == 0,
        # except when context_text is empty and stage_engine clearly defines the scene type)
        if pack_id == 'SIT_MYSTERY_CLUE' and (se == 'SE_MYSTERY_CASE' or pid == 'P5'):
            score += 18 if (hits > 0 or not blob.strip()) else 6
        elif pack_id == 'SIT_TENSE_CONFRONTATION' and se in ('SE_ANTAGONIST_DUEL', 'SE_FACTION_CHESS'):
            score += 15 if (hits > 0 or not blob.strip()) else 5
        elif pack_id == 'SIT_RELATIONSHIP_SHIFT' and (se == 'SE_RELATIONSHIP_PULL' or pid in ('P7', 'P8')):
            score += 15 if (hits > 0 or not blob.strip()) else 5
        elif pack_id == 'SIT_ACTION_COST' and se == 'SE_ANTAGONIST_DUEL' and hits > 0:
            score += 8

        # Anti-bleed guards: never pull specialized situational packs unless the chapter text truly triggers them
        if pack_id in (
            'SIT_SOLITARY_AFTERMATH',
            'SIT_UNFAMILIAR_MISMATCH',
            'SIT_SUPPORTING_COLLISION',
            'SIT_STORY_NPC_INQUIRY',
            'SIT_LENS_DECISION_TURN',
        ) and hits == 0:
            score = 0

        if score >= 10:
            scored.append((score, pack_id, pack))

    scored.sort(key=lambda item: (-item[0], item[1]))
    # Keep at most `max_packs` (always ensure high signal-to-noise without prompt bloat).
    # For Ch 1-2 of SE_LIFE_ENTRY, if both solitary aftermath and unfamiliar mismatch fire,
    # also retain SIT_OPENING_DIRECTION so the opening chapter never loses its story-direction anchor.
    limit = max(1, int(max_packs))
    selected: list[dict[str, Any]] = []
    for _, _, pack in scored:
        selected.append(pack)
        if len(selected) >= limit:
            break
    if (
        1 <= int(chapter_index or 1) <= 2
        and se == 'SE_LIFE_ENTRY'
        and not any(p.get('id') == 'SIT_OPENING_DIRECTION' for p in selected)
    ):
        for _, pid_item, pack in scored:
            if pid_item == 'SIT_OPENING_DIRECTION':
                selected.append(pack)
                break
    return selected


_WRITER_LIVE_HINTS: dict[str, str] = {
    'SIT_SOLITARY_AFTERMATH': '独处与分离：站在主角自己视角贴着实物与卡点主动思考、算账钻研高价值路径，埋下后续内心伏笔，免旁白总结。',
    'SIT_UNFAMILIAR_MISMATCH': '遇反常：先落在一个异样细节上，拿人物旧经验比对出落差，免贴抽象标签词。',
    'SIT_OPENING_DIRECTION': '开篇落点：借眼前具体的人、规矩或异样缺口露出走向，免旁白预告。',
    'SIT_TENSE_CONFRONTATION': '交锋对峙：短句过招直指要害，每句要么套话、要么压筹码、要么逼反应，话里有水平有内涵。',
    'SIT_MYSTERY_CLUE': '查案勘验：紧贴物证与时间差矛盾紧凑推进，跳过闲话抒情。',
    'SIT_ACTION_COST': '实战爆发：一两句直落最终做到了什么，立刻留气口给众人反应；敌退兽散由主角眼耳亲自发现。',
    'SIT_RELATIONSHIP_SHIFT': '关系拉扯：用称呼、距离和一次具体取舍显出亲疏变化。',
    'SIT_SUPPORTING_COLLISION': '配角撞入：主角手头有正事；配角携实事结果带态度旧事撞入，定后续去向即离场。',
    'SIT_STORY_NPC_INQUIRY': 'NPC四步询问：主角见异生好奇→问提前铺垫或寻到之人→NPC凭认知判主角身份→结合亲历直答。',
    'SIT_LENS_DECISION_TURN': '权衡与转折承接：动身前想清眼前筹码；遇关键转折立刻落到人物的实质回应与后续动向上。',
}


def format_writer_live_hint(
    *,
    context_text: str = '',
    stage_engine_id: str = '',
    paradigm_id: str = '',
    chapter_index: int = 1,
    max_packs: int = 2,
) -> str:
    """Ultra-lean, jargon-free live-scene cue for Step 5 drafting (ZERO rule IDs,
    ZERO network theory names, ZERO storyteller narration advice)."""
    sit_packs = select_situational_craft(
        context_text=context_text,
        stage_engine_id=stage_engine_id,
        paradigm_id=paradigm_id,
        chapter_index=chapter_index,
        max_packs=max_packs,
    )
    if not sit_packs:
        return ''
    lines = [
        '【本场写作手法提醒】',
        '- 行文干净顺口：点出地点直接落进眼前活戏，日常动作放心用“走、看、说、拿、放”等平实常用动词，一句说清一件事；人物按脾气与亲疏自然开口，话赶话时连续对白推进。',
    ]
    for sp in sit_packs:
        sid = str(sp.get('id') or '')
        hint = _WRITER_LIVE_HINTS.get(sid)
        if hint:
            lines.append(f'- {hint}')
    return '\n'.join(lines)


def format_runtime_craft_for_step(
    step_id: str,
    *,
    context_text: str = '',
    stage_engine_id: str = '',
    paradigm_id: str = '',
    chapter_index: int = 1,
    include_situational: bool = True,
    max_situational: int = 2,
) -> str:
    """Format the clean, non-restrictive runtime craft block for any step (`step1`..`step6`)."""
    st_raw = str(step_id or '').strip().lower()
    alias_map = {
        'book_outline': 'step1', '1a': 'step1', '1b': 'step1', 'step1': 'step1',
        'story_cards': 'step2', '2a': 'step2', '2b': 'step2', '2c': 'step2', 'step2': 'step2',
        'volume_outline': 'step3', '3a': 'step3', '3b': 'step3', '3c': 'step3', 'step3': 'step3',
        'chapter_card': 'step4', '4a': 'step4', '4b': 'step4', 'step4': 'step4',
        'draft_chapter': 'step5', '5b': 'step5', 'step5': 'step5',
        'review_and_update': 'step6', 'review': 'step6', 'step6': 'step6',
    }
    norm = alias_map.get(st_raw, 'step5')
    pack = STEP_RUNTIME_PHYSICS.get(norm)
    if not pack:
        return ''

    # Substep-scoped slicing so 2A/2B/2C and 3A/3B/3C never pollute each other with wrong-step rules.
    principles = list(pack['principles'])
    title = pack['title']
    if st_raw == '1b':
        title = '运行层长篇梯度与代价'
        principles = [principles[0], principles[2]] if len(principles) >= 3 else principles
    elif st_raw == '2a':
        title = '运行层活世界与势力暗流'
        principles = [principles[2]] if len(principles) >= 3 else principles
    elif st_raw == '2b':
        title = '运行层人物旧经验底本与笔墨分层'
        principles = [principles[0]] if principles else principles
    elif st_raw == '2c':
        title = '运行层阵营关系滤镜与活势力演变'
        principles = principles[1:] if len(principles) >= 2 else principles
    elif st_raw == '3a':
        title = '卷纲中的主角经历、多元冲突母题与同时发生的事'
        principles = [principles[0], principles[2]] if len(principles) >= 3 else principles
    elif st_raw == '3b':
        title = '分章推进中的多元冲突、自然群像与开篇起势'
        principles = [principles[0], principles[1], principles[3]] if len(principles) >= 4 else principles
    elif st_raw == '3c':
        title = '滚动续章中的场外结果交汇'
        principles = [principles[2]] if len(principles) >= 3 else principles

    lines: list[str] = [f"【{title}】"]
    for p in principles:
        lines.append(f'- {p}')

    if norm == 'step4':
        lines.append('【空间、行动与视角感知咬合原理】')
        for net in THREE_NETWORKS_CAMERA_BINDING.values():
            lines.append(f"- {net['title']}：{net['directive']}")

    if include_situational and norm in ('step4', 'step5'):
        sit_packs = select_situational_craft(
            context_text=context_text,
            stage_engine_id=stage_engine_id,
            paradigm_id=paradigm_id,
            chapter_index=chapter_index,
            max_packs=max_situational,
        )
        for sp in sit_packs:
            lines.append(sp['guidance'])

    return '\n'.join(lines).strip()


# ══════════════════════════════════════════════════════════════════════════════
# 6. BUILT-IN PURITY AUDIT (GUARDS AGAINST DIRTY TRANSLATIONS RE-ENTERING)
# ══════════════════════════════════════════════════════════════════════════════

_DIRTY_TEMPLATE_RE = re.compile(
    r'(?:在(?:设计|写作)阶段(?:规划|按).{1,25}(?:应用方式和位置|规则逐条执行)'
    r'|对朋友：自然运用|如不合格，重新审视|场景：执行“'
    r'|经\s*\S+\s*关系连接|从静态绑定推导'
    r'|信号_手部_|(?:写|写出|表现|描写)(?:出)?(?:主角)?(?:错愕|震惊|大吃一惊|悲痛万分))'
)
_RAW_CODE_RE = re.compile(r'\b(?:B\d+\.\d+|M\d+\.\d+|C\d{5})\b')


def audit_runtime_craft_purity() -> dict[str, Any]:
    """Verify zero circular templates, zero graph triples, zero raw micro-action codes,
    zero colon stubs, zero adjective-labeling directives, and all 12 anchor dimensions."""
    violations: list[str] = []

    def _scan(label: str, text: str) -> None:
        t = str(text or '').strip()
        if not t:
            violations.append(f'{label}: empty text')
            return
        if len(t) <= 30 and t.endswith(('：', ':')):
            violations.append(f'{label}: colon stub ({t})')
        if m := _DIRTY_TEMPLATE_RE.search(t):
            violations.append(f'{label}: dirty template/label ({m.group(0)})')
        if m := _RAW_CODE_RE.search(t):
            violations.append(f'{label}: raw atomic code ({m.group(0)})')

    for dim, info in ANCHOR_12_DIMENSIONS.items():
        _scan(f'anchor:{dim}', info.get('role', ''))
    for k, info in CLEAN_ZK_DIRECTIVES.items():
        _scan(f'zk:{k}', info.get('rule', ''))
    for st, pack in STEP_RUNTIME_PHYSICS.items():
        for idx, p in enumerate(pack.get('principles') or ()):
            _scan(f'physics:{st}[{idx}]', p)
    for sid, sp in SITUATIONAL_CRAFT_PACKS.items():
        _scan(f'situational:{sid}', sp.get('guidance', ''))
    for sid, hint in _WRITER_LIVE_HINTS.items():
        _scan(f'writer_hint:{sid}', hint)
    for nid, net in THREE_NETWORKS_CAMERA_BINDING.items():
        _scan(f'three_net:{nid}', net.get('directive', ''))
    for cid, cam in SIX_CAMERA_MODES.items():
        _scan(f'camera_mode:{cid}', cam.get('how', ''))

    expected_12 = {'M', 'S', 'P', 'B', 'E', 'C', 'T', 'D', 'A', 'L', 'ID', 'U'}
    missing_dims = sorted(expected_12 - set(ANCHOR_12_DIMENSIONS.keys()))
    if missing_dims:
        violations.append(f'missing_anchor_dims: {missing_dims}')
    if len(SIX_CAMERA_MODES) != 6:
        violations.append(f'expected_6_camera_modes_got:{len(SIX_CAMERA_MODES)}')

    return {
        'passed': not violations,
        'anchor_dimension_count': len(ANCHOR_12_DIMENSIONS),
        'zk_directive_count': len(CLEAN_ZK_DIRECTIVES),
        'situational_pack_count': len(SITUATIONAL_CRAFT_PACKS),
        'writer_hint_count': len(_WRITER_LIVE_HINTS),
        'camera_mode_count': len(SIX_CAMERA_MODES),
        'violations': violations,
    }
