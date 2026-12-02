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
        'description': '前300–600字不靠科普直接拖入现场、立住主角欲望与眼下困境、抛出可读悬念。',
        'default_steps': ['book_outline', 'chapter_card', 'draft_chapter'],
        'scene_slots': ['opening', 'hook'],
        'keywords': ('开篇', '开场', '黄金三章', '首场', '切入', '第一页', '立人', '引入', '抛钩'),
    },
    {
        'id': 'verbal_duel',
        'name': '高压对峙与语言交锋',
        'description': '潜台词、试探、反问、打断与立场碰撞；遮住名字也能从腔调和思路分清谁在说话。',
        'default_steps': ['story_cards', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['confrontation', 'dialogue'],
        'keywords': ('对白', '对话', '语言', '交锋', '对峙', '试探', '潜台词', '声线', '腔调', '呛声', '反问'),
    },
    {
        'id': 'inner_monologue_shift',
        'name': '情绪波动与内心博弈',
        'description': '带着入场心情与自身认知，受他人言行或局势刺激产生实时情绪起伏、算计、动摇与决策拐点。',
        'default_steps': ['chapter_card', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['emotional_shock', 'confrontation'],
        'keywords': ('内心', '心理', '情绪', '心境', '心情', '动摇', '猜疑', '自嘲', '憋屈', '冲击', '应激'),
    },
    {
        'id': 'spatial_camera',
        'name': '空间镜头与画面感',
        'description': '空间坐标、站位高低距离、视线/声响移焦、爆发实拍三拍特写，杜绝真空白板对白。',
        'default_steps': ['draft_chapter', 'review_and_update'],
        'scene_slots': ['action_reveal', 'confrontation', 'opening'],
        'keywords': ('画面', '镜头', '空间', '站位', '特写', '五感', '感官', '动作', '细节', '实景', '意象', '打斗'),
    },
    {
        'id': 'transition_craft',
        'name': '转场时机与无痕切场',
        'description': '砍掉无效赶路过场，用物件/声响/未落话头切场，跨时空硬切前两句落稳新时空与处境。',
        'default_steps': ['chapter_card', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['transition', 'pacing'],
        'keywords': ('转场', '切场', '跳时', '过渡', '承接', '缓冲', '留白', '快慢', '详略', '收束'),
    },
    {
        'id': 'payoff_chain',
        'name': '爽点设计与代入兑现',
        'description': '受压/轻视→主角凭本事筹码反制→实利落袋+旁人失态与态度倒转，主角全程握主导权。',
        'default_steps': ['volume_outline', 'chapter_card', 'draft_chapter', 'review_and_update'],
        'scene_slots': ['payoff', 'climax'],
        'keywords': ('爽点', '打脸', '反杀', '兑现', '翻盘', '高潮', '筹码', '收益', '震惊', '失态', '压抑', '解气'),
    },
    {
        'id': 'plot_turn_design',
        'name': '剧情走向、信息差与伏笔',
        'description': '局面位移、配角因私心传递信息、信息差反转、伏笔埋设与合理回收、章尾真钩子。',
        'default_steps': ['book_outline', 'volume_outline', 'chapter_card'],
        'scene_slots': ['twist', 'foreshadow', 'hook'],
        'keywords': ('伏笔', '反转', '信息差', '钩子', '局面', '走向', '因果', '悬念', '主线', '卷纲', '冲突', '代价'),
    },
    {
        'id': 'diction_cadence',
        'name': '用词密度与句式呼吸',
        'description': '贴合题材的文白寄存器、长短句呼吸切换、去翻译腔与去AI套式、日常轻戏烟火趣味。',
        'default_steps': ['draft_chapter', 'review_and_update'],
        'scene_slots': ['voice', 'daily_light'],
        'keywords': ('用词', '句式', '语感', '文风', '节奏', '呼吸', '烟火', '白描', '口语', '文白', '日常', '反差'),
    },
)

MICRO_CRAFT_MAP: dict[str, dict[str, Any]] = {d['id']: d for d in MICRO_CRAFT_DIMENSIONS}
MICRO_CRAFT_IDS: tuple[str, ...] = tuple(d['id'] for d in MICRO_CRAFT_DIMENSIONS)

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
        if slot == 'foreshadow' and any(k in blob for k in ('伏笔', '铺垫', '回收')):
            return 'foreshadow'
        if slot == 'climax' and any(k in blob for k in ('高潮', '卷末', '决战')):
            return 'climax'
        if slot == 'daily_light' and any(k in blob for k in ('日常', '轻松', '幽默', '烟火')):
            return 'daily_light'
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
        'title': title_clean,
        'genre_tags': norm_genres,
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
) -> list[dict[str, Any]]:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'craft_technique_cards' not in tables:
        return []
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append('status=?')
        params.append(status)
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
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    out: list[dict[str, Any]] = []
    for r in rows:
        gtags = json.loads(r['genre_tags_json'] or '[]')
        excl = set(json.loads(r['excluded_genres_json'] or '[]'))
        steps = json.loads(r['target_steps_json'] or '[]')
        if want_genres:
            if excl & want_genres:
                continue
            if gtags and not (set(gtags) & want_genres):
                continue
        if step_id and steps and step_id not in steps:
            continue
        dim = r['craft_dimension']
        out.append({
            'id': r['id'],
            'source_kind': r['source_kind'],
            'source_id': r['source_id'],
            'title': r['title'],
            'genre_tags': gtags,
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
        })
        if len(out) >= limit:
            break
    return out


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
                    ts=ts,
                )
                created_or_updated += 1
                by_source['voice_fingerprints'] += 1

    # 3. verified_corpus_excerpts
    if 'verified_corpus_excerpts' in tables:
        rows = conn.execute("SELECT * FROM verified_corpus_excerpts WHERE status='verified'").fetchall()
        for r in rows:
            gtags = json.loads(r['type_tags_json'] or '[]')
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
                ts=ts,
            )
            created_or_updated += 1
            by_source['verified_excerpts'] += 1

    # 4. approved production_methods
    if {'production_methods', 'production_method_versions'} <= tables:
        rows = conn.execute(
            '''SELECT m.id, v.body_json FROM production_methods m
               JOIN production_method_versions v ON v.method_id=m.id AND v.version=m.approved_version
               WHERE m.approved_version IS NOT NULL'''
        ).fetchall()
        for r in rows:
            body = json.loads(r['body_json'] or '{}')
            title = str(body.get('title') or r['id']).strip()
            pattern = str(body.get('operation') or body.get('meaning') or body.get('summary') or '').strip()
            if not pattern:
                continue
            gtags = body.get('types') or []
            stages = body.get('stages') or []
            dim = infer_craft_dimension(f'{title} {pattern}')
            upsert_craft_technique_card(
                conn,
                title=title,
                pattern_text=pattern,
                genre_tags=gtags,
                target_steps=stages,
                craft_dimension=dim,
                scene_slot=infer_scene_slot(dim, f'{title} {pattern}'),
                usage_mode=infer_usage_mode(f'{title} {pattern} {body.get("check", "")}'),
                boundary_text=str(body.get('excludes_when') or body.get('applies_when') or '')[:260],
                source_kind='production_method',
                source_id=str(r['id']),
                ts=ts,
            )
            created_or_updated += 1
            by_source['production_methods'] += 1

    # 5. book_deconstruct_artifacts (emotion_modules)
    if {'book_deconstruct_artifacts', 'staging_books'} <= tables:
        rows = conn.execute(
            '''SELECT a.book_id, a.emotion_modules_json, b.confirmed_types_json
               FROM book_deconstruct_artifacts a
               JOIN staging_books b ON b.id=a.book_id
               WHERE b.status!='rejected' '''
        ).fetchall()
        for r in rows:
            gtags = json.loads(r['confirmed_types_json'] or '[]')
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
