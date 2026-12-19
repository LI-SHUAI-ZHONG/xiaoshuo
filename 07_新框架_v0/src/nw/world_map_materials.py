"""Author-selected types and tropes for world map design."""
from __future__ import annotations

from typing import Any


def world_map_selection(card: dict[str, Any], prefs: dict[str, Any]) -> dict[str, Any]:
    """Read only the selected taxonomy. Older projects saved the selection in combo_profile."""
    for source in (card, prefs):
        profile = source.get('combo_profile') or {}
        raw = source.get('combo') or profile
        if not isinstance(raw, dict) or not (raw.get('main_type') or profile.get('label')):
            continue
        combo = {key: raw[key] for key in ('channel', 'main_type', 'sub_types', 'tropes') if key in raw}
        if profile.get('label'):
            label = profile['label']
            # The catalog sorts IDs for lookup. Match its display names to the submitted order.
            reordered = any(raw.get(k, []) != profile.get(k, []) for k in ('sub_types', 'tropes'))
            if reordered and profile.get('main_type_name') and profile.get('channel_name'):
                def ordered_names(ids: str, names: str) -> list[str]:
                    by_id = dict(zip(profile.get(ids, ()), profile.get(names, ())))
                    values = raw.get(ids, ())
                    if isinstance(values, str):
                        values = values.split(',')
                    return [by_id[s.strip()] for s in values if s.strip() in by_id]

                types = [profile['main_type_name'], *ordered_names('sub_types', 'sub_type_names')]
                tropes = ordered_names('tropes', 'trope_names')
                label = f"{profile['channel_name']} › {' + '.join(types)}"
                if tropes:
                    label += f" › {' / '.join(tropes)}"
            return {'combo': combo, 'label': label}
        names = ('channel_name', 'main_type_name', 'sub_type_names', 'trope_names')
        return {'combo': combo, **{key: profile[key] for key in names if key in profile}}
    genres = [{k: row[k] for k in ('id', 'name') if k in row}
              for row in card.get('genres') or () if isinstance(row, dict)]
    return {'genres': genres} if genres else {'genre_ids': prefs.get('genre_ids') or []}


from nw.length_settings import length_fields


def world_map_book_context(card: dict[str, Any], prefs: dict[str, Any]) -> dict[str, Any]:
    """Extract ONLY clean pre-map author inputs (length, author idea, golden finger hint, constraints).

    Strictly excludes downstream/unrelated artifacts (`combo_playbook`, `step_materials`,
    `approved_direction`, `substep_1a_contract`) so map design stays grounded in author
    intent without leaking plot drafts or playbook templates.
    """
    c = card if isinstance(card, dict) else {}
    p = prefs if isinstance(prefs, dict) else {}
    context: dict[str, Any] = {}

    lp_raw = c.get('length_preferences') if isinstance(c.get('length_preferences'), dict) else {}
    lp = length_fields(lp_raw) or length_fields(p)
    if lp:
        context['length_preferences'] = lp

    for key in ('author_idea', 'golden_finger_hint', 'author_constraints'):
        val = str(c.get(key) or p.get(key) or '').strip()
        if val:
            context[key] = val

    return context


def render_world_map_book_context(book_context: dict[str, Any] | None) -> str:
    """Format clean pre-map author context for the World Map user message."""
    if not isinstance(book_context, dict) or not book_context:
        return ''
    lines: list[str] = []
    if lp := book_context.get('length_preferences'):
        from nw.world_map_kb.scale_and_opening import parse_book_scale

        scale = parse_book_scale(lp)
        if scale['tier'] != 'unspecified' or scale.get('volume_count') or scale.get('chapter_count'):
            lines.append(f"预计篇幅：{scale['label']}")
    if idea := str(book_context.get('author_idea') or '').strip():
        lines.append(f'作者构想：{idea}')
    if gf := str(book_context.get('golden_finger_hint') or '').strip():
        lines.append(f'金手指方向：{gf}')
    if cons := str(book_context.get('author_constraints') or '').strip():
        lines.append(f'作者约束：{cons}')
    return '\n'.join(lines)


def render_world_map_selection(selection: dict[str, Any]) -> str:
    """Keep catalog IDs in the snapshot and pass the selection as displayed in the wizard."""
    if selection.get('label'):
        return selection['label']

    # Older books may only have names, raw IDs or a legacy list of genres.
    combo = selection.get('combo') or {}
    if combo:
        def items(key: str, names: str) -> list[str]:
            values = selection.get(names) or combo.get(key) or []
            return [values] if isinstance(values, str) else values

        channel = selection.get('channel_name') or combo.get('channel')
        main = selection.get('main_type_name') or combo.get('main_type')
        types = ' + '.join(filter(None, [main, *items('sub_types', 'sub_type_names')]))
        tropes = ' / '.join(items('tropes', 'trope_names'))
        return ' › '.join(filter(None, (channel, types, tropes)))

    genres = [g.get('name') or g.get('id') for g in selection.get('genres', ())]
    return ' + '.join(filter(None, genres or selection.get('genre_ids', ())))
