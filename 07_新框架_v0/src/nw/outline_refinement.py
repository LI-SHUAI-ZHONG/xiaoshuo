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
    if intent['title']:
        lines.append(f"- 暂定书名：{intent['title']}")
    tags = [x for x in (
        intent['channel'],
        intent['combo_label'] or (' / '.join(intent['genre_names']) if intent['genre_names'] else ''),
        ('流派：' + '、'.join(intent['trope_names'])) if intent['trope_names'] else '',
        intent['length_label'],
    ) if x]
    if tags:
        lines.append('- 题材与体量：' + '｜'.join(tags))
    if include_idea and intent['idea']:
        lines.append(f"- 作者构想：{intent['idea'][:1200]}")
    if intent['constraints']:
        lines.append(f"- 作者硬约束：{intent['constraints'][:600]}")
    if intent['narrative_person']:
        lines.append(f"- 锁定视角人称：{intent['narrative_person']}")
    if intent['no_golden_finger']:
        lines.append('- 能力口径：作者明确无外挂/无金手指，写实本领与成长路径。')
    elif intent['golden_finger_hint']:
        lines.append(f"- 能力提示：{intent['golden_finger_hint'][:260]}")
    if not intent['has_system_trope']:
        lines.append('- 题材隔离：未选系统流，严禁强行套用系统面板/签到/积分任务。')
    if intent['is_modern']:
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
        title = _text(w.get('title'))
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
) -> str:
    """Render public world rules + chapter-safe visible signs (never leaking locked secret truth)."""
    public_worlds, _, secrets = split_world_public_and_secrets(world_cards)
    if not public_worlds and not secrets:
        return ''

    # Rank worlds touching focus_text first
    if focus_text and len(public_worlds) > max_worlds:
        def _score(w: dict[str, Any]) -> int:
            s = 0
            for key in ('id', 'card_id', 'title', 'locations', 'factions_and_hierarchy'):
                tok = _text(w.get(key))
                if tok and len(tok) >= 2 and tok in focus_text:
                    s += 3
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
        title = _text(w.get('title')) or cid or '世界规则'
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
        for sec in secrets[:6]:
            unlock_ch = _parse_chapter_num(sec.get('unlock_chapter'))
            title = _text(sec.get('title') or sec.get('world_title') or '暗线')
            if unlock_ch is not None and int(chapter_index) >= unlock_ch:
                if truth := _text(sec.get('truth'), 220):
                    visible_lines.append(f'- 【{title}·本章可揭晓】{truth}')
            else:
                signs = _text(sec.get('visible_signs'), 180)
                knowers = _text(sec.get('initial_knowers'), 100)
                if signs:
                    visible_lines.append(
                        f'- 【{title}·当前仅见表象，底牌未揭】可见征兆：{signs}'
                        + (f'（初始知情方：{knowers}）' if knowers else '')
                    )
        if visible_lines:
            lines.append('### 当前章节可见表象（未到揭晓章的底层真相已隔离）')
            lines.extend(visible_lines)

    return '\n'.join(lines) if len(lines) > 1 else ''


def render_scoped_characters_for_stage(
    character_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    *,
    chapter_index: int = 1,
    focus_ids: list[str] | tuple[str, ...] | set[str] = (),
    focus_text: str = '',
    include_relations: bool = True,
    max_chars: int = 12,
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
        live_cards.append(c)
    cards = live_cards or cards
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
        # Preserve growth direction & milestones when present
        arc_bits = [x for x in (
            f"起点:{_text(c.get('arc_start'), 80)}" if _text(c.get('arc_start')) else '',
            f"方向:{_text(c.get('arc_direction'), 120)}" if _text(c.get('arc_direction')) else '',
            f"阶段节点:{_text(c.get('arc_milestones'), 200)}" if _text(c.get('arc_milestones')) else '',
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
    if isinstance(arcs := payload.get('active_character_arcs'), list) and arcs:
        arc_lines = [f'- {_text(a, 180)}' for a in arcs[:8] if _text(a, 180)]
        if arc_lines:
            sections.append('### 人物已推进到的状态\n' + '\n'.join(arc_lines))
    if isinstance(vsum := payload.get('volume_summaries'), list) and vsum:
        vs_lines = [f'- {_text(v, 220)}' for v in vsum[-3:] if _text(v, 220)]
        if vs_lines:
            sections.append('### 前卷已成立格局\n' + '\n'.join(vs_lines))

    # 4. Window-partitioned volume subplots: active in window / future-fenced / already closed!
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
        for s in raw_subs[:12]:
            if isinstance(s, dict):
                ttl = _text(s.get('title') or s.get('name') or s.get('id'), 80)
                if not ttl:
                    continue
                status_txt = _text(s.get('status') or s.get('arc_status'), 60)
                status_low = status_txt.lower()
                closed_ch = _parse_chapter_num(s.get('closed_at_chapter'))
                has_cont = any(tok in status_low for tok in ('跨卷', '延续', '未完', 'ongoing', 'continuing'))
                is_closed = (
                    (closed_ch is not None and (win_start is None or closed_ch < win_start))
                    or (any(tok in status_low for tok in ('已收束', '收束', '已完结', '完结', '已闭合', 'closed', 'completed', 'done')) and not has_cont)
                )
                if is_closed:
                    res = _text(s.get('actual_outcome') or s.get('closure_static_changes') or s.get('volume_outcome'), 140)
                    ctag = f'（第{closed_ch}章已收束）' if closed_ch else (f'（{status_txt}）' if status_txt else '（已收束）')
                    closed_sub_lines.append(f'- 「{ttl}」{ctag}' + (f'：{res}' if res else ''))
                    continue
                lo_ch, hi_ch = _parse_chapter_span_bounds(s.get('chapter_span') or s.get('start_chapters'))
                if win_end is not None and lo_ch is not None and lo_ch > win_end + 2:
                    span_lbl = _text(s.get('chapter_span') or s.get('start_chapters'), 40)
                    future_sub_lines.append(f'- 「{ttl}」（预定 {span_lbl}，本批暂未到窗口，勿提前抢演）')
                    continue
                bits = [x for x in (
                    f"区间:{_text(s.get('chapter_span') or s.get('start_chapters'), 60)}" if _text(s.get('chapter_span') or s.get('start_chapters')) else '',
                    f"支线分类:{_text(s.get('subplot_category'), 30)}" if _text(s.get('subplot_category')) else '',
                    f"来源类型:{_text(s.get('origin_type'), 30)}" if _text(s.get('origin_type')) else '',
                    f"来源与人物:{_text(s.get('source_and_cast') or s.get('trigger_and_person'), 140)}" if _text(s.get('source_and_cast') or s.get('trigger_and_person')) else '',
                    f"推进经过:{_text(s.get('concrete_steps') or s.get('turning_points'), 220)}" if _text(s.get('concrete_steps') or s.get('turning_points')) else '',
                    f"收口静态改变(主角获得/关系/回主线):{_text(s.get('closure_static_changes') or s.get('protagonist_gain') or s.get('volume_outcome'), 240)}"
                    if _text(s.get('closure_static_changes') or s.get('protagonist_gain') or s.get('volume_outcome')) else '',
                ) if x]
                active_sub_lines.append(f'- 【支线·{ttl}】' + ('｜'.join(bits) if bits else _text(s, 220)))
            elif txt := _text(s, 200):
                active_sub_lines.append(f'- {txt}')
        if active_sub_lines:
            sections.append('### 当前窗口活跃支线与约定收口静态改变\n' + '\n'.join(active_sub_lines))
        if future_sub_lines:
            sections.append('### 后续窗口支线（未到区间，本批勿提前抢演消耗）\n' + '\n'.join(future_sub_lines))
        if closed_sub_lines:
            sections.append('### 已收束支线（仅作前情背景结果，严禁重演）\n' + '\n'.join(closed_sub_lines))

    if not sections:
        return ''
    hdr = f'## 前文已成立的静态事实与活跃支线（截至第{chapter_index}章前）' if chapter_index else '## 前文已成立的静态事实与活跃支线'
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
            f"所属段:{_text(row.get('stage_title') or row.get('stage_id'), 60)}" if _text(row.get('stage_title') or row.get('stage_id')) else '',
            f"本章实事:{_text(row.get('plot_mission') or row.get('mission'), 260)}" if _text(row.get('plot_mission') or row.get('mission')) else '',
            f"涉及支线动作:{_text(row.get('subplot_step') or row.get('threads') or row.get('sub_arc_ids'), 200)}" if _text(row.get('subplot_step') or row.get('threads') or row.get('sub_arc_ids')) else '',
            f"开章静态:{_text(row.get('entry_state'), 160)}" if _text(row.get('entry_state')) else '',
            f"章末静态改变:{_text(row.get('exit_shift'), 180)}" if _text(row.get('exit_shift')) else '',
            f"涉及人物:{_text(row.get('present_cast_ids') or row.get('cast_ids'), 120)}" if _text(row.get('present_cast_ids') or row.get('cast_ids')) else '',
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
    title = _text(detail.get('title'), 80) or f'第{chapter_index}章'
    lines: list[str] = [f'## 本章已确认《章纲》（第{chapter_index}章《{title}》｜细纲直接把这里的人物、地点、做法与静态改变依次展开，准备写进正文）']
    if entry := _text(detail.get('entry_state') or detail.get('entry_context') or detail.get('chapter_causal_spine'), 360):
        lines.append(f'- 开章静态起点：{entry}')
    if task := _text(detail.get('protagonist_active_task') or detail.get('protagonist_drive'), 280):
        lines.append(f'- 主角本章要办的正事：{task}')
    if solo := _text(detail.get('protagonist_solo_space'), 260):
        lines.append(f'- 主角独自做的事：{solo}')
    if obs := _text(detail.get('obstacle_and_info_gap'), 320):
        lines.append(f'- 眼前阻力与各方知情差：{obs}')

    # Prefer structured `event_chain` if present (supports both new concrete `{who_and_where, action, static_change}` and legacy keys)
    ev_chain = detail.get('event_chain')
    if isinstance(ev_chain, list) and ev_chain:
        lines.append('- 本章依次发生的实事与静态改变（全部落进细纲，不漏事、不抢演下章）：')
        for idx, ev in enumerate(ev_chain[:6], 1):
            if isinstance(ev, dict):
                if ev.get('who_and_where') or ev.get('action') or ev.get('static_change'):
                    bits = [x for x in (
                        f"人物与地点：{_text(ev.get('who_and_where'), 160)}" if _text(ev.get('who_and_where')) else '',
                        f"具体做法与应对：{_text(ev.get('action'), 280)}" if _text(ev.get('action')) else '',
                        f"发生后的静态改变：{_text(ev.get('static_change'), 240)}" if _text(ev.get('static_change')) else '',
                    ) if x]
                    lines.append(f'  {idx}. ' + ' → '.join(bits))
                else:
                    ename = _text(ev.get('event') or ev.get('title'), 80) or f'事件{idx}'
                    bits = [x for x in (
                        f"起因:{_text(ev.get('trigger'), 160)}" if _text(ev.get('trigger')) else '',
                        f"做法与阻力:{_text(ev.get('action_and_obstacle'), 220)}" if _text(ev.get('action_and_obstacle')) else '',
                        f"转折:{_text(ev.get('turn'), 180)}" if _text(ev.get('turn')) else '',
                        f"静态结果:{_text(ev.get('outcome'), 180)}" if _text(ev.get('outcome')) else '',
                    ) if x]
                    lines.append(f"  {idx}. 【{ename}】{'；'.join(bits) if bits else _text(ev, 280)}")
            elif txt := _text(ev, 280):
                lines.append(f'  {idx}. {txt}')
    elif prog := _text(detail.get('event_progression'), 1800):
        lines.append(f'- 本章依次经过：{prog}')

    if sp := detail.get('subplot_progress'):
        lines.append(f'- 本章支线推进与静态改变：{_text(sp, 360)}')

    for k, lbl, cap in (
        ('locations', '具体地点', 180),
        ('story_time_and_span', '书内时间跨度', 120),
        ('character_dynamics', '人物互动与认知变动', 320),
        ('tension_level', '节奏档位', 80),
        ('stage_engine', '章节引擎', 80),
        ('offscreen_clock_tick', '主角不在场时别处发生的事', 260),
        ('chapter_gain_or_shift', '章末最终静态改变（人物位置/物件/状态/关系/知情）', 360),
        ('chapter_hook', '章末留给下章的具体未了之事', 280),
    ):
        if val := _text(detail.get(k), cap):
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
    elif target_words:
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
        else:
            lines.append('- 体量节奏要求：中长篇分阶格局，开篇卖点与成长阶梯须支撑全书体量，避免前两卷一次性透支全书上限。')
        return '\n'.join(lines)

    if st == '1b':
        if scale_bits:
            lines.append('- 全书体量与折算规模：' + '｜'.join(scale_bits))
        lines.append(f'- 单章容量口径：{ch_label}')
        lines.append('- 落纲对齐：`volume_roadmap` 的卷数与每卷章节跨度须贴合上述全书规模，各卷体量与格局跃迁均衡递进。')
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
        lines.append('- 卷级节奏要求：整卷拆成 3–5 个大推进阶段（通常每阶段约 8–15 章），每阶段推进一个完整格局位移，不把一卷压缩成几章快闪，也不注水空转。')
        return '\n'.join(lines)

    if st == '3u':
        sc = int(start_chapter or 1)
        ec = int(end_chapter or (sc + 4))
        unit_n = max(1, ec - sc + 1)
        est_unit_words = unit_n * avg_words
        lines.append(f'- 本单元体量：第 {sc}–{ec} 章（共 {unit_n} 章｜单章 {ch_label}｜单元总容量约 {est_unit_words:,} 字）')
        lines.append(f'- 单元事件密度：这 {unit_n} 章专心做透 1 个完整核心事件局 + 1–2 条有明确收口与主角收获的附着支线，不堆砌多个互不相连的副本。')
        return '\n'.join(lines)

    if st in ('3b', '3c'):
        sc = int(start_chapter or 1)
        ec = int(end_chapter or (sc + 4))
        lines.append(f'- 本批逐章篇幅：第 {sc}–{ec} 章｜单章容量 {ch_label}')
        lines.append('- 颗粒度标尺：轻章/过渡章聚焦 1 件实事与 1 处状态变化；冲突重头章装 1 场完整蓄势与兑现，不把多章大事硬塞进单章，也不把半章能演完的对话拉长水字数。')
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
    """Render concise, modular, genre-adapted structural engineering methods ONLY for planning steps (1A–3C).

    Strictly excluded from Step 5 prose. Conditionally enables Golden Three Chapters ONLY on Vol 1 Ch 1-3.
    """
    st = str(stage or '').strip().lower()
    if st not in ('1a', '1b', '2c', '3a', '3u', '3b', '3c'):
        return ''
    track = _resolve_bagu_genre_track(payload)
    intent = resolve_author_intent(payload)
    no_gf = bool(intent.get('no_golden_finger'))
    vidx = int(volume_index or 1)
    sch = int(start_chapter or 1)
    is_opening_golden3 = (vidx == 1 and sch <= 3)

    if st in ('1a', '1b'):
        lines = ['## 本步结构设计方法（长线期待、错峰成长与活人锚点）']
        if track == 'romance_emotion':
            lines.extend([
                '- 情感长线三钩：① 双方未说破的旧事、秘密或现实阻碍（不一次性摊牌）；② 亲友/圈层/身份落差构成的持续外部牵制；③ 清晰的双向奔赴阶段目标（破冰→试探→互托后背→共破困局）。',
                '- 三条错峰进度条：「情感信任与亲密度」「现实处境与事业底气」「秘密揭开与立场对齐」错峰推进，单条暂缓时用另两条给实质甜度或反转，避免原地纯误会打转。',
                '- 活人情感锚点：先铺垫日常烟火与微小具体的双向维护，再让关键抉择中的护短与托底显得可信动人。',
            ])
        elif track == 'mystery_case':
            lines.extend([
                '- 悬疑长线三钩：① 贯穿全书的核心底层谜团与异常载体（单案落幕不等于底层悬念清零）；② 个案背后牵连的更大利益网/操盘手；③ 主角逼近真相的阶段性权限、筹码或生存倒计时。',
                '- 三条错峰进度条：「证物与真相拼图」「调查权限与人脉筹码」「自身处境安全度与幕后反扑升级」错峰推进，避免纯盘线索缺乏现实利害。',
                '- 活人情感锚点：保留主角在追凶中的真实牵挂、旧债或搭档信任演进，避免只剩冰冷工具人推演。',
            ])
        elif track == 'slice_build':
            lines.extend([
                '- 经营/日常长线三钩：① 核心手艺/改良路线/产业门槛的逐阶解锁（留成长空间）；② 从小处立身到行业/地方格局的竞争与人情网；③ 明确可感的生活与事业阶段目标（还债、立招牌、拿许可、带活生计）。',
                '- 三条错峰进度条：「手艺/产线能力」「账面资金与稀缺物资」「口碑名声与行业话语权」错峰推进，每一步进步都落成肉眼可见的现实待遇变化。',
                '- 活人情感反哺线：先写家人/邻里/伙伴低谷时的实打实帮衬，再写日子做起来后的分红、撑腰与身份翻转反哺。',
            ])
        else:
            gf_phrase = '主角核心破局本领的成长瓶颈、进阶路线与高阶门槛' if no_gf else '金手指/核心依仗的隐藏来历、后续演化与稀有资源门槛（不要开篇一次讲透）'
            lines.extend([
                f'- 暗线三钩（长线不清零）：① {gf_phrase}；② 势力网络层层嵌套（破一层对手自然牵出背后更大势力）；③ 早期亮明清晰可感知的上升通道与身份目标（名额、段位、席位或话语权）。',
                '- 三条错峰进度条：「实力/境界」「金钱/资源/筹码」「社会身份与待遇话语权」错峰推进——不堆在同一卷结算，某条卡住时用另两条给回报；升级爽感必须落到现实待遇与旁人态度变化，而非只报等级数字。',
                '- 活人情感反哺线：先铺垫身边亲近之人的真实付出、隐瞒坏事或扛事恩情，后续再完成「被庇护者 → 扛事主事者」的身份翻转与反哺，避免主角冷血脸谱化或空洞圣母。',
            ])
        lines.append('- 主线目标守恒：主角核心目标可随格局逐级升华，但不可中途随意改道或抛弃初始主诉求。')
        return '\n'.join(lines)

    if st == '2c':
        lines = ['## 关键人物关系升级设计方法（仅限少数 L1/L2 核心人物，绝不套给路人）']
        if track == 'romance_emotion':
            lines.append('- 情感/关系多阶升级阶梯：在核心感情对象或关键亲友的 `asymmetric_relations` 中，可用 `attitude_evolution_stages` 写出由具体事件推动的态度推进阶梯（如：戒备疏离 → 意外留意 → 克制在意 → 暗中护短 → 坦诚托底），每阶绑定看得见的行为边界变化。')
        elif track == 'mystery_case':
            lines.append('- 信任与博弈多阶演进：在核心搭档、线人或关键对手的 `asymmetric_relations` 中，可用 `attitude_evolution_stages` 写清从戒备隐瞒、利益交换到有限互信或反目摊牌的现实触发阶梯。')
        else:
            lines.append('- 人际待遇多阶升级阶梯：仅对师父、上司、关键大人物或核心劲敌等少数 L1/L2 角色，在 `asymmetric_relations` 的 `attitude_evolution_stages` 中写清由主角实绩推动的态度跃迁（如：无视/轻慢 → 留意 → 开始正视 → 欣赏 → 栽培/拉拢 → 倚重/忌惮 → 视为接班人或头号劲敌），每阶对应现实待遇或权限变化；普通熟人与过场路人不写阶梯。')
        return '\n'.join(lines)

    if st == '3a':
        lines = ['## 本卷结构设计方法（大高潮倒推、跨单元因果咬合与借骨不抄皮）']
        lines.extend([
            '- 大高潮倒推本卷：先钉死本卷收尾要打出的决定性战果/局势翻盘（`turn` 与 `ending_shift`），再往前倒推前面各阶段主角必须先拿到什么筹码、技艺、线索或人脉、先啃下哪层阻力，避免卷纲梦游散架。',
            '- 跨单元因果咬合：上一阶段的收获（资源、情报、名声、新身份或暴露的破绽）必须直接成为下一阶段的入场门票或招来更高层阻力的导火索；绝不凭空空降无关敌人，也不设计后文用不上的闲置奖励。',
            '- 三条进度条错峰落地：本卷把实力/核心进度、资金资源/筹码、社会身份/人情待遇三条线错峰排进各阶段，确保实力暂缓期仍有看得见的现实回报；严禁照搬「退婚/抽嘴巴/三日之约」等陈旧表层壳子，只借蓄势与咬合骨架。',
        ])
        if track == 'mystery_case':
            lines.append('- 菲希特曲线加压节奏：跳过冗长静态日常，让核心危机/异常直逼眼前并随每次调查步步收紧压力，直至破局同时牵出更深暗线。')
        return '\n'.join(lines)

    if st == '3u':
        lines = ['## 本单元做局结构方法（借骨造局，按本书人设与现实条件落地）']
        if is_opening_golden3:
            leverage = '主角可望的破局本领与筹码' if no_gf else '充满希望的外挂/核心依仗（含边界）'
            lines.extend([
                '- 【首单元开篇铁律（仅第1卷第1–3章生效）】人物弧光即刻启动：开篇第一场就让主角处在一个改变正在发生的瞬间（环境突变 / 身份落差 / 能力异变择一），随后带着这个新变量去行动并冲击周围人的旧认知，靠前后对比打出第一口吸引力。',
                f'- 【黄金三章骨架】围绕「令人不安的眼下处境 + 急待提升的地位/破局需求 + {leverage} + 能被展望的未来」排布：第1章处境、具体危机与破局依仗齐聚并留钩；第2章直接破掉首道危机，用 1–2 名关键在场者的真实反应与即刻转化的实得收获兑现回报；第3章坐实成长变化、延伸依仗新边界，同时收束首事并引出新地点/新对手。',
                '- 【开篇做减法】前3章寸土寸金，严禁堆砌多余世界观名词、无关背景和过场杂鱼，确保读者看完前两章一眼看懂本书核心看点。',
            ])
        if track == 'romance_emotion':
            lines.extend([
                '- 情感单元推拉力学：用具体现实处境或共同难关把双方锁进同一情绪场，按「表层克制与误判 → 实事破防初露在意 → 外部障碍/身份压迫加码 → 关键时刻越界护短或摊牌 → 关系迈上新台阶并带出更深现实考验」推进，杜绝强行降智误会。',
                '- 克制角色情感渐进释放：压抑/克制型角色的情绪变化须随具体互动事件层层抬升流露，既不长期死水直线也不无铺垫突然失控，始终严守人物卡原设与 ooc_redline，绝不覆写人格根基。',
                '- 因果咬合自查：本单元双方每一次试探、让步或共同解围留下的信物、把柄与人情债，须直接撬动下一单元的情感或现实推进。',
            ])
        elif track == 'mystery_case':
            lines.extend([
                '- 探案单元做局力学（菲希特曲线直入麻烦、步步收紧）：按「异常表象与紧迫限制（时限/威胁/信息孤岛） → 初查撞见矛盾物证 → 假象误导或幕后反制加压 → 抓住关键信息差与破绽反咬破局 → 解决表层麻烦却扯出背后更深暗线」推进。',
                '- 因果咬合自查：本单元拿到的每条核心证物与口供，须在单元内或紧接下一单元直接发挥破局作用。',
            ])
        elif track == 'slice_build':
            lines.extend([
                '- 经营/日常单元做局力学：按「眼下生计/技术/口碑死结 → 低调摸索试出关键窍门 → 同行刁难或现实成本卡压 → 拿出过硬成品/方案一举立住口碑与现实待遇 → 顺势引出更大单子、新门路或更高层级竞争」推进。',
                '- 因果咬合自查：本单元赚到的资金、名声、人脉或改进手艺，须立刻投入下一阶段扩局或回馈身边亲近之人。',
            ])
        else:
            lines.extend([
                '- 单元明线四拍（压 → 忍 → 杀/破局 → 越阶升级）：先用具体利益或人情伤害把压迫与怒气铺足；主角隐忍不是懦弱，要造出「暗中变强/手里藏牌 vs 对手蒙在鼓里」的实力与情绪反差；时机到位完成首轮反击并从对手身上拿走成长养料；破掉小阻力后不急着清零收尾，顺势牵出背后更高层级的对手或势力，升级格局闭合本单元。',
                '- 重头桥段乾卦六拍蓄势：核心大戏按「潜藏观察 → 初露端倪被注意但不摊牌 → 持续加压反复拉高期待 → 临界动用底牌跃升 → 彻底兑现并带出下轮隐患」铺开；核心爽点依赖信息差（对手不可过早摸透主角底牌）。',
                '- 因果咬合自查：本单元获得的一切战利品、秘技、资金或人脉，须在接下来几章内实际派上用场，不用上的奖励干脆不写。',
            ])
        return '\n'.join(lines)

    if st in ('3b', '3c'):
        lines = ['## 本批逐章节奏与蓄势方法（按章型轻重灵活套用，严禁僵化流水线）']
        if is_opening_golden3:
            lines.append('- 【第 1–3 章黄金三章逐章对位】第1章让具体危机直逼主角并在破局依仗将动未动处落钩；第2章直破首道危机，用 1–2 名在场关键人的真实反应坐实变化，并立刻把收获转化为现实提升；第3章亮出提升后的实际变化与新限制，章末带出新地点或更高一层新对手。')
        if track == 'romance_emotion':
            lines.extend([
                '- 情绪蓄势与留钩：拉扯高潮前先给足克制、试探与具体障碍再释放心动或护短，克制型角色的情绪随互动事件渐进升温并严守原有人设底线，不突兀转折；章末钩落在关系边界刚被触动或外部新变数处；日常烟火章自然松弛，不硬插狗血吵架。',
            ])
        elif track == 'mystery_case':
            lines.extend([
                '- 线索节奏与信息差：重头查案章先经一次合情受阻或误导再借关键破绽反转，揭开表层真相时顺带抛出更深疑点作为章末钩；铺垫调查章重节奏紧凑，删掉零信息盘问。',
            ])
        elif track == 'slice_build':
            lines.extend([
                '- 兑现节奏与待遇变化：卡点与成本先交代清楚，再以成品过硬、真金白银入账或旁人态度翻盘兑现满足感，章末引出下桩新单或新难关；缓冲日常章自然过日子，不硬造无理极品闹事。',
            ])
        else:
            lines.extend([
                '- 推迟满足与信息差：危机或嘲讽出现后绝不在半章内草草反杀完事——先铺足压迫氛围、可设时限倒计时蓄满读者情绪，再借主角与对手的信息差完成利落反击；眼前麻烦一解，顺势抛出更高一层危机或势力盯上，让故事滚起来。',
                '- 重轻章区分用拍：重头冲突/大考/比试章可用「潜藏→初露端倪→加压→亮底牌→兑现带新钩」铺满张力；日常过渡与休整缓冲章自然呼吸，绝不强行硬塞打脸桥段；每章所得收获尽量在后续 1–3 章内实际用上。',
            ])
        return '\n'.join(lines)

    return ''


_CLOSED_SUB_ARC_MARKERS = ('已收束', '收束', '已完结', '完结', '已闭合', '闭合', 'closed', 'completed', 'done')
_CONTINUING_SUB_ARC_MARKERS = ('跨卷', '延续', '未完', '待续', '转卷', '下卷', '续接', 'ongoing', 'continuing', 'open')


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
            outcome = _text(arc.get('volume_outcome') or arc.get('closure_static_changes') or arc.get('resolution'), 240)
            blob = f'{status} {outcome}'.lower()
            has_cont = any(tok in blob for tok in _CONTINUING_SUB_ARC_MARKERS)
            is_closed = (status in _CLOSED_SUB_ARC_MARKERS or any(tok in status for tok in _CLOSED_SUB_ARC_MARKERS)) and not has_cont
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
                    'status': _text(arc.get('status') or arc.get('arc_status'), 60) or '跨卷延续',
                    'source_and_cast': _text(arc.get('source_and_cast') or arc.get('trigger_and_person'), 180),
                    'last_progress': _text(arc.get('concrete_steps') or arc.get('turning_points') or arc.get('progression'), 220),
                    'carry_over_state': outcome,
                }
    return list(by_key.values())[:8]


def render_continuing_volume_sub_arcs(continuing: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None) -> str:
    """Render unclosed prior-volume subplots cleanly for Step 3A so cross-volume threads are never dropped."""
    rows = [r for r in (continuing or ()) if isinstance(r, dict) and (_text(r.get('title')) or _text(r.get('id')))]
    if not rows:
        return ''
    lines = ['## 前卷未完续接支线（上卷未收口，本卷须承接推进或收束，绝不凭空遗忘）']
    for r in rows[:8]:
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


