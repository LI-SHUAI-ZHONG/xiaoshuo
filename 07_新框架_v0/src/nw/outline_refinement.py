"""Progressive novel-plotting refinement helpers (大纲 → 世界与人物 → 卷纲 → 章纲 → 细纲).

Distilled cleanly on top of `aea34fa`:
1. Single-source author intent & strict genre/trope isolation (no unchosen system/clan/ancient leaks).
2. Epistemic separation between public world conditions and author-only secrets / unmatured promise payoffs.
3. Lean plain-fact character & world projection for Steps 3B/3C/4A/4B (eliminating silent drops without 50-field bloat).
4. Reliable prior-chapter handoff (preferring accepted prose outcomes, falling back to chapter-card exit state).
5. Clean zoom-in handoff formatters across 大纲 → 卷纲 → 章纲 → 细纲.
"""
from __future__ import annotations

import re
from typing import Any

_SYSTEM_ATOMS_OR_TROPES = frozenset({'AT_XITONG', 'TR_XITONG', 'TR_QIANDAO', 'TR_MONI'})
_MODERN_ATOMS = frozenset({
    'AT_DUSHI', 'AT_KEHUAN', 'AT_SAIBO', 'AT_XINGJI', 'AT_ZHICHANG',
    'AT_HAOMEN', 'AT_YULEQUAN', 'AT_XIAOYUAN', 'AT_YOUXI', 'AT_DIANJING', 'AT_TIYU',
})
_MODERN_GENRES = frozenset({
    'GENRE_DUSHI', 'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_WEILAI',
    'GENRE_ZHIYE', 'GENRE_XIANDAI_YANQING', 'GENRE_XIANSHI', 'GENRE_QINGCHUN',
    'GENRE_YOUXI', 'GENRE_DIANJING', 'GENRE_TIYU', 'GENRE_JISHI',
})
_ANCIENT_OR_XIANXIA_ATOMS = frozenset({
    'AT_XIANXIA', 'AT_GUDIAN_XX', 'AT_XUANHUAN', 'AT_DONGFANG_XH',
    'AT_GUDAI', 'AT_LISHI', 'AT_GONGTING', 'AT_JIAKONG', 'AT_WUXIA',
})
_ANCIENT_OR_XIANXIA_GENRES = frozenset({
    'GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_LISHI', 'GENRE_GONGTING',
    'GENRE_WUXIA', 'GENRE_GUDAI_YANQING',
})
_NO_CHEAT_PHRASES = (
    '无金手指', '不用金手指', '不要金手指', '没有金手指', '不设金手指',
    '无外挂', '不开挂', '没有外挂',
)
_CLOCK_CARD_IDS = frozenset({'world_villain_schemes', 'world_independent_subplots'})

_MICRO_DETAIL_BLEED_RE = re.compile(
    r'(?:卡尺|探针|多现结|微调脚尖|太阳穴发胀|拎两瓶酒|借口买钢丝|目光落在|停步问|'
    r'镜头\d|特写|推近|摇镜|慢镜|油纸包好|揣进衣袋|嘴角勾起|眼神一冷|瞳孔骤缩)'
)


def _text(value: Any, limit: int = 0) -> str:
    if value is None or isinstance(value, bool):
        return ''
    if isinstance(value, str):
        out = value.strip()
    elif isinstance(value, (int, float)):
        out = str(value)
    elif isinstance(value, list):
        parts = [_text(x) for x in value]
        out = '；'.join(p for p in parts if p)
    elif isinstance(value, dict):
        parts = [f'{k}：{t}' for k, v in value.items() if (t := _text(v))]
        out = '；'.join(parts)
    else:
        out = str(value).strip()
    if limit and len(out) > limit:
        out = out[:limit].rstrip('，、；：') + '…'
    return out


def _parse_chapter_num(raw: Any) -> int | None:
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw if raw >= 0 else None
    s = str(raw or '').strip()
    if not s:
        return None
    m = re.search(r'(\d{1,4})', s)
    return int(m.group(1)) if m else None


def resolve_author_intent(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Extract a single authoritative view of author intent, genre/trope selections, and constraints."""
    p = payload if isinstance(payload, dict) else {}
    ref = p.get('project_card_reference') if isinstance(p.get('project_card_reference'), dict) else {}
    card = ref.get('card') if isinstance(ref.get('card'), dict) else ref
    prefs = p.get('wizard_preferences') if isinstance(p.get('wizard_preferences'), dict) else {}
    brief = p.get('brief') if isinstance(p.get('brief'), dict) else {}

    profile = card.get('combo_profile') if isinstance(card.get('combo_profile'), dict) else {}
    if not profile and isinstance(prefs.get('combo_profile'), dict):
        profile = prefs['combo_profile']

    main_type = _text(profile.get('main_type'))
    sub_types = [str(x).strip() for x in (profile.get('sub_types') or ()) if str(x or '').strip()]
    tropes = [str(x).strip() for x in (profile.get('tropes') or ()) if str(x or '').strip()]
    trope_names = [str(x).strip() for x in (profile.get('trope_names') or ()) if str(x or '').strip()]
    atoms = {x for x in (main_type, *sub_types) if x}

    genre_ids: list[str] = []
    genre_names: list[str] = []
    for g in (card.get('genres') or ()):
        if isinstance(g, dict):
            if gid := _text(g.get('id')):
                genre_ids.append(gid)
            if gnm := _text(g.get('name')):
                genre_names.append(gnm)
    if not genre_ids:
        genre_ids = [str(x).strip() for x in (prefs.get('genre_ids') or ()) if str(x or '').strip()]
    gset = set(genre_ids)

    idea = _text(brief.get('text') or card.get('author_idea') or p.get('idea'))
    constraints = _text(brief.get('constraints') or card.get('author_constraints'))
    gf_hint = _text(card.get('golden_finger_hint') or prefs.get('golden_finger_hint'))
    combined_author_text = f'{idea} {constraints} {gf_hint}'

    is_ancient_or_xianxia = bool((atoms & _ANCIENT_OR_XIANXIA_ATOMS) or (gset & _ANCIENT_OR_XIANXIA_GENRES))
    is_modern = bool((atoms & _MODERN_ATOMS) or (gset & _MODERN_GENRES)) and not is_ancient_or_xianxia
    has_system_trope = bool(
        (atoms & _SYSTEM_ATOMS_OR_TROPES)
        or (set(tropes) & _SYSTEM_ATOMS_OR_TROPES)
        or ('系统流' in trope_names)
    )
    no_golden_finger = (
        gf_hint in ('无', '没有', '不要', '不设')
        or any(phrase in combined_author_text for phrase in _NO_CHEAT_PHRASES)
    )

    length_prefs = card.get('length_preferences') if isinstance(card.get('length_preferences'), dict) else {}
    target_words = length_prefs.get('target_words') or prefs.get('target_words')
    length_label = ''
    if isinstance(target_words, int) and target_words > 0:
        length_label = f'约 {target_words // 10000} 万字档' if target_words >= 10000 else f'约 {target_words} 字'
    if isinstance(vc := length_prefs.get('volume_count'), int) and vc > 0:
        length_label = (length_label + f' / 预计 {vc} 卷').strip(' /')
    if isinstance(cc := (length_prefs.get('chapter_count') or prefs.get('target_chapters')), int) and cc > 0:
        length_label = (length_label + f' / 预计 {cc} 章').strip(' /')

    narrative_person = _text(
        card.get('narrative_person') or card.get('narrative_pov') or prefs.get('narrative_person')
    )
    channel = _text(profile.get('channel_name') or profile.get('channel') or prefs.get('channel'))
    combo_label = _text(profile.get('label'))

    return {
        'title': _text(card.get('title')),
        'channel': channel,
        'combo_label': combo_label,
        'main_type': main_type,
        'sub_types': sub_types,
        'atoms': atoms,
        'tropes': tropes,
        'trope_names': trope_names,
        'genre_ids': genre_ids,
        'genre_names': genre_names,
        'is_modern': is_modern,
        'is_ancient_or_xianxia': is_ancient_or_xianxia,
        'has_system_trope': has_system_trope,
        'no_golden_finger': no_golden_finger,
        'golden_finger_hint': gf_hint,
        'idea': idea,
        'constraints': constraints,
        'narrative_person': narrative_person,
        'length_label': length_label,
    }


def render_project_intent_block(payload: dict[str, Any], *, include_idea: bool = True) -> str:
    """Render a clean, single-source author-intent header without duplicating brief/constraints."""
    intent = resolve_author_intent(payload)
    lines: list[str] = ['## 本书立项口径（唯一权威依据）']
    if intent['title'] and intent['title'] != '未命名小说':
        lines.append(f"- 暂定书名：{intent['title']}")
    tags = [x for x in (
        intent['channel'] if not (intent['combo_label'] or '').startswith(intent['channel'] or '') else '',
        intent['combo_label'] or (' / '.join(intent['genre_names']) if intent['genre_names'] else ''),
        ('流派：' + '、'.join(intent['trope_names'])) if intent['trope_names'] else '',
        intent['length_label'],
    ) if x]
    if include_idea:
        from nw.world_map_materials import render_world_map_selection, world_map_selection
        ref = payload.get('project_card_reference') or {}
        card = ref.get('card') or ref
        prefs = payload.get('wizard_preferences') or {}
        selection = render_world_map_selection(world_map_selection(card, prefs))
        if selection:
            tags = [item for item in (selection, intent['length_label']) if item]
    if tags:
        lines.append('- 题材与体量：' + '｜'.join(tags))
    if include_idea and intent['idea']:
        lines.append(f"- 作者构想：{intent['idea']}")
    if intent['constraints']:
        limits = intent['constraints'] if include_idea else intent['constraints'][:600]
        lines.append(f"- 作者硬约束：{limits}")
    if include_idea:
        for key, label in (('story_drive_mode', '作者选定的推进重心'), ('ending_tone', '作者选定的结局基调')):
            if choice := card.get(key) or prefs.get(key):
                lines.append(f'- {label}：{choice}')
        for row in card.get('preferences') or prefs.get('chosen_options') or ():
            if isinstance(row, dict) and (name := row.get('name') or row.get('id')):
                meaning = f"（{row['meaning']}）" if row.get('meaning') else ''
                lines.append(f'- 作者偏好：{name}{meaning}')
    if intent['narrative_person']:
        lines.append(f"- 锁定视角人称：{intent['narrative_person']}")
    if intent['no_golden_finger']:
        lines.append('- 能力口径：作者明确无外挂/无金手指，写实本领与成长路径。')
    elif intent['golden_finger_hint']:
        lines.append(f"- 能力提示：{intent['golden_finger_hint'][:260]}")
    if not include_idea and not intent['has_system_trope']:
        lines.append('- 题材隔离：未选系统流，严禁强行套用系统面板/签到/积分任务。')
    if not include_idea and intent['is_modern']:
        lines.append('- 时代口径：现代/都市语境，严禁混入宗门/丹药/银钱/古代地支时辰等错位词。')
    return '\n'.join(lines) if len(lines) > 1 else ''


def split_world_public_and_secrets(
    world_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Split world cards into `(public_worlds, clock_cards, secret_entries)`."""
    public_worlds: list[dict[str, Any]] = []
    clock_cards: list[dict[str, Any]] = []
    secrets: list[dict[str, Any]] = []

    for w in (world_cards or ()):
        if not isinstance(w, dict):
            continue
        cid = _text(w.get('id') or w.get('card_id'))
        title = _text(w.get('title') or w.get('name'))
        vis = _text(w.get('visibility')).lower()
        if cid in _CLOCK_CARD_IDS or any(tok in title for tok in ('反派阴谋', '幕后自主事件', '独立支线暗流', '暗线时钟')):
            clock_cards.append(w)
            continue
        # Extract embedded `secrets` / `world_secrets` list without leaking them into public view
        raw_sec = w.get('secrets') or w.get('world_secrets')
        if isinstance(raw_sec, list):
            for s in raw_sec:
                if isinstance(s, dict) and (_text(s.get('truth')) or _text(s.get('visible_signs'))):
                    secrets.append({'world_id': cid, 'world_title': title, **s})
        elif isinstance(raw_sec, dict) and (_text(raw_sec.get('truth')) or _text(raw_sec.get('visible_signs'))):
            secrets.append({'world_id': cid, 'world_title': title, **raw_sec})
        if vis == 'author_only':
            if not raw_sec:
                secrets.append({
                    'world_id': cid,
                    'world_title': title,
                    'truth': _text(w.get('text') or w.get('rule') or w.get('structural_tension')),
                    'visible_signs': _text(w.get('visible_signs') or w.get('opening_and_scene_world_anchors')),
                    'unlock_chapter': w.get('unlock_chapter'),
                })
            continue
        # Produce public projection stripped of secret fields
        pub = {k: v for k, v in w.items() if k not in ('secrets', 'world_secrets', 'hidden_truth')}
        public_worlds.append(pub)
    return public_worlds, clock_cards, secrets


def filter_promises_for_chapter(
    promises: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    chapter_index: int,
) -> list[dict[str, Any]]:
    """Strip future `payoff`/`next_step` from promises whose due chapter > current chapter."""
    out: list[dict[str, Any]] = []
    for pr in (promises or ()):
        if not isinstance(pr, dict):
            continue
        due_ch = _parse_chapter_num(pr.get('due'))
        row = {
            'id': _text(pr.get('id') or pr.get('card_id')),
            'title': _text(pr.get('title')),
            'setup': _text(pr.get('setup') or pr.get('description')),
        }
        if due_ch is not None:
            row['due'] = f'第{due_ch}章'
        if due_ch is None or due_ch <= int(chapter_index):
            if po := _text(pr.get('payoff') or pr.get('next_step')):
                row['payoff'] = po
        if row['title'] or row['setup']:
            out.append(row)
    return out


def render_scoped_worlds_for_stage(
    world_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    *,
    chapter_index: int | None = None,
    focus_text: str = '',
    max_worlds: int = 6,
    chapter_detail: bool = False,
    clue_window_end: int | None = None,
) -> str:
    """Render public world rules + chapter-safe visible signs (never leaking locked secret truth)."""
    public_worlds, _, secrets = split_world_public_and_secrets(world_cards)
    if not public_worlds and not secrets:
        return ''

    # Rank by names and distinctive phrases in the assigned events. Public
    # condition text is useful for cards whose title is thematic.
    if focus_text and len(public_worlds) > max_worlds:
        def _score(w: dict[str, Any]) -> int:
            s = 0
            for key in ('id', 'card_id', 'title', 'name', 'locations', 'factions_and_hierarchy', 'rule'):
                tok = _text(w.get(key))
                if tok and len(tok) >= 2 and tok in focus_text:
                    s += 30
                elif len(tok) > 2:
                    s += sum(1 for term in set(re.findall(r'(?=([一-龥]{3}))',tok)) if term in focus_text)
            return -s
        public_worlds = sorted(public_worlds, key=_score)[:max_worlds]
    else:
        public_worlds = public_worlds[:max_worlds]

    lines: list[str] = ['## 前置具体地点与世界公开条件（规则、地点、动线与代价）']
    fields = (
        ('locations', '具体地点方位'), ('scene_visuals', '场所空间格局'),
        ('travel_and_connections', '路程动线'), ('rule', '公开规则'),
        ('limits', '硬限制'), ('cost', '代价'),
        ('resources', '关键资源'), ('permissions', '权限门槛'),
        ('professions_and_classes', '行当分工'), ('advancement_paths', '晋升/成长路径'),
        ('factions_and_hierarchy', '势力格局'), ('structural_tension', '现实矛盾'),
        ('world_autonomous_events', '场外正在发生的事'), ('exploration_hooks', '地方线索'),
        ('current_state', '近期静态变化'), ('time_and_terminology', '时间与口径'),
    )
    for w in public_worlds:
        cid = _text(w.get('id') or w.get('card_id'))
        title = _text(w.get('title') or w.get('name')) or cid or '世界规则'
        if chapter_detail:
            # Chapter plans already carry the event conditions. Surface the related
            # rule and keep the other public fields addressable without dumping the card.
            head = f'- 【{title}】' + (f'（{cid}）' if cid and cid != title else '')
            places = re.split(r'[,，、；。/\s]', _text(w.get('locations')))
            match = any(len(v) >= 2 and v in focus_text for v in (title, cid, _text(w.get('name')), *places))
            # A card can name a district while the chapter names a specific
            # stop in it, possibly without the owner's name or district prefix.
            stop = any(len(v) >= 2 and (v in focus_text or (len(v) > 3 and v[-3:] in focus_text)) for v in places)
            local = {'rule','public_rule','limits','cost'} if (match or stop) else set()
            if stop:
                local.update(('scene_visuals', 'travel_and_connections'))
            rule = '；'.join(f'{lbl}：{_text(w[k])}' for k,lbl in (*fields,('public_rule','公开条款'))
                            if k in local and _text(w.get(k)))
            cols = [k for k, _ in fields if w.get(k) and k not in local]
            if w.get('physics_and_power_engine'):
                cols.append('physics_and_power_engine')
            if w.get('text') and not cols and not rule:
                cols.append('text')
            if rule or cols:
                lines.append(head + (f'：{rule}' if rule else '') + (f'（可查：{"、".join(cols)}）' if cols else ''))
            continue
        bits: list[str] = []
        for k, lbl in fields:
            if val := _text(w.get(k), 360):
                bits.append(f'{lbl}：{val}')
        if not bits and (txt := _text(w.get('text'), 420)):
            bits.append(txt)
        if bits:
            head = f'- 【{title}】' + (f'（{cid}）' if cid and cid != title else '')
            lines.append(head + '：' + '；'.join(bits))

    # For secrets: if chapter_index is given, show ONLY `visible_signs` before unlock_chapter (never `truth`!)
    if secrets and chapter_index is not None:
        visible_lines: list[str] = []
        for sec in secrets:
            unlock_ch = _parse_chapter_num(sec.get('unlock_chapter'))
            due_now = unlock_ch is not None and chapter_index <= unlock_ch <= (clue_window_end or chapter_index)
            if (chapter_detail or clue_window_end is not None) and focus_text and not due_now:
                # Being observable in this world doesn't put a clue in this
                # chapter. Require a reference to the clue or its assigned card.
                names = [_text(sec.get(k)) for k in ('world_id', 'world_title', 'title')]
                signs = _text(sec.get('visible_signs'))
                if not (any(len(n) >= 2 and re.search(rf'(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])', focus_text) for n in names)
                        or any(part in focus_text for part in re.findall(r'(?=([一-龥]{4}))', signs))
                        or (len(signs) >= 2 and signs in focus_text)):
                    continue
            title = _text(sec.get('title') or sec.get('world_title') or '暗线')
            if unlock_ch is not None and int(chapter_index) >= unlock_ch:
                if truth := _text(sec.get('truth'), 220):
                    visible_lines.append(f'- 【{title}·本章可揭晓】{truth}')
            else:
                signs = _text(sec.get('visible_signs'), 180)
                knowers = '' if chapter_detail else _text(sec.get('initial_knowers'), 100)
                if chapter_detail:
                    title = '当前线索'
                if signs:
                    visible_lines.append(
                        f'- 【{title}·当前仅见表象，底牌未揭】可见征兆：{signs}'
                        + (f'（初始知情方：{knowers}）' if knowers else '')
                    )
        if visible_lines:
            lines.append('### 当前章节可见表象（未到揭晓章的底层真相已隔离）')
            lines.extend(visible_lines if chapter_detail else visible_lines[:6])

    return '\n'.join(lines) if len(lines) > 1 else ''


def is_offscreen_milestone(row: Any) -> bool:
    """Recognize references copied into character cards by older 2C merges."""
    value = row.get('stage') if isinstance(row, dict) else row
    return _text(value).startswith(('独立暗线·', '暗线阴谋·'))


def render_scoped_characters_for_stage(
    character_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    *,
    chapter_index: int = 1,
    focus_ids: list[str] | tuple[str, ...] | set[str] = (),
    focus_text: str = '',
    include_relations: bool = True,
    max_chars: int = 12,
    assigned_only: bool = False,
) -> str:
    """Render concrete, non-truncated character profiles, errands, static state & relations for 3A/3B/3C/4A/4B."""
    cards = [c for c in (character_cards or ()) if isinstance(c, dict) and _text(c.get('name'))]
    if not cards:
        return ''
    focus_set = {str(x).strip() for x in focus_ids if str(x or '').strip()}
    # Exclude deceased/retired cards; exclude dormant old-map cards unless explicitly focused/mentioned (auto-wake!)
    live_cards: list[dict[str, Any]] = []
    for c in cards:
        lc = _text(c.get('lifecycle_status')).lower()
        cid_c = _text(c.get('id') or c.get('card_id'))
        nm_c = _text(c.get('name'))
        is_explicit = (cid_c in focus_set) or (nm_c in focus_set) or (focus_text and nm_c and nm_c in focus_text)
        if lc in ('dead', 'retired') and not is_explicit:
            continue
        if lc == 'dormant' and not is_explicit:
            continue
        first_ch = _parse_chapter_num(c.get('first_appear_chapter'))
        if (focus_text or focus_set) and not is_explicit and first_ch and first_ch > chapter_index:
            continue
        live_cards.append(c)
    cards = live_cards
    if focus_set or focus_text:
        prioritized = [
            c for c in cards
            if _text(c.get('id') or c.get('card_id')) in focus_set
            or _text(c.get('name')) in focus_set
            or _text(c.get('character_tier')).lower() == 'protagonist'
            or (focus_text and _text(c.get('name')) and _text(c.get('name')) in focus_text)
        ]
        # Keep prioritized first, then fill remaining slots up to max_chars so related offscreen cast stay readable
        seen_ids = {_text(c.get('id') or c.get('card_id') or c.get('name')) for c in prioritized}
        rest = [c for c in cards if _text(c.get('id') or c.get('card_id') or c.get('name')) not in seen_ids]
        if assigned_only:
            cards = prioritized
            if not cards:
                return ''
        else:
            cards = (prioritized + rest)[:max_chars] if prioritized else cards[:max_chars]
    else:
        cards = cards[:max_chars]
    allowed_targets = {
        _text(c.get('id') or c.get('card_id')) for c in cards
    } | {_text(c.get('name')) for c in cards}

    lines: list[str] = ['## 前置具体人物当前档案、私事与静态状态（直接按具体人物身份、所在与已知推进）']
    for c in cards:
        cid = _text(c.get('id') or c.get('card_id'))
        name = _text(c.get('name'))
        role = _text(c.get('role'))
        tier = _text(c.get('character_tier'))
        meta = ' · '.join(x for x in (cid, role, tier) if x)
        bits: list[str] = []
        for k, lbl, cap in (
            ('identity_and_appearance', '身份特征', 160),
            ('life_background', '出身背景', 180),
            ('situation', '当下处境', 260),
            ('daily_life_and_routine', '日常营生', 220),
            ('ongoing_affairs', '手头正在办的事', 260),
            ('want', '眼下诉求', 220),
            ('ability_limits', '能力与限制', 260),
            ('golden_finger', '特殊能力与负荷', 240),
            ('knowledge_scope', '已知/未知与消息来路', 280),
            ('speech_and_habits', '说话与处事做法', 240),
            ('personal_key_events', '个人关键旧事/计划', 220),
            ('fear_and_bottom_line', '底线/软肋', 180),
            ('ooc_redline', '不会做的事', 160),
        ):
            if val := _text(c.get(k), cap):
                bits.append(f'{lbl}：{val}')
        # Always surface concrete live/static state whenever present (location, state, wounds, mood)
        live = [
            f'{lbl}:{v}'
            for k, lbl in (
                ('last_known_location', '当前所在'),
                ('current_state', '当前静态状态'),
                ('physical_state', '身体/伤势'),
                ('current_mood', '当下心境'),
            )
            if (v := _text(c.get(k), 140))
        ]
        if live:
            bits.append('当前实况[' + '｜'.join(live) + ']')
        # Volume planners can see the trajectory. In a chapter the current
        # position takes precedence over future milestones and offstage plans.
        milestones = c.get('arc_milestones')
        if isinstance(milestones, list):
            milestones = [row for row in milestones if not is_offscreen_milestone(row)]
            if focus_ids or focus_text:
                milestones = [
                    row for row in milestones if isinstance(row, dict)
                    and row.get('status') in ('active', 'done')
                    and (_parse_chapter_num(row.get('chapter')) or 0) <= chapter_index
                ]
        arc_bits = [x for x in (
            f"起点:{_text(c.get('arc_start'), 80)}" if _text(c.get('arc_start')) else '',
            f"方向:{_text(c.get('arc_direction'), 120)}" if _text(c.get('arc_direction')) else '',
            f"阶段节点:{_text(milestones, 200)}" if milestones else '',
        ) if x]
        if arc_bits:
            bits.append('个人演变[' + '｜'.join(arc_bits) + ']')
        if not bits and (txt := _text(c.get('text'), 360)):
            bits.append(txt)
        if include_relations and isinstance(rels := c.get('asymmetric_relations'), list) and rels:
            r_strs: list[str] = []
            for r in rels:
                if not isinstance(r, dict):
                    continue
                tid = _text(r.get('target_id'))
                tnm = _text(r.get('target_name') or tid)
                if focus_set and tid not in allowed_targets and tnm not in allowed_targets:
                    continue
                rbits = [x for x in (
                    f"初期:{_text(r.get('initial_status'), 40)}" if _text(r.get('initial_status')) else '',
                    f"表:{_text(r.get('surface_attitude') or r.get('attitude'), 90)}" if _text(r.get('surface_attitude') or r.get('attitude')) else '',
                    f"里:{_text(r.get('true_attitude'), 90)}" if _text(r.get('true_attitude')) else '',
                    f"往事:{_text(r.get('shared_history'), 120)}" if _text(r.get('shared_history')) else '',
                    f"知情:{_text(r.get('knows_about_target'), 120)}" if _text(r.get('knows_about_target')) else '',
                    f"态度演进:{_text(r.get('attitude_evolution_stages'), 160)}" if _text(r.get('attitude_evolution_stages')) else '',
                ) if x]
                if tnm and rbits:
                    r_strs.append(f"对{tnm}（{'｜'.join(rbits)}）")
            if r_strs:
                bits.append('已有关系：' + '；'.join(r_strs[:6]))
        lines.append(f'- 「{name}」（{meta}）：' + '；'.join(bits))
    return '\n'.join(lines) if len(lines) > 1 else ''


def _parse_chapter_span_bounds(raw: Any) -> tuple[int | None, int | None]:
    txt = _text(raw, 80)
    if not txt:
        return None, None
    nums = [int(x) for x in re.findall(r'\d{1,4}', txt)]
    if not nums:
        return None, None
    if len(nums) == 1:
        return nums[0], nums[0]
    lo, hi = nums[0], nums[1]
    return (min(lo, hi), max(lo, hi))


def note_planned_subplot_closures(arcs: Any, identifiers: Any, batch_end: int) -> None:
    """Only post-acceptance updates can set an actual closing chapter or outcome."""
    if not isinstance(arcs, list) or not isinstance(identifiers, list):
        return
    keys = {_text(x).casefold() for x in identifiers if _text(x)}
    for arc in arcs:
        if not isinstance(arc, dict) or arc.get('closed_at_chapter') or arc.get('actual_outcome'):
            continue
        if _text(arc.get('status')).lower().startswith(_CLOSED_SUB_ARC_MARKERS):
            continue
        if any(_text(arc.get(k)).casefold() in keys for k in ('id', 'title')):
            arc['planned_closure_by'] = batch_end


def render_static_facts_and_subplots_block(
    payload: dict[str, Any],
    *,
    chapter_index: int | None = None,
    end_chapter: int | None = None,
) -> str:
    """Render established concrete static facts (fact_ledger / accepted_facts / arcs / volume summaries)
    and window-partitioned subplots (active vs future-fenced vs already-closed) for 3A/3U/3B/3C/4A/4B."""
    sections: list[str] = []

    # 1. Established fact ledger (nouns, numbers, items, holdings, statuses)
    fl = payload.get('fact_ledger')
    fl_lines: list[str] = []
    if isinstance(fl, dict):
        for raw_ln in (fl.get('lines') or ())[:16]:
            if s := _text(raw_ln, 240):
                fl_lines.append(f'- {s}')
        if not fl_lines and (pb := _text(fl.get('prompt_block'), 1200)):
            fl_lines.append(pb)
    elif isinstance(fl, list):
        for raw_ln in fl[:16]:
            if s := _text(raw_ln, 240):
                fl_lines.append(f'- {s}')
    if fl_lines:
        sections.append('### 已落定的静态事实、物品与数值账本\n' + '\n'.join(fl_lines))

    # 2. Confirmed accepted_facts (when not already mirrored)
    acc = payload.get('accepted_facts')
    if isinstance(acc, list) and acc:
        acc_lines: list[str] = []
        for f in acc[:14]:
            if isinstance(f, dict):
                ent = _text(f.get('entity_id') or f.get('subject') or f.get('holder'), 40)
                pred = _text(f.get('predicate') or f.get('field'), 40)
                val = _text(f.get('value') or f.get('text') or f.get('summary') or f.get('description'), 220)
                if ent and val:
                    acc_lines.append(f'- {ent}{("·" + pred) if pred else ""} = {val}')
                elif val:
                    ch_tag = f"第{f['chapter_index']}章：" if f.get('chapter_index') else ''
                    acc_lines.append(f'- {ch_tag}{val}')
                elif ent:
                    acc_lines.append(f'- {ent}{("·" + pred) if pred else ""}')
            elif s := _text(f, 220):
                acc_lines.append(f'- {s}')
        if acc_lines:
            sections.append('### 前文已成立具体事实\n' + '\n'.join(acc_lines))

    # 3. Active character arcs & prior volume summaries
    assigned = payload.get('current_detailed_chapter')
    people = assigned.get('present_cast_ids') if isinstance(assigned, dict) else None
    local_cast = {_text(person) for person in people} if isinstance(people, (list, tuple)) else set()
    if isinstance(arcs := payload.get('active_character_arcs'), list) and arcs:
        arc_lines = []
        for arc in arcs:
            if isinstance(arc, dict):
                if local_cast and _text(arc.get('id') or arc.get('character_id')) not in local_cast:
                    continue
                if chapter_index and (_parse_chapter_num(arc.get('chapter')) or 0) > chapter_index:
                    continue
                if is_offscreen_milestone(arc.get('current_stage')) or arc.get('status') == 'planned':
                    continue
            if summary := _text(arc, 180):
                arc_lines.append(f'- {summary}')
        if arc_lines:
            sections.append('### 人物已推进到的状态\n' + '\n'.join(arc_lines))
    if isinstance(vsum := payload.get('volume_summaries'), list) and vsum:
        vs_lines = [f'- {_text(v, 220)}' for v in vsum[-3:] if _text(v, 220)]
        if vs_lines:
            sections.append('### 前卷已成立格局\n' + '\n'.join(vs_lines))

    # 4. Keep chapter assignments and accepted outcomes distinct.
    raw_subs = payload.get('volume_sub_arcs')
    if not isinstance(raw_subs, list) or not raw_subs:
        vb = payload.get('volume_outline') if isinstance(payload.get('volume_outline'), dict) else {}
        raw_subs = vb.get('sub_arcs') if isinstance(vb.get('sub_arcs'), list) else []
    if isinstance(raw_subs, list) and raw_subs:
        active_sub_lines: list[str] = []
        future_sub_lines: list[str] = []
        closed_sub_lines: list[str] = []
        win_start = int(chapter_index) if chapter_index is not None else None
        win_end = int(end_chapter) if end_chapter is not None else win_start
        detail = payload.get('current_detailed_chapter')
        single_chapter = isinstance(detail, dict) and win_start is not None and win_start == win_end
        assigned_chapter = single_chapter and bool(local_cast) and 'sub_arc_ids' in detail
        references = ''
        if single_chapter:
            references = ' '.join(_text(detail.get(key)) for key in ('sub_arc_ids', 'subplot_progress', 'offscreen_clock_tick'))
            volume = payload.get('volume_outline') or {}
            if isinstance(volume, dict):
                for slot in volume.get('chapter_slots') or ():
                    if isinstance(slot, dict) and _parse_chapter_num(slot.get('chapter_index')) == win_start:
                        if local_cast and 'sub_arc_ids' in slot:
                            assigned_chapter = True
                        references += ' ' + _text(slot.get('sub_arc_ids')) + ' ' + _text(slot.get('subplot_step'))
        for s in raw_subs:
            if isinstance(s, dict):
                ttl = _text(s.get('title') or s.get('name') or s.get('id'), 80)
                if not ttl:
                    continue
                status_txt = _text(s.get('status') or s.get('arc_status'), 60)
                status_low = status_txt.lower()
                closed_ch = _parse_chapter_num(s.get('closed_at_chapter'))
                if closed_ch is None and status_low.startswith(_CLOSED_SUB_ARC_MARKERS) and not s.get('actual_outcome'):
                    closed_ch = _parse_chapter_num(status_txt)
                # Historical 3C wrote “已收束（第N章批）” for a plan, ahead of drafting.
                legacy_plan = '章批' in status_txt and not s.get('actual_outcome')
                has_cont = any(tok in status_low for tok in _CONTINUING_SUB_ARC_MARKERS)
                if closed_ch is not None:
                    is_closed = not legacy_plan and not has_cont and (win_start is None or closed_ch < win_start)
                else:
                    is_closed = not legacy_plan and not has_cont and status_low.startswith(_CLOSED_SUB_ARC_MARKERS)
                if is_closed:
                    res = _text(s.get('actual_outcome') or s.get('closure_static_changes') or s.get('volume_outcome'), 140)
                    ctag = f'（第{closed_ch}章已收束）' if closed_ch else (f'（{status_txt}）' if status_txt else '（已收束）')
                    closed_sub_lines.append(f'- 「{ttl}」{ctag}' + (f'：{res}' if res else ''))
                    continue
                lo_ch, hi_ch = _parse_chapter_span_bounds(s.get('chapter_span') or s.get('start_chapters'))
                if win_end is not None and lo_ch is not None and lo_ch > win_end:
                    if assigned_chapter:
                        continue
                    span_lbl = _text(s.get('chapter_span') or s.get('start_chapters'), 40)
                    future_sub_lines.append(f'- 「{ttl}」（预定 {span_lbl}，本批暂未到窗口，勿提前抢演）')
                    continue
                aid = _text(s.get('id'))
                if single_chapter and ttl not in references and not (
                    aid and re.search(rf'(?<![A-Za-z0-9_]){re.escape(aid)}(?![A-Za-z0-9_])', references)
                ):
                    continue
                if win_start is not None and hi_ch is not None and hi_ch < win_start and not has_cont and not single_chapter:
                    continue
                closure_by = closed_ch if legacy_plan else _parse_chapter_num(s.get('planned_closure_by'))
                bits = [x for x in (
                    f"编号:{aid}" if aid else '',
                    f"区间:{_text(s.get('chapter_span') or s.get('start_chapters'), 60)}" if _text(s.get('chapter_span') or s.get('start_chapters')) else '',
                    f"支线分类:{_text(s.get('subplot_category'), 30)}" if _text(s.get('subplot_category')) else '',
                    f"来源类型:{_text(s.get('origin_type'), 30)}" if _text(s.get('origin_type')) else '',
                    f"来源与人物:{_text(s.get('source_and_cast') or s.get('trigger_and_person'), 140)}" if _text(s.get('source_and_cast') or s.get('trigger_and_person')) else '',
                    f"推进经过:{_text(s.get('concrete_steps') or s.get('turning_points'), 220)}" if _text(s.get('concrete_steps') or s.get('turning_points')) else '',
                    f"原定收束批次至第{closure_by}章" if closure_by else '',
                    f"计划结果:{_text(s.get('closure_static_changes') or s.get('protagonist_gain') or s.get('volume_outcome'), 240)}"
                    if _text(s.get('closure_static_changes') or s.get('protagonist_gain') or s.get('volume_outcome')) else '',
                ) if x]
                if assigned_chapter:
                    # The assigned chapter already supplies this turn. A full
                    # synopsis here would hand the ending to the current POV.
                    bits = [x for x in bits if not x.startswith(('推进经过:', '计划结果:', '原定收束批次'))]
                active_sub_lines.append(f'- 【支线·{ttl}】' + '｜'.join(bits))
            elif txt := _text(s, 200):
                active_sub_lines.append(f'- {txt}')
        if active_sub_lines:
            sections.append('### 当前窗口活跃支线（卷纲安排，具体进展以本章分配和前文实况为准）\n' + '\n'.join(active_sub_lines))
        if future_sub_lines:
            sections.append('### 后续窗口支线（未到区间，本批勿提前抢演消耗）\n' + '\n'.join(future_sub_lines))
        if closed_sub_lines:
            sections.append('### 已收束支线（仅作前情背景结果，严禁重演）\n' + '\n'.join(closed_sub_lines))

    if not sections:
        return ''
    hdr = f'## 第{chapter_index}章前的实况与支线安排' if chapter_index else '## 前文实况与支线安排'
    return hdr + '\n' + '\n\n'.join(sections)


def format_previous_chapter_handoff(
    previous_chapters: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    *,
    world_cursor_prose: str = '',
    prev_prose_tail: str = '',
    current_chapter: int = 1,
) -> str:
    """Build deterministic Ch N-1 → Ch N continuity handoff (never silently empty on Ch2+)."""
    if int(current_chapter or 1) <= 1 and not world_cursor_prose and not prev_prose_tail:
        return ''
    lines: list[str] = ['## 前章真实承接（必须接住上章出口状态，禁止断档重启）']
    recent = [c for c in (previous_chapters or ()) if isinstance(c, dict)]
    for pc in recent[-3:]:
        body = pc.get('body') if isinstance(pc.get('body'), dict) else pc
        p_idx = body.get('updated_at_chapter') or _parse_chapter_num(pc.get('card_id')) or '?'
        title = _text(body.get('title'))
        actual = _text(body.get('actual_summary'), 240)
        if actual:
            lines.append(f'- 第{p_idx}章《{title}》[定稿实况]：{actual}')
        else:
            delta = _text(
                body.get('state_delta_summary') or body.get('consequence')
                or body.get('chapter_gain_or_shift') or body.get('goal'),
                240,
            )
            hook = _text(body.get('chapter_hook'), 160)
            if delta or hook:
                lines.append(
                    f'- 第{p_idx}章《{title}》[章卡落点]：{delta}'
                    + (f'｜留钩：{hook}' if hook else '')
                )
    if wc := _text(world_cursor_prose, 700):
        lines.append(f'- 上章出口《世界游标》：{wc}')
    if tail := _text(prev_prose_tail, 600):
        lines.append(f'- 上章定稿尾段：\n{tail}')
    return '\n'.join(lines) if len(lines) > 1 else ''


def render_volume_slots_for_batch(
    vol_story: dict[str, Any],
    *,
    start_chapter: int = 1,
    end_chapter: int = 8,
) -> str:
    """Format 3A's `chapter_slots` for the target batch so 3B/3C refines slots cleanly into 章纲."""
    slots = vol_story.get('chapter_slots')
    if not isinstance(slots, list) or not slots:
        return ''
    lines: list[str] = [f'### 本卷 3A 已分配的章节剧情槽位（第 {start_chapter}–{end_chapter} 章，请逐章依次细化为纯因果章纲）']
    matched = 0
    for row in slots:
        if not isinstance(row, dict):
            continue
        cidx = _parse_chapter_num(row.get('chapter_index') or row.get('chapter'))
        if cidx is not None and not (start_chapter <= cidx <= end_chapter):
            continue
        matched += 1
        tag = f'第{cidx}章' if cidx is not None else f'槽位{matched}'
        rhythm = _text(row.get('rhythm_role') or row.get('pacing_role') or row.get('tension_level'))
        head = f'- {tag}' + (f'［{rhythm}］' if rhythm else '')
        bits = [x for x in (
            f"所属段:{_text(row.get('stage_title') or row.get('stage_id'))}" if _text(row.get('stage_title') or row.get('stage_id')) else '',
            f"本章实事:{_text(row.get('plot_mission') or row.get('mission'))}" if _text(row.get('plot_mission') or row.get('mission')) else '',
            f"关联支线:{_text(row.get('sub_arc_ids'))}" if row.get('sub_arc_ids') else '',
            f"涉及支线动作:{_text(row.get('subplot_step') or row.get('threads'))}" if _text(row.get('subplot_step') or row.get('threads')) else '',
            f"开章静态:{_text(row.get('entry_state'))}" if _text(row.get('entry_state')) else '',
            f"章末静态改变:{_text(row.get('exit_shift'))}" if _text(row.get('exit_shift')) else '',
            f"涉及人物:{_text(row.get('present_cast_ids') or row.get('cast_ids'))}" if _text(row.get('present_cast_ids') or row.get('cast_ids')) else '',
        ) if x]
        lines.append(head + ('｜' + '；'.join(bits) if bits else ''))
    return '\n'.join(lines) if matched else ''


def render_chapter_outline_for_fine_script(
    detail: dict[str, Any],
    *,
    chapter_index: int = 1,
    lookahead: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
) -> str:
    """Format an approved Chapter Outline (章纲) cleanly for Step 4 Fine Outline (细纲) decomposition."""
    if not isinstance(detail, dict) or not detail:
        return ''
    title = _text(detail.get('title')) or f'第{chapter_index}章'
    lines: list[str] = [f'## 本章已确认《章纲》（第{chapter_index}章《{title}》｜细纲直接把这里的人物、地点、做法与静态改变依次展开，准备写进正文）']
    if entry := _text(detail.get('entry_state') or detail.get('entry_context') or detail.get('chapter_causal_spine')):
        lines.append(f'- 开章静态起点：{entry}')
    if task := _text(detail.get('protagonist_active_task') or detail.get('protagonist_drive')):
        lines.append(f'- 主角本章要办的正事：{task}')
    if solo := _text(detail.get('protagonist_solo_space')):
        if not _text(detail.get('event_progression')):
            lines.append(f'- 主角独自做的事：{solo}')
        elif solo not in _text(detail.get('event_progression')):
            lines.append(f'- 独处部分的详略参考（与本章经过合用）：{solo}')
    if obs := _text(detail.get('obstacle_and_info_gap')):
        lines.append(f'- 眼前阻力与各方知情差：{obs}')

    # Prefer structured `event_chain` if present (supports both new concrete `{who_and_where, action, static_change}` and legacy keys)
    ev_chain = detail.get('event_chain')
    if isinstance(ev_chain, list) and ev_chain:
        lines.append('- 章纲经过的索引（同一件事合在一起展开）：')
        for idx, ev in enumerate(ev_chain, 1):
            if isinstance(ev, dict):
                if ev.get('who_and_where') or ev.get('action') or ev.get('action_and_response') or ev.get('static_change'):
                    action = _text(ev.get('action') or ev.get('action_and_response'))
                    bits = [x for x in (
                        f"人物与地点：{_text(ev.get('who_and_where'))}" if _text(ev.get('who_and_where')) else '',
                        f'具体做法与应对：{action}' if action else '',
                        f"发生后的静态改变：{_text(ev.get('static_change'))}" if _text(ev.get('static_change')) else '',
                    ) if x]
                    lines.append(f'  {idx}. ' + ' → '.join(bits))
                else:
                    ename = _text(ev.get('event') or ev.get('title')) or f'事件{idx}'
                    bits = [x for x in (
                        f"起因:{_text(ev.get('trigger'))}" if _text(ev.get('trigger')) else '',
                        f"做法与阻力:{_text(ev.get('action_and_obstacle'))}" if _text(ev.get('action_and_obstacle')) else '',
                        f"转折:{_text(ev.get('turn'))}" if _text(ev.get('turn')) else '',
                        f"静态结果:{_text(ev.get('outcome'))}" if _text(ev.get('outcome')) else '',
                    ) if x]
                    lines.append(f"  {idx}. 【{ename}】{'；'.join(bits) if bits else _text(ev)}")
            elif txt := _text(ev):
                lines.append(f'  {idx}. {txt}')
    if (prog := _text(detail.get('event_progression'))) and prog not in '\n'.join(lines):
        lines.append(f'- 本章依次经过：{prog}')

    if sp := detail.get('subplot_progress'):
        lines.append(f'- 本章支线推进与静态改变：{_text(sp)}')

    for k, lbl in (
        ('locations', '具体地点'),
        ('story_time_and_span', '书内时间跨度'),
        ('character_dynamics', '人物互动与认知变动'),
        ('event_conditions', '与本章做法有关的已定条件'),
        ('narrative_speed_mix', '本章详略'),
        ('tension_level', '节奏档位'),
        ('stage_engine', '章节引擎'),
        ('offscreen_clock_tick', '主角不在场时别处发生的事'),
        ('chapter_gain_or_shift', '章末结果'),
        ('chapter_hook', '章末留给下章的具体未了之事'),
    ):
        if val := _text(detail.get(k)):
            if k == 'chapter_gain_or_shift':
                lines.append('## 下章接续（本章结束时已经发生，供核对收场）')
            lines.append(f'- {lbl}：{val}')

    # Non-spoiling lookahead fence so Step 4 doesn't swallow Ch N+1's plot
    if lookahead:
        nxt = lookahead[0] if isinstance(lookahead[0], dict) else {}
        nxt_idx = nxt.get('chapter_index', int(chapter_index) + 1)
        nxt_title = _text(nxt.get('title'), 60)
        nxt_head = _text(nxt.get('protagonist_active_task') or nxt.get('chapter_causal_spine') or nxt.get('event_progression'), 120)
        if nxt_head:
            lines.append(f'- 下章边界提醒（第{nxt_idx}章《{nxt_title}》起手方向，本章只衔接到门口，勿抢演）：{nxt_head}')

    return '\n'.join(lines)


def detect_outline_detail_bleed(text: str) -> list[str]:
    """Lightweight diagnostic detecting obvious prose micro-detail / camera choreography bleed in outlines."""
    if not text:
        return []
    hits = sorted({m.group(0) for m in _MICRO_DETAIL_BLEED_RE.finditer(text)})
    return hits


def _positive_int(val: Any) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)) and int(val) > 0:
        return int(val)
    if isinstance(val, str) and val.strip().isdigit() and int(val.strip()) > 0:
        return int(val.strip())
    return None


def render_length_scale_block(
    payload: dict[str, Any] | None,
    *,
    stage: str,
    volume_index: int | None = None,
    start_chapter: int | None = None,
    end_chapter: int | None = None,
) -> str:
    """Render stage-scoped book/volume/unit/chapter length budget using nw.length_settings."""
    from nw.length_settings import resolve_chapter_word_budget

    p = payload if isinstance(payload, dict) else {}
    prefs = p.get('wizard_preferences') if isinstance(p.get('wizard_preferences'), dict) else {}
    ref = p.get('project_card_reference') if isinstance(p.get('project_card_reference'), dict) else {}
    card = ref.get('card') if isinstance(ref.get('card'), dict) else ref
    card_lp = card.get('length_preferences') if isinstance(card.get('length_preferences'), dict) else {}
    book = p.get('book_outline') if isinstance(p.get('book_outline'), dict) else {}
    book_lp = book.get('length_plan') if isinstance(book.get('length_plan'), dict) else {}

    target_words = (
        _positive_int(prefs.get('target_words'))
        or _positive_int(card_lp.get('target_words'))
        or _positive_int(book_lp.get('target_words'))
    )
    chapter_count = (
        _positive_int(prefs.get('target_chapters'))
        or _positive_int(prefs.get('chapter_count'))
        or _positive_int(card_lp.get('chapter_count'))
        or _positive_int(card_lp.get('target_chapters'))
        or _positive_int(book_lp.get('chapter_count'))
    )
    st = str(stage or '').strip().lower()
    volume_count = (
        _positive_int(card_lp.get('volume_count'))
        or _positive_int(prefs.get('volume_count'))
        or (
            len(book['volume_roadmap'])
            if st not in ('1a', '1b') and isinstance(book.get('volume_roadmap'), list) and book['volume_roadmap']
            else None
        )
    )
    length_mode = _text(prefs.get('length_mode') or card_lp.get('length_mode')).lower()
    chapter_target_words = (
        _positive_int(prefs.get('chapter_target_words'))
        or _positive_int(card_lp.get('chapter_target_words'))
    )

    merged_prefs: dict[str, Any] = {}
    if target_words:
        merged_prefs['target_words'] = target_words
    if chapter_count:
        merged_prefs['chapter_count'] = chapter_count
    if chapter_target_words:
        merged_prefs['chapter_target_words'] = chapter_target_words
    if length_mode:
        merged_prefs['length_mode'] = length_mode

    budget = resolve_chapter_word_budget(merged_prefs)
    avg_words = max(800, int(budget.get('avg_words') or 2800))
    ch_label = _text(p.get('target_words_hint')) or str(budget.get('label') or '2,200–3,500 字')
    est_chapters = chapter_count or (max(3, round(target_words / avg_words)) if target_words else None)

    def _rec_volumes(tw: int) -> str:
        if tw <= 35_000:
            return '1 卷（短篇快收束）'
        if tw <= 400_000:
            return '3–4 卷（每卷约 25–40 章）'
        if tw <= 750_000:
            return '4–6 卷（每卷约 30–45 章）'
        if tw <= 1_250_000:
            return '6–8 卷（每卷约 40–60 章）'
        return '8–12 卷（每卷约 50–75 章）'

    lines: list[str] = ['## 本步篇幅体量与容量标尺']

    scale_bits: list[str] = []
    if target_words:
        if target_words >= 10000 and target_words % 10000 == 0:
            scale_bits.append(f'目标总字数约 {target_words // 10000} 万字')
        elif target_words >= 10000:
            scale_bits.append(f'目标总字数约 {target_words / 10000:.1f} 万字')
        else:
            scale_bits.append(f'目标总字数约 {target_words:,} 字')
    if volume_count:
        scale_bits.append(f'计划 {volume_count} 卷')
    elif target_words and st != '1a':
        scale_bits.append(f'建议分卷 {_rec_volumes(target_words)}')
    if est_chapters:
        tag = '约' if not chapter_count else '计划'
        scale_bits.append(f'{tag} {est_chapters} 章')

    if st == '1a':
        if scale_bits:
            lines.append('- 全书体量：' + '｜'.join(scale_bits))
        lines.append(f'- 单章字数口径：{ch_label}')
        if target_words and target_words <= 35_000:
            lines.append('- 体量节奏要求：短篇快节拍，核心冲突与大高潮需在有限节数内紧凑兑现，不铺冗余长线。')
        elif target_words:
            lines.append('- 体量节奏要求：让开篇的吸引力在中后期有新的发展，给重大转折留下足够的积累。')
        else:
            lines.append('- 依据构想可持续发展的空间估计适合的篇幅，在定位中说明。')
        return '\n'.join(lines)

    if st == '1b':
        if scale_bits:
            lines.append('- 全书体量与折算规模：' + '｜'.join(scale_bits))
        lines.append(f'- 单章容量口径：{ch_label}')
        lines.append('- 落纲对齐：`volume_roadmap` 的卷数与每卷章节跨度须贴合上述全书规模，各卷篇幅依事情的分量确定。')
        return '\n'.join(lines)

    if st == '3a':
        v_span = ''
        if volume_index is not None and isinstance(vr := book.get('volume_roadmap'), list):
            for idx, v in enumerate(vr, 1):
                if not isinstance(v, dict):
                    continue
                vi = _positive_int(v.get('volume_index')) or idx
                if vi == int(volume_index):
                    v_span = _text(v.get('chapter_span') or v.get('chapter_range'), 60)
                    break
        if scale_bits:
            lines.append('- 全书体量对照：' + '｜'.join(scale_bits))
        if v_span:
            lines.append(f'- 第 {volume_index} 卷大纲规划跨度：{v_span}')
        lines.append(f'- 单章容量标尺：{ch_label}')
        lines.append('- 依据本卷各次转折安排阶段。展开真正改变后续走向的经历，主角成长和旁人的事情都按实际需要占用篇幅。')
        return '\n'.join(lines)

    if st == '3u':
        sc = int(start_chapter or 1)
        ec = int(end_chapter or (sc + 4))
        unit_n = max(1, ec - sc + 1)
        est_unit_words = unit_n * avg_words
        lines.append(f'- 本单元体量：第 {sc}–{ec} 章（共 {unit_n} 章｜单章 {ch_label}｜单元总容量约 {est_unit_words:,} 字）')
        lines.append('- 按本段分到的事件和已有章界补缺。跨批事件保留本段进度。')
        return '\n'.join(lines)

    if st in ('3b', '3c'):
        sc = int(start_chapter or 1)
        ec = int(end_chapter or (sc + 4))
        lines.append(f'- 本批逐章篇幅：第 {sc}–{ec} 章｜单章容量 {ch_label}')
        lines.append('- 批次只决定这次交付哪些章。事情能在本章了结就收场，需要跨章时交代进展到何处。')
        return '\n'.join(lines)

    return ''


def render_core_selling_point_anchor(
    book_outline: dict[str, Any] | None,
    *,
    compact: bool = True,
) -> str:
    """Render a concise 1-3 line book-specific selling-point & reader-promise anchor (never for Step 5 prose)."""
    bo = book_outline if isinstance(book_outline, dict) else {}
    if not bo:
        return ''
    fields: tuple[tuple[str, str, int], ...] = (
        ('core_selling_point', '本书核心卖点', 200),
        ('reader_promise', '读者核心承诺', 180),
        ('protagonist_payoff_dna', '主角独有看点/破局基因', 180),
    )
    if not compact:
        fields = fields + (
            ('protagonist_emotional_anchor', '主角活人情感锚点', 180),
            ('no_easy_exit', '核心两难张力', 160),
        )
    lines: list[str] = ['## 本书核心看点锚点（所有人物、局势与事件推进须服务于本书独有看点，不跑偏成流水套话）']
    for key, label, cap in fields:
        if val := _text(bo.get(key), cap):
            lines.append(f'- {label}：{val}')
    return '\n'.join(lines) if len(lines) > 1 else ''


_MYSTERY_ATOMS_GENRES = frozenset({
    'GENRE_XUANYI', 'GENRE_TUILI', 'GENRE_JINGSONG', 'GENRE_LINGYI',
    'AT_XUANYI', 'AT_TUILI', 'AT_XINGZHEN', 'AT_JINGSONG', 'AT_GUAITAN', 'TR_TUILI', 'TR_JIEMI',
})
_ROMANCE_ATOMS_GENRES = frozenset({
    'GENRE_XIANDAI_YANQING', 'GENRE_GUDAI_YANQING', 'GENRE_QINGCHUN',
    'AT_YANQING', 'AT_TIANCHONG', 'AT_NUELIAN', 'AT_HUNLIAN', 'AT_QINGCHUN',
})
_SLICE_BUILD_ATOMS_GENRES = frozenset({
    'GENRE_XIANSHI', 'GENRE_ZHIYE',
    'AT_ZHONGTIAN', 'AT_JIJIAN', 'AT_JINGYING', 'AT_RICHANG', 'AT_MEISHI',
    'TR_ZHONGTIAN', 'TR_JIJIAN', 'TR_JINGYING',
})
_COMBAT_UPGRADE_ATOMS_GENRES = frozenset({
    'GENRE_XUANHUAN', 'GENRE_XIANXIA', 'GENRE_WUXIA', 'GENRE_KEHUAN', 'GENRE_YOUXI',
    'AT_GAOWU', 'AT_XIANXIA', 'AT_XUANHUAN', 'AT_MOSHI', 'AT_WUXIA', 'AT_SHENGJI',
    'TR_SHENGJI', 'TR_DALIAN', 'TR_WUDI', 'TR_FUCHOU', 'TR_CHONGSHENG', 'TR_XITONG',
})


def _resolve_bagu_genre_track(payload: dict[str, Any] | None) -> str:
    """Route structural craft mechanics by genre track so romance/mystery/slice are never polluted by battle tropes."""
    intent = resolve_author_intent(payload)
    p = payload if isinstance(payload, dict) else {}
    bo = p.get('book_outline') if isinstance(p.get('book_outline'), dict) else {}

    tokens = set(intent['atoms']) | set(intent['genre_ids']) | set(intent['tropes'])
    label_blob = ' '.join([
        intent['channel'],
        intent['combo_label'],
        ' '.join(intent['genre_names']),
        ' '.join(intent['trope_names']),
        _text(bo.get('story_drive_mode')),
    ])

    has_combat_upgrade = bool(tokens & _COMBAT_UPGRADE_ATOMS_GENRES) or any(
        tok in label_blob for tok in ('高武', '修仙', '仙侠', '玄幻', '末世', '升级', '打脸', '复仇', '权谋', '争霸', '鉴宝', '逆袭', '爽文', '无敌', '战神')
    )
    has_mystery = bool(tokens & _MYSTERY_ATOMS_GENRES) or any(
        tok in label_blob for tok in ('悬疑', '推理', '刑侦', '探案', '惊悚', '规则怪谈', '解谜')
    )
    if has_mystery:
        return 'mystery_case'

    has_romance = bool(tokens & _ROMANCE_ATOMS_GENRES) or any(
        tok in label_blob for tok in ('言情', '甜宠', '虐恋', '婚恋', '先婚后爱', '破镜重圆', '暗恋', '双强情感', '恋爱')
    )
    if has_romance and not has_combat_upgrade:
        return 'romance_emotion'

    has_slice = bool(tokens & _SLICE_BUILD_ATOMS_GENRES) or any(
        tok in label_blob for tok in ('种田', '基建', '日常', '经营', '美食', '慢热生活', '职场现实')
    )
    if has_slice and not has_combat_upgrade:
        return 'slice_build'

    return 'upgrade_payoff'


def render_bagu_structure_method(
    payload: dict[str, Any] | None,
    *,
    stage: str,
    volume_index: int = 1,
    start_chapter: int = 1,
) -> str:
    """Choose a craft question for the current decision, keeping the outline open."""
    st = stage.lower()
    track = _resolve_bagu_genre_track(payload)
    if st == '1a':
        angle = {
            'romance_emotion': '两人的相处怎样改变了他们各自最想过的生活？他们越靠近，什么选择越难做，也越值得做？',
            'mystery_case': '最初的疑问解开后，哪件理所当然的事反倒变得可疑？追到最后会动摇谁原先的判断？',
            'slice_build': '从一件日常的事想到主角想亲手经营出的生活。身边谁也会因此过上不同的日子，反过来给他新的可能？',
        }.get(track, '有了这份本事，主角原来不值得冒的险，哪一次值得了？等他真正掌握它，他能开创怎样的做法，让原本占尽优势的人也得重新考虑如何应对？')
        return '## 构想开发\n' + angle
    if st == '1b':
        return ('## 长篇发展\n从结局回看，哪件前事改变了后来的选择？顺写时交代它的缘由和结果，'
                '再写这个结果实际促成的下一件事。篇写总区域，卷写区域及相关人物，章才细到地点内的经过。')
    if st == '2c':
        return '## 人物交集\n人物各有自己的事。哪些真实往来会改变他们今天的决定？尚未发生的相遇留给后续故事。'
    if st == '3a':
        return ('## 本卷经历\n同一条当地常识，普通人为何这样用？主角凭自己的经历或本领，能否有另一种用法？'
                '考虑此前谁曾因误解做出重要决定，到了揭晓时，写清这次认识的改变如何影响后续。')
    if st == '3u':
        return '## 分配经过\n看本段最值得读者跟随的变化在哪里。重复过程可跨过，承接未完事件，按实际进度决定章界。'
    if st in ('3b', '3c'):
        return ('## 取舍\n把本章分得的事情想到底。读者在为谁担心，又会因为什么松一口气？'
                '写足决定结果的经过，已解决的事在此交代清楚。')
    return ''


_CLOSED_SUB_ARC_MARKERS = ('已收束', '收束', '已完结', '完结', '已闭合', '闭合', '已完成', '已关闭', 'closed', 'completed', 'done')
_CONTINUING_SUB_ARC_MARKERS = ('跨卷', '延续', '未完', '待续', '未收束', '未闭合', '转卷', '下卷', '续接', 'ongoing', 'continuing', 'open')


def collect_continuing_volume_sub_arcs(
    active_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    *,
    current_volume_index: int,
) -> list[dict[str, Any]]:
    """Collect unclosed / cross-volume continuing subplots from earlier volume cards for Step 3A."""
    cur_v = int(current_volume_index or 1)
    if cur_v <= 1 or not active_cards:
        return []
    vol_rows: list[tuple[int, dict[str, Any]]] = []
    for c in active_cards:
        if not isinstance(c, dict) or c.get('kind') != 'volume':
            continue
        m = re.search(r'(\d+)$', str(c.get('card_id') or ''))
        if not m:
            continue
        vnum = int(m.group(1))
        if 1 <= vnum < cur_v and isinstance(c.get('body'), dict):
            vol_rows.append((vnum, c['body']))
    vol_rows.sort(key=lambda pair: pair[0])

    by_key: dict[str, dict[str, Any]] = {}
    for vnum, body in vol_rows:
        for arc in (body.get('sub_arcs') or ()):
            if not isinstance(arc, dict):
                continue
            title = _text(arc.get('title') or arc.get('arc_title') or arc.get('name'), 100)
            aid = _text(arc.get('id'), 40)
            if not title and not aid:
                continue
            key = aid or title
            status = _text(arc.get('status') or arc.get('arc_status'), 60).lower()
            if '章批' in status and not arc.get('actual_outcome'):
                status = ''
            outcome = _text(arc.get('actual_outcome') or arc.get('volume_outcome') or arc.get('closure_static_changes') or arc.get('resolution'), 240)
            blob = f'{status} {outcome}'.lower()
            has_cont = any(tok in blob for tok in _CONTINUING_SUB_ARC_MARKERS)
            is_closed = status.startswith(_CLOSED_SUB_ARC_MARKERS) and not any(tok in status for tok in _CONTINUING_SUB_ARC_MARKERS)
            if is_closed:
                by_key.pop(key, None)
                continue
            if has_cont or (vnum == cur_v - 1 and not status and not any(tok in outcome for tok in ('收束', '完结', '落幕', '闭合'))):
                by_key[key] = {
                    'id': aid or key,
                    'title': title or aid,
                    'from_volume': vnum,
                    'subplot_category': _text(arc.get('subplot_category'), 30),
                    'origin_type': _text(arc.get('origin_type'), 30),
                    'status': status or '跨卷延续',
                    'source_and_cast': _text(arc.get('source_and_cast') or arc.get('trigger_and_person'), 180),
                    'last_progress': _text(arc.get('concrete_steps') or arc.get('turning_points') or arc.get('progression'), 220),
                    'carry_over_state': outcome,
                }
    return list(by_key.values())


def render_continuing_volume_sub_arcs(continuing: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None) -> str:
    """Render unclosed prior-volume subplots cleanly for Step 3A so cross-volume threads are never dropped."""
    rows = [r for r in (continuing or ()) if isinstance(r, dict) and (_text(r.get('title')) or _text(r.get('id')))]
    if not rows:
        return ''
    lines = ['## 前卷未完续接支线（按本卷实际影响取用）']
    for r in rows:
        vtag = f"来自第{r['from_volume']}卷·" if r.get('from_volume') else ''
        ttl = _text(r.get('title') or r.get('id'), 80)
        bits = [x for x in (
            f"支线分类:{_text(r.get('subplot_category'), 30)}" if _text(r.get('subplot_category')) else '',
            f"来源类型:{_text(r.get('origin_type'), 30)}" if _text(r.get('origin_type')) else '',
            f"状态:{_text(r.get('status'), 40)}" if _text(r.get('status')) else '',
            f"起线与涉事人物:{_text(r.get('source_and_cast'), 160)}" if _text(r.get('source_and_cast')) else '',
            f"前卷进展:{_text(r.get('last_progress'), 180)}" if _text(r.get('last_progress')) else '',
            f"遗留落点:{_text(r.get('carry_over_state'), 200)}" if _text(r.get('carry_over_state')) else '',
        ) if x]
        lines.append(f'- 【{vtag}{ttl}】' + '｜'.join(bits))
    return '\n'.join(lines)


