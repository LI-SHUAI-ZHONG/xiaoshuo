"""Structured Major-Event Blueprints (L0 Finale + L1 Volume Master), Far-Horizon Landmarks/Bosses,
6-Category Genre-Adaptive Subplot Whitelist, Restored Core Design Craft, and Anti-Rogue/Anti-Hollow Gates.

All logic here is genre-adaptive (zero genre bleed across Xuanhuan / Urban / Mystery / Romance / History / Slice).
"""
from __future__ import annotations

import re
from typing import Any


# ══════════════════════════════════════════════════════════════════════════════
# 1. SIX CANONICAL SUBPLOT CATEGORIES (UNIVERSAL + GENRE-ADAPTIVE MAPPING)
# ══════════════════════════════════════════════════════════════════════════════

SUBPLOT_CATEGORIES: tuple[str, ...] = (
    '机缘资源筹码',
    '能力副职进阶',
    '势力强援博弈',
    '恩怨宿敌清算',
    '情感羁绊私事',
    '身世幕后暗查',
)

SUBPLOT_CATEGORY_SET: frozenset[str] = frozenset(SUBPLOT_CATEGORIES)

SUBPLOT_ORIGIN_TYPES: tuple[str, ...] = ('大事件衍生', '途中人物生发')
SUBPLOT_ORIGIN_TYPE_SET: frozenset[str] = frozenset(SUBPLOT_ORIGIN_TYPES)

_LEGACY_CATEGORY_ALIASES: dict[str, str] = {
    '主角短板补强': '机缘资源筹码',
    '资源机缘': '机缘资源筹码',
    '机缘夺宝': '机缘资源筹码',
    '资源筹码': '机缘资源筹码',
    '奇物机缘': '机缘资源筹码',
    '能力进阶': '能力副职进阶',
    '副职进阶': '能力副职进阶',
    '功法技艺': '能力副职进阶',
    '势力博弈': '势力强援博弈',
    '强援结盟': '势力强援博弈',
    '势力结盟': '势力强援博弈',
    '派系博弈': '势力强援博弈',
    '恩怨清算': '恩怨宿敌清算',
    '宿敌复仇': '恩怨宿敌清算',
    '复仇清算': '恩怨宿敌清算',
    '活人情感关系': '情感羁绊私事',
    '情感羁绊': '情感羁绊私事',
    '感情羁绊': '情感羁绊私事',
    '人物私事': '情感羁绊私事',
    '核心悬念暗流': '身世幕后暗查',
    '幕后暗查': '身世幕后暗查',
    '身世暗查': '身世幕后暗查',
    '悬念暗查': '身世幕后暗查',
}

_TRACK_SUBPLOT_EXAMPLES: dict[str, dict[str, str]] = {
    'xuanhuan_xianxia': {
        '机缘资源筹码': '稀缺奇物/异火/秘境灵材/破境底牌筹码争夺线',
        '能力副职进阶': '炼药/炼器/阵道副职认证、绝学残篇补全或境界瓶颈破壁线',
        '势力强援博弈': '结交落难强者/宗门长老、拉拢大族强援或组建联盟博弈线',
        '恩怨宿敌清算': '退婚羞辱、叛门背师、宗门追杀或宿敌旧账分期清算线',
        '情感羁绊私事': '错位情缘、红颜知己守护、师徒救护或同伴独立私事线',
        '身世幕后暗查': '家族信物秘密、失踪亲人线索、跨卷幕后黑手与暗殿追踪线',
    },
    'urban_modern': {
        '机缘资源筹码': '稀缺渠道、捡漏大件、核心招标项目或关键启动资金筹码线',
        '能力副职进阶': '专业手艺精进、行业考级评审、技术专利壁垒或考核破线',
        '势力强援博弈': '结识幕后靠山、资本盟友合作、业内前辈站队与多方掣肘线',
        '恩怨宿敌清算': '职场打压、商业背刺、竞争对手截胡或旧案公道清算线',
        '情感羁绊私事': '家人冷暖守护、感情试探拉扯、挚友/导师个人困境私事线',
        '身世幕后暗查': '行业利益黑幕、陈年违规批文、幕后操控资本或身世暗线',
    },
    'mystery_crime': {
        '机缘资源筹码': '关键物证获取、匿名线人通道、冷案卷宗调阅权限筹码线',
        '能力副职进阶': '鉴证技术、犯罪侧写、密码破译或跨部门破案权限突破线',
        '势力强援博弈': '警队内部分歧、法医/检方/外部专家协作与体制掣肘线',
        '恩怨宿敌清算': '连环嫌犯挑衅反扑、旧案漏网真凶或私仇借刀杀人清算线',
        '情感羁绊私事': '搭档信任裂痕、受害者家属牵挂、关键证人各自难言私事线',
        '身世幕后暗查': '多起旧案共同幕后主使、内鬼泄密链路与陈年悬案真相线',
    },
    'romance_palace': {
        '机缘资源筹码': '嫁妆田产、商号银钱、密信把柄或关键信物筹码攥取线',
        '能力副职进阶': '医术/管账/谋略/才艺立身与打破身份限制的进阶线',
        '势力强援博弈': '结交贵人盟友、后宅/朝堂派系借力与利益同盟博弈线',
        '恩怨宿敌清算': '前世/昔日陷害反击、嫡庶/情敌/宿敌夺权旧账清算线',
        '情感羁绊私事': '双向试探拉扯、错位误会升温、挚友/近侍独立情事与抉择线',
        '身世幕后暗查': '身世错换之谜、母族旧案翻案或前朝/府邸幕后黑手暗查线',
    },
    'history_military': {
        '机缘资源筹码': '粮草军械、钱庄盐铁商路、密诏虎符或地利关隘筹码线',
        '能力副职进阶': '治政改制、练兵阵法、工坊器物革新或科举军功晋阶线',
        '势力强援博弈': '收服武将文臣、门阀世家结盟、边镇与朝堂多方博弈线',
        '恩怨宿敌清算': '抄家灭门旧仇、奸佞构陷反杀、叛将宿敌战场清算线',
        '情感羁绊私事': '乱世红颜/故交家眷守护、同袍生死托付与配角私愿线',
        '身世幕后暗查': '皇室储位秘辛、敌国细作潜伏网或军饷贪腐幕后追查线',
    },
    'slice_build': {
        '机缘资源筹码': '稀缺食材原料、独门配方、黄金铺面或关键货源渠道线',
        '能力副职进阶': '手艺打磨、招牌新品研发、老字号评级或技艺传承线',
        '势力强援博弈': '邻里口碑联盟、行会互助、上游农户/商队长期合作线',
        '恩怨宿敌清算': '同行眼红拆台、黑心供应商反制或恶意挤兑风波清算线',
        '情感羁绊私事': '日常温情陪伴、欢喜冤家升温、熟客与帮工各自生活私事线',
        '身世幕后暗查': '老字号断代往事、祖传秘方来历或故人遗留谜团暗查线',
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# 1B. FIVE EVENT STAGE ARCHETYPES (L1 VOLUME MASTER & L2 STAGE ROTATION)
#     & RESTORED EIGHT CONFLICT TYPES (板块43: 43.1–43.8 + 43.10 ROTATION)
# ══════════════════════════════════════════════════════════════════════════════

EVENT_ARCHETYPES: tuple[str, ...] = (
    '公开大比考核立威',
    '险境探索夺取筹码',
    '势力围剿破局突围',
    '限时危局绝境破境',
    '暗线摊牌多方博弈',
)

EVENT_ARCHETYPE_SET: frozenset[str] = frozenset(EVENT_ARCHETYPES)

_EVENT_ARCHETYPE_ALIASES: dict[str, str] = {
    '公开大比': '公开大比考核立威',
    '考核立威': '公开大比考核立威',
    '公开考核': '公开大比考核立威',
    '约战立威': '公开大比考核立威',
    '擂台大比': '公开大比考核立威',
    '险境探索': '险境探索夺取筹码',
    '秘境夺宝': '险境探索夺取筹码',
    '资源夺取': '险境探索夺取筹码',
    '险境历练': '险境探索夺取筹码',
    '势力围剿': '势力围剿破局突围',
    '破局突围': '势力围剿破局突围',
    '宗门围杀': '势力围剿破局突围',
    '围剿反杀': '势力围剿破局突围',
    '限时危局': '限时危局绝境破境',
    '绝境破境': '限时危局绝境破境',
    '危机爆发': '限时危局绝境破境',
    '暗线摊牌': '暗线摊牌多方博弈',
    '多方博弈': '暗线摊牌多方博弈',
    '真相摊牌': '暗线摊牌多方博弈',
}

_TRACK_ARCHETYPE_EXAMPLES: dict[str, dict[str, str]] = {
    'xuanhuan_xianxia': {
        '公开大比考核立威': '约战立威、宗门大比、炼药/炼器大会公开夺魁',
        '险境探索夺取筹码': '绝地历练、秘境遗迹争异火/奇物/传承底牌',
        '势力围剿破局突围': '宗门强敌围杀突围、攻山清算旧账或营救强援',
        '限时危局绝境破境': '异火暴动、兽潮/天劫压顶或绝境中逆势破境',
        '暗线摊牌多方博弈': '大族盛会揭露古玉/幕后暗殿真相与联军博弈',
    },
    'urban_modern': {
        '公开大比考核立威': '公开考核、行业评审、竞标拍卖或现场鉴宝立威',
        '险境探索夺取筹码': '外埠寻源、抢夺稀缺渠道/核心标的或技术攻关',
        '势力围剿破局突围': '商战联合封杀、职场构陷围剿下的反手突围',
        '限时危局绝境破境': '拆迁断电/资金断链/舆情暴雷倒计时内绝境翻盘',
        '暗线摊牌多方博弈': '听证会/股东会/公开验器当众掀开行业黑幕',
    },
    'mystery_crime': {
        '公开大比考核立威': '公开听证、庭审质证或跨部门专案复盘当众定调',
        '险境探索夺取筹码': '封闭现场勘查、旧档深挖或潜入险地抢拿铁证',
        '势力围剿破局突围': '遭内鬼设局反咬、嫌犯设伏围堵中的逆向破网',
        '限时危局绝境破境': '连环案倒计时救人、停电暴雪孤岛限期锁凶',
        '暗线摊牌多方博弈': '多方嫌疑人对质、拆穿伪造证据揭破幕后主使',
    },
    'romance_palace': {
        '公开大比考核立威': '宫宴/诗会/宗族大议公开露锋芒反压宿敌',
        '险境探索夺取筹码': '离京查账、暗访旧庄或抢夺关键密信/嫁妆筹码',
        '势力围剿破局突围': '后宅联手构陷、派系借刀发难中的借力反杀',
        '限时危局绝境破境': '限期自证清白、突发时疫/军急下的共渡生死关',
        '暗线摊牌多方博弈': '御前/宗祠当众对质揭破身世或前朝旧案翻盘',
    },
    'history_military': {
        '公开大比考核立威': '科举会试、校场阅兵、朝堂廷议或会盟立威',
        '险境探索夺取筹码': '出使筹粮、开辟商路盐铁或奇袭夺取要隘军械',
        '势力围剿破局突围': '敌军合围守城、门阀政敌联合弹劾下的破局反击',
        '限时危局绝境破境': '孤城援绝倒计时、灾荒兵变迫近时的破釜沉舟',
        '暗线摊牌多方博弈': '宫变对峙、拆穿细作密谋与多方诸侯合纵连横',
    },
    'slice_build': {
        '公开大比考核立威': '厨艺/手艺评比、市集展销或老字号评审一战成名',
        '险境探索夺取筹码': '远行寻访稀缺原料、抢救失传古方或拿下黄金铺位',
        '势力围剿破局突围': '同行联合断供、恶意挤兑造谣下的口碑反制突围',
        '限时危局绝境破境': '大单限期交付、天灾断路原料告急时的应急革新',
        '暗线摊牌多方博弈': '行会公议对质拆穿黑心商战、厘清老字号旧案',
    },
}

CONFLICT_TYPES_43: tuple[tuple[str, str], ...] = (
    ('资源争夺', '双方争夺稀缺物资、名额、地盘、资金或关键物件（43.1）'),
    ('信息博弈', '信息不对称下的试探、套话、伪装、截胡与情报反制（43.2）'),
    ('制度压迫', '规矩、考核线、权势门槛或体制条框卡死主角去路（43.3）'),
    ('道德困境', '两难取舍——救人/守义与自保/大局无法两全（43.4）'),
    ('信任危机', '盟友/亲近之人起疑、误判、背刺或站队摇摆（43.5）'),
    ('时间压力', '明确截止倒计时迫近，慢一步即不可挽回（43.6）'),
    ('身份冲突', '公开身份与隐秘底牌碰撞、阶层落差或立场对立（43.7）'),
    ('预期反转', '按常规筹划推进却撞出意料之外的第三变量彻底改道（43.8）'),
)

CONFLICT_TYPE_NAMES: tuple[str, ...] = tuple(k for k, _ in CONFLICT_TYPES_43)

# Seven canonical genre-adaptive plot propulsion trigger modes (grounded in 122.1-122.25, 42.4/42.5/42.7, 116.6/116.7, 121.11, 20.2/20.3)
PROPULSION_MODES: tuple[tuple[str, str], ...] = (
    ('主角已知与自主谋划', '主角凭初始知情、先手记忆或当下真实缺口（缺钱/缺材料/卡瓶颈）主动去挣、去换、去探索（受世界经济与代价约束，对应 122.24）'),
    ('功能NPC按身份递线', '主角踏入具体场所或需求重合时，当地掌柜/牙人/佣兵/线人/考官等基于自身生计与利益开价交易、委托或漏出情报（严守 121.11 阶层认知边界，绝非站街发任务）'),
    ('关键角色带私事入局', '盟友/师父/红颜/同门等重要剧情人物因自身私事、危机、引荐或立场分歧主动找上门或触发交汇（对应 42.7：每卷至少 30%–40% 转折由配角发起）'),
    ('不可抗外力逼迫', '被势力追杀、断供、查封、拆迁/考核倒计时、制度打压或天灾战乱把主角逼离安全区（对应 122.23 冲突升级与 20.3 资源断流）'),
    ('意外偶发与错位撞破', '办事/赶路途中撞见异象、截胡、误听密谈、捡漏或踩雷（须有世界生态或前置隐患依据，对应 42.4/116.7，严禁机械降神）'),
    ('世界自动运转与暗线撞入', '拍卖会/大比/秘境按期开启、势力扩张或 2C 反派阴谋链按时钟推进自然撞上主角（对应 20.2 自动运转事件）'),
    ('旧账余波与伏笔兑现', '前文办过的事、得罪的势力、留下的物件载体或早埋支线滚出第二波余波或到窗引爆（对应 42.5 余波链与 122.25 伏笔回收）'),
)

PROPULSION_MODE_NAMES: tuple[str, ...] = tuple(k for k, _ in PROPULSION_MODES)

_PROPULSION_ALIASES: dict[str, str] = {
    '主角自主探索': '主角已知与自主谋划',
    '主角主动谋划': '主角已知与自主谋划',
    '主角初始已知': '主角已知与自主谋划',
    '自主谋划': '主角已知与自主谋划',
    '自主探索': '主角已知与自主谋划',
    '功能NPC递线': '功能NPC按身份递线',
    'NPC消息': '功能NPC按身份递线',
    'NPC情报': '功能NPC按身份递线',
    'NPC委托': '功能NPC按身份递线',
    '关键角色入局': '关键角色带私事入局',
    '配角带私事入局': '关键角色带私事入局',
    '关键角色提供消息': '关键角色带私事入局',
    '剧情角色提供消息': '关键角色带私事入局',
    '外力逼迫': '不可抗外力逼迫',
    '不可抗拒因素': '不可抗外力逼迫',
    '被追杀': '不可抗外力逼迫',
    '被迫逃亡': '不可抗外力逼迫',
    '意外偶发': '意外偶发与错位撞破',
    '偶发变数': '意外偶发与错位撞破',
    '意外产生支线': '意外偶发与错位撞破',
    '世界自动运转': '世界自动运转与暗线撞入',
    '暗线撞入': '世界自动运转与暗线撞入',
    '反派暗线撞入': '世界自动运转与暗线撞入',
    '旧账余波': '旧账余波与伏笔兑现',
    '伏笔兑现': '旧账余波与伏笔兑现',
    '伏笔回收': '旧账余波与伏笔兑现',
}

SUBPLOT_DUAL_EXITS: tuple[tuple[str, str], ...] = (
    ('当段收口换筹码', '在当前阶段/单元闭环收口，主角落袋钱财、稀缺资源、情报、盟友或实力，直接拿去破主线卡点或支付新区域入场筹码'),
    ('途中留痕埋伏笔', '推进主线或换地图途中只完成自然相遇与物理载体/人情/梁子留痕，登记回收窗口到本卷后段或下一卷新地图再借「旧账余波与伏笔兑现」引爆'),
)


# ══════════════════════════════════════════════════════════════════════════════
# 1C. FULL-BOOK MACRO WORLD ATLAS (1W) & BACKWARD-ENGINEERED BOOK MAJOR EVENTS
# ══════════════════════════════════════════════════════════════════════════════

WORLD_ATLAS_SLOTS: tuple[tuple[str, str], ...] = (
    ('world_map_tiers', '完整世界地图与疆域层级'),
    ('faction_distribution', '全书势力分布与阵营制衡'),
    ('social_system_and_hierarchy', '社会体系、阶级划分与晋升壁垒'),
    ('scarce_resources_map', '全书核心稀缺资源与载体分布'),
    ('world_status_quo_and_crisis', '世界现状与历史危机暗流'),
    ('power_and_economy_rules', '底层力量/运行规则与经济代价铁律'),
    ('core_cast_roster', '全书核心人物与反派梯队实名锚定表'),
)

_ATLAS_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    '某帝国', '某王国', '某城市', '某区域', '某地', '某处', '未知区域', '未知地点',
    '某势力', '某宗门', '某组织', '某家族', '神秘势力', '未知势力',
    '某反派', '某大反派', '某主角', '某盟友', '神秘人', '神秘强者', '某神秘', '待定', '未定',
)


_ATLAS_PLACEHOLDER_RE = re.compile(
    r'^(?:某|某个|未知|神秘)[\u4e00-\u9fffA-Za-z0-9]{0,8}'
    r'(?:大反派|反派|主角|盟友|对手|强者|人物|长老|宗主|首领|BOSS|势力|宗门|帝国|王国|家族|组织|区域|城市|城镇|大陆|秘境|地方|地点)',
    re.IGNORECASE,
)


def _is_placeholder_entity_name(name: str) -> bool:
    s = name.strip()
    if not s:
        return True
    return any(tok in s for tok in _ATLAS_PLACEHOLDER_MARKERS) or bool(_ATLAS_PLACEHOLDER_RE.search(s))


def normalize_world_macro_atlas(raw: Any) -> dict[str, Any]:
    """Losslessly normalize Step 1W Full-Book Macro World Sandbox + Core Cast Roster."""
    if not isinstance(raw, dict) or not raw:
        return {}
    src = raw.get('world_macro_atlas') if isinstance(raw.get('world_macro_atlas'), dict) else raw
    out: dict[str, Any] = {}

    raw_map = src.get('world_map_tiers') or src.get('world_map') or src.get('map_tiers') or src.get('regions')
    if isinstance(raw_map, list):
        clean_map: list[dict[str, str]] = []
        for item in raw_map[:10]:
            if isinstance(item, str) and item.strip():
                clean_map.append({'region_name': item.strip()[:80]})
            elif isinstance(item, dict):
                rname = _txt(item.get('region_name') or item.get('name') or item.get('region') or item.get('title'), 80)
                if not rname:
                    continue
                row: dict[str, str] = {'region_name': rname}
                for fk, aliases in (
                    ('tier_level', ('tier_level', 'tier', 'level', 'scale')),
                    ('appear_stage', ('appear_stage', 'volume_span', 'stage', 'volume')),
                    ('core_features_and_entry_threshold', ('core_features_and_entry_threshold', 'features', 'entry_threshold', 'description', 'rule')),
                    ('connected_routes', ('connected_routes', 'routes', 'connections', 'next_region')),
                ):
                    for ak in aliases:
                        if val := _txt(item.get(ak), 240):
                            row[fk] = val
                            break
                clean_map.append(row)
        if clean_map:
            out['world_map_tiers'] = clean_map
    elif map_txt := _txt(raw_map, 680):
        out['world_map_tiers'] = [{'region_name': '全书疆域概览', 'core_features_and_entry_threshold': map_txt}]

    raw_fac = src.get('faction_distribution') or src.get('factions') or src.get('major_factions')
    if isinstance(raw_fac, list):
        clean_fac: list[dict[str, str]] = []
        for item in raw_fac[:12]:
            if isinstance(item, str) and item.strip():
                clean_fac.append({'faction_name': item.strip()[:80]})
            elif isinstance(item, dict):
                fname = _txt(item.get('faction_name') or item.get('name') or item.get('faction') or item.get('title'), 80)
                if not fname:
                    continue
                row = {'faction_name': fname}
                for fk, aliases in (
                    ('region', ('region', 'location', 'territory', 'arena')),
                    ('tier', ('tier', 'level', 'appear_stage')),
                    ('core_interest_and_stance', ('core_interest_and_stance', 'interest', 'stance', 'role', 'resources_held')),
                    ('rival_or_ally', ('rival_or_ally', 'relations', 'rivals', 'allies')),
                ):
                    for ak in aliases:
                        if val := _txt(item.get(ak), 220):
                            row[fk] = val
                            break
                clean_fac.append(row)
        if clean_fac:
            out['faction_distribution'] = clean_fac
    elif fac_txt := _txt(raw_fac, 680):
        out['faction_distribution'] = [{'faction_name': '全书势力总览', 'core_interest_and_stance': fac_txt}]

    raw_cast = src.get('core_cast_roster') or src.get('key_cast_roster') or src.get('core_cast') or src.get('macro_cast')
    if isinstance(raw_cast, list):
        clean_cast: list[dict[str, str]] = []
        for item in raw_cast[:14]:
            if isinstance(item, str) and item.strip():
                clean_cast.append({'name': item.strip()[:60]})
            elif isinstance(item, dict):
                cname = _txt(item.get('name') or item.get('character_name') or item.get('title'), 60)
                if not cname:
                    continue
                crow: dict[str, str] = {'name': cname}
                for fk, aliases in (
                    ('camp_role', ('camp_role', 'role', 'tier', 'position', 'camp')),
                    ('region_and_faction', ('region_and_faction', 'faction', 'region', 'affiliation')),
                    ('appear_stage', ('appear_stage', 'volume_span', 'stage', 'first_appear_stage')),
                    ('core_motive_and_tension', ('core_motive_and_tension', 'motive', 'obsession', 'want', 'tension_with_protagonist')),
                ):
                    for ak in aliases:
                        if val := _txt(item.get(ak), 240):
                            crow[fk] = val
                            break
                clean_cast.append(crow)
        if clean_cast:
            out['core_cast_roster'] = clean_cast

    for fk, aliases, cap in (
        ('social_system_and_hierarchy', ('social_system_and_hierarchy', 'social_hierarchy', 'class_system', 'social_system', 'hierarchy'), 680),
        ('scarce_resources_map', ('scarce_resources_map', 'resource_distribution', 'core_resources', 'resources_map', 'scarce_resources'), 680),
        ('world_status_quo_and_crisis', ('world_status_quo_and_crisis', 'world_status_quo', 'current_world_crisis', 'status_quo', 'macro_crisis'), 680),
        ('power_and_economy_rules', ('power_and_economy_rules', 'power_system', 'world_rules', 'economy_and_power'), 580),
    ):
        for ak in aliases:
            if val := _txt(src.get(ak), cap):
                out[fk] = val
                break
    return out


def format_world_macro_atlas_prose(
    atlas: Any,
    *,
    volume_index: int | None = None,
    compact: bool = False,
) -> list[str]:
    """Render Step 1W Full-Book Macro World Sandbox & Core Cast Roster into readable lines."""
    norm = normalize_world_macro_atlas(atlas)
    if not norm:
        return []
    lines: list[str] = []
    if volume_index:
        lines.append(f'### ★ 1W 全书宏观世界沙盘与核心人物总锚定（仅第 {volume_index} 卷所属区域与人物可直接展开，后卷区域、势力与终局对手仅作大局坐标严禁提前抢演）')
    else:
        lines.append('### ★ 1W 全书宏观世界沙盘与核心人物总锚定（所有全书大事件必须直接长在以下实名地图、势力、阶级、资源、世界现状与核心人物之上）')

    if isinstance(rmap := norm.get('world_map_tiers'), list) and rmap:
        lines.append('- 完整世界地图与疆域层级：')
        for r in rmap[: (5 if compact else 10)]:
            bits = [x for x in (
                f"层级:{r['tier_level']}" if r.get('tier_level') else '',
                f"登场:{r['appear_stage']}" if r.get('appear_stage') else '',
                f"特征与门槛:{r['core_features_and_entry_threshold'][:160]}" if r.get('core_features_and_entry_threshold') else '',
                f"连通路径:{r['connected_routes'][:100]}" if r.get('connected_routes') else '',
            ) if x]
            lines.append(f"  · 【区域·{r['region_name']}】" + '｜'.join(bits))
    if isinstance(rfac := norm.get('faction_distribution'), list) and rfac:
        lines.append('- 全书势力分布与阵营制衡：')
        for f in rfac[: (5 if compact else 10)]:
            bits = [x for x in (
                f"盘踞:{f['region']}" if f.get('region') else '',
                f"层级:{f['tier']}" if f.get('tier') else '',
                f"诉求与掌控:{f['core_interest_and_stance'][:140]}" if f.get('core_interest_and_stance') else '',
                f"敌友制衡:{f['rival_or_ally'][:100]}" if f.get('rival_or_ally') else '',
            ) if x]
            lines.append(f"  · 【势力·{f['faction_name']}】" + '｜'.join(bits))
    if isinstance(rcast := norm.get('core_cast_roster'), list) and rcast:
        hdr = (
            f'- 全书核心人物与反派梯队实名锚定表（仅第 {volume_index} 卷登场人物直接启用，后卷/终局核心人物严禁提前正面露面泄底）：'
            if volume_index else
            '- 全书核心人物与反派梯队实名锚定表（1B/2B/2D 必须严格沿用实名，严禁改名或用无名氏代替）：'
        )
        lines.append(hdr)
        for c in rcast[: (6 if compact else 14)]:
            bits = [x for x in (
                f"定位:{c['camp_role']}" if c.get('camp_role') else '',
                f"所属区域/势力:{c['region_and_faction']}" if c.get('region_and_faction') else '',
                f"登场:{c['appear_stage']}" if c.get('appear_stage') else '',
                f"核心执念与冲突:{c['core_motive_and_tension'][:150]}" if c.get('core_motive_and_tension') else '',
            ) if x]
            lines.append(f"  · 【核心人物·{c['name']}】" + '｜'.join(bits))
    cap = 260 if compact else 520
    for fk, flbl in (
        ('social_system_and_hierarchy', '社会体系、阶级划分与晋升壁垒'),
        ('scarce_resources_map', '全书核心稀缺资源与载体分布'),
        ('world_status_quo_and_crisis', '世界现状与历史危机暗流'),
        ('power_and_economy_rules', '底层力量/运行规则与经济代价铁律'),
    ):
        if val := _txt(norm.get(fk), cap):
            lines.append(f'- {flbl}：{val}')
    return lines


def normalize_book_major_events(raw: Any) -> list[dict[str, str]]:
    """Normalize backward-engineered full-book milestone major events chain (`book_major_events`)."""
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for idx, item in enumerate(raw[:8], 1):
        if not isinstance(item, dict):
            continue
        base = normalize_major_event_blueprint(item)
        if not isinstance(base, dict) or not base:
            continue
        row = dict(base)
        if ev_idx := _txt(item.get('event_index') or item.get('id'), 30):
            row['event_index'] = ev_idx
        else:
            row['event_index'] = f'ME{idx}'
        for fk, aliases, cap in (
            ('volume_span', ('volume_span', 'volume', 'stage', 'appear_stage'), 60),
            ('world_atlas_anchor', ('world_atlas_anchor', 'world_anchor', 'atlas_anchor', 'map_and_faction_anchor'), 320),
            ('feeds_into_finale_chip', ('feeds_into_finale_chip', 'finale_chip', 'backward_link_to_finale', 'handoff_to_next_major_event'), 320),
        ):
            for ak in aliases:
                if val := _txt(item.get(ak), cap):
                    row[fk] = val
                    break
        out.append(row)
    return out


def format_book_major_events_prose(events: Any, *, compact: bool = False) -> list[str]:
    """Render the full-book backward-engineered major-event chain cleanly."""
    norm = normalize_book_major_events(events)
    if not norm:
        return []
    lines = ['- 全书核心大事件链（基于 1W 世界沙盘从 L0 终局往回倒推的跨卷里程碑）：']
    for idx, ev in enumerate(norm[:8], 1):
        tag = ev.get('event_index') or f'ME{idx}'
        vsp = f"[{ev['volume_span']}]" if ev.get('volume_span') else ''
        base_str = format_major_event_blueprint_prose(ev, label=f'全书大事件{tag}{vsp}', compact=compact)
        extra_bits = [x for x in (
            f"世界沙盘锚点:{ev['world_atlas_anchor'][:180]}" if ev.get('world_atlas_anchor') else '',
            f"反推递给终局/下阶筹码:{ev['feeds_into_finale_chip'][:180]}" if ev.get('feeds_into_finale_chip') else '',
        ) if x]
        lines.append('  · ' + base_str + (('｜' + '｜'.join(extra_bits)) if extra_bits else ''))
    return lines


def check_world_macro_atlas_substance(
    atlas: Any,
    *,
    multi_volume: bool = True,
    require_cast: bool = True,
) -> list[str]:
    """Deterministic substance gate for Step 1W Full-Book Macro World Sandbox + Core Cast Roster."""
    norm = normalize_world_macro_atlas(atlas)
    if not norm:
        return ['缺少 1W 全书宏观世界沙盘与核心人物锚定表（world_macro_atlas），无法在无完整世界地图与核心人物的前提下设计全书大事件。']
    issues: list[str] = []
    rmap = norm.get('world_map_tiers') or []
    if not rmap:
        issues.append('1W 世界沙盘缺少完整世界地图与疆域层级（world_map_tiers）。')
    elif multi_volume and len(rmap) < 2:
        issues.append('多卷长篇的 1W 世界地图层级过单薄（不足 2 个疆域层级），请写清从起始区到中后期/终局大区的完整疆域阶梯。')
    for r in rmap:
        rn = _txt(r.get('region_name'), 50)
        if _is_placeholder_entity_name(rn):
            issues.append(f'1W 世界地图区域名「{rn}」为占位空名，请起具体真实区域名。')
            break

    rfac = norm.get('faction_distribution') or []
    if not rfac:
        issues.append('1W 世界沙盘缺少全书势力分布与阵营制衡（faction_distribution）。')
    for f in rfac:
        fn = _txt(f.get('faction_name'), 50)
        if _is_placeholder_entity_name(fn):
            issues.append(f'1W 势力名「{fn}」为占位空名，请起具体真实势力名。')
            break

    rcast = norm.get('core_cast_roster') or []
    if require_cast:
        min_cast = 3 if multi_volume else 2
        if not rcast:
            issues.append('1W 缺少全书核心人物与反派梯队实名锚定表（core_cast_roster）：没有实名主角、核心盟友与各卷大反派，无法设计有血有肉的全书大事件。')
        elif len(rcast) < min_cast:
            issues.append(f'1W 核心人物锚定表过薄（仅 {len(rcast)} 人，至少需 {min_cast} 位实名核心人物覆盖主角、盟友/情感锚点与核心反派）。')
    for c in rcast:
        cn = _txt(c.get('name'), 40)
        if _is_placeholder_entity_name(cn):
            issues.append(f'1W 核心人物名「{cn}」为占位空名，请起顺口真实的姓名。')
            break

    for fk, lbl in (
        ('social_system_and_hierarchy', '社会体系与阶级划分'),
        ('scarce_resources_map', '全书核心稀缺资源分布'),
        ('world_status_quo_and_crisis', '世界现状与历史危机暗流'),
    ):
        if not _txt(norm.get(fk)):
            issues.append(f'1W 世界沙盘缺少{lbl}（{fk}）。')
    return issues


def check_book_major_events_chain(
    events: Any,
    *,
    atlas: Any = None,
    min_count: int = 2,
) -> list[str]:
    """Deterministic gate for backward-engineered full-book major-event chain (`book_major_events`)."""
    norm = normalize_book_major_events(events)
    if not norm:
        return ['缺少全书多节点大事件链（book_major_events），不能只有孤零零一个终局大事件，请基于 1W 世界沙盘与核心人物从终局往回倒推全书核心大事件链。']
    issues: list[str] = []
    if len(norm) < min_count:
        issues.append(f'全书大事件链数量过少（仅 {len(norm)} 个，多卷长篇至少需 {min_count} 个全书级大事件阶梯）。')

    atlas_tokens: set[str] = set()
    cast_tokens: set[str] = set()
    if norm_atlas := normalize_world_macro_atlas(atlas):
        for r in norm_atlas.get('world_map_tiers', ()):
            if nm := _txt(r.get('region_name'), 40):
                if len(nm) >= 2 and nm != '全书疆域概览':
                    atlas_tokens.add(nm)
        for f in norm_atlas.get('faction_distribution', ()):
            if nm := _txt(f.get('faction_name'), 40):
                if len(nm) >= 2 and nm != '全书势力总览':
                    atlas_tokens.add(nm)
        for c in norm_atlas.get('core_cast_roster', ()):
            if nm := _txt(c.get('name'), 40):
                if len(nm) >= 2 and not _is_placeholder_entity_name(nm):
                    cast_tokens.add(nm)

    prev_arch = ''
    prev_lbl = ''
    grounded_hits = 0
    cast_hits = 0
    for idx, ev in enumerate(norm, 1):
        lbl = f"全书大事件{idx}「{ev.get('event_title') or idx}」"
        issues.extend(check_major_event_blueprint(ev, scope_label=lbl, require_chips=True))
        if not _txt(ev.get('world_atlas_anchor')):
            issues.append(f'{lbl}缺少世界沙盘锚点（world_atlas_anchor），须写明源自 1W 的哪块区域、势力、稀缺资源或阶级矛盾。')
        if not _txt(ev.get('feeds_into_finale_chip')):
            issues.append(f'{lbl}缺少终局倒推接口（feeds_into_finale_chip），须写明为下一大事件或 L0 终局递交哪笔具体筹码/强援/真相。')
        arch = normalize_event_archetype(ev.get('event_archetype'))
        if arch and prev_arch and arch == prev_arch:
            issues.append(f'{prev_lbl}与{lbl}连续撞型同为「{arch}」，请轮换大事件舞台形态。')
        prev_arch, prev_lbl = arch, lbl
        ev_blob = ' '.join(ev.values())
        if atlas_tokens and any(tok in ev_blob for tok in atlas_tokens):
            grounded_hits += 1
        if cast_tokens and any(tok in ev_blob for tok in cast_tokens):
            cast_hits += 1
    if atlas_tokens and grounded_hits == 0:
        issues.append('全书大事件链未锚定到 1W 世界沙盘中的任何真实区域或势力名，疑似脱离世界地图空想，请落到已建沙盘区域与势力上。')
    if cast_tokens and cast_hits == 0:
        issues.append('全书大事件链未出现 1W 核心人物锚定表中的任何实名人物，疑似脱离人物空想事件，请锚定 1W 实名核心人物与反派。')
    return issues


# ══════════════════════════════════════════════════════════════════════════════
# 2. STRUCTURED 7-SLOT MAJOR EVENT BLUEPRINT (L0 BOOK FINALE & L1 VOLUME MASTER)
# ══════════════════════════════════════════════════════════════════════════════

MAJOR_EVENT_SLOTS: tuple[tuple[str, str], ...] = (
    ('event_title', '大事件名称'),
    ('arena_location', '具体舞台地点'),
    ('participants_and_factions', '实名敌我角色与参战势力'),
    ('required_chips_and_foreshadows', '前文须攒齐的筹码与伏笔'),
    ('trigger_choice_and_turn', '外部逼迫、主动选择与反转代价'),
    ('protagonist_breakthrough_and_gain', '主角具体突破与三维收获'),
    ('irreversible_world_outcome', '不可逆格局新局与下卷/终局接口'),
)

MAJOR_EVENT_CORE_REQUIRED_KEYS: tuple[str, ...] = (
    'event_title',
    'arena_location',
    'participants_and_factions',
    'trigger_choice_and_turn',
    'protagonist_breakthrough_and_gain',
    'irreversible_world_outcome',
)

_HOLLOW_EVENT_CLICHES: tuple[str, ...] = (
    '突破最高境界打败幕后黑手',
    '一路逆袭成为绝世强者',
    '打败最终反派获得胜利',
    '击败幕后黑手走向巅峰',
    '核心冲突打破平静',
    '展开激烈交锋',
    '神秘强者',
    '某神秘势力',
    '某未知地点',
    '某处秘境',
    '某个大反派',
    '能力落地见效',
)

_EMPTY_LOCATION_PLACEHOLDERS: tuple[str, ...] = (
    '待定', '未定', '某地', '某处', '未知地点', '神秘之地', '随机地点', '暂无', '无',
)


def _txt(val: Any, limit: int = 0) -> str:
    if val is None or isinstance(val, bool):
        return ''
    if isinstance(val, str):
        s = val.strip()
    elif isinstance(val, (int, float)):
        s = str(val)
    elif isinstance(val, list):
        parts = [_txt(x, 180) for x in val[:8]]
        s = '；'.join(p for p in parts if p)
    elif isinstance(val, dict):
        parts = [f'{k}:{_txt(v, 160)}' for k, v in val.items() if _txt(v, 160)]
        s = '；'.join(parts)
    else:
        s = str(val).strip()
    return s[:limit] if limit and len(s) > limit else s


def detect_genre_track_for_taxonomy(payload: dict[str, Any] | None) -> str:
    """Resolve the active book's genre track from payload without leaking unrelated genres."""
    p = payload if isinstance(payload, dict) else {}
    ref = p.get('project_card_reference') if isinstance(p.get('project_card_reference'), dict) else {}
    card = ref.get('card') if isinstance(ref.get('card'), dict) else ref
    prefs = p.get('wizard_preferences') if isinstance(p.get('wizard_preferences'), dict) else {}
    tokens: list[str] = []
    for src in (card, prefs):
        if isinstance(cp := src.get('combo_profile'), dict):
            for k in ('label', 'channel', 'main_type'):
                if v := _txt(cp.get(k)):
                    tokens.append(v)
            for k in ('sub_types', 'tropes', 'trope_names'):
                if isinstance(cp.get(k), list):
                    tokens.extend(_txt(x) for x in cp[k])
        if isinstance(gs := src.get('genres'), list):
            for g in gs:
                if isinstance(g, dict):
                    tokens.append(_txt(g.get('id')))
                    tokens.append(_txt(g.get('name')))
                else:
                    tokens.append(_txt(g))
        if isinstance(gids := src.get('genre_ids'), list):
            tokens.extend(_txt(x) for x in gids)
    if pid := _txt((p.get('book_outline') or {}).get('paradigm_id') if isinstance(p.get('book_outline'), dict) else ''):
        tokens.append(pid)
    blob = ' '.join(tokens).lower()

    if any(k in blob for k in ('xuanyi', 'xingzhen', 'tuili', 'jingsong', '悬疑', '刑侦', '推理', '探案', '惊悚', '诡异', 'p5')):
        return 'mystery_crime'
    if any(k in blob for k in ('yanqing', 'guyan', 'xianyan', 'gongdou', 'zhaidou', '言情', '古言', '现言', '宫斗', '宅斗', '甜宠', '虐恋', 'p7', 'p8')):
        return 'romance_palace'
    if any(k in blob for k in ('lishi', 'junshi', 'quanmou', '历史', '军事', '权谋', '架空历史', '争霸')):
        return 'history_military'
    if any(k in blob for k in ('qingsong', 'zhongtian', 'jingying', 'meishi', 'richang', '轻喜', '种田', '经营', '美食', '日常', '治愈', 'p6')):
        return 'slice_build'
    if any(k in blob for k in ('dushi', 'shangzhan', 'zhichang', 'jianbao', '都市', '商战', '职场', '鉴宝', '高武', 'p3', 'p4')):
        # Pure urban / urban-gaowu prefers urban_modern; pure xuanhuan/xianxia prefers xuanhuan_xianxia
        if any(k in blob for k in ('xuanhuan', 'xianxia', 'qihuan', 'xiuxian', '玄幻', '仙侠', '修仙', '奇幻')):
            return 'xuanhuan_xianxia'
        return 'urban_modern'
    if any(k in blob for k in ('xuanhuan', 'xianxia', 'qihuan', 'xiuxian', 'wuxia', '玄幻', '仙侠', '修仙', '奇幻', '武侠', 'p1', 'p2')):
        return 'xuanhuan_xianxia'
    return 'urban_modern'


def normalize_subplot_category(raw_cat: Any, fallback_axis: Any = '') -> str:
    """Normalize a subplot category into the 6-category canonical whitelist when recognizable."""
    c = _txt(raw_cat, 40)
    if c in SUBPLOT_CATEGORY_SET:
        return c
    if c in _LEGACY_CATEGORY_ALIASES:
        return _LEGACY_CATEGORY_ALIASES[c]
    for canon in SUBPLOT_CATEGORIES:
        if canon in c:
            return canon
    fb = _txt(fallback_axis, 40)
    if fb in SUBPLOT_CATEGORY_SET:
        return fb
    if fb in _LEGACY_CATEGORY_ALIASES:
        return _LEGACY_CATEGORY_ALIASES[fb]
    return c


def normalize_event_archetype(raw: Any) -> str:
    """Normalize an event stage archetype into the 5 canonical categories when recognizable."""
    s = _txt(raw, 40)
    if not s:
        return ''
    if s in EVENT_ARCHETYPE_SET:
        return s
    if s in _EVENT_ARCHETYPE_ALIASES:
        return _EVENT_ARCHETYPE_ALIASES[s]
    for canon in EVENT_ARCHETYPES:
        if canon in s:
            return canon
    for alias, canon in _EVENT_ARCHETYPE_ALIASES.items():
        if alias in s:
            return canon
    return s


def normalize_conflict_type(raw: Any) -> str:
    """Extract canonical 板块43 dominant conflict type (43.1–43.8) when present, without forcing rigid labels."""
    s = _txt(raw, 40)
    if not s:
        return ''
    for canon in CONFLICT_TYPE_NAMES:
        if canon in s:
            return canon
    return ''


def normalize_major_event_blueprint(raw: Any) -> dict[str, str] | str:
    """Losslessly normalize a structured 7-slot major event dict (plus optional event_archetype), or preserve a legacy string."""
    if isinstance(raw, str):
        return raw.strip()[:600]
    if not isinstance(raw, dict):
        return ''
    alias_map = {
        'event_title': ('event_title', 'title', 'name', 'event_name'),
        'event_archetype': ('event_archetype', 'archetype', 'stage_archetype', 'event_type'),
        'arena_location': ('arena_location', 'location', 'stage_location', 'arena', 'place'),
        'participants_and_factions': ('participants_and_factions', 'participants', 'cast_and_factions', 'key_cast', 'actors'),
        'required_chips_and_foreshadows': ('required_chips_and_foreshadows', 'required_chips', 'setup_chips', 'foreshadows', 'prerequisites'),
        'trigger_choice_and_turn': ('trigger_choice_and_turn', 'trigger_and_turn', 'clash_and_turn', 'process_and_cost', 'turning_point'),
        'protagonist_breakthrough_and_gain': ('protagonist_breakthrough_and_gain', 'protagonist_gain', 'breakthrough_and_gain', 'gain_and_shift', 'harvest'),
        'irreversible_world_outcome': ('irreversible_world_outcome', 'irreversible_outcome', 'world_outcome', 'outcome', 'consequence', 'ending_result'),
    }
    out: dict[str, str] = {}
    for canon, aliases in alias_map.items():
        for ak in aliases:
            if val := _txt(raw.get(ak), 360):
                out[canon] = normalize_event_archetype(val) if canon == 'event_archetype' else val
                break
    return out


def format_major_event_blueprint_prose(
    ev: Any,
    *,
    label: str = '本卷总大事件(L1)',
    compact: bool = False,
) -> str:
    """Format a structured 7-slot major event dict (or legacy string) into clean readable prose."""
    norm = normalize_major_event_blueprint(ev)
    if not norm:
        return ''
    if isinstance(norm, str):
        cap = 110 if compact else 320
        return f'{label}:{norm[:cap]}'
    title = norm.get('event_title') or '核心大事件'
    arch = norm.get('event_archetype')
    arch_tag = f'（{arch}）' if arch else ''
    if compact:
        bits = [x for x in (
            f"地点:{norm['arena_location'][:40]}" if norm.get('arena_location') else '',
            f"关键方:{norm['participants_and_factions'][:55]}" if norm.get('participants_and_factions') else '',
            f"结果:{norm['irreversible_world_outcome'][:65]}" if norm.get('irreversible_world_outcome') else '',
        ) if x]
        return f"{label}:【{title}】{arch_tag}" + ('｜'.join(bits) if bits else '')
    bits = [
        f'{slbl}:{norm[sk][:220]}'
        for sk, slbl in MAJOR_EVENT_SLOTS[1:]
        if norm.get(sk)
    ]
    return f"{label}:【{title}】{arch_tag}" + ('｜'.join(bits) if bits else '')


def normalize_macro_landmarks_and_bosses(raw: Any) -> dict[str, list[dict[str, str]]]:
    """Normalize far-horizon landmarks & antagonist ladder so late-volume / finale events stay grounded without early spoilers."""
    if not raw:
        return {}
    landmarks: list[dict[str, str]] = []
    bosses: list[dict[str, str]] = []

    def _norm_row(item: Any, default_kind: str) -> dict[str, str] | None:
        if isinstance(item, str) and item.strip():
            return {'name': item.strip()[:80], 'appear_stage': '后卷待定'}
        if not isinstance(item, dict):
            return None
        nm = _txt(item.get('name') or item.get('title') or item.get('location') or item.get('boss_name'), 80)
        if not nm:
            return None
        row: dict[str, str] = {'name': nm}
        for fk, aliases in (
            ('appear_stage', ('appear_stage', 'volume_span', 'stage', 'volume')),
            ('tier_or_rule', ('tier_or_rule', 'rule', 'faction', 'tier', 'role', 'motive')),
            ('bound_major_event', ('bound_major_event', 'major_event', 'bound_event', 'role_in_finale')),
        ):
            for ak in aliases:
                if val := _txt(item.get(ak), 200):
                    row[fk] = val
                    break
        if 'appear_stage' not in row:
            row['appear_stage'] = '第2卷及以后' if default_kind == 'boss' else '跨卷舞台'
        return row

    if isinstance(raw, dict):
        for x in (raw.get('landmarks') or raw.get('arenas') or raw.get('key_locations') or ())[:12]:
            if r := _norm_row(x, 'landmark'):
                landmarks.append(r)
        for x in (raw.get('boss_ladder') or raw.get('antagonist_ladder') or raw.get('key_antagonists') or raw.get('bosses') or ())[:12]:
            if r := _norm_row(x, 'boss'):
                bosses.append(r)
    elif isinstance(raw, list):
        for x in raw[:16]:
            if isinstance(x, dict) and str(x.get('kind') or '').lower() in ('landmark', 'location', 'arena', '地点'):
                if r := _norm_row(x, 'landmark'):
                    landmarks.append(r)
            else:
                if r := _norm_row(x, 'boss'):
                    bosses.append(r)

    res: dict[str, list[dict[str, str]]] = {}
    if landmarks:
        res['landmarks'] = landmarks
    if bosses:
        res['boss_ladder'] = bosses
    return res


def format_macro_landmarks_and_bosses_prose(raw: Any, *, volume_index: int | None = None) -> list[str]:
    """Render far-horizon arenas & antagonist ladder cleanly (with anti-spoiler stage boundary when targeting Vol N)."""
    norm = normalize_macro_landmarks_and_bosses(raw)
    if not norm:
        return []
    lines: list[str] = []
    if norm.get('landmarks'):
        hdr = (
            f'- 全书大事件舞台地标名录（仅归属第{volume_index}卷者本卷直接落地，后卷地标仅作远景坐标严禁提前抢演）：'
            if volume_index else
            '- 全书大事件核心舞台地标名录（提前锚定各卷与终局决战地点，避免后卷写空壳）：'
        )
        lines.append(hdr)
        for lm in norm['landmarks'][:10]:
            bits = [x for x in (
                f"登场:{lm['appear_stage']}" if lm.get('appear_stage') else '',
                f"规矩/层级:{lm['tier_or_rule']}" if lm.get('tier_or_rule') else '',
                f"绑定大事件:{lm['bound_major_event']}" if lm.get('bound_major_event') else '',
            ) if x]
            lines.append(f"  · 【地标·{lm['name']}】" + '｜'.join(bits))
    if norm.get('boss_ladder'):
        hdr = (
            f'- 全书反派与核心对手梯队名录（未到第{volume_index}卷出场者严禁提前正面露面泄底）：'
            if volume_index else
            '- 全书关键反派与终极对手梯队名录（提前挂册、按卷解锁）：'
        )
        lines.append(hdr)
        for bs in norm['boss_ladder'][:10]:
            bits = [x for x in (
                f"出场:{bs['appear_stage']}" if bs.get('appear_stage') else '',
                f"定位/动机:{bs['tier_or_rule']}" if bs.get('tier_or_rule') else '',
                f"绑定大事件:{bs['bound_major_event']}" if bs.get('bound_major_event') else '',
            ) if x]
            lines.append(f"  · 【对手·{bs['name']}】" + '｜'.join(bits))
    return lines


# ══════════════════════════════════════════════════════════════════════════════
# 3. RESTORED CORE CRAFT SPEC (RECOVERING TRUNCATED 板块154 / 20.2 / 42.5 / 44.8 / 44.9)
# ══════════════════════════════════════════════════════════════════════════════

def render_major_event_and_subplot_craft_block(
    payload: dict[str, Any] | None,
    *,
    stage: str = '1b',
) -> str:
    """Render genre-adaptive 5 event stage archetypes + 6-category subplot whitelist + 7-slot concrete major-event rules +
    restored original core design directives (板块154 / 20.2 / 42.5 / 44.8 / 44.9)."""
    st = str(stage or '1b').strip().lower()
    track = detect_genre_track_for_taxonomy(payload)
    ex_map = _TRACK_SUBPLOT_EXAMPLES.get(track, _TRACK_SUBPLOT_EXAMPLES['urban_modern'])
    arch_map = _TRACK_ARCHETYPE_EXAMPLES.get(track, _TRACK_ARCHETYPE_EXAMPLES['urban_modern'])

    lines = [
        '## 大事件七槽蓝图、五大舞台形态轮换与六大支线分类白名单（防空壳、防撞型、防乱编硬规）',
        '- **【真正的大事件（L0 全书终局 / L1 每卷总大事件）7 槽必填标准】**：严禁写“主角突破打败反派”式空话！每个 L0/L1 大事件必须按 7 项具体写实：① `event_title` 大事件名；② `arena_location` 实名具体舞台地点；③ `participants_and_factions` 实名敌我关键角色与参战势力；④ `required_chips_and_foreshadows` 必须由前文主支线提前攒齐的筹码/伏笔（严禁终局空降）；⑤ `trigger_choice_and_turn` 外部自动运转逼迫（迫不得已）+ 主角主动抉择 + 中段硬反转与真实代价；⑥ `protagonist_breakthrough_and_gain` 主角当场具体突破与三维收获（实力/资源/身份）；⑦ `irreversible_world_outcome` 第一波当场结果与第二波格局余波（不可逆新局及下卷入口/终局新秩序）。',
        '- **【五大事件舞台形态与防撞轮换（`event_archetype`，相邻两卷 L1 或相邻两段 L2 严禁连续撞同一种舞台形态）】**：',
    ]
    for idx, arch in enumerate(EVENT_ARCHETYPES, 1):
        lines.append(f'  {idx}. `{arch}`：{arch_map[arch]}')
    lines.extend([
        '- **【原版核心结构硬规（补全板块154 / 20.2 / 42.5 / 44.8 / 44.9）】**：主线须贯穿全书≥70%且与核心悬念绑定；外部世界大变局在主角不在场时照常推进（20.2）；大事件高潮须叠合“胜负生路破局 + 人物情感/关系质变 + 更大世界格局揭开”三层释放（44.8），且必带第一波结果与第二波格局余波（42.5/44.9），绝不打完归零。',
        '- **【六大支线分类白名单（严禁随意乱造杂线，每条 `sub_arcs` 必须填 `subplot_category` + `origin_type`）】**：',
    ])
    for idx, cat in enumerate(SUBPLOT_CATEGORIES, 1):
        lines.append(f'  {idx}. `{cat}`：{ex_map[cat]}')
    if st in ('1b', '2d'):
        lines.append(
            '- **【防乱编配额与挂靠铁律】**：全书支线母库控制在 3–6 条（总篇幅不压过主线 1/3），每条必须标注 `subplot_category`（上述 6 选 1）+ `origin_type`（`大事件衍生` 或 `途中人物生发`），严禁与 L2 阶段主关口抄重，且必须写实 `mainline_handoff`（对本卷 L1 或全书 L0 终局大事件交回哪笔具体筹码/强援/反转）；各卷 `volume_master_event` 请标注 `event_archetype` 且相邻两卷错开轮换。'
        )
    elif st == '3a':
        lines.append(
            '- **【本卷 L2 阶段防撞与 L3 支线防乱编铁律】**：`volume_stages` 每段请标注 `event_archetype`（上述 5 选 1）且相邻两段严禁连撞同形态；本卷 L3 支线控制在 2–4 条（先承接大纲本卷支线母体，再按需由真实 2B 人物私事或世界条件自主生长 1–2 条），须落入上述 6 类白名单、标注 `origin_type`、绑定 2A/2B（或 `volume_l2_cast`）真实人物与地点、严禁与 `volume_stages` 抄重，并写清闭合信号（核心问题解决 / 筹码交回主线 / 关系稳定改变）。'
        )
    return '\n'.join(lines)


def render_conflict_rotation_and_pacing_block(
    payload: dict[str, Any] | None = None,
    *,
    stage: str = '3u',
) -> str:
    """Restore truncated original 板块43 (8 conflict types + 43.10 anti-repeat) & 板块61/155 (4 chapter rhythm types)
    for 3U / 3B / 3C without rigidly classifying individual micro-events."""
    st = str(stage or '3u').strip().lower()
    lines = [
        '## 主导冲突轮换清单与章型呼吸规则（补全原版板块43 / 板块61 / 155.1，防连章同质但不写死单章细碎剧情）',
        '- **【板块43 八类主导冲突（`43.1–43.8`）】**：',
    ]
    for idx, (cname, cdesc) in enumerate(CONFLICT_TYPES_43, 1):
        lines.append(f'  {idx}. `{cname}`：{cdesc}')
    if st == '3u':
        lines.append(
            '- **【3U 单元遭遇轮换铁律（`43.10`）】**：请为本单元选定 1–2 种核心主导冲突填进 `dominant_conflict_type`，并刻意与上一个单元已演过的主导冲突错开（例如上单元打「资源争夺/截胡」，本单元立刻换挡「信息博弈/拍卖捡漏」或「信任危机/人情救护」），严禁连续两个单元都在半路撞同一种套路；单场细碎做法由真实人物与地点自然长出，**绝不给单个小事件硬套死分类**。'
        )
    else:
        lines.extend([
            '- **【章纲主导冲突轮换（`43.10`）】**：每章在 `dominant_conflict_type` 标注本章主导冲突（上述 8 选 1；纯缓冲/独修章可留空），**相邻两章严禁连续使用同一种主导冲突**（如第1章`资源争夺`→第2章换`信息博弈`或`时间压力`→第3章再切回或换新类型）；单个章内细碎事件按真实因果自然展开，**不强行设死小事件分类**。',
            '- **【四档章型呼吸（`61.1–61.4` + `155.1`）】**：`重章`（高强度推进与对抗）→ `中章`（稳步推进与局部摩擦）→ `轻章`（生活缓冲、消化收获与人物情感沉淀，含微型推进）→ `空章`（大高潮后静默蓄力）；连续 2 章重章后必接中章或轻章缓冲，严禁连续 3–4 章无呼吸高压硬拉。',
        ])
    return '\n'.join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# 4. DETERMINISTIC ANTI-HOLLOW-EVENT & ANTI-ROGUE-SUBPLOT GATES
# ══════════════════════════════════════════════════════════════════════════════

def collect_known_story_entities(
    world_cards: list[dict[str, Any]] | None = None,
    character_cards: list[dict[str, Any]] | None = None,
    macro_landmarks_and_bosses: Any = None,
    volume_l2_cast: list[dict[str, Any]] | None = None,
    world_macro_atlas: Any = None,
) -> set[str]:
    """Collect grounded character names, world titles, concrete locations, macro atlas regions/factions, and registered macro entities."""
    entities: set[str] = set()
    for c in (character_cards or ()):
        if isinstance(c, dict):
            for k in ('id', 'card_id', 'name', 'character_name'):
                if v := _txt(c.get(k), 40):
                    if len(v) >= 2:
                        entities.add(v)
    for c in (volume_l2_cast or ()):
        if isinstance(c, dict):
            for k in ('id', 'name'):
                if v := _txt(c.get(k), 40):
                    if len(v) >= 2:
                        entities.add(v)
    for w in (world_cards or ()):
        if isinstance(w, dict):
            if ttl := _txt(w.get('title'), 50):
                if len(ttl) >= 2:
                    entities.add(ttl)
            locs = _txt(w.get('locations'), 360)
            for tok in re.split(r'[、，,；;：:（）()/\s\n]+', locs):
                tok = tok.strip()
                if 2 <= len(tok) <= 16:
                    entities.add(tok)
    macro = normalize_macro_landmarks_and_bosses(macro_landmarks_and_bosses)
    for grp in ('landmarks', 'boss_ladder'):
        for row in macro.get(grp, ()):
            if nm := _txt(row.get('name'), 50):
                if len(nm) >= 2:
                    entities.add(nm)
    atlas = normalize_world_macro_atlas(world_macro_atlas)
    for r in atlas.get('world_map_tiers', ()):
        if nm := _txt(r.get('region_name'), 50):
            if len(nm) >= 2 and nm != '全书疆域概览':
                entities.add(nm)
    for f in atlas.get('faction_distribution', ()):
        if nm := _txt(f.get('faction_name'), 50):
            if len(nm) >= 2 and nm != '全书势力总览':
                entities.add(nm)
    for c in atlas.get('core_cast_roster', ()):
        if nm := _txt(c.get('name'), 40):
            if len(nm) >= 2 and not _is_placeholder_entity_name(nm):
                entities.add(nm)
    return entities


def check_major_event_blueprint(
    ev: Any,
    *,
    scope_label: str = '本卷总大事件(L1)',
    require_chips: bool = False,
) -> list[str]:
    """Check whether a major event (L0 finale or L1 volume master) is concrete rather than a hollow slogan."""
    issues: list[str] = []
    norm = normalize_major_event_blueprint(ev)
    if not norm:
        return [f'{scope_label}为空，请按七槽具象大事件格式补齐具体地点、敌我实名角色、筹码伏笔、反转代价、突破收获与不可逆结果。']

    if isinstance(norm, str):
        for cl in _HOLLOW_EVENT_CLICHES:
            if cl in norm:
                issues.append(f'{scope_label}含空壳套话「{cl}」，请改写成有具体地点、实名敌我、具体变化收获与不可逆结果的具象大事件。')
                break
        if len(norm) < 20:
            issues.append(f'{scope_label}过于简略（不足 20 字），缺少具体地点、实名角色、变化收获与不可逆结果。')
        return issues

    # Structured 7-slot dict check
    missing_labels: list[str] = []
    slot_label_map = dict(MAJOR_EVENT_SLOTS)
    req_keys = list(MAJOR_EVENT_CORE_REQUIRED_KEYS)
    if require_chips:
        req_keys.append('required_chips_and_foreshadows')
    for k in req_keys:
        if not _txt(norm.get(k)):
            missing_labels.append(f'{slot_label_map[k]}({k})')
    if missing_labels:
        issues.append(f"{scope_label}缺少关键具象槽位：{'、'.join(missing_labels)}。")

    loc = _txt(norm.get('arena_location'))
    if loc and (
        loc in _EMPTY_LOCATION_PLACEHOLDERS
        or any(len(p) >= 2 and p in loc for p in _EMPTY_LOCATION_PLACEHOLDERS)
    ):
        issues.append(f'{scope_label}的舞台地点（arena_location）为占位空词「{loc}」，请写明真实具象地点名。')

    blob = ' '.join(norm.values())
    for cl in _HOLLOW_EVENT_CLICHES:
        if cl in blob:
            issues.append(f'{scope_label}含空壳套话「{cl}」，请替换为真实地点、实名对手与具体筹码/结果。')
            break
    return issues


def _title_overlap_duplicate(sub_title: str, stage_titles: tuple[str, ...] | list[str]) -> str:
    st_clean = re.sub(r'[线篇段之的与和及·—\-_\s（）()【】\[\]]+', '', sub_title)
    if len(st_clean) < 3:
        return ''
    for tgt in stage_titles:
        t_clean = re.sub(r'[线篇段之的与和及·—\-_\s（）()【】\[\]]+', '', str(tgt or ''))
        if len(t_clean) < 3:
            continue
        if st_clean == t_clean or (len(st_clean) >= 4 and (st_clean in t_clean or t_clean in st_clean)):
            return str(tgt)
    return ''


def check_subplots_governance(
    sub_arcs: Any,
    *,
    stage_titles: list[str] | tuple[str, ...] = (),
    known_entities: set[str] | None = None,
    max_count: int = 6,
    require_whitelist: bool = True,
    require_origin_type: bool = True,
    require_handoff: bool = True,
    grounding_volume_index: int | None = None,
) -> list[str]:
    """Deterministic anti-rogue-subplot gate: whitelist category, origin_type, dedup vs L2, handoff, count cap, and entity grounding."""
    issues: list[str] = []
    if not isinstance(sub_arcs, list) or not sub_arcs:
        return issues

    if len(sub_arcs) > max_count:
        issues.append(f'支线数量过多（当前 {len(sub_arcs)} 条，建议上限 {max_count} 条），防止支线泛滥冲淡主线。')

    for idx, arc in enumerate(sub_arcs, 1):
        if not isinstance(arc, dict):
            continue
        ttl = _txt(arc.get('title') or arc.get('name'), 80) or f'支线{idx}'
        raw_cat = _txt(arc.get('subplot_category'), 40)
        norm_cat = normalize_subplot_category(raw_cat, arc.get('axis_type'))
        if raw_cat and norm_cat not in SUBPLOT_CATEGORY_SET:
            issues.append(
                f"支线「{ttl}」的分类「{raw_cat}」不在六大支线白名单内（须为：{'/'.join(SUBPLOT_CATEGORIES)}），请勿随意自造杂类。"
            )
        elif require_whitelist and norm_cat not in SUBPLOT_CATEGORY_SET:
            issues.append(
                f"支线「{ttl}」缺少白名单支线分类 subplot_category（须从：{'/'.join(SUBPLOT_CATEGORIES)} 选一）。"
            )

        orig = _txt(arc.get('origin_type'), 30)
        if orig and orig not in SUBPLOT_ORIGIN_TYPE_SET:
            issues.append(f"支线「{ttl}」的 origin_type「{orig}」非法，须为「大事件衍生」或「途中人物生发」。")
        elif require_origin_type and not orig:
            issues.append(f'支线「{ttl}」缺少来源类型 origin_type（须标注「大事件衍生」或「途中人物生发」）。')

        if dup := _title_overlap_duplicate(ttl, stage_titles):
            issues.append(f'支线「{ttl}」与 L2 阶段主路径「{dup}」高度重合，请删除主线抄重项，只保留带独立诉求的 L3 支线。')

        handoff = _txt(
            arc.get('mainline_handoff')
            or arc.get('main_line_return')
            or arc.get('closure_static_changes')
            or arc.get('volume_outcome')
        )
        if require_handoff and not handoff:
            issues.append(f'支线「{ttl}」缺少回流主线/反哺大事件接口（mainline_handoff / closure_static_changes），严禁写游离闲笔。')

        if known_entities:
            # For book-level sub_arcs, enforce grounding only on arcs belonging to grounding_volume_index (e.g. Vol 1)
            vspan = _txt(arc.get('volume_span'), 40)
            check_ground = True
            if grounding_volume_index is not None and vspan:
                nums = [int(x) for x in re.findall(r'\d+', vspan)]
                if nums and grounding_volume_index not in nums:
                    check_ground = False
            if check_ground:
                cast_blob = ' '.join(
                    _txt(arc.get(k), 220)
                    for k in ('title', 'root_and_cast', 'source_and_cast', 'trigger_and_person', 'concrete_steps')
                )
                if cast_blob and not any(ent in cast_blob for ent in known_entities):
                    issues.append(
                        f'支线「{ttl}」未挂靠任何已建 2A/2B 真实人物、地点或已登记阶段人物，疑似凭空乱编支线，请锚定已有实体。'
                    )
    return issues


def check_volume_event_archetype_rotation(volume_roadmap: Any) -> list[str]:
    """Catch back-to-back volumes repeating the exact same canonical L1 event_archetype."""
    if not isinstance(volume_roadmap, list) or len(volume_roadmap) < 2:
        return []
    issues: list[str] = []
    prev_vidx: Any = None
    prev_arch = ''
    for idx, row in enumerate(volume_roadmap, 1):
        if not isinstance(row, dict):
            continue
        vidx = row.get('volume_index') or idx
        vme = row.get('volume_master_event')
        raw_arch = row.get('event_archetype') or (vme.get('event_archetype') if isinstance(vme, dict) else '')
        arch = normalize_event_archetype(raw_arch)
        if raw_arch and arch not in EVENT_ARCHETYPE_SET:
            issues.append(
                f"第{vidx}卷大事件形态「{_txt(raw_arch, 30)}」不在五大舞台形态内（须从：{'/'.join(EVENT_ARCHETYPES)} 选一）。"
            )
            prev_vidx, prev_arch = vidx, ''
            continue
        if arch and prev_arch and arch == prev_arch:
            issues.append(
                f'第{prev_vidx}卷与第{vidx}卷的 L1 总大事件连续撞型同为「{arch}」，请轮换舞台形态防止多卷套路重复。'
            )
        prev_vidx, prev_arch = vidx, arch
    return issues


def check_stage_archetype_rotation(volume_stages: Any) -> list[str]:
    """Catch back-to-back L2 volume_stages repeating the exact same canonical event_archetype."""
    if not isinstance(volume_stages, list) or len(volume_stages) < 2:
        return []
    issues: list[str] = []
    prev_lbl = ''
    prev_arch = ''
    for idx, st in enumerate(volume_stages, 1):
        if not isinstance(st, dict):
            continue
        lbl = _txt(st.get('title'), 30) or f'阶段{idx}'
        raw_arch = st.get('event_archetype')
        arch = normalize_event_archetype(raw_arch)
        if raw_arch and arch not in EVENT_ARCHETYPE_SET:
            issues.append(
                f"阶段「{lbl}」的事件形态「{_txt(raw_arch, 30)}」不在五大舞台形态内（须从：{'/'.join(EVENT_ARCHETYPES)} 选一）。"
            )
            prev_lbl, prev_arch = lbl, ''
            continue
        if arch and prev_arch and arch == prev_arch:
            issues.append(
                f'相邻阶段「{prev_lbl}」与「{lbl}」连续撞型同为「{arch}」，请轮换舞台形态防止卷内连段同质。'
            )
        prev_lbl, prev_arch = lbl, arch
    return issues


def check_chapter_conflict_rotation(detailed_chapters: Any) -> list[str]:
    """Enforce original 43.10 rule: two consecutive chapters should not repeat the exact same dominant conflict type."""
    if not isinstance(detailed_chapters, list) or len(detailed_chapters) < 2:
        return []
    issues: list[str] = []
    prev_ch: Any = None
    prev_ct = ''
    for row in detailed_chapters:
        if not isinstance(row, dict):
            continue
        cidx = row.get('chapter_index', '?')
        raw_ct = row.get('dominant_conflict_type') or row.get('conflict_type')
        ct = normalize_conflict_type(raw_ct)
        if ct and prev_ct and ct == prev_ct:
            issues.append(
                f'第{prev_ch}章与第{cidx}章连续两章主导冲突同为「{ct}」（违反 43.10 冲突类型轮换），请错开相邻两章主导冲突。'
            )
        prev_ch, prev_ct = cidx, ct
    return issues


def check_sub2d_major_events_substance(
    data: dict[str, Any] | None,
    *,
    known_entities: set[str] | None = None,
) -> list[str]:
    """Full Step 2D quality audit on L0 finale, L1 volume_master_event, L1 archetype rotation, and L3 sub_arcs."""
    if not isinstance(data, dict):
        return ['2D 输出不是合法 JSON 对象']
    issues: list[str] = []
    if fme := data.get('finale_master_event'):
        issues.extend(check_major_event_blueprint(fme, scope_label='全书终局压轴大事件(L0)', require_chips=True))
    vr = data.get('volume_roadmap') if isinstance(data.get('volume_roadmap'), list) else []
    stage_titles: list[str] = []
    for idx, row in enumerate(vr, 1):
        if not isinstance(row, dict):
            continue
        vidx = row.get('volume_index') or idx
        if vme := row.get('volume_master_event'):
            issues.extend(check_major_event_blueprint(vme, scope_label=f'第{vidx}卷总大事件(L1)', require_chips=False))
        else:
            issues.append(f'第{vidx}卷缺少本卷总大事件 volume_master_event（L1 倒计时锚）。')
        chain = row.get('core_events_chain')
        if isinstance(chain, list):
            for ev in chain:
                if m := re.search(r'【([^】]{2,30})】', _txt(ev, 80)):
                    stage_titles.append(m.group(1))
    issues.extend(check_volume_event_archetype_rotation(vr))
    if isinstance(sa := data.get('sub_arcs'), list) and sa:
        issues.extend(
            check_subplots_governance(
                sa,
                stage_titles=stage_titles,
                known_entities=known_entities,
                max_count=6,
                require_whitelist=True,
                require_origin_type=True,
                require_handoff=True,
                grounding_volume_index=1,
            )
        )
    return issues


def check_sub3a_volume_substance(
    data: dict[str, Any] | None,
    *,
    known_entities: set[str] | None = None,
) -> list[str]:
    """Full Step 3A quality audit on volume-level L2 archetype/propulsion rotation and L3 sub_arcs vs L2 volume_stages."""
    if not isinstance(data, dict):
        return ['3A 输出不是合法 JSON 对象']
    issues = check_stage_archetype_rotation(data.get('volume_stages'))
    issues.extend(check_stage_propulsion_rotation(data.get('volume_stages')))
    stage_titles = [
        _txt(st.get('title'), 60)
        for st in (data.get('volume_stages') or ())
        if isinstance(st, dict) and _txt(st.get('title'))
    ]
    ents = set(known_entities or ())
    for c in (data.get('volume_l2_cast') or ()):
        if isinstance(c, dict):
            if nm := _txt(c.get('name'), 40):
                ents.add(nm)
    issues.extend(
        check_subplots_governance(
            data.get('sub_arcs'),
            stage_titles=stage_titles,
            known_entities=ents or None,
            max_count=5,
            require_whitelist=True,
            require_origin_type=True,
            require_handoff=True,
        )
    )
    return issues


def normalize_propulsion_mode(raw: Any) -> str:
    """Normalize a propulsion trigger mode into one of the 7 canonical `PROPULSION_MODE_NAMES`."""
    s = _txt(raw, 80)
    if not s:
        return ''
    if s in PROPULSION_MODE_NAMES:
        return s
    for alias, canon in _PROPULSION_ALIASES.items():
        if alias in s:
            return canon
    for canon in PROPULSION_MODE_NAMES:
        if canon in s:
            return canon
    if any(k in s for k in ('追杀', '逼迫', '逼逃', '断供', '压迫', '期限')):
        return '不可抗外力逼迫'
    if any(k in s for k in ('NPC', 'npc', '掌柜', '线人', '黑市', '委托', '悬赏')):
        return '功能NPC按身份递线'
    if any(k in s for k in ('配角', '关键角色', '引荐', '求助', '私事')):
        return '关键角色带私事入局'
    if any(k in s for k in ('意外', '偶发', '撞破', '撞见', '捡漏')):
        return '意外偶发与错位撞破'
    if any(k in s for k in ('自动运转', '暗线', '时钟', '拍卖会', '秘境开启')):
        return '世界自动运转与暗线撞入'
    if any(k in s for k in ('余波', '旧账', '伏笔', '反噬')):
        return '旧账余波与伏笔兑现'
    if any(k in s for k in ('自主', '主动', '已知', '缺钱', '谋划', '探索')):
        return '主角已知与自主谋划'
    return ''


def normalize_map_unlock_trigger(raw: Any) -> dict[str, str] | str:
    """Losslessly normalize a two-tier `map_unlock_trigger` (in-volume sub-region OR cross-volume macro map)."""
    if isinstance(raw, str):
        return _txt(raw, 420)
    if not isinstance(raw, dict) or not raw:
        return ''
    out: dict[str, str] = {}
    for fk, aliases, cap in (
        ('target_region_or_area', ('target_region_or_area', 'target_region', 'target_area', 'new_region', 'destination'), 120),
        ('unlock_scope', ('unlock_scope', 'scope', 'tier'), 40),
        ('propulsion_mode', ('propulsion_mode', 'trigger_mode', 'trigger_type'), 80),
        ('entry_threshold_and_chip', ('entry_threshold_and_chip', 'entry_chip', 'unlock_condition', 'trigger_event', 'route_and_cost'), 280),
        ('soft_reset_and_kept_assets', ('soft_reset_and_kept_assets', 'soft_reset', 'asset_inheritance', 'new_map_pressure'), 280),
    ):
        for ak in aliases:
            if val := _txt(raw.get(ak), cap):
                out[fk] = normalize_propulsion_mode(val) or val if fk == 'propulsion_mode' else val
                break
    return out


def format_map_unlock_trigger_prose(trigger: Any) -> str:
    """Format a normalized `map_unlock_trigger` dict/string into readable one-line Chinese prose."""
    norm = normalize_map_unlock_trigger(trigger)
    if not norm:
        return ''
    if isinstance(norm, str):
        return norm
    bits = [x for x in (
        f"解锁目标:{norm['target_region_or_area']}" if norm.get('target_region_or_area') else '',
        f"层级:{norm['unlock_scope']}" if norm.get('unlock_scope') else '',
        f"触发方式:{norm['propulsion_mode']}" if norm.get('propulsion_mode') else '',
        f"入场门槛与筹码:{norm['entry_threshold_and_chip']}" if norm.get('entry_threshold_and_chip') else '',
        f"新图软重置与资产继承:{norm['soft_reset_and_kept_assets']}" if norm.get('soft_reset_and_kept_assets') else '',
    ) if x]
    return '｜'.join(bits)


def check_stage_propulsion_rotation(volume_stages: Any) -> list[str]:
    """Prevent two consecutive L2 volume_stages from relying on the exact same propulsion trigger mode."""
    if not isinstance(volume_stages, list) or len(volume_stages) < 2:
        return []
    issues: list[str] = []
    prev_title = ''
    prev_mode = ''
    for idx, st in enumerate(volume_stages, 1):
        if not isinstance(st, dict):
            continue
        ttl = _txt(st.get('title'), 40) or f'阶段{idx}'
        mode = normalize_propulsion_mode(st.get('propulsion_mode') or st.get('trigger_mode'))
        if mode and prev_mode and mode == prev_mode:
            issues.append(
                f'卷内相邻阶段「{prev_title}」与「{ttl}」连续撞同一种推进触发方式「{mode}」，请错开轮换七大推进方式（如主角自主谋划 / 功能NPC递线 / 关键角色入局 / 外力逼迫 / 意外偶发 / 暗线撞入 / 旧账余波）。'
            )
        prev_title, prev_mode = ttl, mode
    return issues


def check_chapter_propulsion_rotation(detailed_chapters: Any) -> list[str]:
    """Enforce original 122.4 rule: never run 3 consecutive chapters with the exact same propulsion trigger mode."""
    if not isinstance(detailed_chapters, list) or len(detailed_chapters) < 3:
        return []
    issues: list[str] = []
    run_mode = ''
    run_chs: list[Any] = []
    for row in detailed_chapters:
        if not isinstance(row, dict):
            continue
        cidx = row.get('chapter_index', '?')
        mode = normalize_propulsion_mode(row.get('propulsion_mode') or row.get('trigger_mode'))
        if mode and mode == run_mode:
            run_chs.append(cidx)
        elif mode:
            run_mode = mode
            run_chs = [cidx]
        else:
            run_mode = ''
            run_chs = []
        if len(run_chs) == 3:
            issues.append(
                f'第{run_chs[0]}–{run_chs[-1]}章连续 3 章同用一种推进触发方式「{run_mode}」（违反 122.4 推进类型分布规则），请切换为其他推进入口。'
            )
            break
    return issues


def render_propulsion_and_map_unlock_block(
    payload: dict[str, Any] | None = None,
    *,
    stage: str = '3a',
) -> str:
    """Render concise propulsion-trigger menu (7 modes), two-tier map-unlock gates & dual-exit subplot rules."""
    st = (stage or '3a').strip().lower()
    lines: list[str] = ['## ★ 剧情推进触发方式（七类轮换）、两级新地图解锁口与途中支线双出口']
    lines.append('- **七大推进触发方式（`propulsion_mode` 7 选 1，全靠世界沙盘与人物真实身份驱动，主角绝非一帆风顺）**：')
    for idx, (mname, mdesc) in enumerate(PROPULSION_MODES, 1):
        lines.append(f'  {idx}. 【{mname}】{mdesc}')
    lines.append('- **信息源按需卡点与 NPC 身份红线（116.6 / 116.7 / 121.11）**：消息来源只在主角最需要做决策前或该反转时经由合理渠道（主动打探 / 交易换情报 / 环境物证痕迹 / 意外撞破）单独出现，不提前倒百科；功能 NPC 严守阶层认知边界（底层人物绝不掌握顶层机密），出于自身生计/利益开价或求助，绝不做站街发任务工具人。')
    if st == '3a':
        lines.append('- **轮换与配角驱动硬规（3A）**：相邻两段 `volume_stages` 严禁连续撞同一种 `propulsion_mode`；整卷至少 30%–40% 转折由配角私事或世界自动运转/反派暗线发起（42.7）。')
        lines.append('- **两级新地图解锁口（`map_unlock_trigger`，挂靠 1W/2A 动线，严禁无因果硬传送）**：')
        lines.append('  · 卷内子区域解锁：靠筹码缺口、配角/NPC 按身份引路、被追杀逼逃或定期世界事件撬开 `2A` 新地点/险境；')
        lines.append('  · 跨卷大地图解锁（卷末阶段必填）：由本卷 L1 总大事件不可逆结果 + 前文通行钥匙撬开下一卷 `1W` 大地图，写清进新图后的**阶层软重置压力 + 保留的核心看家资产**（直接交接给下卷 `2V` 解锁）。')
        lines.append('- **推进途中支线双出口（`exit_mode`）**：每条支线可按剧情需要选择 **「当段收口换筹码」**（当场落袋钱/资源/盟友/通行令反哺主线），或 **「途中留痕埋伏笔」**（推进主线/换图途中只留物理载体或人情梁子，登记回收窗口到后段或新地图再引爆）。')
    elif st == '3u':
        lines.append('- **单元做局推进轮换（3U）**：本单元明确选定 1 种主 `propulsion_mode` 并与上一单元错开；写清触发消息源/NPC 凭什么真实身份与利益在此刻出现（`info_source_and_entry`）；若本单元撬开卷内新子区域，补填 `map_unlock_trigger`；途中遇支线可当单元收口换筹码，也可只留载体/人情伏笔留给后单元或新地图引爆。')
    else:
        lines.append('- **逐章推进防单调（3B / 3C，122.4）**：严禁连续 3 章只靠同一种 `propulsion_mode` 推动（如连着 3 章全是主角单打独斗或全是路人送情报）；允许主角在推进主线与换图途中顺手做完一条支线拿实利，或只埋下物理/人情伏笔留给后章回收。')
    return '\n'.join(lines)


_CN_DIGIT_MAP: dict[str, int] = {
    '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5,
    '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
}


def _parse_cn_or_int_num(tok: str) -> int | None:
    s = (tok or '').strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s in _CN_DIGIT_MAP:
        return _CN_DIGIT_MAP[s]
    if len(s) == 2 and s[0] == '十' and s[1] in _CN_DIGIT_MAP:
        return 10 + _CN_DIGIT_MAP[s[1]]
    if len(s) == 2 and s[1] == '十' and s[0] in _CN_DIGIT_MAP:
        return _CN_DIGIT_MAP[s[0]] * 10
    if len(s) == 3 and s[1] == '十' and s[0] in _CN_DIGIT_MAP and s[2] in _CN_DIGIT_MAP:
        return _CN_DIGIT_MAP[s[0]] * 10 + _CN_DIGIT_MAP[s[2]]
    return None


def _parse_stage_volume_bounds(
    appear_stage: Any,
    *,
    total_volumes: int | None = None,
) -> tuple[int | None, int | None, bool]:
    """Parse `appear_stage` into `(min_vol, max_vol, is_open_ended)`.

    Examples:
      - `第1卷` -> (1, 1, False)
      - `第2卷` / `卷二` -> (2, 2, False)
      - `第2-3卷` / `第2至4卷` -> (2, 3, False) / (2, 4, False)
      - `第1卷起` / `全书` / `贯穿全书` -> (1, None, True)
      - `第2卷起` -> (2, None, True)
      - `终卷` / `终局` / `最终卷` -> (total_volumes, total_volumes, False) when total_volumes>=2 else (99, 99, False)
    """
    txt = _txt(appear_stage, 120)
    if not txt:
        return None, None, False
    if any(tok in txt for tok in ('全书', '贯穿全书', '全程', '各卷')):
        return 1, None, True
    # Explicit range: 第2-3卷 / 第2～4卷 / 第2至3卷 / 卷2-3
    m_rng = re.search(
        r'(?:第|卷|Vol\.?\s*)([0-9一二两三四五六七八九十]{1,3})\s*[-~～至到—]\s*(?:第|卷|Vol\.?\s*)?([0-9一二两三四五六七八九十]{1,3})\s*卷?',
        txt,
        re.IGNORECASE,
    )
    if m_rng:
        lo = _parse_cn_or_int_num(m_rng.group(1))
        hi = _parse_cn_or_int_num(m_rng.group(2))
        if lo is not None and hi is not None:
            return min(lo, hi), max(lo, hi), False
    # Single or multiple explicit volume numbers: 第2卷起 / 第2卷、第4卷 / 卷三
    nums: list[int] = []
    for m in re.finditer(r'(?:第\s*([0-9一二两三四五六七八九十]{1,3})\s*卷|卷\s*([0-9一二两三四五六七八九十]{1,3})|Vol\.?\s*(\d+))', txt, re.IGNORECASE):
        raw_n = m.group(1) or m.group(2) or m.group(3)
        val = _parse_cn_or_int_num(raw_n)
        if val is not None:
            nums.append(val)
    if nums:
        open_ended = any(tok in txt for tok in ('起', '以后', '之后', '贯穿', '延续', '直至终局'))
        lo = min(nums)
        if open_ended:
            return lo, None, True
        return lo, max(nums), False
    if any(tok in txt for tok in ('终卷', '最终卷', '终局', '大结局', '末卷')):
        tv = total_volumes if (isinstance(total_volumes, int) and total_volumes >= 2) else 99
        return tv, tv, False
    if any(tok in txt for tok in ('首卷', '开篇', '开局')):
        return 1, 1, False
    return None, None, False


def stage_matches_volume(
    appear_stage: Any,
    volume_index: int,
    *,
    total_volumes: int | None = None,
) -> bool:
    """Return True when an atlas entry's `appear_stage` activates on `volume_index`."""
    lo, hi, open_ended = _parse_stage_volume_bounds(appear_stage, total_volumes=total_volumes)
    if lo is None:
        return False
    v = int(volume_index)
    if open_ended:
        return v >= lo
    assert hi is not None
    return lo <= v <= hi


def stage_is_strictly_future(
    appear_stage: Any,
    volume_index: int,
    *,
    total_volumes: int | None = None,
) -> bool:
    """Return True when an atlas entry is reserved strictly for a LATER volume (> volume_index)."""
    lo, _, _ = _parse_stage_volume_bounds(appear_stage, total_volumes=total_volumes)
    if lo is None:
        return False
    return lo > int(volume_index)


def extract_volume_unlock_targets(
    world_macro_atlas: Any,
    volume_index: int,
    existing_world_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    existing_char_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    *,
    total_volumes: int | None = None,
) -> dict[str, Any]:
    """Deterministically compute what Step 1W regions, factions, and core cast unlock on `volume_index`.

    Used by Step 2V (`run_volume_unlock_cards`) when entering Volume 2+ so dormant 1W strategic
    anchors automatically graduate into full playable character & tactical world cards on demand,
    while strictly future-volume bosses/regions remain locked against premature spoilers.
    """
    atlas = normalize_world_macro_atlas(world_macro_atlas)
    vidx = max(1, int(volume_index))
    existing_char_names: set[str] = set()
    for c in (existing_char_cards or ()):
        if not isinstance(c, dict):
            continue
        body = c.get('body') if isinstance(c.get('body'), dict) else c
        if nm := _txt(body.get('name'), 60):
            existing_char_names.add(nm)

    existing_world_blob_parts: list[str] = []
    for w in (existing_world_cards or ()):
        if not isinstance(w, dict):
            continue
        body = w.get('body') if isinstance(w.get('body'), dict) else w
        for k in ('title', 'locations', 'factions_and_hierarchy'):
            if val := _txt(body.get(k), 400):
                existing_world_blob_parts.append(val)
    existing_world_blob = '\n'.join(existing_world_blob_parts)

    unlock_regions: list[dict[str, str]] = []
    already_expanded_regions: list[dict[str, str]] = []
    future_locked_regions: list[dict[str, str]] = []
    unlock_region_names: set[str] = set()

    for r in (atlas.get('world_map_tiers') or ()):
        if not isinstance(r, dict):
            continue
        rname = _txt(r.get('region_name'), 80)
        if not rname:
            continue
        stage = r.get('appear_stage') or r.get('tier_level') or ''
        if stage_matches_volume(stage, vidx, total_volumes=total_volumes):
            if rname in existing_world_blob:
                already_expanded_regions.append(r)
            else:
                unlock_regions.append(r)
                unlock_region_names.add(rname)
        elif stage_is_strictly_future(stage, vidx, total_volumes=total_volumes):
            future_locked_regions.append(r)

    unlock_factions: list[dict[str, str]] = []
    for f in (atlas.get('faction_distribution') or ()):
        if not isinstance(f, dict):
            continue
        fname = _txt(f.get('faction_name'), 80)
        if not fname:
            continue
        freg = _txt(f.get('region'), 120)
        ftier = _txt(f.get('tier'), 120)
        in_new_region = any(rn and rn in freg for rn in unlock_region_names)
        if in_new_region or stage_matches_volume(ftier, vidx, total_volumes=total_volumes):
            if fname not in existing_world_blob:
                unlock_factions.append(f)

    unlock_cast: list[dict[str, str]] = []
    already_active_cast: list[dict[str, str]] = []
    future_locked_cast: list[dict[str, str]] = []
    for c in (atlas.get('core_cast_roster') or ()):
        if not isinstance(c, dict):
            continue
        cname = _txt(c.get('name'), 60)
        if not cname:
            continue
        stage = c.get('appear_stage') or ''
        if stage_matches_volume(stage, vidx, total_volumes=total_volumes):
            if cname in existing_char_names:
                already_active_cast.append(c)
            else:
                unlock_cast.append(c)
        elif stage_is_strictly_future(stage, vidx, total_volumes=total_volumes):
            future_locked_cast.append(c)

    return {
        'volume_index': vidx,
        'unlock_regions': unlock_regions,
        'already_expanded_regions': already_expanded_regions,
        'future_locked_regions': future_locked_regions,
        'unlock_factions': unlock_factions,
        'unlock_cast': unlock_cast,
        'already_active_cast': already_active_cast,
        'future_locked_cast': future_locked_cast,
    }
