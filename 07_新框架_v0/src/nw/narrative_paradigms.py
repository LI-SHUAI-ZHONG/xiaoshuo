"""Classified Multi-Genre Narrative Craft & Step 0–6 Routing Engine (v5).

Four-dimensional orthogonal routing hub aligned 100% with `nw.studio.combo_taxonomy`:
  1. Narrative Paradigm (`P1`–`P8`) + Overlay Plugins (`PLUGIN_SYSTEM`, `PLUGIN_CLAN`, `PLUGIN_INFO_GAP`)
     — strictly respects male/female channel isolation and selects the right opening engine,
       protagonist maturity start, exposition style, dialogue ratio, and narrative voice.
  2. Length-Linked Pacing Tier (`target_words` / `length_mode`) — integrates with `length_settings`
     & `plot_pacing_specs`.
  3. Stage Engine (`SE_LIFE_ENTRY`, `SE_GROWTH_EXPLORE`, `SE_ANTAGONIST_DUEL`, `SE_MYSTERY_CASE`,
     `SE_RELATIONSHIP_PULL`, `SE_FACTION_CHESS`) — gates `antagonist_sim` / `arc_blueprint` so
     everyday entry, training, and exploration stages are NEVER forced into short-drama ambush plots.
  4. Eight Executable Narrative Craft Modules (`M1`–`M8`) — explicitly designs time compression,
     scene bridging, natural turning points, fluent world exposition, emotional breathing, living
     ensemble casts, multi-thread convergence, and suspense/anti-spoiler gradients at Steps 3–5.
"""
from __future__ import annotations

import re
from typing import Any


# ══════════════════════════════════════════════════════════════════════════════
# 1. EIGHT EXECUTABLE NARRATIVE CRAFT MODULES (`M1`–`M8`)
# ══════════════════════════════════════════════════════════════════════════════

CRAFT_MODULES: dict[str, dict[str, Any]] = {
    'M1': {
        'id': 'M1',
        'name': '时间伸缩与带过工艺',
        'material_keys': ('113.2_', '113.4_', '113.6_', '113.7_'),
        'db_dimensions': ('transition_craft', 'diction_cadence'),
        'summary': (
            '【五档叙事速度自由组合】省略（跳切跨日/月/年）、概要（1–2段概括赶路/积累）、实时场景（关键见面/交锋等时演）、'
            '减速延展（决胜或冲击瞬间放大感官）、心理停顿（活人利弊盘算与情绪流）。避开整章同速慢放！'
        ),
        'techniques': (
            '① 拿手上的活跨过时距：前段尾交代下一时段的小活与牵挂之人→直接跳过过程→下段第一拍亮出成果，第二拍让新来的人或消息改写轨道；',
            '② 习惯动作压缩法：用等待期的日常习惯一句滑过数日（如“就这样一连过了两天，第三天晚饭后……”）；',
            '③ 同类复演跳切法：首次试错/试验/考核详写，同类重复过程概要压缩，直到条件/参与者/风险改变再切回实时场景；',
            '④ 跨年/跨月锚点切入：大跨度省略后先写外貌/身手/日常新变化，再自然带出这期间攒下的筹码与新瓶颈；',
            '⑤ 刻度倒计时切分：高危/查案/决战按时辰或期限节点跳切，裁掉一切无增量等待空档。',
        ),
    },
    'M2': {
        'id': 'M2',
        'name': '场景带过与镜头切换工艺',
        'material_keys': ('115.1_', '115.4_', '122.26_', '120.15_', '120.18_'),
        'db_dimensions': ('transition_craft', 'spatial_camera'),
        'summary': (
            '【势能不断线的无痕切场】不一步步写开关门、踩泥路或排队废片；前场尾声势能自然承接到后场第一拍。'
        ),
        'techniques': (
            '① 借本地小人物视角一眼定场：进入新城镇/新势力时，可短暂借门丁、掌柜或旁观者之眼三五句立住新地界风貌与格局，直接省掉漫长赶路；',
            '② 物件/声响势能桥接：上一场的马蹄声、旗帜、信物或未完话头直接接进下一场开篇第一句；',
            '③ 结果落点直切：一句“半个时辰后马车停在山门石阶下”直接落地最有戏的那一刻；',
            '④ 空间分层对照切入：进车厢、酒楼、宗门大院时先用衣着站位自然画出阶层分层；',
            '⑤ 广视角多机位反应切镜（公开高光场专用）：核心动作落地后切上位者→围观标尺→对手暗动→回主角主场。',
        ),
    },
    'M3': {
        'id': 'M3',
        'name': '文字与剧情自然转折工艺',
        'material_keys': ('122.12_', '122.13_', '122.14_', '122.15_', '122.16_'),
        'db_dimensions': ('plot_turn_design', 'opening_hook'),
        'summary': (
            '【拒绝“突然破窗黑衣人”的机械懒转折】转折需要从人物当下的生活小目标、情绪落差、凭证规则或信息错位里自然长出来。'
        ),
        'techniques': (
            '① 情绪落差撞出意外触发：轻快前行→被外界刺激勾出眼馋/委屈/分心→走神间撞上关键物件或变故；',
            '② 小目标撞上大轨道：主角按原本朴素打算过日子/办事→熟人或机缘顺势带来超出其眼界的新大门；',
            '③ 凭证/硬规则改写场势：少耍嘴皮，靠可验证的实绩、凭证或规矩漏洞当场扭转局面；',
            '④ 旁听/信息错位拐弯：无意听见旁人拌嘴或瞥见反常细节，悄悄改写下一步抉择；',
            '⑤ 内部执念主动破局：不靠强敌上门，全凭主角的好奇、求生欲、盘算或责任感主动探路；',
            '⑥ 累积效应质变转折：多次不起眼的小积累/小人情叠至临界点突然撬动局势。',
        ),
    },
    'M4': {
        'id': 'M4',
        'name': '世界观与规则现场显露工艺',
        'material_keys': ('120.13_', '121.11_', '121.12_', '127.13_'),
        'db_dimensions': ('spatial_camera', 'verbal_duel'),
        'summary': (
            '【制度到生效时再讲清（段落25法#8）】不单开段落当说书人背门派历史或世界观百科；世界秩序只在当场卡住人物、改写代价或交易时通过现场显出来。'
        ),
        'techniques': (
            '① 规则/交易/考核门槛当场撞出秩序：把银钱、验牌、名额、礼法与势力压迫融进具体办事摩擦与经办人举动里；',
            '② 人物带着各自利益与顾虑的对话透出潜规则：只说当下有关的一两句实在话，不借角色口长篇科普；',
            '③ 现场可见物件/陈设/人流反差自带说明：用门前排场、旧伤、印牌、封条直接让读者看懂世道，不靠旁白总结；',
            '④ 碎片物证与多方口述互证（悬疑/权谋专用）：保留各方偏差与盲点，让读者在现场同步撞上矛盾。',
        ),
    },
    'M5': {
        'id': 'M5',
        'name': '情绪蓄放与真实心理流工艺',
        'material_keys': ('板块61', '板块62', '119.5_', '119.7_'),
        'db_dimensions': ('inner_monologue_shift', 'expectation_emotion'),
        'summary': (
            '【情绪不只靠嘴说、更靠静默余波与认知落差自然生长】拒绝贴“错愕/悲伤”抽象形容词；借日常触发、旧经验碰撞与无人打扰的内隐想法让心情沉淀成后续选择的暗根。'
        ),
        'techniques': (
            '① 内隐想法与独处余波：人前应承忍住的情绪，在分离后、独处夜宿或人散静下来时借旧物或声响自然浮出，沉淀为后续伏笔；',
            '② 旧经验落差反应链：遇超出过往见识的新事物或反常举动时，写具体感官抓异样→拿旧常识一比对不上号→短暂卡顿与事后回味；',
            '③ 四拍呼吸波浪：常态温度 → 蓄压/触动 → 释放或转念 → 静默缓冲消化。',
        ),
    },
    'M6': {
        'id': 'M6',
        'name': '群像群戏与活人立体度工艺',
        'material_keys': ('1.1_', '1.2_', '121.3_', '121.13_', '5.6_', '板块150'),
        'db_dimensions': ('living_cast', 'verbal_duel'),
        'summary': (
            '【按年纪阅历写活人、按阶层利益写群像】主角老辣是在经历里长出来的，不默认开局满级面瘫特工。'
        ),
        'techniques': (
            '① 集体场景分层群像：车厢/酒楼/外门/朝堂按出身排场自然分出 2–3 层代表人物，一眼立出社会生态；',
            '② 严守年龄与阅历认知上限：少年就该有少年的腼腆、似懂非懂与试探，老江湖才显世故克制；',
            '③ 配角自有对角戏与私心账本：配角间彼此有议论、忌惮与利益往来，对手有体面顾忌与止损边界。',
        ),
    },
    'M7': {
        'id': 'M7',
        'name': '多线交汇与离线暗线工艺',
        'material_keys': ('41.6_', '122.5_', '121.10_', '120.10_', '120.11_'),
        'db_dimensions': ('faction_foreshadow', 'plot_turn_design'),
        'summary': (
            '【活世界多线自然撞车】主角不在场时配角与势力也在各自推进，靠书信传闻、公开盛会或规则变动自然交汇。'
        ),
        'techniques': (
            '① 维护 2–3 条离场独立暗线并定期推进；',
            '② 三种自然交汇接口：消息急报传入 / 同赴大比集市朝会撞车 / 一方行动改变资源与准入门槛波及主角。',
        ),
    },
    'M8': {
        'id': 'M8',
        'name': '悬念埋放、开篇方向与防剧透工艺',
        'material_keys': ('116.2_', '116.6_', '116.8_', '120.12_', '122.25_'),
        'db_dimensions': ('opening_hook', 'payoff_chain', 'faction_foreshadow'),
        'summary': (
            '【分清“故事方向/缺口”与“后期机密谜底”】开篇即让读者看清故事走向与眼前隐约不对劲的缺口，仅锁死未到章号的底层机密。'
        ),
        'techniques': (
            '① 开篇方向与三类自然章尾钩：轻章落生活盼头或命运远望，过渡/查案章落信息半掩钩，重章落抉择或危机硬钩；',
            '② 秘密解锁台账只锁未到章号的底层谜底词，不捂死本该在开篇建立的类型承诺、世界常识与眼前反常感。',
        ),
    },
    'M9': {
        'id': 'M9',
        'name': '角色分级与动静镜头实操工艺',
        'material_keys': ('板块60', '板块50', '119.7_', '113.2_'),
        'db_dimensions': ('spatial_camera', 'living_cast', 'diction_cadence'),
        'summary': (
            '【人物分量与视角感知分流：写清何时展开、展开谁、怎么一笔落纸、何时转走】'
            '按人物分量决定内心笔墨的多少，按静物与活人决定写结果还是写过程，按流派与戏型换配方，避免千书千章一面。'
        ),
        'techniques': (
            '① 主角视角宏观扫描（情报驱动出场描写）：前文已有铺垫且主角需获取当场关键局势信息或辨识关键人物时触发——顺着主动扫视或感知，一两笔带出对方抓眼风姿特征与场内反差站位（不写静态外貌简历），再顺视线转向他方反应拿走局势情报；',
            '② 人物内心笔墨分层与交手戏视角边界：主角的所见所想可以完整展开；与主角有前因后果的核心人物（爱人、宿敌、关键师长）只在非交手的关键处偶尔透出一点心念或表里反差；功能配角凭当面言行立住，被点到名起身就接上言行；群像路人只作为场上的动静与声浪。交手戏的视角跟着“谁在场、谁在看”走：主角亲自对阵时始终从主角这一侧感知，不中途钻进对手心里；主角暗中旁观他人交手时，跟着主角的观察位置与对方外显的招式，凭主角自己的眼力识破门道；主角不在场的远方交手，守住单一主导视角或客观动态，不在过招中途两边心思来回跳；',
            '③ 场面远近与静物动态的自然组合：一章或一场内按剧情需要自由组合远近——大场面与多人场面先立整体活气，人物移步时视线跟着走，关键物件与异常细节拉近写实，爆发结果干净落定后转回周围人物的反应；',
            '④ 公开群像详略变速与现在发生时：多人竞争或公开场面按需详略变速（无关旁人简要带过，关键节点放缓写实转折，结果落定后留出众人反应空间）；实时事件用现在发生时、准确动词与常用汉字，不插无关背景科普。',
        ),
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 2. SIX ON-DEMAND STAGE ENGINES (`SE_LIFE_ENTRY` .. `SE_FACTION_CHESS`)
# ══════════════════════════════════════════════════════════════════════════════

STAGE_ENGINES: dict[str, dict[str, Any]] = {
    'SE_LIFE_ENTRY': {
        'id': 'SE_LIFE_ENTRY',
        'label': '凡俗生活与命运入局引擎',
        'enable_antagonist_sim': False,
        'enable_arc_blueprint': False,
        'craft_modules': ('M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M8'),
        'step4b_directive': (
            '【当前阶段引擎：SE_LIFE_ENTRY（凡俗生活与命运入局）】\n'
            '- 重心在把主角真实处境、贴身盼头、新旧世界碰撞与命运转折演成“正在发生的活现场”（不强塞黑衣人破窗或首章神宝）。\n'
            '- 避开把关键人物商议、盘问或交锋压成“说书人旁白总结”（如“原来…只是照某人说…”）；避开单开段落科普门派百年历史或硬塞与主线无关的过场路人、吃喝闲话。\n'
            '- 所有世道规矩与反常缺口都通过眼前具体人、具体物件与当场对话/动作显出来；离别或独处时的心境需要贴着当下所见所触自然流露，不站在旁边解说。'
        ),
        'gate_criteria': (
            '1. 关键戏份是否真正落成“正在发生的活现场”（有动作、有带潜台词的对白、有具体阻力和反应），而非说书人式的旁白概括与背景百科直述？',
            '2. 是否砍净了无关过场角色、吃喝流水账与无推进客套，每场每人每句都直接服务于当前选择、人情或悬念缺口（段落25法#25）？',
            '3. 主角遇反常/新世面是否立足其真实年纪与旧经验产生具体落差（非理所应当、不贴死形容词），情绪是否既有现场张力又有无人打扰时的自然沉淀？',
            '4. 是否严守上章《世界游标》、不抢演下章戏、且仅锁死后期机密禁词而不捂死开篇方向与迫切悬念？',
        ),
    },
    'SE_GROWTH_EXPLORE': {
        'id': 'SE_GROWTH_EXPLORE',
        'label': '潜修摸索与历练积累引擎',
        'enable_antagonist_sim': False,
        'enable_arc_blueprint': False,
        'craft_modules': ('M1', 'M3', 'M5', 'M8'),
        'step4b_directive': (
            '【当前阶段引擎：SE_GROWTH_EXPLORE（潜修摸索与历练积累）】\n'
            '- 本阶段不强塞核心反派打架，重点写主角在真实环境中的学艺、试错、偶得奇物/摸索规律、长途风霜、人情往来与暗中积累。\n'
            '- 善用「同类复演跳切法」「跨月/跨年锚点省略」「情绪落差撞出自然触发」「日常微型推进器」，做到详略得当、不水字数也不赶场。'
        ),
        'gate_criteria': (
            '1. 本章是否在五档叙事速度上有清晰详略（重复劳作/赶路是否果断省略或概要带过，把笔墨留给真正有变化的试错/发现/人情碰撞）？',
            '2. 转折或发现是否从人物当下情绪/生活里自然长出（非硬巧合），成长与收获是否实在可信？',
            '3. 主角心理流与同伴互动是否有活人温度，不显得干瘪流水账？',
            '4. 是否严格承接上章《世界游标》、不抢演下章戏、零未解锁底层禁词泄底？',
        ),
    },
    'SE_ANTAGONIST_DUEL': {
        'id': 'SE_ANTAGONIST_DUEL',
        'label': '核心对手暗战与摊牌引擎',
        'enable_antagonist_sim': True,
        'enable_arc_blueprint': True,
        'craft_modules': ('M3', 'M5', 'M6', 'M2', 'M8', 'M9'),
        'step4b_directive': (
            '【当前阶段引擎：SE_ANTAGONIST_DUEL（核心对手暗战与摊牌）】\n'
            '- 本阶段进入明确对手博弈或蓄力已久的摊牌！须承接对手的独立私欲、真本事与体面顾忌，不降智送人头。\n'
            '- 善用「风险前置与波浪蓄放」「凭证/筹码反制」「三类交手镜头与结果直落」，打完后由主角眼耳确认现场、利落结算战果与代价（零风险善后家务不演）。'
        ),
        'gate_criteria': (
            '1. 对手是否智商在线、有独立利益账本与真实后手，而非蠢笨纸片人？',
            '2. 主角破局是否立足前文真实攒下的筹码、眼力与代价（不靠机械降神也不 OOC 跳脱）？',
            '3. 交锋过程是否详略利落（一两句直落爆发硬结果、不拆三句慢放、不堆木偶微动作），战果与余波是否落袋？',
            '4. 是否严格承接上章《世界游标》、不抢演下章戏、零未解锁底层禁词泄底？',
        ),
    },
    'SE_MYSTERY_CASE': {
        'id': 'SE_MYSTERY_CASE',
        'label': '抽丝剥茧与查案解谜引擎',
        'enable_antagonist_sim': True,
        'enable_arc_blueprint': False,
        'craft_modules': ('M1', 'M2', 'M3', 'M4', 'M8'),
        'step4b_directive': (
            '【当前阶段引擎：SE_MYSTERY_CASE（抽丝剥茧与查案解谜）】\n'
            '- 本阶段以公平推理与信息梯度为核心：时间按具体刻度紧凑推进，转场靠物证、异常线索或证人牵引。\n'
            '- 善用「碎片物证与多方口述偏差互证」「先兑现结果再延迟一个答案」，避开角色提前说破锁死底牌。'
        ),
        'gate_criteria': (
            '1. 线索投放是否公平可推理，是否通过具体物证与口述偏差推进而非主角拍脑袋猜中？',
            '2. 信息梯度与秘密解锁禁词是否严格守住，无提前泄底？',
            '3. 场景切转与时间刻度是否紧凑清晰，章尾留出明确可追查的疑问或反常？',
            '4. 人物是否严守各自知情盲区，不发生视角越界？',
        ),
    },
    'SE_RELATIONSHIP_PULL': {
        'id': 'SE_RELATIONSHIP_PULL',
        'label': '关系试探与情感拉扯引擎',
        'enable_antagonist_sim': False,
        'enable_arc_blueprint': False,
        'craft_modules': ('M3', 'M5', 'M6', 'M8'),
        'step4b_directive': (
            '【当前阶段引擎：SE_RELATIONSHIP_PULL（关系试探与情感拉扯）】\n'
            '- 本阶段核心驱动力是双方关系条件、信任光谱、称呼分寸与真实代价选择。\n'
            '- 善用「低代价试探→加价复测」「礼数疏密与言外之意」「情绪余韵停顿」，双方皆须保持独立主体性与防线，不油腻降智。'
        ),
        'gate_criteria': (
            '1. 双方是否各有独立目标、防线与可拒绝事项，互动有来有往不工具化？',
            '2. 本章关系状态（信任/距离/称呼/认知）是否通过具体选择产生真实细腻位移？',
            '3. 情绪呼吸是否克制自然，无油腻霸总套话或机械微动作堆砌？',
            '4. 是否严格承接上章《世界游标》、不抢演下章戏、零禁词泄底？',
        ),
    },
    'SE_FACTION_CHESS': {
        'id': 'SE_FACTION_CHESS',
        'label': '多方博弈与大比群戏引擎',
        'enable_antagonist_sim': True,
        'enable_arc_blueprint': True,
        'craft_modules': ('M1', 'M2', 'M4', 'M6', 'M7', 'M9'),
        'step4b_directive': (
            '【当前阶段引擎：SE_FACTION_CHESS（多方博弈与大比群戏）】\n'
            '- 本阶段涉及多方势力掣肘、宗族/宗门大比、秘境副本或朝堂群戏，打开开阔舞台格局，用全景立起百人热闹活气。\n'
            '- 善用「他人快过+配角先行表现立标尺→主角出场放缓成转折一鸣惊人」「移镜头跟拍」「一句宏观视角立人」，不写成两三个人干站排队。'
        ),
        'gate_criteria': (
            '1. 多方势力是否形成真实利益掣肘与群像立体感，而非轮流送人头？',
            '2. 视角切换与多线汇流是否有清晰时空锚点与信息补偿，不乱不跳戏？',
            '3. 副本/大比/朝局规则门槛是否清楚落地，结果是否引发实质格局重评？',
            '4. 是否严格承接上章《世界游标》、不抢演下章戏、零禁词泄底？',
        ),
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 3. EIGHT NARRATIVE PARADIGM PACKS (`P1`–`P8`) + OVERLAY PLUGINS
# ══════════════════════════════════════════════════════════════════════════════

PARADIGMS: dict[str, dict[str, Any]] = {
    'P1': {
        'id': 'P1',
        'name': '男频·古典凡人 / 编年历练流',
        'channel': 'male',
        'pacing_speed': 'layered_build',
        'payoff_ratio_default': 'balanced_arc',
        'default_stage_engine_ch1': 'SE_LIFE_ENTRY',
        'opening_engine': '生活锚点入局型（从凡俗出身、朴素奔头与眼下实在处境起笔，奇物与核心冲突按本书篇幅与所选平台节奏顺势撞见）',
        'time_compression_style': '高频使用拿手上的活跨时距、习惯压缩、同类复演跳切与跨月/跨年省略，敢于让一次拜师/远行/苦修从容跨多章乃至数年',
        'exposition_style': '制度与世道只在当场生效、卡住人或产生利益摩擦时，通过现场物件、经办人举动与对话自然显露（不单开段落当说书人背百科）',
        'protagonist_maturity_start': '从带着真实年纪局限、会眼馋难过和似懂非懂的普通人起步，稳重老辣在经历与吃亏里一步步长成',
        'dialogue_ratio_hint': '随戏型自然呼吸（有人商议、试探或办正事时直接演活现场对话，独处静思时自然收低；不把活人商议压成说书人转述，也不水无用客套寒暄）',
        'core_craft_modules': ('M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M8'),
        'ledger_slots': ['修为境界与肉身/伤势状态', '功法武技与核心奇物余量', '随身稀缺资源/银钱/丹药', '当前地域位置、同行关系与时间节点'],
        'step1_slot': (
            '【流派范式 P1 · 古典凡人 / 编年历练流】\n'
            '- 从主角真实的凡俗处境、贴身盼头与命运转折切入，在开篇 1–3 章通过具体事件与异常缺口让读者看清故事走向（仅锁死中后期机密谜底）。\n'
            '- 核心奇物与机缘按本书总字数与所选平台节奏顺理成章撞见，立在人物眼下的实在处境之上。\n'
            '- 主角从带着真实年纪与旧经验局限的普通人起步，沉稳与狠绝在风霜里一步步长成；分卷按“凡俗江湖→地方门派/散修坊市→大宗深水→广域历练”从容递进。'
        ),
        'step2_slot': (
            '【P1 建卡导向】世界卡写实门派门槛、规矩代价、银钱物价与势力摩擦（供设计层在规则当场生效时调用，不塞进正文背百科）；'
            '人物卡写实年纪、生活营生与「旧世界经验边界（至今见过什么/没见过什么）」，让后续见识大派与人心冷暖自然产生真切落差。'
        ),
        'step3_slot': (
            '【P1 卷纲与详纲导向】主角从原有生活走到新地方时，写清他如何谋生、求学或结识他人。历练中遇到的冲突随他的行程展开。'
        ),
        'step5_voice_slot': (
            '【P1 写作手法 · 平实鲜活现场流】\n'
            '- 落笔直接进入主角此刻正在做的事与眼前活场面，景和物顺着人物动作、触碰或目光自然带出。\n'
            '- 规矩只在当场卡人时通过言行与物件显露；人物带着各自立场、亲疏与旧事开口，遇反常事拿旧经验比对出落差，独处时贴着手边实物与当下念头自然写出心事，保持舒展耐读的行文呼吸。'
        ),
        'step6_review_slot': (
            '【P1 同源审稿尺】\n'
            '- **主查四害**：①说书人式旁白概括代替现场演出（“原来…/只是照…/他压根想不到…”）；②脱离现场的大段世界观/势力历史百科；③无关过场路人、吃喝流水账与无效客套；④人物遇反常事理所应当或只贴死形容词。\n'
            '- **保护**：贴身具体的现场感官、带信息与情绪拉扯的干净对白，以及独处时紧贴眼见物件与当下处境生长出来的真实心潮。'
        ),
    },
    'P2': {
        'id': 'P2',
        'name': '男频·强冲突升级 / 东方玄幻流',
        'channel': 'male',
        'pacing_speed': 'steady_wave',
        'payoff_ratio_default': 'balanced_arc',
        'default_stage_engine_ch1': 'SE_ANTAGONIST_DUEL',
        'opening_engine': '门槛压迫直入型（第 1–3 章即亮明实力/阶层压迫门槛与可改命筹码，直给破局期待）',
        'time_compression_style': '首例详写 + 同类复演大胆跳切；大比/冲突/破境集中放慢写透，日常赶路与重复修炼果断压缩',
        'exposition_style': '通过考核门槛、资源定价与广视角旁观者举例立标尺自然呈现世界观',
        'protagonist_maturity_start': '起点即具鲜明骨气、韧劲与锋芒，遇压迫不屈不憋屈，破局爽感明快酣畅',
        'dialogue_ratio_hint': '随戏型自然呼吸（蓄压潜行与动作爆发时凝练收紧，当面交锋、议事或立威时放开写清锋芒与气势）',
        'core_craft_modules': ('M1', 'M2', 'M3', 'M5', 'M6', 'M8', 'M9'),
        'ledger_slots': ['境界实力与功法武技进度', '核心底牌/奇物/血脉状态', '稀缺灵材/丹药/家族资源', '近期考核/大比/仇家死线'],
        'step1_slot': (
            '【流派范式 P2 · 强冲突升级 / 东方玄幻流】\n'
            '- 开篇 1–3 章内打开开阔家族/势力舞台，正面亮出实力/阶层门槛与清晰可见的主角底牌或破局契机，兼顾主角个人修炼生活与公开高光亮点。\n'
            '- 分卷遵循“底牌摸索与资源筹备 → 首例立威 → 大比/秘境一鸣惊人 → 换更大地图舞台（完整保留核心底牌）”的明快递进阶梯。'
        ),
        'step2_slot': (
            '【P2 建卡导向】建立完整大世界多方势力棋盘、职业物理法则与宗族/宗门资源规则；关键人物立清个人生活、五维认知与有水平有气度的语言艺术，避免无缘无故硬设无脑反派。'
        ),
        'step3_slot': (
            '【P2 卷纲与详纲导向】主角的个人生活、练成的本领和外部竞争可以彼此影响。标出值得详写的变化，重复的修炼可以概括。'
        ),
        'step5_voice_slot': (
            '【P2 正文叙事声音 · 清朗开阔有骨力东方玄幻流】\n'
            '- 点地即入、人景合一，用清亮顺口实词与精准动词直推现场：独处时站在主角视角贴着实物与卡点自主思考，交锋爆发时一两句干脆直落最终做到了什么，立刻留出气口给全场议论与关键人物接话。\n'
            '- 关键人物说话有礼数、有水平、有潜台词，省去空泛夸张形容词、神色微笑播报与旁白替人解说。'
        ),
        'step6_review_slot': (
            '【P2 同源审稿尺】核验力量体系边界、资源代价平账、同类过程是否果断压缩不水字数，以及高光破局是否由主角凭真筹码挣得、爽感干脆不拖泥带水。'
        ),
    },
    'P3': {
        'id': 'P3',
        'name': '男频·都市快节拍 / 系统杠杆流',
        'channel': 'male',
        'pacing_speed': 'fast_punchy',
        'payoff_ratio_default': 'frequent_payoff',
        'default_stage_engine_ch1': 'SE_ANTAGONIST_DUEL',
        'opening_engine': '现实痛点 + 杠杆速验型（第 1–2 章快速立住现实困局/轻视压力并完成首笔规则验证与实利结算）',
        'time_compression_style': '节奏紧凑明快，低价值琐事与重复流程一笔带过，高频切换职场/商宴/鉴宝/赛场实景',
        'exposition_style': '只在开篇/换大地图起手一两句定格局坐标，实时事件中靠行业行话、金钱/规则结算清单与当场对比显出世道（不插嘴解释）',
        'protagonist_maturity_start': '接地气、反应快、懂现实人情世故，拿到杠杆后迅速转化为实利与阶层跃升',
        'dialogue_ratio_hint': '随戏型自然呼吸（现代白话明快锋利，有生活味与行业分寸；商谈对赌放开交锋，独处复盘自然收紧）',
        'core_craft_modules': ('M1', 'M3', 'M5', 'M8'),
        'ledger_slots': ['系统/杠杆余额与可兑换方向', '资产/现金流/核心道具', '社会身份与行业口碑', '当前赌局/对赌/期限死线'],
        'step1_slot': (
            '【流派范式 P3 · 都市快节拍 / 系统杠杆流】\n'
            '- 第 1–2 章快速落地切身现实痛点与核心杠杆（系统/神医/鉴宝/行业绝技），明码标出规则、可累计凭证与第一次实打实的结算回报。\n'
            '- 每轮循环须伴随明确取舍或稀缺约束，做到爽点密集但不悬浮崩坏。'
        ),
        'step2_slot': (
            '【P3 建卡导向】世界卡聚焦真实行业规则、资金门槛与社会圈层壁垒；人物卡写出鲜活现代职场的算计、体面与利益站队，忌悬浮霸总口嗨。'
        ),
        'step3_slot': (
            '【P3 卷纲与详纲导向】当收益改变主角的下一步选择时，交代实际得到什么、现在能用它做什么。同类过程可以带过。'
        ),
        'step5_voice_slot': (
            '【P3 正文叙事声音 · 利落接地气现代白话流】\n'
            '- 现代口语干净痛快、有真实都市烟火与行业细节，对话带节奏带锋芒；直奔冲突与实利结算，避开水字数、忌悬浮说教与木偶微动作。'
        ),
        'step6_review_slot': (
            '【P3 同源审稿尺】核验杠杆规则与资金/积分平账是否严密、现实痛点与打脸反转是否贴地气不悬浮、节奏是否紧实无拖沓琐事。'
        ),
    },
    'P4': {
        'id': 'P4',
        'name': '男频·历史权谋 / 争霸群像流',
        'channel': 'male',
        'pacing_speed': 'layered_build',
        'payoff_ratio_default': 'balanced_arc',
        'default_stage_engine_ch1': 'SE_FACTION_CHESS',
        'opening_engine': '局势入局 + 利益棋盘型（开篇立住时代压迫如税赋/边患/党争/科举，主角以实务手腕落第一子）',
        'time_compression_style': '善用跨月/跨季政务与行军概要压缩，搭配朝堂/边关/暗桩多线并行切镜',
        'exposition_style': '通过奏报、律例条文生效与朝堂礼法交锋自然显露秩序，不单开段落背史书',
        'protagonist_maturity_start': '有现实政治/实务眼光与代价意识，对手皆为有立场体面的能臣、阀阅或枭雄',
        'dialogue_ratio_hint': '随戏型自然呼吸（合乎时代礼制分寸，言辞沉稳藏锋；对账谈判、朝堂交锋可高密拉扯，行军政务与独处思虑宜凝练）',
        'core_craft_modules': ('M1', 'M2', 'M4', 'M6', 'M7', 'M8'),
        'ledger_slots': ['官职爵位与实权范围', '钱粮/兵马/后勤实数', '各方派系立场与暗桩动向', '朝局/战局期限死线'],
        'step1_slot': (
            '【流派范式 P4 · 历史权谋 / 争霸群像流】\n'
            '- 以真实时代矛盾（财政、兵制、党争、门阀、科举、外患）为骨架，主角靠实务筹码、制度借力与多方合纵连横步步破局，避开把古人写成蠢货。\n'
            '- 提前规划跨卷疆域与官阶/势力版图阶梯，留足多线并行与配角群像空间。'
        ),
        'step2_slot': (
            '【P4 建卡导向】世界卡写清官制、赋税、地理交通耗时与势力掣肘（配齐开篇定坐标锚点与世界自主事件）；人物卡写清每个官员/将领/幕僚的派系利益、身份专业认知、政绩诉求与体面底线。'
        ),
        'step3_slot': (
            '【P4 卷纲与详纲导向】人物在不同地方作出的决定可以在同一事件中交汇。跨度较长的筹备可以概括，局势改变时落回当事人。'
        ),
        'step5_voice_slot': (
            '【P4 正文叙事声音 · 清健沉稳史传古风流】\n'
            '- 用词清雅顺口、合乎时代礼制分寸，避开现代网络梗、生僻冷字与翻译腔；仅在开篇或跨大地图起手一两句定朝局地理坐标，实时对阵靠奏报、称谓微调与礼数疏密显高低，不在事件中途插嘴解释。'
        ),
        'step6_review_slot': (
            '【P4 同源审稿尺】核验官职/钱粮/兵马/行军时日严密自洽、古人立场与身份认知不降智、时代语体清雅顺口，保护开篇或换地图的精简定锚，查杀实时事件中途旁白科普。'
        ),
    },
    'P5': {
        'id': 'P5',
        'name': '悬疑探案 / 诡秘规则流',
        'channel': 'any',
        'pacing_speed': 'layered_build',
        'payoff_ratio_default': 'deep_foreshadow',
        'default_stage_engine_ch1': 'SE_MYSTERY_CASE',
        'opening_engine': '异常缺口悬疑型（开篇即抛一个具体违背常识的异常/死亡/规则怪谈，紧锁第一条实证线索）',
        'time_compression_style': '时间刻度紧密（以时辰/小时/日切分），转场由物证、勘验或问询对象直接咬合',
        'exposition_style': '碎片物证 + 多方口述偏差互证，严格按解锁梯度释放，不提前泄底',
        'protagonist_maturity_start': '冷静敏锐但严格受限于眼前可见线索，靠实证推理、试错与代价逼近真相',
        'dialogue_ratio_hint': '随戏型自然呼吸（问询推拉精准克制，每句皆有信息或误导；勘验现场与独处推理则留足感官观察空间）',
        'core_craft_modules': ('M1', 'M2', 'M3', 'M4', 'M8'),
        'ledger_slots': ['已核实物理证物清单', '口供矛盾与疑点台账', '嫌疑人动线与不在场证明', '规则忌讳与案发倒计时'],
        'step1_slot': (
            '【流派范式 P5 · 悬疑探案 / 诡秘规则流】\n'
            '- 开篇立即抛出一枚具体可感的异常缺口或诡异规则事件；书纲须严格分层设计“表层谜面 → 中层误导 → 底层真相”三层结构。\n'
            '- 所有核心反转需要在前面埋下公平可回溯的物理线索，避开天降凶手或强行机械降神破案。'
        ),
        'step2_slot': (
            '【P5 建卡导向】世界卡锁死诡异规则的触发/边界/代价与空间封锁结构；人物卡重点写清每个人的隐情、撒谎动机、知情盲区与不在场证明漏洞。'
        ),
        'step3_slot': (
            '【P5 卷纲与详纲导向】以谁到过现场、看到什么、据此改了哪个判断来安排查证。线索有取得条件，尚未揭晓的真相可记入 secret_unlock_ledger。'
        ),
        'step5_voice_slot': (
            '【P5 正文叙事声音 · 冷冽克制现场观测流】\n'
            '- 用准确冷静的光影、气味、空间细节与口供细微偏差制造毛骨悚然的张力；避开替读者大喊“他感到毛骨悚然”，避开提前剧透锁死真相，也避开无意义廉价惊吓。'
        ),
        'step6_review_slot': (
            '【P5 同源审稿尺】严查物理时间线、不在场证明、视角知情边界与 `secret_unlock_ledger` 禁词零泄底，确保每一步推理皆有前文硬证据支撑。'
        ),
    },
    'P6': {
        'id': 'P6',
        'name': '种田经营 / 生活建造流',
        'channel': 'any',
        'pacing_speed': 'steady_wave',
        'payoff_ratio_default': 'balanced_arc',
        'default_stage_engine_ch1': 'SE_LIFE_ENTRY',
        'opening_engine': '生计窘境 + 手艺起家型（从缺粮/欠债/荒地/破铺起笔，用第一件亲手做成的小货或小收成给足踏实愉悦）',
        'time_compression_style': '按节气、农时与月度自然伸缩：首轮研发/开荒详写，批量生产与平稳过冬优雅概要带过',
        'exposition_style': '市集物价、工艺步骤与邻里乡情自然融进生活实景',
        'protagonist_maturity_start': '踏实聪明、有烟火气和过日子的实在盘算，爽在“一砖一瓦把日子过红火”',
        'dialogue_ratio_hint': '随戏型自然呼吸（家常烟火鲜活热乎，讨价还价与邻里互助生动，不水无用客套）',
        'core_craft_modules': ('M1', 'M3', 'M4', 'M5', 'M6'),
        'ledger_slots': ['田产/工坊/铺面与资金结余', '已改良配方/作物/技术树', '客源口碑与邻里伙伴关系', '节气农时与外部盘剥风险'],
        'step1_slot': (
            '【流派范式 P6 · 种田经营 / 生活建造流】\n'
            '- 核心乐趣是“从无到有的生活建设与踏实积累”，避开硬塞血海深仇或每三章必打反派的套路！\n'
            '- 规划清晰的“温饱脱困 → 首项特色手艺/作物立稳 → 扩产建坊成规模 → 抵御天灾/盘剥升级格局”经营阶梯。'
        ),
        'step2_slot': (
            '【P6 建卡导向】世界卡写清当地物价、集市周期、地貌气候与税赋规矩；人物卡写活一家老小、手艺人、货郎与地方乡绅的真实人情烟火。'
        ),
        'step3_slot': (
            '【P6 卷纲与详纲导向】主力采用 `SE_LIFE_ENTRY` 与 `SE_GROWTH_EXPLORE`，善用「首例研发详写 + 批量生产跳切」「按节气压缩时间」「日常微型推进器」。'
        ),
        'step5_voice_slot': (
            '【P6 正文叙事声音 · 热乎踏实市井烟火流】\n'
            '- 笔触暖亮顺口、色香味俱全，写活劳作手感、饭菜热气、收获清点喜悦与人情冷暖；工艺与风物跟着实操动作自然显出来，忌实时旁白科普、枯燥报数与强行拔高苦大仇深。'
        ),
        'step6_review_slot': (
            '【P6 同源审稿尺】核验银钱/物资/产量/节气账本平账，保护温暖舒展的生活烟火气不被误杀，重点拦截枯燥记账流水账与强行降智极品亲戚套路。'
        ),
    },
    'P7': {
        'id': 'P7',
        'name': '女频·古言宅斗 / 宫斗权谋大女主',
        'channel': 'female',
        'pacing_speed': 'layered_build',
        'payoff_ratio_default': 'balanced_arc',
        'default_stage_engine_ch1': 'SE_RELATIONSHIP_PULL',
        'opening_engine': '身份困局 + 清醒破局型（开篇亮明门第/后宅/朝堂实利困局，女主以独立主体性落下第一手自保反制）',
        'time_compression_style': '日常请安琐事简写带过，关键家宴、议事、对簿与试探放慢写透言外之意与余波',
        'exposition_style': '家规礼制/契书账册只在当场生效时借人物身份认知与话里有话交锋显出（实时事件不插嘴解释）',
        'protagonist_maturity_start': '清醒通透、界限清晰、重长远实利，对手各有门第私心与体面而非蠢毒纸片人',
        'dialogue_ratio_hint': '随戏型自然呼吸（雅致克制、柔中带刃、话留三分；试探交锋可放开机锋，独处筹谋宜留静气）',
        'core_craft_modules': ('M2', 'M3', 'M5', 'M6', 'M7', 'M8'),
        'ledger_slots': ['身份位阶与掌家/朝堂实权', '嫁妆/账册/实证筹码', '核心关系信任度与称呼变化', '家族/宫廷派系暗流与期限'],
        'step1_slot': (
            '【流派范式 P7 · 女频·古言宅斗 / 宫斗权谋大女主】\n'
            '- 以女主独立主体性与真实阶层/制度博弈为主轴：开篇立清现实困局与切身退路，规划“站稳脚跟 → 掌实权/握实证 → 破除门第/派系倾轧 → 掌握自身命运”的长线跃升。\n'
            '- 若含感情线，须建立在双向独立目标、共同承担代价与克制偏爱之上，避开沦为等男主救场的附庸。'
        ),
        'step2_slot': (
            '【P7 建卡导向】世界卡写清宗法礼制、嫁妆继承、后宅/宫廷职权边界；人物卡写透每位长辈、主母、庶妹、政敌的体面顾忌与算盘，杜绝廉价雌竞降智。'
        ),
        'step3_slot': (
            '【P7 卷纲与详纲导向】以 `SE_RELATIONSHIP_PULL`、`SE_FACTION_CHESS`、`SE_ANTAGONIST_DUEL` 灵活组合，善用「先兑现结果再延迟一个答案」「用中止后的代价立悬念」「低代价试探→加价复测」。'
        ),
        'step5_voice_slot': (
            '【P7 正文叙事声音 · 雅致克制古言机锋流】\n'
            '- 语调温润有骨、柔中带刃，善借称呼微调、礼数疏密、座位次序与留白停顿写透暗流与偏爱；避开现代网络梗、油腻霸总说教及每句台词前堆砌木偶微动作。'
        ),
        'step6_review_slot': (
            '【P7 同源审稿尺】核验女主独立主体性、礼制与账目逻辑、对手智商与体面感，以及情感/权谋拉扯的克制余韵，避开套用男频粗暴打脸尺子审女频稿。'
        ),
    },
    'P8': {
        'id': 'P8',
        'name': '女频·情感拉扯 / 甜宠都市奇幻流',
        'channel': 'female',
        'pacing_speed': 'steady_wave',
        'payoff_ratio_default': 'balanced_arc',
        'default_stage_engine_ch1': 'SE_RELATIONSHIP_PULL',
        'opening_engine': '关系张力入局型（开篇即立双向身份/性格反差、现实契约或宿命重逢，快速起有来有往的情绪钩子）',
        'time_compression_style': '放慢在双人相处、试探交锋与情绪余波；无关通勤与琐碎公事果断一笔带过，善用“次日反差再遇”切场',
        'exposition_style': '自然穿插于日常相处、朋友/圈子议论与鲜活生活细节中',
        'protagonist_maturity_start': '双向各有独立目标、防线与可拒绝事项，在有代价的互动中逐步改写关系条件',
        'dialogue_ratio_hint': '随戏型自然呼吸（轻快自然、有调侃有留白有拉扯张力，按当前戏眼自然起落）',
        'core_craft_modules': ('M1', 'M3', 'M5', 'M6', 'M8'),
        'ledger_slots': ['关系阶段与称呼变化', '信任度/误会与未说破心事', '关键信物与共同记忆节点', '双方各自事业/现实约束'],
        'step1_slot': (
            '【流派范式 P8 · 女频·情感拉扯 / 甜宠都市奇幻流】\n'
            '- 核心驱动是高辨识度人设化学反应与层层递进的关系条件变化（防备/契约 → 试探护短 → 戳心转折/诚意代价 → 双向奔赴）。\n'
            '- 需要保证弱势一方在关键节点做出自主且有代价的选择，强势一方的保护亦受边界与责任约束，不写油腻控制狂或恋爱脑花瓶。'
        ),
        'step2_slot': (
            '【P8 建卡导向】人物卡写透双方的性格反差、情感防线、可拒绝事项与真实日常圈子；关系网写清称呼变化阶梯与核心心结/契约条款。'
        ),
        'step3_slot': (
            '【P8 卷纲与详纲导向】跟随主人公日常生活、事业与交往的进展。关系真正发生变化时，留下当事人因此作出的选择。'
        ),
        'step5_voice_slot': (
            '【P8 正文叙事声音 · 灵动细腻情感呼吸流】\n'
            '- 对白鲜活自然、有分寸有笑意有暗涌，注重视线错开、称呼变化与温暖私密空间氛围；避开油腻霸总套词、机械微动作打卡与悬浮工业糖精。'
        ),
        'step6_review_slot': (
            '【P8 同源审稿尺】核验双向主体性、人设化学反应、情感推拉是否通过具体动作与选择自然落地，避开生搬男频数值或反派打脸模板苛责情感戏。'
        ),
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 4. OVERLAY PLUGINS FOR COMPOSITE GENRE COMBOS
# ══════════════════════════════════════════════════════════════════════════════

OVERLAY_PLUGINS: dict[str, dict[str, str]] = {
    'PLUGIN_SYSTEM': {
        'id': 'PLUGIN_SYSTEM',
        'name': '系统/可兑换收益闭环插件',
        'directive': (
            '【叠加插件·系统杠杆闭环】写清有效触发行为、可累计凭证、互斥兑换方向与稀缺制约；'
            '首次使用前先点出主角最想换什么，随后实结一笔并制造取舍，避开刷无限面板数值流水账。'
        ),
    },
    'PLUGIN_CLAN': {
        'id': 'PLUGIN_CLAN',
        'name': '家族/宗门经营与代际账本插件',
        'directive': (
            '【叠加插件·家族/宗门经营】族人的扶持或牵制改变人物去处与选择时，交代是谁出了力、谁要承受后果。'
        ),
    },
    'PLUGIN_INFO_GAP': {
        'id': 'PLUGIN_INFO_GAP',
        'name': '穿越/重生先知信息差与蝴蝶效应插件',
        'directive': (
            '【叠加插件·先知与偏移】主角的前世记忆/跨界常识需要转化为具体可验证的先手筹码，'
            '同时随主角干预自然触发历史/剧情偏移（蝴蝶效应），防一切照搬原轨迹毫无悬念。'
        ),
    },
    'PLUGIN_APOCALYPSE': {
        'id': 'PLUGIN_APOCALYPSE',
        'name': '末世/极端环境物资与人性约束插件',
        'directive': (
            '【叠加插件·物资与生存死线】精确盯紧水粮/能源/避难所余量与环境倒计时，'
            '每次外出搜寻或接纳陌生人都带真实风险核算与人性博弈。'
        ),
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 5. EXPLICIT PER-STEP MATERIAL `use_for` SPECS (ALL STEPS 1A → 5B)
# ══════════════════════════════════════════════════════════════════════════════

STEP_EXPLICIT_MATERIAL_SPECS: dict[str, tuple[tuple[str, str], ...]] = {
    '1A': (
        ('1.1_主角', '从主角的起点、长处和长期追求里，找出只有他才能带出这本书看点的原因。'),
        ('112.4_', '先让哪个期待得到实在的回报，读者才肯等更大的那一次？'),
        ('154_主线支线与任务目标', '从前事追到结果。先前谁的做法改变了主角的前途，主角后来又改变了哪些人的命运？'),
        ('板块45 伏笔与反转', '什么曾经帮助主角立足，后来却改变了整条主线的走向？'),
        ('板块62 节奏控制#呼吸曲线', '沿着全书最值得追读的变化考虑节奏。哪些期待适合早兑现，哪些越积累越有分量？'),
        ('123.18_类型融合策略', '想象抽去一种已选流派，主角会失去哪种独有的选择？把这种区别落到本书的主线上。'),
        ('24.2_资源价值层级', '主角的独有手段改变了哪种稀缺条件？原来谁说了算的事会变得不同？'),
    ),
    '1B': (
        ('154_主线支线与任务目标', '有独立起因和归宿且会影响主线的事情，确定与主线相交的阶段。'),
        ('124.2_', '用本书选定的篇幅衡量哪些变化值得成为一卷，哪些只需在大事里带过。'),
        ('20.2_自动运转事件', '世界里已经在变化的条件，什么时候会使主角原来的办法失效或产生新机会？'),
        ('122.24_长线推进与短线推进的关系', '近期难题可以解决得很彻底。新赢得的本事、资格或信任，怎样改变主角接下来追求长期目标的办法？'),
        ('板块45 伏笔与反转', '区分读者已经知道的事和要到后来才看懂的事。保留当时也有真实用途的依据。'),
        ('112.5_终章设计', '从终局回看，需要读者信服的事实、能力或关系分别在哪里成立？留给后续步骤发展具体解法。'),
    ),
    '2A': (
        ('31.2_地理结构', '从本卷会用到的地方取出影响人物选择的真实条件。'),
        ('22.2_势力间张力', '各方分别能调动什么，权限在哪里结束？'),
        ('24.2_资源价值层级', '同一条件对不同身份的人各有什么用，代价是否承受得起？'),
        ('23.2_暗线循环', '分清当地已经可见的现象及尚无人知晓的成因，注明实际知情者。'),
    ),
    '2B': (
        ('151_背景身份运用', '身份用直白的称呼。经历只取会影响人物见识和办法的事实。'),
        ('1.1_主角', '根据本书起点写出主角已经会的本事、可依靠的条件和真正缺少的东西。'),
        ('3.1_角色欲望_马斯洛层级', '从他正在办的事情理解当下最在意什么。'),
        ('121.15_配角工具化检查', '暂且拿掉主角，这个人凭自己的身份和利益，今天会做什么？'),
        ('1.6_反派_对立角色', '有对立人物时，给出对方想争取或保住的东西，以及他实际能用的办法。'),
    ),
    '2C': (
        ('5.6_权力不对称', '权力差会让谁有权拒绝，谁另有选择？'),
        ('5.7_信息不对称', '有分歧时分别写清各方的消息来源和未知之处。'),
        ('121.9_配角独立行动线', '保留能独立发展的事务。只在确实改变主角或本卷大事时安排相交。'),
        ('121.11_配角之间的互动关系', '只记录已经发生的往来和目前仍有影响的结果。'),
    ),
    '2D': (
        ('24.2_资源价值层级', '用已确定的资源、权限和时间核实关键选择能否成立。'),
        ('5.7_信息不对称', '用各自已知的事实核对行动依据，保留尚未到揭晓时机的真相。'),
    ),
    '3A': (
        ('154_主线支线与任务目标', '有独立起因的支线，写清怎样开始、与谁相交、怎样变化、何时结束或续接。主角自己的日常提升仍可以是主线。'),
        ('124.2_按篇幅划分', '根据本卷篇幅和事情的分量分配章段，同一事件允许跨章延续。'),
        ('41.6_多线并行结构', '多件事情交错时，按彼此何时产生影响安排先后，留出各自独立发展的时间。'),
        ('44.6_大爽点分布', '本卷最值得等待的结果，应让读者看见它落到人物身上。'),
        ('44.9_高潮余波', '结果出来后，谁会据此改变原先的做法？只继续发展有实际影响的后果。'),
        ('板块45 伏笔与反转', '同一件事先有什么实际用途，后来又因什么新证据改变认识？'),
    ),
    '3U': (
        ('122.8_推进单位：章节推进量', '按本段已有的故事分配尚未落实的章次。章界取决于实际进展。'),
        ('42.5_余波链', '上一件事已经解决，下一段还值得跟随谁？只展开改变当下处境的后果。'),
    ),
    '3B': (
        ('154_主线支线与任务目标', '取本章已分到的经过。支线先前发生的事，只有在改变当下做法时才需要带入。'),
        ('122.8_推进单位：章节推进量', '从卷纲交给这一章的内容出发，把导致结果的尝试、选择、应对和变化补完整。'),
        ('板块62 节奏控制#呼吸曲线', '决定转折的过程可展开，重复经历概括，详略由实际分量决定。'),
        ('板块48 章节结构#钩子设计', '事情解决便交代清楚。仍有后续时，从本章已经造成的变化中决定停在哪里。'),
    ),
    '4A': (
        ('116.6_信息释放时机控制', '分别看读者与视角人物能得到什么信息，确认眼前事实的来路。'),
        ('120.12_多视角盲点设计', '有人误判时，分清他依据的真事实和他尚不知道的部分。'),
        ('120.14_主角视角优先级', '从本书人称和主角可知范围出发。只有本段确需而当前视角无法提供的经历，才考虑换人叙述。'),
    ),
    '4B': (
        ('148_观察·细节·做法', '让关键信息有发现和验证的过程，按视角人物能知道的顺序安排。'),
        ('149_权衡·判断·立场', '把自己放在当事人已有的经验与消息里。什么使他选了这个办法，后来又凭哪件新发现作了调整？'),
        ('板块46 场景结构#场景内部因果链', '补足章纲中决定结果的那一段事情，保留使人物改变做法的依据。'),
        ('115.2_地理空间与剧情关系', '只取改变事件可能性的空间条件。'),
        ('116.6_信息释放时机控制', '重要事实何时足以让读者自行看懂，何处仍需补一个依据？'),
        ('板块62 节奏控制#呼吸曲线', '给最值得亲历的变化留篇幅，重复部分和无变化的赶路可以跨过。'),
    ),
    '5B': (
        ('119.7_', '按事件分量自然调远近距离：全局态势与入场短笔立画面，对峙与办事走连贯行动因果，关键异变与抉择贴近人物边做边想，不在无关道具上停留。'),
        ('127.15_设计应用的创造性发挥规则', '细纲交代已经确定的事情和结果。以人物此刻的经验和眼光，让读者亲历值得展开的部分。'),
        ('127.10_设计转化为动作描写的操作规则', '写清真正改变结果的关键尝试。重复的动作可以略过。'),
        ('127.11_设计转化为环境描写的操作规则', '让人物在使用环境、克服空间限制时带出读者需要的方位与感受。'),
        ('板块52 感官描写', '感官只在主角拿东西动手办事、遇阻或出异变那一瞬撞上来并逼出下一步动作，不停下来静态闻看、端详不重要道具。'),
        ('159.2_行动中思想描写', '内心话留给行动本身看不出的判断。能直接做的事让人物先做。'),
        ('113.4_叙事时间与故事时间的关系', '放慢最有悬念的尝试，跨过无变化的重复。从上次决定带来的处境转入下一段。'),
        ('116.6_信息释放时机控制', '旧经验能改变此刻的判断时，才让人物想起它。读者已经能看懂的地方可以停笔。'),
        ('板块53 叙述距离#远距离叙述', '大场景/全景镜头用略阔的节奏几笔勾出地形、气候、人流与局势压迫，不抠碎动作。'),
        ('板块53 叙述距离#中距离叙述', '中场景互动走“出手/开口→对方反应→顺势应对”的连贯画面，人物持续在动、话赶话往前推。'),
        ('板块53 叙述距离#近距离叙述', '小场景关键一拍短暂贴近主角念头、精准细微动作与瞬间判断，钉住转折后立刻顺势推进。'),
        ('119.5_脆弱时刻认同', '人物确实感到力不从心时，按当时的处境决定怎样让读者体会。'),
        ('7.5_情感铺垫', '情绪发生明显变化时，承接此前让人物在意的事。'),
        ('121.8_配角对话风格区分', '口气、措辞或沉默可见出谁在说话，以及他和对方的关系。'),
        ('121.23_配角的标志性特征', '人物需要读者辨认时，选一处有辨识度的言行即可。'),
        ('板块146 人格外化表现', '人物的性情可在行动、说话或相处的方式中自然流露。'),
        ('156.1_用词审美', '用贴近本书叙述口吻、意思准确的词。寻常说法已经贴切就可以保留。'),
        ('板块54 语言质感轮换#快节奏场景语言', '紧张处可以缩短句段，让行动及其后果直接衔接。'),
        ('板块50 词汇控制#通用动词限制使用', '普通动词已经准确就保留；具体动作确会改变理解时，再换更贴切的词。'),
        ('156.5_动作审美', '动作本身影响选择或结果时，写清发生了什么。读者已经明白的动作可以带过。'),
        ('127.14_', '按人物和读者此刻需要知道什么，决定哪里细写、哪里一笔带过。'),
    ),
}


# ══════════════════════════════════════════════════════════════════════════════
# 6. CLASSIFIED ROUTING RESOLVER & PROMPT SLOT FORMATTERS
# ══════════════════════════════════════════════════════════════════════════════

_NEG_PREFIX_RE = re.compile(r'(?:不靠|不用|无|非|没有|不要|拒绝|摒弃|禁)[\u4e00-\u9fff]{0,2}$')


def _has_positive_kw(text: str, kw: str) -> bool:
    if not text or not kw:
        return False
    pos = 0
    while True:
        idx = text.find(kw, pos)
        if idx == -1:
            return False
        prefix = text[max(0, idx - 6):idx]
        if not _NEG_PREFIX_RE.search(prefix):
            return True
        pos = idx + len(kw)


def resolve_narrative_paradigm(
    *,
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    brief_text: str = '',
    target_words: int | None = None,
    length_mode: str = '',
) -> dict[str, Any]:
    """Deterministically route `(channel, atoms, tropes, genres, brief_text, target_words)` to
    exact Narrative Paradigm (`P1`–`P8`) + applicable `overlay_plugins` with strict channel isolation.
    """
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    raw_channel = str(cp.get('channel') or '').strip().lower()
    main_type = str(cp.get('main_type') or '').strip()
    sub_types = [str(x).strip() for x in (cp.get('sub_types') or ()) if str(x).strip()]
    tropes = [str(x).strip() for x in (cp.get('tropes') or ()) if str(x).strip()]
    glist = [str(g).strip() for g in (genre_ids or ()) if str(g).strip()]
    text = f"{cp.get('label') or ''} {brief_text or ''} {' '.join(glist)}"

    atoms = {x for x in (main_type, *sub_types) if x}
    trope_set = set(tropes)
    gset = set(glist)

    # Infer channel strictly if omitted
    if raw_channel in ('male', 'female'):
        channel = raw_channel
    elif (
        'AT_YANQING' in atoms
        or bool(gset & {'GENRE_YANQING', 'GENRE_GUDAI_YANQING', 'GENRE_XIANDAI_YANQING', 'GENRE_NVXING'})
        or bool(trope_set & {'TR_TIANCHONG', 'TR_XIANHUN', 'TR_HUOZANG', 'TR_POJING', 'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_DANVZHU', 'TR_TUANCHONG', 'TR_QIANJIN', 'TR_MENGBAO'})
        or any(_has_positive_kw(text, k) for k in ('女频', '言情', '甜宠', '宅斗', '宫斗', '大女主', '先婚后爱', '追妻'))
    ):
        channel = 'female'
    else:
        channel = 'male'

    # Route primary paradigm P1..P8
    pid = 'P2'
    is_mystery = (
        bool(trope_set & {'TR_TANAN', 'TR_GUITAN', 'TR_WUXIAN'})
        or bool(atoms & {'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'})
        or bool(gset & {'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_LINGYI', 'GENRE_KONGBU', 'GENRE_SHEHUI'})
        or (
            ('AT_MOSHI' in atoms or 'GENRE_MOSHI' in gset)
            and not (trope_set & {'TR_TUNHUO', 'TR_JIJIAN', 'TR_ZHONGTIAN', 'TR_JINGYING'})
        )
        or any(_has_positive_kw(text, k) for k in ('悬疑', '探案', '推理', '怪谈', '诡秘', '无限流', '灵异'))
    )
    is_slice = (
        (
            bool(trope_set & {'TR_ZHONGTIAN', 'TR_JIJIAN', 'TR_JINGSHANG', 'TR_JINGYING', 'TR_TUNHUO', 'TR_NAIBA'})
            or bool(gset & {'GENRE_XIANSHI', 'GENRE_JIATING', 'GENRE_ERTONG', 'GENRE_TONGHUA'})
            or (
                ('GENRE_QINGCHUN' in gset or 'AT_XIAOYUAN' in atoms)
                and channel == 'male'
                and not (atoms & {'AT_XUANHUAN', 'AT_QIHUAN', 'AT_ERCIYUAN', 'AT_KEHUAN'})
            )
            or any(_has_positive_kw(text, k) for k in ('种田', '基建', '经商', '经营', '囤货', '年代'))
        )
        and not (trope_set & {'TR_ZHENGBA'})
        and not (atoms & {'AT_ZHANZHENG', 'AT_JUNSHI'})
    )

    _mystery_atoms = {'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU', 'AT_MOSHI'}
    _non_mystery_main = bool(main_type and main_type not in _mystery_atoms)
    _mystery_primary = (
        (main_type in _mystery_atoms)
        or bool(trope_set & {'TR_TANAN', 'TR_GUITAN', 'TR_WUXIAN'})
        or (not _non_mystery_main and is_mystery)
    )
    if _mystery_primary and is_mystery:
        pid = 'P5'
    elif is_slice and not (atoms & {'AT_XIANXIA', 'AT_XUANHUAN'}) and not (gset & {'GENRE_XIANXIA', 'GENRE_XUANHUAN'}) and not (trope_set & {'TR_FANREN', 'TR_SHENGJI', 'TR_QUANMOU', 'TR_ZHAIDOU', 'TR_GONGDOU'}):
        pid = 'P6'
    elif channel == 'female':
        is_modern_female = bool(
            atoms & {'AT_DUSHI', 'AT_HAOMEN', 'AT_YULEQUAN', 'AT_ZHICHANG', 'AT_XIAOYUAN', 'AT_NIANDAI', 'AT_KEHUAN', 'AT_SAIBO'}
            or gset & {'GENRE_DUSHI', 'GENRE_XIANDAI_YANQING', 'GENRE_ZHIYE', 'GENRE_QINGCHUN', 'GENRE_XIANSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO'}
        )
        is_fantasy_female = bool(
            atoms & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_GUDIAN_XX', 'AT_DONGFANG_XH', 'AT_YISHI', 'AT_GAOWU'}
            or gset & {'GENRE_XUANHUAN', 'GENRE_XIANXIA', 'GENRE_QIHUAN'}
        )
        is_ancient_court = (
            bool(trope_set & {'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_QUANMOU'})
            or bool(atoms & {'AT_GUDAI', 'AT_GONGTING', 'AT_JIAKONG', 'AT_LISHI'})
            or bool(gset & {'GENRE_GUDAI_YANQING', 'GENRE_LISHI', 'GENRE_GONGTING'})
            or (
                any(_has_positive_kw(text, k) for k in ('宅斗', '宫斗', '权谋', '古言', '嫡女', '侯府', '朝堂'))
                and not is_modern_female
            )
        )
        if is_ancient_court:
            pid = 'P7'
        elif is_fantasy_female and bool(trope_set & {'TR_SHENGJI', 'TR_NIXI', 'TR_FEICHAI', 'TR_WUDI', 'TR_YUSHOU'}) and not (trope_set & {'TR_TIANCHONG', 'TR_XIANHUN', 'TR_TUANCHONG', 'TR_HUOZANG', 'TR_POJING'}):
            pid = 'P2'
        else:
            pid = 'P8'
    else:
        # Male channel strict routing
        is_fanren = (
            bool(trope_set & {'TR_FANREN', 'TR_GOUDAO'})
            or (('AT_XIANXIA' in atoms or 'AT_GUDIAN_XX' in atoms or 'GENRE_XIANXIA' in gset or _has_positive_kw(text, '仙侠') or _has_positive_kw(text, '古典修仙'))
                and (any(_has_positive_kw(text, k) for k in ('凡人流', '凡人', '苟道', '古典修仙', '慢热', '历练')) or not (trope_set & {'TR_WUDI', 'TR_XITONG', 'TR_QIANDAO'})))
            or ('AT_WUXIA' in atoms or 'GENRE_WUXIA' in gset)
        )
        is_scifi_modern_tech = bool(
            atoms & {'AT_KEHUAN', 'AT_SAIBO', 'AT_XINGJI', 'AT_DUSHI', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN'}
            or gset & {'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_DUSHI', 'GENRE_ZHIYE', 'GENRE_JISHI'}
        )
        is_history = (
            bool(atoms & {'AT_LISHI', 'AT_GUDAI', 'AT_JIAKONG', 'AT_GONGTING'})
            or bool(gset & {'GENRE_LISHI', 'GENRE_GONGTING'})
            or (('AT_ZHANZHENG' in atoms or 'AT_JUNSHI' in atoms or 'GENRE_JUNSHI' in gset) and bool(atoms & {'AT_LISHI', 'AT_GUDAI', 'AT_JIAKONG'} or gset & {'GENRE_LISHI'} or trope_set & {'TR_ZHENGBA', 'TR_QUANMOU'}))
            or (bool(trope_set & {'TR_QUANMOU', 'TR_ZHENGBA', 'TR_KEJU'}) and not is_scifi_modern_tech)
            or (any(_has_positive_kw(text, k) for k in ('历史', '权谋', '争霸', '科举', '朝堂')) and not is_scifi_modern_tech)
        )
        is_urban_fast = (
            bool(atoms & {'AT_DUSHI', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN', 'AT_YOUXI', 'AT_DIANJING', 'AT_TIYU', 'AT_KEHUAN', 'AT_SAIBO', 'AT_XINGJI', 'AT_JUNSHI'})
            or bool(gset & {'GENRE_DUSHI', 'GENRE_ZHIYE', 'GENRE_YOUXI', 'GENRE_DIANJING', 'GENRE_TIYU', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_JUNSHI', 'GENRE_JISHI'})
            or bool(trope_set & {'TR_SHENHAO', 'TR_ZHUIXU', 'TR_SHENYI', 'TR_JIANBAO', 'TR_SHANGZHAN', 'TR_XITONG', 'TR_QIANDAO', 'TR_MONI'})
            or any(_has_positive_kw(text, k) for k in ('都市', '商战', '神豪', '赘婿', '神医', '鉴宝', '电竞', '职场', '科幻', '赛博'))
        )
        _is_modern_gaowu = ('AT_GAOWU' in atoms) and bool(atoms & {'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO'}) and not bool(atoms & {'AT_XUANHUAN', 'AT_DONGFANG_XH', 'AT_YISHI'})
        is_eastern_fantasy = bool(
            (atoms & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_DONGFANG_XH', 'AT_YISHI', 'AT_QIHUAN'})
            or ('AT_GAOWU' in atoms and not _is_modern_gaowu)
            or (gset & {'GENRE_XUANHUAN', 'GENRE_XIANXIA', 'GENRE_QIHUAN'} and not _is_modern_gaowu)
        )
        if is_fanren:
            pid = 'P1'
        elif is_history:
            pid = 'P4'
        elif is_urban_fast and not is_eastern_fantasy:
            pid = 'P3'
        else:
            pid = 'P2'

    # Overlay plugins (respecting negated mentions!)
    plugins: list[str] = []
    if ('AT_XITONG' in atoms or bool(trope_set & {'TR_XITONG', 'TR_QIANDAO', 'TR_MONI'}) or _has_positive_kw(text, '系统')) and pid != 'P3':
        plugins.append('PLUGIN_SYSTEM')
    if bool(trope_set & {'TR_JIAZU', 'TR_ZONGMEN'}) or any(_has_positive_kw(text, k) for k in ('家族流', '家族经营', '经营宗门')):
        plugins.append('PLUGIN_CLAN')
    if bool(atoms & {'AT_CHUANYUE', 'AT_CHONGSHENG', 'AT_CHUANSHU'}) or any(_has_positive_kw(text, k) for k in ('穿越', '重生', '穿书')):
        plugins.append('PLUGIN_INFO_GAP')
    if 'AT_MOSHI' in atoms or 'GENRE_MOSHI' in gset or _has_positive_kw(text, '末世'):
        plugins.append('PLUGIN_APOCALYPSE')

    base = dict(PARADIGMS[pid])
    base['resolved_channel'] = channel
    base['overlay_plugins'] = tuple(plugins)
    # Genre-purity adaptation: never inject unchosen "系统杠杆" or ancient "门派/银钱/丹药" into modern/non-system works.
    has_system = (
        'AT_XITONG' in atoms
        or bool(trope_set & {'TR_XITONG', 'TR_QIANDAO', 'TR_MONI'})
        or _has_positive_kw(text, '系统')
    )
    is_modern_only = (
        bool((atoms & {'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO', 'AT_XINGJI', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_XIAOYUAN'})
             or (gset & {'GENRE_DUSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_ZHIYE', 'GENRE_XIANSHI'}))
        and not bool((atoms & {'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_XUANHUAN', 'AT_DONGFANG_XH', 'AT_GUDAI', 'AT_LISHI', 'AT_WUXIA'})
                     or (gset & {'GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_LISHI', 'GENRE_WUXIA'}))
    )
    if pid == 'P3' and not has_system:
        base['name'] = '男频·都市快节拍 / 现实破局流'
        base['ledger_slots'] = ['核心本领/筹码与边界', '资产/现金流/稀缺资源', '社会身份与圈层口碑', '当前冲突与期限死线']
        base['step1_slot'] = (
            '【流派范式 P3 · 都市快节拍 / 现实破局流】\n'
            '- 第 1–2 章快速立住切身现实痛点与主角独门优势/破局手段，交代生效条件、硬代价与首轮可见实利。\n'
            '- 每轮推进须伴随明确取舍或稀缺约束，避免悬浮与强行套用未选的系统面板。'
        )
        base['step6_review_slot'] = (
            '【P3 同源审稿尺】核验核心手段边界与资源平账是否严密、现实痛点与破局反转是否贴地气不悬浮、节奏是否紧实无拖沓琐事。'
        )
    elif pid == 'P1' and is_modern_only:
        base['name'] = '男频·现代凡人历练 / 踏实升级流'
        base['ledger_slots'] = ['体魄/实力进度与暗伤状态', '核心技能/功法与底牌余量', '稀缺补剂/资金/配额资源', '当前地域位置、人脉关系与期限死线']
        base['step2_slot'] = (
            '【P1 建卡导向】世界卡写实行业/考核门槛、配额代价、物价资源与势力摩擦（供设计层在规则当场生效时调用，不塞进正文背百科）；'
            '人物卡写实主角年纪与当下生活经验，并区分各方知情范围与消息来路。'
        )
    # Micro-short override compresses pacing without changing genre voice
    if str(length_mode or '').strip().lower() == 'micro_short' or (isinstance(target_words, int) and 0 < target_words <= 35_000):
        base['pacing_speed'] = 'fast_punchy'
    return base


def infer_stage_engine(
    stage_dict: dict[str, Any] | None = None,
    *,
    chapter_index: int = 1,
    paradigm: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Determine which Stage Engine (`SE_*`) governs the current chapter/stage."""
    if isinstance(stage_dict, dict):
        explicit = str(stage_dict.get('stage_engine') or '').strip().upper()
        if explicit in STAGE_ENGINES:
            return dict(STAGE_ENGINES[explicit])
        blob = ' '.join(
            str(stage_dict.get(k) or '')
            for k in ('title', 'protagonist_journey', 'key_encounters_and_turns', 'key_opponent', 'payoff_tier_and_flavor')
        )
        if any(k in blob for k in ('摊牌', '反杀', '宿敌', '生死决战', '设伏', '截杀', '打脸清算')):
            return dict(STAGE_ENGINES['SE_ANTAGONIST_DUEL'])
        if any(k in blob for k in ('查案', '探案', '凶手', '尸检', '诡异规则', '谜案', '揭秘')):
            return dict(STAGE_ENGINES['SE_MYSTERY_CASE'])
        if any(k in blob for k in ('大比', '秘境', '朝堂', '多方势力', '争夺', '拍卖会', '会试')):
            return dict(STAGE_ENGINES['SE_FACTION_CHESS'])
        if any(k in blob for k in ('宅斗', '宫斗', '婚约', '试探', '拉扯', '破冰', '和离')):
            return dict(STAGE_ENGINES['SE_RELATIONSHIP_PULL'])
        if any(k in blob for k in ('潜修', '学艺', '摸索', '古道', '历练', '种田', '经营', '采药', '积累')):
            return dict(STAGE_ENGINES['SE_GROWTH_EXPLORE'])
        if any(k in blob for k in ('山村', '离家', '入门', '考核', '拜师', '起家', '初入')):
            return dict(STAGE_ENGINES['SE_LIFE_ENTRY'])

    # Fallback by paradigm & chapter_index
    p = paradigm or PARADIGMS['P1']
    if int(chapter_index or 1) <= 5:
        se_id = str(p.get('default_stage_engine_ch1') or 'SE_LIFE_ENTRY')
        return dict(STAGE_ENGINES.get(se_id, STAGE_ENGINES['SE_LIFE_ENTRY']))
    pid = str(p.get('id') or 'P1')
    if pid in ('P1', 'P6'):
        return dict(STAGE_ENGINES['SE_GROWTH_EXPLORE'])
    if pid == 'P5':
        return dict(STAGE_ENGINES['SE_MYSTERY_CASE'])
    if pid in ('P7', 'P8'):
        return dict(STAGE_ENGINES['SE_RELATIONSHIP_PULL'])
    if pid == 'P4':
        return dict(STAGE_ENGINES['SE_FACTION_CHESS'])
    return dict(STAGE_ENGINES['SE_ANTAGONIST_DUEL'])


def should_run_antagonist_engine(
    paradigm: dict[str, Any] | None,
    stage_engine: dict[str, Any] | None = None,
    *,
    stage_dict: dict[str, Any] | None = None,
    chapter_index: int = 1,
) -> tuple[bool, bool]:
    """Return `(run_antagonist_sim, run_arc_blueprint)` gated strictly by Stage Engine."""
    se = stage_engine or infer_stage_engine(stage_dict, chapter_index=chapter_index, paradigm=paradigm)
    return bool(se.get('enable_antagonist_sim')), bool(se.get('enable_arc_blueprint'))


def format_craft_modules_block(
    module_ids: list[str] | tuple[str, ...],
    *,
    compact: bool = False,
) -> str:
    """Render selected Craft Modules (`M1`–`M8`) into concise executable instructions."""
    lines: list[str] = []
    seen: set[str] = set()
    for mid in module_ids:
        key = str(mid or '').strip().upper()
        if not key or key in seen or key not in CRAFT_MODULES:
            continue
        seen.add(key)
        m = CRAFT_MODULES[key]
        if compact:
            lines.append(f"- 【{m['id']}·{m['name']}】{m['summary']}")
        else:
            techs = ' '.join(m['techniques'])
            lines.append(f"- 【{m['id']}·{m['name']}】{m['summary']}\n  常用招式：{techs}")
    return '\n'.join(lines)


def format_paradigm_slot_for_step(
    paradigm: dict[str, Any] | None,
    step_id: str,
    *,
    stage_engine: dict[str, Any] | None = None,
    context_text: str = '',
    chapter_index: int = 1,
    narrative_person: str = '',
) -> str:
    """Assemble the classified prompt slot + distilled runtime craft layer for any step (`step1`..`step6`)."""
    if not isinstance(paradigm, dict) or not paradigm:
        return ''
    from nw.runtime_craft_knowledge import format_runtime_craft_for_step

    st = str(step_id or '').strip().lower()
    pid = str(paradigm.get('id') or 'P1')
    se_id = str((stage_engine or {}).get('id') or '')
    parts: list[str] = []

    if st in ('step1', 'book_outline', '1a', '1b'):
        if st == '1b':
            parts.append(str(paradigm.get('step1_slot') or ''))
        else:
            parts.append(str(paradigm.get('step1_slot') or ''))
            parts.append(
                f"- 本范式开篇引擎：{paradigm.get('opening_engine', '')}\n"
                f"- 本范式主角起步态：{paradigm.get('protagonist_maturity_start', '')}\n"
                f"- 本范式时间与详略风格：{paradigm.get('time_compression_style', '')}"
            )
    elif st in ('step2', 'story_cards', '2a', '2b', '2c'):
        if st == '2a':
            # World rules only: do NOT inject character card / inner monologue rules here,
            # and avoid repeating exposition_style already rendered by combo_playbooks 2A.
            s2 = str(paradigm.get('step2_slot') or '')
            if '；人物卡' in s2:
                s2 = s2.split('；人物卡', 1)[0].rstrip('；。') + '。'
            if s2:
                parts.append(s2)
        elif st == '2b':
            # Character cards only: focus on character lived-experience baseline & maturity start.
            if mat := paradigm.get('protagonist_maturity_start'):
                parts.append(f'- 本范式主角起步态：{mat}')
        elif st == '2c':
            # Relations & active world clocks: handled cleanly by 2c runtime craft below.
            pass
        else:
            parts.append(str(paradigm.get('step2_slot') or ''))
            parts.append(f"- 本范式世界信息现场显露方式：{paradigm.get('exposition_style', '')}")
    elif st in ('step3', 'volume_outline', '3a', '3b', '3c'):
        # Keep Step 3 focused on volume/chapter structure; prose-level M1-M8 modules belong in Step 5, not volume outlining.
        if st in ('step3', 'volume_outline', '3a'):
            parts.append(str(paradigm.get('step3_slot') or ''))
            if timing := paradigm.get('time_compression_style'):
                parts.append(f'- 本题材可参考的时间与详略安排：{timing}')
        elif st == '3b':
            if timing := paradigm.get('time_compression_style'):
                parts.append(f'- 分章详略与时间跨度参考：{timing}')
        else:
            # 3c rolling batch: ultra-lean consequence handoff via runtime craft below.
            pass
    elif st in ('step4', 'chapter_card', '4a', '4b'):
        # Stage recipes and genre overlays inform the volume design. A chapter with
        # its own events does not need a second, inferred set of scenes to enact.
        return f"本书叙事类型：{paradigm.get('name') or pid}"
    elif st in ('step5', 'draft_chapter', '5b'):
        parts.append(str(paradigm.get('step5_voice_slot') or ''))
        if stage_engine:
            parts.append(f"- 当前阶段戏型：{stage_engine.get('label', '')}")
    elif st in ('step6', 'review_and_update', 'review'):
        parts.append(str(paradigm.get('step6_review_slot') or ''))
        parts.append('- 反说书腔与旧经验落差核验：查杀抽离旁白概括与百科直述，核对人物遇反常事是否自然显出旧经验落差。')
        if stage_engine:
            parts.append(f"- 当前阶段引擎：{stage_engine.get('id', '')}（{stage_engine.get('label', '')}）")

    # Architecture rule (v6.0):
    # - Steps 1–4 & Step 6 (Design & Review layers) consume the structured runtime material layer
    #   (Static/Dynamic/Anchor network bindings + 25-passage-craft rules + situational routing).
    # - Step 5 (Drafting layer) gets ONLY a razor-clean, jargon-free live-scene reminder (zero
    #   rule codes, zero network lectures, zero storyteller instructions) so the writer acts out
    #   the concrete scene cleanly.
    if st in ('step5', 'draft_chapter', '5b'):
        from nw.runtime_craft_knowledge import format_writer_live_hint
        live_hint = format_writer_live_hint(
            context_text=context_text,
            stage_engine_id=se_id,
            paradigm_id=pid,
            chapter_index=chapter_index,
            max_packs=2,
        )
        if live_hint:
            parts.append(live_hint)
    elif st not in ('step6', 'review_and_update', 'review'):
        rc_blk = format_runtime_craft_for_step(
            st,
            context_text=context_text,
            stage_engine_id=se_id,
            paradigm_id=pid,
            chapter_index=chapter_index,
            include_situational=(st in ('step4', 'chapter_card', '4b')),
            max_situational=2,
        )
        if rc_blk:
            parts.append(rc_blk)

    # Append dual-routed cast-tier / structural recipe for Steps 1, 4 & 6 (2b already gets inner-thought layering in rc_blk!)
    if st in ('step1', 'book_outline', '1a', '1b', 'step2', 'story_cards', 'step4', 'chapter_card', '4a', '4b', 'step6', 'review_and_update', 'review'):
        cam_recipe = get_camera_recipe_for_stage(st, pid, se_id, narrative_person=narrative_person)
        if cam_recipe:
            parts.append(cam_recipe)

    # Append overlay plugins for Steps 1–4
    if st in ('step1', 'book_outline', '1a', '1b', 'step2', 'story_cards', '2a', 'step3', 'volume_outline', '3a', '3b', 'step4', 'chapter_card', '4b'):
        for plg_id in (paradigm.get('overlay_plugins') or ()):
            plg = OVERLAY_PLUGINS.get(str(plg_id))
            if plg:
                parts.append(plg['directive'])

    return '\n'.join(p for p in parts if p).strip()


def build_stage_aware_gate_prompt(
    paradigm: dict[str, Any] | None,
    stage_engine: dict[str, Any] | None,
) -> str:
    """Build a stage- & paradigm-aware Step 4.5 pre-draft health check system prompt
    (replaces the old one-size-fits-all short-drama thrill gate)."""
    p = paradigm or PARADIGMS['P1']
    se = stage_engine or STAGE_ENGINES['SE_LIFE_ENTRY']
    criteria_lines = '\n'.join(f'  {line}' for line in (se.get('gate_criteria') or ()))
    return (
        f"你是资深长篇小说主编，正在为【{p.get('id')}·{p.get('name')}｜阶段引擎：{se.get('id')}·{se.get('label')}】"
        '执行【第 4.5 步：写前分场剧本真实感与叙事结构体检】。\n'
        '先沿本章读一遍：人物面对什么，做了什么，后来发生了什么。能由处境和反应读懂的选择可以留白，'
        '章卡也可以把铺陈和具体感官演法留给写手。只有缺失的环节会让事件不成立、改变人物选择或破坏已许诺的结果，才要求补。'
        '从作者知道的实况和视角人物获得的线索分别核对；澄清幕后动作的主语，不能顺手给人物增加认人、辨物或下结论的能力。\n'
        '再以本流派的节奏给出编辑判断及四项参考分（1–5 分）：\n'
        f'{criteria_lines}\n'
        '4 项映射字段：`cast_authenticity`（活人真实度与旧经验落差）、`transition_and_turn`（去废话与转场自然度）、'
        '`paradigm_fit_and_pacing`（本范式节奏与故事方向感）、`continuity_and_spoiler_guard`（游标连续性与机密隔离度）。\n'
        '本章情节、人物选择和分场落点都成立，判 `"pass"`。若转折后又专门表演已经成立的状态，'
        '让收尾失去原有分量，即使事实全部对上，也可判 `"rework_plot"`。在 weaknesses 指出具体场次和阅读后果，'
        'surgical_upgrade 只给对应的修法。无需凑齐意见。\n'
        '只输出一个合法 JSON 对象：\n'
        '{"verdict": "pass|rework_plot", "scores": {"cast_authenticity": 4, "transition_and_turn": 4, '
        '"paradigm_fit_and_pacing": 4, "continuity_and_spoiler_guard": 4}, '
        '"weaknesses": [], "surgical_upgrade": ""}。'
    )


def build_outline_stress_test_prompt(paradigm: dict[str, Any] | None = None) -> str:
    """Step 1.5 optional editorial stress-test prompt for book_outline (1A+1B) before locking Step 1."""
    p = paradigm or PARADIGMS['P1']
    return (
        f"你是挑剔的网文金牌主编，正在为【{p.get('id')}·{p.get('name')}】执行【第 1.5 步：全书卖点、两难死结与分卷大纲压力测试】。\n"
        '用 5 条硬标准审核候选书纲（1–5 分），只抓真正会让读者弃书或后期写崩的结构硬伤，不吹毛求疵：\n'
        '1. `high_concept_hook`：核心卖点是否具备高辨识度反差与具体赌注，而非“微末崛起/智慧逆袭”万金油空话？\n'
        '2. `deadlock_solidity`：核心矛盾是否有真实防逃逸死结（不能随便逃跑、不能找外援一键解决、不能无脑平推）？\n'
        '3. `first_30_payoff`：前 30 章三拍兑现阶梯是否具体可见（1–3 章小兑现/硬钩 → 8–12 章中局翻盘 → 20–30 章第一大高潮）？\n'
        '4. `volume_causal_chain`：各卷是否用“上一卷的赢=下一卷的祸根或门票”紧咬，而非彼此孤立的换图复读机？\n'
        '5. `drive_and_combo_fit`：主驱动轴（5选1）、结局基调、金手指边界与所选流派组合是否自洽不串味？\n'
        '若 5 项均 ≥3 且无致命硬伤，判 `"pass"`；否则判 `"rework_outline"`，在 `weaknesses` 指出具体漏洞并在 `surgical_upgrade` 给出定向补强指令。\n'
        '只输出一个合法 JSON 对象：{"verdict":"pass|rework_outline","scores":{"high_concept_hook":4,"deadlock_solidity":4,'
        '"first_30_payoff":4,"volume_causal_chain":4,"drive_and_combo_fit":4},"weaknesses":[],"surgical_upgrade":""}。'
    )


def build_volume_blueprint_stress_test_prompt(paradigm: dict[str, Any] | None = None) -> str:
    """Step 3.5 optional editorial stress-test prompt for volume_outline + first-batch chapter outlines (3A+3B)."""
    p = paradigm or PARADIGMS['P1']
    return (
        f"你是挑剔的网文卷纲主编，正在为【{p.get('id')}·{p.get('name')}】执行【第 3.5 步：本卷五拍弧线与首批逐章详纲压力测试】。\n"
        '用 5 条硬标准审核候选卷纲与前 8 章章纲（1–5 分）：\n'
        '1. `five_beat_arc`：本卷阶段是否形成“入局→吃亏攒牌→中段小高潮→反扑压谷底→卷末爆发余震”的因果咬合，绝非“然后”拼盘？\n'
        '2. `clock_and_foreshadow_hit`：2C 建好的反派阴谋链/NPC自主时钟与主伏笔三拍是否真撞进阶段与章节里？\n'
        '3. `concrete_chapter_events`：每章 `event_progression` 是否写实具体物件/筹码/招式/谈话结果，零“展开激烈交锋/略占上风”空心总结？\n'
        '4. `tension_breathing`：张弛章型是否合理轮换（紧戏后配缓冲收获，无连续 4+ 章单一强度疲劳）？\n'
        '5. `golden_three_chapters`：第 1–3 章是否按本范式立住卖点、切身阻碍与真实追更钩子？\n'
        '若 5 项均 ≥3 且无致命硬伤，判 `"pass"`；否则判 `"rework_volume"`，在 `weaknesses` 指明具体章号/阶段并在 `surgical_upgrade` 给定向改法。\n'
        '只输出一个合法 JSON 对象：{"verdict":"pass|rework_volume","scores":{"five_beat_arc":4,"clock_and_foreshadow_hit":4,'
        '"concrete_chapter_events":4,"tension_breathing":4,"golden_three_chapters":4},"weaknesses":[],"surgical_upgrade":""}。'
    )


def get_camera_recipe_for_stage(
    step_id: str,
    paradigm_id: str = 'P1',
    stage_engine_id: str = '',
    *,
    narrative_person: str = '',
) -> str:
    """Dual-routed camera & cast-tier recipe by (step consumer × paradigm × stage_engine × narrative_person).

    Ensures solo training/farming, mystery, romance, and grand public-crowd scenes each get
    their own tailored camera operating grammar instead of forcing one template everywhere.
    """
    st = str(step_id or '').strip().lower()
    pid = str(paradigm_id or 'P1').strip().upper()
    se = str(stage_engine_id or '').strip().upper()
    np_lock = str(narrative_person or '').strip().lower()

    if st in ('step1', 'book_outline', '1a', '1b'):
        return (
            '【书纲级主线与矛盾底盘】主角须有清晰可见的自身主线、实力基线与底牌升级路径，让读者随时知道主角凭什么破局；'
            '全书阻力与对手须从名额资源、世道规矩或真实前因里长出，不无缘无故硬造降智反派；各卷自然交替独处摸索、暗流交锋与大场面群像，不千篇一律。'
        )
    if st in ('step2', 'story_cards', '2b'):
        return (
            '【人物戏份与内心笔墨分层】按重要度区分人物承载的笔墨：L1 主角享有完整的行动与内心推演空间；'
            'L2 核心重要人物（`core`：与主角有深层因果的挚友、宿敌、师长或伴侣）在合适节点可展现真实立场与表里反差；'
            'L3 功能配角（`supporting`：经办、引路或局部竞争者）主要通过当下公开言行与利益反应立住。为主要角色留 1 处易辨识的特征，为主角写清当下实在的实力与底牌进度。'
        )
    if st in ('2a', '2c'):
        return ''
    if st in ('step3', 'volume_outline', '3a', '3b'):
        return (
            '【卷纲级戏型与详略分流】按各章实际戏型交替安排推进重心，不把同一种场面套路硬塞进所有章：'
            '① 公开比试、博弈或多人交锋章侧重全局局势、详略变速与各方反应；'
            '② 主角独处钻研、实验底牌或破境休整章侧重具体实事推演与内心变化；'
            '③ 悬疑探查或暗流试探章侧重观察发现、线索错位与多方知情落差。'
        )

    if st in ('step6', 'review_and_update', 'review'):
        if np_lock in ('third_limited', 'first'):
            return (f'【本场视角锁定 · 严格单视角限知（{np_lock}）】辨别角色的猜测和作者直接宣布的事实。'
                    '确有越界才指出人物不可能知道什么；场内原可看见听见的事，无需补写他如何转头、侧耳或察觉。')
        return ('【本场视角核验】按章卡授权判断读者此刻跟着谁，保护获准的核心人物视角。'
                '只有误入未授权内心或把未知写成确定结果时，才要求调整知情边界。')

    # The director's camera choices follow the actual scene and viewpoint.
    if np_lock in ('third_limited', 'first'):
        recipe = (
            f'【本场视角锁定 · 严格单视角限知（{np_lock}）】全场紧贴视角人物的眼耳感官观察与内心起伏：'
            '环境异动、对手破绽、撤退与物件发现均须由视角人物亲眼看到或亲耳听到自然呈出，'
            '避开上帝视角宣布视角外结果或切入对手/配角内心。'
        )
        return recipe

    # Step 4 / Step 6: tailor strictly to THIS chapter's paradigm × stage_engine!
    if se == 'SE_MYSTERY_CASE' or pid == 'P5':
        recipe = (
            '【本戏型镜头走法 · 悬疑查案/严格限知】优先用 `third_limited` 单视角；'
            '用“主角个人宏观扫描（主动扫视→一句关键人抓眼特征与反差站位→顺视线捕他方眼神情报）”代替静态外貌描写；'
            '移动走位用移镜头跟拍，物证异变只落核心结果不慢放，不越界偷写他人内心。'
        )
    elif se == 'SE_RELATIONSHIP_PULL' or pid in ('P7', 'P8'):
        recipe = (
            '【本戏型镜头走法 · 关系拉扯/古言女频】可用 `third_omniscient` 弹性第三人称；'
            '主用双人中近景过肩交锋，仅对点名授权的 L2 核心人物（爱人/宿敌/关键长辈）开 1 拍克制贴身内心镜头写“嘴上体面、心里暗涌”表里反差，切完即回归主线，不硬塞男频擂台围观。'
        )
    elif se in ('SE_ANTAGONIST_DUEL', 'SE_FACTION_CHESS'):
        recipe = (
            '【本戏型视角走法 · 公开大场面/核心交锋】推荐 `third_omniscient` 弹性第三人称；'
            '先立起热闹人群与站位层次，路人一笔带过，让功能配角先出彩炒热场子、立起标尺；主角登台或移动时视线跟着主角走，轮到主角出手时放慢写成转折；'
            '交手戏的视角跟着“谁在场、谁在看”走：主角亲自对打时始终从主角这一侧感知，不中途钻进对手心里；主角暗中旁观他人交手时跟着主角的观察位置与双方外显招式；远方重大人物交手守住单一主导视角，不两边心思来回跳。'
            '静物受击只写核心结果，不拆成多句慢放，立刻把空当让给周围人群的议论与反应；非交手的关键处，核心人物可以偶尔透出一点心念或表里反差；被点到名起身的重要人物随即开口。'
        )
    elif pid == 'P6':
        recipe = (
            '【本戏型镜头走法 · 种田经营/烟火日常】主用中景生活现场与主角贴身近景写实操进度、盘算与产出；'
            '集市/村镇热闹场面用全景一笔带活气，不强套擂台打脸模板，只在关键剧情人物出现时借主角宏观扫描一笔定位。'
        )
    else:
        # SE_LIFE_ENTRY / SE_GROWTH_EXPLORE
        recipe = (
            '【本戏型镜头走法 · 入局历练/潜修升级】按本场是独处还是群像自然选镜：'
            '独处修炼、摸索底牌与心思盘算用贴身近景写清主角实力与升级刻度；'
            '若涉公开考核/大场面则切弹性第三人称“全景热闹+配角快过炒场→移镜头跟主角→推镜头转折→静物核心结果→授权 L2 重要人物短反应→拉回全景众人议论”，点名起身必有台词；关键新人物仅在主角获取情报时用宏观扫描一句定外观与站位。'
        )

    return recipe


def get_explicit_material_specs(substep_code: str) -> tuple[tuple[str, str], ...]:
    """Return explicit `(key_prefix, use_for)` material bindings for any substep (`1A`..`5B`)."""
    return STEP_EXPLICIT_MATERIAL_SPECS.get(str(substep_code or '').strip().upper(), ())


def select_5b_specs_for_scene(
    scene_body: dict[str, Any] | None,
    *,
    limit: int = 3,
) -> tuple[tuple[str, str], ...]:
    """Route 2-3 prose-execution craft specs from the full 5B catalog matching THIS scene's dramatic mode.

    Design-layer specs (e.g. `127.9` design-to-dialogue, `127.14` macro beat quotas, `板块146`) stay in the
    catalog & upstream 2B/4B director layers so ZERO materials are deleted while Step 5B stays sharp and uncluttered.
    """
    full_map = {k: (k, u) for k, u in STEP_EXPLICIT_MATERIAL_SPECS.get('5B', ())}
    if not full_map:
        return ()

    blob_parts: list[str] = []
    if isinstance(scene_body, dict):
        for fk in ('title', 'chapter_causal_spine', 'chapter_payoff', 'goal', 'conflict', 'camera_plan', 'zoom_mode', 'stage_engine'):
            if scene_body.get(fk):
                blob_parts.append(str(scene_body[fk]))
        for sc in (scene_body.get('chapter_script') or ())[:4]:
            if isinstance(sc, dict):
                for fk in ('scene_header', 'where_and_when', 'stage_snapshot', 'action_and_natural_turn', 'camera_direction', 'dialogue_filter_result'):
                    if sc.get(fk):
                        blob_parts.append(str(sc[fk]))
                for st in (sc.get('steps') or ())[:6]:
                    if isinstance(st, dict):
                        for sfk in ('action_and_dialogue', 'action_and_response', 'pov_mind_and_reactions', 'static_change'):
                            if st.get(sfk):
                                blob_parts.append(str(st[sfk]))
    blob = ' '.join(blob_parts)

    action_hits = sum(1 for k in ('打斗', '斗法', '交手', '反杀', '突围', '破碑', '裂碑', '大比', '试力', '高潮', '斩', '搏杀', '潜行', '追兵', '演武') if k in blob)
    dialogue_hits = sum(1 for k in ('议事', '族会', '交涉', '谈判', '试探', '询问', '拜访', '定约', '对峙', '问策', '宴', '堂上', '言语', '套话', '婉拒') if k in blob)
    solo_hits = sum(1 for k in ('独处', '潜修', '修炼', '钻研', '思索', '算账', '盘算', '铺垫', '验石', '夜探', '告别', '软肋', '试桩') if k in blob)
    wide_hits = sum(1 for k in ('大场景', '远景', '全景', '坊市', '山门', '人群', '集市', '街道', '广场', '战场') if k in blob)
    close_hits = sum(1 for k in ('小场景', '近景', '特写', '暗裂', '石片', '异变', '屏息', '抉择', '压舱阀') if k in blob)

    if action_hits >= dialogue_hits and action_hits >= solo_hits and action_hits >= 1:
        picked_keys = ('127.10_设计转化为动作描写的操作规则', '板块52 感官描写', '156.5_动作审美', '板块54 语言质感轮换#快节奏场景语言')
    elif wide_hits >= 1 and close_hits >= 1:
        picked_keys = ('119.7_', '127.11_设计转化为环境描写的操作规则', '板块52 感官描写', '127.15_设计应用的创造性发挥规则')
    elif wide_hits >= 1:
        picked_keys = ('板块53 叙述距离#远距离叙述', '127.11_设计转化为环境描写的操作规则', '119.7_', '121.8_配角对话风格区分')
    elif dialogue_hits >= solo_hits and dialogue_hits >= 1:
        picked_keys = ('板块53 叙述距离#中距离叙述', '121.8_配角对话风格区分', '127.15_设计应用的创造性发挥规则', '116.6_信息释放时机控制')
    elif solo_hits >= 1 or close_hits >= 1:
        picked_keys = ('159.2_行动中思想描写', '板块52 感官描写', '127.10_设计转化为动作描写的操作规则', '113.4_叙事时间与故事时间的关系')
    else:
        picked_keys = ('127.15_设计应用的创造性发挥规则', '127.10_设计转化为动作描写的操作规则', '板块52 感官描写', '159.2_行动中思想描写')

    chosen = [full_map[k] for k in picked_keys if k in full_map]
    return tuple(chosen[: max(1, int(limit or 4))])
