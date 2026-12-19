"""Chapter-local cast in an actual writing package, its revision and the accepted-text audit."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path

import pytest

from nw.context.briefing_compiler import compile_writer_briefing
from nw.context.stage_briefings import compile_review_or_revise_briefing
from nw.context.story import StoryProvider
from nw.context.transient_cast import assign_scene_cast, public_transients, unregistered_cast_ids
from nw.context.world_visibility import writer_package
from nw.director_handoff import split_legacy_script
from nw.director_lens import scene_performer_refs
from nw.story_extract import _compact_delta_context
from nw.task_models import canonical


def _chapter() -> dict:
    return {
        'pov': 'ren', 'characters': ['ren'], 'title': '换装', 'narrative_person': 'third_limited',
        'chapter_script': [
            {'scene_no': 1, 'scene_header': '成衣铺', 'action_and_natural_turn': '任平改买便服，绕开停市的东街。',
             'transient_cast_ids': ['clothes'], 'transient_l3_cast': [{'role': '旧版暗探'}]},
            {'scene_no': 2, 'scene_header': '渡口', 'action_and_natural_turn': '任平乘小满的船离城。'},
        ],
        'transient_l3_cast': [
            {'id': 'clothes', 'role': '成衣掌柜', 'name': '', 'function': '替客人调换衣裳',
             'disclosure': '铺门的告示说东街停市【幕后】明日封城', 'knowledge_scope': '兵变真相',
             'knowledge_source': '太守密令', 'foreshadow': '三年后叛逃', 'return_if': '少主回来'},
            {'id': 'skipper', 'name': '小满', 'role': '船家', 'function': '送客出城'},
            {'id': 'unused', 'role': '守城兵', 'function': '城门盘问'},
        ],
    }


def _package(scene: dict) -> dict:
    actor = dict(name='任平', role='旅人', first_appear_stage='秘密初遇', change_conditions='计划远走',
                 return_if='新皇登基', foreshadow='暗探再现')
    project = dict(brief=None, holder='ren', facts=[], settings=[dict(card_id='ren', kind='character', body=actor)])
    return asdict(StoryProvider().build(project, {'card_id': 's', 'body': scene}))


@pytest.mark.parametrize('total', [1, 2])
def test_current_people_only_in_both_writing_and_revision(total: int) -> None:
    chapter = _chapter()
    original = deepcopy(chapter)
    scene = split_legacy_script(chapter, 1) if total > 1 else deepcopy(chapter)
    assign_scene_cast(scene, chapter, 1, total)
    package = _package(scene)
    assert package == writer_package(package)
    assert chapter == original
    for text in (canonical(package), compile_writer_briefing(package),
                 compile_review_or_revise_briefing(package, 'revise', '[FAKE] 测试')):
        for term in ('成衣掌柜', '替客人调换衣裳', '铺门的告示说东街停市'):
            assert term in text
        assert ('送客出城' in text) == (total == 1)
        if total == 1 and text != canonical(package):
            assert text.index('成衣掌柜') < text.index('渡口') < text.index('送客出城')
        for term in ('兵变真相', '太守密令', '三年后叛逃', '少主回来', '城门盘问', '明日封城',
                     '秘密初遇', '计划远走', '新皇登基', '暗探再现', '旧版暗探', 'clothes', 'skipper'):
            assert term not in text


def test_unlabelled_beats_and_legacy_designations() -> None:
    chapter = _chapter()
    first, second = chapter['chapter_script']
    first.pop('transient_cast_ids')
    first['action_and_natural_turn'] = '成衣掌柜按新规退了货款。【场外】守城兵已去渡口。'
    second.pop('scene_no')
    for index, role in [(1, '成衣掌柜'), (2, '船家')]:
        scene = split_legacy_script(chapter, index)
        assign_scene_cast(scene, chapter, index, 2)
        assert [p['role'] for p in public_transients(scene)] == [role]
        assert [p['role'] for p in public_transients(chapter) if index in p['scene_numbers']] == [role]
    assert '成衣掌柜' in scene_performer_refs({'transient_l3_cast': [{'role': '成衣掌柜'}]})


def test_explicit_scene_assignment_beats_a_mention_and_duplicate_titles() -> None:
    chapter = _chapter()
    chapter['transient_l3_cast'][1].update(scene_numbers=[2], role='成衣掌柜')
    chapter['chapter_script'][0]['action_and_natural_turn'] = '成衣掌柜替小满退货。'
    scene = {'chapter_script': chapter['chapter_script'][:1]}
    assign_scene_cast(scene, chapter, 1, 2)
    assert [row['id'] for row in scene['transient_l3_cast']] == ['clothes']
    assert '送客出城' not in canonical(_package(scene))


def test_frozen_writing_context_filters_older_scene_and_echoed_chapter() -> None:
    chapter = _chapter()
    frozen = {'items': [
        {'source': 'scene:s', 'text': canonical({**chapter, 'chapter_script': chapter['chapter_script'][:1]})},
        {'source': 'card:old', 'text': canonical({'transient_l3_cast': chapter['transient_l3_cast'],
                                                   'foreshadow': '夺位', 'return_if': '新皇登基'})},
    ]}
    clean = writer_package(frozen)
    assert writer_package(clean) == clean and '兵变真相' in canonical(frozen)
    assert '成衣掌柜' in canonical(clean) and '送客出城' not in canonical(clean)
    assert json.loads(clean['items'][1]['text']) == {}


def test_legacy_volume_card_cannot_reveal_its_future_or_private_summary() -> None:
    old = dict(name='小满', role='船家', text='船家暗中受命', knowledge_scope='真相在河底',
               public_knowledge_scope='渡船按时开', change_conditions='夺权后复归',
               arc_milestones=[dict(stage='学会掌舵', status='done'),
                               dict(stage='探明沉船', status='planned')])
    packed = writer_package({'holder': 'ren', 'items': [{'source': 'card:boat', 'text': canonical(old)}]})
    text = canonical(packed)
    assert '渡船按时开' in text and '学会掌舵' in text
    assert all(s not in text for s in ('船家暗中受命', '真相在河底', '夺权后复归', '探明沉船'))


def test_extraction_uses_only_in_text_designations_and_no_premature_card() -> None:
    chapter = _chapter()
    settings = [dict(kind='chapter', card_id='chapter_1', body=chapter),
                dict(kind='scene', card_id='s', body=chapter)]
    raw = _compact_delta_context({'settings': settings}, draft_text='[FAKE] 成衣掌柜',
                                 chapter_index=1, chapter_title='换装', scene_card_id='s')
    assert raw['settings'][1]['body']['transient_mentions'] == [{'role': '成衣掌柜'}]
    for term in ('衣裳', '太守密令', '东街停市', 'clothes', '小满', '船家'):
        assert term not in canonical(raw)
    assert 'clothes' in unregistered_cast_ids(settings)
    settings.append(dict(kind='character', card_id='clothes', body={'name': '成衣掌柜'}))
    assert 'clothes' not in unregistered_cast_ids(settings)


def test_extraction_rejects_a_fact_for_an_unregistered_local_id(tmp_path: Path) -> None:
    from nw.call_control import model_settings
    from nw.config import Config
    from nw.store import Store
    from nw.story_extract import prepare_delta
    from nw.story_state import adopt_story
    from nw.task_models import Budget, InputManifest, content_sha256
    from nw.tasks import freeze_manifest
    from story_fixture import baseline, draft_for, operation, seed_book
    from test_delta import ReviewModel

    with Store(tmp_path, create=True, test_mode=True) as store:
        [scene] = seed_book(store, 1)
        draft = draft_for(store, scene.id, '[FAKE] 成衣掌柜退了钱。')
        adopt_story(store, baseline(), {})
        provider = ReviewModel([{**operation(draft), 'entity_id': 'clothes'}], [])
        settings = [{'kind': 'scene', 'card_id': 's', 'body': _chapter()}]
        package = {'draft_id': draft.id, 'settings': settings}
        manifest = InputManifest('m', 'state_extract', model_settings(provider, 'test', {'max_tokens': 500}, 'v1'),
                                 content_sha256(package), branch_id='main', state_revision=0, story_order=1,
                                 disclosure_order=(1, 1, 0))
        freeze_manifest(store, manifest, package)
        config = Config('fake', '', 'test', '', 10, {}, tmp_path)
        with pytest.raises(ValueError, match='INVALID'):
            prepare_delta(store, draft.id, 'm', provider, config, Budget(2, 20000, 500))
        assert len(provider.calls) == 1
        assert 'transient_mentions' in canonical(provider.calls)
        assert 'clothes' not in canonical(provider.calls)
