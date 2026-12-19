"""Strict genre/combo-isolated retrieval engine for the World Map Knowledge Base.

Strict isolation guarantees:
  1. Channel, atomic types (`main_type`, `sub_types`), and `tropes` are resolved
     ONLY from the author's actual selection (`combo` or `label`), NEVER from
     `legacy_type_ids` (which collapses e.g. `高武` into `GENRE_XUANHUAN`).
  2. Legacy `genres` / `genre_ids` fallback is used ONLY when neither `combo`
     nor `label` is present, via strict 1-to-1 atomic mapping.
  3. A curated trope combo (`CURATED_COMBO_MAP_KB`) is retrieved ONLY when:
       - channel matches (or channel is unspecified),
       - at least one selected atomic type is in `preset['match_any']`, AND
       - EVERY trope in `preset['tropes']` is actually selected by the author.
  4. A cross-type pair synergy (`TYPE_PAIR_SYNERGIES`) is retrieved ONLY when
     BOTH atomic types in the pair are actually selected AND compatible under
     `combo_taxonomy.are_types_compatible`.
  5. Unselected genres, settings, premises, and tropes are NEVER injected.
"""
from __future__ import annotations

import re
from typing import Any

from nw.studio.combo_taxonomy import (
    ATOMIC_TYPE_MAP,
    ATOMIC_TYPES,
    CHANNEL_MAP,
    CURATED_TROPE_COMBOS,
    TROPE_MAP,
    TROPES,
    are_types_compatible,
)
from nw.world_map_kb.combos_kb import CURATED_COMBO_MAP_KB, TYPE_PAIR_SYNERGIES
from nw.world_map_kb.hierarchy_kb import (
    OWNERSHIP_AND_CONTROL_RULES,
    STEP_TO_TIER_MAPPING_RULES,
    TYPE_HIERARCHY_PROFILES,
    get_hierarchy_profile,
    render_hierarchy_and_ownership_block,
)
from nw.world_map_kb.principles import (
    CHANNEL_SPATIAL_LENSES,
    WORLD_MAP_CORE_PRINCIPLES,
    render_core_principles,
)
from nw.world_map_kb.scale_and_opening import (
    parse_book_scale,
    render_scale_and_opening_block,
)
from nw.world_map_kb.special_zones_kb import (
    SPECIAL_ZONE_CATALOG,
    ZONE_GRANULARITY_RULES,
    render_special_zones_block,
    select_special_zones,
)
from nw.world_map_kb.tropes_kb import TROPE_MAP_KB
from nw.world_map_kb.types_kb import (
    ALL_ATOMIC_TYPE_MAP_KB,
    GENRE_MAP_KB,
    PREMISE_MAP_KB,
    SETTING_MAP_KB,
)

# Exact Chinese display name -> canonical taxonomy ID lookups
_CHANNEL_BY_NAME: dict[str, str] = {
    'male': 'male',
    'female': 'female',
    '男频': 'male',
    '女频': 'female',
}
_ATOMIC_BY_NAME: dict[str, str] = {row['name']: row['id'] for row in ATOMIC_TYPES}
_TROPE_BY_NAME: dict[str, str] = {row['name']: row['id'] for row in TROPES}

# Strict 1-to-1 legacy GENRE_* -> atomic type ID fallback (ONLY for old books lacking `combo`/`label`)
_LEGACY_GENRE_TO_ATOMIC: dict[str, str] = {
    'GENRE_XUANHUAN': 'AT_XUANHUAN',
    'GENRE_XIANXIA': 'AT_XIANXIA',
    'GENRE_QIHUAN': 'AT_QIHUAN',
    'GENRE_WUXIA': 'AT_WUXIA',
    'GENRE_DUSHI': 'AT_DUSHI',
    'GENRE_YANQING': 'AT_YANQING',
    'GENRE_LISHI': 'AT_LISHI',
    'GENRE_JUNSHI': 'AT_JUNSHI',
    'GENRE_KEHUAN': 'AT_KEHUAN',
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
    'GENRE_ZHIYE': 'AT_ZHICHANG',
    'GENRE_ERCIYUAN': 'AT_ERCIYUAN',
    'GENRE_TONGREN': 'AT_TONGREN',
    'GENRE_ZHUTIAN': 'AT_ZHUTIAN',
    'GENRE_GONGTING': 'AT_GONGTING',
}

_SUPERNATURAL_OR_HIGH_POWER: frozenset[str] = frozenset({
    'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_WUXIA', 'AT_GAOWU',
    'AT_YISHI', 'AT_DONGFANG_XH', 'AT_GUDIAN_XX', 'AT_MOSHI', 'AT_LINGYI',
    'AT_KONGBU', 'AT_ZHUTIAN', 'AT_KEHUAN', 'AT_XINGJI', 'AT_SAIBO',
    'AT_YOUXI', 'AT_ERCIYUAN',
})
_ANCIENT_REALISTIC_TYPES: frozenset[str] = frozenset({
    'AT_GUDAI', 'AT_LISHI', 'AT_JIAKONG', 'AT_GONGTING', 'AT_WUXIA',
})
_REALISTIC_LIFE_TYPES: frozenset[str] = frozenset({
    'AT_DUSHI', 'AT_YANQING', 'AT_XIAOYUAN', 'AT_NIANDAI', 'AT_ZHICHANG',
    'AT_HAOMEN', 'AT_YULEQUAN', 'AT_TIYU', 'AT_DIANJING',
})
_BATTLE_OR_CRISIS_TYPES: frozenset[str] = frozenset({
    'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_WUXIA', 'AT_GAOWU',
    'AT_YISHI', 'AT_DONGFANG_XH', 'AT_GUDIAN_XX', 'AT_MOSHI', 'AT_ZHANZHENG',
    'AT_JUNSHI', 'AT_LINGYI', 'AT_KONGBU', 'AT_XUANYI', 'AT_TUILI', 'AT_ZHUTIAN',
    'AT_KEHUAN', 'AT_XINGJI', 'AT_SAIBO',
})


def _to_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in re.split(r'[,，、+/›|]+', value) if part.strip()]
    if isinstance(value, (list, tuple, set)):
        out: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
        return out
    return []


def _resolve_atomic_token(token: str) -> str:
    t = token.strip()
    if not t:
        return ''
    if t in ATOMIC_TYPE_MAP:
        return t
    if t in _ATOMIC_BY_NAME:
        return _ATOMIC_BY_NAME[t]
    return ''


def _resolve_trope_token(token: str) -> str:
    t = token.strip()
    if not t:
        return ''
    if t in TROPE_MAP:
        return t
    if t in _TROPE_BY_NAME:
        return _TROPE_BY_NAME[t]
    return ''


def _resolve_channel_token(token: str) -> str:
    return _CHANNEL_BY_NAME.get(str(token or '').strip().lower(), '') or _CHANNEL_BY_NAME.get(
        str(token or '').strip(), ''
    )


def _dedup_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _parse_label_tokens(label: str) -> tuple[str, list[str], list[str]]:
    """Parse wizard display labels like `男频 › 都市 + 高武 + 重生 › 天赋觉醒 / 升级流`."""
    channel = ''
    types: list[str] = []
    tropes: list[str] = []
    for raw_token in re.split(r'[›>+＋/｜|、,，]+', label):
        tok = raw_token.strip()
        if not tok:
            continue
        if not channel and (ch := _resolve_channel_token(tok)):
            channel = ch
            continue
        if at_id := _resolve_atomic_token(tok):
            types.append(at_id)
            continue
        if tr_id := _resolve_trope_token(tok):
            tropes.append(tr_id)
            continue
    return channel, _dedup_preserve(types), _dedup_preserve(tropes)


def resolve_world_map_selection(selection: dict[str, Any] | str | None) -> dict[str, Any]:
    """Normalize any supported world-map selection into exact canonical taxonomy IDs.

    Never reads `legacy_type_ids` when `combo` or `label` is present.
    """
    if selection is None:
        selection = {}

    channel = ''
    ordered_types: list[str] = []
    ordered_tropes: list[str] = []
    label = ''
    source = 'empty'

    if isinstance(selection, str):
        label = selection.strip()
        if label:
            channel, ordered_types, ordered_tropes = _parse_label_tokens(label)
            source = 'label'
    elif isinstance(selection, dict):
        label = str(selection.get('label') or '').strip()
        combo = selection.get('combo') if isinstance(selection.get('combo'), dict) else {}

        if combo:
            source = 'combo'
            channel = _resolve_channel_token(
                combo.get('channel') or selection.get('channel_name') or ''
            )
            if mt := _resolve_atomic_token(str(combo.get('main_type') or selection.get('main_type_name') or '')):
                ordered_types.append(mt)
            raw_subs = combo.get('sub_types') if 'sub_types' in combo else selection.get('sub_type_names')
            for token in _to_str_list(raw_subs):
                if st := _resolve_atomic_token(token):
                    ordered_types.append(st)
            raw_tropes = combo.get('tropes') if 'tropes' in combo else selection.get('trope_names')
            for token in _to_str_list(raw_tropes):
                if tr := _resolve_trope_token(token):
                    ordered_tropes.append(tr)
            # Only fill missing channel from label if combo omitted it (e.g. raw combo without channel).
            if not channel and label:
                lbl_ch, _, _ = _parse_label_tokens(label)
                channel = lbl_ch
        elif label:
            source = 'label'
            channel, ordered_types, ordered_tropes = _parse_label_tokens(label)
        else:
            # Explicit legacy fallback ONLY when neither `combo` nor `label` exists.
            genres = selection.get('genres')
            if isinstance(genres, list) and genres:
                source = 'legacy_genres'
                for row in genres:
                    if not isinstance(row, dict):
                        continue
                    at_id = _resolve_atomic_token(str(row.get('name') or ''))
                    if not at_id:
                        at_id = _LEGACY_GENRE_TO_ATOMIC.get(str(row.get('id') or '').strip(), '')
                    if at_id:
                        ordered_types.append(at_id)
            else:
                genre_ids = _to_str_list(selection.get('genre_ids'))
                if genre_ids:
                    source = 'legacy_genre_ids'
                    for gid in genre_ids:
                        at_id = _resolve_atomic_token(gid) or _LEGACY_GENRE_TO_ATOMIC.get(gid, '')
                        if at_id:
                            ordered_types.append(at_id)

    ordered_types = _dedup_preserve(ordered_types)
    ordered_tropes = _dedup_preserve(ordered_tropes)

    main_type = ordered_types[0] if ordered_types else ''
    sub_types = ordered_types[1:] if len(ordered_types) > 1 else []

    # Partition into spatial world types (`genre`/`setting`) vs creation premises (`premise`)
    # so premise-as-main selections (e.g. `重生 + 都市` or `穿越 + 古代 + 宫廷`) still anchor
    # their spatial skeleton on the real world type while preserving the premise boundary!
    world_types = [t for t in ordered_types if ATOMIC_TYPE_MAP[t]['kind'] != 'premise']
    premises = [t for t in ordered_types if ATOMIC_TYPE_MAP[t]['kind'] == 'premise']

    primary_world_type = world_types[0] if world_types else ''
    secondary_world_types = world_types[1:] if len(world_types) > 1 else []

    warnings: list[str] = []
    # Pairwise type compatibility check
    for idx, left in enumerate(ordered_types):
        for right in ordered_types[idx + 1:]:
            if not are_types_compatible(left, right):
                warnings.append(
                    f"已选类型「{ATOMIC_TYPE_MAP[left]['name']}」与「{ATOMIC_TYPE_MAP[right]['name']}」存在题材互斥，请按主类型优先融合并避免时空错乱。"
                )

    # Trope compatibility check (warn only, never silently drop or replace author choices)
    picked_type_set = set(ordered_types)
    for tid in ordered_tropes:
        tinfo = TROPE_MAP[tid]
        if channel and channel not in tinfo['channels']:
            warnings.append(
                f"流派「{tinfo['name']}」通常不属于{CHANNEL_MAP[channel]['name']}常见配置，已仅按空间实用面弱化适配。"
            )
        conflict_types = picked_type_set & set(tinfo.get('exclude_types') or ())
        if conflict_types:
            names = '、'.join(ATOMIC_TYPE_MAP[c]['name'] for c in sorted(conflict_types))
            warnings.append(
                f"流派「{tinfo['name']}」与所选类型「{names}」存在张力，地图须以所选世界现实边界为准。"
            )

    if not label:
        parts: list[str] = []
        if channel and channel in CHANNEL_MAP:
            parts.append(CHANNEL_MAP[channel]['name'])
        if ordered_types:
            parts.append(' + '.join(ATOMIC_TYPE_MAP[t]['name'] for t in ordered_types))
        if ordered_tropes:
            parts.append(' / '.join(TROPE_MAP[t]['name'] for t in ordered_tropes))
        label = ' › '.join(parts)

    return {
        'source': source,
        'label': label,
        'channel': channel,
        'channel_name': CHANNEL_MAP[channel]['name'] if channel in CHANNEL_MAP else '',
        'main_type': main_type,
        'sub_types': sub_types,
        'ordered_types': ordered_types,
        'primary_world_type': primary_world_type,
        'secondary_world_types': secondary_world_types,
        'premises': premises,
        'tropes': ordered_tropes,
        'warnings': warnings,
    }


def _match_type_pair_synergies(ordered_types: list[str]) -> list[dict[str, Any]]:
    """Return ONLY compatible cross-type pair synergies where BOTH types are selected."""
    matched: list[dict[str, Any]] = []
    seen: set[frozenset[str]] = set()
    for i, a in enumerate(ordered_types):
        for b in ordered_types[i + 1:]:
            pair = frozenset((a, b))
            if pair in seen or not are_types_compatible(a, b):
                continue
            if spec := TYPE_PAIR_SYNERGIES.get(pair):
                seen.add(pair)
                matched.append({'types': (a, b), **spec})
    return matched


def _match_curated_combos(
    channel: str,
    ordered_types: list[str],
    tropes: list[str],
) -> list[dict[str, Any]]:
    """Strictly match curated trope combos: ZERO unselected-trope pulling!

    A curated combo matches ONLY when:
      1. channel matches (or channel is empty),
      2. at least one selected atomic type is in `preset['match_any']`, AND
      3. `set(preset['tropes']) <= set(tropes)` (strict subset of author-selected tropes).
    """
    if not ordered_types or not tropes:
        return []

    type_set = set(ordered_types)
    trope_set = set(tropes)
    candidates: list[tuple[int, int, str, dict[str, Any], set[str]]] = []

    for preset in CURATED_TROPE_COMBOS:
        if channel and preset['channel'] != channel:
            continue
        preset_tropes = set(preset['tropes'])
        if not preset_tropes or not (preset_tropes <= trope_set):
            continue
        overlap = len(type_set & set(preset['match_any']))
        if overlap == 0:
            continue
        # Ensure none of the preset's tropes conflict with selected types
        if any(type_set & set(TROPE_MAP[tid].get('exclude_types') or ()) for tid in preset_tropes):
            continue
        kb_entry = CURATED_COMBO_MAP_KB.get(preset['id'])
        if not kb_entry:
            continue
        candidates.append((len(preset_tropes), overlap, preset['id'], kb_entry, preset_tropes))

    # Prefer highest trope specificity, then highest type overlap, then stable ID
    candidates.sort(key=lambda item: (-item[0], -item[1], item[2]))

    selected: list[dict[str, Any]] = []
    covered_trope_sets: list[set[str]] = []
    for _, _, _, kb_entry, preset_tropes in candidates:
        # Skip less-specific subset presets once a strictly broader matching preset is kept
        if any(preset_tropes <= prev for prev in covered_trope_sets):
            continue
        selected.append(kb_entry)
        covered_trope_sets.append(preset_tropes)
        if len(selected) >= 2:
            break
    return selected


def _build_isolation_guards(resolved: dict[str, Any]) -> list[str]:
    """Generate concise, selection-exact anti-bleed redlines with zero pink-elephant cross-genre terms."""
    types = set(resolved['ordered_types'])
    tropes = set(resolved['tropes'])
    guards: list[str] = []

    has_supernatural = bool(types & _SUPERNATURAL_OR_HIGH_POWER)
    has_ancient = bool(types & _ANCIENT_REALISTIC_TYPES)
    has_battle_or_crisis = bool(types & _BATTLE_OR_CRISIS_TYPES)

    # 1. Pure realistic modern / romance / campus / workplace / era / sports / esports
    if resolved['premises'] and not resolved['primary_world_type']:
        guards.append(
            '创作前提未指定时代与地域。按本书开篇落脚世界的生活方式、制度与交通条件确定空间和命名，不额外指定类型或流派。'
        )
    if (
        resolved['primary_world_type']
        and not has_supernatural
        and not has_ancient
        and not (types & {'AT_ZHANZHENG', 'AT_JUNSHI', 'AT_TONGREN'})
    ):
        era = '故事发生年代的生产生活与交通条件' if 'AT_NIANDAI' in types else '当代真实生活、行业或校园空间'
        guards.append(
            f'现实日常/当代题材边界：地图须立足{era}，严禁引入任何超自然设定、古风政区、高危禁区或强凑的大型对抗组织。'
        )

    # 2. Urban + Gaowu (strictly isolate from ancient / classical cultivation tropes)
    if {'AT_DUSHI', 'AT_GAOWU'} <= types and not (
        types & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_DONGFANG_XH', 'AT_YISHI'}
    ):
        guards.append(
            '现代都市高武边界：空间严格围绕现代城市、武道教育与考核体系、城防防线及高危荒野战区展开，严禁混入古风超凡套路或古代王朝政区体系。'
        )

    # 3. Pure ancient / historical / palace / wuxia (isolate from modern/sci-fi/supernatural)
    if has_ancient and not (
        types & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_KEHUAN', 'AT_XINGJI',
                 'AT_SAIBO', 'AT_MOSHI', 'AT_LINGYI', 'AT_KONGBU', 'AT_ZHUTIAN'}
    ):
        guards.append(
            '古代现实时代边界：严格服从该时代的冷兵器交通、政区建制、商贸与身份礼制边界，严禁混入跨时代现代设施或任何超凡架空体系。'
        )

    # 4. Pure sci-fi / interstellar / cyberpunk (isolate from fantasy/cultivation)
    if (types & {'AT_KEHUAN', 'AT_XINGJI', 'AT_SAIBO'}) and not (
        types & {'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_GUDIAN_XX', 'AT_DONGFANG_XH'}
    ):
        guards.append(
            '科技与近未来/深空边界：所有空间边界、航线可达性与驻留条件均须服从物理、能源、维生与技术权限约束，严禁混入非科技超自然空间套路。'
        )

    # 5. Pure mystery / deduction (no supernatural creep + zero spoiler)
    if (types & {'AT_XUANYI', 'AT_TUILI'}) and not (types & {'AT_LINGYI', 'AT_KONGBU'}):
        guards.append(
            '现实逻辑探案边界：所有地点保持可核验的客观物理现状与通行约束，严禁混入非现实异常设定，更严禁提前标出真凶据点、隐藏密道或未揭晓真相。'
        )

    # 6. Everyday / romance / campus / era / workplace without combat or crisis
    if (types & _REALISTIC_LIFE_TYPES) and not has_battle_or_crisis and not (
        tropes & {'TR_ZHENGBA', 'TR_WUXIAN', 'TR_GUOGUAI', 'TR_TANAN'}
    ):
        guards.append(
            '生活与情感主轴边界：空间重心放在高频交集点、私域边界、现实谋生与晋升舞台，无需为高危区或势力对抗强凑地名。'
        )

    # 7. Premise-specific spacetime & spoiler guards
    if 'AT_CHONGSHENG' in types:
        guards.append('重生时间切片红线：只画开篇当年已经真实存在的地点与势力，严禁提前画出未来才建成的新地标或剧透前世先知红利。')
    if 'AT_CHUANSHU' in types:
        guards.append('穿书公开视角红线：只写书中世界开篇公开可知的地理与归属，严禁标出原书后期隐藏机缘、幕后反派秘巢或剧情剧透词。')
    if 'AT_XITONG' in types or 'TR_XITONG' in tropes:
        guards.append('系统边界红线：若系统仅为主角私有面板/随身空间，绝不在地图上为其单列地名或虚拟大楼；地图保持纯粹客观公共地理。')
    if 'AT_KUAICHUAN' in types or 'AT_ZHUTIAN' in types or 'TR_WUXIAN' in tropes:
        guards.append('跨界克制红线：首图只给常驻起点/中转枢纽（如有）与开篇第一站的核心地理，严禁在总图里一次性罗列多个后续副本世界。')
    if 'AT_TONGREN' in types:
        guards.append('同人忠实红线：沿用原作公开地名与公认势力格局，不擅自生造改写原作根基的主域名称。')

    # 8. Universal step-boundary guard
    guards.append(
        '题材与步骤隔离红线：严禁套用任何未选择题材的空间模板；地图只交付开篇公开空间骨架与极简区分词，不提前写入物价数值、能力细则、人物经历或剧情安排。'
    )
    return guards


_SHORT_TYPE_NAMES = {
    '校园': '青春校园', '年代': '年代现实', '架空': '架空朝代', '异世': '异世大陆', '修仙': '仙侠',
}
_TYPE_NAME = re.compile('|'.join(
    re.escape(name) for name in sorted(_ATOMIC_BY_NAME.keys() | _SHORT_TYPE_NAMES.keys(), key=len, reverse=True)
))
_TYPE_ALTERNATIVES = re.compile(rf'(?:{_TYPE_NAME.pattern})(?:/(?:{_TYPE_NAME.pattern}))+')


def _filter_trope_compatibility(notes: str, selected_type_names: set[str]) -> str:
    """Resolve alternative labels first. Combined labels require every component."""
    allowed = selected_type_names | {
        short for short, name in _SHORT_TYPE_NAMES.items() if name in selected_type_names
    }

    def selected_alternatives(match: re.Match[str]) -> str:
        # A slash means alternatives (玄幻/仙侠). Keep an unmatched group
        # intact so that the clause is rejected instead of becoming generic.
        return '/'.join(name for name in match[0].split('/') if name in allowed) or match[0]

    matched: list[str] = []
    for raw in notes.split('；'):
        clause = _TYPE_ALTERNATIVES.sub(selected_alternatives, raw.strip())
        # 都市高武 is a joint condition, even though the labels have no separator.
        if clause and set(_TYPE_NAME.findall(clause)) <= allowed:
            matched.append(clause)
    return '；'.join(matched)


def _urban_life_spec(secondary_worlds: list[str], synergies: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep city geography and use an explicitly matched setting for scale and later uses."""
    paired = {tid for pair in synergies if 'AT_DUSHI' in pair['types'] for tid in pair['types']}
    setting = next(
        (ALL_ATOMIC_TYPE_MAP_KB[tid] for tid in secondary_worlds if tid != 'AT_DUSHI' and tid in paired),
        None,
    )
    return {
        **GENRE_MAP_KB['AT_DUSHI'],
        'scale_and_depth': setting['scale_and_depth'] if setting else (
            '从人物平日往返的住处和活动范围展开。跨区通行有实际差别才分区，远方只留影响本城与人物去向的地方。'
        ),
        'exclusive_elements': [
            '生活条件和出行成本有实际差别的居住片区，人物日常谋生、学习或求助的去处',
            '不同人群反复相遇的公共空间，以及影响通勤、救援或物资流通的交通节点',
            '按本书题材选出掌握关键资格、设施或资源的本地机构及其活动范围',
        ],
        'placement_and_ownership': '按居住密度、公共服务范围、地价与交通布置地点。结合已选题材，区分同一区域内不同人能使用的设施、所需资格与管理方。',
        'design_vs_omit': '优先保留能改变人物去向、接触机会或资源获取的去处。相同用途、没有实际差别的地点合并，避免罗列观光地名。',
        'map_entry_guidance': '实权机构列为区域势力，具体活动场所按需另列。沿用当地习惯的短名，括号简注用途、归属或准入。',
        'downstream_hooks': setting['downstream_hooks'] if setting else (
            '供后续确定人物归属、日常往来、行动成本，以及处境改变后可进入的地方。'
        ),
    }


def retrieve_world_map_kb(
    selection: dict[str, Any] | str | None,
    *,
    book_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Retrieve the complete structured, strictly-isolated World Map KB packet."""
    resolved = resolve_world_map_selection(selection)
    channel = resolved['channel']
    ordered_types = resolved['ordered_types']
    primary_world = resolved['primary_world_type']
    secondary_worlds = resolved['secondary_world_types']
    premises = resolved['premises']
    tropes = resolved['tropes']

    type_pair_synergies = _match_type_pair_synergies(ordered_types)
    primary_world_spec = ALL_ATOMIC_TYPE_MAP_KB.get(primary_world)
    secondary_world_specs = [ALL_ATOMIC_TYPE_MAP_KB[tid] for tid in secondary_worlds]
    premise_specs = [PREMISE_MAP_KB[pid] for pid in premises if pid in PREMISE_MAP_KB]
    if 'AT_KUAICHUAN' in premises:
        premise_specs[premises.index('AT_KUAICHUAN')] = {
            **PREMISE_MAP_KB['AT_KUAICHUAN'],
            'overlay_impact': '首站按本书已选题材和流派构图，集中描绘开篇人物活动范围。让少数地点承担多种用途，方便本单元快速切入与收束。',
        }
    # Industry-specific examples belong to an explicit career or business choice.
    # Adapt individual fields on fresh records, never the shared knowledge base.
    business = bool(
        {'AT_ZHICHANG', 'AT_HAOMEN'} & set(ordered_types)
        or {'TR_SHANGZHAN', 'TR_JINGSHANG', 'TR_JINGYING', 'TR_SHENHAO'} & set(tropes)
    )
    if not business:
        if primary_world == 'AT_DUSHI':
            primary_world_spec = _urban_life_spec(secondary_worlds, type_pair_synergies)
        elif 'AT_DUSHI' in secondary_worlds:
            secondary_world_specs[secondary_worlds.index('AT_DUSHI')] = _urban_life_spec([], [])
        if 'AT_CHONGSHENG' in premises:
            premise_specs[premises.index('AT_CHONGSHENG')] = {
                **PREMISE_MAP_KB['AT_CHONGSHENG'],
                'overlay_impact': '按重生当年的公开用途、归属和通行条件标注地点。日后才会变得重要的地方，开篇已有才可保留，不提示未来价值。',
            }
    trope_specs = [TROPE_MAP_KB[tid] for tid in tropes if tid in TROPE_MAP_KB]
    curated_combos = _match_curated_combos(channel, ordered_types, tropes)
    isolation_guards = _build_isolation_guards(resolved)
    hierarchy_profile = (
        get_hierarchy_profile(primary_world, business=business, secondary_worlds=secondary_worlds)
        if primary_world
        else None
    )
    special_zones = select_special_zones(ordered_types, business=business)
    ctx = book_context if isinstance(book_context, dict) else {}
    book_scale = parse_book_scale(ctx.get('length_preferences'))

    return {
        'resolved': resolved,
        'business': business,
        'book_context': ctx,
        'book_scale': book_scale,
        'principles': list(WORLD_MAP_CORE_PRINCIPLES),
        'channel_lens': CHANNEL_SPATIAL_LENSES.get(channel),
        'primary_world_spec': primary_world_spec,
        'secondary_world_specs': secondary_world_specs,
        'premise_specs': premise_specs,
        'hierarchy_profile': hierarchy_profile,
        'special_zones': special_zones,
        'trope_specs': trope_specs,
        'type_pair_synergies': type_pair_synergies,
        'curated_combos': curated_combos,
        'isolation_guards': isolation_guards,
        'warnings': list(resolved['warnings']),
    }


_ZH_SECTION_NUMS: tuple[str, ...] = ('一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二')


def render_world_map_kb(
    selection: dict[str, Any] | str | None,
    *,
    book_context: dict[str, Any] | None = None,
) -> str:
    """Render the strictly-isolated World Map KB into concise Chinese guidance for the map-design step."""
    pkt = retrieve_world_map_kb(selection, book_context=book_context)
    resolved = pkt['resolved']
    business = pkt['business']
    sections: list[str] = []

    def next_heading(title: str) -> str:
        idx = len(sections)
        num = _ZH_SECTION_NUMS[idx] if idx < len(_ZH_SECTION_NUMS) else str(idx + 1)
        return f'### {num}、{title}'

    # 1. Universal principles + genre-matched naming craft + channel lens
    sections.append(
        '\n'.join(
            render_core_principles(
                resolved['channel'],
                heading=next_heading('世界地图造图通则与命名规范'),
                ordered_types=resolved['ordered_types'],
            )
        )
    )

    # 2. Primary world spatial skeleton
    if main_spec := pkt['primary_world_spec']:
        elements = '；'.join(main_spec['exclusive_elements'])
        lines = [
            next_heading(f"主体世界空间骨架（{main_spec['name']}）"),
            f"- 空间构型：{main_spec['spatial_topology']}",
            f"- 规模与近详远略：{main_spec['scale_and_depth']}",
            f"- 专属地图要素：{elements}",
            f"- 分布与归属逻辑：{main_spec['placement_and_ownership']}",
            f"- 单列与省略取舍：{main_spec['design_vs_omit']}",
            f"- 清单写法建议：{main_spec['map_entry_guidance']}",
            f"- 后续步骤承接：{main_spec['downstream_hooks']}",
        ]
        sections.append('\n'.join(lines))

    # 3. Secondary types / world settings overlay
    if sec_specs := pkt['secondary_world_specs']:
        lines = [next_heading('副类型与世界设定叠加改造')]
        for spec in sec_specs:
            elements = '；'.join(spec['exclusive_elements'])
            lines.append(f"#### 叠加【{spec['name']}】")
            lines.append(f"- 叠加作用：{spec['role_as_subtype']}")
            lines.append(f"- 构型补充：{spec['spatial_topology']}")
            lines.append(f"- 需补核心要素：{elements}")
            lines.append(f"- 分布与取舍：{spec['placement_and_ownership']} {spec['design_vs_omit']}")
            lines.append(f"- 清单写法：{spec['map_entry_guidance']}")
        sections.append('\n'.join(lines))

    # 4. Creation premise spacetime boundaries
    if prem_specs := pkt['premise_specs']:
        lines = [next_heading('创作前提时空边界')]
        for spec in prem_specs:
            lines.append(f"#### 前提【{spec['name']}】")
            lines.append(f"- 时空边界：{spec['spacetime_boundary']}")
            lines.append(f"- 地图调节：{spec['overlay_impact']}")
            lines.append(f"- 严禁误写：{spec['must_omit']}")
        sections.append('\n'.join(lines))

    # 5. Genre-matched region hierarchy, ownership/control & step-to-tier mapping
    sections.append(
        '\n'.join(
            render_hierarchy_and_ownership_block(
                resolved['primary_world_type'],
                resolved['secondary_world_types'],
                business=business,
                heading=next_heading('区域层级、归属掌控与步骤对应'),
            )
        )
    )

    # 6. Special-nature region design & independent-zone vs location criteria
    sections.append(
        '\n'.join(
            render_special_zones_block(
                resolved['ordered_types'],
                business=business,
                heading=next_heading('特殊性质区域设计法'),
            )
        )
    )

    # 7 & 8. Autonomous length/capacity scaling + protagonist dedicated opening zone
    scale_heading = next_heading('篇幅与区域规模自主决策法')
    scale_block, opening_block = render_scale_and_opening_block(
        resolved,
        book_context=pkt['book_context'],
        business=business,
        heading_scale=scale_heading,
        heading_opening='__OPENING_HEADING__',
    )
    sections.append(scale_block)
    sections.append(opening_block.replace('__OPENING_HEADING__', next_heading('主角专属开篇活动区与后续补全机制'), 1))

    # 9. Selected trope adjustments
    if tr_specs := pkt['trope_specs']:
        selected_type_names = {
            ATOMIC_TYPE_MAP[tid]['name'] for tid in resolved['ordered_types'] if tid in ATOMIC_TYPE_MAP
        }
        lines = [next_heading('已选流派空间调节')]
        for spec in tr_specs:
            lines.append(f"#### 流派【{spec['name']}】")
            lines.append(f"- 核心空间需求：{spec['spatial_demand']}")
            lines.append(f"- 关键锚点：{spec['must_have_nodes']}")
            lines.append(f"- 尺度与密度调节：{spec['scale_and_density_shift']}")
            compat = _filter_trope_compatibility(spec['compatibility_notes'], selected_type_names)
            if compat:
                lines.append(f"- 避坑与适配：{spec['must_omit_or_guard']}（适配要点：{compat}）")
            else:
                lines.append(f"- 避坑提醒：{spec['must_omit_or_guard']}")
        sections.append('\n'.join(lines))

    # 10. Combo fusion guidance (compatible type-pair synergies + exact curated trope combos)
    synergies = pkt['type_pair_synergies']
    combos = pkt['curated_combos']
    if synergies or combos:
        lines = [next_heading('当前组合融合专项指导')]
        for syn in synergies:
            lines.append(f"- 类型融合【{syn['title']}】：{syn['rule']}")
        for cb in combos:
            trope_heading = cb['label'].split('›')[-1].strip() if '›' in cb['label'] else cb['label']
            lines.append(f"#### 流派组合融合方案（{trope_heading}）")
            lines.append(f"- 融合结构：{cb['fusion_architecture']}")
            lines.append(f"- 尺度层级：{cb['scale_and_layers']}")
            lines.append(f"- 核心空间锚点：{cb['core_anchors']}")
            lines.append(f"- 矛盾调和：{cb['tension_resolution']}")
            lines.append(f"- 省略清单：{cb['omissions']}")
        sections.append('\n'.join(lines))

    # 11. Selection-exact isolation guards (+ any compatibility warnings)
    guard_lines = [next_heading('本题材边界与防串味禁区')]
    for w in pkt['warnings']:
        guard_lines.append(f'- 组合兼容性提示：{w}')
    for g in pkt['isolation_guards']:
        guard_lines.append(f'- {g}')
    sections.append('\n'.join(guard_lines))

    return '\n\n'.join(sections)


__all__ = [
    'ALL_ATOMIC_TYPE_MAP_KB',
    'CHANNEL_SPATIAL_LENSES',
    'CURATED_COMBO_MAP_KB',
    'GENRE_MAP_KB',
    'OWNERSHIP_AND_CONTROL_RULES',
    'PREMISE_MAP_KB',
    'SETTING_MAP_KB',
    'SPECIAL_ZONE_CATALOG',
    'STEP_TO_TIER_MAPPING_RULES',
    'TROPE_MAP_KB',
    'TYPE_HIERARCHY_PROFILES',
    'TYPE_PAIR_SYNERGIES',
    'WORLD_MAP_CORE_PRINCIPLES',
    'ZONE_GRANULARITY_RULES',
    'get_hierarchy_profile',
    'parse_book_scale',
    'render_hierarchy_and_ownership_block',
    'render_scale_and_opening_block',
    'render_special_zones_block',
    'render_world_map_kb',
    'resolve_world_map_selection',
    'retrieve_world_map_kb',
    'select_special_zones',
]
