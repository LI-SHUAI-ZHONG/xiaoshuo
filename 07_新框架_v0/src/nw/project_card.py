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
    author_idea = brief.text.partition(BRIEF_LENGTH)[0] if brief else wizard.get('idea', '')
    if brief is not None and brief.version == 1 and wizard.get('idea'):
        author_idea = wizard['idea']
    length = length_fields(wizard)
    if 'auto_length' in wizard:
        length['auto_length'] = wizard['auto_length']
    card = {
        'project_id': project.id,
        'title': project.name,
        'brief_version': brief.version if brief else None,
        'genres': genres,
        'author_idea': author_idea,
        'author_constraints': brief.constraints if brief else wizard.get('constraints', ''),
        'preferences': preferences,
        'length_preferences': length,
    }
    if wizard.get('combo_id'):
        card['combo_id'] = str(wizard['combo_id']).strip()
    if isinstance(wizard.get('combo_profile'), dict) and wizard['combo_profile']:
        # Strip heavy UI asset listings (`assets` can exceed 15KB+) so downstream Steps 1-5 never
        # starve `attitude_matrix`, `expression_craft`, `voice_spec`, or `verified_excerpts`.
        compact_cp = {k: v for k, v in wizard['combo_profile'].items() if k != 'assets'}
        if compact_cp:
            card['combo_profile'] = compact_cp
    if isinstance(wizard.get('combo_playbook'), dict) and wizard['combo_playbook']:
        card['combo_playbook'] = wizard['combo_playbook']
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
    return [row['id'] for row in reference.get('card', {}).get('genres', [])
            if isinstance(row, dict) and isinstance(row.get('id'), str)]


def reference_combo_id(reference: dict[str, Any] | None) -> str:
    if not isinstance(reference, dict):
        return ''
    return str((reference.get('card') or {}).get('combo_id') or '').strip()


def reference_combo_playbook(reference: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(reference, dict):
        return None
    pb = (reference.get('card') or {}).get('combo_playbook')
    return pb if isinstance(pb, dict) and pb.get('combo_id') else None
