"""Unit Duel Arc Engine (Antagonist Move Simulator + Duel Blueprint) & Step 4.5 Pre-Draft Reader Gate.

Solves long-form plot flatness structurally BEFORE drafting prose:
  1. **Antagonist Move Simulator** (once per 3-10 chapter Unit Arc):
     Steps strictly into the arc's core opponent's shoes (bounded by their own knowledge,
     `life_background`, `character_depth`, obsession, and resources) to generate non-idiotic,
     multi-step schemes, fallback trump cards, and authentic defeat/resignation reactions
     ("Doctor Mo" depth across ALL novel genres).
  2. **Unit Duel Arc Blueprint (`story_arcs` SQLite table)**:
     Sits cleanly between Volume Outline (Step 3) and Chapter Card (Step 4). Turns a 40-chapter
     volume from a flat errand diary into a sequence of gripping 3-10 chapter dramatic arcs with
     distinct opponents, escalating personality-bound payoff tiers, active protagonist growth
     events, and golden-finger / core-edge evolution.
  3. **Step 4.5 Pre-Draft Reader & Chief-Editor Blind-Test Gate**:
     Stress-tests each chapter blueprint (~450 chars) BEFORE writing 2,500 words of prose across
     5 universal multi-genre dimensions: protagonist shine, personality-bound payoff fit, cast
     depth, hook & golden-finger/leverage spark, and real growth substance. Automatically bounces
     weak blueprints back to Step 4B for 1 surgical plot upgrade before drafting begins.
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any
from nw.fact_ledger import chapter_cursor_excerpt

from nw.context.stage_briefings import (
    _render_book_outline_prose,
    _render_character_card,
    _render_world_card,
)
from nw.store import Store, now

STORY_ARCS_SCHEMA = '''
CREATE TABLE IF NOT EXISTS story_arcs (
 branch_id TEXT NOT NULL DEFAULT 'main',
 arc_id TEXT NOT NULL,
 volume_index INTEGER NOT NULL DEFAULT 1,
 arc_index INTEGER NOT NULL DEFAULT 1,
 title TEXT NOT NULL,
 chapter_start INTEGER NOT NULL DEFAULT 1,
 chapter_end INTEGER NOT NULL DEFAULT 5,
 antagonist_id TEXT NOT NULL DEFAULT '',
 antagonist_name TEXT NOT NULL DEFAULT '',
 antagonist_plan_json TEXT NOT NULL DEFAULT '{}',
 duel_blueprint_json TEXT NOT NULL DEFAULT '{}',
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completed')),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 PRIMARY KEY(branch_id, arc_id)
);
'''


def ensure_arc_tables(conn: sqlite3.Connection) -> None:
    conn.execute(STORY_ARCS_SCHEMA)


def _clip(val: Any, limit: int = 240) -> str:
    txt = str(val or '').strip()
    return txt[:limit]


# ── Storage CRUD ────────────────────────────────────────────────────────────

def save_story_arc(
    store: Store,
    *,
    branch_id: str,
    arc_id: str,
    volume_index: int,
    arc_index: int,
    title: str,
    chapter_start: int,
    chapter_end: int,
    antagonist_id: str = '',
    antagonist_name: str = '',
    antagonist_plan: dict[str, Any] | None = None,
    duel_blueprint: dict[str, Any] | None = None,
    status: str = 'active',
) -> dict[str, Any]:
    ensure_arc_tables(store.connection)
    ts = now()
    with store.connection:
        store.connection.execute(
            '''INSERT INTO story_arcs
               (branch_id, arc_id, volume_index, arc_index, title, chapter_start, chapter_end,
                antagonist_id, antagonist_name, antagonist_plan_json, duel_blueprint_json,
                status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(branch_id, arc_id) DO UPDATE SET
                title=excluded.title,
                chapter_start=excluded.chapter_start,
                chapter_end=excluded.chapter_end,
                antagonist_id=excluded.antagonist_id,
                antagonist_name=excluded.antagonist_name,
                antagonist_plan_json=excluded.antagonist_plan_json,
                duel_blueprint_json=excluded.duel_blueprint_json,
                status=excluded.status,
                updated_at=excluded.updated_at''',
            (
                branch_id,
                arc_id,
                int(volume_index),
                int(arc_index),
                _clip(title, 100) or f'第{arc_index}单元博弈弧',
                int(chapter_start),
                max(int(chapter_start), int(chapter_end)),
                _clip(antagonist_id, 60),
                _clip(antagonist_name, 60),
                json.dumps(antagonist_plan or {}, ensure_ascii=False),
                json.dumps(duel_blueprint or {}, ensure_ascii=False),
                status if status in ('active', 'completed') else 'active',
                ts,
                ts,
            ),
        )
    return get_story_arc(store, branch_id=branch_id, arc_id=arc_id) or {}


def _row_to_arc(row: sqlite3.Row) -> dict[str, Any]:
    try:
        ant_plan = json.loads(row['antagonist_plan_json'] or '{}')
    except ValueError:
        ant_plan = {}
    try:
        bp = json.loads(row['duel_blueprint_json'] or '{}')
    except ValueError:
        bp = {}
    return {
        'branch_id': row['branch_id'],
        'arc_id': row['arc_id'],
        'volume_index': int(row['volume_index']),
        'arc_index': int(row['arc_index']),
        'title': row['title'],
        'chapter_start': int(row['chapter_start']),
        'chapter_end': int(row['chapter_end']),
        'antagonist_id': row['antagonist_id'],
        'antagonist_name': row['antagonist_name'],
        'antagonist_plan': ant_plan if isinstance(ant_plan, dict) else {},
        'duel_blueprint': bp if isinstance(bp, dict) else {},
        'status': row['status'],
    }


def get_story_arc(store: Store, *, branch_id: str = 'main', arc_id: str) -> dict[str, Any] | None:
    ensure_arc_tables(store.connection)
    row = store.connection.execute(
        'SELECT * FROM story_arcs WHERE branch_id=? AND arc_id=?',
        (branch_id, arc_id),
    ).fetchone()
    return _row_to_arc(row) if row else None


def list_story_arcs(store: Store, *, branch_id: str = 'main', volume_index: int | None = None) -> list[dict[str, Any]]:
    ensure_arc_tables(store.connection)
    if volume_index is not None:
        rows = store.connection.execute(
            'SELECT * FROM story_arcs WHERE branch_id=? AND volume_index=? ORDER BY arc_index ASC',
            (branch_id, int(volume_index)),
        ).fetchall()
    else:
        rows = store.connection.execute(
            'SELECT * FROM story_arcs WHERE branch_id=? ORDER BY volume_index ASC, arc_index ASC',
            (branch_id,),
        ).fetchall()
    return [_row_to_arc(r) for r in rows]


def find_arc_for_chapter(store: Store, *, branch_id: str = 'main', chapter_index: int) -> dict[str, Any] | None:
    ensure_arc_tables(store.connection)
    row = store.connection.execute(
        '''SELECT * FROM story_arcs
           WHERE branch_id=? AND chapter_start<=? AND chapter_end>=?
           ORDER BY volume_index DESC, arc_index DESC LIMIT 1''',
        (branch_id, int(chapter_index), int(chapter_index)),
    ).fetchone()
    return _row_to_arc(row) if row else None


def mark_earlier_arcs_completed(store: Store, *, branch_id: str = 'main', before_chapter: int) -> None:
    ensure_arc_tables(store.connection)
    with store.connection:
        store.connection.execute(
            '''UPDATE story_arcs SET status='completed', updated_at=?
               WHERE branch_id=? AND status='active' AND chapter_end<?''',
            (now(), branch_id, int(before_chapter)),
        )


# ── Matching Current Volume Arc & Core Opponent ─────────────────────────────

def select_volume_arc_seed(
    volume_body: dict[str, Any] | None,
    chapter_index: int,
) -> tuple[int, int, int, dict[str, Any] | None]:
    """Locate the matching `volume_arcs` item for `chapter_index`.

    Returns `(arc_index, chapter_start, chapter_end, seed_dict_or_None)`.
    """
    vb = volume_body if isinstance(volume_body, dict) else {}
    v_arcs = vb.get('volume_arcs') if isinstance(vb.get('volume_arcs'), list) else []
    for idx, row in enumerate(v_arcs, 1):
        if not isinstance(row, dict):
            continue
        cs = row.get('chapter_start')
        ce = row.get('chapter_end')
        if not (isinstance(cs, int) and cs >= 1):
            nums = [int(m) for m in re.findall(r'\d+', str(row.get('chapter_range') or ''))]
            if len(nums) >= 2:
                cs, ce = nums[0], max(nums[0], nums[1])
            elif len(nums) == 1:
                cs, ce = nums[0], nums[0] + 4
            else:
                cs, ce = (idx - 1) * 6 + 1, idx * 6
        elif not (isinstance(ce, int) and ce >= cs):
            ce = cs + 4
        if cs <= chapter_index <= ce:
            return idx, cs, ce, row
    # Fallback: default 5-chapter window starting at chapter_index
    arc_idx = max(1, (chapter_index - 1) // 5 + 1)
    return arc_idx, chapter_index, chapter_index + 4, (v_arcs[0] if (v_arcs and chapter_index == 1 and isinstance(v_arcs[0], dict)) else None)


def pick_arc_antagonist(
    arc_seed: dict[str, Any] | None,
    chars: list[dict[str, Any]],
    volume_body: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Pick the primary opponent character card for the current Unit Duel Arc."""
    if not chars:
        return None
    ant_markers = ('对手', '反派', '阻力', '执事', '管事', '宿敌', '敌人', '情敌', '竞争', '幕后', '爪牙', '长老')
    protag_ids: set[str] = set()
    for c in chars:
        cid = str(c.get('card_id') or c.get('id') or '').strip()
        body = c.get('body') if isinstance(c.get('body'), dict) else c
        tier = str(body.get('character_tier') or '').strip().lower()
        role_sf = f"{body.get('role', '')} {body.get('story_function', '')}"
        has_gf = bool(str(body.get('golden_finger') or '').strip()) and not str(body.get('golden_finger') or '').strip().startswith(('无', '没有', '暂无'))
        if tier == 'protagonist' or cid == 'char_1' or '主角' in role_sf or has_gf:
            protag_ids.add(cid)
    # Fallback: if no card explicitly declared protagonist tier, exclude chars[0] unless clearly marked as antagonist.
    if not protag_ids and len(chars) > 1:
        c0 = chars[0]
        b0 = c0.get('body') if isinstance(c0.get('body'), dict) else c0
        r0 = f"{b0.get('role', '')} {b0.get('story_function', '')}"
        if not any(k in r0 for k in ('反派', '对手', '宿敌', '爪牙')):
            protag_ids.add(str(c0.get('card_id') or c0.get('id') or '').strip())
    non_protag = [c for c in chars if str(c.get('card_id') or c.get('id') or '').strip() not in protag_ids]
    if not non_protag:
        return None
    hint_blob = ' '.join(
        str(x or '')
        for x in (
            (arc_seed or {}).get('key_opponent'),
            (arc_seed or {}).get('opponent_depth_and_moves'),
            (arc_seed or {}).get('title'),
            (volume_body or {}).get('volume_antagonist'),
        )
    )
    for c in non_protag:
        body = c.get('body') if isinstance(c.get('body'), dict) else c
        nm = str(body.get('name') or '').strip()
        cid = str(c.get('card_id') or c.get('id') or '').strip()
        if (nm and nm in hint_blob) or (cid and cid in hint_blob):
            return c
    # Fallback to first antagonist/rival-sounding character
    for c in non_protag:
        body = c.get('body') if isinstance(c.get('body'), dict) else c
        role_txt = f"{body.get('role', '')} {body.get('story_function', '')}"
        if any(k in role_txt for k in ant_markers):
            return c
    return non_protag[0]


# ── Prompt 1: Independent Antagonist Move Simulator ("Doctor Mo Engine") ───

ANTAGONIST_SIM_PROMPT = (
    '你是小说反派与对手博弈推演师，正在为当前单元博弈弧执行【对手独立落子推演】。\n'
    '请短暂完全站进这位核心对手自己的鞋子与有限认知里（只使用他自己此刻掌握的情报、真实身份地位、私欲执念、人脉与手段，避开偷看主角未暴露的底牌）：\n'
    '1. 他不是等主角来打脸的蠢木桩——他是一个有自己活法、体面、算盘与真本事的狠人/活人（如《凡人》里的墨大夫，或各类题材里令人难忘的强大对手/情感博弈对手）。\n'
    '2. 结合当前利益冲突与他的独特人性（`life_background` + `character_depth`），推演他在本单元里环环相扣的真实棋路：\n'
    '   - `private_agenda`：他在这局里真正图什么、最怕失去什么、为什么不轻易让步？\n'
    '   - `opening_move`：他的第一步体面/阴狠落子是什么（施压、给甜头设套、借规矩卡人或暗中布局）？\n'
    '   - `escalation_trap`：一旦发现对方没按剧本就范或嗅到破绽，他的第二步加码狠招/后手是什么？\n'
    '   - `trump_card`：被逼到退无可退时，他压箱底、赌上身家体面的最后一张杀招/保底手段是什么？\n'
    '   - `defeat_or_shift_reaction`：当他拼尽全力却还是算漏了主角最致命的一步（或被主角真正实力/手腕压住）时，以他的人性与体面会作出什么令人印象深刻的真实反应（如冷静认命、体面割席、忌惮改观、破防追悔或留下致命后患，避开无脑尖叫降智）？\n'
    '3. 高度凝练真实（总字数约 260–420 字），只输出一个合法 JSON 对象：\n'
    '{"antagonist_id": "", "antagonist_name": "", "private_agenda": "", "opening_move": "", '
    '"escalation_trap": "", "trump_card": "", "defeat_or_shift_reaction": ""}。'
)


def validate_antagonist_sim(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('对手落子推演需要是 JSON 对象')
    for target, aliases in (
        ('private_agenda', ('agenda', 'motivation', 'goal', 'core_agenda')),
        ('opening_move', ('first_move', 'initial_move', 'move_1')),
        ('escalation_trap', ('second_move', 'escalation', 'trap', 'move_2')),
    ):
        if not str(data.get(target) or '').strip():
            for a in aliases:
                if str(data.get(a) or '').strip():
                    data[target] = data[a]
                    break
    if not any(str(data.get(k) or '').strip() for k in ('opening_move', 'escalation_trap', 'private_agenda')):
        raise ValueError('对手落子推演至少需给出 private_agenda / opening_move / escalation_trap')


def _sanitize_antagonist_text(text: Any, forbidden_terms: list[str]) -> str:
    """Keep antagonist sim strictly inside the antagonist's own knowledge (strip locked spoilers & protagonist trump leaks)."""
    from nw.context.briefing_compiler import _scrub_spoiler_text, _strip_blindspot_spoiler_clauses

    raw = str(text or '').strip()
    if not raw:
        return ''
    out = _strip_blindspot_spoiler_clauses(raw)
    if out and forbidden_terms:
        out = _scrub_spoiler_text(out, forbidden_terms)
    # Also strip clauses that directly leak the protagonist's hidden trump card / golden finger to the antagonist.
    if out and re.search(r'(?:底牌|金手指|隐藏(?:实力|修为|身份)|暗中觉醒|未暴露)', out):
        kept = [
            seg.strip(' ；;，,。')
            for seg in re.split(r'[；;。！？\n]+', out)
            if seg.strip() and not re.search(r'(?:底牌|金手指|隐藏(?:实力|修为|身份)|暗中觉醒|未暴露)', seg)
        ]
        out = '；'.join(kept)
    return out


def compile_antagonist_sim_briefing(payload: dict[str, Any]) -> str:
    from nw.context.stage_briefings import _split_world_and_clock_cards
    from nw.director_lens import clip_clean_sentence

    forbid = [str(x).strip() for x in (payload.get('forbidden_spoiler_terms') or ()) if len(str(x or '').strip()) >= 2]
    lines: list[str] = ['## 一、本单元核心对手档案（请完全站在此人当下有限认知与私欲立场推演，不剧透主角底牌）']
    ant = payload.get('antagonist_card') if isinstance(payload.get('antagonist_card'), dict) else {}
    if ant:
        clean_ant = dict(ant)
        if clean_ant.get('knowledge_scope'):
            clean_ant['knowledge_scope'] = _sanitize_antagonist_text(clean_ant['knowledge_scope'], forbid)
        if isinstance(clean_ant.get('asymmetric_relations'), list):
            clean_rels = []
            for r in clean_ant['asymmetric_relations']:
                if not isinstance(r, dict):
                    continue
                rc = dict(r)
                if rc.get('knows_about_target'):
                    rc['knows_about_target'] = _sanitize_antagonist_text(rc['knows_about_target'], forbid)
                clean_rels.append(rc)
            clean_ant['asymmetric_relations'] = clean_rels
        lines.append(_render_character_card(clean_ant, mode='full'))
    if seed := payload.get('arc_seed'):
        lines.append('\n## 二、本单元所处局势与利益焦点')
        if isinstance(seed, dict):
            protag_journey = str(seed.get('protagonist_journey') or '').strip()
            for k, lbl in (
                ('title', '单元名称'),
                ('chapter_range', '预计章节跨度'),
                ('stakes', '本局核心利益/冲突焦点'),
                ('growth_incentive', '本局核心利益/冲突焦点'),
                ('opponent_depth_and_moves', '卷纲对其预设方向'),
            ):
                v = str(seed.get(k) or '').strip()
                if not v:
                    continue
                # Never dump the protagonist's spoiler journey into the antagonist's private simulation!
                if k == 'growth_incentive' and (seed.get('stakes') or (protag_journey and v[:40] == protag_journey[:40])):
                    continue
                v = _sanitize_antagonist_text(v, forbid)
                if v:
                    lines.append(f'- {lbl}：{clip_clean_sentence(v, 240)}')
    if worlds := payload.get('world_cards'):
        normal_worlds, _ = _split_world_and_clock_cards(worlds)
        rendered_w: list[str] = []
        for w in normal_worlds[:4]:
            if not isinstance(w, dict):
                continue
            wc = dict(w)
            for wk in ('rule', 'limits', 'cost', 'physics_and_power_engine', 'world_autonomous_events', 'text'):
                if wc.get(wk):
                    wc[wk] = _sanitize_antagonist_text(wc[wk], forbid)
            rendered_w.append(_render_world_card(wc, compact=True))
        if rendered_w:
            lines.append('\n## 三、相关世界规则与舞台限制')
            lines.extend(rendered_w)
    if prev_state := str(payload.get('recent_story_state') or '').strip():
        clean_prev = _sanitize_antagonist_text(prev_state, forbid)
        if clean_prev:
            lines.append(f'\n## 四、前情最新局势\n{clip_clean_sentence(clean_prev, 450)}')
    return '\n'.join(lines)


# ── Prompt 2: Unit Duel Arc Blueprint Builder ───────────────────────────────

ARC_DUEL_BLUEPRINT_PROMPT = (
    '你是长篇小说单元总编剧，正在执行【单元博弈弧蓝图设计（连接卷纲与单章的核心剧情棋谱）】。\n'
    '你的任务是把本单元（3–10 章）打造成一段像经典名场面那样有来有往、主角光彩夺目、对手有血有肉、成长收获实实在在、爽感贴合性格且层层递进的完整好戏（全题材通用）：\n'
    '核心要求：\n'
    '1. 【主角过人之处 + 性格绑定爽感换挡】紧扣本书 `protagonist_payoff_dna` 与动态账本提醒：让主角在本弧里充分发挥他的性格优点、眼光、手腕或底气，兑现**合乎人设的本弧爽感层级**（弱势时智斗识破/借力反杀；成长后合理打脸令轻视者吃瘪改观；实力到位或主动掀牌时干脆利落碾压镇场、让强敌拼尽全力后认命）——不写扁成憋屈打工流水账，也不 OOC 乱装逼！\n'
    '2. 【墨大夫式双向拆招】直接承接【对手独立落子推演】里的真实狠招，不降智、不送人头：对手出第 1 招 → 主角凭性格优点/成长/金手指看穿并暗中落子 → 对手加码出杀招 → 主角亮底牌/破局反制 → 对手拼尽全力后按其人性真实落幕（认命/改观/结仇/破防），让双方的魅力和人性都立起来！\n'
    '3. 【充实的个人成长事件 + 高上限金手指/核心底牌演进】写实本弧给主角带来什么肉眼可见的成长跃升（实力、资源、地位、技艺或关系突破）；若本书有金手指/奇物，须写出令人心惊的**高回报上限与改命想象空间**（克制与代价来自主角藏锋、暴露风险或阶段条件，不把金手指削成“用三秒就伤残半条命”的鸡肋副作用！第 1 弧第 1 章给惊艳火花，第 2–3 章就应验证其远超常人的实效价值）；无金手指题材则突出主角破格才智/杠杆升级。\n'
    '4. 【有机长短线事件棋谱（按流派与篇幅从容铺展，避开慢动作注水！）】把本弧拆成 **3–5 个层次分明的推进回合（`rounds`）**，清晰对应章节区间。避开把同一场几十秒僵持拆成多章原地打转凑字数，但同时尊重本流派与总字数节奏——允许一次远行、查证、潜伏或大历练自然跨多章铺开，只要每章都有实打实的画面、人物碰撞、局面位移或新线索推进即可，不硬逼每章都仓促打完大架结账。\n'
    '只输出一个合法 JSON 对象：\n'
    '{"title": "本单元弧名", "chapter_start": 1, "chapter_end": 5, '
    '"protagonist_growth_goal": "本弧充实的个人成长与实利目标", '
    '"stakes_and_incentive": "非争不可的利益冲突与强诱惑", '
    '"payoff_tier_and_flavor": "本弧专属的性格绑定爽感层级与兑现方式", '
    '"leverage_evolution_step": "金手指/核心王牌在本弧的具体火花、用法或升级（含代价）", '
    '"rounds": [{"chapter_hint": "第1章", "beat_role": "起局立亮点/双向试探/加码危机/亮牌破局大爽/收割换场", '
    '"opponent_move": "对手/配角本回合真实出招", "protagonist_shine_and_counter": "主角发挥何种性格优点/底牌破局", '
    '"payoff_type": "主角亮眼|智斗反制|合理打脸|实力展露碾压|收获成长|情感击穿|宿敌终局|蓄压布局", '
    '"chapter_hook_direction": "章尾追更钩子方向"}], '
    '"cast_attitude_shifts": "本弧结束后核心对手与配角对主角态度的真实变化", '
    '"next_arc_handoff": "如何顺势推开下一更大格局、换新对手与新爽法"}。'
)


def validate_arc_blueprint(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('单元博弈弧蓝图需要是 JSON 对象')
    rounds = data.get('rounds')
    if not isinstance(rounds, list) or not rounds:
        for alias in ('duel_rounds', 'beats', 'phases', 'turns', 'chapters', 'arc_rounds'):
            cand = data.get(alias)
            if isinstance(cand, list) and cand:
                data['rounds'] = cand
                rounds = cand
                break
    if not isinstance(rounds, list) or not rounds:
        raise ValueError('单元博弈弧蓝图需要包含非空 rounds 双向拆招回合列表')


def compile_arc_blueprint_briefing(payload: dict[str, Any]) -> str:
    sections: list[str] = []
    s1 = ['## 一、全书性格绑定爽感基因与本卷定位']
    s1.extend(_render_book_outline_prose(payload.get('book_outline'), focus='volume'))
    if vb := payload.get('volume_outline'):
        if isinstance(vb, dict):
            for k, lbl in (
                ('title', '本卷卷名'),
                ('goal', '本卷总目标'),
                ('protagonist_arc_stage', '主角本卷弧光'),
                ('turn', '本卷核心转折'),
            ):
                if v := str(vb.get(k) or '').strip():
                    s1.append(f'- {lbl}：{v[:220]}')
    if seed := payload.get('arc_seed'):
        if isinstance(seed, dict):
            s1.append('- 本单元在卷纲中的预设槽位：' + json.dumps(seed, ensure_ascii=False)[:520])
    s1.append(f"- 本单元负责章节范围：第 {payload.get('chapter_start', 1)}–{payload.get('chapter_end', 5)} 章（当前即将创作第 {payload.get('chapter_index', 1)} 章）")
    sections.append('\n'.join(s1))

    if mom := payload.get('momentum_advisory'):
        if isinstance(mom, dict) and mom.get('prompt_block'):
            sections.append('## 二、主角成长、爽感换挡与金手指动态账本\n' + str(mom['prompt_block']))

    if ant_sim := payload.get('antagonist_simulation'):
        if isinstance(ant_sim, dict):
            sa = [f"## 三、对手独立落子推演结果（{ant_sim.get('antagonist_name', '核心对手')} — 不降智，须双向拆招）"]
            for k, lbl in (
                ('private_agenda', '核心私欲与底线'),
                ('opening_move', '第一步落子'),
                ('escalation_trap', '加码狠招/后手'),
                ('trump_card', '压箱底拼命牌'),
                ('defeat_or_shift_reaction', '失算/绝境人性反应'),
            ):
                if v := str(ant_sim.get(k) or '').strip():
                    sa.append(f'- {lbl}：{v[:220]}')
            sections.append('\n'.join(sa))

    s4 = ['## 四、主角、关键配角与世界地图摘要']
    for c in (payload.get('character_cards') or ())[:6]:
        if isinstance(c, dict):
            s4.append(_render_character_card(c, mode='roster'))
    for w in (payload.get('world_cards') or ())[:4]:
        if isinstance(w, dict):
            s4.append(_render_world_card(w, compact=True))
    sections.append('\n'.join(s4))

    if prev_arcs := payload.get('previous_arcs'):
        sp = ['## 五、已完成前序单元弧（请换新对手、换新一档爽法，不重复套路）']
        for pa in prev_arcs[-3:]:
            if isinstance(pa, dict):
                bp = pa.get('duel_blueprint') or {}
                sp.append(
                    f"- 第{pa.get('chapter_start')}–{pa.get('chapter_end')}章「{pa.get('title')}」"
                    f"｜对手:{pa.get('antagonist_name')}｜爽法:{bp.get('payoff_tier_and_flavor', '')[:80]}"
                )
        sections.append('\n'.join(sp))
    return '\n\n'.join(sections)


def format_arc_blueprint_for_chapter(arc: dict[str, Any] | None, chapter_index: int) -> str:
    """Render a compact, high-signal chapter-scoped view of the active Unit Duel Arc."""
    if not isinstance(arc, dict) or not arc.get('duel_blueprint'):
        return ''
    bp = arc['duel_blueprint']
    ant_plan = arc.get('antagonist_plan') or {}
    lines = [
        f"## 当前单元博弈弧棋谱（{arc.get('arc_id', '')}｜「{arc.get('title', '')}」｜第{arc.get('chapter_start')}–{arc.get('chapter_end')}章）",
        f"- 本弧主角成长目标与切身红利：{_clip(bp.get('protagonist_growth_goal'), 180)}",
        f"- 核心利益冲突与强诱惑：{_clip(bp.get('stakes_and_incentive'), 180)}",
        f"- 本弧专属爽感层级（性格绑定）：{_clip(bp.get('payoff_tier_and_flavor'), 180)}",
        f"- 金手指/核心王牌本弧演进：{_clip(bp.get('leverage_evolution_step'), 180)}",
    ]
    if arc.get('antagonist_name'):
        lines.append(
            f"- 核心对手「{arc['antagonist_name']}」真实棋路："
            f"先手[{_clip(ant_plan.get('opening_move'), 90)}] → "
            f"加码[{_clip(ant_plan.get('escalation_trap'), 90)}] → "
            f"底牌[{_clip(ant_plan.get('trump_card'), 80)}] → "
            f"失算人性[{_clip(ant_plan.get('defeat_or_shift_reaction'), 80)}]"
        )
    rounds = bp.get('rounds') if isinstance(bp.get('rounds'), list) else []
    if rounds:
        lines.append(f'- 本弧双向拆招回合（当前正在规划第 {chapter_index} 章，请紧扣对应回合推进）：')
        for r in rounds[:6]:
            if not isinstance(r, dict):
                continue
            ch_h = _clip(r.get('chapter_hint') or r.get('chapter') or r.get('chapter_range') or r.get('round'), 24)
            role = _clip(r.get('beat_role') or r.get('beat') or r.get('phase') or r.get('title'), 32)
            opp = _clip(r.get('opponent_move') or r.get('antagonist_move') or r.get('enemy_move') or r.get('threat'), 90)
            pro = _clip(r.get('protagonist_shine_and_counter') or r.get('protagonist_counter') or r.get('protagonist_move') or r.get('counter'), 110)
            ptype = _clip(r.get('payoff_type') or r.get('payoff'), 24)
            hk = _clip(r.get('chapter_hook_direction') or r.get('hook') or r.get('chapter_hook'), 80)
            lines.append(
                f"  · [{ch_h}｜{role}｜{ptype}] 对手:{opp}｜主角亮点与反制:{pro}"
                + (f"｜钩子:{hk}" if hk else '')
            )
    if bp.get('cast_attitude_shifts'):
        lines.append(f"- 本弧配角态度预期演化：{_clip(bp.get('cast_attitude_shifts'), 160)}")
    return '\n'.join(lines)


# ── Prompt 3: Step 4.5 Pre-Draft Reader & Chief-Editor Blind-Test Gate ──────

READER_STRESS_TEST_PROMPT = (
    '你是眼光极毒的网文金牌责编兼资深付费老读者，正在执行【第 4.5 步：写前章节蓝图盲测体检】。\n'
    '此刻正文一个字还没写——你的职责是在动笔前用 10 秒揪出“写出来一定平淡、憋屈、跑偏或没期待”的章节设计缺陷，不放行“主角像普通打工小喽喽”的软绵绵细纲！\n'
    '请严格按全题材通用的 5 条读者尺打分（1–5 分）：\n'
    '1. `protagonist_shine`（主角认可度与性格优点落地）：看完这章蓝图，主角像真正的主角还是像普通办事小喽喽？他不可替代的性格优点、毒辣眼光、破局手腕或底气有没有真正用上？\n'
    '2. `payoff_fit`（性格绑定爽感与份量）：本章爽点/反制/高光有没有份量（不拿“按规矩领一份应得低保”当整章唯一高光）？是否紧贴本书 `protagonist_payoff_dna` 不 OOC 跑歪（如稳健藏锋主角不能突然跳脱装逼；该亮实力或反咬时也不能缩手缩脚）？\n'
    '3. `cast_depth`（配角独特性、活人拉扯与反“单人走路模拟器”）：出场对手/配角是否把卡片里的私心、笑里藏刀的城府与真手段真正演在台面上，形成有来有往的精彩交锋？**若开场寒暄几句后全章 75% 以上只剩主角一个人走地形/踩石头/自言自语、或好反派被缩成三五句干巴巴客套话，此项必打 ≤ 3 分！**\n'
    '4. `hook_and_leverage`（高上限金手指/核心杠杆期待与追更钩）：读完章尾，付费读者会不会立刻想点下一章？若本书设有金手指/核心奇物，它展现的是**令人心跳加速的高上限改命潜力**（只是受藏锋/环境限制暂未放开），还是被“硬代价”压成“吸三秒就手废半残”的憋屈鸡肋？第 1 章表层大谜题（`surface_mystery`）是否完整保留？\n'
    '5. `growth_substance`（实效推进与画面质感）：本章是否按本流派与篇幅节奏完成了实打实的剧情位移、关系演进或线索/筹码推进？避开整章原地僵持打转或堆砌空洞废话凑字数；同时尊重跨多章大历练的从容呼吸与真实环境氛围，不强求每章都仓促打完大架结算，只要有清晰画面、活人交锋与真实前进一步即合格。\n'
    '判定边界（严格但公正，不吹毛求疵）：\n'
    '- 若 5 项均 ≥ 4 分（或允许中后期过渡章有 1 项为 3 分但 `protagonist_shine` ≥ 4 且 `hook_and_leverage` ≥ 4），判 `"pass"`；\n'
    '- 若任意核心项 ≤ 3（尤其出现原地僵持注水、单人空走无戏可演、主角像小喽喽、反派缩成客套 NPC、金手指抠门鸡肋或剧情脱离详纲），果断判 `"rework_plot"`，并在 `surgical_upgrade` 给出 2–4 条具体、不违背大纲/卷纲事实的剧情升级方案！\n'
    '只输出一个合法 JSON 对象：\n'
    '{"verdict": "pass|rework_plot", '
    '"scores": {"protagonist_shine": 4, "payoff_fit": 4, "cast_depth": 4, "hook_and_leverage": 4, "growth_substance": 4}, '
    '"weaknesses": ["具体问题1"], "surgical_upgrade": "如何直接升级本章剧情蓝图（<=280字，pass时可留空）"}。'
)


def validate_reader_stress_test(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError('写前盲测结果需要是 JSON 对象')
    raw_v = data.get('verdict') or data.get('decision') or data.get('result') or data.get('status')
    v = str(raw_v or '').strip().lower()
    if v in ('pass', 'passed', 'ok', 'approve', 'approved'):
        data['verdict'] = 'pass'
    elif v in ('rework_plot', 'rework', 'fail', 'failed', 'revise', 'reject'):
        data['verdict'] = 'rework_plot'
    else:
        raise ValueError('verdict 需要是 pass 或 rework_plot')


def should_rework_from_stress_test(
    report: dict[str, Any],
    *,
    chapter_index: int = 1,
    stage_engine_id: str = '',
) -> bool:
    if not isinstance(report, dict):
        return False
    if str(report.get('verdict') or '').strip().lower() == 'rework_plot':
        return True
    scores = report.get('scores') if isinstance(report.get('scores'), dict) else {}
    vals = {k: int(v) for k, v in scores.items() if isinstance(v, (int, float))}
    if not vals:
        return False
    # New v5 stage-aware 4-score schema
    v5_keys = {'cast_authenticity', 'transition_and_turn', 'paradigm_fit_and_pacing', 'continuity_and_spoiler_guard'}
    if v5_keys & vals.keys() and not any(str(w).strip() for w in report.get('weaknesses') or ()):
        return False  # A score alone supplies no story defect for the director to repair.
    if any(v <= 2 for v in vals.values()):
        return True
    if v5_keys & set(vals.keys()):
        if vals.get('continuity_and_spoiler_guard', 5) <= 3 or vals.get('cast_authenticity', 5) <= 3:
            return True
        if sum(vals.get(k, 4) for k in v5_keys if k in vals) < 14:
            return True
        return False
    # Legacy 5-score schema (backward compatibility for tests & fast-thriller paradigms)
    if str(stage_engine_id or '').strip().upper() in ('SE_LIFE_ENTRY', 'SE_GROWTH_EXPLORE'):
        return vals.get('cast_depth', 5) <= 3
    if chapter_index == 1 and (vals.get('protagonist_shine', 5) <= 3 or vals.get('hook_and_leverage', 5) <= 3):
        return True
    if chapter_index in (2, 3) and (
        vals.get('cast_depth', 5) <= 3
        or vals.get('growth_substance', 5) <= 3
        or vals.get('hook_and_leverage', 5) <= 3
    ):
        return True
    return False


def chapter_review_source_evidence(candidate: dict, detail: dict, world_cards: list, facts: list, previous_tail: str,
                                   character_cards: list | None = None) -> dict:
    """Select existing source sentences, independently of what the director says is established."""
    from nw.context.stage_briefings import _split_world_and_clock_cards

    def grams(text: str) -> set[str]:
        return {word[i:i+4] for word in re.findall(r'\w+', text) for i in range(max(1, len(word)-3))
                if len(word[i:i+4]) >= 2}

    # Author-only lookahead and lists of locked terms must not retrieve those very secrets.
    target = grams(json.dumps([
        {k: candidate[k] for k in ('chapter_script', 'core_event', 'chapter_synopsis', 'character_goals') if k in candidate},
        {k: detail[k] for k in ('event_progression', 'character_dynamics', 'chapter_gain_or_shift',
                                'event_conditions', 'cast_events') if k in detail},
    ], ensure_ascii=False))
    from nw.chapter_planning import _CONDITIONS
    from nw.world_handoff import public_worlds
    regular, _ = _split_world_and_clock_cards(public_worlds(world_cards or []))
    rules = []
    seen_rule_sigs: set[tuple[str, str]] = set()
    refs = {(ref.get('world_card'), ref.get('field')) for ref in detail.get('world_refs') or ()
            if isinstance(ref, dict) and isinstance(ref.get('world_card'), str) and isinstance(ref.get('field'), str)}
    for world in regular:
        w_cid = str(world.get('id') or world.get('card_id') or '')
        has_structured_w = any(
            isinstance(world.get(k), str) and world.get(k).strip()
            for k in ('rule', 'limits', 'permissions', 'cost', 'resources', 'time_and_terminology', 'current_state')
        )
        scan_keys = (
            ('rule', 'limits', 'permissions', 'cost', 'resources', 'time_and_terminology', 'current_state')
            if has_structured_w
            else ('text',)
        )
        requested = [k for k in _CONDITIONS if (w_cid, k) in refs or (world.get('title'), k) in refs]
        for key in dict.fromkeys([*requested, *scan_keys]):
            raw = world.get(key)
            if not isinstance(raw, str):
                continue
            for sentence in re.findall(r'[^。！？\n]+[。！？]?', raw):
                sent_clean = sentence.strip()
                sig = (w_cid, re.sub(r'^[^：:]{1,8}[：:]', '', sent_clean))
                if not sent_clean or sig in seen_rule_sigs:
                    continue
                directed = (w_cid, key) in refs or (str(world.get('title') or ''), key) in refs
                overlap = len(target & grams(sent_clean))
                if directed or overlap:
                    seen_rule_sigs.add(sig)
                    rules.append((overlap + (len(target) + 1 if directed else 0),
                                  {'card': world.get('id') or world.get('card_id'), 'field': key, 'source': sent_clean}))
    matched_facts = []
    for fact in facts:
        if fact.get('predicate') == 'world_cursor':
            continue  # Passed separately as approved_world_cursor_in.
        value = fact.get('value')
        if value is not None and (overlap := len(target & grams(json.dumps(value, ensure_ascii=False)))):
            matched_facts.append((overlap, {k: fact[k] for k in ('holder','entity_id','predicate','value','claim','story_order') if k in fact}))
    present = detail.get('present_cast_ids') or candidate.get('characters') or []
    cast = []
    present_cards = [c for c in character_cards or [] if c.get('id') in present or c.get('name') in present]
    for person in present_cards:
        entry = {k: person[k] for k in ('id', 'name', 'identity_and_appearance', 'physical_state', 'appellations') if person.get(k)}
        others = {value for c in present_cards if c is not person
                  for value in (c.get('id'), c.get('name')) if value}
        ties = [{k: rel[k] for k in ('target_name', 'target_id', 'shared_history', 'evolution_path') if rel.get(k)}
                for rel in person.get('asymmetric_relations') or [] if isinstance(rel, dict)
                and (rel.get('target_id') in others or rel.get('target_name') in others)]
        if ties:
            entry['在场者的旧交及以后才可能发生的关系变化'] = ties
        cast.append(entry)
    return {'world_rules': [row for _, row in sorted(rules, key=lambda item: -item[0])[:24]],
            'present_character_details': cast,
            'recorded_facts': [row for _, row in sorted(matched_facts, key=lambda item: -item[0])[:24]],
            'accepted_previous_prose_tail': previous_tail}


def _chapter_review_basis(payload: dict[str, Any]) -> str:
    lines = []
    if detail := payload.get('current_detailed_chapter'):
        if isinstance(detail, dict):
            author_fields = ('chapter_hook', 'offscreen_clock_tick')
            carry_fields = ('chapter_gain_or_shift', 'state_delta_summary')
            visible_plan = {key:value for key,value in detail.items() if key not in (*author_fields, *carry_fields)}
            lines.extend(['## 已确认的本章详纲', json.dumps(visible_plan, ensure_ascii=False)])
            carry = {key: detail[key] for key in carry_fields if detail.get(key)}
            if carry:
                lines.extend(['## 给下章接续的结果（核对分场中何处已经成立）', json.dumps(carry, ensure_ascii=False)])
            author_events = {key:detail[key] for key in author_fields if detail.get(key)}
            if author_events:
                lines.extend(['## 作者掌握的章尾形势与幕后进展（按本章视角决定读者能知道多少）',
                              json.dumps(author_events,ensure_ascii=False)])
        else:
            lines.extend(['## 已确认的本章详纲', str(detail)])
    if cursor := chapter_cursor_excerpt(payload.get('approved_world_cursor_in'), payload.get('current_detailed_chapter')):
        inventory_fields = ('resources', 'resources_and_inventory')
        scene_state = {k:v for k,v in cursor.items() if k not in inventory_fields}
        inventory = {k:cursor[k] for k in inventory_fields if cursor.get(k)}
        if scene_state:
            lines.extend(['## 本章相关的前章已确认状态', json.dumps(scene_state, ensure_ascii=False)])
        if inventory:
            lines.extend(['## 前章归档的随身物件（只记录当时列出的持有，不代表此后绝无其他来源）',
                          json.dumps(inventory,ensure_ascii=False)])
    if sources := payload.get('review_source_evidence'):
        lines.extend(['## 已批准的世界规则与在场人物原卡、前文事实（保留持有人和断言类别）、上章定稿尾段', json.dumps(sources, ensure_ascii=False)])
    if payload.get('active_promises'):
        from nw.director_handoff import chapter_promise_scope, promise_brief
        if promises := promise_brief(chapter_promise_scope(payload)):
            lines.append(promises)
    if lines:
        lines.append('按本章详纲审事件、选择及其后果。若候选凭空指定了无关用物的来源，可以略去那处附会；'
                     '无需另编获取过程来兑现本已批准的行动。物件被使用本身不证明戏里发生过资源争夺或不可得。'
                     '若一句话有两种读法且会改变后果，修法只恢复原文已证实的最小变化。'
                     '知道一件事、同意某人去做、实际去做各是不同的事，未获依据的后一步保持未定，不能替人物添加承诺或权限。'
                     '作者安排的事可以真的发生，而在场人只听到动静、作出猜测。若漏了作者层的局势，只须在幕后交代；'
                     '除非人物之后需要凭此采取行动，不得为了交代实况把未知改成亲见。')
    return '\n'.join(lines)


def compile_chapter_repair_briefing(payload: dict[str, Any]) -> str:
    feedback = payload.get('editorial_feedback')
    review = ('## 人工读稿后提出的导演修订意见\n' + str(feedback['notes'])
              if feedback else '## 本次设计审结果\n' + json.dumps(payload['gate_report'], ensure_ascii=False))
    card = dict(payload['candidate_chapter_card'])
    card.pop('surgical_upgrade', None)  # Previous editorial notes are not new instructions.
    for field in ('world_cursor_in', 'world_cursor_out'):
        if isinstance(card.get(field), dict):
            card[field] = chapter_cursor_excerpt(card[field], payload.get('current_detailed_chapter'))
    return '\n\n'.join(part for part in (
        _chapter_review_basis(payload),
        review,
        '## 待修订的章卡与完整分场\n' + json.dumps(card, ensure_ascii=False),
        '用当前章卡作底稿，只修改本次意见所指的问题和被这处改动直接影响的前后文。'
        '其余场次与段落照录，维持原有详略；返回完整章卡不等于重新编排或补演已成立的场面。',
    ) if part)


def compile_reader_stress_test_briefing(payload: dict[str, Any]) -> str:
    ch_idx = payload.get('chapter_index', 1)
    card = payload.get('candidate_chapter_card') if isinstance(payload.get('candidate_chapter_card'), dict) else {}
    book = payload.get('book_outline') if isinstance(payload.get('book_outline'), dict) else {}
    lines = [f'## 一、待体检的第 {ch_idx} 章分场剧本与剧情蓝图']
    if isinstance(cs := card.get('chapter_script'), list) and cs:
        lines.append('- 分场导演剧本（`chapter_script`）：')
        for idx, sc in enumerate(cs, 1):
            if not isinstance(sc, dict):
                continue
            lines.append(f"  · 场{sc.get('scene_no', idx)}\n" + json.dumps(sc, ensure_ascii=False))
    elif isinstance(ecs := card.get('event_closures'), list) and ecs:
        lines.append('- 场景事件闭环：')
        for idx, ec in enumerate(ecs, 1):
            if isinstance(ec, dict):
                lines.append(f"  · 场{idx}\n" + json.dumps(ec, ensure_ascii=False))
    if p_name := str(payload.get('paradigm_name') or '').strip():
        se_lbl = str(payload.get('stage_engine_label') or '').strip()
        lines.append(f'- 所属流派范式：{p_name}' + (f'｜当前阶段引擎：{se_lbl}' if se_lbl else ''))
    for k, lbl in (
        ('title', '章名'),
        ('arc_beat_role', '本弧/阶段戏位'),
        ('payoff_type', '预期爽感/情绪落点类型'),
        ('leverage_note', '核心杠杆/奇物动向'),
        ('chapter_synopsis', '章节故事梗概'),
        ('chapter_payoff', '本章核心看点兑现'),
        ('protagonist_arc_shift', '主角本章真实位移'),
        ('protagonist_inner_shift', '主角为何改念'),
        ('solo_thinking_and_prep', '独处时想清或试出的事'),
        ('causal_order_note', '经历与判断的先后'),
        ('event_closure_and_aftermath', '事后的影响'),
        ('chapter_hook', '分场选取的章尾落点'),
        ('consequence', '候选章卡写下的结果'),
        ('planned_result', '候选章卡预设的结果'),
        ('cast_notes', '出场人物与拉扯'),
        ('forbidden_spoiler_terms', '本章绝对避开提前泄露的剧透词'),
    ):
        raw_v = card.get(k)
        if isinstance(raw_v, list) and raw_v:
            lines.append(f'- {lbl}：' + '、'.join(str(x) for x in raw_v[:10]))
        elif v := str(raw_v or '').strip():
            lines.append(f'- {lbl}：{v[:620 if k == "chapter_synopsis" else 220]}')
    for k in ('cast_events', 'character_goals', 'knowledge_boundary', 'disclosure_order', 'state_delta_summary', 'world_cursor_out'):
        if card.get(k):
            value = chapter_cursor_excerpt(card[k], payload.get('current_detailed_chapter')) if k == 'world_cursor_out' else card[k]
            label = {'knowledge_boundary':'人物知道或仍不能确定的事', 'disclosure_order':'本章读者获知的顺序',
                     'world_cursor_out':'章末实际局势（作者记录，不给人物自动授权）'}.get(k,k)
            lines.append(f'- {label}：' + json.dumps(value, ensure_ascii=False))

    if basis := _chapter_review_basis(payload):
        lines.append(basis)
    lines.append('分场里的选择和结果与详纲一致吗？若乐趣在独自摸索，读者能跟着他发现问题，还是只听说他练成了？'
                 '熟人一句话能说清的事，他们有理由隐瞒吗？事情落定后，保留有分量的余味，'
                 '指出重复收尾或另起无关枝节造成的偏离。')
    lines.append('\n## 二、全书核心基因与读者承诺（对照检查是否跑歪或强塞违和套路）')
    for k, lbl in (
        ('core_selling_point', '全书核心卖点'),
        ('protagonist_payoff_dna', '主角亮点与性格绑定爽感 DNA'),
        ('golden_finger', '奇物/金手指/特殊能力设定'),
    ):
        if v := str(book.get(k) or '').strip():
            lines.append(f'- {lbl}：{v[:240]}')
    cms = book.get('core_mystery_and_symbol')
    if isinstance(cms, dict) and cms.get('surface_mystery'):
        lines.append(f"- 表层悬念参考：{str(cms['surface_mystery'])[:180]}")

    if not payload.get('current_detailed_chapter'):
        mom = payload.get('momentum_advisory')
        if isinstance(mom, dict) and mom.get('prompt_block'):
            lines.append('\n## 三、卷内节奏参考\n' + str(mom['prompt_block']))
    if not payload.get('current_detailed_chapter') and (arc_txt := str(payload.get('active_arc_brief') or '').strip()):
        lines.append('\n' + arc_txt[:900])
    return '\n'.join(lines)


def format_stress_test_upgrade_note(report: dict[str, Any], *, stage_engine_label: str = '') -> str:
    scores = report.get('scores') if isinstance(report.get('scores'), dict) else {}
    score_txt = '、'.join(f'{k}={v}/5' for k, v in scores.items())
    weak = report.get('weaknesses') if isinstance(report.get('weaknesses'), list) else []
    weak_txt = '；'.join(str(x).strip() for x in weak if str(x).strip())[:360]
    upg = str(report.get('surgical_upgrade') or '').strip()[:360]
    stage_note = f'（当前阶段：{stage_engine_label}）' if stage_engine_label else ''
    return (
        f'## 【重要 · 第 4.5 步写前分场剧本体检打回修订指令{stage_note}】\n'
        f'- 上一版剧本评分：{score_txt or "存在关键短板"}\n'
        + (f'- 体检揪出的问题：{weak_txt}\n' if weak_txt else '')
        + (f'- 定向修订建议：{upg}\n' if upg else '')
        + '- 请在严格守住大纲/卷纲硬事实、当前阶段引擎定位与防剧透边界的前提下，直接重写修订本章分场剧本（重点修补活人真实度、自然转折与时间/场景带过、详略呼吸或连续性缺口），不强塞违和套路！'
    )
