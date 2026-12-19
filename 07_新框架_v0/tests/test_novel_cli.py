import json

from nw.store import Store
from nw.story_state import adopt_story
from six_step_fixture import CHAPTER, DIRECTION_GATE, FINAL_GATE, RecordingModel, book_replies, chapter_replies, draft_operations
from story_fixture import baseline
from test_cli import invoke
from test_providers import server


def test_cli_three_scene_story_roundtrip(tmp_path, server):
    endpoint, transport = server
    config = tmp_path / 'model.toml'
    config.write_text(f'[model]\nprovider="ollama"\nbase_url="{endpoint}"\nmodel="test"\n', encoding='utf-8')
    with Store(tmp_path / 'book', create=True) as store:
        store.init_project('钥匙')
        store.add_brief('追查封条', '受限第三人称')
        adopt_story(store, baseline(), {})
    split = {**CHAPTER, 'scene_splits': ['去门边找钥匙。', '查看封条。', '核对签名。', '返回保管室。']}
    first = '门边的铁钩上挂着一把小钥匙'
    facts = draft_operations({'quote': first, 'holder': 'ren', 'entity_id': 'key',
                              'predicate': 'location', 'new_value': '小钥匙在门边铁钩上'})
    def recorded_scene(**kwargs):
        draft, review, extract, facts_review = chapter_replies(**kwargs)
        return [draft, 'PASS_UNTOUCHED', {'issues': []}, review, extract, facts_review]

    model = RecordingModel(book_replies(chapter=split) + recorded_scene(text=f'[FAKE] {first}。', extract=facts)
                           + recorded_scene() * 3)

    def respond(body):
        reply = model.generate(body['messages'])
        return {'done': True, 'done_reason': 'stop', 'message': {'content': reply.text}}

    transport['respond'] = respond

    def cli(*args):
        result = invoke(tmp_path, '--project', 'book', '--config', str(config), 'novel', *args)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def start(mode, limit, **fields):
        request = tmp_path / 'request.json'
        request.write_text(json.dumps({'mode': mode, **fields, 'budget': {
            'max_calls': limit, 'context_char_limit': 90000, 'output_limit': 4096
        }}), encoding='utf-8')
        return cli('start', '--request', str(request))['id']

    def choose(pending, action, **fields):
        choice = tmp_path / 'decision.json'
        choice.write_text(json.dumps({'step': pending['step'], 'token': pending['outputs']['gate']['token'],
                                      'action': action, 'reason': '逐场核对', **fields}), encoding='utf-8')
        return cli('resume', '--job', pending['id'], '--decision', str(choice))

    design = start('design', 5, design_scope='book', direction_review=True,
                   governance_inputs={'direction_input': {'text': '追查封条'}})
    waiting = cli('resume', '--job', design)
    assert waiting['status'] == 'WAITING' and waiting['step'] == DIRECTION_GATE
    [direction] = waiting['outputs']['gate']['candidates']
    delivered = choose(waiting, 'approve', root=direction['id'])
    assert delivered['status'] == 'DONE'
    scenes = [item['scene_id'] for item in delivered['outputs']['chapters'][0]['scenes']]

    # Each scene has five budgeted calls and a direct blind edit between drafting and first reading.
    job = start('write', 15, scene_ids=scenes[:3])
    waiting = cli('resume', '--job', job)
    assert waiting['status'] == 'WAITING' and waiting['step'] == FINAL_GATE
    assert len(model.calls) == 23
    for start_index in (5, 11, 17):
        assert '【待做减法削赘的初稿正文】' in model.calls[start_index + 1][-1]['content']
        assert '【本章】' in model.calls[start_index + 2][-1]['content']
    assert '小钥匙在门边铁钩上' in model.calls[11][-1]['content']
    with Store(tmp_path / 'book') as store:
        assert not store.list('accepted')
    assert choose(waiting, 'accept')['status'] == 'DONE'
    assert cli('show', '--job', job)['status'] == 'DONE'
    assert len(model.calls) == 23
    with Store(tmp_path / 'book') as store:
        assert len(store.list('accepted')) == 3
    assert len(list((tmp_path / 'book' / '正文').glob('*.md'))) == 3

    continued = cli('resume', '--job', start('continue', 5))
    assert continued['status'] == 'WAITING' and continued['step'] == FINAL_GATE
    assert continued['outputs']['scope']['scene_ids'] == [scenes[3]]
    assert '小钥匙在门边铁钩上' in model.calls[23][-1]['content']
    assert len(model.calls) == 29 and not model.replies
