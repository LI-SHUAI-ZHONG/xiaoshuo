"""Character Archetype Atlas & 26-Card Cognition-Driven Attitude Expression Matrix (`character_atlas.py`).

Core Narrative Principle:
  - Interpersonal attitude is NEVER triggered by an omniscient "objective power level".
    It is strictly triggered by each character's OWN subjective `perceived_tier` (how high/low
    they currently believe the target is) and `knows_about_target` (what they believe is true).
  - Because the protagonist's status/strength evolves continuously, the protagonist's perceived
    tier lives inside EACH OTHER CHARACTER'S `asymmetric_relations` (`perceived_tier`,
    `surface_attitude`, `true_attitude`). Only characters who witness or learn of a change
    update their perceived tier and perform an attitude shift; uninformed characters keep
    their old cognition and old disdain/contempt, preserving information-gap payoff!

Provides:
  1. `ATTITUDE_EXPRESSION_MATRIX`: 20 core interpersonal attitudes across 4 lineages +
     6 high-impact physical-action attitude-shift templates (26 total), each detailing
     4 channels (dialogue, micro-action/distance, concrete behavior, inner monologue/tell).
  2. `CHARACTER_ATLAS`: 6 role-function archetypes (`protagonist`, `low_tier_antagonist`,
     `core_antagonist`, `key_ally`, `power_broker`, `authority_figure`) defined via
     `[self_tier x attitudes toward superior/peer/subordinate + leverage_root + shift action]`.
  3. SQLite tables `character_atlas_entries` and `attitude_expression_cards` in `library.db`
     with idempotent seeding and read-only-safe selection helpers for Steps 2, 4, and 5.
"""
from __future__ import annotations

import hashlib
import re
import json
import sqlite3
from typing import Any

from nw.studio.catalog import canonical_types
from nw.studio.library_util import encode, timestamp

ROLE_FUNCTIONS: tuple[dict[str, str], ...] = (
    {'id': 'protagonist', 'name': '主角核心位', 'description': '读者代入与故事感受中心：带着自己的处境、眼界与执念面对世事，在一次次真实取舍中成长破局。'},
    {'id': 'low_tier_antagonist', 'name': '前期阻力/对照角色', 'description': '贴合本书题材生态的现实障碍或观念对立面，推动主角迈出第一步而非千篇一律的脸谱刁难。'},
    {'id': 'core_antagonist', 'name': '核心宿敌/高阶对手', 'description': '立场坚定、手腕在线、有自身合理目标与底气，与主角形成理念、资源或命运级的正面碰撞。'},
    {'id': 'key_ally', 'name': '核心盟友/可转化对手', 'description': '自带独立生活与底线，随共同经历或见识主角真本事后自然转变态度，绝非随叫随到的工具人。'},
    {'id': 'power_broker', 'name': '关键中间人/局势枢纽', 'description': '身处多方交汇处、各有分寸与考量，因自身立场或旧交情自然串联消息与局势变化。'},
    {'id': 'authority_figure', 'name': '高位掌权者/规则标尺', 'description': '惜字如金、按自身格局定规则与界限，充当现实压迫源或主角长远跃迁的参照标尺。'},
)
ROLE_FUNCTION_MAP: dict[str, dict[str, str]] = {r['id']: r for r in ROLE_FUNCTIONS}

ATTITUDE_LINEAGES: tuple[dict[str, str], ...] = (
    {'id': 'cold_pressure', 'name': '冷压与轻蔑谱系'},
    {'id': 'probing_game', 'name': '试探与博弈谱系'},
    {'id': 'deference_pressure', 'name': '退让与承压谱系'},
    {'id': 'affinity_tension', 'name': '亲近与情感拉扯谱系'},
    {'id': 'attitude_shift', 'name': '态度骤转·动作外化（高光记忆点）'},
)
ATTITUDE_LINEAGE_MAP: dict[str, dict[str, str]] = {x['id']: x for x in ATTITUDE_LINEAGES}

CHARACTER_ATLAS_SCHEMA = '''
CREATE TABLE IF NOT EXISTS character_atlas_entries (
 id TEXT PRIMARY KEY,
 role_function TEXT NOT NULL DEFAULT 'key_ally',
 title TEXT NOT NULL,
 self_tier TEXT NOT NULL DEFAULT '中位',
 gender_profile TEXT NOT NULL DEFAULT '通用',
 genre_tags_json TEXT NOT NULL DEFAULT '[]',
 excluded_genres_json TEXT NOT NULL DEFAULT '[]',
 vs_superior TEXT NOT NULL DEFAULT '',
 vs_peer TEXT NOT NULL DEFAULT '',
 vs_subordinate TEXT NOT NULL DEFAULT '',
 leverage_root TEXT NOT NULL DEFAULT '',
 shift_trigger_and_action TEXT NOT NULL DEFAULT '',
 relation_chain_hint TEXT NOT NULL DEFAULT '',
 source_kind TEXT NOT NULL DEFAULT 'curated',
 status TEXT NOT NULL DEFAULT 'approved',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS atlas_role_status ON character_atlas_entries(role_function, status);

CREATE TABLE IF NOT EXISTS attitude_expression_cards (
 id TEXT PRIMARY KEY,
 lineage TEXT NOT NULL DEFAULT 'probing_game',
 attitude_key TEXT NOT NULL,
 name TEXT NOT NULL,
 genre_tags_json TEXT NOT NULL DEFAULT '[]',
 excluded_genres_json TEXT NOT NULL DEFAULT '[]',
 trigger_cognition TEXT NOT NULL DEFAULT '',
 perceived_tier_scope TEXT NOT NULL DEFAULT '通用',
 keywords_json TEXT NOT NULL DEFAULT '[]',
 dialogue_channel TEXT NOT NULL DEFAULT '',
 action_channel TEXT NOT NULL DEFAULT '',
 behavior_channel TEXT NOT NULL DEFAULT '',
 inner_channel TEXT NOT NULL DEFAULT '',
 source_kind TEXT NOT NULL DEFAULT 'curated',
 status TEXT NOT NULL DEFAULT 'approved',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS att_lineage_status ON attitude_expression_cards(lineage, status);
'''

# ── Complete 20 Core Attitudes + 6 Attitude-Shift Physical-Action Templates (26 total) ──
BUILTIN_ATTITUDE_CARDS: tuple[dict[str, Any], ...] = (
    # 1. Cold Pressure Lineage (5)
    {
        'id': 'att-disdain', 'lineage': 'cold_pressure', 'attitude_key': 'disdain', 'name': '漠视与无视',
        'trigger_cognition': '认定对方位阶远低于自己、构不成任何威胁或交易价值',
        'perceived_tier_scope': '视对方远低于自己（上对下）',
        'keywords': ['漠视', '无视', '懒得理', '不屑', '当空气', '敷衍'],
        'dialogue_channel': '不接对方话茬，直接越过其向旁人下令或反问“这人谁放进来的”；回复不超过半句。',
        'action_channel': '眼皮不抬、继续翻账/拭剑/拨炭，连转身朝向对方都省了，保持居高物理距离。',
        'behavior_channel': '直接跳过对方的诉求推进自己的议程，或让随从代为打发。',
        'inner_channel': '心里压根不记对方名字，只在被打断节奏时闪过一丝嫌烦。',
    },
    {
        'id': 'att-contempt', 'lineage': 'cold_pressure', 'attitude_key': 'contempt', 'name': '轻蔑与看低',
        'trigger_cognition': '自恃有靠山或阶层优势，认定对方是没根基的软柿子（如欺下媚上的低阶反派）',
        'perceived_tier_scope': '视对方低于自己（上对下/中对下）',
        'keywords': ['轻蔑', '看不起', '看低', '鄙夷', '轻视', '踩低', '刁难', '狗眼看人低'],
        'dialogue_channel': '用施舍或挑刺口气给对方定价，夹杂贬损称呼（“就凭你”“外门杂役也配”）。',
        'action_channel': '下巴微扬、用指背拨开对方递来的物件，或故意把对方晾在阶下站着不赐座。',
        'behavior_channel': '借规矩克扣份额、当众点出对方的窘迫或把脏活累活甩给对方立威。',
        'inner_channel': '暗自拿踩低对方来确认自己的体面与优越感，完全没防备对方藏着后手。',
    },
    {
        'id': 'att-sarcasm', 'lineage': 'cold_pressure', 'attitude_key': 'sarcasm', 'name': '讽刺与阴阳怪气',
        'trigger_cognition': '对对方心怀不满或嫉妒，但受规则/场合限制不便直接动手，改用言语刺痛',
        'perceived_tier_scope': '平级竞争或体面人交锋',
        'keywords': ['讽刺', '阴阳', '挖苦', '嘲讽', '冷嘲', '夹枪带棒', '软钉子'],
        'dialogue_channel': '明褒暗贬、借夸对方“好本事/好福气”精准揭开最痛的旧疤，语尾拖长带笑。',
        'action_channel': '嘴角挂着客气笑意，目光却慢悠悠扫过对方破绽处（旧衣袖/空手/缺席的靠山）。',
        'behavior_channel': '当着外人面“好心”替对方圆场，实则把对方的难堪摊在明面上。',
        'inner_channel': '盯着对方会不会当场失态发火，盼着对方先沉不住气坏了规矩。',
    },
    {
        'id': 'att-hostility', 'lineage': 'cold_pressure', 'attitude_key': 'hostility', 'name': '敌意与杀机',
        'trigger_cognition': '认定对方触碰死线或构成直接生存/利益威胁，准备动真格清除阻力',
        'perceived_tier_scope': '任意位阶（生死/底线冲突）',
        'keywords': ['敌意', '杀机', '杀意', '狠厉', '威逼', '翻脸', '死敌'],
        'dialogue_channel': '废话骤减、称呼变冷或直呼全名，只抛最后通牒式的二选一。',
        'action_channel': '主动逼近压迫距离、手指扣上剑柄/桌沿/门闩，目光锁死对方喉间或持物之手。',
        'behavior_channel': '封死退路、切断对方援手或直接亮出硬筹码/武力压场。',
        'inner_channel': '冷静评估动手代价与善后方式，计算一击彻底摁死对方的胜算。',
    },
    {
        'id': 'att-condescension', 'lineage': 'cold_pressure', 'attitude_key': 'condescension', 'name': '居高施恩与俯视怜悯',
        'trigger_cognition': '认定自己掌控全局，施舍一点甜头即可收买或驯服弱者',
        'perceived_tier_scope': '视对方低于自己（上位对下位）',
        'keywords': ['施恩', '怜悯', '施舍', '赏赐', '宽容', '高高在上', '大度'],
        'dialogue_channel': '口气温和体恤，却字字替对方做主（“念你不易，这回便不追究，拿去吧”）。',
        'action_channel': '随手把银钱/令牌抛在案头或让下属递过去，自己连身子都不必前倾。',
        'behavior_channel': '用极低成本的小恩惠换取对方长期顺从，同时隐晦展示随时收回的权力。',
        'inner_channel': '笃定对方别无选择只能感恩戴德，把对方按死在从属生态位里。',
    },
    # 2. Probing & Game Lineage (4)
    {
        'id': 'att-vigilance', 'lineage': 'probing_game', 'attitude_key': 'vigilance', 'name': '警惕与防备',
        'trigger_cognition': '看不透对方底细或怀疑对方来者不善，先保退路再谈其他',
        'perceived_tier_scope': '视对方实力/背景未知或略高于自己',
        'keywords': ['警惕', '防备', '戒备', '提防', '留心', '戒心', '谨慎'],
        'dialogue_channel': '答话留三分余地，多用反问把球踢回去，绝不主动交底或承诺死数。',
        'action_channel': '进门先扫退路与窗闩、站位保持一臂以上安全距，绝不背对对方也不碰来路不明的茶水。',
        'behavior_channel': '不动声色把关键物件收进袖内或压在手肘下，暗中留意对方随从站位。',
        'inner_channel': '飞快核对对方每句话与已知事实的出入，随时准备抽身或反咬。',
    },
    {
        'id': 'att-probing', 'lineage': 'probing_game', 'attitude_key': 'probing', 'name': '试探与套话',
        'trigger_cognition': '怀疑对方握有关键信息或底牌，想在不亮自己底牌的前提下摸清虚实',
        'perceived_tier_scope': '平级或上下博弈',
        'keywords': ['试探', '套话', '摸底', '敲打', '旁敲侧击', '引蛇出洞'],
        'dialogue_channel': '故意抛半真半假的饵料或顺口提一个敏感人名/日期，说完留两拍沉默等对方接茬。',
        'action_channel': '表面漫不经心整理茶具/文书，余光却死盯对方端盏的手、喉结或眼神停顿。',
        'behavior_channel': '先给一个无关痛痒的小让步，观察对方最急着伸手抓哪一块。',
        'inner_channel': '凭对方反应快慢和回避角度，在心里瞬间排掉两个假假设、锁定真破绽。',
    },
    {
        'id': 'att-two-faced', 'lineage': 'probing_game', 'attitude_key': 'two_faced', 'name': '笑面算计（表里反差）',
        'trigger_cognition': '心里把对方当猎物或潜在隐患，但面上必须维持和气、体面或盟友假象',
        'perceived_tier_scope': '平级或中上位掌局者',
        'keywords': ['笑面', '算计', '表面客气', '背地', '阴险', '城府', '笑里藏刀', '虚与委蛇'],
        'dialogue_channel': '满口替对方着想、称兄道弟或亲热寒暄，话尾却悄悄埋进逼对方签字/入局的软条件。',
        'action_channel': '亲手添茶、拍肩让座，动作周到挑不出毛病；一转身或低头瞬间笑意立刻从眼底退干。',
        'behavior_channel': '明面上帮对方解小围，暗地里抽走对方真正的退路或向第三方通风报信。',
        'inner_channel': '心里早把对方的利用价值和弃子时机算清，面上却演得像最热心的熟人。',
    },
    {
        'id': 'att-transactional', 'lineage': 'probing_game', 'attitude_key': 'transactional', 'name': '冷酷交易估价',
        'trigger_cognition': '把对方视为对等或可定价的交易对象，不讲情分只看筹码与止损',
        'perceived_tier_scope': '利益中间人/理性对手',
        'keywords': ['交易', '筹码', '价码', '利益', '买卖', '算账', '定价', '互利'],
        'dialogue_channel': '直奔主题问条件、期限与抵押物，绝不接道德绑架或感情牌。',
        'action_channel': '手指轻叩账本/契约，听见空头许诺时微微往椅背一靠，直到实打实筹码摆上桌才前倾。',
        'behavior_channel': '一手交筹码一手放消息，随时留好对方违约时的反制条款。',
        'inner_channel': '快速折算这笔买卖的风险收益比——只要划算，昨天的对头今天也能合作。',
    },
    # 3. Deference & Pressure Lineage (5)
    {
        'id': 'att-respect', 'lineage': 'deference_pressure', 'attitude_key': 'respect', 'name': '尊敬与敬畏',
        'trigger_cognition': '真心认可对方位阶、实力或眼界远高于自己（或刚亲眼见识对方破局手腕）',
        'perceived_tier_scope': '视对方高于自己（下对上）',
        'keywords': ['尊敬', '敬畏', '恭敬', '佩服', '礼敬', '不敢造次', '尊称'],
        'dialogue_channel': '主动用恰当敬称，汇报先说结论与对对方最有利的选项，不打断对方沉思。',
        'action_channel': '侧身让出半步通道、双手递物、落座只坐半椅，视线落点略低以示礼数。',
        'behavior_channel': '主动替对方扫清外围杂务，或提前透露自己职权内可给的方便。',
        'inner_channel': '暗自庆幸没站错队，仔细揣摩对方每一句弦外之音以免失礼。',
    },
    {
        'id': 'att-flattery', 'lineage': 'deference_pressure', 'attitude_key': 'flattery', 'name': '谄媚与巴结',
        'trigger_cognition': '自认位阶卑微且极度依赖上位者庇护，想借讨好攀附换取油水或靠山',
        'perceived_tier_scope': '下位依附上位（常与对下位轻蔑成对出现）',
        'keywords': ['谄媚', '巴结', '奉承', '讨好', '捧臭脚', '谄笑', '逢迎'],
        'dialogue_channel': '抢着替上位者把话说圆，嘴甜捧高对方，顺带踩低旁边失势的人表忠心。',
        'action_channel': '腰杆微弯、眼色比嘴还快——上位者刚抬手就递茶，刚皱眉就先出声呵斥下人。',
        'behavior_channel': '主动替上位者干不体面的脏活，换取狐假虎威的授权。',
        'inner_channel': '心里盘算着讨好这一回能换多少赏钱或靠山，一旦上位者失势立刻准备换码头。',
    },
    {
        'id': 'att-fear', 'lineage': 'deference_pressure', 'attitude_key': 'fear', 'name': '恐惧与畏缩',
        'trigger_cognition': '认定对方掌握自己生死、把柄或碾压级实力，退无可退',
        'perceived_tier_scope': '视对方具压倒性威胁',
        'keywords': ['恐惧', '害怕', '畏缩', '发怵', '胆寒', '惊慌', '发抖', '怯'],
        'dialogue_channel': '语速骤快急着辩解，或喉头发紧半句卡壳、称呼瞬间拔高求饶。',
        'action_channel': '脚步下意识后撤半寸、掌心攥紧衣角或手抖碰响杯盏，不敢与对方直视超过一秒。',
        'behavior_channel': '慌忙抛出保命筹码、让步妥协，或把责任推给不在场的人求活路。',
        'inner_channel': '脑中一片空白只剩保命本能，悔恨刚才不该招惹这尊煞神。',
    },
    {
        'id': 'att-endurance', 'lineage': 'deference_pressure', 'attitude_key': 'endurance', 'name': '隐忍与憋屈克制',
        'trigger_cognition': '清楚眼下硬拼必吃大亏，被迫承受对方压迫，但绝不认命',
        'perceived_tier_scope': '下位承压蓄势（主角前期高频）',
        'keywords': ['隐忍', '憋屈', '克制', '强压怒火', '忍耐', '低头', '咬牙'],
        'dialogue_channel': '声音压得平且短，只答应底线内不得不应的事，绝不卑微讨饶。',
        'action_channel': '神色平静、不争一时口舌，停顿半拍便给出克制而稳当的答复。',
        'behavior_channel': '顺势扛下眼前的亏，暗地记清关键人和事的变化，稳步攒自己的底气与后手。',
        'inner_channel': '把今日受的压迫和看清的现实记在心里，冷静盘算接下来该怎么走出死局。',
    },
    {
        'id': 'att-guilt-evasion', 'lineage': 'deference_pressure', 'attitude_key': 'guilt_evasion', 'name': '心虚与推责闪躲',
        'trigger_cognition': '自己手里有见不得光的旧事或破绽，察觉对方可能正在逼近真相',
        'perceived_tier_scope': '被戳中软肋的当事人/隐瞒者',
        'keywords': ['心虚', '闪躲', '推责', '敷衍', '搪塞', '掩饰', '理亏'],
        'dialogue_channel': '答非所问、拿“旧规矩/旁人交代的”当挡箭牌，急着把话题往别处引或提早结束交谈。',
        'action_channel': '刻意避开正面回应，语速或动作比平时急了半拍，显出不自然的防备。',
        'behavior_channel': '口头敷衍拖延时间，暗地急着补漏洞或通知背后的人。',
        'inner_channel': '暗自猜测对方究竟知道了多少真相，是在试探自己还是已经摸到了要害。',
    },
    # 4. Affinity & Tension Lineage (6)
    {
        'id': 'att-teasing', 'lineage': 'affinity_tension', 'attitude_key': 'teasing', 'name': '调侃与戏谑',
        'trigger_cognition': '对对方无恶意（或带点居高有趣/熟人亲近），乐于看对方吃瘪后的真实反应',
        'perceived_tier_scope': '平级熟人或随性高人',
        'keywords': ['调侃', '戏谑', '打趣', '逗弄', '揶揄', '玩笑', '损友'],
        'dialogue_channel': '专挑对方无伤大雅的小窘迫打趣，嘴上毒舌却精准避开对方真正的伤口。',
        'action_channel': '懒洋洋倚着门框或抛过一颗果子/小物件，眼底带笑等着看对方炸毛。',
        'behavior_channel': '嘴上笑话对方狼狈，顺手却把救场的东西或线索丢在对方手边。',
        'inner_channel': '觉得这人比周围装模作样的家伙有意思得多，起了一点多看两眼甚至帮一把的兴致。',
    },
    {
        'id': 'att-protective', 'lineage': 'affinity_tension', 'attitude_key': 'protective', 'name': '护短与暗中兜底',
        'trigger_cognition': '已把对方划进“自己人”圈子，容不得外人欺负，但性格别扭不爱肉麻表白',
        'perceived_tier_scope': '长辈/师兄姐/亲密盟友/护短主角',
        'keywords': ['护短', '兜底', '维护', '偏袒', '撑腰', '照应', '挡在身前'],
        'dialogue_channel': '对内嫌弃对方笨手笨脚，对外却寸步不让直接把责任和火力全揽到自己身上。',
        'action_channel': '不着痕迹往前跨半步把人挡在身后，或把更好的吃食/护具直接塞进对方手里不给推辞机会。',
        'behavior_channel': '外人发难时当场冷脸立规矩，事后悄悄替对方补平麻烦却不邀功。',
        'inner_channel': '嘴上骂着“净给我添乱”，心里想的却是“我的人轮不到外人指手画脚”。',
    },
    {
        'id': 'att-trust', 'lineage': 'affinity_tension', 'attitude_key': 'trust_camaraderie', 'name': '信任与并肩默契',
        'trigger_cognition': '共同扛过险局，确认对方底线可靠、关键时刻绝不卖队友',
        'perceived_tier_scope': '核心战友/生死之交',
        'keywords': ['信任', '默契', '并肩', '托付', '自己人', '交底', '战友'],
        'dialogue_channel': '省去客套与解释，三言两语直接分工，甚至敢当面直指对方方案的漏洞。',
        'action_channel': '不用回头便把后背留给对方，递武器/账册时连核对都省了，一个眼神接住行动节拍。',
        'behavior_channel': '危机来临时按约定各守一翼，绝不互相猜忌或临时留私心。',
        'inner_channel': '心里踏实笃定——只要这人在身边，另一侧的破绽就不用自己操心。',
    },
    {
        'id': 'att-ambivalence', 'lineage': 'affinity_tension', 'attitude_key': 'ambivalence', 'name': '纠结拉扯与口是心非',
        'trigger_cognition': '内心被对方触动或存有旧情，但受身份、立场或过往心结制约不敢坦诚',
        'perceived_tier_scope': '情感线/昔日旧友/立场对立却惺惺相惜',
        'keywords': ['纠结', '拉扯', '口是心非', '别扭', '动摇', '心软', '犹豫', '暗恋'],
        'dialogue_channel': '明明关心却偏要冷着语气说“顺路/别误会”，话到嘴边软了半寸又硬掰回去。',
        'action_channel': '伸出去的手停在半空又收回袖里；对方转身离开时目光停留半拍，回头前先错开视线。',
        'behavior_channel': '嘴上说着划清界限，暗地里却记着对方的忌口、旧伤或留着没扔掉的旧物。',
        'inner_channel': '理智一遍遍提醒“立场不同不该心软”，偏偏看见对方吃亏时先乱了方寸。',
    },
    {
        'id': 'att-admiration', 'lineage': 'affinity_tension', 'attitude_key': 'admiration', 'name': '欣赏与刮目相看',
        'trigger_cognition': '亲眼见证对方凭本事、胆识或格局破局，打破了对方的原有低估',
        'perceived_tier_scope': '平级对手或上位者看后辈',
        'keywords': ['欣赏', '刮目相看', '认可', '敬佩', '另眼相看', '折服', '惊艳'],
        'dialogue_channel': '收起先前的敷衍或轻佻，认真叫出对方全名，开始用平级论事的口吻抛出真问题。',
        'action_channel': '原本靠在椅背上的身子微微坐直，合上折扇/放下茶盏，头一回正眼打量对方。',
        'behavior_channel': '愿意破例给对方一次真正的机会、筹码或平等谈判席位。',
        'inner_channel': '暗叹自己先前看走了眼——这人绝非池中之物，早晚会成气候。',
    },
    {
        'id': 'att-betrayal-chill', 'lineage': 'affinity_tension', 'attitude_key': 'betrayal_chill', 'name': '失望寒心与抽离',
        'trigger_cognition': '确认对方触碰底线、背叛信任或一再让人心寒，不再抱有幻想',
        'perceived_tier_scope': '决裂前的亲近关系/旧盟友',
        'keywords': ['寒心', '失望', '抽离', '冷淡', '疏离', '死心', '决裂'],
        'dialogue_channel': '不再争吵质问，声音反而变得极平静客气，称呼从亲昵退回生分全名或敬称。',
        'action_channel': '不再多看对方一眼，利落收拾好属于自己的东西，连背影都透出干脆利落。',
        'behavior_channel': '把欠对方的人情当场结清，从此公事公办、再不插手对方死活。',
        'inner_channel': '连愤怒的力气都懒得再花，心里只剩一片彻底看透后的冷静空旷。',
    },
    # 5. High-Impact Attitude Shift via Physical Action Templates (6)
    {
        'id': 'att-shift-disarm', 'lineage': 'attitude_shift', 'attitude_key': 'shift_disarm', 'name': '【态度骤转】敌意松动·撤除压迫动作',
        'trigger_cognition': '对方的言行、凭证或坦荡破除了己方最深的猜忌，杀机/压迫当场松动',
        'perceived_tier_scope': '从敌对/防备转向暂信或留手',
        'keywords': ['挪开', '收剑', '撤', '松手', '放行', '态度的转变', '态度松动', '解除敌意'],
        'dialogue_channel': '不必解释“我相信你了”，只抛一句极短的务实转向（“坐下说”“给你一炷香”）。',
        'action_channel': '核心记忆点动作：架在脖子上的剑缓缓挪开半寸归鞘、抵住门缝的靴尖收回去、扣在袖刃上的指节松开。',
        'behavior_channel': '从封死退路改为让出半步空间或撤掉外围警戒，用物理安全距的放宽直接宣告态度松动。',
        'inner_channel': '心里仍留着三分审视，但已经决定先听对方把牌打完，不再当场灭口。',
    },
    {
        'id': 'att-shift-respect-flip', 'lineage': 'attitude_shift', 'attitude_key': 'shift_respect_flip', 'name': '【态度骤转】轻蔑崩塌·改口敬畏',
        'trigger_cognition': '主角亮出底牌/实力/靠山，瞬间击碎对方“以为他低我一等”的旧认知',
        'perceived_tier_scope': '认知位阶骤然倒转（核心爽点）',
        'keywords': ['改口', '失态', '敬畏', '打脸', '翻盘', '惊变', '震惊', '态度大变'],
        'dialogue_channel': '嘲讽卡在喉咙里生生拐弯，称呼从“你/小子/杂役”一秒换成敬称（“公子/师兄/先生”）。',
        'action_channel': '瓷盏啪地磕在托盘上溅出冷茶、翘着的二郎腿慌忙放下、整个人从椅子上弹起半寸。',
        'behavior_channel': '立刻把刚才克扣的物件双手奉还，甚至反过来替主角呵斥刚才帮腔的跟班。',
        'inner_channel': '后背瞬间冒出冷汗，狂算自己刚才哪句话说重了、此刻怎么补救才能保命。',
    },
    {
        'id': 'att-shift-mask-drop', 'lineage': 'attitude_shift', 'attitude_key': 'shift_mask_drop', 'name': '【态度骤转】客套撕裂·笑意骤冷',
        'trigger_cognition': '对方敬酒不吃吃罚酒或直接戳穿底牌，维持体面假象已无意义',
        'perceived_tier_scope': '笑面虎撕破脸（张力陡升）',
        'keywords': ['撕破脸', '笑意敛去', '骤冷', '变脸', '摊牌', '图穷匕见'],
        'dialogue_channel': '客套语气词瞬间消失，嗓音压低放慢，吐出直指要害的冷硬条件。',
        'action_channel': '添茶的手停在半空直接撤回，笑意一寸寸从眼底退干，把对方送的礼盒轻推回桌沿。',
        'behavior_channel': '不再拐弯抹角，直接亮出暗埋的规则杀招或示意门外人手合围。',
        'inner_channel': '既然装傻糊弄不过去，干脆趁对方羽翼未丰直接摁死，省得夜长梦多。',
    },
    {
        'id': 'att-shift-guard-down', 'lineage': 'attitude_shift', 'attitude_key': 'shift_guard_down', 'name': '【态度骤转】警惕瓦解·推过底牌',
        'trigger_cognition': '经过试探或共渡险境，确认对方值得托付，主动卸下第一层心防',
        'perceived_tier_scope': '从防备试探转向盟友信任',
        'keywords': ['卸下防备', '交底', '信任建立', '坐下', '推过', '交付'],
        'dialogue_channel': '不再滴水不漏地绕圈子，头一回主动说出一个对方本不知道的真线索或真软肋。',
        'action_channel': '离开紧贴门框的戒备位真正坐进灯影里，把贴身收着的旧账册/信物推过桌面中线。',
        'behavior_channel': '主动端起对方倒的茶喝了一口，或把背对着门的位置留给了自己。',
        'inner_channel': '心里暗忖“赌这一把”，认定眼前这人的品性与手腕值得托付半条后路。',
    },
    {
        'id': 'att-shift-hostile-snap', 'lineage': 'attitude_shift', 'attitude_key': 'shift_hostile_snap', 'name': '【态度骤转】隐忍破防·反客为主',
        'trigger_cognition': '退让已到死线，或己方筹码终于凑齐，决定不再低头受气',
        'perceived_tier_scope': '下位者掀桌反压（代入爽点）',
        'keywords': ['掀桌', '反客为主', '不再忍', '拍案', '打断', '硬顶'],
        'dialogue_channel': '头一回直接打断上位者未说完的训话，句式陡然变短变硬，反问句步步紧逼。',
        'action_channel': '一直低垂的眼骤然抬起直视对方，椅子擦地猛退半尺，把实证啪地按在对方掌前。',
        'behavior_channel': '从被动答话夺回全场主导权，反过来给原本的施压者定下时限与代价。',
        'inner_channel': '压了这么久的闷气终于顺了过来——退一步换不来活路，今天索性把规矩重立一遍。',
    },
    {
        'id': 'att-shift-estranged', 'lineage': 'attitude_shift', 'attitude_key': 'shift_estranged', 'name': '【态度骤转】亲近转寒·礼貌划界',
        'trigger_cognition': '目睹对方在关键时刻的自私、欺骗或背叛，心里那根信任的弦彻底崩断',
        'perceived_tier_scope': '从亲密/信任转向彻底疏离',
        'keywords': ['划清界限', '改称呼', '疏远', '放回原位', '再不相欠', '冷掉'],
        'dialogue_channel': '不哭不闹也不追问为什么，只礼貌补一句“多谢提醒，以后不敢再劳烦您”。',
        'action_channel': '把原本随手拿着的信物/钥匙轻轻放回茶几正中，退后半步拉回陌生人的物理距离。',
        'behavior_channel': '替对方顺手带上门却不再多回头看一眼，彻底断绝私下往来。',
        'inner_channel': '心里反而奇异地平静了——看清一个人虽然疼，总好过糊里糊涂再被捅第二刀。',
    },
)

# Runtime-merged v6.9 etiquette, respectful consultation & stranger-distance cards
# (preserves 26-card DB seeding contract while enriching every read-only & live runtime query).
EXTENDED_ETIQUETTE_ATTITUDE_CARDS: tuple[dict[str, Any], ...] = (
    {
        'id': 'att-respectful-consult', 'lineage': 'affinity_tension', 'attitude_key': 'respectful_consult', 'name': '礼貌尊重·问策留余地',
        'trigger_cognition': '对对方保持基本尊重与分寸，愿意把决定权留给当事人，顺着对方答复给委婉提点',
        'perceived_tier_scope': '正派贵人/体面同门/专业合作方（初识到熟络通用）',
        'keywords': ['礼貌', '尊重', '委婉', '问打算', '建议', '商量', '留余地', '称呼', '分寸'],
        'dialogue_channel': '先带恰当称呼礼貌点出关键事，问对方准备怎么做；听完对方的真实或藏锋答复后，顺着其选择委婉给出分寸建议，不越界替人拍板。',
        'action_channel': '让出半步、轻推物件或稍顿半拍给对方思量空间，省去多余说教与生硬命令。',
        'behavior_channel': '把已知的客观利害说清便留出决定权，对方点头才继续深谈，对方保留也不追逼。',
        'inner_channel': '守住彼此体面与边界，从对方怎么回答里顺便看清其成色与分寸。',
    },
    {
        'id': 'att-villain-beneficial-advice', 'lineage': 'probing_game', 'attitude_key': 'villain_beneficial_advice', 'name': '体面套话·利己建言',
        'trigger_cognition': '想借温和客气的互动摸清对方底细，并把对方不动声色推向对自己最有利的选择',
        'perceived_tier_scope': '反派掌事/政敌/利益对手',
        'keywords': ['套话', '利己建议', '为你好', '试探打算', '引局', '笑面建议', '反派套话'],
        'dialogue_channel': '同样使用得体称呼与客套话，先温言询问对方下一步打算以探虚实，随后顺着对方软肋给出貌似周全、实则服务自身利益或毁证入局的建议。',
        'action_channel': '举止周全不露锋芒，添茶递物恰到好处，绝不靠蠢坏冷笑暴露敌意。',
        'behavior_channel': '表面替对方省事或解忧，暗地把退路、时限或证物悄悄收拢到自己手里。',
        'inner_channel': '每个问题都在量对方的筹码与软肋，每条建议都在替自己的暗线清障。',
    },
    {
        'id': 'att-polite-stranger-distance', 'lineage': 'probing_game', 'attitude_key': 'polite_stranger_distance', 'name': '初见客气·礼貌疏离',
        'trigger_cognition': '彼此素昧平生或初次因共同事件交集，守住教养礼数，同时保持清晰戒备与社交距离',
        'perceived_tier_scope': '陌生人/初识关键人物（破冰前初始阶段）',
        'keywords': ['初见', '陌生', '距离', '礼貌疏离', '分寸', '客气', '防备'],
        'dialogue_channel': '称呼客气周正、直奔眼前共事主题，不自来熟套近乎，也不轻易交底结盟。',
        'action_channel': '保持清晰身位与视线距离，谈完正事即礼貌告辞，不拖泥带水。',
        'behavior_channel': '按眼前事件公事公办、各取所需，直到后续经历真正立信才逐步拉近关系。',
        'inner_channel': '把对方当作独立有主见的外人来观察，绝不先入为主当成自己人。',
    },
    # v7.0 stratified human-nature value pursuit & uncontrived mirror contrast runtime cards
    {
        'id': 'att-superior-talent-hunger', 'lineage': 'affinity_tension', 'attitude_key': 'superior_talent_hunger', 'name': '上位惜才·望兴赏识',
        'trigger_cognition': '上位者渴望宗门/基业兴盛与可靠栋梁，发现对方拿出真本事、稳重格局并直击痛点时生出真正欣赏与资源倾斜',
        'perceived_tier_scope': '长老/掌权者/高管/基地首领 → 务实展现真本事的主角',
        'keywords': ['上位者欣赏', '惜才', '兴盛', '真传', '提拔', '刮目相看', '实绩', '赏识'],
        'dialogue_channel': '收起客套敷衍，用简短务实的追问核验对方见识与担当，认可后干脆给出具体资源或进门机会，话不多却字字带分量。',
        'action_channel': '放下手里茶盏或卷宗，头一回把目光真正定在对方身上，顺手递出令牌、名额或特许去处。',
        'behavior_channel': '只认实绩与心性稳重，一旦确认对方能扛事便在关键规则里替其留一道实打实的通道。',
        'inner_channel': '平庸趋附之辈见得太多，肯沉下心琢磨高价值实事又懂进退分寸的年轻人，值得压一注。',
    },
    {
        'id': 'att-excellent-woman-intrigue', 'lineage': 'affinity_tension', 'attitude_key': 'excellent_woman_intrigue', 'name': '独立清醒·识锋重才',
        'trigger_cognition': '有独立抱负与眼界的同行者或对手，不吃浅薄奉承，只在对方展现真实本事与克制深浅时生出审视与好奇',
        'perceived_tier_scope': '有眼界的同辈/独立核心角色 → 藏锋有实力的对手或同行者',
        'keywords': ['独立', '眼界', '藏锋', '深浅', '好奇', '欣赏', '审视'],
        'dialogue_channel': '语态从容清亮、平等落落大方，不搞无脑吹捧，而是借关键细节轻巧试探对方深浅，字里行间透出自身主见与见识。',
        'action_channel': '对浮夸讨好只礼貌颔首即掠过，却在看见对方沉稳留手或一眼切中要害时停步多看半拍。',
        'behavior_channel': '专注自身实力与筹码积累，只把真正有深度、站得住脚的对手或同行者放进眼里。',
        'inner_channel': '这人手里分明还留着底牌，偏偏不显山露水；往后多半还有交锋或合作。',
    },
    {
        'id': 'att-ordinary-peer-value-gap', 'lineage': 'probing_game', 'attitude_key': 'ordinary_peer_value_gap', 'name': '求稳护利·落差生隙',
        'trigger_cognition': '习惯守成求稳的同辈向往上位体面与现成安稳，见对方冒实险步步跨向更高层级时自然生出不甘与落差',
        'perceived_tier_scope': '求稳同辈/同事/NPC → 专注突破的主角',
        'keywords': ['求稳', '守成', '体面', '安稳', '不甘', '镜像对比', '落差'],
        'dialogue_channel': '热衷聊眼前体面、人情门路与现成安稳，碰上对方拒绝凑热闹或被上位者单留时，话里自然带出几分酸意或想拉回同一层次的试探。',
        'action_channel': '眼神追着上位者的动向和现成好处，手里攥着寻常份例却不肯冒实险下苦功。',
        'behavior_channel': '把力气花在经营近处人情和维持表面体面上，而非死磕高难度突破。',
        'inner_channel': '明明资历更老、门路更熟，凭什么对方反而先得了赏识？只是自己又不愿吃那份苦、担那份险。',
    },
    {
        'id': 'att-casual-camaraderie', 'lineage': 'affinity_tension', 'attitude_key': 'casual_camaraderie', 'name': '松弛家常·随口闲聊与人情',
        'trigger_cognition': '日常熟人、同门或无利害冲突的同行者相处，彼此放松不设防，无需算账试探',
        'perceived_tier_scope': '熟人/师徒/家人/日常同门（非博弈场景首选）',
        'keywords': ['家常', '闲聊', '熟人', '打趣', '同行', '日常', '关心', '松弛', '师兄', '师父'],
        'dialogue_channel': '直接说顺口大白话、随口开两句玩笑或叮嘱日常小事，不绕弯子、不谈筹码价码，连续问答可零动作快拍推进。',
        'action_channel': '无需端茶叩桌等刻意微动作，顺手干着眼前的活计或并肩走着就把话聊完。',
        'behavior_channel': '顺手帮个小忙、丢过吃食或随口提个醒，不求回报也不记人情账。',
        'inner_channel': '心里放松踏实，把对方当真实相处的人而非利益棋子。',
    },
    {
        'id': 'att-blunt-frankness', 'lineage': 'affinity_tension', 'attitude_key': 'blunt_frankness', 'name': '直脾气快语·懒得客套绕弯',
        'trigger_cognition': '性子爽利、时间紧迫或痴迷实事，烦透虚头巴脑的拉扯与客套，有话直捅窗户纸',
        'perceived_tier_scope': '直爽同道/急脾气前辈/实战派角色',
        'keywords': ['直爽', '干脆', '快语', '抢白', '不耐烦', '直说', '痛快'],
        'dialogue_channel': '一句话能说完的事绝不说两句，直接打断客套问最要紧的真问题，答话也是干脆的“行/不行/走”。',
        'action_channel': '零琐碎手部小动作，说完拎起东西就走或当场动手试。',
        'behavior_channel': '看重真手艺与痛快人，最烦讨价还价的弯弯绕。',
        'inner_channel': '有这工夫磨嘴皮子，事情早干完了。',
    },
)

# ── Curated Character Atlas Entries across 6 Role Functions x Major Genres ──
BUILTIN_ATLAS_ENTRIES: tuple[dict[str, Any], ...] = (
    {
        'id': 'atlas-xianxia-low-antagonist',
        'role_function': 'low_tier_antagonist',
        'title': '欺下媚上的外门势利女弟子/小管事',
        'self_tier': '下位（背靠中位靠山）',
        'gender_profile': '女性角色（亦可变体为男性小管事）',
        'genre_tags': ['GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_WUXIA'],
        'excluded_genres': ['GENRE_DUSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO'],
        'vs_superior': '表面：谄媚抢梯子、眼色极快；背地：琢磨借其名头狐假虎威',
        'vs_peer': '表面：阴阳怪气、明褒暗贬；背地：嫉妒排挤、专挑对方短板踩',
        'vs_subordinate': '表面：轻蔑看低、随口刁难；背地：拿踩压底层寻找优越感与安全感',
        'leverage_root': '背靠某位内门亲戚或管事，手里有点微小差遣权，极度害怕自己失宠跌回泥里。',
        'shift_trigger_and_action': '一旦靠山失势或主角当众亮出真本事，立刻触发「轻蔑崩塌」：刻薄话卡在半截、脸色发白往后缩、称呼一秒改口。',
        'relation_chain_hint': '必绑定具体靠山与自身恐惧根源，绝不为坏而坏。',
    },
    {
        'id': 'atlas-protagonist-underdog',
        'role_function': 'protagonist',
        'title': '沉稳有骨气·重真手艺与底线的实干型主角',
        'self_tier': '初期下位（真本事持续精进，不卑不亢）',
        'gender_profile': '通用（男/女主皆宜）',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：不卑不亢、说话实在不端公文腔；背地：有主见、不盲从，凭真手艺立身',
        'vs_peer': '表面：待人松弛自然、熟人面前有烟火气；背地：恩怨分明，对真心相待者重情护短',
        'vs_subordinate': '表面：平和实在、不摆架子；背地：关键时刻扛得住事',
        'leverage_root': '靠亲手摸索出来的真本事、敏锐眼力与一股韧劲破局，有血有肉有喜怒，绝不是每句话都讨价还价的冷血算账机器。',
        'shift_trigger_and_action': '被逼到底线或时机成熟时触发「反客为主」：不再多费口舌，直接用干脆利落的行动或一击定音改写局面。',
        'relation_chain_hint': '平时说话朴素顺口像真活人，独处肯钻研，动手不拖泥带水。',
    },
    {
        'id': 'atlas-protagonist-spirited-wanderer',
        'role_function': 'protagonist',
        'title': '潇洒松弛·带少年锐气与冷幽默的闯荡型主角',
        'self_tier': '野生闯荡者（眼界活络、胆大心细）',
        'gender_profile': '通用（男/女主皆宜）',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：礼数点到为止、说话敞亮带点轻巧机锋；背地：不受死规矩束缚，随时留着脱身后路',
        'vs_peer': '表面：随口打趣自嘲、爱憎分明；背地：看人极准，认准的朋友两肋插刀',
        'vs_subordinate': '表面：插科打诨没架子；背地：绝不拿弱者当垫脚石',
        'leverage_root': '见惯山野江湖风浪，脑子活、反应快，越是险境越能苦中作乐想出奇招。',
        'shift_trigger_and_action': '碰上仗势欺人触及底线之事，笑意一收当场拔剑/亮招，绝不站在原地跟人磨嘴皮子讲规矩。',
        'relation_chain_hint': '为全书注入松弛呼吸感与野生生命力，彻底打破四平八稳的模范办事员主角套路。',
    },
    {
        'id': 'atlas-ally-warm-sharp-elder',
        'role_function': 'key_ally',
        'title': '嘴硬心软·爱数落却生死兜底的护短师长/老前辈',
        'self_tier': '中高位（散漫长辈/师父/老手艺人）',
        'gender_profile': '通用（男/女长辈皆宜）',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：懒散不买账、说话噎人；背地：守着自己的老底线谁也不给面子',
        'vs_peer': '表面：倚老卖老斗嘴；背地：看透世情懒得争虚名',
        'vs_subordinate': '表面：成天嫌徒弟/后辈笨手笨脚；背地：把最好的东西悄悄留给自家孩子，外人敢动一下当场翻脸',
        'leverage_root': '半辈子攒下的真功夫与老资格，对自家晚辈只有真情护短，从不搞等价交易那一套。',
        'shift_trigger_and_action': '平时歪在椅上骂骂咧咧，真见自家后辈吃亏受欺，二话不说拎起家伙一人堵在对方大门口。',
        'relation_chain_hint': '与主角形成极具人情味与笑点的师徒/长晚辈日常，冲淡冰冷功利感。',
    },
    {
        'id': 'atlas-ally-blunt-craft-obsessive',
        'role_function': 'key_ally',
        'title': '直来直去·痴迷真手艺懒得客套的怪才同道',
        'self_tier': '平级奇才（剑痴/丹痴/技术狂/法医怪才）',
        'gender_profile': '通用',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：不懂溜须拍马、有错直指；背地：只服真本事不服头衔',
        'vs_peer': '表面：话少直白、不会拐弯抹角；背地：一旦发现对方懂行就拉着聊个没完',
        'vs_subordinate': '表面：只看手底下活干得地道不地道；背地：心眼极实不害人',
        'leverage_root': '把全部心思扑在技艺/大道本身，不通人情世故却有一双看穿虚实的毒眼。',
        'shift_trigger_and_action': '原本把所有来客拒之门外，见主角随手露出一手真门道，当场拽住主角袖子追问到底。',
        'relation_chain_hint': '对话零潜台词零讨价还价，句句直奔好玩的内行门道，跟圆滑角色形成鲜明声口反差。',
    },
    {
        'id': 'atlas-antagonist-zealot-pride',
        'role_function': 'core_antagonist',
        'title': '道心偏执·自负骄狂不屑算小账的强者宿敌',
        'self_tier': '中高位天骄/枭雄',
        'gender_profile': '通用',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：孤傲守礼；背地：野心勃勃渴望超越前人证自己的道',
        'vs_peer': '表面：锋芒毕露、言出必践；背地：只把真正能威胁自己的强者视作磨刀石',
        'vs_subordinate': '表面：令行禁止、赏罚极重；背地：不屑克扣底层三瓜两枣的小管事行径',
        'leverage_root': '强横的天赋实力与绝对自负的道心信念，与主角是大道之争、理念之争或宿命死结，绝非算计几两碎银的账房先生。',
        'shift_trigger_and_action': '从最初俯视无视，到亲眼见主角接下自己杀招后眼底燃起真正战意，堂堂正正布下生死大局。',
        'relation_chain_hint': '把核心冲突从“柜台克扣打脸”拔高到真正震撼人心的高手宿命碰撞。',
    },
    {
        'id': 'atlas-core-antagonist-rational',
        'role_function': 'core_antagonist',
        'title': '笑面守成·理性算账型核心宿敌',
        'self_tier': '中上位掌局者',
        'gender_profile': '通用（老成掌权者/世家继承人/职场高层）',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：恭敬分忧、恪守礼制；背地：暗中架空或积累替代筹码',
        'vs_peer': '表面：笑面客套、礼数周全；背地：冷酷估价、抓住破绽一击止损',
        'vs_subordinate': '表面：居高施恩、温言敲打；背地：把下属视为可精准替换的棋子，绝不意气用事',
        'leverage_root': '手握现行制度的红利与庞大利益链，对主角下手不是因为无脑嫉妒，而是主角的崛起直接威胁其生存格局。',
        'shift_trigger_and_action': '被主角连续拆掉两步后手时触发「客套撕裂·笑意骤冷」：添茶手停在半空、笑容从眼底退干、改用平级甚至宿敌口吻动真格。',
        'relation_chain_hint': '初期把主角视为微不足道的小卒（漠视/施恩）→ 中期察觉威胁（笑面算计/试探）→ 后期正式平视（敌意杀机与智斗）。',
    },
    {
        'id': 'atlas-key-ally-convertible',
        'role_function': 'key_ally',
        'title': '外冷防备·认本事不认虚名的可转化强配角',
        'self_tier': '平级或略上位（自带独立执念）',
        'gender_profile': '通用（冷峻剑修/资深刑侦搭档/清醒世家贵女）',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：公事公办、不谄媚；背地：守着自身原则，越过底线敢硬顶',
        'vs_peer': '表面：警惕防备或带刺调侃；背地：暗中观察对方遇险时的真实品性',
        'vs_subordinate': '表面：要求严苛少夸奖；背地：嘴硬心软、出事时暗中兜底',
        'leverage_root': '曾被虚情假意或蠢队友坑过，只相信在真刀真枪里扛住代价的人。',
        'shift_trigger_and_action': '亲眼见证主角在绝境里守住底线或亮出真本事时，触发「敌意松动·撤除压迫动作」：架在脖子上的剑挪开归鞘 / 把贴身底牌推过桌沿。',
        'relation_chain_hint': '与主角构成「警惕/敌视 → 并肩试探 → 动作外化认可 → 护短默契」的高记忆点成长关系链。',
    },
    {
        'id': 'atlas-power-broker',
        'role_function': 'power_broker',
        'title': '八面玲珑·按筹码定价的利益中间人',
        'self_tier': '中位（横跨多阵营的信息枢纽）',
        'gender_profile': '老成老江湖（老掌柜/百事通/掮客/资深中介）',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：恭顺圆滑、帮着传话消灾；背地：暗留上位者的把柄保命',
        'vs_peer': '表面：称兄道弟、热心搭桥；背地：两头吃差价、绝不站死单一阵营',
        'vs_subordinate': '表面：和气调侃、顺手给条生路；背地：专挑有潜力的年轻人低价投资',
        'leverage_root': '靠信息差与人脉网络吃饭，谁出得起价码或未来回报更高，消息就往哪边流。',
        'shift_trigger_and_action': '看出主角身上藏着能改写局势的大买卖时，触发「警惕瓦解·推过底牌」：把原本藏着掖着的真名录推到主角手边，改口称“合作”。',
        'relation_chain_hint': '同时连接主角与反派双方，凭自身商业/保命逻辑合法传递关键信息，彻底解决“信息凭空掉给主角”的硬伤。',
    },
    {
        'id': 'atlas-authority-figure',
        'role_function': 'authority_figure',
        'title': '惜字如金·只定规矩与期限的高位掌权者',
        'self_tier': '高位（宗门长老/朝堂重臣/集团掌舵人）',
        'gender_profile': '上位掌权者',
        'genre_tags': [],
        'excluded_genres': [],
        'vs_superior': '表面：克制守礼、点到为止；背地：寸土必争维护自身派系格局',
        'vs_peer': '表面：淡然试探、礼敬三分；背地：冷眼博弈、暗分势力地盘',
        'vs_subordinate': '表面：漠视或居高施恩、只看结果不听苦劳；背地：把下属当棋子试炼筛选可用之才',
        'leverage_root': '站得太高、见惯了无数成败，只在乎结果是否划算，绝不浪费口舌跟弱者讲道理。',
        'shift_trigger_and_action': '主角破开死局交出超预期结果时，触发「欣赏与刮目相看」：一直低头批阅的手停住、头一回正眼抬头叫出主角名字并赐座。',
        'relation_chain_hint': '充当全卷格局标尺——主角从“连见他一面的资格都没有”到“被他正眼叫出名字”，让读者强烈感受到阶层跃迁爽感。',
    },
    {
        'id': 'atlas-urban-low-antagonist',
        'role_function': 'low_tier_antagonist',
        'title': '抢功甩锅·攀附高层的职场/都市势利小主管',
        'self_tier': '中下位（手握考评/资源审批权）',
        'gender_profile': '通用（男/女职场中层）',
        'genre_tags': ['GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_XIANDAI_YANQING'],
        'excluded_genres': ['GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_LISHI', 'GENRE_WUXIA'],
        'vs_superior': '表面：抢先邀功、满口执行力；背地：紧盯高层派系风向随时站队',
        'vs_peer': '表面：笑脸寒暄；背地：暗中截胡客户与项目预算',
        'vs_subordinate': '表面：轻蔑挑刺、画饼施压、克扣绩效；背地：生怕能干的下属越级取代自己',
        'leverage_root': '自身专业能力见顶，全靠信息卡位和向上管理占着位置，最怕底层的实干主角绕过自己直通高层。',
        'shift_trigger_and_action': '主角当着客户或大老板面拿出实打实方案/证据时，触发「轻蔑崩塌」：咖啡杯晃出褐渍、笑脸僵硬、瞬间从训斥改成“我一直很看好他”。',
        'relation_chain_hint': '绑定 1 名上位大老板/大客户（谄媚线）+ 1 名实干主角（压制抢功→当众反杀线）。',
    },
)


def _make_id(prefix: str, key: str) -> str:
    return f'{prefix}-{hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]}'


def ensure_builtin_atlas_and_attitudes(conn: sqlite3.Connection) -> dict[str, int]:
    """Idempotently seed built-in Character Atlas entries & all 26 Attitude Expression cards."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'character_atlas_entries' not in tables or 'attitude_expression_cards' not in tables:
        conn.executescript(CHARACTER_ATLAS_SCHEMA)
    # Safe migration for existing DBs created before genre_tags_json was added to attitude_expression_cards
    att_cols = {r['name'] for r in conn.execute('PRAGMA table_info(attitude_expression_cards)')}
    if 'genre_tags_json' not in att_cols:
        conn.execute("ALTER TABLE attitude_expression_cards ADD COLUMN genre_tags_json TEXT NOT NULL DEFAULT '[]'")
    if 'excluded_genres_json' not in att_cols:
        conn.execute("ALTER TABLE attitude_expression_cards ADD COLUMN excluded_genres_json TEXT NOT NULL DEFAULT '[]'")
    now = timestamp()
    ins_atlas = 0
    existing_atlas = {r[0] for r in conn.execute('SELECT id FROM character_atlas_entries')}
    for e in BUILTIN_ATLAS_ENTRIES:
        if e['id'] in existing_atlas:
            continue
        conn.execute(
            '''INSERT INTO character_atlas_entries
               (id, role_function, title, self_tier, gender_profile, genre_tags_json, excluded_genres_json,
                vs_superior, vs_peer, vs_subordinate, leverage_root, shift_trigger_and_action,
                relation_chain_hint, source_kind, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                e['id'], e['role_function'], e['title'], e['self_tier'], e['gender_profile'],
                encode(canonical_types(list(e.get('genre_tags') or ())) if e.get('genre_tags') else []),
                encode(canonical_types(list(e.get('excluded_genres') or ())) if e.get('excluded_genres') else []),
                e['vs_superior'], e['vs_peer'], e['vs_subordinate'], e['leverage_root'],
                e['shift_trigger_and_action'], e['relation_chain_hint'], 'curated', 'approved', now, now,
            ),
        )
        ins_atlas += 1

    ins_att = 0
    existing_att = {r[0] for r in conn.execute('SELECT id FROM attitude_expression_cards')}
    for a in BUILTIN_ATTITUDE_CARDS:
        if a['id'] in existing_att:
            continue
        conn.execute(
            '''INSERT INTO attitude_expression_cards
               (id, lineage, attitude_key, name, trigger_cognition, perceived_tier_scope, keywords_json,
                dialogue_channel, action_channel, behavior_channel, inner_channel,
                source_kind, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                a['id'], a['lineage'], a['attitude_key'], a['name'], a['trigger_cognition'],
                a['perceived_tier_scope'], encode(a.get('keywords') or []),
                a['dialogue_channel'], a['action_channel'], a['behavior_channel'], a['inner_channel'],
                'curated', 'approved', now, now,
            ),
        )
        ins_att += 1
    return {'atlas_seeded': ins_atlas, 'attitudes_seeded': ins_att}


def _atlas_row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
    rf = str(r['role_function'] or 'key_ally')
    return {
        'id': r['id'],
        'role_function': rf,
        'role_function_name': (ROLE_FUNCTION_MAP.get(rf) or {}).get('name', rf),
        'title': r['title'],
        'self_tier': r['self_tier'],
        'gender_profile': r['gender_profile'],
        'genre_tags': json.loads(r['genre_tags_json'] or '[]'),
        'excluded_genres': json.loads(r['excluded_genres_json'] or '[]'),
        'vs_superior': r['vs_superior'],
        'vs_peer': r['vs_peer'],
        'vs_subordinate': r['vs_subordinate'],
        'leverage_root': r['leverage_root'],
        'shift_trigger_and_action': r['shift_trigger_and_action'],
        'relation_chain_hint': r['relation_chain_hint'],
        'source_kind': r['source_kind'],
        'combo_id': str(r['combo_id'] or '') if 'combo_id' in set(r.keys()) else '',
        'status': r['status'],
        'created_at': r['created_at'],
        'updated_at': r['updated_at'],
    }


def _att_row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
    lin = str(r['lineage'] or 'probing_game')
    keys = set(r.keys())
    return {
        'id': r['id'],
        'lineage': lin,
        'lineage_name': (ATTITUDE_LINEAGE_MAP.get(lin) or {}).get('name', lin),
        'attitude_key': r['attitude_key'],
        'name': r['name'],
        'genre_tags': json.loads(r['genre_tags_json'] or '[]') if 'genre_tags_json' in keys else [],
        'excluded_genres': json.loads(r['excluded_genres_json'] or '[]') if 'excluded_genres_json' in keys else [],
        'trigger_cognition': r['trigger_cognition'],
        'perceived_tier_scope': r['perceived_tier_scope'],
        'keywords': json.loads(r['keywords_json'] or '[]'),
        'dialogue_channel': r['dialogue_channel'],
        'action_channel': r['action_channel'],
        'behavior_channel': r['behavior_channel'],
        'inner_channel': r['inner_channel'],
        'source_kind': r['source_kind'],
        'combo_id': str(r['combo_id'] or '') if 'combo_id' in keys else '',
        'status': r['status'],
        'created_at': r['created_at'],
        'updated_at': r['updated_at'],
    }


def list_atlas_entries(
    conn: sqlite3.Connection | None,
    *,
    role_function: str | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    status: str | None = 'approved',
    limit: int = 80,
) -> list[dict[str, Any]]:
    """Read-only-safe list of Character Atlas entries.

    STRICT EXACT-MATCH ISOLATION: when `combo_id` is non-empty, returns ONLY rows bound to that exact
    `combo_id` (NEVER borrows builtin/curated seeds or other combos; returns `[]` if 0 exact rows).
    """
    strict_combo = str(combo_id or '').strip()
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if conn is not None:
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'character_atlas_entries' in tables:
                cols = {c[1] for c in conn.execute('PRAGMA table_info(character_atlas_entries)').fetchall()}
                if strict_combo and 'combo_id' not in cols:
                    return []
                clauses, params = [], []
                if status:
                    clauses.append('status=?')
                    params.append(status)
                if role_function and role_function in ROLE_FUNCTION_MAP:
                    clauses.append('role_function=?')
                    params.append(role_function)
                if strict_combo:
                    clauses.append('combo_id=?')
                    params.append(strict_combo)
                sql = 'SELECT * FROM character_atlas_entries' + (' WHERE ' + ' AND '.join(clauses) if clauses else '') + ' ORDER BY updated_at DESC'
                for r in conn.execute(sql, params).fetchall():
                    d = _atlas_row_to_dict(r)
                    seen_ids.add(d['id'])
                    items.append(d)
        except sqlite3.Error:
            pass
    if strict_combo:
        return items[:limit]
    if not status or status == 'approved':
        for e in BUILTIN_ATLAS_ENTRIES:
            if e['id'] in seen_ids:
                continue
            if role_function and role_function in ROLE_FUNCTION_MAP and e['role_function'] != role_function:
                continue
            items.append({
                **e,
                'role_function_name': (ROLE_FUNCTION_MAP.get(e['role_function']) or {}).get('name', e['role_function']),
                'source_kind': 'curated',
                'combo_id': '',
                'status': 'approved',
                'created_at': '',
                'updated_at': '',
            })
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    out: list[dict[str, Any]] = []
    for item in items:
        if want_genres:
            if set(item.get('excluded_genres') or ()) & want_genres:
                continue
            gtags = set(item.get('genre_tags') or ())
            if gtags and not (gtags & want_genres):
                continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def upsert_atlas_entry(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    ensure_builtin_atlas_and_attitudes(conn)
    rf = str(body.get('role_function') or 'key_ally').strip()
    if rf not in ROLE_FUNCTION_MAP:
        rf = 'key_ally'
    title = str(body.get('title') or '').strip()[:100]
    if not title:
        raise ValueError('人物图鉴条目必须包含原型名称')
    cid = str(body.get('id') or '').strip() or _make_id('atlas', f'{rf}|{title}')
    now = timestamp()
    existing = conn.execute('SELECT created_at FROM character_atlas_entries WHERE id=?', (cid,)).fetchone()
    created = existing['created_at'] if existing else now
    gtags = canonical_types(list(body.get('genre_tags') or ())) if body.get('genre_tags') else []
    excl = canonical_types(list(body.get('excluded_genres') or ())) if body.get('excluded_genres') else []
    combo_val = str(body.get('combo_id') or '').strip()[:40]
    cols = {c[1] for c in conn.execute('PRAGMA table_info(character_atlas_entries)').fetchall()}
    if 'combo_id' in cols:
        conn.execute(
            '''INSERT OR REPLACE INTO character_atlas_entries
               (id, role_function, title, self_tier, gender_profile, genre_tags_json, excluded_genres_json,
                vs_superior, vs_peer, vs_subordinate, leverage_root, shift_trigger_and_action,
                relation_chain_hint, source_kind, status, created_at, updated_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, rf, title,
                str(body.get('self_tier') or '中位')[:60],
                str(body.get('gender_profile') or '通用')[:60],
                encode(gtags), encode(excl),
                str(body.get('vs_superior') or '')[:240],
                str(body.get('vs_peer') or '')[:240],
                str(body.get('vs_subordinate') or '')[:240],
                str(body.get('leverage_root') or '')[:260],
                str(body.get('shift_trigger_and_action') or '')[:260],
                str(body.get('relation_chain_hint') or '')[:260],
                str(body.get('source_kind') or 'manual')[:40],
                str(body.get('status') or 'approved'),
                created, now, combo_val,
            ),
        )
    else:
        conn.execute(
            '''INSERT OR REPLACE INTO character_atlas_entries
               (id, role_function, title, self_tier, gender_profile, genre_tags_json, excluded_genres_json,
                vs_superior, vs_peer, vs_subordinate, leverage_root, shift_trigger_and_action,
                relation_chain_hint, source_kind, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, rf, title,
                str(body.get('self_tier') or '中位')[:60],
                str(body.get('gender_profile') or '通用')[:60],
                encode(gtags), encode(excl),
                str(body.get('vs_superior') or '')[:240],
                str(body.get('vs_peer') or '')[:240],
                str(body.get('vs_subordinate') or '')[:240],
                str(body.get('leverage_root') or '')[:260],
                str(body.get('shift_trigger_and_action') or '')[:260],
                str(body.get('relation_chain_hint') or '')[:260],
                str(body.get('source_kind') or 'manual')[:40],
                str(body.get('status') or 'approved'),
                created, now,
            ),
        )
    return _atlas_row_to_dict(conn.execute('SELECT * FROM character_atlas_entries WHERE id=?', (cid,)).fetchone())


def list_attitude_cards(
    conn: sqlite3.Connection | None,
    *,
    lineage: str | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    status: str | None = 'approved',
    limit: int = 80,
) -> list[dict[str, Any]]:
    """Read-only-safe list of Attitude Expression Matrix cards.

    STRICT EXACT-MATCH ISOLATION: when `combo_id` is non-empty, returns ONLY rows bound to that exact
    `combo_id` (NEVER borrows builtin/curated seeds or other combos; returns `[]` if 0 exact rows).
    """
    strict_combo = str(combo_id or '').strip()
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if conn is not None:
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'attitude_expression_cards' in tables:
                cols = {c[1] for c in conn.execute('PRAGMA table_info(attitude_expression_cards)').fetchall()}
                if strict_combo and 'combo_id' not in cols:
                    return []
                clauses, params = [], []
                if status:
                    clauses.append('status=?')
                    params.append(status)
                if lineage and lineage in ATTITUDE_LINEAGE_MAP:
                    clauses.append('lineage=?')
                    params.append(lineage)
                if strict_combo:
                    clauses.append('combo_id=?')
                    params.append(strict_combo)
                sql = 'SELECT * FROM attitude_expression_cards' + (' WHERE ' + ' AND '.join(clauses) if clauses else '') + ' ORDER BY updated_at DESC'
                for r in conn.execute(sql, params).fetchall():
                    d = _att_row_to_dict(r)
                    seen_ids.add(d['id'])
                    items.append(d)
        except sqlite3.Error:
            pass
    if strict_combo:
        return items[:limit]
    if not status or status == 'approved':
        for a in BUILTIN_ATTITUDE_CARDS:
            if a['id'] in seen_ids:
                continue
            if lineage and lineage in ATTITUDE_LINEAGE_MAP and a['lineage'] != lineage:
                continue
            items.append({
                **a,
                'genre_tags': list(a.get('genre_tags') or ()),
                'excluded_genres': list(a.get('excluded_genres') or ()),
                'lineage_name': (ATTITUDE_LINEAGE_MAP.get(a['lineage']) or {}).get('name', a['lineage']),
                'source_kind': 'curated',
                'combo_id': '',
                'status': 'approved',
                'created_at': '',
                'updated_at': '',
            })
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    out: list[dict[str, Any]] = []
    for item in items:
        if want_genres:
            if set(item.get('excluded_genres') or ()) & want_genres:
                continue
            gtags = set(item.get('genre_tags') or ())
            if gtags and not (gtags & want_genres):
                continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def upsert_attitude_card(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    ensure_builtin_atlas_and_attitudes(conn)
    lin = str(body.get('lineage') or 'probing_game').strip()
    if lin not in ATTITUDE_LINEAGE_MAP:
        lin = 'probing_game'
    name = str(body.get('name') or '').strip()[:80]
    if not name:
        raise ValueError('态度表达卡必须包含名称')
    akey = str(body.get('attitude_key') or '').strip()[:40] or _make_id('ak', name)
    gtags = canonical_types(list(body.get('genre_tags') or ())) if body.get('genre_tags') else []
    excl = canonical_types(list(body.get('excluded_genres') or ())) if body.get('excluded_genres') else []
    combo_val = str(body.get('combo_id') or '').strip()[:40]
    cid = str(body.get('id') or '').strip() or _make_id('att', f'{lin}|{akey}|{name}|{"_".join(gtags)}|{combo_val}')
    now = timestamp()
    existing = conn.execute('SELECT created_at FROM attitude_expression_cards WHERE id=?', (cid,)).fetchone()
    created = existing['created_at'] if existing else now
    kws = body.get('keywords') or []
    if isinstance(kws, str):
        kws = [x.strip() for x in kws.replace('，', ',').split(',') if x.strip()]
    cols = {c[1] for c in conn.execute('PRAGMA table_info(attitude_expression_cards)').fetchall()}
    if 'combo_id' in cols:
        conn.execute(
            '''INSERT OR REPLACE INTO attitude_expression_cards
               (id, lineage, attitude_key, name, genre_tags_json, excluded_genres_json,
                trigger_cognition, perceived_tier_scope, keywords_json,
                dialogue_channel, action_channel, behavior_channel, inner_channel,
                source_kind, status, created_at, updated_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, lin, akey, name,
                encode(gtags), encode(excl),
                str(body.get('trigger_cognition') or '')[:220],
                str(body.get('perceived_tier_scope') or '通用')[:80],
                encode([str(x).strip() for x in kws if str(x).strip()][:12]),
                str(body.get('dialogue_channel') or '')[:240],
                str(body.get('action_channel') or '')[:240],
                str(body.get('behavior_channel') or '')[:240],
                str(body.get('inner_channel') or '')[:240],
                str(body.get('source_kind') or 'manual')[:40],
                str(body.get('status') or 'approved'),
                created, now, combo_val,
            ),
        )
    else:
        conn.execute(
            '''INSERT OR REPLACE INTO attitude_expression_cards
               (id, lineage, attitude_key, name, genre_tags_json, excluded_genres_json,
                trigger_cognition, perceived_tier_scope, keywords_json,
                dialogue_channel, action_channel, behavior_channel, inner_channel,
                source_kind, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, lin, akey, name,
                encode(gtags), encode(excl),
                str(body.get('trigger_cognition') or '')[:220],
                str(body.get('perceived_tier_scope') or '通用')[:80],
                encode([str(x).strip() for x in kws if str(x).strip()][:12]),
                str(body.get('dialogue_channel') or '')[:240],
                str(body.get('action_channel') or '')[:240],
                str(body.get('behavior_channel') or '')[:240],
                str(body.get('inner_channel') or '')[:240],
                str(body.get('source_kind') or 'manual')[:40],
                str(body.get('status') or 'approved'),
                created, now,
            ),
        )
    return _att_row_to_dict(conn.execute('SELECT * FROM attitude_expression_cards WHERE id=?', (cid,)).fetchone())


_RETURNING_ELDER_ATLAS_RE = re.compile(r'(?:归来的隐世长辈|隐世老祖|满级大佬重来|退休老祖|老祖归来)')
_EXPLICIT_ELDER_START_RE = re.compile(r'(?:隐世长辈|隐世老祖|老祖归来|满级重来|满级大佬|退休大佬|重回巅峰)')
_UNDERDOG_START_RE = re.compile(r'(?:底层|凡人|凡骨|罪卒|杂役|学徒|少年|新人|草根|废柴|贫寒|小人物|顶罪|起势|死囚|外门)')
_LEDGER_ATTITUDE_NAME_RE = re.compile(r'(?:原账|查账|台账|核销)')
_LEDGER_SCENE_CUE_RE = re.compile(r'(?:原账|账册|查账|对账|财务|审计|核销|股权|商战|账房)')


def select_atlas_for_planning(
    conn: sqlite3.Connection | None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    *,
    combo_id: str | None = None,
    limit: int = 5,
    protagonist_context: str = '',
) -> list[dict[str, Any]]:
    """Select concise, role-diverse Character Atlas references for Step 2 (`story_cards`) & Step 4.

    Layered retrieval with strict cross-combo / cross-genre firewall:
      - Layer 1: exact `combo_id` entries (highest priority)
      - Layer 2: same-genre & universal curated entries (`combo_id == ''`, respecting `excluded_genres`)
        so rich curated archetypes (e.g., `atlas-protagonist-underdog`, `atlas-core-antagonist-rational`,
        `atlas-authority-figure`) are NEVER silently locked out when `combo_id` only holds partial mid-book rows!
    """
    strict_combo = str(combo_id or '').strip()
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    pctx = str(protagonist_context or '').strip()
    wants_elder_protag = bool(pctx and _EXPLICIT_ELDER_START_RE.search(pctx))
    is_underdog_start = bool(pctx and _UNDERDOG_START_RE.search(pctx)) and not wants_elder_protag
    entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if strict_combo:
        for e in list_atlas_entries(conn, combo_id=strict_combo, status='approved', limit=40):
            seen_ids.add(e['id'])
            entries.append({**e, '_layer': 'combo_exact'})
    # Layer 2: genre-filtered curated/base entries ONLY (`combo_id == ''`, NEVER borrow from another combo!)
    base_entries = list_atlas_entries(conn, genre_ids=list(want_genres) or None, combo_id=None, status='approved', limit=60)
    for e in base_entries:
        if e['id'] in seen_ids:
            continue
        if strict_combo and str(e.get('combo_id') or '').strip():
            continue
        seen_ids.add(e['id'])
        entries.append({**e, '_layer': 'genre_base'})
    if not entries:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    for e in entries:
        title_s = str(e.get('title') or '')
        is_returning_elder = e.get('role_function') == 'protagonist' and bool(_RETURNING_ELDER_ATLAS_RE.search(title_s))
        if is_returning_elder and is_underdog_start:
            continue  # Never let returning-elder protagonist template overwrite an underdog/novice start!
        sc = 10
        if e.get('_layer') == 'combo_exact':
            sc += 28
        elif e.get('source_kind') != 'curated':
            sc += 15
        if want_genres and (set(e.get('genre_tags') or ()) & want_genres):
            sc += 25
        # Curated universal underdog protagonist / rational antagonist / authority are high-value anchors
        if e['id'] in ('atlas-protagonist-underdog', 'atlas-core-antagonist-rational', 'atlas-authority-figure'):
            sc += 18
        if is_returning_elder and not wants_elder_protag:
            sc -= 50  # Unless author explicitly asks for returning-elder start, keep underdog protagonist preferred
        scored.append((sc, e))
    scored.sort(key=lambda kv: (-kv[0], kv[1]['id']))

    picked: list[dict[str, Any]] = []
    used_roles: set[str] = set()
    # First pass: maximize role diversity (protagonist + antagonist + authority + ally/broker)
    for _sc, e in scored:
        rf = e['role_function']
        if rf in used_roles:
            continue
        used_roles.add(rf)
        picked.append({k: v for k, v in e.items() if k != '_layer'})
        if len(picked) >= limit:
            break
    # Second pass: backfill up to limit if fewer unique roles existed
    if len(picked) < limit:
        picked_ids = {p['id'] for p in picked}
        for _sc, e in scored:
            if e['id'] in picked_ids:
                continue
            picked.append({k: v for k, v in e.items() if k != '_layer'})
            picked_ids.add(e['id'])
            if len(picked) >= limit:
                break
    return picked


def _match_attitude_by_ref(pool: list[dict[str, Any]], ref: str) -> dict[str, Any] | None:
    """Match an explicit attitude reference by id, attitude_key, or Chinese name substring."""
    needle = str(ref or '').strip()
    if not needle:
        return None
    for c in pool:
        if needle == c.get('id') or needle == c.get('attitude_key') or needle == c.get('name'):
            return c
    for c in pool:
        nm = str(c.get('name') or '')
        if needle in nm or (len(nm) >= 2 and nm in needle):
            return c
    for c in pool:
        for kw in (c.get('keywords') or ()):
            if kw and (kw in needle or needle in kw):
                return c
    return None


def select_attitudes_for_scene(
    conn: sqlite3.Connection | None,
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    scene_body: dict[str, Any] | None = None,
    char_cards: list[dict[str, Any]] | None = None,
    limit_base: int = 2,
    limit_shift: int = 1,
) -> list[dict[str, Any]]:
    """Dynamically select role-bound & layered 4-channel attitude cards + attitude-shift cards.

    Priority order (strict cross-combo & cross-genre firewall preserved):
      1. Explicit `scene_attitude_plan` bindings (`actor -> target: attitude / shift_to`) and
         present characters' `bound_attitudes`, tagged with `bound_pair` so Step 5B knows EXACTLY
         which character executes which 4-channel script!
      2. Layered retrieval pool: exact `combo_id` cards (+18) + curated/same-genre base cards
         (`combo_id == ''`, respecting `excluded_genres` — NEVER borrowing another combo's cards),
         fixing the silent empty-list failure under `strict_combo`.
    """
    strict_combo = str(combo_id or '').strip()
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    all_cards: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if strict_combo:
        for c in list_attitude_cards(conn, combo_id=strict_combo, status='approved', limit=80):
            seen_ids.add(c['id'])
            all_cards.append({**c, '_layer': 'combo_exact'})
    for c in list_attitude_cards(conn, genre_ids=list(want_genres) or None, combo_id=None, status='approved', limit=120):
        if c['id'] in seen_ids:
            continue
        if strict_combo and str(c.get('combo_id') or '').strip():
            continue
        seen_ids.add(c['id'])
        all_cards.append({**c, '_layer': 'genre_base'})
    # Merge v6.9 runtime etiquette & stranger-distance cards in-memory (keeps 26-card DB seed contract intact
    # while immediately upgrading every read-only and live DB runtime query!)
    for c in (*BUILTIN_ATTITUDE_CARDS, *EXTENDED_ETIQUETTE_ATTITUDE_CARDS):
        if c['id'] in seen_ids:
            continue
        seen_ids.add(c['id'])
        all_cards.append({
            **c, 'lineage_name': (ATTITUDE_LINEAGE_MAP.get(c['lineage']) or {}).get('name', c['lineage']),
            'genre_tags': list(c.get('genre_tags') or ()), 'source_kind': 'curated', '_layer': 'genre_base',
        })
    if not all_cards:
        return []

    sb = scene_body or {}
    picked: list[dict[str, Any]] = []
    picked_ids: set[str] = set()
    max_total = max(limit_base + limit_shift, 4) if isinstance(sb.get('scene_attitude_plan'), list) and sb.get('scene_attitude_plan') else (limit_base + limit_shift)

    # 1. Explicit role-bound selection from `scene_attitude_plan`
    raw_plan = sb.get('scene_attitude_plan')
    if isinstance(raw_plan, list):
        for entry in raw_plan[:6]:
            if not isinstance(entry, dict):
                continue
            actor = str(entry.get('actor') or entry.get('character') or '').strip()
            target = str(entry.get('target') or '').strip()
            pair_label = f'{actor} → {target}' if (actor and target) else actor
            trigger_note = str(entry.get('trigger') or '').strip()
            for field_key, is_shift in (('attitude', False), ('shift_to', True)):
                ref_val = str(entry.get(field_key) or '').strip()
                if not ref_val:
                    continue
                matched = _match_attitude_by_ref(all_cards, ref_val)
                if matched and matched['id'] not in picked_ids:
                    picked_ids.add(matched['id'])
                    clean_card = {k: v for k, v in matched.items() if k != '_layer'}
                    if pair_label:
                        clean_card['bound_pair'] = pair_label + ('（态度骤转）' if is_shift else '')
                    if trigger_note and is_shift:
                        clean_card['bound_trigger'] = trigger_note
                    picked.append(clean_card)
                    if len(picked) >= max_total:
                        return picked

    # 1b. Explicit character-card `bound_attitudes` fallback for present cast
    if len(picked) < max_total:
        for c in (char_cards or ()):
            body = c.get('body') if isinstance(c.get('body'), dict) else c
            if not isinstance(body, dict):
                continue
            cname = str(body.get('name') or '').strip()
            for ref_val in (body.get('bound_attitudes') or ())[:2]:
                matched = _match_attitude_by_ref(all_cards, str(ref_val or ''))
                if matched and matched['id'] not in picked_ids:
                    picked_ids.add(matched['id'])
                    clean_card = {k: v for k, v in matched.items() if k != '_layer'}
                    if cname:
                        clean_card['bound_pair'] = f'{cname}（角色绑定态度）'
                    picked.append(clean_card)
                    if len(picked) >= max_total:
                        return picked

    # 2. Scene/relationship keyword scoring across layered pool to fill remaining base/shift slots
    beats_blob = ' '.join(str(b) for b in (sb.get('plot_beats') or ()) if b) if isinstance(sb.get('plot_beats'), list) else ''
    scene_blob = ' '.join(
        str(sb.get(k) or '')
        for k in ('title', 'chapter_synopsis', 'goal', 'conflict', 'choice', 'planned_result', 'chapter_payoff', 'arc_beat', 'emotional_arc')
    ) + (' ' + beats_blob if beats_blob else '')
    present_tokens: set[str] = set()
    for c in (char_cards or ()):
        if isinstance(c, dict):
            if cid := str(c.get('card_id') or c.get('id') or '').strip():
                present_tokens.add(cid)
            body_p = c.get('body') if isinstance(c.get('body'), dict) else c
            if isinstance(body_p, dict):
                if nm := str(body_p.get('name') or '').strip():
                    present_tokens.add(nm)
    rel_texts: list[str] = []
    for c in (char_cards or ()):
        body = c.get('body') if isinstance(c.get('body'), dict) else c
        if not isinstance(body, dict):
            continue
        for rel in (body.get('asymmetric_relations') or ()):
            if not isinstance(rel, dict):
                continue
            tid = str(rel.get('target_id') or '').strip()
            tnm = str(rel.get('target_name') or '').strip()
            if present_tokens and (scene_blob.strip() or len(char_cards or ()) >= 2):
                if not ((tid and tid in present_tokens) or (tnm and tnm in present_tokens) or (tnm and len(tnm) >= 2 and tnm in scene_blob)):
                    continue
            rel_texts.append(' '.join(
                str(rel.get(k) or '')
                for k in ('perceived_tier', 'surface_attitude', 'true_attitude', 'attitude', 'trust', 'knows_about_target')
            ))
        for k in ('current_mood', 'public_persona', 'emotional_traits', 'memory_anchor', 'operating_code', 'cognitive_ceiling'):
            if body.get(k):
                rel_texts.append(str(body[k]))
    if isinstance(sb.get('character_initial_moods'), dict):
        rel_texts.extend(str(v) for v in sb['character_initial_moods'].values() if v)
    full_blob = ' '.join(rel_texts) + ' ' + scene_blob
    # A completed script is more specific than chapter plans or character
    # histories. Use performed events and dialogue to qualify unbound examples.
    performed_text = ' '.join(
        str(row[field]) for row in (sb.get('chapter_script') or ()) if isinstance(row, dict)
        for field in ('action_and_natural_turn', 'action_and_drama_flow', 'key_plot_actions',
                      'dialogue_subtext_anchors', 'dialogue_register_and_subtext', 'scene_exit_state')
        if row.get(field)
    ).strip() or scene_blob
    # A local handoff can specify the participants' register without implying
    # any change of allegiance or status. It qualifies ordinary manners only.
    base_text = performed_text + ' ' + ' '.join(
        str(row['courtesy_handoff_cue']) for row in (sb.get('chapter_script') or ())
        if isinstance(row, dict) and row.get('courtesy_handoff_cue'))

    base_scored: list[tuple[int, dict[str, Any]]] = []
    shift_scored: list[tuple[int, dict[str, Any]]] = []
    for card in all_cards:
        if card['id'] in picked_ids:
            continue
        current_text = performed_text if card['lineage'] == 'attitude_shift' else base_text
        keywords = [kw for kw in (card.get('keywords') or ()) if isinstance(kw, str) and kw.strip()]
        hits = [kw for kw in keywords if (kw in current_text if len(kw) > 1
                else re.search(rf'(?<!\w){re.escape(kw)}(?!\w)', current_text))]
        name = re.sub(r'^(?:【[^】]*】)+', '', str(card.get('name') or '')).strip()
        named = bool(name and name in current_text)
        if not hits and not named:
            continue
        score = len(hits) * 12 + (8 if named else 0)
        if card.get('_layer') == 'combo_exact':
            score += 18
        if want_genres and (set(card.get('genre_tags') or ()) & want_genres):
            score += 20
        if card.get('source_kind') != 'curated':
            score += 10
        if _LEDGER_ATTITUDE_NAME_RE.search(str(card.get('name') or '')) and not _LEDGER_SCENE_CUE_RE.search(full_blob):
            continue
        if card['lineage'] == 'attitude_shift':
            shift_scored.append((score, card))
        else:
            base_scored.append((score, card))

    base_scored.sort(key=lambda kv: (-kv[0], kv[1]['id']))
    shift_scored.sort(key=lambda kv: (-kv[0], kv[1]['id']))

    used_lineages: set[str] = {str(p.get('lineage') or '') for p in picked}
    base_count = sum(1 for p in picked if p.get('lineage') != 'attitude_shift')
    shift_count = sum(1 for p in picked if p.get('lineage') == 'attitude_shift')

    for sc, card in base_scored:
        if base_count >= limit_base or len(picked) >= max_total:
            break
        if sc <= 0 and base_count > 0:
            break
        if card['lineage'] in used_lineages and base_count > 0:
            continue
        used_lineages.add(card['lineage'])
        picked.append({k: v for k, v in card.items() if k != '_layer'})
        picked_ids.add(card['id'])
        base_count += 1
    if shift_count < limit_shift and len(picked) < max_total and shift_scored and shift_scored[0][0] > 0:
        picked.append({k: v for k, v in shift_scored[0][1].items() if k != '_layer'})
    return picked
