"""按创作用途整理的类型与流派资料。编辑原稿在同目录的六份中文文档中。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import MappingProxyType
from typing import Any, Iterable, Mapping

_BOOKS = ("修行与幻想", "人情与生活", "历史与经营", "科幻与谜案", "时空与机制", "游戏与探索")

# 表示单项知识侧重解决的问题，不参与题材排斥、频道或组合推荐。
_PURPOSES = {
    "故事题材": "玄幻 仙侠 奇幻 武侠 都市 言情 历史 战争 军事 科幻 游戏 电竞 体育 现实生活",
    "时代与社会": "古代 年代现实 架空朝代",
    "世界条件": "异世大陆 东方玄幻 高武 古典修仙 末世 赛博朋克 星际 灵异 西方魔法",
    "生活环境": "青春校园 职场 宫廷 豪门 娱乐圈",
    "叙述传统与素材": "二次元 同人",
    "阅读体验": "悬疑 恐怖 日常流",
    "推断方法": "推理",
    "时空前提": "穿越 重生 穿书",
    "跨世界结构": "诸天无限 快穿",
    "特殊能力与工具": "系统 天赋觉醒 血脉流 御兽流",
    "成长方式": "升级流 凡人流 自主修炼 职业成长",
    "起点与处境": "废柴流 无敌流 赘婿流 真假千金",
    "处境转变": "逆袭流 虐渣流",
    "行动取向": "苟道流 大女主",
    "身份与专长": "马甲流 神豪流 神医流 鉴宝流",
    "持续玩法": "系统流 签到流 模拟器流 无限流 规则怪谈",
    "调查与探索": "探案流 江湖游历 探索发现 冒险流 寻宝流 求生流",
    "生产与经营": "种田流 经营流 经商流 基建流 囤货流 手艺与制造 领地经营",
    "组织与传承": "家族流 宗门流 学院流",
    "竞争与博弈": "争霸流 权谋流 商战流 宅斗流 宫斗流 竞技流",
    "选拔与进身": "科举流",
    "家庭与照护": "奶爸流 萌宝流 家庭与代际",
    "关系体验": "团宠流 甜宠流",
    "关系发展": "先婚后爱 追妻火葬场 破镜重圆",
}
_PURPOSE = {name: purpose for purpose, names in _PURPOSES.items() for name in names.split()}

# 单独可取用的补充方法。没有既有组合或地图编号，不冒充旧书选择。
EXTRA_METHODS: Mapping[str, str] = MappingProxyType({
    "KM_PRACTICE": "自主修炼", "KM_JIANGHU": "江湖游历", "KM_MAGIC": "西方魔法",
    "KM_REAL_LIFE": "现实生活", "KM_FAMILY": "家庭与代际", "KM_CAREER": "职业成长",
    "KM_DAILY": "日常流", "KM_TERRITORY": "领地经营", "KM_SURVIVAL": "求生流",
    "KM_CRAFT": "手艺与制造", "KM_DISCOVERY": "探索发现", "KM_COMPETITION": "竞技流",
    "KM_ADVENTURE": "冒险流", "KM_TREASURE": "寻宝流",
})

STAGES = ("立项", "地图", "初设", "体系", "人物", "大纲", "卷纲", "分章", "章纲", "视角", "细纲", "正文", "审读")
_STAGE_NAMES = {
    "1A": "立项", "世界地图设计": "地图", "世界初始设定": "初设", "题材专属设定": "体系",
    "势力与人物分布": "人物", "1B": "大纲", "全书大纲": "大纲",
    "2A": "体系", "2B": "人物", "2C": "人物", "3A": "卷纲",
    "3U": "分章", "分章安排": "分章", "3B": "章纲", "3C": "章纲",
    "4A": "视角", "4B": "细纲", "5B": "正文", "6": "审读", "审稿": "审读",
}


@dataclass(frozen=True)
class Topic:
    name: str
    collection: str
    purpose: str
    essence: str
    methods: Mapping[str, str]
    sources: str


@cache
def _topics() -> Mapping[str, Topic]:
    topics: dict[str, Topic] = {}
    for book in _BOOKS:
        text = files(__package__).joinpath(book + ".md").read_text(encoding="utf-8-sig")
        for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
            name, *lines = section.splitlines()
            if name in topics or name not in _PURPOSE:
                raise ValueError(f"{book} 中有重名或未分类的创作资料 {name}")
            parts: dict[str, str] = {}
            for line in lines:
                if not line.strip():
                    continue
                match = re.fullmatch(r"\*\*(.+?)\*\*\s+(.+)", line)
                if not match or match[1] in parts or match[1] not in (*STAGES, "本质", "取材"):
                    raise ValueError(f"{book} / {name} 的资料段落无法识别 {line[:24]}")
                parts[match[1]] = match[2].strip()
            essence, sources = parts.pop("本质"), parts.pop("取材")
            topics[name] = Topic(name, book, _PURPOSE[name], essence, MappingProxyType(parts), sources)
    if set(topics) != set(_PURPOSE):
        raise ValueError(f"尚缺创作资料 {set(_PURPOSE) - set(topics)}")
    return MappingProxyType(topics)


def topic_for(key: str) -> Topic:
    """按中文名称或既有类型、流派、补充方法编号查阅原稿。"""
    if key.startswith(("AT_", "TR_")):
        from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, TROPE_MAP

        key = (ATOMIC_TYPE_MAP if key.startswith("AT_") else TROPE_MAP)[key]["name"]
    return _topics()[EXTRA_METHODS.get(key, key)]


def describe_choices(rows: Iterable[dict[str, Any]]) -> tuple[dict[str, Any], ...]:
    """选书目录与资料库共用定义，保留原有 ID 和路由属性。"""
    result = []
    for row in rows:
        item = topic_for(row["name"])
        info = dict(row, creative_role=item.purpose, desc=item.essence)
        if row["id"].startswith("TR_"):
            info["group"] = item.purpose
        result.append(info)
    return tuple(result)


def method_for_step(keys: Iterable[str] | str, stage: str) -> str:
    """按传入次序取指定单项和步骤的创作方法。没有专用资料便不返回，出处只供人查阅。"""
    stage = _STAGE_NAMES.get(stage.upper(), stage)
    if stage not in STAGES:
        raise ValueError(f"未知的创作用途 {stage}")
    selected = {}
    for key in (keys,) if isinstance(keys, str) else keys:
        topic = topic_for(key)
        if stage in topic.methods:
            selected[topic.name] = topic.methods[stage]
    return "\n".join(f"【{name}】{method}" for name, method in selected.items())
