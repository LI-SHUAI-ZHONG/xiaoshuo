"""Zero-token Long-Range Momentum, Personality-Bound Payoff, Golden-Finger & Cast Attitude Ledger.

Tracks chapter-by-chapter protagonist appeal, payoff flavor rotation, tension debt,
golden-finger / core-leverage evolution, and opponent attitude shifts across a full
long-form novel (Chapters 1 -> 500+) with ZERO extra LLM calls.

Used automatically by:
  - Step 3 (Volume Outline & Arc Planner): avoid stagnant "errand diary" volumes
  - Step 4 (Chapter Card 4A/4B): enforce payoff rotation, tension debt relief, and OOC payoff guardrails
  - Step 4.5 (Pre-Draft Reader Blind-Test Gate): evaluate plot blueprint against book DNA & momentum
  - Step 6 (Acceptance & Review): record accepted chapter momentum in-transaction
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from nw.store import Store, now

MOMENTUM_LEDGER_SCHEMA = '''
CREATE TABLE IF NOT EXISTS chapter_momentum_ledger (
 branch_id TEXT NOT NULL DEFAULT 'main',
 chapter_index INTEGER NOT NULL CHECK(chapter_index >= 1),
 arc_id TEXT NOT NULL DEFAULT '',
 payoff_type TEXT NOT NULL DEFAULT '蓄压布局',
 is_release INTEGER NOT NULL DEFAULT 0 CHECK(is_release IN (0, 1)),
 protagonist_highlight TEXT NOT NULL DEFAULT '',
 leverage_stage TEXT NOT NULL DEFAULT '',
 leverage_touched INTEGER NOT NULL DEFAULT 0 CHECK(leverage_touched IN (0, 1)),
 opponent_shifts_json TEXT NOT NULL DEFAULT '[]',
 updated_at TEXT NOT NULL,
 PRIMARY KEY(branch_id, chapter_index)
);
'''

PAYOFF_TYPES: tuple[str, ...] = (
    '蓄压布局',
    '主角亮眼',
    '智斗反制',
    '合理打脸',
    '实力展露碾压',
    '收获成长',
    '情感击穿',
    '宿敌终局',
)

_RELEASE_TYPES = frozenset({
    '主角亮眼', '智斗反制', '合理打脸', '实力展露碾压', '收获成长', '情感击穿', '宿敌终局',
})

_NO_GF_RE = re.compile(r'^(?:无|没有|暂无|无金手指|非金手指|无特殊|无外挂|不适用|none|null)$', re.IGNORECASE)


def ensure_momentum_tables(conn: sqlite3.Connection) -> None:
    conn.execute(MOMENTUM_LEDGER_SCHEMA)


def _has_golden_finger(book_outline: dict[str, Any] | None, active_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] = ()) -> str:
    if isinstance(book_outline, dict):
        gf = str(book_outline.get('golden_finger') or '').strip()
        if gf and not _NO_GF_RE.match(gf):
            return gf
    for c in active_cards:
        if isinstance(c, dict) and c.get('kind') == 'character':
            body = c.get('body') if isinstance(c.get('body'), dict) else c
            if body.get('character_tier') == 'protagonist' or c.get('card_id') == 'char_1':
                gf = str(body.get('golden_finger') or '').strip()
                if gf and not _NO_GF_RE.match(gf):
                    return gf
    return ''


def normalize_payoff_type(raw_type: str = '', *, fallback_text: str = '') -> tuple[str, bool]:
    """Normalize a chapter's payoff label and return `(payoff_type, is_release)`."""
    src = f'{raw_type or ""} {fallback_text or ""}'.strip()
    if any(k in src for k in ('宿敌终局', '认命', '彻底清算', '终局反杀', '满盘皆输')):
        return '宿敌终局', True
    if any(k in src for k in ('实力展露', '碾压', '镇场', '降维', '一击定局', '亮底牌', '正面立威')):
        return '实力展露碾压', True
    if any(k in src for k in ('打脸', '吃瘪', '改观', '震动', '错愕', '失算', '啪啪', '扬眉吐气')):
        return '合理打脸', True
    if any(k in src for k in ('情感击穿', '破防', '追悔', '心动', '护短', '表白', '摊牌破冰')):
        return '情感击穿', True
    if any(k in src for k in ('智斗', '反制', '识破', '反杀', '反咬', '反客为主', '暗手', '设局', '借力打力')):
        return '智斗反制', True
    if any(k in src for k in ('收获', '破境', '突破', '晋升', '夺宝', '获利', '得手', '换籍', '大赚', '升级')):
        return '收获成长', True
    if any(k in src for k in ('亮眼', '锋芒', '异变', '初显', '火花', '震慑', '一眼看出', '反常')):
        return '主角亮眼', True
    if any(k in (raw_type or '') for k in ('蓄压', '铺垫', '布局', '过渡', '危机')):
        return '蓄压布局', False
    if raw_type and raw_type.strip() in _RELEASE_TYPES:
        return raw_type.strip(), True
    return '蓄压布局', False


def infer_leverage_stage(text: str, *, has_gf: bool, prev_stage: str = '') -> tuple[str, bool]:
    """Infer whether golden finger / core edge evolved in this chapter and its stage."""
    blob = (text or '').strip()
    if not blob:
        return (prev_stage or ('未显' if has_gf else '才智底牌')), False
    if not has_gf:
        touched = any(k in blob for k in ('底牌', '布局', '暗手', '眼光', '筹码', '手腕', '技艺', '人脉', '破局', '翻盘'))
        return '才智与核心底牌', touched
    if any(k in blob for k in ('质变', '进化', '彻底掌握', '进阶', '第二重', '解锁新')):
        return '进阶质变', True
    if any(k in blob for k in ('破境', '突破', '反杀', '借力', '巧用', '吞', '催动', '动用', '发威')):
        return '巧用破局', True
    if any(k in blob for k in ('试探', '试验', '验证', '摸清', '边界', '代价', '规律')):
        return '试探摸边', True
    if any(k in blob for k in ('发热', '异动', '异变', '反常', '微热', '温热', '暖意', '发冷', '共鸣', '火花', '初显', '初现', '首现', '苏醒', '觉醒', '激活', '感应', '返气', '返灵', '吐气', '吐出', '吞吐', '微光', '反应', '骤增', '伏地', '涌入', '涌来', '净灵', '一季')):
        return '初现火花', True
    return (prev_stage or '未显'), False


def _infer_stance_stage(text: str) -> str:
    s = (text or '').strip()
    if any(k in s for k in ('认命', '彻底服', '无力回天', '败亡', '殒命', '退场')):
        return '认命/终局'
    if any(k in s for k in ('敬畏', '拉拢', '结盟', '刮目相看', '改观', '忌惮', '破防', '追悔')):
        return '忌惮/改观'
    if any(k in s for k in ('吃瘪', '失算', '恼怒', '防备', '死敌', '追杀', '杀意')):
        return '吃瘪/交锋'
    if any(k in s for k in ('起疑', '试探', '留意', '察觉', '狐疑')):
        return '起疑/试探'
    if any(k in s for k in ('轻视', '利用', '棋子', '算计', '打压', '看低')):
        return '轻视/利用'
    return '变动中'


def record_chapter_momentum_in_tx(
    store: Store,
    *,
    branch_id: str,
    chapter_index: int,
    ch_body: dict[str, Any] | None,
    deltas: dict[str, Any] | None = None,
    active_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Deterministically upsert chapter momentum metrics inside an open acceptance transaction."""
    ensure_momentum_tables(store.connection)
    cb = ch_body if isinstance(ch_body, dict) else {}
    cards_map = active_by_id if isinstance(active_by_id, dict) else {}
    book_card = next((c.get('body') for c in cards_map.values() if c.get('kind') == 'plot'), None)
    has_gf = bool(_has_golden_finger(book_card, list(cards_map.values())))

    prev_row = store.connection.execute(
        '''SELECT leverage_stage FROM chapter_momentum_ledger
           WHERE branch_id=? AND chapter_index<? ORDER BY chapter_index DESC LIMIT 1''',
        (branch_id, chapter_index),
    ).fetchone()
    prev_stage = str(prev_row['leverage_stage'] or '') if prev_row else ''

    payoff_src = ' '.join(
        str(cb.get(k) or '')
        for k in ('chapter_payoff', 'protagonist_arc_shift', 'arc_beat', 'consequence', 'core_event')
    )
    payoff_type, is_release = normalize_payoff_type(
        str(cb.get('payoff_type') or ''),
        fallback_text=payoff_src,
    )
    highlight = (
        str(cb.get('chapter_payoff') or '').strip()
        or str(cb.get('protagonist_arc_shift') or '').strip()
        or str(cb.get('arc_beat') or '').strip()
    )[:220]

    explicit_lev = str(cb.get('leverage_note') or '').strip()
    if explicit_lev:
        leverage_stage, leverage_touched = infer_leverage_stage(explicit_lev, has_gf=has_gf, prev_stage=prev_stage)
        if not leverage_touched and has_gf:
            extra_lev = ' '.join(str(cb.get(k) or '') for k in ('payoff_type', 'chapter_payoff', 'chapter_hook'))
            gf_cues = ('金手指', '旧痕', '掌痕', '异动', '异变', '反常', '返气', '返灵', '系统', '面板', '玉佩', '奇物', '空间', '神器', '秘宝', '首现', '初现')
            if any(c in extra_lev for c in gf_cues):
                leverage_stage, leverage_touched = infer_leverage_stage(extra_lev, has_gf=True, prev_stage=prev_stage)
    elif not has_gf:
        lev_blob = ' '.join(
            str(cb.get(k) or '')
            for k in ('chapter_payoff', 'chapter_hook', 'core_event')
        )
        leverage_stage, leverage_touched = infer_leverage_stage(lev_blob, has_gf=False, prev_stage=prev_stage)
    else:
        # When book has an explicit golden finger and chapter has no `leverage_note`, only bump if prose summary mentions GF cues
        gf_cues = ('金手指', '旧痕', '异动', '异变', '反常', '发热', '灵气', '系统', '面板', '玉佩', '奇物', '空间', '神器', '秘宝', '底牌')
        lev_blob = ' '.join(str(cb.get(k) or '') for k in ('chapter_payoff', 'chapter_hook', 'core_event'))
        if any(c in lev_blob for c in gf_cues):
            leverage_stage, leverage_touched = infer_leverage_stage(lev_blob, has_gf=True, prev_stage=prev_stage)
        else:
            leverage_stage, leverage_touched = (prev_stage or '未显'), False

    # Extract opponent / cast attitude shifts from accepted state deltas
    opp_shifts: list[dict[str, str]] = []
    seen_opp: set[str] = set()
    rel_kw = ('relation', 'trust', 'attitude', 'tier', '关系', '信任', '态度', '立场', '位阶', '改观', '敬畏', '忌惮')
    for delta in (deltas or {}).values():
        ops = getattr(delta, 'operations', None) if not isinstance(delta, dict) else delta.get('operations')
        for op in (ops or ()):
            if not isinstance(op, dict):
                continue
            pred = str(op.get('predicate') or '').casefold()
            if not any(k in pred for k in rel_kw):
                continue
            holder = str(op.get('holder') or '').strip()
            if holder in ('', 'WORLD', 'READER', 'AUTHOR', cb.get('pov')):
                continue
            if holder in seen_opp:
                continue
            c_card = cards_map.get(holder)
            cname = str((c_card or {}).get('body', {}).get('name') or holder)
            val_txt = str(op.get('new_value') or '').strip()[:100]
            if not val_txt:
                continue
            seen_opp.add(holder)
            opp_shifts.append({
                'character_id': holder,
                'character_name': cname,
                'stance_stage': _infer_stance_stage(val_txt),
                'note': val_txt,
            })

    arc_id = str(cb.get('arc_id') or '').strip()
    ts = now()
    store.connection.execute(
        '''INSERT INTO chapter_momentum_ledger
           (branch_id, chapter_index, arc_id, payoff_type, is_release, protagonist_highlight,
            leverage_stage, leverage_touched, opponent_shifts_json, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(branch_id, chapter_index) DO UPDATE SET
            arc_id=excluded.arc_id,
            payoff_type=excluded.payoff_type,
            is_release=excluded.is_release,
            protagonist_highlight=excluded.protagonist_highlight,
            leverage_stage=excluded.leverage_stage,
            leverage_touched=excluded.leverage_touched,
            opponent_shifts_json=excluded.opponent_shifts_json,
            updated_at=excluded.updated_at''',
        (
            branch_id,
            int(chapter_index),
            arc_id,
            payoff_type,
            1 if is_release else 0,
            highlight,
            leverage_stage,
            1 if leverage_touched else 0,
            json.dumps(opp_shifts, ensure_ascii=False),
            ts,
        ),
    )
    return {
        'chapter_index': int(chapter_index),
        'arc_id': arc_id,
        'payoff_type': payoff_type,
        'is_release': is_release,
        'leverage_stage': leverage_stage,
        'leverage_touched': leverage_touched,
        'opponent_shifts': opp_shifts,
    }


def list_momentum_entries(
    store: Store,
    *,
    branch_id: str = 'main',
    before_chapter: int | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    ensure_momentum_tables(store.connection)
    if before_chapter is not None:
        rows = store.connection.execute(
            '''SELECT * FROM chapter_momentum_ledger
               WHERE branch_id=? AND chapter_index<?
               ORDER BY chapter_index DESC LIMIT ?''',
            (branch_id, int(before_chapter), int(limit)),
        ).fetchall()
    else:
        rows = store.connection.execute(
            '''SELECT * FROM chapter_momentum_ledger
               WHERE branch_id=?
               ORDER BY chapter_index DESC LIMIT ?''',
            (branch_id, int(limit)),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in reversed(rows):
        try:
            shifts = json.loads(r['opponent_shifts_json'] or '[]')
        except ValueError:
            shifts = []
        out.append({
            'chapter_index': int(r['chapter_index']),
            'arc_id': r['arc_id'],
            'payoff_type': r['payoff_type'],
            'is_release': bool(r['is_release']),
            'protagonist_highlight': r['protagonist_highlight'],
            'leverage_stage': r['leverage_stage'],
            'leverage_touched': bool(r['leverage_touched']),
            'opponent_shifts': shifts if isinstance(shifts, list) else [],
        })
    return out


def build_momentum_advisory_packet(
    store: Store,
    *,
    branch_id: str = 'main',
    current_chapter: int = 1,
    book_outline: dict[str, Any] | None = None,
    active_cards: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    pacing_speed: str = 'standard',
    paradigm_id: str = '',
    stage_engine_id: str = '',
) -> dict[str, Any]:
    """Compile a concise, zero-token momentum & payoff guidance block for Steps 3/4/4.5/6.

    Respects genre `pacing_speed`, `paradigm_id`, and `stage_engine_id`:
      - `layered_build` raises tension-debt threshold from 2 -> 4;
      - `SE_LIFE_ENTRY` / `SE_GROWTH_EXPLORE` / `P1` / `P6` NEVER nag Chapter 1 to force
        a glowing golden-finger flash or ambush counterattack!
    """
    history = list_momentum_entries(store, branch_id=branch_id, before_chapter=current_chapter, limit=10)
    gf_desc = _has_golden_finger(book_outline, active_cards)
    has_gf = bool(gf_desc)
    dna = str((book_outline or {}).get('protagonist_payoff_dna') or '').strip()
    eff_speed = str(pacing_speed or 'standard').strip().lower()
    pid = str(paradigm_id or '').strip().upper()
    se_id = str(stage_engine_id or '').strip().upper()
    is_slow_entry = (
        se_id in ('SE_LIFE_ENTRY', 'SE_GROWTH_EXPLORE')
        or pid in ('P1', 'P6')
        or (not pid and not se_id and eff_speed == 'layered_build')
    )
    debt_threshold = 4 if eff_speed == 'layered_build' else 2

    # Compute tension debt (consecutive non-release chapters)
    tension_debt = 0
    for row in reversed(history):
        if row['is_release']:
            break
        tension_debt += 1

    recent_releases = [row['payoff_type'] for row in history if row['is_release']]
    repeated_payoff = (
        recent_releases[-1]
        if len(recent_releases) >= 2 and recent_releases[-1] == recent_releases[-2]
        else ''
    )

    last_lev_ch = next((row['chapter_index'] for row in reversed(history) if row['leverage_touched']), None)
    cur_lev_stage = next((row['leverage_stage'] for row in reversed(history) if row['leverage_stage']), ('未显' if has_gf else '才智与核心底牌'))
    chapters_since_lev = (current_chapter - last_lev_ch) if last_lev_ch is not None else (current_chapter - 1)

    latest_shifts: dict[str, dict[str, str]] = {}
    for row in history:
        for sh in row.get('opponent_shifts') or ():
            if isinstance(sh, dict) and sh.get('character_name'):
                latest_shifts[sh['character_name']] = {
                    'chapter': str(row['chapter_index']),
                    'stance_stage': str(sh.get('stance_stage') or ''),
                    'note': str(sh.get('note') or ''),
                }

    lines: list[str] = ['【主角成长、爽感换挡与金手指动态账本（0-Token 实时追踪）】']
    if dna:
        lines.append(f'- 本书性格绑定爽感护栏（防跑歪）：{dna[:620]}')

    if current_chapter == 1:
        if is_slow_entry:
            if has_gf:
                lines.append(
                    f'- 第 1 章稳健入局提示（{pid or "编年历练"}｜{se_id or "SE_LIFE_ENTRY"}）：奇物/机缘（{gf_desc[:100]}）'
                    '按全书篇幅安排在入派安顿或历练途中（第 5–15 章）自然撞见，第 1 章绝不强逼奇物发光显威；'
                    '专注写活凡俗处境、贴身盼头、内隐心境与新世界门槛（同时露出本作故事方向与眼前的反常缺口）。'
                )
            else:
                lines.append(
                    f'- 第 1 章稳健入局提示（{pid or "编年历练"}｜{se_id or "SE_LIFE_ENTRY"}）：'
                    '贴合主角真实年纪与旧世界经验起点，写活处境温度、内心想法与命运新门即可。'
                )
        elif has_gf:
            lines.append(
                f'- 第 1 章开篇亮剑与金手指高上限火花提醒：本书已设金手指/核心奇物（{gf_desc[:140]}）。'
                '第 1 章绝不可让主角只像普通办事小喽喽、也绝不可把金手指写得像半残废的慢性病副作用！'
                '须先立住主角过人的性格优点/反制手腕，同时给出金手指第一缕令人心惊、上限极高、一看就知道将来放开手脚能改写命运的惊艳反常征兆（克制来自主角藏锋与当前环境/暴露限制，而不是效果抠门），让读者立刻生出强烈追更期待！'
            )
        else:
            lines.append(
                '- 第 1 章开篇亮剑提醒（无金手指题材）：主角绝不可演成逆来顺受的普通小喽喽！'
                '第 1 章必须亮出主角不可替代的过人优点（毒辣眼界、破格才智、狠辣暗手或人格魅力），并给出有分量的反制筹码或改写命运的大杠杆，让读者第一眼就认可他并迫不及待看下一章！'
            )
    else:
        if current_chapter in (2, 3) and eff_speed != 'layered_build':
            lines.append(
                f'- 【开篇第 {current_chapter} 章剧情推进提醒】保持故事线与人物拉扯向前流动：'
                '若属跨章历练或查案中的一段，须在当章写出清晰的新发现、遇人变故或格局小位移，避免原地打转。'
            )
        if history:
            trail = ' → '.join(f"第{r['chapter_index']}章[{r['payoff_type']}]" for r in history[-5:])
            lines.append(f'- 近章爽感轨迹：{trail}')
        if tension_debt >= debt_threshold:
            lines.append(
                f'- 【压抑欠账预警】已连续 {tension_debt} 章偏蓄压/铺垫（当前流派阈值 {debt_threshold} 章）！'
                '本章可顺势安排主角凭自身性格优点、洞察、谋略或阶段成果打出有份量的收获/反制/破局亮点，避免长期滞闷。'
            )
        if repeated_payoff:
            lines.append(
                f'- 【爽法换挡提醒】近两次释放均为「{repeated_payoff}」，本章若再给高光请自然换一档爽法'
                '（如从暗手识破转向合理打脸改观、实力展露、情感击穿或丰厚收获），严守主角性格不 OOC。'
            )
        if has_gf:
            if cur_lev_stage == '未显' and (se_id == 'SE_LIFE_ENTRY' or (pid in ('P1', 'P6') and current_chapter <= 10)):
                lines.append(
                    f'- 核心奇物当前尚未登场（{pid or "编年历练"}范式允许按卷纲在第 5–15 章自然撞见，切忌提前强塞）。'
                )
            elif cur_lev_stage == '未显' or chapters_since_lev >= 3:
                lines.append(
                    f'- 【金手指长线演进】当前阶段「{cur_lev_stage}」（已隔 {chapters_since_lev} 章未动用/演化）。'
                    '请结合当前博弈弧自然推进金手指的探索、巧用或边界代价（与主角心智配合，既不遗忘也不无脑白送）。'
                )
            else:
                lines.append(f'- 金手指当前阶段：「{cur_lev_stage}」（节奏健康，顺着剧情自然呼应即可）。')

    if latest_shifts:
        sh_txt = '；'.join(
            f"{nm}[第{info['chapter']}章→{info['stance_stage']}:{info['note'][:40]}]"
            for nm, info in list(latest_shifts.items())[:5]
        )
        lines.append(f'- 配角/对手态度最新阶梯（勿忘前章打脸与改观）：{sh_txt}')

    return {
        'current_chapter': current_chapter,
        'has_golden_finger': has_gf,
        'tension_debt': tension_debt,
        'repeated_payoff': repeated_payoff,
        'leverage_stage': cur_lev_stage,
        'chapters_since_leverage': chapters_since_lev,
        'recent_history': history[-5:],
        'opponent_shifts': latest_shifts,
        'prompt_block': '\n'.join(lines),
    }
