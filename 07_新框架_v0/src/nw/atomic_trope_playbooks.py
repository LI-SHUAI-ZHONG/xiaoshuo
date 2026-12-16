# -*- coding: utf-8 -*-
"""Xingyue-Style 4-Layer Atomic Type (40/40) x Trope (42/42) x Curated Combo (40/40) Playbook Engine.

Solves two structural gaps without brute-forcing thousands of static combo documents:
1. Every single one of the 40 `ATOMIC_TYPES` (26 genres + 5 opening premises + 9 world backdrops)
   and 42 `TROPES` in `nw.studio.combo_taxonomy` has a lean, executable Xingyue craft micro-card
   (~120-160 chars) covering world rules, opening entry, volume ladder, core loop, payoff formula,
   and poison/anti-drift redlines.
2. All 40 `CURATED_TROPE_COMBOS` have explicit multi-trope synergy rules, while any arbitrary
   free combination among the 4,830+ valid cascading combos dynamically assembles its exact
   `main_type + sub_types/premises + tropes + channel` micro-cards (~450-700 chars total) and
   instructs Step 1A to lock a book-specific `combo_design_blueprint`, `story_drive_mode` (5 axes),
   and `ending_tone` (HE/BE/OE) that cascade cleanly down Steps 1B -> 2 -> 3 -> 4 -> 6A.

Strict Step 5A Protection:
  `assemble_combo_design_block('step5', ...)` ALWAYS returns `''` so Step 5A prose drafting
  stays ultra-lean (<= 1,500 chars) and never gets bloated by planning cards.
"""
from __future__ import annotations

from typing import Any


# ══════════════════════════════════════════════════════════════════════════════
# 1. FIVE STORY DRIVE MODES (全品类五档叙事驱动轴 + 防中途偷换主轴红线)
# ══════════════════════════════════════════════════════════════════════════════

STORY_DRIVE_MODES: dict[str, dict[str, str]] = {
    'plot_driven': {
        'id': 'plot_driven',
        'label': '剧情流（外部目标与危机推进）',
        'definition': '靠明确外部目标→遇阻/危机→筹码破局→进入新局面的因果循环推动故事。',
        'emotion_role': '情绪（不甘、愤怒、野心）只作为确立目标的起点与爽点钩子，必须服从事件与利害逻辑。',
        'redline': '严禁中途放弃主线目标变成无缘无故的发疯宣泄，或为水字数脱离主线硬插无关日常。',
    },
    'emotion_driven': {
        'id': 'emotion_driven',
        'label': '情绪流（人物心境转变与情绪宣泄推进）',
        'definition': '靠主角遭遇刺激后的心境翻转、性格张扬或彻底觉醒驱动选择，由人物状态决定剧情走向。',
        'emotion_role': '情绪压抑→爆发释放→人物姿态不可逆升级是全书核心引擎，行动必须忠于主角当下的心气。',
        'redline': '绝对禁止中途精分混用：前期立住“小人得志/绝不原谅/彻底清醒”的张扬逻辑，后期绝不能突然转成圣母原谅或苦大仇深拯救世界。',
    },
    'romance_driven': {
        'id': 'romance_driven',
        'label': '感情流（双人关系位移与情感拉扯推进）',
        'definition': '以核心 CP 的信任光谱、防线松动、双向选择与关系进阶为主轴，外部事件负责制造两人共处与抉择压力。',
        'emotion_role': '每次事件落点必须让至少一方修正对另一方的看法或改写两人距离，双方均保持独立主体性。',
        'redline': '严禁脱离具体事件空谈恋爱或油腻降智；也不可后半程突然抛弃感情主轴变成纯事业流水账。',
    },
    'mystery_rule_driven': {
        'id': 'mystery_rule_driven',
        'label': '谜题/规则推演流（线索逻辑与规则漏洞推进）',
        'definition': '靠具体物证偏差、致命守则矛盾、排除法推理与信息差反转推动故事步步逼近真相。',
        'emotion_role': '紧张感来自信息不对称与倒计时压强，而非廉价一惊一乍或主角拍脑袋猜中。',
        'redline': '严禁前期走严谨推理/规则解谜、后期突然改成唯心爆种或纯战力平推，彻底破坏公平解谜契约。',
    },
    'slice_living_driven': {
        'id': 'slice_living_driven',
        'label': '烟火日常与经营流（生活复利与群像成长推进）',
        'definition': '靠扎根具体时代与生计的小目标积累、手艺/产业复利、邻里亲情与群像温暖推进故事。',
        'emotion_role': '看点在“日子越过越好、人情越处越真”的获得感与生活反差，起伏温和而扎实。',
        'redline': '严禁强套短剧灭门/黑衣人夜袭/全员阴暗藏奸来强造强冲突，破坏作品原本的烟火呼吸感。',
    },
}

ENDING_TONES: dict[str, str] = {
    'HE': 'HE（大势落定/圆满破局/有情人终成眷属，核心遗憾得到弥补或妥善安放）',
    'BE': 'BE（宿命悲壮/惨胜或不可逆离别，须从开篇伏笔与人物性格里合理长出，绝不临时机械发刀）',
    'OE': 'OE（留白远行/新局初启/余韵未尽，核心主线矛盾必须收口，只把远方新舞台留给读者想象）',
}


# ══════════════════════════════════════════════════════════════════════════════
# 2. ALL 40 ATOMIC TYPE XINGYUE MICRO-CARDS (26 Genres + 5 Premises + 9 Settings)
# ══════════════════════════════════════════════════════════════════════════════

ATOMIC_TYPE_PLAYBOOKS: dict[str, dict[str, Any]] = {
    # --- Core Fantasy / Eastern Supernatural (4) ---
    'AT_XUANHUAN': {
        'name': '玄幻', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '力量境界、血脉/法则门槛与稀缺天材地宝构成硬秩序，越阶必付筹码或代价。',
        'opening_entry': '从主角切身处境（测脉、欠债、宗族排挤或险境求生）直切力量规则与第一块跳板。',
        'volume_ladder': '小城/外门立足 → 秘境/大比抢筹码 → 州域势力洗牌 → 跨界触碰顶级法则。',
        'anti_drift': '严禁前两卷写爆全书战力天花板；禁现代职场/网络热梗词串味。',
    },
    'AT_XIANXIA': {
        'name': '仙侠', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '灵气、寿元、宗门法度、丹器阵符与因果劫数构成修真现实账本，资源稀缺且不可白得。',
        'opening_entry': '立足凡俗出身或低阶散修/外门生计，让修仙门槛与世态冷暖在具体办事中显出来。',
        'volume_ladder': '引气求存与立身手艺 → 筑基破局与宗门暗流 → 金丹立威与域外博弈 → 问道长生。',
        'anti_drift': '严禁写成满口现代爽剧台词的换皮都市打脸；不单开段落背诵百年门派百科。',
    },
    'AT_QIHUAN': {
        'name': '奇幻', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '魔法/契约/神术/种族协定各有清晰施法媒介、等价代价与信仰/领主制度约束。',
        'opening_entry': '用一次具体施法异常、契约异动或跨种族委托把异界法则与生活质感一次立住。',
        'volume_ladder': '边境学徒/佣兵破冰 → 领地/学院试炼 → 教会/王国格局震荡 → 纪元秘密揭晓。',
        'anti_drift': '严禁混入炼气筑基、灵石丹田等东方仙侠术语，也禁过度堆砌拗口译制腔人名。',
    },
    'AT_WUXIA': {
        'name': '武侠', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '内力招式、轻功暗器、门派规矩、镖局绿林与官府掣肘构成江湖秩序，刀剑见血有肉身极限。',
        'opening_entry': '从客栈风波、押镖截杀、师门旧债或一道江湖令切入，三笔立出恩怨与义气。',
        'volume_ladder': '初涉江湖偿旧债 → 追查秘辛破连环局 → 门派纷争与侠义抉择 → 宗师论剑或归隐。',
        'anti_drift': '严禁混入灵气、法宝、修仙境界与神识飞剑；武打写实招式破绽与呼吸气口。',
    },
    # --- Core Realistic / Urban / Romance / History / War (6) ---
    'AT_DUSHI': {
        'name': '都市', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': True,
        'world_rule': '现实账本（资金、股权、合同、人脉、舆论、法律红线）决定胜负，每步博弈皆有现实代价。',
        'opening_entry': '把主角直接扔进具体都市现实压强里（账单、竞标、解约、相亲尴尬或行业封杀）。',
        'volume_ladder': '解决生存危机立第一桶金 → 切入行业核心牌桌 → 资本/口碑正面交锋 → 重塑行业格局。',
        'anti_drift': '严禁出现无视法律/常识的悬浮全能装逼，禁混入古风奏折腔或超自然灵气词。',
    },
    'AT_YANQING': {
        'name': '言情', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '核心看点是双人关系光谱（戒备→试探→失衡→交心→并肩）与现实/身份阻力共同拉扯。',
        'opening_entry': '第一场就把两人放进必须互动或利益纠葛的活现场，用称呼分寸与反差立住张力。',
        'volume_ladder': '初遇错位/条件绑定 → 共事试探心动破防 → 立场/旧事冲击考验 → 双向奔赴定局。',
        'anti_drift': '严禁把女主/男主写空心工具人；严禁脱离事件堆砌油腻壁咚与土味情话。',
    },
    'AT_GUDAI': {
        'name': '古代', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '宗法礼制、户籍路引、士农工商阶层、交通通信时延与家族名声构成古代硬约束。',
        'opening_entry': '用具体生计、礼数规矩或家宅/地方变故带出时代质感，不背诵朝代地理志。',
        'volume_ladder': '安身立命站稳脚跟 → 借制度缝隙积攒家底/声望 → 卷入州府/宗族大局 → 阶层跃迁。',
        'anti_drift': '严禁混入现代职场术语、网络热词、科学名词或无视礼法阶层的现代平等对话。',
    },
    'AT_LISHI': {
        'name': '历史', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '真实历史时间线、财政赋税、军政官制、粮道后勤与派系制衡构成不可逾越的硬框架。',
        'opening_entry': '切入具体历史节点的切身危机（征兵、灾荒、党争牵连或地方困局），先活下来再谋势。',
        'volume_ladder': '地方实务立信 → 改制筹粮聚班底 → 朝堂/战局扭转乾坤 → 改写时代走向。',
        'anti_drift': '严禁现代价值观说教或无后勤常识的百万大军瞬移；严禁玄幻神通乱入。',
    },
    'AT_ZHANZHENG': {
        'name': '战争', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '兵力对比、地形天候、补给线、士气纪律与情报真伪决定战场生死，胜利必付伤亡代价。',
        'opening_entry': '直接切入一次具体遭遇战、守城缺粮、侦察突围或军令两难，立住战场压迫感。',
        'volume_ladder': '小队/局部死地求生 → 战术破局立军功 → 战役级多线协同 → 战略决胜与战后秩序。',
        'anti_drift': '严禁个人无双割草无视阵型后勤；古代战严禁现代热兵器词，现代战严禁古风腔。',
    },
    'AT_JUNSHI': {
        'name': '军事', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '现代指挥链、单兵装备性能、火力协同、通信静默、交战规则与纪律红线为硬骨架。',
        'opening_entry': '从高强度演习对抗、边境特情、装备实测或撤侨险境切入，三句立出专业军味。',
        'volume_ladder': '新兵/基层锤炼 → 专项任务实战检验 → 合成化/跨军种协同破局 → 重大危机定海。',
        'anti_drift': '严禁违反基本军事常识与纪律底线；禁把特种行动写成玄幻超能力。',
    },
    # --- Sci-Fi / Apocalypse / Mystery / Game / Sport (10) ---
    'AT_KEHUAN': {
        'name': '科幻', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '核心技术假设须自洽且带工程极限（能耗、光速延迟、算力、生态闭环），问题靠科学推演解。',
        'opening_entry': '用一个可量化的异常读数、失控实验或近未来民生切口，将宏大设定落到微观体温上。',
        'volume_ladder': '发现异常局部验证 → 技术突破引发利益博弈 → 文明/生态级危机应对 → 认知升维。',
        'anti_drift': '严禁套科幻皮写唯心修仙；技术名词只在推动决策时解释其“能做什么、怕什么”。',
    },
    'AT_MOSHI': {
        'name': '末世', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '净水、食物、药品、能源、温度与避难所安全边界构成冷酷生存账本，人性在稀缺中显形。',
        'opening_entry': '立足灾变前倒计时或灾变首日具体缺口（停电断水、邻居敲门、搜寻药品），直给压迫感。',
        'volume_ladder': '独善其身建安全屋 → 搜寻关键物资集结靠谱队友 → 避难所秩序立规 → 追查灾变源头。',
        'anti_drift': '严禁圣母降智放毒蛇进门，也禁无逻辑滥杀；所有物资消耗与补给必须对得上账。',
    },
    'AT_SAIBO': {
        'name': '赛博朋克', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '高科技低生活：巨企垄断、义体排异/赛博精神病代价、数据黑市与底层街区阶层撕裂。',
        'opening_entry': '从一单高危黑市委托、义体欠费锁机或数据窃取露馅切入，霓虹冷雨映照底层求生。',
        'volume_ladder': '街区接单还债保命 → 撞破巨企实验/黑幕 → 游走帮派与公司夹缝反制 → 撕开高墙。',
        'anti_drift': '严禁只贴“霓虹、机械臂”标签却写普通都市甜宠；义体升级必须伴随人性或维护代价。',
    },
    'AT_XUANYI': {
        'name': '悬疑', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '三层信息差（读者/主角/知情者）+ 可验证物证矛盾 + 紧迫时间刻度构成悬念引擎。',
        'opening_entry': '第一场就摆出一个无法用常识解释的具体反常（错位时间、多出的人、矛盾证词）。',
        'volume_ladder': '表层怪事立钩 → 顺藤摸瓜撞破伪证 → 每次揭开一半真相反而逼出更深危机 → 终局拼图。',
        'anti_drift': '严禁靠角色刻意隐瞒基础信息装神弄鬼，严禁提前泄底或靠未铺垫人物机械解谜。',
    },
    'AT_TUILI': {
        'name': '推理', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '公平线索契约：不在场证明、物理诡计、时间线与动机链必须向读者明牌投放、逻辑闭环。',
        'opening_entry': '快速进入案发现场或密室/连环疑云，第一时间锁定嫌疑圈与核心不可能之处。',
        'volume_ladder': '现场勘查立谜面 → 逐一击破伪证与误导 → 核心盲点翻转 → 公开复盘锁死真凶。',
        'anti_drift': '严禁隐藏关键物证最后空降神探猜测；严禁用灵异/超能力破坏本格逻辑契约。',
    },
    'AT_LINGYI': {
        'name': '灵异', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '民俗禁忌、诡异触发条件、镇物代价与日常裂缝中的异样感构成灵异规则，不可硬拼蛮力。',
        'opening_entry': '在极其熟悉的日常场景（老宅、夜班车、丧事、旧物）里塞进一处细思极恐的违和。',
        'volume_ladder': '误触禁忌险境求生 → 摸清诡异规律与保命手艺 → 串联背后因果旧怨 → 镇压或渡劫。',
        'anti_drift': '严禁把灵异写成高武玄幻互相放光波对轰；留白与未知感比血腥堆砌更有压迫力。',
    },
    'AT_KONGBU': {
        'name': '恐怖', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '封闭空间、信息剥夺、感官不可靠、队友信任崩塌与步步逼近的致命威胁构成窒息张力。',
        'opening_entry': '迅速收紧退路（封山、停电、迷雾、失联），用一个细微反常打破安全感。',
        'volume_ladder': '安全假象破裂 → 减员/试错摸索生路 → 信任危机与极限抉择 → 惨胜逃生留余悸。',
        'anti_drift': '严禁靠无脑血腥恶心词替代心理恐惧（守平台内容红线），禁中途画风突变成轻松搞笑。',
    },
    'AT_YOUXI': {
        'name': '游戏', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': True,
        'world_rule': '职业机制、副本机制、数值收益、装备词条、公会生态与版本信息差是核心杠杆。',
        'opening_entry': '用一次机制首杀、隐藏任务触发、冷门流派破局或现实经济绑定切入，直给玩法爽感。',
        'volume_ladder': '新手村抢首杀/核心机制 → 副本竞速与公会博弈 → 大型资料片/跨服争霸 → 改写版本/现实交汇。',
        'anti_drift': '严禁刷屏粘贴大段枯燥属性面板水字数；数值必须服务于具体战术与局面反转。',
    },
    'AT_DIANJING': {
        'name': '电竞', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': True,
        'world_rule': '版本 BP 博弈、团战视野/运营节奏、选手手伤与心态状态、战队舆论与转会合同是核心舞台。',
        'opening_entry': '从一场高能 Rank 撞车、试训压哨翻盘、冷板凳临危受命或质疑风波切入，立住操作辨识度。',
        'volume_ladder': '青训/替补争首发 → 团队磨合破版本困局 → 季后赛强敌博弈 → 世界赛巅峰决战。',
        'anti_drift': '严禁不懂装懂胡编违背竞技公平的作弊外挂；比赛描写重关键决策与视角切换，不报流水账。',
    },
    'AT_TIYU': {
        'name': '体育', 'kind': 'genre', 'secret_mode': 'light', 'short_drama_escalation': True,
        'world_rule': '体能瓶颈、技术动作打磨、伤病风险、临场战术调整、队内竞争与联赛积分是硬骨架。',
        'opening_entry': '切入一次决定命运的体测、替补登场最后两分钟或被看衰的选拔赛，用汗水与瞬时判断立人。',
        'volume_ladder': '弥补短板拿主力位置 → 地区/联赛连克劲敌 → 伤病/低谷突破心魔 → 国际大赛夺魁。',
        'anti_drift': '严禁写成修仙超能力踢球打球；训练与伤痛须有真实体育质感与团队化学反应。',
    },
    # --- Youth / Era / Career / Anime / Fanfic / Multiverse (6) ---
    'AT_XIAOYUAN': {
        'name': '青春校园', 'kind': 'genre', 'secret_mode': 'light', 'short_drama_escalation': False,
        'world_rule': '成绩排位、社团/竞赛、家庭期待、青春期自尊与同窗暗恋/友谊构成真实校园场域。',
        'opening_entry': '用开学分班、考场风波、竞赛组队或雨天教室的一次错位照面立住少年气。',
        'volume_ladder': '打破初见偏见建立羁绊 → 共同面对学业/竞赛/家庭坎 → 青春阵痛与成长抉择 → 奔赴未来。',
        'anti_drift': '严禁强塞成年黑帮/百亿商战破坏校园真实感；严禁给中学生硬塞阴暗致命把柄。',
    },
    'AT_NIANDAI': {
        'name': '年代现实', 'kind': 'genre', 'secret_mode': 'light', 'short_drama_escalation': False,
        'world_rule': '特定年代的票证制度、厂矿/乡村结构、改革开放政策窗口、邻里人情与物质匮乏是真实底色。',
        'opening_entry': '从一顿具体饭食、一份工分/工资账、一桩婚事或一次政策风口切入，瞬间拉回年代烟火。',
        'volume_ladder': '解决温饱改善家计 → 踩准时代风口办作坊/考大学 → 抵御流言与旧观念 → 借势腾飞成家立业。',
        'anti_drift': '严禁出现穿越时空的现代器物与网红词；发家致富必须符合当年政策与物资条件。',
    },
    'AT_ZHICHANG': {
        'name': '职场', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': True,
        'world_rule': 'KPI 考核、汇报线、预算审批、甩锅与抢功、行业专业度与客户关系决定职场升沉。',
        'opening_entry': '直接切入一次真实职场险局（背黑锅、临危接烂尾项目、竞标比稿或空降上司施压）。',
        'volume_ladder': '拿硬业绩站稳岗位 → 拆解办公室派系暗算带团队 → 攻克核心大客户/大项目 → 晋升核心层或创业。',
        'anti_drift': '严禁把专业职场写成小学生吵架或全靠霸总一键清场；破局必须靠真实专业手段与留痕证据。',
    },
    'AT_ERCIYUAN': {
        'name': '二次元', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '高辨识度角色萌点/反差、轻快吐槽节奏、独特异能/日常社团设定与燃/治愈情绪切换。',
        'opening_entry': '用极高辨识度的第一眼反差事件或鲜明互动对白快速立住人设与轻快调性。',
        'volume_ladder': '日常互动集结伙伴 → 异能/事件暗线浮现 → 伙伴羁绊高燃爆发 → 回归日常留新伏笔。',
        'anti_drift': '严禁把二次元写得苦大仇深像厚重历史正剧，也禁堆砌生硬日语直译腔。',
    },
    'AT_TONGREN': {
        'name': '同人', 'kind': 'genre', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '严守原著世界观底层规则、时间线节点与原著角色灵魂不 OOC，看点在“蝴蝶效应改写遗憾”。',
        'opening_entry': '第一时间锚定原著具体时间节点与主角身份定位，亮出主角带来的第一个微小变量。',
        'volume_ladder': '贴合原著前期站稳脚跟 → 关键名场面介入改写意难平 → 蝴蝶效应引出原创高潮 → 补全终局。',
        'anti_drift': '严禁大段抄录原著剧情流水账；严禁为抬高主角强行降智丑化原著高人气角色。',
    },
    'AT_ZHUTIAN': {
        'name': '诸天无限', 'kind': 'genre', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '多世界穿梭条件、力量体系换算规则、主世界锚点与可带走的永久资产构成跨界秩序。',
        'opening_entry': '快速锚定首个穿越世界的核心任务/生存险境，并明确“本界带走什么能反哺主线”。',
        'volume_ladder': '单世界低危试水攒首桶筹码 → 跨体系融合借力破局 → 多界伏笔汇流反哺主世界 → 诸天布局。',
        'anti_drift': '严禁把每个世界写成毫无关联的孤立短篇；每次换图必须结算永久带走的能力/人脉/代价。',
    },
    # --- 5 Opening Premises (kind='premise': 穿越 / 重生 / 穿书 / 快穿 / 系统) ---
    'AT_CHUANYUE': {
        'name': '穿越', 'kind': 'premise', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '核心杠杆是“跨世界/跨时代认知差”，但必须受限于本地材料、身份权限与语言礼俗（防被当妖孽）。',
        'opening_entry': '从醒来/落地后立刻要应付的眼前麻烦切入，用第一手感官撞出“原身处境 + 异界落差”，不照镜子背百科。',
        'volume_ladder': '隐藏来历保命立足 → 用恰当伪装释放第一项降维本事 → 改变局部生态引来大势力注意 → 融入并重塑新世界。',
        'anti_drift': '严禁开局无条件手搓高科技无视供应链，也禁三天后彻底忘掉穿越者思维变成普通土著。',
    },
    'AT_CHONGSHENG': {
        'name': '重生', 'kind': 'premise', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '核心杠杆是“前世记忆先知 + 情绪遗憾/血海深仇”，但主角每次改写都会引发蝴蝶效应导致后半程先知失效。',
        'opening_entry': '卡在命运分岔口前夕（惨祸未生、错付未成或风口刚起），第一行动立刻改掉前世致命蠢选择。',
        'volume_ladder': '抢先避坑/截胡先机 → 清算前世隐蔽仇敌或弥补至亲遗憾 → 蝴蝶效应逼出前世未见的新变数 → 凭真本事定终局。',
        'anti_drift': '严禁前世记忆变成万能剧透机让全书毫无悬念；必须设计“记忆偏差/蝴蝶效应失控”制造新张力。',
    },
    'AT_CHUANSHU': {
        'name': '穿书', 'kind': 'premise', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '核心杠杆是“知晓原著人物结局与剧本走向”，核心阻力是人物并非纸片人（活人反应偏离原著）或炮灰身份困境。',
        'opening_entry': '直接落在原著关键作死节点前（如刚要欺负未来大佬、刚要签错婚约），立刻反其道而行破局。',
        'volume_ladder': '摆脱原著炮灰/恶毒配角死局 → 发现原著隐藏真相与人物真实一面 → 原剧情彻底脱轨 → 走出自己的命运线。',
        'anti_drift': '严禁不停用上帝视角吐槽“原著人设崩了”出戏；原著人物必须是有独立思想的活人而非提线木偶。',
    },
    'AT_KUAICHUAN': {
        'name': '快穿', 'kind': 'premise', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '双层结构：单世界 15–30 章高密度闭环（原主遗愿/逆袭任务）+ 跨世界宿主主线（记忆/积分/真身/宿敌或切片男主）。',
        'opening_entry': '每个新世界前两章必须光速交付“原主死局 + 核心任务 + 首个反制动作”，绝不拖泥带水。',
        'volume_ladder': '小世界一爽快破局立人设 → 小世界二换题材反差防疲劳 → 跨世界暗线碎片浮现 → 主世界终局清算。',
        'anti_drift': '严禁连续两个小世界复用同一套打脸套路；小世界之间必须有清晰的宿主成长与主线暗钩串联。',
    },
    'AT_XITONG': {
        'name': '系统', 'kind': 'premise', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '系统必须有清晰触发条件、奖励边界与成本/暴露约束，它只做杠杆与放大器，真正做决策的是主角本人。',
        'opening_entry': '先立住主角眼下真困局，再让系统给出第一项“有门槛但回报惊人”的触发机制，现场验效。',
        'volume_ladder': '摸清系统规则薅出第一波质变 → 利用规则缝隙超额完成高难任务 → 系统升级/背后来历露端倪 → 超越工具依赖。',
        'anti_drift': '严禁主角变成“系统发布任务→机械照做领奖”的提线木偶；禁频繁刷屏大段系统弹窗打断叙事流。',
    },
    # --- 9 World Backdrops (kind='setting') ---
    'AT_YISHI': {
        'name': '异世大陆', 'kind': 'setting', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '多族/多国地理版图、独特生态物产与本土修炼/职业体系决定冒险尺度，远期地图留锚点不提前灌水。',
        'opening_entry': '从主角脚下这座边城/小镇的奇异风物与生计规矩落笔，以小见大显异世风貌。',
        'volume_ladder': '边境小镇/领地求生 → 跨区域商路/秘境历练 → 大陆帝国与异族格局洗牌。',
        'anti_drift': '严禁开篇倒八百字大陆编年史与地图百科；异界地名保持好读易记。',
    },
    'AT_DONGFANG_XH': {
        'name': '东方玄幻', 'kind': 'setting', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '武道/玄气大境界、宗族圣地、秘境古迹与气运天骄并起，讲究大气磅礴的破境与登顶感。',
        'opening_entry': '立足宗族比试、边境危城或秘境异象，三笔立出力量差距与少年破局锋芒。',
        'volume_ladder': '宗族/边郡扬名 → 古迹机缘破境 → 圣地天骄争锋 → 镇压一域问鼎绝巅。',
        'anti_drift': '严禁无限换地图重复“被小喽啰嘲讽→亮境界秒杀”单一循环。',
    },
    'AT_GAOWU': {
        'name': '高武', 'kind': 'setting', 'secret_mode': 'optional', 'short_drama_escalation': True,
        'world_rule': '现代/近未来社会叠加气血武道体系：武考分数、异兽防线、武馆资源与联邦学府构成双轨秩序。',
        'opening_entry': '从气血检测、武考倒计时、凶兽袭城或家境买不起淬体药切入，现实压强与武道热血齐发。',
        'volume_ladder': '突破气血考入名校 → 荒野/地窟实战赚积分 → 军武/学府大比扬名 → 镇守人族防线。',
        'anti_drift': '严禁写成古代仙侠飞升腔；保持现代社会节奏与硬桥硬马的武道肉身爽感。',
    },
    'AT_GUDIAN_XX': {
        'name': '古典修仙', 'kind': 'setting', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '炼气筑基金丹元婴长线阶梯、坊市灵石经济、宗门师徒因果与大道孤寂构成古典韵味。',
        'opening_entry': '以山村启蒙、杂役谋生或坊市淘货起笔，用日常细节透出仙凡殊途的敬畏感。',
        'volume_ladder': '凡俗入仙门 → 外门/散修攒灵石破境 → 秘境夺机缘结丹 → 域外寻道长生。',
        'anti_drift': '严禁网游化数据弹窗或现代口水梗；修仙语感清简克制，重机缘与道心。',
    },
    'AT_JIAKONG': {
        'name': '架空朝代', 'kind': 'setting', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '自建官制、勋贵/科举双轨、盐铁赋税与边患格局须前后自洽，既免考据枷锁又有真实制度肌理。',
        'opening_entry': '借一件具体公文、赋税、宗族规矩或边关急报亮出本朝特色制度，绝不空写假古风。',
        'volume_ladder': '基层/家族立足 → 借朝局缝隙借势上位 → 牵动朝野势力重排 → 定鼎乾坤。',
        'anti_drift': '严禁官职名号前后打架、礼制忽严忽松；禁混入现代制度名词。',
    },
    'AT_GONGTING': {
        'name': '宫廷', 'kind': 'setting', 'secret_mode': 'required', 'short_drama_escalation': False,
        'world_rule': '圣意莫测、位份仪制、内务府份例、太后/前朝外戚联动构成深宫生存网，一言一行皆有耳目。',
        'opening_entry': '从选秀入宫、份例克扣、请安试探或一道赏赐背后的暗箭切入，字字藏锋。',
        'volume_ladder': '冷遇/低位保命立脚 → 摸清派系借势反制 → 关联前朝大局升位掌权 → 稳坐中宫或脱身。',
        'anti_drift': '严禁把深宫写成无视君威尊卑的街市骂战；体面礼数下的暗涌比撒泼高级十倍。',
    },
    'AT_HAOMEN': {
        'name': '豪门', 'kind': 'setting', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '家族信托、股权继承、商业联姻、圈层口碑与晚宴体面构成豪门真实筹码，绝不只是炫富。',
        'opening_entry': '从遗产宣读、订婚宴难堪、股份剥离或豪门家宴站队切入，立出金钱背后的权力落差。',
        'volume_ladder': '拿回核心筹码或独立立业 → 撕破虚伪亲情/联姻面具 → 董事会/圈层实证翻盘 → 掌控话语权。',
        'anti_drift': '严禁土味炫富（“天凉王破”“一秒买下整条街”）；豪门压迫感来自体面礼貌里的冷酷算计。',
    },
    'AT_YULEQUAN': {
        'name': '娱乐圈', 'kind': 'setting', 'secret_mode': 'required', 'short_drama_escalation': True,
        'world_rule': '作品实力（演技/唱功）、热搜舆论反转、经纪合约、资方选角与粉丝生态构成核心战场。',
        'opening_entry': '从黑料全网群嘲、综艺剪辑陷害、解约违约金或试镜被抢角切入，现场靠真业务能力炸场。',
        'volume_ladder': '靠直播/试镜实绩扭转黑红口碑 → 爆款作品立稳咖位 → 拆解对家资本做局 → 影后/顶流或掌资本。',
        'anti_drift': '严禁只靠热搜评论区水字数（弹幕/评论点到即止）；打脸必须靠过硬作品片段与实锤证据。',
    },
    'AT_XINGJI': {
        'name': '星际', 'kind': 'setting', 'secret_mode': 'optional', 'short_drama_escalation': False,
        'world_rule': '星域航道、机甲/战舰能耗、精神力/基因等级、帝国与联邦博弈及异虫/外星威胁构成舞台。',
        'opening_entry': '从垃圾星求生、军校精神力测试异常、星舰故障迫降或边缘星走私切入，冷硬奇观与个人命运并立。',
        'volume_ladder': '边缘星破局进军校/舰队 → 联赛/前哨实战扬名 → 帝国派系与星海异变 → 决定星际文明命运。',
        'anti_drift': '严禁顶着星际名字写古代后院宅斗；星舰空间尺度与科技生活细节须时刻在线。',
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 3. ALL 42 TROPE XINGYUE PLAYBOOK CARDS (100% Exact Coverage, Zero Merging)
# ══════════════════════════════════════════════════════════════════════════════

_SHORT_DRAMA_ESCALATION_CUE = (
    '【高潮交锋四阶升级链（仅限公开打脸/摊牌高潮场启用）】'
    '权力落差（对手表面占尽优势）→ 轻视试探 → 公开压制触碰底线 → 主角亮出实证/底牌当场反击；'
    '把情绪落在可见动作与道具上（落锁、甩出单据、证据投屏、众人瞬间沉默），台词短硬不解释动机，绝不靠空洞狠话断章。'
)

TROPE_PLAYBOOKS: dict[str, dict[str, Any]] = {
    # --- 1. 成长与处境流派 (8) ---
    'TR_SHENGJI': {
        'name': '升级流', 'group': '成长与处境',
        'core_loop': '明确下一阶门槛 → 冒真风险攒资源/悟法 → 破境质变 → 凭新实力打穿旧压迫并开启更高牌桌。',
        'payoff_formula': '爽感在“前期卡关够痛 + 破境后战力/权限立竿见影见效 + 旧对手瞬间降维”。',
        'poison_redline': '禁连续灌水纯打坐水字数，禁战力数值通货膨胀导致境界失去含金量。',
        'escalation_allowed': True,
    },
    'TR_FANREN': {
        'name': '凡人流', 'group': '成长与处境',
        'core_loop': '资质平庸/资源紧缺 → 精打细算守财藏拙 → 借局部信息差与阴招/后手智斗以弱胜强 → 稳步兑现长线积累。',
        'payoff_formula': '爽感在“步步算计活下来、别人拼命他捡便宜、多年伏笔厚积薄发”，重冷峻现实感。',
        'poison_redline': '禁开局满级装逼、禁动不动当众高调打脸树敌、禁无脑圣母或突然变莽夫。',
        'escalation_allowed': False,
    },
    'TR_NIXI': {
        'name': '逆袭流', 'group': '成长与处境',
        'core_loop': '低位受压/被轻视 → 抓准关键筹码或真本事暗中蓄力 → 在关键公开场一举翻盘 → 彻底改写社会位阶。',
        'payoff_formula': '爽感在“前后处境与众人态度极端反差”，翻盘必须靠前文攒下的硬筹码而非机械降神。',
        'poison_redline': '禁前期无限窝囊受气超 5 章不反击，禁反派排队降智送脸。',
        'escalation_allowed': True,
    },
    'TR_FEICHAI': {
        'name': '废柴流', 'group': '成长与处境',
        'core_loop': '跌落谷底/遭退婚弃置 → 借奇缘或独门法门修复/另辟蹊径 → 约定期限内阶梯反超 → 彻底清算当年轻视。',
        'payoff_formula': '爽感在“曾被判死刑的天赋重新燃起，昔日高不可攀的门槛被一脚踏平”。',
        'poison_redline': '禁把“废材退婚”写完三章后就再无成长新钩子；三年之约类节点须有阶段小兑现。',
        'escalation_allowed': True,
    },
    'TR_WUDI': {
        'name': '无敌流', 'group': '成长与处境',
        'core_loop': '主角已握碾压级实力 → 冲突不在“能不能打赢”，而在信息差、旁人误判、庇护对象或规则外博弈 → 轻描淡写定乾坤。',
        'payoff_formula': '爽感在“对手费尽心机布大局，主角随手一拍即破”的举重若轻与旁人认知颠覆。',
        'poison_redline': '禁强行削弱主角智商或战力去制造假危机；禁主角碎嘴吹牛显低格调。',
        'escalation_allowed': True,
    },
    'TR_GOUDAO': {
        'name': '苟道流', 'group': '成长与处境',
        'core_loop': '感知风浪苗头 → 提前藏拙留三套退路与保命底牌 → 暗中发育/借刀杀人 → 熬死对手或绝杀不留因果。',
        'payoff_formula': '爽感在“别人卷生卷死全成炮灰，主角稳坐钓鱼台收割全场、底牌永远比对手多一层”。',
        'poison_redline': '禁写成纯缩头乌龟零剧情推进；苟是手段，每卷仍须有被动卷入或主动暗中落子的推进感。',
        'escalation_allowed': False,
    },
    'TR_MAJIA': {
        'name': '马甲流', 'group': '成长与处境',
        'core_loop': '表面弱势/平凡身份承压 → 暗中动用对应领域顶级马甲处理危机 → 关键节点逐层“半掉马→全掉马”引爆震惊。',
        'payoff_formula': '爽感在“信息差吊足胃口 + 轻视者亲眼看见崇拜的幕后大佬正是眼前人”。',
        'poison_redline': '禁马甲数量失控像报菜名、禁一章掉光所有马甲或死捂到完结都不掉；每个马甲须在对应危机里实打实起作用。',
        'escalation_allowed': True,
    },
    'TR_DANVZHU': {
        'name': '大女主', 'group': '成长与处境',
        'core_loop': '清醒认清规则与人心 → 独立聚敛财富/班底/实权 → 主动设局反客为主 → 掌控自身与全局命运。',
        'payoff_formula': '爽感在“不内耗、不依附、利害拎得清，靠自己手腕与格局步步上位”。',
        'poison_redline': '禁嘴上喊独立、一遇真危机全靠男主空降救场；感情线绝不凌驾于女主主体性之上。',
        'escalation_allowed': True,
    },
    # --- 2. 机制与玩法流派 (9) ---
    'TR_TIANFU': {
        'name': '天赋觉醒', 'group': '机制与玩法',
        'core_loop': '低估/冷门或高门槛觉醒 → 摸透天赋独特机制与非常规组合开发 → 实战越阶打穿常规认知 → 进阶/二觉解锁更高规则维度。',
        'payoff_formula': '爽感在“别人只看评级高低，主角把独门词条/天赋玩出花式破局，并伴随阶段蜕变震惊全场”。',
        'poison_redline': '禁觉醒完就变成纯数值加倍无机制乐趣，禁后期忘掉核心天赋特色沦为平庸对轰。',
        'escalation_allowed': True,
    },
    'TR_XUEMAI': {
        'name': '血脉流', 'group': '机制与玩法',
        'core_loop': '微末处境触发沉睡/微弱血脉 → 凭稀缺灵材/生死压力提纯返祖 → 解锁阶段血脉神通并牵出身世仇怨/上位族群 → 以血脉压制同源劲敌。',
        'payoff_formula': '爽感在“血脉共鸣压制傲慢上位者 + 每次返祖蜕变既涨战力又揭开一层身世谜团”。',
        'poison_redline': '禁纯靠血统高贵躺赢否定主角心性努力；血脉觉醒须伴随反噬风险、源头追杀或提纯硬门槛。',
        'escalation_allowed': True,
    },
    'TR_XITONG': {
        'name': '系统流', 'group': '机制与玩法',
        'core_loop': '现实困局触发系统机制 → 主角巧用规则与自身判断超额破局 → 兑换奖励立刻反哺现实局面 → 撬动更大目标。',
        'payoff_formula': '爽感在“清晰正反馈 + 主角反过来卡系统规则缝隙赚大头”的掌控感。',
        'poison_redline': '禁系统直接代替主角思考、禁无成本白送导致张力归零、禁系统提示音刷屏破坏文气。',
        'escalation_allowed': True,
    },
    'TR_QIANDAO': {
        'name': '签到流', 'group': '机制与玩法',
        'core_loop': '锁定高风险/高价值特殊地点 → 克服准入阻碍完成签到拿核心奖励 → 消化转化为实打实的局势筹码 → 触发更高阶打卡目标。',
        'payoff_formula': '爽感在“别人拼死争抢的禁地/名场面，主角打卡白嫖质变奖励并暗中攒成惊人底蕴”。',
        'poison_redline': '禁写原地躺平每天“叮、签到成功”的零冲突流水账；必须把签到条件绑定具体地图探索或局势变迁。',
        'escalation_allowed': False,
    },
    'TR_MONI': {
        'name': '模拟器流', 'group': '机制与玩法',
        'core_loop': '面临死局或高危抉择 → 开启推演预见惨烈未来/隐藏内鬼 → 带回关键情报或部分收益 → 现实精准避坑反杀。',
        'payoff_formula': '爽感在“模拟里死透换真相，现实中一步踩死对手命门”的先知降维打击。',
        'poison_redline': '禁把单次模拟文字写得比现实正文还长且无增量；每次模拟须有明确试错变量、冷却/次数成本与现实蝴蝶效应。',
        'escalation_allowed': False,
    },
    'TR_WUXIAN': {
        'name': '无限流', 'group': '机制与玩法',
        'core_loop': '强拉入高危规则副本 → 限时摸清通关明暗条件并防队友/NPC算计 → 险中求胜通关结算 → 带回道具技能在主空间博弈。',
        'payoff_formula': '爽感在“绝境机制破译 + 副本间休息区装备强化与队友羁绊 + 主神空间深层真相逐步逼近”。',
        'poison_redline': '禁副本之间零主线关联、禁规则随意口胡不自洽、禁每个副本结构完全复读。',
        'escalation_allowed': False,
    },
    'TR_GUITAN': {
        'name': '规则怪谈', 'group': '机制与玩法',
        'core_loop': '拿到自相矛盾的纸面守则 → 低成本试探/借他人惨剧辨别真假规则 → 发现隐藏规则与漏洞 → 利用规则反杀污染源。',
        'payoff_formula': '爽感在“寒毛直竖的诡异逻辑里，主角冷静抓出那条被忽略的文字盲点绝境翻盘”。',
        'poison_redline': '禁靠蛮力硬拆规则毁掉怪谈味；所有真假规则必须在破局前公平展示给读者。',
        'escalation_allowed': False,
    },
    'TR_YUSHOU': {
        'name': '御兽流', 'group': '机制与玩法',
        'core_loop': '发掘冷门/缺陷幼兽 → 靠独门眼光配比培育资源与训练战术 → 触发隐藏进化分支 → 人兽默契配合越阶破敌。',
        'payoff_formula': '爽感在“宠兽有鲜活脾气与成长反差，进化亮态一刻与独门组合技惊艳全场”。',
        'poison_redline': '禁把宠兽写成只会放技能的冷冰冰工具图标；每只主力宠兽须有独立性格、小毛病与成长线。',
        'escalation_allowed': True,
    },
    'TR_TANAN': {
        'name': '探案流', 'group': '机制与玩法',
        'core_loop': '接手离奇命案/连环疑案 → 勘验现场物证与拆穿证词错位 → 追查背后利益链 → 公平收网定罪并牵出长线幕后黑手。',
        'payoff_formula': '爽感在“零碎物证严丝合缝咬死真凶退路，案件背后照见世态人心与长线大局”。',
        'poison_redline': '禁凶手全靠主角嘴炮逼疯自首、禁单元案与全书主线完全割裂。',
        'escalation_allowed': False,
    },
    # --- 3. 建设与势力流派 (11) ---
    'TR_ZHONGTIAN': {
        'name': '种田流', 'group': '建设与势力',
        'core_loop': '穷困/分家/荒地起步 → 靠改良农技、手艺或山货攒第一桶金 → 盖房买地化解极品亲戚与地方刁难 → 家业稳步丰盈。',
        'payoff_formula': '爽感在“一砖一瓦看得见的物质丰收、热气腾腾的饮食烟火与家人日子越过越踏实”。',
        'poison_redline': '禁全程只写无休止极品亲戚吵架变成泼妇骂街；种田核心是建设获得感而非纯吵架。',
        'escalation_allowed': False,
    },
    'TR_JIJIAN': {
        'name': '基建流', 'group': '建设与势力',
        'core_loop': '荒芜/落后领地缺衣少食 → 解决核心瓶颈（水源/水泥/冶铁/路网/能源）→ 人口聚拢生产力跃升 → 凭硬实力震撼外敌。',
        'payoff_formula': '爽感在“科技树一格格点亮、废墟变雄城，外部轻视者踏入领地时被彻底震撼”。',
        'poison_redline': '禁写成枯燥教科书化工配方背诵；每项基建必须对应眼前生存/战争痛点并改变居民生活。',
        'escalation_allowed': False,
    },
    'TR_JINGSHANG': {
        'name': '经商流', 'group': '建设与势力',
        'core_loop': '捕捉稀缺需求或定价盲区 → 打出差异化爆品与渠道 → 化解同行压价/断货/官商卡脖子 → 垄断品类扩大商号版图。',
        'payoff_formula': '爽感在“真金白银的账本进账、巧破商界围剿、口碑与分号步步开花”。',
        'poison_redline': '禁无视成本与客群写“随便做个肥皂/奶茶全城排队抢疯”；商战必须写清成本、渠道与信用。',
        'escalation_allowed': True,
    },
    'TR_JINGYING': {
        'name': '经营流', 'group': '建设与势力',
        'core_loop': '破败小店/机构开张 → 靠招牌特色留住首批回头客并解锁新功能 → 应对客流考验与口碑风波 → 扩建升级成地标级存在。',
        'payoff_formula': '爽感在“小店从小到大升级养成 + 各路有故事的客人互动交织出鲜活人情网”。',
        'poison_redline': '禁把顾客写成千篇一律的“震惊吹捧复读机”；经营节奏要靠新客难题与店面升级节点交替推进。',
        'escalation_allowed': False,
    },
    'TR_JIAZU': {
        'name': '家族流', 'group': '建设与势力',
        'core_loop': '家族衰微或遭强敌觊觎 → 主角统筹资源分配、培养后辈、平息内耗 → 族中关键节点集体发力 → 族运晋阶跻身豪门/世家。',
        'payoff_formula': '爽感在“群像代际接力、一人得道鸡犬升天的护短凝聚力与家族排场步步抬升”。',
        'poison_redline': '禁把家族写成分身背景板只剩主角单打独斗；须塑造 3–5 个各有专长与性情的鲜活族人。',
        'escalation_allowed': False,
    },
    'TR_ZONGMEN': {
        'name': '宗门流', 'group': '建设与势力',
        'core_loop': '弱小/破落宗门面临除名或吞并 → 招收特色弟子、建灵脉/功法传承 → 弟子外出历练/大比扬名 → 晋升顶级大宗。',
        'payoff_formula': '爽感在“师徒护短羁绊、特色弟子各展绝活替师门争光、山门气象日盛”。',
        'poison_redline': '禁弟子脸谱化无差异，禁宗门管理变成流水账点名册。',
        'escalation_allowed': False,
    },
    'TR_XUEYUAN': {
        'name': '学院流', 'group': '建设与势力',
        'core_loop': '入学分级受压/被分冷门系 → 选课实战攒学分、结交同窗宿敌 → 院比/秘境联赛强势破局 → 搅动学院高层派系格局。',
        'payoff_formula': '爽感在“同龄天骄并起、团队默契配合、大比舞台众目睽睽下的越阶惊艳”。',
        'poison_redline': '禁学院老师/导师全员无能降智，禁只在擂台循环打架忽略校园群像与派系暗流。',
        'escalation_allowed': True,
    },
    'TR_ZHENGBA': {
        'name': '争霸流', 'group': '建设与势力',
        'core_loop': '乱世起于微末 → 聚拢核心文武班底、稳固根据地与粮饷军制 → 纵横捭阖破局割据 → 逐鹿中原建立新秩序。',
        'payoff_formula': '爽感在“格局由一县扩至天下、名臣猛将归心、硬仗以少胜多改写版图”。',
        'poison_redline': '禁无视粮草民心与后方治理纯靠战神单挑夺天下；对手诸侯须有各自雄略与底牌。',
        'escalation_allowed': False,
    },
    'TR_QUANMOU': {
        'name': '权谋流', 'group': '建设与势力',
        'core_loop': '卷入朝堂/派系死局 → 摸清上位者忌惮与各方利益软肋 → 借势造局、连环布局设套 → 兵不血刃掀翻对手拿走实权。',
        'payoff_formula': '爽感在“草蛇灰线提前三步落子，对手入瓮方知大势已去”的智谋压制。',
        'poison_redline': '禁把对手写成蠢货来衬托主角聪明；权谋博弈须有真实制衡、代价与险中求胜。',
        'escalation_allowed': False,
    },
    'TR_KEJU': {
        'name': '科举流', 'group': '建设与势力',
        'core_loop': '寒门筹资苦读 → 县试/府试/院试/乡试/会试逐级过关（叠加考场风波与宗族/师承助力）→ 入仕治民与朝局博弈。',
        'payoff_formula': '爽感在“放榜时刻一朝成名改变全族命运 + 寒门真才实学折服世家考官与百姓”。',
        'poison_redline': '禁大段默写枯燥八股文水字数；考试重审题破局、考场暗算与放榜后阶层跃迁实感。',
        'escalation_allowed': False,
    },
    'TR_TUNHUO': {
        'name': '囤货流', 'group': '建设与势力',
        'core_loop': '末世/天灾倒计时明确 → 变产/借势高效采购海量稀缺物资并改造安全屋 → 灾变降临后严寒断粮对比主角暖屋丰足 → 守住底线反制觊觎者。',
        'payoff_formula': '爽感在“强迫症级清点物资的安全感 + 灾后外界崩塌与自家秩序温暖的极致反差”。',
        'poison_redline': '禁前二十章纯报超市购物清单毫无张力；采购期须有资金/物流/时间倒计时与暗中防备压力。',
        'escalation_allowed': False,
    },
    # --- 4. 都市身份流派 (6) ---
    'TR_SHENHAO': {
        'name': '神豪流', 'group': '都市身份',
        'core_loop': '明确花钱变强/返现或巨额资产规则 → 在具体现实场景精准砸钱破除阶层壁垒/打脸拜金势力 → 财富转化为实业影响力与圈层话语权。',
        'payoff_formula': '爽感在“用实打实的真金白银和体面手笔，瞬间击穿势利眼的算计与阶级门槛”。',
        'poison_redline': '禁无脑撒币当冤大头舔狗、禁只写买车买表重复循环毫无阶层升级与人际层次。',
        'escalation_allowed': True,
    },
    'TR_ZHUIXU': {
        'name': '赘婿流', 'group': '都市身份',
        'core_loop': '因承诺/蛰伏入赘低位受尽冷眼 → 在岳家/妻子面临真危机时暗中出手化解 → 误会叠加与底牌逐层揭开 → 亮明身份彻底清算立威。',
        'payoff_formula': '爽感在“昔日最被看轻的上门女婿，竟是全城权贵苦求不得的幕后靠山”。',
        'poison_redline': '禁女主全程愚蠢刻薄让读者生理反感、禁岳母无休止复读同一句羞辱台词。',
        'escalation_allowed': True,
    },
    'TR_SHENYI': {
        'name': '神医流', 'group': '都市身份',
        'core_loop': '权威名医束手无策或误诊危急 → 主角一眼点破隐蔽病灶与根源 → 顶住质疑当场施治起效 → 收获顶级人脉与重酬反制对手。',
        'payoff_formula': '爽感在“精准断症如神 + 起死回生扭转权贵态度 + 借医术拆穿暗害阴谋”。',
        'poison_redline': '禁把医术写成念咒发光毫无望闻问切质感，禁每个病人都是同一套“先骂骗子再下跪求医”模板。',
        'escalation_allowed': True,
    },
    'TR_JIANBAO': {
        'name': '鉴宝流', 'group': '都市身份',
        'core_loop': '古玩街/赌石场/拍卖会藏龙卧虎 → 凭独门眼力/专业断代识破做旧陷阱或发现蒙尘重宝 → 低价捡漏或当众掌眼揭赝品 → 借宝物牵出世家旧案。',
        'payoff_formula': '爽感在“行家全看走眼、主角一锤定音翻出十倍百倍真价，兼有器物历史厚度”。',
        'poison_redline': '禁不懂装懂编错基础器物常识、禁只靠异能透视一键报价格失去鉴赏博弈乐趣。',
        'escalation_allowed': True,
    },
    'TR_NAIBA': {
        'name': '奶爸流', 'group': '都市身份',
        'core_loop': '大佬归来意外接手软萌幼崽 → 反差感满满的日常带娃与经营生活 → 护娃解决外界刁难与身世风波 → 家庭温暖治愈彼此。',
        'payoff_formula': '爽感在“铁血大佬面对奶团子瞬间破防的极致反差 + 谁敢动我娃我就掀翻牌桌的护短力”。',
        'poison_redline': '禁把小孩写得像油腻成年人说教，禁后期忘掉带娃主轴沦为普通都市打脸文。',
        'escalation_allowed': False,
    },
    'TR_SHANGZHAN': {
        'name': '商战流', 'group': '都市身份',
        'core_loop': '精准抓住商业模式/供应链/资本估值痛点 → 借力杠杆拿单融资 → 拆解对手恶意做空、挖角或专利围剿 → 反手并购做大产业。',
        'payoff_formula': '爽感在“真懂行、算得清账、关键竞标或股东会上靠合同/数据/底牌一击锁喉”。',
        'poison_redline': '禁把商战写成泼红酒、买通保安堵门等低幼过家家；每次胜负须落在具体商业筹码上。',
        'escalation_allowed': True,
    },
    # --- 5. 女频核心情感与宅宫流派 (10) ---
    'TR_TUANCHONG': {
        'name': '团宠流', 'group': '女频核心',
        'core_loop': '女主以真诚、本事或独特灵气撬动各路傲娇/冷酷长辈兄长 → 众人为争宠与护短各显神通 → 外敌挑衅时全员集体出面撑腰。',
        'payoff_formula': '爽感在“被无条件偏爱与坚定护短的安全感，以及各位大佬之间争风吃醋的轻松反差”。',
        'poison_redline': '禁女主毫无魅力和作为却让全员莫名其妙无脑跪舔；宠爱必须建立在双向情绪价值或具体渊源上。',
        'escalation_allowed': False,
    },
    'TR_ZHAIDOU': {
        'name': '宅斗流', 'group': '女频核心',
        'core_loop': '高门后院嫡庶/婆媳/财产算计暗涌 → 女主拿准宗族礼法、中馈账册与长辈体面 → 借力打力当众亮出实证反杀 → 夺回掌家权与独立退路。',
        'payoff_formula': '爽感在“句句守礼却字字诛心，在阖府齐聚的请安家宴上体面掀翻对手假面”。',
        'poison_redline': '禁把世家宅斗写成泼妇互扇巴掌；严禁给古代后院塞现代职场词或全靠男主直接抄家。',
        'escalation_allowed': True,
    },
    'TR_GONGDOU': {
        'name': '宫斗流', 'group': '女频核心',
        'core_loop': '深宫位份卑微且四面皆敌 → 审时度势拿捏圣心、太后与前朝外戚平衡 → 化险为夷反手设局削弱劲敌 → 步步晋位掌控后宫棋局。',
        'payoff_formula': '爽感在“步步惊心的礼制分寸下，借一碗茶、一句闲话、一道旧案翻覆后宫格局”。',
        'poison_redline': '禁把皇帝写成无脑恋爱脑任由嫔妃越矩；宫斗核心是权力、体面与克制算计。',
        'escalation_allowed': False,
    },
    'TR_NUEZHA': {
        'name': '虐渣流', 'group': '女频核心',
        'core_loop': '彻底看清渣男/白莲/恶亲戚的贪婪与背叛 → 冷静收集铁证切断吸血输血 → 精准击穿对方最在乎的名声、钱财与前程 → 彻底清算绝不心软。',
        'payoff_formula': '爽感在“零内耗、不圣母原谅、让渣滓自食恶果并在众人面前颜面扫地”。',
        'poison_redline': '禁嘴上喊复仇结果中途被几句软话哄回去；虐渣必须斩草除根且女主自身越活越体面。',
        'escalation_allowed': True,
    },
    'TR_TIANCHONG': {
        'name': '甜宠流', 'group': '女频核心',
        'core_loop': '日常共事与小反差互动 → 一方明目张胆偏爱/细节护短 → 另一方从别扭试探到心动回应 → 双向奔赴共同解决外部小风波。',
        'payoff_formula': '爽感在“细节处的克制偏爱、情绪被稳稳接住、嘴硬心软的拉扯甜度”。',
        'poison_redline': '禁工业糖精强行壁咚、禁为制造冲突硬塞长达十章的弱智长嘴不解释误会。',
        'escalation_allowed': False,
    },
    'TR_XIANHUN': {
        'name': '先婚后爱', 'group': '女频核心',
        'core_loop': '因联姻/协议/赐婚定下“互不干涉”契约 → 同居磨合与一致对外中频频越过心理红线 → 谁先动心谁先失控 → 撕毁契约假戏真做。',
        'payoff_formula': '爽感在“名正言顺的亲密距离 + 表面客气守礼与暗中吃醋护短的强烈张力”。',
        'poison_redline': '禁领证三章就毫无过渡光速爱得死去活来；必须把“契约边界一次次被打破”的过程写足拉扯感。',
        'escalation_allowed': False,
    },
    'TR_HUOZANG': {
        'name': '追妻火葬场', 'group': '女频核心',
        'core_loop': '前期男主因偏见/冷漠/误判伤透女主 → 女主彻底死心果断抽身开启新生 → 真相揭开男主幡然悔悟放下骄傲 → 付真实不可逆代价艰难挽回。',
        'payoff_formula': '爽感在“女主转身走得越清醒体面，男主后期悔恨失控与卑微求复合的反差越痛快”。',
        'poison_redline': '禁前期虐得太脏触碰底线（如不可饶恕伤害）、更禁男主只靠淋场雨/道个歉女主就轻易原谅！',
        'escalation_allowed': False,
    },
    'TR_POJING': {
        'name': '破镜重圆', 'group': '女频核心',
        'core_loop': '昔日爱侣因现实阻力或沉重误会分离 → 多年后以新身份重逢且旧情未灭 → 嘴硬疏离下的习惯性关切与吃醋 → 剥开当年真相抚平伤疤重续前缘。',
        'payoff_formula': '爽感在“身体与下意识习惯还记得深爱，理智却死死克制的酸涩拉扯与旧结解开后的释怀”。',
        'poison_redline': '禁当年分手理由极其弱智（如纯属不长嘴）；旧伤必须真切，重逢后的试探要有成熟度。',
        'escalation_allowed': False,
    },
    'TR_MENGBAO': {
        'name': '萌宝流', 'group': '女频核心',
        'core_loop': '女主带聪明软萌幼崽独立生活或携崽回归 → 萌宝凭纯真直觉与古灵精怪助攻事业/打脸恶人 → 意外撞破身世牵出男主 → 一家三口双向奔赴。',
        'payoff_formula': '爽感在“童言无忌戳穿绿茶反派的解压爽感 + 软糯治愈的亲子温情 + 亲爹震惊认崽反差”。',
        'poison_redline': '禁把 4 岁小孩写成老谋深算的三十岁霸总黑客；萌宝聪明必须保留孩童视角与可爱语感。',
        'escalation_allowed': False,
    },
    'TR_QIANJIN': {
        'name': '真假千金', 'group': '女频核心',
        'core_loop': '真千金归位遭偏心家人轻视与假千金暗算 → 女主不乞求廉价亲情，凭自身真本事/底牌独立立威 → 假千金伪装逐层崩塌 → 偏心家人悔青肠子女主绝不回头。',
        'payoff_formula': '爽感在“看破偏心果断断舍离、用硬实力打脸假千金与全员火葬场式后悔”。',
        'poison_redline': '禁女主一边被全家欺负一边还苦苦渴求偏心父母的认可；清醒抽身才是核心爽点。',
        'escalation_allowed': True,
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 4. ALL 40 CURATED TROPE COMBO SYNERGY RULES (双/三流派化学反应咬合规则)
# ══════════════════════════════════════════════════════════════════════════════

CURATED_COMBO_SYNERGY: dict[str, dict[str, str]] = {
    # 男频 · 玄幻 / 奇幻
    'P_M_XH_01': {'drive': 'plot_driven', 'synergy': '低谷受压给足升级动机，每次破境立刻对应一次公开翻盘，形成“受阻→破限→换牌桌”紧咬节奏。'},
    'P_M_XH_02': {'drive': 'plot_driven', 'synergy': '主角个人破境为家族撕开资源口子，家族新地盘/族人成长再反哺主角冲击更高境界，双线互养不脱节。'},
    'P_M_XH_03': {'drive': 'plot_driven', 'synergy': '废柴低谷定死阶段雪耻节点，用小境界连破垫高期待，绝不在同一批小反派身上反复打脸。'},
    'P_M_XH_04': {'drive': 'plot_driven', 'synergy': '系统面板把升级反馈可视化，主角靠自主谋略卡规则赚超额点数，绝不沦为系统提线木偶。'},
    'P_M_XH_05': {'drive': 'emotion_driven', 'synergy': '主角无敌压阵，爽点交给“收特色徒弟外出成长遇险→师尊轻描淡写兜底立宗威”的层次感。'},
    'P_M_XH_06': {'drive': 'plot_driven', 'synergy': '人兽双轨同步升级：主角眼光决定宠兽进化路线，宠兽新形态与特性反过来帮主角越阶破关。'},
    'P_M_XH_07': {'drive': 'plot_driven', 'synergy': '以学院考核/院比积分做清晰倒计时，用冷门流派或底牌在同龄天骄群像中打出逆袭高光。'},
    'P_M_XH_08': {'drive': 'mystery_rule_driven', 'synergy': '模拟器试错探清境界隐患与秘境死局，现实低损稳健破境，每次模拟变量须严格受限于冷却代价。'},
    'P_M_XH_09': {'drive': 'plot_driven', 'synergy': '每次境界升级解锁天赋的新规则用法，天赋的花式开发反过来让主角跨阶抢下升级稀缺资源。'},
    'P_M_XH_10': {'drive': 'plot_driven', 'synergy': '低谷受压逼出血脉初醒，每次返祖提纯既是公开逆袭底牌，又把主角推向更大身世棋盘。'},
    # 男频 · 仙侠
    'P_M_XX_01': {'drive': 'plot_driven', 'synergy': '凡人精打细算定基调，逆袭不靠嘴炮靠多年攒下的实利与暗手，每次破境都付出可信资源代价。'},
    'P_M_XX_02': {'drive': 'plot_driven', 'synergy': '凡人求生与苟道藏拙深度合体：绝不主动树敌，每卷用无法回避的资源/寿元危机逼出暗中布局反杀。'},
    'P_M_XX_03': {'drive': 'slice_living_driven', 'synergy': '宗门传承绑定具体灵脉、丹坊与营收账本，用“收支改善→招奇才→扩山门”的踏实成长替代空洞口号。'},
    'P_M_XX_04': {'drive': 'slice_living_driven', 'synergy': '灵田灵药种田复利养活修仙家族代际成长，外界坊市/劫修风波检验族人凝聚力。'},
    'P_M_XX_05': {'drive': 'emotion_driven', 'synergy': '签到攒底蕴的“静”与出山镇压的“动”形成反差，用外界风起云涌衬托主角洞府内的淡定深厚。'},
    # 男频 · 古代 / 历史 / 战争
    'P_M_LS_01': {'drive': 'plot_driven', 'synergy': '基建（粮械城防）直接决定战局胜负，攻下新地盘立刻触发新治理与基建难题，军政一体推进。'},
    'P_M_LS_02': {'drive': 'plot_driven', 'synergy': '种田攒出的粮钱与民心成为朝堂权谋硬筹码，朝局风波反过来倒逼领地升级，双线互为因果。'},
    'P_M_LS_03': {'drive': 'plot_driven', 'synergy': '科举功名是入场券，每过一关自然接入更高一层的师承、地方实务与朝堂派系博弈。'},
    'P_M_LS_04': {'drive': 'slice_living_driven', 'synergy': '种田产出独门原料，经商打通渠道溢价，赚钱后反哺田产工艺与改善全村/全族生计。'},
    # 男频 · 都市 / 科幻 / 末世 / 悬疑
    'P_M_DS_01': {'drive': 'plot_driven', 'synergy': '低谷现实账本给足压迫，靠真懂行业的商业杠杆与合同底牌打赢每场商战，步步逆袭阶层。'},
    'P_M_DS_02': {'drive': 'emotion_driven', 'synergy': '系统消费返现提供启动爆点，中后期必须从纯炫消费升级到股权实业与圈层话语权掌控。'},
    'P_M_DS_03': {'drive': 'emotion_driven', 'synergy': '赘婿隐忍压抑与底牌揭晓的逆袭反差紧咬，减少重复口舌羞辱，把笔墨砸在关键危机一锤定音。'},
    'P_M_DS_04': {'drive': 'plot_driven', 'synergy': '鉴宝捡漏攒启动资金与稀缺药材，神医出手撬动权贵人脉，双门手艺互相搭桥不割裂。'},
    'P_M_DS_05': {'drive': 'slice_living_driven', 'synergy': '温馨带娃日常与小店经营彼此烘托烟火气，外部小风波护短点到即止，守住轻松治愈调性。'},
    'P_M_MS_01': {'drive': 'plot_driven', 'synergy': '前半段倒计时囤货建安全屋，灾变落地后由“守自家物资”自然跃迁为“建避难所秩序与小型基建”。'},
    'P_M_MS_02': {'drive': 'plot_driven', 'synergy': '每个副本/灾变区提供明确晋阶材料与生存规则，通关收获立刻改写主角下一轮硬实力。'},
    'P_M_XY_01': {'drive': 'mystery_rule_driven', 'synergy': '用探案的公平物证链去拆解规则怪谈的真假守则，让惊悚诡异感与严谨逻辑爽感双向拉满。'},
    # 女频 · 都市 / 言情 / 奇幻
    'P_F_MD_01': {'drive': 'emotion_driven', 'synergy': '女主先凭清醒格局与真本事立住大女主气场，再自然收获各方大佬偏爱护短，团宠绝不削弱女主独立性。'},
    'P_F_MD_02': {'drive': 'romance_driven', 'synergy': '契约礼貌与婚后亲密制造天然拉扯，在共同对外挡麻烦里一次次打破心理红线，甜而不腻。'},
    'P_F_MD_03': {'drive': 'emotion_driven', 'synergy': '每次虐渣精准对应掉一层高匹配度马甲，用实打实的行业实力碾碎渣滓与势利眼的轻蔑。'},
    'P_F_MD_04': {'drive': 'emotion_driven', 'synergy': '真千金果断切割偏心原家，在真正珍惜她的团宠阵营里发光，并借硬实绩层层击穿假千金伪装。'},
    'P_F_MD_05': {'drive': 'romance_driven', 'synergy': '重逢剥开当年真误会的同时，男主必须为昔日伤人付出真实长线代价，酸涩拉扯与清醒底线并存。'},
    'P_F_MD_06': {'drive': 'slice_living_driven', 'synergy': '女主专注经商搞钱立业，萌宝用童真视角与暖心细节穿插助攻人情与口碑，烟火与爽感兼得。'},
    # 女频 · 古代 / 历史 / 穿越
    'P_F_GD_01': {'drive': 'plot_driven', 'synergy': '经商攒下的私产与人脉成为后院宅斗的硬底气，宅斗赢下的名分与主母权再为商号保驾护航。'},
    'P_F_GD_02': {'drive': 'plot_driven', 'synergy': '女主以独立政治筹码入局朝堂，情感博弈与权谋落子互为试探，绝不因恋爱放弃大局清醒。'},
    'P_F_GD_03': {'drive': 'emotion_driven', 'synergy': '在深宫体面礼法下步步借势清算背叛者与劲敌，每场反杀都换来位份与话语权的实质跃迁。'},
    'P_F_GD_04': {'drive': 'slice_living_driven', 'synergy': '种田打基础→经商扩财路→萌宝添烟火温情，斗极品利落收口不拖泥带水，重心在日子越过越旺。'},
    'P_F_GD_05': {'drive': 'romance_driven', 'synergy': '夫妻借契约同盟联手应对高门后院算计，每次背靠背挡箭都把两人从试探推向真正交心。'},
    # 女频 · 玄幻 / 仙侠 / 末世 / 悬疑
    'P_F_XX_01': {'drive': 'plot_driven', 'synergy': '大女主心性主导修炼与资源争夺，每次逆袭破境靠自身悟性与狠辣决断，不依附男主登峰。'},
    'P_F_XX_02': {'drive': 'slice_living_driven', 'synergy': '全宗门护短团宠营造鲜活群像温度，女主用灵气与实战成长反哺师门，对外一致护短燃点十足。'},
    'P_F_MS_01': {'drive': 'plot_driven', 'synergy': '清醒大女主提前精准囤货，灾后建安全基地立硬规矩，拒绝圣母吸血，把生存与基建掌控感拉满。'},
    'P_F_XY_01': {'drive': 'mystery_rule_driven', 'synergy': '单元探案保持逻辑硬核，男女主在并肩查案、互相托底的生死细节里自然升温甜宠，互不耽误。'},
}


# Legacy GENRE_* -> closest AT_* fallback map (only when combo_profile is absent)
_LEGACY_GENRE_TO_ATOM: dict[str, str] = {
    'GENRE_XUANHUAN': 'AT_XUANHUAN',
    'GENRE_XIANXIA': 'AT_XIANXIA',
    'GENRE_QIHUAN': 'AT_QIHUAN',
    'GENRE_WUXIA': 'AT_WUXIA',
    'GENRE_DUSHI': 'AT_DUSHI',
    'GENRE_YANQING': 'AT_YANQING',
    'GENRE_GUDAI_YANQING': 'AT_GUDAI',
    'GENRE_XIANDAI_YANQING': 'AT_DUSHI',
    'GENRE_LISHI': 'AT_LISHI',
    'GENRE_GONGTING': 'AT_GONGTING',
    'GENRE_JUNSHI': 'AT_JUNSHI',
    'GENRE_KEHUAN': 'AT_KEHUAN',
    'GENRE_WEILAI': 'AT_KEHUAN',
    'GENRE_MOSHI': 'AT_MOSHI',
    'GENRE_SAIBO': 'AT_SAIBO',
    'GENRE_XUANYI': 'AT_XUANYI',
    'GENRE_TUILI': 'AT_TUILI',
    'GENRE_LINGYI': 'AT_LINGYI',
    'GENRE_KONGBU': 'AT_KONGBU',
    'GENRE_YOUXI': 'AT_YOUXI',
    'GENRE_DIANJING': 'AT_DIANJING',
    'GENRE_TIYU': 'AT_TIYU',
    'GENRE_QINGCHUN': 'AT_XIAOYUAN',
    'GENRE_XIANSHI': 'AT_NIANDAI',
    'GENRE_JIATING': 'AT_NIANDAI',
    'GENRE_SHEHUI': 'AT_NIANDAI',
    'GENRE_JISHI': 'AT_NIANDAI',
    'GENRE_ZHIYE': 'AT_ZHICHANG',
    'GENRE_ERCIYUAN': 'AT_ERCIYUAN',
    'GENRE_QINGXIAOSHUO': 'AT_ERCIYUAN',
    'GENRE_TONGREN': 'AT_TONGREN',
    'GENRE_ZHUTIAN': 'AT_ZHUTIAN',
    'GENRE_NVXING': 'AT_DUSHI',
    'GENRE_ERTONG': 'AT_XIAOYUAN',
    'GENRE_TONGHUA': 'AT_QIHUAN',
}


def _match_curated_combo(channel: str, atom_ids: list[str], tropes: list[str]) -> dict[str, Any] | None:
    """Match an exact or strong curated multi-trope preset when >=2 tropes align."""
    if not tropes:
        return None
    try:
        from nw.studio.combo_taxonomy import CURATED_TROPE_COMBOS
    except Exception:
        return None
    tset = set(tropes)
    aset = set(atom_ids)
    ch = str(channel or '').strip().lower()
    best: tuple[int, dict[str, Any]] | None = None
    for item in CURATED_TROPE_COMBOS:
        if ch and item.get('channel') and item['channel'] != ch:
            continue
        ct = set(item.get('tropes') or ())
        if not ct:
            continue
        inter = len(ct & tset)
        if inter < min(2, len(ct)):
            continue
        if ct.issubset(tset) or (inter >= 2):
            score = inter * 10 + (6 if ct == tset else 0)
            if aset and (aset & set(item.get('match_any') or ())):
                score += 5
            if best is None or score > best[0]:
                best = (score, item)
    return best[1] if best else None


def infer_default_story_drive_mode(
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
) -> dict[str, str]:
    """Deterministically infer the best-fit 5-axis story_drive_mode for any genre/trope combo."""
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    ch = str(cp.get('channel') or '').strip().lower()
    atoms = [str(cp.get('main_type') or '').strip()] + [str(x).strip() for x in (cp.get('sub_types') or ()) if str(x).strip()]
    atoms = [a for a in atoms if a]
    tropes = [str(x).strip() for x in (cp.get('tropes') or ()) if str(x).strip()]
    gset = {str(g).strip() for g in (genre_ids or ()) if str(g).strip()}

    curated = _match_curated_combo(ch, atoms, tropes)
    if curated and curated['id'] in CURATED_COMBO_SYNERGY:
        dm = CURATED_COMBO_SYNERGY[curated['id']]['drive']
        return STORY_DRIVE_MODES[dm]

    tset = set(tropes)
    aset = set(atoms)
    if tset & {'TR_GUITAN', 'TR_TANAN', 'TR_MONI'} or aset & {'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'} or gset & {'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_LINGYI', 'GENRE_KONGBU'}:
        return STORY_DRIVE_MODES['mystery_rule_driven']
    if tset & {'TR_TIANCHONG', 'TR_XIANHUN', 'TR_HUOZANG', 'TR_POJING'}:
        return STORY_DRIVE_MODES['romance_driven']
    if tset & {'TR_ZHONGTIAN', 'TR_JINGYING', 'TR_NAIBA', 'TR_MENGBAO'} or (aset & {'AT_NIANDAI', 'AT_XIAOYUAN'} and not (tset & {'TR_SHANGZHAN', 'TR_NIXI', 'TR_NUEZHA'})):
        return STORY_DRIVE_MODES['slice_living_driven']
    if tset & {'TR_NUEZHA', 'TR_QIANJIN', 'TR_MAJIA', 'TR_SHENHAO', 'TR_ZHUIXU', 'TR_WUDI', 'TR_TUANCHONG'}:
        return STORY_DRIVE_MODES['emotion_driven']
    if ch == 'female' and (aset & {'AT_YANQING'} or gset & {'GENRE_YANQING', 'GENRE_XIANDAI_YANQING', 'GENRE_GUDAI_YANQING'}) and not (tset & {'TR_DANVZHU', 'TR_QUANMOU', 'TR_ZHAIDOU', 'TR_SHANGZHAN', 'TR_SHENGJI'}):
        return STORY_DRIVE_MODES['romance_driven']
    return STORY_DRIVE_MODES['plot_driven']


def resolve_secret_mode(
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
) -> str:
    """Return 'required' | 'optional' | 'light' for Step 2B `personal_secret` adaptation."""
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    atoms = [str(cp.get('main_type') or '').strip()] + [str(x).strip() for x in (cp.get('sub_types') or ()) if str(x).strip()]
    atoms = [a for a in atoms if a in ATOMIC_TYPE_PLAYBOOKS]
    if not atoms and genre_ids:
        for g in genre_ids:
            mapped = _LEGACY_GENRE_TO_ATOM.get(str(g).strip())
            if mapped and mapped in ATOMIC_TYPE_PLAYBOOKS and mapped not in atoms:
                atoms.append(mapped)
    tropes = {str(x).strip() for x in (cp.get('tropes') or ()) if str(x).strip()}
    if tropes & {'TR_MAJIA', 'TR_QUANMOU', 'TR_ZHAIDOU', 'TR_GONGDOU', 'TR_TANAN', 'TR_GUITAN', 'TR_GOUDAO', 'TR_QIANJIN'}:
        return 'required'
    if tropes & {'TR_ZHONGTIAN', 'TR_TIANCHONG', 'TR_NAIBA', 'TR_MENGBAO', 'TR_TUANCHONG'} and not (set(atoms) & {'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_GONGTING', 'AT_CHONGSHENG', 'AT_CHUANSHU'}):
        return 'light'
    modes = [ATOMIC_TYPE_PLAYBOOKS[a]['secret_mode'] for a in atoms]
    if 'required' in modes:
        return 'required'
    if 'light' in modes:
        return 'light'
    return 'optional'


def _should_enable_short_drama_escalation(
    atoms: list[str],
    tropes: list[str],
    rhythm_hint: str,
    paradigm_id: str = '',
) -> bool:
    """Strict gate: ONLY activate 4-step high-conflict escalation on fitting tropes + climax/payoff/confrontation!"""
    rh = str(rhythm_hint or '').lower()
    # Hard exclusions: never pollute P1/P4/P6 or buffer/daily/romance-gentle chapters
    if paradigm_id in ('P1', 'P4', 'P6'):
        return False
    if any(k in rh for k in ('buffer', 'daily', '缓冲', '日常', '种田', '喘气', '休沐', '烟火', 'se_life_entry', 'se_growth_explore')):
        return False
    if not any(k in rh for k in ('climax', 'payoff', 'confrontation', '高潮', '爽点', '打脸', '摊牌', '对峙', '交锋', '反击', 'se_antagonist_duel')):
        return False
    # Require explicit high-conflict trope or genre support
    if any(TROPE_PLAYBOOKS.get(t, {}).get('escalation_allowed') for t in tropes):
        return True
    if not tropes and any(ATOMIC_TYPE_PLAYBOOKS.get(a, {}).get('short_drama_escalation') for a in atoms):
        return True
    return False


# ══════════════════════════════════════════════════════════════════════════════
# 4B. SIX GOLDEN-FINGER ARCHETYPE XINGYUE MICRO-CARDS (金手指六大分型设计卡)
# ══════════════════════════════════════════════════════════════════════════════

GOLDEN_FINGER_PLAYBOOKS: dict[str, dict[str, Any]] = {
    'GF_SYSTEM_PANEL': {
        'id': 'GF_SYSTEM_PANEL',
        'name': '系统/面板/签到类金手指',
        'design_rule': '定清触发门槛、兑换规则与成长上限；主角靠自身眼光卡规则缝隙赚超额收益，绝不当被系统牵着走的提线木偶。',
        'evolution_tree': '基础功能验证 → 发现隐藏机制/超额触发 → 权限升级或触碰系统来历暗线。',
        'redline': '禁刷屏粘贴长属性面板水字数，禁无条件白送导致所有危机失去张力。',
    },
    'GF_TALENT_BLOODLINE': {
        'id': 'GF_TALENT_BLOODLINE',
        'name': '天赋/血脉/异能/基因觉醒类金手指',
        'design_rule': '写清初醒时的独门机制（非纯数值翻倍）、身体/资源消耗与暴露隐患，看点在花式开发与阶段返祖/二觉蜕变。',
        'evolution_tree': '微弱初醒解眼前急 → 非常规用法破同阶认知 → 提纯/二觉质变并牵出身世或规则秘密。',
        'redline': '禁一次满级失去成长空间，禁只靠“血统尊贵/S级标签”躺赢而无战术博弈。',
    },
    'GF_ARTIFACT_SPACE': {
        'id': 'GF_ARTIFACT_SPACE',
        'name': '随身空间/秘宝/奇物类金手指',
        'design_rule': '锚定具体实物形态与开启/充能/容积边界（如小绿瓶、储物空间、灵泉、古玉），前期只露当下急用，后期渐显来历。',
        'evolution_tree': '朴素起效攒第一桶资源 → 摸清扩容/进阶条件 → 奇物秘密卷入大势力争夺。',
        'redline': '禁一上来塞进无限空间/满级灵泉掏空生存压力；怀璧其罪的藏拙与暴露风险是天然张力。',
    },
    'GF_MENTOR_SPIRIT': {
        'id': 'GF_MENTOR_SPIRIT',
        'name': '残魂/老爷爷/秘传师承类金手指',
        'design_rule': '赋予随身导师独立脾气、旧怨与沉睡/消耗限制；他只给眼界、法门与保命底线，绝不替主角包办日常每一仗。',
        'evolution_tree': '互惠立约传基础法门 → 关键危局托底却付沉睡/损耗代价 → 师徒并肩了结当年旧仇。',
        'redline': '禁把老爷爷写成随时秒杀全场的无成本保镖或长篇大论设定播报器。',
    },
    'GF_FORESIGHT_SIM': {
        'id': 'GF_FORESIGHT_SIM',
        'name': '先知/重生记忆/穿书/模拟器类金手指',
        'design_rule': '信息差是前期最强杠杆，但每次主动改命必须引发真实蝴蝶效应，逼主角从“靠记忆捡漏”成长为“靠真本事破局”。',
        'evolution_tree': '抢占已知先机/避开死劫 → 局势因蝴蝶效应偏移 → 记忆失效后凭攒下的筹码与眼光定终局。',
        'redline': '禁全书变成按记忆照本宣科的剧透流水账；模拟器须有次数/冷却与变量约束。',
    },
    'GF_CRAFT_NO_CHEAT': {
        'id': 'GF_CRAFT_NO_CHEAT',
        'name': '无外挂/专业硬手艺与现实筹码流',
        'design_rule': '无超自然外挂，靠主角过硬的专业本事、行业眼力、信息渠道或性格魄力破局，每一笔筹码皆须经得起现实推敲。',
        'evolution_tree': '靠单项硬本事解决生存/信任危机 → 积累信用与班底 → 规则内以智谋筹码撬动大局。',
        'redline': '严禁中途偷塞超自然神通或降智开挂破坏写实契约。',
    },
}


def detect_golden_finger_archetype(
    combo_profile: dict[str, Any] | None = None,
    context_text: str = '',
) -> dict[str, Any] | None:
    """Detect the primary golden-finger archetype (at most 1) from combo_profile + author idea/brief."""
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    atoms = {str(cp.get('main_type') or '').strip()} | {str(x).strip() for x in (cp.get('sub_types') or ()) if str(x).strip()}
    tropes = {str(x).strip() for x in (cp.get('tropes') or ()) if str(x).strip()}
    txt = str(context_text or '')

    if any(k in txt for k in ('无金手指', '无外挂', '无系统')):
        return GOLDEN_FINGER_PLAYBOOKS['GF_CRAFT_NO_CHEAT']
    if tropes & {'TR_TIANFU', 'TR_XUEMAI'} or any(k in txt for k in ('天赋觉醒', '血脉觉醒', '血脉', '异能觉醒', '基因改造', 'S级天赋', 'SSS级')):
        return GOLDEN_FINGER_PLAYBOOKS['GF_TALENT_BLOODLINE']
    if 'AT_XITONG' in atoms or tropes & {'TR_XITONG', 'TR_QIANDAO'} or any(k in txt for k in ('绑定系统', '属性面板', '签到系统', '加点面板')):
        return GOLDEN_FINGER_PLAYBOOKS['GF_SYSTEM_PANEL']
    if tropes & {'TR_MONI'} or atoms & {'AT_CHONGSHENG', 'AT_CHUANSHU'} or any(k in txt for k in ('模拟器', '前世记忆', '重生先知', '穿书')):
        return GOLDEN_FINGER_PLAYBOOKS['GF_FORESIGHT_SIM']
    if any(k in txt for k in ('随身空间', '空间灵泉', '小绿瓶', '古玉', '秘宝', '储物空间', '空间囤货')):
        return GOLDEN_FINGER_PLAYBOOKS['GF_ARTIFACT_SPACE']
    if any(k in txt for k in ('老爷爷', '残魂', '戒指老祖', '器灵导师', '随身师父')):
        return GOLDEN_FINGER_PLAYBOOKS['GF_MENTOR_SPIRIT']
    if tropes & {'TR_TUNHUO'} and atoms & {'AT_MOSHI', 'AT_KEHUAN'}:
        return GOLDEN_FINGER_PLAYBOOKS['GF_ARTIFACT_SPACE']
    return None


# ══════════════════════════════════════════════════════════════════════════════
# 4C. 44-TROPE ACTIONABLE WRITING CRAFT CUES (Step 5A <=40 chars baseline)
#     & 10-PIECE PER-SCENE CRAFT TOOLKIT (Step 4B director menu, NEVER dumped to 5A)
# ══════════════════════════════════════════════════════════════════════════════

TROPE_WRITING_CRAFT: dict[str, str] = {
    'TR_SHENGJI': '蓄势紧贴门槛痛点，破境与实招一两句直落硬结果，立刻切局势与对手反应。',
    'TR_FANREN': '平实白描贴身算账，藏拙留后手不嘴炮，规矩与风险只在卡人时顺手显露。',
    'TR_NIXI': '前半压实眼前轻视与实利困局，翻盘亮硬筹码一步击穿，切旁人失态反差。',
    'TR_FEICHAI': '少写哀怨铺垫，凭实操效果打破低估，旧账按节点痛快兑现不拖尾。',
    'TR_WUDI': '主角出手省字轻描淡写，把篇幅和张力交给对手误判与旁人认知颠覆。',
    'TR_GOUDAO': '写活主角预判退路与借势藏拙的脑回路，暗手落定绝不自我吹嘘。',
    'TR_MAJIA': '日常守住弱势表面，掉马一瞬用专业实招或关键人称呼当场震住轻视者。',
    'TR_DANVZHU': '台词短硬拎得清利害，拒绝内耗哭诉，破局全靠自身筹码与果断落子。',
    'TR_TIANFU': '把天赋独特机制融进临场拆招，少报属性数值，多写打破常规认知的妙用。',
    'TR_XUEMAI': '血脉躁动或压制只落具体体感与异象结果，借对手惊变带出身世暗线。',
    'TR_XITONG': '系统提示一两行点到即止，重在主角卡规则缝隙的自主盘算与现实见效。',
    'TR_QIANDAO': '简笔滑过打卡动作，把笔墨砸在禁地入场险阻与奖励改写局面的实感上。',
    'TR_MONI': '模拟推演用极简快剪留出关键死因与变量，切回现实一步踩死对手命门。',
    'TR_WUXIAN': '紧咬副本倒计时与队友试探，少解释设定，用一次次险中试错推高窒息感。',
    'TR_GUITAN': '白描纸面守则与现场微小违和的错位，留半拍空白显发毛感（反套路吐槽则顺主角脑回路推进）。',
    'TR_YUSHOU': '写出宠兽独立脾气与小毛病，人兽配合一招一式短句衔接，进化亮态抓眼即收。',
    'TR_TANAN': '用物证细节与口供矛盾短句对撞，让读者同步发现破绽，不替读者提前说破。',
    'TR_ZHONGTIAN': '落笔见泥土烟火与实打实的产出进账，邻里互动鲜活直白，少写重复骂街。',
    'TR_JIJIAN': '略写枯燥施工过程，重点写攻克瓶颈那一拍与领地焕然一新后的外人震撼。',
    'TR_JINGSHANG': '对白围绕价钱、货源、账期与信用交锋，省去空洞商业口号，盈亏一目了然。',
    'TR_JINGYING': '用特色招牌细节与各路顾客真实反应撑起烟火气，砍掉千篇一律的震惊吹捧。',
    'TR_JIAZU': '群戏分清长幼辈分与各自私心，一人出头带出全族呼应与护短凝聚力。',
    'TR_ZONGMEN': '写出师徒同门间的活人打趣与护短分寸，大场面详略变速突出弟子亮眼一刻。',
    'TR_XUEYUAN': '快节奏切入考核与同窗较劲，对白带少年锐气，大比高潮连切全场反应。',
    'TR_ZHENGBA': '大景立军阵地势，中景写谋士武将硬核献策与抉择，战果利落直落不写割草。',
    'TR_QUANMOU': '礼数周全却句句带钩，藏锋于话外停顿与站位变化，绝不直白解释权谋动机。',
    'TR_KEJU': '略写枯燥背书，紧扣审题破局、考场暗算与放榜时刻全族态度的强烈反差。',
    'TR_TUNHUO': '采购期紧扣时间倒计时与实数清点安全感，灾后用外界失序反衬暖屋从容。',
    'TR_SHENHAO': '花钱手笔落具体数字与体面实操，一击戳破势利眼算计，少写浮夸口嗨。',
    'TR_ZHUIXU': '砍掉重复辱骂水戏，蓄力直奔关键危机亮牌反击，用众人前后态度反差出爽感。',
    'TR_SHENYI': '望闻问切落具体症状与反常细节，施治起效干净利落，借医术顺手拆穿暗局。',
    'TR_JIANBAO': '用器物包浆、胎釉或原石表现的细微实证铺垫，一锤定音翻出真假与倍价反差。',
    'TR_NAIBA': '用奶娃童言童语与大佬反差柔情制造笑点与暖意，护短反击利落不拖泥带水。',
    'TR_SHANGZHAN': '短句直切合同条款、现金流与股权底牌，谈判话赶话见刀锋，实证定胜负。',
    'TR_TUANCHONG': '借各路大佬争相护短的细节动作写反差宠爱，女主保持鲜活灵气不工具化。',
    'TR_ZHAIDOU': '句句守礼却字字锁喉，拿账册、礼法与长辈体面当场掀翻对手，绝不泼妇骂街。',
    'TR_GONGDOU': '克制留白、一盏茶半句闲话见暗涌，尊卑礼数森严，胜负落在位份与圣心微澜。',
    'TR_NUEZHA': '实证与反击直落结果，少废话对骂，打完立刻切对手失态与主角利落脱身。',
    'TR_TIANCHONG': '把偏爱藏进顺手动作与嘴硬短对白，省掉空洞夸赞与弱智不长嘴误会。',
    'TR_XIANHUN': '紧扣表面契约礼貌与暗中护短吃醋的反差，每次越界半寸即收留余韵。',
    'TR_HUOZANG': '女主回应越短越体面越有张力，男主失控只落具体失态动作，绝不写廉价抒情。',
    'TR_POJING': '用身体下意识旧习惯与嘴上克制疏离制造酸涩拉扯，旧事真相借物件自然翻出。',
    'TR_MENGBAO': '保留孩童天真直觉与软萌口吻，借童言无忌戳穿假面，亲子日常轻快不油腻。',
    'TR_QIANJIN': '女主清醒抽身不讨好偏心家人，靠硬实力当众击穿假千金伪装，切全员悔意。',
}

# 10-Piece Per-Scene Craft Toolkit (fed ONLY to Step 4B so Scene 1/2/3/4 inside ONE chapter can freely switch craft!)
SCENE_CRAFT_TOOLKIT: tuple[tuple[str, str], ...] = (
    ('速切带过', '赶路、跨日或重复操作用 1 句锚点直接落地结果，砍掉过程'),
    ('全景定场', '新地图/大场面三五句借视线扫出地形气象与人群分层即收'),
    ('纯对白话赶话', '试探/讨价/交锋连续短对白互压，省掉夹塞茶杯微动作'),
    ('信息差错位', '同一句话或物件在知情不同的两人眼里解读相反，造悬念或笑点'),
    ('短句快拍动作流', '交手/突围/高潮亮牌用精准动词短句加速，爆发一两句直落硬结果'),
    ('众生反应放大', '公开打脸/大比/掉马结果落定后，快切上位者→对手→围观失态'),
    ('微观物证悬停', '查案/怪谈/信物异变只在改写局势的 1 拍切近景，留半拍空白'),
    ('贴身余震心理流', '战后/忍耐后独处借眼前旧物或声响浮出真实盘算，禁贴情绪标签'),
    ('反差吐槽/冷幽默', '用主角独特脑回路（抠门/毒舌/怕死/戏精）撞击一本正经的荒诞'),
    ('副视角短切', '仅非第一人称高潮前或章尾，另起独立短场切授权配角/反派造信息差'),
)


def format_4b_scene_craft_menu() -> str:
    """Compact 10-piece optional narrative craft reference for Step 4B director (NEVER fed to Step 5A)."""
    items = '；'.join(f'【{name}】{desc}' for name, desc in SCENE_CRAFT_TOOLKIT)
    return (
        '【可选叙事拍法参考（顺戏按需取用，一场演透时无需硬切；也支持自拟弹幕/倒叙/书信等特殊拍法）】'
        + items
    )


def get_step5_trope_craft_cue(combo_profile: dict[str, Any] | None) -> str:
    """Return a single <=40-char actionable writing-craft baseline cue for Step 5A (subordinate to chosen_craft/scene_craft)."""
    if not isinstance(combo_profile, dict):
        return ''
    tropes = [str(x).strip() for x in (combo_profile.get('tropes') or ()) if str(x).strip()]
    for tid in tropes:
        if cue := TROPE_WRITING_CRAFT.get(tid):
            tname = TROPE_PLAYBOOKS.get(tid, {}).get('name', tid)
            return f'流派默认刀法（{tname}，若本章 chosen_craft 或分场写法另有指定则以指定为准）：{cue}'
    return ''


def _soften_trope_guard(text: str) -> str:
    """Convert raw `禁...` / rough slapface phrasing in trope specs into calm Xingyue structural guidance."""
    t = str(text or '').strip()
    if not t:
        return ''
    reps = (
        ('禁开局满级装逼、禁动不动当众高调打脸树敌、禁无脑圣母或突然变莽夫',
         '开局守住凡人底色与现实克制，筹码与实力凭实事一步步攒出来，不做脱离性格的无端高调树敌或骤然失智'),
        ('禁写成纯缩头乌龟零剧情推进',
         '藏拙稳健只是手段而非停滞原地'),
        ('绝不各写各的', '彼此咬合不各写各的'),
        ('严禁', '避免'),
        ('禁写成', '避免写成'),
        ('禁开局', '开局避免'),
        ('禁动不动', '避免动辄'),
        ('禁无脑', '避免无端'),
        ('禁', '避免'),
    )
    for src, dst in reps:
        t = t.replace(src, dst)
    return t


def assemble_combo_design_block(
    step: str,
    *,
    substep: str = '',
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    rhythm_hint: str = '',
    paradigm_id: str = '',
    context_text: str = '',
) -> str:
    """Assemble ultra-lean Xingyue atomic-type + trope + combo-synergy cues for Steps 1-4 & 6A.

    - Step 5 (`step5` / `5a` / `5b`) ALWAYS returns `''` (zero prose-drafting bloat).
    - Step `6b` ALWAYS returns `''` (fact extraction only).
    - Every single one of the 40 `AT_*`, 42 `TR_*`, and 40 `CURATED_TROPE_COMBOS` is covered with
      zero coarse collapsing and compact output (~200-680 chars).
    """
    st = str(step or '').strip().lower()
    sub = str(substep or '').strip().lower()
    if st in ('step5', '5', 'draft_chapter') or sub in ('5a', '5b', '6b'):
        return ''

    cp = combo_profile if isinstance(combo_profile, dict) else {}
    ch = str(cp.get('channel') or '').strip().lower()
    main_at = str(cp.get('main_type') or '').strip()
    sub_ats = [str(x).strip() for x in (cp.get('sub_types') or ()) if str(x).strip()]
    tropes = [str(x).strip() for x in (cp.get('tropes') or ()) if str(x).strip() and str(x).strip() in TROPE_PLAYBOOKS]

    atoms: list[str] = []
    for a in ([main_at] + sub_ats):
        if a and a in ATOMIC_TYPE_PLAYBOOKS and a not in atoms:
            atoms.append(a)
    if not atoms and genre_ids:
        for g in genre_ids:
            mapped = _LEGACY_GENRE_TO_ATOM.get(str(g).strip())
            if mapped and mapped in ATOMIC_TYPE_PLAYBOOKS and mapped not in atoms:
                atoms.append(mapped)
    if not atoms and not tropes:
        return ''

    primary = ATOMIC_TYPE_PLAYBOOKS.get(atoms[0]) if atoms else None
    secondary_list = [ATOMIC_TYPE_PLAYBOOKS[a] for a in atoms[1:3] if a in ATOMIC_TYPE_PLAYBOOKS]
    trope_cards = [TROPE_PLAYBOOKS[t] for t in tropes[:2]]
    curated = _match_curated_combo(ch, atoms, tropes)
    drive_rec = infer_default_story_drive_mode(cp, genre_ids)
    gf_card = detect_golden_finger_archetype(cp, context_text)

    lines: list[str] = ['【本书精准类型×流派星月设计规格（按当前步骤精确提取）】']

    # --- STEP 1A: Full compact fusion contract ---
    if sub == '1a' or (st in ('step1', '1', 'book_outline') and sub != '1b'):
        if primary:
            lines.append(f"- 主类型「{primary['name']}」骨架：{primary['world_rule']} 开篇抓手：{primary['opening_entry']}")
        for sec in secondary_list:
            role_lbl = '开局前提' if sec['kind'] == 'premise' else ('舞台背景' if sec['kind'] == 'setting' else '副类型变量')
            lines.append(f"- {role_lbl}「{sec['name']}」：{sec['world_rule']} 切入：{sec['opening_entry']}")
        for tc in trope_cards:
            lines.append(f"- 流派引擎「{tc['name']}」：循环={tc['core_loop']} 分寸把握={_soften_trope_guard(tc['poison_redline'])}")
        if gf_card:
            lines.append(f"- 金手指分型「{gf_card['name']}」：{gf_card['design_rule']} 边界：{_soften_trope_guard(gf_card['redline'])}")
        if curated and curated['id'] in CURATED_COMBO_SYNERGY:
            syn = CURATED_COMBO_SYNERGY[curated['id']]['synergy']
            lines.append(f"- 组合咬合（{curated['id']}）：{syn}")
        elif len(atoms) + len(trope_cards) >= 2:
            lines.append(
                '- 自由组合融合：请在 1A 定清 `combo_design_blueprint`（主类型定世界与语感，副类型/前提供变量，'
                '多流派分清谁主推主线、谁供情绪/筹码张力，彼此咬合不各写各的）。'
            )
        ch_note = '男频侧重事业/力量/格局破局与硬筹码兑现' if ch == 'male' else ('女频侧重主体性、关系张力与情绪价值兑现' if ch == 'female' else '')
        if ch_note:
            lines.append(f"- 频道与推荐驱动轴：{ch_note}；建议主驱动轴 `{drive_rec['id']}`（{drive_rec['label']}）——{_soften_trope_guard(drive_rec['redline'])}")
        else:
            lines.append(f"- 推荐驱动轴：`{drive_rec['id']}`（{drive_rec['label']}）——{_soften_trope_guard(drive_rec['redline'])}")
        anti_bits = [_soften_trope_guard(x['anti_drift']) for x in ([primary] if primary else []) + secondary_list if x.get('anti_drift')]
        if anti_bits:
            lines.append(f"- 跨界防串味要点：{' '.join(anti_bits[:2])}")
        return '\n'.join(lines)

    # --- STEP 1B: Volume roadmap ladder & long-arc combo coherence ---
    if sub == '1b':
        if primary:
            lines.append(f"- 主类型「{primary['name']}」分卷阶梯：{primary['volume_ladder']}")
        for sec in secondary_list:
            if sec['kind'] == 'premise':
                lines.append(f"- 前提「{sec['name']}」全书演进：{sec['volume_ladder']}")
        for tc in trope_cards:
            lines.append(f"- 流派「{tc['name']}」长线分寸：{_soften_trope_guard(tc['poison_redline'])}")
        if gf_card:
            lines.append(f"- 金手指演进树「{gf_card['name']}」：{gf_card['evolution_tree']}")
        if curated and curated['id'] in CURATED_COMBO_SYNERGY:
            lines.append(f"- 组合主线咬合：{CURATED_COMBO_SYNERGY[curated['id']]['synergy']}")
        return '\n'.join(lines)

    # --- STEP 2A: World hard rules ---
    if sub == '2a' or (st in ('step2', '2', 'story_cards') and sub not in ('2b', '2c')):
        if primary:
            lines.append(f"- 主世界「{primary['name']}」硬规矩：{primary['world_rule']}")
        for sec in secondary_list:
            lines.append(f"- 叠加「{sec['name']}」约束：{sec['world_rule']}")
        anti_bits = [x['anti_drift'] for x in ([primary] if primary else []) + secondary_list if x.get('anti_drift')]
        if anti_bits:
            lines.append(f"- 建卡防串味：{' '.join(anti_bits[:2])}")
        return '\n'.join(lines)

    # --- STEP 2B: Character 3-question loop (genre-adaptive secret_mode!) ---
    if sub == '2b':
        sm = resolve_secret_mode(cp, genre_ids)
        if sm == 'required':
            sec_hint = '本题材含暗线/博弈属性：主角与核心 L2 须写实 `personal_secret`（不可告人的身世、旧账或致命把柄），供后续引爆悬念。'
        elif sm == 'light':
            sec_hint = '本题材偏烟火日常/治愈：严禁强逼阳光角色藏阴暗把柄！`personal_secret` 可写“心口不一的小顾虑/旧心愿”或直接留空。'
        else:
            sec_hint = '按角色身份决定 `personal_secret`：有暗线/隐私的写实把柄或旧事，坦荡角色可写心底顾虑或留空。'
        lines.append(f'- 人物三问法分流（最想要 `want` + 最怕失 `fear_and_bottom_line` + `personal_secret`）：{sec_hint}')
        lines.append('- 辨识锚点精简：每名 L1/L2 仅留 1 处外貌/服饰特征与 1 件挂钩经历的专属物件（写入 `identity_and_appearance` / `memory_anchor`），绝不堆无关口味宠物表。')
        if gf_card:
            lines.append(f"- 主角金手指约束「{gf_card['name']}」：{gf_card['design_rule']}")
        for tc in trope_cards:
            lines.append(f"- 流派「{tc['name']}」人设防崩：{tc['poison_redline']}")
        return '\n'.join(lines)

    # --- STEP 2C: Asymmetric relations / villain schemes / clocks ---
    if sub == '2c':
        for tc in trope_cards:
            lines.append(f"- 流派「{tc['name']}」博弈与关系焦点：{tc['core_loop']}")
        if curated and curated['id'] in CURATED_COMBO_SYNERGY:
            lines.append(f"- 双线人物关系咬合：{CURATED_COMBO_SYNERGY[curated['id']]['synergy']}")
        elif primary:
            lines.append(f"- 「{primary['name']}」势力与阻力基调：{primary['world_rule']}")
        return '\n'.join(lines)

    # --- STEP 3 (3A / 3B / 3C): Volume ladder & trope loop ---
    if st in ('step3', '3', 'volume_outline') or sub in ('3a', '3b', '3c'):
        if primary:
            lines.append(f"- 「{primary['name']}」卷内推进阶梯：{primary['volume_ladder']}")
        for sec in secondary_list:
            if sec['kind'] == 'premise':
                lines.append(f"- 「{sec['name']}」前提演进：{sec['volume_ladder']}")
        for tc in trope_cards:
            lines.append(f"- 流派「{tc['name']}」核心循环：{tc['core_loop']} 避坑：{tc['poison_redline']}")
        if gf_card and sub in ('3a', ''):
            lines.append(f"- 本卷金手指节奏「{gf_card['name']}」：{gf_card['evolution_tree']}")
        if curated and curated['id'] in CURATED_COMBO_SYNERGY:
            lines.append(f"- 组合咬合：{CURATED_COMBO_SYNERGY[curated['id']]['synergy']}")
        return '\n'.join(lines)

    # --- STEP 4 (4A / 4B): Scene payoff formula + gated high-conflict escalation ---
    if st in ('step4', '4', 'chapter_card') or sub in ('4a', '4b'):
        for tc in trope_cards:
            lines.append(f"- 流派「{tc['name']}」单章爽点/张力公式：{tc['payoff_formula']}")
        if not trope_cards and primary:
            lines.append(f"- 「{primary['name']}」单场切入：{primary['opening_entry']}")
        for sec in secondary_list:
            if sec['kind'] == 'premise':
                lines.append(f"- 「{sec['name']}」单场变量：{sec['opening_entry']}")
        if _should_enable_short_drama_escalation(atoms, tropes, rhythm_hint, paradigm_id=paradigm_id):
            lines.append(f'- {_SHORT_DRAMA_ESCALATION_CUE}')
        if sub == '4b':
            lines.append(f'- {format_4b_scene_craft_menu()}')
        anti_bits = [x['anti_drift'] for x in ([primary] if primary else []) + secondary_list if x.get('anti_drift')]
        if anti_bits:
            lines.append(f'- 本场禁串味：{anti_bits[0]}')
        return '\n'.join(lines)

    # --- STEP 6A: Anti-drift + drive-mode consistency audit ---
    if st in ('step6', '6', 'review_and_update') or sub == '6a':
        lines.append(f"- 主驱动轴一致性复核（{drive_rec['id']}）：{drive_rec['redline']}")
        for tc in trope_cards:
            lines.append(f"- 流派「{tc['name']}」毒点复查：{tc['poison_redline']}")
        anti_bits = [x['anti_drift'] for x in ([primary] if primary else []) + secondary_list if x.get('anti_drift')]
        if anti_bits:
            lines.append(f"- 题材串味红线：{' '.join(anti_bits[:2])}")
        return '\n'.join(lines)

    return ''


def export_atomic_trope_playbooks(output_dir: Any) -> dict[str, Any]:
    """Export all 40 atomic types, 44 tropes, 42 combo synergies, 6 golden-finger archetypes, and 5 drive modes to JSON."""
    import json
    from pathlib import Path
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        'story_drive_modes': STORY_DRIVE_MODES,
        'ending_tones': ENDING_TONES,
        'atomic_type_playbooks': ATOMIC_TYPE_PLAYBOOKS,
        'trope_playbooks': TROPE_PLAYBOOKS,
        'curated_combo_synergy': CURATED_COMBO_SYNERGY,
        'golden_finger_playbooks': GOLDEN_FINGER_PLAYBOOKS,
        'trope_writing_craft': TROPE_WRITING_CRAFT,
        'scene_craft_toolkit': [{'name': n, 'desc': d} for n, d in SCENE_CRAFT_TOOLKIT],
        'counts': {
            'story_drive_modes': len(STORY_DRIVE_MODES),
            'atomic_type_playbooks': len(ATOMIC_TYPE_PLAYBOOKS),
            'trope_playbooks': len(TROPE_PLAYBOOKS),
            'curated_combo_synergy': len(CURATED_COMBO_SYNERGY),
            'golden_finger_playbooks': len(GOLDEN_FINGER_PLAYBOOKS),
            'trope_writing_craft': len(TROPE_WRITING_CRAFT),
            'scene_craft_toolkit': len(SCENE_CRAFT_TOOLKIT),
        },
    }
    target = out_dir / 'atomic_trope_playbooks.json'
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'path': str(target), **payload['counts']}
