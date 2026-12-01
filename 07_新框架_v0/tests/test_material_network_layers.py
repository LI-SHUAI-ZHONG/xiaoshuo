import pytest

from nw.materials.step_organizer import classify_item, load_rules

from six_step_fixture import material_row


@pytest.mark.parametrize(('profile', 'title', 'steps'), [
    ('static_relation', '两个人物之间的信任', 'story_cards'),
    ('dynamic_relation', '信任变化与状态更新', 'review_and_update'),
    ('dynamic_binding', '人物状态与关系更新', 'review_and_update'),
])
def test_relation_sources_follow_the_current_scope(profile, title, steps):
    rules = load_rules()
    assignments, status = classify_item(material_row('relation', profile, title, title), rules)
    by_id = {step['step_id']: step['dir_name'] for step in rules['steps']}
    expected = {by_id[steps]}
    assert {directory for directory, _, _ in assignments} == expected
    assert status == 'assigned'
