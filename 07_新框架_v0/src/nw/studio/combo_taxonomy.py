"""Five-layer Cascading Novel Combo Taxonomy & Strict Exact-Match Isolation Engine.

Architecture guarantees:
  1. Hard Channel Isolation (`male` 男频 vs `female` 女频) — completely separate creative tracks;
     assets NEVER cross channels.
  2. Pure Atomic Type Layers (NO invented hybrid terms like "奇幻都市"):
     Up to 3 layered atomic types: `main_type` + `sub_type_1` (optional) + `sub_type_2` (optional).
     Each selection dynamically filters out mutually exclusive options in subsequent layers while
     freely allowing valid multi-genre stacking (e.g. 女频 › 言情 + 都市 + 奇幻, 男频 › 古代 + 穿越 + 战争).
  3. Curated Multi-Trope Combos (流派组合):
     After filtering by `(channel, main_type, sub_types)`, incompatible tropes are hidden.
     Writers pick a recommended complete trope combo (e.g. `升级流 / 天赋觉醒`, `宅斗 / 经商致富`)
     or combine 2-3 eligible tropes freely. Order-independent canonical hashing ensures
     `(都市, 奇幻)` == `(奇幻, 都市)` and `(升级流, 天赋觉醒)` == `(天赋觉醒, 升级流)`.
  4. Strict Exact-Match Material Isolation (ZERO Borrowing / ZERO Parent Copy):
     All decomposed & reverse-probed assets bind ONLY to their exact `combo_id`.
     If a target `combo_id` has 0 reference books, six-step writing returns 0 combo assets
     and falls back solely to universal writing baselines — NEVER borrowing from parent genres
     or sibling combos.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from typing import Any

from nw.studio.library_util import encode, timestamp

CHANNELS: tuple[dict[str, str], ...] = (
    {
        'id': 'male',
        'name': '男频',
        'desc': '以事业晋升、力量突破、势力争霸、逻辑博弈或热血爽点为主轴的独立创作频道',
    },
    {
        'id': 'female',
        'name': '女频',
        'desc': '以情感拉扯、人物关系张力、大女主成长、宅斗权谋或情绪价值为主轴的独立创作频道',
    },
)
CHANNEL_MAP: dict[str, dict[str, str]] = {c['id']: c for c in CHANNELS}

# Pure atomic types — ZERO invented compound names!
# Fields:
#   id: stable atomic type ID
#   name: clean Chinese atomic label
#   kind: 'genre' (core genre / world) | 'setting' (world backdrop) | 'premise' (opening premise)
#   channels: eligible channels for primary selection
#   as_main: whether selectable as Main Type (主类型)
#   era: era/world family for mutual-exclusion filtering ('ancient' | 'modern' | 'fantasy' | 'scifi' | 'any')
#   legacy_genre_id: closest legacy GENRE_* ID (only for legacy validator compatibility, NEVER for material borrowing!)
ATOMIC_TYPES: tuple[dict[str, Any], ...] = (
    # --- Core Fantasy / Eastern Supernatural ---
    {'id': 'AT_XUANHUAN', 'name': '玄幻', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_XUANHUAN'},
    {'id': 'AT_XIANXIA', 'name': '仙侠', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_XIANXIA'},
    {'id': 'AT_QIHUAN', 'name': '奇幻', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_QIHUAN'},
    {'id': 'AT_WUXIA', 'name': '武侠', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'ancient', 'legacy_genre_id': 'GENRE_WUXIA'},
    # --- Core Realistic / Urban / Romance ---
    {'id': 'AT_DUSHI', 'name': '都市', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_DUSHI'},
    {'id': 'AT_YANQING', 'name': '言情', 'kind': 'genre', 'channels': ('female', 'male'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_YANQING'},
    {'id': 'AT_GUDAI', 'name': '古代', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'ancient', 'legacy_genre_id': 'GENRE_LISHI'},
    {'id': 'AT_LISHI', 'name': '历史', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'ancient', 'legacy_genre_id': 'GENRE_LISHI'},
    {'id': 'AT_ZHANZHENG', 'name': '战争', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_JUNSHI'},
    {'id': 'AT_JUNSHI', 'name': '军事', 'kind': 'genre', 'channels': ('male',), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_JUNSHI'},
    # --- Sci-Fi / Apocalypse / Mystery / Game ---
    {'id': 'AT_KEHUAN', 'name': '科幻', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'scifi', 'legacy_genre_id': 'GENRE_KEHUAN'},
    {'id': 'AT_MOSHI', 'name': '末世', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'scifi', 'legacy_genre_id': 'GENRE_MOSHI'},
    {'id': 'AT_SAIBO', 'name': '赛博朋克', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'scifi', 'legacy_genre_id': 'GENRE_SAIBO'},
    {'id': 'AT_XUANYI', 'name': '悬疑', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_XUANYI'},
    {'id': 'AT_TUILI', 'name': '推理', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_TUILI'},
    {'id': 'AT_LINGYI', 'name': '灵异', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_LINGYI'},
    {'id': 'AT_KONGBU', 'name': '恐怖', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_KONGBU'},
    {'id': 'AT_YOUXI', 'name': '游戏', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_YOUXI'},
    {'id': 'AT_DIANJING', 'name': '电竞', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_DIANJING'},
    {'id': 'AT_TIYU', 'name': '体育', 'kind': 'genre', 'channels': ('male',), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_TIYU'},
    # --- Youth / Era / Slice-of-Life / Anime ---
    {'id': 'AT_XIAOYUAN', 'name': '青春校园', 'kind': 'genre', 'channels': ('female', 'male'), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_QINGCHUN'},
    {'id': 'AT_NIANDAI', 'name': '年代现实', 'kind': 'genre', 'channels': ('female', 'male'), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_XIANSHI'},
    {'id': 'AT_ZHICHANG', 'name': '职场', 'kind': 'genre', 'channels': ('female', 'male'), 'as_main': True, 'era': 'modern', 'legacy_genre_id': 'GENRE_ZHIYE'},
    {'id': 'AT_ERCIYUAN', 'name': '二次元', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_ERCIYUAN'},
    {'id': 'AT_TONGREN', 'name': '同人', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_TONGREN'},
    {'id': 'AT_ZHUTIAN', 'name': '诸天无限', 'kind': 'genre', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_ZHUTIAN'},
    # --- Pure Atomic Opening Premises (selectable as Main OR Sub-type 1 / Sub-type 2!) ---
    {'id': 'AT_CHUANYUE', 'name': '穿越', 'kind': 'premise', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': ''},
    {'id': 'AT_CHONGSHENG', 'name': '重生', 'kind': 'premise', 'channels': ('male', 'female'), 'as_main': True, 'era': 'any', 'legacy_genre_id': ''},
    {'id': 'AT_CHUANSHU', 'name': '穿书', 'kind': 'premise', 'channels': ('female', 'male'), 'as_main': False, 'era': 'any', 'legacy_genre_id': ''},
    {'id': 'AT_KUAICHUAN', 'name': '快穿', 'kind': 'premise', 'channels': ('female', 'male'), 'as_main': True, 'era': 'any', 'legacy_genre_id': 'GENRE_ZHUTIAN'},
    {'id': 'AT_XITONG', 'name': '系统', 'kind': 'premise', 'channels': ('male', 'female'), 'as_main': False, 'era': 'any', 'legacy_genre_id': ''},
    # --- Pure Atomic World Backdrops (selectable as Sub-type 1 / Sub-type 2) ---
    {'id': 'AT_YISHI', 'name': '异世大陆', 'kind': 'setting', 'channels': ('male', 'female'), 'as_main': False, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_XUANHUAN'},
    {'id': 'AT_DONGFANG_XH', 'name': '东方玄幻', 'kind': 'setting', 'channels': ('male', 'female'), 'as_main': False, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_XUANHUAN'},
    {'id': 'AT_GAOWU', 'name': '高武', 'kind': 'setting', 'channels': ('male', 'female'), 'as_main': False, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_XUANHUAN'},
    {'id': 'AT_GUDIAN_XX', 'name': '古典修仙', 'kind': 'setting', 'channels': ('male', 'female'), 'as_main': False, 'era': 'fantasy', 'legacy_genre_id': 'GENRE_XIANXIA'},
    {'id': 'AT_JIAKONG', 'name': '架空朝代', 'kind': 'setting', 'channels': ('male', 'female'), 'as_main': False, 'era': 'ancient', 'legacy_genre_id': 'GENRE_LISHI'},
    {'id': 'AT_GONGTING', 'name': '宫廷', 'kind': 'setting', 'channels': ('female', 'male'), 'as_main': False, 'era': 'ancient', 'legacy_genre_id': 'GENRE_GONGTING'},
    {'id': 'AT_HAOMEN', 'name': '豪门', 'kind': 'setting', 'channels': ('female', 'male'), 'as_main': False, 'era': 'modern', 'legacy_genre_id': 'GENRE_DUSHI'},
    {'id': 'AT_YULEQUAN', 'name': '娱乐圈', 'kind': 'setting', 'channels': ('female', 'male'), 'as_main': False, 'era': 'modern', 'legacy_genre_id': 'GENRE_DUSHI'},
    {'id': 'AT_XINGJI', 'name': '星际', 'kind': 'setting', 'channels': ('male', 'female'), 'as_main': False, 'era': 'scifi', 'legacy_genre_id': 'GENRE_KEHUAN'},
)
ATOMIC_TYPE_MAP: dict[str, dict[str, Any]] = {t['id']: t for t in ATOMIC_TYPES}

# Explicit mutual exclusions between atomic types (symmetric pairs + era exclusions)
_INCOMPATIBLE_PAIRS: tuple[tuple[str, str], ...] = (
    ('AT_GUDAI', 'AT_DUSHI'),
    ('AT_GUDAI', 'AT_SAIBO'),
    ('AT_GUDAI', 'AT_KEHUAN'),
    ('AT_GUDAI', 'AT_DIANJING'),
    ('AT_GUDAI', 'AT_TIYU'),
    ('AT_GUDAI', 'AT_ZHICHANG'),
    ('AT_GUDAI', 'AT_HAOMEN'),
    ('AT_GUDAI', 'AT_YULEQUAN'),
    ('AT_GUDAI', 'AT_XINGJI'),
    ('AT_GUDAI', 'AT_NIANDAI'),
    ('AT_LISHI', 'AT_DUSHI'),
    ('AT_LISHI', 'AT_SAIBO'),
    ('AT_LISHI', 'AT_KEHUAN'),
    ('AT_LISHI', 'AT_DIANJING'),
    ('AT_LISHI', 'AT_TIYU'),
    ('AT_LISHI', 'AT_ZHICHANG'),
    ('AT_LISHI', 'AT_HAOMEN'),
    ('AT_LISHI', 'AT_YULEQUAN'),
    ('AT_LISHI', 'AT_XINGJI'),
    ('AT_LISHI', 'AT_XUANHUAN'),
    ('AT_LISHI', 'AT_XIANXIA'),
    ('AT_LISHI', 'AT_YISHI'),
    ('AT_LISHI', 'AT_DONGFANG_XH'),
    ('AT_LISHI', 'AT_GUDIAN_XX'),
    ('AT_JIAKONG', 'AT_DUSHI'),
    ('AT_JIAKONG', 'AT_KEHUAN'),
    ('AT_JIAKONG', 'AT_SAIBO'),
    ('AT_JIAKONG', 'AT_XINGJI'),
    ('AT_JIAKONG', 'AT_HAOMEN'),
    ('AT_JIAKONG', 'AT_YULEQUAN'),
    ('AT_GONGTING', 'AT_DUSHI'),
    ('AT_GONGTING', 'AT_SAIBO'),
    ('AT_GONGTING', 'AT_DIANJING'),
    ('AT_GONGTING', 'AT_YULEQUAN'),
    ('AT_DUSHI', 'AT_YISHI'),
    ('AT_DUSHI', 'AT_DONGFANG_XH'),
    ('AT_DUSHI', 'AT_GUDIAN_XX'),
    ('AT_DUSHI', 'AT_JIAKONG'),
    ('AT_DUSHI', 'AT_GONGTING'),
    ('AT_XIANXIA', 'AT_SAIBO'),
    ('AT_XIANXIA', 'AT_DIANJING'),
    ('AT_XIANXIA', 'AT_TIYU'),
    ('AT_XIANXIA', 'AT_YULEQUAN'),
    ('AT_XIANXIA', 'AT_ZHICHANG'),
    ('AT_XIANXIA', 'AT_NIANDAI'),
    ('AT_XUANHUAN', 'AT_DIANJING'),
    ('AT_XUANHUAN', 'AT_TIYU'),
    ('AT_XUANHUAN', 'AT_YULEQUAN'),
    ('AT_XUANHUAN', 'AT_ZHICHANG'),
    ('AT_XUANHUAN', 'AT_NIANDAI'),
    ('AT_XUANHUAN', 'AT_GUDIAN_XX'),
    ('AT_XIANXIA', 'AT_DONGFANG_XH'),
    ('AT_WUXIA', 'AT_KEHUAN'),
    ('AT_WUXIA', 'AT_SAIBO'),
    ('AT_WUXIA', 'AT_XINGJI'),
    ('AT_WUXIA', 'AT_DIANJING'),
    ('AT_WUXIA', 'AT_YULEQUAN'),
    ('AT_NIANDAI', 'AT_YISHI'),
    ('AT_NIANDAI', 'AT_XINGJI'),
    ('AT_NIANDAI', 'AT_SAIBO'),
    ('AT_NIANDAI', 'AT_GUDIAN_XX'),
    ('AT_NIANDAI', 'AT_GONGTING'),
    ('AT_XIAOYUAN', 'AT_GONGTING'),
    ('AT_XIAOYUAN', 'AT_JIAKONG'),
    ('AT_XIAOYUAN', 'AT_ZHANZHENG'),
    ('AT_XIAOYUAN', 'AT_YISHI'),
)
_INCOMPATIBLE_SET: set[frozenset[str]] = {frozenset((a, b)) for a, b in _INCOMPATIBLE_PAIRS}

# Setting-specific sub-types only appear when a compatible parent/anchor type is already picked!
_SETTING_REQUIRES_ANY: dict[str, tuple[str, ...]] = {
    'AT_YISHI': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_CHUANYUE', 'AT_CHONGSHENG', 'AT_ZHUTIAN', 'AT_ERCIYUAN'),
    'AT_DONGFANG_XH': ('AT_XUANHUAN', 'AT_CHUANYUE', 'AT_CHONGSHENG'),
    'AT_GAOWU': ('AT_XUANHUAN', 'AT_DUSHI', 'AT_MOSHI', 'AT_KEHUAN', 'AT_WUXIA', 'AT_CHUANYUE', 'AT_CHONGSHENG'),
    'AT_GUDIAN_XX': ('AT_XIANXIA', 'AT_CHUANYUE', 'AT_CHONGSHENG', 'AT_YANQING'),
    'AT_JIAKONG': ('AT_GUDAI', 'AT_LISHI', 'AT_YANQING', 'AT_CHUANYUE', 'AT_CHONGSHENG', 'AT_ZHANZHENG'),
    'AT_GONGTING': ('AT_GUDAI', 'AT_LISHI', 'AT_YANQING', 'AT_CHUANYUE', 'AT_CHONGSHENG', 'AT_JIAKONG'),
    'AT_HAOMEN': ('AT_DUSHI', 'AT_YANQING', 'AT_CHONGSHENG', 'AT_CHUANSHU', 'AT_XUANYI'),
    'AT_YULEQUAN': ('AT_DUSHI', 'AT_YANQING', 'AT_CHONGSHENG', 'AT_CHUANSHU', 'AT_XIAOYUAN'),
    'AT_XINGJI': ('AT_KEHUAN', 'AT_MOSHI', 'AT_SAIBO', 'AT_ZHUTIAN', 'AT_YANQING', 'AT_CHUANYUE', 'AT_CHONGSHENG'),
}

# Fixed, industry-standard Chinese web-novel Tropes (固定公认网文流派 — 绝不生造模糊词！)
# Each trope represents what the protagonist DOES or their core situation/engine, plus concrete
# `desc` (clear definition) and `cues` (recognition keywords so decomposition accurately classifies books).
TROPES: tuple[dict[str, Any], ...] = (
    # --- 1. 成长与处境流派 ---
    {
        'id': 'TR_SHENGJI', 'name': '升级流', 'group': '成长与处境',
        'desc': '以明确等级/境界体系打怪夺宝、逐级突破变强为主线',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'scifi', 'modern'),
        'exclude_types': ('AT_NIANDAI', 'AT_XIAOYUAN', 'AT_ZHICHANG', 'AT_LISHI', 'AT_GUDAI'),
        'cues': ('突破', '进阶', '境界', '修炼', '秘境', '战力', '阶位', '升级', '炼气', '筑基', '结丹', '金丹', '元婴', '斗气', '神通'),
    },
    {
        'id': 'TR_FANREN', 'name': '凡人流', 'group': '成长与处境',
        'desc': '主角出身微末、资质平庸，在残酷世界靠谨慎利己、精打细算与智斗求存',
        'channels': ('male',), 'require_any': ('AT_XIANXIA', 'AT_XUANHUAN', 'AT_WUXIA', 'AT_QIHUAN'),
        'cues': ('伪灵根', '散修', '灵石', '丹药', '法器', '杀人夺宝', '保命', '谨慎', '凡人', '坊市', '储物袋'),
    },
    {
        'id': 'TR_NIXI', 'name': '逆袭流', 'group': '成长与处境',
        'desc': '主角开局地位低微或遭轻视打压，凭借隐忍与实力一步步翻盘崛起',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'ancient', 'modern', 'scifi'),
        'exclude_types': (),
        'cues': ('逆袭', '翻盘', '看不起', '羞辱', '底层', '杂役', '山村', '出身微末', '崛起', '雪耻', '高攀不起', '以弱胜强'),
    },
    {
        'id': 'TR_FEICHAI', 'name': '废柴流', 'group': '成长与处境',
        'desc': '主角开局资质受损、修为尽失或被家族判定废材弃置，重获机缘绝地反击',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'ancient', 'modern', 'scifi'),
        'exclude_types': (),
        'cues': ('废柴', '废材', '废物', '丹田', '退婚', '无法修炼', '逐出家门', '血脉枯竭'),
    },
    {
        'id': 'TR_WUDI', 'name': '无敌流', 'group': '成长与处境',
        'desc': '主角开局或极早即拥有碾压同阶的绝对实力，一路横推镇压四方',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'scifi', 'modern'),
        'exclude_types': ('AT_NIANDAI', 'AT_XIAOYUAN', 'AT_ZHICHANG'),
        'cues': ('无敌', '满级', '秒杀', '横推', '一拳', '大帝', '镇压', '举世无敌', '碾压'),
    },
    {
        'id': 'TR_GOUDAO', 'name': '苟道流', 'group': '成长与处境',
        'desc': '主角极度稳健怕死，藏拙隐忍、暗中发育长生，绝不轻易暴露底牌',
        'channels': ('male',), 'require_any': ('AT_XIANXIA', 'AT_XUANHUAN', 'AT_QIHUAN', 'AT_MOSHI', 'AT_ZHUTIAN'),
        'cues': ('稳健', '苟', '藏拙', '长生', '底牌', '因果', '不出风头', '苟住', '保命'),
    },
    {
        'id': 'TR_MAJIA', 'name': '马甲流', 'group': '成长与处境',
        'desc': '主角表面平凡或弱势，暗地身披多重顶尖大佬身份，围绕“掉马”制造震惊反转',
        'channels': ('female', 'male'), 'eras': ('modern', 'ancient', 'fantasy', 'scifi'),
        'exclude_types': (),
        'cues': ('马甲', '掉马', '隐藏身份', '黑客', '幕后老板', '神秘大佬', '真实身份', '暗网'),
    },
    {
        'id': 'TR_DANVZHU', 'name': '大女主', 'group': '成长与处境',
        'desc': '以女主独立搞事业、争权力、掌控命运为绝对主线，不依附他人',
        'channels': ('female',), 'eras': ('ancient', 'modern', 'fantasy', 'scifi'),
        'exclude_types': (),
        'cues': ('大女主', '女强', '掌权', '独立', '驯服', '训狗', '掌控', '上位', '独美', '反客为主'),
    },
    # --- 2. 机制与玩法流派 ---
    {
        'id': 'TR_TIANFU', 'name': '天赋觉醒', 'group': '机制与玩法',
        'desc': '主角觉醒稀有/隐藏/异变级天赋、异能或职业词条，借天赋开发与多阶蜕变破局升级',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'scifi', 'modern'),
        'exclude_types': ('AT_NIANDAI', 'AT_XIAOYUAN', 'AT_ZHICHANG', 'AT_LISHI', 'AT_GUDAI', 'AT_JIAKONG', 'AT_GONGTING', 'AT_TIYU'),
        'cues': ('天赋觉醒', '觉醒', 'S级天赋', 'SSS级', '异能觉醒', '词条', '隐藏职业', '第二天赋', '基因觉醒'),
    },
    {
        'id': 'TR_XUEMAI', 'name': '血脉流', 'group': '机制与玩法',
        'desc': '主角体内潜藏太古/神兽/皇族或变异血脉，随返祖提纯与机缘解锁阶段性血脉神通与身世秘密',
        'channels': ('male', 'female'),
        'require_any': ('AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_YISHI', 'AT_DONGFANG_XH', 'AT_GAOWU', 'AT_KEHUAN', 'AT_XINGJI'),
        'cues': ('血脉', '血脉觉醒', '返祖', '神兽血脉', '皇族血脉', '血脉压制', '提纯血脉', '祖血'),
    },
    {
        'id': 'TR_XITONG', 'name': '系统流', 'group': '机制与玩法',
        'desc': '主角绑定数据化任务/属性面板系统，完成任务获得奖励直接变强',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'modern', 'ancient', 'scifi'),
        'exclude_types': (),
        'cues': ('系统', '叮', '属性面板', '宿主', '任务完成', '新手礼包', '积分商城', '加点'),
    },
    {
        'id': 'TR_QIANDAO', 'name': '签到流', 'group': '机制与玩法',
        'desc': '主角通过在特定地点或每日签到打卡稳定获取功法、修为或珍稀资源',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'modern', 'ancient', 'scifi'),
        'exclude_types': (),
        'cues': ('签到', '打卡', '签到成功', '每日签到', '禁地签到'),
    },
    {
        'id': 'TR_MONI', 'name': '模拟器流', 'group': '机制与玩法',
        'desc': '主角借助人生/推演模拟器预演未来走向、规避死局并保留模拟收益',
        'channels': ('male',), 'eras': ('fantasy', 'scifi', 'modern', 'ancient'),
        'exclude_types': (),
        'cues': ('模拟器', '开始模拟', '推演', '本次模拟', '模拟结束', '重开'),
    },
    {
        'id': 'TR_WUXIAN', 'name': '无限流', 'group': '机制与玩法',
        'desc': '主角被拉入多个独立副本/轮回世界完成生死通关任务并强化自身',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'scifi', 'modern', 'ancient'),
        'exclude_types': (),
        'cues': ('副本', '主神', '轮回', '通关', '玩家', '任务世界', '生存游戏', '无限空间'),
    },
    {
        'id': 'TR_GUITAN', 'name': '规则怪谈', 'group': '机制与玩法',
        'desc': '主角置身充满致命规则的诡异场景，靠逻辑推理找出规则漏洞求生',
        'channels': ('male', 'female'),
        'require_any': ('AT_LINGYI', 'AT_KONGBU', 'AT_XUANYI', 'AT_MOSHI', 'AT_ZHUTIAN', 'AT_DUSHI'),
        'cues': ('规则', '怪谈', '守则', '禁忌', '污染', '诡异', '不可直视', '遵守规则'),
    },
    {
        'id': 'TR_YUSHOU', 'name': '御兽流', 'group': '机制与玩法',
        'desc': '主角以契约、培育、进化战宠/灵兽协同战斗为主线',
        'channels': ('male', 'female'),
        'require_any': ('AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_YOUXI', 'AT_MOSHI', 'AT_YISHI'),
        'cues': ('御兽', '宠兽', '契约兽', '灵兽', '兽宠', '进化路线', '御兽师'),
    },
    {
        'id': 'TR_TANAN', 'name': '探案流', 'group': '机制与玩法',
        'desc': '主角以侦破连环悬案、查验物证线索、推理缉凶为主线',
        'channels': ('male', 'female'), 'eras': ('modern', 'ancient', 'fantasy', 'scifi'),
        'exclude_types': (),
        'cues': ('命案', '凶手', '尸检', '线索', '刑侦', '大理寺', '推理', '查案', '嫌疑人'),
    },
    # --- 3. 建设与势力流派 ---
    {
        'id': 'TR_ZHONGTIAN', 'name': '种田流', 'group': '建设与势力',
        'desc': '主角扎根乡土/领地，开荒耕作、改善家计、踏实积攒家底发家致富',
        'channels': ('male', 'female'), 'eras': ('ancient', 'fantasy', 'scifi', 'modern'),
        'exclude_types': ('AT_DIANJING', 'AT_TIYU', 'AT_XIAOYUAN'),
        'cues': ('种田', '开荒', '庄稼', '分家', '农家', '田地', '粮食', '发家致富', '极品亲戚'),
    },
    {
        'id': 'TR_JIJIAN', 'name': '基建流', 'group': '建设与势力',
        'desc': '主角在落后或废土世界修路建城、兴办工坊、攀科技树与提升领地生产力',
        'channels': ('male', 'female'), 'eras': ('ancient', 'fantasy', 'scifi', 'modern'),
        'exclude_types': ('AT_DIANJING', 'AT_TIYU', 'AT_XIAOYUAN'),
        'cues': ('基建', '领地', '水泥', '炼钢', '城池', '工坊', '科技树', '火药', '筑城'),
    },
    {
        'id': 'TR_JINGSHANG', 'name': '经商流', 'group': '建设与势力',
        'desc': '主角以做买卖、开商号、打造爆款商品、垄断行业积累财富为主线',
        'channels': ('male', 'female'), 'eras': ('ancient', 'modern', 'fantasy'),
        'exclude_types': ('AT_KONGBU', 'AT_DIANJING', 'AT_TIYU'),
        'cues': ('经商', '商号', '铺子', '银子', '利润', '掌柜', '账本', '买卖', '垄断'),
    },
    {
        'id': 'TR_JINGYING', 'name': '经营流', 'group': '建设与势力',
        'desc': '主角运营店铺、机构、门派或特殊场所，围绕扩建升级与客流口碑壮大基业',
        'channels': ('male', 'female'), 'eras': ('ancient', 'modern', 'fantasy', 'scifi'),
        'exclude_types': ('AT_DIANJING', 'AT_TIYU'),
        'cues': ('经营', '开店', '店铺', '营业额', '客流', '扩建', '招牌菜', '开张', '门店'),
    },
    {
        'id': 'TR_JIAZU', 'name': '家族流', 'group': '建设与势力',
        'desc': '主角以家主/老祖或核心子弟身份，带领整个家族争夺资源、壮大族运、抗衡外敌',
        'channels': ('male', 'female'), 'eras': ('fantasy', 'ancient', 'modern'),
        'exclude_types': ('AT_DIANJING', 'AT_TIYU', 'AT_XIAOYUAN'),
        'cues': ('家族', '族长', '族老', '族人', '宗族', '祠堂', '族运', '支脉', '老祖'),
    },
    {
        'id': 'TR_ZONGMEN', 'name': '宗门流', 'group': '建设与势力',
        'desc': '主角依托门派成长、收徒传道或带领宗门从微末晋升顶尖势力',
        'channels': ('male', 'female'),
        'require_any': ('AT_XIANXIA', 'AT_XUANHUAN', 'AT_WUXIA', 'AT_GUDIAN_XX', 'AT_DONGFANG_XH'),
        'cues': ('宗门', '掌门', '长老', '弟子', '外门', '内门', '师门', '收徒', '山门'),
    },
    {
        'id': 'TR_XUEYUAN', 'name': '学院流', 'group': '建设与势力',
        'desc': '以武院/魔法学院/异能高校的招生考核、大比排位与派系博弈为舞台',
        'channels': ('male', 'female'),
        'require_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_KEHUAN', 'AT_ERCIYUAN', 'AT_GAOWU', 'AT_XIAOYUAN'),
        'cues': ('学院', '新生', '导师', '院比', '学分', '考核', '社团', '武院'),
    },
    {
        'id': 'TR_ZHENGBA', 'name': '争霸流', 'group': '建设与势力',
        'desc': '主角在乱世招兵买马、攻城略地、逐鹿天下、建立霸业或新朝',
        'channels': ('male',),
        'require_any': ('AT_GUDAI', 'AT_LISHI', 'AT_ZHANZHENG', 'AT_JUNSHI', 'AT_XUANHUAN', 'AT_QIHUAN', 'AT_JIAKONG', 'AT_KEHUAN'),
        'cues': ('争霸', '起兵', '大军', '攻城', '粮草', '称帝', '诸侯', '割据', '天下'),
    },
    {
        'id': 'TR_QUANMOU', 'name': '权谋流', 'group': '建设与势力',
        'desc': '主角周旋于朝堂官场与高位派系，靠政治博弈、结党反制步步上位',
        'channels': ('male', 'female'),
        'require_any': ('AT_GUDAI', 'AT_LISHI', 'AT_GONGTING', 'AT_JIAKONG', 'AT_ZHANZHENG', 'AT_XUANHUAN', 'AT_XIANXIA'),
        'cues': ('朝堂', '奏折', '皇子', '丞相', '党争', '政局', '权谋', '上朝', '圣旨'),
    },
    {
        'id': 'TR_KEJU', 'name': '科举流', 'group': '建设与势力',
        'desc': '主角寒门苦读，循童生、秀才、举人、进士之路科举入仕并治理地方',
        'channels': ('male', 'female'), 'require_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG'),
        'cues': ('科举', '童生', '秀才', '举人', '进士', '会试', '殿试', '县试', '书院'),
    },
    {
        'id': 'TR_TUNHUO', 'name': '囤货流', 'group': '建设与势力',
        'desc': '主角预知末世或天灾，提前变产囤积海量物资并修建安全屋求生',
        'channels': ('male', 'female'), 'require_any': ('AT_MOSHI', 'AT_KEHUAN', 'AT_LINGYI', 'AT_KONGBU'),
        'cues': ('囤货', '物资', '空间', '安全屋', '末世', '天灾', '冷库', '发电机'),
    },
    # --- 4. 都市身份流派（男频经典固定流派） ---
    {
        'id': 'TR_SHENHAO', 'name': '神豪流', 'group': '都市身份',
        'desc': '主角坐拥巨额财富或消费返现能力，以花钱变强、资本碾压为主线',
        'channels': ('male',), 'require_any': ('AT_DUSHI', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN'),
        'cues': ('神豪', '返现', '余额', '消费', '豪车', '全款', '亿万', '黑卡'),
    },
    {
        'id': 'TR_ZHUIXU', 'name': '赘婿流', 'group': '都市身份',
        'desc': '主角以入赘低位身份饱受岳家冷眼，后亮出真实身份实力横扫打脸',
        'channels': ('male',), 'require_any': ('AT_DUSHI', 'AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_HAOMEN'),
        'cues': ('赘婿', '上门女婿', '岳母', '离婚协议', '战神', '龙王'),
    },
    {
        'id': 'TR_SHENYI', 'name': '神医流', 'group': '都市身份',
        'desc': '主角身怀绝世医术，靠妙手回春救治权贵结交人脉、破局打脸',
        'channels': ('male',), 'require_any': ('AT_DUSHI', 'AT_GUDAI', 'AT_LISHI'),
        'cues': ('神医', '银针', '诊脉', '绝症', '医术', '药方', '病危', '回春'),
    },
    {
        'id': 'TR_JIANBAO', 'name': '鉴宝流', 'group': '都市身份',
        'desc': '主角凭异能眼力或过人学识在古玩、赌石、拍卖中捡漏暴富、揭穿赝品',
        'channels': ('male',), 'require_any': ('AT_DUSHI', 'AT_NIANDAI'),
        'cues': ('鉴宝', '捡漏', '古玩', '赌石', '原石', '赝品', '青花瓷', '拍卖会'),
    },
    {
        'id': 'TR_NAIBA', 'name': '奶爸流', 'group': '都市身份',
        'desc': '大佬/高手主角带着萌娃日常温馨生活，同时护娃打脸、解决外部风波',
        'channels': ('male',), 'require_any': ('AT_DUSHI', 'AT_NIANDAI', 'AT_ZHICHANG'),
        'cues': ('奶爸', '萌娃', '女儿', '爸爸', '幼儿园', '带娃'),
    },
    {
        'id': 'TR_SHANGZHAN', 'name': '商战流', 'group': '都市身份',
        'desc': '主角在现代商界创业融资、资本并购、拆解商业对手阴谋并做大企业',
        'channels': ('male', 'female'), 'require_any': ('AT_DUSHI', 'AT_ZHICHANG', 'AT_HAOMEN', 'AT_YULEQUAN', 'AT_NIANDAI'),
        'cues': ('商战', '融资', '股权', '并购', '上市', '公司', '总裁', '项目', '竞标'),
    },
    # --- 5. 女频核心情感与宅宫流派 ---
    {
        'id': 'TR_TUANCHONG', 'name': '团宠流', 'group': '女频核心',
        'desc': '主角集全员/全家/全宗门偏爱于一身，各方长辈兄长与重要角色无条件护短宠爱',
        'channels': ('female',), 'eras': ('ancient', 'modern', 'fantasy', 'scifi'),
        'exclude_types': (),
        'cues': ('团宠', '宠爱', '护短', '偏爱', '心尖', '万人迷', '争宠', '哥哥们', '哄'),
    },
    {
        'id': 'TR_ZHAIDOU', 'name': '宅斗流', 'group': '女频核心',
        'desc': '女主在古代高门后院应对嫡庶之争、主母掌家、分家夺产与宗族算计',
        'channels': ('female',), 'require_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_GONGTING', 'AT_YANQING'),
        'cues': ('宅斗', '嫡女', '庶女', '姨娘', '管家权', '老夫人', '主母', '侯府', '后院'),
    },
    {
        'id': 'TR_GONGDOU', 'name': '宫斗流', 'group': '女频核心',
        'desc': '女主置身深宫后妃阵营，围绕圣宠、位份晋升、子嗣与派系博弈步步为营',
        'channels': ('female',), 'require_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_GONGTING'),
        'cues': ('宫斗', '嫔妃', '皇后', '太后', '位份', '冷宫', '后宫', '陛下', '娘娘'),
    },
    {
        'id': 'TR_NUEZHA', 'name': '虐渣流', 'group': '女频核心',
        'desc': '主角对背叛者、渣男、恶亲戚或白莲反派步步反击彻底清算，绝不圣母原谅',
        'channels': ('female', 'male'), 'eras': ('modern', 'ancient', 'fantasy', 'scifi'),
        'exclude_types': (),
        'cues': ('虐渣', '渣男', '绿茶', '白莲', '复仇', '清算', '报复', '撕破脸'),
    },
    {
        'id': 'TR_TIANCHONG', 'name': '甜宠流', 'group': '女频核心',
        'desc': '以高甜日常互动、双向奔赴、明目张胆偏爱与情绪价值为核心驱动',
        'channels': ('female',), 'eras': ('modern', 'ancient', 'fantasy', 'scifi'),
        'exclude_types': ('AT_KONGBU',),
        'cues': ('甜宠', '宠溺', '撒娇', '娇妻', '双向奔赴', '心动', '宠妻', '暗恋', '上瘾'),
    },
    {
        'id': 'TR_XIANHUN', 'name': '先婚后爱', 'group': '女频核心',
        'desc': '男女主因联姻、协议或赐婚先成婚，在同居相处与共同对外中渐生真情',
        'channels': ('female',), 'eras': ('modern', 'ancient', 'fantasy', 'scifi'),
        'exclude_types': ('AT_KONGBU',),
        'cues': ('先婚后爱', '协议结婚', '联姻', '领证', '契约婚姻', '替嫁', '婚约', '老公'),
    },
    {
        'id': 'TR_HUOZANG', 'name': '追妻火葬场', 'group': '女频核心',
        'desc': '前期男主冷漠误解或轻视，女主果断抽身离开后男主悔悟疯狂挽回',
        'channels': ('female',), 'eras': ('modern', 'ancient', 'fantasy'),
        'exclude_types': ('AT_KONGBU', 'AT_MOSHI'),
        'cues': ('火葬场', '追妻', '离婚', '后悔', '求和', '挽回', '冷落', '白月光'),
    },
    {
        'id': 'TR_POJING', 'name': '破镜重圆', 'group': '女频核心',
        'desc': '旧爱因误会或现实分离多年后重逢，剥开往事心结重新走到一起',
        'channels': ('female',), 'eras': ('modern', 'ancient', 'fantasy'),
        'exclude_types': ('AT_KONGBU', 'AT_MOSHI'),
        'cues': ('破镜重圆', '久别重逢', '前任', '旧爱', '重逢', '当年'),
    },
    {
        'id': 'TR_MENGBAO', 'name': '萌宝流', 'group': '女频核心',
        'desc': '女主带软萌/高智商萌宝独美养娃或回归，萌宝神助攻情感与打脸反派',
        'channels': ('female',), 'eras': ('ancient', 'modern', 'fantasy'),
        'exclude_types': ('AT_KONGBU', 'AT_ZHANZHENG'),
        'cues': ('萌宝', '妈咪', '崽崽', '带球跑', '小团子', '养娃', '奶团子'),
    },
    {
        'id': 'TR_QIANJIN', 'name': '真假千金', 'group': '女频核心',
        'desc': '围绕豪门/侯府真假千金错换身世展开，女主回归后反击偏心家人与假千金',
        'channels': ('female',), 'require_any': ('AT_DUSHI', 'AT_HAOMEN', 'AT_YANQING', 'AT_GUDAI', 'AT_JIAKONG', 'AT_YULEQUAN'),
        'cues': ('真千金', '假千金', '抱错', '认亲', '养女', '豪门千金', '亲生女儿'),
    },
)
TROPE_MAP: dict[str, dict[str, Any]] = {t['id']: t for t in TROPES}

# Curated Multi-Trope Combo Presets (ALL built strictly from the fixed standard TROPES above!)
CURATED_TROPE_COMBOS: tuple[dict[str, Any], ...] = (
    # --- 男频 · 玄幻 / 奇幻 ---
    {'id': 'P_M_XH_01', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_YISHI', 'AT_DONGFANG_XH', 'AT_GAOWU'), 'tropes': ('TR_SHENGJI', 'TR_NIXI'), 'desc': '主角从低谷崛起、打怪突破境界，节奏爽感明确'},
    {'id': 'P_M_XH_02', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_YISHI', 'AT_DONGFANG_XH'), 'tropes': ('TR_JIAZU', 'TR_SHENGJI'), 'desc': '家族兴衰与主角多阶升级双线并进，资源代价感强'},
    {'id': 'P_M_XH_03', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_GAOWU'), 'tropes': ('TR_FEICHAI', 'TR_NIXI', 'TR_SHENGJI'), 'desc': '开局废材退婚或遭弃置，步步逆袭突破打脸翻盘'},
    {'id': 'P_M_XH_04', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_XITONG'), 'tropes': ('TR_XITONG', 'TR_SHENGJI'), 'desc': '系统任务/加点耦合升级节奏，数据反馈直观'},
    {'id': 'P_M_XH_05', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN'), 'tropes': ('TR_WUDI', 'TR_ZONGMEN'), 'desc': '绝世强者坐镇宗门收徒传道，一路横推镇压四方'},
    {'id': 'P_M_XH_06', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_YISHI'), 'tropes': ('TR_YUSHOU', 'TR_SHENGJI'), 'desc': '契约培育战宠进化树，与主人协同升级'},
    {'id': 'P_M_XH_07', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_GAOWU'), 'tropes': ('TR_XUEYUAN', 'TR_NIXI'), 'desc': '学院考核、排位大比与派系竞争中强势逆袭'},
    {'id': 'P_M_XH_08', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_YISHI'), 'tropes': ('TR_MONI', 'TR_SHENGJI'), 'desc': '借助人生模拟器反复推演避坑，稳健突破升级'},
    {'id': 'P_M_XH_09', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_QIHUAN', 'AT_GAOWU', 'AT_MOSHI', 'AT_YOUXI'), 'tropes': ('TR_SHENGJI', 'TR_TIANFU'), 'desc': '觉醒独特/隐藏天赋词条，围绕天赋花式开发与境界升级双线暴涨'},
    {'id': 'P_M_XH_10', 'channel': 'male', 'match_any': ('AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_YISHI', 'AT_DONGFANG_XH'), 'tropes': ('TR_XUEMAI', 'TR_NIXI'), 'desc': '微末出身激活潜藏血脉返祖蜕变，凭血脉神通与身世暗线一路逆袭'},
    # --- 男频 · 仙侠 ---
    {'id': 'P_M_XX_01', 'channel': 'male', 'match_any': ('AT_XIANXIA', 'AT_GUDIAN_XX'), 'tropes': ('TR_FANREN', 'TR_NIXI', 'TR_SHENGJI'), 'desc': '伪灵根微末出身，步步为营智斗求存、逆袭破境飞升'},
    {'id': 'P_M_XX_02', 'channel': 'male', 'match_any': ('AT_XIANXIA', 'AT_GUDIAN_XX'), 'tropes': ('TR_FANREN', 'TR_GOUDAO'), 'desc': '底牌深藏、稳健苟道长生、绝不轻易涉险'},
    {'id': 'P_M_XX_03', 'channel': 'male', 'match_any': ('AT_XIANXIA', 'AT_GUDIAN_XX'), 'tropes': ('TR_ZONGMEN', 'TR_JINGYING'), 'desc': '开山立派、经营灵脉丹坊与宗门晋升之路'},
    {'id': 'P_M_XX_04', 'channel': 'male', 'match_any': ('AT_XIANXIA', 'AT_GUDIAN_XX'), 'tropes': ('TR_JIAZU', 'TR_ZHONGTIAN'), 'desc': '修仙家族百代经营、灵田种药与族运博弈'},
    {'id': 'P_M_XX_05', 'channel': 'male', 'match_any': ('AT_XIANXIA', 'AT_XITONG'), 'tropes': ('TR_QIANDAO', 'TR_WUDI'), 'desc': '洞府/禁地长期签到积攒修为，出山即无敌'},
    # --- 男频 · 古代 / 历史 / 战争 ---
    {'id': 'P_M_LS_01', 'channel': 'male', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_ZHANZHENG', 'AT_JIAKONG'), 'tropes': ('TR_ZHENGBA', 'TR_JIJIAN'), 'desc': '乱世起兵结合城池军工基建，逐鹿天下'},
    {'id': 'P_M_LS_02', 'channel': 'male', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG'), 'tropes': ('TR_ZHONGTIAN', 'TR_QUANMOU'), 'desc': '改良农工攒家底，同时周旋朝堂权谋'},
    {'id': 'P_M_LS_03', 'channel': 'male', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG'), 'tropes': ('TR_KEJU', 'TR_QUANMOU'), 'desc': '寒门科举入仕、地方治理与朝局博弈'},
    {'id': 'P_M_LS_04', 'channel': 'male', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG'), 'tropes': ('TR_JINGSHANG', 'TR_ZHONGTIAN'), 'desc': '现代商业与手工业知识降维经商种田致富'},
    # --- 男频 · 都市 / 科幻 / 末世 / 悬疑 ---
    {'id': 'P_M_DS_01', 'channel': 'male', 'match_any': ('AT_DUSHI', 'AT_ZHICHANG', 'AT_NIANDAI'), 'tropes': ('TR_SHANGZHAN', 'TR_NIXI'), 'desc': '重生或低谷创业、资本商战与产业逆袭'},
    {'id': 'P_M_DS_02', 'channel': 'male', 'match_any': ('AT_DUSHI', 'AT_XITONG'), 'tropes': ('TR_XITONG', 'TR_SHENHAO'), 'desc': '神豪返现系统加持，花钱变强与阶层跃升'},
    {'id': 'P_M_DS_03', 'channel': 'male', 'match_any': ('AT_DUSHI', 'AT_HAOMEN'), 'tropes': ('TR_ZHUIXU', 'TR_NIXI'), 'desc': '入赘受尽冷眼后亮出真实底牌，强势翻盘'},
    {'id': 'P_M_DS_04', 'channel': 'male', 'match_any': ('AT_DUSHI',), 'tropes': ('TR_SHENYI', 'TR_JIANBAO'), 'desc': '绝世医术叠加古玩鉴宝捡漏，打通人脉财富'},
    {'id': 'P_M_DS_05', 'channel': 'male', 'match_any': ('AT_DUSHI', 'AT_NIANDAI'), 'tropes': ('TR_NAIBA', 'TR_JINGYING'), 'desc': '温馨带娃日常结合开店经营，反差解压'},
    {'id': 'P_M_MS_01', 'channel': 'male', 'match_any': ('AT_MOSHI', 'AT_KEHUAN'), 'tropes': ('TR_TUNHUO', 'TR_JIJIAN'), 'desc': '末世提前囤货建安全屋，领地基建求生'},
    {'id': 'P_M_MS_02', 'channel': 'male', 'match_any': ('AT_MOSHI', 'AT_KEHUAN', 'AT_SAIBO'), 'tropes': ('TR_SHENGJI', 'TR_WUXIAN'), 'desc': '灾变/副本生死试炼，步步升级强化'},
    {'id': 'P_M_XY_01', 'channel': 'male', 'match_any': ('AT_XUANYI', 'AT_TUILI', 'AT_LINGYI', 'AT_KONGBU'), 'tropes': ('TR_TANAN', 'TR_GUITAN'), 'desc': '规则怪谈与逻辑探案双核推进，层层反转'},
    # --- 女频 · 都市 / 言情 / 奇幻 ---
    {'id': 'P_F_MD_01', 'channel': 'female', 'match_any': ('AT_YANQING', 'AT_DUSHI', 'AT_QIHUAN', 'AT_YULEQUAN', 'AT_HAOMEN'), 'tropes': ('TR_DANVZHU', 'TR_TUANCHONG'), 'desc': '清醒独立大女主气场全开，全员偏爱护短团宠'},
    {'id': 'P_F_MD_02', 'channel': 'female', 'match_any': ('AT_YANQING', 'AT_DUSHI', 'AT_HAOMEN'), 'tropes': ('TR_XIANHUN', 'TR_TIANCHONG'), 'desc': '协议/联姻开局，高张力相处与先婚后爱甜宠'},
    {'id': 'P_F_MD_03', 'channel': 'female', 'match_any': ('AT_YANQING', 'AT_DUSHI', 'AT_HAOMEN', 'AT_YULEQUAN'), 'tropes': ('TR_MAJIA', 'TR_NUEZHA'), 'desc': '女主暗藏多重顶级大佬马甲，掉马反杀狠狠虐渣'},
    {'id': 'P_F_MD_04', 'channel': 'female', 'match_any': ('AT_YANQING', 'AT_DUSHI', 'AT_HAOMEN'), 'tropes': ('TR_QIANJIN', 'TR_TUANCHONG', 'TR_NUEZHA'), 'desc': '真千金回归被团宠护短，步步反击假千金与偏心家人'},
    {'id': 'P_F_MD_05', 'channel': 'female', 'match_any': ('AT_YANQING', 'AT_DUSHI', 'AT_XIAOYUAN', 'AT_YULEQUAN'), 'tropes': ('TR_POJING', 'TR_HUOZANG'), 'desc': '旧情重逢叠加男主追妻火葬场，拉扯感极强'},
    {'id': 'P_F_MD_06', 'channel': 'female', 'match_any': ('AT_YANQING', 'AT_NIANDAI', 'AT_DUSHI'), 'tropes': ('TR_JINGSHANG', 'TR_MENGBAO'), 'desc': '年代/现代经商发家致富与软萌萌宝助攻日常'},
    # --- 女频 · 古代 / 历史 / 穿越 ---
    {'id': 'P_F_GD_01', 'channel': 'female', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_YANQING'), 'tropes': ('TR_ZHAIDOU', 'TR_JINGSHANG'), 'desc': '高门宅斗立威与掌家经商攒私产双线齐飞'},
    {'id': 'P_F_GD_02', 'channel': 'female', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_GONGTING', 'AT_JIAKONG'), 'tropes': ('TR_DANVZHU', 'TR_QUANMOU'), 'desc': '女主入局朝堂权谋，智斗布局掌控全局'},
    {'id': 'P_F_GD_03', 'channel': 'female', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_GONGTING'), 'tropes': ('TR_GONGDOU', 'TR_NUEZHA'), 'desc': '深宫步步为营、借势反杀与位份攀升'},
    {'id': 'P_F_GD_04', 'channel': 'female', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG'), 'tropes': ('TR_ZHONGTIAN', 'TR_JINGSHANG', 'TR_MENGBAO'), 'desc': '穿越古代种田发家、斗极品亲戚与萌宝日常'},
    {'id': 'P_F_GD_05', 'channel': 'female', 'match_any': ('AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_YANQING'), 'tropes': ('TR_XIANHUN', 'TR_ZHAIDOU'), 'desc': '赐婚/替嫁高门，夫妻联手宅斗渐生情愫'},
    # --- 女频 · 玄幻 / 仙侠 / 末世 / 悬疑 ---
    {'id': 'P_F_XX_01', 'channel': 'female', 'match_any': ('AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_GUDIAN_XX'), 'tropes': ('TR_DANVZHU', 'TR_SHENGJI', 'TR_NIXI'), 'desc': '女强修仙/玄幻打怪升级逆袭，不依附男主独立登峰'},
    {'id': 'P_F_XX_02', 'channel': 'female', 'match_any': ('AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN'), 'tropes': ('TR_TUANCHONG', 'TR_ZONGMEN'), 'desc': '全宗门上下护短团宠小师妹，轻松成长与师门羁绊'},
    {'id': 'P_F_MS_01', 'channel': 'female', 'match_any': ('AT_MOSHI', 'AT_KEHUAN', 'AT_XINGJI'), 'tropes': ('TR_TUNHUO', 'TR_DANVZHU', 'TR_JIJIAN'), 'desc': '女频末世空间囤货、清醒建基地生存'},
    {'id': 'P_F_XY_01', 'channel': 'female', 'match_any': ('AT_XUANYI', 'AT_TUILI', 'AT_LINGYI'), 'tropes': ('TR_TANAN', 'TR_TIANCHONG'), 'desc': '悬疑探案单元剧叠加男女主并肩查案甜宠'},
)

COMBO_SCHEMA = '''
CREATE TABLE IF NOT EXISTS combo_profiles (
 id TEXT PRIMARY KEY,
 channel TEXT NOT NULL CHECK(channel IN ('male','female')),
 main_type TEXT NOT NULL,
 sub_types_json TEXT NOT NULL DEFAULT '[]',
 tropes_json TEXT NOT NULL DEFAULT '[]',
 label TEXT NOT NULL DEFAULT '',
 legacy_type_ids_json TEXT NOT NULL DEFAULT '[]',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS combo_profiles_channel_idx ON combo_profiles(channel, main_type);
'''

_COMBO_TAGGED_TABLES: tuple[str, ...] = (
    'production_methods',
    'craft_technique_cards',
    'character_atlas_entries',
    'attitude_expression_cards',
    'expression_craft_cards',
    'verified_corpus_excerpts',
    'craft_fingerprints',
    'voice_fingerprints',
    'reverse_issue_clusters',
    'reverse_gap_reports',
    'book_deconstruct_artifacts',
)


def ensure_combo_tables(conn: sqlite3.Connection) -> None:
    """Safely create `combo_profiles` and add `combo_id` columns to asset tables (idempotent)."""
    conn.executescript(COMBO_SCHEMA)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if 'staging_books' in tables:
        cols = {r[1] for r in conn.execute('PRAGMA table_info(staging_books)').fetchall()}
        if 'combo_id' not in cols:
            conn.execute("ALTER TABLE staging_books ADD COLUMN combo_id TEXT NOT NULL DEFAULT ''")
        if 'combo_profile_json' not in cols:
            conn.execute("ALTER TABLE staging_books ADD COLUMN combo_profile_json TEXT NOT NULL DEFAULT '{}'")
    for tbl in _COMBO_TAGGED_TABLES:
        if tbl in tables:
            cols = {r[1] for r in conn.execute(f'PRAGMA table_info({tbl})').fetchall()}
            if 'combo_id' not in cols:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN combo_id TEXT NOT NULL DEFAULT ''")


def are_types_compatible(type_a: str, type_b: str) -> bool:
    if not type_a or not type_b or type_a == type_b:
        return False
    return frozenset((type_a, type_b)) not in _INCOMPATIBLE_SET


def list_main_types_for_channel(channel: str) -> list[dict[str, Any]]:
    ch = 'female' if str(channel).strip().lower() == 'female' else 'male'
    rows = [t for t in ATOMIC_TYPES if t['as_main'] and ch in t['channels']]
    # Put channel-primary types first (e.g. 言情/古代/都市 first for female; 玄幻/仙侠/都市/历史 first for male)
    rows.sort(key=lambda t: (0 if t['channels'][0] == ch else 1, 0 if t['kind'] == 'genre' else 1))
    return rows


def filter_sub_types(
    channel: str,
    main_type: str,
    picked_subs: list[str] | tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """Return atomic sub-types compatible with `(channel, main_type, picked_subs)` — excluding incompatible items."""
    ch = 'female' if str(channel).strip().lower() == 'female' else 'male'
    if not main_type or main_type not in ATOMIC_TYPE_MAP:
        return []
    selected = [main_type, *(s for s in picked_subs if s and s in ATOMIC_TYPE_MAP)]
    sel_set = set(selected)
    out: list[dict[str, Any]] = []
    for t in ATOMIC_TYPES:
        tid = t['id']
        if tid in sel_set:
            continue
        if ch not in t['channels']:
            continue
        if not all(are_types_compatible(tid, existing) for existing in selected):
            continue
        req = _SETTING_REQUIRES_ANY.get(tid)
        if req and not (sel_set & set(req)):
            continue
        out.append(t)
    # Sort: setting/premise matching this main genre first, then valid cross-genre fusions
    kind_rank = {'setting': 0, 'premise': 1, 'genre': 2}
    out.sort(key=lambda t: (kind_rank.get(t['kind'], 3), 0 if t['channels'][0] == ch else 1))
    return out


def _effective_eras(type_ids: list[str]) -> set[str]:
    eras = {ATOMIC_TYPE_MAP[t]['era'] for t in type_ids if t in ATOMIC_TYPE_MAP and ATOMIC_TYPE_MAP[t]['era'] != 'any'}
    if not eras:
        return {'fantasy', 'ancient', 'modern', 'scifi'}
    return eras


def filter_tropes_and_combos(
    channel: str,
    main_type: str,
    sub_types: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Return strictly filtered eligible tropes + recommended multi-trope combos for `(channel, main_type, sub_types)`."""
    ch = 'female' if str(channel).strip().lower() == 'female' else 'male'
    picked = [t for t in [main_type, *sub_types] if t and t in ATOMIC_TYPE_MAP]
    picked_set = set(picked)
    eras = _effective_eras(picked)

    eligible_tropes: list[dict[str, Any]] = []
    for tr in TROPES:
        if ch not in tr['channels']:
            continue
        if picked_set & set(tr.get('exclude_types') or ()):
            continue
        req_any = tr.get('require_any')
        if req_any:
            if not (picked_set & set(req_any)):
                continue
        else:
            tr_eras = set(tr.get('eras') or ())
            if tr_eras and not (eras & tr_eras):
                continue
        eligible_tropes.append(tr)

    eligible_ids = {tr['id'] for tr in eligible_tropes}
    recommended_combos: list[dict[str, Any]] = []
    for preset in CURATED_TROPE_COMBOS:
        if preset['channel'] != ch:
            continue
        if not all(tid in eligible_ids for tid in preset['tropes']):
            continue
        match_set = set(preset['match_any'])
        overlap = len(picked_set & match_set)
        if overlap == 0:
            continue
        trope_names = [TROPE_MAP[tid]['name'] for tid in preset['tropes']]
        recommended_combos.append({
            'preset_id': preset['id'],
            'tropes': list(preset['tropes']),
            'trope_names': trope_names,
            'title': ' / '.join(trope_names),
            'desc': preset['desc'],
            'match_score': overlap,
        })
    recommended_combos.sort(key=lambda x: (-x['match_score'], x['preset_id']))
    return {
        'eligible_tropes': eligible_tropes,
        'recommended_combos': recommended_combos,
    }


def combo_to_legacy_type_ids(
    main_type: str,
    sub_types: list[str] | tuple[str, ...] = (),
    *,
    channel: str = 'male',
) -> list[str]:
    """Map atomic types to closest legacy `GENRE_*` IDs purely for legacy structural/voice validators (NEVER material borrowing)."""
    out: list[str] = []
    for tid in [main_type, *sub_types]:
        info = ATOMIC_TYPE_MAP.get(tid)
        leg = info.get('legacy_genre_id') if info else ''
        if leg and leg not in out:
            out.append(leg)
    if not out:
        out.append('GENRE_YANQING' if str(channel or '').strip().lower() == 'female' else 'GENRE_XUANHUAN')
    return out[:4]


def normalize_combo_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a 5-layer combo spec into its deterministic canonical `combo_id` & display label."""
    if not isinstance(spec, dict):
        raise ValueError('组合配置必须是 JSON 对象')
    channel = str(spec.get('channel') or 'male').strip().lower()
    if channel not in CHANNEL_MAP:
        raise ValueError('频道仅支持 male（男频）或 female（女频）')
    main_type = str(spec.get('main_type') or '').strip()
    if main_type not in ATOMIC_TYPE_MAP:
        raise ValueError(f'无效的主类型：{main_type or "未选择"}')

    raw_subs = spec.get('sub_types') or []
    if isinstance(raw_subs, str):
        raw_subs = [x.strip() for x in raw_subs.split(',') if x.strip()]
    sub_types: list[str] = []
    for s in raw_subs:
        sid = str(s).strip()
        if not sid or sid == main_type or sid in sub_types:
            continue
        if sid not in ATOMIC_TYPE_MAP:
            raise ValueError(f'无效的子类型：{sid}')
        if not all(are_types_compatible(sid, prev) for prev in [main_type, *sub_types]):
            raise ValueError(f'类型搭配冲突：{ATOMIC_TYPE_MAP[sid]["name"]} 与已选类型不兼容')
        sub_types.append(sid)
        if len(sub_types) >= 2:
            break

    raw_tropes = spec.get('tropes') or []
    if isinstance(raw_tropes, str):
        raw_tropes = [x.strip() for x in raw_tropes.split(',') if x.strip()]
    picked_type_set = {main_type, *sub_types}
    tropes: list[str] = []
    for tr in raw_tropes:
        tid = str(tr).strip()
        if not tid or tid in tropes:
            continue
        if tid not in TROPE_MAP:
            raise ValueError(f'无效的流派：{tid}')
        tinfo = TROPE_MAP[tid]
        if channel not in tinfo['channels']:
            raise ValueError(f'流派「{tinfo["name"]}」不适用于{CHANNEL_MAP[channel]["name"]}频道')
        if picked_type_set & set(tinfo.get('exclude_types') or ()):
            raise ValueError(f'流派「{tinfo["name"]}」与所选类型冲突，无法混搭')
        tropes.append(tid)
        if len(tropes) >= 4:
            break
    if not tropes:
        raise ValueError('请至少选择 1 个流派（推荐选择 2~3 个流派组成完整流派组合）')

    # Order-independent canonical key for sub_types & tropes so permutation order never splits the same combo!
    canon_subs = sorted(sub_types)
    canon_tropes = sorted(tropes)
    key_material = f'{channel}|{main_type}|{",".join(canon_subs)}|{",".join(canon_tropes)}'
    combo_id = 'cm_' + hashlib.sha256(key_material.encode('utf-8')).hexdigest()[:12]

    ch_name = CHANNEL_MAP[channel]['name']
    type_names = [ATOMIC_TYPE_MAP[main_type]['name'], *(ATOMIC_TYPE_MAP[s]['name'] for s in canon_subs)]
    trope_names = [TROPE_MAP[t]['name'] for t in canon_tropes]
    label = f"{ch_name} › {' + '.join(type_names)} › {' / '.join(trope_names)}"

    return {
        'id': combo_id,
        'channel': channel,
        'channel_name': ch_name,
        'main_type': main_type,
        'main_type_name': ATOMIC_TYPE_MAP[main_type]['name'],
        'sub_types': canon_subs,
        'sub_type_names': [ATOMIC_TYPE_MAP[s]['name'] for s in canon_subs],
        'tropes': canon_tropes,
        'trope_names': [TROPE_MAP[t]['name'] for t in canon_tropes],
        'label': label,
        'legacy_type_ids': combo_to_legacy_type_ids(main_type, canon_subs, channel=channel),
    }


def upsert_combo_profile(conn: sqlite3.Connection, spec: dict[str, Any]) -> dict[str, Any]:
    ensure_combo_tables(conn)
    norm = normalize_combo_spec(spec)
    now = timestamp()
    conn.execute(
        '''
        INSERT INTO combo_profiles(id, channel, main_type, sub_types_json, tropes_json, label, legacy_type_ids_json, created_at, updated_at)
        VALUES(?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
          label=excluded.label,
          legacy_type_ids_json=excluded.legacy_type_ids_json,
          updated_at=excluded.updated_at
        ''',
        (
            norm['id'], norm['channel'], norm['main_type'],
            encode(norm['sub_types']), encode(norm['tropes']),
            norm['label'], encode(norm['legacy_type_ids']),
            now, now,
        ),
    )
    return norm


def _profile_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    sub_types = json.loads(row['sub_types_json'] or '[]')
    tropes = json.loads(row['tropes_json'] or '[]')
    ch = row['channel']
    main_type = row['main_type']
    return {
        'id': row['id'],
        'channel': ch,
        'channel_name': CHANNEL_MAP.get(ch, {}).get('name', ch),
        'main_type': main_type,
        'main_type_name': ATOMIC_TYPE_MAP.get(main_type, {}).get('name', main_type),
        'sub_types': sub_types,
        'sub_type_names': [ATOMIC_TYPE_MAP.get(s, {}).get('name', s) for s in sub_types],
        'tropes': tropes,
        'trope_names': [TROPE_MAP.get(t, {}).get('name', t) for t in tropes],
        'label': row['label'],
        'legacy_type_ids': json.loads(row['legacy_type_ids_json'] or '[]'),
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def get_combo_bound_assets(conn: sqlite3.Connection, combo_id: str, *, include_items: bool = True) -> dict[str, Any]:
    """STRICT EXACT-MATCH lookup for a single `combo_id` — ZERO borrowing from parent genres or sibling combos!"""
    ensure_combo_tables(conn)
    cid = str(combo_id or '').strip()
    if not cid:
        return _empty_bound_assets('')
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

    books: list[dict[str, Any]] = []
    if 'staging_books' in tables:
        for r in conn.execute(
            "SELECT id, title, words, status FROM staging_books WHERE combo_id=? AND status!='rejected' ORDER BY updated_at DESC",
            (cid,),
        ).fetchall():
            books.append(dict(r))

    methods: list[dict[str, Any]] = []
    if {'production_methods', 'production_method_versions'} <= tables:
        for r in conn.execute(
            '''SELECT m.id, m.approved_version, v.body_json FROM production_methods m
               JOIN production_method_versions v ON v.method_id=m.id AND v.version=m.approved_version
               WHERE m.approved_version IS NOT NULL AND m.combo_id=?
               ORDER BY m.updated_at DESC''',
            (cid,),
        ).fetchall():
            b = json.loads(r['body_json'] or '{}')
            methods.append({
                'id': r['id'],
                'version': r['approved_version'],
                'title': b.get('title') or r['id'],
                'applicability': list(b.get('applicability') or ())[:2],
                'stages': sorted({o['stage'] for o in (b.get('outputs') or ()) if isinstance(o, dict) and o.get('stage')}),
            })

    techniques: list[dict[str, Any]] = []
    tech_total = 0
    if 'craft_technique_cards' in tables:
        tech_total = int(conn.execute(
            "SELECT count(*) FROM craft_technique_cards WHERE status='approved' AND combo_id=? AND source_kind NOT IN ('builtin_genre_seed','verified_excerpt')",
            (cid,),
        ).fetchone()[0])
        if include_items:
            for r in conn.execute(
                "SELECT id, title, craft_dimension, scene_slot, source_kind, target_steps_json, pattern_text, boundary_text FROM craft_technique_cards "
                "WHERE status='approved' AND combo_id=? AND source_kind NOT IN ('builtin_genre_seed','verified_excerpt') "
                "ORDER BY updated_at DESC LIMIT 20",
                (cid,),
            ).fetchall():
                techniques.append({
                    'id': r['id'], 'title': r['title'], 'dimension': r['craft_dimension'],
                    'scene_slot': r['scene_slot'], 'source_kind': r['source_kind'],
                    'target_steps': json.loads(r['target_steps_json'] or '[]'),
                    'pattern_text': str(r['pattern_text'] or '')[:160],
                    'boundary_text': str(r['boundary_text'] or '')[:160],
                })

    atlas_cards: list[dict[str, Any]] = []
    atlas_total = 0
    if 'character_atlas_entries' in tables:
        atlas_total = int(conn.execute(
            "SELECT count(*) FROM character_atlas_entries WHERE status='approved' AND combo_id=?",
            (cid,),
        ).fetchone()[0])
        if include_items:
            for r in conn.execute(
                "SELECT id, title, role_function, leverage_root, shift_trigger_and_action FROM character_atlas_entries "
                "WHERE status='approved' AND combo_id=? ORDER BY updated_at DESC LIMIT 16",
                (cid,),
            ).fetchall():
                atlas_cards.append(dict(r))

    attitude_cards: list[dict[str, Any]] = []
    att_total = 0
    if 'attitude_expression_cards' in tables:
        att_total = int(conn.execute(
            "SELECT count(*) FROM attitude_expression_cards WHERE status='approved' AND combo_id=?",
            (cid,),
        ).fetchone()[0])
        if include_items:
            for r in conn.execute(
                "SELECT id, name, lineage, dialogue_channel, action_channel FROM attitude_expression_cards "
                "WHERE status='approved' AND combo_id=? ORDER BY updated_at DESC LIMIT 16",
                (cid,),
            ).fetchall():
                attitude_cards.append(dict(r))

    expression_cards: list[dict[str, Any]] = []
    expr_total = 0
    if 'expression_craft_cards' in tables:
        expr_total = int(conn.execute(
            "SELECT count(*) FROM expression_craft_cards WHERE status='approved' AND combo_id=?",
            (cid,),
        ).fetchone()[0])
        if include_items:
            for r in conn.execute(
                "SELECT id, title, category, before_ai, after_craft, why_better FROM expression_craft_cards "
                "WHERE status='approved' AND combo_id=? ORDER BY updated_at DESC LIMIT 16",
                (cid,),
            ).fetchall():
                expression_cards.append(dict(r))

    excerpt_total = 0
    excerpts: list[dict[str, Any]] = []
    if 'verified_corpus_excerpts' in tables:
        excerpt_total = int(conn.execute(
            "SELECT count(*) FROM verified_corpus_excerpts WHERE status IN ('verified','approved') AND combo_id=?",
            (cid,),
        ).fetchone()[0])
        if include_items:
            for r in conn.execute(
                "SELECT id, scene_function, learn_what, substr(excerpt_text,1,160) AS preview FROM verified_corpus_excerpts "
                "WHERE status IN ('verified','approved') AND combo_id=? ORDER BY created_at DESC LIMIT 10",
                (cid,),
            ).fetchall():
                excerpts.append(dict(r))

    fp_total = 0
    fingerprints: list[dict[str, Any]] = []
    if 'craft_fingerprints' in tables:
        for r in conn.execute(
            "SELECT id, domain, title FROM craft_fingerprints WHERE status='approved' AND combo_id=?",
            (cid,),
        ).fetchall():
            fingerprints.append(dict(r))
    if 'voice_fingerprints' in tables:
        for r in conn.execute(
            "SELECT id, title FROM voice_fingerprints WHERE status='approved' AND combo_id=?",
            (cid,),
        ).fetchall():
            fingerprints.append({'id': r['id'], 'domain': 'voice', 'title': r['title']})
    fp_total = len(fingerprints)

    concept_knowledge: dict[str, Any] = {
        'has_concepts': False,
        'public_canon_reusables': [],
        'item_mechanics': [],
        'power_factions': [],
        'role_archetypes': [],
        'anti_drift_cues': [],
        'prompt_summary': '',
    }
    concept_count = 0
    if 'type_concept_knowledge' in tables:
        crow = conn.execute('SELECT * FROM type_concept_knowledge WHERE type_id=?', (cid,)).fetchone()
        if crow:
            pub_c = json.loads(crow['public_canon_json'] or '[]')
            item_c = json.loads(crow['item_mechanics_json'] or '[]')
            pow_c = json.loads(crow['power_factions_json'] or '[]')
            role_c = json.loads(crow['role_archetypes_json'] or '[]')
            anti_c = json.loads(crow['anti_drift_cues_json'] or '[]')
            concept_count = len(pub_c) + len(item_c) + len(pow_c) + len(role_c) + len(anti_c)
            concept_knowledge = {
                'has_concepts': concept_count > 0,
                'public_canon_reusables': pub_c if include_items else pub_c[:3],
                'item_mechanics': item_c if include_items else item_c[:3],
                'power_factions': pow_c if include_items else pow_c[:3],
                'role_archetypes': role_c if include_items else role_c[:3],
                'anti_drift_cues': anti_c if include_items else anti_c[:3],
                'prompt_summary': str(crow['prompt_summary'] or '') if include_items else str(crow['prompt_summary'] or '')[:240],
                'version': int(crow['version'] or 1),
            }

    card_total = atlas_total + att_total + expr_total
    total_assets = len(methods) + tech_total + card_total + excerpt_total + fp_total
    counts = {
        'books': len(books),
        'methods': len(methods),
        'techniques': tech_total,
        'atlas': atlas_total,
        'attitudes': att_total,
        'expressions': expr_total,
        'cards': card_total,
        'excerpts': excerpt_total,
        'fingerprints': fp_total,
        'concepts': concept_count,
    }
    has_any = (total_assets > 0) or (concept_count > 0)
    return {
        'combo_id': cid,
        'has_assets': has_any,
        'has_exact_materials': has_any,
        'strict_zero_borrowing': True,
        'counts': counts,
        'total_assets': total_assets,
        'book_count': len(books),
        'method_count': len(methods),
        'technique_count': tech_total,
        'atlas_count': atlas_total,
        'attitude_count': att_total,
        'expression_count': expr_total,
        'card_count': card_total,
        'excerpt_count': excerpt_total,
        'fingerprint_count': fp_total,
        'concept_count': concept_count,
        'total_asset_count': total_assets,
        'books': books if include_items else [],
        'methods': methods if include_items else [],
        'techniques': techniques,
        'atlas': atlas_cards,
        'atlas_cards': atlas_cards,
        'attitudes': attitude_cards,
        'attitude_cards': attitude_cards,
        'expressions': expression_cards,
        'expression_cards': expression_cards,
        'excerpts': excerpts,
        'fingerprints': fingerprints if include_items else [],
        'concept_knowledge': concept_knowledge,
    }


def _empty_bound_assets(combo_id: str) -> dict[str, Any]:
    return {
        'combo_id': combo_id,
        'has_assets': False,
        'has_exact_materials': False,
        'strict_zero_borrowing': True,
        'counts': {
            'books': 0, 'methods': 0, 'techniques': 0,
            'atlas': 0, 'attitudes': 0, 'expressions': 0,
            'cards': 0, 'excerpts': 0, 'fingerprints': 0, 'concepts': 0,
        },
        'total_assets': 0,
        'book_count': 0, 'method_count': 0, 'technique_count': 0,
        'atlas_count': 0, 'attitude_count': 0, 'expression_count': 0, 'card_count': 0,
        'excerpt_count': 0, 'fingerprint_count': 0, 'concept_count': 0, 'total_asset_count': 0,
        'books': [], 'methods': [], 'techniques': [],
        'atlas': [], 'atlas_cards': [],
        'attitudes': [], 'attitude_cards': [],
        'expressions': [], 'expression_cards': [],
        'excerpts': [], 'fingerprints': [],
        'concept_knowledge': {
            'has_concepts': False,
            'public_canon_reusables': [],
            'item_mechanics': [],
            'power_factions': [],
            'role_archetypes': [],
            'anti_drift_cues': [],
            'prompt_summary': '',
        },
    }


def _match_curated_desc(
    channel: str,
    main_type: str,
    sub_types: list[str] | tuple[str, ...],
    tropes: list[str] | tuple[str, ...],
) -> str:
    """Return a concise human-readable description for a combo from curated presets or trope metadata."""
    tset = set(tropes or ())
    picked = {main_type, *(sub_types or ())}
    best_desc = ''
    best_score = -1
    for preset in CURATED_TROPE_COMBOS:
        if preset['channel'] != channel:
            continue
        if set(preset['tropes']) == tset:
            overlap = len(picked & set(preset['match_any']))
            if overlap > best_score:
                best_score = overlap
                best_desc = str(preset.get('desc') or '')
    if best_desc:
        return best_desc
    descs = [str(TROPE_MAP[tid].get('desc') or '').strip() for tid in (tropes or ()) if tid in TROPE_MAP]
    if descs:
        return '；'.join(d for d in descs[:2] if d)[:72]
    return ''


def curated_catalog_specs(channel: str = '') -> list[dict[str, Any]]:
    """Build normalized standard combo specs from `CURATED_TROPE_COMBOS` for the combo-list catalog."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, preset in enumerate(CURATED_TROPE_COMBOS):
        ch = preset['channel']
        if channel in CHANNEL_MAP and ch != channel:
            continue
        main_type = ''
        for cand in preset['match_any']:
            info = ATOMIC_TYPE_MAP.get(cand)
            if info and info.get('as_main') and ch in info.get('channels', ()):
                main_type = cand
                break
        if not main_type:
            continue
        try:
            spec = normalize_combo_spec({
                'channel': ch,
                'main_type': main_type,
                'sub_types': [],
                'tropes': list(preset['tropes']),
            })
        except ValueError:
            continue
        if spec['id'] in seen:
            continue
        seen.add(spec['id'])
        spec['preset_id'] = preset['id']
        spec['desc'] = str(preset.get('desc') or '')
        spec['is_catalog'] = True
        spec['_catalog_order'] = idx
        out.append(spec)
    return out


def list_combo_profiles(conn: sqlite3.Connection, *, channel: str = '') -> list[dict[str, Any]]:
    ensure_combo_tables(conn)
    if channel in CHANNEL_MAP:
        rows = conn.execute('SELECT * FROM combo_profiles WHERE channel=? ORDER BY updated_at DESC', (channel,)).fetchall()
    else:
        rows = conn.execute('SELECT * FROM combo_profiles ORDER BY channel, updated_at DESC').fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        p = _profile_row_to_dict(r)
        bound = get_combo_bound_assets(conn, p['id'], include_items=False)
        p['assets'] = bound
        p['has_assets'] = bound['has_assets']
        p['total_assets'] = bound['total_assets']
        p['counts'] = bound['counts']
        p['desc'] = _match_curated_desc(p['channel'], p['main_type'], p['sub_types'], p['tropes'])
        p['in_db'] = True
        out.append(p)
    out.sort(key=lambda x: (-x['total_assets'], x['label']))
    return out


def list_combo_catalog(conn: sqlite3.Connection, *, channel: str = '') -> list[dict[str, Any]]:
    """Unified product combo list: merges all DB-persisted combos with all standard curated catalog combos."""
    db_items = list_combo_profiles(conn, channel=channel)
    by_id: dict[str, dict[str, Any]] = {}
    for item in db_items:
        item['in_db'] = True
        item['is_catalog'] = False
        by_id[item['id']] = item

    catalog_items = curated_catalog_specs(channel=channel)
    for spec in catalog_items:
        cid = spec['id']
        if cid in by_id:
            by_id[cid]['is_catalog'] = True
            by_id[cid]['preset_id'] = spec['preset_id']
            if not by_id[cid].get('desc'):
                by_id[cid]['desc'] = spec['desc']
            by_id[cid]['_catalog_order'] = spec['_catalog_order']
            continue
        bound = _empty_bound_assets(cid)
        entry = {
            **spec,
            'assets': bound,
            'has_assets': False,
            'total_assets': 0,
            'counts': bound['counts'],
            'in_db': False,
            'is_catalog': True,
        }
        by_id[cid] = entry

    merged = list(by_id.values())
    merged.sort(key=lambda x: (
        not bool(x.get('has_assets')),
        -int(x.get('total_assets') or 0),
        not bool(x.get('in_db')),
        int(x.get('_catalog_order', 9999)),
        str(x.get('label') or ''),
    ))
    return merged


def get_combo_profile_detail(conn: sqlite3.Connection, combo_id: str) -> dict[str, Any]:
    ensure_combo_tables(conn)
    row = conn.execute('SELECT * FROM combo_profiles WHERE id=?', (combo_id,)).fetchone()
    if not row:
        matched = next((s for s in curated_catalog_specs() if s['id'] == combo_id), None)
        if not matched:
            raise FileNotFoundError('精准流派组合方案不存在')
        upsert_combo_profile(conn, matched)
        row = conn.execute('SELECT * FROM combo_profiles WHERE id=?', (combo_id,)).fetchone()
        if not row:
            raise FileNotFoundError('精准流派组合方案不存在')
    p = _profile_row_to_dict(row)
    bound = get_combo_bound_assets(conn, combo_id, include_items=True)
    p['assets'] = bound
    p['has_assets'] = bound['has_assets']
    p['total_assets'] = bound['total_assets']
    p['counts'] = bound['counts']
    p['desc'] = _match_curated_desc(p['channel'], p['main_type'], p['sub_types'], p['tropes'])
    return p


def taxonomy_payload(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Full cascading taxonomy spec + existing populated combo profiles grouped by channel."""
    profiles = list_combo_profiles(conn) if conn is not None else []
    return {
        'channels': list(CHANNELS),
        'atomic_types': list(ATOMIC_TYPES),
        'tropes': list(TROPES),
        'curated_combos': list(CURATED_TROPE_COMBOS),
        'profiles': profiles,
        'profiles_by_channel': {
            'male': [p for p in profiles if p['channel'] == 'male'],
            'female': [p for p in profiles if p['channel'] == 'female'],
        },
    }


# --- Deterministic 0-Token Five-Layer Combo Classifier for Decomposition ---

_FEMALE_CHANNEL_TITLE_CUES: tuple[str, ...] = (
    '娇妻', '老公', '总裁', '夫人', '小姐', '嫡女', '庶女', '皇后', '嫔妃', '娘娘', '王妃',
    '女扮男装', '团宠', '萌宝', '妈咪', '甜宠', '火葬场', '狐狸精', '万人迷', '训狗',
    '女强', '大女主', '真千金', '假千金', '先婚后爱', '魅魔', '吃瓜', '替嫁', '豪门', '嫁',
    '宫斗', '宅斗', '虐渣', '小娇', '甜妻', '宠妻', '女尊', '师妹',
)
_MALE_CHANNEL_TITLE_CUES: tuple[str, ...] = (
    '修仙', '凡人', '神通', '大帝', '武神', '战神', '剑尊', '赘婿', '神豪', '奶爸',
    '神医', '鉴宝', '称帝', '争霸', '开局', '苟道', '模拟器', '无限', '御兽', '诸天',
    '高武', '仙族', '老祖', '宗门', '长生', '洪荒', '斗破', '吞噬', '遮天',
)
_FEMALE_BODY_CUES: tuple[str, ...] = (
    '老公', '总裁', '娘娘', '皇后', '嫡女', '庶女', '姨娘', '夫君', '殿下', '世子',
    '王爷', '老夫人', '夫人', '小姐', '萌宝', '妈咪', '离婚协议', '男主', '女主',
    '娇躯', '撒娇', '宠溺', '唇角', '耳尖微红', '后院', '后宫',
    '团宠', '狐狸精', '大女主', '女强', '甜宠', '虐渣', '真千金', '假千金',
    '先婚后爱', '追妻', '火葬场', '宅斗', '宫斗',
)
_MALE_BODY_CUES: tuple[str, ...] = (
    '灵根', '筑基', '金丹', '元婴', '灵石', '法宝', '储物袋', '宗门', '长老', '外门',
    '功法', '丹药', '神通', '斗气', '魂力', '武魂', '族长', '老祖', '兵法', '粮草',
    '起兵', '大军', '兄弟', '掌门', '师兄', '修炼', '秘境', '妖兽', '剑气',
)

_ATOMIC_TYPE_CUES: dict[str, tuple[str, ...]] = {
    'AT_XUANHUAN': ('玄幻', '神通', '斗气', '魂力', '武魂', '大帝', '天骄', '圣地', '血脉', '灵气', '秘境', '战力', '宗族'),
    'AT_XIANXIA': ('修仙', '仙侠', '凡人', '灵根', '筑基', '金丹', '元婴', '化神', '灵石', '飞升', '道友', '法器', '丹药', '修士', '修真'),
    'AT_QIHUAN': ('奇幻', '魔法', '魅魔', '狐狸精', '妖精', '精灵', '血族', '神明', '异能', '妖怪', '下山', '法术', '魔导师', '恶魔'),
    'AT_WUXIA': ('武侠', '江湖', '大侠', '内力', '轻功', '剑客', '门派', '镖局', '盟主', '秘籍'),
    'AT_DUSHI': ('都市', '公司', '员工', '手机', '微信', '地铁', '公寓', '酒吧', '豪车', '老板', '办公室', '医院', '警局', '写字楼'),
    'AT_YANQING': ('言情', '娇妻', '老公', '总裁', '甜宠', '心动', '吻', '恋爱', '结婚', '离婚', '联姻', '未婚夫', '禁欲', '训狗', '上瘾'),
    'AT_GUDAI': ('古代', '上朝', '皇帝', '陛下', '大臣', '京城', '府邸', '侯府', '王爷', '银子', '马车', '圣旨', '朝堂', '丞相', '婢女'),
    'AT_LISHI': ('历史', '大明', '大唐', '大宋', '汉末', '三国', '清朝', '皇上', '太守', '节度使', '科举', '奏折'),
    'AT_ZHANZHENG': ('战争', '大军', '攻城', '粮草', '沙场', '统帅', '敌军', '骑兵', '军营', '出征'),
    'AT_JUNSHI': ('特种兵', '军区', '战区', '连长', '狙击', '演习', '部队'),
    'AT_KEHUAN': ('科幻', '星舰', '机甲', '人工智能', '光年', '太空', '基因改造', '星际联邦'),
    'AT_MOSHI': ('末世', '丧尸', '天灾', '极寒', '变异兽', '安全屋', '庇护所', '囤货'),
    'AT_SAIBO': ('赛博', '义体', '神经接口', '霓虹', '义眼', '仿生人', '公司狗'),
    'AT_XUANYI': ('悬疑', '命案', '失踪案', '凶手', '嫌疑人', '刑警', '案发现场', '尸体', '侦破'),
    'AT_TUILI': ('推理', '密室', '侦探', '法医', '尸检', '不在场证明', '作案手法'),
    'AT_LINGYI': ('灵异', '厉鬼', '鬼怪', '阴气', '冥婚', '道士', '符箓', '怪谈', '诡异复苏'),
    'AT_KONGBU': ('恐怖', '惊悚', '血腥', '尖叫', '逃生', '怪物'),
    'AT_YOUXI': ('网游', '全息网游', '技能栏', '公会', '玩家', '怪物刷新', '装备掉落', '经验值', '血条', 'NPC'),
    'AT_DIANJING': ('电竞', '战队', '赛场', '打野', '中单', '职业选手', '冠军赛'),
    'AT_TIYU': ('足球', '篮球', '球场', '教练', 'NBA', '世界杯', '联赛'),
    'AT_XIAOYUAN': ('校园', '教室', '同桌', '班主任', '高考', '操场', '校服', '宿舍'),
    'AT_NIANDAI': ('七零', '八零', '九零', '知青', '供销社', '大队', '生产队', '粮票', '下乡'),
    'AT_ZHICHANG': ('职场', '员工', '总监', '加班', '甲方', '绩效', '工位', '实习生', '裁员'),
    'AT_ERCIYUAN': ('二次元', '动漫', '轻小说', '学姐', '魔法少女', '异世界转生'),
    'AT_TONGREN': ('同人', '木叶', '忍界', '霍格沃茨', '海贼', '斗罗'),
    'AT_ZHUTIAN': ('诸天', '万界', '位面', '主神空间', '轮回世界'),
    'AT_CHUANYUE': ('穿越', '穿到', '穿成', '一觉醒来', '现代人', '前世记忆'),
    'AT_CHONGSHENG': ('重生', '上一世', '前世', '重活一世', '回到十年前'),
    'AT_CHUANSHU': ('穿书', '炮灰女配', '恶毒女配', '反派女配', '书中世界', '原书剧情', '穿进书里'),
    'AT_KUAICHUAN': ('快穿', '小世界', '攻略目标', '位面任务', '原主'),
    'AT_XITONG': ('宿主', '属性面板', '新手礼包', '系统提示', '绑定系统', '系统商城', '签到系统', '叮的一声'),
    'AT_YISHI': ('异世', '大陆', '域外', '万族', '玄域', '大界', '异界'),
    'AT_DONGFANG_XH': ('宗族', '族长', '东方', '府城', '王朝', '灵脉', '神通', '气海', '宗师'),
    'AT_GAOWU': ('高武', '武者', '气血', '武馆', '异兽', '武科', '宗师境'),
    'AT_GUDIAN_XX': ('修仙', '灵根', '炼气', '筑基', '结丹', '元婴', '七玄门', '灵草', '坊市', '储物袋', '道友'),
    'AT_JIAKONG': ('架空', '大周', '大梁', '大楚', '大燕', '大齐', '王朝', '皇城'),
    'AT_GONGTING': ('上朝', '皇宫', '宫廷', '御书房', '金銮殿', '皇后', '贵妃', '太后', '陛下', '圣旨', '皇子'),
    'AT_HAOMEN': ('豪门', '总裁', '集团', '继承人', '别墅', '管家', '宴会', '千金', '世家'),
    'AT_YULEQUAN': ('娱乐圈', '影帝', '影后', '热搜', '经纪人', '片场', '综艺', '粉丝', '顶流'),
    'AT_XINGJI': ('星际', '帝国', '元帅', '虫族', '星舰', '精神力', '机甲', '星网'),
}


_ATOMIC_NAME_TO_ID: dict[str, str] = {t['name']: t['id'] for t in ATOMIC_TYPES}
_TROPE_NAME_TO_ID: dict[str, str] = {}
for _tr in TROPES:
    _TROPE_NAME_TO_ID[_tr['name']] = _tr['id']
    _stripped = _tr['name'].rstrip('流')
    if len(_stripped) >= 2 and _stripped not in _TROPE_NAME_TO_ID:
        _TROPE_NAME_TO_ID[_stripped] = _tr['id']


def _resolve_atomic_type_id(raw: Any) -> str:
    s = str(raw or '').strip()
    if not s:
        return ''
    if s in ATOMIC_TYPE_MAP:
        return s
    if s in _ATOMIC_NAME_TO_ID:
        return _ATOMIC_NAME_TO_ID[s]
    # Handle "AT_XIANXIA:仙侠" format if returned by LLM
    if ':' in s:
        left, right = s.split(':', 1)
        if left.strip() in ATOMIC_TYPE_MAP:
            return left.strip()
        if right.strip() in _ATOMIC_NAME_TO_ID:
            return _ATOMIC_NAME_TO_ID[right.strip()]
    return ''


def _resolve_trope_id(raw: Any) -> str:
    s = str(raw or '').strip()
    if not s:
        return ''
    if s in TROPE_MAP:
        return s
    if s in _TROPE_NAME_TO_ID:
        return _TROPE_NAME_TO_ID[s]
    s_no_liu = s.rstrip('流')
    if len(s_no_liu) >= 2 and s_no_liu in _TROPE_NAME_TO_ID:
        return _TROPE_NAME_TO_ID[s_no_liu]
    if ':' in s:
        left, right = s.split(':', 1)
        if left.strip() in TROPE_MAP:
            return left.strip()
        if right.strip() in _TROPE_NAME_TO_ID:
            return _TROPE_NAME_TO_ID[right.strip()]
    return ''


def combo_taxonomy_prompt_brief() -> dict[str, Any]:
    """Compact structured taxonomy reference for LLM decomposition & reverse-probe classification prompts."""
    return {
        'channels': [{'id': c['id'], 'name': c['name']} for c in CHANNELS],
        'atomic_types': {
            'main_genres': [
                f"{t['id']}:{t['name']}({'/'.join(t['channels'])})"
                for t in ATOMIC_TYPES if t['as_main'] and t['kind'] == 'genre'
            ],
            'premises': [
                f"{t['id']}:{t['name']}({'/'.join(t['channels'])})"
                for t in ATOMIC_TYPES if t['kind'] == 'premise'
            ],
            'settings': [
                f"{t['id']}:{t['name']}({'/'.join(t['channels'])})"
                for t in ATOMIC_TYPES if t['kind'] == 'setting'
            ],
        },
        'fixed_tropes': [
            f"{tr['id']}:{tr['name']}({'/'.join(tr['channels'])})—{tr['desc']}"
            for tr in TROPES
        ],
        'rules': (
            '严格按五层固定分类判定：1) 先定唯一频道 male/female；'
            '2) 选 1 个主类型(main_type) + 0~2 个相容纯原子子类型(sub_types)，严禁混搭冲突时代(如古代+都市)，严禁自造组合词；'
            '3) 从 fixed_tropes 中选 2~3 个最贴合主角核心行为/处境的固定标准流派组成流派组合(tropes)，严禁自造流派名。'
        ),
    }


def detect_book_combo(
    title: str,
    text: str = '',
    *,
    decomposed_text: str = '',
    force_channel: str = '',
) -> dict[str, Any]:
    """Deterministically infer the best 5-layer fixed combo `(channel, main_type, sub_types, tropes)`
    from a book's title, raw text, and (when available) actual decomposed observations/materials!
    """
    t = str(title or '').strip()
    raw = str(text or '')
    n = len(raw)
    if n <= 18000:
        sample = raw
    else:
        sample = raw[:9000] + '\n' + raw[n // 2 : n // 2 + 5000] + '\n' + raw[max(0, n - 4000):]
    decomp = str(decomposed_text or '').strip()[:24000]

    # 1. Channel detection (male vs female)
    fem_score = 0
    male_score = 0
    fem_hits: list[str] = []
    male_hits: list[str] = []
    for cue in _FEMALE_CHANNEL_TITLE_CUES:
        if cue in t:
            fem_score += 8
            fem_hits.append(f'标题:{cue}')
        if decomp and cue in decomp:
            dcnt = decomp.count(cue)
            fem_score += min(6, dcnt * 2)
            if f'拆解:{cue}' not in fem_hits and len(fem_hits) < 8:
                fem_hits.append(f'拆解:{cue}')
    for cue in _MALE_CHANNEL_TITLE_CUES:
        if cue in t:
            male_score += 8
            male_hits.append(f'标题:{cue}')
        if decomp and cue in decomp:
            dcnt = decomp.count(cue)
            male_score += min(6, dcnt * 2)
            if f'拆解:{cue}' not in male_hits and len(male_hits) < 8:
                male_hits.append(f'拆解:{cue}')
    for cue in _FEMALE_BODY_CUES:
        cnt = sample.count(cue)
        if cnt:
            fem_score += min(5, cnt)
            if cue not in fem_hits and len(fem_hits) < 8:
                fem_hits.append(cue)
        if decomp:
            dcnt = decomp.count(cue)
            if dcnt:
                fem_score += min(5, dcnt * 2)
                if f'拆解:{cue}' not in fem_hits and len(fem_hits) < 8:
                    fem_hits.append(f'拆解:{cue}')
    for cue in _MALE_BODY_CUES:
        cnt = sample.count(cue)
        if cnt:
            male_score += min(5, cnt)
            if cue not in male_hits and len(male_hits) < 8:
                male_hits.append(cue)
        if decomp:
            dcnt = decomp.count(cue)
            if dcnt:
                male_score += min(5, dcnt * 2)
                if f'拆解:{cue}' not in male_hits and len(male_hits) < 8:
                    male_hits.append(f'拆解:{cue}')
    if len(sample) >= 400:
        she_cnt = sample.count('她')
        he_cnt = sample.count('他')
        if she_cnt > he_cnt * 1.35 and she_cnt >= 15:
            fem_score += 4
        elif he_cnt > she_cnt * 1.35 and he_cnt >= 15:
            male_score += 4
    if decomp:
        if '女频' in decomp or '女主角' in decomp or '大女主' in decomp:
            fem_score += 8
        if '男频' in decomp or '男主爽文' in decomp:
            male_score += 8
    if force_channel in CHANNEL_MAP:
        channel = force_channel
    else:
        channel = 'female' if fem_score > male_score else 'male'

    # 2. Score atomic types (title + raw text + decomposed materials)
    type_scores: dict[str, tuple[int, list[str]]] = {}
    for at in ATOMIC_TYPES:
        tid = at['id']
        if channel not in at['channels']:
            continue
        sc = 0
        hits: list[str] = []
        if at['name'] in t:
            sc += 8
            hits.append(f'标题:{at["name"]}')
        if decomp and at['name'] in decomp:
            dcnt = decomp.count(at['name'])
            sc += min(10, 4 + dcnt * 2)
            hits.append(f'拆解:{at["name"]}')
        for cue in _ATOMIC_TYPE_CUES.get(tid, ()):
            if cue in t:
                sc += 6
                if f'标题:{cue}' not in hits:
                    hits.append(f'标题:{cue}')
            cnt = sample.count(cue)
            if cnt:
                sc += min(6, cnt)
                if cue not in hits and len(hits) < 8:
                    hits.append(cue)
            if decomp:
                dcnt = decomp.count(cue)
                if dcnt:
                    sc += min(8, dcnt * 2)
                    if f'拆解:{cue}' not in hits and len(hits) < 8:
                        hits.append(f'拆解:{cue}')
        if sc > 0:
            type_scores[tid] = (sc, hits)

    main_candidates = list_main_types_for_channel(channel)
    ranked_mains = sorted(
        main_candidates,
        key=lambda m: (
            type_scores.get(m['id'], (0, []))[0],
            1 if m['kind'] == 'genre' else 0,
            1 if m['channels'][0] == channel else 0,
        ),
        reverse=True,
    )
    best_main_id = ranked_mains[0]['id'] if ranked_mains else ('AT_YANQING' if channel == 'female' else 'AT_XUANHUAN')
    if type_scores.get(best_main_id, (0, []))[0] == 0:
        best_main_id = 'AT_YANQING' if channel == 'female' else 'AT_XUANHUAN'

    picked_subs: list[str] = []
    for _layer in range(2):
        eligible_subs = filter_sub_types(channel, best_main_id, picked_subs)
        scored_subs = [
            (type_scores.get(s['id'], (0, []))[0], s['id'])
            for s in eligible_subs
            if type_scores.get(s['id'], (0, []))[0] >= 6
            and (
                len(type_scores.get(s['id'], (0, []))[1]) >= 2
                or any(h.startswith('标题:') for h in type_scores.get(s['id'], (0, []))[1])
                or type_scores.get(s['id'], (0, []))[0] >= 10
            )
        ]
        if not scored_subs:
            break
        scored_subs.sort(key=lambda kv: (-kv[0], kv[1]))
        picked_subs.append(scored_subs[0][1])

    # 3. Score fixed tropes strictly within eligible tropes for `(channel, main_type, picked_subs)`
    tr_data = filter_tropes_and_combos(channel, best_main_id, picked_subs)
    eligible_tropes = tr_data['eligible_tropes']
    trope_hits_map: dict[str, list[str]] = {}
    scored_tropes: list[tuple[int, str]] = []
    for tr in eligible_tropes:
        tid = tr['id']
        sc = 0
        hits = []
        base_nm = tr['name'].rstrip('流')
        if tr['name'] in t or (len(base_nm) >= 2 and base_nm in t):
            sc += 10
            hits.append(f'标题:{tr["name"]}')
        if decomp and (tr['name'] in decomp or (len(base_nm) >= 2 and base_nm in decomp)):
            dcnt = decomp.count(tr['name']) + (decomp.count(base_nm) if len(base_nm) >= 2 and base_nm != tr['name'] else 0)
            sc += min(12, 5 + dcnt * 2)
            hits.append(f'拆解:{tr["name"]}')
        for cue in tr.get('cues') or ():
            if cue in t:
                sc += 6
                if f'标题:{cue}' not in hits:
                    hits.append(f'标题:{cue}')
            cnt = sample.count(cue)
            if cnt:
                sc += min(6, cnt)
                if cue not in hits and len(hits) < 8:
                    hits.append(cue)
            if decomp:
                dcnt = decomp.count(cue)
                if dcnt:
                    sc += min(8, dcnt * 2)
                    if f'拆解:{cue}' not in hits and len(hits) < 8:
                        hits.append(f'拆解:{cue}')
        if sc > 0:
            scored_tropes.append((sc, tid))
            trope_hits_map[tid] = hits

    scored_tropes.sort(key=lambda kv: (-kv[0], kv[1]))
    picked_tropes = [tid for sc, tid in scored_tropes if sc >= 3][:3]
    if len(picked_tropes) < 2 and scored_tropes:
        picked_tropes = [tid for _sc, tid in scored_tropes[:2]]
    if not picked_tropes:
        recs = tr_data.get('recommended_combos') or []
        if recs:
            picked_tropes = list(recs[0]['tropes'])[:2]
        elif eligible_tropes:
            picked_tropes = [eligible_tropes[0]['id']]

    profile = normalize_combo_spec({
        'channel': channel,
        'main_type': best_main_id,
        'sub_types': picked_subs,
        'tropes': picked_tropes,
    })

    top_type_score = type_scores.get(best_main_id, (0, []))[0]
    top_trope_score = scored_tropes[0][0] if scored_tropes else 0
    confidence = 'high' if (top_type_score >= 10 and top_trope_score >= 8) else ('medium' if (top_type_score >= 4 and top_trope_score >= 3) else 'low')

    return {
        'channel': channel,
        'main_type': best_main_id,
        'sub_types': picked_subs,
        'tropes': picked_tropes,
        'combo_profile': profile,
        'confidence': confidence,
        'evidence': {
            'channel_score': {'male': male_score, 'female': fem_score},
            'channel_hits': fem_hits[:6] if channel == 'female' else male_hits[:6],
            'type_hits': {
                ATOMIC_TYPE_MAP[tid]['name']: type_scores.get(tid, (0, []))[1]
                for tid in [best_main_id, *picked_subs]
                if type_scores.get(tid, (0, []))[1]
            },
            'trope_hits': {
                TROPE_MAP[tid]['name']: trope_hits_map.get(tid, [])
                for tid in picked_tropes
                if trope_hits_map.get(tid)
            },
            '_type_scores': {k: v[0] for k, v in type_scores.items()},
            '_trope_scores': {tid: sc for sc, tid in scored_tropes},
        },
    }


def _collect_decomposed_signal_text(
    all_obs: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    synthesis: dict[str, Any] | None = None,
    extracted_batches: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
) -> str:
    """Flatten decomposed materials (overview, observations, methods, arc modules, fingerprints, atlas) into signal text."""
    parts: list[str] = []
    syn = synthesis if isinstance(synthesis, dict) else {}
    ov = syn.get('book_overview')
    if isinstance(ov, dict):
        for v in ov.values():
            if isinstance(v, str) and v.strip():
                parts.append(v.strip()[:260])
            elif isinstance(v, list):
                parts.append(' '.join(str(x) for x in v[:6] if x))
    for m in (syn.get('methods') or ())[:24]:
        if isinstance(m, dict):
            parts.append(f"{m.get('title', '')} {' '.join(m.get('applicability') or ())} {m.get('operation', '')[:160]}")
    for am in (syn.get('arc_modules') or ())[:16]:
        if isinstance(am, dict):
            parts.append(f"{am.get('name', '')} {am.get('reader_want', '')} {am.get('dramatic_unit', '')}")
    for fp_k in ('world_fingerprint', 'cast_fingerprint', 'plot_pacing_fingerprint', 'voice_fingerprint'):
        fp = syn.get(fp_k)
        if isinstance(fp, dict):
            parts.append(str(fp.get('title') or ''))
            dims = fp.get('dimensions')
            if isinstance(dims, dict):
                parts.append(' '.join(str(v)[:120] for v in dims.values() if v))
            parts.append(' '.join(str(x)[:100] for x in (fp.get('techniques') or ())[:4]))
    gc = syn.get('genre_concepts')
    if isinstance(gc, dict):
        for vals in gc.values():
            if isinstance(vals, list):
                parts.append(' '.join(str(x)[:80] for x in vals[:8]))
    for obs in (all_obs or ())[:80]:
        if isinstance(obs, dict):
            parts.append(
                f"{obs.get('title', '')} {obs.get('what_happened', '')} "
                f"{obs.get('reusable_pattern', '')} {obs.get('function_effect', '')}"
            )
    for rec in (extracted_batches or ())[:30]:
        if isinstance(rec, dict):
            if rec.get('batch_summary'):
                parts.append(str(rec['batch_summary'])[:200])
            for ae in (rec.get('atlas_archetypes') or ())[:3]:
                if isinstance(ae, dict):
                    parts.append(f"{ae.get('title', '')} {ae.get('self_tier', '')} {ae.get('gender_profile', '')} {ae.get('leverage_root', '')}")
            for att in (rec.get('attitude_expressions') or ())[:3]:
                if isinstance(att, dict):
                    parts.append(f"{att.get('name', '')} {att.get('trigger_cognition', '')}")
    return '\n'.join(p for p in parts if p and p.strip())[:24000]


def classify_combo_from_decomposition(
    title: str,
    content: str = '',
    all_obs: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    synthesis: dict[str, Any] | None = None,
    *,
    extracted_batches: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
) -> dict[str, Any]:
    """Precision 5-layer combo classification grounded in the book's ACTUAL decomposed materials!
    Fuses validated LLM `synthesis['inferred_combo']` with deterministic scoring over decomposed observations,
    world/cast/plot/voice fingerprints, arc modules, and raw text — strictly enforcing channel isolation,
    3-layer pure atomic type compatibility, and the 42 fixed standard web-novel tropes.
    """
    decomp_text = _collect_decomposed_signal_text(all_obs, synthesis, extracted_batches)
    det = detect_book_combo(title, content, decomposed_text=decomp_text)
    syn = synthesis if isinstance(synthesis, dict) else {}
    llm_ic = syn.get('inferred_combo') if isinstance(syn.get('inferred_combo'), dict) else {}

    ch_scores = det['evidence']['channel_score']
    male_sc, fem_sc = int(ch_scores.get('male', 0)), int(ch_scores.get('female', 0))

    # 1. Resolve channel (male vs female)
    raw_llm_ch = str(llm_ic.get('channel') or '').strip().lower()
    if raw_llm_ch in ('男频', 'male'):
        llm_ch = 'male'
    elif raw_llm_ch in ('女频', 'female'):
        llm_ch = 'female'
    else:
        llm_ch = ''

    used_llm = False
    if llm_ch:
        # Guard against rare LLM channel hallucination when deterministic evidence is overwhelming
        if llm_ch == 'male' and fem_sc >= 16 and male_sc <= 2:
            channel = 'female'
        elif llm_ch == 'female' and male_sc >= 16 and fem_sc <= 2:
            channel = 'male'
        else:
            channel = llm_ch
            used_llm = True
    else:
        channel = det['channel']

    # Re-score under final channel if channel flipped from deterministic default
    det_ch = det if channel == det['channel'] else detect_book_combo(
        title, content, decomposed_text=decomp_text, force_channel=channel,
    )
    type_scores: dict[str, int] = det_ch['evidence'].get('_type_scores') or {}
    trope_scores: dict[str, int] = det_ch['evidence'].get('_trope_scores') or {}

    # 2. Resolve main_type (must be valid `as_main` atomic type for chosen channel)
    valid_main_ids = {m['id'] for m in list_main_types_for_channel(channel)}
    llm_main = _resolve_atomic_type_id(llm_ic.get('main_type'))
    if llm_main and llm_main in valid_main_ids:
        main_type = llm_main
        used_llm = True
    else:
        main_type = det_ch['main_type']

    # 3. Resolve up to 2 compatible atomic sub_types (strictly cascading filter_sub_types!)
    raw_llm_subs = llm_ic.get('sub_types') or []
    if isinstance(raw_llm_subs, str):
        raw_llm_subs = [x.strip() for x in re.split(r'[,，/、+\s]+', raw_llm_subs) if x.strip()]
    picked_subs: list[str] = []
    for raw_s in raw_llm_subs:
        sid = _resolve_atomic_type_id(raw_s)
        if not sid or sid == main_type or sid in picked_subs:
            continue
        eligible_sub_ids = {s['id'] for s in filter_sub_types(channel, main_type, picked_subs)}
        if sid in eligible_sub_ids:
            picked_subs.append(sid)
            used_llm = True
            if len(picked_subs) >= 2:
                break
    # Supplement from strong decomposed deterministic sub-types if fewer than 2
    if len(picked_subs) < 2:
        for det_sid in det_ch['sub_types']:
            if det_sid == main_type or det_sid in picked_subs:
                continue
            eligible_sub_ids = {s['id'] for s in filter_sub_types(channel, main_type, picked_subs)}
            if det_sid in eligible_sub_ids and type_scores.get(det_sid, 0) >= 6:
                picked_subs.append(det_sid)
                if len(picked_subs) >= 2:
                    break

    # 4. Resolve 2~3 fixed standard tropes strictly within eligible tropes for `(channel, main_type, picked_subs)`
    tr_data = filter_tropes_and_combos(channel, main_type, picked_subs)
    eligible_trope_ids = {tr['id'] for tr in tr_data['eligible_tropes']}
    raw_llm_tropes = llm_ic.get('tropes') or []
    if isinstance(raw_llm_tropes, str):
        raw_llm_tropes = [x.strip() for x in re.split(r'[,，/、+\s]+', raw_llm_tropes) if x.strip()]
    picked_tropes: list[str] = []
    for raw_tr in raw_llm_tropes:
        tid = _resolve_trope_id(raw_tr)
        if tid and tid in eligible_trope_ids and tid not in picked_tropes:
            picked_tropes.append(tid)
            used_llm = True
            if len(picked_tropes) >= 3:
                break
    # Ensure complete multi-trope combo (at least 2 fixed tropes when eligible deterministic signals exist)
    if len(picked_tropes) < 2:
        ranked_det_tropes = sorted(
            [(trope_scores.get(tid, 0), tid) for tid in eligible_trope_ids if tid not in picked_tropes],
            key=lambda kv: (-kv[0], kv[1]),
        )
        for sc, tid in ranked_det_tropes:
            if sc >= 3 or (not picked_tropes and sc >= 1):
                picked_tropes.append(tid)
                if len(picked_tropes) >= 2:
                    break
    if not picked_tropes:
        for tid in det_ch['tropes']:
            if tid in eligible_trope_ids and tid not in picked_tropes:
                picked_tropes.append(tid)
                if len(picked_tropes) >= 2:
                    break
    if not picked_tropes:
        recs = tr_data.get('recommended_combos') or []
        if recs:
            picked_tropes = list(recs[0]['tropes'])[:2]
        elif tr_data['eligible_tropes']:
            picked_tropes = [tr_data['eligible_tropes'][0]['id']]

    profile = normalize_combo_spec({
        'channel': channel,
        'main_type': main_type,
        'sub_types': picked_subs,
        'tropes': picked_tropes,
    })

    llm_reason = str(llm_ic.get('reason') or '').strip()[:160]
    ev_bits: list[str] = []
    if llm_reason:
        ev_bits.append(llm_reason)
    if det_ch['evidence'].get('type_hits'):
        ev_bits.append('题材特征:' + '、'.join(list(det_ch['evidence']['type_hits'].keys())[:3]))
    if det_ch['evidence'].get('trope_hits'):
        ev_bits.append('流派依据:' + '、'.join(list(det_ch['evidence']['trope_hits'].keys())[:3]))
    reason = '；'.join(ev_bits)[:220] or '基于拆解章节观察、世界规则、人物与情节节奏综合判定'

    clean_ev = {k: v for k, v in det_ch['evidence'].items() if not k.startswith('_')}
    return {
        'channel': channel,
        'main_type': main_type,
        'sub_types': profile['sub_types'],
        'tropes': profile['tropes'],
        'combo_profile': profile,
        'reason': reason,
        'confidence': 'high' if used_llm and det_ch['confidence'] != 'low' else det_ch['confidence'],
        'source': 'llm_plus_decomposed' if used_llm else 'decomposed_deterministic',
        'evidence': clean_ev,
    }
