"""Genre-isolated special-nature region catalog & granularity judgment KB.

Teaches the model:
  1. How to decide whether a special-nature space (lake, forest, mountain range,
     sea, secret realm, dungeon/instance, ruins, forbidden zone, resource area,
     non-human territory, hazardous survival zone, enclosed manor, industrial park,
     orbital belt, etc.) deserves to be an independent tiered region (with its own
     internal sub-zones) vs. a single concrete `地点` inside a parent region.
  2. Which special-nature zone categories actually fit the author's selected genre
     family — with strict isolation so unrelated genre zone types NEVER leak!
"""
from __future__ import annotations

from typing import Any

from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP

# Universal granularity & necessity rules (100% domain-neutral — zero cross-genre leak)
ZONE_GRANULARITY_RULES: tuple[tuple[str, str], ...] = (
    (
        '独立层级区域 vs 区域内地点判别',
        '判断一处特殊性质空间应升格为独立层级区域还是列作某区域下的“地点”，看四点：① 内部是否自然分出多个差异化区块或风险/功能层次（如外围/中层/深处、上层/下层、前区/后区）——可再分则设为独立层级区域，单一小场则列为地点；② 是否脱离所在行政区控制、具备独立掌控方或独立通行/生存规则；③ 是否横跨多个行政大区（跨区者挂在共同上级下或列为全局边界/通道）；④ 是否直接服务本书的资源获取、成长磨砺、势力争夺、信息隔绝或核心卖点，绝不为凑奇观硬造无用地形。',
    ),
    (
        '性质与独立性简注方式',
        '特殊性质区域仍在统一层级标签下呈现（如三级区域/四级区域/地点），在名称后的同一对括号内用极简短词标明性质、独立状态或掌控关系（例如：资源产区、无主险地、封闭区、多方共管、独立掌控、周期开放等），方便下游直接读取。',
    ),
)

# Strictly genre-family-isolated special zone catalogs.
# Each entry activates ONLY when its matching atomic types are actually selected!
SPECIAL_ZONE_CATALOG: dict[str, dict[str, Any]] = {
    'xianxia_xuanhuan': {
        'label': '幻想修真类特殊性质区域',
        'match_any': ('AT_XUANHUAN', 'AT_XIANXIA', 'AT_DONGFANG_XH', 'AT_GUDIAN_XX'),
        'zones': (
            '自然险地与地貌大区（山脉、大泽/湖泊、荒漠、绝海、原始密林——体量庞大且分外围/深处者设为独立区域）',
            '资源产区（灵脉/矿脉、灵药谷、异材产地——多归大宗/强族实控或沦为多方争夺的争议区）',
            '秘境、古修遗府、古战场与独立小界（按开启周期、进入修为上限或空间通道单列）',
            '宗门/古族独立领地与护山禁地（地理位于某州域内，但独立掌控不受凡俗官府管辖）',
            '共管灰色区与禁区（多宗合管坊市、封印镇压带、境界压制死地——无主或严密封锁）',
        ),
    },
    'qihuan_yishi': {
        'label': '奇幻异世类特殊性质区域',
        'match_any': ('AT_QIHUAN', 'AT_YISHI'),
        'zones': (
            '特殊族群生态领地（密林、深海、地下城窟、雪原、火山岩域——按种族生理宜居边界单列独立区域）',
            '魔力异常与畸变荒原（高危魔力潮汐、污染禁区、魔兽迁徙走廊——多属无主高危区）',
            '地下城、古代遗迹与位面裂口（具备多层内部探索结构的设为独立区域，单入口小型遗迹列为地点）',
            '飞地与跨族共管区（法师高塔/神殿独立治权地、跨族自由港、边境互市驿站）',
        ),
    },
    'gaowu_moshi': {
        'label': '高武/末世类特殊性质区域',
        'match_any': ('AT_GAOWU', 'AT_MOSHI'),
        'zones': (
            '城防与隔绝边界带（高墙防线、防务隔离区、断桥/隧道咽喉——由驻军或基地实控）',
            '分层高危荒野与废墟带（按由近及远危险度分为外围猎荒/搜刮区、深处旧城废墟与高危禁区）',
            '资源与物资命脉区（稀缺矿脉/异兽栖地、冷库、医院药库、油库、净水/供暖设施——常呈高回报高风险或争议状态）',
            '独立封锁禁区与前线战区（地窟/空间裂隙入口、极端气候/辐射带、海渊或边防战区——军方封锁或无人区）',
            '民间灰色与缓冲聚落（城外补给镇、散人黑市码头、外部幸存者营地——多方博弈或独立割据）',
        ),
    },
    'ancient_history_wuxia': {
        'label': '古代/历史/宫廷/武侠类特殊性质区域',
        'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_GONGTING', 'AT_WUXIA'),
        'zones': (
            '水陆咽喉与天然屏障（山隘关口、大河渡口、运河漕运段、湖泊水网——跨州县者单列通道或独立区域）',
            '战略经济产区与税关（盐场、铁冶、茶山、官窑、主粮圩区、官仓与厘卡——多为朝廷专控或豪强渗透区）',
            '边防争议与互市带（边塞军镇、农耕游牧过渡带、互市边城、拉锯缓冲州）',
            '礼法与权贵隔绝区（皇城外朝/内廷/冷宫、高门大宅内外院、城郊皇庄与世家田庄）',
            '官府难及的江湖/乡野空间（山林水寨、荒谷孤岛、官道野店、夜间鬼市、名山清修地）',
        ),
    },
    'war_military': {
        'label': '战争/军事类特殊性质区域',
        'match_any': ('AT_ZHANZHENG', 'AT_JUNSHI'),
        'zones': (
            '实控与拉锯战区（己控后方、前沿阵地、反复易手的拉锯争议带、敌控腹地、中立缓冲城）',
            '战术地形与补给动脉（制高点、咽喉隘口、桥梁渡口、粮弹枢纽、战地救护带）',
            '涉密演训与装备管制区（实弹靶场、战术演习山地/海域、机库船坞、高密级弹药与科研区）',
            '战时军民交界带（难民安置区、战时走私口、营区家属院与驻地城镇）',
        ),
    },
    'scifi_star_cyber': {
        'label': '科幻/星际/赛博类特殊性质区域',
        'match_any': ('AT_KEHUAN', 'AT_XINGJI', 'AT_SAIBO'),
        'zones': (
            '维生受限空域与极端星体（真空碎冰带、高重力矿星、强辐射/磁暴盲区、近地轨道工业带——按物理生存条件独立分级）',
            '交通跃迁咽喉与深空前沿（星门/虫洞跃迁港、深空补给中继站、轨道电梯、仅测得信号的未勘明深空）',
            '法外与边缘灰区（边缘海盗/走私小行星带、城外污染废土、巨企治权外的底层地下棚户与黑市）',
            '高安全隔离与数据中枢（物理隔离实验室、冷数据中心、反应堆核心、信号屏蔽死角与暗网物理接入点）',
        ),
    },
    'mystery_horror_lingyi': {
        'label': '悬疑/推理/灵异/恐怖类特殊性质区域',
        'match_any': ('AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'),
        'zones': (
            '物理与通信隔绝封闭域（孤岛、断桥山镇、浓雾封路带、封闭庄园/旧医院/停运老站）',
            '留痕与权限隔离区（档案库、监控/值班室、物证鉴证中心、员工内部通道与视线盲区）',
            '民俗禁忌与昼夜切换地界（老祠堂、义庄、旧隧道、乱葬坡、白日寻常入夜现异象的敏感片区——仅按公开传闻标注）',
            '脆弱避险与未知封锁区（供电/照明依赖点、已封闭楼层、测绘中断区——绝不提前剧透真相）',
        ),
    },
    'modern_life': {
        'label': '当代生活/情感/职场/校园/圈层类特殊性质区域',
        'match_any': ('AT_DUSHI', 'AT_YANQING', 'AT_XIAOYUAN', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN'),
        'zones': (
            '阶层与门禁私域带（老旧生活社区、高档封闭社区、半山庄园、高保密艺人住区、封闭寄宿校区）',
            '行业/专业聚合片区（产业园、文创园、大型影视基地、专业批发或古玩旧货市场、医疗科研片区）',
            '公开见证与舆论交锋场（会展/评标中心、大型酒店宴会厅、颁奖剧院、校运/竞赛主考场）',
            '过渡与低监管/外场空间（待改造老厂区、旧货运码头、近郊改造外场、外地出差接待片区）',
        ),
    },
    'era_realistic': {
        'label': '年代写实类特殊性质区域',
        'match_any': ('AT_NIANDAI',),
        'zones': (
            '计划供给与单位封闭区（国营厂区与家属大院、生产队/知青点、供销社与粮站辐射带）',
            '民间自由交易与政策过渡带（定期农村大集、民间鸽子市、早期小商品批发集散区）',
            '交通转运与外出闯荡接口（绿皮火车站、长途汽运站、乡镇渡口、沿海先行特区远景）',
        ),
    },
    'game_esports_sports': {
        'label': '游戏/电竞/体育类特殊性质区域',
        'match_any': ('AT_YOUXI', 'AT_DIANJING', 'AT_TIYU'),
        'zones': (
            '安全区与分级竞技/练级区（禁战主城、分级野外刷新域、公开天梯/选拔池——游戏与竞技按实际赛道取用）',
            '独立副本与领地争夺带（实例化副本入口、试炼塔、公会领地与阵营边境——仅游戏题材选用）',
            '封闭训赛与恢复特区（俱乐部保密基地、青训营、专业联赛主场馆、运动康复理疗中心——电竞与体育选用）',
        ),
    },
    'cross_world': {
        'label': '跨界穿梭类特殊性质区域',
        'match_any': ('AT_ZHUTIAN', 'AT_KUAICHUAN'),
        'zones': (
            '常驻中转枢纽（跨界休整、交易、情报交换的安全区域；若无实体中转空间则不硬造）',
            '跨界通道与世界屏障（进出不同世界的边界与公开进入条件）',
            '首站小世界独立活动域（严格按首站世界自身题材配置其下级区域，后续世界留待新篇再建）',
        ),
    },
}


def _dynamic_group_label(ordered_types: list[str] | tuple[str, ...], match_any: tuple[str, ...]) -> str:
    """Format the group heading using ONLY the author's actually selected type names."""
    mset = set(match_any)
    names = [ATOMIC_TYPE_MAP[t]['name'] for t in ordered_types if t in mset and t in ATOMIC_TYPE_MAP]
    return f"{'/'.join(names)}专属特殊性质区域" if names else '本题材专属特殊性质区域'


def select_special_zones(
    ordered_types: list[str] | tuple[str, ...],
    *,
    business: bool = True,
) -> list[dict[str, Any]]:
    """Return ONLY special-zone groups strictly matched to the author's selected types."""
    tset = set(ordered_types)
    if not tset:
        return []
    matched: list[dict[str, Any]] = []
    for key, spec in SPECIAL_ZONE_CATALOG.items():
        if not (tset & set(spec['match_any'])):
            continue
        dyn_label = _dynamic_group_label(ordered_types, spec['match_any'])
        # When `都市` is combined with `高武`/`末世`/`悬疑`/`推理` without career/romance/haomen/yulequan/campus,
        # avoid pulling unrelated career/yulequan/haomen zone examples from `modern_life`!
        if key == 'modern_life':
            explicit_life = tset & {'AT_YANQING', 'AT_XIAOYUAN', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN'}
            if not explicit_life and (tset & {'AT_GAOWU', 'AT_MOSHI', 'AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'}):
                continue
            # Filter sub-bullets inside modern_life so unselected sub-settings (影视基地/庄园/校区) don't bleed!
            filtered_zones: list[str] = []
            if tset & {'AT_DUSHI', 'AT_YANQING', 'AT_HAOMEN', 'AT_YULEQUAN', 'AT_ZHICHANG'}:
                if 'AT_HAOMEN' in tset:
                    filtered_zones.append('阶层与门禁私域带（老旧社区、高档封闭社区、半山庄园与会员私密会所）')
                elif 'AT_YULEQUAN' in tset:
                    filtered_zones.append('台前曝光与私域隔断带（影视基地、录影棚、红毯盛典场与高保密艺人住区）')
                else:
                    filtered_zones.append('生活与门禁分层带（普通生活社区、封闭式住宅片区与日常高频交汇街区）')
            if 'AT_XIAOYUAN' in tset:
                filtered_zones.append('校园特区（教学与实验片区、封闭宿舍带、社团活动空间与校外竞赛/生活街）')
            if business or (tset & {'AT_ZHICHANG', 'AT_HAOMEN'}):
                filtered_zones.append('行业与专业聚合区（产业园、专业市场、商务办公片区、会展/评标场与客户一线外场）')
            elif tset & {'AT_YANQING', 'AT_DUSHI'}:
                filtered_zones.append('公开见证与外场过渡区（公开活动/宴会/展评场馆、近郊或外地出差接待片区、社区医院与老街片区）')
            if filtered_zones:
                matched.append({'label': dyn_label, 'zones': tuple(filtered_zones)})
            continue
        if key == 'game_esports_sports':
            filtered_g: list[str] = []
            if 'AT_YOUXI' in tset:
                filtered_g.append('安全区主城、分级野外练级与资源产区、独立实例化副本入口、公会领地与阵营边境')
            if tset & {'AT_DIANJING', 'AT_TIYU'}:
                filtered_g.append('封闭训赛与恢复特区（青训营、战队/专业队保密训练基地、官方联赛主场馆、运动康复理疗中心）')
            if filtered_g:
                matched.append({'label': dyn_label, 'zones': tuple(filtered_g)})
            continue
        if key == 'mystery_horror_lingyi':
            filtered_m: list[str] = []
            if tset & {'AT_XUANYI', 'AT_TUILI', 'AT_KONGBU'}:
                filtered_m.append('物理与通信隔绝封闭域（孤岛、断桥山镇、封闭庄园/旧医院/停运老站）')
            if tset & {'AT_XUANYI', 'AT_TUILI'}:
                filtered_m.append('留痕与权限隔离区（档案库、监控/值班室、物证鉴证中心、员工内部通道与视线盲区）')
            if 'AT_LINGYI' in tset:
                filtered_m.append('民俗禁忌与昼夜切换地界（老祠堂、义庄、旧隧道、乱葬坡、白日寻常入夜现异象的敏感片区——仅按公开传闻标注）')
            if 'AT_KONGBU' in tset:
                filtered_m.append('脆弱避险与未知封锁区（供电/照明依赖点、已封闭楼层、测绘中断区——绝不提前剧透真相）')
            if filtered_m:
                matched.append({'label': dyn_label, 'zones': tuple(filtered_m)})
            continue
        matched.append({'label': dyn_label, 'zones': spec['zones']})
    return matched


def render_special_zones_block(
    ordered_types: list[str] | tuple[str, ...],
    *,
    business: bool = True,
    heading: str = '### 特殊性质区域设计法',
) -> list[str]:
    """Render granularity criteria + strictly isolated special-nature zone types."""
    zones_groups = select_special_zones(ordered_types, business=business)
    lines = [heading]
    for title, rule in ZONE_GRANULARITY_RULES:
        lines.append(f'- {title}：{rule}')
    for group in zones_groups:
        items = '；'.join(group['zones'])
        lines.append(f"- {group['label']}：{items}")
    return lines
