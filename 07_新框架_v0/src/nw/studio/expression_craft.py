"""7-Category Contrastive Expression Craft Pack (`expression_craft.py`).

Stores and retrieves concrete, plot-free sentence-level craft contrasts:
  ❌ before_ai  (flat / stiff AI phrasing)
  ✅ after_craft (agile, vivid, subtext-rich prose phrasing)
  💡 why_better  (transferable craft principle)

Tagged across 4 orthogonal dimensions:
  - `category`: 7 core expression craft areas
      1. `persona_register`  男/女/年龄/身份地位专属用词与腔调
      2. `scene_rendering`   场景与氛围描写方式
      3. `dialogue_craft`    语言描写与潜台词交锋
      4. `action_precision`  动作描写与精准动词
      5. `twist_surprise`    意外产生与突发转折方式
      6. `emotion_evocation` 情绪产生与递进外化方式
      7. `inner_vs_outer`    内心想法与表面做法反差
  - `persona_tags`: gender / age / social-status cues (e.g. 上位者, 底层/市井, 女性角色, 少年/年轻, 老成/老江湖, 通用)
  - `genre_tags` / `excluded_genres`: strict cross-genre firewall (e.g. no classical slang in modern urban)
  - `scene_slots`: applicable scene functions (`opening`, `confrontation`, `dialogue`, `action_reveal`, `emotional_shock`, `payoff`, `twist`, `transition`, `daily_light`)

Design rules:
  - Never dump the whole library into a chapter prompt! `select_expression_craft_for_scene(...)`
    picks at most 2–3 highest-relevance, category-diverse contrast cards matching the current
    chapter's genre, scene pressure, and present cast personas.
  - Built-in curated starter cards are seeded idempotently (or evaluated in-memory when no DB row
    overrides them) so every new book benefits from Chapter 1, while reverse-probe promotions and
    author custom cards take top priority.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from nw.studio.catalog import canonical_types
from nw.studio.library_util import encode, timestamp

EXPRESSION_CATEGORIES: tuple[dict[str, str], ...] = (
    {
        'id': 'persona_register',
        'name': '身份/性别/地位专属用词',
        'description': '按男女、年龄、阶层与权力位置区分遣词重心与句式脾气，开口即见身份。',
    },
    {
        'id': 'scene_rendering',
        'name': '场景与氛围描写',
        'description': '用1–2个带温度、声响或光影的活物象压出局势感，替代空洞形容词写景。',
    },
    {
        'id': 'dialogue_craft',
        'name': '语言描写与潜台词',
        'description': '借留半句、装傻反问、借题发挥与打断换话题写出弦外之音，淘汰直白摊牌问答。',
    },
    {
        'id': 'action_precision',
        'name': '动作描写与精准动词',
        'description': '用带力度、目的与物件物理反馈的精准动词立画面，淘汰“微微一笑/缓缓走来”。',
    },
    {
        'id': 'action_pacing',
        'name': '动作节奏与受阻反转',
        'description': '写实硬阻力、负伤或资源代价以及临场变招破局，拒绝顺遂小发明与排班对话秀。',
    },
    {
        'id': 'twist_surprise',
        'name': '意外产生与突发转折',
        'description': '用日常秩序里的微小异常、半拍错位或动作被打断炸出意外，淘汰“突然/就在这时”。',
    },
    {
        'id': 'emotion_evocation',
        'name': '情绪产生与递进外化',
        'description': '借生理失神、注意力跑偏、延迟反应与语速微变让读者感同身受，禁贴情绪标签。',
    },
    {
        'id': 'inner_vs_outer',
        'name': '内心想法与表面做法反差',
        'description': '心里飞快算账、暗怒或发慌，面上却笑脸赔话或顺手借动作掩饰，写活立体层次。',
    },
)

EXPRESSION_CATEGORY_MAP: dict[str, dict[str, str]] = {c['id']: c for c in EXPRESSION_CATEGORIES}
EXPRESSION_CATEGORY_IDS: tuple[str, ...] = tuple(c['id'] for c in EXPRESSION_CATEGORIES)

PERSONA_TAG_PRESETS: tuple[str, ...] = (
    '通用', '男性角色', '女性角色', '上位掌权者', '底层/市井', '年轻锋芒', '老成老江湖', '世家/体面人', '职场/专业人士',
)

EXPRESSION_CRAFT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS expression_craft_cards (
 id TEXT PRIMARY KEY,
 category TEXT NOT NULL DEFAULT 'dialogue_craft',
 title TEXT NOT NULL,
 persona_tags_json TEXT NOT NULL DEFAULT '["通用"]',
 genre_tags_json TEXT NOT NULL DEFAULT '[]',
 excluded_genres_json TEXT NOT NULL DEFAULT '[]',
 scene_slots_json TEXT NOT NULL DEFAULT '[]',
 before_ai TEXT NOT NULL,
 after_craft TEXT NOT NULL,
 why_better TEXT NOT NULL,
 source_kind TEXT NOT NULL DEFAULT 'curated',
 source_id TEXT NOT NULL DEFAULT '',
 priority INTEGER NOT NULL DEFAULT 50,
 status TEXT NOT NULL DEFAULT 'approved',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS expr_craft_cat_status ON expression_craft_cards(category, status);
'''

_MODERN_GENRES = ['GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_XUANYI', 'GENRE_SAIBO', 'GENRE_KEHUAN', 'GENRE_XIANDAI_YANQING']
_CULTIVATION_WUXIA_GENRES = ['GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_WUXIA', 'GENRE_QIHUAN']
_HISTORICAL_COURT_GENRES = ['GENRE_LISHI', 'GENRE_GUDAI_YANQING', 'GENRE_GONGTING']
_ANCIENT_GENRES = [*_CULTIVATION_WUXIA_GENRES, *_HISTORICAL_COURT_GENRES]

# High-craft, 100% original starter cards covering all 7 categories x genders/statuses/registers.
BUILTIN_EXPRESSION_CARDS: tuple[dict[str, Any], ...] = (
    # 1. persona_register (male / female / authority / street / noble)
    {
        'id': 'exp-builtin-persona-authority',
        'category': 'persona_register',
        'title': '上位掌权者开口：不解释道理，只给条件与期限',
        'persona_tags': ['上位掌权者', '老成老江湖'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'dialogue', 'payoff'],
        'before_ai': '他威严地说道：“你应该明白我的规矩，如果你不按我说的做，后果是非常严重的，希望你好好考虑清楚。”',
        'after_craft': '他连眼皮都没抬，只拿指节在桌面上敲了两下：“天黑前把缺口填平。填不平，明天换个手脚利索的人来管库。”',
        'why_better': '上位者的压迫感来自省去多余威胁词、直接把人当可替换棋子处理，短句定规矩比长篇威吓更有分量。',
        'priority': 60,
    },
    {
        'id': 'exp-builtin-persona-female-poised',
        'category': 'persona_register',
        'title': '清醒女性/体面角色交锋：礼数周全却寸步不让',
        'persona_tags': ['女性角色', '世家/体面人', '职场/专业人士'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'dialogue', 'emotional_shock'],
        'before_ai': '她冷冷地看着他，语气坚定地说：“你别以为我好欺负，我才不会听你的安排，这件事我绝对不同意。”',
        'after_craft': '她把茶杯往他手边推了半寸，笑意客气得挑不出毛病：“话说到这份上，我倒省了客套。这单子谁签的字谁兜底，我不替人擦鞋，也不拦着谁发财。”',
        'why_better': '不用“冷冷地/坚定地”硬拗强硬，先用体面动作稳住礼数，再借轻描淡写的反话划清利害红线，锋芒更耐品。',
        'priority': 60,
    },
    {
        'id': 'exp-builtin-persona-street-young',
        'category': 'persona_register',
        'title': '市井/底层年轻主角：拿身边俗事算明账、带活人锐气',
        'persona_tags': ['男性角色', '底层/市井', '年轻锋芒'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'confrontation', 'payoff', 'daily_light'],
        'before_ai': '他愤怒地反驳道：“你们这是明显的不公平！我辛辛苦苦干了这么久，你们怎么能克扣我的报酬？”',
        'after_craft': '他把袖口一撸，顺手抄起算盘拍在柜面上：“上月三十担货是我一肩一肩扛进仓的，少给三两银子，怎么，剩下的算我倒贴茶水钱？”',
        'why_better': '市井活人讲理不喊抽象的“公平”，而是直接报具体苦劳与实在账目，再加一句带刺反问，瞬间立住人物阶层与脾气。',
        'priority': 60,
    },
    # 2. scene_rendering (including 7-method paragraphing & standalone location anchor cuts)
    {
        'id': 'exp-builtin-paragraph-cut-ancient',
        'category': 'scene_rendering',
        'title': '换场地点独立成段＋视线转焦分段＋独句重音',
        'persona_tags': ['通用'],
        'genre_tags': _ANCIENT_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['opening', 'transition', 'confrontation', 'payoff'],
        'before_ai': '他收好玉牌赶到了外门演武坪，坪上已经排了很多人，东边高台上坐着一位白衣师姐，北边主案的周执事正抬头向高台行礼，轮到他按掌时石碑一下裂开了。',
        'after_craft': '他收好玉牌，便向外门演武坪赶去。 / 演武大坪，青石案前早已排起长队。 / 排入队尾，他目光扫向东侧高台——栏边立着一道素白身影，腰悬内门青玉牌。 / 视线收回正北主案，坐堂的周执事正停下算珠，向高台那边欠了欠身。 / 轮到他按掌吐气，石碑当场自顶至底裂开一道深缝。',
        'why_better': '方向矢量过门、新地点短段定场、两处视线转焦与独句硬结果各立自然段（“/”处换空行），空间切镜清晰且极具呼吸感。',
        'priority': 66,
    },
    {
        'id': 'exp-builtin-paragraph-cut-modern',
        'category': 'scene_rendering',
        'title': '现代切场地点独立成段＋主体动作分离＋独句定音',
        'persona_tags': ['通用'],
        'genre_tags': _MODERN_GENRES,
        'excluded_genres': _ANCIENT_GENRES,
        'scene_slots': ['opening', 'transition', 'confrontation', 'payoff'],
        'before_ai': '陈默合上电脑赶到十七楼投决会议室，里面已经坐满了各部门主管，长桌尽头的顾总正翻着损耗表，财务副总冲他使了个眼色，他把冷链原单拍在桌上全场都没声音了。',
        'after_craft': '合上笔记本电脑，陈默便向十七楼投决室赶去。 / 远航大厦十七楼，第一会议室。 / 长桌两侧已坐满各事业部主管。陈默推门入座，目光落向主位——顾清澜正低头翻看三季度冷链损耗表。 / 对面财务副总端起茶杯，朝他这边轻轻摇了摇头。 / 陈默将那叠加盖红章的原始磅单平推到桌心。',
        'why_better': '过门桥段、地点定场短段、主位焦点、他人动作反应与关键动作独句分层切开（“/”处换空行），竖屏阅读一目了然。',
        'priority': 66,
    },
    {
        'id': 'exp-builtin-scene-atmosphere',
        'category': 'scene_rendering',
        'title': '用1–2个带温度与声响的活物象压出场面氛围',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'confrontation', 'transition'],
        'before_ai': '夜晚的街道非常昏暗寒冷，气氛十分压抑，让人感到一种莫名的不安，仿佛随时会有危险发生。',
        'after_craft': '巷口那盏接触不良的路灯滋滋闪了两下，把积水里的倒影切得支离破碎。风灌进领口，带着半截湿烟头的焦味，身后那串脚步声也恰好在这时候停住了。',
        'why_better': '删掉“压抑/不安/仿佛有危险”等结论词，只写灯响、风味和骤停的脚步声，读者大脑自己就会补出紧绷感。',
        'priority': 58,
    },
    {
        'id': 'exp-builtin-scene-ancient',
        'category': 'scene_rendering',
        'title': '朝堂/高门空间落笔：借器物温差与礼制座次显威压（限历史/古言/宫廷）',
        'persona_tags': ['通用'],
        'genre_tags': _HISTORICAL_COURT_GENRES,
        'excluded_genres': ['GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_WUXIA', 'GENRE_DUSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_XUANYI'],
        'scene_slots': ['opening', 'confrontation', 'payoff'],
        'before_ai': '大殿里金碧辉煌，气氛庄严肃穆，众位大臣坐在高位上，目光凌厉地注视着下方的官员，给人巨大的压迫感。',
        'after_craft': '堂上炭盆烧得正旺，暖气却只拢在三阶青玉座周围；阶下青砖泛着湿冷，茶烟飘到半空便被穿堂风撕散。上首没人叫起，连廊外檐滴落水的声音都显得格外刺耳。',
        'why_better': '历史朝堂与高门戏用“上首暖炭 vs 阶下湿冷”的礼制空间留白，不跨界套用到仙侠山野场景。',
        'priority': 58,
    },
    {
        'id': 'exp-builtin-xianxia-dao-atmosphere',
        'category': 'scene_rendering',
        'title': '仙侠/玄幻山门与灵机气口：写天地气机、丹火剑鸣与风物，禁公堂奏折与验尸腔',
        'persona_tags': ['通用'],
        'genre_tags': _CULTIVATION_WUXIA_GENRES,
        'excluded_genres': ['GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_GUDAI_YANQING', 'GENRE_DUSHI', 'GENRE_XUANYI', 'GENRE_KEHUAN', 'GENRE_SAIBO'],
        'scene_slots': ['opening', 'transition', 'solo_research', 'confrontation'],
        'before_ai': '“弟子不敢。”他应得干脆，伸手揭开盒盖，当着案前众人捏起一粒灰丸奉至案心，“按宗门定例，只是丹皮沾了炭霜，怕误了执事过目。”',
        'after_craft': '山风卷过丹坪，炉口余火还在青石缝里明明灭灭。他打开木盒，随手拿出一粒灰丹递过去：“撤火早了半刻，外头落了层松烟灰，里头药力没散。”指尖一捻，灰壳裂开道细缝，一缕清苦药香顺风散开。',
        'why_better': '用顺口大白话动词（打开、拿出、递过去）配山风炉火与药香灵机，彻底扔掉“弟子不敢/怕误了过目/奉至案心”这类衙门公堂验尸腔。',
        'priority': 75,
    },
    {
        'id': 'exp-builtin-plain-spoken-storyteller',
        'category': 'action_precision',
        'title': '大白话利落白描与说书呼吸：日常动作放心用“拿/看/说/走”，禁拆解慢动作炫词',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'dialogue', 'transition', 'daily_light', 'confrontation'],
        'before_ai': '他颔首应允，旋即伸出右手缓缓揭开木匣顶盖，自其中拈取一枚玉牌奉至桌面正中，沉吟片刻方才开口道：“此事尚需从长计议。”',
        'after_craft': '他点点头，打开木匣拿出那块玉牌放在桌上：“这事急不得，等天亮再看。”',
        'why_better': '真人说书最忌为了避开“拿、放、说”而硬拆成“伸手揭盖→拈取→奉至桌心→沉吟开口”四拍造作慢动作；寻常动作越朴素干净，文章越像活人写的。',
        'priority': 74,
    },
    {
        'id': 'exp-builtin-zero-action-ping-pong',
        'category': 'dialogue_craft',
        'title': '纯对白零微动作快拍（Ping-Pong）：快节奏交锋或拌嘴连续只写话，禁塞茶杯衣袖体操',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['dialogue', 'confrontation', 'daily_light', 'twist'],
        'before_ai': '“你真要去后山？”她端起茶盏抿了一口，目光微闪。“不去等死不成？”他掸了掸袖口灰尘，淡淡道。“那把我也算上。”她放下茶盏，手指轻叩桌面。',
        'after_craft': '“真去后山？” / “不去等死？” / “夜里风大，多带两张火符。” / “早备好了，走不走？” / “走。”',
        'why_better': '话赶话的时候连续三五句零微动作、零“淡淡道/抿茶叩桌”，每句单起一行（“/”处换行），节奏瞬间清爽弹手，彻底治好拖泥带水。',
        'priority': 75,
    },
    {
        'id': 'exp-builtin-non-transactional-human-banter',
        'category': 'dialogue_craft',
        'title': '非交易型活人对话：熟人互损、长辈数落与直脾气人情，拒绝全员讨价还价',
        'persona_tags': ['通用', '年轻锋芒', '女性角色', '男性角色'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['daily_light', 'dialogue', 'opening', 'transition'],
        'before_ai': '师兄看着他道：“我把避瘴丹借给你，你能给我什么筹码？下月份额分我三成，我们才好合作。”他也冷静算账道：“最多两成，但你要替我保密。”',
        'after_craft': '师兄往墙根一蹲，把半葫芦烧刀子丢过来：“行啊，偷摸去寒潭也不叫我，真当我稀罕你那两株破草？” / 他接住葫芦拔开塞子：“寒潭水冷得扎骨头，怕师兄老寒腿犯了。” / “滚蛋，明早我在山口等你，迟了可不替你收尸。”',
        'why_better': '活人关系不是菜市场每句话都在算筹码谈分成；写点嘴硬心暖的笑骂、随口打趣或干脆人情，人物一下就有了血肉体温。',
        'priority': 74,
    },
    # 3. dialogue_craft
    {
        'id': 'exp-builtin-dialogue-subtext',
        'category': 'dialogue_craft',
        'title': '对白藏潜台词：借题发挥、留半句逼对方自己接招',
        'persona_tags': ['通用', '老成老江湖', '女性角色', '上位掌权者'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'dialogue', 'twist'],
        'before_ai': '“你是不是偷偷把消息泄露出去了？别装糊涂，我已经怀疑你很久了！”“我没有，你不要血口喷人！”',
        'after_craft': '“听说昨夜西市那批货还没出城就被人截了胡，手法干净得很，连暗哨换班的时辰都踩得一分不差。”他慢悠悠抿了口茶，“真巧，这班次表上月只誊抄过两份。”',
        'why_better': '不直接指控“你泄密”，只把对方躲不开的巧合轻飘飘摆在桌上，把接话的烫手山芋甩给对手，交锋张力翻倍。',
        'priority': 62,
    },
    # 4. action_precision
    {
        'id': 'exp-builtin-action-verbs',
        'category': 'action_precision',
        'title': '精准动词 + 物件反馈替代“微微/缓缓”套动作',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['action_reveal', 'confrontation', 'payoff'],
        'before_ai': '他微微皱起眉头，眼神一冷，缓缓站起身来，用力把桌子拍了一下，显得非常生气。',
        'after_craft': '椅子腿擦着青砖往后猛退半尺，发出刺耳的尖响。他单手按住案边那本账册，指节发白，震得旁边的砚台跳了半寸，墨汁溅出一串黑点。',
        'why_better': '用椅子擦地声、指节发白和砚台溅墨这三个具象物理后果，直接演出克制不住的怒意与爆发力，完全不碰“微微/缓缓/非常生气”。',
        'priority': 62,
    },
    # 5. twist_surprise
    {
        'id': 'exp-builtin-twist-disruption',
        'category': 'twist_surprise',
        'title': '去“突然/就在这时”：用动作半拍被打断或日常异常引爆意外',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['twist', 'opening', 'hook', 'transition'],
        'before_ai': '一切看起来都很顺利。然而就在这时，突然发生了一件意想不到的事，门被猛地推开了，一个意料之外的人冲了进来。',
        'after_craft': '他刚把印泥按在契约落款处，门轴便发出吱呀一声——本该早就被反锁的偏门外，一只沾着湿泥的靴尖抵住了门缝，硬生生把这枚印章卡在了半空。',
        'why_better': '砍掉“然而就在这时/突然/意想不到”，让正在进行的动作被眼前具体异常硬生生卡住，读者会瞬间跟着一惊。',
        'priority': 60,
    },
    # 6. emotion_evocation
    {
        'id': 'exp-builtin-emotion-physical',
        'category': 'emotion_evocation',
        'title': '情绪外化：借失神、注意力跑偏与延迟反应传递冲击',
        'persona_tags': ['通用', '女性角色', '男性角色'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['emotional_shock', 'payoff', 'confrontation'],
        'before_ai': '听到这个噩耗，他如遭雷击，内心悲痛万分，整个人都呆住了，眼泪止不住地流了下来。',
        'after_craft': '那句话落进耳朵里，他第一反应居然是低头看了眼锅里——粥已经扑出来浇灭了火苗，灶台滋滋冒着白烟。他伸手去拧开关，拧了两圈才发现自己拧的是反方向。',
        'why_better': '人遭遇真正重击时往往大脑先宕机、动作失灵，写这种反常的笨拙细节，比写“悲痛万分/如遭雷击”戳心十倍。',
        'priority': 62,
    },
    # 7. inner_vs_outer
    {
        'id': 'exp-builtin-inner-outer-contrast',
        'category': 'inner_vs_outer',
        'title': '内心惊涛骇浪 vs 表面风轻云淡的反差落笔',
        'persona_tags': ['通用', '老成老江湖', '男性角色', '女性角色'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'emotional_shock', 'twist', 'payoff'],
        'before_ai': '他心里非常紧张害怕，担心对方发现自己的破绽，但他还是强装镇定地笑了笑说没事。',
        'after_craft': '后背早被冷汗浸透了，心里一瞬间闪过三条撤离路线——要是对方下一句问起印鉴来历，今天这扇门怕是走不出去。可他手上却稳稳把茶壶提起来，给对方满上八分，顺口笑道：“这点小事也劳动您亲自跑一趟，倒显得我办事不力了。”',
        'why_better': '先把内心真实的算计与生死估量摊给读者，再紧贴着写面上稳如泰山的动作与客套话，反差越大、代入感与爽感越强。',
        'priority': 64,
    },
    {
        'id': 'exp-builtin-immersed-experience',
        'category': 'scene_rendering',
        'title': '活在人物里亲身经历 + 直白落地，告别旁观解说与微距虚晃',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'confrontation', 'action_reveal', 'twist', 'transition'],
        'before_ai': '正门尚开着。他认准回去的几处落脚点，打算先试清这点异样，有一处不对就退。交手后对方倒在路口，手指在石面划了一下，便再没动静。',
        'after_craft': '回头望了一眼，出口那道门还敞着，透进一抹暮色。他扫过脚下几块干石落脚处——趁外头还没彻底落黑，先摸清古怪底细，真不对劲扭头便走。片刻后双方交手，他顺势一记重击砸在对方肩背，那人重重摔倒在地，再也没爬起来。',
        'why_better': '从角色自己的眼睛和当下念头走进现场，动作与结果干净直白落地，不站在角色旁边做解说，也不用手指划地这类虚晃微动作装深沉。',
        'priority': 70,
    },
    # 8. Multi-genre respectful interactive rounds, villain self-interested advice & zero-explain cards (v6.9)
    {
        'id': 'exp-builtin-respectful-ask-advise-xianxia',
        'category': 'dialogue_craft',
        'title': '仙侠/江湖同门自然交谈：带着修行体感随口提醒，不搞刑侦查账与公文客套',
        'persona_tags': ['女性角色', '世家/体面人', '上位掌权者'],
        'genre_tags': _CULTIVATION_WUXIA_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['dialogue', 'daily_light', 'opening', 'transition'],
        'before_ai': '她放下茶盏，神色温雅地审视着瓶底编号：“按外事堂定例，这批灵药损耗不对，你打算何时去核对账册？”',
        'after_craft': '她看了一眼他袖口还没散尽的炉火燥气：“林师弟，刚出丹房就急着下山？” / “去南涧采几株寒星草，顺便压压火气。” / “昨晚岭上刚落过雷，涧底雾重，”她顺手抛过一枚避瘴香囊，“早去早回，别往深潭边凑。”',
        'why_better': '仙侠同门说话紧扣炉火、山岭、雷雾等修真风物，顺口自然不端公堂架子，彻底杜绝查批次、对账册的刑侦审计串味。',
        'priority': 70,
    },
    {
        'id': 'exp-builtin-villain-polite-trap-ancient',
        'category': 'dialogue_craft',
        'title': '反派/利益者体面套话：礼貌问打算探底细，“为你好”的建议暗扣私利',
        'persona_tags': ['老成老江湖', '上位掌权者', '世家/体面人'],
        'genre_tags': _ANCIENT_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['dialogue', 'confrontation', 'twist'],
        'before_ai': '管事笑面如狐，心里盘算着把调包灵髓塞给陈安糊弄过去，阴阳怪气道：“杂役出身别不知好歹，赶紧收下滚蛋。”',
        'after_craft': '魏照壁拱手拦在道口：“陈师弟头回领头等灵髓，今夜便要闭门炼化，还是先去剑峰听剑？”“弟子根基浅，先留着稳一稳。”“这批货封得久，开了泥封搁一宿药性要散三成，”魏照壁抬手指了指外事院方向，“今夜先服半瓶试试火候，若嫌燥热，明早拿空瓶来找我换新的。”',
        'why_better': '绝不把反派动机写成旁白解说，也不堆砌「笑吟吟/温声笑道/省得白白糟蹋」等套词；反派体面发问探底、话里暗藏收空瓶毁证私心，读者一眼看穿。',
        'priority': 66,
    },
    {
        'id': 'exp-builtin-respectful-ask-advise-urban',
        'category': 'dialogue_craft',
        'title': '都市/职场体面互动：尊重边界先问方案，依对方虚实回应给务实建议',
        'persona_tags': ['职场/专业人士', '女性角色', '男性角色'],
        'genre_tags': _MODERN_GENRES,
        'excluded_genres': _ANCIENT_GENRES,
        'scene_slots': ['dialogue', 'confrontation', 'daily_light'],
        'before_ai': '林总语气平静却带着几分欣赏地说：“你这份合同有漏洞，听我的，今晚把补充条款签了。”',
        'after_craft': '“陈工，垫资协议的回款节点押在第三方验收后。”林晚把文件夹推回桌边，“你原本打算怎么跟他们谈？”陈安合上笔帽：“先走法务把尾款压回三成。”“三成他们多半会拿工期卡你，”林晚点到即止，“把验收标准拆成两笔节点单签，主动权好拿些。”',
        'why_better': '不播报语气表情、不堆客套废话；带职场称呼尊重发问，听完方案直接给硬核落地建议即收口，利落有成年人边界。',
        'priority': 66,
    },
    {
        'id': 'exp-builtin-pragmatic-respect-apocalypse',
        'category': 'dialogue_craft',
        'title': '末世/科幻/军事务实分寸：不端古风长礼，带称呼问打算再给实战建议',
        'persona_tags': ['男性角色', '女性角色', '老成老江湖'],
        'genre_tags': ['GENRE_MOSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_JUNSHI', 'GENRE_YOUXI', 'GENRE_DIANJING'],
        'excluded_genres': _ANCIENT_GENRES,
        'scene_slots': ['dialogue', 'confrontation', 'action_reveal'],
        'before_ai': '周队长冷冷命令道：“别废话，拿上枪跟我走西门，这是命令。”',
        'after_craft': '“老陈，西闸口巡逻车十分钟后换班，电网上挂着两只蚀铁兽。”周明推过半盒弹药，“硬穿还是绕排水管？”陈安扫了眼油表：“油只够绕半圈，趁换班三分钟撞西门。”周明点点头：“把车灯拆了贴墙滑行，后备箱留我半桶柴油，右翼缺口我来卡。”',
        'why_better': '末世硬核题材不端古礼不水废话，靠谱同伴带称呼直问方案、顺手补一条实战筹码建议，短促有硬货。',
        'priority': 66,
    },
    {
        'id': 'exp-builtin-zero-explain-zero-telemetry',
        'category': 'inner_vs_outer',
        'title': '去旁白替人解释与去语气微笑播报：眼前动静说完即止，把趣味留给读者',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['dialogue', 'confrontation', 'twist', 'emotional_shock', 'opening'],
        'before_ai': '他从小在山里长大，深知这种野兽非常记仇，因此神色凝重地提醒同伴千万不能掉以轻心，心里已经做好了撤退的准备。',
        'after_craft': '草叶上的血珠还没干透，顺着风飘来一股腥臊气。他蹲下摸了摸泥里的爪印：“刚走不到半刻钟，往东边林子去了。把火折子灭了，跟紧我。”',
        'why_better': '砍掉旁白报履历、神色播报和心理总结，用顺口短句直接演现场眼见与一句人话叮嘱，干净又有画面。',
        'priority': 69,
    },
    {
        'id': 'exp-builtin-protagonist-resonance-small-detail',
        'category': 'emotion_evocation',
        'title': '微小生活实感与自主取舍生共鸣：让读者自己“如果是我也会这样”',
        'persona_tags': ['通用', '底层/市井', '年轻锋芒'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'daily_light', 'emotional_shock', 'transition'],
        'before_ai': '陈安看着灵石心里非常踏实欢喜，觉得自己熬了一年终于有了资本，暗暗发誓一定要好好修炼出人头地。',
        'after_craft': '陈安把刚领的几块碎灵石倒在桌上，挑出成色最亮的两块收好——下月换寒泉丹就指望它们了。剩下的拢进掌心，吹灭油灯盘膝坐好。',
        'why_better': '不写心理结论词，只写贴合日常处境的随手取舍，读者自然代入主角的实在生活感。',
        'priority': 67,
    },
    # 9. Protagonist solo practice, uncontrived value mirror, natural elder recognition & cast vitality
    {
        'id': 'exp-builtin-solo-high-value-research',
        'category': 'scene_rendering',
        'title': '主角独处摸索修炼/技艺：省去洗漱琐事，用白描短句写活试错与灵机变化',
        'persona_tags': ['通用', '底层/市井', '年轻锋芒'],
        'genre_tags': _CULTIVATION_WUXIA_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['solo_research', 'opening', 'transition'],
        'before_ai': '回到院子后，他扫完地、烧水洗漱、清点完月例，盘腿修炼了一夜，感觉修为精进了不少。',
        'after_craft': '夜风从窗缝灌进来，吹得灯苗直晃。陈安并指按在剑脊上，试着把丹田那缕热气往剑尖送——刚过三寸，真气噗地散了，震得虎口发麻。他甩了甩手，改照白天看来的法子先沉肩放慢呼吸，再送一缕过去。剑锋嗡地轻响了一声，映出一线淡青微光。',
        'why_better': '省去起居流水账，也不用查账修水渠式的工程写法；紧贴修真练剑本身的发力、失败与灵机亮起，白话短句鲜活好看。',
        'priority': 68,
    },
    {
        'id': 'exp-builtin-solo-research-general',
        'category': 'scene_rendering',
        'title': '主角独处琢磨破局（通用）：贴着手头活计试错定主意，不背账本说明书',
        'persona_tags': ['通用', '底层/市井', '年轻锋芒'],
        'genre_tags': [],
        'excluded_genres': ['GENRE_XIANXIA'],
        'scene_slots': ['solo_research', 'opening', 'transition'],
        'before_ai': '回到屋里后他整理完东西，心里清楚外面竞争激烈、时间只剩三天，决定明天更加努力找出办法。',
        'after_craft': '屋里只亮着一盏台灯。他把白天拍回来的三张路口照片摊开，拿红笔连出两条拐弯线——前两次送货都是在西巷口慢了半拍。他在地图背面圈出老渡口那条近道，拎起外套出了门。',
        'why_better': '顺着手头具体事物想清楚卡点、当场拿定主意出门，像活人做事一样干脆，零旁白说教。',
        'priority': 69,
    },
    {
        'id': 'exp-builtin-uncontrived-value-mirror',
        'category': 'inner_vs_outer',
        'title': '各人各有活法与奔头：顺口招呼各走各路，不端架子不嘲讽同辈',
        'persona_tags': ['通用', '年轻锋芒', '底层/市井'],
        'genre_tags': _CULTIVATION_WUXIA_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['daily_light', 'solo_research', 'transition'],
        'before_ai': '同门整天只知道喝酒吹牛，陈安冷笑一声心想这群庸才不思进取，自己早晚把他们远远甩在身后。',
        'after_craft': '廊下几个师兄正围着火盆烤山雀，周朗举着木签招呼他：“刚猎的肥雀，过来吃两口暖暖身子？” / 陈安笑着摆摆手：“你们先吃，我趁风停去崖边把那套步法走顺。”拎着竹剑便上了后坡。',
        'why_better': '同门有烟火人情，主角有自己的心气，两句家常招呼清清爽爽，完全不靠贬低旁人或摆冷脸装深沉。',
        'priority': 67,
    },
    {
        'id': 'exp-builtin-pragmatic-earn-superior-favor',
        'category': 'dialogue_craft',
        'title': '真手艺赢得前辈另眼相看：凭一眼内行门道说话，不搞工程审计汇报',
        'persona_tags': ['上位掌权者', '年轻锋芒', '世家/体面人'],
        'genre_tags': _CULTIVATION_WUXIA_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['dialogue', 'confrontation', 'payoff'],
        'before_ai': '陈安递上损耗核对表，汇报道：“长老，按定例斜开排水沟可省两成精铁、折算两成功勋，请长老画押核准。”',
        'after_craft': '炉盖一揭，满屋焦苦气。几个弟子面面相觑，谁也不敢吭声。 / “不是火大了，”陈安看了一眼炉底青灰，“是赤阳草投早了半息，吸干了寒泉水气。” / 老丹师停下蒲扇，抬头打量他两眼，随手丢过一只药篓：“明早辰时来东炉，替我看火。”',
        'why_better': '彻底戒掉“按定例折算两成功勋画押”的现代审计汇报腔；用一句内行真话接前辈随手丢药篓的洒脱反应，仙门师长气度立现。',
        'priority': 68,
    },
    {
        'id': 'exp-builtin-stratified-desires-cast',
        'category': 'emotion_evocation',
        'title': '群像各有当下追求与算盘：用一两笔动作与视线带出立场落差',
        'persona_tags': ['通用', '世家/体面人', '年轻锋芒'],
        'genre_tags': ['GENRE_XIANXIA', 'GENRE_WUXIA'],
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['confrontation', 'twist'],
        'before_ai': '围观的人见陈安赢了，有的立刻崇拜地夸他厉害，有的嫉妒得眼睛发红、大骂陈安走了狗屎运。',
        'after_craft': '石阶下周朗盯着那枚进山牌，手里的茶盘歪了半寸。廊柱边沈青璃收回搭在剑柄上的视线——刚才那场硬拼，陈安明明左肩受了暗伤却稳稳藏住三成暗劲没掀桌，倒是比满院爱显摆家底的人难看透得多。',
        'why_better': '只用一两笔动作与视线带出各人当下算盘与眼界落差，不拉长篇心理讲评，也不让配角排队上来发表感想。',
        'priority': 66,
    },
    # 10. Strong plot obstacle, setback-to-reversal & present-tense action cards (v7.1 anti-hollow-plot anchors)
    {
        'id': 'exp-builtin-live-obstacle-and-reversal',
        'category': 'action_pacing',
        'title': '真实受阻与临场变招破局：拒绝一帆风顺小发明与排班对话秀',
        'persona_tags': ['通用', '年轻锋芒'],
        'genre_tags': ['GENRE_XIANXIA', 'GENRE_WUXIA'],
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['action_reveal', 'confrontation', 'twist', 'payoff'],
        'before_ai': '陈安轻松拿出早已备好的机关图纸，大家纷纷称赞，对手无话可说，长老立刻奖了他一块甲等令牌。',
        'after_craft': '秦锐一剑压下来，剑背重重磕在陈安右腕。半条臂膀瞬间麻透，竹剑差点脱手。围观弟子哄地叫起好来，魏照壁在台下已经伸手去合账册。陈安没硬顶，借麻劲矮身贴进秦锐中门，左肘抵死对方剑格，顺势一脚踹开其下盘虚步。秦锐收势不及，整个人撞翻石栏摔下演武台。',
        'why_better': '先让主角实打实受阻吃亏、对手占上风、局势逼近绝境，再借临场观察破绽变招翻盘——比顺水推舟拿奖抓人十倍。',
        'priority': 71,
    },
    {
        'id': 'exp-builtin-live-obstacle-general',
        'category': 'action_pacing',
        'title': '真实受阻与结果直落（通用/玄幻/高武）：硬扛吃亏后顺势变招落结果',
        'persona_tags': ['通用', '年轻锋芒'],
        'genre_tags': [],
        'excluded_genres': ['GENRE_XIANXIA'],
        'scene_slots': ['action_reveal', 'confrontation', 'twist', 'payoff'],
        'before_ai': '对手气势汹汹地扑过来，嘴里大喊着要废掉主角。主角冷笑一声运转力量，瞬间震飞对手，飞出去两丈远重重摔在地上。',
        'after_craft': '短刃斜削过来，他架起铁柄硬挡，刃口擦着左袖拉出一道血口。对手压腕再进，他不退反矮身顶进中门，左掌扣死腕骨、右肘顺劲撞在对方肋下。那人闷哼一声岔了气，踉跄撞在石壁上，短刃当场脱手。',
        'why_better': '零战吼零旁白解释，动作直落吃亏与反制结果，不把一件事拆三句铺排形容。',
        'priority': 71,
    },
    {
        'id': 'exp-builtin-present-tense-action-no-flashback',
        'category': 'scene_rendering',
        'title': '现在发生时短句直推现场：拒绝中途过去时倒叙总结与神色播报',
        'persona_tags': ['通用'],
        'genre_tags': ['GENRE_XIANXIA', 'GENRE_WUXIA'],
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['opening', 'action_reveal', 'confrontation', 'transition'],
        'before_ai': '他站定在碑前。半月前他在废桩坪劈过六截断桩，发现底座积潮，因此今天神色平和地一掌拍出。',
        'after_craft': '寒潭水漫过膝盖，冰得骨缝发紧。陈安沉肩运起沉劲诀，右掌刚压向水面，一股阴寒气猛地顺经脉反冲上来。喉头涌上一股铁锈味，他呛出半口冷水，硬生生退上青石。寻常低阶聚气丹压不住寒煞——林外忽然惊起一阵鸦鸣，两道黑影正追着一只血狐掠过断崖。',
        'why_better': '用清亮短句直接演活此刻正在发生的修炼受挫与突发险情，绝不中途停下来倒叙半月前干过什么，更不播报神色平和。',
        'priority': 71,
    },
)


def _card_id(category: str, title: str, source_kind: str, source_id: str) -> str:
    h = hashlib.sha256(f'{category}|{title}|{source_kind}|{source_id}'.encode('utf-8')).hexdigest()[:14]
    return f'exp-{h}'


def ensure_builtin_expression_cards(conn: sqlite3.Connection) -> int:
    """Idempotently seed curated starter expression cards if not yet present."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'expression_craft_cards' not in tables:
        conn.executescript(EXPRESSION_CRAFT_SCHEMA)
    existing_ids = {r[0] for r in conn.execute('SELECT id FROM expression_craft_cards')}
    now = timestamp()
    inserted = 0
    for c in BUILTIN_EXPRESSION_CARDS:
        if c['id'] in existing_ids:
            continue
        conn.execute(
            '''INSERT INTO expression_craft_cards
               (id, category, title, persona_tags_json, genre_tags_json, excluded_genres_json,
                scene_slots_json, before_ai, after_craft, why_better,
                source_kind, source_id, priority, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                c['id'],
                c['category'],
                c['title'],
                encode(c.get('persona_tags') or ['通用']),
                encode(canonical_types(list(c.get('genre_tags') or ())) if c.get('genre_tags') else []),
                encode(canonical_types(list(c.get('excluded_genres') or ())) if c.get('excluded_genres') else []),
                encode(c.get('scene_slots') or []),
                c['before_ai'],
                c['after_craft'],
                c['why_better'],
                'curated',
                c['id'],
                int(c.get('priority', 50)),
                'approved',
                now,
                now,
            ),
        )
        inserted += 1
    return inserted


def _row_to_card(row: sqlite3.Row) -> dict[str, Any]:
    cat = str(row['category'] or 'dialogue_craft')
    return {
        'id': row['id'],
        'category': cat,
        'category_name': (EXPRESSION_CATEGORY_MAP.get(cat) or {}).get('name', cat),
        'title': row['title'],
        'persona_tags': json.loads(row['persona_tags_json'] or '["通用"]'),
        'genre_tags': json.loads(row['genre_tags_json'] or '[]'),
        'excluded_genres': json.loads(row['excluded_genres_json'] or '[]'),
        'scene_slots': json.loads(row['scene_slots_json'] or '[]'),
        'before_ai': row['before_ai'],
        'after_craft': row['after_craft'],
        'why_better': row['why_better'],
        'source_kind': row['source_kind'],
        'source_id': row['source_id'],
        'combo_id': str(row['combo_id'] or '') if 'combo_id' in set(row.keys()) else '',
        'priority': int(row['priority'] or 50),
        'status': row['status'],
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def upsert_expression_craft_card(
    conn: sqlite3.Connection,
    *,
    category: str,
    title: str,
    before_ai: str,
    after_craft: str,
    why_better: str,
    persona_tags: list[str] | tuple[str, ...] = ('通用',),
    genre_tags: list[str] | tuple[str, ...] = (),
    excluded_genres: list[str] | tuple[str, ...] = (),
    scene_slots: list[str] | tuple[str, ...] = (),
    source_kind: str = 'manual',
    source_id: str = '',
    combo_id: str = '',
    priority: int = 80,
    status: str = 'approved',
    card_id: str | None = None,
) -> dict[str, Any]:
    ensure_builtin_expression_cards(conn)
    cat = category if category in EXPRESSION_CATEGORY_MAP else 'dialogue_craft'
    t_clean = str(title or '').strip()[:100]
    b_clean = str(before_ai or '').strip()[:360]
    a_clean = str(after_craft or '').strip()[:420]
    w_clean = str(why_better or '').strip()[:300]
    if not t_clean or not b_clean or not a_clean:
        raise ValueError('用词技巧卡必须包含标题、原本写法(before_ai)与灵动改写(after_craft)')
    ptags = [str(x).strip()[:30] for x in (persona_tags or ('通用',)) if str(x).strip()] or ['通用']
    gtags = canonical_types(list(genre_tags)) if genre_tags else []
    excl = canonical_types(list(excluded_genres)) if excluded_genres else []
    slots = [str(x).strip()[:40] for x in (scene_slots or ()) if str(x).strip()]
    cid = card_id or _card_id(cat, t_clean, source_kind, source_id)
    now = timestamp()
    existing = conn.execute('SELECT created_at FROM expression_craft_cards WHERE id=?', (cid,)).fetchone()
    created = existing['created_at'] if existing else now
    combo_val = str(combo_id or '').strip()[:40]
    cols = {c[1] for c in conn.execute('PRAGMA table_info(expression_craft_cards)').fetchall()}
    if 'combo_id' in cols:
        conn.execute(
            '''INSERT OR REPLACE INTO expression_craft_cards
               (id, category, title, persona_tags_json, genre_tags_json, excluded_genres_json,
                scene_slots_json, before_ai, after_craft, why_better,
                source_kind, source_id, priority, status, created_at, updated_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, cat, t_clean, encode(ptags), encode(gtags), encode(excl), encode(slots),
                b_clean, a_clean, w_clean or '改用具体动作、物件反馈或潜台词替代抽象直白叙述。',
                str(source_kind or 'manual')[:40], str(source_id or '')[:80],
                max(1, min(100, int(priority))),
                status if status in ('approved', 'draft', 'disabled') else 'approved',
                created, now, combo_val,
            ),
        )
    else:
        conn.execute(
            '''INSERT OR REPLACE INTO expression_craft_cards
               (id, category, title, persona_tags_json, genre_tags_json, excluded_genres_json,
                scene_slots_json, before_ai, after_craft, why_better,
                source_kind, source_id, priority, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, cat, t_clean, encode(ptags), encode(gtags), encode(excl), encode(slots),
                b_clean, a_clean, w_clean or '改用具体动作、物件反馈或潜台词替代抽象直白叙述。',
                str(source_kind or 'manual')[:40], str(source_id or '')[:80],
                max(1, min(100, int(priority))),
                status if status in ('approved', 'draft', 'disabled') else 'approved',
                created, now,
            ),
        )
    row = conn.execute('SELECT * FROM expression_craft_cards WHERE id=?', (cid,)).fetchone()
    return _row_to_card(row)


def list_expression_craft_cards(
    conn: sqlite3.Connection,
    *,
    category: str | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    persona_tag: str | None = None,
    scene_slot: str | None = None,
    status: str | None = 'approved',
    limit: int = 100,
) -> list[dict[str, Any]]:
    strict_combo = str(combo_id or '').strip()
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    db_cards: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if 'expression_craft_cards' in tables:
        cols = {c[1] for c in conn.execute('PRAGMA table_info(expression_craft_cards)').fetchall()}
        if strict_combo and 'combo_id' not in cols:
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append('status=?')
            params.append(status)
        if category and category in EXPRESSION_CATEGORY_MAP:
            clauses.append('category=?')
            params.append(category)
        if strict_combo:
            clauses.append('combo_id=?')
            params.append(strict_combo)
        sql = 'SELECT * FROM expression_craft_cards'
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        sql += ' ORDER BY priority DESC, updated_at DESC'
        for r in conn.execute(sql, params).fetchall():
            card = _row_to_card(r)
            seen_ids.add(card['id'])
            db_cards.append(card)
    if strict_combo:
        out_strict: list[dict[str, Any]] = []
        for card in db_cards:
            if persona_tag and persona_tag not in card['persona_tags'] and '通用' not in card['persona_tags']:
                continue
            if scene_slot and card['scene_slots'] and scene_slot not in card['scene_slots']:
                continue
            out_strict.append(card)
            if len(out_strict) >= limit:
                break
        return out_strict
    # Merge any unseeded built-in curated cards in-memory (legacy non-combo calls only)
    if not status or status == 'approved':
        for c in BUILTIN_EXPRESSION_CARDS:
            if c['id'] in seen_ids:
                continue
            if category and category in EXPRESSION_CATEGORY_MAP and c['category'] != category:
                continue
            db_cards.append({
                'id': c['id'],
                'category': c['category'],
                'category_name': (EXPRESSION_CATEGORY_MAP.get(c['category']) or {}).get('name', c['category']),
                'title': c['title'],
                'persona_tags': list(c.get('persona_tags') or ['通用']),
                'genre_tags': canonical_types(list(c.get('genre_tags') or ())) if c.get('genre_tags') else [],
                'excluded_genres': canonical_types(list(c.get('excluded_genres') or ())) if c.get('excluded_genres') else [],
                'scene_slots': list(c.get('scene_slots') or []),
                'before_ai': c['before_ai'],
                'after_craft': c['after_craft'],
                'why_better': c['why_better'],
                'source_kind': 'curated',
                'source_id': c['id'],
                'combo_id': '',
                'priority': int(c.get('priority', 50)),
                'status': 'approved',
                'created_at': '',
                'updated_at': '',
            })
    db_cards.sort(key=lambda c: (-int(c.get('priority') or 50), str(c.get('updated_at') or ''), str(c.get('id') or '')))
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    out: list[dict[str, Any]] = []
    for card in db_cards:
        if want_genres:
            if set(card['excluded_genres']) & want_genres:
                continue
            if card['genre_tags'] and not (set(card['genre_tags']) & want_genres):
                continue
        if persona_tag and persona_tag not in card['persona_tags'] and '通用' not in card['persona_tags']:
            continue
        if scene_slot and card['scene_slots'] and scene_slot not in card['scene_slots']:
            continue
        out.append(card)
        if len(out) >= limit:
            break
    return out


def _detect_scene_persona_and_slots(scene_body: dict[str, Any], char_cards: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
    """Infer active persona cues (gender/status) and scene slots from scene_body + present characters."""
    personas: set[str] = set()
    cast_blob = ' '.join(
        str(b.get(k) or '')
        for c in (char_cards or ())
        for b in [c.get('body') if isinstance(c.get('body'), dict) else c]
        if isinstance(b, dict)
        for k in ('role', 'identity_and_appearance', 'public_persona', 'personality', 'speech_and_habits', 'memory_anchor')
    )
    if any(k in cast_blob for k in ('女', '她', '小姐', '姑娘', '师姐', '师妹', '皇后', '贵女', '夫人')):
        personas.add('女性角色')
    if any(k in cast_blob for k in ('男', '他', '少年', '公子', '师兄', '小伙')):
        personas.add('男性角色')
    if any(k in cast_blob for k in ('长老', '执事', '皇帝', '家主', '掌门', '上司', '东家', '高官', '掌权', '将军', '王爷')):
        personas.add('上位掌权者')
    if any(k in cast_blob for k in ('杂役', '伙计', '底层', '市井', '穷', '外卖', '小吏', '草根', '码头', '街坊')):
        personas.add('底层/市井')
    if any(k in cast_blob for k in ('老江湖', '掌柜', '老滑头', '圆滑', '城府', '世故', '老成')):
        personas.add('老成老江湖')
    if any(k in cast_blob for k in ('年轻', '少年', '新人', '初出茅庐')):
        personas.add('年轻锋芒')
    if any(k in cast_blob for k in ('世家', '体面', '贵族', '书香')):
        personas.add('世家/体面人')
    if any(k in cast_blob for k in ('律师', '医生', '总监', '经理', '警官', '职场', '顾问')):
        personas.add('职场/专业人士')

    beats_txt = ' '.join(str(b) for b in (scene_body.get('plot_beats') or ()) if b) if isinstance(scene_body.get('plot_beats'), list) else ''
    scene_blob = ' '.join(
        str(scene_body.get(k) or '')
        for k in (
            'title', 'chapter_synopsis', 'chapter_causal_spine', 'obstacle_and_reversal',
            'goal', 'conflict', 'choice', 'planned_result', 'chapter_payoff', 'chapter_hook',
            'emotional_arc', 'entering_state', 'function',
        )
    ) + ' ' + beats_txt
    # The director's materialized scene is closer to the task than a genre
    # label or a character's biography. Do not guess an action scene on a miss.
    script = [row for row in scene_body.get('chapter_script') or () if isinstance(row, dict)]
    if script:
        scene_blob = ' '.join(str(row.get(k) or '') for row in script for k in (
            'scene_header', 'action_and_natural_turn', 'action_and_drama_flow', 'focus_and_omission',
            'protagonist_inner_shift', 'solo_thinking_and_prep', 'dialogue_filter_result',
        ))
    slots: set[str] = set()
    if any(row.get('solo_thinking_and_prep') for row in script) or scene_body.get('protagonist_solo_space'):
        slots.add('solo_research')
    if any(row.get('dialogue_filter_result') for row in script):
        slots.add('dialogue')
    if any(k in scene_blob for k in ('对峙', '对质', '试探', '交锋', '施压', '谈判', '质问')):
        slots.add('confrontation')
        slots.add('dialogue')
    if any(k in scene_blob for k in ('爽', '反杀', '打脸', '翻盘', '筹码', '落袋', '逼宫')):
        slots.add('payoff')
    if any(k in scene_blob for k in (
        '斗法', '出剑', '交手', '打斗', '拼杀', '爆发', '破境', '一拳', '剑气', '试力', '裂碑',
        '暗算', '伏击', '追捕', '突围', '险境', '受阻', '截胡', '搏杀', '对决', '危机',
        '重剑', '逼斗', '栽赃', '暗箭', '反噬', '铁索', '脱险', '冲关', '爆胎', '截停', '反锁',
    )):
        slots.add('action_reveal')
    if any(k in scene_blob for k in ('独处', '钻研', '试错', '推演', '拆解', '剖桩', '实测', '高价值', '闭关', '修炼')):
        slots.add('solo_research')
    if any(k in scene_blob for k in ('礼貌', '问打算', '问策', '谈判', '劝说', '委婉', '套话', '建议', '商议', '商量', '交谈', '询问', '开口', '招呼')):
        slots.add('dialogue')
    if any(k in scene_blob for k in ('闲聊', '打趣', '日常', '家常', '师兄', '师姐', '师父', '同门', '喝酒', '吃饭', '夜话', '嘱咐', '告别')):
        slots.add('daily_light')
        slots.add('dialogue')
    if any(k in scene_blob for k in ('意外', '反转', '突变', '惊变', '破局', '揭晓')):
        slots.add('twist')
    if any(k in scene_blob for k in ('情绪', '崩溃', '动摇', '心痛', '暗怒', '拉扯', '戒备', '失态')):
        slots.add('emotional_shock')
    if any(k in scene_blob for k in ('转场', '承接', '次日', '入夜', '开篇', '首场')):
        slots.add('transition')
    if not slots and not script:
        slots.add('scene_rendering')
    return personas, slots


def select_expression_craft_for_scene(
    conn: sqlite3.Connection | None,
    *,
    genre_ids: list[str] | tuple[str, ...] = (),
    combo_id: str | None = None,
    scene_body: dict[str, Any] | None = None,
    char_cards: list[dict[str, Any]] | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Select the top 2–3 most relevant, category-diverse contrastive expression craft cards for Step 5.

    Layered retrieval with strict cross-combo & cross-genre firewall:
      - Layer 1: exact `combo_id` cards (+24 priority bonus)
      - Layer 2: same-genre & universal curated base cards (`combo_id == ''`, respecting `excluded_genres`,
        NEVER borrowing from another `combo_id`) to guarantee high-quality contrastive craft anchors.
    """
    strict_combo = str(combo_id or '').strip()
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if conn is not None:
        try:
            if strict_combo:
                for c in list_expression_craft_cards(conn, combo_id=strict_combo, status='approved', limit=80):
                    seen_ids.add(c['id'])
                    candidates.append({**c, '_layer': 'combo_exact'})
            for c in list_expression_craft_cards(conn, genre_ids=list(want_genres) or None, combo_id=None, status='approved', limit=120):
                if c['id'] in seen_ids:
                    continue
                if strict_combo and str(c.get('combo_id') or '').strip():
                    continue
                seen_ids.add(c['id'])
                candidates.append({**c, '_layer': 'genre_base'})
        except sqlite3.Error:
            candidates = []

    # Always merge unseen genre-appropriate curated builtins in-memory so read-only DBs
    # immediately gain newly added multi-genre respectful-dialogue & anti-explain craft cards.
    for c in BUILTIN_EXPRESSION_CARDS:
        if c['id'] in seen_ids:
            continue
        gtags = set(canonical_types(list(c.get('genre_tags') or ()))) if c.get('genre_tags') else set()
        excl = set(canonical_types(list(c.get('excluded_genres') or ()))) if c.get('excluded_genres') else set()
        if want_genres:
            if excl & want_genres:
                continue
            if gtags and not (gtags & want_genres):
                continue
        elif gtags:
            # Without explicit genre_ids, never inject genre-locked (e.g. apocalypse/sci-fi) cards into unknown scenes
            continue
        seen_ids.add(c['id'])
        candidates.append({
            **c,
            'category_name': (EXPRESSION_CATEGORY_MAP.get(c['category']) or {}).get('name', c['category']),
            'source_kind': 'curated',
            '_layer': 'genre_base',
        })

    has_scene_context = bool(scene_body)
    personas, slots = _detect_scene_persona_and_slots(scene_body or {}, char_cards or [])
    is_action_scene = 'action_reveal' in slots
    is_solo_scene = 'solo_research' in slots
    is_dialogue_focus = 'dialogue' in slots
    combat_tokens = ('震退', '拳头', '一拳', '剑气', '打飞', '劈碎', '斗法', '打斗', '交手', '一掌', '杀招', '护卫')

    scored: list[tuple[int, dict[str, Any]]] = []
    for card in candidates:
        card_slots = set(card.get('scene_slots') or ())
        card_cat = str(card.get('category') or '')
        if scene_body and scene_body.get('chapter_script') and not (slots & card_slots):
            continue
        if has_scene_context and not is_action_scene:
            card_blob = ' '.join(str(card.get(k) or '') for k in ('title', 'before_ai', 'after_craft', 'why_better'))
            if card_slots == {'action_reveal'} or any(tok in card_blob for tok in combat_tokens):
                continue
        score = int(card.get('priority') or 50)
        if card.get('_layer') == 'combo_exact':
            score += 24
        elif card.get('source_kind') in ('reverse_probe', 'manual'):
            score += 22
        card_genres = set(card.get('genre_tags') or ())
        if want_genres and (card_genres & want_genres):
            # Prevent genre-tagged dialogue cards from hijacking pure action/solo scenes!
            score += 18 if (card_cat != 'dialogue_craft' or is_dialogue_focus) else 6
        card_personas = set(card.get('persona_tags') or ())
        persona_hits = len(card_personas & personas)
        if persona_hits:
            score += 14 * min(2, persona_hits)
        elif '通用' in card_personas:
            score += 4
        slot_hits = len(card_slots & slots)
        if slot_hits:
            score += 12 * min(2, slot_hits)
        # Slot-primary gravity: action/conflict scenes prioritize action_pacing & scene_rendering;
        # solo_research scenes prioritize solo/scene_rendering; dialogue cards only lead on explicit dialogue beats!
        if is_action_scene and card_cat in ('action_pacing', 'scene_rendering') and ('action_reveal' in card_slots or 'twist' in card_slots):
            score += 26
        elif is_solo_scene and not is_dialogue_focus and 'solo_research' in card_slots:
            score += 24
        elif is_dialogue_focus and card_cat == 'dialogue_craft':
            score += 14
        if card.get('_layer') == 'combo_exact' and has_scene_context and card_slots and slot_hits == 0 and persona_hits == 0:
            continue
        scored.append((score, card))

    scored.sort(key=lambda kv: (-kv[0], kv[1].get('id', '')))

    picked: list[dict[str, Any]] = []
    used_cats: set[str] = set()
    for _sc, card in scored:
        cat = str(card.get('category') or '')
        if cat in used_cats:
            continue
        used_cats.add(cat)
        picked.append({k: v for k, v in card.items() if k != '_layer'})
        if len(picked) >= max(1, min(4, int(limit))):
            break
    return picked
