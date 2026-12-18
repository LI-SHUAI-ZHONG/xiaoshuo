# -*- coding: utf-8 -*-
"""Unified Xingyue Operational Cards + Library.db 225-Card Dynamic Router (Step 1-6).

Two-tier craft architecture:
1. Core Skeleton Layer (35 neutralized Xingyue-style operational cards distilled from the
   1,689 core craft entries under `workspace/materials_by_step/`, 0 deletions on raw files,
   20 dogmatic entries quarantined).
2. Genre x Rhythm x Scene-Slot Playbook Layer (225 approved, purified `craft_technique_cards`
   from `workspace/library/library.db` spanning 35 genres and 22 scene slots).

Three-tier deterministic routing:
  Tier 1: Explicit author / Step-3 choice (`chosen_craft`, `stage_engine`) takes top priority.
  Tier 2: Exact `genre_ids` x `rhythm/chapter_type` x `scene_slot` matching (with strict
          cross-genre firewall and rhythm exclusions so buffer/romance/action chapters never
          get polluted by dark-suspense tropes).
  Tier 3: Step 5A remains strictly protected (at most 1 ultra-lean 1-line `micro_cue`), while
          Steps 1-4 and Step 6 receive 2-3 dynamically matched cards combining skeleton + playbook.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3
from typing import Any

# Strictly quarantine ONLY rigid quota/ban dogma (e.g. forced body-signal quotas, word-ban lists).
# High-value design-to-prose translation rules (127.9-127.12) stay ACTIVE for situational use!
QUARANTINED_KEY_PREFIXES: tuple[str, ...] = (
    '7.4_情感与身体反应',
    '板块51 ',
)

QUARANTINED_LIBRARY_CARD_IDS: frozenset[str] = frozenset({
    'ct_seed_step5_dialogue_subtext',  # forces cup/sword-hilt micro-actions
    'ct_seed_step5_no_ai_slop',        # pink-elephant negative ban list
})

_LIBRARY_DOGMA_TOKENS: tuple[str, ...] = (
    '放茶杯', '按剑柄', '高危 AI 套话', '负面防线', '每章4个场景', '每句对话至少', '身体反应是情感的唯一',
    '端茶', '轻叩', '敲桌', '每章至少3种感官', '每段对话至少', '配角里层目标',
)

_STEP_TO_LIB_TARGET: dict[str, str] = {
    'step1': 'book_outline',
    'step2': 'story_cards',
    'step3': 'volume_outline',
    'step4': 'chapter_card',
    'step5': 'draft_chapter',
    'step6': 'review_and_update',
}

CORE_MATERIAL_FILES: dict[str, tuple[str, ...]] = {
    'step1': (r'01_定方向写书纲\主线结构与开篇承诺.jsonl',),
    'step2': (
        r'02_建世界卡和人物卡\世界规则与资源权限.jsonl',
        r'02_建世界卡和人物卡\人物动机能力与习惯.jsonl',
    ),
    'step3': (r'03_写卷纲\分卷推进与节奏规划.jsonl',),
    'step4': (
        r'04_写章节卡\伏笔埋设与回收.jsonl',
        r'04_写章节卡\章节推进与转折.jsonl',
        r'04_写章节卡\视角与知情边界.jsonl',
    ),
    'step5': (
        r'05_写正文\动作与肢体描写.jsonl',
        r'05_写正文\句式节奏与叙述距离.jsonl',
        r'05_写正文\对白与潜台词.jsonl',
        r'05_写正文\情绪与心理表现.jsonl',
        r'05_写正文\感官与环境细节.jsonl',
    ),
    'step6': (
        r'06_审稿与更新\剧情与人物一致性核查.jsonl',
        r'06_审稿与更新\视角与知情边界核查.jsonl',
    ),
}

# Extended craft files containing high-value relationship/faction & cost-ledger rules alongside
# machine-generated graph edges (edges stay in raw files as `graph_edge_pool`; real rules map to cards).
EXTENDED_CRAFT_FILES: dict[str, tuple[str, ...]] = {
    'step2': (r'02_建世界卡和人物卡\人物非对称关系与势力.jsonl',),
    'step6': (r'06_审稿与更新\状态与关系更新规则.jsonl',),
}

# Canonical Xingyue-style Artifact Handoff Contracts for ALL 13 substeps (1A -> 6B)
STEP_ARTIFACT_CONTRACTS: dict[str, dict[str, Any]] = {
    '1a': {
        'title': '立项题材契约与卖点锚定',
        'hands_off_to': '1B 全书总纲',
        'must_deliver': ['一句话核心卖点与可验证读者承诺', '多类型融合主次边界（若复合）', '主角起点生活处境与执念', '贯穿主线的实物/关系/悬念锚点'],
        'forbid': ['用空口号代替可兑现破局循环', '违背流派节奏强塞首章神宝或黑衣人夜袭'],
        'preferred_cards': ('OP-S1-01', 'OP-S1-02', 'OP-S1-04', 'OP-S1-05', 'OP-S1-06'),
    },
    '1b': {
        'title': '全书故事书纲与第 2 步建卡清单',
        'hands_off_to': '2A 世界卡 / 2B 人物卡 / 3A 卷纲',
        'must_deliver': ['匹配总字数的分卷路线（volume_roadmap）', '全书定名主要人物与初登场阶段（appear_stage）', '第 2 步必建世界与人物清单（world_and_cast_needs）'],
        'forbid': ['在书纲写死单一具体章号导致与第 3 步卷纲冲突', '前两卷透支全书战力天花板'],
        'preferred_cards': ('OP-S1-07', 'OP-S1-03', 'OP-S1-06'),
    },
    '2a': {
        'title': '世界规则、地点关系与资源权限卡',
        'hands_off_to': '2B 人物卡 / 2C 关系网 / 3A 卷纲',
        'must_deliver': ['真正拦住或促成行动的硬规矩与代价', '本卷必踏入的 2–4 个活舞台与地理可达性', '稀缺资源流向与行业门槛'],
        'forbid': ['写八百字正文用不上的静止百科或远期上古纪元'],
        'preferred_cards': ('OP-S2-01', 'OP-S2-02'),
    },
    '2b': {
        'title': '主角与常驻配角人物卡',
        'hands_off_to': '2C 关系网 / 3A 卷纲 / 4A–5A',
        'must_deliver': ['100% 沿用书纲姓名', '开卷处境/旧经验盲区与未来成长里程碑严格分离', '各人真实营生、底线反差与说话口吻'],
        'forbid': ['私自改名或编造书纲外主线人物', '在人物卡写僵硬微动作打卡指标'],
        'preferred_cards': ('OP-S2-03', 'OP-S2-04', 'OP-S2-05', 'OP-S2-06'),
    },
    '2c': {
        'title': 'L1/L2 非对称关系网、反派阴谋链与 NPC 自主时钟',
        'hands_off_to': '3A 卷纲 / 3B 详纲 / 4A 导演卡',
        'must_deliver': ['仅 L1/L2 核心角色建立双向不对称关系（表面/真实/信任/盲区）', '2–3 对不经过主角的配角独立关系', '带破绽物证的分步阴谋链与 2–3 条离线自主时钟事件'],
        'forbid': ['给 L3 过场路人瞎建厚关系网', '把尚未成熟的反派计划写成已暴露事实'],
        'preferred_cards': ('OP-S2-07', 'OP-S2-08', 'OP-S2-09'),
    },
    '3a': {
        'title': '本卷阶段推进故事线',
        'hands_off_to': '3U 单元做局 / 3B 首单元逐章章纲 / 3C 滚动续排',
        'must_deliver': ['3–5 个因果咬合、不可逆位移阶段', '每阶段收获与后续隐患并生', '明确张弛章型轮换与主伏笔三拍'],
        'forbid': ['拼凑彼此无关的单元循环', '在 3A 抢写逐章动作分镜'],
        'preferred_cards': ('OP-S3-01', 'OP-S3-02', 'OP-S3-03', 'OP-S3-04', 'OP-S3-05'),
    },
    '3u': {
        'title': '当前 4–5 章单元主支线做局',
        'hands_off_to': '3B 首单元逐章章纲 / 3C 滚动续排逐章章纲',
        'must_deliver': ['写实本单元核心死局、对手图谋与主角蓄势反击主线', '挂载 1–2 条由上游人物/世界生发且明确写清主角最终收获的附着支线', '写清本单元信息差、高潮名场面与结束时不可逆局势位移'],
        'forbid': ['抢切具体章号或写正文动作描写', '生造与主角成长和后续主线无关的凑数水支线'],
        'preferred_cards': ('OP-S3-01', 'OP-S3-03', 'OP-S3-04', 'OP-S3-05'),
    },
    '3b': {
        'title': '首单元逐章章纲（第 1–5 章）',
        'hands_off_to': '4A/4B 单章章节卡',
        'must_deliver': ['每章 event_progression 写清遇事→改选→读者可见变化', '标清 chapter_gain_or_shift 供下章核对', '重复赶路与同类过程果断带过'],
        'forbid': ['替第 5 步正文写逐句台词或繁琐微动作', '用空泛“展开激烈交锋”代替实际事件结果'],
        'preferred_cards': ('OP-S3-06', 'OP-S3-03', 'OP-S3-04'),
    },
    '3c': {
        'title': '滚动续排逐章详纲',
        'hands_off_to': '后续单章章节卡',
        'must_deliver': ['严密承接上一批已定稿章尾实况与《世界游标》', '回收未完事务与已离场人物暗线', '绝不召唤已故或已退场角色'],
        'forbid': ['脱离已写正文照搬旧草稿', '遗忘前文已落地的伤势/账目/人情债'],
        'preferred_cards': ('OP-S3-07', 'OP-S3-06', 'OP-S3-02'),
    },
    '4a': {
        'title': '单章视角、出场名单与知情边界统筹',
        'hands_off_to': '4B 视角亲历剧本',
        'must_deliver': ['唯一授权 POV 与真实在场人物 ID', '人物所知与未知盲区边界', '承接上章游标与本场伏笔/暗线'],
        'forbid': ['无来由空降未铺垫人物', '越过 POV 视点泄露未解锁底层谜底'],
        'preferred_cards': ('OP-S4-01', 'OP-S4-04', 'OP-S4-07'),
    },
    '4b': {
        'title': '单章《视角亲历剧本》与自然分场',
        'hands_off_to': '5A 精简执笔简报',
        'must_deliver': ['服从事件完整度的自然分场（一场饱满即演透，不硬切碎）', '写实桌上具体实事、人情互动与自然变化', '按需轻注视角切换与可略过重复流水账'],
        'forbid': ['把零风险机械流水账写进实时场景', '把世界观百科科普塞进剧本对白', '为凑切换把完整大戏硬切碎'],
        'preferred_cards': ('OP-S4-02', 'OP-S4-04', 'OP-S4-05', 'OP-S4-07', 'OP-S4-08', 'OP-S4-09', 'OP-S4-10'),
    },
    '5a': {
        'title': '正文直写（精简<=3,000字输入，保留活人血肉与世界风貌）',
        'hands_off_to': '6A 终审与修订',
        'must_deliver': ['贴着视角人物的日常处境、念头与眼耳把戏写活', '规矩旧事与人情借对话、风貌与实事自然透出，零旁白科普与心理说明书', '详略随长篇轻重章自然呼吸'],
        'forbid': ['写前堆砌负面禁令墙或机械镜头考题', '站在人物旁边复述解释刚才发生的动作'],
        'preferred_cards': ('OP-S5-01', 'OP-S5-02', 'OP-S5-03', 'OP-S5-04'),
    },
    '6a': {
        'title': '四维终审与局部手术刀精修',
        'hands_off_to': '6B 定稿状态回写',
        'must_deliver': ['清扫零变化水段、站旁边解释和木偶微动作', '严查 POV 越界、人声 OOC 与数字/时间硬伤'],
        'forbid': ['为了自证合规逼正文塞规则科普或“不知情”自证句', '套用男频打脸尺子审女频或日常慢热稿'],
        'preferred_cards': ('OP-S6-01', 'OP-S6-02', 'OP-S6-03', 'OP-S6-04', 'OP-S6-05'),
    },
    '6b': {
        'title': 'StateDelta 事实变化提取与定稿卡片回写',
        'hands_off_to': '下一章 4A/4B 与 3C 滚动续排',
        'must_deliver': ['五维代价（肉体/精神/关系/资源/时间）持续累积或置换，绝不凭空归零', '每条变化带正文原文证据区间', '同步更新世界游标与章末心情'],
        'forbid': ['把角色撒谎、嘴炮打算或未兑现计划写成 WORLD 正式事实', '草稿退回阶段污染正式卡片'],
        'preferred_cards': ('OP-S6-06', 'OP-S6-07'),
    },
}

# Rhythm / scene-slot signal map used for deterministic dynamic routing
_RHYTHM_SLOT_SIGNALS: dict[str, tuple[str, ...]] = {
    'opening': ('开篇', '开局', '第1章', '第一章', '首章', '初入', '入局'),
    'suspense': ('悬疑', '暗流', '试探', '隐瞒', '潜伏', '查案', '调查', '蹊跷', '谜团', '水锈', '封口', '追查', '推理', '诡异', '灵异', '惊悚'),
    'buffer': ('缓冲', '喘气', '收获', '清点', '突破', '修整', '休沐', '买药', '疗伤', '整备', '低张力', '松弛'),
    'daily': ('日常', '轻戏', '种田', '烟火', '闲聊', '喝酒', '做饭', '生活', '轻喜', '搞笑', '校园', '市井', '群像'),
    'climax': ('高潮', '决战', '死战', '反杀', '爆发', '终局', '大比', '截杀', '团战', '攻城', '生死', '亮牌', '掀桌'),
    'payoff': ('爽点', '兑现', '反超', '验货', '打脸', '晋阶', '首杀', '赢下', '夺魁', '升职', '逆袭'),
    'confrontation': ('交锋', '对峙', '谈判', '博弈', '压迫', '质问', '交涉', '审讯', '舌战', '死局'),
    'romance': ('言情', '甜宠', '心动', '暧昧', '误会', '告白', '醋意', '相守', '情感', '拉扯', 'CP', '婚约', '宠溺'),
    'transition': ('转场', '赶路', '换地图', '启程', '下山', '离乡', '迁徙', '跨越'),
    'dungeon': ('副本', '秘境', '遗迹', '古墓', '试炼', '闯关', '老矿', '探索'),
    'twist': ('反转', '错位', '翻盘', '揭底', '真相', '改写'),
    'foreshadow': ('伏笔', '暗线', '回收', '旧物', '线索', '信物'),
}

BUILTIN_OPERATIONAL_CARDS: tuple[dict[str, Any], ...] = (
    # =========================== STEP 1 (5 cards) ===========================
    {
        'card_id': 'OP-S1-01',
        'step': 'step1',
        'task_title': '把主角切身处境、当下真阻碍与核心看点拧进开篇同一场戏',
        'xingyue_refs': ['星月法05·首场冲突验证卖点', '星月法12·从正在处理的麻烦切入'],
        'source_prefixes': ['112.', '130_', '141_'],
        'tags': ['开篇', '死局', '危机', '第一页', '悬念', '冲突'],
        'applicable_rhythms': ['opening', 'any'],
        'actions_and_questions': [
            '第一页就给主角一件“此刻正在发生、不得不处理”的具体事（悬疑给异常、爽文给卡关/比试、都市给现实账单、言情给尴尬照面），不先讲三年背景史。',
            '问清：这件事为什么与主角切身相关，如果他现在不动手会失去什么或错过什么？',
            '让本书最独特的核心看点在第一场就实际改变局面，而不是靠旁白文案介绍。',
        ],
        'good_example': '悬疑修仙开篇用反常水锈引出两难验坯；都市/甜宠开篇用一场当下需要接招的面试、错认或交涉把人设与矛盾一次立住。',
        'bad_example': '前两千字光讲大陆编年史、家族谱系或主角日常起居流水账，毫无切身阻碍。',
        'boundary': '慢热日常题材也须保留一个当下可见的小坎或小反差，不写无事发生的开场。',
        'micro_cue': '开篇把切身处境、当下阻碍与核心看点拧进同一场戏。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S1-02',
        'step': 'step1',
        'task_title': '给读者一张可检验的长期“值得等待”清单',
        'xingyue_refs': ['星月法03·读者预期', '星月法05·核心卖点'],
        'source_prefixes': ['123.', '138_'],
        'tags': ['卖点', '期待', '读者承诺', '追读', '爽点'],
        'applicable_rhythms': ['opening', 'any'],
        'actions_and_questions': [
            '把核心卖点写成“前 10–30 章就能兑现一次、后面还能升级兑现”的具体循环，不写空泛口号。',
            '明确主角最独一无二的破局方式或人格魅力是什么，以及读者凭什么期待他下一次出手。',
            '列出前 3 个看得见进度的阶段目标，确保读者每读一段都知道故事在往哪走。',
        ],
        'good_example': '升级流给出清晰门槛与破局本事；言情流给出两人关系从戒备/错位到交心的关键节点；悬疑流给出层层可验证的谜题阶梯。',
        'bad_example': '承诺“主角一路逆袭成为绝世强者/收获完美爱情”，没有具体过程与看点。',
        'boundary': '全书核心期待不超过 2 条主轴，卖点贪多反而冲淡记忆点。',
        'micro_cue': '核心卖点落实成可反复兑现的破局循环与清晰阶梯。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S1-03',
        'step': 'step1',
        'task_title': '用“积累—兑现—不可逆新局面”把主线咬成推进链',
        'xingyue_refs': ['星月法04·爽点蓄放', '星月法07·阶段胜利开启新局面'],
        'source_prefixes': ['44.', '122.', '41.'],
        'tags': ['主线', '爽点', '三幕', '不可逆', '代价', 'climax'],
        'applicable_rhythms': ['any', 'climax', 'payoff'],
        'actions_and_questions': [
            '每次关键兑现前先做足合情合理的蓄势或阻力，让结果落地时有实打实的爽感、释怀或震撼。',
            '确保每次阶段突破都会改写书中现实（换了处境、升级了关系、惹出更大舞台或新条件），不打完又回到原点。',
            '问清：主角跨过这一阶后，旧办法为什么不够用了？新局面逼出什么新成长？',
        ],
        'good_example': '小胜之后拿到进入下一圈层的门票，同时旧人脉与新规矩立刻把主角推向更高难度的牌桌。',
        'bad_example': '反复在同一地点换不同路人重复挑衅→打脸→原地不动，十章毫无局面变化。',
        'boundary': '蓄势压在具体处境与利害上，不靠无底线憋屈折磨读者。',
        'micro_cue': '每次兑现都产生不可逆新局面，把故事自然推向下一阶。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S1-04',
        'step': 'step1',
        'task_title': '把主角优势绑定自身经验与真实成本，而非白送万能外挂',
        'xingyue_refs': ['星月法06·优势带来选择、成本与新麻烦'],
        'source_prefixes': ['NARRATIVE_', 'STRUCTURE_'],
        'tags': ['结构', '金手指', '手艺', '题材', '成长', '代价'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '给主角核心优势（金手指、专业本事、人脉或性格特长）定清起效条件、代价或失灵边界。',
            '让优势充当杠杆，真正赢下局面的是主角自己的眼光、经验、魄力或选择。',
            '问清：优势解决眼前麻烦后，为什么会顺带引出下一步新问题或新选择？',
        ],
        'good_example': '专业/手艺/奇物只在特定条件下放大主角判断力，用完会留下消耗、暴露风险或新责任。',
        'bad_example': '主角遇到任何困难只需催动无敌宝物一秒秒杀，不需要思考与取舍。',
        'boundary': '爽文流也需留“门槛/冷却/外界觊觎”之一，避免张力瞬间归零。',
        'micro_cue': '优势只做杠杆，真正破局靠主角自身经验与取舍。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S1-05',
        'step': 'step1',
        'task_title': '在书纲钉死贯穿主线的实物载体、核心关系或悬念轴',
        'xingyue_refs': ['星月法17·伏笔载体'],
        'source_prefixes': ['111.', '板块48 '],
        'tags': ['谜题', '象征物', '伏笔', '主线', '悬念'],
        'applicable_rhythms': ['any', 'foreshadow', 'suspense'],
        'actions_and_questions': [
            '选一件主角摸得着、在当下场景就会实际起作用的具体物件、契约或旧痕作为主线锚点，不挂在抽象口号里。',
            '规划它的阶段演化：初看只解眼前急用→中段露出另一层来历→后段牵出全书核心真相或情感落点。',
            '确保每一卷都让这根主线锚点发生一次可见的新变化。',
        ],
        'good_example': '一块旧矿石片、一封未拆旧信、一纸递补名单或一件祖传器物，既是当下道具又是全书暗线载体。',
        'bad_example': '全书悬念只靠角色嘴里空喊“背后一定有天大阴谋”。',
        'boundary': '前期只露表象与当下效用，不把后期底牌直接倒进开篇旁白。',
        'micro_cue': '用当下起作用的具体物件或契约承接全书长线变化。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S1-06',
        'step': 'step1',
        'substeps': ['1a', '1b'],
        'task_title': '多类型融合分清“主类型骨架 + 副类型变量 + 流派引擎”，保持语体统一',
        'xingyue_refs': ['星月法01·一句话锁定核心风味', '星月法05·核心卖点统一'],
        'source_prefixes': ['HYBRID_', 'GENRE_', 'SUB_'],
        'tags': ['多类型', '复合', '融合', '串味', '主次边界', '流派'],
        'applicable_rhythms': ['opening', 'any'],
        'actions_and_questions': [
            '定清谁当世界骨架与语感底色（主类型），谁负责提供冲突变量或人物关系张力（副类型），让两股风味彼此配合不打架。',
            '问清：流派机制（如宅斗/商战/御兽/规则怪谈/囤货）怎样直接驱动主角每一卷的选择，而不是贴在标题上的装饰标签？',
            '标明跨类型语感边界（如古言宅斗避开现代职场词、都市商战避开古风奏折腔、武侠探案避开修仙灵气词）。',
        ],
        'good_example': '言情+古代+宅斗：古代宗法礼制做骨架，宅斗账本做冲突引擎，男女主双向试探做情感张力，三股拧成一根绳。',
        'bad_example': '前十章写现代商战，第十一章突然变成修仙打怪，两套规则各说各话。',
        'boundary': '单题材书略过跨类型拆分，直接锁定单一主风味即可。',
        'micro_cue': '主类型定骨架语感、副类型供变量、流派定推进引擎，保持风味统一。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S1-07',
        'step': 'step1',
        'substeps': ['1b'],
        'task_title': '给第 2 步开出清晰建卡交接清单：定好姓名与初登场阶段，不抢写单章章号',
        'xingyue_refs': ['星月法07·阶段交接清单', '星月法21·上游事实零改名'],
        'source_prefixes': ['SUB1B', '124.2_'],
        'tags': ['书纲', '交接', '建卡清单', '分卷', '登场阶段', '1B'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '核对 `volume_roadmap` 的卷数与每卷章数跨度是否贴合全书总字数档位，避免前两卷透支全书上限。',
            '在 `world_and_cast_needs` 中定好全书核心人物姓名、身份与初登场阶段（`appear_stage` 如“卷一开篇/卷一中段/卷二”），方便第 2 步沿用人名。',
            '只列本卷和下一卷真正会限制行动的世界规则与势力格局，远期地图留一句去向锚点即可。',
        ],
        'good_example': '清单明确列出 5 名核心角色定名与登场阶段、3 条本卷活规矩，第 2 步拿到即可直接建卡不重名不漏人。',
        'bad_example': '书纲里写“某神秘长老第 7 章登场”，结果第 2 步改名、第 3 步卷纲又把出场排到第 14 章。',
        'boundary': '1B 只定 `appear_stage`（阶段），不写死单一具体章号以免与第 3 步分章冲突。',
        'micro_cue': '书纲定好分卷跨度、核心角色姓名与登场阶段，给第 2 步清晰清单。',
        'corpus_slot': 'opening_hook',
    },

    # =========================== STEP 2 (6 cards) ===========================
    {
        'card_id': 'OP-S2-01',
        'step': 'step2',
        'task_title': '用角色此刻碰到的具体规矩写世界，不写静止百科全书',
        'xingyue_refs': ['星月法08·用角色碰到的规则写世界'],
        'source_prefixes': ['10.', '11.', '12.', '14.', '17.'],
        'tags': ['世界规则', '能量', '代价', '门槛', '制度', '修仙', '玄幻', '都市', '历史'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '挑真正会允许、阻止或迫使角色行动的 2–3 条硬规矩写进世界卡（如资源门槛、行业契约、礼制规矩或物理限制）。',
            '写明普通人怎么被这条规矩卡住、懂行的人怎么在规则缝隙里找活路、越界要付什么代价。',
            '远期才出场的上位地图、上古纪元与大境界一律先不建厚档案，用到哪卷再补。',
        ],
        'good_example': '规则直接落成“能做什么、不能做什么、越界怎么算账”，正文里等角色撞上它时再自然亮出。',
        'bad_example': '写八百字物理教科书式能量定义或编年史，正文一章都用不上。',
        'boundary': '世界规则只在拦住人物或被人物利用时才显锋芒。',
        'micro_cue': '只保留此刻影响人物选择与后果的硬规矩，拒绝静止百科。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S2-02',
        'step': 'step2',
        'task_title': '用稀缺资源流动、行当眼光与生活痕迹把舞台写活',
        'xingyue_refs': ['星月法08·资源与环境约束'],
        'source_prefixes': ['125.', '28.', '32.', '36.', '37.', '39.', '40.'],
        'tags': ['资源', '坊市', '道具', '势力', '职业', '种田', '日常', '都市'],
        'applicable_rhythms': ['any', 'daily', 'buffer', 'dungeon'],
        'actions_and_questions': [
            '标清这个舞台最紧俏的资源或机会是谁掌握、怎么流通，利益或需求一通，人物自然会撞在一起。',
            '给关键地点或物件留一两笔“被用过的痕迹”，让舞台像在主角到来前就已经在正常运转。',
            '写明不同行当、出身的角色各自看得懂什么、看不懂什么，方便后面自然生出认知反差。',
        ],
        'good_example': '老匠人凭耳力辨好坏、同行一眼看出门道、外行只看表面热闹，舞台立马有烟火与层次。',
        'bad_example': '地点卡只写“东边是集市，西边是山脉，十分繁华”。',
        'boundary': '只建本卷真要踏进去的 2–4 个活舞台，不堆砌用不上的设定。',
        'micro_cue': '用资源流向、行当眼光与生活旧痕让舞台自己运转起来。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S2-03',
        'step': 'step2',
        'task_title': '用“最想要 + 最怕失 + 习惯性盲区”立住主角决策回路',
        'xingyue_refs': ['星月法09·用行动选择写人物'],
        'source_prefixes': ['板块68 ', '板块69 ', '板块70 ', '板块73 ', '板块82 '],
        'tags': ['主角', '动机', '心智', '认知偏差', '决策'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '定清主角眼下最迫切想要的（具体到钱、晋阶、真相、保护某人或赢得认可）和最怕失去的软肋。',
            '给主角留一个合乎出身与经历的真实盲区或思维惯性，让他在碰到新局面时会先按旧经验判断。',
            '写清主角遇事时的真实做派（先算底线再出手、敢险中求富贵、或重情护短），保持决策一贯不临时换人。',
        ],
        'good_example': '主角所有关键决定都能从他的出身习惯与切身所缺里顺理推出来，读者一眼信服。',
        'bad_example': '性格写“既沉稳腹黑又热血冲动、既善良又杀伐果断”，结果怎么写都像没灵魂。',
        'boundary': '性格与盲区落进具体选择里，不靠堆形容词立人设。',
        'micro_cue': '人物行动从切身诉求、软肋与经验惯性里自然长出来。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S2-04',
        'step': 'step2',
        'task_title': '用底线、破戒代价与人味反差立住角色血肉',
        'xingyue_refs': ['星月法10·行动后更新关系与判断'],
        'source_prefixes': ['板块74 ', '板块75 ', '板块76 ', '6.', '7.'],
        'tags': ['底线', '道德', '情绪', '人性', '成长', '言情', '日常'],
        'applicable_rhythms': ['any', 'romance', 'daily', 'buffer'],
        'actions_and_questions': [
            '写清角色平时守哪条原则，什么情况下会为了在意的人或事破一次例、破例后怎么承担后果。',
            '给主要角色一条自然的人味反差（比如嘴硬心软、抠门却护徒、表面散漫却死抠专业），一眼记住。',
            '把情绪触发点挂在具体旧事或在意的人上，不贴僵硬高频口癖或强制身体信号指标。',
        ],
        'good_example': '平日怕事搓手陪笑的老匠人，真见徒弟要被推去送命时仍会红着眼挡前半步。',
        'bad_example': '好人全程脸谱化圣母，坏人从头到尾为了坏而坏。',
        'boundary': '人物卡记录真实性格与旧事，不写僵硬的身体反应次数配额。',
        'micro_cue': '用真实底线、破例代价与人味反差立住血肉人物。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S2-05',
        'step': 'step2',
        'task_title': '给关键配角各自的营生、立场与开口理由',
        'xingyue_refs': ['星月法11·用角色自己的理由提供新信息'],
        'source_prefixes': ['121.', '5.'],
        'tags': ['配角', '关系', '支线', '亲疏', '群像', '日常', '言情'],
        'applicable_rhythms': ['any', 'daily', 'romance', 'buffer'],
        'actions_and_questions': [
            '每个常驻配角没遇到主角时在忙什么？他进这一场戏是为了办自己的什么事、顾忌什么利害？',
            '标清他眼里的主角处于什么位置，以及随具体事件发生后他对主角判断会怎样更新。',
            '让配角出于自己的慌张、得意、护短或交易诉求吐露信息，而不是当背景播报器。',
        ],
        'good_example': '熟人因后怕无意嘀咕出半句旧事，同行因利益合作才顺口透露行规，句句有来由。',
        'bad_example': '配角原地站桩，只等主角走过来问一句就一口气背完设定大全。',
        'boundary': '只给本卷反复出场的 3–5 个核心配角建完整动机，路人两笔带过即可；挂靠核心人物或势力的手下、跟班也要写清立场，让他们入场时能按身份起作用。',
        'micro_cue': '配角带着自己的营生与理由开口行事，行动后关系随之更新。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S2-06',
        'step': 'step2',
        'task_title': '让对手与阻力脑子在线：按自身利害行事',
        'xingyue_refs': ['星月法08·用规则写世界', '星月法10·行动后更新判断'],
        'source_prefixes': ['121.15_', '121.18_', '121.19_', '121.20_', '125.19_', '125.2', '板块73 决策规则#利益'],
        'tags': ['反派', '对手', '势力', '博弈', '交锋', '悬疑', '玄幻', '都市', '历史'],
        'applicable_rhythms': ['confrontation', 'suspense', 'climax', 'payoff'],
        'exclude_rhythms': ['daily'],
        'actions_and_questions': [
            '站在对手自己的位置看，他的目标、体面顾忌和止损线合不合理，避免无缘无故降智送人头。',
            '对手手里握着什么实打实的筹码（权力、资源、信息、实力差或舆论）？即使这一轮没占到便宜，他也会根据新情况理智调整下一步棋。',
            '按题材调校对手气质：悬疑/权谋重冷静试探与体制暗压；热血玄幻重强者骄傲与硬实力碾压；都市/职场重利益账本与体面博弈；轻喜/言情重立场错位与傲娇较劲。',
        ],
        'good_example': '对手这一轮没占到便宜并不气急败坏摔袖骂街，而是冷静止损、记下主角底细或调整牌面。',
        'bad_example': '反派一上来放狠话“小子你找死”，当众被签赌约打脸后脸皮涨紫灰溜溜滚蛋，下章再送一次脸。',
        'boundary': '轻松日常/甜宠互动里可以没有传统反派，阻力来自误会、性格差异或现实条件即可。',
        'micro_cue': '对手按真实利害与体面行事，吃瘪也能理智调整策略。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S2-07',
        'step': 'step2',
        'substeps': ['2c'],
        'task_title': '给主角与核心角色编织双向不对称关系网，并保留配角间的独立关系',
        'xingyue_refs': ['星月法10·双向不对称关系', '星月法11·配角独立关系网'],
        'source_prefixes': ['5.1_', '5.2_', '5.3_', '5.4_', '5.5_', '5.6_', '5.7_', '5.8_', '5.9_', '5.10_', '5.11_', '121.11_'],
        'tags': ['关系网', '不对称', '信任', '权力差', '信息差', '情感债务', '2C'],
        'applicable_rhythms': ['any', 'confrontation', 'romance', 'suspense'],
        'actions_and_questions': [
            '只为主角与核心人物建完整双向关系，过场路人不建厚网；每条关系写清“表面礼数 vs 真实看法、谁握权力/信息优势、彼此误判什么”。',
            '核查开篇前已有交情（`existing_bond/grudge`）与初见陌生人（`strangers_at_ch1`）是否分清，新关系写明何时因何事件建联。',
            '安排不经过主角的配角间独立关系（如老友、旧怨、上下级利益交换），让配角对话与世界生态自己活起来。',
        ],
        'good_example': 'A 表面客气提携 B、实则防着 B 查旧账；B 误以为 A 只是抠门掌事；同时 C 与 D 私下另有师门旧怨，不绕着主角打转。',
        'bad_example': '给十个只出场一次的门房和杂役都写了十行复杂心机，全书所有配角彼此零交流、眼里只有主角。',
        'boundary': '亲近家人或直率挚友的表面态度与真实态度可以一致，不必强行人人藏奸。',
        'micro_cue': '只给主角与核心人物建双向不对称关系，并留出不经主角的配角独立关系。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S2-08',
        'step': 'step2',
        'substeps': ['2c'],
        'task_title': '把对手行动写成“利益根源→实际动作→可查破绽”的活暗线',
        'xingyue_refs': ['星月法08·结构性对立', '星月法17·破绽物证载体'],
        'source_prefixes': ['147_', '板块147 ', '150_', '板块150 ', '153_', '板块153 '],
        'tags': ['阴谋链', '人性博弈', '结构对立', '他人视角', '破绽', '2C'],
        'applicable_rhythms': ['confrontation', 'suspense', 'climax', 'any'],
        'exclude_rhythms': ['daily'],
        'actions_and_questions': [
            '对立落在具体不可兼得的利益、名额、资源或立场冲突上，而不是“反派天生讨厌主角”。',
            '每条 `villain_schemes` 写清对手正在推进的实际动作和最怕暴露的实证破绽，供后续主角凭本事查破。',
            '标清各角色的“他人视角锚点”（旁人提起他第一反应是什么印象），让外在体面与暗中手腕形成反差。',
        ],
        'good_example': '主谋为保住职位暗换供货批次，在交货单与质检留样之间留下可追溯的时间差破绽。',
        'bad_example': '阴谋只写“反派想暗害主角”，既无现实动作也无破绽，全靠主角碰巧偷听。',
        'boundary': '无传统反派的纯甜宠/纯种田故事可把 `villain_schemes` 留空，不硬塞黑幕。',
        'micro_cue': '对手暗线落清利益根源、实际动作、可查物证破绽与撞线窗口。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S2-09',
        'step': 'step2',
        'substeps': ['2c'],
        'task_title': '给主角不在场的势力与配角排出会撞进主线的自主时钟事件',
        'xingyue_refs': ['星月法08·活世界自主运转', '星月法11·离线暗线交汇'],
        'source_prefixes': ['22.1_', '22.2_', '22.3_', '33.1_', '33.2_', '33.3_', '33.4_'],
        'tags': ['势力张力', '阶层', '自主事件', '世界时钟', '离线暗线', '2C'],
        'applicable_rhythms': ['any', 'confrontation', 'foreshadow'],
        'actions_and_questions': [
            '问清：就算主角原地不动，本卷里哪两方势力、哪几位配角仍会按自己的利益和日程推进哪件事？',
            '每条 `npc_autonomous_events` 写清触发阶段、离场动作、对大世界资源/门槛的改动，以及何时如何自然撞进主角视野。',
            '守住时间边界：尚未到触发窗口的计划只标为 `planned`，不在开篇提前算作已发生。',
        ],
        'good_example': '主角在偏院忙差事时，外院商行因加税提前抬价，三章后直接改写主角手里存货的议价筹码。',
        'bad_example': '主角离开一个地点后，那里所有势力和配角瞬间静止冻住，等主角回来才继续说话。',
        'boundary': '单卷自主时钟保持 2–3 条高相关暗线即可，不堆与主线永不相交的背景新闻。',
        'micro_cue': '排 2–3 条势力/配角离场自主时钟事件，按触发窗口自然改写主线处境。',
        'corpus_slot': 'confrontation',
    },

    # =========================== STEP 3 (5 cards) ===========================
    {
        'card_id': 'OP-S3-01',
        'step': 'step3',
        'task_title': '按“建局→加压→折损/考验→兑现→新局面”排本卷不可逆台阶',
        'xingyue_refs': ['星月法07·阶段胜利写成下个局面起点'],
        'source_prefixes': ['122.', '154_', '板块48 '],
        'tags': ['卷纲', '阶段', '推进', '不可逆'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '把本卷拆成 3–5 个因果咬合的阶段，检验每个阶段结束时“处境、筹码、关系、格局”是否发生可见位移。',
            '检查下一阶段的局是不是由上一阶段的决定自然惹出来的，不拼凑彼此无关的单元剧。',
            '每阶段明确标出章型定位（紧戏试探 / 缓冲收获 / 副本探索 / 高潮兑现），交给第 4 步精准选卡。',
        ],
        'good_example': '每个阶段结果都直接改写下一阶段的入场条件，卷末把下一卷的新地图或新关系推到台前。',
        'bad_example': '每五章写一个完全独立的“出门→遇事→解决→回原地”循环。',
        'boundary': '卷纲定因果台阶与章型节奏，不替单章写琐碎动作分镜。',
        'micro_cue': '卷内阶段因果咬合，每段都清晰标明章型与不可逆位移。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S3-02',
        'step': 'step3',
        'task_title': '给关键出手记一笔会滚雪球的后果账（收获与隐患并生）',
        'xingyue_refs': ['星月法06·优势带来选择、成本与新麻烦'],
        'source_prefixes': ['118.', '板块63 ', '111.'],
        'tags': ['代价', '后患', '主题', '滚雪球', '悬疑', '玄幻', '历史'],
        'applicable_rhythms': ['any', 'suspense', 'confrontation', 'climax'],
        'actions_and_questions': [
            '每次主角凭本事赢下局面或拿到关键收获，同时记下一笔会发酵的后续变化（暴露了手艺、引人注目、欠下人情、打破旧平衡）。',
            '把这笔账排进 3–8 章后回响，让读者感到“前文每一步都算数”。',
            '让核心物件、实力或情感关系随着这笔账同步成长或裂变。',
        ],
        'good_example': '露出一手绝活保住眼前，却因此引来上位者点名调令或同行的合作/试探。',
        'bad_example': '每次解决完大事拍拍灰尘零影响，上一章得罪或结交的人从此消失。',
        'boundary': '后果账服务于长出更好看的新戏，不写成纯折磨主角的窝囊债。',
        'micro_cue': '每次关键出手都伴随可见收获与后续涟漪，数章后自然回响。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S3-03',
        'step': 'step3',
        'task_title': '用章型轮换与张弛呼吸防审美疲劳（紧戏必配缓冲与爽点）',
        'xingyue_refs': ['星月法14·给重场之间的缓冲留一个剧情任务'],
        'source_prefixes': ['板块61 ', '板块62 ', '43.', '123.'],
        'tags': ['节奏', '冲突轮换', '爆点', '张弛', '缓冲', '日常'],
        'applicable_rhythms': ['any', 'buffer', 'daily', 'climax'],
        'actions_and_questions': [
            '避免连续多章写同一种紧绷戏或同一种打斗套路：紧戏 2–3 章后可排 1 章「缓冲收获/人情轻戏」，再抬向「高潮兑现」。',
            '明确写出每章 `stage_engine / tension_level`（紧戏暗流 / 缓冲收获 / 日常群像 / 副本探索 / 高潮爆发），让全卷有呼吸感。',
            '缓冲章不是灌水，安排一件读者愿意看的事（清点收获、买药破境、关系升温、顺手验出新规则）。',
        ],
        'good_example': '2 章暗流紧戏 → 1 章攒够资源完成突破/换装+熟人透半句旧事的缓冲收获 → 2 章深入探索 → 1 章正面掀桌大高潮。',
        'bad_example': '连着十章全员阴森森搞黑幕把读者绷断，或连着十章无休止斗嘴打怪。',
        'boundary': '紧戏和松戏的比例随题材微调（悬疑偏紧、种田/甜宠偏松），但任何题材都要有起伏。',
        'micro_cue': '卷内轮换紧戏、缓冲收获、探索与高潮爆发，让节奏张弛有度。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S3-04',
        'step': 'step3',
        'task_title': '把卷内伏笔拆成“顺手埋—轻响—关键局引爆”三拍回收网',
        'xingyue_refs': ['星月法17·伏笔位置、意义与兑现条件'],
        'source_prefixes': ['126.', '113.'],
        'tags': ['伏笔', '回收', '叙事顺序', '草蛇灰线', '悬疑', '推理'],
        'applicable_rhythms': ['any', 'foreshadow', 'suspense', 'twist'],
        'actions_and_questions': [
            '每条主伏笔在卷纲定三拍：① 当下有用的细节里顺手埋下 → ② 中段借他人闲话或物件异样轻响一次 → ③ 关键局翻出改写胜负或认知。',
            '检查有没有埋了超 20 章从未轻响过的死线，有就提前挪近。',
            '区分“已兑现 / 只答一半 / 待回收”，确保卷末不烂尾。',
        ],
        'good_example': '一件当下用来解急或施压的旧物/凭据，几章后翻出另一层来历，直接决定高潮走向。',
        'bad_example': '前文生硬写一句“他总觉得此物日后必有大用”，然后三十章忘得一干二净。',
        'boundary': '单卷主伏笔保持 2–3 条清晰脉络即可，太多支线会搅乱主线。',
        'micro_cue': '伏笔按“当下顺手埋—中段轻响—关键局回收”三拍排进卷纲。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S3-05',
        'step': 'step3',
        'task_title': '让阶段胜利直接抬高下一轮竞争门槛与舞台尺度',
        'xingyue_refs': ['星月法07·阶段胜利开启新局面', '星月法22·因果收口'],
        'source_prefixes': ['122.14_', '122.15_', '122.16_', '122.17_', '122.18_', '122.19_', '123.15_'],
        'tags': ['升级', '竞争门槛', '换地图', '卷末', '高潮'],
        'applicable_rhythms': ['climax', 'payoff', 'transition', 'any'],
        'actions_and_questions': [
            '主角赢得本卷中期或卷末胜利后，旧对手的筹码立刻降维，同时自然踏进更高一层的规矩、圈子或地图。',
            '换地图前先把当前地图的关键旧账与人情收利落，再由既有因果推开下卷大门。',
        ],
        'good_example': '打穿外门格局拿到内山资格或更高职位，旧麻烦了结的同时新牌桌的规矩迎面而来。',
        'bad_example': '卷末皆大欢喜彻底清空所有联系，下卷开头不知主角为何还要出门。',
        'boundary': '种田/日常卷的“门槛跃迁”可以是产业扩规模、家庭迁新居或关系定名分，不限于打打杀杀。',
        'micro_cue': '阶段胜利自然抬高下一轮舞台门槛，无缝开启新卷。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S3-06',
        'step': 'step3',
        'substeps': ['3b'],
        'task_title': '逐章详纲只交“遇事→改选→可见位移”与下章核对锚点，不替正文写台词',
        'xingyue_refs': ['星月法12·逐章可演因果', '星月法22·章末位移交接'],
        'source_prefixes': ['SUB3B', '113.2_'],
        'tags': ['逐章详纲', '3B', 'event_progression', '位移', '详略'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '每章 `event_progression` 写实人物在哪遇上什么具体人或事、怎么改了做法、收在读者看得见的处境/关系/持有变化上，不用“展开激烈交锋/深入调查”等空话敷衍。',
            '用 `chapter_gain_or_shift` 写清本章落袋的实质结果（拿到什么、得罪谁、得知什么新事实），给下一章核对承接。',
            '对话只交代“谈什么事、谁因此改变决定”，普通往返和同类重复过程直接带过，把台词和镜头留给第 4、5 步。',
        ],
        'good_example': '第2章：在西市茶仓撞见旧账经手人，凭竹牌逼出漕运欠单去向，拿回半本实录却惊动对方暗哨；位移：手握实录、被西市眼线盯上。',
        'bad_example': '第2章：主角出门查案，和反派唇枪舌剑一番，最终略占上风留悬念。（零具体事件、零真实位移）',
        'boundary': '3B 不写逐句台词、不塞机械微动作，长事件允许自然跨两章并在本章停在有张力的半途。',
        'micro_cue': '逐章详纲写实遇事、改选与可见位移，交代下章核对锚点，不替正文写台词。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S3-07',
        'step': 'step3',
        'substeps': ['3c'],
        'task_title': '滚动续排先接前文实写游标与离场人物，防脱轨断线或召唤已故角色',
        'xingyue_refs': ['星月法21·实写游标承接', '星月法11·离场暗线回收'],
        'source_prefixes': ['SUB3C', '121.9_', '121.21_'],
        'tags': ['滚动续排', '3C', '世界游标', '离场人物', '连续性'],
        'applicable_rhythms': ['any', 'transition', 'foreshadow'],
        'actions_and_questions': [
            '动笔排新一轮章纲前，先核对上一批已定稿正文落在了哪个时间、地点、伤势与持有状态（以实写《世界游标》为准，不照搬已过时的旧设想）。',
            '清点上一批未完的账和已离场的 L2 配角：哪条暗线该在本批自然撞回主线？哪些已故/已退场角色不再写活人出场？',
            '若前文正文临场长出了更好的细节或新伏笔，顺势接进本批详纲放大回响。',
        ],
        'good_example': '承接第8章尾实写的右肩旧伤与被截走三台冷链车的缺口，第9章直接从调车破局起笔，并接回第4章离场的修车厂老周。',
        'bad_example': '无视第8章正文里刚写完的伤势与翻脸，第9章照旧提纲写两人高高兴兴喝酒谈合作。',
        'boundary': '已定稿正文事实优先级高于早期粗纲；出现偏差时以实写结果顺势续接。',
        'micro_cue': '滚动续排严密承接已定稿游标、未完旧账与离场人物，不脱轨也不召回已故角色。',
        'corpus_slot': 'dialogue_daily',
    },

    # =========================== STEP 4 (10 cards: universal + rhythm/mode branches) ===========================
    {
        'card_id': 'OP-S4-01',
        'step': 'step4',
        'task_title': '画出同一条关键信息如何穿过各人，用认知错位推戏',
        'xingyue_refs': ['星月法03·画出信息如何穿过角色', '星月法19·反应与对白反差'],
        'source_prefixes': ['116.', '142_', '板块142 '],
        'tags': ['信息差', '悬念', '暗手', '试探', '交锋', '反转', '推理', '悬疑'],
        'applicable_rhythms': ['suspense', 'confrontation', 'twist', 'opening'],
        'exclude_rhythms': [],
        'actions_and_questions': [
            '挑一条决定本章走向的信息，写清主角、在场配角、对手和读者各自知道哪一截、误判了哪一截。',
            '让信息通过亲眼所见、物证或配角出于自身理由吐露的半句话传递，收到信息的人立刻改变下一步决定。',
            '按题材变招：悬疑/权谋用来制造冷静试探与脊背发凉；爽文用来制造藏牌反超；轻喜/言情用来制造鸡同鸭讲的反差笑点或心动。',
        ],
        'good_example': '同一件物证或同一句话，在知情不同的两人眼里意义完全相反，对话一交锋张力立刻拉满。',
        'bad_example': '所有角色共享全知视角，主角靠当众喊口号或旁白科普推进剧情。',
        'boundary': '单章信息差只拧 1 条主轴，避免同时塞三四个无关秘密把读者绕晕。',
        'micro_cue': '让同一关键信息在知情不同的各人眼里生出反差反应与新决定。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S4-02',
        'step': 'step4',
        'task_title': '让前后场景靠因果后果自然咬合推进',
        'xingyue_refs': ['星月法01·逐段标清局面与变化'],
        'source_prefixes': ['板块46 ', '板块47 ', '板块48 '],
        'tags': ['场景结构', '因果', '冲突', '转场', '推进'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '核对相邻场景之间是否由前场后果自然牵出后场行动，避免彼此孤立的流水账拼接。',
            '开场尽早立清主角眼下正在推进的事、面对的阻力或新变数，不靠大段闲笔拖入戏。',
            '场末收在局面、认知、关系或心境真正起变化的那一步，省去无变化琐碎收尾。',
        ],
        'good_example': '前场留下的实据或代价直接催生下一场的行动与选择，环环相扣落到章尾新局。',
        'bad_example': '各场之间毫无因果关联，用无变化过场与零推进收尾硬凑篇幅。',
        'boundary': '若某段过场没有改变筹码、信息、关系或心境，可一句利落带过。',
        'micro_cue': '前场后果自然牵出后场行动，收在局面或心境真正变化处。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S4-03',
        'step': 'step4',
        'task_title': '让主角主动出击破局，按事件本身格局自然演透',
        'xingyue_refs': ['星月法06·优势与成本', '星月法09·同一件事的不同选择'],
        'source_prefixes': ['板块45 ', '117.', '158.', '123.'],
        'tags': ['反转', '预期错位', '伏笔', '名场面', '完读', '破局', '交锋'],
        'applicable_rhythms': ['suspense', 'confrontation', 'twist', 'opening'],
        'exclude_rhythms': ['daily'],
        'actions_and_questions': [
            '把眼前困局做实，让主角主动找突破口、凭本事与判断去破局，而不是站在原地等物件或配角挨个撞上门。',
            '场面大小服从事件本身：该写一线大场面或群像交锋就放开格局写实，该写双人暗战就聚焦核心矛盾，不强行缩成狭小过场。',
            '写到真正改变局面、关系或认知的那一步自然收住，不拖泥带水。',
        ],
        'good_example': '面对限期封场危机，主角带人直冲事故一线抢取原始证据，撞上阻拦后临场变招掀翻对方算盘。',
        'bad_example': '主角原地不动，先等神秘物件自己撞进来，再等反派卡点敲门嘴炮两句了事。',
        'boundary': '不管场面大小，主视角焦点始终围绕本章最要紧的那件实事推进。',
        'micro_cue': '让主角主动出击破局，按事件格局演透到局面真正改变即收。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S4-04',
        'step': 'step4',
        'task_title': '守住视角知情边界，切幕不泄底',
        'xingyue_refs': ['星月法03·限知视角传递信息'],
        'source_prefixes': ['120.', '126.', '109.'],
        'tags': ['视角', '知情边界', 'POV', '切视角'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '明确本章主视角人物的所知范围与未解锁机密词，不替主角直接钻进对手脑子做动机说明。',
            '对手或同伴的心思通过他们的停顿、话锋、眼神落点或实际举动让视角人物察觉。',
            '如确需切副视角（例如双线交汇），另起独立短场并守住该副视角的知情边界。',
        ],
        'good_example': '主角只看见对方削竹签的刀尖顿了半息、换了话头，自己便生出警觉，不写对方心理旁白。',
        'bad_example': '主角视角写到一半突然插一句“其实对方心里正盘算着如何暗算他”。',
        'boundary': '默认顺着主视角连贯推进，需要双视角对照时再独立切幕。',
        'micro_cue': '全程守住视角人物当下所知，他人心思从言行反应透出。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S4-05',
        'step': 'step4',
        'task_title': '紧戏章尾：用具体发现回扣并改写前文含义，不靠空问糊弄断章',
        'xingyue_refs': ['星月法13·章尾兑现并改写前文'],
        'source_prefixes': ['112.', '122.', '123.', '130_'],
        'tags': ['章尾', '钩子', '断章', '悬念', '结尾', '悬疑', '反转'],
        'applicable_rhythms': ['suspense', 'twist', 'opening', 'confrontation'],
        'exclude_rhythms': ['buffer', 'daily'],
        'actions_and_questions': [
            '紧戏章尾先确认本章已兑现了一部分结果，再顺着该变化给出一个具体物证、新动向或明确决定，让前文线索一下子有了新分量。',
            '避开抒情总结句或无根空问，让下一章开篇能顺势咬住这个新变化继续走。',
        ],
        'good_example': '拿到实测单刚要拍桌，对方反手压出三年前旧案签字复印件，瞬间把局面推向更高一层对抗。',
        'bad_example': '风波过去后主角望向远方心潮澎湃，或凭空冒出陌生人问一句无根悬念。',
        'boundary': '此卡适用于悬疑/紧戏/转折章；缓冲收获章与日常轻戏章请改用 OP-S4-08，不强行制造惊悚反转。',
        'micro_cue': '紧戏章尾先兑现本章变化，再用具体实据或新局面顺势接向下章。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S4-06',
        'step': 'step4',
        'task_title': '按事件轻重决定详略，省去无变化过场',
        'xingyue_refs': ['星月法02·定位慢段与压缩路程'],
        'source_prefixes': ['板块61 ', '板块62 ', '113.', '122.'],
        'tags': ['详略', '转场', '节奏', '过场'],
        'applicable_rhythms': ['any', 'transition'],
        'actions_and_questions': [
            '区分本章哪一段真正改变处境、关系或认知（放慢演透），哪些寻常赶路、寒暄或常规操作可以一句带过。',
            '如果路途或等待段需要保留，让环境阻力、同行互动或新发现顺手发生在这段路上，不留空转篇幅。',
        ],
        'good_example': '略过上车与排队经过，直接从抵达现场遇阻开始写，把篇幅留给真正的实操破局。',
        'bad_example': '洗脸、赶路、签单、闲聊每步平均用力，真正要紧的一拍反而一带而过。',
        'boundary': '详略由人物当下在意的事自然决定，不套固定镜头公式。',
        'micro_cue': '真正改变局面的段落演透，无变化过场一句带过。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S4-07',
        'step': 'step4',
        'task_title': '让配角带着私事撞进本章并带走新线索或改变关系',
        'xingyue_refs': ['星月法11·用角色自己的理由提供新信息'],
        'source_prefixes': ['121.', '118.', '111.'],
        'tags': ['配角', '交汇', '群像', '支线', '日常'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '标清配角进本场前在忙什么、离场后要去哪，让他开口的每句话都顺着自己的盘算。',
            '让配角无意带出一句行规、旧事或外界动向，既替正文省掉旁白科普，又自然埋下后文引子。',
        ],
        'good_example': '熟人护短急着拦人时脱口说出的旧事，既立体又直接改变主角对全局的判断。',
        'bad_example': '配角出场只负责当捧哏提问，好让主角长篇大论讲设定。',
        'boundary': '配角戏份服务于推高主角处境、人情温度或信息差，不喧宾夺主；无作用的在场者不给台词，随行手下、跟班按立场交流请示、衬托上位者拍板。',
        'micro_cue': '配角带着私事入场，顺嘴带出真信息或人情变化后自然离场。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S4-08',
        'step': 'step4',
        'task_title': '缓冲收获与日常轻戏章：把回报给足、人情写活，只留半句轻暗钩',
        'xingyue_refs': ['星月法14·给重场之间的缓冲留一个剧情任务'],
        'source_prefixes': ['122.12_', '板块62 节奏控制#舒缓'],
        'tags': ['缓冲', '收获', '日常', '轻戏', '突破', '买药', '烟火', '种田', '喘气'],
        'applicable_rhythms': ['buffer', 'daily'],
        'exclude_rhythms': ['climax'],
        'actions_and_questions': [
            '高压戏之后放开节奏呼吸：让读者实打实拿到可见回报（攒够资源、阶段突破、装备换新、生意开张、熟人相处松口气），写出真实烟火气与获得感。',
            '同时给本章定 1 个轻量剧情任务：顺手验证一条新规则、看清一段关系的升温/变化，或从熟人闲聊里听见半句远方新动向。',
            '章尾落在一个令人期待的新机会、新选择或轻悬念上，不强行硬塞惊悚大反转破坏喘气感。',
        ],
        'good_example': '买到急需材料托人捎回家、小破一层瓶颈、和老友喝两口酒，席间对方顺嘴提了一句新门槛。',
        'bad_example': '要么写得像毫无进展的流水账日记，要么明明该喘气却又硬塞一场阴森刺杀把读者绷断。',
        'boundary': '缓冲章允许节奏舒展和人情打趣，同时完成“兑现回报 + 轻推一条新线”两件事。',
        'micro_cue': '缓冲章给足收获与烟火人情，同时完成一件轻量推进并留新期待。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S4-09',
        'step': 'step4',
        'task_title': '高潮爆发章：正面亮牌痛快兑现，打穿旧压迫并抬高下轮门槛',
        'xingyue_refs': ['星月法07·阶段胜利开启新局面', '星月法16·可见效果兑现承诺'],
        'source_prefixes': ['123.10_', '44.1_'],
        'tags': ['高潮', '爆发', '反杀', '决战', '爽点', '亮牌', '掀桌', '玄幻', '武侠', '电竞'],
        'applicable_rhythms': ['climax', 'payoff'],
        'exclude_rhythms': ['daily', 'buffer'],
        'actions_and_questions': [
            '前面攒足的底牌、本事或埋下的伏笔，这一章正面亮出来痛快兑现，不在临门一脚继续憋屈藏拙。',
            '写出对手误判被彻底击穿的硬过程（靠实招、破绽、战术或硬实力，不靠嘴遁降智），再借旁观者或局势翻转放大爽感。',
            '赢完立刻结算战利品与不可逆格局变化，直接推开更高一层的新舞台或新对手。',
        ],
        'good_example': '前期藏住的杀招或证据在公开验收/死战一刻全盘亮出，正面击溃旧压迫并顺势拿走晋阶筹码。',
        'bad_example': '高潮打到一半草草和解，或反杀完没有任何格局跃迁。',
        'boundary': '高潮章动作节奏干脆凌厉，少废话多实招，情绪和爽感一步到位。',
        'micro_cue': '高潮章正面亮牌痛快兑现，击穿旧压迫并直接抬高下轮舞台。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S4-10',
        'step': 'step4',
        'task_title': '关系推进与情感错位：用同一件事里的不同反应制造拉扯与升温',
        'xingyue_refs': ['星月法09·同一件事里的不同选择', '星月法10·行动后更新判断', '星月法19·反应反差'],
        'source_prefixes': ['5.', '6.', '119.5_'],
        'tags': ['言情', '甜宠', '情感', '关系', '拉扯', '心动', '误会', '轻喜', '暧昧', '搭档'],
        'applicable_rhythms': ['romance'],
        'actions_and_questions': [
            '把两个人放进一件具体要一起办成或应对的事里，不靠空坐着谈恋爱；用“谁先护着谁、谁嘴硬手却动了、谁误会了对方真正意图”制造拉扯。',
            '写出关系两端的细微位移：本场结束时，至少一方因为刚才亲眼见到的行动，修正了对另一方的原有看法。',
            '对话保持各人原本脾气与身份分寸，用轻偏开的回答和日常小反差透出心动或默契，不靠油腻土味情话。',
        ],
        'good_example': '嘴上嫌麻烦的搭档默默替对方挡下冷风/补齐漏洞，一句轻描淡写的反驳让两人信任瞬间跨过一条线。',
        'bad_example': '脱离具体事件强行安排壁咚、慢镜头对视或长篇大论表白。',
        'boundary': '不仅适用于言情甜宠，也适用于师徒、战友、挚友的感情升温与和解场。',
        'micro_cue': '在具体共事里借反应反差推进关系位移，拒绝脱离事件的空洞抒情。',
        'corpus_slot': 'dialogue_daily',
    },

    # =========================== STEP 5 (4 Xingyue-style situational integrated cards) ===========================
    {
        'card_id': 'OP-S5-01',
        'step': 'step5',
        'task_title': '拿东西直接动手办事：感官在行动遇阻时撞上来，细微动作按情境精准落笔',
        'xingyue_refs': ['星月法18·让动作和感官透露处境'],
        'source_prefixes': ['板块83 ', '板块84 ', '板块85 ', '板块86 ', '152_', '148_', '板块148 ', '板块52 ', '2.3_', '156.', '127.10_', '159.2_'],
        'tags': ['动作', '感官', '道具', '细微动作', '因果', '思想驱动', '交互', '正文'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '【感官与道具的正确用法】普通道具或材料收下就直接指挥主角拿去办事，不停下来拆开闻味、死扣外观成色给读者看；感官只在动手办事、遇阻、出异变或心神受击那一瞬撞上来并自然引出下一步动作。',
            '【细微动作的情境用法】暗流试探、克制情绪或借细部露破绽/立威时，精准落一两笔细微动作极有张力；寻常办事与快拍对白不打卡式凑小动作。',
        ],
        'good_example': '直接倒药开火，一炷香后炉口骤然喷出呛鼻焦烟、铜盖发颤——异常撞上来立刻逼着他撬缝变招。',
        'bad_example': '停在台前拆开药纸，细细描写油斑、黏手、苦凉尾调带硫甜，死扣无关道具墨迹半天不办事。',
        'boundary': '感官服务于“正在办事中的阻力与触发”，细微动作服务于“暗流/克制/破绽”，不做静态道具鉴赏。',
        'micro_cue': '收下东西直接拿去办事，感官只在动手遇阻或出异变一瞬撞上来逼出下一步；暗流试探/克制时精准用一两笔细微动作。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S5-02',
        'step': 'step5',
        'task_title': '让行动推着主角的实时时间走：既不用“次日清晨”跳过，也不拿无关小事磨叽',
        'xingyue_refs': ['星月法02·区分蓄压与拖沓', '星月法15·静态场景紧迫感', '星月法18·感官服务处境'],
        'source_prefixes': ['板块60 ', '115.', '板块53 ', '119.7_', '110.', '板块52 ', '127.11_', '127.12_', '113.2_', '113.4_', '板块67 '],
        'tags': ['主角时间', '叙事速度', '独处', '蓄压', '画面感', '转场', '高潮'],
        'applicable_rhythms': ['any', 'climax', 'transition', 'dungeon', 'buffer'],
        'actions_and_questions': [
            '【何时等时慢写】主角拿东西直接动手试错、遭遇失控、边做边想临场变招或蓄压等待结果的过程，按等时实时写透，不用“次日清晨/一夜过去”一刀跳过主角自己的时间。',
            '【何时不墨迹】不重要的道具检查、空景风声与无变化赶路直接省去，收下即办、换场可用短段直接落新地点。',
        ],
        'good_example': '接过材料直接上手操作，中途遇阻失控、临场变招解决的过程一步步推着时间走，结果水到渠成。',
        'bad_example': '要么用“守到天亮。次日清晨”一刀跳过，要么在动手前停着闻气味、描外观磨叽半页。',
        'boundary': '主角的宝贵时间花在“动手—遇阻—变招—见果”的实事推进上，不花在静态端详小物件上。',
        'micro_cue': '主角自己的时间花在“动手→遇阻→临场变招”的实时推进上，既不跳空，也不死扣小道具磨叽。',
        'corpus_slot': 'opening_hook',
    },
    {
        'card_id': 'OP-S5-03',
        'step': 'step5',
        'task_title': '对白按人物层级走：L3 剧情人物直说直办不绕弯，L1/L2 真博弈按需用潜台词',
        'xingyue_refs': ['星月法11·用角色自己的理由提供新信息', '星月法19·用反应和对白制造可理解的反差'],
        'source_prefixes': ['板块56 ', '板块57 ', '7.2_', '121.12_', '2.2_', '146_', '板块146 ', '127.9_'],
        'tags': ['对白', '剧情人物', '潜台词', '快拍', '交锋', '言情', '日常', '轻喜'],
        'applicable_rhythms': ['confrontation', 'dialogue', 'romance', 'daily', 'suspense'],
        'actions_and_questions': [
            '【L3 剧情功能人物】报信、掌柜、路人、过场管事等直来直去、办完剧情职能即退场，不硬塞潜台词或多余废话回合。',
            '【L1/L2 核心交锋】仅在主角与核心对手/重要关系人确有顾忌、信息差或暗流博弈时，按需借潜台词、停顿或精准微动作立张力；话赶话争执或熟人直说时走连续纯对白快拍。',
        ],
        'good_example': 'L3 报信人两句话说完事立刻离场不抢戏；L1 与 L2 核心对手暗流试探时一句偏开的话配半息停顿立住锋芒。',
        'bad_example': '连报信路人和过场小管事都被硬塞潜台词、绕弯子和端茶动作，拖垮整章节奏。',
        'boundary': '先分人物层级（L1/L2/L3），再决定要不要潜台词与细微动作，不搞全员一刀切。',
        'micro_cue': 'L3 剧情人物直说直办即退不绕弯；仅 L1/L2 真有顾忌或博弈时按需用潜台词与精准微停顿。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S5-04',
        'step': 'step5',
        'task_title': '带入场心境入戏：先写当下情绪冲击与盘算，用过往经历与伏笔代旁白解说',
        'xingyue_refs': ['星月法10·让关系在实际行动后发生变化', '星月法17·让伏笔有位置和意义', '星月法18·情绪落在行动与判断里'],
        'source_prefixes': ['板块149 ', '板块73 ', '119.2_', '119.5_', '6.', '7.', '2.4_', '3.5_', '160.', '板块160 ', '板块68 ', '板块76 '],
        'tags': ['情绪', '心理', '初始心境', '过往伏笔', '取舍', '克制', '缓冲', '言情'],
        'applicable_rhythms': ['buffer', 'romance', 'daily', 'any'],
        'actions_and_questions': [
            '【活人反应链】人物带着各自入场心境与旧事经验入戏；遇变故先写瞬时冲击与边做边想的判断，立刻接上具体行动，不写静态心理报告。',
            '【过往经历与伏笔的正确用法】轻巧融进当下行动或对话一两句即可（不每碰一件事就暂停现场插播长回忆），也不退到旁白写动机解说或物件说明书。',
        ],
        'good_example': '先写眼前变故撞进心头的真实发沉与旧事闪回，再顺着这个念头做出取舍，留住活人内心戏与温度。',
        'bad_example': '不写人物内心波动直接平静念台词，或退到上帝视角替反派和物件写大段背景说明书。',
        'boundary': '隔离 `7.4` 强制身体信号配额，但保护服务于真情绪的自然身体感官与人物心里话。',
        'micro_cue': '带着入场心境与旧事经验入戏，先写当下情绪冲击与盘算再落行动，靠过往经历与伏笔代旁白解说。',
        'corpus_slot': 'emotional_shock',
    },

    # =========================== STEP 6 (5 surgical review cards) ===========================
    {
        'card_id': 'OP-S6-01',
        'step': 'step6',
        'task_title': '逐段清扫“零变化水段”与“为演情绪硬塞的假动作”',
        'xingyue_refs': ['星月法02·定位慢段', '星月法20·定位问题给最小改法'],
        'source_prefixes': ['101.3_', '101.4_', '板块94 ', '板块100 ', '板块49 ', '板块50 ', '板块54 ', '板块55 '],
        'tags': ['审稿', '去水', '假动作', '节奏', '生命力'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '按星月法02逐段核查：相邻段有没有新信息、新阻碍、新选择或情绪变化？连续维持同一状态且非蓄压的慢段与无冲突日常流水账果断压缩或并掉。',
            '专杀三类废话：① 无变化干活聊天水段；② 站旁边总结情绪或解说动机的叙述句；③ 每句对白后硬塞的攥拳、摩挲、低头假动作。',
            '按本章原定章型保护有效人味：烟火细节与人情停顿凡服务于人物处境、关系反差或高压后带任务缓冲的，保留其活人温度，不做机械字词警察。',
        ],
        'good_example': '砍掉空转铺陈和假动作，保留自然流畅的活人语感与有呼吸感的人情停顿。',
        'bad_example': '把自然家常对白改得像电报，或拿紧戏标准把缓冲章的温情全部误杀。',
        'boundary': '只做精准局部手术，无硬伤时果断放行。',
        'micro_cue': '砍掉零变化水段与假动作，同时保护缓冲章应有的人情呼吸。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S6-02',
        'step': 'step6',
        'task_title': '按本章原定章型核查落点与章尾拉力',
        'xingyue_refs': ['星月法13·章尾验收', '星月法20·最小可执行改法'],
        'source_prefixes': ['板块91 ', '板块93 ', '板块96 ', '板块99 '],
        'tags': ['审稿', '冲突', '因果', '结尾', '钩子'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '核对本章有没有兑现原定章型任务：紧戏章有没有真压迫与改写前文，缓冲章有没有给足回报与轻暗钩，高潮章有没有痛快亮牌。',
            '检查最后两段是否落在了具体新动向/新发现/新关系变化上，而不是飘在空中的抒情总结句。',
        ],
        'good_example': '紧戏落在物证反转，缓冲落在拿到回报并引出新去向，高潮落在破局后的新门槛。',
        'bad_example': '章尾落在“他知道，这只是漫漫长路的第一步”。',
        'boundary': '不要求缓冲章强行惊悚，只要读者有明确想点下一章的念头即算合格。',
        'micro_cue': '按章型核查本章是否兑现了核心任务，且章尾不以抒情总结收束。',
        'corpus_slot': 'emotional_shock',
    },
    {
        'card_id': 'OP-S6-03',
        'step': 'step6',
        'task_title': '严查视角越界、提前剧透与外视角自我神态播报',
        'xingyue_refs': ['星月法03·限知核查'],
        'source_prefixes': ['120.', '109.', '116.', '142_', '板块142 ', '板块92 '],
        'tags': ['审稿', '视角', '越界', '剧透', 'POV'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '检查主角有没有突然想到或说出自己此刻不可能知道的幕后真相或对手内心戏。',
            '检查是否出现主角看不见的自身神态播报（“眼底闪过精光”“瞳孔骤缩”），一律改为亲历感受或对方反应。',
        ],
        'good_example': '写成“心头一沉”或“对面那人刀尖顿了半息”，而不是“他自己瞳孔骤缩”。',
        'bad_example': '放任全知旁白直接剧透对手三章后才揭晓的底牌。',
        'boundary': '明确切副视角的独立短场按该副视角边界核查。',
        'micro_cue': '严查未解锁剧透、对手内心越界描写与主角自我神态播报。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S6-04',
        'step': 'step6',
        'task_title': '核查对话人声区分度与人物逻辑一致性',
        'xingyue_refs': ['星月法19·人物口吻保真'],
        'source_prefixes': ['板块95 ', '板块97 ', '102.'],
        'tags': ['审稿', '对话', 'OOC', '角色一致性'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '遮住人名读一遍对白，能不能听出谁老辣、谁憨直、谁克制？若人人一个腔调立刻修口吻。',
            '核查有没有无铺垫的降智或性格突变（如冷静对手突然当众发疯自爆）。',
        ],
        'good_example': '各人说话带着各自出身、年龄和当下算盘，不沦为传话筒。',
        'bad_example': '所有配角都像统一模板生成的客服或反派台词机。',
        'boundary': '允许人物随事件微调态度，同时要有前文实打实的触发依据。',
        'micro_cue': '核对人声区分度与行为逻辑，清除传话筒台词和降智 OOC。',
        'corpus_slot': 'dialogue_daily',
    },
    {
        'card_id': 'OP-S6-05',
        'step': 'step6',
        'task_title': '核查世界规矩、资源账目与前后硬事实一致性',
        'xingyue_refs': ['星月法21·定稿事实交接核对'],
        'source_prefixes': ['101.', '板块98 '],
        'tags': ['审稿', '一致性', '设定', '账目', '硬事实'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '核对钱数、资源、伤势、时间线、物件位置和人物称呼是否与前章一致。',
            '核查世界规则有没有为帮主角赢而临时破例；若绕开规矩，现场要有站得住脚的实操依据。',
        ],
        'good_example': '前章说月例四枚碎灵砂、封矿三年，后章细账与时间线分毫不差。',
        'bad_example': '上章说封矿三年，下章随口写成十年前。',
        'boundary': '只盯真矛盾和吃书，不纠结无关痛痒的修辞微差。',
        'micro_cue': '逐项核对金额、物件、伤势、时间线与世界规矩，不留硬伤。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S6-06',
        'step': 'step6',
        'substeps': ['6b'],
        'task_title': '定稿回写守住“代价延续”：损伤、消耗与裂痕如实累积或置换',
        'xingyue_refs': ['星月法06·代价不消失原则', '星月法21·状态账本'],
        'source_prefixes': ['118.1_', '118.2_', '118.3_', '118.5_', '118.6_', '118.9_'],
        'tags': ['代价追踪', '状态更新', 'StateDelta', '6B', '资源平账', '伤势'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '逐项核对正文里实际发生的变化：肉体伤势、精神消耗、关系裂痕、资源增减、时间推进与倒计时扣减，确保期初与期末对得上账。',
            '确认上一章留下的伤势、人情债或物品损耗有没有凭空消失；若正文用别的方式化解（如花钱消灾），如实记录置换后的新状态。',
            '把章末时间、主角落脚点、余粮/伤势与章末心情准确写入 `__WORLD_CURSOR__` 与 `mood`，让下一章无缝接轨。',
        ],
        'good_example': '正文写花掉最后储备、手背烫伤、三日倒计时逼近→精确回写消耗、伤势与倒计时。',
        'bad_example': '正文写主角重伤且花光银钱，定稿状态却只写“本章胜利”，下章主角满血满钱像没事人。',
        'boundary': '只记录正文确实产生后续影响的 3–6 条关键变化，不记毫无影响的日常琐事。',
        'micro_cue': '伤势、消耗、关系、资源与时间如实平账回写，不凭空归零。',
        'corpus_slot': 'confrontation',
    },
    {
        'card_id': 'OP-S6-07',
        'step': 'step6',
        'substeps': ['6b'],
        'task_title': '区分“正文已发生实事”与“角色说辞/误信/未兑现计划”，不污染正式卡片',
        'xingyue_refs': ['星月法21·证据驱动回写', '星月法03·说法与事实分离'],
        'source_prefixes': ['STATE_EXTRACT', '120.12_'],
        'tags': ['状态更新', 'StateDelta', '证据区间', '说辞隔离', '6B', '伏笔推进'],
        'applicable_rhythms': ['any'],
        'actions_and_questions': [
            '每条 `WORLD` 事实变化附上正文中实际发生并被证实的原文证据区间；角色嘴里自报、威胁、猜测或待办计划只记作其说法或意图，不写成 `WORLD` 既成事实。',
            '伏笔推进区分“顺口提及（mention）”与“新增线索/升级风险/改写结论（advance）”，尚无旧记录的伏笔记 `introduce_promise` 且 `expected_old=null`。',
            '人物身亡或永久退场同步提取 `lifecycle_status="dead"/"retired"`，防止后续续排或章节卡误召活人。',
        ],
        'good_example': '对手口头威胁不写入 WORLD 事实；主角当场拿到签章证物并移交封存，带原文区间写入事实。',
        'bad_example': '把角色心里盘算“明天去买矿”直接回写成“已持有矿石”，导致下章逻辑穿帮。',
        'boundary': '草稿期提取仅暂存 StateDelta，未定稿草稿不改写正式卡片。',
        'micro_cue': '只把正文有实证的已发生事实写入 WORLD，说辞、误信与未兑现计划不污染正式卡片。',
        'corpus_slot': 'confrontation',
    },
)


def is_quarantined_material_key(key: str) -> bool:
    """Return True if a raw materials_by_step key is a quarantined prose dogma."""
    k = str(key or '').strip()
    if not k:
        return False
    return any(k.startswith(pref) for pref in QUARANTINED_KEY_PREFIXES)


def _match_card_for_raw_key(step: str, key: str, cards: list[dict[str, Any]]) -> str | None:
    """Deterministically map a raw materials_by_step key to its step operational card (longest prefix wins)."""
    best_cid: str | None = None
    best_len = -1
    for card in cards:
        if card['step'] != step:
            continue
        for pref in card.get('source_prefixes') or ():
            if key.startswith(pref) and len(pref) > best_len:
                best_len = len(pref)
                best_cid = card['card_id']
    if best_cid is not None:
        return best_cid
    step_cards = [c for c in cards if c['step'] == step]
    if not step_cards:
        return None
    for card in step_cards:
        for kw in card.get('tags') or ():
            if len(kw) >= 2 and kw in key:
                return card['card_id']
    return None


def build_and_export_operational_cards(
    workspace_dir: Path | str,
    *,
    library_db: Path | str | None = None,
) -> dict[str, Any]:
    """Build traceable operational cards JSONL + coverage audit from `materials_by_step`.

    Never modifies any raw file inside `materials_by_step/`. Writes only under
    `workspace/materials_by_step/operational_cards/`.
    """
    ws = Path(workspace_dir)
    mbs = ws / 'materials_by_step'
    out_dir = mbs / 'operational_cards'
    out_dir.mkdir(parents=True, exist_ok=True)

    corpus_by_fn: dict[str, list[dict[str, str]]] = {}
    lib_path = Path(library_db) if library_db else (ws / 'library' / 'library.db')
    if lib_path.is_file():
        try:
            conn = sqlite3.connect(f'file:{lib_path}?mode=ro', uri=True)
            for row in conn.execute(
                'SELECT id, scene_function, learn_what, anonymized_text '
                'FROM verified_corpus_excerpts WHERE anonymized_text IS NOT NULL'
            ):
                fn = str(row[1] or '').strip()
                txt = re.sub(r'\s+', ' ', str(row[3] or '').strip())[:160]
                if fn and txt:
                    corpus_by_fn.setdefault(fn, []).append({
                        'excerpt_id': str(row[0]),
                        'learn_what': str(row[2] or '').strip()[:80],
                        'snippet': txt,
                    })
            conn.close()
        except Exception:
            pass

    cards: list[dict[str, Any]] = [
        {
            **card,
            'source_keys': [],
            'source_files': [],
            'corpus_examples': list(corpus_by_fn.get(str(card.get('corpus_slot') or ''), ())[:1]),
        }
        for card in BUILTIN_OPERATIONAL_CARDS
    ]
    by_id = {c['card_id']: c for c in cards}

    audit: dict[str, Any] = {
        'total_core_rows': 0,
        'mapped_to_cards': 0,
        'quarantined_rows': 0,
        'atomic_reference_pool_rows': 0,
        'unmapped_named_rows': 0,
        'quarantined_keys': [],
        'by_step': {},
    }

    atomic_code_re = re.compile(r'^[A-Z]\d+\.\d+')

    for step, rel_files in CORE_MATERIAL_FILES.items():
        step_stat = {'total': 0, 'mapped': 0, 'quarantined': 0, 'atomic_pool': 0, 'unmapped': 0}
        for rel in rel_files:
            fp = mbs / rel
            if not fp.is_file():
                continue
            with fp.open(encoding='utf-8') as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    key = str(obj.get('key') or '').strip()
                    audit['total_core_rows'] += 1
                    step_stat['total'] += 1
                    if is_quarantined_material_key(key):
                        audit['quarantined_rows'] += 1
                        step_stat['quarantined'] += 1
                        audit['quarantined_keys'].append({'step': step, 'file': rel, 'key': key})
                        continue
                    cid = _match_card_for_raw_key(step, key, cards)
                    if cid is None and atomic_code_re.match(key):
                        audit['atomic_reference_pool_rows'] += 1
                        step_stat['atomic_pool'] += 1
                        continue
                    if cid is None:
                        fallback_map = {
                            'step1': 'OP-S1-04',
                            'step2': 'OP-S2-02' if '世界' in rel else 'OP-S2-03',
                            'step3': 'OP-S3-01',
                            'step4': 'OP-S4-02',
                            'step5': 'OP-S5-01' if ('动作' in rel or '感官' in rel) else ('OP-S5-03' if '对白' in rel else 'OP-S5-04'),
                            'step6': 'OP-S6-01',
                        }
                        cid = fallback_map.get(step)
                    if cid and cid in by_id:
                        card = by_id[cid]
                        if key not in card['source_keys']:
                            card['source_keys'].append(key)
                        if rel not in card['source_files']:
                            card['source_files'].append(rel)
                        audit['mapped_to_cards'] += 1
                        step_stat['mapped'] += 1
                    else:
                        audit['unmapped_named_rows'] += 1
                        step_stat['unmapped'] += 1
        audit['by_step'][step] = step_stat

    # Also account for real craft rules inside EXTENDED_CRAFT_FILES (2C relationships & 6B cost-ledger rules)
    # without deleting or modifying any raw file; machine-generated graph edges are tracked as `graph_edge_pool`.
    triple_re = re.compile(r'经\s*\S+\s*关系连接')
    ext_audit: dict[str, Any] = {'total': 0, 'mapped_real_rules': 0, 'graph_edge_pool': 0, 'by_file': {}}
    for step, rel_files in EXTENDED_CRAFT_FILES.items():
        for rel in rel_files:
            fp = mbs / rel
            if not fp.is_file():
                continue
            fstat = {'total': 0, 'mapped_real_rules': 0, 'graph_edge_pool': 0}
            with fp.open(encoding='utf-8') as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    key = str(obj.get('key') or '').strip()
                    ex = str(obj.get('excerpt') or obj.get('meaning') or '').strip()
                    fstat['total'] += 1
                    ext_audit['total'] += 1
                    if triple_re.search(ex) or ' / ' in key or ex.startswith('从静态绑定推导'):
                        fstat['graph_edge_pool'] += 1
                        ext_audit['graph_edge_pool'] += 1
                        continue
                    cid = _match_card_for_raw_key(step, key, cards)
                    if cid is None:
                        cid = 'OP-S2-07' if step == 'step2' else 'OP-S6-06'
                    if cid in by_id:
                        card = by_id[cid]
                        if key not in card['source_keys']:
                            card['source_keys'].append(key)
                        if rel not in card['source_files']:
                            card['source_files'].append(rel)
                        fstat['mapped_real_rules'] += 1
                        ext_audit['mapped_real_rules'] += 1
            ext_audit['by_file'][rel] = fstat
    audit['extended_craft_files'] = ext_audit
    audit['substep_artifact_contracts_count'] = len(STEP_ARTIFACT_CONTRACTS)

    # Also report how many clean library.db craft_technique_cards are available to the dynamic router
    lib_cards = load_library_craft_cards(library_db=lib_path if lib_path.is_file() else None)
    audit['card_count'] = len(cards)
    audit['library_playbook_card_count'] = len(lib_cards)
    audit['cards_summary'] = [
        {
            'card_id': c['card_id'],
            'step': c['step'],
            'task_title': c['task_title'],
            'source_key_count': len(c['source_keys']),
            'has_corpus_example': bool(c['corpus_examples']),
        }
        for c in cards
    ]

    cards_path = out_dir / 'xingyue_cards.jsonl'
    with cards_path.open('w', encoding='utf-8') as fh:
        for card in cards:
            fh.write(json.dumps(card, ensure_ascii=False) + '\n')

    contracts_path = out_dir / 'step_artifact_contracts.json'
    contracts_path.write_text(json.dumps(STEP_ARTIFACT_CONTRACTS, ensure_ascii=False, indent=2), encoding='utf-8')

    audit_path = out_dir / 'coverage_audit.json'
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    # Reset module caches so subsequent calls pick up freshly exported cards
    global _LOADED_CACHE, _LIBRARY_CACHE
    _LOADED_CACHE = None
    _LIBRARY_CACHE = None
    return audit


_LOADED_CACHE: list[dict[str, Any]] | None = None
_LIBRARY_CACHE: list[dict[str, Any]] | None = None


def _soften_xingyue_voice(text: str) -> str:
    """Soften legacy prescriptive/ban phrasing from read-only DB or playbook blocks into natural Xingyue voice."""
    s = str(text or '')
    if not s:
        return ''
    for old, new in (
        ('跨界防串味红线', '跨界风味边界'),
        ('毒点红线', '常见问题'),
        ('法律红线', '法律边界'),
        ('红线', '边界'),
        ('严禁', '避开'),
        ('严防', '留意避开'),
        ('切忌', '避开'),
        ('绝不', '不'),
        ('必须', '需要'),
        ('禁止', '避开'),
        ('不得', '不宜'),
        ('严查', '重点核查'),
        ('杜绝', '避开'),
        ('务必', '注意'),
        ('自由组合融合令', '组合融合参考'),
        ('定死', '定清'),
        ('（干湿鞋底、钟表快慢、熄灭烟灰）', '（贴合本书世界观的细微异状）'),
        ('每章至少埋 1 处与众人证词轻微冲突的物证细节', '在合适节点埋下与众人说法或既有常识轻微错位的细节线索'),
        ('避开把仙侠写成刑侦验物证、仓库查账或人人开口讨价还价的公堂申冤戏。', '仙侠中的悬疑与交锋仍以修道风物、灵机异状与宗门因果承载，不写成脱离世界观的现代刑侦或公堂审案。'),
    ):
        s = s.replace(old, new)
    return s


def load_operational_cards(workspace_dir: Path | str | None = None) -> list[dict[str, Any]]:
    """Load purified built-in Xingyue operational cards, optionally appending non-conflicting custom cards."""
    global _LOADED_CACHE
    if workspace_dir is None and _LOADED_CACHE is not None:
        return _LOADED_CACHE
    rows = [dict(c) for c in BUILTIN_OPERATIONAL_CARDS]
    builtin_ids = {str(c.get('card_id') or '') for c in rows}
    if workspace_dir is not None:
        fp = Path(workspace_dir) / 'materials_by_step' / 'operational_cards' / 'xingyue_cards.jsonl'
        if fp.is_file():
            try:
                for ln in fp.read_text(encoding='utf-8').splitlines():
                    if not ln.strip():
                        continue
                    obj = json.loads(ln)
                    cid = str(obj.get('card_id') or '')
                    if cid and cid not in builtin_ids and cid not in ('OP-S4-06',):
                        rows.append(obj)
            except Exception:
                pass
    if workspace_dir is None:
        _LOADED_CACHE = rows
    return rows


def load_library_craft_cards(
    *,
    workspace_dir: Path | str | None = None,
    library_db: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Load purified, approved `craft_technique_cards` from `library.db` (read-only, cached)."""
    global _LIBRARY_CACHE
    if workspace_dir is None and library_db is None and _LIBRARY_CACHE is not None:
        return _LIBRARY_CACHE

    candidates: list[Path] = []
    if library_db is not None:
        candidates.append(Path(library_db))
    if workspace_dir is not None:
        candidates.append(Path(workspace_dir) / 'library' / 'library.db')
    candidates.append(Path(__file__).resolve().parents[2] / 'workspace' / 'library' / 'library.db')

    lib_path = next((p for p in candidates if p.is_file()), None)
    if lib_path is None:
        return []

    out: list[dict[str, Any]] = []
    try:
        conn = sqlite3.connect(f'file:{lib_path}?mode=ro', uri=True)
        for row in conn.execute(
            'SELECT id, source_kind, title, genre_tags_json, excluded_genres_json, '
            'target_steps_json, craft_dimension, scene_slot, pattern_text, boundary_text, example_quote '
            'FROM craft_technique_cards WHERE status = ?',
            ('approved',),
        ):
            cid = str(row[0] or '').strip()
            if not cid or cid in QUARANTINED_LIBRARY_CARD_IDS:
                continue
            title = str(row[2] or '').strip()
            pattern = str(row[8] or '').strip()
            boundary = str(row[9] or '').strip()
            if not title or not pattern:
                continue
            blob = f'{title} {pattern} {boundary}'
            if any(bad in blob for bad in _LIBRARY_DOGMA_TOKENS):
                continue
            try:
                gtags = [str(x).strip() for x in (json.loads(row[3] or '[]') or ()) if str(x).strip()]
            except Exception:
                gtags = []
            try:
                ex_genres = [str(x).strip() for x in (json.loads(row[4] or '[]') or ()) if str(x).strip()]
            except Exception:
                ex_genres = []
            try:
                tsteps = [str(x).strip() for x in (json.loads(row[5] or '[]') or ()) if str(x).strip()]
            except Exception:
                tsteps = []
            out.append({
                'card_id': cid,
                'source_layer': 'library_playbook',
                'source_kind': str(row[1] or '').strip(),
                'task_title': title,
                'genre_tags': gtags,
                'excluded_genres': ex_genres,
                'target_steps': tsteps,
                'craft_dimension': str(row[6] or '').strip(),
                'scene_slot': str(row[7] or '').strip(),
                'actions_and_questions': [pattern[:220]],
                'boundary': boundary[:150],
                'good_example': str(row[10] or '').strip()[:150],
                'micro_cue': pattern[:110],
            })
        conn.close()
    except Exception:
        return []

    if workspace_dir is None and library_db is None:
        _LIBRARY_CACHE = out
    return out


_TROPE_TO_SLOTS: dict[str, tuple[str, ...]] = {
    # --- 1. 成长与处境 ---
    'TR_SHENGJI': ('payoff', 'climax'),
    'TR_FANREN': ('suspense', 'confrontation'),
    'TR_NIXI': ('payoff', 'climax'),
    'TR_FEICHAI': ('payoff', 'climax'),
    'TR_WUDI': ('payoff', 'climax'),
    'TR_GOUDAO': ('suspense', 'buffer'),
    'TR_MAJIA': ('twist', 'suspense', 'payoff'),
    'TR_DANVZHU': ('payoff', 'confrontation'),
    # --- 2. 机制与玩法 ---
    'TR_TIANFU': ('opening', 'payoff', 'climax'),
    'TR_XUEMAI': ('opening', 'payoff', 'twist'),
    'TR_XITONG': ('payoff', 'opening'),
    'TR_QIANDAO': ('buffer', 'payoff'),
    'TR_MONI': ('twist', 'payoff'),
    'TR_WUXIAN': ('dungeon', 'climax', 'suspense'),
    'TR_GUITAN': ('suspense', 'dungeon', 'twist'),
    'TR_YUSHOU': ('payoff', 'dungeon'),
    'TR_TANAN': ('suspense', 'twist', 'foreshadow'),
    # --- 3. 建设与势力 ---
    'TR_ZHONGTIAN': ('buffer', 'daily'),
    'TR_JIJIAN': ('buffer', 'payoff'),
    'TR_JINGSHANG': ('daily', 'payoff'),
    'TR_JINGYING': ('buffer', 'daily', 'payoff'),
    'TR_JIAZU': ('confrontation', 'buffer', 'foreshadow'),
    'TR_ZONGMEN': ('confrontation', 'daily', 'payoff'),
    'TR_XUEYUAN': ('daily', 'confrontation', 'payoff'),
    'TR_ZHENGBA': ('climax', 'confrontation', 'payoff'),
    'TR_QUANMOU': ('confrontation', 'suspense', 'foreshadow'),
    'TR_KEJU': ('confrontation', 'payoff'),
    'TR_TUNHUO': ('buffer', 'payoff'),
    # --- 4. 都市身份 ---
    'TR_SHENHAO': ('payoff', 'opening'),
    'TR_ZHUIXU': ('confrontation', 'payoff', 'twist'),
    'TR_SHENYI': ('payoff', 'opening'),
    'TR_JIANBAO': ('twist', 'payoff'),
    'TR_NAIBA': ('daily', 'buffer', 'romance'),
    'TR_SHANGZHAN': ('confrontation', 'payoff'),
    # --- 5. 女频核心 ---
    'TR_TUANCHONG': ('daily', 'payoff'),
    'TR_ZHAIDOU': ('confrontation', 'suspense'),
    'TR_GONGDOU': ('confrontation', 'suspense'),
    'TR_NUEZHA': ('confrontation', 'payoff'),
    'TR_TIANCHONG': ('romance', 'daily'),
    'TR_XIANHUN': ('romance', 'confrontation'),
    'TR_HUOZANG': ('romance', 'confrontation'),
    'TR_POJING': ('romance', 'twist'),
    'TR_MENGBAO': ('romance', 'daily'),
    'TR_QIANJIN': ('confrontation', 'twist', 'payoff'),
    # Legacy alias
    'TR_QINGXI': ('daily',),
}


def detect_rhythm_and_slots(
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    tropes: list[str] | tuple[str, ...] | None = None,
    rhythm_hint: str = '',
    explicit_choice: str = '',
    context_text: str = '',
) -> set[str]:
    """Deterministically detect active rhythm / scene slots from genres, tropes (流派), hints & plot text."""
    slots: set[str] = set()
    gset = {str(g).strip().upper() for g in (genre_ids or ()) if str(g).strip()}
    if gset & {'GENRE_YANQING', 'GENRE_GUDAI_YANQING', 'GENRE_XIANDAI_YANQING', 'GENRE_NVXING', 'GENRE_QINGCHUN'}:
        slots.add('romance')
    if gset & {'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_LINGYI', 'GENRE_KONGBU', 'GENRE_SHEHUI'}:
        slots.add('suspense')
    if gset & {'GENRE_YOUXI', 'GENRE_DIANJING', 'GENRE_TIYU', 'GENRE_XUANHUAN', 'GENRE_WUXIA', 'GENRE_QIHUAN', 'GENRE_ZHUTIAN'}:
        slots.add('payoff')
    if gset & {'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_JUNSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI', 'GENRE_MOSHI', 'GENRE_DUSHI', 'GENRE_ZHIYE'}:
        slots.add('confrontation')
    if gset & {'GENRE_XIANSHI', 'GENRE_JIATING', 'GENRE_ERTONG', 'GENRE_TONGHUA', 'GENRE_ERCIYUAN', 'GENRE_QINGXIAOSHUO', 'GENRE_JISHI'}:
        slots.add('daily')

    for tr in (tropes or ()):
        tr_u = str(tr or '').strip().upper()
        if tr_u in _TROPE_TO_SLOTS:
            slots.update(_TROPE_TO_SLOTS[tr_u])

    # High-confidence structured hints (Step 3 stage_engine / beat_role / tension_level / chosen_craft)
    combined_hint = f'{explicit_choice} {rhythm_hint}'.strip()
    combined_all = f'{combined_hint} {context_text[:900]}'
    for slot_name, kws in _RHYTHM_SLOT_SIGNALS.items():
        if any(kw in combined_all for kw in kws):
            slots.add(slot_name)

    # Disambiguate explicit buffer/daily chapters so casual mention of prior crisis doesn't force suspense
    if any(kw in combined_hint for kw in ('缓冲', '收获', '修整', '松弛', '低张力')):
        slots.add('buffer')
        if not any(kw in combined_hint for kw in ('悬疑', '暗流', '惊悚')):
            slots.discard('suspense')
    if any(kw in combined_hint for kw in ('高潮', '决战', '反杀', '爆发', '大比', '亮牌')):
        slots.add('climax')
        slots.add('payoff')
    return slots


def _genre_matches_card(genre_ids: set[str], card_genres: list[str], excluded_genres: list[str]) -> int:
    """Return >0 for exact genre match, 0 for genre-neutral, -1 for mismatch/excluded."""
    if genre_ids and excluded_genres:
        if genre_ids & {g.upper() for g in excluded_genres}:
            return -1
    if not card_genres:
        return 0
    if not genre_ids:
        return -1  # Do not inject genre-specific cards when no genre is specified
    cg_upper = {g.upper() for g in card_genres}
    # Match exact GENRE_* or prefix family (e.g., GENRE_YANQING matches GENRE_GUDAI_YANQING / GENRE_XIANDAI_YANQING)
    if genre_ids & cg_upper:
        return 2
    for g in genre_ids:
        if 'YANQING' in g and 'GENRE_YANQING' in cg_upper:
            return 2
        if 'XUANHUAN' in g and any('XUANHUAN' in c for c in cg_upper):
            return 2
        if 'XIANXIA' in g and any('XIANXIA' in c for c in cg_upper):
            return 2
    return -1


_SLOT_TO_LIB_SLOTS: dict[str, tuple[str, ...]] = {
    'opening': ('opening', 'hook'),
    'suspense': ('foreshadow', 'twist', 'confrontation', 'opening'),
    'buffer': ('daily_light', 'transition', 'progression'),
    'daily': ('daily_light', 'cast_craft', 'dialogue'),
    'climax': ('climax', 'payoff', 'action_reveal'),
    'payoff': ('payoff', 'climax', 'progression'),
    'confrontation': ('confrontation', 'dialogue', 'twist'),
    'romance': ('emotional_shock', 'daily_light', 'dialogue', 'expectation'),
    'transition': ('transition', 'map_switch'),
    'dungeon': ('dungeon_arc', 'action_reveal', 'world_rule'),
    'twist': ('twist', 'foreshadow', 'emotional_shock'),
    'foreshadow': ('foreshadow', 'twist', 'faction_web'),
}


def select_operational_cards(
    step: str,
    *,
    substep: str = '',
    context_text: str = '',
    limit: int = 3,
    workspace_dir: Path | str | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    tropes: list[str] | tuple[str, ...] | None = None,
    rhythm_hint: str = '',
    explicit_choice: str = '',
    include_library_cards: bool = True,
    library_db: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Deterministically select the best `limit` cards by explicit choice -> substep contract -> genre x trope x rhythm x slot.

    - Steps 1-4 & 6: blends core Xingyue skeleton/artifact-contract cards with genre/slot playbook cards from `library.db`.
      When 2+ genres are active (e.g. `GENRE_YANQING + GENRE_DUSHI`), guarantees cross-genre diversity
      so BOTH parent genres contribute a specialized card instead of one genre crowding out the other!
    - Step 5: strictly selects only from ultra-lean Step 5 core micro-cues so Step 5A stays slim.
    """
    step_norm = str(step or '').strip().lower()
    sub_norm = str(substep or '').strip().lower()
    if limit <= 0:
        return []

    ordered_genres = [str(g).strip().upper() for g in (genre_ids or ()) if str(g).strip()]
    gset = set(ordered_genres)
    active_slots = detect_rhythm_and_slots(
        genre_ids=ordered_genres,
        tropes=tropes,
        rhythm_hint=rhythm_hint,
        explicit_choice=explicit_choice,
        context_text=context_text,
    )
    ctx = f'{explicit_choice} {rhythm_hint} {context_text}'
    exp_str = str(explicit_choice or '').strip()

    # Substep contract preference (so 2A gets world cards, 2B gets cast cards, 2C gets relations/schemes/clocks,
    # 3B/3C get chapter-outline/rolling contracts, 6A gets review cards, 6B gets cost-ledger/fact-isolation cards)
    preferred_cids = set(STEP_ARTIFACT_CONTRACTS.get(sub_norm, {}).get('preferred_cards') or ())

    # 1. Score core Xingyue skeleton cards for this step
    base_pool = [c for c in load_operational_cards(workspace_dir) if str(c.get('step') or '').lower() == step_norm]
    scored_base: list[tuple[int, int, dict[str, Any]]] = []
    for idx, card in enumerate(base_pool):
        score = 0
        cid = str(card.get('card_id') or '')
        card_subs = {str(s).strip().lower() for s in (card.get('substeps') or ()) if str(s).strip()}
        if sub_norm:
            if card_subs and sub_norm in card_subs:
                score += 60
            elif cid in preferred_cids:
                score += 36
            elif preferred_cids or (card_subs and sub_norm not in card_subs):
                score -= 22
        title = str(card.get('task_title') or '')
        if exp_str and (exp_str in title or any(t and t in exp_str for t in (card.get('tags') or ()))):
            score += 24
        excl = set(card.get('exclude_rhythms') or ())
        if excl and (active_slots & excl):
            score -= 40
        appl = set(card.get('applicable_rhythms') or ('any',))
        matched_r = active_slots & (appl - {'any'})
        if matched_r:
            score += 12 * len(matched_r)
        elif 'any' in appl:
            score += 2
        for tag in card.get('tags') or ():
            if tag and tag in ctx:
                score += 3
        scored_base.append((-score, idx, card))
    scored_base.sort(key=lambda t: (t[0], t[1]))

    # Step 5A & structural artifact-contract substeps (`1b`, `2c`, `3b`, `3c`, `6b`) strictly use
    # their dedicated Xingyue operational/handoff cards so they never get crowded out by repeated library cards!
    if step_norm == 'step5' or sub_norm in ('6b', '1b', '2c', '3b', '3c') or not include_library_cards or (not gset and not active_slots):
        return [item[2] for item in scored_base[:limit]]

    # 2. Score matching purified library.db playbook cards (225-card breadth across 35 genres x 22 slots)
    lib_target = _STEP_TO_LIB_TARGET.get(step_norm, '')
    lib_pool = load_library_craft_cards(workspace_dir=workspace_dir, library_db=library_db)
    wanted_lib_slots: set[str] = set()
    for s in active_slots:
        wanted_lib_slots.update(_SLOT_TO_LIB_SLOTS.get(s, ()))

    scored_lib: list[tuple[int, int, dict[str, Any]]] = []
    for idx, lcard in enumerate(lib_pool):
        if lib_target and lcard.get('target_steps') and lib_target not in lcard['target_steps']:
            continue
        gm = _genre_matches_card(gset, lcard.get('genre_tags') or [], lcard.get('excluded_genres') or [])
        if gm < 0:
            continue
        # Only pull a library card when it adds genuine genre or slot specialization (not generic filler)
        lslot = str(lcard.get('scene_slot') or '').strip()
        slot_hit = bool(lslot and lslot in wanted_lib_slots)
        title = str(lcard.get('task_title') or '')
        exp_hit = bool(exp_str and (exp_str in title or any(tok in title for tok in re.findall(r'[\u4e00-\u9fff]{2,4}', exp_str))))
        if gm == 0 and not slot_hit and not exp_hit:
            continue
        # Cross-domain supernatural, era & untagged ctc-* firewall: inspect title, pattern, example & boundary so
        # grounded/modern/high-martial genres never pull mismatched ancient-court or sweet-romance ctc-* cards!
        _supernatural_genres = {'GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_QIHUAN', 'GENRE_LINGYI', 'GENRE_KONGBU', 'GENRE_MOSHI', 'GENRE_ZHUTIAN', 'GENRE_YOUXI', 'GENRE_ERCIYUAN'}
        _ancient_genres = {'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_GUDAI_YANQING', 'GENRE_WUXIA'}
        _modern_genres = {'GENRE_DUSHI', 'GENRE_ZHIYE', 'GENRE_XIANSHI', 'GENRE_XIANDAI_YANQING', 'GENRE_DIANJING', 'GENRE_TIYU', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_QINGCHUN'}
        _romance_genres = {'GENRE_YANQING', 'GENRE_XIANDAI_YANQING', 'GENRE_GUDAI_YANQING', 'GENRE_DANMEI', 'GENRE_QINGCHUN'}
        _card_body = f"{title} {' '.join(lcard.get('actions_and_questions') or ())} {lcard.get('good_example') or ''} {lcard.get('boundary') or ''}"
        if gset and not (gset & _supernatural_genres) and any(k in _card_body for k in ('超自然', '灵气', '功法', '修为', '鬼怪', '仙侠', '修仙', '狐狸精', '阳气')):
            continue
        if str(lcard.get('card_id') or '').startswith('ctc-') and not (lcard.get('genre_tags') or ()):
            _is_court_ctc = any(k in _card_body for k in ('太子', '满朝文武', '皇亲国戚', '皇帝', '太后', '朝堂', '侯府', '王爷', '皇宫'))
            _is_romance_ctc = any(k in _card_body for k in ('甜宠', '双洁', '娇气包', '年上', '一见钟情', '生理性喜欢', '决定结婚', '吃瓜'))
            if _is_court_ctc and not (gset & _ancient_genres):
                continue
            if _is_romance_ctc and not (gset & _romance_genres):
                continue
        _example_txt = str(lcard.get('good_example') or '')
        _strip_example = False
        if gset & _ancient_genres and not (gset & _modern_genres):
            if any(k in _example_txt for k in ('电竞', '女大学生', '总裁', '手机', '黑客', '公司', '热搜', '地铁', '学霸')):
                _strip_example = True
        elif gset & _modern_genres and not (gset & _ancient_genres):
            _court_ex = ('上朝', '皇帝', '太后', '太子', '满朝文武', '皇亲国戚')
            _super_ex = ('宗门', '灵石', '法器', '狐狸精', '丹药', '筑基', '金丹', '炼气') if 'GENRE_XIANXIA' not in gset else ()
            if any(k in _example_txt for k in (_court_ex + _super_ex)):
                _strip_example = True
        if _strip_example:
            lcard = {**lcard, 'good_example': ''}
        score = 0
        if exp_hit:
            score += 28
        if gm > 0:
            score += 16
        if slot_hit:
            score += 20
        elif wanted_lib_slots and lslot and lslot not in ('voice', 'open_craft'):
            score -= 6
        if lcard.get('source_kind') in ('builtin_genre_seed', 'living_craft_v9', 'targeted_decomp'):
            score += 4
        for tok in re.findall(r'[\u4e00-\u9fff]{2,3}', title):
            if tok in ctx and tok not in ('写法', '设计', '方法', '规则', '技巧', '三拍', '双账'):
                score += 3
        if score >= 14:
            scored_lib.append((-score, idx, lcard))
    scored_lib.sort(key=lambda t: (t[0], t[1]))

    if not scored_lib or limit == 1:
        return [item[2] for item in scored_base[:limit]]

    # Balanced mix: 1 core Xingyue skeleton card + up to 2 genre/slot library playbook cards.
    # For multi-genre combos (len(ordered_genres) >= 2), pick 1 top card from Genre A and 1 from Genre B!
    lib_quota = 2 if (limit >= 3 and len(scored_lib) >= 2 and gset) else 1
    base_quota = max(1, limit - lib_quota)
    picked: list[dict[str, Any]] = [item[2] for item in scored_base[:base_quota]]
    seen_titles = {str(c.get('task_title') or '') for c in picked}

    if len(ordered_genres) >= 2 and lib_quota >= 2:
        for target_g in ordered_genres[:2]:
            for _, _, lc in scored_lib:
                if len(picked) >= limit:
                    break
                if str(lc.get('task_title') or '') in seen_titles:
                    continue
                if _genre_matches_card({target_g}, lc.get('genre_tags') or [], lc.get('excluded_genres') or []) > 0:
                    picked.append(lc)
                    seen_titles.add(str(lc.get('task_title') or ''))
                    break

    for _, _, lc in scored_lib:
        if len(picked) >= limit:
            break
        if str(lc.get('task_title') or '') not in seen_titles:
            picked.append(lc)
            seen_titles.add(str(lc.get('task_title') or ''))
    # Fill any remaining slot from base pool
    for _, _, bc in scored_base[base_quota:]:
        if len(picked) >= limit:
            break
        if str(bc.get('task_title') or '') not in seen_titles:
            picked.append(bc)
            seen_titles.add(str(bc.get('task_title') or ''))
    return picked[:limit]


def extract_routing_signals_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract `genre_ids`, `tropes` (流派), `rhythm_hint`, and `explicit_choice` from Step 1-4 payloads."""
    if not isinstance(payload, dict):
        return {'genre_ids': [], 'tropes': [], 'rhythm_hint': '', 'explicit_choice': ''}

    genre_ids: list[str] = []
    tropes: list[str] = []
    ref = payload.get('project_card_reference') or {}
    card = (ref.get('card') if isinstance(ref, dict) and isinstance(ref.get('card'), dict) else ref) or {}
    for g in (card.get('genres') or ()):
        if isinstance(g, dict) and g.get('id'):
            gid = str(g['id']).strip()
            if gid and gid not in genre_ids:
                genre_ids.append(gid)
        elif isinstance(g, str) and g.strip() and g.strip() not in genre_ids:
            genre_ids.append(g.strip())
    for g in (payload.get('genre_ids') or ()):
        if isinstance(g, str) and g.strip() and g.strip() not in genre_ids:
            genre_ids.append(g.strip())

    # Parse `combo_profile` (`main_type`, `sub_types`, `tropes`, `label`, `legacy_type_ids`)
    cp = card.get('combo_profile') if isinstance(card.get('combo_profile'), dict) else (
        payload.get('combo_profile') if isinstance(payload.get('combo_profile'), dict) else {}
    )
    for tr in (cp.get('tropes') or payload.get('tropes') or ()):
        t_s = str(tr or '').strip()
        if t_s and t_s not in tropes:
            tropes.append(t_s)
    for lg in (cp.get('legacy_type_ids') or ()):
        lg_s = str(lg or '').strip()
        if lg_s and lg_s not in genre_ids:
            genre_ids.append(lg_s)
    # Also resolve `combo_profile.main_type` and `sub_types` (`AT_*`) into `GENRE_*` even when `legacy_type_ids` is absent!
    if cp:
        try:
            from nw.genre_kb_bridge import resolve_precise_genre_ids
            for rg in resolve_precise_genre_ids(genre_ids, cp):
                if rg and rg not in genre_ids:
                    genre_ids.append(rg)
        except Exception:
            pass
    cp_label = str(cp.get('label') or '').strip()

    detail = payload.get('current_detailed_chapter') if isinstance(payload.get('current_detailed_chapter'), dict) else {}
    rhythm_bits = [
        str(detail.get(k) or '').strip()
        for k in ('stage_engine', 'beat_role', 'tension_level', 'narrative_speed_mix', 'chapter_causal_spine')
        if str(detail.get(k) or '').strip()
    ]
    if cp_label:
        rhythm_bits.append(cp_label)
    explicit_bits = [
        str(detail.get('chosen_craft') or '').strip(),
        str(payload.get('step3_chosen_craft') or '').strip(),
        str(payload.get('chosen_craft') or '').strip(),
        str(card.get('author_constraints') or '').strip()[:120],
    ]
    paradigm_id = str(detail.get('paradigm_id') or payload.get('paradigm_id') or '').strip()
    if not paradigm_id and (genre_ids or cp):
        try:
            from nw.narrative_paradigms import resolve_narrative_paradigm
            p_info = resolve_narrative_paradigm(genre_ids=genre_ids, combo_profile=cp or None)
            paradigm_id = str(p_info.get('id') or '').strip()
        except Exception:
            paradigm_id = ''
    return {
        'genre_ids': genre_ids,
        'tropes': tropes,
        'combo_profile': cp,
        'paradigm_id': paradigm_id,
        'rhythm_hint': ' '.join(rhythm_bits),
        'explicit_choice': ' '.join(b for b in explicit_bits if b),
    }


def render_operational_cards_block(
    step: str,
    *,
    substep: str = '',
    context_text: str = '',
    limit: int = 3,
    compact: bool = False,
    heading: str | None = None,
    workspace_dir: Path | str | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    tropes: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    paradigm_id: str = '',
    rhythm_hint: str = '',
    explicit_choice: str = '',
    include_library_cards: bool = True,
    include_combo_block: bool = True,
    library_db: Path | str | None = None,
) -> str:
    """Render dynamically selected operational + library playbook + 82-card atomic/trope blocks."""
    picked = select_operational_cards(
        step,
        substep=substep,
        context_text=context_text,
        limit=limit,
        workspace_dir=workspace_dir,
        genre_ids=genre_ids,
        tropes=tropes,
        rhythm_hint=rhythm_hint,
        explicit_choice=explicit_choice,
        include_library_cards=include_library_cards,
        library_db=library_db,
    )
    if not picked:
        return ''
    lines: list[str] = []
    if heading:
        lines.append(heading)
    if compact:
        for card in picked:
            cue = _soften_xingyue_voice(str(card.get('micro_cue') or card.get('task_title') or '').strip())
            if cue:
                lines.append(f'- 【{card["card_id"]}】{cue}')
    else:
        for card in picked:
            tag = _soften_xingyue_voice(f'{card["card_id"]}｜{card["task_title"]}')
            lines.append(f'- **【{tag}】**')
            for q in (card.get('actions_and_questions') or ())[:3]:
                lines.append(f'  · {_soften_xingyue_voice(q)}')
            if good := _soften_xingyue_voice(str(card.get('good_example') or '').strip()):
                lines.append(f'  · 示例：{good}')
            if bnd := _soften_xingyue_voice(str(card.get('boundary') or '').strip()):
                lines.append(f'  · 边界：{bnd}')

    # Append exact atomic-type (40/40) x trope (42/42) x combo-synergy (40/40) Xingyue block
    # for Steps 1-4 & 6A only (strictly excluded from Step 5A prose drafting and 6B extraction!)
    step_norm = str(step or '').strip().lower()
    sub_norm = str(substep or '').strip().lower()
    if include_combo_block and step_norm not in ('step5', '5', 'draft_chapter') and sub_norm not in ('5a', '5b', '6b'):
        eff_cp = combo_profile if isinstance(combo_profile, dict) and combo_profile else None
        if eff_cp is None and tropes:
            eff_cp = {'tropes': list(tropes)}
        if eff_cp or genre_ids:
            try:
                from nw.atomic_trope_playbooks import assemble_combo_design_block
                combo_block = assemble_combo_design_block(
                    step_norm,
                    substep=sub_norm,
                    combo_profile=eff_cp,
                    genre_ids=genre_ids,
                    rhythm_hint=rhythm_hint,
                    paradigm_id=paradigm_id,
                    context_text=context_text,
                )
                if combo_block:
                    lines.append('\n' + _soften_xingyue_voice(combo_block))
            except Exception:
                pass
    return '\n'.join(lines)
