"""Read the author's choices from a project card for a story design prompt."""
import json
from typing import Any

from nw.length_settings import BRIEF_LENGTH, LENGTH_FIELDS
from nw.platform_channels import get_platform_channel_profile


def author_brief_text(reference: dict | None, text: str) -> str:
    """Use the saved original only when this brief carries Studio's wizard appendix."""
    if not isinstance(reference, dict):
        return text
    card = reference.get('card', reference)
    original = card.get('author_idea') if isinstance(card, dict) else None
    if not isinstance(original, str) or not original or not text.startswith(original):
        return text
    idea = '' if card.get('idea_origin') == 'auto_brief' else original
    if text == original:
        return idea
    selection, marker, tail = text[len(original):].rpartition(BRIEF_LENGTH)
    if not marker or (selection and not selection.startswith(('\n\n立项所选类型：', '\n\n作者偏好（'))):
        return text
    try:
        parameters = json.loads(tail)
    except ValueError:
        return text
    return idea if isinstance(parameters, dict) and set(parameters).issubset(LENGTH_FIELDS) else text


# The full payoff formulas contain example scenes, locations and outcomes. These are
# short excerpts of the reader appeal from the atomic cards, verified against their
# source in test_project_intent_sources. They do not prescribe those example events.
_TROPE_INTEREST = {
    'TR_SHENGJI': '破境后战力/权限立竿见影见效',
    'TR_FANREN': '多年伏笔厚积薄发',
    'TR_NIXI': '前后处境与众人态度极端反差',
    'TR_FEICHAI': '曾被判死刑的天赋重新燃起',
    'TR_WUDI': '举重若轻与旁人认知颠覆',
    'TR_GOUDAO': '底牌永远比对手多一层',
    'TR_MAJIA': '信息差吊足胃口',
    'TR_DANVZHU': '靠自己手腕与格局步步上位',
    'TR_TIANFU': '独门词条/天赋玩出花式破局',
    'TR_XUEMAI': '身世谜团',
    'TR_XITONG': '清晰正反馈',
    'TR_QIANDAO': '暗中攒成惊人底蕴',
    'TR_MONI': '先知降维打击',
    'TR_WUXIAN': '绝境机制破译',
    'TR_GUITAN': '寒毛直竖的诡异逻辑',
    'TR_YUSHOU': '宠兽有鲜活脾气与成长反差',
    'TR_TANAN': '案件背后照见世态人心与长线大局',
    'TR_ZHONGTIAN': '一砖一瓦看得见的物质丰收',
    'TR_JIJIAN': '科技树一格格点亮',
    'TR_JINGSHANG': '口碑与分号步步开花',
    'TR_JINGYING': '各路有故事的客人互动交织出鲜活人情网',
    'TR_JIAZU': '群像代际接力',
    'TR_ZONGMEN': '师徒护短羁绊',
    'TR_XUEYUAN': '同龄天骄并起、团队默契配合',
    'TR_ZHENGBA': '格局由一县扩至天下',
    'TR_QUANMOU': '草蛇灰线提前三步落子',
    'TR_KEJU': '一朝成名改变全族命运',
    'TR_TUNHUO': '灾后外界崩塌与自家秩序温暖的极致反差',
    'TR_SHENHAO': '击穿势利眼的算计与阶级门槛',
    'TR_ZHUIXU': '最被看轻的上门女婿',
    'TR_SHENYI': '精准断症如神',
    'TR_JIANBAO': '器物历史厚度',
    'TR_NAIBA': '护短力',
    'TR_SHANGZHAN': '真懂行、算得清账',
    'TR_TUANCHONG': '被无条件偏爱与坚定护短的安全感',
    'TR_ZHAIDOU': '句句守礼却字字诛心',
    'TR_GONGDOU': '步步惊心的礼制分寸',
    'TR_NUEZHA': '让渣滓自食恶果',
    'TR_TIANCHONG': '情绪被稳稳接住',
    'TR_XIANHUN': '表面客气守礼与暗中吃醋护短的强烈张力',
    'TR_HUOZANG': '悔恨失控与卑微求复合的反差',
    'TR_POJING': '酸涩拉扯与旧结解开后的释怀',
    'TR_MENGBAO': '软糯治愈的亲子温情',
    'TR_QIANJIN': '看破偏心果断断舍离',
}


def _card_profile(card: dict, playbook: dict) -> dict:
    """Older ID-only Studio creations can still have the exact frozen combo label."""
    profile = card.get('combo_profile') or card.get('combo')
    if isinstance(profile, dict) and profile:
        return profile
    if card.get('combo_id') and card['combo_id'] != playbook.get('combo_id'):
        return {}
    if isinstance(playbook.get('combo_profile'), dict):
        return playbook['combo_profile']
    dna = playbook.get('product_dna')
    if not isinstance(dna, dict) or not isinstance(dna.get('combo_label'), str):
        return {}
    from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, CHANNEL_MAP, TROPE_MAP, normalize_combo_spec

    # Reverse only the exact Studio format. Verify its hash before using any
    # type or trope, so a label from a different product cannot seed this book.
    try:
        channel, types, tropes = dna['combo_label'].split(' › ')
        channels = {row['name']: key for key, row in CHANNEL_MAP.items()}
        atoms = {row['name']: key for key, row in ATOMIC_TYPE_MAP.items()}
        names = {row['name']: key for key, row in TROPE_MAP.items()}
        main, *sub = types.split(' + ')
        recovered = normalize_combo_spec({
            'channel': channels[channel], 'main_type': atoms[main], 'sub_types': [atoms[n] for n in sub],
            'tropes': [names[n] for n in tropes.split(' / ')],
        })
    except (KeyError, ValueError):
        return {}
    if recovered['id'] == playbook.get('combo_id') and recovered['label'] == dna['combo_label']:
        return recovered
    return {}


def _selected(ids: list, names: list, catalog: dict) -> list[tuple[str, str]]:
    """Current cards save IDs. Older cards may retain only the exact display names."""
    by_name = {row['name']: key for key, row in catalog.items()}
    rows = []
    for index, raw in enumerate(ids or names):
        if not isinstance(raw, str):
            continue
        key = raw if raw in catalog else by_name.get(raw, '')
        name = catalog[key]['name'] if key else (names[index] if index < len(names) else '')
        if isinstance(name, str) and name and (key, name) not in rows:
            rows.append((key, name))
    return rows


def selected_tropes(reference: dict | None) -> list[tuple[str, str]]:
    """Resolve the same IDs and old display names as the project briefing."""
    from nw.studio.combo_taxonomy import TROPE_MAP

    card = (reference or {}).get('card', reference) or {}
    profile = _card_profile(card, card.get('combo_playbook') or {})
    return _selected(profile.get('tropes') or [], profile.get('trope_names') or [], TROPE_MAP)


def _combination(profile: dict[str, Any]) -> list[str]:
    from nw.atomic_trope_playbooks import ATOMIC_TYPE_PLAYBOOKS, TROPE_PLAYBOOKS
    from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, CHANNEL_MAP, TROPE_MAP

    channel = CHANNEL_MAP.get(profile.get('channel'), {}).get('name') or profile.get('channel_name')
    main = _selected([profile.get('main_type') or profile.get('main_type_name')],
                     [profile.get('main_type_name')], ATOMIC_TYPE_MAP)
    sub = _selected(profile.get('sub_types') or [], profile.get('sub_type_names') or [], ATOMIC_TYPE_MAP)
    tropes = _selected(profile.get('tropes') or [], profile.get('trope_names') or [], TROPE_MAP)
    label = profile.get('label') or ' › '.join(filter(None, (
        channel, ' + '.join(name for _, name in main + sub), ' / '.join(name for _, name in tropes),
    )))
    lines = [f'作者选择的组合　{label}'] if label else []
    if main or sub:
        lines.append('题材资料举例　从中取适合这本书的部分，具体设定随作者构想和所选组合而定。')
    for key, name in main + sub:
        atom = ATOMIC_TYPE_PLAYBOOKS.get(key, {})
        kind = {'premise': '前提', 'setting': '背景'}.get(atom.get('kind'), '')
        role = '主类型' if (key, name) in main else '副类型'
        basis = atom.get('world_rule', '')
        # The quick-transmigration card also contains a chapter quota, and the
        # other-world card an exposition instruction. Neither is an author choice.
        if key == 'AT_KUAICHUAN':
            basis = '单个世界的目标与跨世界的宿主主线构成双层结构。'
        elif key == 'AT_YISHI':
            basis = basis.partition('，')[0] + '。'
        lines.append(f'{role}{kind}「{name}」{basis}')
    if tropes:
        lines.append('流派含义与看点参考')
    for key, name in tropes:
        detail = TROPE_PLAYBOOKS.get(key, {})
        definition = TROPE_MAP.get(key, {}).get('desc', '')
        text = f"{detail.get('group', '')}「{name}」{definition}"
        focus = _TROPE_INTEREST.get(key)
        if focus and focus in detail.get('payoff_formula', ''):
            text += f'。看点在于{focus}。'
        lines.append(text)
    return lines


def _saved_combo_choices(card: dict, profile: dict, playbook: dict) -> list[str]:
    """Preserve edits to this exact template, including an unlocked first save."""
    from nw.studio.combo_playbooks import LEGACY_MARTIAL_FORMULA, compile_product_dna

    dna = playbook.get('product_dna')
    if not isinstance(dna, dict) or playbook.get('saved') is False:
        return []
    ids = {key for key in (card.get('combo_id'), profile.get('id'), playbook.get('combo_id'),
                            dna.get('combo_id')) if key}
    if len(ids) > 1:
        return []
    # Both a generated template and the first author save have version 1. Studio
    # snapshots omit "saved". Compare just the editable premise fields with the
    # deterministic defaults, excluding all auto-generated scene and pacing presets.
    if profile.get('main_type'):
        defaults, _ = compile_product_dna(profile)
    elif playbook.get('saved') or playbook.get('locked') or playbook.get('version', 1) != 1:
        defaults = {}
    else:
        return []
    lines = []
    for key, label in (('reader_promise', '读者承诺'), ('core_payoff_formula', '核心看点')):
        value = dna.get(key)
        if key == 'core_payoff_formula' and value == LEGACY_MARTIAL_FORMULA:
            continue
        if isinstance(value, str) and value.strip() and value != defaults.get(key):
            lines.append(f'组合模板已保存的{label}　{value}')
    return lines


def combination_example(profile: dict[str, Any] | None) -> str:
    """Use one compatible example only when all of its story ingredients were selected."""
    from nw.atomic_trope_playbooks import CURATED_COMBO_SYNERGY
    from nw.studio.combo_taxonomy import CURATED_TROPE_COMBOS

    if not isinstance(profile, dict):
        return ''
    chosen = set(profile.get('tropes') or ())
    types = {profile.get('main_type'), *(profile.get('sub_types') or ())}
    for item in CURATED_TROPE_COMBOS:
        if item.get('channel') != profile.get('channel') or set(item.get('tropes') or ()) != chosen:
            continue
        if item.get('match_any') and types.isdisjoint(item['match_any']):
            continue
        if example := CURATED_COMBO_SYNERGY.get(item['id'], {}).get('synergy'):
            return '所选流派可以怎样配合（例）\n' + example
    return ''


def _combination_method(profile: dict, stage: str, authored: list[str]) -> list[str]:
    """Only exact matches may supply a pairing. An edited premise always takes precedence."""
    from nw.book_methods import development_notes
    from nw.studio.combo_taxonomy import ATOMIC_TYPE_MAP, CHANNEL_MAP, TROPE_MAP

    tropes = _selected(profile.get('tropes') or [], profile.get('trope_names') or [], TROPE_MAP)
    if not tropes:
        return []
    if stage == '1A':
        return [notes] if (notes := development_notes(tropes)) else []
    if stage != 'proposal' or authored or len(tropes) < 2:
        return []
    main = _selected([profile.get('main_type') or profile.get('main_type_name')], [], ATOMIC_TYPE_MAP)
    subs = _selected(profile.get('sub_types') or [], profile.get('sub_type_names') or [], ATOMIC_TYPE_MAP)
    channel = profile.get('channel') or next(
        (key for key, row in CHANNEL_MAP.items() if row['name'] == profile.get('channel_name')), None)
    normalized = {'channel': channel, 'main_type': main[0][0] if main else '',
                  'sub_types': [k for k, _ in subs], 'tropes': [k for k, _ in tropes]}
    example = combination_example(normalized)
    if example and not any(word in example for word in ('绝不', '必须', '定死', '严格', '每卷')):
        return ['组合参考，取其中互相成就的办法，情节由本书决定\n' + example.split('\n', 1)[-1]]
    return ['组合构思　从' + '、'.join(name for _, name in tropes) +
            '里选出最值得追读的乐趣。另一种玩法会怎样改变它发生的条件、收获或意味？']


def _concepts(guide: str) -> list[str]:
    """The Studio card already scopes this summary to the selected combination."""
    from nw.context.stage_briefings import _clean_concept_guide_lines
    from nw.studio.type_concepts import _FIELD_LABELS

    labels = tuple(_FIELD_LABELS[key] + '：' for key in ('item_mechanics', 'power_factions'))
    return [line for line in _clean_concept_guide_lines(guide) if line.startswith(labels)]


def render_project_intent(reference: dict | None, *, supplied_text: str = '', stage: str = '') -> str:
    """Keep author text verbatim, once, whether supplied separately or on the card."""
    if not isinstance(reference, dict):
        return ''
    card = reference.get('card', reference)
    if not isinstance(card, dict) or not card:
        return ''
    lines = []
    if (title := card.get('title')) and card.get('title_origin') != 'auto_title':
        lines.append(f'书名　{title}')
    if platform := card.get('platform_channel') or card.get('platform') or card.get('target_platform'):
        lines.append(f"目标平台　{get_platform_channel_profile(platform)['name']}")
    playbook = card.get('combo_playbook') if isinstance(card.get('combo_playbook'), dict) else {}
    profile = _card_profile(card, playbook)
    if profile:
        lines.extend(_combination(profile))
    authored = _saved_combo_choices(card, profile, playbook) if playbook else []
    lines.extend(authored)
    if profile and stage:
        lines.extend(_combination_method(profile, stage, authored))
    concepts = []
    has_atomic_type = profile.get('main_type') or profile.get('main_type_name')
    selected_names = {profile.get('main_type_name'), *(profile.get('sub_type_names') or ())}
    for genre in card.get('genres') or [{'id': key} for key in card.get('genre_ids') or ()]:
        if not isinstance(genre, dict):
            continue
        # With a precise combo, the legacy genre is a validator fallback. Even
        # a pure rebirth premise receives fantasy or romance as its legacy genre.
        if not has_atomic_type or (genre.get('name') and genre['name'] in selected_names and genre.get('definition')):
            name = genre.get('name')
            if not name and genre.get('id'):
                from nw.studio.catalog import type_map
                name = type_map().get(genre['id'], {}).get('name')
            if name:
                lines.append(f"类型「{name}」{genre.get('definition') or ''}")
        if guide := genre.get('concept_guide'):
            concepts.extend(_concepts(guide))
    if concepts:
        lines.extend(['可供构思参考的类型知识', *dict.fromkeys(concepts)])
    for pref in card.get('preferences') or ():
        if isinstance(pref, dict) and pref.get('name') and pref.get('source') != 'auto':
            lines.append(f"偏好「{pref['name']}」{pref.get('meaning') or ''}")
    from nw.length_settings import format_length_preferences
    if length := format_length_preferences(card.get('length_preferences') or {}, estimate_chapters=stage == '1B'):
        lines.append(f'篇幅　{length}')
    for field, label in (
        ('narrative_person', '叙述人称'), ('story_drive_mode', '故事主驱动'),
        ('ending_tone', '结局基调'), ('golden_finger_hint', '金手指设定'),
        ('author_idea', '作者构想'), ('author_constraints', '作者硬约束'),
    ):
        value = card.get(field)
        if not isinstance(value, str) or not value.strip():
            continue
        if field == 'author_idea' and card.get('idea_origin') == 'auto_brief':
            continue
        if field in ('author_idea', 'author_constraints') and f'\n{value}\n' in f'\n{supplied_text}\n':
            continue
        if field == 'story_drive_mode':
            from nw.atomic_trope_playbooks import STORY_DRIVE_MODES
            value = STORY_DRIVE_MODES.get(value, {}).get('label') or value
        lines.append(f'{label}\n{value}')
    return '\n'.join(['【本书项目卡】', *lines]) if lines else ''
