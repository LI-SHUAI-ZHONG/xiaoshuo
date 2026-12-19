"""Project length preferences shared by the wizard and frozen design tasks."""
import json
import re
from typing import Mapping

from nw.task_models import canonical

WORD_FIELDS = ('target_words', 'chapter_target_words', 'scene_target_words')
LENGTH_FIELDS = (*WORD_FIELDS, 'chapter_count', 'volume_count', 'word_tolerance_pct', 'length_mode')
LEGACY_QUOTAS = ('chapter_count', 'chapter_target_words', 'scene_target_words', 'word_tolerance_pct')
CHAPTER_MIN_WORDS, CHAPTER_MAX_WORDS = 2000, 2500
MICRO_SHORT_MIN_WORDS, MICRO_SHORT_MAX_WORDS = 5_000, 30_000
MICRO_SHORT_DEFAULT_WORDS = 15_000
MICRO_SHORT_CHAPTER_MIN, MICRO_SHORT_CHAPTER_MAX = 1_500, 3_500
# At a midpoint the larger tier starts. The outside tiers extend half of their adjacent gap.
_TIER_RANGES = {
    300_000: (200_000, 399_999),
    500_000: (400_000, 749_999),
    1_000_000: (750_000, 1_249_999),
    1_500_000: (1_250_000, 1_749_999),
    2_000_000: (1_750_000, 2_250_000),
}
WORD_TIERS = tuple(_TIER_RANGES)
BRIEF_LENGTH = '\n\n立项参数：\n'


def book_word_range(target: int) -> tuple[int, int]:
    """Inclusive accepted manuscript interval for a selectable tier."""
    if type(target) is not int or target not in _TIER_RANGES:
        raise ValueError('全书篇幅请选择 30 万、50 万、100 万、150 万或 200 万字档')
    return _TIER_RANGES[target]


def nearest_word_tier(actual_words: int) -> int | None:
    return next((tier for tier, (low, high) in _TIER_RANGES.items()
                 if low <= actual_words <= high), None)


def validate_length_mode(values: Mapping) -> None:
    mode = values.get('length_mode')
    if mode == 'tiered':
        if values.get('target_words') is not None:
            book_word_range(values['target_words'])
        if any(values.get(k) is not None for k in LEGACY_QUOTAS):
            raise ValueError('档位篇幅按每章 2000–2500 字自然收束，章数由剧情决定，请移除旧的固定配额')
    elif mode == 'micro_short':
        tw = values.get('target_words')
        if tw is not None and not (MICRO_SHORT_MIN_WORDS <= tw <= MICRO_SHORT_MAX_WORDS):
            raise ValueError(f'短篇快变现模式目标总字数须在 {MICRO_SHORT_MIN_WORDS}–{MICRO_SHORT_MAX_WORDS} 字之间（适配知乎盐言 / 番茄短故事）')
        cc = values.get('chapter_count')
        if cc is not None and not (3 <= cc <= 15):
            raise ValueError('短篇快变现模式节数建议在 3–15 节之间')


def length_fields(values: Mapping) -> dict:
    return {key: values[key] for key in LENGTH_FIELDS if values.get(key) is not None}


def parse_length_changes(raw: dict) -> dict:
    changes = {}
    for key in LENGTH_FIELDS:
        if key not in raw:
            continue
        value = raw[key]
        if key == 'length_mode':
            if value not in ('tiered', 'micro_short'):
                raise ValueError('无效的篇幅模式')
            changes[key] = value
            continue
        if value is None or value == '':
            changes[key] = None
            continue
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            value = int(value)
        lower, upper = (0, 99) if key == 'word_tolerance_pct' else (1, 10_000_000)
        if type(value) is not int or not lower <= value <= upper:
            raise ValueError(f'无效的篇幅设置 {key}，须为 {lower} 至 {upper} 之间的整数')
        changes[key] = value
    validate_length_mode(changes)
    return changes


def saved_brief_length(text: str) -> dict:
    """Recover the optional fields stored by earlier Studio wizards."""
    _, separator, tail = text.rpartition(BRIEF_LENGTH)
    if not separator:
        return {}
    try:
        raw = json.loads(tail)
    except ValueError:
        return {}
    return length_fields(parse_length_changes(raw)) if isinstance(raw, dict) else {}


def effective_brief_text(text: str, policy: dict | None) -> str:
    if policy is None:
        return text
    prefix, separator, tail = text.rpartition(BRIEF_LENGTH)
    if separator:
        try:
            old = json.loads(tail)
        except ValueError:
            old = None
        if isinstance(old, dict) and set(old) <= set(LENGTH_FIELDS):
            text = prefix
    return text + BRIEF_LENGTH + canonical(length_fields(policy))


def resolve_chapter_word_budget(
    prefs: Mapping | None = None,
    *,
    target_words: int | None = None,
    length_mode: str = '',
) -> dict[str, int | str]:
    """Use the same chapter bounds as manuscript completion for a tiered project."""
    p = prefs if isinstance(prefs, Mapping) else {}
    lp = p.get('length_preferences') if isinstance(p.get('length_preferences'), Mapping) else {}
    mode = str(length_mode or p.get('length_mode') or lp.get('length_mode') or '').strip().lower()
    if mode == 'tiered':
        return {
            'min_words': CHAPTER_MIN_WORDS,
            'target_min': CHAPTER_MIN_WORDS,
            'target_max': CHAPTER_MAX_WORDS,
            'avg_words': (CHAPTER_MIN_WORDS + CHAPTER_MAX_WORDS) // 2,
            'max_words': CHAPTER_MAX_WORDS,
            'label': f'{CHAPTER_MIN_WORDS:,}–{CHAPTER_MAX_WORDS:,} 字',
        }
    tw_raw = target_words if target_words is not None else (p.get('target_words') or lp.get('target_words'))
    tw = int(tw_raw) if isinstance(tw_raw, (int, float)) and int(tw_raw) > 0 else None
    tc_raw = p.get('chapter_count') or p.get('target_chapters') or lp.get('chapter_count') or lp.get('target_chapters')
    tc = int(tc_raw) if isinstance(tc_raw, (int, float)) and int(tc_raw) > 0 else None
    ch_target_raw = p.get('chapter_target_words') or lp.get('chapter_target_words')
    ch_target = int(ch_target_raw) if isinstance(ch_target_raw, (int, float)) and int(ch_target_raw) > 0 else None
    if ch_target is None and tw is not None and tc is not None:
        ch_target = max(800, round(tw / tc / 100) * 100)

    if ch_target is not None:
        lo = max(800, round(ch_target * 0.8 / 100) * 100)
        hi = max(lo + 400, round(ch_target * 1.2 / 100) * 100)
        hard_max = max(hi + 400, round(ch_target * 1.4 / 100) * 100)
        return {
            'min_words': lo,
            'target_min': lo,
            'target_max': hi,
            'avg_words': ch_target,
            'max_words': hard_max,
            'label': f'约 {lo}–{hi} 字（全书均章约 {ch_target} 字，弹性上限 {hard_max} 字）',
        }
    if mode == 'micro_short' or (tw is not None and tw <= 35_000):
        return {
            'min_words': MICRO_SHORT_CHAPTER_MIN,
            'target_min': 1800,
            'target_max': 3200,
            'avg_words': 2500,
            'max_words': 3800,
            'label': '1,800–3,200 字（短篇快节拍，上限 3,800 字）',
        }
    return {
        'min_words': 2000,
        'target_min': 2200,
        'target_max': 3500,
        'avg_words': 2800,
        'max_words': 4000,
        'label': '2,200–3,500 字（高潮章可自然延至 4,000 字）',
    }


def format_length_preferences(length: Mapping, *, estimate_chapters: bool = False) -> str:
    """Render the author's own numbers. A derived chapter count is a planning aid only."""
    mode = length.get('length_mode')
    unit = '节' if mode == 'micro_short' else '章'
    parts = ['短篇'] if mode == 'micro_short' else []
    words = int(length.get('target_words') or 0)
    if words:
        parts.append(f'全书约 {words:,} 字' + ('档' if mode == 'tiered' else ''))
    count = length.get('chapter_count') or length.get('target_chapters')
    if count:
        parts.append(f'预计 {count} {unit}')
    if length.get('volume_count'):
        parts.append(f"共 {length['volume_count']} 卷")
    if mode == 'tiered' and estimate_chapters:
        parts.append('每章 ' + str(resolve_chapter_word_budget(length)['label']))
        if words > 0 and not count:
            low = (words + CHAPTER_MAX_WORDS - 1) // CHAPTER_MAX_WORDS
            high = words // CHAPTER_MIN_WORDS
            if low <= high:
                parts.append(f'按目标字数估算约 {low}–{high} 章，分卷和章数随故事进度安排')
    elif length.get('chapter_target_words'):
        parts.append(f"每{unit}约 {length['chapter_target_words']} 字")
    if length.get('scene_target_words'):
        parts.append(f"每场约 {length['scene_target_words']} 字")
    if length.get('word_tolerance_pct') is not None:
        parts.append(f"允许浮动 {length['word_tolerance_pct']}%")
    if length.get('auto_length'):
        parts.append('按故事需要安排篇幅')
    return '，'.join(parts)


def format_length_plan(plan: Mapping) -> str:
    """Only the tiered plan schema allows a bare target without an approved chapter count."""
    if (not plan.get('length_mode') and not (plan.get('chapter_count') or plan.get('target_chapters'))
            and plan.get('target_words') in WORD_TIERS):
        plan = {**plan, 'length_mode': 'tiered'}
    return format_length_preferences(plan, estimate_chapters=True)


def declared_chapter_span(row: Mapping) -> tuple[int, int] | None:
    """Recognise explicit global ranges. Older free-text estimates are still readable."""
    raw = row.get('chapter_span') or row.get('chapter_range')
    if not isinstance(raw, str):
        return None
    span = re.fullmatch(r'第?(\d{1,8})章?[-—–~～至到]第?(\d{1,8})章?', re.sub(r'\s+', '', raw))
    return (int(span[1]), int(span[2])) if span else None


def volume_length_hint(book: Mapping, volume_index: int) -> str:
    """Select only this volume's numerical scope and any approved AI-proposed book plan."""
    parts = []
    plan = book.get('length_plan')
    if isinstance(plan, dict) and plan.get('target_words'):
        parts.append(format_length_plan(plan))
    for i, row in enumerate(book.get('volume_roadmap') or book.get('volume_structure') or (), 1):
        if not isinstance(row, dict) or str(row.get('volume_index') or i) != str(volume_index):
            continue
        if (span := declared_chapter_span(row)) and 0 < span[0] <= span[1]:
            lo, hi = span
            chapters = f'第 {lo}–{hi} 章' if hi != lo else f'第 {lo} 章'
            parts.append(f'第 {volume_index} 卷预计覆盖全书{chapters}（约 {hi - lo + 1} 章）')
        break
    return '。'.join(parts)
