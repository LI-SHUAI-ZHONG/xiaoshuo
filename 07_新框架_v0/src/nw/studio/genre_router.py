"""Hierarchical Multi-Genre Detection and Per-Item Precision Routing.

Solves the core multi-genre pollution problem during novel decomposition and knowledge extraction:
  1. `detect_book_genres`: Detects main genres (`GENRE_*`) first using discriminative features &
     exclusions across all 35 main genres, then ONLY evaluates subgenres (`SUB_*`) under those
     detected parent main genres so unrelated subgenres never hijack classification.
  2. `route_item_to_genres`: Routes each individual extracted observation, method, 4D technique,
     character archetype, attitude card, expression contrast, or concept bullet to ONLY the exact
     main/sub genre(s) it genuinely belongs to — NEVER blindly broadcasting all `confirmed_types`
     to every subgenre!
  3. `partition_concepts_by_genre`: Splits multi-genre book conceptual knowledge bullet-by-bullet
     into per-type buckets (`{type_id: {field: [...]}}`), enforcing strict parent/child routing
     and public-domain canon eligibility.
"""
from __future__ import annotations

from functools import lru_cache
import json
import re
import sqlite3
from typing import Any

from nw.studio import catalog

# High-signal discriminative lexical signatures for all 35 main genres (supplemented by type_kb.features)
MAIN_GENRE_SIGNATURES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # type_id: (positive_cues, negative_conflict_cues)
    'GENRE_XUANHUAN': (
        ('玄幻', '灵力', '魂力', '元气', '斗气', '血脉', '神通', '灵骨', '荒古', '武魂', '圣地', '帝境', '秘境', '战技', '丹药', '宗门', '长老', '异火', '大陆', '觉醒'),
        ('刑警', '法医', '源代码', '证券', '上市公司', '量子跃迁'),
    ),
    'GENRE_QIHUAN': (
        ('魔法', '魔力', '法师', '骑士', '精灵', '矮人', '巨龙', '圣光', '魔导', '公爵', '领主', '魔兽', '教会', '炼金术', '地下城', '佣兵', '符文', '魔药', '王国', '元素'),
        ('筑基', '金丹', '灵石', '锦衣卫', '刑警'),
    ),
    'GENRE_XIANXIA': (
        ('修仙', '修真', '筑基', '金丹', '元婴', '化神', '渡劫', '飞升', '炼气', '灵根', '灵石', '法宝', '飞剑', '丹药', '符箓', '阵法', '宗门', '道友', '道心', '仙界', '长生'),
        ('机甲', '刑警', '股市', '魔法师'),
    ),
    'GENRE_WUXIA': (
        ('武侠', '江湖', '内力', '真气', '轻功', '掌法', '剑法', '刀法', '门派', '盟主', '大侠', '客栈', '镖局', '少林', '武当', '点穴', '暗器', '秘籍', '侠客', '恩怨'),
        ('飞升', '元婴', '星际', '义体'),
    ),
    'GENRE_DUSHI': (
        ('都市', '写字楼', '地铁', '手机', '微信', '公司', '总裁', '老板', '合同', '股票', '基金', '房产', '创业', '外卖', '直播', '医院', '银行', '酒店', '豪车', '相亲'),
        ('筑基', '金丹', '朕', '陛下', '精灵'),
    ),
    'GENRE_LISHI': (
        ('历史', '朝廷', '皇帝', '陛下', '大臣', '宰相', '丞相', '尚书', '御史', '科举', '州牧', '太守', '藩镇', '粮草', '大军', '诏书', '银两', '世家', '刺史', '朝堂', '三国', '大明', '大唐', '大宋'),
        ('手机', '微信', '灵根', '星舰', '义体'),
    ),
    'GENRE_JUNSHI': (
        ('军事', '部队', '连长', '团长', '师长', '特种兵', '侦察', '狙击', '步枪', '弹匣', '阵地', '战术', '演习', '司令部', '军衔', '装甲', '空袭', '潜伏', '突击队', '班长'),
        ('灵力', '筑基', '后宫', '魔法'),
    ),
    'GENRE_KEHUAN': (
        ('科幻', '星际', '飞船', '星舰', '跃迁', '光年', '太空', '空间站', '外星', '机甲', '人工智能', '量子', '基因', '殖民地', '恒星', '引力', '虫洞', '宇航', '轨道', '文明'),
        ('筑基', '金丹', '后宫', '嫔妃'),
    ),
    'GENRE_XUANYI': (
        ('悬疑', '失踪', '线索', '秘密', '谜团', '诡异', '密室', '疑点', '目击', '监控', '匿名', '真相', '谎言', '伪装', '陷阱', '调查', '凶手', '反转', '不在场证明', '日记'),
        ('渡劫', '飞升', '斗气', '灵石'),
    ),
    'GENRE_TUILI': (
        ('推理', '侦探', '尸检', '法医', '刑侦', '刑警', '笔录', '物证', '指纹', '血迹', '作案', '动机', '不在场证明', '凶器', '案发现场', '嫌疑人', '审讯', '破案', '密室', '手法'),
        ('灵根', '修仙', '飞剑', '魔法'),
    ),
    'GENRE_LINGYI': (
        ('灵异', '鬼魂', '厉鬼', '阴气', '诡异', '规则怪谈', '守则', '禁忌', '古墓', '盗墓', '冥器', '符咒', '道士', '纸人', '招魂', '怨气', '诅咒', '午夜', '怪谈', '民俗'),
        ('上市公司', '并购', '星舰'),
    ),
    'GENRE_KONGBU': (
        ('恐怖', '惊悚', '尖叫', '血泊', '窒息', '怪物', '逃生', '密闭', '恐惧', '噩梦', '畸形', '肢体', '阴影', '心跳', '毛骨悚然', '惨叫', '生存恐怖', '疯人院', '屠杀', '绝望'),
        ('甜宠', '搞笑', '种田'),
    ),
    'GENRE_YOUXI': (
        ('游戏', '副本', '玩家', 'NPC', '装备', '技能栏', '经验值', '升级', '公会', 'BOSS', '掉落', '属性面板', '网游', '头盔', '全息', '新手村', '任务日志', '职业', '血条', '冷却'),
        ('朕', '陛下', '科举', '御史'),
    ),
    'GENRE_DIANJING': (
        ('电竞', '战队', '赛场', '选秀', 'BP', '打野', '中单', '辅助', '射手', '上单', '解说', '联赛', '冠军', '训练赛', '青训', '俱乐部', '手速', '操作', '团战', '直播间'),
        ('筑基', '灵石', '陛下', '魔法'),
    ),
    'GENRE_TIYU': (
        ('体育', '球场', '进球', '射门', '扣篮', '篮板', '三分球', '教练', '替补', '联赛', '奥运', '金牌', '跑道', '拳台', '裁判', '哨声', '体能', '训练馆', '决赛', '破纪录'),
        ('筑基', '法宝', '星舰', '厉鬼'),
    ),
    'GENRE_YANQING': (
        ('言情', '心动', '告白', '暗恋', '恋爱', '吻', '拥抱', '暧昧', '醋意', '婚约', '求婚', '分手', '复合', '深情', '偏爱', '眼眶发红', '指尖微颤', '拉扯', '情愫', '相爱'),
        ('机甲轰鸣', '星际跃迁'),
    ),
    'GENRE_XIANDAI_YANQING': (
        ('现代言情', '总裁', '豪门', '领证', '闪婚', '协议婚姻', '前男友', '白月光', '经纪人', '热搜', '综艺', '公寓', '咖啡厅', '离婚协议', '相亲', '暗恋', '重逢', '醋意', '暧昧'),
        ('朕', '陛下', '庶女', '筑基'),
    ),
    'GENRE_GUDAI_YANQING': (
        ('古代言情', '庶女', '嫡女', '世子', '王爷', '侯府', '宅斗', '嫁妆', '和离', '赐婚', '丫鬟', '老夫人', '姨娘', '绣楼', '凤冠', '请安', '茶盏', '休书', '长公主', '夫君'),
        ('手机', '微信', '电梯', '星舰'),
    ),
    'GENRE_XIANSHI': (
        ('现实', '社区', '工厂', '县城', '拆迁', '打工', '房贷', '社保', '基层', '乡村振兴', '农民工', '菜市场', '户口', '民生', '小城', '棚户区', '个体户', '厂区', '时代变迁', '烟火气'),
        ('筑基', '金丹', '魔法', '星舰', '系统面板'),
    ),
    'GENRE_QINGCHUN': (
        ('青春', '校园', '教室', '黑板', '高考', '班主任', '同桌', '操场', '校服', '社团', '晚自习', '月考', '课桌', '图书馆', '毕业', '军训', '竞赛', '学霸', '宿舍', '青涩'),
        ('筑基', '后宫', '刑警', '星舰'),
    ),
    'GENRE_ERCIYUAN': (
        ('二次元', '动漫', '轻喜剧', '吐槽', '魔王', '勇者', '异世界', '社团活动', '学姐', '傲娇', '中二', '声优', '漫展', '番剧', '魔法少女', '萌', '日常番', '羁绊', '热血', '圣杯'),
        ('锦衣卫', '县城拆迁', '法医尸检'),
    ),
    'GENRE_QINGXIAOSHUO': (
        ('轻小说', '吐槽', '异世界', '冒险者公会', '转生', '美少女', '日常', '学园', '社团', '魔王', '圣女', '轻快', '插科打诨', '青梅竹马', '误会喜剧', '羁绊', '打工', '部室'),
        ('刑侦笔录', '朝堂盐铁'),
    ),
    'GENRE_TONGREN': (
        ('同人', '原作', '剧情线', '名场面', '综漫', '衍生', '原著', '世界线', '穿越原著', '人物弧', '二创', '蝴蝶效应', '原典', '跨作品', '联动'),
        (),
    ),
    'GENRE_ZHUTIAN': (
        ('诸天', '无限流', '主神空间', '轮回者', '副本世界', '任务世界', '积分兑换', '穿梭', '位面', '快穿', '世界锚点', '回归现实', '支线剧情', '评价等级', '传送门', '诸天万界'),
        ('房贷', '婆媳'),
    ),
    'GENRE_MOSHI': (
        ('末世', '丧尸', '极寒', '洪水', '避难所', '安全区', '物资', '囤货', '变异', '晶核', '幸存者', '废土', '辐射', '感染', '营地', '搜刮', '停电', '断水', '异能觉醒', '灾变'),
        ('科举', '后宫', '高考'),
    ),
    'GENRE_SAIBO': (
        ('赛博', '义体', '神经接口', '黑客', '霓虹', '巨企', '公司狗', '义眼', '赛博精神病', '芯片', '义肢', '义体医生', '贫民窟', '暗网', '数据流', '反乌托邦', '抑制剂', '佣兵', '摩天楼'),
        ('筑基', '庶女', '科举'),
    ),
    'GENRE_WEILAI': (
        ('未来', '新纪元', '联邦', '星际殖民', '轨道城市', '生态穹顶', '脑机', '全息社会', '基因编辑', '气候工程', '太空电梯', '深空探测', '文明演化', '仿生人', '能源矩阵', '未来都市'),
        ('衙门', '丫鬟', '飞剑'),
    ),
    'GENRE_TONGHUA': (
        ('童话', '寓言', '森林', '王国', '公主', '魔法屋', '会说话的动物', '星光', '愿望', '小狐狸', '钟楼', '巫婆', '精灵', '奇遇', '古老传说', '象征', '旅人', '种子'),
        ('并购', '刑侦', '尸检', '义体'),
    ),
    'GENRE_ERTONG': (
        ('儿童', '小朋友', '小学', '奇思妙想', '动物伙伴', '探险小队', '科普', '好奇心', '糖果', '树屋', '勇气', '友谊', '暑假', '童趣', '成长日记', '自然观察'),
        ('凶手', '尸检', '后宫争宠', '商战并购'),
    ),
    'GENRE_JISHI': (
        ('纪实', '采访', '口述', '档案', '亲历者', '年代', '史料', '调研', '记者', '实录', '访谈', '田野调查', '回忆录', '传记', '真实事件', '文献', '记录者', '时间线'),
        ('筑基', '系统面板', '丧尸', '魔法'),
    ),
    'GENRE_ZHIYE': (
        ('职场', '职业', 'KPI', '项目', '汇报', '晋升', '律所', '法庭', '手术室', '主治医生', '投行', '并购', '尽调', '架构师', '面试', '跳槽', '客户', '方案', '复盘', '创业'),
        ('筑基', '飞剑', '后宫', '丧尸'),
    ),
    'GENRE_NVXING': (
        ('女性成长', '大女主', '独立', '事业线', '破局', '自我觉醒', '女性力量', '反抗偏见', '掌权', '立业', '野心', '清醒', '自立', '女性互助', '主母掌家', '女强'),
        (),
    ),
    'GENRE_JIATING': (
        ('家庭', '婚姻', '婆媳', '育儿', '养老', '岳母', '公婆', '彩礼', '学区房', '夫妻', '离婚', '赡养', '亲家', '餐桌', '家务', '原生家庭', '兄妹', '遗产', '烟火', '亲情'),
        ('筑基', '星舰', '丧尸', '副本'),
    ),
    'GENRE_GONGTING': (
        ('宫廷', '权谋', '后宫', '皇后', '贵妃', '太后', '陛下', '储君', '太子', '东宫', '朝堂', '内阁', '密旨', '侍卫', '御前', '位份', '赐死', '党争', '选秀', '禁军'),
        ('手机', '微信', '机甲', '丧尸'),
    ),
    'GENRE_SHEHUI': (
        ('社会派', '人性', '底层困境', '舆论', '媒体', '权力寻租', '旧案', '沉默大多数', '受害者家属', '社会根源', '结构性不公', '腐败', '举报', '调查记者', '道德灰区', '真相代价'),
        ('筑基', '飞升', '系统签到', '魔法'),
    ),
}

# Subgenre concept boosters (matched against subgenre name/definition keywords for precision!)
_SUBGENRE_EXTRA_KEYWORDS: dict[str, tuple[str, ...]] = {
    '系统': ('系统', '面板', '签到', '任务', '奖励', '叮', '属性值', '积分'),
    '学院': ('学院', '导师', '学分', '考核', '新生', '大比', '院生', '讲师'),
    '家族': ('家族', '族老', '家主', '支脉', '祠堂', '族谱', '嫡系', '旁支'),
    '宗门': ('宗门', '外门', '内门', '真传', '峰主', '掌门', '戒律堂', '师兄'),
    '凡人': ('凡人', '灵根', '伪灵根', '散修', '隐忍', '苟道', '谨慎', '寿元'),
    '王朝': ('王朝', '皇朝', '运朝', '征伐', '边军', '藩王', '封侯', '疆域'),
    '异世': ('异世', '异界', '大陆', '穿越异世', '位面', '异族'),
    '高武': ('高武', '气血', '武馆', '武者', '淬体', '宗师', '武道'),
    '神医': ('神医', '银针', '脉象', '诊所', '针灸', '药方', '绝症', '医术'),
    '鉴宝': ('鉴宝', '古玩', '瓷器', '青铜', '拍卖', '捡漏', '赝品', '真迹'),
    '兵王': ('兵王', '退役', '佣兵', '保镖', '格斗', '特种'),
    '重生': ('重生', '上一世', '前世', '重活一世', '回到过去'),
    '穿越': ('穿越', '穿到', '魂穿', '现代记忆'),
    '架空': ('架空', '大梁', '大周', '大楚', '虚构朝代'),
    '正史': ('正史', '三国', '汉末', '大明', '大唐', '大宋', '秦汉', '史书'),
    '宫斗': ('宫斗', '嫔妃', '后宫', '宠妃', '位份', '请安', '皇后', '贵妃'),
    '宅斗': ('宅斗', '嫡女', '庶女', '姨娘', '老夫人', '掌家', '中馈', '侯府'),
    '种田': ('种田', '农田', '开荒', '收成', '作坊', '村子', '基建', '囤粮'),
    '经商': ('经商', '商号', '银票', '账本', '货栈', '商队', '盐引', '铺子'),
    '密室': ('密室', '反锁', '门闩', '密道', '机关', '不可能犯罪'),
    '法医': ('法医', '尸检', '解剖', '死亡时间', '尸斑', '毒理'),
    '刑侦': ('刑侦', '刑警', '专案组', '笔录', '摸排', '审讯', '通缉'),
    '规则怪谈': ('规则', '守则', '纸条', '违背规则', '不可回头', '怪谈'),
    '盗墓': ('盗墓', '古墓', '洛阳铲', '墓室', '机关', '冥器', '棺椁'),
    '民俗': ('民俗', '纸人', '出马', '扎纸', '阴婚', '祠堂', '傩戏', '守村人'),
    '先婚后爱': ('协议婚姻', '闪婚', '领证', '契约夫妻', '隐婚'),
    '破镜重圆': ('前任', '重逢', '分手几年', '旧情', '复合'),
    '娱乐圈': ('娱乐圈', '热搜', '经纪人', '剧组', '影帝', '综艺', '塌房', '粉丝'),
    '豪门': ('豪门', '财阀', '继承人', '联姻', '世家', '总裁', '股权'),
    '甜宠': ('甜宠', '偏爱', '宠溺', '撒糖', '软糯', '哄'),
    '虐恋': ('虐恋', '误会', '红眼', '决裂', '追妻火葬场', '心碎'),
    '大女主': ('大女主', '自立', '掌权', '搞事业', '清醒', '野心'),
    '职场': ('职场', 'KPI', '部门', '晋升', '汇报', '方案', '总监'),
    '医疗': ('手术室', '主治', '患者', '急诊', '病历', '主任医师'),
    '律政': ('律所', '律师', '法庭', '辩护', '举证', '当事人', '胜诉'),
    '商业': ('商业', '并购', '估值', '融资', '财报', '对赌', '董事会'),
    '太空': ('星舰', '太空', '舰队', '跃迁', '恒星系', '星域'),
    '硬科幻': ('物理定律', '轨道力学', '光速', '熵', '相对论', '实验数据'),
    '无限流': ('无限流', '主神', '副本', '轮回者', '积分', '支线任务'),
    '快穿': ('快穿', '小世界', '攻略目标', '任务完成', '切换世界'),
    '丧尸': ('丧尸', '咬伤', '尸潮', '晶核', '病毒感染'),
    '赛博修真': ('赛博修真', '义体炼气', '芯片符箓', '灵网', '机械飞升'),
    '机甲': ('机甲', '驾驶舱', '同步率', '推进器', '能量盾'),
}

# Main genres eligible to receive public-domain historical/mythic canon reusables
PUBLIC_CANON_ELIGIBLE_MAINS: frozenset[str] = frozenset({
    'GENRE_LISHI', 'GENRE_GONGTING', 'GENRE_WUXIA', 'GENRE_XIANXIA',
    'GENRE_JUNSHI', 'GENRE_TONGREN', 'GENRE_TONGHUA', 'GENRE_JISHI',
    'GENRE_GUDAI_YANQING',
})


def _extract_tokens_from_def(name: str, definition: str) -> list[str]:
    raw = f'{name} {definition}'
    # Keep meaningful 2-5 char Chinese phrases from name/definition
    tokens: list[str] = []
    clean_name = re.sub(r'[\s/／（）()·]+', ' ', name).strip()
    for part in clean_name.split():
        if len(part) >= 2:
            tokens.append(part)
            if len(part) >= 4 and part.endswith('流'):
                tokens.append(part[:-1])
    for chunk in re.findall(r'[\u4e00-\u9fff]{2,5}', definition):
        if chunk not in ('核心特征', '核心', '特征', '元素', '类型', '背景', '世界', '故事', '设定', '为主', '包括', '包含', '围绕', '融合', '基底', '中国', '文化'):
            tokens.append(chunk)
    for key_hint, extras in _SUBGENRE_EXTRA_KEYWORDS.items():
        if key_hint in raw:
            tokens.extend(extras)
    return list(dict.fromkeys(tokens))


@lru_cache(maxsize=1)
def _catalog_lexicon() -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Build deterministic positive/negative lexical index for all 35 main genres & 425 subgenres."""
    mains: dict[str, dict[str, Any]] = {}
    subs_by_parent: dict[str, list[dict[str, Any]]] = {}
    for g in catalog.genres():
        gid = g['id']
        pos_sig, neg_sig = MAIN_GENRE_SIGNATURES.get(gid, ((), ()))
        pos_all = list(dict.fromkeys([g['name'], *pos_sig, *_extract_tokens_from_def(g['name'], g.get('definition', ''))]))
        mains[gid] = {
            'id': gid,
            'name': g['name'],
            'positive': pos_all,
            'negative': list(neg_sig),
        }
        sub_list = []
        for c in g.get('children') or ():
            c_tokens = _extract_tokens_from_def(c['name'], c.get('definition', ''))
            sub_list.append({
                'id': c['id'],
                'name': c['name'],
                'parent_id': gid,
                'positive': c_tokens,
            })
        subs_by_parent[gid] = sub_list
    return mains, subs_by_parent


def _load_type_kb_extras(conn: sqlite3.Connection | None) -> dict[str, dict[str, list[str]]]:
    if conn is None:
        return {}
    out: dict[str, dict[str, list[str]]] = {}
    try:
        rows = conn.execute('SELECT type_id, features_json, excludes_json FROM type_kb').fetchall()
        for r in rows:
            feats = [str(x).strip() for x in json.loads(r['features_json'] or '[]') if str(x).strip()]
            excls = [str(x).strip() for x in json.loads(r['excludes_json'] or '[]') if str(x).strip()]
            out[r['type_id']] = {'features': feats, 'excludes': excls}
    except Exception:
        pass
    return out


def _sample_book_slices(text: str, max_chars: int = 36000) -> str:
    if len(text) <= max_chars:
        return text
    third = max_chars // 3
    mid = max(0, (len(text) - third) // 2)
    return text[:third] + '\n' + text[mid:mid + third] + '\n' + text[-third:]


def detect_book_genres(
    conn: sqlite3.Connection | None,
    title: str,
    text: str,
    *,
    max_main: int = 3,
    max_sub: int = 5,
) -> dict[str, Any]:
    """Hierarchically detect a book's Main Genres (`GENRE_*`) first, then matching Subgenres (`SUB_*`)."""
    mains_lex, subs_by_parent = _catalog_lexicon()
    kb_extras = _load_type_kb_extras(conn)
    clean_title = str(title or '')
    sample = _sample_book_slices(str(text or ''), max_chars=36000)

    main_scored: list[dict[str, Any]] = []
    for gid, spec in mains_lex.items():
        kb_f = kb_extras.get(gid, {}).get('features', [])
        pos_terms = list(dict.fromkeys([*spec['positive'], *kb_f]))
        neg_terms = spec['negative']
        hits: list[str] = []
        score = 0.0
        for term in pos_terms:
            if len(term) < 2:
                continue
            in_title = term in clean_title
            cnt = sample.count(term)
            if in_title or cnt > 0:
                hits.append(term)
                score += (4.0 if in_title else 0.0) + min(3.0, 1.0 + 0.35 * min(cnt, 8))
        neg_hits = [t for t in neg_terms if t in sample]
        score -= len(neg_hits) * 1.5
        if hits and score > 0:
            main_scored.append({
                'id': gid,
                'name': spec['name'],
                'score': round(score, 2),
                'match_count': len(hits),
                'matched_features': hits[:12],
                'level': 'main',
            })

    main_scored.sort(key=lambda x: (-x['score'], -x['match_count'], x['id']))
    picked_mains: list[dict[str, Any]] = []
    if main_scored:
        top_score = main_scored[0]['score']
        for cand in main_scored[:max_main]:
            if not picked_mains or (cand['score'] >= max(5.0, top_score * 0.48) and cand['match_count'] >= 3):
                picked_mains.append(cand)

    # Second stage: ONLY evaluate subgenres under picked main genres (strict parent-child hierarchy!)
    picked_subs: list[dict[str, Any]] = []
    for m in picked_mains:
        sub_cands: list[dict[str, Any]] = []
        for sub in subs_by_parent.get(m['id'], ()):
            kb_f = kb_extras.get(sub['id'], {}).get('features', [])
            terms = list(dict.fromkeys([*sub['positive'], *kb_f]))
            hits: list[str] = []
            score = 0.0
            for term in terms:
                if len(term) < 2:
                    continue
                in_title = term in clean_title
                cnt = sample.count(term)
                if in_title or cnt > 0:
                    hits.append(term)
                    score += (4.0 if in_title else 0.0) + min(2.5, 1.0 + 0.3 * min(cnt, 6))
            # Strict threshold so subgenres are NEVER assigned lightly!
            if (len(hits) >= 2 and score >= 2.8) or (sub['name'] in clean_title):
                sub_cands.append({
                    'id': sub['id'],
                    'name': sub['name'],
                    'parent_id': m['id'],
                    'score': round(score, 2),
                    'match_count': len(hits),
                    'matched_features': hits[:8],
                    'level': 'sub',
                })
        sub_cands.sort(key=lambda x: (-x['score'], -x['match_count'], x['id']))
        picked_subs.extend(sub_cands[:3])

    picked_subs.sort(key=lambda x: (-x['score'], x['id']))
    picked_subs = picked_subs[:max_sub]
    rec_ids = catalog.canonical_types([*(m['id'] for m in picked_mains), *(s['id'] for s in picked_subs)])
    return {
        'main_types': picked_mains,
        'sub_types': picked_subs,
        'recommended_ids': rec_ids,
    }


def route_item_to_genres(
    item_text: str,
    book_types: list[str] | tuple[str, ...],
    *,
    conn: sqlite3.Connection | None = None,
    explicit_tags: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Precisely route a SINGLE extracted item/concept to ONLY its genuinely matching main/sub types.

    Key guarantees:
      1. Never blindly broadcasts every item to every `SUB_*` subgenre of a multi-tag book!
      2. A `SUB_*` tag is attached ONLY when the item itself explicitly evidences that subgenre
         (or the LLM selectively tagged a strict subgenre subset with matching cue).
      3. In multi-main-genre books (e.g. 玄幻 + 言情), pure cultivation items go ONLY to 玄幻
         and pure romance items go ONLY to 言情!
    """
    tmap = catalog.type_map()
    valid_book = [t for t in catalog.canonical_types(list(book_types or ())) if t in tmap]
    if not valid_book:
        return []

    mains_lex, subs_by_parent = _catalog_lexicon()
    kb_extras = _load_type_kb_extras(conn)
    text = str(item_text or '')

    book_mains: list[str] = []
    book_subs: list[str] = []
    for tid in valid_book:
        info = tmap[tid]
        parent = info.get('parent_id')
        if parent:
            book_subs.append(tid)
            if parent not in book_mains:
                book_mains.append(parent)
        else:
            if tid not in book_mains:
                book_mains.append(tid)

    # Validate explicit LLM tags (ignore lazy "stamp all book_types" tagging!)
    clean_explicit: set[str] = set()
    if explicit_tags:
        raw_exp = [t for t in catalog.canonical_types(list(explicit_tags)) if t in valid_book or t in book_mains]
        if raw_exp and set(raw_exp) != set(valid_book):
            clean_explicit = set(raw_exp)

    # 1) Score candidate main genres
    main_scores: dict[str, float] = {}
    for gid in book_mains:
        spec = mains_lex.get(gid, {'positive': [], 'negative': []})
        kb_f = kb_extras.get(gid, {}).get('features', [])
        pos_terms = list(dict.fromkeys([*spec['positive'], *kb_f]))
        s = sum(1.0 for t in pos_terms if len(t) >= 2 and t in text)
        if gid in clean_explicit:
            s += 2.5
        neg = sum(1.0 for t in spec.get('negative', ()) if t in text)
        main_scores[gid] = max(0.0, s - neg * 0.8)

    if len(book_mains) == 1:
        selected_mains = list(book_mains)
    else:
        top_m = max(main_scores.values(), default=0.0)
        if top_m > 0:
            selected_mains = [gid for gid in book_mains if main_scores[gid] >= max(1.0, top_m * 0.55)]
        else:
            # Pure craft/neutral observation with no genre keyword -> attach to main genres (never subgenres!)
            selected_mains = list(book_mains)

    # 2) Score candidate subgenres strictly under selected_mains (ZERO blind broadcasting!)
    selected_subs: list[str] = []
    sub_lookup = {s['id']: s for gid in selected_mains for s in subs_by_parent.get(gid, ())}
    for sid in book_subs:
        sub_spec = sub_lookup.get(sid)
        if not sub_spec:
            continue
        kb_f = kb_extras.get(sid, {}).get('features', [])
        terms = list(dict.fromkeys([*sub_spec['positive'], *kb_f]))
        hits = [t for t in terms if len(t) >= 2 and t in text]
        name_hit = sub_spec['name'] in text
        exp_hit = sid in clean_explicit
        # Strict requirement: direct subgenre name match, OR >=2 distinct subgenre lexical cues,
        # OR selective explicit LLM tag backed by >=1 lexical cue (or explicit tag when no other sub matched)
        if name_hit or len(hits) >= 2 or (exp_hit and len(hits) >= 1) or (exp_hit and len(clean_explicit) <= 2):
            selected_subs.append(sid)

    # Preserve canonical types; if book only passed a SUB_* without its parent in valid_book, keep parent when no sub matched
    routed = list(dict.fromkeys([*selected_mains, *selected_subs]))
    return catalog.canonical_types(routed)


def partition_concepts_by_genre(
    raw_concepts: dict[str, Any],
    book_types: list[str] | tuple[str, ...],
    *,
    conn: sqlite3.Connection | None = None,
    explicit_by_type: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, list[str]]]:
    """Partition multi-genre conceptual knowledge bullet-by-bullet into exact per-type buckets.

    Prevents dumping identical concepts into every main & sub genre of a multi-genre book!
    """
    from nw.studio.type_concepts import CONCEPT_FIELDS

    tmap = catalog.type_map()
    valid_book = [t for t in catalog.canonical_types(list(book_types or ())) if t in tmap]
    if not valid_book:
        return {}

    per_type: dict[str, dict[str, list[str]]] = {}

    def _add(tid: str, field: str, text: str) -> None:
        clean = str(text or '').strip()[:240]
        if not clean or tid not in tmap:
            return
        # Public-domain canon firewall: never inject historical/mythic public figures into pure sci-fi/cyberpunk/modern-romance
        if field == 'public_canon_reusables':
            parent = tmap[tid].get('parent_id') or tid
            if parent not in PUBLIC_CANON_ELIGIBLE_MAINS:
                return
        bucket = per_type.setdefault(tid, {f: [] for f in CONCEPT_FIELDS})
        if clean not in bucket[field]:
            bucket[field].append(clean)

    # 1) Honor explicit per-type LLM buckets first (still verified against valid_book & public-canon firewall)
    if isinstance(explicit_by_type, dict):
        for tid, fields_map in explicit_by_type.items():
            if tid not in tmap or not isinstance(fields_map, dict):
                continue
            # Must belong to the book's confirmed main/sub universe
            parent = tmap[tid].get('parent_id')
            if tid not in valid_book and (parent not in valid_book):
                continue
            for field in CONCEPT_FIELDS:
                for val in (fields_map.get(field) or ()):
                    _add(tid, field, val)

    # 2) Route every bullet from combined `raw_concepts` individually via `route_item_to_genres`
    if isinstance(raw_concepts, dict):
        for field in CONCEPT_FIELDS:
            for val in (raw_concepts.get(field) or ()):
                txt = str(val or '').strip()
                if not txt:
                    continue
                targets = route_item_to_genres(txt, valid_book, conn=conn)
                for tid in targets:
                    _add(tid, field, txt)

    # Drop empty buckets
    return {
        tid: {f: vals[:14] for f, vals in cmap.items()}
        for tid, cmap in per_type.items()
        if any(cmap.values())
    }


_UNIVERSAL_ELIGIBLE_DIMS: frozenset[str] = frozenset({
    'opening_hook', 'verbal_duel', 'inner_monologue_shift', 'spatial_camera',
    'transition_craft', 'payoff_chain', 'plot_turn_design', 'diction_cadence',
    'arc_dungeon', 'expectation_emotion', 'faction_foreshadow', 'living_cast',
    'open_discovery',
})


def classify_craft_scope(
    item_text: str,
    book_types: list[str] | tuple[str, ...],
    *,
    explicit_scope: str = '',
    explicit_tags: list[str] | tuple[str, ...] | None = None,
    craft_dimension: str = '',
    conn: sqlite3.Connection | None = None,
    auto_universal: bool = False,
) -> tuple[str, list[str]]:
    """Decide whether a craft observation/technique is cross-genre `universal` (`[]`)
    or `genre_specific` (precisely routed main/sub tags).

    Evaluates setting contamination on the desensitized craft text (never raw novel quotes)
    so genuine cross-genre techniques are freed across genres while setting-bound craft stays isolated!
    """
    tmap = catalog.type_map()
    valid_book = [t for t in catalog.canonical_types(list(book_types or ())) if t in tmap]
    text = str(item_text or '')
    scope_hint = str(explicit_scope or '').strip().lower()

    mains_lex, subs_by_parent = _catalog_lexicon()
    kb_extras = _load_type_kb_extras(conn)

    book_mains: list[str] = []
    for tid in valid_book:
        parent = tmap[tid].get('parent_id') or tid
        if parent not in book_mains:
            book_mains.append(parent)

    _GENERIC_STORY_WORDS = frozenset({
        '线索', '秘密', '谜团', '反转', '真相', '谎言', '伪装', '陷阱', '动机', '规则',
        '副本', '升级', '独立', '野心', '清醒', '人性', '烟火', '拉扯', '反差', '羁绊',
        '热血', '日常', '吐槽', '轻快', '弟子', '长老', '人群', '对手', '筹码', '代价',
        '博弈', '交易', '权威', '危机', '悬念', '破局', '布局', '伏笔', '高潮', '余波',
    })
    setting_hits = 0
    for gid in (book_mains or list(mains_lex.keys())):
        pos_sig, _ = MAIN_GENRE_SIGNATURES.get(gid, ((), ()))
        for term in pos_sig:
            if len(term) >= 2 and term not in _GENERIC_STORY_WORDS and term in text:
                setting_hits += 1
        for sub in subs_by_parent.get(gid, ()):
            if sub['id'] in valid_book and sub['name'] in text:
                setting_hits += 2
        for feat in kb_extras.get(gid, {}).get('features', ()):
            if len(feat) >= 2 and feat not in _GENERIC_STORY_WORDS and feat in text:
                setting_hits += 1

    # 1) Explicit universal scope from LLM (verified zero genre-setting contamination)
    if scope_hint in ('universal', 'cross_genre', 'general') and setting_hits == 0:
        return 'universal', []

    # 2) Explicit genre-specific scope or explicit non-empty target_types narrowing
    if scope_hint in ('genre', 'genre_specific') or (explicit_tags and any(t in tmap for t in explicit_tags)):
        routed = route_item_to_genres(text, valid_book, conn=conn, explicit_tags=explicit_tags)
        return ('genre_specific', routed) if routed else ('universal', [])

    # 3) Optional automatic scope detection for open-discovery/untagged pure craft with ZERO genre cues
    if auto_universal and setting_hits == 0 and (not craft_dimension or craft_dimension in _UNIVERSAL_ELIGIBLE_DIMS):
        return 'universal', []

    # 4) Otherwise route strictly to matching main/sub genre(s)
    routed = route_item_to_genres(text, valid_book, conn=conn, explicit_tags=explicit_tags)
    return ('genre_specific', routed) if routed else ('universal', [])
