"""Shared fixtures for exercising the desktop workflow with recorded model replies."""
from collections.abc import Callable
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nw.cards import read_card
from nw.config import Config
from nw.llm.base import GenResult
from nw.materials.step_organizer import organize_workspace_materials
from nw.novel_flow import resume_job
from nw.novel_store import JobRequest, JobResult, start_job
from nw.project_paths import project_directory
from nw.store import Store
from nw.studio.api import StudioService
from nw.studio.corpus_jobs import DECOMPOSE_MIN_TIMEOUT
from nw.studio.library import LibraryService
from nw.studio.production import ProductionService
from nw.story_models import CardRef
from nw.story_state import current_head, revision_state
from nw.task_models import Budget, content_sha256

PROPOSAL_HEADINGS = ('【作品定位】', '【核心构想】', '【流派分工】', '【人物与矛盾】', '【长线与篇幅】')


def proposal(positioning: str, concept: str, genres: str, tension: str, scope: str) -> str:
    """Keep the model's plain-text layout independent of the production parser."""
    sections = ('[FAKE] ' + positioning, concept, genres, tension, scope)
    return '\n\n'.join(f'{heading}\n{body}' for heading, body in zip(PROPOSAL_HEADINGS, sections, strict=True))


DIRECTION = proposal(
    '沿江小城的都市群像，写给喜欢市井生活与职业悬疑的读者。',
    '码头既是全城货运的咽喉，也是船户共同的家，夜航的自由和安全始终难以两全。',
    '行业常识提供推理的乐趣，邻里关系决定每一种判断的分量。',
    '年轻的值夜员在意公平，老船户更看重一家人的生计。',
    '以沿江各镇不同的通航利益和两代船户的分歧支撑中篇。',
)
BOOK_OUTLINE = {'title': '码头记事', 'text': '小任追查账簿异动，最后由当事人决定怎样重新开放码头。'}
STORY_CARDS = {
    'world_cards': [{'id': 'ferry', 'title': '码头权限', 'text': '夜航必须由当班船户签字。'}],
    'character_cards': [
        {'id': 'ren', 'name': '小任', 'text': '她想核清失踪货物的去向。', 'knowledge_scope': '她只见过告示。'},
        {'id': 'qiao', 'name': '老乔', 'text': '只有他知道未公开的远湾口令。', 'speech_and_habits': '开口前捋一下绳头。'},
    ],
}
VOLUME = {'title': '第一卷', 'text': '从码头封闭到交还账簿。'}
CHAPTER = {'title': '船户的签名', 'pov': 'ren', 'characters': ['ren', 'qiao'],
           'text': '小任问停航由谁决定，老乔交回账簿。'}
DRAFT = '[FAKE] 老乔把账簿交给小任，指着门边的停航告示说：“明早再问船户。”'
REVIEW = {'recommendation': 'pass', 'notes': '同意按这一版继续。', 'core_changes': []}
FINAL_GATE = 'batch:confirm'
DIRECTION_GATE = 'direction:book:confirm'


class RecordingModel:
    name = 'fake'

    def __init__(self, replies: list[dict | str | GenResult | Callable]) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def generate(self, messages: list[dict], **_params: Any) -> GenResult:
        self.calls.append(deepcopy(messages))
        assert self.replies, f'Unexpected model request {len(self.calls)}'
        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply(messages)
        if isinstance(reply, GenResult):
            return reply
        text = json.dumps(reply, ensure_ascii=False) if isinstance(reply, dict) else reply
        return GenResult(text, 'complete', {'total_tokens': 40}, f'test-{len(self.calls)}', {})


def desktop_config(workspace: Path) -> Config:
    return Config('fake', '', 'six-step-test', '', 5, {}, workspace,
                  context_window_tokens=128000)


def book_replies(*, outline: dict | None = None, cards: dict | None = None, volume: dict | None = None,
                 chapter: dict | None = None) -> list[dict | str | GenResult | Callable]:
    book = deepcopy(outline if outline is not None else BOOK_OUTLINE)
    return [DIRECTION, book, deepcopy(cards if cards is not None else STORY_CARDS),
            *([] if book.get('single_volume') is True else [deepcopy(volume if volume is not None else VOLUME)]),
            deepcopy(chapter if chapter is not None else CHAPTER)]


def chapter_replies(*, text: str = DRAFT, review: dict | None = None,
                    extract: Callable | dict | None = None) -> list[dict | str | Callable]:
    return [text, deepcopy(review if review is not None else REVIEW),
            extract if extract is not None else {'operations': []}, {'findings': []}]


def world_replies(world: dict, **chapter_options: Any) -> list:
    cards = deepcopy(STORY_CARDS)
    cards['world_cards'] = [{'id': 'ferry', 'title': '码头规则', **world}]
    return book_replies(cards=cards) + chapter_replies(**chapter_options)


def design_scope_in_store(store: Store, scope: str, replies: list[dict | str], *, branch: str = 'main') -> JobResult:
    """Materialize actual six-step products for tests of downstream story services."""
    model = RecordingModel(replies)
    job = start_job(store, JobRequest('design', branch_id=branch, design_scope=scope, budget=Budget(12, 80000, 4096)))
    result = resume_job(store, job.id, model, desktop_config(store.directory.parent))
    assert result.status == 'DONE', result.reason
    assert not model.replies
    return result


def material_row(ident: str, profile: str, key: str, excerpt: str, *, state: str = 'design_ready') -> dict:
    return {'id': ident, 'key': key, 'profile': profile, 'state': state,
            'sha256': content_sha256(excerpt), 'meaning': excerpt}


def seed_materials(workspace: Path, *rows: dict) -> dict:
    return organize_workspace_materials(workspace, rows_override=list(rows), test_mode=True)


def seed_corpus_references(library: LibraryService, monkeypatch: Any) -> str:
    from test_targeted_decomp_and_wizard import FakeTargetedProvider, WEB_NOVEL_WITH_BLURB, _wait_corpus_job

    book = library.import_book({'title': '测试异骨录', 'filename': 'yigu.txt', 'text': WEB_NOVEL_WITH_BLURB})
    library.review_book(book['id'], {'decision': 'approve', 'types': ['GENRE_XUANHUAN'], 'grade': 'A', 'decompose': True})
    config = SimpleNamespace(provider='openai_compat', model='test-corpus', base_url='https://api.example.test/v1',
                             params={'temperature': 0.2}, timeout=DECOMPOSE_MIN_TIMEOUT)
    provider = FakeTargetedProvider()
    monkeypatch.setattr(library, '_corpus_runtime', lambda: (config, provider))
    job = library.start_corpus_job(book['id'], {
        'kind': 'targeted',
        'options': {'extent': 'complete', 'note': '隔离测试资料', 'sample_count': 3,
                    'auto_approve': True, 'max_calls': 10},
    })
    result = _wait_corpus_job(library, book['id'], job['id'])
    assert result['status'] == 'completed', result
    return book['id']


def user_json(messages: list[dict]) -> dict:
    return json.loads(messages[-1]['content'])


def work_items(payload: dict) -> dict[str, str]:
    return {item['source']: item['text'] for item in payload.get('context', payload)['items']}


def draft_operations(*facts: dict) -> Callable:
    """Bind fixture facts to the actual draft ID and Unicode span received by extraction."""
    def reply(messages: list[dict]) -> dict:
        payload = user_json(messages)
        draft = payload['draft']
        text = draft['text']
        operations = []
        for values in facts:
            fact = dict(values)
            quote = fact.pop('quote')
            start = text.index(quote)
            operations.append({
                'op': 'set', 'holder': 'WORLD', 'claim': 'fact', 'expected_old': None,
                'story_order': payload['story_order'], 'disclosure_order': payload['disclosure_order'],
                **fact, 'evidence': [{'draft_id': draft['id'], 'text_sha256': sha256(text.encode('utf-8')).hexdigest(),
                                      'start': start, 'end': start + len(quote)}],
            })
        return {'operations': operations}
    return reply


class IsolatedStudio(StudioService):
    def _open_store(self, project_name: str, *, create: bool = False) -> Store:
        return Store(project_directory(self.workspace, project_name), create=create,
                     projects_root=self.projects_root, test_mode=True)


class DesktopBook:
    def __init__(self, directory: Path, model: RecordingModel) -> None:
        self.studio = IsolatedStudio(directory / 'workspace', config_path=directory / 'offline.toml',
                                     projects_root=directory / 'books')
        self.model = model
        self.library = LibraryService(self.studio.workspace)
        self.reopen()
        self.ident = ''
        self.receipt: dict = {}

    def reopen(self) -> None:
        self.app = ProductionService(self.studio, self.library, test_mode=True,
                                     runtime_factory=lambda: (desktop_config(self.studio.workspace), self.model))

    def create(self, **options: Any) -> dict:
        initial = self.app.create({
            'title': '隔离六步测试', 'idea': '小任追查码头账簿。', 'genre_ids': ['GENRE_DUSHI'],
            'design_mode': 'manual', 'direction_review': True, **options,
        })
        self.ident = initial['novel']['id']
        self.receipt = initial['project_card']
        return initial

    def confirm_card(self) -> dict:
        self.app.confirm_project_card(self.ident, {'sha256': self.receipt['sha256']})
        return self.progress()

    def progress(self) -> dict:
        worker = self.app._workers.get(self.ident)
        if worker:
            worker.join(timeout=10)
            assert not worker.is_alive(), 'Timed out waiting for the isolated desktop worker'
        return self.app.progress(self.ident)

    def decide(self, step: str, action: str, **fields: Any) -> dict:
        progress = self.progress()
        assert progress['status'] == 'WAITING', progress.get('reason')
        gate = next(gate for gate in progress['gates'] if gate['step'] == step)
        self.app.decide(self.ident, gate['id'], {'token': gate['token'], 'action': action,
                                                'reason': '核对隔离测试回包', **fields})
        return self.progress()

    def choose_direction(self, index: int = 0) -> dict:
        gate = next(gate for gate in self.progress()['gates'] if gate['step'] == DIRECTION_GATE)
        return self.decide(DIRECTION_GATE, 'approve', root=gate['target']['candidates'][index]['id'])

    def start(self, **options: Any) -> dict:
        self.create(**options)
        direction = self.confirm_card()
        assert direction['job']['step'] == DIRECTION_GATE, direction.get('reason')
        result = self.choose_direction()
        assert result['job']['step'] == FINAL_GATE, result.get('reason')
        return result

    def open(self) -> Store:
        return self.app.open_store(self.app.db.get(self.ident))

    def cards(self) -> dict[str, dict]:
        with self.open() as store:
            settings = revision_state(store, current_head(store, 'main'))['settings']
            return {row['card_id']: read_card(store, CardRef(row['card_id'], row['version'])) for row in settings}
