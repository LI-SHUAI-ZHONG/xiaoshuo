"""Resolve novel storage separately from the workspace that owns workflow materials."""
import os
from pathlib import Path
import re

FORMAL_WORKSPACE = Path(__file__).resolve().parents[2] / 'workspace'
FORMAL_BOOKS_ROOT = Path(r'D:\小说仓库') if os.name == 'nt' else Path.home() / '小说仓库'
BOOK_EXPORT_DIRECTORY = '成品'


def projects_root_for(workspace: Path, override: Path | None = None) -> Path:
    workspace = workspace.resolve()
    if override is not None:
        return override.resolve()
    if workspace == FORMAL_WORKSPACE.resolve():
        return FORMAL_BOOKS_ROOT.resolve()
    return workspace


def contained_file(root: Path, *parts: str) -> Path:
    path = root.joinpath(*parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Project output must stay inside its data directory')
    return path


def project_directory(root: Path, name: str) -> Path:
    """Accept a single Windows-compatible project name, including for old CLI callers."""
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{p}{n}' for p in ('COM', 'LPT') for n in range(1, 10)}
    if (not name or name in ('.', '..') or name.casefold() == '_novel_cache'
            or name.endswith((' ', '.')) or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or name.split('.')[0].upper() in reserved):
        raise ValueError('Invalid project directory name')
    root = root.resolve()
    directory = (root / name).resolve()
    if directory.parent != root or directory.name.casefold() != name.casefold():
        raise ValueError('Project directory must stay inside workspace')
    return directory


def resolve_library_db_path(store_or_dir: object) -> Path | None:
    """Locate library/library.db for a Store or project directory, handling separated books roots."""
    if hasattr(store_or_dir, 'directory'):
        base_dir = Path(getattr(store_or_dir, 'directory'))
        is_test = bool(getattr(store_or_dir, 'test_mode', False))
    else:
        base_dir = Path(str(store_or_dir))
        is_test = False
    cand = base_dir.parent / 'library' / 'library.db'
    if cand.is_file():
        return cand
    if not is_test:
        formal = FORMAL_WORKSPACE / 'library' / 'library.db'
        if formal.is_file():
            return formal
    return None
