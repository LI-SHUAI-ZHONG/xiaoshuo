import pytest

from nw import migrations
from nw.cards import decide_card, save_card
from nw.schema import VERSION
from nw.store import Store
from nw.story_state import adopt_story
from story_fixture import archive_approved_plan, baseline


@pytest.mark.parametrize('old_version', (8, 10))
def test_existing_plan_calls_and_applications_survive_new_task_kinds(tmp_path,monkeypatch,old_version):
    with monkeypatch.context() as old:
        old.setattr(migrations,'VERSION',old_version)
        with Store(tmp_path,create=True,test_mode=True) as store:
            store.init_project('既有小说');store.add_brief('调查封条');adopt_story(store,baseline(),{})
            root = save_card(store, {'card_id': 'legacy-outline', 'kind': 'plot', 'origin': 'author',
                                     'body': {'title': '往事', 'conflict': '调查封条', 'consequence': '封锁'}}, None)
            decision = decide_card(store, root, 'approved', '沿用旧书纲')
            archive_approved_plan(store, root, decision, {'scope': 'book', 'brief': {'text': '调查封条'}})
            before=[tuple(row) for row in store.connection.execute('SELECT * FROM task_calls')]
            applications=[tuple(row) for row in store.connection.execute('SELECT * FROM plan_applications')]
    with Store(tmp_path,test_mode=True) as store:
        assert store.connection.execute('PRAGMA user_version').fetchone()[0] == VERSION
        assert [tuple(row) for row in store.connection.execute('SELECT * FROM task_calls')]==before
        assert [tuple(row) for row in store.connection.execute('SELECT * FROM plan_applications')]==applications
        assert not store.connection.execute('PRAGMA foreign_key_check').fetchall()
        schema = store.connection.execute("SELECT sql FROM sqlite_master WHERE name='task_calls'").fetchone()[0]
        assert 'material_work' in schema and 'book_directions' in schema
    assert list(tmp_path.glob(f'nw.v{old_version}.*.bak'))
