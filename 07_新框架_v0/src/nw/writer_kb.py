"""On-demand writing KB retrieval for Step 5 (draft_chapter).

Supports Option 1C (hybrid) + Two-Stage Recall over `materials_by_step/05_写正文/`:
  1. Pre-draft lightweight reference pack: retrieves 3-5 relevant writing-craft
     items from `05_写正文/` functional files (falling back to `_通用与跨步资料.jsonl`
     and profile-filtered `SourceDesk` so nothing is missed). Optional reference only,
     no usage receipts required.
  2. Mid-draft on-demand lookup: if the writer emits `{"kb_query": "...", "category": "..."}`,
     executes a bounded (max 3 rounds) two-stage search and returns readable excerpts.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from nw.step_materials_reader import retrieve_step_materials

MAX_KB_LOOKUPS = 3

WRITING_PROFILES = frozenset({
    'expression', 'anchor', 'scene', 'character', 'plot',
    'type_expression', 'prose_review', 'opening', 'knowledge',
})

CATEGORY_TO_FILE_HINT: dict[str, str] = {
    'action': '动作与肢体描写',
    'dialogue': '对白与潜台词',
    'emotion': '情绪与心理表现',
    'pacing': '句式节奏与叙述距离',
    'description': '感官与环境细节',
}

CATEGORY_HINTS: dict[str, str] = {
    'action': '动作 行动 肢体 停顿',
    'dialogue': '对白 话语 潜台词 语气',
    'emotion': '情绪 心理 反应 压抑',
    'pacing': '节奏 停顿 快慢 转折',
    'description': '描写 感官 环境 细节',
}

_JSON_BLOCK_RE = re.compile(r'```(?:json)?\s*(\{.*?\})\s*```', re.DOTALL)


def retrieve_writing_references(
    workspace: Path,
    query_text: str,
    *,
    category: str = '',
    limit: int = 4,
    max_chars: int = 360,
    test_mode: bool = False,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Return concise, optional writing-craft excerpts via purified two-stage recall."""
    cat = (category or '').strip().lower()
    hint = CATEGORY_HINTS.get(cat, '')
    file_hint = CATEGORY_TO_FILE_HINT.get(cat, '')
    combined = f'{query_text} {hint}'.strip()
    if not combined:
        return []
    return retrieve_step_materials(
        workspace,
        'draft_chapter',
        combined,
        functional_hint=file_hint,
        limit=limit,
        max_chars=max_chars,
        test_mode=test_mode,
        purify=True, for_author=True,
        genre_ids=genre_ids,
        combo_profile=combo_profile,
    )


def _infer_scene_rhythm_mode(scene_body: dict[str, Any]) -> str:
    """Classify the current chapter/scene into `'high'` (重章/高张力爆发), `'low'` (轻/空章慢拍), or `'mid'`."""
    rhythm = (
        str(scene_body.get('chapter_rhythm_type') or '') + ' '
        + str(scene_body.get('tension_level') or '') + ' '
        + str(scene_body.get('beat_role') or '')
    )
    if any(tok in rhythm for tok in ('重章', '高潮', '极高', '高', '重拍', '爆发')):
        return 'high'
    if any(tok in rhythm for tok in ('轻章', '空章', '极慢', '低', '轻拍', '缓冲', '消化', '静默')):
        return 'low'
    blob = ' '.join(
        str(scene_body.get(k) or '')
        for k in ('title', 'conflict', 'emotional_arc', 'chapter_synopsis', 'goal', 'rhythm_gear_plan')
    )
    if any(tok in blob for tok in ('决战', '生死', '反杀', '爆发', '窒息', '倒计时', '反锁', '伏击', '摊牌', '破防', '危机', '追杀')):
        return 'high'
    if any(tok in blob for tok in ('余波', '消化', '日常', '重逢', '独处', '暖灯', '静默', '休整', '回忆')):
        return 'low'
    return 'mid'


def pre_draft_reference_pack(
    workspace: Path,
    scene_body: dict[str, Any],
    *,
    limit: int = 5,
    test_mode: bool = False,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Build a DYNAMIC, scene-adaptive multi-dimension craft pack from `05_写正文/`.

    Switches lenses, language cadence (`板块54 快/中/慢`), narrative distance (`板块53`),
    atmosphere gradient (`110.3`/`110.5`), subtext clash (`板块57`), and protagonist weighing/arc
    (`板块149`/`7.6`/`7.8`) dynamically based on the chapter's rhythm mode & dramatic conflict!
    """
    selected: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    mode = _infer_scene_rhythm_mode(scene_body if isinstance(scene_body, dict) else {})

    def _pick_one(
        query_text: str,
        *,
        category: str = '',
        prefer_non_127: bool = True,
        want: int = 1,
    ) -> None:
        if len(selected) >= limit:
            return
        hits = retrieve_writing_references(
            workspace,
            query_text,
            category=category,
            limit=want + 5,
            test_mode=test_mode,
            genre_ids=genre_ids,
            combo_profile=combo_profile,
        )
        ordered = (
            [it for it in hits if not str(it.get('key') or '').startswith('127.')]
            + [it for it in hits if str(it.get('key') or '').startswith('127.')]
        ) if prefer_non_127 else hits
        added = 0
        for it in ordered:
            k = str(it.get('key') or '').strip()
            if not k or k in seen_keys:
                continue
            seen_keys.add(k)
            selected.append(it)
            added += 1
            if added >= want or len(selected) >= limit:
                break

    # 1. Concise Scene Grounding & Crisp Transitions (avoid 115.1 heavy 3D room-coordinate bloat!)
    if mode == 'high':
        _pick_one('115.4 空间转换规则 156.2 描述审美 场景切换 氛围点染', category='description', want=1)
    elif mode == 'low':
        _pick_one('110.1 场景氛围元素 156.2 描述审美 115.4 空间转换规则', category='description', want=1)
    else:
        _pick_one('115.4 空间转换规则 110.1 场景氛围元素 156.2 描述审美', category='description', want=1)

    # 2. Global vs Close Narrative Distance & Direct Action Causality (`119.7` 战斗拉远看全局 / `156.5` 动作审美 / `板块46`)
    if mode == 'high':
        _pick_one('119.7 读者与角色的距离控制 156.5 动作审美 板块46 场景内部因果链', category='pacing', want=1)
    elif mode == 'low':
        _pick_one('板块53 近距离叙述 板块54 慢节奏场景语言 119.7 读者与角色的距离控制', category='pacing', want=1)
    else:
        _pick_one('119.7 读者与角色的距离控制 板块54 中节奏场景语言 127.14 设计转化中的节奏控制', category='pacing', prefer_non_127=False, want=1)

    # 3. Grounded Character Push-Pull Dialogue (`板块57` / `121.12`)
    if mode == 'high':
        _pick_one('板块57 潜台词设计 对话关系信息 121.12 配角与配角的对话功能 127.9 设计转化为对话', category='dialogue', want=1)
    elif mode == 'low':
        _pick_one('板块57 未说之言设计 对话停顿标记 非直接回答 对话关系信息', category='dialogue', want=1)
    else:
        _pick_one('121.12 配角与配角的对话功能 板块57 潜台词设计 对话关系信息', category='dialogue', want=1)

    # 4. Dynamic Protagonist Weighing / Emotional Arc / Irreversible Release (板块149 / 7.6 / 7.8)
    if mode == 'high':
        _pick_one('7.6 情感释放 板块149 权衡 判断 立场 7.3 情感在冲突中的使用', category='emotion', want=1)
    else:
        _pick_one('板块149 权衡 判断 立场 7.8 情感弧光追踪 认知失调 角色情绪管控', category='emotion', want=1)

    # 5. Scene-matched craft item from actual chapter beats/conflict/arc_beat, with action/emotion craft fallback
    beats_txt = (
        ' '.join(str(b).strip()[:80] for b in (scene_body.get('plot_beats') or ()) if str(b).strip())
        if isinstance(scene_body.get('plot_beats'), list) else ''
    )
    terms = ' '.join(
        str(scene_body.get(k) or '').strip()[:140]
        for k in ('title', 'chapter_synopsis', 'goal', 'conflict', 'choice', 'core_event', 'emotional_arc', 'protagonist_arc_shift', 'arc_beat')
        if scene_body.get(k)
    )
    if beats_txt:
        terms = f'{terms} {beats_txt}'.strip()
    if terms and len(selected) < limit:
        _pick_one(terms, category='', want=limit - len(selected))
    if len(selected) < limit:
        _pick_one(f'{terms} 动作 反应 肢体 冲突 压迫'.strip(), category='action', want=limit - len(selected))
    if len(selected) < limit:
        _pick_one(f'{terms} 情绪 心理 反应 压抑 爆发'.strip(), category='emotion', want=limit - len(selected))

    return selected[:limit]


def parse_kb_query(model_text: str) -> dict[str, str] | None:
    """Detect whether the writer model issued an on-demand KB lookup request."""
    stripped = (model_text or '').strip()
    if not stripped or len(stripped) > 600:
        return None
    candidate = stripped
    m = _JSON_BLOCK_RE.fullmatch(stripped)
    if m:
        candidate = m.group(1).strip()
    if not (candidate.startswith('{') and candidate.endswith('}')):
        return None
    try:
        parsed = json.loads(candidate)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    q = str(parsed.get('kb_query') or '').strip()
    if not q:
        return None
    return {
        'kb_query': q,
        'category': str(parsed.get('category') or '').strip(),
    }


def format_kb_lookup_reply(query: str, items: list[dict[str, str]]) -> str:
    if not items:
        return (
            f'资料库未检出与「{query}」直接相关的条目。'
            '请直接依据章节卡、人物卡和世界卡自行组织叙事，输出本章完整正文。'
        )
    lines = [f'以下是资料库中与「{query}」相关的参考条目（自由取用，不强制引用，无需交回执）：']
    for idx, item in enumerate(items, 1):
        src = item.get('source_file') or item.get('profile') or ''
        tag = f'【{item["key"]} · {src}】' if src else f'【{item["key"]}】'
        lines.append(f'{idx}. {tag}{item["excerpt"]}')
    lines.append('\n如仍需查阅可继续发 {"kb_query": "..."}，否则请直接输出本章完整小说正文。')
    return '\n'.join(lines)
