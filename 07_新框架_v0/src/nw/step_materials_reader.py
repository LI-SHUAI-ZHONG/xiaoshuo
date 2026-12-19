"""Two-stage recall reader over `materials_by_step/` with zero-omission fallback.

Stage 1 (Precision): Searches the current step's functional `.jsonl` files listed
in `<step_dir>/步骤读取清单.json`.
Stage 2 (Anti-omission fallback): If Stage 1 yields fewer than `limit` hits,
automatically falls back to `materials_by_step/_通用与跨步资料.jsonl` and (when
present) `SourceDesk` filtered by step profiles so ambiguous/cross-step items
are never missed.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
import re
from threading import Lock
from typing import Any

from nw.materials.step_organizer import (
    GENERAL_POOL_NAME,
    MANIFEST_NAME,
    RECONCILIATION_NAME,
    blocked_profiles_from_rules,
    is_allowed_writing_conversion,
    load_rules,
    material_input_stamp,
    organize_workspace_materials,
    writing_conversion_allowlist_from_rules,
)
from nw.selection import _keywords
from nw.task_models import content_sha256

_build_lock = Lock()

_LEGACY_NOISE_FILES = frozenset({'静态网络.txt', '动态网络.txt', '锚点网络.txt', '类型连接.txt'})
_LEGACY_NOISE_KEY_PREFIXES = (
    'CONFLICT_COMBO_', 'SCENE_COMBO_', 'HYBRID_', 'ADAPT_B_', 'ADAPT_', 'EXPRESSION_COMBO_',
    '126.', '板块87 ', '板块88 ', '板块89 ',
    'TDR_', 'MARKET_', 'SOURCE_', 'DYNAMIC_COMBO_',
    'AUDIENCE_', 'STYLE_', 'NARRATIVE_STRUCTURE_', 'STRUCTURE_',
)
_LEGACY_NOISE_EXCERPT_RE = re.compile(
    r'(?:经\s*\S+\s*关系连接|从静态绑定推导|来源字段、选型或核验合同|原位置只提供标题或不完整的语义结构'
    r'|在(?:设计|写作)阶段(?:规划|按)[^。；\n]{1,25}(?:应用方式和位置|规则逐条执行)|对朋友：自然运用|如不合格，重新审视|场景：执行“'
    r'|每章是否恰好4个场景|每章4个场景|本章4个场景的功能分配|场景3（高潮场景）篇幅是否大于场景1和场景2|规划师模式输出的4个场景节拍卡|4个场景正文'
    r'|1章推进3-4件事件|章节类型由结构位置决定，不由内容随意选择'
    r'|碎玉象征代价换成长|每用一次身体裂一次|将设计参数转化为动作)'
)
_LEGACY_ANCHOR_CODE_RE = re.compile(r'^(?:[A-Z]\d+\.\d+|C\d{4,})$')
_HIGH_CRAFT_KEY_PREFIXES = (
    '112.', '123.', '41.', '1.1', '1.2', '121.', '122.', '118.', '109.',
    '113.', '115.', '120.', '156.', '110.', '119.', '101.', '102.2', '103.3', '107.2', '124.2',
    '2.7', '3.1', '3.2', '3.3', '3.7', '24.2', '24.3', '39.8',
    '板块130', '板块50', '板块57', '板块60', '板块46', '板块61', '板块62',
    '板块67', '板块69', '板块70', '板块73', '板块74', '板块75', '板块76', '板块81',
    '板块147', '板块148', '板块149', '板块150', '板块158',
)
# Read-only in-memory neutral synthesis strictly for entries whose original text in 资料库.txt
# ended at a trailing colon without an 【指令】 body. Zero machine IDs, zero cliché templates.
_COLON_STUB_SYNTHESIS_MAP: dict[str, str] = {
    '2.7_角色价值': (
        '角色判断“什么更重要”的价值标尺（如看重实际后果、看重规矩秩序或看重切身情感），'
        '直接决定角色在面对利益冲突与艰难取舍时为何选此弃彼。'
    ),
    '3.1_角色欲望_马斯洛层级': (
        '角色按真实处境递进的不同层次渴望：生理生存、安全稳定、归属认可、尊重体面与自我实现；'
        '须随角色的出身、位置、年纪、阅历与当下所缺自然分化，不千人一面。'
    ),
    '3.2_角色执念': (
        '角色绝不轻易放手的深层信念或底线原则，比一时得失更本质，'
        '是角色在逆境中坚持抗争、反复权衡并推动人物弧光演变的根源。'
    ),
    '3.3_角色野心': (
        '角色锁定并主动追逐的具体阶段目标或更高位置（立足自身处境的具体奔头，而非空泛口号），'
        '自然牵动其争取机会、争夺稀缺资源与推动主线前进。'
    ),
    '3.4_角色责任': (
        '角色因身份、血缘、师承或承诺生出的内在义务感，'
        '在个人私利与肩头责任相撞时自然生出真实的人性挣扎与抉择。'
    ),
    '3.6_角色情绪管控': (
        '角色在高压、受挫或挑衅下收敛情绪、保持清醒判断的能力与限度，'
        '既有克制算计的冷静，也有被触及底线时的真实波动。'
    ),
    '3.7_角色喜好': (
        '角色当下的真实偏好与不屑厌恶（什么会吸引其注意、什么令其看轻或反感），'
        '自然决定角色进入现场先盯什么、独处时琢磨什么，以及人与人面对同一事物时的态度落差。'
    ),
    '板块67 认知过程': (
        '完整的五步认知链：感知（眼耳五感接收现场）→ 注意（捕捉反常细节并观察）→ 记忆（对照过往经验）'
        '→ 理解（修正对局势的判断）→ 决策（定下下一步做法）；主角独处或分离后也会自然顺着眼前实物与处境主动思索。'
    ),
    '板块70 意志品质': (
        '涵盖坚韧、坚定、执着、忍耐与胆量等意志维度：在疲惫、受挫或风险高压下撑住行动与审慎判断，'
        '与角色执念呼应，是塑造人物真实生命力的核心支柱。'
    ),
}
_POISONED_EXACT_KEYS = frozenset({
    '板块91 场景结构检查',
    '板块100 节奏与呼吸检查#资料库三 —— 改造完成',
})
_POISONED_MATERIAL_KEYS = frozenset({
    '板块91 场景结构检查#场景数量', '板块91 场景结构检查#场景篇幅', '板块91 场景结构检查#每章4场',
    '板块48 章节结构#场景分配规则', '板块48#场景分配规则',
    '板块61 节奏类型#节奏类型选择规则', '板块61#节奏类型选择规则',
})
# A source lookup may inspect these checks. They are not instructions for an
# author and must never be suggested by keyword scoring or a file-level hint.
_ARCHIVED_SCENE_CHECKS = frozenset({
    '板块91 场景结构检查#场景内部因果', '板块91 场景结构检查#场景结局不可逆',
})
_HOLLOW_STUB_RE = re.compile(r'^(?:列表|规则|方式|时机|(?:优先|限制|推荐|禁止)使用的[^。；，]+列表)。$')
_SUPERNATURAL_DOMAIN_IDS = frozenset({
    'GENRE_XUANHUAN', 'GENRE_XIANXIA', 'GENRE_QIHUAN', 'GENRE_WUXIA', 'GENRE_LINGYI',
    'GENRE_YOUXI', 'GENRE_ZHUTIAN', 'GENRE_ERCIYUAN', 'GENRE_MOSHI', 'GENRE_KONGBU',
    'AT_XUANHUAN', 'AT_XIANXIA', 'AT_QIHUAN', 'AT_WUXIA', 'AT_LINGYI', 'AT_YOUXI',
    'AT_ZHUTIAN', 'AT_ERCIYUAN', 'AT_MOSHI', 'AT_KONGBU', 'AT_GUDIAN_XX',
    'AT_YISHI', 'AT_DONGFANG_XH', 'AT_GAOWU', 'AT_XITONG', 'AT_KUAICHUAN',
})
_SCIFI_DOMAIN_IDS = frozenset({
    'GENRE_KEHUAN', 'GENRE_SAIBO', 'GENRE_MOSHI', 'GENRE_YOUXI', 'GENRE_ZHUTIAN',
    'AT_KEHUAN', 'AT_SAIBO', 'AT_MOSHI', 'AT_YOUXI', 'AT_ZHUTIAN', 'AT_XINGJI',
})
_SUPERNATURAL_MAT_RE = re.compile(
    r'(?:^1[0-8]\.\d+_|能量总量|能量纯度|能量运用|能量公式|能量转化|炼丹|炼器|阵法|御兽|召唤机制|灵力|魔力|灵根|渡劫|飞升|法宝|功法运转)'
)
_SCIFI_MAT_RE = re.compile(r'(?:机甲|人工智能|AI对抗|机器人|义体|黑客入侵|异常收容|星际跃迁|赛博)')
_AUDIT_ALLOWED_GENRES = frozenset({
    'GENRE_ZHIYE', 'GENRE_SHANGZHAN', 'GENRE_GUANCHANG', 'SUB_DUSHI_SHANGZHAN', 'SUB_DUSHI_ZHICHANG',
})
_AUDIT_BUREAUCRACY_NOISE_RE = re.compile(
    r'(?:验收指标|项目评审|复盘闭环|合规审查|财务核销|原账核对|台账验收|审批流转|绩效考核指标|审计台账)'
)


def _active_domain_tokens(
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> set[str]:
    tokens = {str(g).strip() for g in (genre_ids or ()) if str(g).strip()}
    if isinstance(combo_profile, dict):
        if mt := str(combo_profile.get('main_type') or '').strip():
            tokens.add(mt)
        for st in (combo_profile.get('sub_types') or ()):
            if str(st).strip():
                tokens.add(str(st).strip())
        for lt in (combo_profile.get('legacy_type_ids') or ()):
            if str(lt).strip():
                tokens.add(str(lt).strip())
    return tokens


def _is_purified_noise(
    row: dict[str, Any],
    *,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    source_query: str | None = None,
) -> bool:
    """Filter out legacy machine-graph edges, anchor code labels, old combo placeholders,
    and out-of-domain supernatural/sci-fi entries while keeping genuine writing principles."""
    path_str = str(row.get('path') or '').replace('\\', '/')
    src_name = path_str.rsplit('/', 1)[-1] if path_str else ''
    if src_name in _LEGACY_NOISE_FILES:
        return True
    if str(row.get('profile') or '').strip() == 'metadata':
        return True
    key = str(row.get('key') or '').strip()
    excerpt = str(row.get('excerpt') or row.get('meaning') or '').strip()
    from nw.operational_cards import is_quarantined_material_key
    from nw.whitelist_pack import is_cold_storage_material_key
    if is_cold_storage_material_key(key):
        # None tests the source itself. Retrieval supplies an exact title for
        # catalog inspection, or '' for automatic and author-facing requests.
        if source_query is not None and key != source_query:
            return True
        camera_definition = (key.startswith('板块60 镜头类型#')
                             and row.get('excerpt_basis') == 'source_definition_only')
        if not camera_definition and key not in _ARCHIVED_SCENE_CHECKS:
            return True
    if (
        is_quarantined_material_key(key)
        or key in _POISONED_EXACT_KEYS
        or key in _POISONED_MATERIAL_KEYS
        or any(key.startswith(pk + '#') for pk in _POISONED_MATERIAL_KEYS)
        or any(key.startswith(pfx) for pfx in _LEGACY_NOISE_KEY_PREFIXES)
    ):
        return True
    if _LEGACY_NOISE_EXCERPT_RE.search(excerpt):
        return True
    if not excerpt or (len(excerpt) <= 48 and excerpt.endswith(('：', ':'))):
        return True
    if _LEGACY_ANCHOR_CODE_RE.match(key):
        if key.startswith('C') and key[1:].isdigit():
            # A requested, readable reference is distinct from automatic recall
            # of a graph edge. Keep the source and domain filters on both paths.
            if key != source_query or row.get('profile') != 'dynamic_relation':
                return True
        if len(excerpt) <= 32 and '_' in excerpt:
            return True
    if len(excerpt) <= 24 and _HOLLOW_STUB_RE.fullmatch(excerpt):
        return True
    tokens = _active_domain_tokens(genre_ids, combo_profile)
    # When active genre_ids are specified, exclude unrelated `GENRE_*` / `SUB_*` / `SUBGENRE_*` identity cards
    if tokens and (key.startswith('GENRE_') or key.startswith('SUB_') or key.startswith('SUBGENRE_')) and key not in tokens:
        return True
    blob = f'{key} {excerpt}'
    if _AUDIT_BUREAUCRACY_NOISE_RE.search(blob) and not (tokens & _AUDIT_ALLOWED_GENRES):
        return True
    if tokens:
        if not (tokens & _SUPERNATURAL_DOMAIN_IDS) and _SUPERNATURAL_MAT_RE.search(blob):
            return True
        if not (tokens & _SCIFI_DOMAIN_IDS) and _SCIFI_MAT_RE.search(blob):
            return True
    return False


def _current(root: Path, workspace: Path, rules: dict) -> bool:
    try:
        report = json.loads((root / RECONCILIATION_NAME).read_text(encoding='utf-8'))
        if (report['policy'] != rules['policy'] or report['rules_sha256'] != content_sha256(rules)
                or report.get('material_inputs') != material_input_stamp(workspace)
                or not report['zero_loss_verified'] or not report['purity_audit']['all_passed']
                or not (root / GENERAL_POOL_NAME).is_file()):
            return False
        for step in rules['steps']:
            directory = root / step['dir_name']
            manifest = json.loads((directory / MANIFEST_NAME).read_text(encoding='utf-8'))
            if (manifest.get('step_id') != step['step_id'] or manifest.get('policy') != rules['policy']
                    or manifest.get('usage_rules') != step['usage_rules']
                    or [entry['filename'] for entry in manifest['functional_files']]
                    != [entry['filename'] for entry in step['functional_files']]
                    or not all((directory / entry['filename']).is_file() for entry in step['functional_files'])):
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def ensure_step_materials(workspace: Path, *, test_mode: bool = False) -> Path | None:
    """Return the material files generated from the current rules and input catalog."""
    out_root = workspace / 'materials_by_step'
    rules = load_rules()
    with _build_lock:
        if _current(out_root, workspace, rules):
            return out_root
        if not (workspace / 'materials' / 'catalog.db').is_file():
            return None
        organize_workspace_materials(workspace, out_root, test_mode=test_mode)
        if not _current(out_root, workspace, rules):
            raise ValueError('生成的六步资料清单与当前规则不一致')
        return out_root


def read_step_manifest(workspace: Path, step_id: str, *, test_mode: bool = False) -> dict[str, Any] | None:
    rules = load_rules()
    step = next((step for step in rules['steps'] if step['step_id'] == step_id), None)
    if step is None:
        return None
    root = ensure_step_materials(workspace, test_mode=test_mode)
    return json.loads((root / step['dir_name'] / MANIFEST_NAME).read_text(encoding='utf-8')) if root else None


def step_usage_rules(step_id: str) -> list[str]:
    step = next((row for row in load_rules()['steps'] if row['step_id'] == step_id), None)
    return list(step['usage_rules']) if step else []


def step_reading_prompt(step_id: str) -> str:
    rules = step_usage_rules(step_id)
    return '\n本步资料说明\n' + '\n'.join(rules) if rules else ''


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except ValueError:
            continue
    return rows


def _load_raw_instruction_index(source_path_str: str) -> dict[str, str]:
    return _raw_instruction_source(source_path_str)[0]


@lru_cache(maxsize=4)
def _raw_instruction_source(source_path_str: str) -> tuple[dict[str, str], set[str]]:
    """Read-only in-memory index of `【定义】/【指令】/【写作指令】/【设计指令】` from `资料库.txt`
    to hydrate BOTH colon-stubbed JSONL entries AND the 352 placeholder-stubbed `板块N` master
    sections (`原位置只提供标题或不完整的语义结构`) without modifying any read-only material files."""
    p = Path(source_path_str)
    if not p.is_file():
        return {}, set()
    try:
        raw = p.read_text(encoding='utf-8')
    except OSError:
        return {}, set()
    index: dict[str, str] = {}
    definition_only: set[str] = set()
    _tmpl_noise = re.compile(
        r'(?:在(?:设计|写作)阶段(?:规划|按)[^。；\n]{1,25}(?:应用方式和位置|规则逐条执行)|对朋友：自然运用|如不合格，重新审视)'
    )
    # A material may have a numbered heading, or a named child under a 板块
    # heading. Every Markdown heading ends the previous entry's source text.
    key_re = re.compile(
        r'(?m)^(?:(?P<level>#{1,6})[ \t]+(?P<title>[^\r\n]+)|'
        r'(?:\*{2})?(?P<numbered>\d{1,3}\.\d{1,2}[ \t_]+[^\r\n*]{1,45}|'
        r'板块\d+[ \t]+[^\r\n*]{1,45})\*{0,2})[ \t]*\r?$'
    )
    matches = list(key_re.finditer(raw))
    parent = ''
    parent_level = 0
    children: dict[str, list[str]] = {}
    for i, m in enumerate(matches):
        k = (m['title'] or m['numbered']).strip().strip('*').strip()
        level = len(m['level'] or '')
        if parent and level and level <= parent_level:
            parent = ''
        child = ''
        if re.fullmatch(r'板块\d+[ \t]+.+', k):
            parent, parent_level = k, level
        elif not re.match(r'^\d{1,3}\.\d{1,2}[ \t_]+', k):
            if not parent or level != parent_level + 1:
                continue
            child = k
            k = f'{parent}#{child}'
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        block = raw[start:end]
        parts: list[str] = []
        definition = ''
        for sec in ('【定义】', '【指令】', '【设计指令】', '【写作指令】', '【判定标准】', '【调用条件】'):
            if sec in ('【判定标准】', '【调用条件】') and len(parts) >= 2:
                continue
            sm = re.search(rf'{re.escape(sec)}\s*\r?\n?(.*?)(?=\r?\n【|\r?\n---|\Z)', block, re.DOTALL)
            if not sm:
                continue
            body = sm.group(1).strip()
            if not body or body in ('无', '无。', 'None'):
                continue
            if (_tmpl_noise.search(body) or '是否在文中得到体现' in body or '输入：已有故事任务' in body
                    or (sec == '【调用条件】' and body.startswith('需要在写作中运用') and body.endswith('技法时调用'))):
                continue
            body = body.replace(r'\*', '').replace(r'\-', '-').replace('**', '')
            body = re.sub(r'\s+', ' ', body).strip()
            if sec == '【定义】':
                definition = body
            if body and body not in parts:
                parts.append(body)
        # Also extract bold-markdown sections (`**定义**：` / `**设计指令**：`) used across 板块101-125
        if not parts:
            for bsec in ('**定义**：', '**定义**:', '**设计指令**：', '**设计指令**:'):
                sm = re.search(rf'{re.escape(bsec)}\s*(.*?)(?=\r?\n\*\*|\r?\n-\s*\*\*|\r?\n---|\Z)', block, re.DOTALL)
                if not sm:
                    continue
                body = sm.group(1).strip()
                if not body or _tmpl_noise.search(body):
                    continue
                body = body.replace(r'\*', '').replace(r'\-', '-').replace('**', '')
                body = re.sub(r'\s+', ' ', body).strip()
                if bsec.startswith('**定义**'):
                    definition = body
                if body and body not in parts:
                    parts.append(body)
        if not parts:
            continue
        joined = '；'.join(parts)
        if k not in index or len(joined) > len(index[k]):
            index[k] = joined
            if joined == definition:
                definition_only.add(k)
            else:
                definition_only.discard(k)
        if child:
            if not _is_purified_noise({'key': k, 'excerpt': joined}):
                children.setdefault(parent, []).append(child)
            continue
        # Also alias `156.5 动作审美` <-> `156.5_动作审美`
        sm_sub = re.match(r'^(\d{1,3}\.\d{1,2})[\s_]+(.+)$', k)
        if sm_sub:
            sub_alias = f'{sm_sub.group(1)}_{sm_sub.group(2).strip()}'
            if sub_alias not in index or len(joined) > len(index[sub_alias]):
                index[sub_alias] = joined
        # Also alias `板块141 未知性与探索性` -> `141_未知性与探索性` and `板块141`
        bm = re.match(r'^板块(\d+)\s+(.+)$', k)
        if bm:
            num, title = bm.group(1), bm.group(2).strip()
            for alias in (f'{num}_{title}', f'板块{num}'):
                if alias not in index or len(joined) > len(index[alias]):
                    index[alias] = joined
    # Some sections are only containers. Represent the parent as a labelled
    # overview when requested, without treating its first child as its meaning.
    for k, entries in children.items():
        if k not in index:
            index[k] = '本板块子项：' + '、'.join(entries) + '。'
    return index, definition_only


def _find_raw_source_file(workspace: Path) -> str:
    candidates = [
        workspace.parent.parent / '02_原版资料' / '原始资料' / '资料库.txt',
        Path(__file__).resolve().parents[3] / '02_原版资料' / '原始资料' / '资料库.txt',
    ]
    for cand in candidates:
        try:
            if cand.is_file():
                return str(cand)
        except OSError:
            continue
    return ''


def _hydrate_colon_stub_row(row: dict[str, Any], raw_src: str) -> dict[str, Any]:
    """Rescue BOTH colon-truncated core rules (`7.2_…`, `2.7_…`) AND the 352 placeholder-stubbed
    master sections (`原位置只提供标题或不完整的语义结构`, e.g. `板块141/144/145/147/148/149/150/152/153/118`)
    in memory using read-only `资料库.txt` before purification runs."""
    if not raw_src:
        return row
    ex = str(row.get('excerpt') or row.get('meaning') or '').strip()
    is_colon_stub = bool(ex and len(ex) <= 48 and ex.endswith(('：', ':')))
    is_placeholder_stub = bool('原位置只提供标题或不完整的语义结构' in ex)
    key = str(row.get('key') or '').strip()
    if not key or not (is_colon_stub or is_placeholder_stub or len(ex) <= 28):
        return row
    source_name = str(row.get('path') or '').replace('\\', '/').rsplit('/', 1)[-1]
    if source_name and source_name != '资料库.txt':
        return row
    index, definitions = _raw_instruction_source(raw_src)
    extra = index.get(key, '')
    if extra and not (len(extra) <= 60 and extra.endswith(('：', ':'))):
        if '#' not in key and extra.startswith('本板块子项：'):
            return {**row, 'excerpt': extra, 'excerpt_basis': 'source_child_headings'}
        if not ex or is_placeholder_stub or is_colon_stub or extra.startswith(ex) or ('#' not in key and ex in extra):
            cand = {**row, 'excerpt': extra}
            if key in definitions and len(extra) <= 28:
                cand['excerpt_basis'] = 'source_definition_only'
            return cand
    # Only these exact, previously curated entries have a synthetic fallback.
    if is_colon_stub and key in _COLON_STUB_SYNTHESIS_MAP:
        return {**row, 'excerpt': _COLON_STUB_SYNTHESIS_MAP[key], 'excerpt_basis': 'curated_fallback'}
    return row


def _score_row(row: dict[str, Any], q_fold: str, words: set[str], *, boost: int = 0, purify: bool = False) -> int:
    key = str(row.get('key') or '')
    excerpt = str(row.get('excerpt') or row.get('meaning') or '')
    score = boost
    if q_fold and q_fold in key.casefold():
        score += 50
    elif q_fold and len(q_fold) <= 40 and q_fold in excerpt.casefold():
        score += 20
    if words:
        score += len(words & _keywords([key])) * 8
        score += len(words & _keywords([excerpt])) * 3
    if purify and row.get('excerpt_basis') != 'source_definition_only' and any(key.startswith(pfx) for pfx in _HIGH_CRAFT_KEY_PREFIXES):
        score += 12
    return score


_SYNTHETIC_EXAMPLE_POLLUTION_RE = re.compile(
    r'(?:\*{0,2}示例\*{0,2}[：:].*?(?:《碎玉诀》|碎玉|韩立)[^。\n]*。?|\([^()]*碎玉[^()]*\)|（[^（）]*碎玉[^（）]*）)'
)


def _clean_text(text: str, max_chars: int = 360, *, purify: bool = False) -> str:
    cleaned = re.sub(r'\s+', ' ', str(text or '')).strip()
    if purify and ('碎玉' in cleaned or '《碎玉诀》' in cleaned):
        cleaned = _SYNTHETIC_EXAMPLE_POLLUTION_RE.sub('', cleaned)
        cleaned = re.sub(r'\s{2,}', ' ', cleaned).strip()
    return cleaned[:max_chars] + ('…' if len(cleaned) > max_chars else '')


# These unpinned catalog entries also reach the writer through ordinary lookup.
# Their author notes retain the underlying technique without treating a source
# exercise, numeric quota, or a generated design template as a book requirement.
_AUTHOR_CRAFT_NOTES = {
    '106.1_全篇语言风格统一': '跨章比较叙述者的句式、措辞和叙述距离是否仍属于这本书；人物说话可以各有声口。',
    '板块55 语言风格#语言风格锚点': '用本书已经写定的叙述片段对照措辞、句式与语气的连续性。',
    '145_五节点链条': '事件前后脱节时，检查人物为什么这样选、行动改变了什么。',
    '148_观察·细节·做法': '【防误用】只写主角正在办事时撞眼、立刻改变下一步做法的那 1 个关键细节，绝不停下来做法医式静态验物。',
    '板块148 观察·细节·做法': '【防误用】只写主角正在办事时撞眼、立刻改变下一步做法的那 1 个关键细节，绝不停下来做法医式静态验物。',
    '149_权衡·判断·立场': '压力越大权衡越短；面对两难时简短点出取舍底线，立刻落到具体动手做法上，不写静态心理长报告。',
    '159.2_行动中思想描写': '【防误用】边做边想——主角的判断与改主意紧贴手上正在办的事和迎面阻力，绝不停在原地端详不重要道具。',
    '板块52 感官描写': '【防误用】感官不是停下来闻药粉、看油斑的静态展品描写，而是主角拿东西直接动手办事、遇阻或出异变那一瞬撞上来的结果反馈，用来立刻逼出下一步动作！',
    '板块52 感官描写#五感规则': '【废除机械配额】绝不硬凑“每章至少3种感官”；感官只在主角行动受阻、发现危机或心神受击的瞬间自然撞出，普通道具不静物描写。',
    '板块84 资源交互': '【防误用】普通道具或材料收下就直接指挥主角拿去办事、加工或应对，写“拿去干什么、出了什么变故”，绝不死扣道具外观成色墨迹给读者看。',
    '板块83 环境交互': '【防误用】环境只在直接阻拦、逼迫或被主角利用（如借地势/借水汽/死线天色）以及短句定场时出笔，不写脱离行动的独立空景垫句。',
    '113.2_叙事速度': '【防误用】主角自己的时间花在“拿东西动手→遇阻→边做边想变招”的实事推进上：既不用“次日清晨”一刀阉割，也不拿无关道具静态描写耗时间。',
    '113.4_叙事时间与故事时间的关系': '【防误用】真正承载风险、试错、博弈或蓄压的场次保持等时实时推进（行动推着时间走）；无变化赶路与重复劳作才概要略过。',
    '116.6_信息释放时机控制': '【防误用】过往经历与伏笔只在决策或异变最需要的那一刻轻巧融进当下行动/对话一两句，绝不每碰一件事就暂停现场插播一段“去年某月…”回忆小作文。',
    '110.2_氛围与角色情绪的映射': '【防误用】氛围直接裹进主角办事的体感与局势压迫里（如炉火发躁、死线逼近），不写脱离人物行动的风景空句。',
    '121.23_配角的标志性特征': '【防误用】人物外貌穿戴只在能瞬间暴露立场反差或牵动后续伏笔时借一眼扫过落一笔，无功能衣饰全省。',
    '板块53 叙述距离#距离变化规则': '【废除机械配额】绝不硬凑“每章至少2种距离”；按主角此刻是在大局推进、动手交互还是临场应变自然伸缩。',
    '板块56 对话目的': '【情境取用】先明确说话人此刻图什么（施压/试探/通风报信/拉拢/熟人闲聊），L3 剧情人物直说直办，仅 L1/L2 有顾忌时藏潜台词。',
    '111.1_核心象征物': '【自研进阶 N1】长篇按需立 1 个核心承载实物/意象，让它随命运自然三阶演化（早期机会→中期负担→终章选择），不强迫每章刷存在感。',
    '112.8_结尾与开篇呼应': '【自研进阶 N2】全书终局须不可逆，并与开篇形成闭环、镜像或命运转化。',
    '118.1_系统化记录每个行动累积的代价': '【自研进阶 N3】重大破局与抉择的代价不会凭空蒸发，会累积、叠加、缓释并在后文追溯；轻松小推进不硬凑代价。',
    '117.2_预期错位': '【自研进阶 N10】高级反转来自前期信息分配造成的预期/立场错位，靠一处实证延迟解码拼出新真相。',
    '122.17_推进的不可逆性量化检查': '【自研进阶 N4】若下章开篇能轻易撤销本章变化，就是伪推进；真正推进必须留下不可逆局面位移。',
    '123.15_爆款的“值得等待”设计': '【自研进阶 N5】强钩子之后，下一章开篇前 3 句迅速接住上章尾钩激活读者记忆，不断追读气口。',
    '119.2_微小选择认同': '【自研进阶 N16】在具体小选择里显出主角底线与品格，自然建立读者认同。',
    '119.5_脆弱时刻认同': '【自研进阶 N16】主角真正力不从心或情绪强撑藏不住时，允许真实身体本能与克制脆感顶出感染力。',
    '119.6_成长轨迹认同': '【自研进阶 N16】通过同类处境里前后不同的选择与气度，让读者亲眼看见成长。',
    '120.7_视角切换后的读者重置成本': '【自研进阶 N13】确需切换视角时，切后 3 句内完成“谁/在哪/干什么”定位，单视角书绝不乱切。',
    '板块54 语言质感轮换': '【自研进阶 N15】紧戏切近距离短句密集动词，松戏拉远舒展长句，文字随节奏自然换挡，不套机械百分比。',
    '板块49 句子控制': '【自研进阶 N15】句式长短随行动缓急和情绪呼吸自然起伏，彻底废除固定百分比指标。',
    '127.10_设计转化为动作描写的操作规则': '【情境取用】暗流试探、克制情绪或露破绽时，精准落一两笔细微动作与动作习惯变化极出彩；寻常过渡直叙更顺时就利落直叙。',
    '122.8_推进与冲突的绑定': '已有阻碍左右人物行动时，让读者看清它造成的变化。',
    '122.9_推进与代价的绑定': '人物有实际取舍时，交代会影响后来决定的所得与所失。',
    '板块50 词汇控制': '【情境取用】寻常动作顺口利落、贴合本题材质感，关键画面、冲突与情绪落点用精准动词与有质感的实词出灵气，既不堆砌生僻词也不写成干瘪口水话。',
    '板块50 词汇控制#精确动词': '关键发力、试探或转折落点用准一个能看见物理结果或心境变化的精确动词，寻常过渡保持自然顺畅。',
    '板块50 词汇控制#通用动词限制使用': '普通动词（走、看、说、拿、放）准确顺口时自然保留；仅在动作本身承载情绪、谨慎、试探或异常发现时再细化动作细节。',
    '板块57 对话技术#潜台词设计': '【情境取用】人物确有顾忌、隐情、立场博弈或试探时留出潜台词与言外之意；熟人相处、直脾气快语或痛快拍板时直说即可。',
    '板块57 对话技术#非直接回答': '仅在不便交底、暗中套话或避重就轻时岔开话题或反问；普通问答与痛快拍板直接给准话。',
    '板块57 对话技术#非台词元素': '【情境取用】暗流试探、隐忍克制、话外有音时，可用一两笔停顿、眼神或手部细微动作托出心理反差；话赶话争执或熟人拌嘴时走连续纯对白快拍，不每句打卡式硬塞小动作。',
    '127.12_设计转化的篇幅控制': '【情境取用】主角独自试错、推演、守候蓄压或面对重大变化时放慢写透（给足主角自己的实时时间，绝不拿“次日清晨”硬跳过）；纯赶路与无变化日常才一句滑过。',
    '127.13_设计转化中的信息释放层级控制': '信息顺着人物亲眼所见、过往经历、旧事伏笔与现场交谈自然带出，不退到旁白写说明书，也不硬凑故弄玄虚的隐喻。',
}

# In these entries the original includes source-specific quotas, an exercise,
# or a prescribed relationship arc. Other references keep their source examples.
_SCOPED_CRAFT_KEYS = frozenset({
    '24.2_资源价值层级', '141_未知性与探索性', '1.1_主角', '144_配角级别出场分类',
    '147_他人视角与人格锚点', '5.6_权力不对称', '5.7_信息不对称',
    '121.9_配角独立行动线', '121.14_配角关系的演变节奏', '150_人性博弈', '153_对立关系设计',
    '43.1_资源争夺', '43.8_预期反转', '102.2_演变必须有过程', '118.1_系统化记录每个行动累积的代价',
    '119.6_成长轨迹认同', '113.2_叙事速度', '113.4_叙事时间与故事时间的关系',
    '116.6_信息释放时机控制', '110.2_氛围与角色情绪的映射', '148_观察·细节·做法', '板块148 观察·细节·做法',
    '149_权衡·判断·立场', '159.2_行动中思想描写', '板块52 感官描写', '板块52 感官描写#五感规则',
    '板块84 资源交互', '板块83 环境交互', '板块53 叙述距离#距离变化规则', '板块56 对话目的',
    '121.21_配角的密度控制', '122.12_日常场景中的微型推进器', '152_方法策略与手段套路',
    '127.9_设计转化为对话的操作规则', '119.7_读者与角色的距离控制', '121.23_配角的标志性特征',
    '156.1_用词审美', '板块50 词汇控制', '板块50 词汇控制#精确动词', '板块50 词汇控制#通用动词限制使用',
    '板块57 对话技术#潜台词设计', '板块57 对话技术#非直接回答', '板块57 对话技术#非台词元素',
    '127.12_设计转化的篇幅控制', '127.13_设计转化中的信息释放层级控制', '127.14_设计转化中的节奏控制',
})


def _author_reference(row: dict[str, str], step_id: str, max_chars: int) -> dict[str, str]:
    """Project a retrieved identity into an author note. Catalog queries keep their source text."""
    from nw.narrative_paradigms import STEP_EXPLICIT_MATERIAL_SPECS

    key = row['key']
    # A numbered master section can also occur under its full Markdown heading.
    canonical = re.sub(r'^板块(\d+)\s+([^#]+)$', r'\1_\2', key)
    shared = _AUTHOR_CRAFT_NOTES.get(key) or _AUTHOR_CRAFT_NOTES.get(canonical)
    if not shared and canonical not in _SCOPED_CRAFT_KEYS:
        return row
    note = row.get('use_for') or shared
    if not note:
        substeps = {
            'book_outline': ('1A', '1B'), 'story_cards': ('2A', '2B', '2C'),
            'volume_outline': ('3A', '3B'), 'chapter_card': ('4A', '4B'), 'draft_chapter': ('5B',),
        }
        scope = substeps.get(step_id, ())
        for substep in (*scope, *(s for s in STEP_EXPLICIT_MATERIAL_SPECS if s not in scope)):
            # A fuzzy search hit keeps its exact identity; a child never borrows
            # the note of a parent or another identically numbered heading.
            for title, application in STEP_EXPLICIT_MATERIAL_SPECS[substep]:
                if title in (key, canonical) or (title.endswith('_') and canonical.startswith(title)):
                    note = application
                    break
            if note:
                break
    if not note:
        return row
    return {**row, 'excerpt': _clean_text(note, max_chars), 'excerpt_basis': 'author_application'}


def retrieve_step_materials(
    workspace: Path,
    step_id: str,
    query_text: str,
    *,
    functional_hint: str = '',
    exclude_filenames: set[str] | frozenset[str] | tuple[str, ...] = (),
    limit: int = 4,
    max_chars: int = 360,
    test_mode: bool = False,
    purify: bool = True,
    for_author: bool = False,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Two-stage recall: Step functional files -> General fallback pool -> SourceDesk.

    When `purify=True`, filters out legacy machine-graph / anchor-code / old-combo noise
    and isolates supernatural/sci-fi entries by genre/combo domain so LLMs receive ONLY
    genuine universal writing principles from `资料库.txt`.
    """
    q_clean = str(query_text or '').strip()
    q_fold = q_clean.casefold()
    named_request = limit > 0 and bool(re.fullmatch(
        r'(?:板块\d+\s+[^#]+(?:#[^#]+)?|\d+(?:\.\d+)?_[^#]+)', q_clean))
    relationship = bool(re.fullmatch(r'C\d{4,}', q_clean))
    if relationship:
        from nw.materials.world_prerequisites import SPECS
        if step_id != 'review_and_update' or limit < 1 or for_author or q_clean not in SPECS:
            return []
        named_request = True
    source_query = q_clean if named_request and not for_author else ''
    words = _keywords([q_clean, functional_hint]) if (q_clean or functional_hint) else set()
    hint_fold = (functional_hint or '').strip().casefold()
    excluded_fnames = set(exclude_filenames or ())
    combo_active = bool(purify and isinstance(combo_profile, dict) and combo_profile.get('id'))
    if combo_active:
        excluded_fnames.add('多类型组合与冲突.jsonl')
    rules = load_rules()
    step = next((step for step in rules['steps'] if step['step_id'] == step_id), None)
    if step is None:
        raise ValueError('未知的六步资料步骤：' + step_id)
    allowed_profiles = {profile for file in step['functional_files'] if file['filename'] not in excluded_fnames
                        for profile in file['profiles']}
    blocked = blocked_profiles_from_rules(rules)
    conv_allow = writing_conversion_allowlist_from_rules(rules)
    excluded_profiles = {profile for file in step['functional_files'] if file['filename'] in excluded_fnames
                         for profile in file['profiles']} - allowed_profiles
    known_profiles = {profile for spec in rules['steps'] for file in spec['functional_files']
                      for profile in file['profiles']}

    picked: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    seen_sec_nums: set[str] = set()
    major_chapter_counts: dict[str, int] = {}

    manifest = read_step_manifest(workspace, step_id, test_mode=test_mode)
    root = workspace / 'materials_by_step' if manifest else None
    raw_src_file = _find_raw_source_file(workspace) if purify else ''

    # ── Stage 1: Current step's functional files (respecting retrieval_order + balanced per-file coverage) ──
    if root is not None and manifest is not None:
        step_dir = root / manifest['dir_name']
        scored_by_file: list[tuple[int, str, list[tuple[int, int, str, str, dict[str, Any]]]]] = []
        ordered_files = sorted(
            manifest.get('functional_files') or [],
            key=lambda f: int(f.get('retrieval_order', 99)),
        )
        for fspec in ordered_files:
            fname = fspec['filename']
            if fname in excluded_fnames:
                continue
            ftitle = str(fspec.get('title') or fname)
            r_order = int(fspec.get('retrieval_order', 99))
            hint_boost = 15 if (hint_fold and (hint_fold in fname.casefold() or hint_fold in ftitle.casefold())) else 0
            file_hits: list[tuple[int, int, str, str, dict[str, Any]]] = []
            f_profiles = set(fspec['profiles'])
            for row in _read_jsonl(step_dir / fname):
                r_prof = str(row.get('profile') or '')
                r_key = str(row.get('key') or '')
                if relationship and (r_prof != 'dynamic_relation' or r_key != q_clean):
                    continue
                if r_prof not in f_profiles:
                    continue
                if r_prof in blocked and not is_allowed_writing_conversion(step_id, r_prof, r_key, conv_allow):
                    continue
                # In combo mode, skip coarse legacy GENRE_* definitions inside 题材类型与读者承诺 while preserving 板块132 (brief)
                if combo_active and fname == '题材类型与读者承诺.jsonl' and r_prof == 'type_identity':
                    continue
                if purify:
                    row = _hydrate_colon_stub_row(row, raw_src_file)
                    if _is_purified_noise(row, genre_ids=genre_ids, combo_profile=combo_profile, source_query=source_query):
                        continue
                sc = _score_row(row, q_fold, words, boost=hint_boost, purify=purify)
                if sc > 0 or (not q_clean and hint_boost > 0):
                    file_hits.append((-sc, r_order, str(row.get('id') or r_key), ftitle, row))
            if file_hits:
                file_hits.sort(key=lambda item: (item[0], item[1], item[2]))
                scored_by_file.append((r_order, ftitle, file_hits))

        def _try_pick(ident: str, ftitle: str, row: dict[str, Any]) -> bool:
            key = str(row.get('key') or ident).strip()
            norm_key = key.casefold()
            if not key or ident in seen_ids or norm_key in seen_keys:
                return False
            if purify:
                m_sec = re.match(r'^(\d+\.\d+)_', key)
                if m_sec:
                    sec_num = m_sec.group(1)
                    if sec_num in seen_sec_nums:
                        return False
                    major = sec_num.split('.', 1)[0]
                    # Avoid a single huge numbered section (like 121.* or 125.*) monopolizing all slots
                    # unless querying 板块127 directly or tiny limits.
                    if major != '127' and limit >= 4 and major_chapter_counts.get(major, 0) >= 2:
                        return False
            excerpt = _clean_text(row.get('excerpt') or row.get('meaning') or '', max_chars, purify=purify)
            if not excerpt:
                return False
            seen_ids.add(ident)
            seen_keys.add(norm_key)
            if purify:
                m_sec = re.match(r'^(\d+\.\d+)_', key)
                if m_sec:
                    seen_sec_nums.add(m_sec.group(1))
                    major = m_sec.group(1).split('.', 1)[0]
                    major_chapter_counts[major] = major_chapter_counts.get(major, 0) + 1
            picked.append({
                'id': ident,
                'key': key,
                'profile': str(row.get('profile') or ''),
                'source_file': f'{manifest["dir_name"]}/{ftitle}',
                'stage': 'step_functional',
                'excerpt': excerpt,
                **({'excerpt_basis': row['excerpt_basis']} if 'excerpt_basis' in row else {}),
            })
            return True

        # A caller naming a specific entry gets that eligible entry first.
        if named_request:
            for _, _, hits in scored_by_file:
                for _, _, ident, ftitle, row in hits:
                    if str(row.get('key') or '').strip().casefold() == q_fold:
                        _try_pick(ident, ftitle, row)

        # Round 1 (Balanced coverage): when querying a whole step without a single-file hint,
        # guarantee the top hit from each matching functional file before filling remaining slots by score.
        if not hint_fold and limit >= 2 and len(scored_by_file) >= 2:
            for _r_ord, ftitle, fhits in scored_by_file:
                if len(picked) >= limit:
                    break
                for _, _, ident, ft, row in fhits:
                    if _try_pick(ident, ft, row):
                        break

        # Round 2 (Global top score): fill remaining slots across all functional files by score.
        all_scored = [item for _, _, fhits in scored_by_file for item in fhits]
        all_scored.sort(key=lambda item: (item[0], item[1], item[2]))
        for _, _, ident, ftitle, row in all_scored:
            if len(picked) >= limit:
                break
            _try_pick(ident, ftitle, row)

    if relationship and picked:
        return picked

    # ── Stage 2A: General cross-step fallback pool (anti-omission, never leaks blocked profiles) ──
    seek_named_in_general = named_request and q_fold not in seen_keys
    if root is not None and (len(picked) < limit or seek_named_in_general):
        pool_path = root / GENERAL_POOL_NAME
        scored_pool: list[tuple[int, str, dict[str, Any]]] = []
        for row in _read_jsonl(pool_path):
            ident = str(row.get('id') or row.get('key') or '')
            r_key = str(row.get('key') or ident)
            pr = str(row.get('profile') or '')
            if relationship and (pr != 'dynamic_relation' or r_key != q_clean):
                continue
            if len(picked) >= limit and r_key.strip().casefold() != q_fold:
                continue
            if (ident in seen_ids or r_key.strip().casefold() in seen_keys
                    or (pr in blocked and not is_allowed_writing_conversion(step_id, pr, r_key, conv_allow))
                    or pr in excluded_profiles
                    or (pr in known_profiles and pr not in allowed_profiles)):
                continue
            if purify:
                row = _hydrate_colon_stub_row(row, raw_src_file)
                if _is_purified_noise(row, genre_ids=genre_ids, combo_profile=combo_profile, source_query=source_query):
                    continue
            sc = _score_row(row, q_fold, words, purify=purify)
            if sc > 0:
                scored_pool.append((-sc, ident, row))
        scored_pool.sort(key=lambda item: (
            named_request and str(item[2].get('key') or '').strip().casefold() != q_fold, item[0], item[1]))
        for _, ident, row in scored_pool:
            key = str(row.get('key') or ident).strip()
            exact = named_request and key.casefold() == q_fold
            if len(picked) >= limit and not exact:
                break
            if key.casefold() in seen_keys:
                continue
            excerpt = _clean_text(row.get('excerpt') or row.get('meaning') or '', max_chars, purify=purify)
            if not excerpt:
                continue
            seen_ids.add(ident)
            seen_keys.add(key.casefold())
            entry = {
                'id': ident,
                'key': key,
                'profile': str(row.get('profile') or ''),
                'source_file': GENERAL_POOL_NAME,
                'stage': 'general_fallback',
                'excerpt': excerpt,
                **({'excerpt_basis': row['excerpt_basis']} if 'excerpt_basis' in row else {}),
            }
            if exact:
                picked.insert(0, entry)
                del picked[limit:]
            else:
                picked.append(entry)

    if relationship:
        return picked

    # ── Stage 2B: Direct SourceDesk fallback with step profile filtering ──
    if len(picked) < limit and q_clean and root is not None and allowed_profiles and (workspace / 'materials' / 'catalog.db').is_file():
        try:
            from nw.materials.work_catalog import SourceDesk
            desk = SourceDesk(workspace, test_mode=test_mode)
            res = desk.search(q_clean, cursor=0, limit=max(limit * 2, 8), profiles=allowed_profiles - blocked)
            items = res.get('items') or []
            for row in items:
                if len(picked) >= limit:
                    break
                ident = str(row.get('id') or '')
                if (not ident or ident in seen_ids or row.get('profile') not in allowed_profiles - blocked
                        or row.get('state') not in ('design_ready', 'reference')):
                    continue
                try:
                    full = desk.read(ident)
                except ValueError:
                    continue
                key = str(row.get('key') or ident).strip()
                if key.casefold() in seen_keys:
                    continue
                raw_text = full.get('original_text') or row.get('meaning') or ''
                if purify:
                    source = {**row, 'path': (full.get('source') or {}).get('path') or ''}
                    candidate = _hydrate_colon_stub_row(source, raw_src_file)
                    if _is_purified_noise(candidate, genre_ids=genre_ids, combo_profile=combo_profile, source_query=source_query):
                        continue
                    raw_text = candidate.get('excerpt') or raw_text
                excerpt = _clean_text(raw_text, max_chars, purify=purify)
                if not excerpt:
                    continue
                seen_ids.add(ident)
                seen_keys.add(key.casefold())
                picked.append({
                    'id': ident,
                    'key': key,
                    'profile': str(row.get('profile') or ''),
                    'source_file': 'catalog.db',
                    'stage': 'desk_fallback',
                    'excerpt': excerpt,
                    **({'excerpt_basis': candidate['excerpt_basis']} if purify and 'excerpt_basis' in candidate else {}),
                })
        except (OSError, ValueError):
            pass

    return [_author_reference(row, step_id, max_chars) for row in picked] if for_author else picked


def material_directory(workspace: Path) -> dict[str, dict]:
    root = ensure_step_materials(workspace)
    if root is None:
        return {}
    return _material_directory(root, (root / RECONCILIATION_NAME).stat().st_mtime_ns)


@lru_cache(maxsize=4)
def _material_directory(root: Path, manifest_generation: int) -> dict[str, dict]:
    rules = load_rules()
    blocked = blocked_profiles_from_rules(rules)
    entries: dict[str, dict] = {}
    for step in rules['steps']:
        for file in step['functional_files']:
            path = root / step['dir_name'] / file['filename']
            for row in _read_jsonl(path):
                if row['profile'] in blocked:
                    continue
                item = entries.setdefault(row['id'], {**row, 'files_by_step': {}})
                item['files_by_step'].setdefault(step['step_id'], []).append(file['title'])
    for row in _read_jsonl(root / GENERAL_POOL_NAME):
        if row['profile'] not in blocked:
            entries.setdefault(row['id'], {**row, 'files_by_step': {}})
    return entries


def step_reading_summary(workspace: Path, step_id: str, *, test_mode: bool = False) -> list[dict[str, Any]]:
    """Return the readable list of functional files available to this step."""
    manifest = read_step_manifest(workspace, step_id, test_mode=test_mode)
    if manifest:
        return [
            {'filename': f['filename'], 'title': f['title'], 'description': f['description'], 'item_count': f['item_count']}
            for f in manifest.get('functional_files') or []
        ]
    try:
        rules = load_rules()
        step = next((s for s in rules['steps'] if s['step_id'] == step_id), None)
        if step:
            return [
                {'filename': f['filename'], 'title': f['title'], 'description': f['description'], 'item_count': 0}
                for f in step.get('functional_files') or []
            ]
    except Exception:
        pass
    return []


def retrieve_explicit_materials(
    workspace: Path,
    step_id: str,
    key_specs: list[tuple[str, str]] | tuple[tuple[str, str], ...],
    *,
    max_chars: int = 360,
    test_mode: bool = False,
    purify: bool = True,
    for_author: bool = False,
) -> list[dict[str, str]]:
    """Deterministically pull specific gold-craft entries by key prefix and pair each with
    an explicit usage directive (`use_for`), checking the step's functional files and general pool."""
    root = workspace / 'materials_by_step'
    if not root.is_dir() or not key_specs:
        return []
    manifest = read_step_manifest(workspace, step_id, test_mode=test_mode)
    candidate_files: list[Path] = []
    if manifest:
        step_dir = root / manifest['dir_name']
        for fspec in manifest.get('functional_files') or ():
            p = step_dir / fspec['filename']
            if p.is_file():
                candidate_files.append(p)
    rows_cache: list[dict[str, Any]] = []
    for fp in candidate_files:
        rows_cache.extend(_read_jsonl(fp))

    gen_pool = root / GENERAL_POOL_NAME
    general_rows = _read_jsonl(gen_pool)
    sibling_cache: list[dict[str, Any]] | None = None

    raw_src_file = _find_raw_source_file(workspace) if purify else ''

    def _find_in(pool: list[dict[str, Any]], exact: str) -> dict[str, Any] | None:
        for row in pool:
            if row.get('key') != exact:
                continue
            cand = _hydrate_colon_stub_row(row, raw_src_file) if purify else row
            if not _is_purified_noise(cand, source_query='' if for_author else exact):
                return cand
        return None

    out: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for prefix, use_for in key_specs:
        pfx = str(prefix or '').strip()
        if not pfx or pfx in seen_keys or ' / ' in pfx:
            continue
        matched = _find_in(rows_cache, pfx) or _find_in(general_rows, pfx)
        if matched is None:
            if sibling_cache is None:
                sibling_cache = []
                cand_set = {p.resolve() for p in [*candidate_files, gen_pool]}
                for fp in sorted(root.rglob('*.jsonl')):
                    if fp.resolve() not in cand_set:
                        sibling_cache.extend(_read_jsonl(fp))
            matched = _find_in(sibling_cache, pfx)
            # Existing callers also request a section number (`板块67`), a
            # numbered entry (`124.2`, `112.4_`), or its unique title prefix.
            # A named #child is always an exact identity, never a prefix.
            pools = (rows_cache, general_rows, sibling_cache)
            if (matched is None and re.fullmatch(r'(?:板块\d+|\d+\.\d+(?:_[^#]*)?)', pfx)
                    and not any(row.get('key') == pfx for pool in pools for row in pool)):
                if pfx.startswith('板块'):
                    prefix = pfx + ' '
                elif '_' not in pfx:
                    prefix = pfx + '_'
                else:
                    prefix = pfx
                for pool in pools:
                    keys = {rk for row in pool if (rk := str(row.get('key') or '')).startswith(prefix)
                            and '#' not in rk and ' / ' not in rk}
                    if not keys:
                        continue
                    if len(keys) > 1 and raw_src_file:
                        keys.intersection_update(_load_raw_instruction_index(raw_src_file))
                    if len(keys) == 1:
                        (rk,) = keys
                        matched = _find_in(pool, rk)
                    break
        if matched is not None:
            rk = str(matched.get('key') or '').strip()
            if rk in seen_keys:
                continue
            seen_keys.add(rk)
            out.append({
                'key': rk,
                'excerpt': _clean_text(matched.get('excerpt') or matched.get('meaning') or '', max_chars, purify=True),
                'use_for': str(use_for or '').strip(),
                **({'excerpt_basis': matched['excerpt_basis']} if 'excerpt_basis' in matched else {}),
            })
    return [_author_reference(row, step_id, max_chars) for row in out] if for_author else out
