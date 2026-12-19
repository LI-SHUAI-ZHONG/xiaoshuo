"""Persist the authoring reference that belongs to one novel."""
import json
from pathlib import Path
from typing import Any

from nw.craft_specs_base import save_spec_file
from nw.length_settings import BRIEF_LENGTH, length_fields
from nw.project_paths import BOOK_EXPORT_DIRECTORY
from nw.store import Store
from nw.task_models import content_sha256

PROJECT_CARD_FILENAME = 'project_card.json'
PROJECT_CARD_RELATIVE_PATH = f'{BOOK_EXPORT_DIRECTORY}/{PROJECT_CARD_FILENAME}'
PENDING_PROJECT_CARD = 'pending_project_card_sha256'
REFERENCE_INSTRUCTION = (
    '这是本书的项目卡。请先阅读，并按本步需要作为题材、构想和写法参考。'
    '按本步现有要求交付。具体剧情、设定和人物知情范围以已确认的上游产物及前文为准。'
)


def project_card_path(store: Store) -> Path:
    return store.data_file(PROJECT_CARD_RELATIVE_PATH)


def _stored_card(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save_project_card(store: Store, wizard: dict[str, Any]) -> dict[str, Any]:
    project = store.project()
    briefs = store.briefs()
    brief = briefs[-1] if briefs else None
    plan = wizard.get('creation_plan') or {}
    type_fields = ('id', 'name', 'definition', 'parent_id', 'includes', 'excludes',
                   'features', 'examples', 'counterexamples', 'concept_guide', 'corpus_binding')
    preference_fields = ('slot', 'id', 'name', 'meaning')
    genres = [{key: row[key] for key in type_fields if key in row} for row in plan.get('types', [])]
    if not genres:
        genres = [{'id': ident} for ident in wizard.get('genre_ids', [])]
    preferences = [{key: row[key] for key in preference_fields if key in row}
                   for row in plan.get('preferences', [])]
    for row in preferences:
        if row.get('slot') in (wizard.get('auto_preference_slots') or ()):
            row['source'] = 'auto'
    author_idea = brief.text.partition(BRIEF_LENGTH)[0] if brief else wizard.get('idea', '')
    if brief is not None and brief.version == 1 and wizard.get('idea'):
        author_idea = wizard['idea']
    length = length_fields(wizard)
    if 'auto_length' in wizard:
        length['auto_length'] = wizard['auto_length']
    from nw.platform_channels import DEFAULT_PLATFORM_CHANNEL, normalize_platform_channel
    card = {
        'project_id': project.id,
        'title': project.name,
        'platform_channel': normalize_platform_channel(
            wizard.get('platform_channel') or wizard.get('platform') or wizard.get('target_platform'),
            default=DEFAULT_PLATFORM_CHANNEL,
        ),
        'brief_version': brief.version if brief else None,
        'genres': genres,
        'author_idea': author_idea,
        'author_constraints': brief.constraints if brief else wizard.get('constraints', ''),
        'preferences': preferences,
        'length_preferences': length,
    }
    if wizard.get('title_origin') == 'auto_title' and project.name == wizard.get('title'):
        card['title_origin'] = 'auto_title'
    if wizard.get('idea_origin') == 'auto_brief' and author_idea == wizard.get('idea'):
        card['idea_origin'] = 'auto_brief'
    for _anchor_k in ('narrative_person', 'story_drive_mode', 'ending_tone', 'golden_finger_hint'):
        _av = str(wizard.get(_anchor_k) or '').strip()
        if _av:
            card[_anchor_k] = _av if _anchor_k == 'golden_finger_hint' else _av[:260]
    if wizard.get('combo_id'):
        card['combo_id'] = str(wizard['combo_id']).strip()
    if isinstance(wizard.get('combo_profile'), dict) and wizard['combo_profile']:
        # Strip heavy UI asset listings (`assets` can exceed 15KB+) so downstream Steps 1-5 never
        # starve `attitude_matrix`, `expression_craft`, `voice_spec`, or `verified_excerpts`.
        compact_cp = {k: v for k, v in wizard['combo_profile'].items() if k != 'assets'}
        if compact_cp:
            card['combo_profile'] = compact_cp
    if isinstance(wizard.get('combo_playbook'), dict) and wizard['combo_playbook']:
        pb = wizard['combo_playbook']
        try:
            from nw.studio.combo_playbooks import resolve_runtime_combo_playbook
            synced = resolve_runtime_combo_playbook(
                {'card': {**card, 'combo_playbook': pb}},
                prefs=wizard,
                brief_text=str(author_idea or ''),
            )
            if isinstance(synced, dict) and synced:
                pb = synced
        except Exception:
            pass
        card['combo_playbook'] = pb
    path = project_card_path(store)
    saved = _stored_card(path)
    if not path.is_file():
        old_path = store.data_file(PROJECT_CARD_FILENAME)
        old_card = _stored_card(old_path)
        if old_card and old_card.get('project_id') == project.id:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                old_path.rename(path)
            except (FileNotFoundError, FileExistsError):
                if not path.is_file():
                    raise
            saved = _stored_card(path)
    # Older confirmed cards predate platform selection. Reading one with the default
    # platform does not constitute an author edit or justify replacing its original bytes.
    if (saved and 'platform_channel' not in saved and not any(
            wizard.get(key) for key in ('platform_channel', 'platform', 'target_platform'))
            and {**saved, 'platform_channel': DEFAULT_PLATFORM_CHANNEL} == card):
        card = saved
    if saved and 'idea_origin' not in saved and card.get('idea_origin') and {**saved, 'idea_origin': 'auto_brief'} == card:
        # Do not invalidate an existing receipt just to record the origin of a default.
        card = saved
    if saved != card:
        save_spec_file(store, PROJECT_CARD_RELATIVE_PATH, card)
    project_card_receipt(store, expected=card)
    return card


def _read_project_card(store: Store, *, required: bool) -> dict[str, Any] | None:
    try:
        card = json.loads(project_card_path(store).read_text(encoding='utf-8'))
    except FileNotFoundError:
        if not required:
            return None
        raise ValueError('PROJECT_CARD_REQUIRED: 本书项目卡尚未保存') from None
    except (OSError, ValueError) as exc:
        raise ValueError('PROJECT_CARD_REQUIRED: 无法读取本书项目卡') from exc
    if not isinstance(card, dict) or card.get('project_id') != store.project().id:
        raise ValueError('PROJECT_CARD_REQUIRED: 项目卡与当前小说不匹配')
    return card


def project_card_receipt(store: Store, *, expected: dict[str, Any] | None = None) -> dict[str, str]:
    card = _read_project_card(store, required=True)
    if expected is not None and card != expected:
        raise ValueError('PROJECT_CARD_REQUIRED: 项目卡落盘内容与立项记录不一致')
    return {'path': str(project_card_path(store)), 'sha256': content_sha256(card)}


def project_card_reference(store: Store) -> dict[str, Any] | None:
    card = _read_project_card(store, required=store.require_project_card)
    if card is None:
        return None
    return {'instruction': REFERENCE_INSTRUCTION, 'card': card}


def reference_genre_ids(reference: dict[str, Any]) -> list[str]:
    if not isinstance(reference, dict):
        return []
    card = reference.get('card') if isinstance(reference.get('card'), dict) else {}
    out = [row['id'] for row in (card.get('genres') or ())
           if isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'].strip()]
    cp = card.get('combo_profile')
    if isinstance(cp, dict) and cp:
        try:
            from nw.genre_kb_bridge import resolve_precise_genre_ids
            return resolve_precise_genre_ids(out, cp)
        except Exception:
            pass
    return out


def reference_combo_id(reference: dict[str, Any] | None) -> str:
    if not isinstance(reference, dict):
        return ''
    return str((reference.get('card') or {}).get('combo_id') or '').strip()


def reference_combo_playbook(reference: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(reference, dict):
        return None
    pb = (reference.get('card') or {}).get('combo_playbook')
    return pb if isinstance(pb, dict) and pb.get('combo_id') else None


def reference_platform_channel(reference: dict[str, Any] | None) -> str:
    from nw.platform_channels import DEFAULT_PLATFORM_CHANNEL, normalize_platform_channel
    if not isinstance(reference, dict):
        return DEFAULT_PLATFORM_CHANNEL
    card = reference.get('card') if isinstance(reference.get('card'), dict) else reference
    return normalize_platform_channel(
        card.get('platform_channel') or card.get('platform') or card.get('target_platform'),
        default=DEFAULT_PLATFORM_CHANNEL,
    )
