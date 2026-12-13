"""P0 writing-craft prompt layering, POV-safe situation cards, and style reference anchors.

Separates pre-writing creative release (situation card + style anchor + concise craft principles)
from post-draft anti-AI-flavor self-check and revision guardrails (with an explicit
preserve-humanity list so revisions never turn natural prose cold or choppy).
"""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from nw.store import Store, now
from nw.task_models import canonical, content_sha256

STYLE_REFERENCE_FILENAME = 'style_reference.json'
STYLE_REFERENCE_MODES = frozenset({'off', 'author_sample', 'auto_book_prose'})
STYLE_EXCERPT_STORE_LIMIT = 4000
STYLE_EXCERPT_PROMPT_LIMIT = 2200
AUTO_BOOK_PROSE_LIMIT = 900

_RICH_SCENE_FIELDS = frozenset({
    'conflict', 'allowed_disclosure', 'entering_state', 'planned_result',
    'character_goals', 'character_initial_moods', 'chapter_payoff', 'chapter_hook', 'ending_change', 'turning_point', 'beats',
})

CHANNEL2_VALVE_WRITER_PROMPT = (
    '按章卡的事件、详略和人物所知写完整小说正文。章卡也记着后文要接的结果。'
    '读者已经看着事情办成，笔就可以落在人物此刻真正惦记的东西上。\n'
    '人物遇到难处、改了主意，或两个人之间起了变化，值得慢下来。其余的经过可以一笔带过，也可以让读者从下一场接上。'
    '对白从人物此刻想说的话起笔，直说、玩笑、含蓄或沉默都可以；话赶话或拌嘴时可连续纯对白快拍推进，不给每句话配茶杯衣袖小动作。文风属于整部作品，说话的口气属于这个人。'
    '像真人说书一样顺口自然：寻常动作放心用“走、看、说、拿、放”等大白话，用几笔把人和事写清就是白描。事实、感受和想法可以直叙；前文已经让读者领会的意思可以省掉，相似的日子可以一笔越过。\n'
    '如确需翻查写法库，可单发一行 JSON {"kb_query":"关键词","category":"action|dialogue|emotion|pacing|description"}（最多 3 次）；否则直接输出完整小说正文。'
)

PRE_WRITE_CRAFT_GUIDE = (
    '小说叙事软性心法（活在当下 · 七法自然段呼吸 · 带着立场写活人）：\n'
    '【1｜活在人物里面去经历】'
    '主线紧跟主角，默认贴身第三人称，指定第一人称用「我」，自然交替「他/她」与省主语。'
    '读者需要辨明时间地点时，可以用一句话定场。人物的行动和回应可以写在同一段，更换说话人时另起一段。\n'
    '【2｜真实画面感与生活前置——景挂人眼、对话带立场与礼数】'
    '环境与关键物件顺着人物动作、触碰或目光两三笔点活，省去百字空景陈列、静止外貌简历与孤立背景科普。'
    '每个出场人物各有真实身份、营生、立场与亲疏礼数：物件交接重在得体称呼与人情客气，情绪借实事、动作与话里分寸自然透出。\n'
    '【3｜七种段落错落呼吸、多镜头配合与独句重音】'
    '让详略跟着人物此刻在意的事走。一个念头改变了他的决定，可以写他怎样拿定主意。读者已从行动领会他的意思，便接下件事。普通过场可以直接从新地点写起。\n'
    '【4｜守住知情边界与真实人情】'
    '守住视角人物的知情范围、未解锁机密词与出口《世界游标》；紧戏干脆利落，高危逃生连续写透，靠眼前活生生的人与事拉住读者。'
)

ANTI_AI_REVIEW_GUIDE = (
    '【写后主编红笔自检（专查主角失焦、场景人物分离、纸片对话与说书腔）】\n'
    '1. 剧本忠实度、世界游标与机密隔离：核对各场核心因果与 `world_cursor_out` 对齐，守住 POV 边界与未解锁机密词。\n'
    '2. 主角驱动、亲身经历 vs 旁观解说 & 废物片段清理：重点查杀【主角晾在一边没事干/无关配角抢戏】、【场景与人物分离】（空景开篇、外貌简历、空位移过场）、说书人旁白总结、脱离现场的背景百科、木偶微动作及连续复读全名。\n'
    '3. 角色认知、功能对话、旧经验落差与镜头主次：检查对话是否退化成冷漠传话、说教废话、无后续客套或无由阴阳怪气，熟人是否带出旧事、说话是否贴合阵营与亲疏关系；剧情 NPC 询问是否符合“见异→问→判人→亲历作答”的自然因果；遇反常事是否自然显出旧经验落差；重大决策是否轻率拍板、关键转折眼光后是否悬空无回应，交锋镜头主次是否清晰。\n'
    '4. 故事方向与主编保护红线：确认读者能直接感到眼前不对劲与下章拉力；**明确保护**合理的轻时间过渡、亲友真实温情与舒展句式呼吸，不做字词警察，流畅耐读且无结构硬伤果断 pass。'
)

ANTI_AI_REVISE_GUIDE = (
    '【主编红笔定向修订指引】对照审稿指出的真病灶做精准局部手术，保留原稿顺畅的文气与自然呼吸：\n'
    '- 若出现关键节点时间/空间断裂（高危搏杀或追兵在侧时一句瞬移跳过即时生死脱险、屏息避巡与眼耳确认现场安全的过程），补全紧贴主角感官的即时脱险过程（零风险善后洗涮换衣插闩家务不补），绝不硬跳；\n'
    '- 若出现上帝视角越界宣布结果（如主角没亲眼看到却直接写“某某早趁乱窜没了影 / 某人见状又听见…”）或旁白替反派/配角解说动机（如“这一招分明是想…好坐实… / 他故意…就是打算…”），改为由视角人物眼耳观察到的具体迹象与外部行动后果自然呈现；\n'
    '- 若出现角色降智或“边说边做”（如边打斗边喊战术解说、当着外人面边藏私/处理刀伤边闲聊、每句台词硬绑机械小动作），拆开动作与说话节奏，私密处置改到确认避人安全之后；\n'
    '- 若出现旁白替人念简历、语气微笑播报、木偶微动作或机械套话，直接删去多余修饰与解说，让贴合人物身份与利益的干净对白和现场实感扛起张力；\n'
    '- 若触发秘密禁词、POV 越界、因果倒置、游标穿帮或 OOC，严格对照《单章分场剧本》与《世界游标》定点修正。'
)


def _clip(value: Any, limit: int = 160) -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    return text if len(text) <= limit else text[:limit - 1] + '…'


def _has_rich_scene_body(scene_body: dict[str, Any]) -> bool:
    return any(bool(scene_body.get(k)) for k in _RICH_SCENE_FIELDS)


def build_situation_card(
    scene_body: dict[str, Any],
    pov: str,
    filtered_settings: list[dict[str, Any]],
    facts: list[dict[str, Any]],
    *,
    has_design: bool = False,
) -> dict[str, Any] | None:
    """Compile a POV-safe, non-scripted situation card strictly from already-filtered writer inputs.

    Never reads author-only secrets or unfiltered cards; every field comes exclusively from
    the POV-filtered scene_body, filtered_settings, and view.facts.
    """
    if not has_design and not _has_rich_scene_body(scene_body):
        return None

    cards_by_id = {c['card_id']: c for c in filtered_settings if isinstance(c, dict) and c.get('card_id')}
    pov_card = cards_by_id.get(pov, {}).get('body', {}) if pov else {}
    pov_name = str(pov_card.get('name') or pov or '当前视角人物').strip()

    initial_moods = scene_body.get('character_initial_moods') if isinstance(scene_body.get('character_initial_moods'), dict) else {}
    pov_mood = initial_moods.get(pov) or initial_moods.get(pov_name) or pov_card.get('current_mood')

    pov_stance: dict[str, Any] = {'id': pov, 'name': pov_name}
    if pov_mood:
        pov_stance['initial_mood'] = _clip(pov_mood, 120)
    own_goal = None
    if isinstance(scene_body.get('character_goals'), dict):
        own_goal = scene_body['character_goals'].get(pov)
    if own_goal:
        pov_stance['immediate_goal'] = _clip(own_goal, 140)
    elif pov_card.get('want'):
        pov_stance['want'] = _clip(pov_card['want'], 120)
    for field, out_key in (
        ('fear_and_bottom_line', 'fear_or_wound'),
        ('wound', 'fear_or_wound'),
        ('fear', 'fear_or_wound'),
        ('need', 'deep_need'),
        ('emotional_traits', 'emotional_triggers'),
        ('decision_and_bias', 'decision_style'),
        ('moral_stance', 'moral_stance'),
        ('physical_state', 'physical_state'),
        ('current_state', 'current_state'),
        ('flaw', 'pressure_point'),
        ('boundaries', 'bottom_line'),
        ('speech_and_habits', 'voice'),
        ('voice', 'voice'),
        ('appellations', 'appellations'),
        ('memory_anchor', 'memory_anchor'),
        ('ooc_redline', 'ooc_redline'),
    ):
        if pov_card.get(field) and out_key not in pov_stance:
            pov_stance[out_key] = _clip(pov_card[field], 100)

    present_ids = [cid for cid in (scene_body.get('characters') or ()) if isinstance(cid, str) and cid != pov]
    present_characters: list[dict[str, str]] = []
    for cid in present_ids[:6]:
        body = cards_by_id.get(cid, {}).get('body', {})
        entry: dict[str, str] = {'id': cid, 'name': str(body.get('name') or cid)}
        if body.get('role'):
            entry['role'] = _clip(body['role'], 60)
        if body.get('public_persona'):
            entry['public_persona'] = _clip(body['public_persona'], 80)
        if body.get('moral_stance'):
            entry['moral_stance'] = _clip(body['moral_stance'], 80)
        if body.get('attitudes_by_tier'):
            entry['attitudes_by_tier'] = _clip(body['attitudes_by_tier'], 100)
        if body.get('ongoing_affairs'):
            entry['ongoing_affairs'] = _clip(body['ongoing_affairs'], 90)
        c_mood = initial_moods.get(cid) or initial_moods.get(entry['name']) or body.get('current_mood')
        if c_mood:
            entry['initial_mood'] = _clip(c_mood, 100)
        if body.get('emotional_traits'):
            entry['emotional_traits'] = _clip(body['emotional_traits'], 80)
        if body.get('decision_and_bias'):
            entry['cognition_bias'] = _clip(body['decision_and_bias'], 80)
        voice_val = body.get('speech_and_habits') or body.get('voice')
        if voice_val:
            entry['voice'] = _clip(voice_val, 80)
        if body.get('appellations'):
            entry['appellations'] = _clip(body['appellations'], 80)
        if body.get('memory_anchor'):
            entry['memory_anchor'] = _clip(body['memory_anchor'], 90)
        if body.get('ooc_redline'):
            entry['ooc_redline'] = _clip(body['ooc_redline'], 90)
        present_characters.append(entry)

    known_items: list[str] = []
    belief_items: list[str] = []
    for fact in facts[:14]:
        if not isinstance(fact, dict):
            continue
        ent = str(fact.get('entity_id') or '').strip()
        pred = str(fact.get('predicate') or '').strip()
        val = fact.get('value')
        val_text = val if isinstance(val, str) else canonical(val)
        summary = _clip(f'{ent}.{pred}={val_text}', 84)
        claim = str(fact.get('claim') or 'fact').lower()
        if claim in ('belief', 'suspicion', 'plan'):
            belief_items.append(f'[{claim}] {summary}')
        else:
            known_items.append(summary)

    spotlight = _clip(
        scene_body.get('conflict')
        or scene_body.get('turning_point')
        or scene_body.get('goal')
        or scene_body.get('title'),
        180,
    )
    outcome = _clip(
        scene_body.get('planned_result')
        or scene_body.get('ending_change')
        or scene_body.get('goal'),
        180,
    )

    card: dict[str, Any] = {
        'scene': _clip(scene_body.get('title') or '本场', 80),
        'pov_stance': pov_stance,
        'present_characters': present_characters,
        'spotlight_to_expand': spotlight,
        'target_outcome_and_stop': outcome,
        'craft_reminder': (
            '按处境让人物自然行动与接话，不照剧本逐步报点；'
            '重点展开本场核心交锋或转变，只写牵动后续选择的关键物件与念头，不记无关流水账。'
        ),
    }
    if scene_body.get('location') or scene_body.get('spatial_anchor') or scene_body.get('time_and_span') or scene_body.get('story_time'):
        card['setting'] = {
            **({'time_and_span': _clip(scene_body['time_and_span'], 100)} if scene_body.get('time_and_span') else {}),
            **({'location': _clip(scene_body['location'], 80)} if scene_body.get('location') else {}),
            **({'spatial_anchor': _clip(scene_body['spatial_anchor'], 140)} if scene_body.get('spatial_anchor') else {}),
            **({'story_time': str(scene_body['story_time'])} if scene_body.get('story_time') is not None else {}),
        }
    if scene_body.get('entering_state'):
        card['entering_state'] = _clip(scene_body['entering_state'], 160)
    if scene_body.get('chapter_payoff'):
        card['chapter_payoff'] = _clip(scene_body['chapter_payoff'], 180)
    if scene_body.get('chapter_hook'):
        card['chapter_hook'] = _clip(scene_body['chapter_hook'], 160)
    if scene_body.get('allowed_disclosure'):
        card['allowed_disclosure'] = _clip(scene_body['allowed_disclosure'], 180)
    if scene_body.get('disclosure_order'):
        card['disclosure_order'] = _clip(scene_body['disclosure_order'], 180)
    if known_items:
        card['pov_known'] = known_items[:8]
    if belief_items:
        card['pov_beliefs_may_err'] = belief_items[:6]
    return card


def package_uses_craft_layers(package: dict[str, Any] | None) -> bool:
    """Return True when the frozen writing package carries P0 situation/style craft items or design materials."""
    if not isinstance(package, dict):
        return False
    for item in package.get('items', ()):
        if not isinstance(item, dict):
            continue
        src = str(item.get('source') or '')
        if src.startswith(('situation:', 'style-reference', 'voice-spec', 'scene-beat', 'material:')):
            return True
    return False


# ---------- Per-project Style Reference Anchor ----------

def default_style_reference() -> dict[str, Any]:
    return {
        'enabled': False,
        'mode': 'off',
        'title': '',
        'source_note': '',
        'excerpt': '',
        'style_notes': '',
        'updated_at': None,
    }


def _style_reference_path(store: Store) -> Path:
    return store.data_file(STYLE_REFERENCE_FILENAME)


def load_style_reference(store: Store) -> dict[str, Any]:
    path = _style_reference_path(store)
    if not path.is_file():
        return default_style_reference()
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default_style_reference()
    if not isinstance(raw, dict):
        return default_style_reference()
    mode = str(raw.get('mode') or 'off')
    if mode not in STYLE_REFERENCE_MODES:
        mode = 'off'
    enabled = bool(raw.get('enabled', mode != 'off')) and mode != 'off'
    return {
        'enabled': enabled,
        'mode': mode if enabled else 'off',
        'title': str(raw.get('title') or '').strip()[:120],
        'source_note': str(raw.get('source_note') or '').strip()[:160],
        'excerpt': str(raw.get('excerpt') or '').strip()[:STYLE_EXCERPT_STORE_LIMIT],
        'style_notes': str(raw.get('style_notes') or '').strip()[:800],
        'updated_at': raw.get('updated_at'),
    }


def save_style_reference(store: Store, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ValueError('无效的写前语感参照配置')
    mode = str(body.get('mode') or ('author_sample' if body.get('enabled') else 'off')).strip()
    if mode not in STYLE_REFERENCE_MODES:
        raise ValueError('参照模式须为 off、author_sample 或 auto_book_prose')
    enabled = bool(body.get('enabled', mode != 'off'))
    if not enabled:
        mode = 'off'
    excerpt = str(body.get('excerpt') or '').strip()
    if len(excerpt) > STYLE_EXCERPT_STORE_LIMIT:
        raise ValueError(f'参照样段不能超过 {STYLE_EXCERPT_STORE_LIMIT} 字，请精选最具代表性的 1–2 段或单章片段')
    if mode == 'author_sample' and not excerpt and not str(body.get('style_notes') or '').strip():
        raise ValueError('启用「作者参照样段」时，请至少提供样段正文或具体语感说明')
    record = {
        'enabled': enabled and mode != 'off',
        'mode': mode,
        'title': str(body.get('title') or '').strip()[:120],
        'source_note': str(body.get('source_note') or '').strip()[:160],
        'excerpt': excerpt,
        'style_notes': str(body.get('style_notes') or '').strip()[:800],
        'updated_at': now(),
        'excerpt_sha256': content_sha256({'excerpt': excerpt}) if excerpt else None,
    }
    path = _style_reference_path(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = NamedTemporaryFile('w', encoding='utf-8', newline='', dir=path.parent,
                                prefix='.style-ref-', suffix='.tmp', delete=False)
    tmp = Path(staged.name)
    try:
        with staged:
            staged.write(json.dumps(record, ensure_ascii=False, indent=2))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return record


def resolve_style_reference_item(
    store: Store,
    snapshot: dict[str, Any],
    *,
    pov: str,
    story_order: int,
    disclosure: tuple[int, int, int],
    adjacent_scene_id: str | None = None,
    excerpt_loader: Any = None,
) -> dict[str, Any] | None:
    """Resolve the active pre-writing style anchor payload (POV-safe, spoiler-free, budget-bounded)."""
    cfg = load_style_reference(store)
    if not cfg['enabled'] or cfg['mode'] == 'off':
        return None

    if cfg['mode'] == 'author_sample':
        payload: dict[str, Any] = {
            'mode': 'author_sample',
            'usage_rule': '动笔前紧贴此语感参照校准句式呼吸、叙述口吻与对白脾气；严禁照搬其中任何人物、设定、情节或原句。',
        }
        if cfg['title']:
            payload['title'] = cfg['title']
        if cfg['source_note']:
            payload['source_note'] = cfg['source_note']
        if cfg['style_notes']:
            payload['style_notes'] = cfg['style_notes']
        if cfg['excerpt']:
            payload['excerpt'] = cfg['excerpt'][:STYLE_EXCERPT_PROMPT_LIMIT]
        return payload

    if cfg['mode'] == 'auto_book_prose':
        # Pull a safe opening prose excerpt from the earliest accepted scene strictly before this scene
        # and not duplicating adjacent_previous, scrubbed via prior_prose() to prevent flash-forward/reader_only leaks.
        earlier_slots: list[tuple[tuple[int, int], str, str]] = []
        for cand_scene_id, slot in (snapshot.get('slots') or {}).items():
            if not slot.get('draft_id') or cand_scene_id == adjacent_scene_id:
                continue
            cand_scene = store.get('scene', cand_scene_id)
            cand_order = (store.get('chapter', cand_scene.chapter_id).index, cand_scene.index)
            if cand_order < disclosure[:2]:
                earlier_slots.append((cand_order, cand_scene_id, slot['draft_id']))
        earlier_slots.sort(key=lambda row: row[0])
        for cand_order, cand_scene_id, cand_draft_id in earlier_slots:
            if excerpt_loader is not None:
                text, hidden = excerpt_loader(cand_draft_id)
            else:
                from nw.context.prior_prose import prior_prose
                text, hidden = prior_prose(
                    store, store.get('draft', cand_draft_id), snapshot['slots'][cand_scene_id], pov,
                    at_story_order=story_order,
                )
            # Extract first visible slice outside any hidden reader_only/flash-forward spans.
            visible_parts: list[str] = []
            cursor = 0
            for start, end in sorted(hidden):
                if start > cursor:
                    visible_parts.append(text[cursor:start])
                cursor = max(cursor, end)
            if cursor < len(text):
                visible_parts.append(text[cursor:])
            safe_paras = [
                p.strip()
                for part in visible_parts if part.strip()
                for p in part.replace('\r\n', '\n').split('\n') if p.strip()
            ]
            safe_text = '\n\n'.join(safe_paras).strip()
            if len(safe_text) >= 30:
                payload = {
                    'mode': 'auto_book_prose',
                    'source_chapter': cand_order[0],
                    'source_scene_index': cand_order[1],
                    'usage_rule': '承接本书已采用开篇章节的叙述口吻、句式呼吸与对白质感，保持全书统一声线，不重复开篇桥段。',
                    'excerpt': safe_text[:AUTO_BOOK_PROSE_LIMIT],
                }
                if cfg['style_notes']:
                    payload['style_notes'] = cfg['style_notes']
                return payload
        # Fallback to style_notes if author hasn't accepted Chapter 1 yet.
        if cfg['style_notes']:
            return {
                'mode': 'auto_book_prose',
                'usage_rule': '本书尚无可用开篇已接受稿，暂按以下本书写法要求定调。',
                'style_notes': cfg['style_notes'],
            }
    return None


def style_reference_overview(store: Store, *, branch: str = 'main') -> dict[str, Any]:
    """Summary returned to Studio UI for editing & inspecting the book's style anchor."""
    cfg = load_style_reference(store)
    accepted_chapters: list[int] = []
    if store.managed_story():
        from nw.story_state import current_head, revision_state
        try:
            snap = revision_state(store, current_head(store, branch))
            seen = set()
            for sid, slot in (snap.get('slots') or {}).items():
                if slot.get('draft_id'):
                    sc = store.get('scene', sid)
                    ch = store.get('chapter', sc.chapter_id)
                    seen.add(ch.index)
            accepted_chapters = sorted(seen)
        except Exception:
            accepted_chapters = []
    return {
        **cfg,
        'accepted_chapters': accepted_chapters,
        'can_use_auto_book_prose': bool(accepted_chapters),
        'max_excerpt_chars': STYLE_EXCERPT_STORE_LIMIT,
        'prompt_excerpt_chars': STYLE_EXCERPT_PROMPT_LIMIT,
    }
