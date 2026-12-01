import json
from pathlib import Path

import pytest

from nw.project_card import PROJECT_CARD_FILENAME, project_card_reference, save_project_card
from nw.store import Store


def test_each_book_keeps_its_own_project_reference(tmp_path: Path) -> None:
    setup = {
        'genre_ids': ['chosen-genre'],
        'idea': '原始立项构想。',
        'target_words': 300_000,
        'creation_plan': {
            'types': [{'id': 'chosen-genre', 'name': '样本类型', 'definition': '类型的完整定义。'}],
            'preferences': [{'id': 'sample', 'name': '样本偏好', 'meaning': '创作参考。'}],
        },
        'call_budget': {'max_calls': 40},
    }
    location = tmp_path / 'books'
    with Store(tmp_path / 'workspace' / 'first', create=True, projects_root=location) as first:
        first.init_project('第一本')
        first.add_brief('原始立项构想。', '作者原要求。')
        save_project_card(first, setup)
        file = first.data_file('成品', PROJECT_CARD_FILENAME)
        content = file.read_bytes()
        save_project_card(first, setup)
        assert file.read_bytes() == content
        reference = project_card_reference(first)
        assert file == location / 'first' / '成品' / PROJECT_CARD_FILENAME
        assert reference['card']['genres'][0]['definition'] == '类型的完整定义。'
        assert reference['card']['author_constraints'] == '作者原要求。'
        assert reference['card']['length_preferences']['target_words'] == 300_000
        assert 'call_budget' not in reference['card']
        assert '参考' in reference['instruction']
        first.add_brief('更新后的构想。', '更新后的要求。')
        save_project_card(first, setup)
        assert project_card_reference(first)['card']['author_idea'] == '更新后的构想。'
        assert project_card_reference(first)['card']['author_constraints'] == '更新后的要求。'
        assert file.read_bytes() != content
    with Store(tmp_path / 'workspace' / 'second', create=True, projects_root=location) as second:
        second.init_project('第二本')
        second.add_brief('第二本的独立构想。')
        save_project_card(second, {})
        own_card = project_card_reference(second)['card']
        assert own_card['project_id'] != reference['card']['project_id']
        assert own_card['author_idea'] == '第二本的独立构想。'
        assert own_card['genres'] == []


def test_desktop_store_requires_its_project_reference(tmp_path: Path) -> None:
    with Store(tmp_path / 'book', create=True, require_project_card=True) as store:
        store.init_project('单独项目')
        with pytest.raises(ValueError, match='PROJECT_CARD_REQUIRED'):
            project_card_reference(store)
        save_project_card(store, {})
        assert project_card_reference(store)['card']['title'] == '单独项目'


def test_existing_project_card_is_saved_beside_the_whole_book(tmp_path: Path) -> None:
    with Store(tmp_path / 'existing', create=True, require_project_card=True) as store:
        project = store.init_project('既有作品')
        store.add_brief('仍然使用已有的项目参考。')
        old_path = store.data_file(PROJECT_CARD_FILENAME)
        legacy = {
            'project_id': project.id,
            'title': '既有作品',
            'brief_version': 1,
            'genres': [],
            'author_idea': '仍然使用已有的项目参考。',
            'author_constraints': '',
            'preferences': [],
            'length_preferences': {},
        }
        old_path.write_text(json.dumps(legacy, ensure_ascii=False, indent=4) + '\n', encoding='utf-8')
        old_bytes = old_path.read_bytes()
        save_project_card(store, {})

        final_path = store.data_file('成品', PROJECT_CARD_FILENAME)
        assert final_path.read_bytes() == old_bytes
        assert not old_path.exists()
        assert project_card_reference(store)['card'] == legacy
