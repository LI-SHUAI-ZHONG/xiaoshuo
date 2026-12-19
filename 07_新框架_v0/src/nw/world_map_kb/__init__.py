"""Specialized World Map Design Knowledge Base (`世界地图专项知识库`).

Provides genre-, setting-, premise-, trope-, and combo-isolated spatial design
knowledge — covering spatial topology, flexible multi-level region hierarchies,
geographic vs. actual control ownership, special-nature zone design, autonomous
length/capacity scaling, protagonist opening-zone crafting, and deterministic
retrieval for the World Map Design step (`1W`).
"""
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
    ERA_NAMING_CRAFT,
    WORLD_MAP_CORE_PRINCIPLES,
    render_core_principles,
    select_naming_craft,
)
from nw.world_map_kb.retriever import (
    render_world_map_kb,
    resolve_world_map_selection,
    retrieve_world_map_kb,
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

__all__ = [
    'ALL_ATOMIC_TYPE_MAP_KB',
    'CHANNEL_SPATIAL_LENSES',
    'CURATED_COMBO_MAP_KB',
    'ERA_NAMING_CRAFT',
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
    'render_core_principles',
    'render_hierarchy_and_ownership_block',
    'render_scale_and_opening_block',
    'render_special_zones_block',
    'render_world_map_kb',
    'resolve_world_map_selection',
    'retrieve_world_map_kb',
    'select_naming_craft',
    'select_special_zones',
]
