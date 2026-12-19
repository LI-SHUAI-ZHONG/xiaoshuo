"""Geography shared by the 1W world map and the later volume planning steps."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterator
from typing import Any, NamedTuple


_WORLD_FIELDS = {
    'world_setting': '世界设定',
    'world_boundary': '世界边界',
    'social_system_and_hierarchy': '社会与阶级',
    'scarce_resources_map': '资源体系与分布',
    'power_and_economy_rules': '力量与经济体系',
}
_REGION_FIELDS = {
    'parent_region': '所属',
    'position_and_neighbors': '位置与相邻区域',
    'boundary': '边界',
    'connected_routes': '交通与往来条件',
    'core_features_and_entry_threshold': '特点与进入条件',
}
_TABLES = {
    'world_map_tiers': ('区域', 'region_name', *(k for k in _REGION_FIELDS if k != 'parent_region')),
    'locations': ('地点', 'location_name', 'region', 'features'),
    'faction_distribution': ('势力', 'faction_name', 'region', 'core_interest_and_stance'),
}


def is_world_map(atlas: Any) -> bool:
    """Distinguish a geographical map from an old staged atlas with a cast roster."""
    if not isinstance(atlas, dict):
        return False
    data = atlas.get('world_macro_atlas', atlas)
    return isinstance(data, dict) and (
        set(data) == {'text'} or any(k in data for k in ('world_setting', 'world_boundary', 'locations'))
    )


def _name(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _rows(atlas: dict[str, Any], table: str) -> Iterator[dict[str, Any]]:
    rows = atlas.get(table)
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                yield row


def check_world_map(atlas: dict[str, Any], placeholder: Callable[[str], bool]) -> list[str]:
    """Check regional ownership and map completeness without assuming a plot or cast."""
    if set(atlas) == {'text'}:
        return [] if _name(atlas['text']) else ['世界地图设计未返回内容']
    issues = [
        f'世界地图缺少{title}（{key}）。'
        for key, title in _WORLD_FIELDS.items() if not _name(atlas.get(key))
    ]
    regions: set[str] = set()
    for table, (label, name_key, *keys) in _TABLES.items():
        rows = atlas.get(table)
        if not isinstance(rows, list) or (not rows and table != 'faction_distribution'):
            issues.append(f'世界地图缺少{label}表（{table}）。')
            continue
        for i, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                issues.append(f'{label}表第 {i} 项需为对象。')
                continue
            name = _name(row.get(name_key))
            if placeholder(name):
                issues.append(f'{label}表第 {i} 项需写清名称（{name_key}）。')
            if missing := [k for k in keys if not _name(row.get(k))]:
                issues.append(f'{label}「{name}」缺少{"、".join(missing)}。')
            if table == 'world_map_tiers':
                if name in regions:
                    issues.append(f'区域名「{name}」重复，请用上级区域名区分。')
                regions.add(name)
                continue
            region = _name(row.get('region'))
            if region and region not in regions:
                issues.append(f'{label}「{name}」的所属区域「{region}」未列入地图。')
            if (table == 'faction_distribution' and region
                    and (not name.startswith(region) or not _short_faction(row))):
                issues.append(f'势力「{name}」须冠所属区域名「{region}」。')
    return issues


def _short_faction(row: dict[str, Any]) -> str:
    name = _name(row.get('faction_name'))
    return name.removeprefix(_name(row.get('region'))).lstrip('·・ .-/／')


class _MapEntry(NamedTuple):
    label: str
    name: str
    region: str
    block: int
    ancestors: tuple[int, ...]
    parent: str


def _level(number: str) -> int:
    if number.isdecimal():
        return int(number)
    total = digit = 0
    for char in number.replace('两', '二'):
        if char in '十百千万':
            unit = {'十': 10, '百': 100, '千': 1000, '万': 10000}[char]
            total += (digit or 1) * unit
            digit = 0
        else:
            digit = digit * 10 + '零一二三四五六七八九'.index(char)
    return total + digit


def _name_list(raw: str) -> tuple[list[_MapEntry], list[str]]:
    """Index only the line-based name list. Keep its original blocks for display."""
    if not isinstance(raw, str):
        return [], []
    entries: list[_MapEntry] = []
    blocks = ['']  # World setting and optional global boundaries/routes/factions, then one verbatim block per region.
    region = ''
    stack: list[tuple[int, int, str]] = []  # depth, block index, name
    ancestors: tuple[int, ...] = ()
    parent = ''
    for line in raw.splitlines(keepends=True):
        if value := line.lstrip('\ufeff').strip():
            match = re.fullmatch(
                r'(世界设定|边界|通道|跨区势力|总区域|第?(?:\d+|[零一二两三四五六七八九十百千万]+)级区域|区域|区域势力|地点|特殊地点)\s*[:：]\s*(.+)',
                value,
            )
            if not match:
                return [], []  # An older prose map has no reliable regional boundaries.
            label, name = match.groups()
            name = re.sub(r'\s*[（(][^（）()]*[）)]$', '', name).strip()
            if not name:
                return [], []
            if label.endswith('区域'):
                if label == '总区域':
                    level = 0
                elif label == '区域':
                    level = 1
                else:
                    level = _level(label.removeprefix('第')[:-3])
                    label = '区域'
                while stack and stack[-1][0] >= level:
                    stack.pop()
                ancestors = tuple(block for _, block, _ in stack)
                parent = stack[-1][2] if stack else ''
                stack.append((level, len(blocks), name))
                region = '' if label == '总区域' else name
                blocks.append('')
            if label != '世界设定':
                if not region and label not in ('总区域', '边界', '通道', '跨区势力'):
                    return [], []
                entries.append(_MapEntry(label, name, region, len(blocks) - 1, ancestors, parent))
        blocks[-1] += line
    return list(dict.fromkeys(entries)), blocks


def _mentioned(entries: list[_MapEntry], context: Any, *, for_reading: bool = False) -> list[_MapEntry]:
    """Read whole matching blocks, but expand only named entries and their owners."""
    text = _text(context)
    if not entries or not text:
        return []
    by_name: dict[str, list[_MapEntry]] = {}
    for entry in entries:
        by_name.setdefault(entry.name, []).append(entry)
    # A longer name like 白鹭洲大桥 can belong to a different region than 白鹭洲.
    pattern = '|'.join(re.escape(name) for name in sorted(by_name, key=len, reverse=True))
    matches = list(re.finditer(pattern, text))
    found = {by_name[m[0]][0] for m in matches if len(by_name[m[0]]) == 1}
    explicit = {e.block for e in found if e.label in ('区域', '总区域')}
    resolved: dict[int, _MapEntry] = {}
    for index, match in enumerate(matches):
        options = by_name[match[0]]
        if len(options) > 1:
            # A direct qualifier wins even when other branches occur in the same event.
            previous = resolved.get(index - 1)
            if previous and text[matches[index - 1].end():match.start()].strip() in ('', '·', '的', '/', '>'):
                qualified = [e for e in options if previous.block in (*e.ancestors, e.block)]
                options = qualified or options
            if len(options) > 1:
                local = [e for e in options if explicit.intersection((*e.ancestors, e.block))]
                # A named school is more specific than its named city.
                owners = {b for e in local for b in (*e.ancestors, e.block) if b in explicit}
                broader = {b for e in found if e.block in owners for b in e.ancestors}
                options = [e for e in local if (owners - broader).intersection((*e.ancestors, e.block))]
        if len(options) == 1:
            entry = options[0]
            found.add(entry)
            resolved[index] = entry
            if entry.label in ('区域', '总区域'):
                explicit.add(entry.block)
    ancestors = {block for entry in found for block in entry.ancestors}
    blocks = {entry.block for entry in found} | ancestors
    if for_reading:
        broad = explicit - ancestors
        blocks.update(e.block for e in entries if broad.intersection(e.ancestors))
    return [e for e in entries if e.block in blocks
            and (for_reading or e.label in ('总区域', '区域') or e in found)]


def _list_tables(entries: list[_MapEntry]) -> dict[str, list[dict[str, Any]]]:
    tables: dict[str, list[dict[str, Any]]] = {key: [] for key in _TABLES}
    scope = ''
    for item in entries:
        if item.label == '总区域':
            scope = item.name
            continue
        region = item.region or scope
        if item.label == '区域':
            row = {'region_name': item.name}
            if item.parent:
                row['parent_region'] = item.parent
            tables['world_map_tiers'].append(row)
        elif item.label in ('区域势力', '跨区势力'):
            tables['faction_distribution'].append({'region': region, 'faction_name': item.name})
        else:
            tables['locations'].append({
                'region': region, 'location_name': item.name,
                'features': item.label if item.label in ('特殊地点', '边界', '通道') else '',
            })
    return tables


def map_names(atlas: dict[str, Any]) -> set[str]:
    """Names that a book event can cite, including local names of institutions."""
    if set(atlas) == {'text'}:
        entries, _ = _name_list(atlas['text'])
        return {entry.name for entry in entries}
    names = {
        _name(row.get(name_key)) for table, (_label, name_key, *_) in _TABLES.items()
        for row in _rows(atlas, table)
    }
    names.update(_name(row.get('parent_region')) for row in _rows(atlas, 'world_map_tiers'))
    names.update(_short_faction(row) for row in _rows(atlas, 'faction_distribution'))
    names.discard('')
    return names


_OPENING_ZONE_RE = re.compile(r'开篇活动区|主角开篇|开篇区')
_CONTROL_NOTE_RE = re.compile(
    r'((?:独立掌控|共同掌控|多方共管|联合封控|共管|争议区?|掌控|实控|管辖|归属)\s*[:：][^；;，,）)]+'
    r'|[^；;，,（()）]*?(?:独立掌控|共同掌控|多方共管|联合封控|共管|争议区?|实控|掌控|管辖)'
    r'|无主[^；;，,）)]*|[^；;，,（()）]*无人区|三不管[^；;，,）)]*)'
)


def extract_map_hierarchy(atlas: dict[str, Any] | str) -> list[dict[str, Any]]:
    """Inspect a plain-text map's parent-child tree, opening-zone marker, and control notes."""
    raw = atlas if isinstance(atlas, str) else (
        atlas.get('text', '') if isinstance(atlas, dict) else ''
    )
    entries, blocks = _name_list(raw)
    if not entries:
        return []
    block_region_name: dict[int, str] = {}
    block_depth: dict[int, int] = {}
    for entry in entries:
        if entry.label in ('总区域', '区域'):
            block_region_name[entry.block] = entry.name
            block_depth[entry.block] = 0 if entry.label == '总区域' else len(entry.ancestors) + 1

    # Extract raw qualifiers per verbatim line so ownership & opening markers stay inspectable
    line_qualifiers: dict[tuple[int, str, str], str] = {}
    for idx, block in enumerate(blocks):
        for line in block.splitlines():
            val = line.lstrip('\ufeff').strip()
            m = re.fullmatch(
                r'(世界设定|边界|通道|跨区势力|总区域|第?(?:\d+|[零一二两三四五六七八九十百千万]+)级区域|区域|区域势力|地点|特殊地点)\s*[:：]\s*(.+)',
                val,
            )
            if not m:
                continue
            raw_lbl, rhs = m.groups()
            norm_lbl = '区域' if (raw_lbl.endswith('区域') and raw_lbl != '总区域') else raw_lbl
            qm = re.search(r'[（(]([^（）()]*)[）)]$', rhs)
            qual = qm.group(1).strip() if qm else ''
            nm = re.sub(r'\s*[（(][^（）()]*[）)]$', '', rhs).strip()
            line_qualifiers[(idx, norm_lbl, nm)] = qual

    nodes: list[dict[str, Any]] = []
    for entry in entries:
        qual = line_qualifiers.get((entry.block, entry.label, entry.name), '')
        parent_name = entry.parent if entry.label in ('总区域', '区域') else (entry.region or block_region_name.get(entry.block, ''))
        ancestor_names = [block_region_name[b] for b in entry.ancestors if b in block_region_name]
        if entry.label not in ('总区域', '区域') and parent_name and (not ancestor_names or ancestor_names[-1] != parent_name):
            ancestor_names.append(parent_name)
        depth = block_depth.get(entry.block, 0) if entry.label in ('总区域', '区域') else len(ancestor_names) + 1
        ctrl_match = _CONTROL_NOTE_RE.search(qual)
        nodes.append({
            'label': entry.label,
            'name': entry.name,
            'depth': depth,
            'parent': parent_name,
            'ancestors': ancestor_names,
            'qualifiers': qual,
            'is_opening_zone': bool(_OPENING_ZONE_RE.search(qual)),
            'control_relation': ctrl_match.group(1).strip() if ctrl_match else '',
        })
    return nodes


def _text(value: Any) -> str:
    if isinstance(value, dict):
        return '、'.join(f'{k} {_text(v)}' for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return '、'.join(_text(v) for v in value)
    return str(value).strip() if value is not None else ''


def volume_map(
    atlas: dict[str, Any], context: Any, *, for_reading: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Select the regions named by this volume or implied by its places and groups."""
    if set(atlas) == {'text'}:
        entries, _ = _name_list(atlas['text'])
        return _list_tables(_mentioned(entries, context, for_reading=for_reading))
    text = _text(context)
    regions = {_name(row.get('region_name')): row for row in _rows(atlas, 'world_map_tiers')}
    parents = {name: _name(row.get('parent_region')) for name, row in regions.items()}
    selected = {name for name in set(regions) | set(parents.values()) if name and name in text}
    # Ambiguous local names (e.g. two different districts both have a 第一医院)
    # need an explicit region in the source text.
    for key in ('locations', 'faction_distribution'):
        pairs = [
            (_short_faction(row) if key == 'faction_distribution' else _name(row.get('location_name')),
             _name(row.get('region')))
            for row in _rows(atlas, key)
        ]
        counts = Counter(name for name, _ in pairs)
        selected.update(region for name, region in pairs if name and counts[name] == 1 and name in text)
    # Include broader geography for reference only. If a city is all the plan
    # names, show its districts. If it names a district, omit its siblings.
    ancestors: set[str] = set()
    if for_reading:
        children: dict[str, set[str]] = {}
        for name, parent in parents.items():
            children.setdefault(parent, set()).add(name)
        for name in selected:
            parent = parents.get(name)
            while parent and parent not in ancestors:
                ancestors.add(parent)
                parent = parents.get(parent)
        pending = list(selected - ancestors)
        while pending:
            new = children.get(pending.pop(), set()) - selected
            selected.update(new)
            pending.extend(new)
    visible = selected | ancestors
    return {
        'world_map_tiers': [row for name, row in regions.items() if name in visible],
        'locations': [r for r in _rows(atlas, 'locations') if _name(r.get('region')) in selected],
        'faction_distribution': [
            r for r in _rows(atlas, 'faction_distribution') if _name(r.get('region')) in selected
        ],
    }


def volume_targets(
    atlas: dict[str, Any],
    volume_index: int,
    volume_context: Any,
    existing_world_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...],
) -> dict[str, Any]:
    """Reuse existing world cards and let the cast be designed independently of geography."""
    known: list[str] = []
    for card in existing_world_cards or ():
        if not isinstance(card, dict):
            continue
        body = card['body'] if isinstance(card.get('body'), dict) else card
        known.append('\n'.join(_text(body.get(k)) for k in ('title', 'locations', 'factions_and_hierarchy')))
    new_regions: list[dict[str, Any]] = []
    old_regions: list[dict[str, Any]] = []
    if set(atlas) == {'text'}:
        entries, _ = _name_list(atlas['text'])
        wanted = _mentioned(entries, volume_context)
        # Resolve repeated local names against each card's own region.
        held = {entry for card in known for entry in _mentioned(entries, card)}
        added = _list_tables([e for e in wanted if e.label == '总区域' or e not in held])
        new_regions = added['world_map_tiers']
        old_regions = _list_tables([
            e for e in wanted if e.label == '总区域' or (e.label == '区域' and e in held)
        ])['world_map_tiers']
        new_locations = added['locations']
        new_factions = added['faction_distribution']
    else:
        existing = '\n'.join(known)
        selected = volume_map(atlas, volume_context)
        for row in selected['world_map_tiers']:
            (old_regions if row['region_name'] in existing else new_regions).append(row)
        counts = Counter(_short_faction(row) for row in _rows(atlas, 'faction_distribution'))
        new_locations = [r for r in selected['locations'] if r['location_name'] not in existing]
        new_factions = [
            row for row in selected['faction_distribution']
            if row['faction_name'] not in existing
            and not (counts[_short_faction(row)] == 1 and _short_faction(row) in existing)
        ]
    return {
        'volume_index': volume_index,
        'unlock_regions': new_regions,
        'already_expanded_regions': old_regions,
        'unlock_locations': new_locations,
        'unlock_factions': new_factions,
        'future_locked_regions': [],
        'unlock_cast': [],
        'already_active_cast': [],
        'future_locked_cast': [],
    }


def _details(row: dict[str, Any], labels: dict[str, str], skip: set[str]) -> str:
    return '｜'.join(
        f'{labels.get(k, k)}　{_text(v)}' for k, v in row.items()
        if k not in skip and v is not None and v != ''
    )


def format_world_map(
    atlas: dict[str, Any], volume_context: Any = None, *, include_children: bool = True,
) -> list[str]:
    """Keep all rows in the global view. A volume gets a geographically scoped view."""
    if set(atlas) == {'text'}:
        raw = atlas['text']
        if volume_context is None:
            return ['### 世界地图', raw]
        entries, blocks = _name_list(raw)
        if not entries:
            return ['### 世界地图', raw]
        selected = {entry.block for entry in _mentioned(entries, volume_context, for_reading=include_children)}
        content = ''.join(block for index, block in enumerate(blocks) if index == 0 or index in selected)
        return ['### 世界地图（本卷涉及区域）', content] if content.strip() else []
    scoped = volume_context is not None
    tables = volume_map(atlas, volume_context, for_reading=True) if scoped else atlas
    lines = ['### 世界地图' + ('（本卷涉及区域）' if scoped else '（全书）')]
    for key, label in _WORLD_FIELDS.items():
        if value := _text(atlas.get(key)):
            lines.append(f'- {label}　{value}')
    if not scoped:
        if status := _text(atlas.get('world_status_quo_and_crisis')):
            lines.append(f'- 世界现状与危机（作者资料）　{status}')
        for key, value in atlas.items():
            if key not in _WORLD_FIELDS and key not in _TABLES and key != 'world_status_quo_and_crisis':
                lines.append(f'- {key}　{_text(value)}')
    by_region: dict[str, list[str]] = {}
    for key, labels in (
        ('locations', {'features': '特点'}),
        ('faction_distribution', {'core_interest_and_stance': '职能与资源', 'rival_or_ally': '关系'}),
    ):
        label, name_key, *_ = _TABLES[key]
        for row in _rows(tables, key):
            details = _details(row, labels, {name_key, 'region'})
            group = by_region.setdefault(_name(row.get('region')), [])
            group.append(f"  · 【{label}·{row.get(name_key)}】{details}")
    for region in _rows(tables, 'world_map_tiers'):
        name = _name(region.get('region_name'))
        lines.append(f"- 【区域·{name}】" + _details(region, _REGION_FIELDS, {'region_name'}))
        lines.extend(by_region.get(name, []))
    return lines
