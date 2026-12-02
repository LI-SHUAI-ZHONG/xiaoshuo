"""7-Category Contrastive Expression Craft Pack (`expression_craft.py`).

Stores and retrieves concrete, plot-free sentence-level craft contrasts:
  ❌ before_ai  (flat / stiff AI phrasing)
  ✅ after_craft (agile, vivid, subtext-rich prose phrasing)
  💡 why_better  (transferable craft principle)

Tagged across 4 orthogonal dimensions:
  - `category`: 7 core expression craft areas
      1. `persona_register`  男/女/年龄/身份地位专属用词与腔调
      2. `scene_rendering`   场景与氛围描写方式
      3. `dialogue_craft`    语言描写与潜台词交锋
      4. `action_precision`  动作描写与精准动词
      5. `twist_surprise`    意外产生与突发转折方式
      6. `emotion_evocation` 情绪产生与递进外化方式
      7. `inner_vs_outer`    内心想法与表面做法反差
  - `persona_tags`: gender / age / social-status cues (e.g. 上位者, 底层/市井, 女性角色, 少年/年轻, 老成/老江湖, 通用)
  - `genre_tags` / `excluded_genres`: strict cross-genre firewall (e.g. no classical slang in modern urban)
  - `scene_slots`: applicable scene functions (`opening`, `confrontation`, `dialogue`, `action_reveal`, `emotional_shock`, `payoff`, `twist`, `transition`, `daily_light`)

Design rules:
  - Never dump the whole library into a chapter prompt! `select_expression_craft_for_scene(...)`
    picks at most 2–3 highest-relevance, category-diverse contrast cards matching the current
    chapter's genre, scene pressure, and present cast personas.
  - Built-in curated starter cards are seeded idempotently (or evaluated in-memory when no DB row
    overrides them) so every new book benefits from Chapter 1, while reverse-probe promotions and
    author custom cards take top priority.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from nw.studio.catalog import canonical_types
from nw.studio.library_util import encode, timestamp

EXPRESSION_CATEGORIES: tuple[dict[str, str], ...] = (
    {
        'id': 'persona_register',
        'name': '身份/性别/地位专属用词',
        'description': '按男女、年龄、阶层与权力位置区分遣词重心与句式脾气，开口即见身份。',
    },
    {
        'id': 'scene_rendering',
        'name': '场景与氛围描写',
        'description': '用1–2个带温度、声响或光影的活物象压出局势感，替代空洞形容词写景。',
    },
    {
        'id': 'dialogue_craft',
        'name': '语言描写与潜台词',
        'description': '借留半句、装傻反问、借题发挥与打断换话题写出弦外之音，淘汰直白摊牌问答。',
    },
    {
        'id': 'action_precision',
        'name': '动作描写与精准动词',
        'description': '用带力度、目的与物件物理反馈的精准动词立画面，淘汰“微微一笑/缓缓走来”。',
    },
    {
        'id': 'twist_surprise',
        'name': '意外产生与突发转折',
        'description': '用日常秩序里的微小异常、半拍错位或动作被打断炸出意外，淘汰“突然/就在这时”。',
    },
    {
        'id': 'emotion_evocation',
        'name': '情绪产生与递进外化',
        'description': '借生理失神、注意力跑偏、延迟反应与语速微变让读者感同身受，禁贴情绪标签。',
    },
    {
        'id': 'inner_vs_outer',
        'name': '内心想法与表面做法反差',
        'description': '心里飞快算账、暗怒或发慌，面上却笑脸赔话或顺手借动作掩饰，写活立体层次。',
    },
)

EXPRESSION_CATEGORY_MAP: dict[str, dict[str, str]] = {c['id']: c for c in EXPRESSION_CATEGORIES}
EXPRESSION_CATEGORY_IDS: tuple[str, ...] = tuple(c['id'] for c in EXPRESSION_CATEGORIES)

PERSONA_TAG_PRESETS: tuple[str, ...] = (
    '通用', '男性角色', '女性角色', '上位掌权者', '底层/市井', '年轻锋芒', '老成老江湖', '世家/体面人', '职场/专业人士',
)

EXPRESSION_CRAFT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS expression_craft_cards (
 id TEXT PRIMARY KEY,
 category TEXT NOT NULL DEFAULT 'dialogue_craft',
 title TEXT NOT NULL,
 persona_tags_json TEXT NOT NULL DEFAULT '["通用"]',
 genre_tags_json TEXT NOT NULL DEFAULT '[]',
 excluded_genres_json TEXT NOT NULL DEFAULT '[]',
 scene_slots_json TEXT NOT NULL DEFAULT '[]',
 before_ai TEXT NOT NULL,
 after_craft TEXT NOT NULL,
 why_better TEXT NOT NULL,
 source_kind TEXT NOT NULL DEFAULT 'curated',
 source_id TEXT NOT NULL DEFAULT '',
 priority INTEGER NOT NULL DEFAULT 50,
 status TEXT NOT NULL DEFAULT 'approved',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS expr_craft_cat_status ON expression_craft_cards(category, status);
'''

_MODERN_GENRES = ['GENRE_DUSHI', 'GENRE_XIANSHI', 'GENRE_ZHIYE', 'GENRE_XUANYI', 'GENRE_SAIBO', 'GENRE_KEHUAN', 'GENRE_XIANDAI_YANQING']
_ANCIENT_GENRES = ['GENRE_XIANXIA', 'GENRE_XUANHUAN', 'GENRE_WUXIA', 'GENRE_LISHI', 'GENRE_GUDAI_YANQING', 'GENRE_GONGTING', 'GENRE_QIHUAN']

# High-craft, 100% original starter cards covering all 7 categories x genders/statuses/registers.
BUILTIN_EXPRESSION_CARDS: tuple[dict[str, Any], ...] = (
    # 1. persona_register (male / female / authority / street / noble)
    {
        'id': 'exp-builtin-persona-authority',
        'category': 'persona_register',
        'title': '上位掌权者开口：不解释道理，只给条件与期限',
        'persona_tags': ['上位掌权者', '老成老江湖'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'dialogue', 'payoff'],
        'before_ai': '他威严地说道：“你应该明白我的规矩，如果你不按我说的做，后果是非常严重的，希望你好好考虑清楚。”',
        'after_craft': '他连眼皮都没抬，只拿指节在桌面上敲了两下：“天黑前把缺口填平。填不平，明天换个手脚利索的人来管库。”',
        'why_better': '上位者的压迫感来自省去多余威胁词、直接把人当可替换棋子处理，短句定规矩比长篇威吓更有分量。',
        'priority': 60,
    },
    {
        'id': 'exp-builtin-persona-female-poised',
        'category': 'persona_register',
        'title': '清醒女性/体面角色交锋：礼数周全却寸步不让',
        'persona_tags': ['女性角色', '世家/体面人', '职场/专业人士'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'dialogue', 'emotional_shock'],
        'before_ai': '她冷冷地看着他，语气坚定地说：“你别以为我好欺负，我才不会听你的安排，这件事我绝对不同意。”',
        'after_craft': '她把茶杯往他手边推了半寸，笑意客气得挑不出毛病：“话说到这份上，我倒省了客套。这单子谁签的字谁兜底，我不替人擦鞋，也不拦着谁发财。”',
        'why_better': '不用“冷冷地/坚定地”硬拗强硬，先用体面动作稳住礼数，再借轻描淡写的反话划清利害红线，锋芒更耐品。',
        'priority': 60,
    },
    {
        'id': 'exp-builtin-persona-street-young',
        'category': 'persona_register',
        'title': '市井/底层年轻主角：拿身边俗事算明账、带活人锐气',
        'persona_tags': ['男性角色', '底层/市井', '年轻锋芒'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'confrontation', 'payoff', 'daily_light'],
        'before_ai': '他愤怒地反驳道：“你们这是明显的不公平！我辛辛苦苦干了这么久，你们怎么能克扣我的报酬？”',
        'after_craft': '他把袖口一撸，顺手抄起算盘拍在柜面上：“上月三十担货是我一肩一肩扛进仓的，少给三两银子，怎么，剩下的算我倒贴茶水钱？”',
        'why_better': '市井活人讲理不喊抽象的“公平”，而是直接报具体苦劳与实在账目，再加一句带刺反问，瞬间立住人物阶层与脾气。',
        'priority': 60,
    },
    # 2. scene_rendering
    {
        'id': 'exp-builtin-scene-atmosphere',
        'category': 'scene_rendering',
        'title': '用1–2个带温度与声响的活物象压出场面氛围',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['opening', 'confrontation', 'transition'],
        'before_ai': '夜晚的街道非常昏暗寒冷，气氛十分压抑，让人感到一种莫名的不安，仿佛随时会有危险发生。',
        'after_craft': '巷口那盏接触不良的路灯滋滋闪了两下，把积水里的倒影切得支离破碎。风灌进领口，带着半截湿烟头的焦味，身后那串脚步声也恰好在这时候停住了。',
        'why_better': '删掉“压抑/不安/仿佛有危险”等结论词，只写灯响、风味和骤停的脚步声，读者大脑自己就会补出紧绷感。',
        'priority': 58,
    },
    {
        'id': 'exp-builtin-scene-ancient',
        'category': 'scene_rendering',
        'title': '古风/仙侠空间落笔：借器物光影与礼制座次显张力',
        'persona_tags': ['通用'],
        'genre_tags': _ANCIENT_GENRES,
        'excluded_genres': _MODERN_GENRES,
        'scene_slots': ['opening', 'confrontation', 'payoff'],
        'before_ai': '大殿里金碧辉煌，气氛庄严肃穆，众位长老坐在高位上，目光凌厉地注视着下方的弟子，给人巨大的压迫感。',
        'after_craft': '堂上炭盆烧得正旺，暖气却只拢在三阶青玉座周围；阶下青砖泛着湿冷，茶烟飘到半空便被穿堂风撕散。上首没人叫起，连廊外檐滴落水的声音都显得格外刺耳。',
        'why_better': '用“上首暖炭 vs 阶下湿冷”的物理温差和“没人叫起”的礼制留白，比直接写“庄严肃穆/压迫感”高级且有画面。',
        'priority': 58,
    },
    # 3. dialogue_craft
    {
        'id': 'exp-builtin-dialogue-subtext',
        'category': 'dialogue_craft',
        'title': '对白藏潜台词：借题发挥、留半句逼对方自己接招',
        'persona_tags': ['通用', '老成老江湖', '女性角色', '上位掌权者'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'dialogue', 'twist'],
        'before_ai': '“你是不是偷偷把消息泄露出去了？别装糊涂，我已经怀疑你很久了！”“我没有，你不要血口喷人！”',
        'after_craft': '“听说昨夜西市那批货还没出城就被人截了胡，手法干净得很，连暗哨换班的时辰都踩得一分不差。”他慢悠悠抿了口茶，“真巧，这班次表上月只誊抄过两份。”',
        'why_better': '不直接指控“你泄密”，只把对方躲不开的巧合轻飘飘摆在桌上，把接话的烫手山芋甩给对手，交锋张力翻倍。',
        'priority': 62,
    },
    # 4. action_precision
    {
        'id': 'exp-builtin-action-verbs',
        'category': 'action_precision',
        'title': '精准动词 + 物件反馈替代“微微/缓缓”套动作',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['action_reveal', 'confrontation', 'payoff'],
        'before_ai': '他微微皱起眉头，眼神一冷，缓缓站起身来，用力把桌子拍了一下，显得非常生气。',
        'after_craft': '椅子腿擦着青砖往后猛退半尺，发出刺耳的尖响。他单手按住案边那本账册，指节发白，震得旁边的砚台跳了半寸，墨汁溅出一串黑点。',
        'why_better': '用椅子擦地声、指节发白和砚台溅墨这三个具象物理后果，直接演出克制不住的怒意与爆发力，完全不碰“微微/缓缓/非常生气”。',
        'priority': 62,
    },
    # 5. twist_surprise
    {
        'id': 'exp-builtin-twist-disruption',
        'category': 'twist_surprise',
        'title': '去“突然/就在这时”：用动作半拍被打断或日常异常引爆意外',
        'persona_tags': ['通用'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['twist', 'opening', 'hook', 'transition'],
        'before_ai': '一切看起来都很顺利。然而就在这时，突然发生了一件意想不到的事，门被猛地推开了，一个意料之外的人冲了进来。',
        'after_craft': '他刚把印泥按在契约落款处，门轴便发出吱呀一声——本该早就被反锁的偏门外，一只沾着湿泥的靴尖抵住了门缝，硬生生把这枚印章卡在了半空。',
        'why_better': '砍掉“然而就在这时/突然/意想不到”，让正在进行的动作被眼前具体异常硬生生卡住，读者会瞬间跟着一惊。',
        'priority': 60,
    },
    # 6. emotion_evocation
    {
        'id': 'exp-builtin-emotion-physical',
        'category': 'emotion_evocation',
        'title': '情绪外化：借失神、注意力跑偏与延迟反应传递冲击',
        'persona_tags': ['通用', '女性角色', '男性角色'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['emotional_shock', 'payoff', 'confrontation'],
        'before_ai': '听到这个噩耗，他如遭雷击，内心悲痛万分，整个人都呆住了，眼泪止不住地流了下来。',
        'after_craft': '那句话落进耳朵里，他第一反应居然是低头看了眼锅里——粥已经扑出来浇灭了火苗，灶台滋滋冒着白烟。他伸手去拧开关，拧了两圈才发现自己拧的是反方向。',
        'why_better': '人遭遇真正重击时往往大脑先宕机、动作失灵，写这种反常的笨拙细节，比写“悲痛万分/如遭雷击”戳心十倍。',
        'priority': 62,
    },
    # 7. inner_vs_outer
    {
        'id': 'exp-builtin-inner-outer-contrast',
        'category': 'inner_vs_outer',
        'title': '内心惊涛骇浪 vs 表面风轻云淡的反差落笔',
        'persona_tags': ['通用', '老成老江湖', '男性角色', '女性角色'],
        'genre_tags': [],
        'excluded_genres': [],
        'scene_slots': ['confrontation', 'emotional_shock', 'twist', 'payoff'],
        'before_ai': '他心里非常紧张害怕，担心对方发现自己的破绽，但他还是强装镇定地笑了笑说没事。',
        'after_craft': '后背早被冷汗浸透了，心里一瞬间闪过三条撤离路线——要是对方下一句问起印鉴来历，今天这扇门怕是走不出去。可他手上却稳稳把茶壶提起来，给对方满上八分，顺口笑道：“这点小事也劳动您亲自跑一趟，倒显得我办事不力了。”',
        'why_better': '先把内心真实的算计与生死估量摊给读者，再紧贴着写面上稳如泰山的动作与客套话，反差越大、代入感与爽感越强。',
        'priority': 64,
    },
)


def _card_id(category: str, title: str, source_kind: str, source_id: str) -> str:
    h = hashlib.sha256(f'{category}|{title}|{source_kind}|{source_id}'.encode('utf-8')).hexdigest()[:14]
    return f'exp-{h}'


def ensure_builtin_expression_cards(conn: sqlite3.Connection) -> int:
    """Idempotently seed curated starter expression cards if not yet present."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'expression_craft_cards' not in tables:
        conn.executescript(EXPRESSION_CRAFT_SCHEMA)
    existing_ids = {r[0] for r in conn.execute('SELECT id FROM expression_craft_cards')}
    now = timestamp()
    inserted = 0
    for c in BUILTIN_EXPRESSION_CARDS:
        if c['id'] in existing_ids:
            continue
        conn.execute(
            '''INSERT INTO expression_craft_cards
               (id, category, title, persona_tags_json, genre_tags_json, excluded_genres_json,
                scene_slots_json, before_ai, after_craft, why_better,
                source_kind, source_id, priority, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                c['id'],
                c['category'],
                c['title'],
                encode(c.get('persona_tags') or ['通用']),
                encode(canonical_types(list(c.get('genre_tags') or ())) if c.get('genre_tags') else []),
                encode(canonical_types(list(c.get('excluded_genres') or ())) if c.get('excluded_genres') else []),
                encode(c.get('scene_slots') or []),
                c['before_ai'],
                c['after_craft'],
                c['why_better'],
                'curated',
                c['id'],
                int(c.get('priority', 50)),
                'approved',
                now,
                now,
            ),
        )
        inserted += 1
    return inserted


def _row_to_card(row: sqlite3.Row) -> dict[str, Any]:
    cat = str(row['category'] or 'dialogue_craft')
    return {
        'id': row['id'],
        'category': cat,
        'category_name': (EXPRESSION_CATEGORY_MAP.get(cat) or {}).get('name', cat),
        'title': row['title'],
        'persona_tags': json.loads(row['persona_tags_json'] or '["通用"]'),
        'genre_tags': json.loads(row['genre_tags_json'] or '[]'),
        'excluded_genres': json.loads(row['excluded_genres_json'] or '[]'),
        'scene_slots': json.loads(row['scene_slots_json'] or '[]'),
        'before_ai': row['before_ai'],
        'after_craft': row['after_craft'],
        'why_better': row['why_better'],
        'source_kind': row['source_kind'],
        'source_id': row['source_id'],
        'combo_id': str(row['combo_id'] or '') if 'combo_id' in set(row.keys()) else '',
        'priority': int(row['priority'] or 50),
        'status': row['status'],
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def upsert_expression_craft_card(
    conn: sqlite3.Connection,
    *,
    category: str,
    title: str,
    before_ai: str,
    after_craft: str,
    why_better: str,
    persona_tags: list[str] | tuple[str, ...] = ('通用',),
    genre_tags: list[str] | tuple[str, ...] = (),
    excluded_genres: list[str] | tuple[str, ...] = (),
    scene_slots: list[str] | tuple[str, ...] = (),
    source_kind: str = 'manual',
    source_id: str = '',
    combo_id: str = '',
    priority: int = 80,
    status: str = 'approved',
    card_id: str | None = None,
) -> dict[str, Any]:
    ensure_builtin_expression_cards(conn)
    cat = category if category in EXPRESSION_CATEGORY_MAP else 'dialogue_craft'
    t_clean = str(title or '').strip()[:100]
    b_clean = str(before_ai or '').strip()[:360]
    a_clean = str(after_craft or '').strip()[:420]
    w_clean = str(why_better or '').strip()[:300]
    if not t_clean or not b_clean or not a_clean:
        raise ValueError('用词技巧卡必须包含标题、原本写法(before_ai)与灵动改写(after_craft)')
    ptags = [str(x).strip()[:30] for x in (persona_tags or ('通用',)) if str(x).strip()] or ['通用']
    gtags = canonical_types(list(genre_tags)) if genre_tags else []
    excl = canonical_types(list(excluded_genres)) if excluded_genres else []
    slots = [str(x).strip()[:40] for x in (scene_slots or ()) if str(x).strip()]
    cid = card_id or _card_id(cat, t_clean, source_kind, source_id)
    now = timestamp()
    existing = conn.execute('SELECT created_at FROM expression_craft_cards WHERE id=?', (cid,)).fetchone()
    created = existing['created_at'] if existing else now
    combo_val = str(combo_id or '').strip()[:40]
    cols = {c[1] for c in conn.execute('PRAGMA table_info(expression_craft_cards)').fetchall()}
    if 'combo_id' in cols:
        conn.execute(
            '''INSERT OR REPLACE INTO expression_craft_cards
               (id, category, title, persona_tags_json, genre_tags_json, excluded_genres_json,
                scene_slots_json, before_ai, after_craft, why_better,
                source_kind, source_id, priority, status, created_at, updated_at, combo_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, cat, t_clean, encode(ptags), encode(gtags), encode(excl), encode(slots),
                b_clean, a_clean, w_clean or '改用具体动作、物件反馈或潜台词替代抽象直白叙述。',
                str(source_kind or 'manual')[:40], str(source_id or '')[:80],
                max(1, min(100, int(priority))),
                status if status in ('approved', 'draft', 'disabled') else 'approved',
                created, now, combo_val,
            ),
        )
    else:
        conn.execute(
            '''INSERT OR REPLACE INTO expression_craft_cards
               (id, category, title, persona_tags_json, genre_tags_json, excluded_genres_json,
                scene_slots_json, before_ai, after_craft, why_better,
                source_kind, source_id, priority, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                cid, cat, t_clean, encode(ptags), encode(gtags), encode(excl), encode(slots),
                b_clean, a_clean, w_clean or '改用具体动作、物件反馈或潜台词替代抽象直白叙述。',
                str(source_kind or 'manual')[:40], str(source_id or '')[:80],
                max(1, min(100, int(priority))),
                status if status in ('approved', 'draft', 'disabled') else 'approved',
                created, now,
            ),
        )
    row = conn.execute('SELECT * FROM expression_craft_cards WHERE id=?', (cid,)).fetchone()
    return _row_to_card(row)


def list_expression_craft_cards(
    conn: sqlite3.Connection,
    *,
    category: str | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_id: str | None = None,
    persona_tag: str | None = None,
    scene_slot: str | None = None,
    status: str | None = 'approved',
    limit: int = 100,
) -> list[dict[str, Any]]:
    strict_combo = str(combo_id or '').strip()
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    db_cards: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if 'expression_craft_cards' in tables:
        cols = {c[1] for c in conn.execute('PRAGMA table_info(expression_craft_cards)').fetchall()}
        if strict_combo and 'combo_id' not in cols:
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append('status=?')
            params.append(status)
        if category and category in EXPRESSION_CATEGORY_MAP:
            clauses.append('category=?')
            params.append(category)
        if strict_combo:
            clauses.append('combo_id=?')
            params.append(strict_combo)
        sql = 'SELECT * FROM expression_craft_cards'
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        sql += ' ORDER BY priority DESC, updated_at DESC'
        for r in conn.execute(sql, params).fetchall():
            card = _row_to_card(r)
            seen_ids.add(card['id'])
            db_cards.append(card)
    if strict_combo:
        out_strict: list[dict[str, Any]] = []
        for card in db_cards:
            if persona_tag and persona_tag not in card['persona_tags'] and '通用' not in card['persona_tags']:
                continue
            if scene_slot and card['scene_slots'] and scene_slot not in card['scene_slots']:
                continue
            out_strict.append(card)
            if len(out_strict) >= limit:
                break
        return out_strict
    # Merge any unseeded built-in curated cards in-memory (legacy non-combo calls only)
    if not status or status == 'approved':
        for c in BUILTIN_EXPRESSION_CARDS:
            if c['id'] in seen_ids:
                continue
            if category and category in EXPRESSION_CATEGORY_MAP and c['category'] != category:
                continue
            db_cards.append({
                'id': c['id'],
                'category': c['category'],
                'category_name': (EXPRESSION_CATEGORY_MAP.get(c['category']) or {}).get('name', c['category']),
                'title': c['title'],
                'persona_tags': list(c.get('persona_tags') or ['通用']),
                'genre_tags': canonical_types(list(c.get('genre_tags') or ())) if c.get('genre_tags') else [],
                'excluded_genres': canonical_types(list(c.get('excluded_genres') or ())) if c.get('excluded_genres') else [],
                'scene_slots': list(c.get('scene_slots') or []),
                'before_ai': c['before_ai'],
                'after_craft': c['after_craft'],
                'why_better': c['why_better'],
                'source_kind': 'curated',
                'source_id': c['id'],
                'combo_id': '',
                'priority': int(c.get('priority', 50)),
                'status': 'approved',
                'created_at': '',
                'updated_at': '',
            })
    db_cards.sort(key=lambda c: (-int(c.get('priority') or 50), str(c.get('updated_at') or ''), str(c.get('id') or '')))
    want_genres = set(canonical_types(list(genre_ids))) if genre_ids else set()
    out: list[dict[str, Any]] = []
    for card in db_cards:
        if want_genres:
            if set(card['excluded_genres']) & want_genres:
                continue
            if card['genre_tags'] and not (set(card['genre_tags']) & want_genres):
                continue
        if persona_tag and persona_tag not in card['persona_tags'] and '通用' not in card['persona_tags']:
            continue
        if scene_slot and card['scene_slots'] and scene_slot not in card['scene_slots']:
            continue
        out.append(card)
        if len(out) >= limit:
            break
    return out


def _detect_scene_persona_and_slots(scene_body: dict[str, Any], char_cards: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
    """Infer active persona cues (gender/status) and scene slots from scene_body + present characters."""
    personas: set[str] = set()
    cast_blob = ' '.join(
        str(b.get(k) or '')
        for c in (char_cards or ())
        for b in [c.get('body') if isinstance(c.get('body'), dict) else c]
        if isinstance(b, dict)
        for k in ('role', 'identity_and_appearance', 'public_persona', 'personality', 'speech_and_habits', 'memory_anchor')
    )
    if any(k in cast_blob for k in ('女', '她', '小姐', '姑娘', '师姐', '师妹', '皇后', '贵女', '夫人')):
        personas.add('女性角色')
    if any(k in cast_blob for k in ('男', '他', '少年', '公子', '师兄', '小伙')):
        personas.add('男性角色')
    if any(k in cast_blob for k in ('长老', '执事', '皇帝', '家主', '掌门', '上司', '东家', '高官', '掌权', '将军', '王爷')):
        personas.add('上位掌权者')
    if any(k in cast_blob for k in ('杂役', '伙计', '底层', '市井', '穷', '外卖', '小吏', '草根', '码头', '街坊')):
        personas.add('底层/市井')
    if any(k in cast_blob for k in ('老江湖', '掌柜', '老滑头', '圆滑', '城府', '世故', '老成')):
        personas.add('老成老江湖')
    if any(k in cast_blob for k in ('年轻', '少年', '新人', '初出茅庐')):
        personas.add('年轻锋芒')
    if any(k in cast_blob for k in ('世家', '体面', '贵族', '书香')):
        personas.add('世家/体面人')
    if any(k in cast_blob for k in ('律师', '医生', '总监', '经理', '警官', '职场', '顾问')):
        personas.add('职场/专业人士')

    scene_blob = ' '.join(
        str(scene_body.get(k) or '')
        for k in ('title', 'goal', 'conflict', 'choice', 'planned_result', 'chapter_payoff', 'chapter_hook', 'emotional_arc', 'entering_state', 'function')
    )
    slots: set[str] = set()
    if any(k in scene_blob for k in ('对峙', '对质', '试探', '交锋', '施压', '谈判', '质问')):
        slots.add('confrontation')
        slots.add('dialogue')
    if any(k in scene_blob for k in ('爽', '反杀', '打脸', '翻盘', '筹码', '落袋', '逼宫')):
        slots.add('payoff')
    if any(k in scene_blob for k in ('斗法', '出剑', '交手', '打斗', '爆发', '动作', '破境')):
        slots.add('action_reveal')
    if any(k in scene_blob for k in ('意外', '反转', '突变', '惊变', '破局', '揭晓')):
        slots.add('twist')
    if any(k in scene_blob for k in ('情绪', '崩溃', '动摇', '心痛', '暗怒', '拉扯', '戒备', '失态')):
        slots.add('emotional_shock')
    if any(k in scene_blob for k in ('转场', '承接', '次日', '入夜', '开篇', '首场')):
        slots.add('transition')
    if not slots:
        slots.update(('confrontation', 'dialogue', 'emotional_shock'))
    return personas, slots


def select_expression_craft_for_scene(
    conn: sqlite3.Connection | None,
    *,
    genre_ids: list[str] | tuple[str, ...] = (),
    combo_id: str | None = None,
    scene_body: dict[str, Any] | None = None,
    char_cards: list[dict[str, Any]] | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Select the top 2–3 most relevant, category-diverse contrastive expression craft cards for Step 5.

    STRICT EXACT-MATCH ISOLATION: when `combo_id` is non-empty, queries ONLY cards bound to that exact
    `combo_id` and NEVER falls back to builtin curated cards (returns `[]` when 0 exact rows exist).
    """
    strict_combo = str(combo_id or '').strip()
    want_genres = set(canonical_types(list(genre_ids))) if (genre_ids and not strict_combo) else set()
    if conn is not None:
        try:
            candidates = list_expression_craft_cards(
                conn,
                genre_ids=None if strict_combo else (list(want_genres) or None),
                combo_id=strict_combo or None,
                status='approved',
                limit=120,
            )
        except sqlite3.Error:
            candidates = []
    else:
        candidates = []

    if strict_combo:
        if not candidates:
            return []
    elif not candidates:
        # Legacy fallback to in-memory curated cards ONLY when combo_id is not set
        candidates = []
        for c in BUILTIN_EXPRESSION_CARDS:
            gtags = set(canonical_types(list(c.get('genre_tags') or ()))) if c.get('genre_tags') else set()
            excl = set(canonical_types(list(c.get('excluded_genres') or ()))) if c.get('excluded_genres') else set()
            if want_genres:
                if excl & want_genres:
                    continue
                if gtags and not (gtags & want_genres):
                    continue
            candidates.append({
                **c,
                'category_name': (EXPRESSION_CATEGORY_MAP.get(c['category']) or {}).get('name', c['category']),
                'source_kind': 'curated',
            })

    personas, slots = _detect_scene_persona_and_slots(scene_body or {}, char_cards or [])

    scored: list[tuple[int, dict[str, Any]]] = []
    for card in candidates:
        score = int(card.get('priority') or 50)
        # Prefer user-promoted / reverse-probe cards over generic curated defaults
        if card.get('source_kind') in ('reverse_probe', 'manual'):
            score += 22
        card_genres = set(card.get('genre_tags') or ())
        if want_genres and (card_genres & want_genres):
            score += 18
        card_personas = set(card.get('persona_tags') or ())
        persona_hits = len(card_personas & personas)
        if persona_hits:
            score += 14 * min(2, persona_hits)
        elif '通用' in card_personas:
            score += 4
        card_slots = set(card.get('scene_slots') or ())
        slot_hits = len(card_slots & slots)
        if slot_hits:
            score += 10 * min(2, slot_hits)
        scored.append((score, card))

    scored.sort(key=lambda kv: (-kv[0], kv[1].get('id', '')))

    # Enforce category diversity: pick at most 1 card per category in the top 2–3 selection
    picked: list[dict[str, Any]] = []
    used_cats: set[str] = set()
    for _sc, card in scored:
        cat = str(card.get('category') or '')
        if cat in used_cats:
            continue
        used_cats.add(cat)
        picked.append(card)
        if len(picked) >= max(1, min(4, int(limit))):
            break
    return picked
