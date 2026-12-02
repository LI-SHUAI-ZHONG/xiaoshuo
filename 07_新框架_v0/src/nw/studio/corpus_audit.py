"""8-Dimension Micro-Craft Taxonomy, 4D-Routed Technique Cards, and Full Coverage Auditor.

Provides:
  1. Canonical 8 micro-craft dimensions (`opening_hook`, `verbal_duel`, `inner_monologue_shift`,
     `spatial_camera`, `transition_craft`, `payoff_chain`, `plot_turn_design`, `diction_cadence`),
     scene/chapter slots, and usage modes (`write_technique`, `hard_guardrail`, `verified_excerpt`,
     `review_check`).
  2. `craft_technique_cards` SQLite table in `library.db` storing 4D-routed technique cards
     (genre_tags x target_steps x craft_dimension/scene_slot x usage_mode).
  3. `audit_material_coverage(conn, workspace_root, genre_ids=...)`: full demand coverage audit across
     all existing library assets (type_kb, type_concept_knowledge, craft_fingerprints,
     voice_fingerprints, verified_excerpts, production_methods, book_deconstruct_artifacts,
     craft_technique_cards, and workspace step_materials).
  4. `reclassify_existing_materials(conn, workspace_root)`: deterministically classifies and routes
     existing approved library materials into `craft_technique_cards` without extra LLM calls.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

from nw.studio.catalog import canonical_types, type_map
from nw.studio.library_util import encode, timestamp

SIX_STEPS: tuple[tuple[str, str], ...] = (
    ('book_outline', '第1步·书纲'),
    ('story_cards', '第2步·世界与人物卡'),
    ('volume_outline', '第3步·卷纲'),
    ('chapter_card', '第4步·章节卡'),
    ('draft_chapter', '第5步·写正文'),
    ('review_and_update', '第6步·审稿与更新'),
)
SIX_STEP_IDS: tuple[str, ...] = tuple(s[0] for s in SIX_STEPS)
SIX_STEP_LABELS: dict[str, str] = dict(SIX_STEPS)

MICRO_CRAFT_DIMENSIONS: tuple[dict[str, Any], ...] = (
    {
        'id': 'opening_hook',
        'name': '开场切入与立人',
        'layer': 'micro',
        'description': '前300–600字不靠科普直接拖入现场、立住主角欲望与眼下困境、抛出可读悬念。',
        'default_steps': ['book_outline', 'chapter_card', 'draft_chapter'],
        'scene_slots': ['opening', 'hook'],
        'keywords': ('开篇', '开场', '黄金三章', '首场', '切入', '第一页', '立人', '引入', '抛钩'),
    },
    {
        'id': 'verbal_duel',
        'name': '高压对峙与语言交锋',
        'layer': 'micro',
        'description': '潜台词、试探、反问、打断与立场碰撞；遮住名字也能从腔调和思路分清谁在说话。',
        'default_steps': ['story_cards', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['confrontation', 'dialogue'],
        'keywords': ('对白', '对话', '语言', '交锋', '对峙', '试探', '潜台词', '声线', '腔调', '呛声', '反问', '谈判', '博弈'),
    },
    {
        'id': 'inner_monologue_shift',
        'name': '情绪波动与内心博弈',
        'layer': 'micro',
        'description': '带着入场心情与自身认知，受他人言行或局势刺激产生实时情绪起伏、算计、动摇与决策拐点。',
        'default_steps': ['chapter_card', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['emotional_shock', 'confrontation'],
        'keywords': ('内心', '心理', '情绪', '心境', '心情', '动摇', '猜疑', '自嘲', '憋屈', '冲击', '应激', '算计'),
    },
    {
        'id': 'spatial_camera',
        'name': '空间镜头与画面感',
        'layer': 'micro',
        'description': '空间坐标、站位高低距离、视线/声响移焦、爆发实拍三拍特写，杜绝真空白板对白。',
        'default_steps': ['draft_chapter', 'review_and_update'],
        'scene_slots': ['action_reveal', 'confrontation', 'opening'],
        'keywords': ('画面', '镜头', '空间', '站位', '特写', '五感', '感官', '动作', '细节', '实景', '意象', '打斗', '拆招'),
    },
    {
        'id': 'transition_craft',
        'name': '转场时机与无痕切场',
        'layer': 'micro',
        'description': '砍掉无效赶路过场，用物件/声响/未落话头切场，大战后用缓冲轻戏调节奏，跨时空硬切前两句落稳新处境。',
        'default_steps': ['volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['transition', 'pacing', 'daily_light'],
        'keywords': ('转场', '切场', '跳时', '过渡', '承接', '缓冲', '留白', '快慢', '详略', '收束', '坊市', '闭关', '整理战利品'),
    },
    {
        'id': 'payoff_chain',
        'name': '爽点设计与代入兑现',
        'layer': 'micro',
        'description': '受压/轻视→主角凭本事筹码反制→实利落袋+旁人/权威失态与态度倒转，主角全程握主导权。',
        'default_steps': ['volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['payoff', 'climax'],
        'keywords': ('爽点', '打脸', '反杀', '兑现', '翻盘', '高潮', '筹码', '收益', '震惊', '失态', '压抑', '解气', '扮猪吃虎'),
    },
    {
        'id': 'plot_turn_design',
        'name': '剧情走向、信息差与伏笔',
        'layer': 'micro',
        'description': '局面位移、配角因私心传递信息、信息差反转、伏笔埋设与合理回收、章尾真钩子。',
        'default_steps': ['book_outline', 'volume_outline', 'chapter_card'],
        'scene_slots': ['twist', 'foreshadow', 'hook'],
        'keywords': ('伏笔', '反转', '信息差', '钩子', '局面', '走向', '因果', '悬念', '主线', '卷纲', '冲突', '代价'),
    },
    {
        'id': 'diction_cadence',
        'name': '用词密度与句式呼吸',
        'layer': 'micro',
        'description': '贴合题材的文白寄存器、长短句呼吸切换、去翻译腔与去AI套式、日常轻戏烟火趣味。',
        'default_steps': ['draft_chapter', 'review_and_update'],
        'scene_slots': ['voice', 'daily_light'],
        'keywords': ('用词', '句式', '语感', '文风', '节奏', '呼吸', '烟火', '白描', '口语', '文白', '日常', '反差'),
    },
    # --- 6 Long-Form Macro/Structural Craft Dimensions + 1 Open Discovery Slot ---
    {
        'id': 'arc_dungeon',
        'name': '副本与卷级闭环设计',
        'layer': 'macro',
        'description': '秘境/大比/拍卖/战场/案件等单元副本的「入局→规则限制与多方博弈→高潮收割→出局善后与声望涨落」完整闭环。',
        'default_steps': ['book_outline', 'volume_outline', 'chapter_card'],
        'scene_slots': ['dungeon_arc', 'climax', 'payoff'],
        'keywords': ('副本', '秘境', '试炼', '大比', '拍卖会', '入局', '破局', '出局', '善后', '夺宝', '卷级', '阶段目标', '分卷'),
    },
    {
        'id': 'map_switch_macro',
        'name': '换地图与宏观架构递进',
        'layer': 'macro',
        'description': '金字塔分层世界、旧图登顶降维打击→新图底层重启的战力软重置、核心金手指/资产跨图继承与旧友离去的沧桑感。',
        'default_steps': ['book_outline', 'volume_outline'],
        'scene_slots': ['map_switch', 'climax'],
        'keywords': ('换地图', '飞升', '传送', '新地图', '上位面', '下位面', '分层', '金字塔', '跨界', '战力重置', '核心资产继承', '沧桑'),
    },
    {
        'id': 'progression_economy',
        'name': '升级体系与资源经济闭环',
        'layer': 'macro',
        'description': '境界鸿沟与特权可视化、资源稀缺→获取→消耗→瓶颈突破闭环、能力代价与反噬、战力膨胀控制。',
        'default_steps': ['book_outline', 'story_cards', 'volume_outline'],
        'scene_slots': ['progression', 'world_rule'],
        'keywords': ('升级', '境界', '突破', '瓶颈', '资源', '稀缺', '闭环', '灵石', '丹药', '炼器', '功法', '特权', '战力膨胀', '经济'),
    },
    {
        'id': 'expectation_emotion',
        'name': '预期管理与情绪曲线设计',
        'layer': 'macro',
        'description': '风险前置与代价明码标价、倒计时压迫→隐忍布局→绝地爆发→旁人可视化重评→余韵冷却的波浪曲线，以及主角人设承诺兑现。',
        'default_steps': ['volume_outline', 'chapter_card', 'draft_chapter'],
        'scene_slots': ['expectation', 'payoff', 'emotional_shock'],
        'keywords': ('预期管理', '情绪曲线', '风险前置', '倒计时', '蓄力', '隐忍', '稳健', '余韵', '人设兑现', '底牌', '波浪', '压抑'),
    },
    {
        'id': 'faction_foreshadow',
        'name': '因果网、势力博弈与长线伏笔',
        'layer': 'macro',
        'description': '「计划→意外→底牌反杀」因果链、多方势力互相掣肘关系网（杜绝打完小的来老的）、草蛇灰线跨百章埋收。',
        'default_steps': ['book_outline', 'story_cards', 'volume_outline', 'chapter_card'],
        'scene_slots': ['faction_web', 'foreshadow', 'twist'],
        'keywords': ('势力', '关系网', '因果链', '计划', '意外', '多线', '草蛇灰线', '长线伏笔', '回收', '旧人重逢', '掣肘', '暗线'),
    },
    {
        'id': 'living_cast',
        'name': '立体人物、高智商反派与生态配角',
        'layer': 'macro',
        'description': '主角核心执念与行为逻辑、高智商不降智反派的独立利益推演、有独立人生轨迹的非工具人配角群像与宿命感。',
        'default_steps': ['story_cards', 'chapter_card', 'review_and_update'],
        'scene_slots': ['cast_craft', 'confrontation'],
        'keywords': ('群像', '配角', '非工具人', '生态', '反派', '不降智', '执念', '动机', '过客', '人物弧', '强标签', '反差萌'),
    },
    {
        'id': 'open_discovery',
        'name': '开放发现与特色奇巧写法',
        'layer': 'open',
        'description': '不受固定维度限制，自由收纳原作中任意高价值的独创写法（如奇观营造、战斗拆招、交易心理战、悬疑误导、喜剧反差等）。',
        'default_steps': ['volume_outline', 'chapter_card', 'draft_chapter'],
        'scene_slots': ['open_craft', 'pacing', 'voice'],
        'keywords': ('奇巧', '独创', '自由发现', '交易', '心理战', '奇观', '误导', '反差', '喜剧', '拆招', '套路反转'),
    },
)

MICRO_CRAFT_MAP: dict[str, dict[str, Any]] = {d['id']: d for d in MICRO_CRAFT_DIMENSIONS}
MICRO_CRAFT_IDS: tuple[str, ...] = tuple(d['id'] for d in MICRO_CRAFT_DIMENSIONS)
CORE_MICRO_CRAFT_IDS: tuple[str, ...] = tuple(d['id'] for d in MICRO_CRAFT_DIMENSIONS if d.get('layer') == 'micro')

SCENE_SLOT_LABELS: dict[str, str] = {
    'opening': '开篇黄金三章',
    'confrontation': '高压对峙交锋',
    'dialogue': '日常与机锋对白',
    'action_reveal': '动作爆发与能力亮相',
    'emotional_shock': '情绪冲击与内心转折',
    'transition': '跨时空转场与缓冲',
    'payoff': '爽点反杀与收益兑现',
    'climax': '卷末/阶段大高潮',
    'twist': '信息差与剧情反转',
    'foreshadow': '伏笔埋设与回收',
    'hook': '章尾追读钩子',
    'daily_light': '日常轻戏与群像烟火',
    'voice': '全篇用词与语感基调',
    'pacing': '节拍张弛与详略控制',
    'dungeon_arc': '副本/秘境/大比闭环',
    'map_switch': '换地图与位面跃迁',
    'progression': '升级突破与资源经济',
    'world_rule': '世界硬规则与代价约束',
    'expectation': '预期管理与情绪蓄放',
    'faction_web': '势力博弈与因果网',
    'cast_craft': '立体群像与高智商反派',
    'open_craft': '开放发现特色技法',
}

USAGE_MODES: dict[str, str] = {
    'write_technique': '写前可参考技法',
    'hard_guardrail': '硬约束防跑偏红线',
    'verified_excerpt': '三检匿名实文范例',
    'review_check': '第6步审稿核查项',
}

CRAFT_TECHNIQUE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS craft_technique_cards (
 id TEXT PRIMARY KEY,
 source_kind TEXT NOT NULL DEFAULT 'manual',
 source_id TEXT NOT NULL DEFAULT '',
 title TEXT NOT NULL,
 genre_tags_json TEXT NOT NULL DEFAULT '[]',
 excluded_genres_json TEXT NOT NULL DEFAULT '[]',
 target_steps_json TEXT NOT NULL DEFAULT '["draft_chapter"]',
 craft_dimension TEXT NOT NULL DEFAULT 'diction_cadence',
 scene_slot TEXT NOT NULL DEFAULT 'voice',
 usage_mode TEXT NOT NULL DEFAULT 'write_technique',
 pattern_text TEXT NOT NULL,
 boundary_text TEXT NOT NULL DEFAULT '',
 example_quote TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'approved',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS craft_tech_dim_status ON craft_technique_cards(craft_dimension, status);
CREATE INDEX IF NOT EXISTS craft_tech_slot ON craft_technique_cards(scene_slot, usage_mode);
'''


def infer_craft_dimension(text: str, *, track: str = '', scene_function: str = '') -> str:
    """Deterministically infer one of the 8 micro-craft dimensions from text/track/scene_function."""
    sf_map = {
        'opening_hook': 'opening_hook',
        'confrontation': 'verbal_duel',
        'action_reveal': 'spatial_camera',
        'emotional_shock': 'inner_monologue_shift',
        'dialogue_daily': 'diction_cadence',
        'golden_three': 'opening_hook',
        'hook_aftermath': 'plot_turn_design',
        'chapter_split_rhythm': 'transition_craft',
        'protagonist_arc': 'inner_monologue_shift',
        'antagonist_logic': 'verbal_duel',
        'supporting_relation': 'plot_turn_design',
        'rule_limit': 'plot_turn_design',
        'resource_cost': 'payoff_chain',
        'opening_reveal': 'opening_hook',
    }
    blob = str(text or '')
    scores: dict[str, int] = {dim['id']: 0 for dim in MICRO_CRAFT_DIMENSIONS}
    for dim in MICRO_CRAFT_DIMENSIONS:
        for kw in dim['keywords']:
            if kw in blob:
                scores[dim['id']] += 2
    if scene_function in sf_map:
        scores[sf_map[scene_function]] += 3
    best_id, best_score = max(scores.items(), key=lambda kv: kv[1])
    if best_score > 0:
        return best_id
    track_fallback = {
        'genre_world_rules': 'plot_turn_design',
        'character_conflict': 'inner_monologue_shift',
        'opening_plot_hooks': 'plot_turn_design',
        'scene_prose_craft': 'diction_cadence',
    }
    return track_fallback.get(track, 'diction_cadence')


def infer_scene_slot(dimension: str, text: str = '', scene_function: str = '') -> str:
    if scene_function in SCENE_SLOT_LABELS:
        return scene_function
    dim = MICRO_CRAFT_MAP.get(dimension) or MICRO_CRAFT_DIMENSIONS[0]
    blob = str(text or '')
    for slot in dim['scene_slots']:
        if slot == 'opening' and any(k in blob for k in ('开篇', '开场', '黄金三章', '第一页')):
            return 'opening'
        if slot == 'hook' and any(k in blob for k in ('钩子', '章尾', '章末', '悬念')):
            return 'hook'
        if slot == 'foreshadow' and any(k in blob for k in ('伏笔', '铺垫', '回收', '草蛇灰线')):
            return 'foreshadow'
        if slot == 'climax' and any(k in blob for k in ('高潮', '卷末', '决战')):
            return 'climax'
        if slot == 'daily_light' and any(k in blob for k in ('日常', '轻松', '幽默', '烟火', '坊市', '闭关', '缓冲')):
            return 'daily_light'
        if slot == 'dungeon_arc' and any(k in blob for k in ('副本', '秘境', '试炼', '大比', '拍卖')):
            return 'dungeon_arc'
        if slot == 'map_switch' and any(k in blob for k in ('换地图', '飞升', '传送', '新地图', '上位面')):
            return 'map_switch'
        if slot == 'progression' and any(k in blob for k in ('升级', '境界', '突破', '瓶颈', '资源')):
            return 'progression'
        if slot == 'expectation' and any(k in blob for k in ('预期', '风险前置', '倒计时', '情绪曲线', '隐忍')):
            return 'expectation'
        if slot == 'faction_web' and any(k in blob for k in ('势力', '因果链', '关系网', '多线')):
            return 'faction_web'
        if slot == 'cast_craft' and any(k in blob for k in ('群像', '非工具人', '反派', '执念', '配角')):
            return 'cast_craft'
    return dim['scene_slots'][0]


def infer_usage_mode(text: str, *, explicit: str = '', is_redline: bool = False, is_excerpt: bool = False) -> str:
    if explicit in USAGE_MODES:
        return explicit
    if is_excerpt:
        return 'verified_excerpt'
    blob = str(text or '')
    if is_redline or any(k in blob for k in ('严禁', '红线', '禁忌', '不得', '避免')):
        return 'hard_guardrail'
    if any(k in blob for k in ('审稿', '核查', '自检', '排查', '最小改法')):
        return 'review_check'
    return 'write_technique'


def normalize_target_steps(raw_steps: Any, *, dimension: str) -> list[str]:
    if isinstance(raw_steps, list):
        clean = [str(s).strip() for s in raw_steps if str(s).strip() in SIX_STEP_LABELS]
        if clean:
            return list(dict.fromkeys(clean))
    dim = MICRO_CRAFT_MAP.get(dimension)
    return list(dim['default_steps']) if dim else ['draft_chapter']


def _card_id(source_kind: str, source_id: str, title: str, dimension: str) -> str:
    digest = hashlib.sha256(f'{source_kind}|{source_id}|{title}|{dimension}'.encode('utf-8')).hexdigest()[:14]
    return f'ctc-{digest}'


def upsert_craft_technique_card(
    conn: sqlite3.Connection,
    *,
    title: str,
    pattern_text: str,
    genre_tags: list[str] | tuple[str, ...] = (),
    excluded_genres: list[str] | tuple[str, ...] = (),
    target_steps: list[str] | tuple[str, ...] = (),
    craft_dimension: str = '',
    scene_slot: str = '',
    usage_mode: str = '',
    boundary_text: str = '',
    example_quote: str = '',
    source_kind: str = 'manual',
    source_id: str = '',
    status: str = 'approved',
    card_id: str | None = None,
    ts: str | None = None,
    combo_id: str = '',
) -> dict[str, Any]:
    """Insert or update a 4D-routed micro-craft technique card."""
    title_clean = str(title or '').strip()[:100]
    pattern_clean = str(pattern_text or '').strip()[:600]
    if not title_clean or not pattern_clean:
        raise ValueError('技法卡片必须包含标题和可执行写法内容')
    dim = craft_dimension if craft_dimension in MICRO_CRAFT_MAP else infer_craft_dimension(f'{title_clean} {pattern_clean}')
    slot = scene_slot if scene_slot in SCENE_SLOT_LABELS else infer_scene_slot(dim, f'{title_clean} {pattern_clean}')
    mode = infer_usage_mode(f'{title_clean} {pattern_clean} {boundary_text}', explicit=usage_mode)
    steps = normalize_target_steps(list(target_steps), dimension=dim)
    from nw.studio import catalog as _cat
    tmap = _cat.type_map()
    norm_genres = canonical_types(list(dict.fromkeys([g for g in (genre_tags or ()) if g in tmap]))[:8]) if genre_tags else []
    norm_excl = list(dict.fromkeys([g for g in (excluded_genres or ()) if g in tmap]))
    cid = card_id or _card_id(source_kind, source_id, title_clean, dim)
    now = ts or timestamp()
    existing = conn.execute('SELECT created_at FROM craft_technique_cards WHERE id=?', (cid,)).fetchone()
    created = existing['created_at'] if existing else now
    cols = {r[1] for r in conn.execute('PRAGMA table_info(craft_technique_cards)').fetchall()}
    if 'combo_id' in cols:
        conn.execute(
            '''INSERT OR REPLACE INTO craft_technique_cards
               (id, source_kind, source_id, title, genre_tags_json, excluded_genres_json,
                target_steps_json, craft_dimension, scene_slot, usage_mode,
                pattern_text, boundary_text, example_quote, status, created_at, updated_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid,
                str(source_kind or 'manual')[:40],
                str(source_id or '')[:80],
                title_clean,
                encode(norm_genres),
                encode(norm_excl),
                encode(steps),
                dim,
                slot,
                mode,
                pattern_clean,
                str(boundary_text or '').strip()[:300],
                str(example_quote or '').strip()[:240],
                status if status in ('approved', 'draft', 'disabled') else 'approved',
                created,
                now,
                str(combo_id or '').strip()[:40],
            ),
        )
    else:
        conn.execute(
            '''INSERT OR REPLACE INTO craft_technique_cards
               (id, source_kind, source_id, title, genre_tags_json, excluded_genres_json,
                target_steps_json, craft_dimension, scene_slot, usage_mode,
                pattern_text, boundary_text, example_quote, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid,
                str(source_kind or 'manual')[:40],
                str(source_id or '')[:80],
                title_clean,
                encode(norm_genres),
                encode(norm_excl),
                encode(steps),
                dim,
                slot,
                mode,
                pattern_clean,
                str(boundary_text or '').strip()[:300],
                str(example_quote or '').strip()[:240],
                status if status in ('approved', 'draft', 'disabled') else 'approved',
                created,
                now,
            ),
        )
    return {
        'id': cid,
        'source_kind': str(source_kind or 'manual'),
        'source_id': str(source_id or ''),
        'combo_id': str(combo_id or '').strip()[:40],
        'title': title_clean,
        'genre_tags': norm_genres,
        'scope': 'universal' if not norm_genres else 'genre_specific',
        'excluded_genres': norm_excl,
        'target_steps': steps,
        'craft_dimension': dim,
        'craft_dimension_name': MICRO_CRAFT_MAP[dim]['name'],
        'scene_slot': slot,
        'scene_slot_name': SCENE_SLOT_LABELS.get(slot, slot),
        'usage_mode': mode,
        'usage_mode_name': USAGE_MODES.get(mode, mode),
        'pattern_text': pattern_clean,
        'boundary_text': str(boundary_text or '').strip()[:300],
        'example_quote': str(example_quote or '').strip()[:240],
        'status': status,
        'created_at': created,
        'updated_at': now,
    }


def list_craft_technique_cards(
    conn: sqlite3.Connection,
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    step_id: str | None = None,
    craft_dimension: str | None = None,
    scene_slot: str | None = None,
    usage_mode: str | None = None,
    status: str | None = 'approved',
    limit: int = 80,
    include_universal: bool = True,
    diverse: bool = False,
    prefer_slots: list[str] | tuple[str, ...] | None = None,
    query_text: str = '',
    combo_id: str = '',
) -> list[dict[str, Any]]:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'craft_technique_cards' not in tables:
        return []
    cid_filter = str(combo_id or '').strip()
    cols = {r[1] for r in conn.execute('PRAGMA table_info(craft_technique_cards)').fetchall()}
    if cid_filter and 'combo_id' not in cols:
        return []
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append('status=?')
        params.append(status)
    if cid_filter:
        # Strict exact-match combo mode: ZERO borrowing from parent genres, other combos, or generic seeds!
        clauses.append('combo_id=?')
        params.append(cid_filter)
        clauses.append("source_kind!='builtin_genre_seed'")
    if craft_dimension:
        clauses.append('craft_dimension=?')
        params.append(craft_dimension)
    if scene_slot:
        clauses.append('scene_slot=?')
        params.append(scene_slot)
    if usage_mode:
        clauses.append('usage_mode=?')
        params.append(usage_mode)
    sql = 'SELECT * FROM craft_technique_cards'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY updated_at DESC'
    rows = conn.execute(sql, params).fetchall()
    want_raw = [] if cid_filter else (list(genre_ids) if genre_ids else [])
    want_genres = set(canonical_types(want_raw)) if want_raw else set()
    want_subs = {g for g in want_genres if str(g).startswith('SUB_')}
    pref_slots = set(prefer_slots or ())
    q_tokens = [tok for tok in str(query_text or '').split() if len(tok) >= 2][:12]

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx_row, r in enumerate(rows):
        gtags = json.loads(r['genre_tags_json'] or '[]')
        excl = set(json.loads(r['excluded_genres_json'] or '[]'))
        steps = json.loads(r['target_steps_json'] or '[]')
        is_universal = not gtags
        if want_genres:
            if excl & want_genres:
                continue
            if is_universal:
                if not include_universal:
                    continue
            elif not (set(gtags) & want_genres):
                continue
        if step_id and steps and step_id not in steps:
            continue
        dim = r['craft_dimension']
        card = {
            'id': r['id'],
            'source_kind': r['source_kind'],
            'source_id': r['source_id'],
            'combo_id': str(r['combo_id'] or '') if 'combo_id' in set(r.keys()) else '',
            'title': r['title'],
            'genre_tags': gtags,
            'scope': 'universal' if is_universal else 'genre_specific',
            'excluded_genres': list(excl),
            'target_steps': steps,
            'craft_dimension': dim,
            'craft_dimension_name': (MICRO_CRAFT_MAP.get(dim) or {}).get('name', dim),
            'scene_slot': r['scene_slot'],
            'scene_slot_name': SCENE_SLOT_LABELS.get(r['scene_slot'], r['scene_slot']),
            'usage_mode': r['usage_mode'],
            'usage_mode_name': USAGE_MODES.get(r['usage_mode'], r['usage_mode']),
            'pattern_text': r['pattern_text'],
            'boundary_text': r['boundary_text'],
            'example_quote': r['example_quote'],
            'status': r['status'],
            'created_at': r['created_at'],
            'updated_at': r['updated_at'],
        }
        score = 0.0
        if want_genres:
            gset = set(gtags)
            if want_subs and (gset & want_subs):
                score += 32.0
            elif gset & want_genres:
                score += 22.0
            elif is_universal:
                score += 14.0
        # Real decomposed/book-sourced cards get slight freshness priority over static builtin seeds when tied
        if r['source_kind'] in ('targeted_decomp', 'reverse_probe', 'emotion_module'):
            score += 4.0
        if pref_slots and r['scene_slot'] in pref_slots:
            score += 10.0
        if q_tokens:
            blob = f"{r['title']} {r['pattern_text']} {r['boundary_text']}"
            score += sum(3.0 for tok in q_tokens if tok in blob)
        scored.append((score, -idx_row, card))

    if not scored:
        return []

    if want_genres or pref_slots or q_tokens or diverse:
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

    if not diverse or len(scored) <= 1:
        return [item[2] for item in scored[:limit]]

    # Dimension-diverse + genre/universal interleaved selection so ANY prefix slice [:k] gets rich multi-angle craft!
    seen_ids: set[str] = set()
    dim_counts_sel: dict[str, int] = {}

    genre_pool = [c for _, _, c in scored if c['scope'] == 'genre_specific']
    univ_pool = [c for _, _, c in scored if c['scope'] == 'universal']
    target_univ = min(len(univ_pool), max(1, limit // 3)) if (want_genres and univ_pool and limit >= 3) else 0
    target_genre = max(0, limit - target_univ) if want_genres else limit

    def _pick_diverse_bucket(pool: list[dict[str, Any]], quota: int) -> list[dict[str, Any]]:
        picked: list[dict[str, Any]] = []
        if quota <= 0:
            return picked
        for c in pool:
            if len(picked) >= quota:
                break
            if c['id'] in seen_ids:
                continue
            if dim_counts_sel.get(c['craft_dimension'], 0) == 0:
                picked.append(c)
                seen_ids.add(c['id'])
                dim_counts_sel[c['craft_dimension']] = 1
        for c in pool:
            if len(picked) >= quota:
                break
            if c['id'] in seen_ids:
                continue
            picked.append(c)
            seen_ids.add(c['id'])
            dim_counts_sel[c['craft_dimension']] = dim_counts_sel.get(c['craft_dimension'], 0) + 1
        return picked

    if want_genres:
        picked_g = _pick_diverse_bucket(genre_pool, target_genre)
        picked_u = _pick_diverse_bucket(univ_pool, target_univ)
        # Interleave (2 genre : 1 universal) so callers taking any prefix [:k] get both tiers!
        selected: list[dict[str, Any]] = []
        gi = ui = 0
        while (gi < len(picked_g) or ui < len(picked_u)) and len(selected) < limit:
            for _ in range(2):
                if gi < len(picked_g) and len(selected) < limit:
                    selected.append(picked_g[gi])
                    gi += 1
            if ui < len(picked_u) and len(selected) < limit:
                selected.append(picked_u[ui])
                ui += 1
        if len(selected) < limit:
            selected.extend(_pick_diverse_bucket([c for _, _, c in scored], limit - len(selected)))
    else:
        selected = _pick_diverse_bucket([c for _, _, c in scored], limit)

    return selected[:limit]


def reclassify_existing_materials(
    conn: sqlite3.Connection,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """Scan existing approved library materials and route them into 4D `craft_technique_cards` (0-Token)."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    created_or_updated = 0
    by_source: dict[str, int] = {
        'craft_fingerprints': 0,
        'voice_fingerprints': 0,
        'verified_excerpts': 0,
        'production_methods': 0,
        'book_deconstruct_artifacts': 0,
    }
    ts = timestamp()

    book_combos: dict[str, str] = {}
    if 'staging_books' in tables:
        sb_cols = {c[1] for c in conn.execute('PRAGMA table_info(staging_books)').fetchall()}
        if 'combo_id' in sb_cols:
            for br in conn.execute('SELECT id, combo_id FROM staging_books').fetchall():
                if br['combo_id']:
                    book_combos[str(br['id'])] = str(br['combo_id'])

    def _row_combo(r: sqlite3.Row, fallback_book_id: str = '') -> str:
        rkeys = set(r.keys())
        cid = str(r['combo_id'] or '').strip() if 'combo_id' in rkeys else ''
        if cid:
            return cid
        bid = fallback_book_id or (str(r['book_id'] or '').strip() if 'book_id' in rkeys else '')
        return book_combos.get(bid, '')

    method_origin_books: dict[str, str] = {}
    if 'corpus_method_origins' in tables:
        for mr in conn.execute('SELECT method_id, book_id FROM corpus_method_origins').fetchall():
            if mr['book_id']:
                method_origin_books[str(mr['method_id'])] = str(mr['book_id'])

    # 1. craft_fingerprints (world / cast / plot_pacing)
    if 'craft_fingerprints' in tables:
        domain_steps = {
            'world': ['story_cards', 'chapter_card'],
            'cast': ['story_cards', 'chapter_card', 'review_and_update'],
            'plot_pacing': ['book_outline', 'volume_outline', 'chapter_card'],
        }
        rows = conn.execute("SELECT * FROM craft_fingerprints WHERE status='approved'").fetchall()
        for r in rows:
            body = json.loads(r['body_json'] or '{}')
            gtags = json.loads(r['type_tags_json'] or '[]')
            excl = json.loads(r['excluded_types_json'] or '[]')
            rcid = _row_combo(r)
            steps = domain_steps.get(r['domain'], ['chapter_card'])
            quote = ''
            spans = body.get('evidence_spans') or []
            if spans and isinstance(spans[0], dict):
                quote = str(spans[0].get('quote') or '')[:200]
            for idx, tech in enumerate((body.get('techniques') or ())[:4], 1):
                t = str(tech or '').strip()
                if not t:
                    continue
                dim = infer_craft_dimension(f"{r['title']} {t}")
                upsert_craft_technique_card(
                    conn,
                    title=f"{r['title']}·技法{idx}",
                    pattern_text=t,
                    genre_tags=gtags,
                    excluded_genres=excl,
                    target_steps=steps,
                    craft_dimension=dim,
                    scene_slot=infer_scene_slot(dim, t),
                    usage_mode='write_technique',
                    boundary_text='；'.join(str(x) for x in (body.get('drift_guards') or ())[:2]),
                    example_quote=quote,
                    source_kind='craft_fingerprint',
                    source_id=f"{r['id']}:t{idx}",
                    combo_id=rcid,
                    ts=ts,
                )
                created_or_updated += 1
                by_source['craft_fingerprints'] += 1
            for idx, guard in enumerate((body.get('drift_guards') or ())[:2], 1):
                g = str(guard or '').strip()
                if not g:
                    continue
                dim = infer_craft_dimension(f"{r['title']} {g}")
                upsert_craft_technique_card(
                    conn,
                    title=f"{r['title']}·防漂移红线{idx}",
                    pattern_text=g,
                    genre_tags=gtags,
                    excluded_genres=excl,
                    target_steps=[*steps, 'review_and_update'],
                    craft_dimension=dim,
                    scene_slot=infer_scene_slot(dim, g),
                    usage_mode='hard_guardrail',
                    example_quote=quote,
                    source_kind='craft_fingerprint_guard',
                    source_id=f"{r['id']}:g{idx}",
                    combo_id=rcid,
                    ts=ts,
                )
                created_or_updated += 1
                by_source['craft_fingerprints'] += 1

    # 2. voice_fingerprints
    if 'voice_fingerprints' in tables:
        rows = conn.execute("SELECT * FROM voice_fingerprints WHERE status='approved'").fetchall()
        for r in rows:
            body = json.loads(r['body_json'] or '{}')
            gtags = json.loads(r['type_tags_json'] or '[]')
            excl = json.loads(r['excluded_types_json'] or '[]')
            rcid = _row_combo(r)
            funcs = json.loads(r['scene_functions_json'] or '[]')
            sf = funcs[0] if funcs else ''
            quote = ''
            spans = body.get('evidence_spans') or []
            if spans and isinstance(spans[0], dict):
                quote = str(spans[0].get('quote') or '')[:200]
            for idx, tech in enumerate((body.get('techniques') or ())[:4], 1):
                t = str(tech or '').strip()
                if not t:
                    continue
                dim = infer_craft_dimension(f"{r['title']} {t}", track='scene_prose_craft', scene_function=sf)
                upsert_craft_technique_card(
                    conn,
                    title=f"{r['title']}·语感技法{idx}",
                    pattern_text=t,
                    genre_tags=gtags,
                    excluded_genres=excl,
                    target_steps=['draft_chapter', 'review_and_update'],
                    craft_dimension=dim,
                    scene_slot=infer_scene_slot(dim, t, scene_function=sf),
                    usage_mode='write_technique',
                    boundary_text='；'.join(str(x) for x in (body.get('drift_guards') or ())[:2]),
                    example_quote=quote,
                    source_kind='voice_fingerprint',
                    source_id=f"{r['id']}:t{idx}",
                    combo_id=rcid,
                    ts=ts,
                )
                created_or_updated += 1
                by_source['voice_fingerprints'] += 1

    # 3. verified_corpus_excerpts
    if 'verified_corpus_excerpts' in tables:
        rows = conn.execute("SELECT * FROM verified_corpus_excerpts WHERE status='verified'").fetchall()
        for r in rows:
            gtags = json.loads(r['type_tags_json'] or '[]')
            rcid = _row_combo(r)
            sf = str(r['scene_function'] or '')
            learn = str(r['learn_what'] or '').strip() or '学习其句式呼吸与现场展开节奏'
            dim = infer_craft_dimension(f"{learn} {sf}", track='scene_prose_craft', scene_function=sf)
            upsert_craft_technique_card(
                conn,
                title=f"三检实文范例·{SCENE_SLOT_LABELS.get(infer_scene_slot(dim, learn, sf), '写前语感')}",
                pattern_text=learn,
                genre_tags=gtags,
                target_steps=['draft_chapter'],
                craft_dimension=dim,
                scene_slot=infer_scene_slot(dim, learn, scene_function=sf),
                usage_mode='verified_excerpt',
                boundary_text=str(r['do_not_copy'] or '严禁照搬人名、地名、设定或原句'),
                example_quote=str(r['excerpt_text'] or '')[:220],
                source_kind='verified_excerpt',
                source_id=str(r['id']),
                combo_id=rcid,
                ts=ts,
            )
            created_or_updated += 1
            by_source['verified_excerpts'] += 1

    # 4. approved production_methods (supports both legacy flat keys and v2 structured operations/type_tags/outputs)
    if {'production_methods', 'production_method_versions'} <= tables:
        from nw.studio.method_catalog import method_scope_stages
        pm_cols = {c[1] for c in conn.execute('PRAGMA table_info(production_methods)').fetchall()}
        pm_combo_sel = ', m.combo_id' if 'combo_id' in pm_cols else ''
        rows = conn.execute(
            f'''SELECT m.id, v.body_json{pm_combo_sel} FROM production_methods m
               JOIN production_method_versions v ON v.method_id=m.id AND v.version=m.approved_version
               WHERE m.approved_version IS NOT NULL'''
        ).fetchall()
        for r in rows:
            body = json.loads(r['body_json'] or '{}')
            rcid = _row_combo(r, fallback_book_id=method_origin_books.get(str(r['id']), ''))
            title = str(body.get('title') or r['id']).strip()
            ops_list = body.get('operations') if isinstance(body.get('operations'), list) else []
            ops_text = '；'.join(
                str(op.get('instruction') or op.get('text') or '').strip()[:220]
                for op in ops_list[:3]
                if isinstance(op, dict) and str(op.get('instruction') or op.get('text') or '').strip()
            )
            pattern = (
                ops_text
                or str(body.get('operation') or body.get('meaning') or body.get('summary') or '').strip()
            )
            if not pattern:
                continue
            gtags = body.get('type_tags') or body.get('types') or []
            stages: list[str] = []
            for raw_st in (body.get('stages') or ()):
                if isinstance(raw_st, str) and raw_st in SIX_STEP_LABELS and raw_st not in stages:
                    stages.append(raw_st)
            for out_spec in (body.get('outputs') or ()):
                if isinstance(out_spec, dict):
                    st = str(out_spec.get('stage') or '').strip()
                    if st in SIX_STEP_LABELS and st not in stages:
                        stages.append(st)
            if not stages:
                for sc in (body.get('scopes') or ()):
                    for st in method_scope_stages(str(sc)):
                        if st in SIX_STEP_LABELS and st not in stages:
                            stages.append(st)
            non_app = body.get('non_applicability')
            app_list = body.get('applicability')
            boundary_parts: list[str] = []
            if isinstance(non_app, list) and non_app:
                boundary_parts.append('禁用于：' + '；'.join(str(x).strip()[:100] for x in non_app[:2] if str(x).strip()))
            elif isinstance(non_app, str) and non_app.strip():
                boundary_parts.append(non_app.strip()[:140])
            if isinstance(app_list, list) and app_list:
                boundary_parts.append('适用于：' + '；'.join(str(x).strip()[:100] for x in app_list[:2] if str(x).strip()))
            elif isinstance(app_list, str) and app_list.strip():
                boundary_parts.append(app_list.strip()[:140])
            boundary_text = '｜'.join(boundary_parts) or str(body.get('excludes_when') or body.get('applies_when') or '')
            acc_checks = ' '.join(
                str(ac.get('check') or '') for ac in (body.get('acceptance') or ()) if isinstance(ac, dict)
            )
            quote = next(
                (str(ev.get('quote') or '').strip()[:220] for ev in (body.get('evidence') or ()) if isinstance(ev, dict) and ev.get('quote')),
                '',
            )
            dim = infer_craft_dimension(f'{title} {pattern}')
            upsert_craft_technique_card(
                conn,
                title=title,
                pattern_text=pattern,
                genre_tags=gtags,
                target_steps=stages,
                craft_dimension=dim,
                scene_slot=infer_scene_slot(dim, f'{title} {pattern}'),
                usage_mode=infer_usage_mode(f'{title} {pattern} {acc_checks} {body.get("check", "")}'),
                boundary_text=boundary_text[:280],
                example_quote=quote,
                source_kind='production_method',
                source_id=str(r['id']),
                combo_id=rcid,
                ts=ts,
            )
            created_or_updated += 1
            by_source['production_methods'] += 1

    # 5. book_deconstruct_artifacts (emotion_modules + rhythm_registry patterns)
    if {'book_deconstruct_artifacts', 'staging_books'} <= tables:
        bda_cols = {c[1] for c in conn.execute('PRAGMA table_info(book_deconstruct_artifacts)').fetchall()}
        bda_combo_sel = ', a.combo_id' if 'combo_id' in bda_cols else ''
        rows = conn.execute(
            f'''SELECT a.book_id, a.emotion_modules_json, a.rhythm_registry_json, b.title AS book_title, b.confirmed_types_json{bda_combo_sel}
               FROM book_deconstruct_artifacts a
               JOIN staging_books b ON b.id=a.book_id
               WHERE b.status!='rejected' '''
        ).fetchall()
        for r in rows:
            gtags = json.loads(r['confirmed_types_json'] or '[]')
            rcid = _row_combo(r)
            mods = json.loads(r['emotion_modules_json'] or '[]')
            for idx, m in enumerate(mods[:6], 1):
                if not isinstance(m, dict) or not m.get('name'):
                    continue
                pattern = (
                    f"情绪链：{m.get('emotion_chain', '')}；"
                    f"读者想看：{m.get('reader_want', '')}；"
                    f"戏剧单元：{m.get('dramatic_unit', '')}"
                ).strip('；')
                dim = infer_craft_dimension(f"{m.get('name')} {pattern}")
                upsert_craft_technique_card(
                    conn,
                    title=f"情绪模块·{m['name']}",
                    pattern_text=pattern,
                    genre_tags=gtags,
                    target_steps=['chapter_card', 'draft_chapter', 'review_and_update'],
                    craft_dimension=dim,
                    scene_slot=infer_scene_slot(dim, pattern),
                    usage_mode='write_technique',
                    boundary_text=str(m.get('failure_conditions') or '')[:220],
                    source_kind='emotion_module',
                    source_id=f"{r['book_id']}:em{idx}",
                    combo_id=rcid,
                    ts=ts,
                )
                created_or_updated += 1
                by_source['book_deconstruct_artifacts'] += 1

            rhythm = json.loads(r['rhythm_registry_json'] or '{}')
            if isinstance(rhythm, dict):
                ce = str(rhythm.get('core_engine') or '').strip()
                sf = str(rhythm.get('story_framework') or '').strip()
                rh_loops = [x for x in (rhythm.get('rh_loops') or ()) if isinstance(x, dict)]
                is_placeholder = ('可点击' in ce) or ('以客观量化体检为基线' in ce)
                if not is_placeholder and ((ce and len(ce) >= 18) or rh_loops):
                    parts = [p for p in (f'核心驱动：{ce}' if ce else '', f'结构骨架：{sf}' if sf else '') if p]
                    if rh_loops:
                        loop_txt = '；'.join(
                            str(lp.get('loop') or lp.get('summary') or lp.get('name') or '').strip()[:80]
                            for lp in rh_loops[:3]
                            if str(lp.get('loop') or lp.get('summary') or lp.get('name') or '').strip()
                        )
                        if loop_txt:
                            parts.append(f'爽点循环：{loop_txt}')
                    pat = '；'.join(parts)
                    if len(pat) >= 24:
                        dim = infer_craft_dimension(pat)
                        upsert_craft_technique_card(
                            conn,
                            title=f"长篇节奏骨架·{str(r['book_title'])[:16]}",
                            pattern_text=pat[:500],
                            genre_tags=gtags,
                            target_steps=['book_outline', 'volume_outline', 'chapter_card'],
                            craft_dimension=dim,
                            scene_slot=infer_scene_slot(dim, pat),
                            usage_mode='write_technique',
                            boundary_text='仅复用脱敏节奏推进框架，严禁照搬原作人名、设定或情节。',
                            source_kind='rhythm_registry',
                            source_id=f"{r['book_id']}:rhythm",
                            combo_id=rcid,
                            ts=ts,
                        )
                        created_or_updated += 1
                        by_source['book_deconstruct_artifacts'] += 1
                for lidx, lp in enumerate(rh_loops[:3], 1):
                    lname = str(lp.get('name') or lp.get('loop_type') or '').strip()
                    ldesc = str(lp.get('pattern') or lp.get('summary') or lp.get('description') or '').strip()
                    if lname and len(ldesc) >= 16:
                        dim = infer_craft_dimension(f'{lname} {ldesc}')
                        upsert_craft_technique_card(
                            conn,
                            title=f"节奏闭环·{lname[:26]}",
                            pattern_text=ldesc[:500],
                            genre_tags=gtags,
                            target_steps=['volume_outline', 'chapter_card', 'draft_chapter'],
                            craft_dimension=dim,
                            scene_slot=infer_scene_slot(dim, ldesc),
                            usage_mode='write_technique',
                            boundary_text='按题材与篇幅节奏复用钩子—兑现循环，禁止机械套用。',
                            source_kind='rhythm_registry',
                            source_id=f"{r['book_id']}:rh{lidx}",
                            combo_id=rcid,
                            ts=ts,
                        )
                        created_or_updated += 1
                        by_source['book_deconstruct_artifacts'] += 1

    return {
        'reclassified_count': created_or_updated,
        'by_source': by_source,
        'updated_at': ts,
    }


def audit_material_coverage(
    conn: sqlite3.Connection,
    workspace_root: Path | None = None,
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Full requirement coverage audit across Genre x 6-Steps x 8 Micro-Craft Dimensions x Usage Modes."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    gmap = type_map()

    # Determine target genres to audit: requested genres, or all genres present in staging/kb/techniques (plus core defaults)
    active_genres: list[str] = []
    if genre_ids:
        active_genres = canonical_types(list(genre_ids))
    else:
        seen: set[str] = set()
        if 'staging_books' in tables:
            for r in conn.execute("SELECT confirmed_types_json FROM staging_books WHERE status!='rejected'"):
                for tid in json.loads(r['confirmed_types_json'] or '[]'):
                    if tid in gmap and tid not in seen:
                        seen.add(tid)
                        active_genres.append(tid)
        if 'craft_technique_cards' in tables:
            for r in conn.execute("SELECT genre_tags_json FROM craft_technique_cards WHERE status='approved'"):
                for tid in json.loads(r['genre_tags_json'] or '[]'):
                    if tid in gmap and tid not in seen:
                        seen.add(tid)
                        active_genres.append(tid)
        if 'type_kb' in tables:
            for r in conn.execute("SELECT type_id FROM type_kb WHERE definition!='' OR features_json!='[]'"):
                tid = r['type_id']
                if tid in gmap and tid not in seen:
                    seen.add(tid)
                    active_genres.append(tid)
        if not active_genres:
            active_genres = [tid for tid in ('GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_DUSHI', 'GENRE_XUANYI', 'GENRE_LISHI') if tid in gmap]

    tech_cards = list_craft_technique_cards(conn, status='approved', limit=500)

    # Global counters
    dim_counts: dict[str, int] = {d: 0 for d in MICRO_CRAFT_IDS}
    step_counts: dict[str, int] = {s: 0 for s in SIX_STEP_IDS}
    usage_counts: dict[str, int] = {u: 0 for u in USAGE_MODES}
    slot_counts: dict[str, int] = {s: 0 for s in SCENE_SLOT_LABELS}
    for card in tech_cards:
        if card['craft_dimension'] in dim_counts:
            dim_counts[card['craft_dimension']] += 1
        for st in card['target_steps']:
            if st in step_counts:
                step_counts[st] += 1
        if card['usage_mode'] in usage_counts:
            usage_counts[card['usage_mode']] += 1
        if card['scene_slot'] in slot_counts:
            slot_counts[card['scene_slot']] += 1

    # Count legacy/unclassified raw library items vs routed cards
    raw_counts = {
        'staging_books': 0,
        'decomposed_books': 0,
        'approved_methods': 0,
        'craft_fingerprints': 0,
        'voice_fingerprints': 0,
        'verified_excerpts': 0,
        'type_concepts': 0,
        'craft_technique_cards': len(tech_cards),
        'expression_craft_cards': 0,
        'character_atlas_entries': 0,
        'attitude_expression_cards': 0,
    }
    if 'staging_books' in tables:
        raw_counts['staging_books'] = int(conn.execute("SELECT COUNT(*) FROM staging_books WHERE status!='rejected'").fetchone()[0])
    if 'corpus_structures' in tables:
        raw_counts['decomposed_books'] = int(conn.execute('SELECT COUNT(*) FROM corpus_structures WHERE approved_version IS NOT NULL').fetchone()[0])
    if 'production_methods' in tables:
        raw_counts['approved_methods'] = int(conn.execute('SELECT COUNT(*) FROM production_methods WHERE approved_version IS NOT NULL').fetchone()[0])
    if 'craft_fingerprints' in tables:
        raw_counts['craft_fingerprints'] = int(conn.execute("SELECT COUNT(*) FROM craft_fingerprints WHERE status='approved'").fetchone()[0])
    if 'voice_fingerprints' in tables:
        raw_counts['voice_fingerprints'] = int(conn.execute("SELECT COUNT(*) FROM voice_fingerprints WHERE status='approved'").fetchone()[0])
    if 'verified_corpus_excerpts' in tables:
        raw_counts['verified_excerpts'] = int(conn.execute("SELECT COUNT(*) FROM verified_corpus_excerpts WHERE status='verified'").fetchone()[0])
    if 'type_concept_knowledge' in tables:
        raw_counts['type_concepts'] = int(conn.execute('SELECT COUNT(*) FROM type_concept_knowledge').fetchone()[0])
    if 'expression_craft_cards' in tables:
        raw_counts['expression_craft_cards'] = int(conn.execute("SELECT COUNT(*) FROM expression_craft_cards WHERE status='approved'").fetchone()[0])
    if 'character_atlas_entries' in tables:
        raw_counts['character_atlas_entries'] = int(conn.execute("SELECT COUNT(*) FROM character_atlas_entries WHERE status='approved'").fetchone()[0])
    if 'attitude_expression_cards' in tables:
        raw_counts['attitude_expression_cards'] = int(conn.execute("SELECT COUNT(*) FROM attitude_expression_cards WHERE status='approved'").fetchone()[0])

    # Count local workspace 05_写正文 materials if workspace_root is given
    local_step_materials = 0
    if workspace_root is not None:
        mat_dir = Path(workspace_root) / '05_写正文'
        if mat_dir.is_dir():
            local_step_materials = sum(1 for p in mat_dir.rglob('*') if p.is_file() and p.suffix.lower() in ('.md', '.txt', '.json'))

    # Per-genre coverage matrix
    concept_types = (
        {r['type_id'] for r in conn.execute('SELECT type_id FROM type_concept_knowledge')}
        if 'type_concept_knowledge' in tables else set()
    )
    kb_defined = (
        {r['type_id'] for r in conn.execute("SELECT type_id FROM type_kb WHERE definition!='' OR features_json!='[]'")}
        if 'type_kb' in tables else set()
    )
    genre_matrix: list[dict[str, Any]] = []
    for gid in active_genres:
        gcards = [c for c in tech_cards if gid in (c.get('genre_tags') or ()) or not c.get('genre_tags')]
        g_dims = {d: sum(1 for c in gcards if c['craft_dimension'] == d) for d in MICRO_CRAFT_IDS}
        g_steps = {s: sum(1 for c in gcards if s in (c.get('target_steps') or ())) for s in SIX_STEP_IDS}
        missing_dims = [MICRO_CRAFT_MAP[d]['name'] for d, n in g_dims.items() if n == 0]
        missing_steps = [SIX_STEP_LABELS[s] for s, n in g_steps.items() if n == 0]
        covered_dims = sum(1 for n in g_dims.values() if n > 0)
        covered_steps = sum(1 for n in g_steps.values() if n > 0)
        score = round(((covered_dims / len(MICRO_CRAFT_IDS)) * 0.6 + (covered_steps / len(SIX_STEP_IDS)) * 0.3 + (0.1 if gid in concept_types else 0.0)) * 100)
        genre_matrix.append({
            'type_id': gid,
            'name': (gmap.get(gid) or {}).get('name', gid),
            'has_type_kb': gid in kb_defined,
            'has_type_concepts': gid in concept_types,
            'total_cards': len(gcards),
            'dimension_counts': g_dims,
            'step_counts': g_steps,
            'missing_dimensions': missing_dims,
            'missing_steps': missing_steps,
            'coverage_score': score,
        })

    dimension_summary = [
        {
            'id': d['id'],
            'name': d['name'],
            'description': d['description'],
            'count': dim_counts[d['id']],
            'default_steps': [SIX_STEP_LABELS[s] for s in d['default_steps']],
            'scene_slots': [SCENE_SLOT_LABELS.get(sl, sl) for sl in d['scene_slots']],
            'status': 'ok' if dim_counts[d['id']] >= 2 else ('thin' if dim_counts[d['id']] == 1 else 'missing'),
        }
        for d in MICRO_CRAFT_DIMENSIONS
    ]
    step_summary = [
        {
            'step_id': sid,
            'name': sname,
            'count': step_counts[sid],
            'status': 'ok' if step_counts[sid] >= 2 else ('thin' if step_counts[sid] == 1 else 'missing'),
        }
        for sid, sname in SIX_STEPS
    ]
    needs_reclassify = (
        raw_counts['craft_fingerprints'] + raw_counts['voice_fingerprints']
        + raw_counts['verified_excerpts'] + raw_counts['approved_methods']
    ) > 0 and raw_counts['craft_technique_cards'] == 0

    return {
        'raw_counts': {**raw_counts, 'local_step_materials': local_step_materials},
        'needs_reclassify': needs_reclassify,
        'dimensions': dimension_summary,
        'steps': step_summary,
        'usage_modes': [
            {'id': uid, 'name': uname, 'count': usage_counts[uid]}
            for uid, uname in USAGE_MODES.items()
        ],
        'genre_matrix': genre_matrix,
        'scene_slots': SCENE_SLOT_LABELS,
    }
