"""Genre-aware author preferences for the desktop's six-step workflow."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from nw.studio import catalog
from nw.studio.character_materials import character_profile_for_types
from nw.studio.craft_materials import craft_profile_for_types
from nw.studio.plot_materials import plot_profile_for_types
from nw.studio.world_materials import world_profile_for_types

AUTO_ENFORCED_CAPABILITIES: tuple[dict[str, Any], ...] = (
    {
        'id': 'auto_world_baseline', 'title': '世界规则和限制',
        'stages': ['story_cards', 'review_and_update'], 'stage_label': '第 2 步建卡 / 第 6 步审稿',
        'summary': '根据题材保存会影响剧情的制度、资源、权限与代价。定稿后回写实际变化。',
    },
    {
        'id': 'auto_character_supporting', 'title': '人物关系、语言习惯与弧光',
        'stages': ['story_cards', 'review_and_update'], 'stage_label': '第 2 步建卡 / 第 6 步更新',
        'summary': '在人物卡中保存双方态度和各自知情范围，并按定稿更新。',
    },
    {
        'id': 'auto_plot_foreshadow', 'title': '读者承诺和伏笔',
        'stages': ['book_outline', 'volume_outline', 'chapter_card'], 'stage_label': '第 1、3、4 步',
        'summary': '由书纲到卷章安排关键抉择、读者新知和伏笔回收。',
    },
    {
        'id': 'auto_pov_anchors_review', 'title': '视角边界与按需使用写法',
        'stages': ['chapter_card', 'draft_chapter', 'review_and_update'], 'stage_label': '第 4、5、6 步',
        'summary': '章节卡划定信息边界。正文按需查动作、对白、情绪、句式和感官资料。',
    },
)


# Differentiating special character mechanisms (goldfinger/team tropes — NOT basic character craft).
_SPECIAL_CHARACTER_MECHANISM_IDS = frozenset({
    'PLOT_MECHANISM_BLOODLINE',
    'PLOT_MECHANISM_TALENT',
    'PLOT_MECHANISM_INVINCIBLE',
    'PLOT_MECHANISM_GENE',
    'PLOT_MECHANISM_TEAM',
})

# Differentiating narration viewpoint/timeline sections (NOT universal anchors/dialogue/sensory craft).
_VIEWPOINT_NARRATION_GROUPS = (
    'narration.group.viewpoint',
    'narration.group.narrator_voice',
    'narration.group.narrative_time',
)

_RELEVANCE_ORDER = {'primary': 0, 'optional': 1, 'out_of_scope': 2}


def _flat_item(row: dict[str, Any], slot: str, category_label: str, *, relevance: str | None = None) -> dict[str, Any]:
    rel = relevance or row.get('relevance') or 'optional'
    rel_labels = {'primary': '本类型推荐', 'optional': '按需可选', 'out_of_scope': '跨题材扩展'}
    return {
        'key': row['key'],
        'id': row['id'],
        'slot': slot,
        'name': row['name'],
        'description': row.get('description') or row.get('definition') or '',
        'stages': list(catalog.SIX_STEP_SLOT_STAGES[slot]),
        'category_label': category_label,
        'relevance': rel,
        'relevance_label': row.get('relevance_label') or rel_labels.get(rel, '按需可选'),
    }


def _sort_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda r: (_RELEVANCE_ORDER.get(r['relevance'], 1), r['id']))


def setup_profile_for_types(
    types: list[str] | tuple[str, ...] | None = None,
    *,
    library: Any = None,
    target_words: int | None = None,
    combo_id: str | None = None,
) -> dict[str, Any]:
    """Build the clean, flat, genre/combo-targeted setup profile for the 4-step Manual & AI Auto wizards."""
    cid = str(combo_id or '').strip()
    combo_playbook: dict[str, Any] | None = None
    if cid and library is not None and hasattr(library, 'get_combo_playbook'):
        try:
            combo_playbook = library.get_combo_playbook(cid)
        except Exception:
            combo_playbook = None
    if not types and isinstance(combo_playbook, dict):
        types = list((combo_playbook.get('combo_profile') or {}).get('legacy_type_ids') or ())
    normalized = catalog.canonical_types(list(types)) if types else []
    world_bp = world_profile_for_types(normalized)
    char_bp = character_profile_for_types(normalized)
    plot_bp = plot_profile_for_types(normalized)
    craft_bp = craft_profile_for_types(normalized)

    # 1) Narrative structures (flat inline from structure.group.types)
    struct_children = catalog.options('structure', 'structure.group.types', types=normalized)
    structures = _sort_items([_flat_item(r, 'structure', '叙事结构') for r in struct_children])

    # 2) Core driving plot mechanisms (flat inline from hook.group.types)
    hook_children = catalog.options('hook', 'hook.group.types', types=normalized)
    mechanisms = _sort_items([_flat_item(r, 'hook', '核心推进机制') for r in hook_children])

    # 3) Optional special world / goldfinger / crisis mechanisms ONLY (zero universal world/character basics!)
    world_rel_by_cat = {c['id']: c['relevance'] for c in world_bp.get('categories', ())}
    char_rel_by_cat = {c['id']: c['relevance'] for c in char_bp.get('categories', ())}
    special_world_rel = world_rel_by_cat.get('special_mechanism', 'optional')
    supernatural_char_rel = char_rel_by_cat.get('supernatural_ability', 'optional')

    special_mechanisms: list[dict[str, Any]] = []
    # World top-level special mechanisms (system, parallel world, VR, cyberpunk, utopia, multiverse, gamification)
    for row in catalog.options('world', 'world.group.special_mechanism', types=normalized):
        special_mechanisms.append(_flat_item(row, 'world', '特殊世界框架', relevance=special_world_rel))
    # Character goldfinger/team tropes only (bloodline, talent, invincible, gene, team) — never basic cast craft!
    for group_key in ('character.group.supernatural_ability', 'character.group.supporting_cast'):
        for row in catalog.options('character', group_key, types=normalized):
            if row['id'] in _SPECIAL_CHARACTER_MECHANISM_IDS:
                rel = 'optional' if row['id'] == 'PLOT_MECHANISM_TEAM' else supernatural_char_rel
                special_mechanisms.append(_flat_item(row, 'character', '特色主角/团队机制', relevance=rel))
    # Event crisis mechanisms (dungeon, contamination, alien, disaster, biochemical, main_god, rule_task)
    for row in catalog.options('hook', 'hook.group.event_crisis_mechanisms', types=normalized):
        special_mechanisms.append(_flat_item(row, 'hook', '特殊危机机制'))
    special_mechanisms = _sort_items(special_mechanisms)

    # 4) Narrative viewpoint & timeline choices ONLY (no universal anchors/dialogue/sensory basics)
    narration_groups = {g['key']: g for g in catalog.options('narration', types=normalized)}
    viewpoint_choices: list[dict[str, Any]] = []
    for gkey in _VIEWPOINT_NARRATION_GROUPS:
        group = narration_groups.get(gkey)
        if not group:
            continue
        label = group.get('short_name') or group['name']
        for child in group.get('children', ()):
            viewpoint_choices.append(_flat_item(child, 'narration', label, relevance='primary' if gkey == 'narration.group.viewpoint' else 'optional'))

    # 5) Tones & Styles (flat inline directly selectable, genre-prioritized)
    tones = _sort_items([_flat_item(r, 'tone', '语气基调') for r in catalog.options('tone', 'tone.group.types', types=normalized)])
    styles = _sort_items([_flat_item(r, 'style', '文风质感') for r in catalog.options('style', 'style.group.types', types=normalized)])

    from nw.craft_specs import recommend_all_craft_setup
    from nw.voice_specs import (
        VOICE_KNOBS,
        default_voice_base_id,
        recommend_voice_bases,
    )
    craft_specs_setup = recommend_all_craft_setup(
        normalized, target_words=target_words, library=library, combo_id=cid or None,
    )
    ranked_voices = recommend_voice_bases(normalized)
    recommended_voice_id = default_voice_base_id(normalized)
    if isinstance(combo_playbook, dict) and combo_playbook.get('locked') and isinstance(combo_playbook.get('pillar_mold'), dict):
        pm = combo_playbook['pillar_mold']
        for dom in ('world', 'cast', 'plot_pacing', 'voice'):
            if dom in craft_specs_setup and isinstance(pm.get(dom), dict) and pm[dom].get('base_id'):
                craft_specs_setup[dom]['recommended_base_id'] = pm[dom]['base_id']
                if dom == 'voice':
                    recommended_voice_id = pm[dom]['base_id']
    available_fingerprints = list(craft_specs_setup['voice']['available_fingerprints'])

    voice_setup = {
        'recommended_base_id': recommended_voice_id,
        'voice_bases': ranked_voices,
        'knobs': deepcopy(VOICE_KNOBS),
        'available_fingerprints': available_fingerprints,
    }

    # 8) Genre scope summary for downstream creation_plan injection
    world_oos = [c['short_name'] for c in world_bp.get('categories', ()) if c['relevance'] == 'out_of_scope']
    genre_scope = {
        'type_ids': normalized,
        'world_resources': world_bp.get('resource_profile', {}),
        'world_excluded_domains': world_oos,
        'character_focus': char_bp.get('cast_profile', {}),
        'plot_focus': plot_bp.get('plot_profile', {}),
        'craft_focus': craft_bp.get('craft_profile', {}),
    }

    genre_bound_materials: dict[str, Any] = {
        'has_bound_materials': False,
        'book_count': 0, 'method_count': 0, 'technique_count': 0,
        'fingerprint_count': 0, 'excerpt_count': 0, 'module_count': 0,
        'atlas_count': 0, 'attitude_count': 0, 'expression_count': 0, 'card_count': 0,
        'ready_steps': 0, 'total_steps': 6,
        'books': [], 'methods': [], 'techniques': [], 'fingerprints': [], 'modules': [],
        'craft_highlights': [],
    }
    if cid and library is not None and hasattr(library, 'get_combo'):
        try:
            cd = library.get_combo(cid)
            ca = (cd or {}).get('assets') if isinstance(cd, dict) else {}
            cnt = ca.get('counts') if isinstance(ca, dict) else {}
            pb_ready = int(combo_playbook.get('ready_steps') or 0) if isinstance(combo_playbook, dict) else 0
            genre_bound_materials = {
                'has_bound_materials': bool(ca.get('has_assets')),
                'book_count': int(cnt.get('books') or 0),
                'method_count': int(cnt.get('methods') or 0),
                'technique_count': int(cnt.get('techniques') or 0),
                'fingerprint_count': int(cnt.get('fingerprints') or 0),
                'excerpt_count': int(cnt.get('excerpts') or 0),
                'module_count': 0,
                'atlas_count': int(cnt.get('atlas') or 0),
                'attitude_count': int(cnt.get('attitudes') or 0),
                'expression_count': int(cnt.get('expressions') or 0),
                'card_count': int(cnt.get('atlas') or 0) + int(cnt.get('attitudes') or 0) + int(cnt.get('expressions') or 0),
                'ready_steps': pb_ready,
                'total_steps': 6,
                'books': list(ca.get('books') or ())[:6],
                'methods': list(ca.get('methods') or ())[:10],
                'techniques': list(ca.get('techniques') or ())[:10],
                'fingerprints': list(ca.get('fingerprints') or ())[:8],
                'modules': [],
                'craft_highlights': [
                    f"[{tc.get('craft_dimension_name') or tc.get('craft_dimension') or '技法'}] {tc.get('title', '')}"
                    for tc in (ca.get('techniques') or ())[:10] if isinstance(tc, dict) and tc.get('title')
                ],
            }
        except Exception:
            pass
    elif library is not None and normalized and hasattr(library, 'type_corpus_bindings'):
        seen_books: dict[str, dict] = {}
        seen_methods: dict[str, dict] = {}
        seen_techs: dict[str, dict] = {}
        seen_fps: dict[str, dict] = {}
        seen_mods: dict[str, dict] = {}
        seen_highlights: list[str] = []
        ready_steps: set[str] = set()
        max_ready_steps = 0
        max_excerpts = 0
        max_tech_count = 0
        max_atlas = 0
        max_att = 0
        max_expr = 0
        for tid in normalized:
            try:
                b = library.type_corpus_bindings(tid)
            except Exception:
                continue
            for item in b.get('books') or ():
                seen_books[item['id']] = item
            for item in b.get('methods') or ():
                seen_methods[item['id']] = item
                ready_steps.update(item.get('stages') or ())
            for item in b.get('techniques') or ():
                seen_techs[item['id']] = item
            for item in b.get('fingerprints') or ():
                seen_fps[item['id']] = item
            for item in b.get('modules') or ():
                seen_mods[item.get('id') or item.get('name', '')] = item
            for hl in b.get('craft_highlights') or ():
                if hl and hl not in seen_highlights:
                    seen_highlights.append(hl)
            max_excerpts = max(max_excerpts, int(b.get('excerpt_count') or 0))
            max_tech_count = max(max_tech_count, int(b.get('technique_count') or 0))
            max_atlas = max(max_atlas, int(b.get('atlas_count') or 0))
            max_att = max(max_att, int(b.get('attitude_count') or 0))
            max_expr = max(max_expr, int(b.get('expression_count') or 0))
            max_ready_steps = max(max_ready_steps, int(b.get('ready_steps') or 0))
        eff_tech_count = max(max_tech_count, len(seen_techs))
        eff_card_count = max_atlas + max_att + max_expr
        genre_bound_materials = {
            'has_bound_materials': bool(
                seen_books or seen_methods or eff_tech_count or seen_fps or max_excerpts or seen_mods or eff_card_count
            ),
            'book_count': len(seen_books),
            'method_count': len(seen_methods),
            'technique_count': eff_tech_count,
            'fingerprint_count': len(seen_fps),
            'excerpt_count': max_excerpts,
            'module_count': len(seen_mods),
            'atlas_count': max_atlas,
            'attitude_count': max_att,
            'expression_count': max_expr,
            'card_count': eff_card_count,
            'ready_steps': max(len(ready_steps), max_ready_steps),
            'total_steps': 6,
            'books': list(seen_books.values())[:6],
            'methods': list(seen_methods.values())[:10],
            'techniques': list(seen_techs.values())[:10],
            'fingerprints': list(seen_fps.values())[:8],
            'modules': list(seen_mods.values())[:6],
            'craft_highlights': seen_highlights[:10],
        }

    ai_defaults = auto_select_genre_preferences(
        normalized, library=library, target_words=target_words, combo_id=cid or None,
    )
    return {
        'version': 2,
        'types': normalized,
        **({'combo_id': cid} if cid else {}),
        **({'combo_playbook': combo_playbook} if combo_playbook else {}),
        'auto_enforced_capabilities': list(deepcopy(AUTO_ENFORCED_CAPABILITIES)),
        'genre_scope': genre_scope,
        'genre_bound_materials': genre_bound_materials,
        'selection_limits': catalog.wizard_selection_limits(),
        'voice_setup': voice_setup,
        'craft_specs_setup': craft_specs_setup,
        'sections': {
            'structures': structures,
            'mechanisms': mechanisms,
            'special_mechanisms': special_mechanisms,
            'viewpoint_choices': viewpoint_choices,
            'tones': tones,
            'styles': styles,
        },
        'ai_auto_defaults': ai_defaults,
    }


def auto_select_genre_preferences(
    types: list[str] | tuple[str, ...],
    *,
    library: Any = None,
    target_words: int | None = None,
    combo_id: str | None = None,
) -> dict[str, Any]:
    """Deterministically select clean, non-conflicting genre/combo-aligned defaults for AI Auto mode."""
    from nw.craft_specs import auto_select_craft_profiles

    cid = str(combo_id or '').strip()
    normalized = catalog.canonical_types(list(types)) if types else []
    craft_profiles = auto_select_craft_profiles(
        normalized, target_words=target_words, library=library, combo_id=cid or None,
    )
    if cid and library is not None and hasattr(library, 'get_combo_playbook'):
        try:
            pb = library.get_combo_playbook(cid)
            if isinstance(pb, dict) and pb.get('locked') and isinstance(pb.get('pillar_mold'), dict):
                for dom in ('world', 'cast', 'plot_pacing', 'voice'):
                    if isinstance(pb['pillar_mold'].get(dom), dict) and pb['pillar_mold'][dom].get('base_id'):
                        craft_profiles[dom] = deepcopy(pb['pillar_mold'][dom])
        except Exception:
            pass
    if not normalized:
        return {
            'structure_ids': [], 'mechanism_ids': [], 'tone_ids': [], 'style_ids': [],
            'voice_profile': craft_profiles['voice'],
            'craft_profiles': craft_profiles,
        }

    struct_children = catalog.options('structure', 'structure.group.types', types=normalized)
    primary_structs = [r['id'] for r in struct_children if r.get('relevance') == 'primary']
    # Never select both SINGLE_POV and MULTI_POV together
    picked_structs: list[str] = []
    for sid in primary_structs:
        if sid == 'NARRATIVE_STRUCTURE_MULTI_POV' and 'NARRATIVE_STRUCTURE_SINGLE_POV' in picked_structs:
            continue
        if sid == 'NARRATIVE_STRUCTURE_SINGLE_POV' and 'NARRATIVE_STRUCTURE_MULTI_POV' in picked_structs:
            continue
        picked_structs.append(sid)
        if len(picked_structs) >= 2:
            break

    hook_children = catalog.options('hook', 'hook.group.types', types=normalized)
    picked_mechs = [r['id'] for r in hook_children if r.get('relevance') == 'primary'][:2]

    tone_children = catalog.options('tone', 'tone.group.types', types=normalized)
    picked_tones = [r['id'] for r in tone_children if r.get('relevance') == 'primary'][:1]

    style_children = catalog.options('style', 'style.group.types', types=normalized)
    picked_styles = [r['id'] for r in style_children if r.get('relevance') == 'primary'][:2]
    # Avoid light+gritty competition in automatic defaults
    if 'STYLE_LIGHT' in picked_styles and 'STYLE_GRITTY' in picked_styles:
        picked_styles = [s for s in picked_styles if s != 'STYLE_GRITTY']

    return {
        'structure_ids': picked_structs,
        'mechanism_ids': picked_mechs,
        'tone_ids': picked_tones,
        'style_ids': picked_styles,
        'voice_profile': craft_profiles['voice'],
        'craft_profiles': craft_profiles,
    }


def genre_scope_for_stage(types: list[str] | tuple[str, ...], stage: str) -> dict[str, Any]:
    """Return concise genre-scoped craft guidance & exclusions for a specific creative stage."""
    normalized = catalog.canonical_types(list(types)) if types else []
    if not normalized:
        return {}
    if stage == 'story_cards':
        world = world_profile_for_types(normalized)
        cast = character_profile_for_types(normalized)
        return {
            **world.get('resource_profile', {}),
            'character_focus': cast.get('cast_profile', {}),
        }
    if stage in ('book_outline', 'volume_outline', 'chapter_card'):
        return dict(plot_profile_for_types(normalized).get('plot_profile', {}))
    if stage == 'draft_chapter':
        return dict(craft_profile_for_types(normalized).get('craft_profile', {}))
    return {}
