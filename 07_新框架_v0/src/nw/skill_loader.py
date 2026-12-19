# -*- coding: utf-8 -*-
"""3-Layer Skill Package Loader, Multi-Genre Step-Slice Router & Integrity Auditor.

Layer 1 (`skills/step01_*` .. `step06_*`):
  6 genre-agnostic core step Skills — pure cross-genre novel craft (protagonist presence,
  character arc, old-world experience baseline, causal pacing, anti-fluff, natural openings).
  NEVER binds any single novel genre.

Layer 2 (`skills/genres/*`):
  15 multi-step Genre Skills — each contains 4 step-sliced production methods
  (`步骤 1–2`, `步骤 3–4`, `步骤 5`, `步骤 6`). Supports Primary + optional Secondary
  multi-genre blending so EVERY step adapts to the book's actual genre(s) with ZERO
  cross-genre contamination.

Layer 3 (`skills/addons/*`):
  4 orthogonal situational Addon Skills (`pov_switch`, `solo_mind_and_aftermath`,
  `cognitive_shock_and_anomaly`, `high_stakes_confrontation`) — mounted ONLY when a
  chapter's actual events trigger them.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_ROOT = REPO_ROOT / 'skills'
MATERIALS_ROOT = REPO_ROOT / 'workspace' / 'materials_by_step'

CORE_SKILL_IDS: tuple[str, ...] = (
    'step01_outline',
    'step02_world_cast',
    'step03_volume',
    'step04_chapter_card',
    'step05_draft_prose',
    'step06_review_update',
)

GENRE_SKILL_IDS: tuple[str, ...] = (
    'mortal_xianxia',
    'fantasy_progression',
    'wuxia_jianghu',
    'ancient_intrigue',
    'historical_statecraft',
    'farming_infrastructure',
    'urban_business',
    'urban_superpower',
    'suspense_mystery',
    'weird_rules_horror',
    'modern_romance',
    'apocalypse_survival',
    'light_comedy_entertainment',
    'scifi_game_esports',
    'era_slice_of_life',
)

ADDON_SKILL_IDS: tuple[str, ...] = (
    'pov_switch',
    'solo_mind_and_aftermath',
    'cognitive_shock_and_anomaly',
    'high_stakes_confrontation',
)

STEP_TO_SKILL_ID: dict[str, str] = {
    'step1': 'step01_outline',
    '1': 'step01_outline',
    '1a': 'step01_outline',
    '1b': 'step01_outline',
    'book_outline': 'step01_outline',
    'step2': 'step02_world_cast',
    '2': 'step02_world_cast',
    '2a': 'step02_world_cast',
    '2b': 'step02_world_cast',
    '2c': 'step02_world_cast',
    'story_cards': 'step02_world_cast',
    'step3': 'step03_volume',
    '3': 'step03_volume',
    '3a': 'step03_volume',
    '3b': 'step03_volume',
    '3c': 'step03_volume',
    'volume_outline': 'step03_volume',
    'step4': 'step04_chapter_card',
    '4': 'step04_chapter_card',
    '4a': 'step04_chapter_card',
    '4b': 'step04_chapter_card',
    'chapter_card': 'step04_chapter_card',
    'step5': 'step05_draft_prose',
    '5': 'step05_draft_prose',
    '5a': 'step05_draft_prose',
    'draft_chapter': 'step05_draft_prose',
    'step6': 'step06_review_update',
    '6': 'step06_review_update',
    '6a': 'step06_review_update',
    '6b': 'step06_review_update',
    'review_and_update': 'step06_review_update',
}

STEP_TO_GENRE_SECTION: dict[str, str] = {
    'step1': '步骤 1–2',
    'step01_outline': '步骤 1–2',
    'step2': '步骤 1–2',
    'step02_world_cast': '步骤 1–2',
    'step3': '步骤 3–4',
    'step03_volume': '步骤 3–4',
    'step4': '步骤 3–4',
    'step04_chapter_card': '步骤 3–4',
    'step5': '步骤 5',
    'step05_draft_prose': '步骤 5',
    'step6': '步骤 6',
    'step06_review_update': '步骤 6',
}

REQUIRED_GENRE_SECTIONS: tuple[str, ...] = (
    '步骤 1–2',
    '步骤 3–4',
    '步骤 5',
    '步骤 6',
)

# Narrow story-example tokens that must NEVER contaminate generic fixed step skills
FORBIDDEN_NARROW_EXAMPLE_TOKENS: tuple[str, ...] = (
    '磨石棚', '青云石', '青灰水锈', '阴沉楠', '修船', '喝粥', '放茶杯', '按剑柄', '每章4个场景',
)

# Single-genre lock-in tokens that must NEVER leak into the 6 genre-agnostic core step skills
FORBIDDEN_CORE_GENRE_BIND_TOKENS: tuple[str, ...] = (
    '筑基', '灵根', '渡劫', '宗妇', '壁咚', '丧尸', '机甲', '电竞战队', '供销社',
)


def _resolve_skill_dir(skill_or_step: str, skills_root: Path | None = None) -> Path:
    root = Path(skills_root) if skills_root else SKILLS_ROOT
    key = str(skill_or_step or '').strip().lower()
    mapped = STEP_TO_SKILL_ID.get(key, str(skill_or_step or '').strip())
    for candidate in (root / mapped, root / 'genres' / mapped, root / 'addons' / mapped):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError(f'Skill package not found: {skill_or_step} under {root}')


def _extract_core_rules(markdown_text: str) -> list[str]:
    """Extract numbered core principles cleanly from a SKILL.md document."""
    rules: list[str] = []
    for raw_line in str(markdown_text or '').splitlines():
        line = raw_line.strip()
        if re.match(r'^\d+\.\s+\*\*', line):
            rules.append(line.replace('**', ''))
    return rules


def _extract_markdown_sections(markdown_text: str) -> dict[str, str]:
    """Parse `## <heading>` sections from a SKILL.md document."""
    sections: dict[str, list[str]] = {}
    cur_head = ''
    for raw_line in str(markdown_text or '').splitlines():
        m = re.match(r'^##\s+(.+?)\s*$', raw_line.strip())
        if m:
            cur_head = m.group(1).strip()
            sections[cur_head] = []
        elif cur_head:
            sections[cur_head].append(raw_line)
    return {k: '\n'.join(v).strip() for k, v in sections.items()}


def load_skill(skill_or_step: str, *, skills_root: Path | None = None) -> dict[str, Any]:
    """Load a single Skill package (`SKILL.md` + `manifest.json`) with parsed metadata."""
    sdir = _resolve_skill_dir(skill_or_step, skills_root=skills_root)
    skill_md = sdir / 'SKILL.md'
    manifest_json = sdir / 'manifest.json'
    if not skill_md.is_file():
        raise FileNotFoundError(f'Missing SKILL.md in {sdir}')
    if not manifest_json.is_file():
        raise FileNotFoundError(f'Missing manifest.json in {sdir}')
    content = skill_md.read_text(encoding='utf-8').strip()
    manifest = json.loads(manifest_json.read_text(encoding='utf-8'))
    return {
        'skill_id': str(manifest.get('skill_id') or sdir.name),
        'path': str(sdir),
        'manifest': manifest,
        'content': content,
        'core_rules': _extract_core_rules(content),
        'sections': _extract_markdown_sections(content),
    }


@lru_cache(maxsize=64)
def _cached_load_skill_default(skill_or_step: str) -> dict[str, Any]:
    return load_skill(skill_or_step)


def clear_skill_cache() -> None:
    _cached_load_skill_default.cache_clear()


def _get_skill(skill_or_step: str, skills_root: Path | None = None) -> dict[str, Any]:
    return _cached_load_skill_default(skill_or_step) if skills_root is None else load_skill(skill_or_step, skills_root=skills_root)


def list_genre_skill_ids(*, skills_root: Path | None = None) -> tuple[str, ...]:
    root = Path(skills_root) if skills_root else SKILLS_ROOT
    gdir = root / 'genres'
    if not gdir.is_dir():
        return ()
    found = sorted(p.name for p in gdir.iterdir() if p.is_dir() and (p / 'manifest.json').is_file())
    # Preserve canonical ordering for known IDs, append any custom user-added genre skills cleanly
    ordered = [gid for gid in GENRE_SKILL_IDS if gid in found]
    ordered.extend(gid for gid in found if gid not in ordered)
    return tuple(ordered)


def resolve_genre_skills(
    *,
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    paradigm_id: str = '',
    brief_text: str = '',
    skills_root: Path | None = None,
) -> tuple[str | None, tuple[str, ...]]:
    """Deterministically resolve `(primary_genre_skill_id, secondary_genre_skill_ids)` for a book.

    Returns `(None, ())` if no genre signals exist at all (never silently forces a single genre!).
    When a book explicitly blends two distinct genres (e.g., `凡人修仙 + 轻喜`, `古言宅斗 + 悬疑探案`),
    returns `(primary, (secondary,))` so multi-genre production blends cleanly without cross-leakage.
    """
    cp = combo_profile if isinstance(combo_profile, dict) else {}
    ch = str(cp.get('channel') or '').strip().lower()
    main_at = str(cp.get('main_type') or '').strip().upper()
    sub_ats = {str(x).strip().upper() for x in (cp.get('sub_types') or ()) if str(x).strip()}
    tropes = {str(x).strip().upper() for x in (cp.get('tropes') or ()) if str(x).strip()}
    gset = {str(g).strip().upper() for g in (genre_ids or ()) if str(g).strip()}
    # The fine-grained catalog and the original skills use different aliases.
    if 'GENRE_XIANDAI_YANQING' in gset or 'AT_XIANDAI_YQ' in {main_at, *sub_ats}:
        gset.add('GENRE_YANQING')
    if 'GENRE_DIANJING' in gset:
        gset.add('GENRE_YOUXI')
    pid = str(paradigm_id or '').strip().upper()
    btxt = str(brief_text or '').strip()

    if not (main_at or sub_ats or tropes or gset or pid or btxt):
        return (None, ())

    scores: list[tuple[float, str]] = []
    for gid in list_genre_skill_ids(skills_root=skills_root):
        pkg = _get_skill(gid, skills_root=skills_root)
        mf = pkg['manifest']
        m_atoms = {str(x).upper() for x in (mf.get('match_atoms') or ())}
        m_tropes = {str(x).upper() for x in (mf.get('match_tropes') or ())}
        m_genres = {str(x).upper() for x in (mf.get('match_genres') or ())}
        m_pids = {str(x).upper() for x in (mf.get('match_paradigms') or ())}
        m_kws = [str(x) for x in (mf.get('match_keywords') or ()) if str(x)]

        sc = 0.0
        if main_at and main_at in m_atoms:
            sc += 8.0
        if sub_ats & m_atoms:
            sc += 4.5 * len(sub_ats & m_atoms)
        if tropes & m_tropes:
            sc += 3.5 * len(tropes & m_tropes)
        if gset & m_genres:
            sc += 4.0 * len(gset & m_genres)
        if pid and pid in m_pids:
            sc += 3.0
        if btxt:
            from nw.narrative_paradigms import _has_positive_kw
            kw_hits = sum(1 for kw in m_kws if _has_positive_kw(btxt, kw))
            sc += min(6.0, kw_hits * 2.2)

        # Channel disambiguation (female ancient -> ancient_intrigue; female urban -> modern_romance)
        if ch == 'female':
            if gid == 'ancient_intrigue' and ({'AT_GUDAI', 'AT_LISHI', 'AT_JIAGOU'} & (sub_ats | ({main_at} if main_at else set())) or 'GENRE_LISHI' in gset or 'GENRE_GUDAI' in gset):
                sc += 3.5
            elif gid == 'modern_romance' and ({'AT_DUSHI', 'AT_XIAOYUAN', 'AT_HAOMEN'} & (sub_ats | ({main_at} if main_at else set())) or 'GENRE_DUSHI' in gset):
                sc += 3.5
        elif ch == 'male':
            if gid == 'historical_statecraft' and main_at in ('AT_LISHI', 'AT_GUDAI'):
                sc += 2.0
            elif gid == 'urban_business' and main_at == 'AT_DUSHI' and not (tropes & {'TR_XITONG', 'TR_TIANFU', 'TR_GAOWU', 'TR_LINGQI'}):
                sc += 1.5

        if sc > 0.0:
            scores.append((sc, gid))

    if not scores:
        return (None, ())
    scores.sort(key=lambda x: (-x[0], x[1]))
    if 'AT_GAOWU' in {main_at, *sub_ats} and main_at in ('AT_DUSHI', 'AT_GAOWU'):
        # The business skill shares the 都市 parent, but an urban martial story
        # does not acquire a business plot by default.
        ranked = [(sc, gid) for sc, gid in scores if gid == 'urban_superpower']
        if ranked:
            scores = ranked + [(sc, gid) for sc, gid in scores if gid not in ('urban_superpower', 'fantasy_progression')
                               and (gid != 'urban_business' or 'TR_SHANGZHAN' in tropes)]
    primary_score, primary_gid = scores[0]
    secondary: list[str] = []
    for sc, gid in scores[1:]:
        # Mount at most 1 secondary genre when it has genuinely strong secondary signal (multi-genre blend!)
        if sc >= 4.0 and sc >= primary_score * 0.30:
            secondary.append(gid)
            break
    return (primary_gid, tuple(secondary))


def extract_genre_step_slice(
    genre_skill_id: str,
    step_or_skill: str,
    *,
    skills_root: Path | None = None,
) -> str:
    """Return ONLY the step-specific production method slice from a Genre Skill."""
    pkg = _get_skill(genre_skill_id, skills_root=skills_root)
    key = str(step_or_skill or '').strip().lower()
    norm_step = STEP_TO_SKILL_ID.get(key, key)
    sec_prefix = STEP_TO_GENRE_SECTION.get(norm_step) or STEP_TO_GENRE_SECTION.get(key) or '步骤 5'
    for heading, body in pkg['sections'].items():
        if heading.startswith(sec_prefix):
            return body.strip()
    return ''


def render_genre_skill_block(
    step_or_skill: str,
    *,
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    paradigm_id: str = '',
    brief_text: str = '',
    explicit_genre_skills: tuple[str, ...] | list[str] | None = None,
    compact: bool = False,
    skills_root: Path | None = None,
) -> tuple[str, list[str]]:
    """Render ONLY the matching Genre Skill slice(s) for the current step.

    Returns `(rendered_text, mounted_genre_skill_ids)`.
    """
    if explicit_genre_skills:
        gids = [str(x).strip() for x in explicit_genre_skills if str(x).strip()]
        primary = gids[0] if gids else None
        secondary = tuple(gids[1:2])
    else:
        primary, secondary = resolve_genre_skills(
            combo_profile=combo_profile,
            genre_ids=genre_ids,
            paradigm_id=paradigm_id,
            brief_text=brief_text,
            skills_root=skills_root,
        )
    if not primary:
        return ('', [])

    mounted = [primary, *secondary]
    p_pkg = _get_skill(primary, skills_root=skills_root)
    p_name = str(p_pkg['manifest'].get('display_name') or primary)
    p_slice = extract_genre_step_slice(primary, step_or_skill, skills_root=skills_root)
    if not p_slice:
        return ('', [])

    if compact:
        lines = [f'【本书题材制法·{p_name}】{p_slice}']
        for sec_id in secondary:
            s_pkg = _get_skill(sec_id, skills_root=skills_root)
            s_name = str(s_pkg['manifest'].get('display_name') or sec_id)
            s_slice = extract_genre_step_slice(sec_id, step_or_skill, skills_root=skills_root)
            if s_slice:
                first_sent = s_slice.split('。', 1)[0].strip()
                lines.append(f'【副题材融合·{s_name}】{first_sent}。')
        return ('\n'.join(lines), mounted)

    lines = [
        f'## 本书题材专属制法 · {p_name}（`genres/{primary}`）',
        p_slice,
    ]
    for sec_id in secondary:
        s_pkg = _get_skill(sec_id, skills_root=skills_root)
        s_name = str(s_pkg['manifest'].get('display_name') or sec_id)
        s_slice = extract_genre_step_slice(sec_id, step_or_skill, skills_root=skills_root)
        if s_slice:
            lines.append(f'\n### 副题材融合参考 · {s_name}（`genres/{sec_id}`，以主题材为底、自然融味不串戏）')
            lines.append(s_slice)
    return ('\n'.join(lines), mounted)


def detect_situational_addons(
    scene_data: dict[str, Any] | None = None,
    *,
    include_pov: bool = False,
) -> list[str]:
    """Select ONLY the situational Addon Skills genuinely triggered by the current chapter's events."""
    addons: list[str] = []
    if include_pov:
        addons.append('pov_switch')
    if not isinstance(scene_data, dict) or not scene_data:
        return addons

    blob_parts: list[str] = []
    for k in (
        'title', 'synopsis', 'chapter_causal_spine', 'solo_thinking_and_prep',
        'value_contrast_and_setup_chain', 'obstacle_and_reversal', 'goal', 'conflict',
        'chapter_payoff', 'ending_hook',
    ):
        v = scene_data.get(k)
        if isinstance(v, str) and v.strip():
            blob_parts.append(v.strip())
    for sc in (scene_data.get('chapter_script') or ()):
        if isinstance(sc, dict):
            for sk in ('where', 'action_and_natural_turn', 'scene_turn', 'outcome', 'summary', 'events'):
                sv = sc.get(sk)
                if isinstance(sv, str) and sv.strip():
                    blob_parts.append(sv.strip())
    blob = ' '.join(blob_parts)
    if not blob:
        return addons

    # Reuse cleaned runtime_craft_knowledge situational triggers when available
    matched_tags: set[str] = set()
    try:
        from nw.runtime_craft_knowledge import select_situational_craft
        res = select_situational_craft(blob)
        if isinstance(res, dict):
            for k in (res.get('matched_situations') or res.get('active_situations') or ()):
                matched_tags.add(str(k))
    except Exception:
        pass

    if (
        str(scene_data.get('solo_thinking_and_prep') or scene_data.get('protagonist_solo_space') or '').strip()
        or any(k in blob for k in ('独处', '独写', '离家', '告别', '散场', '夜宿', '独自', '独行', '试错', '实验', '推演', '炼制', '暗手', '盘点', '复盘', '自修', '练功', '喘息', '盘算', '暗自', '余波', '受挫后'))
        or any('solo' in t or 'aftermath' in t or '独处' in t or '离别' in t for t in matched_tags)
    ):
        addons.append('solo_mind_and_aftermath')

    if (
        any(k in blob for k in ('第一次见', '从未见过', '异象', '反常', '对不上号', '规矩突变', '惊变', '盘问', '违背常理', '诡异', '超常', '大派'))
        or any('anomaly' in t or 'shock' in t or '反常' in t or '超常' in t for t in matched_tags)
    ):
        addons.append('cognitive_shock_and_anomaly')

    if (
        any(k in blob for k in ('对峙', '谈判', '对质', '斗法', '翻桌', '亮底牌', '考核', '试炼', '评标', '对赌', '当堂', '硬碰硬', '拼杀'))
        or any('confront' in t or 'duel' in t or '交锋' in t or '谈判' in t for t in matched_tags)
    ):
        addons.append('high_stakes_confrontation')

    # Keep addons focused (at most pov_switch + 2 situational addons so writer isn't overloaded)
    if len(addons) > 3:
        addons = addons[:3]
    return addons


def render_fixed_step_skill_block(
    step_or_skill: str,
    *,
    include_pov_addon: bool = False,
    addon_ids: list[str] | tuple[str, ...] | None = None,
    combo_profile: dict[str, Any] | None = None,
    genre_ids: list[str] | tuple[str, ...] | None = None,
    paradigm_id: str = '',
    brief_text: str = '',
    explicit_genre_skills: tuple[str, ...] | list[str] | None = None,
    compact: bool = False,
    skills_root: Path | None = None,
) -> str:
    """Render the complete 3-layer Skill block for a step:
    Layer 1 (Core Step Skill) + Layer 2 (Matching Genre Step Slice) + Layer 3 (Triggered Addons)."""
    pkg = _get_skill(step_or_skill, skills_root=skills_root)
    active_addons: list[str] = []
    if include_pov_addon:
        active_addons.append('pov_switch')
    for aid in (addon_ids or ()):
        if aid and aid not in active_addons:
            active_addons.append(aid)

    genre_txt, _ = render_genre_skill_block(
        step_or_skill,
        combo_profile=combo_profile,
        genre_ids=genre_ids,
        paradigm_id=paradigm_id,
        brief_text=brief_text,
        explicit_genre_skills=explicit_genre_skills,
        compact=compact,
        skills_root=skills_root,
    )

    if compact:
        rules = pkg['core_rules']
        sid = pkg['skill_id']
        lines = [f'【固定技能包·{sid}】'] + [f'- {r}' for r in rules]
        if genre_txt:
            lines.append(genre_txt)
        for aid in active_addons:
            addon = _get_skill(aid, skills_root=skills_root)
            lines.append(f'【挂载专项包·{aid}】')
            lines.extend(f'- {r}' for r in addon['core_rules'])
        return '\n'.join(lines)

    parts = [pkg['content']]
    if genre_txt:
        parts.append(genre_txt)
    for aid in active_addons:
        addon = _get_skill(aid, skills_root=skills_root)
        parts.append(addon['content'])
    return '\n\n'.join(parts)


def _clip_clean_zh(text: str, limit: int) -> str:
    s = str(text or '').strip()
    if len(s) <= limit:
        return s
    cut = s[:limit]
    for sep in ('。', '；', '，', '、', '：'):
        pos = cut.rfind(sep)
        if pos >= max(10, limit // 2):
            return cut[:pos].rstrip('，、；：')
    return cut


def list_optional_skills_catalog(*, skills_root: Path | None = None) -> str:
    """Compact on-demand optional Skill catalog for Step 4 so the MODEL chooses 0, 1, or multiple addons freely."""
    lines = ['【可选专项技能架（由第4步按本章需要自由点选写入 `selected_skills`，不需要可留空，绝不强制）】']
    for aid in ADDON_SKILL_IDS:
        try:
            pkg = _get_skill(aid, skills_root=skills_root)
        except FileNotFoundError:
            continue
        mf = pkg['manifest']
        nm = str(mf.get('name') or aid).replace('专项技能包·', '').replace('（按需挂载）', '')
        cond = str(mf.get('mount_condition') or '').strip()
        lines.append(f'- `{aid}`（{nm}）：{cond[:72]}')
    return '\n'.join(lines)


def resolve_model_selected_addons(
    scene_data: dict[str, Any] | None = None,
    *,
    include_pov: bool = False,
) -> list[str]:
    """Mount ONLY the optional addons explicitly chosen by the Step 4 model (`selected_skills` / `selected_addons`)
    plus `pov_switch` when POV/person switching is explicitly present. Never forces extra addons behind the model's back!"""
    addons: list[str] = []
    if include_pov:
        addons.append('pov_switch')
    if not isinstance(scene_data, dict):
        return addons
    raw = scene_data.get('selected_skills') or scene_data.get('selected_addons') or ()
    if isinstance(raw, str):
        raw = [x.strip() for x in re.split(r'[,，、\s]+', raw) if x.strip()]
    valid = set(ADDON_SKILL_IDS)
    for item in raw:
        aid = str(item or '').strip()
        if aid in valid and aid not in addons:
            addons.append(aid)
    return addons


def render_step5_compact_principles(*, skills_root: Path | None = None) -> str:
    """Ultra-lean single-line Step 5 core reminder distilled from slim `skills/step05_draft_prose/SKILL.md`."""
    pkg = _get_skill('step05_draft_prose', skills_root=skills_root)
    rules = pkg['core_rules']
    if not rules:
        return ''
    compact_bits: list[str] = []
    for r in rules[:3]:
        head_body = re.sub(r'^\d+\.\s*', '', r).strip()
        first_clause = head_body.split('；', 1)[0].split('。', 1)[0].strip()
        compact_bits.append(_clip_clean_zh(first_clause, 46))
    return '【第5步执笔心法】' + '；'.join(compact_bits) + '。'


def audit_step5_slimness(
    user_prompt: str,
    *,
    system_prompt: str = '',
    max_system_chars: int = 580,
    max_section4_chars: int = 640,
    max_total_chars: int = 3400,
) -> dict[str, Any]:
    """Permanent anti-bloat guardrail preventing Step 5A from ever inflating back into a heavy rule wall."""
    sys_len = len(str(system_prompt or ''))
    usr_text = str(user_prompt or '')
    sec4 = ''
    m = re.search(r'## 四、[^\n]*\n([\s\S]*?)(?=\n## [五六]、|\Z)', usr_text)
    if m:
        sec4 = m.group(1).strip()
    sec4_len = len(sec4)
    total_len = sys_len + len(usr_text)
    warnings: list[str] = []
    if sys_len > max_system_chars:
        warnings.append(f'Step 5A SYSTEM 偏胖（{sys_len} 字 > 建议上限 {max_system_chars} 字），易挤占写手对剧情的注意力。')
    if sec4_len > max_section4_chars:
        warnings.append(f'Step 5A 第四节技法区偏胖（{sec4_len} 字 > 建议上限 {max_section4_chars} 字），存在多层规则叠罗汉风险。')
    if total_len > max_total_chars:
        warnings.append(f'Step 5A 总简报偏长（{total_len} 字 > 建议上限 {max_total_chars} 字），请检查是否有未消化描写素材。')
    return {
        'passed': not warnings,
        'system_chars': sys_len,
        'section4_chars': sec4_len,
        'user_chars': len(usr_text),
        'total_chars': total_len,
        'warnings': warnings,
    }


def render_situational_addon_compact_hint(
    addon_ids: list[str] | tuple[str, ...],
    *,
    skills_root: Path | None = None,
) -> str:
    """Render a lean 1-line-per-addon cue for Step 5A Section 4 when situational addons trigger."""
    lines: list[str] = []
    for aid in addon_ids:
        if aid == 'pov_switch':
            continue  # handled by POV directive in Section 1
        try:
            pkg = _get_skill(aid, skills_root=skills_root)
        except FileNotFoundError:
            continue
        rules = pkg['core_rules']
        if not rules:
            continue
        first = _clip_clean_zh(re.sub(r'^\d+\.\s*', '', rules[0]).strip().split('。', 1)[0], 86)
        label = str(pkg['manifest'].get('name') or aid).replace('专项技能包·', '').replace('（按需挂载）', '')
        lines.append(f'【本场情境触发·{label}】{first}。')
    return '\n'.join(lines)


def audit_skill_packages(
    *,
    skills_root: Path | None = None,
    materials_root: Path | None = None,
) -> dict[str, Any]:
    """Deterministic integrity, anti-deletion, and anti-single-genre-lock audit across ALL 3 layers."""
    sroot = Path(skills_root) if skills_root else SKILLS_ROOT
    mroot = Path(materials_root) if materials_root else MATERIALS_ROOT
    issues: list[str] = []
    checked: list[dict[str, Any]] = []

    genre_ids = list_genre_skill_ids(skills_root=sroot)
    if len(genre_ids) < len(GENRE_SKILL_IDS):
        missing_g = [g for g in GENRE_SKILL_IDS if g not in genre_ids]
        issues.append(f'Missing genre skills: {missing_g}')

    all_ids: list[tuple[str, str]] = (
        [(sid, 'core') for sid in CORE_SKILL_IDS]
        + [(gid, 'genre') for gid in genre_ids]
        + [(aid, 'addon') for aid in ADDON_SKILL_IDS]
    )

    for sid, kind in all_ids:
        try:
            pkg = load_skill(sid, skills_root=sroot)
        except Exception as exc:
            issues.append(f'[{sid}] failed to load: {exc}')
            continue
        mf = pkg['manifest']
        txt = pkg['content']
        rules = pkg['core_rules']
        sections = pkg['sections']

        if kind in ('core', 'addon') and len(rules) < 3:
            issues.append(f'[{sid}] has only {len(rules)} core rules (expected >= 3; possible accidental deletion)')
        if kind == 'core':
            if not mf.get('genre_agnostic', False):
                issues.append(f'[{sid}] core skill manifest must declare genre_agnostic=true')
            for gtok in FORBIDDEN_CORE_GENRE_BIND_TOKENS:
                if gtok in txt:
                    issues.append(f'[{sid}] core skill contaminated with single-genre token "{gtok}"')
        if kind == 'genre':
            for req_sec in REQUIRED_GENRE_SECTIONS:
                if not any(h.startswith(req_sec) for h in sections):
                    issues.append(f'[{sid}] genre skill missing required step slice "{req_sec}"')

        for bad_tok in FORBIDDEN_NARROW_EXAMPLE_TOKENS:
            if bad_tok in txt:
                issues.append(f'[{sid}] contaminated with narrow story example token "{bad_tok}"')

        bound = mf.get('bound_materials') or []
        if not bound:
            issues.append(f'[{sid}] manifest missing bound_materials traceability list')
        missing_mats: list[str] = []
        for rel in bound:
            if not (mroot / rel).is_file():
                missing_mats.append(str(rel))
        if missing_mats:
            issues.append(f'[{sid}] bound_materials missing on disk: {missing_mats}')

        checked.append({
            'skill_id': sid,
            'kind': kind,
            'version': mf.get('version'),
            'rule_count': len(rules),
            'section_count': len(sections),
            'chars': len(txt),
            'bound_materials_count': len(bound),
        })

    return {
        'passed': not issues,
        'skills_count': len(checked),
        'checked_count': len(checked),
        'core_count': sum(1 for x in checked if x['kind'] == 'core'),
        'genre_count': sum(1 for x in checked if x['kind'] == 'genre'),
        'addon_count': sum(1 for x in checked if x['kind'] == 'addon'),
        'checked': checked,
        'issues': issues,
    }
