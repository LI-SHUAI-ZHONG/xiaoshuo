"""按创作阶段和本书题材取用人工编写的组合资料。"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib.resources import files
import re
from types import MappingProxyType
from typing import Any, Iterable, Mapping

from . import EXTRA_METHODS, STAGES, _STAGE_NAMES, topic_for

_BOOKS = ("组合修行与幻想", "组合历史与都市", "组合人情与异变", "组合新增方向")


@dataclass(frozen=True)
class Combination:
    key: str
    title: str
    summary: str
    methods: Mapping[str, str]
    sources: str
    collection: str

    def read(self, stage: str, type_names: Iterable[str] = ()) -> str:
        """只读本步骤的共有段及已选题材的专属段。"""
        step = _STAGE_NAMES.get(stage.upper(), stage)
        if step not in STAGES:
            raise ValueError(f"未知的创作用途 {stage}")
        labels = dict.fromkeys([step, *(f"{step}·{name}" for name in type_names)])
        return "\n".join(self.methods[label] for label in labels if label in self.methods)


@cache
def combinations() -> Mapping[str, Combination]:
    entries: dict[str, Combination] = {}
    for book in _BOOKS:
        md = files(__package__).joinpath(book + ".md").read_text(encoding="utf-8-sig")
        for section in re.split("^## ", md, flags=re.MULTILINE)[1:]:
            heading, *lines = section.splitlines()
            key, title = heading.split(maxsplit=1)
            if key in entries:
                raise ValueError(f"组合重复 {key}")
            parts: dict[str, str] = {}
            for line in lines:
                if not line.strip():
                    continue
                pair = re.fullmatch(r"\*\*(.+?)\*\*\s+(.+)", line)
                if not pair or pair[1] in parts:
                    raise ValueError(f"{key} 无法读取 {line[:30]}")
                step, _, type_name = pair[1].partition("·")
                if step not in (*STAGES, "合用", "取材"):
                    raise ValueError(f"{key} 未知用途 {step}")
                if type_name:
                    topic_for(type_name)
                parts[pair[1]] = pair[2].strip()
            summary, sources = parts.pop("合用"), parts.pop("取材")
            entries[key] = Combination(key, title, summary, MappingProxyType(parts), sources, book)
    return MappingProxyType(entries)


def _new(key: str, types: str, tropes: str = "", *, methods: str = "",
         options: str = "", channel: str = "") -> dict[str, Any]:
    """types 是同时需要的类型，options 中任一类型均可作为入口。"""
    example = tuple(types.split())
    choices = tuple(options.split())
    return dict(id=key, channel=channel, match_any=choices or example,
                require_all=() if choices else example, example=example,
                tropes=tuple(tropes.split()), methods=tuple(methods.split()),
                desc=combinations()[key].summary)


@cache
def additions() -> tuple[dict[str, Any], ...]:
    return (
        _new("C_HW_PRACTICE", "AT_DUSHI AT_GAOWU", "TR_SHENGJI"),
        _new("C_HW_AGAIN", "AT_DUSHI AT_GAOWU AT_CHONGSHENG"),
        _new("C_HW_GIFT", "AT_DUSHI AT_GAOWU AT_CHONGSHENG", "TR_SHENGJI TR_TIANFU"),
        _new("C_TRADE", "AT_DUSHI", "TR_SHANGZHAN", options="AT_DUSHI AT_ZHICHANG"),
        _new("C_FARM", "AT_GUDAI", "TR_ZHONGTIAN TR_JINGSHANG",
             options="AT_GUDAI AT_LISHI AT_JIAKONG", channel="female"),
        _new("C_PRACTITIONER", "AT_XIANXIA", "TR_FANREN", options="AT_XIANXIA AT_GUDIAN_XX"),
        _new("C_STEADY", "AT_XIANXIA", "TR_FANREN TR_SHENGJI", options="AT_XIANXIA AT_GUDIAN_XX"),
        _new("C_INQUIRY", "AT_XUANYI", "TR_TANAN", options="AT_XUANYI AT_TUILI"),
        _new("C_TERRITORY", "AT_QIHUAN AT_YISHI", "TR_JINGYING TR_JIJIAN", options="AT_YISHI"),
        _new("C_GAME", "AT_YOUXI", "TR_JINGYING TR_JINGSHANG"),
        _new("C_SPACE", "AT_KEHUAN AT_XINGJI", methods="KM_DISCOVERY"),
        _new("C_SPORT", "AT_TIYU", methods="KM_COMPETITION"),
        _new("C_ESPORT", "AT_DIANJING", methods="KM_COMPETITION"),
        _new("C_JOB", "AT_ZHICHANG", methods="KM_CAREER"),
        _new("C_FAMILY", "AT_NIANDAI", methods="KM_FAMILY KM_DAILY", options="AT_DUSHI AT_NIANDAI"),
        _new("C_JIANGHU", "AT_WUXIA", methods="KM_JIANGHU"),
        _new("C_MAGIC", "AT_QIHUAN", methods="KM_MAGIC KM_ADVENTURE"),
    )


def fits_types(preset: Mapping[str, Any], type_ids: set[str]) -> bool:
    return bool(type_ids.intersection(preset["match_any"])) and type_ids.issuperset(preset.get("require_all", ()))


def presets_for(channel: str) -> Iterable[dict[str, Any]]:
    from nw.studio.combo_taxonomy import CURATED_TROPE_COMBOS

    for item in (*CURATED_TROPE_COMBOS, *additions()):
        if not item['channel'] or channel == item['channel']:
            yield item


def match_combination(profile: Mapping[str, Any]) -> dict[str, Any] | None:
    """实际取材要求全部流派相符。补充方法只由明确选择触发。"""
    channel = profile.get("channel", "")
    types = {profile.get("main_type"), *(profile.get("sub_types") or ())}
    tropes = set(profile.get("tropes") or ())
    methods = set(profile.get("methods") or ())
    choices = (
        row for row in presets_for(channel)
        if fits_types(row, types) and set(row["tropes"]) == tropes
        and set(row.get("methods", ())) == methods
    )
    return max(choices, key=lambda row: (len(row.get("require_all", ())),
                                        len(types.intersection(row["match_any"]))), default=None)


def combination_for_step(profile: Mapping[str, Any], stage: str) -> str:
    """读取一份已写好的合用方法。无相符资料时不借相邻组合。"""
    from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, TROPE_MAP

    type_ids = [profile.get("main_type"), *(profile.get("sub_types") or ())]
    if (any(key not in ATOMIC_TYPE_MAP for key in type_ids)
            or any(key not in TROPE_MAP for key in profile.get("tropes") or ())
            or any(key not in EXTRA_METHODS for key in profile.get("methods") or ())):
        return ""
    preset = match_combination(profile)
    if not preset:
        return ""
    return combinations()[preset["id"]].read(stage, (ATOMIC_TYPE_MAP[k]["name"] for k in type_ids))
